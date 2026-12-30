# Project file

```json
{
  "pgn": "1. e4 e5 ...",          "pgn_file": "game.pgn  (instead of pgn)",
  "language": "en",               "voice": "am_michael", "speed": 1.05,
  "hero": "white",                "theme": "royal",
  "eval_bar": false,              "music": "bed.mp3",
  "beats": [ ... ],
  "outro": {"title": "...", "subtitle": "...", "highlight": "word", "pill": "@handle", "seconds": 3.8}
}
```
Leave out `outro` for none. Paths are relative to the project file.

## Beat
| Field | Meaning |
|---|---|
| `say` | The sentence, spoken and captioned. Required. |
| `goto` | Jump the board to the position after this ply (0 = start). Pieces glide there. On the first beat it sets the opening position. |
| `move` | `true` plays the next move (after `goto`, if both). |
| `move_at` | Word that triggers the move (default: the start of the line). |
| `fx` | Effects, below. |
| `gold`, `red` | Words to color in the caption. |
| `speak` | Text for the voice only, to fix pronunciation. |
| `audio` | Recorded or generated file for this line instead of the local voice. |
| `pause` | Silence after the line in seconds (default 0.34). |

A ply is one half-move: White's 7th move is ply 13. `--facts` lists them.
A move already draws its destination tile and label, source ring, arrow, hop, capture dissolve and check beams:
add `fx` only for ideas the move itself does not show.

## Move rating icons
Write a tag inside `say`, right after the word on which the icon should appear. Tags are not spoken or captioned.

```json
{"move": true, "say": "But they grab the queen instead. [blunder]"}
```
| Tag | Short form | Icon |
|---|---|---|
| `[brilliant]` | `[!!]` | teal !! |
| `[great]` | `[!]` | blue-grey ! |
| `[best]` | | green star |
| `[excellent]` | | green thumbs up |
| `[good]` | | soft green check |
| `[tricky]` | `[!?]` | purple !? |
| `[inaccuracy]` | `[?!]` | yellow ?! |
| `[mistake]` | `[?]` | orange ? |
| `[miss]` | | coral cross |
| `[blunder]` | `[??]` | red ?? |

- The icon marks the **last move played**. It never shows before the piece lands, and stays until the next move or `goto`.
- To rate an idea shown with `try`, name its square: `"What if the pawn takes? [mistake e5]"`. It stays until the line ends.
- A later tag on the same square replaces the earlier one: `"A blunder? [blunder] No. Brilliant. [brilliant]"`.

## Effects
Each takes optional `at` (word that triggers it), `hold` (seconds) and `color` (`gold`, `red`, `blue`).

| Effect | Shows |
|---|---|
| `{"type":"beam","from":"e2","to":"e8"}` | Glowing line for an attack, pin or defence. Also lights both squares. |
| `{"type":"tile","sq":"e7","label":true}` | Raised, lit square with its name. |
| `{"type":"escapes"}` | Around the king of the side to move: red = attacked, gold = blocked by its own piece. A free square stays unmarked. |
| `{"type":"try","move":"f8e7"}` | "What if": that side's piece makes the move (UCI), then returns. It may be a move that fails. |
| `{"type":"vanish","sq":"e8"}` | The piece dissolves (the mated king). |
