"""
Piece Recognizer - Identifies chess pieces on each of the 64 squares.

Strategy:
  1. Determine each square's expected background color (light/dark)
  2. Detect piece presence via pixel intensity deviation
  3. Determine piece color (white vs black) by brightness analysis
  4. Classify piece type using silhouette height + width profile heuristics
  5. Optional: YOLO model for much higher accuracy when model is available

Output format: board[row][col] = 'wQ' | 'bN' | None
  row 0 = rank 8 (Black's back rank)
  row 7 = rank 1 (White's back rank)
  col 0 = file a, col 7 = file h
"""
import cv2
import numpy as np
import logging
from typing import Optional, List

logger = logging.getLogger(__name__)

BOARD_SIZE = 800
SQUARE_SIZE = BOARD_SIZE // 8

# Standard starting position as reference
STARTING_BOARD = [
    ['bR', 'bN', 'bB', 'bQ', 'bK', 'bB', 'bN', 'bR'],
    ['bP', 'bP', 'bP', 'bP', 'bP', 'bP', 'bP', 'bP'],
    [None] * 8,
    [None] * 8,
    [None] * 8,
    [None] * 8,
    ['wP', 'wP', 'wP', 'wP', 'wP', 'wP', 'wP', 'wP'],
    ['wR', 'wN', 'wB', 'wQ', 'wK', 'wB', 'wN', 'wR'],
]


class PieceRecognizer:
    def __init__(self):
        self._sq = SQUARE_SIZE
        self._light_color = None   # average BGR of empty light squares
        self._dark_color = None    # average BGR of empty dark squares
        self._calibrated = False
        self._yolo = None
        self._try_load_yolo()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def process_board(self, board_image: np.ndarray) -> List[List[Optional[str]]]:
        """
        Returns 8x8 list of piece codes or None.
        If YOLO available, uses it. Otherwise uses classical CV.
        """
        if self._yolo is not None:
            try:
                return self._detect_yolo(board_image)
            except Exception as e:
                logger.warning(f"YOLO inference failed: {e}, falling back to classical CV")

        if not self._calibrated:
            self._auto_calibrate(board_image)

        return self._detect_classical(board_image)

    def calibrate_from_empty(self, board_image: np.ndarray):
        """Calibrate using an image of the empty board."""
        self._calibrate_colors(board_image, assume_empty=True)
        self._calibrated = True

    def draw_board_state(self, board_image: np.ndarray,
                         board: List[List[Optional[str]]]) -> np.ndarray:
        """Annotate board image with detected pieces."""
        img = board_image.copy()
        s = self._sq
        font = cv2.FONT_HERSHEY_SIMPLEX

        for row in range(8):
            for col in range(8):
                piece = board[row][col]
                x1, y1 = col * s, row * s
                if piece:
                    color_flag = (255, 255, 255) if piece[0] == 'w' else (60, 60, 60)
                    border_col = (0, 0, 0) if piece[0] == 'w' else (200, 200, 200)
                    symbol = piece[1]
                    cx, cy = x1 + s // 2, y1 + s // 2
                    cv2.putText(img, symbol, (cx - 9, cy + 8), font, 0.7,
                                border_col, 4, cv2.LINE_AA)
                    cv2.putText(img, symbol, (cx - 9, cy + 8), font, 0.7,
                                color_flag, 2, cv2.LINE_AA)

        # Draw rank/file labels
        for i in range(8):
            cv2.putText(img, 'abcdefgh'[i], (i * s + 3, BOARD_SIZE - 3),
                        font, 0.28, (0, 200, 0), 1)
            cv2.putText(img, str(8 - i), (2, i * s + 12),
                        font, 0.28, (0, 200, 0), 1)
        return img

    # ------------------------------------------------------------------
    # Classical CV detection
    # ------------------------------------------------------------------

    def _auto_calibrate(self, board_image: np.ndarray):
        """Estimate empty-square colors from the board image itself."""
        self._calibrate_colors(board_image, assume_empty=False)
        self._calibrated = True

    def _calibrate_colors(self, board_image: np.ndarray, assume_empty: bool):
        """
        Estimate the average BGR for light/dark empty squares.
        If assume_empty=False, sample corners of each square (edges are less
        likely to have piece material).
        """
        s = self._sq
        light_samples, dark_samples = [], []

        for row in range(8):
            for col in range(8):
                is_light = (row + col) % 2 == 0
                y1, x1 = row * s, col * s

                if assume_empty:
                    patch = board_image[y1 + 2:y1 + s - 2, x1 + 2:x1 + s - 2]
                else:
                    # Sample only border pixels of the square (likely background)
                    border = 6
                    patch = np.vstack([
                        board_image[y1:y1 + border, x1:x1 + s].reshape(-1, 3),
                        board_image[y1 + s - border:y1 + s, x1:x1 + s].reshape(-1, 3),
                        board_image[y1:y1 + s, x1:x1 + border].reshape(-1, 3),
                        board_image[y1:y1 + s, x1 + s - border:x1 + s].reshape(-1, 3),
                    ])

                mean_color = patch.reshape(-1, 3).mean(axis=0)
                if is_light:
                    light_samples.append(mean_color)
                else:
                    dark_samples.append(mean_color)

        self._light_color = np.mean(light_samples, axis=0)
        self._dark_color = np.mean(dark_samples, axis=0)
        logger.debug(f"Calibrated: light={self._light_color}, dark={self._dark_color}")

    def _detect_classical(self, board_image: np.ndarray) -> List[List[Optional[str]]]:
        board = [[None] * 8 for _ in range(8)]
        gray = cv2.cvtColor(board_image, cv2.COLOR_BGR2GRAY)
        s = self._sq

        for row in range(8):
            for col in range(8):
                y1, x1 = row * s, col * s
                sq_gray = gray[y1:y1 + s, x1:x1 + s]
                sq_bgr = board_image[y1:y1 + s, x1:x1 + s]
                is_light_sq = (row + col) % 2 == 0

                occupied, piece_mask = self._is_occupied(sq_gray, sq_bgr, is_light_sq)
                if occupied:
                    piece_color = self._detect_piece_color(sq_bgr, piece_mask, is_light_sq)
                    piece_type = self._classify_piece_type(piece_mask, s)
                    if piece_type and piece_color:
                        board[row][col] = piece_color + piece_type
        return board

    def _is_occupied(self, sq_gray, sq_bgr, is_light_sq):
        """Return (bool, mask) for piece presence."""
        s = sq_gray.shape[0]
        # Use the center 60% of the square to avoid grid lines
        margin = int(s * 0.15)
        center = sq_gray[margin:s - margin, margin:s - margin]

        # Expected background brightness
        if self._light_color is not None:
            bg_color = self._light_color if is_light_sq else self._dark_color
            bg_brightness = float(np.mean([bg_color[0] * 0.114,
                                           bg_color[1] * 0.587,
                                           bg_color[2] * 0.299]))
        else:
            bg_brightness = 180 if is_light_sq else 80

        # Adaptive threshold to find foreground
        blurred = cv2.GaussianBlur(center, (3, 3), 0)
        thresh = cv2.adaptiveThreshold(blurred, 255,
                                       cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                       cv2.THRESH_BINARY_INV if is_light_sq else cv2.THRESH_BINARY,
                                       11, 8)

        # For dark squares with dark pieces, complement approach
        if not is_light_sq:
            _, thresh2 = cv2.threshold(blurred, int(bg_brightness) + 25, 255, cv2.THRESH_BINARY)
            thresh = cv2.bitwise_or(thresh, thresh2)

        # Morphological cleanup
        kernel = np.ones((3, 3), np.uint8)
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel)
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

        # Check if significant foreground exists (piece)
        foreground_ratio = np.sum(thresh > 0) / thresh.size
        occupied = foreground_ratio > 0.08

        # Build full-square mask
        full_mask = np.zeros_like(sq_gray)
        full_mask[margin:s - margin, margin:s - margin] = thresh

        return occupied, full_mask

    def _detect_piece_color(self, sq_bgr, piece_mask, is_light_sq) -> Optional[str]:
        """Determine 'w' or 'b' for white/black piece."""
        if piece_mask.sum() == 0:
            return None

        # Extract piece pixels
        piece_pixels = sq_bgr[piece_mask > 0]
        if len(piece_pixels) == 0:
            return None

        avg_brightness = float(np.mean(piece_pixels))

        # Threshold: white pieces are bright regardless of square color
        threshold = 140
        return 'w' if avg_brightness > threshold else 'b'

    def _classify_piece_type(self, piece_mask: np.ndarray, square_size: int) -> Optional[str]:
        """
        Classify piece type from binary mask using silhouette features.

        Features used:
          - height_ratio: normalized piece height
          - top_narrow: top section width relative to widest point
          - bottom_wide: base width relative to widest point
        """
        ys, xs = np.where(piece_mask > 0)
        if len(ys) == 0:
            return 'P'  # fallback

        y_min, y_max = int(ys.min()), int(ys.max())
        height = y_max - y_min
        if height < 2:
            return 'P'

        height_ratio = height / square_size

        # Width profile: split piece into 5 vertical bands
        band_h = max(1, height // 5)
        widths = []
        for b in range(5):
            y0 = y_min + b * band_h
            y1 = min(y_min + (b + 1) * band_h, y_max)
            band_mask = piece_mask[y0:y1, :]
            w = int(np.sum(band_mask > 0, axis=1).max()) if band_mask.size > 0 else 0
            widths.append(w)

        max_w = max(widths) if widths else 1

        # top_narrow: how narrow the top band (band 0 = topmost) is
        top_narrow = widths[0] / max_w if max_w > 0 else 0.5
        # mid_wide: middle band (band 2)
        mid_wide = widths[2] / max_w if max_w > 0 else 0.5
        # bottom_wide: base
        bottom_wide = widths[4] / max_w if max_w > 0 else 0.5

        # Decision tree based on height and shape
        if height_ratio < 0.42:
            return 'P'   # Pawn - shortest

        if height_ratio < 0.60:
            if top_narrow < 0.45 and mid_wide > 0.5:
                return 'N'   # Knight - medium, irregular head
            else:
                return 'R'   # Rook - medium, flat wide top

        if height_ratio < 0.72:
            if top_narrow < 0.35:
                return 'B'   # Bishop - tall, pointed top
            elif top_narrow > 0.60:
                return 'R'   # Wide-top rook
            else:
                return 'Q'   # Queen - tall, crown

        # Tall pieces: King or Queen
        if top_narrow < 0.40:
            return 'K'   # King with cross = narrower top
        return 'Q'

    # ------------------------------------------------------------------
    # YOLO detection (optional)
    # ------------------------------------------------------------------

    def _try_load_yolo(self):
        try:
            import config
            if not config.USE_YOLO:
                return
            from ultralytics import YOLO
            self._yolo = YOLO(config.YOLO_MODEL_PATH)
            logger.info("YOLO model loaded for piece detection")
        except Exception:
            self._yolo = None

    def _detect_yolo(self, board_image: np.ndarray) -> List[List[Optional[str]]]:
        import config
        board = [[None] * 8 for _ in range(8)]
        results = self._yolo(board_image, conf=config.YOLO_CONFIDENCE,
                             imgsz=config.YOLO_IMG_SIZE, verbose=False)

        s = SQUARE_SIZE
        for box in results[0].boxes:
            cls_id = int(box.cls[0])
            piece_code = config.YOLO_CLASS_MAP.get(cls_id)
            if not piece_code:
                continue
            # Find which square center falls in
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            col = min(7, int(cx / s))
            row = min(7, int(cy / s))
            board[row][col] = piece_code

        return board

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @staticmethod
    def starting_board() -> List[List[Optional[str]]]:
        return [list(row) for row in STARTING_BOARD]
