"""3D board renderer (Pillow + numpy, no Blender). render_frame(t) is pure, so frames render in parallel."""
import math
import random
from functools import lru_cache
from pathlib import Path

import chess
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from ratings import icon

W, H, SS = 720, 1280, 2
FOCAL, DIST, CY, PITCH = 1340.0, 10.4, 712.0, math.radians(52)

THEMES = {
    "royal": {"light": (236, 217, 200), "dark": (36, 64, 170), "bg": (20, 30, 74), "white": (238, 209, 166), "black": (22, 22, 40)},
    "walnut": {"light": (238, 214, 180), "dark": (130, 84, 56), "bg": (38, 24, 20), "white": (244, 232, 210), "black": (40, 30, 28)},
    "emerald": {"light": (234, 232, 208), "dark": (48, 112, 84), "bg": (12, 40, 36), "white": (242, 226, 196), "black": (26, 34, 36)},
}
GLOW = {"gold": (255, 190, 40), "red": (255, 66, 58), "blue": (90, 150, 255)}
TEXT = {"gold": (255, 209, 90), "red": (255, 105, 92), None: (255, 255, 255)}
SKILL = Path(__file__).resolve().parent.parent

FONTS = [SKILL / "assets/fonts/Montserrat-ExtraBold.ttf", "C:/Windows/Fonts/seguibl.ttf",
         "/System/Library/Fonts/Supplemental/Arial Black.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arialbd.ttf"]


@lru_cache(maxsize=32)
def font(size):
    for path in FONTS:
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def envelope(t, t0, t1, rise=0.18, fall=0.3):
    if t < t0 or t > t1 + fall:
        return 0.0
    return ease((t - t0) / rise) * (1 - ease((t - t1) / fall))


def center(sq):
    return np.array([chess.square_file(sq) - 3.5, 0.0, chess.square_rank(sq) - 3.5])


# ---------- camera ----------
class Camera:
    def __init__(self, yaw, target_x, target_z, zoom, flip):
        self.target = np.array([target_x, 0.0, target_z])
        self.spin = yaw + (math.pi if flip else 0.0)
        self.focal = FOCAL * zoom
        c, s = math.cos(self.spin), math.sin(self.spin)
        self.rot = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
        sp, cp = math.sin(PITCH), math.cos(PITCH)
        self.right = np.array([1.0, 0, 0])
        self.up = np.array([0.0, cp, sp])
        self.fwd = np.array([0.0, -sp, cp])
        self.pos = -self.fwd * DIST

    def project(self, pts):
        """World points (n,3) to supersampled screen points (n,2) and depths."""
        p = (np.asarray(pts, float) - self.target) @ self.rot.T - self.pos
        depth = p @ self.fwd
        x = W / 2 + self.focal * (p @ self.right) / depth
        y = CY - self.focal * (p @ self.up) / depth
        return np.stack([x, y], 1) * SS, depth


# ---------- piece meshes ----------
def lathe(profile, seg=26):
    ang = np.linspace(0, 2 * math.pi, seg, endpoint=False)
    rings = [np.stack([r * np.cos(ang), np.full(seg, y), r * np.sin(ang)], 1) for r, y in profile]
    faces = []
    for a, b in zip(rings, rings[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            faces.append([a[i], b[i], b[j], a[j]])
    faces.append(list(rings[-1]))
    return faces


def box(cx, cy, cz, sx, sy, sz):
    v = lambda i, j, k: np.array([cx + i * sx / 2, cy + j * sy / 2, cz + k * sz / 2])
    quads = [[(-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1)], [(1, -1, 1), (1, 1, 1), (-1, 1, 1), (-1, -1, 1)],
             [(-1, -1, 1), (-1, 1, 1), (-1, 1, -1), (-1, -1, -1)], [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)],
             [(-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)]]
    return [[v(*p) for p in q] for q in quads]


def ball(x, y, z, r, seg=10):
    prof = [(r * math.cos(a), r * math.sin(a)) for a in np.linspace(-1.3, 1.45, 6)]
    return [[p + np.array([x, y, z]) for p in f] for f in lathe(prof, seg)]


BASE = [(0.34, 0.0), (0.35, 0.05), (0.31, 0.09), (0.27, 0.11), (0.28, 0.15), (0.21, 0.19)]
HORSE = [(-0.21, 0.19), (0.21, 0.19), (0.19, 0.36), (0.09, 0.48), (0.10, 0.54), (0.27, 0.47), (0.34, 0.54), (0.32, 0.64),
         (0.16, 0.76), (0.09, 0.86), (0.05, 0.97), (-0.01, 0.86), (-0.14, 0.79), (-0.24, 0.62), (-0.23, 0.40)]


def extrude(outline, half):
    cx = sum(x for x, _ in outline) / len(outline)
    cy = sum(y for _, y in outline) / len(outline)
    rings = []
    for z, k in ((-half, 0.78), (-half * 0.55, 1.0), (half * 0.55, 1.0), (half, 0.78)):
        rings.append([np.array([cx + (x - cx) * k, cy + (y - cy) * k, z]) for x, y in outline])
    faces = [rings[0], rings[-1][::-1]]
    for a, b in zip(rings, rings[1:]):
        for i in range(len(outline)):
            j = (i + 1) % len(outline)
            faces.append([a[i], b[i], b[j], a[j]])
    return faces


@lru_cache(maxsize=None)
def mesh(kind):
    """(vertices, face index lists, outward normals, part id). Height in board squares."""
    if kind == chess.PAWN:
        parts = [lathe([(0.29, 0.0), (0.30, 0.05), (0.25, 0.09), (0.17, 0.17), (0.11, 0.36), (0.18, 0.40), (0.10, 0.44)]),
                 ball(0, 0.56, 0, 0.145, 20)]
    elif kind == chess.ROOK:
        parts = [lathe(BASE + [(0.19, 0.50), (0.25, 0.55), (0.25, 0.68), (0.17, 0.68)])]
        for a in range(6):
            ang = a * math.pi / 3
            parts.append(box(0.2 * math.cos(ang), 0.735, 0.2 * math.sin(ang), 0.11, 0.11, 0.11))
    elif kind == chess.BISHOP:
        parts = [lathe(BASE + [(0.11, 0.50), (0.19, 0.54), (0.10, 0.58), (0.17, 0.70), (0.165, 0.78), (0.10, 0.90), (0.025, 0.97)]),
                 ball(0, 1.0, 0, 0.055)]
    elif kind == chess.QUEEN:
        parts = [lathe(BASE + [(0.12, 0.66), (0.20, 0.71), (0.12, 0.75), (0.14, 0.86), (0.23, 1.05), (0.12, 1.04), (0.05, 1.10)]),
                 ball(0, 1.14, 0, 0.06)]
        for a in range(8):
            ang = a * math.pi / 4
            parts.append(ball(0.21 * math.cos(ang), 1.07, 0.21 * math.sin(ang), 0.038, 7))
    elif kind == chess.KING:
        parts = [lathe(BASE + [(0.13, 0.72), (0.21, 0.77), (0.13, 0.81), (0.17, 0.90), (0.21, 1.06), (0.10, 1.12), (0.04, 1.13)]),
                 box(0, 1.24, 0, 0.065, 0.24, 0.065), box(0, 1.27, 0, 0.19, 0.065, 0.065)]
    else:
        parts = [lathe(BASE), extrude(HORSE, 0.13), ball(0.08, 0.72, -0.13, 0.028, 7), ball(0.08, 0.72, 0.13, 0.028, 7)]

    verts, faces, normals, part_of = [], [], [], []
    for pi, part in enumerate(parts):
        mid = np.mean([p for f in part for p in f], 0)
        horse = kind == chess.KNIGHT and pi == 1
        lathed = not horse and len(part) > 5  # boxes have 5 faces
        sign = 0.0
        for fi, f in enumerate(part):
            pts = np.array(f)
            n = np.zeros(3)
            for a, b in zip(pts, np.roll(pts, -1, 0)):  # Newell normal
                n += np.cross(a, b)
            length = np.linalg.norm(n)
            if length < 1e-9:
                continue
            n /= length
            out = pts.mean(0) - mid
            if lathed:
                # a lathe has one consistent winding: find its sign on a steep face, never guess per face
                if not sign:
                    for g in part[:-1]:
                        q = np.array(g)
                        m = sum(np.cross(a, b) for a, b in zip(q, np.roll(q, -1, 0)))
                        radial = q.mean(0) - mid
                        radial[1] = 0
                        if np.linalg.norm(m) > 1e-9 and abs(m @ radial) / np.linalg.norm(m) / (np.linalg.norm(radial) or 1) > 0.6:
                            sign = np.sign(m @ radial)
                            break
                want = np.array([0.0, 1.0, 0.0]) if fi == len(part) - 1 else n * sign
            elif horse:
                if len(f) == 4:  # rim and bevel of the horse outline
                    edge = f[3] - f[0]
                    want = np.array([edge[1], -edge[0], 0.0]) * 1.0
                    want[2] = pts[:, 2].mean() * 2
                else:
                    want = np.array([0.0, 0.0, f[0][2]])
            else:
                want = out
            if n @ want < 0:
                n = -n
            faces.append(list(range(len(verts), len(verts) + len(f))))
            verts.extend(f)
            normals.append(n)
            part_of.append(pi)
    return np.array(verts), faces, np.array(normals), part_of


KEY = np.array([-0.55, 0.75, -0.35]) / np.linalg.norm([-0.55, 0.75, -0.35])


def draw_piece(draw, cam, kind, color, base_rgb, pos, facing, scale=1.0):
    verts, faces, normals, part_of = mesh(kind)
    c, s = math.cos(facing), math.sin(facing)
    turn = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
    world = (verts @ turn.T) * scale + pos
    n_world = normals @ turn.T
    screen, depth = cam.project(world)
    n_cam = n_world @ cam.rot.T
    eye = -cam.fwd
    facing_cam = n_cam @ eye > -0.12
    diff = np.clip(n_cam @ KEY, 0, 1)
    half = (KEY + eye) / np.linalg.norm(KEY + eye)
    spec = np.clip(n_cam @ half, 0, 1) ** (28 if color else 18)
    rim = np.clip(1 - np.abs(n_cam @ eye), 0, 1) ** 3
    base = np.array(base_rgb, float)
    if color == chess.WHITE:
        rgb = base * (0.56 + 0.55 * diff)[:, None] + 60 * spec[:, None] + np.array((40, 50, 90)) * rim[:, None] * 0.35
    else:
        rgb = base * (0.55 + 0.9 * diff)[:, None] + 150 * spec[:, None] + np.array((80, 100, 190)) * rim[:, None] * 0.6
    rgb = np.clip(rgb, 0, 255).astype(int)
    order = sorted((i for i in range(len(faces)) if facing_cam[i]), key=lambda i: -depth[faces[i]].mean())
    for i in order:
        draw.polygon([tuple(screen[v]) for v in faces[i]], fill=tuple(rgb[i]))


# ---------- background and board ----------
@lru_cache(maxsize=4)
def background(theme):
    rng = random.Random(7)
    bg = THEMES[theme]["bg"]
    img = Image.new("RGB", (W // 2, H // 2), bg)
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(260):
        x, y = rng.randrange(-60, W // 2), rng.randrange(-60, H // 2)
        k = rng.uniform(0.45, 2.1)
        d.rectangle([x, y, x + rng.randrange(20, 90), y + rng.randrange(30, 180)],
                    fill=tuple(min(255, int(v * k)) for v in bg) + (70,))
    img = img.filter(ImageFilter.GaussianBlur(3))
    y = np.linspace(0, 1, H // 2)[:, None, None]
    arr = np.asarray(img, float) * (0.6 + 0.4 * np.clip(y * 3, 0, 1))
    return Image.fromarray(arr.astype(np.uint8)).resize((W * SS, H * SS), Image.BICUBIC)


def shade(rgb, k):
    return tuple(int(min(255, v * k)) for v in rgb)


def mix(a, b, k):
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b))


def square_quad(sq, y, inset=0.035):
    c = center(sq)
    h = 0.5 - inset
    return [c + np.array([dx, y, dz]) for dx, dz in ((-h, -h), (-h, h), (h, h), (h, -h))]


def draw_tile(draw, cam, sq, fill, y, thick=0.22):
    top = square_quad(sq, y)
    low = [p - np.array([0, thick + y, 0]) for p in top]
    st, _ = cam.project(top)
    sl, _ = cam.project(low)
    for i in range(4):
        j = (i + 1) % 4
        mid = (top[i] + top[j]) / 2 - center(sq)
        n = np.array([mid[0], 0, mid[2]]) @ cam.rot.T
        if n @ (-cam.fwd) > 0 and n[2] < 0.1:
            draw.polygon([tuple(st[i]), tuple(st[j]), tuple(sl[j]), tuple(sl[i])], fill=shade(fill, 0.55))
    draw.polygon([tuple(p) for p in st], fill=shade(fill, 1.07))
    inner, _ = cam.project(square_quad(sq, y, 0.075))
    draw.polygon([tuple(p) for p in inner], fill=fill)


def label_on_tile(img, cam, sq, y, text, alpha, ink=(24, 22, 60)):
    size = 200
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(tile).text((size / 2, size / 2), text, font=font(92), fill=ink + (int(255 * alpha),), anchor="mm")
    c = center(sq)
    ahead = -0.5 if math.cos(cam.spin) < 0 else 0.5
    # corners in text order: top-left, top-right, bottom-right, bottom-left
    quad, _ = cam.project([c + np.array([dx, y, dz]) for dx, dz in
                           ((-ahead, ahead), (ahead, ahead), (ahead, -ahead), (-ahead, -ahead))])
    x0, y0 = quad.min(0).astype(int)
    x1, y1 = quad.max(0).astype(int) + 1
    src = [(0, 0), (size, 0), (size, size), (0, size)]
    rows, rhs = [], []
    for (u, v), (sx, sy) in zip(src, quad - (x0, y0)):
        rows += [[sx, sy, 1, 0, 0, 0, -u * sx, -u * sy], [0, 0, 0, sx, sy, 1, -v * sx, -v * sy]]
        rhs += [u, v]
    coeffs = np.linalg.solve(np.array(rows, float), np.array(rhs, float))
    warped = tile.transform((x1 - x0, y1 - y0), Image.PERSPECTIVE, list(coeffs), Image.BICUBIC)
    img.paste(warped, (x0, y0), warped)


# ---------- effects ----------
def beam_points(a, b, curve, grow):
    p, q = center(a), center(b)
    pts = []
    for k in np.linspace(0, grow, 24):
        pt = p + (q - p) * k
        if curve:
            d = q - p
            side = np.array([-d[2], 0, d[0]]) / (np.linalg.norm(d) or 1)
            pt = pt + side * math.sin(math.pi * k) * 0.45
        pts.append(pt + np.array([0, 0.04, 0]))
    return pts


def add_glow(img, cam, shapes):
    """shapes: ('line'|'fill'|'ring', points3d, rgb, alpha, width). Drawn low-res, blurred, composited."""
    if not shapes:
        return
    k = 4 * SS
    small = (W // 4, H // 4)
    halo = Image.new("RGBA", small, (0, 0, 0, 0))
    core = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dh, dc = ImageDraw.Draw(halo), ImageDraw.Draw(core)
    for kind, pts, rgb, alpha, width in shapes:
        screen, depth = cam.project(pts)
        px = cam.focal / float(np.mean(depth)) * width
        a = int(255 * alpha)
        big = [tuple(p / k) for p in screen]
        mid = [tuple(p / SS) for p in screen]
        if kind == "fill":
            dh.polygon(big, fill=rgb + (a,))
        else:
            if kind == "ring":
                big, mid = big + big[:1], mid + mid[:1]
            if len(mid) < 2:
                continue
            dh.line(big, fill=rgb + (a,), width=max(2, int(px / 4 * 1.5)), joint="curve")
            dc.line(mid, fill=mix(rgb, (255, 255, 255), 0.45) + (int(a * 0.85),), width=max(2, int(px * 0.38)), joint="curve")
    halo = halo.filter(ImageFilter.GaussianBlur(3.2)).resize(img.size, Image.BILINEAR)
    core = core.filter(ImageFilter.GaussianBlur(2.0)).resize(img.size, Image.BILINEAR)
    img.paste(halo, (0, 0), halo)
    img.paste(core, (0, 0), core)


def sparks(draw, cam, seed, origin, progress, rgb):
    rng = random.Random(seed)
    for _ in range(240):
        ang, rad = rng.uniform(0, 2 * math.pi), math.sqrt(rng.random()) * 0.22
        born, speed = rng.random() * 0.55, rng.uniform(0.7, 2.3)
        age = progress - born
        if age <= 0 or age > 0.6:
            continue
        p = origin + np.array([math.cos(ang) * rad * (1 + age), rng.random() * 0.7 + speed * age, math.sin(ang) * rad * (1 + age)])
        (xy,), _ = cam.project([p])
        r = SS * rng.uniform(1.2, 3.2) * (1 - age / 0.6)
        col = mix(rgb, (255, 255, 240), rng.random() * 0.7)
        draw.ellipse([xy[0] - r, xy[1] - r, xy[0] + r, xy[1] + r], fill=col)


# ---------- captions, outro ----------
def layout_words(words, size, max_w):
    f = font(size)
    lines, line, width = [], [], 0.0
    space = f.getlength(" ")
    for item in words:
        w = f.getlength(item[0])
        if line and width + space + w > max_w:
            lines.append(line)
            line, width = [], 0.0
        width += (space if line else 0) + w
        line.append(item)
    if line:
        lines.append(line)
    return lines


def draw_captions(img, tl, t):
    cap = next((c for c in tl["captions"] if c["t0"] <= t < c["t1"]), None)
    if not cap:
        return
    # long sentences are shown as pages of two lines
    size = 44
    sentences, current = [], []
    for item in cap["words"]:
        current.append(item)
        if item[0].endswith((".", "?", "!")):
            sentences.append(current)
            current = []
    if current:
        sentences.append(current)
    pages = []
    for sentence in sentences:
        lines = layout_words(sentence, size, W - 120)
        if pages and len(pages[-1]) + len(lines) <= 2 and len(sentences) > 1 and len(sentence) < 3:
            pages[-1] += lines
        else:
            pages += [lines[i:i + 2] for i in range(0, len(lines), 2)]
    page = pages[0]
    for p in pages[1:]:
        if t >= p[0][0][1] - 0.08:
            page = p
    layer = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = font(size)
    for n, line in enumerate(page):
        x, y = 56.0, 24 + n * 56
        for word, when, color in line:
            k = ease((t - when + 0.05) / 0.14)
            alpha = int(255 * (0.42 + 0.58 * k))
            d.text((x + 2, y + 3), word, font=f, fill=(4, 6, 24, int(alpha * 0.6)))
            d.text((x, y), word, font=f, fill=TEXT[color] + (alpha,))
            x += f.getlength(word + " ")
    img.paste(layer, (0, 142), layer)


def draw_outro(img, outro, age, theme):
    d = ImageDraw.Draw(img, "RGBA")

    def block(text, size, y, start, rgb, highlight=None):
        k = ease((age - start) / 0.3)
        if k <= 0:
            return y
        f = font(size)
        for line in layout_words([(w,) for w in text.split()], size, W - 110):
            x = 56.0
            for (word,) in line:
                col = TEXT["gold"] if highlight and word.strip(".,!").lower() == highlight.lower() else rgb
                d.text((x, y + (1 - k) * 30), word, font=f, fill=col + (int(255 * k),))
                x += f.getlength(word + " ")
            y += int(size * 1.22)
        return y

    y = block(outro.get("title", "Follow for daily chess tips"), 62, 360, 0.05, (255, 255, 255))
    u = ease((age - 0.45) / 0.35)
    if u > 0:
        d.rounded_rectangle([56, y + 6, 56 + 360 * u, y + 13], 4, fill=(196, 170, 255, 255))
    y = block(outro.get("subtitle", ""), 36, y + 56, 0.55, (245, 245, 255), outro.get("highlight"))
    if outro.get("pill") and age > 1.0:
        k = ease((age - 1.0) / 0.3)
        f = font(26)
        w = f.getlength(outro["pill"])
        d.rounded_rectangle([56, y + 50, 56 + w + 44, y + 112], 14, fill=(244, 240, 236, int(255 * k)))
        d.text((78, y + 62), outro["pill"], font=f, fill=(70, 40, 170, int(255 * k)))


# ---------- frame ----------
class Scene:
    def __init__(self, game, tl, theme="royal", eval_bar=False):
        self.game, self.tl, self.theme, self.eval_bar = game, tl, theme, eval_bar
        self.flip = tl["hero"] == chess.BLACK

    def pieces(self, t):
        """pid -> (position, alpha-ish scale, burn progress, burn color)."""
        tl = self.tl
        state = {pid: center(sq) for pid, sq in tl["start"].items()}
        for pid, a, b, t0, t1, arc in tl["moves"]:
            if t < t0:
                continue
            k = ease((t - t0) / (t1 - t0))
            pos = center(a) + (center(b) - center(a)) * k
            pos[1] = math.sin(math.pi * k) * arc * min(1.0, 0.35 + np.linalg.norm(center(b) - center(a)) / 4)
            state[pid] = pos
        out = {pid: [pos, 1.0, 0.0, None] for pid, pos in state.items()}
        faded = set()  # pieces whose first fade has begun: later fade-ins must not hide them
        for pid, t0, t1, appear, extra in sorted(tl["fades"], key=lambda f: f[1]):
            if t < t0:
                if appear and pid not in tl["start"] and pid not in faded:
                    out.pop(pid, None)
                continue
            faded.add(pid)
            k = min(1.0, (t - t0) / (t1 - t0))
            if appear:
                out[pid] = [out[pid][0] if pid in out else center(extra), ease(k), 0.0, None]
            elif pid in out:
                if k >= 1:
                    out.pop(pid)
                elif extra and extra.startswith("burn:"):
                    out[pid][2], out[pid][3] = k, extra[5:]
                else:
                    out[pid][1] = 1 - ease(k)
        return out

    def camera(self, t):
        fx, fz, fit = 0.0, -0.1, 1.0
        for when, squares in self.tl["focus"]:
            if when > t:
                break
            k = ease((t - when) / 0.8)
            tx, tz, tzoom = self.framing(tuple(squares))
            fx += (tx - fx) * k
            fz += (tz - fz) * k
            fit += (tzoom - fit) * k
        yaw = math.radians(4.5) * math.sin(t * 0.33) + math.radians(1.5) * math.sin(t * 0.81)
        zoom = fit * (1.0 + 0.02 * math.sin(t * 0.21))
        return Camera(yaw, fx, fz, zoom, self.flip)

    def framing(self, squares):
        """Pan toward the active squares, and pull back if one would leave the frame."""
        pts = np.array([center(s) for s in squares])
        tx = float(np.clip((pts[:, 0].min() + pts[:, 0].max()) / 2 * 0.65, -1.7, 1.7))
        tz = float(pts[:, 2].mean() * 0.14)
        zoom = 1.0
        while zoom > 0.72:
            xy, _ = Camera(0.0, tx, tz, zoom, self.flip).project(pts)
            xy = xy / SS
            if xy[:, 0].min() > 60 and xy[:, 0].max() < W - 60 and xy[:, 1].max() < H - 60:
                break
            zoom -= 0.02
        return tx, tz, zoom

    def frame(self, t):
        tl, th = self.tl, THEMES[self.theme]
        board_end = tl["board_end"]
        slide = ease((t - board_end) / 0.4) if tl["outro"] else 0.0
        if slide >= 1:
            img = background(self.theme).reduce(SS)
            draw_outro(img, tl["outro"], t - board_end - 0.3, self.theme)
            return img
        cam = self.camera(t)
        img = background(self.theme).copy()
        draw = ImageDraw.Draw(img)

        tiles, labels, glows = {}, [], []
        for fx in tl["fx"]:
            e = envelope(t, fx["t0"], fx["t1"])
            if e <= 0:
                continue
            rgb = GLOW[fx["color"]]
            if fx["type"] == "tile":
                sq = chess.parse_square(fx["sq"])
                prev = tiles.get(sq, (0, rgb, 0))
                if e >= prev[0]:
                    tiles[sq] = (e, rgb, fx.get("lift", 0.12) * e)
                if fx.get("label"):
                    until = fx.get("label_until", fx["t1"])
                    fade = e * (1 - ease((t - until + 0.2) / 0.2))
                    if fade > 0.02:
                        labels.append((sq, fx["sq"], fade))
            elif fx["type"] == "ring":
                c = center(chess.parse_square(fx["sq"]))
                pts = [c + np.array([0.36 * math.cos(a), 0.05, 0.36 * math.sin(a)]) for a in np.linspace(0, 2 * math.pi, 28)]
                glows.append(("ring", pts, rgb, e, 0.11))
            else:
                grow = ease((t - fx["t0"]) / 0.4)
                pts = beam_points(chess.parse_square(fx["from"]), chess.parse_square(fx["to"]), fx.get("curve"), grow)
                glows.append(("line", pts, rgb, e * 0.9, 0.24))

        # thin base under the tiles, then tiles from far to near
        edge = [np.array([x, -0.24, z]) for x, z in ((-4.06, -4.06), (-4.06, 4.06), (4.06, 4.06), (4.06, -4.06))]
        pts, _ = cam.project(edge)
        draw.polygon([tuple(p) for p in pts], fill=shade(th["dark"], 0.35))
        depth = cam.project([center(s) for s in chess.SQUARES])[1]
        for sq in sorted(chess.SQUARES, key=lambda s: -depth[s]):
            light = (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
            fill = th["light"] if light else th["dark"]
            y = 0.0
            if sq in tiles:
                e, rgb, y = tiles[sq]
                fill = mix(fill, rgb, 0.92 * e)
            draw_tile(draw, cam, sq, fill, y)
        near = 7 if self.flip else 0
        for f in range(8):
            sq = chess.square(f, near)
            light = (f + near) % 2 == 1
            c = center(sq) + np.array([0.33, 0.02, -0.33]) * (-1 if self.flip else 1)
            (xy,), _ = cam.project([c])
            draw.text(tuple(xy), chess.FILE_NAMES[f], font=font(26), fill=th["dark"] if light else th["light"], anchor="mm")
        add_glow(img, cam, glows)
        for sq, text, a in labels:
            label_on_tile(img, cam, sq, tiles.get(sq, (0, 0, 0))[2] + 0.02, text, a)

        state = self.pieces(t)
        # soft shadows
        shadow = Image.new("L", (W // 4, H // 4), 0)
        ds = ImageDraw.Draw(shadow)
        for pid, (pos, scale, burn, _) in state.items():
            ring = [np.array([pos[0] + 0.12 + 0.33 * math.cos(a), 0.0, pos[2] + 0.02 + 0.3 * math.sin(a)]) for a in np.linspace(0, 2 * math.pi, 14)]
            p, _ = cam.project(ring)
            ds.polygon([tuple(v / (4 * SS)) for v in p], fill=int(105 * scale * (1 - burn) / (1 + pos[1])))
        shadow = shadow.filter(ImageFilter.GaussianBlur(2)).resize(img.size, Image.BILINEAR)
        img.paste((6, 8, 40), (0, 0), shadow)

        draw = ImageDraw.Draw(img)
        order = sorted(state, key=lambda p: -cam.project([state[p][0]])[1][0])
        for pid in order:
            pos, scale, burn, burn_color = state[pid]
            kind, color = self.game.kinds[pid]
            for p, when, new in tl["promos"]:
                if p == pid and t >= when:
                    kind = new
            sq_lift = 0.0
            if pos[1] == 0:
                f, r = int(round(pos[0] + 3.5)), int(round(pos[2] + 3.5))
                if 0 <= f < 8 and 0 <= r < 8:
                    sq_lift = tiles.get(chess.square(f, r), (0, 0, 0))[2]
            at = pos + np.array([0, sq_lift, 0])
            base = th["white"] if color == chess.WHITE else th["black"]
            facing = math.pi + 0.45 if color == chess.BLACK else -0.45
            if kind != chess.KNIGHT:
                facing = 0.0
            if burn > 0:
                base = mix(base, GLOW[burn_color], min(1.0, burn * 2.5))
                if burn < 0.6:
                    draw_piece(draw, cam, kind, color, base, at, facing, 1.08 - 1.08 * ease((burn - 0.3) / 0.3))
                sparks(draw, cam, pid, at, burn, GLOW[burn_color])
            elif scale > 0.02:
                draw_piece(draw, cam, kind, color, base, at, facing, 1.08 * scale)

        self.draw_ratings(img, cam, t)
        if self.eval_bar:
            self.draw_eval(img, t)
        img = img.reduce(SS)
        # darken the top so captions stay readable
        img.paste((8, 12, 40), (0, 0), top_fade())
        draw_captions(img, tl, t)
        if slide > 0:
            full = background(self.theme).reduce(SS)
            full.paste(img, (0, -int(H * slide)))
            return full
        return img

    def draw_ratings(self, img, cam, t):
        """Icons beside the top right of the rated piece, always facing the viewer and in front of the pieces."""
        for r in self.tl["ratings"]:
            age = t - r["t0"]
            k = envelope(t, r["t0"], r["t1"], 0.16, 0.15)
            if k <= 0:
                continue
            (xy,), depth = cam.project([center(r["sq"]) + np.array([0, 0.85, 0])])
            unit = cam.focal / depth[0] * SS  # one square, in pixels
            pop = 1 + 0.28 * math.sin(math.pi * min(age / 0.32, 1.0))
            size = max(2, int(unit * 0.52 * k * pop))
            margin = unit * 0.3
            right = (W - (26 if self.eval_bar else 4)) * SS - margin
            x, y = min(max(xy[0] + unit * 0.42, margin), right), xy[1]
            shadow = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
            ImageDraw.Draw(shadow).ellipse([size * 0.5, size * 0.56, size * 1.5, size * 1.56], fill=(0, 0, 0, 120))
            shadow = shadow.filter(ImageFilter.GaussianBlur(size * 0.06))
            img.paste(shadow, (int(x - size), int(y - size)), shadow)
            disc = icon(r["name"], size)
            img.paste(disc, (int(x - size / 2), int(y - size / 2)), disc)

    def draw_eval(self, img, t):
        value = None
        for when, v in self.tl["evals"]:
            if when <= t and v is not None:
                value = v
        if value is None:
            return
        share = 1 / (1 + math.exp(-value / 2.2))
        d = ImageDraw.Draw(img)
        x0, x1, y0, y1 = (W - 22) * SS, (W - 8) * SS, 380 * SS, 1180 * SS
        d.rectangle([x0, y0, x1, y1], fill=(28, 28, 44))
        d.rectangle([x0, y1 - (y1 - y0) * share, x1, y1], fill=(240, 236, 228))


@lru_cache(maxsize=1)
def top_fade():
    y = np.arange(H, dtype=float)
    a = np.clip((370 - y) / 150, 0, 1) * 120
    return Image.fromarray(np.repeat(a[:, None], W, 1).astype(np.uint8))
