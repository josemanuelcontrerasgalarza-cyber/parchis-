"""
Board Detector - Locates and perspective-corrects the chess board in video frames.

Algorithm:
  1. CLAHE contrast enhancement
  2. Canny edge detection
  3. Contour-based quadrilateral detection (largest quad = board)
  4. Perspective warp to fixed-size square
  5. Temporal smoothing of corner positions
  6. Checkerboard pattern validation
"""
import cv2
import numpy as np
import logging
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

BOARD_SIZE = 800
SQUARE_SIZE = BOARD_SIZE // 8


class BoardDetector:
    def __init__(self, board_size: int = BOARD_SIZE):
        self.board_size = board_size
        self.square_size = board_size // 8
        self._corners_smooth = None       # smoothed corners (float32 4x2)
        self._transform_matrix = None
        self._detection_count = 0
        self._fail_count = 0
        self._clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def process_frame(self, frame: np.ndarray) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
        """
        Returns (board_image, corners) where board_image is perspective-corrected
        800x800 and corners are the 4 detected board corners in original frame.
        Returns (None, None) if board not found.
        """
        corners = self._detect_corners(frame)

        if corners is not None:
            self._update_smooth_corners(corners)
            self._fail_count = 0
            self._detection_count += 1
        else:
            self._fail_count += 1
            # Keep last corners for up to 15 frames
            if self._fail_count > 15:
                self._corners_smooth = None

        if self._corners_smooth is None:
            return None, None

        board_image = self._warp(frame, self._corners_smooth)

        # Validate the warped image looks like a checkerboard
        if not self._validate_checkerboard(board_image):
            # Try 90-degree rotation
            rotated_corners = self._rotate_corners_90(self._corners_smooth)
            board_rotated = self._warp(frame, rotated_corners)
            if self._validate_checkerboard(board_rotated):
                self._corners_smooth = rotated_corners
                board_image = board_rotated

        return board_image, self._corners_smooth.astype(np.int32)

    def draw_overlay(self, frame: np.ndarray, corners) -> np.ndarray:
        """Draw detection outline on original frame."""
        img = frame.copy()
        if corners is not None:
            pts = np.array(corners, dtype=np.int32).reshape(-1, 1, 2)
            cv2.polylines(img, [pts], True, (0, 255, 0), 3)
            for pt in corners:
                cv2.circle(img, tuple(pt.astype(int).ravel()[:2]), 10, (0, 80, 255), -1)
            # Label
            cv2.putText(img, "Tablero detectado", (15, 35),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)
        else:
            cv2.putText(img, "Buscando tablero...", (15, 35),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 120, 255), 2)
        return img

    def get_square_image(self, board_image: np.ndarray, row: int, col: int) -> np.ndarray:
        """Extract a single square (row 0=rank8, col 0=file a)."""
        s = self.square_size
        y1, y2 = row * s, (row + 1) * s
        x1, x2 = col * s, (col + 1) * s
        return board_image[y1:y2, x1:x2]

    def draw_grid(self, board_image: np.ndarray) -> np.ndarray:
        img = board_image.copy()
        s = self.square_size
        for i in range(9):
            pos = i * s
            cv2.line(img, (pos, 0), (pos, self.board_size), (0, 200, 0), 1)
            cv2.line(img, (0, pos), (self.board_size, pos), (0, 200, 0), 1)
        files = 'abcdefgh'
        ranks = '87654321'
        for i in range(8):
            cv2.putText(img, files[i], (i * s + 3, self.board_size - 4),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 0), 1)
            cv2.putText(img, ranks[i], (2, i * s + 14),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 0), 1)
        return img

    def set_manual_corners(self, corners: np.ndarray):
        """Allow user to manually set corner points."""
        self._corners_smooth = corners.astype(np.float32)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _detect_corners(self, frame: np.ndarray) -> Optional[np.ndarray]:
        # Resize for speed
        h, w = frame.shape[:2]
        scale = min(640 / w, 480 / h)
        small = cv2.resize(frame, (int(w * scale), int(h * scale)))

        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        gray = self._clahe.apply(gray)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        # Canny with auto thresholds
        median_val = float(np.median(blurred))
        lo = max(0, int(0.67 * median_val))
        hi = min(255, int(1.33 * median_val))
        edges = cv2.Canny(blurred, lo, hi)
        edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)

        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        min_area = small.shape[0] * small.shape[1] * 0.04
        best = None
        best_area = 0

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area or area < best_area:
                continue
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.025 * peri, True)
            if len(approx) == 4:
                # Check convexity and aspect ratio
                rect = cv2.boundingRect(approx)
                aspect = rect[2] / max(rect[3], 1)
                if 0.5 < aspect < 2.0:
                    best = approx.reshape(4, 2).astype(np.float32)
                    best_area = area

        if best is None:
            return None

        # Scale back to original frame coordinates
        best /= scale
        return self._order_corners(best)

    def _order_corners(self, pts: np.ndarray) -> np.ndarray:
        """Order: TL, TR, BR, BL."""
        s = pts.sum(axis=1)
        d = np.diff(pts, axis=1).ravel()
        ordered = np.zeros((4, 2), dtype=np.float32)
        ordered[0] = pts[np.argmin(s)]   # TL
        ordered[2] = pts[np.argmax(s)]   # BR
        ordered[1] = pts[np.argmin(d)]   # TR
        ordered[3] = pts[np.argmax(d)]   # BL
        return ordered

    def _update_smooth_corners(self, corners: np.ndarray, alpha: float = 0.15):
        if self._corners_smooth is None:
            self._corners_smooth = corners.copy()
        else:
            self._corners_smooth = (1 - alpha) * self._corners_smooth + alpha * corners

    def _warp(self, frame: np.ndarray, corners: np.ndarray) -> np.ndarray:
        sz = self.board_size
        dst = np.array([[0, 0], [sz, 0], [sz, sz], [0, sz]], dtype=np.float32)
        M = cv2.getPerspectiveTransform(corners.astype(np.float32), dst)
        self._transform_matrix = M
        warped = cv2.warpPerspective(frame, M, (sz, sz))
        return warped

    def _validate_checkerboard(self, board_image: np.ndarray) -> bool:
        """
        Light validation: the center 4x4 of the board should show
        alternating light/dark squares.
        """
        gray = cv2.cvtColor(board_image, cv2.COLOR_BGR2GRAY)
        s = self.square_size
        values = []
        for r in range(2, 6):
            for c in range(2, 6):
                cy, cx = r * s + s // 2, c * s + s // 2
                margin = s // 4
                patch = gray[cy - margin:cy + margin, cx - margin:cx + margin]
                values.append(float(np.mean(patch)))

        # Check alternation: adjacent squares should differ
        diffs = []
        for r in range(2, 6):
            for c in range(2, 5):
                i1 = (r - 2) * 4 + (c - 2)
                i2 = (r - 2) * 4 + (c - 1)
                diffs.append(abs(values[i1] - values[i2]))

        return bool(np.mean(diffs) > 15)

    def _rotate_corners_90(self, corners: np.ndarray) -> np.ndarray:
        """Rotate corners 90 degrees (shift order)."""
        return np.roll(corners, 1, axis=0)
