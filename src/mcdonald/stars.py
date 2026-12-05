"""`mcdonald stars` -- the stars as the fixed background: does a point of light move against the other points in the sky?

  mcdonald stars VIDEO [--track CSV | --at X,Y@FRAME] [--n0 N --n1 N] [--fov DEG | --graticule PX] [--no-plate]
                       [--time UTC --place LAT,LON[,HEIGHT_M]] [--json] [--out DIR]

A phone held at a night sky shakes, drifts, turns and zooms, so every point of light moves in the picture, and `layers`
has no texture to match on a black sky. Everything far and fixed -- a star, a planet, a street lamp a long way off --
moves in the picture by one common shift, turn and zoom: a hand-held camera mostly turns, and its few centimetres of
travel give no parallax that matters at a distance. Something that moves in the world moves against that common motion
(method sections 104 and 105).

What it does, on every frame of the stretch:

1. **Points.** The picture less a 25-pixel running mean, smoothed over 3 x 3; the frame's own noise in that (the median
   absolute deviation, never under an 8-bit picture's rounding, QUANT), and a point wherever a connected patch rises
   K_POINT times above it (one point a patch, so a defocused disc is one point, not a dozen); its centre to a fraction
   of a pixel (a centroid under a Gaussian window moved to each new centre), its light.
2. **The common motion, frame to frame.** The points of a frame are paired with those of the frame before (or up to
   BACK frames before, past a frame that pairs with nothing) by a vote over every pair of points' offsets, weighted by
   their light, then by mutual nearest neighbours under a shift, turn and zoom fitted to the pairs. A step is taken only
   where more pairs agree than points scattered at random would give once in 1/CHANCE_STEP steps (a Poisson null over
   the shifts searched).
3. **The star map.** Each piece of a point's track has a place on the sky (in the first frame's pixels); each frame's
   shift, turn and zoom is fitted straight onto that map, robustly (a point that misses by more than STAR_TOL is left
   out of that frame's fit), and the map and the fits are made again from each other until they agree, so the
   registration does not drift as a chain of frame-to-frame steps does. A radial term for the lens (k1, the barrel or
   pincushion a phone's correction leaves) is fitted over all the frames and kept only where it lowers the misfit
   beyond chance (DIST_CHI2), lies inside the range tried, and does not raise the stars' own drift: the test against
   the controls.
4. **Tracks across gaps.** Pieces seen on MAP_FRAMES frames or more are joined where one, carried on across the sky at
   its end's rate, meets the next within the errors of the two ends and of the frames' fits (growing with the gap, up
   to GAP_S): a star that fades for a second is taken up again, and so is a steady mover.
5. **Each track against the others.** In every frame the common motion is fitted again without the track's own point
   (and anything within EXCLUDE of it), and the point carried onto the sky by that fit: its path against the stars. A
   straight line in time gives its rate; the rate's error is the line's, widened for the residuals' correlation from
   frame to frame (their lag-one autocorrelation).

The verdict, for the object (`--track` or `--at`), from a null: the controls are every other track followed CONTROL_S
or longer and seen on at least COVER of its frames (`followed`), each measured over the frames it shares with the
object; tracks that stay within the object's own reach are pieces of it, not controls. MOVES against the stars where at
most one in 20 of them is as fast (ALPHA, a rank test, so it needs 19 controls) and its rate is Z of its own errors
from none; HOLDS STILL where its rate is within the stars' own wander (WANDER times the controls' median, or its own
error) and that wander is smaller than the motion asked about (`--asked`, or the object's own speed in the picture: the
motion to be explained); CANNOT TELL otherwise, saying which part failed. NO POWER where fewer than MIN_CONTROLS other
tracks are followed at the same time (`at_once`), in the stretch or while the object is: too few real stars.

Without an object it measures the field and every track, and lists the tracks that move against the others by the same
test (each is an object in turn): candidates to name with `--at`.

The plate solve (method sections 114 and 115; `platesolve`): unless `--no-plate`, a frame with many points is solved
blind against the bright-star catalogue the package ships -- no time or place needed -- and the stars it names are
followed through every frame by their tracks. Where it solves: k (pixels a degree) and the field of view where neither
`--fov` nor `--graticule` was given, the field's centre and roll in right ascension and declination, every star named,
and the object's path on the sky with its rate in degrees a second and its heading. With `--time` (the first frame's,
UTC) and `--place` too: the field's bearing and height, the horizon across the picture, the Moon and the planets placed
in it, and the object's path in bearing and height. A picture that does not solve says why, and k stays unknown: never
a k from no stars.
"""
import copy
import math

import numpy as np
from scipy import ndimage

from .report import Found

BOX = 25                # px: the running mean a point is measured above
K_POINT = 5.0           # a point rises this many times above the frame's own noise (method section 104: the null)
MAX_POINTS = 80         # the brightest this many points of a frame
PAIR_TOL = 3.0          # px: the most a pair may miss, frame to frame, after the common motion
SHIFT_SHARE = 0.15      # the largest shift between two frames looked for, as a share of the frame's width
MIN_FIT = 3             # points to fit a frame's shift, turn and zoom
CHANCE_STEP = 1e-3      # a step is taken where random points give as many pairs at most this often (1 in 1,000)
BACK = 6                # frames back a frame that pairs with nothing is tried against
STEPS_TRIED = 2         # each frame is paired with this many frames before it, and the step holding most light is taken
STAR_TOL = 2.5          # px: a point that misses the star map by more than this (or 4 times the frame's typical miss)
MAP_FRAMES = 5          # frames a piece is seen on to enter the star map
ROUNDS = 3              # the map and the frames' fits, made again from each other, choosing the points kept
CONVERGE = 200          # and then with those points, until they agree (at most this many rounds)
DIST_CHI2 = 10.83       # the lens's radial term is kept where it lowers the misfit by this (1 in 1,000 for one term)
K1_REACH = 0.15         # and lies inside +-this (15 % at the corners): one at the end of the range is not the lens
GAP_S = 2.0             # s: the longest gap a track is carried across
LINK_TOL = 2.5          # px: how far a piece may start from where the piece before it was carried
V_TOL = 1.5             # px/s: how much a track's rate across the sky may change across a gap
END_S = 1.0             # s: a piece is carried across a gap by a line through its last (or first) second
EXCLUDE = 5.0           # px: points this near the measured one are left out of its fit too
CONTROL_S = 2.0         # s: a control is followed this long or more
COVER = 0.5             # and seen on at least this share of the frames of its span
MIN_CONTROLS = 4        # fewer: no power
ALPHA = 0.05            # the stated rate: at most 1 in 20 of the controls as fast
Z = 4.0                 # and this many of its own errors from none (a 2-D rate's chance from noise: e^-8, 1 in 3,000)
WANDER = 2.08           # HOLDS STILL: within this times the controls' median rate (a 2-D normal scatter's 95th / 50th)
MIN_FRAMES = 8          # frames a rate is measured on
AT_REACH = 15.0         # px: `--at` takes the point nearest the place given, this near or not at all
NIGHT = 50.0            # grey levels: a picture whose typical brightness is over this is said not to be a night sky
F_REACH = (0.4, 20.0)   # picture widths: the focal lengths a turn on the sphere is fitted over (about 3 to 100 degrees across)
F_FAR = 200.0           # picture widths: a focal length so long that the turn is a shift, turn and zoom (the fit nested in it)
F_TURN = 3.0            # degrees: the least turn of the camera a focal length is fitted over (method section 144)
F_ERR_MAX = 0.02        # and the largest error on f it is kept with: a judgement call, to be calibrated (drawn pans of
                        # 5-30 degrees: 0.02-0.64 %; one broken by x264 at CRF 28, its stars drifting 1.5 px/s: 2.7 %)

VERDICTS = ("MOVES", "HOLDS STILL", "CANNOT TELL", "NO POWER")


# ---- 1. points ---------------------------------------------------------------------------------------------------
QUANT = 1.0 / math.sqrt(12.0)     # grey levels: the rounding of an 8-bit picture, the least noise it can carry


def noise_floor(a):
    """The frame's own noise in `a`: 1.4826 times the median absolute deviation, on every fourth row and column (half
    a million pixels of a 1080p frame), and never under QUANT. A codec that rounds a dark sky flat leaves a deviation
    of nothing, and then every ripple it leaves round a star rose 5 times over it (x264 at CRF 28 on a sky of noise 2:
    a floor of 0.03 and 60 such ripples a frame against 30 stars; method section 104)."""
    s = np.asarray(a[::4, ::4], np.float64).ravel()
    med = np.median(s)
    return max(1.4826 * float(np.median(np.abs(s - med))), QUANT)


def points(grey, k=K_POINT, maxn=MAX_POINTS, mask=None):
    """The points of light on a frame: an N x 4 array of (x, y, light, size in pixels), brightest first.

    The frame less its BOX running mean, smoothed 3 x 3; a point is a connected patch more than `k` times the frame's
    noise in that (`noise_floor`), one point a patch, its centre and light by `centre` under a window as wide as the
    patch. `mask` (H x W, True where not to look) leaves part of the picture out; the six pixels at each edge are left
    out always."""
    g = np.asarray(grey, np.float32)
    H, W = g.shape
    R = g - ndimage.uniform_filter(g, BOX, mode="nearest")
    S = ndimage.uniform_filter(R, 3, mode="nearest")
    sig = noise_floor(S)
    on = S > k * sig
    on[:6], on[-6:], on[:, :6], on[:, -6:] = False, False, False, False
    if mask is not None:
        on &= ~mask
    lab, nl = ndimage.label(on)
    if not nl:
        return np.zeros((0, 4))
    idx = np.arange(1, nl + 1)
    peak = np.asarray(ndimage.maximum(S, lab, idx), float)
    where = ndimage.maximum_position(S, lab, idx)
    size = np.asarray(ndimage.sum(on, lab, idx), float)
    order = np.argsort(-peak)[:maxn]
    out = []
    for o in order:
        yy, xx = where[o]
        cx, cy, light = centre(R, float(xx), float(yy), max(1.0, 0.5 * math.sqrt(size[o])))
        out.append((cx, cy, light, size[o]))
    return np.array(out, float).reshape(-1, 4)


def centre(R, x, y, s):
    """A point's centre to a fraction of a pixel: the centroid of the residual R (not clipped) under a Gaussian window
    of width `s` px, the window moved to each new centre, five times (as SExtractor's windowed positions). Clipping
    the residual at zero, or centring the window on a whole pixel, pulls a faint point toward that pixel by up to a
    tenth of a pixel, and a point that moves across pixels then wanders by as much (method section 104). Returns (x,
    y, light), the light the residual's sum over 3 s; the peak's pixel where the window holds no light."""
    H, W = R.shape
    h = int(math.ceil(3.0 * s))
    x0, x1, y0, y1 = max(0, int(x) - h - 1), min(W, int(x) + h + 2), max(0, int(y) - h - 1), min(H, int(y) + h + 2)
    patch = R[y0:y1, x0:x1].astype(np.float64)
    gy, gx = np.mgrid[y0:y1, x0:x1]
    cx, cy = x, y
    for _ in range(5):
        w = np.exp(-0.5 * ((gx - cx) ** 2 + (gy - cy) ** 2) / (s * s)) * patch
        t = float(w.sum())
        if t <= 0:
            cx, cy = x, y
            break
        nx, ny = float((gx * w).sum() / t), float((gy * w).sum() / t)
        if abs(nx - x) > h or abs(ny - y) > h:
            cx, cy = x, y
            break
        cx, cy = nx, ny
    light = float(patch[(gx - cx) ** 2 + (gy - cy) ** 2 <= 9.0 * s * s].sum())
    return cx, cy, light


# ---- 2. the common motion, frame to frame ---------------------------------------------------------------------
def similarity(a, b, clamp=None, w=None):
    """(q, c), complex: b ~ q a + c by least squares (q a turn and a zoom, c a shift), for complex arrays a, b, each
    pair weighed by `w` where given. With `clamp`, a zoom or turn larger than that share (frame to frame) is not
    believed: q is 1."""
    a, b = np.asarray(a, complex), np.asarray(b, complex)
    w = np.ones(len(a)) if w is None else np.asarray(w, float)
    sw = float(w.sum()) or 1.0
    ma, mb = (w * a).sum() / sw, (w * b).sum() / sw
    den = float((w * np.abs(a - ma) ** 2).sum())
    q = (w * np.conj(a - ma) * (b - mb)).sum() / den if den > 1e-9 else 1 + 0j
    if clamp is not None and (abs(abs(q) - 1) > clamp or abs(np.angle(q)) > clamp):
        q = 1 + 0j
    return complex(q), complex(mb - q * ma)


def chance_pairs(n_p, n_q, W, H, reach, tol=PAIR_TOL, rate=CHANCE_STEP):
    """How many pairs a step needs: more than points scattered at random over a W x H frame give once in 1/rate steps.
    Under a shift, each of n_p points finds one of n_q within `tol` with the chance n_q pi tol^2 / (W H) (a Poisson
    count of mean lam over the n_p); the vote searches about (2 reach)^2 / (pi tol^2) shifts, and the best of them is
    taken. The least n with (shifts) P(count >= n) under `rate`, and never fewer than MIN_FIT."""
    from scipy.stats import poisson
    lam = n_p * n_q * math.pi * tol ** 2 / float(W * H)
    cells = (2.0 * reach) ** 2 / (math.pi * tol ** 2)
    n = MIN_FIT
    while n < 1000 and cells * poisson.sf(n - 1, lam) > rate:
        n += 1
    return n


def _weights(P):
    """Each point's say in the vote: the square root of its light, held under 10 times the frame's median."""
    L = np.clip(P[:, 2], 0, None)
    cap = 10.0 * float(np.median(L)) if len(L) else 0.0
    return np.sqrt(np.minimum(L, cap) if cap > 0 else L) + 1e-6       # a point of no light still votes, a little


def support(P, Q, pairs):
    """How much light a step's pairs hold: the sum of each pair's weight in the vote (`_weights`)."""
    if not pairs:
        return 0.0
    wp, wq = _weights(P), _weights(Q)
    return float(sum(wp[a] * wq[b] for a, b in pairs))


def pair(P, Q, reach, tol=PAIR_TOL):
    """The points of frame P paired with those of frame Q under one common motion: (pairs [(i, j)], q, c, rms) with
    Q[j] ~ q P[i] + c. A vote over every pair's offset (2-px bins, within `reach` either way), each pair voting with
    the square root of the product of their lights (`_weights`), gives the shift; then three rounds of mutual nearest
    neighbours and a shift, turn and zoom fitted to them. The weights are what holds the shift through a codec: x264
    at CRF 28 leaves ripples on its fixed grid of blocks that stay put on the screen, a few hundredths of a star's
    light each, and counted alike they outvoted the stars on 5 of 125 drawn frames (method section 104)."""
    if len(P) < 2 or len(Q) < 2:
        return [], 1 + 0j, 0j, None
    zp = P[:, 0] + 1j * P[:, 1]
    zq = Q[:, 0] + 1j * Q[:, 1]
    d = (zq[None, :] - zp[:, None]).ravel()
    wt = (_weights(P)[:, None] * _weights(Q)[None, :]).ravel()
    keep = (np.abs(d.real) < reach) & (np.abs(d.imag) < reach)
    d, wt = d[keep], wt[keep]
    if not len(d):
        return [], 1 + 0j, 0j, None
    bins = np.arange(-reach, reach + 2.0, 2.0)
    hh, xe, ye = np.histogram2d(d.real, d.imag, bins=[bins, bins], weights=wt)
    hh = ndimage.uniform_filter(hh, 2, mode="constant")
    i, j = np.unravel_index(np.argmax(hh), hh.shape)
    s0 = complex(xe[i] + 1.0, ye[j] + 1.0)
    for _ in range(6):                          # the vote's peak to its weighted centre, within 2 px (a mean shift)
        m = np.abs(d - s0) < 2.0
        if not m.any():
            return [], 1 + 0j, 0j, None
        s1 = complex((wt[m] * d[m]).sum() / wt[m].sum())
        if abs(s1 - s0) < 0.01:
            s0 = s1
            break
        s0 = s1
    q, c = 1 + 0j, s0
    wp, wq = _weights(P), _weights(Q)
    pairs = []
    for _ in range(3):
        D = np.abs((q * zp + c)[:, None] - zq[None, :])
        best_q, best_p = np.argmin(D, 1), np.argmin(D, 0)
        pairs = [(int(a), int(b)) for a, b in enumerate(best_q) if D[a, b] < tol and best_p[b] == a]   # each the other's nearest
        if len(pairs) >= MIN_FIT:
            ia, ib = [p[0] for p in pairs], [p[1] for p in pairs]
            q, c = similarity(zp[ia], zq[ib], clamp=0.15, w=wp[ia] * wq[ib])
        elif pairs:
            q, c = 1 + 0j, complex((zq[[p[1] for p in pairs]] - zp[[p[0] for p in pairs]]).mean())
    if not pairs:
        return [], q, c, None
    ia, ib = [p[0] for p in pairs], [p[1] for p in pairs]
    rms = float(np.sqrt(np.mean(np.abs(q * zp[ia] + c - zq[ib]) ** 2)))
    return pairs, q, c, rms


# ---- the lens's radial term -------------------------------------------------------------------------------------
def undistort(z, k1, W, H):
    """Picture positions (complex) with a radial term taken out: o + (z - o)(1 + k1 r^2), r the distance from the
    picture's centre o over its half-diagonal. k1 > 0 takes out a barrel, < 0 a pincushion."""
    z = np.asarray(z, complex)
    if not k1:
        return z
    o = complex(W / 2.0, H / 2.0)
    rho2 = (W * W + H * H) / 4.0
    return o + (z - o) * (1.0 + k1 * np.abs(z - o) ** 2 / rho2)


# ---- 3-5. the field: the star map, the frames' fits, the tracks ------------------------------------------------
class Track:
    """One point followed across the stretch: its pieces, and per frame (index into the stretch) its picture position
    and, once measured, its place on the sky with the fit that put it there."""

    def __init__(self, tid, pieces):
        self.id = tid
        self.pieces = list(pieces)
        self.at = {}            # frame index -> detection index
        self.z = {}             # frame index -> picture position (complex)
        self.w = {}             # frame index -> place on the sky, fitted without it (complex)
        self.light = {}         # frame index -> light

    def span(self, ts):
        ks = sorted(self.w or self.z)
        return float(ts[ks[-1]] - ts[ks[0]]) if len(ks) > 1 else 0.0


class Field:
    """Everything `stars` measures of a stretch: built by `field`."""

    def __init__(self, ns, ts, dets, W, H):
        self.ns, self.ts, self.dets, self.W, self.H = list(ns), np.asarray(ts, float), dets, W, H
        N = len(self.ns)
        self.seg = np.full(N, -1, int)
        self.q = np.ones(N, complex)
        self.c = np.zeros(N, complex)
        self.piece_of = [np.full(len(d), -1, int) for d in dets]
        self.pieces = []             # piece id -> {frame index: detection index}
        self.k1 = 0.0
        self.k1_test = {}
        self.fit_n = np.zeros(N, int)
        self.fit_rms = np.full(N, np.nan)
        self.members = [None] * N    # frame index -> (detection indices, map places) of that frame's fit
        self.map = {}                # piece id -> place on the sky
        self.tracks = []
        self.steps = 0
        self.steps_tried = 0
        self.rot = None              # the camera's turn on the sphere, where fitted (`_turn`; AM26): f, m, A, S, E
        self.rot_test = {}

    def z(self, i, j):
        return complex(self.dets[i][j, 0], self.dets[i][j, 1])

    def u(self, z, k1=None):
        return undistort(z, self.k1 if k1 is None else k1, self.W, self.H)

    def sky(self, i, z, k1=None):
        """Picture positions of frame i onto the sky by the frame's full fit: the frame's shift, turn and zoom, or,
        where the camera's turn on the sphere was fitted (`rot`; AM26, method section 144), its turn and zoom about
        the lens's centre, onto the plane of the sky about the part's mean axis (`_plane`)."""
        if self.rot is not None:
            return _on_plane(self, i, np.asarray(z, complex), k1)
        return self.q[i] * self.u(z, k1) + self.c[i]


def _chain(F, say=lambda *a: None):
    """Step 2: each frame paired with the one before and the one before that (or up to BACK before, where those pair
    with nothing), its motion chained onto the segment's first frame, and the pieces of track linked through the pairs.
    Of the steps that pass the chance of random points, the one whose pairs hold the most light (`support`) is taken:
    through x264 at CRF 28, two drawn steps paired the codec's faint ripples, which stay put on the screen, at almost no
    shift (35 pairs, against 25 pairs of stars a frame further back), and every star's track broke there (method
    section 104). A frame that pairs with none of them starts a segment of its own."""
    reach = max(64.0, SHIFT_SHARE * F.W)
    nseg = 0
    for i in range(len(F.ns)):
        got = None
        for m in range(i - 1, max(-1, i - 1 - BACK), -1):
            if F.seg[m] < 0:
                continue
            F.steps_tried += 1
            pairs, q, c, _ = pair(F.dets[i], F.dets[m], reach * min(i - m, 3))
            if len(pairs) >= chance_pairs(len(F.dets[i]), len(F.dets[m]), F.W, F.H, reach * min(i - m, 3)):
                held = support(F.dets[i], F.dets[m], pairs)
                if got is None or held > got[4]:
                    got = (m, pairs, q, c, held)
                if i - m >= STEPS_TRIED:
                    break                             # the strongest of the frames tried
        if got is None:
            F.seg[i] = nseg
            nseg += 1
            F.q[i], F.c[i] = 1 + 0j, 0j
            for a in range(len(F.dets[i])):
                F.piece_of[i][a] = len(F.pieces)
                F.pieces.append({i: a})
            continue
        m, pairs, q, c, _ = got
        F.steps += 1
        F.seg[i] = F.seg[m]
        F.q[i], F.c[i] = F.q[m] * q, F.q[m] * c + F.c[m]          # frame i -> frame m -> the segment's first frame
        for a, b in pairs:
            p = F.piece_of[m][b]
            if i not in F.pieces[p]:
                F.piece_of[i][a] = p
                F.pieces[p][i] = a
        for a in range(len(F.dets[i])):
            if F.piece_of[i][a] < 0:
                F.piece_of[i][a] = len(F.pieces)
                F.pieces.append({i: a})


def _robust(a, b):
    """A frame's fit onto the map: (q, c, kept) with the points that miss by more than STAR_TOL (or four times the
    frame's typical miss) left out, three rounds; None where fewer than MIN_FIT are left."""
    keep = np.ones(len(a), bool)
    q = c = None
    for _ in range(3):
        if keep.sum() < MIN_FIT:
            return None
        q, c = similarity(a[keep], b[keep])
        r = np.abs(q * a + c - b)
        tol = max(STAR_TOL, 4.0 * 1.4826 * float(np.median(r[keep])))
        new = r < tol
        if (new == keep).all():
            break
        keep = new
    if keep.sum() < MIN_FIT:
        return None
    q, c = similarity(a[keep], b[keep])
    return q, c, keep


def _map_round(F, frames, k1):
    """One round of step 3 over a segment's frames: the map from the frames' fits, then each frame's fit onto the map.
    Returns the misfit (the sum of the kept points' squared misses) and the number of points kept."""
    places = {}
    inside = set(frames)
    for p, at in enumerate(F.pieces):
        ks = [i for i in at if i in inside]
        if len(ks) >= MAP_FRAMES:
            w = np.array([F.q[i] * F.u(F.z(i, at[i]), k1) + F.c[i] for i in ks])
            places[p] = complex(np.median(w.real), np.median(w.imag))
    cost, kept = 0.0, 0
    for i in frames:
        js = [j for j in range(len(F.dets[i])) if F.piece_of[i][j] in places]
        if len(js) < MIN_FIT:
            F.members[i] = None
            continue
        a = F.u(F.dets[i][js, 0] + 1j * F.dets[i][js, 1], k1)
        b = np.array([places[F.piece_of[i][j]] for j in js])
        got = _robust(a, b)
        if got is None:
            F.members[i] = None
            continue
        q, c, keep = got
        F.q[i], F.c[i] = q, c
        js = [j for j, k in zip(js, keep) if k]
        F.members[i] = (np.array(js, int), b[keep])
        r = np.abs(q * a[keep] + c - b[keep])
        F.fit_n[i], F.fit_rms[i] = int(keep.sum()), float(np.sqrt(np.mean(r ** 2)))
        cost += float((r ** 2).sum())
        kept += int(keep.sum())
    F.map.update(places)
    return cost, kept, len(places)


def _gauge(F, frames):
    """The segment's sky held to its first fitted frame's pixels: that frame's fit made the identity."""
    ref = next((i for i in frames if F.members[i] is not None), frames[0])
    q0, c0 = F.q[ref], F.c[ref]
    inside = set(frames)
    for i in frames:
        F.q[i], F.c[i] = F.q[i] / q0, (F.c[i] - c0) / q0
        if F.members[i] is not None:                       # the map's places a frame was fitted to, in the same sky
            F.members[i] = (F.members[i][0], (F.members[i][1] - c0) / q0)
    for p in list(F.map):
        if next(iter(F.pieces[p])) in inside:
            F.map[p] = (F.map[p] - c0) / q0


def _flat(F, frames):
    """The kept points of a segment's frames' fits, flat: (frame index, piece, picture position) arrays."""
    f, p, z = [], [], []
    for i in frames:
        if F.members[i] is None:
            continue
        js = F.members[i][0]
        f.extend([i] * len(js))
        p.extend(int(F.piece_of[i][j]) for j in js)
        z.extend(F.dets[i][js, 0] + 1j * F.dets[i][js, 1])
    return np.array(f, int), np.array(p, int), np.array(z, complex)


def _bc(idx, v, n):
    """Complex bincount."""
    return np.bincount(idx, v.real, n) + 1j * np.bincount(idx, v.imag, n)


def _profiled(F, flat, ref, k1, rounds=4, tol=None):
    """The segment's misfit under the lens's term k1, with the map and every frame's fit made again from each other
    (`rounds` times, or until no frame's shift moves by `tol` px; the kept points held, the sky held to the frame
    `ref`): (misfit, frames, their q, their c, pieces, their places)."""
    f, p, z = flat
    a = undistort(z, k1, F.W, F.H)
    fu, fi = np.unique(f, return_inverse=True)
    pu, pi = np.unique(p, return_inverse=True)
    nf, npc = len(fu), len(pu)
    q, c = F.q[fu].copy(), F.c[fu].copy()
    r0 = int(np.searchsorted(fu, ref))
    cnt_p = np.bincount(pi, minlength=npc).astype(float)
    cnt_f = np.bincount(fi, minlength=nf).astype(float)
    last = c
    for _ in range(rounds):
        w = q[fi] * a + c[fi]
        s = _bc(pi, w, npc) / cnt_p
        b = s[pi]
        ma, mb = _bc(fi, a, nf) / cnt_f, _bc(fi, b, nf) / cnt_f
        da, db = a - ma[fi], b - mb[fi]
        den = np.bincount(fi, np.abs(da) ** 2, nf)
        q = np.where(den > 1e-9, _bc(fi, np.conj(da) * db, nf) / np.where(den > 1e-9, den, 1.0), 1 + 0j)
        c = mb - q * ma
        q0, c0 = q[r0], c[r0]
        q, c = q / q0, (c - c0) / q0
        if tol is not None and _ and float(np.abs(c - last).max()) < tol:
            break
        last = c
    w = q[fi] * a + c[fi]
    s = _bc(pi, w, npc) / cnt_p
    return float((np.abs(w - s[pi]) ** 2).sum()), fu, q, c, pu, s


def _fit_k1(F, groups):
    """The lens's radial term, over every frame: the k1 in +-K1_REACH that most lowers the misfit onto the map, the
    map made again for each k1 tried (`_profiled`; golden section), and the drop in misfit it gives, in units of the
    misfit's own scatter (a chi-squared for one term). Taken (F.k1) where that drop is over DIST_CHI2; `field` then
    tests it against the stars' own drift."""
    flats = [(_flat(F, g), next((i for i in g if F.members[i] is not None), g[0])) for g in groups]
    flats = [(fl, ref) for fl, ref in flats if len(fl[0])]
    pts = sum(len(fl[0]) for fl, _ in flats)
    nfr = sum(len(np.unique(fl[0])) for fl, _ in flats)
    npc = sum(len(np.unique(fl[1])) for fl, _ in flats)
    dof = 2 * pts - 4 * nfr - 2 * npc - 1
    if dof < 20:
        F.k1_test = dict(k1=0.0, chi2_drop=0.0, kept=False, why="too few points to fit the lens")
        return
    f = lambda k: sum(_profiled(F, fl, ref, k)[0] for fl, ref in flats)
    lo, hi = -K1_REACH, K1_REACH
    g = (math.sqrt(5) - 1) / 2
    x1, x2 = hi - g * (hi - lo), lo + g * (hi - lo)
    f1, f2 = f(x1), f(x2)
    for _ in range(32):
        if f1 < f2:
            hi, x2, f2 = x2, x1, f1
            x1 = hi - g * (hi - lo)
            f1 = f(x1)
        else:
            lo, x1, f1 = x1, x2, f2
            x2 = lo + g * (hi - lo)
            f2 = f(x2)
    k = (lo + hi) / 2
    c0, ck = f(0.0), f(k)
    s2 = ck / dof
    drop = (c0 - ck) / s2 if s2 > 0 else 0.0
    edge = abs(k) > K1_REACH - 0.005
    keep = drop > DIST_CHI2 and not edge
    F.k1_test = dict(k1=float(k), chi2_drop=float(drop), kept=bool(keep),
                     why=None if keep else ("it runs to the end of the range tried, so something other than the lens bends "
                                            "the field" if edge else "the misfit falls by less than chance would give"))
    if keep:
        F.k1 = float(k)


def _register(F, lens=True):
    """Step 3: the map and the frames' fits made from each other, segment by segment, with the lens's term fitted
    after the first round (`lens`) and the rounds after it made under that term."""
    groups = [[i for i in range(len(F.ns)) if F.seg[i] == s] for s in sorted(set(F.seg[F.seg >= 0]))]
    groups = [g for g in groups if len(g) >= MAP_FRAMES]
    F.members = [None] * len(F.ns)
    for r in range(ROUNDS):
        for g in groups:
            _map_round(F, g, F.k1)
            _gauge(F, g)
        if r == 0 and lens:
            _fit_k1(F, groups)
    for g in groups:
        _converge(F, g)
    return groups


def _converge(F, frames):
    """The map and the frames' fits made from each other until no frame's shift moves by a thousandth of a pixel
    (CONVERGE rounds at most), the kept points held: a few rounds leave the map bent by the chain it started from, and
    the stars then drift against each other by several times their errors (method section 104)."""
    flat = _flat(F, frames)
    if not len(flat[0]):
        return
    ref = next(i for i in frames if F.members[i] is not None)
    _, fu, q, c, pu, places = _profiled(F, flat, ref, F.k1, rounds=CONVERGE, tol=1e-3)
    F.q[fu], F.c[fu] = q, c
    F.map.update({int(p): complex(w) for p, w in zip(pu, places)})
    for i in fu:
        js, _ = F.members[i]
        b = np.array([F.map[int(F.piece_of[i][j])] for j in js])
        F.members[i] = (js, b)
        r = np.abs(F.q[i] * F.u(F.dets[i][js, 0] + 1j * F.dets[i][js, 1]) + F.c[i] - b)
        F.fit_rms[i] = float(np.sqrt(np.mean(r ** 2)))


# ---- AM26: the camera's turn on the sphere, with the focal length fitted (method section 144) -------------------
# A camera that pans turns about its lens: a star's place in the picture follows the turn through the lens's
# perspective, which a shift, turn and zoom of the picture follows only over a few degrees. Over clip E's 21-degree
# pan the rest bent the field like a lens, and the lens's term took it (k1 -0.129). Here each frame has a turn A (a
# rotation, sky to camera) and a zoom m, the map is the stars' directions S, and one focal length f (pixels a radian at
# the picture's centre, in the first fitted frame) is fitted over the whole field: the turn's own curvature measures
# it. The plane of the sky the tracks are measured on is the part's: an equidistant map about its mean axis, f pixels
# a radian, the first fitted frame's x along its x.
def _rays(a, o, fm):
    """Unit rays (n x 3: x right, y down, z along the axis) of undistorted picture positions `a` about the centre o, at
    focal lengths fm (pixels a radian; one each, or one for all)."""
    v = np.stack([(a.real - o.real) / fm, (a.imag - o.imag) / fm, np.ones(len(a))], 1)
    return v / np.linalg.norm(v, axis=1)[:, None]


def _turns(fi, d, s, nf, w=None):
    """Each frame's turn A (sky to camera) that best takes the stars' directions s onto its rays d (least squares;
    the SVD of their sum of products, a proper rotation): nf x 3 x 3."""
    P = d[:, :, None] * s[:, None, :] * (1.0 if w is None else w[:, None, None])
    M = np.zeros((nf, 3, 3))
    np.add.at(M, fi, P)
    U, _, Vt = np.linalg.svd(M)
    D = np.ones((nf, 3))
    D[:, 2] = np.sign(np.linalg.det(U @ Vt))
    return (U * D[:, None, :]) @ Vt


def _seen(A, S, o, fm):
    """Where the stars' directions S fall in pictures under turns A (one each) at focal lengths fm: complex px."""
    c = np.einsum("nij,nj->ni", A, S)
    return o + fm * (c[:, 0] + 1j * c[:, 1]) / c[:, 2]


def _rot_fit(F, flat, ref, f, k1, start=None, rounds=CONVERGE, tol=1e-3):
    """A part's kept points under the camera's turn on the sphere at focal length f and the lens's term k1: the map's
    directions and every frame's turn and zoom made from each other (`rounds` times, or until no point's predicted
    place moves by `tol` px), the first fitted frame `ref` the sky's gauge (its turn the identity, its zoom one).
    `start`: (frames, A, m, pieces, S) to start from; else the field's shift, turn and zoom (the plane of the sky made
    the first frame's picture). Returns (misfit in px^2, frames, A, m, pieces, S)."""
    fr, p, z = flat
    a = undistort(z, k1, F.W, F.H)
    o = complex(F.W / 2.0, F.H / 2.0)
    fu, fi = np.unique(fr, return_inverse=True)
    pu, pi = np.unique(p, return_inverse=True)
    nf, npc = len(fu), len(pu)
    r0 = int(np.searchsorted(fu, ref))
    if start is not None and np.array_equal(start[0], fu) and np.array_equal(start[3], pu):
        A, m, S = start[1].copy(), start[2].copy(), start[4].copy()
    else:
        q, c = F.q[fu], F.c[fu]
        w = q[fi] * a + c[fi]
        S = _rays(_bc(pi, w, npc) / np.bincount(pi, minlength=npc), o, f)
        m = 1.0 / np.abs(q)
        A = _turns(fi, _rays(a, o, f * m[fi]), S[pi], nf)
    last = None
    for _ in range(rounds):
        A = _turns(fi, _rays(a, o, f * m[fi]), S[pi], nf)
        cam = np.einsum("nij,nj->ni", A[fi], S[pi])
        t = (cam[:, 0] + 1j * cam[:, 1]) / cam[:, 2]
        obs = (a - o) / f
        m = np.bincount(fi, (np.conj(t) * obs).real, nf) / np.bincount(fi, np.abs(t) ** 2, nf)
        m = m / m[r0]
        G = A[r0]                                          # the gauge: the first frame's turn the identity
        A, S = A @ G.T, S @ G.T
        d = _rays(a, o, f * m[fi])
        S = np.zeros((npc, 3))
        np.add.at(S, pi, np.einsum("nji,nj->ni", A[fi], d))
        S /= np.linalg.norm(S, axis=1)[:, None]
        zp = _seen(A[fi], S[pi], o, f * m[fi])
        if last is not None and float(np.abs(zp - last).max()) < tol:
            break
        last = zp
    zp = _seen(A[fi], S[pi], o, f * m[fi])
    return _misfit(zp - a, z, k1, F.W, F.H), fu, A, m, pu, S


def _misfit(e, z, k1, W, H):
    """The sum of squared misses `e` (in the undistorted picture) in the picture's own pixels, at picture positions z:
    the lens's term stretches a miss along the radius by 1 + 3 k1 r^2 and across it by 1 + k1 r^2, so a miss measured
    after it is taken out would make a pincushion's term (k1 < 0, which shrinks the picture's edges) lower the misfit
    by itself -- 1.5 to 3.3 % on f and k1 -0.003 to -0.006 kept on 5-degree pans drawn with no lens (method section 144)."""
    if not k1:
        return float((np.abs(e) ** 2).sum())
    o = complex(W / 2.0, H / 2.0)
    d = z - o
    r2 = np.abs(d) ** 2 / ((W * W + H * H) / 4.0)
    u = np.where(np.abs(d) > 1e-9, d / np.where(np.abs(d) > 1e-9, np.abs(d), 1.0), 1.0)
    w = e * np.conj(u)
    return float(((w.real / (1 + 3 * k1 * r2)) ** 2 + (w.imag / (1 + k1 * r2)) ** 2).sum())


def _span_deg(F, groups):
    """How far the camera turned over the field, the most of any part: the angle between its first and last fitted
    frames' views of the picture's centre, by their shifts, turns and zooms and a focal length of one picture width
    (a guess, only to say whether a turn is long enough to fit f over; method section 144)."""
    o = complex(F.W / 2.0, F.H / 2.0)
    best = 0.0
    for g in groups:
        ks = [i for i in g if F.members[i] is not None]
        if len(ks) < 2:
            continue
        w = np.array([F.q[i] * F.u(o) + F.c[i] for i in ks])
        best = max(best, math.degrees(float(np.abs(w[:, None] - w[None, :]).max()) / F.W))
    return best


def _golden(fun, lo, hi, n=28):
    """The x in [lo, hi] that makes fun least (golden section): (x, fun(x))."""
    g = (math.sqrt(5) - 1) / 2
    x1, x2 = hi - g * (hi - lo), lo + g * (hi - lo)
    f1, f2 = fun(x1), fun(x2)
    for _ in range(n):
        if f1 < f2:
            hi, x2, f2 = x2, x1, f1
            x1 = hi - g * (hi - lo)
            f1 = fun(x1)
        else:
            lo, x1, f1 = x1, x2, f2
            x2 = lo + g * (hi - lo)
            f2 = fun(x2)
    x = (lo + hi) / 2
    return x, fun(x)


def _turn(F, groups, lens=True):
    """AM26 (method section 144): the camera's turn on the sphere fitted in place of the frames' shifts, turns and
    zooms, where the camera turned F_TURN degrees or more. The focal length f in +-F_REACH picture widths that most
    lowers the misfit (golden section on log f, the map and the frames' turns made again for each f tried; then the
    lens's term k1 under it, and f again), against the same fit at F_FAR picture widths, where a turn is a shift, turn
    and zoom (the nested fit): kept where the drop in misfit is over DIST_CHI2 and f is not at the end of the range,
    its error from the misfit's curvature (its rise by the misfit's own scatter). Kept: F.rot is set, F.k1 is the
    lens's term under it, and the map, the frames' fits and their shifts, turns and zooms are made again from it.
    F.rot_test says what was tried. Returns whether it was kept."""
    span = _span_deg(F, groups)
    flats = [(_flat(F, g), next((i for i in g if F.members[i] is not None), g[0])) for g in groups]
    flats = [(fl, ref) for fl, ref in flats if len(fl[0])]
    pts = sum(len(fl[0]) for fl, _ in flats)
    nfr = sum(len(np.unique(fl[0])) for fl, _ in flats)
    npc = sum(len(np.unique(fl[1])) for fl, _ in flats)
    dof = 2 * pts - 4 * nfr - 2 * npc - 2
    F.rot_test = dict(turn_deg=float(span), kept=False, f_px=None, chi2_drop=0.0, k1=None, why=None)
    if span < F_TURN:
        F.rot_test["why"] = f"the camera turned {span:.1f} degrees, under {F_TURN:g}: too little to fit the focal length"
        return False
    if dof < 20:
        F.rot_test["why"] = "too few points to fit the focal length"
        return False
    warm = {}

    def cost(f, k1):
        tot = 0.0
        for j, (fl, ref) in enumerate(flats):
            got = _rot_fit(F, fl, ref, f, k1, start=warm.get(j))
            warm[j] = got[1:]
            tot += got[0]
        return tot

    lo, hi = math.log(F_REACH[0] * F.W), math.log(F_REACH[1] * F.W)
    x0, c0 = _golden(lambda x: cost(math.exp(x), 0.0), lo, hi)          # f with no lens term
    s2 = c0 / dof
    x, k1, c_best = x0, 0.0, c0
    if lens:                         # f and k1 together: a barrel lens and a longer f bend the field alike, so the two
        from scipy.optimize import minimize          # are fitted at once (Nelder-Mead), not one after the other

        def both(v):
            if not (lo < v[0] < hi and abs(v[1]) < K1_REACH):
                return 1e30
            return cost(math.exp(v[0]), v[1]) / s2
        got = minimize(both, [x0, 0.0], method="Nelder-Mead",
                       options=dict(xatol=1e-6, fatol=1e-3, maxfev=600,
                                    initial_simplex=[[x0, 0.0], [x0 + 0.05, 0.0], [x0, 0.02]]))
        k1_drop = (c0 - got.fun * s2) / s2
        if k1_drop > DIST_CHI2 and abs(got.x[1]) < K1_REACH - 0.005:
            x, k1, c_best = float(got.x[0]), float(got.x[1]), float(got.fun * s2)
    else:
        k1_drop = None
    f = math.exp(x)
    s2 = c_best / dof
    c_far = cost(F_FAR * F.W, k1)
    drop = (c_far - c_best) / s2 if s2 > 0 else 0.0
    err = _f_error(lambda a, b: cost(math.exp(a), b), x, k1, c_best, s2, bool(k1))
    edge = x < lo + 0.01 or x > hi - 0.01
    keep = drop > DIST_CHI2 and not edge and err <= F_ERR_MAX
    measured = math.isfinite(err)            # clip G: the misfit did not rise about f, so no error (and no JSON Infinity)
    F.rot_test.update(f_px=float(f), f_err_rel=float(err) if measured else None,
                      fov_deg=float(math.degrees(2 * math.atan(F.W / 2.0 / f))),
                      chi2_drop=float(drop), k1=float(k1), k1_chi2_drop=k1_drop, kept=bool(keep),
                      why=None if keep else ("the focal length runs to the end of the range tried" if edge else
                                             "the misfit falls by less than chance would give" if drop <= DIST_CHI2 else
                                             f"its error, {err:.1%}, is over {F_ERR_MAX:.0%}" if measured else
                                             "its error could not be measured: the misfit does not rise on both sides of it"))
    if not keep:
        return False
    _use_turn(F, groups, f, err, k1)
    return True


def _f_error(cost, x, k1, c, s2, with_k1, h=0.01, hk=0.002):
    """The focal length's error as a share of it, from the misfit's curvature about its least (a rise by the misfit's
    own scatter s2 is one error): on log f alone, or with the lens's term free beside it (the 2 x 2 curvature, its
    inverse's first term), where the two were fitted together."""
    cxx = (cost(x + h, k1) + cost(x - h, k1) - 2 * c) / h ** 2
    if not with_k1:
        return math.sqrt(2.0 * s2 / cxx) if cxx > 0 else float("inf")
    ckk = (cost(x, k1 + hk) + cost(x, k1 - hk) - 2 * c) / hk ** 2
    cxk = (cost(x + h, k1 + hk) - cost(x + h, k1 - hk) - cost(x - h, k1 + hk) + cost(x - h, k1 - hk)) / (4 * h * hk)
    det = cxx * ckk - cxk ** 2
    return math.sqrt(2.0 * s2 * ckk / det) if det > 0 and ckk > 0 else float("inf")


def _use_turn(F, groups, f, err, k1):
    """The field made again under the camera's turn on the sphere at focal length f and the lens's term k1, converged:
    F.rot (f, its error, each frame's turn and zoom, the stars' directions, each part's plane of the sky), the map's
    places on that plane, each frame's fit (its kept points and their places), and each frame's shift, turn and zoom
    onto the plane (for the figure, the zoom and turn said, and the plate solve's k)."""
    N = len(F.ns)
    F.k1 = float(k1)
    F.rot = dict(f=float(f), f_err_rel=float(err), m=np.ones(N), A=np.tile(np.eye(3), (N, 1, 1)), S={}, E={})
    for g in groups:
        fl = _flat(F, g)
        if not len(fl[0]):
            continue
        ref = next(i for i in g if F.members[i] is not None)
        _, fu, A, m, pu, S = _rot_fit(F, fl, ref, f, k1)
        F.rot["A"][fu], F.rot["m"][fu] = A, m
        F.rot["S"].update({int(p): s for p, s in zip(pu, S)})
        axis = A[:, 2, :].sum(0)                               # the part's mean axis on the sky, and its plane
        axis /= np.linalg.norm(axis)
        e1 = A[int(np.searchsorted(fu, ref)), 0, :] - axis * (A[int(np.searchsorted(fu, ref)), 0, :] @ axis)
        e1 /= np.linalg.norm(e1)
        F.rot["E"][int(F.seg[ref])] = np.stack([e1, np.cross(axis, e1), axis])
    for p in F.rot["S"]:
        i0 = next(iter(F.pieces[p]))
        F.map[p] = complex(_plane(F, int(F.seg[i0]), F.rot["S"][p][None])[0])
    o = complex(F.W / 2.0, F.H / 2.0)
    for g in groups:
        for i in g:
            if F.members[i] is None:
                continue
            js = F.members[i][0]
            b = np.array([F.map[int(F.piece_of[i][j])] for j in js])
            F.members[i] = (js, b)
            a = F.u(F.dets[i][js, 0] + 1j * F.dets[i][js, 1])
            S = np.array([F.rot["S"][int(F.piece_of[i][j])] for j in js])
            zp = _seen(np.repeat(F.rot["A"][i][None], len(js), 0), S, o, f * F.rot["m"][i])
            F.fit_rms[i] = float(np.sqrt(np.mean(np.abs(zp - a) ** 2)))
            F.q[i], F.c[i] = similarity(a, b)


def _plane(F, seg, s):
    """Directions on the sky (n x 3) onto the plane of the sky of part `seg`: an equidistant map about the part's mean
    axis, F.rot's f pixels a radian, about the picture's centre (complex px)."""
    E = F.rot["E"][seg]
    v = s @ E.T
    th = np.arccos(np.clip(v[:, 2], -1.0, 1.0))
    r = np.hypot(v[:, 0], v[:, 1])
    k = np.where(r > 1e-12, th / np.where(r > 1e-12, r, 1.0), 1.0)
    return complex(F.W / 2.0, F.H / 2.0) + F.rot["f"] * k * (v[:, 0] + 1j * v[:, 1])


def _on_plane(F, i, z, k1=None, A=None):
    """Frame i's picture positions z onto its part's plane of the sky by its turn (A, or the frame's) and zoom."""
    zz = np.atleast_1d(z)
    o = complex(F.W / 2.0, F.H / 2.0)
    d = _rays(F.u(zz, k1), o, F.rot["f"] * F.rot["m"][i])
    w = _plane(F, int(F.seg[i]), d @ (F.rot["A"][i] if A is None else A))
    return w if np.ndim(z) else complex(w[0])


def _line(t, w):
    """A straight line in time through places on the sky: (v complex px/s, its error px/s, the scatter about it px,
    the place at the middle time). The error is the slope's least-squares one, per axis, widened by
    sqrt((1 + rho) / (1 - rho)) for the residuals' lag-one autocorrelation rho (0 to 0.95), and combined along the
    rate's own direction."""
    t = np.asarray(t, float)
    w = np.asarray(w, complex)
    tm = t.mean()
    dt = t - tm
    sxx = float((dt ** 2).sum())
    if len(t) < 3 or sxx <= 0:
        return None
    v = complex((dt * w).sum() / sxx)
    w0 = complex(w.mean())
    res = w - (w0 + v * dt)
    errs = []
    for part in (res.real, res.imag):
        s2 = float((part ** 2).sum() / max(1, len(t) - 2))
        rho = float(np.corrcoef(part[:-1], part[1:])[0, 1]) if len(t) > 4 and part.std() > 0 else 0.0
        rho = min(max(0.0 if not np.isfinite(rho) else rho, 0.0), 0.95)
        errs.append(math.sqrt(s2 / sxx) * math.sqrt((1 + rho) / (1 - rho)))
    ex, ey = errs
    rate = abs(v)
    err = (math.sqrt((v.real * ex) ** 2 + (v.imag * ey) ** 2) / rate if rate > 0 else math.hypot(ex, ey) / math.sqrt(2))
    err = max(err, math.hypot(ex, ey) / math.sqrt(2) * 0.5)
    return v, float(err), float(np.sqrt(np.mean(np.abs(res) ** 2))), w0


def _end_line(t, w, at_end):
    """A straight line through the last (or first) END_S of a piece's places: (its place at that end, its velocity, the
    velocity's error, the place's error), or None. The place's error is the line's at that end: its scatter times
    sqrt(1/n + (t_end - t_mean)^2 / Sxx)."""
    keep = (t >= t[-1] - END_S) if at_end else (t <= t[0] + END_S)
    got = _line(t[keep], w[keep]) if keep.sum() >= 3 else None
    if got is None:
        return None
    v, err, rms, w0 = got
    te = t[-1] if at_end else t[0]
    tk = t[keep]
    sxx = float(((tk - tk.mean()) ** 2).sum())
    return w0 + v * (te - tk.mean()), v, err, rms * math.sqrt(1.0 / len(tk) + (te - tk.mean()) ** 2 / sxx)


def _pieces_line(F, at):
    """A piece's two ends across the sky by the frames' full fits: (t0, t1, place at t0, place at t1, velocity at its
    start, at its end, their errors, frames), each end a line through its first or last END_S. A whole piece's line
    misses its own ends where its rate changes: clip E's point speeds from 15 to 18 px/s against the stars, and the
    line through its 11-s piece ended 4-7 px from where the point was at the gaps (method section 104)."""
    ks = sorted(i for i in at if F.members[i] is not None)
    if len(ks) < 3:
        return None
    t = F.ts[ks]
    w = np.array([F.sky(i, F.z(i, at[i])) for i in ks])
    head, tail = _end_line(t, w, False), _end_line(t, w, True)
    if head is None or tail is None:
        return None
    return t[0], t[-1], head[0], tail[0], head[1], tail[1], head[2], tail[2], len(ks), head[3], tail[3], ks[0], ks[-1]


def _link(F):
    """Step 4: pieces joined into tracks across gaps. Only pieces seen on MAP_FRAMES frames or more are joined: with 80
    points of noise a frame (a phone's dark sky, clip A) some point lies within a few pixels of wherever a piece is
    carried in two seconds, and pieces of one to four frames were chained into "tracks" seen on a sixth of their span.
    Each piece is carried on at its own rate across the sky (where it is half a second long or more; else held still;
    where both are, at the mean of their two ends' rates); the next piece starts near where it got to, within three
    times the errors of the two ends' places and of the frames' fits there together (LINK_TOL at least), and V_TOL and
    the rate's error for every second of the gap; and the two rates agree. Joined best first, each piece to at most one
    before and one after. (clip E's point is lost where the camera pans at 50-60 px/s, the stars smear and the frames'
    fits miss by 2-3 px against 1.4 elsewhere: a fixed 2.5 px refused the piece after it by 6.2 px.)"""
    lines = {p: _pieces_line(F, at) for p, at in enumerate(F.pieces) if len(at) >= MAP_FRAMES}
    lines = {p: L for p, L in lines.items() if L is not None}
    seg = {p: F.seg[next(iter(F.pieces[p]))] for p in lines}
    by = sorted(lines, key=lambda p: lines[p][0])
    starts = np.array([lines[p][0] for p in by])
    cand = []
    for a in by:
        ta0, ta1, wa0, wa1, _, va, _, ea, na, _, pa, _, ia = lines[a]
        for b in by[np.searchsorted(starts, ta1, side="right"):np.searchsorted(starts, ta1 + GAP_S, side="right")]:
            tb0, tb1, wb0, wb1, vb, _, eb, _, nb, pb, _, ib, _ = lines[b]
            if seg[b] != seg[a]:
                continue
            gap = tb0 - ta1
            long_a, long_b = ta1 - ta0 >= 0.5, tb1 - tb0 >= 0.5
            if long_a and long_b:                       # carried across at the mean of the two ends' rates
                v, e = (va + vb) / 2, 0.5 * math.hypot(ea, eb)
                if abs(va - vb) > 3.0 * math.hypot(ea, eb) + V_TOL:
                    continue
            else:
                v = va if long_a else (vb if long_b else 0j)
                e = ea if long_a else (eb if long_b else V_TOL)
            miss = abs(wa1 + v * gap - wb0)
            fits = [F.fit_rms[i] for i in (ia, ib) if np.isfinite(F.fit_rms[i])]
            tol = max(LINK_TOL, 3.0 * math.sqrt(pa ** 2 + pb ** 2 + (max(fits) if fits else 0.0) ** 2)) + (V_TOL + e) * gap
            if miss < tol:
                cand.append((miss / tol, a, b))
    nxt, prv = {}, {}
    for _, a, b in sorted(cand):
        if a not in nxt and b not in prv:
            nxt[a], prv[b] = b, a
    tracks, seen = [], set()
    for p in sorted(range(len(F.pieces)), key=lambda p: min(F.pieces[p])):
        if p in seen or p in prv:
            continue
        chain = [p]
        while chain[-1] in nxt:
            chain.append(nxt[chain[-1]])
        seen.update(chain)
        T = Track(len(tracks), chain)
        for q in chain:
            for i, j in F.pieces[q].items():
                if i not in T.at:
                    T.at[i] = j
                    T.z[i] = F.z(i, j)
                    T.light[i] = float(F.dets[i][j, 2])
        tracks.append(T)
    F.tracks = tracks
    return tracks


def _frame_sums(F, i):
    """The sums a frame's fit is made of, for fitting it again without one or two of its points."""
    js, b = F.members[i]
    a = F.u(F.dets[i][js, 0] + 1j * F.dets[i][js, 1])
    return js, a, b


def place_without(F, i, z, leave):
    """Frame i's picture position `z` onto the sky by the frame's fit made again without the points `leave` (detection
    indices) and any within EXCLUDE of z: (place, points left in the fit), or None with fewer than MIN_FIT."""
    if F.members[i] is None:
        return None
    js, a, b = _frame_sums(F, i)
    zz = F.dets[i][js, 0] + 1j * F.dets[i][js, 1]
    keep = ~np.isin(js, list(leave)) & (np.abs(zz - z) > EXCLUDE)
    if keep.sum() < MIN_FIT:
        return None
    if F.rot is not None:                                  # the frame's turn made again without them (AM26)
        if keep.all():
            return _on_plane(F, i, z), int(keep.sum())
        S = np.array([F.rot["S"][int(F.piece_of[i][j])] for j in js[keep]])
        d = _rays(a[keep], complex(F.W / 2.0, F.H / 2.0), F.rot["f"] * F.rot["m"][i])
        A = _turns(np.zeros(len(d), int), d, S, 1)[0]
        return _on_plane(F, i, z, A=A), int(keep.sum())
    if keep.all():
        q, c = F.q[i], F.c[i]
    else:
        q, c = similarity(a[keep], b[keep])
    return q * F.u(z) + c, int(keep.sum())


def measure_track(F, T, also=()):
    """Step 5 for one track: its place on the sky in every frame, fitted without it (and without the points of the
    tracks `also`: pieces of the same object, a defocused disc's two halves)."""
    T.w, T.n_fit = {}, {}
    others = [S for S in F.tracks if S.id in set(also) and S is not T]
    for i, z in T.z.items():
        leave = ([T.at[i]] if i in T.at else []) + [S.at[i] for S in others if i in S.at]
        got = place_without(F, i, z, leave)
        if got is not None:
            T.w[i], T.n_fit[i] = got
    return T


def rate_of(F, T, frames=None):
    """A track's rate against the stars over `frames` (frame indices; all its measured ones by default): a dict of
    rate, error, velocity, span, frames and scatter, or None where fewer than MIN_FRAMES are measured."""
    ks = sorted(i for i in T.w if frames is None or i in frames)
    if len(ks) < MIN_FRAMES:
        return None
    t = F.ts[ks]
    got = _line(t, [T.w[i] for i in ks])
    if got is None:
        return None
    v, err, rms, _ = got
    return dict(rate_px_s=abs(v), err_px_s=err, vx_px_s=v.real, vy_px_s=v.imag, span_s=float(t[-1] - t[0]),
                frames=len(ks), scatter_px=rms, t0=float(t[0]), t1=float(t[-1]))


def picture_speed(F, T):
    """How fast the track moved in the picture itself: the median distance it moved over a second (or half its span,
    if shorter), per second."""
    ks = sorted(T.z)
    if len(ks) < 2:
        return None
    t = F.ts[ks]
    z = np.array([T.z[i] for i in ks])
    lag = min(1.0, 0.5 * (t[-1] - t[0]))
    if lag <= 0:
        return None
    j = np.searchsorted(t, t + lag)
    ok = j < len(t)
    if not ok.any():
        return None
    d = np.abs(z[j[ok]] - z[ok]) / (t[j[ok]] - t[ok])
    return float(np.median(d))


def field(clip, n0=None, n1=None, mask=None, procs=None, progress=None, stop=None, lens=True, ns=None, dets=None,
          turn=True):
    """Steps 1-5 on frames n0..n1 of `clip` (anything with `grey(n)`, `fps` or `t(n)`, `W`, `H`): the Field, its tracks
    linked and measured. `dets`: each frame's points already found (`points`), in the order of the frames. `turn`:
    the camera's turn on the sphere tried after the shifts, turns and zooms (`_turn`; AM26, method section 144), and
    kept where the focal length is measured and the stars drift no more with it."""
    from .progress import pooled
    n0 = n0 or clip.n0
    n1 = n1 or clip.n1
    ns = list(ns) if ns is not None else list(range(n0, n1 + 1))
    if dets is None:
        dets = pooled(procs, _points_job, ns, _init, (clip, mask), 8, progress, stop, "Stars", pixels=clip.W * clip.H)
    F = Field(ns, times(clip, ns), dets, clip.W, clip.H)
    _chain(F)
    F = _similar(F, lens)
    return _turned(F, lens) if turn else F


def _turned(F, lens):
    """The field under the camera's turn on the sphere (`_turn`), its tracks measured again on the plane of the sky,
    where the focal length is measured and the stars' own drift is no larger with it than with the shifts, turns and
    zooms (as the lens's term is tested); else F as it was, with F.rot_test saying why. The tracks are the ones the
    shifts, turns and zooms linked, not linked again: the turn's smaller misses narrow the link's reach (`_link`), and
    linked again, clip E's point broke at its fast pan, its next pieces refused by 0.08 and 0.16 px (followed 212
    frames in place of 460). Not tried where the field has no power (at most MIN_CONTROLS stars followed at once): with
    one to four tracks the drift test cannot tell a turn from noise, and on clips A, C and F, fields of noise drifting
    6-7 px/s, it kept a focal length "to within 0.01 %" or better and a lens term."""
    n = at_once(F, [S for S in F.tracks if followed(F, S)])
    if n < MIN_CONTROLS + 1:
        F.rot_test = dict(kept=False, why=f"too few stars to test it: at most {n} followed {CONTROL_S:g} s or more at once, "
                                          f"and the test needs {MIN_CONTROLS + 1}")
        return F
    groups = [[i for i in range(len(F.ns)) if F.seg[i] == s] for s in sorted(set(F.seg[F.seg >= 0]))]
    groups = [g for g in groups if len(g) >= MAP_FRAMES]
    T = copy.deepcopy(F)
    if not groups or not _turn(T, groups, lens):
        F.rot_test = T.rot_test
        return F
    for S in T.tracks:
        measure_track(T, S)
    with_, without = drift(T), drift(F)
    T.rot_test.update(stars_drift_with_px_s=with_, stars_drift_without_px_s=without)
    if with_ is None or without is None or with_ > without:
        F.rot_test = dict(T.rot_test, kept=False, why="the stars drift more with it than without")
        return F
    return T


def _similar(F, lens):
    """Steps 3-5 under each frame's shift, turn and zoom (method sections 104-105): the map and the fits, the lens's
    term tested, the tracks linked and measured."""
    plain = copy.deepcopy(F) if lens else None
    _register(F, lens=lens)
    _link(F)
    for T in F.tracks:
        measure_track(F, T)
    if lens and F.k1:
        # the lens's term against the controls: the stars' own drift with it and without; kept only where it is no
        # larger with it (method section 104)
        _register(plain, lens=False)
        _link(plain)
        for T in plain.tracks:
            measure_track(plain, T)
        with_, without = drift(F), drift(plain)
        F.k1_test.update(stars_drift_with_px_s=with_, stars_drift_without_px_s=without)
        if with_ is None or without is None or with_ > without:
            plain.k1_test = dict(F.k1_test, kept=False, why="the stars drift more with it than without")
            return plain
    return F


def drift(F):
    """The stars' own drift against the rest: the median rate of the tracks followed CONTROL_S or longer (px/s)."""
    r = [rate_of(F, T) for T in F.tracks if followed(F, T)]
    r = [x["rate_px_s"] for x in r if x is not None]
    return float(np.median(r)) if r else None


def times(clip, ns):
    """The frames' times in seconds, as the clip gives them (`Clip.t`), or (n - 1) / fps."""
    ns = np.asarray(list(ns), float)
    t = getattr(clip, "t", None)
    return np.asarray(t(ns), float) if callable(t) else (ns - 1) / float(clip.fps)


_G = {}


def _init(clip, mask):
    _G.update(clip=clip, mask=mask)


def _points_job(n):
    return points(_G["clip"].grey(n), mask=_G["mask"])


# ---- the verdict -------------------------------------------------------------------------------------------------
def followed(F, T, seconds=CONTROL_S):
    """Is the track followed `seconds` or more, and seen (measured) on at least COVER of the frames its span holds? A
    track seen on a sixth of its span is a chain of chance points, not a star followed (method section 104)."""
    if len(T.w) < MIN_FRAMES:
        return False
    ks = sorted(T.w)
    return float(F.ts[ks[-1]] - F.ts[ks[0]]) >= seconds and len(ks) >= COVER * (ks[-1] - ks[0] + 1)


def at_once(F, tracks):
    """The most of `tracks` in view at the same time: at any one frame, how many tracks' measured spans hold it."""
    if not tracks:
        return 0
    edges = np.zeros(len(F.ns) + 1, int)
    for T in tracks:
        ks = sorted(T.w)
        edges[ks[0]] += 1
        edges[ks[-1] + 1] -= 1
    return int(np.cumsum(edges).max())


def controls_for(F, obj, own=()):
    """The tracks that are the null for `obj`: every other track followed CONTROL_S or longer, measured over the frames
    it shares with the object where those span at least half the object's span (CONTROL_S at most), as (track, its
    rate there). `own`: tracks that are the object itself (its detections), left out."""
    span = obj.span(F.ts)
    need = min(CONTROL_S, 0.5 * span)
    lo, hi = min(obj.w), max(obj.w)
    out = []
    for T in F.tracks:
        if T is obj or T.id in own or not followed(F, T):
            continue
        shared = [i for i in T.w if lo <= i <= hi]
        r = rate_of(F, T, set(shared))
        if r is not None and r["span_s"] >= need:
            out.append((T, r))
    return out


def judge(F, obj, own=(), asked=None):
    """The object's verdict against the stars: a dict with its rate (rate_of), the controls' count and wander, the
    chance a control is as fast, the verdict (VERDICTS) and why, in plain words."""
    r = rate_of(F, obj)
    field_controls = [T for T in F.tracks if T is not obj and T.id not in own and followed(F, T)]
    out = dict(rate=r, controls=0, field_controls=len(field_controls), bound_px_s=None, wander_px_s=None,
               share_as_fast=None, p=None, picture_speed_px_s=picture_speed(F, obj), asked_px_s=asked, verdict="NO POWER",
               why=None, reason=None)
    seen = at_once(F, field_controls)
    out["at_once"] = seen
    if seen < MIN_CONTROLS:
        out["why"] = (f"too few stars. At most {_points(seen, 'other ')} {'was' if seen == 1 else 'were'} followed for "
                      f"{CONTROL_S:g} seconds or more at the same time, and the test needs {MIN_CONTROLS}")
        return out
    if r is None:
        out["why"] = (f"the object was measured against the stars on {len(obj.w)} frames, and a rate needs {MIN_FRAMES}")
        return out
    ctl = controls_for(F, obj, own)
    out["controls"] = len(ctl)
    if len(ctl) < MIN_CONTROLS:
        out["why"] = (f"too few stars while the object was seen. Only {_points(len(ctl), 'other ')} "
                      f"{'was' if len(ctl) == 1 else 'were'} followed over enough of its {r['span_s']:.1f} seconds, and "
                      f"the test needs {MIN_CONTROLS}")
        return out
    rates = np.array([c[1]["rate_px_s"] for c in ctl])
    n = len(rates)
    rate, err = r["rate_px_s"], r["err_px_s"]
    as_fast = int((rates >= rate).sum())
    p = (1 + as_fast) / (1 + n)
    bound = float(np.quantile(rates, 1 - ALPHA, method="higher"))
    wander = WANDER * float(np.median(rates))
    asked = asked if asked is not None else out["picture_speed_px_s"]
    out.update(bound_px_s=bound, wander_px_s=wander, share_as_fast=as_fast / n, p=p, asked_px_s=asked,
               controls_median_px_s=float(np.median(rates)))
    need = int(math.ceil(1 / ALPHA - 1))
    if p <= ALPHA and rate >= Z * err:
        out.update(verdict="MOVES", why=(f"faster than all {n} stars" if not as_fast else f"faster than all but {as_fast} of "
                                         f"{n} stars") + f", and {rate / err:.0f} times its own error")
    elif (rate <= wander or rate < Z * err) and asked is not None and wander < asked and rate + 2 * err < asked:
        out.update(verdict="HOLDS STILL", why=f"within the stars' own wander ({wander:.2g} pixels a second), which is "
                                             f"less than the {asked:.2g} it moved in the picture")
    else:
        if rate > bound and rate >= Z * err and n < need:
            reason, why = "few", (f"faster than every one of its {n} stars, but {need} stars are needed to say so at 1 "
                                  f"in {round(1 / ALPHA)}")
        elif rate > wander and rate >= Z * err:
            reason, why = "as fast", (f"faster than the stars' own wander ({wander:.2g} pixels a second), but {as_fast} "
                                      f"of its {n} stars are as fast")
        elif rate > wander or rate >= Z * err:
            reason, why = "error", f"its own error ({err:.2g} pixels a second) is too large to tell"
        elif asked is None or wander >= asked:
            reason, why = "wander", (f"the stars themselves wander {wander:.2g} pixels a second, as much as it moved in "
                                     f"the picture ({(asked or 0):.2g})")
        else:
            reason, why = "error", f"its own error ({err:.2g} pixels a second) is too large to tell"
        out.update(verdict="CANNOT TELL", why=why, reason=reason)
    return out


# ---- the hook for a plate solve (IDEAS F53) -------------------------------------------------------------------
def plate(star_map, width, height, solver=None):
    """A plate solve of a star map: `star_map` rows of (x, y, light) in one frame's pixels -- what `<tag>_stars_map.csv`
    holds -- and the frame's size. The solver (by default the package's own blind solve, `platesolve.solve`, with the
    brightest first) returns a dict with `k_px_per_rad` (the angular scale), `fov_deg` (across the picture), `ra_deg`,
    `dec_deg` (the picture's centre) and `roll_deg`. None where it does not solve: the rates stay in pixels a second.
    `measure(plate=True)` solves the frames themselves (`platesolve.solve_field`), not the map: on a camera that turns,
    the map is a mosaic held together by shifts, turns and zooms, which a wide field's projection does not obey."""
    if not len(star_map):
        return None
    if solver is not None:
        return solver(np.asarray(star_map, float), width, height)
    from . import platesolve
    m = np.asarray(star_map, float)
    m = m[np.argsort(-m[:, 2])] if m.ndim == 2 and len(m) else m
    got = platesolve.solve(m, width, height)
    return platesolve.public(got) if got["solved"] else None


# ---- the stage -------------------------------------------------------------------------------------------------
def parse_at(text):
    """'X,Y@FRAME' -> (x, y, frame). ValueError for one that cannot be read."""
    try:
        xy, f = str(text).split("@")
        x, y = (float(v) for v in xy.split(","))
        return x, y, int(f)
    except ValueError:
        raise ValueError(f"{text!r}: give a place as X,Y@FRAME, the point's pixel and the frame it is on") from None


def _object(F, track=None, at=None):
    """(the object's Track, the tracks that are it, how it was named) from a track ({frame: (x, y)}) or a place."""
    index = {n: i for i, n in enumerate(F.ns)}
    if track:
        T = Track(-1, [])
        for n, (x, y) in track.items():
            if n in index:
                T.z[index[n]] = complex(x, y)
        own = _own(F, T, set())
        for i, z in T.z.items():
            near = [S for S in F.tracks if S.id in own and i in S.at]
            if near:
                T.at[i] = min((S.at[i] for S in near), key=lambda j: abs(F.z(i, j) - z))
        measure_track(F, T, own)
        return T, own, "track"
    x, y, n = at
    best = None
    for dn in (0, -1, 1, -2, 2):
        i = index.get(n + dn)
        if i is None or not len(F.dets[i]):
            continue
        d = np.hypot(F.dets[i][:, 0] - x, F.dets[i][:, 1] - y)
        j = int(np.argmin(d))
        if d[j] <= AT_REACH and (best is None or d[j] < best[0]):
            best = (float(d[j]), i, j)
        if best is not None:
            break
    if best is None:
        return None, set(), f"no point of light within {AT_REACH:g} pixels of ({x:g}, {y:g}) on frame {n}"
    _, i, j = best
    T = next(S for S in F.tracks if S.at.get(i) == j)
    own = _own(F, T, {T.id})
    if len(own) > 1:
        measure_track(F, T, own)
    return T, own, "at"


def _own(F, T, own):
    """The tracks that are the object itself: those seen on at least half their frames within the object's reach of it
    in the same frame -- 1.5 times its width (its patch's), EXCLUDE at least. A defocused disc 20 px across can break
    into two points, and on clip A every track followed two seconds was a piece of the one light."""
    widths = [2.0 * math.sqrt(F.dets[i][j, 3] / math.pi) for i, j in T.at.items()]
    reach = max(EXCLUDE, 1.5 * float(np.median(widths))) if widths else EXCLUDE
    own = set(own)
    for S in F.tracks:
        if S is T or S.id in own or not S.z:
            continue
        hits = sum(1 for i, z in S.z.items() if i in T.z and abs(z - T.z[i]) <= reach)
        if hits >= 0.5 * len(S.z):
            own.add(S.id)
    return own


def measure(clip, track=None, at=None, n0=None, n1=None, mask=None, k=None, k_from=None, asked=None, out=None,
            procs=None, progress=None, stop=None, figure=True, say=lambda *a: None, plate=False, when=None, place=None):
    """The stage: the field, its tracks, and the object's verdict against the stars (where one is named). A Found;
    the Field in `carry`. `k` (px/rad, with `k_from`) turns the rates into degrees a second. With `plate`, the plate
    solve (`platesolve.solve_field`, method section 114): the stars named, k and the field of view where none was
    given, the field's centre and roll, and the object's path in right ascension and declination; with `when` (an
    engine Time, the video's first frame) and `place` (an engine Observer) too, the field's bearing and height, the
    horizon in the picture, the Moon and planets placed in it, and the object's path in bearing and height."""
    F = field(clip, n0, n1, mask, procs, progress, stop)
    ts = F.ts
    npw, notes, files, res = [], [], [], {}
    pts = [len(d) for d in F.dets]
    fitted = [i for i in range(len(F.ns)) if F.members[i] is not None]
    long_ = [T for T in F.tracks if followed(F, T)]
    rates = [rate_of(F, T) for T in long_]
    star_rates = np.array([r["rate_px_s"] for r in rates if r is not None])
    if F.rot is not None:      # under the turn on the sphere: its own zoom; F.q maps onto the plane of the sky
        zoom, turn = np.array([F.rot["m"][i] for i in fitted]), np.array([])
    else:
        zoom = np.array([1.0 / abs(F.q[i]) for i in fitted]) if fitted else np.array([])
        turn = np.array([-math.degrees(np.angle(F.q[i])) for i in fitted]) if fitted else np.array([])
    fields = dict(frames=[F.ns[0], F.ns[-1]], frames_fitted=len(fitted), frames_total=len(F.ns),
                  points_median=float(np.median(pts)) if pts else 0.0,
                  stars_fitted_median=float(np.median(F.fit_n[fitted])) if fitted else 0.0,
                  miss_median_px=float(np.nanmedian(F.fit_rms[fitted])) if fitted else None,
                  segments=int(len(set(F.seg[fitted]))) if fitted else 0,
                  lens_k1=F.k1, lens_test=F.k1_test, tracks=len(F.tracks), tracks_followed=len(long_),
                  control_s=CONTROL_S, stars_median_px_s=float(np.median(star_rates)) if len(star_rates) else None,
                  stars_p95_px_s=float(np.quantile(star_rates, 0.95, method="higher")) if len(star_rates) else None,
                  zoom_range=[float(zoom.min()), float(zoom.max())] if len(zoom) else None,
                  turn_range_deg=[float(turn.min()), float(turn.max())] if len(turn) else None,
                  k_px_per_rad=k, k_from=k_from, plate=None, object=None, verdict="NO POWER", finding=None,
                  candidates=[], turn_fit=_turn_said(F))
    deg = (lambda v: None if v is None or not k else math.degrees(v / k))
    try:                                                  # how dark the sky is: a reading, said, never a verdict
        fields["median_grey"] = float(np.median([np.median(clip.grey(n)) for n in
                                                 np.unique(np.linspace(F.ns[0], F.ns[-1], 9).astype(int))]))
    except (AttributeError, OSError, KeyError):
        fields["median_grey"] = None
    if fields["median_grey"] is not None and fields["median_grey"] > NIGHT:
        notes.append(f"The picture is not a night sky: its typical brightness is {fields['median_grey']:.0f} of 255. The "
                     "points of light followed against each other may be features of the scene, not stars.")
    fields["at_once"] = at_once(F, long_)
    # AM26: the turn's focal length is said, not used as k: on clip B it fell 10 % short of the named stars' k with a
    # stated error of 0.17 %, and on clip F (3 tracks drifting 6 px/s) it came "to within 0.01 %" with nothing to check
    # it (method section 144; IDEAS AM38). k from the stars is the plate solve's, the stars named (section 143).
    if fields["at_once"] < MIN_CONTROLS + 1 and not (track or at):      # a named object's own test decides for it
        why = (f"too few stars. At most {_points(fields['at_once'])} {'was' if fields['at_once'] == 1 else 'were'} "
               f"followed for {CONTROL_S:g} seconds or more at the same time, and the test needs {MIN_CONTROLS + 1}: a "
               f"point and {MIN_CONTROLS} others")
        npw.append(("stars", why))
        fields["finding"] = why
    obj = own = None
    if track or at:
        obj, own, how = _object(F, track, at)
        if obj is None:
            npw.append(("stars", how))
            fields["finding"] = how
        else:
            j = judge(F, obj, own, asked)
            r = j["rate"]
            o = dict(named_by="the track given" if how == "track" else f"the point at ({at[0]:g}, {at[1]:g}) on frame {at[2]}",
                     frames=len(obj.z), frames_measured=len(obj.w), **{k_: v for k_, v in j.items() if k_ != "rate"})
            if r is not None:
                o.update(r)
                o["direction_deg"] = float(math.degrees(math.atan2(r["vx_px_s"], -r["vy_px_s"])) % 360)
                o["rate_deg_s"], o["err_deg_s"] = deg(r["rate_px_s"]), deg(r["err_px_s"])
            fields["object"] = o
            fields["verdict"] = j["verdict"]
            fields["finding"] = j["why"]
            if j["verdict"] == "NO POWER" and not npw:
                npw.append(("stars", j["why"]))
    elif fields["at_once"] >= MIN_CONTROLS + 1:
        for T in long_:
            j = judge(F, T, _own(F, T, {T.id}))
            if j["verdict"] == "MOVES":
                r = j["rate"]
                fields["candidates"].append(dict(track=T.id, rate_px_s=r["rate_px_s"], err_px_s=r["err_px_s"],
                                                 t0=r["t0"], t1=r["t1"], x=float(np.mean([z.real for z in T.z.values()])),
                                                 y=float(np.mean([z.imag for z in T.z.values()])),
                                                 frame=F.ns[min(T.z)], share_as_fast=j["share_as_fast"]))
        fields["verdict"] = None
        fields["finding"] = (f"{len(fields['candidates'])} of {len(long_)} tracks move against the others: name one with "
                             f"--at X,Y@FRAME to test it" if fields["candidates"] else
                             f"none of {len(long_)} tracks moves against the others")
    solved = None
    if plate:
        if (when is None) != (place is None):
            notes.append("The sky needs both the time and the place: with only one, the stars are identified but nothing "
                         "is placed in bearing and height.")
        solved = _plate(F, obj, own, fields, when, place, say)
        if solved and k is None:
            k, k_from = fields["k_px_per_rad"], fields["k_from"]
            o = fields.get("object")
            if o and o.get("rate_px_s") is not None:
                o["rate_deg_s"], o["err_deg_s"] = deg(o["rate_px_s"]), deg(o["err_px_s"])
    fields["needs"] = (None if solved else
                       "a plate solve of the star pattern (IDEAS F53): k, the field of view and the pointing")
    res.update(said_result(fields))
    if out:
        files += write(F, obj, own, out, fields, solved)
        if figure:
            files.append(draw(F, obj, own, f"{out}_stars.png", fields))
    needs = [] if k else ["an angular scale k: " + ("the stars did not solve (" + fields["plate"]["why"] + ")"
                                                    if plate and fields.get("plate") else "a plate solve of the stars")]
    return Found("stars", res, fields, no_power=npw, needs=needs, files=files, notes=notes, carry=F)


# ---- in `run` (the amateur handoff's decision 7, Jacob 2026-11-22; method sections 118 and 119) -------------------
def sky_grey(clip, n0=None, n1=None):
    """How dark the picture is: the median over 9 frames spread evenly from n0 to n1 (the clip's own ends if not given)
    of each frame's median grey level, 0 to 255 -- `measure`'s `median_grey`, read before the field is made."""
    a, b = clip.n0 if n0 is None else n0, clip.n1 if n1 is None else n1
    return float(np.median([np.median(clip.grey(n)) for n in np.unique(np.linspace(a, b, 9).astype(int))]))


def wanted(case, clip):
    """Whether `run` asks the stars (`stages.run_case`, right after the layers step): a phone's or a consumer camera's
    video (`report.Case.consumer`, the hand-held guard's population), whose layers step ran and gave the object no rate
    against the background (`report.Case.rate`: the picture held still on screen, it had nothing to follow, or its
    blocks read the background only under a pattern fixed on the sensor), and whose picture is a night's (`sky_grey`
    under NIGHT). (bool, the grey level or None).

    The population is asked because the grey level alone is no test of a night sky on a sensor's video (method section
    118): 27 of the 147 PURSUE videos are under NIGHT -- pictures in a black frame read 0, thermal ones 40 to 47 -- and
    on some of them the stars' own steps follow tens of points (symbology, the scene) that no plate solve names. No PURSUE
    video is in the population, and every reference case's stretch is 66 to 121 grey (method section 104), so none is
    asked."""
    if "layers" not in case.stages or case.rate()[1] == "against the background" or not case.consumer():
        return False, None
    try:
        g = sky_grey(clip)
    except (AttributeError, OSError, KeyError, ValueError):      # a help to the case, never a reason for it to stop
        return False, None
    return g < NIGHT, g


def in_run(clip, track, out=None, procs=None, progress=None, stop=None, say=lambda *a: None):
    """The stage as `run` does it: `measure` over the run's frames with the object as the track given, and the plate
    solve, as on the command line (decision 17). No k is handed in: the rates are in pixels a second, and in degrees a
    second where the stars solve. The stage's need of a k is the scale step's, so it is not said again here."""
    found = measure(clip, track=track, out=out, procs=procs, progress=progress, stop=stop, say=say, plate=True)
    found.needs = []
    return found


# ---- the plate solve, and the sky for a time and place (method sections 114 and 115) ----------------------------
def _plate(F, obj, own, fields, when=None, place=None, say=lambda *a: None):
    """The plate solve of the field (`platesolve.solve_field`) into `fields["plate"]`; k and k_from where it solved
    (in the first fitted frame's pixels, as the rates are); the object's path on the sky. Returns the solve's dict
    (with its poses) or None."""
    from . import platesolve as ps
    from . import sky
    got = ps.solve_field(F, obj, own, say=say)
    if not got["solved"]:
        fields["plate"] = dict(solved=False, why=got["why"], frames_tried=got["frames_tried"], tries=got.get("tries"),
                               parts=got.get("parts"), alpha_each=got.get("alpha_each"))
        return None
    b = got["blind"]
    poses = got["poses"]
    i0 = F.ns.index(got["frame"])
    # k in the sky's pixels, which are the first fitted frame's of each part of the field (`_gauge`): the part the
    # object was measured in (else the solved one), that frame's own f where it was placed, else the nearest placed
    # frame's carried by the field's zoom between them (|q| is the part's pixels over the frame's)
    seg = int(F.seg[i0])
    if obj is not None and obj.w:
        segs = [int(F.seg[i]) for i in obj.w if F.seg[i] >= 0]
        seg = max(set(segs), key=segs.count) if segs else seg
    part = [i for i in range(len(F.ns)) if F.seg[i] == seg and F.members[i] is not None]
    placed = [i for i in part if i in poses]
    if part and part[0] in poses:
        f_ref = poses[part[0]].f
    elif placed:
        f_ref = poses[placed[0]].f * abs(F.q[placed[0]])
    else:
        f_ref = b["k_px_per_rad"] * abs(F.q[i0])
    fs = np.array([poses[i].f for i in sorted(poses)])
    axes = np.array([poses[i].A[2] for i in sorted(poses)])
    turn = float(np.degrees(np.arccos(np.clip(axes[0] @ axes[-1], -1, 1)))) if len(axes) > 1 else 0.0
    p = dict(solved=True, frame=got["frame"], k_px_per_deg=b["k_px_per_deg"], k_px_per_rad=b["k_px_per_rad"],
             fov_deg=b["fov_deg"], fov_h_deg=b["fov_h_deg"], fov_diag_deg=b["fov_diag_deg"], ra_deg=b["ra_deg"],
             dec_deg=b["dec_deg"], roll_deg=b["roll_deg"], lens=b["lens"], rms_px=b["rms_px"], n_matched=b["n_matched"],
             matched=b["matched"], hypotheses=b["hypotheses"], tried=b["tried"], chance=b["chance"], alpha=b["alpha"],
             frames_fitted=got["frames_fitted"], frames_total=len(F.ns), tracks_named=len(got["named"]),
             stars_fitted_median=float(np.median(list(got["stars_fitted"].values()))),
             miss_median_px=float(np.median(list(got["rms_px"].values()))),
             k_range_px_per_deg=[float(fs.min() * math.pi / 180), float(fs.max() * math.pi / 180)],
             turn_deg=turn, k_ref_px_per_rad=float(f_ref), parts=got["parts"], alpha_each=got["alpha_each"],
             errors=b["errors"], err_k_px_per_deg=b["err_k_px_per_deg"])
    fields["plate"] = p
    fields["k_px_per_rad"] = float(f_ref)
    fields["k_from"] = f"the plate solve: {f_ref * math.pi / 180:.4g} pixels a degree, {b['n_matched']} stars"
    p["k_scale"] = _k_over(poses, [i for i in sorted(obj.z) if i in poses] if obj is not None and obj.z else [],
                           b["errors"]["k_rel"], F.ns)
    if F.rot is not None:                    # AM26: the turn's focal length, frame by frame, against the named stars'
        both = sorted(poses)
        ft = float(np.median([F.rot["f"] * F.rot["m"][i] for i in both]))
        fp = float(np.median([poses[i].f for i in both]))
        e = math.hypot(F.rot_test.get("f_err_rel") or 0.0, b["errors"]["k_rel"])
        p["turn_against_plate"] = dict(f_turn_px=ft, f_plate_px=fp, share=ft / fp - 1, z=(ft / fp - 1) / e if e else None,
                                       frames=len(both))
    if obj is not None and obj.z:
        ks = [i for i in sorted(obj.z) if i in poses]
        if ks:
            xyz = np.array([poses[i].rays(np.array([obj.z[i]]))[0] for i in ks])
            ra, dec = sky.radec(xyz)
            pr = ps.path_rate(F.ts[ks], xyz) if len(ks) >= MIN_FRAMES else None
            p["object"] = dict(frames=len(ks), ra_deg=[float(ra[0]), float(ra[-1])], dec_deg=[float(dec[0]), float(dec[-1])],
                               t_first_s=float(F.ts[ks[0]]), t_last_s=float(F.ts[ks[-1]]), **(pr or {}))
            if pr:                     # the scale's own error: every angle is read through f
                p["object"]["err_k_deg_s"] = pr["rate_deg_s"] * b["errors"]["k_rel"]
            got["object_path"] = (ks, xyz)
    if when is not None and place is not None:
        p["sky"] = _sky_here(F, got, when, place, obj)
    return got


def _k_over(poses, ks, k_rel, ns):
    """The picture's scale over the object's frames, for the scale step (B4 29; method section 143): the median of the
    focal lengths of the frames placed on the sky that hold the object (`ks`; every frame placed where none does), and
    the share it may be off by -- the blind solve's own (`errors.k_rel`: its fit and the lens's allowance) with half
    the spread of those focal lengths (their 10th to 90th centile: a zoom inside the track, which one k cannot follow).
    dict(k_px_per_rad, share, frames, spread, over) or None with no frame placed."""
    over = "the object's frames" if ks else "every frame placed"
    fs = np.array([poses[i].f for i in (ks or sorted(poses))], float)
    if not len(fs):
        return None
    k = float(np.median(fs))
    lo, hi = (float(np.quantile(fs, 0.1)), float(np.quantile(fs, 0.9))) if len(fs) > 1 else (k, k)
    spread = 0.5 * (hi - lo) / k
    return dict(k_px_per_rad=k, share=float(math.hypot(k_rel, spread)), frames=int(len(fs)), spread=float(spread),
                k_rel=float(k_rel), over=over, first=int(ns[min(ks or poses)]), last=int(ns[max(ks or poses)]))


def _turn_said(F):
    """The turn on the sphere's test, for the stage's fields: what was tried, whether it was kept, and why not."""
    t = dict(F.rot_test or {})
    t["used"] = F.rot is not None
    if F.rot is not None:                                # the zoom over the fitted frames: k follows it
        m = F.rot["m"][[i for i in range(len(F.ns)) if F.members[i] is not None]]
        t["zoom_range"] = [float(m.min()), float(m.max())]
    return {k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in t.items()}


def scale_k(fields):
    """The stars' k for the scale step of `run` (B4 29; method section 143), from the stage's fields: (k px/rad, how,
    the share it may be off by) where the plate solved -- the picture's scale over the object's frames (`_k_over`) --
    else None: a field that did not solve gives none, and the camera's turn on the sphere's focal length (AM26) is said,
    not used (method section 144)."""
    p = (fields or {}).get("plate") or {}
    ks = p.get("k_scale")
    if p.get("solved") and ks:
        how = (f"the plate solve, {p['n_matched']} stars named, {ks['k_px_per_rad'] * math.pi / 180:.4g} pixels a degree "
               f"over {ks['over']}")
        return ks["k_px_per_rad"], how, ks["share"]
    return None


# how the kinematics stage says where its angular rate came from (`report.OMEGA_STARS` reads the start)
OMEGA_STARS = "the object's rate against the stars"


def sky_rate(fields):
    """The object's angular rate for the kinematics stage of `run` where the stars were named (B4 29; method section
    143; `stages.kinematics(against_stars=)`): `run` asks the stars only where the background gave the object no rate,
    so its motion in the picture is the camera's and its own together, and v_px over the stars' k would be read as its
    own. dict(omega_rad_per_s, err_rad_per_s, how): its rate on the sky from the plate (`path_rate`, its error with
    k's) where the stars judged it MOVES or CANNOT TELL; None for omega where it HOLDS STILL with them (no motion of its
    own measured) or they could not judge it. None where the plate did not solve: no k from the stars, and nothing
    changes."""
    p = (fields or {}).get("plate") or {}
    if not p.get("solved"):
        return None
    po, o, v = p.get("object") or {}, (fields or {}).get("object") or {}, (fields or {}).get("verdict")
    if v in ("MOVES", "CANNOT TELL") and po.get("rate_deg_s") is not None:
        err = math.hypot(po.get("err_deg_s") or 0.0, po.get("err_k_deg_s") or 0.0)
        return dict(omega_rad_per_s=math.radians(po["rate_deg_s"]), err_rad_per_s=math.radians(err),
                    how=f"{OMEGA_STARS} on the sky, from the stars named (its motion in the picture is the camera's and its "
                        "own together)")
    why = ("it holds still with the stars, so no motion of its own across the sky was measured" if v == "HOLDS STILL" else
           "the stars could not judge its motion")
    return dict(omega_rad_per_s=None, err_rad_per_s=None,
                how=f"{why}, and its motion in the picture is the camera's and its own together")


def _sky_here(F, got, when, place, obj):
    """With a time (the video's first frame) and a place: the solved frame's centre in bearing and height, the horizon
    across the picture, the Moon and the planets placed in it (a point within FOLLOW_TOL of one is said to be at its
    place, with the chance of a body that bright that close), and the object's path in bearing and height."""
    from . import platesolve as ps
    from . import sky
    from ._vendor import astronomy as ae
    poses = got["poses"]
    i0 = F.ns.index(got["frame"])
    q = poses[i0]

    def t_of(i):
        return when.AddDays(float(F.ts[i]) / 86400.0)
    t0 = t_of(i0)
    m0 = sky.eqj_to_hor(t0, place)
    az, alt = sky.horizontal(q.A[2] @ m0)
    out = dict(time_of_frame=sky.when_said(t0), centre_az_deg=float(az), centre_alt_deg=float(alt))
    back = np.array(ae.Rotation_HOR_EQJ(t0, place).rot)
    zc = q.A @ (np.array([0.0, 0.0, 1.0]) @ back)    # the zenith in the camera's frame
    out["zenith_from_up_deg"] = float(math.degrees(math.atan2(zc[0], -zc[1])))     # clockwise from the picture's up
    line = []
    for a in np.arange(0.0, 360.0, 0.25):
        xyz = sky.hor_vector(a, 0.0) @ back
        z, front = q.pixel(xyz[None])
        if front[0] and -0.5 <= z[0].real <= q.W - 0.5 and -0.5 <= z[0].imag <= q.H - 0.5:
            line.append([round(float(z[0].real), 1), round(float(z[0].imag), 1)])
    out["horizon_px"] = line
    D = F.dets[i0]
    bodies = []
    for name in ("Moon",) + sky.PLANETS:
        b = sky.body(name, t0, place)
        xyz = sky.unit(np.array([b["ra_j2000_deg"]]), np.array([b["dec_j2000_deg"]]))
        z, front = q.pixel(xyz)
        if not front[0] or not (0 <= z[0].real < q.W and 0 <= z[0].imag < q.H):
            continue
        e = dict(body=name, mag=b["mag"], x=float(z[0].real), y=float(z[0].imag), alt_deg=b["alt_deg"])
        if len(D):
            dd = np.abs(D[:, 0] + 1j * D[:, 1] - z[0])
            j = int(np.argmin(dd))
            tol = max(ps.FOLLOW_TOL, 3 * got["rms_px"][i0])
            if dd[j] <= tol:
                sep = float(dd[j]) / q.f * 180 / math.pi
                _, hor, _, vmag = sky.stars_up(t0, place, vmax=-99, hor_out=True)
                bright = hor[vmag <= b["mag"]]
                p_, how = sky.chance(np.vstack([bright, sky.hor_vector(b["az_deg"], b["alt_deg"])[None]]), max(sep, 1e-3))
                e.update(point_px=[float(D[j, 0]), float(D[j, 1])], miss_px=float(dd[j]), sep_deg=sep, chance=p_,
                         chance_from=how)
        bodies.append(e)
    out["bodies_in_picture"] = bodies
    path = got.get("object_path")
    if path:
        ks, xyz = path
        azs, alts = [], []
        for i, v in zip(ks, xyz):
            a, h = sky.horizontal(v @ sky.eqj_to_hor(t_of(i), place))
            azs.append(float(a))
            alts.append(float(h))
        out["object_az_deg"] = [azs[0], azs[-1]]
        out["object_alt_deg"] = [alts[0], alts[-1]]
        span = float(F.ts[ks[-1]] - F.ts[ks[0]])
        if span > 0:
            rate, heading = sky._motion(azs[0], alts[0], azs[-1], alts[-1], span)
            out.update(object_rate_against_horizon_deg_s=rate, object_heading_deg=heading)
        mid = len(ks) // 2
        sl = sky.sunlit(t_of(ks[mid]), place, azs[mid], alts[mid])
        out["object_sunlit"] = dict(state=sl["state"], least_height_km=sl["least_height_km"], twilight=sl["twilight"],
                                    frame=F.ns[ks[mid]])
        got["object_hor"] = (ks, azs, alts)
    return out


# ---- words -----------------------------------------------------------------------------------------------------
def _n(x):
    """A number for a sentence: two significant figures, a thousands separator, no trailing '.0'."""
    if x is None:
        return "?"
    v = float(f"{x:.2g}")
    return f"{v:,.0f}" if abs(v) >= 10 else f"{v:g}"


def _px_s(x):
    """A rate in pixels a second for a sentence: "1 pixel a second", "2.1 pixels a second"."""
    v = _n(x)
    return f"{v} pixel{'' if v == '1' else 's'} a second"


def _points(n, other=""):
    return f"{n} {other}point{'' if n == 1 else 's'} of light"


def _stars(n):
    return f"{n} star" + ("" if n == 1 else "s")


def said_result(f):
    """The lines a case report prints of the stage, made from its fields, in the package's plain words (sciencespeak):
    one finding a sentence, the verdict first."""
    res = {}
    n_f = f["tracks_followed"]
    if f["stars_median_px_s"] is not None:
        res["the stars"] = (f"About {f['points_median']:.0f} points of light were found on each frame. {n_f} of them were "
                            f"followed for {CONTROL_S:g} seconds or more. Against each other they drift about "
                            f"{_px_s(f['stars_median_px_s'])}, typically.")
    else:
        res["the stars"] = (f"About {f['points_median']:.0f} points of light were found on each frame. None was followed "
                            f"for {CONTROL_S:g} seconds or more.")
    p = f.get("plate")
    if p and p.get("solved"):
        names = [m["name"] for m in p["matched"] if not m["name"].startswith("HR ")][:3]
        res["the sky"] = (f"The stars were identified: {p['n_matched']} of them on one frame"
                          + (f", among them {_and(names)}" if names else "") + f". The picture spans {_n(p['fov_deg'])} by "
                          f"{_n(p['fov_h_deg'])} degrees, about {_n(p['k_px_per_deg'])} pixels a degree.")
        sk = p.get("sky") or {}
        for b in sk.get("bodies_in_picture", []):
            if b.get("miss_px") is not None:
                res["the sky"] += (f" A point of light sits at {b['body']}'s place, {_n(b['miss_px'])} pixels from it. A "
                                   f"body that bright lies that close to {_pct(b['chance'])} of random directions in the sky.")
        sl = sk.get("object_sunlit")
        if sl and sl["state"] == "lit":
            res["the sky"] += (f" On the object's line of sight, sunlight starts {_n(sl['least_height_km'])} km up: a "
                               "satellite lit by the Sun would be higher than that.")
    elif p is not None:
        res["the sky"] = "The stars could not be identified, so the picture's scale is not known from them."
    o = f.get("object")
    v = f.get("verdict")
    if o and o.get("rate_px_s") is not None and v != "NO POWER":
        rate = f"about {_px_s(o['rate_px_s'])}, give or take {_n(o['err_px_s'])}"
        if o.get("rate_deg_s") is not None:
            rate += f" ({_n(o['rate_deg_s'])} degrees a second, give or take {_n(o['err_deg_s'])})"
        n, fast = o["controls"], int(round((o["share_as_fast"] or 0) * o["controls"]))
        same = f"{'None' if not fast else fast} of the {_stars(n)} measured over the same frames moved as fast."
        if v == "MOVES":
            L = [f"It moves against the stars: {rate}, over {o['span_s']:.1f} seconds.", same,
                 f"Its rate is {o['rate_px_s'] / o['err_px_s']:.0f} times its own error."]
        elif v == "HOLDS STILL":
            L = [f"It holds still with the stars, to within {_px_s(max(o['wander_px_s'], o['rate_px_s']))}.",
                 f"It moved about {_px_s(o['asked_px_s'])} in the picture, so that motion was the camera's."]
        else:
            why = o.get("reason")
            L = [f"The stars cannot tell whether it moves. Against them it moves {rate}, over {o['span_s']:.1f} seconds."]
            if why == "few":
                L.append(f"It is faster than all {_stars(n)}, but 19 are needed to say so at 1 in 20.")
            elif why == "as fast":
                L.append(f"That is more than the stars' own wander, about {_px_s(o['wander_px_s'])}.")
                L.append(same)
            elif why == "wander":
                L.append(f"The stars themselves wander about {_px_s(o['wander_px_s'])}, as much as it "
                         "moved in the picture.")
            else:
                L.append("Its own error is too large to tell.")
        res["against the stars"] = " ".join(L)
        po = (f.get("plate") or {}).get("object") or {}
        if po.get("rate_deg_s") is not None:
            res["against the stars"] += (f" On the sky that is {_n(po['rate_deg_s'])} degrees a second, toward the "
                                         f"{_heading_words(po['heading_deg'])}.")
    elif v == "NO POWER" or (f.get("finding") and f.get("no_power_said")):
        res["against the stars"] = f"The stars cannot test it: {f['finding']}."
    elif f.get("finding"):
        res["against the stars"] = f"{f['finding'][0].upper()}{f['finding'][1:]}."
    return res


def _pct(p):
    return "?" if p is None else (f"{p * 100:.2g} %" if p >= 0.0001 else "under 0.01 %")


def _and(words):
    words = list(words)
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + (", and " if len(words) > 2 else " and ") + words[-1]


def _heading_words(pa):
    """A direction on the sky (degrees from north through east) in words: north, northeast, ..."""
    return ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")[int(((pa + 22.5) % 360) // 45)]


def said(f):
    """What `mcdonald stars` prints, from the fields."""
    L = [f"frames {f['frames'][0]}-{f['frames'][1]}: {f['points_median']:.0f} points a frame (median), "
         f"{f['frames_fitted']} of {f['frames_total']} frames fitted onto the star map "
         f"({f['stars_fitted_median']:.0f} stars a frame, typical miss "
         + (f"{f['miss_median_px']:.2f} px)" if f["miss_median_px"] is not None else "none)")]
    if f["segments"] > 1:
        L.append(f"  the field breaks into {f['segments']} parts that share no stars: each is measured on its own")
    lt = f["lens_test"] or {}
    if lt:
        L.append(f"  the lens's radial term: k1 {lt['k1']:+.4f}, the misfit down by {lt['chi2_drop']:.1f} "
                 + ("(kept)" if lt["kept"] else f"(not kept: {lt['why']})"))
    tf = f.get("turn_fit") or {}                       # AM26 (method section 144); a stage from before has none
    if tf.get("f_px"):
        L.append(f"  the camera's turn on the sphere over {tf['turn_deg']:.0f} degrees: f {tf['f_px']:.1f} px a radian "
                 f"({tf['fov_deg']:.1f} degrees across), "
                 + (f"to within {tf['f_err_rel']:.2%}" if tf.get("f_err_rel") is not None else "its error not measured")
                 + ", the misfit down by "
                 f"{tf['chi2_drop']:.0f}; under it the lens's term k1 {tf['k1']:+.4f} "
                 + ("(used in place of the shift, turn and zoom; its f is said, not used as k)" if tf.get("used")
                    else f"(not used: {tf['why']})"))
        ta = (f.get("plate") or {}).get("turn_against_plate")
        if ta:
            L.append(f"  its focal length over the frames placed, {ta['f_turn_px']:.1f} px a radian, against the named stars' "
                     f"{ta['f_plate_px']:.1f}: {ta['share']:+.1%}" + (f", {ta['z']:+.1f} times their errors" if ta.get("z") else ""))
    elif tf.get("why"):
        L.append(f"  the camera's turn on the sphere: not fitted, {tf['why']}")
    if f["zoom_range"] and f["turn_range_deg"]:
        L.append(f"  the picture's zoom {f['zoom_range'][0]:.3f} to {f['zoom_range'][1]:.3f} of the first frame's, "
                 f"its turn {f['turn_range_deg'][0]:+.2f} to {f['turn_range_deg'][1]:+.2f} degrees")
    elif f["zoom_range"]:
        L.append(f"  the picture's zoom under the turn {f['zoom_range'][0]:.3f} to {f['zoom_range'][1]:.3f} of each part's first "
                 "frame's")
    if f["stars_median_px_s"] is not None:
        L.append(f"  {f['tracks_followed']} tracks followed {CONTROL_S:g} s or more: their drift against the rest "
                 f"{f['stars_median_px_s']:.2f} px/s at the median, {f['stars_p95_px_s']:.2f} for 19 in 20")
    o = f.get("object")
    if o:
        if o.get("rate_px_s") is not None:
            d = f", {o['rate_deg_s']:.4g} ± {o['err_deg_s']:.2g} deg/s ({f['k_from']})" if o.get("rate_deg_s") is not None else ""
            L.append(f"the object ({o['named_by']}): {o['rate_px_s']:.2f} ± {o['err_px_s']:.2f} px/s against the stars "
                     f"toward {o['direction_deg']:.0f} deg (clockwise from up){d}, over {o['span_s']:.2f} s on "
                     f"{o['frames_measured']} frames; in the picture {(o['picture_speed_px_s'] or 0):.2f} px/s")
            if o.get("bound_px_s") is not None:
                L.append(f"  against {o['controls']} stars over the same frames: {o['share_as_fast']:.0%} as fast, "
                         f"19 in 20 under {o['bound_px_s']:.2f} px/s; their own wander {o['wander_px_s']:.2f} px/s "
                         f"({WANDER:g} times their median)")
        L.append(f"{f['verdict']}: {f['finding']}")
    elif f.get("finding"):
        L.append(f["finding"])
        for c in f.get("candidates") or []:
            L.append(f"  track {c['track']}: {c['rate_px_s']:.2f} ± {c['err_px_s']:.2f} px/s, "
                     f"{c['t0']:.2f}-{c['t1']:.2f} s, near ({c['x']:.0f}, {c['y']:.0f}): --at "
                     f"{c['x']:.0f},{c['y']:.0f}@{c['frame']}")
    p = f.get("plate")
    if p is None:
        L.append("no plate solve asked (--no-plate): the rates are in pixels of the first frame's scale")
    elif not p["solved"]:
        L.append(f"plate solve: refused -- {p['why']}")
    else:
        e = p["errors"]
        L.append(f"plate solve (frame {p['frame']}): {p['n_matched']} stars matched, typical miss {p['rms_px']:.2f} px; "
                 f"k {p['k_px_per_deg']:.3f} ± {p['err_k_px_per_deg']:.3f} px/deg, the field {p['fov_deg']:.2f} x "
                 f"{p['fov_h_deg']:.2f} deg; centre RA {p['ra_deg']:.3f}, Dec {p['dec_deg']:+.3f} (J2000; ± "
                 f"{e['centre_arcmin']:.2f}'), the picture's up {p['roll_deg']:.1f} ± {e['roll_deg']:.2f} deg east of north; "
                 f"chance {p['chance']:.1g} against {p['alpha']:g} over {p['hypotheses']:,} patterns")
        lens = p["lens"]
        L.append(f"  the lens's radial term: k1 {lens['k1']:+.4f} " + ("(kept)" if lens["kept"] else f"(not kept: {lens['why']})"))
        L.append(f"  {p['frames_fitted']} of {p['frames_total']} frames placed on the sky by {p['tracks_named']} named tracks "
                 f"({p['stars_fitted_median']:.0f} stars a frame, typical miss {p['miss_median_px']:.2f} px); the camera's "
                 f"axis turned {p['turn_deg']:.2f} deg; k {p['k_range_px_per_deg'][0]:.2f} to {p['k_range_px_per_deg'][1]:.2f} px/deg")
        if len(p.get("parts") or []) > 1:
            L.append("  the field's parts that share no stars, each solved on its own: " + "; ".join(
                f"frames {q['frames'][0]}-{q['frames'][1]} " + (f"solved (frame {q['frame']}, {q['frames_fitted']} frames "
                                                                f"placed)" if q["solved"] else "not solved")
                for q in p["parts"]))
        named = ", ".join(f"{m['name']} ({m['v']:.1f})" for m in p["matched"][:8])
        L.append(f"  the brightest named: {named}")
        po = p.get("object")
        if po and po.get("rate_deg_s") is not None:
            L.append(f"the object on the sky: {po['rate_deg_s']:.4f} ± {po['err_deg_s']:.4f} (± {po['err_k_deg_s']:.4f} "
                     f"from k) deg/s toward {po['heading_deg']:.0f} "
                     f"deg from north through east, from RA {po['ra_deg'][0]:.3f}, Dec {po['dec_deg'][0]:+.3f} to RA "
                     f"{po['ra_deg'][1]:.3f}, Dec {po['dec_deg'][1]:+.3f} over {po['frames']} frames")
        sk = p.get("sky")
        if sk:
            L.append(f"  at {sk['time_of_frame']}: the picture's centre at bearing {sk['centre_az_deg']:.1f}, height "
                     f"{sk['centre_alt_deg']:.1f} deg; the zenith {sk['zenith_from_up_deg']:+.1f} deg from the picture's up; "
                     + (f"the horizon crosses the picture ({len(sk['horizon_px'])} points written)" if sk["horizon_px"]
                        else "the horizon is not in the picture"))
            for b in sk["bodies_in_picture"]:
                L.append(f"  {b['body']} (magnitude {b['mag']:.1f}) in the picture at ({b['x']:.0f}, {b['y']:.0f})"
                         + (f": a point {b['miss_px']:.1f} px from it; a body that bright that close on {b['chance']:.2g} of "
                            f"random lines of sight" if b.get("miss_px") is not None else ": no point there"))
            if sk.get("object_az_deg"):
                L.append(f"  the object from bearing {sk['object_az_deg'][0]:.2f}, height {sk['object_alt_deg'][0]:.2f} to "
                         f"bearing {sk['object_az_deg'][1]:.2f}, height {sk['object_alt_deg'][1]:.2f}"
                         + (f", {sk['object_rate_against_horizon_deg_s']:.4f} deg/s against the horizon toward "
                            f"{sk['object_heading_deg']:.0f} deg clockwise from up" if sk.get("object_rate_against_horizon_deg_s")
                            is not None else ""))
            sl = sk.get("object_sunlit")
            if sl:
                L.append(f"  sunlight on its line of sight (frame {sl['frame']}): " + (
                    f"from {sl['least_height_km']:.0f} km up (the Sun's centre; a sphere, no air)" if sl["state"] == "lit"
                    else {"daylight": "the Sun was up", "never": "none: the line stays in the Earth's shadow",
                          "ground": "the line meets the ground"}[sl["state"]]))
    return L


# ---- files -----------------------------------------------------------------------------------------------------
def write(F, obj, own, out, fields, solved=None):
    """<out>_stars_field.csv, _stars_tracks.csv, _stars_map.csv and, with an object, _stars_object.csv; where the
    stars were solved (`solved`, from `_plate`), _stars_sky.csv (each frame's pointing, and the object's place on the
    sky) and _stars_named.csv (the tracks named as catalogue stars)."""
    import csv
    files = []
    if solved:
        files += _write_sky(F, obj, out, fields, solved)
    with open(f"{out}_stars_field.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["frame", "t_s", "points", "stars_fitted", "miss_rms_px", "zoom", "turn_deg", "dx_px", "dy_px", "part"])
        o = complex(F.W / 2.0, F.H / 2.0)
        for i, n in enumerate(F.ns):
            if F.members[i] is None:
                w.writerow([n, round(float(F.ts[i]), 4), len(F.dets[i]), 0, "", "", "", "", "", ""])
                continue
            at = (o - F.c[i]) / F.q[i]                    # where the first frame's centre is in this frame
            w.writerow([n, round(float(F.ts[i]), 4), len(F.dets[i]), int(F.fit_n[i]), round(float(F.fit_rms[i]), 3),
                        round(1 / abs(F.q[i]), 5), round(-math.degrees(np.angle(F.q[i])), 4),
                        round((at - o).real, 2), round((at - o).imag, 2), int(F.seg[i])])
    files.append(f"{out}_stars_field.csv")
    with open(f"{out}_stars_tracks.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["track", "role", "pieces", "frames", "first_frame", "last_frame", "span_s", "mean_x", "mean_y",
                    "light", "rate_px_s", "err_px_s", "vx_px_s", "vy_px_s", "scatter_px"])
        cands = {c["track"] for c in fields.get("candidates") or []}
        for T in F.tracks:
            if len(T.z) < MIN_FRAMES:
                continue
            r = rate_of(F, T)
            role = ("object" if T.id in (own or ()) else "candidate" if T.id in cands else
                    "control" if r is not None and followed(F, T) else "short")
            ks = sorted(T.z)
            w.writerow([T.id, role, len(T.pieces), len(T.z), F.ns[ks[0]], F.ns[ks[-1]], round(T.span(F.ts), 3),
                        round(float(np.mean([z.real for z in T.z.values()])), 1),
                        round(float(np.mean([z.imag for z in T.z.values()])), 1),
                        round(float(np.mean(list(T.light.values()))), 1) if T.light else "",
                        *([round(r[k], 4) for k in ("rate_px_s", "err_px_s", "vx_px_s", "vy_px_s", "scatter_px")]
                          if r else [""] * 5)])
    files.append(f"{out}_stars_tracks.csv")
    with open(f"{out}_stars_map.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["x_px", "y_px", "light", "frames", "part"])
        for T in F.tracks:
            if T.id in (own or ()) or not followed(F, T):
                continue
            ws = np.array(list(T.w.values()))
            part = int(F.seg[next(iter(T.w))])
            w.writerow([round(float(np.median(ws.real)), 2), round(float(np.median(ws.imag)), 2),
                        round(float(np.median(list(T.light.values()))), 1), len(T.w), part])
    files.append(f"{out}_stars_map.csv")
    if obj is not None:
        with open(f"{out}_stars_object.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "t_s", "x_px", "y_px", "sky_x_px", "sky_y_px", "stars_fitted"])
            for i in sorted(obj.z):
                z = obj.z[i]
                s = obj.w.get(i)
                w.writerow([F.ns[i], round(float(F.ts[i]), 4), round(z.real, 2), round(z.imag, 2),
                            "" if s is None else round(s.real, 3), "" if s is None else round(s.imag, 3),
                            obj.n_fit.get(i, 0) if hasattr(obj, "n_fit") else 0])
        files.append(f"{out}_stars_object.csv")
    return files


def _write_sky(F, obj, out, fields, got):
    import csv
    from . import sky
    poses = got["poses"]
    obj_at = dict(zip(*got["object_path"])) if got.get("object_path") else {}
    hor = {i: (a, h) for i, a, h in zip(*got["object_hor"])} if got.get("object_hor") else {}
    with open(f"{out}_stars_sky.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["frame", "t_s", "ra_deg", "dec_deg", "roll_deg", "k_px_per_deg", "stars_fitted", "miss_rms_px",
                    "object_ra_deg", "object_dec_deg", "object_az_deg", "object_alt_deg"])
        for i in sorted(poses):
            q = poses[i]
            ra, dec = q.centre()
            o = obj_at.get(i)
            ora, odec = sky.radec(o) if o is not None else ("", "")
            a, h = hor.get(i, ("", ""))
            w.writerow([F.ns[i], round(float(F.ts[i]), 4), round(ra, 5), round(dec, 5), round(q.roll(), 4),
                        round(q.f * math.pi / 180, 4), got["stars_fitted"][i], round(got["rms_px"][i], 3),
                        "" if o is None else round(float(ora), 5), "" if o is None else round(float(odec), 5),
                        "" if a == "" else round(a, 4), "" if h == "" else round(h, 4)])
    c = sky.catalogue()
    row_of = {int(h): k for k, h in enumerate(c["hr"])}
    with open(f"{out}_stars_named.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["track", "hr", "name", "v", "frames", "first_frame", "last_frame"])
        tracks = {T.id: T for T in F.tracks}
        for tid, hr in sorted(got["named"].items(), key=lambda kv: c["v"][row_of[kv[1]]]):
            T = tracks[tid]
            ks = sorted(T.z)
            w.writerow([tid, hr, sky.star_name(row_of[hr]), f"{c['v'][row_of[hr]]:.2f}", len(T.z), F.ns[ks[0]], F.ns[ks[-1]]])
    return [f"{out}_stars_sky.csv", f"{out}_stars_named.csv"]


def draw(F, obj, own, path, fields):
    """The figure, in the house style: the distance each track moved against the stars from where it was first
    measured (the object in blue, every star followed CONTROL_S or longer in grey), and the picture's own zoom and turn
    against the first frame."""
    from .figures import AMBER, BLUE, MUTED, FigureSize, save, setup
    plt = setup()
    fig, (ax, ax2, ax3) = plt.subplots(3, 1, figsize=(FigureSize.NOTE, FigureSize.NOTE * 1.05), sharex=True,
                                       layout="constrained", gridspec_kw=dict(height_ratios=[1.6, 0.8, 0.8]))
    top = 1.0
    first = True
    for T in F.tracks:
        if T is obj or T.id in (own or ()) or not followed(F, T):
            continue
        ks = sorted(T.w)
        w = np.array([T.w[i] for i in ks])
        d = np.abs(w - w[:min(5, len(w))].mean())
        ax.plot(F.ts[ks], d, "-", color=MUTED, lw=0.6, alpha=0.6, label="Stars (one line each)" if first else None)
        first = False
        top = max(top, float(np.percentile(d, 99)))
    if obj is not None and obj.w:
        ks = sorted(obj.w)
        w = np.array([obj.w[i] for i in ks])
        d = np.abs(w - w[:min(5, len(w))].mean())
        ax.plot(F.ts[ks], d, ".", color=BLUE, ms=2.5, label="The object")
        top = max(top, float(d.max()))
    ax.set_ylim(0, top * 1.45)
    ax.set_ylabel("Distance against the stars (pixels)")
    ax.set_title("Against the stars")
    if ax.get_legend_handles_labels()[0]:
        ax.legend(loc="upper left")
    fitted = [i for i in range(len(F.ns)) if F.members[i] is not None]
    t = F.ts[fitted]
    ax2.plot(t, [100.0 * (1.0 / abs(F.q[i]) - 1.0) for i in fitted], "-", color=AMBER, lw=1.2)
    ax2.set_ylabel("Zoom (%)")
    ax2.set_title("The picture's zoom, against the first frame")
    ax3.plot(t, [-math.degrees(np.angle(F.q[i])) for i in fitted], "-", color=AMBER, lw=1.2)
    ax3.set_ylabel("Turn (degrees)")
    ax3.set_title("The picture's turn, against the first frame")
    ax3.set_xlabel("Time in the video (s)")
    ax3.set_xlim(F.ts[0], F.ts[-1])
    save(fig, path, dpi=200, quiet=True)
    plt.close(fig)
    return str(path)


# ---- CLI -------------------------------------------------------------------------------------------------------
def main():
    import argparse
    from . import clip as vclip
    from . import forensics as vf
    from . import kinematics as kin
    from .progress import to_stderr
    from .report import emit, inputs_of, said_to_stderr
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    who = ap.add_mutually_exclusive_group()
    who.add_argument("--track", help="CSV with frame and x/y columns: the object (mcdonald's autotrack CSV)")
    who.add_argument("--at", metavar="X,Y@FRAME", help="the object as a place: the point of light nearest pixel (X, Y) "
                                                       "on frame FRAME, followed as the stars are")
    ap.add_argument("--n0", type=int)
    ap.add_argument("--n1", type=int)
    sc = ap.add_mutually_exclusive_group()
    sc.add_argument("--fov", type=float, help="the field of view across the picture, degrees: the rates also in degrees "
                                              "a second (an assumption, and said to be one)")
    sc.add_argument("--graticule", type=float, help="pixels for each degree, read from the camera's angle marks")
    ap.add_argument("--asked", type=float, metavar="PX_PER_S",
                    help="the motion asked about, pixels a second: the stars must be steadier than this to say it holds "
                         "still (default: how fast the object moved in the picture)")
    ap.add_argument("--no-plate", action="store_true", help="do not identify the stars (the plate solve)")
    ap.add_argument("--time", help="when the video's first frame was taken, in UTC (YYYY-MM-DDTHH:MM:SSZ): with --place, "
                                   "where the field and the object were in bearing and height, and the Moon and planets")
    ap.add_argument("--place", metavar="LAT,LON[,HEIGHT_M]", help="where it was filmed (degrees north and east, metres)")
    ap.add_argument("--mask", action="append", default=[], metavar="X,Y,W,H",
                    help="leave a part of the picture out (a caption, a logo, a lit window); give it more than once")
    ap.add_argument("--workdir")
    ap.add_argument("--out", metavar="DIR", help="case directory for results (default: ./<tag>, or $MCDONALD_CASES/<tag>)")
    ap.add_argument("--json", action="store_true", help="print the measurement as JSON on stdout")
    args = ap.parse_args()
    try:
        at = parse_at(args.at) if args.at else None
        from . import sky as _sky
        when = _sky.parse_time(args.time) if args.time else None
        place = _sky.parse_place(args.place) if args.place else None
        masks = [tuple(int(float(v)) for v in m.split(",")) for m in args.mask]
        if any(len(m) != 4 for m in masks):
            raise ValueError("--mask X,Y,W,H: four numbers")
    except ValueError as e:
        ap.error(str(e))
    with said_to_stderr(args.json) as lines:
        video, tag, _ = vf.resolve(args.video)
        track = vf.read_track(args.track) if args.track else None
        probe = vclip.Clip(video, args.workdir, extract=False)
        n0, n1 = args.n0, args.n1
        if track and n0 is None and n1 is None:
            from .stages import around
            n0, n1 = around(list(track), probe, seconds=CONTROL_S)
        clip = vclip.Clip(video, args.workdir, n0, n1)
        out = vf.out_prefix(args.out, tag, vf.named(n0, n1, clip))
        mask = None
        if masks:
            mask = np.zeros((clip.H, clip.W), bool)
            for x, y, w, h in masks:
                mask[max(0, y):y + h, max(0, x):x + w] = True
        k = k_from = None
        if args.graticule:
            k, k_from = kin.AngularScale.from_graticule(args.graticule).k, f"{args.graticule:g} px per degree, read"
        elif args.fov:
            k, k_from = kin.AngularScale.from_fov(clip.W, args.fov).k, f"an ASSUMED field of view of {args.fov:g} deg"
        print(f"{video.name}: {clip.W}x{clip.H}, {clip.fps:.3f} fps, frames {clip.n0}-{clip.n1}")
        found = measure(clip, track=track, at=at, mask=mask, k=k, k_from=k_from, asked=args.asked, out=out,
                        progress=to_stderr(), plate=not args.no_plate, when=when, place=place)
        print("\n".join(said(found.fields)))
        for n in found.notes:
            print(n)
        for f in found.files:
            print(f"wrote {f}")
        for w in found.no_power:
            print(f"no power: {w[1]}")
    code = vclip.EXIT_NOTHING if found.no_power else 0
    if args.json:
        emit(found.envelope("stars", inputs_of(args), clip, said=lines, exit_code=code,
                            error=None if not code else found.no_power[0][1]))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
