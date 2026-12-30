---
name: chess-videos
description: Turns PGNs into verified chess explainer videos (9:16 Shorts) with a 3D animated board, glowing arrows, word-by-word captions, narration and an optional eval bar. Writes the explanation itself or optimizes the user's own. Use when the user wants a video, Short, Reel, TikTok or visual breakdown of a chess game, opening, trap, tactic or puzzle, or asks to narrate or animate a PGN.
---

# Chess explainer videos

You write the script; `scripts/make_video.py` does the voice, animation, sound and encoding. Run commands from this skill's folder.
Never hand-edit frames or write a new renderer for one video: change the project file.

## Setup (once)
`pip install -r scripts/requirements.txt`, plus `ffmpeg` on PATH and Python 3.10+.
Voice is local Kokoro: put `kokoro-v1.0.onnx` and `voices-v1.0.bin` in `models/` or set `CHESS_VIDEO_KOKORO_DIR`.
Ask before downloading them. Stockfish is optional (`--engine` or `STOCKFISH`).

## Inputs
Need: the game (PGN, or moves in any form that you turn into PGN). Ask only for what is missing and matters:
language (default: the user's), and which side is "you" (default: the winner).
No PGN at all, only an idea ("a trap in the Italian")? Propose a line, then verify it with `--facts` before anything else.

## "I want everything"
When the user asks for everything, the full version or the best you can do, without saying how, decide the features
yourself; do not hand them a menu. Use all that the game supports:
- the voice audition (step 0), and the optimize-and-ask step if they gave an explanation
- hook and rewind, then `beam` for attacks and pins, `try` for the obvious defence, `escapes` and `vanish` on a mate,
  `tile` with labels on the squares in question, gold and red caption words, an outro
- the eval bar. It needs Stockfish or `[%eval]` comments. If neither is there, **say so before going on** and ask:
  install Stockfish, send a PGN with evaluations, or continue without the bar. Never drop it silently.
- the theme that suits the video; name your choice

Music and recorded voice need the user's own files: mention once that they can add them. Never force an effect the
position does not call for. At the end, list what you used and what you left out, with the reason.

## Workflow
0. **Voice first.** Before any facts, script or video work, let the user choose the voice:
   `python scripts/make_video.py --voices en --line "a sentence in their style" -o out/voices`
   (`en`, `it`, `es`, `fr`, `pt`; for non-English languages write `--line` in that language).
   Send them the audio files, or their paths if you cannot attach files, and **ask which one matches their idea**.
   Wait for the answer. None fits? Ask what to change (male or female, accent, faster or slower), or offer a cloud
   voice (costs credits) or their own recording. Put the choice in the project's `voice` (and `speed`).
   Skip only if they already named a voice or gave recordings.
1. **Facts.** `python scripts/make_video.py --facts game.pgn` prints what is provably true at each ply: captures, checks,
   mate, double check, pins, and eval when an engine or `[%eval]` comments exist.
2. **Explanation.** Read `references/script_writing.md`, then take the matching path.

   **A. The user gave no explanation:** write one. Show it, and continue when they approve.

   **B. The user gave an explanation:** optimize it (hook, short sentences, spoken-language rhythm, one idea per line,
   fix anything the facts contradict). Keep their ideas, voice and jokes. Then show both versions side by side,
   say what you changed and why, and **ask: "Continue with my optimized version, or with your original?"**
   (Use AskUserQuestion if you have it.) Wait for the answer; do not render before it.
   If they keep the original, use their words exactly. A factual error in it (an illegal idea, a false "mate")
   is named once, with the fix; the choice stays theirs.

   **Rating icons (chess.com style), before the project file.** When the script is agreed, show it once with its lines
   numbered and ask whether they want rating icons, and where: "line 9 blunder", or tags typed into the text, as in
   `They grab the queen. [blunder]`. List the ten: brilliant, great, best, excellent, good, tricky, inaccuracy,
   mistake, miss, blunder. Only the user decides which icons appear and when: never add, move or change one yourself,
   also under "I want everything". If the engine clearly disagrees with a rating, say so once; the choice stays theirs.
   Skip the question if they already placed them or declined. Put the tags in `say` (see `references/project_format.md`).

3. **Project file.** Copy `examples/legals_trap.json` and fill it (format: `references/project_format.md`).
   One beat per sentence or short clause.
4. **Check.** `python scripts/make_video.py project.json --check`. Fix every ERROR. The check covers legality, check and
   mate wording and arrows, not move quality: claims like "best move" or "blunder" need an engine or a source.
5. **Look.** `... project.json --stills stills.png -o out/video.mp4`, then open the sheet: right position in every beat,
   arrows on the squares being talked about, captions readable, nothing important off screen.
6. **Render.** `... project.json -o out/video.mp4` (a minute of video takes a few minutes; run it in the background).
   It also writes `video.srt`. Pull a few frames with ffmpeg and look at them before you hand it over.

Deliver the video with its length, what was verified and what was not. After feedback, change the project file and
render again under a new name; never overwrite a version the user approved.

## Fixed and free
**Fixed:** the voice is the clock (every move and effect anchored to a spoken word); captions say exactly what the voice
says; the board never shows an illegal position; no claim without a fact behind it.
**Free (the user's):** theme (`royal`, `walnut`, `emerald`), voice, speed, language, music file, outro text, colors of
words, eval bar, rating icons. The default look and rhythm are measured in `references/reference_style.md`.

## Rules
- Do not copy another creator's script, voice, artwork, handle or website into a video. Formats are fine to learn from.
- Music: only a file the user has the right to use.
- A voice from a cloud service (ElevenLabs and similar) costs credits: say so first, save one file per beat, and set
  `"audio"` on each beat. The same field takes the user's own recordings.
