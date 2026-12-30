"""Chess.com-style move ratings: the [tag] syntax in a script line, and the icons."""
import math
import re
from functools import lru_cache

from PIL import Image, ImageDraw

COLORS = {"brilliant": (38, 194, 163), "great": (116, 155, 191), "best": (129, 182, 76), "excellent": (129, 182, 76),
          "good": (149, 183, 118), "tricky": (122, 102, 244), "inaccuracy": (247, 198, 49), "mistake": (255, 164, 89),
          "miss": (255, 119, 105), "blunder": (250, 65, 45)}
MARKS = {"brilliant": "!!", "great": "!", "tricky": "!?", "inaccuracy": "?!", "mistake": "?", "blunder": "??"}
ALIASES = {**{mark: name for name, mark in MARKS.items()}, "great move": "great"}
TAG = re.compile(r"\s*\[([^\]]*)\]")
SQUARE = re.compile(r"(.*\S)\s+([a-h][1-8])")


def extract(project):
    """Take the [rating] tags out of every line, so they are neither spoken nor captioned.

    Each beat gets "ratings": [(name, square or None, index of the word it follows)]."""
    for beat in project.get("beats") or []:
        clean, last, found = "", 0, []
        text = beat.get("say", "")
        for m in TAG.finditer(text):
            clean += text[last:m.start()]
            last = m.end()
            name = " ".join(m[1].lower().split())
            square = None
            if at := SQUARE.fullmatch(name):
                name, square = at.groups()
            found.append((ALIASES.get(name, name), square, max(0, len(clean.split()) - 1)))
            if text[last:last + 1].isalnum():
                clean += " "
        beat["say"] = (clean + text[last:]).strip()
        beat["ratings"] = found
        if "speak" in beat:
            beat["speak"] = TAG.sub("", beat["speak"]).strip()


@lru_cache(maxsize=None)
def icon(name, size):
    """RGBA disc with its white symbol. Drawn large, then reduced, so it needs no font or image file."""
    n = 400
    img = Image.new("RGBA", (n, n), COLORS[name] + (0,))
    d = ImageDraw.Draw(img)
    white = (255, 255, 255, 255)
    d.ellipse([2, 2, n - 3, n - 3], fill=COLORS[name] + (255,))

    def stroke(pts, width):
        d.line(pts, fill=white, width=width, joint="curve")

    def bang(x):
        d.polygon([(x - 29, 76), (x + 29, 76), (x + 23, 240), (x - 23, 240)], fill=white)
        d.rounded_rectangle([x - 27, 270, x + 27, 322], 14, fill=white)

    def query(x):
        d.arc([x - 65, 69, x + 65, 199], -165, 50, fill=white, width=46)
        stroke([(x + 30, 160), (x + 4, 194), (x, 212), (x, 242)], 46)
        d.rounded_rectangle([x - 27, 270, x + 27, 322], 14, fill=white)

    mark = MARKS.get(name)
    if mark:
        # a question mark is wider than an exclamation mark
        spots = {"!": [200], "?": [200], "!!": [156, 244], "??": [132, 268], "!?": [126, 244], "?!": [156, 274]}[mark]
        for char, x in zip(mark, spots):
            (bang if char == "!" else query)(x)
    elif name == "best":
        d.polygon([(200 + r * math.sin(k * math.pi / 5), 210 - r * math.cos(k * math.pi / 5))
                   for k in range(10) for r in (138 if k % 2 == 0 else 60,)], fill=white)
    elif name == "good":
        stroke([(82, 206), (164, 284), (322, 116)], 54)
    elif name == "miss":
        stroke([(106, 106), (294, 294)], 58)
        stroke([(294, 106), (106, 294)], 58)
    else:  # excellent: thumbs up
        d.rounded_rectangle([88, 172, 136, 300], 12, fill=white)
        d.polygon([(154, 190), (204, 124), (214, 78), (232, 68), (252, 82), (256, 118), (244, 168), (300, 168),
                   (314, 182), (312, 210), (296, 286), (276, 304), (176, 304), (154, 290)], fill=white)
    return img.resize((size, size), Image.LANCZOS)
