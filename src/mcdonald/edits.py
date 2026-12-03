"""A video's pieces, before anything is measured: cuts, held pictures and title cards, slowed stretches, replays, and
annotations drawn in editing.

  mcdonald edits VIDEO [--out DIR] [--no-figure] [--json] [--fresh]

Most UAP videos that reach a person have been through an editing app: a phone's clip with a title card, the same
footage again enlarged or slowed, an arrow or a circle drawn on it. Measured as one piece, a replay's start reads as a
jump of the object and its enlargement as growth; a slowed stretch divides every rate. This reads the whole video in
one pass (`scan`: every frame, its longer side at most WORK_W pixels, with its presentation time from the file) and
says which frames are which:

- **held pictures and cards** (`holds`): one picture held HOLD_S or longer; a card is a held picture that is mostly
  plain, with strokes on it that the pictures either side do not have (title text); a blank is plain;
- **cuts** (`cuts`): the whole picture changes in one frame between two steady shots, and no pan or zoom of the frame
  before gives it; never across blank frames, where a sensor changes its field;
- **slowed stretches** (`cadence`, `slowed`): each picture shown k = 2-4 times as many frames as the video's own, read
  from the rhythm of the change (a re-encoded repeat is no exact repeat); one beside a replay or just after a card is
  an editor's, one with neither may be the camera's pictures coming slower;
- **replays**: a later stretch that shows earlier footage again, enlarged, slowed or shifted -- on a dark sky along
  the path of a bright point (`replays_by_point`: a time stretch and a scale, turn and shift fitted between two
  stretches of its path, then followed frame by frame), and in daylit footage by its pictures (`replays_by_picture`:
  each picture after a join looked for, shrunk, in the earlier ones, its time told by the camera's own wander, then
  followed picture by picture with the crop held, and judged against the same view filmed again);
- **annotations** (`annotations`): ink that stays put on the screen for ANNOT_S once while the picture under it changes
  -- a thin stroke, or a sticker of a strong colour -- often drawn on over a few frames. One drawn round a place or
  pointing at it says which object the sender means.

The pieces (`pieces`) are then the video's original footage, its cards and held pictures, its replays and its slowed
stretches, in order; `run` reads them (`guarded`, `guard`) and names the original footage where the frames it measures
cross a cut or the edge of a card, a replay or an editor's slowed stretch, or lie in one. The reading is kept per video
in the storage folder (`measure(keep=True)`, `kept`), so that `run` and this command read every frame of a video once
(`--fresh` reads them again). What it cannot find: a replay of footage from a camera that held still, a slow-down made by
blending that no replay explains, a cut across blank frames. Method: docs/method.md sections 102-103, 121-122.
"""
import hashlib
import json
import math
import os
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np
from scipy import ndimage

from .clip import chroma_of, every_frame

WORK_W = 640          # px: the scan's frames are at most this wide (area-scaled); a 1920-px clip is read at a third
THUMB = 8             # the scan's sides are whole multiples of this
THUMB_W = 100         # px: a thumbnail is about this wide whatever the clip's size (106 x 60 for a 640 x 360 scan)
BLOCK = 4             # the change from frame to frame is measured on blocks of BLOCK x BLOCK (codec noise averaged)
CHANGED_DN = 3.0      # grey levels: a pixel of the scan whose change from the frame before is this or more has changed
INK_ABOVE = 60.0      # grey levels: ink (a stroke drawn in editing) is this much brighter than the frame's median ...
INK_CHROMA = 80.0     # ... and near white, or of a colour whose channels lie this far apart
INK_HELD_DN = 8.0     # grey levels: a block of a stroke that stays put changes by less than this from frame to frame
                      # (an editor's ink by codec noise alone; a point's blur disc drifting with the hand by more)
POINT_DARK = 60.0     # grey level: a point is looked for only where the scene round it is darker than this (a night sky)
POINT_CONTRAST = 40.0  # grey levels a point stands above the scene round it, at least
POINTS = 3            # the brightest compact points kept for each frame
MAX_THUMBS = 40000    # thumbnails kept: a longer clip keeps every k-th frame's
ANNOT_S = (0.3, 5.0)  # s: how long an annotation stays on the screen
HOLD_S = 0.5          # s: a picture held this long or longer is a held picture


# ---- the scan ---------------------------------------------------------------------------
def frame_times(video):
    """Each frame's presentation time (s) from the file's own packets, in the order they are shown (sorted), with
    the first at 0; or None where ffprobe gives none. One pass over the container, no decoding."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                        "-of", "csv=p=0", str(video)], capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode:
        return None
    t = []
    for line in r.stdout.splitlines():
        v = line.strip().strip(",")
        try:
            t.append(float(v))
        except ValueError:
            return None                                   # a packet with no time: the times are not the file's
    if not t:
        return None
    t = np.sort(np.array(t, float))
    return t - t[0]


def working_size(W, H):
    """The scan's frame size: its longer side at most WORK_W, both sides whole multiples of THUMB."""
    f = min(1.0, WORK_W / max(int(W), int(H)))
    w = max(THUMB, int(W * f) // THUMB * THUMB)
    h = max(THUMB, int(round(H * f / THUMB)) * THUMB)
    return w, h


def _blocks(a, k, how="mean"):
    """`a` (2-D) in blocks of k x k: their mean, or their largest value (how="max"). As k strided slices added (or
    compared) along each side: numpy reduces a short axis slowly, and this is every frame's arithmetic."""
    h, w = a.shape[0] // k * k, a.shape[1] // k * k
    a = a[:h, :w]
    op = np.add if how == "mean" else np.maximum
    r = a[:, 0::k].astype(np.float32) if how == "mean" else a[:, 0::k].copy()
    for j in range(1, k):
        op(r, a[:, j::k], out=r)
    c = r[0::k].copy()
    for j in range(1, k):
        op(c, r[j::k], out=c)
    return c * np.float32(1.0 / (k * k)) if how == "mean" else c


class Scan:
    """What one pass over every frame of a clip gave: per frame (index i is frame i + 1) its time, level, contrast,
    change from the frame before, how plain it is, its brightest compact points, a thumbnail; and the strokes that
    stayed put on the screen (`events`, on the grid of BLOCK x BLOCK blocks). Built by `scan`; `save` and `load` keep
    it in an .npz."""

    FIELDS = ("t", "level", "contrast", "diff", "diff2", "diff3", "diff4", "changed", "plain", "strokes", "points", "dark")

    def __init__(self, **kw):
        self.__dict__.update(kw)

    @property
    def frames(self):
        return len(self.level)

    def save(self, path):
        np.savez_compressed(path, meta=json.dumps(self.meta), thumbs=self.thumbs, thumb_every=self.thumb_every,
                            events=self.events, ink_share=self.ink_share, long_held=self.long_held,
                            **{k: getattr(self, k) for k in self.FIELDS})
        return path

    @classmethod
    def load(cls, path):
        d = np.load(path, allow_pickle=False)
        kw = {k: d[k] for k in cls.FIELDS if k in d}
        meta = json.loads(str(d["meta"]))
        meta.setdefault("thumb_block", meta["w"] // d["thumbs"].shape[2])
        return cls(meta=meta, thumbs=d["thumbs"], thumb_every=int(d["thumb_every"]),
                   events=d["events"], ink_share=d["ink_share"], long_held=d["long_held"], **kw)


def scan(video, info=None, progress=None, stop=None):
    """One pass over every frame of the clip (ffmpeg, area-scaled to `working_size`): a `Scan`.

    Per frame, on the scan's grey picture g (the mean of the three channels) and its BLOCK x BLOCK block means g4:
    its level and contrast; its change from the frame before (`diff`, the mean |change| of g4, and `changed`, the share
    of g's pixels that changed by CHANGED_DN or more); how plain it is (`plain`, the share of g4 within 6 grey levels of
    its median) and how much of it is strokes far from that (`strokes`); on a dark frame its POINTS brightest compact
    points; a thumbnail (blocks of THUMB, their mean, or their brightest pixel on a dark frame, where a star would
    otherwise vanish). And the ink -- a block with a pixel INK_ABOVE grey levels above the frame's median that is near
    white or of a strong colour -- that stays put from frame to frame (its block's mean within INK_HELD_DN): each run
    of it ANNOT_S long is kept as an event (block, first frame, last frame, its colour), a longer one counted."""
    from . import forensics as vf
    info = info or vf.probe(video)
    W, H = int(info["width"]), int(info["height"])
    w, h = working_size(W, H)
    fps = float(info["fps"])
    n_est = int(info.get("frames") or 0)
    every = max(1, math.ceil(n_est / MAX_THUMBS)) if n_est else 1
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(video), "-vf", f"scale={w}:{h}:flags=area,format=rgb24",
           *every_frame(), "-f", "rawvideo", "-"]
    size = w * h * 3
    rows = {k: [] for k in ("level", "contrast", "diff", "diff2", "diff3", "diff4", "changed", "plain", "strokes", "dark")}
    kt = max(1, int(round(w / THUMB_W)))
    points, thumbs = [], []
    hb, wb = h // BLOCK, w // BLOCK
    run_start = np.full((hb, wb), -1, np.int32)
    run_sum = np.zeros((hb, wb, 3), np.float32)
    ink_count = np.zeros((hb, wb), np.int32)
    long_held = np.zeros((hb, wb), np.int32)
    events = []                                    # (block index, first frame, last frame, r, g, b) per run of held ink
    lo_run, hi_run = max(2, int(round(ANNOT_S[0] * fps))), int(round(ANNOT_S[1] * fps))
    prev = None
    older = []                                     # the last frames' block means, for the changes from further back
    n = 0
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            n += 1
            rgb = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            g = (rgb[..., 0].astype(np.float32) + rgb[..., 1] + rgb[..., 2]) * np.float32(1 / 3)
            g4 = _blocks(g, BLOCK)
            med = float(np.median(g4))
            dark = med < POINT_DARK
            rows["level"].append(float(g4.mean()))
            rows["contrast"].append(float(g4.std()))
            rows["plain"].append(float((np.abs(g4 - med) <= 6.0).mean()))
            rows["strokes"].append(float((np.abs(g4 - med) >= 60.0).mean()))
            rows["dark"].append(dark)
            if prev is None:
                rows["diff"].append(np.nan)
                rows["changed"].append(np.nan)
            else:
                rows["diff"].append(float(np.abs(g4 - prev["g4"]).mean()))
                rows["changed"].append(float(np.count_nonzero(np.abs(g - prev["g"]) >= CHANGED_DN)) / g.size)
            for k, back in (("diff2", 2), ("diff3", 3), ("diff4", 4)):   # the change from two, three and four frames
                rows[k].append(float(np.abs(g4 - older[-back]).mean()) if len(older) >= back else np.nan)   # before
            older = (older + [g4])[-4:]
            m4 = _blocks(g, BLOCK, "max") if dark else None
            if (n - 1) % every == 0:
                th = _blocks(g, kt, "max" if dark else "mean")
                thumbs.append(np.clip(np.rint(th), 0, 255).astype(np.uint8))
            points.append(_points(g, m4, med, W / w) if dark else np.full((POINTS, 4), np.nan, np.float32))
            # ink on the block grid, from every other pixel (a stroke is wider than that): bright over the frame's
            # level, and near white or of a strong colour
            s2 = rgb[::2, ::2].astype(np.float32)
            gs = (s2[..., 0] + s2[..., 1] + s2[..., 2]) * np.float32(1 / 3)
            cs = chroma_of(s2)
            ink = _blocks(((gs >= med + INK_ABOVE) & ((cs <= 0.3 * gs) | (cs >= INK_CHROMA))).astype(np.uint8),
                          BLOCK // 2, "max") > 0
            ink_count += ink
            if prev is not None:
                held = ink & prev["ink"] & (np.abs(g4 - prev["g4"]) < INK_HELD_DN)
                begin = held & (run_start < 0)
                if begin.any() or held.any():
                    c4 = _brightest(rgb, g, hb, wb)
                    run_start[begin] = n - 2                    # 0-based index of the frame before: held from there
                    run_sum[begin] = c4[begin]
                    run_sum[held] += c4[held]
                end = (run_start >= 0) & ~held
                if end.any():
                    _close(events, long_held, run_start, run_sum, end, n - 2, lo_run, hi_run, wb)
            prev = dict(g=g, g4=g4, ink=ink)
            if progress and n % 250 == 0:
                progress("Edits scan", n, n_est or None)
            if stop is not None and n % 50 == 0 and stop():
                from .progress import Stopped
                raise Stopped()
    finally:
        p.stdout.close()
        err = p.stderr.read().decode("utf-8", "replace")
        p.stderr.close()
        p.wait()
    if n == 0:
        raise RuntimeError(f"ffmpeg read no frame of {video}: {err.strip()[-300:]}")
    still = run_start >= 0
    if still.any():                                      # strokes still held at the clip's end end with it
        _close(events, long_held, run_start, run_sum, still, n - 1, lo_run, hi_run, wb)
    t = frame_times(video)
    times_from = "packets"
    if t is None or len(t) != n:
        t, times_from = np.arange(n) / fps, ("the frame rate: the file's packets " +
                                             ("have no times" if t is None else f"are {len(t)}, the frames {n}"))
    ev = np.concatenate(events) if events else np.zeros((0, 6), np.float32)
    meta = dict(video=str(video), width=W, height=H, w=w, h=h, fps=fps, fps_exact=str(info["fps"]), frames=n,
                times_from=times_from, scale=W / w, thumb_block=kt)
    return Scan(meta=meta, t=np.asarray(t, float), thumbs=np.stack(thumbs), thumb_every=every, events=ev,
                ink_share=(ink_count / n).astype(np.float32), long_held=long_held,
                points=np.array(points, np.float32), **{k: np.array(v) for k, v in rows.items()})


def _brightest(rgb, g, hb, wb):
    """Each block's colour, as its brightest pixel has it: a stroke thinner than a block keeps its own colour, not the
    sky's beside it."""
    B = BLOCK
    gb = g[:hb * B, :wb * B].reshape(hb, B, wb, B).transpose(0, 2, 1, 3).reshape(hb, wb, B * B)
    k = gb.argmax(axis=-1)
    rb = rgb[:hb * B, :wb * B].reshape(hb, B, wb, B, 3).transpose(0, 2, 1, 3, 4).reshape(hb, wb, B * B, 3)
    return np.take_along_axis(rb, k[..., None, None], axis=2)[:, :, 0, :].astype(np.float32)


def _close(events, long_held, run_start, run_sum, end, last, lo, hi, wb):
    """End the runs of held ink at the blocks `end` (their last frame `last`, 0-based): one from lo to hi frames long
    is an event, one longer is counted as held long there (an overlay's, a still scene's)."""
    ys, xs = np.nonzero(end)
    first = run_start[ys, xs]
    length = last - first + 1
    mean = run_sum[ys, xs] / np.maximum(length, 1)[:, None]
    ok = (length >= lo) & (length <= hi)
    if ok.any():
        events.append(np.c_[ys[ok] * wb + xs[ok], first[ok], np.full(int(ok.sum()), last), mean[ok]].astype(np.float32))
    np.add.at(long_held, (ys[length > hi], xs[length > hi]), 1)
    run_start[ys, xs] = -1
    run_sum[ys, xs] = 0.0


def _points(g, m4, med, scale):
    """The POINTS brightest compact points of a dark frame, as (x, y, peak over the scene round it, area of its disc)
    in the clip's pixels (NaN rows where it has fewer): the blocks brightest among their neighbours (`m4`, each
    block's brightest pixel), each refined on the scan's picture -- its brightest pixel near the block, the scene's
    level from the edge of a 31 x 31 box (its disc's area, the pixels over half its peak, is counted in it too: a
    defocused point's disc is wide), the centre of its light over 7 x 7."""
    out = np.full((POINTS, 4), np.nan, np.float32)
    peaks = (m4 == ndimage.maximum_filter(m4, 3)) & (m4 >= med + POINT_CONTRAST)
    peaks[0], peaks[-1], peaks[:, 0], peaks[:, -1] = False, False, False, False
    ys, xs = np.nonzero(peaks)
    if not len(ys):
        return out
    H, W = g.shape
    k = 0
    taken = []
    for i in np.argsort(-m4[ys, xs])[:4 * POINTS]:
        if k >= POINTS:
            break
        by, bx = int(ys[i]) * BLOCK, int(xs[i]) * BLOCK
        a, b = max(0, by - 2), max(0, bx - 2)
        win = g[a:by + BLOCK + 2, b:bx + BLOCK + 2]
        j = int(np.argmax(win))
        y, x = a + j // win.shape[1], b + j % win.shape[1]
        if any(abs(y - yy) < 9 and abs(x - xx) < 9 for yy, xx in taken):
            continue
        y0, y1, x0, x1 = max(0, y - 15), min(H, y + 16), max(0, x - 15), min(W, x + 16)
        box = g[y0:y1, x0:x1]
        bg = float(np.median(np.r_[box[0], box[-1], box[:, 0], box[:, -1]]))
        top = float(g[y, x]) - bg
        if top < POINT_CONTRAST:
            continue
        c0, c1 = max(0, y - 3), max(0, x - 3)
        sub = (g[c0:y + 4, c1:x + 4] - bg).clip(min=0)
        yy, xx = np.mgrid[c0:c0 + sub.shape[0], c1:c1 + sub.shape[1]]
        tot = float(sub.sum())
        cy, cx = float((sub * yy).sum() / tot), float((sub * xx).sum() / tot)
        area = float(((box - bg) > 0.5 * top).sum()) * scale * scale
        out[k] = ((cx + 0.5) * scale - 0.5, (cy + 0.5) * scale - 0.5, top, area)
        taken.append((y, x))
        k += 1
    return out


# ---- the picture against itself: is one frame a pan or zoom of another? ------------------------------
SCALES = np.exp(np.linspace(np.log(1 / 8), np.log(8), 49))   # the zooms tried, 1/8 to 8 times (4.4 % apart)
MIN_VIEW = 12          # thumbnail pixels: the middle looked for is at least this many on its shorter side (so a zoom of
                       # more than about 3 times between two frames cannot be tested; across a blank it is never a cut)
CORE = 0.7            # the middle of the shrunk frame that is looked for: shifts up to (1 - CORE) / 2 of the frame
DETAIL_DN = 1.5       # grey levels: a thumbnail with less detail than this (after its smooth part is taken out) is flat


def detail(th, static=None):
    """A thumbnail's detail: itself less its smooth part (a Gaussian of 3 thumbnail pixels), with the video's marks
    (`static`: an overlay, a logo, black bars, redaction boxes) filled with the picture's level first and set to 0
    after. Returns (detail, its standard deviation over the live pixels)."""
    a = th.astype(np.float32)
    if static is not None and static.any() and (~static).any():
        a = np.where(static, float(a[~static].mean()), a)     # the marks filled with the level, so their edges leave
    d = a - ndimage.gaussian_filter(a, 3.0, mode="nearest")    # no detail beside them
    if static is not None:
        d[static] = 0.0
        live = ~static
    else:
        live = np.ones(d.shape, bool)
    return d, float(d[live].std()) if live.any() else 0.0


def ncc_valid(image, template):
    """The normalised cross-correlation of `template` at every place it lies wholly inside `image` (both 2-D)."""
    from scipy.signal import fftconvolve
    T = template - template.mean()
    nT = math.sqrt(float((T * T).sum()))
    if nT <= 1e-6:
        return None
    th, tw = T.shape
    num = fftconvolve(image, T[::-1, ::-1], mode="valid")
    c1 = np.cumsum(np.cumsum(np.pad(image, ((1, 0), (1, 0))), 0), 1)
    c2 = np.cumsum(np.cumsum(np.pad(image * image, ((1, 0), (1, 0))), 0), 1)

    def box(c):
        return c[th:, tw:] - c[:-th, tw:] - c[th:, :-tw] + c[:-th, :-tw]
    s1, s2 = box(c1), box(c2)
    var = s2 - s1 * s1 / (th * tw)
    flat = var < 1e-4 * nT * nT                      # a window with under a hundredth of the template's spread: no match
    out = num / np.sqrt(np.maximum(var, 1e-4 * nT * nT)) / nT
    return np.clip(np.where(flat, 0.0, out), -1.0, 1.0)


def _shrink(a, s):
    """`a` made smaller by the factor s >= 1 (area average, by zoom)."""
    return ndimage.zoom(a, 1.0 / s, order=1, prefilter=False) if s > 1.0 else a


def best_view(a, b, scales=SCALES, core=CORE):
    """How well frame b is a pan and zoom of frame a, from their detail images: the best normalised correlation over
    `scales` (b = a enlarged s times, then shifted), with the middle `core` of the smaller view looked for anywhere in
    the larger. Returns (ncc, s, (dx, dy) of b's centre in a's thumbnail pixels)."""
    best = (-1.0, 1.0, (0.0, 0.0))
    H, W = a.shape
    for s in scales:
        big, small = (a, _shrink(b, s)) if s >= 1 else (b, _shrink(a, 1 / s))
        h, w = small.shape
        ch, cw = max(2, int(round(h * core))), max(2, int(round(w * core)))
        if ch >= big.shape[0] or cw >= big.shape[1] or min(ch, cw) < MIN_VIEW:
            continue                                # too few pixels left to tell a match from chance
        y0, x0 = (h - ch) // 2, (w - cw) // 2
        r = ncc_valid(big, small[y0:y0 + ch, x0:x0 + cw])
        if r is None:
            continue
        k = int(np.argmax(r))
        v = float(r.flat[k])
        if v > best[0]:
            py, px = divmod(k, r.shape[1])
            cy, cx = py + ch / 2 - big.shape[0] / 2, px + cw / 2 - big.shape[1] / 2
            best = (v, float(s), (float(cx), float(cy)))
    return best


# ---- reading the scan: the same picture, held pictures and cards ------------------------------------
REPEAT_X = 0.25        # a frame whose change from the frame before is under this share of its change from the frame two
                       # or three before, and under REPEAT_PEAK of the largest change within 4 frames, repeats it ...
REPEAT_PEAK = 0.25
HELD_DN = 0.025        # ... and so does one that changes by under this many grey levels (the blocks' mean |change|) and
HELD_X = 0.25          # under this share of the clip's median change: a held picture changes by codec noise alone
USUAL_S = 2.0          # s: the usual change about a frame is taken over this far either side
BLANK_SD = 2.0         # grey levels: a frame whose thumbnail varies less than this, its static pixels left out, is blank
CARD_PLAIN = 0.6       # a card is plain over this share of it at least ...
CARD_STROKES = (0.0005, 0.35)   # ... with strokes far from its level over this share of it
CARD_TEXT = 0.003      # ... over this share of its thumbnail at least, its own (a sensor's mode symbol is smaller) ...
CARD_NEW = 0.5         # ... and fewer than this share of its strokes are where the pictures either side have strokes too
STATIC_SD = 2.0        # grey levels: a thumbnail pixel that varies less than this over the clip, and lies STATIC_DN or
STATIC_DN = 20.0       # more from the clip's usual level, is the clip's own (an overlay, a logo, a black bar): left out
                       # wherever two pictures are compared
STATIC_INK = 0.8       # a block with ink on this share of the frames or more is the clip's own drawing
FIXED_SHARE = 0.3      # a point at one place of the thumbnail's grid on this share of the clip's frames is a fixed light


def usual(x, half, q=75):
    """The usual value about each sample: the q-th percentile of the values `half` either side (a missing value taken
    as the median of the rest)."""
    x = np.asarray(x, float)
    if not np.isfinite(x).any():
        return np.full(len(x), np.nan)
    x = np.where(np.isfinite(x), x, np.nanmedian(x))
    return ndimage.percentile_filter(x, q, size=2 * half + 1, mode="nearest")


def same_picture(sc):
    """Per frame (index i is frame i + 1): it shows the same picture as the frame before.

    A repeat: its change from the frame before is under REPEAT_X of its change from the frame two, three or four before
    (the picture before the repeated one: a picture shown up to four times is found whole), and under REPEAT_PEAK of the largest change within 4 frames -- so a quiet
    frame between two big changes, or a still scene's noise, is not taken for one. A held picture: its change is
    under HELD_DN grey levels and under HELD_X of the clip's median change (a card changes by codec noise alone, and
    from the frame two before as little)."""
    d = np.asarray(sc.diff, float)
    d23 = np.fmax(np.fmax(np.asarray(sc.diff2, float), np.asarray(sc.diff3, float)),
                  np.asarray(getattr(sc, "diff4", sc.diff3), float))
    x = np.where(np.isfinite(d), d, 0.0)
    peak = ndimage.maximum_filter1d(x, 9, mode="nearest")
    L = float(np.nanmedian(d)) if np.isfinite(d).any() else 0.0
    rep = (d < REPEAT_X * d23) & (d < REPEAT_PEAK * peak)
    held = (d < HELD_DN) & (d < HELD_X * L)
    same = np.isfinite(d) & (rep | held)
    same[0] = False
    return same


def blanks(sc, static=None):
    """Per frame: blank -- its thumbnail, the clip's static pixels (an overlay drawn on the blank too) left out, varies
    by under BLANK_SD grey levels (a dark frame's thumbnail keeps each block's brightest pixel, so a star or a point
    keeps it from being blank)."""
    static = static_mask(sc) if static is None else static
    live = ~static
    if not live.any():
        live = np.ones(static.shape, bool)
    sd = np.array([float(th[live].std()) for th in sc.thumbs])
    idx = np.minimum(np.rint(np.arange(sc.frames) / sc.thumb_every).astype(int), len(sd) - 1)
    return sd[idx] < BLANK_SD


def thumb_at(sc, i):
    """The thumbnail kept nearest frame index i (every `thumb_every`-th frame has one)."""
    k = int(round(i / sc.thumb_every))
    return sc.thumbs[min(max(k, 0), len(sc.thumbs) - 1)]


def static_mask(sc, sample=400):
    """The thumbnail pixels that are the clip's own marks: over an even sample of its thumbnails they vary by under
    STATIC_SD and lie STATIC_DN or more from the clip's usual level (an overlay, a logo, a black bar; a flat night sky
    is not a mark), and where ink was held longer than an annotation is or drawn on STATIC_INK of the frames or more
    (an overlay's strokes, thinner than a thumbnail's block); grown by one pixel, for the blocks a stroke only partly
    covers."""
    idx = np.unique(np.linspace(0, len(sc.thumbs) - 1, min(sample, len(sc.thumbs))).astype(int))
    st = sc.thumbs[idx].astype(np.float32)
    mu = st.mean(axis=0)
    static = (st.std(axis=0) < STATIC_SD) & (np.abs(mu - np.median(mu)) >= STATIC_DN)
    th, tw = static.shape
    drawn = (np.asarray(sc.long_held) > 0) | (np.asarray(sc.ink_share) >= STATIC_INK)
    if drawn.any():
        k = sc.meta.get("thumb_block", THUMB) / float(BLOCK)        # thumbnail pixels are k blocks wide
        ys, xs = np.nonzero(drawn)
        ty, tx = np.minimum((ys / k).astype(int), th - 1), np.minimum((xs / k).astype(int), tw - 1)
        static[ty, tx] = True
    return ndimage.binary_dilation(static, iterations=1)


def runs(flags):
    """(first, last) of each run of True."""
    f = np.r_[False, np.asarray(flags, bool), False]
    d = np.diff(f.astype(np.int8))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0] - 1))


def holds(sc, same=None, static=None):
    """The pictures held HOLD_S or longer, each a dict: frames (first, last, from 1), seconds, and what it is --
    'card' (plain over CARD_PLAIN of it, with strokes over CARD_STROKES of it that the pictures either side do not
    have where it has them: title text), 'blank' (plain, no strokes, or only the strokes the pictures either side
    have: a sensor's blank under its own overlay), or 'held' (a picture with detail, frozen)."""
    same = same_picture(sc) if same is None else same
    static = static_mask(sc) if static is None else static
    t, out = sc.t, []
    spans = []
    for a, b in runs(same):                         # the picture is shown from the frame before the first repeat
        first, last = int(a) - 1, int(b)
        if spans:
            quiet = np.all(np.asarray(sc.diff[spans[-1][1] + 1:first + 1], float) < 2 * HELD_DN)
            if first - spans[-1][1] <= HOLD_GAP + 1 and quiet and _alike(sc, spans[-1][1], first):
                spans[-1][1] = last                 # a frame or two of codec refresh inside a card: one picture
                continue
        spans.append([first, last])
    # two long holds of one picture a few frames apart are one: a slate's own flicker between them (AARO's slates)
    long_ = max(2, int(round(0.5 * HOLD_S * sc.meta["fps"])))
    near = max(2, int(round(HOLD_FLICKER_S * sc.meta["fps"])))
    merged = []
    for sp in spans:
        if sp[1] - sp[0] + 1 >= long_:
            j = next((j for j in range(len(merged) - 1, -1, -1) if merged[j][1] - merged[j][0] + 1 >= long_), None)
            if j is not None and sp[0] - merged[j][1] - 1 <= near and _alike(sc, merged[j][1], sp[0], 0.3):
                merged[j][1] = sp[1]
                del merged[j + 1:]
                continue
        merged.append(sp)
    spans = merged
    for first, last in spans:
        if t[last] - t[first] + _frame_s(sc) < HOLD_S:
            continue
        mid = (first + last) // 2
        plain = float(np.median(sc.plain[first:last + 1]))
        strokes = float(np.median(sc.strokes[first:last + 1]))
        kind = "held"
        new = None
        if plain >= CARD_PLAIN:
            kind = "blank"
            if CARD_STROKES[0] <= strokes <= CARD_STROKES[1]:
                new = _new_strokes(sc, first, last, static)
                kind = "card" if new is None or new >= 1 - CARD_NEW else "blank"
        out.append(dict(frames=[int(first) + 1, int(last) + 1], t_s=[float(t[first]), float(t[last])],
                        seconds=float(t[last] - t[first] + _frame_s(sc)), kind=kind, plain=plain, strokes=strokes,
                        new_strokes=new, mid=int(mid) + 1))
    return out


HOLD_GAP = 2           # frames: two held runs this close, of one picture, are one held picture
HOLD_SIDE_S = 0.5      # s: a card's strokes are looked for this far beyond it, either side
HOLD_FLICKER_S = 0.2   # s: two holds of one picture, each half HOLD_S or longer, this close are one held picture


def _alike(sc, i, j, tol=1.0):
    """Whether frames i and j show one picture: their thumbnails within `tol` grey levels of each other on average."""
    a, b = thumb_at(sc, i).astype(np.float32), thumb_at(sc, j).astype(np.float32)
    return float(np.abs(a - b).mean()) < tol


def _frame_s(sc):
    """A frame's usual length (s): the median step of the times."""
    d = np.diff(sc.t)
    return float(np.median(d)) if len(d) else 1.0 / sc.meta["fps"]


def _strokes_of(th, static=None):
    """A thumbnail's strokes: pixels 40 grey levels or more from its median, less the video's own marks (an overlay that
    stays on a sensor's blank) and its redaction boxes (`_boxes`), which are no title's text."""
    s = np.abs(th.astype(np.float32) - np.median(th)) >= 40.0
    s &= ~_boxes(th)
    if static is not None:
        s &= ~static
    return s


def _new_strokes(sc, first, last, static=None):
    """The share of a held picture's strokes (thumbnail pixels 40 grey levels or more from its median) that the pictures
    HOLD_SIDE_S beyond it do not have at the same place, on the side that shares the fewest (a card fades in from black,
    or out to the footage, and the pictures just next to it may carry its text); 0 where it has under CARD_TEXT of
    strokes of its own (the video's marks and redaction boxes left out); None where neither side has a picture."""
    s = _strokes_of(thumb_at(sc, (first + last) // 2), static)
    if s.sum() < CARD_TEXT * s.size:                 # a mode symbol on a sensor's blank is no title
        return 0.0
    k = max(1, int(round(HOLD_SIDE_S * sc.meta["fps"])))
    sides = [i for i in (first - k, last + k) if 0 <= i < sc.frames]
    if not sides:
        return None
    shared = min(float((s & ndimage.binary_dilation(_strokes_of(thumb_at(sc, i)))).sum()) / s.sum() for i in sides)
    return 1.0 - shared


# ---- cuts -----------------------------------------------------------------------------------
CUT_X = 4.0            # a frame whose change is this many times the usual change about it (its median, USUAL_S either
CUT_DN = 2.0           # side) and at least CUT_DN grey levels is a candidate cut ...
EXPLAIN = 0.5          # ... and a cut where no pan or zoom of the picture before gives it: the best normalised
                       # correlation of their detail (`best_view`) under this
BLANK_GAP_S = 2.0      # s: across a run of blank frames this short, the pictures either side are compared
CUT_SIDE_S = 0.5       # s: a cut's pictures either side are steady over this long (their coherence, `coherence`, over
                       # COHERE_USUAL), and fewer than CUT_BURST changes no pan or zoom gives lie within it of each other
CUT_BURST = 2          # (two such changes 5 frames apart bracket a sensor's change of field, PURSUE's PR144 at 5.8 s)


PAN = 0.06             # of the thumbnail's width: the shift between two frames a pan is looked for over
COHERE = 0.5           # a frame whose detail matches the frame before's, at the best small shift, under this, where it
COHERE_USUAL = 0.75    # usually matches over this (the median USUAL_S either side), is a candidate cut too


def coherence(sc, static=None):
    """Per frame (index i is frame i + 1): how well its thumbnail's detail matches the one before's, at the best shift
    up to PAN of the width -- the normalised correlation (NaN where a side is flat: DETAIL_DN). Where the clip keeps
    every k-th thumbnail, the kept ones are compared and each frame between takes its next kept one's value."""
    static = static_mask(sc) if static is None else static
    th = sc.thumbs
    out_k = np.full(len(th), np.nan)
    prev = None
    for k in range(len(th)):
        cur = detail(th[k], static)
        if prev is not None and min(prev[1], cur[1]) >= DETAIL_DN:
            h, w = cur[0].shape
            m = max(1, int(round(PAN * w)))
            r = ncc_valid(prev[0], cur[0][m:h - m, m:w - m]) if h > 2 * m + 4 and w > 2 * m + 4 else None
            if r is not None:
                out_k[k] = float(r.max())
        prev = cur
    idx = np.minimum(np.arange(sc.frames) // sc.thumb_every + (np.arange(sc.frames) % sc.thumb_every > 0), len(th) - 1)
    return out_k[idx]


BOX_DN = 8             # grey level: a flat area this dark ...
BOX_SHARE = 0.01       # ... in a piece this share of the picture or larger is a redaction box
LIVE_MIN = 0.1         # where less than this share of two pictures is left to compare, a change is not tested
LAYOUT = 0.8           # a candidate whose smooth parts (the layout of the picture) correlate this well, unmoved, is a
                       # change of the detail alone, not a cut


def _boxes(th):
    """A thumbnail's redaction boxes: areas at BOX_DN or under that are flat to a grey level over 3 x 3 pixels, in pieces
    of BOX_SHARE of the picture or more, grown by two pixels. PURSUE's redactions change shape inside a stretch of footage
    (PR057a's grows over most of the picture at 17.6 s and shrinks at 22.5 s); a night sky is not flat, a box is."""
    if th.min() > BOX_DN:                              # nothing dark enough: no box (and no filter to run)
        return np.zeros(th.shape, bool)
    t = th.astype(np.int16)
    flat = (ndimage.maximum_filter(t, 3) - ndimage.minimum_filter(t, 3) <= 1) & (ndimage.maximum_filter(t, 3) <= BOX_DN)
    lab, n = ndimage.label(flat)
    if not n:
        return flat
    sizes = np.bincount(lab.ravel())
    big = sizes >= BOX_SHARE * th.size
    big[0] = False
    return ndimage.binary_dilation(big[lab], iterations=2)


def layout(a, b, static=None):
    """How well two thumbnails' smooth parts -- the picture's layout, a Gaussian of 3 thumbnail pixels -- correlate where
    they lie, the video's own marks left out: 1 where only the fine detail changed."""
    live = ~static if static is not None else np.ones(a.shape, bool)
    if not live.any():
        return 1.0
    fa = np.where(live, a.astype(np.float32), float(a[live].mean()))     # the marks filled with the level
    fb = np.where(live, b.astype(np.float32), float(b[live].mean()))
    sa = ndimage.gaussian_filter(fa, 3.0, mode="nearest")
    sb = ndimage.gaussian_filter(fb, 3.0, mode="nearest")
    za, zb = sa[live] - sa[live].mean(), sb[live] - sb[live].mean()
    den = math.sqrt(float((za * za).sum()) * float((zb * zb).sum()))
    return float((za * zb).sum() / den) if den > 1e-9 else 1.0


LOCAL = 0.5            # a candidate where this share of the picture's tiles, or more, keep their detail unmoved is a
                       # change of a part of the picture (an inset drawn, a letterbox gone), not a cut of the whole


def _unchanged(da, db, mask, n=4):
    """The share of an n x n grid of tiles, of those with detail on both sides and a third of them live, whose detail
    correlates 0.5 or more unmoved: 0 where fewer than four tiles can be read."""
    H, W = da.shape
    live = ~mask
    good = held = 0
    for i in range(n):
        for j in range(n):
            sl = (slice(i * H // n, (i + 1) * H // n), slice(j * W // n, (j + 1) * W // n))
            m = live[sl]
            if m.mean() < 1 / 3:
                continue
            x, y = da[sl][m], db[sl][m]
            if x.std() < DETAIL_DN or y.std() < DETAIL_DN:
                continue
            good += 1
            x, y = x - x.mean(), y - y.mean()
            held += float((x * y).sum() / math.sqrt(float((x * x).sum()) * float((y * y).sum()))) >= 0.5
    return held / good if good >= 4 else 0.0


def cuts(sc, same=None, static=None, held=(), cohere=None):
    """Where the whole picture changes in one frame and no pan or zoom of the picture before gives it. Candidates are
    frames whose change is CUT_X times the usual about them (their median USUAL_S either side, held pictures left
    out), and frames whose detail matches the frame before's under COHERE where it usually matches over COHERE_USUAL
    (`coherence`: a scene that pans fast changes every block as much as a cut does); across a run of blank frames
    under BLANK_GAP_S the pictures either side are compared instead. Each candidate is a dict: frame (the first of the
    new picture, from 1), t_s, ncc (the best pan and zoom's, `best_view`), s, shift and layout (`layout`), and kind --
    'cut' (ncc under EXPLAIN, the layout under LAYOUT, and under LOCAL of its tiles unchanged), 'camera' (a pan or zoom
    gives it), 'detail' (the layout held: only the detail changed), 'local' (most of the picture held: a part of it
    changed), 'untested' (a side has too little detail: DETAIL_DN), 'burst' (one of
    CUT_BURST or more candidates within CUT_SIDE_S: a whip of the camera, something passing close) or 'unsteady' (the
    pictures either side do not hold together over CUT_SIDE_S)."""
    same = same_picture(sc) if same is None else same
    static = static_mask(sc) if static is None else static
    cohere = coherence(sc, static) if cohere is None else cohere
    fps, n = sc.meta["fps"], sc.frames
    d = np.asarray(sc.diff, float)
    live = np.where(same, np.nan, d)
    half = max(2, int(round(USUAL_S * fps)))
    ref = usual(live, half, q=50)
    cref = usual(cohere, half, q=50)
    blank = blanks(sc, static)
    inside = np.zeros(n, bool)
    for h in held:
        inside[h["frames"][0] - 1:h["frames"][1]] = True
    spike = (d >= CUT_X * np.maximum(ref, 0.25)) & (d >= CUT_DN)
    broke = (cohere < COHERE) & (cref >= COHERE_USUAL)
    cand = []
    for i in np.nonzero((spike | broke) & ~same)[0]:
        if i == 0 or blank[i] or blank[i - 1] or inside[i] and inside[i - 1]:
            continue
        cand.append((int(i) - 1, int(i)))
    gap = int(round(BLANK_GAP_S * fps))
    across = set()
    for a, b in runs(blank):
        if a > 0 and b + 1 < n and b - a + 1 <= gap:
            cand.append((int(a) - 1, int(b) + 1))
            across.add(int(b) + 1)
    out = []
    for before, after in sorted(set(cand)):
        ta, tb = thumb_at(sc, before), thumb_at(sc, after)
        mask = static | _boxes(ta) | _boxes(tb)     # a redaction box that appears, grows or goes is no change of scene
        da, sa = detail(ta, mask)
        db, sb = detail(tb, mask)
        row = dict(frame=after + 1, t_s=float(sc.t[after]), before=before + 1,
                   change=float(d[after]) if np.isfinite(d[after]) else None)
        if min(sa, sb) < DETAIL_DN or float(np.mean(~mask)) < LIVE_MIN:
            row.update(kind="untested", ncc=None)
        else:
            v, s, sh = best_view(da, db)
            # across blank frames a sensor changes its field, by more than the zooms tested at times: unexplained is
            # unknown there, never a cut; and where the picture's layout holds while only its detail changed (a
            # sensor's flat-field correction, a screen's moire under a phone) it is no cut either
            lay = layout(ta, tb, mask)
            held_share = _unchanged(da, db, mask)
            kind = ("camera" if v >= EXPLAIN else "untested" if after in across else "detail" if lay >= LAYOUT
                    else "local" if held_share >= LOCAL else "cut")
            row.update(kind=kind, ncc=v, s=s, shift=list(sh), layout=lay, unchanged=held_share)
        out.append(row)
    # a cut joins two steady shots: a burst of changes (a whip of the camera, a lorry passing close) is not one, and
    # neither is a change between pictures that are not steady themselves
    side = max(2, int(round(CUT_SIDE_S * fps)))
    at = np.array([r["frame"] for r in out if r["kind"] != "camera"])     # the changes no pan or zoom gave
    for r in out:
        if r["kind"] != "cut":
            continue
        f = r["frame"] - 1
        near = int(np.sum(np.abs(at - r["frame"]) <= side))
        steady = [np.nanmedian(cohere[a:b]) if np.isfinite(cohere[a:b]).any() else np.nan
                  for a, b in ((max(1, r["before"] - side), r["before"]), (f + 1, min(n, f + 1 + side)))]
        r["steady"] = [None if not np.isfinite(v) else float(v) for v in steady]
        if near >= CUT_BURST:
            r["kind"] = "burst"
        elif any(np.isfinite(v) and v < COHERE_USUAL for v in steady):
            r["kind"] = "unsteady"
    return out


# ---- slowed stretches -----------------------------------------------------------------------
SLOW_S = 2.0           # s: a stretch whose pictures are shown more frames each than the clip's own, this long, is slowed
CADENCE_S = 1.5        # s: a rhythm of k is read over this long ...
CADENCE_X = 3.0        # ... where the big changes are this many times the small ones ...
CADENCE_REGULAR = 0.5  # ... and come every k frames this share of the time, at least


def cadence(sc, held=()):
    """Per frame (index i is frame i + 1): how many frames each picture is shown about it -- k = 2, 3 or 4 where the
    change from frame to frame keeps a rhythm of k, 1 where it keeps none, 0 in a held picture. Read over windows of
    CADENCE_S, a third of one apart, each frame taking its middle third's: the window's changes split into big and
    small at the geometric middle of their 10th and 90th percentiles, which lie CADENCE_X or more apart; the big ones
    that are no smaller than their neighbours (a change and the codec's echo of it the frame after are one) come
    every k frames (k the commonest gap, CADENCE_REGULAR of the gaps k, and at least CADENCE_REGULAR of the window's
    k-th frames a big change: a few bursts of motion are no rhythm); and the change over k frames at the end
    of each group is half the big change or more -- each group is one picture (a camera's own glitch every k frames
    changes the picture and changes it back). A re-encoded copy blurs a repeat into a small change, so a slowed stretch
    is read from its rhythm, not from exact repeats; one repeat in 25 (a 24-to-25 conversion) is no rhythm."""
    n = sc.frames
    d1 = np.asarray(sc.diff, float).copy()
    for h in held:
        d1[h["frames"][0] - 1:h["frames"][1]] = np.nan
    longer = {2: np.asarray(sc.diff2, float), 3: np.asarray(sc.diff3, float),
              4: np.asarray(getattr(sc, "diff4", np.full(n, np.nan)), float)}
    W = max(9, int(round(CADENCE_S * sc.meta["fps"])))
    step = max(3, W // 3)
    out = np.where(np.isfinite(d1), 1, 0)
    wins = []                                        # (start, k), k 0 where the window had too few frames to read
    for a in range(0, max(1, n - W + 1), step):
        wins.append((a, _rhythm(d1[a:a + W], a, longer, W)))
    for j, (a, k) in enumerate(wins):
        if k < 2:
            continue
        m0 = a + (W - step) // 2
        m1 = m0 + step
        if j == 0 or wins[j - 1][1] == 0:            # nothing readable before (the clip's start, a held picture): the
            m0 = a                                   # window's first third is its own
        if j == len(wins) - 1 or wins[j + 1][1] == 0:
            m1 = a + W if j < len(wins) - 1 else n
        out[m0:m1] = np.where(np.isfinite(d1[m0:m1]), k, 0)
    return out


def _rhythm(w, a, longer, W):
    """One window's rhythm (`cadence`): k = 2, 3 or 4, 1 for none, 0 where it has too few changes to read."""
    ok = np.isfinite(w) & (w > 0)
    if ok.sum() < 0.8 * W:
        return 0
    lo, hi = np.percentile(w[ok], 10), np.percentile(w[ok], 90)
    if lo <= 0 or hi / lo < CADENCE_X:
        return 1
    v = np.where(ok, w, -np.inf)
    peak = (v >= np.r_[-np.inf, v[:-1]]) & (v >= np.r_[v[1:], -np.inf])      # a change and the frame after it
    big = np.nonzero(ok & peak & (w >= math.sqrt(lo * hi)))[0]               # (codec noise) are one change
    if len(big) < 3:
        return 1
    gaps = np.diff(big)
    k = int(np.bincount(gaps).argmax())
    if k not in (2, 3, 4) or float(np.mean(gaps == k)) < CADENCE_REGULAR or len(big) < CADENCE_REGULAR * len(w) / k:
        return 1                                     # (a rhythm of k changes the picture about every k-th frame)
    dk = longer[k][[a + i - 1 for i in big if i >= 1]]
    dk = dk[np.isfinite(dk)]
    if not len(dk) or float(np.median(dk)) < 0.5 * float(np.median(w[big])):
        return 1
    return k


def slowed(sc, same=None, held=()):
    """Stretches where each picture is shown k times as many frames as the video's own pictures are (`cadence`), for
    SLOW_S or longer: k over the video's own 2, 3 or 4. Stretches of one rhythm with gaps between them no longer than
    the stretch before, where the rhythm was not read, are one. The video's own rhythm is the one whose stretches cover
    half its frames or more, those that start within SLOW_CONTEXT_S of a title card's end left out (an editor's slowed
    replay may be longer than the footage it slows); else 1. PR34 shows each picture 3 frames throughout, a doubled
    copy 2, PR44 2 over most of it. Each a dict: frames, t_s, k (frames a picture over the video's own),
    frames_per_picture, own."""
    c = cadence(sc, held)
    live = int(np.sum(c > 0))
    if not live:
        return []
    card_ends = [sc.t[h["frames"][1] - 1] for h in held if h["kind"] == "card"]
    found = {}
    for k in (2, 3, 4):
        joined = []
        for a, b in (list(r) for r in runs(c == k)):
            if joined and a - joined[-1][1] - 1 <= joined[-1][1] - joined[-1][0] + 1 and np.all(c[joined[-1][1] + 1:a] > 0):
                joined[-1][1] = b                    # a gap where the rhythm was not read: the same stretch
            else:
                joined.append([a, b])
        found[k] = [(a, b) for a, b in joined if sc.t[b] - sc.t[a] + _frame_s(sc) >= SLOW_S]
    editorial = lambda a: any(0 <= sc.t[a] - e <= SLOW_CONTEXT_S for e in card_ends)      # noqa: E731
    cover = {k: sum(b - a + 1 for a, b in v if not editorial(a)) for k, v in found.items()}
    own = max(cover, key=cover.get) if max(cover.values()) >= 0.5 * live else 1
    out = []
    for k, v in found.items():
        if k <= own:
            continue
        for a, b in v:
            out.append(dict(frames=[int(a) + 1, int(b) + 1], t_s=[float(sc.t[a]), float(sc.t[b])], k=k / own,
                            frames_per_picture=float(k), own=float(own)))
    return sorted(out, key=lambda s: s["frames"][0])


# ---- replays, from the path of a bright point ------------------------------------------------
POINT_JUMP = 0.05      # of the frame's width: a point further than this from the last frame's is another point
STRETCH_S = 2.0        # s: the shortest stretch of a point's path that is matched against another
STEP_S = 0.04          # s: the paths are compared at this step
SLOW_GRID = np.exp(np.linspace(np.log(0.25), np.log(4.0), 97))   # slowed by: replay seconds for each original second
MATCH = 0.08           # a replay's path misses the original's, scaled, turned and shifted, by under this share of the
                       # original path's spread times the enlargement (its rms miss over that) ...
DETAIL_X = 3.0         # ... and by under a DETAIL_X-th of the original path's own wander about a smooth curve
TURN_DEG = 5.0         # degrees: a replay turned more than this is not taken (editors crop and enlarge; they rarely turn)
ENLARGE = (0.9, 8.0)   # a replay's enlargement lies in this range


def point_track(sc, static=None):
    """Per frame (index i is frame i + 1), the brightest compact point of a dark frame that is not on the clip's own
    marks (`static_mask`) and not a fixed light (a place of the thumbnail's grid that holds a point on FIXED_SHARE of
    the frames or more: an overlay's dot, a lamp on a tripod's clip): an N x 4 array (x, y in the clip's pixels, its
    peak over the scene round it, its disc's area), NaN where there is none."""
    static = static_mask(sc) if static is None else static
    P = np.asarray(sc.points, float)
    out = np.full((len(P), 4), np.nan)
    sh, sw = static.shape
    k = sc.meta["scale"] * sc.meta.get("thumb_block", THUMB)
    ok = np.isfinite(P[:, :, 0])
    cy = np.where(ok, np.minimum(np.nan_to_num(P[:, :, 1]) // k, sh - 1), 0).astype(int)
    cx = np.where(ok, np.minimum(np.nan_to_num(P[:, :, 0]) // k, sw - 1), 0).astype(int)
    seen = np.zeros((sh, sw), int)
    np.add.at(seen, (cy[ok], cx[ok]), 1)
    fixed = ndimage.binary_dilation(seen >= FIXED_SHARE * len(P)) if len(P) >= 2 * sc.meta["fps"] else np.zeros((sh, sw), bool)
    good = ok & ~static[cy, cx] & ~fixed[cy, cx]
    for i in np.nonzero(good.any(axis=1))[0]:
        j = max(np.nonzero(good[i])[0], key=lambda j: P[i, j, 2])
        out[i] = P[i, j]
    return out


def point_stretches(sc, track, breaks=()):
    """Runs of frames where the point is followed: a point on every frame, none further than POINT_JUMP of the
    frame's width from the last, no frame in `breaks` (a held picture's, a blank's) and no cut between; STRETCH_S
    long or longer. Each (first, last) as indices."""
    n = sc.frames
    ok = np.isfinite(track[:, 0])
    for a, b in breaks:
        ok[a:b + 1] = False
    jump = np.r_[np.inf, np.hypot(np.diff(track[:, 0]), np.diff(track[:, 1]))]
    lim = POINT_JUMP * sc.meta["width"]
    out, start = [], None
    for i in range(n + 1):
        cont = i < n and ok[i] and start is not None and jump[i] <= lim
        if start is not None and not cont:
            if sc.t[i - 1] - sc.t[start] >= STRETCH_S:
                out.append((start, i - 1))
            start = None
        if i < n and ok[i] and start is None:
            start = i
    return out


def _resample(t, xy, a, b):
    tt = np.asarray(t[a:b + 1], float)
    return tt, xy[a:b + 1, 0] + 1j * xy[a:b + 1, 1]


def _fit(za, zb):
    """zb = c + q za, by least squares (complex): (q, c, rms of the miss)."""
    ma, mb = za.mean(), zb.mean()
    a0, b0 = za - ma, zb - mb
    den = float((np.abs(a0) ** 2).sum())
    if den <= 0:
        return None
    q = complex((np.conj(a0) * b0).sum() / den)
    res = b0 - q * a0
    return q, mb - q * ma, float(np.sqrt((np.abs(res) ** 2).mean()))


def _wander(t, z):
    """How far a path wanders about a smooth curve through it (a quadratic in time on each axis): its rms."""
    if len(t) < 5:
        return 0.0
    u = (t - t.mean()) / max(np.ptp(t), 1e-9)
    A = np.c_[np.ones_like(u), u, u * u]
    r = 0.0
    for v in (z.real, z.imag):
        c, *_ = np.linalg.lstsq(A, v, rcond=None)
        r += float(((v - A @ c) ** 2).mean())
    return math.sqrt(r)


def match_paths(ta, za, tb, zb):
    """The best fit of path b as a replay of path a: b's time = v0 + slowed_by x (a's time - u0), b's place = c + m e^(i
    turn) a's place. Searched over SLOW_GRID and every offset at STEP_S, then refined; the comparison spans their
    overlap, STRETCH_S at least. Returns a dict or None: slowed_by, enlarged_by, turned_deg, rms_px (in b's pixels),
    spread_px and wander_px (a's, over the overlap), score (rms / (m spread)), orig_t and replay_t (s)."""
    best = None
    span_b = tb[-1] - tb[0]
    for s in SLOW_GRID:
        r = _scan_offsets(ta, za, tb, zb, s, np.arange(ta[0] - span_b / s + STRETCH_S, ta[-1] - STRETCH_S + 1e-9, 0.1))
        if r and (best is None or r["score"] < best["score"]):
            best = r
    if best is None:
        return None
    s0, u0 = best["_s"], best["_u"]
    for s in s0 * np.exp(np.linspace(-0.03, 0.03, 31)):
        r = _scan_offsets(ta, za, tb, zb, s, np.arange(u0 - 0.15, u0 + 0.1501, 0.01))
        if r and r["score"] < best["score"]:
            best = r
    best.pop("_s"), best.pop("_u")
    return best


def _scan_offsets(ta, za, tb, zb, s, starts):
    """For slowed-by s, the best of the alignments where b's first instant shows a's time `u` (each of `starts`)."""
    best = None
    for u in starts:
        lo, hi = max(ta[0], u), min(ta[-1], u + (tb[-1] - tb[0]) / s)
        if hi - lo < STRETCH_S:
            continue
        uu = np.arange(lo, hi, STEP_S)
        A = np.interp(uu, ta, za.real) + 1j * np.interp(uu, ta, za.imag)
        vv = tb[0] + s * (uu - u)
        B = np.interp(vv, tb, zb.real) + 1j * np.interp(vv, tb, zb.imag)
        f = _fit(A, B)
        if f is None:
            continue
        q, c, rms = f
        m = abs(q)
        spread = float(np.sqrt((np.abs(A - A.mean()) ** 2).mean()))
        if spread <= 0 or m <= 0:
            continue
        score = rms / (m * spread)
        if best is None or score < best["score"]:
            best = dict(slowed_by=float(s), enlarged_by=float(m), turned_deg=float(np.degrees(np.angle(q))), rms_px=rms,
                        spread_px=spread, score=float(score), orig_t=[float(lo), float(hi)],
                        replay_t=[float(vv[0]), float(vv[-1])], _A=A, _uu=uu, _s=float(s), _u=float(u),
                        fit=dict(u=float(u), v=float(tb[0]), q=[q.real, q.imag], c=[c.real, c.imag]))
    if best is not None:
        best["wander_px"] = _wander(best.pop("_uu"), best.pop("_A"))
    return best


def replays_by_point(sc, track, stretches, stops=None):
    """Each later stretch of the point's path that replays an earlier one (`match_paths`): the miss under MATCH of
    the path's spread and under a DETAIL_X-th of its own wander, turned under TURN_DEG, enlarged within ENLARGE, and
    the replay after the original. One replay a stretch of the clip: the best. Dicts with frames (orig, replay) too."""
    found = []
    for i, (a0, a1) in enumerate(stretches):
        ta, za = _resample(sc.t, track, a0, a1)
        for j, (b0, b1) in enumerate(stretches):
            if sc.t[b0] <= sc.t[a0]:
                continue
            tb, zb = _resample(sc.t, track, b0, b1)
            r = match_paths(ta, za, tb, zb)
            if r is None:
                continue
            r["orig_stretch"], r["replay_stretch"] = [int(a0) + 1, int(a1) + 1], [int(b0) + 1, int(b1) + 1]
            m = r["enlarged_by"]
            r["accepted"] = bool(r["score"] < MATCH and r["rms_px"] / m < r["wander_px"] / DETAIL_X
                                 and abs(r["turned_deg"]) <= TURN_DEG and ENLARGE[0] <= m <= ENLARGE[1]
                                 and r["replay_t"][0] >= r["orig_t"][1])
            found.append(r)
    keep = []
    for r in sorted((r for r in found if r["accepted"]), key=lambda r: r["score"]):
        if any(_overlap(r["replay_t"], k["replay_t"]) > 0.5 * (r["replay_t"][1] - r["replay_t"][0]) for k in keep):
            continue
        keep.append(r)
    for r in keep:
        r["matched_t"] = list(r["replay_t"])
        _extend(sc, track, r, stops)
    keep = _joined(sc, sorted(keep, key=lambda r: r["replay_t"][0]), stops)
    for r in keep:
        r["orig_frames"] = [_frame_at(sc, r["orig_t"][0]), _frame_at(sc, r["orig_t"][1])]
        r["replay_frames"] = [_frame_at(sc, r["replay_t"][0]), _frame_at(sc, r["replay_t"][1])]
        r["how"] = "point"
    return sorted(keep, key=lambda r: r["replay_t"][0]), found


JOIN_SPEED = 0.02       # two replays whose slowing differs by under this share, enlargement by under JOIN_SIZE, and whose
JOIN_SIZE = 0.03       # times map onto the original's within JOIN_FRAMES frames, with no cut or held picture between, are
JOIN_FRAMES = 2        # one replay (its point lost for a while between them)


def _joined(sc, reps, stops=None):
    """Replays that are one replay: consecutive, the same slowing and enlargement, the same mapping of time, and
    nothing between them that a replay cannot run through (`stops`)."""
    out = []
    dt = _frame_s(sc)
    for r in reps:
        if out:
            p = out[-1]
            fp, fr = p["fit"], r["fit"]
            gap = slice(_frame_at(sc, p["replay_t"][1]), _frame_at(sc, r["replay_t"][0]) - 1)
            same_map = abs((fr["u"] - fr["v"] / r["slowed_by"]) - (fp["u"] - fp["v"] / p["slowed_by"])) <= JOIN_FRAMES * dt
            if (abs(r["slowed_by"] / p["slowed_by"] - 1) <= JOIN_SPEED and abs(r["enlarged_by"] / p["enlarged_by"] - 1) <= JOIN_SIZE
                    and same_map and (stops is None or not np.any(stops[gap]))):
                p["replay_t"][1] = r["replay_t"][1]
                p["orig_t"][1] = r["orig_t"][1]
                p["joined"] = p.get("joined", 1) + 1
                continue
        out.append(r)
    return out


EXTEND_MISS = 3.0      # a replay is followed past its matched stretch while the point lies within this many times its
EXTEND_RUN = 3         # rms miss (and 2 % of the frame's width) of where the fit puts it; EXTEND_RUN misses in a row, a
EXTEND_GAP_S = 0.5     # held picture, a cut, or EXTEND_GAP_S with no point to check end it


def _extend(sc, track, r, stops=None):
    """Follow a replay beyond the stretch its path was matched on, both ways, frame by frame: each frame's time maps
    to the original's (the fit's time stretch), and the point there, enlarged, turned and shifted by the fit, must lie
    where the replay's point is. The point is often lost for a moment in a replay (a fast move, a defocused disc);
    the edit is not. `stops`: per frame, True where a replay cannot run (a held picture, a blank, a cut)."""
    f = r["fit"]
    q, c = complex(*f["q"]), complex(*f["c"])
    s = r["slowed_by"]
    tol = max(EXTEND_MISS * r["rms_px"], 0.02 * sc.meta["width"])
    t = sc.t
    first_orig, last_orig = 0.0, r["replay_t"][0]               # the original lies before the replay
    ok = np.isfinite(track[:, 0])
    z = track[:, 0] + 1j * track[:, 1]

    def orig_at(u):
        """The point's place at original time u (from its frames either side, where both have one), or None."""
        j = int(np.searchsorted(t, u))
        if j <= 0 or j >= len(t) or not (ok[j - 1] and ok[j]):
            return None
        w = (u - t[j - 1]) / max(t[j] - t[j - 1], 1e-9)
        return z[j - 1] * (1 - w) + z[j] * w

    for step in (1, -1):
        edge = _frame_at(sc, r["replay_t"][1 if step > 0 else 0]) - 1
        good, misses, quiet = edge, 0, 0.0
        i = edge + step
        while 0 <= i < sc.frames:
            if stops is not None and stops[i]:
                break
            u = f["u"] + (t[i] - f["v"]) / s
            if not first_orig <= u <= last_orig:
                break
            a = orig_at(u)
            if a is None or not ok[i]:
                quiet += abs(t[i] - t[i - step])
                if quiet > EXTEND_GAP_S:
                    break
            elif abs(z[i] - (c + q * a)) <= tol:
                good, misses, quiet = i, 0, 0.0
            else:
                misses += 1
                if misses >= EXTEND_RUN:
                    break
            i += step
        if step > 0:
            r["replay_t"][1] = float(t[good])
        else:
            r["replay_t"][0] = float(t[good])
    r["orig_t"] = [f["u"] + (r["replay_t"][0] - f["v"]) / s, f["u"] + (r["replay_t"][1] - f["v"]) / s]


def _overlap(a, b):
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


def _frame_at(sc, t):
    """The frame (from 1) shown at time t (s)."""
    return int(np.clip(np.searchsorted(sc.t, t + 1e-6, side="right"), 1, sc.frames))


# ---- replays, from the pictures (IDEAS AM25) ----------------------------------------------------
PIC_SIGMA = 1.5        # thumbnail px: a picture's detail here is itself less a Gaussian of this (finer than `detail`'s, so
                       # that a replay's picture shrunk 4 times keeps some)
PIC_SCALES = 2.0 ** np.r_[np.arange(8) / 8.0, np.arange(4, 9) / 4.0]   # a replay's first picture is tried as an earlier
                       # one enlarged 1 to 4 times: 9 % apart to 2 (a large picture misses by more when its scale is off), then 19 %
PIC_CORE = 0.8         # the middle of a replay's picture, shrunk to the earlier one's scale, is looked for in it ...
PIC_MIN = 8            # ... with this many thumbnail pixels on its shorter side at least (enlargements to about 4)
PIC_STEP_S = 0.2       # s: a replay's first picture is looked for in the earlier pictures this far apart ...
PIC_MAX = 1000         # ... at most this many of them (a longer video's further apart)
PIC_STARTS = 30        # places a replay is looked for from, at most (the largest changes first) ...
PIC_BURST_S = 0.5      # s: ... changes this close together one join (its first and last frames tried)
PIC_WHEN_CANDS = 24    # earlier pictures (with their neighbours) a first picture is most like, whose times are tried
PROPOSE = 0.6          # a first picture found in an earlier one this well (normalised correlation of their detail) is followed,
PROPOSE_BANK = 0.45    # where it was found this well among the enlargements tried, before they were refined
FOLLOW = 0.6           # each picture of a replay matches its original this well, at least, or it is a miss
PIC_SHIFT = 1          # thumbnail px: each picture's crop is looked for this far round the first picture's (an editor
                       # crops once: held there, the camera's motion in the original tells one frame from the next)
PIC_LEARN = 10         # pictures, at least, placed to say when a replay was filmed, and matched to fit its mapping
PIC_SLACK = 1.5        # frames: once fitted, each picture's original lies this close to the mapping of time
PIC_MAP_RMS = 1.0      # frames: the originals lie this close to one mapping of time, rms
PIC_NCC = 0.7          # the replay's pictures match their originals this well at the median
PIC_OWN = 400          # thumbnails, at most, an even sample of which makes the video's own pattern (`_Pictures.own`)


def _pic(th, mask, m=1.0):
    """A thumbnail's detail at the scale of a picture enlarged m times from it: the marks (`mask`) filled with the level,
    the thumbnail blurred and shrunk m times (m > 1), less a Gaussian of PIC_SIGMA, the marks set to 0. (detail, spread)."""
    a = th.astype(np.float32)
    live = ~mask
    if mask.any() and live.any():
        a = np.where(mask, float(a[live].mean()), a)
    if m > 1.0:                                       # each of its pixels the mean of m x m of the enlarged picture's
        a = ndimage.zoom(ndimage.gaussian_filter(a, math.sqrt((m * m - 1) / 12), mode="nearest"), 1.0 / m, order=1,
                         prefilter=False)
        mask = ndimage.zoom(mask.astype(np.float32), 1.0 / m, order=1, prefilter=False) > 0.25
    d = a - ndimage.gaussian_filter(a, PIC_SIGMA, mode="nearest")
    d[mask] = 0.0
    live = ~mask
    return d.astype(np.float32), float(d[live].std()) if live.any() else 0.0


class _Pictures:
    """The thumbnails' detail (`_pic`, the clip's marks and each picture's own redaction boxes left out), made once each
    as asked for, and a bank of the pictures a replay's first picture is looked for in (`bank`, `look`): their Fourier
    transforms and running sums kept, so that one template is looked for in all of them at once."""

    def __init__(self, sc, static):
        self.sc, self.static, self.memo, self.steps, self.masks = sc, static, {}, {}, {}
        dark = np.asarray(sc.dark, bool)              # a dark frame is the point's (`replays_by_point`): its thumbnail keeps
        self.dark = dark[np.minimum(np.arange(len(sc.thumbs)) * sc.thumb_every, len(dark) - 1)]   # brightest pixels
        # the video's own pattern -- the detail of the median of an even sample of its thumbnails -- is taken out of each
        # as far as the thumbnail holds it: a sensor's fixed pattern (an infrared camera's stripes and shading) and
        # anything burned in at a fixed place match between any two frames, unmoved, and would pass for a replay whose
        # crop held still; a scene that moves leaves its median nearly plain, and its thumbnails nearly as they were
        lit = np.nonzero(~self.dark)[0]
        idx = lit[np.unique(np.linspace(0, len(lit) - 1, min(PIC_OWN, len(lit))).astype(int))] if len(lit) else lit
        own = np.median(sc.thumbs[idx].astype(np.float32), axis=0) if len(idx) else np.zeros(sc.thumbs.shape[1:], np.float32)
        self.own = own - ndimage.gaussian_filter(own, PIC_SIGMA, mode="nearest")
        self.own_n = float((self.own * self.own).sum())

    def mask(self, k):
        got = self.masks.get(k)
        if got is None:
            if len(self.masks) > 6000:
                self.masks.clear()
            got = self.masks[k] = self.static | _boxes(self.sc.thumbs[k])
        return got

    def get(self, k):
        got = self.memo.get(k)
        if got is None:
            if len(self.memo) > 6000:
                self.memo.clear()
            th = self.sc.thumbs[k]
            got = self.memo[k] = (np.zeros(th.shape, np.float32), 0.0) if self.dark[k] else _pic(self.less(k), self.mask(k))
        return got

    def less(self, k):
        """Thumbnail k less the video's own pattern (`own`), as much of it as the thumbnail's detail holds (its least
        squares share, 0 to 1.5)."""
        th = self.sc.thumbs[k].astype(np.float32)
        if self.own_n <= 1e-6:
            return th
        d = th - ndimage.gaussian_filter(th, PIC_SIGMA, mode="nearest")
        a = float(np.clip((d * self.own).sum() / self.own_n, 0.0, 1.5))
        return th - a * self.own

    def template(self, k, m):
        """The middle PIC_CORE of thumbnail k shrunk m times, and where that middle starts in the shrunk picture; None
        where it is too small or too plain, or a dark frame's."""
        if self.dark[k]:
            return None
        d, sd = _pic(self.less(k), self.mask(k), m)
        h, w = d.shape
        ch, cw = int(round(h * PIC_CORE)), int(round(w * PIC_CORE))
        if min(ch, cw) < PIC_MIN or sd < DETAIL_DN:
            return None
        y0, x0 = (h - ch) // 2, (w - cw) // 2
        return d[y0:y0 + ch, x0:x0 + cw], (y0, x0)

    def step(self, k):
        """The scene's shift from thumbnail k - 1 to k (complex x + iy, thumbnail pixels): k's detail matched against
        k - 1's at the best shift up to PAN of the width, to a fraction of a pixel; NaN where the pair is too plain to
        match (DETAIL_DN) or matched under COHERE. Made once each."""
        got = self.steps.get(k)
        if got is None:
            got = complex(np.nan, np.nan)
            (da, sa), (db, sb) = self.get(max(k - 1, 0)), self.get(k)
            h, w = db.shape
            mg = max(1, int(round(PAN * w)))
            if k > 0 and min(sa, sb) >= DETAIL_DN and h > 2 * mg + 4 and w > 2 * mg + 4:
                r = ncc_valid(da, db[mg:h - mg, mg:w - mg])
                if r is not None:
                    v, py, px = _peak(r)
                    if v >= COHERE:                    # where k's middle lies in k - 1: the scene moved the other way
                        got = complex(mg - px, mg - py)
            self.steps[k] = got
        return got

    def path(self, lo, hi):
        """The scene's place in thumbnails lo to hi - 1 (complex, thumbnail pixels, 0 at lo; `step` summed) and the piece
        of the camera's path each is in: a step that could not be matched starts a new piece."""
        st = np.array([self.step(k) for k in range(lo + 1, hi)], complex)
        bad = ~np.isfinite(st)
        return np.r_[0, np.cumsum(np.where(bad, 0, st))], np.r_[0, np.cumsum(bad)]

    def bank(self, ks):
        """The pictures `ks` (thumbnails) made the bank `look` searches: their details' Fourier transforms and running
        sums of the details and of their squares."""
        from scipy import fft as sfft
        self.ks = np.asarray(ks, int)
        X = np.stack([self.get(k)[0] for k in ks]).astype(np.float32) if len(ks) else np.zeros((0, 1, 1), np.float32)
        self.N, self.H, self.W = X.shape
        self.F = sfft.rfft2(X, workers=1) if len(ks) else None
        self.c1 = np.zeros((self.N, self.H + 1, self.W + 1), np.float32)
        self.c2 = np.zeros_like(self.c1)
        self.c1[:, 1:, 1:] = X.cumsum(1).cumsum(2)
        self.c2[:, 1:, 1:] = (X * X).cumsum(1).cumsum(2)

    def look(self, T, n):
        """Template T looked for in the first n pictures of the bank, wholly inside each: the best normalised correlation
        in each and where (value, y, x arrays), or None for a flat template."""
        from scipy import fft as sfft
        H, W = self.H, self.W
        h, w = T.shape
        if n <= 0 or h > H or w > W:
            return None
        T0 = (T - T.mean()).astype(np.float32)
        nT = math.sqrt(float((T0 * T0).sum()))
        if nT <= 1e-6:
            return None
        FT = np.conj(sfft.rfft2(T0, s=(H, W), workers=1))
        out = []
        for a in range(0, n, 250):                    # in parts: the correlation maps of all at once are large
            b = min(n, a + 250)
            num = sfft.irfft2(self.F[a:b] * FT, s=(H, W), workers=1)[:, :H - h + 1, :W - w + 1]
            c1, c2 = self.c1[a:b], self.c2[a:b]
            s1 = c1[:, h:, w:] - c1[:, :-h, w:] - c1[:, h:, :-w] + c1[:, :-h, :-w]
            s2 = c2[:, h:, w:] - c2[:, :-h, w:] - c2[:, h:, :-w] + c2[:, :-h, :-w]
            var = s2 - s1 * s1 / (h * w)
            floor = 1e-4 * nT * nT
            r = np.where(var < floor, 0.0, num / np.sqrt(np.maximum(var, floor)) / nT).reshape(b - a, -1)
            j = r.argmax(axis=1)
            out.append((r[np.arange(b - a), j], j // (W - w + 1), j % (W - w + 1)))
        return tuple(np.concatenate(x) for x in zip(*out))


def _peak(r):
    """The place of the largest value of a 2-D map, to a fraction of a pixel (a parabola through it and its neighbours
    on each axis): (value, y, x)."""
    k = int(np.argmax(r))
    y, x = divmod(k, r.shape[1])
    v = float(r[y, x])

    def frac(a, b, c):
        den = a - 2 * b + c
        return 0.0 if den >= 0 else float(np.clip(0.5 * (a - c) / den, -0.5, 0.5))
    fy = frac(r[y - 1, x], v, r[y + 1, x]) if 0 < y < r.shape[0] - 1 else 0.0
    fx = frac(r[y, x - 1], v, r[y, x + 1]) if 0 < x < r.shape[1] - 1 else 0.0
    return v, y + fy, x + fx


def _match_at(P, k, T, y, x, R=PIC_SHIFT):
    """Template T (a replay's shrunk picture) looked for in thumbnail k's detail within R pixels of (y, x), its top-left
    corner: (ncc, y, x) at the best place, to a fraction of a pixel, and the ncc at (y, x) itself (interpolated); None
    where it falls off the picture."""
    D = P.get(k)[0]
    h, w = T.shape
    y0, x0 = int(round(y)) - R, int(round(x)) - R
    a0, b0 = max(0, y0), max(0, x0)
    a1, b1 = min(D.shape[0], y0 + h + 2 * R), min(D.shape[1], x0 + w + 2 * R)
    if a1 - a0 < h or b1 - b0 < w:
        return None
    r = ncc_valid(D[a0:a1, b0:b1], T)
    if r is None:
        return None
    v, py, px = _peak(r)
    fy, fx = float(np.clip(y - a0, 0, r.shape[0] - 1)), float(np.clip(x - b0, 0, r.shape[1] - 1))
    at = float(ndimage.map_coordinates(r, [[fy], [fx]], order=1)[0])
    return v, a0 + py, b0 + px, at


def _picture_starts(sc, held, cut_rows, blank, stops, taken):
    """Frames (indices) where a replay may start: just after a held picture, a card or a blank, and at every change of
    the whole picture (`cuts`' rows; one a pan or zoom of the frame before gives counted as half its size), each with
    STRETCH_S before it and STRETCH_S of frames a replay can run through
    after it; not inside a replay found already (`taken`); of a burst of changes PIC_BURST_S apart, its first and last.
    The largest changes first, PIC_STARTS at most."""
    n, fps = sc.frames, sc.meta["fps"]
    d = np.nan_to_num(np.asarray(sc.diff, float))
    cand = {}
    for h in held:
        if h["frames"][1] < n:
            cand[h["frames"][1]] = np.inf             # the frame after it (index = its last frame's number)
    for a, b in blank:
        if b + 1 < n:
            cand[int(b) + 1] = np.inf
    for c in cut_rows:                                 # (a replay of a slow pan can start as a zoom of the frame before)
        i = c["frame"] - 1
        cand.setdefault(i, float(d[i]) * (0.5 if c["kind"] == "camera" else 1.0))
    span = int(round(STRETCH_S * fps))
    free = np.r_[0, np.cumsum(~np.asarray(stops, bool))]
    ok = []
    for i, size in sorted(cand.items()):               # (frame i itself may be a cut's, a stop for a point's path)
        if sc.t[i] < STRETCH_S or i + 1 + span > n or free[i + 1 + span] - free[i + 1] < span:
            continue
        if any(a <= i <= b for a, b in taken):
            continue
        ok.append((i, size))
    # a burst of changes is one join: its first frame and its last (the first after it settles) are tried, at the
    # burst's largest change
    out, group = [], []
    for i, size in ok + [(None, None)]:
        if group and (i is None or sc.t[i] - sc.t[group[-1][0]] > PIC_BURST_S):
            top = max(g[1] for g in group)
            out += [(top, g) for g in sorted({group[0][0], group[-1][0]})]
            group = []
        if i is not None:
            group.append((i, size))
    return [i for _, i in sorted(out, key=lambda x: (-x[0], x[1]))[:PIC_STARTS]]


PIC_WHEN_S = 3.0       # s: so much of a replay is placed in one earlier picture to say when its first picture was filmed
PIC_AWAY_S = 0.5       # s: a replay's pictures match their originals better than the originals this far either side ...
PIC_SHARP = 0.06       # ... by this much at the median (a pattern fixed in the frame matches them all alike: PURSUE's PR098
                       # and an AARO video -0.03 to 0.01; drawn true replays 0.12 and over, median 0.77) ...
PIC_SHARP_N = 30       # ... of this many of them, at most
PIC_MISS = 3           # pictures in a row that miss end a replay (EXTEND_RUN's rule)
PIC_REFIT = 5          # pictures: the mapping of time is fitted again after this many more ...
PIC_DECISIVE = 0.01    # ... of those that matched one original better than the next by this much (a still camera's do not)
PIC_TIE = 0.005        # a near tie between originals goes to the one nearer the mapping: this much match a frame off it
PIC_SMOOTH_S = 0.0     # s: the crop's place is averaged this far either side before its wander is taken (none: in the drawn
                       # calibration averaging hurt -- the same view filmed again differs from frame to frame too)
WANDER_MIN = 0.3       # thumbnail px: an original camera that wandered less than this held still
CROP_MAX = 0.6         # thumbnail px: a replay's crop holds still, its place wandering under this (an editor crops once)
PIC_STEADY = 0.25      # ... and under this share of the original camera's own wander (drawn calibration, method section 122:
                       # chosen on 320 clips where the same view filmed again went from 0.33, true replays' median 0.08;
                       # held on 320 others, the same view filmed again from 0.41, none called)


def replays_by_picture(sc, static, stops, held, cut_rows, blank, taken=()):
    """Replays found by matching pictures (daytime footage): a later stretch whose pictures are earlier ones cropped and
    enlarged, shown at another speed, or both.

    From each place a replay may start (`_picture_starts`), its picture shrunk 1 to 4 times (PIC_SCALES) is looked for
    in the earlier pictures PIC_STEP_S apart (`_Pictures.look`), and refined where it matched best (every frame near it,
    the enlargement to 3 %). A panning camera shows one piece of the scene in many frames, each at another place, so
    the first picture alone cannot say when it was filmed: the replay's next pictures are placed in that best earlier
    picture, and their path is matched against the original camera's (`_when`) -- the camera's own wander says when,
    and how much the replay is slowed. From there the replay is followed picture by picture both ways
    (`_follow_pictures`), the crop held where the first picture had it. It is a replay where (`_judged`) its originals
    lie on one mapping of time (slowed by 0.25 to 4, within PIC_MAP_RMS frames rms), STRETCH_S of original or more, all
    before the replay; its pictures match them at a median of PIC_NCC or better; and the crop held still, wandering
    under CROP_MAX and under a DETAIL_X-th of the original camera's own wander. The same view filmed again, or a camera
    panning back over it, has a wander of its own; a camera that held still (under WANDER_MIN) cannot be told from it.
    Returns (replays, every stretch followed)."""
    n, fps = sc.frames, sc.meta["fps"]
    every = sc.thumb_every
    K = len(sc.thumbs)
    if K < 2:
        return [], []
    P = _Pictures(sc, static)
    kof = lambda i: min(int(round(i / every)), K - 1)        # noqa: E731 -- a frame's thumbnail
    step = max(1, int(round(PIC_STEP_S * fps / every)), int(math.ceil(K / PIC_MAX)))
    ks = [k for k in range(0, K, step) if not stops[min(k * every, n - 1)] and P.get(k)[1] >= DETAIL_DN]
    P.bank(ks)
    bank_frames = np.array([k * every for k in ks], int)
    taken = [list(x) for x in taken]
    out, tried = [], []
    log = sc.picture_log = []                          # where each place a replay may start was left, for a study of the method
    for j0 in _picture_starts(sc, held, cut_rows, blank, stops, taken):
        if any(a <= j0 <= b for a, b in taken):
            continue
        j = min(j0 + 2 * every, n - 1)                 # a frame or two in: past a dissolve's first frames
        before = sc.t[j0] - STRETCH_S
        nb = int(np.searchsorted(sc.t[bank_frames], before)) if len(ks) else 0
        top = np.full(nb, -1.0)                       # each earlier picture's best match over the enlargements, and at which
        at_m = np.ones(nb)
        for m in PIC_SCALES:
            got = P.template(kof(j), m)
            if got is None:
                continue
            found = P.look(got[0], nb)
            if found is None:
                continue
            better = found[0] > top
            top[better], at_m[better] = found[0][better], m
        if not nb or top.max() < PROPOSE_BANK:
            log.append((int(j0) + 1, "proposal", float(top.max()) if nb else None))
            continue
        limit = kof(int(np.searchsorted(sc.t, before)))
        b = int(np.argmax(top))
        r = _refine(sc, P, kof(j), ks[b], at_m[b], step, limit)
        if r is None:
            log.append((int(j0) + 1, "refine", float(top[b])))
            continue
        pre = _sharp(sc, P, [j], [r[1]], r[2], r[5], r[6], kof, j)      # the first picture alone, before its time is
        if pre is not None and pre < PIC_SHARP:                          # sought (a fixed pattern fails at once)
            log.append((int(j0) + 1, "time", pre))
            continue
        near = [b for b in np.argsort(-top)[:PIC_WHEN_CANDS] if top[b] >= PROPOSE_BANK]     # the best few, each
        cands = sorted({k for b in near for k in range(ks[b] - step, ks[b] + step + 1)       # with its neighbours
                        if 0 <= k < limit and not stops[min(k * every, n - 1)]})
        when = _when(sc, P, j, r, cands, kof, stops, limit)
        if when is None:
            log.append((int(j0) + 1, "when", len(cands)))
            continue
        k0, s, rms = when
        T = r[3]
        rr = ncc_valid(P.get(k0)[0], T)
        if rr is None:
            continue
        v, y, x = _peak(rr)
        if v < FOLLOW:
            log.append((int(j0) + 1, "start", float(v)))
            continue
        # before following it: do the pictures placed match their mapped originals better than the originals half a
        # second away? A pattern fixed in the frame (a sensor's, a codec's blocks, a mask's edge) matches all alike
        fr = [i for i in range(j, min(n, j + int(round(PIC_WHEN_S * fps)) + 1), every) if not stops[i]]
        sharp0 = _sharp(sc, P, fr, [k0 + (sc.t[i] - sc.t[j]) / s * fps / every for i in fr], r[2], y, x, kof, j)
        if sharp0 is None or sharp0 < PIC_SHARP:
            log.append((int(j0) + 1, "time", sharp0))
            continue
        rep = _follow_pictures(sc, P, j, (v, k0, r[2], T, r[4], y, x), stops, kof, slowed_by=s)
        rep.update(start=int(j0) + 1, when_rms_px=float(rms), sharp_start=float(sharp0))
        _judged(sc, P, rep)
        tried.append(rep)
        if rep["accepted"]:
            out.append(rep)
            taken.append([rep["replay_frames"][0] - 1, rep["replay_frames"][1] - 1])
    return sorted(out, key=lambda r: r["replay_t"][0]), tried


def _refine(sc, P, kj, k0, m0, step, limit):
    """The best match refined: every thumbnail within `step` of the bank's best (before `limit`), the enlargement within
    9 % of the bank's in 3 % steps, then within 3 % of the best in 1 % steps, the crop anywhere: (ncc, k, m, T, corner, y, x) at the best, or None under PROPOSE."""
    out = None
    for ms, ks in ((m0 * np.exp(np.linspace(-0.09, 0.09, 7)), range(max(0, k0 - step), min(limit, k0 + step + 1))),
                   (None, None)):
        if ms is None:                                 # then the enlargement to 1 %, at the thumbnail found
            if out is None:
                break
            ms, ks = out[2] * np.exp(np.linspace(-0.03, 0.03, 7)), (out[1],)
        for m in ms:
            if m < 1 / 1.03:                           # a crop is not smaller than the picture it was cropped from
                continue
            got = P.template(kj, m)
            if got is None:
                continue
            T, corner = got
            for k in ks:
                r = ncc_valid(P.get(k)[0], T)
                if r is None:
                    continue
                v, y, x = _peak(r)
                if out is None or v > out[0]:
                    out = (v, k, float(m), T, corner, y, x)
    return out if out is not None and out[0] >= PROPOSE else None


def _when(sc, P, j, r, cands, kof, stops, limit):
    """When the replay's first picture (frame j) was filmed, and how much the replay is slowed: its pictures over
    PIC_WHEN_S, each placed in the earlier picture it matched best (`r`: its thumbnail, enlargement and template), trace
    the scene's place in the original as the camera moved -- p(v) = c - z(u(v)), z the original camera's path
    (`_Pictures.path`) and u(v) = u0 + (v - v0) / slowed_by. Each candidate first thumbnail (`cands`) and each slowing of
    SLOW_GRID is tried; the one whose path leaves the least miss (rms, after the crop's place c is taken out) is taken.
    (thumbnail, slowed_by, miss in thumbnail pixels), or None where too few pictures could be placed."""
    _, k_ref, m = r[0], r[1], r[2]
    n, every, t = sc.frames, sc.thumb_every, sc.t
    K = len(sc.thumbs)
    canvas = P.get(k_ref)[0]
    tv, pz, misses = [], [], 0
    i = j
    while i < n and not stops[i] and t[i] - t[j] <= PIC_WHEN_S:
        got = P.template(kof(i), m)
        rr = ncc_valid(canvas, got[0]) if got is not None and got[0].shape[0] < canvas.shape[0] else None
        v, py, px = _peak(rr) if rr is not None else (-1.0, 0.0, 0.0)
        if v >= FOLLOW:
            tv.append(t[i])
            pz.append(px + 1j * py)
            misses = 0
        else:
            misses += 1
            if misses >= PIC_MISS:
                break
        i += every
    if len(tv) < PIC_LEARN or not cands:
        return None
    dv = np.asarray(tv) - t[j]
    pz = np.asarray(pz)
    tk = t[np.minimum(np.arange(K) * every, n - 1)]
    best = (np.inf, None, None)
    S = SLOW_GRID
    reach = int(np.searchsorted(tk, tk[0] + dv[-1] / S[0])) + 2      # thumbnails an original can take at the most
    groups, cur = [], [cands[0]]                      # candidates near each other share one stretch of the camera's path
    for k in cands[1:]:
        if k - cur[-1] > reach or len(cur) >= 64:
            groups.append(cur)
            cur = []
        cur.append(k)
    groups.append(cur)
    for kk in groups:
        kk = np.asarray(kk)
        base = int(kk[0])
        z, seg = P.path(base, min(limit, int(kk[-1]) + reach + 1))
        u = tk[kk][:, None, None] + dv[None, None, :] / S[None, :, None]
        lo = np.clip(np.searchsorted(tk, u, side="right") - 1, base, base + len(z) - 1)
        hi = np.minimum(lo + 1, base + len(z) - 1)
        w = np.clip((u - tk[lo]) / np.maximum(tk[hi] - tk[lo], 1e-9), 0.0, 1.0)
        zu = z[lo - base] * (1 - w) + z[hi - base] * w
        s0 = seg[kk - base][:, None, None]
        ok = ((seg[lo - base] == s0) & (seg[hi - base] == s0) & (hi < limit) & (lo + 1 == hi)
              & (u <= tk[min(limit, base + len(z) - 1)])).all(axis=2)
        res = pz[None, None, :] + zu
        res = res - res.mean(axis=2, keepdims=True)
        rms = np.sqrt((np.abs(res) ** 2).mean(axis=2))
        rms[~ok] = np.inf
        c, g = np.unravel_index(int(np.argmin(rms)), rms.shape)
        if rms[c, g] < best[0]:
            best = (float(rms[c, g]), int(kk[c]), float(S[g]))
    if not np.isfinite(best[0]):
        return None
    return best[1], best[2], best[0]


def _follow_pictures(sc, P, j, r, stops, kof, slowed_by=None):
    """Follow a replay picture by picture from frame j, forward and then back: each picture's original is looked for
    within 2 thumbnails of the mapping of time -- from (r's thumbnail at frame j, `slowed_by`), fitted again on the
    pictures that matched one original clearly better than the next (PIC_DECISIVE) as it goes, a near tie going to the
    one nearer the mapping (PIC_TIE) -- its crop within PIC_SHIFT of where frame j had it (held there, the camera's motion
    in the original tells one frame from the next). PIC_MISS misses in a row, a frame a replay cannot run through
    (`stops`), or an original that would reach the replay end it. Returns a dict: pairs (replay frame index, original
    thumbnail, ncc, crop y, x, margin over the next best, the original thumbnail to a fraction of a frame), enlarged_by,
    corner (where the looked-for middle starts in the shrunk picture)."""
    _, k0, m, _, corner, y, x = r
    every, n, K = sc.thumb_every, sc.frames, len(sc.thumbs)
    t = sc.t
    tk = t[np.minimum(np.arange(K) * every, n - 1)]   # each thumbnail's time
    pairs = {j: (k0, r[0], y, x, 0.0, float(k0))}
    templates = {}

    def template(i):
        k = kof(i)
        if k not in templates:
            got = P.template(k, m)
            templates[k] = got[0] if got is not None else None
        return templates[k]

    first = (1.0 / slowed_by, tk[k0] - t[j] / slowed_by)
    for direction in (1, -1):
        cur = j if direction > 0 else min(pairs)
        misses, fitted, line = 0, 0, first
        i = cur + direction * every
        while 0 <= i < n and not stops[i]:
            start = min(pairs)                        # the replay's first frame so far: every original lies before it
            good = [(f, p) for f, p in pairs.items() if p[1] >= FOLLOW and p[4] >= PIC_DECISIVE]
            if len(good) >= PIC_LEARN and len(good) - fitted >= PIC_REFIT:
                line = np.polyfit(t[[f for f, _ in good]], np.interp([p[5] for _, p in good], np.arange(K), tk), 1)
                y, x = float(np.median([p[2] for _, p in good])), float(np.median([p[3] for _, p in good]))
                fitted = len(good)
            u = float(np.interp(line[0] * t[i] + line[1], tk, np.arange(K)))   # the mapping's thumbnail (fraction)
            near = int(round(u))
            T = template(i)
            got = []
            if T is not None:
                for k in range(near - 2, near + 3):
                    if not 0 <= k < K or k * every >= start or stops[min(k * every, n - 1)]:
                        continue
                    f = _match_at(P, k, T, y, x)     # judged at the crop held: where a pan makes a shift of the crop
                    if f is not None:                 # and a frame of time alike, the crop is not let take the time's part
                        got.append((f[3] - PIC_TIE * abs(k - u), f[3], k, f[1], f[2], f[0]))
            raw = {g[2]: g[1] for g in got}
            got.sort(reverse=True)
            if got and got[0][5] >= FOLLOW:
                margin = got[0][0] - got[1][0] if len(got) > 1 else 1.0
                k = got[0][2]                         # to a fraction of a frame: a parabola through it and either side
                frac = 0.0                            # (a blended picture lies between two)
                if k - 1 in raw and k + 1 in raw:
                    den = raw[k - 1] - 2 * raw[k] + raw[k + 1]
                    frac = float(np.clip(0.5 * (raw[k - 1] - raw[k + 1]) / den, -0.5, 0.5)) if den < 0 else 0.0
                pairs[i] = (k, got[0][5], got[0][3], got[0][4], margin, k + frac)
                misses = 0
            else:
                misses += 1
                if misses >= PIC_MISS:
                    break
            i += direction * every
    return dict(pairs=[(f, *pairs[f]) for f in sorted(pairs)], enlarged_by=float(m), corner=list(corner))


def _sharp(sc, P, frames, origins, m, y, x, kof, start):
    """How much better a replay's pictures match their mapped originals than the originals PIC_AWAY_S either side, at
    the crop held (y, x): the median over up to PIC_SHARP_N of them (evenly) of the match at the original less the
    better of the two away, None where fewer than 5 (or than were given) can be read. `frames` are the replay's
    (indices), `origins` their originals (thumbnails, fractions), `start` the replay's first frame (every original lies
    before it)."""
    every, n, K = sc.thumb_every, sc.frames, len(sc.thumbs)
    d = max(1, int(round(PIC_AWAY_S * sc.meta["fps"] / every)))
    idx = np.unique(np.linspace(0, len(frames) - 1, min(PIC_SHARP_N, len(frames))).astype(int)) if len(frames) else []
    got = []
    for i in idx:
        k = int(round(origins[i]))
        tp = P.template(kof(frames[i]), m)
        if tp is None or not 0 <= k < K:
            continue
        at = _match_at(P, k, tp[0], y, x)
        away = [_match_at(P, a, tp[0], y, x) for a in (k - d, k + d)
                if 0 <= a < K and a * every < start and not P.dark[a]]
        away = [w[3] for w in away if w is not None]
        if at is not None and away:
            got.append(at[3] - max(away))
    return float(np.median(got)) if len(got) >= min(5, len(frames)) else None


def _smooth(t, z, half):
    """z (at times t, sorted) averaged over `half` either side of each time."""
    c = np.r_[0, np.cumsum(z)]
    a = np.searchsorted(t, t - half, side="left")
    b = np.searchsorted(t, t + half, side="right")
    return (c[b] - c[a]) / np.maximum(b - a, 1)


def _judged(sc, P, rep):
    """Is a followed stretch a replay (`replays_by_picture`)? Sets accepted, why, still (all else a replay's, but the
    camera held still), and the replay's fields as the point method's (slowed_by, enlarged_by, orig_t, replay_t,
    orig_frames, replay_frames, fit) with how="picture", the median match (ncc), the mapping's rms (map_rms_frames), the
    crop's wander (crop_px) against the original camera's (wander_px), and the crop's box in the clip's pixels."""
    every, n = sc.thumb_every, sc.frames
    t = sc.t
    fs = _frame_s(sc)
    tk = lambda k: t[min(k * every, n - 1)]          # noqa: E731
    good = [p for p in rep["pairs"] if p[2] >= FOLLOW]
    rep.update(accepted=False, still=False, how="picture", turned_deg=0.0)
    if len(good) < PIC_LEARN:
        rep["why"] = f"{len(good)} pictures matched"
        return rep
    v = np.array([t[p[0]] for p in good])
    K = len(sc.thumbs)
    u = np.interp([p[6] for p in good], np.arange(K), t[np.minimum(np.arange(K) * every, n - 1)])
    keep = np.ones(len(v), bool)
    for _ in range(2):                                 # the mapping, then again without the pictures far off it
        b, a = np.polyfit(v[keep], u[keep], 1)
        keep = np.abs(u - (b * v + a)) <= PIC_SLACK * fs
        if keep.sum() < PIC_LEARN:
            rep["why"] = "no one mapping of time"
            return rep
    b, a = np.polyfit(v[keep], u[keep], 1)
    res = u[keep] - (b * v[keep] + a)
    g = [p for p, k in zip(good, keep) if k]
    m = rep["enlarged_by"]
    s = 1.0 / b if b > 0 else float("inf")
    vr = [float(v[keep].min()), float(v[keep].max())]
    ur = [float(b * vr[0] + a), float(b * vr[1] + a)]
    z = np.array([p[4] + 1j * p[3] for p in g])     # the crop's place in the original's thumbnail, averaged over
    crop = _wander(v[keep], _smooth(v[keep], z, PIC_SMOOTH_S))   # PIC_SMOOTH_S (a blend's picture lies between two)
    k0, k1 = min(p[1] for p in g), max(p[1] for p in g)
    zs, ss = P.path(k0, k1 + 1)
    main = ss == np.bincount(ss - ss.min()).argmax() + ss.min()     # the longest piece of the camera's path there
    tt = np.array([tk(k) for k in range(k0, k1 + 1)])
    wander = _wander(tt[main], zs[main]) if main.sum() >= 5 else 0.0
    cy, cx = float(np.median([p[3] for p in g])) - rep["corner"][0], float(np.median([p[4] for p in g])) - rep["corner"][1]
    k = sc.meta["scale"] * sc.meta.get("thumb_block", THUMB)
    th, tw = sc.thumbs.shape[1:]
    rep.update(slowed_by=float(s), orig_t=ur, replay_t=vr, matched_t=list(vr), ncc=float(np.median([p[2] for p in g])),
               map_rms_frames=float(np.sqrt(np.mean(res ** 2)) / fs), crop_px=float(crop), wander_px=float(wander),
               pictures=int(len(g)), crop_box=[cx * k, cy * k, (cx + tw / m) * k, (cy + th / m) * k],
               fit=dict(u=float(a), v=0.0), orig_frames=[_frame_at(sc, ur[0]), _frame_at(sc, ur[1])],
               replay_frames=[_frame_at(sc, vr[0]), _frame_at(sc, vr[1])])
    why = []
    if ur[1] - ur[0] + fs < STRETCH_S:
        why.append(f"{ur[1] - ur[0] + fs:.1f} s of original")
    if not SLOW_GRID[0] / 1.05 <= s <= SLOW_GRID[-1] * 1.05:     # (the grid's ends, and a fit's reach past them)
        why.append(f"slowed by {s:.2f}")
    if rep["map_rms_frames"] > PIC_MAP_RMS:
        why.append(f"originals {rep['map_rms_frames']:.1f} frames off one mapping")
    if rep["ncc"] < PIC_NCC:
        why.append(f"matched {rep['ncc']:.2f} at the median")
    if not ENLARGE[0] <= m <= ENLARGE[1]:
        why.append(f"enlarged {m:.2f}")
    if vr[0] < ur[1]:
        why.append("it starts before its original ends")
    sharp = _sharp(sc, P, [p[0] for p in g], [p[6] for p in g], m, rep["pairs"][0][3], rep["pairs"][0][4],
                   lambda i: min(int(round(i / every)), len(sc.thumbs) - 1), int(min(p[0] for p in g)))
    rep["sharp"] = sharp
    if sharp is None or sharp < PIC_SHARP:
        why.append(f"its pictures match the originals {PIC_AWAY_S:g} s away nearly as well (by {sharp or 0:.3f})")
    still = wander < WANDER_MIN
    if still:
        why.append(f"the camera held still: it wandered {wander:.2f} px")
    elif not (crop < PIC_STEADY * wander and crop < CROP_MAX):
        why.append(f"the crop wanders {crop:.2f} px, the camera {wander:.2f} px")
    rep["accepted"] = not why
    rep["still"] = still and len(why) == 1           # all else a replay's: told from footage filmed again it cannot be
    rep["why"] = "; ".join(why)
    return rep


# ---- annotations drawn in editing --------------------------------------------------------------
ANNOT_BLOCKS = 12      # blocks of the scan (BLOCK x BLOCK) an annotation's strokes cover, at least ...
ANNOT_EXTENT = 8       # ... its box this many blocks long or longer ...
ANNOT_FILL = 0.5       # ... and its strokes fill at most this share of its box: a stroke, not a filled shape ...
ANNOT_HALF = 2.5       # ... nor thicker than this many blocks from its middle to its edge
ANNOT_END = 2          # frames: strokes that go within this of each other belong to one annotation
ANNOT_STAND = 30.0     # grey levels: a white or grey annotation stands this far above the picture round it, at least
ANNOT_ONCE = 0.9       # this share of its blocks, at least, hold ink nowhere else in the clip for long


def annotations(sc, same=None, starts=(), rejected=None):
    """Strokes that stay put on the screen for ANNOT_S, once, while the picture under them changes: the held ink of the
    scan (`events`) grouped by when it goes (within ANNOT_END frames) and by touching blocks. Kept where the group is a
    stroke (ANNOT_BLOCKS, ANNOT_EXTENT, ANNOT_FILL, and no thicker than ANNOT_HALF blocks either side of its middle: a
    point's blur disc held still is filled), is of a strong colour, or white on a dark picture (a still bright patch of
    a daylit scene -- a sky between walls, a reflection -- holds as well as ink does), the picture under it is not held
    (fewer than half its frames the same picture as the one before), it does not start at the start of a piece
    (`starts`: frames from 1, where a still scene would start to hold too), and its blocks hold ink nowhere else in the
    clip for long (ANNOT_ONCE). Each a dict: frames, t_s, box (x0, y0, x1, y1 in the clip's pixels), colour (r, g, b),
    drawn_s (how long its strokes took to appear), blocks, and marks (`_marked`). `rejected`, a list, is given each
    group of ANNOT_BLOCKS or more that failed, with why."""
    same = same_picture(sc) if same is None else same
    ev = np.asarray(sc.events, float)
    if not len(ev):
        return []
    hb, wb = sc.ink_share.shape
    k = BLOCK * sc.meta["scale"]
    n = sc.frames
    dark = np.asarray(sc.dark, bool)
    lasts = np.unique(ev[:, 2].astype(int))
    groups, cur = [], [lasts[0]]
    for v in lasts[1:]:
        if v - cur[-1] <= ANNOT_END:
            cur.append(v)
        else:
            groups.append(cur)
            cur = [v]
    groups.append(cur)
    starts = np.asarray(sorted(starts), int)
    out = []

    def no(why, first, last, box):
        if rejected is not None:
            rejected.append(dict(frames=[first + 1, last + 1], box=box, why=why))

    for g in groups:
        sel = ev[(ev[:, 2] >= g[0]) & (ev[:, 2] <= g[-1])]
        grid = np.zeros((hb, wb), bool)
        idx = sel[:, 0].astype(int)
        grid.flat[idx] = True
        lab, nl = ndimage.label(ndimage.binary_dilation(grid, np.ones((3, 3), bool)), np.ones((3, 3), int))
        which = lab.flat[idx]
        for c in range(1, nl + 1):
            mine = sel[which == c]
            if len(mine) < ANNOT_BLOCKS:
                continue
            ys, xs = np.divmod(mine[:, 0].astype(int), wb)
            bh, bw = ys.max() - ys.min() + 1, xs.max() - xs.min() + 1
            fill = len(mine) / float(bh * bw)
            first, last = int(mine[:, 1].min()), int(mine[:, 2].max())
            box = [float(xs.min() * k), float(ys.min() * k), float((xs.max() + 1) * k), float((ys.max() + 1) * k)]
            col = np.median(mine[:, 3:6], axis=0)
            colourful = float(col.max() - col.min()) >= 0.4 * float(col.max()) and float(col.max()) >= 100
            shape = np.zeros((bh + 2, bw + 2), bool)
            shape[ys - ys.min() + 1, xs - xs.min() + 1] = True
            half = float(ndimage.distance_transform_edt(shape).max())
            if max(bh, bw) < ANNOT_EXTENT:
                no(f"too small: {bh} x {bw} blocks", first, last, box)
                continue
            stroke = fill <= ANNOT_FILL and half <= ANNOT_HALF
            if not stroke and not colourful:
                no(f"not a stroke ({bh} x {bw} blocks, fill {fill:.2f}, {half:.1f} blocks from its middle to its edge) "
                   "and not of a strong colour (a sticker)", first, last, box)
                continue
            begun = int(np.median(mine[:, 1]))
            secs = float(sc.t[last] - sc.t[begun] + _frame_s(sc))
            if not ANNOT_S[0] <= secs <= ANNOT_S[1] + 1.0:
                no(f"held {secs:.2f} s", first, last, box)
                continue
            if not colourful and float(np.mean(dark[first:last + 1])) < 0.5:
                no("white or grey on a daylit picture", first, last, box)
                continue
            if float(np.mean(same[first:last + 1])) >= 0.5:
                no("the picture under it is held", first, last, box)
                continue
            stand = _stands_out(sc, ys, xs, (first + last) // 2)
            skyish = colour_name(col) in ("blue", "cyan")    # the sky's and the sea's colours, held to it as white is
            if (not colourful or skyish) and stand < ANNOT_STAND:   # (a sticker among stickers has its fellows round it)
                no(f"it does not stand out from the picture round it ({stand:.0f} grey levels over it)", first, last, box)
                continue
            if not colourful and _own_disc(sc, box, first, last):
                no("a bright point's own blur disc, held still: as wide as the stroke's box", first, last, box)
                continue
            if len(starts) and np.min(np.abs(starts - (first + 1))) <= ANNOT_END:
                no("starts where a piece starts", first, last, box)
                continue
            frac = (last - first + 1) / n
            once = float(np.mean((sc.long_held[ys, xs] == 0) & (sc.ink_share[ys, xs] <= frac + 0.05)))
            if once < ANNOT_ONCE:
                no(f"its place holds ink elsewhere in the clip ({once:.2f} once)", first, last, box)
                continue
            out.append(dict(frames=[first + 1, last + 1], t_s=[float(sc.t[first]), float(sc.t[last])],
                            seconds=float(sc.t[last] - sc.t[first] + _frame_s(sc)), box=box,
                            colour=[float(v) for v in col], colour_name=colour_name(col),
                            drawn_s=float(np.percentile(sc.t[mine[:, 1].astype(int)], 90)
                                          - np.percentile(sc.t[mine[:, 1].astype(int)], 10)),
                            kind="stroke" if stroke else "sticker",
                            blocks=int(len(mine)), fill=float(fill), half_blocks=half, once=once,
                            marks=_marked(sc, box, first, last)))
    return sorted(out, key=lambda a: a["frames"][0])


def _stands_out(sc, ys, xs, i):
    """How far an annotation's strokes stand above the picture round them on frame i: the median of its thumbnail pixels
    less the 90th percentile of a ring of pixels one to three away (on a dark picture each thumbnail pixel is its
    block's brightest, so a thin stroke keeps its brightness). Ink drawn on a picture stands far above it; a feature of
    the scene held still -- a cloud's edge under a camera at rest -- does not."""
    th = thumb_at(sc, i).astype(np.float32)
    k = sc.meta.get("thumb_block", THUMB) / float(BLOCK)
    S = np.zeros(th.shape, bool)
    S[np.minimum((ys / k).astype(int), th.shape[0] - 1), np.minimum((xs / k).astype(int), th.shape[1] - 1)] = True
    ring = ndimage.binary_dilation(S, iterations=3) & ~ndimage.binary_dilation(S, iterations=1)
    if not ring.any():
        return 0.0
    return float(np.median(th[S]) - np.percentile(th[ring], 90))


def _own_disc(sc, box, first, last):
    """Whether a ring of held ink is a point's own blur disc (a defocused point's disc is a ring, and a replay enlarges
    it): on most frames of its life the brightest point inside its box has a disc at least half as wide as the box."""
    x0, y0, x1, y1 = box
    side = min(x1 - x0, y1 - y0)
    wide = seen = 0
    for i in range(first, last + 1):
        P = np.asarray(sc.points[i], float)
        P = P[np.isfinite(P[:, 0]) & (P[:, 0] >= x0) & (P[:, 0] <= x1) & (P[:, 1] >= y0) & (P[:, 1] <= y1)]
        if not len(P):
            continue
        p = P[np.argmax(P[:, 2])]
        seen += 1
        wide += 2.0 * math.sqrt(p[3] / math.pi) >= 0.5 * side
    return seen > 0 and wide >= 0.5 * seen


def colour_name(rgb):
    """A plain name for a stroke's colour: white, or its hue."""
    r, g, b = (float(v) for v in rgb)
    hi, lo = max(r, g, b), min(r, g, b)
    if hi - lo < 0.3 * hi:
        return "white" if hi >= 150 else "grey"
    import colorsys
    h = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[0] * 360
    for edge, name in ((10, "red"), (45, "orange"), (70, "yellow"), (160, "green"), (200, "cyan"), (255, "blue"),
                       (290, "purple"), (335, "pink"), (361, "red")):
        if h < edge:
            return name
    return "red"


def _marked(sc, box, first, last):
    """The point an annotation marks: the brightest compact point (`sc.points`) inside its box on the first frames
    after it is gone (its own strokes are bright too), else on the last frames before it was drawn, else the nearest to
    the box's centre there: (x, y) in the clip's pixels, the frame, and whether it was inside. None where those frames
    have no point."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for i in [j for j in range(last + 1, last + 4) if j < sc.frames] + [j for j in range(first - 1, first - 4, -1) if j >= 0]:
        P = np.asarray(sc.points[i], float)
        P = P[np.isfinite(P[:, 0])]
        if not len(P):
            continue
        inside = [p for p in P if x0 <= p[0] <= x1 and y0 <= p[1] <= y1]
        p = max(inside, key=lambda p: p[2]) if inside else min(P, key=lambda p: math.hypot(p[0] - cx, p[1] - cy))
        return dict(x=float(p[0]), y=float(p[1]), frame=int(i) + 1, inside=bool(inside))
    return None


# ---- the pieces ----------------------------------------------------------------------------------
KINDS = {"original": "original footage", "card": "a title card", "blank": "a blank picture, held",
         "held": "a held picture", "replay": "a replay", "slowed": "slowed"}


def pieces(sc, held, cut_rows, slow, reps):
    """The clip as a run of pieces, in order, every frame in one: original footage (split at each cut), title cards,
    blank and held pictures, replays (with what they replay) and slowed stretches (a slowed stretch inside a replay is
    the replay's). Each a dict: kind, frames, t_s, and for a replay `of` (frames), slowed_by, enlarged_by; for a slowed
    stretch k; `after_card` where footage follows a title card."""
    n = sc.frames
    kind = np.array(["original"] * n, dtype=object)
    ref = np.full(n, -1)
    for j, r in enumerate(reps):
        a, b = r["replay_frames"]
        kind[a - 1:b], ref[a - 1:b] = "replay", j
    for j, s in enumerate(slow):
        a, b = s["frames"]
        sl = slice(a - 1, b)
        free = kind[sl] == "original"
        kind[sl] = np.where(free, "slowed", kind[sl])
        ref[sl] = np.where(free, j, ref[sl])
    for j, h in enumerate(held):
        a, b = h["frames"]
        kind[a - 1:b], ref[a - 1:b] = h["kind"], j
    seg = np.zeros(n, int)
    for c in cut_rows:
        if c["kind"] == "cut":
            seg[c["frame"] - 1:] += 1
    out = []
    i = 0
    while i < n:
        j = i
        while j + 1 < n and kind[j + 1] == kind[i] and ref[j + 1] == ref[i] and seg[j + 1] == seg[i]:
            j += 1
        p = dict(kind=str(kind[i]), frames=[i + 1, j + 1], t_s=[float(sc.t[i]), float(sc.t[j])])
        if i and seg[i] != seg[i - 1]:
            p["cut_before"] = True
        if kind[i] == "replay":
            r = reps[ref[i]]
            p.update(of=r["orig_frames"], slowed_by=r["slowed_by"], enlarged_by=r["enlarged_by"], how=r["how"])
        elif kind[i] == "slowed":
            p.update(k=slow[ref[i]]["k"])
        out.append(p)
        i = j + 1
    # a sliver of "original" footage (under SLIVER_S) with a replay or a slowed stretch beside it and nothing but edited
    # pieces or the clip's ends round it is that piece's (its point was lost for a frame or two at its edge)
    k = 0
    while k < len(out):
        p = out[k]
        nb = [q for q in (out[k - 1] if k else None, out[k + 1] if k + 1 < len(out) else None) if q is not None]
        moving = [q for q in nb if q["kind"] in ("replay", "slowed")]
        if (p["kind"] == "original" and p["t_s"][1] - p["t_s"][0] + _frame_s(sc) < SLIVER_S and moving
                and all(q["kind"] != "original" for q in nb)):
            q = moving[0]
            q["frames"] = [min(q["frames"][0], p["frames"][0]), max(q["frames"][1], p["frames"][1])]
            q["t_s"] = [min(q["t_s"][0], p["t_s"][0]), max(q["t_s"][1], p["t_s"][1])]
            del out[k]
            continue
        k += 1
    for a, b in zip(out[:-1], out[1:]):
        if a["kind"] == "card" and b["kind"] == "original":
            b["after_card"] = True
    # a slowed stretch beside a replay, or starting within SLOW_CONTEXT_S of a title card's end, is an editor's slowed
    # replay; one with neither may as well be the camera's pictures coming slower (a phone in low light, a sensor's
    # stream at half its rate), and is read as footage
    cards = [p["t_s"][1] for p in out if p["kind"] == "card"]
    for k, p in enumerate(out):
        if p["kind"] == "slowed":
            nb = [out[j]["kind"] for j in (k - 1, k + 1) if 0 <= j < len(out)]
            p["edited"] = "replay" in nb or any(0 <= p["t_s"][0] - e <= SLOW_CONTEXT_S for e in cards)
    return out


SLOW_CONTEXT_S = 5.0   # s: a slowed stretch that starts this soon after a title card is an editor's


SLIVER_S = 0.3         # s: a piece of footage this short between edited pieces belongs to the replay beside it


def _frames(a, b):
    return f"frame {a}" if a == b else f"frames {a}-{b}"


def _and(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + (", and " if len(items) > 2 else " and ") + items[-1]


def times(x):
    """A factor in words: "2.5 times", "about 2 times"."""
    return f"{x:.1f} times" if abs(x - round(x)) > 0.05 else f"{round(x):.0f} times"


def footage(p):
    """Whether a piece is footage to measure: original, or slowed with no sign of an editor (`pieces`)."""
    return p["kind"] == "original" or (p["kind"] == "slowed" and not p.get("edited"))


def first_sentence(pcs, n):
    """The sentence a person reads first: which frames are the original footage to measure. Footage pieces with no
    cut between them are named as one stretch; past four stretches the rest are counted."""
    if len(pcs) == 1 and pcs[0]["kind"] == "original":
        return f"No edit was found: all {n} frames are one piece of footage, as far as these tests can tell."
    runs_ = []
    for p in pcs:
        if footage(p):
            if runs_ and runs_[-1][1] == p["frames"][0] - 1 and not p.get("cut_before"):
                runs_[-1][1] = p["frames"][1]
            else:
                runs_.append(list(p["frames"]))
    if not runs_:
        return "No frames of original footage were found: every frame is a card, a held picture, a replay or slowed."
    if len(runs_) == 1 and runs_[0] == [1, n]:
        return f"All {n} frames are footage to measure; the table below lists what else was found in them."
    named = [_frames(*r) for r in runs_[:4]]
    if len(runs_) > 4:
        named.append(f"{len(runs_) - 4} more stretches the table lists")
    return f"Measure {_and(named)}: {'that is' if len(runs_) == 1 else 'those are'} the original footage."


def describe(p):
    """One piece in a short phrase."""
    f = _frames(*p["frames"])
    if p["kind"] == "replay":
        how = []
        if abs(p["enlarged_by"] - 1) > 0.05:
            how.append(f"enlarged {times(p['enlarged_by'])}")
        if abs(p["slowed_by"] - 1) > 0.05:
            how.append(f"slowed {times(p['slowed_by'])}" if p["slowed_by"] > 1 else f"sped up {times(1 / p['slowed_by'])}")
        else:
            how.append("at the original speed")
        return f"{f} replay {_frames(*p['of'])}, {_and(how)}"
    if p["kind"] == "slowed":
        if p.get("edited"):
            return (f"{f} show each picture {times(p['k'])} as long as the rest of the video does. They come after a title "
                    "card or a replay, so they were most likely slowed in editing")
        return (f"{f} show each picture {times(p['k'])} as long as the rest of the video does. The camera's own "
                "pictures may have come that much slower, or they were slowed in editing")
    if p["kind"] == "original":
        return f"{f} are original footage" + (". They come after a title card, so they may replay footage that was not "
                                              "matched" if p.get("after_card") else "")
    return f"{f} are {KINDS[p['kind']]}"


# ---- the stage ---------------------------------------------------------------------------------
def measure(video, info=None, out=None, progress=None, stop=None, sc=None, figure=True, keep=False, fresh=False):
    """The stage: the scan (unless `sc` is given) and every reading of it, as a `report.Found` whose fields hold the
    pieces, the cuts, the held pictures, the slowed stretches, the replays and the annotations; `carry` is the Scan.

    `keep`: the reading is taken from the storage folder where this version of `edits` read the same file before
    (`kept`), and kept there where it was read now (`keep_reading`); `carry` is then the scan's times and changes alone,
    which the figure draws. `fresh` reads the video again all the same (and keeps that)."""
    found = kept(video) if keep and not fresh and sc is None else None
    if found is None:
        found = read_scan(sc if sc is not None else scan(video, info, progress, stop))
        if keep:
            keep_reading(video, found)
    if out:
        found.files.append(write(f"{out}_edits.json", found.fields))
        if figure:
            found.files.append(timeline(f"{out}_edits.png", found.carry, found.fields))
    return found


def read_scan(sc):
    """Every reading of a scan (`measure`), as a `report.Found` with no files; `carry` is the Scan."""
    from .report import Found
    n, fps = sc.frames, sc.meta["fps"]
    same = same_picture(sc)
    static = static_mask(sc)
    held = holds(sc, same, static)
    cut_rows = cuts(sc, same, static, held)
    # annotations first, against the held pictures' edges alone: a change where an annotation appears or goes is the
    # annotation, and one at a held picture's edge is the held picture's join -- neither is a cut of its own; then an
    # annotation that starts at a cut that remains starts with a new shot (a still scene starts to hold there too)
    starts = {1} | {h["frames"][0] for h in held} | {h["frames"][1] + 1 for h in held}
    ann = annotations(sc, same, sorted(starts))
    edges = starts | {a["frames"][0] for a in ann} | {a["frames"][1] + 1 for a in ann}
    for c in cut_rows:
        if c["kind"] == "cut" and any(abs(c["frame"] - e) <= ANNOT_END for e in edges if e > 1):
            c["kind"] = "edge"
    true_cuts = [c["frame"] for c in cut_rows if c["kind"] == "cut"]
    ann = [a for a in ann if not any(abs(a["frames"][0] - f) <= ANNOT_END for f in true_cuts)]
    slow = slowed(sc, same, held)
    blank = runs(blanks(sc, static))
    breaks = [(h["frames"][0] - 1, h["frames"][1] - 1) for h in held] + [(int(a), int(b)) for a, b in blank]
    breaks += [(c["frame"] - 1, c["frame"] - 1) for c in cut_rows if c["kind"] == "cut"]
    track = point_track(sc, static)
    stretches = point_stretches(sc, track, breaks)
    stops = np.zeros(n, bool)
    for a, b in breaks:
        stops[a:b + 1] = True
    reps, tried = replays_by_point(sc, track, stretches, stops)
    # and by the pictures (daytime footage), where the point found none: its replays come first
    near = int(round(SLIVER_S * fps))                 # (a replay's edge frames, where its point was lost, are its own)
    pic, pic_tried = replays_by_picture(sc, static, stops, held, cut_rows, blank,
                                        [(r["replay_frames"][0] - 1 - near, r["replay_frames"][1] - 1 + near) for r in reps])
    pic = _joined(sc, [{k: list(v) if isinstance(v, list) else v for k, v in r.items()
                        if k not in ("pairs", "corner", "why", "still")} for r in pic], stops)
    for r in pic:
        r["orig_frames"] = [_frame_at(sc, r["orig_t"][0]), _frame_at(sc, r["orig_t"][1])]
        r["replay_frames"] = [_frame_at(sc, r["replay_t"][0]), _frame_at(sc, r["replay_t"][1])]
    sc.picture_tried = pic_tried                      # for a study of the method; not a finding
    reps = sorted(reps + pic, key=lambda r: r["replay_t"][0])
    pcs = pieces(sc, held, cut_rows, slow, reps)
    for r in reps:
        r.pop("accepted", None)
    head = first_sentence(pcs, n)
    fields = dict(frames=n, duration_s=float(sc.t[-1] + _frame_s(sc)), times_from=sc.meta["times_from"],
                  scan_size=[sc.meta["w"], sc.meta["h"]], first=head, pieces=pcs,
                  original=[p["frames"] for p in pcs if p["kind"] == "original"],
                  cuts=[c for c in cut_rows if c["kind"] == "cut"],
                  changes=[c for c in cut_rows if c["kind"] != "cut"], held=held, slowed=slow, replays=reps,
                  annotations=ann, point_stretches=[[int(a) + 1, int(b) + 1] for a, b in stretches],
                  pairs_tried=len(tried), pictures_followed=len(pic_tried), repeats=int(same.sum()))
    result = {"pieces": head}
    others = [describe(p) for p in pcs if p["kind"] != "original" or p.get("after_card")]
    if others:
        result["the rest"] = "; ".join(others)
    if ann:
        result["annotations"] = "; ".join(annotation_said(a) for a in ann)
    npw = []
    if len(stretches) < 2:
        npw.append(("replays by a point's path", "fewer than two stretches of a bright point on a dark sky, "
                                                 f"{STRETCH_S:g} s or longer: a replay is not looked for that way"))
    still = [r for r in pic_tried if r.get("still")]
    if still:
        npw.append(("replays by the picture", f"{len(still)} later stretch(es) look like earlier footage, but the camera held "
                                              "still there, and a replay cannot be told from the same view filmed again"))
    untested = [c for c in cut_rows if c["kind"] == "untested"]
    if untested:
        npw.append(("cuts", f"{len(untested)} change(s) of the whole picture could not be tested for a pan or zoom: the "
                            "picture had too little detail on a side"))
    notes = []
    if ann:
        notes.append("An annotation drawn round or pointing at a place tells you which object the sender means.")
    return Found("edits", result, fields, no_power=npw, notes=notes, carry=sc)


# ---- the reading kept per video (IDEAS AM24) ------------------------------------------------------
READING = 1            # bumped by hand where a change outside this file changes what `measure` reads (the frames ffmpeg
                       # gives, `forensics.probe`'s rate); any change to this file changes `reading_version` by itself
KEPT_DIR = "readings"  # the storage folder's folder for what a stage keeps of a video between runs ...
KEPT = "edits"         # ... and `edits`' own folder in it
HEAD_TAIL = 1 << 20    # bytes: a video's content is known by its first and last this many bytes (and its size)


def reading_version():
    """The version of the edit reading: READING, the package's version and a hash of this file -- so that a reading
    kept by another `edits` is never taken for this one's."""
    global _VERSION
    if _VERSION is None:
        from . import __version__
        try:
            src = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16]
        except OSError:                              # no source to read (a frozen build): the version alone
            src = "-"
        _VERSION = f"{READING}/{__version__}/{src}"
    return _VERSION


_VERSION = None


def identity(video):
    """What a kept reading is held to: the file's size, its time of change and a hash of its first and last HEAD_TAIL
    bytes -- another file, or the same file changed, is read again. None where the file cannot be read."""
    p = Path(video)
    try:
        st = p.stat()
        h = hashlib.sha256(str(st.st_size).encode())
        with open(p, "rb") as f:
            h.update(f.read(HEAD_TAIL))
            if st.st_size > HEAD_TAIL:
                f.seek(max(HEAD_TAIL, st.st_size - HEAD_TAIL))
                h.update(f.read(HEAD_TAIL))
    except OSError:
        return None
    return dict(bytes=int(st.st_size), modified=int(st.st_mtime_ns), content=h.hexdigest())


def kept_file(video):
    """Where a video's reading is kept: in the storage folder's readings/edits/, named for the file and its place (two
    files of one name in two folders each keep their own). Not among the frames, which `batch` removes when a unit is
    done: a reading is small (tens of kB) and is kept."""
    from . import storage
    p = Path(video)
    where = hashlib.sha256(str(p.resolve()).encode("utf-8", "surrogateescape")).hexdigest()[:10]
    return storage.home() / KEPT_DIR / KEPT / f"{p.name}.{where}.npz"


def kept(video):
    """The reading kept for this video (`keep_reading`), as a `report.Found` whose carry holds the scan's times and
    changes; None where there is none, or it is another file's, or the file changed, or another `edits` read it."""
    from .report import Found
    me = identity(video)
    f = kept_file(video)
    if me is None or not f.is_file():
        return None
    try:
        with np.load(f, allow_pickle=False) as z:      # closed at once: Windows cannot replace an open file
            head = json.loads(str(z["head"]))
            if head.get("reading") != reading_version() or any(head.get(k) != v for k, v in me.items()):
                return None
            got = json.loads(str(z["found"]))
            t, diff = np.asarray(z["t"], float), np.asarray(z["diff"], float)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    sc = Scan(meta=dict(head["meta"], kept=str(f)), t=t, diff=diff)
    return Found("edits", got["result"], got["fields"], no_power=got["no_power"], notes=got["notes"], carry=sc)


def keep_reading(video, found):
    """Keep a reading (`measure`'s Found, its carry the Scan) for this video, for the next `run` or `edits` of it:
    the result, fields, no-power lines and notes, and the scan's times and changes (for the figure), with the file's
    `identity` and the `reading_version`. Written whole, then put in place; nothing where it cannot be written."""
    me = identity(video)
    if me is None:
        return None
    sc = found.carry
    f = kept_file(video)
    head = dict(format="mcdonald-edits/1", video=Path(video).name, reading=reading_version(),
                meta=dict(fps=sc.meta["fps"], frames=sc.frames), **me)
    body = dict(result=found.result, fields=found.fields, no_power=[list(x) for x in found.no_power], notes=found.notes)
    tmp = f.with_name(f"{f.name}.{os.getpid()}-{threading.get_ident()}.npz")
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(tmp, head=json.dumps(head), found=json.dumps(body, default=_plain), t=np.asarray(sc.t, float),
                            diff=np.asarray(sc.diff, float))
        os.replace(tmp, f)
    except (OSError, TypeError, ValueError):            # a reading not kept is read again next time: never a failure
        return None
    finally:
        tmp.unlink(missing_ok=True)
    return f


def _plain(x):
    """A numpy number as Python's (json's `default`)."""
    if isinstance(x, np.generic):
        return x.item()
    raise TypeError(f"{type(x).__name__} is not kept")


def annotation_said(a):
    m = a.get("marks")
    where = ""
    if m:
        where = (f", round or at the point at ({m['x']:.0f}, {m['y']:.0f})" if m["inside"]
                 else f", nearest the point at ({m['x']:.0f}, {m['y']:.0f})")
    drawn = f", drawn over {a['drawn_s']:.1f} s" if a["drawn_s"] >= 0.15 else ""
    x0, y0, x1, y1 = a["box"]
    article = "an" if a["colour_name"][0] in "aeiou" else "a"
    return (f"{_frames(*a['frames'])} ({a['t_s'][0]:.1f}-{a['t_s'][1]:.1f} s): {article} {a['colour_name']} {a.get('kind', 'stroke')} in the box "
            f"({x0:.0f}, {y0:.0f})-({x1:.0f}, {y1:.0f}){drawn}{where}")


def write(path, fields):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(fields, f, indent=1)
    return path


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def said(f):
    """What the command prints for a person."""
    L = [f["first"]]
    for p in f["pieces"]:
        L.append(f"  {p['t_s'][0]:7.2f}-{p['t_s'][1]:7.2f} s  {describe(p)}")
    for c in f["cuts"]:
        L.append(f"a cut at frame {c['frame']} ({c['t_s']:.2f} s): the whole picture changes, and no pan or zoom of the "
                 f"picture before gives the next (best match {c['ncc']:.2f}). An edit, or the camera switching between "
                 "its own cameras")
    for a in f["annotations"]:
        L.append("annotation: " + annotation_said(a))
    if f["annotations"]:
        L.append("An annotation drawn round or pointing at a place tells you which object the sender means.")
    return L


# ---- the figure ----------------------------------------------------------------------------------
PIECE_COLOURS = {"original": "#2166ac", "card": "#e08000", "blank": "#898781", "held": "#8e44ad",
                 "replay": "#d73027", "slowed": "#00cec9"}


def timeline(path, sc, f):
    """The clip's pieces along its time, with the change from frame to frame under them: each replay joined to the
    footage it repeats, each cut a line, each annotation a mark."""
    from . import figures as fg
    plt = fg.setup()
    t = np.asarray(sc.t, float)
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(fg.FigureSize.NOTE, 4.6), sharex=True, layout="constrained",
                                  gridspec_kw=dict(height_ratios=[1.0, 1.0]))
    seen = set()
    for p in f["pieces"]:
        a, b = p["t_s"]
        k = p["kind"]
        ax.barh(1.0, b - a + _frame_s(sc), left=a, height=0.5, color=PIECE_COLOURS[k], lw=0,
                label=KINDS[k][0].upper() + KINDS[k][1:] if k not in seen else None)
        seen.add(k)
        if k == "replay":
            oa, ob = (t[p["of"][0] - 1], t[p["of"][1] - 1])
            ax.barh(0.0, ob - oa, left=oa, height=0.3, color=PIECE_COLOURS["replay"], alpha=0.35, lw=0,
                    label="The footage a replay repeats" if "of" not in seen else None)
            seen.add("of")
            ax.plot([oa, a], [0.15, 0.75], color=PIECE_COLOURS["replay"], lw=0.8)
            ax.plot([ob, b], [0.15, 0.75], color=PIECE_COLOURS["replay"], lw=0.8)
    for i, a in enumerate(f["annotations"]):
        ax.plot([a["t_s"][0], a["t_s"][1]], [1.55, 1.55], color="#0b0b0b", lw=3,
                label="An annotation drawn on the picture" if i == 0 else None)
    for i, c in enumerate(f["cuts"]):                 # the cuts drawn only through the bars: the legend's room is above
        ax.vlines(c["t_s"], -0.4, 1.8, color="#0b0b0b", lw=0.8, ls=":", label="A cut" if i == 0 else None)
    ax.set_ylim(-0.5, 3.4)
    ax.set_yticks([])
    ax.set_xlim(t[0], t[-1] + _frame_s(sc))
    ax.set_title("The video's pieces")
    ax.legend(loc="upper center", ncol=3)
    d = np.asarray(sc.diff, float)
    ax2.semilogy(t, np.maximum(d, 1e-3), color="#2166ac", lw=0.8)
    ax2.set_ylim(1e-3, max(1.0, float(np.nanmax(d)) * 3 if np.isfinite(d).any() else 1.0))
    ax2.set_xlim(t[0], t[-1] + _frame_s(sc))
    ax2.set_xlabel("Time in the video (s)")
    ax2.set_ylabel("Change (grey levels)")
    ax2.set_title("Change from the frame before")
    fg.save(fig, path, dpi=150, quiet=True)
    plt.close(fig)
    return str(path)


# ---- `run`'s guard -------------------------------------------------------------------------------
def guard(fields, n0, n1):
    """What a run over frames n0-n1 needs from the video's pieces (`measure`'s fields): None where its frames lie in
    footage (`footage`: original, or slowed with no sign of an editor; a held picture or a blank inside it is the
    survey's, which reads repeated frames) with no cut among them, else (a result line, [needs]): where they cross a
    cut or the edge of a card, a replay or an editor's slowed stretch, or lie in one of those (a replay's original
    named; a slowed stretch's k). A cut counts only in a video that shows an editor's hand somewhere."""
    pcs = [p for p in fields["pieces"] if p["frames"][1] >= n0 and p["frames"][0] <= n1]
    editor = lambda p: p["kind"] in ("card", "replay") or (p["kind"] == "slowed" and p.get("edited"))   # noqa: E731
    edited = [p for p in pcs if editor(p)]
    # a cut counts where the video shows an editor's hand somewhere (a card, a replay, an editor's slowed stretch): in
    # a sensor's own video a change no pan or zoom gives is more often its camera jumping or switching
    cut = [p for p in pcs[1:] if p.get("cut_before")] if any(editor(p) for p in fields["pieces"]) else []
    if not pcs or (not edited and not cut):
        return None
    orig = [p for p in fields["pieces"] if p["kind"] == "original"]
    best = max(orig, key=lambda p: p["frames"][1] - p["frames"][0]) if orig else None
    span = _frames(n0, n1)
    needs = []
    if not (len(pcs) == 1 and pcs[0] in edited):
        at = sorted({p["frames"][0] for p in cut} | {p["frames"][0] for p in edited if p["frames"][0] > n0}
                    | {p["frames"][1] + 1 for p in edited if p["frames"][1] < n1})
        joins = _and(f"frame {f}" for f in at)
        line = (f"the {span} measured cross a join of the video's edit at {joins}: "
                + "; ".join(describe(p) for p in pcs))
        if best:
            needs.append(f"one piece of original footage to measure, such as {_frames(*best['frames'])}: {span} "
                         f"cross a join of the video's edit at {joins}")
        else:
            needs.append(f"one piece of footage to measure: {span} cross a join of the video's edit at {joins}")
    else:
        p = edited[0]
        line = f"the {span} measured: " + describe(p)
        if p["kind"] == "replay":
            needs.append(f"the original of these frames, {_frames(*p['of'])}: {span} replay them"
                         + (f", enlarged {times(p['enlarged_by'])}" if abs(p['enlarged_by'] - 1) > 0.05 else "")
                         + (f", slowed {times(p['slowed_by'])}" if abs(p['slowed_by'] - 1) > 0.05 else ""))
        elif p["kind"] == "slowed":
            needs.append(f"the original footage of these frames, or every rate divided by {p['k']:.1f}: {span} show "
                         f"each picture {times(p['k'])} as long as the rest, slowed in editing")
        else:
            needs.append(f"frames of footage, such as {_frames(*best['frames'])}: {span} are {KINDS[p['kind']]}"
                         if best else f"frames of footage: {span} are {KINDS[p['kind']]}")
    return line, needs


# ---- the command ---------------------------------------------------------------------------------
def main():
    import argparse
    from . import clip as vclip
    from . import forensics as vf
    from .report import emit, inputs_of, said_to_stderr
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", metavar="DIR", help="case directory for results (default: ./<tag>, or $MCDONALD_CASES/<tag>)")
    ap.add_argument("--no-figure", action="store_true", help="leave out the timeline figure")
    ap.add_argument("--fresh", action="store_true",
                    help="read every frame again, even where this video's reading is kept from an earlier run (the "
                         "storage folder keeps each video's reading, for this version of mcdonald; a changed file is "
                         "read again anyway)")
    ap.add_argument("--json", action="store_true",
                    help="print the measurement as JSON on stdout, its numbers as fields (the envelope every command "
                         "prints); everything else goes to stderr")
    args = ap.parse_args()
    with said_to_stderr(args.json) as lines:
        video, tag, _ = vf.resolve(args.video)
        clip = vclip.Clip(video, None, extract=False)
        out = vclip.out_prefix(args.out, tag)
        print(f"{video.name}: {clip.W}x{clip.H}, {clip.fps:.3f} fps")
        found = measure(video, clip.info, out=out, figure=not args.no_figure, keep=True, fresh=args.fresh)
        if found.carry.meta.get("kept"):             # on stderr alone: what the command says is the same either way
            print(f"the reading kept from an earlier run, in {found.carry.meta['kept']} (--fresh reads every frame "
                  "again)", file=sys.stderr)
        print("\n".join(said(found.fields)))
        for w in found.no_power:
            print(f"no power: {w[0]}: {w[1]}")
        for f in found.files:
            print(f"wrote {f}")
    if args.json:
        emit(found.envelope("edits", inputs_of(args), clip, said=lines, exit_code=0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


_GUARDED = {}          # (path, bytes, modified) -> the fields of its `measure`: a window's run asks again and again


def guarded(video, n0, n1, progress=None, stop=None):
    """`run`'s look at the video's edit: the whole video measured (once a file: kept for the process, and in the storage
    folder for the next one, `measure(keep=True)`), and a `Found`
    for the case where frames n0-n1 cross a join or lie in a replay, a slowed stretch or a held picture (`guard`);
    None where they lie in one piece of original footage, so that the case is as it would be without it."""
    from .report import Found
    p = Path(video)
    st = p.stat()
    key = (str(p.resolve()), st.st_size, st.st_mtime_ns)
    if key not in _GUARDED:
        f = measure(video, progress=progress, stop=stop, keep=True)
        _GUARDED.clear()
        _GUARDED[key] = f.fields
    fields = _GUARDED[key]
    g = guard(fields, int(n0), int(n1))
    if g is None:
        return None
    line, needs = g
    return Found("edits", {"pieces": fields["first"], "frames measured": line}, dict(fields, measured=[int(n0), int(n1)]),
                 needs=needs, notes=[f"The video is edited: {fields['first']}"])
