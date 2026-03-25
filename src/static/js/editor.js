/**
 * editor.js — Main entry point
 * Wires together Canvas, NodeManager, Panel, and API.
 */
document.addEventListener('DOMContentLoaded', () => {
  const projectSelect   = document.getElementById('project-select');
  const btnAddNode      = document.getElementById('btn-add-node');
  const btnSave         = document.getElementById('btn-save');
  const btnRevert       = document.getElementById('btn-revert');
  const btnFit          = document.getElementById('btn-fit');
  const btnZoomIn       = document.getElementById('btn-zoom-in');
  const btnZoomOut      = document.getElementById('btn-zoom-out');
  const btnApply        = document.getElementById('btn-apply');
  const btnDelete       = document.getElementById('btn-delete');
  const btnPanelClose   = document.getElementById('panel-close');
  const canvasWrapper   = document.getElementById('canvas-wrapper');
  const statusMsg       = document.getElementById('status-msg');
  const btnChatTest     = document.getElementById('btn-chat-test');
  const chatPanel       = document.getElementById('chat-panel');
  const chatPanelClose  = document.getElementById('chat-panel-close');
  const chatMessages    = document.getElementById('chat-messages');
  const chatInput       = document.getElementById('chat-input');
  const btnChatSend     = document.getElementById('btn-chat-send');
  const btnChatReset    = document.getElementById('btn-chat-reset');
  const chatDirtyBadge  = document.getElementById('chat-dirty-badge');

  // Feature 4: node-add dropdown elements
  const nodeAddDropdownWrap = document.getElementById('node-add-dropdown-wrap');
  const nodeAddMenu         = document.getElementById('node-add-menu');
  const btnAddNormal        = document.getElementById('btn-add-normal');
  const btnAddMission       = document.getElementById('btn-add-mission');

  // Feature 5: context menu + test popup elements
  const nodeContextMenu  = document.getElementById('node-context-menu');
  const ctxTestNode      = document.getElementById('ctx-test-node');
  const nodeTestPopup    = document.getElementById('node-test-popup');
  const nodeTestClose    = document.getElementById('node-test-close');
  const nodeTestMessages = document.getElementById('node-test-messages');
  const nodeTestInput    = document.getElementById('node-test-input');
  const nodeTestSend     = document.getElementById('node-test-send');

  let _nodeTestState = { questionIndex: null, question: '', attemptCount: 0 };

  let currentProject = null;

  // ── Init ──
  Canvas.init();
  NodeManager.setOnChangeCallback(_onCanvasChange);

  function _onCanvasChange() {
    chatDirtyBadge.classList.remove('hidden');
    if (chatState.active) {
      appendBubble('⚠ 캔버스가 수정되었습니다. [↺ 초기화] 후 다시 테스트하세요.', 'system');
      chatMessages.scrollTop = chatMessages.scrollHeight;
    }
  }

  // ── Load project list ──
  API.getProjects().then(({ projects }) => {
    projects.forEach(name => {
      const opt = document.createElement('option');
      opt.value = name;
      opt.textContent = name;
      projectSelect.appendChild(opt);
    });
    statusMsg.textContent = `${projects.length}개 프로젝트 로드됨`;
  }).catch(err => Toast.show('프로젝트 목록 로드 실패: ' + err.message, 'error'));

  // ── Project selection ──
  projectSelect.addEventListener('change', () => {
    const name = projectSelect.value;
    if (!name) return;
    loadProject(name);
  });

  function loadProject(name) {
    statusMsg.textContent = '불러오는 중...';
    API.getProject(name).then(data => {
      currentProject = name;
      Canvas.renderData(data);
      statusMsg.textContent = `✔ ${name} 로드됨`;
      Toast.show(`${name} 불러오기 완료`);
      chatDirtyBadge.classList.add('hidden');
    }).catch(err => {
      Toast.show('불러오기 실패: ' + err.message, 'error');
      statusMsg.textContent = '불러오기 실패';
    });
  }

  // ── Save ──
  btnSave.addEventListener('click', () => {
    if (!currentProject) {
      Toast.show('먼저 프로젝트를 선택하세요.', 'error');
      return;
    }
    NodeManager.syncEdgesFrom(Canvas.getConnections());
    const data = NodeManager.toJSON();
    statusMsg.textContent = '저장 중...';
    API.saveProject(currentProject, data).then(({ filename }) => {
      Toast.show(`저장 완료: ${filename}`);
      statusMsg.textContent = `✔ ${filename} 저장됨`;
      NodeManager.markClean();
      chatDirtyBadge.classList.add('hidden');
    }).catch(err => {
      Toast.show('저장 실패: ' + err.message, 'error');
      statusMsg.textContent = '저장 실패';
    });
  });

  // ── Feature 1: Revert to original ──
  btnRevert.addEventListener('click', () => {
    if (!currentProject) {
      Toast.show('먼저 프로젝트를 선택하세요.', 'error');
      return;
    }
    if (!confirm('원본으로 되돌리겠습니까?\n현재 작업 내용은 저장하지 않으면 사라집니다.')) return;
    statusMsg.textContent = '원본 불러오는 중...';
    API.getProjectOriginal(currentProject).then(data => {
      Canvas.renderData(data);
      statusMsg.textContent = `✔ ${currentProject} 원본 로드됨`;
      Toast.show('원본으로 되돌렸습니다.');
      chatDirtyBadge.classList.add('hidden');
    }).catch(err => {
      Toast.show('원본 불러오기 실패: ' + err.message, 'error');
      statusMsg.textContent = '원본 불러오기 실패';
    });
  });

  // ── Feature 4: Node-add dropdown ──
  btnAddNode.addEventListener('click', (e) => {
    e.stopPropagation();
    if (!currentProject) {
      Toast.show('먼저 프로젝트를 선택하세요.', 'error');
      return;
    }
    nodeAddMenu.classList.toggle('hidden');
  });

  btnAddNormal.addEventListener('click', () => {
    nodeAddMenu.classList.add('hidden');
    NodeManager.addNewNode('normal');
  });

  btnAddMission.addEventListener('click', () => {
    nodeAddMenu.classList.add('hidden');
    NodeManager.addNewNode('mission');
  });

  // Close dropdown on outside click
  document.addEventListener('click', (e) => {
    if (!nodeAddDropdownWrap.contains(e.target)) {
      nodeAddMenu.classList.add('hidden');
    }
  });

  // ── Zoom controls ──
  btnZoomIn.addEventListener('click', Canvas.zoomIn);
  btnZoomOut.addEventListener('click', Canvas.zoomOut);
  btnFit.addEventListener('click', () => {
    const keys = NodeManager.getAllKeys();
    Canvas.fitToView(keys.map(() => ({ x: 200, y: 100 })));
  });

  // ── Panel buttons ──
  btnApply.addEventListener('click', Panel.applyEdit);
  btnDelete.addEventListener('click', Panel.deleteCurrentNode);
  btnPanelClose.addEventListener('click', Panel.close);

  // ── Deselect on canvas click ──
  canvasWrapper.addEventListener('click', (e) => {
    if (e.target === canvasWrapper || e.target === document.getElementById('canvas')) {
      NodeManager.deselectAll();
    }
  });

  // ── Feature 5: Context menu ──
  // Hide context menu on outside click
  document.addEventListener('click', (e) => {
    if (!nodeContextMenu.contains(e.target)) {
      nodeContextMenu.classList.add('hidden');
    }
  });

  ctxTestNode.addEventListener('click', () => {
    const key = nodeContextMenu.dataset.nodeKey;
    nodeContextMenu.classList.add('hidden');
    if (!key) return;
    _openNodeTestPopup(key);
  });

  nodeTestClose.addEventListener('click', () => {
    nodeTestPopup.classList.add('hidden');
  });

  nodeTestSend.addEventListener('click', _sendNodeTest);
  nodeTestInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') _sendNodeTest();
  });

  function _openNodeTestPopup(key) {
    const info = NodeManager.getQuestionInfo(key);
    if (!info) return;

    _nodeTestState = { questionIndex: key, question: info.question || '', attemptCount: 0 };

    document.querySelector('#node-test-header span').textContent = `질문 테스트 — 노드 #${key}`;
    nodeTestMessages.innerHTML = '';
    _appendNodeTestMsg('bot', info.question || '(질문 없음)');

    nodeTestInput.value = '';
    nodeTestInput.disabled = false;
    nodeTestSend.disabled = false;
    nodeTestPopup.classList.remove('hidden');
    nodeTestInput.focus();
  }

  async function _sendNodeTest() {
    const answer = nodeTestInput.value.trim();
    if (!answer) return;

    nodeTestInput.value = '';
    nodeTestInput.disabled = true;
    nodeTestSend.disabled = true;
    _appendNodeTestMsg('user', answer);

    const data = NodeManager.toJSON();
    try {
      const result = await API.chat({
        data,
        question: _nodeTestState.question,
        student_answer: answer,
        question_index: _nodeTestState.questionIndex,
        attempt_count: _nodeTestState.attemptCount,
      });

      if (result.is_good_answer) {
        if (result.feedback_message) _appendNodeTestMsg('feedback', result.feedback_message);
        if (result.is_last) {
          _appendNodeTestMsg('system', '✅ 테스트 완료!');
          // 입력 비활성 유지
        } else {
          _nodeTestState = { questionIndex: result.next_question_index, question: result.next_question, attemptCount: 0 };
          _appendNodeTestMsg('bot', result.next_question);
          nodeTestInput.disabled = false;
          nodeTestSend.disabled = false;
          nodeTestInput.focus();
        }
      } else {
        _nodeTestState.attemptCount++;
        _appendNodeTestMsg('feedback', result.feedback_message || '다시 시도해 주세요.');
        nodeTestInput.disabled = false;
        nodeTestSend.disabled = false;
        nodeTestInput.focus();
      }
    } catch (err) {
      _appendNodeTestMsg('feedback', '오류: ' + err.message);
      nodeTestInput.disabled = false;
      nodeTestSend.disabled = false;
    }
  }

  function _appendNodeTestMsg(role, text) {
    const div = document.createElement('div');
    div.className = `chat-bubble ${role}`;
    div.textContent = text;
    nodeTestMessages.appendChild(div);
    nodeTestMessages.scrollTop = nodeTestMessages.scrollHeight;
  }

  // ── Chatbot test panel ──
  let chatState = { questionIndex: '-1', question: 'start', attemptCount: 0, active: false };

  function openChatPanel() {
    chatPanel.classList.remove('hidden');
  }

  function closeChatPanel() {
    chatPanel.classList.add('hidden');
  }

  function appendBubble(text, type) {
    const bubble = document.createElement('div');
    bubble.className = `chat-bubble ${type}`;
    bubble.textContent = text;
    chatMessages.appendChild(bubble);
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }

  function setChatInputEnabled(enabled) {
    chatInput.disabled = !enabled;
    btnChatSend.disabled = !enabled;
    if (enabled) chatInput.focus();
  }

  async function startChat() {
    chatMessages.innerHTML = '';
    chatState = { questionIndex: '-1', question: 'start', attemptCount: 0, active: true };
    setChatInputEnabled(false);
    appendBubble('대화를 시작합니다...', 'system');

    NodeManager.syncEdgesFrom(Canvas.getConnections());
    const data = NodeManager.toJSON();
    try {
      const result = await API.chat({
        data,
        question: 'start',
        student_answer: 'start',
        question_index: '-1',
        attempt_count: 0,
      });
      handleChatResponse(result);
    } catch (err) {
      appendBubble('오류: ' + err.message, 'system');
    }
  }

  function handleChatResponse(result) {
    if (result.next_question) {
      appendBubble(result.next_question, 'bot');
    }
    if (result.feedback_message) {
      appendBubble(result.feedback_message, 'feedback');
    }

    if (result.is_last) {
      appendBubble('대화가 종료되었습니다.', 'system');
      setChatInputEnabled(false);
      chatState.active = false;
      return;
    }

    if (result.is_good_answer || result.is_start) {
      chatState.questionIndex = result.next_question_index;
      chatState.question = result.next_question;
      chatState.attemptCount = 0;
    } else {
      chatState.attemptCount = result.attempt_count || (chatState.attemptCount + 1);
    }
    setChatInputEnabled(true);
  }

  async function sendChatMessage() {
    const text = chatInput.value.trim();
    if (!text || !chatState.active) return;

    appendBubble(text, 'user');
    chatInput.value = '';
    setChatInputEnabled(false);

    NodeManager.syncEdgesFrom(Canvas.getConnections());
    const data = NodeManager.toJSON();
    try {
      const result = await API.chat({
        data,
        question: chatState.question,
        student_answer: text,
        question_index: chatState.questionIndex,
        attempt_count: chatState.attemptCount,
      });
      handleChatResponse(result);
    } catch (err) {
      appendBubble('오류: ' + err.message, 'system');
      setChatInputEnabled(true);
    }
  }

  btnChatTest.addEventListener('click', () => {
    if (!currentProject) {
      Toast.show('먼저 프로젝트를 선택하세요.', 'error');
      return;
    }
    openChatPanel();
    if (!chatState.active) startChat();
  });

  chatPanelClose.addEventListener('click', closeChatPanel);

  btnChatReset.addEventListener('click', () => {
    if (!currentProject) {
      Toast.show('먼저 프로젝트를 선택하세요.', 'error');
      return;
    }
    startChat();
  });

  btnChatSend.addEventListener('click', sendChatMessage);

  chatInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendChatMessage();
    }
  });

  // ── Keyboard shortcuts ──
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Delete' || e.key === 'Backspace') {
      const active = document.activeElement;
      const isInput = active.tagName === 'INPUT' || active.tagName === 'TEXTAREA';
      if (!isInput) Panel.deleteCurrentNode();
    }
    if (e.ctrlKey && e.key === 's') {
      e.preventDefault();
      btnSave.click();
    }
    if (e.key === 'Escape') {
      nodeContextMenu.classList.add('hidden');
      nodeTestPopup.classList.add('hidden');
    }
  });
});
