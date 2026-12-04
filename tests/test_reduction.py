"""Do the Phase 2 modules reduce correctly? Known answers, no video data.

Covers symbology (angle conventions, bearings), kinematics (the three
equations, and the robust fit that keeps a bad track from producing a clean
wrong number), scale (the routes to k), comotion (the verdict boundaries) and
report (that a case with nothing in it still says so honestly).

    python3 tests/test_reduction.py        # or: pytest tests/

Several checks below are anchored to published values — PR113's graticule,
PR149's ship bound, PR142's transit — so a change that moves them fails here
rather than in a manuscript.
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald import comotion, kinematics as kin, report, scale, symbology as sym  # noqa: E402
import traffic  # noqa: E402 -- the binomial zone for checks on drawn data (E20)

FAIL = []


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}")
    if not cond:
        FAIL.append(label)
    return cond


def close(a, b, tol):
    return a is not None and abs(a - b) <= tol


# every conclusion these checks make leaves its one short sentence here, with its label: the last check by name walks
# them (`report.short_breaks`; Jacob, 2026-11-23: the card says "a single short sentence ... for all verdicts")
SHORTS = {}
_concluded = report.Case._concluded


def _concluded_and_kept(self):
    out = _concluded(self)
    SHORTS.setdefault(out[2], out[0])
    return out


report.Case._concluded = _concluded_and_kept


# ---------------------------------------------------------------- symbology
def test_the_angle_convention_is_what_it_claims():
    """One convention package-wide: clockwise from screen-up, so that a motion
    direction and a north-pointer reading can be differenced."""
    print("\nsymbology: the angle convention")
    bore = (100.0, 100.0)
    for (px, py), want, name in (((100, 50), 0, "straight up"),
                                 ((150, 100), 90, "to the right"),
                                 ((100, 150), 180, "straight down"),
                                 ((50, 100), 270, "to the left")):
        r, th = sym.bearing(px, py, bore)
        check(close(th, want, 0.01), f"{name} reads {want} deg", f"got {th:.1f}")
    r, _ = sym.bearing(100, 50, bore)
    check(close(r, 50, 0.01), "radius is the distance from the boresight", f"{r:.2f}")


def test_a_bearing_is_the_difference():
    print("\nsymbology: screen direction -> bearing")
    # north drawn straight down (theta 180) means the camera looks north
    check(close(sym.true_bearing(0, 180), 180, 0.01),
          "moving up the screen while north points down is due south")
    check(close(sym.true_bearing(90, 0), 90, 0.01),
          "moving right while north points up is due east")
    check(close(sym.true_bearing(10, 350), 20, 0.01), "wraps across 0/360")


def test_rotation_rate_and_its_sanity_check():
    """The radius is the check: the pointer is drawn at a fixed radius, so a
    wandering radius means mislocated frames and untrustworthy angles."""
    print("\nsymbology: rotation rate, and the radius check")
    t = np.arange(0, 10, 0.5)
    good = np.column_stack([t * 30 + 1, t, np.zeros_like(t), np.zeros_like(t),
                            np.full_like(t, 295.0), (250 + 0.4 * t) % 360, np.ones_like(t)])
    rr = sym.rotation_rate(good)
    check(close(rr["dtheta_dt"], 0.4, 0.01), "recovers +0.400 deg/s", f"{rr['dtheta_dt']:+.3f}")
    check(rr["r_frac_sd"] < 1e-6, "a fixed radius reads as fixed", f"{rr['r_frac_sd']:.1e}")
    s = sym.cross_los_sense(rr["dtheta_dt"])
    check(s["platform"] == "image-right" and s["parallax"] == "image-left",
          "positive rotation -> platform right, parallax left")
    s2 = sym.cross_los_sense(-0.4)
    check(s2["platform"] == "image-left" and s2["parallax"] == "image-right",
          "and the mirror case")
    check(sym.cross_los_sense(0.0)["platform"] is None,
          "no measurable rotation is undetermined, not zero")

    wild = good.copy()
    wild[:, 4] += np.linspace(0, 60, len(t))
    check(sym.rotation_rate(wild)["r_frac_sd"] > 0.02,
          "a wandering radius is flagged", f"{sym.rotation_rate(wild)['r_frac_sd']:.3f}")


def test_seam_crossing_does_not_break_the_fit():
    print("\nsymbology: angles across the 0/360 seam")
    t = np.arange(0, 10, 0.5)
    th = (355 + 1.0 * t) % 360          # crosses 360 -> 0
    s = np.column_stack([t * 30 + 1, t, np.zeros_like(t), np.zeros_like(t),
                         np.full_like(t, 295.0), th, np.ones_like(t)])
    rr = sym.rotation_rate(s)
    check(close(rr["dtheta_dt"], 1.0, 0.01), "unwrapped before fitting",
          f"{rr['dtheta_dt']:+.3f} deg/s (a naive fit gives a large negative)")


class _Overlay:
    """A 300-frame clip whose pointer is a 16 x 12 block 150 px above the centre, in
    `colour`: white like PR135's "N", or orange like PR144's. Counts the frames read."""
    n0, n1, W, H, fps = 1, 300, 480, 400, 30.0

    def __init__(self, colour):
        self.colour, self.read = colour, 0

    def t(self, n):
        return (n - self.n0) / self.fps

    def rgb(self, n):
        self.read += 1
        a = np.random.default_rng(n).integers(40, 90, (self.H, self.W, 1)).repeat(3, 2).astype(np.uint8)
        a[44:60, 234:246] = self.colour
        return a

    def grey(self, n):
        return self.rgb(n).mean(2)


def test_symbology_auto_gives_up_early_on_a_pointer_it_cannot_see():
    """PR135 draws north as a white "N". `auto` found no colour on the first frame, fell
    to hue (warm colours), read 600 frames for eight minutes and found nothing. A method
    chosen for it is now tried on a few frames first, and the stage ends there, saying
    what would find a white glyph; one that finds the pointer goes on over the clip."""
    print("\nsymbology: auto tries a few frames before the whole clip")
    said = []
    white = _Overlay((255, 255, 255))                    # in this process (procs=0), so that the frames it reads are counted here
    f = sym.measure(white, step=3, progress=lambda text, done=None, total=None: said.append((text, done, total)), procs=0)
    F = f.fields
    check(F["method"] == "hue" and F["trial"] == dict(frames=sym.TRIAL, solved=0) and F["frames_solved"] == 0,
          "a white pointer: hue is tried on 20 frames and solves none", str(F["trial"]))
    check(white.read <= 3 * sym.TRIAL + 3, "and the other 80 frames are not read (the 20 three times: to try a warm glyph, to look for "
          "one of another colour, and to list glyphs)", f"{white.read} frames read")
    check("--method template --tpl-box" in f.no_power[0][1], "it says what finds a white pointer", f.no_power[0][1][:60])
    g = F["glyphs_to_try"] or []
    check(len(g) >= 1 and np.hypot(g[0]["x"] - 239.5, g[0]["y"] - 51.5) < 8 and "--tpl-box " + ",".join(map(str, g[0]["tpl_box"]))
          in f.no_power[0][1], "and it lists the glyph the template can follow, with its box (the agent's 9 a)",
          str(g[:1]))
    check(said and said[-1][1:] == (sym.TRIAL, sym.TRIAL), "and it says how far along it is while it tries")
    orange = _Overlay((255, 128, 0))
    F = sym.measure(orange, step=3, progress=lambda *a, **k: None).fields
    check(F["trial"] == dict(frames=sym.TRIAL, solved=sym.TRIAL) and F["frames_solved"] == 100,
          "an orange pointer passes the trial and every frame is read", f"{F['frames_solved']} solved")
    check(sym.measure(_Overlay((255, 255, 255)), step=3, method="hue").fields["frames_tried"] == 100,
          "hue asked for by name is not second-guessed: every frame is tried")


def _coded_420(frames, crf=23):
    """RGB frames through libx264 with its colour at half the picture's resolution (4:2:0), as every released video's is,
    and back: uint8, T x H x W x 3. None where this ffmpeg has no libx264."""
    import subprocess
    import tempfile
    a = np.asarray(frames, np.uint8)
    T, H, W, _ = a.shape
    with tempfile.TemporaryDirectory() as td:
        f = str(Path(td) / "coded.mp4")
        made = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-framerate", "30", "-i", "-",
                               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), f], input=a.tobytes(), capture_output=True)
        if made.returncode:
            return None
        out = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True).stdout
    return np.frombuffer(out, np.uint8).reshape(-1, H, W, 3)


class _Display:
    """An MTS-B's display drawn as PR058 shows it, 640 x 480: a purple reticle about (320, 240) -- two arms, an upright
    tick above and, with `ticks=4`, one below -- four corner brackets, and a boxed "N" in `colour` that turns about the
    reticle at `rate` deg/s, 130 px out, over a grey scene at `level`. `frames()` are the drawn pictures; `coded()` puts
    them through the codec and gives a clip the stage reads."""
    W, H, fps, n0, bore, radius, theta0 = 640, 480, 30.0, 1, (320.0, 240.0), 130.0, 10.0
    PURPLE = (150, 70, 190)

    def __init__(self, colour=(215, 90, 200), size=(12, 14), level=120, rate=0.2, n=60, ticks=3):
        self.colour, self.size, self.level, self.rate, self.n1, self.ticks, self.pictures = colour, size, level, rate, n, ticks, None

    def t(self, n):
        return (n - self.n0) / self.fps

    def at(self, n):
        """Where the pointer's box is centred on frame n (its top-left corner is at whole pixels)."""
        th = math.radians(self.theta0 + self.rate * self.t(n))
        w, h = self.size
        x0, y0 = round(self.bore[0] + self.radius * math.sin(th) - w / 2), round(self.bore[1] - self.radius * math.cos(th) - h / 2)
        return x0 + (w - 1) / 2, y0 + (h - 1) / 2

    def frames(self):
        from scipy import ndimage
        out = []
        for n in range(self.n0, self.n1 + 1):
            rng = np.random.default_rng(n)
            a = np.repeat((self.level + ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 4) * 60 + rng.normal(0, 2, (self.H, self.W)))[:, :, None], 3, 2)
            a[238:242, 294:312] = a[238:242, 328:346] = self.PURPLE                  # the reticle's arms
            a[222:232, 318:322] = self.PURPLE                                        # the upright tick above
            if self.ticks == 4:
                a[248:258, 318:322] = self.PURPLE
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):                      # the corner brackets, outside the pointer's ring
                cx, cy = 320 + 170 * sx, 240 + 110 * sy
                a[cy - 1:cy + 2, min(cx, cx - 10 * sx):max(cx, cx - 10 * sx) + 1] = self.PURPLE
                a[min(cy, cy - 10 * sy):max(cy, cy - 10 * sy) + 1, cx - 1:cx + 2] = self.PURPLE
            w, h = self.size
            cx, cy = self.at(n)
            x0, y0 = int(cx - (w - 1) / 2), int(cy - (h - 1) / 2)
            a[y0:y0 + h, x0:x0 + w] = self.colour                                    # the box, and an "N" in it, darker
            s = max(w // 6, 1)
            dark = tuple(0.55 * c for c in self.colour)
            a[y0 + 2:y0 + h - 2, x0 + 2:x0 + 2 + s] = a[y0 + 2:y0 + h - 2, x0 + w - 2 - s:x0 + w - 2] = dark
            for i in range(h - 4):
                x = x0 + 2 + round(i * (w - 4 - s) / max(h - 5, 1))
                a[y0 + 2 + i, x:x + s] = dark
            out.append(np.clip(a, 0, 255).astype(np.uint8))
        return out

    def coded(self):
        self.pictures = _coded_420(self.frames())
        return None if self.pictures is None else self

    def rgb(self, n):
        return self.pictures[n - self.n0]

    def grey(self, n):
        return self.pictures[n - self.n0].mean(2)


def test_symbology_reads_a_pointer_in_the_colour_it_is_drawn_in():
    """PR058 (2026-11-13, IDEAS.md GL5): a magenta "N", plain to the eye, that `--method hue` read on no frame, and that
    `auto` did not reach by colour either. Two causes. The hue method asked for a warm glyph, red over blue by 60 levels,
    as PR144's orange "N" is; a magenta one has as much blue as red (R 182, G 108, B 169) and none of its pixels passed.
    And the boresight was the mean of the four coloured glyphs nearest the middle of the picture, taken to be the
    reticle's ticks: PR058 shows three of its four ticks on the first frame, the fourth glyph was the pointer itself,
    the boresight came out 54 px off, and the chroma method, having taken the pointer for a tick, had none left to find.
    Drawn as PR058's display and put through the codec, with its colour at half resolution: a magenta "N" at three
    sizes on a dark and a bright scene is found by its own hue, the warm test finds it on no frame, an orange one is read
    as before, and the stage reads the pointer's turn about a boresight found from three ticks, by hue and by chroma."""
    print("\nsymbology: a pointer in the colour it is drawn in, and a reticle that shows three of its four ticks")
    if _coded_420(np.zeros((2, 16, 16, 3), np.uint8)) is None:
        print("  SKIP  this ffmpeg has no libx264")
        return
    for level, scene in ((50, "a dark scene"), (190, "a bright scene")):
        for size in ((10, 12), (12, 14), (20, 24)):
            d = _Display(size=size, level=level, n=20).coded()
            hue, shown, of = sym.glyph_hue([d.rgb(n) for n in range(1, 21)])
            warm = sum(sym.hue_glyphs(d.rgb(n)) is not None for n in range(1, 21))
            got = [sym.hue_glyphs(d.rgb(n), hue=hue) if hue is not None else None for n in range(1, 21)]
            off = [math.hypot(p[0] - d.at(n)[0], p[1] - d.at(n)[1]) for n, p in zip(range(1, 21), got) if p is not None]
            check(hue is not None and abs((hue - 305 + 180) % 360 - 180) <= 20 and shown >= 18 and warm == 0 and len(off) >= 18 and max(off) <= 1.5,
                  f"a magenta N of {size[0]} x {size[1]} px on {scene}: its hue found, the glyph placed to 1.5 px by it, and by the warm test on no frame",
                  f"hue {hue if hue is None else round(hue)} deg on {shown} of {of} frames; placed on {len(off)}, worst {max(off, default=float('nan')):.1f} px; warm on {warm}")
    orange = _Display(colour=(255, 140, 20), n=20).coded()
    warm = [sym.hue_glyphs(orange.rgb(n)) for n in range(1, 21)]
    off = [math.hypot(p[0] - orange.at(n)[0], p[1] - orange.at(n)[1]) for n, p in zip(range(1, 21), warm) if p is not None]
    check(len(off) >= 18 and max(off) <= 1.5, "an orange N is read by the warm test, as before", f"placed on {len(off)} of 20, worst {max(off, default=float('nan')):.1f} px")
    # the reticle: four ticks give their mean, as before; three, each the coordinate it points along
    four, three = _Display(ticks=4, n=2).coded(), _Display(ticks=3, n=2).coded()
    b4, b3 = sym.reticle_from_chroma(four.rgb(1)), sym.reticle_from_chroma(three.rgb(1))
    g = sorted(sym.chroma_glyphs(three.rgb(1)), key=lambda q: math.hypot(q["cx"] - 320, q["cy"] - 240))[:4]
    was = (float(np.mean([q["cx"] for q in g])), float(np.mean([q["cy"] for q in g])))
    check(b4 is not None and math.hypot(b4[0] - 320, b4[1] - 240) <= 1.5 and len(sym.reticle_ticks(four.rgb(1))) == 4,
          "a reticle showing its four ticks: the boresight is their mean, as before", str(b4))
    check(b3 is not None and math.hypot(b3[0] - 320, b3[1] - 240) <= 1.5 and len(sym.reticle_ticks(three.rgb(1))) == 3
          and math.hypot(was[0] - 320, was[1] - 240) > 20,
          "one showing three: each tick gives the coordinate it points along, where the mean of the four nearest glyphs took the pointer for a tick",
          f"({b3[0]:.1f}, {b3[1]:.1f}); the four nearest: ({was[0]:.1f}, {was[1]:.1f})" if b3 else "none")
    # the stage, on 90 frames of a pointer turning 2 deg/s (fast, so that 3 s show the turn): by hue, and by itself
    d = _Display(rate=2.0, n=90).coded()
    for kw, what in ((dict(method="hue"), "asked for by hue"), ({}, "left to choose (auto)")):
        f = sym.measure(d, step=1, procs=0, **kw)
        F = f.fields
        rr = (F["rotation"] or [{}])[0]
        check(F["frames_solved"] >= 80 and math.hypot(F["boresight"]["x"] - 320, F["boresight"]["y"] - 240) <= 1.5 and F["radius_is_fixed"]
              and abs(F["radius"]["mean_px"] - 130) <= 1.5 and abs(rr.get("dtheta_dt", 0) - 2.0) <= 0.1 and not f.no_power,
              f"the stage, {what}: the pointer read on most frames, its radius fixed at 130 px, its turn 2 deg/s",
              f"{F['method']}: {F['frames_solved']} of 90, boresight ({F['boresight']['x']:.1f}, {F['boresight']['y']:.1f}), radius "
              f"{(F['radius'] or {}).get('mean_px', float('nan')):.1f} px, {rr.get('dtheta_dt', float('nan')):+.2f} deg/s")
        if kw:
            c = F.get("pointer_colour") or {}
            check(c.get("hue_deg") is not None and abs((c["hue_deg"] - 305 + 180) % 360 - 180) <= 20 and "pointer colour" in f.result,
                  "and it says what colour it found the pointer drawn in", f.result.get("pointer colour", ""))
        else:
            check(F["method"] == "chroma", "by itself it reads it by chroma, the pointer no longer taken for a tick")
    F = sym.measure(_Display(colour=(255, 140, 20), rate=2.0, n=90).coded(), step=1, procs=0, method="hue").fields
    check("pointer_colour" not in F and F["frames_solved"] >= 80, "a warm pointer's fields are what they were: no colour is named", f"{F['frames_solved']} of 90")


class _Turning(_Overlay):
    """The white 16 x 12 block turning about (240, 202) at `rate` deg/s, 150.5 px out, drawn
    with each pixel as bright as the share of it the block covers, so it sits between pixels."""

    def __init__(self, rate, colour=(255, 255, 255)):
        super().__init__(colour)
        self.rate = rate

    def rgb(self, n):
        self.read += 1
        a = np.random.default_rng(n).integers(40, 90, (self.H, self.W)).astype(float)
        th = np.radians(self.rate * self.t(n))
        cx, cy = 240.0 + 150.5 * np.sin(th), 202.0 - 150.5 * np.cos(th)      # the centre of the block
        cover = lambda lo, hi, m: np.clip(np.minimum(np.arange(m) + 1, hi) - np.maximum(np.arange(m), lo), 0, 1)
        k = np.outer(cover(cy - 8, cy + 8, self.H), cover(cx - 6, cx + 6, self.W))
        a = a * (1 - k) + 255 * k
        return a[..., None].repeat(3, 2).astype(np.uint8)


def test_symbology_says_how_finely_it_reads_the_angle_and_how_the_boresight_moves_it():
    """PR135's template reading put the "N" at one whole-pixel position on 600 frames:
    honest for a glyph that does not move, but at r = 198 a pixel is 0.29 deg, and nothing
    said so. And its theta was 1.3 deg from the hand tool's, whose boresight was ~4 px away:
    theta is only as good as the boresight, and nothing said that either. Jacob then asked
    for the template's peak between pixels (2026-09-23): the step is gone, and what the
    method can see is set by the scatter of its own readings."""
    print("\nsymbology: the angle between pixels, and the boresight's share")
    white = _Overlay((255, 255, 255))
    box = (230, 40, 250, 64)
    F = sym.measure(white, step=3, method="template", bore=(240.0, 202.0), tpl_box=box).fields
    per_px = np.degrees(1 / F["radius"]["mean_px"])              # the glyph's centre is 150.5 px up
    check(F["frames_solved"] == 100 and close(F["theta_deg_per_px_of_boresight"], per_px, 1e-3),
          "a pointer 150 px out: 0.38 deg of theta per pixel of boresight", f"{F['theta_deg_per_px_of_boresight']:.3f}")
    rr = F["rotation"][0]
    check(F["drawn_at_whole_pixels"] is True and F["position_step_px"] == 1.0 and close(F["theta_step_deg"], per_px, 1e-3)
          and close(F["radius"]["mean_px"], 150.5, 0.05),
          "a block drawn at whole pixels is found there between pixels, so the step is the video's: 1 px, 0.38 deg",
          f"r = {F['radius']['mean_px']:.3f}")
    check(rr["resolvable_by"] == "one step" and close(rr["resolvable_deg_per_s"], per_px / (rr["t1"] - rr["t0"]), 1e-6)
          and rr["sense"]["platform"] is None,
          "over the 9.9 s window a rotation under 0.038 deg/s is not seen, and the sense is not claimed (PR135)",
          f"{rr['resolvable_deg_per_s']:.4f} deg/s")
    check("steps of 0.38 deg" in "\n".join(sym.said(F)) and "the step is the video's" in "\n".join(sym.said(F)),
          "and it says the step is the video's")
    moved = sym.measure(_Overlay((255, 255, 255)), step=3, method="template", bore=(244.0, 202.0), tpl_box=box).fields
    d = moved["rotation"][0]["theta_mean"] - F["rotation"][0]["theta_mean"]
    check(abs(abs(d) - np.degrees(np.arctan(4 / F["radius"]["mean_px"]))) < 0.01 and abs(d) <= 4 * per_px,
          "a boresight 4 px to the side moves theta by atan(4/150) = 1.53 deg, inside what it says", f"{d:+.2f} deg")

    # 0.1 deg/s for 10 s is 2.6 px along the arc: at whole pixels a staircase of three
    # treads, whose residual is ~0.1 deg (1 px / sqrt(12) at 0.38 deg a pixel)
    T = sym.measure(_Turning(0.1), step=3, method="template", bore=(240.0, 202.0), tpl_box=box).fields
    rr = T["rotation"][0]
    check(T["drawn_at_whole_pixels"] is False and T["position_step_px"] is None and T["theta_step_deg"] is None,
          "a glyph drawn between pixels has no step")
    check(T["frames_solved"] == 100 and close(rr["dtheta_dt"], 0.1, 0.005),
          "a pointer turning 0.1 deg/s reads 0.1 deg/s", f"{rr['dtheta_dt']:+.4f} deg/s")
    check(rr["resid_rms"] < 0.03, "and follows the turn between pixels, not in whole-pixel treads",
          f"residual {rr['resid_rms']:.4f} deg (treads: ~0.1)")
    check(rr["resolvable_by"] == "scatter" and close(rr["resolvable_deg_per_s"], 2 * rr["dtheta_dt_se"], 1e-12)
          and rr["resolvable_deg_per_s"] < 0.02 and rr["sense"]["platform"] == "image-right",
          "the slowest rotation it could see is twice the fit's standard error, and 0.1 deg/s is well over it: a sense",
          f"{rr['resolvable_deg_per_s']:.4f} deg/s")
    L = "\n".join(sym.said(T))
    check("only as good as it" in L and "between pixels" in L and "standard error" in L, "and it prints all three")
    check(sym.cross_los_sense(0.02, 0.039)["platform"] is None and sym.cross_los_sense(0.05, 0.039)["platform"] == "image-right",
          "a rate under what can be seen is no sense; over it, a sense")
    H = sym.measure(_Overlay((255, 128, 0)), step=3, method="hue", bore=(240.0, 202.0)).fields
    check(H["position_step_px"] == 0.5 and close(H["theta_step_deg"], per_px / 2, 1e-2)
          and H["rotation"][0]["resolvable_by"] == "one step",
          "hue still places a box's centre to half a pixel, and its step still binds", f"{H['theta_step_deg']:.3f} deg")


def test_symbology_fits_the_circle_the_pointer_draws():
    """PR062's cyan "N" (MTS-B, 2021/04/12) circles a point 8.6 px from the reticle: about the reticle its radius ran
    from 206 to 191 px as it turned 136 deg, so the stage called it mislocated and its angles off by 3 deg. Glyphs
    drawn on that circle with 0.3 px of scatter and one in twenty mislocated: the circle is found to a fifth of a pixel,
    the mislocated ones dropped; a sweep of 25 deg (PR063's) is too short to fit one, and is left about the boresight."""
    print("\nsymbology: the circle the pointer draws, off the boresight")
    rng = np.random.default_rng(3)
    th = np.radians(np.linspace(188, 325, 300))
    x = 644.7 + 199.9 * np.sin(th) + rng.normal(0, 0.3, th.size)
    y = 366.0 - 199.9 * np.cos(th) + rng.normal(0, 0.3, th.size)
    bad = rng.random(th.size) < 0.05
    x[bad] += rng.normal(0, 25, bad.sum()); y[bad] += rng.normal(0, 25, bad.sum())
    c = sym.pointer_centre(x, y, (640.3, 358.5))
    check(c is not None and abs(c["x"] - 644.7) < 0.2 and abs(c["y"] - 366.0) < 0.2 and abs(c["r"] - 199.9) < 0.2,
          "the centre to a fifth of a pixel, 8.6 px from the reticle", c and f"({c['x']:.2f}, {c['y']:.2f}) r {c['r']:.2f}")
    check(c is not None and c["rms"] < 0.5 and (~c["kept"] & bad).sum() >= 0.8 * bad.sum() and (~c["kept"] & ~bad).sum() <= 2,
          "the mislocated glyphs dropped, the rest kept", c and f"rms {c['rms']:.2f}, dropped {(~c['kept']).sum()} of {bad.sum()} bad")
    th = np.radians(np.linspace(329, 354, 300))
    check(sym.pointer_centre(644.7 + 199.9 * np.sin(th), 366.0 - 199.9 * np.cos(th), (640.3, 358.5)) is None,
          "a sweep of 25 deg is too short: no circle fitted")


def test_symbology_reads_the_same_on_a_pool_as_in_one_process():
    """2026-10-09: the pointer is read on a pool, a frame a job (it was one process, frame after frame).
    Every frame is solved on its own, so the readings are the same to the bit, and so are the glyphs
    listed for a pointer no method found -- whose gradients are now made on the pool too."""
    print("\nsymbology: the same readings on a pool as in one process")
    box = (230, 40, 250, 64)
    for make, kw, what in ((lambda: _Overlay((255, 128, 0)), dict(method="hue", bore=(240.0, 202.0)), "an orange pointer, by hue"),
                           (lambda: _Turning(0.1), dict(method="template", bore=(240.0, 202.0), tpl_box=box), "a turning glyph, by template"),
                           (lambda: _Overlay((255, 255, 255)), {}, "a white pointer auto cannot see, and the glyphs it lists")):
        one, many = sym.measure(make(), step=3, procs=0, **kw).fields, sym.measure(make(), step=3, procs=2, **kw).fields
        check(repr(one) == repr(many), f"{what}: the same on two processes as in one",
              f"{one['frames_solved']} frames solved, {len(one.get('glyphs_to_try') or [])} glyphs listed")


# ---------------------------------------------------------------- kinematics
def test_the_three_equations_against_published_values():
    """PR113, as published in the Technical Note."""
    print("\nkinematics: the published PR113 reduction")
    k = kin.AngularScale.from_graticule(35.4)
    check(close(k.k, 2028.3, 0.1), "k from the graticule", f"{k.k:.1f} px/rad (published 2028.3)")
    om = kin.omega(142.0 * 30.0, k)
    check(close(om, 2.100, 0.002), "omega = v_px f / k", f"{om:.3f} rad/s (published 2.100)")
    check(close(25.0 / k.k, 0.01233, 1e-5), "object angular size", f"{25.0 / k.k:.5f} rad")
    check(close(kin.fov_from_k(k.k, 1920, small_angle=True), 54.2, 0.2),
          "small-angle FOV", f"{kin.fov_from_k(k.k, 1920, small_angle=True):.1f} deg (paper: ~54)")
    check(close(kin.fov_from_k(k.k, 1920), 50.7, 0.2),
          "full sec^2 FOV", f"{kin.fov_from_k(k.k, 1920):.1f} deg")
    k54s = 1920 / math.radians(54)
    k54f = 960 / math.tan(math.radians(27))
    check(close(k54s / k54f, 1.08, 0.005),
          "the small-angle form overstates k by 8 % at FOV 54", f"{k54s / k54f:.3f}")


def test_k_grows_toward_the_frame_edge():
    print("\nkinematics: k is not a constant across the frame")
    k0 = kin.AngularScale.from_fov(1920, 54.0, 0.0)
    corner = math.degrees(math.atan(math.hypot(960, 540) / kin.f_px_from_fov(1920, 54.0)))
    ke = k0.at(corner)
    check(ke.k > k0.k, "k is larger at the corner", f"{k0.k:.0f} -> {ke.k:.0f} px/rad")
    check(close(ke.k / k0.k, 1.34, 0.06), "by about a third", f"ratio {ke.k / k0.k:.2f} (paper: 34 %)")


def test_the_range_ratio_is_a_field_of_the_form_and_run():
    """Jacob, 2026-09-27: the speed from a reference object of known size assumed the object at the
    reference's range. `--range-ratio` (the form's "range ratio R_obj / R_ref", from the same KNOWN
    row) scales it, and the report says the ratio was given; without it the row still shows the
    factor, as before."""
    print("\nkinematics: the range ratio, given or not")
    from mcdonald import stages
    names = [k.name for k in stages.KNOWN]
    check("range_ratio" in names and names.index("range_ratio") == names.index("ref_m") + 1
          and next(k for k in stages.KNOWN if k.name == "range_ratio").flag == "--range-ratio",
          "a row of KNOWN, after the reference object's length, so the form and `run --range-ratio` both have it")
    track = {n: (100.0 + 30.0 * n, 200.0) for n in range(1, 31)}
    ref = dict(px=920.0, len_m=180.0)
    a = stages.kinematics(track, 30.0, 1920, "t", None, ref=dict(ref))
    b = stages.kinematics(track, 30.0, 1920, "t", None, ref=dict(ref, range_ratio=2.0))
    check(close(b.fields["scale_bar_m_per_s"], 2 * a.fields["scale_bar_m_per_s"], 1e-9) and a.fields["range_ratio"] is None
          and b.fields["range_ratio"] == 2.0, "the scale-bar speed scales with it, and the fields carry it",
          f"{a.fields['scale_bar_m_per_s']:.1f} -> {b.fields['scale_bar_m_per_s']:.1f}")
    check("2 times the reference's range" in b.result["scale-bar speed"] and "a ceiling" in a.result["scale-bar speed"],
          "the stage's line says at how many times the reference's range, or that it is a ceiling", b.result["scale-bar speed"][:70])
    rows = {}
    for name, f in (("without", a), ("with", b)):
        c = report.Case("t", "/tmp/x.mp4")
        f.into(c)
        rows[name] = next(ln for ln in c.markdown().splitlines() if "transverse relative speed" in ln)
    check("× R_obj/R_ref" in rows["without"] and "R_obj/R_ref = 2 (given)" in rows["with"] and "× R_obj/R_ref" not in rows["with"]
          and "**352 m/s**" in rows["with"], "the report's row: the factor left to the reader without it, the speed with it", rows["with"][:120])


def test_what_is_known_afterwards_and_the_speed_from_a_thing_of_known_size():
    """Jacob, 2026-10-09: "prompt the user to ask if any additional quantities are known (FOV, object of known
    reference size, range to object, etc.)". What can be given to a case already measured is what changes only the
    speed's arithmetic (`stages.AFTER`); a case keeps what it was told, and one written before it did is read off
    its command. A speed from a thing of known size is a physical answer, and the conclusion and the bottom line
    now say it, where they had said that nothing converts to a speed."""
    print("\nwhat is known: afterwards, and the speed from a thing of known size")
    from mcdonald import stages
    names = {k.name for k in stages.KNOWN}
    check(set(stages.AFTER) <= names and not {"size", "diameter", "names", "dark_below", "mask_rows"} & set(stages.AFTER),
          "what can be given afterwards is KNOWN's rows that only reckon, not those that change what other steps look at",
          ", ".join(stages.AFTER))
    old = report.Case("t", "/tmp/x.mp4")
    old.commands = ["mcdonald run x.mp4 --track t.csv --fov 30 --range 8046.72 --ref-px 120 --own-ship 180kt --skip layers"]
    new = report.Case("t", "/tmp/x.mp4")
    new.add("ingest", fields=dict(known={"fov": 12.5, "range_m": 3000.0}))
    new.commands = ["mcdonald run x.mp4 --fov 99"]
    check(stages.known_of(old) == {"fov": 30.0, "range_m": 8046.72, "ref_px": 120.0, "own_ship": "180kt"}
          and stages.known_of(new) == {"fov": 12.5, "range_m": 3000.0} and stages.known_of(report.Case("t", "/x")) == {},
          "a case keeps what it was told (`known` in its ingest step); an older one is read off the command it records",
          str(stages.known_of(old)))
    try:
        stages.add_known("/nonexistent_case.json", diameter=9.0)
        refused = False
    except ValueError as e:
        refused = "--diameter" in str(e) and "measure" in str(e)
    check(refused, "and what changes more than the arithmetic is refused before anything is read: measure again for that")
    track = {n: (100.0 + 30.0 * n, 200.0) for n in range(1, 31)}
    ref = dict(px=920.0, len_m=180.0)
    said = {}
    for name, r in (("same distance", dict(ref)), ("ratio", dict(ref, range_ratio=0.5))):
        c = report.Case("t", "/tmp/x.mp4")
        c.add("track", {"source": "t.csv"}, fields=dict(source="t.csv", frames=30, first=1, last=30))
        stages.scale(type("C", (), dict(W=1920, H=1080, n0=1, rgb=lambda self, n: np.zeros((1080, 1920, 3))))(),
                     ref_px=920.0, ref_m=180.0).into(c)
        stages.kinematics(track, 30.0, 1920, "t", None, ref=r).into(c)
        said[name] = (c.conclusion(), c.bottom_line(), c.stages["kinematics"]["fields"]["scale_bar_m_per_s"], c.in_short())
    (label, head), line, bar, short = said["same distance"]
    check(short == f"No farther than the reference object, it moved at most {bar:.0f} m/s across the line of sight (Mach 0.51)."
          and said["ratio"][3] == ("At 0.5 times the reference object's distance, it moved about "
                                   f"{said['ratio'][2]:.0f} m/s across the line of sight (Mach {said['ratio'][2] / report.A_SOUND:.2f})."),
          "the window's card says each in one short sentence: the limit, or the speed at the ratio given, across the line of sight "
          "(Jacob, 2026-11-23)", f"{short} | {said['ratio'][3]}")
    check(label == report.SUBSONIC and "If it is no farther away than the reference object of known size, the object moved at most "
          f"about {bar:.0f} m/s across the line of sight as the camera held it. That is under the speed of sound (Mach 0.51)." in head
          and "(180 m over 920 pixels)" in line and "It would be slower if nearer, and faster if farther" in line
          and "no more than Mach 0.51, under the speed of sound" in line and "Its real speed needs" not in line,
          "a thing of known size gives a speed: the conclusion says it, at most at that thing's distance, and the bottom line how",
          f"{label}: {head[:100]}")
    (label, head), line, bar, _ = said["ratio"]
    check("At 0.5 times the distance of the reference object of known size (as given), the object moved "
          f"about {bar:.0f} m/s across the line of sight as the camera held it." in head and "at 0.5 times that reference's distance, as given" in line
          and "no farther away than 0.5 times that reference's distance" in line,
          "and with a range ratio, at that ratio, said to be given", head[:100])


def test_every_stage_has_a_command_that_exists():
    """The window names, in an oval beside a moving bar, the command that does what it is busy with (Jacob,
    2026-10-19); while it measures, the stage under way's, from `stages.COMMAND`. Every stage `run_case` adds has one,
    and each is a command `mcdonald` has: a name that a terminal answers with "unknown command" would teach the wrong
    thing. A stage that records a command of its own in the case is named by it."""
    print("\nthe window's oval: each stage's command")
    import inspect
    from mcdonald import cli, stages
    check(set(stages.COMMAND) == set(stages.ORDER) and set(stages.COMMAND.values()) <= set(cli.COMMANDS),
          "every stage has a command, and every one is a command of mcdonald's", ", ".join(sorted(set(stages.COMMAND.values()))))
    import re
    src = inspect.getsource(stages.run_case)
    own = set(re.findall(r'f"mcdonald (\w+) ', src))
    check(own and own <= set(stages.COMMAND.values()), "the commands run_case records for its stages are among them", ", ".join(sorted(own)))


def test_the_stages_planned_are_the_ones_run_case_goes_through():
    """The window puts a jewel under step 3's bar for each stage Measure will go through (Jacob, 2026-10-20), counted
    before the first begins: `stages.planned`, in run_case's order, with co-motion only where a D is given, as run_case
    runs it only then -- and the horizon and the haze (2026-10-29) only where their height or visibility is."""
    print("\nthe window's jewels: the stages planned")
    from mcdonald import stages
    plain = [s for s in stages.ORDER if s not in stages.OPTIONAL]
    check(stages.planned() == plain and stages.planned(diameter=12.0, height="7000ft", visibility="20km", band="mwir") == stages.ORDER
          and stages.planned(diameter=12.0) == [s for s in stages.ORDER if s not in ("horizon", "haze", "focus")],
          "everything, in the order run_case goes through it; co-motion only with a D, the horizon with a height, the haze "
          "with a visibility", ", ".join(stages.planned()))
    check(stages.planned(skip=["layers", "integrity"]) == [s for s in plain if s not in ("layers", "integrity")]
          and stages.planned(skip=["comotion"], diameter=12.0) == plain and stages.planned(only=["survey", "report"]) == ["survey", "report"],
          "what is skipped is left out, and `only` is all there is")
    check(stages.asked_for(skip=["layers"]) == [s for s in stages.STAGES if s != "layers"],
          "and the stages asked for are run_case's own rule (`asked_for`)")


def test_the_scale_bar_route_reproduces_the_published_bound():
    """PR149: 920 px of hull, a 150-200 m vessel."""
    print("\nkinematics: the in-frame scale bar (PR149)")
    lo = kin.scale_bar_speed(604.5, 920.0, 150.0) * 1.94384
    hi = kin.scale_bar_speed(604.5, 920.0, 200.0) * 1.94384
    check(close(lo, 192, 2), "150 m LOA -> 192 kn", f"{lo:.0f} kn")
    check(close(hi, 255, 3), "200 m LOA -> 255 kn", f"{hi:.0f} kn (published ceiling 192-257)")
    check(close(kin.scale_bar_speed(604.5, 920.0, 180.0, range_ratio=0.5),
                kin.scale_bar_speed(604.5, 920.0, 180.0) * 0.5, 1e-9),
          "a nearer object scales down linearly with the range ratio")


def test_the_range_free_speed():
    print("\nkinematics: body-lengths per second (needs nothing)")
    v = kin.body_lengths_per_s(604.5, 4.18)
    check(close(v, 145, 1), "PR149 contact", f"{v:.0f} /s (published: above 110)")
    check(kin.body_lengths_per_s(100.0, 0) is None, "a zero size yields None, not infinity")


def test_a_speed_needs_everything_and_says_so():
    print("\nkinematics: the refusal to invent a speed")
    r = kin.Reduction(540.0, 30.0)
    check(r.speed() is None, "no k, no R -> no speed")
    check(len(r.missing) == 4, "and all four unknowns are named", ", ".join(r.missing))
    check("Nothing here converts to m/s" in r.report(), "the report says so plainly")

    r2 = kin.Reduction(540.0, 30.0, kin.AngularScale.from_fov(1920, 10.0), R_m=5000)
    check(r2.speed() is not None, "with k and R a speed appears")
    check(close(r2.lower_bound(), r2.omega * 5000, 1e-6), "theta=90 is the lower bound")
    check(r2.speed() >= r2.lower_bound() - 1e-9, "and no aspect angle goes below it")
    check("RELATIVE" in r2.report(), "and it is labelled relative, not object, speed")


def test_a_bad_track_cannot_produce_a_clean_number():
    """The PR142 lesson: a detection file is not a track. Spurious detections
    must be clipped, and motion that is not uniform must be flagged."""
    print("\nkinematics: robust fitting")
    t = np.arange(0, 3, 1 / 30)
    n = np.arange(len(t)) + 1
    x, y = 100 + 500 * t, 200 + 120 * t
    clean = np.column_stack([n, x, y])
    f = kin.fit_v_px(clean, 30.0)
    check(close(f["v_px"], math.hypot(500, 120), 0.01), "recovers a clean rate",
          f"{f['v_px']:.1f} px/s")
    check(f["uniform"], "and calls it uniform")

    dirty = clean.copy()
    dirty[::4, 1] += 700           # a quarter of frames latch onto something else
    fd = kin.fit_v_px(dirty, 30.0)
    check(close(fd["v_px"], math.hypot(500, 120), 3.0),
          "clips outliers and still recovers it", f"{fd['v_px']:.1f} px/s, {fd['n_clipped']} clipped")
    check(fd["n_clipped"] > 0, "and reports how many it dropped")

    curved = np.column_stack([n, 100 + 300 * t ** 2, y])
    fc = kin.fit_v_px(curved, 30.0, clip_sigma=1e9, iters=0)
    check(not fc["uniform"], "accelerating motion is flagged NOT uniform",
          f"residual {fc['resid_frac']:.1%} of span")
    check("NOT UNIFORM" in kin.Reduction(fc["v_px"], 30.0, fit=fc).report(),
          "and the reduction refuses to let it pass quietly")


def test_time_not_frames():
    """Repeated frames make position-against-frame a staircase; the rate
    against wall-clock time survives it."""
    print("\nkinematics: rates are against wall-clock time")
    fps, V = 30.0, 350.0                     # the object really moves 350 px/s
    n, x = [], []
    for i in range(1, 91):
        # every 7th frame repeats its predecessor: the display did not update,
        # so the recorded position is the PREVIOUS frame's, not this frame's
        src = i - 1 if i % 7 == 0 else i
        n.append(i)
        x.append(V * (src - 1) / fps)
    a = np.column_stack([n, x, np.zeros(len(n))])
    f = kin.fit_v_px(a, fps, clip_sigma=1e9, iters=0)
    check(close(f["v_px"], V, V * 0.02), "mean rate survives repeated frames",
          f"{f['v_px']:.1f} px/s (truth {V:.0f})")

    # the same data read per frame: the median survives, individual readings do not
    d = np.diff(x) * fps
    zero = float((np.abs(d) < 1).mean())
    double = float((d > 1.5 * V).mean())
    check(zero > 0.1 and double > 0.1,
          "while individual per-frame readings are 0 or double",
          f"{zero:.0%} read as stationary, {double:.0%} read as ~2x -- "
          "which is why a single frame pair is never a rate")


def test_the_speed_band_on_drawn_tracks():
    """K1 held by K8 (ROADMAP 0.4; docs/method.md section 32): the band's coverage on tracks drawn from the
    covariance it fits, the honest error of the average speed, no false alarm of a changing velocity on
    tracks that have none, and a planted acceleration seen. The tracks are `kin.simulate_track`'s: a line,
    a Matérn-3/2 wander of the given sill and range, a nugget, and an acceleration on top; the truth is the
    drawn velocity at every frame, the wander's own rate included."""
    print("\nkinematics: the speed band on drawn tracks (K8)")
    rng = np.random.default_rng(11)
    fps, n = 30.0, 120
    zs, inside, zbar, calls, mid = [], [], [], 0, []
    for _ in range(16):
        trk, truth = kin.simulate_track(n, fps, v=(120.0, -40.0), nugget=0.5, sill=5.0, range_s=1.0, rng=rng)
        band, series = kin.speed_band(trk, fps)
        vx, vy = np.array(truth["vx"]), np.array(truth["vy"])
        for k, true in (("vx", vx), ("vy", vy)):
            z = (np.array(series[k]) - true) / np.array(series["sd_" + k])
            zs.append(z)
            inside.append(np.abs(z) < 2)
            mid.append(abs(z[len(z) // 2]) >= 2)
        vb = np.hypot(*truth["vbar"])
        zbar.append((band["v_mean_px_per_s"] - vb) / band["v_mean_err_px_per_s"])
        calls += band["constant"]
    z_sd = float(np.concatenate(zs).std())
    cover = float(np.concatenate(inside).mean())
    traffic.rate(check, "the rate's ±2 sd band holds the drawn velocity about 95 % of the time (counted at each track's middle frame, "
                 "x and y: the frames of one track are not independent draws)", int(sum(mid)), len(mid), 0.0455,
                 f"{cover:.3f} of every frame over 16 tracks")
    check(0.75 <= z_sd <= 1.35, "and its sd is the right size", f"z sd {z_sd:.2f}")
    check(0.5 <= float(np.std(zbar)) <= 1.7, "the average speed's error is honest", f"z sd {np.std(zbar):.2f} over 16 tracks")
    traffic.rate(check, "a track that wanders is called constant hardly ever (1 % stated: a judgement, the band's power on this "
                 "wander is near 100 %)", calls, 16, 0.01, f"{calls} of 16 called constant")

    # B6: the speed along the path and the fastest, from paths drawn from the posterior, against the drawn truth
    hit_path, hit_fast, ratio_path, ratio_fast, ratio_max = [], [], [], [], []
    for _ in range(24):
        trk, truth = kin.simulate_track(n, fps, v=(60.0, -20.0), nugget=0.5, sill=8.0, range_s=0.5, rng=rng)
        band, _ = kin.speed_band(trk, fps)
        tt = (np.array(truth["frame"]) - 1) / fps
        vt = np.hypot(np.array(truth["vx"]), np.array(truth["vy"]))
        true_path = float(((vt[1:] + vt[:-1]) / 2.0 * np.diff(tt)).sum() / (tt[-1] - tt[0]))
        hit_path.append(abs(band["v_path_px_per_s"] - true_path) <= 1.96 * band["v_path_err_px_per_s"])
        hit_fast.append(abs(band["v_fast_px_per_s"] - vt.max()) <= 1.96 * band["v_fast_err_px_per_s"])
        ratio_path.append(band["v_path_px_per_s"] / true_path)
        ratio_fast.append(band["v_fast_px_per_s"] / vt.max())
        ratio_max.append(band["v_max"][1] / vt.max())
    traffic.rate(check, "B6: the speed along the path, from 200 drawn paths: its 95 % holds the drawn path's speed about nine times in "
                 "ten (the covariance is the fitted one, not the truth's: the survey's 90-95 %)", 24 - sum(hit_path), 24, 0.10,
                 f"held {sum(hit_path)} of 24")
    check(0.97 <= float(np.median(ratio_path)) <= 1.03, "and reads the drawn path's speed", f"median read/true {np.median(ratio_path):.3f}")
    traffic.rate(check, "the drawn fastest's 95 % holds the truth about nine times in ten, as the path's does", 24 - sum(hit_fast), 24, 0.10,
                 f"held {sum(hit_fast)} of 24")
    check(float(np.median(ratio_fast)) > float(np.median(ratio_max)),
          "the drawn fastest reads nearer the truth than the kriged mean's fastest, which reads low (the mean path is smoother than the path)",
          f"drawn fastest/true {np.median(ratio_fast):.3f}, kriged max/true {np.median(ratio_max):.3f}")
    check(band["path_draws"] == kin.PATH_DRAWS and band["v_path_px_per_s"] >= band["v_mean_px_per_s"] - 3 * band["v_path_err_px_per_s"],
          "the path speed is at least the net speed (a path is never shorter than the line from its start to its end)",
          f"path {band['v_path_px_per_s']:.1f}, net {band['v_mean_px_per_s']:.1f} px/s")

    # B2: the detector's memory -- a short wander (range 2 frames, sill 0.15 px, nugget 0.08: the planted dots' numbers) is
    # read as the line's, the velocity constant, the line's velocity held; a wander of the path's length is not
    from mcdonald import kriging as kg
    held, const, mem = 0, 0, 0
    tt = np.arange(200) / fps
    for _ in range(16):
        wx, wy = (kg.simulate(tt, (0.15 ** 2, 2.2 / fps, 0.08 ** 2), rng, nugget=False)[0] for _ in (0, 1))
        trk = {i + 1: (100.0 + 30.0 * tt[i] + wx[i] + rng.normal(0, 0.08), 200.0 + 12.0 * tt[i] + wy[i] + rng.normal(0, 0.08)) for i in range(200)}
        band, series = kin.speed_band(trk, fps)
        mem += bool(band["memory"]) and band["memory"]["x"] and band["memory"]["y"]
        const += band["constant"]
        held += abs(band["v_mean_px_per_s"] - math.hypot(30.0, 12.0)) <= 1.96 * band["v_mean_err_px_per_s"]
    traffic.rate(check, "a wander with the detector's memory (range about 2 frames) is read as the line's (missed 10 % of the time "
                 "stated: a judgement)", 16 - mem, 16, 0.10, f"memory on both coordinates {mem} of 16")
    traffic.rate(check, "and the velocity is constant (11 % of the planted straight dots were not: MEMORY_FRAMES)", 16 - const, 16, 0.11,
                 f"constant {const} of 16")
    traffic.rate(check, "and the line's velocity is held by the stated error (the GLS slope's, or the ends', the larger: 95 %)",
                 16 - held, 16, 0.05, f"{held} of 16")
    check("the detector's own memory" in kin.band_said(band, fps)[1] and "the line's" in band["kernel"],
          "the band's words say whose the wander is", kin.band_said(band, fps)[1][-160:])
    trk, _ = kin.simulate_track(n, fps, v=(120.0, -40.0), nugget=0.5, sill=5.0, range_s=1.0, rng=rng)
    band, _ = kin.speed_band(trk, fps)
    check(band["memory"] is None and not band["constant"], "a wander of the path's length (1 s) is the path's: nothing changes", str(band["range_s"]))

    quiet, loud, nug = 0, 0, []
    for _ in range(16):
        trk, truth = kin.simulate_track(n, fps, v=(120.0, -40.0), nugget=0.5, sill=0.0, rng=rng)
        band, _ = kin.speed_band(trk, fps)
        quiet += band["constant"]
        loud += band["accel_z"] is not None and band["accel_z"] >= kin.BAND_Z
        nug.append(max(band["nugget_px"]))
    traffic.rate(check, "a line with jitter is constant within its band (all but 1 % stated: a judgement, Δln L 10 is far out)",
                 16 - quiet, 16, 0.01, f"{quiet} of 16")
    traffic.rate(check, "and its velocity is not said to have changed (3 sigma: 0.27 %)", loud, 16, 0.0027,
                 f"{loud} of 16 at {kin.BAND_Z:.0f} sigma or more")
    check(0.35 <= float(np.median(nug)) <= 0.65, "the nugget is the jitter planted", f"median {np.median(nug):.2f} px for 0.5")

    seen, got = 0, []
    for _ in range(8):
        trk, truth = kin.simulate_track(n, fps, v=(120.0, -40.0), nugget=0.5, sill=2.0, range_s=1.0, accel=(200.0, 0.0), rng=rng)
        band, _ = kin.speed_band(trk, fps)
        seen += (not band["constant"]) and band["accel_z"] >= kin.BAND_Z
        got.append(band["accel_px_per_s2"])
    traffic.rate(check, "a planted acceleration of 200 px/s² is seen (missed 1 % of the time stated: a judgement, it is 35 sigma)",
                 8 - seen, 8, 0.01, f"{seen} of 8")
    check(abs(float(np.median(got)) - 200.0) < 40.0, "and read near its value", f"median {np.median(got):.0f} px/s² (the wander's own rate adds to it)")

    trk = {n: (100.0 + 18.0 * (n - 1), 50.0 + 2.0 * (n - 1)) for n in range(1, 40)}
    band, _ = kin.speed_band(trk, fps)
    check(band["constant"] and max(band["nugget_px"]) < 0.01 and abs(band["v_mean_px_per_s"] - math.hypot(18, 2) * fps) < 1e-3,
          "a drawn track that lies on its line exactly: constant, nugget nil, the rate exact",
          f"{band['v_mean_px_per_s']:.3f} px/s, nugget {max(band['nugget_px']):.4f}")
    check(kin.speed_band({n: (float(n), 0.0) for n in range(1, 6)}, fps) is None, "under 10 points there is no band")
    trk = {n: (100.0 + 18.0 * (n - 1) + (0.0 if n % 7 else -18.0), 50.0) for n in range(1, 60)}
    band, _ = kin.speed_band(trk, fps)
    check(band["repeats_dropped"] == 8, "a frame that repeats the one before is dropped first (the picture did not update)",
          f"{band['repeats_dropped']} dropped")
    a, _ = kin.speed_band(trk, fps)
    from mcdonald.rerun import _same
    diffs = []
    _same(band, a, "band", diffs)                    # to one part in a billion, as `share rerun` holds a case: another machine's rounding, no more
    check(not diffs, "and the same track gives the same band twice (nothing in it is random)", str(diffs[:4]))


def test_jumps_are_named_on_drawn_tracks():
    """E4 (ROADMAP 0.4; docs/method.md section 32): the band's one-pass 4-sigma clip replaced by jumps named -- a
    glitch, an excursion or a step, against a threshold drawn on the track's own frames and gaps. Clean drawn tracks
    have a jump named about one time in a hundred; a planted glitch or excursion is found, named and left out of the
    fit; a planted step is found, named and kept; a quantised track and one with no jitter at all are not jumpy."""
    print("\nkinematics: jumps named (E4)")
    rng = np.random.default_rng(4)
    fps, n = 30.0, 300
    named = 0
    for _ in range(40):
        trk, _ = kin.simulate_track(n, fps, v=(20.0, -5.0), nugget=0.4, sill=5.0, range_s=1.0, rng=rng)
        fr = np.array(sorted(trk), float)
        xy = np.array([trk[f] for f in sorted(trk)])
        named += bool(kin.jumps(fr, xy[:, 0], xy[:, 1], fps)["flags"])
    traffic.rate(check, "a clean wandering track has a jump named about one time in a hundred", named, 40, kin.JUMP_ALPHA, f"{named} of 40")
    j = kin.jumps(fr, xy[:, 0], xy[:, 1], fps)
    check(5.0 < j["threshold"] < 6.5 and kin.jumps(fr, xy[:, 0], xy[:, 1], fps)["threshold"] == j["threshold"],
          "the threshold is drawn on the track's own frames, the same every time", f"{j['threshold']:.2f} times the local scale over 300 frames")

    def planted(what):
        trk, _ = kin.simulate_track(n, fps, v=(20.0, -5.0), nugget=0.4, sill=5.0, range_s=1.0, rng=rng)
        if what == "glitch":
            trk[151] = (trk[151][0] + 6.0, trk[151][1])
        elif what == "excursion":
            for f in (151, 152, 153):
                trk[f] = (trk[f][0] + 6.0, trk[f][1] - 1.0)
        else:
            for f in range(151, n + 1):
                trk[f] = (trk[f][0] + 6.0, trk[f][1])
        band, _ = kin.speed_band(trk, fps)
        return band, [f for f in band["jumps"]["flags"] if abs(f["frame"] - 151) <= 2]
    band, near = planted("glitch")
    check(len(near) == 1 and near[0]["kind"] == "glitch" and near[0]["off"] == [151] and band["clipped"] == 1 and band["n"] == n - 1,
          "a planted 6-px glitch is found, named a glitch, and its point left out of the band's fit", str(near))
    band, near = planted("excursion")
    check(len(near) == 1 and near[0]["kind"] == "excursion" and near[0]["off"] == [151, 152, 153] and band["clipped"] == 3,
          "a 3-frame excursion of 6 px is named an excursion, its three points left out", str(near))
    band, near = planted("step")
    check(len(near) == 1 and near[0]["kind"] == "step" and near[0]["off"] == [] and band["clipped"] == 0 and band["n"] == n,
          "a 6-px step is found and named a step, and kept: dropping points cannot undo it", str(near))
    said = kin.jumps_said(band)
    check("a step kept" in said and "frame 151" in said and "the camera's field changed" in said, "and said as such", said[:150])

    trk = {f: (100.0 + 0.37 * f + (0.29 * (f - 150) if f > 150 else 0.0), 50.0 - 0.13 * f) for f in range(1, 301)}
    trk = {f: (round(x, 2), round(y, 2)) for f, (x, y) in trk.items()}     # interpolated boxes written to 0.01 px: no jitter
    fr = np.array(sorted(trk), float)
    xy = np.array([trk[f] for f in sorted(trk)])
    j = kin.jumps(fr, xy[:, 0], xy[:, 1], fps)
    check(not j["flags"] and j["grid_px"] == 0.01, "a track with no jitter that turns at a knot is not jumpy (the floor)", f"{len(j['flags'])} named")
    rng2 = np.random.default_rng(7)
    named = 0
    for _ in range(20):
        trk, _ = kin.simulate_track(n, fps, v=(60.0, 10.0), nugget=0.05, sill=2.0, range_s=1.0, rng=rng2)
        fr = np.array(sorted(trk), float)
        xy = np.round(np.array([trk[f] for f in sorted(trk)]), 1)        # a track written on a 0.1-px grid, its jitter under it
        j = kin.jumps(fr, xy[:, 0], xy[:, 1], fps)
        named += bool(j["flags"])
    traffic.rate(check, "a track written on a 0.1-px grid with less jitter than that is not jumpy (one in a hundred, as a clean track)",
                 named, 20, kin.JUMP_ALPHA, f"{named} of 20 named")
    check(j["grid_px"] == 0.1, "and the grid is read", f"{j['grid_px']} px")
    check(kin.jumps(np.arange(1, 6.0), np.zeros(5), np.zeros(5), fps) is None, "under 10 points there is no test")
    check(kin.jumps_said({"jumps": {"threshold": 5.6, "alpha": 0.01, "flags": []}}).startswith("none past 5.6 times"),
          "a track with no jump says the test found none")


def test_the_band_is_held_to_its_own_track():
    """E1 (ROADMAP 0.4; docs/method.md section 32): the band backtested on its own track, as a bank's value-at-risk model
    is -- its one-step innovations (`kriging.Model.innovations`) counted past +-1.96 (Kupiec), their misses tested for
    clustering (Christoffersen), for a rhythm left (Ljung-Box), a jitter that changes (ARCH) and the tails (Jarque-Bera),
    with a light and a reason. On tracks drawn from the band's own covariance the light is green about nine times in
    ten; a beat in the position turns it yellow with the beat's rate in the reason, and M8 holds the beat beside the
    wander; a band too narrow for its track is red."""
    print("\nkinematics: the band held to its own track (E1, M8)")
    from mcdonald import kriging as kg
    rng = np.random.default_rng(12)
    fps = 30.0
    t = np.arange(200) / fps
    y = kg.simulate(t, (25.0, 1.0, 0.25), rng)[0]
    m = kg.Model(t, y, float(t.mean()), dt=1 / fps)
    w = m.innovations()
    check(0.85 < float(np.std(w)) < 1.15 and abs(float(np.mean(w))) < 0.25, "the one-step innovations of a drawn series are N(0, 1)",
          f"mean {np.mean(w):+.2f}, sd {np.std(w):.2f}")
    lights = []
    for _ in range(20):
        trk, _ = kin.simulate_track(150, fps, v=(60.0, -20.0), nugget=0.5, sill=5.0, range_s=1.0, rng=rng)
        b, _ = kin.speed_band(trk, fps)
        lights.append(b["backtest"]["light"])
    traffic.rate(check, "on tracks drawn from its own covariance the band is green about nine times in ten", 20 - lights.count("green"),
                 20, 0.10, ", ".join(lights))
    traffic.rate(check, "and red next to never (past 99.99 % of a right band's misses)", lights.count("red"), 20, 1.0 - kin.BASEL[1])
    bt = b["backtest"]
    check(bt["n"] == 150 and 0 <= bt["share"] < 0.12 and len(bt["ljung_box_p"]) == 2 and kin.backtest_said(bt).startswith(bt["light"]),
          "its fields: the count of misses, each test's p by coordinate, and a sentence that begins with the light", kin.backtest_said(bt)[:120])

    # a beat in the position: a wingbeat of 0.8 px at 6 Hz, its phase drifting
    n = 240
    tt = np.arange(n) / fps
    trk, _ = kin.simulate_track(n, fps, v=(60.0, -20.0), nugget=0.3, sill=5.0, range_s=1.0, rng=rng)
    ph = rng.uniform(0, 2 * math.pi) + np.cumsum(rng.normal(0, 0.05, n))
    trk = {f: (x + 0.3 * math.sin(2 * math.pi * 6.0 * tt[f - 1] + ph[f - 1]), y + 0.8 * math.sin(2 * math.pi * 6.0 * tt[f - 1] + ph[f - 1]))
           for f, (x, y) in trk.items()}
    b, _ = kin.speed_band(trk, fps)
    beat, bt = b["beat"], b["backtest"]
    check(beat is not None and beat["without"]["light"] != "green" and 5.0 < beat["rhythm_hz"] < 7.0
          and any("a rhythm is left in it, strongest near" in r for r in beat["without"]["reasons"]),
          "a beat in the position: the band alone is not green, and the reason names a rhythm at the beat's rate",
          f"{beat and beat['without']['light']}: {beat and beat['without']['reasons']}")
    held = [h for h in beat["hz"] if h] if beat else []
    check(held and all(5.4 < h < 6.6 for h in held) and min(bt["ljung_box_p"]) > min(beat["without"]["ljung_box_p"]) * 1e3,
          "M8 holds it beside the wander as a beat at its rate, and the rhythm is gone from the innovations",
          f"beat at {held}, Ljung-Box p {min(beat['without']['ljung_box_p']):.1e} -> {min(bt['ljung_box_p']):.1e}, light {bt['light']}")
    said = kin.backtest_said(bt, beat)
    check("is held beside the wander as a beat at" in said and "the rate is the wander's" in said, "and says so", said[-150:])

    # the light's own rule, on innovations given
    tt = np.arange(300) / fps
    wide = kin.backtest({"x": rng.normal(0, 1.4, 300), "y": rng.normal(0, 1.4, 300)}, tt)
    check(wide["light"] == "red" and "too narrow for this track" in wide["reasons"][0], "a band too narrow for its track is red",
          f"{wide['share']:.1%} missed: {wide['reasons'][0][:60]}")
    tails = kin.backtest({"x": rng.standard_t(3, 300) / math.sqrt(3.0), "y": rng.normal(0, 1, 300)}, tt)
    check(tails["light"] != "green" and any("tails heavier than a normal's" in r for r in tails["reasons"]), "tails heavier than a normal's are a reason",
          "; ".join(tails["reasons"])[:100])
    check(kin.backtest({"x": np.zeros(20), "y": np.zeros(20)}, tt[:20]) is None, "under 30 points there is no backtest")


def test_a_beat_is_held_as_covariance():
    """M8 (ROADMAP 0.4; the pure-mathematics survey's §4.1): the Matérn-3/2 times cos 2 pi f r is a covariance (Schur's
    product theorem: its matrices have no negative eigenvalue), and fitted beside the wander by REML it finds a beat
    drawn into a series at its rate, its gain over the wander alone past BEAT_DLNL, while a series with no beat gains
    little from one."""
    print("\nkriging: a beat held as covariance (M8)")
    from mcdonald import kriging as kg
    t = np.arange(240) / 30.0
    D = t[:, None] - t[None, :]
    lo = min(float(np.linalg.eigvalsh(kg.beat32(D, 1.0, ell, hz)).min()) for ell in (0.2, 1.0, 5.0) for hz in (2.0, 7.0, 13.0))
    check(lo > -1e-8, "the Matérn times a cosine has no negative eigenvalue on a track's times", f"least {lo:.1e}")
    rng = np.random.default_rng(14)
    y = kg.simulate(t, (25.0, 1.0, 0.04, 0.5, 1.5, 6.0), rng)[0]
    plain = kg.Model(t, y, float(t.mean()), dt=1 / 30.0)
    beat = kg.Model(t, y, float(t.mean()), dt=1 / 30.0, warm=plain.theta, beat=6.3)
    gain = (plain.val - beat.val) / 2.0
    check(gain >= kin.BEAT_DLNL and abs(beat.theta[5] - 6.0) < 0.3 and len(beat.theta) == 6,
          "a beat drawn at 6 Hz (0.7 px) is found beside the wander at its rate", f"{beat.theta[5]:.2f} Hz, gain {gain:.0f}")
    y = kg.simulate(t, (25.0, 1.0, 0.04), rng)[0]
    plain = kg.Model(t, y, float(t.mean()), dt=1 / 30.0)
    gain = (plain.val - kg.Model(t, y, float(t.mean()), dt=1 / 30.0, warm=plain.theta, beat=6.0).val) / 2.0
    check(gain < kin.BEAT_DLNL, "a series with no beat gains little from one", f"gain {gain:.1f}")


def test_the_jitter_read_without_a_model():
    """E6 (ROADMAP 0.4; docs/method.md section 48): the band's nugget beside the jitter read with no model at all -- Roll's
    estimator one difference up, sqrt(-gamma_1 / 4) of the second differences, whose lag-1 autocorrelation is -2/3 for
    white jitter -- held to the band's own covariance drawn on the track's times: tracks drawn from a covariance with no
    beat are flagged about one time in a hundred (a binomial zone, E20), PR135's members, whose wingbeat REML's nugget takes
    in as jitter, are flagged at 0.4-0.7 of REML's nugget (the economics survey's 0.39-0.73), and PR144 is not (1.00)."""
    print("\nkinematics: the jitter read without a model (E6)")
    import traffic
    from mcdonald import forensics as vf, kriging as kg
    rng = np.random.default_rng(21)
    f = np.arange(1, 4001, dtype=float)
    s2, rho, pairs = kin.second_differences(f, rng.normal(0, 0.5, 4000))
    check(abs(math.sqrt(s2) - 0.5) < 0.03 and abs(rho + 2 / 3) < 0.03 and pairs == 3997,
          "white jitter: the nugget read without a model is the jitter's, rho_1 of the second differences -2/3",
          f"{math.sqrt(s2):.3f} px for 0.5, rho_1 {rho:+.3f}")
    gaps = np.r_[np.arange(1, 50), np.arange(60, 90, 2)].astype(float)
    check(kin.second_differences(gaps[50:], np.zeros(len(gaps) - 50)) is None,
          "on frames every other one there are no second differences on consecutive frames: no reading")
    fps, n, flagged = 30.0, 150, 0
    t = np.arange(n) / fps
    for _ in range(20):
        models = {c: kg.Model(t, kg.simulate(t, (25.0, 1.0, 0.16), rng)[0] + 40.0 * t, float(t.mean()), dt=1 / fps) for c in ("x", "y")}
        mf = kin.model_free(np.arange(1, n + 1, dtype=float), models)
        flagged += mf["beat"]
    traffic.rate(check, "tracks drawn with a wander and jitter and no beat are flagged about one time in a hundred",
                 flagged, 20, kin.FREE_ALPHA)
    golden = Path(__file__).resolve().parent / "golden"
    import csv as _csv
    rows = [r for r in _csv.DictReader(open(golden / "pr135_tracks.csv")) if r["letter"] == "A" and r["x"] and r["y"]]
    trk = {int(r["frame"]): (float(r["x"]), float(r["y"])) for r in rows}
    b, _ = kin.speed_band(trk, 29.97)
    mf = b["model_free"]
    said = kin.model_free_said(b)
    check(mf["beat"] and max(mf["x"]["ratio"], mf["y"]["ratio"]) < 0.8 and min(mf["x"]["rho1"], mf["y"]["rho1"]) > -0.45
          and "a beat in the track" in said,
          "PR135's bird A: flagged, the jitter read without a model well under REML's nugget, rho_1 far above -2/3",
          f"ratio {mf['x']['ratio']:.2f}/{mf['y']['ratio']:.2f}, rho_1 {mf['x']['rho1']:+.2f}/{mf['y']['rho1']:+.2f}, p {mf['x']['p']:.3f}")
    b, _ = kin.speed_band(vf.read_track(golden / "pr144_track.csv"), 30.0)
    mf = b["model_free"]
    check(not mf["beat"] and mf["agrees"] and 0.75 < mf["x"]["ratio"] < 1.15 and "REML's nugget agrees" in kin.model_free_said(b),
          "PR144: not flagged, and REML's nugget agrees with the jitter read without a model",
          f"ratio {mf['x']['ratio']:.2f}/{mf['y']['ratio']:.2f} inside {mf['x']['ratio_range'][0]:.2f}-{mf['x']['ratio_range'][1]:.2f}")
    a, _ = kin.speed_band(vf.read_track(golden / "pr144_track.csv"), 30.0)
    check(a["model_free"] == b["model_free"], "and the same track reads the same twice (its draws are seeded)")


def test_constant_is_an_upper_bound():
    """E12 (ROADMAP 0.4; docs/method.md section 32): where the band says the speed is constant it says that no change was
    seen, not that there was none (the pile-up problem), so it gives the largest steady change of speed it could have
    missed: on lines with jitter and a steady acceleration too small to show, the bound holds the truth about 95 % of the
    time; where the band sees a wander but its change over the stretch is within its noise, the band's own change and
    error bound it; where the change is seen, there is no bound to give."""
    print("\nkinematics: \"constant\" as an upper bound (E12)")
    rng = np.random.default_rng(13)
    fps, n = 30.0, 120
    v = np.array([60.0, -20.0])
    u = v / np.linalg.norm(v)
    held, const, bounds = 0, 0, []
    for _ in range(20):
        trk, truth = kin.simulate_track(n, fps, v=tuple(v), nugget=0.5, sill=0.0, accel=tuple(0.2 * u), rng=rng)
        b, _ = kin.speed_band(trk, fps)
        if not b["constant"]:
            continue
        const += 1
        cb = b["change_bound"]
        held += abs(0.2 * (n - 1) / fps) <= cb["dv_max_px_per_s"]
        bounds.append(cb["dv_max_px_per_s"])
    traffic.rate(check, "a steady change of 0.8 px/s over 4 s under half a pixel of jitter: the band says constant (seen 5 % of the "
                 "time stated: a judgement)", 20 - const, 20, 0.05, f"{const} of 20 constant")
    traffic.rate(check, "and its bound holds the change (95 %)", const - held, const, 0.05,
                 f"the bound held {held} of {const}; median bound {np.median(bounds):.1f} px/s")
    second = kin.band_said(b, fps)[1]
    check(second.startswith("constant within its band") and "a steady change of its speed of more than" in second
          and "would have shown (95 %)" in second, "and the band's own words say so", second[-110:])
    trk = {f: (100.0 + 18.0 * (f - 1), 50.0 + 2.0 * (f - 1)) for f in range(1, 40)}
    b, _ = kin.speed_band(trk, fps)
    check(b["constant"] and b["change_bound"]["dv_max_px_per_s"] < 1e-3, "a track exactly on its line: the bound is nil", str(b["change_bound"]))
    trk, _ = kin.simulate_track(n, fps, v=(60.0, -20.0), nugget=0.5, sill=2.0, range_s=1.0, accel=(200.0, 0.0), rng=rng)
    b, _ = kin.speed_band(trk, fps)
    check(b["change_bound"] is None and b["accel_z"] >= kin.BAND_Z, "a change the band sees needs no bound", f"{b['accel_z']:.1f} sigma")


def test_the_speed_band_on_recorded_tracks():
    """The band on the tracks vendored in tests/golden, against the kriging survey's anchor (uap
    `analysis/methods/kriging_methods_survey.md` §1.1, 2026-10-15/16, the same model on the same tracks): the
    nugget is the centroid's jitter, sub-pixel on every spot-filter track; the band is tighter than a pair of
    frames by the survey's ratios; and PR43's streak, which the Technical Note reads as a rate rising from about
    7 to 33 px/frame, is described rather than refused."""
    print("\nkinematics: the speed band on recorded tracks")
    from mcdonald import forensics as vf
    golden = Path(__file__).resolve().parent / "golden"
    anchor = {"pr055_sphere_track.csv": (0.50, 8.0), "pr071_object_track.csv": (0.33, 4.0), "pr144_track.csv": (0.80, 7.0),
              "pr23_object_track.csv": (0.65, 2.1), "wa9ony5_balloon_track.csv": (0.44, 7.9)}
    for name, (nugget, ratio) in anchor.items():
        band, series = kin.speed_band(vf.read_track(golden / name), 30.0)
        got = max(band["nugget_px"])
        tighter = band["pairs_sd_px_per_s"] / band["band_err_px_per_s"]
        check(0.5 * nugget <= got <= 1.6 * nugget, f"{name}: the nugget is the survey's {nugget:.2f} px", f"{got:.2f} px")
        check(tighter >= 0.6 * ratio, f"   and the band is tighter than the scatter of single pairs of frames by about {ratio:.0f}x", f"{tighter:.1f}x")
        check(not band["constant"], "   the velocity wanders (no recorded track is a line with white jitter)", f"dlnl {band['dlnl']:.0f}")
    band, _ = kin.speed_band(vf.read_track(golden / "pr144_track.csv"), 30.0)
    check(band["windows"] > 1 and band["n"] > kin.BAND_NMAX, "PR144's 672 points are read window by window", f"{band['windows']} windows")
    band, _ = kin.speed_band(vf.read_track(golden / "flir1_exit_track.csv"), 30.0)
    step = [f for f in band["jumps"]["flags"] if f["frame"] == 2235]
    check(step and step[0]["kind"] == "step" and step[0]["px"] > 25 and band["clipped"] == 0 and "a step kept" not in (kin.jumps_said(band) or "")
          and "6 steps kept (27.2 px at frame 2235" in kin.jumps_said(band),
          "FLIR1's exit: the 27-px step at its field change (frame 2235) is named a step and kept (E4)", kin.jumps_said(band)[:110])
    second = kin.band_said(band, 30.0)[1]
    check(not band["constant"] and abs(band["accel_z"]) < kin.BAND_Z and band["change_bound"]
          and "; within its noise: its speed along the track changed by less than" in second,
          "and its change of speed over the stretch, within its noise, is bounded (E12)", second[-110:])
    band, _ = kin.speed_band(vf.read_track(golden / "pr055_sphere_track.csv"), 30.0)
    check(band["clipped"] == 3 and [f["frame"] for f in band["jumps"]["flags"] if f["kind"] == "glitch"] == [1207, 1210, 1268],
          "PR055's sphere: three glitches of 2-3 px named and left out of its band", kin.jumps_said(band)[:110])
    band, _ = kin.speed_band(vf.read_track(golden / "flyer5_paper_track.csv"), 60.0)
    check(max(band["nugget_px"]) < 0.15 and band["v_min"][1] < 120 < 160 < band["v_max"][1],
          "Galileo flyer 5's paper track: the bird holds to a tenth of a pixel and speeds up along it",
          f"nugget {max(band['nugget_px']):.2f} px, {band['v_min'][1]:.0f}-{band['v_max'][1]:.0f} px/s")


def test_the_speed_band_in_the_stage_and_the_report():
    """What the stage records and the report says of it: the band's fields beside the line's, the files beside
    the case, and the words -- an average over a changing speed in place of a refusal, the constant case said
    as such, the band's absence NO POWER."""
    print("\nkinematics: the speed band in the stage and the report")
    from mcdonald import forensics as vf, stages
    import json as _json
    import tempfile
    golden = Path(__file__).resolve().parent / "golden"
    with tempfile.TemporaryDirectory() as td:
        trk = vf.read_track(golden / "pr055_sphere_track.csv")
        f = stages.kinematics(trk, 30.0, 1920, "pr055", out=str(Path(td) / "pr055"))
        b = f.fields["band"]
        check(b and not b["constant"] and not f.fields["uniform"] and "speed band" in f.result and "speed change" in f.result,
              "PR055's sphere: not uniform, and the band says how the speed ran", f.result["speed change"][:90])
        check("ran from 26 to 99 px/s" in f.result["uniform_motion"] and "an average over a changing speed" not in f.result.get("body-lengths/s", ""),
              "the not-uniform line carries the band's range", f.result["uniform_motion"])
        check(all(Path(x).exists() for x in f.files) and [Path(x).name for x in f.files] == ["pr055_speed.csv", "pr055_speed.png", "pr055_load.png"],
              "the rate frame by frame and its figure are written beside the case, and after them the turn as a load (method "
              "section 61: nothing here says the camera moved)", ", ".join(Path(x).name for x in f.files))
        rows = [l for l in Path(f.files[0]).read_text(encoding="utf-8").splitlines() if l and not l.startswith("#")]
        check(len(rows) == b["n"] + 1 and rows[0].startswith("frame,t_s,vx_px_per_s"), "the CSV has a row a point under its header", rows[0])
        _json.dumps(f.fields)
        c = report.Case("pr055", str(Path(td) / "pr055.mp4"))
        f.into(c)
        line = c.bottom_line()
        check("speed across the picture changed" in line and "the least 26 and the most 99" in line and "not a speed it held" in line,
              "the bottom line describes the change instead of refusing", line[:160])
        row = c.summary()[0]
        check("ran from 26 to 99 px/s" in row[3] and "not a rate it held" in row[3], "and the summary's row says it", row[3][:120])
        check(f.result.get("band backtest", "").startswith(b["backtest"]["light"] + ": ") and
              f"held to its own track, the band is {b['backtest']['light']}" in row[3]
              and f"held to its own track, the band is {b['backtest']['light']}" in Path(f.files[0]).read_text(encoding="utf-8").splitlines()[0],
              "the band's backtest (E1): its light and reasons in the stage, the light in the summary's row and the CSV's header",
              f.result.get("band backtest", "")[:120])
        check(any(n.startswith("The track is not uniform straight-line motion: the speed ran from") for n in f.notes),
              "the note begins as add_known expects (KIN_NOTES) and goes on with the band")
        g = stages.kinematics(trk, 30.0, 1920, "pr055", size_px=12.0)
        check("[the line's rate over a changing speed: it ran from 26 to 99 px/s (the speed band)]" in g.result["body-lengths/s"],
              "a speed in body lengths of a changing speed is marked the line's rate, not unquotable", g.result["body-lengths/s"][-70:])
        check("along its path (the distance it travelled over the time) and" in f.result["speed band"]
              and "start to finish (the displacement over the time)" in f.result["speed band"]
              and b["v_path_px_per_s"] > 1.2 * b["v_mean_px_per_s"] and "Along its path it averaged" in line and "from start to finish" in line
              and "along its path" in row[3],
              "B6: the two speeds are named in the stage's line, the bottom line and the summary's row, and the sphere's path speed is well over its net",
              f"path {b['v_path_px_per_s']:.1f}, net {b['v_mean_px_per_s']:.1f} px/s")
        check("NOT UNIFORM" in g.carry["reduction"].report() and "numbers below are for the line's rate; the track ran" in g.carry["reduction"].report(),
              "the reduction's own print says the same")

        trk = {n: (100.0 + 18.0 * (n - 1), 50.0 + 2.0 * (n - 1)) for n in range(1, 40)}
        f = stages.kinematics(trk, 30.0, 1920, "t")
        c = report.Case("t", "/tmp/t.mp4")
        f.into(c)
        floor = f.fields["band"]["rate_floor_px_per_s"]
        check(f.fields["band"]["constant"] and "constant within its band" in f.result["speed change"]
              and f"Its speed held steady to within ±{f.fields['band']['band_err_px_per_s']:.0f} pixels a second. A steady change in its speed "
              "of more than 0.0 pixels a second over the 1.3 s would have shown (95 % sure)." in c.bottom_line() and "± 0.00" in c.summary()[0][2]
              and "a steady change of its speed of more than 0.0 px/s" in c.summary()[0][3]
              and abs(floor - kin.RATE_FLOOR * 30.0) < 1e-9 and abs(f.fields["band"]["band_err_px_per_s"] - floor) < 1e-3,
              "a constant rate is said to be, with its band and the most it could have changed (E12), in the stage, the bottom "
              "line and the row; on an exact line the band is the floor (F9: 1/60 px a frame, 0.5 px/s at 30 fps)", c.summary()[0][2])
        f = stages.kinematics({n: (float(n), 0.0) for n in range(1, 6)}, 30.0, 1920, "t")
        check(f.fields["band"] is None and dict(f.no_power).get("speed band", "").startswith("fewer than 10 points"),
              "a track too short for a band: NO POWER, and the line's rate stands", f.result["v_px"])


def _pinhole(X0, V, k, c, t):
    X = np.asarray(X0, float)[None, :] + np.asarray(V, float)[None, :] * t[:, None]
    return np.c_[c[0] + k * X[:, 0] / X[:, 2], c[1] + k * X[:, 1] / X[:, 2]]


WANDER_FALSE = 4          # of 40 slowly wandering size series, the most that may pass as looming (these seeds give 3; the sweep 2 in 100)
WANDER_RATE = 0.02       # that sweep's rate, which the binomial zone holds the 40 to (E20): 2-5 of 40 yellow, 6 red


def test_what_survives_the_missing_variables():
    """ROADMAP 0.4, objective 3 (docs/method.md section 33): the projective constant-velocity test, the turn radius in
    body widths and the smear number, each on drawn tracks whose answer is known by construction -- a pinhole camera
    and an object at constant velocity, one that closes (t_z, the aspect angle and v / R recovered), one far away
    (no closing seen), one that curves (the test fails as it should); an arc of known radius for the turn."""
    print("\nprojective: what survives the missing variables")
    from mcdonald import projective as pj
    rng = np.random.default_rng(5)
    fps, k, c = 30.0, 1920 / math.radians(30), (960.0, 540.0)
    t = np.arange(0, 1.0, 1 / fps)
    X0, V = np.array([-200.0, 50.0, 1000.0]), np.array([60.0, -10.0, -400.0])          # crosses the camera's plane at 2.5 s
    p = _pinhole(X0, V, k, c, t) + rng.normal(0, 0.5, (len(t), 2))
    trk = {i + 1: tuple(p[i]) for i in range(len(t))}
    f = pj.fit(trk, fps, k=k, centre=c)
    Xl = X0 + V * t[-1]
    v_over_R = np.linalg.norm(V) / np.linalg.norm(Xl)
    theta = math.degrees(math.acos(abs(np.dot(V, Xl)) / np.linalg.norm(V) / np.linalg.norm(Xl)))
    hw = (f["t_z_band"][1] - f["t_z_band"][0]) / 2
    check(f["closing"] is True and abs(f["t_z"] - 2.5) < 0.15 and 0.01 < hw < 0.1 and abs(hw - f["t_z_err"]) < 1e-12,
          "a closing object: the model fits, t_z found with its band, one of its errors either side (over 100 such draws "
          "the band holds the truth 85 % of the time, its 95 % 98 %; 2026-10-31)",
          f"t_z {f['t_z']:.2f} ({f['t_z_band'][0]:.2f}-{f['t_z_band'][1]:.2f}) for 2.5")
    # t_z's error under the track's own covariance (the pure-mathematics survey's M5, its other half): the same object
    # with jitter that has memory (AR(1), φ 0.6, as a centroid drifts for a few frames), where the residual bootstrap
    # it replaced, resampling the points as if each were drawn alone, held the truth 39 % of the time at 16-84 % and 70 %
    # at 2.5-97.5 % (100 draws, 2026-10-30; the sandwich with two ranges of wander 71 and 94 %, 2026-10-31)
    held, n_tz = [0, 0], 0
    for seed in range(30):
        g = np.random.default_rng(700 + seed)
        e = np.zeros((len(t), 2))
        e[0] = g.normal(0, 0.5, 2)
        for i in range(1, len(t)):
            e[i] = 0.6 * e[i - 1] + g.normal(0, 0.5 * math.sqrt(1 - 0.6 ** 2), 2)
        h = pj.fit({i + 1: tuple(q) for i, q in enumerate(_pinhole(X0, V, k, c, t) + e)}, fps)
        if h.get("t_z_err"):
            n_tz += 1
            held = [held[0] + (abs(h["t_z"] - 2.5) <= h["t_z_err"]), held[1] + (abs(h["t_z"] - 2.5) <= 1.959964 * h["t_z_err"])]
    traffic.rate(check, "with jitter that has memory, t_z is given an error nearly every time (5 % stated: a judgement)", 30 - n_tz, 30, 0.05,
                 f"{n_tz} of 30")
    traffic.rate(check, "and t_z's error is the track's own covariance's: within one error about as often as it says (71 % on 100 draws, "
                 "2026-10-31, held both ways)", n_tz - held[0], n_tz, 0.29, f"{held[0]} of {n_tz} within one error", two_sided=True)
    traffic.rate(check, "and within 1.96 (94 % on 100 draws)", n_tz - held[1], n_tz, 0.06, f"{held[1]} of {n_tz} within 1.96")
    check(abs(f["v_over_R"] - v_over_R) < 0.1 * v_over_R, "its speed in units of its range at the last frame", f"{f['v_over_R']:.3f} for {v_over_R:.3f} /s")
    check(abs(f["psi_deg"] - theta) < 1.0, "and the aspect angle there, from the vanishing point with k", f"{f['psi_deg']:.1f}° for {theta:.1f}°")
    check(f["rms"] < 1.25 * f["rms_quad"] and f["rms"] < 0.5 * f["rms_const"], "it describes the track as a free quadratic does, and constant image speed does not",
          f"{f['rms']:.2f} px against {f['rms_quad']:.2f} and {f['rms_const']:.2f}")
    check(f["fits"] is True and f["misfit"] < 1.5 and abs(f["jitter_px"] - 0.5 * math.sqrt(2)) < 0.15,
          "and it fits to the track's own jitter (the larger of two readings of it): the half pixel drawn", f"{f['misfit']:.2f} times {f['jitter_px']:.2f} px")
    X0, V = np.array([-200.0, 50.0, 10000.0]), np.array([600.0, -100.0, -4.0])          # far away: the range hardly changes
    p = _pinhole(X0, V, k, c, t) + rng.normal(0, 0.5, (len(t), 2))
    f = pj.fit({i + 1: tuple(p[i]) for i in range(len(t))}, fps)
    check(f["closing"] is False and f["straight_rms"] < 1.0 and f["fits"] is True, "a far object at constant velocity: no closing seen, the track straight",
          f"straight to {f['straight_rms']:.2f} px, t_z {f['t_z']:.0f} s, {f['misfit']:.2f} times its jitter")
    # the same far object under a camera that sways by 2 px (the slew a gimbal adds), its centroid read to a tenth: the
    # models, compared only with one another, still pass it (no closing seen); held to its jitter, constant speed
    # follows only its trend (PR077's loop and PR135's members, the pure-mathematics survey, 2026-10-29)
    p = (_pinhole(X0, V, k, c, t) + rng.normal(0, 0.1, (len(t), 2))
         + 2.0 * np.c_[np.sin(2 * math.pi * t / 0.8), np.cos(2 * math.pi * t / 1.1)])
    f = pj.fit({i + 1: tuple(p[i]) for i in range(len(t))}, fps)
    said = pj.said(f)["constant velocity"]
    check(f["closing"] is False and f["fits"] is False and f["misfit"] > 2 * pj.NUGGETS and "describes its trend" in said
          and "no time to the camera's plane" in said and pj.trend_px(f) == f"{f['rms_const']:.1f}",
          "a camera's sway: the models pass it, but held to its jitter the model follows only the trend, and says so",
          f"{f['misfit']:.1f} times its jitter ({f['jitter_px']:.2f} px)")
    # "no closing seen" as a bound (M5): the band's change of speed along the track bounds how fast the depth changed,
    # if it flew straight at a steady speed -- held to drawn objects whose depth rate is known (2026-10-29: four
    # approaches and retreats, 40 draws each, held the truth 40, 40, 38 and 36 times at 95 %)
    held, n_dep = 0, 0
    for seed in range(20):
        g = np.random.default_rng(300 + seed)
        T2 = np.arange(0, 2.0, 1 / fps)
        q = _pinhole([-200.0, 50.0, 5000.0], [600.0, -100.0, -100.0], k, c, T2) + g.normal(0, 0.5, (len(T2), 2))
        d = pj.fit({i + 1: tuple(q[i]) for i in range(len(T2))}, fps, boot=0)["depth"]
        n_dep += d is not None
        held += d is not None and d["rate_max_per_s"] >= 100.0 / (5000.0 - 100.0 * T2[-1])
    traffic.rate(check, "no closing seen, bounded (refused 5 % of the time stated: a judgement)", 20 - n_dep, 20, 0.05, f"{n_dep} of 20")
    traffic.rate(check, "and the depth's rate is under the bound the speed change gives (95 %)", n_dep - held, n_dep, 0.05,
                 f"{held} of {n_dep} for a truth of {100.0 / (5000.0 - 100.0 * T2[-1]):.4f}/s")
    far = pj.fit({i + 1: tuple(p_) for i, p_ in enumerate(_pinhole(X0, V, k, c, t) + rng.normal(0, 0.5, (len(t), 2)))}, fps, boot=0)
    d = far["depth"]
    check(d and d["rate_max_per_s"] >= 4.0 / 10000.0 and math.isfinite(d["T_closing_min_s"]) and math.isfinite(d["T_receding_min_s"])
          and "its depth changed by less than" in pj.said(far)["constant velocity"] and "says nothing" not in pj.said(far)["constant velocity"],
          "and said in place of 'the track says nothing of how its range changed'", pj.said(far)["constant velocity"][-120:])
    flat = dict(v_mean_px_per_s=600.0, vx_mean=600.0, vy_mean=0.0, t0=0.0, t1=1.0, dv_xy=[0.0, 0.0],
                dv_err_xy=[1e-6, 1e-6])
    check(pj.depth_bound(flat)["rate_max_per_s"] < 1e-5 and pj.depth_bound(flat, floor=5.0)["rate_max_per_s"] > 0.005,
          "a band that reads the velocity as unchanging to within nothing (its wander fitted to nothing) is floored by a "
          "free quadratic's error, which `fit` gives it")
    # the mean speed is the ends' geometric mean under the model (session 13, 2026-10-30): every change of speed has its T,
    # past twice the mean too, where the split v -/+ dv / 2 went through zero
    off = 0.0
    for T_, L_ in ((100.0, 2.0), (10.0, 35.0), (1.0, 9.0), (-50.0, 2.0), (-40.0, 35.0), (-3.0, 2.0)):
        a_ = 1000.0
        v_, dv_ = a_ / (T_ * (T_ + L_)), a_ / T_ ** 2 - a_ / (T_ + L_) ** 2
        off = max(off, abs(pj._T_from(abs(v_), dv_ * (1 if v_ > 0 else -1), L_) / T_ - 1.0))
    check(off < 1e-9, "T from the mean speed and the change of speed, exactly, closing and receding, at r 1.02 to 10", f"{off:.1g}")
    band_of = lambda dv, a=None, b=None: dict(v_mean_px_per_s=100.0, vx_mean=100.0, vy_mean=0.0, t0=0.0, t1=2.0, dv_xy=[dv, 0.0],
                                              dv_err_xy=[1.0, 1.0], v_start=[0.0, a, 1.0], v_end=[2.0, b, 1.0])
    d = pj.depth_bound(band_of(250.0, 39.0, 289.0))
    check(d is not None and d["dv_err_px_per_s"] > 0.1 * 250.0 and math.isfinite(d["T_closing_min_s"]) and d["T_closing_min_s"] < 2.0,
          "a change past twice the mean has its bound now, with a tenth of the change in its error (the band's ends lag a steep curve)",
          f"{100 * d['rate_max_per_s']:.0f} % a second" if d else "none")
    got, why = pj.depth_read(band_of(450.0, 12.0, 830.0))
    check(got is None and "more than 4 times over" in why, "past DEPTH_X times the mean no bound, and it says why", why)
    got, why = pj.depth_read(band_of(30.0, 300.0, 330.0))
    check(got is None and "the track's wander's" in why, "ends three times the mean are no straight flight's: the model has their "
          "geometric mean equal to it, and it says so", why)
    check(pj.depth_read(band_of(30.0, 85.0, 115.0))[0] is not None and pj.depth_bound({}) is None and pj.depth_read({}) == (None, None),
          "ends about the mean are read; no band, no reason to give")
    closing_ = band_of(90.0, 65.0, 155.0)
    check(pj.depth_read(closing_, t_z=5.8)[0] is not None and pj.depth_read(closing_)[0] is not None,
          "a bound is of the trend the test chose: a change of speed that trend draws is read")
    got, why = pj.depth_read(closing_, t_z=2.4)
    check(got is None and "not that trend's" in why, "one that trend does not draw is none: a link hopping on a large object reads its ends' speed anywhere", why)
    held, n_dep = 0, 0
    for seed in range(12):                                   # r = 2.4, x = 2: 6 of 10 on the geometric form alone, every one of 12 with the share
        g = np.random.default_rng(800 + seed)
        T2, L2 = np.arange(61) / 30.0, 2.0
        T3 = L2 / (2.414 - 1.0)
        a_ = 1200.0 * T3 * (T3 + L2) / L2
        q = np.c_[300 + a_ / (L2 + T3 - T2) - a_ / (L2 + T3), 200 + 0.0 * T2] + g.normal(0, 0.5, (61, 2))
        d = pj.depth_bound(pj.band_of({i + 1: tuple(q[i]) for i in range(61)}, 30.0))
        n_dep += d is not None
        held += d is not None and d["rate_max_per_s"] >= 1.0 / T3
    traffic.rate(check, "a drawn approach whose speed changes by twice its mean: bounded (refused 5 % of the time stated: a judgement)",
                 12 - n_dep, 12, 0.05, f"{n_dep} of 12")
    traffic.rate(check, "and the bound holds the truth (95 %)", n_dep - held, n_dep, 0.05, f"{held} of {n_dep}")
    wander = {i + 1: (300 + 40 * math.cos(i / 6.0) + 0.05 * i, 300 + 40 * math.sin(i / 6.0)) for i in range(120)}
    wa = pj.depth_read(pj.band_of(wander, 30.0))
    check(wa[0] is None and wa[1], "a track looping over a short chord gets no bound, and the reason", str(wa[1])[:90])
    far_f = dict(closing=False, fits=True, misfit=2.0, jitter_px=0.5, straight_rms=1.0, rms_const=1.0, depth=None, depth_none="no bound on how fast its depth changed: X")
    far_t = dict(far_f, fits=False, rms=1.0, rms_quad=1.0, depth_none="no bound on how fast its depth changed: Y")
    check("and no bound on how fast its depth changed: X" in pj.said(far_f)["constant velocity"]
          and "; no bound on how fast its depth changed: Y" in pj.said(far_t)["constant velocity"], "and the sentence gives that reason")
    exact = pj.fit({i + 1: (300.0 + 2.0 * i, 100.0 + 0.5 * i) for i in range(30)}, fps)
    check(exact["fits"] is True and abs(exact["jitter_px"] - pj.JITTER_FLOOR * math.sqrt(2)) < 1e-9,
          "a drawn track with no jitter at all is held to the floor, a tenth of a pixel, and fits", f"{exact['misfit']:.1g}")
    rel = pj.fit({i + 1: tuple(p[i]) for i in range(8)}, fps, band={})
    check(rel["fits"] is None and rel["misfit"] is None and "not held to the track's own jitter" in pj.said(rel)["constant velocity"],
          "under ten points with no band there is no jitter to hold it to: the verdict is the models' alone, and says so")
    p = np.c_[300 + 500 * t + 300 * t ** 2, 500 + 100 * t - 400 * t ** 2] + rng.normal(0, 0.5, (len(t), 2))
    f = pj.fit({i + 1: tuple(p[i]) for i in range(len(t))}, fps)
    check(f["closing"] is None and f["straight_rms"] > 5, "a curving track fails the test", f"straight to {f['straight_rms']:.1f} px: neither model")
    check(pj.fit({i + 1: tuple(p[i]) for i in range(4)}, fps) is None, "under six points there is no test")
    # the turn number: an arc of radius 500 px over a 400-px chord, the object 10 px wide
    r, L = 500.0, 400.0
    ang = np.linspace(-math.asin(L / 2 / r), math.asin(L / 2 / r), 40)
    arc = np.c_[800 + r * np.sin(ang), 900 - r * np.cos(ang)] + rng.normal(0, 0.3, (40, 2))
    tn = pj.turn({i + 1: tuple(arc[i]) for i in range(40)}, fps, 10.0)
    check(tn["turned"] and abs(tn["r_turn_over_D"] - 50) < 5, "an arc of 500 px drawn by a 10-px object: a turn of about 50 body widths",
          f"{tn['r_turn_over_D']:.1f}, sagitta {tn['sagitta_px']:.1f} ± {tn['sagitta_err_px']:.1f} px")
    words = pj.said(None, tn, None)["turn"]
    own = f"the turn's own radius is {0.118 * tn['r_turn_over_D']:,.0f} to {6.57 * tn['r_turn_over_D']:,.0f} body widths nine times in ten"
    check(tn["how"] == "sagitta" and own in words,
          "an arc of 47° is read by its sagitta, and said as the picture's radius, the turn's own 0.12 to 6.6 times it (M4: "
          "the tilt of its plane)", words[words.index(" -- ") + 4:][:110])
    line = np.c_[300 + 500 * t, 500 + 100 * t] + rng.normal(0, 0.3, (len(t), 2))
    tn = pj.turn({i + 1: tuple(line[i]) for i in range(len(t))}, fps, 10.0)
    check(not tn["bent"] and tn["r_turn_over_D_low"] > 300, "a straight track with jitter: did not turn, the radius at least hundreds of body widths",
          f"at least {tn['r_turn_over_D_low']:.0f} (95 %)")
    words = pj.said(None, tn, None)["turn"]
    check("did not turn" in words and "one 10 times tighter looks this straight for 4 % of the ways its plane can lie, 40 times "
          "tighter for 1 %" in words, "and 'did not turn' says how a turn hides: its plane holding the line of sight", words[-100:])
    check(pj.turn(trk, fps, None) is None, "no width, no turn number")
    exact = pj.turn({i + 1: (300.0 + 2.0 * i, 100.0) for i in range(20)}, fps, 9.0)      # drawn, with no jitter at all
    check(exact["r_turn_over_D_low"] is None and "no bend at all: it did not turn" in pj.said(None, exact, None)["turn"],
          "a track with no bend at all (drawn): did not turn, with no bound to give -- said, not a crash (2026-10-29: the "
          "kinematics stage raised on one)", pj.said(None, exact, None)["turn"][:80])
    check(abs(pj.smear(609.0, 30.0, 4.27) - 4.754) < 0.01, "the smear number: PR43's 609 px/s over a 4.27-px width is 4.75 widths a frame")
    said = pj.said(f, tn, pj.smear(609.0, 30.0, 4.27))
    check("did not turn" in said["turn"] and "streaks within a frame" in said["smear"] and "not a straight line at constant velocity" in said["constant velocity"],
          "each has its sentence")


def test_the_lens_second_term():
    """The lens's second radial term (2026-11-13, IDEAS.md N6): x_d = x_u (1 + k1 r² + k2 r⁴). The Galileo Project's
    infrared lenses have k1 -0.55 and k2 +0.73, and read through k1 alone a rate near the frame's edge came out about
    12 % high against their aircraft's triangulated speeds. With k2 0 nothing changes."""
    print("\nthe lens's second radial term")
    from mcdonald import lens, stages
    c, rng = (320.0, 256.0), np.random.default_rng(11)
    pts = rng.uniform((0, 0), (640, 512), (400, 2))
    f1 = lens.focal_px(-0.43, 50.2, 640)
    check(lens.focal_px(-0.43, 50.2, 640, 0.0) == f1 and lens.fold(-0.43, 0.0) == lens.fold(-0.43)
          and np.array_equal(lens.undistort(pts, -0.43, f1, c, 0.0), lens.undistort(pts, -0.43, f1, c)),
          "k2 0: the focal length, the fold and the points drawn back are the one-term lens's to the last bit")
    k1, k2, fx = -0.55, 0.73, 760.5                                   # a Galileo ring camera's calibration
    back = lens.distort(lens.undistort(pts, k1, fx, c, k2), k1, fx, c, k2)
    check(lens.fold(k1, k2) == math.inf and np.abs(back - pts).max() < 1e-6,
          "the Galileo lens: its second term keeps it from folding, and drawing back is drawing's exact inverse",
          f"{np.abs(back - pts).max():.1e} px")
    t = 320.0 / fx                                                    # the field of view that lens spans across 640 px
    lo, hi = 0.05, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if fx * mid * lens.radial(mid * mid, k1, k2) < 320.0 else (lo, mid)
    fov = 2 * math.degrees(math.atan(lo))
    check(close(lens.focal_px(k1, fov, 640, k2), fx, 1e-6), "the field of view through both terms gives the calibration's focal length",
          f"{fov:.2f} deg -> {lens.focal_px(k1, fov, 640, k2):.2f} px/rad")
    check(lens.fold(-0.4, -0.1) < lens.fold(-0.4), "a second term of the same sign folds the lens sooner", f"{lens.fold(-0.4, -0.1):.3f}")
    try:
        lens.focal_px(-0.4, 100.0, 640, -0.1)
        check(False, "a field past the two-term fold is refused")
    except ValueError as e:
        check("--lens-k2 -0.1" in str(e), "a field past the two-term fold is refused, naming both terms", str(e)[:60])
    # a straight crossing near the frame's edge, drawn through the Galileo lens: its angle is known, so its scale is
    ang = np.radians(np.linspace(14.0, 21.0, 60))                     # 14-21 deg off the axis, across the frame's lower edge
    pin = np.c_[c[0] + fx * np.tan(ang), np.full(60, c[1] + fx * math.tan(math.radians(13.0)))]
    pic = lens.distort(pin, k1, fx, c, k2)
    track = {i + 1: (float(x), float(y)) for i, (x, y) in enumerate(pic)}
    rays = np.c_[(pin - np.array(c)) / fx, np.ones(60)]
    rays /= np.linalg.norm(rays, axis=1)[:, None]
    swept = float(np.sum(np.arccos(np.clip(np.sum(rays[1:] * rays[:-1], axis=1), -1, 1))))
    true_k = float(np.sum(np.hypot(*np.diff(pic, axis=0).T))) / swept
    both = stages.through_lens(kin.AngularScale.from_fov(640, fov), k1, 640, 512, track, fov, None, None, k2)
    one = stages.through_lens(kin.AngularScale.from_fov(640, fov), k1, 640, 512, track, fov)
    check(abs(both.k / true_k - 1) < 1e-3 and abs(one.k / true_k - 1) > 0.03 and both.lens.k2 == k2,
          "a crossing near the edge: through both terms its scale is the true one; through k1 alone it is off by percents",
          f"k {both.k:.1f} and {one.k:.1f} against {true_k:.1f} px/rad ({100 * (one.k / true_k - 1):+.1f} %)")
    stages.check_known(lens_k2=0.73, fov=fov)
    try:
        stages.check_known(lens_k2=0.73)
        check(False, "k2 alone needs a field of view")
    except ValueError as e:
        check("--lens-k2" in str(e) and "--fov" in str(e), "--lens-k2 needs a field of view or angle marks, as --lens-k1 does", str(e)[:60])


def test_the_lens_known():
    """The lens's radial term as a known (Jacob, 2026-10-30, on the Galileo aircraft): a straight path at a steady speed
    is straight and steady in the picture only through a pinhole. k1 is counted as a calibration counts it, in focal
    lengths; f comes from the field of view through the lens, not a pinhole's; the track is drawn back before the
    projective test and the turn, at their input, and `projective.fit` is the same call as without one."""
    print("\nthe lens's radial term, known")
    from mcdonald import lens, projective as pj, stages
    # the normalisation: the Boson's k1 as the camera's fit gives it, entered as it is
    f = lens.focal_px(-0.43, 50.2, 640)
    check(close(f, 754.2, 0.1) and close(lens.focal_px(1e-12, 50.2, 640), kin.f_px_from_fov(640, 50.2), 1e-6),
          "50.2 deg over 640 px through k1 -0.43 is the fit's focal length (750-757 px/rad), and with no bend a pinhole's 683",
          f"{f:.1f}")
    c, rng = (320.0, 256.0), np.random.default_rng(3)
    pts = rng.uniform((0, 0), (640, 512), (500, 2))
    back = lens.distort(lens.undistort(pts, -0.43, f, c), -0.43, f, c)
    pin = lens.undistort(lens.distort(pts, 0.2, f, c), 0.2, f, c)
    check(np.abs(back - pts).max() < 1e-6 and np.abs(pin - pts).max() < 1e-6, "undistort is distort's exact inverse, barrel or pincushion",
          f"{np.abs(back - pts).max():.1e} px")
    far = np.array([[c[0] + 0.7 * f, c[1]]])
    check(np.isnan(lens.undistort(far, -0.43, f, c)).all() and np.isfinite(lens.undistort(far / 2 + 80, -0.43, f, c)).all(),
          "a point past what the lens can reach has no undistorted place, where the one-term model folds back (0.587 f here)")
    try:
        lens.focal_px(-1.0, 100.0, 640)
        check(False, "a field of view past the model's fold is refused")
    except ValueError as e:
        check("folds back" in str(e), "a field of view past the model's fold is refused", str(e)[:70])
    for known, word in ((dict(lens_k1=-0.43), "--fov"), (dict(lens_k1=-0.43, fields="1-20:30"), "--fields"),
                        (dict(lens_k1=-1.0, fov=100.0), "folds back")):
        try:
            stages.check_known(**known)
            check(False, f"refused: {known}")
        except ValueError as e:
            check(word in str(e), f"refused before anything is measured: {sorted(known)}", str(e)[:70])
    stages.check_known(lens_k1=-0.43, graticule=13.1)

    # a straight path at a steady speed, through the barrel: an approach passes, at the wrong time; a crossing fails
    fps = 30.0

    def path(X0, V, n):
        t = np.arange(n) / fps
        X = np.array(X0) + np.array(V) * t[:, None]
        pinhole = np.c_[c[0] + f * X[:, 0] / X[:, 2], c[1] + f * X[:, 1] / X[:, 2]]
        picture = lens.distort(pinhole, -0.43, f, c) + rng.normal(0, 0.15, (n, 2))
        return X, pinhole, picture, {i + 1: (float(x), float(y)) for i, (x, y) in enumerate(picture)}
    X, _, _, track = path((-1500.0, -900.0, 4000.0), (60.0, 25.0, -90.0), 450)
    Ttrue = float(X[-1, 2] / 90.0)
    raw, drew = pj.fit(track, fps, boot=False), pj.fit(lens.drawn(track, -0.43, f, c), fps, k=f, centre=c, boot=False)
    check(raw["fits"] is True and raw["closing"] is True and abs(raw["T"] / Ttrue - 1) > 0.15,
          "an approach's bend under the jitter passes through a pinhole, at a time that is wrong", f"T {raw['T']:.2f} of {Ttrue:.2f} s")
    check(drew["fits"] is True and drew["closing"] is True and abs(drew["T"] / Ttrue - 1) < 0.02,
          "drawn back through k1 it fits at the time drawn", f"T {drew['T']:.2f} of {Ttrue:.2f} s, misfit {drew['misfit']:.1f}")
    X, pinhole, picture, track = path((-1800.0, -1400.0, 3000.0), (100.0, 30.0, -40.0), 450)
    n = len(picture)
    raw, drew = pj.fit(track, fps, boot=False), pj.fit(lens.drawn(track, -0.43, f, c), fps, k=f, centre=c, boot=False)
    check(raw["fits"] is False and raw["closing"] is None and raw["rms"] > 3 and drew["fits"] is True,
          "a crossing near the frame's edge fails through a pinhole, and fits drawn back", f"{raw['rms']:.1f} -> {drew['rms']:.2f} px rms, misfit {drew['misfit']:.1f}")

    # the jitter lives in the picture: its two readings pooled, and carried by the stretch
    at_axis = {1: (320.0, 256.0), 2: (321.0, 256.0)}
    same = lens.carried(dict(nugget_px=(0.1, 0.1), v=1), dict(nugget_px=(0.3, 0.4)), at_axis, -0.43, f, c)
    edge = lens.carried(dict(nugget_px=(0.1, 0.1)), dict(nugget_px=(0.3, 0.4)), {1: (600.0, 480.0)}, -0.43, f, c)
    check(close(math.hypot(*same["nugget_px"]), 0.5, 1e-3) and same["v"] == 1 and math.hypot(*edge["nugget_px"]) > 0.7
          and lens.carried({}, dict(nugget_px=(0.3, 0.4)), at_axis, -0.43, f, c) == {},
          "the picture's jitter carried through the lens: as it was on the axis, stretched toward the corner, the band's other numbers kept",
          f"{math.hypot(*same['nugget_px']):.3f}, {math.hypot(*edge['nugget_px']):.3f} px")

    # the stage: the test and the turn on the track drawn back, the rate the picture's, k the lens's along the track
    plain = kin.AngularScale.from_fov(640, 50.2)
    thru = stages.through_lens(plain, -0.43, 640, 512, track, 50.2)
    a, b = stages.kinematics(track, fps, 640, "t", plain, height=512, extent_px=5.0), stages.kinematics(track, fps, 640, "t", thru, height=512, extent_px=5.0)
    pa, pb = a.fields["projective"], b.fields["projective"]
    check({n_: v for n_, v in pa.items() if n_ != "lens_could"} == pj.fit(track, fps, k=plain.k, centre=c, band=a.fields["band"])
          and "lens" not in pa, "with no lens the stage's test is the plain call on the track itself")
    check(pb["lens"]["k1"] == -0.43 and pb["fits"] is True and pb["lens"]["moved_px"] > 10 and b.fields["turn"]["lens"]["k1"] == -0.43
          and "lens_could" not in pb, "with one, the test and the turn are on the track drawn back, and say how far it moved",
          f"{pb['lens']['moved_px']:.1f} px")
    check("drawn back through the lens first (k1 -0.43" in b.result["constant velocity"] and "or the lens" not in b.result.get("turn", ""),
          "the words say so, and no longer offer the lens for a bend it was taken out of", b.result["constant velocity"][-80:])
    check(a.fields["v_px_per_s"] == b.fields["v_px_per_s"] and a.fields["band"]["n"] == b.fields["band"]["n"],
          "the rate and the speed band stay the picture's, in pixels a person can count")
    rays = np.c_[(pinhole - c) / f, np.ones(n)]
    swept = float(np.sum(np.arctan2(np.linalg.norm(np.cross(rays[:-1], rays[1:]), axis=1), np.sum(rays[:-1] * rays[1:], axis=1))))
    long = float(np.sum(np.hypot(*np.diff(lens.distort(pinhole, -0.43, f, c), axis=0).T)))
    check(abs(long / thru.k / swept - 1) < 0.01 and abs(long / plain.k / swept - 1) > 0.03,
          "the lens's scale along the track turns the picture's pixels into the angle swept, where a pinhole's misses it",
          f"{long / thru.k / swept:.3f} against {long / plain.k / swept:.3f} (k {thru.k:.0f}, {plain.k:.0f}, f {f:.0f} px/rad)")

    # no lens given: a miss with a lens's shape says so, with the lens drawn; a real curve does not
    got = pa.get("lens_could") or {}
    check(got.get("fits") is True and close(got.get("corner"), lens.corner_bend(-0.43 / f ** 2, 640, 512), 0.01)
          and "or a lens bent it: one that moves the frame's corner 20 % in" in a.result["constant velocity"],
          "with none given, a free radial term finds the lens that bent this track, and the words offer it, with its size",
          f"corner {got.get('corner')}; {a.result['constant velocity'][-110:]}")
    t = np.arange(300) / fps
    th = 2.0 * t / t[-1]                              # a real curve: a turn of 115 degrees, far from any edge, through a pinhole
    arc = np.c_[320.0 + 90.0 * np.sin(th), 256.0 + 90.0 * (1.0 - np.cos(th))] + rng.normal(0, 0.15, (300, 2))
    arc = {i + 1: (float(x), float(y)) for i, (x, y) in enumerate(arc)}
    e = stages.kinematics(arc, fps, 640, "t", plain, height=512, extent_px=5.0)
    check(e.fields["projective"]["fits"] is False and pj.lens_could(e.fields["projective"]) == "" and "lens bent" not in e.result["constant velocity"],
          "a real curve misses as well, and no lens is offered for it", str(e.fields["projective"].get("lens_could"))[:90])


def test_the_pictures_stretch_known():
    """The picture's stretch as a known (the single-camera and biology surveys' F1/B8, 2026-11-01; method section 40):
    PR113's file holds a 720x480 raster stretched to 1080p, and one k read its diagonal transit as 121 deg/s for about
    103. `--pixel-aspect A[,FROM]` -- the width of a pixel over its height, and where it was read -- makes k the scale up
    the picture, the scale across a k, the field of view counted in square pixels, and the turn rate from the track's own
    direction, sqrt((vx / k_x)^2 + (vy / k)^2). A drawn clip with a known stretch comes back exact; one with none is
    unchanged, field for field."""
    print("\nthe picture's stretch, known")
    from mcdonald import stages

    class Clip:
        W, H, fps, n0, n1 = 1920, 1080, 30.0, 1, 40

        def rgb(self, n):
            return np.zeros((self.H, self.W, 3), np.float32)
    clip = Clip()
    row = next((k for k in stages.KNOWN if k.name == "pixel_aspect"), None)
    check(row is not None and row.flag == "--pixel-aspect" and row.kind is str and "pixel_aspect" in stages.AFTER,
          "a row of KNOWN, a string (the number, and where it was read), so `run`, `report`, `kinematics` and the Measure form all "
          "have it, and it can be given afterwards")
    got = {t: stages.parse_pixel_aspect(t) for t in ("1.333", "1.753,symbols", "1.29, Scene", "1.333,a 4:3 tape shown in 16:9")}
    check(got["1.333"] == (1.333, "given") and got["1.753,symbols"] == (1.753, "given, read from the display's symbols")
          and got["1.29, Scene"] == (1.29, "given, read from the scene")
          and got["1.333,a 4:3 tape shown in 16:9"] == (1.333, "given: a 4:3 tape shown in 16:9")
          and stages.parse_pixel_aspect(None) is None and stages.parse_pixel_aspect(1.5) == (1.5, "given") and stages.aspect_of("") == (1.0, ""),
          "the number and its source: given, read from the display's symbols, read from the scene, or the person's own words",
          str(got["1.333,a 4:3 tape shown in 16:9"]))
    for bad, word in (("x", "such as 1.333"), ("0", "positive"), ("-1.3", "positive")):
        try:
            stages.check_known(pixel_aspect=bad)
            check(False, f"refused before anything is measured: --pixel-aspect {bad}")
        except ValueError as e:
            check(word in str(e), f"refused before anything is measured: --pixel-aspect {bad}", str(e)[:70])
    try:
        stages.check_known(pixel_aspect="1.333", lens_k1=-0.43, fov=50.0)
        check(False, "with the lens's term it is refused")
    except ValueError as e:
        check("give one of them" in str(e), "with the lens's term it is refused: a stretched picture is not drawn back through the lens yet",
              str(e)[:60])

    # the drawn clip: a track at 45 degrees in square pixels, 100 square px a frame, drawn on a picture stretched by 4/3
    a, ky = 4.0 / 3.0, 36.25
    vx, vy = -70.7107, 70.7107
    sq = {n: (900.0 + vx * (n - 1), 300.0 + vy * (n - 1)) for n in range(1, 13)}
    drawn = {n: (x * a, y) for n, (x, y) in sq.items()}
    true = math.hypot(vx, vy) * 30.0 / ky                                    # deg/s, by construction
    plain = stages.scale(clip, graticule=ky)
    S = stages.scale(clip, graticule=ky, pixel_aspect=f"{a},scene")
    K = stages.kinematics(drawn, 30.0, 1920, "t", S.carry, height=1080, extent_px=9.0)
    one = stages.kinematics(drawn, 30.0, 1920, "t", plain.carry, height=1080, extent_px=9.0)
    check(close(math.degrees(K.fields["omega_rad_per_s"]), true, 1e-6) and close(K.fields["v_square_px_per_s"], math.hypot(vx, vy) * 30, 1e-6)
          and close(K.fields["square_per_px"], math.hypot(vx, vy) / math.hypot(vx * a, vy), 1e-9) and K.fields["pixel_aspect"] == a,
          "a drawn clip with a known stretch comes back exact: the rate in square pixels along the track, over k up the picture",
          f"{math.degrees(K.fields['omega_rad_per_s']):.3f} of {true:.3f} deg/s")
    check(close(math.degrees(one.fields["omega_rad_per_s"]) / true, math.hypot(vx * a, vy) / 100.0, 1e-6),
          "and one k on the stretched picture reads it high by the stretch's share along the track (the surveys' D8)",
          f"{math.degrees(one.fields['omega_rad_per_s']) / true:.3f} times")
    check(S.carry.k == plain.carry.k and close(S.carry.k_x, a * plain.carry.k, 1e-9) and S.fields["pixel_aspect"] == a
          and S.fields["pixel_aspect_from"] == "given, read from the scene" and close(S.fields["k_x_px_per_rad"], a * plain.carry.k, 1e-9)
          and close(S.fields["fov_deg"], math.degrees(1920 / a / plain.carry.k), 1e-9)
          and close(S.fields["fov_v_deg"], math.degrees(1080 / plain.carry.k), 1e-9)
          and "up the picture" in S.fields["k_from"] and "pixel aspect" in S.result,
          "the scale step: k up the picture, a k across, the field of view in square pixels both ways, the stretch and its source",
          f"{S.fields['fov_deg']:.1f} by {S.fields['fov_v_deg']:.1f} deg; {S.result['k']}")
    same = stages.scale(clip, graticule=ky, pixel_aspect="1")
    none = stages.kinematics(sq, 30.0, 1920, "t", same.carry, height=1080, extent_px=9.0)
    base = stages.kinematics(sq, 30.0, 1920, "t", plain.carry, height=1080, extent_px=9.0)
    check(same.fields == plain.fields and same.result == plain.result and none.fields == base.fields and none.result == base.result
          and "pixel_aspect" not in base.fields and "square_per_px" not in base.fields and "pixel_aspect" not in plain.fields,
          "a drawn clip with no stretch, or one of 1, is unchanged: field for field and word for word")
    F = stages.scale(clip, fov=38.9, pixel_aspect="1.333,symbols")
    check(close(F.carry.k, kin.f_px_from_fov(1920 / 1.333, 38.9), 1e-6) and close(F.fields["fov_v_deg"], kin.fov_from_k(F.carry.k, 1080), 1e-9)
          and F.fields["pixel_aspect_from"] == "given, read from the display's symbols",
          "a field of view with a stretch spans the frame's width in square pixels, and the field up the picture follows", f"k {F.carry.k:.1f}")

    # the report: the rows say the stretch and where it came from; the headline's angle and distances span the width's two readings
    c = report.Case("t", "/tmp/x.mp4")
    c.clip = dict(width=1920, height=1080, fps=30.0, fps_exact="30", n0=1, n1=12)
    c.add("track", {"frames": 12}, fields=dict(frames=12, object_size_px=9.0))
    S.into(c)
    K.into(c)
    rows = {r[0]: (r[2], r[3]) for r in c.summary()}
    check(rows["pixel aspect"][0] == f"{a:.4g} wide to tall" and rows["pixel aspect"][1].startswith("given, read from the scene")
          and " by " in rows["horizontal field of view"][0] and "up the picture" in rows["angular scale"][0]
          and "across" in rows["angular scale"][0] and "square pixels along the track" in rows["angular rate"][1]
          and rows["image extent"][0].endswith("square px)"),
          "the summary's rows: the stretch with its source, the field both ways, k up and across, the rate in square pixels, the "
          "extent's two readings", f"{rows['pixel aspect']}; {rows['horizontal field of view'][0]}")
    import re
    label, head = c.conclusion()
    kv = next(r["value"] for r in c.ledger() if r["symbol"] == "k")
    check("the picture is drawn" in head and "wider than tall" in head and re.search(r"[\d.]+–[\d.]+° in angle", head)
          and "square pixels along its own direction" in c.bottom_line() and "across" in kv,
          "the first line gives the size's two readings and says the picture is stretched; the bottom line the rate both ways; the "
          "ledger k up and across", head[:150])
    plain_case = report.Case("t", "/tmp/x.mp4")
    plain_case.clip = dict(c.clip)
    plain_case.add("track", {"frames": 12}, fields=dict(frames=12, object_size_px=9.0))
    plain.into(plain_case)
    base.into(plain_case)
    check("pixel aspect" not in {r[0] for r in plain_case.summary()} and "wider than tall" not in plain_case.conclusion()[1]
          and " by " not in {r[0]: r[2] for r in plain_case.summary()}["horizontal field of view"],
          "and with square pixels the report has no such row and no such words")

    # PR113's transit (the surveys' reference measurement, 2026-11-01): the rebuild's three steps in the file's pixels, at the
    # ladder's 36.25 px/deg up the picture, through the stage as a four-point track
    steps = [(-93.17, 97.73), (-111.9, 100.52), (-103.39, 92.97)]
    x, y = 1010.88, 313.01
    trk = {408: (x, y)}
    for i, (dx, dy) in enumerate(steps):
        x, y = x + dx, y + dy
        trk[409 + i] = (x, y)
    om = {}
    for asp in ("1.333,a 4:3 tape shown in 16:9", "1.29,scene", "1.753,symbols", None):
        sx = stages.scale(clip, graticule=36.25, pixel_aspect=asp)
        kx = stages.kinematics(trk, 30.0, 1920, "pr113", sx.carry, height=1080, extent_px=21.0)
        om[asp] = (math.degrees(kx.fields["omega_rad_per_s"]), kx.fields["v_px_per_s"] / 30.0, sx.fields["fov_deg"], sx.fields.get("fov_v_deg"))
    check(close(om["1.333,a 4:3 tape shown in 16:9"][0], 102.7, 1.5) and close(om["1.29,scene"][0], 104.0, 1.5)
          and close(om["1.753,symbols"][0], 93.9, 1.5) and close(om[None][0], 117.8, 1.5) and close(om[None][1], 142.3, 0.5)
          and close(om["1.333,a 4:3 tape shown in 16:9"][2], 39.7, 0.1) and close(om["1.333,a 4:3 tape shown in 16:9"][3], 29.8, 0.1),
          "PR113's transit at the ladder's 36.25 px/deg: about 103 deg/s at the scene's stretch (1.29-1.333), 94 at the symbols' 1.753, "
          "118 with one k; 142.3 px/frame stays its rate in the file's pixels; the field about 40 by 30 deg over the frame",
          "; ".join(f"{k}: {v[0]:.1f} deg/s" for k, v in om.items()))


def test_t_z_s_error_on_a_long_track_reads_the_whole_of_it():
    """t_z's error was read on the middle 450 points: 7.5 s of a 20-s track at 60 fps, where a long wander is a line, and on
    54 stretches of airliners' approaches of known range it held the truth 4 % of the time at one error (median 14 off).
    Read over the whole stretch, a long wander beside a short one, it held it 43 %, 67 % at 1.96 errors, 80 % at three
    (2026-10-31). Drawn here: an approach whose speed changes fast enough to leave a shape in the residual, which the
    middle of the track reads as nothing; and one whose speed changes too slowly to, where T moves by ε T² / 2 unseen and the
    sentence says so."""
    print("\nprojective: t_z's error on a long track")
    from mcdonald import kriging as kg, projective as pj
    fps, n = 60.0, 1200
    t = np.arange(n) / fps

    def approach(eps=0.0):
        tt = t - t[-1]
        d = 85.0 * (tt + eps * tt ** 2 / 2)                    # the speed changes by a share eps a second
        Z = 2000.0 - d * math.cos(0.23)
        return np.c_[320 + 700 * (300.0 + d * math.sin(0.23)) / Z, 256 + 700 * 150.0 / Z]
    rng = np.random.default_rng(13)
    # what the fit leaves of a model a little wrong is a long shape: over its middle 7.5 s, a line
    p = approach(-0.02) + rng.normal(0, 0.15, (n, 2))
    c, u, w = pj.line_of(p)
    s = (p - c) @ u
    s_vp, a, tz, _ = pj._fit_along(s, t, float(t[-1] - t[0]))
    sd = pj.tz_err(t, s, s_vp, a, tz, fps)
    mid = (n - 450) // 2
    r = (s - (s_vp + a / (tz - t)))[mid:mid + 450]
    J = np.c_[np.ones(n), 1.0 / (tz - t), a / (tz - t) ** 2]
    th = kg.Model(t[mid:mid + 450], r, float(t[mid:mid + 450].mean()), dt=1.0 / fps).theta
    S = kg.matern32(t[:, None] - t[None, :], th[0], th[1]) + th[2] * np.eye(n)
    A = np.linalg.inv(J.T @ J)
    first = math.sqrt((A @ J.T @ S @ J @ A)[2, 2])
    check(sd is not None and sd > 3 * first, "what the model leaves in the residual: seen from the whole track, not from its middle 450 points",
          f"{sd:.3f} s against {first:.3f} s")
    T0, T1 = (pj.fit({i + 1: tuple(q[i]) for i in range(n)}, fps, boot=0)["T"] for q in (approach(), approach(-0.003)))
    check(abs((T1 - T0) - 0.003 * T0 ** 2 / 2) < 0.2 * 0.003 * T0 ** 2 / 2 and abs(pj.speed_moves(T0, 0.003) - 0.003 * T0 ** 2 / 2) < 1e-9,
          "a speed falling 0.3 % a second moves T by that share of T² / 2, with nothing to show in the residual",
          f"{T0:.2f} -> {T1:.2f} s; {pj.speed_moves(T0, 0.003):.2f} s")
    f = pj.fit({i + 1: tuple(q) for i, q in enumerate(approach() + rng.normal(0, 0.15, (n, 2)))}, fps)
    words = pj.said(f)["constant velocity"]
    check("which a speed changing by 1 % a second of its own would move by" in words, "and the sentence says what the band does not hold",
          words[words.index("(16-84"):][:120])


def test_a_turn_seen_past_150_degrees_is_read_whole():
    """The turn as an ellipse (the pure-mathematics survey's M4, docs/method.md section 33): a body going round a circle
    at a steady rate draws, through an affine camera at any range, field of view and tilt, the affine image of uniform
    circular motion -- an ellipse whose semi-major axis is the circle's radius unforeshortened, its minor over its
    major |cos i|. Past 150° of turn `projective.turn` reads it so; the sagitta, a formula for a small bend, read a drawn
    286° arc of 25 body widths as 12 and a whole circle as thousands (the survey's §6.2). Under it the sagitta stays,
    with the tilt's band in its words, the constants of which are recomputed here."""
    print("\nprojective: the turn read whole past 150 degrees (M4)")
    from mcdonald import projective as pj
    rng = np.random.default_rng(29)

    def circle(arc_deg, incl_deg, drift=(0.0, 0.0), w=0.6, r=100.0, fps=30.0):
        t = np.arange(int(round(math.radians(arc_deg) / w * fps))) / fps
        ph, rot, ci = w * t + rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi), math.cos(math.radians(incl_deg))
        R = np.array([[math.cos(rot), -math.sin(rot)], [math.sin(rot), math.cos(rot)]])
        p = (R @ np.vstack([r * np.cos(ph), r * ci * np.sin(ph)])).T + np.outer(t, drift) + rng.normal(0, 0.3, (len(t), 2)) + 500
        return {i + 1: (float(x), float(y)) for i, (x, y) in enumerate(p)}
    for arc, incl in ((286, 0), (286, 70), (360, 45), (540, 85), (180, 0)):
        tn = pj.turn(circle(arc, incl), 30.0, 4.0)
        e = tn["ellipse"] or {}
        check(tn["how"] == "ellipse" and abs(tn["r_turn_over_D"] - 25) < 1.0 and abs(e["cos_i"] - math.cos(math.radians(incl))) < 0.03
              and abs(e["omega_rad_per_s"] - 0.6) < 0.01 and tn["turned"],
              f"a {arc}° turn of 25 body widths, its plane {incl}° from facing the camera: read whole, the radius, the tilt and the rate",
              f"{tn['r_turn_over_D']:.2f} widths (the sagitta {tn['sagitta_r_over_D']:.0f}), cos i {e.get('cos_i', 0):.3f}, "
              f"{e.get('omega_rad_per_s', 0):.3f} rad/s")
    words = pj.said(None, tn, None)["turn"]
    check("the track loops" in words and "body widths a second" in words and "foreshortening" in words and "Π_L" not in words
          and abs(e["speed_widths_per_s"] - 15) < 0.5 and abs(e["accel_widths_per_s2"] - 9) < 0.3,
          "and said: the speed and the acceleration toward its centre in body widths, with no range, field of view or foreshortening",
          f"{e['speed_widths_per_s']:.1f} widths/s, {e['accel_widths_per_s2']:.2f} widths/s²")
    tn = pj.turn(circle(180, 0), 30.0, 4.0)
    e = tn["ellipse"]
    check(e["lr"] >= pj.LOOP_LR and e["minor_sigmas"] >= pj.LOOP_MINOR and 0.2 < e["r_turn_over_D_err"] < 3,
          "a half turn and nothing else: past the track's own wander, its minor axis far from nothing, and the radius's error is "
          "the track's own with the turn rate let go (the rate fixed, it read a tenth of this)",
          f"gain {e['lr']:.0f}, minor {e['minor_sigmas']:.1f} errors, {tn['r_turn_over_D']:.1f} +- {e['r_turn_over_D_err']:.2f} widths")
    tn = pj.turn(circle(90, 45), 30.0, 4.0)
    check(tn["how"] == "sagitta", "a quarter turn is not read whole: a short arc does not fix a circle", f"{tn['r_turn_over_D']:.0f}")
    tn = pj.turn(circle(540, 0, drift=(100.0, 30.0)), 30.0, 4.0)
    check(tn["how"] == "sagitta", "a circle drifting faster than it goes round draws a wave, not a loop: not read as one",
          f"{tn['r_turn_over_D']:.0f}")
    t = np.arange(150) / 30.0
    tn = pj.turn({i + 1: (300 + 200 * x + rng.normal(0, 0.5), 400 + 50 * x + rng.normal(0, 0.5)) for i, x in enumerate(t)}, 30.0, 4.0)
    check(tn["how"] == "sagitta" and not tn["bent"], "a straight track is not a loop")
    sway = 300 + 20 * t + 40 * np.cos(2.0 * t)              # back and forth along a line, reversing (a turn seen edge-on, or a sway)
    tn = pj.turn({i + 1: (x + rng.normal(0, 0.5), 0.5 * x + rng.normal(0, 0.5)) for i, x in enumerate(sway)}, 30.0, 4.0)
    check(tn["how"] == "sagitta", "nor is a thing that goes back and forth along a line: it does not go round",
          f"{(tn['ellipse'] or {}).get('minor_px', 0):.1f}")
    # the tilt's band (the survey's §6.5), recomputed on a grid: the picture's radius of curvature over the turn's own,
    # (sin²φ + cos²i cos²φ)^1.5 / cos i, with cos i and φ uniform
    c = (np.arange(1000) + 0.5) / 1000
    C, P = np.meshgrid(c, c * 2 * math.pi, indexing="ij")
    rho = ((np.sin(P) ** 2 + C ** 2 * np.cos(P) ** 2) ** 1.5 / C).ravel()
    lo, hi = np.percentile(rho, [5, 95])
    check(abs(1 / hi - pj.TILT_OWN[0]) < 0.002 and abs(1 / lo - pj.TILT_OWN[1]) < 0.03
          and all(abs(np.mean(rho > m) - share) < 0.0005 for m, share in pj.TILT_STRAIGHTER),
          "the tilt's band in the words is the geometry's: the turn's own radius 0.118 to 6.57 times the picture's, ten times "
          "straighter 4.25 % of the time, forty 1.06 %", f"{1 / hi:.3f}-{1 / lo:.2f}; {np.mean(rho > 10):.4f}, {np.mean(rho > 40):.4f}")


def test_a_wander_is_not_read_as_a_loop():
    """A smooth wander in two coordinates draws a loop: drawn with no turn in it, at a quarter of the track's length, it
    passed the gates of a free quadratic and a white error 67 % of the time at worst, and a sway along one line with a
    wander on it 85 %. The ellipse is therefore held against the track's own wander (docs/method.md section 33, 2026-10-31):
    at LOOP_LR 40 and LOOP_MINOR 3 the worst of those read a loop 5.1 and 6.0 % of the time (1000 and 200 draws a case)."""
    print("\nprojective: a track's own wander is not a loop")
    from mcdonald import kriging as kg, projective as pj
    fps, n = 30.0, 150
    t = np.arange(n) / fps

    def smooth(ell):
        K = kg.matern32(t[:, None] - t[None, :], 1.0, ell)
        return np.linalg.cholesky(K + 1e-9 * np.eye(n))
    L = smooth(0.25 * t[-1])
    rng = np.random.default_rng(31)
    refused = []
    for _ in range(20):
        p = 100.0 * np.c_[L @ rng.normal(size=n), L @ rng.normal(size=n)] + rng.normal(0, 0.5, (n, 2)) + 500
        tn = pj.turn({i + 1: tuple(p[i]) for i in range(n)}, fps, 9.0)
        refused.append(tn)
    near = [g for g in refused if g["how"] == "ellipse" or g["swings"]]
    read = [g for g in near if g["how"] == "ellipse"]
    check(len(near) >= 4, "wander with no turn in it: an ellipse follows many of them", f"{len(near)} of 20 followed")
    traffic.rate(check, "and few are called a loop (5.1 and 6.0 % at worst on 1000 draws a case: 6 % stated)", len(read), 20, 0.06,
                 f"{len(read)} of 20 called a loop")
    g = next(g for g in near if g["how"] != "ellipse")
    words = pj.said(None, g, None)["turn"]
    check(g["swings"]["reach_widths"] > 1 and "swings about more than a bend does" in words and "no loop is claimed" in words
          and "its own wander draws" in words, "and what is refused is said: it swings about, how far, and that no loop is claimed",
          words[words.index("; it swings"):][:150])
    L = smooth(0.05 * t[-1])
    loops = 0
    for _ in range(8):                               # back and forth along one line, a wander on it: a turn seen edge-on and a sway draw alike
        d = 100.0 * np.sin(2 * math.pi * 3 * t / t[-1] + rng.uniform(0, 7))
        p = np.c_[d + 10.0 * (L @ rng.normal(size=n)), 10.0 * (L @ rng.normal(size=n))] + rng.normal(0, 0.5, (n, 2)) + 500
        loops += pj.turn({i + 1: tuple(p[i]) for i in range(n)}, fps, 9.0)["how"] == "ellipse"
    traffic.rate(check, "a sway along a line with a wander on it is no loop either: its minor axis is not shown (6 % stated, as the "
                 "wander's; the white error let 52 % through)", loops, 8, 0.06, f"{loops} of 8 called a loop")
    words = pj.swings_said(dict(major_px=100.0, minor_px=9.0, omega_rad_per_s=1.0, arc_deg=500.0, rms_px=5.0, lr=90.0, minor_sigmas=1.0))
    check("back and forth along a line" in words and "a sway" in words, "and said so where it is the minor axis that fails", words[-90:])


def _moving(kind, rng, n=150, fps=30.0, jitter=0.3):
    """A drawn track of one of the three motion models, about 300 px long over n frames, with white jitter."""
    t = np.arange(n) / fps
    a = rng.uniform(0, 2 * math.pi)
    u = np.array([math.cos(a), math.sin(a)])
    if kind == "line":
        s = 60.0 * t
        x, y = 400 + s * u[0], 300 + s * u[1]
    elif kind == "closing":
        d = 1.0 / (1.5 * t[-1] - t)
        s = 300.0 * (d - d[0]) / (d[-1] - d[0])
        x, y = 400 + s * u[0], 300 + s * u[1]
    else:
        w = math.radians(90.0) / t[-1]
        r = 300.0 / (w * t[-1])
        x, y = 400 + r * (np.sin(a + w * t) - math.sin(a)), 300 - r * (np.cos(a + w * t) - math.cos(a))
    x, y = x + jitter * rng.standard_normal(n), y + jitter * rng.standard_normal(n)
    return {i + 1: (float(x[i]), float(y[i])) for i in range(n)}


def test_which_motion_models_survive():
    """E22 (ROADMAP 0.4 objective 3; docs/method.md section 48): the model confidence set (Hansen, Lunde & Nason 2011)
    of a line at a steady image velocity, constant velocity in projection and a steady turn, on one-step forecasts with
    a block bootstrap: the set holds every model where the losses cannot tell them apart and drops one far worse; on a
    drawn track of each model it keeps the true one, a closing track keeps the projective model alone and a turning one
    the turn; a short track has no set; and the words say what was compared and what remains."""
    print("\nprojective: which motion models survive (E22)")
    from mcdonald import projective as pj
    rng = np.random.default_rng(23)
    L = rng.normal(1.0, 0.3, (3, 100))
    p, kept = pj.mcs(L, 1.0)
    check(kept == [0, 1, 2] and min(p) >= pj.MODELS_ALPHA, "losses alike: the set keeps all three", f"MCS p {np.round(p, 3).tolist()}")
    L[2] += 0.5
    p, kept = pj.mcs(L, 4.0)
    check(kept == [0, 1] and p[2] < 0.01 and max(p[0], p[1]) == 1.0, "one model's losses far larger: it leaves the set",
          f"MCS p {np.round(p, 3).tolist()}")
    got = {}
    for kind in ("line", "closing", "turn"):
        m = pj.confidence_set(_moving(kind, rng), 30.0)
        got[kind] = m
    check("line" in got["line"]["kept"], "a straight line at a steady image speed: the line is in the set", str(got["line"]["kept"]))
    check(got["closing"]["kept"] == ["projective"] and got["closing"]["power"],
          "a straight flight closing on the camera: the projective model alone", f"{got['closing']['kept']}, p {got['closing']['p']}")
    check(got["turn"]["kept"] == ["turn"], "a steady turn: the turn alone", f"{got['turn']['kept']}, p {got['turn']['p']}")
    check(pj.confidence_set({i + 1: (float(i), 0.0) for i in range(15)}, 30.0) is None, "under 20 points there is no set")
    said, plain = pj.models_said(got["turn"]), " ".join(pj.models_plain(got["turn"]))
    check(said.startswith("the 90 % model confidence set (Hansen, Lunde & Nason 2011)") and "ruled out" in said
          and "Only a steady turn remains (90 % confidence)." in plain and "The track rules out" in plain,
          "the words: technical for Measurements, plain for the paragraph", plain[-120:])
    if "line" in got["line"]["kept"] and len(got["line"]["kept"]) < 3:
        plain = " ".join(pj.models_plain(got["line"]))
        check("predict it worse than a steady speed across the picture does" in plain or "predicts it worse" in plain,
              "where the line stays, the models that left are said to predict worse, not ruled out (each holds the line)",
              plain[-110:])
    m = dict(got["turn"], range_s=1.5)
    plain = " ".join(pj.models_plain(m))
    check("A steady turn predicts it best (90 % confidence)." in plain and "does not name the motion" in plain
          and "rules out" not in plain and "not motions" in pj.models_said(m),
          "where the track wanders about the best model, the words rank the predictions and name no motion (the null's level "
          "does not hold there)", plain[-120:])
    m = dict(got["line"], kept=list(pj.MODELS), power=False)
    check(" ".join(pj.models_plain(m)).endswith("The track cannot tell them apart (90 % confidence).")
          and "the track cannot tell them apart" in pj.models_said(m), "a set that keeps all three says the track cannot tell them apart")


def test_tau_and_the_admissible_region():
    """tau from looming on a rendered approaching disc (its size read frame by frame by flicker's own `extent`) and from
    a light curve with a gain on it; the aspect angle from tau; and the admissible region in (R, Rdot), whose rim and
    samples follow from the bounds by construction."""
    print("\nkinematics: tau from looming and the light curve; the admissible region")
    from mcdonald import flicker
    rng = np.random.default_rng(7)
    fps, t_z = 30.0, 4.0
    t = np.arange(0, 2.0, 1 / fps)
    sizes = []
    yy, xx = np.mgrid[0:301, 0:301]
    for ti in t:
        sig = 18.0 / (t_z - ti)                                 # a Gaussian blob whose width goes as 1 / (t_z - t): 4.5 to 9 px
        g = 40 + 120 * np.exp(-((xx - 150) ** 2 + (yy - 150) ** 2) / (2 * sig ** 2)) + rng.normal(0, 2.0, xx.shape)
        sizes.append(flicker.extent(g, 150.0, 150.0))          # read in whole pixels, as the stage reads it
    lm = kin.looming_fit(t, sizes)
    check(lm is not None and abs(lm["t_z"] - t_z) < 0.5 and lm["t_z_band"][0] - 0.3 < t_z < lm["t_z_band"][1] + 0.3,
          "a rendered disc growing as 1/(t_z - t): t_z from its sizes alone, read in whole pixels",
          f"t_z {lm['t_z']:.2f} ({lm['t_z_band'][0]:.2f}-{lm['t_z_band'][1]:.2f}) for {t_z}")
    check(abs(lm["tau_last"] - (t_z - t[-1])) < 0.5, "and tau at the last frame", f"{lm['tau_last']:.2f} s for {t_z - t[-1]:.2f}")
    gain = 1.0 + 0.3 * np.sin(2 * np.pi * t / 1.3)                  # AGC on both apertures
    F = 50.0 / (t_z - t) ** 2 * gain * (1 + rng.normal(0, 0.01, len(t)))
    B = 20.0 * gain * (1 + rng.normal(0, 0.01, len(t)))
    lc = kin.tau_from_light_curve(t, F, B)
    tau_mid = t_z - t.mean()
    check(lc is not None and abs(lc["tau"] - tau_mid) < 0.35 * tau_mid, "a 1/R² light curve under a gain, the gain taken out by a background aperture: tau",
          f"{lc['tau']:.2f} s for about {tau_mid:.2f} at the arc's middle")
    bad = kin.tau_from_light_curve(t, F)
    check(abs(bad["tau"] - tau_mid) > abs(lc["tau"] - tau_mid), "without the background the gain leaks in", f"{bad['tau']:.2f} s")
    check(abs(kin.aspect_from_tau(0.02, 3.0) - math.degrees(math.atan(0.06))) < 1e-9 and kin.aspect_from_tau(None, 3.0) is None,
          "theta = atan(omega tau), nothing without either")
    reg = kin.admissible_region(0.01, R_min=1000.0, R_max=5000.0, v_cap=1029.0)
    check(reg and abs(reg["speed_min"] - 10.0) < 1e-9 and abs(reg["speed_max"] - 1029.0) < 2.0 and reg["R_lo"] == 1000.0 and reg["R_hi"] == 5000.0,
          "the region: the least speed is omega R at the floor, the most the cap", f"{reg['speed_min']:.0f}-{reg['speed_max']:.0f} m/s")
    check(all(abs(rd) <= math.sqrt(1029.0 ** 2 - (0.01 * R) ** 2) + 1e-6 for R, rd in reg["edge"]), "its rim is the speed cap")
    sz = kin.admissible_region(0.01, k=3000.0, p_px=6.0, R_min=1000.0, S_max=4.0, v_cap=1029.0)
    check(abs(sz["R_hi"] - 2000.0) < 1e-6 and sz["bounds"][-1] == ("largest size", "high") and "size_m" in sz["samples"],
          "a size ceiling cuts the range where S = p R / k reaches it", f"R_hi {sz['R_hi']:.0f} m")
    tau = kin.admissible_region(0.01, R_min=1000.0, R_max=5000.0, v_cap=1029.0, tau_s=20.0)
    check(tau and abs(tau["samples"]["theta_deg"][1] - math.degrees(math.atan(0.2))) < 2.0, "with tau the region is one line, and the aspect angle one value",
          f"theta median {tau['samples']['theta_deg'][1]:.1f}° for {math.degrees(math.atan(0.2)):.1f}")
    check(kin.admissible_region(0.01, R_min=6000.0, R_max=5000.0).get("empty"), "bounds that cross leave nothing, and say so")
    check("at least 10 m/s and at most 1029" in kin.admissible_said(reg) and "the floor a stage measured" in kin.admissible_said(reg),
          "and the region has its sentence, naming what bounds it")
    check(kin.admissible_said(kin.admissible_region(0.01)) is None, "a region nothing bounds but the cap has no sentence: the figure is the fan")
    # the same region drawn two ways (the pure-mathematics survey's M2, its table: omega 0.01 rad/s, 2-20 km -- 31 % under
    # the speed of sound drawn evenly in R and Rdot, 97 % with the range log-uniform and the direction isotropic): the
    # extent is the clip's, and the region's sentence says it first and gives both draws beside it
    two = kin.admissible_region(0.01, R_min=2000.0, R_max=20000.0)
    iv, said = two["invariant"], kin.admissible_said(two)
    check(abs(two["share_subsonic"] - 0.31) < 0.03 and abs(iv["share_subsonic"] - 0.97) < 0.02 and abs(two["samples"]["speed"][1] - 525) < 25
          and abs(iv["speed"][1] - 84) < 10 and two["speed_min"] == 20.0 and two["speed_max"] == two["v_cap"]
          and said.index("that much is the clip's") < said.index("evenly in R and Ṙ") < said.index("the direction isotropic"),
          "one region, two draws: the extent stands, the share under the speed of sound is the draw's",
          f"{two['share_subsonic']:.0%} drawn evenly (median {two['samples']['speed'][1]:.0f} m/s), {iv['share_subsonic']:.0%} "
          f"invariantly (median {iv['speed'][1]:.0f})")
    odds = {m: 1 - math.sqrt(1 - 1 / m ** 2) for m in (1.155, 2, 10)}
    check(abs(odds[1.155] - 0.5) < 0.001 and abs(1 / odds[2] - 7.5) < 0.05 and abs(1 / odds[10] - 200) < 1
          and "half the time, more than twice it one time in 7.5 and more than ten times it one time in 200" in report.ISOTROPIC,
          "the fan's one-sidedness under an isotropic direction: the words the transverse row adds are the formula's",
          ", ".join(f"{m}: {p:.4f}" for m, p in odds.items()))
    wedge = kin.admissible_region(0.01, R_min=2000.0, R_max=20000.0, rate_max=0.005)
    check(wedge["invariant"]["theta_deg"][0] >= math.degrees(math.atan(0.01 / 0.005)) - 0.5 and abs(wedge["speed_max"] - 20000.0 * math.hypot(0.01, 0.005)) < 1e-6,
          "a wedge from the depth bound: the invariant draw's aspect stays inside it, and the extent's most is where the wedge meets the farthest range",
          f"theta {wedge['invariant']['theta_deg']}, at most {wedge['speed_max']:.0f} m/s")


def test_tau_of_reads_a_size_that_looms_and_nothing_else():
    """`kinematics.tau_of`'s rules (docs/method.md section 33) on drawn size series, read as the flicker stage reads them --
    a radius in whole pixels, the blur's reach on top: a size growing as a straight approach draws it gives tau at the
    last frame (and the plain law, with no room for the blur, puts it late); one that holds gives none; one read on too
    few of the frames it was tried on gives none; slips to a neighbour are dropped; a size that wanders slowly rarely
    passes; a point has no size, and its light curve is read only as what it would say, never by a thing that beats."""
    print("\nkinematics: tau from a size series, and when there is none")
    fps, tz = 30.0, 6.0
    t = np.arange(0, 4.0, 1 / fps)
    truth = tz - t[-1]
    rng = np.random.default_rng(11)
    s = np.round(24 / (tz - t) + 2.6 + rng.normal(0, 0.3, len(t)))
    r = kin.tau_of(t, s)
    plain = kin.looming_fit(t, s, offset=False)
    check(r["route"] == "looming" and r["closing"] and abs(r["tau_s"] - truth) < max(2 * r["tau_err_s"], 0.25)
          and plain["tau_last"] - truth > 0.5,
          "a size growing as 1/(t_z - t) on top of the blur's reach: tau at the last frame; the law with no room for the blur puts it late",
          f"{r['tau_s']:.2f} ± {r['tau_err_s']:.2f} s for {truth:.2f} (offset {r['looming']['offset']:.1f} px); without it {plain['tau_last']:.2f}")
    held = kin.tau_of(t, np.round(9 + rng.normal(0, 0.6, len(t))))
    check(held["route"] is None and "held" in held["why"], "a size that holds: no tau", held["why"])
    gaps = [v if i % 3 == 0 else float("nan") for i, v in enumerate(s)]
    few = kin.tau_of(t, gaps)
    check(few["route"] is None and "comes and goes" in few["why"], "read on a third of the frames it was tried on: none", few["why"])
    slips = s.copy()
    slips[::11] = 70.0                                       # the far ring reaching a neighbour
    got = kin.tau_of(t, slips)
    check(got["route"] == "looming" and got["dropped"] >= len(s[::11]) and abs(got["tau_s"] - truth) < max(2 * got["tau_err_s"], 0.25),
          "slips to a neighbour are dropped against the running median, and tau stands", f"{got['dropped']} dropped, {got['tau_s']:.2f} s")
    false = 0
    for seed in range(40):                                   # a size that wanders slowly (a second's memory): rarely a tau
        g = np.random.default_rng(100 + seed)
        e = np.zeros(len(t))
        for i in range(1, len(t)):
            e[i] = 0.97 * e[i - 1] + g.normal(0, math.sqrt(1 - 0.97 ** 2))
        false += kin.tau_of(t, np.round(9 + e))["route"] == "looming"
    traffic.rate(check, f"a size that wanders with a second's memory rarely passes as looming (the sweep's 2 in 100 stated)", false, 40,
                 WANDER_RATE, f"{false} of 40 (at most {WANDER_FALSE} before E20)")
    point = kin.tau_of(t, np.full(len(t), 2.0), flux=50.0 / (tz - t) ** 2 * (1 + 0.2 * np.sin(t)), level=20.0 * (1 + 0.2 * np.sin(t)))
    mid = tz - t.mean()
    check(point["route"] is None and "blur" in point["why"] and abs(point["light"]["tau"] - mid) < 0.1 * mid,
          "a point: no size to read; its light curve, the gain out by its ring, says what tau it would be", f"{point['light']['tau']:.2f} s for {mid:.2f}")
    beat = kin.tau_of(t, np.full(len(t), 2.0), flux=50.0 / (tz - t) ** 2, level=np.full(len(t), 20.0), beats=True)
    check(beat["light"] is None, "a thing that beats has no light-curve reading")
    capped = kin.tau_of(t, np.where(np.arange(len(t)) % 4 == 0, 3.0, kin.TAU_CAP_PX),
                        flux=50.0 / (tz - t) ** 2, level=np.full(len(t), 20.0))
    check(capped["route"] is None and capped["n"] == len(t[::4]) and "comes and goes" in capped["why"] and capped["light"],
          "a size read out to the extent's cap is no size (the Yemen object inside its gate, 2026-10-29): not \"held at "
          "80 px\", and not resolved, so its light curve is read", capped["why"])


def test_what_survives_reaches_the_stage_and_the_report():
    """The stage records the three with the band, and the report prints them as rows and a paragraph; the window
    reads the same fields."""
    print("\nstages: what survives, in the stage and the report")
    from mcdonald import stages
    rng = np.random.default_rng(9)
    fps, k, c = 30.0, 1920 / math.radians(30), (960.0, 540.0)
    t = np.arange(0, 1.0, 1 / fps)
    p = _pinhole([-200.0, 50.0, 1000.0], [60.0, -10.0, -400.0], k, c, t) + rng.normal(0, 0.5, (len(t), 2))
    trk = {i + 1: tuple(p[i]) for i in range(len(t))}
    sc = kin.AngularScale.from_fov(1920, 30.0)
    f = stages.kinematics(trk, fps, 1920, "t", sc, height=1080, size_px=8.0)
    kf = f.fields
    check(kf["projective"]["closing"] is True and kf["turn"] is not None and kf["smear"] is not None and kf["width_px"]["how"] == "given",
          "the fields: the projective test, the turn and the smear, from the width given")
    check(all(n in f.result for n in ("turn", "constant velocity", "smear")), "and their sentences in the result")
    check(kf["models"] and kf["models"]["kept"] and "motion models" in f.result
          and f.result["motion models"].startswith("the 90 % model confidence set"),
          "the model confidence set (E22) in the fields and the result", f.result.get("motion models", "")[:90])
    c_ = report.Case("t", "/tmp/t.mp4")
    report.Found("scale", {"k": f"{sc.k:.0f} px/rad"}, fields=dict(k_px_per_rad=float(sc.k), k_from="an ASSUMED field of view of 30 deg",
                                                                 fov_deg=30.0)).into(c_)
    f.into(c_)
    rows = {r[0]: r for r in c_.summary()}
    check(rows["constant velocity, as a pinhole draws it"][2].startswith("passes: closing, T = ") and "θ = " in rows["constant velocity, as a pinhole draws it"][2]
          and rows["turn radius in body widths"][2] is not None and rows["smear"][2].endswith("widths a frame"),
          "the summary's rows", rows["constant velocity, as a pinhole draws it"][2])
    line = c_.bottom_line()
    check("The track still says something without the range, the field of view or the camera's own speed." in line
          and "closing on the camera" in line, "and the bottom line's paragraph", line[line.find("The track still"):][:140])
    check("Three simple ways of moving were compared" in line and "Each was asked to predict the track's next point" in line
          and c_.survives().get("motion models") == f.result["motion models"],
          "and the set in the paragraph's words after it, and among what survives", line[line.find("Three simple"):][:160])
    reg = c_.admissible()
    check(reg and not reg.get("empty") and reg["bounds"] == [("speed cap", "high")] and "size_m" in reg["samples"],
          "the admissible region from the case: the cap alone bounds it, the size from the extent and k")
    g = stages.kinematics(trk, fps, 1920, "t", sc, height=1080)
    check("turn" in dict(g.no_power) and g.fields["turn"] is None and g.fields["projective"] is not None,
          "with no width the turn and the smear are NO POWER, the projective test stands")
    check("times the track's own jitter" in rows["constant velocity, as a pinhole draws it"][3]
          and f.fields["projective"]["fits"] is True
          and f.fields["projective"]["jitter_from"] in ("the model's residual", "the speed band's nugget"),
          "held to the track's own jitter (the larger of the band's nugget and its residual's), which it fits",
          rows["constant velocity, as a pinhole draws it"][3][-60:])
    sway = _pinhole([-200.0, 50.0, 10000.0], [600.0, -100.0, -4.0], k, c, t) + rng.normal(0, 0.1, (len(t), 2)) \
        + 2.0 * np.c_[np.sin(2 * math.pi * t / 0.8), np.cos(2 * math.pi * t / 1.1)]
    w = stages.kinematics({i + 1: tuple(sway[i]) for i in range(len(t))}, fps, 1920, "t", sc, height=1080, size_px=8.0)
    c_ = report.Case("t", "/tmp/t.mp4")
    w.into(c_)
    row = {r[0]: r for r in c_.summary()}["constant velocity, as a pinhole draws it"]
    check(w.fields["projective"]["fits"] is False and row[2].startswith("describes its trend to ") and "times its own jitter" in row[3]
          and "follows the track's trend" in c_.bottom_line() and "no closing seen" not in c_.bottom_line(),
          "a camera's sway: the row and the bottom line say the model describes its trend, not that it passes", row[2])
    # a far object that fits, with no closing seen: how fast its depth could change bounds θ with k (the ledger and the
    # summary) and cuts the admissible region to a wedge (M5)
    farp = _pinhole([-200.0, 50.0, 10000.0], [600.0, -100.0, -4.0], k, c, t) + rng.normal(0, 0.5, (len(t), 2))
    g = stages.kinematics({i + 1: tuple(farp[i]) for i in range(len(t))}, fps, 1920, "t", sc, height=1080, size_px=8.0)
    cf = report.Case("t", "/tmp/t.mp4")
    report.Found("scale", {"k": f"{sc.k:.0f} px/rad"}, fields=dict(k_px_per_rad=float(sc.k), k_from="a field of view of 30 deg",
                                                                 fov_deg=30.0)).into(cf)
    g.into(cf)
    pjf, th = g.fields["projective"], {r["symbol"]: r for r in cf.ledger()}["θ"]
    b, om = pjf["depth"]["rate_max_per_s"], g.fields["omega_rad_per_s"]
    reg = cf.admissible()
    row = {r[0]: r for r in cf.summary()}["aspect angle / range rate"]
    check(pjf["closing"] is False and pjf["fits"] is True and th["status"] == "bounded"
          and th["value"] == f"at least {math.degrees(math.atan(om / b)):.0f}°" and row[2].startswith("θ ≥ ")
          and reg["rate_max"] == b and all(rd <= b * R + 1e-9 for R, rd in reg["edge"]) and "a wedge" in kin.admissible_said(reg),
          "no closing seen on a track that fits: θ bounded below by atan(ω / the depth's rate), and the region a wedge",
          f"{th['value']} at {100 * b:.2f} % a second; {row[2]}")
    held = {n: (500.0 + 0.3 * math.sin(n), 500.0 + 0.2 * math.cos(n)) for n in range(1, 60)}
    h = stages.kinematics(held, fps, 1920, "t", sc, height=1080, size_px=8.0)
    check(h.fields["fit"]["held"] and h.fields["projective"] is None and h.fields["turn"] is None and "turn" not in dict(h.no_power),
          "a track the camera held has none of them, and no NO POWER for it either: the motion is the camera's")


# ---------------------------------------------------------------- scale
def test_the_parallax_ladder():
    """An agent's first request after `layers` (PR135, items 1 and 15): how much of a speed along
    the ground is the aircraft's own motion, seen through an object nearer than the ground.
    v_G = k v_O - (k - 1) v_A, k = h_A / (h_A - h_O). Checked against what it must give in closed
    form, and against the rule of thumb for indicated airspeed; without the two speeds it is
    NO POWER, naming what is missing."""
    print("\nkinematics: the parallax ladder")
    from mcdonald import stages
    vg, va = 200.0, 100.0
    p = kin.parallax_ladder(vg, va)
    still = p["rows"][0]
    check(abs(still["k_min"] - 3.0) < 1e-9 and abs(still["k_max"] - 3.0) < 1e-9 and abs(still["h_ratio_min"] - 2 / 3) < 1e-3,
          "a still object: k = 1 + v_G / v_A, two thirds of the way down", f"k {still['k_min']}, h {still['h_ratio_min']}")
    r = p["rows"][2]                                        # 10 m/s of its own
    check(abs(r["k_min"] - 300 / 110) < 1e-9 and abs(r["k_max"] - 300 / 90) < 1e-9,
          "an object with a speed of its own: the range every direction allows", f"{r['k_min']:.3f} to {r['k_max']:.3f}")
    # the same, with the directions: a ground motion due west from an aircraft heading east
    v = kin.parallax_ladder(vg, va, own_heading=90.0, ground_bearing=270.0)
    check(v["stationary_off_deg"] == 0.0 and v["rows"][0]["k"] and abs(v["rows"][0]["k"][0] - 3.0) < 1e-3,
          "with both directions, the still object is k = 3 again, and exactly opposite the heading", str(v["rows"][0]))
    k = v["rows"][2]["k"]
    G, A = vg * np.array([-1.0, 0.0]), va * np.array([1.0, 0.0])
    check(k and all(abs(np.hypot(*(G + (x - 1) * A)) - 10.0 * x) < 0.05 for x in k),
          "and each k for 10 m/s of its own solves k v_O = |v_G + (k - 1) v_A|", str(k))
    # the still row's `closest`: the least speed of its own, |v_A + (v_G - v_A) / k| at its smallest over k >= 1
    least = lambda G, A: min((float(np.hypot(*(A + (G - A) / x))), x) for x in np.geomspace(1.0, 1e5, 400001))
    off = kin.parallax_ladder(vg, va, own_heading=90.0, ground_bearing=260.0)["rows"][0]
    G = vg * np.array([math.sin(math.radians(260.0)), math.cos(math.radians(260.0))])
    want, at = least(G, np.array([va, 0.0]))
    check(not off["k"] and abs(off["closest"]["own_speed_needed_m_s"] - want) < 0.01 and abs(off["closest"]["k"] - at) < 0.01
          and want < vg * math.sin(math.radians(10)) / 2,
          "10 deg off the heading, a still object fits nowhere; the least it needs of its own is the smallest "
          "|v_G + (k - 1) v_A| / k, not v_G sin 10 deg (that is k times a speed, at another k)",
          f"{off['closest']} against {want:.2f} at k {at:.3f}")
    # a known answer built backwards: 10 m/s due north at three quarters of the aircraft's height (k 4), and
    # an aircraft and a ground motion that give it as the least -- v_A = (100, 10), v_G = (-300, 10)
    hd = lambda e, n: math.degrees(math.atan2(e, n)) % 360.0
    kn = kin.parallax_ladder(math.hypot(-300, 10), math.hypot(100, 10), own_heading=hd(100, 10), ground_bearing=hd(-300, 10),
                             h_own_m=2000.0, speeds=(0.0,))["rows"][0]["closest"]
    check(abs(kn["own_speed_needed_m_s"] - 10.0) < 0.01 and abs(kn["k"] - 4.0) < 1e-3 and kn["h_m"] == 1500,
          "an object made to move 10 m/s of its own at k 4: the still row says 10 m/s at k 4, 1500 m of 2000", str(kn))
    # PR043 on N. Long's homography (Table 2, unchanged in his revision of 2026-11-01): the ground point
    # 2350.32 m/s toward 69.58 deg, the aircraft 76.37 m/s on 272.7 deg at 1610.6 m. His Fig. 4 and text:
    # 30 m/s (a bird) above 1560 m, Mach 1 at 1340 m, Mach 5 up to 434 m. The flat model has no climb in it,
    # and his camera descends 5.01 m/s, worth up to about 15 m/s of the object's own near 1564 m (the
    # docstring); his curve goes on down to about 21 m/s at 1570 m, past his own cut-off, where the ladder
    # bottoms out at 29.1.
    p = kin.parallax_ladder(2350.32, 76.37, own_heading=272.7, ground_bearing=69.58, h_own_m=1610.6,
                            speeds=(0.0, 30.0, 340.3, 1701.5))["rows"]
    c = p[0]["closest"]
    check(abs(c["own_speed_needed_m_s"] - 29.1) < 0.1 and 1560 <= c["h_m"] <= 1568 and c["k"] > 30,
          "PR043 on Long's numbers: a still object fits nowhere, and the least it needs is 29.1 m/s of its own, "
          "1564 m up (it said 922.9 m/s before the fix)", str(c))
    check(p[1]["h_m"] == [1559, 1568] and len(p[2]["h_m"]) == 1 and abs(p[2]["h_m"][0] - 1340) <= 5
          and len(p[3]["h_m"]) == 1 and abs(p[3]["h_m"][0] - 434) <= 5,
          "and its other rows are Long's Fig. 4: 30 m/s at 1559-1568 m, Mach 1 near 1340 m, Mach 5 near 434 m",
          str([r["h_m"] for r in p[1:]]))
    # PR023 on the same table: the ground point 20.40 m/s on 113.33 deg, the aircraft 6.54 m/s on 113.6 --
    # the same way and faster, where a still point's ground track runs against the aircraft
    w = kin.parallax_ladder(20.40, 6.54, own_heading=113.6, ground_bearing=113.33, h_own_m=1351.3, speeds=(0.0,))
    c = w["rows"][0]["closest"]
    check(c["k"] is None and abs(c["own_speed_needed_m_s"] - 6.54) < 0.01 and w["stationary_off_deg"] > 179,
          "PR023 on Long's numbers: the ground moving the aircraft's way, faster -- no nearest height, and never "
          "less than the aircraft's own 6.54 m/s", str(c))
    said = kin.ladder_said(w, 20.40, 6.54, 1351.3)
    check(any("never less" in s for s in said) and not any("k None" in s for s in said), "and it says so", said[1])

    # the aircraft's climb (Jacob, 2026-11-02): k v_O = v_G + (k - 1) (v_A + w L / tan(depression)). A still thing
    # 1338 m up, under PR043's camera descending 5.01 m/s, 17.87 deg down: its ground point drawn exactly through 24
    # frames and fitted for a velocity, as Long's is. Looking ahead (270, as PR043 does) the level ladder puts it
    # 53 m too low; looking aside (180) it says it must move 12.7 m/s of its own
    unit = lambda b: np.array([math.sin(math.radians(b)), math.cos(math.radians(b))])
    hA, climb, dep, hO = 1610.6, -5.01, 17.87, 1338.0
    Av = 76.37 * unit(272.7)
    got = {}
    for look in (270.0, 180.0):
        X0 = hA / math.tan(math.radians(dep)) * (1 - hO / hA) * unit(look)        # the object, from under the aircraft
        ts = np.arange(24) / 29.97
        gp = np.array([Av * t + (X0 - Av * t) * (hA + climb * t) / (hA + climb * t - hO) for t in ts])
        Gv = np.polyfit(ts, gp, 1)[0]
        vG, bG, mid = float(np.hypot(*Gv)), math.degrees(math.atan2(*Gv)) % 360.0, hA + climb * ts.mean()
        tilt = kin.parallax_ladder(vG, 76.37, 272.7, bG, mid, speeds=(0.0,), climb=climb, look=look, depression=dep)
        got[look] = (kin.parallax_ladder(vG, 76.37, 272.7, bG, mid, speeds=(0.0,))["rows"][0]["closest"],
                     tilt["rows"][0]["closest"], tilt["climb"]["along_sight_m_s"])
    (la, ca, sa), (ls, cs, ss) = got[270.0], got[180.0]
    check(abs(la["h_m"] - hO) > 40 and ls["own_speed_needed_m_s"] > 10
          and all(c["own_speed_needed_m_s"] < 0.5 and abs(c["h_m"] - hO) <= 3 for c in (ca, cs)) and abs(sa + 15.55) < 0.05,
          "a still thing under a descending aircraft: the level ladder puts it at the wrong height (looking ahead) or "
          "makes it move (looking aside); the climb folded in finds it still, at its height",
          f"ahead: level {la['h_m']} m, with the climb {ca['h_m']} m at {ca['own_speed_needed_m_s']} m/s; aside: level "
          f"{ls['own_speed_needed_m_s']} m/s, with the climb {cs['own_speed_needed_m_s']} m/s at {cs['h_m']} m")
    # PR043 against Long's Fig. 4 (its vector paths, revision of 2026-11-01), from inputs that are not his figure: the
    # descent from his Table 2, the depression from his slant range (asin(1610.6 / 5248.6)), the bearing from the video's
    # own north pointer (theta 90.04 deg, the reference case's pr43_north.csv). His curve ends at 23.5 m/s at its
    # 1570 m mark, where the level ladder cannot go under 29.1; his cut-off is 658.5 m/s at 1132 m (level: 1126)
    p = kin.parallax_ladder(2350.32, 76.37, 272.7, 69.58, 1610.6, speeds=(0.0, 658.5), climb=-5.01, look=270.0, depression=17.87)
    c, cut = p["rows"][0]["closest"], p["rows"][1]["h_m"]
    check(abs(c["own_speed_needed_m_s"] - 24.0) < 0.3 and 1570 <= c["h_m"] <= 1576 and len(cut) == 1 and abs(cut[0] - 1132) <= 2,
          "PR043 with its descent: the least it needs is 24.0 m/s, about 1573 m up (Long's curve ends at 23.5, 1570 m), "
          "and his cut-off's speed at 1132 m", f"{c}; 658.5 m/s at {cut}")
    lv = kin.parallax_ladder(2350.32, 76.37, 272.7, 69.58, 1610.6, speeds=(0.0, 658.5), climb=-5.01)
    lo = kin.parallax_ladder(2350.32, 76.37, 272.7, 69.58, 1610.6, speeds=(0.0, 658.5), look=270.0, depression=17.87)
    nd = kin.parallax_ladder(2350.32, 76.37, speeds=(0.0,), climb=-5.01, look=270.0, depression=17.87)
    flat = kin.parallax_ladder(2350.32, 76.37, 272.7, 69.58, 1610.6, speeds=(0.0, 658.5))
    check(lv["climb"] is None and "--line-of-sight" in lv["climb_unused"] and lv["rows"] == flat["rows"]
          and lo["climb"] is None and "fourth part" in lo["climb_unused"] and nd["climb"] is None and "heading" in nd["climb_unused"]
          and flat["climb"] is None and flat["climb_unused"] is None,
          "a climb with no line of sight, a line of sight with no climb, or either with no directions: not used, the "
          "rows the level ones, and why", " | ".join(x["climb_unused"] for x in (lv, lo, nd)))
    i = kin.parallax_inputs("2350.32m/s,69.58", "76.37m/s,272.7,1610.6m,-5.01m/s", "270,17.87")
    j = kin.parallax_inputs("480mph,265", "250kias@7000ft,85,,-1000fpm")
    check(i["climb_m_s"] == -5.01 and i["look_deg"] == 270.0 and i["depression_deg"] == 17.87 and "descending at 5.01 m/s" in i["said"][1]
          and "line of sight toward 270 deg, 17.87 deg below" in i["said"][2]
          and abs(j["climb_m_s"] + 5.08) < 0.001 and abs(j["h_own_m"] - 2133.6) < 0.1 and j["look_deg"] is None,
          "the climb as the aircraft's fourth part (m/s or feet a minute; an indicated speed's height leaves the third "
          "empty), the line of sight as bearing,depression", " / ".join(i["said"][1:]))
    bad = []
    for text in ("270", "west,10", "270,0", "270,95"):
        try:
            kin.line_of_sight_of(text)
        except ValueError as e:
            bad.append(str(e))
    try:
        kin.climb_of("down")
    except ValueError as e:
        bad.append(str(e))
    check(len(bad) == 5 and all("give" in b or "depression" in b for b in bad),
          "a line of sight or climb it cannot read says how to write it", bad[-1][:80] if bad else "")
    fields, npw, lines = stages.parallax("2350.32m/s,69.58", "76.37m/s,272.7,1610.6m,-5.01m/s", "270,17.87")
    f2, npw2, _ = stages.parallax("2350.32m/s,69.58", "76.37m/s,272.7,1610.6m,-5.01m/s", "toward the hills")
    check(fields and fields["climb"]["v_own_m_s"] < 70 and any("worth -15.5 m/s of its speed along the line of sight" in x for x in lines)
          and any("(its climb folded in)" in x for x in lines) and f2 is None and "BEARING,DEPRESSION" in npw2[0][1],
          "the stage: the climb in its fields and said, the aircraft's speed the rows take; a line of sight it cannot "
          "read is NO POWER with the sentence", next((x for x in lines if "worth" in x), "")[:120])
    trk = {n: (100.0 + 5.0 * n, 500.0 + 0.5 * n) for n in range(1, 40)}
    k = stages.kinematics(trk, 29.97, 1920, "t", ground_speed="2350.32m/s,69.58", own_ship="76.37m/s,272.7,1610.6m,-5.01m/s",
                          line_of_sight="270,17.87", height=1080)
    said = k.result.get("parallax", "")
    check("line of sight toward 270 deg" in said and "the least it needs of its own is 24.0 m/s, at h_O/h_A 0.977 (1573 m)" in said
          and not any(n.startswith("Parallax ladder -- line of sight") for n in k.notes),
          "the kinematics step's line: what was given, the line of sight among it, and the least a still object needs",
          said[-150:])
    tas = kin.tas_from_ias(250 * kin.KNOTS, 10000 * 0.3048) / kin.KNOTS
    check(abs(kin.tas_from_ias(100.0, 0.0) - 100.0) < 1e-9 and 285 < tas < 295,
          "indicated airspeed: true at sea level, and 250 kt at 10,000 ft is about 290 kt true", f"{tas:.1f} kt")
    got = kin.speed_of("480mph")[0], kin.speed_of("250kt")[0], kin.speed_of("400 km/h")[0]
    check(abs(got[0] - 214.58) < 0.01 and abs(got[1] - 128.61) < 0.01 and abs(got[2] - 111.11) < 0.01,
          "speeds in the units reports give them", str([round(x, 2) for x in got]))
    fields, npw, _ = stages.parallax(None, "180kt")
    check(fields is None and npw and "--ground-speed" in npw[0][1] and "--own-ship" not in npw[0][1],
          "without a ground speed it is NO POWER, and says which of the two is missing", npw[0][1][:80] if npw else "")
    fields, npw, _ = stages.parallax("fast", "180kt")
    check(fields is None and npw and "480mph" in npw[0][1], "a speed it cannot read says how to write one", npw[0][1][:80] if npw else "")
    fields, npw, lines = stages.parallax("480mph,265", "250kias@7000ft,85")
    check(fields and not npw and fields["own_band"] and "with_the_air_15C_colder_and_warmer" in fields and fields["h_own_m"] > 2000,
          "an indicated airspeed at a height gives the band a day 15 C colder or warmer, and the height", lines[1])


def test_the_fov_ladder_shows_the_spread():
    print("\nscale: the FOV ladder")
    rows = scale.fov_ladder(540.0, 1920, (3, 10, 30, 54), ranges_m=(5000,))
    lo, hi = rows[0]["speeds"][5000], rows[-1]["speeds"][5000]
    check(hi / lo > 15, "plausible fields span more than an order of magnitude",
          f"{lo:.0f} to {hi:.0f} m/s at 5 km = x{hi / lo:.0f}")
    check(rows[0]["k"] > rows[-1]["k"], "a narrow field means a larger k")


def test_k_from_a_reference_at_known_range():
    print("\nscale: k from a known-size object at a known range")
    k = scale.k_from_reference(920.0, 180.0, 12000.0)
    check(close(k, 920 * 12000 / 180, 1e-6), "k = p R / S", f"{k:.0f} px/rad")
    back = kin.object_size(920.0, 12000.0, k)
    check(close(back, 180.0, 1e-6), "and it round-trips through the size equation")


def test_measure_reference_finds_a_synthetic_bar():
    """A dark bar of known length and angle on a noisy field."""
    print("\nscale: measuring an in-frame reference")
    rng = np.random.default_rng(7)
    g = rng.normal(180, 6, (400, 700))
    L, ang = 240.0, 12.0
    ax = np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))])
    c = np.array([350.0, 200.0])
    for s_ in np.arange(-L / 2, L / 2, 0.25):
        for o in np.arange(-6, 6.5, 0.5):
            p = c + ax * s_ + np.array([-ax[1], ax[0]]) * o
            g[int(round(p[1])), int(round(p[0]))] = 40
    m = scale.measure_reference(g, (350, 200), angles=np.arange(0, 25, 0.5), extent=220)
    check(m is not None, "the bar is found")
    if m:
        check(close(m["length_px"], L, 8), "length within 8 px", f"{m['length_px']:.1f} (truth {L})")
        check(close(m["angle_deg"], ang, 1.5), "angle within 1.5 deg",
              f"{m['angle_deg']:.1f} (truth {ang})")


# ---------------------------------------------------------------- comotion
def test_comotion_verdicts_have_an_honest_middle():
    print("\ncomotion: verdict boundaries")
    check(comotion.verdict(0.4, 0.2)[0] == "CARRIED", "under one diameter is carried")
    check(comotion.verdict(2.0, 1.0)[0] == "INCONCLUSIVE", "the middle is named, not forced")
    check(comotion.verdict(18.1, 2.47)[0] == "MOVES THROUGH", "PR055 moves through")
    check(comotion.verdict(None, None)[0] == "NO POWER", "nothing measured is NO POWER")
    check("NOT a statement that the motion is anomalous" in comotion.verdict(18.1, 2.47)[1],
          "and the strong verdict carries its own caveat")


def test_comotion_integrates_relative_motion_correctly():
    print("\ncomotion: object minus field")
    # object moves 10 px/pair, the field 4 px/pair, both to the right
    rows = [(i, i + 5, 1 / 6, 10.0, 0.0, 4.0, 0.0, 6.0, 0.0, 12, 0.3) for i in range(1, 31, 5)]
    s = np.array(rows, float)
    tot = comotion.integrate(s, diameter_px=12.0)
    check(close(tot["rel_D"], 6 * len(rows) / 12.0, 1e-6), "relative displacement in D",
          f"{tot['rel_D']:.2f} D")
    check(close(tot["obj_D"] - tot["flow_D"], tot["rel_D"], 1e-6),
          "object - field is the difference, measured on the same pairs")
    check(close(tot["rel_dir_deg"], 90.0, 0.01), "direction is clockwise from screen-up")


# ---------------------------------------------------------------- marking
def test_marks_carry_everything_the_linker_needs():
    """Two clicks are the whole human input: a seed and a velocity."""
    print("\nmark: what two clicks produce")
    import matplotlib
    matplotlib.use("Agg")
    from mcdonald.mark import MarkSet
    ms = MarkSet("pr113", "/tmp/x.mp4", 30.0)
    check(ms.velocity() is None, "no velocity from zero marks")
    ms.add("object", 408, 1009.0, 313.0)
    check(ms.velocity() is None, "nor from one")
    ms.add("object", 411, 702.0, 604.0)
    v = ms.velocity()
    check(v is not None and abs(v[0] + 102.3) < 0.2 and abs(v[1] - 97.0) < 0.2,
          "two marks give the velocity", f"({v[0]:+.1f}, {v[1]:+.1f})")
    check(ms.seed() == (408, 1009.0, 313.0), "and the seed is the first mark")
    check(ms.count() == 2, "count is across all classes")
    ms.add("boresight", 408, 960.0, 540.0)
    check(ms.count() == 3 and ms.velocity() == v,
          "a mark of another class does not disturb the object track")
    check(ms.remove_last("object", 411) is not None and ms.velocity() is None,
          "deleting a mark takes the velocity with it")


def test_marks_round_trip_and_read_back_as_a_track():
    print("\nmark: files")
    import tempfile
    import matplotlib
    matplotlib.use("Agg")
    from mcdonald import forensics as vf
    from mcdonald.mark import MarkSet
    with tempfile.TemporaryDirectory() as td:
        ms = MarkSet("t", "/tmp/x.mp4", 30.0)
        for n, x, y in ((10, 100.0, 200.0), (20, 300.0, 260.0), (30, 500.0, 320.0)):
            ms.add("object", n, x, y)
        j = ms.save(f"{td}/t_marks.json")
        again = MarkSet("t", "/tmp/x.mp4", 30.0).load(j)
        check(again.track() == ms.track(), "JSON round-trips")
        c = ms.write_track_csv(f"{td}/t_marks.csv")
        t = vf.read_track(c)
        check(t == ms.track(), "and the CSV reads back through the package's own reader",
              f"{len(t)} rows")
        check(open(c, encoding="utf-8").readline().startswith("#"),
              "the CSV carries a provenance header, which read_track skips")


def test_a_snapped_mark_never_passes_for_a_hand_mark():
    """A mark snapped to the detector's centroid agrees with the detector because
    it is the detector's. It has to say so everywhere it goes."""
    print("\nmark: provenance")
    import tempfile
    import matplotlib
    matplotlib.use("Agg")
    from mcdonald import forensics as vf
    from mcdonald.mark import MarkSet
    ms = MarkSet("t", "/tmp/x.mp4", 30.0)
    ms.add("object", 10, 100.0, 200.0)
    ms.add("object", 20, 300.4, 260.2, how="snapped to the 21 px dark candidate 1.8 px from a click at (301.9, 259.2)")
    check(ms.how_of("object", 10) is None and "snapped" in ms.how_of("object", 20), "a mark is by hand unless it says otherwise")
    check(ms.by_hand() == {10: (100.0, 200.0)}, "and the hand marks can be asked for alone")
    check(ms.velocity() is not None, "a snapped mark still counts toward the velocity: it is a position")
    with tempfile.TemporaryDirectory() as td:
        again = MarkSet("t", "/tmp/x.mp4", 30.0).load(ms.save(f"{td}/t_marks.json"))
        check(again.how == ms.how and again.marks == ms.marks, "provenance round-trips through the JSON")
        c = ms.write_track_csv(f"{td}/t_marks.csv")
        text = open(c, encoding="utf-8").read()
        check(vf.read_track(c) == ms.track(), "the CSV still reads back as the same track")
        rows = [ln for ln in text.splitlines() if not ln.startswith("#")]
        check("1 of 2 are NOT hand positions" in text and rows[1].endswith(",hand") and "snapped to the 21 px" in rows[2],
              "and says, in its header and on the row, which mark is not a hand's")
    ms.add("object", 20, 301.0, 259.0)
    check(ms.how_of("object", 20) is None, "placing it again by hand makes it a hand mark")
    ms.add("object", 30, 1.0, 1.0, how="snapped")
    ms.remove_last("object", 30)
    check("how" not in ms.to_dict(), "and a file with only hand marks is the file it always was")
    ms.add("horizon", 7, 1.0, 1.0)
    ms.remove_last("horizon", 7)
    check("horizon" not in ms.marks, "deleting a class's last mark leaves no empty class behind")
    old = MarkSet("t", "/tmp/x.mp4", 30.0)
    old.marks = {"object": {5: (1.0, 2.0)}}
    with tempfile.TemporaryDirectory() as td:
        import json as _json
        p = f"{td}/old_marks.json"
        open(p, "w", encoding="utf-8").write(_json.dumps({"tag": "t", "video": "/tmp/x.mp4", "fps": 30.0, "classes": {"object": {"5": [1.0, 2.0]}}}))
        check(MarkSet("t", "/tmp/x.mp4", 30.0).load(p).marks == old.marks, "a marks file from before provenance still loads")
        open(p, "w", encoding="utf-8").write(_json.dumps({"classes": {"object": {"408": [1009, 313]}}}))
        by_hand = MarkSet("t", "/tmp/x.mp4", 30.0).load(p)
        check(by_hand.marks == {"object": {408: (1009.0, 313.0)}} and isinstance(by_hand.marks["object"][408][0], float),
              "and so does one written by hand or by an agent: four lines, whole numbers, nothing but the marks")


def test_a_mark_a_person_typed_is_a_persons_and_not_a_hands():
    """`mark --set` recorded every mark as an agent's -- a person at a terminal who read the
    positions off `look` as well (2026-09-23, the handoff's Next 7). With --typed they are a
    person's, typed: not an agent's, and not a hand's either, and the report says whose."""
    print("\nmark: typed by a person")
    from mcdonald.mark import MarkSet, apply_sets

    class Whole:
        n1, W, H = 100, 640, 480
    ms = MarkSet("t", "/tmp/x.mp4", 30.0)
    apply_sets(ms, Whole(), ["object@10=100,200", "object@20=300,260"], [], why="the dark speck, read off look --at", typed=True)
    check(ms.kind("object", 10) == "typed" and ms.by_hand() == {} and ms.how_of("object", 20).startswith("typed: the dark speck"),
          "--typed marks are a person's, typed: never a hand's", ms.how_of("object", 20))
    apply_sets(ms, Whole(), ["object@30=1,1"], [])
    check(ms.kind("object", 30) == "agent", "and without it, an agent's, as before")
    c = report.Case("t", "/tmp/x.mp4")
    c.identified({10: ms.how_of("object", 10), 20: ms.how_of("object", 20)}, 2)
    md = c.markdown()
    check("decided by a person, who typed the positions" in md and "agent" not in md[md.index("## Where the marks came from"):],
          "a report on typed marks says a person decided, and how", md[md.index(">"):md.index(">") + 90])


# ---------------------------------------------------------------- report
def test_a_beat_inside_a_flames_band_is_said_with_what_can_tell_them_apart():
    """A flame is a look-alike the beat cannot clear (flicker's item 11, 2026-10-20; Jacob: "important for mcdonald to note
    and handle"): a sky lantern's flame puffs at 4.7-8.7 Hz and a bundle of candles flickers near 10, each with its own
    phase, so members out of step do not clear it either. The bottom line says so wherever a beat is marked with one, and
    says which way the group's rigidity (`groups`) points: lanterns drifting on one wind keep their places, a flock
    rearranges. For one object it says that nothing here decides it. The headline is not touched."""
    print("\nreport: a beat inside a flame's band, and the group's rigidity beside it")
    from mcdonald import report
    lantern = [dict(hz=6.7, what="a sky lantern's flame, which puffs at 4.7-8.7 Hz with its own phase", source="sky lantern",
                    band=[[4.7, 8.7]], covers=False)]
    one = report.Case("t", "/tmp/x.mp4")
    report.Found("flicker", {"finding": "it beats"}, fields=dict(beats=True, beat={"object": dict(
        hz=6.43, double_hz=None, first=1, last=300, amplitude=0.12, stands=80.0, lookalike=lantern)}, finding="it beats")).into(one)
    line = one.bottom_line()
    check("the rate at which a flame flickers" in line and "Nothing here decides it for one object" in line and one.conclusion()[0] == report.BIRD,
          "one object's beat inside the lantern's band: the bottom line says a flame flickers there and nothing here decides "
          "it; the headline still names a bird", line[-200:])
    members = {f"member {i}": dict(hz=hz, double_hz=None, first=1240, last=1389, amplitude=0.15, stands=90.0, lookalike=lantern)
               for i, hz in enumerate((7.85, 7.38, 7.11), 1)}
    said = {}
    for rigid in (False, True, None):
        flock = report.Case("t", "/tmp/x.mp4")
        report.Found("flicker", {"finding": "out of step"}, fields=dict(beats=True, beat=members, finding="out of step")).into(flock)
        report.Found("groups", {"finding": "-"}, fields=dict(several=True, rigid=rigid, finding="-")).into(flock)
        said[rigid] = flock.bottom_line()
    check("being out of step cannot tell a flame from a wingbeat" in said[False] and "does not keep its shape" in said[False]
          and "keeps its shape, as lanterns" in said[True] and "was not read" in said[None],
          "a flock's beats inside it: out of step does not clear a flame; the group that rearranges, keeps its shape, or was "
          "not read is said each way", said[False][-160:])
    plain = report.Case("t", "/tmp/x.mp4")
    report.Found("flicker", {"finding": "it beats"}, fields=dict(beats=True, beat={"object": dict(
        hz=3.5, double_hz=None, first=1, last=300, amplitude=0.12, stands=80.0, lookalike=[])}, finding="it beats")).into(plain)
    check("flame" not in plain.bottom_line(), "a beat outside every flame's band says nothing of flames", plain.bottom_line()[-120:])


def test_the_report_shows_a_beat_that_is_the_objects():
    """Jacob, 2026-09-29, a bird clip: the flicker stage had found a beat and the report kept it under
    the folded measurements, so it read as no beat found. A beat that is the object's own is a row of
    the summary (the last, after the Technical Note's variables) and a sentence of the bottom line;
    a stage that found none puts its reason in the row."""
    print("\nreport: the beat, in the summary and the bottom line")
    c = report.Case("t", "/tmp/x.mp4")
    c.clip = dict(width=640, height=512, fps=60.0, fps_exact="60", n0=369, n1=721)
    beat = dict(hz=3.94, double_hz=7.88, first=602, last=721, amplitude=0.097, stands=399.0, resolution_hz=0.5,
                source="the clearest of 11 windows of 2 s that beat, of 17", hz_range=[3.94, 3.97], windows_passing=11, windows=17)
    report.Found("flicker", {"object": "3.94 Hz (and 7.88, its double), 9.7%, 399x the band, frames 602–721",
                             "finding": "it beats at 3.94 Hz (and at 7.88, its double)"},
                 fields=dict(beats=True, beat={"object": beat}, finding="it beats at 3.94 Hz (and at 7.88, its double)")).into(c)
    rows = {r[0]: (r[2], r[3]) for r in c.summary()}
    check(rows.get("brightness beat", (None,))[0] == "3.9 Hz (and 7.9 Hz, its double)" and "602–721" in rows["brightness beat"][1]
          and "wingbeat" in rows["brightness beat"][1] and list(r[0] for r in c.summary())[-1] == "brightness beat",
          "the summary's last row: the beat, its double, its frames, and that a wingbeat is one of the things that beat",
          str(rows.get("brightness beat"))[:120])
    label, head = c.conclusion()
    check(label == "Beats like a bird" and head.startswith("A bird is the leading explanation. Its brightness rises and falls 3.9 times a second")
          and "It also beats 7.9 times a second, its double" in head and "wingbeat" in head and "tumbling body" in head,
          "a beat at a wingbeat's rate makes a bird the leading explanation of the conclusion, labelled Beats like a bird (2026-10-12), with the alternatives named "
          "(Jacob, Galileo flyer 2, 2026-10-07)", head[:100])
    check(c.in_short() == "Its brightness rises and falls 3.9 times a second, the rate of a wingbeat.",
          "and the window's card says it in one short sentence, the beat the label rests on (Jacob, 2026-11-23)", c.in_short())
    flock = report.Case("t", "/tmp/x.mp4")                 # a group whose members beat, each its own: PR135's six (2026-10-08)
    members = {f"member {i}": dict(hz=hz, double_hz=None, first=1240, last=1392, amplitude=0.2, stands=100.0)
               for i, hz in enumerate((7.85, 7.38, 8.02, 7.10, 7.66, 7.61), 1)}
    report.Found("flicker", {"finding": "members over the same frames beat at different frequencies or out of step"},
                 fields=dict(beats=True, beat=members, finding="members over the same frames beat at different frequencies or out of step")).into(flock)
    label, head = flock.conclusion()
    rows = {r[0]: (r[2], r[3]) for r in flock.summary()}
    check(label == "Beats like a bird" and head.startswith("A flock of birds is the leading explanation. Its 6 members each beat 7.1–8.0 times a second")
          and "out of step" in head and "too briefly" not in head and rows["brightness beat"][0] == "6 members: 7.1–8.0 Hz"
          and "each member's own" in rows["brightness beat"][1]
          and "6 members beat 7.8, 7.4, 8.0, 7.1, 7.7, 7.6 times a second" in flock.bottom_line(),
          "a group whose members each beat at a wingbeat's rate, out of step: a flock of birds, in the conclusion, the summary "
          "and the bottom line", head[:110])
    part = report.Case("t", "/tmp/x.mp4")                  # one member beating too slowly for wings, and three seen too briefly
    members["member 6"] = dict(members["member 6"], hz=1.0)
    report.Found("flicker", {"finding": "members over the same frames beat at different frequencies or out of step"},
                 fields=dict(beats=True, beat=members, short=["member 7", "member 8", "member 9"],
                             finding="members over the same frames beat at different frequencies or out of step")).into(part)
    label, head = part.conclusion()
    check(head.startswith("A flock of birds is the leading explanation. 5 of its 6 members each beat 7.1–8.0 times a second")
          and head.endswith("would beat too. 3 more were seen too briefly to tell.") and part.conclusion()[0] == "Beats like a bird",
          "a member beating outside the wingbeat band is counted among the members, not the flock; members too brief for a beat "
          "(under 60 frames: PR135's after the group's jump) are said", head[-80:])
    held = report.Case("t", "/tmp/x.mp4")                  # a member whose own beat did not pass the tests (2026-10-09)
    six = {n: dict(b, hz=7.5) if n == "member 6" else b for n, b in members.items()}
    report.Found("flicker", {"finding": "members over the same frames beat at different frequencies or out of step"},
                 fields=dict(beats=True, beat=six, strong=[f"member {i}" for i in range(1, 6)],
                             finding="members over the same frames beat at different frequencies or out of step")).into(held)
    label, head = held.conclusion()
    rows = {r[0]: (r[2], r[3]) for r in held.summary()}
    check(head.startswith("A flock of birds is the leading explanation. 5 of its 6 members each beat 7.1–8.0 times a second")
          and rows["brightness beat"][0] == "5 of 6 members: 7.1–8.0 Hz" and "5 of its 6 members beat " in held.bottom_line(),
          "a member whose beat did not pass the stage's tests (`strong`) is not counted among those that beat, in the "
          "conclusion, the summary or the bottom line, though its strongest is at a wingbeat's rate", head[:100])
    check("beats 3.9 times a second, and also 7.9, its double. That rhythm is the object's own, not the video's" in c.bottom_line(),
          "the bottom line says it", c.bottom_line()[:120])
    # the headline rule (Jacob, 2026-10-17): a bird is named only from a beat that comes back -- the whole track beats, or
    # two windows apart agree (flicker's `comes_back`); a case from before has no mark, and its beats came back
    one = dict(hz=7.1, double_hz=None, first=300, last=359, amplitude=0.08, stands=60.0, resolution_hz=0.5,
               source="the clearest of 2 windows of 2 s that beat, of 40", windows_passing=2, windows=40)

    def beating(**marks):
        k = report.Case("t", "/tmp/x.mp4")
        report.Found("flicker", {"finding": "it beats at 7.1 Hz"},
                     fields=dict(beats=True, beat={"object": dict(one, **marks)}, finding="it beats at 7.1 Hz")).into(k)
        return k
    once = beating(whole_passes=False, windows_apart=1, comes_back=False)
    label, head = once.conclusion()
    rows = {r[0]: (r[2], r[3]) for r in once.summary()}
    check(label != report.BIRD and "bird is the leading" not in head and "in one stretch, frames 300–359" in head
          and "too little to name a bird" in head and "One stretch only" in rows["brightness beat"][1]
          and "beats 7.1 times a second, in one stretch, frames 300–359. That rhythm is the object's own" in once.bottom_line(),
          "a beat in one stretch names no bird: the conclusion, the summary and the bottom line say it is one stretch", head[:110])
    check(beating(whole_passes=False, windows_apart=2, comes_back=True).conclusion()[0] == report.BIRD
          and beating(whole_passes=True, windows_apart=0, comes_back=True).conclusion()[0] == report.BIRD
          and beating().conclusion()[0] == report.BIRD,
          "two windows apart that agree, or the whole track, name a bird -- and so does a case from before the rule, with no mark")
    # under a wingbeat's rate one stretch is still one stretch (2026-10-30, a Galileo airliner's 1.7 Hz, which read "a rhythm
    # of its own and not the video's" with nothing to say it was one window of 111)
    slow = beating(hz=1.7, whole_passes=False, windows_apart=1, comes_back=False)
    head = slow.conclusion()[1]
    check("beats 1.7 times a second in one stretch, frames 300–359, and not elsewhere along its track" in head
          and "and not the video's" not in head and "name a bird" not in head,
          "a beat in one stretch under a wingbeat's rate says it is one stretch, and has no bird to refuse", head[:130])
    # the stage kept no beat from a stretch its own continuum does not hold (flicker's item 15): the report has none to say
    gone = report.Case("t", "/tmp/x.mp4")
    report.Found("flicker", {"finding": "no beat of its own"},
                 fields=dict(beats=False, beat={"object": dict(one, hz=1.7, comes_back=False)}, strong=[], unheld=["object"],
                             finding="what beats at 1.70 Hz, 16% of its brightness, does so in one stretch: no beat of its own")).into(gone)
    rows = {r[0]: (r[2], r[3]) for r in gone.summary()}
    check(not report.own_beats(gone.stages["flicker"]["fields"]) and "beats at" not in gone.conclusion()[1]
          and "rhythm" not in gone.conclusion()[1] and "beats at" not in gone.bottom_line()
          and rows["brightness beat"][0] is None and "no beat of its own" in rows["brightness beat"][1],
          "a stretch the stage did not keep is no beat in the conclusion or the bottom line, and the row says why", gone.conclusion()[1][:110])
    # the camera's own shake at the beat (flicker's item 17): no bird, and the conclusion, the summary and the bottom line say why
    shook = beating(comes_back=True, amplitude=0.25, shaken=dict(px=0.39, local=171.0, per_px=0.9))
    label, head = shook.conclusion()
    rows = {r[0]: (r[2], r[3]) for r in shook.summary()}
    check(label != report.BIRD and "bird is the leading" not in head and "the whole picture shakes at that rate by 0.39 pixels" in head
          and "no bird is named" in head and "shakes at that rate by 0.39 pixels" in rows["brightness beat"][1]
          and "by 0.39 pixels, so the beat may be the camera's" in shook.bottom_line() and "the object's own" not in shook.bottom_line(),
          "a beat the camera's shake may make names no bird, and each place says so", head[:120])
    three = {f"member {i}": dict(one, hz=hz, comes_back=True, amplitude=0.2, **k)
             for i, (hz, k) in enumerate(((7.8, {}), (7.4, dict(shaken=dict(px=0.3, local=30.0, per_px=0.7))), (7.1, {})), 1)}
    check(sorted(report.bird_beats(dict(beats=True, beat=three))) == ["member 1", "member 2", "member 3"]
          and sorted(report.bird_beats(dict(beats=True, beat=dict(three, faint=dict(one, comes_back=False, amplitude=0.2))))) == ["member 1", "member 2", "member 3"],
          "the beats `run` reads the shake for are those that would name a bird")
    mixed = report.Case("t", "/tmp/x.mp4")
    report.Found("flicker", {"finding": "members"}, fields=dict(beats=True, beat=three, finding="members")).into(mixed)
    check(mixed.conclusion()[1].startswith("A flock of birds is the leading explanation. 2 of its 3 members"),
          "of a flock, a member the shake may make is not counted", mixed.conclusion()[1][:90])
    # the floor (2026-10-24; set from a null 2026-11-07, docs/method.md section 43): a beat that comes back at a wingbeat's
    # rate names a bird only at BIRD_FLOOR of the brightness or more, the share fewer than BIRD_FLOOR_RATE of the Svanstrom
    # set's known aircraft, drones and helicopters reach; a case from before, with no amplitude, is judged as it was
    faint = beating(comes_back=True, amplitude=0.05)
    label, head = faint.conclusion()
    check(label != report.BIRD and "bird is the leading" not in head and "beats 7.1 times a second" in head and "by only 5.0 %" in head
          and "too faint to name a bird" in head and "can beat that strongly too" in head
          and f"About 1 in 100 of them reach {100 * report.BIRD_FLOOR:g} %" in head,
          "a beat that comes back at a wingbeat's rate but by only 5 % names no bird, and the headline says why: the rate the "
          "floor was set at, on known aircraft, drones and helicopters", head[:240])
    check(beating(comes_back=True, amplitude=report.BIRD_FLOOR + 0.005).conclusion()[0] == report.BIRD
          and beating(comes_back=True, amplitude=report.BIRD_FLOOR - 0.005).conclusion()[0] != report.BIRD
          and beating(comes_back=True, amplitude=None).conclusion()[0] == report.BIRD,
          "just over the floor it names a bird, just under it does not, and a case from before the floor, with no amplitude, does")
    check(0.05 < report.BIRD_FLOOR < 0.2 and report.BIRD_FLOOR_RATE == 0.01 and report.floor_said() == "1 in 100",
          "the floor and the rate it was set at, said in words", f"{report.BIRD_FLOOR}, {report.BIRD_FLOOR_RATE}")
    soft = {f"member {i}": dict(one, hz=hz, comes_back=True, amplitude=0.04) for i, hz in enumerate((7.8, 7.4, 7.1), 1)}
    quiet = report.Case("t", "/tmp/x.mp4")
    report.Found("flicker", {"finding": "members over the same frames beat at different frequencies"},
                 fields=dict(beats=True, beat=soft, finding="members over the same frames beat at different frequencies")).into(quiet)
    check(quiet.conclusion()[0] != report.BIRD and "flock" not in quiet.conclusion()[1],
          "members that each beat by 4 % make no flock", quiet.conclusion()[1][:120])
    # a rotor's look (flicker's item 14, 2026-10-25): said beside the headline, and the label left as it was
    rot = beating(comes_back=True, amplitude=0.12, rotor=dict(coherence=0.81, background="background +25,+0", offset_px=1.2,
                                                                marked=["background"]))
    line = rot.bottom_line()
    check(rot.conclusion()[0] == report.BIRD and "Its beat reaches the background beside it in step" in line
          and "as a helicopter's rotor does" in line and "not a test" in line,
          "a beat that reaches the background beside it in step is said to look like a rotor's, and the bird is still named",
          line[-220:])
    off = beating(comes_back=True, amplitude=0.12, rotor=dict(coherence=0.3, background="background +0,+25", offset_px=4.4,
                                                                marked=["off its middle"]))
    check("sits 4.4 pixels off its middle" in off.bottom_line() and "rotor" not in beating(comes_back=True, amplitude=0.12,
          rotor=dict(coherence=0.3, background="background +0,+25", offset_px=1.0, marked=[])).bottom_line(),
          "the light that beats sitting off its middle is said too; a beat with neither says nothing of a rotor")
    three = {f"member {i}": dict(one, hz=hz, comes_back=back) for i, (hz, back) in enumerate(((7.8, True), (7.4, False), (7.1, True)), 1)}
    group = report.Case("t", "/tmp/x.mp4")
    report.Found("flicker", {"finding": "members over the same frames beat at different frequencies"},
                 fields=dict(beats=True, beat=three, finding="members over the same frames beat at different frequencies")).into(group)
    label, head = group.conclusion()
    check(label == report.BIRD and head.startswith("A flock of birds is the leading explanation. 2 of its 3 members each beat 7.1–7.8 times a second"),
          "of a group, only the members whose beats come back make the flock", head[:100])
    d = report.Case("t", "/tmp/x.mp4")
    report.Found("flicker", {}, fields=dict(beats=False, beat={}, finding="no beat reaches 3 times what the background beside it does"),
                 no_power=[("flicker", "no beat reaches 3 times what the background beside it does")]).into(d)
    rows = {r[0]: (r[2], r[3]) for r in d.summary()}
    check(rows.get("brightness beat", ("x",))[0] is None and "no beat reaches" in rows["brightness beat"][1] and "beats at" not in d.bottom_line(),
          "with none found, the row says why and the bottom line says nothing of it", str(rows.get("brightness beat"))[:100])


def test_a_speed_on_the_screen_is_no_physical_conclusion_whatever_is_beside_it():
    """Jacob, 2026-10-21, exercise 2 (PR149): before the ship was given, the report said "Tentative conclusion" with
    604 pixels a second and nothing else conclusive. A second piece of the headline -- "something moves with it" --
    had taken it past the rule, which looked for the pixel rate alone; integrity's "it behaves like imagery from this
    sensor chain" did the same to PR113, PR144 and PR43's reference cases. With a pixel rate and no m/s, and no bird,
    the label is "No physical conclusion" whatever else is said; the rest is still said."""
    print("\nreport: a speed on the screen is no physical conclusion, whatever is beside it")
    from mcdonald.stages import SHEET_PROVISIONAL
    one = dict(hz=7.1, double_hz=None, first=300, last=359, amplitude=0.08, stands=60.0, resolution_hz=0.5)

    def case(*beside, **kin):
        c = report.Case("t", "/tmp/x.mp4")
        c.notes.append(SHEET_PROVISIONAL)
        report.Found("kinematics", {"v_px": "604 px/s"}, fields=dict(v_px_per_s=604.0, **kin)).into(c)
        if "companion" in beside or "pendulum" in beside:
            report.Found("tether", {"companion": "yes"}, fields=dict(companion=True, swing=dict(swings="pendulum" in beside))).into(c)
        if "imagery" in beside:
            report.Found("integrity", {"object_verdicts": {"ela": "PASS", "noise": "PASS"}}).into(c)
        if "flagged" in beside:
            report.Found("integrity", {"object_verdicts": {"ela": "FLAG", "noise": "PASS"}}).into(c)
        for name, b in (("stretch", dict(one, comes_back=False)), ("slow", dict(one, hz=1.2)), ("bird", one)):
            if name in beside:
                report.Found("flicker", {"finding": "it beats"}, fields=dict(beats=True, beat={"object": b}, finding="it beats")).into(c)
        return c.conclusion()
    for beside, said in ((("pendulum",), "A feature moves with it, swinging like a pendulum"),
                         (("imagery",), "behaves like the rest of the camera's picture"),
                         (("flagged",), "1 integrity check flags it as possibly added to the video: ela"),
                         (("stretch",), "in one stretch, frames 300–359"),
                         (("slow",), "beats 1.2 times a second, a rhythm of its own"),
                         (("companion", "imagery"), "behaves like the rest of the camera's picture")):
        label, head = case(*beside)
        check(label == "No physical conclusion" and "about 604 pixels a second" in head and said in head,
              f"pixels a second and {' and '.join(beside)}: no physical conclusion, and the rest still said", f"{label}: {head[:110]}")
    label, head = case("companion", scale_bar_m_per_s=115.0)
    check(label == report.SUBSONIC and "at most about 115 m/s across the line of sight" in head,
          "with a thing of known size it is subsonic motion, the speed under the speed of sound (the exercise's second report)",
          f"{label}: {head[:110]}")
    check(case("companion", "bird")[0] == report.BIRD and case()[0] == "No physical conclusion",
          "a bird is named with pixels a second, as before; pixels a second alone is no physical conclusion, as before")


def test_a_field_of_view_without_a_range_is_indeterminate():
    """Jacob, 2026-10-22, exercise 3 (PR113): "When I enter the FOV, I'd like this to change to 'Indeterminite, range
    needed' and then the text below should list the different ranges that correspond to a Bird, Balloon, and Fighter
    Jet. This gives a sense of what is learned by obtaining FOV". A scale (a field of view, or angle marks) and no
    distance: the turn rate and the size in the picture, then where each would be (`figures.BIRDS`, `OBJECTS`) and its
    speed across the line of sight there, at least. A point no wider than the blur puts each at least that far; with no
    size in the picture, the speed at 100 m and 1 km. A bird is named first; a distance or a ruler takes it past."""
    print("\nreport: a field of view without a range is indeterminate, with a bird, a balloon and a jet placed")
    one = dict(hz=7.1, double_hz=None, first=300, last=359, amplitude=0.08, stands=60.0, resolution_hz=0.5)

    def case(p=21.0, resolved=None, bird=False, **kin):
        c = report.Case("t", "/tmp/x.mp4")
        c.add("track", {"frames": 4}, fields=dict(frames=4, **({"object_size_px": p} if p else {})))
        report.Found("scale", {"k": "1884 px/rad"}, fields=dict(k_px_per_rad=1884.0, fov_deg=54.0)).into(c)
        report.Found("kinematics", {"v_px": "4269 px/s"}, fields=dict(
            v_px_per_s=4269.0, omega_rad_per_s=4269.0 / 1884.0, resolution=None if resolved is None else dict(resolved=resolved),
            **kin)).into(c)
        if bird:
            report.Found("flicker", {"finding": "it beats"}, fields=dict(beats=True, beat={"object": one}, finding="it beats")).into(c)
        return c
    c = case()
    label, head = c.conclusion()
    check(label == report.INDETERMINATE and label == "Indeterminate, range needed"
          and head == ("The object crossed the view at about 130° a second. It is 21 pixels across (0.64°). What it is depends on "
                       "how far away it is. As a bird (0.2–2 m), it would be 18–180 m away and moving at least 41–410 m/s across the "
                       "line of sight. As a party balloon or a small drone (0.3–1 m), it would be 27–90 m away and moving at least "
                       "61–200 m/s. As a weather balloon (2 m), it would be 180 m away and moving at least 410 m/s. As a balloon "
                       "cluster (2–5 m), it would be 180–450 m away and moving at least 410–1,000 m/s. As a tethered aerostat (a "
                       "moored balloon or blimp, 5–20 m), it would be 450 m–1.8 km away and moving at least 1,000–4,100 m/s. As a "
                       "fighter jet (17 m), it would be 1.5 km away and moving at least 3,500 m/s.")
          and "it would move at least 2.27 × R meters a second across the line of sight, as the camera held it" in c.bottom_line()
          and "It would be 21/1884 × R meters across" in c.bottom_line(),
          "PR113 at 54 degrees: indeterminate, a range needed, and where a bird, a balloon and a jet would be", head[:120])
    check(c.in_short() == "The object crossed the view at about 130° a second.",
          "the window's card says of it only how fast it crossed the view: where each kind would be is the full report's", c.in_short())
    label, head = case(resolved=False).conclusion()
    check("It is no wider than a point here, 21 pixels (0.64°)." in head and "at least 18–180 m away" in head
          and "As a fighter jet (17 m), it would be at least 1.5 km away" in head, "a point no wider than the blur: each at least that far",
          head[:120])
    label, head = case(p=None).conclusion()
    check(label == report.INDETERMINATE and "At 100 m away that is at least 230 m/s across the line of sight, and at 1 km 2,300 m/s" in head,
          "no size in the picture: the speed at 100 m and at 1 km", head[:120])
    check(case(bird=True).conclusion()[0] == report.BIRD and "As a weather balloon" in case(bird=True).conclusion()[1]
          and case(scale_bar_m_per_s=115.0).conclusion()[0] == report.SUBSONIC
          and case(range_m=3000.0, relative_speed_m_per_s=6798.0, lower_bound_m_per_s=6798.0).conclusion()[0] == report.SUPERSONIC,
          "a bird is named first; a ruler or a distance takes it past")


def test_a_rate_over_a_picture_that_held_still_is_the_cameras_hold():
    """Clip W (2026-11-01, `analysis/methods/mcdonald_phone_video_scope.md` WP3): the phone followed the object over a
    sky with nothing to read, so the layers step read the scene as held still on screen in 77 % of its pairs and said,
    under Measurements, that a background rate there is an upper limit and not a measurement. The first line went on
    to say "the object moved about 0° a second in the image" (6 px/s at 4102 px/rad is 0.09°) and the bottom line "The
    object moves 30 px/s against the striated layer", while it moved 98 px/s against the clouds. The step's no-power
    must reach the first line: the rate is the rate as the camera held it, its motion against the background is not
    measured, no speed across the line of sight is built on it, and a rate under a degree is given to its figures.
    A case whose layers step did not say so reads as before."""
    print("\nreport: a rate read over a picture that held still on screen is the camera's hold, not the object's motion")
    still = ("layers", "the scene is held still on screen even over 30 frames in 77% of pairs: a background rate there is an "
                       "upper limit, not a measurement (a pattern on the sensor can hold it at zero)")

    def case(held_still=True, scale=True):
        c = report.Case("t", "/tmp/x.mp4")
        c.clip = dict(width=1080, height=1920, fps=30.0)
        c.add("track", {"frames": 507}, fields=dict(frames=507, first=1, last=749, object_size_px=21.0))
        if scale:
            report.Found("scale", {"k": "4102 px/rad"}, fields=dict(k_px_per_rad=4102.0, fov_deg=15.0)).into(c)
        report.Found("kinematics", {"v_px": "6 px/s"}, fields=dict(v_px_per_s=6.49, omega_rad_per_s=6.49 / 4102.0 if scale else None)).into(c)
        report.Found("layers", {"object against the striated": "median 30 px/s"},
                     fields=dict(tracked=True, names={"striated": "striated"}, px_per_s={"all": dict(median=30.0), "striated": dict(median=30.0)},
                                 held_still=dict(over_frames=5, share_of_pairs=0.82, again_over_frames=30, still_again_share=0.77)),
                     no_power=[still] if held_still else []).into(c)
        return c
    c = case()
    label, head = c.conclusion()
    bottom = c.bottom_line()
    check(label == report.INDETERMINATE
          and head.startswith("The object crossed the view at about 0.091° a second, as the camera held it. No motion of the background "
                              "behind it was found, so its motion against the background is not measured. It is 21 pixels across (0.29°). "
                              "What it is depends on how far away it is. As a bird (0.2–2 m), it would be 39–390 m away. As a party "
                              "balloon or a small drone (0.3–1 m), it would be 59–200 m away. As a weather balloon (2 m), it would be "
                              "390 m away. As a balloon cluster (2–5 m), it would be 390–980 m away. As a tethered aerostat (a moored "
                              "balloon or blimp, 5–20 m), it would be 980 m–3.9 km away. As a fighter jet (17 m), it would be 3.3 km away")
          and "moving at least" not in head and "0° a second" not in head,
          "with a scale: the rate as the camera held it, to its figures, no speed built on it, and where each thing would be", head[:150])
    check("The object moves about 30 pixels a second in the picture, its typical speed over each second of the track. The picture "
          "behind the object held still on screen while it was tracked. So this is its motion as the camera held it, not against the "
          "background, which is not measured." in bottom and "Against the" not in bottom
          and "relative to where the camera pointed" in bottom and "this is no floor on its speed" in bottom
          and "move at least" not in bottom,
          "and the bottom line says whose motion the layers' rate is, and builds no floor on it", bottom[:200])
    label, head = case(scale=False).conclusion()
    check(label == "No physical conclusion"
          and head == ("The object moved about 30 pixels a second in the picture, as the camera held it. No motion of the background "
                       "behind it was found, so its motion against the background is not measured. Its real speed and size cannot "
                       "be found from this video alone."),
          "without a scale: pixels a second as the camera held it, and why that is not its motion against the background (since "
          "0.6.0 in words that say what was found, not that the picture held still: method section 129)", head[:150])
    label, head = case(held_still=False).conclusion()
    before = case(held_still=False)
    check(head.startswith("The object crossed the view at about 0.091° a second. It is 21 pixels across (0.29°). What it is depends on how far "
                          "away it is. As a bird (0.2–2 m), it would be 39–390 m away and moving at least")
          and before.rate() == (30.0, "against the background")
          and "it would move at least 0.0073 × R meters a second across the line of sight, as the camera held it" in before.bottom_line(),
          "a layers step that read the background keeps the rate against it, the speeds and the floor, as before", head[:120])
    check(report._deg(math.radians(130)) == "130°" and report._deg(math.radians(1.0)) == "1°" and report._deg(math.radians(0.5)) == "0.5°"
          and report._deg(math.radians(0.0834)) == "0.083°",
          "degrees a second: whole from 1° up, two figures under it")


def test_a_background_that_moved_under_the_sensors_pattern_did_not_hold_still():
    """PR058 and the reference cases (2026-11-13, IDEAS.md GL4): the layers step's no-power -- the templates found no
    motion in over half the frame pairs -- was worded "the scene is held still on screen", and the first line, the bottom
    line and the checklist said the picture behind the object held still. Where the step's blocks of frames read the
    background moving under a pattern fixed on the sensor (method section 41), that is not what the pixels show: on PR41
    13 of 13 blocks read the sea crossing the picture at 25-31 pixels a frame. The rule is `layers.scene_state`'s: half
    the blocks asked or more, and two or more unless one was all there was. The rate against the background is still
    not measured, so the rate stays "as the camera held it" and nothing is built on it; the words say the background
    moved, the camera's row answers Yes and the row of the object's motion Can't tell. A case file written before this,
    with the old no-power beside its block reading, says so too; one with no block reading reads as before."""
    print("\nreport: a background that moved under the sensor's pattern did not hold still")
    from mcdonald import breaks, layers, stages
    old = ("layers", "the scene is held still on screen even over 30 frames in 98% of pairs: a background rate there is an "
                     "upper limit, not a measurement (a pattern on the sensor can hold it at zero)")
    new = ("layers", "the templates found no motion of the scene even over 30 frames in 98% of pairs, but the scene moved under a pattern "
                     "fixed on the sensor: whole blocks of frames read it at about 27 px a frame on 13 of 13 blocks (method 41). A background "
                     "rate from the pairs is the pattern's, not the scene's, so the object's rate against the background is not measured")

    def fields(read=13, blocks=13, still=0.976):
        sc = dict(blocks=blocks, read=read, speed_px_frame=dict(median=26.8, min=24.7, max=31.3) if read else None,
                  velocity_px_frame=[-26.4, -4.9] if read else None, block_frames=60)
        return dict(tracked=True, names={"striated": "striated"}, px_per_s={"all": dict(median=27.4)},
                    over_track={"all": dict(median=27.4, windows=20, read_share=0.98)},
                    held_still=dict(over_frames=5, share_of_pairs=0.976, again_over_frames=30, still_again_share=still, unmoved_share=0.0),
                    scene=sc if blocks else None)

    def case(npw=new, scale=False, **kw):
        c = report.Case("t", "/tmp/x.mp4")
        c.clip = dict(width=1280, height=720, fps=30.0)
        c.add("track", {"frames": 600}, fields=dict(frames=600, first=1, last=600, object_size_px=9.0))
        if scale:
            report.Found("scale", {"k": "4102 px/rad"}, fields=dict(k_px_per_rad=4102.0, fov_deg=15.0)).into(c)
        report.Found("kinematics", {"v_px": "27 px/s"}, fields=dict(v_px_per_s=27.4, omega_rad_per_s=27.4 / 4102.0 if scale else None)).into(c)
        report.Found("layers", {}, fields=fields(**kw), no_power=[npw]).into(c)
        return c
    st = layers.scene_state(fields(), 30.0)
    check(st["state"] == "under" and st["read"] == 13 and abs(st["px_per_s"] - 804.0) < 1e-9 and layers.scene_state(fields())["px_per_s"] is None,
          "the state every reader takes: the pairs found no motion, the blocks read the scene moving, about 804 pixels a second", str(st))
    pairs = ((1, 1), (1, 2), (2, 2), (1, 3), (2, 3), (2, 16), (2, 17), (3, 17), (5, 19), (3, 49), (4, 49), (0, 4), (0, 0))
    states = {rb: layers.scene_state(fields(read=rb[0], blocks=rb[1]))["state"] for rb in pairs}
    check(states == {(1, 1): "under", (1, 2): "held", (2, 2): "under", (1, 3): "held", (2, 3): "under", (2, 16): "under", (2, 17): "held",
                     (3, 17): "under", (5, 19): "under", (3, 49): "held", (4, 49): "under", (0, 4): "held", (0, 0): "held"}
          and [layers.blocks_needed(n) for n in (1, 2, 16, 17, 48, 49)] == [1, 2, 2, 3, 3, 4],
          "the rule is a count: more blocks read than a clip with no moving scene gives one time in a hundred, at the block gate's own "
          "false-read bound (one of one, two of 2 to 16, three of 17 to 48, ...); else held, as before", str(states))
    most = {(r, b, s_): layers.scene_state(fields(read=r, blocks=b, still=s_))["most"] for r, b, s_ in ((13, 13, 0.976), (3, 4, 1.0), (5, 19, 0.976), (3, 3, 0.517))}
    check(most == {(13, 13, 0.976): True, (3, 4, 1.0): True, (5, 19, 0.976): False, (3, 3, 0.517): False},
          "and the blocks read stand for most of the track where half of those asked were read and the templates were left still on nine "
          "pairs in ten; else for part of it", str(most))
    check(layers.scene_state(fields(still=0.3))["state"] == "read" and layers.scene_state(dict(held_still=None)) is None
          and layers.scene_state(None) is None,
          "a scene the templates followed is read, whatever the blocks; a stage with no pairs has no state")
    for which, npw in (("as the step words it now", new), ("in a case file from before, the old no-power beside its block reading", old)):
        c = case(npw)
        label, head = c.conclusion()
        check(c.behind_held_still() and abs(c.moved_under()["px_per_s"] - 804.0) < 1e-9 and c.rate() == (27.4, c.AS_HELD)
              and head == ("The object moved about 27 pixels a second in the picture, as the camera held it. The background behind it moved "
                           "across the picture at about 804 pixels a second. A pattern fixed on the camera's sensor hid that motion from the "
                           "match between frames, so the object's motion against the background is not measured. Its real speed and size "
                           "cannot be found from this video alone.")
              and "held still" not in head,
              f"the first line, {which}: the rate as the camera held it, and a background that moved", head[:140])
        bottom = c.bottom_line()
        check("The background behind the object moved across the picture at about 804 pixels a second while it was tracked. That speed was read "
              "from whole blocks of 60 frames. It comes from 13 of the 13 blocks where the match between single frames found no motion. A pattern "
              "fixed on the camera's sensor held that match at no motion in 98% of the frame pairs. So the object's motion against the background "
              "is not measured. The speed above is its motion as the camera held it." in bottom
              and "held still" not in bottom and "empty sky" not in bottom and "Against the" not in bottom,
              "the bottom line says the same, and no longer that the picture held still", bottom[:160])
        rows = {r["key"]: r for r in c.checklist()}
        check(rows["camera"]["answer"] == report.YES and rows["camera"]["said"] == "the background moved across the picture at about 804 pixels a "
              "second, read from whole blocks of frames under a pattern fixed on the camera's sensor"
              and rows["moves"]["answer"] == report.CANT and rows["moves"]["said"] == "it moves about 27 pixels a second across the picture, but so "
              "did the background, and its rate against the background was not measured",
              "the checklist: the camera moved (Yes), and the object's motion against the background is Can't tell",
              f"{rows['camera']['answer']}; {rows['moves']['answer']}")
    head = case(scale=True).conclusion()[1]
    bottom = case(scale=True).bottom_line()
    check(head.startswith("The object crossed the view at about 0.38° a second, as the camera held it. The background behind it moved across the "
                          "picture at about 804 pixels a second.") and "moving at least" not in head and "held still" not in head
          and "The background moved behind it and could not be followed from frame to frame, so its motion against the background is not "
              "measured, and this is no floor on its speed." in bottom and "held a still picture" not in bottom,
          "with a scale: no speed is built on a rate as the camera held it, and the words do not say the picture held still", head[:120])
    c = case(still=0.517, read=3, blocks=3)              # PR44: a pan of six seconds in a track of fourteen
    rows = {r["key"]: r for r in c.checklist()}
    check("The background behind it moved across the picture for at least part of the track, at about 804 pixels a second where it was read. "
          "A pattern" in c.conclusion()[1]
          and "The background behind the object moved across the picture for at least part of the track, at about 804 pixels a second where it "
              "was read. That speed was read from whole blocks of 60 frames. It comes from 3 of the 3 blocks" in c.bottom_line()
          and "at no motion in 52% of the frame pairs." in c.bottom_line() and rows["camera"]["answer"] == report.YES
          and rows["camera"]["said"] == "the background moved across the picture for at least part of the track: 3 of 3 blocks of frames read it "
                                        "at about 804 pixels a second, under a pattern fixed on the camera's sensor",
          "where the blocks read stand for part of the track (a pan in a track otherwise followed pair by pair; a few blocks of many), the "
          "words say part", rows["camera"]["said"][:110])
    c = case(old, read=1, blocks=3)
    rows = {r["key"]: r for r in c.checklist()}
    check(c.moved_under() is None and "No motion of the background behind it was found" in c.conclusion()[1] and rows["camera"]["answer"] == report.CANT
          and rows["moves"]["answer"] == report.CANT
          and rows["moves"]["said"] == "about 27 pixels a second across the picture, but the picture behind it held still on screen, so its "
                                       "motion against the background is not measured",
          "one block of three is not the scene: the picture held still on screen, as before (and since 2026-11-22, decision 8, "
          "the object's motion Can't tell in the camera row's words, where it was Yes, 'which held still')")
    c = case(old, blocks=0)
    check(c.moved_under() is None and "No motion of the background behind it was found" in c.conclusion()[1]
          and "nothing here can tell the two apart. A background that crosses the picture faster than the search can follow looks the same too."
          in c.bottom_line(),
          "and a case with no block reading reads as before -- with one sentence more under it: a background too fast for the search "
          "is found no more than a still one (PR051's 4X hold, where the data bar has the ground crossing at over 200 pixels a picture)")
    track = {n: (100.0 + 0.9 * n, 200.0 + 0.1 * n) for n in range(1, 301)}
    h = stages.kinematics(track, 30.0, 1280, "t", size_px=12.0, layers=fields())
    check(h.fields["platform"]["moving"] is True and "about 27 px a frame by whole blocks of frames (13 of 13" in h.fields["platform"]["why"]
          and "not the object's own here" in dict(h.no_power)["body lengths"],
          "the speed in body lengths: the background moved, so the camera turned or moved, and the row is no power", h.fields["platform"]["why"][:90])
    r = breaks.against_scene(dict(frame=121, t_s=4.0), [], [], [], [], None, None, 30.0, held_share=0.976, under=st)
    check(not r["power"] and "held still" not in r["why"] and "under a pattern fixed on the sensor" in r["why"],
          "the event study has no frame-by-frame scene there either, and says why without calling it still", r["why"][:110])


def test_a_field_of_view_and_a_range_give_the_least_speed():
    """Jacob, 2026-10-22: "it is worth thinking about how the headline conclusion should change if both FOV and range are
    provided", and of the proposal, "those look good to me". A field of view and a distance give omega R, the speed
    across the line of sight -- the least the speed as the camera held it can be, which the headline had called the
    speed. Past the speed of sound: "Supersonic motion" whatever the angle. Under it with no angle: "Indeterminate, angle
    needed". With an angle (theta, or a range rate): the speed itself, "Subsonic motion" or "Supersonic motion". The
    sentence gives its size at that distance and the kind it is near in size. Held in view by the camera: no speed."""
    print("\nreport: a field of view and a range give the least speed, and the label follows it")
    import math as m

    def case(R, theta=None, held=False, omega=4269.0 / 1884.0):
        c = report.Case("t", "/tmp/x.mp4")
        c.add("track", {"frames": 4}, fields=dict(frames=4, object_size_px=21.0))
        report.Found("scale", {"k": "1884 px/rad"}, fields=dict(k_px_per_rad=1884.0, fov_deg=54.0)).into(c)
        full = omega * R / m.sin(m.radians(90.0 if theta is None else theta))
        report.Found("kinematics", {"v_px": "4269 px/s"}, fields=dict(
            v_px_per_s=4269.0, omega_rad_per_s=omega, range_m=R, theta_deg=theta, relative_speed_m_per_s=full,
            lower_bound_m_per_s=omega * R, fit=dict(held=held))).into(c)
        return c
    c = case(3000.0)
    label, head = c.conclusion()
    check(label == report.SUPERSONIC and head == ("At the given distance of 3 km, it is about 33 m across, about a fighter jet's "
                                                 "size. It moves at least 6,800 m/s across the line of sight as the camera held "
                                                 "it (Mach 20).")
          and "the least its speed as the camera held it can be" in c.bottom_line()
          and "Two aircraft meeting head-on can pass the speed of sound between them" in c.bottom_line(),
          "PR113 at 54 degrees and 3 km: even the least speed is past the speed of sound -- supersonic, relative", head[:110])
    check(c.in_short() == "At the given 3 km, it moves at least 6,800 m/s across the line of sight (Mach 20)."
          and case(100.0, 60.0).in_short().startswith("At the given 100 m, it moves about ")
          and case(100.0, 60.0).in_short().endswith(" m/s as the camera held it (Mach 0.76).")
          and case(100.0, held=True).in_short() == "At the given 100 m, it is about 1.1 m across.",
          "the window's card: the least speed at the distance given; with an angle the speed itself; held in view, its size there",
          f"{c.in_short()} | {case(100.0, 60.0).in_short()} | {case(100.0, held=True).in_short()}")
    label, head = case(100.0).conclusion()
    check(label == report.ANGLE_NEEDED and label == "Indeterminate, angle needed" and "about 1.1 m across, about a bird's or a "
          "party balloon's or a small drone's or a weather balloon's size. It moves at least 230 m/s across the line of sight" in head
          and "(Mach 0.66)" in head
          and "head-on" not in case(100.0).bottom_line(),
          "at 100 m the least speed is under it, and with no angle nothing settles it: an angle is needed", f"{label}: {head[:110]}")
    for theta, want in ((60.0, report.SUBSONIC), (30.0, report.SUPERSONIC)):
        label, head = case(100.0, theta).conclusion()
        check(label == want and f"moving at {theta:.0f}° to the line of sight" in head and "as the camera held it" in head
              and "at least" not in head, f"with an angle of {theta:.0f} degrees the speed itself: {want}", f"{label}: {head[:120]}")
    label, head = case(100.0, held=True).conclusion()
    check(label == "Conclusion" and head.endswith("The camera kept it in view, so its speed is not measured here.")
          and "m/s" not in head, "held in view by the camera: its size at that distance, and no speed", head[-90:])
    hand = report.Case("t", "/tmp/x.mp4")                   # put together by hand, with only a speed: as before
    report.Found("kinematics", {"speed_m_s": "250 m/s"}).into(hand)
    check(hand.conclusion() == ("Conclusion", "The object moved about 250 m/s as the camera held it, with the given "
                                              "range and scale."), "a case with only a speed is read as before", hand.conclusion()[1])
    check(hand.in_short() == hand.conclusion()[1], "and its one sentence is the card's too", hand.in_short())


def test_something_that_only_moves_with_it_is_not_in_the_headline():
    """Jacob, 2026-10-22, exercise 2 (PR149): its headline ended "something moves with it" -- a faint dark spot 17
    object sizes behind the object, found at the stage's least strength, on a quarter of single frames -- and he asked:
    "leave it out of the headline, it is confusing". It is said in the bottom line, with how far away and at what
    angle; a companion that swings like a pendulum is a finding (the tether stage's reason to be), and stays."""
    print("\nreport: something that only moves with the object is the bottom line's, not the headline's")
    one = dict(hz=7.1, double_hz=None, first=300, last=359, amplitude=0.08, stands=60.0, resolution_hz=0.5)
    near = dict(sign="dark", r_over_size=16.9, direction_deg=108.9)

    def case(swings, rate=True, bird=False, bar=None):
        c = report.Case("t", "/tmp/x.mp4")
        if rate:
            report.Found("kinematics", {"v_px": "604 px/s"},
                         fields=dict(v_px_per_s=604.0, **({"scale_bar_m_per_s": bar} if bar else {}))).into(c)
        if bird:
            report.Found("flicker", {"finding": "it beats"}, fields=dict(beats=True, beat={"object": one}, finding="it beats")).into(c)
        report.Found("tether", {"companion": "yes"}, fields=dict(companion=near, swing=dict(
            swings=swings, **(dict(period_used_s=1.9, line_length_m=0.9) if swings else {})))).into(c)
        return c.conclusion(), c.bottom_line()
    for name, kw in (("pixels a second", {}), ("a ship for a ruler", dict(bar=115.0)), ("a bird", dict(bird=True))):
        (label, head), line = case(False, **kw)
        check("moves with it" not in head and "A dark feature moves with it, 16.9 object widths away and +109° from "
              "straight down. It holds a steady angle, so there is no swing and no length to read." in line,
              f"{name}: not in the headline, and the bottom line says where it is", f"{label}: {head[-80:]}")
    (label, head), line = case(True)
    check(head.endswith(" A feature moves with it, swinging like a pendulum.") and "like a pendulum 0.90 m long" in line,
          "one that swings is in the headline, as a pendulum, and the bottom line has its length", head[-80:])
    (label, head), line = case(False, rate=False)
    check(head == "A feature moves with it." and "A dark feature moves with it" in line,
          "and where it is all there is, it is said, not \"nothing was measured\"", f"{label}: {head}")


def test_the_report_follows_the_tether_stage_of_0_5_2():
    """0.5.2 (tether's four defects, IDEAS.md H1-H4). The released reference reports said "like a pendulum 9.71 m long
    (tentative)" of PR077 object 1 and "2.52 m" of PR135 object 2, both birds, from a follower that had left the
    companion and a period no better than a slow wander shows. The report prints the swing in three places (the
    headline, the paragraph, the checklist's row); each follows the stage: a period the wander null refused is no
    pendulum anywhere, a companion seen on some of the frames says on how many, and "nothing keeps step with it" is
    said of the ring that was searched. A report made before reads as it did."""
    print("\nreport: the tether stage's words after 0.5.2")

    def case(companion=None, swing=None, **more):
        c = report.Case("t", "/tmp/x.mp4")
        report.Found("kinematics", {"v_px": "604 px/s"}, fields=dict(v_px_per_s=604.0)).into(c)
        report.Found("tether", {"finding": "x"}, fields=dict(finding="x", r_max=40.0, companion=companion, swing=swing, **more)).into(c)
        return c
    near = dict(sign="bright", r_over_size=2.8, direction_deg=0.0, followed_on=0.34, followed_jitter_px=0.6)
    refused = dict(swings=False, tentative=False, line_length_m=None, period_refused_s=6.25, period_s=6.4, cycles=1.6,
                   wander=dict(p=0.38, period_s=11.05, power=0.2, cycles=4.3, r1=0.5, bins=54, draws=2000))
    c = case(near, refused)
    (label, head), line = c.conclusion(), c.bottom_line()
    row = {r["key"]: r for r in c.checklist()}["with"]
    check("pendulum" not in head and "pendulum" not in line and "pendulum" not in row["said"],
          "a period the wander null refused is a pendulum nowhere: not in the headline, the paragraph or the checklist", row["said"])
    check("A bright feature moves with it, 2.8 object widths away and +0° from straight down. It shows there on 34% of the frames. "
          "Its angle drifts back and forth, but no more regularly than a slow random drift would. So no swing is claimed, and "
          "there is no length to read." in line, "the paragraph says where it is, on how many frames, and why no swing is read", line[-260:])
    check(row["answer"] == "Yes" and row["said"] == "a bright feature 2.8 object widths away moves with it, with no regular swing",
          "the checklist's row says it moves with it, with no regular swing", row["said"])
    c = case(dict(near, followed_on=1.0), dict(swings=False))
    check("It shows there" not in c.bottom_line() and "It holds a steady angle, so there is no swing and no length to read." in c.bottom_line(),
          "a companion seen on every frame at a steady angle reads as before")
    c = case(None, None, searched_px=[18.2, 540.0])
    row = {r["key"]: r for r in c.checklist()}["with"]
    check(row["answer"] == "No" and row["said"] == "nothing between 18 and 540 pixels from it keeps step with it; closer in was not searched",
          "nothing tied is said of the ring that was searched, in pixels (PR28's stem starts at the object, inside it)", row["said"])
    row = {r["key"]: r for r in case(None, None).checklist()}["with"]
    check(row["said"] == "nothing within 40 object widths keeps step with it", "a report made before 0.5.2 reads as it did", row["said"])


def test_the_report_says_whether_something_hangs_under_it():
    """IDEAS.md H5 (session 23, 2026-11-13): the tether stage's first outcome, "does something hang under the object?",
    in the paragraph and in the checklist's row. It is a claim about the picture, so the words say "straight down the
    picture" and that the camera's tilt is not given; they say how often a line at a random angle lies as near, and
    that a separate object keeping its place under this one would lie the same way. Nothing of it is in the headline
    (Jacob, 2026-10-22: what only moves with the object is the bottom line's). A report made before reads as it did."""
    print("\nreport: does something hang under it?")

    def case(companion=None, swing=None, **more):
        c = report.Case("t", "/tmp/x.mp4")
        report.Found("kinematics", {"v_px": "604 px/s"}, fields=dict(v_px_per_s=604.0)).into(c)
        report.Found("tether", {"finding": "x"}, fields=dict(finding="x", r_max=40.0, companion=companion, swing=swing,
                                                           searched_px=[18.2, 540.0], **more)).into(c)
        return c
    near = dict(sign="bright", r_over_size=2.8, direction_deg=0.0, followed_on=0.46, followed_jitter_px=0.4)
    steady = dict(swings=False)
    line = dict(frames=497, off_vertical_deg=1.4, above=False, chance=1.4 / 90, spread_deg=3.0, within=1.0,
                scene=dict(roll_deg=0.8, scale=1.01, read_on=1.0))
    hang = lambda outcome, of="companion", ln=line, cannot=None: dict(outcome=outcome, of=of, line=ln, cannot=cannot)
    c = case(near, steady, hang=hang("hangs"))
    (label, head), para = c.conclusion(), c.bottom_line()
    row = {r["key"]: r for r in c.checklist()}["with"]
    said = ("A bright feature moves with it, 2.8 object widths away and +0° from straight down. It shows there on 46% of the frames. "
            "It holds a steady angle, so there is no swing and no length to read. It stays on a line under the object, about 1° from "
            "straight down the picture. Two things joined by a hanging line would lie that way. So would two separate objects, one "
            "keeping its place under the other. A line at a random angle lies that close to straight up and down the picture fewer "
            "than one time in 50. Straight down the picture need not be straight down in the world: this video does not give the "
            "camera's tilt.")
    check(said in para, "hangs: the paragraph says the line, what would lie that way, how often chance does, and that the picture's "
                        "down is not the world's", para[para.find("A bright feature"):][:520])
    check("hanging" not in head and "line under" not in head, "and nothing of it is in the headline", head)
    check(row["answer"] == "Yes" and row["said"] == "a bright feature 2.8 object widths away hangs on a line under it, about 1° from "
                                                   "straight down the picture, at a steady angle (no swing)",
          "the checklist's row says it hangs on a line under it", row["said"])
    over = dict(line, off_vertical_deg=13.3, above=True, chance=13.3 / 90, scene=dict(roll_deg=3.4, scale=1.0, read_on=1.0))
    c = case(dict(near, direction_deg=-167.0, followed_on=1.0), steady, hang=hang("hangs", ln=over))
    para = c.bottom_line()
    check("It stays on a line over the object, about 13° from straight up the picture." in para
          and "one keeping its place over the other. A line at a random angle lies that close to straight up and down the picture about "
              "one time in 6. The picture itself turned by about 3° meanwhile. Straight down the picture need not be" in para,
          "the track on the lower end of a pair 13° off: over the object, one time in 6, and the picture's own turn",
          para[para.find("It stays"):][:420])
    c = case(near, steady, hang=hang("beside it", ln=dict(line, off_vertical_deg=47.7, chance=0.53)))
    row = {r["key"]: r for r in c.checklist()}["with"]
    check("The line from the object to it lies about 48° from straight down the picture. So it is beside the object, not hanging "
          "under it." in c.bottom_line() and row["said"] == "a bright feature 2.8 object widths away moves with it, beside it and not "
                                                            "under it, at a steady angle (no swing)",
          "beside it: said in the paragraph and in the row", row["said"])
    stem = dict(line, off_vertical_deg=0.9, chance=0.01)
    c = case(None, None, hang=hang("hangs", of="line at the object", ln=stem), at_object=dict(strength=17.0, mirror=0.08, seen_on=0.89, beside_on=0.0))
    row = {r["key"]: r for r in c.checklist()}["with"]
    check("A line starts at the object and points down the picture, under 1° from straight down. It shows on 89% of the frames, on that "
          "side of the object only. Two things joined by a hanging line would lie that way." in c.bottom_line()
          and row["answer"] == "Yes" and row["said"] == "a line starts at the object and points down the picture, under 1° from straight "
                                                         "down: something hangs under it",
          "a line that starts at the object (PR28's stem): said in the paragraph, and the row is a yes", row["said"])
    c = case(None, None, hang=hang("nothing tied", of=None, ln=None), at_object=dict(strength=2.0, mirror=0.4, seen_on=0.0, beside_on=0.0))
    row = {r["key"]: r for r in c.checklist()}["with"]
    check(row["answer"] == "No" and row["said"] == "nothing between 18 and 540 pixels from it keeps step with it, and no line points "
                                                  "down the picture from the object" and "hanging" not in c.bottom_line(),
          "nothing tied: the row says the ring and the object's own picture, and the paragraph says nothing", row["said"])
    c = case(near, steady, hang=hang("cannot say", ln=dict(frames=12), cannot="few"))
    row = {r["key"]: r for r in c.checklist()}["with"]
    check("Whether anything hangs under the object cannot be said: what moves with it shows on too few frames to read the angle of the "
          "line between them." in c.bottom_line() and row["said"].endswith("; whether it hangs under it cannot be said"),
          "cannot say, too few frames: said, with the row still a yes for what moves with it", row["said"])
    c = case(None, None, hang=hang("cannot say", of=None, ln=None, cannot="roll"), scene=dict(roll_deg=40.2, scale=1.0, read_on=1.0))
    row = {r["key"]: r for r in c.checklist()}["with"]
    check("Whether anything hangs under the object cannot be said: the picture itself turned by about 40° over these frames." in c.bottom_line()
          and row["answer"] == "Can't tell" and "turned by about 40°" in row["said"],
          "cannot say, the picture turned: said, and the row cannot tell", f"{row['answer']}: {row['said']}")
    c = case(None, None, fellow_member=dict(near, member="member 3"), hang=hang("beside it", of="fellow member"))
    check("is member 3 of its group, not something tied to it." in c.bottom_line() and "hanging" not in c.bottom_line(),
          "a fellow member of its group is beside it, and no more is said")
    c = case(near, steady)
    check("It holds a steady angle, so there is no swing and no length to read." in c.bottom_line() and "straight down the picture" not in c.bottom_line()
          and {r["key"]: r for r in c.checklist()}["with"]["said"] == "a bright feature 2.8 object widths away moves with it, at a steady angle (no swing)",
          "a report made before the stage asked reads as it did")


def test_a_thing_of_known_size_under_the_speed_of_sound_is_subsonic_motion():
    """Jacob, 2026-10-22, exercise 2 (PR149): "Knowing the range ratio provides an upper bound on relative velocity (we
    showed this in the JAIS Technical Note). This means for PR149, after the reference length is taken, we can report
    'Subsonic motion' as the headline". A thing of known size gives the speed across the line of sight at its distance,
    and no more where the object is no farther away; under the speed of sound (kinematics.A_SOUND) the label is
    "Subsonic motion", the bound in its sentence and the bottom line. At or over it the bound says nothing of the kind,
    and the label is what it was. A bird is still named first; an unchecked track sheet is still said, in the report's
    note (and the window's banner), as for a bird."""
    print("\nreport: a thing of known size under the speed of sound is subsonic motion")
    from mcdonald.stages import SHEET_PROVISIONAL
    one = dict(hz=7.1, double_hz=None, first=300, last=359, amplitude=0.08, stands=60.0, resolution_hz=0.5)

    def case(bar, looked=False, bird=False, **kin):
        c = report.Case("t", "/tmp/x.mp4")
        if not looked:
            c.notes.append(SHEET_PROVISIONAL)
        report.Found("kinematics", {"v_px": "604 px/s"}, fields=dict(v_px_per_s=604.0, scale_bar_m_per_s=bar, **kin)).into(c)
        if bird:
            report.Found("flicker", {"finding": "it beats"}, fields=dict(beats=True, beat={"object": one}, finding="it beats")).into(c)
        return c
    for looked in (False, True):
        c = case(115.0, looked)
        label, head = c.conclusion()
        check(label == report.SUBSONIC and "If it is no farther away than the reference object of known size, the object moved at "
              "most about 115 m/s across the line of sight as the camera held it. That is under the speed of sound (Mach 0.34)." in head
              and "no more than Mach 0.34, under the speed of sound" in c.bottom_line()
              and "toward or away from the camera is not measured" in c.bottom_line()
              and (f"> {SHEET_PROVISIONAL}" in c.markdown()) is not looked,
              "115 m/s at the ship's distance: subsonic motion, the bound said, " + ("the sheet looked at" if looked else
                                                                                      "and the unchecked sheet still said"),
              f"{label}: {head[:110]}")
    for looked, was in ((False, "Tentative conclusion"), (True, "Conclusion")):
        label, head = case(400.0, looked).conclusion()
        check(label == was and "at most about 400 m/s" in head and "That is Mach 1.17." in head and "under the speed of sound" not in head
              and "upper limit" not in case(400.0, looked).bottom_line(),
              f"400 m/s at the ship's distance bounds nothing under the speed of sound: {was}, as before", f"{label}: {head[:110]}")
    label, head = case(115.0, range_ratio=2.0).conclusion()
    check(label == report.SUBSONIC and "At 2 times the distance of the reference object of known size (as given)" in head
          and "That is under the speed of sound" in head,
          "with a range ratio given, the speed at that ratio, under the speed of sound", head[:110])
    check(case(115.0, bird=True).conclusion()[0] == report.BIRD and case(342.9).conclusion()[0] == report.SUBSONIC
          and case(343.0).conclusion()[0] == "Tentative conclusion",
          "a bird is named first; the line is the speed of sound itself, 343 m/s")
    label, head = case(115.0, relative_speed_m_per_s=500.0).conclusion()
    check(label == "Tentative conclusion" and "500 m/s as the camera held it" in head,
          "a relative speed from the range and the field of view is the headline's, and not a bound", f"{label}: {head[:90]}")


def test_a_spot_size_is_no_size_at_a_given_range():
    """A track file with no size (2026-11-13, IDEAS.md N5): the report turned the tracker's default 9-px spot into metres
    at a given range and compared it with aircraft -- an A320 at 8.0 km was "about 98 m across, larger than a fighter
    jet", its span 34-36 m. The spot is no measurement: no size, no kind and no distance from it. The camera stage's
    length at half its peak, measured on every tracked frame, is (the Galileo Project's aircraft: 1.29 times their size)."""
    print("\nreport: a spot size is no size, at a given range too")
    from mcdonald import kinematics as kin, stages
    track = {n: (100.0 + 3.0 * n, 200.0 + 0.1 * (-1) ** n) for n in range(1, 61)}
    scale = lambda: kin.AngularScale.from_graticule(30.0, 0.0)                         # 1719 px/rad

    def case(size_px=None, length=None, range_m=5000.0):
        c = report.Case("t", "/tmp/x.mp4")
        stages.kinematics(track, 30.0, 1920, "t", scale(), extent_px=9.0, height=1080, range_m=range_m,
                          size_px=size_px).into(c)
        report.Found("scale", {"k": "1719 px/rad"}, fields=dict(k_px_per_rad=scale().k, k_from="a graticule")).into(c)
        report.Found("track", dict(frames=60), fields=dict(object_size_px=9.0, object_size_from="default")).into(c)
        if length:
            report.Found("camera", {}, fields=dict(size_trend=dict(kind="holds", stretches_px=[length - 0.2, length, length + 0.2]))).into(c)
        return c
    spot = case()
    label, head = spot.conclusion()
    rows = {n: (v, how) for n, _, v, how in spot.summary()}
    check(spot.extent() == (9.0, report.SPOT_DEFAULT) and "m across" not in head and rows["object size"][0] is None
          and report.SPOT_NOT_MEASURED in rows["object size"][1] and report.SPOT_NOT_MEASURED in rows["image extent"][1],
          "the spot alone: no size in metres, and the rows say the spot is an assumption", head[:90])
    check("Its size in the picture is not measured" in spot.bottom_line() and "would be 9/" not in spot.bottom_line(),
          "the paragraph says the size is not measured, not what 9 pixels would be", spot.bottom_line()[:80])
    long = case(length=4.0)
    label, head = long.conclusion()
    S = 4.0 * 5000.0 / scale().k
    check(long.extent() == (4.0, report.LENGTH_SIZE) and f"about {report._two(S):g} m across" in head,
          "the camera stage's length gives the size", head[:90])
    given = case(size_px=12.0, length=4.0)
    check(given.extent() == (12.0, "given"), "a size given still comes first")
    near = case(range_m=None)
    check("would be" not in near.at_each_distance() and "not measured" in near.at_each_distance(),
          "no range: no kind of object is placed by the spot either", near.at_each_distance()[:90])
    marked = case()
    marked.stages["track"]["fields"]["object_size_from"] = "the marks"
    check(marked.extent() == (9.0, report.SPOT_SIZE) and "m across" in marked.conclusion()[1],
          "a spot the marks set is what someone said the object is: read as before", marked.conclusion()[1][:90])
    old = case()
    del old.stages["track"]["fields"]["object_size_from"]
    check(old.extent() == (9.0, report.SPOT_SIZE), "a case made before 2026-11-13 does not say: read as before")


def test_a_farthest_range_is_a_limit_through_the_paths_a_range_takes():
    """`--range-max` (2026-10-30, the release of PR051: the ground behind the object is as far as it can be, and the data
    bar says how far that is): where `--range` gives a value it gives a limit. The speed across the line of sight and the
    size are the numbers a range would give, each "at most"; the ledger holds R as bounded, the admissible region stops
    there, and nothing changes unless it is given."""
    print("\nreport: the farthest the object can be, a limit where a range is a value")
    from mcdonald import kinematics as kin, stages
    row = next((k for k in stages.KNOWN if k.name == "range_max_m"), None)
    check(row is not None and row.flag == "--range-max" and "range_max_m" in stages.AFTER,
          "a row of KNOWN, so `run`, `report` and the Measure form all have it, and it can be given afterwards")
    track = {n: (100.0 + 3.0 * n, 200.0 + 0.1 * (-1) ** n) for n in range(1, 61)}      # 90 px/s, a little jitter
    scale = lambda: kin.AngularScale.from_graticule(30.0, 0.0)                         # 30 px/deg, 1719 px/rad

    def case(track=track, bird=False, **kw):
        c = report.Case("t", "/tmp/x.mp4")
        kw.setdefault("size_px", 12.0)                                                 # its width, given: what a size's limit needs
        stages.kinematics(track, 30.0, 1920, "t", scale(), extent_px=12.0, height=1080, **kw).into(c)
        report.Found("scale", {"k": "1719 px/rad"}, fields=dict(k_px_per_rad=scale().k, k_from="a graticule")).into(c)
        if bird:
            one = dict(hz=7.1, double_hz=None, first=1, last=60, amplitude=0.08, stands=60.0, resolution_hz=0.5)
            report.Found("flicker", {"finding": "it beats"}, fields=dict(beats=True, beat={"object": one}, finding="it beats")).into(c)
        return c
    kf = lambda c: c.stages["kinematics"]["fields"]
    given, limit, neither = case(range_m=5000.0), case(range_max=5000.0), case()
    check(kf(limit)["upper_bound_m_per_s"] == kf(given)["lower_bound_m_per_s"] and kf(limit)["range_max_m"] == 5000.0
          and kf(limit)["lower_bound_m_per_s"] is None and kf(limit)["relative_speed_m_per_s"] is None,
          "the limit is the number the range gives, omega R, to the last digit, and it is no speed",
          f"{kf(limit)['upper_bound_m_per_s']:.2f} m/s")
    check(kf(neither)["upper_bound_m_per_s"] is None and kf(neither)["range_max_m"] is None
          and "speed at most" not in neither.stages["kinematics"]["result"]
          and "speed at most" in limit.stages["kinematics"]["result"] and "a ceiling" in limit.stages["kinematics"]["result"]["speed at most"],
          "not given, the fields are empty; given, the stage's line calls it a ceiling")
    r = {x["symbol"]: x for x in limit.ledger()}["R"]
    check(r["status"] == "bounded" and r["value"] == "at most 5 km" and r["by"] == "the farthest range given"
          and r["closes"] and limit.range_bounds() == (None, 5000.0, False),
          "the ledger holds R as bounded at the value given, still naming what would close it", f"{r['value']}, {r['by']}")
    v = kf(limit)["upper_bound_m_per_s"]
    rows = {n: (val, how) for n, _, val, how in limit.summary()}
    check(rows["range"] == ("at most 5,000 m", "given: the farthest it can be")
          and rows["transverse relative speed"][0] == f"at most {report._two(v):g} m/s"
          and rows["object size"] == (f"at most {report._two(12.0 * 5000.0 / scale().k):g} m", "from p, k and the farthest range given")
          and rows["relative speed"][0] is None,
          "the summary's range, speed across the line of sight and size each say at most, and the full speed stays unknown",
          f"{rows['range'][0]}; {rows['transverse relative speed'][0]}; {rows['object size'][0]}")
    reg = limit.admissible()
    check(reg["R_hi"] == 5000.0 and ("farthest range given", "high") in reg["bounds"] and neither.admissible()["R_hi"] > 5000.0
          and "at most 5,000 m (the farthest range given)" in limit.survives()["what the clip allows"],
          "the admissible region stops there, and says what stopped it", limit.survives()["what the clip allows"][:90])
    label, head = limit.conclusion()
    check(label == report.SUBSONIC and "No farther than the given 5 km, it is at most about 35 m across. It moves at most "
          f"{report._two(v):g} m/s across the line of sight as the camera held it. That is under the speed of sound (Mach" in head
          and "an upper limit" in limit.bottom_line() and "toward or away from the camera is not measured" in limit.bottom_line()
          and "the camera's own speed across the line of sight" in limit.bottom_line(),
          "under the speed of sound the label is a thing of known size's, and the paragraph says what the bound leaves out",
          f"{label}: {head[:120]}")
    spot = case(range_max=5000.0, size_px=None)
    report.Found("track", dict(frames=60), fields=dict(object_size_px=9.0)).into(spot)
    label, head = spot.conclusion()
    check(spot.extent() == (9.0, report.SPOT_SIZE) and label == report.SUBSONIC and "m across" not in head
          and head.startswith("No farther than the given 5 km, it moves at most ")
          and {n: v for n, _, v, _ in spot.summary()}["object size"] is None
          and "Its size has no limit here, because 9 pixels is the spot size the track was followed at" in spot.bottom_line()
          and "smaller" not in spot.bottom_line(),
          "a spot size is no width: the speed's limit stands and the size has none (PR051: 9 px gave 0.36 m, the thing is five "
          "times that)", head[:100])
    far = case(range_max=60000.0)
    label, head = far.conclusion()
    check(kf(far)["upper_bound_m_per_s"] > 343 and label == report.INDETERMINATE and "under the speed of sound" not in head
          and "That is Mach " in head, "a limit past the speed of sound says nothing of the speed: a range is still what is needed",
          f"{kf(far)['upper_bound_m_per_s']:.0f} m/s: {label}")
    check(case(range_max=5000.0, bird=True).conclusion()[0] == report.BIRD, "a bird is named first, as ever")
    check(neither.conclusion()[0] == report.INDETERMINATE and "at most" not in neither.conclusion()[1]
          and {x["symbol"]: x for x in neither.ledger()}["R"]["status"] == "missing",
          "without it the case reads as it did")
    # a track whose speed changed: an average is no limit, so it is said at its fastest too, and the label goes by that
    x, moved = 100.0, {}
    for n in range(1, 91):
        x += 1.0 if n < 45 else 6.0
        moved[n] = (x, 200.0 + 0.02 * (-1) ** n)
    bent = case(track=moved, range_max=5000.0)
    band, top, fast = kf(bent)["band"], kf(bent)["upper_bound_m_per_s"], kf(bent)["upper_bound_fastest_m_per_s"]
    check(not band["constant"] and close(fast, band["v_max"][1] / scale().k * 5000.0, 1e-9) and fast > 1.3 * top
          and close(top, max(kf(bent)["v_px_per_s"], band["v_path_px_per_s"]) / scale().k * 5000.0, 1e-9)
          and band["v_path_px_per_s"] >= band["v_mean_px_per_s"]
          and (f"moves at most {report._two(top):g} m/s across the line of sight as the camera held it, on average along its path, "
               f"and {report._two(fast):g} m/s at its fastest") in bent.conclusion()[1]
          and f"on average along its path, and {report._two(fast):g} m/s at its fastest" in bent.bottom_line()
          and f"({report._two(fast):g} at its fastest)" in {n: v for n, _, v, _ in bent.summary()}["transverse relative speed"],
          "the speed changed along the track: the limit on its speed along its path (B6: the net is no limit), and at its fastest, the band's",
          f"{top:.1f} and {fast:.1f} m/s")
    check(kf(limit)["upper_bound_fastest_m_per_s"] is None, "a track that held one speed has one number")
    check(top < 343 < fast and bent.conclusion()[0] == report.INDETERMINATE,
          "the label goes by the fastest: under the speed of sound on average and past it at its fastest says nothing",
          f"{top:.0f} and {fast:.0f} m/s")
    short = {1: (100.0, 200.0), 2: (103.0, 200.0), 3: (106.0, 200.0), 4: (150.0, 200.0), 5: (153.0, 200.0), 6: (156.0, 200.0)}
    brief = case(track=short, range_max=5000.0)
    check(not kf(brief)["band"] and not kf(brief)["uniform"]
          and close(kf(brief)["upper_bound_fastest_m_per_s"], 44.0 * 30.0 / scale().k * 5000.0, 1e-9),
          "too short for a band, and not uniform: its fastest is its largest step between frames",
          f"{kf(brief)['upper_bound_fastest_m_per_s']:.1f} m/s")
    still = {n: (300.0 + 0.3 * (-1) ** n, 200.0) for n in range(1, 61)}
    held = case(track=still, range_max=5000.0)
    label, head = held.conclusion()
    check(kf(held)["fit"].get("held") and "The camera kept it in view" in head and "at most about 35 m across" in head
          and "transverse relative speed" not in [n for n, _, val, _ in held.summary() if val],
          "the camera held it in view: its size is still bounded, and no speed is said", head[:100])
    for kw, word in ((dict(range_m=900.0, range_max_m=1000.0), "give one of them"), (dict(range_max_m=0.0), "more than 0")):
        try:
            stages.check_known(**kw)
            said = ""
        except ValueError as e:
            said = str(e)
        check(word in said, "what cannot be: a range and a limit together, or a limit of nothing", said)
    narrow = report.Case("t", "/tmp/x.mp4")
    report.Found("scale", {}, fields=dict(k_px_per_rad=1031324.0, fov_deg=0.08, k_from="an ASSUMED field of view of 0.08 deg")).into(narrow)
    report.Found("kinematics", {}, fields=dict(v_px_per_s=142.0, omega_rad_per_s=142.0 / 1031324.0, fps=30.0, fit=dict(n=50), uniform=True)).into(narrow)
    rows = {n: val for n, _, val, _ in narrow.summary()}
    check(rows["horizontal field of view"] == "0.08°" and rows["angular rate"] == "0.00014 rad/s (0.0079°/s)",
          "a field under a degree and a rate under 0.01 rad/s keep their figures, where they read 0.1° and 0.00 rad/s",
          f"{rows['horizontal field of view']}; {rows['angular rate']}")
    report.Found("horizon", {"range": "at most 3 km"}, fields=dict(bounds=dict(range_max_m=3000.0))).into(limit)
    r = {x["symbol"]: x for x in limit.ledger()}["R"]
    check(limit.range_bounds()[1] == 3000.0 and r["value"].startswith("at most 3 km, by the horizon")
          and ("farthest range given", "high") not in limit.admissible()["bounds"],
          "a stage's nearer ceiling wins, and the speed's limit stays at the range given", r["value"])


def test_pr051_s_drift_and_dash_against_the_ground_as_the_farthest_range():
    """PR051 (`tests/golden/pr051_release_track.csv`; docs/method.md section 36): the drift and the dash in square pixels
    (the upload draws a pixel 4/3 wider than tall) at the 4X field, 0.080 deg across the sensor's 1440 square px, with the
    ground's slant range, 41.7 km, as the farthest range."""
    print("\nreport: PR051, the ground as the farthest range")
    from mcdonald import forensics as vf, kinematics as kin, stages
    rows = [ln.split(",") for ln in (Path(__file__).parent / "golden" / "pr051_release_track.csv").read_text(encoding="utf-8").splitlines()
            if ln[0].isdigit()]
    part = lambda name: {int(r[0]): (float(r[1]) * 0.75, float(r[2])) for r in rows if r[3] == name}
    scale = lambda: kin.AngularScale.from_graticule(18000.0, 0.0)
    fps = 60000 / 1001
    drift = stages.kinematics(part("drift"), fps, 1440, "pr051", scale(), height=1080, extent_px=50.0, range_max=41700.0).fields
    dash = stages.kinematics(part("streak"), fps, 1440, "pr051", scale(), height=1080, extent_px=50.0, range_max=41700.0).fields
    stretched = {int(r[0]): (float(r[1]), float(r[2])) for r in rows if r[3] == "drift"}
    wide = stages.kinematics(stretched, fps, 1920, "pr051", kin.AngularScale.from_graticule(24000.0, 0.0), height=1080, range_max=41700.0).fields
    b = drift["band"]
    check(9.5 <= drift["upper_bound_m_per_s"] <= 10.3 and 20 <= drift["upper_bound_fastest_m_per_s"] <= 45 and drift["relative_speed_m_per_s"] is None
          and b["memory"] is None and 1.6 <= b["v_path_px_per_s"] / b["v_mean_px_per_s"] <= 1.85,
          "the drift, at the ground's 41.7 km: at most 9.9 m/s on average along its path (B6, 0.4.2: the pointer steps as the held picture "
          "catches up, and its path is 1.7 times the line from start to finish, whose 5.7 m/s the bound was until then), in steps that "
          "read about 32 at their fastest; the steps' 6-frame memory with a 14.6-px sill is picture motion, not the detector's",
          f"{drift['upper_bound_m_per_s']:.2f} and {drift['upper_bound_fastest_m_per_s']:.1f} m/s, path/net {b['v_path_px_per_s'] / b['v_mean_px_per_s']:.2f}")
    check(7.7 <= wide["upper_bound_m_per_s"] <= 8.6, "read in the upload's own pixels with the width's scale on both axes, 8.1 along its path "
          "(was 4.8 on the net): the vertical pixels are a third wider in angle than that says, and most of the drift is vertical",
          f"{wide['upper_bound_m_per_s']:.2f} m/s")
    check(45 <= dash["upper_bound_m_per_s"] <= 53 and 110 <= dash["upper_bound_fastest_m_per_s"] <= 130,
          "the dash's centroid: 49 m/s on its line, 121 at its fastest step (the track too short for a band)",
          f"{dash['upper_bound_m_per_s']:.1f} and {dash['upper_bound_fastest_m_per_s']:.1f} m/s")


def test_the_summary_is_the_technical_notes_variables():
    """Jacob, 2026-09-24: at the top of the report, the Technical Note's variables -- pixel velocity
    first, then FOV, then the rest in the order they are likely to be known. PR113's published numbers
    (JAIS Technical Note, Sec. IV): 142 px/frame at 30 fps, a graticule of 35.4 px/deg, so k = 2.03e3
    px/rad, FOV about 54 deg and omega about 2.10 rad/s; R, theta and v_own not available."""
    print("\nreport: the summary of variables, on PR113's published numbers")
    import numpy as np
    from mcdonald import stages

    class Clip:
        W, H, fps, n0, n1 = 1920, 1080, 30.0, 408, 411

        def rgb(self, n):
            return np.zeros((self.H, self.W, 3), np.float32)
    clip = Clip()
    track = {n: (1009.0 - 102.4 * (n - 408), 313.0 + 97.0 * (n - 408)) for n in range(408, 412)}   # 141 px/frame
    sc = stages.scale(clip, graticule=35.4)
    kf = stages.kinematics(track, 30.0, 1920, "pr113", sc.carry)
    c = report.Case("pr113", "/tmp/DOD_111830133.mp4")
    c.clip = dict(width=1920, height=1080, fps=30.0, fps_exact="30", n0=408, n1=411)
    c.add("track", {"frames": 4}, fields=dict(frames=4, object_size_px=21.0))
    sc.into(c)
    kf.into(c)
    rows = c.summary()
    names = [r[0] for r in rows]
    check(names[:7] == ["pixel velocity", "pixel velocity against the striated background",
                        "pixel velocity against the isotropic background", "horizontal field of view", "angular scale",
                        "angular rate", "image extent"],
          "pixel velocity first, then against each layer of the background, FOV, k, omega and the image extent",
          ", ".join(names[:7]))
    val = {r[0]: r[2] for r in rows}
    check(val["pixel velocity"].startswith("141.") and "px/frame" in val["pixel velocity"]
          and val["horizontal field of view"].startswith("54.") and val["angular scale"].startswith("2028 px/rad")
          and val["angular rate"][:4] in ("2.09", "2.10"),
          "the Technical Note's numbers: v_px, FOV about 54 deg, k 2.03e3 px/rad, omega about 2.10 rad/s",
          "; ".join(f"{k}: {v}" for k, v in list(val.items())[:4]))
    check(val["range"] is None and val["platform velocity"] is None and val["relative speed"] is None and val["object velocity"] is None,
          "R, v_own and the speeds that need them are not available, and the table says what would give each")
    md = c.markdown()
    check(md.index("## Conclusion") < md.index("## Summary of variables") and "| pixel velocity | v_px | **141." in md
          and "Read from the video" not in md and "1920x1080" in md[:md.index("## Conclusion")],
          "and it is near the top of the report, under the conclusion; W x H and f are said once, above it")
    label, head = c.conclusion()
    check(label == report.INDETERMINATE and head.startswith("The object crossed the view at about 120° a second. It is 21 pixels "
                                                            "across (0.59°). What it is depends on how far away it is. As a bird")
          and "As a weather balloon (2 m), it would be 190 m away and moving at least 400 m/s. As a balloon cluster (2–5 m)," in head
          and "As a fighter jet (17 m), it would be 1.6 km away and moving at least 3,400 m/s." in head
          and f"**{label}.** {head}" in md[:md.index("## Summary of variables")]
          and "at least 2.09 × R meters a second across the line of sight" in c.bottom_line(),
          "the conclusion comes first: with the angle marks and no range, where a bird, a balloon and a jet would be (Jacob, "
          "2026-10-22; the Technical Note's ~37 m craft at 3 km is the same line)", f"{label}: {head[:90]}")
    import tempfile
    from mcdonald import figures
    with tempfile.TemporaryDirectory() as td:
        c.figures = figures.report_figures(c, clip, track, f"{td}/pr113")
        md = c.markdown()
        check(len(c.figures) == 3 and all(Path(f).exists() for f in c.figures)
              and md.index("## Missing quantities") < md.index("## Figures") < md.index("## Measurements")
              and "pr113_track_frame.png" in md and "pr113_size_speed.png" in md and "pr113_admissible.png" in md,
              "the three figures (a frame with the path; size and speed against range; the admissible region, since k is known) "
              "are drawn, after Missing quantities", ", ".join(Path(f).name for f in c.figures))


def test_the_four_unknowns_say_where_each_stands():
    """ROADMAP 0.4, objective 6: every report says, for k, R, theta and v_own, whether it is constrained, assumed,
    bounded or missing, by which route, and which released datum would close it -- and a stage that needs no `run`
    (horizon, haze, focus, slew) reaches a case through --case, its bound then in the table."""
    print("\nreport: the four unknowns")
    import json as js
    import tempfile
    import numpy as np
    from mcdonald import stages

    class Clip:
        W, H, fps, n0, n1 = 1920, 1080, 30.0, 408, 411

        def rgb(self, n):
            return np.zeros((self.H, self.W, 3), np.float32)
    led = lambda c: {r["symbol"]: r for r in c.ledger()}
    empty = report.Case("t", "/tmp/x.mp4")
    e = led(empty)
    check(list(e) == ["k", "R", "θ", "v_own"] and all(r["status"] == "missing" and r["closes"] for r in e.values())
          and "FVW / SLR" in e["k"]["closes"] and "range rate" in e["θ"]["closes"],
          "a case with nothing: all four missing, each with the datum that would close it", str([r["status"] for r in e.values()]))
    known = report.Case("pr113", "/tmp/x.mp4")
    stages.scale(Clip(), graticule=35.4).into(known)
    report.Found("kinematics", {}, fields=dict(range_m=5000.0, theta_deg=60.0, parallax=dict(v_own=120.0))).into(known)
    g = led(known)
    check(all(r["status"] == "constrained" and r["closes"] is None for r in g.values()) and g["k"]["value"] == "35.4 px/deg"
          and "graticule" in g["k"]["by"] and g["R"]["value"] == "5,000 m" and g["v_own"]["value"] == "120 m/s",
          "a graticule and a given range, angle and platform speed: all four constrained, nothing to close",
          "; ".join(f"{s}: {r['value']} ({r['by']})" for s, r in g.items()))
    guess = report.Case("t", "/tmp/x.mp4")
    stages.scale(Clip(), fov=40.0).into(guess)
    check(led(guess)["k"]["status"] == "assumed" and led(guess)["k"]["closes"],
          "a field of view given with no source is assumed, as scale says, and still names what would close it",
          led(guess)["k"]["by"][:60])
    bounded = report.Case("t", "/tmp/x.mp4")
    report.Found("slew", {}, fields=dict(c_px_per_deg=None, c_at_least_px_per_deg=1087.0, floor_stands=True)).into(bounded)
    report.Found("horizon", {}, fields=dict(bounds=dict(range_max_m=57000.0))).into(bounded)
    report.Found("focus", {}, fields=dict(bound=dict(floor_m=2500.0))).into(bounded)
    b = led(bounded)
    check(b["k"]["status"] == "bounded" and b["k"]["value"] == "at least 1087 px/deg" and "slew" in b["k"]["by"]
          and b["R"]["status"] == "bounded" and b["R"]["value"].startswith("at most 57 km, by the horizon")
          and "at least 2.5 km, by sharp as a point" in b["R"]["value"] and b["θ"]["status"] == "missing",
          "slew's standing floor bounds k; the horizon's ceiling and focus's floor bound R, each by its route",
          f"{b['k']['value']}; {b['R']['value']}")
    # E17: a graticule and a slew with its depression, set against each other and combined only where they agree
    for name, kslew, want in (("agree", 35.9, "agree"), ("disagree", 45.0, "DISAGREE")):
        two = report.Case("t", "/tmp/x.mp4")
        stages.scale(Clip(), graticule=35.4).into(two)
        ce = math.cos(math.radians(10.0))
        report.Found("slew", {}, fields=dict(c_px_per_deg=kslew * ce, k_px_per_deg=kslew, depression_deg=10.0, c_state=0,
                                             states=[dict(state=0, c_px_per_deg=kslew * ce, c_err_px_per_deg=0.8 * ce)])).into(two)
        kr = led(two)["k"]
        check(kr["value"] == "35.4 px/deg" and kr["status"] == "constrained" and "2 routes" in kr["by"] and want in kr["by"]
              and "graticule" in kr["by"] and "not stated" in kr["by"],
              f"a graticule and a slew that {name}: the row says so (the graticule's error is not stated: tested as none, not weighed)",
              kr["by"])
    guess2 = report.Case("t", "/tmp/x.mp4")
    stages.scale(Clip(), fov=40.0).into(guess2)
    report.Found("slew", {}, fields=dict(c_px_per_deg=80.0, c_state=0, states=[dict(state=0, c_px_per_deg=80.0, c_err_px_per_deg=3.0)])).into(guess2)
    kr = led(guess2)["k"]
    check(kr["status"] == "assumed" and "contradicted" in kr["by"],
          "a field of view assumed where the slew's c says k is at least twice its k: the assumption is contradicted", kr["by"])
    loose = report.Case("t", "/tmp/x.mp4")
    report.Found("slew", {}, fields=dict(c_px_per_deg=None, c_at_least_px_per_deg=1087.0, floor_stands=False)).into(loose)
    check(led(loose)["k"]["status"] == "missing", "a floor that does not stand (no window of the clip registered a slew) is no bound")
    # a reference of known length is a range of its own, L k / l: with the range ratio given, the object's range
    yard = {}
    for name, scl, kin_f in (("ratio, fov", dict(fov=40.0), dict(range_ratio=2.0, size_px=30.0)),
                             ("ratio, graticule", dict(graticule=35.4), dict(range_ratio=2.0)),
                             ("no ratio", dict(fov=40.0), {}), ("no k", {}, dict(range_ratio=2.0))):
        c = report.Case("t", "/tmp/x.mp4")
        stages.scale(Clip(), ref_px=920.0, ref_m=180.0, **scl).into(c)
        report.Found("kinematics", {}, fields=kin_f).into(c)
        yard[name] = c
    k40 = yard["ratio, fov"].stages["scale"]["fields"]["k_px_per_rad"]
    R = 2.0 * 180.0 * k40 / 920.0
    r, rows = led(yard["ratio, fov"])["R"], {n: (v, h) for n, _, v, h in yard["ratio, fov"].summary()}
    check(r["status"] == "assumed" and r["value"] == f"{R:,.0f} m" and "L k / l" in r["by"] and "2 times as far" in r["by"]
          and rows["range"][0] == f"{R:,.0f} m" and yard["ratio, fov"].range_bounds() == (R, R, True)
          and rows["object size"][0] == f"{30.0 * 2.0 * 180.0 / 920.0:.1f} m" and "k cancels" in rows["object size"][1],
          "a reference of known length, the range ratio and k give the range (as assumed as k is), in the ledger, the summary "
          "and the admissible region's bounds; the size needs no k", f"{r['value']} ({r['status']}); {rows['object size'][0]}")
    check(led(yard["ratio, graticule"])["R"]["status"] == "constrained" and led(yard["ratio, graticule"])["R"]["closes"] is None,
          "with a measured k the range from the ratio is constrained", led(yard["ratio, graticule"])["R"]["value"] or "")
    check(led(yard["no ratio"])["R"]["status"] == "missing" and "the reference of known length is at" in led(yard["no ratio"])["R"]["by"]
          and "not given" in led(yard["no ratio"])["R"]["by"] and led(yard["no k"])["R"]["status"] == "missing"
          and "with k" in led(yard["no k"])["R"]["by"] and "k cancels" in led(yard["no k"])["k"]["by"]
          and "reference" not in e["k"]["by"],
          "without the ratio, or without k, the range stays missing, and the row says what the reference would give; k's row "
          "says the reference gives the speed without it (it gives no k)",
          f"{led(yard['no ratio'])['R']['by']} / {led(yard['no k'])['R']['by']}")
    with tempfile.TemporaryDirectory() as td:
        empty.write(f"{td}/t")
        md = report.into_case(report.Found("haze", {"range": "at most 8 km"}, fields=dict(bound_m=8000.0, factor=4.0)),
                              f"{td}/t_case.json", "mcdonald haze x.mp4 --track t.csv --visibility 20km")
        back = report.Case.load(f"{td}/t_case.json")
        text = Path(md).read_text(encoding="utf-8")
        saved = js.loads(Path(f"{td}/t_case.json").read_text(encoding="utf-8"))
        check(led(back)["R"]["status"] == "bounded" and led(back)["R"]["value"] == "at most 8 km"
              and "factor of about 4" in led(back)["R"]["by"] and "mcdonald haze x.mp4" in back.commands[-1]
              and text.index("## Summary of variables") < text.index("## The four unknowns") < text.index("## Missing quantities")
              and [r["symbol"] for r in saved["ledger"]] == ["k", "R", "θ", "v_own"],
              "--case records a stage run on its own in the case: its bound in the table (after the summary), its command "
              "in the record, the table in the JSON too", led(back)["R"]["value"] or "")


# ---------------------------------------------------------------- report
def test_the_report_names_the_segment_and_its_figure_needs_no_k():
    """A tester on a Mac, 2026-10-18 and 19, on PR44 opened at 30-56 s: the report did not say the segment chosen (it named
    only the frames measured, the part round the object's track); the size-and-speed figure showed where a weather
    balloon and a fighter jet would sit but not a bird, where the report named a bird; and its axes carried an
    equation with k in it ("People may not know what 'k' is and they dont have to I think. The different FOV
    lines are fine")."""
    print("\nreport: the segment chosen, and the figure in plain words with the birds on it")
    import re
    import tempfile
    from matplotlib.text import Text
    from mcdonald import figures
    c = report.Case("dow-uap-pr44", "/tmp/DOD_111689115.mp4")
    c.clip = dict(width=1920, height=1080, fps=30.0, fps_exact="30", n0=1012, n1=1351)
    c.segment = [901, 1681]
    md = c.markdown()
    top = md[:md.index("## Conclusion")]
    check("**Segment:** 0:30.00 to 0:56.00 of the video, 26.0 s (frames 901–1681). Measured over 0:33.70 to 0:45.00 "
          "(frames 1012–1351), the part of it round the object's track." in top and "1920x1080" in top,
          "the segment chosen is said at the top, in the video's time as the segment step shows it, and the frames "
          "measured where they are fewer", top.split("\n")[2][:120])
    with tempfile.TemporaryDirectory() as td:
        c.write(f"{td}/pr44")
        back = report.Case.load(f"{td}/pr44_case.json")
    check(back.segment == [901, 1681] and back.markdown() == md, "the case file keeps it, and the report read back says it again")
    old = report.Case("dow-uap-pr44", "/tmp/DOD_111689115.mp4")
    old.clip = dict(c.clip)
    said = old.markdown().split("\n")[2]
    check(said == "**Segment:** 0:33.70 to 0:45.00 of the video, 11.3 s (frames 1012–1351).",
          "a case from before the segment was kept says the frames it has, as a segment", said)

    texts = {}

    def kept(fig, path, **kw):                    # the figure's words, instead of a file
        texts[Path(path).stem] = " | ".join(t.get_text() for t in fig.findobj(Text) if t.get_text())
    real, figures.save = figures.save, kept
    try:
        figures.size_speed(300.0, 6.0, 1920, "unknown.png", bird=True)
        figures.size_speed(300.0, 6.0, 1920, "plain.png")
        k = 960 / math.tan(math.radians(2.5) / 2)
        figures.size_speed(300.0, 6.0, 1920, "given.png", k=k, k_from="an ASSUMED field of view of 2.5 deg", fov=2.5,
                           R_known=3000)
        figures.size_speed(300.0, None, 1920, "speed.png")
    finally:
        figures.save = real
    every = " | ".join(texts.values())
    check(not re.search(r"\bk\b|ωR|S = p|FOV|px", every) and "Size of the object (m)" in texts["unknown"]
          and "Speed across the line of sight (m/s)" in texts["unknown"] and "Distance to the object" in texts["unknown"]
          and "Speed across the line of sight (m/s)" in texts["speed"],
          "its axes are named in words, each with its unit in parentheses: no k, no equation, no FOV, no px (sciencespeak, "
          "2026-11-07)", every[:160])
    check("birds, 0.2–2 m (it beats like a bird)" in texts["unknown"] and "birds, 0.2–2 m" in texts["plain"]
          and "(it beats like a bird)" not in texts["plain"] and "weather balloon, 2 m" in texts["plain"]
          and "fighter jet, 17 m" in texts["plain"] and "party balloon or small drone, 0.3–1 m" in texts["plain"]
          and "balloon cluster, 2–5 m" in texts["plain"] and "tethered aerostat, 5–20 m" in texts["plain"],
          "the band a bird's size would sit in is drawn with the weather balloon and the fighter jet, the other bands beside "
          "them, and said as the case's own where its brightness beats like a bird's (since 2026-11-07 in the legend under "
          "the plot, the house style's: no text in it can cross a line)")
    check("0.7° view" in texts["plain"] and "3° view" in texts["plain"] and "10° view" in texts["plain"]
          and "30° view" in texts["plain"] and texts["plain"].count("° view") == 4
          and "2.5° view" in texts["given"] and "the line for a 2.5° view, as given" in texts["given"]
          and "3,000 m away (given)" in texts["given"],
          "a line for each of four fields of view where none is known, a targeting pod's 0.7° among them, and the one "
          "given where it is", texts["given"][:120])


def test_a_report_from_an_older_version_says_what_its_card_says():
    """A tester on a Mac, 2026-10-18, on PR44: the cards said "A bird is the leading explanation", and the full report "doesn't say
    bird at all". Most likely the report was written by a version before 0.2.14, which named no bird, and the cards read
    its case's beat by a later version's rules (the same segment measured again on 0.2.20 finds no beat). The report's
    page writes the report again from its case file where this version words it otherwise, and the report and the card
    say which version measured it."""
    print("\nreport: a report from an older version, written again to say what its card says")
    import json
    import tempfile
    c = report.Case("t", "/tmp/x.mp4")
    c.clip = dict(width=640, height=512, fps=60.0, fps_exact="60", n0=369, n1=721)
    beat = dict(hz=3.94, double_hz=None, first=602, last=721, amplitude=0.097, stands=399.0, resolution_hz=0.5)
    report.Found("flicker", {"object": "3.94 Hz, 9.7%, 399x the band, frames 602–721"},
                 fields=dict(beats=True, beat={"object": beat}, finding="it beats at 3.94 Hz")).into(c)
    with tempfile.TemporaryDirectory() as td:
        md = Path(c.write(f"{td}/t"))
        js = Path(f"{td}/t_case.json")
        check(not report.written_again(md) and c.older() is None and "Measured with" not in md.read_text(encoding="utf-8"),
              "a report written by this version is left as it is, and says nothing of versions")
        d = json.loads(js.read_text(encoding="utf-8"))
        d.pop("measured_by")
        d.pop("segment")
        d["mcdonald"] = "0.2.12"                      # as a version from before the bird was named wrote it
        js.write_text(json.dumps(d), encoding="utf-8")
        md.write_text("# T: case report\n\n## Conclusion\n\n**Conclusion.** Its brightness beats at 3.9 Hz.\n", encoding="utf-8")
        old = report.Case.load(js)
        check(old.older() == "0.2.12" and old.conclusion()[0] == report.BIRD and "Measured with mcdonald 0.2.12" in old.older_said(),
              "read by this version, the old case's beat is a bird's -- its card says so -- and the case knows which version "
              "measured it", old.older_said()[:80])
        again = report.written_again(md)
        text = md.read_text(encoding="utf-8")
        check(again and f"**{report.BIRD}.** A bird is the leading explanation" in text
              and "> Measured with mcdonald 0.2.12 and read with" in text and text.index("Measured with") < text.index("## Conclusion")
              and not report.written_again(md),
              "the report's page writes it again from the case file, so that the page says what the card says, with which "
              "version measured it above the conclusion; once written, it is left alone",
              next((ln for ln in text.splitlines() if ln.startswith("> Measured")), "")[:90])


def test_an_empty_case_still_says_something_honest():
    print("\nreport: a case with nothing in it")
    c = report.Case("testclip", "/tmp/testclip.mp4")
    md = c.markdown()
    check("No stage produced a result" in md, "says no result rather than implying one")
    check("No catalog record" in md, "and disclaims provenance")
    c.add("kinematics", dict(v_px="540 px/s"),
          no_power=[("speed", "no k and no R")], needs=["a sourced range"])
    md = c.markdown()
    check("no power -- speed: no k and no R" in md[md.index("## Measurements"):],
          "no-power entries are rendered under Measurements, never dropped")
    check("a sourced range" in md[md.index("## Missing quantities"):md.index("## Measurements")],
          "and what would close it is under Missing quantities")
    order = [md.index(h) for h in ("## Conclusion", "## Summary of variables", "## Missing quantities", "## Measurements",
                                   "## Reproduce on command line")]
    check(order == sorted(order) and "What this clip cannot decide" not in md and "What the clip is" not in md
          and "custody question" not in md and "method.md" not in md and md.count("<details>") == 2 and "## Bottom line" not in md,
          "the order Jacob asked for (2026-09-24), the conclusion first (2026-10-07), with Measurements and Reproduce folded, "
          "and the sections he struck gone")
    check(c.conclusion()[0] == "No conclusion" and "Nothing was measured about the object" in c.conclusion()[1]
          and report.Case("t", "/tmp/t.mp4").conclusion() == ("No conclusion", "No step produced a result."),
          "a case with a pixel velocity typed in but nothing measured, and an empty case, say there is no conclusion", str(c.conclusion()))
    import json as _json
    check(_json.loads(c.json())["stages"]["kinematics"]["needs"] == ["a sourced range"],
          "the JSON carries the same structure")


def test_a_stopped_measurement_says_so_rather_than_what_it_lacks():
    """PR23 (Jacob, 2026-09-25): the measuring was stopped during layers, kinematics never ran, and
    the report said v_px "needs a track of the object" of a case with a good 202-frame track."""
    print("\nreport: a measurement that was stopped")
    for how, where in (("during", "during layers"), ("between", "before kinematics")):
        c = report.Case("testclip", "/tmp/testclip.mp4")
        c.add("track", dict(frames=202), fields=dict(frames=202, first=3, last=206))
        if how == "during":
            c.add("layers", no_power=[("layers", "stopped before it finished, so it found nothing")])
        else:
            c.note(report.STOPPED_BEFORE + "kinematics")
        md = c.markdown()
        row = next(line for line in md.splitlines() if line.startswith("| pixel velocity | v_px |"))
        check(f"stopped {where}" in row and "needs a track" not in row and f"stopped {where}, so the steps after it did not run"
              in md[md.index("## Conclusion"):], f"stopped {how} steps: v_px and the bottom line say it was stopped {where}", row)
        check(c.conclusion()[0] == "No conclusion yet" and f"stopped {where}" in c.conclusion()[1],
              "and the conclusion is that there is none yet", str(c.conclusion()))
        check(f"- {report.STOPPED_BEFORE}" not in md, "and the note is not repeated as a line of its own")


def test_the_bottom_line_calls_a_rate_the_objects_only_when_it_is():
    """Until 2026-09-20 `mcdonald run` with no track at all printed "The object moves 340
    px/s against the striated" on PR144: the sea's screen speed over one frame pair, from
    the look at the background, under the object's name. The object against the sea on
    those frames is 599."""
    print("\nreport: whose rate the bottom line says it is")
    from mcdonald import layers, stages
    c = report.Case("testclip", "/tmp/testclip.mp4")
    c.add("track", no_power=[("track", "no track supplied, so every object measurement is skipped")])
    report.Found("layers", {"motion groups": 2, "striated layer": "340 px/s (40 templates)"},
                 dict(pair=[300, 305], motion_groups=2, scene_held_still=False, screen_px_per_s={"striated": 340.1},
                      templates={"striated": 40})).into(c)
    line = c.bottom_line()
    check("object moves" not in line and "340" not in line, "a look at the background, with no track, is not the object's rate", line[:90])
    check("No object was tracked" in line, "and the bottom line says that nothing was tracked")

    spread = lambda m: dict(median=m, p16=m - 9, p84=m + 9, min=m - 20, max=m + 20, windows=80)
    fields = dict(of="the object's rate against each layer", tracked=True, k=5, step=1,
                  names={"striated": "sea", "isotropic": "cloud tops"},
                  px_per_s={"striated": spread(599.0), "isotropic": spread(500.0), "all": spread(507.0)},
                  layer_against_layer=spread(99.0),
                  object_over_parallax=dict(ratio=6.0, ratio_p16=6.0, ratio_p84=6.4, directions_apart_deg=10.0),
                  motion_groups=dict(two_in_share_of_pairs=0.403, apart_px_per_s=97.0, inside_a_group_share=0.71))
    c = report.Case("testclip", "/tmp/testclip.mp4")
    c.add("track", dict(source="t.csv", frames=201, span="300-500"))
    report.Found("layers", fields=fields).into(c)
    line = c.bottom_line()
    check("Against the sea, the object moves about 599 pixels a second" in line and "Against the cloud tops, the object moves about "
          "500 pixels a second" in line and "neither on its own is the object's speed" in line,
          "a measurement of the object against each layer is named by layer", line[:120])
    said = "\n".join(layers.said(fields))
    check("the sea" in said and "median   599" in said and "ratio 6.0 (6.0-6.4), directions +10 deg apart" in said
          and "two in 40.3% of pairs, 97 px/s apart" in said,
          "and what `mcdonald layers` prints is written from the same fields, so the prose cannot disagree with them")

    track = {n: (100.0 + 18.0 * (n - 1), 50.0 + 2.0 * (n - 1)) for n in range(1, 40)}
    f = stages.kinematics(track, 30.0, 1920, "t", size_px=12.0)
    v = float(np.hypot(18.0, 2.0)) * 30.0
    check(abs(f.fields["v_px_per_s"] - v) < 1e-6 and f.result["v_px"] == f"{v:.1f} px/s" and f.fields["relative_speed_m_per_s"] is None
          and abs(f.fields["body_lengths_per_s"] - v / 12.0) < 1e-6,
          "stages.kinematics: the fields are the numbers, and the report's lines are made from them",
          f"{f.fields['v_px_per_s']:.3f} px/s")
    check("only if the object shows its own shape" in f.result["body-lengths/s"]
          and any("only if the object is resolved" in n and "12 px" in n for n in f.notes)
          and "only if the object shows its own shape" in f.carry["reduction"].report(),
          "a speed in body lengths says, wherever it is printed, that it is one only if the object is resolved "
          "(PR135: 28.6 /s from a point's 7.4 px)")
    check(any("which was not measured (there were no frames to measure it on)" in n for n in f.notes),
          "with no frames, the blur is said not to have been measured, and why")
    point = dict(frames=12, spots=288, blur_fwhm_px=2.3, object_fits=12, object_fwhm_px=2.4, resolved=False)
    g = stages.kinematics(track, 30.0, 1920, "t", size_px=7.4, blur=point)
    npw = dict(g.no_power)
    check("body lengths" in npw and "not resolved" in npw["body lengths"] and "7.4 px" in npw["body lengths"]
          and "blur widths" in npw["body lengths"] and "NOT resolved" in g.result["resolution"]
          and g.fields["resolution"] == point and g.fields["body_lengths_per_s"] is not None,
          "an object no wider than a point: its speed in body lengths is NO POWER, and the number is still there",
          npw.get("body lengths", "")[:80])
    # B7: the row is not free of the camera's own motion
    check("the object's own only where the camera does not move through the air" in f.result["body-lengths/s"]
          and f.fields["platform"] == dict(moving=False, why=None) and "body lengths" not in dict(f.no_power),
          "the body-lengths line says it is the object's own only on a camera that did not move; with nothing said of the camera the row stands")
    h = stages.kinematics(track, 30.0, 1920, "t", size_px=12.0, own_ship="100m/s,270,1600")
    check(h.fields["platform"]["moving"] is True and "100 m/s" in h.fields["platform"]["why"] and "a 1-m thing scores 100 lengths a second standing still"
          in h.fields["platform"]["why"] and "body lengths" in dict(h.no_power) and "not the object's own here" in dict(h.no_power)["body lengths"]
          and h.fields["body_lengths_per_s"] is not None,
          "B7: the camera's own speed given, the row is NO POWER with the arithmetic, and the number is still there", dict(h.no_power)["body lengths"][:90])
    moved = dict(held_still=dict(over_frames=30, share_of_pairs=0.95, still_again_share=0.05, again_over_frames=30))
    still = dict(held_still=dict(over_frames=30, share_of_pairs=0.98, still_again_share=0.93, again_over_frames=30))
    h = stages.kinematics(track, 30.0, 1920, "t", size_px=12.0, layers=moved)
    check(h.fields["platform"]["moving"] is True and "moved across the picture in 95%" in h.fields["platform"]["why"] and "body lengths" in dict(h.no_power),
          "the layers step saw the background move: the camera turned or moved, and the row is NO POWER", h.fields["platform"]["why"][:80])
    h = stages.kinematics(track, 30.0, 1920, "t", size_px=12.0, layers=still)
    check(h.fields["platform"]["moving"] is None and "held still on screen (93%" in h.fields["platform"]["why"]
          and "unless the camera held still" in dict(h.no_power)["body lengths"],
          "the picture behind it held still on screen: a camera following it looks so, and the row cannot tell", dict(h.no_power)["body lengths"][-60:])
    check(stages.kinematics(track, 30.0, 1920, "t", layers=moved).fields["platform"] is None, "with no size there is no row, and nothing to say of the camera")
    disc = dict(point, object_fwhm_px=9.2, resolved=True)
    g = stages.kinematics(track, 30.0, 1920, "t", size_px=12.0, blur=disc)
    check("body lengths" not in dict(g.no_power) and any("The object is resolved" in n and "9.2 px" in n for n in g.notes),
          "a resolved one: no NO POWER, and a note that says it was measured", g.result["resolution"])
    few = dict(point, spots=3, blur_fwhm_px=None, resolved=None)
    g = stages.kinematics(track, 30.0, 1920, "t", size_px=12.0, blur=few)
    check(any("fewer than 8 compact spots" in n for n in g.notes) and "body lengths" not in dict(g.no_power),
          "a clip with no points to measure the blur on says so, and claims nothing either way")
    c = report.Case("testclip", "/tmp/testclip.mp4")
    f.into(c)
    line = c.bottom_line()
    check(f"The object moves about {v:.0f} pixels a second across the picture" in line and "Its real speed needs" in line
          and "the angular scale (how many pixels one degree spans)" in line, "with no scale and no range the bottom line says the rate does not convert, and names what is missing",
          line[:130])
    import json as _json
    back = _json.loads(c.json())["stages"]["kinematics"]
    check(back["fields"]["v_px_per_s"] == f.fields["v_px_per_s"] and back["result"]["v_px"] == f.result["v_px"],
          "and the case file carries both: the number, and the line")
    f = stages.kinematics({1: (0.0, 0.0), 2: (1.0, 1.0)}, 30.0, 1920)
    check(f.no_power[0] == ("kinematics", "track too short to fit a rate") and [t for t, _ in f.no_power[1:]] == ["parallax"]
          and not f.result and f.carry is None,
          "a track too short to fit is a stage with no power, not an exception")


def test_a_mark_taken_from_a_proposal_says_so():
    """The window can propose the object (mcdonald.propose) and a person can take the
    proposal. The suggestion of which thing, and the positions, were the detector's; the
    yes was theirs. Neither a hand mark nor an agent's, and the report says which."""
    print("\nmarks: taken from a proposal")
    from mcdonald.mark import MarkSet
    ms = MarkSet("t", "/tmp/x.mp4", 30.0)
    how = "proposed: 1 of 3 things found moving against the background in frames 1–120 (bright, about 9 px); accepted at the window"
    ms.add("object", 17, 1637.5, 893.2, how=how)
    ms.add("object", 95, 77.0, 669.1, how=how)
    ms.add("object", 50, 976.0, 790.0)
    check(ms.kind("object", 17) == "proposed" and ms.kind("object", 50) == "hand", "its kind is 'proposed'")
    check(sorted(ms.by_hand()) == [50] and sorted(ms.not_by_hand()) == [17, 95], "it is never a hand mark: by_hand() leaves it out")
    c = report.Case("t", "/tmp/x.mp4")
    c.identified({17: how, 95: how}, 2)
    top = c.markdown()
    top = top[:top.index("## Measurements")]
    whole = c.markdown()
    below = whole[whole.index("## Where the marks came from"):]
    check("the detector's proposal" not in top and "the detector's proposal" in below and "the yes was theirs" in below
          and "frame 17: proposed: 1 of 3" not in top and "<details>" in below and "frame 17: proposed: 1 of 3" in below,
          "a report built on proposed marks says on its face that the detector proposed the object and a person accepted it; "
          "each mark's record is further down, folded")
    c = report.Case("t", "/tmp/x.mp4")
    c.identified({17: how, 95: "agent: candidate 1"}, 2)
    check("an agent or the detector, not by a hand" in c.markdown(), "and mixed with an agent's marks, that neither was a hand's")


def test_how_many_objects_are_looked_for():
    """Jacob, 2026-10-08: "Would it be helpful if the user told mcdonald at the start how many objects to look
    for?" The count is held against what was followed (`several.tally`, the list's first line), and where
    fewer things were found than asked for and one is a group of points -- PR135's flock, which Find lists as
    two groups of three -- the group's members become objects of their own (`several.split_group`), each with
    the member's positions as its track, its beat read from the group's flicker stage (`flicker.of_member`),
    and a fellow member found moving with it named as such by the tether stage (`stages.fellow_member`)."""
    print("\nhow many objects: the count against what was followed, and a group's members as objects")
    import csv
    import tempfile
    from mcdonald import several, flicker, stages, mark, forensics as vf
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "flock"
        # object 1: a group of three points moving together over frames 1-120, 20 px apart, its case says so
        track = {n: (100.0 + 2.0 * n, 200.0 + 0.5 * n) for n in range(1, 121)}
        members = {1: {n: (x - 20, y) for n, (x, y) in track.items()},
                   2: {n: (x, y + 20) for n, (x, y) in track.items() if n >= 30},
                   3: {n: (x + 20, y) for n, (x, y) in track.items() if n <= 40}}       # 40 frames: too brief for a beat
        one = base / "object-1"
        one.mkdir(parents=True)
        ms = mark.MarkSet("flock", "/tmp/flock.mp4", 30.0)
        ms.add("object", 1, 100.0, 200.0, how="proposed: 1 of 2 things found")
        ms.add("object", 120, 340.0, 260.0, how="proposed: 1 of 2 things found")
        ms.save(one / "flock_marks.json")
        with open(one / "flock_members.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["frame", "member", "x_px", "y_px", "response"])
            for i, tr in members.items():
                for n, (x, y) in sorted(tr.items()):
                    w.writerow([n, i, x, y, 10.0])
        with open(one / "flock_autotrack.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["frame", "x", "y"])
            for n, (x, y) in sorted(track.items()):
                w.writerow([n, x, y])
        case = report.Case("flock", "/tmp/flock.mp4")
        report.Found("track", dict(frames=120), fields=dict(frames=120, first=1, last=120, object_size_px=5.0, object_is_dark=False)).into(case)
        report.Found("groups", dict(points="3 a frame"), fields=dict(several=True, members_followed=3, rigid=False)).into(case)
        beat = lambda hz, a, b: dict(hz=hz, double_hz=None, first=a, last=b, amplitude=0.2, stands=80.0, resolution_hz=0.3, source="the whole track")
        gf = dict(codec=None, frames=120, first=1, last=120, aperture_px=5, spans={"member 1": [1, 120], "member 2": [30, 120], "member 3": [1, 40]},
                  curves={"member 1": dict(hz=7.8), "member 2": dict(hz=7.4), "member 3": None},
                  beat={"member 1": beat(7.8, 1, 120), "member 2": beat(7.4, 30, 120)}, short=["member 3"],
                  pairs=[dict(members=["member 1", "member 2"], hz=[7.8, 7.4], frames=[30, 120], apart_hz=0.4, phase_deg=-150.0, independent=True)],
                  beats=True, finding="members over the same frames beat at different frequencies or out of step")
        report.Found("flicker", {"finding": gf["finding"]}, fields=gf).into(case)
        case.write(str(one / "flock"))
        (one / "flock_case.md").write_text("# flock\n", encoding="utf-8")
        found = several.things(base)
        check(len(found) == 1 and several.is_group(found[0]) and not found[0].group and found[0].track is None,
              "an object whose case found several points moving together, their tracks written, is a group")
        # the count, before any split: one thing followed where six were looked for
        d = several.tally(found, 6)
        check(d["followed"] == 1 and d["missing"] == 5 and d["sentence"] == "You looked for 6 objects: 1 was followed; 5 were not found.",
              "the count against what was followed, in one sentence, with nothing invented to make the number", d["sentence"])
        check(several.tally(found, None)["sentence"] == "" and several.tally(found, 1)["sentence"] == "You looked for 1 object: 1 was followed.",
              "no count, no sentence; the count met is said as met")

        class Stub:                                   # what `place` needs of a clip: its video and rate (the strip's failure is caught)
            video, fps = Path("/tmp/flock.mp4"), 30.0
        made = several.split_group(Stub(), found[0], base, 6, say=lambda *a: None)
        found = several.things(base)
        check([m.k for m in made] == [2, 3] and [m.group["member"] for m in made] == [1, 2] and len(found) == 3
              and all(m.track is not None and m.track.exists() for m in made) and (base / "object-2" / "flock_group.json").exists(),
              "its members seen on 60 frames or more become the next objects, longest first, each with its positions written as its "
              "track and a file naming the group; one seen on 40 frames does not", str([(m.k, m.group) for m in made]))
        tr2 = vf.read_track(made[0].track)
        ms2 = mark.MarkSet("flock", "", 1.0).load(made[0].marks)
        check(len(tr2) == 120 and tr2[50] == (180.0, 225.0) and sorted(ms2.marks["object"]) == list(range(1, 121, 10)) + [120]
              and "member 1 of object 1" in ms2.how_of("object", 1) and "6 objects were looked for" in ms2.how_of("object", 1)
              and ms2.seen == (1, 120) and made[0].group["siblings"] == [2],
              "the member's track is its positions to the digit, its marks every ten frames and its last say what it is and why, "
              "and it knows its fellows", ms2.how_of("object", 1)[:80])
        check(several.children(found, 1) == [found[1], found[2]] and several.tally(found, 6)["groups"] == [1]
              and several.tally(found, 6)["followed"] == 0,
              "the group is counted through its members from then on, which have no report yet")
        page, rows = several.index(base, objects=6)
        text = page.read_text(encoding="utf-8")
        check("**You looked for 6 objects: 0 were followed; 6 were not found.**" in text and "its members are objects 2, 3" in text
              and rows[1]["group"] == dict(object=1, member=1) and "member 1 of object 1" in rows[1]["chosen_as"]
              and several.asked_before(base) == 6 and "You looked for 6" in several.index(base)[0].read_text(encoding="utf-8"),
              "the list's first line holds the count, the group names its members, each member's row names its group, and the count "
              "is remembered when the list is written again", text.splitlines()[4][:70])
        # the member's flicker stage, from the group's: measured with its fellows
        f = flicker.of_member(gf, "member 2", "object-1", tr2)
        check(f.fields["beats"] is True and f.fields["beat"] == {"object": gf["beat"]["member 2"]} and f.fields["first"] == 30
              and "out of step with, or at another frequency from, member 1 of its group: the beat is its own" in f.fields["finding"]
              and f.result["object"].startswith("7.40 Hz, 20.0%, 80x the band, frames 30–120") and f.fields["of_group"]["member"] == "member 2"
              and not f.no_power,
              "a member's beat is read from the group's stage, its own where it is out of step with a fellow's", f.fields["finding"][:90])
        c = report.Case("flock", "/tmp/flock.mp4")
        f.into(c)
        label, head = c.conclusion()
        check(label == "Beats like a bird" and head.startswith("A bird is the leading explanation. Its brightness rises and falls 7.4 times a second"),
              "and its report leads with the bird, as a thing alone would", head[:80])
        g = flicker.of_member(gf, "member 3", "object-1")
        check(g.fields["beats"] is None and g.no_power == [("flicker", "seen on 40 frames, under the 60 a beat needs")],
              "a member too brief for a beat says so, with no power")
        weak = flicker.of_member(dict(gf, strong=["member 1"]), "member 2", "object-1", tr2)
        check(weak.fields["beats"] is None and "nothing past the background beside it and its own slow change" in weak.fields["finding"],
              "a member whose own beat did not pass the group's tests (not `strong`: under the background's, or no more than its "
              "drift) has none, though it is out of step with a fellow (2026-10-09)", weak.fields["finding"][:90])
        same = dict(gf, pairs=[dict(gf["pairs"][0], independent=False, phase_deg=5.0, apart_hz=0.1)])
        h = flicker.of_member(same, "member 1", "object-1")
        check(h.fields["beats"] is None and "as one with member 2 of its group, at one frequency and in step" in h.fields["finding"],
              "in step with every fellow, the beat may be the video's: no power, said")
        # the tether stage's companion, where it is a fellow member
        companion = dict(r_px=19.0, direction_deg=92.0, sign="bright", r_over_size=3.8, z=6.0, z_control=0.2, seen_on_frames=0.5)
        fellows = {f"member {i}": tr for i, tr in members.items()}
        check(stages.fellow_member(companion, track, fellows) == "member 3"
              and stages.fellow_member(dict(companion, direction_deg=-92.0), track, fellows) == "member 1"
              and stages.fellow_member(dict(companion, direction_deg=0.0, r_px=20.0), track, fellows) == "member 2"
              and stages.fellow_member(dict(companion, r_px=45.0), track, fellows) is None
              and stages.fellow_member(dict(companion, direction_deg=140.0), track, fellows) is None
              and stages.fellow_member(None, track, fellows) is None and stages.fellow_member(companion, track, {}) is None,
              "a feature moving with the object at a member's offset (within 4 px or 30%, and 20 degrees) is that member; "
              "elsewhere it is not (PR135: the next bird, 29 px away)")
        tcase = report.Case("flock", "/tmp/flock.mp4")
        report.Found("tether", dict(finding="x"), fields=dict(companion=None, fellow_member=dict(companion, member="member 3"), swing=None)).into(tcase)
        check("The bright feature 3.8 object widths away that moves with it is member 3 of its group, not something tied to it."
              in tcase.bottom_line() and "moves with it" not in tcase.conclusion()[1],
              "the report says the fellow member, and the conclusion does not call it something moving with the object")


def test_a_thing_followed_twice_is_counted_once():
    """Jacob, 2026-10-21, exercise 4 (PR135 looked for as six): the list said "7 were followed ... 1 more than you looked
    for", and the seventh, Find's third row, had been followed onto the second group's path -- on its pixels on 36 of its
    67 frames. Two tracks within 2 px on 10 frames or more, and on half or more of the frames both were followed on, are on
    one thing (`several.same_things`), and the later is counted through the earlier: on the list's first line, its row,
    and the count that decides whether a group is split. A group and its own member are not compared; a neighbour 8 px
    away, and a track that crosses another for 5 frames, are things of their own."""
    print("\nseveral objects: a thing followed twice is counted once")
    import csv
    import json as _json
    import tempfile
    from mcdonald import several, mark
    P = {n: (100.0 + 3.0 * n, 300.0 - 1.0 * n) for n in range(1, 151)}          # one bird's path

    def put(base, k, track, group=None):
        d = base / f"object-{k}"
        d.mkdir(parents=True)
        ms = mark.MarkSet("t", "/tmp/t.mp4", 30.0)
        for n in (min(track), max(track)):
            ms.add("object", n, *track[n], how=f"proposed: {k} of 5 things found")
        ms.save(d / "t_marks.json")
        with open(d / "t_autotrack.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["frame", "t_s", "x_px", "y_px", "source"])
            for n, (x, y) in sorted(track.items()):
                w.writerow([n, n / 30.0, round(x, 2), round(y, 2), "forward"])
        if group:
            (d / f"t{several.GROUP}").write_text(_json.dumps(group), encoding="utf-8")
        case = report.Case("t", "/tmp/t.mp4")
        report.Found("track", dict(frames=len(track)), fields=dict(frames=len(track), first=min(track), last=max(track),
                                                                    object_size_px=5.0, object_is_dark=False)).into(case)
        case.write(str(d / "t"))
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "pieces"
        put(base, 1, {n: P[n] for n in range(1, 101)})                                   # the bird, frames 1-100
        put(base, 2, {n: P[n] if n <= 100 else (P[n][0], P[n][1] + 30) for n in range(60, 151)})   # on it 60-100, then on
        put(base, 3, {n: (x + 8, y) for n, (x, y) in P.items()})                         # a neighbour 8 px away all along
        put(base, 4, {n: (P[n][0] + (0 if 70 <= n < 75 else 40), P[n][1]) for n in range(40, 121)})  # crosses it on 5 frames
        found = several.things(base)
        same = several.same_things(found)
        check(same == {2: dict(same_as=1, on=41, shared=41)},
              "a track on another's pixels on every frame both were followed on (41 of them) is the same thing, followed again; "
              "a neighbour 8 px away and one that crosses for 5 frames are not", str(same))
        d = several.tally(found, 3)
        check(d["followed"] == 3 and d["others"] == 3 and d["same"] == {2: 1}
              and d["sentence"] == "You looked for 3 objects: 3 were followed; object 2 followed the same object as object 1.",
              "it is not counted: three looked for are three followed, and the list's first line names the one followed twice",
              d["sentence"])
        page, rows = several.index(base, objects=3)
        text = page.read_text(encoding="utf-8")
        listed = _json.loads((base / "t_objects.json").read_text(encoding="utf-8"))
        check(rows[1]["same_as"] == dict(same_as=1, on=41, shared=41) and rows[0]["same_as"] is None
              and "- **the same object as object 1:** its track is on object 1's, within 2 pixels, on 41 of the 41 frames both "
                  "were followed on, so it is counted once, as object 1" in text
              and listed["tally"]["same"] == {"2": 1} and listed["objects"][1]["same_as"]["same_as"] == 1,
              "its row says so, on the page and in the list's json", text.splitlines()[4][:90])
        # a group, its member on its track by design, and a row on the group's path (PR135's objects 2, 9 and 3)
        flock = Path(td) / "flock"
        put(flock, 1, P)
        put(flock, 2, {n: P[n] for n in range(1, 68)})                                   # Find's weak row, on the group's path
        put(flock, 3, dict(P), group=dict(object=1, member=4))                           # the member the group's track follows
        put(flock, 4, {n: (x + 20, y) for n, (x, y) in P.items()}, group=dict(object=1, member=7))
        found = several.things(flock)
        check(several.same_things(found) == {2: dict(same_as=3, on=67, shared=67)}
              and several.tally(found, 2)["sentence"] == "You looked for 2 objects: 2 were followed, 2 of them the members of "
                                                         "1 group (object 1); object 2 followed the same object as object 3.",
              "a row on a group's path and its member's is counted through them, named as the member (one point), and the "
              "group's member on the group's track is not a thing followed twice", several.tally(found, 2)["sentence"])
        alone = Path(td) / "alone"                                                        # the group, and the row on its path
        put(alone, 1, P)
        put(alone, 2, {n: P[n] for n in range(1, 68)})
        put(alone, 3, {n: (x + 20, y) for n, (x, y) in P.items()}, group=dict(object=1, member=7))
        check(several.same_things(several.things(alone)) == {2: dict(same_as=1, on=67, shared=67)},
              "on a group's path where no member of it is, the row is named as the group")


def test_the_window_imports_without_scipy_signal():
    """The window's start is its imports (2.1 of the 2.65 s to the first screen), and half of them was
    scipy.signal -- with scipy.stats, interpolate and optimize behind it -- for one function, fftconvolve,
    which forensics now has on scipy.fft. Neither the window nor the stages may bring it back."""
    import subprocess
    r = subprocess.run([sys.executable, "-c", "import sys, mcdonald.mark_qt, mcdonald.stages, mcdonald.integrity, mcdonald.layers, "
                        "mcdonald.propose, mcdonald.autolink; print(sorted(m for m in sys.modules if m.startswith('scipy.signal')))"],
                       capture_output=True, text=True)
    check(r.returncode == 0 and r.stdout.strip() == "[]", "the window and the stages import without scipy.signal",
          (r.stdout.strip() + r.stderr.strip()[-300:]).strip())


def test_one_version_everywhere_it_is_said():
    """pip --upgrade from GitHub installs only a newer version, so the number goes up with every
    change sent out (Jacob, 2026-09-25). It is written once, in mcdonald/__init__.py; pyproject
    reads it, and the READMEs' status lines, CITATION.cff and the CHANGELOG's newest entry must
    say the same (the last two since 2026-10-09, after the citation file was found a release behind)."""
    print("\nthe version")
    import re
    import mcdonald
    root = Path(__file__).resolve().parent.parent
    toml = (root / "pyproject.toml").read_text(encoding="utf-8")
    check('dynamic = ["version"]' in toml and 'attr = "mcdonald.__version__"' in toml and not re.search(r'^version = "', toml, re.M),
          "pyproject takes the version from mcdonald.__version__, and writes none of its own")
    said = {f: re.findall(r"\*\*Status:[^(]*\((\d+\.\d+\.\d+)\)", (root / f).read_text(encoding="utf-8"))
            for f in ("README.md", "README-technical.md")}
    check(all(v == [mcdonald.__version__] for v in said.values()),
          "both READMEs' status lines say the version the package is", f"{mcdonald.__version__}: {said}")
    cff = (root / "CITATION.cff").read_text(encoding="utf-8")
    check(re.search(r"^version: " + re.escape(mcdonald.__version__) + r"$", cff, re.M) is not None
          and re.search(r"^date-released: " + re.escape(mcdonald.__released__) + r"$", cff, re.M) is not None,
          "CITATION.cff says the version and the day it was released",
          f"{mcdonald.__version__} {mcdonald.__released__}: {[l for l in cff.splitlines() if l.startswith(('version:', 'date-released:'))]}")
    log = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    check(f"\n## {mcdonald.__version__} ({mcdonald.__released__})\n" in log,
          "CHANGELOG.md has this version's entry, with its day", f"## {mcdonald.__version__} ({mcdonald.__released__})")
    import datetime
    try:
        day = datetime.date.fromisoformat(mcdonald.__released__)
    except ValueError:
        day = None
    check(day is not None and day <= datetime.date.today(), "the version has the day it was released, and it is not to come",
          mcdonald.__released__)


def test_the_add_on_is_what_pyproject_and_the_install_notes_say():
    """The add-on for graphics cards is installed by its own requirement, never as `mcdonald[gpu]` (`mcdonald.addon`:
    pip must not touch mcdonald, and a working copy's recorded extras can be older than its code). So the requirement
    is written twice, in pyproject.toml's extras and in `addon.REQUIRES`, and the two are held together here; and the
    install notes name the button, the command and the sizes the code has."""
    print("\nthe add-on for graphics cards: one requirement, said the same everywhere")
    import ast
    import re
    from mcdonald import addon
    root = Path(__file__).resolve().parent.parent
    toml = (root / "pyproject.toml").read_text(encoding="utf-8")
    extras = {name: ast.literal_eval(m.group(1)) for name in addon.REQUIRES
              for m in [re.search(r"^" + re.escape(name) + r" = (\[.*\])$", toml, re.M)] if m}
    check(extras == addon.REQUIRES and set(addon.REQUIRES) == set(addon.CUDA) == set(addon.DOWNLOAD_MB) == set(addon.DISK_MB),
          "what the window and `mcdonald setup --install-gpu` hand to pip is what pyproject.toml's extras say", str(extras))
    check(all(f"cuda{addon.CUDA[name]}x" in req for name, reqs in addon.REQUIRES.items() for req in reqs),
          "and each extra's CuPy is the build for the CUDA the code says it brings")
    notes = (root / "docs" / "install.md").read_text(encoding="utf-8")
    size = lambda mb: f"{min(mb.values()) / 1000:.1f} to {max(mb.values()) / 1000:.1f} GB"
    button = re.search(r'QPushButton\("(Install [^"]+)"\)', (root / "src" / "mcdonald" / "mark_qt.py").read_text(encoding="utf-8"))
    check(button is not None and f"**{button.group(1)}**" in notes and "mcdonald setup --install-gpu" in notes
          and size(addon.DOWNLOAD_MB) in notes and size(addon.DISK_MB) in notes
          and all(f'"mcdonald[{name}]"' in notes for name in addon.REQUIRES),
          "docs/install.md names the window's button as the window does, the command, the two extras by hand, and the "
          "sizes the code has", f"{button and button.group(1)}; {size(addon.DOWNLOAD_MB)}; {size(addon.DISK_MB)}")
    for f in ("README-technical.md", "docs/agents.md", "CHANGELOG.md"):
        check("mcdonald setup --install-gpu" in (root / f).read_text(encoding="utf-8"), f"{f} names the command")


def test_help_about_says_what_the_readme_says():
    """Help -> About (Jacob, 2026-09-25): the README's one sentence, its quote, its license line
    and (2026-09-27) where to donate, word for word, so that the two cannot drift apart. Since
    2026-10-20 (mcdonald's own donation form) the form's link is the same in About, both READMEs
    and GitHub's Sponsor button, and since 2026-10-24 the website's Donate button (mkdocs.yml)."""
    print("\nHelp -> About")
    import re
    from mcdonald import actions
    root = Path(__file__).resolve().parent.parent
    readme = (root / "README.md").read_text(encoding="utf-8")
    plain = re.sub(r"\s+", " ", re.sub(r"\*\*|\[([^]]*)\]\([^)]*\)|^> ?", r"\1", readme, flags=re.M))
    for what, text in (("the one sentence", actions.ABOUT), ("the quote", actions.QUOTE[0]), ("who said it", actions.QUOTE[1]),
                       ("the copyright and license", actions.COPYRIGHT), ("where to donate", actions.DONATE[0])):
        check(text in plain, f"About has {what} as the README says it", text[:60])
    for f in ("README.md", "README-technical.md", ".github/FUNDING.yml", "mkdocs.yml"):
        check(actions.DONATE[2] in (root / f).read_text(encoding="utf-8"), f"{f} links the donation form About links", actions.DONATE[2])


def exercise_commands(text):
    """Every `mcdonald` command an exercise page shows: in inline code, and on the lines of its code blocks (from the
    word mcdonald on, so that a line printed as `to take one:  mcdonald mark ...` is the command it prints)."""
    import re
    said = re.findall(r"(?<!`)`(mcdonald [^`]+)`(?!`)", text)
    for block in re.findall(r"^```[a-z]*\n(.*?)^```", text, re.M | re.S):
        said += [line[line.index("mcdonald "):] for line in block.splitlines() if "mcdonald " in line]
    return said


def test_exercises_are_listed_and_their_commands_exist():
    """docs/exercises (Jacob, 2026-10-20): short exercises for testers on the PURSUE videos, each with the steps in the
    window and on the command line and the answer to expect. Every page is in the list on docs/exercises/README.md and
    in the issue form testers send their results with, under the same number and name; and every `mcdonald` command a
    page shows is a command, with options that command has. That the answers are still the tool's is test_golden's
    (--exercises), which needs the videos."""
    print("\nthe exercises")
    import importlib.util
    import re
    import shlex
    from mcdonald import cli, stages
    root = Path(__file__).resolve().parent.parent
    pages = sorted((root / "docs" / "exercises").glob("[0-9][0-9]-*.md"))
    index = (root / "docs" / "exercises" / "README.md").read_text(encoding="utf-8")
    form = (root / ".github" / "ISSUE_TEMPLATE" / "exercise-result.yml").read_text(encoding="utf-8")
    offered = re.findall(r'^\s+- "(\d+)\. (.+)"$', form, re.M)
    check(pages and len(offered) == len(pages), "the issue form offers as many exercises as there are pages",
          f"{len(offered)} offered, {len(pages)} pages")
    known = {k.flag for k in stages.KNOWN}
    for page in pages:
        text = page.read_text(encoding="utf-8")
        m = re.match(r"# Exercise (\d+): (.+)\n", text)
        if not check(m is not None, f"{page.name} starts with its number and name", text[:60]):
            continue
        n, name = m.groups()
        check(page.name.startswith(f"{int(n):02d}-"), f"{page.name}: its file name starts with its number", n)
        check(f"| {n} | [{name}]({page.name}) |" in index, f"{page.name} is listed in docs/exercises/README.md", name)
        check((n, name) in offered, f"{page.name} is offered in the issue form", f"{n}. {name}")
        commands = exercise_commands(text)
        check(any(c.startswith("mcdonald run ") for c in commands), f"{page.name} shows the command line's way too",
              f"{len(commands)} commands")
        for command in commands:
            words = shlex.split(command)
            module = cli.COMMANDS.get(words[1], (None, None))[1]
            if not check(module is not None, f"{page.name}: `mcdonald {words[1]}` is a command", command[:80]):
                continue
            source = Path(importlib.util.find_spec(module).origin).read_text(encoding="utf-8")
            unknown = [w for w in words[2:] if w.startswith("--") and f'"{w}"' not in source and w not in known]
            check(not unknown, f"{page.name}: `mcdonald {words[1]}` has the options it is shown with",
                  ", ".join(unknown) or command[:80])


# ---------------------------------------------------------------- files, on a Windows code page
def test_files_are_utf8_whatever_the_locale():
    """Windows' default code page (cp1252) has no θ or →, and cannot decode the shipped catalog at
    all: before 2026-09-26 every text file went through the platform default, so on Windows the
    first screen failed on the catalog and `run` failed writing its report. Every text file the
    package writes or reads is UTF-8 now. Held under the C locale (ASCII), which is stricter still;
    where the locale cannot be changed that way (Windows itself) the check is the real thing."""
    print("\nfiles: UTF-8 whatever the locale")
    import locale
    import tempfile
    from mcdonald import catalog, mark
    was = locale.setlocale(locale.LC_CTYPE)
    try:
        try:
            locale.setlocale(locale.LC_CTYPE, "C")
        except locale.Error:
            print("  SKIP  no C locale here")
            return
        # locale.getencoding() is Python 3.11's; on 3.10 getpreferredencoding(False) is the same outside UTF-8 mode
        encoding = (locale.getencoding() if hasattr(locale, "getencoding") else locale.getpreferredencoding(False))
        strict = "utf" not in encoding.lower() and not sys.flags.utf8_mode
        print(f"  (the default encoding is now {encoding}{'' if strict else ': a weak check'})")
        with tempfile.TemporaryDirectory() as td:
            c = report.Case("t", "/tmp/x.mp4")
            c.identified({10: "agent: the θ of the line → 5°"}, 1)
            prefix = str(Path(td) / "t")
            try:
                c.write(prefix)
                md = Path(prefix + "_case.md").read_text(encoding="utf-8")
                back = report.Case.load(prefix + "_case.json")
                check("θ of the line → 5°" in md and back.tag == "t", "the case report is written and read back as UTF-8")
            except (UnicodeEncodeError, UnicodeDecodeError) as ex:
                check(False, "the case report is written and read back as UTF-8", str(ex)[:100])
            ms = mark.MarkSet("t", "/tmp/x.mp4", 30.0)
            ms.add("object", 5, 1.0, 2.0, how="agent: θ")
            p = Path(td) / "t_marks.json"
            try:
                ms.save(p)
                again = mark.MarkSet("t", "/tmp/x.mp4", 30.0)
                again.load(p)
                check(again.how_of("object", 5) == "agent: θ", "so are the marks", again.how_of("object", 5))
            except (UnicodeEncodeError, UnicodeDecodeError) as ex:
                check(False, "so are the marks", str(ex)[:100])
        try:
            recs = catalog.ShippedCatalog().videos()
            accents = sum(1 for r in recs for v in r.values() if isinstance(v, str) and any(ord(ch) > 127 for ch in v))
            check(len(recs) > 100 and accents > 50, "the shipped catalog reads, its accents intact", f"{len(recs)} records, {accents} with accents")
        except UnicodeDecodeError as ex:
            check(False, "the shipped catalog reads, its accents intact", str(ex)[:100])
    finally:
        locale.setlocale(locale.LC_CTYPE, was)


# ---------------------------------------------------------------- a name that is also a folder's
def test_a_folder_named_like_a_video_is_not_the_video():
    """Every command writes to ./<tag>, and on a Mac's or Windows' disk, where case is not told apart, the `pr44`
    folder `mcdonald look PR44` made is also `PR44`: the next command, `mcdonald mark PR44 ...`, was given the folder
    as its video and stopped ("PR44 is not a video ffmpeg can read: Is a directory"), and so did the exercises'
    second step (found 2026-10-21 on Linux, where the folder had the name's own case). A folder is never the video:
    the name is looked up in the catalog, and a folder that is no video's name is said to be a folder."""
    print("\nclip: a folder named like a video is not the video")
    import os
    import tempfile
    from mcdonald import catalog, clip
    was, here = catalog.active(), os.getcwd()
    with tempfile.TemporaryDirectory() as td:
        try:
            os.chdir(td)
            catalog.use(catalog.ShippedCatalog())
            fetched = []
            for name, folder in (("PR23", "PR23"), ("pr44", "pr44")):    # the name's own case: what a Mac's disk does for either
                Path(folder).mkdir()
                path, tag, rec = clip.resolve(name, fetch=lambda rec, dest: fetched.append(dest) or dest)
                check(rec is not None and path == Path(rec["path"]) and tag == name.lower() and not path.is_dir(),
                      f"`{name}` beside a folder `{folder}` is the catalog's video, not the folder", f"{path} ({tag})")
            Path("a-folder").mkdir()
            try:
                clip.resolve("a-folder")
                said = "it was taken"
            except clip.Stop as ex:
                said = str(ex)
            check("is a folder, not a video" in said, "a folder that is no video's name is said to be a folder", said)
        finally:
            os.chdir(here)
            catalog.use(was)


# ---------------------------------------------------------------- a download that cannot start
def test_a_download_that_cannot_start_says_why():
    """No network, an address that does not answer, or a certificate Python cannot check (Python from
    python.org on a Mac, until its own command is run): the person is told which, in a sentence, and
    for the certificate what to do. `mcdonald setup` says the same sentence, from the same place."""
    print("\nstorage: a download that cannot start says why")
    import ssl
    import tempfile
    import urllib.error
    import urllib.request
    from mcdonald import setup_cli, storage

    def raising(err):
        def urlopen(*a, **k):
            raise err
        return urlopen
    real = urllib.request.urlopen
    cert = urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: "
                                                                "unable to get local issuer certificate (_ssl.c:1000)"))
    cases = [("certificate", cert, ("certificate", "Install Certificates.command" if sys.platform == "darwin" else "certifi")),
             ("no answer", urllib.error.URLError(ConnectionRefusedError(111, "Connection refused")), ("could not reach DVIDS", "Connection refused")),
             ("gone", urllib.error.HTTPError("https://x/v.mp4", 404, "Not Found", {}, None), ("answered 404",))]
    with tempfile.TemporaryDirectory() as td:
        dest = Path(td) / "v.mp4"
        for name, err, words in cases:
            urllib.request.urlopen = raising(err)
            try:
                storage.download("https://x/v.mp4", dest, 1000)
                got = None
            except storage.Unreachable as ex:
                got = str(ex)
            except Exception as ex:                                  # noqa: BLE001 -- the check says what came instead
                got = f"{type(ex).__name__}: {ex}"
            finally:
                urllib.request.urlopen = real
            check(got is not None and all(w in got for w in words) and "Traceback" not in got and "urlopen error" not in got
                  and not dest.with_name("v.mp4.part").exists() and not dest.exists(),
                  f"{name}: one sentence that says why, and nothing left on disk", got or "downloaded?")
    urllib.request.urlopen = raising(cert)
    try:
        ok, found, fix = setup_cli._can_download("https://x/v.mp4")
    finally:
        urllib.request.urlopen = real
    check(ok is False and found == "certificate not trusted" and fix == storage.certificate_fix(),
          "setup's certificate line is the same sentence", f"{found}: {fix[:60]}")


def test_checklist():
    """The checklist under the conclusion (Ravi, 2026-11-01; Jacob: each test "with a simple answer of the test result"):
    each test as a question in plain words with one of five answers and why in a line, read from the stages' fields,
    as the report's table and the window's card. A test that could not decide says "Can't tell", never "No"; a row's
    stage that did not run has no row; the paragraph is folded under the table, not gone."""
    print("\nthe checklist: each test, its answer in a word, and why")
    from mcdonald.report import ANSWERS, CANT, CHECKS, NO, NOT_YET, PARTLY, YES
    rows = lambda c: {r["key"]: r for r in c.checklist()}
    empty = report.Case("t", "/tmp/x.mp4")
    md = empty.markdown()
    check(empty.checklist() == [] and "| What was checked |" not in md and "No stage produced a result." in md,
          "a case with nothing measured has no checklist, and its paragraph stands where it was")

    def case(still=1.0, rate=103.0, against=True, beat=None, beats=True, verdicts=None, companion=None, reviewed=False,
             identified=None, rep=0, placed=("hand", None), analytic=None, no_power=(), how=None, **kin):
        c = report.Case("t", "/tmp/x.mp4")
        report.Found("survey", {}, fields=dict(repeated_frames=rep, transients=[])).into(c)
        tf = dict(frames=150, first=1, last=150, object_size_px=9.0, source="/tmp/x_track.csv")
        if placed is not None:                       # None: a case from before 2026-11-07, which recorded nothing of it
            tf.update(placed_by=placed[0], placed_said=placed[1])
        report.Found("track", {"frames": 150}, fields=tf).into(c)
        report.Found("verify", {"reviewed": (f"yes ({how})" if how else "yes") if reviewed else "NOT CONFIRMED"},
                     fields=dict(reviewed=reviewed)).into(c)
        per = dict(all=dict(median=rate, p16=rate, p84=rate, windows=5)) if against else {}
        # the step's own no-power above half the pairs, in its words (`layers.measure`; `Case.behind_held_still` keys on them)
        held = [("layers", f"the scene is held still on screen even over 30 frames in {still:.0%} of pairs: a background rate there is an "
                           "upper limit, not a measurement (a pattern on the sensor can hold it at zero)")] if still > 0.5 else []
        report.Found("layers", {}, fields=dict(tracked=True, px_per_s=per, over_track=dict(all=dict(median=rate, windows=5, read_share=1.0)) if against else {},
                                               held_still=dict(over_frames=5, share_of_pairs=1.0, again_over_frames=30, still_again_share=still, unmoved_share=0.0)),
                     no_power=held).into(c)
        band = dict(constant=False, v_min=(0.5, 17.0), v_max=(3.0, 240.0), band_err_px_per_s=6.0, v_mean_px_per_s=47.0, v_mean_err_px_per_s=0.1)
        pj = dict(closing=None, fits=False, misfit=5.0, jitter_px=0.3, rms=46.4, rms_const=67.0, rms_quad=28.2, straight_rms=23.3, straight_max=55.8,
                  T=0.8, t_z=5.8, t_z_err=0.1, t_z_band=None, psi_deg=None, depth=None, depth_none=None, n=150, t_first=0.0, t_last=5.0)
        pj.update(kin.pop("projective", {}))
        fields = dict(v_px_per_s=rate, uniform=False, fit=dict(n=150, held=False), fps=30.0, band=band, missing=["k (angular scale)", "R (range)"],
                      turn=dict(how="sagitta", turned=True, bent=True, r_turn_over_D=24.0, r_turn_over_D_low=22.5, width_px=9.0, sagitta_px=76.3,
                                sagitta_err_px=2.7, length_px=362.0, pi_L=0.042, swings=None, ellipse=None, rms_quad_px=28.2), projective=pj)
        fields.update(kin)
        report.Found("kinematics", {"v_px": f"{rate:.0f} px/s"}, fields=fields).into(c)
        report.Found("scale", {}, fields=dict(k_px_per_rad=kin.get("k"), k_from="ASSUMED from a field of view" if kin.get("k") else None)).into(c)
        if beat is not None:
            report.Found("flicker", {}, fields=dict(beats=beats, beat={"object": beat} if beat else {}, blink={"object": dict(train=False, shared=False)},
                                                    tau={"object": dict(route=None, why="its size held, 5.0 px in radius: no trend in it stands out")},
                                                    **({"analytic": {"object": analytic}} if analytic else {})),
                         no_power=list(no_power)).into(c)
        if verdicts is not None:
            report.Found("integrity", dict(object_verdicts=verdicts), fields={}).into(c)
        report.Found("tether", dict(finding="x"), fields=dict(finding="x", r_max=40.0, companion=companion,
                                                           swing=dict(swings=False) if companion else None)).into(c)
        if identified:
            c.identified(identified, 2)
        return c

    bird = dict(hz=7.8, amplitude=0.25, comes_back=True, first=1, last=150, lookalike=[dict(source="sky lantern")])
    c = case(beat=bird, verdicts={"cadence": "NO POWER", "smear": "INCONCLUSIVE"}, companion=dict(sign="bright", r_over_size=6.9, direction_deg=76.0))
    got = rows(c)
    want = {"video": NO, "camera": CANT, "moves": CANT, "straight": NO, "closing": CANT, "beat": YES, "lookalike": YES, "flash": NO, "with": YES,
            "added": CANT, "real": NO, "chosen": YES, "checked": NOT_YET}         # moves: Yes until decision 8 (2026-11-22)
    check(list(got) == list(want) and all(got[k]["answer"] == a for k, a in want.items()) and all(r["answer"] in ANSWERS for r in got.values())
          and all(r["test"] == CHECKS[r["key"]] and r["said"] and r["stage"] for r in got.values()),
          "PR135's shape: the rows in their fixed order -- the video, the camera (Can't tell: its picture held still on screen), the motion, "
          "the beat, the company, whether it was added, a real speed, the person's part -- each answered in a word, with why",
          str({k: r["answer"] for k, r in got.items()}))
    # the camera's row never answers No (0.4.2): a picture that held still on screen is the layers step's own no-power -- a camera
    # following the object over an empty sky and a still camera over a slow scene both give it -- so the row agrees with the first
    # line's "as the camera held it" (0.4.1 said No there, on ten of the fourteen reference cases)
    cam = {s_: rows(case(still=s_))["camera"] for s_ in (1.0, 0.93, 0.7, 0.5, 0.3, 0.0)}
    check(cam[1.0]["answer"] == CANT and cam[1.0]["said"] == "the picture behind the object held still on screen (in 100% of the frame pairs, even over "
          "30 frames), which a camera following it over an empty sky and a still camera over a slow scene both give, so whether the camera moved is not measured"
          and cam[0.93]["answer"] == CANT and cam[0.7]["answer"] == CANT and cam[0.7]["said"].startswith("the picture behind the object held still on screen in 70% "
          "of the frame pairs and moved across it in the rest;") and cam[0.7]["said"].endswith("so how much the camera moved is not measured")
          and cam[0.5]["answer"] == PARTLY and cam[0.3]["answer"] == PARTLY and cam[0.0]["answer"] == YES and NO not in {r["answer"] for r in cam.values()},
          "the camera's row: Can't tell wherever the picture behind the object held still on screen (the layers step's no-power, above half the pairs, "
          "the first line's 'as the camera held it'), with the moved share where there is one; Partly at half or under; Yes where the background moved; "
          "never No", str({k: v["answer"] for k, v in cam.items()}))
    check(got["beat"]["said"] == "7.8 times a second, the rate of a wingbeat: its own rhythm, not the video's"
          and got["lookalike"]["said"].startswith("a tumbling body or a blinking light would beat too; a sky lantern's flame")
          and got["straight"]["said"] == "its speed ran from 17 to 240 pixels a second, and its path bends"
          and got["moves"]["said"] == "about 103 pixels a second across the picture, but the picture behind it held still on screen, so "
                                      "its motion against the background is not measured"
          and got["with"]["said"] == "a bright feature 6.9 object widths away moves with it, at a steady angle (no swing)"
          and got["added"]["said"] == "none of the 2 checks could decide on this video"
          and got["real"]["said"] == "it needs the camera's field of view and the distance to the object"
          and got["checked"]["said"].startswith("until then, every number about the object is not yet sure"),
          "each row's line says the number and what it rests on, in plain words")
    md = c.markdown()
    i, j, k = md.index("## Conclusion"), md.index("| What was checked | Answer | In short |"), md.index("<details><summary>The reasoning, in one paragraph</summary>")
    check(i < j < k < md.index("## Summary of variables") and md[j:k].count("| **") == len(got) and "| **Not yet** |" in md
          and c.bottom_line() in md[k:md.index("</details>", k)] and md.index(f"**{c.conclusion()[0]}.**") < j,
          "the report: the conclusion's sentence, then the table, one row a test, then the paragraph folded under it")
    plain = " ".join(x for r in got.values() for x in (r["test"], r["said"]))
    check(not any(f" {w} " in f" {plain} " for w in ("px", "clip", "px/s", "thing", "isotropic", "rms", "detector")),
          "the questions and the lines use none of the trade's words, and name the object or a feature, never a thing "
          "(sciencespeak's mcdonald glossary, the standard since 2026-11-07)", plain[:80])
    flock = case(beat=bird)
    report.Found("groups", {}, fields=dict(several=True, members_followed=6, rigid=False)).into(flock)
    one = case(beat=bird)
    report.Found("groups", {}, fields=dict(several=False, rigid=None)).into(one)
    check(rows(flock)["single"]["answer"] == NO and rows(flock)["single"]["said"] == "6 objects move together, changing places as a flock does"
          and rows(one)["single"]["answer"] == YES and rows(flock)["single"]["test"] == "Is it a single object?",
          "a group: so many objects move together, and whether they keep their places, said with the count",
          rows(flock)["single"]["said"])
    # a test that cannot decide says so; a change of speed on a camera that moved says so
    moved = rows(case(still=0.0, against=False, beat=dict(hz=7.8, amplitude=0.25, comes_back=True, shaken=dict(px=0.4))))
    check(moved["camera"]["answer"] == YES and moved["moves"]["answer"] == CANT and "rate against the background was not measured" in moved["moves"]["said"]
          and moved["straight"]["answer"] == NO and moved["straight"]["said"].endswith("(the camera moved, so some of this may be its motion)")
          and moved["beat"]["answer"] == CANT and "the whole picture shakes at that rate" in moved["beat"]["said"] and "lookalike" not in moved,
          "a camera that moved: the object's rate against the background not measured is Can't tell, a bend may be the camera's, "
          "and a beat the shake could make names nothing to beat like it", str({k: moved[k]["answer"] for k in ("camera", "moves", "straight", "beat")}))
    part = rows(case(still=0.5, beat=dict(hz=7.1, amplitude=0.2, comes_back=False, first=300, last=359)))
    faint = rows(case(beat=dict(hz=7.1, amplitude=0.03, comes_back=True, first=1, last=150)))
    slow = rows(case(beat=dict(hz=1.0, amplitude=0.3, comes_back=True, first=1, last=150)))
    none = rows(case(beat={}, beats=False))
    check(part["camera"]["answer"] == PARTLY and part["beat"]["answer"] == PARTLY and "in one stretch only, frames 300–359" in part["beat"]["said"]
          and faint["beat"]["answer"] == PARTLY and "by only 3% of its brightness" in faint["beat"]["said"]
          and faint["beat"]["said"].endswith("% that about 1 in 100 known aircraft, drones and helicopters reach")
          and slow["beat"]["answer"] == NO and "slower than a wingbeat" in slow["beat"]["said"] and "lookalike" not in slow
          and none["beat"]["answer"] == NO and none["beat"]["said"] == "no rhythm of its own stands out above the background beside it",
          "a beat in one stretch or too faint is Partly, one outside a wingbeat's band or none at all is No",
          str([x["beat"]["answer"] for x in (part, faint, slow, none)]))
    # a "No" only where a bird's beat would have shown (2026-11-07): the track's own power at the floor, `flicker.analytic`'s
    # with_floor; and a refusal is never a No, even with a peak measured on the way (2 + 5 tracks of the labelled set read No)
    deaf = rows(case(beat={}, beats=False, analytic=dict(amplitude=0.05, with_floor=0.12)))
    heard = rows(case(beat={}, beats=False, analytic=dict(amplitude=0.03, with_floor=0.05)))
    white = rows(case(beat={}, beats=False, analytic=dict(amplitude=0.11, with_floor=None)))
    refused = rows(case(beat=dict(hz=2.9, amplitude=0.19, comes_back=True, first=1, last=150), beats=None,
                        no_power=[("beat", "the background beside it beats at the same frequency")]))
    check(deaf["beat"]["answer"] == CANT and deaf["beat"]["said"] == "no rhythm of its own stands out, but this track is too noisy to show a "
          f"bird's: a beat would need 12% of its brightness to be found three times in four, and a bird is named from {100 * report.BIRD_FLOOR:g}%"
          and heard["beat"]["answer"] == NO and white["beat"]["answer"] == CANT
          and refused["beat"]["answer"] == CANT and refused["beat"]["said"] == "the background beside it beats at the same frequency"
          and "lookalike" not in refused,
          "no beat on a track that could not have shown a bird's (its power at the floor) is Can't tell, with the amplitude it would need; "
          "one that could is No; a refusal with a peak measured is Can't tell, in the stage's words",
          str([x["beat"]["answer"] for x in (deaf, heard, white, refused)]))
    # the band the beat test covered, said where the stage recorded it (the maintainer's decision of 2026-11-17, "say the
    # band in words"): `top_hz`, and `pictures` with whether its frames were read as a cadence. The cases above record
    # neither, as a case from before does, and their rows are held above to the words they had. With the record: the
    # whole band of a video whose clock is its frame rate; and for 10 pictures a second shown at 30, the band cut short
    # at 4.0 Hz, that faster rhythms were not looked for, and why. The answer in a word is the same either way
    was = "no beat reaches 3 times what the background beside it does"

    def banded(top, pic, **kw):
        c = case(beat={}, beats=False, **kw)
        c.stages["flicker"]["fields"].update(top_hz=top, pictures=pic, finding=was)
        return c
    slow_pic = dict(rate=10.0, held=2 / 3, top_hz=4.0, holds="cadence", cadence=True, slope=2 / 3, every=[2, 3])
    whole = banded(12.0, dict(rate=30.0, held=0.0, top_hz=12.0, holds="none", cadence=False))
    cut, cut_deaf = banded(4.0, slow_pic), banded(4.0, slow_pic, analytic=dict(amplitude=0.05, with_floor=0.12))
    before = banded(4.0, dict(rate=10.0, held=2 / 3, top_hz=4.0))          # no word for how its pictures fall: before 2026-10-29
    why = ("Faster rhythms, up to 12.0 times a second at this frame rate, were not looked for. 67% of the frames nearly repeat the "
           "one before in a steady pattern (2 of every 3), so the picture is new only 10.0 times a second. A source that delivers "
           "pictures at that rate does this. So does compression that copies a still scene from frame to frame, and then the "
           "object's own picture may still be new on every frame. The test cannot tell which, so a rhythm faster than 4.0 times "
           "a second may have gone unseen")
    check(rows(whole)["beat"]["said"] == "no rhythm of its own between 1.5 and 12.0 times a second stands out above the background beside it"
          and rows(cut)["beat"]["said"] == "no rhythm of its own between 1.5 and 4.0 times a second stands out above the background "
                                           "beside it. " + why
          and rows(cut_deaf)["beat"]["said"] == "no rhythm of its own between 1.5 and 4.0 times a second stands out, but this track is "
                                                "too noisy to show a bird's: a beat would need 12% of its brightness to be found three "
                                                f"times in four, and a bird is named from {100 * report.BIRD_FLOOR:g}%. " + why
          and rows(before)["beat"]["said"] == "no rhythm of its own stands out above the background beside it"
          and [rows(x)["beat"]["answer"] for x in (whole, cut, cut_deaf, before)] == [NO, NO, CANT, NO]
          and [rows(x)["beat"]["kind"] for x in (whole, cut, cut_deaf, before)] == ["none", "none", "deaf", "none"]
          and whole.reasons() == case(beat={}, beats=False).reasons() == cut.reasons(),
          "the beat row says the band the test covered where the stage recorded it: the whole band; or the band cut short, that "
          "faster rhythms were not looked for, and why; a case that records none says what it said. The answers do not move",
          rows(cut)["beat"]["said"][:150])
    beat_row = lambda c: {r[0]: r[3] for r in c.summary()}["brightness beat"]
    cut.stages["flicker"]["fields"]["finding"] = beat_row(cut)                # a case measured since: its finding says its band
    check(beat_row(whole) == was + "; a beat was listened for between 1.5 and 12.0 Hz"
          and beat_row(cut).startswith(was + "; a beat was listened for between 1.5 and 4.0 Hz only. Faster beats, up to the 12.0 Hz "
                                             "this frame rate could carry, were not listened for.")
          and beat_row(cut).endswith("The stage cannot tell which, so a beat faster than 4.0 Hz may have gone unheard")
          and beat_row(cut).count("a beat was listened for between") == 1 and beat_row(before) == was
          and f"| {rows(whole)['beat']['said']} |" in whole.markdown(),
          "and the measurements' row gives the stage's finding its band, once, for a case measured before the finding had one",
          beat_row(whole))
    # a real speed: what the four unknowns allow
    full = rows(case(k=1884.0, range_m=1000.0, omega_rad_per_s=2.27, relative_speed_m_per_s=2300.0))
    far = rows(case(k=1884.0, omega_rad_per_s=2.27))
    ship = rows(case(scale_bar_m_per_s=115.0))
    check(full["real"]["answer"] == YES and full["real"]["said"].startswith("about 2300 m/s relative to the camera") and full["real"]["said"].endswith("so this is too)")
          and far["real"]["answer"] == PARTLY and "about 130° a second" in far["real"]["said"]
          and ship["real"]["answer"] == PARTLY and ship["real"]["said"].startswith("at most about 115 m/s across the line of sight, if it is no farther"),
          "a real speed is Yes with a scale and a distance (a guessed field of view said so), Partly with one of them or a thing of known size",
          str([x["real"]["said"][:40] for x in (full, far, ship)]))
    # whether it was added, who chose the object, and the track looked at
    flag = rows(case(verdicts={"cadence": "FLAG", "smear": "PASS"}))
    passed = rows(case(verdicts={"cadence": "NO POWER", "smear": "PASS"}))
    agent = rows(case(identified={1: "agent: the disc that moves", 150: "agent: the disc that moves"}))
    looked = rows(case(reviewed=True))
    # who placed the track, only as far as it is known (2026-11-07): a track file given alone that says nothing of it is Can't
    # tell -- 29 of the 31 reference objects said "a person placed the marks on the frames by hand" from `run --track`
    linked, filed, said_not = rows(case(placed=("hand", "linked"))), rows(case(placed=(None, None))), rows(case(placed=("not by hand", "agent: from a paper")))
    before_track, before_marks = case(placed=None), case(placed=None)
    before_track.commands, before_marks.commands = ["mcdonald run x.mp4 --track x_track.csv"], ["mcdonald run x.mp4 --marks x_marks.json"]
    check(got["chosen"]["said"] == "a person placed the marks on the frames by hand" and linked["chosen"]["answer"] == YES
          and linked["chosen"]["said"] == "a person placed marks on the object by hand, and the computer linked the track between them"
          and filed["chosen"]["answer"] == CANT and filed["chosen"]["said"] == "the track was read from a file, x_track.csv, that does not say who "
          "or what placed its points" and said_not["chosen"]["answer"] == NO and "(agent: from a paper)" in said_not["chosen"]["said"]
          and rows(before_track)["chosen"]["answer"] == CANT and rows(before_marks)["chosen"]["answer"] == YES,
          "who chose the object: Yes from hand marks (linked or not), No where the track file says not a hand's, Can't tell where nothing "
          "says -- a case from before read from its run command (--marks a hand's, --track alone not known)",
          str([x["chosen"]["answer"] for x in (linked, filed, said_not, rows(before_track), rows(before_marks))]))
    early, asked, after = (rows(case(reviewed=True, how=h))["checked"] for h in ("--i-looked", "asked with the sheet on the screen",
                                                                                  "looked at afterwards, and said so in the window"))
    check(early["answer"] == asked["answer"] == after["answer"] == YES and "before this run drew its track sheet" in early["said"]
          and "an earlier run's sheet" in early["said"] and asked["said"].startswith("the track sheet was looked at when it was shown")
          and after["said"].startswith("the track sheet was looked at after the report was written"),
          "the sheet looked at says what was looked at, and when: `run --i-looked` is said before this run draws its sheet", early["said"])
    drawn = rows(case(verdicts={"layer order: symbology": "FLAG", "smear": "PASS"}))
    check(flag["added"]["answer"] == report.INCONSISTENT and flag["added"]["said"] == "1 of the 2 checks say it behaves like something laid "
          "over the picture: cadence; no check has been tested on a real insert"
          and drawn["added"]["said"].endswith("; no check has been tested on a real insert, and the layer order's has flagged a line of birds")
          and passed["added"]["answer"] == report.CONSISTENT and passed["added"]["said"] == "1 of the 2 checks could decide on this video, and it "
          "passes; the rest could not; no check has been tested on a real insert"
          and flag["added"]["test"] == "Is it consistent with the camera's own picture, rather than added afterwards?",
          "integrity's row says agreement, not Yes or No (2026-11-07, Dx7): Inconsistent where a check flags it, Consistent where those that "
          "could decide pass, each with the checks' untested limit and, for layer order, its known false flag", flag["added"]["said"])
    check(agent["chosen"]["answer"] == NO and agent["chosen"]["said"].startswith("an AI agent placed the marks, not a person")
          and looked["checked"]["answer"] == YES and "| **Yes** | the track sheet was looked at" in case(reviewed=True).markdown(),
          "marks an agent placed say so; the sheet looked at turns Not yet to Yes")
    # what the conclusion rests on (E7) and how sure it is (S17), session 18 (2026-11-07)
    from mcdonald import controls
    w = controls.weigh("named", "stage", report.BIRD_FLOOR)
    rs = c.reasons()
    check([r["key"] for r in rs] == ["beat", "lookalike"] and rs[0]["premise"] and rs[0]["weight"] == "for a bird"
          and rs[0]["lr"] == round(w["lr"], 3) and rs[0]["said"].startswith(report.Case.BEAT_LEAD["named"])
          and w["said"] in rs[0]["said"] and rs[0]["said"].endswith(report.Case.ONE_CURVE)
          and rs[1]["weight"] == "none" and "carries no weight" in rs[1]["said"],
          "a bird named: the beat first, weighed once on the labelled set (how many times as common on birds), then what else could "
          "beat so, which nothing weighs", " / ".join(r["said"][:60] for r in rs))
    heard = case(beat={}, beats=False, analytic=dict(amplitude=0.03, with_floor=0.05))
    ship_c = case(scale_bar_m_per_s=115.0)
    flagged = case(beat={}, beats=False, analytic=dict(amplitude=0.03, with_floor=0.05), verdicts={"cadence": "FLAG", "smear": "PASS"})
    nophys, sub, fl = heard.reasons(), ship_c.reasons(), flagged.reasons()
    check(nophys[0]["key"] == "real" and nophys[0]["premise"] and nophys[0]["said"].startswith("No real speed: it needs")
          and nophys[1]["key"] == "beat" and nophys[1]["weight"] == "against a bird" and not nophys[1]["premise"]
          and sub[0]["key"] == "real" and sub[0]["weight"] == "bound" and "follows by arithmetic" in sub[0]["said"]
          and [r["key"] for r in fl] == ["real", "beat", "added"] and fl[2]["said"].startswith("Not consistent with the camera's own picture")
          and len(fl) <= 4 and report.Case("t", "/tmp/x.mp4").reasons() == [],
          "no bird named: the label's own reason first (no real speed; a speed bounded by arithmetic), then the beat's 'No' weighed "
          "against a bird, then integrity, which nothing weighs; at most four; none where nothing was concluded",
          " / ".join(r["key"] + ":" + r["weight"] for r in fl))
    g = c.grade()
    unknown, looked_g, sure = case(beat=bird, placed=(None, None)), case(beat=bird, reviewed=True), case(beat=bird, reviewed=True)
    faint_g = case(beat=dict(bird, amplitude=0.1), reviewed=True, analytic=dict(amplitude=0.02, with_floor=0.03, sigma=0.2, frames=150))
    short = case(beat=bird, reviewed=True)
    short.stages["track"]["fields"]["frames"] = 100
    level = lambda x: x.grade()["level"]
    check(g["level"] == "Moderate" and [d["concern"] for d in g["domains"]] == ["serious", "none", "none", "none"]
          and g["said"] == "How sure: moderate. Nobody has said they looked at the track sheet."
          and level(unknown) == "Low" and "who picked the object is not recorded" in unknown.grade()["said"]
          and level(sure) == "High" and level(faint_g) == "Moderate" and "may be under the" in faint_g.grade()["said"]
          and level(short) == "Moderate" and "too few of them" in short.grade()["said"]
          and report.Case("t", "/tmp/x.mp4").grade() is None and report.Case.GRADE_LEVELS == ("High", "Moderate", "Low", "Very low"),
          "the grade: down one for each serious concern -- the track not looked at (very serious with who chose the object not "
          "recorded), a beat whose own error reaches under the floor, a track shorter than the labelled ones -- and high where "
          "none; none where nothing was concluded", f"{g['level']}, {level(unknown)}, {level(sure)}, {level(faint_g)}, {level(short)}")
    md = c.markdown()
    check(md.index(f"**{c.conclusion()[0]}.**") < md.index("*How sure: moderate.") < md.index("What it rests on, the heaviest first:")
          < md.index("| What was checked |") and "1. " + rs[0]["said"] in md,
          "the report: the conclusion, how sure it is, what it rests on, then the checklist")
    # coming or going: a tau from its size, a path that fits an approach, a bound, or its size held
    tau = case(beat=bird); tau.stages["flicker"]["fields"]["tau"] = {"object": dict(route="looming", tau_s=2.0, tau_err_s=0.3)}
    approach = rows(case(projective=dict(closing=True, fits=True, T=0.8, misfit=1.0)))
    bound = rows(case(projective=dict(closing=False, fits=True, misfit=1.0, depth=dict(rate_max_per_s=0.01))))
    check(rows(tau)["closing"]["answer"] == YES and "about 2.0 s after its last frame" in rows(tau)["closing"]["said"]
          and approach["closing"]["answer"] == YES and "fits a straight approach" in approach["closing"]["said"]
          and bound["closing"]["answer"] == NO and bound["closing"]["said"].startswith("not by more than 1.0 % of its distance a second")
          and rows(case(beat=bird))["closing"]["answer"] == CANT and "its size held along the track" in rows(case(beat=bird))["closing"]["said"]
          and rows(case())["closing"]["answer"] == CANT and rows(case())["closing"]["said"].startswith("its path fits a straight line at a steady speed only roughly"),
          "coming or going: Yes from its size or a path that fits an approach, No as a bound, Can't tell where its size held or its path "
          "fits only roughly", str([x["closing"]["answer"] for x in (rows(tau), approach, bound, rows(case(beat=bird)), rows(case()))]))


def test_controls_weights_and_plot():
    """The labelled infrared set as the report's control population (session 18, 2026-11-07): the packaged table
    (`controls_beat.csv`) against the data folder's whole table where it is there, the beat row's answers weighed on it
    -- a bird named on 29 of 125 birds and on none of the 307 others at 8 % since 2026-11-17 (35.6 times as common on
    birds under the stage's rule when the set was run, 63.9 under the paper's), the old "No"'s two halves 0.41 and 4.6 --
    the screening words, and the discriminant plot drawn in the house style with nothing over a line (S20)."""
    print("\nthe control population: the labelled infrared set's weights, the screening words and the plot")
    import csv as _csv
    import os
    import tempfile
    from mcdonald import controls, figures
    rows = controls.tracks()
    check(len(rows) == 432 and sum(r["bird"] for r in rows) == 125 and len({r["clip"] for r in rows}) == 365,
          "the packaged table: 432 tracks, 125 birds, 365 clips")
    src = Path(os.environ.get("MCDONALD_DATA", "/models/data/mcdonald")) / "controls" / "svanstrom_tracks.csv"
    if src.exists():
        with tempfile.TemporaryDirectory() as td:
            controls.make(src, Path(td) / "t.csv")
            same = (Path(td) / "t.csv").read_bytes() == controls.TABLE.read_bytes()
        check(same, "the packaged table is the data folder's whole table, cut (`python3 -m mcdonald.controls` remakes it)")
    else:
        print(f"  SKIP  the data folder's table ({src})")
    got = {(k, rule): controls.weigh(k, rule, 0.08) for k in controls.KINDS for rule in controls.RULES}
    r3 = lambda x: round(x, 2)
    # the record remade on 2026-11-13/14 (N3's revision; the held pictures' cadence read in blocks): IR_DRONE_059's 10-Hz
    # "bird" left the named non-birds (2 -> 1 of 307 under the stage's rule at 8 %, so its ratio 35.6 -> 71.2) and
    # IR_BIRD_035 left the refused for no beat (the noisy track's ratio 4.48 -> 4.62); the paper's rule had 1 already.
    # And on 2026-11-17 (the track's own jitter, method section 69): IR_HELICOPTER_043's 2.09-Hz "bird" at 21 %, the last
    # non-bird named at 8 %, is its track's (1 -> 0 of 307 under either rule: no ratio, and the words say "none of the
    # others"), and is a "No" with power (0.42 -> 0.41). At the report's own floor, 7 %, IR_HELICOPTER_024's 7.8 % is
    # still named: 73.7 times (stage) and 66.3 (paper), where they were 36.8 and 33.2
    at7 = {rule: controls.weigh("named", rule, 0.07) for rule in controls.RULES}
    check(math.isinf(got["named", "stage"]["lr"]) and got["named", "stage"]["birds"] == [29, 125] and got["named", "stage"]["others"] == [0, 307]
          and math.isinf(got["named", "paper"]["lr"]) and got["named", "paper"]["others"] == [0, 307] and got["named", "stage"]["weight"] == "for"
          and "29 of 125 birds gave this answer and none of the 307 aircraft, drones and helicopters did" in got["named", "stage"]["said"]
          and r3(at7["stage"]["lr"]) == 73.68 and at7["stage"]["others"] == [1, 307] and round(at7["paper"]["lr"], 1) == 66.3
          and "about 74 times as common on birds" in at7["stage"]["said"]
          and r3(got["none", "stage"]["lr"]) == 0.41 and got["none", "stage"]["weight"] == "against"
          and r3(got["deaf", "stage"]["lr"]) == 4.62 and got["refused", "stage"]["weight"] == "none"
          and got["once", "stage"]["weight"] == "no power" and got["shaken", "stage"]["weight"] == "no power",
          "at 8 %: a bird named on 29 of 125 birds and on none of the others; at 7 %, 73.7 (stage) and 66.3 (paper) times as common on "
          "birds; a 'No' with power 0.41; a track too noisy to show a bird's beat 4.6 (why the row says Can't tell there); a refusal "
          "about as common on both; one stretch and the shake too few to weigh",
          str({k: r3(v["lr"]) for k, v in got.items() if k[1] == "stage"}) + f"; at 7 %: {r3(at7['stage']['lr'])}, {r3(at7['paper']['lr'])}")
    s1, s2 = controls.screen(7.8, 0.075, "stage", 0.08), controls.screen(7.8, 0.15, "stage", 0.08)
    check(s1 and s1["others"] == [2, 20] and "not screened out" in s1["said"] and "consistent with the birds" in s1["said"]
          and s2 and s2["others"][0] == 0 and "None of the 288 others the test could judge beat so strongly" in s2["said"] and "up to 1.0 in 100" in s2["said"]
          and controls.screen(1.0, 0.3, "stage", 0.08) is None,
          "the screening words rest on the plot's populations: consistent with the birds, the others not screened out while any "
          "reach it (a helicopter's 7.8 %), screened out with the exact bound where none does (15 %: until 2026-11-17 a helicopter's "
          "21 % reached it, a beat that was its track's); nothing said outside a wingbeat's rate", (s1["said"] if s1 else "") + " | " + (s2["said"] if s2 else ""))
    figures.CLASHES.clear()
    with tempfile.TemporaryDirectory() as td:
        path = figures.beat_controls(f"{td}/t_controls.png", [(7.8, 0.25)], "stage", 0.08)
        drawn = Path(path).exists() and Path(path).stat().st_size > 20000
    check(drawn and not figures.CLASHES, "the discriminant plot drawn in the house style, nothing over a line", str(figures.CLASHES[:2]))


def test_track_placed():
    """Who placed a track given alone (`run --track`), from its own first lines (2026-11-07): linked from hand marks, a marks
    file's hand marks, marks that were not a hand's (an agent's, typed, snapped), `share make`'s agent's track, or nothing
    said -- the checklist's "chosen" row says only what the file says."""
    print("\nwho placed a track given alone, from its own first lines")
    from mcdonald import stages
    import tempfile
    heads = {"linked": ("# automatic track on x.mp4, linked from hand marks by mcdonald.autolink\n", ("hand", "linked")),
             "agent": ("# automatic track on x.mp4, linked from marks by mcdonald.autolink\n# the marks on frames 1, 5 were NOT placed "
                       "by a hand on the frame -- agent: from the paper's track p.csv\n", ("not by hand", "agent: from the paper's track p.csv")),
             "marks": ("# hand marks (object) on x.mp4, placed with `mcdonald mark`\n", ("hand", None)),
             "typed": ("# marks (object) on x.mp4, placed with `mcdonald mark`\n# 2 of 2 are NOT hand positions: see the `how` column.\n",
                       ("not by hand", "")),
             "share": ("# A: track from p.csv, written by mcdonald share make\n", ("not by hand", "an agent's track, made into marks by share make")),
             "plain": ("", (None, None)), "other": ("# the paper's track, frames 3755-3880\n", (None, None))}
    got = {}
    with tempfile.TemporaryDirectory() as td:
        for k, (head, _) in heads.items():
            f = Path(td) / f"{k}.csv"
            f.write_text(head + "frame,x_px,y_px\n1,10.0,10.0\n2,11.0,10.0\n", encoding="utf-8")
            got[k] = stages.track_placed(f)
        got["missing"] = stages.track_placed(Path(td) / "none.csv")
    want = {k: w for k, (_, w) in heads.items()}
    want["missing"] = (None, None)
    check(got == want, "linked from hand marks or a marks file's hand marks: a hand's; marks not a hand's or share make's agent's track: not; "
          "a file that says nothing (or is not there): not known", str({k: v for k, v in got.items() if v != want[k]}))


def test_house_figure_style():
    """The house figure style (Jacob, 2026-11-07, after his EBM/THAI paper, with his changes): every axes a full black box
    with the ticks in on its sides and no grid, the axis labels bold, the titles short and on one line, and no text over a
    line -- held on the report's figures drawn from made-up data, by what `figures.save` saw of each figure."""
    print("\nthe house figure style: the box, the ticks, bold labels, short titles, no text over a line")
    import tempfile
    from mcdonald import figures, kinematics as kin
    seen, before = [], len(figures.CLASHES)
    real = figures.save

    def spy(fig, path, *a, **k):
        out = real(fig, path, *a, **k)
        for ax in fig.axes:
            if not ax.axison or getattr(ax, "_colorbar", None) is not None:
                continue
            tp = ax.xaxis.get_tick_params(which="major")
            seen.append(dict(file=Path(str(path)).name, box=all(sp.get_visible() for sp in ax.spines.values()),
                             ticks_in=tp.get("direction", "in") == "in",
                             grid=any(g.get_visible() for g in ax.get_xgridlines() + ax.get_ygridlines()),
                             bold=all(lab.get_fontweight() in ("bold", 700) for lab in (ax.xaxis.label, ax.yaxis.label)
                                      if lab.get_text()),
                             titles=[t.get_text() for t in (ax.title, ax._left_title, ax._right_title) if t.get_text()]))
        return out
    figures.save = spy
    try:
        rng = np.random.default_rng(3)
        fps = 30.0
        t = np.arange(150) / fps
        track = {i + 1: (100 + 90 * t[i] + 20 * np.sin(2 * t[i]) + rng.normal(0, 0.3), 300 - 40 * t[i] + rng.normal(0, 0.3))
                 for i in range(len(t))}
        band, series = kin.speed_band(track, fps)
        with tempfile.TemporaryDirectory() as td:
            figures.speed_band(Path(td) / "t_speed.png", series, band, fps)
            figures.size_speed(103.0, 9.0, 1280, Path(td) / "t_size_speed.png", bird=True)
            figures.size_speed(4269.0, 21.0, 1920, Path(td) / "t_size_speed_k.png", k=1884.0, fov=54.0, R_max=3000.0)
            reg = kin.admissible_region(2.27, k=1884.0, p_px=21.0, R_min=100.0, R_max=3000.0, tau_s=2.0)
            figures.admissible(Path(td) / "t_admissible.png", reg, k=1884.0, p_px=21.0)
            fig, _ = figures.relspeed_fan(2.27)
            figures.save(fig, Path(td) / "t_relspeed.png", quiet=True)
    finally:
        figures.save = real
    files = sorted({x["file"] for x in seen})
    check(len(files) == 5 and all(x["box"] and x["ticks_in"] and not x["grid"] and x["bold"] for x in seen),
          "each axes of the five is a full box with the ticks in, no grid, its axis labels bold",
          "; ".join(f"{x['file']}: box {x['box']}, in {x['ticks_in']}, grid {x['grid']}, bold {x['bold']}" for x in seen
                    if not (x["box"] and x["ticks_in"] and not x["grid"] and x["bold"]))[:200])
    long_ = [tt for x in seen for tt in x["titles"] if "\n" in tt or len(tt) > 60]
    check(not long_, "every title is a short name on one line; the finding is the caption's", "; ".join(long_)[:160])
    clashes = figures.CLASHES[before:]
    check(not clashes, "and no text crosses a line, overlaps other text or runs off the figure (Jacob: \"make sure text "
          "does not overlap with lines\")", "; ".join(f"{Path(p_).name}: {w}" for p_, w in clashes[:4]))
    import inspect
    letters = [n for n, f_ in inspect.getmembers(figures, inspect.isfunction)
               if any(f"\"({c})\"" in inspect.getsource(f_) for c in "abcdef")]
    check(not letters, "and no figure letters its panels (a), (b), (c): Jacob's text names a panel by its place", str(letters))


APPLE_COPY = dict(writer="apple", consumer=True)    # the ingest's history of an Apple export (`phone.history`), its line aside


def _phone_case(overlay=False, phone=None, held=True, under=None, beat_kind="none", history=APPLE_COPY, rate=21.0):
    """A drawn case in the shape of a lone point at night filmed hand-held on a phone (IDEAS AM4, AM5, AM7): the symbology
    step found no overlay (or, `overlay`, read a pointer by chroma as a military sensor's display has one), the layers
    step's frame pairs held the picture still on screen (`held`) or its blocks read the background moving (`under`:
    (read, blocks, most)), and the kinematics stage read a bend, a change of velocity and the ways of moving from the
    track, as it did on clip C (one of seven phone clips sent to the maintainer, 2026-11-20). Numbers are drawn, not the
    clip's."""
    c = report.Case("t", "/tmp/x.mov")
    c.clip = dict(width=1280, height=720, fps=30.0, fps_exact="30", n0=1, n1=200)
    ing = dict(n0=1, n1=200, width=1280, height=720)
    if phone is not None:
        ing["phone"] = phone
    if history is not None:
        ing["history"] = history
    report.Found("ingest", {}, fields=ing).into(c)
    report.Found("survey", {}, fields=dict(repeated_frames=0, transients=[])).into(c)
    sym = (dict(method="chroma", boresight=dict(x=640.0, y=360.0, how="coloured reticle")) if overlay else
           dict(method="none", boresight=dict(x=640.0, y=360.0, how="frame centre"), overlay=dict(drawn_share=0.0, least=0.001)))
    report.Found("symbology", {}, fields=sym).into(c)
    report.Found("track", {"frames": 200}, fields=dict(frames=200, first=1, last=200, object_size_px=9.0, placed_by="hand")).into(c)
    npw = []
    sc = None
    if under:
        read, blocks, most = under
        sc = dict(blocks=blocks, read=read, speed_px_frame=dict(median=2.4, min=2.1, max=2.9), velocity_px_frame=[1.2, -2.0], block_frames=60)
        npw = [("layers", "the templates found no motion of the scene even over 30 frames in 100% of pairs, but the scene moved under a "
                          f"pattern fixed on the sensor: whole blocks of frames read it at about 2 px a frame on {read} of {blocks} blocks "
                          "(method 41). A background rate from the pairs is the pattern's, not the scene's, so the object's rate "
                          "against the background is not measured")]
    elif held:
        npw = [("layers", "the scene is held still on screen even over 30 frames in 94% of pairs: a background rate there is an upper "
                          "limit, not a measurement (a pattern on the sensor can hold it at zero)")]
    still = 1.0 if under else 0.94
    report.Found("layers", {}, fields=dict(tracked=True, px_per_s={}, over_track={},
                                           held_still=dict(over_frames=5, share_of_pairs=1.0, again_over_frames=30,
                                                           still_again_share=still, unmoved_share=0.0), scene=sc),
                 no_power=npw + [("layers", "no one-second window had enough frame pairs with a consensus background motion")]).into(c)
    band = dict(constant=False, v_min=(8.5, 5.0), v_max=(4.9, 505.0), v_start=(3.0, 29.0), v_end=(10.0, 153.0), band_err_px_per_s=24.0,
                v_path_px_per_s=81.6, v_path_err_px_per_s=1.8, v_mean_px_per_s=19.7, v_mean_err_px_per_s=0.2, dv_px_per_s=124.0,
                dv_err_px_per_s=43.0, turn_deg=10.0)
    pj = dict(closing=None, fits=False, misfit=5.0, jitter_px=0.5, rms=35.2, rms_const=47.4, rms_quad=24.4, straight_rms=20.4,
              straight_max=69.6, T=0.8, t_z=5.8, t_z_err=0.1, t_z_band=None, psi_deg=None, depth=None, depth_none=None, n=200,
              t_first=0.0, t_last=7.0)
    kf = dict(v_px_per_s=rate, uniform=False, fit=dict(n=200, held=False), fps=30.0, band=band, missing=["k (angular scale)", "R (range)"],
              turn=dict(how="sagitta", turned=True, bent=True, r_turn_over_D=23.0, r_turn_over_D_low=20.0, width_px=9.0, sagitta_px=24.9,
                        sagitta_err_px=4.4, length_px=201.0, pi_L=0.044, swings=None, ellipse=None, rms_quad_px=24.4),
              projective=pj, models=dict(models=["line", "projective", "turn"], kept=["projective"], alpha=0.1, power=True, range_s=1.33),
              breaks=dict(found=True, t_s=4.93, interval_s=[4.57, 6.44], frames_interval=[138, 194], dv_px_per_s=158.0, draws=400,
                          p=0.0025, scene=dict(power=False, why="the scene is held still on screen even over a second in 94% of its frame "
                                                                "pairs: the background's motion is an upper limit there, not a measurement")))
    report.Found("kinematics", {"v_px": f"{rate:.0f} px/s"}, fields=kf).into(c)
    report.Found("flicker", {}, fields=dict(beats=False, beat={}, blink={"object": dict(train=False, shared=False)},
                                            tau={"object": dict(route=None, why="its size held, 8.0 px in radius: no trend in it stands out")},
                                            analytic={"object": dict(amplitude=0.03, with_floor=0.05 if beat_kind == "none" else 0.12)})).into(c)
    return c


def test_a_phone_clip_with_nothing_behind_the_object_is_the_cameras_motion_and_its_own():
    """The hand-held guard (IDEAS AM4, method section 106). Seven phone clips sent to the maintainer (2026-11-20): on a lone
    point at night the checklist said "Does the object move against the background? Yes -- about 21 pixels a second across
    the picture, which held still" while the layers step had no power, and the bottom line read the hand's shake as the
    object's flight ("a pigeon turning at twice the pull of gravity", "its velocity changed suddenly at 4.9 s", "a straight
    flight toward or away from the camera predicts it best"). On a phone's or a consumer camera's clip (no overlay drawn, or
    a phone's record) with no motion of the background to set the object's against, both rows answer Can't tell and the
    bottom line says, in place of the turn, the comparison, the change of velocity and the ways of moving, that its motion
    in the picture is the camera's and the object's together. The case's numbers are kept; a sensor with an overlay, and a
    phone's clip whose background was read, are as they were."""
    print("\nreport: a phone's clip with nothing behind the object -- its motion is the camera's and its own")
    from mcdonald.report import CANT, NOTHING_BEHIND, NOTHING_BEHIND_HEAD, NOT_READ, YES
    rows = lambda c: {r["key"]: r for r in c.checklist()}
    phone_ = _phone_case()
    sensor = _phone_case(overlay=True)
    transcoded = _phone_case(history=dict(writer="encoder", consumer=False))
    before = _phone_case(history=None)
    check(phone_.consumer() and phone_.nothing_behind() and not sensor.consumer() and not sensor.nothing_behind()
          and not transcoded.consumer() and not before.consumer(),
          "the guard's population: nothing drawn on the frames of a file a phone or consumer software wrote; not a display that "
          "draws a pointer, not a file a broadcaster's transcoder wrote with nothing drawn on it (every PURSUE video is DVIDS'), "
          "and not a case file from before, which has no history")
    check(rows(transcoded) == rows(sensor) and transcoded.bottom_line() == sensor.bottom_line()
          and transcoded.conclusion() == sensor.conclusion(),
          "a transcoded file with nothing drawn on it keeps its rows and bottom line word for word")
    got, was = rows(phone_), rows(sensor)
    check(got["camera"]["answer"] == CANT and got["moves"]["answer"] == CANT
          and got["moves"]["said"] == "about 21 pixels a second across the picture, but nothing behind it could be measured "
                                      "against: that is the camera's motion and the object's together"
          and got["straight"]["said"].endswith("(in the picture: the camera's motion and the object's together)"),
          "the checklist: Can't tell whether the camera moved, and Can't tell whether the object moves against the background -- "
          "the two rows agree, and the bend is said to be the picture's", f"{got['camera']['answer']}; {got['moves']['said'][:60]}")
    check(was["camera"]["answer"] == CANT and was["moves"]["answer"] == CANT
          and was["moves"]["said"] == "about 21 pixels a second across the picture, but the picture behind it held still on screen, so its "
                                      "motion against the background is not measured"
          and not was["straight"]["said"].endswith("together)"),
          "a sensor with an overlay keeps the sensor's rows, not the guard's (the reference cases' shape; its moves row Can't tell since "
          "decision 8, 2026-11-22)", was["moves"]["said"])
    bottom, old = phone_.bottom_line(), sensor.bottom_line()
    check(NOTHING_BEHIND in bottom and NOT_READ in bottom
          and not any(w in bottom for w in ("pigeon", "quadcopter", "turn whose radius", "velocity changed suddenly", "predicts it best",
                                             "Three simple ways", "The track still says something"))
          and "The object's speed across the picture changed." in bottom and "Its velocity changed by 124 ± 43" in bottom,
          "the bottom line: one plain sentence in place of the turn, the pigeon, the change of velocity and the ways of moving; the "
          "speed across the picture is still said", bottom[:120])
    check(all(w in old for w in ("pigeon", "velocity changed suddenly", "predicts it best", "The track still says something"))
          and NOTHING_BEHIND not in old,
          "and the sensor's bottom line is as it was: the turn, the comparison, the change and the ways of moving", old[-120:])
    head, head_old = phone_.conclusion()[1], sensor.conclusion()[1]
    check(head == ("The object moved about 21 pixels a second across the picture. " + NOTHING_BEHIND_HEAD
                   + " Its real speed and size cannot be found from this video alone.")
          and NOTHING_BEHIND_HEAD not in head_old and phone_.conclusion()[0] == sensor.conclusion()[0] == "No physical conclusion",
          "the first line says so too; the label is as before", head)
    check(phone_.in_short() == "The object moved about 21 pixels a second in the picture, the camera's motion and its own together."
          and sensor.in_short() == "The object moved about 21 pixels a second across the picture." and not report.short_breaks(phone_.in_short()),
          "and so does the one sentence the window's card says under the label: the rate alone would read as the object's flight "
          "(2026-11-23)", phone_.in_short())
    kf = phone_.stages["kinematics"]["fields"]
    check(kf["turn"]["r_turn_over_D"] == 23.0 and kf["breaks"]["t_s"] == 4.93 and kf["models"]["kept"] == ["projective"]
          and "**about 23**" in phone_.markdown(),
          "every number stays in the case's fields and its table: only the words change")
    # Clip A's shape: the pairs held still and 3 of 7 blocks read a motion -- on a phone's clip that is Can't tell, not Yes
    part, part_s = _phone_case(under=(3, 7, False)), _phone_case(overlay=True, under=(3, 7, False))
    pr, ps = rows(part), rows(part_s)
    check(part.nothing_behind() and pr["camera"]["answer"] == CANT
          and pr["camera"]["said"].startswith("the frame pairs found nothing behind the object to follow, and only 3 of 7 blocks of frames")
          and pr["moves"]["answer"] == CANT and NOTHING_BEHIND in part.bottom_line()
          and ps["camera"]["answer"] == YES and "for at least part of the track: 3 of 7 blocks" in ps["camera"]["said"],
          "blocks of frames that read the background on part of the track only: Can't tell on a phone's clip, Yes as before on a "
          "sensor's (PR44's pan)", pr["camera"]["said"][:90])
    most = _phone_case(under=(7, 7, True))
    mr = rows(most)
    check(not most.nothing_behind() and mr["camera"]["answer"] == YES and NOTHING_BEHIND not in most.bottom_line(),
          "blocks that read the background moving across most of the track: the camera's motion is read, and the case is as before")
    rec = _phone_case(overlay=True, phone=dict(found=True))
    check(rec.consumer() and rec.nothing_behind(), "a phone's record makes it a phone's clip, whatever the symbology read")
    against = _phone_case()
    against.stages["layers"]["fields"].update(px_per_s={"all": dict(median=40.0)}, over_track={"all": dict(median=40.0)})
    against.stages["layers"]["no_power"] = []
    check(not against.nothing_behind() and rows(against)["moves"]["answer"] == YES and "against the background" in rows(against)["moves"]["said"],
          "a phone's clip whose background was measured: the rate against it is the object's, as before")
    gone = _phone_case()
    del gone.stages["layers"]
    check(not gone.nothing_behind(), "no layers step: the guard is not asked (nothing was measured to say it had no power)")
    words = " ".join([NOTHING_BEHIND, NOT_READ, NOTHING_BEHIND_HEAD, got["moves"]["said"], pr["camera"]["said"], got["straight"]["said"]])
    check(not any(f" {w} " in f" {words} " for w in ("px", "clip", "thing", "rms", "detector")),
          "in plain words (sciencespeak's glossary: the object, a feature, the video, never a thing or a clip)", words[:80])


def test_a_phone_said_to_stand_still_is_not_held_in_a_hand():
    """KN1 (D1; method section 131): the hand-held guard reads a phone's path in the picture as the hand's and the object's
    together. A person who says the camera stood still (`--still-camera`: a tripod or a fixed mount, not a hand) takes that
    reason away, so the guard is lifted and the case reads as a sensor's whose picture held still. Where the pixels disagree
    with the word, the guard stands, and the disagreement is said in its place."""
    print("\nreport: a phone said to stand still on a tripod is not read as held in a hand")
    from mcdonald import stages
    from mcdonald.report import NOTHING_BEHIND
    rows = lambda c: {r["key"]: r for r in c.checklist()}
    phone_, sensor, tripod = _phone_case(), _phone_case(overlay=True), _phone_case()
    tripod.stages["kinematics"]["fields"]["still_camera"] = stages.platform_of(None, tripod.stages["layers"]["fields"], True)
    check(phone_.nothing_behind() and not tripod.nothing_behind() and tripod.still_holds(),
          "given that it stood still, the guard is lifted: no hand to shake it")
    t, s = rows(tripod), rows(sensor)
    check(NOTHING_BEHIND not in tripod.bottom_line() and t["moves"]["answer"] == s["moves"]["answer"]
          and t["camera"]["said"] == s["camera"]["said"] + "; it was given that it stood still"
          and "It was given that the camera stood still and did not turn, so its own speed is 0." in tripod.bottom_line(),
          "it reads as a sensor whose picture held still, with the person's word beside the camera's row and in the paragraph",
          t["camera"]["said"][-60:])
    shaken = _phone_case(under=(3, 7, False))
    shaken.stages["kinematics"]["fields"]["still_camera"] = stages.platform_of(None, shaken.stages["layers"]["fields"], True)
    st = shaken.still_camera()
    check(st["contradicts"] and shaken.nothing_behind() and NOTHING_BEHIND in shaken.bottom_line()
          and "Nothing here tells which, so the report does not take the camera to have stood still." in shaken.bottom_line(),
          "blocks of frames that read the background moving: the word and the pixels disagree, the guard stands, and both are said",
          st["saw"])


def test_the_thermal_set_does_not_weigh_a_phone_clip():
    """IDEAS AM5 (method section 106): on clip A, one of seven phone clips sent to the maintainer, the conclusion rested
    partly on "On 432 labelled tracks of thermal infrared video, it was about 2.7 times as common on aircraft, drones and
    helicopters as on birds". A phone's or a consumer camera's video is not that set's population: the reason carries no
    weight there, and one sentence says why. The figure's caption says it too, and a bird named on such a clip has the
    grade's indirectness. A sensor's case is as it was."""
    print("\nreport: the thermal set does not weigh a phone's clip")
    from mcdonald.report import OTHER_CAMERAS
    phone_, sensor = _phone_case(), _phone_case(overlay=True)
    b, s = next(r for r in phone_.reasons() if r["key"] == "beat"), next(r for r in sensor.reasons() if r["key"] == "beat")
    check(b["weight"] == "none" and OTHER_CAMERAS in b["said"] and "432" not in b["said"]
          and b["said"].startswith("No rhythm of its own stands out, on a track that could have shown a bird's.")
          and b["said"].endswith(report.Case.ONE_CURVE),
          "the beat's reason on a phone's clip: no weight, and why in one sentence (the labelled set is thermal infrared from "
          "other cameras)", b["said"][:120])
    check(s["weight"] == "against a bird" and "432 labelled tracks of thermal infrared video" in s["said"] and OTHER_CAMERAS not in s["said"],
          "a sensor's case is weighed as before", s["said"][:100])
    deaf = _phone_case(beat_kind="deaf")
    d = next(r for r in deaf.reasons() if r["key"] == "beat")
    check(d["weight"] == "none" and OTHER_CAMERAS in d["said"] and "such answers were" not in d["said"],
          "a test that could not decide says the same, not the set's mix of faint objects")
    phone_.figures = ["t_controls.png"]
    sensor.figures = ["t_controls.png"]
    cap = "The labelled tracks are thermal infrared video from other cameras, so this object's place among them carries no weight."
    check(cap in phone_.markdown() and cap not in sensor.markdown(), "the labelled set's figure says so under it, on a phone's clip only")
    bird = _phone_case()
    bird.stages["flicker"]["fields"].update(beats=True, beat={"object": dict(hz=7.8, amplitude=0.25, comes_back=True, first=1, last=200)})
    g = bird.grade()
    ind = next(x for x in g["domains"] if x["domain"] == "indirectness")
    check(bird.conclusion()[0] == report.BIRD and any("thermal infrared video from other cameras" in w for w in ind["why"]),
          "a bird named on a phone's clip: the grade's indirectness says the set it is weighed on is not this kind of video",
          "; ".join(ind["why"]))


def test_a_copy_with_no_record_says_what_to_ask_for():
    """IDEAS AM7 (method section 107): a phone's or a consumer camera's clip with no camera record gets one line near the top
    of its report -- the file is a copy, which kind of program wrote it, its time is the copy's -- and the one request that
    would change the most. From the ingest step's history (`phone.history`), which `run` sets only for a clip with no
    overlay and no record; a case with an overlay, or with a record, has no such line."""
    print("\nreport: a copy with no record says what to ask for")
    from mcdonald import phone
    info = dict(format=dict(tags=dict(major_brand="mp42", compatible_brands="isommp41mp42", creation_time="2026-06-01T16:54:58.000000Z")),
                stream=dict(codec_name="h264", profile="High", tags=dict(handler_name="Core Media Video", vendor_id="[0][0][0][0]")),
                streams=[dict(codec_type="video"), dict(codec_type="audio")])
    h = phone.history("/nonexistent/x.mov", info)
    c = _phone_case(history=h)
    md = c.markdown()
    line = c.copy_said()
    check(line and line.startswith("This file is a copy, not the camera's original: Apple's own software wrote it")
          and "2026-06-01 16:54 UTC" in line and "photo library" in line
          and md.index(f"> {line}") < md.index("## Conclusion"),
          "a phone's copy with no record: one line above the conclusion, the program, the copy's time and what to ask for", line)
    check(_phone_case(overlay=True, history=h).copy_said() is None and _phone_case(history=h, phone=dict(found=True)).copy_said() is None
          and _phone_case(history=None).copy_said() is None,
          "no line for a sensor with an overlay, for a clip with a record, or for a case file from before")


def _with_stars(c, verdict, rate=17.24, err=0.15, controls=69, as_fast=0, reason=None, plate=True):
    """A drawn stars stage of `run` (the amateur handoff's decision 7) added to case `c`: the object judged against the
    stars as clip E's was (MOVES, 17.24 +- 0.15 px/s against 69 stars; the plate solved at 27.5 px a degree, 0.626
    degrees a second toward 98 degrees), or with another verdict. Numbers drawn, not the clip's."""
    o = dict(rate_px_s=rate, err_px_s=err, span_s=21.2, controls=controls, share_as_fast=as_fast / controls if controls else None,
             wander_px_s=0.7, reason=reason, rate_deg_s=None)
    p = dict(solved=True, k_px_per_deg=27.5, object=dict(rate_deg_s=0.626, heading_deg=98.0)) if plate else None
    report.Found("stars", {"against the stars": "drawn"}, fields=dict(verdict=verdict, object=o if verdict != "NO POWER" else None,
                                                                    plate=p, finding="drawn")).into(c)
    return c


def test_a_held_sensor_picture_cannot_say_the_object_moves_against_the_background():
    """The amateur handoff's decision 8 (Jacob, 2026-11-22: "Can't tell there too"; handoff-tune decision 5, PR169's
    exercise report). Where a sensor's picture held still on screen -- the layers step's no-power, which a camera
    following its target over an empty sky and a still camera over a slow scene both give -- the camera's row answered
    Can't tell while the row of the object's motion answered "Yes -- about 72 pixels a second across the picture, which
    held still". The two rows now agree: Can't tell, in the camera row's words. On the reference files that is 8 of 32
    objects (PR097's 1-5 and 8, PR141's two), and nothing else of any report changes: a rate that rounds to nothing keeps
    its No (rank reads it), a measured background its Yes, a moved camera its words."""
    print("\nreport: a held sensor picture -- Can't tell on both background rows")
    from mcdonald.report import CANT, NO, YES
    rows = lambda c: {r["key"]: r for r in c.checklist()}
    held = _phone_case(overlay=True)                       # a display read, the picture held still in 94 % of the pairs
    r = rows(held)
    check(not held.consumer() and r["camera"]["answer"] == CANT and r["moves"]["answer"] == CANT
          and r["moves"]["said"] == "about 21 pixels a second across the picture, but the picture behind it held still on screen, so its "
                                    "motion against the background is not measured"
          and held.HELD_STILL_SAID == "No motion of the background behind it was found, so its motion against the background is not measured."
          and r["moves"]["stage"] == "kinematics" and "held still on screen (in 94% of the frame pairs" in r["camera"]["said"],
          "a sensor's picture that held still: the camera Can't tell, and the object's motion Can't tell, in the camera row's words "
          "and the first line's",
          r["moves"]["said"][:90])
    part = _phone_case(overlay=True)                       # PR097's shape: held in most pairs, moved in the rest
    part.stages["layers"]["fields"]["held_still"]["still_again_share"] = 0.7
    rp = rows(part)
    check(rp["camera"]["answer"] == CANT and rp["moves"]["answer"] == CANT
          and rp["moves"]["said"] == "about 21 pixels a second across the picture, but the picture behind it held still on screen in 70% "
                                     "of the frame pairs, so its motion against the background is not measured",
          "held in 70 % of the pairs and moved in the rest: the share said, as the camera's row says it", rp["moves"]["said"][60:140])
    still = _phone_case(overlay=True, rate=0.3)
    check(rows(still)["moves"]["answer"] == NO and rows(still)["moves"]["said"] == "under half a pixel a second across the picture, which held still",
          "a rate that rounds to nothing keeps its No (the batch's rank reads it as a feature of the scene)", rows(still)["moves"]["said"])
    moved = _phone_case(overlay=True, held=False)
    moved.stages["layers"]["fields"]["held_still"]["still_again_share"] = 0.0
    rm = rows(moved)
    check(rm["camera"]["answer"] == YES and rm["moves"]["answer"] == CANT and "so did the background" in rm["moves"]["said"],
          "a camera that moved: as before (the background moved too, and was not measured against)", rm["moves"]["said"][:80])
    measured = _phone_case(overlay=True, held=False)
    lf = measured.stages["layers"]["fields"]
    lf.update(px_per_s={"all": dict(median=30.0)}, over_track={"all": dict(median=30.0, windows=6, read_share=1.0)})
    lf["held_still"]["still_again_share"] = 0.2
    measured.stages["layers"]["no_power"] = []
    rr = rows(measured)
    check(measured.rate() == (30.0, "against the background") and rr["moves"]["answer"] == YES
          and rr["moves"]["said"] == "about 30 pixels a second against the background",
          "a background the layers step measured: Yes against it, as before", rr["moves"]["said"])
    phone_ = rows(_phone_case())
    check(phone_["moves"]["said"].endswith("nothing behind it could be measured against: that is the camera's motion and the object's together"),
          "a phone's clip keeps the hand-held guard's own words", phone_["moves"]["said"][-60:])


def test_the_stars_answer_where_the_background_gave_nothing():
    """`stars` as a stage of `run` (the amateur handoff's decision 7, Jacob 2026-11-22; method section 118): where the
    layers step gave the object no rate against the background and the picture is a night's, the stars stand in for it.
    The checklist's row of the object's motion answers from them -- Yes where it moves against them (clip E), No where it
    holds still with them, Can't tell with the part that failed (clip B) -- and the bottom line says what they found beside
    the hand-held guard's sentence, with the picture's scale and the rate on the sky where the stars were identified. NO
    POWER (too few stars: clips A and C) leaves the guard's words as they were; so does a case with no stars stage."""
    print("\nreport: the stars as the background, in run")
    from mcdonald.report import CANT, NO, NOT_READ, NOTHING_BEHIND, NOTHING_BEHIND_HEAD, NOTHING_FOLLOWED, YES
    rows = lambda c: {r["key"]: r for r in c.checklist()}
    moves = _with_stars(_phone_case(), "MOVES")
    r = rows(moves)
    check(moves.nothing_behind() and r["moves"]["answer"] == YES and r["moves"]["stage"] == "stars"
          and r["moves"]["said"] == "about 17 pixels a second against the stars (0.63 degrees a second on the sky), faster than all 69 "
                                    "stars measured over the same frames"
          and r["camera"]["answer"] == CANT,
          "clip E's shape: Yes, it moves against the stars, with its rate on the sky; the camera's row as the guard has it",
          r["moves"]["said"][:80])
    bottom = moves.bottom_line()
    want = [NOTHING_FOLLOWED, "Against the stars, which show the camera's own motion, it moves about 17 pixels a second, give or take "
                              "0.15.", "None of the 69 stars measured over the same frames moved as fast.",
            "The stars were identified, which puts the picture's scale at about 28 pixels a degree.",
            "On the sky, it moves about 0.63 degrees a second, toward the east.", NOT_READ]
    check(" ".join(want) in bottom and NOTHING_BEHIND not in bottom and "pigeon" not in bottom,
          "the bottom line: the frames had nothing to follow, the stars' finding, the scale they give and the rate on the sky, "
          "then the guard's own sentence on the track", bottom[:150])
    head = moves.conclusion()[1]
    check("That is the camera's motion and the object's together; against the stars, it moves about 17 pixels a second." in head
          and NOTHING_BEHIND_HEAD not in head, "the first line says so too", head)
    tell = _with_stars(_phone_case(), "CANNOT TELL", rate=15.2, err=0.66, controls=34, as_fast=1, reason="as fast", plate=False)
    t = rows(tell)
    check(t["moves"]["answer"] == CANT
          and t["moves"]["said"] == "about 15 pixels a second against the stars, but 1 of the 34 stars measured over the same frames moved as fast"
          and "The stars cannot tell whether that is its own motion: 1 of the 34 stars measured over the same frames moved as fast." in tell.bottom_line()
          and "identified" not in tell.bottom_line(),
          "clip B's shape: Can't tell, one of its stars as fast; no scale where the stars were not identified", t["moves"]["said"])
    hold = _with_stars(_phone_case(), "HOLDS STILL", rate=0.4, err=0.2)
    h = rows(hold)
    check(h["moves"]["answer"] == NO and h["moves"]["said"] == "it holds still with the stars, to within 0.7 pixels a second, so its motion "
                                                               "in the picture was the camera's"
          and "On the sky" not in hold.bottom_line() and "against the stars, it holds still." in hold.conclusion()[1],
          "a point that holds still with the stars: No, its motion in the picture was the camera's", h["moves"]["said"])
    none_ = _with_stars(_phone_case(), "NO POWER")
    plain = _phone_case()
    check(rows(none_) == rows(plain) and none_.bottom_line() == plain.bottom_line() and none_.conclusion() == plain.conclusion(),
          "clips A and C's shape: the stars had no power, and every row, the first line and the bottom line are the guard's as before")
    sensor = _with_stars(_phone_case(overlay=True), "MOVES")
    s = rows(sensor)
    check(not sensor.nothing_behind() and s["moves"]["answer"] == YES and "Against the stars, which show the camera's own motion" in sensor.bottom_line()
          and NOTHING_FOLLOWED not in sensor.bottom_line(),
          "a sensor's dark picture that held still: the stars answer the row too, and the bottom line says so without the guard's words")


def test_a_display_must_hold_across_a_consumer_clip():
    """The amateur handoff's decision 10 (a), Jacob 2026-11-22: clip D's symbology step "solved" a north pointer by color
    on 59 of 175 frames of a phone's daytime clip, so the clip counted as having a display and fell outside the phone
    population (no guard, no copy line, the thermal set weighing it). A display now takes a file a phone or consumer
    software wrote out of the population only where it holds across the clip (`symbology.display_holds`: the step's
    `display`, set only on such a file). A sensor's case (no `display`: every PURSUE video and reference case) is as it
    was, and so is a file a transcoder wrote."""
    print("\nreport: a display must hold across a consumer's clip")
    from mcdonald import symbology
    blob = _phone_case(overlay=True)
    blob.stages["symbology"]["fields"]["display"] = dict(drawn_share=0.0, least=0.001, holds=False,
                                                         pointer=dict(share=0.34, passed=False, why="not most frames"))
    shown = _phone_case(overlay=True)
    shown.stages["symbology"]["fields"]["display"] = dict(drawn_share=0.03, least=0.001, holds=True, pointer=None)
    sensor = _phone_case(overlay=True)
    transcoded = _phone_case(overlay=True, history=dict(writer="encoder", consumer=False))
    transcoded.stages["symbology"]["fields"]["display"] = dict(drawn_share=0.0, least=0.001, holds=False, pointer=None)
    check(blob.consumer() and blob.nothing_behind() and not shown.consumer() and not sensor.consumer() and not transcoded.consumer()
          and _phone_case().consumer(),
          "a colored thing on a third of a phone's frames is no display: the clip is a phone's; a display that holds, a sensor's case "
          "and a transcoder's file are not; nothing drawn is a phone's, as before")
    check(symbology.display_holds(dict(method="chroma")) and not symbology.display_holds(dict(method="none"))
          and not symbology.display_holds(dict(method="chroma", display=dict(holds=False))) and not symbology.display_holds({}),
          "display_holds: a sensor's reading holds as before, nothing drawn does not, a phone's display as its test said")
    rb = {r["key"]: r for r in blob.checklist()}
    check(rb["camera"]["answer"] == report.CANT and rb["moves"]["answer"] == report.CANT
          and "nothing behind it could be measured against" in rb["moves"]["said"] and report.NOTHING_BEHIND in blob.bottom_line(),
          "and it then gets the hand-held guard's rows and bottom line", rb["moves"]["said"][-70:])


def test_with_a_group_the_report_reads_whether_its_members_keep_their_places():
    """Open question C1 (IDEAS RG3; method section 129; Jacob, 2026-11-28: "places"): the report's group sentences -- the
    flame's in the bottom line and the checklist's "Is it a single object?" -- read the groups stage's `places` reading
    (method section 60) in place of its `rigid`. On drawn formations carrying the detector's real errors `rigid` was
    "neither" for 29 % of them and called 8-14 % of turning rigid bodies a flock; `places` kept 99.7-99.9 %. A wander that
    one rigid body turning would make too (`places.one_body_not_ruled_out`: fewer than five members, or the other reading
    not "several") is said so, not "as a flock does". A reading that cannot say is said so. A case file from before the
    reading (no `places`) reads `rigid` as it did. With the change taken out, `rigid` decides: the first two fail."""
    print("\nreport: a group's sentences follow whether its members keep their places")
    from mcdonald import groups
    check(report.PLACES_KEEP == groups.KEEP and report.PLACES_WANDER == groups.WANDER,
          "the report's names for the reading's outcomes are the stage's own")
    lantern = [dict(hz=6.7, what="a sky lantern's flame, which puffs at 4.7-8.7 Hz with its own phase", source="sky lantern",
                    band=[[4.7, 8.7]], covers=False)]
    members = {f"member {i}": dict(hz=hz, double_hz=None, first=1240, last=1389, amplitude=0.15, stands=90.0, lookalike=lantern)
               for i, hz in enumerate((7.85, 7.38, 7.11), 1)}

    def said(**gf):
        c = report.Case("t", "/tmp/x.mp4")
        report.Found("flicker", {"finding": "out of step"}, fields=dict(beats=True, beat=members, finding="out of step")).into(c)
        report.Found("groups", {"finding": "-"}, fields=dict(several=True, members_followed=3, finding="-", **gf)).into(c)
        rows = {r["key"]: r for r in c.checklist()}
        return c.bottom_line(), rows["single"]["said"], report.Case.group_places(c.stages["groups"]["fields"])
    flame = "being out of step cannot tell a flame from a wingbeat. "
    forms = {   # what was given: (the flame's sentence after `flame`, the row, the reading)
        "kept, where rigid said nothing": (dict(rigid=None, places=dict(outcome=groups.KEEP)),
                                           "The group keeps its shape, as lanterns drifting on one wind would, so a flame is not ruled out.",
                                           "3 objects move together, keeping their places as the parts of one body would", "keep"),
        "wandering, where rigid said kept": (dict(rigid=True, places=dict(outcome=groups.WANDER, one_body_not_ruled_out=False)),
                                             "The group does not keep its shape. A flock rearranges, while lanterns drifting on one wind "
                                             "would keep their places.", "3 objects move together, changing places as a flock does", "flock"),
        "wandering as one turning body would": (dict(rigid=False, places=dict(outcome=groups.WANDER, one_body_not_ruled_out=True)),
                                                "The group's shape changes in the picture, while lanterns drifting on one wind would keep "
                                                "their places. One rigid body that turns would change it too.",
                                                "3 objects move together, changing places as a flock does, though one rigid body that turns "
                                                "would look the same", "turns"),
        "cannot say": (dict(rigid=True, places=dict(outcome=groups.CANNOT)),
                       "Whether the group keeps its shape cannot be told, and nothing else here decides it.", "3 objects move together",
                       "cannot"),
        "from before the reading, rigid": (dict(rigid=True), "The group keeps its shape, as lanterns drifting on one wind would, so a "
                                           "flame is not ruled out.", "3 objects move together, keeping their places as the parts of one body would",
                                           "keep"),
        "from before the reading, not rigid": (dict(rigid=False), "The group does not keep its shape. A flock rearranges, while lanterns "
                                               "drifting on one wind would keep their places.",
                                               "3 objects move together, changing places as a flock does", "flock"),
        "from before the reading, not read": (dict(rigid=None), "Whether the group keeps its shape was not read, and nothing else here "
                                              "decides it.", "3 objects move together", None)}
    for what, (gf, sentence, row, reading) in forms.items():
        bottom, got_row, got = said(**gf)
        check(flame + sentence in bottom and got_row == row and got == reading,
              f"a group {what}: the flame's sentence and the checklist's row", f"{got}; {got_row}; {bottom[-150:]}")
    check(report.Case.group_places(dict(several=False, places=dict(outcome=groups.KEEP))) is None
          and report.Case.group_places(None) is None and report.Case.group_places(dict(several=True)) is None,
          "one object, or no stage, has no reading of places")


def test_with_an_integrity_flag_the_card_says_so_whatever_the_label():
    """Open question B8 (handoff-tune decision 12; method section 130; Jacob, 2026-11-28: "yes"): where an integrity check
    flags the object as possibly added to the video, that is the card's one sentence (`Case.in_short`), whatever the label
    -- a bird named, a speed, or pixels a second alone. Nothing else on the card matters as much if the object may not be in
    the scene. The headline still says which checks flagged it; a pass, or no check that decided, leaves the card as it
    was. With the change taken out the card says the label's finding: the first three fail."""
    print("\nreport: an integrity flag is the card's one sentence")
    bird = dict(hz=7.1, double_hz=None, first=1, last=300, amplitude=0.12, stands=80.0, resolution_hz=0.5)

    def case(verdicts=None, beat=False, speed=None):
        c = report.Case("t", "/tmp/x.mp4")
        report.Found("kinematics", {"v_px": "604 px/s"}, fields=dict(v_px_per_s=604.0, relative_speed_m_per_s=speed)).into(c)
        if beat:
            report.Found("flicker", {"finding": "it beats"}, fields=dict(beats=True, beat={"object": bird}, finding="it beats")).into(c)
        if verdicts:
            report.Found("integrity", {"object_verdicts": verdicts}).into(c)
        return c
    one = "1 integrity check flags it as possibly added to the video."
    two = "2 integrity checks flag it as possibly added to the video."
    got = {k: (c.conclusion()[0], c.in_short(), c.conclusion()[1]) for k, c in (
        ("pixels", case({"ela": "FLAG", "noise": "PASS"})), ("bird", case({"ela": "FLAG"}, beat=True)),
        ("speed", case({"ela": "FLAG", "noise": "FLAG"}, speed=40.0)), ("passed", case({"ela": "PASS"})),
        ("bird passed", case({"ela": "PASS"}, beat=True)), ("none", case()))}
    check(got["pixels"][:2] == ("No physical conclusion", one) and "1 integrity check flags it as possibly added to the video: ela." in got["pixels"][2],
          "pixels a second and a flag: the card says the flag; the headline says which check", str(got["pixels"][:2]))
    check(got["bird"][:2] == (report.BIRD, one) and got["bird"][2].startswith("A bird is the leading explanation."),
          "a bird named and a flag: the label is the bird's, the card's sentence the flag", str(got["bird"][:2]))
    check(got["speed"][1] == two and "2 integrity checks flag it as possibly added to the video: ela, noise." in got["speed"][2],
          "a speed given and two flags: the card says both checks flag it", got["speed"][1])
    check(got["passed"][1] == got["none"][1] == "The object moved about 604 pixels a second across the picture."
          and got["bird passed"][1] == "Its brightness rises and falls 7.1 times a second, the rate of a wingbeat.",
          "a pass, or no check that decided: the card as it was", f"{got['passed'][1]} | {got['bird passed'][1]}")
    check(not report.short_breaks(one) and not report.short_breaks(two), "the flag is one short sentence")


def test_with_blocks_of_frames_the_rate_is_against_the_background():
    """Open question C2 (IDEAS GL7, GL9; method section 129; Jacob, 2026-11-28: "take the blocks' rate"). Where the layers
    step found no motion pair by pair and its blocks of frames read the background moving under a pattern fixed on the
    sensor across most of the track, the report's rate is the object's against that reading (`layers.over_blocks`, the
    field `against_blocks`), said as such, in place of "as the camera held it": the first line, the card, the bottom line
    and the checklist's row of the object's motion (Yes). PR41's 27 pixels a second as the camera held it was about 830
    against the blocks. Where the blocks stand for part of the track only, and in a case file from before (no field), the
    rate and the words are as they were. And where no motion of the background was found at all, the first line says
    that, not that the picture held still: a background crossing faster than either search can follow gives no motion
    too (PR051's 4X hold). With the change taken out, every check but the stage's arithmetic and the old file's fails."""
    print("\nreport: a rate against the background where whole blocks of frames read it")
    from mcdonald import layers
    npw = ("layers", "the templates found no motion of the scene even over 30 frames in 98% of pairs, but the scene moved under a pattern "
                     "fixed on the sensor: whole blocks of frames read it at about 27 px a frame on 13 of 13 blocks (method 41). A background "
                     "rate from the pairs is the pattern's, not the scene's, so the object's rate against the background is read against "
                     "the blocks instead (method 129)")
    ab = dict(median=830.4, p16=759.0, p84=929.0, min=700.0, max=950.0, windows=380, read_share=0.95, blocks_read=13)

    def case(blocks=True, still=0.976, read=13, scale=False, windows=True):
        c = report.Case("t", "/tmp/x.mp4")
        c.clip = dict(width=1280, height=720, fps=30.0)
        c.add("track", {"frames": 600}, fields=dict(frames=600, first=1, last=600, object_size_px=9.0))
        if scale:
            report.Found("scale", {"k": "4102 px/rad"}, fields=dict(k_px_per_rad=4102.0, fov_deg=15.0)).into(c)
        report.Found("kinematics", {"v_px": "27 px/s"}, fields=dict(v_px_per_s=27.4, omega_rad_per_s=27.4 / 4102.0 if scale else None)).into(c)
        sc = dict(blocks=13, read=read, speed_px_frame=dict(median=26.8, min=24.7, max=31.3), velocity_px_frame=[-26.4, -4.9], block_frames=60)
        f = dict(tracked=True, names={"striated": "striated"}, px_per_s={"all": dict(median=27.4) if windows else None},
                 over_track={"all": dict(median=27.4, windows=20, read_share=0.98)},
                 held_still=dict(over_frames=5, share_of_pairs=0.976, again_over_frames=30, still_again_share=still, unmoved_share=0.0),
                 scene=sc)
        if blocks:
            f["against_blocks"] = ab
        report.Found("layers", {}, fields=f, no_power=[npw]).into(c)
        return c
    c = case()
    label, head = c.conclusion()
    check(c.rate() == (830.4, "against the background") and c.as_held() == 27.4 and c.against_blocks() is ab
          and head == ("The object moved about 830 pixels a second against the background. The background behind it moved across the "
                       "picture at about 804 pixels a second, read from whole blocks of frames. A pattern fixed on the camera's sensor "
                       "hid that motion from the match between single frames. Its real speed and size cannot be found from this video alone.")
          and c.in_short() == "The object moved about 830 pixels a second against the background." and label == "No physical conclusion",
          "the first line and the card: about 830 pixels a second against the background, and how the background was read", head[:150])
    bottom = c.bottom_line()
    check(("Against the background, the object moves about 830 pixels a second, its typical speed over each second inside the blocks of "
           "frames that read it. The background behind the object moved across the picture at about 804 pixels a second while it was "
           "tracked. That speed was read from whole blocks of 60 frames. It comes from 13 of the 13 blocks where the match between single "
           "frames found no motion. A pattern fixed on the camera's sensor held that match at no motion in 98% of the frame pairs. So the "
           "speed above is against the background, at each frame inside the blocks that were read: 95% of the track. In the picture alone, "
           "the object moved about 27 pixels a second, as the camera held it.") in bottom and "not measured" not in bottom,
          "the bottom line: the rate against the blocks, what it rests on, and its motion as the camera held it beside it", bottom[:160])
    rows = {r["key"]: r for r in c.checklist()}
    check(rows["moves"]["answer"] == report.YES and rows["moves"]["said"] == "about 830 pixels a second against the background, read from "
          "whole blocks of frames" and rows["moves"]["stage"] == "layers" and rows["camera"]["answer"] == report.YES,
          "the checklist: the object moves against the background (Yes, it was Can't tell), and the camera moved, as before",
          f"{rows['moves']['answer']}: {rows['moves']['said']}")
    head, bottom = case(scale=True).conclusion()[1], case(scale=True).bottom_line()
    check(head.startswith("The object crossed the view at about 0.38° a second, as the camera held it. Against the background, it moved "
                          "about 830 pixels a second. Whole blocks of frames read that background crossing the picture at about 804 pixels "
                          "a second.") and "moving at least" not in head
          and "it would move at least 0.20 × R meters a second across the line of sight" in bottom and "no floor on its speed" not in bottom,
          "with a scale: the headline's angle across the view stays the camera's, with the rate against the background beside it; "
          "the bottom line's turn across the view is against the background", head[:160] + " | " + bottom[:0])
    c = case(windows=False)                              # PR079: no one-second window of the templates' own
    check(c.rate() == (830.4, "against the background") and c.conclusion()[1].startswith(
              "The object moved about 830 pixels a second against the background. The background behind it moved")
          and {r["key"]: r for r in c.checklist()}["moves"]["answer"] == report.YES,
          "and where the templates' pairs gave no one-second window of their own (PR079), the same: the rate is the blocks'",
          c.conclusion()[1][:100])
    for what, c, rate in (("blocks that stand for part of the track", case(still=0.517, read=3), 27.4),
                          ("a case file from before 0.6.0, with no such field", case(blocks=False), 27.4)):
        rows = {r["key"]: r for r in c.checklist()}
        check(c.rate() == (rate, c.AS_HELD) and c.against_blocks() is None and "as the camera held it" in c.conclusion()[1]
              and rows["moves"]["answer"] == report.CANT,
              f"{what}: the rate as the camera held it, and the words, as before", c.conclusion()[1][:120])
    # the stage's arithmetic: a track crossing the picture at 3 px a frame over a scene the blocks read at -20 px a frame
    trk = {n: (100.0 + 3.0 * n, 200.0) for n in range(1, 301)}
    blocks = [dict(start=1, frames=60, passed=True, vx=-20.0, vy=0.0, down=1), dict(start=61, frames=60, passed=False, vx=-20.0, vy=0.0, down=1),
              dict(start=121, frames=60, passed=True, vx=-20.0, vy=0.0, down=1)]
    got = layers.over_blocks(trk, blocks, 5, 30.0, 1, 300, 15, 24)
    check(got is not None and abs(got["median"] - 690.0) < 1e-6 and abs(got["read_share"] - 120 / 295) < 1e-9 and got["blocks_read"] == 2
          and layers.over_blocks(trk, [dict(blocks[1])], 5, 30.0, 1, 300, 15, 24) is None and layers.over_blocks({}, blocks, 5, 30.0, 1, 300, 15, 24) is None,
          "the stage: 3 px a frame in the picture against a scene read at -20 is 23 px a frame, 690 pixels a second, on the pairs inside "
          "the two blocks read; none without a read block or a track", str(got and {k: got[k] for k in ("median", "read_share", "windows")}))
    held = case(blocks=False, read=0)
    check(held.HELD_STILL_SAID == "No motion of the background behind it was found, so its motion against the background is not measured."
          and held.HELD_STILL_SAID in held.conclusion()[1] and "held still" not in held.conclusion()[1]
          and "A background that crosses the picture faster than the search can follow looks the same too." in held.bottom_line(),
          "no motion found at all: the first line says so, not that the picture held still, and the bottom line names a background "
          "too fast for the search (PR051's 4X hold)", held.conclusion()[1][:140])


def test_with_blocks_that_pass_their_check_the_speeds_are_against_the_background():
    """Open question E26 (a) (IDEAS SP1-SP4; method section 146; Jacob, 2026-11-29: "the speeds from the blocks' rate in
    0.6.x behind a check of their own"). Where the rate against whole blocks of frames passes its check (`layers.carries`:
    the share of the track read, agreement with the templates' own pairs where there are enough, the rate held with the
    blocks read as a smooth scene and with any one left out, square pixels), the headline's turn across the view and its
    speeds are built on it: with a scale, the turn against the background and each kind's speed at its distance; with a
    distance, the least speed and the label; with a farthest range, the most and the label; the card, the checklist's row
    and the table of variables follow. Where the check fails, the headline is 0.6.0's, and the bottom line says why. A
    case file from before the check has no readings for it, and reads as 0.6.0 did. With the change taken out, every
    check of a passing case fails."""
    print("\nreport: the headline's speeds from the blocks' rate, where it passes its own check")
    from mcdonald import layers
    npw = ("layers", "the templates found no motion of the scene even over 30 frames in 98% of pairs, but the scene moved under a pattern "
                     "fixed on the sensor: whole blocks of frames read it at about 27 px a frame on 13 of 13 blocks (method 41). A background "
                     "rate from the pairs is the pattern's, not the scene's, so the object's rate against the background is read against "
                     "the blocks instead (method 129)")
    good = dict(median=830.4, p16=759.0, p84=929.0, min=700.0, max=950.0, windows=380, read_share=0.95, blocks_read=13,
                blocks_used=12, smooth_median=826.0, without_one=[812.0, 845.0], templates=dict(pairs=20, ratio=0.99, apart_deg=0.5))

    def case(ab=good, range_m=None, range_max=None, theta=None, aspect=None):
        c = report.Case("t", "/tmp/x.mp4")
        c.clip = dict(width=1280, height=720, fps=30.0)
        c.add("track", {"frames": 600}, fields=dict(frames=600, first=1, last=600, object_size_px=9.0))
        report.Found("scale", {"k": "4102 px/rad"}, fields=dict(k_px_per_rad=4102.0, fov_deg=15.0,
                                                               **({"pixel_aspect": aspect} if aspect else {}))).into(c)
        om = 27.4 / 4102.0                             # the kinematics step's turn: the object in the picture, as the camera held it
        kf = dict(v_px_per_s=27.4, omega_rad_per_s=om)
        if range_m:
            kf.update(range_m=range_m, lower_bound_m_per_s=om * range_m,
                      relative_speed_m_per_s=om * range_m / math.sin(math.radians(theta or 90.0)), **({"theta_deg": theta} if theta else {}))
        if range_max:
            kf.update(range_max_m=range_max, upper_bound_m_per_s=om * range_max)
        report.Found("kinematics", {"v_px": "27 px/s"}, fields=kf).into(c)
        sc = dict(blocks=13, read=13, speed_px_frame=dict(median=26.8, min=24.7, max=31.3), velocity_px_frame=[-26.4, -4.9], block_frames=60)
        f = dict(tracked=True, names={"striated": "striated"}, px_per_s={"all": dict(median=27.4)},
                 over_track={"all": dict(median=27.4, windows=20, read_share=0.98)},
                 held_still=dict(over_frames=5, share_of_pairs=0.976, again_over_frames=30, still_again_share=0.976, unmoved_share=0.0),
                 scene=sc, against_blocks=ab)
        report.Found("layers", {}, fields=f, no_power=[npw]).into(c)
        return c
    # the check itself, part by part
    old = {k: v for k, v in good.items() if k not in ("blocks_used", "smooth_median", "without_one", "templates")}
    why = {what: layers.carries(ab, a)[1] for what, ab, a in (
        ("share", dict(good, read_share=layers.CARRY_SHARE - 0.01), 1.0), ("blocks", dict(good, blocks_used=layers.CARRY_BLOCKS - 1), 1.0),
        ("templates", dict(good, templates=dict(pairs=layers.AGREE_PAIRS, ratio=0.70, apart_deg=0.5)), 1.0),
        ("direction", dict(good, templates=dict(pairs=layers.AGREE_PAIRS, ratio=1.0, apart_deg=layers.AGREE_DEG + 1)), 1.0),
        ("smooth", dict(good, smooth_median=940.0), 1.0), ("one left out", dict(good, without_one=[700.0, 845.0]), 1.0),
        ("aspect", good, 1.2))}
    check(layers.carries(good) == (True, None) and layers.carries(old) == (None, None) and all(why.values())
          and layers.carries(dict(good, templates=dict(pairs=layers.AGREE_PAIRS - 1, ratio=0.5, apart_deg=40.0)))[0] is True
          and layers.carries(dict(good, read_share=layers.CARRY_SHARE))[0] is True,
          "the check: passes on readings that agree; each part refuses on its own (the share, the blocks read, the templates' speed and "
          "direction, the smooth scene, one block left out, a stretched picture); too few template pairs are not weighed; "
          "a file from before has nothing to weigh", "; ".join(f"{k}: {v}" for k, v in why.items())[:300])
    # with a scale: the turn against the background, and each kind's speed at its distance
    c = case()
    label, head = c.conclusion()
    check(label == report.INDETERMINATE and head.startswith(
              "The object crossed the view at about 12° a second against the background. Whole blocks of frames read the background "
              "crossing the picture at about 804 pixels a second. As the camera held it, the object crossed the view at about 0.38° a "
              "second.") and "As a bird (0.2–2 m), it would be 91–910 m away and moving at least 18–180 m/s across the line of sight." in head
          and c.in_short() == "The object crossed the view at about 12° a second against the background."
          and abs(c.blocks_speeds()["omega"] - 830.4 / 4102.0) < 1e-12,
          "with a scale: the headline's turn is the blocks' (830 pixels a second over 4,102 a radian, 12° a second), the "
          "camera's beside it, and each kind of object gets a speed at its distance", head[:200])
    bottom = c.bottom_line()
    rows = {r["key"]: r for r in c.checklist()}
    check("The headline's speeds are built on the rate against the background, which passed a check of its own. The blocks read "
          "95% of the track." in bottom and "its speed was 0.99 times the blocks'." in bottom
          and "it would move at least 0.20 × R meters a second across the line of sight, against the background." in bottom
          and rows["real"]["said"].startswith("the field of view gives how fast it crosses the view, about 12° a second against the background")
          and {r["key"]: r for r in case(dict(good, median=8.304, p16=7.59, p84=9.29, min=7.0, max=9.5, smooth_median=8.26,
                                              without_one=[8.12, 8.45])).checklist()}["real"]["said"].startswith(
              "the field of view gives how fast it crosses the view, about 0.12° a second against the background")   # not "0°"
          and any(r[1] == "ω_bg" and r[2] == "0.20 rad/s (12°/s)" for r in c.summary())
          and any(r[1] == "ω_bg" and r[2] == "0.002 rad/s (0.12°/s)" for r in case(dict(
              good, median=8.304, p16=7.59, p84=9.29, min=7.0, max=9.5, smooth_median=8.26, without_one=[8.12, 8.45])).summary()),
          "the bottom line says what passed, the checklist's row and the table of variables carry the turn against the background",
          rows["real"]["said"][:120])
    # with a distance: the least speed, and the label it gives
    c, t = case(range_m=2000.0), case(range_m=2000.0, theta=30.0)
    check(c.conclusion()[0] == report.SUPERSONIC and "It moves at least 400 m/s across the line of sight against the background (Mach 1.2)."
          in c.conclusion()[1] and c.in_short() == "At the given 2 km, it moves at least 400 m/s across the line of sight (Mach 1.2)."
          and "That is the least its speed against the background can be" in c.bottom_line()
          and "A rate read from whole blocks of frames has not yet been held against aircraft of known speed." in c.bottom_line()
          and t.in_short() == "At the given 2 km, it moves about 810 m/s against the background (Mach 2.4)." and t.conclusion()[0] == report.SUPERSONIC,
          "with a distance of 2 km: at least 405 m/s across the line of sight against the background, Supersonic motion (as the "
          "camera held it, 13 m/s: Indeterminate, angle needed); with an angle of 30°, about 810", c.conclusion()[1][-120:])
    held = case(range_m=2000.0, ab=old)
    check(held.conclusion()[0] == report.ANGLE_NEEDED and "moves at least 13 m/s across the line of sight as the camera held it" in held.conclusion()[1],
          "the same with a file from before the check: 13 m/s as the camera held it, angle needed, as in 0.6.0", held.conclusion()[1][-100:])
    # with a farthest range: the most, in its typical and its fastest second
    f = case(range_max=1000.0)
    check(f.conclusion()[0] == report.SUBSONIC and "it moves at most 200 m/s across the line of sight against the background in its typical "
          "second, and 230 m/s in its fastest." in f.conclusion()[1]
          and f.in_short() == "No farther than the given 1 km, it moves at most 230 m/s across the line of sight (Mach 0.68)."
          and "And the rate is the one against the background, read from whole blocks of frames." in f.bottom_line(),
          "with a farthest range of 1 km: at most 200 m/s in its typical second and 230 in its fastest (950 pixels a second), "
          "under the speed of sound", f.conclusion()[1][:140])
    # where the check fails, and in a file from before: 0.6.0's headline
    for what, c, said in (("the blocks read too little of the track", case(dict(good, read_share=layers.CARRY_SHARE - 0.05)),
                           "The blocks' rate failed its own check: the blocks read only"),
                          ("a stretched picture", case(aspect=1.2), "The blocks' rate failed its own check: the picture's pixels are not square"),
                          ("a case file from before the check", case(old), None)):
        b = c.bottom_line()
        check(c.blocks_speeds() is None and c.conclusion()[1].startswith(
                  "The object crossed the view at about 0.38° a second, as the camera held it. Against the background, it moved about 830 "
                  "pixels a second.") and "moving at least" not in c.conclusion()[1]
              and ((said in b and "The headline's speeds stay the ones as the camera held it." in b) if said else
                   "The headline's speeds" not in b),
              f"{what}: the headline as in 0.6.0, the angle as the camera held it and no speed at a distance"
              + (", and the bottom line says why" if said else ", and nothing said of a check"), c.conclusion()[1][:110])
    # the stage's readings: on a steady scene, read as steps or smoothly, with a block left out, against the templates'
    trk = {n: (100.0 + 3.0 * n, 200.0) for n in range(1, 361)}
    blocks = [dict(start=s, frames=60, passed=s != 121, vx=-20.0, vy=0.0, down=1) for s in (1, 61, 121, 181, 241, 301)]
    tpl = {n: np.array([-600.0, 0.0]) for n in range(1, 300, 7)}
    got, plain = layers.over_blocks(trk, blocks, 5, 30.0, 1, 360, 15, 24, tpl=tpl), layers.over_blocks(trk, blocks, 5, 30.0, 1, 360, 15, 24)
    bent = [dict(b, vx=-10.0) if b["start"] in (181, 241) else b for b in blocks]
    gb = layers.over_blocks(trk, bent, 5, 30.0, 1, 360, 15, 24)
    check(got["median"] == plain["median"] and abs(got["median"] - 690.0) < 1e-6 and abs(got["smooth_median"] - 690.0) < 1e-6
          and all(abs(m - 690.0) < 1e-6 for m in got["without_one"])
          and got["blocks_used"] == 5 and got["templates"]["pairs"] == sum(1 for n in tpl if n <= 120 or n >= 181)
          and abs(got["templates"]["ratio"] - 1.0) < 1e-9 and got["templates"]["apart_deg"] < 1e-9 and plain["templates"] is None
          and gb["smooth_median"] != gb["median"] and gb["without_one"][0] < gb["without_one"][1],
          "the stage: on a steady scene the smooth reading and every block left out give 690 pixels a second, as built; the "
          "templates' pairs inside read blocks agree to the bit; the rate is the same with them or without; two blocks read "
          "slower move the smooth reading and the one-left-out range", str({k: got[k] for k in ("median", "smooth_median", "without_one", "templates")}))


def test_with_counts_of_record_the_rotor_sentence_is_built():
    """Open question C5 (IDEAS N26; method section 130; Jacob, 2026-11-28: "count again"): the bottom line's sentence for a
    rotor's look quoted "6 of 8 helicopters whose beat would have named a bird showed this, against 1 of 50 birds", a count
    of 2026-10-25 that the record had left behind (3 of the 8 then, all "off its middle"). The count is now made by
    `tools/controls/rotor_count.py` from the labelled set's measurements of record and kept in `report.ROTOR_RECORD`, which
    test_controls holds to that table; the sentence is built from it. With the change taken out the old count is said."""
    print("\nreport: the rotor sentence's count is the record's")
    rec = report.ROTOR_RECORD
    said = report.Case.rotor_said([("object", dict(marked=["off its middle"], offset_px=4.1))], False)
    h, b = rec["helicopters"], rec["birds"]
    check(said.startswith("The light that beats sits 4.1 pixels off its middle, as a helicopter's rotor does.")
          and f"In a labelled infrared set, {h[0]} of {h[1]} helicopters whose beat would have named a bird showed this, against "
              f"{b[0]} of {b[1]} birds whose beat did." in said
          and "6 of 8" not in said and "not a test" in said,
          "the sentence carries the record's counts, not the count of 2026-10-25", said[-220:])


def test_with_every_conclusion_goes_one_short_sentence():
    """The window's card says the conclusion in one short sentence under its label (Jacob, 2026-11-23: "the text is too
    long, and all of this text is already included in the full report. Can you condense this down to a single short
    sentence? This should be for all verdicts"): `Case.in_short`. Its name sorts this check last, so that it walks every
    conclusion the checks before it made (`SHORTS`) -- each must be one sentence of at most `report.IN_SHORT_WORDS` words
    (`report.short_breaks`) -- and adding it moved no other check to another part."""
    print("\nthe conclusion in one short sentence, for the window's card")
    stopped = report.Case("t", "/tmp/x.mp4")
    report.Found("layers", {}, no_power=[("layers", "stopped before it finished")]).into(stopped)
    none = report.Case("t", "/tmp/x.mp4")
    lost = report.Case("t", "/tmp/x.mp4")
    report.Found("track", {}).into(lost)
    moved = report.Case("t", "/tmp/x.mp4")
    report.Found("kinematics", {"pixel_velocity": "72 px/s"}, fields=dict(v_px_per_s=72.0)).into(moved)
    want = [(stopped, "No conclusion yet", "The measuring was stopped during layers, so the steps after it did not run."),
            (none, "No conclusion", "No step produced a result."),
            (lost, "No conclusion", "No object was tracked, so nothing here measures one."),
            (moved, "No physical conclusion", "The object moved about 72 pixels a second across the picture.")]
    got = [(c.conclusion()[0], c.in_short()) for c, _, _ in want]
    check(got == [w[1:] for w in want], "a measuring that was stopped, no step, no track, and a rate in the picture alone: "
          "each its one sentence", "; ".join(f"{g[0]}: {g[1]}" for g, w in zip(got, want) if g != w[1:])[:240])
    check(all(c.conclusion()[1].startswith(c.in_short()) for c, _, _ in want),
          "and each is how the full conclusion starts, so the card and the report cannot say two things")
    breaks = {s: report.short_breaks(s) for s in SHORTS if report.short_breaks(s)}
    check(not breaks, f"every conclusion these checks made ({len(SHORTS)} short sentences) is one sentence of at most "
          f"{report.IN_SHORT_WORDS} words", "; ".join(f"{why}: {s}" for s, why in breaks.items())[:400])
    check(report.short_breaks("One. Two.") and report.short_breaks("One: two is here.") and report.short_breaks("No stop")
          and report.short_breaks(" ".join(["word"] * (report.IN_SHORT_WORDS + 1)) + ".")
          and not report.short_breaks("It moves at least 6,800 m/s across the line of sight (Mach 0.5)."),
          "the rule itself: a second sentence, a clause on a colon, no full stop or too many words break it; numbers do not")
    labels = set(SHORTS.values())
    whole = len(SHORTS) > 40                         # the whole suite in one run: every label was made (a part of it makes fewer)
    every = {report.BIRD, report.SUBSONIC, report.SUPERSONIC, report.INDETERMINATE, report.ANGLE_NEEDED,
             "No physical conclusion", "No conclusion", "No conclusion yet", "Conclusion", "Tentative conclusion"}
    # asked in a part of the suite too, where it holds without being put to the test: the parts' counts must add up to a
    # whole run's (`main`), which tools/suite_counts.py holds every run to
    check(not whole or every <= labels, "and they cover every label the conclusion has"
          + ("" if whole else " (asked of a whole run; this is a part of one)"), ", ".join(sorted(every - labels)) if whole else "")


def main(argv=None):
    """Every check, or with `--part K/N` every Nth test function from the Kth (round-robin over their sorted names), so
    that N jobs side by side run each one once and their PASS counts add up to one whole run's. Added 2026-11-10 for
    Cannon, where this suite run whole is the second longest, after test_measurement (no suite runs faster on more
    than 4 CPUs)."""
    argv = sys.argv[1:] if argv is None else argv
    k, n = 1, 1
    if "--part" in argv:
        k, n = (int(x) for x in argv[argv.index("--part") + 1].split("/"))
        if not 1 <= k <= n:
            sys.exit(f"--part K/N needs 1 <= K <= N, not {k}/{n}")
    print("mcDonald UAP Toolkit — reduction self-check" + (f", part {k} of {n}" if n > 1 else ""))
    names = sorted(name for name, fn in globals().items() if name.startswith("test_") and callable(fn))
    for name in names[k - 1::n]:
        globals()[name]()
    if traffic.WARNS:
        print(f"\n{len(traffic.WARNS)} WARN (a count on drawn data in the yellow, not failed): " + "; ".join(traffic.WARNS))
    print(f"\n{'ALL PASS' if not FAIL else str(len(FAIL)) + ' FAILED: ' + ', '.join(FAIL)}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):           # a pipe or a log file on Windows is cp1252, and the checks' names have arrows
        _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
