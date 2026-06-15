"""
Chess Vision AI - Configuration
"""
import os
import platform

# === CAMERA ===
DEFAULT_CAMERA_ID = 0
FRAME_WIDTH = 1280
FRAME_HEIGHT = 720
TARGET_FPS = 30

# === BOARD DETECTION ===
BOARD_SIZE = 800          # Warped board image (pixels)
SQUARE_SIZE = BOARD_SIZE // 8
MIN_BOARD_AREA_RATIO = 0.04
CORNER_SMOOTHING_ALPHA = 0.15
DETECTION_CONFIDENCE_THRESHOLD = 0.7

# === PIECE RECOGNITION ===
PIECE_PRESENCE_THRESHOLD = 30    # Pixel intensity delta to mark square occupied
STABLE_FRAMES_FOR_MOVE = 10     # Consecutive frames for move confirmation
MOTION_PIXEL_THRESHOLD = 2000   # Pixels changed = hand in frame

# === CHESS ENGINE ===
ANALYSIS_DEPTH = 20
ANALYSIS_TIME = 1.5
QUICK_DEPTH = 12


def find_stockfish():
    env_path = os.environ.get('STOCKFISH_PATH')
    if env_path and os.path.isfile(env_path):
        return env_path

    system = platform.system()
    if system == 'Windows':
        candidates = [
            r'C:\stockfish\stockfish.exe',
            r'C:\stockfish_16\stockfish-windows-x86-64.exe',
            r'C:\Program Files\Stockfish\stockfish.exe',
            os.path.join(os.path.dirname(__file__), 'engines', 'stockfish.exe'),
        ]
    elif system == 'Darwin':
        candidates = [
            '/opt/homebrew/bin/stockfish',
            '/usr/local/bin/stockfish',
            '/usr/bin/stockfish',
        ]
    else:
        candidates = [
            '/usr/games/stockfish',
            '/usr/bin/stockfish',
            '/usr/local/bin/stockfish',
            os.path.join(os.path.dirname(__file__), 'engines', 'stockfish'),
        ]

    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


STOCKFISH_PATH = find_stockfish()

# === YOLO (optional) ===
YOLO_MODEL_PATH = os.path.join(os.path.dirname(__file__), 'models', 'chess_pieces.pt')
USE_YOLO = os.path.exists(YOLO_MODEL_PATH)
YOLO_CONFIDENCE = 0.50
YOLO_IMG_SIZE = 640

# Class IDs produced by the roboflow chess YOLO model
YOLO_CLASS_MAP = {
    0: 'bB', 1: 'bK', 2: 'bN', 3: 'bP', 4: 'bQ', 5: 'bR',
    6: 'wB', 7: 'wK', 8: 'wN', 9: 'wP', 10: 'wQ', 11: 'wR',
}

# === SPANISH PIECE NAMES ===
PIECE_NAMES_ES = {
    'K': 'Rey', 'Q': 'Dama', 'R': 'Torre',
    'B': 'Alfil', 'N': 'Caballo', 'P': 'Peón',
}

PIECE_SYMBOLS = {
    'wK': '♔', 'wQ': '♕', 'wR': '♖', 'wB': '♗', 'wN': '♘', 'wP': '♙',
    'bK': '♚', 'bQ': '♛', 'bR': '♜', 'bB': '♝', 'bN': '♞', 'bP': '♟',
}

# === SERVER ===
HOST = '0.0.0.0'
PORT = 5000
DEBUG = False
SECRET_KEY = os.environ.get('SECRET_KEY', 'chess_vision_ai_2024_secret')

ENABLE_TTS = True
