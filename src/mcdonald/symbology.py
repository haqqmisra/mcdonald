"""Reading the burned-in overlay: boresight, north pointer, corner brackets.

The overlay is the only instrument whose readings survive redaction on most
released clips. Range, altitude and pointing angles are usually blacked out or
never present, but the reticle and the north pointer are drawn in the open, and
both carry measurable information:

- the **boresight** (reticle intersection) is the origin every other screen
  measurement should be referenced to, and on a hand-held or re-photographed
  capture it is the only way to separate camera shake from object motion;
- the **north pointer** gives the sensor's azimuth. It is drawn at a radius
  that is fixed within a clip to a few tenths of a percent, so its *angle* is a
  real per-frame reading and its rotation rate is the line-of-sight azimuth
  rate. Pointing is therefore **not** withheld on clips that draw it, whatever
  a redaction tag says;
- the **corner brackets** mark the *next* narrower field of view, not the
  current one and not a fixed angle. They are read here only for the box they
  describe, which can identify a crop (PR149's bracket box is exactly half of
  1920x1080, which is how its 1028-row release was shown to be a crop of a
  1080-line original). Never derive a zoom ratio from them: use
  forensics.zoom_ratio, which fits it from the imagery.

Three detection routes, because the overlays differ:

    chroma      coloured symbology (PR149 magenta, PR144 orange): segment by
                saturation, then identify glyphs by shape and position.
    hue         one glyph in one saturated colour, in a box where one is given:
                warm (PR144's orange "N") where a warm glyph shows, else the hue
                the frames' own glyph has (PR058's magenta "N", `glyph_hue`).
    template    monochrome symbology (PR148 white-on-black): NCC of the first
                frame's glyph *gradient magnitude*, searched independently
                every frame. Gradient, because the sea brightness behind the
                glyph changes; independently, because a frame-to-frame walk
                drifts off as the codec redraws the strokes.
    lines       the reticle as lines rather than as glyphs (PR117): a
                Radon-style search scoring each candidate line by the white
                top-hat it sums. This is the route to use when the reticle is
                a periodic tick train -- phase correlation aliases onto the
                tick spacing and returns nonsense, and NCC of a large patch
                saturates.

Angle convention throughout: **theta is clockwise from screen-up**, measured
about the boresight, so theta = -azimuth. A pointer rotating with
d(theta)/dt > 0 means the platform is moving toward image-RIGHT across the
line of sight, and a stationary object nearer than the background then drifts
image-LEFT against it.

Two caveats that belong with every number this module produces:
- Reading theta as the line of sight's azimuth assumes the pointer is a dial
  (theta = -az), as PR051's MTS-B pointer is against its data bar's BRG (0.965
  +- 0.021 of it, and none of the heading), and as AARO's Puerto Rico WESCAM
  arrow and PR27/PR057a's slews show (2026-10-20) -- not north against the
  platform's heading, which turns only with the platform, nor ground north
  projected into the image, which turns faster or slower than the azimuth by
  up to 1/sin(depression). A display not yet checked against a readout of its
  sensor's azimuth may be either.
- The image is taken as level: a turn in azimuth moves the scene across it.
  Check that against the background flow before relying on the sign.
"""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy import ndimage

from . import forensics as vf
from .progress import PROCS_HELP, pooled, to_stderr, workers
from .report import Found, emit, inputs_of, said_to_stderr


# ---- glyphs -------------------------------------------------------------------------
def chroma_glyphs(rgb, chroma=40, min_area=12, max_side=60):
    """Coloured overlay glyphs: connected components of saturated pixels.

    max_side drops the redaction blocks, which are large; min_area drops codec
    speckle. Returns dicts with area, centroid, width and height."""
    sat = vf.chroma_of(rgb).astype(int)
    lab, _ = ndimage.label(sat > chroma, structure=np.ones((3, 3)))
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab), start=1):
        if sl is None:
            continue
        m = lab[sl] == i
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if int(m.sum()) < min_area or h > max_side or w > max_side:
            continue
        ys, xs = np.nonzero(m)
        out.append(dict(area=int(m.sum()), cx=float(xs.mean() + sl[1].start),
                        cy=float(ys.mean() + sl[0].start), w=w, h=h))
    return out


HUE_WIDTH = 30.0         # deg either side of a glyph's own hue: one named colour's sixth of the circle. PR058's "N" keeps
#                          nine in ten of its pixels within 9 deg of its hue (the worst of 565 frames: 23), and its hue itself
#                          moves 298-319 deg from frame to frame, the codec's doing


def hue_of(rgb):
    """Each pixel's hue in degrees, 0-360: red 0, yellow 60, green 120, cyan 180, blue 240, magenta 300 (meaningless on a grey
    pixel, which a chroma test keeps out)."""
    r, g, b = (rgb[..., i].astype(np.float64) for i in range(3))
    return np.degrees(np.arctan2(np.sqrt(3.0) * (g - b), 2.0 * r - g - b)) % 360.0


def _hue_mask(sub, chroma, warm, hue):
    """The pixels of one saturated colour: warm (red over blue by `warm`: PR144's orange) where `hue` is None, else within
    HUE_WIDTH of that hue."""
    m = vf.chroma_of(sub) > chroma
    if hue is None:
        return m & (sub[..., 0] > sub[..., 2] + warm)
    return m & (np.abs((hue_of(sub) - hue + 180.0) % 360.0 - 180.0) <= HUE_WIDTH)


def _glyph_sized(lab, min_h, max_h, min_w, max_w, min_area):
    """The labelled components as tall, as wide and as large as a glyph: [(area, slice, label)]."""
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab), start=1):
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        a = int((lab[sl] == i).sum())
        if min_h <= h <= max_h and min_w <= w <= max_w and a >= min_area:
            out.append((a, sl, i))
    return out


def hue_glyphs(rgb, box=None, chroma=70, warm=60, min_h=10, max_h=None, min_w=8,
               max_w=None, min_area=20, hue=None):
    """A single glyph in one saturated colour inside a search box: warm (PR144's orange "N") unless `hue` names
    another, in degrees (`hue_of`; PR058's magenta "N" is at 305: `glyph_hue` finds it).

    Returns its bounding-box centre, which for an "N" is a better centre than
    the centroid: the diagonal stroke biases the mean toward one side. At most 30 px
    tall and wide where no box is given; with one, the box says where the glyph is, and
    the size need only keep a redaction block out (60, as `chroma_glyphs`'s max_side):
    the red triangle of AARO's "Middle East Object" MTS-B display is 36-42 x 26-30 px."""
    max_h = max_h or (60 if box else 30)
    max_w = max_w or (60 if box else 30)
    y0, y1, x0, x1 = box or (0, rgb.shape[0], 0, rgb.shape[1])
    sub = rgb[y0:y1, x0:x1].astype(int)
    lab, _ = ndimage.label(ndimage.binary_closing(_hue_mask(sub, chroma, warm, hue), iterations=1))
    best = None
    for a, sl, _ in _glyph_sized(lab, min_h, max_h, min_w, max_w, min_area):
        if best is None or a > best[2]:
            best = ((sl[1].start + sl[1].stop - 1) / 2 + x0,
                    (sl[0].start + sl[0].stop - 1) / 2 + y0, a)
    return None if best is None else (best[0], best[1])


HUE_FRAMES = 0.5         # of the frames looked at, the share that must show a glyph of the one hue for it to be the pointer's


def glyph_hue(frames_rgb, box=None, chroma=70, min_h=10, max_h=None, min_w=8, max_w=None, min_area=20):
    """The hue a pointer is drawn in, where it is not warm: over a few frames, the largest glyph-sized patch of saturated
    colour in each (any hue), and the hue most of them share. (hue in degrees, frames that show it, frames looked at), or
    (None, 0, n) where under HUE_FRAMES of the frames show one hue within HUE_WIDTH.

    `hue_glyphs` asked for red over blue by 60 levels, PR144's orange. A magenta glyph has as much blue as red: PR058's
    "N" (2026-11-13, IDEAS.md GL5) is drawn at R 182, G 108, B 169, and of the 92-120 of its pixels saturated enough, none
    passed, on any frame. The colour is the display's choice, so it is read off the frames."""
    max_h = max_h or (60 if box else 30)
    max_w = max_w or (60 if box else 30)
    found = []
    for rgb in frames_rgb:
        y0, y1, x0, x1 = box or (0, rgb.shape[0], 0, rgb.shape[1])
        sub = rgb[y0:y1, x0:x1].astype(int)
        lab, _ = ndimage.label(ndimage.binary_closing(vf.chroma_of(sub) > chroma, iterations=1))
        sized = _glyph_sized(lab, min_h, max_h, min_w, max_w, min_area)
        if sized:
            _, sl, i = max(sized, key=lambda q: q[0])
            h = np.radians(hue_of(sub[sl])[lab[sl] == i])
            found.append(float(np.degrees(np.arctan2(np.sin(h).mean(), np.cos(h).mean())) % 360.0))
    n = len(frames_rgb)
    if not found:
        return None, 0, n
    f = np.array(found)
    off = lambda c: np.abs((f - c + 180.0) % 360.0 - 180.0)
    centre = f[int(np.argmax([(off(c) <= HUE_WIDTH).sum() for c in f]))]
    near = off(centre) <= HUE_WIDTH
    if near.sum() < HUE_FRAMES * n:
        return None, int(near.sum()), n
    h = np.radians(f[near])
    return float(np.degrees(np.arctan2(np.sin(h).mean(), np.cos(h).mean())) % 360.0), int(near.sum()), n


# ---- boresight ----------------------------------------------------------------------
RETICLE_WITHIN = 0.20    # of the frame's height: a reticle's ticks lie nearer the middle of the picture than this, inside the ring
#                          the pointer is looked for in (`north_from_chroma`'s r_frac)
RETICLE_TOL = 0.006      # of the frame's height (4 px at 720 lines): how far two ticks of one bar may sit apart across it, and a
#                          tick off the crossing the others give. PR058's arms keep one row to a pixel and sit 2 px either side
#                          of the upright's column. A tolerance of the drawing, not a level from a null.


def _crossing(ticks, shape):
    """Where two or three ticks of one reticle cross, (x, y), or None where they are not that. A tick is wider than tall
    and beside the crossing, or taller than wide and above or below it; the ticks of one bar keep its line; an upright
    gives the crossing's column and an arm its row, and two ticks on opposite sides give the other by their midpoint,
    which must agree with a tick that gives it too."""
    tol = RETICLE_TOL * shape[0]
    wide, tall = [t for t in ticks if t["w"] > t["h"]], [t for t in ticks if t["h"] > t["w"]]
    if not ticks or len(wide) + len(tall) < len(ticks):
        return None
    if any(max(v) - min(v) > tol for v in ([t["cy"] for t in wide], [t["cx"] for t in tall]) if v):
        return None

    def between(ts, c):
        v = sorted(t[c] for t in ts)
        return (v[0] + v[-1]) / 2 if len(v) == 2 else None

    x = float(np.mean([t["cx"] for t in tall])) if tall else between(wide, "cx")
    y = float(np.mean([t["cy"] for t in wide])) if wide else between(tall, "cy")
    if x is None or y is None:
        return None
    if any(abs(t["cx"] - x) <= abs(t["cy"] - y) for t in wide) or any(abs(t["cy"] - y) <= abs(t["cx"] - x) for t in tall):
        return None
    for mid, at in ((between(wide, "cx"), x), (between(tall, "cy"), y)):          # an opposite pair's midpoint against the other bar's tick
        if mid is not None and abs(mid - at) > tol:
            return None
    if len(wide) == 2 and (wide[0]["cx"] - x) * (wide[1]["cx"] - x) > 0 or len(tall) == 2 and (tall[0]["cy"] - y) * (tall[1]["cy"] - y) > 0:
        return None                                                               # two ticks of one bar on the same side of the crossing
    return float(x), float(y)


def reticle_ticks(rgb, glyphs=None):
    """The reticle's coloured ticks: the four glyphs nearest the middle of the picture, as ever -- unless some of the
    four lie beyond RETICLE_WITHIN of it and the two or three that do not are ticks of one reticle by themselves
    (`_crossing`): then those. PR058's MTS-B shows two to four of its four ticks from frame to frame (its upright ticks are
    2 px wide, and the codec's colour, kept at half the picture's resolution, loses one or both on 351 of 615 frames), and
    the fourth nearest glyph is then the north pointer, 195 px out. Where nothing is recognised as a reticle with fewer
    ticks, the four nearest stand, whatever they are, as before 2026-11-13."""
    g = glyphs if glyphs is not None else chroma_glyphs(rgb)
    cx0, cy0 = rgb.shape[1] / 2, rgb.shape[0] / 2
    r = lambda d: np.hypot(d["cx"] - cx0, d["cy"] - cy0)
    near = sorted(g, key=r)[:4]
    inside = [d for d in near if r(d) <= RETICLE_WITHIN * rgb.shape[0]]
    if 2 <= len(inside) < len(near) and _crossing(inside, rgb.shape) is not None:
        return inside
    return near


def reticle_from_chroma(rgb, glyphs=None):
    """Boresight from the reticle's coloured ticks (`reticle_ticks`): the mean of the four glyphs nearest the middle of
    the picture, or, where a reticle shows only two or three of its ticks, where those cross (`_crossing`). Until
    2026-11-13 it was the mean of the four nearest whatever they were: on PR058 three ticks and the north pointer, a
    boresight 54 px off (650.6, 306.8 for 640.5, 359.5), about which the pointer's turn would have read 39 % fast."""
    g = glyphs if glyphs is not None else chroma_glyphs(rgb)
    if len(g) < 4:
        return None
    ticks = reticle_ticks(rgb, g)
    if len(ticks) < 4:
        return _crossing(ticks, rgb.shape)
    return float(np.mean([t["cx"] for t in ticks])), float(np.mean([t["cy"] for t in ticks]))


def tophat(g, size=9):
    """Keeps the thin bright strokes of a reticle, drops the soft scene."""
    return np.maximum(g - ndimage.grey_opening(g, size=(size, size)), 0)


def _parabola(m, o, p):
    d = m - 2 * o + p
    return 0.0 if abs(d) < 1e-9 else float(np.clip((m - p) / (2 * d), -1, 1))


def _peak(m, o, p):
    """Where a parabola through three scores has its top, from -0.5 to 0.5 of a step; 0 when
    a neighbour is missing (-2, off the image) or the three do not make a peak."""
    if m <= -2 or p <= -2 or o < max(m, p):
        return 0.0
    return float(np.clip(_parabola(m, o, p), -0.5, 0.5))


def fit_line(g, intercepts, slopes, samples, vertical):
    """Best (intercept, slope) by summing the top-hat along each candidate line.

    vertical=True fits x = a + b*y over the y samples, else y = c + d*x.
    Sub-pixel on the intercept only: that is what the boresight needs, and the
    slope grid is already finer than the fit is stable to."""
    H, W = g.shape
    P = np.rint(intercepts[:, None, None] + slopes[None, :, None] * samples[None, None, :])
    P = P.astype(np.int32)
    T = np.broadcast_to(samples[None, None, :], P.shape)
    if vertical:
        score = (g[T, np.clip(P, 0, W - 1)] * ((P >= 0) & (P < W))).sum(2)
    else:
        score = (g[np.clip(P, 0, H - 1), T] * ((P >= 0) & (P < H))).sum(2)
    i, j = np.unravel_index(np.argmax(score), score.shape)
    di = _parabola(score[i - 1, j], score[i, j], score[i + 1, j]) if 0 < i < len(intercepts) - 1 else 0.0
    return float(intercepts[i] + di * (intercepts[1] - intercepts[0])), float(slopes[j]), float(score[i, j])


def boresight_from_lines(g, v_intercept, h_intercept, ys=None, xs=None,
                         v_slope=(-0.10, 0.10), h_slope=(-0.03, 0.15), refine=True):
    """Reticle intersection by fitting the two lines. No accumulation, so no
    drift: every frame is solved independently and absolutely.

    v_intercept/h_intercept are (lo, hi) search ranges for x at y=0 and y at
    x=0. ys/xs sample along each line and should skip the region where the
    other line and the object cross it."""
    H, W = g.shape
    ys = np.arange(0, H, 3) if ys is None else ys
    xs = np.arange(0, W, 3) if xs is None else xs
    t = tophat(g)
    a, b, s1 = fit_line(t, np.arange(*v_intercept, 1.0), np.arange(*v_slope, 0.004), ys, True)
    c, d, s2 = fit_line(t, np.arange(*h_intercept, 1.0), np.arange(*h_slope, 0.004), xs, False)
    if refine:
        a, b, s1 = fit_line(t, np.arange(a - 3, a + 3, 0.25),
                            np.arange(b - 0.004, b + 0.004, 0.0005), ys, True)
        c, d, s2 = fit_line(t, np.arange(c - 3, c + 3, 0.25),
                            np.arange(d - 0.004, d + 0.004, 0.0005), xs, False)
    y = (c + d * a) / (1 - d * b)
    return (a + b * y, y), (a, b, c, d), (s1, s2)


# ---- the north pointer --------------------------------------------------------------
def bearing(px, py, bore):
    """(radius, theta) of a point about the boresight; theta clockwise from up."""
    dx, dy = px - bore[0], py - bore[1]
    return float(np.hypot(dx, dy)), float(np.degrees(np.arctan2(dx, -dy)) % 360.0)


CENTRE_ARC = 60.0        # deg: the pointer's sweep over which the circle it draws is fitted for its own centre
CENTRE_RMS = 1.5         # px: the fit's residual under which the circle is taken
CENTRE_OFF = 1.5         # px: a fitted centre further than this from the boresight is used in its place
CENTRE_GATE = 4.0        # px: glyphs further than this off the fitted circle are dropped as mislocated


def pointer_centre(xs, ys, bore):
    """The circle the pointer's glyph draws, where it sweeps CENTRE_ARC or more about the boresight: dict(x, y, r, rms,
    arc_deg, kept -- a mask of the glyphs within CENTRE_GATE of it --, off_px from the boresight), or None. An MTS-B's
    "N" need not circle the reticle: on PR062 (2021/04/12, 136 deg of sweep) it circles (644.7, 366.0), 8.6 px from
    the reticle at (640.3, 358.5), at 199.9 px with a residual of 0.58 px; about the reticle its radius ran from 206
    to 191 px as it turned, and the angles were 3 deg off."""
    from scipy.optimize import least_squares
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    if len(xs) < 10:
        return None
    # a first look at the sweep, about the boresight, the same way (an unwrap runs on through a mislocated glyph's
    # jump, and read 488 deg on PR062)
    t0 = np.arctan2(xs - bore[0], -(ys - bore[1]))
    m0 = np.arctan2(np.sin(t0).mean(), np.cos(t0).mean())
    d0 = np.degrees((t0 - m0 + np.pi) % (2 * np.pi) - np.pi)
    arc = float(np.percentile(d0, 98) - np.percentile(d0, 2))
    if arc < CENTRE_ARC:
        return None
    r0 = float(np.median(np.hypot(xs - bore[0], ys - bore[1])))
    keep = np.ones(len(xs), bool)
    for _ in range(3):
        res = lambda q: np.hypot(xs[keep] - q[0], ys[keep] - q[1]) - q[2]
        q = least_squares(res, [bore[0], bore[1], r0], loss="soft_l1", f_scale=2.0).x
        keep = np.abs(np.hypot(xs - q[0], ys - q[1]) - q[2]) <= CENTRE_GATE
    d = np.hypot(xs[keep] - q[0], ys[keep] - q[1]) - q[2]
    # the sweep again, on the glyphs kept and about the circle found, as the span holding 96 % of them about their
    # circular mean: a few glyphs mislocated onto other marks that lie on the circle would fill the gaps (PR062: 342
    # deg counting every glyph, 290 counting those on the circle, 129 this way: 96 % of its 136)
    tk = np.arctan2(xs[keep] - q[0], -(ys[keep] - q[1]))
    mid = np.arctan2(np.sin(tk).mean(), np.cos(tk).mean())
    dk = np.degrees((tk - mid + np.pi) % (2 * np.pi) - np.pi)
    arc = float(np.percentile(dk, 98) - np.percentile(dk, 2)) if keep.sum() > 1 else 0.0
    if arc < CENTRE_ARC:
        return None
    return dict(x=float(q[0]), y=float(q[1]), r=float(q[2]), rms=float(np.sqrt(np.mean(d ** 2))), arc_deg=arc,
                kept=keep, off_px=float(np.hypot(q[0] - bore[0], q[1] - bore[1])))


def north_from_chroma(rgb, bore=None, r_frac=(0.20, 0.36)):
    """The "N" as the odd glyph out in an annulus about the boresight.

    The four corner brackets also sit in that annulus, but they come as a
    symmetric set of four; the pointer does not, which is what distinguishes
    it without hard-coding any coordinate."""
    g = chroma_glyphs(rgb)
    if len(g) < 5:
        return None
    bore = bore or reticle_from_chroma(rgb, g)
    if bore is None:
        return None
    ticks = reticle_ticks(rgb, g)                   # the four nearest the middle, or a reticle's two or three: what is left may be the pointer
    cx0, cy0 = rgb.shape[1] / 2, rgb.shape[0] / 2
    rest = [d for d in sorted(g, key=lambda d: np.hypot(d["cx"] - cx0, d["cy"] - cy0)) if not any(d is t for t in ticks)]
    best = None
    for d in rest:
        r = np.hypot(d["cx"] - bore[0], d["cy"] - bore[1])
        if not (r_frac[0] * rgb.shape[0] <= r <= r_frac[1] * rgb.shape[0]):
            continue
        mirrored = any(abs((o["cx"] - bore[0]) + (d["cx"] - bore[0])) < 12
                       and abs(abs(o["cy"] - bore[1]) - abs(d["cy"] - bore[1])) < 12
                       for o in rest if o is not d)
        if mirrored:
            continue
        if best is None or d["area"] > best["area"]:
            best = d
    if best is None:
        return None
    r, th = bearing(best["cx"], best["cy"], bore)
    return dict(x=best["cx"], y=best["cy"], r_px=r, theta_deg=th, bore=bore, quality=1.0)


def _grad(a, sigma=0.8):
    a = ndimage.gaussian_filter(a, sigma)
    return np.hypot(ndimage.sobel(a, 0), ndimage.sobel(a, 1))


def make_glyph_template(grey, box, grad=None):
    """Gradient-magnitude template of the glyph in (x0, y0, x1, y1). `grad`, where given, is `_grad(grey)` made already
    (`glyphs_to_try` has every frame's): the template is cut from it, the same numbers, rather than the whole frame's
    gradients made again for each glyph tried (2026-11-18: 24 times on PR113, a second of its 41-s case on the card)."""
    x0, y0, x1, y1 = box
    t = (_grad(grey) if grad is None else grad)[y0:y1, x0:x1]
    return t - t.mean()


def north_from_template(grey, tpl, box, bore, search=(20, 45, 19), min_ncc=0.7):
    """Locate the glyph by NCC of gradient magnitude, searched from its
    original box every frame -- never chained, so nothing accumulates.

    search is (dx, up, down) in pixels. min_ncc guards the failure that costs
    a wrong reading: over bright texture the match wanders and still returns a
    position, so a low peak must be reported as unsolved, not as a number.

    The position is the best whole-pixel shift moved by a parabola through the
    peak and its two neighbours, across and down, separately: PR135's "N" read
    at one whole-pixel place on 600 frames, 0.29 deg a step at r = 198. A peak
    on the edge of the search has no neighbour outside it and stays whole."""
    x0, y0, x1, y1 = box
    h, w = tpl.shape
    G = _grad(grey)
    sx, su, sd = search
    tn = float(np.sqrt((tpl * tpl).sum()))
    S = np.full((su + sd + 1, 2 * sx + 1), -2.0)
    for i, dy in enumerate(range(-su, sd + 1)):
        for j, dx in enumerate(range(-sx, sx + 1)):
            b = G[y0 + dy:y0 + dy + h, x0 + dx:x0 + dx + w]
            if b.shape != tpl.shape:
                continue
            b = b - b.mean()
            den = tn * float(np.sqrt((b * b).sum()))
            if den > 0:
                S[i, j] = float((tpl * b).sum() / den)
    i, j = np.unravel_index(np.argmax(S), S.shape)
    c = float(S[i, j])
    fy = _peak(S[i - 1, j], c, S[i + 1, j]) if 0 < i < S.shape[0] - 1 else 0.0
    fx = _peak(S[i, j - 1], c, S[i, j + 1]) if 0 < j < S.shape[1] - 1 else 0.0
    dx, dy = j - sx + fx, i - su + fy
    gx, gy = (x0 + x1 - 1) / 2 + dx, (y0 + y1 - 1) / 2 + dy
    r, th = bearing(gx, gy, bore)
    return dict(x=gx, y=gy, r_px=r, theta_deg=th, bore=bore, quality=c) if c >= min_ncc else None


_G = {}


def _init(clip, bore=None, method=None, box=None, tpl=None, tpl_box=None, kw=None):
    _G.update(clip=clip, bore=bore, method=method, box=box, tpl=tpl, tpl_box=tpl_box, kw=kw or {})


def _north(n):
    """Frame n's reading, a row of `north_series`, or None where the pointer is not found."""
    clip, bore, method, kw = _G["clip"], _G["bore"], _G["method"], _G["kw"]
    if method == "chroma":
        s = north_from_chroma(clip.rgb(n), bore, **kw)
    elif method == "hue":
        p = hue_glyphs(clip.rgb(n), box=_G["box"], **kw)
        if p is None:
            s = None
        else:
            r, th = bearing(p[0], p[1], bore)
            s = dict(x=p[0], y=p[1], r_px=r, theta_deg=th, bore=bore, quality=1.0)
    else:
        s = north_from_template(clip.grey(n), _G["tpl"], _G["tpl_box"], bore, **kw)
    return (n, float(clip.t(n)), s["x"], s["y"], s["r_px"], s["theta_deg"], s["quality"]) if s else None


def north_series(clip, frames, bore, method="chroma", box=None, tpl_box=None, progress=None, stop=None,
                 what="North pointer", procs=None, **kw):
    """(frame, t, x, y, r_px, theta_deg, quality) over `frames`, unsolved dropped.

    Every frame is solved independently, so a gap is a gap and not a drift -- and on `procs`
    processes (`progress.pooled`; 0: in this one)."""
    if method not in ("chroma", "hue", "template"):
        raise ValueError(f"unknown method {method!r}")
    tpl = None
    if method == "template":
        if tpl_box is None:
            raise ValueError("method='template' needs tpl_box=(x0,y0,x1,y1) of the glyph")
        tpl = make_glyph_template(clip.grey(clip.n0), tpl_box)
    rows = pooled(procs, _north, frames, _init, (clip, bore, method, box, tpl, tpl_box, kw), 4, progress, stop, what,
                  pixels=clip.W * clip.H)
    return np.array([r for r in rows if r], float).reshape(-1, 7)


def unwrap_theta(theta):
    """Angles in degrees, unwrapped, so a fit across the 0/360 seam is sane."""
    return np.degrees(np.unwrap(np.radians(np.asarray(theta, float))))


def rotation_rate(series, t0=None, t1=None):
    """d(theta)/dt in deg/s over a time window, with the radius as a check.

    The radius is the check that matters: the pointer is drawn at a fixed
    radius, so a radius that wanders means the glyph was mislocated and the
    angle cannot be trusted either."""
    if len(series) < 3:
        return None
    t, r, th = series[:, 1], series[:, 4], unwrap_theta(series[:, 5])
    s = np.ones(len(t), bool)
    if t0 is not None:
        s &= t >= t0
    if t1 is not None:
        s &= t < t1
    if s.sum() < 3:
        return None
    slope, intercept = np.polyfit(t[s], th[s], 1)
    resid = th[s] - (slope * t[s] + intercept)
    n, spread = int(s.sum()), float(((t[s] - t[s].mean()) ** 2).sum())
    se = float(np.sqrt((resid ** 2).sum() / (n - 2) / spread)) if n > 2 and spread > 0 else None
    return dict(dtheta_dt=float(slope), dtheta_dt_se=se, theta_mean=float(th[s].mean()),
                r_mean=float(r[s].mean()), r_sd=float(r[s].std()),
                r_frac_sd=float(r[s].std() / max(r[s].mean(), 1e-9)),
                resid_rms=float(np.sqrt((resid ** 2).mean())), n=int(s.sum()),
                t0=float(t[s].min()), t1=float(t[s].max()))


def cross_los_sense(dtheta_dt, resolvable=None):
    """What the pointer's rotation says about the platform's motion.

    theta = -azimuth, so a pointer turning clockwise on screen means the
    line-of-sight azimuth is decreasing. Returns the direction the platform
    moves across the line of sight, and the direction parallax would push a
    stationary object nearer than the background. `resolvable` (deg/s) is the
    slowest rotation the method could have seen over the window: below it the
    sense is not measured, whatever the fit's sign."""
    if abs(dtheta_dt) < max(1e-3, resolvable or 0.0):
        return dict(platform=None, parallax=None,
                    note="no measurable rotation: the sense is undetermined, not zero")
    right = dtheta_dt > 0
    return dict(platform="image-right" if right else "image-left",
                parallax="image-left" if right else "image-right",
                note="a stationary object nearer than the background drifts opposite "
                     "to the platform's cross-LOS motion")


def true_bearing(screen_dir_deg, theta_north_deg):
    """A screen direction turned into a compass bearing, using the pointer.

    Both angles are in the package convention (clockwise from screen-up), and
    the pointer shows where north lies in the image, so the bearing is simply
    the difference. This is the payoff of using one convention everywhere: a
    motion direction measured by `kinematics` or `comotion` can be compared
    directly with a pointer reading.

    Still an image-plane bearing. A ground bearing needs the depression angle
    as well, because the down-range axis is compressed by sin(depression)."""
    return float((screen_dir_deg - theta_north_deg) % 360.0)


# ---- corner brackets ----------------------------------------------------------------
def bracket_box(rgb, bore=None, area=(150, 400), tol=0.06):
    """The box the four L-glyphs mark, centroid to centroid, as (w, h).

    This is the NEXT field of view, not the current one. Its use is geometric:
    a box that is an exact fraction of a standard raster identifies a crop
    (PR149's is 959 x 540, half of 1920 x 1080, so its 1028-row release is a
    crop of a 1080-line original).

    The four are found as a *symmetric set*: four glyphs sharing the same
    |dx| and |dy| about the boresight, one per quadrant. Anything weaker
    invents boxes -- the north pointer is glyph-sized too, and sits nearer the
    boresight than the brackets do, so "the nearest in each quadrant" picks it
    up and returns a box that was never drawn."""
    g = chroma_glyphs(rgb)
    bore = bore or reticle_from_chroma(rgb, g) or (rgb.shape[1] / 2, rgb.shape[0] / 2)
    cand = [d for d in g if area[0] < d["area"] < area[1]]
    if len(cand) < 4:
        return None
    for d in cand:
        d["adx"], d["ady"] = abs(d["cx"] - bore[0]), abs(d["cy"] - bore[1])
    best = None
    for seed in cand:
        if seed["adx"] < 1 or seed["ady"] < 1:
            continue
        near = [d for d in cand
                if abs(d["adx"] - seed["adx"]) <= tol * seed["adx"]
                and abs(d["ady"] - seed["ady"]) <= tol * seed["ady"]]
        quad = {}
        for d in near:
            quad.setdefault((d["cx"] > bore[0], d["cy"] > bore[1]), d)
        if len(quad) == 4 and (best is None or seed["adx"] > best[0]["adx"]):
            best = (seed, quad)
    if best is None:
        return None
    quad = best[1]
    w = float(np.mean([d["adx"] for d in quad.values()])) * 2
    h = float(np.mean([d["ady"] for d in quad.values()])) * 2
    return (w, h)


# ---- the stage ------------------------------------------------------------------------
# The smallest step each method moves the glyph's position in. Hue takes a bounding box's
# centre, so half pixels; the template is searched at whole pixels and its peak placed between
# them by a parabola (until 2026-09-23 it was whole pixels), and chroma is a centroid of many
# pixels, both finer than any step -- unless the glyph is itself drawn at whole pixels, which
# `measure` looks for (drawn_at_whole_pixels) and then gives the template a step of 1 again.
POSITION_STEP_PX = {"template": None, "hue": 0.5, "chroma": None}
TRIAL = 20        # frames, spread over the clip, that a method chosen automatically must solve one of
WHOLE_PX, WHOLE_SHARE = 0.1, 0.9    # a glyph within 0.1 px of a whole pixel, across and down, on 90 % of
                                    # frames is drawn at whole pixels (one moving freely: ~4 % of them)


def trial_frames(frames, n=TRIAL):
    """`n` of `frames`, spread evenly from the first to the last."""
    if len(frames) <= n:
        return list(frames)
    return [frames[i] for i in np.unique(np.linspace(0, len(frames) - 1, n).round().astype(int))]


OVERLAY_MIN = 0.001   # share of the picture the survey's static mask holds as drawn: under it nothing is drawn on the
                      # frames at all (IMG_5611, a phone: 0.00 %; a burned-in display is a few percent: PR44 3.1 %, PR113 3.5 %)


# A pointer read on a phone's or a consumer program's video (the amateur handoff's decision 10, Jacob 2026-11-22; method
# section 119): a display's pointer moves round a fixed center at a steady radius, is drawn on most frames, and turns as a
# sensor's line of sight does -- steadily. Clip D (a phone's daytime clip from a car) "solved" a chroma pointer on 59 of
# 175 frames, 377 px out, turning 13 deg/s: colored things of the scene, not a display. On a sensor's video the pointer
# is read as before, whatever these say.
POINTER_MOST = 0.5       # of the frames read, the share the pointer must be found on: "most frames" (HUE_FRAMES' rule)
POINTER_RADIUS = 0.02    # its radius's scatter over its mean: the rule a drawn pointer's reading is held to (`radius_is_fixed`)
POINTER_RESID = 5.0      # deg: the most its angle may scatter about a steady turn. The 13 reference displays read by chroma
#                          scatter 0.02-0.74 deg; a tolerance of the drawing, not a level from a null (method section 119)


def pointer_test(series, frames_read, whole):
    """The test a pointer read on a phone's or a consumer program's video must pass to be a display's (POINTER_MOST,
    POINTER_RADIUS, POINTER_RESID): dict(share, radius_sd_share, resid_deg, rate_deg_s, passed, why) -- `why` the parts
    that failed, in plain words, or None."""
    share = len(series) / max(frames_read, 1)
    sd = whole["r_frac_sd"] if whole else None
    resid = whole["resid_rms"] if whole else None
    why = []
    if share < POINTER_MOST:
        why.append(f"it was found on {len(series)} of {frames_read} frames, not most of them")
    if sd is None or sd > POINTER_RADIUS:
        why.append("its distance from the center is not steady" if sd is not None else "too few frames to say how it turned")
    if resid is not None and resid > POINTER_RESID:
        why.append(f"its angle jumps by {resid:.0f} degrees about a steady turn")
    return dict(share=share, radius_sd_share=sd, resid_deg=resid, rate_deg_s=whole["dtheta_dt"] if whole else None,
                passed=not why, why="; ".join(why) or None)


def display_holds(fields):
    """Whether the symbology step found a display that holds across the clip: True for any case read as a sensor's
    (no `display` field: every PURSUE video and reference case, as before), False where nothing is drawn (`method`
    "none"); on a phone's or a consumer program's video (`display`, set only there), where something stays drawn across
    the clip (OVERLAY_MIN of the picture) or a pointer passed its test (`pointer_test`). `report.Case.consumer` asks it."""
    if not fields or fields.get("method") == "none":
        return False
    d = fields.get("display")
    return True if d is None else bool(d.get("holds"))


def overlay_share(masks):
    """How much of the picture stays drawn across the clip, from the survey's static masks (`forensics.static_masks`:
    `graphics`, the pixels that keep a colour cast or stay put and sharp while the scene changes); None without them."""
    if not masks or masks.get("graphics") is None:
        return None
    return float(np.mean(np.asarray(masks["graphics"], bool)))


def measure(clip, step=3, method="auto", bore=None, box=None, tpl_box=None, min_ncc=0.7, windows=None,
            out=None, say=print, progress=None, stop=None, procs=None, search=None, centre=None, masks=None, phone=False):
    """The overlay's own readings as a stage: the boresight, the north pointer's angle in
    every step-th frame and its rotation over `windows` ((t0, t1) in seconds; the whole
    clip if none), and the corner brackets. Writes <out>_north.csv. The pointer's angle and radius are
    about the circle it draws where it sweeps enough to fit one (`pointer_centre`) or where `centre` gives
    it (from another clip of the same display), else about the boresight.

    Asked first, with `masks` (the survey's static masks) and a method chosen automatically: is anything drawn on
    the frames at all? A phone's or any consumer camera's video has no overlay (`overlay_share` under OVERLAY_MIN),
    so there is no pointer to look for, and the stage says so and stops -- on IMG_5611 the hue method went on to
    read 270 frames and fit a "pointer" to whatever was warm-coloured, 646 px from the boresight (an agent's bug
    report, 2026-10-28). A method chosen automatically is then tried on TRIAL frames spread over the clip,
    and if it solves none of them the stage ends there: on PR135, whose pointer is a
    white "N", `auto` fell to hue and read 600 frames for eight minutes to find nothing.

    `phone`: the file was written by a phone or consumer software (`phone.history`'s `consumer`, or a camera's record;
    `stages.run_case` says so). A pointer the automatic methods read there must pass a test of its own (`pointer_test`)
    or it is not taken for a display's, and the fields say whether a display holds across the clip (`display`,
    `display_holds`). Without it every field is as it was."""
    frames = list(range(clip.n0, clip.n1 + 1, step))
    first = clip.rgb(clip.n0)
    found_bore = None if bore else reticle_from_chroma(first)
    how = "given" if bore else ("coloured reticle" if found_bore else "frame centre")
    bore = tuple(bore) if bore else (found_bore or (clip.W / 2.0, clip.H / 2.0))
    auto = method == "auto"
    drawn = overlay_share(masks)

    def with_display(fields, test=None):
        """On a phone's or a consumer program's video: whether a display holds across the clip (`display_holds`)."""
        if phone:
            fields["display"] = dict(drawn_share=drawn, least=OVERLAY_MIN, pointer=test,
                                     holds=bool((drawn is not None and drawn >= OVERLAY_MIN) or (test and test["passed"])))
        return fields
    if auto and found_bore is None and not tpl_box and drawn is not None and drawn < OVERLAY_MIN:
        fields = dict(boresight=dict(x=float(bore[0]), y=float(bore[1]), how=how), method="none", method_chosen_automatically=True,
                      trial=None, frames_tried=0, frames_solved=0, radius=None, radius_is_fixed=None, rotation=[], glyphs_to_try=None,
                      corner_brackets=None, overlay=dict(drawn_share=drawn, least=OVERLAY_MIN))
        result = dict(boresight=f"({bore[0]:.1f}, {bore[1]:.1f})  [{how}]",
                      overlay=f"none: {drawn:.2%} of the picture stays drawn across the clip (a burned-in display is a few percent)")
        return Found("symbology", result, fields,
                     no_power=[("north pointer", f"no overlay: {drawn:.2%} of the picture stays drawn across the clip, where a "
                                                 "burned-in display holds a few percent -- a phone's or any consumer camera's video -- "
                                                 "so no pointer was looked for. Given --method, --box or --tpl-box the frames would be read "
                                                 "all the same")])
    if auto:
        method = "chroma" if north_from_chroma(first, bore) else ("template" if tpl_box else "hue")
    kw = {}
    if method == "hue":
        kw["box"] = box
    if method == "template":
        kw["min_ncc"] = min_ncc
        if search:
            kw["search"] = tuple(search)
    trial, colour = None, None
    if method == "hue":
        # What colour is it drawn in? Warm, as PR144's orange "N", where a warm glyph shows on any of TRIAL frames spread
        # over the clip: every clip read so until 2026-11-13 is read so still. Else the hue the frames' own glyph has
        # (`glyph_hue`: PR058's magenta "N", which the warm test passed on no frame).
        tried = trial_frames(frames)
        got = north_series(clip, tried, bore, method=method, tpl_box=tpl_box, progress=progress, stop=stop,
                           what=f"Trying {method}", procs=procs, **kw)
        colour = dict(hue_deg=None, how="warm: red over blue, as an orange or red glyph is")
        if not len(got):
            hue, shown, of = glyph_hue([clip.rgb(n) for n in tried], box=box)
            if hue is not None:
                kw["hue"] = hue
                colour = dict(hue_deg=hue, how=f"the glyph's own, on {shown} of {of} frames spread over the clip", width_deg=HUE_WIDTH)
                got = north_series(clip, tried, bore, method=method, tpl_box=tpl_box, progress=progress, stop=stop,
                                   what=f"Trying {method}", procs=procs, **kw)
        if auto:
            trial = dict(frames=len(tried), solved=len(got))
    elif auto and method != "chroma":           # chroma was chosen because it solved a frame already
        tried = trial_frames(frames)
        got = north_series(clip, tried, bore, method=method, tpl_box=tpl_box, progress=progress, stop=stop,
                           what=f"Trying {method}", procs=procs, **kw)
        trial = dict(frames=len(tried), solved=len(got))
    if trial and not trial["solved"]:
        series = np.zeros((0, 7))
    else:
        series = north_series(clip, frames, bore, method=method, tpl_box=tpl_box, progress=progress, stop=stop, procs=procs,
                              **kw)
    bb = bracket_box(first, bore)
    fields = dict(boresight=dict(x=float(bore[0]), y=float(bore[1]), how=how), method=method, method_chosen_automatically=auto,
                  trial=trial, frames_tried=trial["frames"] if trial and not trial["solved"] else len(frames),
                  frames_solved=len(series), radius=None, radius_is_fixed=None, rotation=[], glyphs_to_try=None,
                  corner_brackets=None if not bb else dict(width_px=float(bb[0]), height_px=float(bb[1]),
                                                           of_frame=[bb[0] / clip.W, bb[1] / clip.H]))
    result = dict(boresight=f"({bore[0]:.1f}, {bore[1]:.1f})  [{how}]")
    if colour and colour["hue_deg"] is not None:    # only where it is not warm: every other clip's fields are what they were
        fields["pointer_colour"] = colour
        result["pointer colour"] = f"hue {colour['hue_deg']:.0f} deg (red 0, green 120, blue 240), {colour['how']}"
    if bb:
        result["corner brackets"] = (f"{bb[0]:.0f} x {bb[1]:.0f} px -- these mark the NEXT "
                                     "field of view and must not be read as a zoom ratio")
    if trial and not trial["solved"]:
        tried = trial_frames(frames)
        glyphs = glyphs_to_try(clip, tried, bore, procs=procs)
        fields["glyphs_to_try"] = glyphs
        listed = (" Glyphs the template follows at a fixed radius, any of which may be the pointer: "
                + "; ".join(f"at ({g['x']:.0f}, {g['y']:.0f}), {g['theta_deg']:.0f} deg from screen-up: --tpl-box "
                            + ",".join(map(str, g["tpl_box"])) for g in glyphs)
                + ". Which is north is yours to say: look at them with `mcdonald look VIDEO --frame "
                + f"{clip.n0} --size 5`." if glyphs else "")
        return Found("symbology", result, with_display(fields),
                     no_power=[("north pointer", f"no coloured pointer on the first frame, and {method} found none on "
                                                 f"{trial['frames']} frames spread over the clip, so the rest were not "
                                                 "read. " + NOT_COLOURED + listed)])
    if not len(series):
        return Found("symbology", result, with_display(fields),
                     no_power=[("north pointer", "the pointer was not found in any frame, so there is no rotation "
                                                 "to read; another method, a search box or a glyph template may find it")])
    fields["pointer_centre"] = None
    pc = (dict(x=float(centre[0]), y=float(centre[1]), how="given") if centre else None)
    if pc is None and method != "atflir":
        fit = pointer_centre(series[:, 2], series[:, 3], bore)
        if fit and fit["rms"] <= CENTRE_RMS and fit["off_px"] > CENTRE_OFF:
            dropped = int((~fit["kept"]).sum())
            series = series[fit["kept"]]
            fields["frames_solved"] = len(series)
            pc = dict(x=fit["x"], y=fit["y"], r=fit["r"], rms=fit["rms"], arc_deg=fit["arc_deg"], off_px=fit["off_px"],
                      dropped=dropped, how="fitted")
        elif fit:
            fields["pointer_centre_fit"] = {k: v for k, v in fit.items() if k != "kept"}
    if pc:
        for i in range(len(series)):
            series[i, 4], series[i, 5] = bearing(series[i, 2], series[i, 3], (pc["x"], pc["y"]))
        fields["pointer_centre"] = pc
        result["pointer centre"] = (f"({pc['x']:.1f}, {pc['y']:.1f}), {pc['how']}" +
                                    (f": {pc['off_px']:.1f} px from the boresight, radius {pc['r']:.2f} px, residual "
                                     f"{pc['rms']:.2f} px over {pc['arc_deg']:.0f} deg of sweep, {pc['dropped']} glyphs off it "
                                     "dropped; angles about it" if pc["how"] == "fitted" else "; angles about it"))
    files = []
    if out:
        import csv
        with open(f"{out}_north.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["frame", "t_s", "glyph_x", "glyph_y", "r_px", "theta_deg", "quality"])
            for r in series:
                w.writerow([int(r[0]), round(r[1], 4), round(r[2], 2), round(r[3], 2),
                            round(r[4], 2), round(r[5], 3), round(r[6], 3)])
        files.append(f"{out}_north.csv")
        say(f"wrote {out}_north.csv: {len(series)}/{len(frames)} frames solved")

    whole = rotation_rate(series)
    npw = []
    test = pointer_test(series, len(frames), whole) if phone and auto and method in ("chroma", "hue") else None
    if test and not test["passed"]:            # not a display's pointer: nothing of it is read as one (decision 10)
        with_display(fields, test)
        for k in ("north pointer", "pointer centre", "pointer colour"):
            result.pop(k, None)
        result["north pointer"] = (f"none: what the {method} method found on {len(series)} of {len(frames)} frames is not a "
                                   f"display's pointer ({test['why']})")
        return Found("symbology", result, fields, files=files,
                     no_power=[("north pointer", f"no display's pointer: on a phone's or a consumer camera's video, what the {method} "
                                                 f"method found is not one. {test['why'][0].upper()}{test['why'][1:]}. Things of "
                                                 "that color in the scene pass for a pointer there")])
    step_px = POSITION_STEP_PX.get(method)
    fields["drawn_at_whole_pixels"] = None
    if method == "template":
        # the peak placed between pixels finds where the glyph is drawn -- and an overlay drawn
        # at whole pixels (PR135's "N": within 0.04 px of one on all 600 frames) moves in whole
        # pixels whatever reads it, so there the step is the video's, and it stays
        c0, c1 = (tpl_box[0] + tpl_box[2] - 1) / 2, (tpl_box[1] + tpl_box[3] - 1) / 2
        off = lambda v, c: np.abs((v - c) - np.round(v - c))
        on = (off(series[:, 2], c0) < WHOLE_PX) & (off(series[:, 3], c1) < WHOLE_PX)
        fields["drawn_at_whole_pixels"] = bool(on.mean() >= WHOLE_SHARE)
        if fields["drawn_at_whole_pixels"]:
            step_px = 1.0
    fields["position_step_px"] = step_px
    fields["theta_step_deg"] = fields["theta_deg_per_px_of_boresight"] = None
    if whole:
        fields["radius"] = dict(mean_px=whole["r_mean"], sd_px=whole["r_sd"], sd_share=whole["r_frac_sd"])
        # one pixel across the radius is 1/r of a radian: how finely a whole-pixel position reads the
        # angle, and how far the angle moves for each pixel the boresight is off (PR135: a boresight
        # 4 px from the hand tool's gave 41.73 deg against 40.38, at r = 198)
        per_px = float(np.degrees(1.0 / whole["r_mean"]))
        fields["theta_deg_per_px_of_boresight"] = per_px
        fields["theta_step_deg"] = step_px * per_px if step_px else None
        fields["radius_is_fixed"] = whole["r_frac_sd"] <= 0.02
        result["north pointer"] = (f"{len(series)}/{len(frames)} frames solved ({method}); radius {whole['r_mean']:.2f} "
                                   f"+/- {whole['r_sd']:.2f} px")
        if not fields["radius_is_fixed"]:
            npw.append(("north pointer", "the pointer's radius is not fixed, and it is drawn at a constant radius: "
                                         "frames were mislocated, so the angles are unreliable"
                                         + ("; in a picture with colour of its own, other coloured features pass for "
                                            "glyphs: a coloured pointer is read by --method hue --box Y0,Y1,X0,X1 round it "
                                            "(AARO's MTS-B red triangle, 2026-10-26), a white or grey one by --method template "
                                            "--tpl-box X0,Y0,X1,Y1" if method == "chroma" else "")))
    else:
        npw.append(("north pointer", "fewer than three frames solved, so no rotation can be fitted"))
    for t0, t1 in (windows or [(None, None)]):
        rr = rotation_rate(series, t0, t1)
        if rr:
            # a steady rotation shows once it has moved the glyph one step over the window, and once
            # it is outside twice the fit's own standard error: the step binds a method that places
            # the glyph coarsely, the scatter one that places it finely (the template since its
            # sub-pixel peak, and chroma, which had no bound here at all but 1e-3 deg/s)
            span = rr["t1"] - rr["t0"]
            one_step = fields["theta_step_deg"] / span if fields["theta_step_deg"] and span > 0 else None
            two_se = 2 * rr["dtheta_dt_se"] if rr["dtheta_dt_se"] is not None else None
            rr["resolvable_deg_per_s"] = max((v for v in (one_step, two_se) if v is not None), default=None)
            rr["resolvable_by"] = (None if rr["resolvable_deg_per_s"] is None else
                                   "one step" if rr["resolvable_deg_per_s"] == one_step else "scatter")
            fields["rotation"].append(dict(rr, sense=cross_los_sense(rr["dtheta_dt"], rr["resolvable_deg_per_s"])))
    if fields["rotation"]:
        rr = fields["rotation"][0]
        result["pointer rotation"] = f"{rr['dtheta_dt']:+.3f} deg/s over t {rr['t0']:.2f}-{rr['t1']:.2f} s (residual {rr['resid_rms']:.2f} deg)"
    return Found("symbology", result, with_display(fields, test), no_power=npw, files=files)


def glyphs_to_try(clip, frames, bore, most=6, procs=None):
    """[dict(x, y, r_px, theta_deg, tpl_box, solved)]: compact glyphs on the first frame that the template
    method follows over `frames` at a fixed radius from the boresight -- what a white or grey pointer
    looks like to it, found without being told where. It does not choose among them: a fixed tick of
    the reticle, a digit that does not change and PR135's "N", which turns by a fraction of a degree,
    all keep a fixed radius, and which one is north is for whoever looks (the agent's item 9 (a),
    which asked for the brightest glyph at a fixed radius).

    Candidates: the detector's spots at 5 px, bright and dark, the strongest 40, between 0.12 and 0.45
    of the frame's height from the boresight and not within 12 px of a black block (whose corners keep
    a fixed radius too), with one at the same radius (3 px) on the last of the frames. The strongest of
    those, each in a box as `look --frame` prints it, is followed over the frames within 24 px of where
    it was on the one before (PR148's "N" turns 40 px and back over the clip; PR135's 13), until
    `most` are found (a caption's letters outshine PR135's "N", and are gone on the next frame). A
    glyph solved on nine in ten, with its radius steady to 2 %, is listed."""
    from .look import tpl_box as box_of
    first, last = clip.grey(frames[0]), clip.grey(frames[-1])
    yy, xx = np.mgrid[:clip.H, :clip.W]
    r = np.hypot(xx - bore[0], yy - bore[1])
    outside = (r < 0.12 * clip.H) | (r > 0.45 * clip.H)          # looked for only in the ring: a caption outshines it
    lab, k = ndimage.label(first < 10)                             # and not at the corners of a redaction block, which hold
    if k:                                                          # still at a fixed radius too
        big = np.isin(lab, 1 + np.nonzero(ndimage.sum(np.ones_like(first), lab, range(1, k + 1)) >= 1500)[0])
        outside |= ndimage.binary_dilation(big, iterations=12)
    rad = lambda x, y: float(np.hypot(x - bore[0], y - bore[1]))
    at_last = [(x, y) for d in (False, True) for x, y, _ in vf.source_candidates(last, outside, 5.0, d, n_max=40, min_resp=20.0)]
    cands = [(v, x, y) for d in (False, True) for x, y, v in vf.source_candidates(first, outside, 5.0, d, n_max=40, min_resp=20.0)
             if any(abs(rad(x, y) - rad(a, b)) <= 3.0 for a, b in at_last)]
    # each frame's gradients on threads of this process: a 1080p one is 8 MB, and twenty of them sent back from a
    # pool's processes took longer than making them here one after another (2026-10-10, PR113: 26 s against 9.5)
    with ThreadPoolExecutor(min(workers(procs, clip.W * clip.H) or 1, len(frames))) as ex:
        grads = dict(zip(frames, ex.map(lambda n: _grad(clip.grey(n)), frames)))
    out, reach = [], 24
    for v, x, y in sorted(cands, reverse=True)[:4 * most]:
        b = box_of(x, y, 5.0, clip.W, clip.H)
        x0, y0, x1, y1 = b
        if any(np.hypot(g["x"] - x, g["y"] - y) <= 8.0 for g in out):     # the same glyph, at the other polarity
            continue
        if x0 < reach or y0 < reach or x1 + reach > clip.W or y1 + reach > clip.H:
            continue
        tpl = make_glyph_template(first, b, grad=grads[frames[0]])       # `first`'s own gradients, made above
        got, ox, oy = [], 0, 0
        for n in frames:                                  # north_from_template's match, at once over the search, which
            X0, Y0 = x0 + ox - reach, y0 + oy - reach     # follows the glyph from one of these frames to the next
            if X0 < 0 or Y0 < 0 or x1 + ox + reach > clip.W or y1 + oy + reach > clip.H:
                continue
            S = vf.zncc(tpl, grads[n][Y0:y1 + oy + reach, X0:x1 + ox + reach])
            i, j = np.unravel_index(np.argmax(S), S.shape)
            if S[i, j] >= 0.7 and 0 < i < S.shape[0] - 1 and 0 < j < S.shape[1] - 1:      # not on the search's edge
                ox, oy = ox + j - reach, oy + i - reach
                gx, gy = (x0 + x1 - 1) / 2 + ox, (y0 + y1 - 1) / 2 + oy
                got.append(dict(zip(("r_px", "theta_deg"), bearing(gx, gy, bore))))
        rr = np.array([g["r_px"] for g in got])
        if len(got) >= 0.9 * len(frames) and rr.std() <= 0.02 * rr.mean() and len(out) < most:
            out.append(dict(x=round(float(x), 1), y=round(float(y), 1), r_px=round(float(rr.mean()), 1),
                            theta_deg=round(float(np.median([g["theta_deg"] for g in got])), 1), tpl_box=list(b),
                            solved=len(got)))
    return out


NOT_COLOURED = ("A pointer drawn in white or grey, as on PR135 and PR148, is found by its shape: "
                "--method template --tpl-box x0,y0,x1,y1, a box round the glyph on the first frame "
                "(`mcdonald look VIDEO --frame N` rings it among its candidates and prints where each one is).")


def said(fields):
    """What `mcdonald symbology` prints of the readings, from their fields."""
    L = []
    c = fields.get("pointer_colour")
    if c:
        L.append(f"the pointer is drawn at hue {c['hue_deg']:.0f} deg (red 0, green 120, blue 240): {c['how']}; glyphs within "
                 f"{c['width_deg']:.0f} deg of it are read")
    r = fields["radius"]
    if r:
        L.append(f"radius {r['mean_px']:.2f} +/- {r['sd_px']:.2f} px "
                 f"({r['sd_share']:.2%} of it) -- the check that the glyph was found, "
                 "not the scene")
        if not fields["radius_is_fixed"]:
            L.append("  WARNING: the radius is not fixed. The pointer is drawn at a constant "
                     "radius, so this means mislocated frames; the angles are unreliable.")
    per_px, step = fields.get("theta_deg_per_px_of_boresight"), fields.get("theta_step_deg")
    pc = fields.get("pointer_centre")
    if per_px and pc:
        L.append(f"theta is measured about the circle the pointer draws, centred at ({pc['x']:.1f}, {pc['y']:.1f}) "
                 f"({pc['how']}), not the boresight: each pixel that centre is off moves theta by up to {per_px:.2f} deg")
    elif per_px:
        L.append(f"theta is measured about the boresight, and is only as good as it: each pixel the boresight "
                 f"is off moves theta by up to {per_px:.2f} deg (its rate much less, while the pointer turns little)")
    if step:
        L.append(f"the {fields['method']} method places the glyph to {fields['position_step_px']:g} px, so theta "
                 f"moves in steps of {step:.2f} deg")
    if step and fields.get("drawn_at_whole_pixels"):
        L.append("  (the template places it between pixels, and found it drawn at whole pixels: the step is the video's)")
    elif per_px and not step:
        L.append(f"the {fields['method']} method places the glyph between pixels, so theta has no step; "
                 "what it can see is set by the scatter from frame to frame")
    L.append("rotation of the pointer (theta clockwise from screen-up, = -azimuth)")
    for rr in fields["rotation"]:
        lab = f"t {rr['t0']:6.2f}-{rr['t1']:6.2f} s"
        L.append(f"  {lab}: theta {rr['theta_mean']:8.2f} deg, d(theta)/dt = "
                 f"{rr['dtheta_dt']:+.3f} deg/s  (n={rr['n']}, residual {rr['resid_rms']:.2f} deg)")
        if rr.get("resolvable_deg_per_s"):
            if rr.get("resolvable_by", "one step") == "one step":
                L.append(f"    one step over this window is {rr['resolvable_deg_per_s']:.3f} deg/s: "
                         "a slower rotation would not have moved the glyph")
            else:
                L.append(f"    twice the fit's standard error is {rr['resolvable_deg_per_s']:.3f} deg/s: "
                         "a slower rotation is lost in the frame-to-frame scatter")
        s = rr["sense"]
        if s["platform"]:
            L.append(f"    -> platform moves {s['platform']} across the LOS; "
                     f"a stationary object nearer than the background drifts {s['parallax']}")
        else:
            L.append(f"    -> {s['note']}")
    return L


def _brackets_said(fields):
    bb = fields["corner_brackets"]
    if not bb:
        return []
    return [f"corner brackets: box {bb['width_px']:.0f} x {bb['height_px']:.0f} px "
            f"({bb['of_frame'][0]:.3f} x {bb['of_frame'][1]:.3f} of the frame). "
            "These mark the NEXT field of view -- do not read a zoom ratio off them."]


# ---- CLI ----------------------------------------------------------------------------
def main():
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--workdir")
    ap.add_argument("--n0", type=int)
    ap.add_argument("--n1", type=int)
    ap.add_argument("--step", type=int, default=3, help="measure every step-th frame")
    ap.add_argument("--method", default="auto", choices=["auto", "chroma", "hue", "template", "atflir"],
                    help="atflir: the Navy's ATFLIR display, which draws no pointer: its fields of text (`mcdonald.atflir`)")
    ap.add_argument("--read", metavar="FIELD:LOOK=VALUE,...;...", help="with --method atflir: what each look of each "
                    "field says, read off its sheet (`az:A=-8,B=-7;zoom:A=1,B=2`; signed, right of the nose +)")
    ap.add_argument("--clock", metavar="X0,Y0,X1,Y1", help="with --method atflir: the display's clock (its seconds' last "
                    "digit becomes a set of digit templates, and each look gets a suggested reading)")
    ap.add_argument("--clock-at", metavar="FRAME:DIGIT", help="with --clock: what the clock's last digit reads on one frame")
    ap.add_argument("--letters", metavar="X0,Y0,X1,Y1=TEXT[@FIRST-LAST];...",
                    help="with --clock: boxes of text that does not change, and what each says (`198,13,226,25=RTCL`), its "
                         "glyphs taken as letters beside the clock's digits; the words given in --read for the field of "
                         "view and the camera (NAR, IR) are taken so too")
    ap.add_argument("--bore", help="x,y of the boresight (default: frame centre, or the "
                                   "coloured reticle when one is found)")
    ap.add_argument("--box", help="y0,y1,x0,x1 to look for the pointer's glyph in, by its colour (hue): warm where a warm glyph "
                                  "shows, else the colour the glyph there has")
    ap.add_argument("--tpl-box", help="x0,y0,x1,y1 of the glyph in the first frame (template)")
    ap.add_argument("--min-ncc", type=float, default=0.7)
    ap.add_argument("--search", metavar="DX,UP,DOWN", help="how far the template looks from the glyph's first place, px "
                    "(default 20,45,19: across, up, down; widen it where the glyph travels further)")
    ap.add_argument("--windows", help="t0:t1,... time windows to fit the rotation over")
    ap.add_argument("--pointer-centre", metavar="X,Y", help="the centre of the circle the pointer draws, if not the "
                    "boresight (fitted on another clip of the same display: the pointer's angle is read about it)")
    ap.add_argument("--out", metavar="DIR", help="case directory for results "
                    "(default: ./<tag>, or $MCDONALD_CASES/<tag>; with --n0/--n1, the segment's own folder in it, <tag>/segment-<n0>-<n1>)")
    ap.add_argument("--procs", type=int, default=None, help=PROCS_HELP)
    ap.add_argument("--json", action="store_true",
                    help="print the readings as JSON on stdout, as fields (the envelope every command prints); "
                         "everything else goes to stderr")
    args = ap.parse_args()
    if args.method == "atflir":
        return _atflir(args)
    with said_to_stderr(args.json) as lines:
        found, clip = _main(args)
    code = 0 if found.fields["frames_solved"] else vf.EXIT_NOTHING
    if args.json:
        emit(found.envelope("symbology", inputs_of(args), clip, said=lines, exit_code=code,
                            error=None if not code else found.no_power[0][1]))
    return code


def _atflir(args):
    """`--method atflir`: the ATFLIR's fields of text, their looks and changes, and with --read their values."""
    from . import atflir
    with said_to_stderr(args.json) as lines:
        video, tag, _ = vf.resolve(args.video)
        clip = vf.Clip(video, args.workdir, args.n0, args.n1)
        print(f"{video.name}: {clip.W}x{clip.H}, {clip.fps:.3f} fps, frames {clip.n0}-{clip.n1}")
        clock = None
        if args.clock:
            if not args.clock_at:
                raise SystemExit("--clock needs --clock-at FRAME:DIGIT, what its last digit reads on one frame")
            fr, _, dg = args.clock_at.partition(":")
            clock = ([int(v) for v in args.clock.split(",")], int(fr), int(dg))
        if args.letters and not clock:
            raise SystemExit("--letters goes with --clock: the letters are matched beside the clock's digits")
        try:
            letters = atflir.parse_letters(args.letters)
        except ValueError as e:
            raise SystemExit(str(e))
        found = atflir.measure(clip, atflir.parse_read(args.read), vf.out_prefix(args.out, tag, vf.named(args.n0, args.n1, clip)), tag, clock=clock,
                               fixed=letters)
        print("\n".join(atflir.said(found.fields)) if found.fields else "")
        for w in found.no_power:
            print(f"no power: {w[1]}")
        for x in found.needs:
            print(f"needs: {x}")
        for f in found.files:
            print(f"wrote {f}")
    code = vf.EXIT_NOTHING if found.no_power and not found.fields.get("fields") else 0
    if args.json:
        emit(found.envelope("symbology", inputs_of(args), clip, said=lines, exit_code=code,
                            error=None if not code else found.no_power[0][1]))
    return code


def _main(args):
    video, tag, _ = vf.resolve(args.video)
    clip = vf.Clip(video, args.workdir, args.n0, args.n1)
    print(f"{video.name}: {clip.W}x{clip.H}, {clip.fps:.3f} fps, frames {clip.n0}-{clip.n1}")
    ints = lambda text: tuple(int(v) for v in text.split(",")) if text else None
    windows = None
    if args.windows:
        windows = [tuple(float(x) if x else None for x in w.split(":")) for w in args.windows.split(",")]
    masks = None
    if args.method == "auto" and not args.tpl_box:        # is anything drawn on the frames at all? a dozen frames say
        masks = vf.static_masks(clip, n_sample=12, progress=to_stderr())
    from . import phone as ph                         # a phone's or a consumer program's file: its pointer is tested (decision 10)
    consumer = ph.consumer_file(video, clip.info)
    found = measure(clip, args.step, args.method, tuple(float(v) for v in args.bore.split(",")) if args.bore else None,
                    ints(args.box), ints(args.tpl_box), args.min_ncc, windows, vf.out_prefix(args.out, tag, vf.named(args.n0, args.n1, clip)),
                    say=lambda line: None, progress=to_stderr(), procs=args.procs, search=ints(args.search),
                    centre=tuple(float(v) for v in args.pointer_centre.split(",")) if args.pointer_centre else None, masks=masks,
                    phone=consumer)
    f = found.fields
    print(f"boresight: ({f['boresight']['x']:.1f}, {f['boresight']['y']:.1f})  [{f['boresight']['how']}]")
    if f["method"] == "none" or ((f.get("display") or {}).get("pointer") or {}).get("passed") is False:
        print(found.no_power[0][1])                   # "no overlay: ...", or "no display's pointer: ..."
        return found, clip
    if found.result.get("pointer centre"):
        print(f"pointer centre: {found.result['pointer centre']}")
    if f["method_chosen_automatically"]:
        print(f"method: {f['method']} (auto)")
    if f["trial"] and not f["trial"]["solved"]:
        print(f"no frames solved: {f['method']} found no pointer on {f['trial']['frames']} frames spread over "
              "the clip, so the rest were not read.\n" + NOT_COLOURED)
        if f.get("glyphs_to_try"):
            print("glyphs the template follows at a fixed radius from the boresight -- any may be the pointer, and which "
                  f"is north is yours to say (`mcdonald look VIDEO --frame {clip.n0} --size 5` rings them):")
            for g in f["glyphs_to_try"]:
                print(f"  at ({g['x']:.0f}, {g['y']:.0f}), r {g['r_px']:.0f} px, {g['theta_deg']:.0f} deg from screen-up:  "
                      f"--method template --tpl-box {','.join(map(str, g['tpl_box']))}")
        return found, clip
    if not f["frames_solved"]:
        print("no frames solved: the pointer was not found. Try --method, --box or --tpl-box.")
        return found, clip
    print(f"wrote {found.files[0]}: {f['frames_solved']}/{f['frames_tried']} frames solved")
    print("\n".join(said(f) + _brackets_said(f)))
    print("\nassumes: the pointer reads the line of sight's azimuth (a dial, theta = -az) -- as PR051's MTS-B pointer "
          "does against its data bar's BRG -- not north against the platform's heading, nor ground north projected into "
          "the image; and the image is level. Check the sign against the background flow.")
    return found, clip


if __name__ == "__main__":
    raise SystemExit(main())
