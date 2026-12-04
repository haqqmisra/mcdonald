"""Did the object drift with the wind?  Three main tests, a fourth on other evidence, and a tentative verdict.

A balloon, a cloud of debris or a bit of film moves with the air: its speed through the air is nearly nothing, whatever
its speed over the ground. A drone, an aircraft or a bird moves through the air at an airspeed set by what keeps it up.
A single camera rarely shows either speed directly, but several things it can show bear on the difference, and this
stage puts each one as a test with a stated outcome -- `passes` (consistent with drifting), `fails` (not drifting), or
`cannot say` -- and never more than the evidence holds. Every question is put so that a drifting body answers yes.

The three main tests need only what a sensor's display shows (its ranges, or the aircraft's own position and its line
of sight) and the object's brightness, so they can run on any video whose display is intact:

    T1 height    Does it hold its height, or rise as a balloon does?  From the ranges on the display: the slant range S
                 and its horizontal part G give the height difference sqrt(S^2 - G^2). A floater holds its height, a
                 sounding balloon rises at about 5 m/s (both wind-borne); vertical speeds beyond a balloon's fail.
    T2 winds     Does its motion relative to the aircraft fit the winds? An aircraft flies through the air along its
                 heading, so for a body drifting with the wind the relative motion's part across that heading is the
                 difference between the winds at the two heights, whatever the airspeed; its part along the heading
                 then gives the airspeed the aircraft would need. Needs the ranges, the north pointer's bearings, the
                 aircraft's heading and archived model winds. Passes where the nearest hour and place given leaves
                 the sideways motion within the fit's errors and a model's own error on such a difference, fails
                 where even that one leaves it a flier's 10 m/s beyond. A drone adds its own airspeed, and the
                 airspeeds that would need are reported for each speed asked. From the ranges it is not a strong
                 test (a slow flier passes nearly as often as a drifter); from lines of sight it is.
    T3 beat      Is its brightness free of a beat at a wingbeat's or a rotor's rate? Read from `mcdonald flicker`: a
                 beat of its own that holds across the video (the whole track beats, or it comes back in stretches
                 apart, flicker's headline rule) fails; a beat in one stretch of many is not counted, since a flame or
                 chance can make one, and the test passes on the whole stretch; no beat passes, with the smallest beat
                 the clip could have shown. A pass here is never a strong test (the verdict needs T2 from lines of
                 sight, or T4a).

Where the display shows the aircraft's own position and its line of sight's ground point rather than ranges to the
object, T1 and T2 run from the aircraft's own track instead (`--platform`, `--los`).
Where cameras standing on the ground saw it from places apart, T1 and T2 run from their lines of sight, each with its
own time and camera and no video (`--rays`, `--cameras`; `mcdonald.sightlines`).

The fourth test weighs evidence that only some videos hold -- something the object sheds, cloud at its depth, a strike
-- and runs whichever of its parts the inputs allow. It fails when a part fails, passes when a part passes and none
fails, and cannot say otherwise:

    T4 other     Does other evidence in the video, where there is any, agree with drift? Its parts:
    T4a tracer   Does the object move with something that moves with the air at its own depth? Light pieces it sheds
                 stop in the air within about a second, so a body flying at airspeed V leaves them behind, and across a
                 line of sight depressed by delta at least V sin(delta) of that shows. Measured in the object's own
                 length L on the screen, the pieces' speed against it bounds its airspeed in its own lengths per second,
                 with no field of view, range or wind. Fixed-wing drones cruise at two to tens of their wingspans per
                 second and birds at four or more; a bound under two passes. Cloud is a tracer only where it is shown
                 at the object's depth (cloud passing in front of it); even then it places the object only within the
                 layer, so a relative motion through it cannot be told from a depth offset, and that says so.
    T4b remains  If it was struck, do its remains sink steadily? Any powered drone carries dense parts that fall with
                 gravity's acceleration once it breaks up; on the screen a fall accelerates at g cos(delta)/L_true in
                 lengths per second squared. The remains' acceleration is read two ways: by a quadratic in time with
                 a moving-block bootstrap error, and from the track's own speed band (its wander fitted as a
                 covariance, `kinematics.speed_band`), whose wander can outlast the bootstrap's blocks. The band's
                 bound on a steady change of speed it could have missed (95 %, either way) sets the reach: a falling
                 wreck of every body smaller than g cos(delta) over that bound is excluded (over a + 3 sigma where
                 the band gives no bound). Passes at 10 m or more, since every drone and every bird is smaller.

Until 2026-10-28 the tracer and the remains were T1 and T2, and the height, the winds and the beat T3, T4 and T5. They
were put last because few videos show a strike or anything shed, while the other three run on any intact display
(Jacob).

The verdict is `consistent with wind-borne drift (tentative)` when a strong test (T2 from lines of sight, or T4a with
a tracer at the object's own depth) passes and none fails; `not drifting` when any test fails; otherwise `cannot say`.
T2 from the ranges is no strong test since 2026-11-17: its pass is said and does not carry the verdict. A beat decides
only when it holds across the video: a rotorcraft hovering in calm air has no airspeed, so only its rotor's steady beat
tells it from a drifter, while a lantern's flame, or chance over many windows, can make one stretch beat. Each test runs
only on the inputs it needs and says what it lacks otherwise.

What it cannot do: name the object. A drifting object can be a balloon, a bag, a cloud of chaff or a leaf; T1 narrows
the class, nothing here identifies it. Nor are its tests stronger than their inputs: the ranges, the bearings and
the heading come from the display, read by `readout`, `symbology` or by eye, and the stage checks only that they hang
together (the straight-line fit's residuals).
"""
import csv
import json
import math
from pathlib import Path

import numpy as np

from .progress import to_stderr
from .report import Found, emit, inputs_of, said_to_stderr

G = 9.81
KN = 0.514444
NM = 1852.0
FLY_MIN = 2.0           # lengths/s: the slowest a powered fixed-wing flier cruises for its size (the largest drones
                        # make about two to three wingspans a second); birds fly at four or more
BIRD_MIN = 4.0
ASCENT = 5.0            # m/s, a sounding balloon's climb
VERTICAL_MAX = 8.0      # m/s: faster than any balloon rises or sinks
WRECK_MIN_M = 10.0      # T4b passes when it excludes a falling wreck of every body up to this size: every drone and every
                        # bird is smaller (20 m until 2026-11-02, when the band's honest bound put the Yemen remains at 17 m)
WRECK_FAIL_M = 20.0     # T4b fails when the remains accelerate down at half of this size's free fall or more (the old pass
                        # size, kept apart so that the fail rule does not move with the pass threshold)
T_LAYER = 280.0         # K: the mean temperature of a missing pressure level's layer, for its height
BLOCK, NBOOT = 15, 2000
PASS, FAIL, CANNOT = "passes", "fails", "cannot say"
STRONG = ("T2", "T4a")  # the tests that bear on the airspeed itself: T2 only where it came from lines of sight (`source`;
#                         from the ranges it passes a body flying 5-10 m/s nearly as often as a drifter: method section
#                         68, 2026-11-17), T4a only with a tracer at its depth (`strong`)


# ---- reading ---------------------------------------------------------------------------
def read_rows(path):
    """The rows of a CSV, `#` lines skipped, as dicts."""
    with open(path, newline="", encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    return list(csv.DictReader(lines))


def read_track(path):
    from .forensics import read_track as rt
    return rt(path)


def read_series(path, value=("value_m", "value", "m"), err=("frame_err",), default_err=1.0):
    """frame, value[, error] rows -> arrays (frame, value, error); the error column is the first of `err` present."""
    rows = read_rows(path)
    vk = next(k for k in value if k in rows[0])
    ek = next((k for k in err if k in rows[0]), None)
    f = np.array([float(r["frame"]) for r in rows])
    v = np.array([float(r[vk]) for r in rows])
    e = np.array([float(r[ek]) if ek and r.get(ek) not in (None, "") else default_err for r in rows])
    return f, v, e


def _blocks(n, rng, block=BLOCK):
    block = max(2, min(block, n // 4))
    idx = np.concatenate([np.arange(s, s + block) for s in rng.integers(0, n - block + 1, n // block + 1)])
    return idx[:n]


def boot_fit(t, v, deg, fn, rng, nboot=NBOOT):
    """fn(polyfit) and its moving-block bootstrap error over the residuals (correlated wander counted)."""
    c = np.polyfit(t, v, deg)
    res = v - np.polyval(c, t)
    out = [fn(np.polyfit(t, np.polyval(c, t) + res[_blocks(len(v), rng)], deg)) for _ in range(nboot)]
    return float(fn(c)), float(np.std(out))


# ---- T4a and T4b, other evidence: the pieces and the remains -----------------------------------
def _band(track, fps):
    """The track's speed band (`kinematics.speed_band`: a line, a Matérn-3/2 wander and a nugget fitted by REML), or
    None under its minimum points. It draws no random numbers of its own from the stage's generator, so the bootstrap's
    draws beside it are unchanged."""
    from .kinematics import speed_band
    got = speed_band(track, fps)
    return got[0] if got else None


def relative(remains, piece, fps, rng):
    """The piece's velocity against the remains, px/s, from a straight line in time to their difference (a moving-block
    bootstrap error), and the difference track's average speed from its own speed band (`_band`; None where the track
    has no band)."""
    common = sorted(set(remains) & set(piece))
    if len(common) < 10:
        return None
    t = (np.array(common, float) - common[0]) / fps
    dx = np.array([piece[n][0] - remains[n][0] for n in common])
    dy = np.array([piece[n][1] - remains[n][1] for n in common])
    vx, ex = boot_fit(t, dx, 1, lambda c: c[0], rng)
    vy, ey = boot_fit(t, dy, 1, lambda c: c[0], rng)
    sp = math.hypot(vx, vy)
    b = _band({int(n): (float(x), float(y)) for n, x, y in zip(common, dx, dy)}, fps)
    return dict(frames=[int(common[0]), int(common[-1])], vx_px_s=vx, vy_px_s=vy, speed_px_s=sp,
                speed_err_px_s=math.hypot(vx * ex, vy * ey) / sp if sp > 0 else math.hypot(ex, ey),
                band_speed_px_s=b["v_mean_px_per_s"] if b else None,
                band_speed_err_px_s=b["v_mean_err_px_per_s"] if b else None)


def fall(track, fps, rng):
    """Screen-down rate (px/s) and acceleration (px/s^2) of a track, with moving-block bootstrap errors (BLOCK frames
    a block); and the acceleration again from the track's own speed band (`_band`), whose fitted wander can outlast the
    bootstrap's blocks -- the band's error is then the honest one (on the Yemen remains the wander's range is 0.55-0.75 s
    against 0.5-s blocks, and the band's error 2.4 times the bootstrap's). The band's fields, None where the track has
    no band: `band_accel_px_s2`, the change of the screen-down velocity over the stretch divided by its span (+y down),
    and `band_accel_err_px_s2` its sigma; `band_accel_max_px_s2`, the largest steady change of speed along the track the
    band could have missed (95 %, either sign; `kinematics.change_bound`), None where the band saw the change;
    `band_range_s` and `band_nugget_px`, the wander's range and the nugget, each the larger of the two coordinates';
    `band_light`, the backtest's light."""
    fr = np.array(sorted(track), float)
    t = (fr - fr[0]) / fps
    y = np.array([track[int(n)][1] for n in fr])
    v, ve = boot_fit(t, y, 1, lambda c: c[0], rng)
    a, ae = boot_fit(t, y, 2, lambda c: 2 * c[0], rng)
    out = dict(frames=[int(fr[0]), int(fr[-1])], rate_px_s=v, rate_err=ve, accel_px_s2=a, accel_err=ae)
    b = _band(track, fps)
    span = float(b["t1"] - b["t0"]) if b else 0.0
    if not b or span <= 0:
        return dict(out, band_accel_px_s2=None, band_accel_err_px_s2=None, band_accel_max_px_s2=None, band_range_s=None,
                    band_nugget_px=None, band_light=None)
    cb = b.get("change_bound")
    return dict(out, band_accel_px_s2=float(b["dv_xy"][1]) / span, band_accel_err_px_s2=float(b["dv_err_xy"][1]) / span,
                band_accel_max_px_s2=float(cb["dv_max_px_per_s"]) / span if cb else None,
                band_range_s=float(max(b["range_s"])), band_nugget_px=float(max(b["nugget_px"])),
                band_light=(b.get("backtest") or {}).get("light"))


def test_tracer(L, rels, delta_deg, depth="same", comotion=None):
    """T4a, other evidence: a tracer. `L` = (the object's length on the screen, the smallest it appears) in px; `rels`
    the pieces' speeds against the remains (`relative`); or `comotion`, the envelope of `mcdonald comotion` (motion
    against the cloud field in D/s)."""
    out = dict(test="T4a", question="does it move with something that moves with the air at its own depth?")
    if comotion is not None:
        r = comotion.get("results", comotion)
        legs = r.get("legs") or ([r["whole"]] if r.get("whole") else [])
        rates = [lg["rel_D_per_s"] for lg in legs if lg]
        out.update(tracer="cloud", tracer_depth=depth, rel_D_per_s=[round(x, 2) for x in rates],
                   comotion_verdict=r.get("verdict"))
        if not rates:
            return dict(out, outcome=CANNOT, reading="no relative motion against the cloud was measured")
        if depth != "same" and depth != "layer":
            return dict(out, outcome=CANNOT, reading="nothing shows the cloud at the object's depth (no cloud passes in "
                                                     "front of it), so the cloud is not a tracer of its air")
        if r.get("verdict") == "CARRIED":
            return dict(out, outcome=PASS, reading="it moves with the cloud around it, within its own width")
        return dict(out, outcome=CANNOT, reading=(
            f"it moves through the cloud at {min(rates):.1f}-{max(rates):.1f} of its own diameters per second; the cloud "
            "passing in front places it only within the layer, and a depth offset inside it, wind shear or vertical "
            "motion can give that much without any airspeed"))
    rels = [r for r in rels if r]
    if not rels:
        return dict(out, outcome=CANNOT, reading="no pieces tracked with the remains")
    Lj, Ls = L
    s_hi = max(r["speed_px_s"] for r in rels) / Ls          # in the smallest length: the rate kindest to a flier
    s_lo = max(r["speed_px_s"] for r in rels) / Lj
    out.update(tracer="pieces it shed", tracer_depth="same", pieces=len(rels),
               pieces_L_per_s=[round(r["speed_px_s"] / Lj, 2) for r in rels],
               pieces_band_L_per_s=[round(r["band_speed_px_s"] / Lj, 2) if r.get("band_speed_px_s") is not None else None
                                    for r in rels],                # the same from each difference track's own band
               fastest_L_per_s=[round(s_lo, 2), round(s_hi, 2)])
    if delta_deg is None:
        # What shows across the line of sight is the least its airspeed can be, whatever the depression: flight along
        # the line of sight only adds to it. So pieces that leave at a flier's rate fail with no depression given
        # (until 2026-11-13 the missing depression was asked for first, and such pieces could not say: IDEAS.md DR5)
        if s_lo >= FLY_MIN:
            return dict(out, outcome=FAIL, reading=(
                f"the pieces leave it at {s_lo:.2f} lengths per second or more: it flies through the air (at any "
                "depression of the line of sight, which is not known: flight along it could only add to that)"))
        return dict(out, outcome=CANNOT, reading="the depression of the line of sight is not known, so flight along it "
                                                 "could hide an airspeed")
    sd = math.sin(math.radians(delta_deg))
    bound = s_hi / sd
    out.update(depression_deg=delta_deg, airspeed_bound_L_per_s=round(bound, 2),
               a_flier_at_2_needs_L_per_s=round(FLY_MIN * sd, 2), a_bird_needs_L_per_s=round(BIRD_MIN * sd, 2))
    if bound < FLY_MIN:
        return dict(out, outcome=PASS, reading=(
            f"the pieces move away from the remains at no more than {s_hi:.2f} of the object's lengths per second, so it "
            f"moved through the air at less than {bound:.2f} of its own lengths per second: slower than any powered "
            f"flier or bird cruises for its size ({FLY_MIN:g} or more)"))
    if s_lo >= FLY_MIN:
        return dict(out, outcome=FAIL, reading=f"the pieces leave it at {s_lo:.2f} lengths per second or more: it flies "
                                               "through the air")
    return dict(out, outcome=CANNOT, reading=f"its airspeed is bounded only at {bound:.2f} lengths per second, within "
                                             "a slow flier's")


def test_wreck(accel_L, accel_err_L, delta_deg, min_m=WRECK_MIN_M, band=None, fail_m=WRECK_FAIL_M):
    """T4b, other evidence: the remains. `accel_L`, `accel_err_L`: the remains' screen-down acceleration in the object's
    length per second squared by a quadratic in time, with its bootstrap error. `band`: the same from the track's own
    speed band (`fall`), dict(accel_L, accel_err_L, accel_max_L) in L/s^2 -- the band's change of the screen-down velocity
    over the stretch divided by its span, its sigma, and the largest steady change of speed the band could have missed
    (95 %, either sign; None where the band saw the change) -- or None. On the screen a body of true length L_true falls
    at g cos(delta) / L_true, so the reach, the size under which a falling wreck of every body is excluded, is g cos(delta)
    over the band's bound where it gives one (`reach_by` "the band's 95 % bound on a steady change of speed"; the band's
    wander can outlast the bootstrap's blocks, and the bootstrap's error is then too small -- 2.4 times on the Yemen
    remains), else over a + 3 sigma (`reach_by` "a + 3 sigma"). Passes when the reach is `min_m` (WRECK_MIN_M, 10 m) or
    more: every drone and every bird is smaller. Fails when the quadratic's a - 3 sigma is at or above half the free
    fall of a `fail_m` (WRECK_FAIL_M, 20 m) body, a constant of its own so that it does not move with the pass
    threshold; cannot say between. Until 2026-11-02 the pass needed 20 m and the reach was a + 3 sigma alone, which put
    the Yemen remains at 75 m where the band's bound puts them at 16.5 ("about 17 m"). The fail rule is tried first
    (until then the pass was), so that a measured acceleration down is never read as a steady sink: with the pass at
    10 m a 20-m body's fall, measured to 0.05 L/s^2, reaches 14 m and would otherwise pass."""
    out = dict(test="T4b", question="if it was struck, do its remains sink steadily?")
    if accel_L is None:
        return dict(out, outcome=CANNOT, reading="no remains tracked after a strike")
    if delta_deg is None:
        return dict(out, outcome=CANNOT, reading="the depression is not known: a fall straight along the line of sight "
                                                 "would not show")
    gc = G * math.cos(math.radians(delta_deg))
    up = accel_L + 3 * accel_err_L
    b = band or {}
    a_max = b.get("accel_max_L")
    if a_max is not None and a_max > 0:
        excluded_m, by = gc / a_max, "the band's 95 % bound on a steady change of speed"
    else:
        excluded_m, by = (gc / up if up > 0 else float("inf")), "a + 3 sigma"
    out.update(accel_L_per_s2=round(accel_L, 3), accel_err=round(accel_err_L, 3),
               band_accel_L_per_s2=round(b["accel_L"], 3) if b.get("accel_L") is not None else None,
               band_accel_err=round(b["accel_err_L"], 3) if b.get("accel_err_L") is not None else None,
               band_accel_max_L_per_s2=round(a_max, 3) if a_max is not None else None, reach_by=by,
               free_fall_L_per_s2={f"{m:g} m": round(gc / m, 2) for m in (1, 5, 20)},
               excludes_wrecks_under_m=round(excluded_m, 0) if math.isfinite(excluded_m) else None)
    fit = f"their acceleration is {accel_L:+.2f} +- {accel_err_L:.2f} lengths/s^2 by a quadratic in time"
    if b.get("accel_L") is not None:
        fit += f", and {b['accel_L']:+.2f} +- {b['accel_err_L']:.2f} with the track's own wander fitted (a band)"
        if a_max is not None:
            fit += f", which would have shown a steady change of more than {a_max:.2f} lengths/s^2 either way (95 %)"
    reach = f"about {excluded_m:.0f} m" if math.isfinite(excluded_m) else "any size"
    if accel_L - 3 * accel_err_L >= 0.5 * gc / fail_m:          # tried first: a measured fall is never a steady sink
        return dict(out, outcome=FAIL, reading=f"the remains accelerate down at {accel_L:.2f} lengths/s^2, as a heavy "
                                               "body falls")
    if excluded_m >= min_m:
        return dict(out, outcome=PASS, reading=(
            f"the remains sink at a steady rate: {fit}: no falling wreck of any body smaller than {reach}"))
    return dict(out, outcome=CANNOT, reading=f"it excludes a falling wreck only below {excluded_m:.0f} m ({fit})")


def test_other(parts):
    """T4, other evidence: what only some videos hold, its parts the tracer (T4a) and the remains of a strike (T4b). It
    fails when a part fails, passes when a part passes and none fails, and cannot say otherwise. Whether it bears on the
    airspeed (a strong test for the verdict) is its tracer part's to say."""
    out = dict(test="T4", question="does other evidence in the video, where there is any, agree with drift?",
               parts=list(parts))
    ids = lambda ps: " and ".join(p["test"] for p in ps)                          # noqa: E731
    fails = [p for p in parts if p["outcome"] == FAIL]
    if fails:
        return dict(out, outcome=FAIL, reading=f"{ids(fails)} fail{'s' if len(fails) == 1 else ''}")
    passes = [p for p in parts if p["outcome"] == PASS]
    if passes:
        return dict(out, outcome=PASS, reading=f"{ids(passes)} pass{'es' if len(passes) == 1 else ''}, none fails")
    told = "; ".join(f"{p['test']}: {p['reading']}" for p in parts)
    return dict(out, outcome=CANNOT, reading=f"no part decided ({told})")


# ---- T1 and T2: the ranges ------------------------------------------------------------------
def _line(t, y, e):
    A = np.vstack([t, np.ones_like(t)]).T
    W = np.diag(1.0 / e ** 2)
    cov = np.linalg.inv(A.T @ W @ A)
    c = cov @ A.T @ W @ y
    r = y - A @ c
    dof = max(1, len(y) - 2)
    chi2 = float(r @ W @ r) / dof
    return float(c[0]), float(np.sqrt(cov[0, 0] * max(1.0, chi2))), chi2, float(np.sqrt(np.mean(r ** 2)))


def height_steps(slant, horiz, fps):
    """The height difference sqrt(S^2 - G^2) at each horizontal-range reading, S interpolated between its own readings
    by a quadratic in time; `slant`/`horiz` = (frames, metres, frame errors)."""
    fs, S, es = slant
    fg, Gm, eg = horiz
    cS = np.polyfit(fs, S, 2)
    rms = float(np.sqrt(np.mean((S - np.polyval(cS, fs)) ** 2)))
    Sg = np.polyval(cS, fg)
    dh = np.sqrt(np.maximum(Sg ** 2 - Gm ** 2, 0))
    # its error: the horizontal reading's timing (+- its frame error) carried through the slant range's change
    lo = np.sqrt(np.maximum(np.polyval(cS, fg - eg) ** 2 - Gm ** 2, 0))
    hi = np.sqrt(np.maximum(np.polyval(cS, fg + eg) ** 2 - Gm ** 2, 0))
    e = np.maximum(np.abs(lo - hi) / 2, 1.0)
    return fg, dh, e, Sg, rms


def between_said(climb, err):
    """T1's reading between its two thresholds (IDEAS.md TB4; 2026-11-28, a candidate of the maintainer's C6): the fitted
    climb is faster than VERTICAL_MAX, and within two errors of it. T1 fails only "by two errors", so there it passed,
    with the words "no faster than a balloon" (from the lines of sight) or "as a sounding balloon does" (from the
    ranges), which the fit itself contradicts. Measured on known objects (scratch drift/NOTES.md): every one of the 18
    bodies that fell there is an aircraft whose triangulated climb is faster than a balloon's (7 of the drift paper's 80
    aircraft, fitted at 8.0-12.4 m/s, their truth 10.1-13.8; 11 of the standing test's 70, at 8.3-12.1, truth 8.3-14.9),
    and no cloud (119 and 58), mismatched pair or other object is there. So T1 cannot say there: neither a
    balloon's climb nor a faster one is excluded."""
    return (f"it climbs or sinks at {climb:+.1f} +- {err:.1f} m/s: faster than a balloon rises or sinks "
            f"({VERTICAL_MAX:g} m/s), but not by two errors, so this test cannot say")


def test_vertical(slant, horiz, own=None, fps=30.0):
    """T1. `own` = (frames, metres) of the aircraft's own height (sea readings), optional."""
    out = dict(test="T1", question="does it hold its height, or rise as a balloon does?")
    if slant is None or horiz is None or len(horiz[0]) < 3 or len(slant[0]) < 3:
        return dict(out, outcome=CANNOT, reading="no ranges on the display (three or more of each are needed)"), None
    fg, dh, e, Sg, rms = height_steps(slant, horiz, fps)
    t = (fg - fg[0]) / fps
    s_dh, e_dh, chi_dh, rms_dh = _line(t, dh, e)
    own_s, own_e = 0.0, 0.0
    if own is not None and len(own[0]) >= 3:
        to = (own[0] - own[0][0]) / fps
        own_s, own_e, _, _ = _line(to, own[1], own[2])
    climb = own_s - s_dh
    err = math.hypot(own_e, e_dh)
    delta = math.degrees(math.asin(min(1.0, dh[-1] / Sg[-1])))
    out.update(height_below_m=round(float(dh.mean()), 1), height_rms_m=round(rms_dh, 1), span_s=round(float(t[-1]), 1),
               climb_m_s=round(climb, 2), climb_err_m_s=round(err, 2), depression_deg=round(delta, 2),
               aircraft_climb_m_s=round(own_s, 2) if own is not None else None,
               steps=[[int(f), round(float(h), 1), round(float(x), 1)] for f, h, x in zip(fg, dh, e)])
    if abs(climb) - 2 * err > VERTICAL_MAX:
        return dict(out, outcome=FAIL, reading=f"it climbs or dives at {climb:+.1f} +- {err:.1f} m/s, faster than a "
                                               "balloon"), delta
    if abs(climb) <= 2 * err + 1.0:
        excl = (ASCENT - climb) / err if err > 0 else float("inf")
        return dict(out, outcome=PASS, reading=(
            f"it holds its height: {climb:+.1f} +- {err:.1f} m/s, the height difference steady to {rms_dh:.1f} m rms "
            f"over {t[-1]:.1f} s; a sounding balloon's {ASCENT:g} m/s climb is {excl:.0f} errors away")), delta
    if abs(climb) > VERTICAL_MAX:                       # between the two thresholds (IDEAS.md TB4; C6, a candidate)
        return dict(out, outcome=CANNOT, reading=between_said(climb, err)), delta
    return dict(out, outcome=PASS, reading=f"it climbs at {climb:+.1f} +- {err:.1f} m/s, as a sounding balloon does"), delta


def fit_line(slant, horiz, bearings, fps, rng, t0=None, resamples=300):
    """A straight line in space, r(t) = r0 + v t (east, north, up; the object relative to the aircraft), fitted to the
    slant ranges (|r|), the horizontal ranges (|r_h|) and the bearings (degrees true), each timed to the frame. Errors
    from the fit's covariance scaled by its reduced chi-square, checked by a bootstrap over the readings (`resamples`
    of them: the speed's and the direction's spread, which T2 does not read; `fliers.plant_line` fits its planted
    readings with none, since 2026-12-04, and their speed_err_m_s and toward_err_deg are then None)."""
    from scipy.optimize import least_squares
    fs, S, es = slant
    fg, Gm, eg = horiz
    fb, B, eb = bearings
    t0 = fs[0] if t0 is None else t0
    rate_s = abs(np.polyfit(fs / fps, S, 1)[0])
    rate_g = abs(np.polyfit(fg / fps, Gm, 1)[0])
    Sd = [((f - t0) / fps, s, max(e, 1.0) / fps * max(rate_s, 1.0)) for f, s, e in zip(fs, S, es)]
    Gd = [((f - t0) / fps, g, max(e, 1.0) / fps * max(rate_g, 1.0)) for f, g, e in zip(fg, Gm, eg)]
    Bd = [((f - t0) / fps, b, max(e, 0.02)) for f, b, e in zip(fb, B, eb)]

    def resid(p, Sd, Gd, Bd):
        x0, y0, z0, vx, vy, vz = p
        o = []
        for t, v, e in Sd:
            o.append((math.sqrt((x0 + vx * t) ** 2 + (y0 + vy * t) ** 2 + (z0 + vz * t) ** 2) - v) / e)
        for t, v, e in Gd:
            o.append((math.hypot(x0 + vx * t, y0 + vy * t) - v) / e)
        for t, v, e in Bd:
            b = math.degrees(math.atan2(x0 + vx * t, y0 + vy * t)) % 360
            o.append(((b - v + 180) % 360 - 180) / e)
        return np.array(o)

    b0 = math.radians(Bd[0][1])
    g0, dh0 = Gd[0][1], math.sqrt(max(Sd[0][1] ** 2 - Gd[0][1] ** 2, 1.0))
    p0 = [g0 * math.sin(b0), g0 * math.cos(b0), -dh0, 0.0, 0.0, 0.0]
    xs = [1000, 1000, 1000, 10, 10, 1]
    fit = least_squares(resid, p0, args=(Sd, Gd, Bd), x_scale=xs)
    dof = len(fit.fun) - 6
    chi2 = float(np.sum(fit.fun ** 2))
    cov = np.linalg.inv(fit.jac.T @ fit.jac) * max(1.0, chi2 / dof)
    err = np.sqrt(np.diag(cov))
    boots = []
    for _ in range(resamples):
        pick = lambda L: [L[i] for i in rng.integers(0, len(L), len(L))]
        try:
            boots.append(least_squares(resid, fit.x, args=(pick(Sd), pick(Gd), pick(Bd)), x_scale=xs).x)
        except Exception:
            pass
    boots = np.array(boots)
    p = fit.x
    sp = math.hypot(p[3], p[4])
    return dict(t0_frame=float(t0), r0_m=p[:3].tolist(), v_m_s=p[3:].tolist(), v_err_m_s=err[3:].tolist(),
                speed_m_s=sp, toward_deg=math.degrees(math.atan2(p[3], p[4])) % 360,
                speed_err_m_s=float(max(np.hypot(boots[:, 3], boots[:, 4]).std(), 0.0)) if len(boots) else None,
                toward_err_deg=float(np.degrees(np.arctan2(boots[:, 3], boots[:, 4])).std()) if len(boots) else None,
                chi2_dof=chi2 / dof,
                range_rms_m=float(np.sqrt(np.mean(np.concatenate([fit.fun[:len(Sd)] * [s[2] for s in Sd],
                                                                  fit.fun[len(Sd):len(Sd) + len(Gd)] * [g[2] for g in Gd]]) ** 2))))


def _uv(speed_kn, from_deg):
    s = np.asarray(speed_kn, float) * KN
    a = np.radians(np.asarray(from_deg, float))
    return np.stack([-s * np.sin(a), -s * np.cos(a)], -1)


def hourly_levels(d):
    """Each hour of an Open-Meteo archive file as (time, heights above the sea, winds east/north in m/s), lowest first.
    Pressure levels (hourly wind_speed_<P>hPa in kn, wind_direction_<P>hPa) stand at geopotential_height_<P>hPa where
    given; a level without a height is placed from the nearest level that has one by the hypsometric equation for a
    layer at T_LAYER. Height levels (wind_speed_<N>m: N metres above the model's ground, as the archive gives 10 and
    100 m for years without pressure levels) stand at the file's `elevation` plus N. A level whose wind is missing that
    hour is left out."""
    h = d["hourly"]
    plev = sorted({int(k.split("_")[-1][:-3]) for k in h if k.startswith("wind_speed_") and k.endswith("hPa")})
    hlev = sorted({int(k[11:-1]) for k in h if k.startswith("wind_speed_") and k.endswith("m") and k[11:-1].isdigit()})
    z = {}
    for lv in plev:
        k = f"geopotential_height_{lv}hPa"
        if k in h and all(x is not None for x in h[k]):
            z[lv] = np.asarray(h[k], float)
    for lv in plev:
        if lv not in z and z:
            ref = min(z, key=lambda q: abs(q - lv))
            z[lv] = z[ref] - 287.05 * T_LAYER / 9.80665 * math.log(lv / ref)
    plev = [lv for lv in plev if lv in z]
    ground = float(d.get("elevation") or 0.0)
    out = []
    for i, t in enumerate(h["time"]):
        zs, us = [], []
        for lv in plev:
            s, a = h[f"wind_speed_{lv}hPa"][i], h[f"wind_direction_{lv}hPa"][i]
            if s is not None and a is not None:
                zs.append(z[lv][i])
                us.append(_uv(s, a))
        for lv in hlev:
            s, a = h[f"wind_speed_{lv}m"][i], h.get(f"wind_direction_{lv}m", [None] * (i + 1))[i]
            if s is not None and a is not None:
                zs.append(ground + lv)
                us.append(_uv(s, a))
        if zs:
            order = np.argsort(zs)
            out.append((t, np.asarray(zs, float)[order], np.asarray(us, float)[order]))
    return out


def _at(zs, us, m):
    return np.array([np.interp(m, zs, us[:, 0]), np.interp(m, zs, us[:, 1])])


def wind_samples(paths, obj_m, air_m):
    """Hourly winds at the object's and the aircraft's heights from Open-Meteo archive files (`hourly_levels`),
    interpolated in height between the levels and held beyond them."""
    out = []
    for p in paths:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        for t, zs, us in hourly_levels(d):
            out.append(dict(file=Path(p).stem, time=t, w_obj=_at(zs, us, obj_m), w_air=_at(zs, us, air_m)))
    return out


WIND_DIFF_ERR = 4.8     # m/s: what T2 from the ranges allows a model for missing the DIFFERENCE between the winds at two
#                         heights, across a heading: the size its error stays under nine times in ten. Measured on
#                         radiosondes (method section 68; `tools/wind_model_igra.py`; the rows `difference_set` and
#                         `difference_held` of tests/golden/wind_model_soundings.csv): the Yemen clip's heights (3,695
#                         and 7,488 m above the sea), the model read with the Yemen files' levels at the hour before the
#                         sounding; 4.84 m/s on the even-numbered stations (3,341 soundings), and on the odd-numbered
#                         90.2 % of errors lie under 4.8. One constant at every separation and for every set of levels,
#                         a judgement: with every level read the 90th percentile runs 4.4-5.5 m/s from 1 to 6 km of
#                         separation (6.0 at 2 km with the Yemen files' three levels), and under a kilometre it is
#                         smaller (3.4 at 0.5 km), so for an object near the aircraft's own height the allowance is
#                         wider than measured: that can pass more and fail fewer, and never fails a drifter


def _side(kn):
    return f"{abs(kn):.0f} kn to the {'right' if kn >= 0 else 'left'}"


def _sides(lo, hi):
    """A range of sideways speeds (kn, to the right of the heading) in words."""
    if lo >= 0 or hi <= 0:
        a, b = sorted((abs(lo), abs(hi)))
        span = f"{a:.0f}" if f"{a:.0f}" == f"{b:.0f}" else f"{a:.0f}-{b:.0f}"
        return f"{span} kn to the {'right' if lo >= 0 else 'left'}"
    return f"between {_side(lo)} and {_side(hi)}"


def test_wind(line, heading_deg, winds, speeds=(10.0, 25.0, 50.0), air_min_kn=None, air_max_kn=None):
    """T2 from the ranges. `line` from fit_line; `winds` from wind_samples, one for each hour of each model file given
    (the winds at the object's height and at the aircraft's).

    An aircraft flies through the air along its heading. So for a body drifting with the wind, the part of the measured
    relative motion that lies across the heading, s, is the difference d between the winds at the two heights, whatever
    the airspeed; s - d is what the body would have to fly across the heading itself (its shortfall); and the part
    along the heading gives the airspeed the aircraft would need. The rule (since 2026-11-17: the maintainer's choice
    of the rule drafted and scored in method section 68):
    - passes where the nearest sample's shortfall, the least |s - d_i| over the hours and cells given, is within two
      errors of the fit across the heading plus WIND_DIFF_ERR, and the airspeed a drifter needs of the aircraft lies
      in the range given (`air_min_kn`, `air_max_kn`) at every sample;
    - fails where even the nearest sample leaves it FLIER_MIN (10 m/s) or more beyond that;
    - cannot say between, and where the shortfall is within the tolerance but the airspeed is not in the range.
    The fit's error across the heading is its east and north errors (`v_err_m_s`) projected on that direction and
    added in quadrature (their correlation is not kept by `fit_line`); a line without them is taken as exact.

    Until then the rule read a side and no size: it passed where every sample's difference lay on the measured
    motion's side of the heading with the airspeed in range, had no term for the model's error, and never failed.
    Given three cells and 24 hours, as the Yemen run was, it passed a true drifter 27 times in 100 and a body flying
    50 m/s through the air 12 (15.1 million drawn cases with radiosondes as the truth). `same_side` is still recorded.

    What the rule as built does, scored on stations WIND_DIFF_ERR was not set on (the odd-numbered;
    tests/golden/wind_model_t2_ranges.csv, held by test_drift): with three cells and 24 hours a drifter passes 96.8
    times in 100 and fails 3 times in 48,288 (it cannot say for the rest, nearly all for the airspeed's range); bodies
    flying 5, 10, 25 and 50 m/s through the air in eight directions pass 94.8, 82.9, 29.8 and 13.8 times in 100 and fail
    0.0, 0.0, 22.7 and 72.2. With one cell and three hours: 98.5; 89.4, 50.6, 21.0 and 14.9; 0.0, 0.2, 56.2 and 75.0.
    (The draft's own scores were 96.9; 95, 84, 30, 14; 22, 72: it took the fit's error across the Yemen clip's heading,
    0.76 m/s, for every case, where the rule takes each case's own, 0.33-0.90 m/s.)
    So it is NOT a strong test, and the verdict does not count its pass (`verdict`): a body flying 5 or 10 m/s passes
    nearly as often as a drifter, and one flying along the heading shows nothing across it at any speed. What it adds
    is a stated rate for a drifter and a fail for a fast body crossing the heading."""
    out = dict(test="T2", question="does its motion relative to the aircraft fit the winds?")
    if line is None:
        return dict(out, outcome=CANNOT, reading="no ranges and bearings to fit the relative motion")
    out["source"] = "ranges"                                    # the route: T2 is a strong test only from lines of sight
    hd = math.radians(heading_deg)
    h_hat = np.array([math.sin(hd), math.cos(hd)])
    p_hat = np.array([-math.cos(hd), math.sin(hd)])           # left of the heading
    v = np.array(line["v_m_s"][:2])
    v_left = float(v @ p_hat)
    out.update(relative_m_s=round(line["speed_m_s"], 2), relative_toward_deg=round(line["toward_deg"], 1),
               heading_deg=heading_deg, sideways_right_kn=round(-v_left / KN, 1), range_rms_m=round(line["range_rms_m"], 1))
    if not winds:
        return dict(out, outcome=CANNOT, reading="no archived winds given")
    dw_left = np.array([float((s["w_obj"] - s["w_air"]) @ p_hat) for s in winds])
    A = np.array([s["w_obj"] - s["w_air"] - v for s in winds])
    air = A @ h_hat / KN
    slip = A @ p_hat / KN
    out.update(wind_difference_right_kn=[round(float(-dw_left.max() / KN), 1), round(float(-dw_left.min() / KN), 1)],
               airspeed_kn=[round(float(air.min()), 1), round(float(air.max()), 1)],
               shortfall_kn=[round(float(np.abs(slip).min()), 1), round(float(np.abs(slip).max()), 1)],
               samples=len(winds),
               needs_kn=[[round(float(a), 1), round(float(s), 1)] for a, s in zip(air, slip)])   # along, left of the heading
    phi = np.radians(np.arange(0.0, 360.0, 0.1))
    ring = np.stack([np.sin(phi), np.cos(phi)], 1)
    drones = {}
    for V in speeds:
        hi, lo = [], []
        for a in A:
            P = V * ring + a[None, :]
            c = P @ p_hat
            for i in np.nonzero(np.sign(c[:-1]) != np.sign(c[1:]))[0]:
                u = float(P[i] @ h_hat) / KN
                (hi if float(ring[i] @ h_hat) > 0 else lo).append(u)
        drones[f"{V:g} m/s"] = dict(flying_its_way_kn=[round(min(hi), 1), round(max(hi), 1)] if hi else None,
                                    flying_toward_it_kn=[round(min(lo), 1), round(max(lo), 1)] if lo else None)
    out["drones"] = drones
    same_side = bool(np.all(np.sign(dw_left) == np.sign(v_left))) and abs(v_left) > 0
    in_range = bool((air_max_kn is None or air.max() <= air_max_kn) and (air_min_kn is None or air.min() >= air_min_kn))
    ve = line.get("v_err_m_s") or (0.0, 0.0)
    sig = float(math.hypot(ve[0] * p_hat[0], ve[1] * p_hat[1]))          # the fit's error across the heading
    short = np.abs(A @ p_hat)                                         # each sample's shortfall across the heading, m/s
    k = int(np.argmin(short))
    least, tol = float(short[k]), 2 * sig + WIND_DIFF_ERR
    near = {q: winds[k][q] for q in ("file", "time") if q in winds[k]}
    out.update(same_side=same_side, airspeed_in_range=in_range, shortfall_m_s=[round(least, 2), round(float(short.max()), 2)],
               fit_err_across_m_s=round(sig, 2), wind_difference_err_m_s=WIND_DIFF_ERR, tolerance_m_s=round(tol, 2),
               nearest_sample=near or None)
    allows = f"two errors of the fit ({2 * sig:.1f} m/s) and a model's own error on such a difference ({WIND_DIFF_ERR:g})"
    n, s_kn = len(winds), -v_left / KN
    of = f"the nearest of the {n} hours and places given" if n > 1 else "the one hour and place given"
    across = (f"Across its heading the winds' difference is {_sides(-dw_left.max() / KN, -dw_left.min() / KN)}, and the "
              f"measured motion {_side(s_kn)}")
    if least <= tol and in_range:
        return dict(out, outcome=PASS, reading=(
            f"a body drifting with the winds needs the aircraft at {air.min():.0f}-{air.max():.0f} kn through the air. "
            f"{across}. {of[0].upper() + of[1:]} leaves it {least / KN:.0f} kn ({least:.1f} m/s) short. That is within "
            f"{allows}. A body flying a few metres a second would pass as well, so this pass is not a strong test"))
    if least - tol >= FLIER_MIN:
        return dict(out, outcome=FAIL, reading=(
            f"{across}. Even {of} leaves it {least:.0f} m/s through the air across the heading. That is {least - tol:.0f} "
            f"beyond {allows}: it flies"))
    if least <= tol:
        return dict(out, outcome=CANNOT, reading=f"a drifting body needs an airspeed of {air.min():.0f}-{air.max():.0f} kn, "
                                                 "outside the aircraft's range")
    return dict(out, outcome=CANNOT, reading=(
        f"{across}. {of[0].upper() + of[1:]} leaves it {least:.1f} m/s through the air across the heading. That is beyond "
        f"{allows}, {tol:.1f} m/s in all. It is not beyond them by a flier's {FLIER_MIN:g} m/s"))


# ---- T1 and T2 from the aircraft's own track: the lines of sight ----------------------------
# Where a display shows the aircraft's own position (a WESCAM-style ACFT block) rather than ranges to the object, each
# reading is a ray from the aircraft through the object. If the aircraft turns, the rays cross, and a straight path at a
# steady velocity fitted to them gives the object's height and its velocity over the ground; a drifter's is the wind's
# at its height. A straight-flying aircraft cannot fix the range: any path scaled along the rays fits as well (the
# bearings-only problem), and the bootstrap says so. AARO's Puerto Rico lanterns (2026-10-21) are the known answer.
WGS_A, WGS_E2 = 6378137.0, 6.69437999014e-3
FLIER_MIN = 10.0        # m/s: T2 here fails only when the airspeed it needs is this much beyond the winds and the fit
MODEL_WIND_ERR = 2.0    # m/s: what T2 from the lines of sight allows a model's wind for missing the air's own motion at the
#                         object's height, beyond its hours' spread. The maintainer's choice of 2026-11-17; 3.0 from
#                         2026-11-13 until then, chosen on the Galileo Project's clouds, which need 3-4 m/s (median).
#                         What 2 m/s is worth, measured against weather balloons (method section 68;
#                         `tools/wind_model_igra.py`; 29,303 drawn drifters at 17 radiosonde stations, the model read
#                         at the hours either side): a model's wind misses a balloon's by 2.1-2.2 m/s 1-6 km up
#                         (median), and the part of a balloon's need this constant must cover (its largest need less
#                         the hours' spread and two errors of the fit) is under 2 m/s 91 times in 100 (3 covered 96-97).
#                         With 2 m/s a true drifter passes 80.4 % of the time (89 % where the wind blows 10 m/s or more:
#                         the hold-still rule takes the rest), a body flying 5 m/s through the air 20 %, 7.5 m/s 2.9 %,
#                         10 m/s 0.4 %; at 3 m/s they passed 84.1, 33.4, 6.3 and 0.8 %. The clouds need more: 3.8 m/s
#                         (median) on 1,687 of them, and Las Vegas's own radiosonde on their days puts the same model
#                         2.3 m/s from the balloon, so that is the clouds (some stand in a wave, some are two clouds
#                         matched as one) and not the model. T2 passes fewer of them for it: see section 68
VELOCITY_FIX = 5.0      # m/s: two errors of the fitted velocity over this, and T2 cannot tell a drifter from a slow flier
NEAR_LEVEL = 4.0        # a single level (observed, or a model file's outermost) within this factor of the object's height
                        # (above the ground; a model's, above its own ground) counts
SHEAR_AT_KM = 10.3      # m/s, and
SHEAR_POWER = 0.57      # the wind's own change with height (`wind_change`): between two levels of one radiosonde sounding dz
                        # apart the wind's vector changes by less than SHEAR_AT_KM (dz / 1 km)^SHEAR_POWER nine times in
                        # ten. Measured on IGRA v2 soundings (NOAA; 18 stations, 8,125 soundings at 00 and 12 UTC, 2026):
                        # the 90th percentile of the change by height difference, 50 m to 6.4 km, set on the even-numbered
                        # stations and held on the odd ones (0.87 of soundings, 0.89 of pairs lie under it; method
                        # section 34; IDEAS.md DR4, 2026-11-13). One law for every height: by height band the constant
                        # runs 8.6-12.0 and the power 0.46-0.60, by station the 90th percentile at 1.2 km 7-14 m/s
TURN_MIN = 30.0         # deg of heading change before the aircraft's own wind can be told from its airspeed
HEADING_P = 0.01        # the heading box is taken as the direction of flight unless the aircraft's own positions ask for
                        # an offset between the two: an F test of the fit with one constant added to every heading over
                        # the fit without (`aircraft_wind`). The level is the test's own false-alarm rate, measured on
                        # drawn turns with the display's rounding (the notes of session 23, 2026-11-13; method section 34)
# Whether the rays fix a path at all is read from the rays and the aircraft's path, never from where the fit landed: on
# a cost flat along range the 28 starts land anywhere, and the errors at a short landing are small in m/s because they
# scale with the range found -- a phantom flying beside the aircraft at 1-2 % of the true range, which passed
# VELOCITY_FIX on 2 of 196 drawn straight flights and 2 of 30 at a tighter sigma, T2 then calling a drifter a flier
# (the single-camera survey of 2026-11-01, Part 5 1.5; fixed 2026-11-02). Two gates, in order (Park et al. 2015,
# Result 2; Nardone, Lindgren & Gong 1984):
POSITION_ERR = 10.0     # m: the a priori error of the aircraft's own position as a display prints it (an arcsecond is
                        # 30 m; `aircraft_wind` fits at the same)
PATH_GATE = 2.0         # the aircraft's path must leave a straight line at a steady velocity by more than this many
                        # POSITION_ERR, rms, or nothing can be ranged. The null: a straight flight whose positions are
                        # rounded to an arcsecond and a foot leaves a line by 7.9-12.6 m (40 drawn flights of 20-80
                        # readings; a tenth of an arcsecond, 1.0-1.8 m), under the 20 m, and the bound alone let 48 of
                        # 319 such flights through (the survey's trap, Part 5 1.3: the bound takes the path as exact).
                        # The factor is a judgement set over that null; a display coarser than an arcsecond needs a
                        # larger POSITION_ERR (c042 notes, 2026-11-02)
RANGE_FIX = 1.0         # the Cramer-Rao bound on the logarithm of the range at the fit over this, and the range is known
                        # to no better than a factor e: the rays did not fix it (the survey's R_power definition)
OWN_P = 0.01            # the errors given for the lines of sight (`--los-sigma`) stand unless the rays fit better than
                        # they allow: under them the fit's summed squares are chi-square on 2n - 6 degrees of freedom,
                        # and a sum this far down its lower tail (1 fit in 100 where the errors given are right) says
                        # they are too wide. The errors then come from the rays' own scatter (`own_scatter`; IDEAS.md
                        # DR3, 2026-11-13). A test's level, set by convention and stated, not tuned: on the Puerto Rico
                        # lanterns the tail is 0.09 and the errors given stand; on PR051's data bar it is 2e-45
OWN_LEAST = 0.01        # the rays' own scatter is read as no less than this share of the errors given: a guard for rays
                        # that were drawn or copied rather than read (their scatter is no measurement), a judgement.
                        # PR051's rays, the tightest read so far, scatter at 0.036-0.06 of the errors given
BOOT_DISTINCT = 8       # a resample of the readings is fitted only where it holds this many distinct ones
BOOT_MIN = 20           # the fewest resamples the bootstrap's errors are read from: its 5th and 95th percentiles each
                        # need one draw in twenty. READINGS_MIN follows from the two (`boot_kept`): until 2026-11-02 the
                        # stage admitted 6 readings, whose resamples never hold 8 distinct ones, and crashed on 6 and 7


def ecef(lat, lon, h):
    la, lo = np.radians(lat), np.radians(lon)
    n = WGS_A / np.sqrt(1 - WGS_E2 * np.sin(la) ** 2)
    return np.stack([(n + h) * np.cos(la) * np.cos(lo), (n + h) * np.cos(la) * np.sin(lo),
                     (n * (1 - WGS_E2) + h) * np.sin(la)], -1)


def enu_rows(lat, lon):
    """The local east, north and up unit vectors in ECEF, as the rows of a matrix."""
    la, lo = math.radians(lat), math.radians(lon)
    return np.array([[-math.sin(lo), math.cos(lo), 0.0],
                     [-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)],
                     [math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)]])


class Plane:
    """A map about (lat0, lon0): east and north in metres along the ellipsoid's radii of curvature there."""

    def __init__(self, lat0, lon0):
        s = math.sin(math.radians(lat0))
        self.lat0, self.lon0 = lat0, lon0
        self.m = WGS_A * (1 - WGS_E2) / (1 - WGS_E2 * s * s) ** 1.5 * math.pi / 180       # m per degree north
        self.n = WGS_A / math.sqrt(1 - WGS_E2 * s * s) * math.cos(math.radians(lat0)) * math.pi / 180

    def xy(self, lat, lon):
        return (np.asarray(lon) - self.lon0) * self.n, (np.asarray(lat) - self.lat0) * self.m

    def latlon(self, e, n):
        return self.lat0 + np.asarray(n) / self.m, self.lon0 + np.asarray(e) / self.n


def boot_kept(n, nboot=NBOOT, distinct=BOOT_DISTINCT):
    """How many of `nboot` resamples of n readings, drawn with replacement, hold at least `distinct` distinct readings,
    on average: exact, by the Stirling numbers of the second kind (of the n^n draws, C(n, d) d! S(n, d) land on exactly
    d of the readings). 8 readings keep 4.8 of 2,000, 9 keep 69, 10 keep 306, 12 keep 1,210; 6 and 7 keep none."""
    if n < distinct:
        return 0.0
    from math import comb, factorial
    S = [1] + [0] * n                                                     # S(0, k)
    for m in range(1, n + 1):                                             # S(m, k) = k S(m-1, k) + S(m-1, k-1)
        S = [0] + [k * S[k] + S[k - 1] for k in range(1, m + 1)] + [0] * (n - m)
    return nboot * sum(comb(n, d) * factorial(d) * S[d] for d in range(distinct, n + 1)) / n ** n


READINGS_MIN = next(n for n in range(BOOT_DISTINCT, 200) if boot_kept(n) >= BOOT_MIN)   # 9 at 2,000 resamples


def too_few(n, nboot=NBOOT):
    """Why n readings are too few, in the test's words."""
    return (f"{n} lines of sight, where at least {READINGS_MIN} are needed: the fit's errors come from {nboot:,} "
            f"resamples of the readings, each fitted only where it holds {BOOT_DISTINCT} distinct ones, and {n} readings "
            f"keep {boot_kept(n, nboot):.0f} of them, under the {BOOT_MIN} the errors are read from")


def _num(r, *keys):
    for k in keys:
        if r.get(k) not in (None, ""):
            return float(r[k])
    return None


def read_platform(path):
    """frame, lat, lon (decimal degrees, west and south negative), alt_m (or alt_ft) above the sea[, heading_deg]."""
    out = {}
    for r in read_rows(path):
        alt = _num(r, "alt_m")
        if alt is None:
            alt = _num(r, "alt_ft") * 0.3048
        out[int(float(r.get("frame") or r.get("n")))] = (float(r["lat"]), float(r["lon"]), alt,
                                                         _num(r, "heading_deg", "heading"))
    return out


def read_los(path):
    """frame and the line of sight: az_deg, dep_deg (true azimuth, depression below the horizontal), or the ground
    point the display prints, tgt_lat, tgt_lon, tgt_elev_m (or tgt_elev_ft); optionally off_right_deg, off_down_deg,
    the object's offset from the boresight."""
    out = {}
    for r in read_rows(path):
        el = _num(r, "tgt_elev_m")
        if el is None and _num(r, "tgt_elev_ft") is not None:
            el = _num(r, "tgt_elev_ft") * 0.3048
        out[int(float(r.get("frame") or r.get("n")))] = dict(
            az=_num(r, "az_deg"), dep=_num(r, "dep_deg"), tgt=(float(r["tgt_lat"]), float(r["tgt_lon"]), el)
            if r.get("tgt_lat") not in (None, "") else None,
            off=(_num(r, "off_right_deg") or 0.0, _num(r, "off_down_deg") or 0.0))
    return out


def rays(platform, los, fps):
    """The readings both files give: times (s), the aircraft's ECEF positions, and each line of sight as an azimuth
    and a depression at the aircraft, turned onto the object by its offset where given."""
    frames = sorted(set(platform) & set(los))
    t, A, az, dep, P = [], [], [], [], []
    for f in frames:
        lat, lon, alt, _ = platform[f]
        L = los[f]
        if L["tgt"] is not None:
            d = enu_rows(lat, lon) @ (ecef(*L["tgt"]) - ecef(lat, lon, alt))
            a = math.degrees(math.atan2(d[0], d[1])) % 360
            e = math.degrees(math.atan2(-d[2], math.hypot(d[0], d[1])))
        else:
            a, e = L["az"], L["dep"]
        e += L["off"][1]
        a += L["off"][0] / max(math.cos(math.radians(e)), 1e-6)
        t.append((f - 1) / fps)
        A.append(ecef(lat, lon, alt))
        az.append(a)
        dep.append(e)
        P.append((lat, lon, alt))
    return dict(frames=np.array(frames), t=np.array(t), A=np.array(A), az=np.array(az), dep=np.array(dep),
                platform=np.array(P), rot=np.array([enu_rows(la, lo) for la, lo, _ in P]))


def _path_points(p, t, tm, plane):
    """The path's ECEF points: east, north, height at tm and their rates (six parameters), with a steady acceleration
    where a seventh to ninth are given (the model gate's alternative)."""
    if len(p) > 6:
        h = 0.5 * (t - tm) ** 2
        lat, lon = plane.latlon(p[0] + p[3] * (t - tm) + p[6] * h, p[1] + p[4] * (t - tm) + p[7] * h)
        return ecef(lat, lon, p[2] + p[5] * (t - tm) + p[8] * h)
    lat, lon = plane.latlon(p[0] + p[3] * (t - tm), p[1] + p[4] * (t - tm))
    return ecef(lat, lon, p[2] + p[5] * (t - tm))


def _path_angles(p, R, plane, tm):
    """Azimuth and depression at each aircraft of the path's point at that time, and the range."""
    X = _path_points(p, R["t"], tm, plane) - R["A"]
    d = np.einsum("nij,nj->ni", R["rot"], X)
    return (np.degrees(np.arctan2(d[:, 0], d[:, 1])) % 360, np.degrees(np.arctan2(-d[:, 2], np.hypot(d[:, 0], d[:, 1]))),
            np.linalg.norm(X, axis=1))


def _residuals(R, sig, plane, tm):
    def res(p):
        a, e, _ = _path_angles(p, R, plane, tm)
        return np.r_[((a - R["az"] + 180) % 360 - 180) * np.cos(np.radians(R["dep"])) / sig[0], (e - R["dep"]) / sig[1]]
    return res


def _fit_track(R, sig, plane, start=None):
    from scipy.optimize import least_squares
    tm = float(R["t"].mean())
    res = _residuals(R, sig, plane, tm)
    if start is None:
        i = len(R["t"]) // 2
        lat, lon, alt = R["platform"][i]
        u = enu_rows(lat, lon).T @ np.array([math.sin(math.radians(R["az"][i])) * math.cos(math.radians(R["dep"][i])),
                                             math.cos(math.radians(R["az"][i])) * math.cos(math.radians(R["dep"][i])),
                                             -math.sin(math.radians(R["dep"][i]))])
        starts = []
        for rng_m in np.geomspace(300.0, 3e5, 28):
            x = R["A"][i] + rng_m * u
            la, lo, h = _geodetic(x)
            e0, n0 = plane.xy(la, lo)
            starts.append(np.array([e0, n0, h, 0.0, 0.0, 0.0]))
    else:
        starts = [np.asarray(start, float)]
    best = None
    for q0 in starts:
        try:
            f = least_squares(res, q0, x_scale=[1000, 1000, 100, 10, 10, 1])
        except ValueError:
            continue
        if best is None or f.cost < best.cost:
            best = f
    return best, tm


def path_off_line(R, plane):
    """How far the aircraft's own path leaves a straight line at a steady velocity, in the fit's own coordinates (east
    and north on the map, height): the rms distance of its readings from the line in time fitted to them, m. The path
    gate (Park et al. 2015, Result 2(i), as a test): a camera ranges a point only with the part of its own path that
    the point's model cannot copy, and a path within its reading error of a straight line has none."""
    e, n = plane.xy(R["platform"][:, 0], R["platform"][:, 1])
    P = np.c_[e, n, R["platform"][:, 2]]
    T = np.c_[np.ones(len(R["t"])), R["t"] - R["t"].mean()]
    c, *_ = np.linalg.lstsq(T, P, rcond=None)
    return float(np.sqrt(np.mean(np.sum((P - T @ c) ** 2, axis=1))))


def range_bound(cov, p, R, plane, tm):
    """The Cramer-Rao bound on the logarithm of the range at the reading nearest the mean time, at the fit (Nardone,
    Lindgren & Gong 1984, evaluated at the data's own fit): the gradient of ln R in the six parameters through the fit's
    covariance `cov`. Over RANGE_FIX the range is known to no better than a factor e. inf where the covariance is."""
    if cov is None or not np.all(np.isfinite(cov)):
        return float("inf")
    mid = int(np.argmin(np.abs(R["t"] - tm)))
    g = np.zeros(6)
    for k, h in enumerate((1.0, 1.0, 1.0, 0.01, 0.01, 0.01)):
        q1, q2 = p.copy(), p.copy()
        q1[k] += h
        q2[k] -= h
        g[k] = (math.log(_path_angles(q1, R, plane, tm)[2][mid]) - math.log(_path_angles(q2, R, plane, tm)[2][mid])) / (2 * h)
    return float(math.sqrt(max(float(g @ cov @ g), 0.0)))


def model_test(fit, R, sig, plane, tm):
    """The model gate: the same rays fitted with a steady acceleration as well (nine parameters, from the straight fit),
    and an F test of that fit over the straight one (3 and 2n - 9 degrees of freedom). Returns (F, p): a small p says
    the path is not straight at a steady velocity over these readings, and a straight fit's range is then not to be
    trusted (an object that rounds a corner gives a small bound on a wrong fit: the survey's R7). (None, None) where
    the readings leave no degrees of freedom."""
    from scipy.optimize import least_squares
    from scipy.stats import f as f_dist
    n = len(R["t"])
    dof = 2 * n - 9
    if dof < 1:
        return None, None
    try:
        g = least_squares(_residuals(R, sig, plane, tm), np.r_[fit.x, 0.0, 0.0, 0.0],
                          x_scale=[1000, 1000, 100, 10, 10, 1, 0.1, 0.1, 0.1])
    except ValueError:
        return None, None
    c2, c3 = 2 * fit.cost, 2 * g.cost
    if c3 <= 0:
        return float("inf"), 0.0
    F = max(0.0, (c2 - c3) / 3) / (c3 / dof)
    return float(F), float(f_dist.sf(F, 3, dof))


def _geodetic(x):
    """ECEF to latitude, longitude, height (Bowring, one step: ample at aircraft heights)."""
    b = WGS_A * math.sqrt(1 - WGS_E2)
    ep2 = (WGS_A ** 2 - b ** 2) / b ** 2
    p = math.hypot(x[0], x[1])
    th = math.atan2(x[2] * WGS_A, p * b)
    la = math.atan2(x[2] + ep2 * b * math.sin(th) ** 3, p - WGS_E2 * WGS_A * math.cos(th) ** 3)
    n = WGS_A / math.sqrt(1 - WGS_E2 * math.sin(la) ** 2)
    return math.degrees(la), math.degrees(math.atan2(x[1], x[0])), p / math.cos(la) - n


def own_scatter(fun, n):
    """Whose errors the fit's covariance is read with, from its weighted residuals `fun` (n azimuths, then n depressions,
    each over the error given for it). Returns (scale, source, p): `scale` multiplies the squared errors given, one
    number for each residual; `source` says where it came from; `p` is the chance of a fit this close or closer if the
    errors given were right (the lower tail of chi-square on 2n - 6 degrees of freedom).
    - The rays fit worse than the errors given (reduced chi-square over 1): every error is scaled up by it, as before.
    - They fit as well as the errors given allow (p at or over OWN_P): the errors given stand, as before.
    - They fit better than the errors given allow (p under OWN_P): the errors given are too wide, and the rays' own
      scatter takes their place, each axis its own (the azimuths' mean square about the fit and the depressions', each
      over n - 3, half of the six parameters to an axis). A scatter estimated from few readings is itself uncertain, so
      it is widened by Student's t at 95 % for the fit's degrees of freedom over the normal's 1.96 (1.11 at 9 readings,
      1.03 at 23). It is never read as under OWN_LEAST of the errors given, nor over them.
    Until 2026-11-13 the covariance was scaled up and never down, so a display that prints its ground point to a metre
    was judged at the 0.3 and 0.1 deg given by default: PR051's 23 rays scatter by 0.017 and 0.003 deg, and its climb
    read +0.08 +- 2.74 m/s where the rays' own scatter gives 0.16 (IDEAS.md DR3)."""
    from scipy.stats import chi2 as chi2_dist, norm, t as t_dist
    dof = max(1, 2 * n - 6)
    chi2 = float(fun @ fun) / dof
    if chi2 >= 1.0:
        return np.full(2 * n, chi2), "the errors given, scaled up by the rays' misfit", None
    p = float(chi2_dist.cdf(chi2 * dof, dof))
    if p >= OWN_P:
        return np.ones(2 * n), "the errors given", p
    tq = float(t_dist.ppf(0.975, dof) / norm.ppf(0.975))
    v = [min(1.0, max(float(r @ r) / max(1, n - 3) * tq ** 2, OWN_LEAST ** 2)) for r in (fun[:n], fun[n:])]
    return np.r_[np.full(n, v[0]), np.full(n, v[1])], "the rays' own scatter", p


def _covariance(jac, scale):
    """The fit's covariance with each residual's squared error multiplied by `scale`: the usual inverse where the scale
    is one number (the errors given, or all of them scaled up), else the fit as it stands read with other errors than
    it was weighted by (the sandwich: the path is the one the errors given chose, its errors the rays' own)."""
    A = np.linalg.inv(jac.T @ jac)
    if np.all(scale == scale[0]):
        return A * float(scale[0])
    return A @ (jac.T * scale) @ jac @ A


def az_reference(fit, R, sig, plane, tm, scale, known=None):
    """What a constant error of the display's azimuth reference does to the path (2026-11-13, IDEAS.md DR2). Every ray's
    azimuth rests on one reference, the display's own true north (an inertial heading, or a ground point the display
    worked out with one). An error in it turns every ray about its own aircraft position by the same angle, which the
    rays' scatter cannot show, and the path fitted to them moves: on the Puerto Rico turn a degree moves the velocity
    by 1.4 m/s, three times the error the scatter gives it, and on PR051's by 4. So the same rays are fitted again with
    a seventh parameter, one constant added to every azimuth, and that fit's covariance (read with the same errors as
    the first: `scale`) says how far the rays themselves fix the reference (`err_deg`) and how each of the six moves
    with it. The path itself stays the six-parameter fit, which takes the reference as right; what is carried is the
    error of doing so. `known` (deg; `--az-ref-err`) is how well the reference is known beforehand, and the error it
    leaves in each of the six parameters is that parameter's pull for one degree times `known`. With None or inf
    nothing is taken as known, and the rays' own reading of the reference stands in: its fitted value and its error,
    in quadrature. The rays' reading is not used to tighten a reference taken as known: the path was not fitted with
    it, so it cannot have the benefit (a path drawn with every azimuth a degree off, read with the reference known
    to a degree, missed the truth by more than two such tightened errors). Returns dict(fitted_deg, err_deg,
    used_deg, part, pull): the rays' own reading and its error, the reference error carried, the error each of the
    six takes from it (to be added in quadrature to its error from the rays' scatter) and the same for one degree;
    or None where the seventh parameter cannot be fitted."""
    from scipy.optimize import least_squares

    def res(q):
        return _residuals(dict(R, az=R["az"] + q[6]), sig, plane, tm)(q[:6])
    try:
        g = least_squares(res, np.r_[fit.x, 0.0], x_scale=[1000, 1000, 100, 10, 10, 1, 1.0])
        C = _covariance(g.jac, scale)
    except (ValueError, np.linalg.LinAlgError):
        return None
    if not np.all(np.isfinite(C)) or not C[6, 6] > 0:
        return None
    sd = math.sqrt(C[6, 6])
    used = float(known) if known is not None and math.isfinite(known) else math.hypot(float(g.x[6]), sd)
    pull = np.abs(C[:6, 6]) / sd ** 2
    return dict(fitted_deg=float(g.x[6]), err_deg=float(sd), used_deg=float(used), part=pull * used, pull=pull)


def counted_only(R, off):
    """Whether `fit_track` draws and counts the bootstrap's resamples without fitting them: rays from one camera (with
    a name, `sightlines.rays`) whose places leave one straight path by `off` m or less than the path gate asks, one
    camera standing still above all. `unfixed` then refuses the path by the path gate's words whatever the resamples'
    fits give, and only their count (against BOOT_MIN) is read before it. Rays from several cameras, and an aircraft's,
    are resampled and fitted as ever (IDEAS.md KA3, N14; method section 99)."""
    return "camera" in R and len(R["cameras"]) == 1 and not off > PATH_GATE * POSITION_ERR


def fit_track(R, sig=(0.3, 0.1), ground_m=None, rng=None, nboot=2000, az_ref_err=None, pointing_err=None):
    """The object's straight, steady path through the rays `R` (from `rays`): east, north and height at the readings'
    mean time on a map about the aircraft's mean position, and their rates; least squares in angle (azimuth weighted by
    the cosine of the depression; `sig`, deg, the errors given), its errors from the covariance read with the errors
    given or, where the rays fit better than those allow, with the rays' own scatter (`own_scatter`: `errors_from`,
    `sigma_deg`), and a bootstrap over the readings started from the solution; the larger of the two is reported.
    With them, whether the rays fix the path at all (`unfixed` reads these
    before any number is trusted): how far the aircraft's own path leaves a straight line (`path_off_line_m`, against
    PATH_GATE x POSITION_ERR: `path_gate`), the bound on the log range at the fit (`range_bound`, against RANGE_FIX),
    the model gate's F test of an accelerating path over the straight one (`model_F`, `model_p`), and how many of
    the `nboot` resamples the bootstrap kept (`boots`, against BOOT_MIN; a resample is fitted only where it holds
    BOOT_DISTINCT distinct readings, so fewer than READINGS_MIN readings keep too few, and the bootstrap's fields are
    then None rather than an error).

    Rays that came from cameras with a time and a name of their own (`sightlines.rays`; since 2026-11-17, method
    section 66) are fitted the same way, and what differs is what each camera has of its own: its rays' scatter
    (`sightlines.own_scatter`), its share of each bootstrap resample (`sightlines.resample`) and its pointing error,
    a constant in azimuth and one in elevation taken as known to `pointing_err` (az, el; deg; by default the errors
    given, `sig`), carried in place of the one azimuth reference (`sightlines.pointing`; `az_ref_err` is then not
    read). The fields then name the cameras (`cameras`, `places`, `baseline_m`, `los_cross_deg`), and `range_bound`
    counts the pointing. Cameras that share one reference (`reference="shared"`) are fitted as an aircraft's rays.

    One camera whose places the path gate refuses (one standing still; since 2026-11-20, IDEAS.md KA3, method section
    99): `unfixed` refuses its path whatever the resamples' fits give, so they are drawn as the bootstrap draws them
    and counted as it keeps them (BOOT_DISTINCT distinct readings, and residuals finite at the start, the one start
    SciPy refuses), and none is fitted (`boots_fitted` False). `boots` and the random generator's state are then what
    the bootstrap leaves; its fields are None and the errors the covariance's, as where too few resamples are kept."""
    rng = rng or np.random.default_rng(20261021)
    cams = "camera" in R and R.get("reference", "camera") != "shared"     # each camera its own pointing and scatter
    if "camera" in R:
        from . import sightlines
    lat0, lon0 = float(np.mean(R["platform"][:, 0])), float(np.mean(R["platform"][:, 1]))
    plane = Plane(lat0, lon0)
    fit, tm = _fit_track(R, sig, plane)
    if fit is None:
        return None
    p = fit.x
    n = len(R["t"])
    dof = max(1, len(fit.fun) - 6)
    chi2 = float(np.sum(fit.fun ** 2)) / dof
    if cams:
        scale, sources, tails = sightlines.own_scatter(fit.fun, R["camera"])
        errors_from, p_low = None, None                                    # by camera: `sightlines.carried` says
    else:
        scale, errors_from, p_low = own_scatter(fit.fun, n)
    try:
        cov = _covariance(fit.jac, scale)
        err = np.sqrt(np.diag(cov))
    except np.linalg.LinAlgError:
        cov, err = None, np.full(6, np.inf)
    off = path_off_line(R, plane)
    bound = range_bound(cov, p, R, plane, tm)
    mF, mp = model_test(fit, R, sig, plane, tm)
    counted = counted_only(R, off)          # one camera the path gate refuses: resamples drawn and counted, not fitted
    boots, kept = [], 0
    for _ in range(nboot):
        i = sightlines.resample(R["camera"], rng) if cams else np.sort(rng.integers(0, n, n))
        if len(set(i.tolist())) < BOOT_DISTINCT:
            continue
        S = {k: (v[i] if isinstance(v, np.ndarray) and len(v) == n else v) for k, v in R.items()}
        q = p.copy()
        q[:3] += p[3:] * (S["t"].mean() - tm)
        if counted:            # kept where SciPy would fit from q: its one refusal is residuals not finite there
            kept += bool(np.all(np.isfinite(_residuals(S, sig, plane, float(S["t"].mean()))(q))))
            continue
        f, _ = _fit_track(S, sig, plane, start=q)
        if f is not None:
            boots.append(f.x)
    B = np.array(boots).reshape(-1, 6)
    sp = math.hypot(p[3], p[4])
    tw = math.degrees(math.atan2(p[3], p[4])) % 360
    a, e, rr = _path_angles(p, R, plane, tm)
    lat, lon = plane.latlon(p[0], p[1])
    turn = np.unwrap(np.radians(R["az"]))
    out = dict(frames=[int(R["frames"][0]), int(R["frames"][-1])], mean_time_s=tm, lat=float(lat), lon=float(lon),
               height_m=float(p[2]), height_err_m=float(err[2]),
               above_ground_m=float(p[2] - ground_m) if ground_m is not None else None,
               v_m_s=[float(p[3]), float(p[4])], v_err_m_s=[float(err[3]), float(err[4])], speed_m_s=sp, toward_deg=tw,
               speed_sd_m_s=None, toward_sd_deg=None, velocity_err_m_s=float(math.hypot(err[3], err[4])),
               speed_p05_p95=None, climb_m_s=float(p[5]), climb_err_m_s=float(err[5]), chi2_dof=chi2,
               errors_from=errors_from, chi2_p_low=p_low,
               sigma_deg=[float(sig[0] * math.sqrt(scale[0])), float(sig[1] * math.sqrt(scale[-1]))],
               rms_az_deg=float(np.sqrt(np.mean(((a - R["az"] + 180) % 360 - 180) ** 2))),
               rms_dep_deg=float(np.sqrt(np.mean((e - R["dep"]) ** 2))), range_m=[float(rr.min()), float(rr.max())],
               depression_deg=float(np.mean(e)), los_turn_deg=float(np.degrees(turn.max() - turn.min())),
               path_off_line_m=off, path_gate=bool(off > PATH_GATE * POSITION_ERR), range_bound=bound,
               model_F=mF, model_p=mp,
               readings=n, boots=kept if counted else len(B), boots_of=nboot, params=p.tolist(), map_origin=[lat0, lon0])
    if counted:
        out["boots_fitted"] = False
    if len(B) >= BOOT_MIN:                         # the bootstrap's errors, where enough resamples were fitted
        btw = (np.degrees(np.arctan2(B[:, 3], B[:, 4])) - tw + 180) % 360 - 180 + tw
        bsp = np.hypot(B[:, 3], B[:, 4])
        sd_v = float(np.hypot(bsp.std(), sp * math.radians(btw.std())))
        out.update(height_err_m=float(max(err[2], B[:, 2].std())), speed_sd_m_s=float(bsp.std()),
                   toward_sd_deg=float(btw.std()), velocity_err_m_s=max(sd_v, float(math.hypot(err[3], err[4]))),
                   speed_p05_p95=[float(x) for x in np.percentile(bsp, [5, 95])],
                   climb_err_m_s=float(max(err[5], B[:, 5].std())))
    if "camera" in R and R.get("epoch") is not None:                       # the rays' own clock, where it is absolute
        out["time_utc"] = sightlines.when(R, tm)
    if cams:                               # each camera's own pointing, in place of one azimuth reference for all
        known = (float(sig[0]), float(sig[1])) if pointing_err is None else (float(pointing_err[0]), float(pointing_err[1]))
        out.update(sightlines.carried(fit, R, sig, plane, tm, scale, sources, tails, cov, out, known))
        return out
    if "camera" in R:                      # cameras that share one reference: named, and fitted as an aircraft's rays
        out.update(sightlines.shared(R, p, plane, tm))
    # the azimuth reference: what the rays' scatter cannot show, added in quadrature to what it can
    az_ref_err = float(sig[0]) if az_ref_err is None else float(az_ref_err)     # by default, as well as an azimuth is given
    ref = az_reference(fit, R, sig, plane, tm, scale, az_ref_err) if cov is not None else None
    out.update(velocity_err_rays_m_s=out["velocity_err_m_s"], climb_err_rays_m_s=out["climb_err_m_s"],
               height_err_rays_m=out["height_err_m"], az_reference_known_deg=az_ref_err)
    if ref is None:
        out.update(az_reference_err_deg=None, az_reference_fitted_deg=None, az_reference_pull_m_s=None,
                   velocity_err_reference_m_s=None, velocity_err_m_s=float("inf"), climb_err_m_s=float("inf"),
                   height_err_m=float("inf"))
    else:
        part = ref["part"]
        vref = float(math.hypot(part[3], part[4]))
        out.update(az_reference_err_deg=ref["err_deg"], az_reference_fitted_deg=ref["fitted_deg"],
                   az_reference_used_deg=ref["used_deg"], az_reference_pull_m_s=float(math.hypot(ref["pull"][3], ref["pull"][4])),
                   az_reference_pull_climb_m_s=float(ref["pull"][5]), velocity_err_reference_m_s=vref,
                   velocity_err_m_s=float(math.hypot(out["velocity_err_m_s"], vref)),
                   v_err_m_s=[float(math.hypot(err[3], part[3])), float(math.hypot(err[4], part[4]))],
                   climb_err_m_s=float(math.hypot(out["climb_err_m_s"], part[5])),
                   height_err_m=float(math.hypot(out["height_err_m"], part[2])))
    return out


def unfixed(path):
    """Why the rays fix no path, where they do not: the reason in the tests' words, or None. Read before any number of
    the fit is trusted, in this order: too few resamples fitted (BOOT_MIN), the aircraft's path within its reading
    error of a straight line (the path gate), cameras' rays that no single straight path passes through (the misfit
    gate, `sightlines.asked`; since 2026-11-19, cameras with their own pointing only), the range's bound over
    RANGE_FIX. The model gate (`model_p`) is reported
    and not yet a refusal: its rate on a real drifter is uncalibrated (c042 notes, 2026-11-02)."""
    if path["boots"] < BOOT_MIN:
        return (f"the bootstrap over its {path['readings']} readings kept {path['boots']} of {path['boots_of']:,} "
                f"resamples, under the {BOOT_MIN} its errors are read from")
    if not path["path_gate"] and path.get("cameras"):
        from . import sightlines
        return sightlines.one_place(path)
    if path.get("misfit_gate") is False:                   # cameras whose rays no single straight path passes through
        from . import sightlines
        return sightlines.no_one_path(path)
    if not path["range_bound"] < RANGE_FIX and path.get("cameras"):
        from . import sightlines
        return sightlines.open_range(path)
    if not path["path_gate"]:
        return (f"the aircraft flew straight: its path leaves a straight line by {path['path_off_line_m']:.0f} m, within "
                f"its readings' own error ({PATH_GATE:g} x {POSITION_ERR:.0f} m), and a straight-flying aircraft cannot "
                f"range what it sees (the line of sight turned {path['los_turn_deg']:.0f} deg)")
    if not path["range_bound"] < RANGE_FIX:
        return (f"the rays do not fix its range: it is known to no better than a factor of "
                f"{math.exp(min(path['range_bound'], 20.0)):.1f} (the bound on its logarithm at the fit, "
                f"{min(path['range_bound'], 1e6):.2f}; the aircraft's path left a straight line by "
                f"{path['path_off_line_m']:.0f} m, the line of sight turned {path['los_turn_deg']:.0f} deg)")
    return None


def aircraft_wind(platform, fps, pos_err_m=10.0):
    """The wind at the aircraft's own height from its turn: its positions are a start, plus the wind times the time,
    plus its airspeed along its heading integrated (the heading interpolated between readings in 0.1-s steps); least
    squares at `pos_err_m` a position. None unless the headings are given and turn by TURN_MIN or more.

    The heading box is not taken on trust as the direction of flight (2026-11-13, IDEAS.md DR2). The same positions are
    fitted again with one constant added to every heading, and the offset is seen (`heading_offset_seen`) where two
    things hold: an F test of that fit over the first (1 and 2n - 6 degrees of freedom) passes at HEADING_P, and the
    constant is larger than half a step of the heading box by two of its errors (`heading_step_deg`: a box that
    prints whole degrees cannot say where in the degree the heading is, and that rounding alone passes the F test far
    more often than its level says where the positions are fine: 28 % of drawn turns at a tenth of an arcsecond).
    Where it is seen, the wind, the airspeed and the errors are the second fit's, `heading_offset_deg` the constant
    (the aircraft flew that far right of its heading box) and `w_as_displayed` the wind the box alone would have
    given. Where it is not, the wind is the first fit's, as before, and its error the larger of the two fits' with
    what an offset inside the box's own step would do (the step over root 12, through the wind's pull on the offset):
    the offset the positions could hide is carried. On PR051's upload the box alone gives 21.6 m/s from 211 deg, a misfit
    of 17 m at a 3-m scatter; with the aircraft 14.7 +- 1.3 deg right of its box, 11.2 m/s from 266 deg. The Puerto
    Rico turn asks for none (-0.23 +- 0.15 deg, p 0.12). Both fits' errors are read with the position error given and
    scaled up by a misfit, never down: a rounded heading leaves errors that run on from reading to reading, and the
    positions' own scatter then understates them (two such errors held the true wind 74-87 times in 100 on drawn
    turns of 157 deg). `fixed` is False where two errors of the wind exceed VELOCITY_FIX: the turn is too short to
    tell the wind from the offset and the airspeed, and T2 does not count such a wind."""
    from scipy.optimize import least_squares
    from scipy.stats import f as f_dist
    fr = sorted(f for f in platform if platform[f][3] is not None)
    if len(fr) < 6:
        return None
    t = (np.array(fr, float) - 1) / fps
    h = np.unwrap(np.radians([platform[f][3] for f in fr]))
    if math.degrees(h.max() - h.min()) < TURN_MIN:
        return None
    plane = Plane(float(np.mean([platform[f][0] for f in fr])), float(np.mean([platform[f][1] for f in fr])))
    E, N = plane.xy(np.array([platform[f][0] for f in fr]), np.array([platform[f][1] for f in fr]))
    tt = np.arange(t[0], t[-1] + 1e-9, 0.1)
    hh = np.interp(tt, t, h)

    def along(b):
        return (np.interp(t, tt, np.concatenate([[0.0], np.cumsum(0.5 * (np.sin(hh[1:] + b) + np.sin(hh[:-1] + b)) * 0.1)])),
                np.interp(t, tt, np.concatenate([[0.0], np.cumsum(0.5 * (np.cos(hh[1:] + b) + np.cos(hh[:-1] + b)) * 0.1)])))
    s, c = along(0.0)

    def res(q):
        return np.r_[(q[0] + q[2] * (t - t[0]) + q[4] * s - E) / pos_err_m,
                     (q[1] + q[3] * (t - t[0]) + q[4] * c - N) / pos_err_m]

    def res_b(q):
        sb, cb = along(q[5])
        return np.r_[(q[0] + q[2] * (t - t[0]) + q[4] * sb - E) / pos_err_m,
                     (q[1] + q[3] * (t - t[0]) + q[4] * cb - N) / pos_err_m]

    f = least_squares(res, [E[0], N[0], 0.0, 0.0, 60.0])
    chi2 = 2 * f.cost / max(1, len(f.fun) - 5)
    err = np.sqrt(np.diag(np.linalg.inv(f.jac.T @ f.jac)) * max(1.0, chi2))
    alt = np.array([platform[f_][2] for f_ in fr])
    out = dict(w=np.array(f.x[2:4]), err_m_s=float(math.hypot(err[2], err[3])), airspeed_m_s=float(f.x[4]),
               height_m=float(alt.mean()), heights_m=[float(alt.min()), float(alt.max())],
               heading_turn_deg=float(math.degrees(h.max() - h.min())), chi2_dof=float(chi2),
               heading_offset_deg=0.0, heading_offset_err_deg=None, heading_offset_p=None, heading_offset_seen=False,
               w_as_displayed=None, fixed=True)
    dof = len(f.fun) - 6
    if dof >= 1:
        try:
            g = least_squares(res_b, np.r_[f.x, 0.0], x_scale=[100, 100, 1, 1, 10, 0.1])
            chi2b = 2 * g.cost / dof
            errb = np.sqrt(np.diag(np.linalg.inv(g.jac.T @ g.jac)) * max(1.0, chi2b))
            F = max(0.0, 2 * f.cost - 2 * g.cost) / chi2b if chi2b > 0 else float("inf")
            pb = float(f_dist.sf(F, 1, dof))
            box = np.array([platform[f_][3] for f_ in fr], float)
            step = next((10.0 ** -d for d in range(4) if np.allclose(box * 10 ** d, np.round(box * 10 ** d), atol=1e-6)), 0.0)
            out.update(heading_offset_err_deg=float(math.degrees(errb[5])), heading_offset_p=pb, heading_offset_F=float(F),
                       heading_step_deg=step)                                    # the heading box's own step, deg
            if pb < HEADING_P and abs(math.degrees(g.x[5])) - 2 * math.degrees(errb[5]) > step / 2:
                out.update(w=np.array(g.x[2:4]), err_m_s=float(math.hypot(errb[2], errb[3])), airspeed_m_s=float(g.x[4]),
                           chi2_dof=float(chi2b), heading_offset_deg=float(math.degrees(g.x[5])), heading_offset_seen=True,
                           w_as_displayed=np.array(f.x[2:4]))
            else:
                # not seen: the wind is the first fit's. Its error is the larger of the two fits', and with it what an
                # offset inside the box's own step would do: anywhere in the step is as likely (its rms, step over
                # root 12), through the wind's pull on the offset in the second fit
                C = np.linalg.inv(g.jac.T @ g.jac)
                pull = math.hypot(C[2, 5], C[3, 5]) / C[5, 5]                    # m/s for a radian of offset
                out.update(err_m_s=float(math.hypot(max(out["err_m_s"], math.hypot(errb[2], errb[3])),
                                                    pull * math.radians(step) / math.sqrt(12.0))),
                           heading_offset_fitted_deg=float(math.degrees(g.x[5])))
        except (ValueError, np.linalg.LinAlgError):
            out.update(err_m_s=float("inf"))
    out["fixed"] = bool(math.isfinite(out["err_m_s"]) and 2 * out["err_m_s"] <= VELOCITY_FIX)
    return out


def _from(w):
    return (math.degrees(math.atan2(w[0], w[1])) + 180) % 360


def wind_change(dz_m):
    """How far the wind at one height may differ from the wind read `dz_m` above or below it, m/s: the change nine
    soundings in ten stay under (SHEAR_AT_KM, SHEAR_POWER). 2.8 m/s over 100 m, 6.1 over 400, 12.6 over 1,422."""
    return SHEAR_AT_KM * (abs(float(dz_m)) / 1000.0) ** SHEAR_POWER if dz_m else 0.0


def track_winds(height_m, ground_m=None, model=(), when=None, observed=None, own=None):
    """Every wind of the evidence at the object's height (above the sea), each a dict: label, w (east, north, m/s),
    counts (whether it bears on the object's own height), note.
    - Model files (`hourly_levels`), interpolated in height within their levels, which counts; held at the nearest
      level beyond them, which counts only within NEAR_LEVEL of the object's height above the model's own ground (its
      `elevation`), as an observed level does (until 2026-11-02 a model wind counted at any height: a file with only a
      100-m level counted at 3,960 m). Only the hours within one of `when` (an ISO time) if given.
    - Observed winds (rows: source, height_m above the sea, from_deg, speed_m_s): a source whose levels bracket the
      object's height is interpolated there (in the logarithm of the height above `ground_m` where given) and counts;
      a source that does not is read at its nearest level, which counts only within NEAR_LEVEL of the object's height
      (above the ground where given).
    - The aircraft's own wind (`aircraft_wind`), likewise; and where it blows above the object and an observed source
      only below, the two are interpolated between (the measured profile), which counts."""
    from datetime import datetime, timedelta
    g = ground_m if ground_m is not None else 0.0
    hz = lambda z: max(float(z) - g, 1.0)                                     # noqa: E731
    out = []
    for path in model:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        gm = float(d.get("elevation") or 0.0)
        hm = lambda z: max(float(z) - gm, 1.0)                                # noqa: E731  above the model's ground
        for t, zs, us in hourly_levels(d):
            if when:
                dt = abs(datetime.fromisoformat(t) - datetime.fromisoformat(when))
                if dt > timedelta(hours=1):
                    continue
            if zs[0] <= height_m <= zs[-1]:
                out.append(dict(label=f"{Path(path).stem} {t}", w=_at(zs, us, height_m), counts=True, source="model",
                                level_gap_m=0.0,
                                note=f"model, levels {zs.min():.0f}-{zs.max():.0f} m above the sea, interpolated"))
                continue
            k = 0 if height_m < zs[0] else -1
            ratio = max(hm(zs[k]), hm(height_m)) / min(hm(zs[k]), hm(height_m))
            out.append(dict(label=f"{Path(path).stem} {t}", w=_at(zs, us, height_m), counts=ratio <= NEAR_LEVEL,
                            source="model", level_gap_m=float(abs(zs[k] - height_m)), note=f"model, levels {zs.min():.0f}-{zs.max():.0f} m above the sea, held at its "
                                 f"{'lowest' if k == 0 else 'top'} level, {ratio:.1f} times the object's height above the "
                                 f"model's ground ({gm:.0f} m)"))
    srcs = {}
    for r in observed or []:
        srcs.setdefault(r["source"], []).append((float(r["height_m"]), _uv(float(r["speed_m_s"]) / KN, float(r["from_deg"]))))
    below = {}
    for s, lv in srcs.items():
        lv.sort(key=lambda x: x[0])
        zs = np.array([x[0] for x in lv])
        us = np.array([x[1] for x in lv])
        if zs[0] <= height_m <= zs[-1] and len(zs) > 1:
            lz = np.log([hz(z) for z in zs]) if ground_m is not None else zs
            w = _at(lz, us, math.log(hz(height_m)) if ground_m is not None else height_m)
            out.append(dict(label=s, w=w, counts=True, source="observed", level_gap_m=0.0,
                            note=f"observed, interpolated between {zs[0]:.0f}-{zs[-1]:.0f} m"))
            continue
        k = int(np.argmin(np.abs(zs - height_m)))
        ratio = max(hz(zs[k]), hz(height_m)) / min(hz(zs[k]), hz(height_m))
        out.append(dict(label=s, w=us[k], counts=ratio <= NEAR_LEVEL, source="observed",
                        level_gap_m=float(abs(zs[k] - height_m)),
                        note=f"observed at {zs[k]:.0f} m, {ratio:.1f} times the object's height"))
        if zs[-1] < height_m:
            below[s] = (zs[-1], us[-1])
    if own is not None:
        ratio = max(hz(own["height_m"]), hz(height_m)) / min(hz(own["height_m"]), hz(height_m))
        fixed = own.get("fixed", True)
        seen = (f"; its positions put it {abs(own['heading_offset_deg']):.1f} deg "
                f"{'right' if own['heading_offset_deg'] > 0 else 'left'} of its heading box" if own.get("heading_offset_seen") else "")
        lo, hi = own["heights_m"]                               # the heights the aircraft flew its turn through
        out.append(dict(label="the aircraft's own", w=own["w"], counts=ratio <= NEAR_LEVEL and fixed, source="own",
                        err_m_s=own.get("err_m_s"), level_gap_m=float(max(lo - height_m, height_m - hi, 0.0)),
                        note=f"from its turn, {own['heights_m'][0]:.0f}-{own['heights_m'][1]:.0f} m, {ratio:.1f} times "
                             "the object's height" + seen + ("" if fixed else
                             f"; the turn does not fix it (two errors {2 * own['err_m_s']:.1f} m/s, over {VELOCITY_FIX:g})")))
        if own["height_m"] > height_m and fixed:
            for s, (z, w) in below.items():
                f = (math.log(hz(height_m)) - math.log(hz(z))) / (math.log(hz(own["height_m"])) - math.log(hz(z)))
                out.append(dict(label=f"between {s} and the aircraft's own", w=w + f * (own["w"] - w), counts=True,
                                source="profile", err_m_s=f * own["err_m_s"] if own.get("err_m_s") is not None else None,
                                level_gap_m=0.0,
                                note="measured profile, interpolated in the logarithm of height"))
    return out


def test_vertical_track(path, readings=None):
    """T1 from the fitted path's climb; the same rule as from the ranges. `readings`, the number of lines of sight
    where there were too few to fit (under READINGS_MIN), for the reason."""
    out = dict(test="T1", question="does it hold its height, or rise as a balloon does?", source="lines of sight")
    if path is None:
        return dict(out, outcome=CANNOT, reading=too_few(readings) if readings is not None and readings < READINGS_MIN
                    else "no lines of sight to fit")
    why = unfixed(path)
    if why:
        return dict(out, outcome=CANNOT, reading=f"the lines of sight do not fix its height or its climb: {why}")
    climb, err = path["climb_m_s"], path["climb_err_m_s"]
    out.update(climb_m_s=round(climb, 2), climb_err_m_s=round(err, 2), height_m=round(path["height_m"], 0),
               above_ground_m=round(path["above_ground_m"], 0) if path["above_ground_m"] is not None else None,
               depression_deg=round(path["depression_deg"], 2))
    if not math.isfinite(err) or 2 * err > VERTICAL_MAX:
        return dict(out, outcome=CANNOT, reading=f"the lines of sight do not fix its climb ({climb:+.1f} +- {err:.1f} m/s)")
    if abs(climb) - 2 * err > VERTICAL_MAX:
        return dict(out, outcome=FAIL, reading=f"it climbs or dives at {climb:+.1f} +- {err:.1f} m/s, faster than a balloon")
    if abs(climb) <= 2 * err + 1.0:
        return dict(out, outcome=PASS, reading=f"it holds its height: {climb:+.2f} +- {err:.2f} m/s")
    if abs(climb) > VERTICAL_MAX:                       # between the two thresholds (IDEAS.md TB4; C6, a candidate)
        return dict(out, outcome=CANNOT, reading=between_said(climb, err))
    return dict(out, outcome=PASS, reading=f"it climbs or sinks at {climb:+.1f} +- {err:.1f} m/s, no faster than a balloon")


def test_wind_track(path, winds, readings=None):
    """T2 from the aircraft's own track: a drifter moves over the ground at the wind's velocity at its height, so the
    airspeed it would need against each wind that counts is |V - W|. The tolerance is the winds' own spread plus two
    errors of the fitted velocity, plus MODEL_WIND_ERR where a model's wind is among those counted (`source` "model",
    as `track_winds` marks it; since 2026-11-13: a model's wind misses the air's own motion by more than its
    hour-to-hour spread; 2 m/s since 2026-11-17, what a weather balloon needs nine times in ten). Passes when every one is within the tolerance and drifting
    fits better than holding still: a body holding still over the ground needs the wind's own speed through the air,
    and every drifter's airspeed must be under the weakest wind's (since 2026-11-13, IDEAS.md N2; else cannot say:
    in a light wind the two are not told apart, as a hovering body was not before); fails when
    even the smallest is FLIER_MIN or more beyond it; cannot say when the rays fix no path (`unfixed`: too few
    readings, a straight-flying aircraft, a range the bound leaves open), when they do not fix the velocity (two
    errors over VELOCITY_FIX) or between. So with a model's winds a body flying a few metres a second through the air
    is not told from a drifter: the model's error is that large. The fail rule is asked before the velocity's gate
    (since 2026-11-17, the maintainer's decision; IDEAS.md C1): the tolerance already holds two errors of the fitted
    velocity, so a body FLIER_MIN or more beyond the whole of it fails however large that error is, where the error
    is finite and a wind counts; only short of that does a velocity the rays do not fix (two errors over
    VELOCITY_FIX) leave T2 unable to say, in the words it had. Until then the gate spoke first, and an aircraft at
    120 m/s whose velocity was known to 10 m/s could not be called a flier: with each camera's own pointing carried
    (method section 66), T2 failed 30 of the 80 Galileo aircraft at the default pointing error and 2 at 0.7 and 0.4
    deg, where it had failed 54 with one shared reference; asked in this order it fails all 80 at either. Since 2026-11-13 (IDEAS.md DR2, DR4) the tolerance
    takes the largest of the counted winds' own errors, a model's MODEL_WIND_ERR or two errors of the aircraft's own
    wind (`err_m_s`), and the wind's own change with height (`wind_change`) over the smallest distance in height
    between the object and a level a counted wind was read at (`level_gap_m`; none where a wind was interpolated to
    its height). Where that change is over VELOCITY_FIX no wind was read near enough to tell a drifter from a slow
    flier: it cannot pass, says so, and still fails a body FLIER_MIN beyond the whole tolerance. `readings` as in
    test_vertical_track."""
    out = dict(test="T2", question="does its motion over the ground fit the winds at its height?", source="lines of sight")
    if path is None:
        return dict(out, outcome=CANNOT, reading=too_few(readings) if readings is not None and readings < READINGS_MIN
                    else "no lines of sight to fit")
    out.update(los_turn_deg=round(path["los_turn_deg"], 1), path_off_line_m=round(path["path_off_line_m"], 1),
               range_bound=round(min(path["range_bound"], 1e6), 3), model_p=path["model_p"])
    why = unfixed(path)
    if why:
        return dict(out, outcome=CANNOT, reading=f"the lines of sight do not fix its velocity: {why}")
    V = np.array(path["v_m_s"])
    ev = path["velocity_err_m_s"]
    out.update(speed_m_s=round(path["speed_m_s"], 2), toward_deg=round(path["toward_deg"], 1),
               velocity_err_m_s=round(ev, 2))
    # The velocity's gate: two errors over VELOCITY_FIX, and T2 cannot tell a drifter from a slow flier. Its answer is
    # made here, in the words and with the fields it always had, and given below only where the body is not a flier's
    # margin beyond the whole tolerance: the fail rule is asked first (2026-11-17), since the tolerance holds those
    # two errors already. No wind that counts leaves nothing to ask it with; an error that is not finite makes the
    # tolerance so, and the gate answers.
    open_v = None
    if (not math.isfinite(ev) or 2 * ev > VELOCITY_FIX) and path.get("cameras"):
        from . import sightlines
        open_v = dict(out, outcome=CANNOT, reading=sightlines.open_velocity(path, VELOCITY_FIX))
    elif not math.isfinite(ev) or 2 * ev > VELOCITY_FIX:
        ref, rays = path.get("velocity_err_reference_m_s"), path.get("velocity_err_rays_m_s")
        if ref is not None and rays is not None and math.isfinite(ev) and 2 * rays <= VELOCITY_FIX:
            open_v = dict(out, outcome=CANNOT, reading=(    # the rays' scatter alone would fix it: the reference does not
                f"the lines of sight do not fix its velocity ({path['speed_m_s']:.1f} m/s, two errors {2 * ev:.1f}): they "
                f"leave the display's azimuth reference open to {path.get('az_reference_used_deg', path['az_reference_err_deg']):.1f} deg, and a constant "
                f"error of one degree in every azimuth moves the velocity by {path['az_reference_pull_m_s']:.1f} m/s"))
        else:
            open_v = dict(out, outcome=CANNOT, reading=(
                f"the lines of sight do not fix its velocity ({path['speed_m_s']:.1f} m/s, two errors {2 * ev:.1f}): the "
                f"line of sight turned {path['los_turn_deg']:.0f} deg; a straight-flying aircraft cannot range what it sees"))
    if open_v is not None and not any(w["counts"] for w in winds):
        return open_v
    rows = []
    for w in winds:
        need = V - w["w"]
        rows.append(dict(wind=w["label"], counts=w["counts"], note=w["note"], level_gap_m=w.get("level_gap_m"),
                         speed_m_s=round(float(np.hypot(*w["w"])), 2),
                         from_deg=round(_from(w["w"]), 1), needs_m_s=round(float(np.hypot(*need)), 2),
                         direction_diff_deg=round((path["toward_deg"] - (_from(w["w"]) + 180) + 180) % 360 - 180, 1)))
    out["winds"] = rows
    W = np.array([w["w"] for w in winds if w["counts"]])
    if not len(W):
        if not rows:
            return dict(out, outcome=CANNOT, reading="no wind at its height given")
        far = {}
        for r in rows:                              # one line a source (a model file's hours share theirs)
            far.setdefault(r["wind"].split(" ")[0] if r["note"].startswith("model") else r["wind"], r["note"])
        return dict(out, outcome=CANNOT, reading=(
            f"none of the winds given bears on its height ({path['height_m']:.0f} m above the sea): "
            + "; ".join(f"{k}: {v}" for k, v in far.items())))
    need = [r["needs_m_s"] for r in rows if r["counts"]]
    spread = max(0.25, float(np.max(np.linalg.norm(W[:, None] - W[None], axis=-1))))
    model = any(w.get("source") == "model" for w in winds if w["counts"])
    err = MODEL_WIND_ERR if model else 0.0
    own2 = max([2 * w["err_m_s"] for w in winds if w["counts"] and w.get("err_m_s") is not None], default=0.0)
    wind_err = max(err, own2)                              # the largest of the counted winds' own errors
    # how far in height the nearest counted wind was read from the object, and the wind's own change over that much
    # (IDEAS.md DR4): none where a wind was interpolated to its height, and a wind given without a level is taken at it
    gap = min((w.get("level_gap_m") or 0.0) for w in winds if w["counts"])
    shear = wind_change(gap)
    tol = spread + 2 * ev + wind_err + shear
    if open_v is not None and min(need) - tol < FLIER_MIN:      # not a flier's margin beyond it all: the gate's answer
        return open_v
    out.update(needs_m_s=[round(min(need), 2), round(max(need), 2)], winds_spread_m_s=round(spread, 2),
               winds_counted=len(need), model_wind_err_m_s=err, winds_own_err_m_s=round(wind_err, 2),
               winds_level_gap_m=round(gap, 0), wind_change_m_s=round(shear, 2), tolerance_m_s=round(tol, 2))
    terms = [f"their own spread ({spread:.1f} m/s)", f"two errors of the fit ({2 * ev:.1f})"]
    if wind_err > 0:
        terms.append(f"a model's own error ({err:g})" if err >= own2 else f"two errors of the aircraft's own wind ({own2:.1f})")
    if shear > 0:
        terms.append(f"the wind's own change over the {gap:.0f} m between its height and the nearest level a wind was read "
                     f"at ({shear:.1f})")
    allows = ", ".join(terms[:-1]) + " and " + terms[-1]
    still = [float(np.hypot(*w)) for w in W]               # the airspeed a body holding still over the ground would need
    out.update(hold_still_m_s=[round(min(still), 2), round(max(still), 2)], drift_beats_hold=bool(max(need) < min(still)))
    if shear > VELOCITY_FIX and min(need) - tol < FLIER_MIN:
        return dict(out, outcome=CANNOT, reading=(           # no wind near enough in height to tell a drifter by
            f"no wind was read near its height: the nearest that counts was read {gap:.0f} m from it. Over that much "
            f"height the wind changes by more than {shear:.1f} m/s one time in ten (weather balloons), so this test "
            f"cannot tell a drifter from a slow flier. That wind leaves it {min(need):.1f}-{max(need):.1f} m/s through "
            "the air"))
    if max(need) <= tol and not out["drift_beats_hold"]:
        return dict(out, outcome=CANNOT, reading=(
            f"holding still fits as well as drifting: the winds at its height are {min(still):.1f}-{max(still):.1f} m/s, and "
            f"drifting leaves it {min(need):.1f}-{max(need):.1f} m/s through the air, both within {allows}"))
    if max(need) <= tol:
        return dict(out, outcome=PASS, reading=(
            f"it moved over the ground at {path['speed_m_s']:.1f} m/s toward {path['toward_deg']:.0f} deg; the {len(need)} "
            f"winds at its height leave it {min(need):.1f}-{max(need):.1f} m/s through the air, within {allows}; holding "
            f"still would need {min(still):.1f}-{max(still):.1f} m/s, more than drifting does at every wind"))
    if min(need) - tol >= FLIER_MIN:
        return dict(out, outcome=FAIL, reading=(
            f"it moved over the ground at {path['speed_m_s']:.0f} m/s toward {path['toward_deg']:.0f} deg; even the "
            f"nearest wind at its height leaves it {min(need):.0f} m/s through the air, {min(need) - tol:.0f} "
            f"beyond {allows}: it flies"))
    return dict(out, outcome=CANNOT, reading=(
        f"the winds at its height leave it {min(need):.1f}-{max(need):.1f} m/s through the air, beyond {allows} "
        f"({tol:.1f} m/s in all) but not by a flier's {FLIER_MIN:g} m/s"))


# ---- T3: the beat -------------------------------------------------------------------------------
def _flickers(arg):
    """`--flicker`: one envelope, or a list of them where several paths are given, comma-separated."""
    if not arg:
        return None
    envs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in arg.split(",") if p]
    return envs[0] if len(envs) == 1 else envs


def held_beat(r):
    """Whether the flicker envelope's beat holds across the video: the whole track beats, or it comes back in windows
    apart more often than chance gives (flicker's headline rule, `comes_back`). An envelope from before 2026-11-13 has
    no `windows_chance_p`: its windows apart are weighed against chance here, from its own windows, as `flicker` now
    does (`flicker.windows_chance`). An envelope without `comes_back`: not where its finding says the beat is one
    stretch. A beat `flicker` gave to the track (the envelope's `jittered`; method section 69) does not hold, whatever
    its record's `comes_back` says: the record is of the windows, read before the jitter was."""
    from .flicker import CHANCE_P, independent_windows, windows_chance
    for name, b in (r.get("beat") or {}).items():
        if isinstance(b, dict) and "comes_back" in b:
            if name in (r.get("jittered") or ()):       # `flicker` gave this beat to the track (`given_to_track`): its
                return False, b                         # record keeps `comes_back` as the windows gave it, and it is no beat
            back = bool(b["comes_back"])
            if back and not b.get("whole_passes") and "windows_chance_p" not in b and (b.get("windows_apart") or 0) >= 2:
                n = independent_windows((r.get("windows") or {}).get(name) or [])
                if n:
                    p = windows_chance(b["windows_apart"], n, b.get("hz") or 0.0)
                    b, back = dict(b, windows_independent=n, windows_chance_p=p), p <= CHANCE_P
            return back, b
    return "that is one stretch" not in (r.get("finding") or ""), None


def beat_floor(env):
    """The smallest beat a clip could have shown, as a share of the object's brightness, from its `mcdonald flicker`
    envelope, unrounded; None where the envelope gives none. In order: the injections' floor where `flicker` ran them;
    the track's own closed-form floor (`flicker.analytic`'s `with_floor`); the rule's own threshold, three times the
    background's beat."""
    r = env.get("results", env)
    floor = None
    inj = r.get("injection") or {}
    if isinstance(inj, dict) and isinstance(inj.get("analytic"), dict):
        floor = inj["analytic"].get("with_floor")
    if floor is None:
        # no injection run (every result out of `mcdonald run` or a case file): the track's own closed-form floor,
        # what a beat needs in this track's own noise and over the background's flicker (`flicker.analytic`), which
        # the stage records for each object and the report's beat row reads. Until 2026-11-13 the next rule was used
        # here, and it says only how strong the background's beat is: on 18 of the 28 reference objects the track's
        # own floor is higher, by up to 17 times (PR088 object 2: 2 % against 36 %; IDEAS.md DR5)
        own = next((a for a in (r.get("analytic") or {}).values() if isinstance(a, dict)), None)
        if own is not None:
            floor = own.get("with_floor") if own.get("with_floor") is not None else None
    if floor is None and r.get("noise_floor"):          # neither: the rule's own threshold, three times the background's
        from .flicker import ABOVE
        floor = ABOVE * float(r["noise_floor"])
    return floor


def given_to_track(env):
    """The beat `mcdonald flicker` saw on a clip and gave to the track, or None (2026-11-17, the maintainer's decision
    13; method sections 34 and 69). `flicker` reads a beat it would call the object's own against the track's own
    jitter, and one that keeps under `flicker.JITTER_KEEP` of its amplitude is the track's: the envelope's `beats` is
    then False, its `jittered` names the object, and the object's beat record keeps its frequency, its amplitude and
    the reading (`jitter`: kept, px, frames). T3 reads the envelope's first object, as `_strongest` does. {hz,
    amplitude, kept, jitter_px, frames}. An envelope from before the control has no `jittered`: None, and every
    word and number of T3 is as it was."""
    if not isinstance(env, dict):
        return None
    r = env.get("results", env)
    if not isinstance(r, dict) or not r.get("jittered"):
        return None
    name, b = next(((n, b) for n, b in (r.get("beat") or {}).items() if isinstance(b, dict)), (None, None))
    if name is None or name not in r["jittered"] or not b.get("hz") or b.get("amplitude") is None:
        return None
    j = b.get("jitter") or {}
    return dict(hz=float(b["hz"]), amplitude=float(b["amplitude"]), kept=j.get("kept"), jitter_px=j.get("px"),
                frames=j.get("frames") or [b.get("first"), b.get("last")])


def shown_floor(env):
    """The smallest beat of the object's own that a clip would have shown, for the several-camera rule: `beat_floor`,
    and where the clip's beat was given to the track (`given_to_track`) no less than that beat's own amplitude.
    `flicker` judges a curve's strongest beat; under one it gave to the track a weaker beat of the object's own is not
    judged at all (a drawn cloud with a 12 % beat under a 36 % hop reads "no beat of its own": IDEAS.md N22). So such a
    camera cannot vouch that a beat weaker than the one it set aside was absent."""
    floor, g = beat_floor(env), given_to_track(env)
    return floor if g is None else max(floor or 0.0, g["amplitude"])


JITTER_IS = "Jitter is the small scatter of the object's measured position from frame to frame"


def given_said(g, camera=None, define=True):
    """T3's sentences for a beat that was seen and given to the track (`given_to_track`), without the last full stop:
    its frequency, its strength, why it is the track's, the share it kept against the share a beat of the object's own
    keeps, and what that leaves unsaid: a weaker beat of the object's own could be hidden under it, so "only a beat
    over N % would have shown" (the floor of a clip with no beat at all) is not said of this clip. `camera`: the
    camera's name where several watch; `define`: whether jitter is defined here (once in a reading)."""
    from .flicker import JITTER_KEEP
    kept = (f". With the jitter's share taken out, {g['kept']:.0%} of the beat is left, where a beat of the object's own "
            f"keeps {JITTER_KEEP:.0%} or more" if g.get("kept") is not None else "")
    what = f"at {g['hz']:.2f} Hz, {g['amplitude']:.0%} of its brightness"
    if camera is None:
        return (f"A beat was seen {what}, but it follows the track's own jitter{'. ' + JITTER_IS if define else ''}{kept}. "
                "So it is counted as the track's, not the object's. A weaker beat of the object's own could be hidden "
                "under it, and only a stronger one would have shown")
    return (f"{camera[0].upper()}{camera[1:]} saw a beat {what}, but it follows the jitter of that camera's own track"
            f"{'. ' + JITTER_IS if define else ''}{kept}. So it is counted as the track's, not the object's. In that "
            "camera's view a weaker beat of the object's own could be hidden under it, and only a stronger one would "
            "have shown")


def beat_band(env):
    """The band of frequencies a clip's beat was listened for in, from its `mcdonald flicker` envelope
    (`flicker.listened_in`: lo, top, lowered, ...), or None where the envelope does not record it (one made before
    `flicker` recorded `top_hz` and how the pictures fall, or cut down: the Yemen clip's, the lanterns' and the Santa
    Barbara helicopter's here). T3's words are then as they were: a band is never guessed."""
    if not isinstance(env, dict):
        return None
    from .flicker import listened_in
    r = env.get("results", env)
    return listened_in(r) if isinstance(r, dict) else None


def test_beat(env):
    """T3, from the envelope `mcdonald flicker --json` printed. A beat fails only where it holds across the video
    (`held_beat`): a rotorcraft hovering in calm air has no airspeed, and only its rotor's steady beat tells it from a
    drifter (the Santa Barbara hoist, 2026-10-21). A beat in one stretch of many is not counted, since a lantern's or a
    candle's flame, or chance over many windows, can make one, and the test passes on the whole stretch (AARO's Puerto
    Rico lanterns: 3.0 Hz in one 2-s window of 109, the background's own windows beating in 2 of 436; until 2026-10-22
    such a beat could not say).

    Every pass says the band it listened in, where the envelope records it (`beat_band`; since 2026-11-17): "no beat
    of its own between 1.5 and 24.0 Hz". Where `flicker` read the frames as a cadence and listened only under the
    picture rate's top, the reading says how far, that faster beats were not listened for, and why
    (`flicker.listened_why`): on 98 of the Galileo Project's 494 clips with power the pass covered 1.5 to about 5 Hz
    of a band the frame rate carries to 24 Hz, and until then said "no beat of its own" (method sections 35 and 53).
    Words only: no outcome and no number of T3 reads the band.

    A pass says where a beat was seen and given to the track (`given_to_track`, `given_said`; since 2026-11-17, the
    maintainer's decision 13). With `flicker`'s control against the track's own jitter (method section 69) an envelope
    can say `beats: false` of a clip on which a beat of 21 % was seen and set aside, and until then T3 read "no beat of
    its own; only a beat over 5% of its brightness would have shown" there. The pass now names that beat, its
    strength and the share it kept, and does not quote the floor: under a beat given to the track a weaker one of the
    object's own is not judged. The outcome is the envelope's, a pass; the beat is recorded in `given_to_track`."""
    t, why = _beat(env)
    g = t.get("given_to_track")
    return dict(t, reading=t["reading"] + (f". {given_said(g)}" if g else "") + why)


def _beat(env):
    """`test_beat`'s answer and, apart, the sentences its reading ends with where the band was cut short ("" where it
    was not): `test_beat_cameras` says those once for all the cameras. Where the clip's beat was given to the track
    (`given_to_track`) the answer carries it under that name and its reading stops at the band: the caller adds
    `given_said`'s sentences, with the camera's name where several watch."""
    out = dict(test="T3", question="is its brightness free of a beat at a wingbeat's or a rotor's rate?")
    if env is None:
        return dict(out, outcome=CANNOT, reading="no `mcdonald flicker` result given"), ""
    r = env.get("results", env)
    beats = r.get("beats")
    floor = beat_floor(env)
    out.update(beats=beats, finding=r.get("finding"), smallest_beat_seen=round(floor, 2) if floor else None)
    seen = f"; only a beat over {100 * floor:.0f}% of its brightness would have shown" if floor else ""
    band = beat_band(env)
    within = f" between {band['lo']:g} and {band['top']:.1f} Hz" if band else ""
    from .flicker import listened_why
    why = listened_why(band, who="this test")
    why = f". {why[:-1]}" if why else ""                 # a reading ends without its full stop
    given = given_to_track(env)
    if given is not None and beats is not None:
        # a beat was seen and `flicker` gave it to the track: no beat of the object's own, and the floor is not quoted
        # (a weaker beat could be hidden under the track's). `beats` is True here only where the envelope holds another
        # object that beats: T3 reads the first, whose record keeps `comes_back` as its windows gave it
        return dict(out, outcome=PASS, given_to_track=given, reading=f"no beat of its own{within}",
                    **({"held": False} if beats is True else {})), why
    if beats is True:
        held, b = held_beat(r)
        if b is not None:
            out.update(whole_track_beats=b.get("whole_passes"), windows_passing=b.get("windows_passing"),
                       windows=b.get("windows"), windows_apart=b.get("windows_apart"),
                       windows_independent=b.get("windows_independent"), windows_chance_p=b.get("windows_chance_p"))
        out["held"] = held
        if held:
            return dict(out, outcome=FAIL, reading=f"its brightness beats across the video: {r.get('finding')}"), ""
        if b and (b.get("windows_apart") or 0) >= 2 and b.get("windows_chance_p") is not None:
            return dict(out, outcome=PASS, reading=(
                f"no beat across the video{within}: it beats in {b['windows_apart']} windows apart of the "
                f"{b['windows_independent']} its track holds, as often as chance gives ({b['windows_chance_p']:.0%}), "
                f"and the whole track does not beat{seen} ({r.get('finding')})")), why
        where = (f" ({b['windows_passing']} of {b['windows']} windows)" if b and b.get("windows") else "")
        return dict(out, outcome=PASS, reading=(
            f"no beat across the video{within}: a beat in one stretch only{where} is not counted, since a flame or chance over "
            f"many windows can make one{seen} ({r.get('finding')})")), why
    if beats is False:
        return dict(out, outcome=PASS, reading=f"no beat of its own{within}{seen}"), why
    return dict(out, outcome=CANNOT, reading="the flicker test had no power on this clip"), ""


AGREE = 3.0             # another camera agrees with a beat when it sees one within flicker's HEADLINE_NEAR Hz of it, at a
#                         third of its strength or more; one that could have seen a third of it and does not refutes it


def _strongest(env):
    """The beat a flicker envelope reports for the object (its first object), or None. A beat `flicker` gave to the
    track (`given_to_track`) is not the object's and is not returned: its record keeps `hz`, `amplitude` and, on 7 of
    the 8 Galileo clips that have one, `comes_back: true`, and until 2026-11-17 it could agree with another camera's
    held beat (IDEAS.md TB6; met on none of the 239 Galileo objects)."""
    r = env.get("results", env)
    for name, b in (r.get("beat") or {}).items():
        if isinstance(b, dict) and b.get("hz") and b.get("amplitude") is not None:
            return None if name in (r.get("jittered") or ()) else b
    return None


def _camera(env, i):
    v = ((env.get("clip") or {}).get("video")) if isinstance(env, dict) else None
    return f"camera {i + 1} ({Path(v).stem})" if v else f"camera {i + 1}"


def _and(words):
    words = list(words)
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def cameras_bands(names, bands, outcomes, said=None, floors=None, lead=None, given=None):
    """What a T3 reading from several cameras says of the bands they listened in (2026-11-17), as sentences that follow
    the reading ("" where no camera's envelope records its band: `beat_band`). One band from every camera: that it is
    every camera's (`said`: the band the reading has named already, as `(lo, top)` printed), and that every one passes
    where it does. Otherwise each camera's own, "only" where it was cut short under the frame rate's
    (`flicker.listened_in`'s `lowered`), with what that camera's own test said: a camera other than the one the
    reading leads with (`lead`) that passes too, and the smallest beat it could have shown (`floors`, as `beat_floor`
    gives them); one that could not say; one whose beat was its own view. So a reading that leads with a camera cut
    short says where another listened to the frame rate's top and at what strength it would have heard. Then, for the
    cameras cut short, what was measured of their frames that cut it. Where every camera that could say was cut short,
    the two things that make such frames (`flicker.MAKERS`) and what follows: a beat faster than the highest of their
    tops may have gone unheard. A camera that listened to the frame rate's top leaves no such gap, and that is not
    added (each camera's own reading, in `each`, says it of that camera). A camera with no band says so: one without
    power "could not say", one whose envelope does not record a band "records none". A camera other than the lead whose
    beat was given to its track (`given`: `given_to_track` of each) passes too, and says that in place of a floor."""
    from .flicker import MAKERS
    got = [(n, b, o) for n, b, o in zip(names, bands, outcomes) if b]
    if not got:
        return ""
    key = lambda b: (f"{b['lo']:g}", f"{b['top']:.1f}")
    rng = lambda b: f"between {b['lo']:g} and {b['top']:.1f} Hz" + (" only" if b["lowered"] else "")

    def its(n, o):
        i = names.index(n)
        if o == CANNOT:
            return " (it could not say)"
        if o == FAIL:
            return " (its beat is its own view)"
        if i == lead:
            return ""
        if given and given[i]:
            return " (it passes too: the beat it saw was given to its track)"
        floor = floors[i] if floors else None
        return f" (it passes too: only a beat over {100 * floor:.0f}% would have shown)" if floor else " (it passes too)"
    if len(got) == len(names) and len({key(b) for _, b, _ in got}) == 1:
        out = (". Every camera listened " + ("in that band" if said == key(got[0][1]) else rng(got[0][1]))
               + (", and every one passes" if all(o == PASS for o in outcomes) else ""))
    else:
        dumb = [n for n, b, o in zip(names, bands, outcomes) if not b and o == CANNOT]   # no power: it listened in none
        none = [n for n, b, o in zip(names, bands, outcomes) if not b and o != CANNOT]
        out = (". The cameras' bands: " + ", ".join(f"{n} {rng(b)}{its(n, o)}" for n, b, o in got)
               + (f"; {_and(dumb)} could not say" if dumb else "")
               + (f"; {_and(none)} record{'s' if len(none) == 1 else ''} none" if none else ""))
    low = [(n.split(" (")[0], b) for n, b, _ in got if b["lowered"]]      # "camera 2": its file was named above
    if low:
        one = len(low) == 1
        who = _and(n for n, _ in low)
        if all(b.get("held") is not None and b.get("rate") for _, b in low):
            shares, rates = _and(format(b["held"], ".0%") for _, b in low), _and(format(b["rate"], ".1f") for _, b in low)
            seen = (f"{shares} of {'its' if one else 'their'} frames nearly repeat the one before in a steady pattern: "
                    f"{'its picture is' if one else 'their pictures are'} new only {rates} times a second")
        else:
            seen = f"{'its' if one else 'their'} frames nearly repeat the one before in a steady pattern"
        out += f". {who[0].upper()}{who[1:]} listened no higher because {seen}"
        passed = [b for _, b, o in got if o != CANNOT]     # a camera whose beat was its own view listened in its band too
        if passed and all(b["lowered"] for b in passed):   # no camera that could say listened to the frame rate's top
            out += (f". {MAKERS} This test cannot tell which, so a beat faster than {max(b['top'] for b in passed):.1f} Hz "
                    "may have gone unheard")
    return out


def lead_camera(passing, bands):
    """The camera a several-camera T3 pass leads with (its reading's first clause, its band, its floor and the fields
    the answer carries): of the cameras that pass, the one that listened furthest, the highest top of its band
    (`beat_band`), and of those the first given (the longest track first, as the standing test gives them). A camera
    whose envelope records no band counts as listening no higher than any that does. Until 2026-11-28 (C6, a candidate)
    the reading led with the first camera that passes, and where that camera's frames were read as a cadence the
    reading's first clause said "no beat of its own between 1.5 and 4.8 Hz" of an object another camera had heard to
    24.0 Hz: 38 of the drift paper's 196 several-camera passes and 17 of the standing test's 126 (its set part). The
    other cameras' bands and floors are said after it as before (`cameras_bands`); no outcome moves."""
    top = lambda i: bands[i]["top"] if bands[i] else float("-inf")
    return max(passing, key=lambda i: (top(i), -i))


def test_beat_cameras(envs):
    """T3 from several cameras watching the object at the same time (`--flicker a.json,b.json`; 2026-11-13, IDEAS.md
    N4). A beat that is the object's own (a wingbeat, a rotor) shows from every side, so another camera that could have
    seen it must see it too. Each envelope is judged alone (`test_beat`). A beat that holds across one camera's video
    still fails T3 where another camera agrees (within flicker's HEADLINE_NEAR Hz, at 1/AGREE of its strength or more)
    or where no other camera could have seen a beat 1/AGREE as strong (its smallest beat seen). Where another camera
    could have and does not, the beat is the first camera's view, not the object's, and T3 passes on it. On the Galileo
    Project's clouds: 2.44 Hz at 5 % of the brightness in one camera, 0.8 % in another watching at the same time.
    That the envelopes are of the same moments is the caller's to make sure of: nothing here can check it.
    Whether another camera could have seen a third of the beat is asked of its floor as the envelope gives it
    (`beat_floor`), not of `smallest_beat_seen`, which `test_beat` rounds to whole per cents for the reading: the lines
    the Galileo clouds' other cameras were held to are 1.3-1.8 %, where 1.49 % read as 1 % and 1.51 % as 2 % (until
    2026-11-17; IDEAS.md N11; no outcome of the 239 Galileo objects turned on it).

    A pass says the bands the cameras listened in (`cameras_bands`; since 2026-11-17): the one the reading names is
    that of the passing camera that listened furthest (`lead_camera`; the first that passed until 2026-11-28), then
    every camera's where they differ, and why for a camera whose band was cut short. No outcome reads the band; since
    2026-11-28 which camera's floor and fields the pass carries does.

    A camera that did not listen at the beat's rate cannot take it back (IDEAS.md N20; since 2026-11-28, a candidate of
    C6): where the held beat's rate is above the top of that camera's band (`beat_band`), it neither agrees nor
    refutes, whatever its floor, and the reading says it listened only up to its top. Until then a camera counted as
    one that could have seen the beat by its floor alone, and a camera heard to 4.8 Hz took back a 9-Hz beat of
    another's; the reading said so ("but that rate is above the 4.8 Hz this camera listened to, where no beat could
    have shown") and the outcome was a pass. It met none of the drift paper's 239 objects nor of the standing test's
    173 (their held beats are at 2.2-3.0 Hz, under every other camera's top).

    A beat `flicker` gave to a camera's own track (`given_to_track`; since 2026-11-17, the maintainer's decision 13) is
    not a beat of the object's in this rule. Its camera passes, and the reading says of each such camera what was seen
    and set aside (`given_said`), whichever camera the reading leads with. Its record does not agree with another
    camera's held beat (`_strongest`), at any strength. Its camera takes such a beat back only where the held beat is
    AGREE times as strong as the one it set aside, and as its floor (`shown_floor`): under the beat given to its track
    a weaker one of the object's own is not judged, at that rate or another. Where it saw the held beat's own rate
    (within HEADLINE_NEAR) and neither agrees nor takes it back, the reading says so. So such a camera never fails T3
    by itself, never keeps another's failure, and vouches for no more than it could have shown. An envelope without
    `jittered` is read as before."""
    envs = [e for e in envs if e is not None]
    if len(envs) <= 1:
        return test_beat(envs[0] if envs else None)
    from .flicker import HEADLINE_NEAR
    bare = [_beat(e) for e in envs]                      # each camera's answer, and apart what its reading ends with
    given = [t.get("given_to_track") for t, _ in bare]
    each = [dict(t, reading=t["reading"] + (f". {given_said(g)}" if g else "") + why) for (t, why), g in zip(bare, given)]
    names = [_camera(e, i) for i, e in enumerate(envs)]
    bands = [beat_band(e) for e in envs]
    said_bands = lambda said=None, lead=None: cameras_bands(names, bands, [t["outcome"] for t in each], said,
                                                            floors=[beat_floor(e) for e in envs], lead=lead, given=given)
    aside = [i for i, g in enumerate(given) if g]

    def said_given():                                    # every camera whose beat went to its track, jitter defined once
        return "".join(f". {given_said(given[i], names[i], define=i == aside[0])}" for i in aside)
    held, views = [], []
    for i, t in enumerate(each):
        if t["outcome"] != FAIL:
            continue
        b = _strongest(envs[i])
        if b is None:
            held.append((i, "", []))
            continue
        agree, refute, silent = [], [], []
        for j, e in enumerate(envs):
            if j == i:
                continue
            o, floor, g = _strongest(e), shown_floor(e), given[j]
            near = g is not None and abs(g["hz"] - b["hz"]) <= HEADLINE_NEAR
            if o is not None and abs(o["hz"] - b["hz"]) <= HEADLINE_NEAR and o["amplitude"] >= b["amplitude"] / AGREE:
                agree.append(f"{names[j]} sees {o['hz']:.2f} Hz at {o['amplitude']:.0%}")
            elif bands[j] and b["hz"] > bands[j]["top"]:      # it did not listen at that rate: it cannot take the beat back
                silent.append(f"{names[j]} listened only up to {bands[j]['top']:.1f} Hz, under that rate, so it could not "
                              "have seen it")                 # (IDEAS.md N20; a candidate of 2026-11-28)
            elif floor is not None and floor <= b["amplitude"] / AGREE:
                at = (f"{o['amplitude']:.1%} at {o['hz']:.2f} Hz" if o is not None and abs(o["hz"] - b["hz"]) <= HEADLINE_NEAR
                      else f"{g['amplitude']:.1%} at {g['hz']:.2f} Hz, which follows its own track's jitter," if near
                      else "no beat at that rate")
                shown = (f"only a beat over {100 * floor:.1f}%, the strength of the one given to its track, would have shown"
                         if g is not None and floor == g["amplitude"] else f"a beat of {100 * floor:.1f}% would have shown")
                refute.append(f"{names[j]}, watching at the same time, sees {at} where {shown}")
            elif near:                                   # it saw that rate, following its own track, as strongly as a third
                silent.append(f"{names[j]} saw {g['amplitude']:.1%} at {g['hz']:.2f} Hz, but that beat follows its own "
                              "track's jitter and is not counted")       # of the beat: it neither agrees nor takes it back
        if agree or not refute:
            held.append((i, "; ".join((agree if agree else ["no other camera could have seen a beat a third as strong"])
                                      + silent), refute))
        else:
            views.append(f"{names[i]}'s beat at {b['hz']:.2f} Hz ({b['amplitude']:.0%} of its brightness) is its own "
                         f"view: " + "; ".join(refute))
    base = dict(test="T3", question="is its brightness free of a beat at a wingbeat's or a rotor's rate?",
                cameras=len(envs), each=[dict(camera=n, outcome=t["outcome"], reading=t["reading"],
                                              **({"given_to_track": g} if g else {}))
                                         for n, t, g in zip(names, each, given)])
    if aside:                                            # which cameras' beats went to their tracks, in the top answer too
        base["cameras_given_to_track"] = [dict(given[i], camera=names[i]) for i in aside]
    if held:
        i, why, _ = held[0]
        return dict(each[i], **{k: v for k, v in base.items() if k not in each[i]}, outcome=FAIL,
                    reading=f"{each[i]['reading']} ({names[i]}; {why})")
    if views:
        return dict(base, outcome=PASS, reading="no beat of its own: " + "; ".join(views) + said_given() + said_bands())
    passing = [i for i, t in enumerate(each) if t["outcome"] == PASS]
    if passing:
        i = lead_camera(passing, bands)
        named = (f"{bands[i]['lo']:g}", f"{bands[i]['top']:.1f}") if bands[i] else None
        return dict(each[i], **{k: v for k, v in base.items() if k not in each[i]},
                    reading=f"{bare[i][0]['reading']} ({names[i]}, of {len(envs)} cameras){said_given()}{said_bands(named, i)}")
    return dict(base, outcome=CANNOT, reading="the flicker test had no power on any camera's clip")


# ---- the verdict --------------------------------------------------------------------------------
def flat(tests):
    """The tests in order, each followed by its parts (T4's T4a and T4b)."""
    for t in tests:
        yield t
        yield from t.get("parts", ())


def strong(t):
    """Whether a test's pass can carry the verdict: T2 where it came from lines of sight (an aircraft's own track, or
    cameras'; its `source`), T4a where its tracer is at the object's own depth. T2 from the ranges is not (since
    2026-11-17): it passes a slow flier nearly as often as a drifter."""
    if t["test"] not in STRONG or t["outcome"] != PASS:
        return False
    if t["test"] == "T2":
        return t.get("source") == "lines of sight"
    return t.get("tracer_depth", "same") == "same"


def verdict(tests):
    """A strong test passing and none failing: tentative drift. Any failure: not drifting. (T3 fails only on a beat
    that holds across the video, `test_beat`.) A test with parts (T4) is judged by them: a failing part is named, and
    a passing tracer part (T4a) is the strong test. T2 is strong only from lines of sight (`strong`); where it passed
    from the ranges and no strong test did, the reason says so."""
    fails = [t for t in flat(tests) if t["outcome"] == FAIL and not t.get("parts")]
    if fails:
        return "not drifting", "; ".join(f"{t['test']}: {t['reading']}" for t in fails)
    held = [t for t in flat(tests) if strong(t)]
    if held:
        return ("consistent with wind-borne drift (tentative)",
                "passed " + ", ".join(t["test"] for t in held) + " and failed none; it names no object")
    why = "no strong test (T2 from lines of sight, or T4a with a tracer at the object's depth) passed"
    if any(t["test"] == "T2" and t["outcome"] == PASS for t in flat(tests)):
        why += ". T2 passed from the ranges, where it cannot tell a drifter from a slow flier"
    return "cannot say", why


def measure(fps, L=None, remains=None, pieces=(), delta_deg=None, comotion=None, tracer_depth="same",
            slant=None, horiz=None, own=None, bearings=None, heading_deg=None, winds=(), speeds=(10.0, 25.0, 50.0),
            air_min_kn=None, air_max_kn=None, flicker=None, seed=20261021,
            out=None, say=print, platform=None, los=None, los_sigma=(0.3, 0.1), observed_winds=None, ground_m=None,
            when=None, az_ref_err=None, sight=None, pointing_err=None, plant=None):
    """Every test the inputs allow, and the verdict. Returns a Found with fields `tests` and `verdict`. T1 and T2 come
    from the ranges (slant, horiz, own, bearings, heading_deg) or, given `platform` and `los` (`read_platform`,
    `read_los`), from the aircraft's own track and the lines of sight; or, given `sight` (`sightlines.rays`), from
    the lines of sight of cameras with their own times and places, `pointing_err` (az, el; deg) how well each
    camera's pointing is known beforehand. `fps` is read only by the inputs that are timed by a video's frames, and
    may be None without them; `when` is, by default, the mean time of rays whose times are absolute. `plant`, where
    asked for (a dict of `fliers.plant_track`'s options, which may be empty), plants fliers on the case's own geometry
    and winds, from an aircraft's lines of sight or from cameras' (`fliers.plant_track`), or from the ranges
    (`fliers.plant_line`, since 2026-12-04), and puts what T2 made of them in the field `planted_fliers`; nothing else of
    the result moves with it."""
    rng = np.random.default_rng(seed)
    track = None
    by_rays = sight is not None or (platform is not None and los is not None)
    # T1 first: the ranges, or the lines of sight, give the depression the others use
    if by_rays:
        R = sight if sight is not None else rays(platform, los, fps)
        track = (fit_track(R, los_sigma, ground_m, rng, az_ref_err=az_ref_err, pointing_err=pointing_err)
                 if len(R["t"]) >= READINGS_MIN else None)
        if when is None and track is not None:
            when = track.get("time_utc")
        t1 = test_vertical_track(track, readings=len(R["t"]))
        delta_r = track["depression_deg"] if track else None
    else:
        t1, delta_r = test_vertical(slant, horiz, own, fps)
    if delta_deg is None and delta_r is not None:
        delta_deg = delta_r
    # T4's parts before T2's fit, as when they were T1 and T2, so the random generator is drawn in the same order
    rels, accel, band, f = [], None, None, None
    if remains is not None:
        rels = [relative(remains, p, fps, rng) for p in pieces]
        f = fall(remains, fps, rng)
        if L:
            accel = (f["accel_px_s2"] / L[0], f["accel_err"] / L[0])
            if f["band_accel_px_s2"] is not None:            # the remains' own band, in the object's length
                band = dict(accel_L=f["band_accel_px_s2"] / L[0], accel_err_L=f["band_accel_err_px_s2"] / L[0],
                            accel_max_L=f["band_accel_max_px_s2"] / L[0] if f["band_accel_max_px_s2"] is not None else None)
    t4a = test_tracer(L or (1.0, 1.0), rels, delta_deg, tracer_depth, comotion)
    if remains is not None and L:
        t4a["pieces_fall_L_per_s"] = [round(fall(p, fps, rng)["rate_px_s"] / L[0], 2) for p in pieces]
    t4b = test_wreck(*(accel or (None, None)), delta_deg, band=band)
    if f is not None and f["band_range_s"] is not None:
        t4b.update(band_range_s=round(f["band_range_s"], 2), band_nugget_px=round(f["band_nugget_px"], 3),
                   band_light=f["band_light"], bootstrap_block_s=round(BLOCK / fps, 2))
    line = samples = None
    if by_rays:                                                     # T2 from the aircraft's own track, or the cameras'
        own_w = aircraft_wind(platform, fps) if sight is None else None    # cameras on the ground fly through no wind
        tw = test_wind_track(track, track_winds(track["height_m"], ground_m, winds, when, observed_winds, own_w)
                             if track else [], readings=len(R["t"]))
        if own_w:
            tw["aircraft_wind"] = dict(from_deg=round(_from(own_w["w"]), 1), speed_m_s=round(float(np.hypot(*own_w["w"])), 2),
                                       err_m_s=round(own_w["err_m_s"], 2), airspeed_kn=round(own_w["airspeed_m_s"] / KN, 1),
                                       heights_m=own_w["heights_m"], heading_turn_deg=round(own_w["heading_turn_deg"], 0),
                                       heading_offset_deg=round(own_w["heading_offset_deg"], 2),
                                       heading_offset_err_deg=own_w["heading_offset_err_deg"],
                                       heading_offset_p=own_w["heading_offset_p"],
                                       heading_offset_seen=own_w["heading_offset_seen"], fixed=own_w["fixed"])
            if own_w["heading_offset_seen"]:
                wd = own_w["w_as_displayed"]
                tw["aircraft_wind"].update(as_displayed_from_deg=round(_from(wd), 1),
                                           as_displayed_speed_m_s=round(float(np.hypot(*wd)), 2))
    else:                                                           # T2 from the ranges
        if slant is not None and horiz is not None and bearings is not None:
            line = fit_line(slant, horiz, bearings, fps, rng)
        if line is not None and heading_deg is not None and winds and own is not None:
            air_m = float(np.mean(own[1]))
            obj_m = air_m - float(t1.get("height_below_m") or 0)
            samples = wind_samples(winds, obj_m, air_m)
            tw = test_wind(line, heading_deg, samples, speeds, air_min_kn, air_max_kn)
            tw.update(object_height_m=round(obj_m, 0), aircraft_height_m=round(air_m, 0))
        elif line is not None:
            tw = dict(test="T2", question="does its motion relative to the aircraft fit the winds?", source="ranges",
                      outcome=CANNOT,
                      reading="it needs the aircraft's heading, its height (sea readings) and archived winds as well")
        else:
            tw = test_wind(None, 0.0, [])
    tests = [t1, tw, test_beat_cameras(flicker) if isinstance(flicker, (list, tuple)) else test_beat(flicker),
             test_other([t4a, t4b])]
    v, why = verdict(tests)
    fields = dict(tests=tests, verdict=v, why=why, depression_deg=delta_deg)
    if track is not None:
        fields["ground_path"] = track
    if sight is not None:
        fields["winds_when"] = when                      # the hour the model winds were read at (the rays' own, or given)
    if line is not None:
        fields["relative_line"] = {k: line[k] for k in ("speed_m_s", "speed_err_m_s", "toward_deg", "toward_err_deg",
                                                       "v_m_s", "v_err_m_s", "r0_m", "t0_frame", "chi2_dof",
                                                       "range_rms_m")}
    if plant is not None:                           # planted fliers (method sections 67, 147): what T2 could have caught here
        from . import fliers
        fields["planted_fliers"] = fliers.plant_track(
            R, track, dict(ground_m=ground_m, model=winds, when=when, observed=observed_winds, own=own_w),
            dict(sig=los_sigma, ground_m=ground_m, az_ref_err=az_ref_err, pointing_err=pointing_err), case_t2=tw,
            **dict(dict(seed=seed), **plant)) if by_rays else fliers.plant_line(
            slant, horiz, bearings, fps, line, heading_deg, samples, case_t2=tw, test_speeds=speeds, air_min_kn=air_min_kn,
            air_max_kn=air_max_kn, **dict(dict(seed=seed), **plant))
    files = []
    if out:
        p = Path(f"{out}_drift.json")
        p.write_text(json.dumps(fields, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)),
                     encoding="utf-8")
        files.append(str(p))
    result = {t["test"]: f"{t['outcome']}: {t['reading']}" for t in flat(tests)}
    result["verdict"] = f"{v}: {why}"
    no_power = [(t["test"], t["reading"]) for t in tests if t["outcome"] == CANNOT]
    return Found("drift", result, fields, no_power=no_power, files=files)


def _one_in(p):
    """A small chance as "1 in N", N in words a reader can take in (a million, or more than a million)."""
    if not p or p < 1e-6:
        return "more than a million"
    return f"{round(1 / p):,}"


def said(fields):
    L = ["\n| test | question | outcome |", "|---|---|---|"]
    for t in flat(fields["tests"]):
        L.append(f"| {t['test']} | {t['question']} | **{t['outcome']}** |")
    L.append("")
    for t in flat(fields["tests"]):
        L.append(f"{t['test']} {t['outcome']}: {t['reading']}")
    g = fields.get("ground_path")
    by_cameras = bool(g and g.get("cameras"))
    whose = "the cameras' shared azimuth reference" if by_cameras else "the display's azimuth reference"
    if by_cameras:                                # the rays came from cameras: the path in their words
        from . import sightlines
        L.extend(sightlines.said(g))
    if g and g.get("reference") != "camera":      # one azimuth reference for every ray: an aircraft's, or cameras that share one
        above = f", {g['above_ground_m']:.0f} m above the ground" if g.get("above_ground_m") is not None else ""
        if g.get("errors_from") == "the rays' own scatter":
            L.append(f"\nthe lines of sight fit better than the errors given for them allow (1 fit in "
                     f"{_one_in(g['chi2_p_low'])} would, by chance), so the errors below come from the rays' own scatter about "
                     f"the path: {g['sigma_deg'][0]:.3f} deg in azimuth, {g['sigma_deg'][1]:.3f} in depression")
        if not by_cameras:
            L.append(
                f"\nthe path from {g['readings']} lines of sight (the line of sight turned {g['los_turn_deg']:.0f} deg): "
                f"{g['speed_m_s']:.2f} m/s toward {g['toward_deg']:.1f} deg (two errors {2 * g['velocity_err_m_s']:.2f}), "
                f"climb {g['climb_m_s']:+.2f} +- {g['climb_err_m_s']:.2f} m/s, {g['height_m']:.0f} m above the sea{above}; "
                f"reduced chi-square {g['chi2_dof']:.2f}, rms {g['rms_az_deg']:.2f} deg azimuth, {g['rms_dep_deg']:.2f} "
                f"depression; {g['range_m'][0] / 1e3:.1f}-{g['range_m'][1] / 1e3:.1f} km away; the aircraft's path left a "
                f"straight line by {g['path_off_line_m']:.0f} m, the range's bound {min(g['range_bound'], 1e6):.3f} "
                f"(a factor of {math.exp(min(g['range_bound'], 20.0)):.2f}), an accelerating path over a straight one p "
                f"{g['model_p'] if g['model_p'] is None else round(g['model_p'], 3)}; {g['boots']} of {g['boots_of']:,} "
                f"resamples fitted")
        if g.get("az_reference_err_deg") is not None:
            k = g.get("az_reference_known_deg")
            known = (f"it is taken as known to {k:g} deg beforehand" if k is not None and math.isfinite(k) else
                     f"nothing is taken as known of it beforehand, so their own reading is carried ({g['az_reference_used_deg']:.2f} deg)")
            L.append(f"\n{whose}: {known}; the lines of sight themselves read it as "
                     f"{g['az_reference_fitted_deg']:+.2f} +- {g['az_reference_err_deg']:.2f} deg. A constant error of one degree "
                     f"in every azimuth moves the velocity by "
                     f"{g['az_reference_pull_m_s']:.2f} m/s and the climb by {g['az_reference_pull_climb_m_s']:.2f} m/s. The "
                     f"errors above carry it: from the rays' scatter alone, two errors of the velocity are "
                     f"{2 * g['velocity_err_rays_m_s']:.2f} m/s and the climb's error is {g['climb_err_rays_m_s']:.2f} m/s")
        elif "az_reference_err_deg" in g:
            L.append(f"\n{whose}: the lines of sight do not fix it, so the velocity and the climb are open")
    if g and g.get("time_utc") and fields.get("winds_when") == g["time_utc"]:
        L.append(f"\nthe model winds are read at the hours within one of the lines of sight's own mean time, {g['time_utc']} UTC")
    own = next((t.get("aircraft_wind") for t in fields["tests"] if t.get("aircraft_wind")), None)
    if own:
        line = (f"\nthe aircraft's own wind, from its turn of {own['heading_turn_deg']:.0f} deg: {own['speed_m_s']:.1f} m/s from "
                f"{own['from_deg']:.0f} deg +- {own['err_m_s']:.1f}, its airspeed {own['airspeed_kn']:.0f} kn")
        if own.get("heading_offset_seen"):
            line += (f". Its positions put it {abs(own['heading_offset_deg']):.1f} +- {own['heading_offset_err_deg']:.1f} deg "
                     f"{'right' if own['heading_offset_deg'] > 0 else 'left'} of its heading box (1 fit in "
                     f"{_one_in(own['heading_offset_p'])} would ask for that by chance); the box alone would give "
                     f"{own['as_displayed_speed_m_s']:.1f} m/s from {own['as_displayed_from_deg']:.0f} deg")
        elif own.get("heading_offset_p") is not None:
            line += ". Its positions ask for no offset between its heading box and its direction of flight"
        if own.get("fixed") is False:
            line += f". The turn does not fix this wind (two errors over {VELOCITY_FIX:g} m/s), and T2 does not count it"
        L.append(line)
    L.append(f"\nVERDICT: {fields['verdict']} -- {fields['why']}")
    if fields.get("planted_fliers"):
        from . import fliers
        L.extend(fliers.said(fields["planted_fliers"]))
    return L


# ---- CLI ---------------------------------------------------------------------------------------
def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", nargs="?",
                    help="the video, for its frame rate: the inputs timed by its frames need it, or --fps. Lines of "
                         "sight with their own times (--rays) and a flicker envelope (--flicker) need neither")
    ap.add_argument("--size-px", help="the object's length on the screen, px; two values (just before, smallest) "
                                      "give the range of L")
    ap.add_argument("--depression", type=float, help="the line of sight's depression, deg (from the ranges if given)")
    ap.add_argument("--remains", help="T4 (other evidence): track of the remains after a strike (frame,x,y; positions "
                                      "held on the display)")
    ap.add_argument("--pieces", help="T4a: tracks of pieces it shed, comma-separated, in the remains' frame")
    ap.add_argument("--comotion", help="T4a: the --json envelope of `mcdonald comotion` (motion against the cloud "
                                       "field)")
    ap.add_argument("--tracer-depth", choices=["same", "layer", "unknown"], default="same",
                    help="where the tracer is: shed by the object (same), the cloud it was seen inside (layer), unknown")
    ap.add_argument("--slant", help="T1/T2: slant range readings (frame,value_m[,frame_err])")
    ap.add_argument("--horizontal", help="T1/T2: horizontal range readings (frame,value_m[,frame_err])")
    ap.add_argument("--own-height", help="T1: the aircraft's height above the sea (frame,value_m)")
    ap.add_argument("--bearings", help="T2: the line of sight's true bearing (frame,value[,frame_err]) from the pointer")
    ap.add_argument("--heading", type=float, help="T2: the aircraft's true heading, deg")
    ap.add_argument("--winds", help="T2: Open-Meteo archive JSON files, comma-separated")
    ap.add_argument("--speeds", default="10,25,50", help="T2: drone airspeeds to test, m/s")
    ap.add_argument("--airspeed-kn", help="T2: the aircraft's airspeed range, min,max kn")
    ap.add_argument("--platform", help="T1/T2 from the aircraft's own track: its position per reading (frame,lat,lon,"
                                       "alt_m[,heading_deg]; decimal degrees, west and south negative)")
    ap.add_argument("--los", help="T1/T2 from the aircraft's own track: the line of sight per reading (frame,az_deg,"
                                  "dep_deg, or frame,tgt_lat,tgt_lon,tgt_elev_m the ground point the display prints; "
                                  "optionally off_right_deg,off_down_deg, the object off the boresight)")
    ap.add_argument("--los-sigma", default="0.3,0.1", help="the lines of sight's errors a priori, azimuth,depression deg")
    ap.add_argument("--az-ref-err", type=float, metavar="DEG",
                    help="how well the display's azimuth reference (its true north) is known, deg: an error every line "
                         "of sight shares. By default the azimuth error of --los-sigma; inf leaves it to the lines of "
                         "sight themselves")
    ap.add_argument("--rays", help="T1/T2 from cameras with their own clocks, no video needed: a line of sight per row "
                                   "(a time t_s, t_unix_s or time_utc; camera, its name; az_deg; el_deg or dep_deg; and "
                                   "the camera's place lat,lon,alt_m, there or in --cameras). Several cameras may read "
                                   "at the same instant")
    ap.add_argument("--cameras", help="with --rays: the cameras' places, a row each (camera,lat,lon,alt_m)")
    ap.add_argument("--pointing-err", metavar="AZ,EL",
                    help="with --rays: how well each camera's pointing is known, deg in azimuth and in elevation: a "
                         "constant error of its own, which its lines of sight share. By default the errors of "
                         "--los-sigma; inf leaves an angle to the lines of sight themselves")
    ap.add_argument("--reference", choices=["camera", "shared"],
                    help="with --rays: camera (the default), each camera has its own pointing error; shared, every "
                         "camera's azimuth rests on one reference (--az-ref-err), as an aircraft's display's does")
    ap.add_argument("--obs-winds", help="T2 from the track: observed winds (source,height_m above the sea,from_deg,"
                                        "speed_m_s), e.g. a METAR, a sounding")
    ap.add_argument("--ground-m", type=float, help="the ground's height above the sea under the object, m")
    ap.add_argument("--when", help="the time of the clip (ISO, UTC): the model winds' hours within one of it. By "
                                   "default the mean time of --rays, where their times are unix or ISO times")
    ap.add_argument("--flicker", help="T3: the --json envelope of `mcdonald flicker` on the object; several, "
                                      "comma-separated, from cameras watching it at the same time")
    from . import fliers
    fliers.options(ap)                              # --plant and its options (method section 67)
    ap.add_argument("--fps", type=float, help="frames per second (default: the video's)")
    ap.add_argument("--out", metavar="PREFIX", help="write <PREFIX>_drift.json")
    ap.add_argument("--json", action="store_true", help="print the envelope as JSON on stdout")
    args = ap.parse_args()
    with said_to_stderr(args.json) as lines:
        found = _main(args)
    if args.json:
        emit(found.envelope("drift", inputs_of(args), None, said=lines))
    return 0


def _series(path, value=("value_m", "value", "m")):
    return read_series(path, value) if path else None


def _main(args):
    from . import fliers
    fps = args.fps
    if args.video is not None:                      # the video gives the frame rate, and nothing else
        from .forensics import resolve
        video, tag, _ = resolve(args.video)
        args.video = str(video)
        if fps is None:
            from .clip import probe
            fps = float(probe(video)["fps"])
    by_frame = [o for o in ("remains", "pieces", "slant", "horizontal", "own_height", "bearings", "platform", "los")
                if getattr(args, o)]
    if fps is None and by_frame:
        raise SystemExit("give the video, or --fps: " + ", ".join("--" + o.replace("_", "-") for o in by_frame)
                         + (" is" if len(by_frame) == 1 else " are") + " timed by its frames")
    L = None
    if args.size_px:
        v = [float(x) for x in args.size_px.split(",")]
        L = (v[0], min(v))
    remains = read_track(args.remains) if args.remains else None
    pieces = [read_track(p) for p in args.pieces.split(",")] if args.pieces else []
    comot = json.loads(Path(args.comotion).read_text(encoding="utf-8")) if args.comotion else None
    bearings = read_series(args.bearings, ("value", "bearing_deg", "value_deg"), ("err_deg", "err"), 0.1) \
        if args.bearings else None
    winds = args.winds.split(",") if args.winds else []
    amin = amax = None
    if args.airspeed_kn:
        amin, amax = (float(x) for x in args.airspeed_kn.split(","))
    if bool(args.platform) != bool(args.los):
        raise SystemExit("--platform and --los go together")
    if args.platform and (args.slant or args.horizontal):
        raise SystemExit("T1/T2 come from the ranges or from the aircraft's own track, not both")
    if args.rays and (args.platform or args.slant or args.horizontal):
        raise SystemExit("T1/T2 come from the ranges, from the aircraft's own track or from cameras' lines of sight "
                         "(--rays): one of the three")
    if (args.cameras or args.pointing_err or args.reference) and not args.rays:
        raise SystemExit("--cameras, --pointing-err and --reference go with --rays")
    sight = pointing = None
    if args.rays:
        from . import sightlines
        try:
            sight = sightlines.rays(sightlines.read_sightlines(
                args.rays, sightlines.read_cameras(args.cameras) if args.cameras else None), args.reference or "camera")
        except (KeyError, ValueError) as ex:
            raise SystemExit(f"--rays: {ex}")
        if args.pointing_err:
            pointing = tuple(float(x) for x in args.pointing_err.split(","))
            if len(pointing) != 2:
                raise SystemExit("--pointing-err takes two numbers: azimuth,elevation in degrees")
    observed = read_rows(args.obs_winds) if args.obs_winds else None
    own = read_series(args.own_height, ("value_m", "value"), ("err_m", "err"), 10.0) if args.own_height else None
    found = measure(fps, L, remains, pieces, args.depression, comot, args.tracer_depth, _series(args.slant),
                    _series(args.horizontal), own, bearings, args.heading, winds,
                    tuple(float(x) for x in args.speeds.split(",")), amin, amax,
                    _flickers(args.flicker), out=args.out,
                    platform=read_platform(args.platform) if args.platform else None,
                    los=read_los(args.los) if args.los else None,
                    los_sigma=tuple(float(x) for x in args.los_sigma.split(",")), observed_winds=observed,
                    ground_m=args.ground_m, when=args.when, az_ref_err=args.az_ref_err, sight=sight,
                    pointing_err=pointing, plant=fliers.asked(args))
    print("\n".join(said(found.fields)))
    return found


if __name__ == "__main__":
    raise SystemExit(main())
