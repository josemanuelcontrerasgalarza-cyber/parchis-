/**
 * Chess Vision AI - Frontend Application
 * Socket.IO real-time client + chessboard.js digital board + UI logic
 */

'use strict';

/* ── State ─────────────────────────────────────────────────────────── */
let socket;
let board;          // chessboard.js instance
let game;           // chess.js instance
let editorBoard;    // chessboard.js for the correction editor
let editorGame;     // chess.js for the editor

let selectedPiece = null;   // palette piece code ('wQ', 'bN', …)
let lastMoveFrom  = null;
let lastMoveTo    = null;
let fpsTimer      = 0;
let frameCount    = 0;
let cameraActive  = false;

/* ── Init ──────────────────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => {
  initChessBoard();
  initSocket();
  initEditorPalette();
});

function initChessBoard() {
  game = new Chess();

  const cfg = {
    draggable: false,
    position: 'start',
    pieceTheme: 'https://chessboardjs.com/img/chesspieces/wikipedia/{piece}.png',
  };

  board = Chessboard('chessboard', cfg);
  $(window).resize(() => board.resize());

  // Make the digital board interactive for manual moves
  Chessboard('chessboard', {
    ...cfg,
    draggable: true,
    onDrop: onBoardDrop,
    onSnapEnd: () => board.position(game.fen()),
  });

  board = Chessboard('chessboard', {
    ...cfg,
    draggable: true,
    onDragStart: onDragStart,
    onDrop: onBoardDrop,
    onSnapEnd: () => board.position(game.fen()),
  });
}

function onDragStart(src, piece) {
  if (game.game_over()) return false;
  return true;
}

function onBoardDrop(src, tgt) {
  if (src === tgt) return 'snapback';
  const move = game.move({ from: src, to: tgt, promotion: 'q' });
  if (move === null) return 'snapback';

  highlightLastMove(src, tgt);
  syncFenDisplay(game.fen());

  // Push move to server
  fetch('/api/game/set_fen', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ fen: game.fen() }),
  }).then(() => requestAnalysis());
}

/* ── Socket.IO ──────────────────────────────────────────────────────── */
function initSocket() {
  socket = io({ transports: ['websocket', 'polling'] });

  socket.on('connect', () => {
    setConnectionStatus(true);
    log('Conectado al servidor', 'good');
  });

  socket.on('disconnect', () => {
    setConnectionStatus(false);
    log('Desconectado del servidor', 'error');
  });

  socket.on('game_state', (data) => {
    applyFen(data.fen);
    renderHistory(data.history || []);
    updateTurnDisplay(data.turn);
    if (!data.stockfish_available) {
      log('Stockfish no disponible — análisis IA desactivado', 'warn');
    }
  });

  socket.on('camera_frame', (data) => {
    const img = document.getElementById('cameraFeed');
    img.src = 'data:image/jpeg;base64,' + data.image;

    // Hide overlay once frames arrive
    document.getElementById('boardOverlayMsg').style.display = 'none';

    // FPS counter
    frameCount++;
    const now = Date.now();
    if (now - fpsTimer >= 1000) {
      document.getElementById('fpsDisplay').textContent = frameCount + ' FPS';
      frameCount = 0;
      fpsTimer = now;
    }

    // Board detection chip
    const chip = document.getElementById('detectionStatus');
    if (data.board_detected) {
      chip.textContent = '✓ Detectado';
      chip.className = 'status-chip chip-green';
    } else {
      chip.textContent = 'Buscando…';
      chip.className = 'status-chip chip-yellow';
    }
  });

  socket.on('board_frame', (data) => {
    const img = document.getElementById('boardFeed');
    img.src = 'data:image/jpeg;base64,' + data.image;
    if (data.motion) {
      document.getElementById('boardFeedOverlay').style.display = 'block';
      document.getElementById('boardFeedOverlay').textContent = '✋ Movimiento detectado…';
    } else {
      document.getElementById('boardFeedOverlay').style.display = 'none';
    }
  });

  socket.on('move_detected', (data) => {
    log(`Movimiento detectado: ${data.move_san}`, 'good');
    applyFen(data.fen);
    renderHistory(data.history || []);
    updateTurnDisplay(data.turn);
    if (data.analysis) displayAnalysis(data.analysis);
    if (data.is_check && !data.is_checkmate) showToast('¡Jaque!', 'warning');
    if (data.is_checkmate) showToast('¡Jaque mate!', 'error');
  });

  socket.on('analysis_result', (data) => {
    displayAnalysis(data);
  });

  socket.on('position_updated', (data) => {
    applyFen(data.fen);
    if (data.history) renderHistory(data.history);
    log('Posición actualizada', 'info');
  });

  socket.on('new_game', (data) => {
    applyFen(data.fen);
    renderHistory([]);
    document.getElementById('aiMoveCard').style.display = 'none';
    document.getElementById('analysisRow').style.display = 'none';
    updateEvalBar(0);
    log('Nueva partida iniciada', 'good');
  });

  socket.on('game_over', (data) => {
    showToast(data.message, 'info');
    log(data.message, 'warn');
  });

  socket.on('error', (data) => {
    log(data.message, 'error');
  });
}

/* ── Camera ─────────────────────────────────────────────────────────── */
function startCamera() {
  const src = document.getElementById('cameraSource').value.trim() || '0';
  fetch('/api/camera/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ camera_id: src }),
  })
  .then(r => r.json())
  .then(d => {
    if (d.error) {
      showToast(d.error, 'error');
      log(d.error, 'error');
    } else {
      cameraActive = true;
      document.getElementById('btnStartCamera').disabled = true;
      document.getElementById('btnStopCamera').disabled = false;
      fpsTimer = Date.now();
      frameCount = 0;
      log(`Cámara iniciada (fuente: ${src})`, 'good');
      showToast('Cámara iniciada', 'success');
    }
  })
  .catch(e => { log('Error al iniciar cámara: ' + e, 'error'); });
}

function stopCamera() {
  fetch('/api/camera/stop', { method: 'POST' })
  .then(() => {
    cameraActive = false;
    document.getElementById('btnStartCamera').disabled = false;
    document.getElementById('btnStopCamera').disabled = true;
    document.getElementById('fpsDisplay').textContent = '-- FPS';
    document.getElementById('boardOverlayMsg').style.display = 'flex';
    log('Cámara detenida', 'info');
  });
}

/* ── Game actions ────────────────────────────────────────────────────── */
function newGame() {
  if (!confirm('¿Iniciar nueva partida? Se perderá el historial actual.')) return;
  fetch('/api/game/new', { method: 'POST' })
  .then(r => r.json())
  .then(d => {
    if (d.fen) {
      applyFen(d.fen);
      renderHistory([]);
      document.getElementById('aiMoveCard').style.display = 'none';
      document.getElementById('analysisRow').style.display = 'none';
      updateEvalBar(0);
      showToast('Nueva partida iniciada', 'success');
    }
  });
}

function requestAnalysis() {
  socket.emit('request_analysis', { fen: game.fen() });
  log('Solicitando análisis…', 'info');
}

function undoMove() {
  fetch('/api/game/undo', { method: 'POST' })
  .then(r => r.json())
  .then(d => {
    if (d.fen) {
      applyFen(d.fen);
      showToast('Movimiento deshecho', 'info');
    } else if (d.error) {
      showToast(d.error, 'warning');
    }
  });
}

function loadFen() {
  const fen = document.getElementById('fenInput').value.trim();
  if (!fen) return;
  fetch('/api/game/set_fen', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ fen }),
  })
  .then(r => r.json())
  .then(d => {
    if (d.error) {
      showToast('FEN inválido: ' + d.error, 'error');
    } else {
      applyFen(d.fen);
      showToast('Posición cargada', 'success');
    }
  });
}

function setStartPos() {
  document.getElementById('fenInput').value =
    'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  loadFen();
}

function copyFen() {
  const fen = document.getElementById('fenInput').value;
  navigator.clipboard.writeText(fen).then(() => showToast('FEN copiado', 'success'));
}

function calibrate() {
  fetch('/api/calibrate', { method: 'POST' })
  .then(r => r.json())
  .then(d => {
    showToast(d.message || d.error || 'Hecho', d.error ? 'error' : 'success');
    log(d.message || d.error, d.error ? 'error' : 'good');
  });
}

/* ── Board display helpers ──────────────────────────────────────────── */
function applyFen(fen) {
  try {
    game.load(fen);
    board.position(fen, false);
    syncFenDisplay(fen);
    updateTurnDisplay(game.turn() === 'w' ? 'white' : 'black');
  } catch (e) {
    console.warn('Invalid FEN:', fen);
  }
}

function syncFenDisplay(fen) {
  document.getElementById('fenInput').value = fen;
}

function highlightLastMove(from, to) {
  lastMoveFrom = from;
  lastMoveTo   = to;
  // chessboard.js doesn't have built-in highlight, use CSS
  document.querySelectorAll('.last-move-from,.last-move-to').forEach(el => {
    el.classList.remove('last-move-from', 'last-move-to');
  });
  const fromEl = document.querySelector(`[data-square="${from}"]`);
  const toEl   = document.querySelector(`[data-square="${to}"]`);
  if (fromEl) fromEl.classList.add('last-move-from');
  if (toEl)   toEl.classList.add('last-move-to');
}

function updateTurnDisplay(turn) {
  const txt = document.getElementById('turnText');
  const banner = document.getElementById('turnBanner');
  if (turn === 'white') {
    txt.textContent = 'Turno: Blancas ♙';
    banner.style.borderColor = 'rgba(255,255,255,.2)';
  } else {
    txt.textContent = 'Turno: Negras ♟';
    banner.style.borderColor = 'rgba(100,100,200,.3)';
  }
}

/* ── Analysis display ────────────────────────────────────────────────── */
function displayAnalysis(a) {
  if (!a) return;

  const aiCard  = document.getElementById('aiMoveCard');
  const aiText  = document.getElementById('aiMoveText');
  const aiBadge = document.getElementById('aiEvalBadge');
  const analysisRow = document.getElementById('analysisRow');

  // Verbose move
  if (a.best_move_verbose) {
    aiText.textContent = a.best_move_verbose;
    aiCard.style.display = 'flex';
  }

  // Evaluation
  const ev = a.evaluation || {};
  const pawns = ev.type === 'cp' ? (ev.pawns || 0) : 0;

  if (ev.type === 'mate') {
    const side  = ev.value > 0 ? 'Blancas' : 'Negras';
    aiBadge.textContent = `M${Math.abs(ev.value)}`;
    document.getElementById('evalLabel').textContent =
      `Mate en ${Math.abs(ev.value)} — ${side}`;
    updateEvalBar(ev.value > 0 ? 10 : -10);
  } else {
    aiBadge.textContent = ev.display || '0.00';
    const sideLabel = pawns > 0.15 ? ' ♙ Blancas mejor' :
                      pawns < -0.15 ? ' ♟ Negras mejor' : ' ≈ Posición igual';
    document.getElementById('evalLabel').textContent =
      `${ev.display || '0.00'}${sideLabel}`;
    updateEvalBar(pawns);
  }

  // Depth / nodes / PV
  if (a.depth) {
    document.getElementById('depthChip').textContent  = `Profundidad: ${a.depth}`;
    document.getElementById('nodesChip').textContent  =
      `Nodos: ${fmtNodes(a.nodes || 0)}`;
    document.getElementById('pvChip').textContent     =
      `Línea: ${(a.pv || []).join(' ')}`;
    analysisRow.style.display = 'flex';
  }

  log(`Análisis: ${a.best_move_verbose || a.best_move_san || '—'} (${ev.display || '?'})`, 'good');
}

function updateEvalBar(pawns) {
  const clamped = Math.max(-8, Math.min(8, pawns));
  const whitePct = 50 + (clamped / 8) * 50;
  document.getElementById('evalBarWhite').style.width = whitePct + '%';
  document.getElementById('evalBarBlack').style.width = (100 - whitePct) + '%';
}

function fmtNodes(n) {
  if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M';
  if (n >= 1e3) return (n / 1e3).toFixed(0) + 'K';
  return n.toString();
}

/* ── Move History ────────────────────────────────────────────────────── */
function renderHistory(history) {
  const container = document.getElementById('moveHistory');
  container.innerHTML = '';

  if (!history || history.length === 0) {
    container.innerHTML = '<div class="history-empty">Sin movimientos aún</div>';
    return;
  }

  // Group by pairs
  for (let i = 0; i < history.length; i++) {
    const entry = history[i];
    let html;

    if (entry.color === 'white') {
      const moveNum = Math.ceil((i + 1) / 2);
      html = `<div class="history-entry">
        <span class="history-num">${moveNum}.</span>
        <span class="history-move white-mv ${entry.is_checkmate ? 'mate' : entry.is_check ? 'check' : ''}"
              onclick="jumpToMove('${entry.fen}')">${entry.san}</span>
        <span></span>
      </div>`;
    } else {
      // append to last row if possible
      const rows = container.querySelectorAll('.history-entry');
      if (rows.length > 0) {
        const lastRow = rows[rows.length - 1];
        const lastSpan = lastRow.querySelector('span:last-child');
        if (lastSpan && lastSpan.textContent === '') {
          lastSpan.outerHTML =
            `<span class="history-move black-mv ${entry.is_checkmate ? 'mate' : entry.is_check ? 'check' : ''}"
                   onclick="jumpToMove('${entry.fen}')">${entry.san}</span>`;
          continue;
        }
      }
      html = `<div class="history-entry">
        <span class="history-num"></span>
        <span></span>
        <span class="history-move black-mv ${entry.is_checkmate ? 'mate' : entry.is_check ? 'check' : ''}"
              onclick="jumpToMove('${entry.fen}')">${entry.san}</span>
      </div>`;
    }

    container.insertAdjacentHTML('beforeend', html);
  }

  container.scrollTop = container.scrollHeight;
}

function jumpToMove(fen) {
  board.position(fen, false);
}

function clearHistory() {
  document.getElementById('moveHistory').innerHTML =
    '<div class="history-empty">Sin movimientos aún</div>';
}

/* ── Position Editor ─────────────────────────────────────────────────── */
const WHITE_PIECES = ['wK', 'wQ', 'wR', 'wB', 'wN', 'wP'];
const BLACK_PIECES = ['bK', 'bQ', 'bR', 'bB', 'bN', 'bP'];
const PIECE_SYMBOL = {
  wK:'♔', wQ:'♕', wR:'♖', wB:'♗', wN:'♘', wP:'♙',
  bK:'♚', bQ:'♛', bR:'♜', bB:'♝', bN:'♞', bP:'♟',
};
const PIECE_TO_CHESS_JS = { K:'K', Q:'Q', R:'R', B:'B', N:'N', P:'P' };

function initEditorPalette() {
  const wRow = document.getElementById('whitePalette');
  const bRow = document.getElementById('blackPalette');

  WHITE_PIECES.forEach(p => {
    const btn = document.createElement('button');
    btn.className = 'palette-piece';
    btn.title = p;
    btn.textContent = PIECE_SYMBOL[p];
    btn.onclick = () => selectPiece(p);
    btn.id = 'pal_' + p;
    wRow.appendChild(btn);
  });

  BLACK_PIECES.forEach(p => {
    const btn = document.createElement('button');
    btn.className = 'palette-piece';
    btn.title = p;
    btn.textContent = PIECE_SYMBOL[p];
    btn.onclick = () => selectPiece(p);
    btn.id = 'pal_' + p;
    bRow.appendChild(btn);
  });
}

function selectPiece(code) {
  selectedPiece = code;
  document.querySelectorAll('.palette-piece').forEach(b => b.classList.remove('active'));
  const btn = code ? document.getElementById('pal_' + code) :
                     document.getElementById('eraseBtn');
  if (btn) btn.classList.add('active');
}

function openEditor() {
  editorGame = new Chess(game.fen());

  const cfg = {
    draggable: false,
    position: game.fen(),
    pieceTheme: 'https://chessboardjs.com/img/chesspieces/wikipedia/{piece}.png',
    onSquareClick: onEditorSquareClick,
  };

  // Init editor board (re-create to clear)
  document.getElementById('editorBoard').innerHTML = '';
  editorBoard = Chessboard('editorBoard', { ...cfg, showNotation: true });

  // Set editor FEN preview
  document.getElementById('editorFenDisplay').textContent = game.fen();

  // Set turn radio
  const turn = game.turn();
  document.querySelector(`input[name="editorTurn"][value="${turn}"]`).checked = true;

  document.getElementById('editorModal').classList.add('open');
}

function onEditorSquareClick(square) {
  if (!editorGame) return;

  if (selectedPiece === null) {
    // Erase
    editorGame.remove(square);
  } else {
    const color = selectedPiece[0];  // 'w' or 'b'
    const type  = selectedPiece[1].toLowerCase();
    editorGame.put({ type, color: color === 'w' ? 'w' : 'b' }, square);
  }

  editorBoard.position(editorGame.fen(), false);

  // Update FEN preview (get raw FEN from position)
  const pos = editorBoard.fen();
  document.getElementById('editorFenDisplay').textContent = pos;
}

function closeEditor() {
  document.getElementById('editorModal').classList.remove('open');
  selectedPiece = null;
}

function applyCorrection() {
  if (!editorGame) return;

  const pos   = editorBoard.fen();    // position string from chessboard.js
  const turn  = document.querySelector('input[name="editorTurn"]:checked').value;

  // Build pieces dict from board position
  const pieces = {};
  const files = 'abcdefgh';
  const posRows = pos.split('/');
  let rowIdx = 0;

  for (const row of posRows) {
    let col = 0;
    for (const ch of row) {
      if (/\d/.test(ch)) {
        col += parseInt(ch);
      } else {
        const sq = files[col] + (8 - rowIdx);
        const color = ch === ch.toUpperCase() ? 'w' : 'b';
        pieces[sq] = color + ch.toUpperCase();
        col++;
      }
    }
    rowIdx++;
  }

  fetch('/api/game/correct', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pieces, turn }),
  })
  .then(r => r.json())
  .then(d => {
    if (d.error) {
      showToast(d.error, 'error');
    } else {
      applyFen(d.fen);
      closeEditor();
      showToast('Posición corregida', 'success');
      log('Posición corregida manualmente', 'good');
    }
  });
}

/* ── Connection status ────────────────────────────────────────────────── */
function setConnectionStatus(connected) {
  const dot  = document.getElementById('connectionDot');
  const text = document.getElementById('connectionText');
  if (connected) {
    dot.classList.add('connected');
    text.textContent = 'Conectado';
  } else {
    dot.classList.remove('connected');
    text.textContent = 'Sin conexión';
  }
}

/* ── Log ─────────────────────────────────────────────────────────────── */
function log(msg, level = 'info') {
  const container = document.getElementById('logContainer');
  const time = new Date().toTimeString().slice(0, 8);
  const div  = document.createElement('div');
  div.className = `log-entry log-${level}`;
  div.innerHTML = `<span class="log-time">${time}</span><span class="log-msg">${msg}</span>`;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;

  // Keep max 200 entries
  while (container.children.length > 200) {
    container.removeChild(container.firstChild);
  }
}

function clearLog() {
  document.getElementById('logContainer').innerHTML = '';
}

/* ── Toast ───────────────────────────────────────────────────────────── */
let _toastTimer;
function showToast(msg, type = 'info') {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className   = `toast ${type} show`;
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => { t.classList.remove('show'); }, 3500);
}
