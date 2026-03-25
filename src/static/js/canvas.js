/**
 * canvas.js — jsPlumb canvas management
 * Handles rendering nodes/edges from JSON, pan/zoom, and connection logic.
 */
const Canvas = (() => {
  let jsPlumbInstance = null;
  let _selectedConn = null;
  let _isRendering = false;
  let scale = 1;
  let panX = 40, panY = 40;
  let isPanning = false;
  let panStart = { x: 0, y: 0 };
  let canvasEl, wrapperEl;

  const GRID_X = 280;
  const GRID_Y = 160;

  function init() {
    wrapperEl = document.getElementById('canvas-wrapper');
    canvasEl  = document.getElementById('canvas');
    const edgeDelBtn = document.getElementById('edge-delete-btn');

    jsPlumbInstance = jsPlumb.getInstance({
      Container: canvasEl,
      Connector: ['Bezier', { curviness: 50 }],
      Endpoint: ['Dot', { radius: 5 }],
      EndpointStyle: { fill: '#2980b9', stroke: '#fff', strokeWidth: 1 },
      PaintStyle: { stroke: '#6c8ebf', strokeWidth: 2 },
      HoverPaintStyle: { stroke: '#f39c12', strokeWidth: 3 },
      ConnectionOverlays: [
        ['Arrow', { width: 10, length: 10, location: 1 }],
      ],
    });

    jsPlumbInstance.bind('connection', (info) => {
      if (_isRendering) return;
      const srcId = info.sourceId.replace('node-', '');
      const tgtId = info.targetId.replace('node-', '');
      NodeManager.addEdge(srcId, tgtId);
    });

    jsPlumbInstance.bind('connectionDetached', (info) => {
      if (_isRendering) return;
      const srcId = info.sourceId.replace('node-', '');
      const tgtId = info.targetId.replace('node-', '');
      NodeManager.removeEdge(srcId, tgtId);
    });

    jsPlumbInstance.bind('connectionMoved', (info) => {
      if (_isRendering) return;
      const oldSrc = info.originalSourceId.replace('node-', '');
      const oldTgt = info.originalTargetId.replace('node-', '');
      const newSrc = info.newSourceId.replace('node-', '');
      const newTgt = info.newTargetId.replace('node-', '');
      NodeManager.removeEdge(oldSrc, oldTgt);
      NodeManager.addEdge(newSrc, newTgt);
    });

    jsPlumbInstance.bind('click', (conn, event) => {
      if (_selectedConn && _selectedConn !== conn) {
        _selectedConn.setPaintStyle({ stroke: '#6c8ebf', strokeWidth: 2 });
      }
      _selectedConn = conn;
      conn.setPaintStyle({ stroke: '#e74c3c', strokeWidth: 3 });
      edgeDelBtn.style.left = `${event.clientX + 8}px`;
      edgeDelBtn.style.top  = `${event.clientY - 16}px`;
      edgeDelBtn.style.display = 'block';
    });

    document.addEventListener('keydown', (e) => {
      if ((e.key === 'Delete' || e.key === 'Backspace') && _selectedConn) {
        const srcId = _selectedConn.sourceId.replace('node-', '');
        const tgtId = _selectedConn.targetId.replace('node-', '');
        NodeManager.removeEdge(srcId, tgtId);
        jsPlumbInstance.deleteConnection(_selectedConn);
        _selectedConn = null;
        edgeDelBtn.style.display = 'none';
      }
    });

    edgeDelBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      if (!_selectedConn) return;
      const srcId = _selectedConn.sourceId.replace('node-', '');
      const tgtId = _selectedConn.targetId.replace('node-', '');
      NodeManager.removeEdge(srcId, tgtId);
      jsPlumbInstance.deleteConnection(_selectedConn);
      _selectedConn = null;
      edgeDelBtn.style.display = 'none';
    });

    _initPan();
    _applyTransform();
  }

  function _applyTransform() {
    canvasEl.style.transform = `translate(${panX}px, ${panY}px) scale(${scale})`;
  }

  function _initPan() {
    canvasEl.addEventListener('mousedown', (e) => {
      if (e.target === canvasEl && _selectedConn) {
        _selectedConn.setPaintStyle({ stroke: '#6c8ebf', strokeWidth: 2 });
        _selectedConn = null;
        document.getElementById('edge-delete-btn').style.display = 'none';
      }
    });

    wrapperEl.addEventListener('mousedown', (e) => {
      if (e.target !== wrapperEl && e.target !== canvasEl) return;
      if (e.button !== 0) return;
      isPanning = true;
      panStart = { x: e.clientX - panX, y: e.clientY - panY };
      wrapperEl.style.cursor = 'grabbing';
    });

    window.addEventListener('mousemove', (e) => {
      if (!isPanning) return;
      panX = e.clientX - panStart.x;
      panY = e.clientY - panStart.y;
      _applyTransform();
    });

    window.addEventListener('mouseup', () => {
      isPanning = false;
      wrapperEl.style.cursor = '';
    });

    wrapperEl.addEventListener('wheel', (e) => {
      e.preventDefault();
      const delta = e.deltaY > 0 ? -0.1 : 0.1;
      setZoom(Math.max(0.2, Math.min(2.5, scale + delta)));
    }, { passive: false });
  }

  function setZoom(z) {
    scale = z;
    _applyTransform();
    jsPlumbInstance.setZoom(scale);
  }

  function zoomIn()  { setZoom(Math.min(2.5, scale + 0.15)); }
  function zoomOut() { setZoom(Math.max(0.2, scale - 0.15)); }

  function fitToView(nodes) {
    if (!nodes || nodes.length === 0) return;
    const padding = 60;
    const xs = nodes.map(n => n.x);
    const ys = nodes.map(n => n.y);
    const minX = Math.min(...xs), minY = Math.min(...ys);
    const maxX = Math.max(...xs) + 240, maxY = Math.max(...ys) + 140;

    const wW = wrapperEl.clientWidth;
    const wH = wrapperEl.clientHeight;
    const cW = maxX - minX + padding * 2;
    const cH = maxY - minY + padding * 2;

    const newScale = Math.min(wW / cW, wH / cH, 1.5);
    scale = newScale;
    panX = (wW - cW * newScale) / 2 - minX * newScale + padding * newScale;
    panY = (wH - cH * newScale) / 2 - minY * newScale + padding * newScale;
    _applyTransform();
    jsPlumbInstance.setZoom(scale);
  }

  /** Convert inform.json → node positions using a simple layered layout */
  function computeLayout(questionInfo, intentNum) {
    const adjacency = {};
    Object.values(intentNum).forEach(intent => {
      const src = intent.question_index;
      Object.keys(intent.next_question || {}).forEach(tgt => {
        if (!adjacency[src]) adjacency[src] = [];
        if (!adjacency[src].includes(tgt)) adjacency[src].push(tgt);
      });
    });

    const depths = {};
    const queue = ['-1'];
    depths['-1'] = 0;
    while (queue.length) {
      const cur = queue.shift();
      (adjacency[cur] || []).forEach(next => {
        if (depths[next] === undefined) {
          depths[next] = depths[cur] + 1;
          queue.push(next);
        }
      });
    }
    const maxDepth = Math.max(...Object.values(depths), 0);
    depths['-2'] = maxDepth + 1;

    const colCount = {};
    const positions = {};
    const allKeys = Object.keys(questionInfo);

    allKeys.forEach(key => {
      const col = depths[key] !== undefined ? depths[key] : maxDepth + 2;
      const row = colCount[col] || 0;
      colCount[col] = row + 1;
      positions[key] = { x: col * GRID_X + 60, y: row * GRID_Y + 60 };
    });

    return positions;
  }

  /** Build edge-label map: "src→tgt" -> label string (e.g. "G1") */
  function _buildEdgeLabels(intentNum) {
    const srcGroups = {};
    Object.entries(intentNum).forEach(([k, intent]) => {
      const src = intent.question_index;
      if (!srcGroups[src]) srcGroups[src] = [];
      srcGroups[src].push(intent);
    });
    const labels = {};
    Object.entries(srcGroups).forEach(([src, groups]) => {
      if (groups.length > 1) {
        groups.forEach((intent, i) => {
          Object.keys(intent.next_question || {}).forEach(tgt => {
            labels[`${src}→${tgt}`] = `G${i + 1}`;
          });
        });
      }
    });
    return labels;
  }

  /** Render all nodes and edges from inform.json data */
  function renderData(data) {
    _isRendering = true;
    clear();
    NodeManager.loadData(data);
    const { question_info, intent_num } = data;
    const positions = computeLayout(question_info, intent_num);
    const edgeLabels = _buildEdgeLabels(intent_num);

    jsPlumbInstance.batch(() => {
      Object.entries(question_info).forEach(([key, info]) => {
        const pos = positions[key] || { x: 60, y: 60 };
        NodeManager.createNodeEl(key, info, pos.x, pos.y);
      });

      Object.keys(question_info).forEach(key => {
        const el = document.getElementById(`node-${key}`);
        if (el) {
          jsPlumbInstance.draggable(el, { grid: [10, 10] });
          _setupNodeEndpoints(el);
        }
      });

      const drawn = new Set();
      Object.values(intent_num).forEach(intent => {
        const src = intent.question_index;
        Object.keys(intent.next_question || {}).forEach(tgt => {
          const edgeKey = `${src}→${tgt}`;
          if (drawn.has(edgeKey)) return;
          drawn.add(edgeKey);
          const srcEl = document.getElementById(`node-${src}`);
          const tgtEl = document.getElementById(`node-${tgt}`);
          if (srcEl && tgtEl) {
            _connect(src, tgt, edgeLabels[edgeKey] || null);
          }
        });
      });
    });

    setTimeout(() => {
      _isRendering = false;
      const nodeList = Object.keys(question_info).map(key => positions[key] || { x: 60, y: 60 });
      fitToView(nodeList);
    }, 100);
  }

  function _setupNodeEndpoints(el) {
    jsPlumbInstance.makeSource(el, {
      filter: '.node-connect-handle',
      anchor: 'Right',
      maxConnections: -1,
      deleteEndpointsOnDetach: true,
      endpoint: ['Dot', { radius: 5 }],
      paintStyle: { fill: '#2980b9', stroke: '#fff', strokeWidth: 1 },
    });
    jsPlumbInstance.makeTarget(el, {
      anchor: 'Left',
      maxConnections: -1,
      deleteEndpointsOnDetach: true,
      endpoint: ['Dot', { radius: 5 }],
      paintStyle: { fill: '#2980b9', stroke: '#fff', strokeWidth: 1 },
    });
  }

  function _connect(srcKey, tgtKey, label) {
    const overlays = [
      ['Arrow', { width: 10, length: 10, location: 1 }],
    ];
    if (label) {
      overlays.push(['Label', { label, location: 0.5, cssClass: 'edge-label' }]);
    }
    try {
      jsPlumbInstance.connect({
        source: `node-${srcKey}`,
        target: `node-${tgtKey}`,
        anchors: ['Right', 'Left'],
        detachable: true,
        deleteEndpointsOnDetach: true,
        overlays,
      });
    } catch (e) {
      // silently skip duplicate or missing nodes
    }
  }

  /** Feature 3: refresh all connections for a source node after dropdown change */
  function refreshConnectionsForNode(srcKey) {
    if (_isRendering) return;
    _isRendering = true;

    // Remove all existing connections from this source
    const conns = jsPlumbInstance.getConnections({ source: `node-${srcKey}` });
    conns.forEach(c => jsPlumbInstance.deleteConnection(c));

    // Re-build from updated intents
    const intents = NodeManager.getAllIntentsForKey(srcKey);
    const hasMultiple = intents.length > 1;
    const drawn = new Set();

    intents.forEach(({ data }, i) => {
      Object.keys(data.next_question || {}).forEach(tgt => {
        if (drawn.has(tgt)) return;
        drawn.add(tgt);
        const srcEl = document.getElementById(`node-${srcKey}`);
        const tgtEl = document.getElementById(`node-${tgt}`);
        if (srcEl && tgtEl) {
          _connect(srcKey, tgt, hasMultiple ? `G${i + 1}` : null);
        }
      });
    });

    jsPlumbInstance.repaintEverything();
    _isRendering = false;
  }

  function addNodeToCanvas(key, info, x, y) {
    jsPlumbInstance.batch(() => {
      NodeManager.createNodeEl(key, info, x, y);
      const el = document.getElementById(`node-${key}`);
      if (el) {
        jsPlumbInstance.draggable(el, { grid: [10, 10] });
        _setupNodeEndpoints(el);
      }
    });
  }

  function removeNodeFromCanvas(key) {
    const el = document.getElementById(`node-${key}`);
    if (!el) return;
    jsPlumbInstance.remove(el);
  }

  function connectNodes(srcKey, tgtKey) {
    _connect(srcKey, tgtKey, null);
  }

  function getConnections() {
    return jsPlumbInstance.getConnections().map(c => ({
      source: c.sourceId.replace('node-', ''),
      target: c.targetId.replace('node-', ''),
    }));
  }

  function repaint() {
    jsPlumbInstance.repaintEverything();
  }

  function clear() {
    jsPlumbInstance.reset();
    canvasEl.innerHTML = '';
  }

  return {
    init, renderData, addNodeToCanvas, removeNodeFromCanvas,
    connectNodes, getConnections, repaint, zoomIn, zoomOut,
    fitToView, refreshConnectionsForNode,
  };
})();
