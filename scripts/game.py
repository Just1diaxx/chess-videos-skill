"""PGN loading, piece tracking, verified facts and script checks. Needs python-chess."""
import io
import re

import chess
import chess.engine
import chess.pgn

from ratings import COLORS as RATINGS


class Game:
    def __init__(self, pgn_text):
        g = chess.pgn.read_game(io.StringIO(pgn_text))
        if g is None or g.errors:
            raise ValueError(f"Bad PGN: {g.errors if g else 'nothing to read'}")
        self.boards = [g.board()]
        self.moves = []
        self.sans = []
        self.evals = [None]  # White's view, in pawns
        for node in g.mainline():
            board = self.boards[-1]
            self.sans.append(board.san(node.move))
            self.moves.append(node.move)
            nxt = board.copy()
            nxt.push(node.move)
            self.boards.append(nxt)
            score = node.eval()
            self.evals.append(None if score is None else score.white().score(mate_score=10000) / 100)
        self._track()

    def _track(self):
        """Give every piece a stable id and record where it stands after each ply."""
        start = self.boards[0]
        self.kinds = {}
        now = {}
        for sq, piece in start.piece_map().items():
            pid = len(self.kinds)
            self.kinds[pid] = (piece.piece_type, piece.color)
            now[pid] = sq
        self.places = [dict(now)]
        self.captured = [None]
        self.promoted = {}  # pid -> (ply, new type)
        for ply, move in enumerate(self.moves, 1):
            before = self.boards[ply - 1]
            at = {sq: pid for pid, sq in now.items()}
            mover = at[move.from_square]
            victim_sq = None
            if before.is_en_passant(move):
                victim_sq = chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
            elif before.is_capture(move):
                victim_sq = move.to_square
            victim = at.get(victim_sq) if victim_sq is not None else None
            if victim is not None:
                del now[victim]
            now[mover] = move.to_square
            if before.is_castling(move):
                rank = chess.square_rank(move.from_square)
                short = chess.square_file(move.to_square) > chess.square_file(move.from_square)
                rook = at[chess.square(7 if short else 0, rank)]
                now[rook] = chess.square(5 if short else 3, rank)
            if move.promotion:
                self.promoted[mover] = (ply, move.promotion)
            self.places.append(dict(now))
            self.captured.append(victim)

    def piece_at(self, ply, square):
        for pid, sq in self.places[ply].items():
            if sq == square:
                return pid
        return None

    def engine_evals(self, path, depth=18):
        engine = chess.engine.SimpleEngine.popen_uci(path)
        try:
            for i, board in enumerate(self.boards):
                info = engine.analyse(board, chess.engine.Limit(depth=depth))
                self.evals[i] = info["score"].white().score(mate_score=10000) / 100
        finally:
            engine.quit()

    def facts(self):
        """One line of verified facts per ply, for writing the script."""
        out = []
        for ply, san in enumerate(self.sans, 1):
            b = self.boards[ply]
            tags = []
            victim = self.captured[ply]
            if victim is not None:
                tags.append(f"captures {chess.piece_name(self.kinds[victim][0])}")
            if b.is_checkmate():
                tags.append("CHECKMATE")
            elif b.is_check():
                tags.append("check")
            if len(b.checkers()) == 2:
                tags.append("DOUBLE CHECK by " + " and ".join(chess.square_name(s) for s in b.checkers()))
            for color in chess.COLORS:
                for sq in chess.SquareSet(b.occupied_co[color]):
                    if b.is_pinned(color, sq):
                        tags.append(f"{chess.COLOR_NAMES[color]} {chess.piece_name(b.piece_type_at(sq))} on {chess.square_name(sq)} is pinned to the king")
            if self.evals[ply] is not None:
                tags.append(f"eval {self.evals[ply]:+.1f}")
            number = f"{(ply + 1) // 2}{'.' if ply % 2 else '...'}"
            out.append(f"ply {ply:>3}  {number}{san:<8} " + "; ".join(tags))
        return "\n".join(out)


def beat_plies(game, beats):
    """The position (ply) on the board at the end of each beat."""
    ply, out = 0, []
    for i, beat in enumerate(beats):
        if "goto" in beat:
            ply = beat["goto"]
        if beat.get("move"):
            ply += 1
        if not 0 <= ply <= len(game.moves):
            raise ValueError(f"beat {i + 1}: ply {ply} is outside the game (0..{len(game.moves)})")
        out.append(ply)
    return out


def check_script(game, project):
    """Return (errors, warnings). Errors are things the board would contradict."""
    errors, warnings = [], []
    beats = project.get("beats") or []
    if not beats:
        return ["no beats in the script"], warnings
    try:
        plies = beat_plies(game, beats)
    except ValueError as e:
        return [str(e)], warnings
    final = game.boards[-1]
    for i, (beat, ply) in enumerate(zip(beats, plies), 1):
        board = game.boards[ply]
        say = beat.get("say", "").lower()
        if not say:
            errors.append(f"beat {i}: empty 'say'")
        question = say.rstrip().endswith("?")
        if not question:
            if re.search(r"\b(checkmate|scacco matto)\b", say) and not (board.is_checkmate() or final.is_checkmate()):
                errors.append(f"beat {i}: says checkmate but the game never reaches mate")
            if re.search(r"\b(double check|scacco doppio)\b", say) and not any(len(b.checkers()) == 2 for b in game.boards):
                errors.append(f"beat {i}: says double check but no position has one")
            if re.fullmatch(r"\s*(check|scacco)[.!]?\s*", say) and not board.is_check():
                errors.append(f"beat {i}: says check but ply {ply} is not check")
        words = {re.sub(r"[^\w]", "", w) for w in say.split()}
        for name, square, _ in beat.get("ratings", []):
            if name not in RATINGS:
                errors.append(f"beat {i}: unknown rating [{name}], use one of: {', '.join(RATINGS)}")
            elif square is None and ply == 0:
                errors.append(f"beat {i}: [{name}] has no move to rate at the start position")
        for fx in beat.get("fx", []):
            kind = fx.get("type")
            if fx.get("at") and re.sub(r"[^\w]", "", fx["at"].lower()) not in words:
                warnings.append(f"beat {i}: anchor '{fx['at']}' is not a word of the line")
            try:
                if kind == "beam":
                    a, b = chess.parse_square(fx["from"]), chess.parse_square(fx["to"])
                    if not board.piece_at(a):
                        errors.append(f"beat {i}: beam starts on empty {fx['from']}")
                    elif not (chess.ray(a, b) or b in board.attacks(a)):
                        errors.append(f"beat {i}: {fx['from']} cannot reach {fx['to']}")
                elif kind in ("tile", "vanish"):
                    chess.parse_square(fx["sq"])
                elif kind == "try":
                    move = chess.Move.from_uci(fx["move"])
                    if not board.is_pseudo_legal(move):
                        errors.append(f"beat {i}: 'try' {fx['move']} is not a move of the side to play at ply {ply}")
                elif kind != "escapes":
                    errors.append(f"beat {i}: unknown fx type {kind!r}")
            except (KeyError, ValueError) as e:
                errors.append(f"beat {i}: bad {kind} effect ({e})")
    words = sum(len(b.get("say", "").split()) for b in beats)
    if words > 190:
        warnings.append(f"{words} spoken words: likely over 75 seconds, long for a Short")
    return errors, warnings
