#!/usr/bin/env python3
"""Build the ancient-map sprite (1x and @2x, PNG and JSON).

    python3 tools/build_sprite.py            writes sprite/ancient_map_sprite_<version>*
                                             and points the style at it
    python3 tools/build_sprite.py OUT_DIR    writes somewhere else, style untouched

The version comes from the drawings. Every new sprite therefore has a new URL, so
a browser can never combine a new style with an old sprite from its cache.

Needs Pillow and numpy. Output is deterministic: same script, same sprite.

Textures, land-cover patterns, hills and the _b/_c mountain variants are drawn
here. The buildings, the volcano and the first mountain variants are finished
drawings kept as @2x PNGs in tools/icons/ (edit those by hand).
"""
import hashlib, io, json, math, random, re, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "sprite"
STYLE = HERE.parent / "ancient_map_updated.json"
NAME = "ancient_map_sprite"
SS = 8                       # drawing scale; 1x units are used everywhere below
INK = (52, 36, 22)
PARCHMENT = (236, 219, 176)  # average of the parchment texture, also the halo colour
MOUNTAIN_HALO = 4.6


# ---------------------------------------------------------------- pen
class Pen:
    """Ink drawing on a transparent canvas, in 1x pixels. wrap=True makes it tile."""

    def __init__(self, w, h, seed, wrap=False):
        self.w, self.h, self.wrap = w, h, wrap
        self.rng = random.Random(seed)
        self.img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def _offsets(self, pts, pad):
        if not self.wrap:
            return [(0, 0)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        ox = [0] + [self.w] * (min(xs) < pad) + [-self.w] * (max(xs) > self.w - pad)
        oy = [0] + [self.h] * (min(ys) < pad) + [-self.h] * (max(ys) > self.h - pad)
        return [(a, b) for a in ox for b in oy]

    def line(self, pts, width, color=INK, alpha=255):
        r = width * SS / 2
        for ox, oy in self._offsets(pts, width + 1):
            q = [((x + ox) * SS, (y + oy) * SS) for x, y in pts]
            self.d.line(q, fill=color + (alpha,), width=max(1, round(width * SS)), joint="curve")
            for x, y in (q[0], q[-1]):
                self.d.ellipse((x - r, y - r, x + r, y + r), fill=color + (alpha,))

    def wobbly(self, a, b, width, amp=0.3, step=2.0, **kw):
        n = max(2, int(math.dist(a, b) / step))
        pts = []
        for i in range(n + 1):
            t = i / n
            k = amp if 0 < i < n else 0
            pts.append((a[0] + (b[0] - a[0]) * t + self.rng.uniform(-k, k),
                        a[1] + (b[1] - a[1]) * t + self.rng.uniform(-k, k)))
        self.line(pts, width, **kw)
        return pts

    def dot(self, x, y, r, color=INK, alpha=255):
        for ox, oy in self._offsets([(x, y)], r + 1):
            X, Y, R = (x + ox) * SS, (y + oy) * SS, r * SS
            self.d.ellipse((X - R, Y - R, X + R, Y + R), fill=color + (alpha,))

    def polygon(self, pts, color, alpha=255):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=color + (alpha,))


def scatter(w, h, dist, seed, squash=1.0, tries=1500):
    """Random points on a torus, never closer than dist. Fewer tries: looser, more gaps."""
    rng = random.Random(seed)
    pts, misses = [], 0
    while misses < tries:
        p = (rng.uniform(0, w), rng.uniform(0, h))
        for q in pts:
            dx, dy = abs(p[0] - q[0]), abs(p[1] - q[1])
            dx, dy = min(dx, w - dx), min(dy, h - dy) / squash
            if dx * dx + dy * dy < dist * dist:
                misses += 1
                break
        else:
            pts.append(p)
            misses = 0
    return sorted(pts, key=lambda p: p[1])


def washed(pen, color, alpha):
    """Put a faint colour wash under a pattern."""
    base = Image.new("RGBA", pen.img.size, color + (alpha,))
    base.alpha_composite(pen.img)
    return base


# ---------------------------------------------------------------- textures
def noise(n, beta, seed, lo=0, hi=1e9):
    """Seamless noise, -1..1. Larger beta is softer; lo/hi limit cycles per tile."""
    g = np.random.default_rng(seed)
    f = np.fft.fft2(g.standard_normal((n, n)))
    k = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.fftfreq(n)[None, :]) * n
    k[0, 0] = 1
    f *= k ** (-beta / 2) * ((k >= lo) & (k <= hi))
    f[0, 0] = 0
    a = np.fft.ifft2(f).real
    return np.clip(a / (a.std() * 2.5), -1, 1)


def texture(size, base, seed, cloud, grain, warm):
    # No cycles below 3 per tile: big blotches are what makes a repeat visible.
    n = size * 2
    c = noise(n, 2.6, seed, lo=3)
    v = c * cloud + noise(n, 1.2, seed + 1, lo=24, hi=n / 5) * grain
    v = np.round(v / 1.5) * 1.5
    t = np.stack([base[i] + v * (1, 1.06, warm)[i] for i in range(3)], -1)
    im = Image.fromarray(np.clip(t, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    return im


def parchment():
    size = 512
    im = texture(size, PARCHMENT, 11, cloud=7, grain=4, warm=1.5)
    pen = Pen(size, size, 5, wrap=True)
    r = pen.rng
    for _ in range(90):                                  # paper fibres
        x, y, a, l = r.uniform(0, size), r.uniform(0, size), r.uniform(0, math.pi), r.uniform(4, 13)
        pen.wobbly((x, y), (x + l * math.cos(a), y + l * math.sin(a)), 0.45, 0.6,
                   color=(150, 112, 66), alpha=r.randint(18, 42))
    for _ in range(120):                                 # foxing specks
        pen.dot(r.uniform(0, size), r.uniform(0, size), r.uniform(0.25, 0.7),
                color=(140, 98, 54), alpha=r.randint(25, 70))
    im.alpha_composite(pen.img.resize(im.size, Image.LANCZOS))
    return im


def water():
    size = 320
    im = texture(size, (158, 178, 164), 23, cloud=6, grain=2.5, warm=0.9)
    pen = Pen(size, size, 8, wrap=True)
    r = pen.rng
    for x, y in scatter(size, size, 50, 9):
        for k in range(r.choice((1, 1, 2))):             # little pen waves
            l, ox = r.uniform(8, 15), r.uniform(-4, 4)
            pts = [(x + ox + l * t / 10, y + k * 3.2 - 0.9 * math.sin(t / 10 * 2 * math.pi)) for t in range(11)]
            pen.line(pts, 0.6, color=(70, 104, 96), alpha=135)
    im.alpha_composite(pen.img.resize(im.size, Image.LANCZOS))
    return im


# ---------------------------------------------------------------- land cover
def tree(p, x, y, h, w, girth=1.0, trunk=0.28):
    """Pointed leaf-shaped crown on a visible trunk, shaded on the right."""
    r = p.rng
    crown = h * (1 - trunk)
    ww = h * r.uniform(0.22, 0.28) * girth
    top, bot = y - h, y - h + crown
    lean = r.uniform(-0.05, 0.05) * h
    left, right = [], []
    for i in range(9):
        t = i / 8
        s = math.sin(math.pi * t ** 1.2) if 0 < t < 1 else 0
        j = lambda: r.uniform(-0.015, 0.015) * h
        cx = x + lean * (1 - t)
        left.append((cx - ww * s + j(), top + crown * t))
        right.append((cx + ww * s + j(), top + crown * t))
    p.line(left, w, alpha=225)
    p.line(right, w * 1.15, alpha=235)
    p.line([(x, bot - crown * 0.12), (x + r.uniform(-.03, .03) * h, y)], w * 1.15, alpha=235)
    for k in range(1 if h < 8 else 2 if h < 12 else 3):  # shade strokes
        sx = x + ww * (0.62 - 0.27 * k)
        p.line([(sx, top + crown * (0.42 + 0.03 * k)), (sx - 0.02 * h, top + crown * (0.84 + 0.04 * k))], w * 0.95, alpha=215)
    if h >= 12:
        p.line([(x - h * .1, y + .2), (x + h * .16, y + .1)], w * 0.8, alpha=170)


def forest(size, h, dist, w, seed):
    p = Pen(size, size, seed, wrap=True)
    for x, y in scatter(size, size, dist, seed, squash=1.05, tries=45):
        tree(p, x, y, h * p.rng.uniform(0.76, 1.2), w, p.rng.uniform(0.8, 1.3), p.rng.uniform(0.24, 0.33))
    return p.img


# Whole trees for the style to place in woods too small for a pattern.
# Each tree: x, y in tree heights (y down), height, girth, trunk share.
GROVES = {
    "grove": [(-.30, -.52, .92, 1.0, .28), (.62, -.40, 1.12, .78, .24), (-1.02, -.10, .78, 1.25, .30),
              (.12, 0, 1.0, 1.15, .27), (1.28, .05, .74, 1.1, .32)],
    "copse": [(.30, -.45, .80, 1.2, .30), (-.42, -.12, 1.15, .82, .25), (.78, 0, .95, 1.1, .28)],
    "pair": [(-.36, -.16, .82, 1.25, .30), (.32, 0, 1.12, .88, .26)],
    "tree": [(0, 0, .96, 1.12, .28)],
}


def grove(h, w, seed, trees):
    p = Pen(round(h * 5), round(h * 3), seed)
    for x, y, k, girth, trunk in trees:
        tree(p, p.w / 2 + x * h, p.h - 3 + y * h, h * k, w, girth, trunk)
    return trimmed(p.img)


def rock(size, s, dist, w, seed):
    p = Pen(size, size, seed, wrap=True)
    r = p.rng
    for x, y in scatter(size, size, dist, seed, squash=0.8):
        for k in range(r.choice((1, 2, 2, 3))):
            q = s * r.uniform(0.55, 1.0) * (1 if k == 0 else 0.7)
            cx, cy = x + (k - 0.5) * s * 1.35, y + r.uniform(-.5, .7) * s
            pts = [(cx + q * math.cos(a) * r.uniform(.93, 1.07), cy + q * .82 * math.sin(a) * r.uniform(.93, 1.07))
                   for a in (i / 10 * 2 * math.pi for i in range(10))]
            p.line(pts + pts[:1], w, alpha=205)
            for m in (0.62, 0.3)[: 1 if s < 3 else 2]:
                p.line([(cx + q * m * math.cos(a), cy + q * .82 * m * math.sin(a)) for a in (-.5, 0, .5, 1.0, 1.5)], w * .8, alpha=165)
    return p.img


def grass(size, h, dist, w, seed):
    p = Pen(size, size, seed, wrap=True)
    r = p.rng
    for x, y in scatter(size, size, dist, seed):
        k = h * r.uniform(.8, 1.15)
        for a in (-.5, -.02, .45):
            p.line([(x + a * k * .25, y), (x + a * k * .6, y - k * .55), (x + a * k * 1.15, y - k * (1 - abs(a) * .4))],
                   w, color=(86, 88, 44), alpha=215)
    return washed(p, (150, 160, 100), 26)


def farmland(size, gap, w, seed):
    p = Pen(size, size, seed, wrap=True)
    r = p.rng
    rows = round(size / gap)
    for i in range(rows):
        y, x = (i + .5) * size / rows, r.uniform(0, gap * 2)
        end = x + size
        while x < end - gap * .8:
            l = min(r.uniform(gap * 1.2, gap * 3.4), end - gap * .5 - x)
            dy = r.uniform(-.12, .12) * gap
            p.wobbly((x, y + dy), (x + l, y + dy + r.uniform(-.1, .1) * gap), w, .22, color=(142, 108, 52), alpha=190)
            x += l + r.uniform(gap * .4, gap * 1.1)
    return washed(p, (224, 196, 116), 38)


def wetland(size, h, dist, w, seed):
    p = Pen(size, size, seed, wrap=True)
    r = p.rng
    for i, (x, y) in enumerate(scatter(size, size, dist, seed)):
        if i % 3:
            for a in (-.32, 0, .3):
                p.line([(x + a * h * .3, y), (x + a * h, y - h * (1 - abs(a) * .5))], w, color=(60, 88, 76), alpha=215)
            p.wobbly((x - h * .6, y + .5), (x + h * .6, y + .5), w * .9, .15, color=(70, 104, 96), alpha=170)
        else:
            p.wobbly((x - h * .7, y), (x + h * .7, y), w * .9, .3, color=(70, 104, 96), alpha=170)
    return washed(p, (118, 150, 134), 42)


def sand(size, dist, w, seed):
    p = Pen(size, size, seed, wrap=True)
    r = p.rng
    for i, (x, y) in enumerate(scatter(size, size, dist, seed)):
        if i % 8 == 0:
            l = dist * r.uniform(1.0, 1.6)
            p.line([(x - l + 2 * l * t / 8, y - l * .28 * math.sin(math.pi * t / 8)) for t in range(9)], w, color=(140, 104, 56), alpha=170)
        else:
            p.dot(x, y, w * r.uniform(.6, .95), color=(140, 104, 56), alpha=175)
    return washed(p, (232, 210, 146), 60)


def ice(size, s, dist, w, seed):
    p = Pen(size, size, seed, wrap=True)
    r = p.rng
    for x, y in scatter(size, size, dist, seed):
        k, a = s * r.uniform(.75, 1.15), r.uniform(-.2, .2)
        for b in (a, a + math.pi / 2):
            p.line([(x - k * math.cos(b), y - k * math.sin(b)), (x + k * math.cos(b), y + k * math.sin(b))], w, color=(112, 134, 142), alpha=190)
    return washed(p, (246, 247, 240), 165)


# ---------------------------------------------------------------- mountains
def jagged(r, a, b, rough):
    """Outline from a to b that steps down in uneven shoulders."""
    n = max(3, int(math.dist(a, b) / 4.2))
    pts = [a]
    for i in range(1, n):
        t = i / n + r.uniform(-.22, .22) / n
        off = r.uniform(-1, 1) * rough
        pts.append((a[0] + (b[0] - a[0]) * t + off * .5, a[1] + (b[1] - a[1]) * t + off))
    return pts + [b]


def peak(p, cx, base, w, h, lw=0.95):
    r = p.rng
    apex = (cx + r.uniform(-.04, .06) * w, base - h)
    L = jagged(r, apex, (cx - w * r.uniform(.5, .6), base - r.uniform(0, .03) * h), h * .055)
    R = jagged(r, apex, (cx + w * r.uniform(.44, .52), base), h * .045)
    foot = (apex[0] + w * r.uniform(-.06, .03), base - .2)
    ridge = jagged(r, apex, foot, .5)
    p.polygon(L + [foot] + R[::-1], PARCHMENT)

    # hatch the shaded (right) face, clipped to it
    face = Image.new("L", p.img.size, 0)
    ImageDraw.Draw(face).polygon([(x * SS, y * SS) for x, y in ridge + R[::-1]], fill=255)
    h_pen = Pen(p.w, p.h, r.random())
    gap = 1.75
    x = apex[0] - h
    while x < cx + w * .6:
        a = r.uniform(-.15, .15)
        h_pen.line([(x + a, base - h), (x + a + h * .72, base)], .62)
        x += gap
    y = base - h * .3                                    # darker toward the foot
    while y < base:
        x0 = r.uniform(apex[0], cx + w * .3)
        h_pen.line([(x0, y), (x0 + w * .16, y + h * .13)], .6)
        y += .8
    h_pen.img.putalpha(ImageChops.multiply(h_pen.img.getchannel("A"), face))
    p.img.alpha_composite(h_pen.img)

    p.line(ridge, lw * .85)
    p.line(L, lw)
    p.line(R, lw * 1.15)
    for i in range(1, len(L) - 1):                       # a few ticks on the lit face
        if h > 11 and r.random() < .6:
            x, y = L[i]
            p.line([(x + 1.2, y + 1.2), (x + r.uniform(2.6, 4), y + r.uniform(2.6, 4.4))], lw * .6, alpha=210)


def with_halo(img, radius, soft=0.0):
    pad = math.ceil((radius + soft) * SS) + SS
    big = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    big.alpha_composite(img, (pad, pad))
    # distance-like dilation: blur then threshold keeps the edge round
    a = big.getchannel("A").point(lambda v: 255 if v > 40 else 0)
    k = max(1, SS // 2)
    s = a.resize((a.width // k, a.height // k), Image.BOX)
    m = np.asarray(s) > 90
    rad = radius * SS / k
    out = np.zeros_like(m)
    R = int(rad)
    for dy in range(-R, R + 1):
        dx = int(math.sqrt(rad * rad - dy * dy))
        row = np.roll(m, dy, 0)
        c = np.cumsum(np.pad(row, ((0, 0), (dx + 1, dx))), 1)
        out |= (c[:, 2 * dx + 1:] - c[:, :-2 * dx - 1]) > 0
    halo = Image.fromarray((out * 255).astype("uint8")).resize(big.size, Image.BILINEAR)
    if soft:
        halo = halo.filter(ImageFilter.GaussianBlur(soft * SS))
    res = Image.new("RGBA", big.size, PARCHMENT + (0,))
    res.putalpha(halo)
    res.alpha_composite(big)
    return res


def trimmed(img):
    """Crop to content, then pad so the size is a whole number of 1x pixels."""
    img = img.crop(img.getchannel("A").point(lambda v: 255 if v > 4 else 0).getbbox())
    w, h = math.ceil(img.width / SS), math.ceil(img.height / SS)
    out = Image.new("RGBA", (w * SS, h * SS), PARCHMENT + (0,))
    out.alpha_composite(img, ((w * SS - img.width) // 2, (h * SS - img.height) // 2))
    return out


def cluster(peaks, seed, w, h):
    p = Pen(w, h, seed)
    for q in sorted(peaks, key=lambda q: q[1]):          # back to front
        peak(p, *q)
    return trimmed(with_halo(p.img, MOUNTAIN_HALO, 0.6))


# (centre x, foot y, width, height): one tall peak among medium and small ones
CLUSTERS = {
    "mountain_b": (72, 36, 3, [(12, 24, 15, 8), (27, 28, 21, 15), (43, 24, 24, 20), (58, 28, 18, 11), (40, 33, 14, 7)]),
    "mountain_c": (72, 36, 9, [(14, 30, 17, 10), (30, 25, 25, 20), (46, 28, 19, 13), (60, 24, 15, 9), (52, 33, 13, 6)]),
    "mountain_range_m_b": (104, 50, 14, [(15, 30, 17, 9), (32, 27, 22, 16), (50, 33, 31, 28), (68, 27, 22, 17), (86, 31, 18, 10), (28, 41, 20, 13), (70, 42, 24, 16), (50, 45, 15, 7)]),
    "mountain_range_m_c": (104, 50, 27, [(12, 37, 16, 8), (27, 32, 24, 18), (46, 26, 22, 15), (62, 34, 32, 29), (80, 28, 19, 12), (92, 34, 15, 8), (43, 43, 22, 14), (76, 44, 18, 10)]),
    "mountain_range_l_b": (158, 68, 31, [(16, 38, 18, 10), (34, 33, 24, 16), (54, 36, 30, 24), (79, 42, 40, 38), (101, 34, 28, 22), (121, 31, 22, 14), (139, 36, 19, 10), (28, 49, 24, 15), (52, 54, 30, 21), (102, 53, 34, 25), (125, 48, 24, 15), (77, 59, 21, 11), (41, 62, 17, 8), (118, 62, 18, 9)]),
    "mountain_range_l_c": (158, 68, 47, [(14, 45, 18, 9), (31, 39, 25, 17), (51, 32, 24, 15), (70, 35, 30, 23), (96, 40, 40, 37), (118, 33, 25, 17), (136, 39, 21, 13), (148, 46, 15, 8), (46, 52, 33, 25), (73, 54, 25, 16), (112, 55, 30, 21), (133, 55, 20, 11), (29, 60, 19, 9), (92, 62, 20, 10)]),
}


def hill(p, cx, base, w, h):
    """A low rounded hump with a few shade strokes: clearly not a mountain."""
    r = p.rng
    skew = r.uniform(-.12, .05)
    top = []
    for i in range(15):
        t = i / 14
        u = t + skew * math.sin(math.pi * t)
        top.append((cx - w / 2 + w * t, base - h * math.sin(math.pi * u) ** 1.25 + r.uniform(-.12, .12)))
    p.polygon(top, PARCHMENT)
    p.line(top[:8], .75)
    p.line(top[7:], 1.05)
    for k in range(4 if w > 17 else 3):
        x, y = top[8 + k]
        p.line([(x - .3, y + 1.3), (x + 1.1, min(base, y + 1.3 + h * (.42 - .05 * k)))], .6, alpha=225)


HILLS = {
    "hill": (52, 20, 2, [(17, 13, 20, 8.5), (35, 14, 17, 7), (25, 17.5, 15, 5.5)]),
    "hill_b": (52, 20, 6, [(15, 14.5, 17, 6.5), (32, 13, 22, 9), (42, 17, 14, 5)]),
    "hill_c": (52, 20, 12, [(24, 13, 21, 8), (40, 15.5, 15, 6), (13, 17, 15, 5.5)]),
}


def hills(w, h, seed, items):
    p = Pen(w, h, seed)
    for q in items:
        hill(p, *q)
    return trimmed(with_halo(p.img, 1.8, 0.5))


# ---------------------------------------------------------------- build
def cluster_colours(px, k, rounds=30):
    """Pick k colours that stand in for the RGBA pixels px (n, 4)."""
    cols, n = np.unique(px, axis=0, return_counts=True)
    if len(cols) <= k:
        return cols
    a = cols[:, 3:] / 255                                # compare as seen: faint pixels matter less
    pts, wt = np.hstack([cols[:, :3] * a, cols[:, 3:]]).astype(np.float32), n.astype(np.float64) ** .5
    mid, far = [int(n.argmax())], np.full(len(pts), np.inf)
    for _ in range(k - 1):                               # start spread out, so rare colours get a place
        far = np.minimum(far, ((pts - pts[mid[-1]]) ** 2).sum(1))
        mid.append(int((far * wt).argmax()))
    mid = pts[mid]
    for _ in range(rounds):
        near = nearest(pts, mid)
        w = np.bincount(near, wt, k)
        new = np.stack([np.bincount(near, wt * pts[:, c], k) for c in range(4)], 1)
        mid = np.where(w[:, None] > 0, new / np.maximum(w, 1e-9)[:, None], mid).astype(np.float32)
    mid[:, :3] /= np.maximum(mid[:, 3:], 1) / 255
    return np.clip(mid.round(), 0, 255).astype(np.uint8)


def nearest(pts, mid):
    d = (pts ** 2).sum(1)[:, None] - 2 * pts @ mid.T + (mid ** 2).sum(1)[None]
    return d.argmin(1)


def to_palette(sheet, boxes):
    """Store the sheet with 256 shared colours: about a third of the size of full colour.
    The big textures get shades of their own, everything else shares the rest."""
    a = np.array(sheet)
    out, pal = np.zeros(a.shape[:2], np.uint8), [np.zeros((1, 4), np.uint8)]
    rest = a[..., 3] > 0
    todo = []
    for box, k in boxes:
        m = np.zeros_like(rest)
        m[box[1]:box[3], box[0]:box[2]] = True
        rest &= ~m
        todo.append((m, k))
    todo.append((rest, 255 - sum(k for _, k in boxes)))
    for m, k in todo:
        px = a[m]
        cols = cluster_colours(px, k)
        u, inv = np.unique(px, axis=0, return_inverse=True)
        pre = lambda c: np.hstack([c[:, :3] * (c[:, 3:] / 255), c[:, 3:]]).astype(np.float32)
        out[m] = (nearest(pre(u), pre(cols)) + sum(map(len, pal)))[inv.ravel()]
        pal.append(cols)
    pal = np.vstack(pal)
    im = Image.fromarray(out, "P")
    im.putpalette(pal[:, :3].tobytes())
    return im, pal[:, 3].tobytes()


def build():
    s = {}                                               # name -> image at SS or @2x
    s["parchment_texture"], s["water_texture"] = parchment(), water()
    # MapLibre stretches fill patterns up to 2x between whole zooms, so these start small
    s["forest_xs"] = forest(160, 5.6, 5.9, .55, 101)
    s["forest_s"] = forest(176, 7.4, 7.4, .64, 102)
    s["forest_m"] = forest(208, 13.2, 12.6, .85, 103)
    s["forest_l"] = forest(240, 18, 18, 1.0, 104)
    for i, (n, trees) in enumerate(GROVES.items()):
        s[n + "_xs"], s[n + "_s"] = grove(7.4, .62, 170 + i, trees), grove(9.6, .72, 180 + i, trees)
    for stage, size, k in (("s", 112, .62), ("m", 144, .82), ("l", 176, 1.0)):
        s["rock_" + stage] = rock(size, 3.9 * k, 17 * k, .85 * k ** .5, 110)
        s["grass_" + stage] = grass(size, 6.4 * k, 15 * k, .8 * k ** .5, 120)
        s["farmland_" + stage] = farmland(size, 7.4 * k, .8 * k ** .5, 130)
        s["wetland_" + stage] = wetland(size, 6.6 * k, 16 * k, .8 * k ** .5, 140)
        s["sand_" + stage] = sand(size, 6.6 * k, .8 * k ** .5, 150)
        s["ice_" + stage] = ice(size, 2.5 * k, 14 * k, .7 * k ** .5, 160)
    for n, (w, h, seed, peaks) in CLUSTERS.items():
        s[n] = cluster(peaks, seed, w, h)
    for n, (w, h, seed, items) in HILLS.items():
        s[n] = hills(w, h, seed, items)
    drawn = set(s) - {"parchment_texture", "water_texture"}
    for f in sorted((HERE / "icons").glob("*.png")):
        s[f.stem] = Image.open(f).convert("RGBA")

    at2 = {n: im.resize((im.width * 2 // SS, im.height * 2 // SS), Image.BOX) if n in drawn else im for n, im in s.items()}
    at1 = {n: im.resize((im.width // 2, im.height // 2), Image.BOX) for n, im in at2.items()}

    order = sorted(at1, key=lambda n: (-at1[n].height, -at1[n].width, n))
    W, gap, pos, x, y, shelf = 1024, 3, {}, 0, 0, 0
    for n in order:                                      # shelf packing
        w, h = at1[n].size
        if x + w > W:
            x, y, shelf = 0, y + shelf + gap, 0
        pos[n], x, shelf = (x, y), x + w + gap, max(shelf, h)
    H = y + shelf
    files, version = {}, hashlib.sha256()
    for ratio, imgs, suffix in ((1, at1, ""), (2, at2, "@2x")):
        sheet = Image.new("RGBA", (W * ratio, H * ratio), (0, 0, 0, 0))
        index = {}
        for n in s:
            px, py = pos[n][0] * ratio, pos[n][1] * ratio
            sheet.paste(imgs[n], (px, py))
            index[n] = {"width": imgs[n].width, "height": imgs[n].height, "x": px, "y": py, "pixelRatio": ratio, "sdf": False}
        boxes = [((x0, y0, x0 + imgs[n].width, y0 + imgs[n].height), k) for n, k in (("parchment_texture", 48), ("water_texture", 32))
                 for x0, y0 in [(pos[n][0] * ratio, pos[n][1] * ratio)]]
        sheet, alpha = to_palette(sheet, boxes)
        buf = io.BytesIO()
        sheet.save(buf, "PNG", optimize=True, transparency=alpha)
        files[suffix + ".png"] = buf.getvalue()
        files[suffix + ".json"] = (json.dumps(index, indent=2) + "\n").encode()
        version.update(sheet.tobytes() + bytes(sheet.getpalette()) + alpha + files[suffix + ".json"])
    name = f"{NAME}_{version.hexdigest()[:8]}"
    OUT.mkdir(parents=True, exist_ok=True)
    for end, data in files.items():
        (OUT / (name + end)).write_bytes(data)
        print(name + end, f"{len(data) / 1e6:.2f} MB")
    if len(sys.argv) == 1:
        style = STYLE.read_text()
        STYLE.write_text(re.sub(r'("sprite": "[^"]*/)ancient_map_sprite\w*"', rf'\g<1>{name}"', style, count=1))
        print("style now uses", name)


if __name__ == "__main__":
    build()
