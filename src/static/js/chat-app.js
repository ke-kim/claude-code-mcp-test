/* ============================================
   Chat AI+ — Application Logic (Backend-connected)
   ============================================ */

const ChatApp = (() => {
  // ---- DOM refs ----
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => document.querySelectorAll(sel);

  // ---- Chat state ----
  let chatState = {
    projectName: null,
    projectData: null,
    questionIndex: "-1",
    currentQuestion: "",
    attemptCount: 0,
    active: false,
  };

  // ---- Sidebar state ----
  let projects = [];
  let isWelcomeView = true;

  // ---- Init ----
  function init() {
    bindEvents();
    showWelcomeView();
    fetchProjects();
  }

  // ---- API functions ----
  async function fetchProjects() {
    try {
      const resp = await fetch('/api/projects');
      const data = await resp.json();
      projects = data.projects || [];
      renderProjectList();
      renderWelcomeCards();
    } catch (e) {
      console.error('Failed to fetch projects:', e);
    }
  }

  async function loadProject(name) {
    try {
      const resp = await fetch(`/api/projects/${encodeURIComponent(name)}`);
      if (!resp.ok) throw new Error('Project not found');
      const data = await resp.json();
      chatState.projectName = name;
      chatState.projectData = data;
      chatState.questionIndex = "-1";
      chatState.currentQuestion = "";
      chatState.attemptCount = 0;
      chatState.active = true;
      return data;
    } catch (e) {
      console.error('Failed to load project:', e);
      return null;
    }
  }

  async function sendToApi(answer) {
    try {
      const resp = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          data: chatState.projectData,
          question: answer === 'start' ? 'start' : chatState.currentQuestion,
          student_answer: answer,
          question_index: chatState.questionIndex,
          attempt_count: chatState.attemptCount,
        }),
      });
      if (!resp.ok) throw new Error('Chat API error');
      return await resp.json();
    } catch (e) {
      console.error('Chat API failed:', e);
      return null;
    }
  }

  // ---- Render sidebar project list ----
  function renderProjectList(filter = '') {
    const list = $('#conversationList');
    if (!list) return;
    const filterLower = filter.toLowerCase();

    const filtered = projects.filter(
      p => !filter || p.toLowerCase().includes(filterLower)
    );

    list.innerHTML = filtered.map(p => `
      <div class="conv-item project-item ${p === chatState.projectName ? 'active' : ''}" data-project="${escapeHtml(p)}">
        <span class="conv-icon">&#x1F4D6;</span>
        <span class="conv-text">${escapeHtml(p)}</span>
      </div>
    `).join('');

    list.querySelectorAll('.project-item').forEach(item => {
      item.addEventListener('click', () => {
        const name = item.dataset.project;
        startProject(name);
      });
    });
  }

  // ---- Render welcome cards with projects ----
  function renderWelcomeCards() {
    const lightCards = $$('.feature-card-light');
    const maxCards = Math.min(projects.length, lightCards.length);

    lightCards.forEach((card, i) => {
      if (i < maxCards) {
        const name = projects[i];
        card.querySelector('h4').textContent = name;
        card.querySelector('p').textContent = '시나리오 시작하기';
        card.dataset.prompt = '';
        card.dataset.project = name;
      }
    });
  }

  // ---- Start a project ----
  async function startProject(name) {
    // Close mobile sidebar
    $('.chat-sidebar')?.classList.remove('open');
    $('.sidebar-overlay')?.classList.remove('active');

    showChatView();
    clearMessages();
    renderProjectList();

    appendTypingIndicator();

    const data = await loadProject(name);
    if (!data) {
      removeTypingIndicator();
      appendBotMessage('프로젝트를 불러올 수 없습니다.');
      return;
    }

    // Show scenario banner if start node has situation/title
    const startInfo = data.question_info?.["-1"];
    if (startInfo) {
      if (startInfo.situation || startInfo.title) {
        appendScenarioBanner(startInfo.title, startInfo.situation);
      }
    }

    // Send start command
    const result = await sendToApi('start');
    removeTypingIndicator();

    if (!result) {
      appendBotMessage('시나리오를 시작할 수 없습니다.');
      return;
    }

    handleApiResponse(result);
    renderProjectList();
  }

  // ---- Handle API response ----
  function handleApiResponse(result) {
    chatState.questionIndex = result.next_question_index || "-1";
    chatState.attemptCount = result.attempt_count || 0;

    if (result.is_good_answer && result.next_question) {
      chatState.currentQuestion = result.next_question;

      // Check if mission node
      const nodeInfo = chatState.projectData?.question_info?.[chatState.questionIndex];
      const isMission = result.is_mission || nodeInfo?.is_mission;

      if (isMission && nodeInfo?.mission) {
        appendBotMessageWithMission(result.next_question, nodeInfo.mission);
      } else {
        appendBotMessage(result.next_question);
      }

      if (result.is_last) {
        appendChatComplete();
        chatState.active = false;
        disableInput();
      }
    } else if (result.feedback_message) {
      // Wrong answer — show feedback with guide hint
      const nodeInfo = chatState.projectData?.question_info?.[chatState.questionIndex];
      chatState.attemptCount = result.attempt_count || chatState.attemptCount;
      appendGuideHint(result.feedback_message, nodeInfo?.guide);
    }
  }

  // ---- Send user message ----
  async function sendMessage() {
    const input = $('#chatInput');
    const text = input?.value.trim();
    if (!text) return;

    if (!chatState.active) {
      // If not in an active session, maybe user clicked send without selecting project
      input.value = '';
      return;
    }

    // Add user message to chat
    appendUserMessage(text);
    input.value = '';

    appendTypingIndicator();
    const result = await sendToApi(text);
    removeTypingIndicator();

    if (!result) {
      appendBotMessage('응답을 받을 수 없습니다. 다시 시도해 주세요.');
      return;
    }

    handleApiResponse(result);
  }

  // ---- DOM manipulation: messages ----
  function clearMessages() {
    const container = $('#chatMessages');
    if (container) container.innerHTML = '';
  }

  function appendUserMessage(text) {
    const container = $('#chatMessages');
    if (!container) return;
    const div = document.createElement('div');
    div.className = 'msg-block';
    div.innerHTML = `
      <div class="msg-user">
        <div class="msg-avatar">
          <svg viewBox="0 0 24 24"><path d="M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z"/></svg>
        </div>
        <div class="msg-content">${escapeHtml(text)}</div>
      </div>
    `;
    container.appendChild(div);
    scrollToBottom();
  }

  function appendBotMessage(text) {
    const container = $('#chatMessages');
    if (!container) return;
    const div = document.createElement('div');
    div.className = 'msg-block msg-bot';
    div.innerHTML = `
      <div class="msg-bot-label">
        CHAT A.I + <span class="verified">&#x2713;</span>
      </div>
      <div class="msg-body">${formatBotMessage(text)}</div>
    `;
    container.appendChild(div);
    scrollToBottom();
  }

  function appendBotMessageWithMission(question, mission) {
    const container = $('#chatMessages');
    if (!container) return;
    const div = document.createElement('div');
    div.className = 'msg-block msg-bot';
    div.innerHTML = `
      <div class="msg-bot-label">
        CHAT A.I + <span class="verified">&#x2713;</span>
      </div>
      <div class="msg-body">${formatBotMessage(question)}</div>
      <div class="msg-mission">
        <span class="mission-badge">MISSION</span>
        <div class="mission-card">${formatBotMessage(mission)}</div>
      </div>
    `;
    container.appendChild(div);
    scrollToBottom();
  }

  function appendGuideHint(feedback, guide) {
    const container = $('#chatMessages');
    if (!container) return;
    const div = document.createElement('div');
    div.className = 'msg-block msg-bot';

    let guideHtml = '';
    if (guide) {
      guideHtml = `
        <div class="msg-guide-hint">
          <span class="guide-label">HINT</span>
          <div class="guide-content">${formatBotMessage(guide)}</div>
        </div>
      `;
    }

    div.innerHTML = `
      <div class="msg-bot-label">
        CHAT A.I + <span class="verified">&#x2713;</span>
      </div>
      <div class="msg-body">${formatBotMessage(feedback)}</div>
      ${guideHtml}
    `;
    container.appendChild(div);
    scrollToBottom();
  }

  function appendScenarioBanner(title, situation) {
    const container = $('#chatMessages');
    if (!container) return;
    const div = document.createElement('div');
    div.className = 'scenario-banner';
    div.innerHTML = `
      ${title ? `<div class="scenario-title">${escapeHtml(title)}</div>` : ''}
      ${situation ? `<div class="scenario-situation">${escapeHtml(situation)}</div>` : ''}
    `;
    container.appendChild(div);
    scrollToBottom();
  }

  function appendChatComplete() {
    const container = $('#chatMessages');
    if (!container) return;
    const div = document.createElement('div');
    div.className = 'chat-complete';
    div.innerHTML = `
      <span class="complete-icon">&#x2705;</span>
      <span>시나리오가 완료되었습니다!</span>
    `;
    container.appendChild(div);
    scrollToBottom();
  }

  function disableInput() {
    const input = $('#chatInput');
    const btn = $('#btnSend');
    if (input) {
      input.disabled = true;
      input.placeholder = '시나리오가 완료되었습니다.';
    }
    if (btn) btn.disabled = true;
  }

  function enableInput() {
    const input = $('#chatInput');
    const btn = $('#btnSend');
    if (input) {
      input.disabled = false;
      input.placeholder = "What's in your mind?...";
    }
    if (btn) btn.disabled = false;
  }

  // ---- Typing indicator ----
  function appendTypingIndicator() {
    const container = $('#chatMessages');
    if (!container) return;
    const div = document.createElement('div');
    div.className = 'msg-block msg-bot typing-block';
    div.innerHTML = `
      <div class="msg-bot-label">
        CHAT A.I + <span class="verified">&#x2713;</span>
      </div>
      <div class="typing-indicator">
        <div class="dot"></div>
        <div class="dot"></div>
        <div class="dot"></div>
      </div>
    `;
    container.appendChild(div);
    scrollToBottom();
  }

  function removeTypingIndicator() {
    const el = $('.typing-block');
    if (el) el.remove();
  }

  // ---- Format bot message ----
  function formatBotMessage(text) {
    let html = escapeHtml(text);
    html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    html = html.split('\n\n').map(p => `<p>${p}</p>`).join('');
    html = html.replace(/\n/g, '<br>');
    return html;
  }

  // ---- Bind global events ----
  function bindEvents() {
    // New chat
    $('#btnNewChat')?.addEventListener('click', () => {
      chatState = {
        projectName: null,
        projectData: null,
        questionIndex: "-1",
        currentQuestion: "",
        attemptCount: 0,
        active: false,
      };
      enableInput();
      showWelcomeView();
      renderProjectList();
    });

    // Send message
    $('#btnSend')?.addEventListener('click', sendMessage);
    $('#chatInput')?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
      }
    });

    // Search
    $('#btnSearch')?.addEventListener('click', toggleSearch);
    $('#searchInput')?.addEventListener('input', (e) => {
      renderProjectList(e.target.value);
    });

    // Clear all
    $('#btnClearAll')?.addEventListener('click', () => {
      chatState = {
        projectName: null,
        projectData: null,
        questionIndex: "-1",
        currentQuestion: "",
        attemptCount: 0,
        active: false,
      };
      enableInput();
      showWelcomeView();
      renderProjectList();
    });

    // Feature cards (both original prompts and project shortcuts)
    $$('.feature-card-light').forEach(card => {
      card.addEventListener('click', () => {
        const projectName = card.dataset.project;
        if (projectName) {
          startProject(projectName);
          return;
        }
        const prompt = card.dataset.prompt;
        if (prompt) {
          $('#chatInput').value = prompt;
          sendMessage();
        }
      });
    });

    // Mobile hamburger
    $('#btnHamburger')?.addEventListener('click', () => {
      $('.chat-sidebar')?.classList.toggle('open');
      $('.sidebar-overlay')?.classList.toggle('active');
    });

    $('.sidebar-overlay')?.addEventListener('click', () => {
      $('.chat-sidebar')?.classList.remove('open');
      $('.sidebar-overlay')?.classList.remove('active');
    });
  }

  // ---- Toggle search ----
  function toggleSearch() {
    const overlay = $('.search-overlay');
    if (!overlay) return;
    overlay.classList.toggle('active');
    if (overlay.classList.contains('active')) {
      $('#searchInput')?.focus();
    } else {
      $('#searchInput').value = '';
      renderProjectList();
    }
  }

  // ---- Show welcome view ----
  function showWelcomeView() {
    isWelcomeView = true;
    $('.welcome-view')?.classList.remove('hidden');
    $('.chat-view')?.classList.remove('active');
  }

  // ---- Show chat view ----
  function showChatView() {
    isWelcomeView = false;
    $('.welcome-view')?.classList.add('hidden');
    $('.chat-view')?.classList.add('active');
  }

  // ---- Scroll to bottom ----
  function scrollToBottom() {
    const container = $('#chatMessages');
    if (container) {
      requestAnimationFrame(() => {
        container.scrollTop = container.scrollHeight;
      });
    }
  }

  // ---- Escape HTML ----
  function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
  }

  // ---- Copy message ----
  function copyMessage(btn) {
    const msgBody = btn.closest('.msg-actions')?.previousElementSibling;
    if (msgBody) {
      const text = msgBody.innerText;
      navigator.clipboard.writeText(text).then(() => {
        const original = btn.innerHTML;
        btn.innerHTML = '&#x2713;';
        setTimeout(() => { btn.innerHTML = original; }, 1500);
      });
    }
  }

  // ---- Public API ----
  return {
    init,
    copyMessage,
  };
})();

document.addEventListener('DOMContentLoaded', ChatApp.init);
