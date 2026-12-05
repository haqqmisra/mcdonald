#!/usr/bin/env python3
"""Has a clip been altered -- and was the object in it added afterwards?

  video_integrity.py VIDEO|ID [--track CSV | --auto-track] [options]

Pixel forensics cannot prove a clip genuine. It can show whether the clip, and
the object, behave like the output of one sensor chain, and it can catch an
object pasted, AI-inserted or animated onto footage that already existed. What
it cannot exclude is a composite made upstream of the symbology by someone who
modelled exposure, shake, gain and parallax; that is a custody question.

WHAT THE RECORD SAYS   the release's own alteration / recreation disclosure, the
                       catalog base rate, the container (encoder, dates, GOP)
IS THE CLIP A SENSOR'S repeated frames and their catch-up steps; contrast
                       transients (flat fields, gain resets, zoom blanks) and the
                       zoom ratio across them; a static detector pattern; rigid
                       scene motion in one or two layers. Generated video has none.
WAS THE OBJECT ADDED   (needs a track) each asks: imagery, or something laid over it?
  cadence      frozen on repeated frames, doubled on catch-up steps
  transient    attenuated with the scene while the symbology is not
  layer order  under the symbology it crosses; enters from under a block or
               at the frame edge rather than appearing in the open
  smear        stretched along its screen velocity in proportion to its speed
  shake        its screen acceleration follows the background's, unit slope
  halo         the sharpening ring deepens with its amplitude
  pattern      the detector's static pattern continues under its footprint
SELF-TEST              a synthetic disc, animated on a smooth path over the same
                       frames, goes through the same tests. It should fail them.
                       That is what gives a PASS its meaning on this clip.

Each test reports PASS (behaves as imagery), FLAG (behaves as an overlay),
INCONCLUSIVE, or NO POWER (the clip cannot decide it; say so, do not drop it).
Writes <tag>_integrity_report.{md,json,png} into the case directory
(--out DIR; default ./<tag>).
First worked on DOW-UAP-PR144 (U.S. DoW PURSUE release 06); docs/method.md gives
the method, the traps and the validation record.
"""
import argparse
import atexit
import json
import re
import subprocess
import threading
from pathlib import Path

import numpy as np
from scipy import ndimage

from . import catalog, forensics as vf
from .clip import ENDED_WITHIN, end
from .progress import PROCS_HELP, Ahead, to_stderr
from .report import Found, emit, inputs_of, plain, said_to_stderr

_G = {}
PASS, FLAG, INC, NOP = "PASS", "FLAG", "INCONCLUSIVE", "NO POWER"
SELFTEST_FIELDS = ("shake",)   # the tests whose numbers the self-test's report keeps as fields, beside verdict and sentence


# ---- the record and the container ---------------------------------------------------------
def transient_zooms(clip, runs, masks):
    """The zoom across each contrast transient, from the whole picture, as `mcdonald zoom` fits a burst
    (`zoom.fit_all`, then `zoom.confirm` for a fit that only lacks its lead): the frame 2 before it against the frame 6
    after, each side's fixed pattern taken out of up to 12 frames over up to 8 s of the same optics (kept 12 frames
    from the transients either side). Each is "step" (scale s), "no step" or "unknown" with why. Until 2026-10-27 the
    scale was matched within 60 px of the boresight (`forensics.zoom_ratio`), which read x1.0 at every switch of AARO's
    Puerto Rico clip, where the ground moved 300-400 px during each blank (the maintainer's decision, 2026-10-27)."""
    from . import zoom as zm
    todo = []
    for i, (a, b) in enumerate(runs):
        before, after = a - 2, b + 6
        if before < clip.n0 or after > clip.n1:
            continue
        last = runs[i - 1][1] if i else clip.n0 - zm.PAD
        first = runs[i + 1][0] if i + 1 < len(runs) else clip.n1 + zm.PAD
        span = int(zm.FIXED_S * clip.fps)
        lo, hi = max(before - span, last + zm.PAD, clip.n0), min(after + span, first - zm.PAD, clip.n1)
        fb = sorted(set(np.linspace(lo, before, zm.FIXED_N).round().astype(int).tolist())) if before - lo >= 4 else None
        fa = sorted(set(np.linspace(after, hi, zm.FIXED_N).round().astype(int).tolist())) if hi - after >= 4 else None
        todo.append(dict(frames=[int(a), int(b)], kind="blank", before=before, after=after, fixed_before=fb, fixed_after=fa))
    if not todo:
        return []
    results = zm.fit_all(clip.video, todo, masks, clip)
    results = zm.confirm(clip.video, todo, results, masks, clip, clip.n1)
    out = []
    for p, r in zip(todo, results):
        out.append({"frames": p["frames"], "fitted": [p["before"], p["after"]], "verdict": r["verdict"],
                    "scale": None if r["verdict"] == "unknown" else round(float(r["s"]), 4),
                    "fitted_scale": round(float(r["s"]), 4), "zncc": round(float(r["zncc"]), 3),
                    "zncc_same_scale": round(float(r["zncc_at_1"]), 3), "prominence": round(float(r["prominence"]), 1),
                    "centre_px": [round(float(v), 1) for v in r["centre"]], "why": r.get("why"),
                    **({"confirmed_by": r["confirmed_by"]} if r.get("confirmed_by") else {})})
    return out


def record_report(rec):
    """What the releasing body said, if this clip came from a catalog.

    A clip with no catalog record gets no provenance section at all. The point
    is not tidiness: the disclosure rate ("n of m videos carry an alteration
    statement") describes one release, and printing it beside someone else's
    clip would attach a statistic to imagery it says nothing about."""
    cat = catalog.active()
    out = {"catalog": cat.name}
    if isinstance(cat, catalog.NullCatalog):
        return out
    flagged, total = cat.disclosure_rate()
    out.update(catalog_videos=total, catalog_with_disclosure=flagged)
    if rec:
        out.update(title=rec.get("title"), release=rec.get("release"),
                   redacted=rec.get("redacted"), disclosure=cat.disclosure(rec))
    return out


_frame_lists = {}               # (path, bytes, modified): the Future of its frame list, for this process
FRAME_LISTS = 4                 # ... for this many videos at most, the latest
_frame_lists_lock = threading.Lock()
_listing = {}                   # {ffprobe process reading a frame list now: ended by `_end_listing`?} (as the process exits)
LISTING_POLL = 0.25             # s: how often a frame list's thread asks the run's `stop` while ffprobe reads


def frame_list(video, stop=None):
    """ffprobe's list of every frame of the video: its key flag, picture type and packet size, one line a frame (what
    `container_report` reads). A Future: begun the first time it is asked for, in a thread of its own, and kept for the
    rest of the process, so that `run_case` can begin it as a case starts and its integrity stage take it at the end,
    and a batch's objects of one video share one reading.

    It is the whole video decoded, every frame from the first: on PR113's 5,291 frames at 1080p 16 s on one thread,
    12.8 s of a 41-s case on the graphics card, where the stage's own work was 8 (2026-11-18). So it is decoded on the
    CPUs this process may use (`progress.cpus`), and without the decoder's inverse transform and loop filter, which
    the list does not depend on (as `clip.gop` reads its types): 6 s on four threads. The list is the same byte for
    byte -- every PURSUE video and the data folder's other footage, H.264, HEVC, FFV1 and MPEG-1 (tests/test_measurement
    on drawn ones).

    `stop`, where given (the run's own, which its stages ask), is asked every LISTING_POLL s while ffprobe reads: once
    it says yes, ffprobe is ended, the Future holds `progress.Stopped`, and the list is forgotten, so that the next run
    to ask begins it again. Until 2026-11-18 a stopped run left ffprobe decoding to the video's end. One still reading
    as the process exits is ended then (`_end_listing`). A list read to its end is the same as ever."""
    p = Path(video)
    try:
        s = p.stat()
        key = (str(p.resolve()), s.st_size, s.st_mtime_ns)
    except OSError:
        key = (str(p), None, None)
    with _frame_lists_lock:
        got = _frame_lists.get(key)
        if got is None:
            from concurrent.futures import Future
            from .progress import cpus
            for old in list(_frame_lists)[:max(0, len(_frame_lists) - FRAME_LISTS + 1)]:
                del _frame_lists[old]                  # the videos longest past: a batch goes on to others
            got = _frame_lists[key] = Future()

            def read(fut=got, threads=max(1, int(cpus()))):
                try:
                    out = _listed(["ffprobe", "-v", "error", "-threads", str(threads), "-skip_loop_filter", "all", "-skip_idct",
                                   "all", "-select_streams", "v:0", "-show_entries", "frame=key_frame,pict_type,pkt_size",
                                   "-of", "csv=p=0", str(video)], stop)
                    if out is None:
                        from .progress import Stopped
                        with _frame_lists_lock:
                            if _frame_lists.get(key) is fut:
                                del _frame_lists[key]
                        fut.set_exception(Stopped("the frame list"))
                    else:
                        fut.set_result(out)
                except BaseException as e:             # kept for `.result()`, as a thread's would be
                    fut.set_exception(e)
            threading.Thread(target=read, name="mcdonald-frame-list", daemon=True).start()
    return got


def _listed(cmd, stop=None):
    """`cmd`'s standard output, as `subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")` gives
    it -- or None where `stop` said yes while it ran, and it was ended."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    with _frame_lists_lock:
        _listing[p] = False
    try:
        while True:
            try:
                out = p.communicate(timeout=None if stop is None else LISTING_POLL)[0]
                return None if _listing.get(p) else out   # ended by `_end_listing`: what it had read is not the list
            except subprocess.TimeoutExpired:          # asked again: communicate keeps what it has read so far
                if stop():
                    end(p, hard=True)                  # with what it started: Chocolatey's ffprobe.exe is a shim (WG2)
                    try:
                        p.communicate(timeout=ENDED_WITHIN)
                    except subprocess.TimeoutExpired:
                        pass
                    return None
    finally:
        if p.poll() is None:                           # left by an error (in `stop`, say): not left to run on
            end(p, hard=True)
            p.wait()
        with _frame_lists_lock:
            _listing.pop(p, None)


def _end_listing():
    """As the process exits: end every ffprobe still reading a frame list, which nobody will read now (and, on Windows,
    what each started: `clip.end`)."""
    with _frame_lists_lock:
        for p in list(_listing):
            _listing[p] = True
            try:
                end(p, hard=True)
            except OSError:
                pass


atexit.register(_end_listing)


def container_report(clip):
    fmt, st = clip.info["format"], clip.info["stream"]
    fr = frame_list(clip.video).result().split()
    types = [f.split(",") for f in fr]
    keys = [i + 1 for i, f in enumerate(types) if f[0] == "1"]
    sizes = {t: int(np.mean([int(f[1]) for f in types if f[2] == t])) for t in "IPB" if any(f[2] == t for f in types)}
    enc = sorted(set(re.findall(rb"(Elemental[ \w.()]+|x264 - core \d+|Lavf[\d.]+|Lavc[\d.]+ \w+|HandBrake [\d.]+|"
                                rb"Adobe [\w ]+|DaVinci Resolve[\w .]*)", open(clip.video, "rb").read(4_000_000))))
    return {"format_tags": fmt.get("tags", {}), "video_tags": st.get("tags", {}), "codec": st.get("codec_name"),
            "bit_rate": int(fmt.get("bit_rate", 0)), "keyframes": keys[:40], "mean_bytes": sizes,
            "encoder_strings": [e.decode(errors="replace") for e in enc],
            # a phone's timed-metadata tracks (an iPhone's `mebx`) and a timecode track (`tmcd`) have no codec, only a tag
            "other_streams": [s.get("codec_name") or s.get("codec_tag_string") or "unknown"
                              for s in clip.info["streams"] if s.get("codec_type") != "video"],
            "rotation": clip.info.get("rotation", 0), "coded_size": [clip.info.get("coded_width"), clip.info.get("coded_height")]}


# ---- scene motion, every frame pair ----------------------------------------------------------
def _init(video, workdir, n0, n1, masks, rows, trk, reach, zero, zeros=None):
    masks = {k: v for k, v in masks.items() if k in ("blocks", "graphics", "colour", "tinted")}
    _G.update(clip=vf.Clip(video, workdir, n0, n1), masks=masks, rows=rows, reach=reach, zero=zero, zeros=zeros,
              pos=vf.interp_track(trk) if trk else None)


def _bad(n):
    """Frame n's grey and its mask: read here, or taken from the threads that read ahead of a loop on a graphics
    card (`_G["ahead"]`, `vf.pooled_or_on_card`)."""
    ahead = _G.get("ahead")
    return ahead.get(n) if ahead is not None else _read(n)


def _read(n):
    clip = _G["clip"]
    rgb = clip.rgb(n)
    bad = vf.frame_mask(rgb, _G["masks"], _G["rows"], n)
    if _G["pos"]:
        cx, cy = _G["pos"](n)
        yy, xx = np.ogrid[:clip.H, :clip.W]
        bad = bad | ((xx - cx) ** 2 + (yy - cy) ** 2 < 28 ** 2)
    return vf.grey_of(rgb), bad


def _frame(n):
    """Frame n as `_pair1` needs it -- grey, mask, band-passed -- kept for the next pair, whose first
    frame it is: the pairs come to a worker eight in a row (2026-09-26, the audit's §4.4: the band-pass
    was 0.35 s of a 0.65-s pair, and every frame was read, masked and filtered twice)."""
    if _G.get("frame_n") != n:
        g, bad = _bad(n)
        _G.update(frame_n=n, frame=(g, bad, vf.bandpass_kept(g)))
    return _G["frame"]


def _pair1(a):
    (ga, ba, ha), (gb, bb, hb) = _frame(a), _frame(a + 1)
    lay = vf.layers_of(vf.shift_field(ga, gb, ba, bb, a=a, stride=192, reach=_G["reach"], zero=_G["zero"], ha=ha, hb=hb), minn=5)
    return a, {c: lay[c] for c in ("striated", "isotropic", "all")}


def _pair1_zones(a):
    """`_pair1` for each zone of `_G["zeros"]` from the one search: (a, [its layers, a zone at a time, in their order]).
    A zone is only where the peak is looked for (`forensics.shift_field`'s `zeros`), so each zone's field is the one a
    search with that zone alone gives, to the bit."""
    (ga, ba, ha), (gb, bb, hb) = _frame(a), _frame(a + 1)
    fields = vf.shift_field(ga, gb, ba, bb, a=a, stride=192, reach=_G["reach"], zeros=_G["zeros"], ha=ha, hb=hb)
    return a, [{c: lay[c] for c in ("striated", "isotropic", "all")} for lay in (vf.layers_of(f, minn=5) for f in fields)]


def _pair5(a):
    ga, ba = _bad(a)
    gb, bb = _bad(a + 5)
    f, still = vf.shift_field_auto(ga, gb, ba, bb, a=a, stride=144, reach=5 * _G["reach"])
    lay = vf.layers_of(f)
    return a, lay["inliers"], lay["groups"], lay.get("group_gap", 0.0), lay["n_good"], lay["n_tpl"], float(still)


def per_frame_background(clip, masks, rows, trk, reps, procs=None, max_shift=45.0, progress=None, stop=None):
    """{n: (shift n -> n+1, class)}, one texture class preferred throughout so
    that consecutive pairs refer to the same layer."""
    # Both readings -- zero shift left out (2 px about it), and allowed -- from the one search of each pair: the second
    # is taken where the first reads under a third of the pairs. Until 2026-11-14 the second was a run of its own,
    # every frame read, filtered and matched again, on every scene held nearly still on screen (PR149, PR135: 8-10 s
    # of a two-minute run on 8 CPUs). A zone is only where the peak is looked for, so each is what its own run gave.
    pairs = [n for n in range(clip.n0, clip.n1) if n + 1 not in reps]
    _G.pop("frame_n", None)                           # `_frame` keeps one frame: none from an earlier run
    asks = [n for i, a in enumerate(pairs) for n in ((a + 1,) if i and pairs[i - 1] == a - 1 else (a, a + 1))]
    both = dict(vf.pooled_or_on_card(_G, _read, asks, procs, _pair1_zones, pairs, _init,
                                     (clip.video, clip.dir, clip.n0, clip.n1, masks, rows, trk, int(max_shift) + 20, 2, (2, -1)),
                                     8, progress, stop, "Background motion", pixels=clip.W * clip.H))
    res, note = {a: z[0] for a, z in both.items()}, ""
    if np.mean([r["all"] is not None for r in res.values()]) < 0.3:
        res = {a: z[1] for a, z in both.items()}
        note = "scene nearly still on screen: zero shift allowed, so a static pattern could lock the estimate"
    count = {c: sum(r[c] is not None for r in res.values()) for c in ("striated", "isotropic")}
    first = max(count, key=count.get)
    bg = {}
    for n, r in res.items():
        for c in (first, "isotropic" if first == "striated" else "striated", "all"):
            if r[c] is not None:
                bg[n] = (r[c][0], c)
                break
    for n in reps:
        bg[n - 1] = (np.zeros(2), "repeat")
    return bg, note


def double_steps(bg):
    sp = {n: float(np.hypot(*v)) for n, (v, c) in bg.items() if c != "repeat"}
    out = []
    for n in sorted(sp):
        nb = [sp[m] for m in range(n - 6, n + 7) if m in sp and m != n and bg[m][1] == bg[n][1]]
        if len(nb) >= 6 and sp[n] > 8 and 1.7 < sp[n] / np.median(nb) < 2.3:
            out.append(n)
    return out


# ---- the object ----------------------------------------------------------------------------
class Obj:
    """The object as the tests see it: a clip (real or with a synthetic insert),
    a track, and its polarity."""

    def __init__(self, clip, trk, size, dark):
        self.clip, self.trk, self.size, self.dark = clip, trk, size, dark
        self.pos = vf.interp_track(trk)

    def img(self, n, headroom=False):
        """Frame n in the object's polarity (a dark object's 255 - g): the extracted grey, or with `headroom` the picture
        with the headroom the extraction cuts kept (`forensics.picture`), for a test of whether its core is clipped."""
        g = vf.picture(self.clip, n, True)[0] if headroom else self.clip.grey(n)
        return 255.0 - g if self.dark else g

    @property
    def levels(self):
        """The clip.Levels of `img(n, headroom=True)`, in the object's polarity."""
        lv = getattr(self.clip, "headroom_levels", vf.EXTRACTED)
        return vf.Levels(255.0 - lv.ceiling, 255.0 - lv.floor, lv.step) if self.dark else lv

    def cut(self, n, r, centre=None, headroom=False):
        cx, cy = centre or self.trk[n]
        xi, yi = int(round(cx)), int(round(cy))
        if yi < r or xi < r or yi > self.clip.H - r - 1 or xi > self.clip.W - r - 1:
            return None
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        return (self.img(n, headroom)[yi - r:yi + r + 1, xi - r:xi + r + 1], np.hypot(xx - (cx - xi), yy - (cy - yi)),
                xx - (cx - xi), yy - (cy - yi))


def _cuts(o, frames, r, headroom=False):
    """`o.cut(n, r, headroom=headroom)` for each of `frames`, read ahead by threads in their order (`progress.Ahead`):
    `.get(n)` gives each, and the object's tests loop over them as before. The same function on the same file, so the
    same arrays; only the decoding is beside the loop, not in it (2026-11-18: the tests' frames decoded one by one in
    this thread were 7-16 s of a case on the graphics card, PR135 and PR144). A context, closed after the loop. Each cut
    is a copy, not a view of its whole frame, so the frames read ahead are not all kept. Anything with `cut` will do
    (a test's stand-in for `Obj`)."""
    def read(n):
        c = o.cut(n, r, headroom=headroom)
        return c if c is None else (c[0].copy(),) + tuple(c[1:])
    return Ahead(read, list(frames))


def t_cadence(o, reps, dbl, bg):
    d = [np.hypot(o.trk[n][0] - o.trk[n - 1][0], o.trk[n][1] - o.trk[n - 1][1]) for n in reps if n in o.trk and n - 1 in o.trk]
    if len(d) < 5:
        return NOP, f"{len(d)} repeated frames inside the track", {}
    rel = lambda m: np.hypot(*(np.array(o.trk[m + 1]) - np.array(o.trk[m]) - bg[m][0]))
    ratios = []
    for n in dbl:
        nbr = [rel(m) for m in range(n - 5, n + 6) if m != n and m not in dbl and m in bg and bg[m][1] == bg[n][1]
               and m in o.trk and m + 1 in o.trk]
        if n in o.trk and n + 1 in o.trk and len(nbr) >= 4 and np.median(nbr) > 2:
            ratios.append(rel(n) / np.median(nbr))
    med = float(np.median(d))
    txt = f"moves {med:.3f} px across {len(d)} repeated frames (max {max(d):.2f})"
    if ratios:
        txt += f"; on {len(ratios)} catch-up steps its step against the background is {np.median(ratios):.2f}x its neighbours'"
    ok = med < 0.2 and (len(ratios) < 10 or 1.5 < np.median(ratios) < 2.5)
    return (PASS if ok else FLAG if med > 0.5 else INC), txt, {"repeat_disp": med, "double_ratio": float(np.median(ratios)) if ratios else None}


def t_transient(o, runs, masks, rows, max_shift):
    bp = lambda g: ndimage.gaussian_filter(g, 2.0) - ndimage.gaussian_filter(g, 25.0)
    clip, res = o.clip, []
    H, W = clip.H, clip.W
    for a, b in runs:
        if not (min(o.trk) < a and b < max(o.trk)) or a - 1 not in o.trk:
            continue
        c0 = o.cut(a - 1, 40)
        if c0 is None:
            continue
        amp0 = c0[0][c0[1] <= 3].max() - np.median(c0[0])
        g0 = clip.grey(a - 1)
        h0 = bp(g0)
        h0[vf.frame_mask(clip.rgb(a - 1), masks, rows, a - 1, grow=6)] = 0
        t = h0[int(.28 * H):int(.74 * H), int(.26 * W):int(.73 * W)]
        after = min(n for n in o.trk if n > b)
        for n in range(a, b + 1):
            m = min(int(max_shift * (n - a + 1) + 30), int(.24 * W))
            my = min(m, int(.24 * H))
            h = bp(clip.grey(n))
            h[vf.frame_mask(clip.rgb(n), masks, rows, n, grow=6)] = 0
            img = h[int(.28 * H) - my:int(.74 * H) + my, int(.26 * W) - m:int(.73 * W) + m]
            num = vf.fftconvolve(img, t[::-1, ::-1], mode="valid")
            e = np.sqrt(np.maximum(vf.boxsum(img * img, *t.shape), 1e-6))
            py, px = np.unravel_index(np.argmax(num / e), num.shape)
            keep = float((img[py:py + t.shape[0], px:px + t.shape[1]] * t).sum() / (t * t).sum())
            w = (n - (a - 1)) / (after - (a - 1))
            ex = (1 - w) * np.array(o.trk[a - 1]) + w * np.array(o.trk[after])
            c = o.cut(n, 40, tuple(ex))
            if c is None:
                continue
            d = ndimage.gaussian_filter(c[0] - np.median(c[0]), 1.5)
            d[c[1] > 15] = -99
            res.append((n, keep, float(d.max() / max(amp0, 1))))
    if not res:
        return NOP, "no contrast transient inside the track", {}
    r = np.array(res)
    sk, ck = float(np.median(np.clip(r[:, 1], 0, None))), float(np.median(r[:, 2]))
    txt = (f"{len(r)} transient frames: the scene keeps {sk:.2f} of its contrast (1/{1 / max(sk, 1e-3):.0f}), "
           f"the object at most {ck:.2f} (1/{1 / max(ck, 1e-3):.0f}) and stays on its path")
    v = PASS if ck <= max(3 * sk, 0.15) else FLAG if (ck >= 0.5 and sk <= 0.25) else INC
    return v, txt, {"scene_kept": sk, "object_kept": ck, "frames": r[:, 0].astype(int).tolist()}


def _overlay_static(o, masks):
    """The symbology drawn in the same place through the whole clip (`graphics_raw`) where the object crosses it."""
    ref = masks["ref_rgb"]
    ov = masks["graphics_raw"]
    yy, xx = np.mgrid[:o.clip.H, :o.clip.W]
    rows = []
    for n, (x, y) in sorted(o.trk.items()):
        x0, x1, y0, y1 = int(x) - 12, int(x) + 13, int(y) - 12, int(y) + 13
        if y0 < 0 or x0 < 0 or not ov[y0:y1, x0:x1].any():
            continue
        m = ov & ((xx - x) ** 2 + (yy - y) ** 2 <= (0.45 * o.size) ** 2)
        if m.sum() < 6:
            continue
        now, was = o.clip.rgb(n)[m], ref[m]
        rows.append((n, int(m.sum()), float((now.max(1) - now.min(1)).mean()), float((was.max(1) - was.min(1)).mean()),
                     float(now.mean()), float(was.mean())))
    if not rows:
        return NOP, "the object never crosses the symbology", {}
    r = np.array(rows)
    coloured = np.median(r[:, 3]) > 30
    if coloured:
        ratio = float(np.median(r[:, 2] / np.maximum(r[:, 3], 1)))
        v = PASS if ratio > 0.6 else FLAG if ratio < 0.3 else INC
        txt = f"crosses coloured symbology in {len(r)} frames; the symbology keeps {ratio:.2f} of its colour there"
    else:
        level = 0.0 if o.dark else 255.0
        r = r[np.abs(level - r[:, 5]) >= 40]                 # symbology at the object's own level decides nothing
        if len(r) == 0:
            return NOP, "the symbology it crosses is at the object's own level", {}
        ratio = float(np.median(np.abs(r[:, 4] - r[:, 5]) / np.abs(level - r[:, 5])))
        v = PASS if ratio < 0.4 else FLAG if ratio > 0.7 else INC
        txt = f"crosses uncoloured symbology in {len(r)} frames; its pixels move {ratio:.2f} of the way to the object's level"
    return v, txt, {"frames": r[:, 0].astype(int).tolist(), "ratio": ratio}


TEXT_STILL = True        # in a clip whose scene holds still on screen the text reading decides nothing (off: a null's "before")
DRAWN_WINDOW = 8          # frames either side over which text held for a stretch is taken from their median
DRAWN_FRAMES = 60        # at most this many frames are looked at for it
DRAWN_MIN = 3            # frames a reading of symbology drawn frame by frame needs before it decides anything
# What is drawn is thin, and what is drawn for a stretch stays (2026-11-13; AARO's PR-016, a row of birds 15 px apart, each
# ringed dark by the sensor's edge enhancement). The rings of a row join into one net of dark strokes along it -- a rail
# under the points, a rung between each two -- 85 px long and 26-33 px across, which ran through the bird followed "in on
# one side and out on the other" and was read as a line the bird was drawn over; and where the row slid along itself, the
# dark gaps passing a place left it dark in the window's far quarter, which was read as text the bird was drawn over.
LINE_THIN = 0.5          # a line's width across its own axis, rms, is at most this share of a stroke's width
                         # (`forensics.stroke_step`: 3 px to 576 rows, 4 to 800, 5 above -- what `ridges` itself takes a
                         # stroke to be): 2.5 px at 1080 rows. A stroke w px wide reads w / sqrt(12), two pieces joined 2 px
                         # off each other's line 1 px more (`_collinear`); PR-016's nets read 6.2-8.3 px on its 13 frames.
TEXT_HELD = 0.75         # text held for a stretch is at its own level on at least this share of the window's frames that
                         # the object is clear of it; a place the dark gaps of a moving row pass is dark on some of them.
                         # A judgement call, and half a remedy alone: PR-016's passing gaps read 0.00-0.60 and a drawn
                         # readout 0.97, but strokes of a scene that holds still read as text does (PR47's bird: 0.75-1.00
                         # on 11 readings of 14; PR-016's on 7 of 25 over frames 560-690). So where the clip's scene holds
                         # still (`static_masks`' still_scene: what stays put there may be the scene, as that function
                         # already says of its own mask) the text reading decides nothing (TEXT_STILL; method 25). Its
                         # cost there: a paste under drawn text is not caught by this reading


def _axis(px):
    """(centre, direction) of a group of pixels (N x 2, x and y) that is a straight stroke, longer than three times its
    width; None otherwise."""
    if len(px) < 5:
        return None
    c = px.mean(0)
    ev, evec = np.linalg.eigh(np.cov((px - c).T))
    return (c, evec[:, 1]) if ev[1] >= 9 * max(ev[0], 0.05) else None


def _across(px):
    """A group's width across its own axis, rms px: the root of the smaller eigenvalue of its pixels' covariance. A
    straight stroke w px wide reads w / sqrt(12)."""
    ev = np.linalg.eigvalsh(np.cov((px - px.mean(0)).T))
    return float(np.sqrt(max(float(ev[0]), 0.0)))


def _collinear(groups):
    """Strokes that lie on one line joined into one group (within 10 degrees and 2 px of each other's line): a bar the
    object is drawn over is cut in two, one piece on each side of it. [pixels]"""
    ax = [(px, _axis(px)) for px in groups]
    ax = [(px, a) for px, a in ax if a]
    out, used = [], [False] * len(ax)
    for i, (px, (c, u)) in enumerate(ax):
        if used[i]:
            continue
        used[i], join = True, [px]
        for j in range(i + 1, len(ax)):
            pj, (cj, uj) = ax[j]
            q = cj - c
            if not used[j] and abs(u @ uj) >= np.cos(np.radians(10)) and abs(q[0] * u[1] - q[1] * u[0]) <= 2.0:
                used[j] = True
                join.append(pj)
        out.append(np.vstack(join))
    return out


def _line_through(px, p, r, own=None, beyond=1.0):
    """Is a group of pixels (N x 2, x and y) a straight line that runs through the disc of radius r about p, on both
    sides of it -- and, with `own` (the object's image, N x 2), on past that by `beyond` px each way? Returns (foot,
    direction, half chord) or None."""
    a = _axis(px)
    if a is None:
        return None
    c, u = a
    q = np.asarray(p, float) - c
    dist = abs(q[0] * u[1] - q[1] * u[0])
    if dist > r:
        return None
    half = float(np.sqrt(r * r - dist * dist))
    foot = c + (q @ u) * u
    t = (px - foot) @ u
    lo, hi = -half, half
    if own is not None and len(own):
        to = (own - foot) @ u
        lo, hi = min(lo, float(to.min())), max(hi, float(to.max()))
    if t.min() > lo - beyond or t.max() < hi + beyond:  # in on one side and out on the other, past the object
        return None
    return foot, u, half


def _footprint(g, x, y, x0, y0, size, dark):
    """The object's own image in a crop: the pixels joined to its peak near (x, y) that stand above the crop's median by
    half the peak's height or more. A line across the object must run on past it on both sides (`_line_through`): its
    elongated image is otherwise a stroke through itself (FLIR1 after its zoom, 14 px long and 4 wide, which a first
    draft called a line the object was drawn over). It is not taken out of the strokes: a bar that crosses a bright
    object joins it, and would go with it."""
    a = -np.asarray(g, float) if dark else np.asarray(g, float)
    yy, xx = np.mgrid[y0:y0 + a.shape[0], x0:x0 + a.shape[1]]
    core = np.hypot(xx - x, yy - y) <= max(1.5, 0.5 * size)
    bg = float(np.median(a))
    if not core.any() or a[core].max() <= bg:
        return np.zeros(a.shape, bool)
    i = np.flatnonzero(core.ravel())[np.argmax(a[core])]
    half = a - bg > 0.5 * (a.ravel()[i] - bg)
    # a bar brighter than half the object joins it: opened, the blob keeps the object's body and lets a line 1-2 px
    # wide go -- the body is the opened part nearest (x, y), since a bar over the object's middle may be its brightest
    # pixel there. An object too small to survive the opening keeps its whole blob.
    body = ndimage.binary_opening(half, structure=np.ones((3, 3), bool))
    lab, nb = ndimage.label(body)
    if nb:
        dist = np.where(body, np.hypot(xx - x, yy - y), np.inf)
        j = lab.ravel()[np.argmin(dist)]
        if dist.min() <= max(1.5, 0.5 * size):
            return lab == j
    lab, _ = ndimage.label(half)
    return lab == lab.ravel()[i]


def _overlay_drawn(o, masks, polarity):
    """Symbology that is not in the same place through the clip, where the object crosses it: lines that move (a
    tracking gate's bars, which move with the object), and text held for a stretch and then changed (a readout). Both
    are thin strokes on the symbology's side of the picture in the frame itself (`forensics.ridges`).

    Which is on top is decided only where the object and the symbology lie on opposite sides of the picture's level (a
    dark object under white symbology). On the same side -- a white-hot object and white symbology, as on FLIR1 -- a
    thin stroke over the object and one under it look alike once the display's chain has blurred it (FLIR1's VCD copy
    spreads its gate's 2-px bars to 4 px, and they take the object's light either way), so the crossing is reported
    and decides nothing.

    A line that runs through the object's disc, in on one side and out on the other and on past the object's own image:
    the share of its pixels over the object's middle nearer the line's own level (read off it clear of the object) than
    the object's -- on top of the object, near 1; under it, near 0. Text, where the object moves past it: the frames
    either side hold the text without the object (their quarter on the far side of its level), and a text pixel the
    object covers is set beside its mirror through the object's centre -- how far each moved toward the object's
    level -- so that the reading is the object's own coverage, whatever its size: near 0 where the object is under the
    text, near 1 where it is over it. Each needs DRAWN_MIN frames to decide anything. Returns [(verdict, text, data)]
    for each kind found."""
    clip, H, static = o.clip, o.clip.H, masks["graphics_raw"]
    opposite = (polarity > 0) == bool(o.dark)            # a dark object under bright symbology, or the reverse
    r = max(3.0, 0.6 * o.size)
    R = int(np.ceil(r + 3 * max(o.size, 6.0) + 10))
    mid = max(1.0, 0.3 * o.size)                         # the object's middle: what it covers, not the rest of the disc
    beyond = max(3.0, 3.0 * H / 240)                     # how far a line must run on past the object's image
    box = lambda x, y: (max(0, int(x) - R), min(clip.W, int(x) + R + 1), max(0, int(y) - R), min(H, int(y) + R + 1))
    lines, crossed, text_frames, widths, wide = [], [], [], [], []
    thin = LINE_THIN * vf.stroke_step(H)
    # each frame's box about the object, decoded ahead by threads in the order the loop takes them (`progress.Ahead`):
    # the same crops, the decoding beside the loop rather than in it
    boxed = [n for n in sorted(o.trk) if (lambda b: b[1] - b[0] >= 9 and b[3] - b[2] >= 9)(box(*o.trk[n]))]
    with Ahead(lambda n: (lambda b: clip.grey(n)[b[2]:b[3], b[0]:b[1]].copy())(box(*o.trk[n])), boxed) as crops:
        for n in boxed:
            x, y = o.trk[n]
            x0, x1, y0, y1 = box(x, y)
            g = crops.get(n)
            lab, k = vf.ridges(g, polarity, height=H)
            if not k:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1]
            d = np.hypot(xx - x, yy - y)
            core = d <= max(1.5, 0.5 * o.size)
            own = _footprint(g, x, y, x0, y0, o.size, o.dark)
            own_px = np.column_stack([xx[own], yy[own]]).astype(float)
            # the strokes less the object's own body and the fixed symbology, grouped again: a bar that crosses the object
            # is joined to it in the frame (the object stands out of the picture as a stroke does), and comes apart here
            lab, _ = ndimage.label((lab > 0) & ~(static[y0:y1, x0:x1] | core | own), structure=np.ones((3, 3), bool))
            near = [i for i in np.unique(lab[d <= r + 2]) if i]
            if not near or not core.any():
                continue
            obj = float(g[core].min() if o.dark else g[core].max())
            found = False
            for px in _collinear([np.column_stack([xx[lab == i], yy[lab == i]]).astype(float) for i in near]):
                line = _line_through(px, (x, y), r, own_px, beyond) if len(px) >= 9 * H / 240 else None
                if line is None:
                    continue
                across = _across(px)
                if across > thin:                            # too wide for a stroke: the rings of a row of points, a texture
                    wide.append((n, across))
                    continue
                found = True
                crossed.append(n)
                widths.append(across)
                if not opposite:
                    break
                foot, u, half = line
                # the line's own level, read where it is clear of the object
                clear = np.hypot(px[:, 0] - x, px[:, 1] - y) > r
                if not clear.any():
                    break
                lv = float(np.median(g[px[clear, 1].astype(int) - y0, px[clear, 0].astype(int) - x0]))
                if abs(obj - lv) < 40:
                    break
                t = np.arange(-min(half, mid), min(half, mid) + 0.01, 1.0)
                qx = np.clip(np.round(foot[0] + t * u[0]).astype(int) - x0, 0, x1 - x0 - 1)
                qy = np.clip(np.round(foot[1] + t * u[1]).astype(int) - y0, 0, y1 - y0 - 1)
                lines.append((n, float(np.mean(np.abs(g[qy, qx] - lv) <= 0.5 * abs(obj - lv))), obj, lv))
                break
            if not found:
                text_frames.append(n)
    out = []
    what = "lines drawn frame by frame (a gate's bars, a readout's strokes)"
    if len(lines) >= DRAWN_MIN:
        L = np.array(lines)
        kept = float(np.median(L[:, 1]))
        out.append((PASS if kept > 0.6 else FLAG if kept < 0.3 else INC,
                    f"crosses {what} in {len(crossed)} frames; over the object's middle {kept:.2f} of their pixels keep "
                    f"the line's own level ({np.median(L[:, 3]):.0f} DN, the object {np.median(L[:, 2]):.0f})",
                    {"moving_frames": crossed, "moving_kept": kept}))
    elif crossed:
        out.append((NOP, f"crosses {what} in {len(crossed)} frames, " + (
            "on the same side of the picture's level as the object: under a display's blur a thin line over it and "
            "one under it look alike, so that decides nothing" if not opposite else
            f"{len(lines)} of them readable: too few to decide"), {"moving_frames": crossed}))
    if out and widths:
        out[-1][2]["moving_width_px"] = float(np.median(widths))
    if out and wide:                                     # set aside as too wide for a stroke, beside the lines taken
        out[-1][2].update(wide_frames=[n for n, _ in wide], wide_width_px=float(np.median([w for _, w in wide])))
    rows, same, passing, still = [], 0, [], 0
    pick = text_frames if len(text_frames) <= DRAWN_FRAMES else \
        [text_frames[i] for i in np.linspace(0, len(text_frames) - 1, DRAWN_FRAMES).astype(int)]
    for n in pick:
        win = [m for m in range(n - DRAWN_WINDOW, n + DRAWN_WINDOW + 1) if clip.n0 <= m <= clip.n1]
        x, y = o.trk[n]
        moved = max(np.hypot(o.trk[m][0] - x, o.trk[m][1] - y) for m in win if m in o.trk)
        if moved < 1.5 * max(o.size, 4.0):              # held: the frames either side would hold the object too
            continue
        x0, x1, y0, y1 = box(x, y)
        # the picture without the object: the window's quarter on the far side of the object's level. Its median still
        # holds the faint trail a small moving object leaves, which is a stroke too (a 6-px object at 1.25 px a frame)
        stack = np.stack([clip.grey(m)[y0:y1, x0:x1] for m in win])
        M = np.percentile(stack, 75 if o.dark else 25, axis=0)
        g = clip.grey(n)[y0:y1, x0:x1]
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d = np.hypot(xx - x, yy - y)
        core = d <= max(1.5, 0.5 * o.size)
        lab, k = vf.ridges(M, polarity, height=H)
        text = (lab > 0) & ~static[y0:y1, x0:x1]
        near = text & (d <= 0.6 * o.size)
        if not near.any() or not core.any():
            continue
        obj = float(g[core].min() if o.dark else g[core].max())
        if not opposite or np.median(np.abs(obj - M[near])) < 40:
            same += 1
            continue
        if TEXT_STILL and masks.get("still_scene"):      # what stays put may be the scene: a stroke of it is no text
            still += 1
            continue
        # text held for a stretch is there on every frame of the window the object is clear of it: the share of those
        # frames, over the text's pixels at the object, that are nearer the text's level than the object's
        away = [i for i, m in enumerate(win) if m in o.trk
                and np.hypot(o.trk[m][0] - x, o.trk[m][1] - y) >= 1.5 * max(o.size, 4.0)]
        held = float(np.mean(np.abs(stack[away][:, near] - M[near]) <= 0.5 * np.abs(obj - M[near]))) if away else 0.0
        if held < TEXT_HELD:                             # dark there on some frames only: something passing, not text
            passing.append((n, held))
            continue
        # how far each pixel moved toward the object's level, as a share of the way. A text pixel is set beside its
        # mirror through the object's centre, which is not text: the object covers both alike (it is about as wide one
        # way as the other), so over the text the ratio is ~1, and under it ~0, whatever the object's size
        cov = (g - M) / np.where(np.abs(obj - M) >= 40, obj - M, np.nan)
        best = None
        for qy, qx in zip(*np.nonzero(near)):
            my, mx = int(round(2 * (y - y0) - qy)), int(round(2 * (x - x0) - qx))
            if not (0 <= my < M.shape[0] and 0 <= mx < M.shape[1]) or text[my, mx] or static[y0 + my, x0 + mx]:
                continue
            c = cov[my, mx]
            if np.isfinite(c) and np.isfinite(cov[qy, qx]) and c >= 0.3 and (best is None or c > best[0]):
                best = (c, cov[qy, qx])
        if best:
            rows.append((n, float(np.clip(best[1] / best[0], 0.0, 1.5)), held))
    if len(rows) >= DRAWN_MIN:
        R_ = np.array(rows)
        ratio = float(np.median(R_[:, 1]))
        out.append((PASS if ratio < 0.4 else FLAG if ratio > 0.7 else INC,
                    f"passes symbology drawn for a stretch (text) in {len(R_)} frames; its pixels move {ratio:.2f} as "
                    "far toward the object's level as the object's own do",
                    {"text_frames": R_[:, 0].astype(int).tolist(), "text_ratio": ratio, "text_held": float(np.median(R_[:, 2]))}))
    elif rows or same or still:
        out.append((NOP, f"passes symbology drawn for a stretch (text) in {len(rows) + same + still} frames, " + (
            "on the same side of the picture's level as the object, or at its level: that decides nothing" if same else
            "in a picture whose scene holds still on screen, where a stroke of the scene and text drawn for a stretch look "
            "alike: that decides nothing" if still else
            "too few to decide"), {"text_frames": [int(q[0]) for q in rows], **({"still_frames": still} if still else {})}))
    if passing and out and "text_frames" in out[-1][2]:  # set aside as not held through the window, beside the text taken
        out[-1][2].update(passing_frames=[n for n, _ in passing], passing_held=float(np.median([h for _, h in passing])))
    _overlay_drawn.seen = dict(widths=widths, wide=wide, held=[q[2] for q in rows], passing=passing)   # for a null's reading
    return out


def t_overlay(o, masks):
    """Is the object under the symbology it crosses? The symbology drawn in one place through the clip
    (`_overlay_static`), and that drawn per frame: a gate that moves and text that changes (`_overlay_drawn`). A FLAG
    from any of them is the test's; else the least certain of the rest."""
    parts = [_overlay_static(o, masks)]
    polarity = vf.overlay_polarity(masks)
    if polarity is not None:
        parts += _overlay_drawn(o, masks, polarity)
    found = [p for p in parts if p[1] != "the object never crosses the symbology"]
    if not found:                                        # in the static test's words: nothing drawn per frame is crossed either
        return NOP, parts[0][1], {}
    order = [FLAG, INC, PASS, NOP]
    v = min((p[0] for p in found), key=order.index)
    data = {}
    for p in found:
        data.update(p[2])
    return v, "; ".join(p[1] for p in found), data


def t_appearance(o, masks, runs):
    blocks = masks["blocks_raw"]
    dist = ndimage.distance_transform_edt(~blocks)
    ns = sorted(o.trk)
    out, verdicts = [], []
    for end, n, nb in (("first seen", ns[0], ns[1:6]), ("last seen", ns[-1], ns[-6:-1])):
        x, y = o.trk[n]
        step = np.median([np.hypot(o.trk[b][0] - o.trk[a][0], o.trk[b][1] - o.trk[a][1]) / max(b - a, 1)
                          for a, b in zip([n] + list(nb)[:-1], nb)]) if len(nb) > 1 else 0
        reach = 2.5 * step + o.size + 8
        edge = min(x, y, o.clip.W - x, o.clip.H - y)
        if (end == "first seen" and n <= o.clip.n0 + 5) or (end == "last seen" and n >= o.clip.n1 - 5):
            out.append(f"{end} at the {'start' if end == 'first seen' else 'end'} of the clip")
        elif any(abs(n - a) <= 3 or abs(n - b) <= 3 for a, b in runs):
            out.append(f"{end} next to a contrast transient (n = {n})")
        elif dist[int(y), int(x)] <= reach:
            out.append(f"{end} {dist[int(y), int(x)]:.0f} px from a redaction block (n = {n}): under the block")
        elif edge <= reach:
            out.append(f"{end} {edge:.0f} px from the frame edge (n = {n})")
        else:
            out.append(f"{end} in the open at n = {n} ({x:.0f},{y:.0f}): does the track start late / stop early, or does the object?")
            verdicts.append(INC)
    return (INC if verdicts else PASS), "; ".join(out), {}


def t_smear(o, runs):
    rows, steady = [], []
    for n in sorted(o.trk):                                # the frames its track moves steadily through: the track alone
        if not all(k in o.trk for k in (n - 1, n + 1)):
            continue
        s1 = np.array(o.trk[n]) - np.array(o.trk[n - 1])
        s2 = np.array(o.trk[n + 1]) - np.array(o.trk[n])
        v = (s1 + s2) / 2
        sp = float(np.hypot(*v))
        if sp < 1 or abs(np.hypot(*s1) - np.hypot(*s2)) > 0.35 * max(sp, 2.0):
            continue
        steady.append((n, v, sp))
    with _cuts(o, [n for n, _, _ in steady], int(2 * o.size)) as cuts:
        rows = _smears(o, steady, cuts)
    return _smear_read(rows, runs)


def _smears(o, steady, cuts):
    rows = []
    for n, v, sp in steady:
        c = cuts.get(n)
        if c is None:
            continue
        sub, rr, dx, dy = c
        bgl = np.median(sub[(rr >= 1.5 * o.size) & (rr <= 1.9 * o.size)])
        pk = sub[rr <= 0.35 * o.size].max()
        if pk - bgl < 25:
            continue
        m = (sub >= bgl + 0.5 * (pk - bgl)) & (rr <= 1.4 * o.size)
        lab, _ = ndimage.label(m)
        L = lab[sub.shape[0] // 2, sub.shape[1] // 2]
        if L == 0:
            continue
        m = lab == L
        u = v / sp
        rows.append((n, sp, 4 * (dx[m] * u[0] + dy[m] * u[1]).std(), 4 * (-dx[m] * u[1] + dy[m] * u[0]).std()))
    return rows


def _smear_read(rows, runs):
    if len(rows) < 15:
        return NOP, f"{len(rows)} usable frames", {}, None
    a = np.array(rows)
    cuts = [a[0, 0] - 1] + [r[1] for r in runs] + [a[-1, 0] + 1]
    best = None
    for lo, hi in zip(cuts[:-1], cuts[1:]):                  # one gain state at a time
        e = a[(a[:, 0] > lo) & (a[:, 0] < hi)]
        if len(e) >= 15 and (best is None or np.ptp(e[:, 1]) > np.ptp(best[:, 1])):
            best = e
    if best is None or np.ptp(best[:, 1]) < 6:
        span = 0 if best is None else np.ptp(best[:, 1])
        return NOP, f"its screen speed spans only {span:.1f} px/frame within one gain state", {}, best
    d = best[:, 2] - best[:, 3]
    p = np.polyfit(best[:, 1], d, 1)
    r = float(np.corrcoef(best[:, 1], d)[0, 1])
    txt = (f"extent along minus across its screen velocity = {p[0]:.2f} x speed {p[1]:+.1f} px, r = {r:+.2f} "
           f"(N = {len(best)}, {best[:, 1].min():.0f}-{best[:, 1].max():.0f} px/frame, n = {int(best[0, 0])}-{int(best[-1, 0])})")
    if p[0] > 0.1 and r > 0.6:
        return PASS, txt + f": an exposure of ~{p[0]:.2f} frame", {"slope": float(p[0]), "r": r}, best
    return INC, txt + ": no smear. A very short exposure does this too, and so does a pasted sprite", {"slope": float(p[0]), "r": r}, best


def three_figures(x):
    """`x` in words to three significant figures, never with an exponent: -646.25 -> "-646", 804.93 -> "805",
    1234.5 -> "1230", 0.71234 -> "0.712", -3.5 -> "-3.50", 1.2345 -> "1.23" (from 1 to 10 the same as two decimals);
    inf -> "inf". The shake test's inverse slope is printed so (the maintainer's decision 7 of 2026-11-19): one over a
    fit near a zero correlation, given to five or six figures it differed in its last between the card and the CPU
    (method section 74). Its field keeps it whole."""
    x = float(x)
    if not np.isfinite(x) or x == 0:
        return f"{x:.2f}"
    r = float(f"{x:.3g}")                               # the value to three figures, rounded once
    places = 2 - int(np.floor(np.log10(abs(r))))
    return f"{r:.{places}f}" if places > 0 else f"{r:.0f}"


def t_shake(o, bg, reps, dbl):
    """Does the object's screen acceleration follow the background's, at unit slope? Each axis apart; the verdict is
    the stronger axis's (`best`, with its `r` and `sigma`, as before 2026-11-13). Every number the sentence prints is
    a field too, named by its axis: `r_x`, `sigma_x`, `slope_x` (the object's acceleration fitted on the
    background's), `slope_inverse_x` (one over the background's fitted on the object's; None where the sentence says
    inf: r within 0.05 of zero), the same four for y, and `frames`, the N. Until then the weaker axis's numbers and
    both axes' slopes were in the sentence alone, where a rerun on another computer could differ in a last digit
    ("-646.24" against "-646.25", an inverse slope at r near zero) with no field to hold it to. Since 2026-11-19 the
    sentence gives the inverse slope to three significant figures (`three_figures`: "-646"), its field to the last bit."""
    rows = []
    for n in sorted(o.trk):
        if not all(k in o.trk for k in (n - 1, n + 1)) or not all(k in bg for k in (n - 1, n)):
            continue
        if bg[n][1] != bg[n - 1][1] or bg[n][1] == "repeat" or any(k in dbl or k in reps for k in (n - 2, n - 1, n, n + 1)):
            continue
        ac = np.array(o.trk[n + 1]) - 2 * np.array(o.trk[n]) + np.array(o.trk[n - 1])
        ab = bg[n][0] - bg[n - 1][0]
        if max(abs(ac).max(), abs(ab).max()) < 6:
            rows.append((n, ac[0], ac[1], ab[0], ab[1], bg[n][1] == "striated"))
    if len(rows) < 40:
        return NOP, f"{len(rows)} usable frames", {"frames": len(rows)}, None
    a = np.array(rows)
    out, best = [], None
    for comp, ia, ib in (("x", 1, 3), ("y", 2, 4)):
        r = float(np.corrcoef(a[:, ia], a[:, ib])[0, 1])
        sig = r * np.sqrt((len(a) - 2) / max(1 - r * r, 1e-9))
        s1 = float(np.polyfit(a[:, ib], a[:, ia], 1)[0])
        s2 = float(1 / np.polyfit(a[:, ia], a[:, ib], 1)[0]) if abs(r) > 0.05 else np.inf
        out.append((comp, r, sig, s1, s2))
        if best is None or sig > best[2]:
            best = (comp, r, sig, s1, s2)
    txt = "; ".join(f"{c}: r = {r:+.2f} ({sig:.1f} sigma), slopes {s1:.2f} and {three_figures(s2)}" for c, r, sig, s1, s2 in out)
    txt += f" (N = {len(a)}). Unit slope with noise in both gives slopes of r and 1/r."
    if a[:, 5].mean() > 0.5:
        txt += " Over striated texture the component along the striations is poorly measured."
    comp, r, sig, s1, s2 = best
    if sig >= 3 and s1 <= 1.3 and s2 >= 0.7:
        v = PASS
    elif sig < 2:
        v, txt = INC, txt + " No shared shake found: a steady camera, a noisy background, or an independent path."
    else:
        v = INC
    d = {"best": comp, "r": r, "sigma": float(sig), "frames": len(a)}
    for c, rc, sc, a1, a2 in out:                            # both axes, each number the sentence prints
        d.update({f"r_{c}": rc, f"sigma_{c}": float(sc), f"slope_{c}": a1,
                  f"slope_inverse_{c}": float(a2) if np.isfinite(a2) else None})
    return v, txt, d, a[:, [0, 2 if comp == "y" else 1, 4 if comp == "y" else 3]]


def t_halo(o):
    """Does the sharpening ring deepen with the core's amplitude, as it does in imagery? Read on the frames where the
    core is not clipped and the ring not cut at black: the core's amplitude is the object's there. Clipped is a flat
    top (`forensics.flat_top`) on the picture with the headroom the extraction cuts kept (method section 50); until
    0.4.4 it was a core past grey 245 on the extracted frames, which took the extraction's cut at Y 235 for the
    object's (PR135's six: 0-7 frames of about 150 left, NO POWER)."""
    rows = []
    s = o.size
    lv = o.levels
    with _cuts(o, sorted(o.trk), int(2.5 * s), headroom=True) as cuts:
        for n in sorted(o.trk):
            c = cuts.get(n)
            if c is None:
                continue
            sub, rr = c[0], c[1]
            bgl = np.median(sub[(rr >= 1.67 * s) & (rr <= 2.33 * s)])
            ring = sub[(rr >= 0.67 * s) & (rr <= 1.06 * s)]
            rows.append((n, vf.flat_top(sub[rr <= 0.28 * s], lv, level=bgl), sub[rr <= 0.22 * s].mean() - bgl,
                         bgl - ring.mean(), ring.min() - lv.floor))
    if not rows:
        return NOP, f"no frame where the object is {2.5:g} of its sizes from every edge of the picture", {}
    h = np.array(rows)
    un = (h[:, 1] == 0) & (h[:, 4] > 12) & (h[:, 2] > 25)
    if un.sum() < 40 or np.ptp(h[un, 2]) < 30:
        return NOP, f"{un.sum()} frames with an unsaturated core and an unclipped ring", {}
    r = float(np.corrcoef(h[un, 2], h[un, 3])[0, 1])
    sig = r * np.sqrt((un.sum() - 2) / max(1 - r * r, 1e-9))
    ratio = float(np.median(h[un, 3] / h[un, 2]))
    txt = (f"ring depth against core amplitude r = {r:+.2f} ({sig:.1f} sigma) over {un.sum()} unsaturated frames, "
           f"depth/amplitude {ratio:.3f}")
    if ratio < 0.005:
        return NOP, txt + ": no sharpening ring to speak of", {"r": r}
    return (PASS if (r > 0.3 and sig > 3) else INC), txt, {"r": r, "ratio": ratio}


def t_pattern(o, pat, power, masks):
    """Covariance of each frame's high-passed footprint with the static pattern
    estimated from the OTHER half of the clip, under the object and beside it."""
    if pat is None:
        return NOP, "no static pattern estimate: the scene does not sweep the detector for long enough", {}
    s = o.size
    obj, ctl = [], []
    offs = [(70, 0), (-70, 0), (0, 70), (0, -70), (50, 50), (-50, -50)]
    bad = masks["graphics"] | masks["blocks"]
    r = int(1.4 * s)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    rr = np.hypot(xx, yy)
    ring = rr <= 1.3 * s
    at = {}
    for n in pat["frames"]:
        if n not in o.trk:
            continue
        x, y = o.trk[n]
        xi, yi = int(round(x)), int(round(y))
        if not (90 < xi < o.clip.W - 90 and 90 < yi < o.clip.H - 90) or not np.isfinite(power[yi, xi]) or power[yi, xi] < 0.05:
            continue
        at[n] = xi, yi
    with Ahead(lambda n: _high_passed(o.clip, n, *at[n], 70 + r), list(at)) as frames:
        for n, (xi, yi) in at.items():
            obj, ctl = _pattern_frame(o, pat, n, xi, yi, frames.get(n), r, ring, rr, bad, offs, obj, ctl)
    if len(obj) < 20:
        return NOP, f"the object sits on a measurable static pattern in only {len(obj)} frames", {}
    mo, so = np.mean(obj), np.std(obj) / np.sqrt(len(obj))
    mc, sc = np.mean(ctl), np.std(ctl) / np.sqrt(len(ctl))
    txt = (f"pattern covariance under the object {mo:.3f} +- {so:.3f} DN^2, beside it {mc:.3f} +- {sc:.3f} "
           f"({len(obj)} frames)")
    if mc < 5 * sc:
        return NOP, txt + ": the pattern is too weak beside it as well", {}
    v = PASS if (mo > 0.5 * mc and mo > 3 * so) else FLAG if mo < 0.25 * mc else INC
    return v, txt, {"under": float(mo), "beside": float(mc)}


HIGH_PASS_SIGMA = 2.0          # `t_pattern`'s high pass: the frame less its Gaussian of this many px
HIGH_PASS_REACH = int(4.0 * HIGH_PASS_SIGMA + 0.5)    # ... whose taps reach this far (SciPy's truncate of 4 sigma)


def _high_passed(clip, n, xi, yi, reach):
    """Frame n's grey and its high pass (`g - gaussian_filter(g, HIGH_PASS_SIGMA)`), in the box `reach` px about (xi, yi)
    and no further than the picture: (g, hp, top, left), the box's corner in the frame. The filter is made on the box and
    HIGH_PASS_REACH px about it, not on the whole frame (2026-11-18: 3 s of PR144's case on the graphics card, for
    windows of a few hundred px). SciPy's filter sums each pixel's own taps in their order whatever the array is, and
    where the box meets the picture's edge it is the picture's edge, so every pixel of the box is the whole frame's to
    the last bit (tests/test_measurement holds it)."""
    g = clip.grey(n)
    k = HIGH_PASS_REACH
    y0, y1, x0, x1 = max(0, yi - reach), min(clip.H, yi + reach + 1), max(0, xi - reach), min(clip.W, xi + reach + 1)
    fy0, fy1, fx0, fx1 = max(0, y0 - k), min(clip.H, y1 + k), max(0, x0 - k), min(clip.W, x1 + k)     # the filter's own reach
    part = g[fy0:fy1, fx0:fx1]
    hp = part - ndimage.gaussian_filter(part, HIGH_PASS_SIGMA)
    box = (slice(y0 - fy0, y1 - fy0), slice(x0 - fx0, x1 - fx0))
    return part[box].copy(), hp[box].copy(), y0, x0


def _pattern_frame(o, pat, n, xi, yi, read, r, ring, rr, bad, offs, obj, ctl):
    """One frame of `t_pattern`: the covariance under the object and beside it, appended to obj and ctl."""
    s = o.size
    g, hp, top, left = read
    P = pat["H2" if pat["half_of"][n] == 1 else "H1"]

    def cov(cx, cy):
        if cy - r < 0 or cx - r < 0 or cy + r + 1 > o.clip.H or cx + r + 1 > o.clip.W:
            return None                               # a window that runs off the picture is not read
        sl = (slice(cy - r, cy + r + 1), slice(cx - r, cx + r + 1))
        if bad[sl].any():
            return None
        here = (slice(cy - r - top, cy + r + 1 - top), slice(cx - r - left, cx + r + 1 - left))
        gg, hh = g[here], hp[here].copy()
        ok = ring & (gg > 8) & (gg < 247) & np.isfinite(P[sl])
        if ok.sum() < 40:
            return None
        for k in range(int(1.3 * s) + 1):                   # take out the azimuthal mean: the object itself
            m = ok & (np.round(rr) == k)
            if m.any():
                hh[m] -= hh[m].mean()
        return float((hh[ok] * P[sl][ok]).mean())
    c = cov(xi, yi)
    cs = [v for v in (cov(xi + dx, yi + dy) for dx, dy in offs) if v is not None]
    if c is not None and cs:
        obj.append(c)
        ctl.append(float(np.mean(cs)))
    return obj, ctl


# ---- a synthetic insert ------------------------------------------------------------------------
class Insert:
    """The clip with a disc animated over it on a smooth path: on top of the
    symbology and the blocks, at full strength through transients, moving
    through repeated frames, never smeared, with a fixed dark ring, and with
    its surroundings (1.6 diameters) regenerated smooth, as generative fill or
    a feathered paste would leave them -- without the detector's pixel pattern."""

    def __init__(self, clip, trk, size, dark, power):
        self.clip, self.size, self.dark = clip, size, dark
        self.n0, self.n1, self.W, self.H, self.fps, self.video = clip.n0, clip.n1, clip.W, clip.H, clip.fps, clip.video
        ns = np.arange(min(trk), max(trk) + 1)
        pos = vf.interp_track(trk)
        xy = ndimage.gaussian_filter1d(np.array([pos(n) for n in ns]), 10, axis=0)
        best = None
        offs = [(dx, dy) for dx in (-400, -250, -160, 0, 160, 250, 400) for dy in (-250, -120, 0, 120, 250) if np.hypot(dx, dy) >= 150]
        edge = max(40, int(np.ceil(2.5 * size)) + 1)     # the widest window a test takes about the object (t_halo's)
        for off in offs:                                  # stay in frame; prefer where the static pattern is measurable
            p = xy + off
            inside = (p[:, 0] > edge) & (p[:, 0] < clip.W - edge) & (p[:, 1] > edge) & (p[:, 1] < clip.H - edge)
            score = inside.mean()
            if power is not None:
                pw = np.nan_to_num(power[np.clip(p[:, 1].astype(int), 0, clip.H - 1), np.clip(p[:, 0].astype(int), 0, clip.W - 1)])
                score += 2 * (pw > 0.05).mean()
            if best is None or score > best[0]:
                best = (score, p, inside)
        self.trk = {int(n): (float(x), float(y)) for n, (x, y), ok in zip(ns, best[1], best[2]) if ok}
        r = int(1.5 * size)
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        self._grid = (yy, xx)

    def rgb(self, n):
        return self._draw(self.clip.rgb(n), n)

    def _draw(self, a, n):
        if n not in self.trk:
            return a
        a = a.copy()
        x, y = self.trk[n]
        xi, yi = int(round(x)), int(round(y))
        yy, xx = self._grid
        rr = np.hypot(xx - (x - xi), yy - (y - yi))
        core = np.clip((0.5 * self.size - rr) / 1.2 + 0.5, 0, 1)
        ring = np.clip(1 - np.abs(rr - 0.85 * self.size) / (0.25 * self.size), 0, 1) * (1 - core)
        r = yy.shape[0] // 2
        if yi - r < 0 or xi - r < 0 or yi + r + 1 > a.shape[0] or xi + r + 1 > a.shape[1]:
            return a                                      # a patch that would run off the picture is not drawn
        sl = (slice(yi - r, yi + r + 1), slice(xi - r, xi + r + 1))
        lvl = 0.0 if self.dark else 255.0
        fill = np.clip((1.6 * self.size - rr) / 2.0, 0, 1)[..., None]      # the region a fill or a feathered paste rewrites
        smooth = np.stack([ndimage.gaussian_filter(a[sl][..., k], 3.0) for k in range(a.shape[2])], -1)
        patch = a[sl] * (1 - fill) + smooth * fill
        patch = patch * (1 - core[..., None]) + lvl * core[..., None]
        patch = np.clip(patch + (25.0 if self.dark else -25.0) * ring[..., None], 0, 255)
        a[sl] = patch
        return a

    def grey(self, n):
        return vf.grey_of(self.rgb(n))

    @property
    def headroom_levels(self):
        return getattr(self.clip, "headroom_levels", vf.EXTRACTED)

    def headroom(self, n):
        """The clip's picture with its headroom (`forensics.picture`), the disc drawn on it as `rgb` draws it: so that the
        self-test reads the levels the object's tests read."""
        return self._draw(vf.picture(self.clip, n, True)[0][..., None], n)[..., 0]


# ---- report ------------------------------------------------------------------------------------
def object_tests(o, reps, dbl, bg, runs, masks, rows, pat, power, max_shift):
    res, extra = {}, {}
    res["cadence"] = t_cadence(o, reps, dbl, bg)
    res["transient"] = t_transient(o, runs, masks, rows, max_shift)
    res["layer order: symbology"] = t_overlay(o, masks)
    res["layer order: first and last seen"] = t_appearance(o, masks, runs)
    v, txt, d, extra["smear"] = t_smear(o, runs)
    res["smear"] = (v, txt, d)
    v, txt, d, extra["shake"] = t_shake(o, bg, reps, dbl)
    res["shake"] = (v, txt, d)
    res["halo"] = t_halo(o)
    res["static pattern"] = t_pattern(o, pat, power, masks)
    return res, extra


def figure(out, clip, series, reps, runs, power, trk, real, fake):
    """The frames' contrast with the repeats and sudden changes; where the sensor's fixed pattern shows, with the track; and
    the smear and shake checks, the object in blue against a made-up disc pasted over the same frames (amber), which the
    checks should catch. In the house style (figures.setup)."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from . import figures
    plt = figures.setup()
    BLUE, AMBER, RED = figures.BLUE, figures.AMBER, figures.RED
    fig, ax = plt.subplots(2, 2, figsize=(12, 8.4), constrained_layout=True)

    def named(a, title, xl, yl):
        a.set_title(title)
        a.set_xlabel(xl)
        a.set_ylabel(yl)

    a = ax[0, 0]
    t = clip.t(series[:, 0])
    a.plot(t, series[:, 2], color=BLUE, lw=1.8)
    for lo, hi in runs:
        a.axvspan(clip.t(lo) - 0.02, clip.t(hi) + 0.02, color=AMBER, alpha=0.25, lw=0)
    handles = [Line2D([], [], color=BLUE, lw=1.8, label="contrast")]
    if reps:
        a.plot(clip.t(np.array(reps)), np.full(len(reps), series[:, 2].max() * 1.04), "|", color=RED, ms=7, mew=1.4)
        handles.append(Line2D([], [], color=RED, marker="|", ls="none", ms=7, mew=1.4, label="a repeated frame"))
    if runs:
        handles.append(Patch(color=AMBER, alpha=0.25, lw=0, label="a sudden change"))
    if len(handles) > 1:
        figures.legend_above(a, handles=handles, ncol=len(handles))
    named(a, "Contrast of each frame", "Time (s)", "Contrast (grey levels)")

    a = ax[0, 1]
    if power is not None:
        im = a.imshow(np.sqrt(np.clip(np.nan_to_num(power), 0, None)), cmap="Blues", vmin=0, vmax=1.2, interpolation="nearest")
        if trk:
            p = np.array([trk[n] for n in sorted(trk)])
            a.plot(p[:, 0], p[:, 1], color=AMBER, lw=1.8, label="the track")
            a.legend(loc="best")
        a.set_xticks([]); a.set_yticks([])
        cb = fig.colorbar(im, ax=a, fraction=0.03, pad=0.02)
        cb.set_label("Fixed pattern (grey levels)", fontweight="bold")
    else:
        a.text(0.5, 0.5, "not measurable:\nthe picture never sweeps across the sensor", ha="center", va="center",
               transform=a.transAxes)
        a.set_xticks([]); a.set_yticks([])
    a.set_title("The sensor's fixed pattern")

    for a, key, title, xl, yl in ((ax[1, 0], "smear", "Smear during the exposure", "Speed across the picture (pixels a frame)",
                                   "Length along its motion,\nless its width (pixels)"),
                                  (ax[1, 1], "shake", "Camera shake", "The background's acceleration (pixels a frame²)",
                                   "The object's acceleration\n(pixels a frame²)")):
        if key == "shake":
            lim = 2.0
            a.plot([-lim, lim], [-lim, lim], color="0.35", lw=1.0, ls="--", zorder=1)
            a.set_xlim(-lim, lim); a.set_ylim(-lim, lim)
        for ex, col, lab in ((fake, AMBER, "the made-up disc"), (real, BLUE, "the object")):
            d = ex.get(key) if ex else None
            if d is not None and len(d):
                xs, ys = (d[:, 1], d[:, 2] - d[:, 3]) if key == "smear" else (d[:, 2], d[:, 1])
                a.plot(xs, ys, "o", ms=4.5, color=col, mec="white", mew=0.6, label=lab, zorder=3)
        named(a, title, xl, yl)
        if a.get_legend_handles_labels()[0]:
            figures.legend_above(a, ncol=2)
    figures.save(fig, out, dpi=200, quiet=True)
    plt.close(fig)


def examine(clip, rec=None, track=None, size=9.0, dark=False, rows=None, max_shift=45.0, selftest=True, out=None,
            tag=None, procs=None, say=print, progress=None, stop=None, masks=None, series=None):
    """The integrity tests as a stage: what the record says, whether the clip behaves as
    one sensor's output, and -- with a track -- whether the object behaves as imagery or
    as something laid over it, beside a synthetic insert put through the same tests.
    `size` and `dark` are the object's: the tests look at its pixels, and a bright 9 px
    default on a dark 21 px object measures nothing. Writes <out>_integrity_report
    .{md,json,png}; the whole report is in `fields`, and `carry` is its text.
    `progress(text, done, total)` is told each step as it starts and, where a step can
    count, how far it has got (the run takes ~15 min on a 30-s clip); `stop` is asked
    between items, and `progress.Stopped` is raised if it says yes. `masks` and `series` are
    the clip's static masks and frame series for a caller that has made them already (a
    case's survey did, 23 and 15 s on this machine); made here when not given."""
    tag = tag or clip.video.stem.lower()
    stage = progress = progress or (lambda *a: None)
    if track:
        R_obj = dict(size_px=float(size), dark=bool(dark))
    video = clip.video
    R = {"video": str(video), "frames": [clip.n0, clip.n1], "size": [clip.W, clip.H], "fps": clip.fps}
    frame_list(clip.video, stop=stop)                      # begun now, if a case has not begun it already; read at the end
    R["record"], R["container"] = record_report(rec), None
    if track:
        R["object_described_as"] = R_obj

    masks = masks if masks is not None else vf.static_masks(clip, progress=progress)
    series = series if series is not None else vf.frame_series(clip, masks, procs, progress, stop)
    reps, runs = vf.repeats(series), vf.transients(series)

    trk = track
    if trk:
        trk = {n: p for n, p in trk.items() if clip.n0 <= n <= clip.n1}
    R["levels"] = vf.clip_levels(clip, trk, dark, masks)          # a decode of the window's luma: seconds

    bg, note = per_frame_background(clip, masks, rows, trk, set(reps), procs, max_shift, progress, stop)
    dbl = double_steps(bg)
    moving = sorted(n for n, (v, c) in bg.items() if c != "repeat" and np.hypot(*v) >= 3)
    stage("Symbology mask")
    masks = vf.refine_graphics(clip, masks, moving)
    fives = np.linspace(clip.n0, clip.n1 - 5, 30).astype(int).tolist()
    rig = np.array([r[1:] for r in vf.pooled_or_on_card(_G, _read, [n for a in fives for n in (a, a + 5)], procs, _pair5, fives, _init,
                                                        (video, clip.dir, clip.n0, clip.n1, masks, rows, trk, int(max_shift) + 20, 4),
                                                        1, progress, stop, "Rigid motion", pixels=clip.W * clip.H)])
    stage("Static pattern")
    live = [n for n in clip.frames() if n not in reps and not any(a <= n <= b for a, b in runs)]
    cuts = [clip.n0 - 1] + [b for _, b in runs] + [clip.n1 + 1]
    lo, hi = max(zip(cuts[:-1], cuts[1:]), key=lambda q: q[1] - q[0])
    epoch = [n for n in live if lo < n < hi and n in moving]
    pat = power = None                                     # a scene held still would pass for a static pattern
    if len(epoch) >= 80:
        pat = vf.static_pattern(clip, epoch, masks, trk, rows=rows, procs=procs, progress=progress, stop=stop)
        even, odd, epoch = pat["A"], pat["B"], pat["frames"]
        power = vf.pattern_power(even, odd)
        m = np.isfinite(even) & np.isfinite(odd) & ~masks["blocks"] & ~masks["graphics"]
    stage("Transient zoom")
    zooms = transient_zooms(clip, runs, masks)
    R["scene"] = {"repeated_frames": len(reps), "catch_up_steps": len(dbl), "transients": runs, "zoom_across_transients": zooms,
                  "background_note": note, "background_pairs_measured": round(np.mean([c != "repeat" for _, c in bg.values()]), 3),
                  "rigid_inliers_median": round(float(np.median(rig[:, 0])), 3), "two_motion_groups_share": round(float(np.mean(rig[:, 1] == 2)), 3),
                  "good_templates_share": round(float(np.median(rig[:, 3] / np.maximum(rig[:, 4], 1))), 3),
                  "good_templates_median": float(np.median(rig[:, 3])),
                  "scene_still_share": round(float(np.mean(rig[:, 5])), 3),
                  "static_pattern_split_half_r": round(float(np.corrcoef(even[m], odd[m])[0, 1]), 3) if pat else None,
                  "static_pattern_area_share": round(float(np.nanmean(power[m] > 0.05)), 3) if pat else None,
                  "pattern_frames": len(epoch)}

    real = fake = None
    if trk:
        stage("Object tests")
        o = Obj(clip, trk, size, dark)
        res, real = object_tests(o, reps, dbl, bg, runs, masks, rows, pat, power, max_shift)
        R["object"] = {k: {"verdict": v[0], "finding": v[1], **v[2]} for k, v in res.items()}
        if selftest:
            stage("Synthetic insert")
            ins = Insert(clip, trk, size, dark, power)
            if ins.trk:
                fo = Obj(ins, ins.trk, size, dark)
                fres, fake = object_tests(fo, reps, dbl, bg, runs, masks, rows, pat, power, max_shift)
                # the made-up disc's shake test keeps its numbers as the object's does (2026-11-13: every number its
                # sentence prints is a field); the disc's other tests are still a verdict and a sentence
                R["selftest"] = {k: {"verdict": v[0], "finding": v[1], **(v[2] if k in SELFTEST_FIELDS else {})}
                                 for k, v in fres.items()}
            else:                                         # an object this large has no path that keeps clear of the edges
                R["selftest"] = {"insert": {"verdict": NOP, "finding": "not run: no path in the picture keeps a synthetic "
                                                                       f"object {size:g} px wide 2.5 of its sizes from every edge"}}

    stage("Integrity report")
    R["container"] = container_report(clip)              # the frame list begun at the start (`frame_list`)
    if out:
        json.dump(R, open(f"{out}_integrity_report.json", "w", encoding="utf-8"), indent=1, default=plain)
        figure(Path(f"{out}_integrity_report.png"), clip, series, reps, runs, power, trk, real, fake)
    rc, sc, ct = R["record"], R["scene"], R["container"]
    L = [f"# {tag.upper()}: integrity report", "",
         f"`{video.name}`, {clip.W}x{clip.H}, {clip.fps:.3f} fps, frames {clip.n0}-{clip.n1}. Generated by "
         "`mcdonald integrity`; read docs/method.md before quoting it.", "", "## The record", ""]
    if rc.get("title"):
        L.append(f"- Record: {rc['title']}" + (f" (release {rc['release']})" if rc.get("release") else ""))
        L.append(f"- Disclosure: {('**' + rc['disclosure'] + '**') if rc.get('disclosure') else 'none in the release text'} "
                 f"({rc['catalog_with_disclosure']} of {rc['catalog_videos']} videos in the {rc['catalog']} catalog "
                 "carry an alteration or recreation statement).")
    elif rc.get("catalog_videos"):
        L.append(f"- No record for this file in the {rc['catalog']} catalog ({rc['catalog_videos']} videos), "
                 "so nothing is known here about how it was released.")
    else:
        L.append("- No catalog is configured, so this report says nothing about the clip's provenance: "
                 "whether it was released with an alteration statement, and by whom, has to be established "
                 "separately. Pixel tests cannot substitute for that.")
    L.append(f"- Container: {ct['codec']}, {ct['bit_rate'] / 1e6:.1f} Mb/s, encoder {ct['video_tags'].get('encoder') or ct['encoder_strings'] or 'unnamed'}, "
             f"created {ct['format_tags'].get('creation_time', 'n/a')}; keyframes at {ct['keyframes'][:8]}. A transcode says nothing about the source.")
    L.append("- " + vf.levels_said(R["levels"]))
    L += ["", "## Is this a sensor's output?", "",
          f"- Repeated frames: {sc['repeated_frames']}; catch-up double steps found: {sc['catch_up_steps']}.",
          f"- Contrast transients: {sc['transients'] or 'none'}" + "".join(
              (f"; across n = {z['frames'][0]}-{z['frames'][1]} the picture zooms x{z['scale']:.3f} (ZNCC {z['zncc']})"
               if z["verdict"] == "step" else
               f"; across n = {z['frames'][0]}-{z['frames'][1]} no change of scale (ZNCC {z['zncc']})"
               if z["verdict"] == "no step" else
               f"; across n = {z['frames'][0]}-{z['frames'][1]} the scale is not measured ({z['why']})") for z in zooms) + ".",
          (f"- Scene motion: {sc['rigid_inliers_median']:.0%} of good templates move as one or two rigid groups "
           f"(two groups in {sc['two_motion_groups_share']:.0%} of sampled pairs); {sc['good_templates_share']:.0%} of templates find a clean match."
           if sc["good_templates_median"] >= 15 else
           f"- Scene motion: not measurable. Only {sc['good_templates_median']:.0f} templates per pair find a clean match (little unmasked texture)."),
          (f"- Static pattern: split-half r = {sc['static_pattern_split_half_r']} between alternate 25-frame blocks, measurable over {sc['static_pattern_area_share']:.0%} "
           f"of the frame (from {sc['pattern_frames']} frames in which the scene sweeps the detector)." if sc["static_pattern_split_half_r"] is not None
           else f"- Static pattern: not measurable. The scene sweeps the detector in only {sc['pattern_frames']} frames, and a scene held still would pass for one.")]
    if sc["scene_still_share"] > 0.3:
        L.append(f"- The scene is held nearly still on screen in {sc['scene_still_share']:.0%} of sampled pairs, so the shake and catch-up tests have little to work with.")
    if note:
        L.append(f"- Note: {note}.")
    if masks["still_scene"]:
        L.append("- More than 30 % of the frame never changes, so static, sharp pixels were not treated as symbology (only coloured symbology is masked).")
    if trk:
        L += ["", "## Was the object added?", "", "| test | verdict | finding | synthetic insert |", "|---|---|---|---|"]
        for k, v in R["object"].items():
            s = R.get("selftest", {}).get(k, {})
            L.append(f"| {k} | **{v['verdict']}** | {v['finding']} | {s.get('verdict', '')}{': ' + s['finding'] if s else ''} |")
        L += ["", "PASS: behaves as sensor imagery. FLAG: behaves as something laid over it. NO POWER: this clip cannot decide the test. "
              "A PASS means most where the synthetic insert fails the same test on the same frames.", "",
              "No result here excludes a composite made upstream of the symbology by someone who modelled exposure, shake, gain and parallax."]
    if out:
        Path(f"{out}_integrity_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    text = "\n".join(L) + "\n"
    verdicts = {k: v["verdict"] for k, v in R.get("object", {}).items()}
    npw = [(k, v["finding"]) for k, v in R.get("object", {}).items() if v["verdict"] in (NOP, INC)]
    if not trk:
        npw.append(("was the object added?", "no track, so none of the object tests could be run"))
    files = []
    if out:
        files = [f"{out}_integrity_report.md", f"{out}_integrity_report.json", f"{out}_integrity_report.png"]
        say(f"wrote {out}_integrity_report.{{md,json,png}}")
    result = dict(object_verdicts=verdicts, report=f"{out}_integrity_report.md") if out else dict(object_verdicts=verdicts)
    return Found("integrity", result, json.loads(json.dumps(R, default=plain)), no_power=npw, files=files, carry=text)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("video")
    ap.add_argument("--workdir")
    ap.add_argument("--n0", type=int)
    ap.add_argument("--n1", type=int)
    ap.add_argument("--track")
    ap.add_argument("--auto-track", action="store_true")
    ap.add_argument("--size", type=float, help="the object's diameter, px (default 9; with --marks, the scale the "
                    "marks chose)")
    ap.add_argument("--dark", action="store_true", help="the object is darker than the scene (with --marks, the "
                    "polarity the marks chose)")
    ap.add_argument("--seed")
    ap.add_argument("--marks", metavar="JSON",
                    help="a _marks.json from `mcdonald mark`: link the track from the hand marks, which give it the "
                    "detector's scale, its polarity and the velocity. The way to track an object too fast "
                    "for --auto-track to acquire")
    ap.add_argument("--mask-rows")
    ap.add_argument("--max-shift", type=float, default=45)
    ap.add_argument("--no-selftest", action="store_true")
    ap.add_argument("--out", metavar="DIR", help="case directory for results "
                    "(default: ./<tag>, or $MCDONALD_CASES/<tag>; with --n0/--n1, the segment's own folder in it, <tag>/segment-<n0>-<n1>)")
    ap.add_argument("--procs", type=int, default=None, help=PROCS_HELP)
    ap.add_argument("--json", action="store_true",
                    help="print the report as JSON on stdout, every test a field (the envelope every command prints); "
                         "everything else goes to stderr")
    args = ap.parse_args()
    with said_to_stderr(args.json) as lines:
        found, clip = _main(args)
    if args.json:
        emit(found.envelope("integrity", inputs_of(args), clip, said=lines))
    return 0


def _main(args):
    video, tag, rec = vf.resolve(args.video)
    clip = vf.Clip(video, args.workdir, args.n0, args.n1)
    out = vf.out_prefix(args.out, tag, vf.named(args.n0, args.n1, clip))
    rows = vf.parse_rows(args.mask_rows)
    trk = vf.read_track(args.track) if args.track else None
    size, dark = (9.0 if args.size is None else args.size), args.dark
    from . import autolink
    here = None if trk else autolink.marks_here(out, args.marks)
    if here:
        print(here)
    if (args.marks and not trk) or args.auto_track:
        masks = vf.static_masks(clip)
        if args.marks and not trk:
            link = autolink.link_from_marks_file(clip, args.marks, out, masks=masks, rows=rows, procs=args.procs)
            if link:                                   # what the marks said the object is, unless told otherwise
                trk, size, dark = link.track, (link.size if args.size is None else size), (dark or link.dark)
        else:
            from . import layers as bg_layers          # the research repo's name for it
            seed = [float(v) for v in args.seed.split(",")] if args.seed else None
            trk = bg_layers.auto_track(clip, masks, rows, size, dark, seed, out, args.procs, progress=to_stderr())
    found = examine(clip, rec, trk, size, dark, rows, args.max_shift, not args.no_selftest, out, tag, args.procs,
                    say=lambda line: None,                # what it wrote is said here, after the report, as it always was
                    progress=to_stderr())
    if args.marks and trk and not args.track:             # the link wrote these on the way: they are this command's files too
        found.files[:0] = [f"{out}_autotrack.csv", f"{out}_autotrack_strip.png"]
    if here:
        found.notes.append(here)
    print(found.carry, end="")
    print(f"\nwrote {out}_integrity_report.{{md,json,png}}")
    return found, clip


if __name__ == "__main__":
    raise SystemExit(main())
