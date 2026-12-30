# chess-videos-skill

[![Install on Skills Hub](https://skills-hub.ai/api/badges/skill/chess-videos)](https://skills-hub.ai/skills/chess-videos) ![GitHub Repo stars](https://img.shields.io/github/stars/Just1diaxx/chess-videos-skill) 


A skill for Claude Code and other AI agents that makes **chess explainer videos** (9:16 Shorts, about a minute) from a PGN. It first lets you pick the voice, then writes the explanation or sharpens yours, and draws every frame in code: a 3D board, moving pieces, glowing arrows, captions that light up word by word, plus sound effects. Moves, checks and mates are **verified against the game**, not guessed. No AI image or video generator is involved, and the default voice runs on your computer.

> [!IMPORTANT]
> This skill is still in active development. Constructive [feedback](https://github.com/Just1diaxx/chess-videos-skill/issues) on what you don't like is much more helpful than complaints if you don't get the perfect result on the first try.

> [!NOTE]
> Getting great results with agent skills takes a bit of practice—there is no one-size-fits-all manual, so experiment with prompts and iterate.

> [!CAUTION]
> Always review and approve any agent skill you download from the internet. Unlike opaque packages, every script here is open and readable so you can verify what runs on your machine.

![King's Gambit: frame sheet](assets/preview/kings_gambit_sheet.jpg)

## Install
```bash
git clone https://github.com/Just1diaxx/chess-videos-skill.git ~/.claude/skills/chess-videos-skill
cd ~/.claude/skills/chess-videos-skill
pip install -r scripts/requirements.txt
```
You also need:
- Python 3.10+ and [ffmpeg](https://ffmpeg.org) on your PATH.
- The [Kokoro voice model](https://github.com/thewh1teagle/kokoro-onnx/releases): put `kokoro-v1.0.onnx` and `voices-v1.0.bin` in `models/`.
- Optional: [Stockfish](https://stockfishchess.org/download/), to judge how good a move is and to feed the eval bar.

Then restart Claude Code. Other agents can be pointed at `SKILL.md`.

## Usage
Open Claude Code and say:

> Use the chess-videos skill (or type /chess-videos). Make a Short from this game: 1. e4 e5 2. f4 exf4 3. Nf3 d5 4. Nc3 dxe4 5. Nxe4 Bg4 6. Qe2 Bxf3 7. Nf6#. Hook: "How do you check a king twice in one move?"

Already have an explanation? Paste it with the game. You get an improved version next to your original and choose which one to use.

### Move rating icons
You can put chess.com-style icons on the moves: brilliant, great, best, excellent, good, tricky, inaccuracy, mistake, miss and blunder. Before rendering, the agent shows you the script and you say where they go, either in words ("blunder on line 9") or by typing a tag after the word where the icon should pop up:

> But they grab the queen instead. [blunder]

The tag is not spoken or shown in the captions. Short forms such as `[??]` and `[!!]` work too.

## What's inside
| Path | What |
|---|---|
| `SKILL.md` | The recipe the agent follows: voice → facts → explanation → project file → check → stills → render |
| `references/` | Script writing, the project file format, and the measured default style |
| `examples/legals_trap.json` | A complete project: Légal's trap, a seven-move mate, with the eval bar on (needs Stockfish) |
| `scripts/` | PGN facts and script checks, the timeline, the 3D renderer, narration and sound, and `make_video.py` to run it all |

## Licences
This skill is GPL-3.0 (see [LICENSE](LICENSE)), as is `python-chess`. Check the licences of the voice model you use, and of any music or cloud voice you add, before you monetise.

Made by [Just1diaxx](https://github.com/Just1diaxx).
