"""
Game State - Manages the chess game using python-chess Board.

Responsibilities:
  - Hold the authoritative chess.Board position
  - Validate and apply moves detected by MoveTracker
  - Provide FEN, history, and status information
  - Support manual position correction
"""
import chess
import chess.pgn
import logging
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

PIECE_NAMES_ES = {
    'K': 'Rey', 'Q': 'Dama', 'R': 'Torre',
    'B': 'Alfil', 'N': 'Caballo', 'P': 'Peón',
}


class GameState:
    def __init__(self):
        self._board = chess.Board()
        self._history: List[Dict] = []
        self._game = chess.pgn.Game()
        self._node = self._game

    # ------------------------------------------------------------------
    # Core state
    # ------------------------------------------------------------------

    def reset(self):
        self._board = chess.Board()
        self._history.clear()
        self._game = chess.pgn.Game()
        self._node = self._game
        logger.info("Game reset to starting position")

    def set_fen(self, fen: str):
        self._board = chess.Board(fen)
        self._history.clear()
        self._game = chess.pgn.Game()
        self._game.setup(self._board)
        self._node = self._game
        logger.info(f"Position set from FEN: {fen}")

    def get_fen(self) -> str:
        return self._board.fen()

    def get_turn(self) -> str:
        return 'white' if self._board.turn == chess.WHITE else 'black'

    def get_board(self) -> chess.Board:
        return self._board.copy()

    # ------------------------------------------------------------------
    # Move application (called after MoveTracker confirms a move)
    # ------------------------------------------------------------------

    def apply_detected_move(self, from_sq: str, to_sq: str,
                            promotion: Optional[str] = None) -> Optional[str]:
        """
        Try to apply the visually detected move.
        Returns the SAN string of the move if legal, else None.
        """
        try:
            promo_piece = None
            if promotion:
                promo_map = {'q': chess.QUEEN, 'r': chess.ROOK,
                             'b': chess.BISHOP, 'n': chess.KNIGHT}
                promo_piece = promo_map.get(promotion.lower(), chess.QUEEN)

            uci_str = from_sq + to_sq + (promotion or '')
            move = chess.Move.from_uci(uci_str)

            # Auto-promote to queen if pawn reaches back rank
            if promotion is None:
                piece = self._board.piece_at(move.from_square)
                if piece and piece.piece_type == chess.PAWN:
                    to_rank = chess.square_rank(move.to_square)
                    if to_rank in (0, 7):
                        move = chess.Move(move.from_square, move.to_square,
                                          promotion=chess.QUEEN)

            if move not in self._board.legal_moves:
                # Try castling alternative UCI forms
                logger.warning(f"Illegal move detected: {from_sq}{to_sq}, skipping")
                return None

            san = self._board.san(move)
            self._board.push(move)
            self._node = self._node.add_variation(move)

            entry = {
                'move_number': self._board.fullmove_number,
                'color': 'black' if self._board.turn == chess.WHITE else 'white',
                'san': san,
                'uci': uci_str,
                'fen': self._board.fen(),
                'is_check': self._board.is_check(),
                'is_checkmate': self._board.is_checkmate(),
            }
            self._history.append(entry)
            logger.info(f"Move applied: {san}")
            return san

        except Exception as e:
            logger.error(f"Error applying move {from_sq}{to_sq}: {e}")
            return None

    def apply_uci(self, uci: str) -> Optional[str]:
        """Apply a move given as UCI string (e.g. 'e2e4')."""
        return self.apply_detected_move(uci[:2], uci[2:4],
                                        uci[4] if len(uci) > 4 else None)

    def undo_last_move(self) -> bool:
        """Undo the last move."""
        if len(self._board.move_stack) == 0:
            return False
        self._board.pop()
        if self._history:
            self._history.pop()
        return True

    # ------------------------------------------------------------------
    # Status queries
    # ------------------------------------------------------------------

    def is_check(self) -> bool:
        return self._board.is_check()

    def is_checkmate(self) -> bool:
        return self._board.is_checkmate()

    def is_stalemate(self) -> bool:
        return self._board.is_stalemate()

    def is_game_over(self) -> bool:
        return self._board.is_game_over()

    def get_legal_moves_uci(self) -> List[str]:
        return [m.uci() for m in self._board.legal_moves]

    def get_history(self) -> List[Dict]:
        return list(self._history)

    def get_pgn(self) -> str:
        return str(self._game)

    # ------------------------------------------------------------------
    # Manual correction
    # ------------------------------------------------------------------

    def set_from_pieces(self, pieces: Dict[str, str], turn: str = 'w'):
        """
        Set position from a dict like {'e1': 'wK', 'e8': 'bK', 'a1': 'wR'}.
        turn: 'w' or 'b'
        """
        piece_map = {}
        type_map = {'K': chess.KING, 'Q': chess.QUEEN, 'R': chess.ROOK,
                    'B': chess.BISHOP, 'N': chess.KNIGHT, 'P': chess.PAWN}
        color_map = {'w': chess.WHITE, 'b': chess.BLACK}

        for sq_name, code in pieces.items():
            if len(code) != 2:
                continue
            color = color_map.get(code[0])
            piece_type = type_map.get(code[1].upper())
            if color is None or piece_type is None:
                continue
            sq = chess.parse_square(sq_name)
            piece_map[sq] = chess.Piece(piece_type, color)

        board = chess.Board()
        board.clear()
        for sq, piece in piece_map.items():
            board.set_piece_at(sq, piece)

        board.turn = chess.WHITE if turn == 'w' else chess.BLACK
        board.castling_rights = chess.BB_EMPTY
        board.ep_square = None

        self._board = board
        self._history.clear()
        self._game = chess.pgn.Game()
        self._game.setup(self._board)
        self._node = self._game
        logger.info(f"Position corrected manually: {self._board.fen()}")

    def get_piece_at(self, square: str) -> Optional[str]:
        """Returns 'wK', 'bP', or None for a given square name like 'e4'."""
        sq = chess.parse_square(square)
        piece = self._board.piece_at(sq)
        if piece is None:
            return None
        color = 'w' if piece.color == chess.WHITE else 'b'
        return color + piece.symbol().upper()

    def board_to_array(self) -> List[List[Optional[str]]]:
        """Return 8x8 list matching row0=rank8, col0=file-a."""
        result = [[None] * 8 for _ in range(8)]
        for sq in chess.SQUARES:
            piece = self._board.piece_at(sq)
            if piece:
                col = chess.square_file(sq)
                row = 7 - chess.square_rank(sq)
                color = 'w' if piece.color == chess.WHITE else 'b'
                result[row][col] = color + piece.symbol().upper()
        return result
