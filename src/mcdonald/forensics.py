"""Shared measurement routines: masks, registration, layers, cadence, detection.

Everything here was first worked out on one clip (DOW-UAP-PR144) and then made
independent of it: any frame size, any frame range, coloured or white symbology,
bright or dark objects. `mcdonald.layers` and `mcdonald.integrity` are the two
tools built on it.

Traps these routines are built around (each one cost a wrong number once)
- A static pattern (sensor fixed-pattern noise, codec blocking, symbology)
  correlates at zero shift. Exclude a zone about zero, and reject peaks on the
  rim of that zone: they are not verified maxima.
- Same-position windowed cross-correlation under-reads large shifts (overlap
  taper). Search for a whole template instead; it has no taper.
- Many sensor clips repeat frames and catch up with a double step. Never use
  per-frame differences as rates; average over >= 1 s of wall-clock time.
- A pixel-darkness mask for redaction blocks swallows the dark sharpening halo
  of a bright object over a dark scene. Blocks are large, static and dark.
- The corner brackets of turret symbology mark the NEXT field of view. Fit a
  zoom ratio from the imagery (zoom_fit), never from the brackets.
- "Striated" texture has a correlation peak much flatter along one direction
  (open sea: along the wave crests); "isotropic" texture does not (cloud, land).
  The two classes are tracked separately because layers at different ranges do
  not move together when the platform moves (PR144: 98 px/s apart).

Frame numbering, fps and shift conventions live in mcdonald.clip.
"""
import contextlib
import csv
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import fft as sfft, ndimage

from . import gpu
# Re-exported so tools can reach the whole measurement surface through one
# import, as they did when this was a single module.
from .progress import Ahead, Stopped, counted, pool_of, pooled, workers  # noqa: F401
from .clip import (EXIT_INPUT, EXIT_MISSING, EXIT_NOTHING, EXTRACTED, STUDIO, Clip, Levels,  # noqa: F401
                   MissingTool, NotAVideo, Stop, case_dir, chroma_of, cost_text, grey_of, named, out_prefix, probe,
                   require_ffmpeg, resolve)


# ---- what is not scene: symbology, redaction blocks, captions --------------------------
def scene_sd(g):
    h, w = g.shape
    return float(g[h // 6:5 * h // 6, w // 6:5 * w // 6].std())


def _sample(clip, n):
    """One frame of static_masks' sample: its grey, whether each pixel has a colour cast (as a bool: what the
    stack is asked, at a quarter of the room), and its colours."""
    rgb = clip.rgb(int(n))
    return grey_of(rgb), chroma_of(rgb) > 40, rgb.astype(np.uint8)


TINT_FIFTH = 0.2        # `static_masks`: of the sampled frames' pixels, the brightest share the tint test looks at ...
TINT_SHARE = 0.5        # ... and the share of those with a colour cast above which the cast is the picture's tint


def static_masks(clip, n_sample=40, progress=None, threads=None):
    """Masks that hold for the whole clip, from an even sample of its frames.
    blocks: large regions that are dark in nearly every frame (redaction).
    graphics: pixels that keep a colour cast, or stay put and sharp, while the
    scene changes (burned-in symbology of any colour). A cast that follows the
    picture's own brightness (`tinted`: most of the brightest fifth carries it)
    is the picture's tint, not symbology, and is not masked here or by
    `frame_mask`.
    The frames are read, and the stack reduced in blocks of columns, on `threads` threads of
    this process (a worker for every CPU, as memory allows, if not said): reading a picture
    and numpy's reductions let go of the interpreter while they work, and each frame and each
    block is the same arithmetic whichever thread does it."""
    ns = np.linspace(clip.n0, clip.n1, min(n_sample, clip.n1 - clip.n0 + 1)).astype(int)
    threads = threads or workers(None, clip.W * clip.H) or 1
    gs, ch, cols = [], [], []
    with ThreadPoolExecutor(min(threads, len(ns))) as ex:
        if progress:
            progress("Static masks", 0, len(ns))
        for i, (g, c, col) in enumerate(ex.map(lambda n: _sample(clip, n), ns), 1):
            gs.append(g)
            ch.append(c)
            cols.append(col)
            if progress:
                progress("Static masks", i, len(ns))
    gs = np.stack(gs)
    sd = np.array([scene_sd(g) for g in gs])
    live = sd > 0.5 * np.median(sd)                      # leave flat calibration frames out
    gs, ch = gs[live], np.stack([c for c, ok in zip(ch, live) if ok])
    kept = np.stack([c for c, ok in zip(cols, live) if ok][::2])
    del cols
    # The reductions over the stack, in blocks of columns: each pixel's arithmetic is the same, and the
    # temporaries of std over forty 1080p frames are a gigabyte at once (2.6 GB peak, 1.6 in blocks).
    H, W = gs.shape[1:]
    dark, med, static, chroma = np.empty((H, W), bool), np.empty((H, W), gs.dtype), np.empty((H, W), bool), np.empty((H, W))
    ref = np.empty((H, W, 3))

    def colours(a):
        ref[:, a:a + 240] = np.median(kept[:, :, a:a + 240], 0)

    def reduce(a):
        s = slice(a, a + 240)
        dark[:, s] = (gs[:, :, s] < 5).mean(0) > 0.95        # redaction is black; a night sky is merely dark
        med[:, s] = np.median(gs[:, :, s], 0)
        static[:, s] = gs[:, :, s].std(0) < 2.0
        chroma[:, s] = ch[:, :, s].mean(0)
    with ThreadPoolExecutor(min(threads, -(-W // 240))) as ex:
        list(ex.map(colours, range(0, W, 240)))
        ref_rgb = ref.astype(np.float32)
        del kept, ref
        list(ex.map(reduce, range(0, W, 240)))
    lab, nl = ndimage.label(dark)
    if nl:
        size = ndimage.sum(dark, lab, np.arange(1, nl + 1))
        dark = np.isin(lab, 1 + np.nonzero(size >= 1500)[0])
    sharp = np.abs(med - ndimage.gaussian_filter(med, 4.0)) > 20
    still_scene = static[~dark].mean() > 0.3               # then "static and sharp" is the scene, not graphics
    colour = float(ch.mean()) > 0.2                        # a colour clip: colour is scene, not symbology
    # A tinted grey picture: the cast sits on the picture's own bright pixels (a colour balance off through an analog
    # chain or a re-encode), so most of the brightest fifth of the stack carries it. Symbology in colour is a few per
    # cent of the frame at most and cannot be most of its brightest fifth. PR051's upload (2026-10-28): 46-54 DN of
    # chroma on the terrain's bright band, 18.7 % of the frame -- under the colour rule's fifth -- and the chroma masks
    # took half the picture, the sharp parts first (`layers` kept 29 templates of 85).
    bright = gs >= np.percentile(gs, 100 * (1 - TINT_FIFTH))
    tinted = (not colour) and float(ch[bright].mean()) > TINT_SHARE
    graphics = ((chroma > 0.5) & (not colour) & (not tinted)) | (static & sharp & ~dark & (not still_scene))
    return {"blocks": ndimage.binary_dilation(dark, iterations=8),
            "graphics": ndimage.binary_dilation(graphics, iterations=4),
            "blocks_raw": dark, "graphics_raw": graphics, "ref_rgb": ref_rgb, "still_scene": bool(still_scene),
            "colour": bool(colour), "tinted": bool(tinted)}


def refine_graphics(clip, masks, moving, n_sample=40):
    """Symbology of any colour or opacity, from frames in which the scene
    sweeps the detector. Their temporal median smooths the scene away, so
    whatever is still sharp in it stays put on the screen. (A variance test
    misses dark, semi-transparent symbology: PR148's reticle varies by 3-6 DN
    as the sea passes under it.) Needed whenever the scene is still for part
    of the clip, because static_masks then cannot tell symbology from scenery."""
    if len(moving) < 20:
        return masks
    ns = [moving[i] for i in np.unique(np.linspace(0, len(moving) - 1, n_sample).astype(int))]
    med = np.median(np.stack([clip.grey(n) for n in ns]), 0)
    g = (np.abs(med - ndimage.gaussian_filter(med, 4.0)) > 20) & ~masks["blocks"]
    out = dict(masks)
    out["graphics_raw"] = masks["graphics_raw"] | g
    out["graphics"] = masks["graphics"] | ndimage.binary_dilation(g, iterations=4)
    return out


def overlay_level(masks, share=0.002, min_pixels=20):
    """The grey level the clip's symbology is drawn at: the median of its static pixels in the reference frame (the
    sample's median), where they are at least `share` of the frame; else that of the reference frame's sharp pixels,
    away from the blocks, on the side most of them are -- brighter or darker than round them. FLIR1's 2007 copy is
    noisy enough that no pixel holds within 2 DN over the exit's 66 frames: its static mask is 35 px of the picture's
    dark rim, and its grey symbology (150-195 DN on a 37-DN sky) is in none; the median frame still holds it sharp.
    None where neither has enough to say, or the clip is in colour (its symbology is told by colour)."""
    if masks.get("colour") or masks.get("ref_rgb") is None:
        return None
    ref = grey_of(masks["ref_rgb"])
    g = masks.get("graphics_raw")
    if g is not None and int(g.sum()) >= max(min_pixels, share * g.size):
        return float(np.median(ref[g]))
    top = ref - ndimage.gaussian_filter(ref, 4.0)
    sharp = (np.abs(top) > 20) & ~masks.get("blocks", np.zeros(ref.shape, bool))
    if int(sharp.sum()) < min_pixels:
        return None
    side = sharp & ((top > 0) if (top[sharp] > 0).mean() >= 0.5 else (top < 0))
    return float(np.median(ref[side]))


def overlay_polarity(masks):
    """+1 where the clip's symbology is brighter than the picture round it, -1 where darker, None where it cannot be
    told (`overlay_level` against the reference frame's median)."""
    lv = overlay_level(masks)
    if lv is None:
        return None
    return 1 if lv >= float(np.median(grey_of(masks["ref_rgb"]))) else -1


def stroke_step(H):
    """How wide a stroke of the overlay is taken to be at most, px, for a picture H rows high: 3 up to 576 rows (FLIR1's
    VCD copy blurs its 2-px lines to 4 at half height), 4 to 800, 5 above."""
    return 3 if H <= 576 else 4 if H <= 800 else 5


def strokes(g, polarity=1, height=None):
    """The overlay's strokes in a frame or a crop of one: what stands out on the symbology's side of the picture
    (`polarity` +1 brighter, -1 darker) from the pixels a stroke's width either side -- a top-hat, the grey less its
    opening by a square twice `stroke_step` wide -- so that the scene's slow shading and its larger shapes go and thin
    text stays. A readout compared on its strokes is not moved by the sky brightening behind it (FLIR1 at frame 1486,
    which moved a tick timed on the grey by 40 frames)."""
    a = polarity * np.asarray(g, np.float32)
    s = 2 * stroke_step(int(height or a.shape[0])) + 1
    return np.clip(a - ndimage.grey_opening(a, size=(s, s)), 0, None)


def text_polarity(g):
    """+1 where the text in a box of the overlay is brighter than what is round it, -1 where darker: the side of the
    median its far tail lies on."""
    p1, p50, p99 = np.percentile(np.asarray(g, float), [1, 50, 99])
    return 1 if p99 - p50 >= p50 - p1 else -1


def ridges(g, polarity=1, height=None, delta=12.0):
    """Thin lines and strokes in one frame (or a crop of one), on the symbology's side (`polarity`: +1 brighter than
    the picture, -1 darker): a tracking gate that moves with the object, and text that changes value, which no mask
    made from the whole clip holds (FLIR1, 2026-10-20: integrity said the object "never crosses the symbology" while it
    crossed the gate's bars).

    A pixel is on one where it stands out by at least `delta` (DN, and four times the crop's noise) from both pixels
    `step` away, across or down: a line or a stroke no wider than about `step` -- 3 px up to 576 rows (FLIR1's VCD copy
    blurs its gate's bars to 4 px at half height, 90 DN on a 45-DN sky), 4 to 800, 5 above. By contrast and not by a
    level: FLIR1's symbology runs from 85 to 195 DN across its display. The pixels are grouped (8-connected) and a group
    kept with at least 9 of them and 7 px long or tall at 240 rows, both scaled with the picture's `height` (the crop's
    own where not given): a bracket's arm, a glyph's stroke. Returns (the labelled groups, how many)."""
    H = int(height or g.shape[0])
    step = 3 if H <= 576 else 4 if H <= 800 else 5
    min_pixels, min_extent = max(9, round(9 * H / 240)), max(7, round(7 * H / 240))
    a = polarity * np.asarray(g, float)
    hp = a - ndimage.uniform_filter(a, 5)
    delta = max(delta, 4.0 * 1.4826 * float(np.median(np.abs(hp - np.median(hp)))))
    pad = np.pad(a, step, mode="edge")
    h, w = a.shape
    side = lambda dy, dx: pad[step + dy:step + dy + h, step + dx:step + dx + w]
    thin = ((a - np.maximum(side(0, -step), side(0, step)) >= delta)
            | (a - np.maximum(side(-step, 0), side(step, 0)) >= delta))
    lab, n = ndimage.label(thin, structure=np.ones((3, 3), bool))
    if not n:
        return lab, 0
    count = ndimage.sum(thin, lab, np.arange(1, n + 1))
    keep = np.zeros(n + 1, bool)
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        keep[i] = count[i - 1] >= min_pixels and max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start) >= min_extent
    new = np.zeros(n + 1, lab.dtype)
    new[keep] = np.arange(1, int(keep.sum()) + 1)
    return new[lab], int(keep.sum())


def frame_mask(rgb, masks, rows=None, n=None, grow=4):
    """Static masks plus this frame's own coloured symbology and any burned-in
    caption rows given as (y0, y1, first frame, last frame), or boxes given as
    (y0, y1, first frame, last frame, x0, x1) (`parse_boxes`)."""
    bad = masks["blocks"] | masks["graphics"]
    if not (masks.get("colour") or masks.get("tinted")):
        bad = bad | ndimage.binary_dilation(chroma_of(rgb) > 40, iterations=grow)
    bad[:6, :] = bad[-6:, :] = True
    bad[:, :6] = bad[:, -6:] = True
    for r in rows or []:
        y0, y1, a, b = r[:4]
        x0, x1 = r[4:6] if len(r) > 4 else (0, None)
        if n is None or a <= n <= b:
            bad[y0:y1, x0:x1] = True
    return bad


def parse_rows(spec):
    """'985:1080:1:165,0:40' -> [(985, 1080, 1, 165), (0, 40, 1, 10**9)]"""
    out = []
    for part in filter(None, (spec or "").split(",")):
        v = [int(x) for x in part.split(":")]
        out.append((v[0], v[1], v[2] if len(v) > 2 else 1, v[3] if len(v) > 3 else 10 ** 9))
    return out


def parse_boxes(specs):
    """['175,190,460,820', '880,460,1050,620:1:500'] -> [(190, 820, 1, 10**9, 175, 460), (460, 620, 1, 500, 880, 1050)]:
    graphics drawn in place in the middle of the picture (a tape, an arrow, a reticle), which whole rows would take
    too much of the scene with. Given as x0,y0,x1,y1, optionally :first:last frame; returned as `rows` entries."""
    out = []
    for spec in specs or []:
        box, _, frames = spec.partition(":")
        x0, y0, x1, y1 = (int(v) for v in box.split(","))
        f = [int(v) for v in frames.split(":")] if frames else []
        out.append((y0, y1, f[0] if f else 1, f[1] if len(f) > 1 else 10 ** 9, x0, x1))
    return out


# ---- registration ---------------------------------------------------------------------
def boxsum(a, h, w):
    c = np.cumsum(np.cumsum(np.pad(a, ((1, 0), (1, 0))), 0), 1)
    return c[h:, w:] - c[:-h, w:] - c[h:, :-w] + c[:-h, :-w]


def fftconvolve(in1, in2, mode="full"):
    """`scipy.signal.fftconvolve` for two real arrays of the same rank, on `scipy.fft` alone -- the
    same transforms at the same sizes, so the same numbers to the bit (checked against scipy's in
    test_measurement). scipy.signal is 1.2 s to import and pulls in scipy.stats, interpolate and
    optimize, and this is the one thing the package used it for: the window's first screen came
    up in 2.65 s with it and 1.23 without, and every pool worker on a machine that spawns them
    imported it too. 'valid' takes the larger array first."""
    in1, in2 = np.asarray(in1), np.asarray(in2)
    s1, s2 = np.array(in1.shape), np.array(in2.shape)
    shape = s1 + s2 - 1
    fshape = [sfft.next_fast_len(int(d), True) for d in shape]
    ret = sfft.irfftn(sfft.rfftn(in1, fshape) * sfft.rfftn(in2, fshape), fshape)[tuple(slice(int(d)) for d in shape)]
    if mode == "full":
        return ret
    want = s1 if mode == "same" else s1 - s2 + 1
    if mode not in ("same", "valid") or (want < 1).any():
        raise ValueError(f"fftconvolve: mode {mode!r}, shapes {in1.shape} and {in2.shape}")
    start = (shape - want) // 2
    return ret[tuple(slice(int(a), int(a + n)) for a, n in zip(start, want))]


def zncc(tpl, img, norm=None):
    """Zero-mean normalised cross-correlation of a template over an image
    ('valid' placements). No window, so no pull toward zero shift. `norm` is each
    placement's own factor of the denominator, sqrt(N var) of the image under it,
    for a caller that has it already (`shift_field`, from the whole frame's integral
    images in float64); without it, it is summed here, in the image's own precision."""
    h, w = tpl.shape
    tz = tpl - tpl.mean()
    e = np.sqrt((tz * tz).sum())
    if e < 1e-6:                                          # a flat template matches nothing
        return np.zeros((img.shape[0] - h + 1, img.shape[1] - w + 1))
    num = fftconvolve(img, tz[::-1, ::-1], mode="valid")
    if norm is None:
        s1, s2 = boxsum(img, h, w), boxsum(img * img, h, w)
        norm = np.sqrt(np.maximum(s2 - s1 * s1 / (h * w), 1e-6))
    return num / (e * norm)


def integral(a, square=False):
    """The padded summed-area table of `a`, in float64: box sums of any size come from it by
    four lookups (`box_of`). float64 because the ZNCC's window variance is a difference of two
    sums that nearly cancel on featureless sky, where float32 sums left rounding noise in
    place of it (the audit of 2026-09-26, §4.5). With `square`, the table of `a` squared, each
    square made in float64 (`a.astype(np.float64) ** 2`).

    Made in one array, in place (2026-11-19, method section 94): the same sums added in the same
    order as np.cumsum(np.cumsum(np.pad(a in float64, ((1, 0), (1, 0))), 0), 1), which made two
    more arrays the size of the frame (and the square a third), so the same table to the last bit
    in about two thirds of the time."""
    a = np.asarray(a)
    out = np.zeros((a.shape[0] + 1, a.shape[1] + 1))
    if square:
        np.multiply(a, a, out=out[1:, 1:], dtype=np.float64)
    else:
        out[1:, 1:] = a
    np.cumsum(out, 0, out=out)
    np.cumsum(out, 1, out=out)
    return out


def placed(S1, S2, SB, H, W, tpl):
    """(norm, masked) for every tpl x tpl placement of an H x W frame, from its summed-area tables (`integral`) of the
    frame, its square and its mask: each placement's own factor of the ZNCC's denominator, sqrt(N var) of the frame
    under it, and whether any masked pixel lies under it. [i, j] is the placement whose corner is at row i, column j."""
    s1 = box_of(S1, 0, H, 0, W, tpl, tpl)
    return np.sqrt(np.maximum(box_of(S2, 0, H, 0, W, tpl, tpl) - s1 * s1 / (tpl * tpl), 1e-6)), box_of(SB, 0, H, 0, W, tpl, tpl) > 0


def box_of(c, y0, y1, x0, x1, h, w):
    """`boxsum(a[y0:y1, x0:x1], h, w)` from `integral(a)`."""
    return (c[y0 + h:y1 + 1, x0 + w:x1 + 1] - c[y0:y1 + 1 - h, x0 + w:x1 + 1]
            - c[y0 + h:y1 + 1, x0:x1 + 1 - w] + c[y0:y1 + 1 - h, x0:x1 + 1 - w])


def _par(m1, m0, p1):
    d = m1 - 2 * m0 + p1
    return 0.0 if d == 0 else 0.5 * (m1 - p1) / d


def bandpass(g, lo=1.0, hi=12.0):
    """The frame with its coarse shading and its finest noise taken out: a Gaussian of `lo` px less one of `hi`. On
    a graphics card where a stage has said so (`gpu.active`), the same two filters there (0.1 s a 1080p frame on a
    CPU, a few thousandths on a card), by SciPy's own arithmetic: the same frame to the last bit."""
    c = gpu.active()
    if c is not None:
        try:
            return c.run(lambda: c.down(_bandpass_on(c, c.up(g), lo, hi)))
        except c.errors as e:
            gpu.gave_up(e, "filtering a frame")
    return _bandpass_here(g, lo, hi)


def _bandpass_here(g, lo=1.0, hi=12.0):
    """`bandpass` by the CPU's arithmetic, wherever it is called from."""
    return ndimage.gaussian_filter(g, lo) - ndimage.gaussian_filter(g, hi)


def bandpass_kept(g, lo=1.0, hi=12.0):
    """`bandpass`, left where it was made: on the card where this thread computes on one (`gpu.active`), for a caller
    that only hands it on to `shift_field` (as `ha` or `hb`) -- a frame is the second of one pair and the first of
    another, and is filtered once. With no card it is `bandpass`."""
    c = gpu.active()
    if c is not None:
        try:
            return c.run(lambda: _bandpass_on(c, c.up(g), lo, hi))
        except c.errors as e:
            gpu.gave_up(e, "filtering a frame")
    return bandpass(g, lo, hi)


def pooled_or_on_card(G, read, asks, procs, fn, jobs, init, initargs, chunksize=1, progress=None, stop=None, what="",
                      pixels=None):
    """`pooled(procs, fn, jobs, init, initargs, ...)` -- or, where this process has a graphics card to compute on
    (`gpu.card`), the same jobs here, one after another, their arithmetic on the card (`gpu.on`) and their frames
    read ahead by threads. For a stage whose jobs are pairs of frames matched by `shift_field`.

    `G` is the stage's own dictionary of what `init` sets up for a worker, which is this process then; `read(key)` is
    the stage's reading of one frame, and `asks` every key the jobs will ask it for, in their order (`progress.Ahead`).
    The stage's reader takes a frame from `G["ahead"]` where there is one. Should the card stop part-way (`gpu.gave_up`
    has said so), the jobs not yet done go to a pool of CPUs as they would have: the same measurement, by the
    reference arithmetic."""
    jobs = list(jobs)
    card = gpu.card()
    if card is None:
        return pooled(procs, fn, jobs, init, initargs, chunksize, progress, stop, what, pixels=pixels)
    init(*initargs)
    out = []
    G["ahead"] = Ahead(read, asks)
    try:
        if progress:
            progress(what, 0, len(jobs))
        with gpu.on(card):
            for job in jobs:
                if card.stopped:                           # it stopped: the CPUs take the rest
                    break
                out.append(fn(job))
                if progress:
                    progress(what, len(out), len(jobs))
                if stop is not None and stop():
                    raise Stopped(what)
    finally:
        G.pop("ahead").close()
        card.tidy()
    if len(out) < len(jobs):
        done = len(out)
        rest = (lambda text, i=None, total=None: progress(text, None if i is None else done + i, len(jobs))) if progress else None
        out += pooled(procs, fn, jobs[done:], init, initargs, chunksize, rest, stop, what, pixels=pixels)
    return out


def _here(a):
    """An array a caller handed over, if it is in this computer's own memory; None for one left on a card, which the
    CPU's arithmetic cannot use (the card stopped after it was made: it is made again from the frame)."""
    return a if a is None or isinstance(a, np.ndarray) else None


def _bandpass_on(c, g, lo=1.0, hi=12.0):
    """`bandpass` of a frame that is on the card `c`, left there."""
    return _gaussian_on(c, g, lo) - _gaussian_on(c, g, hi)


def _gaussian_on(c, g, sigma):
    """`ndimage.gaussian_filter(g, sigma)` on the card `c`, by SciPy's own arithmetic: along each axis in turn the
    sums are made in double and the result kept in the frame's precision. CuPy's filter sums a single-precision
    frame in single precision, and over the 97 taps of a 12-px Gaussian that is 1e-4 of a grey level away from
    SciPy's; its filter in double leaves a few pixels of a million a last bit apart once kept in single precision (its
    sums in another order). Since 0.6.0 (IDEAS.md G9.2) a real card filters by Find's code for the card
    (`propose._gaussian_on`, method section 81), which repeats SciPy's sums step for step: the CPU's frame to the bit,
    every pixel. On the stand-in, and on a card that will not take that code, the filter in double as before."""
    if c.real and g.ndim == 2 and g.dtype in (np.float32, np.float64):
        from .propose import _card_kernels, _gaussian_on as scipys
        if isinstance(_card_kernels(c), dict):
            return scipys(c, g, sigma)
    for axis in range(g.ndim):
        g = c.ndimage.gaussian_filter1d(g.astype(c.xp.float64), sigma, axis=axis).astype(g.dtype)
    return g


SHIFT_COLS = "a x y dx dy pk pk2 ani theta mean wxx wyy wxy ridge".split()

# Each template's own error, from its correlation peak (K9, 2026-10-28). The ZNCC's negative Hessian at the peak, K
# (px^-2, from the 3x3 neighbourhood's second differences), is the structure tensor of the normalised patches over
# their N pixels, and their residual variance at the match is 2 (1 - pk), so the least-squares covariance of the shift
# is 2 (1 - pk) / N * K^-1. On drawn textures with white noise in both frames the residuals come out PEAK_ERR_SCALE
# times that in sigma at every noise level (the band-pass correlates the pixels), and the parabola's own error at zero
# noise is PEAK_FLOOR_PX: the covariance is scaled by the square and the floor added. A template whose runner-up
# (outside the 25-px zone about the peak) is within `good`'s gap of the peak is as well matched there: along the line
# to it the template says nothing, across it what the curvature says (PR051's terrain, streaked across the picture:
# the runner-up 13 px along the streaks at the peak's height in 55 of 69 templates of a pair). What each row keeps
# is the information matrix W = C^-1 (wxx, wyy, wxy), which a ridge has none of along it, and `ridge`, the
# runner-up's distance in px -- 0 for a template sure both ways. On a real scene (PR135 150-305, held pairs) the
# templates scatter about nine times what their peaks say: `weighted_shift` scales a group's information down to
# its members' own scatter, so a pair's error is never less than they support.
PEAK_ERR_SCALE = 3.5
PEAK_FLOOR_PX = 0.02
PK_MIN, PK_GAP = 0.5, 0.05       # `good`: a peak this high, this far above its runner-up
ANI_STRIATED, ANI_ISOTROPIC = 0.25, 0.4     # `layers_of`: a sure template's peak under the first is striated, over the second isotropic

# A box with no picture in it (IDEAS.md G9, 2026-11-18). The ZNCC divides a correlation made by single-precision
# transforms by the box's own spread, and the transform's rounding is the size of the whole region it was made over:
# where the box is flat -- a constant patch of sky, a black border, a picture clipped at 255 -- what is left is that
# rounding over next to nothing, and the "match" there is anything from 0.1 to 1.0 (PR49 2680-2930: half the
# placements of a pair were flat, a template's best match was such a place in 6 % of the templates, and the card and the
# CPU, rounding differently, found different ones). Measured against double precision (2026-11-18, PR49, PR097, PR41,
# PR113): a box's correlation is off by at most 1.5e-7 x the region's norm over the box's, so by 0.4 on boxes whose
# band-passed spread is under 1e-5 grey levels, 0.02 under 1e-3, and 1e-6 or less on any textured box. A box under
# FLAT is left out of the search as a masked one is, and a template under it is not placed. The band-pass of a picture
# that does not change is nothing (`placed` floors a box's spread at 7.8e-6); one grey level more in one pixel of a box
# gives it a spread of 1.7e-3 to 2.2e-3 (at its corner, in its middle), the same pixel just outside it 1.0e-3, 10 px
# outside 6.5e-5. So a box under FLAT has no change of grey level in it: only the band-pass's reach from outside.
FLAT = 1e-3
# The peak's numbers exactly, the same on any computer (IDEAS.md G9.2, method section 133; 0.6.0). The card and the CPU
# make each map of matches by different single-precision transforms and so round differently: by at most ROUNDING x the
# norm of the region the transform was made over, divided by the box's, at any placement, each against the exact map --
# 1.5e-7 the most measured (above), three times that for two computations, rounded up. The maps say only where to look.
# The peak is the placement whose exact value is highest among those whose map value lies within its rounding of the
# best value any placement is sure to reach (`_candidates`), a set that holds the exact best on either computer, so
# both choose it; the runner-up the same, outside the square about that peak. The values at the peak's 3 x 3 and the
# runner-up, and the template's own norm, are computed exactly (`_exact_values`): each box's sums in double, by halves
# in a fixed order, every product and sum one rounding (`_exact_sum`). So the card's numbers are the CPU's to the bit,
# and where one lies at a decision's threshold both take it the same way. A search with many candidates -- boxes nearly
# flat, whose rounding is wide, under a weak peak or along a bright ridge -- is narrowed first by its template's map made
# again in double, within a bound of its own (`_finer`, FINER_FROM). (G9's AGREE, which matched such templates again by
# the CPU's arithmetic on the card's path, is retired.)
EXACT = True                    # False: the maps' own values, as before 0.6.0 (a test's switch: the card is then not the CPU)
ROUNDING = 1e-6
# in this process: templates read exactly, values computed for them, searches for a best place (`_candidates`), the
# most candidates one had, how many had more than 64, and how many of those were narrowed (`_finer`)
EXACTLY = dict(templates=0, values=0, searches=0, most=0, many=0, finer=0)


def _counted(n):
    """`EXACTLY`'s count of one search's candidates, `n` of them."""
    EXACTLY.update(searches=EXACTLY["searches"] + 1, most=max(EXACTLY["most"], int(n)), many=EXACTLY["many"] + int(n > 64))


def peak_information(pk, kxx, kyy, kxy, n_px, pk2=None, runner_up=None):
    """A template's information matrix (wxx, wyy, wxy; px^-2) and its ridge (px) from its peak (see PEAK_ERR_SCALE):
    the curvatures are the negative second differences of the ZNCC about the peak, kxy its mixed difference,
    n_px the template's pixels, and runner_up the second peak's place relative to the first, (x, y)."""
    K = np.array([[kxx, -kxy], [-kxy, kyy]], dtype=np.float64)
    ev, vec = np.linalg.eigh(K)
    s = PEAK_ERR_SCALE ** 2 * 2 * max(1.0 - pk, 1e-4) / n_px
    var = s / np.maximum(ev, 1e-12) + PEAK_FLOOR_PX ** 2            # a flat or saddle axis: next to no information along it
    C = vec @ np.diag(var) @ vec.T
    r = float(np.hypot(*runner_up)) if runner_up is not None else 0.0
    if pk2 is not None and pk - pk2 < PK_GAP and r > 0:
        u = np.array(runner_up, dtype=np.float64) / r
        t = np.array([-u[1], u[0]])                                 # across the line to the runner-up
        W = np.outer(t, t) / float(t @ C @ t)
        return (float(W[0, 0]), float(W[1, 1]), float(W[0, 1])), r
    W = np.linalg.inv(C)
    return (float(W[0, 0]), float(W[1, 1]), float(W[0, 1])), 0.0


def scaled_shifts(f, factor):
    """`f`'s rows with every shift multiplied by `factor` (a window's L-frame shifts given over k frames): the
    information scales by its inverse square and a ridge's reach by the factor, so the rows stay consistent."""
    f = f.copy()
    f[:, 3:5] *= factor
    if f.shape[1] >= len(SHIFT_COLS):
        f[:, 10:13] /= factor ** 2
        f[:, 13] *= abs(factor)
    return f


def template_rows(H, tpl=128, stride=96):
    """The top edges of the rows of templates `shift_field` places on a frame H px high."""
    return list(range(16, H - tpl - 16, stride))


def _peak(c, oy, ox, zero, tpl):
    """One template's match in its correlation map `c` (the template's own place at (oy, ox)): the shift, peak,
    runner-up, anisotropy, flat axis, information and ridge of SHIFT_COLS -- with a zone of +-zero px about zero
    shift excluded where zero >= 0 -- or None where the peak is on the rim of that zone or of a mask."""
    if zero >= 0:
        c = c.copy()
        c[max(oy - zero, 0):oy + zero + 1, max(ox - zero, 0):ox + zero + 1] = -1.0
    py, px = np.unravel_index(np.argmax(c), c.shape)
    if not (0 < py < c.shape[0] - 1 and 0 < px < c.shape[1] - 1):
        return None
    n9 = c[py - 1:py + 2, px - 1:px + 2]
    if n9.min() <= -1.0:                          # on the rim of the excluded zone or of a mask
        return None
    c2 = c.copy()
    c2[max(py - RUNNER_UP_APART, 0):py + RUNNER_UP_APART + 1, max(px - RUNNER_UP_APART, 0):px + RUNNER_UP_APART + 1] = -1.0
    qy, qx = np.unravel_index(np.argmax(c2), c2.shape)
    return _peak_read(n9, px - ox, py - oy, float(c2[qy, qx]), (qx - px, qy - py), tpl)


RUNNER_UP_APART = 12    # px: the runner-up is the highest match outside the square this far each way about the peak


def _peak_read(n9, dx, dy, pk2, runner_up, tpl):
    """`_peak`'s numbers from the peak's 3 x 3 neighbourhood `n9` (the peak in its middle, at whole-pixel shift
    (dx, dy)), the runner-up's height and its place from the peak, (x, y). The half of `_peak` that needs no map:
    the card finds the peaks of a batch of maps and this reads each one (`_shift_field_on`)."""
    pk = float(n9[1, 1])
    kxx = 2 * pk - n9[1, 0] - n9[1, 2]
    kyy = 2 * pk - n9[0, 1] - n9[2, 1]
    kxy = (n9[2, 2] + n9[0, 0] - n9[0, 2] - n9[2, 0]) / 4
    ev, evec = np.linalg.eigh(np.array([[kxx, -kxy], [-kxy, kyy]]))
    ani = float(max(ev[0], 0) / max(ev[1], 1e-9))
    theta = float(np.degrees(np.arctan2(evec[1, 0], evec[0, 0])))   # flat axis
    w, ridge = peak_information(pk, kxx, kyy, kxy, tpl * tpl, pk2, runner_up)
    return (dx + _par(n9[1, 0], pk, n9[1, 2]), dy + _par(n9[0, 1], pk, n9[2, 1]), pk, pk2, ani, theta) + w + (ridge,)


BATCH_READ = True               # False: the card's peaks read one at a time by `_peak_read` (a test's switch, and a way back)


def _peak_read_many(n9, dx, dy, pk2, qdx, qdy, tpl):
    """`_peak_read` for many peaks at once: `n9` (N x 3 x 3), the whole-pixel shifts `dx`, `dy`, the runner-ups'
    heights `pk2` and places from their peaks (`qdx`, `qdy`), each N long; N x 10, a row what `_peak_read` returns.

    For the card's path only (the maintainer, 2026-11-13: "give it a try"): once the card's own code finds the peaks,
    reading them one at a time in Python was a quarter of a pair (6.6 ms of 26 at 1080p, fifty microseconds a peak in
    two eigen-decompositions, an inverse and a dozen small arrays). The CPU's path reads each peak with `_peak_read`
    as it always has, and that function is the reference: this one is written to do its arithmetic in its order --
    the same differences, the same LAPACK routines a matrix at a time (NumPy's stacked `eigh` and `inv`), the same
    matrix products in the same association -- and tests/test_gpu.py holds every number of it to `_peak_read`'s."""
    n9 = np.asarray(n9, dtype=np.float64)
    N = len(n9)
    if not N:
        return np.zeros((0, 10))
    pk = n9[:, 1, 1]
    kxx = 2 * pk - n9[:, 1, 0] - n9[:, 1, 2]
    kyy = 2 * pk - n9[:, 0, 1] - n9[:, 2, 1]
    kxy = (n9[:, 2, 2] + n9[:, 0, 0] - n9[:, 0, 2] - n9[:, 2, 0]) / 4
    K = np.empty((N, 2, 2))
    K[:, 0, 0], K[:, 0, 1], K[:, 1, 0], K[:, 1, 1] = kxx, -kxy, -kxy, kyy
    ev, vec = np.linalg.eigh(K)
    ani = np.maximum(ev[:, 0], 0) / np.maximum(ev[:, 1], 1e-9)
    theta = np.degrees(np.arctan2(vec[:, 1, 0], vec[:, 0, 0]))
    # `peak_information`: the covariance from the curvatures, and its inverse -- or, where a runner-up as high stands
    # elsewhere, what the curvature says across the line to it
    s = PEAK_ERR_SCALE ** 2 * 2 * np.maximum(1.0 - pk, 1e-4) / (tpl * tpl)
    var = s[:, None] / np.maximum(ev, 1e-12) + PEAK_FLOOR_PX ** 2
    D = np.zeros((N, 2, 2))
    D[:, 0, 0], D[:, 1, 1] = var[:, 0], var[:, 1]
    C = vec @ D @ vec.transpose(0, 2, 1)
    r = np.hypot(qdx, qdy).astype(np.float64)
    ridge = (pk - pk2 < PK_GAP) & (r > 0)
    W = np.empty((N, 2, 2))
    if (~ridge).any():
        W[~ridge] = np.linalg.inv(C[~ridge])
    for i in np.flatnonzero(ridge):                        # the fewer: each as `peak_information` reads it
        u = np.array((qdx[i], qdy[i]), dtype=np.float64) / r[i]
        t = np.array([-u[1], u[0]])
        W[i] = np.outer(t, t) / float(t @ C[i] @ t)

    def par(m1, m0, p1):
        d = m1 - 2 * m0 + p1
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(d == 0, 0.0, 0.5 * (m1 - p1) / np.where(d == 0, 1.0, d))
    return np.column_stack([dx + par(n9[:, 1, 0], pk, n9[:, 1, 2]), dy + par(n9[:, 0, 1], pk, n9[:, 2, 1]), pk,
                            np.asarray(pk2, dtype=np.float64), ani, theta, W[:, 0, 0], W[:, 1, 1], W[:, 0, 1],
                            np.where(ridge, r, 0.0)])


def shift_field(ga, gb, bad_a, bad_b, a=0, tpl=128, stride=96, reach=245, zero=4, ha=None, hb=None, only=None, zeros=None):
    """Where each clean tpl-px template of frame a is found in frame b.
    Rows of SHIFT_COLS: template centre, shift, ZNCC peak and runner-up, the
    peak's anisotropy (smaller / larger curvature; ~0 striated, ~1 isotropic)
    and the direction of its flat axis [deg], the template's mean level, its
    information matrix and ridge (`peak_information`: its own error).
    A zone of +-zero px about zero shift is excluded, and peaks on its rim
    are dropped (see the module docstring). `ha` and `hb` are the two frames
    already band-passed, for a caller that has them (0.4 s a frame). `only` is
    some of the rows of templates (`template_rows`), for a caller that shares
    a field out: each template is found the same way whichever rows are asked.
    With `zeros`, a sequence of zone sizes, a list of fields, one for each, from
    the same correlations (the zone is only where the peak is looked for): the
    field with zero left out and the one with it allowed cost one search.
    The peak's numbers are exact (EXACT, method section 133): on a graphics card
    the same to the bit."""
    H, W = ga.shape
    zs = [zero] if zeros is None else list(zeros)
    card = gpu.active()
    if card is not None:
        try:
            fields = card.run(_shift_field_on, card, ga, gb, bad_a, bad_b, a, tpl, stride, reach, zs, ha, hb, only)
            return fields if zeros is not None else fields[0]
        except card.errors as e:
            gpu.gave_up(e, "matching two frames")
    ha, hb = _here(ha), _here(hb)
    ha = bandpass(ga) if ha is None else ha
    hb = bandpass(gb) if hb is None else hb
    # Every placement's normalisation and mask count, from three summed-area tables of the whole
    # frame b, once, in float64 -- not two box sums a template window in float32 (2026-09-26, §4.5:
    # the variance of a flat-sky window came out as rounding noise, and matched anything)
    S1, S2, SB = integral(hb), integral(hb, square=True), integral(bad_b)
    # ... and from them every placement's normalisation and mask count over the whole frame, once (`placed`), which
    # each template's search region then takes its part of: until 2026-11-14 each template read its own region's
    # box sums, and the regions overlap forty times over (a quarter of `layers`' time on a CPU, PR26 object 2). A
    # placement's value is the same four table entries subtracted in the same order either way, so the same bits.
    norm_all, masked_all = placed(S1, S2, SB, H, W, tpl)
    del SB
    masked_all |= norm_all < FLAT * tpl                 # a box with no picture in it is no place to look (FLAT)
    Sy, Sx = min(tpl + 2 * reach, H), min(tpl + 2 * reach, W)       # the card's region: its norm bounds a map's rounding
    tables = _Tables(S1, S2, hb) if EXACT else None
    out = [[] for _ in zs]
    for y0 in template_rows(H, tpl, stride) if only is None else only:
        for x0 in range(16, W - tpl - 16, stride):
            if bad_a[y0:y0 + tpl, x0:x0 + tpl].any():
                continue
            t = ha[y0:y0 + tpl, x0:x0 + tpl]
            exact = None
            if EXACT:
                tz, e = _exact_template(np, t[None])
                if e[0] < FLAT * tpl:                   # a template with no picture in it is not placed (`flat`)
                    continue
                exact = (tz, e, _region_norm(S2, min(max(y0 - reach, 0), H - Sy), min(max(x0 - reach, 0), W - Sx), Sy, Sx), tables)
            elif flat(t):
                continue
            ys, ye, xs, xe = _region(y0, x0, tpl, reach, H, W)
            here = (slice(ys, ye - tpl + 1), slice(xs, xe - tpl + 1))       # the region's placements, by their corners
            for p, rows in zip(_template_rows(ga, ha, hb, norm_all[here], masked_all[here], a, y0, x0, tpl, reach, zs, exact), out):
                if p is not None:
                    rows.append(p)
    fields = [np.array(rows, dtype=np.float64).reshape(-1, len(SHIFT_COLS)) for rows in out]
    return fields if zeros is not None else fields[0]


def flat(t):
    """Whether a template has no picture in it: its band-passed spread under FLAT grey levels -- its norm, exactly
    (`_exact_template`), under FLAT times its side; with EXACT off, `zncc`'s own sum in the frame's precision."""
    if EXACT:
        return float(_exact_template(np, np.asarray(t)[None])[1][0]) < FLAT * t.shape[0]
    tz = t - t.mean()
    return float(np.sqrt((tz * tz).sum())) < FLAT * t.shape[0]


def _region(y0, x0, tpl, reach, H, W):
    """(ys, ye, xs, xe): the part of frame b a template at (y0, x0) is looked for in on the CPU, cut where it ends."""
    return max(0, y0 - reach), min(H, y0 + tpl + reach), max(0, x0 - reach), min(W, x0 + tpl + reach)


def _region_norm(S2, ry, rx, Sy, Sx):
    """The norm of the Sy x Sx region of a band-passed frame from its corner (ry, rx), from the summed-area table of its
    square: the transform's rounding over a map is in proportion to it (ROUNDING). The card's arithmetic, a region at a
    time."""
    return float(np.sqrt(max(S2[ry + Sy, rx + Sx] - S2[ry, rx + Sx] - S2[ry + Sy, rx] + S2[ry, rx], 0.0)))


def _template_rows(ga, ha, hb, norm, masked, a, y0, x0, tpl, reach, zs, exact=None):
    """The template at (y0, x0) of the band-passed frame `ha` found in `hb`: its row of SHIFT_COLS for each zone of
    `zs`, None where the peak is dropped. The CPU's arithmetic: `shift_field` makes every template this way. `norm`
    and `masked` are those of the placements of its region (`_region`), the flat boxes among the masked. `exact` is
    (the template less its mean, its norm, the norm of the card's region about it, and `_Tables`) for the peak read
    exactly (`_exact_peaks`); None, the map's own values (`_peak`)."""
    H, W = hb.shape
    ys, ye, xs, xe = _region(y0, x0, tpl, reach, H, W)
    c = zncc(ha[y0:y0 + tpl, x0:x0 + tpl], hb[ys:ye, xs:xe], norm=norm)
    c = np.where(masked, -1.0, c)
    head = (a, x0 + tpl / 2, y0 + tpl / 2)
    mean = float(ga[y0:y0 + tpl, x0:x0 + tpl].mean())
    if exact is not None:
        tz, e, R, tables = exact
        masked = masked.copy()                          # `_exact_peaks` leaves squares out of it for a while: its own
        rho = ROUNDING * R
        EXACTLY["templates"] += 1

        known = {}
        boxes = np.lib.stride_tricks.sliding_window_view(hb[ys:ye, xs:xe], (tpl, tpl))   # [py, px]: that placement's box

        def value(py, px):
            """The exact values at the placements (py, px) of this template's map, each computed once a template (the
            zones' peaks and runner-ups are mostly the same places): a value is its box's alone, whatever is beside it."""
            at_ = list(zip(py.tolist(), px.tolist()))
            need = [k for k in dict.fromkeys(at_) if k not in known]
            EXACTLY["values"] += len(need)
            for s in range(0, len(need), EXACT_BATCH):
                ny, nx = (np.array(v, dtype=np.int64) for v in zip(*need[s:s + EXACT_BATCH]))
                known.update(zip(need[s:s + EXACT_BATCH], _exact_values(np, tz, e, boxes[ny, nx]).tolist()))
            return np.array([known[k] for k in at_], dtype=np.float64)
        finer = _finer(tz, e, hb, ys, ye, xs, xe, norm, R, tables, tpl)
        peaks = _exact_peaks(c, masked, norm, rho, rho / max(FLAT * tpl, 1e-3), value, y0 - ys, x0 - xs, zs, tpl, finer)
    else:
        peaks = [_peak(c, y0 - ys, x0 - xs, z, tpl) for z in zs]
    return [None if p is None else head + p[:6] + (mean,) + p[6:] for p in peaks]


# ---- the peak's numbers exactly (IDEAS.md G9.2, method section 133) ---------------------------------------------------
class _Tables:
    """The summed-area tables of frame b and of its square (`integral`), with how far a box sum read from them can be
    off: each entry is a sum of up to H + W roundings of what came before it, each within half a unit in the last place,
    so off by at most (H + W) u (the sum of the magnitudes of the frame's values), and a box sum of four entries by four
    times that and three roundings more (u = 2^-53). For `_finer`."""

    def __init__(self, S1, S2, hb):
        H, W = hb.shape
        g = 4 * (H + W + 8) * 2.0 ** -53 * 1.01
        self.S1, self.S2 = S1, S2
        self.d1, self.d2 = g * float(np.abs(hb, dtype=np.float64).sum()), g * float(S2[-1, -1])

    def s1(self, Y, X, tpl):
        S = self.S1
        return S[Y + tpl, X + tpl] - S[Y, X + tpl] - S[Y + tpl, X] + S[Y, X]


def _finer(tz, e, hb, ys, ye, xs, xe, norm, R, tables, tpl):
    """The CPU's narrowing of a search with many candidates (over FINER_FROM): a box nearly flat -- a spread of a few
    thousandths of a grey level, just over FLAT -- has a value as wide as its rounding in the single-precision map, a
    hundredth or so, and under a weak peak (no true match) or along a bright ridge thousands of such boxes can reach the
    best (PR113, PR49). Their exact values would cost more than the whole search. So the template's map is made again in
    double (one correlation by FFT, the template's own: made once, for every zone), each candidate's value there off the
    exact one by at most

        (FFT_ROUNDING x the region's norm + |its box's mean| x |the template's sum|) / (template's norm x box's norm)
        + the box norm's own error (`_Tables`), relative, + 1e-13,

    and the candidates are narrowed as `_candidates` narrows the map's placements: the exact best is still among them.
    Only which are worth an exact value changes, never the value; the card computes them all (it is quick there)."""
    got = {}
    zs = float(abs(_exact_sum(tz)[0]))                           # the template's sum: as near 0 as its mean was exact
    N = float(tpl * tpl)

    def narrow(cand):
        if "num" not in got:
            got["num"] = fftconvolve(hb[ys:ye, xs:xe].astype(np.float64), tz[0][::-1, ::-1], mode="valid")
        num = got["num"]
        Pw = num.shape[1]
        py, px = np.divmod(cand, Pw)
        n = norm.flat[cand]
        s1 = np.abs(tables.s1(ys + py, xs + px, tpl))
        n2 = n * n
        d_n2 = tables.d2 + (2 * s1 * tables.d1 + tables.d1 ** 2) / N + 4 * 2.0 ** -53 * (n2 + 2 * s1 * s1 / N)
        dnn = np.where(d_n2 < 0.5 * n2, d_n2 / (2 * n2 * np.maximum(1 - d_n2 / n2, 0.5)), np.inf)
        c64 = num.flat[cand] / (float(e[0]) * n)
        b64 = 1.01 * (FFT_ROUNDING * R + (s1 + tables.d1) / N * zs) / (float(e[0]) * n) + 1.02 * dnn + 1e-13
        low = float(np.max(c64 - b64))
        keep = c64 + b64 >= low
        EXACTLY["finer"] = EXACTLY.get("finer", 0) + 1
        return cand[keep]
    return narrow


def _exact_sum(X):
    """The sum over the last two axes of X (NumPy's or CuPy's array), in an order the shape alone fixes: each row in
    halves -- its first half added to its second, place by place, and again, an odd one out added to the first -- then
    the rows the same way. Each step is one addition of whole arrays, which NumPy and CuPy both round to the nearest
    double, so the sum is the same to the bit on a card and on the CPU, where either's own reductions add in an order
    of their choosing (a card's in parallel, NumPy's by pairs it picks)."""
    for _ in range(2):
        while X.shape[-1] > 1:
            L = X.shape[-1]
            h = L // 2
            S = X[..., :h] + X[..., h:2 * h]
            if L % 2:
                S[..., :1] += X[..., 2 * h:]
            X = S
        X = X[..., 0]
    return X


def _exact_template(xp, t):
    """(the templates `t` less their means, their norms): `t` is n x tpl x tpl in the frame's precision (a band-passed
    frame's boxes), worked in double by `_exact_sum`. A template's norm is its band-passed spread times its side."""
    t = t.astype(xp.float64)
    tz = t - (_exact_sum(t) / float(t.shape[-1] * t.shape[-2]))[..., None, None]
    return tz, xp.sqrt(_exact_sum(tz * tz))


def _exact_values(xp, tz, e, boxes):
    """The zero-mean normalised cross-correlation of each box of `boxes` (K x tpl x tpl of the band-passed second
    frame) with its template (`tz`, `e`: `_exact_template`'s, one for each box or one for all), in double: the box
    less its mean, its norm, and the sum of the products, each by `_exact_sum`; 0 where a norm is 0. Elementwise
    operations alone, so the same to the bit on a card (xp = CuPy) and on the CPU (NumPy)."""
    b = boxes.astype(xp.float64)
    bz = b - (_exact_sum(b) / float(b.shape[-1] * b.shape[-2]))[..., None, None]
    both = _exact_sum(xp.stack([bz * bz, tz * bz]))     # the two sums side by side: each element's additions its own
    d = e * xp.sqrt(both[0])
    num = both[1]
    return xp.where(d > 0, num / xp.where(d > 0, d, 1.0), 0.0)


FINER_FROM = 64         # candidates of one search, over which the CPU narrows them by a map in double first (`_finer`)
FFT_ROUNDING = 1e-10    # a correlation by FFT in double is off by at most this x the norms of what it correlates


def _candidates(c, out, norm, rho, beta, finer=None):
    """The placements of a map `c` that can be its exact best -- flat indices, in the map's order, which is the frame's
    -- or None where no placement outside `out` (masked, flat, zoned out, about a peak) has a value above -1.

    `c` is a single-precision map of matches (-1 where `out`), each value off the exact one by at most rho / its box's
    norm (rho = ROUNDING x the region's norm; beta, the most that can be, at a box FLAT's least). Every placement q is
    sure to have an exact value of at least c(q) - rho / norm(q), and the exact best at least the highest of those, L;
    a placement whose value could reach L, c + rho / norm >= L, is a candidate, and the exact best is among them however
    the map rounded. L is raised only by a placement whose c reaches the map's best place's own c - rho / norm, and a box
    nearly flat, whose rounding is wide, is often the map's best place: from it alone, L would let in all of a broad hill
    (PR113: 3,600 candidates for one peak)."""
    k = int(np.argmax(c))
    m = float(c.flat[k])
    if m <= -1.0:
        return None
    floor = m - rho / norm.flat[k]
    big = np.flatnonzero(c >= floor - beta)              # beta >= rho / norm: every placement either test can keep
    big = big[~out.flat[big]]
    cb, bb = c.flat[big], rho / norm.flat[big]
    low = float(np.max((cb - bb)[cb >= floor]))
    keep = cb + bb >= low
    _counted(int(keep.sum()))
    got = big[keep]
    return finer(got) if finer is not None and len(got) > FINER_FROM else got


def _best(c, out, norm, rho, beta, value, finer=None):
    """The placement of a map `c` whose exact value is the highest -- (y, x, its value) -- among `_candidates`'s, the
    first of equals in the map's order, which is the frame's: on any computer the same place. None where there is none."""
    pre = _candidates(c, out, norm, rho, beta, finer)
    if pre is None:
        return None
    py, px = np.divmod(pre, c.shape[1])
    v = value(py, px)
    j = int(np.argmax(v))
    return int(py[j]), int(px[j]), float(v[j])


class _Left:
    """`c` and `out` with a square of placements left out (-1, True) for the block, and put back after: a zone about
    zero shift, or the square about a peak, without copying the whole map."""

    def __init__(self, c, out, y, x, half):
        self.c, self.out, self.at = c, out, (slice(max(y - half, 0), y + half + 1), slice(max(x - half, 0), x + half + 1))

    def __enter__(self):
        self.was = self.c[self.at].copy(), self.out[self.at].copy()
        self.c[self.at], self.out[self.at] = -1.0, True

    def __exit__(self, *exc):
        self.c[self.at], self.out[self.at] = self.was


def _exact_peaks(c, masked, norm, rho, beta, value, oy, ox, zs, tpl, finer=None):
    """[`_peak` for each zone of `zs`] with the peak's numbers exact: the peak and the runner-up are `_best`'s
    placements, and the values read at them -- the peak's 3 x 3, the runner-up -- are exact (`value`), so the numbers
    are the same on any computer and on the card (`_peaks_exact`). The zones' values are asked for together, first
    the peaks' candidates, then the 3 x 3s and the runner-ups' (each value is its box's alone). `c` (left as it was)
    is the map, -1 where `masked` (masked or flat); each zone of +-z px about zero shift is left out in its turn. None
    for a zone where the peak is on the map's rim, or beside a placement left out or with a value of -1."""
    W = c.shape[1]
    zone = lambda z: _Left(c, masked, oy, ox, z) if z >= 0 else contextlib.nullcontext()
    first = []
    for z in zs:
        with zone(z):
            first.append(_candidates(c, masked, norm, rho, beta, finer))
    got = [f for f in first if f is not None]
    if got:
        value(*np.divmod(np.concatenate(got), W))                      # every zone's candidates at once
    second = []
    d = np.arange(-1, 2)
    for z, f in zip(zs, first):
        if f is None:
            second.append(None)
            continue
        py, px = np.divmod(f, W)
        j = int(np.argmax(value(py, px)))                               # the first of the highest, in the map's order
        py, px = int(py[j]), int(px[j])
        with zone(z):
            if not (0 < py < c.shape[0] - 1 and 0 < px < c.shape[1] - 1) or masked[py - 1:py + 2, px - 1:px + 2].any():
                second.append(None)                                     # on the rim of the search, the zone or a mask
                continue
            with _Left(c, masked, py, px, RUNNER_UP_APART):
                q = _candidates(c, masked, norm, rho, beta, finer)
        qy, qx = np.divmod(q, W) if q is not None else (np.zeros(0, np.int64), np.zeros(0, np.int64))
        second.append((py, px, np.concatenate([np.repeat(py + d, 3), qy]), np.concatenate([np.tile(px + d, 3), qx])))
    got = [t for t in second if t is not None]
    if got:
        value(np.concatenate([t[2] for t in got]), np.concatenate([t[3] for t in got]))   # every 3 x 3 and runner-up at once
    out = []
    for t in second:
        if t is None:
            out.append(None)
            continue
        py, px, ay, ax = t
        v = value(ay, ax)
        n9 = v[:9].reshape(3, 3)
        if n9.min() <= -1.0:
            out.append(None)
            continue
        if len(ay) > 9:
            j = int(np.argmax(v[9:]))
            qy, qx, pk2 = int(ay[9 + j]), int(ax[9 + j]), float(v[9 + j])
        else:
            qy, qx, pk2 = py, px, -1.0
        out.append(_peak_read(n9, px - ox, py - oy, pk2, (qx - px, qy - py), tpl))
    return out


def _shift_field_on(c, ga, gb, bad_a, bad_b, a, tpl, stride, reach, zs, ha, hb, only):
    """`shift_field` on the card `c`: [a field for each zone size of `zs`], the rows `shift_field` gives, in its order.
    Called through `c.run`, as every routine on a card is.

    The same search, arranged for a card. `shift_field` takes one template at a time: its region of frame b, cut
    where the frame ends, a correlation by FFT, then the peak. Here the templates go a batch at a time:
    - every template's region is the same size, min(tpl + 2 reach, the frame), slid to stay inside the frame where
      the template is near an edge. It holds every placement `shift_field` tries; the placements more than `reach`
      from the template's own place, which that region does not have, are set to -1, as masked ones are. A peak on
      the rim of what `shift_field` searched then has a -1 beside it and is dropped, as a peak on a map's border is
      there: the same templates keep or lose their rows;
    - regions that coincide (two templates near the same edge; every template, where `reach` is larger than the
      frame, which is `integrity`'s whole-frame search) are transformed once;
    - the correlation is circular over the region's own size, not padded by the template's: the placements wanted
      are the ones that do not wrap;
    - each placement's normalisation and mask count come from the whole frame's summed-area tables in float64, as
      there, made once a frame, not once a template, and summed in its order (`_integral_on`): the same tables;
    - the card finds each map's peak, its 3 x 3 neighbourhood and its runner-up, and `_peak_read_many` reads them here.
    Which templates are clear of the masks, and each one's mean level, are worked out here from the same arrays as
    there, so they are the same to the bit. The correlations are single precision in both, by different FFTs, and
    the maps agree to a few 1e-7 (method section 52). With EXACT, the peak's numbers are not the maps' but exact, and
    so is which placement is the peak (`_peaks_exact`): every row is the CPU's to the bit (method section 133)."""
    xp = c.xp
    H, W = ga.shape
    spots = [(y0, x0) for y0 in (template_rows(H, tpl, stride) if only is None else only)
             for x0 in range(16, W - tpl - 16, stride) if not bad_a[y0:y0 + tpl, x0:x0 + tpl].any()]
    out = [[] for _ in zs]
    if spots:
        Sy, Sx = min(tpl + 2 * reach, H), min(tpl + 2 * reach, W)       # a region, and its placements
        Py, Px = Sy - tpl + 1, Sx - tpl + 1
        Ny, Nx = sfft.next_fast_len(Sy, True), sfft.next_fast_len(Sx, True)
        y0s, x0s = (np.array(v, dtype=np.int64) for v in zip(*spots))
        rys, rxs = np.clip(y0s - reach, 0, H - Sy), np.clip(x0s - reach, 0, W - Sx)
        got = None
        ha = c.up(ha) if ha is not None else _bandpass_on(c, c.up(ga))
        hb = c.up(hb) if hb is not None else _bandpass_on(c, c.up(gb))
        S1, S2, SB = _integral_on(c, hb), _integral_on(c, hb, square=True), _integral_on(c, c.up(bad_b))
        s1 = box_of(S1, 0, H, 0, W, tpl, tpl)
        norm = xp.sqrt(xp.maximum(box_of(S2, 0, H, 0, W, tpl, tpl) - s1 * s1 / (tpl * tpl), 1e-6))
        masked = (box_of(SB, 0, H, 0, W, tpl, tpl) > 0) | (norm < FLAT * tpl)    # a flat box is masked, as there
        # each region's norm, for how far its map's rounding can reach (ROUNDING): `_region_norm`'s arithmetic
        RY, RX = c.up(rys), c.up(rxs)
        R = c.down(xp.sqrt(xp.maximum(S2[RY + Sy, RX + Sx] - S2[RY, RX + Sx] - S2[RY + Sy, RX] + S2[RY, RX], 0.0)))
        tables = None
        if EXACT:                                                       # for `_peaks_exact`'s narrowing: `_Tables`' bounds
            g = 4 * (H + W + 8) * 2.0 ** -53 * 1.01
            tables = (S1, g * float(xp.abs(hb).astype(xp.float64).sum()), g * float(S2[-1, -1]))
        del S1, S2, SB, s1
        each = 28 * Ny * Nx + (30 + (9 if EXACT else 0)) * Py * Px + (40 * tpl * tpl if EXACT else 0)   # bytes a template, at the worst moment
        while got is None:
            n = c.batch(each, len(spots))
            try:
                parts = [_peaks_on(c, ha, hb, norm, masked, y0s[i:i + n], x0s[i:i + n], rys[i:i + n], rxs[i:i + n],
                                   tpl, reach, zs, (Sy, Sx), (Ny, Nx), R[i:i + n], tables) for i in range(0, len(spots), n)]
                got = [np.concatenate([p[k] for p in parts], axis=1) for k in range(6)] + [np.concatenate([p[6] for p in parts])]
            except c.errors as e:                                       # the card is full: half as many at once
                if not (c.full(e) and c.fewer()):
                    raise
        py, px, n9, pk2, qy, qx, es = got
        oy, ox = y0s - rys, x0s - rxs
        shown = es >= FLAT * tpl                                        # a template with no picture is not placed (`flat`)
        if BATCH_READ:                                                  # every peak of a zone read at once
            means = np.array([float(ga[y0:y0 + tpl, x0:x0 + tpl].mean()) for y0, x0 in spots])
            fields = []
            for k in range(len(zs)):
                y, x = py[k].astype(np.int64), px[k].astype(np.int64)
                keep = np.flatnonzero(shown & (y > 0) & (y < Py - 1) & (x > 0) & (x < Px - 1)
                                      & (n9[k].reshape(len(spots), -1).min(axis=1) > -1.0))
                p = _peak_read_many(n9[k][keep], x[keep] - ox[keep], y[keep] - oy[keep], pk2[k][keep],
                                    qx[k][keep].astype(np.int64) - x[keep], qy[k][keep].astype(np.int64) - y[keep], tpl)
                fields.append(np.column_stack([np.full(len(keep), float(a)), x0s[keep] + tpl / 2, y0s[keep] + tpl / 2, p[:, :6],
                                               means[keep], p[:, 6:]]).reshape(-1, len(SHIFT_COLS)))
            return fields
        for i, (y0, x0) in enumerate(spots):
            if not shown[i]:
                continue
            head = (a, x0 + tpl / 2, y0 + tpl / 2)
            mean = float(ga[y0:y0 + tpl, x0:x0 + tpl].mean())
            for k, rows in enumerate(out):
                y, x = int(py[k, i]), int(px[k, i])
                if not (0 < y < Py - 1 and 0 < x < Px - 1) or n9[k, i].min() <= -1.0:
                    continue                                            # on the rim of the search, the zone or a mask
                p = _peak_read(n9[k, i], x - int(ox[i]), y - int(oy[i]), float(pk2[k, i]),
                               (int(qx[k, i]) - x, int(qy[k, i]) - y), tpl)
                rows.append(head + p[:6] + (mean,) + p[6:])
    return [np.array(rows, dtype=np.float64).reshape(-1, len(SHIFT_COLS)) for rows in out]


_TABLE_SOURCE = r"""
// The summed-area table's two passes in NumPy's order (`integral`: np.cumsum down the columns, then along the rows),
// each entry the one before it plus its own value, one rounding each: a card's own cumulative sum adds in parallel,
// in another order, and its last bits differ.
extern "C" __global__ void mcd_down(double* a, long long H, long long W)
{
    long long j = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (j >= W) return;
    double acc = a[j];
    for (long long i = 1; i < H; ++i) { acc = acc + a[i * W + j]; a[i * W + j] = acc; }
}

extern "C" __global__ void mcd_across(double* a, long long H, long long W)
{
    long long i = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (i >= H) return;
    double* row = a + i * W;
    double acc = row[0];
    for (long long j = 1; j < W; ++j) { acc = acc + row[j]; row[j] = acc; }
}
"""
_tables = {}                    # each card's compiled kernels for the tables, or the reason it refused them


def _integral_on(c, a, square=False):
    """`integral(a, square)` on the card `c`, to the bit: the padded summed-area table in float64, the square made in
    double, and the two cumulative sums in NumPy's order (`_TABLE_SOURCE`). On the stand-in NumPy's own; on a card that
    will not take the code, CuPy's sums, which agree to their last bits (said once)."""
    xp = c.xp
    a = xp.asarray(a)
    H, W = a.shape
    out = xp.zeros((H + 1, W + 1), xp.float64)
    a64 = a.astype(xp.float64)
    out[1:, 1:] = a64 * a64 if square else a64
    if not c.real:
        return xp.cumsum(xp.cumsum(out, 0), 1)
    got = _tables.get(id(c))
    if got is None:
        try:
            got = tuple(c.xp.RawKernel(_TABLE_SOURCE, name, options=("--fmad=false",)) for name in ("mcd_down", "mcd_across"))
            for k in got:
                k.compile()
        except Exception as e:                                # noqa: BLE001 -- a compiler's refusal comes in many kinds
            got = f"{type(e).__name__}: {str(e).strip()[:300]}"
            import sys
            print(f"mcdonald: the graphics card would not take the summed-area tables' code ({got}). Its own sums are "
                  "used: the same tables but for their last bits.", file=sys.stderr, flush=True)
        _tables[id(c)] = got
    if isinstance(got, str):
        return xp.cumsum(xp.cumsum(out, 0), 1)
    down, across = got
    down(((W + 1 + 127) // 128,), (128,), (out, np.int64(H + 1), np.int64(W + 1)))
    across(((H + 1 + 127) // 128,), (128,), (out, np.int64(H + 1), np.int64(W + 1)))
    return out


# ---- the fused pass (IDEAS.md G3; the maintainer, 2026-11-13: "Build, keep fallback") ----------------------------------
# `_peaks_on` makes each template's map of matches and then goes over the maps about a dozen times, in double: the
# normalisation gathered, multiplied, divided, the masks put in, each zone cleared, the peak found, its square set
# aside, the runner-up found, the square put back (146 MB for 76 templates at 1080p; the card is bound by the memory it
# moves, not by arithmetic). The card's own code below never makes the maps. One thread a row of a map reads the
# correlation, divides by the normalisation, leaves out what the masks, the reach, the zone and the peak's square leave
# out, and keeps the row's highest match and where it is; the highest row is the peak. So a zone is two passes that
# read and write next to nothing, where it was a dozen that wrote. The arithmetic of a match is the plain pass's own
# (one multiplication and one division in double, nothing a compiler may fuse), and a tie goes to the first placement
# as `argmax` gives it: the six arrays that come back are the plain pass's to the last bit, which is what test_gpu
# holds on the card. NumPy cannot stand in for this, so the stand-in, and a card that will not take the code, use the
# plain pass (`_fused_kernels`).
FUSED = True                    # False: the plain pass on every card (a test's switch, and a way back)
_fused = {}                     # each card's compiled kernels, or the reason it refused them
_FUSED_SOURCE = r"""
__device__ bool mcd_out(const bool* masked, long long ry, long long rx, long long oy, long long ox, long long y, long long x,
                        int Wn, int reach, int zone)
{
    long long dy = y - oy, dx = x - ox;
    if (dy < 0) dy = -dy;
    if (dx < 0) dx = -dx;
    size_t at = (size_t)(ry + y) * (size_t)Wn + (size_t)(rx + x);
    return masked[at] || dy > reach || dx > reach || (zone >= 0 && dy <= zone && dx <= zone);
}

__device__ double mcd_match(const float* num, const double* norm, const bool* masked, float e, long long ry, long long rx,
                            long long oy, long long ox, long long i, long long y, long long x, int Ny, int Nx, int Wn,
                            int reach, int zone)
{
    size_t at = (size_t)(ry + y) * (size_t)Wn + (size_t)(rx + x);
    if (mcd_out(masked, ry, rx, oy, ox, y, x, Wn, reach, zone)) return -1.0;
    if (e < 1e-6f) return 0.0;
    float em = e > 1e-6f ? e : 1e-6f;
    return (double)num[((size_t)i * (size_t)Ny + (size_t)y) * (size_t)Nx + (size_t)x] / ((double)em * norm[at]);
}

extern "C" __global__
void mcd_rows(const float* num, const double* norm, const bool* masked, const float* e, const long long* ry,
              const long long* rx, const long long* oy, const long long* ox, const long long* py, const long long* px,
              int n, int Py, int Px, int Ny, int Nx, int Wn, int reach, int zone, int apart, double* rowmax, int* rowarg)
{
    long long tid = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (tid >= (long long)n * Py) return;
    long long i = tid / Py, y = tid % Py;
    long long ay = y - py[i];
    if (ay < 0) ay = -ay;
    double best = 0.0;
    int arg = 0;
    for (int x = 0; x < Px; ++x) {
        double v;
        long long ax = x - px[i];
        if (ax < 0) ax = -ax;
        if (apart >= 0 && ay <= apart && ax <= apart) v = -1.0;
        else v = mcd_match(num, norm, masked, e[i], ry[i], rx[i], oy[i], ox[i], i, y, x, Ny, Nx, Wn, reach, zone);
        if (x == 0 || v > best) { best = v; arg = x; }
    }
    rowmax[tid] = best;
    rowarg[tid] = arg;
}

extern "C" __global__
void mcd_points(const float* num, const double* norm, const bool* masked, const float* e, const long long* ry,
                const long long* rx, const long long* oy, const long long* ox, const long long* py, const long long* px,
                int n, int Py, int Px, int Ny, int Nx, int Wn, int reach, int zone, double* n9)
{
    long long tid = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (tid >= (long long)n * 9) return;
    long long i = tid / 9, k = tid % 9;
    long long y = py[i] + k / 3 - 1, x = px[i] + k % 3 - 1;
    y = y < 0 ? 0 : (y > Py - 1 ? Py - 1 : y);
    x = x < 0 ? 0 : (x > Px - 1 ? Px - 1 : x);
    n9[tid] = mcd_match(num, norm, masked, e[i], ry[i], rx[i], oy[i], ox[i], i, y, x, Ny, Nx, Wn, reach, zone);
}

// G9.2 (`_peaks_exact`): each row's highest value less its rounding, rho / the box's norm, outside the masks, the reach,
// the zone and the square of `apart` about (py, px); -1e300 where the row has none
extern "C" __global__
void mcd_low(const float* num, const double* norm, const bool* masked, const float* e, const long long* ry,
             const long long* rx, const long long* oy, const long long* ox, const long long* py, const long long* px,
             const double* rho, int n, int Py, int Px, int Ny, int Nx, int Wn, int reach, int zone, int apart, double* rowlow)
{
    long long tid = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (tid >= (long long)n * Py) return;
    long long i = tid / Py, y = tid % Py;
    long long ay = y - py[i];
    if (ay < 0) ay = -ay;
    double best = -1e300;
    for (int x = 0; x < Px; ++x) {
        long long ax = x - px[i];
        if (ax < 0) ax = -ax;
        if (!(apart >= 0 && ay <= apart && ax <= apart) && !mcd_out(masked, ry[i], rx[i], oy[i], ox[i], y, x, Wn, reach, zone)) {
            size_t at = (size_t)(ry[i] + y) * (size_t)Wn + (size_t)(rx[i] + x);
            double v = mcd_match(num, norm, masked, e[i], ry[i], rx[i], oy[i], ox[i], i, y, x, Ny, Nx, Wn, reach, zone);
            double lo = v - rho[i] / norm[at];
            if (lo > best) best = lo;
        }
    }
    rowlow[tid] = best;
}

// G9.2 (`_peaks_exact`): the placements whose exact value could reach `low` -- the map's value plus its rounding,
// rho / the box's norm, at least low -- outside the masks, the reach, the zone and the square of `apart` about (py, px)
extern "C" __global__
void mcd_cands(const float* num, const double* norm, const bool* masked, const float* e, const long long* ry,
               const long long* rx, const long long* oy, const long long* ox, const long long* py, const long long* px,
               const double* rho, const double* low, int n, int Py, int Px, int Ny, int Nx, int Wn, int reach, int zone,
               int apart, unsigned char* cand)
{
    long long tid = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (tid >= (long long)n * Py) return;
    long long i = tid / Py, y = tid % Py;
    long long ay = y - py[i];
    if (ay < 0) ay = -ay;
    unsigned char* row = cand + ((size_t)i * (size_t)Py + (size_t)y) * (size_t)Px;
    for (int x = 0; x < Px; ++x) {
        long long ax = x - px[i];
        if (ax < 0) ax = -ax;
        unsigned char k = 0;
        if (!(apart >= 0 && ay <= apart && ax <= apart) && !mcd_out(masked, ry[i], rx[i], oy[i], ox[i], y, x, Wn, reach, zone)) {
            size_t at = (size_t)(ry[i] + y) * (size_t)Wn + (size_t)(rx[i] + x);
            double v = mcd_match(num, norm, masked, e[i], ry[i], rx[i], oy[i], ox[i], i, y, x, Ny, Nx, Wn, reach, zone);
            k = v + rho[i] / norm[at] >= low[i] ? 1 : 0;
        }
        row[x] = k;
    }
}
"""


def _fused_kernels(c):
    """The card `c`'s own kernels for the fused pass (rows, points), compiled once a card; None for the stand-in, with
    FUSED off, or where the card would not take the code -- said once, and the plain pass does the work from then on:
    the same numbers."""
    if not FUSED or not c.real:
        return None
    got = _fused.get(id(c))
    if got is None:
        try:
            got = tuple(c.xp.RawKernel(_FUSED_SOURCE, name, options=("--fmad=false",)) for name in ("mcd_rows", "mcd_points", "mcd_cands", "mcd_low"))
            for k in got:
                k.compile()
        except Exception as e:                                # noqa: BLE001 -- a compiler's refusal comes in many kinds
            got = f"{type(e).__name__}: {str(e).strip()[:300]}"
            import sys
            print(f"mcdonald: the graphics card would not take the fused pass ({got}). The plain pass is used: "
                  "the same numbers, more slowly.", file=sys.stderr, flush=True)
        _fused[id(c)] = got
    return None if isinstance(got, str) else got


def _peaks_fused(c, kernels, full, e, norm, masked, y0s, x0s, rys, rxs, reach, zs, places):
    """`_peaks_on`'s six arrays from the correlations `full` (n x Ny x Nx, single precision, on the card) by the
    card's own code: no map of matches is made."""
    xp = c.xp
    rows_k, points_k = kernels[:2]
    n, Ny, Nx = full.shape
    Py, Px = places
    full, e = xp.ascontiguousarray(full, dtype=xp.float32), xp.ascontiguousarray(e, dtype=xp.float32)
    norm, masked = xp.ascontiguousarray(norm, dtype=xp.float64), xp.ascontiguousarray(masked, dtype=xp.bool_)
    RY, RX, OY, OX = (xp.ascontiguousarray(c.up(v), dtype=xp.int64) for v in (rys, rxs, y0s - rys, x0s - rxs))
    none = xp.zeros(n, xp.int64)
    rowmax, rowarg, n9 = xp.empty((n, Py), xp.float64), xp.empty((n, Py), xp.int32), xp.empty((n, 9), xp.float64)
    each = xp.arange(n)
    i32 = np.int32
    dims = (i32(n), i32(Py), i32(Px), i32(Ny), i32(Nx), i32(norm.shape[1]), i32(reach))
    grid = lambda count: ((int(count) + 127) // 128,)
    found = {}
    for z in sorted(set(zs)):                                             # each zone holds the smaller ones
        zone = i32(z if z >= 0 else -1)
        rows_k(grid(n * Py), (128,), (full, norm, masked, e, RY, RX, OY, OX, none, none, *dims, zone, i32(-1), rowmax, rowarg))
        py = rowmax.argmax(axis=1)
        px = rowarg[each, py].astype(xp.int64)
        points_k(grid(n * 9), (128,), (full, norm, masked, e, RY, RX, OY, OX, py, px, *dims, zone, n9))
        rows_k(grid(n * Py), (128,), (full, norm, masked, e, RY, RX, OY, OX, py, px, *dims, zone, i32(RUNNER_UP_APART), rowmax, rowarg))
        qy = rowmax.argmax(axis=1)
        found[z] = [c.down(v) for v in (py, px, n9.reshape(n, 3, 3), rowmax[each, qy], qy, rowarg[each, qy].astype(xp.int64))]
    return [np.stack([found[z][k] for z in zs]) for k in range(6)]


EXACT_BATCH = 128               # boxes whose exact values the card computes at once (about 100 MB at 128 px)


class _FusedMaps:
    """A batch's maps of matches as the card's own code reads them (`_FUSED_SOURCE`), never made: for `_peaks_exact`,
    each map's best place and value outside a square, and the candidates for its exact best (`mcd_cands`)."""

    def __init__(self, c, kernels, full, e, norm, masked, y0s, x0s, rys, rxs, reach, places):
        xp = self.xp = c.xp
        self.c, (self.rows_k, _, self.cands_k, self.low_k) = c, kernels
        self.n, Ny, Nx = full.shape
        self.Py, self.Px = places
        self.full, self.e = xp.ascontiguousarray(full, dtype=xp.float32), xp.ascontiguousarray(e, dtype=xp.float32)
        self.norm, self.masked = xp.ascontiguousarray(norm, dtype=xp.float64), xp.ascontiguousarray(masked, dtype=xp.bool_)
        self.R4 = tuple(xp.ascontiguousarray(c.up(v), dtype=xp.int64) for v in (rys, rxs, y0s - rys, x0s - rxs))
        i32 = np.int32
        self.dims = (i32(self.n), i32(self.Py), i32(self.Px), i32(Ny), i32(Nx), i32(norm.shape[1]), i32(reach))
        self.rowmax, self.rowarg = xp.empty((self.n, self.Py), xp.float64), xp.empty((self.n, self.Py), xp.int32)
        self.each = xp.arange(self.n)

    def _about(self, about):
        xp, c = self.xp, self.c
        if about is None:
            none = xp.zeros(self.n, xp.int64)
            return none, none, np.int32(-1)
        py, px = (xp.ascontiguousarray(c.up(v), dtype=xp.int64) for v in about)
        return py, px, np.int32(RUNNER_UP_APART)

    def best(self, z, about=None):
        """Each map's best place and its value (single precision's), outside RUNNER_UP_APART about `about`."""
        py, px, apart = self._about(about)
        self.rows_k(((self.n * self.Py + 127) // 128,), (128,), (self.full, self.norm, self.masked, self.e, *self.R4, py, px,
                                                                 *self.dims, np.int32(z if z >= 0 else -1), apart, self.rowmax, self.rowarg))
        y = self.rowmax.argmax(axis=1)
        return self.c.down(y), self.c.down(self.rowarg[self.each, y].astype(self.xp.int64)), self.c.down(self.rowmax[self.each, y])

    def low(self, z, about, rho):
        """Each map's highest value less its rounding (rho / the box's norm), outside the square about `about`."""
        py, px, apart = self._about(about)
        rowlow = self.xp.empty((self.n, self.Py), self.xp.float64)
        self.low_k(((self.n * self.Py + 127) // 128,), (128,), (self.full, self.norm, self.masked, self.e, *self.R4, py, px,
                                                                self.c.up(np.ascontiguousarray(rho, np.float64)), *self.dims,
                                                                np.int32(z if z >= 0 else -1), apart, rowlow))
        return self.c.down(rowlow.max(axis=1))

    def cands(self, z, about, low, rho):
        """(template, y, x) of each placement, outside the square about `about`, whose value could reach `low`."""
        xp, c = self.xp, self.c
        py, px, apart = self._about(about)
        cand = xp.empty((self.n, self.Py, self.Px), xp.uint8)
        self.cands_k(((self.n * self.Py + 127) // 128,), (128,), (self.full, self.norm, self.masked, self.e, *self.R4, py, px,
                                                                  c.up(np.ascontiguousarray(rho, np.float64)),
                                                                  c.up(np.ascontiguousarray(low, np.float64)), *self.dims,
                                                                  np.int32(z if z >= 0 else -1), apart, cand))
        return tuple(c.down(v).astype(np.int64) for v in xp.nonzero(cand))


class _PlainMaps:
    """The same as `_FusedMaps` from maps made whole, by array arithmetic: where NumPy stands in for the card, and on a
    card that will not take the card's own code."""

    def __init__(self, c, full, e, norm, masked, y0s, x0s, rys, rxs, reach, places):
        xp = self.xp = c.xp
        self.c, self.n, (self.Py, self.Px) = c, len(y0s), places
        Py, Px = places
        RY, RX, Y0, X0 = (c.up(v)[:, None, None] for v in (rys, rxs, y0s, x0s))
        self.yy, self.xx = xp.arange(Py)[None, :, None], xp.arange(Px)[None, None, :]
        self.N = norm[RY + self.yy, RX + self.xx]
        cm = full[:, :Py, :Px] / (xp.maximum(e, 1e-6)[:, None, None] * self.N)      # float64, as `zncc` divides
        cm[e < 1e-6] = 0.0
        self.oy, self.ox = Y0 - RY, X0 - RX
        self.out = masked[RY + self.yy, RX + self.xx] | (abs(self.yy - self.oy) > reach) | (abs(self.xx - self.ox) > reach)
        xp.putmask(cm, self.out, -1.0)
        self.cm, self.zones = cm, {}

    def _zone(self, z, about):
        if z not in self.zones:
            if z >= 0:
                zone = (abs(self.yy - self.oy) <= z) & (abs(self.xx - self.ox) <= z)
                self.zones = {z: (self.xp.where(zone, -1.0, self.cm), self.out | zone)}
            else:
                self.zones = {z: (self.cm, self.out)}
        cz, out = self.zones[z]
        if about is not None:
            py, px = (self.c.up(v)[:, None, None] for v in about)
            sq = (abs(self.yy - py) <= RUNNER_UP_APART) & (abs(self.xx - px) <= RUNNER_UP_APART)
            cz, out = self.xp.where(sq, -1.0, cz), out | sq
        return cz, out

    def best(self, z, about=None):
        cz = self._zone(z, about)[0].reshape(self.n, -1)
        j = cz.argmax(axis=1)
        return self.c.down(j // self.Px), self.c.down(j % self.Px), self.c.down(cz[self.xp.arange(self.n), j])

    def low(self, z, about, rho):
        cz, out = self._zone(z, about)
        lo = self.xp.where(out, -1e300, cz - self.c.up(rho)[:, None, None] / self.N)
        return self.c.down(lo.reshape(self.n, -1).max(axis=1))

    def cands(self, z, about, low, rho):
        cz, out = self._zone(z, about)
        c = self.c
        hit = ~out & (cz + c.up(rho)[:, None, None] / self.N >= c.up(low)[:, None, None])
        return tuple(c.down(v).astype(np.int64) for v in self.xp.nonzero(hit))


def _first_best(i, y, x, v, n, y_none, x_none):
    """For each of n templates, the candidate (i, y, x; in its map's order) whose value `v` is the highest, the first of
    equals: (y, x, value), (y_none, x_none, -1) for a template with none."""
    py, px, pv = np.array(y_none, np.int64), np.array(x_none, np.int64), np.full(n, -1.0)
    if len(i):
        order = np.lexsort((-v, i))                     # stable: of equal values, the first in the map's order
        first = order[np.r_[True, i[order][1:] != i[order][:-1]]]
        py[i[first]], px[i[first]], pv[i[first]] = y[first], x[first], v[first]
    return py, px, pv


def _peaks_exact(c, kernels, full, e, tz, et, hb, norm, masked, y0s, x0s, rys, rxs, tpl, reach, zs, places, R, tables=None,
                 fft_size=None):
    """`_peaks_on`'s six arrays with the peak's numbers exact (EXACT; method section 133): `_exact_peaks`'s choices and
    values, for a batch of templates on the card. `e` is each template's norm as the transforms use it (single
    precision), `tz` and `et` the templates less their means and their norms exactly (`_exact_template`), `R` each
    region's norm. The maps (`full`, single precision) say where to look, as in `_best`: each map's best place p, the
    candidates whose value could reach the least p's exact value can be, the highest exact value of those; then the
    3 x 3 about it, and the runner-up the same way outside the square about it. Every value read is `_exact_values`'s,
    computed here as on the CPU, so the rows are the CPU's to the bit. A search with more than FINER_FROM candidates is
    narrowed first by its template's map in double (`_finer`'s bound; `tables` is (the summed-area table of frame b,
    `_Tables`' two errors))."""
    xp = c.xp
    n, (Py, Px) = len(y0s), places
    maps = _FusedMaps(c, kernels, full, e, norm, masked, y0s, x0s, rys, rxs, reach, places) if kernels is not None \
        else _PlainMaps(c, full, e, norm, masked, y0s, x0s, rys, rxs, reach, places)
    del full
    rho = ROUNDING * np.asarray(R, dtype=np.float64)
    oy, ox = y0s - rys, x0s - rxs
    shown = c.down(et) >= FLAT * tpl                    # a template with no picture is not placed: nothing to read
    at = xp.arange(tpl)
    RY, RX = c.up(rys), c.up(rxs)
    every = np.arange(n)
    EXACTLY["templates"] += int(shown.sum())

    def value(i, y, x):
        """The exact values of templates i at the placements (y, x) of their maps: as many boxes at once as the card has
        room for (each takes about 60 times its own size while it is worked out), from EXACT_BATCH to 32 times that --
        each step is an operation of its own on the card, and a weak peak's search can ask for thousands."""
        v = np.empty(len(i))
        k = max(EXACT_BATCH, min(32 * EXACT_BATCH, c.batch(60 * 4 * tpl * tpl, len(i))))
        for s in range(0, len(i), k):
            I, Y, X = (c.up(np.ascontiguousarray(w[s:s + k])) for w in (i, y, x))
            boxes = hb[(RY[I] + Y)[:, None, None] + at[None, :, None], (RX[I] + X)[:, None, None] + at[None, None, :]]
            v[s:s + k] = c.down(_exact_values(xp, tz[I], et[I], boxes))
        EXACTLY["values"] += len(i)
        return v

    sums = None if tables is None else np.abs(c.down(_exact_sum(tz)))      # each template's sum, near 0

    def narrow(ci, cy, cx):
        """`_finer` for the card: the candidates of each template with more than FINER_FROM of them kept where their
        value in a map made again in double, within its bound, can reach the best such value less its bound."""
        counts = np.bincount(ci, minlength=n)
        heavy = np.flatnonzero(counts > FINER_FROM)
        if tables is None or not len(heavy):
            return ci, cy, cx
        S1, d1, d2 = tables
        Sy, Sx = Py + tpl - 1, Px + tpl - 1
        keep = np.ones(len(ci), bool)
        N = float(tpl * tpl)
        for s0 in range(0, len(heavy), 8):
            hv = heavy[s0:s0 + 8]
            Hd = c.up(hv)
            reg = hb[RY[Hd][:, None, None] + xp.arange(Sy)[None, :, None], RX[Hd][:, None, None] + xp.arange(Sx)[None, None, :]]
            num = c.fft.irfftn(c.fft.rfftn(reg.astype(xp.float64), s=fft_size, axes=(1, 2))
                               * xp.conj(c.fft.rfftn(tz[Hd], s=fft_size, axes=(1, 2))), s=fft_size, axes=(1, 2))
            for j, h in enumerate(hv):
                at = np.flatnonzero(ci == h)
                Y, X = c.up(cy[at]), c.up(cx[at])
                c64 = c.down(num[j, Y, X])
                nrm = c.down(norm[RY[int(h)] + Y, RX[int(h)] + X])
                Yf, Xf = RY[int(h)] + Y, RX[int(h)] + X
                s1 = np.abs(c.down(S1[Yf + tpl, Xf + tpl] - S1[Yf, Xf + tpl] - S1[Yf + tpl, Xf] + S1[Yf, Xf]))
                eh = float(c.down(et[int(h)]))
                c64 = c64 / (eh * nrm)
                n2 = nrm * nrm
                d_n2 = d2 + (2 * s1 * d1 + d1 ** 2) / N + 4 * 2.0 ** -53 * (n2 + 2 * s1 * s1 / N)
                dnn = np.where(d_n2 < 0.5 * n2, d_n2 / (2 * n2 * np.maximum(1 - d_n2 / n2, 0.5)), np.inf)
                b64 = 1.01 * (FFT_ROUNDING * float(R[int(h)]) + (s1 + d1) / N * float(sums[int(h)])) / (eh * nrm) + 1.02 * dnn + 1e-13
                keep[at] = c64 + b64 >= float(np.max(c64 - b64))
                EXACTLY["finer"] = EXACTLY.get("finer", 0) + 1
        return ci[keep], cy[keep], cx[keep]

    def low(z, about, ok):
        """The least the exact best can be, the highest value less its rounding of each map; infinite where `ok` is not."""
        return np.where(ok, maps.low(z, about, rho), np.inf)
    found = {}
    for z in sorted(set(zs)):
        my, mx, mv = maps.best(z)
        ok = shown & (mv > -1.0)
        ci, cy, cx = maps.cands(z, None, low(z, None, ok), rho)
        for k in np.bincount(ci, minlength=n)[ok]:
            _counted(k)
        ci, cy, cx = narrow(ci, cy, cx)
        zero = np.zeros(n, np.int64)
        py, px, _ = _first_best(ci, cy, cx, value(ci, cy, cx), n, zero, zero)    # none: (0, 0), on the rim, dropped
        ok &= (py > 0) & (py < Py - 1) & (px > 0) & (px < Px - 1)
        # the 3 x 3 about each peak, -1 where left out; and the runner-up's candidates, outside the square about it
        d = np.arange(-1, 2)
        y9 = np.ascontiguousarray(np.broadcast_to(np.clip(py[:, None, None] + d[None, :, None], 0, Py - 1), (n, 3, 3)))
        x9 = np.ascontiguousarray(np.broadcast_to(np.clip(px[:, None, None] + d[None, None, :], 0, Px - 1), (n, 3, 3)))
        dy, dx = np.abs(y9 - oy[:, None, None]), np.abs(x9 - ox[:, None, None])
        out9 = (c.down(masked[RY[:, None, None] + c.up(y9), RX[:, None, None] + c.up(x9)]) | (dy > reach) | (dx > reach)
                | ((z >= 0) & (dy <= z) & (dx <= z)))
        ok &= ~out9.reshape(n, -1).any(axis=1)
        qv = maps.best(z, (py, px))[2]
        ri, ry, rx = maps.cands(z, (py, px), low(z, (py, px), ok & (qv > -1.0)), rho)
        for k in np.bincount(ri, minlength=n)[ok & (qv > -1.0)]:
            _counted(k)
        ri, ry, rx = narrow(ri, ry, rx)
        sel = np.repeat(ok, 9)
        k = int(sel.sum())
        v = value(np.concatenate([np.repeat(every, 9)[sel], ri]), np.concatenate([y9.ravel()[sel], ry]),
                  np.concatenate([x9.ravel()[sel], rx]))
        n9 = np.full(n * 9, -1.0)
        n9[sel] = v[:k]
        qy, qx, pk2 = _first_best(ri, ry, rx, v[k:], n, py, px)                   # none: the peak itself, and -1
        found[z] = [py, px, n9.reshape(n, 3, 3), pk2, qy, qx]
    return [np.stack([found[z][k] for z in zs]) for k in range(6)]


def _peaks_on(c, ha, hb, norm, masked, y0s, x0s, rys, rxs, tpl, reach, zs, region, fft_size, R=None, tables=None):
    """One batch of `_shift_field_on`'s templates (top-left corners y0s, x0s in frame a; their regions' in frame b
    rys, rxs): for each zone size of `zs` and each template, the peak's place in its map, its 3 x 3 neighbourhood,
    the runner-up's height and place -- six arrays brought back from the card, the zones along their first axis -- and
    a seventh, each template's own norm (`e`: its band-passed spread times its side), for `flat`. With EXACT, every
    value and the norm exact (`_peaks_exact`; `R`, each region's norm, bounds the maps' rounding).
    A neighbourhood off the map's edge is filled from the edge: the caller drops such a peak before reading it."""
    xp = c.xp
    (Sy, Sx), n = region, len(y0s)
    Py, Px = Sy - tpl + 1, Sx - tpl + 1
    at = xp.arange(tpl)
    Y0, X0, RY, RX = (c.up(v)[:, None, None] for v in (y0s, x0s, rys, rxs))
    t = ha[Y0 + at[None, :, None], X0 + at[None, None, :]]
    tzd, ed = _exact_template(xp, t) if EXACT else (None, None)
    tz = t - t.mean(axis=(1, 2), keepdims=True)
    e = xp.sqrt((tz * tz).sum(axis=(1, 2)))
    ft = c.fft.rfftn(tz, s=fft_size, axes=(1, 2))
    del t, tz
    uniq, inv = np.unique(np.stack([rys, rxs], 1), axis=0, return_inverse=True)   # regions that coincide, once
    UY, UX = (c.up(uniq[:, k])[:, None, None] for k in (0, 1))
    fr = c.fft.rfftn(hb[UY + xp.arange(Sy)[None, :, None], UX + xp.arange(Sx)[None, None, :]], s=fft_size, axes=(1, 2))
    fr = fr if len(uniq) == 1 else fr[c.up(inv.ravel())]
    full = c.fft.irfftn(fr * xp.conj(ft), s=fft_size, axes=(1, 2))
    del fr, ft
    kernels = _fused_kernels(c)
    if EXACT:                                                             # the peak's numbers exact (G9.2)
        return _peaks_exact(c, kernels, full, e, tzd, ed, hb, norm, masked, y0s, x0s, rys, rxs, tpl, reach, zs, (Py, Px), R,
                            tables, fft_size) + [c.down(ed)]
    if kernels is not None:                                               # the card's own code: no maps (G3)
        return _peaks_fused(c, kernels, full, e, norm, masked, y0s, x0s, rys, rxs, reach, zs, (Py, Px)) + [c.down(e)]
    num = full[:, :Py, :Px]
    del full
    yy, xx = xp.arange(Py)[None, :, None], xp.arange(Px)[None, None, :]
    cm = num / (xp.maximum(e, 1e-6)[:, None, None] * norm[RY + yy, RX + xx])    # float64, as `zncc` divides
    del num
    cm[e < 1e-6] = 0.0                                                    # a flat template matches nothing
    oy, ox = Y0 - RY, X0 - RX                                             # the template's own place in its map
    xp.putmask(cm, masked[RY + yy, RX + xx] | (abs(yy - oy) > reach) | (abs(xx - ox) > reach), -1.0)
    found = {}
    rows, each = xp.arange(n), xp.arange(n)[:, None, None]
    flat = cm.reshape(n, -1)

    def square(y, x, half):
        """Each map's own square of placements within `half` of (y, x), cut at the map's edge: its indices."""
        d = xp.arange(-half, half + 1)
        return each, xp.clip(y + d[None, :, None], 0, Py - 1), xp.clip(x + d[None, None, :], 0, Px - 1)
    for z in sorted(set(zs)):                                             # each zone holds the smaller ones
        if z >= 0:
            cm[square(oy, ox, z)] = -1.0
        j = flat.argmax(axis=1)
        py, px = j // Px, j % Px
        n9 = cm[square(py[:, None, None], px[:, None, None], 1)]
        # the runner-up: the highest match outside the square about the peak, which is set to -1 for the looking and
        # put back after (a few hundred placements a map, where a copy of every map was two passes over them all)
        about = square(py[:, None, None], px[:, None, None], RUNNER_UP_APART)
        was = cm[about]
        cm[about] = -1.0
        q = flat.argmax(axis=1)
        found[z] = [c.down(v) for v in (py, px, n9, flat[rows, q], q // Px, q % Px)]
        cm[about] = was
    return [np.stack([found[z][k] for z in zs]) for k in range(6)] + [c.down(e)]


def still_score(ga, gb, bad_a, bad_b, tpl=128, stride=192, ha=None, hb=None):
    """Median same-position ZNCC of clean templates: near 1 when the scene (or
    a static pattern that dominates it) has not moved between the two frames."""
    ha = bandpass(ga) if ha is None else ha
    hb = bandpass(gb) if hb is None else hb
    out = []
    for y0 in range(16, ga.shape[0] - tpl - 16, stride):
        for x0 in range(16, ga.shape[1] - tpl - 16, stride):
            sl = (slice(y0, y0 + tpl), slice(x0, x0 + tpl))
            if bad_a[sl].any() or bad_b[sl].any():
                continue
            a, b = ha[sl] - ha[sl].mean(), hb[sl] - hb[sl].mean()
            d = np.sqrt((a * a).sum() * (b * b).sum())
            if d > 1e-6:
                out.append(float((a * b).sum() / d))
    return float(np.median(out)) if out else 0.0


def moved(f, placed=None, share=0.2):
    """Whether a field with zero shift left out has found the scene moving: a fifth or more of the templates placed
    (`placed`: as many as the field with zero allowed has; the field itself has lost those whose peak sat on the
    zone's rim) sure of their match, or a consensus among them (`layers_of`: the sure ones, or the vote of those sure
    only across their streaks). Else the exclusion left chance peaks, and the scene is held still."""
    placed = len(f) if placed is None else placed
    return bool(len(f)) and (len(good(f)) >= share * max(placed, 1) or layers_of(f)["all"] is not None)


def shift_field_auto(ga, gb, bad_a, bad_b, ha=None, hb=None, **kw):
    """shift_field, with zero shift allowed when the scene is held still on
    screen: its true peak then lies inside the excluded zone, and what is left
    are chance peaks far away. Still means that with the zone left out no fifth
    of the templates is sure of its match and there is no consensus (`moved`).
    Returns (field, still). A still field can be locked by a static pattern, so
    read its shifts as "no more than".

    Until 2026-10-28 a same-position ZNCC of 0.9 or more was still by itself, and
    the field was then read with zero allowed alone. On terrain streaked along
    its own motion (PR051) that score stays above 0.9 through a step of 15-35
    px, and the field read with zero allowed splits between the streaks matched
    on themselves at zero and the step: the group blended them (7 px for a step
    of 18), or zero won. Both fields now come from the one search (`zeros`),
    and the one with zero left out is read first: on a picture truly held it
    keeps a handful of templates (the peaks sit on the zone's rim and are
    dropped), on the streaks it keeps the step."""
    ha = bandpass_kept(ga) if ha is None else ha
    hb = bandpass_kept(gb) if hb is None else hb
    f, fz = shift_field(ga, gb, bad_a, bad_b, ha=ha, hb=hb, zeros=(kw.pop("zero", 4), -1), **kw)
    if moved(f, len(fz)):
        return f, False
    return fz, True


def good(f, pk_min=PK_MIN, pk_gap=PK_GAP):
    """The templates sure of their match: a peak of pk_min or more, pk_gap or more above the runner-up."""
    return f[(f[:, 5] >= pk_min) & (f[:, 5] - f[:, 6] >= pk_gap)]


def ridged(f, pk_min=PK_MIN):
    """The templates sure only across a ridge: a peak of pk_min or more with the runner-up within the gap, so that
    `peak_information` kept their information across the line to it alone (rows with a ridge)."""
    if f.shape[1] < len(SHIFT_COLS):
        return f[:0]
    return f[(f[:, 5] >= pk_min) & (f[:, 13] > 0)]


def _matrices(w):
    return [np.array([[r[0], r[2]], [r[2], r[1]]]) for r in np.asarray(w, dtype=np.float64).reshape(-1, 3)]


def weighted_shift(v, w, huber=2.5):
    """The shift a group of templates agree on, each weighed by its own information (rows of wxx, wyy, wxy), and
    its covariance: generalised least squares, the information scaled down where the members scatter more than it
    says (their pulls' robust spread, where over 1 -- a real scene is never as rigid as its peaks), and a member
    further out than `huber` sigma weighed down to there. Returns (shift, covariance 2x2, scale), or None where
    no direction is constrained (every member a ridge along the same line)."""
    v, Ws = np.asarray(v, dtype=np.float64).reshape(-1, 2), _matrices(w)

    def solve(ws):
        S = sum(ws)
        if np.linalg.eigvalsh(S).min() <= 1e-9:                     # sigma of 30,000 px or more along some line
            return None, None
        return np.linalg.solve(S, sum(W @ x for W, x in zip(ws, v))), np.linalg.inv(S)

    m, C = solve(Ws)
    if m is None:
        return None
    pulls, worst = [], np.zeros(len(v))
    for i, (d, W) in enumerate(zip(v - m, Ws)):
        ev, vec = np.linalg.eigh(W)
        p = [abs(u @ d) * np.sqrt(e) for e, u in zip(ev, vec.T) if e > 1e-9]
        pulls += p
        worst[i] = max(p) if p else 0.0
    scale = 1.0
    if len(pulls) > 2:                                              # the fit took two degrees of freedom
        scale = max(1.0, 1.4826 * float(np.median(pulls)) * np.sqrt(len(pulls) / (len(pulls) - 2)))
    f = np.minimum(1.0, huber * scale / np.maximum(worst, 1e-12)) / scale ** 2
    m, C = solve([W * fi for W, fi in zip(Ws, f)])
    return (m, C, float(scale)) if m is not None else None


# The vote of the templates sure only across their streaks (2026-10-28, PR051's catch-up steps of 70-140 px along
# the terrain's streaks, where a pair has 0-2 templates sure both ways): along its ridge such a template's match is
# ambiguous by the streaks' own period (the runner-up 13 px along at the peak's height), but its peak is a vote for
# one of the places, and the true shift is the one place every template votes for. The largest cluster of votes
# must lead the next cluster, a ridge's length or more away, by VOTE_LEAD sigmas of a split vote (n1 - n2 over
# sqrt(n1 + n2)): on those pairs the lead is 2.0-3.4 sigma (26 against 13 votes, 32 against 10); on a hold read with
# zero left out a handful of templates survive and no cluster forms; on a pair that moved along its streaks and was
# read with zero allowed the streaks' self-match at zero and the step split the vote (1.1-1.7 sigma): no vote.
VOTE_LEAD = 2.0
VOTE_FLOOR_PX = 1.0     # a vote's resolution along the ridge is the cluster's own scatter, at least this


def _ridge_axes(W):
    """(along, across) unit vectors of a ridge template's information matrix W (none along the ridge)."""
    ev, vec = np.linalg.eigh(W)
    return vec[:, 0], vec[:, 1]


def _vote(v, w, vr, wr, rr, tolx, toly, minn):
    """The vote of all the templates, sure or ridged, each shift a vote for a place (see VOTE_LEAD): (shift, members,
    membership among the sure, covariance, membership among the ridged) or None where no cluster of `minn` leads."""
    allv = np.vstack([v, vr])
    near = lambda p: (np.abs(allv[:, 0] - p[0]) < tolx) & (np.abs(allv[:, 1] - p[1]) < toly)
    counts = np.array([near(p).sum() for p in allv])
    p = np.median(allv[near(allv[int(np.argmax(counts))])], 0)
    m = near(p)
    n1 = int(m.sum())
    if n1 < minn:
        return None
    apart = max(2 * tolx, float(np.median(rr)) if len(rr) else 0.0)
    far = np.hypot(allv[:, 0] - p[0], allv[:, 1] - p[1]) >= apart
    n2 = int(counts[far].max()) if far.any() else 0
    if n1 - n2 < VOTE_LEAD * np.sqrt(n1 + n2):
        return None
    keep, keep_r = m[:len(v)], m[len(v):]
    # each ridge member's vote is a measurement along its ridge, good to the cluster's own scatter there
    axes = [_ridge_axes(W) for W in _matrices(wr[keep_r])]
    res = [float((x - p) @ u) for x, (u, _) in zip(vr[keep_r], axes)]
    sigma = max(1.4826 * float(np.median(np.abs(res))) if res else 0.0, VOTE_FLOOR_PX)
    Ws = [np.array([[r[0], r[2]], [r[2], r[1]]]) + np.outer(u, u) / sigma ** 2 for r, (u, _) in zip(wr[keep_r], axes)]
    rows = np.vstack([np.asarray(w, float).reshape(-1, 3)[keep]] + [[W[0, 0], W[1, 1], W[0, 1]] for W in Ws])
    got = weighted_shift(np.vstack([v[keep], vr[keep_r]]), rows)
    if got is None:
        return None
    # the group's error along the ridge is no less than the vote's resolution
    if axes:
        U = sum(np.outer(u, u) for u, _ in axes)
        ubar = np.linalg.eigh(U)[1][:, -1]
        C = got[1] + sigma ** 2 * np.outer(ubar, ubar)
    else:
        C = got[1]
    if np.sqrt(C[0, 0]) > tolx or np.sqrt(C[1, 1]) > toly:
        return None
    return got[0], n1, keep, C, keep_r


def consensus(v, tolx=6.0, toly=2.5, minn=8, w=None, ridge=None, min_sure=3):
    """The largest group of shifts agreeing within the tolerances: (shift, members, boolean membership, covariance,
    membership among the ridge templates) or None.

    Without `w` the group's median and no covariance. With `w`, each template's information (rows of wxx, wyy,
    wxy), the group's shift is `weighted_shift`'s, with its covariance; and `ridge`, the templates sure only across
    a ridge -- (shifts, information, ridge px), as `ridged` has them -- join the group where they agree with it
    across the ridge within the tolerance and along it within the ridge's reach plus the tolerance. They count as
    members, towards `minn`; they fix nothing along their ridge, so the group also needs `min_sure` templates sure
    both ways, and a shift the group leaves unconstrained along some line (its sigma over the tolerance) is none.
    Where the templates sure both ways are fewer than `min_sure`, the templates vote (`_vote`, VOTE_LEAD): the
    largest cluster of their shifts, ridged ones at their own place along their ridge, is the group where it leads
    every other cluster decisively, and its error along the ridge is at least the cluster's own scatter."""
    v = np.asarray(v, dtype=np.float64).reshape(-1, 2)
    vr, wr, rr = (np.zeros((0, 2)), np.zeros((0, 3)), np.zeros(0)) if ridge is None else \
        (np.asarray(ridge[0], float).reshape(-1, 2), np.asarray(ridge[1], float).reshape(-1, 3), np.asarray(ridge[2], float).ravel())
    if len(v) + len(vr) < minn or (w is None and len(v) < 1):
        return None
    near = lambda p: (np.abs(v[:, 0] - p[0]) < tolx) & (np.abs(v[:, 1] - p[1]) < toly)
    sure = w is None or len(v) >= min_sure
    if sure:
        seed = v[int(np.argmax([near(p).sum() for p in v]))]
        p = np.median(v[near(seed)], 0)
        keep = near(p)
        keep_r = np.zeros(len(vr), bool)
        for i, (x, W, r) in enumerate(zip(vr, _matrices(wr), rr)):
            u, t = _ridge_axes(W)                                   # along the ridge (no information), across it
            tol = lambda e: float(np.hypot(tolx * e[0], toly * e[1]))
            d = x - p
            keep_r[i] = abs(d @ t) < tol(t) and abs(d @ u) < r + tol(u)
        sure = keep.sum() + keep_r.sum() >= minn and (w is None or keep.sum() >= min_sure)
    if not sure:
        return None if w is None else _vote(v, w, vr, wr, rr, tolx, toly, minn)
    if w is None:
        return np.median(v[keep], 0), int(keep.sum()), keep, None, keep_r
    got = weighted_shift(np.vstack([v[keep], vr[keep_r]]), np.vstack([np.asarray(w, float).reshape(-1, 3)[keep], wr[keep_r]]))
    if got is None or np.sqrt(got[1][0, 0]) > tolx or np.sqrt(got[1][1, 1]) > toly:
        return None
    return got[0], int(keep.sum() + keep_r.sum()), keep, got[1], keep_r


def layers_of(f, ani_striated=ANI_STRIATED, ani_isotropic=ANI_ISOTROPIC, dark_below=None, tol=(6.0, 2.5), minn=8):
    """Per-class consensus for one frame pair, and how many motion groups the
    good templates fall into regardless of texture. Each class's entry is
    (shift, members, covariance), the covariance None for rows without one.
    dark_below: keep only striated templates darker than this level (open sea
    is dark in white-hot IR; striated cloud is not)."""
    g, r = good(f), ridged(f)
    own = f.shape[1] >= len(SHIFT_COLS)                              # rows with each template's own error
    res = {"n_good": len(g), "n_tpl": len(f), "n_ridge": len(r)}
    sel = {"all": np.ones(len(g), bool), "striated": g[:, 7] < ani_striated, "isotropic": g[:, 7] >= ani_isotropic}
    selr = {"all": np.ones(len(r), bool), "striated": r[:, 7] < ani_striated, "isotropic": r[:, 7] >= ani_isotropic}
    if dark_below is not None:
        sel["striated"] &= g[:, 9] < dark_below
        selr["striated"] &= r[:, 9] < dark_below

    def agree(gg, rr):
        if not own:
            return consensus(gg[:, 3:5], tol[0], tol[1], minn)
        return consensus(gg[:, 3:5], tol[0], tol[1], minn, w=gg[:, 10:13], ridge=(rr[:, 3:5], rr[:, 10:13], rr[:, 13]))

    for name in sel:
        c = agree(g[sel[name]], r[selr[name]])
        res[name] = None if c is None else (c[0], c[1], c[3])
    first = agree(g, r)
    res["groups"], res["inliers"] = 0, 0.0
    if first is not None:
        second = agree(g[~first[2]], r[~first[4]])
        if second is not None and np.hypot(*(second[0] - first[0])) < 2 * tol[0]:
            second = None                                 # the first group's own scatter, not a layer
        res["groups"] = 1 + (second is not None)
        res["inliers"] = (first[1] + (second[1] if second else 0)) / max(len(g) + len(r), 1)
        res["group_gap"] = float(np.hypot(*(second[0] - first[0]))) if second else 0.0
    return res


def windowed(series, n0, n1, k, half=15, need=24):
    """Mean vector over +-half frames of a {first frame of pair: vector} series
    whose pairs span k frames; needs `need` pairs so that a window at the edge
    of a gap is not part-filled."""
    out = {}
    for n in range(n0, n1 + 1):
        v = [series[a] for a in range(n - half - k // 2, n + half - k // 2) if a in series]
        if len(v) >= need:
            out[n] = np.mean(v, 0)
    return out


# ---- cadence and transients -------------------------------------------------------------
def _series_chunk(job):
    clip, a, b, ok = job
    h0, h1, w0, w1 = clip.H // 7, 6 * clip.H // 7, clip.W // 9, 8 * clip.W // 9
    prev, rows = None, []
    for n in range(max(a - 1, clip.n0), b + 1):
        g = clip.grey(n)[h0:h1, w0:w1]
        if n >= a:
            d = np.nan if prev is None else float(np.abs(g - prev)[ok].mean())
            rows.append((n, d, float(g[ok].std())))
        prev = g
    return rows


def frame_series(clip, masks=None, procs=None, progress=None, stop=None):
    """Per frame: mean |difference| from the previous frame and the scene's sd,
    both over the central, unmasked area."""
    h0, h1, w0, w1 = clip.H // 7, 6 * clip.H // 7, clip.W // 9, 8 * clip.W // 9
    ok = np.ones((h1 - h0, w1 - w0), bool) if masks is None else ~(masks["blocks"] | masks["graphics"])[h0:h1, w0:w1]
    n = workers(procs, clip.W * clip.H)
    edges = np.linspace(clip.n0, clip.n1 + 1, max(n, 1) * 3 + 1).astype(int)
    # the clip itself goes to each chunk, not its path to open again: an ffprobe a chunk, three chunks a worker
    jobs = [(clip, int(a), int(b) - 1, ok) for a, b in zip(edges[:-1], edges[1:]) if b > a]
    done = pooled(n, _series_chunk, jobs, progress=progress, stop=stop, what="Survey", pixels=clip.W * clip.H)
    return np.array([r for rows in done for r in rows])


def repeats(series):
    """Frames that repeat their predecessor: a difference far below the local
    norm (a fixed threshold mistakes quiet, low-contrast footage for repeats)."""
    n, d = series[:, 0].astype(int), series[:, 1]
    out = []
    for i in range(1, len(n)):
        loc = d[max(1, i - 10):i + 11]
        loc = loc[np.isfinite(loc)]
        if np.isfinite(d[i]) and d[i] < 0.2 * np.median(loc) and d[i] < 0.35:
            out.append(int(n[i]))
    return out


def transients(series, frac=0.35, max_len=40):
    """Runs of frames whose scene contrast collapses (flat calibration field,
    gain transient, blank between fields of view). Returns [(first, last)]."""
    n, sd = series[:, 0].astype(int), series[:, 2]
    ref = ndimage.median_filter(sd, size=61, mode="nearest")
    low = sd < frac * ref
    runs, i = [], 0
    while i < len(n):
        if low[i]:
            j = i
            while j + 1 < len(n) and low[j + 1]:
                j += 1
            if j - i + 1 <= max_len:
                runs.append((int(n[i]), int(n[j])))
            i = j + 1
        else:
            i += 1
    return runs


def zoom_ratio(clip, n_before, n_after, masks, boresight=None):
    """Zoom ratio across a blank, from the imagery: the later frame shrunk by s
    and matched about the boresight of the earlier one (s > 1: zoomed in), and
    the reverse (reported as s < 1). Coarse scan, then a fine one. Returns
    (s, ZNCC, (dx, dy) of the match from a boresight-centred zoom, ZNCC at s = 1).
    Trust s only when the ZNCC is high (>= 0.6). It looks within 60 px of the boresight and leaves the
    overlay to match itself: where the scene moves on during the blank, or the overlay is large, use
    `zoom_fit`, which searches the whole picture and says "unknown" when it has not found the scale."""
    bx, by = boresight or (clip.W / 2, clip.H / 2)

    def clean(n):
        g = clip.grey(n)
        return np.where(frame_mask(clip.rgb(n), masks), ndimage.median_filter(g, 25), g)

    fb, fa = clean(n_before), clean(n_after)

    def fit(wide, nar, s):
        same = s < 1.25                                   # same scale: the scene may have swept on, so
        fx, fy, m = (0.35, 0.30, int(0.33 * clip.W)) if same else (0.17, 0.14, 60)   # a small template, a wide search
        x0, x1, y0, y1 = int(fx * clip.W), int((1 - fx) * clip.W), int(fy * clip.H), int((1 - fy) * clip.H)
        small = ndimage.zoom(ndimage.gaussian_filter(nar, max(0.5 * s, 0.5)), 1 / s, order=1)
        t = small[int(y0 / s):int(y1 / s), int(x0 / s):int(x1 / s)]
        if min(t.shape) < 24:
            return -1.0, (0.0, 0.0)
        hp = 30 if same else 8                            # fine texture (sea) decorrelates in ~0.3 s
        t = t - ndimage.gaussian_filter(t, hp)
        ex, ey = bx + (x0 - bx) / s, by + (y0 - by) / s
        ya, xa = max(int(ey) - min(m, int(0.28 * clip.H)), 0), max(int(ex) - m, 0)
        img = wide[ya:int(ey) + t.shape[0] + m, xa:int(ex) + t.shape[1] + m]
        if img.shape[0] <= t.shape[0] or img.shape[1] <= t.shape[1]:
            return -1.0, (0.0, 0.0)
        c = zncc(t, img - ndimage.gaussian_filter(img, hp))
        py, px = np.unravel_index(np.argmax(c), c.shape)
        return float(c[py, px]), (xa + px - ex, ya + py - ey)

    best = {}
    for sign, wide, nar in ((+1, fb, fa), (-1, fa, fb)):
        coarse = {s: fit(wide, nar, s) for s in np.arange(1.0, 9.01, 0.5)}
        s0 = max(coarse, key=lambda k: coarse[k][0])
        fine = {round(float(s), 2): fit(wide, nar, s) for s in np.arange(max(s0 - 0.5, 1.0), s0 + 0.51, 0.1)}
        for s, v in {**coarse, **fine}.items():
            key = round(float(s) if sign > 0 else 1 / float(s), 4)
            if key not in best or v[0] > best[key][0]:
                best[key] = v
    s = max(best, key=lambda k: best[k][0])
    return s, best[s][0], best[s][1], best.get(1.0, (np.nan,))[0]


# ---- the zoom across a blank, from the whole picture ------------------------------------
# A zoom on the MQ-9's MTS-B happens inside a short burst of blank or flash frames, and `zoom_ratio` failed on the
# first real ones it met. Each constant below is one of those failures (2026-10-20; docs/history/handoff-zoom-slew.md):
# - AARO's Puerto Rico clip: the ground moved 300-400 px during each ~15-frame blank, and a search within +-60 px of
#   the boresight read x1.0 at every switch. `zoom_fit` searches the whole earlier picture.
# - PR27 unmasked: the static overlay (reticle, cyan "N", corner brackets, black boxes) matched itself at x1.00, ZNCC
#   0.75, even against a blank white frame. The overlay is filled, the frame high-passed, and the filled pixels zeroed
#   so they match nothing.
# - PR27's 89-s step: featureless haze fitted x6.00 at ZNCC 0.25, on the grid's edge. Such a fit is not a number.
# - PR27's 134-s burst: x1.00 at ZNCC 0.45, from the detector's fixed pattern and the vignette's ring, which do not
#   move with the scene -- and AARO says the camera zoomed there. The fixed pattern is taken out (a temporal median
#   over a stretch of the same optics, `zoom_fixed`), and either answer, a step or none, must beat the other by a
#   margin.
# - The Puerto Rico clip again: high-passed before shrinking, x5 kept only the finest detail (ZNCC 0.25, 0.62 the other
#   way round); and the highest ZNCC went to the grid's far end on its sea (x8 at 0.48, the truth x3.05 at 0.44). The
#   scale is chosen by the peak's prominence over its own correlation surface (`_zoom_score`).
ZOOM_LO, ZOOM_HI = 1 / 8, 8.0   # the scale searched: narrower over wider, either way round
ZOOM_COARSE = 1.06              # the coarse grid's step, a factor; the refinement's is ZOOM_FINE about the best
ZOOM_FINE = 1.005
ZOOM_MIN_ZNCC = 0.15            # a fit under this has not found the scale, however it stands out
ZOOM_MIN_PROM = 8.0             # the peak's prominence (`_zoom_score`) the best scale must reach
ZOOM_PROM_RATIO = 1.25          # ... and its lead over the best scale ZOOM_APART or more away from it, and over x1
ZOOM_SAME = 1.08                # a best scale within this factor of 1 is "no step"
ZOOM_APART = 1.25
ZOOM_MIN_SHARE = 0.6            # of a placement's pixels, the share that must be picture, not overlay
ZOOM_FLAT = 0.05                # grey levels: a placement whose fine detail has an rms under this is no picture
ZOOM_STRONG = 0.5               # a fit whose ZNCC is this or more on the coarse grid ...
ZOOM_ZNCC_LEAD = 2.0            # ... and this many times its rival's leads it whatever their prominences (PR144's x5.8)
ZOOM_FIXED_MAX = 0.7            # of a frame's fine detail, the share the fixed pattern may explain before it is no scene


def zoom_mask(g, colour=None, other=None, masks=None, grow=None):
    """What is overlay in one frame of a pair, for a zoom fit: its pixels with a colour cast (`colour`, a bool array;
    `chroma_of(rgb) > 30`), black or white pixels that are black or white in the other frame too (`other`: its grey;
    redaction boxes, white symbology), the clip's static masks where given, and a 6-px rim; dilated by `grow` (6 px at
    1080 rows). Only black and white are taken as held: in a stare the whole scene is held, and a mask of everything
    that stays put would be the picture itself."""
    g = np.asarray(g, np.float32)
    H = g.shape[0]
    m = np.zeros(g.shape, bool) if colour is None else np.asarray(colour, bool).copy()
    ext = (g <= 8) | (g >= 247)
    if other is not None:
        o = np.asarray(other, np.float32)
        ext &= (o <= 8) | (o >= 247)
    m |= ext
    if masks is not None:
        m |= masks["blocks"] | masks["graphics"]
    m = ndimage.binary_dilation(m, iterations=grow or max(2, round(6 * H / 1080)))
    m[:6, :] = m[-6:, :] = True
    m[:, :6] = m[:, -6:] = True
    return m


def _blur(a, sigma):
    """A Gaussian blur of `a` for a sigma of several pixels, made on a copy reduced by up to sigma / 2.5 and brought
    back up: the same smooth surface, at a twentieth of the cost of a full-size filter (whose kernel is 8 sigma
    long) on a 1080p frame."""
    f = max(1, int(sigma / 2.5))
    if sigma < 8:                                      # a short kernel is quicker than the round trip
        return ndimage.gaussian_filter(a, sigma)
    h, w = a.shape
    H, W = -(-h // f) * f, -(-w // f) * f
    small = np.pad(a, ((0, H - h), (0, W - w)), mode="edge").reshape(H // f, f, W // f, f).mean((1, 3))
    small = ndimage.gaussian_filter(small, math.sqrt(max(sigma ** 2 - (f * f - 1) / 12.0, 0.25)) / f)
    big = ndimage.zoom(small, f, order=1, grid_mode=True, mode="nearest")
    return big[:h, :w].astype(a.dtype, copy=False)


def zoom_fill(g, m, sigma=None):
    """A frame with its overlay (`m`) filled with the picture round it: a normalised convolution over 2 `sigma` (10 px
    at 1080 rows), which is what a local median does here at a hundredth of the cost."""
    sigma = sigma or 10.0 * g.shape[0] / 1080
    g = np.asarray(g, np.float32)
    w = (~m).astype(np.float32)
    den = _blur(w, 2.0 * sigma)
    return np.where(m, _blur(g * w, 2.0 * sigma) / np.maximum(den, 1e-3), g).astype(np.float32)


def zoom_detail(f, m, sigma=None):
    """A filled frame's fine detail: high-passed by a Gaussian of `sigma` (10 px at 1080 rows), the overlay's pixels
    set to zero so they match nothing."""
    sigma = sigma or 10.0 * f.shape[0] / 1080
    hp = f - _blur(f, sigma)
    hp[m] = 0.0
    return hp


def zoom_scene(g, m, sigma=None):
    """A frame's fine detail for a zoom fit (`zoom_fill`, then `zoom_detail`)."""
    return zoom_detail(zoom_fill(g, m, sigma), m, sigma)


def zoom_fixed(scenes, masks):
    """The fixed pattern of a stretch of frames with the same optics: the median of their fine detail (`zoom_scene`),
    pixel by pixel. What does not move with the scene -- the detector's pattern, the vignette's ring -- survives the
    median; a scene that moves does not. A scene held still survives it too, and then the frame minus its fixed
    pattern is nothing, which `zoom_clean` reports. None with fewer than five frames."""
    if len(scenes) < 5:
        return None
    st = np.stack(scenes)
    fp = np.median(st, axis=0).astype(np.float32)
    fp[np.logical_or.reduce(masks)] = 0.0
    return fp


def zoom_clean(f, m, fixed, sigma=None):
    """A filled frame (`zoom_fill`) less its stretch's fixed pattern, scaled to the frame's fine detail by least
    squares (the gain may differ from frame to frame), and the share of that detail the pattern explained."""
    if fixed is None:
        return f, None
    hp = zoom_detail(f, m, sigma)
    ok = ~m
    den = float((fixed[ok] ** 2).sum())
    if den <= 0:
        return f, 0.0
    a = float(np.clip((hp[ok] * fixed[ok]).sum() / den, 0.0, 1.5))
    rest = hp - a * fixed
    e0 = float((hp[ok] ** 2).sum())
    return f - a * fixed, float(1.0 - (rest[ok] ** 2).sum() / e0) if e0 > 0 else 1.0


def _shrink(a, s):
    """`a` made 1/s as large, smoothed first so it does not alias."""
    return ndimage.zoom(ndimage.gaussian_filter(a, max(0.5 * s, 0.5)), 1 / s, order=1)


def _zoom_score(wide, wide_ok, nar, nar_m, s, sigma):
    """How well the narrower frame, shrunk by s, is found anywhere in the wider frame: (the peak's ZNCC, its
    prominence, where the narrower frame's middle lands in px of the wider frame).

    `wide` is the wider frame's fine detail (`zoom_detail`); `nar` the narrower frame filled (`zoom_fill`), which is
    shrunk first and then high-passed by the same `sigma`, so both hold the same band of the wider frame's scales --
    high-passed first and then shrunk, x5 kept only detail under 2 px of the wider frame, and the shrinking's own
    smoothing took most of that (AARO's Puerto Rico clip, 2026-10-20: ZNCC 0.25 at x5, 0.62 now). The template is the
    middle of the shrunk frame -- half its width at x1, more as s grows, up to 0.85 -- so there is room for the scene
    to have moved on between the two frames; placements where under ZOOM_MIN_SHARE of the pixels are picture score
    nothing (a box of zeros has no variance, and a ZNCC over it is anything).

    The prominence is the peak over the correlation surface's own spread: (peak - median) / (1.4826 MAD) over every
    placement. The best ZNCC is no way to choose a scale: the smaller the template, the higher the best chance match,
    so the grid's far end wins on any scene whose detail repeats (the Puerto Rico clip's sea: x8 at ZNCC 0.48 where the
    truth is x3.05 at 0.44). The prominence counts a peak in its own surface's noise, which grows as the template
    shrinks, and it found all three of that clip's measured switches (16, 12 and 10 MADs, against at most 9 for any
    other scale)."""
    small = _shrink(nar, s)
    sm = _shrink(nar_m.astype(np.float32), s) > 0.05
    small = small - ndimage.gaussian_filter(small, sigma)
    small[sm] = 0.0
    h, w = small.shape
    f = min(0.85, 0.5 * math.sqrt(max(s, 1.0)))
    y0, x0 = int(round(h * (1 - f) / 2)), int(round(w * (1 - f) / 2))
    t, tok = small[y0:h - y0, x0:w - x0], ~sm[y0:h - y0, x0:w - x0]
    th, tw = t.shape
    if min(th, tw) < 16 or tok.mean() < ZOOM_MIN_SHARE or th > wide.shape[0] or tw > wide.shape[1]:
        return -1.0, 0.0, (np.nan, np.nan)
    # the window's variance in float64, and a window with no detail no match: in the frame's own float32 the sums
    # nearly cancel over a flat stretch, and the rounding left in place of its variance made a title card "match" a
    # scene at ZNCC 1551 (PR051's upload, 2026-10-27), as flat sky once did in `shift_field`
    w64 = wide.astype(np.float64)
    n = th * tw
    var_n = boxsum(w64 * w64, th, tw) - boxsum(w64, th, tw) ** 2 / n
    flat = var_n < n * ZOOM_FLAT ** 2
    c = zncc(t, wide, norm=np.sqrt(np.maximum(var_n, n * ZOOM_FLAT ** 2)))
    c[flat] = -1.0
    share = boxsum(wide_ok.astype(np.float64), th, tw) / (th * tw)
    good = (share >= ZOOM_MIN_SHARE) & ~flat
    if good.sum() < 50:
        return -1.0, 0.0, (np.nan, np.nan)
    c = np.where(good, c, -1.0)
    py, px = np.unravel_index(int(np.argmax(c)), c.shape)
    v = c[::2, ::2][good[::2, ::2]]
    med = float(np.median(v))
    mad = 1.4826 * float(np.median(np.abs(v - med)))
    return float(c[py, px]), float((c[py, px] - med) / max(mad, 1e-6)), (px + tw / 2, py + th / 2)


def zoom_fit_scenes(before, after, factor=2):
    """The scale step between two prepared frames, `before` and `after` each (filled frame, overlay mask) from
    `zoom_fill` (and `zoom_clean`): s is the later picture's magnification over the earlier's (> 1 zoomed in). For
    s >= 1 the later frame is shrunk by s and found anywhere in the earlier one; for s < 1 the earlier shrunk by 1/s
    in the later. A log grid from 1/8 to 8 on frames reduced `factor` times, the best scale the one whose peak is most
    prominent (`_zoom_score`); then a fine grid about it at full size, by ZNCC, and a parabola.

    Returns dict(s, zncc, zncc_at_1, prominence, prominence_at_1, prominence_off -- the most prominent peak
    ZOOM_APART or more from the best scale --, at_edge -- the best on the grid's last step either end --, centre --
    where the narrower frame's middle lands in the wider, px --, scores -- the coarse grid, {s: [zncc, prominence]})
    and `verdict`: "step", "no step" or "unknown", with `why`."""
    (hb, mb), (ha, ma) = before, after
    H = hb.shape[0]
    sigma = 10.0 * H / 1080

    def reduce(a, m):
        if factor == 1:
            return a, m
        h, w = (a.shape[0] // factor) * factor, (a.shape[1] // factor) * factor
        r = a[:h, :w].reshape(h // factor, factor, w // factor, factor).mean((1, 3))
        q = m[:h, :w].reshape(h // factor, factor, w // factor, factor).any((1, 3))
        return r.astype(np.float32), q

    small = {1: ((hb, mb), (ha, ma)), factor: (reduce(hb, mb), reduce(ha, ma))}
    detail = {fac: tuple(zoom_detail(f, m, sigma / fac) for f, m in pair) for fac, pair in small.items()}

    def score(s, fac):
        ((wb, wm), (wa, wam)), (db, da) = small[fac], detail[fac]
        sg = sigma / fac
        if s >= 1:
            z, pr, ctr = _zoom_score(db, ~wm, wa, wam, s, sg)
        else:
            z, pr, ctr = _zoom_score(da, ~wam, wb, wm, 1 / s, sg)
        return z, pr, (ctr[0] * fac, ctr[1] * fac)

    n = int(round(math.log(ZOOM_HI / ZOOM_LO) / math.log(ZOOM_COARSE)))
    grid = np.exp(np.linspace(math.log(ZOOM_LO), math.log(ZOOM_HI), n + 1))
    grid = np.unique(np.r_[grid, 1.0])
    coarse = {float(s): score(float(s), factor) for s in grid}
    s0 = max(coarse, key=lambda k: coarse[k][1])
    fine_grid = np.exp(np.arange(math.log(s0) - math.log(ZOOM_COARSE), math.log(s0) + math.log(ZOOM_COARSE) + 1e-9,
                                 math.log(ZOOM_FINE)))
    fine = {float(s): score(float(s), 1) for s in np.r_[fine_grid, 1.0]}
    near = [k for k in fine if abs(math.log(k / s0)) <= math.log(ZOOM_COARSE) * 1.0001]
    s1 = max(near, key=lambda k: fine[k][0])
    z, _, ctr = fine[s1]
    # a parabola in log s through the best and its neighbours
    ks = sorted(near)
    i = ks.index(s1)
    if 0 < i < len(ks) - 1:
        y = [fine[ks[i - 1]][0], z, fine[ks[i + 1]][0]]
        den = y[0] - 2 * y[1] + y[2]
        if den < 0:
            s1 = float(math.exp(math.log(s1) + 0.5 * (y[0] - y[2]) / den * math.log(ZOOM_FINE)))
    p0 = coarse[s0][1]
    p1 = coarse[1.0][1]
    off = [(k, v) for k, v in coarse.items() if abs(math.log(k / s0)) >= math.log(ZOOM_APART)]
    k_off, v_off = max(off, key=lambda kv: kv[1][1]) if off else (None, (0.0, 0.0))
    z_off, p_off = v_off[0], v_off[1]
    # a strong match leads a rival that matches at under half its ZNCC, whatever their prominences: PR144's x5.8 at
    # ZNCC 0.85 (14.6 MADs) against a separate peak at x2.8 matching at 0.35 (12.5 MADs) -- a ZNCC that high over a
    # template of thousands of pixels is no chance match, and the prominence's lead is there for weak ones
    strong = coarse[s0][0] >= ZOOM_STRONG and coarse[s0][0] >= ZOOM_ZNCC_LEAD * max(z_off, 0.0)
    edge = s0 <= grid[1] * 1.0001 or s0 >= grid[-2] * 0.9999
    out = dict(s=float(s1), zncc=float(z), zncc_at_1=float(fine[1.0][0]), prominence=float(p0), prominence_at_1=float(p1),
               prominence_off=float(p_off), scale_off=None if k_off is None else float(k_off), zncc_off=float(z_off),
               led_by_zncc=bool(strong and p0 < ZOOM_PROM_RATIO * p_off), at_edge=bool(edge), centre=[float(ctr[0]), float(ctr[1])],
               scores={round(k, 4): [round(v[0], 4), round(v[1], 2)] for k, v in coarse.items()})
    same = abs(math.log(s1)) <= math.log(ZOOM_SAME)
    if edge:
        out.update(verdict="unknown", why=f"the most prominent scale on the coarse grid, x{s0:.2f}, is on its edge "
                                            f"(x{ZOOM_LO:g} to x{ZOOM_HI:g})")
    elif p0 < ZOOM_MIN_PROM:
        out.update(verdict="unknown", why=f"the best scale, x{s1:.2f}, stands {p0:.1f} MADs over its surface (under "
                                            f"{ZOOM_MIN_PROM:g})")
    elif p0 < ZOOM_PROM_RATIO * p_off and not strong:
        out.update(verdict="unknown", why=f"x{s1:.2f} ({p0:.1f} MADs) does not lead the best scale a quarter or more from it "
                                            f"({p_off:.1f}) by x{ZOOM_PROM_RATIO:g}")
    elif not same and p0 < ZOOM_PROM_RATIO * p1:
        out.update(verdict="unknown", why=f"x{s1:.2f} ({p0:.1f} MADs) does not lead x1 ({p1:.1f}) by x{ZOOM_PROM_RATIO:g}")
    elif z < ZOOM_MIN_ZNCC:
        out.update(verdict="unknown", why=f"the best fit, x{s1:.2f}, has a ZNCC of {z:.2f} (under {ZOOM_MIN_ZNCC:g})")
    else:
        out.update(verdict="no step" if same else "step", why="")
    return out


def zoom_fit(clip, before, after, masks=None, fixed_before=None, fixed_after=None, factor=2):
    """The zoom across a blank, from the whole picture: `zoom_fit_scenes` on frames `before` and `after` of a clip
    (the last good frame before the blank, the first settled one after it). `fixed_before`/`fixed_after`: lists of
    frame numbers with the same optics as each, whose fixed pattern is taken out of it (`zoom_fixed`). The result
    also says how much of each frame's detail its fixed pattern explained; over ZOOM_FIXED_MAX, the frame is mostly
    pattern (or its scene held still over the stretch) and the verdict is "unknown"."""
    def frame(n):
        rgb = clip.rgb(n)
        return grey_of(rgb), chroma_of(rgb) > 30

    fixed = []
    for ns in (fixed_before, fixed_after):
        fp = None
        if ns:
            sc, ms = [], []
            for n in ns:
                g, col = frame(n)
                m = zoom_mask(g, col, None, masks)
                sc.append(zoom_scene(g, m))
                ms.append(m)
            fp = zoom_fixed(sc, ms)
        fixed.append(fp)
    return zoom_fit_frames(frame(before), frame(after), *fixed, masks=masks, factor=factor) | dict(
        frames=[int(before), int(after)])


def zoom_fit_frames(before, after, fixed_before=None, fixed_after=None, masks=None, factor=2):
    """`zoom_fit` on two frames given as (grey, colour cast), with each side's fixed pattern (`zoom_fixed`) or None."""
    (gb, cb), (ga, ca) = before, after
    mb, ma = zoom_mask(gb, cb, ga, masks), zoom_mask(ga, ca, gb, masks)
    hb, sb = zoom_clean(zoom_fill(gb, mb), mb, fixed_before)
    ha, sa = zoom_clean(zoom_fill(ga, ma), ma, fixed_after)
    shares = [sb, sa]
    out = zoom_fit_scenes((hb, mb), (ha, ma), factor)
    out.update(fixed_share=shares)
    big = [s for s in shares if s is not None and s > ZOOM_FIXED_MAX]
    if big and out["verdict"] != "unknown":
        out.update(verdict="unknown", why=f"the fixed pattern explains {max(big):.0%} of a frame's detail (over "
                                          f"{ZOOM_FIXED_MAX:.0%}): the picture is mostly the sensor's, or its scene held still")
    elif out["verdict"] == "no step" and None in shares:
        # the sensor's own pattern matches itself at x1 and nowhere else: without it taken out, x1 is no answer
        out.update(verdict="unknown", why=f"x{out['s']:.2f} at ZNCC {out['zncc']:.2f}, but with no stretch of the same "
                                          "optics to take the fixed pattern out, x1 cannot be told from the sensor's own "
                                          "pattern matching itself")
    return out


# ---- a compact source -------------------------------------------------------------------
def read_track(path, cols=None):
    """{frame: (x, y)} from a CSV with a frame column and x/y columns.

    Leading `#` lines and blank lines are skipped, so a track file can carry
    its own provenance header -- which a track that will be quoted in a paper
    should."""
    with open(path, newline="", encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip() and not ln.lstrip().lstrip('"').startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise ValueError(f"{path}: no data rows")
    keys = rows[0].keys()
    fc = next(k for k in ("frame", "n", "frame_n") if k in keys)
    xc, yc = cols or next((a, b) for a, b in (("x_px", "y_px"), ("x", "y"), ("x1", "y1"), ("grp_x", "grp_y")) if a in keys)
    return {int(float(r[fc])): (float(r[xc]), float(r[yc])) for r in rows if r[xc] not in ("", "nan") and r[yc] != ""}


def _kernel(size):
    r = int(np.ceil(1.35 * size)) + 1
    rr = np.hypot(*np.mgrid[-r:r + 1, -r:r + 1])
    core, ann = (rr <= 0.39 * size).astype(float), ((rr >= 0.83 * size) & (rr <= 1.28 * size)).astype(float)
    return core / core.sum() - ann / ann.sum()


N_STRONG = 25       # the spots a frame the blind tracker, Find and the choice of detector look at
FFT_FROM = 9.0      # spot size from which the kernel is applied by FFT: direct correlation is quicker below it


def spot_response(img, size, fft=None):
    """The detector's response to spots of about `size` px: the frame correlated with `_kernel(size)`,
    the edges held (`mode="nearest"`). Direct correlation costs the kernel's taps: 29 x 29 at 9 px
    (0.8 s a 1080p frame), 125 x 125 at 45 (21 s). By FFT every size is about 0.4 s, and the
    frame padded by the kernel's radius with its own edges is the same boundary: the same spots,
    in the same order, at the same positions on PR113, the responses agreeing to 2e-7. Below
    FFT_FROM the direct way is the quicker one (5 px: 0.28 s against 0.41) and is kept; `fft`
    forces one or the other, for a test that compares them."""
    k = _kernel(size)
    c = gpu.active() if fft is None else None              # a test that names the way gets the CPU's
    if c is not None:
        try:
            return c.run(lambda: c.down(_spot_response_on(c, c.up(img), k)))
        except c.errors as e:
            gpu.gave_up(e, "looking for spots")
    if not (size >= FFT_FROM if fft is None else fft):
        return ndimage.correlate(img, k, mode="nearest")
    r = k.shape[0] // 2                                    # in double, as the direct way sums, then the frame's precision
    return fftconvolve(np.pad(img, r, mode="edge"), k[::-1, ::-1], mode="valid").astype(img.dtype, copy=False)


def _spot_response_on(c, img, k):
    """`spot_response` of a frame on the card `c` with the kernel `k`, left there: by FFT at every size (on a card
    the transform costs the same whatever the kernel), the frame padded with its own edges as there, in double
    throughout -- which is what the direct sum is -- and the result in the frame's precision."""
    xp, r = c.xp, k.shape[0] // 2
    padded = xp.pad(img.astype(xp.float64), r, mode="edge")
    size = [sfft.next_fast_len(int(d), True) for d in padded.shape]
    out = c.fft.irfftn(c.fft.rfftn(padded, size) * xp.conj(c.fft.rfftn(c.up(k), size)), size)
    return out[:img.shape[0], :img.shape[1]].astype(img.dtype, copy=False)


def source_candidates(g, bad, size=9.0, dark=False, n_max=N_STRONG, min_resp=35.0, fft=None):
    """Strongest compact sources of about `size` px: disk minus annulus. Keep many:
    a noisy detector zone can out-score the object, and the linker picks by position.

    n_max=None keeps every spot over min_resp: the N_STRONG strongest found exactly as
    with a limit, strongest first, then the rest, each the peak of its own 2r+1 square of
    the response and not within r of one of those, weakest last. A link from marks takes them all and chooses by position and likeness
    (autolink.LIKE): on PR148 the object is 69th to 460th of 900-2,258 specks of sea."""
    img = -g if dark else g
    resp = spot_response(img, size, fft)
    resp[bad] = 0
    out, r = [], int(size)
    # a spot is measured on the 3r about it, so the band 3r wide at the edge is left out before
    # looking -- until 2026-09-23 the search stopped at the first spot in it, and every weaker
    # spot in the frame went with it (12 on a PR148 frame instead of 25)
    resp[:3 * r], resp[g.shape[0] - 3 * r:] = 0, 0
    resp[:, :3 * r], resp[:, g.shape[1] - 3 * r:] = 0, 0
    ys, xs = np.mgrid[-r:r + 1, -r:r + 1]

    def centre(py, px, v):
        sub = img[py - r:py + r + 1, px - r:px + r + 1]
        loc = float(np.median(img[py - 3 * r:py + 3 * r + 1, px - 3 * r:px + 3 * r + 1]))
        m = (sub >= loc + 0.5 * (sub.max() - loc)) & (np.hypot(xs, ys) <= 0.9 * size)
        w = (sub - loc)[m]
        if w.sum() > 0:
            out.append((px + float((xs[m] * w).sum() / w.sum()), py + float((ys[m] * w).sum() / w.sum()), v))

    whole = resp.copy() if n_max is None else None
    taken = []
    for _ in range(N_STRONG if n_max is None else n_max):
        py, px = np.unravel_index(np.argmax(resp), resp.shape)
        v = float(resp[py, px])
        if v < min_resp:
            return out
        centre(py, px, v)
        taken.append((py, px))
        resp[max(py - 2 * r, 0):py + 2 * r + 1, max(px - 2 * r, 0):px + 2 * r + 1] = 0
    if n_max is None:
        # the rest on the response as it was: each the peak of its own size, not of the 4r+1 square the
        # strongest clear about them -- on a sea of specks one is within 2r of nearly everything
        peak = (whole >= min_resp) & (whole == ndimage.maximum_filter(whole, size=2 * r + 1, mode="constant"))
        for py, px in taken:
            peak[max(py - r, 0):py + r + 1, max(px - r, 0):px + r + 1] = False
        py, px = np.nonzero(peak)
        for i in np.argsort(-whole[py, px], kind="stable"):
            centre(int(py[i]), int(px[i]), float(whole[py[i], px[i]]))
    return out


FLAT_TOL = 1     # codes: a core pixel this near the core's top is on the top ...
FLAT_K = 5       # ... and this many of the 3 x 3 core's pixels on it make the top flat ...
FLAT_AMP = 50    # ... where the top stands this many codes over the spot's level. All three from a null (docs/method.md
# section 50, 2026-11-07): 207,360 Gaussian points (sigma 0.7-3 px, sub-pixel centres, noise 1-4 codes) drawn as 8-bit
# luma, through libx264 at CRF 14-32, decoded and read as raw Y. Of 103,680 unclipped peaks this calls 30 clipped
# (0.03 %; 0.3 % in the worst cell of width and quality; under 0.05 % at every CRF). Of peaks clipped at 255 it calls
# 89 % (73 % at CRF 32 to 98 % at CRF 14); of peaks clipped below it before the encoder (at 235, a camera's studio
# cut, or 180, a sensor's) only 5-21 %: a codec ripples a plateau it is given, and a clip below the top that has been
# through one is mostly not seen here, which is said where it matters. Without the amplitude a faint wide peak is
# flat at the pixel scale by itself (of the peaks 8-20 codes over their level, 47 % have three pixels within a code of
# the top). The three were chosen together, by a criterion that is a judgement: under 0.1 % false over all and 0.5 %
# in every cell, the most power on the clips below the top that leaves. The null: tools/flat_top_null.py.


def flat_top(core, lv=EXTRACTED, dark=False, level=None):
    """Whether a spot's core is clipped (a bright spot's top, a dark one's bottom; `lv` the levels of the picture it is
    cut from, clip.Levels; `level` the spot's surroundings): its top is at the picture's own ceiling, where a code
    means "this or more"; or it is flat, FLAT_K of its pixels within FLAT_TOL codes of its top, at whatever level the
    chain clipped it -- 235 in the file where a camera cut its studio range there, a sensor's own ceiling --, where the
    top stands FLAT_AMP codes over `level` (where `level` is not given, any top). Until 0.4.4 a core was clipped
    where it reached a fixed grey (250, `CLIP`): that called a peak of 252 clipped and a plateau at 240 not, and on the
    extracted frames it read the extraction's cut as the sensor's (PR135's flock: peaks 236-254 in the file, every one
    255 after the stretch). A top of one or two pixels below the ceiling is a peak: a clip that leaves so few at its
    level has cost the width little."""
    v = -np.asarray(core, float) if dark else np.asarray(core, float)
    lim = -lv.floor if dark else lv.ceiling
    top = float(v.max())
    if top >= lim - 0.5 * lv.step:
        return True
    if level is not None and top - (-level if dark else level) < FLAT_AMP * lv.step:
        return False
    return bool(int((v >= top - (FLAT_TOL + 0.01) * lv.step).sum()) >= FLAT_K)


def picture(clip, n, headroom=True):
    """(frame n's brightness, its clip.Levels) for a test of levels: with the headroom the extraction cuts kept
    (`Clip.headroom`) where the clip can give it and `headroom` is asked, else the extracted grey."""
    if headroom and hasattr(clip, "headroom"):
        return clip.headroom(n), clip.headroom_levels
    return grey_of(clip.rgb(n)), EXTRACTED


def spot_fwhm(g, x, y, dark=False, r=7, lv=EXTRACTED):
    """The width at half its peak (px) of an isotropic Gaussian on a level, fitted to the
    (2r+1)-px patch round (x, y), with its peak over the fit's scatter. None off the frame
    or where nothing rises above the level. `at_edge` is a width held by the patch's own
    size: the thing is at least that wide, and the patch should be larger. `clipped`: its
    3 x 3 core has a flat top (`flat_top`, on the picture whose levels `lv` are), where the
    width follows the brightness -- PR135's hot points are flat at 255 over 4-6 px in the
    extracted frames, and a brighter one only looks wider. `top` is the core's highest value."""
    from scipy.optimize import least_squares
    H, W = g.shape
    xi, yi = int(round(x)), int(round(y))
    if xi < r or yi < r or xi >= W - r or yi >= H - r:
        return None
    p = g[yi - r:yi + r + 1, xi - r:xi + r + 1].astype(float)
    p = -p if dark else p
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    c0 = float(np.median(p))
    a0 = float(p[r - 1:r + 2, r - 1:r + 2].max() - c0)
    if a0 <= 0:
        return None
    top = r / 2.0
    res = lambda q: (q[0] * np.exp(-((xx - q[1]) ** 2 + (yy - q[2]) ** 2) / (2 * q[3] ** 2)) + q[4] - p).ravel()
    fit = least_squares(res, [a0, x - xi, y - yi, 1.2, c0],
                        bounds=([0, -2, -2, 0.3, -np.inf], [np.inf, 2, 2, top, np.inf]))
    a, dx, dy, sg, _ = fit.x
    core = g[yi - 1:yi + 2, xi - 1:xi + 2]
    return dict(fwhm=float(2.3548 * sg), snr=float(a / max(np.std(fit.fun), 1e-9)),
                x=xi + float(dx), y=yi + float(dy), at_edge=bool(sg > 0.98 * top),
                clipped=flat_top(core, lv, dark, level=float(fit.x[4]) * (-1 if dark else 1)),
                top=float(core.min() if dark else core.max()))


def on_the_sensor(spots, tol=1.0, share=None, frames=None, windows=None):
    """{(frame, index)} of the spots, given as {frame: [(x, y), ...]}, that sit at the same place on
    the screen (within `tol` px) on `share` (FIXED) of the frames or more, and on two at least: a
    defect of the sensor, drawn where it is whatever the scene does -- PR135 has eleven. Where the
    scene holds still its own points stay put too and are taken with them; nothing here can tell
    them apart, and whatever is left out is left out on both counts. `frames` is how many frames
    there are, if some have no spot. `windows` is {frame: (x, y, radius)} where only part of each
    frame was looked in: then the share is of the frames whose window held that place (a group
    that runs past a hot pixel sees it on a few of its frames, and every one of those at one place)."""
    share = FIXED if share is None else share
    flat = [(n, i, x, y) for n, s in spots.items() for i, (x, y) in enumerate(s)]
    if not flat:
        return set()
    at = np.array([(x, y) for _, _, x, y in flat])
    of = np.array([n for n, _, _, _ in flat])
    if windows:
        win = np.array([windows[n] for n in sorted(windows)], float)
    out = set()
    for n, i, x, y in flat:
        seen = len(set(of[np.hypot(at[:, 0] - x, at[:, 1] - y) <= tol]))
        looked = (int((np.hypot(win[:, 0] - x, win[:, 1] - y) <= win[:, 2] - tol).sum()) if windows
                  else frames or len(spots))
        if seen >= max(2, share * looked):
            out.add((n, i))
    return out


BLUR_FRAMES = 12      # of the track's frames, spread over it, that the blur and the object are measured on
BLUR_SNR = 8.0        # a spot's peak over the fit's scatter, to count
BLUR_SPOTS = 8        # fewer spots than this, and the blur is not measured
RESOLVED = 1.5        # the object's width over the blur's, above which it shows its own shape
CLIP = (5.0, 250.0)   # grey levels past which `focus` leaves a pixel out of an edge's profile (a spot: `flat_top`)
# A point clipped at level L with its peak at A is sqrt(ln(2A/L) / ln 2) times as wide at half its
# (clipped) peak as the blur: 4 times would need A = 30,000 L, past any sensor's range. A clipped
# object wider than that is resolved (PR055's dark disc, 8.5 times); narrower, it cannot be told
# from a point (PR135's hot points, ~2.8 times).
CLIPPED_RESOLVED = 4.0
FIXED = 0.5           # a spot in the same place (1 px) on this share of the frames is on the sensor


BLUR_HEADROOM = False   # `point_blur`'s default picture: the extracted frames (see its docstring and method section 50)


def point_blur(clip, track, masks, rows=None, dark=False, avoid=20.0, frames=BLUR_FRAMES, headroom=None):
    """How wide a point is drawn on this clip, and how wide the object is, both as the width at half
    the peak of a Gaussian fitted to it -- the one question behind a speed in body lengths: is the
    size the object's, or the blur's?

    The blur is read from the clip's sharpest compact spots, bright and dark, away from the object
    (`avoid` px) on `frames` of the track's frames: a point is drawn as the blur and nothing is
    drawn narrower, so the sharpest quarter of them (their 25th percentile) is the blur, and a
    few narrower specks of noise do not set it. The detector's own size cannot answer this: its
    smallest scale reads everything under ~7 px as 7.4 (PR135's group of hot points, "7.4 px").
    Fewer than BLUR_SPOTS spots, and the blur is not measured: a clip of sea or sky may have
    no point in it. The object is resolved when its width is over RESOLVED times the blur's.

    Two kinds of spot are not points of the scene, and are left out (PR135, where both were
    taken and a group of hot points 5.4 px wide read as resolved against a 1.7 px "blur"):
    a spot clipped at white or black, whose width follows its brightness; and a spot in the
    same place on the screen on FIXED of the frames, a defect of the sensor, drawn without
    the optics (PR135 has eleven). An object clipped on most frames is resolved only if it
    is over CLIPPED_RESOLVED times the blur, which clipping cannot make of a point; else
    `resolved` is None, and `object_clipped` says why.

    Clipped is a flat top (`flat_top`) on the picture read: the extracted frames by default
    (BLUR_HEADROOM), or with `headroom=True` the picture with the headroom the extraction cuts kept
    (`Clip.headroom`). `picture` says which was read, `object_top` the object's median top in it (its
    own scale: 255 is Y 235 in the headroom picture of a studio clip).

    Why not the headroom by default (2026-11-07, method section 50): on it PR135's six birds are not
    clipped (their cores peak at Y 236-254 in the file, all 255 after the extraction's stretch), but
    nor are the other birds of the flock, and they come in as the scene's "points": on frame 1330, 5
    of the 8 spots it takes lie on the other birds' tracks, 4.1-4.9 px wide, against 1.8-2.7 px for
    the rest, and over twelve frames the blur read off them is 4.0-4.5 px, the flock's width and not
    a point's (2.4-2.5 on the extracted frames, where the extraction's cut kept most of them out, as
    clipped). Which of the scene's spots are points is the open question there, not the levels; until
    it is answered the headroom is asked for, not assumed."""
    ns = sorted(n for n in track if getattr(clip, "n0", n) <= n <= getattr(clip, "n1", n))
    if len(ns) > frames:
        ns = [ns[i] for i in np.unique(np.linspace(0, len(ns) - 1, frames).round().astype(int))]
    headroom = BLUR_HEADROOM if headroom is None else headroom
    spots, obj, clipped, tops = [], [], 0, []
    lv = EXTRACTED
    for n in ns:
        rgb = clip.rgb(n)
        g, lv = picture(clip, n, headroom)
        bad = frame_mask(rgb, masks, rows, n, grow=6)
        ox, oy = track[n]
        for pol in (False, True):
            for x, y, _ in source_candidates(g, bad, 5.0, pol):
                if np.hypot(x - ox, y - oy) < avoid:
                    continue
                f = spot_fwhm(g, x, y, pol, lv=lv)
                if f and f["snr"] >= BLUR_SNR and not f["at_edge"] and not f["clipped"]:
                    spots.append((n, f["x"], f["y"], f["fwhm"]))
        # a patch sized from the object's own scale (propose.thing_at): one too small to hold a
        # flat-topped disc sees only its top, and fits a speck of noise on it
        from .propose import thing_at
        _, _, across, _ = thing_at(g, ox, oy, -1 if dark else 1)
        f = spot_fwhm(g, ox, oy, dark, max(7, int(round(1.2 * across))), lv=lv)
        if f and f["snr"] >= BLUR_SNR:
            clipped += f["clipped"]
            obj.append(f["fwhm"])
            tops.append(f["top"])
    by_frame, where = {}, []
    for n, x, y, _ in spots:
        where.append((n, len(by_frame.setdefault(n, []))))
        by_frame[n].append((x, y))
    on = on_the_sensor(by_frame, frames=len(ns))
    fixed = np.array([w in on for w in where], bool)
    widths = [w for (_, _, _, w), f in zip(spots, fixed) if not f]
    blur = float(np.percentile(widths, 25)) if len(widths) >= BLUR_SPOTS else None
    size = float(np.median(obj)) if obj else None
    if blur is None or size is None:
        resolved = None
    elif 2 * clipped <= len(obj):
        resolved = bool(size > RESOLVED * blur)
    else:                                  # clipped: only a width far past what clipping can make of a point
        resolved = True if size > CLIPPED_RESOLVED * blur else None
    return dict(frames=len(ns), spots=len(widths), on_the_sensor=int(fixed.sum()), blur_fwhm_px=blur,
                object_fits=len(obj), object_fwhm_px=size, object_clipped=clipped, resolved=resolved,
                picture="headroom" if lv is not EXTRACTED else "extracted",
                object_top=float(np.median(tops)) if tops else None)


LEVEL_FRAMES = 60      # frames, spread over the window (or the track), that the levels are read on
LEVEL_CORE = 4.0       # px: the object's core, within this of its track (flicker's smallest aperture)


def clip_levels(clip, track=None, dark=False, masks=None, frames=LEVEL_FRAMES, core=LEVEL_CORE):
    """The clip's levels as a fact of the clip (docs/method.md section 50): what the stream declares
    (`clip.declared_levels`), what the extraction does to it, and what its pixels use, read on the luma
    plane as the file has it on `frames` frames spread over the window: the lowest and highest code, and
    the share of pixels outside the nominal range (studio: under 16, the superblacks; over 235, the
    superwhites) and at the 8-bit ends (0, 255) -- in the whole frame and, where `masks` are given, in
    the scene (the symbology and the blocks left out: the survey found the superwhites on burnt-in text
    and the edges of redaction blocks as often as in the scene). With a `track`, the object's own core
    (within `core` px of it) on as many of its frames: on how many it passes the nominal range on its
    own side (over 235 bright, under 16 dark), its median and its most extreme code, and on how many
    the extraction cuts it (its extracted grey at 255 or 0 where its luma is not at the end). None
    where the stream has no 8-bit luma plane to read (an RGB or a 10-bit stream)."""
    d = clip.declared if hasattr(clip, "declared") else None
    if not d or not d["luma"] or not hasattr(clip, "luma"):
        return None
    lo, hi = STUDIO if d["range"] != "full" else (0, 255)
    ns = np.unique(np.linspace(clip.n0, clip.n1, min(frames, clip.n1 - clip.n0 + 1)).round().astype(int))
    clip.extract_luma()
    keep = None if masks is None else ~(masks["graphics"] | masks["blocks"])
    count, scene, tot, tot_scene = np.zeros(4), np.zeros(4), 0, 0
    ymin, ymax = 255.0, 0.0
    ends = lambda y: np.array([(y < lo).sum(), (y > hi).sum(), (y <= 0).sum(), (y >= 255).sum()], float)
    for n in ns:
        y = clip.luma(int(n))
        ymin, ymax = min(ymin, float(y.min())), max(ymax, float(y.max()))
        count += ends(y)
        tot += y.size
        if keep is not None:
            scene += ends(y[keep])
            tot_scene += int(keep.sum())
    share = lambda a, t: [float(v / t) if t else None for v in a]
    out = dict(declared=d, extraction=("stretched: Y 16-235 to 0-255, every code past them cut to 0 or 255"
                                       if d["stretched"] else "kept: the codes as the file has them"),
               nominal=[lo, hi], frames_read=len(ns), lowest=int(ymin), highest=int(ymax))
    out["below"], out["above"], out["at_0"], out["at_255"] = share(count, tot)
    if keep is not None:
        out["scene"] = dict(zip(("below", "above", "at_0", "at_255"), share(scene, tot_scene)))
    if track:
        tn = sorted(n for n in track if clip.n0 <= n <= clip.n1)
        if len(tn) > frames:
            tn = [tn[i] for i in np.unique(np.linspace(0, len(tn) - 1, frames).round().astype(int))]
        r = int(np.ceil(core))
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        tops, past, cut = [], 0, 0
        for n in tn:
            x, y0 = track[n]
            xi, yi = int(round(x)), int(round(y0))
            if not (r <= xi < clip.W - r and r <= yi < clip.H - r):
                continue
            m = np.hypot(xx - (x - xi), yy - (y0 - yi)) <= core
            sl = (slice(yi - r, yi + r + 1), slice(xi - r, xi + r + 1))
            Y = clip.luma(n)[sl][m]
            G = grey_of(clip.rgb(n))[sl][m]
            t = float(Y.min() if dark else Y.max())
            tops.append(t)
            past += bool(t < lo if dark else t > hi)
            cut += bool((G.min() <= 0 and t > 0) if dark else (G.max() >= 255 and t < 255))
        if tops:
            out["object"] = dict(frames=len(tops), past_nominal=past, extraction_cuts=cut,
                                 median=float(np.median(tops)), extreme=float(min(tops) if dark else max(tops)),
                                 side="below 16" if dark else "above 235")
    return out


def levels_said(lv):
    """`clip_levels`' dict in one or two sentences, for the integrity report's record."""
    if lv is None:
        return "Levels: not read (the stream has no 8-bit luma plane)."
    d = lv["declared"]
    said = {"studio": "studio range (16-235), as the stream says", "unsaid": "studio range (16-235) assumed: the stream "
            "does not say", "full": "full range (0-255), as the stream says"}.get(d["range"], "no luma")
    pc = lambda v: f"{100 * v:.3g} %" if v else "none"
    t = (f"Levels: {said}; the extraction {lv['extraction'].split(':')[0]} it. On {lv['frames_read']} frames the luma runs "
         f"{lv['lowest']}-{lv['highest']}: {pc(lv['above'])} of the pixels above {lv['nominal'][1]}, {pc(lv['below'])} "
         f"below {lv['nominal'][0]}")
    if lv.get("scene"):
        t += f" ({pc(lv['scene']['above'])} and {pc(lv['scene']['below'])} in the scene, the symbology and blocks left out)"
    t += "."
    o = lv.get("object")
    if o:
        t += (f" The object's core is {o['side']} on {o['past_nominal']} of {o['frames']} frames (median {o['median']:.0f}, "
              f"at most {o['extreme']:.0f}), and the extraction cuts it on {o['extraction_cuts']}.")
    return t


DEFECT_FRAMES = 16     # frames, spread over the window, that the defect map is made from
DEFECT_TOL = 1.5       # px: a spot this near a defect is the defect


def defect_map(clip, masks, rows=None, frames=DEFECT_FRAMES, size=5.0, n_max=60, min_resp=12.0, n0=None, n1=None):
    """Where the sensor itself draws a spot, in this window of the clip: dict(defects=[dict(x, y, dark,
    share)], scene_moved, frames). A defect is a source fixed on the screen (`on_the_sensor`, 1 px, on
    FIXED of the frames or more) while the scene moves. An agent asked for it (PR135, item 22): 10 of
    its 18 longest tracks in the tracking segment were hot pixels, and `look`, `propose`, the linker
    and `groups` each met them on their own.

    A spot that stays put is a defect only if the scene does not. Where the scene is held still its
    own points stay put too, and nothing here can tell them from the sensor's; then no defect is
    listed. `scene_moved` is the share of the sampled frames, one to the next, over which the scene
    moved 2 px or more (`propose.background_shift`, no shift left out, a clear peak), of those where
    it could be measured; under a half, nothing is listed. Where it could not be measured on three
    pairs (None: sea or sky with no texture but the sensor's own, as in PR135's tracking segment,
    where the agent's defects were), they are listed unless the static masks found the scene still
    (`still_scene`). Not the scene round each spot: on a banded sensor that is mostly the pattern,
    which stays put too. What else stays put while the scene moves -- symbology the masks missed, an object the
    sensor follows to within a pixel -- is listed with them, so this is a list of places to be
    careful at and not a mask: `look --frame` names the candidates on one, a link's concerns say
    when the frames where it is in doubt pass over one, and nothing is taken out of a frame.

    Spots are looked for at 5 px, bright and dark, the 60 strongest a frame down to a response of 12
    (a third of the blind tracker's floor: PR135's hot pixels answer 15 to 60, and noise does not sit
    within a pixel of one place on half the frames), on DEFECT_FRAMES frames:
    about a second a 1080p frame. Cached beside the frames (`_defects_<n0>_<n1>_<frames>.json`)."""
    import json as _json
    from .propose import CLEAR, background_shift
    n0, n1 = max(n0 or clip.n0, clip.n0), min(n1 or clip.n1, clip.n1)
    cache = Path(clip.dir) / f"_defects_{n0}_{n1}_{frames}.json" if getattr(clip, "dir", None) else None
    if cache is not None and cache.exists():
        try:
            return _json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    ns = [int(n) for n in np.unique(np.linspace(n0, n1, min(frames, n1 - n0 + 1)).round())]
    spots, moved, last = {False: {}, True: {}}, [], None
    for n in ns:
        rgb = clip.rgb(n)
        g = grey_of(rgb)
        bad = frame_mask(rgb, masks, rows, n, grow=6)
        for pol in (False, True):
            spots[pol][n] = [(x, y) for x, y, _ in source_candidates(g, bad, size, pol, n_max=n_max, min_resp=min_resp)]
        if last is not None:
            dx, dy, clear, _ = background_shift(last[0], g, ~(bad | last[1]), down=2, zero=1)
            if clear >= CLEAR:
                moved.append(bool(np.hypot(dx, dy) >= 2.0))
        last = (g, bad)
    share_moved = float(np.mean(moved)) if len(moved) >= 3 else None
    out = []
    if (share_moved is None and not masks.get("still_scene")) or (share_moved or 0.0) >= 0.5:
        for pol in (False, True):
            places = []
            for n, i in sorted(on_the_sensor(spots[pol], frames=len(ns))):
                x, y = spots[pol][n][i]
                for P in places:
                    if np.hypot(P[0][0] - x, P[0][1] - y) <= DEFECT_TOL:
                        P.append((x, y, n))
                        break
                else:
                    places.append([(x, y, n)])
            for P in places:                       # a place is the defect; a stray spot a pixel off it is not another
                if len({q[2] for q in P}) < FIXED * len(ns):
                    continue
                out.append(dict(x=round(float(np.median([q[0] for q in P])), 2), y=round(float(np.median([q[1] for q in P])), 2),
                                dark=pol, share=round(len({q[2] for q in P}) / len(ns), 2)))
    res = dict(defects=sorted(out, key=lambda d: -d["share"]), scene_moved=None if share_moved is None else round(share_moved, 2),
               scene_measured=len(moved), frames=len(ns))
    if cache is not None:
        try:
            cache.write_text(_json.dumps(res), encoding="utf-8")
        except OSError:
            pass
    return res


def at_defect(x, y, defects, dark=None, tol=DEFECT_TOL):
    """The defect (of `defect_map(...)["defects"]`) that (x, y) is on, or None."""
    for d in defects or ():
        if (dark is None or d["dark"] == dark) and np.hypot(d["x"] - x, d["y"] - y) <= tol:
            return d
    return None


def frame_candidates(clip, n, masks, rows=None, size=9.0, dark=False, min_resp=35.0, n_max=N_STRONG):
    """The detector on frame n as every automatic track runs it: this frame's
    mask grown a little further than for registration, and a border of 1.5
    sizes closed, where the filter's annulus hangs off the frame.

    One definition, because `layers --auto-track`, `integrity --auto-track` and
    `mcdonald mark`'s link all have to mean the same thing by "a candidate".

    min_resp is the one thing they do not share. A blind track starts on the
    strongest candidate in the frame, so it needs the default 35 to keep noise
    out. A track seeded from a hand mark chooses by position, inside a gate,
    and can afford to listen for weak ones -- and has to: PR113's object
    responds at 44 on its first frame and 32 on its last."""
    rgb = clip.rgb(n)
    bad = frame_mask(rgb, masks, rows, n, grow=6)
    m = int(1.5 * size)
    bad[:m, :] = bad[-m:, :] = True
    bad[:, :m] = bad[:, -m:] = True
    return source_candidates(grey_of(rgb), bad, size, dark, n_max=n_max, min_resp=min_resp)


def link_track(cands, n0, n1, seed=None, velocity=None, max_gap=40, gate=(25.0, 12.0)):
    """Nearest candidate to a constant-velocity prediction.

    seed = (n, x, y) starts the track at a known position; without one it
    starts on the strongest candidate, so CHECK WHAT IT LOCKED ONTO
    (track_strip, or tracksheet) before building anything on it.

    velocity = (vx, vy) in px/frame primes the prediction. **A fast object
    cannot be acquired without it.** The gate is `gate[0] + gate[1] * gap` px
    about the prediction, 37 px at gap 1 by default; an object moving faster
    than that per frame is outside its own gate on the very first step and the
    track dies at one point. PR113 moves 142 px/frame — the gate rejects it
    from a standing start, and with velocity=(-103, 98) it links cleanly.

    Widen `gate` instead only if you do not know the velocity: a wide gate on
    a cluttered frame links whatever is nearest, which is how a tracker ends
    up on terrain."""
    trk, last = {}, None
    vel = np.zeros(2) if velocity is None else np.asarray(velocity, float)
    order = list(range(n0, n1 + 1))
    if seed:
        last = tuple(seed)
        order = [n for n in order if n >= seed[0]]
    for n in order:
        cs = cands.get(n, [])
        if not cs:
            continue
        if last is not None and n - last[0] > max_gap:
            last = None
        if last is None:
            c = max(cs, key=lambda q: q[2])
        else:
            gap = max(n - last[0], 1)
            pred = np.array(last[1:3]) + vel * (n - last[0])
            d = [np.hypot(c[0] - pred[0], c[1] - pred[1]) for c in cs]
            c = cs[int(np.argmin(d))]
            if min(d) > gate[0] + gate[1] * gap:
                continue
            if n > last[0]:
                nv = (np.array(c[:2]) - np.array(last[1:3])) / gap
                vel = 0.5 * vel + 0.5 * nv if gap <= 3 else nv
        trk[n] = (c[0], c[1])
        last = (n, c[0], c[1])
    return trk


def velocity_from_marks(marks):
    """(vx, vy) px/frame from two or more hand marks {frame: (x, y)}.

    The cheapest way to prime the linker: two clicks on a fast object give it
    the velocity it cannot otherwise acquire."""
    ns = sorted(marks)
    if len(ns) < 2:
        return None
    a, b = ns[0], ns[-1]
    if b == a:
        return None
    return ((marks[b][0] - marks[a][0]) / (b - a), (marks[b][1] - marks[a][1]) / (b - a))


def detect_scale_sweep(g, bad, sizes=(5, 9, 15, 21, 31, 45), dark=False, at=None,
                       n_max=25, min_resp=5.0):
    """Run the compact-source detector at several scales.

    The matched filter is tuned to one size, and an object much larger than it
    is missed entirely, not merely down-weighted: PR113's 25 px object sits
    71 px from the nearest candidate at the 9 px default and 1.9 px away at
    21 px. When the object's extent is unknown, sweep before concluding there
    is nothing there.

    With `at` = (x, y), reports how close each scale gets to that position,
    which is how to choose the scale from one hand mark."""
    out = {}
    for s in sizes:
        c = source_candidates(g, bad, size=float(s), dark=dark, n_max=n_max, min_resp=min_resp)
        row = {"n": len(c), "candidates": c}
        if at is not None and c:
            d = [np.hypot(q[0] - at[0], q[1] - at[1]) for q in c]
            j = int(np.argmin(d))
            row["nearest_px"] = float(d[j])
            row["nearest"] = c[j]
            row["resp_rank"] = int(sorted(c, key=lambda q: -q[2]).index(c[j])) + 1
        out[s] = row
    return out


def best_scale(g, bad, at, sizes=(5, 9, 15, 21, 31, 45), dark=False, tol=6.0, gain=0.5):
    """The detector scale whose candidate sits closest to the object at `at`.

    Not the smallest that comes within tol. A filter much smaller than the
    object fires on its rim, and the rim of a small object is within tol of a
    mark on its centre; a track made at that scale rides the rim, a radius off.
    So it climbs from the first scale within tol, on to the next while that
    brings the candidate at least `gain` px closer. (`autolink.pick_detector`
    is the same rule over several marks and both polarities.)"""
    sw = detect_scale_sweep(g, bad, sizes, dark, at)
    best = None
    for s in sizes:
        d = sw[s].get("nearest_px", 1e9)
        if d <= tol and (best is None or d < sw[best]["nearest_px"] - gain):
            best = s
        elif best is not None:
            break
    return best, sw


def track_strip(clip, trk, out, k=16, box=24, zoom=5):
    """Crops along a track, for the eye: is this the object, all the way?"""
    ns = [sorted(trk)[i] for i in np.unique(np.linspace(0, len(trk) - 1, k).astype(int))]
    tiles = []
    for n in ns:
        x, y = (int(round(v)) for v in trk[n])
        g = np.pad(clip.grey(n), box, mode="edge")[y:y + 2 * box, x:x + 2 * box]
        lo, hi = np.percentile(g, [1, 100])
        tiles.append(Image.fromarray(((g - lo) / max(hi - lo, 1) * 255).clip(0, 255).astype(np.uint8))
                     .resize((2 * box * zoom, 2 * box * zoom), Image.NEAREST))
    sheet = Image.new("L", (len(tiles) * 2 * box * zoom, 2 * box * zoom))
    for i, tile in enumerate(tiles):
        sheet.paste(tile, (i * 2 * box * zoom, 0))
    sheet.save(out)
    return ns


def interp_track(trk):
    tn = np.array(sorted(trk))
    tx, ty = np.array([trk[i][0] for i in tn]), np.array([trk[i][1] for i in tn])
    return lambda n: (float(np.interp(n, tn, tx)), float(np.interp(n, tn, ty)))


# ---- the sensor's static pattern --------------------------------------------------------
def _pattern_chunk(job):
    video, workdir, n0, n1, ns, groups, masks, trk, keep_out, rows = job
    clip = Clip(video, workdir, n0, n1)
    acc = np.zeros((8, clip.H, clip.W), np.float32)           # (sum, count) for each of four groups
    yy, xx = np.mgrid[:clip.H, :clip.W]
    pos = interp_track(trk) if trk else None
    for n, k in zip(ns, groups):
        rgb = clip.rgb(n)
        g = grey_of(rgb)
        ok = ~frame_mask(rgb, masks, rows, n, grow=5) & (g > 8) & (g < 247)
        if pos:
            cx, cy = pos(n)
            ok &= (xx - cx) ** 2 + (yy - cy) ** 2 > keep_out ** 2
        hp = g - ndimage.gaussian_filter(g, 2.0)
        acc[2 * k][ok] += hp[ok]
        acc[2 * k + 1][ok] += 1
    return acc


# The frames of the static pattern are summed in this many parts, each in float32, and the parts summed after: the
# order of those sums is in the result's last digits, so the split is the same whatever the number of workers. It
# was the number asked for -- ten, unless someone said otherwise -- until 2026-10-09, when the pools stopped being
# ten by default; ten it stays, and `--procs` no longer changes the pattern's last digits.
PATTERN_PARTS = 10


def static_pattern(clip, ns, masks, trk=None, keep_out=40, rows=None, procs=None, n_max=400, block=25,
                   progress=None, stop=None):
    """Temporal mean of high-passed frames: what stays put on the detector
    while the scene sweeps across it. Pixels within keep_out px of the tracked
    object are never used (it would print itself into the estimate).

    Frames are split two ways. Alternate blocks of `block` frames (A, B) give a
    split-half test of where a static pattern is measurable: odd/even frames
    would not do, because a striated scene moving along its striations leaks
    into both halves alike. The first and second half of the span (H1, H2)
    give a pattern estimated far in time from any given frame.
    Returns {"A","B","H1","H2": mean or NaN, "half_of": {frame: 1|2}, "frames"}."""
    ns = list(ns)
    if len(ns) > n_max:
        ns = [ns[i] for i in np.linspace(0, len(ns) - 1, n_max).astype(int)]
    grp = [2 * int(i >= len(ns) / 2) + (i // block) % 2 for i in range(len(ns))]     # 0 H1A, 1 H1B, 2 H2A, 3 H2B
    slim = {k: v for k, v in masks.items() if k in ("blocks", "graphics", "colour", "tinted")}
    parts = PATTERN_PARTS
    jobs = [(clip.video, clip.dir, clip.n0, clip.n1, ns[i::parts], grp[i::parts], slim, trk, keep_out, rows) for i in range(parts)]
    acc = np.sum(pooled(procs, _pattern_chunk, [j for j in jobs if j[4]], progress=progress, stop=stop,
                        what="Static pattern", pixels=clip.W * clip.H), 0)
    mean = lambda ks: np.where(sum(acc[2 * k + 1] for k in ks) >= 30,
                               sum(acc[2 * k] for k in ks) / np.maximum(sum(acc[2 * k + 1] for k in ks), 1), np.nan)
    return {"A": mean((0, 2)), "B": mean((1, 3)), "H1": mean((0, 1)), "H2": mean((2, 3)),
            "half_of": {n: 1 + (k >= 2) for n, k in zip(ns, grp)}, "frames": ns}


def pattern_power(even, odd, box=41):
    """Local split-half covariance [DN^2]: the static pattern's own variance."""
    m = np.isfinite(even) & np.isfinite(odd)
    a, b = np.where(m, even, 0), np.where(m, odd, 0)
    cnt = np.maximum(ndimage.uniform_filter(m.astype(float), box), 1e-6)
    cov = ndimage.uniform_filter(a * b, box) / cnt - (ndimage.uniform_filter(a, box) / cnt) * (ndimage.uniform_filter(b, box) / cnt)
    return np.where(ndimage.uniform_filter(m.astype(float), box) > 0.6, cov, np.nan)
