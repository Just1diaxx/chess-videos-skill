"""One command from a project file to a finished chess Short.

  python make_video.py --voices en --line "..." -o DIR      voice samples for the user to choose from
  python make_video.py --facts game.pgn [--engine PATH]      verified facts, to write the script from
  python make_video.py project.json --check                  validate the script against the board
  python make_video.py project.json --stills sheet.png       one frame per beat, to look before rendering
  python make_video.py project.json -o out.mp4               voice, render, mix
"""
import argparse
import json
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
from pathlib import Path

import chess
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ratings  # noqa: E402
import render  # noqa: E402
import timeline  # noqa: E402
import voice  # noqa: E402
from game import Game, beat_plies, check_script  # noqa: E402

FPS = 30
SCENE = None


def init(game, tl, theme, eval_bar):
    global SCENE
    SCENE = render.Scene(game, tl, theme, eval_bar)


def frame_bytes(n):
    return SCENE.frame(n / FPS).tobytes()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?")
    ap.add_argument("-o", "--out")
    ap.add_argument("--facts", metavar="PGN")
    ap.add_argument("--voices", metavar="LANG", choices=sorted(voice.AUDITION))
    ap.add_argument("--line", default="How do you check a king twice in one move? Watch the knight.")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--stills", metavar="PNG")
    ap.add_argument("--engine", default=os.environ.get("STOCKFISH") or shutil.which("stockfish"))
    ap.add_argument("--workers", type=int, default=max(1, min(8, (os.cpu_count() or 4) - 2)))
    args = ap.parse_args()

    if args.voices:
        folder = Path(args.out or "out/voices").resolve()
        folder.mkdir(parents=True, exist_ok=True)
        for n, name in enumerate(voice.AUDITION[args.voices], 1):
            narrator = voice.Narrator({"language": args.voices, "voice": name}, folder / "cache", folder)
            path = folder / f"{n}_{name}.wav"
            voice.write_wav(path, narrator.speak({"say": args.line}))
            print(path)
        return
    if args.facts:
        game = Game(Path(args.facts).read_text(encoding="utf-8"))
        if args.engine:
            game.engine_evals(args.engine)
        print(game.facts())
        if not args.engine:
            print("(no engine found: moves, checks and pins are verified, move quality is NOT)")
        return
    if not args.project:
        ap.error("give a project.json, or --facts game.pgn")

    path = Path(args.project).resolve()
    project = json.loads(path.read_text(encoding="utf-8"))
    pgn = project.get("pgn") or (path.parent / project["pgn_file"]).read_text(encoding="utf-8")
    game = Game(pgn)
    ratings.extract(project)
    errors, warnings = check_script(game, project)
    for w in warnings:
        print("warning:", w)
    if errors:
        print("\n".join("ERROR: " + e for e in errors))
        sys.exit(1)
    print(f"script ok: {len(project['beats'])} beats, {len(game.moves)} plies")
    if args.check:
        return
    eval_bar = bool(project.get("eval_bar"))
    if eval_bar and args.engine:
        game.engine_evals(args.engine)
    if eval_bar and all(v is None for v in game.evals):
        sys.exit("eval_bar needs Stockfish (--engine) or [%eval] comments in the PGN")

    out = Path(args.out or path.with_suffix(".mp4")).resolve()
    work = out.parent / "build"
    narrator = voice.Narrator(project, work / "voice", path.parent)
    clips, voices = [], []
    for i, beat in enumerate(project["beats"], 1):
        samples = narrator.speak(beat)
        clips.append(samples)
        voices.append((len(samples) / voice.RATE, narrator.word_times(beat, samples)))
        print(f"voice {i}/{len(project['beats'])}", end="\r")
    tl = timeline.build(game, project, voices)
    theme = project.get("theme", "royal")
    print(f"\nduration {tl['duration']:.1f}s")
    wrong = board_mismatches(render.Scene(game, tl, theme, eval_bar), project["beats"])
    if wrong:
        sys.exit("\n".join("ERROR: " + w for w in wrong))
    print("board ok: the drawn pieces match the game wherever a beat ends at rest")

    if args.stills:
        scene = render.Scene(game, tl, theme, eval_bar)
        times = [max(s, e - 0.25) for s, e in zip(tl["beat_starts"], tl["beat_ends"])]
        if tl["outro"]:
            times.append(tl["duration"] - 0.2)
        cols = 6
        sheet = Image.new("RGB", (cols * 240, ((len(times) - 1) // cols + 1) * 427), (255, 0, 0))
        for i, t in enumerate(times):
            cell = scene.frame(t).resize((240, 427), Image.LANCZOS)
            ImageDraw.Draw(cell).text((6, 4), f"beat {i + 1}  {t:.1f}s", fill=(255, 255, 0))
            sheet.paste(cell, (i % cols * 240, i // cols * 427))
        sheet.save(args.stills)
        print("stills ->", args.stills)
        return

    work.mkdir(parents=True, exist_ok=True)
    wav = work / "mix.wav"
    music = project.get("music")
    voice.mix(wav, tl["duration"], list(zip(tl["beat_starts"], clips)), tl["sounds"], path.parent / music if music else None)
    loud = loudness_filter(wav)
    frames = int(tl["duration"] * FPS)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{render.W}x{render.H}", "-r", str(FPS),
           "-i", "-", "-i", str(wav), "-af", loud, "-ar", "48000", "-c:v", "libx264",
           "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-shortest", "-movflags", "+faststart", str(out)]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with mp.Pool(args.workers, init, (game, tl, theme, eval_bar)) as pool:
        for n, data in enumerate(pool.imap(frame_bytes, range(frames), chunksize=4)):
            enc.stdin.write(data)
            if n % 150 == 0:
                print(f"frame {n}/{frames}", flush=True)
    enc.stdin.close()
    if enc.wait():
        sys.exit("ffmpeg failed")
    (out.with_suffix(".srt")).write_text(srt(tl), encoding="utf-8")
    print("done ->", out)


def board_mismatches(scene, beats):
    """Compare the drawn pieces with the real position at the end of each beat."""
    game, out = scene.game, []
    vanished, last = set(), None  # dissolved on purpose, until the board jumps
    for i, (beat, ply, end) in enumerate(zip(beats, beat_plies(game, beats), scene.tl["beat_ends"]), 1):
        if beat.get("goto", last) != last:
            vanished.clear()
        last = ply
        vanished |= {chess.parse_square(fx["sq"]) for fx in beat.get("fx", []) if fx["type"] == "vanish"}
        t = end + 0.15
        if any(t0 < t < t1 for _, _, _, t0, t1, _ in scene.tl["moves"]) or any(t0 < t < t1 for _, t0, t1, _, _ in scene.tl["fades"]):
            continue  # still moving: nothing settled to compare
        drawn = {}
        for pid, (pos, scale, burn, _) in scene.pieces(t).items():
            if burn == 0 and scale > 0.5:
                drawn[chess.square(round(pos[0] + 3.5), round(pos[2] + 3.5))] = pid
        real = {sq: pid for pid, sq in game.places[ply].items()}
        bad = [sq for sq in chess.SQUARES if sq not in vanished and drawn.get(sq) != real.get(sq)]
        if bad:
            out.append(f"beat {i}: drawn board differs from the game on {', '.join(map(chess.square_name, bad))}")
    return out


def loudness_filter(wav):
    """Compress, measure, then gain plus a peak limiter: speech lands close to -14 LUFS without clipping."""
    comp = "aresample=48000,acompressor=threshold=-18dB:ratio=3:attack=5:release=80"
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af", comp + ",loudnorm=print_format=json", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    measured = float(json.JSONDecoder().raw_decode(log[log.rindex("{"):])[0]["input_i"])
    return f"{comp},volume={-12.6 - measured:.2f}dB,alimiter=limit=0.79:level=false:attack=3:release=60"


def srt(tl):
    def stamp(t):
        ms = int(t * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"

    return "".join(f"{i}\n{stamp(c['t0'])} --> {stamp(c['t1'])}\n{' '.join(w[0] for w in c['words'])}\n\n"
                   for i, c in enumerate(tl["captions"], 1))


if __name__ == "__main__":
    main()
