"""Does the camera stage find a zoom inside a track and the rate's steps at the camera's events; does
`readout` time a readout's ticks to the frame; does the frame rate of a field-rate MPEG come out right?

Synthetic scenes only, small and quick, each built so the answer is known:

- the frame rate: an MPEG-1 file drawn at 30000/1001 says 60000/1001 in its header (the field rate), and
  must be read as 30000/1001, with a note; a lossless copy carrying 30000/1001 must read the same, with none;
- an elongated object drifting left, the picture zooming x2 about a point near its centre: the step's
  frame, ratio and centre must come back, and the track taken back to one scale must be one straight line;
- the size's trend: an object that grows or shrinks with no step, one that holds, a zoom taken out, one that only goes up
  and down, and drawn sizes that hold, against a stated rate;
- an object that only grows (it comes nearer), and one whose size steps where it sits at the zoom's
  centre, and one whose size steps with a jump that no zoom about the frame's middle makes: no zoom, a
  zoom it cannot place, and a step that is not called a zoom;
- a rate that steps once: one breakpoint, at the step, and at the camera's event if one is given there;
  a steady rate over several noise draws: no breakpoint;
- the released-track null on stretches faster and no faster than the camera had been turning;
- the same null against the scene (`--scene`): a camera that followed a drifting object over a ground that
  slid through the picture, then held the ground: the object, let go, keeps its motion (within), or moves on
  three times faster (not), or the same speed the other way (within by speed, 180 deg off by direction);
- a readout drawn with ticks at known frames, one of them dithering: each tick to the frame, the rate,
  and that a readout holding still to the end at that rate cannot say whether the camera stopped;
- a track held at the boresight: held, not "not uniform";
- a pod that zooms x2 and then changes field (FLIR1's NAR x2 -> MFOV x2) with the object at the blur after it: the
  fields given take both out of the track, the object's size confirms the zoom and has no power at the change of
  field; a field that says x2 where a resolved object holds its size is contradicted;
- the same fields given to a whole case (`run --fields`, `--fov-px`), and a field of view given to it afterwards: the
  camera stage's degrees move with the scale stage's k;
- text drawn against a display's black border, which the masks' blocks take in, found and timed all the same, and a
  redaction box on a moving scene that makes no box of text;
- letters from fixed text read once (a word with its glyphs touching cut at the pitch), and a readout's side read as
  one where the grammar puts a letter;
- an ATFLIR display whose field of view's mnemonic changes and whose zoom steps: the field across the picture, frame by
  frame, once the looks are read;
- an object followed by its own picture (a template link) whose picture grows: with a zoom of the scene round it (the
  scale taken out, its size held), coming nearer over a scene that holds its scale (no zoom), and over an empty sky or a
  picture held still on screen (said as not measured, and taken for neither), alone and through a whole case.

    python3 tests/test_camera.py        # or: pytest tests/

No video data needed (the frame-rate check draws two short clips with ffmpeg).
"""
import math
import subprocess
import sys
import tempfile
import types
from fractions import Fraction
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald import camera, clip as vclip, kinematics as kin, readout  # noqa: E402
import traffic  # noqa: E402 -- the binomial zone for checks on drawn data (E20)

FAIL = []
FPS = 30000 / 1001
W, H = 352, 240


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}")
    if not cond:
        FAIL.append(label)
    return cond


class Frames:
    """What the stages read of a clip: grey frames by number, the window, the size and the rate."""

    def __init__(self, frames, fps=FPS):
        self._f = frames
        self.n0, self.n1 = min(frames), max(frames)
        self.H, self.W = next(iter(frames.values())).shape
        self.fps = fps

    def grey(self, n):
        return self._f[n]


def blob(x, y, sx, sy, amp=120.0):
    yy, xx = np.mgrid[:H, :W]
    return amp * np.exp(-0.5 * (((xx - x) / sx) ** 2 + ((yy - y) / sy) ** 2))


def zoom_scene(n_frames=40, at=21, ratio=2.0, centre=(176.0, 120.0), start=(168.0, 118.0), v=(-1.5, 0.0),
               sx=2.5, sy=1.0, grow=None, seed=1, noise=2.0):
    """An object on a dark sky, moving at v px/frame in the first zoom's pixels; from frame `at` the picture is
    magnified `ratio` times about `centre`. Returns (Frames, {frame: true displayed position})."""
    rng = np.random.default_rng(seed)
    frames, truth = {}, {}
    c = np.array(centre)
    for n in range(1, n_frames + 1):
        p = np.array(start) + (n - 1) * np.array(v)
        z = ratio if n >= at else 1.0
        g = 1.0 if grow is None else grow(n)
        q = c + z * (p - c)
        frames[n] = 30.0 + blob(q[0], q[1], sx * z * g, sy * z * g) + rng.normal(0, noise, (H, W))
        truth[n] = (float(q[0]), float(q[1]))
    return Frames(frames), truth


def track_of(frames, truth, seed=2, sd=0.3):
    rng = np.random.default_rng(seed)
    return {n: (x + rng.normal(0, sd), y + rng.normal(0, sd)) for n, (x, y) in truth.items()}


def test_frame_rate():
    print("\nthe frame rate of an MPEG-1 file whose header gives the field rate")
    with tempfile.TemporaryDirectory() as td:
        mpg, mkv = f"{td}/vcd.mpg", f"{td}/copy.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=352x240:rate=30000/1001",
                        "-t", "1", "-c:v", "mpeg1video", mpg], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-r", "30000/1001", "-i", mpg, "-c:v", "ffv1", mkv], check=True)
        i, j = vclip.probe(mpg), vclip.probe(mkv)
        hdr = i["stream"]["r_frame_rate"]
        check(hdr == "60000/1001", "the drawn MPEG-1's header says the field rate", hdr)
        check(i["fps"] == Fraction(30000, 1001), "it is read as 30000/1001", str(i["fps"]))
        check(bool(i["fps_note"]) and "field rate" in i["fps_note"], "and the record says why", str(i["fps_note"]))
        check(j["fps"] == Fraction(30000, 1001) and j["fps_note"] is None, "the lossless copy reads the same, with no note",
              f"{j['fps']} {j['fps_note']}")
        from mcdonald import audio
        check(audio.probe(mpg)["fps"] == Fraction(30000, 1001), "the audio stage folds through the same rate")
        c = vclip.Clip(mpg, f"{td}/frames", extract=False)
        check(abs(c.fps - 30000 / 1001) < 1e-9 and c.n1 <= 33,
              "a Clip counts its frames at that rate, not twice as many", f"{c.fps:.4f} fps, last frame {c.n1} of 30")
    s = {"r_frame_rate": "30/1", "avg_frame_rate": "28543/1000"}
    check(vclip.frame_rate(s) == (Fraction(30), None), "a variable-rate phone file keeps its r_frame_rate")


def test_frame_count():
    """A file whose header gives no frame count (MPEG program streams, MKV): the count is not the container's duration,
    which its sound may outlast (FLIR1's 2007 copy: 2294 from the duration, 2290 packets, 2289 frames)."""
    print("\nthe frame count of a file whose header gives none")
    with tempfile.TemporaryDirectory() as td:
        mpg = f"{td}/program.mpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=352x240:rate=30000/1001",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-map", "0:v", "-map", "1:a",
                        "-frames:v", "30", "-t", "1", "-c:v", "mpeg1video", "-c:a", "mp2", "-f", "mpeg", mpg], check=True)
        i = vclip.probe(mpg)
        check(i["nb_frames"] == 0 and i["frames_from"] == "packets" and 30 <= i["frames"] <= 32,
              "no count in its header: its video packets are counted", f"{i['frames']} from {i['frames_from']}")
        mkv = f"{td}/copy.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mpg, "-map", "0:v", "-c:v", "ffv1", mkv], check=True)
        j = vclip.probe(mkv)
        check(j["frames_from"] == "packets" and j["frames"] == 30, "an MKV's packets are its frames", f"{j['frames']}")
        # a count three frames long, as the duration of a file whose sound outlasts its picture gives
        real = vclip.frame_count
        vclip.frame_count = lambda *a: (33, "duration")
        try:
            c = vclip.Clip(mkv, f"{td}/frames")
            check(c.n1 == 30 and c.total == 30 and c.extracted(), "a window to the end ends on the last frame ffmpeg gives",
                  f"last {c.n1} of a count of 33")
            again = vclip.Clip(mkv, f"{td}/frames", extract=False)
            check(again.n1 == 30 and again.extracted(),
                  "the next Clip of it starts from that end, and finds its window on disk", f"last {again.n1}")
            part = vclip.Clip(mkv, f"{td}/frames", 5, 12)
            check((part.n0, part.n1) == (5, 12), "a window inside the clip is left as it was given", f"{part.n0}-{part.n1}")
        finally:
            vclip.frame_count = real


def test_shape():
    print("\nthe object's image: its length along its long axis")
    f = 30.0 + blob(150.0, 100.0, 4.0, 1.5)
    s = camera.shape(f, 150.0, 100.0, size=9.0)
    want = 2.355 * 4.0
    check(abs(s["length_px"] / want - 1) < 0.15, "length within 15 % of the Gaussian's FWHM",
          f"{s['length_px']:.2f} against {want:.2f}")
    along = min(s["angle_deg"] % 180, 180 - s["angle_deg"] % 180) < 5
    check(s["width_px"] < s["length_px"] / 2 and along, "long axis along the frame's x",
          f"angle {s['angle_deg']:.1f} deg, width {s['width_px']:.2f}")


def test_zoom_found_and_placed():
    print("\na x2 zoom inside the track, about a point near the frame's centre")
    fr, truth = zoom_scene()
    trk = track_of(fr, truth)
    shp = camera.shapes(fr, trk)
    import os
    from mcdonald import progress
    was = os.environ.get(progress.CPUS_VAR)
    os.environ[progress.CPUS_VAR] = "1"                   # one CPU allowed: the frames one after another, as before 2026-11-13
    try:
        one = camera.shapes(fr, trk)
    finally:
        os.environ.pop(progress.CPUS_VAR) if was is None else os.environ.update({progress.CPUS_VAR: was})
    check(one == shp and list(one) == list(shp) and len(shp) == len(trk),
          "the object's shape on every frame is the same read on threads as one frame after another, and in the frames' order",
          f"{len(shp)} frames, {progress.workers(None, W * H)} workers allowed")
    st = camera.zoom_steps(trk, shp, W, H)
    check(len(st) == 1, "one zoom step", f"{len(st)}")
    if not st:
        return
    s = st[0]
    check(s["frame"] == 21, "at the frame the picture changed", f"{s['frame']}")
    check(abs(s["ratio"] / 2.0 - 1) < 0.08, "ratio within 8 % of 2", f"{s['ratio']:.3f}")
    check(s["centre"] is not None and math.hypot(s["centre"][0] - 176, s["centre"][1] - 120) < 2.0,
          "centre within 2 px of where it zoomed about", f"{s['centre']}")
    check(s["confirmed_by_offset"], "confirmed by the offset's jump")
    one = camera.to_one_scale(trk, st, W, H)
    seg, sig = camera.rate_steps(one, FPS)
    check(all(abs(x["v_px_per_s"] / (1.5 * FPS) - 1) < 0.08 for x in seg),
          "taken back to one scale, the rate is the same either side of the zoom",
          ", ".join(f"{x['frames']} {x['v_px_per_s']:.1f}" for x in seg) + f" against {1.5 * FPS:.1f} px/s")
    jump = max(abs(one[21][0] - (one[20][0] - 1.5)), abs(one[21][1] - one[20][1]))
    check(jump < 1.5, "and the zoom's jump is gone to under 1.5 px", f"{jump:.2f} px")
    raw, _ = camera.rate_steps(trk, FPS)
    after = [x for x in raw if x["frames"][0] >= 21]
    check(len(raw) >= 2 and after and abs(after[0]["v_px_per_s"] / (3.0 * FPS) - 1) < 0.08,
          "left in its own pixels, the rate after the zoom is twice the rate before",
          ", ".join(f"{x['frames']} {x['v_px_per_s']:.1f}" for x in raw))


def test_not_zooms():
    print("\nwhat is not a zoom, or not one that can be placed")
    fr, truth = zoom_scene(ratio=1.0, grow=lambda n: 1.0 + 0.6 * (n - 1) / 39)
    trk = track_of(fr, truth)
    check(camera.zoom_steps(trk, camera.shapes(fr, trk), W, H) == [], "an object that grows by 60 % over 40 frames: none")
    fr, truth = zoom_scene(start=(176.0, 120.0), v=(0.0, 0.0))
    trk = track_of(fr, truth)
    st = camera.zoom_steps(trk, camera.shapes(fr, trk), W, H)
    check(len(st) == 1 and st[0]["centre"] is None and not st[0]["confirmed_by_offset"],
          "a zoom on an object at its centre: a step, but its centre cannot be placed",
          f"{[(s['frame'], round(s['ratio'], 2), s['centre']) for s in st]}")
    fr, truth = zoom_scene(ratio=1.0, start=(120.0, 118.0), v=(0.0, 0.0), grow=lambda n: 1.7 if n >= 21 else 1.0)
    truth = {n: ((x - 9.0, y) if n >= 21 else (x, y)) for n, (x, y) in truth.items()}
    frs = {}
    for n in fr._f:
        x, y = truth[n]
        g = 1.7 if n >= 21 else 1.0
        frs[n] = 30.0 + blob(x, y, 2.5 * g, 1.0 * g) + np.random.default_rng(n).normal(0, 2.0, (H, W))
    fr = Frames(frs)
    trk = track_of(fr, truth)
    st = camera.zoom_steps(trk, camera.shapes(fr, trk), W, H)
    check(len(st) == 1 and not st[0]["confirmed_by_offset"],
          "a size step with a jump that no zoom about the middle makes: not confirmed as a zoom",
          f"{[(s['frame'], round(s['ratio'], 2), s['centre'], s['confirmed_by_offset']) for s in st]}")
    check(len(st) == 1 and not st[0]["applied"] and camera.to_one_scale(trk, st, W, H) == trk
          and camera.scale_at(30, st) == 1.0, "and not taken out of the track: the object's own size step, said to be",
          f"{st[0]['why_not'] if st else ''}")
    st = camera.zoom_steps(trk, camera.shapes(fr, trk), W, H, ratios=[1.7])
    check(len(st) == 1 and st[0]["applied"] and st[0]["ratio_from"] == "given",
          "the same step with its ratio given (the sensor says it zoomed): taken as the zoom")
    # PR135's birds (2026-10-20): the half-maximum blob takes in a neighbour or a wing for two to four frames, then
    # lets it go -- the median of four frames held, so 0.3.2's branch called five of six birds' tracks zooms
    rng = np.random.default_rng(5)
    flip = [1.0] * 12 + [2.3, 2.3, 1.0, 2.3, 2.2, 2.3, 2.4, 1.0, 1.0, 1.0, 2.2, 2.3, 2.3, 2.2, 1.0, 2.3, 2.2] + [1.0] * 11
    frs, truth = {}, {}
    for n in range(1, len(flip) + 1):
        x, y = 140.0 - 1.2 * n, 100.0
        frs[n] = 30.0 + blob(x, y, 2.5 * flip[n - 1], 1.4 * (1 + 0.4 * (flip[n - 1] > 1))) + rng.normal(0, 2.0, (H, W))
        truth[n] = (x, y)
    fr = Frames(frs)
    trk = track_of(fr, truth)
    st = camera.zoom_steps(trk, camera.shapes(fr, trk), W, H)
    check(st == [], "a blob whose size flips back and forth for a few frames at a time: no step",
          f"{[(s['frame'], round(s['ratio'], 2)) for s in st]}")


def piecewise(v1=1.0, v2=3.0, n1=20, n2=20, sd=0.3, seed=1):
    rng = np.random.default_rng(seed)
    trk, x = {}, 100.0
    for n in range(1, n1 + n2 + 1):
        x += v1 if n <= n1 else v2
        trk[n] = (x + rng.normal(0, sd), 120.0 + rng.normal(0, sd))
    return trk


def test_size_trend():
    print("\nthe size's trend, not only its steps")
    fr, truth = zoom_scene(ratio=1.0, grow=lambda n: 1.0 + 1.0 * (n - 1) / 39)
    trk = track_of(fr, truth)
    f = camera.measure(fr, trk)
    tr = f.fields["size_trend"]
    check(tr["kind"] == "grows" and 1.3 < tr["ratio"] < 2.2, "an object that doubles over 40 frames, with no step: it grows",
          f"x{tr['ratio']:.2f}, {[round(v, 1) for v in tr['stretches_px']]}")
    check(f.result["zoom steps"] == "none: no step in the object's size" and "grows through the track" in f.result["size trend"]
          and "holds" not in f.result["zoom steps"], "and the stage says so, not that its size holds steady", f.result["size trend"])
    check(any(l.startswith("size trend: the object's size grows") for l in camera.said(f.fields)), "and the command prints it")
    fr, truth = zoom_scene(ratio=1.0, grow=lambda n: 2.0 - 1.0 * (n - 1) / 39)
    f = camera.measure(fr, track_of(fr, truth))
    check(f.fields["size_trend"]["kind"] == "shrinks" and "smaller than the one before" in f.result["size trend"], "one that halves: it shrinks",
          f.result["size trend"])
    fr, truth = zoom_scene(ratio=1.0)
    f = camera.measure(fr, track_of(fr, truth))
    check(f.fields["size_trend"]["kind"] == "holds" and f.result["size trend"].startswith("none: the object's size holds within 25 %"),
          "one that keeps its size: it holds", f.result["size trend"])
    fr, truth = zoom_scene(ratio=2.0)
    trk = track_of(fr, truth)
    f = camera.measure(fr, trk, ratios=[2.0])
    check(camera.zooms(f.fields["zoom_steps"]) and f.fields["size_trend"]["kind"] == "holds",
          "a zoom taken out of the track is taken out of the size: no trend across it", f"x{f.fields['size_trend']['ratio']:.2f}")
    held = lambda v: {i + 1: dict(length_px=float(x)) for i, x in enumerate(v)}
    tr = camera.size_trend(held(10.0 * np.exp(0.9 * np.sin(np.arange(60) / 2.2) + np.r_[np.zeros(30), np.ones(30)])))
    check(tr["kind"] == "moves" and "goes up and down" in camera.size_said(tr) and "not in order" in camera.size_said(tr),
          "thirds far apart, not in order: no trend, and the stretches are given", camera.size_said(tr))
    check(camera.size_trend(held(np.arange(1, 12))) is None and camera.size_trend(held(np.arange(1, 13)))["kind"] == "grows",
          "under twelve frames read, none")
    check(camera.size_said(dict(kind="grows", first_px=1.0, last_px=2.0, ratio=2.0, stretches_px=[])).count("zoom") == 1,
          "a smooth zoom stays among what it could be")
    # held to a stated rate: drawn sizes that hold, wander and read noise together, memory a tenth of the track
    rng = np.random.default_rng(13)
    for n, want in ((30, 0.01), (200, 0.01)):
        phi, false = math.exp(-10.0 / n), 0
        for draw in range(1500):
            w = rng.normal(0, 0.15 * math.sqrt(1 - phi ** 2), n)
            e = np.empty(n)
            e[0] = rng.normal(0, 0.15)
            for i in range(1, n):
                e[i] = phi * e[i - 1] + w[i]
            false += camera.size_trend(held(10.0 * np.exp(e + rng.normal(0, 0.1, n))))["kind"] in ("grows", "shrinks")
        traffic.rate(check, f"sizes that hold, {n} frames, a memory a tenth of the track: passed as a trend about 1 % of the time", false,
                     1500, want, f"{100 * false / 1500:.2f} % (at most 2 % before E20)")


def test_rate_steps():
    print("\nthe rate's steps, and the camera's events")
    seg, sig = camera.rate_steps(piecewise(), FPS)
    check(len(seg) == 2, "a rate that steps once: two stretches", f"{len(seg)}")
    check(len(seg) == 2 and abs(seg[1]["frames"][0] - 21) <= 1, "the step at frame 21, to a frame",
          f"{[s['frames'] for s in seg]}")
    b = camera.at_events(seg, [(22, "a readout changes")])
    check(len(b) == 1 and b[0]["at_event"] and b[0]["frames_from_event"] == seg[1]["frames"][0] - 22,
          "set beside an event a frame away: at the camera's event")
    b = camera.at_events(seg, [(35, "a readout changes")])
    check(len(b) == 1 and not b[0]["at_event"], "and not beside one fourteen frames away")
    false = [len(camera.rate_steps(piecewise(v2=1.0, seed=s), FPS)[0]) for s in range(1, 9)]
    traffic.rate(check, "a steady rate, eight noise draws: a breakpoint about one time in a hundred (a judgement: the penalty states no rate)",
                 sum(n != 1 for n in false), 8, 0.01, f"{false}")
    seg, _ = camera.rate_steps(piecewise(), FPS)
    b = camera.at_events(seg, [])
    check(len(b) == 1 and not b[0]["jump"], "a rate that steps is continuous: no jump where it does",
          f"{b[0]['jump_px']:.2f} px" if b else "")
    glitch = piecewise(v2=1.0)
    for n in range(21, 26):                          # a tracker on another feature 6 px off, for five frames
        glitch[n] = (glitch[n][0], glitch[n][1] + 6.0)
    seg, _ = camera.rate_steps(glitch, FPS)
    b = camera.at_events(seg, [])
    check(sum(x["jump"] for x in b) == 2 and len(seg) == 3,
          "five frames on another feature 6 px away: two jumps, out and back, and not two rate steps",
          f"{[(x['frame'], round(x['jump_px'] or 0, 1), x['jump']) for x in b]}")
    long_trk = piecewise(v1=0.5, v2=2.0, n1=1500, n2=1500, sd=0.4)
    seg, _ = camera.rate_steps(long_trk, FPS)
    check(len(seg) == 2 and abs(seg[1]["frames"][0] - 1501) <= 3, "3000 frames: one step, found (the pruned search)",
          f"{[s['frames'] for s in seg]}")


def test_released():
    print("\nthe released-track null")
    st = [dict(frames=[1, 20], n=20, deg_per_s=0.0, err_deg_per_s=0.001),
          dict(frames=[30, 35], n=6, deg_per_s=0.261, err_deg_per_s=0.013),
          dict(frames=[36, 43], n=8, deg_per_s=0.152, err_deg_per_s=0.018)]
    r = camera.released(st, 0.252, 0.004)
    check(r["within_camera_rate"] and r["fastest"]["frames"] == [30, 35],
          "0.261 +- 0.013 against a camera that turned at 0.252: no faster than a release shows", f"z {r['z']:+.2f}")
    st[1]["deg_per_s"] = 0.5
    r = camera.released(st, 0.252, 0.004)
    check(not r["within_camera_rate"], "0.5: faster than the camera had been turning", f"z {r['z']:+.1f}")
    check(camera.released(st, 0.252, 0.004, after=40)["fastest"]["frames"] == [36, 43],
          "--after leaves out the stretches that end before it")


def scene_release(after=31, n_frames=60, v_ground=(-1.0, -0.5), v_after=None, start=(176.0, 120.0), seed=7,
                  noise=2.0, k=2):
    """A camera that follows an object moving at `v_ground` px/frame against the ground, so the ground slides
    through the picture at -v_ground, until frame `after`; from then the camera holds the ground still and the
    object moves on at `v_after` (default: as before). Returns (Frames, the picture track, the scene's path as a
    `layers` CSV's rows [(frame, dx, dy)] over k frames, the truth against the ground)."""
    rng = np.random.default_rng(seed)
    v_after = v_ground if v_after is None else v_after
    frames, track, truth, scene = {}, {}, {}, []
    g = np.array(start, float)            # the object against the ground, in the first frame's picture
    X = np.zeros(2)                       # the scene's offset in the picture
    for n in range(1, n_frames + 1):
        if n > 1:
            if n <= after:
                g = g + np.array(v_ground)
                X = X - np.array(v_ground)
            else:
                g = g + np.array(v_after)
        p = g + X
        frames[n] = 30.0 + blob(p[0], p[1], 3.0, 2.0) + rng.normal(0, noise, (H, W))
        track[n] = (float(p[0]), float(p[1]))
        truth[n] = (float(g[0]), float(g[1]))
    for n in range(1, n_frames + 1 - k):
        dx = sum(-np.array(v_ground) if m + 1 <= after else np.zeros(2) for m in range(n, n + k))
        scene.append((n, float(dx[0]), float(dx[1])))
    return Frames(frames), track, scene, truth


def write_layers_csv(path, rows, fps=FPS, k=2, err=0.05):
    """A `layers` CSV with the columns `slew.read_layers` reads: frame, t_s, all_dx<k>, all_dy<k>, groups, the errors."""
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"frame,t_s,x_px,y_px,all_dx{k},all_dy{k},all_tpl,groups,inliers,over_frames,err_x_px,err_y_px\n")
        for n, dx, dy in rows:
            f.write(f"{n},{(n - 1) / fps:.4f},,,{dx:.3f},{dy:.3f},40,1,1.0,{k},{err},{err}\n")


def test_released_against_the_scene():
    """The released-track null with the scene as the camera's own record (2026-10-28, PR051): the track taken
    relative to the scene's path, the camera's rate before from the scene's drift while it held the object."""
    print("\nthe released-track null against the scene")
    fov = 2.0                                      # deg across W: k = 176 px/deg
    with tempfile.TemporaryDirectory() as td:
        for v_after, label, want_within, want_off in (
                (None, "the object keeps its motion: within, and the same way", True, (0, 25)),
                ((-3.0, -1.5), "three times faster after the release: not within", False, (0, 25)),
                ((1.0, 0.5), "the same speed the other way: within by speed, 180 deg off by direction", True, (155, 180))):
            fr, trk, rows, truth = scene_release(v_after=v_after)
            csv_path = Path(td) / "x_layers.csv"
            write_layers_csv(csv_path, rows)
            scene = camera.read_scene(csv_path)
            f = camera.measure(fr, trk, fov=fov, scene=scene, after=31)
            r = f.fields["released"]
            b = f.fields["scene"]["before"]
            ok = r is not None and b is not None
            check(ok, f"{label}: measured", "" if ok else f"needs {f.needs}, no power {f.no_power}")
            if not ok:
                continue
            v_before = math.hypot(1.0, 0.5) * FPS
            check(abs(b["v_px_per_s"] - v_before) < 0.05 * v_before and b["frames"] == [1, 31],
                  "the camera's rate before: the scene's drift over the held frames",
                  f"{b['v_px_per_s']:.1f} +- {b['err_px_per_s']:.1f} px/s over {b['frames']} (truth {v_before:.1f})")
            check(r["within_camera_rate"] == want_within, f"the verdict: {'within' if want_within else 'faster'}",
                  f"z {r['z']:+.1f}, the fastest {r['fastest']['deg_per_s']:.3f} against {r['los_rate_deg_s']:.3f} deg/s, "
                  f"the first stretch after {r['first']['frames']} z {r['first']['z']:+.1f}")
            off = r["fastest"]["direction_off_deg"]
            check(off is not None and want_off[0] <= off <= want_off[1], "the direction against the release's",
                  f"{off:.0f} deg off" if off is not None else "none")
            check(r["scale_err"] == 0.0 and r["against"] == "the ground" and "against the ground" in r["said"],
                  "the scale cancels, and it says against what")
            # the track against the ground is the truth
            g = [(n, x, y) for n, (x, y) in sorted(trk.items())]
            rel, on, off_path = camera.relative_to_scene(trk, scene, 31)
            d = [math.hypot(rel[n][0] - truth[n][0], rel[n][1] - truth[n][1]) for n in rel]
            # the chain smooths a step in the scene's velocity over its k frames (`slew.kernel`): a quarter step at k 2
            check(max(d) < 0.3 and off_path == 0, "the track relative to the scene is the object's path against the ground "
                  "(within the chain's smoothing at the release)", f"largest difference {max(d):.3f} px, {len(rel)} frames on stretch {on}")
        # a track with no --after: the null is asked for the release's frame
        fr, trk, rows, _ = scene_release()
        write_layers_csv(Path(td) / "y_layers.csv", rows)
        f = camera.measure(fr, trk, fov=fov, scene=camera.read_scene(Path(td) / "y_layers.csv"))
        check(f.fields["released"] is None and any("--after" in x for x in f.needs),
              "with no --after the null needs the release's frame", f"{f.needs}")
        # pixel aspect: the same scene drawn 4/3 wide reads the same rate in square px
        fr, trk, rows, _ = scene_release()
        wide = {n: (x * 4 / 3, y) for n, (x, y) in trk.items()}
        rows43 = [(n, dx * 4 / 3, dy) for n, dx, dy in rows]
        write_layers_csv(Path(td) / "z_layers.csv", rows43)
        f43 = camera.measure(fr, wide, fov=fov, scene=camera.read_scene(Path(td) / "z_layers.csv"), after=31, pixel_aspect=4 / 3)
        b = f43.fields["scene"]["before"]
        check(b and abs(b["v_px_per_s"] - math.hypot(1.0, 0.5) * FPS) < 1.0 and f43.fields["pixel_aspect"] == 4 / 3,
              "--pixel-aspect 4/3: the rates in square pixels", f"{b['v_px_per_s']:.1f} px/s" if b else "none")


def fields_scene(n_frames=60, changes=((21, 2.0), (41, 0.35 / 1.5)), real=True, centre=(176.0, 120.0),
                 start=(172.0, 120.0), v=(-0.5, 0.0), sx=3.0, sy=0.8, blur=1.7, seed=5, noise=2.0):
    """An object drifting at v px/frame in the first field's pixels, drawn through a fixed blur (sigma `blur`, 4 px at
    half height, a VCD copy's); from each change's frame the picture is magnified by its ratio about `centre` (FLIR1:
    NAR x1 -> NAR x2 -> MFOV x2), unless not `real` (the display says so, the picture does not)."""
    rng = np.random.default_rng(seed)
    frames, truth = {}, {}
    c = np.array(centre)
    for n in range(1, n_frames + 1):
        z = float(np.prod([r for at, r in changes if n >= at])) if real else 1.0
        q = c + z * (np.array(start) + (n - 1) * np.array(v) - c)
        frames[n] = 30.0 + blob(q[0], q[1], math.hypot(sx * z, blur), math.hypot(sy * z, blur)) \
            + rng.normal(0, noise, (H, W))
        truth[n] = (float(q[0]), float(q[1]))
    return Frames(frames), truth


def test_fields():
    """`camera --fields` (2026-10-20): FLIR1's zoom readout said 2.0 while the pod went from NAR x2 (0.35 deg) to MFOV x2
    (1.5 deg), and the object, 15 px long before, was at the copy's blur after, so its size could not show it."""
    print("\nthe fields the display gives: a zoom, then a change of field the object cannot show")
    fr, truth = fields_scene()
    trk = track_of(fr, truth)
    fields = [(1, 20, 0.7), (21, 40, 0.35), (41, 60, 1.5)]
    f = camera.measure(fr, trk, fields=fields, fov_px=244)
    st = [x for x in f.fields["zoom_steps"] if x["ratio_from"] == "field"]
    check(len(st) == 2 and [x["frame"] for x in st] == [21, 41], "two changes of field, at the frames given",
          f"{[(x['frame'], round(x['ratio'], 3)) for x in st]}")
    if len(st) != 2:
        return
    check(st[0]["size_check"] == "confirms", "the zoom: the object's size confirms it", st[0]["size_why"])
    check(st[1]["size_check"] == "no power" and "blur" in st[1]["size_why"],
          "the change of field: no power, the object at the blur after it", st[1]["size_why"])
    k = f.fields["k_px_per_deg"]
    check(abs(k / (244 / 0.7) - 1) < 0.01, "the angular scale is the first field's", f"{k:.1f} px/deg")
    seg = f.fields["stretches"]
    v0 = 0.5 * FPS
    check(seg and all(abs(abs(x["v_px_per_s"]) / v0 - 1) < 0.15 for x in seg if x["n"] >= 8),
          "taken back to the first field's pixels, one rate through both changes",
          ", ".join(f"{x['frames']} {x['v_px_per_s']:.1f}" for x in seg) + f" against {v0:.1f} px/s")
    check(any("0.35 -> 1.5 deg" in e["what"] for e in f.fields["events"]), "each change is a camera event")
    check("fields" in f.result and any("cannot check the change" in x for x in f.notes),
          "the report says where the object cannot check the display")
    # the display says x2 at 21 and the picture does not change: a resolved object holds its size
    fr, truth = fields_scene(changes=((21, 2.0),), real=False)
    f = camera.measure(fr, track_of(fr, truth), fields=[(1, 20, 0.7), (21, 60, 0.35)], fov_px=244)
    st = [x for x in f.fields["zoom_steps"] if x["ratio_from"] == "field"]
    check(len(st) == 1 and st[0]["size_check"] == "contradicts", "a x2 the picture did not make: contradicted",
          st and st[0]["size_why"])
    # a change across frames where the object is not tracked is checked as one, from the frames either side
    fr, truth = fields_scene(changes=((21, 2.0), (31, 0.5)))
    trk = {n: xy for n, xy in track_of(fr, truth).items() if not 21 <= n <= 30}
    f = camera.measure(fr, trk, fields=[(1, 20, 0.7), (21, 30, 0.35), (31, 60, 0.7)], fov_px=244)
    st = [x for x in f.fields["zoom_steps"] if x["ratio_from"] == "field"]
    check(len(st) == 2 and all(x["checked_with"] == [21, 31] for x in st) and st[0]["size_check"] == "confirms",
          "two changes with no tracked frame between: checked as one (x1), and confirmed",
          st and st[0]["size_why"])


def test_zoom_from_the_picture():
    """`camera` reads `mcdonald zoom` (2026-10-27): a step the picture's scale measured is taken out of the track at its
    ratio and checked on the object's size; a burst of blank frames with no measured step is the camera's event."""
    print("\nthe picture's own zoom steps (`mcdonald zoom`) inside the track")
    fr, truth = zoom_scene(n_frames=40, at=21, sx=4.0, sy=1.6)
    trk = track_of(fr, truth)
    zf = dict(bursts=[dict(frames=[21, 21], kind="picture", verdict="step", s=2.0, zncc=0.7, prominence=20.0,
                           centre=[170.0, 118.0]),
                      dict(frames=[33, 34], kind="blank", verdict="unknown", s=None)])
    f = camera.measure(fr, {n: xy for n, xy in trk.items() if not 33 <= n <= 34}, zoom=zf)
    st = [x for x in f.fields["zoom_steps"] if x["ratio_from"] == "imagery"]
    check(len(st) == 1 and st[0]["frame"] == 21 and st[0]["ratio"] == 2.0 and st[0]["applied"],
          "one step, at the frame the picture stepped on, at the imagery's x2", f"{[(x['frame'], x['ratio']) for x in st]}")
    if not st:
        return
    check(st[0]["size_check"] == "confirms", "the object's size confirms it", st[0]["size_why"])
    check(not [x for x in f.fields["zoom_steps"] if x["ratio_from"] == "size"],
          "the object's own size step there is the same step, not a second one")
    seg = f.fields["stretches"]
    check(seg and all(abs(abs(x["v_px_per_s"]) / (1.5 * FPS) - 1) < 0.1 for x in seg if x["n"] >= 8),
          "taken back to one scale, one rate through it",
          ", ".join(f"{x['frames']} {x['v_px_per_s']:.1f}" for x in seg) + f" against {1.5 * FPS:.1f} px/s")
    ev = [e for e in f.fields["events"] if e["what"].startswith("blank frames 33-34")]
    check(len(ev) == 1 and ev[0]["frame"] == 35 and "not measured" in ev[0]["what"],
          "the unknown burst is the camera's event, at the first frame after it", f"{ev}")
    said = "\n".join(camera.said(f.fields))
    check("measured from the picture" in said and "blank frames 33-34" in said, "and the report says both")
    # with the display's fields given, they set the scale and the imagery's steps are not taken a second time
    f = camera.measure(fr, trk, zoom=zf, fields=[(1, 20, 0.7), (21, 40, 0.35)], fov_px=244)
    check([x["ratio_from"] for x in f.fields["zoom_steps"]] == ["field"], "with --fields: the display's change alone",
          f"{[(x['frame'], x['ratio_from']) for x in f.fields['zoom_steps']]}")


def test_run_fields():
    """`run --fields` and `--fov-px` (2026-10-20, night): the display's fields reach the camera stage from a case as
    `camera --fields` takes them, and the scale stage's k is over the box the field spans, at the track's first field.
    A field of view given afterwards (`report CASE --fov`, `stages.add_known`) moves the camera stage's degrees too:
    before, it worked out the scale and kinematics again and left the camera's rates in the old scale (or in none)."""
    print("\nthe fields from a case: run --fields and --fov-px, and a field of view given afterwards")
    import csv
    from mcdonald import stages
    from mcdonald.report import Case
    fr, truth = fields_scene()
    trk = track_of(fr, truth)
    given = "1-20:0.7,21-40:0.35,41-60:1.5"
    only = ["ingest", "track", "scale", "kinematics", "camera", "report"]
    quiet = lambda *a: None
    with tempfile.TemporaryDirectory() as td:
        mkv, tcsv = f"{td}/fields.mkv", f"{td}/fields_track.csv"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r",
                        "30000/1001", "-i", "-", "-c:v", "ffv1", "-pix_fmt", "gray", mkv],
                       input=np.stack([np.clip(fr.grey(n), 0, 255).astype(np.uint8) for n in sorted(truth)]).tobytes(),
                       check=True)
        with open(tcsv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "x", "y"])
            w.writerows([n, f"{x:.3f}", f"{y:.3f}"] for n, (x, y) in sorted(trk.items()))
        case, clip, _ = stages.run_case(mkv, track=tcsv, workdir=f"{td}/frames", out=f"{td}/with", only=only,
                                        fields=given, fov_px=244.0, say=quiet)
        cam, sc = case.stages["camera"]["fields"], case.stages["scale"]["fields"]
        st = [x for x in cam["zoom_steps"] if x["ratio_from"] == "field"]
        check([x["frame"] for x in st] == [21, 41] and cam["fields_given"] == [[1, 20, 0.7], [21, 40, 0.35], [41, 60, 1.5]],
              "the camera stage takes the two changes from the case's --fields", f"{[(x['frame'], x['size_check']) for x in st]}")
        k0 = 244 / 0.7
        check(cam["k_px_per_deg"] and abs(cam["k_px_per_deg"] / k0 - 1) < 0.01
              and abs(sc["k_px_per_rad"] * math.pi / 180 / k0 - 1) < 0.01 and sc["fov_px"] == 244.0
              and "track's first frame" in sc["fov_from"],
              "the camera's k and the scale stage's are the first field's over the 244 px given",
              f"{cam['k_px_per_deg']:.1f} and {sc['k_px_per_rad'] * math.pi / 180:.1f} px/deg")
        bare = stages.scale(clip, fov_px=244.0).fields                 # the box known, the field not: the ladder spans the box
        check(bare.get("fov_px") == 244.0 and bare["k_px_per_rad"] is None
              and abs(bare["k_if_the_fov_were"]["0.7 deg"] - 122.0 / math.tan(math.radians(0.35))) < 1e-6,
              "with --fov-px and no field, the scale stage keeps the box, and its ladder (and the figure's lines) span it",
              f"{bare['k_if_the_fov_were']['0.7 deg']:.0f} px/rad at 0.7 deg")
        known = case.stages["ingest"]["fields"]["known"]
        run = next(c for c in case.commands if c.startswith("mcdonald run "))
        cmd = next(c for c in case.commands if c.startswith("mcdonald camera "))
        check(known.get("fields") == given and known.get("fov_px") == 244.0 and stages.known_of(case) == known
              and f"--fields {given}" in run and "--fov-px 244" in run and f"--fields {given}" in cmd,
              "the case keeps them, and its commands say them", run[-80:])
        js = next(Path(td, "with").rglob("*_case.json"))
        deg = [s["deg_per_s"] for s in cam["stretches"]]
        _, _ = stages.add_known(js, workdir=f"{td}/frames", fov_px=200.0)
        again = Case.load(js).stages
        now = [s["deg_per_s"] for s in again["camera"]["fields"]["stretches"]]
        check(abs(again["camera"]["fields"]["k_px_per_deg"] / (200 / 0.7) - 1) < 0.01
              and all(abs(b / a - 244 / 200) < 1e-6 for a, b in zip(deg, now))
              and abs(again["scale"]["fields"]["k_px_per_rad"] * math.pi / 180 / (200 / 0.7) - 1) < 0.01,
              "--fov-px given afterwards: the scale's k and the camera's degrees move together",
              f"{deg[0]:.4f} -> {now[0]:.4f} deg/s")
        try:
            stages.add_known(js, workdir=f"{td}/frames", fov=3.0)
            check(False, "a field of view given to a case with --fields is refused")
        except ValueError as e:
            check("leave out --fov" in str(e), "a field of view given to a case with --fields is refused", str(e)[:60])
        # a case measured without a field of view: the camera stage has no degrees, and gets them when one is given
        case, _, _ = stages.run_case(mkv, track=tcsv, workdir=f"{td}/frames", out=f"{td}/without", only=only, say=quiet)
        check(case.stages["camera"]["fields"]["k_px_per_deg"] is None
              and not any("deg_per_s" in s for s in case.stages["camera"]["fields"]["stretches"]),
              "without a field of view the camera stage's rates are in pixels only")
        js = next(Path(td, "without").rglob("*_case.json"))
        stages.add_known(js, workdir=f"{td}/frames", fov=0.7, fov_px=244.0)
        cam = Case.load(js).stages["camera"]["fields"]
        check(cam["k_px_per_deg"] and abs(cam["k_px_per_deg"] / k0 - 1) < 0.01 and "ASSUMED" in cam["k_from"]
              and all(abs(s["deg_per_s"] * cam["k_px_per_deg"] - s["v_px_per_s"]) < 1e-9 for s in cam["stretches"]),
              "given afterwards, the camera stage's rates get their degrees", cam["k_from"] or "")
    for bad, why in (("1-20:0.7,15-40:0.35", "overlap"), ("1-20", "FIRST-LAST:DEG"), ("1-20:0", "more than 0")):
        try:
            stages.check_known(fields=bad)
            check(False, f"--fields {bad} is refused")
        except ValueError as e:
            check(why in str(e), f"--fields {bad} is refused, saying why", str(e)[:70])
    try:
        stages.check_known(fields=given, fov=0.7)
        check(False, "--fields with --fov is refused")
    except ValueError as e:
        check("leave out --fov" in str(e), "--fields with --fov is refused, as `camera` refuses it", str(e)[:60])


def test_run_lens():
    """The lens's radial term through a whole case (2026-10-30): `run --lens-k1` keeps it, says it in its commands and in the
    report's variables, and given afterwards (`report CASE --lens-k1`, `add_known`) gives the numbers `run` gives; `--forget
    lens-k1` takes it away again."""
    print("\nthe lens through a case: run --lens-k1, given afterwards, and forgotten")
    import csv
    from mcdonald import stages
    from mcdonald.report import Case
    fr, truth = fields_scene(changes=(), v=(-2.5, 0.8), start=(300.0, 40.0))
    trk = track_of(fr, truth)
    only = ["ingest", "track", "scale", "kinematics", "report"]
    quiet = lambda *a: None
    with tempfile.TemporaryDirectory() as td:
        mkv, tcsv = f"{td}/lens.mkv", f"{td}/lens_track.csv"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r",
                        "30000/1001", "-i", "-", "-c:v", "ffv1", "-pix_fmt", "gray", mkv],
                       input=np.stack([np.clip(fr.grey(n), 0, 255).astype(np.uint8) for n in sorted(truth)]).tobytes(),
                       check=True)
        with open(tcsv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "x", "y"])
            w.writerows([n, f"{x:.3f}", f"{y:.3f}"] for n, (x, y) in sorted(trk.items()))
        case, clip, _ = stages.run_case(mkv, track=tcsv, workdir=f"{td}/frames", out=f"{td}/with", only=only, fov=60.0,
                                        lens_k1=-0.3, say=quiet)
        sc, kf = case.stages["scale"]["fields"], case.stages["kinematics"]["fields"]
        f = (W / 2.0) / (math.tan(math.radians(30.0)) * (1.0 - 0.3 * math.tan(math.radians(30.0)) ** 2))
        run = next(c for c in case.commands if c.startswith("mcdonald run "))
        check(sc["lens"]["k1"] == -0.3 and abs(sc["lens"]["f_px"] / f - 1) < 1e-9 and sc["k_px_per_rad"] != sc["lens"]["f_px"]
              and kf["projective"]["lens"]["k1"] == -0.3 and "through a lens of k1 -0.3" in sc["k_from"] and "ASSUMED" in sc["k_from"],
              "the scale stage reads the lens: f through it at the axis, k its own along the track, still an assumption",
              sc["k_from"])
        md = Path(next(Path(td, "with").rglob("*_case.md"))).read_text(encoding="utf-8")
        check(case.stages["ingest"]["fields"]["known"].get("lens_k1") == -0.3 and stages.known_of(case).get("lens_k1") == -0.3
              and "--lens-k1 -0.3" in run and "the lens's radial term" in md and "drawn back through the lens first (k1 -0.3" in md,
              "the case keeps it, its command says it, and the report names it", run[-60:])
        case, _, _ = stages.run_case(mkv, track=tcsv, workdir=f"{td}/frames", out=f"{td}/without", only=only, fov=60.0, say=quiet)
        check("lens" not in case.stages["scale"]["fields"] and "lens" not in case.stages["kinematics"]["fields"]["projective"],
              "without it, nothing of it is in the case")
        js = next(Path(td, "without").rglob("*_case.json"))
        k0 = case.stages["scale"]["fields"]["k_px_per_rad"]
        stages.add_known(js, workdir=f"{td}/frames", lens_k1=-0.3)
        got = Case.load(js).stages
        check(all(abs(got["scale"]["fields"][n] - sc[n]) < 1e-9 for n in ("k_px_per_rad",)) and got["scale"]["fields"]["lens"] == sc["lens"]
              and {a: b for a, b in got["kinematics"]["fields"]["projective"].items() if a != "t_z_band"}
              == {a: b for a, b in kf["projective"].items() if a != "t_z_band"},
              "given afterwards, the numbers `run` gives when it is told from the start")
        stages.add_known(js, workdir=f"{td}/frames", lens_k1=None)
        got = Case.load(js).stages
        check(got["scale"]["fields"]["k_px_per_rad"] == k0 and "lens" not in got["scale"]["fields"]
              and "lens_k1" not in got["ingest"]["fields"]["known"], "and forgotten, the pinhole's again", f"k {k0:.1f} px/rad")


def readout_scene(values, fps=FPS, seed=3, dither=()):
    """A box with a number drawn in it: values[n] on frame n, and on the frames in `dither` the next value
    instead every other frame. Returns a Frames of a 40 x 24 picture."""
    from PIL import Image, ImageDraw
    from mcdonald.figures import pil_font
    rng = np.random.default_rng(seed)
    f = pil_font(14, bold=True)
    frames = {}
    for n, v in values.items():
        shown = v + (1 if (n in dither and n % 2) else 0)
        im = Image.new("L", (40, 24), 20)
        ImageDraw.Draw(im).text((8, 3), f"{shown:g}", fill=200, font=f)
        frames[n] = np.asarray(im, float) + rng.normal(0, 8, (24, 40))
    return Frames(frames, fps)


def test_readout_ticks():
    print("\na readout's ticks, to the frame")
    edges = [1, 61, 121, 181, 241]               # value 3 from frame 1, 4 from 61, 5 from 121, 6 from 181, to 300
    vals = {n: 3 + sum(n >= e for e in edges[1:]) for n in range(1, 301)}
    clip = readout_scene(vals, dither=set(range(177, 186)))
    stretches = [(5, 55, 3.0), (65, 115, 4.0), (125, 170, 5.0), (190, 235, 6.0), (245, 300, 7.0)]
    tk = readout.ticks(clip, (0, 0, 40, 24), stretches)
    got = [t["tick_frame"] for t in tk]
    check(all(abs(g - (e - 0.5)) <= 1.0 for g, e in zip(got[:2], edges[1:3])), "clean ticks to a frame",
          f"{got[:2]} against {[e - 0.5 for e in edges[1:3]]}")
    check(abs(got[2] - 180.5) <= 4 and tk[2]["dither_frames"] >= 5, "the dithered tick in the dither, its dither counted",
          f"{got[2]:.1f}, dither {tk[2]['dither_frames']}")
    r = readout.rate(tk, FPS, last_frame=330)
    want = 1.0 / (60 / FPS)
    check(r["rate_per_s"] is not None and abs(r["rate_per_s"] / want - 1) < 0.03, "the rate within 3 %",
          f"{r['rate_per_s']:.4f} against {want:.4f}")
    check(r["holds_to_end"] is False, "the readout ticks again before the end: its hold is not to the end")
    r = readout.rate(tk, FPS, last_frame=280)
    check(r["holds_to_end"] is True, "cut off before the next tick was due: holding still cannot say the camera stopped",
          f"next due at {r['next_tick_due_frame']:.0f}")
    back = readout.rate([dict(t, **{"from": t["to"], "to": t["from"]}) if i == 1 else t for i, t in enumerate(tk)], FPS)
    check(back["ticks_used"] < len(tk), "a run that goes back is not fitted through", f"{back['ticks_used']} of {len(tk)}")
    check(readout.parse_values("1-56:4, 61-115:3") == [(1, 56, 4.0), (61, 115, 3.0)], "values as typed")


def test_held():
    print("\na track held at the boresight")
    rng = np.random.default_rng(5)
    trk = {n: (177.3 + rng.normal(0, 0.45), 118.0 + rng.normal(0, 0.45)) for n in range(1, 120)}
    f = kin.fit_v_px(trk, FPS)
    check(f["held"] and f["uniform"], "held, and a rate of about zero describes it",
          f"span {f['span_px']:.1f} px, residual {f['resid_rms']:.2f}, noise {f['noise_px']:.2f}")
    trk = {n: (100 + 0.5 * n + 0.02 * n * n, 120.0 + rng.normal(0, 0.3)) for n in range(1, 60)}
    f = kin.fit_v_px(trk, FPS)
    check(not f["held"] and not f["uniform"], "a curving transit is neither", f"span {f['span_px']:.0f} px")
    trk = {n: (318.10 + 0.01 * (n % 2), 163.20 - 0.01 * (n % 3 == 0)) for n in range(110, 597)}
    f = kin.fit_v_px(trk, FPS)
    check(f["held"] and f["uniform"], "a track written to 0.01 px that never moves is held (the Yemen object on its "
          "reticle, 2026-10-29: it had no noise to measure and was called not uniform)",
          f"span {f['span_px']:.2f} px, residual {f['resid_rms']:.3f}, noise {f['noise_px']}")


SEG = {"a": (0, 0, 1, 0), "b": (1, 0, 1, 1), "c": (1, 1, 1, 2), "d": (0, 2, 1, 2), "e": (0, 1, 0, 2), "f": (0, 0, 0, 1),
       "g": (0, 1, 1, 1)}
DIGIT = {0: "abcdef", 1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc", 5: "afgcd", 6: "afgedc", 7: "abc", 8: "abcdefg", 9: "abcdfg"}
LETTER = {"A": "abcefg", "C": "adef", "E": "adefg", "F": "aefg", "H": "bcefg", "L": "def", "P": "abefg"}


def digits(text, x0, y0, w=4, h=4, gap=3):
    """A mask of seven-segment digits (and the letters of LETTER) drawn one pixel wide, each w x 2h, `gap` between them."""
    m = np.zeros((H, W), bool)
    for k, ch in enumerate(text):
        for s in LETTER.get(ch) or DIGIT[int(ch)]:
            a, b, c, d = SEG[s]
            xa, xb = sorted((x0 + k * (w + gap) + a * w, x0 + k * (w + gap) + c * w))
            ya, yb = sorted((y0 + b * h, y0 + d * h))
            m[ya:yb + 1, xa:xb + 1] = True
    return m


def overlay_scene(n_frames=180, seed=11):
    """FLIR1's kinds of events, drawn at 352 x 240 on a dark sky (40 DN) with white symbology (200): a two-digit readout
    that ticks 13 -> 14 at frame 31 and 14 -> 15 at 71, then dithers between 15 and 16 over 110-116 and settles on 16; a
    clock whose last digit ticks every 30 frames (16, 46, 76, ...); a gate's two bars beside the object that vanish at frame 91; the
    picture's level stepping from 40 to 70 at 130 (a gain step); frames 150-152 held on 149; and a crosshair that never
    moves. Returns (a clip of them, the object's track)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[:H, :W]
    cross = ((np.abs(yy - 200) <= 0) & (np.abs(xx - 60) <= 14)) | ((np.abs(xx - 60) <= 0) & (np.abs(yy - 200) <= 14))
    frames, track = {}, {}
    for n in range(1, n_frames + 1):
        if 150 <= n <= 152:
            frames[n] = frames[149]
            track[n] = track[149]
            continue
        x, y = 176.0 + 0.1 * n, 120.0
        bg = 40.0 if n < 130 else 70.0
        f = bg + rng.normal(0, 3.0, (H, W)) + blob(x, y, 2.0, 2.0, amp=90.0)
        value = 13 if n < 31 else 14 if n < 71 else 15 if n < 110 else (15 + (n % 2) if n <= 116 else 16)
        ov = cross | digits(f"{value:02d}", 160, 20) | digits(f"{(n + 14) // 30 % 10}0", 250, 200)
        if n < 91:
            ov |= ((xx == int(round(x - 9))) | (xx == int(round(x + 9)))) & (np.abs(yy - y) <= 8)
        f[ov] = 200.0
        frames[n] = f
        track[n] = (x, y)

    class Clip(Frames):
        def frames(self):
            return range(self.n0, self.n1 + 1)

        def rgb(self, n):
            return np.repeat(self.grey(n)[:, :, None], 3, 2).astype(np.float32)
    return Clip(frames), track


def test_overlay_events():
    """`mcdonald events` (2026-10-20): the overlay's own events found from its pixels, which `camera --events` was given
    by hand. Each kind drawn where it is known."""
    print("\nthe overlay's own events, found")
    from mcdonald import events
    clip, track = overlay_scene()
    f = events.find(clip, track, size=4.0).fields
    near = lambda frames, at, tol=2: any(abs(x - at) <= tol for x in frames)
    boxes = f["boxes"]
    read = [b for b in boxes if b["box"][1] <= 20 <= b["box"][3] and b["box"][0] <= 160 <= b["box"][2]]
    clock = [b for b in boxes if b["box"][1] <= 200 <= b["box"][3] and b["box"][0] <= 252 <= b["box"][2]]
    check(len(read) == 1 and len(clock) == 1, "the readout and the clock are found as boxes of text, the crosshair is not",
          f"{[b['name'] for b in boxes]}")
    if read:
        tk = [t["frame"] for t in read[0]["ticks"] if not t["with_picture"]]
        check(near(tk, 31) and near(tk, 71) and near(tk, 113, 5), "the readout's ticks at 31 and 71, and its dither as one",
              f"{tk}")
        d = [t for t in read[0]["ticks"] if 105 <= t["frame"] <= 120]
        check(len(d) == 1 and d[0]["dither_frames"] >= 4, "the dither over 110-116 is one tick, with its frames counted",
              f"{[(t['frame'], t['dither_frames']) for t in d]}")
    if clock:
        ck = clock[0]["clock"]
        check(ck is not None and abs(ck["period_frames"] - 30.0) < 0.5 and not ck["early_late"],
              "the clock is a clock, ticking every 30 frames, none early or late",
              f"{ck and round(ck['period_frames'], 2)}")
    gate = [g["frame"] for g in f["gate"] if "vanishes" in g["what"]]
    check(near(gate, 91), "the gate round the object vanishes at 91", f"{[(g['frame'], g['what']) for g in f['gate']]}")
    check(near([s["frame"] for s in f["picture"] if s["what_key"] == "level"], 130),
          "the picture's level steps at 130", f"{[(s['frame'], s['what']) for s in f['picture']]}")
    check(any(a <= 150 and b >= 152 for a, b in f["held"]), "frames 150-152 held", f"{f['held']}")
    ev = [e[0] for e in events.as_camera_events(f)]
    check(near(ev, 31) and not near(ev, 46, 1) and not near(ev, 76, 1),
          "camera's events: the readout's ticks, the gate's and the picture's, and not the clock's", f"{ev}")


def border_scene(n_frames=120, seed=21):
    """A display's black surround with its border drawn bright round the picture (52-296 by 14-229, as FLIR1's), a
    two-digit readout drawn right under the top edge (37 -> 38 at frame 61), and in the picture's lower half a textured
    scene drifting a pixel a frame with a black redaction box on it. Returns a clip of it."""
    rng = np.random.default_rng(seed)
    from scipy import ndimage
    tex = ndimage.gaussian_filter(rng.normal(0, 1, (120, W + n_frames)), 2.0) * 120
    frames = {}
    for n in range(1, n_frames + 1):
        f = np.zeros((H, W))
        f[14:229, 52:296] = 45.0 + rng.normal(0, 3.0, (215, 244))
        f[110:229, 52:296] += tex[:119, n:n + 244]
        f[14, 52:296] = f[228, 52:296] = 150.0
        f[14:229, 52] = f[14:229, 295] = 150.0
        f[digits("37" if n < 61 else "38", 150, 17)] = 200.0
        f[150:180, 150:210] = 0.0
        frames[n] = np.clip(f, 0, 255)

    class Clip(Frames):
        def frames(self):
            return range(self.n0, self.n1 + 1)

        def rgb(self, n):
            return np.repeat(self.grey(n)[:, :, None], 3, 2).astype(np.float32)
    return Clip(frames)


def test_text_on_a_border():
    """Text drawn against a display's black border (2026-10-20, night): `static_masks`' blocks grow the dark by 8 px
    against a redaction's codec ringing, and took in FLIR1's field of view, `NAR`, under the picture's top edge, and all
    of GIMBAL's top line on a sky black above the clouds, its azimuth among it. `events` now looks for text everywhere
    but the dark itself and a ring round it, with the border's lines taken out; a redaction box on a moving scene still
    makes no box of text."""
    print("\ntext against a black border, and a redaction box on a moving scene")
    from mcdonald import events, forensics as vf
    clip = border_scene()
    masks = vf.static_masks(clip)
    on = vf.strokes(clip.grey(30), 1, H) > 40
    read = on[16:27, 148:166]
    check(read.any() and masks["blocks"][16:27, 148:166][read].mean() > 0.5,
          "the blocks the masks make take in most of the readout under the top edge",
          f"{masks['blocks'][16:27, 148:166][read].mean():.2f} of its strokes")
    f = events.find(clip, masks=masks).fields
    rd = [b for b in f["boxes"] if b["box"][0] <= 155 <= b["box"][2] and b["box"][1] <= 20 <= b["box"][3]]
    check(len(rd) == 1, "events finds the readout as a box of text all the same", f"{[b['box'] for b in f['boxes']]}")
    if rd:
        tk = [t["frame"] for t in rd[0]["ticks"]]
        check(any(abs(t - 60.5) <= 1 for t in tk), "and times its 37 -> 38 at frame 61", f"{tk}")
    red = [b for b in f["boxes"] if b["box"][1] < 185 and b["box"][3] > 145 and b["box"][0] < 215 and b["box"][2] > 145]
    check(not red, "no box of text along the redaction box's edges", f"{[b['box'] for b in red]}")
    rules = [b for b in f["boxes"] if b["box"][3] - b["box"][1] < 30 and b["box"][2] - b["box"][0] > 200]
    check(not rules, "the border's lines are no box of text", f"{[b['box'] for b in rules]}")


def atflir_scene(n_frames=160, seed=12, fov=False):
    """An ATFLIR display drawn at FLIR1's size: a black surround, the picture at 52-296 by 14-229 (a noisy sky), and
    white text at the fields' places -- the azimuth reading 4, 5, 6, 7 (stepping at frames 41, 81, 121), the
    elevation 5 and the zoom 10. Returns a clip of it.

    With `fov`, the field of view's mnemonic is drawn in its row under the picture's top edge -- `111` standing for
    NAR on frames 1-60 and 101-160, `2222` for MFOV on 61-100 -- and the zoom steps to `20` from frame 91: the
    picture's field is then 0.7 deg to 60, 3 to 90, 1.5 to 100 and 0.35 after."""
    rng = np.random.default_rng(seed)
    frames = {}
    for n in range(1, n_frames + 1):
        f = np.zeros((H, W))
        f[14:229, 52:296] = 45.0 + rng.normal(0, 3.0, (215, 244))
        az = 4 + (n - 1) // 40
        f[digits(f"0{az}", 165, 24)] = 190.0                 # under the field of view's and the camera's row
        f[digits("05", 70, 110)] = 190.0
        f[digits("20" if fov and n >= 91 else "10", 88, 24)] = 190.0
        if fov:
            f[digits("2222" if 61 <= n <= 100 else "111", 82, 16, w=3, h=2)] = 190.0     # rows 16-20, above the zoom's
        frames[n] = f

    class Clip(Frames):
        info = {"stream": {"sample_aspect_ratio": "200:219"}}      # FLIR1's VCD pixels, a little taller than wide

        def frames(self):
            return range(self.n0, self.n1 + 1)

        def rgb(self, n):
            return np.repeat(self.grey(n)[:, :, None], 3, 2).astype(np.float32)
    return Clip(frames)


def test_atflir():
    """`symbology --method atflir` (2026-10-20): the picture's box, the fields at their places, the azimuth's changes
    timed, and with its looks read, the slew rate its ticks make (1 deg every 40 frames: 0.75 deg/s at 30)."""
    print("\nthe ATFLIR's fields of text")
    from mcdonald import atflir
    clip = atflir_scene()
    box = atflir.picture_box(clip)
    check(box is not None and all(abs(a - b) <= 2 for a, b in zip(box, (52, 14, 296, 229))),
          "the picture's box, inside the black surround", f"{box}")
    f = atflir.measure(clip)
    fl = f.fields["fields"]
    check({"az", "el", "zoom"} <= set(fl) and "fov" not in fl and "mode" not in fl,
          "the azimuth, elevation and zoom placed; the empty fields left out", f"{sorted(fl)}")
    if "az" in fl:
        ch = [c["frame"] for c in fl["az"]["changes"]]
        check(fl["az"]["looks"] == 4 and all(any(abs(c - t) <= 1 for c in ch) for t in (40.5, 80.5, 120.5)),
              "the azimuth's four looks and its three changes, to the frame", f"{fl['az']['looks']} looks, {ch}")
        check(fl["el"]["looks"] == 1 and fl["zoom"]["looks"] == 1, "the elevation and the zoom hold one look each")
        r = atflir.measure(clip, read=atflir.parse_read("az:A=4,B=5,C=6,D=7")).fields["fields"]["az"].get("rate")
        check(r is not None and abs(r["rate_per_s"] - 0.75) < 0.03 and r["ticks_used"] == 3,
              "read, its ticks give the slew: 0.75 deg/s", f"{r and round(r['rate_per_s'], 3)}")
    # the field of view's mnemonic, and the picture's field once it and the zoom are read
    clip = atflir_scene(fov=True)
    f = atflir.measure(clip)
    fl = f.fields["fields"]
    if not check("fov" in fl, "the field of view's mnemonic placed under the picture's top edge", f"{sorted(fl)}"):
        return
    ch = [c["frame"] for c in fl["fov"]["changes"]]
    check(fl["fov"]["looks"] == 2 and len(ch) == 2 and abs(ch[0] - 60.5) <= 1 and abs(ch[1] - 100.5) <= 1,
          "its two looks and its two changes, to the frame", f"{fl['fov']['looks']} looks, {ch}")
    check(any("field of view's mnemonic changes" in x for x in f.notes), "and the stage says a change of field is a "
          "change of scale")
    zch = [c["frame"] for c in fl["zoom"]["changes"]]
    check(len(zch) == 1 and abs(zch[0] - 90.5) <= 1, "the zoom's step, to the frame", f"{zch}")
    first = fl["fov"]["stretches"][0][2]
    other = next(L for a, b, L in fl["fov"]["stretches"] if L != first)
    zfirst = fl["zoom"]["stretches"][0][2]
    zother = next(L for a, b, L in fl["zoom"]["stretches"] if L != zfirst)
    read = atflir.parse_read(f"fov:{first}=NAR,{other}=mfov;zoom:{zfirst}=1,{zother}=2")
    check(read["fov"][other] == "MFOV" and read["zoom"][zother] == 2.0, "a mnemonic is read as a word, a zoom as a number")
    f = atflir.measure(clip, read=read)
    tl = [tuple(t) for t in f.fields["field_timeline"]]
    want = [(1, 60, 0.7), (61, 90, 3.0), (91, 100, 1.5), (101, 160, 0.35)]
    check(len(tl) == 4 and all(abs(a - c) <= 1 and abs(b - d) <= 1 and abs(x - y) < 1e-9
                               for (a, b, x), (c, d, y) in zip(tl, want)),
          "the picture's field, frame by frame: 0.7, 3, 1.5, 0.35 deg", f"{tl}")
    txt = f.result.get("the picture's field", "")
    check("--fields" in txt and atflir.fields_text(tl) in txt, "given in the form `camera --fields` takes", txt[:120])


def clock_scene(n_frames=330, seed=13):
    """A display with a clock (`41` and the seconds, from 35, ticking every 29.97 frames) at the bottom, and a two-digit
    readout stepping 37 -> 38 -> 39 at frames 101 and 201, all in the seven-segment digits `digits` draws, on a noisy
    sky. Returns a clip of it."""
    rng = np.random.default_rng(seed)
    frames = {}
    for n in range(1, n_frames + 1):
        f = np.zeros((H, W))
        f[14:229, 52:296] = 45.0 + rng.normal(0, 3.0, (215, 244))
        sec = 35 + int((n - 1) / FPS)
        f[digits(f"41{sec % 60:02d}", 230, 200)] = 190.0
        f[digits(str(37 + (n - 1) // 100), 165, 24)] = 190.0
        frames[n] = f

    class Clip(Frames):
        def frames(self):
            return range(self.n0, self.n1 + 1)
    return Clip(frames)


def test_glyphs():
    """`glyphs` (2026-10-20): the digits of a display's own font from its clock's last digit, once a person has read it
    on one frame; then a readout in the same font read glyph by glyph, as a suggestion."""
    print("\nthe clock's digits as templates, and a readout read with them")
    from mcdonald import glyphs
    clip = clock_scene()
    clock_box = (226, 196, 262, 212)
    tpl, info = glyphs.templates(clip, clock_box, 1, 5)
    check(tpl is not None and sorted(tpl) == list(range(10)), "ten digits from 11 s of the clock's last digit",
          f"{sorted(tpl or {})}; {info.get('why', '')}")
    if not tpl:
        return
    check(abs(info["clock"]["period_frames"] - FPS) < 0.3, "its second, from its ticks", f"{info['clock']['period_frames']:.2f}")
    ub = info["units_box"]
    check(ub[0] >= 230 + 3 * 7 - 2 and ub[2] <= 230 + 4 * 7 + 2, "the last digit's box, the clock's fourth glyph", f"{ub}")
    box = (160, 20, 186, 36)
    got = glyphs.suggest(clip, box, {"A": [(1, 100)], "B": [(101, 200)], "C": [(201, 330)]}, tpl)
    check([got[L]["text"] for L in "ABC"] == ["37", "38", "39"], "the readout's three looks read 37, 38, 39",
          f"{[got[L]['text'] for L in 'ABC']}")
    # an anchor read wrongly shifts every digit by the same amount: the readout's suggestions come out shifted too, which
    # a person reading the sheet sees at once
    tpl2, _ = glyphs.templates(clip, clock_box, 1, 6)
    got2 = glyphs.suggest(clip, box, {"A": [(1, 100)]}, tpl2)
    check(got2["A"]["text"] == "48", "a misread anchor (6 for 5) shifts the suggestions by one (48 for 37)",
          got2["A"]["text"])
    st = np.zeros((16, 26))
    st[2:12, 3:5] = 100.0                          # a bar no digit makes: suggested as `?`
    st[2:4, 3:20] = 100.0
    text, rows = glyphs.read(st, tpl)
    check("?" in text, "a glyph that matches no digit well is shown as ?", f"{text}")


def letters_scene(n_frames=330, seed=17):
    """The clock of `clock_scene`, and in the same font a static `HELP` at the top left, a `CAFE` drawn with no gap
    between its glyphs, and a readout with a side: 37L, 38L, then 39H from frame 201 (an azimuth's L or R)."""
    rng = np.random.default_rng(seed)
    frames = {}
    for n in range(1, n_frames + 1):
        f = np.zeros((H, W))
        f[14:229, 52:296] = 45.0 + rng.normal(0, 3.0, (215, 244))
        sec = 35 + int((n - 1) / FPS)
        f[digits(f"41{sec % 60:02d}", 230, 200)] = 190.0
        f[digits("HELP", 70, 24)] = 190.0
        f[digits("CAFE", 70, 60, gap=1)] = 190.0
        f[digits(f"{37 + (n - 1) // 100}{'L' if n <= 200 else 'H'}", 165, 24)] = 190.0
        frames[n] = f

    class Clip(Frames):
        def frames(self):
            return range(self.n0, self.n1 + 1)
    return Clip(frames)


def test_letters():
    """Letters from a display's text that does not change, read once by a person (2026-10-20, night): FLIR1's azimuth
    reads `8° L`, and its L and R are not among the clock's digits. A word whose glyphs the blur has joined is cut at the
    display's pitch. Letters are offered only where the grammar says a letter goes: allowed everywhere, FLIR1's `O`
    outscored the clock's own 0, 2, 3 and 6."""
    print("\nletters from fixed text, and a readout's side read with them")
    from mcdonald import glyphs
    clip = letters_scene()
    tpl, info = glyphs.templates(clip, (226, 196, 262, 212), 1, 5)
    if not check(tpl is not None and len(tpl) == 10, "the clock's ten digits, as before", f"{sorted(tpl or {})}"):
        return
    frames = list(range(1, 331))
    L, li = glyphs.letter_templates(clip, (66, 20, 100, 36), "HELP", frames, info["polarity"])
    check(L is not None and sorted(L) == ["E", "H", "L", "P"] and li["cut"] == "where the strokes part",
          "HELP's four glyphs, parted on their own, become four letters", f"{sorted(L or {})} {li.get('cut')}")
    J, ji = glyphs.letter_templates(clip, (66, 56, 94, 72), "CAFE", frames, info["polarity"])
    check(J is not None and sorted(J) == ["A", "C", "E", "F"] and "fixed pitch" in ji["cut"],
          "CAFE, its glyphs touching, cut at the pitch into four", f"{sorted(J or {})} {ji.get('cut')}")
    bad, why = glyphs.letter_templates(clip, (66, 20, 100, 36), "HELPHELPHELPHELPHELP", frames, info["polarity"])
    check(bad is None and "20 characters" in why["why"], "a text far longer than its box holds is refused, saying why",
          why.get("why", "")[:70])
    both = glyphs.with_letters(tpl, L, J)
    box = (160, 20, 196, 36)
    spans = {"A": [(1, 100)], "B": [(101, 200)], "C": [(201, 330)]}
    got = glyphs.suggest(clip, box, spans, both, info["polarity"], among=set(range(10)), last={"L", "H"})
    check([got[k]["text"] for k in "ABC"] == ["37L", "38L", "39H"],
          "the readout as digits and then its side: 37L, 38L, 39H", f"{[got[k]['text'] for k in 'ABC']}")
    only = glyphs.suggest(clip, box, spans, tpl, info["polarity"])
    check(all(not got_[-1:].isalpha() for got_ in (only[k]["text"] for k in "ABC")),
          "with the digits alone the side is no letter", f"{[only[k]['text'] for k in 'ABC']}")
    word = glyphs.suggest(clip, (66, 20, 100, 36), {"A": [(1, 330)]}, both, info["polarity"], among=set("HELPCAF"))
    check(word["A"]["text"] == "HELP", "a field of words read among the letters", word["A"]["text"])


def test_versions():
    """`mcdonald versions` (2026-10-20): two copies of one drawn clip -- the first lossless at 30000/1001, with three
    frames held in the recording itself; the second re-encoded poorly, relabelled to 30 a second, with a frame repeated
    near 60 and one dropped near 180. (A blocky encode, MPEG-4 at a coarse quantiser, adds edges of its own and shows as
    much fine detail as the lossless copy: the test's poor copy is an H.264, whose deblocking smooths, as FLIR1's
    official copies are.)"""
    print("\nseveral copies of one clip")
    from mcdonald import versions
    from scipy import ndimage
    rng = np.random.default_rng(4)
    w, h, n = 160, 120, 240
    tex = ndimage.gaussian_filter(rng.normal(0, 1, (h, w + n)), 1.2) * 60
    src = []
    for k in range(n):
        f = np.clip(100 + 15 * rng.normal() + tex[:, k:k + w], 0, 255).astype(np.uint8)
        src.append(src[-1] if 100 <= k <= 102 else f)
    copy = src[:61] + [src[60]] + src[61:179] + src[180:]          # frame 61 again; frame 180 gone
    with tempfile.TemporaryDirectory() as td:
        a, b = f"{td}/a.mkv", f"{td}/b.mp4"
        for path, frames, rate, codec in ((a, src, "30000/1001", ["-c:v", "ffv1"]),
                                          (b, copy, "30", ["-c:v", "libx264", "-crf", "38"])):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}", "-r", rate,
                            "-i", "-", *codec, "-pix_fmt", "yuv420p", path], input=np.stack(frames).tobytes(), check=True)
        f = versions.compare([a, b], ["first", "second"])
    c0, c1 = f.fields["copies"]
    check(c0["fps"] == "30000/1001" and c1["fps"] == "30" and any("relabelled, not resampled" in x for x in f.notes)
          and (c1["rate_change"] or {}).get("kind") == "relabelled" and c0["rate_change"] is None,
          "the second copy's 30 for the same frames: relabelled, not resampled (a frame repeated and one dropped add up "
          "to none, and 240 frames call for a quarter of one)", f"{c0['fps']} {c1['fps']} {c1['rate_change']}")
    # converted or relabelled (2026-12-01): the frames the two rates call for, against the frames the lag steps add up to
    st = lambda *by: [dict(by=b) for b in by]
    rc = versions.rate_change(2287, "30", "30000/1001", st(1, 1))
    check(rc["kind"] == "converted" and rc["found"] == 2 and rc["every"] == 1001 and abs(rc["expected"] - 2.28) < 0.01,
          "FLIR1's numbers: two frames repeated in 2287 where 30000/1001 to 30 calls for 2.28 -> converted", f"{rc}")
    check(versions.rate_change(2287, "30", "30000/1001", st())["kind"] == "relabelled"
          and versions.rate_change(2287, "30", "30000/1001", st(1, 1, 1, 1, 1))["kind"] == "relabelled"
          and versions.rate_change(2287, "30", "30000/1001", st(-1, -1))["kind"] == "relabelled",
          "no frame repeated, five repeated, or two dropped where 2.28 repeated are called for -> relabelled", "")
    rc = versions.rate_change(3000, "25", "30", st(*[-1] * 600))
    check(rc["kind"] == "converted" and rc["every"] == 5 and rc["expected"] == -600.0,
          "30 to 25 a second by dropping one frame in every 5 -> converted", f"{rc}")
    check(versions.rate_change(900, "30", "30000/1001", st(1))["kind"] == "relabelled"
          and versions.rate_change(2287, "30", "30", st(1)) is None and versions.rate_change(2287, "0/0", "30", st(1)) is None,
          "a clip too short to call for one frame is not said to be converted; equal or unreadable rates say nothing", "")
    steps = c1["lag_steps"]
    check(len(steps) == 2 and steps[0]["by"] == 1 and abs(steps[0]["near"] - 61) <= 30 and steps[1]["by"] == -1
          and abs(steps[1]["near"] - 180) <= 30, "a frame repeated near 61 and one dropped near 180, from the lag's steps",
          f"{steps}")
    check(any(101 <= x <= 103 for x in f.fields["held_in_every_copy"]), "the frames held in both are the recording's",
          f"{f.fields['held_in_every_copy']}")
    check(f.fields["best"] == "first" and c1["detail_share"] < 0.9, "the lossless copy is the best source",
          f"second keeps {c1['detail_share']:.2f}")


class GrowingLens:
    """A dark lens 52 by 14 px, soft-edged, whose picture grows over 60 frames of 480 x 360 (IDEAS AM23, method section
    120; clip D's question drawn: one of seven phone clips sent to the maintainer, where the object's picture grew 6.5
    times). The scene behind it is a texture of six octaves, 8 DN across it, that a zoomed-in camera shows finer, as a cloud
    deck does. `mode`:

    - "zoom": the camera zooms `grow` times about the frame's centre, the object fixed in the scene, so its picture grows
      with the scene's;
    - "approach": the scene unmagnified, drifting across the picture at `pan` px a frame as the camera turns, the object
      held near the middle and coming nearer at a steady speed (its picture grows as 1 / (1 - kappa (n - 1)), `grow` times
      by the last frame);
    - "blank": the zoom, with no texture behind the object (an empty sky);
    - "held": the approach with the camera still, so the scene held still on screen.

    `opaque` draws the lens as a solid body that hides the scene behind it (its own shading, no texture of the scene's
    through it), as a real object does (method section 145); by default it darkens the scene, whose texture shows
    through and drifts across it.

    `z(n)` is the picture's zoom, `s(n)` the object's size over the first frame's, `obj(n)` its centre, `tau_last()` the
    approach's time to contact at the last frame (s)."""
    W, H, N, fps = 480, 360, 60, 30.0
    A, B, DEPTH = 26.0, 7.0, 60.0
    RES = 4                                   # the scene's pixels to a picture's pixel at the first frame's zoom

    def __init__(self, mode, grow=4.0, seed=7, pan=(2.0, 0.6), noise=2.0, opaque=False):
        from scipy import ndimage
        self.mode, self.grow, self.pan, self.noise, self.seed, self.opaque = mode, grow, pan, noise, seed, opaque
        self.n0, self.n1 = 1, self.N
        rng = np.random.default_rng(seed)
        R = self.RES
        sh = (self.H * R + 400, self.W * R + 400)
        tex = np.zeros(sh)
        for s, a in ((1.5, 0.5), (3, 0.8), (6, 1.0), (12, 1.2), (24, 1.4), (48, 1.6)):
            t = ndimage.gaussian_filter(rng.normal(0, 1, sh), s)
            tex += a * t / t.std()
        self._tex = 150.0 + 2.8 * tex if mode != "blank" else np.full(sh, 150.0)
        self._yx = np.mgrid[0:self.H, 0:self.W].astype(float)
        self._cache = {}

    def z(self, n):
        return self.grow ** ((n - 1) / (self.N - 1)) if self.mode in ("zoom", "blank") else 1.0

    def s(self, n):
        if self.mode in ("zoom", "blank"):
            return self.z(n)
        return 1.0 / (1.0 - (1 - 1 / self.grow) / (self.N - 1) * (n - 1))

    def tau_last(self):
        k = (1 - 1 / self.grow) / (self.N - 1)
        return (1.0 / k - (self.N - 1)) / self.fps

    def obj(self, n):
        c = np.array([self.W / 2, self.H / 2])
        if self.mode in ("zoom", "blank"):
            return c + self.z(n) * np.array([22.0, -14.0])
        return c + np.array([10.0 + 4 * math.sin(0.1 * n), -6.0 + 3 * math.cos(0.13 * n)])

    def grey(self, n):
        from scipy import ndimage
        if n in self._cache:
            return self._cache[n]
        R = self.RES
        yy, xx = self._yx
        c = np.array([self.W / 2, self.H / 2])
        z = self.z(n)
        if self.mode in ("zoom", "blank"):
            X, Y = c[0] + (xx - c[0]) / z, c[1] + (yy - c[1]) / z
        else:
            p = 0.0 if self.mode == "held" else 1.0
            X, Y = xx + p * self.pan[0] * (n - 1), yy + p * self.pan[1] * (n - 1)
        step = R / z
        tex = ndimage.gaussian_filter(self._tex, 0.5 * math.sqrt(step * step - 1)) if step > 1 else self._tex
        g = ndimage.map_coordinates(tex, [Y * R + 200, X * R + 200], order=1, mode="reflect")
        (cx, cy), s = self.obj(n), self.s(n)
        u, v = (xx - cx) / s, (yy - cy) / s
        r = np.sqrt((u / self.A) ** 2 + (v / self.B) ** 2)
        if self.opaque:                       # a solid body: its own shading over the sky's level, the scene hidden
            body = 1.0 / (1.0 + np.exp((r - 1.0) / 0.12))
            g = g * (1.0 - body) + (150.0 - self.DEPTH * (1.0 + 0.3 * np.clip(v / self.B, -1, 1))) * body
        else:
            g = g - self.DEPTH / (1.0 + np.exp((r - 1.0) / 0.12)) * (1.0 + 0.3 * np.clip(v / self.B, -1, 1))
        g = g + np.random.default_rng(self.seed * 1000 + n).normal(0, self.noise, g.shape)
        self._cache[n] = g.astype(np.float32)
        return self._cache[n]

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)

    def marks(self):
        """Three marks as a person would click them, on its dark body a few pixels off its centre."""
        return {n: (float(self.obj(n)[0]) + dx, float(self.obj(n)[1]) + dy) for n, dx, dy in ((5, 2, -1), (30, -3, 1), (56, 2, 1))}

    def write(self, td):
        """The clip as a lossless video in `td`, for a whole case."""
        mkv = f"{td}/lens_{self.mode}.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{self.W}x{self.H}", "-r", "30",
                        "-i", "-", "-c:v", "ffv1", "-pix_fmt", "gray", mkv],
                       input=np.stack([np.clip(self.grey(n), 0, 255).astype(np.uint8) for n in range(1, self.N + 1)]).tobytes(),
                       check=True)
        return mkv


def _template_track(clip, td, tag):
    """The template link from the drawn clip's marks, its track file written and read back as the camera stage reads it:
    (link, track file, `autolink.template_of`'s)."""
    from mcdonald import autolink
    L = list(autolink.link_from_marks(clip, clip.marks(), procs=0, follow="template"))[-1]
    path = autolink.write_track_csv(f"{td}/{tag}_autotrack.csv", L, f"{tag}.mkv", clip.fps)
    return L, path, autolink.template_of(path)


def test_template_scale_zoom():
    """The object as its own template, its picture grown four times by the camera's zoom (IDEAS AM23, method section 120):
    the track file carries each frame's scale and its error; the scene round the object grows as its picture does, so the
    camera stage takes the object's scale as the picture's zoom, and with it taken out the object holds still in the scene
    and its size holds. The report's size is its box in the first frame's pixels, and it says no approach shows."""
    print("\nthe object's own picture grown by a zoom: the scene round it grows too")
    from mcdonald import autolink
    from mcdonald.report import template_extent, template_tau
    clip = GrowingLens("zoom")
    with tempfile.TemporaryDirectory() as td:
        L, path, tpl = _template_track(clip, td, "zoom")
        head = "".join(ln for ln in open(path, encoding="utf-8") if ln.startswith("#"))
    fr = sorted(L.track)
    check(len(fr) == clip.N and tpl is not None and set(tpl) == set(fr) and all(tpl[n][3] and tpl[n][3] > 0 for n in fr)
          and "# scale_err" in head, "the track file gives each frame's scale and its error, and says how the error was read",
          f"{len(fr)} frames; error {np.median([tpl[n][3] / tpl[n][2] for n in fr]):.4f} of the scale at the median")
    off = [tpl[n][2] / (clip.s(n) / clip.s(5)) - 1 for n in fr]
    check(max(abs(v) for v in off) <= 0.02, "its scale is the drawn zoom's to 2 %", f"worst {100 * max(abs(v) for v in off):.2f} %")
    c = camera.template_check(clip, L.track, tpl)
    truth = float(np.prod([clip.z(p["frames"][1]) / clip.z(p["frames"][0]) for p in c["pairs"] if p["scene"]]))
    check(c["verdict"] == "zoom" and abs(c["slope"] - 1) <= 0.05 and c["read"] == c["tried"] >= 10 and abs(c["scene"] / truth - 1) <= 0.02,
          "the scene round it is read on every frame pair and grows as the object's picture does: a zoom",
          f"slope {c['slope']:.3f} +- {c['err']:.3f}; the scene x{c['scene']:.2f} (drawn x{truth:.2f}) on {c['read']} of {c['tried']} pairs")
    own = [math.sqrt(tpl[n][0] * tpl[n][1]) / (tpl[n][2] / tpl[fr[0]][2]) for n in fr]
    check(max(own) / min(own) <= 1.03 and c["own_within"] <= 1.1,
          "with the zoom taken out, its box holds its size", f"{min(own):.1f} to {max(own):.1f} px; its own size within x{c['own_within']:.3f}")
    f = camera.measure(clip, L.track, size=L.size, dark=True, template=tpl)
    v = [s["v_px_per_s"] for s in f.fields["stretches"]]
    t = f.fields["template"]
    check(t["taken_out"] and not f.fields["zoom_steps"] and max(v) <= 1.0 and (f.fields["size_trend"] or {}).get("kind") == "holds"
          and "the camera zoomed, and the zoom is taken out of the track" in f.result["object's picture"],
          "the camera stage takes it out of the track: fixed in the scene, the object holds still, and its size holds",
          f"{len(v)} stretch{'es' if len(v) != 1 else ''}, at most {max(v):.2f} px/s; size {(f.fields['size_trend'] or {}).get('kind')}")
    p, how = template_extent(t)
    r = template_tau(t)
    check(p is not None and abs(p - own[0]) <= 1.0 and "zoom taken out" in how and r["route"] is None and "the camera zoomed" in r["said"],
          "the report's size is its box in the first frame's pixels, and no approach is read from a zoom",
          f"{p:.1f} px; {r['said'][:70]}")
    plain = camera.measure(clip, L.track, size=L.size, dark=True)
    check("template" not in plain.fields and autolink.template_of(f"{tempfile.gettempdir()}/none.csv") is None,
          "a track that is not a template link's is measured as it was")


def test_template_scale_approach():
    """The same object coming nearer while the camera turns over a still scene (method section 120): its picture grows
    four times, the scene round it holds its scale, so that is no zoom: the object came nearer, or grew. No size step of
    the object's is taken as a zoom, and its time to contact is read from its own picture's size, as the looming law
    reads one (method section 145)."""
    print("\nthe object's own picture grown by an approach: the scene round it holds its scale")
    from mcdonald.report import template_extent, template_tau
    clip = GrowingLens("approach")
    with tempfile.TemporaryDirectory() as td:
        L, _, tpl = _template_track(clip, td, "approach")
    c = camera.template_check(clip, L.track, tpl)
    check(c["verdict"] == "own" and abs(c["slope"]) <= 0.05 and c["read"] >= 6 and abs(c["scene"] - 1) <= 0.01 and c["object"] >= 2,
          "the scene round it holds its scale while its picture grows: not a zoom",
          f"slope {c['slope']:.3f} +- {c['err']:.3f}; the scene x{c['scene']:.3f}, its picture x{c['object']:.2f}, on {c['read']} of {c['tried']} pairs")
    f = camera.measure(clip, L.track, size=L.size, dark=True, template=tpl)
    check(not f.fields["template"].get("taken_out") and not camera.zooms(f.fields["zoom_steps"])
          and "so it is not a zoom: the object came nearer, or grew" in f.result["object's picture"],
          "the camera stage takes nothing out of the track and calls no size step a zoom", f.result["object's picture"][:90])
    p, how = template_extent(f.fields["template"])
    r = template_tau(f.fields["template"])
    check(p and "held its scale" in how and r is not None and ("tau_s" in r or "why" in r) and "said" not in r,
          "its size is its box on the median frame, and its time to contact is read from its own picture's size",
          f"{p:.1f} px; " + (f"tau {r['tau_s']:.2f} s (drawn {clip.tau_last():.2f})" if r.get("tau_s") else r.get("why") or ""))


def test_approach_own_picture():
    """An approach's time to contact from the object's own picture on each frame (method section 145, IDEAS TC1-TC3): a
    drawn solid body coming nearer twice over 60 frames while the camera turns over a still scene. The scene round it
    holds its scale (the "own" verdict), and its tau from its own picture is the drawn one within its error. The link's
    box, the route before (`tau_box`), misses it by more than two of its own errors: the test with the fix taken out.
    The same body held at one size claims none, and its own picture holds its size."""
    print("\nan approach's time to contact from the object's own picture")
    from mcdonald import approach
    clip = GrowingLens("approach", grow=2.0, opaque=True)
    with tempfile.TemporaryDirectory() as td:
        L, _, tpl = _template_track(clip, td, "own")
    c = camera.template_check(clip, L.track, tpl, dark=True)
    t, b = c.get("tau") or {}, c.get("tau_box") or {}
    last = max(n for n in tpl if n in L.track)
    drawn = clip.tau_last() + (clip.N - last) / clip.fps
    check(c["verdict"] == "own" and t.get("route") == "looming" and abs(t["tau_s"] - drawn) <= 2 * t["tau_err_s"]
          and t["tau_err_s"] <= 0.15 * drawn,
          "its tau from its own picture is the drawn one, within two of its errors",
          f"tau {t.get('tau_s') or float('nan'):.3f} +- {t.get('tau_err_s') or float('nan'):.3f} s, drawn {drawn:.3f} s; "
          f"the reference frames {(t.get('own') or {}).get('refs')}, the median match {(t.get('own') or {}).get('score') or 0:.3f}")
    check(b.get("route") is None or abs(b["tau_s"] - drawn) > 2 * b["tau_err_s"],
          "the link's box, the route before, misses it by more than two of its own errors",
          f"tau {b.get('tau_s') or float('nan'):.3f} +- {b.get('tau_err_s') or float('nan'):.3f} s" if b.get("route") else b.get("why"))
    still = GrowingLens("approach", grow=1.0, opaque=True)
    with tempfile.TemporaryDirectory() as td:
        L, _, tpl = _template_track(still, td, "still")
    fr = sorted(n for n in tpl if n in L.track)
    got = approach.own_sizes(still, L.track, tpl, fr, True)
    sz = [v for v in got["size"].values() if np.isfinite(v)]
    n = approach.tau_own(still, L.track, tpl, fr, True)
    check(n["route"] is None and len(sz) >= 0.9 * len(fr) and math.log(max(sz) / min(sz)) < camera.SCALE_MOVE,
          "held at one size, its own picture holds its size (within the x1.10 the scene check calls held) and claims no "
          "time to contact",
          f"{min(sz):.2f} to {max(sz):.2f} px on {len(sz)} of {len(fr)} frames; {n['why'][:70]}")
    # a track over a featureless sky: no frame has an outline, so there is no size at all, and tau_own says so (it
    # crashed on one of the Galileo airliner controls, whose outline stood out of no frame's sky: 2026-12-04)
    flat = types.SimpleNamespace(fps=30.0, n0=1, n1=20, grey=lambda n: np.full((360, 480), 120.0))
    pts = {n: (240.0, 180.0) for n in range(1, 21)}
    e = approach.tau_own(flat, pts, {n: (20.0, 20.0, 1.0, 0.0) for n in pts}, sorted(pts), True)
    check(e["route"] is None and e["tau_s"] is None and "none of its frames" in (e["why"] or ""),
          "over a featureless sky no outline stands out, and it says so without a tau", e["why"])


def test_template_scale_not_measured():
    """Where the scene round the object cannot be read (method section 120): an empty sky, and a camera held still over a
    still scene (whose texture matches at no shift, as a pattern fixed on the sensor would). The object's growth is said as
    a growth, and nothing downstream takes it for a zoom or an approach: the camera stage is as without it, the report's
    size has no number, and no time to contact is read."""
    print("\nthe object's own picture grows where the scene round it cannot be read")
    from mcdonald.report import template_extent, template_tau
    for mode, why in (("blank", "too little texture"), ("held", "held still on screen")):
        clip = GrowingLens(mode, grow=3.0)
        with tempfile.TemporaryDirectory() as td:
            L, _, tpl = _template_track(clip, td, mode)
        f = camera.measure(clip, L.track, size=L.size, dark=True, template=tpl)
        plain = camera.measure(clip, L.track, size=L.size, dark=True)
        t = f.fields["template"]
        check(t["verdict"] == "not measured" and t["read"] < camera.SCALE_MIN_PAIRS and why in t["why"]
              and "Whether the camera zoomed or the object came nearer is not measured" in f.result["object's picture"]
              and any(k == "zoom or approach" for k, _ in f.no_power),
              f"{mode}: the scene round it is not read, and its growth is said as such", f.result["object's picture"][:110])
        check(f.fields["stretches"] == plain.fields["stretches"] and f.fields["zoom_steps"] == plain.fields["zoom_steps"],
              f"{mode}: the camera stage's track and steps are as without it")
        p, how = template_extent(t)
        r = template_tau(t)
        check(p is None and "not measured" in how and r["route"] is None and "not measured" in r["said"],
              f"{mode}: the report gives it no size and reads no approach from it", r["said"])


def test_template_scale_in_a_case():
    """A whole case on a template link's track (method section 120): `run`'s camera stage checks its scale on the scene
    round the object, and the report reads it -- the checklist's approach row and the image extent -- for the zoom and
    for an empty sky; and for a solid body coming nearer, whose time to contact the case reads from its own picture
    (method section 145). A case on a track that is not a template's has none of it."""
    print("\na template link's scale through a case")
    import csv
    from mcdonald import autolink, stages
    from mcdonald.clip import Clip
    if subprocess.run(["which", "ffmpeg"], capture_output=True).returncode:
        print("  SKIP  ffmpeg is not installed")
        return
    only = ["ingest", "track", "scale", "kinematics", "camera", "report"]
    quiet = lambda *a: None
    with tempfile.TemporaryDirectory() as td:
        for mode, verdict, said, size in (("zoom", "zoom", "the camera zoomed", True), ("blank", "not measured", "not measured", False)):
            drawn = GrowingLens(mode)
            mkv = drawn.write(td)
            clip = Clip(mkv, f"{td}/frames_{mode}")
            L = list(autolink.link_from_marks(clip, drawn.marks(), procs=0, follow="template"))[-1]
            tcsv = autolink.write_track_csv(f"{td}/{mode}_autotrack.csv", L, mkv, clip.fps)
            case, _, _ = stages.run_case(mkv, track=tcsv, workdir=f"{td}/frames_{mode}", out=f"{td}/{mode}", only=only, say=quiet)
            t = case.stages["camera"]["fields"].get("template") or {}
            row = next((r for r in case.checklist() if r["key"] == "closing"), None)
            p, how = case.extent()
            check(t.get("verdict") == verdict and row is not None and row["stage"] == "camera" and said in row["said"]
                  and (p is not None) == size,
                  f"{mode}: the case's camera stage reads it, and the checklist and the size say so",
                  f"{row['answer'] if row else None}: {row['said'][:80] if row else ''}; extent {p if p is None else round(p, 1)}")
        # a solid body coming nearer (method section 145): the scene holds, so the case reads its time to contact from its
        # own picture, and the summary and the checklist say so
        solid = GrowingLens("approach", grow=2.0, opaque=True)
        mkv_own = solid.write(td)
        clip_own = Clip(mkv_own, f"{td}/frames_own")
        L_own = list(autolink.link_from_marks(clip_own, solid.marks(), procs=0, follow="template"))[-1]
        tcsv = autolink.write_track_csv(f"{td}/own_autotrack.csv", L_own, mkv_own, clip_own.fps)
        case, _, _ = stages.run_case(mkv_own, track=tcsv, workdir=f"{td}/frames_own", out=f"{td}/own", only=only, say=quiet)
        t = case.stages["camera"]["fields"].get("template") or {}
        ta = case.tau() or {}
        row = next((r for r in case.checklist() if r["key"] == "closing"), None)
        how = next((h for name, _, _, h in case.summary() if name == "time to contact"), "")
        check(t.get("verdict") == "own" and ta.get("stage") == "camera" and ta.get("tau_s", 0) > 0 and row is not None
              and row["stage"] == "camera" and "coming closer" in row["said"] and "its own picture's scale" in how,
              "a solid body coming nearer: the case reads its time to contact from its own picture, and says so",
              f"tau {ta.get('tau_s') or float('nan'):.2f} s (drawn {solid.tau_last():.2f}); {row['said'][:60] if row else ''}")
        with open(f"{td}/plain.csv", "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "x", "y"])
            w.writerows([n, f"{x:.2f}", f"{y:.2f}"] for n, (x, y) in sorted(L.track.items()))
        case, _, _ = stages.run_case(mkv, track=f"{td}/plain.csv", workdir=f"{td}/frames_blank", out=f"{td}/plain", only=only,
                                     say=quiet)
        check("template" not in case.stages["camera"]["fields"] and case.template() is None,
              "the same frames from a plain track: no template, and the case as before")


def test_commands():
    print("\nthe commands")
    from mcdonald import cli
    check("camera" in cli.COMMANDS and "readout" in cli.COMMANDS, "camera and readout are commands")
    check("events" in cli.COMMANDS and "versions" in cli.COMMANDS, "events and versions are commands")
    from mcdonald import stages
    check("camera" in stages.STAGES and stages.STAGES.index("camera") == stages.STAGES.index("kinematics") + 1,
          "camera is a stage of run, after kinematics")


def main():
    test_frame_rate()
    test_frame_count()
    test_shape()
    test_zoom_found_and_placed()
    test_not_zooms()
    test_size_trend()
    test_rate_steps()
    test_released()
    test_released_against_the_scene()
    test_fields()
    test_run_fields()
    test_run_lens()
    test_readout_ticks()
    test_held()
    test_overlay_events()
    test_text_on_a_border()
    test_atflir()
    test_glyphs()
    test_letters()
    test_versions()
    test_template_scale_zoom()
    test_template_scale_approach()
    test_approach_own_picture()
    test_template_scale_not_measured()
    test_template_scale_in_a_case()
    test_commands()
    if traffic.WARNS:
        print(f"\n{len(traffic.WARNS)} WARN (a count on drawn data in the yellow, not failed): " + "; ".join(traffic.WARNS))
    if FAIL:
        print(f"\n{len(FAIL)} FAILED: {', '.join(FAIL)}")
        return 1
    print("\nALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
