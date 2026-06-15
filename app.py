"""
Chess Vision AI - Main Flask Application
Real-time chess board detection, piece recognition, and Stockfish analysis.

Usage: python app.py
Then open http://localhost:5000 in your browser.
"""
import os
import sys
import cv2
import base64
import threading
import time
import logging
import numpy as np
from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO, emit

import config
from src.camera_manager import CameraManager
from src.board_detector import BoardDetector
from src.piece_recognizer import PieceRecognizer
from src.chess_engine import ChessEngine
from src.game_state import GameState
from src.move_tracker import MoveTracker

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
)
logger = logging.getLogger(__name__)

# ── Flask + SocketIO ────────────────────────────────────────────────────────
app = Flask(__name__)
app.config['SECRET_KEY'] = config.SECRET_KEY
socketio = SocketIO(
    app,
    cors_allowed_origins='*',
    async_mode='threading',
    logger=False,
    engineio_logger=False,
)

# ── Singletons ──────────────────────────────────────────────────────────────
camera = CameraManager()
board_detector = BoardDetector(board_size=config.BOARD_SIZE)
piece_recognizer = PieceRecognizer()
game_state = GameState()
move_tracker = MoveTracker()

chess_engine: ChessEngine | None = None
if config.STOCKFISH_PATH:
    try:
        chess_engine = ChessEngine(config.STOCKFISH_PATH)
    except Exception as e:
        logger.warning(f"Stockfish unavailable: {e}")

# ── Processing loop state ───────────────────────────────────────────────────
_is_running = False
_processing_thread: threading.Thread | None = None
_frame_counter = 0
_analysis_pending = False
_analysis_lock = threading.Lock()


def _processing_loop():
    """Background thread: capture → detect → recognise → emit."""
    global _frame_counter, _is_running

    while _is_running:
        frame = camera.get_frame()
        if frame is None:
            time.sleep(0.02)
            continue

        _frame_counter += 1

        # ── Board detection ──────────────────────────────────────────────
        board_image, corners = board_detector.process_frame(frame)
        overlay = board_detector.draw_overlay(frame, corners)

        # Encode and emit camera frame (every frame, lower quality)
        _, cam_buf = cv2.imencode('.jpg', overlay, [cv2.IMWRITE_JPEG_QUALITY, 55])
        socketio.emit('camera_frame', {
            'image': base64.b64encode(cam_buf).decode(),
            'board_detected': board_image is not None,
        })

        if board_image is None:
            time.sleep(0.03)
            continue

        # ── Piece recognition (every 3rd frame to save CPU) ─────────────
        if _frame_counter % 3 == 0:
            current_board = piece_recognizer.process_board(board_image)

            # ── Motion detection ─────────────────────────────────────────
            has_motion = move_tracker.detect_motion(board_image)

            if not has_motion:
                move_result = move_tracker.update(current_board)

                if move_result and move_result.get('confirmed'):
                    _handle_move(move_result)

            # ── Emit annotated board view ────────────────────────────────
            annotated = piece_recognizer.draw_board_state(board_image, current_board)
            annotated = board_detector.draw_grid(annotated)
            _, bd_buf = cv2.imencode('.jpg', annotated, [cv2.IMWRITE_JPEG_QUALITY, 65])
            socketio.emit('board_frame', {
                'image': base64.b64encode(bd_buf).decode(),
                'motion': has_motion,
            })

        time.sleep(0.03)   # ~30 FPS cap


def _handle_move(move_result: dict):
    """Apply detected move, run Stockfish, and push updates to the client."""
    from_sq = move_result['from_sq']
    to_sq = move_result['to_sq']

    san = game_state.apply_detected_move(from_sq, to_sq)
    if not san:
        return   # illegal move, skip

    # Sync move_tracker to the authoritative game state
    move_tracker.set_stable_board(game_state.board_to_array())

    analysis = {}
    if chess_engine:
        try:
            analysis = chess_engine.analyze(
                game_state.get_fen(),
                depth=config.ANALYSIS_DEPTH,
                time_limit=config.ANALYSIS_TIME,
            )
        except Exception as e:
            logger.error(f"Analysis error: {e}")

    socketio.emit('move_detected', {
        'move_san': san,
        'move_uci': from_sq + to_sq,
        'fen': game_state.get_fen(),
        'turn': game_state.get_turn(),
        'history': game_state.get_history(),
        'analysis': analysis,
        'is_check': game_state.is_check(),
        'is_checkmate': game_state.is_checkmate(),
        'is_stalemate': game_state.is_stalemate(),
    })

    if game_state.is_checkmate():
        winner = 'Blancas' if game_state.get_turn() == 'black' else 'Negras'
        socketio.emit('game_over', {'message': f'¡Jaque mate! Ganan las {winner}'})
    elif game_state.is_stalemate():
        socketio.emit('game_over', {'message': 'Tablas por ahogado'})


# ── Routes ──────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html',
                           stockfish_available=chess_engine is not None,
                           stockfish_path=config.STOCKFISH_PATH or 'No encontrado',
                           use_yolo=config.USE_YOLO)


@app.route('/api/camera/start', methods=['POST'])
def camera_start():
    global _is_running, _processing_thread
    data = request.get_json() or {}
    source = data.get('camera_id', config.DEFAULT_CAMERA_ID)

    # Support numeric or URL
    if isinstance(source, str):
        try:
            source = int(source)
        except ValueError:
            pass  # keep as string (IP camera URL)

    if not camera.start(source):
        return jsonify({'error': 'No se pudo abrir la cámara. '
                                 'Verifica que esté conectada y no en uso.'}), 500

    _is_running = True
    _processing_thread = threading.Thread(target=_processing_loop, daemon=True)
    _processing_thread.start()
    return jsonify({'status': 'ok', 'source': str(source)})


@app.route('/api/camera/stop', methods=['POST'])
def camera_stop():
    global _is_running
    _is_running = False
    camera.stop()
    return jsonify({'status': 'ok'})


@app.route('/api/game/new', methods=['POST'])
def new_game():
    game_state.reset()
    move_tracker.reset()
    socketio.emit('new_game', {
        'fen': game_state.get_fen(),
        'history': [],
    })
    return jsonify({'status': 'ok', 'fen': game_state.get_fen()})


@app.route('/api/game/analyze', methods=['POST'])
def analyze():
    if not chess_engine:
        return jsonify({'error': 'Stockfish no disponible'}), 503
    data = request.get_json() or {}
    fen = data.get('fen') or game_state.get_fen()
    depth = int(data.get('depth', config.ANALYSIS_DEPTH))
    result = chess_engine.analyze(fen, depth=depth, time_limit=config.ANALYSIS_TIME)
    return jsonify(result)


@app.route('/api/game/set_fen', methods=['POST'])
def set_fen():
    data = request.get_json() or {}
    fen = data.get('fen', '').strip()
    if not fen:
        return jsonify({'error': 'FEN vacío'}), 400
    try:
        import chess as _chess
        _chess.Board(fen)   # validation
        game_state.set_fen(fen)
        move_tracker.reset()
        move_tracker.set_stable_board(game_state.board_to_array())
        socketio.emit('position_updated', {'fen': game_state.get_fen()})
        return jsonify({'status': 'ok', 'fen': game_state.get_fen()})
    except Exception as e:
        return jsonify({'error': f'FEN inválido: {e}'}), 400


@app.route('/api/game/correct', methods=['POST'])
def correct_position():
    """Accept pieces dict from the visual editor and update position."""
    data = request.get_json() or {}
    pieces = data.get('pieces', {})
    turn = data.get('turn', 'w')
    try:
        game_state.set_from_pieces(pieces, turn)
        move_tracker.reset()
        move_tracker.set_stable_board(game_state.board_to_array())
        socketio.emit('position_updated', {'fen': game_state.get_fen()})
        return jsonify({'status': 'ok', 'fen': game_state.get_fen()})
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@app.route('/api/game/undo', methods=['POST'])
def undo():
    if game_state.undo_last_move():
        move_tracker.set_stable_board(game_state.board_to_array())
        socketio.emit('position_updated', {
            'fen': game_state.get_fen(),
            'history': game_state.get_history(),
        })
        return jsonify({'status': 'ok', 'fen': game_state.get_fen()})
    return jsonify({'error': 'No hay movimientos para deshacer'}), 400


@app.route('/api/game/status', methods=['GET'])
def game_status():
    return jsonify({
        'fen': game_state.get_fen(),
        'turn': game_state.get_turn(),
        'history': game_state.get_history(),
        'is_check': game_state.is_check(),
        'is_checkmate': game_state.is_checkmate(),
        'is_stalemate': game_state.is_stalemate(),
        'camera_active': camera.is_active(),
        'stockfish_available': chess_engine is not None,
    })


@app.route('/api/calibrate', methods=['POST'])
def calibrate():
    """Trigger board color calibration from the current frame."""
    frame = camera.get_frame()
    if frame is None:
        return jsonify({'error': 'Cámara no activa'}), 400
    board_image, _ = board_detector.process_frame(frame)
    if board_image is None:
        return jsonify({'error': 'Tablero no detectado'}), 400
    piece_recognizer.calibrate_from_empty(board_image)
    return jsonify({'status': 'ok', 'message': 'Calibración completa'})


# ── SocketIO events ─────────────────────────────────────────────────────────

@socketio.on('connect')
def on_connect():
    emit('game_state', {
        'fen': game_state.get_fen(),
        'history': game_state.get_history(),
        'turn': game_state.get_turn(),
        'stockfish_available': chess_engine is not None,
        'yolo_active': config.USE_YOLO,
    })


@socketio.on('request_analysis')
def on_request_analysis(data=None):
    fen = (data or {}).get('fen') or game_state.get_fen()
    if chess_engine:
        result = chess_engine.analyze(fen)
        emit('analysis_result', result)
    else:
        emit('error', {'message': 'Stockfish no disponible'})


@socketio.on('init_position')
def on_init_position(data=None):
    """Client requests standard starting position."""
    game_state.reset()
    move_tracker.reset()
    # If board is detected, sync tracker with starting position
    arr = game_state.board_to_array()
    move_tracker.set_stable_board(arr)
    emit('game_state', {
        'fen': game_state.get_fen(),
        'history': [],
        'turn': 'white',
    })


# ── Entry point ─────────────────────────────────────────────────────────────

if __name__ == '__main__':
    logger.info("=" * 60)
    logger.info("  Chess Vision AI")
    logger.info("=" * 60)
    logger.info(f"  Stockfish : {config.STOCKFISH_PATH or '⚠ NO ENCONTRADO'}")
    logger.info(f"  YOLO      : {'Activo' if config.USE_YOLO else 'No disponible (usando CV clásico)'}")
    logger.info(f"  URL       : http://localhost:{config.PORT}")
    logger.info("=" * 60)

    socketio.run(
        app,
        host=config.HOST,
        port=config.PORT,
        debug=config.DEBUG,
        allow_unsafe_werkzeug=True,
        use_reloader=False,
    )
