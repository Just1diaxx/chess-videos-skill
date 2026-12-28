# The default style, measured

From one reference Short (720x1280, 30 fps, 66 s, 1978 frames, every frame viewed). One video is a sample, not proof of
what goes viral; treat these as tested defaults.

| Area | Reference | This renderer |
|---|---|---|
| Layout | captions in the top quarter, board fills the rest and runs off the sides | same |
| Board | 3D, cream and royal blue tiles with gaps, camera behind the player, slow drift | same; also pans to the action |
| Captions | left aligned, heavy sans, one sentence at a time, unspoken words dimmed, gold/coral key words, no animation between sentences | same (Montserrat ExtraBold if placed in `assets/fonts/`, else Segoe UI Black) |
| Move | destination tile lifts and shows its name about half a second before the piece leaves; source ring; arrow (curved for knights); hop | same |
| Capture | victim glows and dissolves into rising sparks, tile red | same |
| Ideas | beams for attacks and pins, "what if" blocks played and undone, escape squares lit one by one | `beam`, `try`, `escapes` |
| Hook | climax position first, then all pieces fly back to the start | `goto` |
| End | board slides up; large follow line with underline, smaller share line | `outro` |
| Pace | about 30 short sentences, a new one every 1.5-3 s; moves land on the word that names them | beats |
| Loudness | -14 LUFS | -14 LUFS |

Not matched: the reference's glossy rendering, soft reflections, marbled tiles and more detailed pieces; its animated
icon on the end card. Its music and sound design were not judged by ear; the effects here are synthesized stand-ins.
