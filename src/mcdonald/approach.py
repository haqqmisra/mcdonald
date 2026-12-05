"""An approach's time to contact from the object's own picture on each frame (method section 145; IDEAS TC1-TC9).

A template link (`autolink.follow_by_template`, method sections 108-109) gives each frame a box and a scale, and the
camera stage's check (`camera.template_check`, method section 120) says whether that scale is the camera's zoom or the
object's own growth. Where it is the object's own, its time to contact, tau = R / |dR/dt|, is the size over its rate of
growth (`kinematics.tau_of`, method section 33). The link's box is a poor size to read it from (method section 145):
its template carries a margin of sky a quarter of the object's size on every side, which does not grow as the object
does, and it is refreshed from confident matches, so its scale drifts toward the recent frames'. On drawn approaches
its tau was off by up to a third, with an error two to five times too small.

Here the object's own picture at one frame of the track, weighted to the object (each pixel by how far it stands out of
the sky round it, so the sky behind it counts for nothing), is held fixed and matched on every tracked frame over a range
of scales about the link's own (`scale_at`): the best scale is the object's size on that frame over the reference's.
Its radius on each frame is the reference outline's (`autolink.object_box`) times that scale."""
import math

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy import ndimage

from . import autolink, kinematics as kin

SPAN = 0.15        # the scales searched about the link's own on each frame, each side, in ln (x0.86 to x1.16)
STEPS = 31         # the scales searched, evenly in ln: 1 % apart; the best refined between its neighbours by a parabola
SHIFT = 2          # the picture may sit this many of the template's grid steps off the track's point each way
REF_AT = (0.08, 0.5, 0.93)   # the reference frames' places along the track, as a template link's marks usually sit
BLOCK = 6          # frames: the blocks the error's bootstrap moves whole, as the sizes' misses run on from frame to frame
BOOT = 200         # bootstrap draws for the error


def reference(g, xy, dark=None):
    """(template, weights, q, box) of the object at xy on frame g, or None where it has no outline there
    (`autolink.object_box`): the frame on the outline's box grown by autolink.TEMPLATE_PAD each side (the link's own
    template, `autolink._template_of`), and each pixel's weight, how far it stands out of the sky (the margin's median)
    over the object's 95th percentile, clipped to 0..1 and spread by one step at half weight so the outline's edge counts."""
    box, _ = autolink.object_box(g, xy, dark)
    if box is None:
        return None
    T, q = autolink._template_of(g, box)
    th, tw = T.shape
    pad = autolink.TEMPLATE_PAD / (1 + 2 * autolink.TEMPLATE_PAD)
    yy, xx = np.mgrid[0:th, 0:tw]
    inner = (np.abs(xx - (tw - 1) / 2) <= (0.5 - pad) * tw) & (np.abs(yy - (th - 1) / 2) <= (0.5 - pad) * th)
    sky = float(np.median(T[~inner])) if (~inner).sum() >= 8 else float(np.median(T))
    c = (-1.0 if box["dark"] else 1.0) * (T - sky)
    top = float(np.percentile(c[inner], 95)) if inner.any() else float(c.max())
    w = np.clip(c / max(top, 1e-6), 0.0, 1.0)
    w = np.maximum(w, 0.5 * ndimage.grey_dilation(w, size=3))
    return T, w, q, box


def _scores(T, w, win):
    """The weighted correlation (Pearson's, weights w) of T with every placement of T inside win."""
    th, tw = T.shape
    V = sliding_window_view(win, (th, tw))
    sw = w.sum()
    Tm = (w * T).sum() / sw
    Td = w * (T - Tm)
    sTT = float((Td * (T - Tm)).sum())
    Sb = np.einsum("ijkl,kl->ij", V, w)
    Sbb = np.einsum("ijkl,kl->ij", V * V, w)
    STb = np.einsum("ijkl,kl->ij", V, Td)
    return STb / np.sqrt(np.maximum(sTT * (Sbb - Sb * Sb / sw), 1e-12))


def scale_at(g, ref, xy, s0):
    """(scale, score, at_edge): the scale over the reference's at which frame g round xy best matches the reference's
    picture, searched over s0 exp(+-SPAN) in STEPS and SHIFT grid steps each way, refined by a parabola in ln scale;
    at_edge where the best is the search's first or last scale (the size left the range searched)."""
    T, w, q, _ = ref
    th, tw = T.shape
    ss = s0 * np.exp(np.linspace(-SPAN, SPAN, STEPS))
    sc = np.array([float(_scores(T, w, autolink._sample(g, xy[0], xy[1], tw + 2 * SHIFT, th + 2 * SHIFT, s * q)).max())
                   for s in ss])
    i = int(np.argmax(sc))
    s = float(ss[i])
    if 0 < i < STEPS - 1:
        a, b, c = sc[i - 1], sc[i], sc[i + 1]
        den = a - 2 * b + c
        if den < 0:
            s = float(math.exp(math.log(ss[i]) + float(np.clip(0.5 * (a - c) / den, -0.5, 0.5)) * (2 * SPAN / (STEPS - 1))))
    return s, float(sc[i]), i in (0, STEPS - 1)


def own_sizes(clip, track, tpl, frames, dark=None):
    """The object's radius on each frame from its own picture: dict(size ({frame: px; NaN where the best scale was the
    search's edge}), score ({frame: the match's correlation}), refs (the reference frames), r0 (the first reference's
    outline radius, half the geometric mean of its box's sides), tie ({reference: its scale over the first's}), edge
    (frames at the search's edge), why (None, or why there is none)).

    The references are taken at REF_AT along the track (each the first frame from there on, or else back, where the
    outline is taken: `reference`), as the marks of a template link usually sit. Each frame is matched against its
    nearest reference's picture, its scale over that reference's tied to the first reference by the first's picture
    matched on the reference's own frame. `tpl` is `autolink.template_of`'s {frame: (w, h, scale, scale_err)}: its
    scale over the reference's is where each frame's search starts."""
    fr = [n for n in frames if n in track and n in tpl]
    none = dict(size={}, score={}, refs=[], r0=None, tie={}, edge=0)
    if len(fr) < 2:
        return dict(none, why="it was tracked on under two frames with a box")
    refs = {}
    for at in REF_AT:
        k = int(round(at * (len(fr) - 1)))
        for m in fr[k:] + fr[:k][::-1]:
            if m in refs:
                break
            got = reference(clip.grey(m), track[m], dark)
            if got is not None:
                refs[m] = got
                break
    if not refs:
        return dict(none, why="its outline stood out of the sky round it on none of its frames")
    ms = sorted(refs)
    m0 = ms[0]
    r0 = math.sqrt(refs[m0][3]["w"] * refs[m0][3]["h"]) / 2.0
    tie = {m0: 1.0}
    for m in ms[1:]:
        tie[m] = scale_at(clip.grey(m), refs[m0], track[m], tpl[m][2] / tpl[m0][2])[0]
    size, score, edge = {}, {}, 0
    for n in fr:
        m = min(ms, key=lambda mm: abs(mm - n))
        s, q, at_edge = scale_at(clip.grey(n), refs[m], track[n], tpl[n][2] / tpl[m][2])
        score[n] = q
        size[n] = float("nan") if at_edge else r0 * s * tie[m]      # tried, nothing read (`kinematics.tau_of`)
        edge += int(at_edge)
    return dict(size=size, score=score, refs=ms, r0=float(r0), tie={int(m): float(v) for m, v in tie.items()}, edge=edge,
                why=None)


def axes(g, xy, dark=None):
    """The longer axis over the shorter of the object's outline at xy on frame g, from its second moments, each pixel
    weighted by how far it stands out of the sky; None where it has no outline (`autolink.object_box`). The outline is
    object_box's: the connected region standing out by autolink.TEMPLATE_HALF of its strongest point's contrast over the
    sky, here the median of object_box's square less the outline's box grown by 3 px. An approach scales the outline's
    width and height alike, so this holds along it; a body that turns or changes its shape changes it."""
    box, _ = autolink.object_box(g, xy, dark)
    if box is None:
        return None
    H, W = g.shape
    x, y, half = int(round(xy[0])), int(round(xy[1])), int(box["half"])
    x0, x1, y0, y1 = max(min(x - half, box["x0"] - 3), 0), min(max(x + half + 1, box["x1"] + 4), W), \
        max(min(y - half, box["y0"] - 3), 0), min(max(y + half + 1, box["y1"] + 4), H)
    m = 4
    X0, Y0 = max(x0 - m, 0), max(y0 - m, 0)
    win = ndimage.gaussian_filter(np.asarray(g[Y0:min(y1 + m, H), X0:min(x1 + m, W)], np.float64), 1.0)
    win = win[y0 - Y0:y0 - Y0 + (y1 - y0), x0 - X0:x0 - X0 + (x1 - x0)]
    bx0, bx1, by0, by1 = box["x0"] - x0, box["x1"] - x0, box["y0"] - y0, box["y1"] - y0
    out = np.ones(win.shape, bool)
    out[max(by0 - 3, 0):by1 + 4, max(bx0 - 3, 0):bx1 + 4] = False
    bg = float(np.median(win[out])) if out.sum() >= 16 else float(np.median(win))
    c = (-1.0 if box["dark"] else 1.0) * (win - bg)
    sub = c[by0:by1 + 1, bx0:bx1 + 1]
    k = int(np.argmax(sub))
    py, px = by0 + k // sub.shape[1], bx0 + k % sub.shape[1]
    if c[py, px] <= 0:
        return None
    lab, _ = ndimage.label(c >= autolink.TEMPLATE_HALF * c[py, px])
    yy, xx = np.nonzero(lab == lab[py, px])
    w = c[yy, xx]
    w = w / w.sum()
    mx, my = float((xx * w).sum()), float((yy * w).sum())
    sxx, syy, sxy = float((w * (xx - mx) ** 2).sum()), float((w * (yy - my) ** 2).sum()), float((w * (xx - mx) * (yy - my)).sum())
    tr, det = sxx + syy, max(sxx * syy - sxy * sxy, 0.0)
    disc = max(tr * tr / 4 - det, 0.0) ** 0.5
    return float(((tr / 2 + disc) / max(tr / 2 - disc, 1e-9)) ** 0.5)


def block_err(t, s, fit, seed=0):
    """tau's error (16-84 % half-width) from a moving-block bootstrap of the looming fit's misses, BLOCK frames a block:
    a size read off a picture misses by much the same on neighbouring frames, which a bootstrap of single frames does
    not see, and so draws an error several times too small (method section 145). None where under 20 draws fit."""
    t, s = np.asarray(t, float), np.asarray(s, float)
    g = 1.0 / (fit["t_z"] - t)
    c = float(fit["offset"])
    a = float(g @ (s - c) / (g @ g))
    model = a * g + c
    r = s - model
    n = len(r)
    rng = np.random.default_rng(seed)
    nb = int(math.ceil(n / BLOCK))
    tz = []
    for _ in range(BOOT):
        starts = rng.integers(0, max(n - BLOCK + 1, 1), nb)
        got = kin.looming_fit(t, model + np.concatenate([r[k:k + BLOCK] for k in starts])[:n], boot=0)
        if got:
            tz.append(got["t_z"])
    if len(tz) < 20:
        return None
    return float((np.percentile(tz, 84) - np.percentile(tz, 16)) / 2)


def kept(t, size):
    """(t, size, idx) as `kinematics.tau_of` keeps them: the sizes read, less those kinematics.TAU_ODD of their MADs (and
    1.5 px) off their running median of nine; idx, their places in the lists given."""
    t, sz = np.asarray(t, float), np.array([np.nan if v is None else float(v) for v in size])
    idx = np.flatnonzero(np.isfinite(t) & np.isfinite(sz) & (sz > 0))
    keep = np.ones(len(idx), bool)
    if len(idx) >= 5:
        med = ndimage.median_filter(sz[idx], size=9, mode="mirror")
        dev = np.abs(sz[idx] - med)
        keep = ~(dev > max(kin.TAU_ODD * 1.4826 * float(np.median(dev)), 1.5))
    return t[idx[keep]], sz[idx[keep]], idx[keep]


def tau_own(clip, track, tpl, frames, dark=None):
    """tau from the object's own picture on each frame (`own_sizes`), through `kinematics.tau_of` (its gates as they
    stand, with no cap on the size: that cap is for flicker's reach). A tau it reads is then held to two more tests
    (method section 145): its error is the larger of the fit's bootstrap and a moving-block one (`block_err`), and a tau
    whose error is then over kinematics.TAU_REL of it is not placed; and the outline's shape must hold along the track
    (`axes`: the trend of its log axis ratio under kinematics.TAU_Z of its sigmas, `kinematics._trend`), as an approach's
    does and a turning body's does not. Returns tau_of's dict, with `own` (own_sizes's refs, r0, tie and edge, and the
    median score), `err_frames` (the single-frame bootstrap's error, kept beside) and `shape` (z, change: the axis
    ratio's trend in sigmas and its change in ln over the stretch; n, the frames it was read on) and `last_frame` (the
    frame its tau is read at, tau_of's last kept one: a steep approach's last few can be dropped as slips) for a claim."""
    from .clip import seconds
    got = own_sizes(clip, track, tpl, frames, dark)
    fr = sorted(got["size"])
    own = dict(refs=got["refs"], r0=got["r0"], tie=got["tie"], edge=got["edge"],
               score=float(np.median(list(got["score"].values()))) if got["score"] else None)
    if not fr:                                          # no size at all: tau_of takes no empty list of sizes
        out = kin.tau_of([], None, cap=None)
        out.update(why=got["why"], own=own)
        return out
    t = list(seconds(clip.fps, fr))
    sz = [got["size"][n] for n in fr]
    out = kin.tau_of(t, sz, cap=None)
    out["own"] = own
    if out["route"] != "looming":
        return out
    tt, ss, idx = kept(t, sz)
    out["last_frame"] = int(fr[idx[-1]])                 # the frame tau is read at: tau_of's last kept one
    lm = kin.looming_fit(tt, ss, boot=0)
    wide = block_err(tt, ss, lm) if lm else None
    out["err_frames"] = out["tau_err_s"]
    if wide is not None and wide > out["tau_err_s"]:
        out["tau_err_s"] = wide
    drop = dict(route=None, tau_s=None, closing=None, tau_err_s=None)
    if out["tau_err_s"] > kin.TAU_REL * abs(out["tau_s"]):
        out.update(drop, why=(f"its size changes as a straight approach draws it, but the fit cannot place when: tau "
                              f"{out['tau_s']:.1f} s ± {out['tau_err_s']:.1f}"))
        return out
    ar = [(ti, axes(clip.grey(n), track[n], dark)) for ti, n in zip(t, fr)]
    ar = [(ti, math.log(a)) for ti, a in ar if a]
    if len(ar) >= kin.TAU_MIN_POINTS:
        b, e, d = kin._trend([a for a, _ in ar], [v for _, v in ar])
        z = abs(b) / e if e > 0 else float("inf")
        out["shape"] = dict(z=float(z), change=float(d), n=len(ar))
        if z >= kin.TAU_Z:
            out.update(drop, why=(f"its size changes, but its outline's shape changes too: its long axis over its short "
                                  f"{'grew' if d > 0 else 'shrank'} {math.exp(abs(d)):.2f} times along the track. A turning "
                                  "body does that, and an approach does not"))
    return out
