"""Does this install measure correctly? Synthetic scenes with known answers.

These tests ship with the package and need no video data: each builds a scene
whose true answer is known by construction, then checks the library recovers
it. Run them after installing, before trusting a number from a real clip.

    python3 tests/test_measurement.py        # or: pytest tests/

The separate tests/test_golden.py checks the published results of real clips,
and needs the corpus.
"""
import math
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald import catalog, clip as clipmod, forensics as vf  # noqa: E402
import traffic  # noqa: E402 -- the binomial zone for checks on drawn data (E20)

RNG = np.random.default_rng(20260919)
FAIL = []


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}")
    if not cond:
        FAIL.append(label)
    return cond


def isotropic(h, w, scale=3.0, rng=None):
    """Cloud-like texture: smoothed noise, no preferred direction. From the module's RNG unless a test gives its own."""
    from scipy import ndimage
    return ndimage.gaussian_filter((rng or RNG).normal(0, 1, (h, w)), scale) * 400 + 128


def striated(h, w):
    """Sea-like texture: wave crests along one axis, so the correlation peak is
    much flatter along the crests (the aperture problem, on purpose)."""
    from scipy import ndimage
    a = ndimage.gaussian_filter(RNG.normal(0, 1, (h, w)), (1.0, 9.0))
    return a * 700 + 128


def roll(a, dx, dy):
    return np.roll(np.roll(a, dy, axis=0), dx, axis=1)


# ---------------------------------------------------------------- registration
def test_recovers_a_known_shift():
    """The ruler itself: shift a real-looking scene by a known amount."""
    print("\nregistration: a known rigid shift")
    base = isotropic(600, 900)
    bad = np.zeros(base.shape, bool)
    for dx, dy in ((20, 0), (-37, 11), (5, -23)):
        f = vf.shift_field(base, roll(base, dx, dy), bad, bad, tpl=128, stride=96, reach=120)
        con = vf.consensus(vf.good(f)[:, 3:5])
        ok = con is not None and abs(con[0][0] - dx) < 0.5 and abs(con[0][1] - dy) < 0.5
        check(ok, f"recovers ({dx:+d}, {dy:+d})",
              f"got ({con[0][0]:+.2f}, {con[0][1]:+.2f}) from {con[1]} templates" if con else "no consensus")


def test_two_layers_are_not_averaged():
    """The PR144 failure: two backgrounds at different ranges. A single
    consensus would return a blend of the two and name neither."""
    print("\nlayers: two backgrounds moving differently")
    h, w = 600, 900
    scene_a, scene_b = striated(h, w), isotropic(h, w)
    split = 300
    f0 = np.vstack([scene_b[:split], scene_a[split:]])
    f1 = np.vstack([roll(scene_b, 12, 0)[:split], roll(scene_a, 40, 0)[split:]])
    bad = np.zeros(f0.shape, bool)
    g = vf.good(vf.shift_field(f0, f1, bad, bad, tpl=128, stride=64, reach=120))
    lay = vf.layers_of(g)
    check(lay["groups"] == 2, "two motion groups, not one blended rate",
          f"groups={lay['groups']}, gap={lay.get('group_gap', 0):.1f} px")
    iso, stri = lay["isotropic"], lay["striated"]
    check(iso is not None and abs(iso[0][0] - 12) < 2, "the isotropic (cloud-like) layer",
          f"{iso[0][0]:+.1f} px from {iso[1]} templates (truth +12)" if iso else "not found")
    check(stri is not None and abs(stri[0][0] - 40) < 2, "the striated (sea-like) layer",
          f"{stri[0][0]:+.1f} px from {stri[1]} templates (truth +40)" if stri else "not found")
    if iso and stri:
        check(abs((stri[0][0] - iso[0][0]) - 28) < 3, "layer against layer",
              f"{stri[0][0] - iso[0][0]:.1f} px apart (truth 28)")
    mixed = vf.consensus(g[:, 3:5])
    if mixed is not None:
        print(f"         (a single consensus over both would have said {mixed[0][0]:+.1f} px "
              "-- a rate against neither layer)")


def test_a_slow_scene_is_not_held_by_a_pattern_on_the_sensor():
    """PR135 (2026-09-22, an agent's run): an island drifting 10 px/s behind fixed speckle
    and column stripes. Over 5 frames the scene moves 1.6 px, inside the +-4 px left out
    about zero, so zero shift is allowed -- and the pattern, which does not move, holds
    the estimate there: `layers` read 0.3 px/s for the scene, and the island's own hot
    building 10 px/s "against the background". A pair held still is measured again over
    a second. A scene that is still is still over a second too, and is said to be."""
    print("\nlayers: a slow scene behind a pattern that stays on the sensor")
    from scipy import ndimage
    from mcdonald import layers
    h, w = 480, 720
    scene = isotropic(h + 80, w + 80, scale=4.0)
    pattern = RNG.normal(0, 1, (h, w)) * 6 + np.tile(RNG.normal(0, 1, w) * 4, (h, 1))

    class Drifting:
        H, W, n0, n1, fps = h, w, 1, 40, 30.0
        v = (-0.30, -0.14)                                # px a frame: 9 and 4 px/s

        def rgb(self, n):
            g = ndimage.shift(scene, (self.v[1] * n, self.v[0] * n), order=3)[40:40 + h, 40:40 + w] * 0.15 + pattern
            return np.repeat(g[:, :, None], 3, 2)

    none = np.zeros((h, w), bool)
    for v, name in (((-0.30, -0.14), "drifting"), ((0.0, 0.0), "still")):
        clip = Drifting()
        clip.v = v
        layers._G.update(clip=clip, masks=dict(blocks=none, graphics=none, colour=True), rows=None, k=5, reach=245,
                         pos=None, longer=30)
        ga, ba = layers._bad(10)
        gb, bb = layers._bad(15)
        before, still = vf.shift_field_auto(ga, gb, ba, bb, reach=245)
        b = vf.consensus(vf.good(before)[:, 3:5])
        f = layers._pair(10)
        c = vf.consensus(vf.good(f)[:, 3:5])
        truth = 5 * np.array(v)
        if name == "drifting":
            check(still and b is not None and np.hypot(*(b[0] - truth)) > 1.0,
                  "over 5 frames alone the pattern holds a drifting scene near zero (the bug, drawn)",
                  f"({b[0][0]:+.2f}, {b[0][1]:+.2f}) px, truth ({truth[0]:+.2f}, {truth[1]:+.2f})" if b else "no consensus")
            check(set(f[:, -2]) == {layers.AGAIN} and c is not None and np.hypot(*(c[0] - truth)) < 0.15,
                  "measured again over a second, it is the scene's shift, given as a 5-frame shift",
                  f"({c[0][0]:+.2f}, {c[0][1]:+.2f}) px from {c[1]} templates" if c else "no consensus")
        else:
            check(set(f[:, -2]) == {layers.STILL} and c is not None and np.hypot(*c[0]) < 0.1,
                  "a scene that is still is still over a second too, and is marked so",
                  f"({c[0][0]:+.2f}, {c[0][1]:+.2f}) px" if c else "no consensus")


def test_a_picture_that_repeats_is_not_measured_again():
    """PR051's upload (2026-10-28, the maintainer's choice): the same picture again with new capture noise for a few
    frames, then a catch-up step of tens of pixels. A pair inside a hold is held still over k frames, and measured again
    over a second it was given that second's mean rate, so the catch-ups' motion was counted twice. Where a window's held
    pairs and catch-ups alternate, a held pair whose own field agrees on zero is unmoved and not measured again; a slow
    scene (no catch-ups), a slew easing in (one switch) and a catch-up whose match failed (no zero) are as before."""
    print("\nlayers: a picture that repeats and catches up")
    import subprocess
    from PIL import Image
    from mcdonald import layers, slew

    def field(dx, dy, n=12, a=0):
        r = RNG.normal(0, 0.05, (n, 2))
        return np.array([[a, 100 + 96 * i, 200, dx + r[i, 0], dy + r[i, 1], 0.9, 0.5, 0.6, 0.0, 100.0, 400.0, 400.0, 0.0, 0.0]
                         for i in range(n)])
    k, L, n0, n1 = 5, 30, 1, 90
    pairs = list(range(n0, n1 - k + 1))

    def run(kind_of):
        first = [(field(*kind_of(a)[0]), kind_of(a)[1]) for a in pairs]
        return layers.repeating(pairs, first, k, L, n0, n1)
    # catch-ups at every 8th frame: the 5 pairs that span one move 30 px, the 3 between are held at zero
    jumps = lambda a: ((30.0, 0.0), False) if any(a < j <= a + k for j in range(9, n1, 8)) else ((0.0, 0.0), True)
    w, un = run(jumps)
    held = [a for a in pairs if jumps(a)[1]]
    check(len(w) >= 3 and un <= set(held) and len(un) >= 0.8 * len(held),
          "held pairs between catch-ups are unmoved, in the windows where they alternate",
          f"{len(un)} of {len(held)} held pairs; windows {sorted(w)}")
    w, un = run(lambda a: ((0.03, -0.02), True))
    check(not w and not un, "a slow scene held still in every pair (PR135's island behind its pattern) is not a repeating picture")
    w, un = run(lambda a: ((0.0, 0.0), True) if a < 40 else ((20.0, 0.0), False))
    check(not un, "a slew easing in -- held, then moving -- switches once and is not one either", f"windows {sorted(w)}")
    w, un = run(lambda a: ((6.0, 0.0), True) if jumps(a)[1] else ((30.0, 0.0), False))
    check(w and not un, "a held pair whose own field does not agree on zero (a catch-up whose match failed) is measured again")
    # the zero it must agree on is the zero zone, with nearly every template in the one group (2026-10-28, PR051's
    # 10-13 s): a repeated capture of one picture lands 0.3-1.9 px from the last, and a catch-up along the terrain's
    # streaks whose match failed is matched at zero by a few templates only (603-605: 16 of 79)
    held = [a for a in pairs if jumps(a)[1]]
    w, un = run(lambda a: ((1.5, -0.2), True) if jumps(a)[1] else ((30.0, 0.0), False))
    check(w and len(un) >= 0.8 * len(held), "a held pair whose every template agrees on 1.5 px (the capture's jitter, inside the zero zone) is unmoved",
          f"{len(un)} of {len(held)}")

    def minority(a):                                          # 8 templates at zero among 38, the rest spread over +-100 px
        xs = [0.0] * 8 + list(np.linspace(-100, 100, 30))
        return np.array([[a, 100 + 40 * i, 200, x, 0.0, 0.9, 0.5, 0.6, 0.0, 100.0, 400.0, 400.0, 0.0, 0.0] for i, x in enumerate(xs)])
    first = [(minority(a) if jumps(a)[1] else field(30.0, 0.0), jumps(a)[1]) for a in pairs]
    w, un = layers.repeating(pairs, first, k, L, n0, n1)
    check(w and not un, "one matched at zero by eight of its 38 templates (a catch-up along streaks whose match failed) is not",
          f"windows {len(w)}, unmoved {len(un)}")
    got, n = layers.held_but_moved([(field(108.0, 0.4), True), (field(0.05, -0.02), True), (field(30.0, 0.0), False)])
    check(n == 1 and [x for _, x in got] == [False, True, False],
          "a pair called held whose own field, zero allowed, agrees on 108 px moved (PR051's streaky terrain, frames 439-441); "
          "one that agrees on zero is still held")

    # end to end, through `measure`: the picture held 8 frames with new noise in each, then 30 px on
    h, wd = 360, 540
    scene = isotropic(h + 40, wd + 400, scale=4.0)
    x_of = lambda n: 30.0 * ((n - 1) // 8)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "frames"
        src.mkdir()
        noise = np.random.default_rng(5)
        for n in range(1, 61):
            x = int(x_of(n))
            g = scene[20:20 + h, 300 - x:300 - x + wd] + noise.normal(0, 2, (h, wd))
            Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).save(src / f"f{n:05d}.png")
        video = Path(td) / "repeats.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(src / "f%05d.png"), "-c:v", "ffv1",
                        "-pix_fmt", "gray", str(video)], check=True)
        clip = clipmod.Clip(video, src)
        none = np.zeros((h, wd), bool)
        masks = dict(blocks=none, graphics=none, colour=True)
        found = layers.measure(clip, masks, k=5, out=str(Path(td) / "r"), procs=2, say=lambda *_: None)
        fr, _, dx, dy, kk, _ = slew.read_layers(Path(td) / "r_layers.csv")
        hs = found.fields["held_still"]
        inside = np.array([x_of(a) == x_of(a + 5) for a in fr])
        frames, X, _, _, _ = slew.scene_path(fr, dx, dy, kk)
        end = np.flatnonzero(np.isfinite(X))[-1]                  # the last frame the chain reaches
        truth = x_of(frames[end]) - x_of(frames[0])
        check(hs["unmoved_share"] > 0.25 and np.mean(dx[inside] == 0.0) >= 0.8 and abs(X[end] - truth) <= 0.08 * truth,
              "measured end to end: the held pairs read zero, and the chained path is the catch-ups' sum",
              f"unmoved {hs['unmoved_share']:.0%}, zero in {np.mean(dx[inside] == 0.0):.0%} of the holds; path {X[end]:.1f} px "
              f"against {truth:.0f}")
        check("between the catch-up steps of a picture that repeats" in found.result.get("scene held still", ""),
              "and the stage says so", found.result.get("scene held still", "")[-110:])
        rule = layers.repeating
        try:                                          # the rule taken out: the second's mean rate on every hold (the bug, drawn)
            layers.repeating = lambda *a: (set(), set())
            layers.measure(clip, masks, k=5, out=str(Path(td) / "o"), procs=2, say=lambda *_: None, fresh=True)
        finally:
            layers.repeating = rule
        fo, _, ox, oy, ko, _ = slew.read_layers(Path(td) / "o_layers.csv")
        _, XO, _, _, _ = slew.scene_path(fo, ox, oy, ko)
        check(XO[end] > 1.2 * truth, "without the rule the holds take the second's mean rate and the path is overcounted",
              f"path {XO[end]:.1f} px against {truth:.0f}")


def test_each_template_weighed_by_its_own_error():
    """K9 (2026-10-28): each template's error from the curvature of its correlation peak, and the consensus a mean
    weighed by it. A template whose runner-up is within the gap of its peak (a scene streaked across the picture:
    PR051's terrain, where 55 of 69 templates were so) is sure only across the line to it: it joins the group across
    it and fixes nothing along it, the sharp few fix the shift along the streaks, and a pair's error is never less
    than its members' scatter supports. The shift's error reaches the layers CSV and weighs the scene's chain."""
    print("\nregistration: each template weighed by its own error")
    import subprocess
    from scipy import ndimage
    from PIL import Image
    from mcdonald import layers, slew
    h, w = 600, 900
    bad = np.zeros((h, w), bool)
    truth = np.array([12.3, -4.7])
    rstd = lambda x: 1.4826 * np.median(np.abs(x - np.median(x)))
    # Its own draws, not the module's RNG: that one is shared with every test before this one in the same part, so
    # adding a test anywhere drew this one afresh, and check 1's median sits near its floor on 2 of 40 draws (2026-11-13)
    own = np.random.default_rng(1)

    def pair(big, noise=8.0, mixed=None, rng=own):
        a = big[40:40 + h, 40:40 + w] + rng.normal(0, noise, (h, w))
        b = ndimage.shift(big, (truth[1], truth[0]), order=3)[40:40 + h, 40:40 + w]
        if mixed:                                          # the right half moved `mixed` px further along x
            b2 = ndimage.shift(big, (truth[1], truth[0] + mixed), order=3)[40:40 + h, 40:40 + w]
            b = np.where(np.arange(w)[None, :] < w // 2, b, b2)
        return a, b + rng.normal(0, noise, (h, w))

    # 1. an isotropic texture, white noise in both frames: the error each peak gives is about the residual
    a, b = pair(isotropic(h + 80, w + 80, rng=own))
    f = vf.shift_field(a, b, bad, bad, tpl=128, stride=96, reach=120)
    g = vf.good(f)
    d = g[:, 3:5] - truth
    m2 = np.array([dd @ np.array([[r[10], r[12]], [r[12], r[11]]]) @ dd for dd, r in zip(d, g)])
    check(len(g) >= 20 and (g[:, 13] == 0).all() and 0.25 < np.median(m2) / 1.386 < 4,
          "an isotropic template's own error from its peak is about its residual (the Mahalanobis residual near 2)",
          f"{len(g)} templates, median chi2 {np.median(m2):.2f}, residual {rstd(d[:, 0]):.3f}, {rstd(d[:, 1]):.3f} px")
    lay = vf.layers_of(f)
    c = lay["all"]
    rigid = np.sqrt(np.diag(c[2])) if c else None
    check(c is not None and c[2] is not None and np.hypot(*(c[0] - truth)) < 0.1 and (rigid < 0.1).all(),
          "the pair's weighted shift is the truth, with its covariance",
          f"({c[0][0]:+.3f}, {c[0][1]:+.3f}) +/- ({rigid[0]:.3f}, {rigid[1]:.3f}) from {c[1]}" if c else "no consensus")
    # 2. the same, the right half moved 1.5 px further: the error grows to what the members' scatter supports
    a, b = pair(isotropic(h + 80, w + 80, rng=own), mixed=1.5)
    c = vf.layers_of(vf.shift_field(a, b, bad, bad, tpl=128, stride=96, reach=120))["all"]
    loose = np.sqrt(np.diag(c[2])) if c else None
    check(c is not None and loose[0] > 5 * rigid[0] and 0.05 < loose[0] < 0.5,
          "a scene not rigid within the tolerance gives its error from the members' scatter, not the peaks",
          f"+/-{loose[0]:.3f} px in x against {rigid[0]:.3f} rigid (half the templates 1.5 px off: about 0.75 / sqrt(n))"
          if c else "no consensus")
    # 3. streaks across the picture, as PR051's terrain: the runner-up 13 px along them at the peak's height, so a
    #    template is sure only across; three sharp patches, each inside one template, fix the shift along them.
    #    Drawn from a generator of their own: a patch makes its template sure, and a neighbour's too where that
    #    neighbour sees it 13 px along the streaks, so the count of sure templates swings with the draw (2-6 over
    #    24 seeds); this seed gives 5, between the three the group needs and the floor of 8
    rng = np.random.default_rng(2)
    big = ndimage.gaussian_filter(rng.normal(0, 1, (h + 80, w + 80)), (1.0, 40.0)) * 2500 + 128
    sharp = big.copy()
    for (y, x) in ((216, 216), (408, 600), (504, 888)):   # template centres (rows 112, 304, 400; columns 112, 496, 784), +40
        sharp[y - 40:y + 40, x - 40:x + 40] = ndimage.gaussian_filter(rng.normal(0, 1, (80, 80)), 3.0) * 400 + 128
    a, b = pair(sharp, noise=4.0, rng=rng)
    f = vf.shift_field(a, b, bad, bad, tpl=128, stride=96, reach=120)
    g, r = vf.good(f), vf.ridged(f)
    old = vf.consensus(g[:, 3:5])
    lay = vf.layers_of(f)
    c = lay["all"]
    e = np.sqrt(np.diag(c[2])) if c else None
    check(len(r) >= 8 and 3 <= len(g) < 8 and old is None,
          "on the streaks most templates are sure only across them; the sharp ones are under the floor of 8 (the old rule's)",
          f"{len(r)} ridge, {len(g)} sure both ways")
    check(c is not None and np.hypot(*(c[0] - truth)) < 0.5 and c[1] >= 8 and e[0] > 2 * e[1],
          "with them counted across the streaks the group is found, the shift from the sharp ones along them, its "
          "error larger along", f"({c[0][0]:+.2f}, {c[0][1]:+.2f}) +/- ({e[0]:.3f}, {e[1]:.3f}) from {c[1]}" if c else "none")
    # with no sharp patch the templates vote (2026-10-28, PR051's catch-up steps of 70-140 px along its streaks with 0-2
    # sharp templates): each ridge template's peak is its vote for a place along the streaks, and the largest cluster
    # is the group where it leads every other cluster a ridge's length away by VOTE_LEAD sigmas; its error along is
    # at least the votes' own scatter. Drawn streaks vote as one; a vote split between two places is none.
    a, b = pair(big, noise=4.0, rng=rng)
    f = vf.shift_field(a, b, bad, bad, tpl=128, stride=96, reach=120)
    vote = vf.layers_of(f)["all"]
    ev = np.sqrt(np.diag(vote[2])) if vote else None
    check(len(vf.good(f)) < 3 and vote is not None and np.hypot(*(vote[0] - truth)) < 1.0 and vote[1] >= 8
          and ev[0] >= vf.VOTE_FLOOR_PX and ev[0] > ev[1],
          "with no sharp patch the templates' vote along the streaks finds the shift, its error along no less than the vote's scatter",
          f"({vote[0][0]:+.2f}, {vote[0][1]:+.2f}) +/- ({ev[0]:.2f}, {ev[1]:.3f}) from {vote[1]}, {len(vf.good(f))} sure" if vote else "none")
    a, b = pair(big, noise=4.0, mixed=13.0, rng=rng)
    split = vf.layers_of(vf.shift_field(a, b, bad, bad, tpl=128, stride=96, reach=120))["all"]
    check(split is None, "a vote split between two places 13 px apart (half the streaks moved 13 px further) is no consensus",
          "" if split is None else f"({split[0][0]:+.1f}, {split[0][1]:+.1f}) from {split[1]}")
    # 4. the chain weighs each pair by its error: a pair that says 30 +/- 100 px among pairs saying 10 +/- 0.1 barely moves it
    fr = np.arange(1, 11)
    dx, dy = np.full(10, 10.0), np.zeros(10)
    err = np.full((10, 2), 0.1)
    dx[4], err[4] = 30.0, 100.0
    frames, X, _, _, _, E = slew.scene_path(fr, dx, dy, 2, err=err)
    check(abs(X[-1] - 5 * (len(frames) - 1)) < 0.5 and np.isfinite(E[-1, 0]) and 0.05 < E[-1, 0] < 0.5,
          "the chain weighs each pair's shift by its error, and carries the path's own",
          f"path {X[-1]:.2f} px over {len(frames) - 1} steps, +/-{E[-1, 0]:.3f}")
    # 5. end to end: `layers` writes the error, `slew.read_layers` reads it, the chain is within its error of the truth
    scene = isotropic(h + 40, w + 400, scale=4.0, rng=own)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "frames"
        src.mkdir()
        v = 3.0                                             # px a frame, a rigid pan
        for n in range(1, 21):
            gg = ndimage.shift(scene, (0, -v * (n - 1)), order=3)[20:20 + h, 200:200 + w] + RNG.normal(0, 2, (h, w))
            Image.fromarray(np.clip(gg, 0, 255).astype(np.uint8)).save(src / f"f{n:05d}.png")
        video = Path(td) / "pan.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(src / "f%05d.png"), "-c:v", "ffv1",
                        "-pix_fmt", "gray", str(video)], check=True)
        clip = clipmod.Clip(video, src)
        masks = dict(blocks=bad, graphics=bad, colour=True)
        found = layers.measure(clip, masks, k=5, out=str(Path(td) / "p"), procs=2, say=lambda *_: None)
        fl, _, ddx, ddy, kk, _, er = slew.read_layers(Path(td) / "p_layers.csv", errors=True)
        frames, X, _, S, _, E = slew.scene_path(fl, ddx, ddy, kk, err=er)
        end = np.flatnonzero(np.isfinite(X))[-1]
        tr = -v * (frames[end] - frames[S == S[end]][0])    # the content moves left; from its stretch's start
        se = found.fields["shift_error_px"]
        check(np.isfinite(er[np.isfinite(ddx)]).all() and se and se["median"][0] < 0.5
              and abs(X[end] - tr) < max(3 * E[end, 0], 0.3),
              "end to end: every measured pair has its error in the CSV, and the chain reaches the truth within it",
              f"path {X[end]:.2f} +/- {E[end, 0]:.3f} against {tr:.0f}; pairs' median error {se['median'][0]:.3f} px")


def test_the_zncc_window_variance_is_summed_in_float64():
    """The audit of 2026-09-26 (§4.5): shift_field normalised each placement by a window variance
    summed in float32 as E[x²] - E[x]², which cancels catastrophically where a window is nearly
    flat, and a flat-sky template then matched rounding noise. The whole frame's summed-area
    tables in float64 give the same box sums where float32 was fine, and the true variance
    where it was not."""
    print("\nshift_field: the window variance in float64")
    rng = np.random.default_rng(3)
    a = rng.normal(0, 1, (300, 400)).astype(np.float32)
    box, alt = vf.boxsum(a, 128, 128), vf.box_of(vf.integral(a), 0, 300, 0, 400, 128, 128)
    check(box.shape == alt.shape and np.allclose(box, alt, rtol=0, atol=1e-3 * np.abs(box).max()),
          "box sums from the summed-area table are the direct ones", f"largest difference {np.abs(box - alt).max():.2g}")
    # A band-passed frame with texture in one part and sky, flat but for faint noise, in the other: the
    # running sums over the whole window reach the texture's millions, where a float32 step is 1 or 2,
    # and a flat patch's own sum of squares (a fraction of one) comes out as anything. A nearly flat
    # template -- sky, as in frame a -- then matches sky anywhere, with peaks far above 1; in float64 it
    # is found where it is, with a peak of 1 and nothing above it.
    img = np.zeros((400, 400), np.float32)
    img[:, :200] = rng.normal(0, 30, (400, 200))
    img[:, 200:] = rng.normal(0, 0.01, (400, 200))
    tpl_ = img[170:234, 290:354].copy()
    S1, S2 = vf.integral(img), vf.integral(img.astype(np.float64) ** 2)
    s1, s2 = vf.box_of(S1, 0, 400, 0, 400, 64, 64), vf.box_of(S2, 0, 400, 0, 400, 64, 64)
    good_norm = np.sqrt(np.maximum(s2 - s1 * s1 / 4096, 1e-6))
    c64, c32 = vf.zncc(tpl_, img, norm=good_norm), vf.zncc(tpl_, img)
    at64, at32 = tuple(map(int, np.unravel_index(np.argmax(c64), c64.shape))), tuple(map(int, np.unravel_index(np.argmax(c32), c32.shape)))
    check(at64 == (170, 290) and abs(c64[170, 290] - 1.0) < 1e-3 and (c64 <= 1.001).all(),
          "with the sums in float64 a sky template is found where it is, with a peak of 1 and nothing above it",
          f"peak {c64.max():.4f} at {at64}")
    check(not (at32 == (170, 290) and abs(c32[170, 290] - 1.0) < 1e-3 and (c32 <= 1.001).all()),
          "summed in float32 it is not (the trap, drawn)", f"peak {c32.max():.3g} at {at32}")
    # on textured frames the two agree, and shift_field's rows are what they were
    base = isotropic(400, 600, scale=3.0) * 40
    bad = np.zeros(base.shape, bool)
    f = vf.shift_field(base, roll(base, 7, -3), bad, bad, tpl=128, stride=96, reach=60)
    g = vf.good(f)
    check(len(g) >= 4 and np.allclose(g[:, 3:5], (7, -3), atol=0.05),
          "and a drawn shift is found to 0.05 px, as before", f"{len(g)} templates, median ({np.median(g[:, 3]):+.3f}, {np.median(g[:, 4]):+.3f})")
    # 2026-11-14: every placement's normalisation and mask count are read from the tables once a frame
    # (`forensics.placed`) and each template's region takes its part, where each template read its own region's box
    # sums (a quarter of `layers` on a CPU). The same four table entries in the same order: the same fields to the
    # bit, held here against the way it was, with masks inside the frame and at its edge, and a reach past the frame.
    def per_template(ga, gb, bad_a, bad_b, tpl=128, stride=96, reach=60, zs=(4, -1)):
        ha, hb = vf.bandpass(ga), vf.bandpass(gb)
        H, W = ga.shape
        S1, S2, SB = vf.integral(hb), vf.integral(hb.astype(np.float64) ** 2), vf.integral(bad_b)
        out = [[] for _ in zs]
        for y0 in vf.template_rows(H, tpl, stride):
            for x0 in range(16, W - tpl - 16, stride):
                if bad_a[y0:y0 + tpl, x0:x0 + tpl].any():
                    continue
                ys, ye, xs, xe = max(0, y0 - reach), min(H, y0 + tpl + reach), max(0, x0 - reach), min(W, x0 + tpl + reach)
                s1, s2 = vf.box_of(S1, ys, ye, xs, xe, tpl, tpl), vf.box_of(S2, ys, ye, xs, xe, tpl, tpl)
                c = vf.zncc(ha[y0:y0 + tpl, x0:x0 + tpl], hb[ys:ye, xs:xe], norm=np.sqrt(np.maximum(s2 - s1 * s1 / (tpl * tpl), 1e-6)))
                c = np.where(vf.box_of(SB, ys, ye, xs, xe, tpl, tpl) > 0, -1.0, c)
                mean = float(ga[y0:y0 + tpl, x0:x0 + tpl].mean())
                for z, rows in zip(zs, out):
                    q = vf._peak(c, y0 - ys, x0 - xs, z, tpl)
                    if q is not None:
                        rows.append((7, x0 + tpl / 2, y0 + tpl / 2) + q[:6] + (mean,) + q[6:])
        return [np.array(r, dtype=np.float64).reshape(-1, len(vf.SHIFT_COLS)) for r in out]
    moved_ = roll(base, 7, -3)
    bad_a, bad_b = bad.copy(), bad.copy()
    bad_a[150:190, 300:420] = True                         # a block over the picture
    bad_b[150:190, 300:420] = True
    bad_b[:6], bad_b[:, -6:] = True, True                  # and the frame's edge in frame b
    same, rows = True, 0
    exact, vf.EXACT = vf.EXACT, False          # the tables' arrangement, held with the maps' own values (as `_peak` reads
    try:                                       # them); with the peak's numbers exact (G9.2) the tables are the same ones
        for kw in (dict(reach=60), dict(reach=900, stride=144), dict(reach=40, tpl=64, stride=48)):
            new = vf.shift_field(base, moved_, bad_a, bad_b, a=7, zeros=(4, -1), **kw)
            old = per_template(base, moved_, bad_a, bad_b, zs=(4, -1), **kw)
            rows += sum(len(f) for f in old)
            same = same and all(np.array_equal(x, y, equal_nan=True) for x, y in zip(new, old))
    finally:
        vf.EXACT = exact
    check(same and rows > 40, "each placement's normalisation and mask read once a frame: the fields the same to the bit as "
                              "when each template read its own region's", f"{rows} rows over three searches")


def _breathing_clip(td, v, frames=70, h=480, w=640):
    """A scene sliding by v px/frame behind a fixed pattern four times as strong that breathes with the gain, written losslessly."""
    import subprocess
    from PIL import Image
    from scipy import ndimage
    rng = np.random.default_rng(113)
    src = Path(td) / "src"
    src.mkdir()
    big = ndimage.gaussian_filter(rng.normal(0, 1, (h + 80, w + 700)), 3.0)
    big = 5.0 * big / big.std()
    pattern = ndimage.gaussian_filter(rng.normal(0, 1, (h, w)), 1.5)
    pattern = 20.0 * pattern / pattern.std()
    for n in range(1, frames + 1):
        scene = ndimage.shift(big, (v[1] * n, v[0] * n), order=1, mode="wrap")[40:40 + h, 350:350 + w]
        gain = 1.0 + 0.25 * np.sin(2 * np.pi * n / 23.0)
        g = 110.0 + scene + gain * pattern + rng.normal(0, 1.0, (h, w))
        Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).save(src / f"f{n:05d}.png")
    video = Path(td) / "breathes.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(src / "f%05d.png"), "-c:v", "ffv1", "-pix_fmt", "gray", str(video)], check=True)
    return video, src


def test_a_scene_behind_a_pattern_that_breathes():
    """B3 and B4 of the biology survey (2026-11-01). `layers` matches templates, and a pattern fixed on the sensor matches best at no
    shift, so a scene sliding behind one is "held still even over a second": 13 of the 14 reference cases say so. Each pixel's mean over a
    block out, the templates can see the scene, and the block's own reading reads it with no templates at all. Anything that stays put has
    a real cross-spectrum however it breathes with the gain, and a shift makes it imaginary. The reading goes to the stage's own file:
    every number `layers` gave before, its CSV and its NO POWER are what they were, because `slew`, `camera` and the report read those
    columns and could not tell where a shift came from."""
    print("\nlayers: a scene behind a pattern that breathes")
    import csv
    from mcdonald import layers, scene, slew
    v = (6.0, 1.5)
    with tempfile.TemporaryDirectory() as td:
        video, src = _breathing_clip(td, v)
        clip = clipmod.Clip(video, src)
        none = np.zeros((clip.H, clip.W), bool)
        masks = dict(blocks=none, graphics=none, colour=True)
        quiet = lambda *_: None
        plain = layers.measure(clip, masks, k=5, out=str(Path(td) / "a"), procs=2, say=quiet)
        lines = []
        asked = layers.measure(clip, masks, k=5, out=str(Path(td) / "b"), procs=2, say=lines.append, scene=True)
        hs = plain.fields["held_still"]
        check(hs["still_again_share"] > 0.5 and any(t == "layers" and "held still" in w for t, w in plain.no_power),
              "the pattern holds the templates at zero: the scene is held still even over a second, and NO POWER says so",
              f"still again in {hs['still_again_share']:.0%} of pairs")
        read = Path(td) / "b_scene.csv"
        check(read.exists() and "scene" in asked.fields and "scene" not in plain.fields and str(read) in asked.files,
              "asked for, the reading is the stage's own, in its own file and its own field")
        with open(read, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        got = [(float(r["tpl_vx_px_frame"]), float(r["tpl_vy_px_frame"])) for r in rows if r["tpl_vx_px_frame"]]
        check(len(got) >= 1 and all(np.hypot(a - v[0], b - v[1]) < 0.3 for a, b in got),
              "the third pass: each pixel's block mean out, the same templates read the scene", f"{got} against {v}")
        check(rows and all(r["passed"] == "True" for r in rows) and all(np.hypot(float(r["vx_px_frame"]) - v[0], float(r["vy_px_frame"]) - v[1]) < 0.5 for r in rows),
              "the block's own reading reads it with no templates",
              "; ".join(f"({r['vx_px_frame']}, {r['vy_px_frame']}) z {float(r['z']):.0f}" for r in rows))
        same = (Path(td) / "a_layers.csv").read_bytes() == (Path(td) / "b_layers.csv").read_bytes()
        check(same, "and <tag>_layers.csv is the same to the byte: no consumer of it can take a block reading by accident")
        a, b = dict(plain.fields), dict(asked.fields)
        b.pop("scene")
        extra = {k: v for k, v in asked.result.items() if k not in plain.result}
        check(a == b and {k: v for k, v in asked.result.items() if k in plain.result} == plain.result,
              "every field and line `layers` gave is what it was")
        was, now = [w for t, w in plain.no_power if t == "layers"], [w for t, w in asked.no_power if t == "layers"]
        check(len(asked.no_power) == len(plain.no_power) and len(now) == 1 and "held still" not in now[0] and layers.UNDER_WORDS in now[0]
              and "1 of 1 blocks" in now[0] and "not measured" in now[0] and "held still on screen" in was[0]
              and layers.scene_state(asked.fields)["state"] == "under" and layers.scene_state(plain.fields)["state"] == "held",
              "its NO POWER stands, and no longer calls a scene held still that the block reading read moving (2026-11-13, IDEAS.md GL4)",
              now[0][:150])
        check(list(extra) == ["the scene under the sensor's pattern"] and "1 of 1" in extra[list(extra)[0]] and "6.0" in extra[list(extra)[0]],
              "and one line beside the NO POWER says the scene was read, at its speed (the maintainer's choice: beside, not in its place)",
              str(extra)[:150])
        fa, _, dx, _, _, _ = slew.read_layers(Path(td) / "b_layers.csv")
        check(np.nanmax(np.abs(dx)) < 2.0, "`slew` still sees a scene held still: it is turned on by name or not at all", f"largest shift {np.nanmax(np.abs(dx)):.2f} px over 5 frames")
        caches = sorted(p.name.split("_")[1] for p in src.glob("bg_*.npz"))
        check(caches == ["layers", "scene"], "one cache of each: the templates' key did not move, so every earlier cache still holds", str(caches))
        said = []
        layers.measure(clip, masks, k=5, procs=2, say=said.append, scene=True)
        check(any("templates from" in x for x in said) and any("the scene's blocks from" in x for x in said),
              "and both come back from their caches")
    with tempfile.TemporaryDirectory() as td:
        video, _ = _breathing_clip(td, (0.0, 0.0))
        rows = scene.judged(scene.read_clip(video, procs=0))
        check(rows and not any(r["passed"] for r in rows), "the same pattern breathing with nothing behind it reads nothing",
              "; ".join(f"z {r['z']:.1f}: {r['reason']}" for r in rows))


def test_the_block_reading_and_its_gate():
    """The scene reading's own parts, on drawn blocks (2026-11-01). A texture carried along v is read at v, in `layers`' sign (+x right,
    +y down), and its two halves show one picture. The same texture staying put, however it breathes, gives no reading. Something that
    wanders without travelling, the wide soft blotches of PR135's frames, does not last across the block. A frozen picture says so."""
    print("\nscene: the block reading and its gate")
    from scipy import ndimage
    from mcdonald import scene
    rng = np.random.default_rng(38)
    T, h, w = 60, 240, 320
    big = ndimage.gaussian_filter(rng.normal(0, 1, (h + 300, w + 600)), 4.0)
    big = 6.0 * big / big.std()

    def carried(vx, vy, noise=1.0):
        return np.array([ndimage.shift(big, (vy * t, vx * t), order=1, mode="wrap")[150:150 + h, 300:300 + w] + rng.normal(0, noise, (h, w))
                         for t in range(T)], np.float32) + 100

    for v in ((7.0, 2.0), (-5.0, 3.0)):
        b = scene.read_block(carried(*v), seed=1)
        q = scene.velocity(b)
        ok, why = scene.judge(b)
        check(ok and np.hypot(q[0] - v[0], q[1] - v[1]) < 0.4, f"a texture carried by {v} px/frame is read there, in `layers`' sign",
              f"({q[0]:+.2f}, {q[1]:+.2f}), z {b['z']:.0f}, stack {b['gain']:.1f} against {b['gain_back']:.1f} backward, halves {b['hold']:.2f}: {why}")
    b = scene.read_block(carried(7.0, 2.0)[:, ::-1], seed=1)
    check(abs(scene.velocity(b)[1] + 2.0) < 0.4, "turned upside down, its y goes the other way", f"{scene.velocity(b)}")
    still = big[150:150 + h, 300:300 + w]
    breathing = np.array([100 + still * (1 + 0.3 * np.sin(t / 3.0)) + rng.normal(0, 1, (h, w)) for t in range(T)], np.float32)
    b = scene.read_block(breathing, seed=2)
    check(not scene.judge(b)[0], "a picture that stays put and breathes with the gain is not read: its cross-spectrum is real", f"z {b['z']:.1f}: {scene.judge(b)[1]}")
    g = ndimage.gaussian_filter(rng.normal(0, 1, (h, w)), 12.0)
    out = []
    for t in range(T):
        n = ndimage.gaussian_filter(rng.normal(0, 1, (h, w)), 12.0)
        g = 0.9 * g + np.sqrt(1 - 0.81) * n
        out.append(100 + 300.0 * g + rng.normal(0, 1, (h, w)))
    b = scene.read_block(np.array(out, np.float32), seed=3)
    check(not scene.judge(b)[0], "blotches that wander without travelling are not read either", f"z {b['z']:.1f}, halves {b['hold']}: {scene.judge(b)[1]}")
    frozen = np.repeat(carried(0.0, 0.0, 0.0)[:1], T, axis=0) + 0
    b = scene.read_block(frozen, seed=4)
    check(scene.judge(b) == (False, "the picture is frozen"), "a frozen picture is said to be one", str(scene.judge(b)))
    base = dict(vx=30.0, vy=0.0, down=3, changing=1.0, z=50.0, gain=4.0, gain_back=1.0, hold=0.3)
    check(scene.judge(base) == (True, "read"), "a reading past every test stands", str(scene.judge(base)))
    for change, word in ((dict(vx=2.5), "too slow"), (dict(vx=90.0), "the edge of the search"), (dict(gain_back=3.5), "does not tell v from -v"),
                         (dict(hold=0.05), "does not last"), (dict(hold=None), "does not last"), (dict(z=15.0), "no peak"), (dict(changing=0.2), "frozen")):
        check(word in scene.judge(dict(base, **change))[1], f"{change}: refused, and says why", scene.judge(dict(base, **change))[1])
    fast, slow = dict(base, fine_vx=31.0, fine_vy=0.5), dict(base, vx=6.0, fine_vx=4.0, fine_vy=0.0)
    check(scene.velocity(fast) == (31.0, 0.5) and scene.velocity(slow) == (6.0, 0.0) and scene.velocity(dict(fast, fine_vx=10.0)) == (30.0, 0.0),
          "the band above is believed on a fast scene and near the low band's reading, and not on a slow one or far from it")
    S = np.full((81, 81), 0.0)
    vs = np.arange(-2.0, 2.01, 0.05)
    yy, xx = np.meshgrid(vs, vs, indexing="ij")
    S = 3.0 * np.exp(-((xx - 0.5) ** 2 + (yy + 0.5) ** 2) / 0.02) + 2.0 * np.exp(-((xx + 0.75) ** 2 + (yy - 1.0) ** 2) / 0.02)
    check(np.allclose(scene.second_peak(S, vs, (0.5, -0.5))[:2], (-0.75, 1.0), atol=0.06), "two places in S: the second is a true peak, not the first's shoulder",
          str(scene.second_peak(S, vs, (0.5, -0.5))))
    check(scene.block_starts(1, 200) == [1, 61, 121] and scene.block_starts(1, 20) == [] and scene.block_starts(380, 440) == [380]
          and len(scene.block_starts(1, 6000, 12)) == 12, "blocks lie end to end, or a sample of them spreads over the clip; under 30 frames there is none")
    empty = [dict(start=1, vx=None, passed=False, reason="too few frames")]
    check(scene.judged(empty)[0]["passed"] is False and scene.summary(empty)["read"] == 0 and scene.said(scene.summary(empty)),
          "a block with nothing to read is counted and said, not an error")


def test_a_pair_whose_templates_do_not_agree_is_not_held_still():
    """PR058 (2026-11-13, IDEAS.md GL4): a sea streaked along its own motion crosses the picture at 20 px a frame behind an
    object the sensor follows. Half of `layers`' pairs were "held still even over a second", in runs of two or three
    between pairs that read 110 px, and the report said the picture behind the object held still. In such a pair
    nearly every template is matched well 94-115 px along the streaks, but each is sure only across them, they do not
    agree to the 6 px a consensus asks, and the second pass, over 30 frames, looks for a shift of 600 px inside 245. A
    pair is held where its templates match at no shift, not where they fail to agree on one: a pair left STILL whose own
    field, zero allowed, has most of its templates matched well away from zero -- and those sit, in the median, away
    from zero too -- moved and was not read (`layers.LOST`). A scene truly held, one with nothing in it to match, a
    still scene of long streaks whose matches scatter about zero, and a pair the second pass read, are as before."""
    print("\nlayers: a pair whose templates do not agree is not held still")
    from mcdonald import layers
    rng = np.random.default_rng(58)

    def field(dx, pk=0.9, a=0):
        return np.array([[a, 100 + 40 * i, 200, x, -1.0 if abs(x) > 5 else 0.0, pk, pk - 0.02, 0.1, 0.0, 100.0, 400.0, 400.0, 0.0, 12.0]
                         for i, x in enumerate(dx)])
    sea = list(rng.uniform(94, 115, 30)) + [48.0, 53.0, 57.0, 128.0, 146.0] + [0.0] * 5          # PR058's 11199: 42 placed, 9 at zero
    still = list(rng.normal(0, 0.3, 40))                                                         # a scene, or a pattern, at no shift
    streaks = list(rng.normal(0, 25, 40))                                  # still, and streaked: matched anywhere along the streaks
    own = {"a sea crossing along its streaks": layers.own_field(field(sea)), "a held scene": layers.own_field(field(still)),
           "a still scene of long streaks": layers.own_field(field(streaks)), "nothing to match": layers.own_field(field(sea, pk=0.2)),
           "five templates": layers.own_field(field(sea[:5]))}
    check(own["a sea crossing along its streaks"][:4] == (40, 40, 35, 5) and abs(own["a sea crossing along its streaks"][4] - 104) < 6
          and own["a held scene"][:4] == (40, 40, 0, 40) and own["nothing to match"][1:3] == (0, 0) and layers.own_field(np.zeros((0, 14))) == (0, 0, 0, 0, 0.0, 0.0)
          and own["a still scene of long streaks"][2] <= 20,
          "a held pair's own field in numbers: templates placed, matched well, those past 5 px on the median shift's side of zero, at zero, "
          "and the median shift", str({k: tuple(round(x, 1) for x in v) for k, v in own.items()}))
    rows = lambda how: np.array([(i, how) + v for i, v in enumerate(own.values())], float)
    names = list(own)
    lost = layers.lost_pairs(rows(layers.STILL))
    check({names[i] for i in lost} == {"a sea crossing along its streaks"},
          "of the pairs left still, the one whose templates sit along the sea's shift moved and was not read; a held scene, a still "
          "scene of streaks (its matches scatter either side of zero), one with nothing to match and one with too few templates stay held",
          str(sorted(names[i] for i in lost)))
    check(not layers.lost_pairs(rows(layers.AGAIN)) and not layers.lost_pairs(rows(layers.UNMOVED)) and not layers.lost_pairs(np.zeros((0, len(layers.OWN_COLS)))),
          "a pair the second pass read over a second, or one between a repeating picture's catch-ups, keeps its reading")
    check(layers._how(False, None) == layers.MOVED and layers._how(True, (None, True)) == layers.STILL and layers._how(True, (None, False)) == layers.AGAIN
          and layers._how(True, (None, True), unmoved=True) == layers.UNMOVED and layers._how(True, None) == layers.MOVED,
          "and each pair's label is the one its rows carry")

    # end to end, through `measure`: a drawn sea streaked along its own motion, 20 px a frame, noisy enough that the
    # templates' matches scatter along the streaks (the drawing that reproduced PR058's failure: the session's notes)
    import csv
    import subprocess
    from PIL import Image
    from scipy import ndimage
    h, w, frames, v = 480, 960, 70, 20
    draw = np.random.default_rng(7)
    sea = ndimage.gaussian_filter(draw.normal(0, 1, (h + 40, w + v * frames + 80)), (1.5, 250.0))
    sea = ndimage.uniform_filter1d(sea / sea.std() * 28 + 128, 20, axis=1)                # smeared along its motion, as a sea in an exposure is
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "sea"
        src.mkdir()
        for n in range(1, frames + 1):
            x = 40 + v * (frames - n)
            g = sea[20:20 + h, x:x + w] + draw.normal(0, 20, (h, w))
            Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).save(src / f"f{n:05d}.png")
        video = Path(td) / "sea.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(src / "f%05d.png"), "-c:v", "ffv1", "-pix_fmt", "gray", str(video)], check=True)
        clip = clipmod.Clip(video, src)
        none = np.zeros((h, w), bool)
        masks = dict(blocks=none, graphics=none, colour=True)

        def shifts(out):
            with open(f"{out}_layers.csv", newline="", encoding="utf-8") as f:
                return np.array([float(r["all_dx5"]) for r in csv.DictReader(f) if r["all_dx5"] != ""])
        rule = layers.lost_pairs
        try:                                          # the rule taken out: the pairs that did not agree are "held still" (the bug, drawn)
            layers.lost_pairs = lambda own, *a, **k: set()
            was = layers.measure(clip, masks, k=5, out=str(Path(td) / "was"), procs=2, say=lambda *_: None)
        finally:
            layers.lost_pairs = rule
        now = layers.measure(clip, masks, k=5, out=str(Path(td) / "now"), procs=2, say=lambda *_: None)
        a, b = was.fields["held_still"], now.fields["held_still"]
        da, db = shifts(Path(td) / "was"), shifts(Path(td) / "now")
        check(a["still_again_share"] >= 0.15 and "not_read_share" not in a,
              "a drawn sea crossing 20 px a frame along its own streaks, without the rule: the pairs whose templates did not agree are "
              "held still even over a second, beside pairs that read 100 px (the bug, drawn)",
              f"still over a second in {a['still_again_share']:.0%} of pairs; {(np.abs(da) < 20).sum()} pairs at under 20 px, {(da > 80).sum()} over 80")
        check(b["still_again_share"] <= 0.05 and b.get("not_read_share", 0) >= 0.15 and len(db) >= 10 and np.abs(db - 100.0).max() <= 15.0
              and "scene moved, not read" in now.result and not any("held still" in why for _, why in now.no_power)
              and all("not read" in why for _, why in now.no_power if why.startswith("no one-second window")),
              "with it: those pairs are not read and not held, every pair read is within 15 px of the sea's 100 (none at zero), and the stage says so",
              f"not read {b.get('not_read_share', 0):.0%}, still {b['still_again_share']:.0%}; {len(db)} pairs read, at {db.min():.1f} to {db.max():.1f} px; "
              + now.result.get("scene moved, not read", "")[:60])
        with np.load(max(src.glob("bg_layers_k5_*.npz"), key=lambda q: q.stat().st_mtime_ns)) as kept:   # closed before the folder goes (Windows)
            names, own = set(kept.files), kept["own"]
        check(names == {"tpl", "own"} and own.shape[1] == len(layers.OWN_COLS) and len(layers.lost_pairs(own)) >= 5,
              "the held pairs' own fields are kept beside the templates, so the rule is read off the cache, not measured again")


def test_held_still_pairs_share_their_second_pass():
    """2026-09-26 (the audit's §3.5, §5.4): a pair held still over k frames is measured again over
    a second; consecutive still pairs used to each get their own second pass, one frame apart -- 21
    passes of 20 s on PR113 380-440, 70 % of the stage. A window starts every L/2 frames now and is
    shared by the pairs nearest it; every pair still lies well inside its window."""
    print("\nlayers: held-still pairs share a window")
    from mcdonald import layers
    k, L, n0, n1 = 5, 30, 380, 440
    starts = {a: layers.window_start(a, k, L, n0, n1) for a in range(n0, n1 - k + 1)}
    check(sorted(set(starts.values())) == [380, 390, 405, 410], "PR113 380-440: four windows for 56 pairs", str(sorted(set(starts.values()))))
    inside = all(s <= a and a + k <= s + L for a, s in starts.items())
    away = {a: s for a, s in starts.items() if n0 + L / 4 <= a + k / 2 <= n1 - L / 4}      # where the clip's ends do not move the window
    centred = max(abs((a + k / 2) - (s + L / 2)) for a, s in away.items())
    check(inside and centred <= L / 4 + 0.5, "each pair inside its window, and away from the clip's ends within L/4 of its middle",
          f"farthest from the middle {centred:.1f} frames")
    check(layers.window_start(10, 5, 30, 1, 40) == 1 and layers.window_start(35, 5, 30, 1, 40) == 10,
          "a short clip's windows stay inside it")


def test_integrity_keeps_a_frame_for_the_next_pair():
    """The audit's §4.4: integrity's per-frame background reads, masks and band-passes every frame
    twice, once as the second frame of a pair and once as the first of the next. A worker keeps the
    last frame; the numbers are the same arrays either way."""
    print("\nintegrity: a frame kept for the next pair")
    from scipy import ndimage
    from mcdonald import integrity
    h, w = 480, 720
    scene = isotropic(h + 80, w + 80, scale=4.0) * 40

    class Drifting:
        H, W, n0, n1, fps = h, w, 1, 40, 30.0

        def rgb(self, n):
            g = ndimage.shift(scene, (-2.5 * n, -6.0 * n), order=3)[40:40 + h, 40:40 + w]      # 6 px a frame: outside the zero zone, inside the reach
            return np.repeat(g[:, :, None], 3, 2)
    none = np.zeros((h, w), bool)
    integrity._G.update(clip=Drifting(), masks=dict(blocks=none, graphics=none, colour=True), rows=None, reach=65, zero=4, pos=None)

    def cold(a):
        integrity._G.pop("frame_n", None)
        return integrity._pair1(a)
    fresh = [cold(a) for a in (10, 11, 12)]
    integrity._G.pop("frame_n", None)
    warm = [integrity._pair1(a) for a in (10, 11, 12)]
    same = all(f[0] == w_[0] and all((f[1][c] is None) == (w_[1][c] is None) and (f[1][c] is None or (np.array_equal(f[1][c][0], w_[1][c][0]) and f[1][c][1] == w_[1][c][1]))
                                   for c in f[1]) for f, w_ in zip(fresh, warm))
    kept = integrity._G.get("frame_n") == 13
    check(same and kept and fresh[0][1]["all"] is not None and np.allclose(fresh[0][1]["all"][0], (-6.0, -2.5), atol=0.1),
          "three pairs in a row, cold and with the last frame kept: the same numbers, and the drawn drift",
          f"{fresh[0][1]['all'][0] if fresh[0][1]['all'] else None}; kept frame {integrity._G.get('frame_n')}")
    # 2026-11-14: the background's two readings, zero shift left out and allowed, from the one search of each pair
    # (`_pair1_zones`), where a scene held nearly still used to be read a second time: each is its own run's, to the bit
    def lays_equal(x, y):
        return all((x[c] is None) == (y[c] is None) and (x[c] is None or (np.array_equal(x[c][0], y[c][0]) and x[c][1] == y[c][1]
                                                                            and np.array_equal(x[c][2], y[c][2])))
                   for c in ("striated", "isotropic", "all"))
    alone = {}
    for z in (4, -1):
        integrity._G.update(zero=z)
        integrity._G.pop("frame_n", None)
        alone[z] = [integrity._pair1(a) for a in (10, 11, 12)]
    integrity._G.update(zero=4, zeros=(4, -1))
    integrity._G.pop("frame_n", None)
    zones = [integrity._pair1_zones(a) for a in (10, 11, 12)]
    check(all(zz[0] == a4[0] == a1[0] and lays_equal(zz[1][0], a4[1]) and lays_equal(zz[1][1], a1[1])
              for zz, a4, a1 in zip(zones, alone[4], alone[-1])),
          "both readings from the one search: each zone's layers are those of its own search, to the bit")


def _drawn_clip(td, n=100, h=48, w=64, name="drawn"):
    """A small lossless clip of `n` noisy frames with a bright disc drifting across them, and the disc's track: what a
    stage that needs a real `Clip` (its video and its frames on disk) is given here."""
    import subprocess
    from PIL import Image
    src = Path(td) / f"src-{name}"
    src.mkdir()
    rng = np.random.default_rng(31)
    yy, xx = np.mgrid[0:h, 0:w]
    track = {}
    for k in range(1, n + 1):
        x, y = 8 + (w - 16) * (k - 1) / max(n - 1, 1), h / 2 + 6 * math.sin(k / 9.0)
        track[k] = (x, y)
        g = 70 + rng.normal(0, 4, (h, w)) + 140 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 2.0 ** 2))
        Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).save(src / f"f{k:05d}.png")
    video = Path(td) / f"{name}.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(src / "f%05d.png"), "-c:v", "ffv1", "-pix_fmt", "gray",
                    str(video)], check=True)
    return clipmod.Clip(video, Path(td) / f"frames-{name}"), track


def test_the_overlay_is_asked_for_before_a_pointer():
    """An agent on a phone clip (clip W, 2026-10-28): `symbology` "finds a north pointer in a clip with no overlay",
    the hue method reading 270 frames and fitting a pointer 646 px from the boresight to whatever was warm. With the
    survey's static masks the stage asks first whether anything is drawn on the frames at all: nothing (a phone's or any
    consumer camera's video) is no pointer to look for, said as no power and read in no frame; a few percent drawn
    (a burned-in display) is looked at as before. The phone-video scope's WP8."""
    print("\nsymbology: is there an overlay at all?")
    import shutil
    import tempfile
    from mcdonald import symbology
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        clip, _ = _drawn_clip(td, n=30)
        none = np.zeros((clip.H, clip.W), bool)
        drawn = none.copy()
        drawn[2:5, 4:40] = True                                     # 3 % of the picture drawn: a display's worth
        check(symbology.overlay_share(dict(graphics=none)) == 0.0 and abs(symbology.overlay_share(dict(graphics=drawn)) - 108 / (48 * 64)) < 1e-9
              and symbology.overlay_share(None) is None and symbology.overlay_share({}) is None,
              "the share of the picture that stays drawn, from the survey's masks; nothing known without them")
        f = symbology.measure(clip, step=3, masks=dict(blocks=none, graphics=none, colour=True), say=lambda *_: None)
        check(f.fields["method"] == "none" and f.fields["frames_tried"] == 0 and f.fields["frames_solved"] == 0 and f.fields["rotation"] == []
              and f.no_power and f.no_power[0][0] == "north pointer" and f.no_power[0][1].startswith("no overlay: 0.00% of the picture")
              and "no pointer was looked for" in f.no_power[0][1] and f.fields["overlay"]["drawn_share"] == 0.0,
              "nothing drawn on the frames: no overlay, said as no power, and no frame read for a pointer", f.no_power[0][1][:90])
        g = symbology.measure(clip, step=3, masks=dict(blocks=none, graphics=drawn, colour=True), say=lambda *_: None, procs=2)
        check(g.fields["method"] != "none" and g.fields["frames_tried"] > 0 and not any(w.startswith("no overlay") for _, w in g.no_power),
              "a display's worth drawn: the pointer is looked for as before", f"{g.fields['method']}, {g.fields['frames_tried']} frames tried")
        h = symbology.measure(clip, step=3, say=lambda *_: None, procs=2)
        check(h.fields["method"] != "none" and h.fields["frames_tried"] > 0, "and with no masks given nothing is assumed", h.fields["method"])


def test_a_runs_sheet_is_paged_for_a_screen():
    """An agent on clip W (2026-10-28): "an 11520 x 4254 JPEG can't be checked on one screen", so `--i-looked` was a
    promise nobody could keep quickly. `mcdonald run` now lays its sheet out in pages of 10 columns and at most 8
    rows, each a screen's worth at full size; the command line's own `tracksheet` keeps its 30-column sheet, and a
    window its own layout. The phone-video scope's WP8."""
    print("\ntrack sheet: a run's sheet in pages a screen can hold")
    import shutil
    import tempfile
    from mcdonald import tracksheet
    check(tracksheet.paged(24) == dict(cols=10, pages=1) and tracksheet.paged(80)["pages"] == 1 and tracksheet.paged(81)["pages"] == 2
          and tracksheet.paged(749)["pages"] == 10 and tracksheet.paged(872)["pages"] == 11,
          "80 tiles to a page: one page up to 80 frames, clip W's 749 frames on ten")
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        clip, track = _drawn_clip(td, n=100)
        f = tracksheet.sheet(clip, [track], f"{td}/t", say=lambda *_: None, procs=2, **tracksheet.paged(100))
        pages = [p for p in f.files if str(p).endswith(".jpg")]
        from PIL import Image
        sizes = [Image.open(p).size for p in pages]
        th = int(round(384 * clip.H / clip.W))                     # a tile's height at the default width; the sheet's head is 150 px
        check([Path(p).name for p in pages] == ["t_all_frames_p1.jpg", "t_all_frames_p2.jpg"] and all(w == 10 * 384 for w, _ in sizes)
              and all(h <= 150 + tracksheet.PAGE_ROWS * th for _, h in sizes) and f.fields["frames"] == 100,
              "100 frames: two pages, ten tiles across and no more than eight down (the tiles spread evenly over the pages)",
              f"{[Path(p).name for p in pages]} {sizes}, a tile {th} px tall")


def test_integrity_sees_symbology_drawn_frame_by_frame():
    """FLIR1 (2026-10-20): integrity said "the object never crosses the symbology" while the object crossed the tracking
    gate's bars and passed under a readout. A mask made from the whole clip holds only what is drawn in one place
    throughout; a gate that moves, and text that is drawn for a stretch, are found in each frame (`forensics.ridges`).
    Drawn at 352 x 240: a crosshair that never moves (the symbology's level), a gate that follows the object for ten
    frames and then stays at the boresight while the object drifts across its bars, and a readout drawn for frames
    10-30 that the object passes under. Each is drawn on top of the object, as a sensor draws it, or under it, as an
    object pasted on afterwards would be; and once white on a white-hot object, which decides nothing."""
    print("\nintegrity: symbology drawn frame by frame -- a moving gate and a readout")
    from mcdonald import integrity
    H, W, LV = 240, 352, 235.0
    rng = np.random.default_rng(7)
    yy, xx = np.mgrid[:H, :W]
    cross = ((np.abs(yy - 40) <= 0) & (np.abs(xx - 40) <= 12)) | ((np.abs(xx - 40) <= 0) & (np.abs(yy - 40) <= 12))
    seg = {"a": (0, 0, 1, 0), "b": (1, 0, 1, 1), "c": (1, 1, 1, 2), "d": (0, 2, 1, 2), "e": (0, 1, 0, 2), "f": (0, 0, 0, 1),
           "g": (0, 1, 1, 1)}                         # a seven-segment digit's strokes, corners in units of the glyph

    def digit(x0, y0, on, w=7, h=8):
        m = np.zeros((H, W), bool)
        for k in on:
            a, b, c, d = seg[k]
            ya, yb = sorted((y0 + b * h, y0 + d * h))
            xa, xb = sorted((x0 + a * w, x0 + c * w))
            m[ya:yb + 1, xa:xb + 1] = True
        return m

    class Drawn:
        n0, n1, fps = 1, 40, 30.0

        def __init__(self, kind, on_top, obj_level, bg):
            self.W, self.H = W, H
            self.kind, self.on_top, self.obj, self.bg = kind, on_top, obj_level, bg
            self.noise = {n: rng.normal(0, 3.0, (H, W)) for n in range(1, 41)}
            self.trk = {}
            for n in range(1, 41):
                self.trk[n] = (200.0 - 1.25 * (n - 1), 120.0) if kind == "gate" else (128.0 - 1.4 * (n - 1), 151.0)

        def grey(self, n):
            x, y = self.trk[n]
            p = np.exp(-0.5 * (((xx - x) / 2.5) ** 2 + ((yy - y) / 1.5) ** 2))
            ov = cross.copy()
            if self.kind == "gate":
                gx = x if n <= 10 else 177.0
                for bx in (gx - 7, gx + 7):
                    ov |= (np.abs(xx - bx) <= 0.6) & (np.abs(yy - 120) <= 12)
            elif 10 <= n <= 30:
                ov |= digit(98, 144, "abcdefg" if n < 20 else "abcdfg")
            f = self.bg + self.noise[n]
            if self.on_top:
                f = f * (1 - p) + self.obj * p
                f[ov] = LV
            else:
                f[ov] = LV
                f = f * (1 - p) + self.obj * p
            return f

        def rgb(self, n):
            return np.repeat(self.grey(n)[:, :, None], 3, 2).astype(np.float32)

    def verdict(kind, on_top, obj, bg, dark):
        c = Drawn(kind, on_top, obj, bg)
        masks = vf.static_masks(c)
        o = integrity.Obj(c, c.trk, 6.0, dark)
        old = integrity._overlay_static(o, masks)
        return integrity.t_overlay(o, masks), old, masks
    (v, txt, d), old, masks = verdict("gate", True, 10.0, 110.0, True)
    lvl = vf.overlay_level(masks)
    check(lvl is not None and abs(lvl - LV) < 10 and vf.overlay_polarity(masks) == 1 and not masks["graphics_raw"][120, 170],
          "the fixed crosshair gives the symbology's level, brighter than the sky; the gate, which moves, is in no "
          "whole-clip mask", f"{lvl}")
    check(old[1] == "the object never crosses the symbology" and v == "PASS" and "lines drawn frame by frame" in txt,
          "a gate drawn on top of a dark object it crosses: the whole-clip mask misses it, the frame's own finds it on top",
          txt)
    v, txt, d = verdict("gate", False, 10.0, 110.0, True)[0]
    check(v == "FLAG" and "lines drawn frame by frame" in txt, "the same gate under the object, as a paste would leave it: FLAG",
          txt)
    v, txt, d = verdict("gate", True, 250.0, 40.0, False)[0]
    check(v == "NO POWER" and "crosses lines drawn frame by frame" in txt and "same side" in txt,
          "a white-hot object crossing white bars (FLIR1): it crosses them, and on the same side of the picture's level "
          "that decides nothing", txt)
    (v, txt, d), old, _ = verdict("text", True, 10.0, 110.0, True)
    check(old[1] == "the object never crosses the symbology" and v == "PASS" and "drawn f" in txt,
          "a readout drawn for frames 10-30 over the object: missed by the whole-clip mask, found on top", txt)
    v, txt, d = verdict("text", False, 10.0, 110.0, True)[0]
    check(v == "FLAG" and "drawn f" in txt, "the readout under the object: FLAG", txt)
    check(d.get("text_held", 0.0) >= 0.85 and len(d["text_frames"]) >= 5
          and all(n <= 17 or n >= 23 for n in d.get("passing_frames") or []),
          "and the readout is held: at its level on nearly every frame of the window the object is clear of it; the "
          "readings set aside are within 8 frames of its first and last frames, where the window reaches past it",
          f"held on {d.get('text_held', 0.0):.2f} (text: {integrity.TEXT_HELD:g} or more), {len(d['text_frames'])} readings; "
          f"set aside {d.get('passing_frames')}")

    # AARO's PR-016 (2026-11-13): a row of bright points, each ringed dark by the sensor's edge enhancement, under dark
    # symbology. The rings join into a net along the row -- a rung between each two points, arcs above and below -- which
    # runs through the point followed, in on one side and out on the other, and was read as a drawn line the point was
    # laid over ("possibly added"). A drawn line is a thin stroke; the net is as wide as the points.
    own = np.random.default_rng(16)                  # its own generator: the checks above keep their draws

    class Row:
        n0, n1, fps = 1, 40, 30.0

        def __init__(self):
            self.W, self.H = W, H
            self.noise = {n: own.normal(0, 2.0, (H, W)) for n in range(1, 41)}
            self.trk = {n: (150.0 + 0.3 * (n - 1), 120.0) for n in range(1, 41)}      # the row drifts, every member with it

        def grey(self, n):
            x, y = self.trk[n]
            f = 110.0 + self.noise[n]
            rs = [np.hypot(xx - (x + 13.0 * j), yy - y) for j in range(-8, 9)]        # points 13 px apart
            for r in rs:
                f = f - 60.0 * np.exp(-0.5 * ((r - 5.5) / 1.3) ** 2)                  # each one's dark ring
            for r in rs:
                core = np.exp(-0.5 * (r / 2.2) ** 2)
                f = f * (1 - core) + 250.0 * core
            f[cross] = 15.0                                                           # the symbology is dark here
            return np.clip(f, 0, 255)

        def rgb(self, n):
            return np.repeat(self.grey(n)[:, :, None], 3, 2).astype(np.float32)

    c = Row()
    masks = vf.static_masks(c)
    o = integrity.Obj(c, c.trk, 6.0, False)
    thin, held = integrity.LINE_THIN, integrity.TEXT_HELD
    try:
        integrity.LINE_THIN, integrity.TEXT_HELD = np.inf, -1.0          # the test as it was until 2026-11-13
        was = integrity.t_overlay(o, masks)
    finally:
        integrity.LINE_THIN, integrity.TEXT_HELD = thin, held
    seen = integrity._overlay_drawn.seen
    now = integrity.t_overlay(o, masks)
    wide = integrity._overlay_drawn.seen["wide"]
    check(vf.overlay_polarity(masks) == -1 and was[0] == "FLAG" and "lines drawn frame by frame" in was[1]
          and len(seen["widths"]) >= 10 and min(seen["widths"]) > 2 * thin * vf.stroke_step(H),
          "a row of bright points ringed dark, under dark symbology: with no word on a line's width the rings' net was a "
          "line the point is drawn over (FLAG), though it is over twice too wide for a stroke on every frame",
          f"{was[0]}: {was[1][:90]}; across {min(seen['widths']):.1f}-{max(seen['widths']):.1f} px rms, a stroke at most "
          f"{thin * vf.stroke_step(H):.1f}")
    check(now[0] == "NO POWER" and "lines drawn frame by frame" not in now[1] and len(wide) == len(seen["widths"]),
          "a line is thin: the net is set aside on every frame, and nothing is said to be drawn under or over the point",
          f"{now[0]}: {now[1][:90]}; set aside on {len(wide)} frames")


def test_the_mark_gate_grows_with_the_spot_size():
    """2026-09-27: a spot may sit 6 px from a mark for spots up to 30 px, a fifth of the size above it. Find's
    mark on a 74-px disc (PR055 enlarged three times) was 13 px from its centre, and under 6 px no size
    could qualify. The recorded clips, whose objects are 7-24 px, are unchanged by it: their sizes stay under
    the knee, and the sweep only reaches a large size by climbing through the small ones."""
    print("\nlink: the gate at the marks grows with the spot size")
    from mcdonald import autolink
    gates = {s: autolink.mark_gate(s) for s in autolink.SIZES}
    check(all(gates[s] == 6.0 for s in (5, 9, 15, 21)) and abs(gates[31] - 6.2) < 1e-9 and gates[45] == 9.0 and abs(gates[71] - 14.2) < 1e-9,
          "6 px up to 21, 6.2 at 31, 9 at 45, 14.2 at 71", str(gates))
    check(autolink.mark_gate(9, tol=10.0) == 10.0 and abs(autolink.mark_gate(71, tol=10.0) - 14.2) < 1e-9, "a wider tol given still wins where it is wider")


def test_a_pass_from_two_marks_holds_its_line_over_a_gap():
    """PR149 from two marks (2026-11-09): the contact crosses the ship unseen for 20-odd frames, link_track's gate grows
    12 px a frame meanwhile, and the hull's edge 141 px off was the nearest spot when it opened that far; going back,
    a crane 166 px off, then ridden, one step from the prediction on every frame. Drawn here on candidates alone: an
    object at 20 px a frame, unseen on 23 frames, past a row of brighter spots that drift 1 px a frame 95-160 px
    above its path, among specks. From two end marks the link holds its gap and arrives on the far mark; link_track alone,
    the linker before, takes the row."""
    print("\nautolink: a pass from two marks holds its line over a gap")
    from mcdonald import autolink, forensics as vf
    rng = np.random.default_rng(7)
    true = {n: (1600.0 - 20.0 * (n - 10), 900.0 - 3.0 * (n - 10)) for n in range(10, 91)}
    cands = {}
    for n in range(1, 121):
        cs = []
        if n in true and not 40 <= n <= 62:
            x, y = true[n]
            cs.append((x + rng.normal(0, 0.5), y + rng.normal(0, 0.5), 50.0 + rng.normal(0, 3)))
        for k in range(74):                                                          # the structure: a row drifting 1 px a frame
            cs.append((300.0 + 15.0 * k + 1.0 * n, 650.0 + 0.2 * rng.normal(), 60.0 + rng.normal(0, 2)))
        for _ in range(20):                                                          # specks, weak
            cs.append((rng.uniform(0, 1920), rng.uniform(0, 1080), rng.uniform(5, 20)))
        cands[n] = sorted(cs, key=lambda c: -c[2])
    floor = autolink.LIKE * 50.0                                                     # what link_from_marks keeps: spots like the object
    cands = {n: [c for c in cs if c[2] >= floor] for n, cs in cands.items()}
    marks = {10: true[10], 90: true[90]}
    track, source, arrivals, head, tail = autolink.assemble(cands, marks, 1, 120, 40, places=autolink.Places.of(cands, 1, 120))
    off = {n: float(np.hypot(xy[0] - true[n][0], xy[1] - true[n][1])) for n, xy in track.items() if n in true}
    check(track and max(off.values()) < 3.0 and not any(40 <= n <= 62 for n in track) and arrivals.get(90) is not None and arrivals[90] < 1.0,
          "from two end marks the link stays on the object, leaves the unseen frames a gap, and arrives on the far mark",
          f"{len(track)} frames, worst {max(off.values(), default=0):.1f} px off, in the gap {[n for n in track if 40 <= n <= 62]}, arrival {arrivals.get(90)}")
    before = vf.link_track(cands, 10, 90, (10, *true[10]), (-20.0, -3.0), max_gap=40, gate=autolink.gate_for((-20.0, -3.0)))
    took = [n for n, xy in before.items() if abs(xy[1] - 650.0) < 5]
    check(len(took) >= 5, "the linker before took the row of brighter spots once its gate had grown to them", f"{len(took)} frames on the row")
    L = autolink.Link("done", "", track=track, source=source, marks=marks, size=15.0, residuals=autolink._residuals(track, marks), arrivals=arrivals, n_lo=1, n_hi=120)
    check(any("takes no spot more than" in c for c in L.concerns()), "and the concerns say what the link did about the gap", "; ".join(L.concerns())[:200])


def test_a_streak_is_followed_by_its_motion():
    """PR43 (Jacob, 2026-09-27): a thing drawn out into a dash by its own speed, which Find sees and no spot size
    holds. When the sweep finds no size, the link follows the marks' motion: each frame less the median of its
    four neighbours on its background, a peak at least 5 x the noise and a quarter of the object's own, from
    each mark both ways. Drawn: the dash crosses 20 px a frame over ground full of specks; the marks sit 8-10 px
    off it, as Find's did; the disc's own link does not take this way."""
    print("\nautolink: a streak, followed by its motion")
    from mcdonald import autolink
    clip = StreakClip()
    none = np.zeros((clip.H, clip.W), bool)
    masks = dict(blocks=none, graphics=none, colour=True)
    marks = {8: (clip.truth(8)[0] + 3, clip.truth(8)[1] + 8), 20: (clip.truth(20)[0] - 4, clip.truth(20)[1] - 8)}
    steps = list(autolink.link_from_marks(clip, marks, masks=masks, procs=0, max_gap=6))
    L = steps[-1]
    check(L.done and L.track and set(L.source.values()) == {"motion"} and any(s.stage == "motion" for s in steps),
          "no spot size holds it, and the link follows its motion instead", L.say[:90])
    off = _off(L.track, clip) if L.track else None
    check(L.track and len(L.track) >= 20 and min(L.track) <= 4 and max(L.track) >= 23 and off < 2.5,
          "the track covers the frames it is on, to the dash's centre within 2.5 px",
          f"{len(L.track)} frames {min(L.track) if L.track else '-'}–{max(L.track) if L.track else '-'}, {off if off is None else round(off, 2)} px off at worst")
    check(L.say.startswith("followed by its motion, not as a spot") and "drawn out along its path" in L.say and L.dark is False
          and 5 <= L.size <= 20 and L.worst() is not None and L.worst() < 12,
          "and says so, bright, about how wide, and how close to the marks", f"size {L.size}, worst {L.worst()}")
    with tempfile.TemporaryDirectory() as td:
        path = autolink.write_track_csv(f"{td}/t_autotrack.csv", L, "x.mp4", clip.fps)
        head = [ln for ln in open(path, encoding="utf-8") if ln.startswith("#")]
        rows = vf.read_track(path)
        check(any("followed by its motion" in ln for ln in head) and len(rows) == len(L.track),
              "the track file says how it was followed, and reads back through the package's own reader")
    disc = list(autolink.link_from_marks(PlantedClip(), {2: PlantedClip().truth(2), 5: PlantedClip().truth(5)}, masks=masks, procs=0, max_gap=6))
    check(disc[-1].track and "motion" not in set(disc[-1].source.values()) and not any(s.stage == "motion" for s in disc),
          "a spot is still linked as a spot, without this way")
    beside = {8: (clip.truth(8)[0], clip.truth(8)[1] + 20), 20: (clip.truth(20)[0], clip.truth(20)[1] - 20)}
    B = list(autolink.link_from_marks(clip, beside, masks=masks, procs=0, max_gap=6))[-1]
    check(not B.track and "Nothing was linked" in B.say, "marks 20 px beside the dash have nothing under them, by motion too: nothing is linked", B.say[:70])
    one_off = {8: marks[8], 20: (clip.truth(20)[0], clip.truth(20)[1] - 20)}
    O = list(autolink.link_from_marks(clip, one_off, masks=masks, procs=0, max_gap=6))[-1]
    check(not O.track and "the mark on frame 20 has no motion within" in O.say, "and one mark beside it is enough to refuse, naming the mark", O.say[-120:])


def test_a_streak_that_leaves_the_picture_is_not_followed_backward():
    """PR43's frame 75 (2026-10-30): the dash ran off the bottom of the picture on frame 74, and the link took a faint blob on
    frame 75 about 9 px BEHIND frame 74's position, the codec's residue of the last dash, inside its reach because a reach
    of 1.2 steps runs back past the last position (it has to: a repeated frame stands still). That one point of 25 set the
    track's jitter at 8 px and its time to the camera at 0.91 s for 0.77. Drawn: a dash leaves the picture on a frame that
    holds only such a residue, 10 px behind. The test runs with the rule taken out too, and must see the point taken."""
    print("\nautolink: a streak that leaves the picture is not followed backward")
    from mcdonald import autolink
    clip = LeavingClip()
    none = np.zeros((clip.H, clip.W), bool)
    masks = dict(blocks=none, graphics=none, colour=True)
    marks = {5: (clip.truth(5)[0] + 3, clip.truth(5)[1] + 4), 10: (clip.truth(10)[0] - 4, clip.truth(10)[1] - 3)}

    def link(back):
        keep = autolink.MOTION_BACK
        autolink.MOTION_BACK = back
        try:
            return list(autolink.link_from_marks(clip, marks, masks=masks, procs=0, max_gap=6))[-1]
        finally:
            autolink.MOTION_BACK = keep
    was = link(float("inf"))
    check(clip.LAST + 1 in was.track and was.track[clip.LAST + 1][0] < was.track[clip.LAST][0],
          "with the rule taken out the link takes the residue, a step backward (the test bites)",
          f"frames {sorted(was.track)[-3:]}")
    L = link(autolink.MOTION_BACK)
    check(L.track and max(L.track) == clip.LAST and min(L.track) <= 4, "with it the track ends on the last frame the dash is on",
          f"{len(L.track)} frames {min(L.track) if L.track else '-'}-{max(L.track) if L.track else '-'}")
    check(L.track and _off(L.track, clip) < 2.5, "and every point is on the dash", f"{_off(L.track, clip) if L.track else None}")
    check(L.lost_at == clip.LAST, "and it is lost after that frame", f"lost_at {L.lost_at}")
    check(autolink.step_along((110.0, 100.0), (100.0, 100.0), (20.0, 0.0), 1) == 10.0
          and autolink.step_along((90.0, 100.0), (100.0, 100.0), (20.0, 0.0), 1) == -10.0
          and autolink.step_along((90.0, 100.0), (100.0, 100.0), (20.0, 0.0), -1) == 10.0
          and autolink.step_along((100.0, 90.0), (100.0, 100.0), (20.0, 0.0), 1) == 0.0
          and autolink.step_along((110.0, 100.0), (100.0, 100.0), (0.0, 0.0), 1) == 0.0,
          "a step is read along the motion, whichever way the pass runs in time; across it, or with no motion, it is nothing")
    # the rule must leave a real track alone: a repeated frame stands still, and the pass going back in time runs against
    # the velocity it carries forward
    rep = LeavingClip(repeat=8)
    R = list(autolink.link_from_marks(rep, marks, masks=masks, procs=0, max_gap=6))[-1]
    check(R.track and max(R.track) == rep.LAST and min(R.track) <= 4 and all(n in R.track for n in (7, 9)),
          "a repeated frame in the middle stops nothing, and the pass back in time keeps its frames",
          f"{len(R.track)} frames {sorted(R.track)}")


def test_propose_measures_a_slow_background_again():
    """The same trap in `propose` (2026-09-23): its background shift is a phase correlation
    over K frames either side, kept only if it fits better than none. On PR135 150-320 every
    frame but one was held still, and each proposal's "against the background" was against
    the screen. A background held still, or nearly, over K frames is measured again over a
    second, where no shift is left out and what is found must stand clear of the next peak;
    a still scene finds nothing clear there, and stays still."""
    print("\npropose: a slow background behind a pattern that stays on the sensor")
    from scipy import ndimage
    from mcdonald import propose
    h, w = 480, 720
    scene = isotropic(h + 80, w + 80, scale=4.0)
    pattern = RNG.normal(0, 1, (h, w)) * 6 + np.tile(RNG.normal(0, 1, w) * 4, (h, 1))

    class Drifting:
        H, W, n0, n1, fps = h, w, 1, 40, 30.0
        v = (-0.30, -0.14)

        def grey(self, n):
            return ndimage.shift(scene, (self.v[1] * n, self.v[0] * n), order=3)[40:40 + h, 40:40 + w] * 0.15 + pattern

    ok = np.ones((h, w), bool)
    for v, name in (((-0.30, -0.14), "drifting"), ((0.0, 0.0), "still")):
        clip = Drifting()
        clip.v = v
        g0 = clip.grey(20)
        (_, sa), (_, sb) = propose.onto(g0, clip.grey(18), ok), propose.onto(g0, clip.grey(22), ok)
        k2 = np.subtract(sb, sa) / 4
        again = propose.still_again(clip, 20, ~ok, 2)
        if name == "drifting":
            check(np.hypot(*(k2 - v)) > 0.1, "over 2 frames either side the pattern holds a drifting background (the bug, drawn)",
                  f"({k2[0]:+.3f}, {k2[1]:+.3f}) px/frame, truth ({v[0]:+.2f}, {v[1]:+.2f})")
            check(again is not None and np.hypot(*np.subtract(again, v)) < 0.03,
                  "measured again over a second, it is the background's speed",
                  f"{again and tuple(round(a, 3) for a in again)} px/frame")
        else:
            check(again is None and np.hypot(*k2) < 0.02, "a still background finds nothing clear over a second, and stays still",
                  f"over 2 frames ({k2[0]:+.3f}, {k2[1]:+.3f}) px/frame")


def test_a_scrolling_tape_is_recognised_and_a_flock_is_not():
    """PR113's heading tape: numbers and ticks sliding across the screen together, which `propose`
    only marked down as company (a flow). Four marks in a row along their own motion are a tape
    and are said to be one; four things in a cluster going the same way -- a flock, PR135's group
    -- are not; nor is one thing alone."""
    print("\npropose: a scrolling tape, said to be one")
    from mcdonald import propose

    def thing(x0, y0, v, n0=10, n=12):
        return propose.Proposal(track={k: (x0 + v[0] * (k - n0), y0 + v[1] * (k - n0)) for k in range(n0, n0 + n)}, dark=False,
                                size_px=6.0, velocity=v, against_background=float(np.hypot(*v)), stands_out=2.0, path_px=100.0,
                                resid_px=0.5, company=0)
    tape = [thing(200 + 60 * i, 900, (-8.0, 0.0)) for i in range(5)]
    flock = [thing(700 + dx, 300 + dy, (5.0, -3.0)) for dx, dy in ((0, 0), (14, 9), (-11, 17), (22, -8))]
    alone = [thing(400, 500, (2.0, 6.0))]
    props = propose.score(tape + flock + alone)
    check(all(p.tape for p in tape) and "scrolling tape" in tape[0].describe(),
          "five marks in a row, sliding along it together: each is said to be part of a scrolling tape", tape[0].describe()[-120:])
    check(not any(p.tape for p in flock + alone), "a cluster going the same way is not a tape, nor is a thing alone")


def test_striation_is_classified():
    """Sea and cloud must be told apart by peak anisotropy, or the two layers
    cannot be named."""
    print("\nlayers: texture classes")
    bad = np.zeros((600, 900), bool)
    for name, scene, want_striated in (("striated (sea-like)", striated(600, 900), True),
                                       ("isotropic (cloud-like)", isotropic(600, 900), False)):
        g = vf.good(vf.shift_field(scene, roll(scene, 25, 0), bad, bad, tpl=128, stride=96, reach=120))
        ani = float(np.median(g[:, 7]))
        check((ani < 0.25) == want_striated, f"{name} classified",
              f"median anisotropy {ani:.3f}")


def test_windowed_correlation_would_have_been_biased():
    """Documents why the library searches for a whole template: the
    same-position windowed estimate under-reads a large shift."""
    print("\nregistration: whole-template search has no taper bias")
    base = isotropic(600, 900)
    bad = np.zeros(base.shape, bool)
    dx = 30
    f = vf.shift_field(base, roll(base, dx, 0), bad, bad, tpl=128, stride=96, reach=120)
    con = vf.consensus(vf.good(f)[:, 3:5])
    err = abs(con[0][0] - dx) / dx if con else 1.0
    check(err < 0.01, "large shift recovered to better than 1 %", f"error {err:.3%}")


# ---------------------------------------------------------------- the clock (docs/method.md sections 100-101)
# Three clocks, each as ffmpeg's setpts on a 1/600 time base (frame N from 0) and the same times in seconds: an even
# 30 a second; 25 frames a second laid on a 30-a-second clock (four steps of 1/30 s and one of 2/30 s, as four of the
# seven phone clips sent to the maintainer on 2026-11-20 are); and a clock that slows from 30 a second to 20 after 5 s
# (a phone in the dark), whose frames' own times are their pictures' times.
CLOCKS = {"even": ("N*20", lambda k: k / 30.0),
          "rounded": ("(N+floor(N/5))*20", lambda k: (k + k // 5) / 30.0),
          "uneven": ("if(lt(N\\,150)\\,N*20\\,3000+(N-150)*30)", lambda k: k / 30.0 if k < 150 else 5.0 + (k - 150) / 20.0)}


def _camera_24_on_25(n):
    """Which picture frame k (from 0) shows where a camera took 24 a second and an editor made 25 by repeating one
    picture in 25 (frames 13, 38, 63, ... from 1 repeat the one before), and when each picture was taken: (pic, times)."""
    pic = [k - (k + 13) // 25 for k in range(n)]
    return pic, [j / 24.0 for j in range(max(pic) + 1)]


def _clocked(td, name, clock, n=300, W=160, H=120, v=(6.0, 2.0), hz=None, share=0.3, ramp=0.0, pic=None, times=None):
    """A drawn clip of n frames written with the clock's own presentation times (`CLOCKS`), and the track drawn in it.
    Frame k (from 0) shows picture pic[k] (k where not given), taken at times[pic] seconds (the clock's own where not
    given): a dot moving v px/s, its brightness beating at `hz` by `share`, or rising by `ramp` of itself a second, on
    a grain of its own per picture -- so that a repeated picture repeats to the bit. libx264 where this ffmpeg has it
    (with B frames, whose order the packets' sorted times must undo), else mpeg4: every ffmpeg has that."""
    import subprocess
    from mcdonald import planted
    expr, own = CLOCKS[clock]
    pic = list(range(n)) if pic is None else pic
    times = [own(k) for k in range(n)] if times is None else times
    yy, xx = np.mgrid[0:H, 0:W]
    frames, track, cache = [], {}, {}
    for k in range(n):
        j = pic[k]
        if j not in cache:
            t = times[j]
            x, y = 40.0 + v[0] * t, 50.0 + v[1] * t
            b = 120.0 * (1 + (share * math.sin(2 * math.pi * hz * t) if hz else 0.0) + ramp * t)
            g = 40.0 + np.random.default_rng(1000 + j).normal(0, 2.0, (H, W)) + b * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.6 ** 2))
            cache[j] = (np.clip(g, 0, 255).astype(np.uint8), (round(x, 3), round(y, 3)))
        frames.append(cache[j][0])
        track[k + 1] = cache[j][1]
    video = Path(td) / f"{name}.mov"
    codec = (["-c:v", "libx264", "-crf", "4", "-bf", "2", "-pix_fmt", "yuv420p"] if planted.has_x264() else
             ["-c:v", "mpeg4", "-q:v", "1", "-pix_fmt", "yuv420p"])
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}",
                    "-framerate", "30", "-i", "-", "-vf", f"settb=1/600,setpts={expr}", *clipmod.every_frame(), *codec,
                    # the encoder's own time base, or ffmpeg 9 takes the input's 1/30 s and rounds the 1/20-s steps of
                    # the uneven clock onto it (every other frame 1/60 s late: Windows run 135, Cannon's 9.0.2)
                    "-enc_time_base", "1/600",
                    "-video_track_timescale", "600", str(video)], input=b"".join(f.tobytes() for f in frames), check=True)
    return video, track


def test_the_clock_is_read_from_the_frames_own_times():
    """The header's rate against the frames' own presentation times (`clip.read_clock`): an even clock is read exactly
    as before; 25 frames a second on a 30-a-second clock is read at 25, with a note that says why; a clock that slows
    half way is read at its mean rate, each frame keeping its own time (`clip.Rate`). Drawn clips, encoded here."""
    print("\nthe clock: every frame's own time, and the rate the stages use")
    import shutil
    import tempfile
    from fractions import Fraction
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory(prefix="mcdonald-clock-") as td:
        got = {}
        for name in CLOCKS:
            video, _ = _clocked(td, name, name, n=300)
            info = clipmod.probe(video)
            got[name] = (video, info, clipmod.Clip(video, Path(td) / f"frames-{name}", extract=False))
        video, info, c = got["even"]
        header = clipmod.frame_rate(info["stream"])
        check(info["clock"]["kind"] == "even" and info["fps"] == Fraction(30) and (info["fps"], info["fps_note"]) == header
              and type(c.fps) is float and np.array_equal(c.t(np.arange(1, 301)), (np.arange(1, 301) - 1) / 30.0),
              "an even clock: the header's rate and note, a plain number, and t = (n - 1) / fps to the bit",
              f"{info['clock']['kind']}, {info['fps']}, {header}")
        video, info, c = got["rounded"]
        ck = info["clock"]
        check(ck["kind"] == "rounded" and info["fps"] == Fraction(25) and ck["header"] == "30" and ck["period"] == 5
              and type(c.fps) is float and c.fps == 25.0,
              "25 frames a second on a 30-a-second clock: read at 25, the pattern's period 5 frames, the pictures evenly spaced",
              f"{ck['kind']}, {info['fps']}, period {ck['period']}, mean {ck['mean']}")
        check("four steps of 1/30 s and one of 2/30 s" in (ck["said"] or "") and info["fps_note"].startswith("the header says 30")
              and "25 is the rate used" in info["fps_note"], "and the note says why, in words", info["fps_note"])
        video, info, c = got["uneven"]
        own = np.array([CLOCKS["uneven"][1](k) for k in range(300)])
        check(info["clock"]["kind"] == "uneven" and isinstance(c.fps, clipmod.Rate)
              and abs(float(c.fps) - 299 / own[-1]) < 1e-9 and np.allclose(c.t(np.arange(1, 301)), own, atol=1e-9),
              "a clock that slows half way: the frames' mean rate, each frame at its own time", f"{info['fps']}, {info['fps_note']}")
        check(np.isclose(float(c.t(0)), -1 / float(c.fps)) and np.isclose(float(c.t(301)), own[-1] + 1 / float(c.fps))
              and np.allclose(clipmod.seconds(c.fps, [1, 151, 300]), own[[0, 150, 299]]) and clipmod.time_of(c, 151) == own[150],
              "frames outside are placed at the mean rate from the nearer end; `seconds` and `time_of` give the own times")
        import pickle
        back = pickle.loads(pickle.dumps(c.fps))
        check(isinstance(back, clipmod.Rate) and np.array_equal(back.times, c.fps.times), "a pool's worker gets the times with the rate")
    # what cannot be read is left as it was: a stream whose packets name no frames keeps the header's rate and note
    fake = dict(time_base="1/600", r_frame_rate="60000/1001", avg_frame_rate="30000/1001")
    r = clipmod.read_clock("/nonexistent/clip.mov", fake, 100)
    check(r["kind"] == "unread" and r["rate"] == "30000/1001" and r["note"] == clipmod.frame_rate(fake)[1],
          "timestamps that cannot be read: the header's rate (the field-rate rule kept), as before", f"{r['kind']} {r['rate']}")


def test_a_rate_on_the_clock_the_frames_keep():
    """A dot moving 6 px/s across, 2 down, through `kinematics` on each clock: its speed comes out within the band's
    error on an even clock, on 25 frames a second on a 30-a-second clock with one picture in 25 repeated (a camera at
    24 made into 25), and on a clock that slows half way -- where the mean rate alone reads a speed that changes."""
    print("\nthe clock: a track's rate on it")
    import shutil
    import tempfile
    from mcdonald import kinematics as kin
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    v = math.hypot(6.0, 2.0)
    rng = np.random.default_rng(2026_11_20)
    with tempfile.TemporaryDirectory(prefix="mcdonald-clock-") as td:
        for name in CLOCKS:
            pic, times = _camera_24_on_25(300) if name == "rounded" else (None, None)
            video, track = _clocked(td, name, name, n=300, pic=pic, times=times)
            fps = clipmod.Clip(video, Path(td) / f"frames-{name}", extract=False).fps
            jit = {}                                  # a centroid's own scatter, the same on a picture shown twice
            trk = {}
            for k, (x, y) in track.items():
                key = pic[k - 1] if pic else k
                if key not in jit:
                    jit[key] = rng.normal(0, 0.15, 2)
                trk[k] = (x + jit[key][0], y + jit[key][1])
            fit = kin.fit_v_px(trk, fps)
            band, _ = kin.speed_band(trk, fps)
            err = band["v_mean_err_px_per_s"]
            check(abs(band["v_mean_px_per_s"] - v) <= 3 * err + 0.02 * v and abs(fit["v_px"] - v) < 0.03 * v,
                  f"{name}: the speed is the dot's, {v:.2f} px/s, within the band's error",
                  f"band {band['v_mean_px_per_s']:.2f} ± {err:.2f}, line {fit['v_px']:.2f} px/s at {float(fps):.3f} frames a second"
                  + (f"; {band['repeats_dropped']} repeated pictures dropped" if name == "rounded" else ""))
            if name == "rounded":
                old = kin.fit_v_px(trk, 30.0)
                check(old["v_px"] > 1.15 * v, "read at the header's 30, it was 20 % high", f"{old['v_px']:.2f} px/s")
            if name == "uneven":
                plain = kin.speed_band(trk, float(fps))[0]
                s0, s1 = band["v_start"][1], band["v_end"][1]
                p0, p1 = plain["v_start"][1], plain["v_end"][1]
                check(abs(s1 - s0) < 0.1 * v and abs(p1 - p0) > 0.3 * v,
                      "on its own times the speed holds from start to end; on the mean rate alone it would change by half",
                      f"own times {s0:.1f} -> {s1:.1f}; mean rate {p0:.1f} -> {p1:.1f} px/s")


def test_a_beat_on_the_clock_the_frames_keep():
    """`flicker` on a dot beating 6 times a second in its pictures' own time. On 25 frames a second on a 30-a-second
    clock, with one picture in 25 repeated, the beat is found at 6 Hz (at the header's 30 it would read 7.2), the clock's
    own 5 and 10 Hz are named, the curves are read at the pictures' own times (24 a second), so a 9-Hz beat keeps its
    amplitude, and a dot whose brightness only rises has no beat called, there or anywhere. On a clock that slows half
    way the curves are read at even times between the frames' own, and the beat is found at 6 Hz."""
    print("\nthe clock: a beat on it")
    import shutil
    import tempfile
    from mcdonald import flicker
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    quiet = lambda *a: None
    with tempfile.TemporaryDirectory(prefix="mcdonald-clock-") as td:
        pic, times = _camera_24_on_25(300)
        video, track = _clocked(td, "beat25", "rounded", hz=6.0, pic=pic, times=times)
        c = clipmod.Clip(video, Path(td) / "frames-beat25")
        f = flicker.measure(c, {"object": track}, say=quiet, procs=0)
        b = (f.fields.get("beat") or {}).get("object") or {}
        ck = f.fields.get("clock") or {}
        check(f.fields.get("beats") is True and abs(b.get("hz", 0) - 6.0) <= max(3 * (b.get("hz_err") or 0), 0.1),
              "25 on a 30-a-second clock: the dot's beat at 6 Hz, the object's own",
              f"{b.get('hz')} ± {b.get('hz_err')} Hz; {f.fields.get('finding', '')[:120]}")
        check(ck.get("kind") == "rounded" and ck.get("lines_hz") == [5.0, 10.0] and any("evenly spaced" in m for m in f.notes),
              "the clock's own rhythms named, 5 and 10 Hz, and the pictures evenly spaced", f"{ck}")
        check(abs((ck.get("pictures") or {}).get("pictures", 0) - 24.0) < 0.05 and any("pictures' own times" in m for m in f.notes),
              "one picture in 25 repeated, in a rhythm: the curves read at the pictures' own times, 24 a second",
              next((m for m in f.notes if "repeats the picture" in m), ""))
        amp = {}                                 # what that is worth: a 9-Hz beat, drawn evenly at 25 and at 24 made into 25
        for label, (p_, t_) in (("even", (None, [k / 25.0 for k in range(300)])), ("24", (pic, times))):
            v_, tr_ = _clocked(td, f"nine{label}", "rounded", hz=9.0, pic=p_, times=t_)
            g = flicker.measure(clipmod.Clip(v_, Path(td) / f"frames-nine{label}"), {"object": tr_}, say=quiet, procs=0)
            gb = (g.fields.get("beat") or {}).get("object") or {}
            amp[label] = (gb.get("amplitude") or 0.0, gb.get("hz"), g.fields.get("beats"))
        check(amp["24"][2] is True and abs((amp["24"][1] or 0) - 9.0) < 0.1 and amp["24"][0] >= 0.92 * amp["even"][0],
              "a 9-Hz beat on a camera at 24 made into 25 keeps its amplitude (read on the 25 as the frames come, a 7.8-Hz "
              "beat kept 0.84 of it and a 10-Hz one 0.72)",
              f"{amp['24'][0]:.3f} against {amp['even'][0]:.3f} drawn evenly")
        video, track = _clocked(td, "ramp25", "rounded", ramp=0.08, pic=pic, times=times)
        r = flicker.measure(clipmod.Clip(video, Path(td) / "frames-ramp25"), {"object": track}, say=quiet, procs=0)
        rb = (r.fields.get("beat") or {}).get("object") or {}
        check(r.fields.get("beats") is not True,
              "a dot whose brightness only rises: no beat called, at the clock's rhythms or anywhere",
              f"beats {r.fields.get('beats')}, strongest {rb.get('hz')} Hz")
        video, track = _clocked(td, "beat_uneven", "uneven", hz=6.0)
        u = flicker.measure(clipmod.Clip(video, Path(td) / "frames-beat_uneven"), {"object": track}, say=quiet, procs=0)
        ub = (u.fields.get("beat") or {}).get("object") or {}
        check(u.fields.get("beats") is True and abs(ub.get("hz", 0) - 6.0) <= max(3 * (ub.get("hz_err") or 0), 0.1)
              and (u.fields.get("clock") or {}).get("kind") == "uneven" and (ub.get("amplitude") or 0) >= 0.9 * (b.get("amplitude") or 1),
              "a clock that slows half way: the curves read on even times between the frames' own, the beat at 6 Hz, as strong",
              f"{ub.get('hz')} ± {ub.get('hz_err')} Hz, {ub.get('amplitude', 0):.3f} against {b.get('amplitude', 0):.3f}; "
              f"{u.fields.get('finding', '')[:120]}")


def test_the_pictures_own_rate_from_their_repeats():
    """One frame in 25 repeating the one before, in a rhythm (`clip.picture_rate`): 24 different pictures a second on
    25, with five of the rhythm's repeats missed and one frame misread as a repeat; none from repeats at random at the
    same share; none from holds of a third of the frames, which `flicker.cadence` reads."""
    print("\nthe clock: the pictures' own rate from their repeats")
    reps = [r for r in range(13, 471, 25)]
    seen = [r for i, r in enumerate(reps) if i not in (2, 6, 9, 13, 17)] + [3]
    p = clipmod.picture_rate(seen, 1, 470, 25.0)
    check(p is not None and abs(p["every"] - 25) < 0.05 and abs(p["pictures"] - 24.0) < 0.05 and p["on"] == len(reps) - 5,
          "one in 25 repeated, five missed and one misread: about 24 different pictures a second", f"{p}")
    check(p is not None and p["said"].startswith("one frame in 25 repeats the picture before it"), "said in words",
          (p or {}).get("said", ""))
    rng = np.random.default_rng(7)
    fired = sum(clipmod.picture_rate(list(np.flatnonzero(rng.random(470) < 1 / 25) + 1), 1, 470, 25.0) is not None
                for _ in range(300))
    check(fired <= 3, "repeats at random at the same share: no rhythm, 1 time in 100 at most", f"{fired} of 300")
    check(clipmod.picture_rate([n for n in range(2, 301) if n % 3], 1, 300, 30.0) is None and
          clipmod.picture_rate([], 1, 300, 30.0) is None,
          "holds of two frames in three, and none: not read here")


def test_the_report_says_the_clock_in_one_line():
    """The case report's header says the clock in one line where it is not the header's or the frames hold fewer
    pictures than frames, and nothing anywhere else: the clip's block has no clock on an even clip."""
    print("\nthe clock: the report's line")
    import shutil
    import tempfile
    from mcdonald.report import Case, clip_block
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory(prefix="mcdonald-clock-") as td:
        clips = {}
        for name in ("even", "rounded"):
            video, _ = _clocked(td, name, name, n=60)
            clips[name] = clipmod.Clip(video, Path(td) / f"frames-{name}", extract=False)
        even = Case("even", clips["even"].video, clips["even"])
        check("clock" not in clip_block(clips["even"]) and even.clock_said() is None and not any(
              ln.startswith("The header says") for ln in even.markdown().splitlines()), "an even clip: no clock, no line")
        case = Case("rounded", clips["rounded"].video, clips["rounded"])
        check(case.clip.get("clock", {}).get("rate") == "25" and case.clock_said()
              == "The header says 30 frames a second, but the frames come 25 times a second.", "25 on 30: the line", case.clock_said())
        case.add("survey", {}, fields=dict(repeated_frames=3, pictures=clipmod.picture_rate(list(range(13, 471, 25)), 1, 470, 25.0)))
        line = case.clock_said()
        check(line == ("The header says 30 frames a second, but the frames come 25 times a second. They hold about 24 "
                       "different pictures a second: one frame in 25 repeats the one before.") and line in case.markdown(),
              "with the repeats' rhythm: the pictures' own rate too, under the file's line", line)


# ---------------------------------------------------------------- cadence
def test_repeated_frames_are_found():
    """Clips that repeat ~7 % of frames make per-frame differences meaningless."""
    print("\ncadence: repeated frames")
    n, d = np.arange(1, 61), np.full(60, 4.0) + RNG.normal(0, 0.1, 60)
    planted = [11, 23, 24, 47]
    d[[p - 1 for p in planted]] = 0.001
    found = vf.repeats(np.column_stack([n, d]))
    check(found == planted, "finds exactly the planted repeats", f"{found}")


# ---------------------------------------------------------------- detection
def test_a_compact_source_is_found_and_linked():
    """A bright disc on a known path: detection, then linking into a track."""
    print("\ndetection: a compact source on a known path")
    h, w = 400, 700
    truth = {n: (60 + 9.0 * n, 150 + 3.0 * n) for n in range(1, 21)}
    cands = {}
    yy, xx = np.mgrid[0:h, 0:w]
    for n, (x, y) in truth.items():
        g = isotropic(h, w, scale=6.0) * 0.2 + 60
        g += 900 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 3.0 ** 2))
        cands[n] = vf.source_candidates(g, np.zeros(g.shape, bool), size=6.0)
    found = sum(1 for n in truth if any(
        np.hypot(c[0] - truth[n][0], c[1] - truth[n][1]) < 2.0 for c in cands.get(n, [])))
    check(found == len(truth), "the object is among the candidates in every frame",
          f"{found} of {len(truth)}")
    trk = vf.link_track(cands, 1, 20)
    check(len(trk) >= 18, "the linker covers the path", f"{len(trk)} of 20 frames")
    if trk:
        err = max(np.hypot(xy[0] - truth[n][0], xy[1] - truth[n][1])
                  for n, xy in trk.items() if n in truth)
        check(err < 2.0, "and lands on the object", f"worst error {err:.2f} px")


def test_a_fast_object_needs_a_velocity_prior():
    """The linker's gate is 25 + 12*gap px. Anything faster than that per
    frame is outside its own gate on the first step, and the track dies at one
    point -- which is what happened to PR113 (142 px/frame) before the
    velocity argument existed."""
    print("\ndetection: acquiring a fast object")
    h, w = 700, 1400
    vx, vy = -103.0, 98.0
    truth = {n: (1100 + vx * (n - 1), 120 + vy * (n - 1)) for n in range(1, 5)}
    yy, xx = np.mgrid[0:h, 0:w]
    cands = {}
    for n, (x, y) in truth.items():
        g = isotropic(h, w, scale=6.0) * 0.2 + 60
        g += 900 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 4.0 ** 2))
        cands[n] = vf.source_candidates(g, np.zeros(g.shape, bool), size=8.0)

    blind = vf.link_track(cands, 1, 4, seed=(1, *truth[1]))
    check(len(blind) == 1, "without a velocity it dies after the seed frame",
          f"{len(blind)} of 4 frames")

    primed = vf.link_track(cands, 1, 4, seed=(1, *truth[1]), velocity=(vx, vy))
    check(len(primed) == 4, "with one it follows the whole transit",
          f"{len(primed)} of 4 frames")
    if len(primed) == 4:
        err = max(np.hypot(p[0] - truth[n][0], p[1] - truth[n][1]) for n, p in primed.items())
        check(err < 2.0, "and lands on the object every frame", f"worst {err:.2f} px")

    wide = vf.link_track(cands, 1, 4, seed=(1, *truth[1]), gate=(25.0, 200.0))
    check(len(wide) == 4, "a widened gate also works, when the velocity is unknown",
          f"{len(wide)} of 4 frames")


def test_two_marks_give_the_velocity():
    print("\ndetection: velocity from hand marks")
    v = vf.velocity_from_marks({408: (1009.0, 313.0), 411: (702.0, 604.0)})
    check(v is not None and abs(v[0] + 102.3) < 0.2 and abs(v[1] - 97.0) < 0.2,
          "two clicks on PR113 give (-102.3, +97.0) px/frame",
          f"({v[0]:+.1f}, {v[1]:+.1f}); documented (-103, +98)")
    check(vf.velocity_from_marks({5: (1.0, 2.0)}) is None, "one mark gives None, not a guess")


def test_the_detector_scale_must_match_the_object():
    """A matched filter much smaller than the object misses it outright, not
    merely weakly: PR113's 25 px object is 71 px from the nearest candidate at
    the 9 px default."""
    print("\ndetection: scale sweep")
    h, w = 400, 700
    cx, cy, rad = 350.0, 200.0, 12.0
    yy, xx = np.mgrid[0:h, 0:w]
    g = isotropic(h, w, scale=6.0) * 0.2 + 60
    g += 700 * (np.hypot(xx - cx, yy - cy) <= rad)
    bad = np.zeros(g.shape, bool)

    small = vf.source_candidates(g, bad, size=5.0, n_max=25, min_resp=5.0)
    d_small = min(np.hypot(c[0] - cx, c[1] - cy) for c in small) if small else 1e9
    best, sweep = vf.best_scale(g, bad, (cx, cy), sizes=(5, 9, 15, 21, 31), tol=5.0)
    check(best is not None, "the sweep finds a scale that works", f"size={best}")
    if best:
        check(sweep[best]["nearest_px"] < 5.0, "and it lands on the object",
              f"{sweep[best]['nearest_px']:.1f} px at size={best}")
        check(best >= 15, "which is comparable to the object, not the default 9",
              f"object diameter {2 * rad:.0f} px, chosen scale {best}")
    check(d_small > sweep[best]["nearest_px"], "a too-small filter does worse",
          f"size=5 misses by {d_small:.0f} px")


class _Blurred:
    """Grey frames with 30 points of the scene drawn as Gaussians of sigma 1 px (2.35 px wide at
    half their peak), panning 1 px a frame, 12 hot 2 x 2 blocks that stay on the sensor (narrower
    than a point: ~1.9 px), and an object
    moving 3 px a frame: a point like them, a disc `obj` px across, or a point clipped at white."""
    n0, n1, W, H = 1, 60, 640, 480

    def __init__(self, obj, points=30):
        self.obj, self.cache = obj, {}
        yy, xx = np.mgrid[-6:7, -6:7]
        self.stamp = 120 * np.exp(-(xx ** 2 + yy ** 2) / 2.0)
        self.at = np.random.default_rng(7).integers(40, [520, 440], (points, 2))
        self.hot = np.random.default_rng(8).integers(40, [600, 440], (12, 2))

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + np.random.default_rng(n).normal(0, 3, (self.H, self.W))
            for x, y in self.at:
                g[y - 6:y + 7, x + n - 6:x + n + 7] += self.stamp
            for x, y in self.hot:
                g[y:y + 2, x:x + 2] += 150
            ox, oy = 100 + 3 * n, 240
            if self.obj == "point":
                g[oy - 6:oy + 7, ox - 6:ox + 7] += self.stamp
            elif self.obj == "clipped":
                g[oy - 6:oy + 7, ox - 6:ox + 7] += 4 * self.stamp
            elif self.obj == "clipped disc":
                yy, xx = np.mgrid[0:self.H, 0:self.W]
                g += 250 * (np.hypot(xx - ox, yy - oy) <= 12)
            else:
                yy, xx = np.mgrid[0:self.H, 0:self.W]
                g += 120 * (np.hypot(xx - ox, yy - oy) <= self.obj / 2)
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


def test_a_point_is_told_from_a_body_by_the_blur_of_the_clip():
    """PR135's agent divided by 7.4 px for a group of hot points and got 28.6 body lengths a
    second: 7.4 is the detector's smallest scale, which a point reads as. Where there are
    frames, how wide a point is drawn is measured on the clip's sharpest spots, and the object
    against it; a speed in body lengths of an object no wider than a point is NO POWER."""
    print("\nthe blur of a point, and whether the object is wider")
    masks = dict(blocks=np.zeros((480, 640), bool), graphics=np.zeros((480, 640), bool), colour=True)
    track = {n: (100.0 + 3 * n, 240.0) for n in range(1, 61)}
    p = vf.point_blur(_Blurred("point"), track, masks)
    check(p["spots"] >= vf.BLUR_SPOTS and abs(p["blur_fwhm_px"] - 2.35) < 0.15 and p["resolved"] is False,
          "points 2.35 px wide: the blur is read as that, and an object that is one is not resolved",
          f"blur {p['blur_fwhm_px']:.2f} px from {p['spots']} spots, object {p['object_fwhm_px']:.2f}")
    check(p["on_the_sensor"] >= 12 * p["frames"] // 2,
          "hot pixels that stay on the sensor are left out: drawn without the optics, they are narrower than a point",
          f"{p['on_the_sensor']} left out")
    c = vf.point_blur(_Blurred("clipped"), track, masks)
    check(c["object_clipped"] > c["frames"] // 2 and c["resolved"] is None,
          "a point clipped at white looks wider than the blur, and cannot be told from a body: not measured "
          "(PR135's hot points)", f"clipped on {c['object_clipped']} of {c['frames']} frames, {c['object_fwhm_px']:.1f} px")
    k = vf.point_blur(_Blurred("clipped disc"), track, masks)
    check(k["object_clipped"] > k["frames"] // 2 and k["resolved"] is True,
          "a disc 24 px across clipped at white is wider than clipping can make a point: resolved (PR055's disc)",
          f"{k['object_fwhm_px']:.1f} px against {k['blur_fwhm_px']:.2f}")
    for d in (6, 24):
        q = vf.point_blur(_Blurred(d), track, masks)
        check(q["resolved"] is True and q["object_fits"] == q["frames"],
              f"a disc {d} px across is resolved", f"object {q['object_fwhm_px']:.1f} px, blur {q['blur_fwhm_px']:.2f}")
    e = vf.point_blur(_Blurred("point", points=0), track, masks)
    check(e["blur_fwhm_px"] is None and e["resolved"] is None,
          "with no points but the object to measure the blur on, it is not measured, and nothing is claimed",
          f"{e['spots']} spots")


def test_clipped_is_a_flat_top_not_a_grey_level():
    """V1 (the visual-arts survey, section 3.1; method section 50): a core is clipped where its top is at the picture's
    ceiling or flat -- five of its 3 x 3 pixels within a code of its top, the top 50 codes over its level -- not where
    it passes grey 250. A peak of 252 is a peak; a plateau at 240, at a sensor's ceiling, is a clip; a faint wide top,
    flat at the pixel scale by itself, is not called one; a dark core at the floor is."""
    print("\nclipped: a flat top, not a grey level")
    yy, xx = np.mgrid[-1:2, -1:2]
    peak = 60 + 197 * np.exp(-((xx - 0.2) ** 2 + (yy + 0.1) ** 2) / 2.0)
    check(not vf.flat_top(np.round(peak), level=60.0), "a peak of 252 with no flat top is not clipped (grey 250 called it)",
          f"top {np.round(peak).max():.0f}")
    plateau = np.minimum(60 + 400 * np.exp(-(xx ** 2 + yy ** 2) / 4.0), 240.0)
    check(vf.flat_top(np.round(plateau), level=60.0), "a plateau at 240, a sensor's own ceiling, is clipped (250 did not call it)")
    check(vf.flat_top(np.minimum(peak + 10, 255.0)), "a core at the picture's ceiling is clipped, flat or not")
    faint = 100 + 20 * np.exp(-(xx ** 2 + yy ** 2) / 18.0)
    check(not vf.flat_top(np.round(faint), level=100.0), "a faint wide top, flat at the pixel scale by itself, is not called clipped")
    check(vf.flat_top(np.full((3, 3), 0.0), dark=True) and not vf.flat_top(np.round(255 - peak), dark=True, level=195.0),
          "dark: a core at the floor is clipped, a dip of the same shape as the peak is not")
    lv = clipmod.headroom_levels({"stretched": True})
    check(abs(lv.ceiling - 278.3) < 0.1 and abs(lv.floor + 18.6) < 0.1 and not vf.flat_top(np.round(peak) + 10, lv, level=70.0),
          "in the picture with headroom the ceiling is Y 255 (278.3), and 262 is a peak there",
          f"{lv.floor:.1f} to {lv.ceiling:.1f}")


def test_the_headroom_the_extraction_cuts_is_read_from_the_file():
    """A studio-range clip (yuv420p, tagged tv, lossless) with a point whose core peaks at Y 245, ten codes into the
    superwhites, over scene points at Y 100-150: the extraction stretches it to 255 and cuts it flat there, so on the
    extracted frames it is clipped and its width is not measured; read from the file's own luma (`Clip.headroom`) it
    peaks near 266.6 with no flat top, is not clipped, and is told from a body. The levels record says the stream's range,
    the share of pixels past 235, and that the extraction cuts the object's core on every frame. `point_blur` reads the
    extracted frames unless asked (BLUR_HEADROOM; method section 50: on PR135 the headroom lets the flock's other birds
    in as the scene's points)."""
    print("\nlevels: the headroom the extraction cuts, read from the file")
    import subprocess
    W, H, N = 320, 240, 24
    rng = np.random.default_rng(42)
    at = rng.integers(30, [W - 30, H - 30], (24, 2))
    ys, xs = np.mgrid[0:H, 0:W]
    frames = []
    for n in range(N):
        y = 60 + rng.normal(0, 1.0, (H, W))
        for x0, y0 in at:
            y += 70 * np.exp(-((xs - x0 - 0.5 * n) ** 2 + (ys - y0) ** 2) / 2.0)
        y += 185 * np.exp(-((xs - 80 - 3 * n) ** 2 + (ys - 120) ** 2) / 2.0)
        frames.append(np.clip(np.round(y), 0, 255).astype(np.uint8))
    uv = np.full((H // 2, W // 2), 128, np.uint8).tobytes()
    with tempfile.TemporaryDirectory() as td:
        video = Path(td) / "studio.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{W}x{H}", "-r", "30",
                        "-i", "-", "-c:v", "ffv1", "-pix_fmt", "yuv420p", "-color_range", "tv", str(video)],
                       input=b"".join(f.tobytes() + uv + uv for f in frames), check=True)
        clip = clipmod.Clip(video, Path(td) / "frames")
        d = clip.declared
        check(d["range"] == "studio" and d["stretched"] and d["luma"], "the stream's range is read: studio, stretched", f"{d}")
        n = 10
        ox = 80 + 3 * (n - 1)
        core = (slice(119, 122), slice(ox - 1, ox + 2))
        g, y, h = clip.grey(n)[core], clip.luma(n)[core], clip.headroom(n)[core]
        check(g.max() == 255 and y.max() >= 244 and abs(h.max() - (y.max() - 16) * 255 / 219) < 0.01,
              "the extracted grey is cut at 255; the luma keeps its 245 (to the noise); the headroom picture reads it past 255",
              f"grey {g.max():.0f}, Y {y.max():.0f}, headroom {h.max():.1f}")
        masks = dict(blocks=np.zeros((H, W), bool), graphics=np.zeros((H, W), bool), colour=True)
        track = {k: (80.0 + 3 * (k - 1), 120.0) for k in range(1, N + 1)}
        cut = vf.point_blur(clip, track, masks)
        kept = vf.point_blur(clip, track, masks, headroom=True)
        check(cut["object_clipped"] > cut["object_fits"] // 2 and cut["resolved"] is None and cut["picture"] == "extracted",
              "on the extracted frames (point_blur's default) the object is clipped, and its width is not measured", f"{cut}")
        check(kept["object_clipped"] == 0 and kept["resolved"] is False and kept["picture"] == "headroom",
              "with the headroom it is not clipped, and is told from a body: a point", f"{kept}")
        lv = vf.clip_levels(clip, track, False, masks)
        o = lv["object"]
        check(lv["highest"] >= 244 and lv["above"] > 0 and o["past_nominal"] == o["frames"] and o["extraction_cuts"] == o["frames"],
              "the levels record: luma up to 245, a share above 235, the object's core past 235 and cut on every frame",
              vf.levels_said(lv))
        gray = Path(td) / "gray.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", "30",
                        "-i", "-", "-c:v", "ffv1", "-pix_fmt", "gray", str(gray)], input=b"".join(f.tobytes() for f in frames[:3]), check=True)
        g2 = clipmod.Clip(gray, Path(td) / "gray_frames")
        check(g2.declared["range"] == "full" and not g2.declared["stretched"] and np.array_equal(g2.headroom(2), g2.grey(2)),
              "a grey stream is full range: nothing is stretched, and the headroom picture is the extracted grey")


class _Flock:
    """Six points (Gaussians, sigma 1 px) about a centre moving (4, 1) px a frame, drawn between
    pixels, with 0.3 px of jitter: `kind` "rigid" keeps their places (the whole growing 0.1 % a
    frame, as a slow zoom does), "shuffle" lets each drift 8 px about its place, over two
    seconds, as birds in a flock do, "one" is one point.
    And four hot 2 x 2 blocks that stay on the sensor."""
    n0, n1, W, H = 1, 90, 640, 480

    def __init__(self, kind):
        self.kind, self.cache = kind, {}
        rng = np.random.default_rng(3)
        self.home = np.array([(-40, -10), (-20, 15), (0, -20), (15, 10), (35, -5), (50, 20)], float)
        t = np.arange(self.n1 + 1)[:, None, None]         # each drifts 8 px about its place, over two seconds
        self.walk = 8 * np.sin(2 * np.pi * t / 60.0 + rng.uniform(0, 2 * np.pi, (1, 6, 2)))
        self.jit = rng.normal(0, 0.3, (self.n1 + 1, 6, 2))
        self.hot = [(150, 330), (420, 80), (500, 400), (260, 150)]

    def centre(self, n):
        return 150.0 + 4 * n, 220.0 + 1 * n

    def points(self, n):
        c = np.array(self.centre(n))
        if self.kind == "one":
            return c[None] + self.jit[n, :1]
        at = self.home * (1 + 0.001 * n) + (self.walk[n] if self.kind == "shuffle" else 0)
        return c + at + self.jit[n]

    def rgb(self, n):
        if n not in self.cache:
            g = 50 + np.random.default_rng(n).normal(0, 2, (self.H, self.W))
            yy, xx = np.mgrid[-6:7, -6:7]
            for x, y in self.points(n):
                xi, yi = int(round(x)), int(round(y))
                g[yi - 6:yi + 7, xi - 6:xi + 7] += 150 * np.exp(-((xx - (x - xi)) ** 2 + (yy - (y - yi)) ** 2) / 2.0)
            for x, y in self.hot:
                g[y:y + 2, x:x + 2] += 150
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


def test_a_members_noise_does_not_hang_on_the_groups_speed():
    """A member's position noise is read from its second differences (2026-11-07, after the air-and-sea survey's W-TU11):
    the rms about a 7-frame running median it replaced read 0.5 px of jitter as 0.17-0.28 px on a group drifting 1-2.4 px a
    frame, so a rigid formation crossing the picture read "neither" or, with more jitter, "shuffling". Drawn here: four
    members 60-90 px apart, 0.75 px of jitter, 300 frames -- at rest, drifting (2, -1.4) px a frame, and turning with their
    heading on a circle of 40 px -- and the same drifting group with each member's place a random walk of 0.75 px a frame."""
    print("\ngroups: a member's noise at any speed")
    from mcdonald import groups
    rng = np.random.default_rng(31)
    n, jit = 300, 0.75
    t = np.arange(n, dtype=float)
    off = np.array([[-40.0, -20.0], [35.0, -25.0], [-30.0, 30.0], [45.0, 25.0]])

    def drawn(kind):
        if kind == "at rest":
            c, h = np.c_[np.full(n, 500.0), np.full(n, 400.0)], np.zeros(n)
        elif kind == "turning":
            w = math.hypot(2.0, 1.4) / 40.0
            c, h = np.c_[500 + 40 * np.sin(w * t), 400 - 40 * np.cos(w * t)], w * t
        else:
            c, h = np.c_[500 + 2.0 * t, 400 - 1.4 * t], np.zeros(n)
        out = {}
        for i, o in enumerate(off):
            r = np.c_[o[0] * np.cos(h) - o[1] * np.sin(h), o[0] * np.sin(h) + o[1] * np.cos(h)]
            if kind == "shuffling":
                r = r + np.cumsum(rng.normal(0, 0.75, (n, 2)), axis=0)   # a walk the noise can see (below)
            p = c + r + rng.normal(0, jit, (n, 2))
            out[i + 1] = {k + 1: (float(p[k, 0]), float(p[k, 1])) for k in range(n)}
        return out
    for kind in ("at rest", "drifting", "turning"):
        g = drawn(kind)
        noise = [groups._noise(m) for m in g.values()]
        old = [groups._noise_median(m) for m in g.values()]
        r = groups.rigidity(g)
        check(all(abs(x - jit) < 0.1 for x in noise) and r["rigid"] is True,
              f"a rigid group {kind}: each member's noise is its jitter, and the group reads rigid",
              f"noise {np.round(noise, 2).tolist()} px for {jit} (the running median's {np.round(old, 2).tolist()}); {r['finding'][:70]}")
    # the shuffle must be strong enough for the unbiased noise to see: on 40 draws each (2026-11-07), a walk of 0.25 px a
    # frame read rigid 14 and "neither" 26 times, 0.5 px "shuffling" 8 times, 0.75 px "shuffling" 37 times. The running
    # median called the weak walks "shuffling" only because it read the drifting members' noise low.
    r = groups.rigidity(drawn("shuffling"))
    check(r["rigid"] is False, "members whose places wander, drifting: shuffling", r["finding"][:90])
    sparse = {k: (float(k), 0.1 * (k % 3)) for k in range(1, 60, 2)}
    check(groups._noise(sparse) == groups._noise_median(sparse) is not None,
          "a member seen only every other frame has no second differences: the running median's reading stands in")


def test_a_group_is_told_to_be_one_and_whether_its_members_keep_their_places():
    """PR135's "6X SMALL SPHERICAL OBJECTS" were linked as one track, and `propose` listed them
    as one thing; the agent wrote its own member tracker to ask what tells a flock from a
    formation -- do the members keep their places? `groups` asks it: the points near the track,
    followed frame to frame against the group's own motion, sensor defects left out, and every
    pair's separation held against the members' own position noise."""
    print("\ngroups: several points, and whether they keep their places")
    from mcdonald import groups
    masks = dict(blocks=np.zeros((480, 640), bool), graphics=np.zeros((480, 640), bool), colour=True)
    got = {}
    for kind in ("rigid", "shuffle", "one"):
        clip = _Flock(kind)
        track = {n: clip.centre(n) for n in range(1, 91)}
        got[kind] = groups.measure(clip, track, masks, out=None, say=lambda *a: None).fields
    r, s, o = got["rigid"], got["shuffle"], got["one"]
    check(r["several"] and r["points_per_frame"]["median"] == 6 and r["members_followed"] == 6,
          "six points about the track: several, and six members followed", f"{r['points_per_frame']}, {r['members_followed']} followed")
    check(r["rigid"] is True and len(r["pairs"]) == 15,
          "a formation that keeps its places, under a slow zoom and 0.3 px of jitter: rigid", r["finding"][:90])
    check(s["rigid"] is False, "members that wander about the group: they change places", s["finding"][:90])
    check(o["several"] is False and o["rigid"] is None, "one point: a single thing, and nothing is claimed about places",
          o["finding"])
    disc = _Blurred(24)
    d = groups.measure(disc, {n: (100.0 + 3 * n, 240.0) for n in range(1, 61)}, masks, out=None, say=lambda *a: None).fields
    check(d["several"] is False, "a disc 24 px across, whose rim the small detector fires on all the way round, is not a group",
          f"{d['points_per_frame']}")
    clip = _Flock("rigid")
    tracks, _, fixed, _ = groups.members(clip, {n: clip.centre(n) for n in range(1, 91)}, masks)
    moved = [np.hypot(*np.subtract(t[max(t)][:2], t[min(t)][:2])) for t in tracks.values() if len(t) >= groups.MIN_FRAMES]
    check(fixed > 0 and min(moved) > 100,
          "the hot pixels the group runs past are left out, and every member followed moves with it",
          f"{fixed} spots on the sensor; members moved {min(moved):.0f}-{max(moved):.0f} px")


class _Beating:
    """Points 2.35 px wide on a grainy background, each moving `v` px a frame -- a fraction, so a
    small aperture on the rounded position would make a beat of its own -- and each at `beats`
    = [(Hz, share, phase)] (share 0: constant)."""
    n0, n1, W, H, fps = 1, 150, 400, 300, 30000 / 1001

    def __init__(self, beats, v=(0.37, 0.21)):
        self.beats, self.v, self.cache = beats, v, {}

    def at(self, j, n):
        return 80.0 + 60 * j + self.v[0] * n, 120.0 + 25 * j + self.v[1] * n

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + np.random.default_rng(n).normal(0, 2, (self.H, self.W))
            yy, xx = np.mgrid[-7:8, -7:8]
            for j, (hz, share, ph) in enumerate(self.beats):
                x, y = self.at(j, n)
                xi, yi = int(round(x)), int(round(y))
                a = 120 * (1 + share * np.sin(2 * np.pi * hz * n / self.fps + np.radians(ph)))
                g[yi - 7:yi + 8, xi - 7:xi + 8] += a * np.exp(-((xx - (x - xi)) ** 2 + (yy - (y - yi)) ** 2) / 2.0)
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


class _Brief(_Beating):
    """_Beating's points over 40 frames: too short for the stage's beat, read anyway (item 8). At module level, as a
    class a process pool pickles must be."""
    n1 = 40


class _Closing:
    """A thing on a straight line at a steady speed through a pinhole (method section 33): its distance goes as |t_z - t|, so
    a disc's radius as a / |t_z - t| and its offset from the vanishing point -- the frame's middle -- as w / |t_z - t|, its
    brightness per pixel steady (so its light, its area, goes as 1 / R²); or a point of fixed blur whose light goes as
    1 / R²; or a disc that holds its size. A gain multiplies the whole picture. Four seconds at 30 frames a second, in a
    frame wide enough for the size's stamp. At module level, for the process pools."""
    n0, n1, W, H, fps = 1, 120, 400, 300, 30.0

    def __init__(self, a=24.0, t_z=6.0, grow=True, point=False, lum=90.0, w=(150.0, 60.0), gain=0.25):
        self.a, self.t_z, self.grow, self.point, self.lum, self.w, self.gain, self.cache = a, t_z, grow, point, lum, w, gain, {}

    def d(self, n):
        return abs(self.t_z - (n - 1) / self.fps) if self.grow else abs(self.t_z)

    def at(self, n):
        return 200.0 + self.w[0] / self.d(n), 150.0 + self.w[1] / self.d(n)

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + np.random.default_rng(n).normal(0, 2, (self.H, self.W))
            x, y = self.at(n)
            yy, xx = np.mgrid[0:self.H, 0:self.W]
            if self.point:
                g += self.lum * (abs(self.t_z) / self.d(n)) ** 2 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / 2.0)
            else:
                g += self.lum / (1 + np.exp((np.hypot(xx - x, yy - y) - self.a / self.d(n)) / 1.2))
            g *= 1 + self.gain * np.sin(2 * np.pi * ((n - 1) / self.fps) / 1.7)
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


class _Flasher(_Beating):
    """A dark body, 12 px across in radius, on a grainy sky, carrying a small light 8 px from its middle that flashes
    `rate` times a second for `width` s each time -- red (the red channel only), white, or "black-hot" (dark, as a hot
    light is on a black-hot thermal display, where the hot body is dark too) -- or never (rate 0). Ten seconds at 29.97
    frames a second. At module level, for the process pools (item 13)."""
    n1 = 300

    def __init__(self, rate=1.0, colour="red", width=0.2, start=0.45):
        super().__init__([], v=(0.31, 0.17))
        self.rate, self.colour, self.width, self.start = rate, colour, width, start

    def at(self, j, n):
        return 150.0 + self.v[0] * n, 140.0 + self.v[1] * n

    def lit(self, n):
        if not self.rate:
            return False
        t = (n - 1) / self.fps - self.start
        return t >= 0 and (t * self.rate) % 1.0 < self.width * self.rate

    def rgb(self, n):
        if n not in self.cache:
            rng = np.random.default_rng(n)
            g = 150 + rng.normal(0, 2, (self.H, self.W))
            x, y = self.at(0, n)
            yy, xx = np.mgrid[:self.H, :self.W]
            g -= 90 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 6.0 ** 2))
            c = np.repeat(g[..., None], 3, 2) + rng.normal(0, 1.5, (self.H, self.W, 3))     # each channel's own grain
            if self.lit(n):
                spot = 100 * np.exp(-((xx - x - 8) ** 2 + (yy - y + 3) ** 2) / 2.0)
                if self.colour == "red":
                    c[..., 0] += spot
                elif self.colour == "black-hot":
                    c -= spot[..., None]
                else:
                    c += spot[..., None]
            self.cache[n] = np.clip(c, 0, 255).astype(np.uint8)
        return self.cache[n]


class _Jittered(_Beating):
    """_Beating's one point over a textured scene, the whole picture -- scene and point -- moved `jitter` px along x at
    `jitter_hz` (a cooler's or a gimbal's jitter); with `flat`, over a featureless grey instead. At module level, for the
    process pools."""
    scene = None

    def __init__(self, beats, jitter=0.0, jitter_hz=6.0, flat=False):
        super().__init__(beats, v=(0.37, 0.21))
        self.jitter, self.jitter_hz, self.flat = jitter, jitter_hz, flat

    def rgb(self, n):
        if n not in self.cache:
            from scipy import ndimage
            if _Jittered.scene is None:
                _Jittered.scene = np.clip(ndimage.gaussian_filter(np.random.default_rng(3).normal(0, 1, (self.H, self.W)), 2.5)
                                          * 80 + 60, 20, 110)        # about 9 grey levels of detail: the point stays above it
            dx = self.jitter * np.sin(2 * np.pi * self.jitter_hz * n / self.fps)
            base = np.full((self.H, self.W), 60.0) if self.flat else ndimage.shift(_Jittered.scene, (0, dx), order=3, mode="nearest")
            g = base + np.random.default_rng(n).normal(0, 1.0, (self.H, self.W))
            yy, xx = np.mgrid[-7:8, -7:8]
            hz, share, ph = self.beats[0]
            x, y = self.at(0, n)
            x += dx
            xi, yi = int(round(x)), int(round(y))
            a = 120 * (1 + share * np.sin(2 * np.pi * hz * n / self.fps + np.radians(ph)))
            g[yi - 7:yi + 8, xi - 7:xi + 8] += a * np.exp(-((xx - (x - xi)) ** 2 + (yy - (y - yi)) ** 2) / 2.0)
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


class _Flyer(_Beating):
    """A bird drawn as flyer 5 was measured (2026-09-29): a point faint far off and bright as it comes,
    whose brightness beats twice a stroke -- the double of the wingbeat stronger than the beat itself --
    at a rate that settles from 4.8 to 3.9 Hz over the first half of the clip and holds after."""
    n0, n1 = 1, 210

    def __init__(self):
        super().__init__([(0, 0, 0)])
        n = np.arange(self.n1 + 2)
        rate = np.where(n < 105, 4.8 - 0.9 * n / 105, 3.9)                     # Hz, frame by frame
        self.phase = 2 * np.pi * np.cumsum(rate) / self.fps

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + np.random.default_rng(n).normal(0, 2, (self.H, self.W))
            yy, xx = np.mgrid[-7:8, -7:8]
            x, y = self.at(0, n)
            xi, yi = int(round(x)), int(round(y))
            bright = 0.25 + 0.75 * min(n / 140, 1.0)                              # faint, then bright
            a = 120 * bright * (1 + 0.08 * np.sin(self.phase[n]) + 0.16 * np.sin(2 * self.phase[n]))
            g[yi - 7:yi + 8, xi - 7:xi + 8] += a * np.exp(-((xx - (x - xi)) ** 2 + (yy - (y - yi)) ** 2) / 2.0)
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


# ---- groups: one rigid body or several, and do the members keep their places (session 23, method section 60) ----------
# The four tests below are named to sort after every other test of this suite, so that adding them moves no other test
# to another `--part`.
def _drawn_group(rng, kind, members=6, frames=150, jitter=0.3, drift=0.0, colour=0.0, held=False):
    """(ids, frames, x, y) of a drawn group, 0.3 px of jitter on every member unless said. kind "body": points of one
    rigid body about 40 px across that turns up to 50 degrees about a random axis under a 10 % zoom and a pan;
    "formation": a flat figure that keeps its places under a shift, a roll of up to 20 degrees and a 10 % zoom, each
    place also changing steadily by about a pixel. drift: each member also drifts on a smooth path of its own (a walk
    in its velocity), that many px rms about its place: a white step a frame would be read as jitter, and is not how a
    bird moves.
    colour: the jitter's lag-1 correlation (an AR(1)). held: a camera that repeats each picture for two or three frames
    (0.1 px of jitter a picture, 0.01 px between the repeats)."""
    P, F = members, frames
    u = np.linspace(0.0, 1.0, F)[:, None, None]
    if kind == "body":
        S = rng.normal(0, 40.0, (P, 3))
        axis = rng.normal(size=3)
        axis /= np.linalg.norm(axis)
        K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
        A = np.radians(rng.uniform(25, 50)) * u[:, 0, 0]
        R = np.eye(3) + np.sin(A)[:, None, None] * K + (1 - np.cos(A))[:, None, None] * (K @ K)
        pos = np.einsum("fij,pj->fpi", R, S)[..., :2]
    else:
        S = rng.normal(0, 40.0, (P, 2)) + rng.normal(0, 1.0, (P, 2)) * u
        A = np.radians(rng.uniform(-20, 20)) * u[:, 0, 0]
        c, s = np.cos(A)[:, None], np.sin(A)[:, None]
        pos = np.stack([c * S[..., 0] - s * S[..., 1], s * S[..., 0] + c * S[..., 1]], axis=-1)
    pos = (1 + rng.uniform(-0.1, 0.1) * u) * pos + rng.normal(0, 1.0, 2) * np.arange(F)[:, None, None]
    if held:
        jit, f = np.empty((F, P, 2)), 0
        while f < F:
            n = int(rng.choice([2, 2, 3, 2, 3]))
            jit[f:f + n] = rng.normal(0, 0.1, (1, P, 2))
            f += n
        jit += rng.normal(0, 0.01, (F, P, 2))
    else:
        e = rng.normal(size=(F + 50, P, 2))
        for k in range(1, F + 50):
            e[k] = colour * e[k - 1] + math.sqrt(1 - colour ** 2) * e[k]
        jit = jitter * e[50:]
    if drift:
        own = np.cumsum(np.cumsum(rng.normal(size=(F, P, 2)), axis=0), axis=0)
        own -= own.mean(0)
        pos = pos + drift * own / own.std(0)
    pos = pos + jit
    return list(range(1, P + 1)), list(range(1, F + 1)), pos[..., 0], pos[..., 1]


def _as_tracks(ids, frames, x, y):
    """The stage's member tracks from a drawn group: {id: {frame: (x, y, response)}}."""
    return {i: {n: (float(x[k, c]), float(y[k, c]), 1.0) for k, n in enumerate(frames)} for c, i in enumerate(ids)}


def test_with_a_unit_root_and_without_adf_and_kpss_hold_their_published_lines():
    """The two tests the places reading borrows from econometrics (E21), as built in `groups` with no new dependency:
    the augmented Dickey-Fuller t ratio (a constant, a trend, the lag rule's lagged differences) under MacKinnon's
    (2010) line, and the KPSS statistic about a trend over the table of Kwiatkowski et al. (1992). Drawn at a track's
    length, 150 frames: random walks for ADF's rate, white series for KPSS's, and each the other way for power. And the
    known trap that keeps ADF from saying "keeps its place" by itself: a walk under ten times its step of jitter."""
    print("\ngroups: ADF and KPSS at their published lines, on drawn series")
    from mcdonald import groups
    rng = np.random.default_rng(601)
    n, m = 150, 400
    t = 0.02 * np.arange(n)
    walks = np.cumsum(rng.normal(size=(m, n)), axis=1) + t
    white = rng.normal(size=(m, n)) + t
    buried = np.cumsum(rng.normal(size=(m, n)), axis=1) + 10.0 * rng.normal(size=(m, n))
    line = groups.adf_line(n - 1 - groups.lag_rule(n))
    back = [sum(groups.adf(y)[0] < line for y in Y) for Y in (walks, white, buried)]
    stat = [groups.kpss(Y.T, True)[0] for Y in (walks, white)]
    over = [int((s > groups.KPSS_LINE[True][0.05]).sum()) for s in stat]
    traffic.rate(check, "a random walk is said to return to its line about one time in 20 (ADF, MacKinnon's 5 % line)",
                 back[0], m, 0.05, f"{back[0]} of {m}; the line at {n} frames: {line:.2f}")
    traffic.rate(check, "a white series is said to keep going about one time in 20 (KPSS about a trend, its 5 % line)",
                 over[1], m, 0.05, f"{over[1]} of {m}")
    check(back[1] >= 0.99 * m and over[0] >= 0.8 * m, "and each sees the other: white series return, random walks keep going",
          f"ADF {back[1]} of {m} white series; KPSS {over[0]} of {m} walks (20,000 drawn: 92 %)")
    check(back[2] > 0.5 * m, "a walk under ten times its step of jitter is said to return more often than not: why the "
                             "places reading never rests on ADF alone", f"{back[2]} of {m}")
    check(groups.lag_rule(60) == 3 and groups.lag_rule(150) == 4 and groups.lag_rule(600) == 6 and
          abs(groups.adf_line(10 ** 9, 0.05) + 3.41049) < 1e-6, "the lag rule is KPSS's l4, and the line's limit MacKinnon's -3.41")
    white = rng.normal(0, 0.3, (300, 4))
    held = np.repeat(rng.normal(0, 0.1, (150, 4)), 2, axis=0) + rng.normal(0, 0.01, (300, 4))
    fr = list(range(1, 301))
    old = groups.JITTER_LAGS
    try:
        groups.JITTER_LAGS = (1,)
        one = groups.jitter_read(held, fr)
    finally:
        groups.JITTER_LAGS = old
    check(np.allclose(groups.jitter_read(white, fr), 0.32, atol=0.05) and one.max() < 0.07 and groups.jitter_read(held, fr).min() > 0.09,
          "the jitter at the frame scale: 0.3 px of white jitter reads 0.3 (the largest of three readings: a few per cent "
          "high); pictures held for two frames read half their 0.1 px a frame apart and all of it at one to three frames",
          f"white {np.round(groups.jitter_read(white, fr), 2).tolist()}; held, lag 1: {np.round(one, 3).tolist()}, "
          f"lags 1-3: {np.round(groups.jitter_read(held, fr), 2).tolist()}")


def test_yes_no_or_cannot_say_one_rigid_body_and_whether_members_keep_their_places():
    """The two calibrated readings beside `rigid` (2026-11-13). One rigid body or several: what is left off the best
    rank-3 fit of the group's centred positions (rank 2 with four members), held to its own blocks drawn again and to
    the detector's own errors (IDEAS M7, B23). Do the members keep their places: every separation over the group's
    size, its wander about a line held the same way, and whether it returns (E21, S14). Each has "cannot say" among its
    answers: too few members, too short a track, or a wander that comes back."""
    print("\ngroups: one rigid body or several, and whether the members keep their places")
    from mcdonald import groups as g
    rng = np.random.default_rng(602)

    def read(*a, **k):
        ids, fr, x, y = _drawn_group(rng, *a, **k)
        return g.one_body(ids, fr, x, y), g.places(ids, fr, x, y)
    a, b = read("body")
    check(a["outcome"] == g.ONE_BODY and a["rank"] == 3 and a["ratio"] < 1.5,
          "six points of one body turning in depth under a zoom: one rigid body", a["finding"][:110])
    check(b["outcome"] != g.KEEP, "and its separations change as it turns: the places reading does not say they are kept",
          b["finding"][:90])
    a, b = read("body", drift=5.0)
    check(a["outcome"] == g.SEVERAL and b["outcome"] == g.WANDER and a["p"] < 0.01,
          "the same with each member drifting 5 px on a smooth path of its own: several, and they wander", a["finding"][:120])
    a, b = read("formation")
    check(a["outcome"] == g.ONE_BODY and b["outcome"] == g.KEEP and len(b["pairs"]) == 15 and b["scaled"],
          "a formation of six that keeps its places under a shift, a roll and a zoom: one rigid body, places kept",
          b["finding"][:110])
    a, b = read("formation", members=3)
    check(a["outcome"] == g.CANNOT and "fewer than four" in a["finding"] and b["outcome"] == g.KEEP,
          "three members: the places are read, one rigid body or several cannot be asked", a["finding"][:80])
    a, b = read("formation", members=4)
    a2, _ = read("formation", members=4, drift=5.0)
    check(a["outcome"] == g.ONE_BODY and a["rank"] == 2 and a2["outcome"] == g.CANNOT and "four points cannot tell" in a2["finding"],
          "four members: a flat body is told, and four that are not one flat body may be one solid body turning", a2["finding"][:110])
    a, b = read("formation", frames=40)
    check(a["outcome"] == b["outcome"] == g.CANNOT and "under the 60" in a["finding"] and "under the 60" in b["finding"],
          "40 frames together: neither reading is made", b["finding"])
    _, b = read("formation", members=2)
    _, b2 = read("formation", members=2, drift=5.0)
    check(b["outcome"] == g.KEEP and not b["scaled"] and b2["outcome"] == g.WANDER and "zoom of the camera" in b2["finding"],
          "two members: their one separation is read as it is, and the words say a zoom would change it too", b2["finding"][:120])
    ids, fr, x, y = _drawn_group(rng, "formation", members=2)
    x[:, 1] += 5.0 * np.sin(2 * np.pi * np.arange(150) / 50.0)
    b = g.places(ids, fr, x, y)
    q = b["pairs"][0]
    check(b["outcome"] == g.CANNOT and q["large"] and not (q["keeps_going"] and not q["returns"]),
          "a separation that swings 5 px to and fro three times is neither kept nor wandering: cannot say", b["finding"][:110])
    x[:, 1] = x[:, 0] + 0.8 + rng.normal(0, 0.1, 150)
    y[:, 1] = y[:, 0] + rng.normal(0, 0.1, 150)
    b = g.places(ids, fr, x, y)
    check(b["outcome"] == g.CANNOT and "closer together" in b["finding"],
          "two members 0.8 px apart, closer than the detector's own errors can move them: cannot say", b["finding"][:110])
    masks = dict(blocks=np.zeros((480, 640), bool), graphics=np.zeros((480, 640), bool), colour=True)
    got = {}
    for kind in ("rigid", "shuffle", "one"):
        clip = _Flock(kind)
        got[kind] = g.measure(clip, {n: clip.centre(n) for n in range(1, 91)}, masks, out=None, say=lambda *a: None)
    r, s, o = (got[k].fields for k in ("rigid", "shuffle", "one"))
    check(r["rigid"] is True and r["places"]["outcome"] == g.KEEP and r["one_body"]["outcome"] == g.ONE_BODY,
          "the stage, on six drawn points that keep their places under a slow zoom: rigid as before, and both readings beside it",
          r["places"]["finding"][:100])
    check(s["rigid"] is False and s["places"]["outcome"] != g.KEEP and any(q["large"] for q in s["places"]["pairs"]),
          "on six that drift 8 px about their places: shuffling as before, and their places are not said to be kept",
          s["places"]["finding"][:100])
    check("one_body" not in o and "places" not in o and "do the members keep their places" in got["rigid"].result
          and "one rigid body or several" in got["rigid"].result, "one point has neither reading; a group's report has a line for each")
    def first(want, **k):                     # the first of twelve drawn groups whose places wander (a turning body's do
        for seed in range(605, 617):          # for about four in ten)
            t = g.readings(_as_tracks(*_drawn_group(np.random.default_rng(seed), **k)))
            if t["places"]["outcome"] == g.WANDER and t["one_body"]["outcome"] == want:
                return t
    turning, three = first(g.ONE_BODY, kind="body"), first(g.CANNOT, kind="formation", members=3, drift=5.0)
    check(turning is not None and three is not None
          and turning["places"]["one_body_not_ruled_out"] and "move as one would" in turning["places"]["finding"]
          and three["places"]["one_body_not_ruled_out"] and "fewer than five members cannot tell" in three["places"]["finding"]
          and not r["places"]["one_body_not_ruled_out"],
          "a wander that one rigid body turning would make is said so: with the body's own reading, or with too few members to have one",
          (turning or three or {"places": {"finding": "none of twelve drawn groups wandered"}})["places"]["finding"][-90:])
    lines = g.said(r)
    check(sum("one rigid body or several: " in ln or "do the members keep their places: " in ln for ln in lines) == 2,
          "and `mcdonald groups` prints both", lines[-1][:90])


def test_with_coloured_jitter_or_held_pictures_a_rigid_group_is_not_called_several():
    """B23's trap, and the drone show's. Second differences a frame apart read a jitter with memory low (0.3 px at a
    lag-1 correlation of 0.6 reads about 0.2) and a camera that repeats its pictures far lower, so a line drawn from
    that reading calls rigid groups "several". Here: 40 drawn rigid groups of each kind, six members, 150 frames, read
    by both readings (199 draws each, for time); and 40 whose members each drift 4 px on a smooth path of their own, for
    power. The rates stated are section 60's, measured on thousands of groups (session 23's jobs)."""
    print("\ngroups: coloured jitter and held pictures do not make a rigid group several")
    from mcdonald import groups as g
    rng = np.random.default_rng(603)

    def tally(n=40, **k):
        out = {}
        for i in range(n):
            ids, fr, x, y = _drawn_group(rng, "body" if i % 2 else "formation", **k)
            a = g.one_body(ids, fr, x, y, draws=199)["outcome"]
            b = g.places(ids, fr, x, y, draws=199)["outcome"]
            out[a] = out.get(a, 0) + 1
            out[b] = out.get(b, 0) + 1 if i % 2 == 0 else out.get(b, 0)        # a turning body's separations do change
        return out
    for name, k in (("white jitter", {}), ("jitter with a lag-1 correlation of 0.6", dict(colour=0.6)),
                    ("pictures held for two or three frames", dict(held=True))):
        t = tally(**k)
        traffic.rate(check, f"rigid groups with {name}: called several, or wandering, about one time in a hundred at most",
                     t.get(g.SEVERAL, 0) + t.get(g.WANDER, 0), 60, 0.01, f"{t}")
    t = tally(drift=4.0)
    traffic.rate(check, "members that each drift 4 px on a smooth path of their own, 150 frames: several, and wandering "
                        "(missed 5 % of the time stated)", 60 - t.get(g.SEVERAL, 0) - t.get(g.WANDER, 0), 60, 0.05, f"{t}")


def test_zoom_roll_and_shift_of_the_picture_change_no_reading_of_a_group():
    """The camera's own motion, roll and zoom move every member together, so neither reading may change under a
    similarity of the picture applied frame by frame. Drawn: a formation that keeps its places and one whose members
    drift on their own, each read as measured and again with every frame's positions shifted (a pan of 5 px a frame and a shake of
    3 px), rolled (up to 30 degrees) and, last, zoomed (by a half over the track)."""
    print("\ngroups: a shift, a roll and a zoom of the picture change no reading")
    from mcdonald import groups as g
    rng = np.random.default_rng(604)
    for name, walk in (("a formation that keeps its places", 0.0), ("members that drift on their own", 5.0)):
        ids, fr, x, y = _drawn_group(rng, "formation", drift=walk)
        F = len(fr)
        u = np.linspace(0, 1, F)[:, None]
        A = np.radians(30.0) * np.sin(2 * np.pi * u * 1.3)
        dx, dy = 5.0 * np.arange(F)[:, None] + rng.normal(0, 3, (F, 1)), -2.0 * np.arange(F)[:, None] + rng.normal(0, 3, (F, 1))
        x1, y1 = np.cos(A) * x - np.sin(A) * y + dx, np.sin(A) * x + np.cos(A) * y + dy
        z = 1 + 0.5 * u
        a0, b0 = g.one_body(ids, fr, x, y), g.places(ids, fr, x, y)
        a1, b1 = g.one_body(ids, fr, x1, y1), g.places(ids, fr, x1, y1)
        a2, b2 = g.one_body(ids, fr, z * x1, z * y1), g.places(ids, fr, z * x1, z * y1)
        same = all(abs(p[k] - q[k]) <= 1e-6 * max(abs(p[k]), 1e-9) for p, q in zip(b0["pairs"], b1["pairs"])
                   for k in ("wander_px", "jitter_px", "ratio", "kpss", "p", "adf"))
        check(same and b0["outcome"] == b1["outcome"] and a0["outcome"] == a1["outcome"]
              and abs(a0["off_rank_px"] - a1["off_rank_px"]) < 1e-6,
              f"{name}, shifted and rolled frame by frame: every separation's numbers the same, and what is left off the rank",
              f"{b0['outcome']}, {a0['outcome']}; off the rank {a0['off_rank_px']:.4f} and {a1['off_rank_px']:.4f} px")
        scale = float(np.mean([q2["wander_px"] / q0["wander_px"] for q0, q2 in zip(b0["pairs"], b2["pairs"])]))
        same = all(abs(p[k] - q[k]) <= 1e-6 * max(abs(p[k]), 1e-9) for p, q in zip(b0["pairs"], b2["pairs"])
                   for k in ("ratio", "kpss", "p", "adf"))
        check(same and b0["outcome"] == b2["outcome"] == (g.WANDER if walk else g.KEEP) and a0["outcome"] == a2["outcome"]
              and 1.2 < scale < 1.3,
              f"{name}, zoomed by a half as well: the same ratios, tests and answers; the pixels are quoted at the group's mean size",
              f"the wanders quoted {scale:.3f} times larger; {a2['outcome']}")


def test_a_wingbeat_is_found_in_a_window_and_named_by_its_fundamental():
    """Flyer 5 (Jacob, 2026-09-29; the Galileo paper's 3.90 / 7.80 Hz): one spectrum over the whole track,
    a faint approach and then bright flapping at a changing rate, peaked at 5.11 Hz between the two. The
    beat is looked for in 2-s windows along the track too, the clearest that passes gives the frequency
    where it is clearer than the whole, and a peak with another at half its frequency is the double of
    the beat: the fundamental is reported, its double named."""
    print("\nflicker: a wingbeat, in a window, by its fundamental")
    from mcdonald import flicker
    clip = _Flyer()
    f = flicker.measure(clip, {"object": {n: clip.at(0, n) for n in range(1, clip.n1 + 1)}}, say=lambda *a: None).fields
    b = (f.get("beat") or {}).get("object")
    whole = f["curves"]["object"]
    check(f["beats"] is True and b is not None and abs(b["hz"] - 3.9) <= 0.25 and b["double_hz"] is not None and abs(b["double_hz"] - 7.8) <= 0.5,
          "reported: the wingbeat 3.9 Hz and its double 7.8, though the double is the stronger peak",
          f"{b['hz']:.2f} Hz, double {b['double_hz']}; the whole track's strongest {whole['hz']:.2f} Hz" if b else str(f.get("finding")))
    check(b is not None and b["source"] != "the whole track" and b["first"] >= 90 and b["windows_passing"] >= 3,
          "from a window over the bright, steady flapping, not the whole track", f"frames {b['first']}-{b['last']}, {b['source']}" if b else "")
    check("its double" in (f.get("finding") or "") and f"frames {b['first']}" in f.get("finding", ""), "and the finding says so", (f.get("finding") or "")[:110])
    one = _Beating([(8.0, 0.2, 0)])
    g = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=lambda *a: None).fields
    check(g["beat"]["member 0"]["double_hz"] is None and abs(g["beat"]["member 0"]["hz"] - 8.0) < 0.3 and g["beat"]["member 0"]["source"] == "the whole track",
          "a steady 8-Hz beat over the whole track is still reported from the whole track, with no double named", str(g["beat"]["member 0"])[:100])


class _FoldedDouble(_Beating):
    """A bird drawn as PR089's C was measured in a 6-px disc (2026-10-25): a point beating at 10.5 Hz whose double,
    at 21 Hz, is past the frame rate's half and so appears folded, at fps - 21 = 8.97 Hz -- and is the stronger."""
    n0, n1 = 1, 240

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + np.random.default_rng(n).normal(0, 2, (self.H, self.W))
            yy, xx = np.mgrid[-7:8, -7:8]
            x, y = self.at(0, n)
            xi, yi = int(round(x)), int(round(y))
            p = 2 * np.pi * 10.5 * n / self.fps
            a = 120 * (1 + 0.06 * np.sin(p) + 0.12 * np.sin(2 * p + 0.4))
            g[yi - 7:yi + 8, xi - 7:xi + 8] += a * np.exp(-((xx - (x - xi)) ** 2 + (yy - (y - yi)) ** 2) / 2.0)
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


def test_a_beat_whose_double_folds_is_named_by_its_fundamental():
    """PR089's bird C (2026-10-25): in a 6-px disc its 10.50-Hz beat's double, folded through 30 frames a second to
    30 - 21.0 = 9.0 Hz, stood taller than the beat, and the stage named 8.99 Hz -- a frequency the bird does not beat
    at. A strongest f with a peak of its own at (fps - f)/2 is that beat's folded double: the fundamental is reported,
    its double named as folded. A beat with nothing at (fps - f)/2 keeps its own frequency."""
    print("\nflicker: a beat whose double folds through the frame rate, by its fundamental")
    from mcdonald import flicker
    clip = _FoldedDouble([(0, 0, 0)])
    f = flicker.measure(clip, {"object": {n: clip.at(0, n) for n in range(1, clip.n1 + 1)}}, say=lambda *a: None).fields
    b = (f.get("beat") or {}).get("object")
    whole = f["curves"]["object"]
    folded = clip.fps - 21.0
    check(abs(whole["hz"] - folded) <= 0.2, "the strongest peak is the folded double", f"{whole['hz']:.2f} Hz against {folded:.2f}")
    check(f["beats"] is True and b is not None and abs(b["hz"] - 10.5) <= 0.15 and b["double_hz"] is not None
          and abs(b["double_hz"] - folded) <= 0.3,
          "reported: the beat 10.5 Hz and its folded double", f"{b['hz']:.2f} Hz, double {b['double_hz']}" if b else str(f.get("finding")))
    check("folded through the frame rate" in (f.get("finding") or ""), "and the finding says the double is folded", (f.get("finding") or "")[:140])
    one = _Beating([(9.0, 0.2, 0)])
    g = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=lambda *a: None).fields
    check(abs(g["beat"]["member 0"]["hz"] - 9.0) < 0.3 and g["beat"]["member 0"]["double_hz"] is None,
          "a plain 9-Hz beat keeps its own frequency", str(g["beat"]["member 0"])[:100])
    t = np.arange(600) / 30.0
    y = 1000 * (1 + 0.02 * np.sin(2 * np.pi * 10.5 * t) + 0.03 * np.cos(2 * np.pi * 21 * t)) + np.random.default_rng(1).normal(0, 3, 600)
    h = flicker.harmonics(y, 30.0, drift_too=True, top_hz=10.0)[:2]
    check(abs(h[0] - 9.0) < 0.1 and h[1] is None, "a fundamental above the band's top is not offered", str(h))
    check(abs(flicker.half_err(10.5, 9.0, 0.02) - 0.01) < 1e-12 and flicker.half_err(9.0, 9.0, 0.02) == 0.02,
          "the folded fundamental's error is half the strongest's", "")


def test_a_beat_is_the_objects_only_past_the_traps_that_fake_one():
    """PR135's agent found each of its points flickering 7-8 Hz, and the two traps that fake a
    flicker: a small aperture on a point moving a fraction of a pixel a frame (constant dots
    "beat" 3-6 Hz), and the codec's rhythm, which beats every member alike. `flicker` builds
    both in, holds every beat against apertures of background beside it, and where there are
    members asks whether they beat as one."""
    print("\nflicker: a beat of its own, or a trap")
    from mcdonald import flicker
    tracks = lambda c, k: {f"member {j}": {n: c.at(j, n) for n in range(1, 151)} for j in range(k)}
    say = lambda *a: None
    one = _Beating([(8.0, 0.2, 0)])
    f = flicker.measure(one, tracks(one, 1), say=say).fields
    p = f["curves"]["member 0"]
    check(f["beats"] is True and abs(p["hz"] - 8.0) <= p["resolution_hz"] and abs(p["amplitude"] - 0.2) < 0.04,
          "a point beating 8 Hz by 20 %, moving a fraction of a pixel a frame: 8 Hz, 20 %, its own",
          f"{p['hz']:.2f} Hz, {p['amplitude']:.1%}; background {f['noise_floor']:.1%}")
    still = _Beating([(0, 0, 0)])
    f = flicker.measure(still, tracks(still, 1), say=say).fields
    check(f["beats"] is False, "a constant point moving 0.37 px a frame: no beat -- the aperture's sub-pixel weights "
          "leave nothing of the pixel phase", f["finding"][:80])
    small = [flicker.brightness(still.rgb(n).mean(2), round(still.at(0, n)[0]), round(still.at(0, n)[1]), r=1.5)
             for n in range(1, 151)]
    q = flicker.peak(small, still.fps)
    phase_hz = still.fps * 0.37                                   # the fraction of a pixel it moves, turning over
    big = [flicker.brightness(still.rgb(n).mean(2), *still.at(0, n)) for n in range(1, 151)]
    fr, F, _, wsum, _ = flicker.spectrum(big, still.fps)
    at = float(2 * np.abs(F[np.argmin(np.abs(fr - q["hz"]))]) / wsum)
    check(abs(q["hz"] - phase_hz) <= q["resolution_hz"] and at < q["amplitude"] / 3,
          "which a small aperture on the rounded position does not: it beats at the pixel phase, 30 x 0.37 = 11.1 Hz, "
          "where the sub-pixel aperture has a third of it or less", f"{q['hz']:.2f} Hz, {q['amplitude']:.1%} against {at:.1%}")
    both = _Beating([(8.0, 0.2, 0), (8.0, 0.2, 0)])
    f = flicker.measure(both, tracks(both, 2), say=say).fields
    check(f["beats"] is None and "as one" in f["finding"], "two members beating at one frequency, in step: what a rhythm "
          "of the video would do, so it is not called theirs", f["finding"][:80])
    two = _Beating([(8.0, 0.2, 0), (6.0, 0.2, 90)])
    f = flicker.measure(two, tracks(two, 2), say=say).fields
    check(f["beats"] is True and f["pairs"][0]["independent"], "two at 8 and 6 Hz over the same frames: theirs",
          f"{f['pairs'][0]['hz'][0]:.2f} and {f['pairs'][0]['hz'][1]:.2f} Hz")
    # members that come and go (PR135's flock, 2026-10-08): the second is seen from frame 61 only, and they share
    # 90 frames; before, the stage took the frames all members share, and with a member seen late that was none
    late = {"member 0": {n: two.at(0, n) for n in range(1, 151)}, "member 1": {n: two.at(1, n) for n in range(61, 151)}}
    f = flicker.measure(two, late, say=say).fields
    b0, b1 = f["beat"].get("member 0"), f["beat"].get("member 1")
    check(f["beats"] is True and b0 and b1 and abs(b0["hz"] - 8.0) < 0.3 and abs(b1["hz"] - 6.0) < 0.3
          and (b1["first"], b1["last"]) == (61, 150) and f["pairs"][0]["frames"] == [61, 150] and f["pairs"][0]["independent"],
          "a member seen late is measured over its own frames, and the pair over the frames both have: theirs",
          f"{b0 and b0['hz']:.2f} over {b0 and (b0['first'], b0['last'])}, {b1 and b1['hz']:.2f} over {b1 and (b1['first'], b1['last'])}; "
          f"pair {f['pairs'][0].get('frames') if f['pairs'] else None}; {f.get('finding')}")
    apart = {"member 0": {n: two.at(0, n) for n in range(1, 81)}, "member 1": {n: two.at(1, n) for n in range(91, 151)}}
    f = flicker.measure(two, apart, say=say).fields
    check(f["beats"] is None and "no two members share" in (f.get("finding") or "") and f["beat"].get("member 0") and not f["pairs"],
          "members that never share the frames a beat needs are each measured, and nothing is said of their beating as one",
          (f.get("finding") or "")[:90])


def test_a_members_call_does_not_hang_on_when_its_fellows_start():
    """Exercise 4's bisect (2026-10-30): one set of background apertures went with the member seen longest, and every
    member's test was read against it. PR135's object 4 kept its bird while a fellow was followed from frame 1240, and
    lost it when a link's tail started that fellow at 1259: the apertures moved to its own side, where the floor is 1.7
    times as high, and its own curve had not changed. Each member now has apertures of its own, read over its own frames
    and in its own brightness; a member's whole track and windows are held to those alone, whoever is seen longest."""
    print("\nflicker: a member's own apertures, whoever is seen longest")
    from mcdonald import flicker
    say = lambda *a: None
    two = _Beating([(8.0, 0.2, 0), (6.0, 0.2, 90)])
    both = {"member 0": {n: two.at(0, n) for n in range(1, 121)}, "member 1": {n: two.at(1, n) for n in range(1, 151)}}
    f = flicker.measure(two, both, say=say).fields
    late = {"member 0": both["member 0"], "member 1": {n: two.at(1, n) for n in range(61, 151)}}
    g = flicker.measure(two, late, say=say).fields                # member 0 is now seen longest, and the set about it is its own side
    a, b = f["curves"]["member 0"], g["curves"]["member 0"]
    check(sorted(f["background_of"]) == ["member 0", "member 1"] and sorted(f["floors"]) == ["member 0", "member 1"]
          and abs(f["floors"]["member 0"] - g["floors"]["member 0"]) < 1e-12 and a == b
          and f["beat"]["member 0"]["whole_passes"] == g["beat"]["member 0"]["whole_passes"]
          and [w["passes"] for w in f["windows"]["member 0"]] == [w["passes"] for w in g["windows"]["member 0"]],
          "member 0's floor, curve, whole track and windows are the same whichever member is seen longest",
          f"floors {f['floors']['member 0']:.4f} and {g['floors']['member 0']:.4f}; windows {len(f['windows']['member 0'])}, {len(g['windows']['member 0'])}")
    one = flicker.measure(two, {"member 0": both["member 0"]}, say=say).fields
    check("background_of" not in one and "floors" not in one and not [c for c in one["curves"] if c.startswith("background of ")],
          "a lone object has the one set, as it always had", str(sorted(one["curves"]))[:100])
    # the curves alone (`judge`): the set beside the member seen longest shakes, the set beside the other does not
    fps, n = 30.0, 240
    t = np.arange(n) / fps
    rng = np.random.default_rng(7)
    raw = {"member 0": list(1000 * (1 + 0.08 * np.sin(2 * np.pi * 7.0 * t)) + rng.normal(0, 4, n)),
           "member 1": list(3000 * (1 + 0.3 * np.sin(2 * np.pi * 5.0 * t + 1)) + rng.normal(0, 4, n))}
    for dx, dy in flicker.BACKGROUND:
        raw[f"background {dx:+d},{dy:+d}"] = list(rng.normal(0, 120, n))
    def judged(own):
        r = {k: list(v) for k, v in raw.items()}
        if own:
            for dx, dy in flicker.BACKGROUND:
                r[f"background of member 0 {dx:+d},{dy:+d}"] = list(rng.normal(0, 5, n))
                r[f"background of member 1 {dx:+d},{dy:+d}"] = list(rng.normal(0, 120, n))
        fields = dict(frames=n, first=1, last=n, codec=None, aperture_px=4.0, tracks=["member 0", "member 1"],
                      spans={"member 0": (1, n), "member 1": (1, n)})
        return flicker.judge(r, list(range(1, n + 1)), fps, [], fields, "member 1", say=say).fields
    f0, f1 = judged(False), judged(True)
    check(f0["beat"]["member 0"]["whole_passes"] is False and f1["beat"]["member 0"]["whole_passes"] is True
          and f1["floors"]["member 0"] < f0["noise_floor"] / 3 and f1["beats"] is True,
          "a member beside quiet sky is not held to the shaking apertures of the member seen longest",
          f"{f0['beat']['member 0']['whole_passes']} -> {f1['beat']['member 0']['whole_passes']}, floor {f0['noise_floor']:.3f} -> {f1['floors']['member 0']:.3f}")


class _Shown(_Beating):
    """One point drawn as _Beating draws them, at `level[n]` of its usual brightness on frame n: to plant what is
    not a beat -- a point lost against what is behind it, or one whose brightness only wanders. `width` is its
    sigma in pixels: a wider point carries more light against the ring's median, which moves by whole grey
    levels (one level over the aperture is 50 against a 1-px point's 750 -- the background's floor)."""

    def __init__(self, level, v=(0.37, 0.21), width=1.0):
        super().__init__([(0, 0, 0)], v)
        self.level, self.width = level, width

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + np.random.default_rng(n).normal(0, 2, (self.H, self.W))
            yy, xx = np.mgrid[-7:8, -7:8]
            x, y = self.at(0, n)
            xi, yi = int(round(x)), int(round(y))
            g[yi - 7:yi + 8, xi - 7:xi + 8] += 120 * self.level[n] * np.exp(-((xx - (x - xi)) ** 2 + (yy - (y - yi)) ** 2)
                                                                           / (2.0 * self.width ** 2))
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


class _Disc(_Beating):
    """One disc 30 px across (soft-edged) on the same grainy background, drifting 0.3 px a frame, its brightness
    beating at `hz` by `share` (0: constant) -- a thing wider than the point-sized aperture."""

    def __init__(self, hz=0.0, share=0.0, radius=15.0):
        super().__init__([(hz, share, 0)], v=(0.3, 0.2))
        self.radius = radius

    def at(self, j, n):
        return 200.0 + self.v[0] * n, 150.0 + self.v[1] * n

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + np.random.default_rng(n).normal(0, 2, (self.H, self.W))
            x, y = self.at(0, n)
            yy, xx = np.mgrid[0:self.H, 0:self.W]
            hz, share, _ = self.beats[0]
            a = 90 * (1 + share * np.sin(2 * np.pi * hz * n / self.fps))
            g += a / (1 + np.exp((np.hypot(xx - x, yy - y) - self.radius) / 1.2))
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


def test_the_continuum_null_finds_a_line_and_lets_red_noise_be():
    """The paper's continuum null (2026-10-16, ROADMAP.md 0.3; the bird sweep's beat_stability.py): a peak against a
    power law fitted to its own spectrum, held against noise curves of that continuum read at their strongest anywhere
    in the band. A 6-Hz line in red noise stands far over it; red noise with no line passes about once in a hundred,
    as a null at 0.01 should; and the stage reports it for every track over the stretch its beat is from. The curves go
    through `deviation` first, as every curve the stage hands the null has (since 2026-11-02 the noise curves do too, and
    each is fitted with its own peak left out: with the null true the 1 % had run at about 5 %, docs/method.md §39)."""
    print("\nflicker: the paper's continuum null")
    from mcdonald import flicker
    fps, n = 30.0, 300
    t = np.arange(n) / fps

    def red(seed, beat=0.0):
        rng = np.random.default_rng(seed)
        f = np.fft.rfftfreq(n, 1 / fps)
        Z = (rng.normal(size=len(f)) + 1j * rng.normal(size=len(f))) / np.maximum(f, f[1]) ** 0.8
        y = np.fft.irfft(Z, n)
        return flicker.deviation(1.0 + 0.05 * y / y.std() + beat * np.sin(2 * np.pi * 6.0 * t), fps)
    line = flicker.continuum(red(1, beat=0.03), fps, top=12.0)
    check(abs(line["hz"] - 6.0) < 0.15 and line["p"] < 0.01 and line["ratio"] > line["needed99"],
          "a 6-Hz line at 3 % in red noise of 5 %: found, standing over the 99 % level", f"{line['hz']:.2f} Hz {line['ratio']:.1f} vs {line['needed99']:.1f}, p {line['p']:.3f}")
    alarms = [s for s in range(40) if flicker.continuum(red(100 + s), fps, top=12.0, runs=500)["p"] < flicker.CONTINUUM_P]
    traffic.rate(check, "red noise with no line, through the running mean: about one curve in a hundred under 0.01", len(alarms), 40,
                 flicker.CONTINUUM_P, f"{len(alarms)} of 40: {alarms} (at most 3 before E20)")
    one = _Beating([(8.0, 0.2, 0)])
    track = {k: one.at(0, k) for k in range(1, 151)}
    f = flicker.measure(one, {"object": track}, say=lambda *a: None).fields
    c = (f.get("continuum") or {}).get("object") or {}
    check(c.get("p") is not None and c["p"] < 0.01 and abs(c["hz"] - 8.0) < 0.3 and c.get("frames"),
          "and the stage reports it for a planted 8-Hz beat, with the frames it read", str({k: c.get(k) for k in ("hz", "ratio", "p", "frames")}))


def test_the_encoding_control_tells_a_beat_from_the_encoders_rhythm():
    """The paper's encoding control (2026-10-16, ROADMAP.md 0.3; `planted`): constant dots like the object, planted in
    the clip's own frames and grain and encoded like it -- its GOP, its B frames, its bit rate -- then measured as the
    object is. A beat as strong as PR135's points' (20 %) is far over what the encoder makes at its own rhythm, 7.49 Hz
    with a P frame every fourth: cleared. One at the encoder's own level is not. Without libx264 it says so and decides
    nothing. A drawn clip, encoded here: no video data."""
    print("\nflicker: the planted-dot encoding control")
    import shutil
    import subprocess
    import tempfile
    from mcdonald import flicker, planted, forensics as vf
    if not planted.has_x264():
        print("  SKIP  this ffmpeg has no libx264")
        return
    W, H, n_fr, fps = 480, 320, 170, "30000/1001"
    rng = np.random.default_rng(7)
    yy, xx = np.mgrid[0:H, 0:W]
    pos = {n: (120.0 + 0.6 * n, 140.0 + 0.25 * n) for n in range(1, n_fr + 1)}
    with tempfile.TemporaryDirectory(prefix="mcdonald-planted-test-") as td:
        td = Path(td)
        video = td / "drawn.mp4"
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-framerate", fps,
               "-i", "-", "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-g", "60", "-bf", "3", "-b_strategy", "0",
               "-x264-params", "b-adapt=0:scenecut=0", "-b:v", "1500k", str(video)]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        base = 70 + 6 * np.sin(xx / 37.0) * np.cos(yy / 53.0)
        for n in range(1, n_fr + 1):
            x, y = pos[n]
            img = base + rng.normal(0, 2.0, (H, W)) + 110 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.3 ** 2))
            pr.stdin.write(np.clip(np.round(img), 0, 255).astype(np.uint8).tobytes())
        pr.stdin.close()
        pr.wait()
        clip = vf.Clip(video, td / "frames", 1, n_fr)
        D = planted.dots(clip, pos, dark=False, ap=flicker.sized(None))
        check(not D.get("skipped") and len(D["before"]) >= 4 and all(len(a) == planted.N for a in D["after"]),
              "dots planted on clean paths, encoded like the clip and measured before and after", D.get("skipped") or f"{len(D['before'])} dots")
        again = planted.dots(clip, pos, dark=False, ap=flicker.sized(None))
        check(again.get("after") == D.get("after") and again.get("before") == D.get("before"),
              "planted and encoded twice, the dots measure the same to the last digit: one answer, run after run")
        e = planted.at_beat(D, 7.49, 0.20, clip.fps)
        check(e.get("clears") is True and e["ratio"] >= planted.ABOVE and e["clean"] >= 3,
              "a 20 % beat at the encoder's own 7.49 Hz is many times what the encoder makes there: cleared",
              f"dots {e.get('at_beat_max', 0):.2%} at the beat, ratio {e.get('ratio', 0):.0f}, line {e.get('line_at_beat')}")
        fps_ = clip.fps
        t_ = np.arange(planted.N) / fps_
        g = np.random.default_rng(3)
        noisy = [list(1000 * (1 + 0.004 * g.normal(size=planted.N))) for _ in range(4)]
        lined = [list(1000 * (1 + 0.004 * g.normal(size=planted.N) + 0.03 * np.sin(2 * np.pi * 7.49 * t_ + j))) for j in range(4)]
        quiet = planted.at_beat(dict(before=noisy, after=noisy), 7.49, 0.002, fps_)
        loud = planted.at_beat(dict(before=noisy, after=lined), 7.49, 0.04, fps_)
        strong = planted.at_beat(dict(before=noisy, after=lined), 7.49, 0.20, fps_)
        check(quiet.get("line_at_beat") is False and quiet.get("clears") is True,
              "dots with no line at the beat: the encoder makes no rhythm there, however weak the beat (the null judges that)",
              f"ratio {quiet.get('ratio', 0):.2f}")
        check(loud.get("line_at_beat") is True and loud.get("clears") is False and strong.get("clears") is True,
              "dots with the encoder's line at the beat: a beat under three times it is the encoder's, one far over it is not",
              f"line {loud.get('at_beat_max', 0):.1%}; ratios {loud.get('ratio', 0):.1f}, {strong.get('ratio', 0):.1f}")
        real = planted.has_x264
        planted.has_x264 = lambda: False
        try:
            gone = planted.dots(clip, pos, ap=flicker.sized(None))
        finally:
            planted.has_x264 = real
        check("libx264" in (gone.get("skipped") or "") and planted.at_beat(gone, 7.49, 0.2, clip.fps).get("skipped"),
              "without libx264 the control says so and decides nothing", gone.get("skipped"))


class _Pair(_Beating):
    """Two of _Beating's points 25 px apart along x, both beating 8 Hz, out of step: A's background aperture at +25,+0
    lies on B -- PR135's six measured one by one, whose neighbours beat at their rates."""

    def at(self, j, n):
        return 150.0 + 25.0 * j + self.v[0] * n, 150.0 + self.v[1] * n


def test_the_background_keeps_clear_of_other_tracked_things():
    """`--avoid` (2026-10-16, ROADMAP.md 0.3): measured alone, a point whose neighbour sits where a background aperture
    goes has its beat 'shared by the background' -- the neighbour's. Told where the neighbour is, the stage moves its
    background apertures clear of it, says so, and the beat is the point's own. Not told, nothing changes: an object
    measured in a queue still gives what it gives alone."""
    print("\nflicker: background apertures clear of the other tracked things")
    from mcdonald import flicker
    pair = _Pair([(8.0, 0.2, 0), (8.0, 0.2, 120)])
    A = {k: pair.at(0, k) for k in range(1, 151)}
    B = {k: pair.at(1, k) for k in range(1, 151)}
    alone = flicker.measure(pair, {"object": A}, say=lambda *a: None)
    check(alone.fields["beats"] is None and "background beside it beats at the same frequency" in str(alone.no_power),
          "measured alone, A's beat is called the background's: an aperture lies on B", str(alone.no_power)[:120])
    told = flicker.measure(pair, {"object": A}, say=lambda *a: None, avoid={"B": B})
    f = told.fields
    clear = all(np.hypot(dx - 25.0, dy) > 2 * flicker.RING[1] + flicker.AVOID_MARGIN for dx, dy in f.get("background_offsets") or [])
    check(f["beats"] is True and abs(f["beat"]["object"]["hz"] - 8.0) < 0.3 and clear and len(f["background_offsets"]) == 4
          and any("moved clear" in n for n in told.notes),
          "told where B is, the four background apertures keep clear of it, and the beat is A's own",
          f"{f.get('background_offsets')}; {(f.get('finding') or str(told.no_power))[:80]}")
    import tempfile
    with tempfile.TemporaryDirectory(prefix="mcdonald-avoid-test-") as td:
        for k in (2, 3):
            (Path(td) / f"object-{k}").mkdir()
            (Path(td) / f"object-{k}" / "x_track.csv").write_text("frame,x_px,y_px\n" + "".join(f"{n},{B[n][0]:.2f},{B[n][1]:.2f}\n" for n in B),
                                                                  encoding="utf-8")
        named = flicker.read_avoid(f"{td}/object-2/x_track.csv,{td}/object-3/x_track.csv")
    check(sorted(named) == ["object-2/x_track", "object-3/x_track"], "tracks of one name in folders of their own are each kept, "
          "named by folder and file", str(sorted(named)))
    far = {k: (B[k][0] + 200, B[k][1]) for k in B}
    same = flicker.measure(pair, {"object": A}, say=lambda *a: None, avoid={"far": far}).fields
    check(same.get("background_offsets") == [[0.0, 25.0], [25.0, 0.0], [0.0, -25.0], [-25.0, 0.0]] and same["beats"] is None,
          "a thing far away leaves them where they were", str(same.get("background_offsets")))


class _Edgeward(_Beating):
    """One of _Beating's points running for the frame's right edge: the background aperture 25 px to its right leaves the
    frame on frame 129, while the point's own ring stays in -- PR141's infrared half."""

    def at(self, j, n):
        return 300.0 + 0.5 * n, 150.0 + 0.1 * n


def test_the_paper_rule_reads_the_background_over_its_own_stretch():
    """Under the paper's rule (2026-10-16) a background aperture that leaves the frame before the object does is read over
    its own stretch for the background at the beat, as the shared test reads it -- it had come out as nothing, and the
    beat was refused (PR141's infrared half). And a whole track that passes is what is reported, as the paper read
    whole tracks."""
    print("\nflicker: the paper's rule -- the background over its own stretch, the whole track reported")
    from mcdonald import flicker
    edge = _Edgeward([(8.0, 0.2, 0)])
    track = {k: edge.at(0, k) for k in range(1, 151)}
    f = flicker.measure(edge, {"object": track}, say=lambda *a: None, rule="paper").fields
    cur = f["curves"]["object"]
    right = f.get("curves", {}).get("background +25,+0")
    check(f.get("rule") == "paper" and np.isfinite(cur.get("background_at_beat", np.nan)) and f["beats"] is True
          and abs(f["beat"]["object"]["hz"] - 8.0) < 0.3,
          "the point beats at 8 Hz by the paper's rule, the background at its beat read where each aperture was in the frame",
          f"background at the beat {cur.get('background_at_beat')}; {(f.get('finding') or '')[:70]}")
    check(f["beat"]["object"]["source"] == "the whole track", "and the whole track is what is reported", f["beat"]["object"]["source"])


def test_a_fixed_aperture_is_measured_as_given():
    """The paper's aperture (2026-10-16, ROADMAP.md 0.3): each Table 1 object was measured in a disc of its own size,
    2.5-12 px, never re-centred -- where a flock's members fly close, the aperture that follows the object takes in its
    neighbours. `--aperture R[,R1,R2[,BG]]` fixes it; without one the aperture still follows the object's size."""
    print("\nflicker: a fixed aperture, as given")
    from mcdonald import flicker
    check(flicker.fixed("8,11,16") == (8.0, (11.0, 16.0), 37, False) and flicker.fixed(4) == (4.0, (7.0, 10.0), 25, False)
          and flicker.fixed("12,16,22,45") == (12.0, (16.0, 22.0), 45, False),
          "R, R,R1,R2 and R,R1,R2,BG: a 4-px disc's ring is the paper's 7-10 px, its background apertures 25 px away",
          f"{flicker.fixed('8,11,16')} {flicker.fixed(4)}")
    refused = []
    for bad in ("8,7,16", "0", "8,11", "4,7,10,12", "eight"):
        try:
            flicker.fixed(bad)
        except ValueError:
            refused.append(bad)
    check(len(refused) == 5, "a ring inside the disc, no disc, a ring with one edge, background apertures on the ring and words "
                             "are each refused", str(refused))
    disc = _Disc(hz=6.0, share=0.2)
    track = {k: disc.at(0, k) for k in range(1, 151)}
    f0 = flicker.measure(disc, {"object": track}, say=lambda *a: None).fields
    found = flicker.measure(disc, {"object": track}, say=lambda *a: None, aperture="20,23,28")
    f1 = found.fields
    check(f0.get("recentred") == ["object"] and not f0.get("aperture_fixed"),
          "without it, the aperture follows the 30-px disc's size and is re-centred on it", str(f0.get("aperture_px")))
    check(f1.get("aperture_fixed") == {"radius_px": 20.0, "ring_px": [23.0, 28.0], "background_px": 61}
          and f1["aperture_px"]["object"] == 20.0 and f1.get("recentred") == [] and f1["background_px"] == 61,
          "with it, every aperture is the disc given, never re-centred, and the fields say so", str(f1.get("aperture_fixed")))
    check(f1["beats"] is True and abs(f1["beat"]["object"]["hz"] - 6.0) < 0.3 and any("fixed, as given" in n for n in found.notes),
          "the disc's 6-Hz beat is measured in it, and the notes say the aperture was fixed", (f1.get("finding") or "")[:100])


def test_the_aperture_follows_a_thing_wider_than_a_point():
    """The bird sweep (2026-10-10): with a fixed 4-px aperture and its ring at 7-10 px, the ring lay on objects
    15-100 px across and the stage called a thing anyone could see "lost". The extent is read off the object's
    radial profile; a point keeps the 4-px aperture; a wider thing is measured whole -- a steady disc has no beat,
    a beating one beats."""
    print("\nflicker: the aperture follows a thing wider than a point")
    from mcdonald import flicker
    say = lambda *a: None
    pt = _Beating([(8.0, 0.2, 0)])
    f = flicker.measure(pt, {"member 0": {n: pt.at(0, n) for n in range(1, 151)}}, say=say).fields
    check(f["aperture_px"]["member 0"] == flicker.APERTURE and not f["recentred"],
          "a point 2.35 px wide keeps the 4-px aperture, its ring and the background apertures as they were",
          f"extent {f['extent_px']['member 0']}, aperture {f['aperture_px']['member 0']}")
    still = _Disc()
    f = flicker.measure(still, {"object": {n: still.at(0, n) for n in range(1, 151)}}, say=say).fields
    e, a = f["extent_px"]["object"], f["aperture_px"]["object"]
    check(e is not None and 13 <= e <= 20 and a > e and f["recentred"] == ["object"],
          "a disc 15 px in radius: its extent read off its own frames, the aperture wider and re-centred",
          f"extent {e}, aperture {a}")
    check(f["beats"] is False and not f.get("lost"), "a steady disc: no frame lost and no beat -- before, its ring lay on "
          "it and it was 'lost'", str(f.get("finding"))[:90])
    beating = _Disc(6.0, 0.2)
    f = flicker.measure(beating, {"object": {n: beating.at(0, n) for n in range(1, 151)}}, say=say).fields
    b = (f.get("beat") or {}).get("object") or {}
    check(f["beats"] is True and abs(b.get("hz", 0) - 6.0) < 0.3 and 0.15 < b.get("amplitude", 0) < 0.25,
          "the same disc beating 6 Hz by 20 %: 6 Hz, 20 %, measured whole", f"{b.get('hz')} Hz, {b.get('amplitude')}")


class _Smeared(_Beating):
    """PURSUE PR089's bird C after the sensor blank, built: a faint point (2.4 px across, 12 grey levels at its peak) with
    a trail of five fading echoes behind it and a pedestal of 3 grey levels out to 18 px -- what a compressed video makes
    of a faint mover -- going round a loop at about 2.5 px a frame over a sky in column bands 96 px wide, each band
    10 grey levels or so from the next, and grain. `peak` changes its height: at 90 the frames agree on its size."""
    W, H = 640, 480

    def __init__(self, peak=12.0):
        super().__init__([], v=(0.0, 0.0))
        self.peak = peak
        self.bands = np.repeat(np.random.default_rng(7).normal(0, 10, self.W // 96 + 1), 96)[:self.W]

    def at(self, j, n):
        a = 0.025 * n
        return 320.0 + 100.0 * np.cos(a), 240.0 + 60.0 * np.sin(a)

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + self.bands[None, :] + np.random.default_rng(n).normal(0, 3, (self.H, self.W))
            x, y = self.at(0, n)
            x1, y1 = self.at(0, n + 1)
            ux, uy = (x1 - x) / np.hypot(x1 - x, y1 - y), (y1 - y) / np.hypot(x1 - x, y1 - y)
            yy, xx = np.mgrid[0:self.H, 0:self.W]
            g += 3.0 / (1 + np.exp((np.hypot(xx - x, yy - y) - 18.0) / 2.0))
            for k in range(6):
                cx, cy = x - 2.5 * k * ux, y - 2.5 * k * uy
                g += self.peak * 0.6 ** k * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * 1.0 ** 2))
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


def test_a_faint_smeared_point_is_sized_off_its_stack():
    """PR089's bird C after a sensor blank (2026-10-23): a faint dot with a trail, over a sea in column bands. The single
    frames mostly found nothing standing out of the far ring, and on the others its profile never fell before the bands
    did, so the median of the few gave a 48-px radius and a 58-px aperture to a dot 5-9 px across, and nothing could be
    measured. Where the frames do not agree the size is read off the median of the stamps along the track, turned to its
    travel and read on the half ahead of it, against the level just outside it; where they agree, nothing changes."""
    print("\nflicker: a faint smeared point is sized off its stack")
    from mcdonald import flicker
    faint = _Smeared()
    ns = list(range(1, 151))
    how = {}
    sz = flicker.sizes(faint, {"object": {n: faint.at(0, n) for n in ns}}, ns, how=how)
    rec, (e, (ap, ring, _, _)) = how["object"], sz["object"]
    check(rec["used"] == "stack" and rec.get("along") is True and (rec["median"] is None or rec["median"] >= 15),
          "the single frames do not agree on its size -- the few that give one put it at 15 px or more, the trap -- so it is "
          "read off their stack, along its travel",
          f"{rec['read']} of {rec['frames']} frames gave a size (median {rec['median']}, spread {rec['spread']})")
    check(e is not None and 2 <= e <= 9 and ap <= 11,
          "the stack's size is the dot's, not the trail's, the pedestal's or the bands': 2-9 px, an aperture of 11 px or less",
          f"extent {e}, aperture {ap:.1f}, ring {ring}")
    bright = _Smeared(peak=90.0)
    how = {}
    sz = flicker.sizes(bright, {"object": {n: bright.at(0, n) for n in ns}}, ns, how=how)
    check(how["object"]["used"] == "frames" and sz["object"][0] == how["object"]["median"],
          "the same dot 7.5 times brighter: the frames agree, and their median is the size, as before",
          f"{how['object']['read']} of {how['object']['frames']}, spread {how['object']['spread']}, extent {sz['object'][0]}")
    class _Small(_Smeared):                      # the Svanstrom set's frames are this small: no stamp fits, none is read
        W, H = 320, 200

        def at(self, j, n):
            a = 0.025 * n
            return 160.0 + 100.0 * np.cos(a), 100.0 + 60.0 * np.sin(a)
    small = _Small()
    how = {}
    sz = flicker.sizes(small, {"object": {n: small.at(0, n) for n in ns}}, ns, how=how)
    check(how["object"]["fit"] == 0 and how["object"]["used"] == "frames" and sz["object"][0] is None
          and sz["object"][1][0] == flicker.APERTURE,
          "on a frame too small for any stamp, nothing is read and the point's aperture is kept, as before",
          f"{how['object']}")
    disc = _Disc()
    greys = [np.asarray(disc.rgb(n), float)[..., 0] for n in range(1, 151, 8)]
    xy = [disc.at(0, n) for n in range(1, 151, 8)]
    e1 = [flicker.extent(g, x, y) for g, (x, y) in zip(greys, xy)]
    e2, along = flicker.stacked_extent(greys, np.array([p[0] for p in xy]), np.array([p[1] for p in xy]))
    check(e2 is not None and abs(e2 - np.median(e1)) <= 2 and not along,
          "a steady disc 15 px in radius, read off its stack: within 2 px of its frames' median, and not turned",
          f"stack {e2}, frames {np.median(e1)}")


def test_a_point_like_things_disc_is_capped_and_its_ring_is_not():
    """The aperture study (2026-10-24): for a thing under POINT_EXTENT across, the ring and the background apertures stay
    where APERTURE_OVER times its extent puts them -- clear of it -- and the disc is no wider than POINT_DISC; a point keeps
    APERTURE as it was, and a wider thing (a disc 15 px in radius, test_the_aperture_follows_a_thing_wider_than_a_point)
    is measured whole."""
    print("\nflicker: a point-like thing's disc is capped, and its ring is not")
    from mcdonald import flicker
    p4, p5, p8, p9, p10 = (flicker.sized(r) for r in (4, 5, 8, 9, 10))
    check(p4 == (flicker.APERTURE, flicker.RING, 25, False) and p5[0] == 6.0 and p5[1] == (9.0, 13.5) and p5[3],
          "a point keeps the 4-px disc, its ring and the background apertures; a thing 5 px across, 6 px, its ring at 9-13.5 "
          "and re-centred, as before", f"{p4} {p5}")
    check(p8[0] == flicker.POINT_DISC and p8[1] == (9.6 + 3.0, 9.6 + 6.0 + 0.25 * 9.6) and p8[2] == int(np.ceil(2 * p8[1][1] + 5))
          and p9[0] == flicker.POINT_DISC and not p8[3] and not p9[3],
          "a thing 8 or 9 px across: a 6-px disc on the smoothed track, not re-centred, the ring and background apertures beyond "
          "1.2 times its extent", f"{p8} {p9}")
    check(abs(p10[0] - 12.0) < 1e-9 and p10[1][0] == 15.0 and p10[3],
          "a thing 10 px across (PR41's bird), at POINT_EXTENT: the disc follows its extent, re-centred, as before", f"{p10}")


class _OffMiddle(_Beating):
    """A steady body (a Gaussian 1.5 px wide) with a small light `off` px to one side beating at 8 Hz by 60 % -- a beat that
    sits off the object's middle, as a rotor's blades or a tail rotor's would (flicker's item 14) -- or, at off 0, a point
    whose own brightness beats. Drifting 0.3 px a frame; the track follows the body."""

    def __init__(self, off=5.0):
        super().__init__([], v=(0.3, 0.2))
        self.off = off

    def at(self, j, n):
        return 200.0 + self.v[0] * n, 150.0 + self.v[1] * n

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + np.random.default_rng(n).normal(0, 2, (self.H, self.W))
            x, y = self.at(0, n)
            yy, xx = np.mgrid[0:self.H, 0:self.W]
            beat = 1 + 0.6 * np.sin(2 * np.pi * 8.0 * n / self.fps)
            if self.off:
                g += 120 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.5 ** 2))
                g += 60 * beat * np.exp(-((xx - x - self.off) ** 2 + (yy - y) ** 2) / 2.0)
            else:
                g += 120 * beat * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.5 ** 2))
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


def test_a_beat_off_the_middle_is_marked_as_a_rotors_look():
    """Flicker's item 14 (2026-10-25): of the Svanstrom set's tracks that would be named birds, the helicopters' beats sat off
    the object's middle or reached the background beside it in step; the birds' did not. A light 5 px off a steady body that
    beats is marked (the fold's offset over ROTOR_OFFSET_PX); a point whose own brightness beats is not. Both in a fixed 8-px
    disc: the size read off a ring's median does not see a small light to one side, and the point's disc would miss it."""
    print("\nflicker: a beat off the middle is marked as a rotor's look")
    from mcdonald import flicker
    say = lambda *a: None
    side = _OffMiddle(5.0)
    f = flicker.measure(side, {"object": {n: side.at(0, n) for n in range(1, 151)}}, say=say, aperture="8").fields
    b = (f.get("beat") or {}).get("object") or {}
    r = b.get("rotor") or {}
    check(f["beats"] is True and abs(b.get("hz", 0) - 8.0) < 0.3 and "off its middle" in r.get("marked", [])
          and r.get("offset_px", 0) >= flicker.ROTOR_OFFSET_PX,
          "a light 5 px off a steady body beating at 8 Hz: the beat is found, and marked as sitting off its middle",
          f"{b.get('hz')} Hz, rotor {r}")
    mid = _OffMiddle(0.0)
    f = flicker.measure(mid, {"object": {n: mid.at(0, n) for n in range(1, 151)}}, say=say, aperture="8").fields
    b = (f.get("beat") or {}).get("object") or {}
    check(f["beats"] is True and not (b.get("rotor") or {}).get("marked"),
          "a point whose own brightness beats: found, and not marked", f"{b.get('hz')} Hz, rotor {b.get('rotor')}")


def test_a_beat_of_its_own_is_drawn_and_no_beat_is_not():
    """Every case the flicker stage flags with a beat comes with its figure (PR41, 2026-10-10): the beat
    curve and its spectrum beside the background's, `<case>_beat.png`, listed in the stage's files so the
    report shows it. A point with no beat gets none."""
    print("\nflicker: a beat is drawn, no beat is not")
    from mcdonald import flicker
    say = lambda *a: None
    with tempfile.TemporaryDirectory() as td:
        one = _Beating([(8.0, 0.2, 0)])
        found = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, out=f"{td}/beat", say=say)
        png = Path(f"{td}/beat_beat.png")
        check(found.fields["beats"] is True and png.exists() and png.stat().st_size > 20000 and any(Path(f) == png for f in found.files),
              "an 8-Hz beat of its own: <case>_beat.png drawn and listed with the stage's files",
              f"{png.stat().st_size if png.exists() else 0} bytes; files {found.files}")
        still = _Beating([(0, 0, 0)])
        found = flicker.measure(still, {"member 0": {n: still.at(0, n) for n in range(1, 151)}}, out=f"{td}/still", say=say)
        check(found.fields["beats"] is False and not Path(f"{td}/still_beat.png").exists(),
              "a constant point: no beat, and no beat figure", str(found.files))


def test_a_point_lost_against_what_is_behind_it_is_not_heard_as_a_beat():
    """PR23 (2026-10-09), a look-down clip over a town: the object crossed a hot roof, its brightness over the
    ring fell to nothing and below for seven frames, and that one dip, read as a beat at 2.1 Hz, made "a bird"
    the report's leading explanation. A point of constant brightness that vanishes for seven frames: the dip
    alone stands far over the background beside it, as PR23's did; the stage finds the seven frames, leaves
    them out, and hears no beat."""
    print("\nflicker: a point lost against what is behind it")
    from mcdonald import flicker
    level = np.ones(152)
    level[70:77] = 0.0
    clip = _Shown(level)
    track = {n: clip.at(0, n) for n in range(1, 151)}
    raw = flicker.curves(clip, {"object": track}, list(range(1, 151)))
    dip = flicker.peak(raw["object"], clip.fps)
    found = flicker.measure(clip, {"object": track}, say=lambda *a: None)
    f = found.fields
    check(dip["amplitude"] >= 3 * flicker.ABOVE * f["noise_floor"],
          "the dip alone is a 'beat' far over the background beside it -- the trap", f"{dip['hz']:.2f} Hz, {dip['amplitude']:.1%} "
          f"against {f['noise_floor']:.1%}")
    check((f.get("lost") or {}).get("object") == list(range(70, 77)), "the seven frames it vanishes on are the ones found lost",
          str(f.get("lost")))
    check(f["beats"] is False and "frames 70–76, where it was lost against what is behind it, are left out" in f["finding"]
          and any("Lost against what is behind it" in n for n in found.notes),
          "they are left out, the finding and the notes say so, and there is no beat", f["finding"][:120])
    gone = np.ones(152)
    gone[20:60] = 0.0                                      # lost for 40 of 150 frames: too many to hear anything in
    many = _Shown(gone)
    g = flicker.measure(many, {"object": {n: many.at(0, n) for n in range(1, 151)}}, say=lambda *a: None)
    check(g.fields["beats"] is None and "lost against what is behind it on 40 of its 150 frames" in g.no_power[0][1],
          "lost on 40 of its 150 frames: no beat is looked for, and it says why", g.no_power[0][1][:100] if g.no_power else "")


def test_a_beating_point_under_its_ring_at_every_trough_is_measured():
    """PR097's dark dots (2026-10-15): a point beating at 25-60 % of its brightness falls under DROP of its level
    for a frame or two at every trough, so `lost` marked a fifth of its frames and the stage refused the clearest
    beaters in the clip. Those frames come in short runs, one per cycle, at the troughs of the curve's own beat:
    they are kept, the beat is measured, and the finding says why. PR23's seven-frame crossing (the test above)
    is still left out, and a block of 40 lost frames is still refused."""
    print("\nflicker: a point that goes under its ring at every trough of its own beat")
    from mcdonald import flicker
    n = np.arange(152)
    clip = _Shown(1 + 0.75 * np.sin(2 * np.pi * 6.5 * n / 30.0))
    track = {k: clip.at(0, k) for k in range(1, 151)}
    raw = flicker.curves(clip, {"object": track}, list(range(1, 151)))
    bad = flicker.lost(raw["object"], clip.fps)
    check(bad.sum() > flicker.LOST_MAX * len(bad), "the guard alone would refuse it: under its ring on more than a tenth of its frames",
          f"{bad.sum()} of {len(bad)}")
    found = flicker.measure(clip, {"object": track}, say=lambda *a: None)
    f = found.fields
    lab = (f.get("lost_at_beat") or {}).get("object")
    check(lab is not None and lab["runs"] >= flicker.LOST_RUNS and abs(lab["hz"] - 6.5) < 0.3 and lab["share"] >= flicker.LOST_TROUGH,
          "the lost frames come in short runs at the troughs of a 6.5-Hz beat, and the fields say so", str(lab))
    check(f.get("beats") is True and abs(f["beat"]["object"]["hz"] - 6.5) < 0.3 and not found.no_power,
          "so the beat is measured, not refused", (f.get("finding") or str(found.no_power))[:140])
    check("troughs of its own" in (f.get("finding") or "") and any("troughs of its own strongest beat" in m for m in found.notes),
          "and the finding and the notes say the frames were kept", (f.get("finding") or "")[-160:])


def test_a_dip_with_a_few_stray_lost_frames_is_still_left_out():
    """The troughs rule's other side (2026-10-16): PR23's roof crossing is one dip of seven frames, and the golden track
    has two more single frames under the ring elsewhere -- three runs with a median of one, which the rule as first
    written took for the troughs of a beat (any low-frequency wobble of the filled curve puts the dip in its lower half).
    The WA9ONY-5 balloon likewise. A dip with a couple of stray lost frames is a crossing: the frames are found lost,
    left out, and no beat is read from them."""
    print("\nflicker: one dip and two stray lost frames are a crossing, not the troughs of a beat")
    from mcdonald import flicker
    n = np.arange(212)
    level = np.ones(212)
    level[131:138] = 0.0                                      # the roof: seven frames under the ring
    level[40] = 0.0                                           # and two stray frames
    level[170] = 0.0
    rng = np.random.default_rng(23)
    level += 0.03 * rng.standard_normal(212)                  # grain, so the filled curve has a strongest peak somewhere
    clip = _Shown(np.clip(level, 0, None))
    track = {k: clip.at(0, k) for k in range(1, 209)}
    raw = flicker.curves(clip, {"object": track}, list(range(1, 209)))
    bad = flicker.lost(raw["object"], clip.fps)
    runs = flicker.runs_of(bad)
    check(3 <= len(runs) <= 4 and np.median([b - a for a, b in runs]) <= flicker.LOST_RUN,
          "the lost frames come in three short runs, which the first rule's run test let through", f"runs {runs}")
    check(flicker.lost_at_beat(np.asarray(raw["object"], float), bad, clip.fps) is None,
          "but they are not the troughs of a beat: the rule refuses them")
    found = flicker.measure(clip, {"object": track}, say=lambda *a: None)
    f = found.fields
    lost = (f.get("lost") or {}).get("object") or []
    check(set(range(132, 138)) <= set(lost) and len(lost) <= 10 and not f.get("lost_at_beat"),
          "so the frames are found lost and left out, as PR23's are", str(lost))
    check(f.get("beats") is not True, "and no beat is read from the dip", (f.get("finding") or str(found.no_power))[:140])


def test_the_troughs_are_kept_only_for_the_beat_they_belong_to():
    """The second half of the troughs rule (2026-10-16), on the numbers of the whole-video pass's refused objects
    measured again: PR097's three dark dots beat at 6.94, 6.69 and 2.34 Hz, at troughs of 7.16, 6.72 and 2.28 -- theirs;
    two objects of PR149 beat (in one or two windows) at 9.16 and 4.84 Hz against troughs of 3.13 and 3.07 -- not
    theirs, so their frames stay lost, as before. And a beat read as a fundamental with its double is at its troughs
    where the troughs are at the double (the brightness beats twice a stroke)."""
    print("\nflicker: the troughs are kept only where the beat found is the one they belong to")
    from mcdonald import flicker
    for beat, at, want in (({"hz": 6.94, "double_hz": None}, {"hz": 7.16}, True), ({"hz": 6.69, "double_hz": None}, {"hz": 6.72}, True),
                           ({"hz": 2.34, "double_hz": None}, {"hz": 2.28}, True), ({"hz": 9.16, "double_hz": None}, {"hz": 3.13}, False),
                           ({"hz": 4.84, "double_hz": None}, {"hz": 3.07}, False), ({"hz": 3.9, "double_hz": 7.8}, {"hz": 7.7}, True),
                           ({"hz": 3.9, "double_hz": None}, {"hz": 7.7}, False)):
        got = flicker.at_the_troughs(beat, at)
        check(got is want, f"a beat at {beat['hz']}{' (double ' + str(beat['double_hz']) + ')' if beat['double_hz'] else ''} Hz "
                           f"with troughs at {at['hz']} Hz: {'theirs' if want else 'not theirs'}", str(got))
    check(flicker.LOST_RUNS >= 6, "troughs are suspected from six runs or more (PR23's roof and the balloon have three)", str(flicker.LOST_RUNS))


def test_a_beat_where_a_supply_would_fold_is_marked_as_a_look_alike():
    """The look-alikes (2026-10-16, the SETI survey's first port): a lamp on 50-Hz mains flickers at 100 Hz, an
    aircraft's lights on its 400-Hz power at 400 or 800 Hz, and a video at 30 frames a second folds every one of them
    to 10 Hz (9.19-10.39 at 29.97), where small birds beat. The table for the clip's frame rate is in the fields, a
    beat within its resolution of one is marked with it -- marked, not refused -- and the finding says so."""
    print("\nflicker: the look-alikes of a frame rate, and a beat at one of them marked, not refused")
    from mcdonald import flicker
    at10 = {d["source"] for d in flicker.lookalikes(30.0) if abs(d["hz"] - 10.0) < 0.01}
    check({"50 Hz", "100 Hz", "400 Hz", "800 Hz", "fps/3"} <= at10,
          "at 30 frames a second 50, 100, 400 and 800 Hz all fold to 10 Hz, with a rhythm on every third frame", str(sorted(at10)))
    hz = {d["source"]: d["hz"] for d in flicker.lookalikes(30000 / 1001)}
    check(abs(hz["50 Hz"] - 9.94) < 0.01 and abs(hz["100 Hz"] - 10.09) < 0.01 and abs(hz["400 Hz"] - 10.39) < 0.01
          and abs(hz["800 Hz"] - 9.19) < 0.01, "at 29.97 they spread to 9.19-10.39 Hz", str(hz))
    check("60 Hz" not in hz and "120 Hz" not in hz and all(v >= flicker.LOW for v in hz.values()),
          "60-Hz mains and its lamps fold to nought there, so they are not in the band", str(sorted(hz)))
    T60 = {d["source"]: d["hz"] for d in flicker.lookalikes(60.0)}
    check(abs(T60["50 Hz"] - 10.0) < 0.01 and abs(T60["100 Hz"] - 20.0) < 0.01,
          "at 60 frames a second 50 Hz folds to 10 and a lamp on it to 20", str(T60))
    ten = _Beating([(10.0, 0.2, 0)])
    track = {k: ten.at(0, k) for k in range(1, 151)}
    found = flicker.measure(ten, {"object": track}, say=lambda *a: None)
    f = found.fields
    b = f["beat"]["object"]
    check(f["beats"] is True and abs(b["hz"] - 10.0) < 0.3, "a planted 10-Hz beat is still the object's own", (f.get("finding") or "")[:100])
    srcs = {d["source"] for d in b.get("lookalike") or []}
    third = abs(b["hz"] - ten.fps / 3) <= flicker.Z_LINE * b["hz_err"]
    check({"50 Hz", "100 Hz"} <= srcs and ("fps/3" in srcs) == third,
          "and it is marked with the supplies' look-alikes within its resolution -- and with every third frame's rhythm "
          "only within three of its errors, as that has no width (2026-10-17)",
          f"{sorted(srcs)}; {b['hz']:.3f} ± {b['hz_err']:.3f} Hz against fps/3 = {ten.fps / 3:.3f}")
    table = flicker.lookalikes(30.0)
    near = lambda hz, err: {d["source"] for d in flicker.at_lookalikes(hz, 0.5, table, err)}
    check("fps/3" in near(10.0, 0.01) and "fps/3" not in near(10.1, 0.01) and "100 Hz" in near(10.1, 0.01),
          "a beat on the 3rd frame's 10 Hz is marked with it; one 0.1 Hz off, known to 0.01, is not -- but a supply's line, "
          "which has a width, still marks it within the resolution", f"{sorted(near(10.0, 0.01))} / {sorted(near(10.1, 0.01))}")
    check(f.get("lookalikes") and "look-alike" in (f.get("finding") or "") and any("marked, not refused" in m for m in found.notes),
          "the table is in the fields, and the finding and the notes say so", (f.get("finding") or "")[-140:])
    # 3.5 Hz, not the 8.5 of the first version: since the bands (2026-10-20) 8.5 Hz is inside a sky lantern's 4.7-8.7 Hz
    # and the 400-Hz bus as heard (8.80-11.66 at 29.97), so it is no longer clear of them all
    far = _Beating([(3.5, 0.2, 0)])
    track = {k: far.at(0, k) for k in range(1, 151)}
    f = flicker.measure(far, {"object": track}, say=lambda *a: None).fields
    check(f["beats"] is True and not f["beat"]["object"].get("lookalike") and "look-alike" not in (f.get("finding") or ""),
          "a planted 3.5-Hz beat, clear of them all, carries none", str(f["beat"]["object"].get("lookalike")))


def test_look_alikes_that_are_bands_and_those_that_cover_the_band():
    """The bands (item 11, 2026-10-20; the bird paper's chain-rate table): the 400-Hz power aircraft sound actually
    records, 398.41-401.27 Hz, folds to 8.41-11.27 Hz at 30 frames a second and 8.80-11.66 at 29.97, and a lamp on it
    twice that; a sky lantern's flame puffs at 4.7-8.7 Hz and a bundle of candles near 10, unfolded; a rotor's, a
    propeller's and a multirotor's blade-pass and a cooler's drive fold over the whole band at video rates, so they are
    listed and mark nothing. A beat inside a band is marked with it, within the resolution of its edges."""
    print("\nflicker: look-alikes that are bands, and the bands that cover the whole band")
    from mcdonald import flicker
    fb = lambda lo, hi, fps: [(round(a, 2), round(b, 2)) for a, b in flicker.fold_band(lo, hi, fps)]
    check(fb(398.41, 401.27, 30.0) == [(8.41, 11.27)] and fb(398.41, 401.27, 30000 / 1001) == [(8.8, 11.66)],
          "the bus as heard lands at 8.41-11.27 Hz at 30 frames a second and 8.80-11.66 at 29.97",
          f"{fb(398.41, 401.27, 30.0)} / {fb(398.41, 401.27, 30000 / 1001)}")
    check(fb(10, 30, 30.0) == [(0.0, 15.0)] and fb(4.7, 8.7, 30.0) == [(4.7, 8.7)] and fb(14, 16, 30.0) == [(14.0, 15.0)],
          "a rotor's 10-30 Hz covers 0-15 at 30; a lantern's 4.7-8.7 is not folded; a band across Nyquist folds onto itself",
          f"{fb(10, 30, 30.0)} {fb(4.7, 8.7, 30.0)} {fb(14, 16, 30.0)}")
    table = flicker.lookalikes(30.0)
    bands = {d["source"]: d for d in table if d.get("band") is not None}
    check(all(bands[k]["covers"] for k in ("rotor", "propeller", "multirotor", "cryocooler"))
          and not any(bands[k]["covers"] for k in ("400-Hz bus, as heard", "sky lantern", "candle flames")),
          "at 30 frames a second the rotor, propeller, multirotor and cooler bands cover the band; the bus, lantern and "
          "candles do not", str({k: d["covers"] for k, d in bands.items()}))
    near = lambda hz: {d["source"] for d in flicker.at_lookalikes(hz, 0.1, table, 0.03)}
    check({"400-Hz bus, as heard", "sky lantern"} <= near(8.5) and not near(3.5) & set(bands)
          and not near(8.5) & {"rotor", "propeller", "multirotor", "cryocooler"},
          "a beat at 8.5 Hz is inside the bus as heard and the lantern's band; one at 3.5 Hz is in none; a band that covers "
          "everything marks nothing", f"8.5: {sorted(near(8.5))}; 3.5: {sorted(near(3.5))}")
    check("candle flames" in near(10.59) and "400-Hz bus, as heard" in near(10.59) and "50 Hz" not in near(10.59),
          "PR088's 10.59 Hz is inside the candles' and the heard bus's bands, though 0.59 Hz off the 400.000-Hz line",
          str(sorted(near(10.59))))
    lantern = _Beating([(6.0, 0.2, 0)])
    track = {k: lantern.at(0, k) for k in range(1, 151)}
    found = flicker.measure(lantern, {"object": track}, say=lambda *a: None)
    f = found.fields
    srcs = {d["source"] for d in f["beat"]["object"].get("lookalike") or []}
    check(f["beats"] is True and "sky lantern" in srcs and "inside the band of" in (f.get("finding") or "")
          and any("excludes none of them" in m for m in found.notes),
          "a planted 6.0-Hz beat is marked with the lantern's band, the finding says it is inside it, and the notes say once "
          "that frequency excludes none of the bands that cover everything", (f.get("finding") or "")[-160:])


def test_steadiness_tells_a_clock_from_a_beat_that_wanders():
    """Steady as a clock, or not (item 12, 2026-10-20; the information-theory survey's D2). Planted steady beats in grain
    (PR135's length, 150 frames at 29.97) are not called wandering; beats whose rate steps 5 % between the halves (the
    Galileo birds and PR135's members wander 2-5 %) are; a stretch too short for two halves of MIN_FRAMES is not read
    (NO POWER); a long one is cut in 4-s pieces; and the stage carries it for every beat, its notes saying it where the
    beat sits at a look-alike."""
    print("\nflicker: steadiness against planted clocks")
    from mcdonald import flicker
    rng = np.random.default_rng(7)
    fps, n = 30000 / 1001, 150
    t = np.arange(n) / fps

    def curve(f_of_t, amp=0.15, noise=0.06):
        return amp * np.cos(2 * np.pi * np.cumsum(f_of_t(t)) / fps + rng.uniform(0, 2 * np.pi)) + noise * rng.standard_normal(n)
    steady = [flicker.steadiness(curve(lambda t: 7.6 + 0 * t), fps, 7.6, runs=100, seed=k) for k in range(12)]
    wander = [flicker.steadiness(curve(lambda t: np.where(t < t[-1] / 2, 7.4, 7.8)), fps, 7.6, runs=100, seed=k) for k in range(8)]
    traffic.rate(check, "planted steady beats are called wandering about one time in a hundred (STEADY_P)",
                 sum(s["wanders"] for s in steady), 12, flicker.STEADY_P, str([round(s["p"], 2) for s in steady]))
    check(all(s["power"] for s in steady), "and every one had the power to say")
    traffic.rate(check, "beats that step 7.4 -> 7.8 Hz between the halves are called wandering (missed 5 % of the time stated: a "
                 "judgement)", 8 - sum(s["wanders"] for s in wander), 8, 0.05, str([round(s["p"], 3) for s in wander]))
    short = flicker.steadiness(curve(lambda t: 7.6 + 0 * t)[:100], fps, 7.6)
    check(short["power"] is False and short["p"] is None and "too short" in (short["why"] or ""),
          "100 frames are too short for two halves of 60: not read", str(short["why"]))
    long_t = np.arange(600) / 30.0                       # 20 s at 30 frames a second: five pieces of 120 frames
    long_r = 0.15 * np.cos(2 * np.pi * 6.0 * long_t) + 0.05 * rng.standard_normal(len(long_t))
    lng = flicker.steadiness(long_r, 30.0, 6.0, runs=20)
    check(lng["pieces"] == 5 and len(lng["hz"]) == 5, "a 20-s stretch is read in five 4-s pieces", str(lng["hz"]))
    ten = _Beating([(10.0, 0.2, 0)])
    track = {k: ten.at(0, k) for k in range(1, 151)}
    found = flicker.measure(ten, {"object": track}, say=lambda *a: None)
    st = found.fields.get("steadiness", {}).get("object") or {}
    check(st.get("power") and st.get("p") is not None and st.get("frames") == [1, 150] and not st.get("wanders")
          and any("steady beats planted" in m for m in found.notes),
          "the stage reads a planted 10-Hz beat over its frames, finds it as steady as a clock, and says so where it sits "
          "at a look-alike", f"p {st.get('p')}; " + next((m[-160:] for m in found.notes if "steady beats" in m), ""))


def test_a_light_that_flashes_in_a_train():
    """Item 13 (2026-10-20, a council member's question): an aircraft's anti-collision light flashes 40-100 times a minute.
    On planted curves: a train of 0.2-s flashes at 1.00 Hz is read as a train at its rate, with the anti-collision rule;
    one at 2.5 Hz is said to be two lights overlapping; flashes at random times are not a train (at most 1 in 12, at p
    0.01); a sinusoid as strong has no flashes at all; a flat-topped flash is timed at its middle, not its highest frame;
    and with the flashes taken out, the train's own harmonic -- what the stage would hear as a beat -- loses most of its
    amplitude. On a planted clip -- a dark body carrying a small light -- the stage finds a red light's train in the
    reddest pixels and a white one's in the brightest, where the body hides it from the sum; the background beside it
    does not flash; a body with no light has no train; and the report's bottom line says the rate."""
    print("\nflicker: a light that flashes in a train (item 13)")
    from mcdonald import flicker, report
    fps, n = 30000 / 1001, 330
    t = np.arange(n) / fps
    rng = np.random.default_rng(11)

    def train(rate, start=0.6, width=0.2, jitter=0.0):
        f = 100 + rng.normal(0, 1, n)
        for c in np.arange(start, t[-1] - 0.5, 1 / rate):
            c = c + rng.normal(0, jitter)
            f[(t >= c) & (t < c + width)] += 25
        return f
    one = flicker.blinks(train(1.0), fps, runs=500)
    check(one["train"] and abs(one["hz"] - 1.0) < 0.01 and one["rule"] == "anti-collision" and one["flashes"] >= 9,
          "0.2-s flashes at 1.00 Hz: a train at 1.00 Hz, 60 a minute, an anti-collision light's rate",
          f"{one['flashes']} flashes, {one['hz']} Hz, p {one['p']}, {one['rule']}")
    two = flicker.blinks(train(2.5, width=0.1), fps, runs=500)
    check(two["train"] and abs(two["hz"] - 2.5) < 0.03 and two["rule"] == "overlap",
          "0.1-s flashes at 2.5 Hz: a train, faster than one light may flash, as two lights overlapping",
          f"{two['hz']} Hz, p {two['p']}, {two['rule']}")
    rand = []
    for k in range(12):
        f = 100 + rng.normal(0, 1, n)
        for c in rng.uniform(0.5, t[-1] - 0.6, 8):
            f[(t >= c) & (t < c + 0.2)] += 25
        rand.append(flicker.blinks(f, fps, runs=500, seed=k))
    traffic.rate(check, "eight flashes at random times, twelve times over: called a train about one time in a hundred (p 0.01)",
                 sum(r["train"] for r in rand), 12, 0.01, str([r.get("p") for r in rand]))
    sine = flicker.blinks(100 + 25 * np.sin(2 * np.pi * 7.0 * t) + rng.normal(0, 1, n), fps, runs=100)
    check(sine["flashes"] == 0 and not sine["train"], "a 7-Hz sinusoid as strong has no flashes", str(sine["flashes"]))
    flat = 100 + rng.normal(0, 0.5, n)
    for c in (2.0, 4.0, 6.0, 8.0):
        flat[(t >= c) & (t < c + 0.3)] += 25
        flat[int(round((c + 0.27) * fps))] += 3                      # the highest frame at the end of a flat top
    fl, _ = flicker.flashes(flat, fps)
    mids = [c_ / fps for _, _, c_, _ in fl]
    check(len(fl) == 4 and all(abs(m - (c + 0.15)) < 0.05 for m, c in zip(mids, (2.0, 4.0, 6.0, 8.0))),
          "a flat-topped flash is timed at its middle, not at its highest frame", str([round(m, 3) for m in mids]))
    f = train(1.0)
    r = flicker.blinks(f, fps, runs=100)
    kept = flicker.amp_at(flicker.deflash(f, r["runs"]), fps, 3.0) / flicker.amp_at(f, fps, 3.0)
    check(kept < flicker.BLINK_KEEP, "with the flashes taken out, the train's third harmonic keeps under half its amplitude",
          f"kept {kept:.0%}")

    red = _Flasher(1.0, "red")
    track = {k: red.at(0, k) for k in range(1, red.n1 + 1)}
    import csv, tempfile
    with tempfile.TemporaryDirectory() as td:
        found = flicker.measure(red, {"object": track}, dark=True, say=lambda *a: None, out=f"{td}/flasher")
        rows = list(csv.DictReader(open(f"{td}/flasher_flicker.csv", encoding="utf-8")))
    heads = list(rows[0]) if rows else []
    check("object white" in heads and "object red" in heads and any(h.startswith("background light") for h in heads)
          and sum(1 for r in rows if r["object red"] != "") > 0.9 * len(rows),
          "the light curves are written beside the brightness in <out>_flicker.csv, the object's and its controls'",
          ", ".join(h for h in heads if "white" in h or "red" in h)[:160])
    b = (found.fields.get("blink") or {}).get("object") or {}
    check(b.get("train") and b.get("best") == "red" and abs((b.get("hz") or 0) - 1.0) < 0.02 and b.get("rule") == "anti-collision"
          and not b.get("controls") and any("regular train" in m for m in found.notes),
          "a dark body's red light at 1.00 Hz: a train in its reddest pixels, an anti-collision light's rate, the background "
          "beside it quiet, and the notes say it", f"{b.get('best')} {b.get('hz')} Hz p {b.get('p')} {b.get('rule')}; "
                                                    f"controls {b.get('controls')}")
    nbg, read = b.get("controls_n") or 0, b.get("controls_read")
    check(nbg and read is not None and len(read) == nbg and any(f"None of the {nbg} background apertures" in m for m in found.notes),
          "every background aperture beside it is read, and the note counts them", f"{len(read or [])} of {nbg}")
    off = flicker.said_blink("object", dict(b, controls_read=read[:1]), nbg=nbg)
    gone = flicker.said_blink("object", dict(b, controls_read=[]), nbg=nbg)
    check(f"Only 1 of the {nbg} background apertures" in off and "could be read (off the frame" in gone and "nothing here says" in gone,
          "controls off the frame are not counted as quiet: the note says how many were read, and that none means no control",
          off[off.index("Only"):][:90] if "Only" in off else off[-120:])
    sums = (b.get("curves") or {}).get("brightness") or {}
    check(not sums.get("train"), "the body hides the light from the aperture's sum", str({k: sums.get(k) for k in ("flashes", "p")}))
    white = _Flasher(0.8, "white", width=0.15)
    found_w = flicker.measure(white, {"object": track}, dark=True, say=lambda *a: None)
    w = (found_w.fields.get("blink") or {}).get("object") or {}
    wc = w.get("curves") or {}
    check(w.get("train") and abs((w.get("hz") or 0) - 0.8) < 0.02 and (wc.get("white") or {}).get("train")
          and not (wc.get("red") or {}).get("train"),
          "a white light at 0.80 Hz: a train in its brightest pixels (on a body this small, in its sum too), none in its reddest",
          f"{w.get('best')} {w.get('hz')} Hz; red {((w.get('curves') or {}).get('red') or {}).get('flashes')} flashes")
    hot = _Flasher(1.0, "black-hot")
    found_h = flicker.measure(hot, {"object": track}, dark=True, black_hot=True, say=lambda *a: None)
    h = (found_h.fields.get("blink") or {}).get("object") or {}
    h0 = (flicker.measure(hot, {"object": track}, dark=True, say=lambda *a: None).fields.get("blink") or {}).get("object") or {}
    hw = (h.get("curves") or {}).get("white") or {}
    check(h.get("train") and abs((h.get("hz") or 0) - 1.0) < 0.02 and hw.get("train") and not h0.get("train")
          and "hottest pixels" in flicker.said_blink("object", dict(h, best="white"), nbg=h.get("controls_n") or 0),
          "on a black-hot display a light is dark, as the hot body is: with black_hot a train, in its hottest (darkest) "
          "pixels too, said so; none read the white-hot way",
          f"{h.get('best')} {h.get('hz')} Hz p {h.get('p')}; hottest pixels p {hw.get('p')}; without: {h0.get('train')}")
    none = _Flasher(0)
    found_n = flicker.measure(none, {"object": track}, dark=True, say=lambda *a: None)
    check(not ((found_n.fields.get("blink") or {}).get("object") or {}).get("train"), "a body with no light has no train")
    case = report.Case("flasher", "synthetic")
    case.add("flicker", result=found.result, fields=found.fields, no_power=found.no_power)
    bl = case.bottom_line()
    bl = " ".join(bl) if isinstance(bl, (list, tuple)) else str(bl)
    check("anti-collision light" in bl and "1.00 Hz" in bl, "the report's bottom line says the light's rate",
          next((x for x in bl.split(". ") if "train" in x), bl[-200:]))
    row = next((r for r in case.summary() if r[0].startswith("flashing light")), None)
    check(row is not None and row[2].startswith("60 a minute") and "anti-collision" in row[3],
          "and the summary has a row for it, the rate a minute first (the card's \"Light\")", str(row))


def test_the_scenes_own_motion_at_the_beat():
    """`--scene-shift` (2026-10-20; the bird paper's chain-rate table): does the sensor's own motion sit at the beat? A
    whole picture jittered 0.3 px at the object's own 6-Hz beat is read as the sensor moving there, and its shift comes
    back near 0.3 px; the same scene held still is not, and its planted 0.05-px shift comes back near its size; a
    featureless sky has nothing to register (NO POWER). The object's own centroid is read beside it."""
    print("\nflicker: the scene's own motion at the beat (--scene-shift)")
    from mcdonald import flicker
    said = {}
    for name, clip in (("jitter", _Jittered([(6.0, 0.25, 0)], jitter=0.3, jitter_hz=6.0)),
                       ("still", _Jittered([(6.0, 0.25, 0)], jitter=0.0)), ("flat", _Jittered([(6.0, 0.25, 0)], flat=True))):
        track = {k: clip.at(0, k) for k in range(1, 151)}
        found = flicker.measure(clip, {"object": track}, say=lambda *a: None, scene=True)
        said[name] = (found.fields.get("scene_shift") or {}, found)
    jit, still, flat = (said[k][0] for k in ("jitter", "still", "flat"))
    j, s = jit.get("object") or {}, still.get("object") or {}
    check(jit.get("scene", {}).get("power") and j.get("moves") and 0.2 <= (j.get("at_beat_px") or 0) <= 0.4,
          "a picture jittered 0.3 px at the beat: the sensor moves there, and by about that much",
          f"{j.get('at_beat_px')} px, stands {j.get('stands')}, registered {jit.get('scene', {}).get('registered')}")
    check(still.get("scene", {}).get("power") and s.get("moves") is False and (s.get("at_beat_px") or 1) < 0.02
          and 0.7 <= (s.get("recovered") or 0) <= 1.3,
          "the same scene held still: no jitter there, and a planted 0.05-px shift comes back near its size",
          f"{s.get('at_beat_px')} px, planted read {s.get('recovered')}")
    check(flat.get("scene", {}).get("power") is False and "no texture" in (flat.get("scene", {}).get("why") or ""),
          "a featureless sky has nothing to register: not read", str(flat.get("scene")))
    check(any("no jitter of the sensor there" in m for m in said["still"][1].notes)
          and any("the sensor moves at the beat" in m for m in said["jitter"][1].notes),
          "the notes say which", next((m[:150] for m in said["jitter"][1].notes if "scene's own motion" in m), ""))


def test_the_cameras_shake_stops_a_bird_and_only_a_shake_that_size_could_make_the_beat():
    """Agent aot (2026-10-31): five known aircraft were named birds on a camera shaking 0.4-1.1 px at 3.5 Hz. The reading
    existed, `run` never asked it, and it could not have been asked: standing over the band, it fired on every recorded
    bird under 4.3 Hz at a few thousandths of a pixel, the shake's spectrum being red. It now wants a line at the beat, over
    its neighbours, and a beat no bigger than a shake that size can make. `run` asks it only where a bird would be named."""
    print("\nflicker: the camera's shake, where a bird would be named")
    from mcdonald import flicker, report

    def read(clip, scene="bird"):
        track = {k: clip.at(0, k) for k in range(1, 151)}
        return flicker.measure(clip, {"object": track}, say=lambda *a: None, scene=scene, procs=0).fields

    def said(f):
        c = report.Case("t", "/tmp/x.mp4")
        report.Found("flicker", {"finding": f.get("finding")}, fields=f).into(c)
        return c
    shaken = read(_Jittered([(6.0, 0.25, 0)], jitter=0.3, jitter_hz=6.0))
    b, s = shaken["beat"]["object"], shaken["scene_shift"]["object"]
    case = said(shaken)
    label, head = case.conclusion()
    check(s["moves"] and s["local"] >= flicker.SHIFT_LOCAL and s["per_px"] <= flicker.SHIFT_PER_PX and b["shaken"]["px"] == s["at_beat_px"],
          "a picture shaken 0.3 px at the object's 6-Hz beat: a line there, of a size that can make it", str(b.get("shaken")))
    check(label != report.BIRD and "bird is the leading" not in head and "the whole picture shakes at that rate" in head
          and "no bird is named" in head and "may be the camera's" in case.bottom_line(),
          "so no bird is named, and the report says why", head[:150])
    small = read(_Jittered([(6.0, 0.25, 0)], jitter=0.01, jitter_hz=6.0))
    q = small["scene_shift"]["object"]
    check(q["local"] >= flicker.SHIFT_LOCAL and q["per_px"] > flicker.SHIFT_PER_PX and not q["moves"] and "shaken" not in small["beat"]["object"]
          and said(small).conclusion()[0] == report.BIRD,
          "a line of a hundredth of a pixel at the beat is too small to make it: the bird stands",
          f"{q['at_beat_px']:.4f} px, {q['local']:.0f} over its neighbours, {q['per_px']:.0f} of the brightness a pixel")
    other = read(_Jittered([(6.0, 0.25, 0)], jitter=0.3, jitter_hz=9.0))
    assert_ = other["scene_shift"]["object"]
    check(not assert_["moves"] and said(other).conclusion()[0] == report.BIRD, "a camera shaking at another rate stops nothing",
          f"{assert_['at_beat_px']:.4f} px at the beat")
    flat = read(_Jittered([(6.0, 0.25, 0)], flat=True))
    check(flat["scene_shift"]["scene"]["power"] is False and not flat["scene_shift"]["object"]["moves"] and said(flat).conclusion()[0] == report.BIRD
          and any("was not read" in n for n in [flicker.shift_said(flat["scene_shift"])]),
          "a sky with nothing to register cannot speak: the headline stands, and the note says it was not read", "")
    faint = read(_Jittered([(6.0, 0.05, 0)], jitter=0.0))
    check("scene_shift" not in faint and report.bird_beats(faint) == {}, "where no bird would be named the frames are not read again",
          str(faint.get("finding"))[:80])
    fps, n = 30.0, 400
    rng = np.random.default_rng(5)
    fx = np.fft.rfftfreq(n, 1 / fps)
    red = np.fft.irfft(np.maximum(fx, fx[1]) ** -1.0 * (rng.normal(size=len(fx)) + 1j * rng.normal(size=len(fx))), n)
    sine = 0.2 * np.sin(2 * np.pi * 3.1 * np.arange(n) / fps)
    check(flicker._over_neighbours(red + sine, 3.1, fps) >= flicker.SHIFT_LOCAL > flicker._over_neighbours(red, 3.1, fps),
          "a red shake with no line stands high over the band and not over its neighbours; a line does",
          f"{flicker._over_neighbours(red, 3.1, fps):.1f}, {flicker._over_neighbours(red + sine, 3.1, fps):.1f}, over the band {flicker._at_beat(red, 3.1, fps)[1]:.0f}")


def test_a_frequency_is_known_to_its_error_and_the_codecs_mark_is_held_to_it():
    """Frequencies with their errors (2026-10-17; the information-theory survey's D1, ROADMAP.md 0.3 objective 2). The
    resolution 1/T says when two sinusoids in one curve can be told apart; how well one is known is its error, a block
    bootstrap in the curve's own residual floored at the Cramer-Rao bound (`hz_error`). Planted in grain over 4.5 s
    (PR135's length), the frequency falls within three of its errors of the truth as often as it should, and the error is
    the scatter's size, a small part of the resolution. The codec's mark is held to it: a rhythm on the codec's line is
    marked every time, and a strong beat a quarter of a hertz beside it in a 2-s window is not -- which the mark at the
    resolution, 0.5 Hz there, refused every time: the slice of the bird band no window passed on 93 of 112 sensor videos."""
    print("\nflicker: a frequency's error, and the codec's mark held to it")
    from mcdonald import flicker
    fps = 30000 / 1001
    line = fps / 4
    rng = np.random.default_rng(3)
    t = np.arange(136) / fps
    hz, err = [], []
    for _ in range(60):
        f = 1000 * (1 + 0.1 * np.sin(2 * np.pi * 7.1 * t + rng.uniform(0, 2 * np.pi))) + rng.normal(0, 70, len(t))
        p = flicker.peak(f, fps, err=True)
        hz.append(p["hz"])
        err.append(p["hz_err"])
    hz, err = np.array(hz), np.array(err)
    inside = float(np.mean(np.abs(hz - 7.1) <= 3 * err))
    traffic.rate(check, "a beat planted in grain over 4.5 s: within three of its errors of the truth (outside 0.27 % of the time, "
                 "a normal's)", int(np.sum(np.abs(hz - 7.1) > 3 * err)), 60, 0.0027, f"within 3 errors {inside:.0%}")
    check(0.5 <= np.median(err) / hz.std() <= 2.0 and np.median(err) < 0.25 * fps / len(t),
          "and the error is the scatter's size and a small part of the resolution", f"within 3 errors {inside:.0%}; error {np.median(err):.4f} Hz, scatter {hz.std():.4f}, "
          f"resolution {fps / len(t):.3f}")
    e = flicker.hz_error(flicker.deviation(f, fps), fps, p["hz"])
    check(e["hz_err"] >= e["bound"] and e["hz_err"] >= e["grid"] and e["hz_err"] == max(e["boot"], e["bound"], e["grid"]),
          "the error is the bootstrap's, never under the Cramer-Rao bound or the spectrum's own step",
          str({k: round(v, 5) for k, v in e.items()}))
    t = np.arange(60) / fps
    on, beside, old = 0, 0, 0
    for _ in range(30):
        f = 1000 * (1 + 0.05 * np.sin(2 * np.pi * line * t + rng.uniform(0, 2 * np.pi))) + rng.normal(0, 20, len(t))
        on += flicker.peak(f, fps, [line])["at_the_codec_line_hz"] == line
        f = 1000 * (1 + 0.2 * np.sin(2 * np.pi * (line + 0.25) * t + rng.uniform(0, 2 * np.pi))) + rng.normal(0, 50, len(t))
        p = flicker.peak(f, fps, [line])
        beside += p["at_the_codec_line_hz"] is None
        old += flicker.at_line(p["hz"], None, [line], p["resolution_hz"]) is not None
    traffic.rate(check, "a rhythm on the codec's line is marked at it (missed 1 % of the time stated: a judgement)", 30 - on, 30, 0.01,
                 f"{on} of 30")
    traffic.rate(check, "a strong beat 0.25 Hz beside it in a 2-s window is not (5 % stated: a judgement; 2 of 30 passed before E20)",
                 30 - beside, 30, 0.05, f"clear of the line {beside} of 30")
    check(old == 30, "which the mark at the resolution was, every time (a rule, not a rate)", f"by the resolution marked {old} of 30")
    bg = [rng.normal(0, 10, len(t)) for _ in range(4)]          # background apertures, in the object's brightness
    f = 1000 * (1 + 0.2 * np.sin(2 * np.pi * (line + 0.25) * t)) + rng.normal(0, 20, len(t))
    w = flicker.window_test(f, bg, fps, [line], 0.8 * fps / 2)
    check(w["passes"] and not w["passes_by_resolution"] and w["codec_by_resolution_hz"] == line and w["at_the_codec_line_hz"] is None,
          "such a window passes the windows' tests now; by the mark at the resolution it would not have",
          str({k: w[k] for k in ("hz", "hz_err", "passes", "passes_by_resolution")}))


def test_a_beat_in_one_stretch_does_not_come_back():
    """The headline rule (Jacob, 2026-10-17; ROADMAP.md decision 6, on the gate study's evidence): a beat comes back
    where the whole track beats, or two passing 2-s windows that do not overlap agree within 0.5 Hz (`apart_windows`),
    and the report names a bird only from such a beat. A 7-Hz beat planted for 45 frames near a track's end passes in
    the windows over it -- each overlapping the next -- and not over the whole track: one stretch, marked so, and the
    finding says it; planted for 65 frames in the middle, the whole track beats too, and it comes back."""
    print("\nflicker: a beat in one stretch, and one that comes back")
    from mcdonald import flicker
    win = lambda a, hz: dict(first=a, last=a + 59, fundamental_hz=hz)
    check(flicker.apart_windows([win(1, 7.0), win(61, 7.2)])[0] == 2 and flicker.apart_windows([win(1, 7.0), win(30, 7.1)])[0] == 1
          and flicker.apart_windows([win(1, 7.0), win(61, 7.8)])[0] == 1 and flicker.apart_windows([])[0] == 0,
          "windows apart: two that do not overlap and agree within half a hertz count two; overlapping, or apart in frequency, one")
    fps, n = 30.0, 300
    t = np.arange(n) / fps

    def planted(first, last, amp, bg, beside=True):
        rng = np.random.default_rng(4)
        on = (np.arange(n) >= first) & (np.arange(n) < last)
        raw = {"object": list(1000 + rng.normal(0, 20, n) + amp * on * np.sin(2 * np.pi * 7.0 * t))}
        for dx, dy in flicker.BACKGROUND:
            raw[f"background {dx:+d},{dy:+d}"] = list(rng.normal(0, bg, n))
        fields = dict(frames=n, first=1, last=n, codec=None, aperture_px=4.0, tracks=["object"], spans={"object": (1, n)})
        if not beside:                                     # one thing after another, as before 2026-11-13
            from mcdonald.progress import Beside
            return flicker._judge(raw, list(range(1, n + 1)), fps, [], fields, "object", None, lambda *a: None, None, None, None,
                                  False, None, None, None, Beside(0)).fields
        return flicker.judge(raw, list(range(1, n + 1)), fps, [], fields, "object", say=lambda *a: None).fields
    f = planted(245, 290, 300, 40)
    import json
    in_line = planted(245, 290, 300, 40, beside=False)
    check(json.dumps(f, sort_keys=True, default=repr) == json.dumps(in_line, sort_keys=True, default=repr)
          and len(f["controls"]) == len(flicker.BACKGROUND),
          "the object's windows and the background apertures judged beside the stage's own work, in threads: every field "
          "the same to the last bit as one after another", str([k for k in f if repr(f[k]) != repr(in_line.get(k))][:6]))
    b = f["beat"]["object"]
    check(f["beats"] is True and b["whole_passes"] is False and b["windows_apart"] == 1 and b["comes_back"] is False
          and b["windows_passing"] >= 2 and "that is one stretch" in (f.get("finding") or ""),
          "45 frames near the end: its windows pass, overlapping, and the whole track does not -- one stretch, and the finding says so",
          f"whole {b['whole_passes']}, {b['windows_passing']} windows, {b['windows_apart']} apart; {(f.get('finding') or '')[-80:]}")
    f = planted(120, 185, 120, 20)
    b = f["beat"]["object"]
    check(f["beats"] is True and b["whole_passes"] is True and b["comes_back"] is True and "one stretch" not in (f.get("finding") or ""),
          "65 frames in the middle: the whole track beats as well, and the beat comes back",
          f"whole {b['whole_passes']}, {b['windows_apart']} apart")


def test_one_stretch_stands_only_over_its_own_continuum():
    """The Galileo airliners (2026-10-30): four of fifteen arrivals beat at 1.7-4.9 Hz in one window of 2 s near the end of
    their tracks, where a 4-px aperture sits on a grown aircraft whose track hops between its hot parts; one headline
    said "a rhythm of its own and not the video's". The curve there flips between two levels, and no window apart agrees. A
    beat in one stretch now stands only where it stands over the continuum of that stretch as a line does, as seldom as
    ONCE_P over all the stretches its track offered. Drawn: a level that flips, no line anywhere, which the stage's
    window tests call a beat; with the rule taken out it is the old call."""
    print("\nflicker: a beat in one stretch, against its own continuum")
    from mcdonald import flicker, report
    fps, n = 30.0, 300

    def flips(seed):
        rng = np.random.default_rng(seed)
        f = 1000 * (1 + 0.01 * rng.normal(size=n))
        k, low = n - 100, False
        while k < n:                                       # the last 3 s: two levels, about four flips a second
            dt = max(2, int(rng.exponential(fps / 4)))
            if low:
                f[k:k + dt] *= 0.7
            low = not low
            k += dt
        return {"object": list(f), **{f"background {dx:+d},{dy:+d}": list(10 * rng.normal(size=n)) for dx, dy in flicker.BACKGROUND}}

    def judged(raw):
        fields = dict(frames=n, first=1, last=n, codec=None, aperture_px=4.0, tracks=["object"], spans={"object": (1, n)})
        return flicker.judge({k: list(v) for k, v in raw.items()}, list(range(1, n + 1)), fps, [], fields, "object", say=lambda *a: None)
    raw, keep = flips(69), flicker.ONCE_P
    flicker.ONCE_P = 1.0
    try:
        off = judged(raw).fields
    finally:
        flicker.ONCE_P = keep
    b = off["beat"]["object"]
    check(off["beats"] is True and b["comes_back"] is False and "that is one stretch" in off["finding"],
          "a level that flips, no line in it: without the rule the stage calls one stretch a beat of its own",
          f"{b['hz']:.2f} Hz, {b['amplitude']:.0%}, {b['windows_passing']} of {b['windows']} windows; {off['finding'][:70]}")
    found = judged(raw)
    f = found.fields
    c = f["continuum"]["object"]
    check(f["beats"] is False and f["unheld"] == ["object"] and f["strong"] == [] and not report.own_beats(f)
          and "does so in one stretch" in f["finding"] and "continuum" in f["finding"] and "no beat of its own" in f["finding"],
          "with it, no beat of its own, and the finding says why", f["finding"][:150])
    check(c["p"] > flicker.once_needed(b["windows"]) and any("was not kept" in x for x in found.notes),
          "its chance over the stretch is past what a track of that many windows allows, and the notes say so",
          f"{c['p']:.3f} against {flicker.once_needed(b['windows']):.4f}")
    check(abs(flicker.looks_of(111) - 13.875) < 1e-9 and flicker.looks_of(3) == 1.0 and abs(flicker.once_needed(8) - flicker.ONCE_P) < 1e-12
          and flicker.once_needed(80) < flicker.ONCE_P / 9,
          "a track's windows, an eighth apart, are that many stretches, and the chance is held over them all",
          f"{flicker.once_needed(111):.5f} for 111 windows")
    check(flicker.once_held(dict(comes_back=True, windows=40), dict(p=1.0)) and flicker.once_held(dict(windows=40), dict(p=1.0))
          and flicker.once_held(dict(comes_back=False, windows=40), dict(p=None)) and not flicker.once_held(dict(comes_back=False, windows=40), dict(p=0.05)),
          "a beat that comes back is not asked, nor one from before the mark; one the null cannot read is not refused for it", "")


def test_members_are_apart_by_their_errors():
    """Members apart (`common`, 2026-10-17; D1): two whose frequencies differ by more than Z_APART of their combined errors
    are not one rhythm of the video -- not by more than the resolution, as until then: PR135's members over 4.5 s are
    known to 0.02-0.03 Hz, and three of its pairs, 0.15-0.20 Hz apart, were called one frequency. Over all the pairs
    judged at once (Sidak), so that fifteen pairs of one rhythm seem apart no oftener than one does."""
    print("\nflicker: members apart by their errors")
    from mcdonald import flicker
    fps = 30000 / 1001
    n = 136
    t = np.arange(n) / fps
    rng = np.random.default_rng(5)
    curve = lambda hz: list(1000 * (1 + 0.15 * np.sin(2 * np.pi * hz * t)) + rng.normal(0, 30, n))
    seg = {"a": (0, n), "b": (0, n)}
    q = flicker.common({"a": curve(7.70), "b": curve(7.85)}, seg, ["a", "b"], list(range(n)), fps)[0]
    check(q["independent"] and q["apart_hz"] < q["resolution_hz"] and q["apart_z"] > q["z_needed"],
          "two 0.15 Hz apart over 4.5 s, inside the resolution: apart by their errors, so not one rhythm",
          f"{q['hz'][0]:.3f} and {q['hz'][1]:.3f} Hz, {q['apart_z']:.1f} errors apart ({q['z_needed']:.1f} needed); "
          f"resolution {q['resolution_hz']:.2f}")
    q = flicker.common({"a": curve(7.70), "b": curve(7.70)}, seg, ["a", "b"], list(range(n)), fps)[0]
    check(not q["independent"], "two at one frequency, in step: one rhythm, as before",
          f"{q['apart_z']:.1f} errors apart, phase {q['phase_deg']:+.0f} deg")
    check(abs(flicker.z_apart(1) - 3.0) < 1e-6 and 3.6 < flicker.z_apart(15) < 3.8, "three errors for one pair, 3.7 for fifteen",
          f"{flicker.z_apart(1):.2f}, {flicker.z_apart(15):.2f}")


def test_beats_planted_beside_the_codecs_line_are_recovered():
    """The codec's slice measured (`sliced`, 2026-10-17; D1 and D6): beats planted 0.1-0.4 Hz either side of the codec's
    line in 2-s windows of the background apertures, and 1 Hz off it as the control, put through a window's tests. Until
    then the mark at the resolution refused every one inside half a hertz, and the planted beats were moved off the line,
    so the slice's completeness was never seen. Now those a quarter of a hertz or more off it are recovered at 20 %, as the
    control is; and the amplitude a beat needs there, in closed form (`analytic`), is beside it."""
    print("\nflicker: beats planted in the codec's slice")
    from mcdonald import flicker
    fps = 30000 / 1001
    line = fps / 4
    n = 150
    rng = np.random.default_rng(11)
    bgs = [f"background {k}" for k in range(4)]
    use = {b: list(rng.normal(0, 10, n)) for b in bgs}
    sl = flicker.sliced(use, {b: (0, n) for b in bgs}, bgs, fps, [line], 1000.0, 0.8 * fps / 2)
    rec, old = np.array(sl["recovered"]), np.array(sl["by_resolution"])
    j = {o: i for i, o in enumerate(sl["offsets_hz"])}
    check(sl["trials"] == 4 and min(rec[-1, j[0.25]], rec[-1, j[0.4]], rec[-1, j[1.0]]) >= 0.75,
          "at 20 % those a quarter of a hertz or more off the line are recovered, as the control a hertz away is", str(sl["recovered"]))
    check(old[:, [j[0.1], j[0.25], j[0.4]]].max() == 0 and old[-1, j[1.0]] >= 0.75,
          "where the mark at the resolution recovered none inside half a hertz, and the control as now", str(sl["by_resolution"]))
    an = sl["analytic"]
    check(an and 0 < an["amplitude"] <= an["with_floor"] < 0.2, "and the amplitude a beat needs there, in closed form, is beside it",
          f"{an['amplitude']:.1%} in the noise, {an['with_floor']:.1%} with the background's own flicker" if an else "none")
    check(flicker.sliced(use, {b: (0, n) for b in bgs}, bgs, fps, [], 1000.0, 0.8 * fps / 2) is None,
          "with no codec line in the band there is no slice to plant in", "")


def test_the_amplitude_a_beat_needs_in_closed_form():
    """The completeness in closed form (`analytic`, 2026-10-17; the information-theory survey's D6): from the error
    exponent of the test between noise and noise with a sinusoid in it, the amplitude a beat needs to be heard three
    times in four, given the noise, the frames and the band's look-elsewhere. More frames, a fainter beat; the
    background's own flicker, where it is the larger, sets it; and how long a clip must be for a beat of 10 %."""
    print("\nflicker: the amplitude a beat needs, in closed form")
    from mcdonald import flicker
    fps = 30.0
    a60, a240 = flicker.analytic(0.03, 60, fps, 12.0), flicker.analytic(0.03, 240, fps, 12.0)
    check(a240["amplitude"] < a60["amplitude"] < 3 * a240["amplitude"], "four times the frames, a beat about half as strong",
          f"{a60['amplitude']:.2%} over 60 frames, {a240['amplitude']:.2%} over 240")
    hi = flicker.analytic(0.03, 60, fps, 12.0, floor=0.05)
    check(abs(hi["with_floor"] - flicker.ABOVE * 0.05) < 1e-9 and hi["amplitude"] == a60["amplitude"],
          "where the background's own flicker is the larger, ABOVE times it is what a beat needs", f"{hi['with_floor']:.1%}")
    s = flicker.analytic(0.1, 60, fps, 12.0)["seconds_for"]
    check(s["0.05"] is not None and s["0.2"] is not None and s["0.05"] > s["0.1"] >= s["0.2"] >= flicker.MIN_FRAMES / fps,
          "and the fainter the beat, the longer the clip it needs: in 10 % noise a beat of 5 % takes seconds more than one of 10", str(s))


class _Held(_Shown):
    """_Shown, but the video carries a new picture only every `hold` frames and repeats it between (a clip of 10
    pictures a second shown at 30 fps, PR34): frame n shows the picture of the first frame of its hold, the point
    where it was then."""

    def __init__(self, level, hold, v=(0.37, 0.21), width=1.0):
        super().__init__(level, v, width)
        self.hold = hold

    def shown(self, n):
        return 1 + ((n - 1) // self.hold) * self.hold

    def at(self, j, n):
        return super().at(j, self.shown(n))

    def rgb(self, n):
        return super().rgb(self.shown(n))


def test_a_video_that_holds_its_pictures_does_not_beat_at_its_cadence():
    """PR34 (2026-10-11): a clip of 10 pictures a second shown at 30 fps, each held for three frames. The object's
    brightness changes once a picture, so its curve steps every three frames, and the stage heard "a beat at 5.02 Hz
    (and at 10.03, its double), 31% of its brightness, 6 of 8 windows": the hold cadence and its half. A point whose
    brightness is new and random on each of 50 pictures, held three frames (the steps alone do not make PR34's line:
    holding puts a zero in the spectrum at the picture rate; what made it there is the encoder's, and is not drawn
    here): the stage finds the held frames, carries the picture rate (about 10 a second), hears beats only below TOP
    of its Nyquist frequency -- 4 Hz -- and finds no beat. A real beat of 3 Hz in a video of 15 pictures a second (PR44, held two frames) is still a beat, at 3 Hz."""
    print("\nflicker: a video that holds its pictures")
    from mcdonald import flicker
    rng = np.random.default_rng(34)
    level = np.repeat(1 + 0.2 * rng.normal(size=60), 3)[:152]            # a new brightness each picture, held 3 frames
    clip = _Held(np.r_[level[:1], level], hold=3, width=1.5)
    track = {n: clip.at(0, n) for n in range(1, 151)}
    raw = flicker.curves(clip, {"object": track}, list(range(1, 151)))
    trap = flicker.peak(raw["object"], clip.fps)
    found = flicker.measure(clip, {"object": track}, say=lambda *a: None)
    f = found.fields
    pic = f.get("pictures") or {}
    check(abs(pic.get("held", 0) - 2 / 3) <= 0.05 and abs(pic.get("rate", 0) - clip.fps / 3) <= 0.6,
          "two frames in three are found held, and the picture rate is a third of the frame rate", str(pic))
    check(abs(pic.get("top_hz", 0) - flicker.TOP * clip.fps / 6) <= 0.3 and f["beats"] is not True
          and all(not w["passes"] or w["hz"] <= pic["top_hz"] for w in f["windows"].get("object", [])),
          "a beat is heard only up to TOP of the picture rate's Nyquist frequency (4 Hz), and none is",
          f"curve's strongest {trap['hz']:.2f} Hz {trap['amplitude']:.1%}; heard up to {pic.get('top_hz', 0):.1f} Hz; "
          f"{str(f.get('finding'))[:90]}")
    t = (np.arange(152) // 2) * 2 / clip.fps                              # 15 pictures a second, beating at 3 Hz
    slow = _Held(1 + 0.3 * np.sin(2 * np.pi * 3.0 * t), hold=2, width=1.5)
    g = flicker.measure(slow, {"object": {n: slow.at(0, n) for n in range(1, 151)}}, say=lambda *a: None).fields
    b = (g.get("beat") or {}).get("object") or {}
    check(g["beats"] is True and abs(b.get("hz", 0) - 3.0) <= 0.3 and abs(g["pictures"]["rate"] - clip.fps / 2) <= 0.6,
          "a real beat of 3 Hz at 15 pictures a second is still a beat, at 3 Hz", f"{g['pictures']}; {str(g.get('finding'))[:80]}")
    check(pic.get("cadence") is True and pic.get("every") == [2, 3] and g["pictures"].get("every") == [1, 2],
          "both are cadences, named by their slopes: 2 of every 3 frames repeat, and 1 of every 2",
          f"{pic.get('holds')} {pic.get('every')}; {g['pictures'].get('holds')} {g['pictures'].get('every')}")


def _word(kind, n, rng):
    """A held word of n frames (1: the frame repeats the one before): "cadence", 25 pictures a second on 30 (Svanstrom's
    helicopters, one frame in six); "misread", the same with one frame in a hundred read wrong; "random", as many held at
    random (PR149); "runs", held in runs of 2-6, about a fifth of the frames (a stall, an encoder skipping a still scene)."""
    if kind in ("cadence", "misread"):
        w = np.diff(np.floor(np.arange(n + 1) / 6 + 0.37)).astype(int)
        if kind == "misread":
            flip = rng.random(n) < 0.01
            w[flip] = 1 - w[flip]
        return w
    if kind == "random":
        return (rng.random(n) < 1 / 6).astype(int)
    w, i = np.zeros(n, int), 0
    while i < n:
        if rng.random() < 1 / 16:
            k = int(rng.integers(2, 7))
            w[i:i + k] = 1
            i += k
        else:
            i += 1
    return w


def _thumbs(w, rng):
    """Small pictures, each new and random where the word says fresh and the one before repeated where it says held."""
    out = [rng.integers(0, 256, (12, 16)).astype(np.uint8)]
    for held in w:
        out.append(out[-1].copy() if held else rng.integers(0, 256, (12, 16)).astype(np.uint8))
    return out


def test_held_pictures_are_tested_not_counted():
    """M3 (2026-10-29; the pure-mathematics survey's sections 2.1-2.2): a slower source on a faster frame grid holds frames
    in a balanced word -- any two windows of one length hold within one of each other -- and only that lowers the band's
    top. 300 frames at 30 a second, each a new random picture or the one before repeated: 25 pictures a second on 30, one
    held in six, is a cadence, "1 of every 6", at 25 pictures a second and the top 10 Hz -- and stays one with a frame in a
    hundred misread; as many held at random (PR149's holds), or in runs (a stall), are missing samples: the top stays the
    frame rate's 12 Hz, and every held frame is still handed to Lomb-Scargle as missing. Until 2026-10-29 all four lowered
    it (to 10 Hz here; PR149's to 9.3). An encoder holding every P frame and no I frame is balanced past the line; in a
    GOP whose length varies, the I frames foretell its holds and no cadence does, and its GOP names it the encoder's; in a
    regular GOP a cadence of the GOP's own period foretells them as well, and it stays a cadence (the side PR34's trap
    is on)."""
    print("\nflicker: held pictures tested, not counted (M3)")
    from mcdonald import flicker
    rng = np.random.default_rng(29)
    got = {}
    for kind in ("cadence", "misread", "random", "runs"):
        w = _word(kind, 300, rng)
        got[kind] = (w, flicker.pictures(_thumbs(w, rng), 30.0))
    w, c = got["cadence"]
    check(c["cadence"] is True and c["every"] == [1, 6] and abs(c["rate"] - 25.0) <= 0.2 and abs(c["top_hz"] - 10.0) <= 0.1,
          "25 pictures a second on 30: a cadence, 1 of every 6, the band's top 10 Hz",
          f"{c['holds']}, balance {c['balance']:.2f} (random words {c['balance_random']}), {c['every']}, {c['rate']:.2f}, {c['top_hz']:.2f} Hz")
    check(c["held_k"] == [int(i) + 1 for i in np.flatnonzero(w)], "the held frames are the word's, each a missing sample",
          f"{len(c['held_k'])} of {int(w.sum())}")
    m = got["misread"][1]
    check(m["cadence"] is True and abs(m["rate"] - 25.0) <= 0.5, "with one frame in a hundred misread, still a cadence near 25 a second",
          f"{m['holds']}, balance {m['balance']:.2f}, {m['rate']:.2f}")
    for kind, say in (("random", "at random"), ("runs", "in runs")):
        w, r = got[kind]
        check(r["held"] >= flicker.HELD_MIN and r["cadence"] is False and r["holds"] == kind and r["rate"] == 30.0
              and r["top_hz"] == flicker.TOP * 30.0 / 2 and r["held_k"] == [int(i) + 1 for i in np.flatnonzero(w)],
              f"as many held {say}: not a cadence -- the top stays the frame rate's 12 Hz, the held frames missing samples",
              f"{r['held']:.2f} held, {r['holds']}, balance {r.get('balance') or 0:.2f} (random words {r.get('balance_random')}), "
              f"top {r['top_hz']:.1f} Hz")
    check("not in a cadence" in flicker.said_pictures(got["random"][1]) and "in a cadence" in flicker.said_pictures(c),
          "and the stage says which", flicker.said_pictures(got["random"][1])[:90])
    gops = rng.integers(8, 13, 60)                       # a GOP of 8-12 frames, every P frame held, every I frame new
    types = "".join("I" + "P" * (g - 1) for g in gops)[:500]
    w = np.array([0 if t == "I" else 1 for t in types[1:]])
    e = flicker.cadence(w, 30.0, types=types)
    check(e["balance"] >= flicker.BALANCED and e["holds"] == "encoder" and e["cadence"] is False and e["places"]["I"] == 0.0
          and e["places"]["misses_places"] < e["places"]["misses_cadence"],
          "every P frame held in a GOP of 8-12 frames: balanced, but the I frames foretell the holds and no cadence does -- "
          "the encoder's", f"balance {e['balance']:.2f}, {e['holds']}, misses {e['places']['misses_places']} against "
          f"{e['places']['misses_cadence']}")
    types = "IPPPP" * 80
    w = (np.arange(1, 400) % 5 != 0).astype(int)
    w[[35, 115, 205, 290, 330]] = 0                       # five P frames new, at the first place after an I frame
    s = flicker.cadence(w, 60.0, types=lambda: types)
    check(s["holds"] == "cadence" and s["places"]["I"] == 0.0 and s["places"]["misses_places"] == s["places"]["misses_cadence"] == 5,
          "the same in a GOP of 5 frames: a cadence of 4 in every 5 foretells it as well as the GOP does -- kept a cadence",
          f"{s['holds']}, {s['places']}")
    check(flicker.every(0.2, 3000) == (1, 5) and flicker.every(1 - 25 / (30000 / 1001), 300) == (1, 6)
          and flicker.every(1 - 25 / (30000 / 1001), 3000) is None and flicker.every(14 / 30, 300) == (7, 15),
          "the slope's continued fraction: 23.976 on 29.97 is 1 of every 5; 25 on 29.97 is 1 of every 6 over 10 s and no "
          "short period over 100 s (it repeats over 1,200 frames); 16 on 30 is 7 of every 15")


def test_a_words_balance_does_not_jump_at_an_exact_fraction():
    """BALANCED's null (2026-10-30, method section 35). "Within one of a L" left a word whose a L is whole the single count
    a L, so 10 pictures a second on 30 read 0.78 where its share was exactly 2/3 and 0.90 one frame off it (DOD_110982722:
    none of 24 windows at exactly 2/3 a cadence, 40 of the 56 beside them; PR34's one window under the line was one of
    these). The two whole counts about a L are read now: where a L is whole, it and its better neighbour. A word with
    no whole a L reads as it did."""
    print("\nflicker: a word's balance does not jump at an exact fraction")
    from mcdonald import flicker
    rng = np.random.default_rng(30)
    w = np.array([1, 1, 0] * 100)                        # pictures landing a frame off: the share stays exactly 2/3
    for i in rng.choice(np.arange(2, 295, 3), 32, replace=False):
        w[i], w[i + 1] = w[i + 1], w[i]
    off = w.copy()
    off[np.flatnonzero(w == 0)[50]] = 1                  # the same word, one frame more held
    old = lambda v, L: float(np.mean(np.abs(np.convolve(v, np.ones(L), "valid") - v.mean() * L) < 1.0))
    exact, near = flicker.least_balance(w), flicker.least_balance(off)
    check(w.mean() == 2 / 3 and min(old(w, L) for L in flicker.BALANCE_L) < flicker.BALANCED <= exact and abs(exact - near) <= 0.03,
          "10 pictures a second on 30, its share exactly 2/3: read alike with one frame more held, and past the line",
          f"{exact:.3f} and {near:.3f}; the single count read {min(old(w, L) for L in flicker.BALANCE_L):.3f}")
    r = (rng.random(300) < 0.41).astype(int)
    r[:2] = [1, 0]
    while any(abs(r.mean() * L - round(r.mean() * L)) < 1e-9 for L in flicker.BALANCE_L):
        r[int(rng.integers(2, 300))] ^= 1
    check(all(abs(flicker.balance(r, L) - old(r, L)) < 1e-12 for L in flicker.BALANCE_L), "a word with no whole a L reads as it did",
          f"share {r.mean():.3f}")
    check(flicker.least_balance(np.array([1, 1, 0] * 100)) == 1.0 and flicker.least_balance(np.array([1, 0] * 150)) == 1.0,
          "a mechanical word reads 1 at an exact fraction, as it did", "")


def test_the_line_keeps_its_false_alarms():
    """BALANCED's null (2026-10-30, method section 35), at the cell that sets the line: frames held in runs of mean two with one
    fresh frame between them, a share of 2/3 that no gate of random words stops. 4.75 % of 40,000 such words of 60 frames
    pass 0.85 (7.1 % pass 0.84), so 0.85 is the least line that holds 5 %; 0.7 % at 120 frames; none from 300. And the
    second gate: random words of share 0.1 pass the line alone at 60 frames, 2.1 % of them, and none with it."""
    print("\nflicker: the balance line keeps its false alarms")
    from mcdonald import flicker
    rng = np.random.default_rng(2030)

    def held_in_runs(n):
        v, at = np.ones(n, int), np.cumsum(rng.geometric(0.5, n) + 1)
        v[at[at < n]] = 0
        return v

    for n, most, rate in ((60, 0.056, 0.0475), (120, 0.012, 0.007), (300, 0.0, 0.0)):
        got = float(np.mean([flicker.least_balance(held_in_runs(n)) >= flicker.BALANCED for _ in range(2000)]))
        k = int(round(got * 2000))
        if most > 0:                                 # the rate measured on 40,000 words (the docstring), its zone over these 2,000
            traffic.rate(check, f"words held in runs, {n} frames: about {rate:.2%} past the line, as on 40,000 words", k, 2000, rate,
                         f"{got:.2%} of 2,000 (at most {most:.1%} before E20)")
        else:
            check(k == 0, f"words held in runs, {n} frames: none past the line", f"{got:.2%} of 2,000")
    past = [w for w in ((rng.random(60) < 0.1).astype(int) for _ in range(2000)) if 0.1 <= w.mean() and flicker.least_balance(w) >= flicker.BALANCED]
    called = sum(flicker.cadence(w, 30.0)["cadence"] for w in past)
    check(len(past) >= 5 and called == 0, "random words of share 0.1, 60 frames: some pass the line alone, none the second gate as well",
          f"{len(past)} of 2,000 past the line, {called} past both")


class _HeldWhere(_Shown):
    """_Shown, the point beating at `hz` by `share`, on a video that repeats the picture before on the frames `held`
    says (frame n shows the last fresh frame's picture, the point where it was then)."""

    def __init__(self, held, hz, share, width=1.5):
        super().__init__(1 + share * np.sin(2 * np.pi * hz * np.arange(len(held) + 2) / (30000 / 1001)), width=width)
        self.fresh = [n for n in range(len(held) + 2) if n <= 1 or not held[n - 2]]

    def shown(self, n):
        return max(m for m in self.fresh if m <= n)

    def at(self, j, n):
        return super().at(j, self.shown(n))

    def rgb(self, n):
        return super().rgb(self.shown(n))


def test_a_beat_between_the_old_top_and_the_grids_is_heard_where_holds_are_missing_samples():
    """M3's report-changer, drawn: a point beating 30 % at 10.8 Hz on 150 frames at 29.97 a second, a sixth of the frames
    held. Held at random, they are missing samples: the band's top stays the frame grid's 12.0 Hz and the beat is heard
    there (until 2026-10-29 the holds lowered it to 10.0 Hz, and the stage said there was no beat of its own). Held one in
    six, a cadence of 25 pictures a second, the top is 10.0 Hz, and the same beat is above it."""
    print("\nflicker: a beat at 10.8 Hz with a sixth of the frames held, at random and in a cadence")
    from mcdonald import flicker
    rng = np.random.default_rng(1029)
    for kind in ("random", "cadence"):
        clip = _HeldWhere(_word(kind, 151, rng), 10.8, 0.3)
        f = flicker.measure(clip, {"object": {n: clip.at(0, n) for n in range(1, 151)}}, say=lambda *a: None).fields
        pic, b = f["pictures"], (f.get("beat") or {}).get("object") or {}
        if kind == "random":
            check(pic["cadence"] is False and abs(pic["top_hz"] - 11.99) <= 0.01 and f["beats"] is True and abs(b.get("hz", 0) - 10.8) <= 0.3,
                  "held at random: the top stays 12.0 Hz, and the beat at 10.8 Hz is heard",
                  f"{pic['held']:.2f} held, {pic['holds']}, top {pic['top_hz']:.2f}; {str(f.get('finding'))[:90]}")
        else:
            # (the finding's reason is the band's clause at its end since 2026-11-17; until then it read "it holds
            # pictures in a cadence (...) and carries 25.0 a second", and this check held the words "in a cadence")
            check(pic["cadence"] is True and abs(pic["top_hz"] - 9.99) <= 0.2 and f["beats"] is not True
                  and "is above the highest frequency a beat is listened for at in this video" in (f.get("finding") or "")
                  and "; a beat was listened for between 1.5 and 10.0 Hz only. Faster beats, up to the 12.0 Hz this frame rate "
                      "could carry, were not listened for." in (f.get("finding") or "")
                  and "in a steady pattern (1 of every 6), so the picture is new only 25.0 times a second" in (f.get("finding") or ""),
                  "held in a cadence of 25 a second: the top is 10.0 Hz, and the beat above it is not heard",
                  f"{pic['holds']}, top {pic['top_hz']:.2f}; {str(f.get('finding'))[:110]}")


def test_a_beat_is_not_heard_near_the_frame_rates_limit():
    """PR27 (2026-10-11): six windows passed at 13.5 Hz, 0.9 of the 15-Hz Nyquist frequency, on frame-to-frame noise
    with no rhythm in the curve. A beat is heard only up to TOP of the Nyquist frequency (12 Hz at 30 fps): a point
    beating 30% at 13.5 Hz is not called a beat, and the finding says why; the same at 6 Hz is."""
    print("\nflicker: a beat near the frame rate's limit")
    from mcdonald import flicker
    hi = _Beating([(13.5, 0.3, 0.0)])
    f = flicker.measure(hi, {"member 0": {n: hi.at(0, n) for n in range(1, 151)}}, say=lambda *a: None).fields
    check(f["beats"] is False and "above the highest frequency" in f["finding"] and not any(
              w["passes"] for w in f["windows"]["member 0"]),
          "30% at 13.5 Hz: above the highest frequency heard (12 Hz), and no window passes", str(f["finding"])[:110])
    lo = _Beating([(6.0, 0.3, 0.0)])
    g = flicker.measure(lo, {"member 0": {n: lo.at(0, n) for n in range(1, 151)}}, say=lambda *a: None).fields
    check(g["beats"] is True and abs(g["beat"]["member 0"]["hz"] - 6.0) <= 0.3 and g["pictures"]["held"] < 0.1,
          "30% at 6 Hz, every frame a new picture: a beat, at 6 Hz", str(g.get("finding"))[:80])


def test_a_brightness_that_only_wanders_is_not_a_beat():
    """PR23's other trap, and every clip's: a curve taken against its 0.5-s running mean keeps little under 2 Hz,
    so a brightness that only wanders slowly comes out peaked just above that (64% of random walks put through
    the stage's steps peak at 1.5-2.5 Hz), and against a quiet background the peak stands far over the
    apertures beside it. A point whose brightness wanders by 4% a frame: no beat. The same wander with a beat
    of 12% at 6 Hz on it: a beat, at 6 Hz."""
    print("\nflicker: a wander is not a beat; a beat on a wander is")
    from mcdonald import flicker
    walk = 1.0 + np.cumsum(np.random.default_rng(3).normal(0, 0.04, 152))
    walk /= walk.mean()
    clip = _Shown(walk, width=2.0)
    track = {n: clip.at(0, n) for n in range(1, 151)}
    f = flicker.measure(clip, {"object": track}, say=lambda *a: None).fields
    p = f["curves"]["object"]
    check(walk.min() > 0.3 and p["amplitude"] >= flicker.ABOVE * f["noise_floor"] and f["beats"] is False
          and "only wanders slowly" in f["finding"],
          "a wandering brightness peaks far over the background beside it, and is no beat: no more than its drift",
          f"{p['hz']:.2f} Hz, {p['amplitude']:.1%} against {f['noise_floor']:.1%}; {p['over_drift']:.1f} times its drift, "
          f"{p['drift_needed']:.1f} needed")
    n = np.arange(152)
    both = _Shown(walk * (1 + 0.12 * np.sin(2 * np.pi * 6.0 * n / _Beating.fps)), width=2.0)
    g = flicker.measure(both, {"object": track}, say=lambda *a: None).fields
    b = (g.get("beat") or {}).get("object")
    check(g["beats"] is True and b is not None and abs(b["hz"] - 6.0) <= 0.3,
          "a beat of 12% at 6 Hz on the same wander is a beat, at 6 Hz", str(g.get("finding"))[:100])
    rng = np.random.default_rng(12)                       # the test's own promise: one in a hundred
    walks = [100 + np.cumsum(rng.normal(0, 1, 120)) + rng.normal(0, 1, 120) for _ in range(40)]
    passed = sum(flicker.drift(w, 30.0)["passes"] for w in walks)
    traffic.rate(check, "40 random walks with grain: the drift test passes about 1 in 100", passed, 40, 0.01,
                 f"{passed} passed (at most 2 before E20)")


def test_a_beat_is_not_its_own_double_nor_the_edge_of_the_band():
    """PR23's windows (2026-10-09): each 2-s window found the "half" of its strongest on the strongest's own
    flank -- at 2 Hz the half is looked for within a resolution of the peak -- and named fundamentals under the
    1.5 Hz the band starts at. And WA9ONY-5, a pico balloon whose payload swings about once a second: its
    strongest was the band's first frequency, 1.53 Hz, with the spectrum still rising below it, and was read as
    a beat. A point beating at 2.4 Hz: 2.4 Hz, no double, no window naming a fundamental under the band. A curve
    swinging at 0.8 Hz: its strongest is only the band's edge; one beating at 3 Hz is a peak."""
    print("\nflicker: no double on the flank, no beat at the band's edge")
    from mcdonald import flicker
    one = _Beating([(2.4, 0.25, 0)])
    f = flicker.measure(one, {"object": {n: one.at(0, n) for n in range(1, 151)}}, say=lambda *a: None).fields
    b = f["beat"]["object"]
    wins = f["windows"]["object"]
    check(f["beats"] is True and abs(b["hz"] - 2.4) <= 0.2 and b["double_hz"] is None
          and wins and all(w["fundamental_hz"] >= flicker.LOW and w["fundamental_hz"] == w["hz"] for w in wins),
          "a beat at 2.4 Hz: 2.4 Hz, no double, and no window names its own flank as the fundamental",
          f"{b['hz']:.2f} Hz, double {b['double_hz']}; windows' fundamentals {sorted({round(w['fundamental_hz'], 2) for w in wins})}")
    t = np.arange(150) / 30.0
    grain = np.random.default_rng(4).normal(0, 1, 150)
    slow = flicker.peak(1000 * (1 + 0.3 * np.sin(2 * np.pi * 0.8 * t)) + grain, 30.0)
    fast = flicker.peak(1000 * (1 + 0.2 * np.sin(2 * np.pi * 3.0 * t)) + grain, 30.0)
    check(slow["edge"] and slow["hz"] <= flicker.LOW + flicker.LOBE * slow["resolution_hz"] and not fast["edge"]
          and abs(fast["hz"] - 3.0) < 0.2,
          "a swing at 0.8 Hz: its strongest, a side lobe just inside the band, is only the band's edge; a beat at 3 Hz is a peak",
          f"{slow['hz']:.2f} Hz edge={slow['edge']}; {fast['hz']:.2f} Hz edge={fast['edge']}")


class PlantedClip:
    """What the linker asks of a Clip -- n0, n1, W, H, fps, rgb(n), grey(n) -- with a
    disc on a known path, there on the frames in `seen`, and a brighter disc that
    never moves, for the linker to be tempted by. Module level, because it goes
    to the detector's processes by pickle."""
    W, H, n0, fps = 540, 300, 1, 30000 / 1001
    P0, RADIUS, DECOY, CONTRAST = (80.0, 80.0), 9.0, (120.0, 230.0), 120

    def __init__(self, v=(41.0, 6.0), n1=24, seen=range(1, 11)):
        from scipy import ndimage
        self.V, self.n1, self.seen = v, n1, set(seen)
        rng = np.random.default_rng(7)
        self._sky = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 6.0) * 80 + 60
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def truth(self, n):
        return self.P0[0] + self.V[0] * (n - 1), self.P0[1] + self.V[1] * (n - 1)

    def grey(self, n):
        yy, xx = self._yx
        g = self._sky + 250 * (np.hypot(xx - self.DECOY[0], yy - self.DECOY[1]) <= self.RADIUS)
        if n in self.seen:
            x, y = self.truth(n)
            g = g + self.CONTRAST * (np.hypot(xx - x, yy - y) <= self.RADIUS)
        return g.astype(np.float32)

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)


class TwoPlanted(PlantedClip):
    """A video with more than one object in it: PlantedClip's disc, and a second that comes in later
    from the right, lower down and slower, going the other way. `truth2(n)` is the second's centre;
    it is there on the frames in `SEEN2`."""
    P2, V2, SEEN2 = (470.0, 190.0), (-30.0, -3.0), range(6, 22)

    def truth2(self, n):
        return self.P2[0] + self.V2[0] * (n - 6), self.P2[1] + self.V2[1] * (n - 6)

    def grey(self, n):
        g = super().grey(n)
        if n in self.SEEN2:
            yy, xx = self._yx
            x, y = self.truth2(n)
            g = g + self.CONTRAST * (np.hypot(xx - x, yy - y) <= self.RADIUS)
        return g.astype(np.float32)


class TurningClip:
    """PR169 drawn (2026-11-22): a bright spot 7 px wide that flies right at 6 px a frame, slows to a third of a
    pixel a frame as it turns through a right angle (frames `a` to `a + turn`), and flies down. Find's chains are
    of constant velocity and its residual is blind to what is slow, so the spot is found twice, before the turn and
    after it. `truth(n)` is its centre. On the frames in `gone` it is not drawn: one thing leaves and another comes.
    With `jump` = (frame, dx, dy) it is drawn that far to the side from that frame on."""
    W, H, n0, fps = 540, 300, 1, 30000 / 1001
    RADIUS, CONTRAST, SPEED = 3.0, 120, 6.0

    def __init__(self, n1=70, a=25, turn=15, gone=(), jump=None):
        from scipy import ndimage
        self.n1, self.gone, self.jump = n1, set(gone), jump
        rng = np.random.default_rng(7)
        self._sky = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 6.0) * 80 + 60
        self._yx = np.mgrid[0:self.H, 0:self.W]
        p, self.path = np.array([60.0, 80.0]), {}
        for n in range(1, n1 + 1):
            self.path[n] = (float(p[0]), float(p[1]))
            u = min(max((n - a) / turn, 0.0), 1.0)
            ang = 0.5 * np.pi * u
            p = p + self.SPEED * (1.0 - 0.95 * np.sin(np.pi * u)) * np.array([np.cos(ang), np.sin(ang)])

    def truth(self, n):
        x, y = self.path[n]
        if self.jump and n >= self.jump[0]:
            x, y = x + self.jump[1], y + self.jump[2]
        return x, y

    def grey(self, n):
        g = self._sky
        if n not in self.gone:
            yy, xx = self._yx
            x, y = self.truth(n)
            g = g + self.CONTRAST * np.exp(-0.5 * ((xx - x) ** 2 + (yy - y) ** 2) / (self.RADIUS / 1.5) ** 2)
        return g.astype(np.float32)

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)


class BodyClip:
    """A helicopter drawn (the Find benchmark's development part, 2026-11-28: ten helicopters and an airplane listed
    as several rows at once): a dark body 18 px across and a dark spot 7 px across, 34 px behind it, joined by a dark
    boom 3 px wide, all of it crossing a textured sky at (3, 0.5) px a frame. With `apart` the boom is left out: two
    dark spots that fly together with sky between them, two birds side by side. `truth(n)` is the body's centre,
    `tail(n)` the spot's."""
    W, H, n0, fps = 540, 300, 1, 30000 / 1001
    CONTRAST, V, TAIL = -110.0, (3.0, 0.5), (-34.0, -4.0)

    def __init__(self, n1=60, apart=False):
        from scipy import ndimage
        self.n1, self.apart = n1, apart
        rng = np.random.default_rng(5)
        self._sky = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 6.0) * 60 + 150
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def truth(self, n):
        return 120.0 + self.V[0] * (n - 1), 140.0 + self.V[1] * (n - 1)

    def tail(self, n):
        x, y = self.truth(n)
        return x + self.TAIL[0], y + self.TAIL[1]

    def grey(self, n):
        from scipy import ndimage
        yy, xx = self._yx
        (x, y), (tx, ty) = self.truth(n), self.tail(n)
        on = (np.hypot(xx - x, yy - y) <= 9.0) | (np.hypot(xx - tx, yy - ty) <= 3.5)
        if not self.apart:                          # the boom: within 1.5 px of the segment from the body to the spot
            u = np.clip(((xx - x) * (tx - x) + (yy - y) * (ty - y)) / ((tx - x) ** 2 + (ty - y) ** 2), 0.0, 1.0)
            on |= np.hypot(xx - (x + u * (tx - x)), yy - (y + u * (ty - y))) <= 1.5
        return (self._sky + self.CONTRAST * ndimage.gaussian_filter(on.astype(float), 0.7)).astype(np.float32)

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)


class StreakClip(PlantedClip):
    """PR43 drawn (2026-09-27): a small bright thing crossing 20 px a frame over textured ground with bright
    specks, smeared into a dash 16 px long and 3 px across along its motion. No spot size holds it; its
    motion does. `truth(n)` is the dash's centre."""
    W, H, n0, fps = 540, 300, 1, 30000 / 1001
    P0, V = (60.0, 70.0), (20.0, 5.0)

    def __init__(self, n1=30, seen=None):
        rng = np.random.default_rng(11)
        self.n1, self.seen = n1, set(seen if seen is not None else range(3, 25))
        self._ground = isotropic(self.H, self.W, scale=2.5) * 30 + 60
        yy, xx = np.mgrid[0:self.H, 0:self.W]
        for _ in range(140):                                          # rocks: the spots a disc filter finds everywhere
            x, y, r = rng.uniform(0, self.W), rng.uniform(0, self.H), rng.uniform(1.5, 3.0)
            self._ground = self._ground + rng.uniform(40, 120) * np.exp(-0.5 * ((xx - x) ** 2 + (yy - y) ** 2) / r ** 2)
        self._yx = (yy, xx)
        u = np.array(self.V) / np.hypot(*self.V)
        self._along, self._across = u, np.array([-u[1], u[0]])

    def grey(self, n):
        g = self._ground
        if n in self.seen:
            yy, xx = self._yx
            x, y = self.truth(n)
            dx, dy = xx - x, yy - y
            a, c = dx * self._along[0] + dy * self._along[1], dx * self._across[0] + dy * self._across[1]
            g = g + 70 * np.exp(-0.5 * (a / 6.0) ** 2 - 0.5 * (c / 1.3) ** 2)
        return g.astype(np.float32)


class LeavingClip(StreakClip):
    """PR43's last frames drawn (2026-10-30): the dash runs off the right of the picture after frame LAST; the frame after holds
    only a faint residue of the last dash, RESIDUE px behind where the dash was. With `repeat`, frame `repeat` repeats
    the one before it, as a capture's held frame does."""
    P0, V = (60.0, 70.0), (42.0, 10.0)
    LAST, RESIDUE = 12, 10.0

    def __init__(self, repeat=None):
        super().__init__(n1=20, seen=range(3, self.LAST + 1))
        self.repeat = repeat

    def grey(self, n):
        if n == self.repeat:
            return super().grey(n - 1)
        g = super().grey(n)
        if n == self.LAST + 1:
            yy, xx = self._yx
            x, y = np.array(self.truth(self.LAST)) - self.RESIDUE * self._along
            g = g + 26 * np.exp(-0.5 * ((xx - x) ** 2 + (yy - y) ** 2) / 2.2 ** 2)
        return g.astype(np.float32)


class SlowDisc(PlantedClip):
    """PR055's situation: a dark disc 24 px across that moves a pixel and a half a frame --
    less than its own width in the four frames the double difference spans."""
    P0, RADIUS, CONTRAST = (200.0, 120.0), 12.0, -150


class Crawler(PlantedClip):
    """Galileo flyer 1's situation (2026-09-29): a sky that holds still at 60 frames a second, and a
    bright spot 5 px across that crawls a third of a pixel a frame -- less than its own width in
    the four frames the double difference spans -- for the whole clip; and a second one 18 px from
    the top, inside the 30 px band a registered residual is not believed in. No decoy. `truth(n)`
    is the first's centre, `second(n)` the other's."""
    W, H, n0, fps = 540, 300, 1, 60.0
    P0, CONTRAST = (200.0, 150.0), 30                 # faint, as a bird far off is; drawn bright and clean on a drawn sky, a
    Q0, V2 = (400.0, 18.0), (-0.25, 0.0)              # crawler is the sharpest thing in it and `still_again` takes its motion

    def __init__(self, v=(0.3, 0.1), n1=150, noise=True):
        super().__init__(v=v, n1=n1, seen=range(1, n1 + 1))
        from scipy import ndimage
        rng = np.random.default_rng(3)
        # What stays on the sensor, at every scale a sensor has it: speckle, blobs of a few pixels, column stripes. A
        # sky drawn without it has nothing sharp in it but the crawler, whose motion `still_again` then takes for the
        # background's (the noise=False case, which its zero-peak guard is for).
        self._pattern = (rng.normal(0, 3.0, (self.H, self.W)) + ndimage.gaussian_filter(rng.normal(0, 1.0, (self.H, self.W)), 2.0) * 12.0
                         + np.tile(rng.normal(0, 2.0, self.W), (self.H, 1))) if noise else 0.0
        self._noise = rng.normal(0, 2.0, (n1 + 1, self.H, self.W)).astype(np.float32) if noise else None      # a Boson's, after HEVC

    def second(self, n):
        return self.Q0[0] + self.V2[0] * (n - 1), self.Q0[1] + self.V2[1] * (n - 1)

    def grey(self, n):
        yy, xx = self._yx
        g = self._sky + self._pattern + (self._noise[n] if self._noise is not None else 0.0)
        for x, y in (self.truth(n), self.second(n)):
            g = g + self.CONTRAST * np.exp(-0.5 * ((xx - x) ** 2 + (yy - y) ** 2) / 2.0 ** 2)
        return g.astype(np.float32)


class Clouded(PlantedClip):
    """A disc, and other things like it that come and go where it is not: `others` is
    {frame: [(x, y, contrast)]}, each drawn the disc's size."""

    def __init__(self, others, **kw):
        super().__init__(**kw)
        self.others = others

    def grey(self, n):
        g = super().grey(n)
        yy, xx = self._yx
        for x, y, c in self.others.get(n, []):
            g = g + c * (np.hypot(xx - x, yy - y) <= self.RADIUS)
        return g.astype(np.float32)


def _off(track, clip):
    return max(np.hypot(x - clip.truth(n)[0], y - clip.truth(n)[1]) for n, (x, y) in track.items())


def test_marks_become_a_track_that_stays_on_the_object():
    """autolink: from two hand marks to an automatic track. The object moves 41
    px a frame, faster than the linker's gate, is larger than the default
    scale, and is weaker than something else in the frame -- PR113's situation,
    each part of which once produced a track of the wrong thing or of nothing."""
    print("\nautolink: from two marks to a track")
    from mcdonald import autolink
    clip = PlantedClip()
    marks = {2: tuple(np.add(clip.truth(2), (1.5, -1.0))), 5: tuple(np.add(clip.truth(5), (-1.0, 2.0)))}
    steps = list(autolink.link_from_marks(clip, marks, procs=0, max_gap=6))
    L = steps[-1]
    check([s.stage for s in steps][:2] == ["masks", "scale"] and L.done, "it reports as it goes: masks, scale, linking, done",
          " > ".join(dict.fromkeys(s.stage for s in steps)))
    check(L.size is not None and L.size >= 15 and L.dark is False,
          "the scale comes from the marks: comparable to the object, not the default 9", f"{L.size:g} px, dark={L.dark}")
    rim = [max(dist) for d, s, dist in L.sweep if s == 5 and not d]
    check(bool(rim) and rim[0] <= 6.0,
          "and not simply the smallest that comes within tolerance: 5 px does, on the disc's rim",
          f"5 px: {rim[0]:.1f} px from the marks; chosen {L.size:g} px: {L.worst():.1f} px")
    check(sorted(L.track) == list(range(1, 11)),
          "linked back from the first mark to the object's first frame, and on from the last to its last",
          f"{min(L.track)}–{max(L.track)}, {len(L.track)} frames; the marks are on 2 and 5")
    check(_off(L.track, clip) < 1.0, "on the object in every frame, though it moves faster than the gate",
          f"worst {_off(L.track, clip):.2f} px")
    check(set(L.residuals) == {2, 5} and L.worst() < 3.0, "it says how far it sits from each hand mark",
          ", ".join(f"{n}: {d:.1f} px" for n, d in L.residuals.items()))
    check(set(L.arrivals) == {5} and L.arrivals[5] < 3.0,
          "and how far the link from one mark lands from the next, which it was not seeded from",
          f"{L.arrivals[5]:.1f} px")
    check(all(L.source[n] == "both" for n in range(2, 6)) and L.source[1] == "backward" and L.source[9] == "forward"
          and not L.disputed(), "between the marks the forward and backward links agree, frame for frame")
    # the important one. The decoy is the strongest candidate in every frame, and a linker
    # that has lost its object and starts again takes the strongest candidate
    near_decoy = [n for n, (x, y) in L.track.items() if np.hypot(x - clip.DECOY[0], y - clip.DECOY[1]) < 40]
    check(L.lost_at == 10 and L.lost_before is None and not near_decoy,
          "when the object goes it stops, rather than starting again on the brightest thing in the frame",
          f"lost after {L.lost_at}; searched {L.n_lo}–{L.n_hi}")
    plain = vf.link_track({n: vf.frame_candidates(clip, n, L.masks, None, L.size, L.dark, autolink.MIN_RESP)
                           for n in range(2, 20)}, 2, 19, (2, *marks[2]), vf.velocity_from_marks(marks), max_gap=6)
    on_decoy = [n for n, (x, y) in plain.items() if np.hypot(x - clip.DECOY[0], y - clip.DECOY[1]) < clip.RADIUS]
    check(bool(on_decoy), "which is what link_track alone does with the same candidates",
          f"on the decoy from frame {min(on_decoy) if on_decoy else None}")


def test_a_mark_after_a_loss_is_a_new_seed():
    """The object goes behind something for longer than the linker will wait. The
    track ends there, as it should. One more mark, after it comes out, and the
    track resumes -- forward from that mark and back toward the loss -- without
    the detector being run again on a frame it has already seen."""
    print("\nautolink: a mark after a loss")
    from mcdonald import autolink
    clip = PlantedClip(v=(14.0, 3.0), n1=30, seen=list(range(1, 9)) + list(range(19, 31)))
    masks, cache = vf.static_masks(clip), {}
    marks = {2: clip.truth(2), 5: clip.truth(5)}
    L = list(autolink.link_from_marks(clip, marks, masks=masks, size=15.0, procs=0, max_gap=6, cache=cache))[-1]
    check(sorted(L.track) == list(range(1, 9)) and L.lost_at == 8, "two marks: linked until it disappears, and lost there",
          f"{min(L.track)}–{max(L.track)}; {L.say[-40:]}")
    ran = len(cache)
    marks[22] = clip.truth(22)
    L = list(autolink.link_from_marks(clip, marks, masks=masks, size=15.0, procs=0, max_gap=6, cache=cache))[-1]
    check(sorted(L.track) == list(range(1, 9)) + list(range(19, 31)),
          "a third mark, after it reappears: the track resumes from it, both ways", f"{len(L.track)} frames")
    check(_off(L.track, clip) < 1.0, "on the object throughout", f"worst {_off(L.track, clip):.2f} px")
    check(L.arrivals.get(22, 0) is None and "does not reach the mark on frame 22" in L.say,
          "and it says the link from the mark before never reached that one, rather than joining them up")
    check(L.source[19] == "backward" and L.source[25] == "forward" and L.lost_at is None,
          "back from the new mark to where it came out, on from it to the end")
    check(len(cache) == 30 and ran < 30, "the detector ran on the new frames only", f"{ran} frames the first time, {len(cache)} in all")


def test_a_link_that_loses_the_object_does_not_take_the_next_thing_it_sees():
    """Jacob, 2026-09-22, on PR055: "The object is located correctly, but linking seemed to
    find a different track." Between the marks the link was on the disc to 2 px. Past the
    first mark and the last it went on looking while the disc was hidden in cloud, and the
    gate it looked in grew 12 px for every frame it had not seen it on -- 205 px after
    fifteen -- until a dark patch of cloud fell inside it, and it followed that. For a disc
    moving 2.5 px a frame. The gate now grows by a share of the object's own speed, and past
    the end marks the link waits END_GAP frames, not max_gap, before it says it is lost."""
    print("\nautolink: when the object goes, the link stops")
    from mcdonald import autolink
    V = (2.5, 0.5)
    path = lambda n: (100.0 + V[0] * (n - 1), 120.0 + V[1] * (n - 1))
    # dark cloud where the disc is not: 40 px beside its path before it comes and after it goes
    others = {n: [(path(n)[0] - 5.0, path(n)[1] - 40.0, -110)] for n in range(1, 9)}
    others.update({n: [(path(n)[0] + 5.0, path(n)[1] + 40.0, -110)] for n in range(34, 47)})
    clip = Clouded(others, v=V, n1=46, seen=range(11, 31))
    clip.P0, clip.RADIUS, clip.CONTRAST = path(1), 12.0, -150
    masks = vf.static_masks(clip)
    marks = {n: clip.truth(n) for n in (13, 18, 23, 28)}
    L = list(autolink.link_from_marks(clip, marks, masks=masks, size=15.0, dark=True, procs=0))[-1]
    cloud = [n for n, (x, y) in L.track.items() if any(np.hypot(x - a, y - b) < 12 for a, b, _ in others.get(n, []))]
    check(sorted(L.track) == list(range(11, 31)) and not cloud and _off(L.track, clip) < 1.5,
          "linked on the frames the disc is seen, and on none of the cloud beside where it went",
          f"{min(L.track)}–{max(L.track)}, {len(L.track)} frames; on the cloud: {cloud or 'none'}")
    check(L.lost_before == 11 and L.lost_at == 30 and "lost before frame 11" in L.say and "lost after frame 30" in L.say,
          "and it says where it lost the disc, going back and going on", L.say[-90:])
    check(autolink.gate_for(V)[1] < 1.0 and autolink.gate_for((142.0, 0.0)) == autolink.GATE,
          "the gate grows with the object's own speed, and never past link_track's own (PR113 is linked as before)",
          f"{autolink.gate_for(V)[1]:.2f} px a frame at 2.5 px a frame; {autolink.gate_for((142.0, 0.0))[1]:g} at 142")
    saved = autolink.SHARE, autolink.END_GAP, autolink.HOLD_MAX
    try:                                                    # the fix taken out: the test has to fail without it
        autolink.SHARE, autolink.END_GAP, autolink.HOLD_MAX = float("inf"), 40, float("inf")
        old = list(autolink.link_from_marks(clip, marks, masks=masks, size=15.0, dark=True, procs=0))[-1]
    finally:
        autolink.SHARE, autolink.END_GAP, autolink.HOLD_MAX = saved
    took = [n for n, (x, y) in old.track.items() if any(np.hypot(x - a, y - b) < 12 for a, b, _ in others.get(n, []))]
    check(bool(took), "which the gate it had before does not: it goes on along the cloud",
          f"on the cloud on {len(took)} frames, {min(took) if took else '-'}–{max(took) if took else '-'}")

    # PR149: between two marks the contact crosses a ship and the detector cannot see it. The link from each side
    # waited, its gate grew, and it took things 100-160 px off the path. Now the stretch stays a gap.
    F = (16.0, 3.0)
    fast = lambda n: (60.0 + F[0] * (n - 1), 100.0 + F[1] * (n - 1))
    ship = {n: [(fast(n)[0], fast(n)[1] + 80.0, -110)] for n in range(12, 20)}
    clip2 = Clouded(ship, v=F, n1=24, seen=list(range(1, 11)) + list(range(20, 25)))
    clip2.P0, clip2.RADIUS, clip2.CONTRAST = fast(1), 12.0, -150
    masks2 = vf.static_masks(clip2)
    L2 = list(autolink.link_from_marks(clip2, {n: clip2.truth(n) for n in (3, 8, 21, 24)}, masks=masks2, size=15.0, dark=True,
                                       procs=0))[-1]
    on_ship = [n for n, (x, y) in L2.track.items() if any(np.hypot(x - a, y - b) < 12 for a, b, _ in ship.get(n, []))]
    check(sorted(L2.track) == list(range(1, 11)) + list(range(20, 25)) and not on_ship and _off(L2.track, clip2) < 1.5,
          "where it cannot be seen between two marks, the link leaves a gap rather than taking what is beside the path",
          f"{len(L2.track)} frames; on what is beside it: {on_ship or 'none'}")
    check(L2.arrivals.get(21) is not None and L2.arrivals[21] < 2.0,
          "and where it comes out again on its path, the link from one side still reaches the mark on the other",
          f"{L2.arrivals[21]:.1f} px" if L2.arrivals.get(21) is not None else "it does not")
    try:                                                    # both fixes out: the gate's growth, and (2026-11-09) its cap
        autolink.SHARE, autolink.HOLD_MAX = float("inf"), float("inf")
        old2 = list(autolink.link_from_marks(clip2, {n: clip2.truth(n) for n in (3, 8, 21, 24)}, masks=masks2, size=15.0,
                                             dark=True, procs=0))[-1]
    finally:
        autolink.SHARE, autolink.HOLD_MAX = saved[0], saved[2]
    took = [n for n, (x, y) in old2.track.items() if any(np.hypot(x - a, y - b) < 12 for a, b, _ in ship.get(n, []))]
    check(bool(took), "which, again, the gate it had before does not", f"on what is beside the path on frames {took}")


class _Specked(PlantedClip):
    """PR148's case: an object answering the detector more weakly than 40 specks of texture
    in every frame, which come and go frame to frame -- it is never among the 25 strongest."""

    def __init__(self, **kw):
        super().__init__(v=(12.0, 3.0), n1=24, seen=range(1, 25), **kw)
        self.specks = {}
        for n in range(1, 25):                     # 40 a frame, none within 45 px of the object (on it, or in its ring)
            at = np.random.default_rng(100 + n).uniform(40, [500, 260], (120, 2))
            self.specks[n] = at[np.hypot(*(at - self.truth(n)).T) > 45][:40]

    CONTRAST = 60

    def grey(self, n):
        yy, xx = self._yx
        g = super().grey(n)
        for x, y in self.specks[n]:
            g = g + 160 * (np.hypot(xx - x, yy - y) <= self.RADIUS)
        return g.astype(np.float32)


def test_the_detector_the_link_is_given_and_how_it_chooses_its_size():
    """Three things found on 2026-09-22 and fixed on 2026-09-23 (Next 1d): the detector stopped
    at the first spot in the band at the edge of the frame, and every weaker one went with it;
    a mark off the object's centre held the choice of size on a small one; and an object weaker
    than 25 specks of texture was never linked (PR148). Each is checked with its fix taken out."""
    print("\nthe detector's spots at the edge, the choice of size, and a weak object between marks")
    from mcdonald import autolink
    g = np.full((200, 300), 50.0)
    yy, xx = np.mgrid[0:200, 0:300]
    for x, y, a in [(8, 100, 250)] + [(60 + 40 * i, 60 + 30 * (i % 3), 120) for i in range(5)]:
        g += a * (np.hypot(xx - x, yy - y) <= 4)
    got = vf.source_candidates(g, np.zeros(g.shape, bool), 9.0)
    check(len(got) == 5, "a strong spot in the band at the edge is left out, and the five weaker ones are all found",
          f"{len(got)} spots (the stop at the first spot in the band found none)")
    every = vf.source_candidates(g, np.zeros(g.shape, bool), 5.0, n_max=None, min_resp=5.0)
    check(every[:5] == vf.source_candidates(g, np.zeros(g.shape, bool), 5.0, n_max=5, min_resp=5.0),
          "every spot, n_max=None: the strongest found exactly as with a limit, and first", f"{len(every)} spots")

    clip = PlantedClip()
    masks = vf.static_masks(clip)
    marks = {3: (clip.truth(3)[0] + 4, clip.truth(3)[1]), 8: (clip.truth(8)[0] + 4, clip.truth(8)[1])}
    L = list(autolink.link_from_marks(clip, marks, masks=masks, procs=0))[-1]
    was = autolink.STRONGER
    autolink.STRONGER = float("inf")
    try:
        L0 = list(autolink.link_from_marks(clip, marks, masks=masks, procs=0))[-1]
    finally:
        autolink.STRONGER = was
    check(L.size == 15.0 and _off(L.track, clip) < 1.0 and L0.size == 9.0,
          "marks 4 px off the disc's centre: the size that answers most strongly (15), whose spot is on the centre, "
          "not the smaller one nearer the marks (9, the choice before)", f"{L.size} ({_off(L.track, clip):.1f} px); before {L0.size}")

    sp = _Specked()
    masks = vf.static_masks(sp)
    marks = {4: sp.truth(4), 20: sp.truth(20)}
    L = list(autolink.link_from_marks(sp, marks, masks=masks, procs=0, size=15.0))[-1]
    on = [n for n in range(4, 21) if n in L.track and np.hypot(*np.subtract(L.track[n], sp.truth(n))) < 2]
    was = autolink.NEAR
    autolink.NEAR = 0.0
    try:
        L0 = list(autolink.link_from_marks(sp, marks, masks=masks, procs=0, size=15.0))[-1]
    finally:
        autolink.NEAR = was
    on0 = [n for n in range(4, 21) if n in L0.track and np.hypot(*np.subtract(L0.track[n], sp.truth(n))) < 2]
    check(len(on) == 17 and _off(L.track, sp) < 2.0 and len(on0) < 5,
          "an object weaker than 40 specks a frame is linked between its marks, from the spots near their path",
          f"{len(on)} of 17 frames on it; with the 25 strongest only, {len(on0)}")


def test_where_the_two_links_disagree_the_frame_is_flagged():
    """Candidates by hand, no detector. The object is missed on frame 4, where
    there is only something 8 px off its path; a forward link takes that and is
    carried along a false branch for two more frames, while the backward link,
    coming from the far mark, stays on the path. Neither is privileged. The
    frames are flagged for a person to look at."""
    print("\nautolink: disputed frames")
    from mcdonald import autolink
    path = {n: (10.0 * n, 100.0) for n in range(1, 10)}
    cands = {n: [(*path[n], 50.0)] for n in path}
    cands[4] = [(40.0, 108.0, 50.0)]
    for n in (5, 6):
        cands[n].append((10.0 * n, 108.0, 50.0))
    marks = {1: path[1], 9: path[9]}
    track, source, arrivals, _, _ = autolink.assemble(cands, marks, 1, 9)
    disputed = sorted(n for n, how in source.items() if how == "disputed")
    check(disputed == [5, 6], "the frames where the two disagree are flagged", f"{disputed}")
    check(source[4] == "both" and track[4] == (40.0, 108.0), "not the one where both took the only candidate there was")
    check(track[5] == (50.0, 108.0) and track[6] == path[6], "each disputed frame keeps the version from the nearer mark",
          f"5: {track[5]}, 6: {track[6]}")
    check(arrivals[9] == 0.0 and all(source[n] == "both" for n in (1, 2, 3, 7, 8, 9)), "and the rest is agreed")


def test_a_link_that_cannot_find_the_object_says_so():
    print("\nautolink: refusing")
    from mcdonald import autolink
    clip = PlantedClip()
    marks = {2: clip.truth(2), 5: clip.truth(5)}
    masks = vf.static_masks(clip)
    far = {n: (x + 20.0, y) for n, (x, y) in marks.items()}      # marks beside the object, not on it
    L = list(autolink.link_from_marks(clip, far, masks=masks, sizes=(5, 9, 15, 21), procs=0))[-1]
    check(L.done and not L.track and "Nothing was linked" in L.say,
          "marks with no candidate under them at any scale link nothing", L.say[:70])
    check(len(L.sweep) == 8 and "closest" in L.say, "and it says how close each scale came",
          L.say[L.say.index("closest"):][:60] if "closest" in L.say else "")
    check("Neither the first mark nor the last" in L.say, "and that neither end mark has anything under it")
    one = {2: marks[2], 5: far[5]}                                # PR055: nine good marks, and a last one where the disc had gone
    L1 = list(autolink.link_from_marks(clip, one, masks=masks, sizes=(5, 9, 15, 21), procs=0))[-1]
    check(not L1.track and "The mark on frame 5 is the one" in L1.say and "delete that mark and link again" in L1.say,
          "one end mark with nothing under it links nothing too -- and it says which mark, and what to do about it", L1.say[-150:])
    polled = []
    L = list(autolink.link_from_marks(clip, marks, masks=masks, size=21.0, procs=0,
                                      stop=lambda: polled.append(1) or len(polled) >= 3))[-1]
    check(L.done and L.stopped and "stopped" in L.say and sorted(L.track) == [2, 3, 4],
          "it stops when asked, and keeps what it had", L.say[-32:])
    check(list(autolink.link_from_marks(clip, {}, procs=0))[-1].done, "and no marks is not an error")


class CrossingClip:
    """A small dark dot that crosses the whole picture on a curve, 2 to 4 px a frame, in at the top edge on frame 9 and out at the
    bottom: too slow for its width to be followed by its motion. Marked at both edges, as a person marks a crossing."""
    W, H, n0, n1, fps = 480, 240, 1, 140, 30.0

    def __init__(self):
        from scipy import ndimage
        self._sky = ndimage.gaussian_filter(np.random.default_rng(11).normal(0, 1, (self.H, self.W)), 5.0) * 102 + 150
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def truth(self, n):
        u = n - 10
        return 60 + 1.0 * u + 0.01 * u * u, 2 + 2.0 * u

    def grey(self, n):
        yy, xx = self._yx
        x, y = self.truth(n)
        g = self._sky - (60 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.8 ** 2)) if n >= 9 else 0)
        return np.clip(g + np.random.default_rng(n).normal(0, 1.5, g.shape), 0, 255).astype(np.float32)

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)


def test_an_end_mark_at_the_pictures_edge_is_passed_over():
    """A user's report of 2026-12-29 (IDEAS EM1, EM2; method section 196): an object marked where it enters the picture was
    not followed at all, because the spot size is judged on the first mark and the last, and no spot is looked for within
    three spot sizes of the edge."""
    print("\nautolink: an end mark at the picture's edge is passed over")
    import tempfile
    from mcdonald import autolink, propose
    clip = CrossingClip()
    none = np.zeros((clip.H, clip.W), bool)
    masks = dict(blocks=none, graphics=none, colour=True)

    def link(marks, **kw):
        return list(autolink.link_from_marks(clip, marks, masks=masks, procs=0, **kw))[-1]

    def at(*ns):
        return {n: clip.truth(n) for n in ns}

    def off(L):
        return max((float(np.hypot(L.track[n][0] - clip.truth(n)[0], L.track[n][1] - clip.truth(n)[1])) for n in L.track), default=None)
    cache = {}
    inner = link(at(18, 40, 70, 95, 115), cache=cache)
    one = link(at(10, 18, 40, 70, 95, 115), cache=cache)
    check(one.track and one.track == inner.track and off(one) < 1.5 and (one.size, one.dark) == (inner.size, inner.dark),
          "a first mark 2 px from the edge no longer stops the link: the same track as without that mark, on the object",
          f"{len(one.track)} frames, {off(one)} px at most")
    check(sorted(one.passed) == [10] and sorted(one.marks) == [18, 40, 70, 95, 115] and set(one.residuals) == set(one.marks)
          and one.n_lo > 10 and min(one.track) > 10,
          "the mark is no anchor and no frame at it or before it is looked at or said to be followed", str((one.passed, one.n_lo)))
    check("the mark on frame 10 was not used" in one.say and any("the mark on frame 10 was not used" in c for c in one.concerns())
          and list(one.to_dict()["marks_passed_over"]) == ["10"], "the summary, the concerns and --json name it", one.say[-260:])
    both = link(at(10, 12, 18, 40, 70, 95, 115, 125, 127), cache=cache)
    check(both.track and sorted(both.passed) == [10, 12, 125, 127] and off(both) < 1.5 and both.n_lo > 12 and both.n_hi < 125
          and "the marks on frames 10, 12, 125 and 127 were not used" in both.say,
          "two marks at each edge: the choice goes inward until it finds a size, and says all four", both.say[-260:])
    check(inner.passed == {} and "not used" not in inner.say and "marks_passed_over" not in inner.to_dict(),
          "marks that find a size have none passed over, and nothing new is said")
    with tempfile.TemporaryDirectory() as td:
        path = autolink.write_track_csv(f"{td}/t_autotrack.csv", both, "/nowhere/drawn.mp4", clip.fps)
        text = open(path, encoding="utf-8").read()
        check("# the marks on frames 10, 12, 125 and 127 were not used" in text and len(vf.read_track(path)) == len(both.track)
              and autolink.detector_of(path) == (both.size, both.dark), "the track file's header says it, and reads back")
    # only the band where no spot is looked for: an end mark anywhere else is never passed over
    x, y = clip.truth(65)
    wrong = {**at(10, 20, 50), 65: (x + 60, y - 50)}
    L = link(wrong, cache=cache)
    check(not L.track and "The mark on frame 10 is too close to the edge of the picture" in L.say and "delete it, and follow again" in L.say
          and "The mark on frame 65 has no spot near it" in L.say and "Neither" not in L.say,
          "a last mark beside the object still links nothing, and the message says of each end what is wrong with it", L.say[150:520])
    L = link({65: clip.truth(65), 80: (clip.truth(80)[0] - 60, 120.0)}, cache=cache)
    check(not L.track and not L.passed and "The mark on frame 80 is the one" in L.say and "edge" not in L.say,
          "nor is one in the open, where the message names it as before", L.say[150:400])
    L = link(at(10), cache=cache)
    check(not L.track and "mark the object farther in" in L.say, "a mark at the edge alone: mark it farther in", L.say[150:400])
    # with two marks only, none is passed over, so what joins two pieces by a link (`propose.marks_reach`) is asked as before
    keep = autolink.follow_by_motion

    def still(*a, **k):
        return "not tried"
        yield
    autolink.follow_by_motion = still
    try:
        L = link(at(10, 18), cache=cache)
        most = link(at(10, 12, 14, 40, 70), cache=cache)
        got = propose.marks_reach(clip, masks, at(10, 18), at(40, 50), procs=0, cache=cache)
    finally:
        autolink.follow_by_motion = keep
    check(not L.track and not got["joined"], "two marks must stay: a link from two, one at the edge, is not made", L.say[150:330])
    check(not most.track and not most.passed and "The marks on frames 10 and 12 were passed over" in most.say
          and "The mark on frame 14 is too close to the edge" in most.say,
          "and half the marks must stay: with three of five at the edge nothing is linked, and all three are named", most.say[150:460])
    # a weak spot right under a mark counts only where both ends have one: the other end's fault is not said of it
    found = {(1, s, d): [] for s in map(float, autolink.SIZES) for d in (False, True)}
    found.update({(9, s, d): [(5.0 + 40 * i, 200.0, 50.0) for i in range(vf.N_STRONG)] + ([(200.5, 100.0, 9.0)] if s == 5 and d else [])
                  for s in map(float, autolink.SIZES) for d in (False, True)})

    class Given:
        def imap(self, jobs, cache=None):
            return ((*j, found[j]) for j in jobs)
    marks = {1: (200.0, 100.0), 9: (200.0, 100.0)}
    picking = autolink.pick_detector(Given(), marks)
    try:
        while True:
            next(picking)
    except StopIteration as e:
        size, _, sweep = e.value
    said = autolink.ends_said(Given(), clip, marks, sweep)
    check(size is None and "The mark on frame 1 is the one with no spot near it" in said and "Neither" not in said,
          "a last mark with a weak spot right under it is not blamed for the first", said)


def test_a_track_given_with_marks_keeps_their_polarity():
    """`run --marks M --track T` made no link, and polarity and size are the link's choice, so a dark object was measured
    as bright, silently (agent aot, 2026-10-31: galtau's recipe gave both). They are now read from T's own header where T is
    a link's, and otherwise from the marks, by the same sweep; what is given on the command line still wins."""
    print("\nrun: a track given with marks keeps their polarity")
    import tempfile
    from mcdonald import autolink

    class Dark(PlantedClip):
        def grey(self, n):
            return 255 - super().grey(n)
    clip = Dark()
    marks = {2: clip.truth(2), 5: clip.truth(5)}
    masks = vf.static_masks(clip)
    link = autolink.track_from_marks(clip, marks, masks=masks, procs=0, max_gap=6)
    check(link.dark is True and len(link.track) >= 8, "the link chooses dark for a dark spot", f"dark {link.dark}, size {link.size}")
    with tempfile.TemporaryDirectory() as td:
        path = autolink.write_track_csv(f"{td}/t_autotrack.csv", link, "/nowhere/planted.mp4", clip.fps)
        check(autolink.detector_of(path) == (float(link.size), True), "a link's track says its size and polarity in its header",
              str(autolink.detector_of(path)))
        plain = f"{td}/t.csv"
        with open(plain, "w", encoding="utf-8") as f:
            f.write("frame,x_px,y_px\n2,1,1\n")
        check(autolink.detector_of(plain) is None and autolink.detector_of(f"{td}/none.csv") is None,
              "a track from anywhere else, or none, says nothing")
        mj = f"{td}/m_marks.json"
        from mcdonald.mark import MarkSet
        ms = MarkSet("m", "/nowhere/planted.mp4", clip.fps)
        for n, xy in marks.items():
            ms.add("object", n, *xy)
        ms.save(mj)
        got = autolink.detector_at_marks(clip, mj, masks, procs=0)
    check(got is not None and got[1] is True, "and with no header the marks choose it, by the link's own sweep", str(got))


def test_the_link_runs_on_processes_and_saves_its_provenance():
    print("\nautolink: the pool, and the file")
    import tempfile
    from mcdonald import autolink
    clip = PlantedClip()
    marks = {2: clip.truth(2), 5: clip.truth(5)}
    masks = vf.static_masks(clip)
    inline = autolink.track_from_marks(clip, marks, masks=masks, size=15.0, procs=0, max_gap=6)
    said = []
    pooled = autolink.track_from_marks(clip, marks, say=said.append, masks=masks, size=15.0, procs=2, max_gap=6)
    check(pooled.track == inline.track and len(pooled.track) == 10,
          "two processes give the track one gives", f"{len(pooled.track)} frames")
    check(len(said) >= 2 and said[-1] == pooled.say, "track_from_marks runs it to the end, saying each stage once")
    with tempfile.TemporaryDirectory() as td:
        path = autolink.write_track_csv(f"{td}/t_autotrack.csv", pooled, "/nowhere/planted.mp4", clip.fps)
        back = vf.read_track(path)
        head = [ln for ln in open(path, encoding="utf-8") if ln.startswith("#")]
        rows = [ln for ln in open(path, encoding="utf-8") if not ln.startswith("#")]
    check(back == {n: (round(x, 2), round(y, 2)) for n, (x, y) in pooled.track.items()},
          "the CSV reads back through the package's own reader")
    check(any("size=15" in ln and "min_resp=5" in ln and "marks: 2 (" in ln for ln in head),
          "and its header is enough to make it again: scale, polarity, threshold, and the marks")
    check(any("lost after frame 10" in ln for ln in head) and any("2: 0." in ln and "5: 0." in ln for ln in head)
          and any("disputed frames" in ln and "none" in ln for ln in head),
          "with where it lost the object, how far it sat from each mark, and which frames are disputed")
    check(rows[0].strip().endswith(",source") and rows[1].strip().endswith(",backward") and rows[2].strip().endswith(",both"),
          "each row says which way it was linked")
    check(autolink.write_track_csv("/nowhere/x.csv", None, "v", 30.0) is None, "no track, no file")


def test_a_track_file_may_carry_a_provenance_header():
    """A track that will be quoted in a paper should say where it came from,
    so the reader must tolerate comment lines."""
    print("\ndetection: track files with headers")
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "t.csv"
        p.write_text("# where this came from\n# and why\n\nframe,x_px,y_px\n"
                     "1,10.0,20.0\n2,12.0,23.0\n3,14.0,26.0\n", encoding="utf-8")
        t = vf.read_track(p)
        check(len(t) == 3 and t[1] == (10.0, 20.0), "comments and blanks are skipped",
              f"{len(t)} rows")


# ---------------------------------------------------------------- masks
def test_a_redaction_block_is_masked_but_a_dark_scene_is_not():
    """Masking every dark pixel takes an object's sharpening halo with it. A
    block is large, static and black; a night sky is merely dark."""
    print("\nmasks: redaction blocks vs a dark scene")

    class Fake:
        def __init__(self, frames):
            self._f = frames
            self.n0, self.n1 = 1, len(frames)
            self.H, self.W = frames[0].shape[:2]

        def frames(self):
            return range(self.n0, self.n1 + 1)

        def rgb(self, n):
            return self._f[n - 1]

        def grey(self, n):
            return self._f[n - 1].mean(2)

    blocked = []
    for i in range(12):
        f = np.repeat(isotropic(300, 500, 4.0)[:, :, None], 3, axis=2).clip(0, 255)
        f[20:120, 30:200] = 0.0                      # a static black block
        blocked.append(f.astype(np.float32))
    m = vf.static_masks(Fake(blocked), n_sample=8)
    frac = m["blocks"][20:120, 30:200].mean()
    check(frac > 0.9, "a static black block is masked", f"{frac:.0%} of it")

    dark = []
    for i in range(12):
        f = np.repeat((isotropic(300, 500, 4.0) * 0.06 + 6).clip(0, 40)[:, :, None], 3, axis=2)
        dark.append(np.ascontiguousarray(roll(f, 3 * i, 0)).astype(np.float32))
    m2 = vf.static_masks(Fake(dark), n_sample=8)
    check(m2["blocks"].mean() < 0.10, "a dark moving scene is not",
          f"{m2['blocks'].mean():.0%} masked")

    # A tinted grey picture (2026-10-28, PR051's upload: 46-54 DN of chroma on the terrain's bright band, 19 % of the
    # frame, under the colour rule's fifth): the cast follows the picture's own brightness, so most of its brightest
    # fifth carries it. It is the picture's tint, not symbology, and neither the static nor the per-frame chroma
    # mask takes it; a green gate on the same grey picture is symbology still.
    base = (isotropic(300, 500, 4.0) - 128) * 1.4 + 95          # a dark picture with a bright tail: 95 +/- 40 DN
    tinted, gated = [], []
    for i in range(12):
        g = np.clip(roll(base, 5 * i, 0), 0, 255)
        rgb = np.stack([np.clip(g * 1.15, 0, 255), g, np.clip(g * 0.85, 0, 255)], -1)   # chroma 0.3 of the grey level:
        # a cast over 40 DN on the pixels over 133, a sixth of the frame (under the colour rule's fifth)
        rgb[140:146, 100:160] = 255.0                                                     # a white glyph, static
        tinted.append(rgb.astype(np.float32))
        rgb = np.repeat(g[:, :, None], 3, axis=2).copy()
        rgb[140:200, 100:104] = rgb[140:200, 160:164] = (90.0, 255.0, 90.0)              # a green gate, static
        gated.append(rgb.astype(np.float32))
    mt, mg = vf.static_masks(Fake(tinted), n_sample=8), vf.static_masks(Fake(gated), n_sample=8)
    check(mt["tinted"] and not mt["colour"] and mt["graphics"].mean() < 0.05 and mt["graphics"][140:146, 100:160].mean() > 0.9,
          "a cast on the picture's own bright pixels is its tint: the static mask keeps the glyph and leaves the scene",
          f"tinted {mt['tinted']}, colour {mt['colour']}, graphics {mt['graphics'].mean():.1%} of the frame")
    fm = vf.frame_mask(tinted[3], mt)
    fm0 = vf.frame_mask(tinted[3], {**mt, "tinted": False})
    check(fm.mean() < 0.08 and fm0.mean() > 0.15,
          "and a frame's own chroma is not masked either", f"{fm.mean():.1%} of the frame masked, {fm0.mean():.1%} had the tint been symbology")
    check(not mg["tinted"] and not mg["colour"] and mg["graphics"][140:200, 100:104].mean() > 0.9 and mg["graphics"].mean() < 0.05,
          "a green gate on the same grey picture is symbology, masked as before",
          f"tinted {mg['tinted']}, graphics {mg['graphics'].mean():.1%}")


# ---------------------------------------------------------------- packaging
def test_output_never_lands_in_the_package():
    """The defect this package was split out to fix: a tool must not write into
    its own source tree because that is where the code happens to live."""
    print("\npackaging: where results go")
    pkg = Path(vf.__file__).resolve().parent
    with tempfile.TemporaryDirectory() as td:
        cwd = os.getcwd()
        try:
            os.chdir(td)
            os.environ.pop("MCDONALD_CASES", None)
            p = clipmod.out_prefix(None, "somecase")
            check(Path(td).resolve() in p.resolve().parents, "default case dir is under the cwd", str(p))
            check(pkg not in p.resolve().parents, "and nowhere near the package", str(pkg))
            check(p.parent.is_dir(), "the case dir is created")
            os.environ["MCDONALD_CASES"] = str(Path(td) / "cases")
            p2 = clipmod.out_prefix(None, "somecase")
            check(p2.parent.parent.name == "cases", "MCDONALD_CASES is honoured", str(p2))
            os.environ.pop("MCDONALD_CASES", None)
            p3 = clipmod.out_prefix(Path(td) / "explicit", "somecase")
            check(p3.parent.name == "explicit", "--out wins", str(p3))
        finally:
            os.chdir(cwd)


def test_no_catalog_is_a_normal_condition():
    """Most clips are not in any catalog. That must not be an error, and must
    not silently borrow another release's provenance."""
    print("\npackaging: the catalog is optional")
    catalog.use(None)
    os.environ["MCDONALD_CATALOG"] = "none"
    cat = catalog.active()
    check(isinstance(cat, catalog.NullCatalog), "MCDONALD_CATALOG=none is no catalog", cat.name)
    os.environ.pop("MCDONALD_CATALOG", None)
    check(cat.videos() == [], "which has no records")
    check(cat.by_path("/anything/at/all.mp4") is None, "and matches nothing")
    check(cat.disclosure_rate() == (0, 0), "and reports no disclosure rate")

    with tempfile.TemporaryDirectory() as td:
        idx = Path(td) / "pursue_index"
        idx.mkdir()
        (idx / "records.csv").write_text(
            "type,title,release,redacted,blurb,out_path\n"
            "video,\"DOW-UAP-PR999, Test Clip\",06,no,\"This video was digitally altered before being reported.\",data/x.mp4\n"
            "video,\"DOW-UAP-PR998, Other\",06,no,\"Nothing unusual stated.\",data/y.mp4\n"
            "document,\"A document\",06,no,\"text\",data/d.pdf\n", encoding="utf-8")
        c = catalog.PursueCatalog(idx / "records.csv")
        check(len(c.videos()) == 2, "a PURSUE catalog reads only videos", f"{len(c.videos())} records")
        check(c.disclosure_rate() == (1, 2), "and counts disclosures", str(c.disclosure_rate()))
        rec = c.by_id("PR999")
        check(len(rec) == 1 and "digitally altered" in (c.disclosure(rec[0]) or ""),
              "and quotes the release's own sentence")
        catalog.use(None)


def test_the_pursue_videos_ship_with_the_package():
    """With nothing set up, PR113 means something: the package carries the PURSUE videos'
    list, and a record says where its file can be downloaded and how large it is. A video
    that is not in it borrows nothing (Jacob, 2026-09-24)."""
    print("\npackaging: the PURSUE list ships, and says where each video can be had")
    catalog.use(None)
    os.environ.pop("MCDONALD_CATALOG", None)
    with tempfile.TemporaryDirectory() as td:
        os.environ["MCDONALD_HOME"] = td
        try:
            cat = catalog.active()
            recs = cat.videos()
            # 147 since 2026-11-22: release 08's three (PR166, PR168, PR169), with the 144 of the first six releases
            check(isinstance(cat, catalog.ShippedCatalog) and len(recs) == 147 and bool(cat.by_id("PR169")),
                  "with nothing set, the catalog is the shipped one", f"{cat.name}, {len(recs)} videos")
            check(all(r["url"].startswith("https://") and r["url"].endswith(".mp4") and r["bytes"] > 0 for r in recs),
                  "every video has an address to download it from, and a size")
            pr113 = cat.by_id("PR113")
            check(len(pr113) == 1 and pr113[0]["path"] == str(Path(td) / "videos" / "DOD_111830133.mp4"),
                  "a record's file is in the storage folder's videos, under the mirror's name", pr113[0]["path"] if pr113 else "")
            check(cat.by_path("/anything/at/all.mp4") is None, "a video that is not in it matches nothing")
            check(cat.by_path("/a/mirror/DOD_111830133.mp4")["id"] == "PR113", "and a copy of one, wherever it is, is known")
        finally:
            os.environ.pop("MCDONALD_HOME", None)
            catalog.use(None)


def test_a_catalog_video_is_downloaded_whole_or_not_at_all():
    """resolve() fetches a record's file when it is not on this computer, through a
    .part file, so that a video under its real name is always whole."""
    print("\npackaging: downloading a catalog's video")
    import io
    import urllib.request
    from mcdonald import storage
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "served.mp4"
        src.write_bytes(os.urandom(300_000))
        url = src.as_uri()

        class One(catalog.Catalog):
            name = "test"

            def __init__(self, size):
                self.rec = dict(path=str(Path(td) / "home" / "videos" / "x.mp4"), id="PR999", title="DOW-UAP-PR999, x",
                                url=url, bytes=size)

            def videos(self):
                return [self.rec]
        catalog.use(One(300_000))
        seen = []

        def fetch(rec, dest):
            seen.append(dest)
            return storage.download(rec["url"], dest, rec["bytes"], chunk=65536,
                                    progress=lambda done, total: seen.append((done, total)))
        try:
            path, tag, rec = clipmod.resolve("PR999", fetch=fetch)
            check(path.read_bytes() == src.read_bytes() and tag == "pr999" and seen[0] == path,
                  "a record whose file is not here is downloaded to its path", str(path))
            check(seen[-1] == (300_000, 300_000) and len(seen) > 3, "saying how far along it is", f"{len(seen) - 1} steps")
            seen.clear()
            clipmod.resolve("PR999", fetch=fetch)
            check(not seen, "and once it is there, it is not downloaded again")
            path.unlink()
            try:
                clipmod.resolve("PR999", fetch=lambda rec, dest: None)
                said = None
            except clipmod.Declined as ex:
                said = str(ex)
            check(said and not path.exists(), "said no to, it is not downloaded, and resolve says so", said)
            catalog.use(One(295_000))
            try:
                clipmod.resolve("PR999", fetch=fetch)
                said = str(seen[-1:])
            except clipmod.Stop as ex:
                said = str(ex)
            check(path.exists() and path.read_bytes() == src.read_bytes() and seen[-1] == (300_000, 300_000),
                  "the server's own length says whether it is whole, not the catalog's (DVIDS re-wrapped PR135 a few kB "
                  "larger after the catalog was written, and a tester's laptop refused it: 2026-10-22)", said)
            path.unlink(missing_ok=True)

            class Served:                                # what urlopen hands back, and the server's headers
                def __init__(self, body, headers):
                    self.body, self.headers = io.BytesIO(body), headers

                def read(self, n):
                    return self.body.read(n)

                def close(self):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    pass
            real = urllib.request.urlopen
            for name, served, size, words in [
                    ("less than the server said it would send", Served(b"x" * 200_000, {"Content-Length": "300000"}), 300_000, "of 300000"),
                    ("less than the catalog says, when the server does not say", Served(b"x" * 200_000, {}), 300_000, "of 300000"),
                    ("a web page instead of the video", Served(b"<html>sign in</html>", {"Content-Type": "text/html; charset=utf-8"}),
                     300_000, "web page")]:
                urllib.request.urlopen = lambda *a, served=served, **k: served
                try:
                    storage.download(url, path, size, chunk=65536)
                    said = None
                except OSError as ex:
                    said = str(ex)
                finally:
                    urllib.request.urlopen = real
                check(said and words in said and not path.exists() and not list(path.parent.glob("*.part")),
                      f"{name}: not kept, whole or part", said)
            stops = iter([False, False, True])
            try:
                storage.download(url, path, chunk=65536, stop=lambda: next(stops))
                said = None
            except storage.Incomplete as ex:
                said = str(ex)
            check(said and not path.exists() and not list(path.parent.glob("*.part")), "stopped, nothing is left of it", said)
        finally:
            catalog.use(None)


def test_frames_go_in_the_storage_folder():
    """Not the temporary directory, which on Fedora is memory (2026-09-24)."""
    print("\npackaging: where the frames go")
    from mcdonald import storage
    with tempfile.TemporaryDirectory() as td:
        os.environ["MCDONALD_HOME"] = td
        try:
            check(storage.frames() == Path(td) / "frames" and storage.videos() == Path(td) / "videos",
                  "MCDONALD_HOME is the storage folder, with frames and videos in it")
        finally:
            os.environ.pop("MCDONALD_HOME", None)
        check(storage.home().name == "mcdonald" and storage.home().parent in (Path.home() / "Documents", Path.home()),
              "without it, Documents/mcdonald", str(storage.home()))


def test_an_ambiguous_record_id_is_reported_not_guessed():
    """Bare ids are not unique across releasing bodies: PR001-PR004 each exist
    under two prefixes in the PURSUE corpus. Returning the first match would
    quietly analyse the wrong clip."""
    print("\npackaging: ambiguous record ids")
    with tempfile.TemporaryDirectory() as td:
        idx = Path(td) / "pursue_index"
        idx.mkdir()
        (idx / "records.csv").write_text(
            "type,title,release,redacted,blurb,out_path\n"
            "video,\"FBI-UAP-PR001, One\",03,no,\"x\",data/a.mp4\n"
            "video,\"LLE-UAP-PR001, Two\",06,no,\"x\",data/b.mp4\n"
            "video,\"DOW-UAP-PR144, Three\",06,no,\"x\",data/c.mp4\n", encoding="utf-8")
        c = catalog.PursueCatalog(idx / "records.csv")
        check(len(c.by_id("PR001")) == 2, "a bare ambiguous id returns both",
              f"{len(c.by_id('PR001'))} records")
        check(len(c.by_id("FBI-UAP-PR001")) == 1, "a qualified id picks one")
        check(len(c.by_id("PR001", release="06")) == 1, "a release qualifier picks one")
        check(len(c.by_id("PR144")) == 1, "an unambiguous bare id still works")
        check(c.by_id("DOW-UAP-PR144")[0]["title"].startswith("DOW-UAP-PR144"),
              "and so does its qualified form")
        catalog.use(None)


def test_a_clip_can_be_opened_before_it_is_extracted():
    """For a window that wants to show progress and offer a way out. Needs no
    video data: ffmpeg draws the clip."""
    print("\nclip: opening without extracting")
    import shutil
    import subprocess
    import tempfile
    from fractions import Fraction
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        video = Path(td) / "drawn.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30000/1001",
                        "-frames:v", "40", "-pix_fmt", "yuv420p", str(video)], check=True)
        clip = vf.Clip(video, f"{td}/frames", 11, 30, extract=False)
        check(clip.info["fps"] == Fraction(30000, 1001) and (clip.W, clip.H) == (320, 180),
              "it knows the clip without having extracted a frame", f"{clip.info['fps']} fps")
        check(not clip.extracted() and clip.n_extracted() == 0, "and says nothing is extracted yet")
        check(clip.extract(stop=lambda: True) is False and not clip.extracted(), "asked to stop, it stops, and is not fooled afterwards")
        check(clip.extract(stop=lambda: False) is True and clip.extracted() and clip.n_extracted() == 20,
              "left alone, it extracts the window", f"{clip.n_extracted()} frames")
        check(clip.path(11).exists() and clip.path(30).exists() and not clip.path(10).exists() and not clip.path(31).exists(),
              "under their absolute frame numbers, and no others")
        again = vf.Clip(video, f"{td}/frames", 11, 30)
        check(again.extracted() and again.rgb(11).shape == (180, 320, 3), "and the ordinary way of opening it finds them there")
        # two windows extracted apart leave a third's ends on disk and a gap between them (V_BIRD_020, 2026-10-20)
        vf.Clip(video, f"{td}/frames", 31, 34)
        for n in range(21, 26):
            again.path(n).unlink()
        gap = vf.Clip(video, f"{td}/frames", 15, 34, extract=False)
        check(gap.path(15).exists() and gap.path(34).exists() and not gap.extracted(),
              "a window whose ends are on disk but not all between is not taken for extracted", f"{gap.n_extracted()} of 20 from its start")
        gap.extract()
        check(gap.extracted() and all(gap.path(n).exists() for n in range(15, 35)), "and extracting it fills the gap")
        # asked to stop while ffmpeg writes, ffmpeg is ended with whatever it started (`clip.end`, docs/method.md section
        # 138). In front of it a shim, as each system has them: on Windows one that starts ffmpeg as a child of its own
        # and waits for it, as Chocolatey's ffmpeg.exe (the GitHub runner's) does; elsewhere one that execs it. ffmpeg
        # draws 20 s of frames at their own pace (-re), the same on a fast machine as on a slow one. Before the fix, on
        # Windows, the stop ended the shim alone: ffmpeg wrote on, and the stop waited for its end
        import time
        shim = Path(td) / "shim.py"
        shim.write_text("import os, subprocess, sys\n" + ("sys.exit(subprocess.call(['ffmpeg', *sys.argv[1:]]))\n"
                                                         if sys.platform == "win32" else "os.execvp('ffmpeg', ['ffmpeg', *sys.argv[1:]])\n"))
        paced = Path(td) / "paced"
        paced.mkdir()
        cmd = [sys.executable, str(shim), "-v", "error", "-nostdin", "-y", "-re", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=30",
               "-t", "20", str(paced / "f%05d.png")]
        asked = {}

        def stop():                                   # once five frames are on disk
            if not asked and len(list(paced.glob("f*.png"))) >= 5:
                asked.update(t=time.monotonic(), n=len(list(paced.glob("f*.png"))))
            return bool(asked)
        got = clipmod._ffmpeg(cmd, stop)
        back, n_back = time.monotonic(), len(list(paced.glob("f*.png")))
        time.sleep(1.5)
        n_later = len(list(paced.glob("f*.png")))
        check(got is None and asked and back - asked["t"] < 3 and n_back < 600 and n_later == n_back,
              "asked to stop while ffmpeg writes, with a shim in front of it (on Windows one that starts ffmpeg as a child, as "
              "Chocolatey's does): it is back within 3 s, and nothing writes a frame afterwards",
              f"stopped at {asked.get('n')} frames, back {back - asked.get('t', back):.2f} s later with {n_back}, "
              f"{n_later} 1.5 s after that")


def test_a_clip_on_its_side_is_measured_upright():
    """A phone held upright codes its frames on their side and writes a display rotation beside them, and ffmpeg
    turns them as it decodes. Until 0.4.1 `probe` took the coded size, so on a portrait clip W and H were each
    other's: `layers` and `tether` broke on the shapes, the track sheet was laid out on its side, and a field of
    view given across the picture was spread over 1920 px in place of 1080 (clip W, 2026-11-01). Drawn twins: the
    same frames upright, and coded on their side with the rotation that turns them back, both ways round -- the
    rotation is set on a stream copy, as ffmpeg writes it (6.0 and newer; older ones skip here). And a timecode
    track, which, like an iPhone's timed-metadata tracks, has no codec name: `integrity` crashed on that too."""
    print("\nclip: a clip coded on its side, with a display rotation")
    import shutil
    import subprocess
    import tempfile
    import time
    from PIL import Image
    from mcdonald import integrity
    from mcdonald.reel import Reel
    # the rule, from ffprobe's words: an iPhone's -90 in the side data, an old file's `rotate` tag
    side_data = lambda r: {"side_data_list": [{"side_data_type": "Display Matrix", "rotation": r}]}
    turned = lambda s: clipmod.turned_on_its_side(clipmod.rotation(s))
    check(clipmod.rotation(side_data(-90)) == 270 and turned(side_data(-90)) and turned({"tags": {"rotate": "90"}})
          and turned(side_data(89.5)) and turned(side_data("270")) and not turned(side_data(180)) and not turned(side_data(0))
          and clipmod.rotation({}) is None and not turned({}) and clipmod.rotation({"tags": {"rotate": "x"}}) is None,
          "an iPhone's -90 and an old file's `rotate` tag both turn the frame on its side; 180, 0 and nothing do not")
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    h, w = 160, 96                                            # upright: taller than wide, as a phone held upright
    truth = {n: (30 + 2.0 * n, 20 + 5.0 * n) for n in range(1, 21)}
    yy, xx = np.mgrid[0:h, 0:w]
    from scipy import ndimage                                 # its own noise: the suite's shared generator is left as the tests after it expect
    ground = ndimage.gaussian_filter(np.random.default_rng(2026).normal(0, 1, (h, w)), 5.0) * 80 + 60
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        dirs = {k: td / k for k in ("up", "cw", "ccw")}
        for d in dirs.values():
            d.mkdir()
        for n, (x, y) in truth.items():
            g = np.clip(ground + 150 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 3.0 ** 2)), 0, 255).astype(np.uint8)
            Image.fromarray(g).save(dirs["up"] / f"f{n:05d}.png")
            Image.fromarray(np.rot90(g, -1)).save(dirs["cw"] / f"f{n:05d}.png")     # turned clockwise: 160 wide, 96 tall
            Image.fromarray(np.rot90(g, 1)).save(dirs["ccw"] / f"f{n:05d}.png")

        def mov(name, frames):
            v = td / f"{name}.mov"
            subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(frames / "f%05d.png"),
                            "-c:v", "ffv1", "-pix_fmt", "gray", str(v)], check=True)
            return v

        def flagged(name, coded, degrees):
            """The coded clip with a display rotation, on a stream copy (an input option in ffmpeg 6 and newer,
            written to the container as its display matrix), and a timecode track beside it."""
            v = td / f"{name}.mov"
            subprocess.run(["ffmpeg", "-v", "error", "-display_rotation", str(degrees), "-i", str(coded), "-c", "copy",
                            "-timecode", "01:00:00:00", str(v)], check=True, capture_output=True)
            return v
        up, cw, ccw = mov("up", dirs["up"]), mov("cw", dirs["cw"]), mov("ccw", dirs["ccw"])
        try:
            side, other = flagged("side", cw, 90), flagged("other", ccw, -90)
        except subprocess.CalledProcessError as ex:
            print(f"  SKIP  this ffmpeg cannot write a display rotation: {(ex.stderr or b'').decode(errors='replace').strip()[:100]}")
            return
        info, info_other, info_up = clipmod.probe(side), clipmod.probe(other), clipmod.probe(up)
        if not info.get("rotation"):
            print("  SKIP  this ffmpeg wrote no display rotation to the file, so there is nothing to turn")
            return
        check((info["width"], info["height"], info["coded_width"], info["coded_height"], info["rotation"]) == (w, h, h, w, 90)
              and (info_other["width"], info_other["height"], info_other["rotation"]) == (w, h, 270)
              and (info_up["width"], info_up["height"], info_up["coded_width"], info_up["coded_height"], info_up["rotation"]) == (w, h, w, h, 0),
              "probe gives the size of the frames ffmpeg will decode, either way round, and keeps the coded size and the rotation",
              f"side {info['width']}x{info['height']} (coded {info['coded_width']}x{info['coded_height']}, {info['rotation']}°), "
              f"other {info_other['rotation']}°, upright {info_up['width']}x{info_up['height']}")
        cs, co, cu = (clipmod.Clip(v, td / f"frames_{k}") for k, v in (("side", side), ("other", other), ("up", up)))
        same = all(np.array_equal(cs.rgb(n), cu.rgb(n)) and np.array_equal(co.rgb(n), cu.rgb(n)) for n in cu.frames())
        check(same and cs.rgb(1).shape == (cs.H, cs.W, 3) == (h, w, 3),
              "the frames on disk are the upright twin's, pixel for pixel, and W and H are theirs", f"{cs.W}x{cs.H}")
        none = np.zeros((h, w), bool)
        tracks = {}
        for name, c in (("side", cs), ("other", co), ("up", cu)):
            cands = {n: vf.source_candidates(c.grey(n), none, size=6.0) for n in c.frames()}
            tracks[name] = vf.link_track(cands, 1, 20)
        err = max((np.hypot(xy[0] - truth[n][0], xy[1] - truth[n][1]) for n, xy in tracks["up"].items() if n in truth), default=99)
        check(len(tracks["up"]) >= 18 and err < 2.0 and tracks["side"] == tracks["up"] and tracks["other"] == tracks["up"],
              "and the track linked on the clip coded on its side is the upright twin's, to the digit",
              f"{len(tracks['up'])} frames, worst {err:.2f} px off the truth")
        reel = Reel(side, info)
        reel.want(5)
        t0 = time.monotonic()
        while reel.get(5) is None and reel.error is None and time.monotonic() - t0 < 20:
            time.sleep(0.005)
        got = reel.get(5)
        shown = np.frombuffer(got, np.uint8).reshape(reel.h, reel.w, 3).astype(np.float32) if got else None
        check((reel.w, reel.h) == (w, h) and shown is not None and float(np.abs(shown - cs.rgb(5)).mean()) < 1.0,
              "the player reads it upright too: the frame from its pipe is the extracted frame",
              f"{reel.w}x{reel.h}, {reel.error}")
        reel.close()
        ct, ct_up = integrity.container_report(cs), integrity.container_report(cu)
        check(ct["other_streams"] == ["tmcd"] and ct["rotation"] == 90 and ct["coded_size"] == [h, w]
              and ct_up["other_streams"] == [] and ct_up["rotation"] == 0,
              "integrity lists a stream with no codec name by its tag, and records the rotation and the coded size",
              f"{ct['other_streams']}, {ct['rotation']}°, coded {ct['coded_size']}")


def test_a_clip_can_be_watched_before_it_is_extracted():
    """reel.Reel is what the range chooser plays: frames from an ffmpeg pipe, under the
    numbers extraction will give them. The first version was right on the first frame of
    every seek and a frame out on all the others (ffmpeg fills a constant rate with a copy
    of the first frame unless told -vsync 0), so runs of frames are checked, not one."""
    print("\nreel: watching a clip that has not been extracted")
    import shutil
    import subprocess
    import tempfile
    import time
    from mcdonald.reel import Reel
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        video = Path(td) / "drawn.mp4"                        # a counter and a moving bar: no two frames alike
        # With a sound track, as real clips have: it is the sound track that makes ffmpeg copy
        # the first frame after a seek. Without one this check passes with -vsync 0 taken out
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30000/1001",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-frames:v", "200", "-g", "25", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", str(video)], check=True)
        clip = vf.Clip(video, f"{td}/frames")
        truth = {n: clip.rgb(n) for n in clip.frames()}
        arrived = []
        reel = Reel(video, clip.info, on_frame=arrived.append)

        def wait(n, seconds=20):
            t0 = time.monotonic()
            while reel.get(n) is None and time.monotonic() - t0 < seconds:
                time.sleep(0.002)
            return reel.get(n) is not None

        def is_frame(n):
            """Which extracted frame the reel's frame n is most like: it should be n."""
            f = np.frombuffer(reel.get(n), np.uint8).reshape(reel.h, reel.w, 3).astype(np.float32)
            err = {m: float(np.abs(truth[m] - f).mean()) for m in range(max(1, n - 3), min(200, n + 3) + 1)}
            return min(err, key=err.get)

        check((reel.w, reel.h, reel.total, reel.exact) == (320, 180, 200, True),
              "it is no wider than the clip, and knows a constant rate from time zero when it sees one")
        reel.want(150)
        got = wait(150) and wait(190)
        wrong = [n for n in range(150, 191) if is_frame(n) != n] if got else None
        check(got and not wrong, "a seek into the middle of a group of pictures lands on the frame asked for, "
              "and the frames read on after it keep their numbers", f"wrong: {wrong}")
        check(reel.seeks == 1 and arrived[0] == 150, "reading on is one ffmpeg, not one for each frame", f"{reel.seeks} started")
        ok = True
        for n in range(149, 39, -1):                          # a step back at a time, as a person would
            reel.want(n, -1)
            ok = ok and wait(n) and is_frame(n) == n
        check(ok and reel.seeks <= 5, "going backward is served in chunks read ahead of the steps, under the same numbers",
              f"110 steps back, {reel.seeks - 1} more started")
        reel.want(120, +1, around=True)
        check(wait(120) and wait(119) and wait(95), "stopped on a frame, what is just behind it is fetched as well as what is ahead")
        reel.want(200)
        check(wait(200) and is_frame(200) == 200 and reel.last == 200 and reel.error is None, "the last frame is the last frame")
        reel.close()
        reel._thread.join(5)
        check(not reel._thread.is_alive() and reel._proc is None, "closing it ends the thread and ffmpeg")

        long = Reel(video, {**clip.info, "nb_frames": 260, "frames": 260})   # a header that counts a sound track's length
        long.want(260)
        t0 = time.monotonic()
        while long.last != 200 and long.error is None and time.monotonic() - t0 < 20:
            time.sleep(0.01)
        check(long.last == 200 and long.error is None, "a file that ends before its header said is found to, and is not an error",
              f"last {long.last}, {long.error}")
        long.close()
        junk = Path(td) / "junk.mp4"
        junk.write_bytes(b"not a video at all")
        none = Reel(junk, clip.info)
        none.want(1)
        t0 = time.monotonic()
        while none.error is None and time.monotonic() - t0 < 20:
            time.sleep(0.01)
        check(none.error is not None and "junk.mp4" in none.error, "a file ffmpeg cannot read is said to be, once, and not retried forever",
              f"{none.error}; {none.seeks} started")
        none.close()


def test_ffmpeg_is_checked_up_front():
    print("\npackaging: runtime dependencies")
    try:
        clipmod.require_ffmpeg()
        check(True, "ffmpeg and ffprobe are present")
    except clipmod.MissingTool as e:
        check(False, "ffmpeg and ffprobe are present", str(e))


def test_the_object_is_proposed_with_no_marks_to_go_on():
    """mcdonald.propose: what moves against the background, best first, for someone to say
    yes or no to. The scene is autolink's: a disc on a known path and a brighter disc that
    never moves -- which is the strongest thing in every frame, and is not a proposal at
    all, because it does not move against the background."""
    print("\npropose: what moves against the background, with no marks to go on")
    from mcdonald import autolink, propose
    clip = PlantedClip(n1=24, seen=range(1, 13))
    masks = vf.static_masks(clip)                          # as the window and `look --propose` make them
    seen = []
    steps = list(propose.search(clip, masks, procs=0, block=8, progress=lambda *a: seen.append(a)))
    props = steps[-1][2]
    check(len(steps) == 3 and [d for d, _, _ in steps] == [8, 16, 20] and seen and seen[-1][1:] == (20, 20),
          "it yields what it has found so far, a block of frames at a time, and says how far it has got", f"{[d for d, _, _ in steps]}")
    once = propose.find(clip, masks, procs=0, block=8)
    check(bool(once) and once == props and [p.why for p in once] == [p.why for p in props],
          "`find`, which makes its list once after the last block, gives the list the last block showed, to the bit",
          f"{len(once)} rows and {len(props)}")
    # The window's Find (2026-11-14): its list made at most every few seconds, the last after the last block always.
    rare = list(propose.search(clip, masks, procs=0, block=8, show=1e9))
    check([d for d, _, _ in rare] == [20] and [_fields(p) for p in rare[-1][2]] == [_fields(p) for p in props],
          "with its list at most every so many seconds, the last list is the one made after every block, to the bit",
          f"{[d for d, _, _ in rare]}")
    check(not propose.show_now(2.9, 0.1, 3.0) and propose.show_now(3.0, 0.1, 3.0) and not propose.show_now(7.9, 2.0, 3.0)
          and propose.show_now(8.0, 2.0, 3.0),
          "a list waits the seconds asked, or four times as long as the last one took, whichever is longer: the lists "
          "take at most a fifth of the time")
    from mcdonald.progress import Stopped

    def stopped_at(results, by, **kw):
        """What a search yields when `by` (its `enough`, its `stop`, or both) says stop as its `results`-th frame
        comes back, and whether it then ended by raising Stopped."""
        heard, out = [], []
        told = lambda: len(heard) > results                # progress is heard once before the first frame
        try:
            for x in propose.search(clip, masks, procs=0, block=8, progress=lambda *a: heard.append(a),
                                    **{b: told for b in by}, **kw):
                out.append(x)
        except Stopped:
            return out, True
        return out, False
    out, ended = stopped_at(12, ["enough"], show=1e9)
    short = list(propose.search(clip, masks, procs=0, block=8, n_hi=clip.n0 + propose.K + 10 + propose.K))
    check(ended and [d for d, _, _ in out] == [11] and short[-1][0] == 11 and bool(out[-1][2])
          and [_fields(p) for p in out[-1][2]] == [_fields(p) for p in short[-1][2]],
          "Stop (`enough`) gives the list of every frame looked at, the part-block's too, before it ends: the list of a "
          "search that ended there, to the bit", f"{[d for d, _, _ in out]}, {len(out[-1][2]) if out else 0} rows")
    out, ended = stopped_at(12, ["enough", "stop"], show=1e9)
    check(ended and out == [], "`stop` ends it with no list, though Stop was pressed too (a row was taken)")
    out, ended = stopped_at(9, ["enough"], show=True)
    check(ended and [d for d, _, _ in out] == [8],
          "and where the last list already had every frame looked at, Stop gives it no other", f"{[d for d, _, _ in out]}")
    ok = check(bool(props), "something is proposed")
    if not ok:
        return
    first = props[0]
    off = max(np.hypot(first.track[n][0] - clip.truth(n)[0], first.track[n][1] - clip.truth(n)[1]) for n in first.frames)
    check(off < 3.0 and len(first.track) >= 6 and not first.dark, "the first proposal is the disc that moves, along its path", f"{len(first.track)} frames, worst {off:.1f} px")
    check(abs(first.velocity[0] - 41.0) < 1.0 and abs(first.velocity[1] - 6.0) < 1.0 and abs(first.against_background - np.hypot(41, 6)) < 1.5,
          "at the velocity it was given, which is its velocity against a background that is still", f"({first.velocity[0]:+.1f}, {first.velocity[1]:+.1f})")
    decoy = [p for p in props if any(np.hypot(x - clip.DECOY[0], y - clip.DECOY[1]) < 15 for x, y in p.track.values())]
    check(not decoy, "the brighter disc that never moves is not proposed: it is the strongest thing in the frame, and it does not move")
    seeds = first.seeds()
    check(len(seeds) >= 2 and all(np.hypot(x - clip.truth(n)[0], y - clip.truth(n)[1]) < 3.0 for n, (x, y) in seeds.items())
          and all(70 <= x <= clip.W - 70 for x, _ in seeds.values()),
          "its seeds are places it was seen, off the frame's edge, where the detector can go", str(sorted(seeds)))
    link = list(autolink.link_from_marks(clip, seeds, masks=masks, procs=0))[-1]
    check(link.track and _off(link.track, clip) < 1.0, "and the package's own linker, started from them, is on the disc",
          f"{len(link.track)} frames, worst {_off(link.track, clip):.2f} px")
    check(first.strength() in ("strong", "fair") and "against the background" in first.describe() and "nothing else moves the same way" in first.describe(),
          "a proposal says what it is like, in words", first.describe())
    check(first.all_round > 0.5 and "a spot with background all round it" in first.describe(),
          "and that the disc is a spot: there is background on every side of it", f"{first.all_round:.2f}")
    d = first.to_dict()
    check(set(d["mark_at"]) == {str(n) for n in seeds} and isinstance(d["score"], float) and d["frames"] == [first.frames[0], first.frames[-1]]
          and d["background_all_round"] == round(first.all_round, 2),
          "and as fields, with the marks that would take it")

    # a spot, or an edge or a stroke? Jacob, 2026-09-21: "worked on PR144 but not on PR113". On PR113 the ten
    # proposals above the object were the edges of redaction blocks, the rim of the picture and the strokes of a
    # scrolling heading tape: compact peaks in the residual, and none of them a compact thing in the frame.
    yy, xx = np.mgrid[:121, :121].astype(float)
    flat = np.full((121, 121), 120.0)
    disc = flat - 60.0 * (np.hypot(xx - 60, yy - 60) <= 10)                  # a dark blob, as PR113's object is
    edge = flat - 60.0 * (yy > 60)                                          # the edge of a block
    bar = flat + 90.0 * (np.abs(yy - 60) <= 2)                              # a stroke of a symbol
    slant = flat + 90.0 * (np.abs((yy - 60) * 0.92 - (xx - 60) * 0.38) <= 2)
    corner = flat - 60.0 * ((yy > 60) & (xx > 60))
    got = {name: propose.all_round(img, 60.0, 60.0, pol, 20.0) for name, img, pol in
           (("disc", disc, -1), ("edge", edge, -1), ("bar", bar, +1), ("slanted bar", slant, +1), ("corner", corner, -1))}
    check(got["disc"] > 0.9 and max(got["edge"], got["corner"]) < 0.05 and max(got["bar"], got["slanted bar"]) < 0.3,
          "a compact thing has background all round it; the edge of a block, a stroke and a corner do not",
          ", ".join(f"{k} {v:.2f}" for k, v in got.items()))
    check(propose.all_round(disc, 64.0, 57.0, -1, 20.0) > 0.9, "and a centroid a few pixels off the thing still finds it")
    check(propose.all_round(disc, 60.0, 60.0, +1, 20.0) < 0.05, "asked about a bright thing where the thing is dark, it says no")
    P = propose.Proposal
    track = lambda k: {n: (100.0 + 100.0 * n, 100.0 + 5.0 * n) for n in range(1, k + 1)}
    spot = P(track(4), True, 21.0, (100.0, 5.0), 100.0, 1.5, 300.0, 1.0, 0, all_round=0.65)
    block = P({n: (x, y + 400) for n, (x, y) in track(9).items()}, True, 17.0, (100.0, 5.0), 100.0, 1.5, 800.0, 1.0, 0, all_round=0.0)
    ranked = propose.score([block, spot])
    check(ranked[0] is spot and block.score > 0, "so a spot seen in four frames comes before an edge seen in nine -- which stays on the list, lower down",
          f"spot {spot.score:.2f}, edge {block.score:.2f}")

    # a thing slower than its own width. Jacob, 2026-09-21, on PR055: "Find the object worked, but linking did
    # not". The residual of a slow large disc is its rim; the marks went on the rim, 11 px from the centre, and
    # no spot size came within the link's 6 px of them. The proposal is now of the thing itself.
    slow = SlowDisc(v=(1.5, 0.4), n1=50, seen=range(1, 51))
    slow_masks = vf.static_masks(slow)
    props = propose.find(slow, slow_masks, procs=0)
    ok = check(bool(props), "a disc slower than its own width is still proposed")
    if ok:
        disc = props[0]
        rim = max(np.hypot(p[0] - slow.truth(n)[0], p[1] - slow.truth(n)[1])
                  for n, pk in ((n, propose._frame_peaks(slow, slow_masks, n)) for n in disc.frames[:6]) for p in pk
                  if np.hypot(p[0] - slow.truth(n)[0], p[1] - slow.truth(n)[1]) < 30)
        centre = max(np.hypot(disc.track[n][0] - slow.truth(n)[0], disc.track[n][1] - slow.truth(n)[1]) for n in disc.frames)
        check(rim > 8.0 and centre < 3.0, "what changed is its rim, a radius from the centre; the proposal is where the thing is",
              f"the residual's peaks up to {rim:.1f} px off, the proposal at most {centre:.1f} px")
        check(disc.dark and 18 <= disc.size_px <= 32 and disc.all_round > 0.5 and "a spot" in disc.describe(),
              "and says what the thing is like -- its own width, and that it is a spot -- not what its rim is like",
              f"{disc.size_px:.0f} px, all round {disc.all_round:.2f}")
        link = list(autolink.link_from_marks(slow, disc.seeds(), masks=slow_masks, procs=0))[-1]
        check(bool(link.track) and _off(link.track, slow) < 1.5 and len(link.track) >= 30 and link.size >= 15,
              "so the link from its marks is on the disc, with a spot size that fits it",
              f"{len(link.track)} frames, worst {_off(link.track, slow) if link.track else float('nan'):.2f} px, {link.size:g} px")
        on_rim = {}
        for n in disc.seeds():
            near = [p for p in propose._frame_peaks(slow, slow_masks, n) if np.hypot(p[0] - slow.truth(n)[0], p[1] - slow.truth(n)[1]) < 30]
            if near:
                on_rim[n] = max(near, key=lambda p: p[2])[:2]
        rim_link = list(autolink.link_from_marks(slow, on_rim, masks=slow_masks, procs=0))[-1]
        check(not rim_link.track or rim_link.size <= 9,
              "where marks on its rim get nothing (PR055) or a small spot that rides the rim (here): a clean track of the wrong thing",
              rim_link.say[:80])
    yy, xx = np.mgrid[:301, :301].astype(float)
    sized = {d: propose.thing_at(120.0 - 70.0 * (np.hypot(xx - 150, yy - 150) <= d / 2), 150 + d / 2, 150.0, -1) for d in (8, 18, 36, 72)}
    check(all(np.hypot(t[0] - 150, t[1] - 150) <= 4.0 and 0.7 * d <= t[2] <= 1.4 * d for d, t in sized.items()),
          "asked at the rim of a disc 8 to 72 px across, it answers with the centre and the width",
          ", ".join(f"{d}: {t[2]:.0f} px, {np.hypot(t[0] - 150, t[1] - 150):.0f} off" for d, t in sized.items()))
    # A small faint spot 25-35 px above a large bright field (an airplane over an airfield, IR_AIRPLANE_044 of the Find
    # benchmark): within reach of the largest rungs, whose response is the field's. Until 2026-11-18 the thing it
    # "belonged to" was the field, 104 px across and 44 px off, and Find's row went there (method section 72).
    beside = {(amp, gap): propose.thing_at(60.0 + 100.0 * (yy >= 150 + gap)
                                           + amp * np.exp(-((xx - 150) ** 2 + (yy - 150) ** 2) / (2 * 1.2 ** 2)), 150.0, 150.0, 1)
              for amp in (10.0, 20.0) for gap in (25, 35)}
    check(all(np.hypot(t[0] - 150, t[1] - 150) <= 2.0 and t[2] <= 12.0 for t in beside.values()),
          "asked at a faint spot beside a large bright field, it answers with the spot, not the field",
          ", ".join(f"{a:g} grey {g} px: {t[2]:.0f} px, {np.hypot(t[0] - 150, t[1] - 150):.0f} off" for (a, g), t in beside.items()))

    # ... and where it ends. PR055's disc drifts into a dark gap between clouds and cannot be seen in it. The chain
    # ran on into the gap, and a later "piece" -- the gap itself, 104 px and still -- was joined on where the disc
    # was heading; the last mark went there, and the link, which chooses its detector at the first and last marks,
    # linked nothing.
    path = lambda n: (100.0 + 3.0 * n, 100.0 + 0.6 * n)
    seen = [(*path(n), 30.0, 5.0, -1, 0.1, *path(n), 24.0, 0.8, 40.0) for n in range(1, 13)]           # the disc, well seen
    faded = [(*path(n), 30.0, 5.0, -1, 0.1, *path(n), 24.0, 0.1, 2.0) for n in range(13, 16)]         # the same place, nothing there
    own = propose._own_centres(list(range(1, 16)), seen + faded, 2)
    check(own is not None and own[0] == list(range(1, 13)), "a point where the thing has faded to nothing is left out of the proposal",
          str(own[0] if own else None))
    P2 = propose.Proposal
    mk2 = lambda frames, size, v, score: P2({n: path(n) for n in frames}, True, size, v, 3.0, 2.0, 60.0, 1.0, 0, score=score)
    disc_p, gap_p, later = mk2(range(1, 21), 24.0, (3.0, 0.6), 8.0), mk2(range(40, 46), 104.0, (-0.5, -0.3), 0.01), mk2(range(30, 36), 22.0, (3.0, 0.6), 2.0)
    rows = propose.distinct([disc_p, later, gap_p])
    check(gap_p in rows and max(disc_p.track) == 35 and later not in rows,
          "a later piece is joined on only if it is like the thing: the same disc seen again is, a cloud gap where it was heading is not",
          f"the proposal runs to frame {max(disc_p.track)}; rows {len(rows)}")

    # PR142: the object drags a fainter copy of itself a frame behind, 20 px back along the track. The copy's chain
    # "ran beside" the object's, was folded into its row, and lent it frames -- and the proposal's first marks went
    # on the copy, where the link found nothing. Beside it is not on it.
    body = mk2(range(20, 61), 7.0, (3.0, 0.6), 20.0)
    copy = P2({n: (path(n)[0] - 19.6, path(n)[1] - 3.9) for n in range(5, 31)}, True, 7.0, (3.0, 0.6), 3.0, 1.1, 60.0, 1.0, 0, score=3.0)
    piece = P2({n: (path(n)[0] + 1.0, path(n)[1] - 1.0) for n in range(8, 20)}, True, 7.0, (3.0, 0.6), 3.0, 2.0, 30.0, 1.0, 0, score=2.0)
    rows = propose.distinct([body, copy, piece])
    check(rows == [body] and min(body.track) == 8 and all(abs(body.track[n][0] - path(n)[0]) < 2 for n in body.track),
          "what runs beside a thing is folded into its row and lends it nothing; what runs on it lends the frames it alone saw",
          f"the proposal now runs {min(body.track)}-{max(body.track)}")
    # One thing in three pieces, best-scored last: PR144. The first piece is not where the last was heading sixty
    # frames on, and becomes a row; the middle joins the last, which now runs over the first to the pixel.
    turn = lambda n: (300.0 + (5.0 * n if n <= 90 else 450.0 + 1.0 * (n - 90)), 200.0 + (0.0 if n <= 90 else 1.5 * (n - 90)))
    part = lambda frames, v, score: P2({n: turn(n) for n in frames}, False, 11.0, v, 10.0, 3.0, 100.0, 0.5, 0, score=score)
    last, first_, middle = part(range(150, 200), (1.0, 1.5), 28.0), part(range(2, 91), (5.0, 0.0), 21.0), part(range(55, 135), (2.0, 1.2), 14.0)
    rows = propose.distinct([last, first_, middle])
    check(rows == [last] and (min(last.track), max(last.track)) == (2, 199),
          "pieces of one thing end as one row whatever order their scores put them in", f"{len(rows)} rows; the first runs {min(last.track)}-{max(last.track)}")

    # ... and a long track is not a parabola. PR142's object crosses 1800 px in a hundred frames, in uneven steps, under
    # a camera that is not still; measured against one curve, stretches of a good track were thrown out (and the copy
    # lent its frames there). Each point is held against the line of its neighbours instead.
    ns = list(range(1, 101))
    far = lambda n: (19.0 * n + 60.0 * np.sin(n / 9.0) + (4.0 if n % 3 == 0 else 0.0), 300.0 + 0.004 * n * n + 25.0 * np.sin(n / 14.0))
    wob = np.random.default_rng(3).normal(0, 2.5, (len(ns), 2))
    long_pts = [(far(n)[0] + w[0], far(n)[1] + w[1], 25.0, 6.0, 1, 0.5, *far(n), 7.0, 0.6, 12.0) for n, w in zip(ns, wob)]
    own = propose._own_centres(ns, long_pts, 2)
    check(own is not None and len(own[0]) >= 98, "a long track that winds keeps its points", f"{len(own[0]) if own else 0} of 100 kept")
    stray = list(long_pts)
    stray[49] = (*stray[49][:6], far(50)[0] - 19.0, far(50)[1], 7.0, 0.5, 7.0)          # frame 50: the copy was taken, a step behind
    own = propose._own_centres(ns, stray, 2)
    check(own is not None and 50 not in own[0] and 49 in own[0] and 51 in own[0] and len(own[0]) >= 97,
          "and a stray point goes without taking its neighbours with it", f"{len(own[0]) if own else 0} kept")

    # the gate: generous along the track, tight across it
    v = (-102.0, 96.0)
    u = np.array(v) / np.hypot(*v)
    along, across = 19.0 * u, 19.0 * np.array([-u[1], u[0]])
    check(propose.off_path(along[0], along[1], v) <= 1.0 < propose.off_path(across[0], across[1], v),
          "a fast thing may be 19 px early or late along its track -- PR113's steps are 92, 111 and 104 px -- and not 19 px to one side",
          f"{propose.off_path(along[0], along[1], v):.2f} along, {propose.off_path(across[0], across[1], v):.2f} across")
    P = propose.Proposal
    mk = lambda score: P({1: (0, 0), 2: (1, 1), 3: (2, 2)}, False, 9.0, (1.0, 1.0), 1.4, 1.0, 3.0, 0.0, 0, score=score)
    check([p.score for p in propose.shortlist([mk(36), mk(3.1), mk(3.0), mk(2.8), mk(2.7)])] == [36, 3.1, 3.0],
          "one strong thing and a tail of weak ones is a short list: the best three, and any other within a quarter of the best")
    check(len(propose.shortlist([mk(3.5), mk(2.1), mk(1.9), mk(1.7), mk(1.6), mk(1.6)])) == 6,
          "where nothing stands out -- PR113, where every row says weak -- the list is longer")

    # One thing found at different times (PR169, 2026-11-22): a bird that turns is a row before the turn and a row after
    # it. The link is asked: followed on from the end of the one, does the spot arrive at the start of the other?
    turning = TurningClip()
    tmasks = vf.static_masks(turning)
    apart = propose.find(turning, tmasks, procs=0, join=False)
    on_it = lambda p, c=turning: float(np.median([np.hypot(p.track[n][0] - c.truth(n)[0], p.track[n][1] - c.truth(n)[1]) for n in p.frames]))
    check(len(apart) >= 2 and all(on_it(p) < 2.0 for p in apart[:2]) and apart[0].frames[0] > apart[1].frames[-1]
          and all(p.pieces is None for p in apart),
          "a spot that turns is two rows until the link is asked: one before the turn and one after, each on the spot",
          f"{[(p.frames[0], p.frames[-1], round(p.score, 1)) for p in apart[:3]]}")
    pair = propose.one_after_another(apart[0], apart[1]) if len(apart) >= 2 else None
    said = propose.link_reaches(turning, tmasks, *pair, procs=0) if pair else {}
    check(pair is not None and pair[0] is apart[1] and said.get("joined") and said["forward"] < 2.0 and said["backward"] < 2.0,
          "followed on from the end of the earlier row the link arrives on the later row's first mark, and followed back "
          "from the later it arrives on the earlier's last", f"{said}")
    one = propose.find(turning, tmasks, procs=0)
    first = one[0] if one else None
    check(first is not None and len([p for p in one if on_it(p) < 2.0]) == 1 and first.pieces is not None and len(first.pieces) == 2
          and first.frames[0] == apart[1].frames[0] and first.frames[-1] == apart[0].frames[-1]
          and first.score == apart[0].score and len(one) == len(apart) - 1,
          "and Find lists it once: the better row is lent the other's frames and keeps its place and its score, and the "
          "other leaves the list", f"{[(p.frames[0], p.frames[-1], p.pieces) for p in one[:3]]}")
    marks = sorted(first.seeds()) if first is not None else []
    check(first is not None and all(sum(a <= n <= b for n in marks) >= 2 for a, b in first.pieces)
          and marks[0] == first.frames[0] and marks[-1] <= first.frames[-1] and "found 2 separate times" in first.why
          and first.to_dict()["pieces"] == [list(q) for q in first.pieces] and apart[0].to_dict()["pieces"] == [[apart[0].frames[0], apart[0].frames[-1]]],
          "its marks are placed stretch by stretch, two or more in each, and the row says that it was found two separate "
          "times and why the two are one", f"marks {marks}; {first.why if first is not None else ''}")
    lists = [props for _, _, props in propose.search(turning, tmasks, procs=0, block=30)]
    on_spot = [[p for p in props if on_it(p) < 2.0] for props in lists]
    check(len(lists) == 3 and len(on_spot[-2]) == 2 and all(p.pieces is None for p in on_spot[-2])
          and len(on_spot[-1]) == 1 and len(on_spot[-1][0].pieces) == 2,
          "only the last list is held to the link: a list shown while the search goes on has the pieces as they were found",
          f"{[[(p.frames[0], p.frames[-1]) for p in rows] for rows in on_spot]}")
    link = None
    for link in autolink.link_from_marks(turning, first.seeds() if first is not None else {}, tmasks, procs=0):
        pass
    check(link is not None and link.track and min(link.track) <= 2 and max(link.track) >= turning.n1 - 1
          and np.median([np.hypot(link.track[n][0] - turning.truth(n)[0], link.track[n][1] - turning.truth(n)[1]) for n in link.track]) < 1.0
          and not [c for c in link.concerns() if "arrives" in c or "does not reach" in c],
          "the link from those marks is one track through the turn, on the spot from the first frame to the last",
          f"{len(link.track) if link else 0} frames; {link.concerns() if link else ''}")
    # ... and not on kinematics. One thing leaves and another comes up where it would have been: nothing joins them.
    P = propose.Proposal
    drawn = lambda c, ns, v, score: P({n: c.truth(n) for n in ns}, False, 7.0, v, 6.0, 3.0, 130.0, 0.5, 0, score=score,
                                      seen=len(ns), frame_size=(c.W, c.H))
    for name, clip in (("the same path taken up again after 15 frames with nothing there", TurningClip(gone=range(26, 41))),
                       ("another spot that comes up 25 px to the side", TurningClip(gone=range(26, 41), jump=(41, 25.0, 0.0)))):
        m = vf.static_masks(clip)
        A, B = drawn(clip, range(3, 25), (6.0, 0.0), 10.0), drawn(clip, range(43, 66), (0.0, 6.0), 8.0)
        pair = propose.one_after_another(B, A)
        said = propose.link_reaches(clip, m, *pair, procs=0) if pair else {}
        rows = propose.joined(clip, [A, B], m, procs=0)
        check(pair is not None and pair[0] is A and said.get("joined") is False and said["forward"] is None and len(rows) == 2
              and A.pieces is None and len(A.track) == 22,
              f"a spot that is gone for the frames between is not followed into the next row: {name}", f"{said}")
    A, B = drawn(turning, range(3, 25), (6.0, 0.0), 10.0), drawn(turning, range(43, 66), (0.0, 6.0), 8.0)
    dark = drawn(turning, range(43, 66), (0.0, 6.0), 8.0)
    dark.dark = True
    wide = drawn(turning, range(43, 66), (0.0, 6.0), 8.0)
    wide.size_px = 20.0
    line = lambda a, b: P({n: (100.0 + n, 50.0) for n in range(a, b + 1)}, False, 7.0, (1.0, 0.0), 1.0, 3.0, float(b - a), 0.5, 0,
                          score=5.0, seen=b - a + 1)
    check(propose.one_after_another(A, B) is not None
          and propose.one_after_another(A, drawn(turning, range(20, 66), (0.0, 6.0), 8.0)) is None
          and propose.one_after_another(A, dark) is None and propose.one_after_another(A, wide) is None
          and propose.one_after_another(A, drawn(turning, range(43, 48), (0.0, 6.0), 8.0)) is None
          and propose.one_after_another(drawn(turning, range(3, 6), (6.0, 0.0), 10.0), B) is None
          and propose.one_after_another(line(1, 10), line(10 + propose.JOIN_GAP, 90)) is not None
          and propose.one_after_another(line(1, 10), line(11 + propose.JOIN_GAP, 90)) is None,
          "the link is asked only of rows that could be one thing: alike, each seen on six frames or more, one after the "
          "other and no more than 60 frames apart")
    far = lambda a: P({n: (400.0 + n, 250.0) for n in range(a, a + 23)}, False, 7.0, (1.0, 0.0), 1.0, 3.0, 22.0, 0.5, 0, score=8.0, seen=23)
    check(propose.one_after_another(A, far(26)) is None and propose.one_after_another(A, far(43)) is not None
          and propose.JOIN_STEP == autolink.GATE[0],
          "nor of a row that begins further off than the link could have followed a spot in the frames between: its own "
          "gate of 25 px a frame, not the rows' speeds -- a camera that centres its target again carries it faster than "
          "it flew", f"{np.hypot(*np.subtract(far(26).track[26], A.track[24])):.0f} px in 2 frames, and in 19")
    import inspect
    from mcdonald import batch
    check(inspect.signature(propose.search).parameters["join"].default is True and "join=False" in inspect.getsource(batch),
          "the window's Find and `look --propose` ask the link; `mcdonald batch`, whose rule for one object is its own, does not")

    # One thing found as several parts at once (the benchmark's ten helicopters and an airplane, 2026-11-28): two rows
    # seen at the same time are parts of one object where each lies inside the other's outline in the picture
    for apart in (False, True):
        clip = BodyClip(apart=apart)
        body = P({n: clip.truth(n) for n in range(5, 46)}, True, 17.0, clip.V, 3.0, 4.0, 120.0, 0.5, 0, score=9.0, seen=41,
                 frame_size=(clip.W, clip.H))
        tail = P({n: clip.tail(n) for n in range(12, 56)}, True, 7.0, clip.V, 3.0, 3.0, 130.0, 0.5, 0, score=6.0, seen=44,
                 frame_size=(clip.W, clip.H))
        other = P({n: (400.0, 60.0 + n) for n in range(5, 46)}, True, 7.0, (0.0, 1.0), 1.0, 3.0, 40.0, 0.5, 0, score=5.0, seen=41)
        said = propose.one_outline(clip, body, tail, propose.at_once(body, tail))
        rows = propose.bodies(clip, [body, tail, other])
        if not apart:
            check(said["one"] and said["outlines"] == said["one_patch"] == len(said["frames"]) == propose.BODY_FRAMES
                  and [r is body for r in rows] == [True, False] and rows[1] is other and body.body == [(5, 45), (12, 55)]
                  and body.track == {n: clip.truth(n) for n in range(5, 46)} and body.score == 9.0
                  and "seen as 2 spots at once (frames 5–45, 12–55) inside one outline" in body.describe()
                  and body.to_dict()["body"] == [[5, 45], [12, 55]] and other.to_dict()["body"] == [[5, 45]],
                  "a body and a spot joined to it by a boom, seen at the same time: their outlines are one patch on every "
                  "frame read, so the better row lists both as parts of one object, keeps its own track and score, and the "
                  "other leaves the list", f"{said}; {[(r.frames[0], r.frames[-1], r.body) for r in rows]}")
        else:
            check(not said["one"] and said["outlines"] == len(said["frames"]) and said["one_patch"] == 0 and len(rows) == 3
                  and body.body is None,
                  "two dark spots flying together with sky between them stay two rows: each has an outline of its own, and "
                  "neither holds the other",
                  f"{said}")
    found = {}
    for apart in (False, True):                     # and Find itself, which lists the drawn helicopter's body and tail
        clip = BodyClip(apart=apart)
        found[apart] = propose.find(clip, vf.static_masks(clip), procs=0)
    near = lambda p, f: float(np.median([np.hypot(p.track[n][0] - f(n)[0], p.track[n][1] - f(n)[1]) for n in p.frames]))
    whole, pair = found[False], found[True]
    check(len(whole) >= 1 and near(whole[0], clip.truth) < 2.0 and whole[0].body is not None and len(whole[0].body) == 2
          and not [p for p in whole[1:] if near(p, clip.tail) < 2.0]
          and len([p for p in pair[:2] if min(near(p, clip.truth), near(p, clip.tail)) < 2.0]) == 2 and all(p.body is None for p in pair),
          "Find lists the drawn helicopter once, its body's row with the tail as a part, and the two spots with sky between "
          "them as two rows", f"{[(p.frames[0], p.frames[-1], p.body) for p in whole[:3]]}; {[(p.frames[0], p.frames[-1]) for p in pair[:3]]}")
    check(propose.at_once(body, P({n: (1.0, 1.0) for n in range(46, 60)}, True, 7.0, (0.0, 0.0), 1.0, 3.0, 1.0, 0.5, 0)) is None
          and propose.at_once(body, P({n: (1.0, 1.0) for n in range(44, 60)}, True, 7.0, (0.0, 0.0), 1.0, 3.0, 1.0, 0.5, 0)) is None
          and propose.at_once(body, P({n: (1.0, 1.0) for n in range(43, 60)}, True, 7.0, (0.0, 0.0), 1.0, 3.0, 1.0, 0.5, 0)) is not None
          and "seen as 5 spots at once inside one outline in the picture (frames 3–312 in all)" in P(
              {3: (1.0, 1.0), 312: (2.0, 2.0)}, True, 74.0, (0.0, 0.0), 1.0, 3.0, 1.0, 0.5, 0,
              body=[(3, 312), (5, 13), (15, 21), (33, 39), (98, 291)]).describe(),
          f"only rows seen together on {propose.BODY_SHARED} frames or more are asked about; a row of many parts says how "
          "many, and the frames of all of them")



def test_a_crawler_in_a_still_scene_is_proposed():
    """Jacob, 2026-09-29: Galileo flyer 1 "actually has 4 different objects". Find had two of them; the
    paper's bird, a quarter of a pixel a frame for 18 s, was two three-frame fragments scored 0.0, and
    a second bird along the top edge was not on the list. A thing that has not moved its own width in
    2k frames leaves nothing in the double difference at k; where the scene holds still it is compared
    again half a second either side (`propose.still_peaks`), and a still scene's edge is scene."""
    print("\npropose: a thing too slow for the double difference, in a scene that holds still")
    from mcdonald import propose
    clip = Crawler()
    masks = vf.static_masks(clip)
    bad = propose.not_scene(clip, masks)
    n = 75
    g0 = clip.grey(n)
    near = lambda pk, xy, r=4.0: [p for p in pk if np.hypot(p[0] - xy[0], p[1] - xy[1]) <= r]
    rk = g0 - np.maximum(clip.grey(n - propose.K), clip.grey(n + propose.K))
    at_k = propose.peaks(rk, bad)
    r = rk[int(clip.truth(n)[1]) - 3:int(clip.truth(n)[1]) + 4, int(clip.truth(n)[0]) - 3:int(clip.truth(n)[0]) + 4].max()
    check(not near(at_k, clip.truth(n)), "over 2 frames either side, a spot that crawls a third of a pixel a frame leaves nothing above the floor",
          f"{r:.1f} grey levels at the crawler, noise included; the floor is 4 after smoothing")
    check(propose.still_again(clip, n, bad, propose.K) is None and propose.still_again(Crawler(noise=False), n, bad, propose.K) is None,
          "the background measured again over a second is not the crawler's own motion -- not with a sensor's pattern and noise, "
          "and not in a drawn sky with nothing else sharp in it, where its peak stands above the one at zero shift")
    pk = propose._frame_peaks(clip, masks, n)
    got, got2 = near(pk, clip.truth(n)), near(pk, clip.second(n))
    check(bool(got) and got[0][11] == 1 and got[0][2] > 6, "half a second either side, the still pass has it, and marks the peak as its alone",
          f"{got[0][2]:.0f} grey levels, {np.hypot(got[0][0] - clip.truth(n)[0], got[0][1] - clip.truth(n)[1]):.1f} px off" if got else "nothing")
    check(bool(got2), "and the one 18 px from the top, inside the band a registered residual is not believed in",
          f"{np.hypot(got2[0][0] - clip.second(n)[0], got2[0][1] - clip.second(n)[1]):.1f} px off" if got2 else "nothing")
    props = propose.find(clip, masks, procs=0)
    on = lambda p, where: p is not None and float(np.median([np.hypot(p.track[m][0] - where(m)[0], p.track[m][1] - where(m)[1]) for m in p.frames])) < 2.0
    first = props[0] if props else None
    ok = check(on(first, clip.truth), "the crawler is the first proposal, on its path", f"{len(props)} proposals")
    if ok:
        check(abs(first.velocity[0] - clip.V[0]) < 0.08 and abs(first.velocity[1] - clip.V[1]) < 0.08, "at its velocity",
              f"({first.velocity[0]:+.2f}, {first.velocity[1]:+.2f}) for ({clip.V[0]:+.2f}, {clip.V[1]:+.2f})")
        span = first.frames[-1] - first.frames[0]
        check(span >= 100 and first.path_px > 0.9 * span * np.hypot(*clip.V) and first.strength() != "weak",
              "for the whole clip but its ends, its path end to end and not one block's, and not weak",
              f"frames {first.frames[0]}-{first.frames[-1]}, path {first.path_px:.0f} px, {first.strength()} {first.score:.1f}")
        check("moves 0.3 pixels each frame against the background, " in first.describe(), "said in tenths of a pixel, with the whole of it", first.describe())
    check(any(on(p, clip.second) for p in props), "the one along the top edge is on the list too",
          "; ".join(f"{p.track[p.frames[0]][0]:.0f},{p.track[p.frames[0]][1]:.0f}" for p in props[:4]))
    # its marks keep off the band at the frame's edge that the smallest detector closes (15 px), since none can be 70 px in
    P = propose.Proposal
    along = P({m: (634.0 - 0.25 * m, 18.0) for m in range(1, 301)}, False, 7.0, (-0.25, 0.0), 0.25, 2.0, 75.0, 0.5, 0, all_round=0.5,
              frame_size=(640, 512))
    seeds = along.seeds()
    check(len(seeds) >= 2 and all(15 <= x <= 625 for x, _ in seeds.values()) and min(seeds) >= 36,
          "a thing that runs 18 px from the top for 300 frames is marked 15 px in from the right edge, not at its first frames",
          f"frames {sorted(seeds)}")
    # the still pass's chains are held to what the pass is for: a thing that lasts the half second it compares across,
    # and crawls -- what moves a pixel a frame has moved enough in k frames for the residual there to have it
    still = lambda n, x: (x, 50.0, 5.0, 4.0, 1, 0.5, x, 50.0, 7.0, 0.5, 5.0, 1)
    short = ([1, 2, 3], [still(1, 10.0), still(2, 20.0), still(3, 30.0)])
    slow = ([1, 15, 31], [still(1, 10.0), still(15, 12.0), still(31, 14.0)])
    fast = ([1, 15, 31], [still(1, 10.0), still(15, 40.0), still(31, 70.0)])
    check(propose.lasting([short, slow, fast], 30) == [slow],
          "of the still pass's chains, one that lasts the half second and crawls is kept; a short one and a fast one are not")
    # a folded row's path is the whole of what it was lent, and a crawler that crosses 90 px in 300 frames moves
    P = propose.Proposal
    p = P({m: (100.0 + 0.3 * m, 50.0) for m in range(1, 301)}, False, 7.0, (0.3, 0.0), 0.3, 2.0, 27.0, 0.5, 0, all_round=0.7)
    propose.score([p])
    check(abs(p.path_px - 89.7) < 0.1 and p.strength() == "strong",
          "scored, a row's path is end to end of all it was lent, and a third of a pixel a frame for 300 frames is motion against the background",
          f"{p.path_px:.1f} px, {p.score:.1f}")
    # A list made once (`find`) asks what the frame says of a peak -- background all round, the thing it belongs to -- only
    # of the peaks its things are made of, after the search (method section 73); a list made as it goes asks so too, as
    # each list is made (section 93; held against every peak asked as its frame is searched in the test that sorts last).
    # The same list to the bit; and the second crawler, 18 px from the top, is believed there only because the
    # still pass looked at those frames (EDGE_STILL, where the k pass's border is 30 px), which the asking must know.
    going = list(propose.search(clip, masks, procs=0, show=True))[-1][2]
    check(bool(props) and props == going, "the list made once is the list made as it goes, to the bit",
          f"{len(props)} rows and {len(going)}")
    bad_still = propose.not_scene(clip, masks, propose.EDGE_STILL)
    propose._init(clip, bad, propose.K, bad_still, later=True)
    _, unasked, _, looked = propose._frame(n)
    propose._init(clip, bad, propose.K, bad_still)
    _, said, _, _ = propose._frame(n)
    _, _, asked = propose._in_frame((n, tuple(unasked), looked))
    check(looked and all(q[5] is None for q in unasked) and asked == said and any(q[11] for q in said),
          "a frame's peaks asked afterwards are what the frame said of them as it was searched, the still pass's too",
          f"{len(said)} peaks")


class SlowPan:
    """A camera that follows its target pans under a coarse pixel a second (Svanstrom's, the Find benchmark: over 4 s the
    pan shows on 337 of 441 development clips): a textured shore with sharp lights on it -- houses, a mast's tip --
    carried 0.1 px a frame to the right, 30 frames a second, 320 x 256, on a sensor's faint pattern and new noise every
    frame; and a bird that crosses it at 0.6 px a frame. `lights(n)` are where the lights are, `truth(n)` the bird."""
    W, H, n0, n1, fps = 320, 256, 1, 240, 30.0
    PAN = (0.1, 0.0)
    LIGHTS = ((70.0, 70.0), (110.0, 180.0), (170.0, 125.0), (230.0, 60.0), (240.0, 200.0))
    BIRD0, BIRDV = (60.0, 140.0), (0.6, -0.15)

    def __init__(self):
        from scipy import ndimage
        rng = np.random.default_rng(23)
        H, W = self.H, self.W + 60
        scene = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 3.0) * 120 + 90
        yy, xx = np.mgrid[0:H, 0:W]
        for x, y in self.LIGHTS:
            scene = scene + 200 * np.exp(-0.5 * ((xx - x - 30) ** 2 + (yy - y) ** 2) / 1.2 ** 2)
        self._scene = scene
        self._pattern = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 1.0) * 3
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def lights(self, n):
        return [(x + self.PAN[0] * (n - 1), y + self.PAN[1] * (n - 1)) for x, y in self.LIGHTS]

    def truth(self, n):
        return self.BIRD0[0] + self.BIRDV[0] * (n - 1), self.BIRD0[1] + self.BIRDV[1] * (n - 1)

    def grey(self, n):
        from scipy import ndimage
        moved = ndimage.shift(self._scene, (self.PAN[1] * (n - 1), self.PAN[0] * (n - 1)), order=3, mode="nearest")[:, 30:30 + self.W]
        yy, xx = self._yx
        x, y = self.truth(n)
        g = moved + self._pattern + np.random.default_rng(1000 + n).normal(0, 2.0, (self.H, self.W))
        return (g + 60 * np.exp(-0.5 * ((xx - x) ** 2 + (yy - y) ** 2) / 2.0 ** 2)).astype(np.float32)

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)


def test_scenery_a_slow_pan_carries_makes_no_row():
    """A pan of a tenth of a pixel a frame is lost at k (`onto` leaves the neighbours where they were) and in the peak at
    zero over a second (`still_again`), so the scene was taken as still, and the still pass compared each frame with the
    frames half a second either side as they were: every sharp thing the pan carries had moved 1.5 px, and made a row
    that moved against a background held still (the Find benchmark: a shore's houses, a mast's tip, things on the
    ground that move only with the camera). Over the long reach, 4 s, the pan is 24 px and is measured (`long_again`);
    the still pass's frames are brought onto the frame's background by it, and it is the background's motion there
    (method section 95)."""
    print("\npropose: scenery a slow pan carries makes no row")
    from mcdonald import propose
    clip = SlowPan()
    masks = vf.static_masks(clip)
    bad, bad_still = propose.not_scene(clip, masks), propose.not_scene(clip, masks, propose.EDGE_STILL)
    n = 120
    check(propose.still_again(clip, n, bad, propose.K) is None, "over a second the pan is not found")
    v = propose.long_again(clip, n, propose.K, bad)
    check(v is not None and abs(v[0] - clip.PAN[0]) < 0.015 and abs(v[1] - clip.PAN[1]) < 0.015,
          "over the long reach it is measured, at its speed",
          f"({v[0]:+.3f}, {v[1]:+.3f}) px a frame for ({clip.PAN[0]:+.3f}, {clip.PAN[1]:+.3f})" if v else "nothing clear")
    check(propose.long_again(clip, 10, propose.K, bad) is None, "and not where the clip is too short for the reach before it")

    def on_lights(frames):
        """Of `frames`, how many have a still-pass peak within 3 px of a light, and the background's speed said on those
        the still pass looked at."""
        propose._init(clip, bad, propose.K, bad_still)
        hit, vbg = 0, []
        for m in frames:
            _, pk, vm, looked = propose._frame(m)
            hit += any(p[11] == 1 and min(np.hypot(p[0] - x, p[1] - y) for x, y in clip.lights(m)) <= 3.0 for p in pk)
            vbg += [vm] if looked else []
        return hit, vbg

    frames = list(range(40, 201, 10))
    hit, vbg = on_lights(frames)
    check(hit == 0, "the still pass, its frames brought onto the frame's background, has no peak on the lights",
          f"on {hit} of {len(frames)} frames")
    check(len(vbg) >= len(frames) // 2 and all(abs(w[0] - clip.PAN[0]) < 0.015 and abs(w[1]) < 0.015 for w in vbg),
          "and on the frames it looked at, the background moves at the pan's speed",
          f"{len(vbg)} of {len(frames)} frames, {min(w[0] for w in vbg):+.3f} to {max(w[0] for w in vbg):+.3f} px a frame" if vbg else "none")
    near = lambda p, where: float(np.median([min(np.hypot(p.track[m][0] - x, p.track[m][1] - y) for x, y in where(m))
                                             for m in p.frames])) < 3.0
    props = propose.find(clip, masks, procs=0)
    lit = [p for p in props if near(p, clip.lights)]
    check(not lit, "no row is on a light", f"{len(props)} rows, {len(lit)} on a light")
    check(bool(props) and near(props[0], lambda m: [clip.truth(m)]), "the bird is the first row",
          f"first row frames {props[0].frames[0]}-{props[0].frames[-1]}" if props else "no rows")
    # Taken back out (no pan measured: the still pass's frames as they were, and the background said still): the lights
    # make rows. On the CPU (`ON_CARD`): the card's search measures the pan with its own code, which this does not reach.
    long0, card0 = propose.long_again, propose.ON_CARD
    propose.long_again, propose.ON_CARD = (lambda *a: None), False
    try:
        hit0, vbg0 = on_lights(frames)
        lit0 = [p for p in propose.find(clip, masks, procs=0) if near(p, clip.lights)]
    finally:
        propose.long_again, propose.ON_CARD = long0, card0
    check(hit0 >= len(frames) // 2 and lit0, "without it the still pass has peaks on the lights, and they make rows",
          f"peaks on {hit0} of {len(frames)} frames, {len(lit0)} rows on a light")


class PanSpeedsUp(SlowPan):
    """`SlowPan`'s shore, lights and bird under a camera that pans 0.1 px a frame to frame P and then speeds up to
    (0.6, 0.3) px a frame (Svanstrom's V_BIRD_028: a slow pan, then a faster move). Before P the long reach, 2 s either
    side, runs into the faster move and its pan is the average of the two."""
    SLOW, FAST, P = (0.1, 0.0), (0.6, 0.3), 150

    def __init__(self):
        from scipy import ndimage
        rng = np.random.default_rng(23)
        H, W = self.H + 120, self.W + 160
        scene = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 3.0) * 120 + 90
        yy, xx = np.mgrid[0:H, 0:W]
        for x, y in self.LIGHTS:
            scene = scene + 200 * np.exp(-0.5 * ((xx - x - 120) ** 2 + (yy - y - 60) ** 2) / 1.2 ** 2)
        self._scene = scene
        self._pattern = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 1.0) * 3
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def offset(self, n):
        """How far the scene has moved on the picture by frame n."""
        s = min(n, self.P) - 1
        return self.SLOW[0] * s + self.FAST[0] * max(0, n - self.P), self.SLOW[1] * s + self.FAST[1] * max(0, n - self.P)

    def lights(self, n):
        ox, oy = self.offset(n)
        return [(x + ox, y + oy) for x, y in self.LIGHTS]

    def grey(self, n):
        from scipy import ndimage
        ox, oy = self.offset(n)
        moved = ndimage.shift(self._scene, (oy, ox), order=3, mode="nearest")[60:60 + self.H, 120:120 + self.W]
        yy, xx = self._yx
        x, y = self.truth(n)
        g = moved + self._pattern + np.random.default_rng(1000 + n).normal(0, 2.0, (self.H, self.W))
        return (g + 60 * np.exp(-0.5 * ((xx - x) ** 2 + (yy - y) ** 2) / 2.0 ** 2)).astype(np.float32)


def test_zzzzz_propose_a_pan_that_speeds_up_is_measured_where_it_holds():
    """A following camera's pan changes speed. Over the long reach, 4 s, the pan measured is the average: on the frames
    before the camera speeds up it reads up to 0.34 px a frame where the scene moves 0.1, the still pass's frames
    brought on by it miss by up to 3.6 px, and every light on the shore leaves a residual that makes a row (the Find
    benchmark's V_BIRD_028: a pole top under a slow pan, then a faster move). Where the pan brings neither of the still
    pass's frames on better than leaving them, the pan of the half of the reach before the frame is the background's
    there (method section 148). Named to sort last, so that `--part K/N` deals no other test elsewhere; it draws
    nothing from the module's RNG."""
    print("\npropose: a pan that speeds up is measured where it holds")
    from mcdonald import propose
    clip = PanSpeedsUp()
    masks = vf.static_masks(clip)
    bad, bad_still = propose.not_scene(clip, masks), propose.not_scene(clip, masks, propose.EDGE_STILL)
    v = propose.long_again(clip, 124, propose.K, bad)
    check(v is not None and v[0] > clip.SLOW[0] + 0.1, "over the long reach the pan is the average of the slow and the fast",
          f"({v[0]:+.3f}, {v[1]:+.3f}) px a frame where the scene moves ({clip.SLOW[0]:+.3f}, {clip.SLOW[1]:+.3f})" if v else "nothing")

    def on_lights(frames):
        propose._init(clip, bad, propose.K, bad_still)
        hit, vbg = 0, []
        for m in frames:
            _, pk, vm, looked = propose._frame(m)
            hit += any(p[11] == 1 and min(np.hypot(p[0] - x, p[1] - y) for x, y in clip.lights(m)) <= 3.0 for p in pk)
            vbg += [vm] if looked else []
        return hit, vbg

    _, kept = on_lights([94])
    v94 = propose.long_again(clip, 94, propose.K, bad)
    check(len(kept) == 1 and v94 is not None and kept[0] == v94,
          "where the long reach's pan is near the scene's, it brings the still pass's frames on and stands",
          f"frame 94: ({kept[0][0]:+.3f}, {kept[0][1]:+.3f}) px a frame" if kept else "not looked at")
    frames = list(range(112, 139, 6))                      # the reach after running further into the faster move
    hit, vbg = on_lights(frames)
    check(hit == 0, "where it is far off, the still pass has no peak on the lights", f"on {hit} of {len(frames)} frames")
    check(len(vbg) == len(frames) and all(abs(w[0] - clip.SLOW[0]) < 0.015 and abs(w[1] - clip.SLOW[1]) < 0.015 for w in vbg),
          "and the background moves at the slow pan's speed there, the half before's",
          f"{len(vbg)} of {len(frames)} frames looked at, {min(w[0] for w in vbg):+.3f} to {max(w[0] for w in vbg):+.3f} px a frame" if vbg else "none")
    near = lambda p, where: float(np.median([min(np.hypot(p.track[m][0] - x, p.track[m][1] - y) for x, y in where(m))
                                             for m in p.frames])) < 3.0
    props = propose.find(clip, masks, procs=0)
    lit = [p for p in props if near(p, clip.lights)]
    check(not lit, "no row is on a light", f"{len(props)} rows, {len(lit)} on a light")
    check(bool(props) and near(props[0], lambda m: [clip.truth(m)]), "the bird is the first row",
          f"first row frames {props[0].frames[0]}-{props[0].frames[-1]}" if props else "no rows")
    # Taken back out (the long reach's pan as it is), on the CPU: the card's search has its own code, which this does not reach.
    here0, card0 = propose._pan_here, propose.ON_CARD
    propose._pan_here, propose.ON_CARD = (lambda clip, n, g0, pan, *a: pan), False
    try:
        hit0, _ = on_lights(frames)
        lit0 = [p for p in propose.find(clip, masks, procs=0) if near(p, clip.lights)]
    finally:
        propose._pan_here, propose.ON_CARD = here0, card0
    check(hit0 >= len(frames) - 1 and lit0, "without it the still pass has peaks on the lights, and they make rows",
          f"peaks on {hit0} of {len(frames)} frames, {len(lit0)} rows on a light")


class LoneTarget(SlowPan):
    """A bare infrared sky held still, a sensor's pattern and new noise every frame, and one bright target that the camera
    does not quite hold: it drifts 0.17 px a frame (Svanstrom's IR_HELICOPTER_039). Over 4 s it is the sharpest thing
    that moved, 20 px."""
    V = (0.17, 0.03)

    def __init__(self):
        from scipy import ndimage
        rng = np.random.default_rng(29)
        self._sky = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 30.0) * 600 + 60
        self._pattern = (rng.normal(0, 3.0, (self.H, self.W)) + ndimage.gaussian_filter(rng.normal(0, 1.0, (self.H, self.W)), 2.0) * 12.0
                         + np.tile(rng.normal(0, 2.0, self.W), (self.H, 1)))
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def truth(self, n):
        return 120.0 + self.V[0] * (n - 1), 110.0 + self.V[1] * (n - 1)

    def grey(self, n):
        yy, xx = self._yx
        x, y = self.truth(n)
        g = self._sky + self._pattern + np.random.default_rng(2000 + n).normal(0, 2.0, (self.H, self.W))
        return (g + 120 * np.exp(-0.5 * ((xx - x) ** 2 + (yy - y) ** 2) / 2.5 ** 2)).astype(np.float32)


def test_a_lone_target_is_not_the_background():
    """Over 4 s the registration has no `below` (a scene's own texture, panning, peaks above the sensor's pattern), so in
    a bare sky it can take the one bright thing that moved for the background: on the Find benchmark it read
    IR_HELICOPTER_039's helicopter (0.171 px a frame) as a background moving 0.175, and the helicopter, measured against
    itself and cancelled out of the still pass, went from first to eleventh. A pan is the background's only where it
    moves the reach's first frame onto its last better than leaving it (`onto`'s test): the target moved 20 px moves the
    whole frame's pattern with it, and fits no better (method section 95)."""
    print("\npropose: a lone target is not the background")
    from scipy import ndimage

    from mcdonald import propose
    clip = LoneTarget()
    masks = vf.static_masks(clip)
    bad = propose.not_scene(clip, masks)
    n = 120
    a, b = propose._long_frames(clip, n, propose.K)
    dx, dy, clear, below, own = propose.background_shift(clip.grey(a), clip.grey(b), ~bad, down=2, zero=1, peak=True)
    v = propose._long_speed((dx, dy, clear, below, own), a, b)
    check(v is not None and abs(v[0] - clip.V[0]) < 0.03 and abs(v[1] - clip.V[1]) < 0.03,
          "over 4 s the registration alone finds the target's motion, standing clear",
          f"({v[0]:+.3f}, {v[1]:+.3f}) px a frame, clear {clear:.1f}" if v else f"nothing (clear {clear:.1f})")
    moved = ndimage.shift(clip.grey(a), (dy, dx), order=1, mode="nearest")
    check(not propose._fits(clip.grey(b), moved, clip.grey(a), ~bad), "the frame moved by it fits the other no better")
    check(propose.long_again(clip, n, propose.K, bad) is None, "so it is not the background's motion")
    props = propose.find(clip, masks, procs=0)
    near = lambda p: float(np.median([np.hypot(p.track[m][0] - clip.truth(m)[0], p.track[m][1] - clip.truth(m)[1]) for m in p.frames])) < 3.0
    check(bool(props) and near(props[0]) and props[0].against_background > 0.1,
          "and the target is the first row, moving against a background held still",
          f"{len(props)} rows; first moves {props[0].against_background:.2f} px a frame against it" if props else "no rows")
    fits0 = propose._fits
    propose._fits = lambda *a: True                     # the test taken out
    try:
        v0 = propose.long_again(clip, n, propose.K, bad)
    finally:
        propose._fits = fits0
    check(v0 is not None, "without the test the target's motion is taken for the background's",
          f"({v0[0]:+.3f}, {v0[1]:+.3f})" if v0 else "nothing")


class Hoverer(PlantedClip):
    """Svanström's situation (the Find benchmark, 2026-11-19): a camera that follows its target holds a distant aircraft
    near still on the image, in a featureless sky. 30 frames a second, 320 x 256, a spot 5 px across, 80 grey levels at its peak, that moves
    0.04 px a frame (1.2 px a second) for the whole clip, on a sensor's pattern and noise (as `Crawler`'s). Over 2k
    frames and over half a second it has not moved clear of itself; over 2 s it has. `truth(n)` is its centre."""
    W, H, n0, fps = 320, 256, 1, 30.0
    P0, CONTRAST = (150.0, 110.0), 80

    def __init__(self, v=(0.04, 0.015), n1=240):
        super().__init__(v=v, n1=n1, seen=range(1, n1 + 1))
        from scipy import ndimage
        rng = np.random.default_rng(11)
        self._sky = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 30.0) * 600 + 60       # a smooth gradient
        self._pattern = (rng.normal(0, 3.0, (self.H, self.W)) + ndimage.gaussian_filter(rng.normal(0, 1.0, (self.H, self.W)), 2.0) * 12.0
                         + np.tile(rng.normal(0, 2.0, self.W), (self.H, 1)))
        self._noise = rng.normal(0, 2.0, (n1 + 1, self.H, self.W)).astype(np.float32)

    def grey(self, n):
        yy, xx = self._yx
        x, y = self.truth(n)
        g = self._sky + self._pattern + self._noise[n] + self.CONTRAST * np.exp(-0.5 * ((xx - x) ** 2 + (yy - y) ** 2) / 2.0 ** 2)
        return g.astype(np.float32)


def test_a_spot_the_camera_holds_still_is_proposed():
    """The Find benchmark's largest class of misses (method sections 72 and 90): a distant airplane or a hovering
    helicopter that a following camera holds still in a bare sky moves 0.03 to 0.1 px a frame. Neither the double
    difference at k nor the still pass over half a second sees it; a third residual over 2 s (`long_peaks`) does, where
    the scene holds still, and its rows are kept only where they are a spot with background all round them."""
    print("\npropose: a spot a following camera holds still, seen over 2 s")
    from mcdonald import propose
    clip = Hoverer()
    masks = vf.static_masks(clip)
    near = {n: [p for p in propose._frame_peaks(clip, masks, n) if np.hypot(p[0] - clip.truth(n)[0], p[1] - clip.truth(n)[1]) <= 3.0]
            for n in range(70, 171, 10)}
    check(not any(p[11] < 2 for pk in near.values() for p in pk), "over 2 frames and over half a second either side, it leaves nothing above the floor",
          f"on none of {len(near)} frames")
    got = [max(p[2] for p in pk if p[11] == 2) for pk in near.values() if any(p[11] == 2 for p in pk)]
    check(len(got) >= 0.7 * len(near) and min(got) > 6, "over 2 s either side, the long pass has it, and marks the peak as its own (2)",
          f"on {len(got)} of {len(near)} frames, {min(got):.0f} to {max(got):.0f} grey levels" if got else "on none")
    on = lambda p: p is not None and float(np.median([np.hypot(p.track[m][0] - clip.truth(m)[0], p.track[m][1] - clip.truth(m)[1])
                                                      for m in p.frames])) < 2.0
    props = propose.find(clip, masks, procs=0)
    first = props[0] if props else None
    if check(on(first), "it is the first row, on its path", f"{len(props)} rows"):
        check(first.residual == 2 and first.frames[-1] - first.frames[0] >= 120 and first.all_round >= (propose.LONG_SPOT or 0.0),
              "a row of the long pass, for most of the clip, and a spot with background all round it",
              f"residual {first.residual}, frames {first.frames[0]}-{first.frames[-1]}, all round {first.all_round:.2f}")
        check(abs(first.velocity[0] - clip.V[0]) < 0.03 and abs(first.velocity[1] - clip.V[1]) < 0.03, "at its velocity",
              f"({first.velocity[0]:+.3f}, {first.velocity[1]:+.3f}) for ({clip.V[0]:+.3f}, {clip.V[1]:+.3f})")
    long0, card0 = propose.long_peaks, propose.ON_CARD
    # the long pass taken out (in this process, procs=0, on the CPU: the card's search has its own long pass)
    propose.long_peaks, propose.ON_CARD = (lambda *a: []), False
    try:
        without = propose.find(clip, masks, procs=0)
    finally:
        propose.long_peaks, propose.ON_CARD = long0, card0
    check(not any(on(p) for p in without), "without the long pass it is on no row", f"{len(without)} rows")
    # The long pass's rows are held to what it is for: a spot. Its residual over 2 s has a peak on every edge that drifts
    # or flickers (a treeline, waves, a roofline under a slow pan); there all round is near 0 (method section 90).
    kept = lambda all_round, residual: propose.order([[list(range(10, 140)), [
        (100.0 + 0.02 * m, 80.0, 20.0, 5.0, 1, all_round, 100.0 + 0.02 * m, 80.0, 7.4, all_round, 9.0, residual) for m in range(10, 140)],
        (0.02, 0.0), 1]], {m: [] for m in range(150)}, {m: (0.0, 0.0) for m in range(150)}, {}, {})
    check(len(kept(0.6, 2)) == 1 and not kept(0.1, 2) and len(kept(0.1, 1)) == 1,
          "a row of the long pass is listed when it is a spot, and not when it is an edge; a row of the still pass either way")


def test_a_drift_read_off_the_slope_of_the_peak_at_zero_is_no_drift():
    """`still_again` leaves out the shifts within a coarse pixel of none, where what stays on the sensor peaks, and
    reads the background's drift from the highest of what is left. Where the peak at zero spreads past that pixel (a
    real drift of a coarse pixel or less merged with the sensor's peak), the highest of what is left is its slope, not a
    peak: on seven of the Find benchmark's infrared videos it was read as a drift of 2 coarse px a second on every frame
    (IR_HELICOPTER_010: 1.0 at zero, 0.88 one row down, 0.25 two), the scene was called drifting, and the still passes
    never ran. A shift is now a peak only where it is a local maximum of the correlation surface (method sections 72 and
    95)."""
    print("\npropose: the slope of the peak at zero is not a drift")
    from scipy import ndimage

    from mcdonald import propose
    rng = np.random.default_rng(5)
    H, W = 256, 320
    scene = ndimage.gaussian_filter(rng.normal(0, 1, (H + 8, W + 8)), 2.0) * 40
    pattern = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 1.0) * 60
    a = scene[4:4 + H, 4:4 + W] + pattern + rng.normal(0, 1.0, (H, W))
    b = scene[2:2 + H, 4:4 + W] + pattern + rng.normal(0, 1.0, (H, W))           # the scene 2 px down: one coarse pixel
    ok = np.ones((H, W), bool)
    found = propose.background_shift(a, b, ok, down=2, zero=1)
    dx0, dy0, clear0, below0 = found
    check(clear0 >= propose.CLEAR and abs(dy0) >= 3.0,
          "the highest shift left is two coarse pixels down, on the slope of the peak at zero, and stands clear",
          f"({dx0:+.1f}, {dy0:+.1f}) px, clear {clear0:.1f}")
    found1 = propose.background_shift(a, b, ok, down=2, zero=1, peak=True)
    check(found1[:4] == found and found1[4] is False, "asked whether it is a peak of its own: the same reading, and no",
          f"{found1[4]}")
    v0 = propose._still_speed(found, 0, 30)
    again, sloped = propose._still_reading(found1, 0, 30)
    check(v0 is not None and again is None and sloped,
          "a drift the second would have read from it (over 30 frames) is no drift, and said to be the slope",
          f"read as ({v0[0]:+.3f}, {v0[1]:+.3f}) px a frame" if v0 else "no drift read")

    # Where that is so, the long pass looks and the still pass does not (method section 95): on frames M4 alone opened,
    # the still pass's rows were scenery and raised the visible clips' output on nothing by a sixth.
    clip = Hoverer()
    masks = vf.static_masks(clip)
    reading0, still0, called = propose._still_again2, propose.still_peaks, []
    propose.still_peaks = lambda *args: called.append(args[1]) or still0(*args)
    try:
        for sloped in (True, False):
            propose._still_again2 = lambda *args, s=sloped: (None, s)
            called.clear()
            pk = propose._frame_peaks(clip, masks, 120)
            check(bool(called) is not sloped and any(p[11] == 2 for p in pk),
                  "a frame whose drift was the slope: the long pass looks, the still pass does not" if sloped else
                  "a frame held still: both slow passes look", f"still pass called {len(called)}, long-pass peaks {sum(p[11] == 2 for p in pk)}")
    finally:
        propose._still_again2, propose.still_peaks = reading0, still0


def _pid(x):
    import os
    return os.getpid()


def test_a_frame_is_read_the_quick_way_and_the_same_way():
    """`clip.grey_of` and `chroma_of`: what `rgb.mean(2)` and `rgb.max(2) - rgb.min(2)` give, bit for bit,
    at a fifth and a fifteenth of the time -- every stage reads every frame through them. An integer
    frame takes the slow way, as `mean` promotes it."""
    from mcdonald.clip import chroma_of, grey_of
    rng = np.random.default_rng(7)
    f = rng.uniform(0, 255, (48, 64, 3)).astype(np.float32)
    f[3, 4], f[5, 6], f[7, 8] = (255, 0, 0), (1e-3, 200.5, 255), (0.1, 0.2, 0.3)
    g = grey_of(f)
    check(np.array_equal(g, f.mean(2)) and g.dtype == f.mean(2).dtype, "grey_of is mean(2), bit for bit, on a float32 frame")
    d = f.astype(np.float64)
    check(np.array_equal(grey_of(d), d.mean(2)), "and on a float64 one")
    check(np.array_equal(chroma_of(f), f.max(2) - f.min(2)), "chroma_of is max(2) - min(2)")
    u = f.astype(np.uint8)
    check(np.array_equal(grey_of(u), u.mean(2)) and np.array_equal(chroma_of(u), u.max(2) - u.min(2)),
          "and an integer frame gives what the reductions give too")


def test_the_fft_convolution_is_scipys_to_the_bit():
    """`forensics.fftconvolve` is scipy.signal's on scipy.fft alone (the window's start no longer imports
    scipy.signal for it): the same transforms at the same sizes, so the same numbers."""
    from scipy.signal import fftconvolve as scipys
    rng = np.random.default_rng(3)
    for dt in (np.float32, np.float64):
        a, b = rng.normal(size=(61, 77)).astype(dt), rng.normal(size=(9, 12)).astype(dt)
        for mode in ("full", "same", "valid"):
            ours, theirs = vf.fftconvolve(a, b, mode), scipys(a, b, mode)
            check(ours.shape == theirs.shape and ours.dtype == theirs.dtype and np.array_equal(ours, theirs),
                  f"{mode}, {np.dtype(dt).name}: the same numbers, bit for bit",
                  f"max |diff| {np.abs(ours - theirs).max() if ours.shape == theirs.shape else 'shape'}")


def test_the_detector_by_fft_finds_the_same_spots():
    """From 9 px the spot kernel is applied by FFT (direct correlation is 21 s a frame at 45 px, 0.4 by
    FFT): the same spots, in the same order, at the same positions, the responses to a part in a
    million -- on a frame with spots of four sizes, both polarities, every size the link may choose."""
    rng = np.random.default_rng(11)
    yy, xx = np.mgrid[:480, :640]
    g = 60 + rng.normal(0, 3, (480, 640))
    for (x, y), w, amp in (((200, 200), 4.0, 120), ((400, 180), 9.0, 80), ((300, 300), 15.0, 60), ((480, 320), 3.0, -50)):
        g += amp * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * w ** 2))
    g = np.clip(g, 0, 255).astype(np.float32)
    bad = np.zeros(g.shape, bool)
    for size in (9.0, 15.0, 21.0, 31.0, 45.0):
        for dark in (False, True):
            direct = vf.source_candidates(g, bad, size, dark, n_max=None, min_resp=5.0, fft=False)
            by_fft = vf.source_candidates(g, bad, size, dark, n_max=None, min_resp=5.0, fft=True)
            same = len(direct) == len(by_fft) and all(a[:2] == b[:2] and abs(a[2] - b[2]) <= 1e-5 * max(abs(a[2]), 1.0)
                                                      for a, b in zip(direct, by_fft))
            check(same, f"size {size:g}, {'dark' if dark else 'bright'}: the {len(direct)} spots are the same by FFT",
                  "" if same else f"direct {direct[:3]} fft {by_fft[:3]}")
    check(vf.spot_response(g, 5.0).dtype == vf.spot_response(g, 9.0).dtype == np.float32, "and the response keeps the frame's precision either way")


def test_pools_are_no_larger_than_the_cpus_there_are_to_run_them():
    """Under a batch scheduler the machine has twelve CPUs and the job has four. `os.cpu_count()`
    says twelve; ten worker processes on four CPUs finish no sooner and take ten processes' memory."""
    print("\nprogress: pools follow the allocation, not the machine")
    import os
    from mcdonald import autolink, progress
    here = progress.cpus()
    check(1 <= here <= (os.cpu_count() or 1), "cpus() is what this process may run on", f"{here} of {os.cpu_count()}")
    keep = os.environ.get("SLURM_CPUS_PER_TASK")
    os.environ["SLURM_CPUS_PER_TASK"] = "2"
    try:
        pids = set(progress.pooled(6, _pid, range(24)))
        check(progress.cpus() == min(2, here) and len(pids) <= 2 and autolink.default_procs() == min(2, here),
              "in a two-CPU job a pool asked for six has two, and so has the link's", f"{len(pids)} worker processes")
    finally:
        if keep is None:
            del os.environ["SLURM_CPUS_PER_TASK"]
        else:
            os.environ["SLURM_CPUS_PER_TASK"] = keep


def test_a_person_can_say_how_many_cpus_to_use():
    """Jacob, 2026-10-11: "mcdonald CLI should have an optional flag to choose the maximum number of CPU cores to
    allow". `--cpus N`, before the command or after it, caps every pool (MCDONALD_CPUS, so the processes it starts
    see it too), the link's included; it is never more than there are, and a bad number is a usage error."""
    print("\nprogress: --cpus N caps every pool")
    import os
    from mcdonald import autolink, cli, progress
    keep = os.environ.pop(progress.CPUS_VAR, None)
    here = progress.cpus()
    try:
        rest = cli.take_cpus(["--cpus", "2", "run", "PR113", "--json"])
        check(rest == ["run", "PR113", "--json"] and os.environ[progress.CPUS_VAR] == "2" and progress.cpus() == min(2, here)
              and progress.cpus(allowed=False) == here, "--cpus 2 before the command: taken out, and two is the most",
              f"{rest}, cpus() {progress.cpus()} of {here}")
        pids = set(progress.pooled(6, _pid, range(24)))
        check(len(pids) <= 2 and autolink.default_procs() == min(2, here) and progress.workers(None) <= 2,
              "a pool asked for six has two, and so has the link's", f"{len(pids)} worker processes")
        check(cli.take_cpus(["layers", "PR113", "--cpus=1"]) == ["layers", "PR113"] and progress.cpus() == 1,
              "--cpus=1 after the command says the same")
        cli.take_cpus(["--cpus", str(here + 100), "run", "x"])
        check(progress.cpus() == here, "more than there are is all there are", f"{progress.cpus()} of {here}")
        bad = []
        for argv in (["--cpus"], ["--cpus", "0", "run"], ["--cpus=two", "run"], ["--cpus", "-1", "run"]):
            try:
                cli.take_cpus(argv)
            except ValueError:
                bad.append(argv)
        check(len(bad) == 4 and cli.main(["--cpus", "0", "run", "x"]) == cli.EXIT_USAGE,
              "no number, 0, a word or a negative one is a usage error", f"{len(bad)} of 4 refused")
        progress.limit_cpus(None)
        check(progress.CPUS_VAR not in os.environ and progress.cpus() == here, "and the limit can be lifted")
    finally:
        os.environ.pop(progress.CPUS_VAR, None)
        if keep is not None:
            os.environ[progress.CPUS_VAR] = keep


def test_a_large_machine_runs_no_more_than_most_workers():
    """Jacob, 2026-11-13: "is there an optimal number of CPUs for mcDonald GUI to use? Right now the default is the
    system maximum". Measured on arthur (48 cores, 96 threads): whole runs were fastest at 32 to 48 worker processes
    and slower at 64 and 88; under 32, a worker for each hardware thread was best. So nobody's choice is every CPU to
    MOST_WORKERS, the link's included; a caller's count and a person's (`--cpus`, Preferences) are used as given, to
    what there are. Held here with MOST_WORKERS lowered to 2."""
    print("\nprogress: no more than MOST_WORKERS unless someone says")
    import os
    from mcdonald import autolink, progress
    keep, most = os.environ.pop(progress.CPUS_VAR, None), progress.MOST_WORKERS
    here = progress.cpus()
    try:
        progress.MOST_WORKERS = 2
        check(progress.default_workers() == min(2, here) == progress.default_workers(allowed=False)
              and progress.workers(None) <= 2 and autolink.default_procs() <= 2,
              "nobody's choice: every CPU, to MOST_WORKERS, the link's too", f"{progress.workers(None)} of {here}")
        pids = set(progress.pooled(None, _pid, range(24)))
        check(len(pids) <= 2, "a pool nobody sized has that many", f"{len(pids)} worker processes")
        if here >= 3:
            check(progress.workers(3) == 3, "a caller's own count is not held to it", f"{progress.workers(3)}")
            progress.limit_cpus(3)
            check(progress.default_workers() == 3 and progress.workers(None) == 3 and autolink.default_procs() == 3
                  and progress.default_workers(allowed=False) == 2,
                  "nor is a person's (--cpus, Preferences)", f"{progress.default_workers()}")
    finally:
        progress.MOST_WORKERS = most
        os.environ.pop(progress.CPUS_VAR, None)
        if keep is not None:
            os.environ[progress.CPUS_VAR] = keep
    # A pool's worker is a daemonic process and may start no pool of its own: there `workers` is 0 and a stage's
    # pooled work runs in line. The controls' rejudge judges tracks inside a pool's workers, and since 2026-11-13
    # `flicker.background_windows` pools the background apertures' windows: the same windows there as here.
    from mcdonald import flicker
    ctx = progress.context()
    with ctx.Pool(1) as pool:
        inside = pool.apply(progress.workers, (4,))
        got = pool.apply(_background_windows_drawn)
    here_got = _background_windows_drawn()
    check(inside == 0 and got == here_got and here_got is not None and here_got[1] > 0,
          "inside a pool's worker no pool is started: the background apertures' windows are read in line there, the same "
          "as on a pool here", f"workers {inside} there; {here_got} here, {got} there")


def _background_windows_drawn():
    """`flicker.background_windows` of four drawn apertures of noise, 300 frames at 30 a second (for the check above,
    at module level so that a pool's worker can run it)."""
    from mcdonald import flicker
    rng = np.random.default_rng(20261114)
    bgs = [f"background {i}" for i in range(4)]
    own = {b: list(rng.normal(0, 40, 300)) for b in bgs}
    return flicker.background_windows(None, own, "object", bgs, list(range(1, 301)), 30.0, [], [], flicker.TOP * 15.0, 1000.0)


def _square(x):
    return x * x


def test_a_long_step_says_how_far_it_has_got_and_can_be_stopped():
    """The measuring stages were minutes of silence: Pool.map says nothing until it
    returns, and someone at the window could not tell working from hung."""
    print("\nprogress: a long step counts, and stops when asked")
    import io
    from mcdonald import progress as pg
    seen = []
    out = pg.pooled(2, _square, range(7), progress=lambda *a: seen.append(a), what="squares")
    check(out == [x * x for x in range(7)], "pooled gives what Pool.map gives, in order", str(out))
    check(seen[0] == ("squares", 0, 7) and seen[-1] == ("squares", 7, 7) and [d for _, d, _ in seen] == list(range(8)),
          "and says how far it has got after every item", f"{len(seen)} calls")
    seen, asked = [], []
    try:
        pg.pooled(2, _square, range(50), progress=lambda *a: seen.append(a), stop=lambda: asked.append(1) or len(asked) >= 3, what="squares")
        stopped = False
    except pg.Stopped:
        stopped = True
    check(stopped and seen[-1][1] == 3, "asked to stop, it stops at the next item and says so by raising Stopped", f"at {seen[-1][1]} of 50")
    got = list(pg.counted("abc", lambda *a: seen.append(a), what="letters"))
    check(got == list("abc") and seen[-1] == ("letters", 3, 3), "a plain loop has the same courtesy")
    check(pg.left(1, 100, 10.0) is None and pg.left(10, 100, 1.0) is None and abs(pg.left(25, 100, 50.0) - 150.0) < 1e-9,
          "time left is said only once there is a rate to say it from", f"{pg.left(25, 100, 50.0):.0f} s")
    check(pg.clock(65) == "1:05" and pg.clock(3723) == "1:02:03", "as a clock")
    pipe = io.StringIO()
    say = pg.to_stderr(pipe, every=0.0)
    say("step 5 of 9 · layers: comparing pairs of frames", 0, 4)
    say("step 5 of 9 · layers: comparing pairs of frames", 2, 4)
    say("step 6 of 9 · scale")
    lines = pipe.getvalue().splitlines()
    check(len(lines) == 4 and lines[0].endswith("step 5 of 9 · layers: comparing pairs of frames") and lines[0].startswith("[")
          and "2 of 4" in lines[2] and lines[3].endswith("step 6 of 9 · scale"),
          "on a command line a step is a line with the seconds gone, and its count is said beneath it", repr(lines[2].strip()))


# ---------------------------------------------------------------- every CPU (2026-10-09)
def _threads_here(_):
    return tuple(os.environ.get(k) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))


def _late_square(x):
    import time
    time.sleep(0.02 * ((7 * x) % 5))                       # the jobs finish out of order
    return x * x


def test_pools_take_every_cpu_as_far_as_memory_allows():
    """Until 2026-10-09 a pool had ten workers at most and Follow's eight, whatever the machine: a
    machine of 32 CPUs used ten. Now a pool has one for every CPU this process may use -- unless the
    memory free has room for fewer, at what a worker holds for frames of the clip's size -- and a
    stage's jobs are handed out in runs short enough that every worker gets some."""
    print("\nprogress: a worker for every CPU, as far as memory allows")
    from mcdonald import progress as pg
    here = pg.cpus()
    free = pg.free_memory()
    check(free is None or free > 0, "the memory free is read here, or said to be unknown",
          "unknown" if free is None else f"{free / 2 ** 30:.1f} GB")
    keep = pg.free_memory
    each = pg.WORKER_BASE + pg.WORKER_PER_PIXEL * 1920 * 1080
    try:
        pg.free_memory = lambda: 2 ** 40
        check(pg.workers() == here and pg.workers(10 ** 6) == here and pg.workers(1) == 1 and pg.workers(0) == 0,
              "with memory to spare: one a CPU, no more than the CPUs whatever is asked, and 0 for none (in this process)",
              f"{pg.workers()} of {here} CPUs")
        pg.free_memory = lambda: int(2.5 * each / pg.SPARE)
        small = pg.workers(pixels=640 * 512)
        check(pg.workers() == min(here, 2) and small >= pg.workers() and (here <= 2 or small > 2),
              "with room for two workers' 1080p frames, two -- and more for smaller frames", f"{pg.workers()}, {small} at 640 x 512")
        pg.free_memory = lambda: 0
        check(pg.workers() == 1, "with no room at all, still one")
        pg.free_memory = lambda: None
        check(pg.workers() == here, "and memory that cannot be read limits nothing")
    finally:
        pg.free_memory = keep
    check(pg.chunk(60, 32, 8) == 2 and pg.chunk(60, 4, 8) == 8 and pg.chunk(5, 10, 8) == 1 and pg.chunk(7, 2, 1) == 1,
          "runs of a stage's own length, shorter where there are too few to go round: 60 pairs in twos on 32 workers")
    pool = pg.pool_of(3)
    try:
        seen = []
        got = list(pg.streamed(pool, _late_square, range(12), progress=lambda *a: seen.append(a), what="squares", ahead=4))
    finally:
        pool.terminate()
        pool.join()
    check(got == [x * x for x in range(12)] and seen[-1] == ("squares", 12, 12),
          "a stream of results comes back in order, however the jobs finish, with no more than a few out at once")


def test_a_pool_s_workers_have_one_library_thread_each():
    """A worker whose numpy starts a thread for every CPU, times a worker for every CPU, is thousands of
    threads. The batch scripts set the libraries' threads to one; nobody does that for a person at the
    window, so the pools do it for their own processes, and leave this one's as it was."""
    print("\nprogress: numpy's own threads, one in each worker")
    from mcdonald import progress as pg
    keep = {k: os.environ.get(k) for k in pg.ONE_THREAD}
    os.environ.update({k: "7" for k in pg.ONE_THREAD})
    try:
        got = set(pg.pooled(2, _threads_here, range(4)))
        check(got == {("1", "1", "1")}, "every worker has one thread for OpenMP, OpenBLAS and MKL, whatever this process has",
              str(got))
        check(all(os.environ[k] == "7" for k in pg.ONE_THREAD), "and this process keeps the seven it was given")
    finally:
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _fields(p):
    import dataclasses
    return repr(dataclasses.asdict(p)) + p.why


def test_the_stages_find_the_same_on_a_pool_as_in_one_process():
    """2026-10-09: Find feeds one pool every frame at once (it waited for each block of 90); groups and
    flicker read their frames on a pool (they read them in one process, one after another); tether
    reads its frames ahead on threads, as the static masks read and reduce theirs. Each frame is the
    same arithmetic wherever it is done, and what comes of the frames is put together here in their
    order: the same, to the bit."""
    print("\nevery CPU: the same answers on a pool as in one process")
    from mcdonald import flicker, groups, propose, tether
    clip = PlantedClip(n1=24, seen=range(1, 13))
    one, many = vf.static_masks(clip, threads=1), vf.static_masks(clip, threads=4)
    check(one.keys() == many.keys() and all(np.array_equal(one[k], many[k]) for k in one),
          "the static masks on four threads are those of one", ", ".join(sorted(one)))
    a = list(propose.search(clip, one, procs=0, block=8))
    b = list(propose.search(clip, one, procs=2, block=8))
    check([d for d, _, _ in a] == [d for d, _, _ in b] == [8, 16, 20]
          and all([_fields(p) for p in x] == [_fields(p) for p in y] for (_, _, x), (_, _, y) in zip(a, b)) and a[-1][2],
          "Find: the same proposals, block by block, from one pool fed every frame", f"{len(a[-1][2])} proposals")
    masks = dict(blocks=np.zeros((480, 640), bool), graphics=np.zeros((480, 640), bool), colour=True)
    track = {n: _Flock("rigid").centre(n) for n in range(1, 91)}
    x, y = groups.members(_Flock("rigid"), track, masks, procs=0), groups.members(_Flock("rigid"), track, masks, procs=3)
    check(repr(x) == repr(y) and len(x[0]) >= 6, "groups: the same members, spots and background shifts",
          f"{len(x[0])} members, {sum(len(v) for v in x[1].values())} spots")
    beat = lambda: _Beating([(4.0, 0.3, 0.0), (7.0, 0.2, 90.0)])
    tracks = {f"member {j}": {n: beat().at(j, n) for n in range(1, 151)} for j in (0, 1)}
    x = flicker.curves(beat(), tracks, list(range(1, 151)), procs=0)
    y = flicker.curves(beat(), tracks, list(range(1, 151)), procs=3)
    check(repr(x) == repr(y) and len(x) == 2 + len(flicker.BACKGROUND), "flicker: the same brightness in every aperture",
          f"{len(x)} apertures")
    ns = sorted(track)
    for cache in (True, False):
        here, there = (tether.Frames(_Flock("rigid"), masks, track, 60, cache=cache, procs=p) for p in (0, 3))
        same = True
        for _ in range(2):                                   # the first pass reads; the second reads again, or what was kept
            for (n, g, bad), (m, h, bad2) in zip(here.each(ns), there.each(ns)):
                same &= n == m and np.array_equal(g, h) and np.array_equal(bad, bad2) and g.dtype == h.dtype
        check(same, f"tether: the same frames and masks on both passes, {'kept' if cache else 'read again'} between them")


def test_layers_rate_over_the_whole_track():
    """The object's rate against the background in one-second windows over its whole track, every second once
    (`layers.over_track`, session 12): where the background was read on only part of the track, the windows of its own
    readings are the rate of those stretches alone. PR44's bird, along a still background, was 21.8 px/s by them at
    f7f7fad and 28.0 at 82f6c13 (other stretches read); over the whole track 32.3 and 32.6. Not a net rate: one that
    turns back would cancel (PR135's member, 99 px/s a second, was 8 net)."""
    from mcdonald import layers
    fps, k, half = 30.0, 5, 15
    rng = np.random.default_rng(3)
    t = np.arange(400) / fps
    rate = lambda trk, bg: layers._spread(vf.windowed(layers.over_track(trk, bg, k, fps, half)[0], 0, 399, k, half, 24))
    x = 25.0 * t + 4.0 * np.sin(2 * math.pi * t / 3.0)        # 25 px/s on average, faster and slower along the way
    trk = {n: (100.0 + x[n] + rng.normal(0, 0.2), 300.0 + rng.normal(0, 0.2)) for n in range(400)}
    late = {n: (100.0 + 25.0 * t[n] + (25.0 * t[n] if n > 300 else 0.0), 300.0) for n in range(400)}    # twice as fast late on
    still = {n: (rng.normal(0, 0.3), rng.normal(0, 0.3)) for n in list(range(40, 120)) + list(range(300, 340))}
    still[100] = (240.0, 30.0)                                  # one pair read something moving
    s, read = layers.over_track(trk, still, k, fps, half)
    o = rate(trk, still)
    check(abs(o["median"] - 25.0) < 1.0 and len(s) == 395 and abs(read - 120 / 395) < 0.01,
          "the rate over the whole track against a background read on a third of it, with one bad reading: the track's own",
          f"median {o['median']:.2f} px/s, {o['windows']} windows, read on {read:.0%}")
    part = {n: v for n, v in still.items() if n < 120}
    check(abs(rate(late, part)["median"] - 25.0) < 1.0 and rate(late, part)["windows"] > 350,
          "every second counts once: a background read only early on does not leave out the late stretch, nor let it "
          "outweigh the rest", f"{rate(late, part)['median']:.2f}")
    pan = {n: (-60.0, 0.0) for n in range(0, 395, 7)}           # a camera panning at 60 px/s, read every seventh pair
    o = rate({n: (p[0] - 60.0 * n / fps, p[1]) for n, p in trk.items()}, pan)
    check(abs(o["median"] - 25.0) < 1.0, "and under a pan the background is taken out pair by pair", f"{o['median']:.2f}")
    back = {n: (100.0 + 30.0 * (t[n] if n < 200 else 2 * t[200] - t[n]), 300.0) for n in range(400)}   # out and back
    o = rate(back, still)
    check(abs(o["median"] - 30.0) < 1.0, "one that goes out and back moved 30 px/s, not the nothing of its net",
          f"{o['median']:.2f}")
    check(layers.over_track(trk, {}, k, fps, half) == ({}, 0.0) and layers.over_track({}, still, k, fps, half) == ({}, 0.0),
          "nothing without both")


def test_layers_second_pass_shared_out_is_the_same():
    """2026-10-09: a held-still window's second pass is many seconds, and a still scene has few windows
    (four on PR113, so all but four workers waited). Its rows of templates are shared among the workers
    now, and the field joined before it is judged -- zero shift allowed where the window is held still,
    or where with zero left out under a fifth of its templates are good -- as `shift_field_auto` judges
    the whole: the same rows as `_again`'s, to the bit, for a drifting scene, a still one, and one
    whose templates find nothing with zero left out (frames of noise)."""
    print("\nlayers: a second pass shared among workers is the window's own")
    from scipy import ndimage
    from mcdonald import layers
    h, w = 480, 720
    scene = isotropic(h + 80, w + 80, scale=4.0)
    pattern = RNG.normal(0, 1, (h, w)) * 6 + np.tile(RNG.normal(0, 1, w) * 4, (h, 1))

    class Drawn:
        H, W, n0, n1, fps = h, w, 1, 40, 30.0
        v, noise = (0.0, 0.0), False

        def rgb(self, n):
            if self.noise:
                g = np.random.default_rng(n).normal(128, 30, (h, w))
            else:
                g = ndimage.shift(scene, (self.v[1] * n, self.v[0] * n), order=3)[40:40 + h, 40:40 + w] * 0.15 + pattern
            return np.repeat(g[:, :, None], 3, 2)

    none = np.zeros((h, w), bool)
    for v, noise, name in (((-0.30, -0.14), False, "a drifting scene"), ((0.0, 0.0), False, "a still one"),
                           ((0.0, 0.0), True, "frames of noise")):
        clip = Drawn()
        clip.v, clip.noise = v, noise
        layers._G.clear()
        layers._G.update(clip=clip, masks=dict(blocks=none, graphics=none, colour=True), rows=None, k=5, reach=245,
                         pos=None, longer=30)
        ref = layers._again(1)
        got = layers.second_pass(None, [1], h, 5, 30, parts=3)[0]
        check(np.array_equal(ref[0], got[0]) and ref[1] == got[1], f"{name}: the window's rows, in three parts",
              f"{len(ref[0])} rows, {'still' if ref[1] else 'moved'}")
        # 2026-11-14: the first pass's pairs in chains a, a+k, a+2k, ..., each frame read and filtered once
        # (`_first_chain`): each pair's rows and verdict are `_first`'s, to the bit
        pairs = list(range(1, 36))
        cs = layers.chains(pairs, 5)
        chained = dict(r for c in cs for r in layers._first_chain(c))
        one = {a: layers._first(a) for a in pairs[:12]}
        check(sorted(x for c in cs for x in c) == pairs and max(len(c) for c in cs) == layers.CHAIN
              and all(np.array_equal(one[a][0], chained[a][0]) and one[a][1] == chained[a][1] for a in one),
              f"{name}: the first pass's pairs in chains, each frame read once: every pair's rows and verdict the same",
              f"{len(cs)} chains of {len(pairs)} pairs")


class _Gained(_Beating):
    """_Beating's points on a textured background (so that an aperture's contrast over its ring is not nothing), with
    the whole frame's brightness -- texture, grain, points and all -- swinging by `share` at `hz`: a camera's gain
    changing, or a display's brightness as a phone films it. Every aperture carries it at once."""

    def __init__(self, beats, hz, share, v=(0.37, 0.21)):
        super().__init__(beats, v)
        self.gain = (hz, share)
        from scipy import ndimage
        t = ndimage.gaussian_filter(np.random.default_rng(7).normal(0, 1, (self.H, self.W)), 6.0)
        self.texture = 4 * t / t.std()                        # 4 grey levels rms of cloud-like texture, so an aperture has contrast

    def rgb(self, n):
        if n not in self.cache:
            g = 60 + self.texture + np.random.default_rng(n).normal(0, 2, (self.H, self.W))
            yy, xx = np.mgrid[-7:8, -7:8]
            for j, (hz, share, ph) in enumerate(self.beats):
                x, y = self.at(j, n)
                xi, yi = int(round(x)), int(round(y))
                a = 120 * (1 + share * np.sin(2 * np.pi * hz * n / self.fps + np.radians(ph)))
                g[yi - 7:yi + 8, xi - 7:xi + 8] += a * np.exp(-((xx - (x - xi)) ** 2 + (yy - (y - yi)) ** 2) / 2.0)
            gh, gs = self.gain
            g = g * (1 + gs * np.sin(2 * np.pi * gh * n / self.fps))
            self.cache[n] = np.clip(g, 0, 255)[..., None].repeat(3, 2).astype(np.uint8)
        return self.cache[n]


def test_the_lomb_scargle_periodogram_and_its_false_alarm_probability():
    """The astronomer's tests (2026-10-15, item 7 of the flicker docstring): the strongest beat again by the Lomb-Scargle
    periodogram, which takes the samples it is given and no others -- a held picture or a lost frame is a missing sample
    -- with Baluev's false-alarm probability and the sampling's own rhythms read off its spectral window. The numbers are
    astropy's (checked against its exact method where astropy is installed); on every frame of an even cadence the peak
    is where the Hann spectrum's is, with no line of the sampling; a clip holding every picture three frames keeps a
    third of its frames as samples, and its window has a line at a third of the frame rate."""
    print("\nflicker: the Lomb-Scargle periodogram, its false-alarm probability and the sampling's own rhythm")
    from mcdonald import flicker
    say = lambda *a: None
    rng = np.random.default_rng(5)
    t = np.sort(rng.uniform(0, 5, 120))
    y = 0.3 * np.sin(2 * np.pi * 4.2 * t) + rng.normal(0, 0.5, 120)
    freqs = np.linspace(0.5, 12, 3000)
    P = flicker.lombscargle(t, y, freqs)
    k = int(np.argmax(P))
    fap = flicker.fap_baluev(P[k], t, 0.0, 12.0)
    check(abs(freqs[k] - 4.2) < 0.1 and fap < 0.05, "120 uneven samples of a 4.2-Hz sinusoid in noise: the peak at 4.2 Hz, "
          "unlikely by chance", f"{freqs[k]:.2f} Hz, power {P[k]:.2f}, FAP {fap:.2e}")
    try:
        from astropy.timeseries import LombScargle
    except ImportError:
        LombScargle = None
    if LombScargle is not None:
        ls = LombScargle(t, y)
        Pa = ls.power(freqs, normalization="standard", method="slow")
        fa = float(ls.false_alarm_probability(P[k], method="baluev", maximum_frequency=12.0))
        check(float(np.max(np.abs(P - Pa))) < 1e-9 and abs(fap - fa) <= 1e-3 * fa,
              "the same numbers as astropy's exact method and its Baluev false-alarm probability over the same band",
              f"power differs by {float(np.max(np.abs(P - Pa))):.1e}; FAP {fap:.6e} against {fa:.6e}")
    else:
        print("  SKIP  astropy is not installed: the periodogram is not checked against it")
    W = flicker.window(np.arange(0, 150, 3) / 30.0, np.array([5.0, 10.0, 15.0]))
    check(W[1] > 0.99 and W[0] < 0.01 and W[2] < 0.01, "every third frame of 30 a second: the window is 1 at 10 Hz, nought at 5 and 15",
          str(W.round(3)))
    one = _Beating([(8.0, 0.2, 0)])
    f = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say).fields
    p, ls_ = f["curves"]["member 0"], f["astro"]["member 0"]["lombscargle"]
    check(abs(ls_["hz"] - p["hz"]) <= p["resolution_hz"] and ls_["fap"] < 1e-6 and ls_["dropped"] == 0 and not ls_["window_lines_hz"]
          and ls_["at_a_window_line"] is False,
          "an 8-Hz beat on every frame: the Lomb-Scargle peak is the spectrum's, its false-alarm probability under a millionth, "
          "no frame left out and no line of the sampling", f"{ls_['hz']:.2f} Hz, FAP {ls_['fap']:.1e}, kept {ls_['kept']}")
    rng = np.random.default_rng(34)
    level = np.repeat(1 + 0.2 * rng.normal(size=60), 3)[:152]
    held = _Held(np.r_[level[:1], level], hold=3, width=1.5)
    g = flicker.measure(held, {"object": {n: held.at(0, n) for n in range(1, 151)}}, say=say).fields
    ls_ = g["astro"]["object"]["lombscargle"]
    check(ls_["dropped"] >= 90 and ls_["kept"] <= 60 and any(abs(L - held.fps / 3) < 0.3 for L in ls_["window_lines_hz"]),
          "every picture held three frames: two frames in three are missing samples, and the sampling's rhythm, a third of "
          "the frame rate, is a line of its window", f"kept {ls_['kept']}, dropped {ls_['dropped']}, lines {[round(v, 1) for v in ls_['window_lines_hz']]}")
    flicker.GATE_ASTRO, p_max = True, flicker.P_MAX
    try:
        h = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say).fields
        flicker.P_MAX = 0.0                                   # no scrambled copy may stand as high: 1 in 201 always does
        i = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say).fields
    finally:
        flicker.GATE_ASTRO, flicker.P_MAX = False, p_max
    check(h["beats"] is True and h["strong"] == ["member 0"] and i["beats"] is False and i["strong"] == []
          and "astronomer's tests" in (i.get("finding") or "") and "scrambled" in (i.get("finding") or ""),
          "with GATE_ASTRO the tests decide as well: the beat stands at P_MAX 0.01 and falls at a P_MAX of nought, and the "
          "finding says which test; off by default, they report", f"{h['beats']} / {i['beats']}: {str(i.get('finding'))[:90]}")


def test_a_beat_stands_over_its_scrambled_copies_and_a_constant_does_not():
    """The curve's strongest held against copies of itself scrambled in chunks (Kepler's scrambled runs; Theiler's
    surrogates): the chunks keep the grain, the codec and the frame-to-frame jitter and their order destroys every
    rhythm. An 8-Hz beat stands over 99 in 100 of its copies; a constant point's strongest does not."""
    print("\nflicker: a beat stands over its scrambled copies")
    from mcdonald import flicker
    say = lambda *a: None
    one = _Beating([(8.0, 0.2, 0)])
    f = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say).fields
    sc = f["astro"]["member 0"]["scramble"]
    check(sc["p"] <= 0.01 and sc["stands"] > sc["needed"] and sc["runs"] == flicker.SCRAMBLES and sc["valid_above_hz"] > flicker.LOW,
          "an 8-Hz beat: under 1 in 100 of its scrambled copies stand as high", f"p {sc['p']:.3f}, {sc['stands']:.0f}x against {sc['needed']:.0f}x needed")
    still = _Beating([(0, 0, 0)])
    g = flicker.measure(still, {"member 0": {n: still.at(0, n) for n in range(1, 151)}}, say=say).fields
    sc = g["astro"]["member 0"]["scramble"]
    check(sc["p"] > 0.05, "a constant point: its strongest is what the grain makes, as the copies do", f"p {sc['p']:.3f}")
    rng = np.random.default_rng(11)
    ps = [flicker.scrambled(rng.normal(0, 1, 150), 30.0)["p"] for _ in range(12)]
    check(min(ps) > 0.005 and max(ps) > 0.2, "on curves of grain alone the chance is spread, not small",
          ", ".join(f"{p:.2f}" for p in ps))


def test_a_gain_the_whole_frame_shares_is_the_backgrounds_common_mode():
    """A camera's gain changing, or a display's brightness as a phone films it, is in every aperture at once: the first
    components of the background apertures' curves (SysRem/TFA), regressed out of the object's, take it with them
    and leave a beat the background does not share alone. The pixel phase, likewise regressed, accounts for little of
    a point measured through the disc aperture."""
    print("\nflicker: the background's common mode, and the pixel phase")
    from mcdonald import flicker
    say = lambda *a: None
    gained = _Gained([(0, 0, 0)], 7.0, 0.25)
    found = flicker.measure(gained, {"member 0": {n: gained.at(0, n) for n in range(1, 151)}}, say=say)
    f = found.fields
    cm = f["astro"]["member 0"]["common_mode"]
    check(cm is not None and cm["r2"] >= 0.5 and cm["r2_scene"] >= 0.5 and cm["after_amplitude"] < 0.5 * cm["before_amplitude"],
          "the whole frame swinging 25% at 7 Hz: the scene's level and contrast account for over half the point's curve, "
          "and without them the point's beat is less than half", f"r2 {cm['r2']:.2f} (scene {cm['r2_scene']:.2f}), "
          f"{cm['before_amplitude']:.1%} -> {cm['after_amplitude']:.1%}" if cm else "no common mode")
    check(f["beats"] is True and any("astronomer's checks disagree" in n and "common mode" in n for n in found.notes),
          "the stage's own tests still call it the object's (the apertures beside it carry the gain only as their own contrast, "
          "in either sign), and the notes say the astronomer's checks disagree", "; ".join(n[:80] for n in found.notes if "disagree" in n))
    one = _Beating([(8.0, 0.2, 0)])
    g = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say).fields
    cm, pp = g["astro"]["member 0"]["common_mode"], g["astro"]["member 0"]["pixel_phase"]
    check(cm["r2"] < 0.2 and cm["r2_scene"] < 0.2 and cm["after_amplitude"] > 0.8 * cm["before_amplitude"] and abs(cm["after_hz"] - 8.0) < 0.3,
          "a beat the scene and the background do not share loses next to nothing to them", f"r2 {cm['r2']:.2f}, {cm['before_amplitude']:.1%} -> {cm['after_amplitude']:.1%}")
    check(pp["r2"] < 0.2 and abs(pp["after_hz"] - 8.0) < 0.3, "and the pixel phase accounts for little of it", f"r2 {pp['r2']:.2f}")


def test_the_fold_puts_the_beat_where_it_is():
    """The frames folded on the beat (epoch folding; Kepler's difference image): the bright half of the cycle less
    the dim half shows where the brightness that beats is. A point's beat sits in the aperture, at the object, and the
    rest of the frame does not change; a gain the whole frame shares changes the whole frame. The fold is drawn with
    the beat figure."""
    print("\nflicker: the fold puts the beat where it is")
    from mcdonald import flicker
    say = lambda *a: None
    one = _Beating([(8.0, 0.2, 0)])
    with tempfile.TemporaryDirectory() as td:
        found = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say, out=f"{td}/one")
        fo = found.fields["fold"]["member 0"]
        png = Path(f"{td}/one_fold.png")
        check(fo["concentration"] > 3 and fo["offset_px"] <= 2 and abs(fo["amplitude"] - 0.2 * 2 / np.pi) < 0.04
              and abs(fo["controls_amplitude"]) < 0.02 and fo["bright_frames"] + fo["dim_frames"] == 150,
              "an 8-Hz beat of 20%: the bright half stands 2/pi of it over the dim, the background beside it does not, and the "
              "difference picture is concentrated in the aperture, at the object",
              f"amplitude {fo['amplitude']:.1%} (background {fo['controls_amplitude']:.1%}), {fo['in_aperture_share']:.0%} in the "
              f"aperture ({fo['concentration']:.1f}x), {fo['offset_px']:.1f} px off")
        check(png.exists() and png.stat().st_size > 20000 and any(Path(f) == png for f in found.files),
              "and the fold is drawn, <case>_fold.png, listed with the stage's files", f"{png.stat().st_size if png.exists() else 0} bytes")
    gained = _Gained([(0, 0, 0)], 7.0, 0.25)
    g = flicker.measure(gained, {"member 0": {n: gained.at(0, n) for n in range(1, 151)}}, say=say).fields
    fg = g["fold"]["member 0"]
    check(fg["scene_rms"] > 5 * fo["scene_rms"], "the whole frame swinging 25%: the rest of the frame changes with the beat, "
          "which a point's own beat leaves alone", f"{fg['scene_rms']:.2f} against {fo['scene_rms']:.2f} levels rms")


def test_the_background_apertures_are_judged_and_planted_beats_recovered():
    """Data known to hold no object through the object's own tests (the Robovetter's inverted and scrambled runs), and
    beats planted in it and recovered (injection and recovery): the background apertures beside a point are judged as
    the object is -- none passes -- and a beat planted in them at 20% of the object's brightness is recovered at every
    frequency, at 2% not. `nulls` runs the slower of these; without it the windows and the planting are left out."""
    print("\nflicker: the background apertures judged, and planted beats recovered")
    from mcdonald import flicker
    say = lambda *a: None
    one = _Beating([(8.0, 0.2, 0)])
    f = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say, nulls=True).fields
    far, ctrl = f["false_alarm"], f["controls"]
    check(far["whole"] == [0, 4] and far["windows"][1] >= 40 and far["windows"][0] <= 0.1 * far["windows"][1]
          and len(ctrl) == 4 and all(c["passes"] is False for c in ctrl.values()),
          "none of the four background apertures passes the object's tests over the whole track, and few of their windows do",
          f"whole {far['whole']}, windows {far['windows']}")
    inj = f["injection"]
    rec = np.array(inj["recovered"])
    check(inj["trials"] == 4 and rec.shape == (len(flicker.INJECT_AMPL), flicker.INJECT_N) and rec[-1].min() >= 0.75
          and rec[0].mean() <= rec[-1].mean() and inj["complete_from"] is not None and inj["complete_from"] <= 0.2,
          "a beat planted at 20% is recovered at every frequency, at 2% less often, and the stage says from what amplitude it is complete",
          f"recovered {inj['recovered']}, complete from {inj['complete_from']}, at {inj['hz']} Hz")
    an = inj.get("analytic") or {}
    check(an.get("with_floor") is not None and inj["complete_from"] is not None and 0.3 <= inj["complete_from"] / an["with_floor"] <= 4,
          "and the amplitude it is complete from, in closed form from the apertures' own noise (D6), is within a small factor of it",
          f"planted {inj['complete_from']}, closed form {an.get('with_floor')}")
    g = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say).fields
    check("injection" not in g and all(c["windows"] is None for c in g["controls"].values()) and g["false_alarm"]["whole"] == [0, 4],
          "without `nulls` the background apertures are still judged over the whole track, their windows and the planting left out",
          str(g["false_alarm"]))
    lines = flicker.said(f)
    check(sum("Lomb-Scargle" in L for L in lines) == 1 and any("scrambled" in L for L in lines) and any("common mode" in L for L in lines)
          and any("planted" in L for L in lines) and any("folded on" in L for L in lines) and any("through the object's own tests" in L for L in lines),
          "and `mcdonald flicker` says each of them", "\n".join(L[:70] for L in lines if "Lomb" in L or "planted" in L))


def test_the_multitaper_line_test_coherence_and_the_noise_as_a_distribution():
    """The seismologist's tests (2026-10-15, item 8 of the flicker docstring): Thomson's harmonic F-test on the multitaper
    spectrum -- the chance of a line at the beat against a continuum smooth over the tapers' bandwidth -- calibrated on
    grain (1 in 100 frequencies under 0.01); the coherence of the object's curve with each background aperture's and
    with the frame's own level and contrast, with the level chance clears; the background windows' spectra as a
    distribution and the centile the object's windows sit at; the one-bit reading; and GATE_SEIS, off by default."""
    print("\nflicker: the multitaper F-test, coherence with what is not the object, the noise as a distribution, one bit")
    from mcdonald import flicker
    say = lambda *a: None
    rng = np.random.default_rng(3)
    share = []
    for _ in range(50):
        M = flicker.multitaper(rng.normal(0, 1, 150), 30.0)
        band = (M["fr"] >= flicker.LOW) & (M["fr"] <= 12.0)
        share.append(float(np.mean(M["p"][band] < 0.01)))
    check(0.003 <= float(np.mean(share)) <= 0.03, "on grain alone the F-test calls a line at 1 in 100 frequencies, as its chance says",
          f"{float(np.mean(share)):.4f} of the band under 0.01")
    one = _Beating([(8.0, 0.2, 0)])
    found = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say)
    f = found.fields
    S = f["seis"]["member 0"]
    ln, ob, nz, co = S["line"], S["onebit"], S["noise"], S["coherence"]
    check(ln["p"] < 1e-5 and ln["p_band"] < 1e-3 and abs(ln["hz"] - 8.0) <= 0.3 and 0.15 <= ln["amplitude"] <= 0.25
          and any(abs(q["hz"] - 8.0) <= 0.3 for q in ln["lines"]) and ln["K"] == 4,
          "an 8-Hz beat of 20%: the F-test's chance of a line at it is under a hundred-thousandth, its amplitude read, and it is a line of the band",
          f"{ln['hz']:.2f} Hz, {ln['amplitude']:.1%}, F {ln['F']:.0f}, chance {ln['p']:.1e} ({ln['p_band']:.1e} in the band)")
    lw = S["line_windows"]
    check(lw["windows"] >= 5 and lw["share"] >= 0.5 and lw["best_p"] < 1e-3 and S["comb"] is None,
          "and in windows of 2 s along the track most have the line (the frequency given beforehand); one line is no comb",
          f"{lw['passing']} of {lw['windows']}, best chance {lw['best_p']:.1e}")
    check(ob["agrees"] and abs(ob["hz"] - 8.0) <= 0.3, "with every sample its sign alone the beat is where it was", f"{ob['hz']:.2f} Hz, {ob['stands']:.0f}x")
    check(nz["centile"] >= 99 and nz["share_over_99"] >= 0.75 and nz["windows"] >= 8,
          "its windows' amplitude at the beat sits above the background's own windows' 99th centile",
          f"{nz['object_amplitude']:.1%} at the {nz['centile']:.0f}th centile of {nz['windows']} windows (their 99th {nz['level99']:.1%})")
    bgs = [c for c in co if c.startswith("background")]
    check(len(bgs) == 4 and sum(co[c]["above"] for c in bgs) <= 1 and all(co[c]["looks"] >= 4 for c in bgs)
          and "scene level" in co and not co["scene level"]["above"],
          "a beat of its own is coherent with none of the background apertures, nor with the frame's level",
          ", ".join(f"{c.replace('background ', '')} {co[c]['gamma2']:.2f}" for c in co) + f" (chance clears {co[bgs[0]]['level']:.2f})")
    gained = _Gained([(0, 0, 0)], 7.0, 0.25)
    g = flicker.measure(gained, {"member 0": {n: gained.at(0, n) for n in range(1, 151)}}, say=say)
    co = g.fields["seis"]["member 0"]["coherence"]
    check(co["scene level"]["above"] and co["scene level"]["gamma2"] > 0.9 and co["scene contrast"]["above"]
          and any("seismologist's checks disagree" in n and "coherent" in n for n in g.notes),
          "the whole frame swinging 25% at 7 Hz: the point's beat is coherent with the frame's level and contrast, and the notes say so",
          f"level {co['scene level']['gamma2']:.2f}, contrast {co['scene contrast']['gamma2']:.2f}")
    lines = flicker.said(f)
    check(any("multitaper F-test" in L for L in lines) and any("one bit" in L for L in lines) and any("centile" in L for L in lines)
          and any("coherence at the beat" in L for L in lines) and any("by Sompi" in L for L in lines),
          "and `mcdonald flicker` says each of them", "\n".join(L[:72] for L in lines if "multitaper" in L or "centile" in L))
    flicker.GATE_SEIS, p_max = True, flicker.MT_P
    try:
        h = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say).fields
        flicker.MT_P = 0.0
        i = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say).fields
    finally:
        flicker.GATE_SEIS, flicker.MT_P = False, p_max
    check(h["beats"] is True and h["strong"] == ["member 0"] and i["beats"] is False and i["strong"] == []
          and "seismologist's line test" in (i.get("finding") or "") and "windows" in (i.get("finding") or ""),
          "with GATE_SEIS the line test decides as well: the beat stands at MT_P 0.01 and falls at an MT_P of nought, and the "
          "finding says so; off by default, it reports", f"{h['beats']} / {i['beats']}: {str(i.get('finding'))[:90]}")


def test_tau_from_a_rendered_object_through_the_chain():
    """tau from a stage (ROADMAP 0.4, I6; docs/method.md section 33): an object rendered closing on a pinhole camera, read
    frame by frame by the flicker stage (its size and its ring's level beside its brightness, in <out>_flicker.csv), the
    time to contact from its size with the blur's share taken out, into the case -- the summary's row, the aspect angle
    from tau and the rate at the last frame (the ledger's theta constrained), tau's line through the admissible region,
    the bottom line's sentence beside the path's own crossing time -- and the card's row. One going away; one whose size
    holds (no tau, the row saying why); a point, whose size is its blur's, with the light curve read only as what it would say."""
    print("\ntau: a rendered object, through the flicker stage into the case")
    import csv
    import math
    from mcdonald import flicker, kinematics as kin, report, stages

    def chain(clip, fov=30.0):
        track = {n: clip.at(n) for n in range(clip.n0, clip.n1 + 1)}
        case = report.Case("t", "/tmp/t.mp4")
        sc = kin.AngularScale.from_fov(clip.W, fov) if fov else None
        if sc:
            report.Found("scale", {"k": f"{sc.k:.0f} px/rad"}, fields=dict(k_px_per_rad=float(sc.k), fov_deg=fov,
                         k_from=f"an ASSUMED field of view of {fov:g} deg")).into(case)
        stages.kinematics(track, clip.fps, clip.W, "t", sc, height=clip.H).into(case)
        with tempfile.TemporaryDirectory(prefix="mcdonald-tau-test-") as td:
            f = flicker.measure(clip, {"object": track}, say=lambda *a: None, out=f"{td}/t")
            f.into(case)
            rows = list(csv.DictReader(open(f"{td}/t_flicker.csv", encoding="utf-8")))
        return f, case, rows

    near = _Closing()
    f, case, rows = chain(near)
    r = f.fields["tau"]["object"]
    truth = near.t_z - (near.n1 - 1) / near.fps
    check(r["route"] == "looming" and r["closing"] and abs(r["tau_s"] - truth) < max(2 * r["tau_err_s"], 0.25),
          "closing: tau at the last frame from its size alone, read in whole pixels, the blur's share taken out",
          f"{r['tau_s']:.2f} ± {r['tau_err_s']:.2f} s for {truth:.2f}; offset {r['looming']['offset']:.1f} px")
    check("object size" in rows[0] and "object level" in rows[0] and sum(1 for q in rows if q["object size"]) >= 100,
          "the size and the ring's level are written beside the brightness, frame by frame", str(list(rows[0])[-2:]))
    seen = {x[0]: x for x in case.summary()}
    led = {x["symbol"]: x for x in case.ledger()}
    om = near.w[0] / near.d(near.n1) ** 2, near.w[1] / near.d(near.n1) ** 2          # px/s at the last frame
    theta = math.degrees(math.atan(math.hypot(*om) / kin.AngularScale.from_fov(near.W, 30.0).k * truth))
    check(seen["time to contact"][2].endswith("s, closing") and led["θ"]["status"] == "constrained"
          and abs(float(led["θ"]["value"].rstrip("°")) - theta) < 1.5 and "tan θ = ω τ" in led["θ"]["by"],
          "into the case: the row, and the aspect angle from tau and the rate at the last frame -- theta constrained with no range",
          f"{seen['time to contact'][2]}; theta {led['θ']['value']} for {theta:.1f}°")
    reg = case.admissible()
    check(reg and not reg.get("empty") and abs(reg["samples"]["theta_deg"][1] - theta) < 1.5,
          "tau's line through the admissible region: one aspect angle", f"{reg['samples']['theta_deg']}")
    line = case.bottom_line()
    check("it would pass the camera" in line and "Its path, read alone, puts that at" in line and "which agrees" in line,
          "the bottom line says it, beside the crossing time its path gives on its own, and that the two agree",
          line[line.find("Its size grows"):][:160])
    far = _Closing(a=60.0, t_z=-3.0, w=(-150.0, -60.0))
    f, case, _ = chain(far)
    r = f.fields["tau"]["object"]
    truth = far.t_z - (far.n1 - 1) / far.fps
    check(r["route"] == "looming" and r["closing"] is False and abs(r["tau_s"] - truth) < max(3 * r["tau_err_s"], 0.6)
          and case.summary() and "receding" in {x[0]: x for x in case.summary()}["time to contact"][2],
          "going away: its size shrinks as a straight retreat draws it", f"{r['tau_s']:.2f} ± {r['tau_err_s']:.2f} s for {truth:.2f}")
    f, case, _ = chain(_Closing(grow=False, w=(0.0, 0.0)))
    r = f.fields["tau"]["object"]
    check(r["route"] is None and "held" in r["why"] and not any(n == "tau" for n, _ in f.no_power) and case.tau() is None
          and {x["symbol"]: x for x in case.ledger()}["θ"]["status"] == "missing"
          and {x[0]: x for x in case.summary()}["time to contact"][3] == r["why"],
          "a size that holds: no tau, the summary's row saying why (not a NO POWER of the flicker stage, whose list is the "
          "beat's), and nothing of theta from it", r["why"])
    pt = _Closing(point=True, lum=25.0)
    f, case, _ = chain(pt, fov=None)
    r = f.fields["tau"]["object"]
    mid = pt.t_z - (pt.n1 - 1) / pt.fps / 2
    lc = r.get("light") or {}
    check(r["route"] is None and "blur" in r["why"] and lc.get("tau") and abs(lc["tau"] - mid) < 0.15 * mid
          and case.tau() is None and "if the change were its range's alone" in {x[0]: x for x in case.summary()}["time to contact"][3],
          "a point: no size to read, and its light curve, the gain out by its ring, read only as what it would say -- never as tau",
          f"light {lc.get('tau', 0):.2f} s at the middle for {mid:.2f}")


def test_sompi_reads_a_line_from_a_few_cycles_and_a_short_record_is_read_anyway():
    """The Sompi method (Hori et al. 1989): the record as a linear system's output, whose roots that hold still across
    model orders are its lines, a frequency and a decay each -- a planted 3-Hz line decaying with Q 20 is read from 40
    frames, grain alone gives no line -- and with it a track too short for the stage's spectrum is read anyway: the
    stage still says it is too short, and the short-record reading is in the fields and the notes, a reading and not
    a beat; a brief member beside a long one likewise."""
    print("\nflicker: Sompi on a few cycles, and the short record read anyway")
    from mcdonald import flicker
    say = lambda *a: None
    rng = np.random.default_rng(1)
    t = np.arange(40) / 30.0
    y = 0.2 * np.exp(-np.pi * 3.0 / 20 * t) * np.cos(2 * np.pi * 3.0 * t + 0.7) + rng.normal(0, 0.04, 40)
    so = flicker.sompi(y, 30.0, top=12)
    check(so["hz"] is not None and abs(so["hz"] - 3.0) <= 0.15 and so["q"] is not None and 8 <= so["q"] <= 60 and so["stability"] >= 0.7
          and so["over"] >= 1.0, "a 3-Hz line decaying with Q 20, in grain, over 40 frames: read, with its decay",
          f"{so['hz']:.2f} Hz, Q {so['q']:.0f}, {so['amplitude']:.2f} over {so['over']:.1f}x the grain, still at {so['stability']:.0%} of the orders" if so["hz"] else "no line")
    none = sum(flicker.sompi(rng.normal(0, 1, 40), 30.0, top=12)["hz"] is None for _ in range(20))
    traffic.rate(check, "grain alone: no root holds still and stands over the grain (5 % stated: a judgement)", 20 - none, 20, 0.05,
                 f"no line in {none} of 20")
    sh = _Brief([(8.0, 0.2, 0)])
    found = flicker.measure(sh, {"member 0": {n: sh.at(0, n) for n in range(1, 41)}}, say=say)
    sr = (found.fields.get("short_record") or {}).get("member 0") or {}
    check(found.fields["beats"] is None and found.no_power == [("flicker", "40 frames, under the 60 a beat needs")]
          and sr.get("sompi", {}).get("hz") is not None and abs(sr["sompi"]["hz"] - 8.0) <= 0.3 and abs(sr["peak"]["hz"] - 8.0) <= 0.5
          and sr["frames"] == [1, 40] and any("read anyway" in n and "A reading, not a beat" in n for n in found.notes),
          "a 40-frame track: too short for a beat as before, and read anyway -- an 8-Hz line in the fields and the notes",
          f"{found.no_power}; Sompi {sr.get('sompi', {}).get('hz')}; {found.notes[0][:90] if found.notes else 'no note'}")
    two = _Beating([(8.0, 0.2, 0), (8.0, 0.2, 90)])
    g = flicker.measure(two, {"member 0": {n: two.at(0, n) for n in range(1, 151)}, "member 1": {n: two.at(1, n) for n in range(1, 41)}}, say=say).fields
    sr = (g.get("short_record") or {}).get("member 1") or {}
    check(g["short"] == ["member 1"] and sr.get("sompi", {}).get("hz") is not None and abs(sr["sompi"]["hz"] - 8.0) <= 0.3
          and g["beats"] is True and any("read anyway" in L for L in flicker.said(g)),
          "a member seen 40 frames beside one seen 150: too brief for a beat, read anyway, and said",
          f"short {g['short']}, Sompi {sr.get('sompi', {}).get('hz')}")


def test_the_comb_and_the_glide():
    """A wingbeat is harmonic tremor: its lines sit at multiples of one fundamental and move together. The multitaper's
    lines read as a comb give the fundamental where the stage's `harmonics` picks between two peaks (`comb`), and the
    fundamental followed along the whole track with its double (`glide`) shows a rate that settles -- _Flyer's, from
    4.8 to 3.9 Hz over its approach, the double stronger -- where a steady beat shows none and a constant point
    nothing that stands."""
    print("\nflicker: the comb, and the fundamental followed along the track")
    from mcdonald import flicker
    say = lambda *a: None
    fl = _Flyer()
    f = flicker.measure(fl, {"object": {n: fl.at(0, n) for n in range(1, 211)}}, say=say).fields
    S = f["seis"]["object"]
    cb, gl = S["comb"], S["glide"]
    check(cb is not None and abs(cb["fundamental_hz"] - 3.9) <= 0.3 and cb["n_lines"] == 2 and cb["missing"] == 0 and cb["agrees"],
          "the flyer's lines, 3.9 and 7.8 Hz, are one comb with the fundamental at 3.9 -- the stage's beat, read from the comb as a whole",
          f"{cb}" if cb else "no comb")
    check(gl["frames"] == [1, 210] and gl["slope_hz_per_s"] is not None and gl["slope_hz_per_s"] < -0.03 and gl["start_hz"] - gl["end_hz"] >= 0.4
          and gl["r2"] >= 0.3 and gl["windows"] >= 40,
          "its fundamental followed over the whole track settles from about 4.6 to 3.9 Hz: a glide, as drawn",
          f"{gl['start_hz']:.2f} -> {gl['end_hz']:.2f} Hz, {gl['slope_hz_per_s']:+.2f} Hz/s, r2 {gl['r2']:.2f}, {sum(gl['stands'])} of {gl['windows']} windows stand")
    one = _Beating([(8.0, 0.2, 0)])
    g = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say).fields
    gl = g["seis"]["member 0"]["glide"]
    check(gl["slope_hz_per_s"] is not None and abs(gl["slope_hz_per_s"]) < 0.1 and gl["range_hz"] < 0.5 and sum(gl["stands"]) >= 0.6 * gl["windows"],
          "a steady 8-Hz beat: followed, it holds within half a hertz, standing in nearly every window",
          f"{gl['start_hz']:.2f} -> {gl['end_hz']:.2f}, {gl['slope_hz_per_s']:+.3f} Hz/s, {sum(gl['stands'])} of {gl['windows']}")
    still = _Beating([(0, 0, 0)])
    h = flicker.measure(still, {"member 0": {n: still.at(0, n) for n in range(1, 151)}}, say=say).fields
    gl, cb = h["seis"]["member 0"]["glide"], h["seis"]["member 0"]["comb"]
    check(gl["slope_hz_per_s"] is None and sum(gl["stands"]) <= 0.15 * gl["windows"] and cb is None,
          "a constant point: nothing stands in its windows, so nothing is followed, and there is no comb",
          f"{sum(gl['stands'])} of {gl['windows']} windows stand; comb {cb}")


def test_members_in_step_by_their_phases_and_the_phase_map():
    """Members' phases held together (the phase-weighted stack's coherence, Schimmel & Paulssen 1997; the array
    F-statistic, Blandford 1974): two points beating in step are coherent, with a shared component past chance; two
    opposite, or at different rates, are not. And the same by pixel beside the fold: a point's own beat is coherent
    within the aperture and not outside it; a gain the whole frame shares everywhere. The noise figure is drawn."""
    print("\nflicker: members in step by their phases, and the beat's place by phase")
    from mcdonald import flicker
    say = lambda *a: None
    def two(ph, hz2=8.0):
        c = _Beating([(8.0, 0.2, 0), (hz2, 0.2, ph)])
        return flicker.measure(c, {f"member {j}": {n: c.at(j, n) for n in range(1, 151)} for j in range(2)}, say=say).fields
    a, b, d = two(0), two(180), two(0, 6.0)
    sa, sb, sd = a["in_step"], b["in_step"], d["in_step"]
    check(sa and sa["R"] > 0.9 and sa["p_F"] < 1e-4 and sa["n"] == 2 and abs(sa["hz"] - 8.0) <= 0.3,
          "two points beating in step: phase coherence near 1, the array F past chance", f"R {sa['R']:.2f}, F {sa['F']:.0f}, chance {sa['p_F']:.1e}" if sa else "none")
    check(sb and sb["R"] < 0.2 and sb["p_F"] > 0.5 and sb["p_slides"] > 0.5, "two points opposite in phase: no coherence, no shared component",
          f"R {sb['R']:.2f}, F {sb['F']:.2f}, chance {sb['p_F']:.2f}, slides {sb['p_slides']:.2f}" if sb else "none")
    check(sd and sd["R"] < 0.75 and sd["p_F"] > 0.1, "two points at 8 and 6 Hz: no shared component at the frequency between",
          f"R {sd['R']:.2f}, F {sd['F']:.2f}, chance {sd['p_F']:.2f}" if sd else "none")
    one = _Beating([(8.0, 0.2, 0)])
    with tempfile.TemporaryDirectory() as td:
        found = flicker.measure(one, {"member 0": {n: one.at(0, n) for n in range(1, 151)}}, say=say, out=f"{td}/one")
        fo = found.fields["fold"]["member 0"]
        check(fo.get("phase_inside") is not None and fo["phase_inside"] > 0.6 and fo["phase_outside"] < 0.5
              and fo["phase_inside"] > fo["phase_outside"] + 0.2 and fo["phase_frames"] == 150,
              "a point's own beat is coherent with the aperture's curve within the aperture and not beyond twice it",
              f"{fo.get('phase_inside', 0):.2f} in, {fo.get('phase_outside', 0):.2f} out")
        fold_png, noise_png = Path(f"{td}/one_fold.png"), Path(f"{td}/one_noise.png")
        check(fold_png.exists() and noise_png.exists() and noise_png.stat().st_size > 20000 and any(Path(x) == noise_png for x in found.files),
              "the fold is drawn with its phase column, and the noise figure, <case>_noise.png, listed with the stage's files",
              f"fold {fold_png.stat().st_size if fold_png.exists() else 0} bytes, noise {noise_png.stat().st_size if noise_png.exists() else 0}")
    gained = _Gained([(0, 0, 0)], 7.0, 0.25)
    g = flicker.measure(gained, {"member 0": {n: gained.at(0, n) for n in range(1, 151)}}, say=say).fields
    fg = g["fold"]["member 0"]
    check(fg.get("phase_outside") is not None and fg["phase_outside"] > 0.9, "the whole frame swinging 25%: coherent everywhere",
          f"{fg.get('phase_inside', 0):.2f} in, {fg.get('phase_outside', 0):.2f} out")
    lines = flicker.said(a)
    check(any("in step at" in L and "phase coherence" in L for L in lines), "and `mcdonald flicker` says whether the members are in step",
          next((L[:90] for L in lines if "in step at" in L), ""))


def test_a_box_mask_keeps_mid_picture_graphics_from_holding_the_scene():
    """AARO Puerto Rico 2013 (2026-10-20): a display's tape, arrow and reticle sit in the picture's middle band, which
    whole-row masks cannot take out without the scene; left in, their templates read zero shift and held 60 % of the
    pairs there. A box mask (`parse_boxes`, `layers --mask-box`) takes out the graphics and keeps the rows."""
    print("\nlayers: graphics drawn in place mid-picture, masked by boxes")
    rows = vf.parse_boxes(["100,50,300,350", "400,200,500,260:5:9"])
    check(rows == [(50, 350, 1, 10 ** 9, 100, 300), (200, 260, 5, 9, 400, 500)], "boxes parse to row entries with an x-range",
          f"{rows}")
    H, W, shift = 600, 1100, 9
    world = isotropic(H, W + 40) * 0.25 + 96                           # a faint scene, as a low-contrast thermal ground is
    a, b = world[:, 20:W + 20].copy(), world[:, 20 - shift:W + 20 - shift].copy()     # the scene moves right by `shift`
    drawn = np.random.default_rng(7).integers(0, 2, (H, W)).astype(bool)
    drawn = np.kron(drawn[::4, ::4], np.ones((4, 4), bool))[:H, :W]   # a high-contrast pattern drawn in place, not periodic
    box = (60, 60, 560, 540)                                           # x0, y0, x1, y1: about two fifths of the picture
    inside = np.zeros((H, W), bool)
    inside[box[1]:box[3], box[0]:box[2]] = True
    a[inside & drawn] = b[inside & drawn] = 250.0
    a[inside & ~drawn] = b[inside & ~drawn] = 10.0
    masks = {"blocks": np.zeros((H, W), bool), "graphics": np.zeros((H, W), bool), "colour": True}
    rgb = np.repeat(a[..., None], 3, 2).astype(np.uint8)
    got = {}
    for name, extra in (("none", []), ("box", vf.parse_boxes([f"{box[0] - 6},{box[1] - 6},{box[2] + 6},{box[3] + 6}"]))):
        bad = vf.frame_mask(rgb, masks, extra, n=1)
        f, _ = vf.shift_field_auto(a, b, bad, bad, reach=40, zero=-1)
        lay = vf.layers_of(f)
        got[name] = lay["all"][0][0] if lay["all"] else None
    check(got["none"] is not None and abs(got["none"]) < 2, "unmasked, the drawn pattern holds the consensus at zero",
          f"{got['none']}")
    check(got["box"] is not None and abs(got["box"] - shift) < 1, "box-masked, the scene's shift comes back",
          f"{got['box']} against {shift}")


class _Strip:
    """A picture whose texture is a 560-px strip between flat panels (AARO's "Middle East Object" leaves one clear between
    blurred panels), the strip crossed by lines drawn in place; frame 2 is frame 1 with the scene moved by `shift`."""
    n0, n1, H, W, fps = 1, 2, 720, 1280, 30000 / 1001

    def __init__(self, shift=(9, -6), strip=(362, 922), lines=True):
        self.shift, self.strip, self.lines = shift, strip, lines
        world = isotropic(self.H + 40, self.W + 40)
        x0, x1 = strip
        self.frames = {}
        for n, (dx, dy) in ((1, (0, 0)), (2, shift)):
            g = world[20 - dy:20 - dy + self.H, 20 - dx:20 - dx + self.W].copy()
            g[:, :x0] = g[:, x1:] = 128.0                     # the panels: nothing to match on
            self.frames[n] = g
        self.bad = np.zeros((self.H, self.W), bool)
        if lines:
            for y in (180, 360, 540):
                self.bad[y - 3:y + 3, :] = True
            for x in (490, 640, 790):                          # a reticle's bars and a box's edges
                self.bad[:, x - 3:x + 3] = True

    def rgb(self, n):
        return np.clip(self.frames[n], 0, 255)[..., None].repeat(3, 2).astype(np.uint8)


def test_layers_falls_back_to_small_templates_where_few_fit():
    """AARO's "Middle East Object" (2026-10-26): a 560-px strip clear between blurred panels, crossed by a reticle, grey
    boxes and a horizon line. Four textured 128-px templates fitted on its median frame, under the eight a consensus needs,
    and `layers` read 92 % of its pairs held still through every slew. Where fewer than FEW_TEMPLATES fit, `layers` takes
    64-px templates, and the scene's shift comes back; a picture where they fit keeps 128."""
    print("\nlayers: 64-px templates where too few 128-px ones fit")
    from mcdonald import layers
    clip = _Strip()
    masks = {"blocks": clip.bad, "graphics": np.zeros_like(clip.bad), "colour": True}
    size, why = layers.template_size(clip, masks)
    check(size == layers.SMALL_TEMPLATES and why["smaller_because_few"] and why["clear_textured_128px"] < layers.FEW_TEMPLATES,
          "a strip crossed by lines between flat panels: 64-px templates", f"{size}, {why['clear_textured_128px']:.0f} at 128 px")
    a, b = clip.frames[1].astype(np.float32), clip.frames[2].astype(np.float32)
    bad = vf.frame_mask(clip.rgb(1), masks, n=1)
    f, still = vf.shift_field_auto(a, b, bad, bad, reach=60, tpl=size[0], stride=size[1])
    c = vf.layers_of(f)["all"]
    check(not still and c is not None and np.hypot(c[0][0] - clip.shift[0], c[0][1] - clip.shift[1]) < 1.0,
          "and with them the scene's shift comes back", f"{None if c is None else np.round(c[0][:2], 2)} against {clip.shift}")
    whole = _Strip(strip=(0, 1280), lines=False)
    size, why = layers.template_size(whole, {"blocks": whole.bad, "graphics": whole.bad, "colour": True})
    check(size == layers.TEMPLATES and not why["smaller_because_few"], "a picture textured all over keeps 128-px templates",
          f"{size}, {why['clear_textured_128px']:.0f} at 128 px")


def test_a_link_does_not_trade_a_moving_object_for_a_spot_that_stays_put():
    """Candidates by hand. AARO's "Middle East Object" (2026-10-26) crossed the reticle at 15 px a frame, hidden under it
    for a few frames; the link took the bar's end, each frame there halved its velocity, and it held the bar for 40
    frames. A spot that stays put on the screen, with no mark on it, is no candidate now; an object the sensor follows
    (PR135's tracking segment) stays put itself, and its marks are on it, so it is linked as before."""
    print("\nautolink: a spot that stays put on the screen")
    from mcdonald import autolink
    path = {n: (100.0 + 15 * n, 100.0 + 9 * n) for n in range(1, 41)}
    spot = path[20]                                        # on the path, where the object is hidden under it
    cands = {n: ([] if 19 <= n <= 21 else [(*path[n], 50.0)]) + [(*spot, 80.0), (600.0, 500.0, 60.0)] for n in path}
    marks = {1: path[1], 40: path[40]}
    track, source, *_ = autolink.assemble(cands, marks, 1, 40)
    on_spot = [n for n, xy in track.items() if np.hypot(xy[0] - spot[0], xy[1] - spot[1]) < 2]
    on_path = [n for n, xy in track.items() if np.hypot(xy[0] - path[n][0], xy[1] - path[n][1]) < 1]
    check(not on_spot and len(on_path) == 37, "the spot is not taken: the link waits out the three hidden frames",
          f"{len(on_path)} of 37 on the path, on the spot at {on_spot}")
    held = {n: (300.0, 300.0) for n in range(1, 41)}       # the sensor follows it: it stays put on the screen
    cands = {n: [(*held[n], 50.0), (*spot, 80.0)] for n in held}
    track, *_ = autolink.assemble(cands, {1: held[1], 40: held[40]}, 1, 40)
    check(sorted(track) == list(range(1, 41)) and all(track[n] == held[n] for n in held),
          "an object that stays put with marks on it is linked on every frame", f"{len(track)} frames")


def test_flicker_measures_the_longest_stretch_in_view():
    """AARO's "Middle East Object" (2026-10-26) is in view in seven stretches over 530 frames; its positions held across
    the gaps put the aperture on bare ground on 175 of them, and `run` looked for no beat. A track with no position for
    over GAP_S is measured over its longest stretch, and the stage says so."""
    print("\nflicker: out of view between stretches")
    from mcdonald import flicker
    fps = 30000 / 1001
    got = flicker.stretches(list(range(1, 51)) + list(range(80, 201)) + list(range(205, 211)), fps)
    check(got == [(1, 50), (80, 210)], "a gap over half a second cuts the track; a shorter one does not", f"{got}")
    clip = _Beating([(4.0, 0.3, 0)])
    track = {n: clip.at(0, n) for n in list(range(1, 31)) + list(range(50, 151))}
    found = flicker.measure(clip, {"object": track}, say=lambda *a: None)
    f, b = found.fields, (found.fields.get("beat") or {}).get("object") or {}
    check(f.get("stretches") == {"object": [[1, 30], [50, 150]]} and tuple(f["spans"]["object"]) == (50, 150),
          "measured over the longest stretch, 50-150", f"{f.get('stretches')}, span {f['spans'].get('object')}")
    check(f["beats"] is True and abs(b.get("hz", 0) - 4.0) <= 0.3, "and its beat is found there", f"{b.get('hz')}")
    check(any("Out of view for over" in note for note in found.notes), "and the case's notes say why")


def test_hue_reads_a_tall_warm_pointer_inside_a_box():
    """AARO's "Middle East Object" (2026-10-26): its MTS-B pointer is a red triangle 36-42 px tall, over the 30 px a warm
    glyph may be where no box is given (PR144's orange "N"). Inside a box the size need only keep a redaction block out."""
    print("\nsymbology: a warm pointer taller than an 'N', in a box")
    from mcdonald import symbology as sy
    rgb = np.full((720, 1280, 3), 150, np.uint8)
    for k in range(40):                                   # a triangle: 28 px wide at its top, narrowing over 40 rows
        half = 14 * (1 - k / 40)
        rgb[560 + k, int(772 - half):int(772 + half) + 1] = (220, 30, 30)
    p = sy.hue_glyphs(rgb, box=(520, 640, 720, 840))
    check(p is not None and abs(p[0] - 772) <= 1 and abs(p[1] - 579.5) <= 1, "found inside the box", f"{p}")
    check(sy.hue_glyphs(rgb) is None, "and, as before, not with no box (taller than 30 px)")


# ---- integrity near the picture's edge (session 23, 2026-11-14) ---------------------------------------------------------
# Named to sort after every other test of this suite, as the groups tests above are, so that adding it moves no other
# test to another `--part`; it draws no random numbers.
class _EdgeStub:
    """What the insert and the pattern test ask of a clip: its size, frames and pictures (a smooth sky)."""
    W, H, n0, n1, fps, video = 540, 300, 1, 60, 30.0, Path("drawn.mkv")

    def __init__(self):
        yy, xx = np.mgrid[0:self.H, 0:self.W]
        self.g = (60 + 20 * np.sin(xx / 17.0) * np.cos(yy / 23.0)).astype(np.float32)

    def grey(self, n):
        return self.g

    def rgb(self, n):
        return np.repeat(self.g[..., None], 3, axis=2)



def _edge_run(label, fn):
    try:
        out = fn()
        return out, None
    except Exception as e:                                # the failure itself is what is checked
        return None, f"{type(e).__name__}: {e}"



def test_zz_integrity_near_the_picture_edge_reads_no_window_off_it():
    """The batch's catalog run (2026-11-14): three of integrity's tests took a window about the object without asking
    whether it lay inside the picture, and the synthetic insert's path was held a fixed 40 px inside it whatever the
    object's size, so on objects 21 and 71 px wide near an edge the stage raised (6 of 321 cases): a patch with no
    columns (`Insert._draw`), the halo test with no frame to read (`t_halo`), a control window off the picture
    (`t_pattern`'s `cov`). Each check raised before the fix."""
    from types import SimpleNamespace
    from mcdonald import integrity as I
    clip = _EdgeStub()

    print("\nthe synthetic insert, for an object 71 px wide (a third of the picture's height)")
    trk = {n: (300.0 + 2 * n, 60.0) for n in range(1, 61)}
    ins, err = _edge_run("insert", lambda: I.Insert(clip, trk, 71.0, False, None))
    drawn = None if ins is None else _edge_run("draw", lambda: [ins.rgb(n) for n in range(1, 61)])
    check(err is None and drawn is not None and drawn[1] is None,
          "every frame of the insert is drawn: a patch that would run off the picture is not drawn", err or (drawn or [None, ""])[1] or "")
    edge = 2.5 * 71
    check(ins is not None and all(edge < x < clip.W - edge and edge < y < clip.H - edge for x, y in ins.trk.values()),
          "its path keeps 2.5 of the object's sizes from every edge, or it has none", f"{len(ins.trk) if ins else '?'} frames on its path")

    print("\nthe halo test, on an object 71 px wide that hugs the top of the picture")
    o = SimpleNamespace(trk={n: (270.0, 60.0) for n in range(1, 61)}, size=71.0, cut=lambda n, r, centre=None, headroom=False: None,
                        levels=SimpleNamespace(floor=0.0, ceiling=255.0, step=1.0))
    got, err = _edge_run("halo", lambda: I.t_halo(o))
    check(err is None and got[0] == I.NOP, "no frame to read is NO POWER, said, not an error", err or got[1])

    print("\nthe static pattern test, for an object 21 px wide 91 px from the left edge")
    ns = list(range(1, 41))
    o = SimpleNamespace(trk={n: (91.0, 150.0) for n in ns}, size=21.0, clip=clip)
    ones = np.ones((clip.H, clip.W))
    pat = dict(frames=ns, half_of={n: 1 for n in ns}, H1=ones, H2=ones)
    masks = dict(graphics=np.zeros((clip.H, clip.W), bool), blocks=np.zeros((clip.H, clip.W), bool))
    got, err = _edge_run("pattern", lambda: I.t_pattern(o, pat, ones, masks))
    check(err is None, "a control window that would run off the picture is not read, and the test goes on", err or f"{got[0]}: {got[1][:80]}")


def numbers_no_field_holds(finding, fields, fixed=("Unit slope with noise in both gives slopes of r and 1/r.",)):
    """The numbers a test's sentence prints that none of its fields is, at the digits printed: [] where every one is
    held. `fixed` are the sentence's own words with a digit in them. A number given to three significant figures
    (`integrity.three_figures`, the shake test's inverse slope since 2026-11-19) is held by a field so rounded: "1230"
    by 1234.5."""
    import re
    from mcdonald.integrity import three_figures
    text = finding
    for words in fixed:
        text = text.replace(words, "")
    values = [v for v in fields.values() if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)]
    missing = []
    for tok in re.findall(r"(?<![\w.])[-+]?\d+(?:\.\d+)?", text):
        places = len(tok.split(".")[1]) if "." in tok else 0
        if not any(f"{v:.{places}f}" == tok.lstrip("+") or three_figures(v) == tok.lstrip("+") for v in values):
            missing.append(tok)
    return missing


def test_with_both_axes_the_shake_test_keeps_every_number_it_prints():
    """integrity's shake test (2026-11-13; found by session 22's work on `share rerun`, IDEAS.md G6): its sentence prints
    r, sigma and two slopes for each axis and the N, and its fields kept the stronger axis's r and sigma alone. On PR135's
    objects 1, 2 and 4 a rerun on another computer printed "-646.25" for "-646.24" (the weaker axis's inverse slope, at r
    near zero) and no field held it. Now each axis's four numbers and the N are fields, and the old three keep their
    names and meaning.

    The name sorts after every other test's on purpose: `--part K/N` deals the sorted names round, so a new name in the
    middle moves later tests to other parts, where a test that draws from the module's RNG gets other draws."""
    print("\nintegrity: the shake test keeps every number its sentence prints, both axes")
    from mcdonald import integrity
    rng = np.random.default_rng(20261113)          # its own generator: nothing here moves another test's draws

    class Tracked:
        pass

    def drawn(n, acc_obj, acc_bg):
        """n frames of an object whose screen acceleration at frame f is acc_obj[f - 2] and a background whose shift
        changes by acc_bg[f - 2] there: (the object, bg) as t_shake takes them, its rows frames 2 to n - 1."""
        o = Tracked()
        pos = np.cumsum(np.cumsum(np.vstack([np.zeros((2, 2)), acc_obj[:n - 2]]), axis=0), axis=0) + (300.0, 200.0)
        o.trk = {f: (float(pos[f - 1, 0]), float(pos[f - 1, 1])) for f in range(1, n + 1)}
        shift = np.cumsum(np.vstack([np.zeros((1, 2)), acc_bg[:n - 1]]), axis=0)
        return o, {f: (shift[f - 1], "isotropic") for f in range(1, n + 1)}

    def unlike(a, b, r=0.0):
        """`a` with what it shares with `b` taken out, then as much of `b` put back as correlates them by r."""
        b0, a0 = b - b.mean(), a - a.mean()
        a0 = a0 - b0 * (b0 @ a0) / (b0 @ b0)
        return a0 + b0 * r / math.sqrt(1 - r * r) * math.sqrt((a0 @ a0) / (b0 @ b0))

    n = 200
    shake = rng.normal(0, 0.6, (n, 2))             # the camera's: the background's shift changes by it, and the object's too
    own = rng.normal(0, 0.25, (n, 2))              # the object's own motion and its measurement noise
    seen = shake + rng.normal(0, 0.2, (n, 2))      # the background's, as measured
    # 1. the object rides the camera's shake on both axes, more cleanly in y
    o, bg = drawn(n, shake + own * (1.0, 0.4), seen)
    v, txt, d, pts = integrity.t_shake(o, bg, set(), set())
    check(v == integrity.PASS and d["best"] == "y" and d["r"] == d["r_y"] and d["sigma"] == d["sigma_y"]
          and 0.5 < d["r_x"] < d["r_y"] and d["frames"] == len(pts) == n - 2,
          "a shared shake passes on its stronger axis, whose r and sigma are the old fields", txt[:112])
    check(numbers_no_field_holds(txt, d) == [], "and every number the sentence prints is a field",
          str(numbers_no_field_holds(txt, d)))
    # 2. a path of its own: in x its acceleration has nothing of the background's (r = 0: the sentence prints the inverse
    # slope as inf), in y a chance likeness of the size PR135's objects showed (r = 0.07)
    acc = np.column_stack([unlike(own[:n - 2, 0] * 2.4, seen[:n - 2, 0]), unlike(own[:n - 2, 1] * 2.4, seen[:n - 2, 1], 0.07)])
    o, bg = drawn(n, acc, seen)
    v, txt, d, _ = integrity.t_shake(o, bg, set(), set())
    check(v == integrity.INC and "No shared shake found" in txt and "inf" in txt and d["slope_inverse_x"] is None
          and abs(d["r_x"]) < 1e-6 and abs(d["r_y"] - 0.07) < 1e-6 and abs(d["slope_inverse_y"]) > 3,
          "no shared shake: inconclusive; an inverse slope the sentence prints as inf is None, the other axis's a number",
          txt[:112])
    check(numbers_no_field_holds(txt, d) == [], "and every number the sentence prints is a field, the weaker axis's too",
          str(numbers_no_field_holds(txt, d)))
    stronger = max("xy", key=lambda c: d[f"sigma_{c}"])
    check((d["best"], d["r"], d["sigma"]) == (stronger, d[f"r_{stronger}"], d[f"sigma_{stronger}"]) and stronger == "y",
          "best, r and sigma are the axis of the larger sigma, as before", f"{d['best']}: r {d['r']:+.2f}, {d['sigma']:.1f} sigma")
    check(numbers_no_field_holds(txt, {k: d[k] for k in ("best", "r", "sigma")}) != [],
          "(the old three fields alone did not hold them)", str(numbers_no_field_holds(txt, {k: d[k] for k in ("best", "r", "sigma")})))
    # 3. too few frames to say
    o, bg = drawn(30, shake, seen)
    v, txt, d, _ = integrity.t_shake(o, bg, set(), set())
    check(v == integrity.NOP and d == {"frames": 28} and numbers_no_field_holds(txt, d) == [],
          "under 40 usable frames: no power, and the count it prints is a field", txt)
    # 4. the inverse slope in words to three significant figures (the maintainer's decision 7, 2026-11-19): one over a fit
    # near a zero correlation, it differed between the card and the CPU in its fifth or sixth figure (method section 74);
    # the pairs below are the card's and the CPU's on PR135 objects 1 and 5 and PR49 (2026-11-18), each now one word
    o, bg = drawn(n, acc, seen)
    v, txt, d, _ = integrity.t_shake(o, bg, set(), set())
    s2 = d["slope_inverse_y"]
    words = integrity.three_figures
    check(f"slopes {d['slope_y']:.2f} and {words(s2)} (N = " in txt and len(words(s2).lstrip("-").replace(".", "").lstrip("0")) == 3
          and f"{s2:.2f}" not in txt,
          "the shake test's sentence gives the inverse slope to three significant figures, its field to the last bit",
          f"{s2!r} -> {words(s2)}")
    pairs = ((-646.25, -646.23, "-646"), (-780.73, -780.71, "-781"), (804.93, 804.94, "805"), (448.65, 448.63, "449"))
    rest = ((1234.5, "1230"), (0.71234, "0.712"), (-3.5, "-3.50"), (1.2345, "1.23"), (99.96, "100"), (math.inf, "inf"))
    check(all(words(a) == words(b) == w for a, b, w in pairs) and all(words(x) == w for x, w in rest),
          "three figures: the card's and the CPU's numbers of 2026-11-18 print the same word; no exponent, trailing zeros kept",
          ", ".join(words(a) for a, _, _ in pairs) + "; " + ", ".join(words(x) for x, _ in rest))


# IR_DRONE_059 of the labelled infrared set (Svanström et al. 2021), its 316 pairs of frames as `flicker.pictures` read
# them (1: the frame repeats the one before): a 20-a-second source on a 30-a-second grid, with 18 frames of extra holds
# from its 65th frame and two holds misread. And PR44's object, frames 1-301 of its reference case: a bird's own beat
# (3.06 Hz), its frames repeating about one in two, never quite in step.
DRONE_059 = ("0100100100100100100100100100100100100100100100100100100100100100101101111100101101100100100100100100"
             "1001001001001001001001001000001001001001001001001001001001001001001001001001001001001001001001001001"
             "0010010010010010010010010010010010010010010010010010010000010010010010010010010010010010010010010010"
             "0100100100100000")
PR44 = ("0011001010101100101010111001101011010101011101010100100100100101001111001010101101101010110010101001"
        "1010101001101010101100101010110101101010010110011001011010110110101011001010001100101011010011010010"
        "1010101011010010100101001010100101010001010110011010101100101010111010110010110011001010101101001100")


class _HeldLong(_HeldWhere):
    """_HeldWhere over 317 frames, the length of IR_DRONE_059's track: long enough for the held word to be read in
    blocks. At module level, as a class a process pool pickles must be."""
    n1 = 317


def test_words_of_a_cadence_broken_by_a_burst_are_a_cadence():
    """IDEAS.md Dx6 (2026-11-13): M3's balance is read over the whole word, and a burst of holds inside a cadence spoils
    every window over it. IR_DRONE_059, a 20-a-second source on a 30-a-second grid, read 0.843 against the line's 0.85:
    the band kept the grid's 12 Hz, and the holds' own rhythm, 10.00 Hz = fps/3, was named a bird's beat at 15 % of its
    brightness -- the labelled set's false alarm of record. A word short of the line is now read again in blocks of 60
    frames, each as M3 reads a word, and is a cadence where more than half of them are. Held here: the drone's own word
    and drawn ones are a cadence at 20 pictures a second, the band's top 8 Hz; PR44's word (a bird, two blocks of five)
    and the kinds M3 keeps out (random, runs, the encoder's places in a GOP of five) are not; a point drawn beating at a
    third of the frame rate on the drone's own word is no longer heard; and what the stage says of frames that are
    nearly the same outside a cadence no longer says the pictures were held (IDEAS.md N7).

    The name sorts after every other test's but one on purpose (see the shake test above)."""
    print("\nflicker: a cadence broken by a burst of holds (Dx6), and what is said of frames nearly the same (N7)")
    from mcdonald import flicker
    rng = np.random.default_rng(20261114)          # its own generator
    w = np.array([int(c) for c in DRONE_059])
    c = flicker.cadence(w, 30.0)
    bl = c.get("blocks") or {}
    check(abs(c["balance"] - 0.8426) < 1e-3 and c["balance"] < flicker.BALANCED and c["cadence"] is True and c["holds"] == "cadence"
          and (bl.get("cadence"), bl.get("of")) == (4, 5) and abs(c["source_rate"] - 20.0) <= 0.3 and c["every"] is None,
          "IR_DRONE_059's own word: short of the line as a whole (0.843), a cadence in 4 of its 5 blocks, 20 pictures a second",
          f"{c['holds']}; whole {c['balance']:.3f}; blocks {[round(b, 2) for b in bl.get('balance', [])]}; {c['source_rate']:.2f} a second")
    p = flicker.pictures(_thumbs(w, rng), 30.0)
    said = flicker.said_pictures(p)
    check(p["cadence"] is True and abs(p["rate"] - 20.0) <= 0.3 and abs(p["top_hz"] - 8.0) <= 0.15 and len(p["held_k"]) == int(w.sum())
          and "in a cadence over most of the track: in 4 of its 5 stretches" in said and "between 1.5 and 8." in said
          and "Hz only, not up to the 12.0 Hz the frame rate could carry" in said,
          "so the band's top is 8 Hz, under the holds' own 10 Hz, and the stage says where the cadence holds", said)
    blocks = flicker.cadence_blocks(w)
    check([(b["first"], b["last"]) for b in blocks] == [(1, 63), (64, 126), (127, 190), (191, 253), (254, 316)]
          and [b["cadence"] for b in blocks] == [True, False, True, True, True] and blocks[1]["slope"] is None
          and flicker.cadence_blocks(w[:59]) == [] and "blocks" not in flicker.cadence(w[:170], 30.0),
          "the blocks: as many of 60 frames or a little more as the word holds, every frame in one; the burst's block alone "
          "is no cadence; under three blocks a word is read whole, as before",
          str([(b["first"], b["last"], round(b["balance"], 2)) for b in blocks]))
    # drawn: one frame in three held, at a random phase, with a burst of extra holds and two holds misread
    kept = []
    for _ in range(40):
        v = np.diff(np.floor(np.arange(301) / 3 + rng.random())).astype(int)
        a = int(rng.integers(20, 250))
        v[a:a + 20] = 1
        v[rng.choice(np.flatnonzero(v), 2, replace=False)] = 0
        got = flicker.cadence(v, 30.0)
        whole = got["balance"] >= flicker.BALANCED and got["balance"] > got["balance_random"][1]
        kept.append((whole, got["cadence"], got["source_rate"]))
    check(sum(k[0] for k in kept) <= 4 and all(k[1] for k in kept) and all(abs(k[2] - 20.0) <= 0.8 for k in kept),
          "40 drawn words, one frame in three held, each with a burst of 20 held frames and two holds misread: few are a "
          "cadence as a whole, every one is in most of its blocks, at 20 pictures a second",
          f"{sum(k[0] for k in kept)} of 40 as a whole, {sum(k[1] for k in kept)} now; {min(k[2] for k in kept):.2f}-{max(k[2] for k in kept):.2f} a second")
    # what must stay out
    c44 = flicker.cadence(np.array([int(ch) for ch in PR44]), 30.0)
    check(c44["cadence"] is False and c44["holds"] == "uneven" and (c44["blocks"]["cadence"], c44["blocks"]["of"]) == (2, 5),
          "PR44's word (a bird's reference case): two of its five blocks are a cadence, not most -- it stays as it was",
          f"{c44['holds']}; whole {c44['balance']:.3f}; blocks {[round(b, 2) for b in c44['blocks']['balance']]}")
    for kind, say in (("random", "at random"), ("runs", "in runs")):
        got = [flicker.cadence(_word(kind, 600, rng), 30.0) for _ in range(20)]
        check(not any(g["cadence"] for g in got) and all(g["holds"] == kind for g in got),
              f"20 words of 600 frames held {say}: none a cadence, by the whole word or by its blocks",
              f"blocks that are one: {sum((g.get('blocks') or {}).get('cadence', 0) for g in got)} of "
              f"{sum((g.get('blocks') or {}).get('of', 0) for g in got)}")
    table = np.array([0.0, 0.35, 0.42, 0.54, 0.75])    # Galileo flyer 5's holds by place in its GOP of five
    got = [flicker.cadence((rng.random(900) < np.tile(table, 180)).astype(int), 60.0) for _ in range(20)]
    check(not any(g["cadence"] for g in got),
          "20 words of 900 frames held by place in a GOP of five, as the Galileo flyers' encoder holds them: none a cadence",
          f"blocks that are one: {sum(g['blocks']['cadence'] for g in got)} of {sum(g['blocks']['of'] for g in got)}")
    # the report-changer, drawn: a point beating 30 % at 9.6 Hz on a video that holds frames as the drone's does
    clip = _HeldLong(w, 9.6, 0.3)
    f = flicker.measure(clip, {"object": {n: clip.at(0, n) for n in range(1, 318)}}, say=lambda *a: None).fields
    pic = f["pictures"]
    check(pic["cadence"] is True and (pic.get("blocks") or {}).get("cadence") == 4 and abs(pic["top_hz"] - 8.0) <= 0.3
          and len(pic["held_k"]) == int(w.sum()) and f["beats"] is not True,
          "a point beating 30 % at 9.6 Hz on a video that holds frames as the drone's does: the top is 8 Hz, and the beat "
          "above it is not heard (the whole word's balance left the top at 12 Hz)",
          f"{pic['held']:.2f} held, {pic['holds']}, blocks {pic.get('blocks')}, top {pic['top_hz']:.2f} Hz; {str(f.get('finding'))[:110]}")
    # N7: frames nearly the same, outside a cadence, are not said to be held pictures
    for g in got[:1] + [c44]:
        line = flicker.said_pictures(dict(g, held=0.5, top_hz=12.0))
        check("not in a cadence" in line and "repeat the one before" not in line and "holds pictures" not in line
              and "missing samples" not in line and "compression that copies a still scene" in line,
              "outside a cadence the stage says the frames are nearly the same, and the two things that make them so; it "
              "does not say the pictures were held", line)


def test_zz_pool_where_a_fork_server_cannot_listen_is_spawned():
    """0.5.6's macOS run (2026-11-15): on macOS a fork server listens on a socket file under TMPDIR, and Python before
    3.14 cannot start it when TMPDIR is so deep that the path passes macOS's 103 bytes; no pool started, and Find failed
    in every window of a batch. `progress.server_can_listen` says when, and `progress.context` spawns there instead.
    The name sorts last on purpose (see the shake test's note); it draws no random numbers."""
    print("\na pool where a fork server could not listen")
    import multiprocessing.util as mu
    from mcdonald import progress
    saved = (progress._context, progress._server_told, mu.abstract_sockets_supported, tempfile.tempdir)
    with tempfile.TemporaryDirectory() as td:
        deep = Path(td) / ("d" * max(8, 110 - len(td)))
        deep.mkdir()
        try:
            mu.abstract_sockets_supported = False             # as on macOS: the socket a file under TMPDIR
            tempfile.tempdir = str(deep)
            check(not progress.server_can_listen(version=(3, 12)) and progress.server_can_listen(version=(3, 14)),
                  "under a TMPDIR that deep a fork server cannot listen before Python 3.14, and can from 3.14",
                  f"TMPDIR of {len(str(deep))} characters")
            tempfile.tempdir = td
            check(progress.server_can_listen(version=(3, 12)) == (len(os.path.join(td, "pymp-12345678", "listener-12345678"))
                                                                  <= progress.SOCKET_MOST),
                  "under the machine's own temporary folder it can, where the path fits", f"{td}")
            mu.abstract_sockets_supported, tempfile.tempdir = saved[2], saved[3]
            progress._context, progress._server_told = None, False
            real = progress.server_can_listen
            progress.server_can_listen = lambda version=None: False
            try:
                ctx = progress.context()
                with progress.new_pool(2) as pool:
                    got = pool.map(_square, range(5))
            finally:
                progress.server_can_listen = real
            check(ctx.get_start_method() == "spawn" and got == [0, 1, 4, 9, 16],
                  "where it cannot, the package's pools are spawned, and they do the same work",
                  f"{ctx.get_start_method()}: {got}")
        finally:
            progress._context, progress._server_told, mu.abstract_sockets_supported, tempfile.tempdir = saved


# ---- Find's chains, carried on together (2026-11-15, IDEAS.md G11) ----------------------------------------------------
# Named to sort after every other test of this suite, so that adding it moves no other test to another `--part`; it
# draws from a generator of its own.
def _chains_one_pair_at_a_time(found, vmax, tol=6.0, max_skip=2):
    """`propose.chains` as it was until 2026-11-15: each pair carried on to its end before the next is begun."""
    from mcdonald import propose
    ns = sorted(found)
    at = {n: i for i, n in enumerate(ns)}
    arr = {n: np.array([(p[0], p[1], p[4]) for p in found[n]], float).reshape(-1, 3) for n in ns}
    out = []
    for i, n in enumerate(ns):
        for m in ns[i + 1:i + 2 + max_skip]:
            A, B, dt = arr[n], arr[m], m - n
            if not len(A) or not len(B):
                continue
            d = np.hypot(B[None, :, 0] - A[:, None, 0], B[None, :, 1] - A[:, None, 1])
            for ai, bi in zip(*np.nonzero((d <= vmax * dt) & (A[:, None, 2] == B[None, :, 2]))):
                a, b = found[n][ai], found[m][bi]
                v = ((b[0] - a[0]) / dt, (b[1] - a[1]) / dt)
                fr, pts, last_n, last, miss = [n, m], [a, b], m, b, 0
                for q in ns[at[m] + 1:]:
                    C = arr[q]
                    if len(C):
                        px, py = last[0] + v[0] * (q - last_n), last[1] + v[1] * (q - last_n)
                        slack = 8.0 * (q - last_n) / (last_n - n)
                        dd = np.where(C[:, 2] == a[4], propose.off_path(C[:, 0] - px, C[:, 1] - py, v, q - last_n, tol, slack),
                                      np.inf)
                        j = int(np.argmin(dd))
                        if dd[j] <= 1.0:
                            c = found[q][j]
                            fr.append(q)
                            pts.append(c)
                            v = ((c[0] - a[0]) / (q - n), (c[1] - a[1]) / (q - n))
                            last_n, last, miss = q, c, 0
                            continue
                    miss += 1
                    if miss > max_skip:
                        break
                if len(fr) >= 3:
                    amp, size = np.array([p[2] for p in pts]), np.array([p[3] for p in pts])
                    if len(fr) >= 6 or (amp.max() <= 2.0 * amp.min() and size.max() <= 1.6 * size.min()):
                        out.append((fr, pts))
    return out


def test_zz_propose_chains_carried_on_together_are_the_chains_made_one_pair_at_a_time():
    """Find's chains (`propose.chains`) are made with every pair of peaks carried on together, a frame at a time, since
    2026-11-15; before, each pair was carried on to its end before the next began, a Python loop over a few numbers at
    a time that was the one process's wait in Find at many CPUs (71 s of PR051's 87 s for 3,000 frames at 32). The
    chains must be the same, in the same order, to the bit: drawn frames of peaks -- frames missing and frames with
    none, peaks held still (a velocity of none), on whole pixels and between them, both polarities, things moving
    steadily among them -- are chained both ways, and every frame number and every point must be the same, each point
    the very peak it was in the input."""
    print("\npropose: chains carried on together are the chains made one pair at a time")
    from mcdonald import propose
    rng = np.random.default_rng(20261115)              # its own generator: nothing here moves another test's draws

    def drawn():
        ns, n = [], int(rng.integers(0, 500))
        for _ in range(int(rng.integers(1, 40))):
            ns.append(n)
            n += int(rng.choice([1, 1, 1, 1, 2, 3, 5]))
        W, H = [(64, 48), (640, 480), (1920, 1080)][int(rng.integers(3))]
        movers = [(rng.uniform(0, W), rng.uniform(0, H), float(rng.choice([0.0, rng.uniform(-30, 30)])),
                   float(rng.choice([0.0, rng.uniform(-30, 30)])), int(rng.choice([1, -1])))
                  for _ in range(int(rng.integers(0, 5)))]
        found = {}
        for n in ns:
            pk = []
            if rng.random() > 0.15:
                for _ in range(int(rng.integers(0, 13))):
                    x = rng.uniform(0, W)
                    pk.append((float(round(x) if rng.random() < 0.5 else x), float(rng.uniform(0, H)),
                               float(rng.uniform(1, 100)), float(rng.uniform(1, 30)), int(rng.choice([1, -1]))))
                for x, y, vx, vy, pol in movers:
                    if rng.random() < 0.8:
                        pk.append((x + vx * (n - ns[0]) + float(rng.choice([0.0, rng.normal(0, 2)])), y + vy * (n - ns[0]),
                                   float(rng.uniform(20, 40)), float(rng.uniform(5, 8)), pol))
            found[n] = [(*pk[k], 0.0) for k in rng.permutation(len(pk))]
        return found

    differ, made, kinds = 0, 0, set()
    for k in range(240):
        found = drawn()
        vmax, tol, skip = [(propose.VMAX, 6.0, 2), (50.0, 6.0, 2), (propose.VMAX, 20.0, 1), (1000.0, 1.0, 4),
                           (5.0, 6.0, 0)][k % 5]
        old, new = _chains_one_pair_at_a_time(found, vmax, tol, skip), propose.chains(found, vmax, tol, skip)
        made += len(old)
        kinds |= {len(f) >= 6 for f, _ in old}
        if len(old) != len(new) or any(f0 != f1 or len(p0) != len(p1) or any(a is not b for a, b in zip(p0, p1))
                                       or any(type(n) is not int for n in f1) for (f0, p0), (f1, p1) in zip(old, new)):
            differ += 1
    check(differ == 0 and made > 5000 and kinds == {True, False},
          "on 240 drawn inputs the chains are the same, in the same order, each point the input's own peak",
          f"{made} chains, {differ} inputs differ")
    steady = [n for n in range(10, 30) if n != 17]
    found = {n: [(100.0 + 7.5 * n, 200.0 - 2.0 * n, 30.0, 6.0, 1, 0.0)] for n in steady}
    got = propose.chains(found)
    check(bool(got) and got[0][0] == steady and all(p is found[n][0] for n, p in zip(steady, got[0][1])),
          "one thing moving steadily, a frame missing, is one chain from its first frame to its last",
          f"{len(got)} chains, the first {got[0][0][:3] if got else None}...")


def _all_round_whole_window(g, x, y, pol, width):
    """`propose.all_round` as it was until 2026-11-15: the whole window smoothed, and a mask of it for each sector."""
    from scipy import ndimage
    from mcdonald import propose
    r = max(0.5 * width, 3.0)
    reach = int(round(max(2.0, 0.5 * r)))
    R = int(np.ceil(2.8 * r)) + reach + 1
    H, W = g.shape
    xi, yi = int(round(x)), int(round(y))
    win = g[np.ix_(np.clip(np.arange(yi - R, yi + R + 1), 0, H - 1), np.clip(np.arange(xi - R, xi + R + 1), 0, W - 1))]
    near = (pol * ndimage.gaussian_filter(win, max(0.5 * r, 1.0)))[R - reach:R + reach + 1, R - reach:R + reach + 1]
    cy, cx = np.unravel_index(np.argmax(near), near.shape)
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
    yy, xx = yy - (cy - reach), xx - (cx - reach)
    rr = np.hypot(xx, yy)
    core = float(win[rr <= 0.8 * r].mean())
    ring = (rr > 1.8 * r) & (rr <= 2.8 * r)
    sector = np.floor((np.arctan2(yy, xx) + np.pi) / (2 * np.pi) * propose.SECTORS).astype(int) % propose.SECTORS
    contrast = np.array([pol * (core - float(win[ring & (sector == s)].mean())) for s in range(propose.SECTORS)])
    return float(np.clip(contrast.min() / contrast.max(), 0.0, 1.0)) if contrast.max() > 0 else 0.0


def test_zz_propose_spots_seen_all_round_are_read_as_before():
    """Find asks of each spot how much of the way round it the background is seen (`propose.all_round`). Since
    2026-11-15 it smooths only the part of the window its search for the core reaches, with the kernel's radius
    beyond, and takes each sector's pixels from one sort, made once for each window's geometry; before, it smoothed
    the whole window and made a mask of it for each of the sixteen sectors -- the largest part of Find's time a frame
    on 1080p clips with many spots (226 of PR113's 752 ms). Every reading must be the same to the bit: at drawn
    places on a drawn sky with discs, bars and edges in it -- the frame's edges and corners included, where the
    window is cut -- at every width a spot or a thing is given, both polarities, and the same place twice (the kept
    geometry)."""
    print("\npropose: spots seen all round are read as before, to the bit")
    from scipy import ndimage
    from mcdonald import propose
    rng = np.random.default_rng(20261116)              # its own generator: nothing here moves another test's draws
    H, W = 300, 420
    g = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 2.0) * 30 + 100
    yy, xx = np.mgrid[0:H, 0:W]
    for _ in range(25):
        cx, cy, rad, amp = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(2, 40), rng.uniform(-80, 80)
        g += amp * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * rad ** 2))
    g[120:140, 50:330] += 60                                       # a bar, and a block's edge
    g[:, 380:] -= 50
    g = g.astype(np.float32)
    differ, n = 0, 0
    for k in range(700):
        x = float(rng.choice([rng.uniform(-5, W + 5), rng.uniform(0, 30), rng.uniform(W - 30, W)]))
        y = float(rng.choice([rng.uniform(-5, H + 5), rng.uniform(0, 30), rng.uniform(H - 30, H)]))
        width = float(rng.choice([rng.uniform(1, 12), rng.uniform(12, 110), 3.7 * float(rng.choice(propose.LADDER)),
                                  float(np.sqrt(rng.integers(1, 200)))]))
        pol = int(rng.choice([1, -1]))
        for _ in range(2 if k % 7 == 0 else 1):
            n += 1
            differ += repr(propose.all_round(g, x, y, pol, width)) != repr(_all_round_whole_window(g, x, y, pol, width))
    check(differ == 0, f"on {n} drawn readings, edges and corners and the same place twice among them, every one the same",
          f"{differ} differ")
    # And the smoothing itself, pixel for pixel: a reading moves only where the brightest pixel does, and a pixel cut a
    # kernel's tap too close (3e-4 of its weight) moves a few in the last bits and no reading here.
    unlike, sizes = 0, 0
    for width in sorted({float(np.sqrt(a)) for a in range(1, 400)} | {3.7 * s for s in propose.LADDER}):
        r = max(0.5 * width, 3.0)
        reach = int(round(max(2.0, 0.5 * r)))
        R = int(np.ceil(2.8 * r)) + reach + 1
        y0, x0 = int(rng.integers(0, max(1, H - 2 * R - 1))), int(rng.integers(0, max(1, W - 2 * R - 1)))
        win = np.pad(g, 2 * R, mode="reflect")[y0:y0 + 2 * R + 1, x0:x0 + 2 * R + 1]
        sigma = max(0.5 * r, 1.0)
        sizes += 1
        unlike += not np.array_equal(propose._smoothed_middle(win, reach, sigma),
                                     ndimage.gaussian_filter(win, sigma)[R - reach:R + reach + 1, R - reach:R + reach + 1])
    check(unlike == 0, f"the middle of the window smoothed alone is the whole window's, pixel for pixel, at all {sizes} sizes",
          f"{unlike} differ")



def _drawn_layers_clip(td, name, vx_of, size=704, frames=24, seed=20261116):
    """A drawn clip `size` px square whose row y moves vx_of(y) px a frame across the picture, from its own RNG: the
    texture is smoothed noise, sampled at each row's place frame by frame, with a little new noise in every frame."""
    import subprocess
    from PIL import Image
    from scipy import ndimage
    rng = np.random.default_rng(seed)
    big = ndimage.gaussian_filter(rng.normal(0, 1, (size + 80, size + 500)), 3.0)
    big = 30.0 * big / big.std()
    src = Path(td) / f"src-{name}"
    src.mkdir()
    yy, xx = np.mgrid[0:size, 0:size].astype(float)
    v = vx_of(yy)
    for n in range(1, frames + 1):
        g = ndimage.map_coordinates(big, [yy + 40, xx + 250 - v * n], order=1, mode="wrap")
        Image.fromarray(np.clip(120 + g + rng.normal(0, 1.0, g.shape), 0, 255).astype(np.uint8)).save(src / f"f{n:05d}.png")
    video = Path(td) / f"{name}.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(src / "f%05d.png"), "-c:v", "ffv1", "-pix_fmt", "gray",
                    str(video)], check=True)
    return clipmod.Clip(video, Path(td) / f"frames-{name}")


def test_zz_scene_dense_field_maps_two_layers_and_the_change_across_one():
    """`layers --dense` (IDEAS.md A14, method section 65): 128-px templates every 16 px on a drawn clip of two layers. The
    upper 400 px move 3 px a frame at the top, 0.5 px a frame faster every 100 px down (a shear: what a surface whose range
    changes down the picture gives); the lower 304 px move -2 px a frame. The dense field must find both layers, put the
    second where it is, keep its neighbours together, and read the first layer's change across the picture -- and change
    nothing else `layers` gives."""
    print("\nlayers' dense field: two layers, and the change across one")
    import shutil
    from mcdonald import dense, layers
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    vx = lambda y: np.where(y < 400, 3.0 + 0.5 * y / 100.0, -2.0)
    with tempfile.TemporaryDirectory() as td:
        clip = _drawn_layers_clip(td, "two", vx)
        none = np.zeros((clip.H, clip.W), bool)
        masks = dict(blocks=none, graphics=none, colour=True, tinted=False)
        quiet = lambda *a: None
        plain = layers.measure(clip, masks, k=5, out=str(Path(td) / "plain"), procs=2, say=quiet)
        said = []
        found = layers.measure(clip, masks, k=5, out=str(Path(td) / "dense"), procs=2, say=said.append, dense=4)
        d = found.fields["dense"]
        rest = {key: v for key, v in found.fields.items() if key != "dense"}
        same_csv = Path(td, "plain_layers.csv").read_bytes() == Path(td, "dense_layers.csv").read_bytes()
        check(rest == plain.fields and same_csv and {key: v for key, v in found.result.items() if key != "dense field"} == plain.result,
              "asked for, the dense field changes nothing else layers gives: the same fields, result and <tag>_layers.csv")
        e = d.get("empty_pairs", {})
        check(d.get("floor") == 0.5 and max(e.get("half_turn", 1), e.get("other_clip", 1)) <= dense.NULL_SHARE,
              "on drawn texture the empty pairs keep under 1 % at today's floor, so the rule is today's",
              f"floor {d.get('floor')}, empty pairs keep {e.get('half_turn')} and {e.get('other_clip')}")
        s = d.get("two_layers") or {}
        r = d.get("rows_kept", {})
        check(d.get("pairs_read") == 4 and s.get("pairs") == 4 and (r.get("median") or 0) > 20 * (r.get("today_median") or 1e9),
              "both layers read in every pair, with over 20 times the matches of 128-px templates every 96 px",
              f"{s.get('pairs')} of {d.get('pairs_read')} pairs; {r.get('median')} matches a pair against {r.get('today_median')}")
        # the second layer's own rows centre near y = 520: the first's motion there, 3 + 0.5 * 5.2 = 5.6 px a frame, against -2
        apart = s.get("apart_px_per_s") or 0.0
        fast, slow = s.get("faster_y_share") or [1, 1, 1], s.get("slower_y_share") or [0, 0, 0]
        check(abs(apart - 7.6 * 30) < 0.02 * 7.6 * 30 and fast[2] < 0.55 and slow[0] > 0.6 and 0.68 < slow[1] < 0.8,
              "the second layer 7.6 px a frame from the first where it is; the faster above, the slower in the lower part",
              f"{apart:.0f} px/s against {7.6 * 30:.0f}; the faster centred {fast[1]:.0%} of the way down ({fast[0]:.0%}-"
              f"{fast[2]:.0%}), the slower {slow[1]:.0%} ({slow[0]:.0%}-{slow[2]:.0%})")
        check((s.get("neighbours_same") or 0) > 0.97 and (s.get("neighbours_by_chance") or 1) < 0.65,
              "neighbouring matches lie in the same layer, far more often than by chance: a map of where each layer is",
              f"{s.get('neighbours_same')} against {s.get('neighbours_by_chance')}")
        c = d.get("change_across") or {}
        got = {p: (c.get(p) or {}).get("median", np.nan) for p in ("spread", "turn", "stretch")}
        err = {p: (c.get(p) or {}).get("error") or np.inf for p in ("spread", "turn", "stretch")}
        check(abs(got["spread"]) < 0.5 and abs(got["turn"] + 15.0) < 0.5 and abs(got["stretch"] - 15.0) < 0.5
              and abs(got["turn"] + 15.0) < 3 * err["turn"] + 0.1 and abs(got["stretch"]) > 30 * err["stretch"],
              "across the first layer: no spreading, and the shear's 15 px/s per 100 px as turning and stretching, far past their errors",
              f"spread {got['spread']:+.2f}, turn {got['turn']:+.2f}, stretch {got['stretch']:+.2f} +/- {err['stretch']:.2f} px/s per 100 px")
        check(dense.median_error([1.0, 2.0]) is None and abs(dense.median_error(np.random.default_rng(3).normal(0, 1, 400)) - 0.063) < 0.01,
              "the median's error from the pairs' own scatter: none from two, 1.25/sqrt(n) of a normal sigma from many")
        files = [Path(td, f"dense_dense{x}") for x in (".csv", "_map.csv", ".png")]
        rows = Path(td, "dense_dense.csv").read_text().splitlines() if files[0].exists() else []
        check(all(f.exists() and str(f) in found.files for f in files) and len(rows) == 5
              and any(x.startswith("dense field:") for x in layers.said(found.fields)) and "dense field" in found.result,
              "it writes a row a pair, the map of every match kept, and the figure, and says what it found",
              f"{[f.name for f in files if f.exists()]}")
        again = []
        second = layers.measure(clip, masks, k=5, procs=2, say=again.append, dense=4)
        check(second.fields["dense"] == d and any("the dense field from" in x for x in again),
              "measured again, the dense field is read back from beside the frames, the same")


def test_zz_scene_dense_floor_and_the_scrambled_frame():
    """The dense field's match rule: the lowest peak floor at which neither empty pair keeps over 1 % of its templates,
    each empty pair counted alone (the worse sets it); and the empty pair's scrambled frame: the same power at every
    scale, nothing where it was."""
    print("\nlayers' dense field: the floor the empty pairs set, and the scrambled frame")
    from mcdonald import dense
    rng = np.random.default_rng(1116)
    quiet = np.column_stack([rng.uniform(0.0, 0.45, 2000), rng.uniform(0.0, 0.4, 2000)])
    loud = quiet.copy()
    loud[:60, 0], loud[:60, 1] = np.linspace(0.55, 0.70, 60), 0.0           # 3 % above 0.55, 1 % above 0.65
    f, at = dense.floor_of(quiet, quiet)
    check(f == 0.5 and at == [0.0, 0.0], "two quiet empty pairs leave today's floor of 0.5", f"{f}, {at}")
    f, at = dense.floor_of(quiet, loud)
    check(f is not None and 0.64 <= f <= 0.66 and at[1] <= dense.NULL_SHARE and dense.kept_at(loud, round(f - 0.01, 2)).mean() > dense.NULL_SHARE,
          "where one empty pair keeps more, the floor is raised to the lowest at which it keeps 1 % or less", f"{f}, {at}")
    worst = np.column_stack([np.full(100, 0.995), np.zeros(100)])
    f, at = dense.floor_of(quiet, worst)
    check(f is None and at[1] == 1.0, "an empty pair that keeps everything at every floor leaves no rule: nothing is read", f"{f}")
    gy, gx = np.mgrid[0:12, 0:20]
    xy = np.column_stack([80.0 + 16 * gx.ravel(), 80.0 + 16 * gy.ravel()])
    halves = np.where(gy.ravel() < 6, 1, 2)
    chequer = 1 + (gx.ravel() + gy.ravel()) % 2
    split, mixed = dense.neighbours(xy, halves), dense.neighbours(xy, chequer)
    check(abs(split["same"] - 1 + 20 / split["pairs"]) < 1e-12 and mixed["same"] == 0.0 and split["chance"] == mixed["chance"] == 0.5,
          "neighbours: a picture split in two halves keeps all but the line between them together, a chequer none; chance 1/2",
          f"{split}, {mixed}")
    ridge = np.column_stack([np.full(100, 0.9), np.full(100, 0.88)])
    check(not dense.kept_at(ridge, 0.5).any(), "a match no further than 0.05 above its runner-up is never kept, at any floor")
    from scipy import ndimage
    g = (ndimage.gaussian_filter(rng.normal(0, 1, (240, 320)), 2.0) * 40 + 120).astype(np.float32)
    bad = np.zeros(g.shape, bool)
    bad[:20] = True
    s, m = dense.scrambled(g, bad, 7)
    s2, _ = dense.scrambled(g, bad, 7)
    filled = np.where(bad, np.median(g[~bad]), g).astype(np.float64)
    p0 = np.abs(np.fft.rfft2(filled - filled.mean()))
    p1 = np.abs(np.fft.rfft2(s.astype(np.float64) - s.mean()))
    r = float(np.corrcoef(s.ravel(), g.ravel())[0, 1])
    check(np.array_equal(s, s2) and np.array_equal(m, bad) and float(np.abs(p1 - p0).max() / p0.max()) < 1e-4 and abs(r) < 0.1,
          "the scrambled frame has the frame's power at every scale, nothing in its place, its mask, and one seed one frame",
          f"power within {float(np.abs(p1 - p0).max() / p0.max()):.1e}; correlation with the frame {r:+.3f}")


def test_zzz_flicker_says_the_band_it_listened_in():
    """The maintainer's decision of 2026-11-17, "say the band in words": every "no beat" of the flicker stage ends with
    the band a beat was listened for in. Where the frames were read as a cadence the band stops under the frame rate's
    top, and the finding says how far, that faster beats were not listened for, what was measured that cut it, and the
    two things that make such frames (a slower source, or compression that copies a still scene: the stage cannot tell
    which). Two drawn videos through the whole stage: a constant point with a new picture on every frame, and PR34's
    kind, 10 pictures a second shown at 30, each held three frames. Then the fields of an envelope from before, which
    record no band: nothing is guessed, and a finding is left as it was. (Named to sort last: a test added in the
    middle would move every later one to another part of `--part K/N`.)"""
    print("\nflicker: every \"no beat\" says the band it listened in")
    from mcdonald import flicker
    still = _Beating([(0, 0, 0)])
    f = flicker.measure(still, {"object": {n: still.at(0, n) for n in range(1, 151)}}, say=lambda *a: None).fields
    b = flicker.listened_in(f) or {}
    check(f["beats"] is False and b.get("lowered") is False and b.get("lo") == flicker.LOW
          and abs(b["top"] - flicker.TOP * still.fps / 2) < 1e-9 and b["grid"] == b["top"]
          and f["finding"].endswith("; a beat was listened for between 1.5 and 12.0 Hz") and "not listened for" not in f["finding"],
          "a constant point, a new picture on every frame: no beat, listened for over the whole band, 1.5 to 12.0 Hz",
          f["finding"][-110:])
    rng = np.random.default_rng(34)
    level = np.repeat(1 + 0.2 * rng.normal(size=60), 3)[:152]            # a new brightness each picture, held 3 frames
    clip = _Held(np.r_[level[:1], level], hold=3, width=1.5)
    lines = []
    g = flicker.measure(clip, {"object": {n: clip.at(0, n) for n in range(1, 151)}}, say=lambda *a: lines.append(" ".join(map(str, a)))).fields
    b, said = flicker.listened_in(g) or {}, str(g.get("finding"))
    check(g["beats"] is False and b.get("lowered") is True and abs(b["top"] - 4.0) <= 0.05 and abs(b["grid"] - 12.0) <= 0.05
          and b["every"] == [2, 3] and abs(b["top"] - g["pictures"]["top_hz"]) < 1e-9,
          "10 pictures a second shown at 30: the band is read as cut short, 4.0 Hz where the frame rate gives 12.0",
          str({k: v for k, v in b.items() if k != "held"}))
    check("; a beat was listened for between 1.5 and 4.0 Hz only. Faster beats, up to the 12.0 Hz this frame rate could carry, "
          "were not listened for. 67% of the frames nearly repeat the one before in a steady pattern (2 of every 3), so the "
          "picture is new only 10.0 times a second. A source that delivers pictures at that rate does this. So does compression "
          "that copies a still scene from frame to frame, and then the object's own picture may still be new on every frame. "
          "The stage cannot tell which, so a beat faster than 4.0 Hz may have gone unheard" in said
          and said.endswith("may have gone unheard") and "holds pictures" not in said and "carries" not in said,
          "and its \"no beat\" says so: the band, that faster beats were not listened for, what was measured, both things "
          "that make it, and that a faster beat may have gone unheard", said[-420:])
    line = next((x for x in lines if "nearly the same as the one before" in x), "")
    check("in a cadence (2 of every 3). The picture is new only 10.0 times a second, so a beat is listened for between 1.5 and "
          "4.0 Hz only, not up to the 12.0 Hz the frame rate could carry. A source that delivers pictures at that rate does this."
          in line and line.endswith("The stage cannot tell which") and "holds pictures" not in line,
          "the stage's own line says the same as it measures, and no longer that the video holds pictures", line.strip()[:200])
    # an envelope from before: no top_hz (the stage's fields before it recorded one, or a cut-down envelope), or pictures
    # with no word for how they fall (before 2026-10-29). No band is read, and a finding is left as it was
    no_top = {k: v for k, v in g.items() if k != "top_hz"}
    no_word = dict(g, pictures={k: v for k, v in g["pictures"].items() if k != "cadence"})
    was = "no beat reaches 3 times what the background beside it does"
    check(all(flicker.listened_in(x) is None and flicker.listened_said(x) == "" and flicker.with_band(was, x) == was
              for x in (no_top, no_word, dict(g, pictures=None), {})),
          "fields that record no band (no top_hz, or no word for how the pictures fall): none is read, and a finding stays "
          "as it was")
    check(flicker.with_band(was, g).startswith(was + "; a beat was listened for between 1.5 and 4.0 Hz only.")
          and flicker.with_band(said, g) == said and flicker.with_band(None, g) is None,
          "fields that record it give an older finding its band, once: a finding that says its band is left alone")
    check(flicker.listened_why(flicker.listened_in(f)) == "" and flicker.listened_why(None) == ""
          and flicker.listened_why(b, who="the test", plain=True).startswith("Faster rhythms, up to 12.0 times a second at this "
                                                                             "frame rate, were not looked for. 67% of the frames")
          and flicker.listened_why(b, who="the test", plain=True).endswith("The test cannot tell which, so a rhythm faster than "
                                                                           "4.0 times a second may have gone unseen."),
          "a band that is not cut short has no why; the report's words for one that is speak of a rhythm, times a second")



def _gs_drawn_video(path, frames=90, size="320x240", seed=1, bframes=2):
    """A drawn H.264 video with B frames (reordered: the order shown is not the order decoded), noise in every frame so
    that no two frames are alike: for the checks that decoding fewer frames, or on threads, gives the same bytes."""
    import subprocess
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"testsrc2=size={size}:rate=30,noise=alls=20:allf=t+u:all_seed={seed}", "-frames:v", str(frames),
                    "-c:v", "libx264", "-g", "12", "-bf", str(bframes), "-pix_fmt", "yuv420p", str(path)], check=True)


def test_decoding_stops_at_the_windows_last_frame():
    """2026-11-18 (gpu-speed): a window's frames, and its luma planes, are extracted with ffmpeg told how many to write
    (`-frames:v`), so that it stops at the window's last frame instead of decoding the rest of the video and dropping
    it (PR113's frames 380-440: 4,851 frames after the window, 3.7 s of a 41-s case on the graphics card). The files
    are the same, byte for byte, as the extraction without it writes; a window that runs past the clip's end still ends
    where the clip does."""
    print("\ndecoding: the extraction stops at the window's last frame")
    import subprocess
    import tempfile
    from mcdonald.clip import Clip, every_frame
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        v = td / "drawn.mp4"
        _gs_drawn_video(v)
        c = Clip(v, td / "frames", 20, 41)
        old = td / "old"
        old.mkdir()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(v), "-vf", "select='between(n,19,40)'", *every_frame(),
                        "-start_number", "20", str(old / c.pat)], check=True)
        made = sorted(p.name for p in (td / "frames").glob("f*.png"))
        same = made == sorted(p.name for p in old.glob("f*.png")) and all(
            (td / "frames" / m).read_bytes() == (old / m).read_bytes() for m in made)
        check(same and len(made) == 22, "the window's frames are the ones the whole decode wrote, byte for byte",
              f"{len(made)} frames, {made[0]} to {made[-1]}")
        c.extract_luma()
        lold = td / "lold"
        lold.mkdir()
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(v), "-vf", "select='between(n,19,40)',extractplanes=y",
                        *every_frame(), "-pix_fmt", "gray", "-start_number", "20", str(lold / c.pat)], check=True)
        lmade = sorted(p.name for p in (td / "frames" / c.LUMA).glob("f*.png"))
        check(lmade == made and all((td / "frames" / c.LUMA / m).read_bytes() == (lold / m).read_bytes() for m in lmade),
              "and so are its luma planes")
        asked = []
        real = subprocess.run
        try:
            subprocess.run = lambda cmd, *a, **k: (asked.append(list(cmd)), real(cmd, *a, **k))[1]
            Clip(v, td / "again", 30, 35)
        finally:
            subprocess.run = real
        ext = [a for a in asked if a[:1] == ["ffmpeg"]]
        check(ext and "-frames:v" in ext[-1] and ext[-1][ext[-1].index("-frames:v") + 1] == "6",
              "ffmpeg is told to stop after the window's 6 frames", " ".join(ext[-1][-6:]) if ext else "no ffmpeg run")
        tail = Clip(v, td / "tail", 80, 120)
        check(tail.n1 == 90 and tail.extracted() and len(list((td / "tail").glob("f*.png"))) == 11,
              "a window past the clip's end still ends at its last frame", f"n1 {tail.n1}")


def _sk_clip(path, kind):
    """A drawn H.264 clip for the seek's checks (method section 86), noise in every frame so that no two are alike:
    "closed" (B frames, a key frame where x264 chooses), "open" (open GOPs: the key frames are I frames that are not IDR,
    with B frames shown before them that refer to the GOP before), "vfr" (B frames, the time between frames uneven: three
    gaps of 0.4 to 1.4 s), "cut" (the closed clip copied from 1.1 s on, so that its edit list discards the frames before
    that which its first key frame's GOP holds), "mpeg4" (MPEG-4 part 2 in AVI: a kind a seek was not held on)."""
    import subprocess
    src = f"testsrc2=size=320x240:rate=30,noise=alls=20:allf=t+u:all_seed={2 if kind == 'vfr' else 1}"
    base = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-frames:v", "150"]
    if kind == "open":
        cmd = base + ["-c:v", "libx264", "-g", "24", "-bf", "3", "-x264-params", "open-gop=1:keyint=24:min-keyint=24:scenecut=0",
                      "-pix_fmt", "yuv420p", str(path)]
    elif kind == "vfr":
        cmd = base + ["-vf", "settb=1/90000,setpts='N*3003+if(gte(N,40),40000,0)+if(gte(N,80),123457,0)+if(gte(N,81),77,0)'",
                      "-fps_mode", "passthrough", "-c:v", "libx264", "-g", "12", "-bf", "2", "-pix_fmt", "yuv420p", str(path)]
    elif kind == "mpeg4":
        cmd = base + ["-c:v", "mpeg4", "-g", "12", "-bf", "2", "-q:v", "4", str(path)]
    else:
        whole = path.with_name(path.stem + "_whole.mp4") if kind == "cut" else path
        subprocess.run(base + ["-c:v", "libx264", "-g", "12", "-bf", "2", "-pix_fmt", "yuv420p", str(whole)], check=True)
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", "1.1", "-i", str(whole), "-c", "copy", str(path)] if kind == "cut" else None
    if cmd:
        subprocess.run(cmd, check=True)
    return path


def _sk_select(v, a, b, out, luma=False, pat="f%05d.png"):
    """Frames a..b as dev-0.6 e05b870's `Clip.extract` (or `extract_luma`) wrote them, its command verbatim: selected by
    their count from the video's first frame."""
    import subprocess
    from mcdonald.clip import every_frame
    out.mkdir(parents=True, exist_ok=True)
    if luma:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(v), "-vf", f"select='between(n,{a - 1},{b - 1})',extractplanes=y",
                        *every_frame(), "-pix_fmt", "gray", "-frames:v", str(b - a + 1), "-start_number", str(a), str(out / pat)], check=True)
    else:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(v), "-vf", f"select='between(n,{a - 1},{b - 1})'", *every_frame(),
                        "-frames:v", str(b - a + 1), "-start_number", str(a), str(out / pat)], check=True)
    return out


def _sk_same(x, ref, a, b, pat="f%05d.png"):
    """Whether folder x holds frames a..b under the names folder `ref` holds them (and `ref` nothing else), byte for byte;
    x may hold other frames as well."""
    want = {pat % n for n in range(a, b + 1)}
    have = {p.name for p in Path(ref).glob("*.png")}
    return have == want and all((Path(x) / m).is_file() and (Path(x) / m).read_bytes() == (Path(ref) / m).read_bytes() for m in want)


def _sk_keys(v):
    """The decoded frames' numbers (from 1) that are key frames, as ffprobe gives them, and how many frames there are."""
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=key_frame", "-of", "csv=p=0", str(v)],
                         capture_output=True, encoding="utf-8").stdout.split()
    return [i + 1 for i, f in enumerate(out) if f.startswith("1")], len(out)


def test_a_window_far_in_is_decoded_from_the_key_frame_before_it():
    """2026-11-19 (seek, method section 86): a window is extracted by a seek -- decoded from a key frame before it whose
    number is known, its frames chosen by their own timestamps -- once the video's frames are numbered, and the files are
    the ones selecting the frames by their count from the first frame writes (dev-0.6 e05b870's command), byte for byte
    and by name: on B frames, an uneven time between frames, and an edit list that discards frames; windows on a key
    frame, just before and just after one, one frame long, over several GOPs, past the end of what is numbered, and the
    last frames; and the luma planes. On open GOPs the seek does not hold, and select extracts the same files."""
    print("\nclip: a window far into its video, decoded from the key frame before it")
    import tempfile
    from mcdonald import clip as cm
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for kind in ("closed", "open", "vfr", "cut"):
            v = _sk_clip(td / f"{kind}.mp4", kind)
            keys, F = _sk_keys(v)
            cm._numberings.clear()
            first = cm.Clip(v, td / kind / "first", 60, 70)
            got = cm.numbering(v)
            check(first.how.startswith("select") and got is not None and len(got) >= 70 and _sk_same(first.dir, _sk_select(v, 60, 70, td / kind / "r"), 60, 70),
                  f"{kind}: the first window is selected by its count, the same files, and numbers the frames to its end",
                  f"{first.how}; {len(got or ())} numbered")
            inside = [k for k in keys if 12 <= k <= 60][-1]
            past = [k for k in keys if k > 75][0]
            wins = [(inside, inside), (inside - 1, inside - 1), (inside + 1, inside + 1), (inside, inside + 5), (inside - 1, inside + 5),
                    (inside + 1, inside + 9), (inside - 3, min(F, inside + 40)), (past, past + 6), (past + 1, past + 1), (F - 4, F), (F, F)]
            # An open GOP's key frame is an I frame that is not IDR: decoded from it, the decoder says it cannot find the
            # frames before it that the GOP's first B frames refer to ("mmco: unref short failure"), and a seek that ffmpeg
            # said anything on is not used. The first window falls back to select, and the video's later ones are selected.
            want = "select" if kind == "open" else "seek"
            fails, hows = [], []
            for i, (a, b) in enumerate(wins):
                c = cm.Clip(v, td / kind / f"w{i}", a, b)
                hows.append(c.how)
                if not c.how.startswith(want) or not _sk_same(c.dir, _sk_select(v, a, b, td / kind / f"r{i}"), a, b):
                    fails.append(f"{a}-{b} {c.how}")
            check(not fails, f"{kind}: {len(wins)} windows " + ("selected" if kind == "open" else "sought")
                  + ", each the files select writes, byte for byte and by name", "; ".join(fails) or f"key frames {keys[:6]}..., {F} frames")
            if kind == "open":
                check(hows[0] == "select (the seek did not give exactly these frames)"
                      and all(h == "select (a seek did not hold on this video earlier in this process)" for h in hows[1:]),
                      "open: the first seek did not hold, and the video's later windows were not tried", hows[0])
            c = cm.Clip(v, td / kind / "lw", inside + 1, inside + 9)
            c.extract_luma()
            check(c.how.startswith(want) and _sk_same(c.dir / c.LUMA, _sk_select(v, inside + 1, inside + 9, td / kind / "lr", luma=True),
                                                      inside + 1, inside + 9),
                  f"{kind}: and so are a window's luma planes", c.how)


def test_a_seek_that_cannot_be_held_is_left_to_select():
    """2026-11-19 (seek, method section 86): where a seek is not held -- a kind of video it was not checked on, an ffmpeg
    that cannot print the frames it decodes, a numbering the frames decoded do not bear out, another file at the same
    path -- the window is extracted by select as before, the same files; a seek asked to stop leaves nothing behind."""
    print("\nclip: a seek that cannot be held is left to select")
    import tempfile
    from mcdonald import clip as cm
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        v = _sk_clip(td / "drawn.avi", "mpeg4")
        cm._numberings.clear()
        cm.Clip(v, td / "a", 60, 70)
        c = cm.Clip(v, td / "b", 100, 110)
        check("a seek was not held on" in c.how and cm.numbering(v) is None and _sk_same(c.dir, _sk_select(v, 100, 110, td / "br"), 100, 110),
              "MPEG-4 part 2 in AVI is selected, and numbered by nothing", c.how)
        v = _sk_clip(td / "drawn.mp4", "closed")
        keep = cm._printing
        try:
            cm._printing = lambda: False
            cm.Clip(v, td / "c", 60, 70)
            c = cm.Clip(v, td / "d", 100, 110)
            check(c.how.startswith("select") and cm.numbering(v) is None and _sk_same(c.dir, _sk_select(v, 100, 110, td / "dr"), 100, 110),
                  "an ffmpeg that cannot print what it decodes numbers nothing, and selects", c.how)
        finally:
            cm._printing = keep
        cm.Clip(v, td / "e", 60, 120)
        key = cm._identity(v)
        good = cm._numberings[key]
        cm._numberings[key] = good[:99] + (good[99] + 1,) + good[100:]          # frame 100's timestamp off by one tick
        c = cm.Clip(v, td / "f", 95, 105)
        check(c.how == "select (the seek did not give exactly these frames)" and _sk_same(c.dir, _sk_select(v, 95, 105, td / "fr"), 95, 105),
              "a numbering the decoded frames do not bear out is not used: the window is selected", c.how)
        c = cm.Clip(v, td / "f2", 112, 114)
        check(c.how == "select (a seek did not hold on this video earlier in this process)" and _sk_same(c.dir, _sk_select(v, 112, 114, td / "f2r"), 112, 114),
              "and the video's later windows are selected without trying again", c.how)
        cm._numberings[key] = good
        cm._unheld.discard(key)
        c = cm.Clip(v, td / "g", 100, 110, extract=False)
        check(c.extract(stop=lambda: True) is False and not c.extracted() and not list(c.dir.glob(".seek-*")),
              "a seek asked to stop returns False and leaves nothing behind", c.how)
        check(c.extract() is True and c.how == "seek" and _sk_same(c.dir, _sk_select(v, 100, 110, td / "gr"), 100, 110),
              "and done again, it is the select's files", c.how)
        _sk_clip(td / "other.mp4", "vfr").replace(v)                           # another video at the same path
        check(cm.numbering(v) is None and cm.numbering(v, td / "e") is None,
              "another file at the same path has no numbering, in the process or in the frames folder")
        c = cm.Clip(v, td / "h", 100, 110)
        check(c.how.startswith("select") and _sk_same(c.dir, _sk_select(v, 100, 110, td / "hr"), 100, 110),
              "and its window is selected", c.how)


def test_the_numbering_is_kept_beside_the_frames_for_the_next_process():
    """2026-11-19 (seek, method section 86): the numbering of a video's frames -- each frame's timestamp, as select decoded
    them from the first -- is kept in the frames folder, so that a later process seeks: read back it is the same,
    timestamp for timestamp, also where the time between frames is uneven; it is not another file's."""
    print("\nclip: the numbering kept beside the frames")
    import tempfile
    from mcdonald import clip as cm
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        v = _sk_clip(td / "vfr.mp4", "vfr")
        cm._numberings.clear()
        cm.Clip(v, td / "frames", 60, 120)
        mine = cm.numbering(v)
        key = cm._identity(v)
        check(cm._numbering_file(td / "frames", key[0]).is_file() and cm._read_numbering(td / "frames", key) == mine and len(mine) >= 120,
              "kept in the frames folder, and read back the same, timestamp for timestamp", f"{len(mine or ())} frames")
        steps = (0, 3003, 6006, 46009, 49012, 172469, 172546, 175549, 175550, 178553)
        cm._write_numbering(td / "x", key, steps)
        check(cm._read_numbering(td / "x", key) == steps, "uneven steps are read back as written", str(cm._read_numbering(td / "x", key)))
        check(cm._read_numbering(td / "x", (key[0], key[1] + 1, key[2])) is None, "a file's numbering is not another's")
        cm._numberings.clear()
        c = cm.Clip(v, td / "frames", 130, 140)
        check(c.how == "seek" and _sk_same(c.dir, _sk_select(v, 130, 140, td / "r"), 130, 140),
              "a later process seeks by it, and writes the select's files", c.how)


def test_the_frame_list_is_read_once_beside_the_case_and_is_the_plain_list():
    """2026-11-18 (gpu-speed): `integrity.frame_list`, every frame's key flag, picture type and packet size (what the
    container report reads), decodes the whole video. It is now begun as a case starts, read on the CPUs this process may
    use without the inverse transform and loop filter, and kept for the process: the same list, byte for byte, as one
    thread decoding everything gives (every PURSUE video and the data folder's other footage, H.264, HEVC, FFV1 and
    MPEG-1, were checked; here a drawn one with B frames). A file changed at the same path is read again."""
    print("\nintegrity: the frame list read once, beside the case")
    import subprocess
    import tempfile
    from mcdonald import integrity
    from mcdonald.clip import Clip
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        v = td / "drawn.mp4"
        _gs_drawn_video(v, frames=150, bframes=3)
        plain = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "frame=key_frame,pict_type,pkt_size", "-of", "csv=p=0", str(v)],
                               capture_output=True, encoding="utf-8").stdout
        f1 = integrity.frame_list(v)
        f2 = integrity.frame_list(str(v))
        got = f1.result()
        check(got == plain and plain.count("\n") == 150 and "B" in plain,
              "the list read on threads, the decoder's inverse transform and loop filter skipped, is the plain list byte for byte",
              f"{got.count(chr(10))} frames")
        check(f2 is f1, "asked again, it is the one reading: a batch's objects of one video share it")
        ct = integrity.container_report(Clip(v, td / "frames", 1, 10))
        types = [ln.split(",") for ln in plain.split()]
        check(ct["keyframes"] == [i + 1 for i, t in enumerate(types) if t[0] == "1"][:40] and set(ct["mean_bytes"]) == {"I", "P", "B"},
              "the container report reads its key frames and sizes from it", f"key frames {ct['keyframes'][:5]}")
        _gs_drawn_video(v, frames=60, seed=2, bframes=0)
        again = integrity.frame_list(v)
        check(again is not f1 and again.result().count("\n") == 60, "another file at the same path is read again")


def test_gop_is_read_once_a_process_on_threads():
    """2026-11-18 (gpu-speed): `clip.gop`, the first frames' picture types, is decoded on the CPUs this process may use
    and kept for the process (`flicker` asks it for every object of a video): the same answer as one thread gives, and
    each caller has its own copy to keep."""
    print("\nclip: the GOP read once a process")
    import subprocess
    import tempfile
    from mcdonald import clip as cm
    with tempfile.TemporaryDirectory() as td:
        v = Path(td) / "drawn.mp4"
        _gs_drawn_video(v, frames=120, bframes=2)
        one = subprocess.run(["ffprobe", "-v", "error", "-skip_loop_filter", "all", "-skip_idct", "all", "-select_streams", "v:0",
                              "-read_intervals", "%+#600", "-show_frames", "-show_entries", "frame=pict_type", "-of", "csv=p=0", str(v)],
                             capture_output=True, encoding="utf-8").stdout
        types = "".join(ln[0] for ln in one.splitlines() if ln[:1] in ("I", "P", "B") and ln[1:2] in ("", ","))
        calls = []
        real = subprocess.run
        try:
            subprocess.run = lambda cmd, *a, **k: (calls.append(cmd[0]), real(cmd, *a, **k))[1]
            g1 = cm.gop(v, 30.0)
            g1["lines_hz"].append(-1.0)
            g2 = cm.gop(v, 30.0)
        finally:
            subprocess.run = real
        check(g2["types"] == types[:60] and g2["frames_read"] == len(types) == 120 and calls.count("ffprobe") == 1,
              "the types are one thread's, and the video is read once", f"{calls.count('ffprobe')} readings, {g2['types'][:16]}")
        check(-1.0 not in g2["lines_hz"], "a caller's changes to its answer are its own")


def test_the_high_pass_in_a_box_is_the_whole_frames():
    """2026-11-18 (gpu-speed): `integrity.t_pattern` high-passes each frame only in a box about the object
    (`_high_passed`), not the whole frame: SciPy's filter sums each pixel's own taps in their order whatever the array
    is, and a box that meets the picture's edge is cut there, so every pixel of the box is the whole frame's to the
    last bit -- in the middle, at every edge and in the corners."""
    print("\nintegrity: the high pass in a box")
    from scipy import ndimage
    from mcdonald import integrity
    rng = np.random.default_rng(20261118)

    class Frames:
        H, W = 300, 420

        def __init__(self):
            self.g = {n: (rng.normal(128, 40, (self.H, self.W))).astype(np.float32) for n in range(3)}

        def grey(self, n):
            return self.g[n]
    c = Frames()
    whole = {n: g - ndimage.gaussian_filter(g, integrity.HIGH_PASS_SIGMA) for n, g in c.g.items()}
    places = [(210, 150, 80), (5, 5, 30), (414, 295, 30), (100, 3, 90), (3, 200, 120), (419, 0, 40), (200, 150, 400), (60, 250, 64)]
    apart, n_px = [], 0
    for k, (x, y, reach) in enumerate(places):
        n = k % 3
        g, hp, top, left = integrity._high_passed(c, n, x, y, reach)
        sl = (slice(top, top + hp.shape[0]), slice(left, left + hp.shape[1]))
        n_px += hp.size
        want = (slice(max(0, y - reach), min(c.H, y + reach + 1)), slice(max(0, x - reach), min(c.W, x + reach + 1)))
        if not (np.array_equal(hp, whole[n][sl]) and np.array_equal(g, c.g[n][sl]) and sl == want):
            apart.append((x, y, reach))
    check(not apart, f"every pixel of every box is the whole frame's to the last bit ({len(places)} boxes, {n_px} pixels)", str(apart))


def _gs2_beating_video(path, n_fr=170, W=480, H=320, seed=7, beat=0.3, hz=10.0):
    """A drawn H.264 video of one bright point crossing a smooth sky, its brightness beating `beat` of itself at `hz`, coded
    with B frames as a sensor's clip is: for the encoding control's dots, which need a real video to repeat the coding of.
    Returns the point's track."""
    import subprocess
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W]
    pos = {n: (120.0 + 0.6 * n, 140.0 + 0.25 * n) for n in range(1, n_fr + 1)}
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-framerate",
           "30000/1001", "-i", "-", "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-g", "60", "-bf", "3",
           "-b_strategy", "0", "-x264-params", "b-adapt=0:scenecut=0", "-b:v", "1500k", str(path)]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    base = 70 + 6 * np.sin(xx / 37.0) * np.cos(yy / 53.0)
    for n in range(1, n_fr + 1):
        x, y = pos[n]
        a = 110 * (1 + beat * np.sin(2 * np.pi * hz * (n - 1) * 1001 / 30000))
        img = base + rng.normal(0, 2.0, (H, W)) + a * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 1.3 ** 2))
        pr.stdin.write(np.clip(np.round(img), 0, 255).astype(np.uint8).tobytes())
    pr.stdin.close()
    pr.wait()
    return pos


def test_the_encoding_dots_begun_ahead_are_the_dots_made_in_line():
    """2026-11-18 (gpu-speed2, method section 79): the encoding control's dots (`planted.dots`, libx264 on one thread,
    7-10 s of a bird object under the paper's rule) are begun in a thread of their own where the flicker stage will ask
    for them: at the case's start (`flicker.ahead`) or at the stage's, beside its curves (`planted.begin`). The stage
    takes them only where it asks with exactly the arguments they were begun with (`planted.taken`): the same dots to the
    last digit as made in line, and the same line said, where it was said. Asked with anything else -- another
    aperture, a position moved by a hair, another opening of the clip -- it makes its own in line, as before. Dots nobody
    will read are ended (`planted.drop`). And the stage itself, under the paper's rule, says and finds the same whether
    the dots were made in line, begun beside its curves, or begun before it."""
    print("\nflicker: the encoding control's dots begun ahead")
    import json
    import tempfile
    import threading
    from mcdonald import flicker, planted, forensics as vf
    if not planted.has_x264():
        print("  SKIP  this ffmpeg has no libx264")
        return
    ran = []
    real_dots = planted.dots

    def dots(*a, **k):                                     # which thread made each set of dots
        ran.append(threading.current_thread().name)
        return real_dots(*a, **k)
    with tempfile.TemporaryDirectory(prefix="mcdonald-gs2-") as td:
        td = Path(td)
        video = td / "drawn.mp4"
        pos = _gs2_beating_video(video)
        clip = vf.Clip(video, td / "frames", 1, 170)
        ap = flicker.fixed("4,7,10")
        said0, said1 = [], []
        D0 = planted.dots(clip, pos, dark=False, ap=ap, say=said0.append)
        planted.dots = dots
        try:
            planted.begin(clip, pos, dark=False, ap=ap)
            other = vf.Clip(video, td / "frames", 1, 170)
            moved = dict(pos)
            moved[90] = (moved[90][0] + 1e-9, moved[90][1])
            check(planted.taken(clip, pos, dark=False, ap=flicker.fixed("4,7,11")) is None
                  and planted.taken(clip, moved, dark=False, ap=ap) is None and planted.taken(other, pos, dark=False, ap=ap) is None
                  and planted.taken(clip, pos, dark=True, ap=ap) is None,
                  "asked with another ring, a position moved by 1e-9 px, another opening of the clip or the other polarity, "
                  "nothing begun is given")
            b = planted.taken(clip, pos, dark=False, ap=ap)
            D1 = b.take(said1.append) if b is not None else {}
            check(b is not None and ran == ["mcdonald-planted"] and planted.taken(clip, pos, dark=False, ap=ap) is None,
                  "asked with the arguments they were begun with, the dots made in their own thread are given, once", str(ran))
            check(json.dumps(D1, sort_keys=True) == json.dumps(D0, sort_keys=True) and said1 == said0 and len(said0) == 1,
                  "they are the dots made in line to the last digit, and what was said is said when they are taken",
                  f"{len(D1.get('before', []))} dots; said {said1}")
            planted.begin(clip, pos, dark=False, ap=ap)
            begun = planted._begun[0]
            planted.drop(clip)
            gone = begun.done.result(timeout=60)
            check(begun.cancel.is_set() and not planted._begun and planted.taken(clip, pos, dark=False, ap=ap) is None
                  and (gone.get("skipped") or "").startswith("cancelled"),
                  "dropped, the begun dots are ended before they are done and are never given", str(gone.get("skipped")))
            # the stage itself: in line, begun beside its curves, begun before it
            got = {}
            for how in ("in line", "beside", "ahead"):
                ran.clear()
                said = []
                real_begin = planted.begin
                if how == "in line":
                    planted.begin = lambda *a, **k: None
                try:
                    c = vf.Clip(video, td / "frames", 1, 170)
                    if how == "ahead":
                        flicker.ahead(c, pos, dark=False, aperture="4,7,10", rule="paper")
                    f = flicker.measure(c, {"object": pos}, say=said.append, aperture="4,7,10", rule="paper")
                finally:
                    planted.begin = real_begin
                got[how] = (json.dumps(f.fields, sort_keys=True, default=str), said, list(ran), f.fields.get("encoding"))
            line, beside, ahead = got["in line"], got["beside"], got["ahead"]
            check(line[3] is not None and line[2] == ["MainThread"] and beside[2] == ["mcdonald-planted"]
                  and ahead[2] == ["mcdonald-planted"],
                  "under the paper's rule the stage asks for the control; made in line, or once in a thread of their own "
                  "whether begun beside the curves or before the stage", f"{line[2]} / {beside[2]} / {ahead[2]}")
            check(line[0] == beside[0] == ahead[0] and line[1] == beside[1] == ahead[1],
                  "and the stage finds and says the same, field for field and line for line, all three ways",
                  f"{len(line[1])} lines said")
            try:
                bad = flicker.ahead(clip, pos, aperture="four", rule="paper")
            except Exception as e:                          # an aperture the stage cannot read is the stage's to report
                bad = e
            check(bad is False and not planted._begun and flicker.ahead(clip, pos, aperture="4,7,10", rule="stage") is False,
                  "nothing is begun for an aperture that cannot be read (the stage says so, as ever) or under the stage's "
                  "own rule, and the case is not stopped by it", repr(bad))
        finally:
            planted.dots = real_dots
            planted.drop()


def test_a_stopped_run_ends_its_frame_list():
    """2026-11-18 (gpu-speed2, method section 80): the frame list (`integrity.frame_list`, the whole video decoded by
    ffprobe, begun as a case starts) asks the run's `stop` while it reads. Stopped, ffprobe is ended at once rather than
    left to decode to the video's end, the reading says it was stopped, and it is forgotten, so that the next run to
    ask reads the whole list again -- the plain list, as ever. One still reading as the process exits is ended then,
    and what it had read is not taken for the list."""
    print("\nintegrity: a stopped run ends its frame list")
    import subprocess
    import tempfile
    import threading
    import time
    from mcdonald import integrity
    from mcdonald.progress import Stopped
    with tempfile.TemporaryDirectory() as td:
        v = Path(td) / "long.mp4"
        _gs_drawn_video(v, frames=1500, size="640x360", seed=3, bframes=2)
        plain = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "frame=key_frame,pict_type,pkt_size", "-of", "csv=p=0", str(v)], capture_output=True, encoding="utf-8").stdout
        poll, integrity.LISTING_POLL = integrity.LISTING_POLL, 0.01
        try:
            t0 = time.time()
            f = integrity.frame_list(v, stop=lambda: True)
            try:
                f.result(timeout=60)
                stopped = False
            except Stopped:
                stopped = True
            took = time.time() - t0
            check(stopped and not integrity._listing, "stopped, the reading ends at once and says so; no ffprobe is left running",
                  f"{took:.2f} s")
            again = integrity.frame_list(v, stop=lambda: False)
            check(again is not f and again.result(timeout=120) == plain and plain.count("\n") == 1500,
                  "asked again, the list is read anew, the whole plain list")
            # as the process exits: ended, and what it had read is not the list
            got = {}
            th = threading.Thread(target=lambda: got.update(out=integrity._listed(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=key_frame,pict_type,pkt_size",
                 "-of", "csv=p=0", str(v)])))
            th.start()
            while th.is_alive() and not integrity._listing:
                time.sleep(0.001)
            integrity._end_listing()
            th.join(60)
            check("out" in got and got["out"] is None and not integrity._listing,
                  "ended as the process exits, the reading gives nothing rather than the part it had read",
                  str(None if got.get("out") is None else len(got["out"])))
        finally:
            integrity.LISTING_POLL = poll


def test_each_candidate_read_beside_the_tether_pass_is_as_before():
    """2026-11-18 (gpu-speed2, method section 79): `tether.examine` looks at every candidate at its own offset on every
    frame (a DoG of its window, against the frame's noise). That is one frame's work alone, and it is done now in the
    thread that read the frame (`tether._seen_at`), the counts and places summed in the frames' order by the pass: held
    here to the loop it replaced, copied as it was, on drawn frames with spots of both signs, windows cut by the
    frame's edge and by masks, and a frame with no noise -- the same counts, the same hits, the same places, and the
    frame itself left untouched (it is shared with the pass)."""
    print("\ntether: each candidate read beside the pass")
    from mcdonald import tether
    rng = np.random.default_rng(20261119)
    H, W = 220, 300
    w = int(4 * tether.SIGMA_OUT)
    cands = [dict(dx_px=dx, dy_px=dy, sign=s) for dx, dy, s in
             ((30.0, 0.0, "bright"), (-40.0, 25.0, "dark"), (0.0, 60.0, "bright"), (-100.0, -70.0, "dark"),
              (90.0, -20.0, "bright"), (5.4, -33.6, "dark"), (130.2, 0.4, "bright"))]

    def old(g, bad, noise, ox, oy, seen, hits, where):        # tether.examine's loop before 2026-11-18, as it was
        for k, c in enumerate(cands):
            if noise > 0:
                x, y = int(round(ox + c["dx_px"])), int(round(oy + c["dy_px"]))
                if w <= x < W - w and w <= y < H - w:
                    sub = g[y - w:y + w + 1, x - w:x + w + 1].copy()
                    sub[bad[y - w:y + w + 1, x - w:x + w + 1]] = np.nan
                    if np.isfinite(sub).sum() > 0.8 * sub.size:
                        d = tether._dog(sub)
                        core = d[w - 2:w + 3, w - 2:w + 3]
                        v = core.min() if c["sign"] == "dark" else core.max()
                        seen[k] += 1
                        hit = (abs(v) / noise >= tether.FRAME_Z) and ((v < 0) == (c["sign"] == "dark"))
                        hits[k] += hit
                        if hit:
                            dd = np.where(np.isfinite(d), d, 0.0)
                            iy, ix = np.unravel_index(int(np.argmin(dd) if c["sign"] == "dark" else np.argmax(dd)), dd.shape)
                            where[k].append((ix - w, iy - w))
    yy, xx = np.mgrid[0:H, 0:W]
    a = (np.zeros(len(cands)), np.zeros(len(cands)), [[] for _ in cands])
    b = (np.zeros(len(cands)), np.zeros(len(cands)), [[] for _ in cands])
    touched = 0
    for f in range(60):
        ox, oy = rng.uniform(10, W - 10), rng.uniform(10, H - 10)
        g = rng.normal(100, 6, (H, W))
        for c in cands:                                     # a spot at most offsets, of the candidate's sign, often faint
            if rng.random() < 0.7:
                s = (1 if c["sign"] == "bright" else -1) * rng.uniform(5, 60)
                g += s * np.exp(-((xx - ox - c["dx_px"] - rng.normal(0, 1.5)) ** 2 + (yy - oy - c["dy_px"] - rng.normal(0, 1.5)) ** 2) / 4.0)
        bad = np.zeros((H, W), bool)
        for _ in range(rng.integers(0, 4)):                 # masks: blocks of every size, some covering a window
            y0, x0 = rng.integers(0, H), rng.integers(0, W)
            bad[y0:y0 + rng.integers(5, 60), x0:x0 + rng.integers(5, 60)] = True
        noise = (0.0, 3.0, 6.0, 12.0)[f % 4]
        before = g.copy()
        old(g, bad, noise, ox, oy, *a)
        for k, hit, at in tether._seen_at(g, bad, noise, ox, oy, cands, w, W, H):
            b[0][k] += 1
            b[1][k] += hit
            if at is not None:
                b[2][k].append(at)
        touched += not np.array_equal(g, before)
    check(np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]) and a[2] == b[2] and touched == 0
          and a[0].sum() > 100 and 0 < a[1].sum() < a[0].sum(),
          "every candidate's count, hits and places on 60 drawn frames are the old loop's, and no frame is changed",
          f"seen {a[0].astype(int).tolist()} / {b[0].astype(int).tolist()}, hits {a[1].astype(int).tolist()} / {b[1].astype(int).tolist()}")


def test_the_glyphs_tried_cut_their_templates_from_the_first_frames_gradients():
    """2026-11-18 (gpu-speed2, method section 79): `symbology.glyphs_to_try` makes every frame's gradients once, and cuts
    each glyph's template from the first frame's (`make_glyph_template(..., grad=)`), where it made the whole first
    frame's gradients again for each glyph it tried (24 times on PR113). Held to the old way on a drawn overlay whose
    glyphs turn about the boresight from frame to frame: the same glyphs, radii, angles and frames solved."""
    print("\nsymbology: the glyphs' templates from the first frame's gradients")
    from mcdonald import symbology
    rng = np.random.default_rng(20261120)
    H, W, bore = 360, 480, (240.0, 180.0)
    yy, xx = np.mgrid[0:H, 0:W]
    shape = np.zeros((11, 9))
    shape[:, 1:3] = 1
    shape[8:11, 1:8] = 1                                    # an "L", a glyph with corners
    sky = 60 + 20 * np.sin(xx / 41.0) * np.cos(yy / 29.0)

    class Drawn:
        def __init__(self):
            self.W, self.H, self.g = W, H, {}
            for n in range(1, 13):
                g = sky + rng.normal(0, 2.0, (H, W))
                for r, th0 in ((95.0, 20.0), (120.0, 140.0), (70.0, 250.0)):
                    th = np.radians(th0 + 1.5 * n)            # each glyph turns 1.5 deg a frame at its own radius
                    cx, cy = bore[0] + r * np.sin(th), bore[1] - r * np.cos(th)
                    x0, y0 = int(round(cx)) - 4, int(round(cy)) - 5
                    g[y0:y0 + 11, x0:x0 + 9] += 140 * shape
                self.g[n] = g

        def grey(self, n):
            return self.g[n]
    clip = Drawn()
    frames = list(range(1, 13))
    new = symbology.glyphs_to_try(clip, frames, bore, procs=2)
    real = symbology.make_glyph_template
    symbology.make_glyph_template = lambda grey, box, grad=None: real(grey, box)    # the whole frame's gradients each time
    try:
        old = symbology.glyphs_to_try(clip, frames, bore, procs=2)
    finally:
        symbology.make_glyph_template = real
    check(new == old and len(new) >= 2, "the glyphs found, their radii, angles and frames solved are the old way's",
          f"{len(new)} glyphs: " + "; ".join(f"r {g['r_px']} th {g['theta_deg']} solved {g['solved']}" for g in new))


def _slow_job(x):
    import time
    time.sleep(0.02 + 0.015 * ((7 * x) % 5))                # 0.02-0.08 s: the jobs finish out of order
    return x, time.time()


def test_zzzz_find_s_lists_as_it_goes_ask_only_of_the_peaks_listed():
    """The window's Find (`propose.search` with `show`) makes its list as it goes. Until 2026-11-19, on the CPUs' pool, it
    asked what the frame says of every peak -- background all round, the thing it belongs to -- as each frame was
    searched, where `find` asks only of the peaks its things are made of (method section 73). Now every list asks so,
    each of the peaks no list before it asked, on the pool while the pool still searches: the frames are given out a run
    or two a worker ahead (`progress.fed`), so what a list asks is not queued behind every frame still to search. Every
    list the same to the bit as the lists asked of every peak (ASK_LATER False), in this process and on a pool, and the
    list at Stop too (method section 93). Named to sort last, so that `--part K/N` deals no other test elsewhere; it
    draws nothing from the module's RNG."""
    print("\npropose: the window's lists ask only of the peaks a thing is made of, the same lists to the bit")
    from mcdonald import progress as pg
    from mcdonald import propose
    pool = pg.pool_of(2)
    try:
        out, other = [], None
        for x in pg.fed(pool, _slow_job, range(24)):
            out.append(x)
            if len(out) == 4:                                 # asked of the pool while it works through the list
                other = pool.apply_async(_slow_job, (99,))
        _, at = other.get(timeout=60)
        last = max(t for _, t in out)
        check([x for x, _ in out] == list(range(24)) and at < last - 0.2,
              "a pool fed a run or two ahead gives every result in order, and begins what else it is asked within a run "
              "or two, not after the whole list", f"the other job done {last - at:.2f} s before the list's last")
        heard, ended = [], False
        try:
            for _ in pg.fed(pool, _slow_job, range(24), progress=lambda *a: heard.append(a), stop=lambda: len(heard) > 5):
                pass
        except pg.Stopped:
            ended = True
        try:
            after = pool.apply_async(_slow_job, (7,)).get(timeout=60)[0]
        except ValueError:                                    # "Pool not running"
            after = None
        check(ended and after == 7, "stopped, it gives no more out and leaves the pool running, for what is asked of it next")
    finally:
        pool.terminate()
        pool.join()
    clip = Crawler(n1=100)
    masks = vf.static_masks(clip)
    used, real = [], propose.fed

    def lists(procs, eager=False, stop_at=None, show=True):
        """Every list a search with a list after every block yields (`show` True; 1e9: only the last, each block before
        it asking ahead): (frames looked at, every field of every row). With `stop_at`, Stop is pressed as that many
        frames have come back."""
        heard, got, keep = [], [], propose.ASK_LATER
        enough = None if stop_at is None else (lambda: sum(a[0] == "Motion search" for a in heard) > stop_at)
        propose.ASK_LATER = not eager
        try:
            for d, _, props in propose.search(clip, masks, procs=procs, block=30, show=show, enough=enough,
                                              progress=lambda *a: heard.append(a)):
                got.append((d, [_fields(p) for p in props]))
        except pg.Stopped:
            pass
        finally:
            propose.ASK_LATER = keep
        return got
    propose.fed = lambda *a, **kw: (used.append(1), real(*a, **kw))[1]
    on_card, propose.ON_CARD = propose.ON_CARD, False        # the CPUs' pool, where a card is in use too
    try:
        every = lists(0, eager=True)
        here, pooled_ = lists(0), lists(2)
        fed_once = bool(used)
        once = [_fields(p) for p in propose.find(clip, masks, procs=2, block=30)]
        fed_find = len(used) > 1
        stops = lists(0, eager=True, stop_at=45), lists(2, stop_at=45)
        made, real_things = [], propose.things
        propose.things = lambda raw: (made.append(1), real_things(raw))[1]
        rare, rare_stop = lists(2, show=1e9), lists(2, stop_at=45, show=1e9)
    finally:
        propose.fed, propose.ON_CARD = real, on_card
        propose.things = real_things
    check(len(every) >= 4 and every[-1][1] and here == every and pooled_ == every,
          "every list made as it goes is the list asked of every peak as its frame was searched, to the bit, in this "
          "process and on a pool", f"lists at {[d for d, _ in every]} frames, {len(every[-1][1])} rows at the last")
    check(once == every[-1][1], "and the last is `find`'s list, to the bit")
    check(fed_once and not fed_find, "on a pool, a list made as it goes has the frames given out a run or two ahead; a "
          "list made once, every frame at once")
    check([d for d, _ in stops[0]] == [30, 44] and stops[1] == stops[0],
          "the list at Stop, of every frame looked at, is the one asked of every peak too",
          f"lists at {[d for d, _ in stops[1]]} frames")
    check(rare == every[-1:] and rare_stop == stops[0][-1:] and len(made) >= 4 + 2,
          "with a list only at the end (or at Stop), each block before it asks ahead on the pool what the next list "
          "would ask, and the list is the same to the bit", f"things made {len(made)} times over two searches")



class HeldLens:
    """clip D drawn (one of seven phone clips sent to the maintainer, 2026-11-20; IDEAS AM14): a dark lens-shaped
    object with soft edges, 60 by 16 px where its shading is half gone, that a phone in a moving car holds near the
    middle of an overcast sky. The sky's texture moves with it, so nothing moves against the background; the camera
    zooms in slowly (1.5 times over the clip); bright bars (lamp poles) sweep across in front of it, and a bright wall
    rises over it, hides it on frames 61-73 and falls away. `truth(n)` is the drawn shape's centre, `zoom(n)` its scale,
    `covered(n)` the share of its outline behind something. Module level: pools take it by pickle. Its own generator:
    the module's is left as the other tests drew it."""
    W, H, n0, n1, fps = 320, 240, 1, 90, 30.0
    A, B, DEPTH, ZOOM = 30.0, 8.0, 60.0, 1.5
    BARS, BAR_V, BAR_W = (16, 44), 36.0, 10
    WALL = (58, 76)

    def __init__(self, n1=90, seed=1120):
        from scipy import ndimage
        self.n1, self._seed = n1, seed
        rng = np.random.default_rng(seed)
        self._sky = ndimage.gaussian_filter(rng.normal(0, 1, (720, 960)), 9.0) * 260 + 150
        self._yx = np.mgrid[0:self.H, 0:self.W].astype(float)

    def zoom(self, n):
        return self.ZOOM ** ((n - 1) / 89.0)

    def truth(self, n):
        return 160.0 + 7.0 * np.sin(0.21 * n) + 0.25 * n, 118.0 + 5.0 * np.cos(0.17 * n)

    def wall_top(self, n):
        a, b = self.WALL
        return self.H if not a <= n <= b else max(40.0, self.H - 50.0 * (n - a), self.H - 50.0 * (b - n))

    def _front(self, n):
        yy, xx = self._yx
        m = yy >= self.wall_top(n)
        for f in self.BARS:
            x = -20 + self.BAR_V * (n - f)
            m |= (xx >= x) & (xx < x + self.BAR_W)
        return m

    def covered(self, n, grow=1.0):
        """The share of the object's outline (its drawn ellipse, grown `grow` times) behind a pole or the wall."""
        yy, xx = self._yx
        (cx, cy), z = self.truth(n), self.zoom(n) * grow
        inside = ((xx - cx) / (self.A * z)) ** 2 + ((yy - cy) / (self.B * z)) ** 2 <= 1
        return float((self._front(n) & inside).sum() / inside.sum())

    def grey(self, n):
        from scipy import ndimage
        yy, xx = self._yx
        (cx, cy), z = self.truth(n), self.zoom(n)
        u, v = (xx - cx) / z, (yy - cy) / z
        g = ndimage.map_coordinates(self._sky, [v + 360, u + 480], order=1, mode="reflect")
        r = np.sqrt((u / self.A) ** 2 + (v / self.B) ** 2)
        g = g - self.DEPTH / (1.0 + np.exp((r - 1.0) / 0.12)) * (1.0 + 0.3 * np.clip(v / self.B, -1, 1))
        g = np.where(yy >= self.wall_top(n), 205.0, g)
        for f in self.BARS:
            x = -20 + self.BAR_V * (n - f)
            g = np.where((xx >= x) & (xx < x + self.BAR_W), 235.0, g)
        g = g + np.random.default_rng(self._seed * 1000 + n).normal(0, 2.0, g.shape)
        return g.astype(np.float32)

    def rgb(self, n):
        return np.repeat(self.grey(n)[..., None], 3, axis=2)

    def write(self, td, n1=None):
        """The clip as a lossless video in `td`, and a Clip of it: for what needs frames on disk."""
        import subprocess
        from PIL import Image
        src = Path(td) / "src-lens"
        src.mkdir()
        for k in range(1, (n1 or self.n1) + 1):
            Image.fromarray(np.clip(self.grey(k), 0, 255).astype(np.uint8)).save(src / f"f{k:05d}.png")
        video = Path(td) / "lens.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30", "-i", str(src / "f%05d.png"), "-c:v", "ffv1", "-pix_fmt", "gray",
                        str(video)], check=True)
        return video, clipmod.Clip(video, Path(td) / "frames-lens")


def _lens_marks(clip):
    """Three marks as a person would click them: on the object's dark body, a few pixels off its centre."""
    t = clip.truth
    return {10: (t(10)[0] + 3, t(10)[1] - 1), 40: (t(40)[0] - 4, t(40)[1] + 2), 85: (t(85)[0] + 2, t(85)[1] + 1)}


def test_an_object_the_camera_holds_is_followed_by_its_own_picture():
    """clip D (2026-11-20; IDEAS AM14, S2 begun; method section 108): a lens-shaped object the phone keeps in the middle
    of the sky while poles and a wall pass in front, the sky moving with it and the camera zooming. The spot link has no
    spot to hold, and nothing moves against the background. `follow="template"` follows the object's own picture: the
    track within a quarter of the object's height of the drawn shape, frame by frame, its box growing with the zoom; the
    frames where something hides it are lost, not wandered off to something else; and it is taken up again after the
    wall. The ordinary link is as it was, and never says "template"."""
    print("\nautolink: an object the camera holds, followed by its own picture")
    from mcdonald import autolink
    clip = HeldLens()
    masks = vf.static_masks(clip)
    marks = _lens_marks(clip)
    steps = list(autolink.link_from_marks(clip, marks, masks=masks, procs=0, follow="template"))
    L = steps[-1]
    check(L.done and L.follow == "template" and "template" in [s.stage for s in steps] and set(L.source.values()) == {"template"},
          "followed by its own picture: every frame's source says template, none disputed", L.say[:160])
    t = clip.truth
    err = {n: float(np.hypot(L.track[n][0] - t(n)[0], L.track[n][1] - t(n)[1])) for n in L.track}
    h = {n: L.boxes[n][1] for n in L.track}
    check(all(err[n] <= 0.25 * h[n] for n in L.track),
          "on every frame it holds, within a quarter of the object's height of the drawn shape's centre (the outline "
          "where it is half as dark as at its darkest is not centred on the shape: its lower half is drawn darker)",
          f"worst {max(err.values()):.2f} px, the object {min(h.values()):.0f}-{max(h.values()):.0f} px tall")
    off = np.array([[(L.track[n][0] - t(n)[0]) / clip.zoom(n), (L.track[n][1] - t(n)[1]) / clip.zoom(n)] for n in L.track])
    spread = off.max(0) - off.min(0)
    check(float(spread.max()) <= 1.0, "and that offset is the object's own: steady on the object as it grows, to a pixel",
          f"spread {spread[0]:.2f}, {spread[1]:.2f} px (in the first frame's pixels)")
    hidden = [n for n in range(1, 91) if clip.covered(n) >= 0.15]
    wall = list(range(61, 74))
    check(set(wall) <= set(hidden) and not any(n in L.track for n in hidden),
          "every frame where a pole or the wall hides a sixth of it or more is lost, none taken up as somewhere else",
          f"hidden {hidden}; linked of those {[n for n in hidden if n in L.track]}")
    lost = sorted(set(range(1, 91)) - set(L.track))
    check(all(clip.covered(n, grow=1.5) > 0 for n in lost) and len(L.track) >= 70,
          "and nothing else is: every other frame it lost has a pole on the sky right by it", f"{len(L.track)} of 90 linked; lost {lost}")
    check(all(n in L.track for n in range(74, 91)) and L.lost_at is None,
          "taken up again after the wall falls away, as well as before, and followed to the clip's end",
          f"after the wall {[n for n in range(74, 91) if n in L.track][:3]}...")
    w0, z0 = L.boxes[10][0], clip.zoom(10)
    grow = {n: abs(L.boxes[n][0] / w0 / (clip.zoom(n) / z0) - 1) for n in L.track}
    clear = [n for n in L.track if clip.covered(n, grow=1.6) == 0]
    near = [n for n in L.track if n not in clear]
    check(max(grow[n] for n in clear) <= 0.03 and max(grow.values()) <= 0.08,
          "its box grows with the zoom: to 3 % where nothing is near it, and to 8 % where a pole or the wall's edge comes "
          "into the sky round it (the template's own margin)",
          f"worst {100 * max(grow[n] for n in clear):.1f} % clear, {100 * max((grow[n] for n in near), default=0):.1f} % on {near}")
    T = L.template
    check(T["null_windows"] > 0 and 0 < T["floor"] < T["level"] and L.floor == T["floor"],
          "a frame is held only over the floor, the best the template does on the background beside the object, and that is "
          "below how well it matches the object", f"floor {T['floor']:.3f} from {T['null_windows']} windows; the object {T['level']:.3f}")
    check(all(v is not None and v <= 6.0 for v in L.residuals.values()) and max(L.arrivals.values()) <= 1.5,
          "each mark is a seed, and the pass from one mark reaches the next",
          f"marks {', '.join(f'{d:.1f}' for d in L.residuals.values())} px from the track; arrivals {max(L.arrivals.values()):.2f} px")
    check(set(T["tied"]) == {40, 85} and all(k >= 10 for k in T["tied"].values()),
          "each later mark's centre and box are put in the first mark's terms, from the frames the passes on either side of "
          "it share", f"{T['tied']}")
    check(L.concerns() == [L.concerns()[0]] and "have no link" in L.concerns()[0],
          "its only concern is the frames it lost; a mark anywhere on the object's box is on it", "; ".join(L.concerns()))
    A = list(autolink.link_from_marks(clip, marks, masks=masks, procs=0, follow="auto", sizes=()))[-1]
    check(A.follow == "template" and A.track == L.track,
          "with follow='auto' it is tried where the spot and the motion links decline, and gives the same track",
          f"{len(A.track)} frames")
    D = list(autolink.link_from_marks(clip, marks, masks=masks, procs=0))[-1]
    check(D.follow is None and "template" not in set(D.source.values()) and "own picture" not in D.say,
          "the ordinary link is as it was, and does not follow its picture", D.say[:120])
    try:
        list(autolink.link_from_marks(clip, marks, masks=masks, procs=0, follow="picture"))
        refused = False
    except ValueError:
        refused = True
    check(refused, "a way of following that does not exist is refused")
    sky = list(autolink.link_from_marks(clip, {10: (40.0, 40.0), 40: (40.0, 40.0)}, masks=masks, procs=0, follow="template"))[-1]
    check(not sky.track and "stands out of the sky" in sky.say and "Nothing was linked" in sky.say,
          "marks on the sky itself: nothing stands out there, so nothing is linked, and it says why", sky.say[:160])


def test_a_template_track_says_its_box_to_the_sheet():
    """The template link's track file carries each frame's box (w_px, h_px), its scale and its score, and says in its head
    how it was followed; `detector_of` reads its size and shade back, and the track sheet draws the box, with an inset of
    the square round it and the contrast measured inside the box, not in a circle 9 px across."""
    print("\nautolink: a template track's box, in its file and on the track sheet")
    import shutil
    from mcdonald import autolink, tracksheet
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        lens = HeldLens()
        video, clip = lens.write(td, n1=30)
        L = list(autolink.link_from_marks(clip, {10: lens.truth(10), 25: lens.truth(25)}, procs=0, follow="template"))[-1]
        path, strip = autolink.save_track(clip, L, f"{td}/lens")
        head = [ln for ln in open(path, encoding="utf-8") if ln.startswith("#")]
        boxes = autolink.boxes_of(path)
        trk = vf.read_track(path)
        check(any("followed by its own picture" in ln for ln in head) and trk == {n: (round(x, 2), round(y, 2)) for n, (x, y) in L.track.items()}
              and boxes is not None and set(boxes) == set(L.track) and Path(strip).exists(),
              "the file says how it was followed and gives the box on every frame it holds; the other commands read its "
              "positions as any track's", f"{len(trk)} frames, box {boxes.get(10) if boxes else None} on frame 10")
        check(autolink.detector_of(path) == (L.size, True) and autolink.boxes_of(f"{td}/nothing.csv") is None,
              "its size and shade are read back from it as a spot link's are", f"{autolink.detector_of(path)}")
        f = tracksheet.sheet(clip, [trk], f"{td}/lens", dark=True, boxes=boxes, say=lambda *_: None, procs=2, cols=10)
        plain = tracksheet.sheet(clip, [trk], f"{td}/plain", dark=True, say=lambda *_: None, procs=2, cols=10)
        from PIL import Image
        im = np.asarray(Image.open(f.files[0]).convert("RGB")).astype(int)
        tw, s = 384, 384 / clip.W
        th = int(round(tw * clip.H / clip.W))
        n = 10
        (x, y), (w, h) = L.track[n], boxes[n]
        X0, Y0 = ((n - 1) % 10) * tw, 150 + ((n - 1) // 10) * th
        edge = im[int(Y0 + y * s) - 2:int(Y0 + y * s) + 3, int(X0 + (x - w / 2) * s) - 2:int(X0 + (x - w / 2) * s) + 3]
        green = (edge[..., 1] > 170) & (edge[..., 0] < 150) & (edge[..., 2] < 150)
        check(bool(green.any()), "the sheet draws the box, at the object's edge", f"frame {n}: box {w:.0f} by {h:.0f} px")
        c, c0 = f.fields["contrast_dn"]["median"], plain.fields["contrast_dn"]["median"]
        check(c > 25 and not [k for k in f.fields["weak_frames"] if lens.covered(k) == 0],
              "its contrast is the object's against the sky round its box: no frame where it is in plain view is weak",
              f"median {c:.0f} DN (a circle's: {c0:.0f})")


def main(argv=None):
    """Every check, or with `--part K/N` every Nth test function from the Kth (round-robin over their sorted names), so
    that N jobs side by side run each one once and their PASS counts add up to one whole run's. Added 2026-11-10 for
    Cannon, where this suite run whole is the longest of all (no suite runs faster on more than 4 CPUs)."""
    argv = sys.argv[1:] if argv is None else argv
    k, n = 1, 1
    if "--part" in argv:
        k, n = (int(x) for x in argv[argv.index("--part") + 1].split("/"))
        if not 1 <= k <= n:
            sys.exit(f"--part K/N needs 1 <= K <= N, not {k}/{n}")
    print("mcDonald UAP Toolkit — measurement self-check" + (f", part {k} of {n}" if n > 1 else ""))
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
