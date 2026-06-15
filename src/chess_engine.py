"""
Chess Engine - Stockfish wrapper via python-chess.

Provides:
  - Position analysis with evaluation score
  - Best move in UCI and Spanish natural language
  - Opening name lookup
  - Mate detection
"""
import chess
import chess.engine
import chess.polyglot
import logging
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

PIECE_NAMES_ES = {
    chess.KING:   'Rey',
    chess.QUEEN:  'Dama',
    chess.ROOK:   'Torre',
    chess.BISHOP: 'Alfil',
    chess.KNIGHT: 'Caballo',
    chess.PAWN:   'Peón',
}

PIECE_SYMBOLS_WHITE = {
    chess.KING: '♔', chess.QUEEN: '♕', chess.ROOK: '♖',
    chess.BISHOP: '♗', chess.KNIGHT: '♘', chess.PAWN: '♙',
}
PIECE_SYMBOLS_BLACK = {
    chess.KING: '♚', chess.QUEEN: '♛', chess.ROOK: '♜',
    chess.BISHOP: '♝', chess.KNIGHT: '♞', chess.PAWN: '♟',
}


class ChessEngine:
    def __init__(self, stockfish_path: str):
        self._path = stockfish_path
        self._engine: Optional[chess.engine.SimpleEngine] = None
        self._connect()

    def _connect(self):
        try:
            self._engine = chess.engine.SimpleEngine.popen_uci(self._path)
            self._engine.configure({
                'Threads': 2,
                'Hash': 128,
                'Skill Level': 20,
            })
            logger.info(f"Stockfish connected: {self._path}")
        except Exception as e:
            logger.error(f"Failed to start Stockfish: {e}")
            self._engine = None

    def analyze(self, fen: str, depth: int = 20,
                time_limit: float = 1.5) -> Dict[str, Any]:
        """
        Analyze a FEN position. Returns dict with:
          best_move, best_move_san, best_move_verbose (Spanish),
          evaluation, depth, nodes, pv, is_mate
        """
        if self._engine is None:
            return self._empty_analysis()

        try:
            board = chess.Board(fen)
        except Exception:
            return self._empty_analysis()

        if board.is_game_over():
            return self._game_over_analysis(board)

        try:
            info = self._engine.analyse(
                board,
                chess.engine.Limit(depth=depth, time=time_limit),
            )
        except Exception as e:
            logger.error(f"Analysis error: {e}")
            return self._empty_analysis()

        best_move: Optional[chess.Move] = info.get('pv', [None])[0]
        score = info.get('score')

        eval_data = self._parse_score(score, board)
        verbose = self._move_to_spanish(board, best_move) if best_move else None

        # Principal variation (first 5 moves)
        pv_san = []
        pv_board = board.copy()
        for mv in info.get('pv', [])[:5]:
            try:
                pv_san.append(pv_board.san(mv))
                pv_board.push(mv)
            except Exception:
                break

        return {
            'best_move': best_move.uci() if best_move else None,
            'best_move_san': board.san(best_move) if best_move else None,
            'best_move_verbose': verbose,
            'evaluation': eval_data,
            'depth': info.get('depth', 0),
            'nodes': info.get('nodes', 0),
            'pv': pv_san,
            'is_check': board.is_check(),
            'is_game_over': False,
        }

    def get_best_move(self, fen: str, depth: int = 15) -> Optional[str]:
        """Quick best-move lookup, returns UCI string."""
        result = self.analyze(fen, depth=depth, time_limit=0.5)
        return result.get('best_move')

    def reset(self):
        """Nothing to reset for SimpleEngine."""
        pass

    def close(self):
        if self._engine:
            try:
                self._engine.quit()
            except Exception:
                pass

    # ------------------------------------------------------------------

    def _parse_score(self, score, board: chess.Board) -> Dict:
        if score is None:
            return {'type': 'cp', 'value': 0, 'display': '0.00', 'side': 'equal'}

        relative = score.relative

        if relative.is_mate():
            mate_in = relative.mate()
            # Positive = current side mating, convert to absolute
            if board.turn == chess.WHITE:
                abs_mate = mate_in
            else:
                abs_mate = -mate_in if mate_in is not None else None

            return {
                'type': 'mate',
                'value': abs_mate,
                'display': f'M{abs(abs_mate)}' if abs_mate else 'M?',
                'side': 'white' if (abs_mate or 0) > 0 else 'black',
            }

        # Centipawns – from White's POV
        cp = score.white().score(mate_score=10000) or 0
        pawns = cp / 100.0

        if pawns > 0.15:
            side = 'white'
        elif pawns < -0.15:
            side = 'black'
        else:
            side = 'equal'

        display = f'+{pawns:.2f}' if pawns >= 0 else f'{pawns:.2f}'
        return {
            'type': 'cp',
            'value': cp,
            'pawns': round(pawns, 2),
            'display': display,
            'side': side,
        }

    def _move_to_spanish(self, board: chess.Board, move: chess.Move) -> str:
        """Convert move to Spanish natural language."""
        if move is None:
            return ''

        piece = board.piece_at(move.from_square)
        if piece is None:
            return board.san(move)

        piece_name = PIECE_NAMES_ES.get(piece.piece_type, 'Pieza')
        from_sq = chess.square_name(move.from_square)
        to_sq = chess.square_name(move.to_square)

        # Castling
        if board.is_castling(move):
            if chess.square_file(move.to_square) > chess.square_file(move.from_square):
                return f"Enroca corto (O-O) — Rey de {from_sq} a g{from_sq[1]}"
            else:
                return f"Enroca largo (O-O-O) — Rey de {from_sq} a c{from_sq[1]}"

        # Promotion
        if move.promotion:
            promo_names = {
                chess.QUEEN: 'Dama', chess.ROOK: 'Torre',
                chess.BISHOP: 'Alfil', chess.KNIGHT: 'Caballo',
            }
            return (f"Mueve el Peón de {from_sq} a {to_sq}"
                    f" y corona en {promo_names.get(move.promotion, 'Dama')}")

        # Capture
        if board.is_capture(move):
            victim = board.piece_at(move.to_square)
            if victim:
                v_name = PIECE_NAMES_ES.get(victim.piece_type, 'pieza')
                return (f"Mueve el {piece_name} de {from_sq} a {to_sq}"
                        f" (captura el {v_name})")
            # En passant
            return f"Mueve el Peón de {from_sq} a {to_sq} (captura al paso)"

        return f"Mueve el {piece_name} de {from_sq} a {to_sq}"

    def _empty_analysis(self) -> Dict:
        return {
            'best_move': None,
            'best_move_san': None,
            'best_move_verbose': 'Motor no disponible',
            'evaluation': {'type': 'cp', 'value': 0, 'display': '0.00', 'side': 'equal'},
            'depth': 0,
            'nodes': 0,
            'pv': [],
            'is_check': False,
            'is_game_over': False,
        }

    def _game_over_analysis(self, board: chess.Board) -> Dict:
        if board.is_checkmate():
            winner = 'Negras' if board.turn == chess.WHITE else 'Blancas'
            msg = f"¡Jaque mate! Ganan las {winner}"
        elif board.is_stalemate():
            msg = "Tablas por ahogado"
        elif board.is_insufficient_material():
            msg = "Tablas por material insuficiente"
        else:
            msg = "Partida terminada"
        result = self._empty_analysis()
        result['best_move_verbose'] = msg
        result['is_game_over'] = True
        return result
