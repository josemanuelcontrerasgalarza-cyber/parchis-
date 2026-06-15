"""
Move Tracker - Detects which piece moved by comparing consecutive board states.

Algorithm:
  1. Buffer incoming board states from PieceRecognizer
  2. Detect "hand in frame" via pixel difference between consecutive boards
  3. When stable state is detected (N identical frames), compare to last stable state
  4. Identify changed squares → infer (from_square, to_square)
  5. Validate with python-chess legal move list via GameState
"""
import cv2
import numpy as np
import logging
from collections import deque
from typing import Optional, Dict, List, Any

logger = logging.getLogger(__name__)

STABLE_FRAMES = 10          # frames with same occupancy to confirm stable state
MOTION_THRESHOLD = 2500     # pixel area changed to flag "hand in frame"
MAX_HISTORY = 60            # frames in history buffer


class MoveTracker:
    def __init__(self):
        self._last_stable: Optional[List[List[Optional[str]]]] = None
        self._candidate_board = None
        self._candidate_count = 0
        self._prev_board_gray: Optional[np.ndarray] = None
        self._motion_frames = 0

    def reset(self):
        self._last_stable = None
        self._candidate_board = None
        self._candidate_count = 0
        self._prev_board_gray = None
        self._motion_frames = 0

    def set_stable_board(self, board: List[List[Optional[str]]]):
        """Called externally when position is set via FEN or correction."""
        self._last_stable = self._copy_board(board)
        self._candidate_board = None
        self._candidate_count = 0

    def detect_motion(self, board_image: np.ndarray) -> bool:
        """Returns True if a hand or object is moving in the board view."""
        gray = cv2.cvtColor(board_image, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (7, 7), 0)

        if self._prev_board_gray is None:
            self._prev_board_gray = gray
            return False

        diff = cv2.absdiff(gray, self._prev_board_gray)
        self._prev_board_gray = gray

        _, thresh = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)
        changed_pixels = int(np.sum(thresh > 0))

        if changed_pixels > MOTION_THRESHOLD:
            self._motion_frames += 1
        else:
            self._motion_frames = max(0, self._motion_frames - 1)

        return self._motion_frames > 3

    def update(self, current_board: List[List[Optional[str]]]) -> Optional[Dict]:
        """
        Feed a new board state. Returns a move dict if a confirmed move is detected,
        else None.
        Move dict: {'from_sq': 'e2', 'to_sq': 'e4', 'confirmed': True}
        """
        if self._last_stable is None:
            # No reference → set this as first stable state
            self._maybe_set_stable(current_board)
            return None

        # Check if current_board matches candidate
        if self._candidate_board is None:
            self._candidate_board = current_board
            self._candidate_count = 1
        else:
            if self._boards_equal(current_board, self._candidate_board):
                self._candidate_count += 1
            else:
                # Board changed again → reset candidate
                self._candidate_board = current_board
                self._candidate_count = 1

        if self._candidate_count < STABLE_FRAMES:
            return None

        # We have a new stable state — compare to last stable
        if self._boards_equal(self._candidate_board, self._last_stable):
            # No change
            return None

        move = self._infer_move(self._last_stable, self._candidate_board)

        # Accept the new stable state
        self._last_stable = self._copy_board(self._candidate_board)
        self._candidate_board = None
        self._candidate_count = 0

        return move

    # ------------------------------------------------------------------

    def _maybe_set_stable(self, board):
        if self._candidate_board is None:
            self._candidate_board = board
            self._candidate_count = 1
        elif self._boards_equal(board, self._candidate_board):
            self._candidate_count += 1
            if self._candidate_count >= STABLE_FRAMES:
                self._last_stable = self._copy_board(board)
                self._candidate_board = None
                self._candidate_count = 0
        else:
            self._candidate_board = board
            self._candidate_count = 1

    def _infer_move(self, prev: List, curr: List) -> Optional[Dict]:
        """
        Determine from/to squares.
        Heuristic:
          - Squares that went occupied→empty = source candidates
          - Squares that went empty→occupied OR changed piece = destination candidates
        """
        vacated = []
        occupied = []
        changed = []

        for row in range(8):
            for col in range(8):
                sq = self._rc_to_sq(row, col)
                p, c = prev[row][col], curr[row][col]

                if p and not c:
                    vacated.append(sq)
                elif not p and c:
                    occupied.append(sq)
                elif p and c and p != c:
                    changed.append({'sq': sq, 'from': p, 'to': c})

        # Standard move: one vacated + one occupied
        if len(vacated) == 1 and len(occupied) == 1:
            return {'from_sq': vacated[0], 'to_sq': occupied[0], 'confirmed': True}

        # Capture (piece on destination changes): one vacated, zero occupied (piece replaced)
        if len(vacated) == 1 and len(occupied) == 0 and len(changed) == 1:
            return {'from_sq': vacated[0], 'to_sq': changed[0]['sq'], 'confirmed': True}

        # Castling: king and rook both moved
        if len(vacated) == 2 and len(occupied) == 2:
            # Identify king
            for sq in vacated:
                file_idx = ord(sq[0]) - ord('a')
                rank_idx = int(sq[1]) - 1
                if prev[7 - rank_idx][file_idx] in ('wK', 'bK'):
                    king_from = sq
                    rook_from = [s for s in vacated if s != king_from][0]
                    # Determine castling direction
                    king_file = ord(king_from[0]) - ord('a')
                    rank = king_from[1]
                    king_to = 'g' + rank if ord(rook_from[0]) > ord(king_from[0]) else 'c' + rank
                    return {'from_sq': king_from, 'to_sq': king_to, 'confirmed': True}

        # En passant: pawn vacated + pawn vanished from adjacent square
        if len(vacated) == 2 and len(occupied) == 1:
            return {'from_sq': vacated[0], 'to_sq': occupied[0], 'confirmed': True}

        logger.debug(f"Ambiguous move: vacated={vacated}, occupied={occupied}")
        return None

    @staticmethod
    def _rc_to_sq(row: int, col: int) -> str:
        file = chr(ord('a') + col)
        rank = str(8 - row)
        return file + rank

    @staticmethod
    def _boards_equal(a: List, b: List) -> bool:
        for row in range(8):
            for col in range(8):
                if a[row][col] != b[row][col]:
                    return False
        return True

    @staticmethod
    def _copy_board(board: List) -> List:
        return [list(row) for row in board]
