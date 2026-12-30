"""Turn the script plus word times into a timeline. Every frame is a pure function of it."""
import re

import chess

from game import beat_plies

LEAD = 0.12      # silence before the first word
GAP = 0.34       # pause between beats
HOP = 0.5        # seconds a moving piece is in the air
OUTRO = 3.8


def norm(word):
    return re.sub(r"[^\w]", "", word.lower())


def word_time(beat_words, anchor, start):
    if anchor:
        for word, t in beat_words:
            if norm(word) == norm(anchor):
                return t
    return start


def auto_color(word, beat, hero_move):
    key = norm(word)
    if key in {norm(w) for w in beat.get("gold", [])}:
        return "gold"
    if key in {norm(w) for w in beat.get("red", [])}:
        return "red"
    return None


def build(game, project, voices):
    """voices: one (duration, [(word, start)]) per beat, times relative to the beat."""
    hero = chess.WHITE if project.get("hero", "white") == "white" else chess.BLACK
    beats = project["beats"]
    plies = beat_plies(game, beats)
    tl = {"moves": [], "fades": [], "fx": [], "captions": [], "sounds": [], "focus": [], "promos": [], "ratings": [],
          "evals": [], "hero": hero, "beat_starts": [], "beat_ends": []}
    first = beats[0].get("goto", 0)
    tl["start"] = {pid: sq for pid, sq in game.places[first].items()}
    where = dict(tl["start"])
    ply = first
    t = 0.0

    def clear_ratings(when, sq=None):
        for r in tl["ratings"]:
            if sq is None or r["sq"] == sq:
                r["t1"] = min(r["t1"], when)

    def glide(pid, to, t0, dur, arc):
        tl["moves"].append((pid, where[pid], to, t0, t0 + dur, arc))
        where[pid] = to

    for i, beat in enumerate(beats):
        dur, words = voices[i]
        start = t + LEAD
        timed = [(w, start + s) for w, s in words]
        tl["beat_starts"].append(start)
        busy_until = start + dur

        if "goto" in beat and i > 0 and beat["goto"] != ply:
            clear_ratings(start)
            target = game.places[beat["goto"]]
            for pid in list(where):
                if pid not in target:
                    tl["fades"].append((pid, start, start + 0.45, False, None))
                    del where[pid]
            for pid, sq in target.items():
                if pid not in where:
                    where[pid] = sq
                    tl["fades"].append((pid, start, start + 0.6, True, sq))
                elif where[pid] != sq:
                    glide(pid, sq, start, 0.75, 1.1)
            ply = beat["goto"]
            tl["sounds"].append((start, "whoosh"))
            tl["evals"].append((start, game.evals[ply]))

        if beat.get("move"):
            move = game.moves[ply]
            board = game.boards[ply]
            mine = board.turn == hero
            color = "gold" if mine else "red"
            victim = game.captured[ply + 1]
            named = word_time(timed, beat.get("move_at"), start)
            go = named + 0.42
            land = go + HOP
            clear_ratings(go)
            a, b = chess.square_name(move.from_square), chess.square_name(move.to_square)
            knight = board.piece_type_at(move.from_square) == chess.KNIGHT
            tl["fx"].append({"type": "tile", "sq": b, "color": color, "label": True, "t0": named, "t1": land + 0.35, "lift": 0.16, "label_until": land})
            tl["fx"].append({"type": "ring", "sq": a, "color": color, "t0": named, "t1": land + 0.25})
            tl["fx"].append({"type": "beam", "from": a, "to": b, "color": color, "curve": knight, "t0": named + 0.05, "t1": land + 0.3})
            mover = game.piece_at(ply, move.from_square)
            moved = game.places[ply + 1]
            for pid, sq in moved.items():
                if where.get(pid) not in (None, sq):
                    glide(pid, sq, go, HOP, 1.15 if knight or pid != mover else 0.45)
            if victim is not None:
                tl["fades"].append((victim, go + 0.15, land + 0.5, False, "burn:" + ("blue" if mine else "gold")))
                where.pop(victim, None)
                tl["sounds"].append((land, "capture"))
            else:
                tl["sounds"].append((land, "move"))
            if move.promotion:
                tl["promos"].append((mover, land, move.promotion))
            ply += 1
            after = game.boards[ply]
            if after.is_check():
                king = chess.square_name(after.king(after.turn))
                for checker in after.checkers():
                    tl["fx"].append({"type": "beam", "from": chess.square_name(checker), "to": king, "color": color, "t0": land + 0.1, "t1": land + 1.2})
                tl["fx"].append({"type": "tile", "sq": king, "color": color, "t0": land + 0.1, "t1": land + 1.2, "lift": 0.1})
            tl["focus"].append((max(0.0, named - 0.35), [move.from_square, move.to_square]))
            tl["evals"].append((land, game.evals[ply]))
            busy_until = max(busy_until, land + 0.4)

        # ratings: on the last move until the next one, or on a named square until the line ends
        rated = []
        for name, square, word in beat.get("ratings", []):
            at = timed[word][1] if timed else start
            if square is None:
                sq = game.moves[ply - 1].to_square
                if beat.get("move"):
                    at = max(at, land)
            else:
                sq = chess.parse_square(square)
            clear_ratings(at, sq)
            rating = {"name": name, "sq": sq, "t0": at, "t1": float("inf")}
            tl["ratings"].append(rating)
            if square is not None:
                rated.append(rating)
            busy_until = max(busy_until, at + 0.8)

        board = game.boards[ply]
        for fx in beat.get("fx", []):
            at = word_time(timed, fx.get("at"), start)
            hold = fx.get("hold")
            end = at + hold if hold else max(start + dur + 0.2, at + 1.2)
            color = fx.get("color", "gold")
            kind = fx["type"]
            if kind == "beam":
                tl["fx"].append({"type": "beam", "from": fx["from"], "to": fx["to"], "color": color, "t0": at, "t1": end})
                for sq in (fx["from"], fx["to"]):
                    tl["fx"].append({"type": "tile", "sq": sq, "color": color, "t0": at, "t1": end, "lift": 0.1})
                tl["focus"].append((at, [chess.parse_square(fx["from"]), chess.parse_square(fx["to"])]))
            elif kind == "tile":
                tl["fx"].append({"type": "tile", "sq": fx["sq"], "color": color, "label": fx.get("label", False), "t0": at, "t1": end, "lift": 0.18})
                tl["focus"].append((at, [chess.parse_square(fx["sq"])]))
            elif kind == "escapes":
                king = board.king(board.turn)
                around = sorted(chess.SquareSet(chess.BB_KING_ATTACKS[king]))
                for n, sq in enumerate(around):
                    own = board.color_at(sq) == board.turn
                    probe = board.copy()
                    probe.remove_piece_at(king)
                    if not own and not probe.is_attacked_by(not board.turn, sq):
                        continue  # a real escape square stays unmarked
                    tl["fx"].append({"type": "tile", "sq": chess.square_name(sq), "color": "gold" if own else "red",
                                     "t0": at + 0.16 * n, "t1": end, "lift": 0.14})
                tl["focus"].append((at, [king, *around]))
            elif kind == "try":
                move = chess.Move.from_uci(fx["move"])
                pid = game.piece_at(ply, move.from_square)
                back = at + 1.15
                tl["moves"].append((pid, move.from_square, move.to_square, at, at + 0.4, 0.5))
                tl["moves"].append((pid, move.to_square, move.from_square, back, back + 0.4, 0.5))
                tl["fx"].append({"type": "tile", "sq": chess.square_name(move.to_square), "color": "red", "t0": at, "t1": back + 0.3, "lift": 0.14})
                tl["sounds"].append((at + 0.4, "move"))
                tl["focus"].append((at, [move.from_square, move.to_square]))
                busy_until = max(busy_until, back + 0.45)
            elif kind == "vanish":
                pid = game.piece_at(ply, chess.parse_square(fx["sq"]))
                if pid is not None:
                    tl["fades"].append((pid, at, at + 1.0, False, "burn:blue"))
                    tl["sounds"].append((at, "mate"))
                    clear_ratings(at, chess.parse_square(fx["sq"]))

        for rating in rated:
            rating["t1"] = min(rating["t1"], busy_until)

        # captions
        colored = []
        mine_move = bool(beat.get("move")) and game.boards[ply].turn != hero
        for word, when in timed:
            colored.append((word, when, auto_color(word, beat, mine_move)))
        t = busy_until + beat.get("pause", GAP) - LEAD
        tl["captions"].append({"t0": start - LEAD, "t1": t + LEAD, "words": colored})
        tl["beat_ends"].append(busy_until)

    tl["board_end"] = t + 0.2
    tl["outro"] = project.get("outro")
    tl["duration"] = tl["board_end"] + (project["outro"].get("seconds", OUTRO) if tl["outro"] else 0.3)
    tl["moves"].sort(key=lambda m: m[3])
    tl["focus"].sort()
    return tl
