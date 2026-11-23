"""A blind plate solve: which stars a picture shows, and so the camera's angular scale k, its field of view, where it
pointed and how it was turned, from the points of light alone (IDEAS F53, AM16; method sections 114 and 115). No time
and no place are needed: the answer is in right ascension and declination (J2000), from the bright-star catalogue the
package ships (`sky.catalogue`).

How (`solve`):

1. **Patterns.** The N_IMG brightest points of the picture, and every triangle of them whose sides are at least
   MIN_SIDE of the picture's diagonal. The focal length f is not known, so it is tried on a grid, F_STEP apart, from a
   field FOV_MAX degrees across the diagonal to one FOV_MIN across: at each f the points become directions (a pinhole
   camera, the principal point at the picture's centre), and each triangle's three sides become angles on the sky. Its
   shape (the two shorter sides over the longest) and its size (the longest side) are the key.
2. **The catalogue's triangles** (`index`), built once: for each field size in BANDS (degrees across), the brightest
   stars such that a circle that size holds PER_FIELD of them on average, and each of those stars with every pair of
   its NEIGHBOURS brightest neighbours within half that size. A k-d tree on (shape, size), the size weighted so that
   SHAPE_TOL and SCALE_TOL are one box.
3. **Hypotheses.** Every picture triangle at every f against every catalogue triangle in its box, gathered first so
   that their number H is known, and tried brightest first, CHUNK at a time (`_posed`): each a pose, the rotation that
   carries the three stars onto the three points (Kabsch) with f made again from the triangle's own spread, kept where
   the three land within TOL_TRI and f stays in its cell of the grid; then a cascade, the triangle's N_CHECK check stars
   placed, and the full test only where CASCADE_MIN of them land on a point (it can only refuse).
4. **The test, from a null.** Under a pose the catalogue's stars that should be in the picture (as many as the picture
   has points, PREDICT times over, the brightest first) are placed in it, and each is matched to a point within
   TOL0 + TOL_GROW times its distance from the triangle (the pose of three stars is rough far from them). The three
   stars of the triangle itself are not counted. Under no true match these are points scattered at random: each
   catalogue star finds a point within its tolerance with the chance n pi tol^2 / (W H), so the count is Poisson with
   mean lam, the sum of those. A pose is taken where P(count >= matched) <= ALPHA / H: at most ALPHA false solves a
   picture with no true one, over every hypothesis it could try (Bonferroni). And never on fewer than MIN_MATCHED:
   on the first 600 null pictures the one that came nearest (its chance times H 0.0025, 2.5 times ALPHA) was a
   mirrored field of 8 points with 3 stars beyond its triangle; of those with 4 or more, the nearest was 0.17. Of
   1,200 null pictures none solved (method section 115).
5. **The fit.** Pointing, roll and f by least squares on every star matched (soft L1, scale 1 px), the stars matched
   again within TOL_FIT (or three times the fit's own scatter), and fitted again; then the lens's radial term (as
   `stars.undistort`: k1 at the corners, over the half-diagonal) where ten stars or more are matched, kept only where
   it lowers the misfit by more than DIST_CHI2 times its own scatter and lies inside +-K1_REACH. The stated errors
   (`errors`): the centre's and the roll's from the fit's covariance; k's from it and, where no lens term was kept,
   K1_SYS times the matched stars' mean squared radius (a lens term the stars could not show moves the mean scale).

A mirrored picture (east and west swapped, as some front cameras record) does not solve: the pose is a proper rotation.
The null's measured rate on random points, on mirrored star fields and on star fields with their points shuffled, and
the stated errors against drawn truth, are in method section 115; drawn fields of the shipped catalogue at a known
centre, roll, k and lens, through H.264, in tests/test_sky.py.
"""
import math

import numpy as np
from scipy.spatial import cKDTree

from . import sky

N_IMG = 10              # the brightest points of a picture the triangles are made of
MIN_SIDE = 0.05         # a picture triangle's sides are at least this share of the picture's diagonal
FOV_MIN, FOV_MAX = 4.0, 140.0       # degrees across the picture's diagonal: the fields tried
F_STEP = 1.08           # the focal lengths tried, each this times the last
SHAPE_TOL = 0.01        # two triangles' shapes (the two shorter sides over the longest) agree within this
SCALE_TOL = 0.6 * math.log(F_STEP)  # and their sizes (the log of the longest side) within this: half a step and more
BANDS = (120.0, 60.0, 30.0, 15.0, 7.5, 3.75)   # the catalogue's triangles for fields this many degrees across
PER_FIELD = 15          # a band's stars: as many as put this many in a circle of its size, on average
NEIGHBOURS = 12         # each star's triangles: with pairs of its brightest neighbours within half the band
N_CHECK = 6             # the cascade: each triangle's brightest other neighbours, placed by its pose first, ...
CASCADE_MIN = 2         # ... and the hypothesis tested in full only where this many of them land on a point
CHUNK = 4096            # hypotheses posed at once
TOL_TRI = 3.0           # px, and 1.5 % of the triangle's longest side: the triangle's own three stars land this near
TOL0 = 2.5              # px: a predicted star is matched to a point this near, ...
TOL_GROW = 0.02         # ... and this share of its distance from the triangle's stars
PREDICT = 1.5           # predicted stars: this many times the picture's points (the brightest first)
ALPHA = 1e-3            # the stated rate: false solves a picture with no true solution, over every hypothesis tried
MIN_MATCHED = 4         # and never fewer stars matched beyond the triangle's three (from the null: method section 115)
TOL_FIT = 2.5           # px: after the fit, a star is matched within this, or three times the fit's scatter
MIN_POINTS = 5          # fewer points than this: no solve is tried
DIST_CHI2 = 10.83       # the lens's term kept where it lowers the misfit by this (a chi-squared for one term, 1 in 1,000)
K1_REACH = 0.15
K1_SYS = 0.03           # a lens term no fit could show (fewer than 10 stars, or not kept): k's error allows one this large
#                         (clip E's phone lens read -0.026 from its 49 stars; the drawn fields' -0.03 and 0.02 moved k by
#                         up to 1.7 % where 7-9 stars could not show it: method section 115)


# ---- the camera ------------------------------------------------------------------------------------------------
class Pose:
    """A camera pointed at the sky: A (3 x 3) carries a J2000 unit vector into the camera's frame (x right, y down, z
    along the axis), f the focal length in pixels (k in pixels a radian at the picture's centre), k1 the lens's radial
    term as `stars.undistort` takes it out, for a picture W x H with its principal point at the centre."""

    def __init__(self, A, f, W, H, k1=0.0):
        self.A, self.f, self.W, self.H, self.k1 = np.asarray(A, float), float(f), W, H, float(k1)

    @property
    def o(self):
        return complex(self.W / 2.0, self.H / 2.0)

    def ideal(self, xyz):
        """Pixel places (complex, the lens's term not put in) of J2000 unit vectors, and which are in front."""
        c = np.asarray(xyz, float) @ self.A.T
        front = c[..., 2] > 1e-6
        z = np.where(front, c[..., 2], 1.0)
        return self.o + self.f * (c[..., 0] / z + 1j * c[..., 1] / z), front

    def pixel(self, xyz):
        """Pixel places as the picture shows them (the lens's term put in), and which are in front."""
        u, front = self.ideal(xyz)
        return distort(u, self.k1, self.W, self.H), front

    def rays(self, z):
        """J2000 unit vectors of picture places (complex)."""
        u = undistort(np.asarray(z, complex), self.k1, self.W, self.H) - self.o
        d = np.stack([u.real / self.f, u.imag / self.f, np.ones(u.shape)], -1)
        d /= np.linalg.norm(d, axis=-1, keepdims=True)
        return d @ self.A

    def centre(self):
        """(ra, dec) of the picture's centre, degrees."""
        ra, dec = sky.radec(self.A[2])
        return float(ra), float(dec)

    def roll(self):
        """The direction of the picture's up on the sky at its centre: degrees from north through east."""
        c = self.A[2]
        up = -self.A[1]
        e = np.cross([0.0, 0.0, 1.0], c)
        if np.linalg.norm(e) < 1e-9:
            e = np.array([0.0, 1.0, 0.0])
        e /= np.linalg.norm(e)
        n = np.cross(c, e)
        return float(math.degrees(math.atan2(up @ e, up @ n)) % 360.0)

    def fov(self):
        """(across, up and down, diagonal), degrees."""
        f = self.f
        return tuple(2 * math.degrees(math.atan(s / 2.0 / f)) for s in (self.W, self.H, math.hypot(self.W, self.H)))


def undistort(z, k1, W, H):
    """As `stars.undistort`: picture places with the lens's radial term taken out."""
    from .stars import undistort as u
    return u(z, k1, W, H)


def distort(u, k1, W, H):
    """The lens's radial term put in: the z that `undistort` takes to u. Along each ray from the centre, the radius r
    with r (1 + k1 r^2 / rho^2) = |u - o| by Newton's method from |u - o| (the map rises with r for k1 >= 0, and up
    to rho / sqrt(3 |k1|) for k1 < 0: a place beyond what the lens can reach is NaN, not in the picture). A
    fixed-point loop folded stars far outside the picture back into it."""
    u = np.asarray(u, complex)
    if not k1:
        return u
    o, rho2 = complex(W / 2.0, H / 2.0), (W * W + H * H) / 4.0
    R = np.abs(u - o)
    r = R.copy()
    for _ in range(40):
        g = r * (1 + k1 * r * r / rho2) - R
        dg = 1 + 3 * k1 * r * r / rho2
        r = np.where(dg > 1e-9, r - g / np.where(dg > 1e-9, dg, 1.0), np.nan)
    ok = np.isfinite(r) & (r >= 0) & (np.abs(r * (1 + k1 * r * r / rho2) - R) < 1e-6 * (1 + R))
    if k1 < 0:
        ok &= r < math.sqrt(rho2 / (3 * abs(k1)))
    scale = np.where(R > 0, r / np.where(R > 0, R, 1.0), 1.0)
    return np.where(ok, o + (u - o) * scale, complex(np.nan, np.nan))


def kabsch(v, d):
    """The rotation A (proper) that best carries unit vectors v onto d (A @ v ~ d), least squares."""
    B = np.asarray(d, float).T @ np.asarray(v, float)
    U, _, Vt = np.linalg.svd(B)
    s = np.sign(np.linalg.det(U @ Vt)) or 1.0
    return U @ np.diag([1.0, 1.0, s]) @ Vt


def rotvec(r):
    """The rotation matrix of a rotation vector (Rodrigues)."""
    r = np.asarray(r, float)
    th = float(np.linalg.norm(r))
    if th < 1e-15:
        return np.eye(3)
    k = r / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K


# ---- the catalogue's triangles ---------------------------------------------------------------------------------
_IDX = {}


def _keys(s):
    """Triangle keys from sides (N x 3, any order): (shape a, shape b, size), sorted sides, and the sort order."""
    o = np.argsort(s, axis=1)
    ss = np.take_along_axis(s, o, 1)
    w = SHAPE_TOL / SCALE_TOL
    return np.stack([ss[:, 0] / ss[:, 2], ss[:, 1] / ss[:, 2], w * np.log(ss[:, 2])], -1), o


def index():
    """The catalogue's triangles (built once, a second or two): {tri (N x 3 star indices, each opposite the side of the
    same rank, shortest first), keys and their k-d tree, check (N x N_CHECK: each triangle's brightest other
    neighbours, -1 where it has fewer: the cascade's stars), xyz, v, and k-d trees of the brightest stars (`prefix`)}."""
    if _IDX:
        return _IDX
    cat = sky.catalogue()
    xyz = cat["xyz"]
    n_all = len(xyz)
    T, C = [], []
    for D in BANDS:
        cap = 2 * math.pi * (1 - math.cos(math.radians(D / 2.0)))
        n = min(n_all, int(round(PER_FIELD * 4 * math.pi / cap)))
        sub = xyz[:n]
        chord = 2 * math.sin(math.radians(D / 2.0) / 2.0)
        for i, nb in enumerate(cKDTree(sub).query_ball_point(sub, chord)):
            nb = np.array(sorted(j for j in nb if j != i)[:NEIGHBOURS], int)
            L = len(nb)
            if L < 2:
                continue
            a, b = np.triu_indices(L, 1)
            keep = np.ones((len(a), L), bool)
            keep[np.arange(len(a)), a] = False
            keep[np.arange(len(a)), b] = False
            cols = np.argsort(~keep, axis=1, kind="stable")[:, :N_CHECK]
            chk = np.where(np.take_along_axis(keep, cols, 1), nb[cols], -1)
            if chk.shape[1] < N_CHECK:
                chk = np.hstack([chk, -np.ones((len(a), N_CHECK - chk.shape[1]), int)])
            T.append(np.sort(np.stack([np.full(len(a), i), nb[a], nb[b]], -1), 1))
            C.append(chk)
    tri, first = np.unique(np.vstack(T), axis=0, return_index=True)
    check = np.vstack(C)[first]
    v = xyz[tri]
    s = np.stack([_ang(v[:, 1], v[:, 2]), _ang(v[:, 0], v[:, 2]), _ang(v[:, 0], v[:, 1])], -1)   # side opposite each
    keys, o = _keys(s)
    ok = np.take_along_axis(s, o, 1)[:, 0] > 0.05 * np.radians(1.0)
    sizes = sorted({min(n_all, 128 * 2 ** k) for k in range(12)})
    _IDX.update(tri=np.take_along_axis(tri, o, 1)[ok], keys=keys[ok], tree=cKDTree(keys[ok]), check=check[ok], xyz=xyz,
                v=cat["v"], n_all=n_all, prefix=[(n, cKDTree(xyz[:n])) for n in sizes])
    return _IDX


def _ang(a, b):
    """Angles between unit vectors, radians (robust for small ones)."""
    return 2 * np.arcsin(np.clip(np.linalg.norm(np.asarray(a) - np.asarray(b), axis=-1) / 2, 0, 1))


# ---- the solve -------------------------------------------------------------------------------------------------
def _poisson_tail(k, lam):
    """P(X >= k) for a Poisson count of mean lam."""
    from scipy.special import gammainc
    return 1.0 if k <= 0 else float(gammainc(k, lam))


def _rays(P, f, W, H):
    d = np.stack([(P[:, 0] - W / 2.0) / f, (P[:, 1] - H / 2.0) / f, np.ones(len(P))], -1)
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def hypotheses(P, W, H):
    """Step 1-3: every (picture triangle, catalogue triangle, f) whose keys agree, as an array of rows (i, j, k of the
    picture's points, each opposite its side of the same rank; catalogue triangle; f), brightest first."""
    idx = index()
    n = min(N_IMG, len(P))
    pts = P[:n]
    diag = math.hypot(W, H)
    comb = np.array([(a, b, c) for a in range(n) for b in range(a + 1, n) for c in range(b + 1, n)], int)
    if not len(comb):
        return np.zeros((0, 5)), 0
    zz = pts[:, 0] + 1j * pts[:, 1]
    sides_px = np.stack([np.abs(zz[comb[:, 1]] - zz[comb[:, 2]]), np.abs(zz[comb[:, 0]] - zz[comb[:, 2]]),
                         np.abs(zz[comb[:, 0]] - zz[comb[:, 1]])], -1)
    comb = comb[sides_px.min(1) >= MIN_SIDE * diag]
    if not len(comb):
        return np.zeros((0, 5)), 0
    f_lo = diag / 2.0 / math.tan(math.radians(FOV_MAX / 2.0))
    f_hi = diag / 2.0 / math.tan(math.radians(FOV_MIN / 2.0))
    fs = f_lo * F_STEP ** np.arange(int(math.ceil(math.log(f_hi / f_lo) / math.log(F_STEP))) + 1)
    rows = []
    for f in fs:
        d = _rays(pts, f, W, H)
        s = np.stack([_ang(d[comb[:, 1]], d[comb[:, 2]]), _ang(d[comb[:, 0]], d[comb[:, 2]]),
                      _ang(d[comb[:, 0]], d[comb[:, 1]])], -1)
        keys, o = _keys(s)
        hits = idx["tree"].query_ball_point(keys, SHAPE_TOL, p=np.inf)
        for r, hs in enumerate(hits):
            if hs:
                ii = comb[r][o[r]]
                for h in hs:
                    rows.append((ii[0], ii[1], ii[2], h, f))
    if not rows:
        return np.zeros((0, 5)), 0
    rows = np.array(rows, float)
    cv = idx["v"][idx["tri"][rows[:, 3].astype(int)]].sum(1)
    order = np.lexsort((cv, rows[:, :3].sum(1)))
    return rows[order], len(rows)


def _predicted(pose, n_det):
    """The catalogue's stars a pose puts in the picture: the brightest PREDICT * n_det of those inside it, as (star
    indices, their places, complex)."""
    idx = index()
    W, H = pose.W, pose.H
    m = max(10, int(round(PREDICT * n_det)))
    a, b = math.atan(W / 2.0 / pose.f), math.atan(H / 2.0 / pose.f)
    omega = 4 * math.asin(math.sin(a) * math.sin(b))          # the picture's solid angle
    tree = next((t for n, t in idx["prefix"] if n * omega / (4 * math.pi) >= 3 * m), idx["prefix"][-1][1])
    half = math.radians(pose.fov()[2] / 2.0) * 1.05
    cand = np.array(sorted(tree.query_ball_point(pose.A[2], 2 * math.sin(min(half, 1.5) / 2.0))), int)
    if not len(cand):
        return cand, np.zeros(0, complex)
    z, front = pose.pixel(idx["xyz"][cand])
    inside = front & (z.real >= 0) & (z.real < W) & (z.imag >= 0) & (z.imag < H)
    cand, z = cand[inside], z[inside]
    return cand[:m], z[:m]


def _match(zs, tols, tree, used=()):
    """Each predicted place to the nearest point within its tolerance, each point once (nearest first): {star k: point j}."""
    if not len(zs):
        return {}
    d, j = tree.query(np.stack([zs.real, zs.imag], -1), k=3)
    cand = sorted((float(d[k, m]), k, int(j[k, m])) for k in range(len(zs)) for m in range(3)
                  if np.isfinite(d[k, m]) and d[k, m] <= tols[k])
    got, taken = {}, set(used)
    for _, k, jj in cand:
        if k in got or jj in taken:
            continue
        got[k] = jj
        taken.add(jj)
    return got


def _fit(pose, stars_xyz, pts, k1=False, cov=False):
    """Least squares (soft L1, 1 px) of the pose's turn, log f and (with k1) the lens's term onto the matched pairs:
    a new Pose, the residuals (px) and the misfit (the sum of squares); with `cov`, also the parameters' covariance
    (the turn about the camera's x, y and z axes in radians, log f, and k1), s^2 (J^T J)^-1 with s^2 the misfit over
    the degrees of freedom, J the fit's own at its solution."""
    from scipy.optimize import least_squares
    z_obs = pts[:, 0] + 1j * pts[:, 1]
    A0, W, H = pose.A, pose.W, pose.H

    def model(p):
        A = rotvec(p[:3]) @ A0
        q = Pose(A, math.exp(p[3]), W, H, p[4] if k1 else 0.0)
        u, _ = q.ideal(stars_xyz)
        r = undistort(z_obs, q.k1, W, H) - u
        return q, r

    def res(p):
        _, r = model(p)
        return np.r_[r.real, r.imag]
    p0 = np.r_[0.0, 0.0, 0.0, math.log(pose.f)] if not k1 else np.r_[0.0, 0.0, 0.0, math.log(pose.f), pose.k1]
    full = (lambda p: p) if k1 else (lambda p: np.r_[p, 0.0])
    sol = least_squares(lambda p: res(full(p)), p0, loss="soft_l1", f_scale=1.0)
    q, r = model(full(sol.x))
    cost = float((np.abs(r) ** 2).sum())
    if not cov:
        return q, np.abs(r), cost
    J = sol.jac
    dof = max(1, J.shape[0] - J.shape[1])
    try:
        C = np.linalg.inv(J.T @ J) * cost / dof
    except np.linalg.LinAlgError:
        C = np.full((J.shape[1], J.shape[1]), np.nan)
    return q, np.abs(r), cost, C


def _kabsch_n(v, d):
    """`kabsch` for n triangles at once: v, d (n x 3 x 3), rows the vectors; A (n x 3 x 3) with A v_k ~ d_k."""
    B = np.einsum("nki,nkj->nij", d, v)
    U, _, Vt = np.linalg.svd(B)
    s = np.sign(np.linalg.det(U @ Vt))
    s[s == 0] = 1.0
    U = U.copy()
    U[:, :, 2] *= s[:, None]
    return U @ Vt


def _rays_n(xy, f, W, H):
    """Picture places (n x k x 2) at focal lengths f (n) as directions in the camera (n x k x 3)."""
    d = np.concatenate([(xy[..., :1] - W / 2.0) / f[:, None, None], (xy[..., 1:2] - H / 2.0) / f[:, None, None],
                        np.ones(xy.shape[:-1] + (1,))], -1)
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def _place_n(A, f, xyz, W, H):
    """Places (complex, n x k) of unit vectors xyz (n x k x 3) under poses A (n x 3 x 3), f (n), and which are in front."""
    c = np.einsum("nij,nkj->nki", A, xyz)
    front = c[..., 2] > 1e-6
    z = np.where(front, c[..., 2], 1.0)
    return complex(W / 2.0, H / 2.0) + f[:, None] * (c[..., 0] / z + 1j * c[..., 1] / z), front


def _posed(P, rows, W, H, tree):
    """Steps 3 and 4's first part for a chunk of hypotheses at once: each triangle's pose (the turn that carries its
    three stars onto its three points, Kabsch, with f made again from the triangle's own spread, three rounds; and the
    vertex order swapped too where two sides are equal within twice SHAPE_TOL), kept where its three stars land within TOL_TRI and f stays in its cell; then the cascade: the
    triangle's N_CHECK check stars placed, and the pose kept where CASCADE_MIN of those inside the picture land within
    TOL0 + TOL_GROW times their distance from the triangle of a point (or fewer than CASCADE_MIN are inside). Returns
    (row positions, picture indices n x 3 in the order used, A, f) of the poses kept, in the rows' order."""
    idx = index()
    ii0 = rows[:, :3].astype(int)
    f0 = rows[:, 4].copy()
    tri = idx["tri"][rows[:, 3].astype(int)]
    v = idx["xyz"][tri]
    xy0 = P[ii0][..., :2]
    pos, iis = [np.arange(len(rows))], [ii0]
    d = _rays_n(xy0, f0, W, H)
    s = np.stack([_ang(d[:, 1], d[:, 2]), _ang(d[:, 0], d[:, 2]), _ang(d[:, 0], d[:, 1])], -1)
    for (a, b), near in (((0, 1), s[:, 1] - s[:, 0] < 2 * SHAPE_TOL * s[:, 2]),
                         ((1, 2), s[:, 2] - s[:, 1] < 2 * SHAPE_TOL * s[:, 2])):
        k = np.flatnonzero(near)
        if len(k):
            sw = ii0[k].copy()
            sw[:, [a, b]] = sw[:, [b, a]]
            pos.append(k)
            iis.append(sw)
    pos, ii = np.concatenate(pos), np.vstack(iis)
    v, f0 = v[pos], f0[pos]
    xy = P[ii][..., :2]
    zi = xy[..., 0] + 1j * xy[..., 1]
    spread_i = np.abs(zi - zi.mean(1, keepdims=True)).sum(1)
    f = f0.copy()
    for _ in range(3):
        A = _kabsch_n(v, _rays_n(xy, f, W, H))
        zt, _ = _place_n(A, f, v, W, H)
        spread_t = np.abs(zt - zt.mean(1, keepdims=True)).sum(1)
        f = f * spread_i / np.where(spread_t > 0, spread_t, np.inf)
    A = _kabsch_n(v, _rays_n(xy, f, W, H))
    zt, front = _place_n(A, f, v, W, H)
    side = np.abs(zi[:, :, None] - zi[:, None, :]).max((1, 2))
    ok = (front.all(1) & (np.abs(zt - zi).max(1) <= TOL_TRI + 0.015 * side) & (f > 0)
          & (f >= f0 / F_STEP ** 0.75) & (f <= f0 * F_STEP ** 0.75))
    chk = idx["check"][rows[pos, 3].astype(int)]
    zc, fc = _place_n(A, f, idx["xyz"][np.maximum(chk, 0)], W, H)
    inside = (chk >= 0) & fc & (zc.real >= 0) & (zc.real < W) & (zc.imag >= 0) & (zc.imag < H)
    dist = np.abs(zc[:, :, None] - zi[:, None, :]).min(2)
    dd, _ = tree.query(np.stack([zc.real.ravel(), zc.imag.ravel()], -1))
    hit = inside & (dd.reshape(zc.shape) <= TOL0 + TOL_GROW * dist)
    ok &= (hit.sum(1) >= CASCADE_MIN) | (inside.sum(1) < CASCADE_MIN)
    k = np.flatnonzero(ok)
    k = k[np.lexsort((k, pos[k]))]                   # back in the rows' order, the sorted vertex order first
    return pos[k], ii[k], A[k], f[k]


def solve(P, W, H, budget=None, alpha=ALPHA):
    """The blind solve of one picture's points P (N x 3 or more: x, y, light; the brightest first) on a W x H picture.
    Returns a dict: `solved`, and where solved the pose (`Pose` in `pose`), k (px/deg and px/rad), the field of view,
    the centre's RA/Dec (J2000), the roll, every star matched (point index, HR, name, V, place, miss), the misfit, the
    hypotheses tried and their number H, the chance of the match; where not, `why`. `budget` caps the hypotheses tried
    (for tests; the rate is then for the budget); `alpha` is the false-solve rate the picture is held to (ALPHA; a
    clip's frames tried one after another share it out, `solve_field`)."""
    P = np.asarray(P, float)
    P = P.reshape(-1, 3) if P.ndim == 1 else P
    out = dict(solved=False, points=int(len(P)), hypotheses=0, tried=0, tested=0, best=None, alpha=alpha)
    if len(P) < MIN_POINTS:
        out["why"] = f"too few points of light ({len(P)}): a solve needs {MIN_POINTS} or more"
        return out
    rows, H_n = hypotheses(P, W, H)
    if budget is not None:
        rows = rows[:budget]
        H_n = min(H_n, budget)
    out["hypotheses"] = H_n
    if not H_n:
        out["why"] = "no triangle of the brightest points has the shape of a triangle of catalogue stars"
        return out
    idx = index()
    z_all = P[:, 0] + 1j * P[:, 1]
    tree = cKDTree(P[:, :2])
    n_det = len(P)
    area = float(W * H)
    need_p = alpha / H_n
    best = None
    for c0 in range(0, len(rows), CHUNK):
        chunk = rows[c0:c0 + CHUNK]
        pos, iis, As, fs = _posed(P, chunk, W, H, tree)
        out["tried"] = c0 + len(chunk)
        for r_, ii, A, f in zip(pos, iis, As, fs):
            out["tested"] += 1
            tri = idx["tri"][int(chunk[r_, 3])]
            pose = Pose(A, f, W, H)
            stars_i, zs = _predicted(pose, n_det)
            keep = ~np.isin(stars_i, tri)
            stars_i, zs = stars_i[keep], zs[keep]
            if not len(zs):
                continue
            dist = np.min(np.abs(zs[:, None] - z_all[ii][None, :]), 1)
            tols = TOL0 + TOL_GROW * dist
            got = _match(zs, tols, tree, used=ii)
            lam = float(np.minimum(1.0, (n_det - 3) * math.pi * tols ** 2 / area).sum())
            k = len(got)
            p = _poisson_tail(k, lam)
            if best is None or p < best[0]:
                best = (p, k, lam)
            if k < MIN_MATCHED or p > need_p:
                continue
            sol = _refine(pose, P, tri, ii, stars_i, got)
            if sol is None:
                continue
            sol.update(solved=True, points=int(len(P)), hypotheses=H_n, tried=c0 + int(r_) + 1, tested=out["tested"],
                       chance=p, chance_matched=k, chance_mean=lam, alpha=alpha, threshold=need_p)
            return sol
    out["best"] = None if best is None else dict(chance=best[0], matched=best[1], mean=best[2])
    out["why"] = (f"no pattern of the stars matched: {H_n:,} hypotheses tried, and the best matched "
                  f"{0 if best is None else best[1]} stars beyond its triangle where chance gives "
                  f"{0 if best is None else best[2]:.2g} (it would need a chance under {need_p:.1g})")
    return out


def _refine(pose, P, tri, ii, stars_i, got):
    """Step 5: the fit on the triangle's stars and those matched, the stars matched again, fitted again; the lens's
    term where it earns its place. The solution's dict, or None where the fit falls apart."""
    idx = index()
    z_all = P[:, 0] + 1j * P[:, 1]
    tree = cKDTree(P[:, :2])
    sidx = list(tri) + [int(stars_i[k]) for k in got]
    pidx = list(ii) + [got[k] for k in got]
    q = pose
    for _ in range(2):
        q, r, _ = _fit(q, idx["xyz"][sidx], P[pidx])
        rms = float(np.sqrt(np.mean(r ** 2)))
        st, zs = _predicted(q, len(P))
        st = np.r_[np.array(tri, int), st[~np.isin(st, tri)]]
        zs, _ = q.pixel(idx["xyz"][st])
        tol = np.full(len(st), max(TOL_FIT, 3 * rms))
        g = _match(zs, tol, tree)
        if len(g) < MIN_MATCHED + 3:
            return None
        sidx = [int(st[k]) for k in g]
        pidx = [g[k] for k in g]
    q0, r0, cost0 = _fit(q, idx["xyz"][sidx], P[pidx])
    lens = dict(k1=0.0, kept=False, chi2_drop=0.0, why="fewer than 10 stars matched")
    q = q0
    if len(sidx) >= 10:
        q1, r1, cost1 = _fit(q0, idx["xyz"][sidx], P[pidx], k1=True)
        dof = 2 * len(sidx) - 5
        drop = (cost0 - cost1) / (cost1 / dof) if cost1 > 0 else 0.0
        keep = drop > DIST_CHI2 and abs(q1.k1) < K1_REACH - 0.005
        lens = dict(k1=q1.k1, kept=bool(keep), chi2_drop=float(drop),
                    why=None if keep else ("it runs to the end of the range" if abs(q1.k1) >= K1_REACH - 0.005
                                           else "the misfit falls by less than chance would give"))
        if keep:
            q = q1
    zs, _ = q.pixel(idx["xyz"][sidx])
    miss = np.abs(zs - z_all[pidx])
    # the stated errors: the fit's own (its covariance at the solution), and for k, where no lens term was kept, the
    # change a radial term of K1_SYS would make to the mean scale over the stars matched (the fit takes it into f)
    _, _, _, C = _fit(q, idx["xyz"][sidx], P[pidx], k1=bool(lens["kept"]), cov=True)
    rho = math.hypot(q.W, q.H) / 2.0
    r2 = float(np.mean((np.abs(z_all[pidx] - q.o) / rho) ** 2))
    k_stat = float(math.sqrt(max(C[3, 3], 0.0)))
    k_lens = 0.0 if lens["kept"] else K1_SYS * r2
    errors = dict(centre_arcmin=float(math.degrees(math.sqrt(max(C[0, 0] + C[1, 1], 0.0))) * 60),
                  roll_deg=float(math.degrees(math.sqrt(max(C[2, 2], 0.0)))), k_rel_fit=k_stat, k_rel_lens=k_lens,
                  k_rel=float(math.hypot(k_stat, k_lens)))
    c = sky.catalogue()
    ra, dec = q.centre()
    fw, fh, fd = q.fov()
    matched = [dict(point=int(j), hr=int(c["hr"][s]), name=sky.star_name(s), v=float(c["v"][s]), x=float(P[j, 0]),
                    y=float(P[j, 1]), miss_px=float(m)) for s, j, m in zip(sidx, pidx, miss)]
    matched.sort(key=lambda m: m["v"])
    return dict(pose=q, k_px_per_rad=q.f, k_px_per_deg=q.f * math.pi / 180.0, fov_deg=fw, fov_h_deg=fh, fov_diag_deg=fd,
                ra_deg=ra, dec_deg=dec, roll_deg=q.roll(), lens=lens, matched=matched, n_matched=len(matched),
                rms_px=float(np.sqrt(np.mean(miss ** 2))), errors=errors,
                err_k_px_per_deg=q.f * math.pi / 180.0 * errors["k_rel"])


def public(sol):
    """A solution without its Pose: what --json and a case file hold."""
    return {k: v for k, v in sol.items() if k != "pose"}


# ---- a whole stretch of `stars`: one frame solved blind, the rest followed by the tracks --------------------------
TRIES = 5               # frames tried blind, the one with most points in each of this many stretches of a part
MAX_BLIND = 12          # and at most this many blind tries over a clip's parts
MIN_PART = 25           # frames: a part of the field shorter than this is not tried
FOLLOW_TOL = 3.0        # px (or three times the frame's own scatter): a star is taken up by a frame this near its place


def _skip_dets(F, obj, own):
    """{frame index: detection indices that are the object's}: its own point and the tracks that are it."""
    out = {}
    tracks = [T for T in F.tracks if T.id in set(own or ())] + ([obj] if obj is not None else [])
    for T in tracks:
        for i, j in T.at.items():
            out.setdefault(i, set()).add(j)
    return out


def _frame_points(F, i, skip):
    """A frame's points without the object's, brightest first: (P, their detection indices)."""
    D = F.dets[i]
    keep = [j for j in range(len(D)) if j not in skip.get(i, ())]
    order = sorted(keep, key=lambda j: -D[j, 2])
    return D[order], np.array(order, int)


def _robust_fit(pose, xyz, pts):
    """A frame's turn and f onto its identified stars (`_fit`), the stars that miss by more than FOLLOW_TOL (or four
    times the typical miss) left out, three rounds: (Pose, kept mask, rms) or None with fewer than 3."""
    keep = np.ones(len(xyz), bool)
    q, rms = pose, None
    for _ in range(3):
        if keep.sum() < 3:
            return None
        if keep.sum() >= 5:
            q, r, _ = _fit(pose, xyz[keep], pts[keep])
        else:                                         # three or four: the turn alone, f held
            d = pose.rays(pts[keep, 0] + 1j * pts[keep, 1]) @ pose.A.T        # the points' directions in the camera
            q = Pose(kabsch(xyz[keep], d), pose.f, pose.W, pose.H, pose.k1)
        zs, _ = q.pixel(xyz)
        miss = np.abs(zs - (pts[:, 0] + 1j * pts[:, 1]))
        rms = float(np.sqrt(np.mean(miss[keep] ** 2)))
        new = miss < max(FOLLOW_TOL, 4 * 1.4826 * float(np.median(miss[keep])))
        if (new == keep).all():
            break
        keep = new
    return (q, keep, rms) if keep.sum() >= 3 else None


def solve_field(F, obj=None, own=(), tries=TRIES, say=lambda *a: None):
    """The plate solve of a `stars` Field. Each part of the field that shares no stars with the others (`stars`' parts:
    a cut, a pan too fast to pair) is its own sky: the longest parts first, the frame with the most points in each of
    `tries` stretches of a part tried blind (`solve`) until one solves, at most MAX_BLIND tries in all, each held to
    ALPHA over their number (Bonferroni: the clip is held to ALPHA). The stars a solve matched name their tracks; then
    every frame of that part, outward from the solved one, is fitted onto the named stars its points belong to (turn
    and f; the lens's term the solve's), and each frame's other points near a catalogue star's place take that star's
    name for their track. The object and the tracks that are it never take a name. A dict: `solved` and why not; the
    first blind solve (`public`) and every part's (`parts`); per frame its Pose (`poses`), stars and scatter; the
    named tracks."""
    N = len(F.ns)
    skip = _skip_dets(F, obj, own)
    bad = set(own or ()) | ({obj.id} if obj is not None and obj.id >= 0 else set())
    fitted = [i for i in range(N) if F.members[i] is not None] or list(range(N))
    segs = {}
    for i in fitted:
        segs.setdefault(int(F.seg[i]), []).append(i)
    plan = []
    for sg, fr in sorted(segs.items(), key=lambda kv: -len(kv[1])):
        if len(fr) < MIN_PART:
            continue
        parts = np.array_split(np.array(fr), max(1, min(tries, len(fr))))
        cands = [int(p[np.argmax([len(F.dets[i]) for i in p])]) for p in parts if len(p)]
        cands.sort(key=lambda i: -len(F.dets[i]))
        plan.append((sg, fr, cands[:max(0, MAX_BLIND - sum(len(c) for _, _, c in plan))]))
    plan = [x for x in plan if x[2]]
    n_blind = sum(len(c) for _, _, c in plan)
    out = dict(solved=False, frames_tried=[F.ns[i] for _, _, c in plan for i in c], why=None, alpha_each=None, parts=[])
    if not n_blind:
        out["why"] = f"no part of the field is {MIN_PART} frames long"
        return out
    alpha = ALPHA / n_blind
    out["alpha_each"] = alpha
    c = sky.catalogue()
    star_of_hr = {int(h): k for k, h in enumerate(c["hr"])}
    track_at = {}
    for T in F.tracks:
        for i, j in T.at.items():
            track_at[(i, j)] = T
    named, poses, rms_of, nstar, first = {}, {}, {}, {}, None
    idx = index()
    for sg, fr, cands in plan:
        sol = None
        for i in cands:
            P, dets = _frame_points(F, i, skip)
            s = solve(P, F.W, F.H, alpha=alpha)
            say(f"plate solve, frame {F.ns[i]}: {'solved' if s['solved'] else s['why']}")
            if s["solved"]:
                sol, i0, dets0 = s, i, dets
                break
            out.setdefault("tries", []).append(dict(frame=F.ns[i], points=s["points"], why=s["why"]))
            out["why"] = s["why"]
        if sol is None:
            out["parts"].append(dict(part=sg, frames=[F.ns[fr[0]], F.ns[fr[-1]]], solved=False))
            continue
        first = first or (sol, i0)
        for m in sol["matched"]:
            T = track_at.get((i0, int(dets0[m["point"]])))
            if T is not None and T.id not in bad:
                named.setdefault(T.id, star_of_hr[m["hr"]])
        taken = set(named.values())
        poses[i0], rms_of[i0], nstar[i0] = sol["pose"], sol["rms_px"], sol["n_matched"]
        inside = set(fr)
        order = [i for i in range(i0 + 1, N) if i in inside] + [i for i in range(i0 - 1, -1, -1) if i in inside]
        for i in order:
            prev = next((poses[k] for k in sorted(poses, key=lambda k: abs(k - i)) if k in inside), None)
            if prev is None:
                continue
            got = _follow_frame(F, i, prev, named, taken, track_at, skip, bad, idx)
            if got is not None:
                poses[i], rms_of[i], nstar[i] = got
        out["parts"].append(dict(part=sg, frames=[F.ns[fr[0]], F.ns[fr[-1]]], solved=True, frame=F.ns[i0],
                                 frames_fitted=sum(1 for i in fr if i in poses), **{k: sol[k] for k in
                                 ("k_px_per_deg", "ra_deg", "dec_deg", "roll_deg", "n_matched", "rms_px", "chance")}))
    if first is None:
        out["why"] = f"no frame of the {n_blind} tried solved: " + (out["why"] or "no points")
        return out
    sol, i0 = first
    out.update(solved=True, blind=public(sol), frame=F.ns[i0], poses=poses, rms_px=rms_of, stars_fitted=nstar,
               named={tid: int(c["hr"][k]) for tid, k in named.items()}, frames_fitted=len(poses))
    return out


def _follow_frame(F, i, prev, named, taken, track_at, skip, bad, idx):
    """One frame placed on the sky by its named tracks, starting from a neighbour's pose; its other points near a
    catalogue star's place name their tracks (`named`, `taken` grow). (Pose, rms, stars kept) or None."""
    D = F.dets[i]

    def pairs():
        pr = [(j, named[T.id]) for j in range(len(D)) for T in [track_at.get((i, j))] if T is not None and T.id in named]
        return np.array([p[0] for p in pr], int), idx["xyz"][[p[1] for p in pr]] if pr else np.zeros((0, 3))
    js, xyz = pairs()
    if len(js) < 3:
        return None
    got = _robust_fit(prev, xyz, D[js])
    if got is None:
        return None
    q, keep, rms = got
    st, zs = _predicted(q, len(D))
    free = [j for j in range(len(D)) if j not in skip.get(i, ()) and track_at.get((i, j)) is not None
            and track_at[(i, j)].id not in named and track_at[(i, j)].id not in bad]
    if free and len(st):
        g = _match(zs, np.full(len(zs), max(FOLLOW_TOL, 3 * rms)), cKDTree(D[free][:, :2]))
        new = 0
        for k, jj in g.items():
            T = track_at[(i, free[jj])]
            if int(st[k]) in taken or T.id in named:
                continue
            named[T.id] = int(st[k])
            taken.add(int(st[k]))
            new += 1
        if new:
            js, xyz = pairs()
            again = _robust_fit(q, xyz, D[js])
            if again is not None:
                q, keep, rms = again
    return q, rms, int(keep.sum())


def path_rate(ts, xyz):
    """A path on the sky (unit vectors at times ts) as a straight line in time on the plane about its middle, in the
    azimuthal equidistant projection (angles from the middle kept, so that a great circle through it is a line at
    its own scale; the gnomonic one stretches by 1 / cos^2: 0.05 % on a 4.5-degree path) (`stars._line`): rate in
    degrees a second, its error, the heading (degrees from north through east), the scatter about the line
    (degrees), and the middle's (ra, dec)."""
    from .stars import _line
    xyz = np.asarray(xyz, float)
    c = xyz.mean(0)
    c /= np.linalg.norm(c)
    e = np.cross([0.0, 0.0, 1.0], c)
    e = e / np.linalg.norm(e) if np.linalg.norm(e) > 1e-9 else np.array([0.0, 1.0, 0.0])
    n = np.cross(c, e)
    a, b = xyz @ e, xyz @ n
    th = np.degrees(np.arctan2(np.hypot(a, b), xyz @ c))
    sn = np.hypot(a, b)
    sn = np.where(sn > 0, sn, 1.0)
    w = th * (a / sn) + 1j * th * (b / sn)
    ts = np.asarray(ts, float)
    got = _line(ts, w)
    if got is None:
        return None
    v, err, rms, w0 = got
    ra, dec = sky.radec(c)
    out = dict(rate_deg_s=abs(v), err_deg_s=err, heading_deg=float(math.degrees(math.atan2(v.real, v.imag)) % 360.0),
               scatter_deg=rms, ra_mid_deg=float(ra), dec_mid_deg=float(dec))
    out.update(_line_middle(ts, w, v, w0, c, e, n))
    return out


def _line_middle(ts, w, v, w0, c, e, n):
    """For the satellite match (method section 116): the line's own place at the middle time (the mean of ts, J2000;
    `ra_mid_deg` is the path's mean direction, a little off it on a long path), that time, the place's error there
    (degrees, one axis) and the heading's (degrees): each axis's slope error as `stars._line` makes it (the
    residuals' lag-one autocorrelation widening it), the place's from it by sqrt(Sxx / n), the heading's from the part
    across the motion."""
    tm = float(ts.mean())
    dt = ts - tm
    sxx = float((dt ** 2).sum())
    res = w - (w0 + v * dt)
    errs = []
    for part in (res.real, res.imag):
        s2 = float((part ** 2).sum() / max(1, len(ts) - 2))
        rho = float(np.corrcoef(part[:-1], part[1:])[0, 1]) if len(ts) > 4 and part.std() > 0 else 0.0
        rho = min(max(0.0 if not np.isfinite(rho) else rho, 0.0), 0.95)
        errs.append(math.sqrt(s2 / sxx) * math.sqrt((1 + rho) / (1 - rho)))
    ex, ey = errs
    rate = abs(v)
    across = math.sqrt((v.imag * ex) ** 2 + (v.real * ey) ** 2) / rate if rate > 0 else math.hypot(ex, ey)
    th = math.radians(abs(w0))
    d = (w0.real * e + w0.imag * n) / abs(w0) if abs(w0) > 0 else e
    xyz = math.cos(th) * c + math.sin(th) * d
    ra, dec = sky.radec(xyz)
    return dict(t_mid_s=tm, ra_at_mid_deg=float(ra), dec_at_mid_deg=float(dec),
                err_place_deg=math.hypot(ex, ey) / math.sqrt(2) * math.sqrt(sxx / len(ts)),
                err_heading_deg=math.degrees(across / rate) if rate > 0 else 180.0)
