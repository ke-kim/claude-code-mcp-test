/**
 * node.js — Node data model + DOM element creation + Properties Panel
 */
const NodeManager = (() => {
  // In-memory state
  let _questionInfo = {};  // key -> {question, situation, title, mission, guide, is_mission}
  let _intentNum    = {};  // key -> {question, question_index, next_question, essential_word, answers, mission_result}
  let _edges        = [];  // [{source, target}]
  let _selectedKey  = null;
  let _dirty = false;
  let _onChangeCallback = null;

  function _notifyChange() {
    _dirty = true;
    if (_onChangeCallback) _onChangeCallback();
  }

  const TYPE_START  = 'start';
  const TYPE_MIDDLE = 'middle';
  const TYPE_MISSION= 'mission';
  const TYPE_END    = 'end';

  function _getType(key, info) {
    if (key === '-1') return TYPE_START;
    if (key === '-2') return TYPE_END;
    return info.is_mission ? TYPE_MISSION : TYPE_MIDDLE;
  }

  function _typeLabel(type) {
    return { start: '시작', middle: '중간', mission: '미션', end: '종료' }[type];
  }

  function _typeIcon(type) {
    return { start: '▶', middle: '◆', mission: '★', end: '■' }[type];
  }

  /** Load data from inform.json */
  function loadData(data) {
    _questionInfo = JSON.parse(JSON.stringify(data.question_info));
    _intentNum    = JSON.parse(JSON.stringify(data.intent_num));
    _edges = [];
    _selectedKey = null;
    _dirty = false;
    // Build edge list from intent_num
    Object.values(_intentNum).forEach(intent => {
      const src = intent.question_index;
      Object.keys(intent.next_question || {}).forEach(tgt => {
        if (!_edges.find(e => e.source === src && e.target === tgt)) {
          _edges.push({ source: src, target: tgt });
        }
      });
    });
  }

  /** Create a DOM node element */
  function createNodeEl(key, info, x, y) {
    const type = _getType(key, info);
    const el = document.createElement('div');
    el.id = `node-${key}`;
    el.className = `node node-${type}`;
    el.style.left = `${x}px`;
    el.style.top  = `${y}px`;

    el.innerHTML = `
      <div class="node-header">
        <span>${_typeIcon(type)} ${_typeLabel(type)}</span>
        <span class="node-index">#${key}</span>
        <span class="node-connect-handle" title="드래그하여 연결">&#x2192;</span>
      </div>
      <div class="node-body">
        <div class="node-question">${_escape(info.question || '')}</div>
      </div>`;

    el.addEventListener('click', (e) => {
      e.stopPropagation();
      selectNode(key);
    });

    el.addEventListener('dblclick', (e) => {
      e.stopPropagation();
      _startInlineEdit(key, el);
    });

    // Feature 5: right-click context menu
    el.addEventListener('contextmenu', (e) => {
      e.preventDefault();
      e.stopPropagation();
      _showContextMenu(key, e.clientX, e.clientY);
    });

    document.getElementById('canvas').appendChild(el);
    return el;
  }

  function _showContextMenu(key, x, y) {
    const menu = document.getElementById('node-context-menu');
    menu.style.left = x + 'px';
    menu.style.top  = y + 'px';
    menu.classList.remove('hidden');
    menu.dataset.nodeKey = key;
  }

  /** Update node DOM after edit */
  function _refreshNodeEl(key) {
    const el = document.getElementById(`node-${key}`);
    if (!el) return;
    const info = _questionInfo[key];
    const q = el.querySelector('.node-question');
    if (q) q.textContent = info.question || '';

    // Re-apply type class
    const type = _getType(key, info);
    el.className = `node node-${type}${_selectedKey === key ? ' selected' : ''}`;
    const header = el.querySelector('.node-header span:first-child');
    if (header) header.textContent = `${_typeIcon(type)} ${_typeLabel(type)}`;
  }

  function selectNode(key) {
    // Deselect previous
    if (_selectedKey !== null) {
      const prev = document.getElementById(`node-${_selectedKey}`);
      if (prev) prev.classList.remove('selected');
    }
    _selectedKey = key;
    const el = document.getElementById(`node-${key}`);
    if (el) el.classList.add('selected');
    Panel.open(key);
  }

  function deselectAll() {
    if (_selectedKey !== null) {
      const prev = document.getElementById(`node-${_selectedKey}`);
      if (prev) prev.classList.remove('selected');
    }
    _selectedKey = null;
    Panel.close();
  }

  /** Inline edit: double-click on question text */
  function _startInlineEdit(key, el) {
    const bodyEl = el.querySelector('.node-body');
    const info = _questionInfo[key];
    const orig = info.question || '';

    bodyEl.innerHTML = `<textarea class="inline-edit-area" style="width:100%;min-height:60px;font-size:12px;padding:4px;border:1px solid #2980b9;border-radius:4px;resize:none;">${orig}</textarea>`;
    const ta = bodyEl.querySelector('textarea');
    ta.focus();
    ta.select();

    function commit() {
      const val = ta.value.trim();
      info.question = val;
      if (_intentNum[key]) _intentNum[key].question = val;
      _refreshNodeEl(key);
      Panel.open(key);
      Canvas.repaint();
      _notifyChange();
    }

    ta.addEventListener('blur', commit);
    ta.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ta.blur(); }
      if (e.key === 'Escape') { ta.value = orig; ta.blur(); }
    });
  }

  /** Add edge to data model */
  function addEdge(src, tgt) {
    if (!_edges.find(e => e.source === src && e.target === tgt)) {
      _edges.push({ source: src, target: tgt });
    }
    // Update intent_num — find by question_index (outer key may differ)
    const matchingIntents = Object.values(_intentNum).filter(v => v.question_index === src);

    // 이미 이 target으로 라우팅하는 intent가 있으면 추가 작업 불필요
    if (matchingIntents.find(v => Object.keys(v.next_question || {}).includes(tgt))) {
      _notifyChange();
      return;
    }

    // next_question이 비어있는 intent를 재사용, 없으면 새 intent 항목 생성
    const freeIntent = matchingIntents.find(v => Object.keys(v.next_question || {}).length === 0);
    if (freeIntent) {
      freeIntent.next_question[tgt] = _questionInfo[tgt]?.question || '';
    } else {
      // 새 분기: 별도 intent 항목 생성 (answers는 패널에서 채워야 함)
      const newKey = _newIntentKey(src);
      _intentNum[newKey] = {
        question: _questionInfo[src]?.question || '',
        question_index: src,
        next_question: { [tgt]: _questionInfo[tgt]?.question || '' },
        essential_word: [''],
        answers: [''],
      };
    }
    _notifyChange();
  }

  function _newIntentKey(base) {
    let i = 1;
    while (_intentNum[`${base}_${i}`]) i++;
    return `${base}_${i}`;
  }

  function addIntentGroup(key) {
    const newKey = _newIntentKey(key);
    _intentNum[newKey] = {
      question: _questionInfo[key]?.question || '',
      question_index: key,
      next_question: {},
      essential_word: [''],
      answers: [''],
    };
    _dirty = true;
    _notifyChange();
  }

  function removeIntentGroup(intentKey) {
    const intent = _intentNum[intentKey];
    if (!intent) return;
    // Remove edges for this group's targets
    const src = intent.question_index;
    Object.keys(intent.next_question || {}).forEach(tgt => {
      const stillUsed = Object.values(_intentNum).some(v =>
        v !== intent && v.question_index === src && Object.keys(v.next_question || {}).includes(tgt)
      );
      if (!stillUsed) _edges = _edges.filter(e => !(e.source === src && e.target === tgt));
    });
    delete _intentNum[intentKey];
    _dirty = true;
    _notifyChange();
  }

  function removeEdge(src, tgt) {
    _edges = _edges.filter(e => !(e.source === src && e.target === tgt));
    // Remove from all intents matching question_index (outer key may differ)
    Object.values(_intentNum)
      .filter(v => v.question_index === src)
      .forEach(intent => {
        if (intent.next_question) delete intent.next_question[tgt];
      });
    _notifyChange();
  }

  /** Feature 3: update a specific intent's next_question target */
  function updateIntentNextQuestion(srcKey, intentKey, newTargetKey) {
    const intent = _intentNum[intentKey];
    if (!intent) return;

    const oldTargets = Object.keys(intent.next_question || {});

    // Remove old edges from _edges if no other intent covers the same src→tgt
    oldTargets.forEach(oldTgt => {
      const stillUsed = Object.values(_intentNum).some(v =>
        v !== intent &&
        v.question_index === srcKey &&
        Object.keys(v.next_question || {}).includes(oldTgt)
      );
      if (!stillUsed) {
        _edges = _edges.filter(e => !(e.source === srcKey && e.target === oldTgt));
      }
    });

    // Update this intent
    intent.next_question = {};
    if (newTargetKey && newTargetKey !== '') {
      intent.next_question[newTargetKey] = _questionInfo[newTargetKey]?.question || '';
      if (!_edges.find(e => e.source === srcKey && e.target === newTargetKey)) {
        _edges.push({ source: srcKey, target: newTargetKey });
      }
    }
    _notifyChange();
  }

  /** Returns a _intentNum outer key that does not collide with any existing key */
  function _safeNewIntentKey() {
    const nums = Object.keys(_intentNum)
      .map(k => parseInt(k, 10))
      .filter(n => !isNaN(n));
    return String(nums.length > 0 ? Math.max(...nums) + 1 : 0);
  }

  /** Feature 4: Add a new node (type: 'normal' | 'mission') */
  function addNewNode(type) {
    const isMission = (type === 'mission');
    const existingNums = Object.keys(_questionInfo)
      .map(k => parseInt(k, 10))
      .filter(n => n >= 0);
    const newIdx = String(existingNums.length > 0 ? Math.max(...existingNums) + 1 : 0);

    const info = { is_mission: isMission, question: isMission ? '새 미션을 입력하세요.' : '새 질문을 입력하세요.' };
    _questionInfo[newIdx] = info;
    const safeIntentKey = _safeNewIntentKey();
    _intentNum[safeIntentKey] = {
      question: info.question,
      question_index: newIdx,
      next_question: {},
      essential_word: [''],
      answers: [''],
    };

    // Place near center-visible area
    const x = 60 + Math.random() * 400;
    const y = 60 + Math.random() * 300;
    Canvas.addNodeToCanvas(newIdx, info, x, y);
    selectNode(newIdx);
    _notifyChange();
    return newIdx;
  }

  /** Delete selected node */
  function deleteNode(key) {
    if (key === '-1' || key === '-2') {
      Toast.show('시작/종료 노드는 삭제할 수 없습니다.', 'error');
      return;
    }
    delete _questionInfo[key];
    // Delete all intents whose question_index matches key (outer key may differ)
    Object.keys(_intentNum).forEach(k => {
      if (_intentNum[k].question_index === key) delete _intentNum[k];
    });
    _edges = _edges.filter(e => e.source !== key && e.target !== key);
    // Also remove from other intent next_question
    Object.values(_intentNum).forEach(intent => {
      if (intent.next_question) delete intent.next_question[key];
    });
    Canvas.removeNodeFromCanvas(key);
    deselectAll();
    _notifyChange();
  }

  /** Apply panel edits to node data */
  function applyPanelEdit(key, fields, groupsData) {
    const info = _questionInfo[key];
    if (!info) return;

    Object.assign(info, fields);

    // question text is synced to all intents with matching question_index
    const matchingIntents = Object.values(_intentNum).filter(v => v.question_index === key);
    if (fields.question !== undefined) {
      matchingIntents.forEach(intent => { intent.question = fields.question; });
    }

    if (groupsData && groupsData.length > 0) {
      // Feature 2: per-group data from accordion
      groupsData.forEach(({ intentKey, essential_word, answers }) => {
        if (_intentNum[intentKey]) {
          if (essential_word !== undefined) _intentNum[intentKey].essential_word = essential_word;
          if (answers !== undefined) _intentNum[intentKey].answers = answers;
        }
      });
    } else {
      // Fallback: apply to first matching intent
      const firstIntent = getIntentNum(key);
      if (firstIntent) {
        if (fields.essential_word !== undefined) firstIntent.essential_word = fields.essential_word;
        if (fields.answers !== undefined) firstIntent.answers = fields.answers;
      }
    }

    _refreshNodeEl(key);
    Canvas.repaint();
    _notifyChange();
  }

  /** Serialize current state back to inform.json structure */
  function toJSON() {
    const qi = JSON.parse(JSON.stringify(_questionInfo));
    const im = JSON.parse(JSON.stringify(_intentNum));

    // Build edgeMap: source -> [target, ...]
    const edgeMap = {};
    _edges.forEach(({ source, target }) => {
      if (!edgeMap[source]) edgeMap[source] = [];
      if (!edgeMap[source].includes(target)) edgeMap[source].push(target);
    });

    // Sync each intent's next_question with current _edges (per-intent, preserving routing)
    Object.values(im).forEach(intent => {
      const src = intent.question_index;
      const allowed = edgeMap[src] || [];
      const nq = intent.next_question || {};

      // Step 1: remove targets no longer connected
      Object.keys(nq).forEach(tgt => {
        if (!allowed.includes(tgt)) delete nq[tgt];
      });

      // Step 2: refresh question text for remaining valid targets
      Object.keys(nq).forEach(tgt => {
        nq[tgt] = qi[tgt]?.question || '';
      });

      // Step 3: single edge → ensure target is present; no targets but edge exists → add first
      if (allowed.length === 1) {
        nq[allowed[0]] = qi[allowed[0]]?.question || '';
      } else if (Object.keys(nq).length === 0 && allowed.length > 0) {
        nq[allowed[0]] = qi[allowed[0]]?.question || '';
      }

      intent.next_question = nq;
    });

    return { question_info: qi, intent_num: im };
  }

  function getQuestionInfo(key) { return _questionInfo[key]; }
  function getIntentNum(key) {
    // Fast path: outer key matches question_index
    if (_intentNum[key] && _intentNum[key].question_index === key) {
      return _intentNum[key];
    }
    // Fallback: find first entry whose question_index matches key
    return Object.values(_intentNum).find(v => v.question_index === key) || null;
  }
  function getAllIntentsForKey(key) {
    return Object.entries(_intentNum)
      .filter(([, v]) => v.question_index === key)
      .map(([k, v]) => ({ intentKey: k, data: v }));
  }
  function getAllKeys()         { return Object.keys(_questionInfo); }

  function _escape(str) {
    return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  }

  function isDirty()               { return _dirty; }
  function markClean()             { _dirty = false; }
  function setOnChangeCallback(fn) { _onChangeCallback = fn; }

  /** Sync _edges from live canvas connections (call before toJSON) */
  function syncEdgesFrom(connections) {
    _edges = connections.map(({ source, target }) => ({ source, target }));
  }

  return {
    loadData, createNodeEl, selectNode, deselectAll,
    addEdge, removeEdge, addNewNode, deleteNode,
    applyPanelEdit, toJSON, syncEdgesFrom,
    getQuestionInfo, getIntentNum, getAllIntentsForKey, getAllKeys,
    isDirty, markClean, setOnChangeCallback,
    updateIntentNextQuestion, addIntentGroup, removeIntentGroup,
  };
})();


/* ── Properties Panel ── */
const Panel = (() => {
  let _currentKey = null;

  function open(key) {
    _currentKey = key;
    const info   = NodeManager.getQuestionInfo(key);
    if (!info) return;

    const panel = document.getElementById('panel');
    panel.classList.remove('hidden');

    const content = document.getElementById('panel-content');
    const type = key === '-1' ? 'start' : key === '-2' ? 'end' : info.is_mission ? 'mission' : 'middle';

    let html = `<div class="field-group">
      <label>질문 텍스트</label>
      <textarea id="p-question" rows="3">${_esc(info.question || '')}</textarea>
    </div>`;

    if (key === '-1') {
      html += `
      <div class="field-group">
        <label>Situation (상황 설명)</label>
        <textarea id="p-situation" rows="3">${_esc(info.situation || '')}</textarea>
      </div>
      <div class="field-group">
        <label>Title</label>
        <input id="p-title" type="text" value="${_esc(info.title || '')}">
      </div>`;
    }

    if (type === 'mission' || type === 'middle') {
      html += `
      <div class="field-group">
        <label>Guide</label>
        <textarea id="p-guide" rows="3">${_esc(info.guide || '')}</textarea>
      </div>`;
    }

    if (type === 'mission') {
      html += `
      <div class="field-group">
        <label>Mission</label>
        <textarea id="p-mission" rows="3">${_esc(info.mission || '')}</textarea>
      </div>
      <div class="field-group">
        <label><input type="checkbox" id="p-is-mission" ${info.is_mission ? 'checked' : ''}> 미션 노드</label>
      </div>`;
    }

    // Feature 2 & 3: accordion for intent groups
    if (type !== 'start' && type !== 'end') {
      const allIntents = NodeManager.getAllIntentsForKey(key);
      const allKeys = NodeManager.getAllKeys();
      const hasMultiple = allIntents.length > 1;

      if (hasMultiple) {
        html += `<div class="field-group"><label>답변 그룹 (분기)</label></div>`;
        allIntents.forEach(({ intentKey, data }, gi) => {
          const ew = (data.essential_word || ['']).join(', ');
          const answers = data.answers || [''];
          const curTarget = Object.keys(data.next_question || {})[0] || '';
          const groupNum = gi + 1;

          // Next-node dropdown options
          const nodeOptions = allKeys
            .filter(k => k !== key)
            .map(k => {
              const qinfo = NodeManager.getQuestionInfo(k);
              const label = `#${k} ${(qinfo?.question || '').slice(0, 20)}`;
              return `<option value="${_esc(k)}" ${k === curTarget ? 'selected' : ''}>${_esc(label)}</option>`;
            }).join('');

          html += `
          <div class="accordion-group" data-intent-key="${_esc(intentKey)}" data-src-key="${_esc(key)}">
            <div class="accordion-header" onclick="Panel.toggleAccordion(this)">
              <span>Group ${groupNum}</span><span class="acc-icon">▶</span>
              <button class="btn-rm-group" onclick="event.stopPropagation();Panel.removeIntentGroup('${_esc(key)}','${_esc(intentKey)}')" title="분기 삭제">×</button>
            </div>
            <div class="accordion-body hidden">
              <div class="field-group">
                <label>Essential Words (쉼표 구분)</label>
                <input type="text" class="p-essential" value="${_esc(ew)}">
              </div>
              <div class="field-group">
                <label>Answers</label>
                <div class="answers-list" id="answers-list-${_esc(intentKey)}">
                  ${answers.map((a, i) => `
                    <div class="answer-item" data-idx="${i}">
                      <input type="text" class="ans-input" value="${_esc(a)}">
                      <button class="btn-rm" onclick="Panel.removeAnswerFromGroup('${_esc(intentKey)}',${i})">×</button>
                    </div>`).join('')}
                </div>
                <button class="btn-add-answer" onclick="Panel.addAnswerToGroup('${_esc(intentKey)}')">+ 답변 추가</button>
              </div>
              <div class="field-group">
                <label>다음 노드</label>
                <select class="next-node-select"
                  onchange="Panel.onNextNodeChange('${_esc(key)}','${_esc(intentKey)}',this.value)">
                  <option value="">-- 선택 --</option>
                  ${nodeOptions}
                </select>
              </div>
            </div>
          </div>`;
        });
      } else if (allIntents.length === 1) {
        // Single group: original flat UI
        const { intentKey, data } = allIntents[0];
        const ew = (data.essential_word || ['']).join(', ');
        const answers = data.answers || [''];
        html += `
        <div class="field-group">
          <label>Essential Words (쉼표 구분)</label>
          <input id="p-essential" type="text" value="${_esc(ew)}">
        </div>
        <div class="field-group">
          <label>Answers</label>
          <div id="answers-list" class="answers-list">
            ${answers.map((a, i) => `
              <div class="answer-item" data-idx="${i}">
                <input type="text" class="ans-input" value="${_esc(a)}">
                <button class="btn-rm" onclick="Panel.removeAnswer(${i})">×</button>
              </div>`).join('')}
          </div>
          <button class="btn-add-answer" onclick="Panel.addAnswer()">+ 답변 추가</button>
        </div>`;

        const curTarget = Object.keys(data.next_question || {})[0] || '';
        const nodeOptions = allKeys
          .filter(k => k !== key)
          .map(k => {
            const qinfo = NodeManager.getQuestionInfo(k);
            const label = `#${k} ${(qinfo?.question || '').slice(0, 20)}`;
            return `<option value="${_esc(k)}" ${k === curTarget ? 'selected' : ''}>${_esc(label)}</option>`;
          }).join('');
        html += `
        <div class="field-group">
          <label>다음 노드</label>
          <select class="next-node-select"
            onchange="Panel.onNextNodeChange('${_esc(key)}','${_esc(intentKey)}',this.value)">
            <option value="">-- 선택 --</option>
            ${nodeOptions}
          </select>
        </div>`;
      }

      if (type !== 'start' && type !== 'end') {
        html += `<button class="btn-add-group" onclick="Panel.addIntentGroup('${_esc(key)}')">+ 분기 추가</button>`;
      }
    }

    content.innerHTML = html;
  }

  function close() {
    _currentKey = null;
    document.getElementById('panel').classList.add('hidden');
  }

  // Feature 2: accordion toggle
  function toggleAccordion(headerEl) {
    const body = headerEl.nextElementSibling;
    const icon = headerEl.querySelector('.acc-icon');
    if (body.classList.contains('hidden')) {
      body.classList.remove('hidden');
      if (icon) icon.textContent = '▼';
    } else {
      body.classList.add('hidden');
      if (icon) icon.textContent = '▶';
    }
  }

  // Feature 3: next-node dropdown change → immediate update
  function onNextNodeChange(srcKey, intentKey, newTarget) {
    NodeManager.updateIntentNextQuestion(srcKey, intentKey, newTarget);
    Canvas.refreshConnectionsForNode(srcKey);
  }

  // Single-group answer management (legacy)
  function addAnswer() {
    const list = document.getElementById('answers-list');
    if (!list) return;
    const idx = list.children.length;
    const div = document.createElement('div');
    div.className = 'answer-item';
    div.dataset.idx = idx;
    div.innerHTML = `<input type="text" class="ans-input" value=""><button class="btn-rm" onclick="Panel.removeAnswer(${idx})">×</button>`;
    list.appendChild(div);
  }

  function removeAnswer(idx) {
    const list = document.getElementById('answers-list');
    if (!list) return;
    const items = list.querySelectorAll('.answer-item');
    if (items[idx]) items[idx].remove();
    list.querySelectorAll('.answer-item').forEach((item, i) => {
      item.dataset.idx = i;
      item.querySelector('.btn-rm').setAttribute('onclick', `Panel.removeAnswer(${i})`);
    });
  }

  // Feature 2: per-group answer management
  function addAnswerToGroup(intentKey) {
    const list = document.getElementById(`answers-list-${intentKey}`);
    if (!list) return;
    const idx = list.children.length;
    const div = document.createElement('div');
    div.className = 'answer-item';
    div.dataset.idx = idx;
    div.innerHTML = `<input type="text" class="ans-input" value=""><button class="btn-rm" onclick="Panel.removeAnswerFromGroup('${intentKey}',${idx})">×</button>`;
    list.appendChild(div);
  }

  function removeAnswerFromGroup(intentKey, idx) {
    const list = document.getElementById(`answers-list-${intentKey}`);
    if (!list) return;
    const items = list.querySelectorAll('.answer-item');
    if (items[idx]) items[idx].remove();
    list.querySelectorAll('.answer-item').forEach((item, i) => {
      item.dataset.idx = i;
      item.querySelector('.btn-rm').setAttribute('onclick', `Panel.removeAnswerFromGroup('${intentKey}',${i})`);
    });
  }

  function applyEdit() {
    if (!_currentKey) return;
    const fields = {};

    const q = document.getElementById('p-question');
    if (q) fields.question = q.value;

    const sit = document.getElementById('p-situation');
    if (sit) fields.situation = sit.value;

    const title = document.getElementById('p-title');
    if (title) fields.title = title.value;

    const guide = document.getElementById('p-guide');
    if (guide) fields.guide = guide.value;

    const mission = document.getElementById('p-mission');
    if (mission) fields.mission = mission.value;

    const isMission = document.getElementById('p-is-mission');
    if (isMission) fields.is_mission = isMission.checked;

    // Feature 2: collect per-accordion-group data
    const accordionGroups = document.querySelectorAll('.accordion-group');
    let groupsData = null;

    if (accordionGroups.length > 0) {
      groupsData = [];
      accordionGroups.forEach(group => {
        const intentKey = group.dataset.intentKey;
        const ewEl = group.querySelector('.p-essential');
        const answerInputs = group.querySelectorAll('.ans-input');
        const essential_word = ewEl
          ? ewEl.value.split(',').map(s => s.trim()).filter(Boolean)
          : [''];
        const answers = Array.from(answerInputs).map(i => i.value.trim()).filter(Boolean);
        groupsData.push({
          intentKey,
          essential_word: essential_word.length > 0 ? essential_word : [''],
          answers: answers.length > 0 ? answers : [''],
        });
      });
    } else {
      // Single group
      const ewEl = document.getElementById('p-essential');
      if (ewEl) {
        fields.essential_word = ewEl.value.split(',').map(s => s.trim()).filter(Boolean);
        if (fields.essential_word.length === 0) fields.essential_word = [''];
      }
      const answerInputs = document.querySelectorAll('#answers-list .ans-input');
      if (answerInputs.length > 0) {
        fields.answers = Array.from(answerInputs).map(i => i.value.trim()).filter(Boolean);
        if (fields.answers.length === 0) fields.answers = [''];
      }
    }

    NodeManager.applyPanelEdit(_currentKey, fields, groupsData);
    Toast.show('수정되었습니다.');
  }

  function addIntentGroup(key) {
    applyEdit();
    NodeManager.addIntentGroup(key);
    open(key);
  }

  function removeIntentGroup(key, intentKey) {
    const allIntents = NodeManager.getAllIntentsForKey(key);
    if (allIntents.length <= 1) {
      alert('마지막 분기는 삭제할 수 없습니다.');
      return;
    }
    if (!confirm(`Group을 삭제하시겠습니까?`)) return;
    applyEdit();
    NodeManager.removeIntentGroup(intentKey);
    Canvas.refreshConnectionsForNode(key);
    open(key);
  }

  function deleteCurrentNode() {
    if (!_currentKey) return;
    if (!confirm(`노드 #${_currentKey}을(를) 삭제하시겠습니까?`)) return;
    NodeManager.deleteNode(_currentKey);
    _currentKey = null;
  }

  function _esc(str) {
    return String(str)
      .replace(/&/g,'&amp;')
      .replace(/</g,'&lt;')
      .replace(/>/g,'&gt;')
      .replace(/"/g,'&quot;');
  }

  return {
    open, close,
    toggleAccordion, onNextNodeChange,
    addAnswer, removeAnswer,
    addAnswerToGroup, removeAnswerFromGroup,
    addIntentGroup, removeIntentGroup,
    applyEdit, deleteCurrentNode,
  };
})();


/* ── Toast notifications ── */
const Toast = (() => {
  let timer = null;
  function show(msg, type = 'success') {
    const el = document.getElementById('toast');
    el.textContent = msg;
    el.className = `show ${type}`;
    clearTimeout(timer);
    timer = setTimeout(() => { el.className = ''; }, 2500);
  }
  return { show };
})();
