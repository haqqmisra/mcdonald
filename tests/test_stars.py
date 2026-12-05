"""Does `mcdonald stars` measure a point against the stars, and say NO POWER where there are no stars?

Drawn star fields (method sections 104 and 105): forty stars, 2.2 px across at half their peak, on a noisy sky, filmed by
a hand that shakes (a few pixels to 15 px at 1-2 Hz, and a slow walk), zooms 3 % and turns 0.6 degrees over five
seconds, through a lens with a radial term (k1 0.03), with a point that crosses the sky at 13 px a second. The point's
rate comes back within twice its stated error, it MOVES, and every star followed two seconds or more HOLDS STILL; the
lens's term, the zoom and the turn come back; a field drawn with no lens term is not given one. The point hidden twice
and a star hidden for a second are taken up again: one track each. Noise alone, and a lone light on noise (a phone's
picture of one bright point with nothing else in the sky), have NO POWER: too few stars. Ten stars are too few to
say a point moves at 1 in 20, and the stage says so. Through x264 at CRF 28 the same, and the command on a drawn
video file, with --at, --track, --fov and --json. A bright sky is said not to be a night sky.

    python3 tests/test_stars.py        # or: pytest tests/

No video data needed; the codec checks need an ffmpeg with libx264 and say so where there is none.
"""
import csv
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald import stars  # noqa: E402

FAIL = []
W, H, FPS = 480, 272, 25.0
MOVER = (12.0, -5.0)                     # px/s across the sky: 13 px/s


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}", flush=True)
    if not cond:
        FAIL.append(label)
    return cond


class Frames:
    """A drawn clip as the stage reads one: grey(n), the frames' numbers, their size and rate."""

    def __init__(self, frames, fps=FPS):
        self._f = frames
        self.n0, self.n1 = min(frames), max(frames)
        self.H, self.W = next(iter(frames.values())).shape
        self.fps = fps

    def grey(self, n):
        return self._f[n]


def distort(u, k1):
    """The lens's radial term put in: the z that `stars.undistort` takes to u."""
    o, rho2 = complex(W / 2, H / 2), (W * W + H * H) / 4.0
    u = np.asarray(u, complex)
    z = u.copy()
    for _ in range(25):
        z = o + (u - o) / (1 + k1 * np.abs(z - o) ** 2 / rho2)
    return z


def draw(n=125, nstars=40, mover=MOVER, shake=15.0, zoom=0.03, turn_deg=0.6, k1=0.03, noise=2.0, seed=1, sky=20.0,
         mover_amp=60.0, hide=(), hide_star=None, lone=None, inside=False):
    """(clip, the mover's picture place per frame, each star's picture places {star: {frame: (x, y)}}). The sky is the
    first frame's undistorted pixels; frame k shows it zoomed by 1 + zoom t/T and turned by turn_deg t/T about the
    picture's centre, shifted by the hand, then through the lens. `hide`: frames the mover is not drawn on; `hide_star`
    (star, frames); `lone`: a single bright point that only the hand moves, and no stars (nstars=0); `inside`: the
    stars drawn where the hand keeps them in the picture."""
    rng = np.random.default_rng(seed)
    s = (rng.uniform(-50, W + 50, nstars) + 1j * rng.uniform(-30, H + 30, nstars) if not inside else
         rng.uniform(60, W - 60, nstars) + 1j * rng.uniform(50, H - 50, nstars))
    amp = rng.uniform(25, 140, nstars)
    m0 = complex(W * 0.3, H * 0.6)
    t = np.arange(n) / FPS
    walk = np.cumsum(rng.normal(0, 0.6, (n, 2)), 0)
    sx = shake * np.sin(2 * math.pi * 1.3 * t) + 2 * walk[:, 0]
    sy = 0.6 * shake * np.sin(2 * math.pi * 2.1 * t + 1) + 2 * walk[:, 1]
    yy, xx = np.mgrid[:H, :W]
    sig = 2.2 / 2.3548
    cen = complex(W / 2, H / 2)
    frames, truth, seen = {}, {}, {}
    for k in range(n):
        q = (1 + zoom * t[k] / t[-1]) * np.exp(1j * math.radians(turn_deg) * t[k] / t[-1])
        c = complex(sx[k], sy[k])
        g = sky + rng.normal(0, noise, (H, W))
        pos = distort(q * (s - cen) + cen + c, k1)
        draw_ = [(z, a, j) for j, (z, a) in enumerate(zip(pos, amp)) if not (hide_star and j == hide_star[0] and k + 1 in hide_star[1])]
        if mover is not None:
            mp = distort(q * (m0 + complex(*mover) * t[k] - cen) + cen + c, k1)
            truth[k + 1] = (float(mp.real), float(mp.imag))
            if k + 1 not in hide:
                draw_.append((mp, mover_amp, -1))
        if lone is not None:
            lp = complex(*lone) + c
            truth[k + 1] = (float(lp.real), float(lp.imag))
            draw_.append((lp, 220.0, -1))
        for z, a, j in draw_:
            if -8 < z.real < W + 8 and -8 < z.imag < H + 8:
                x0, y0 = int(z.real), int(z.imag)
                ys, xs = slice(max(0, y0 - 6), min(H, y0 + 7)), slice(max(0, x0 - 6), min(W, x0 + 7))
                g[ys, xs] += a * np.exp(-0.5 * ((xx[ys, xs] - z.real) ** 2 + (yy[ys, xs] - z.imag) ** 2) / sig ** 2)
                if j >= 0:
                    seen.setdefault(j, {})[k + 1] = (float(z.real), float(z.imag))
        frames[k + 1] = g.astype(np.float32)
    return Frames(frames), truth, seen


def coded(clip, crf=28):
    """The clip's frames through libx264 (`planted.encoded`) and back, or None with no libx264."""
    from mcdonald import planted
    fr = sorted(clip._f)
    out = planted.encoded(np.stack([np.clip(np.round(clip._f[n]), 0, 255).astype(np.uint8) for n in fr]),
                          dict(rate="25", gop=50, bframes=2, crf=crf))
    return None if out is None else Frames({n: out[i].astype(np.float32) for i, n in enumerate(fr)})


def verdicts(F, skip=()):
    """Each track followed CONTROL_S or longer, judged against the others: {verdict: count}."""
    got = {}
    for T in F.tracks:
        if T.id in skip or not stars.followed(F, T):
            continue
        v = stars.judge(F, T, {T.id})["verdict"]
        got[v] = got.get(v, 0) + 1
    return got


def mover_track(F, truth, n=10):
    i = F.ns.index(n)
    x, y = truth[n]
    return stars._object(F, at=(x, y, n))[0]


# ---------------------------------------------------------------- the points on a frame
def test_points_and_their_centres():
    """Thirty stars at known places to a fraction of a pixel are found, each to within a tenth of a pixel or so; a
    defocused disc 20 px across is one point, not a dozen; noise alone gives none."""
    print("\nstars: the points on one frame, their centres")
    rng = np.random.default_rng(3)
    yy, xx = np.mgrid[:H, :W]
    g = 20 + rng.normal(0, 2.0, (H, W))
    true = rng.uniform(20, W - 20, 30) + 1j * rng.uniform(20, H - 20, 30)
    sig = 2.2 / 2.3548
    for z, a in zip(true, rng.uniform(30, 150, 30)):
        g += a * np.exp(-0.5 * ((xx - z.real) ** 2 + (yy - z.imag) ** 2) / sig ** 2)
    P = stars.points(g)
    found = P[:, 0] + 1j * P[:, 1]
    miss = np.array([np.abs(found - z).min() for z in true])
    check(len(P) == 30 and (miss < 0.5).all(), "every star is found, and nothing else", f"{len(P)} points for 30 stars")
    rms = float(np.sqrt(np.mean(miss ** 2)))
    check(rms < 0.12, "their centres to about a tenth of a pixel", f"{rms:.3f} px rms")
    disc = 20 + rng.normal(0, 2.0, (H, W)) + 120.0 * (np.hypot(xx - 200.3, yy - 130.7) < 10)
    D = stars.points(disc)
    check(len(D) == 1 and abs(D[0, 0] - 200.3) < 0.5 and abs(D[0, 1] - 130.7) < 0.5,
          "a defocused disc 20 px across is one point, at its centre", f"{len(D)} points" + (f" at ({D[0, 0]:.2f}, {D[0, 1]:.2f})" if len(D) else ""))
    N = stars.points(20 + rng.normal(0, 2.0, (H, W)))
    check(len(N) == 0, f"noise alone gives no point above {stars.K_POINT:g} times its own floor", f"{len(N)} points")


# ---------------------------------------------------------------- a mover on a shaken field
def test_a_mover_against_a_shaken_zooming_field():
    """The point crossing at 13 px a second, named by a place on frame 10: its rate within twice its error, toward the
    right direction, MOVES; every star HOLDS STILL; the lens's term, the zoom and the turn as drawn."""
    print("\nstars: a point crossing a shaken, zooming, turning field through a lens")
    clip, truth, _ = draw()
    F = stars.field(clip, procs=0)
    x, y = truth[10]
    f = stars.measure(clip, at=(x, y, 10), procs=0)
    o = f.fields["object"]
    want = math.hypot(*MOVER)
    check(f.fields["verdict"] == "MOVES", "the point MOVES against the stars", f"{f.fields['verdict']}: {f.fields['finding']}")
    check(abs(o["rate_px_s"] - want) <= 2 * o["err_px_s"], "its rate within twice its stated error",
          f"{o['rate_px_s']:.3f} ± {o['err_px_s']:.3f} px/s, drawn {want:.3f}")
    d = math.degrees(math.atan2(MOVER[0], -MOVER[1])) % 360
    check(abs((o["direction_deg"] - d + 180) % 360 - 180) < 1.0, "toward the direction drawn", f"{o['direction_deg']:.2f} deg, drawn {d:.2f}")
    T = mover_track(F, truth)
    got = verdicts(F, skip={T.id})
    check(got and set(got) == {"HOLDS STILL"}, "every star followed two seconds or more holds still with the others", str(got))
    lt = F.k1_test
    check(lt.get("kept") and abs(F.k1 - 0.03) < 0.003, "the lens's radial term, as drawn", f"k1 {F.k1:.4f} (drawn 0.03): {lt}")
    z0, z1 = f.fields["zoom_range"]
    t0, t1 = f.fields["turn_range_deg"]
    check(abs(z0 - 1.0) < 0.002 and abs(z1 - 1.03) < 0.003, "the picture's zoom, 1 to 1.03", f"{z0:.4f} to {z1:.4f}")
    check(abs(t0) < 0.05 and abs(t1 - 0.6) < 0.05, "and its turn, 0 to 0.6 degrees", f"{t0:+.3f} to {t1:+.3f}")
    r = [stars.rate_of(F, S) for S in F.tracks if S.id != T.id and stars.followed(F, S)]
    ratio = float(np.median([x["rate_px_s"] / x["err_px_s"] for x in r]))
    check(0.6 < ratio < 2.0, "the stars' rates are as large as their stated errors make them (a 2-D rate over its error: "
          "1.18 at the median)", f"{ratio:.2f} at the median, over {len(r)} stars")


def test_no_lens_term_where_none_was_drawn():
    """The same field drawn with no radial term: none is found, or one too small to matter."""
    print("\nstars: no lens term where none was drawn")
    clip, truth, _ = draw(k1=0.0, seed=6)
    F = stars.field(clip, procs=0)
    check(abs(F.k1) < 0.003, "the radial term is none, or under a tenth of the one drawn before", f"k1 {F.k1:+.4f}: {F.k1_test}")


def test_gaps_are_bridged():
    """The point hidden on frames 40-54 and 80-90, a star hidden for a second: each is one track again, and the point's
    rate is right."""
    print("\nstars: tracks carried across gaps")
    hide = set(range(40, 55)) | set(range(80, 91))
    clip, truth, seen = draw(hide=hide, seed=2)
    inner = [j for j, at in seen.items() if len(at) == 125 and all(20 < x < W - 20 and 20 < y < H - 20 for x, y in at.values())]
    j = max(inner, key=lambda j: abs(complex(*seen[j][1]) - complex(*truth[1])))     # in the picture throughout, away from the point
    gone = set(range(50, 75))
    clip2, truth2, seen2 = draw(hide=hide, seed=2, hide_star=(j, gone))
    F = stars.field(clip2, procs=0)
    T = mover_track(F, truth2)
    r = stars.rate_of(F, T)
    want = math.hypot(*MOVER)
    check(len(T.pieces) >= 3 and min(T.z) <= 3 and max(T.z) >= len(F.ns) - 3,
          "the point, hidden twice, is one track from the first frames to the last", f"{len(T.pieces)} pieces, frames {F.ns[min(T.z)]}-{F.ns[max(T.z)]}")
    check(r is not None and abs(r["rate_px_s"] - want) <= 2 * r["err_px_s"], "and its rate is right",
          r and f"{r['rate_px_s']:.3f} ± {r['err_px_s']:.3f} px/s")
    n = 20
    S = stars._object(F, at=(*seen2[j][n], n))[0]
    check(S is not None and len(S.pieces) >= 2 and any(F.ns[i] < 50 for i in S.z) and any(F.ns[i] > 74 for i in S.z),
          "a star hidden for a second is taken up again", S and f"{len(S.pieces)} pieces, frames {F.ns[min(S.z)]}-{F.ns[max(S.z)]}")


# ---------------------------------------------------------------- no power
def test_no_stars_no_power():
    """Noise alone under the same hand; and one bright point the hand moves, with nothing else in the sky (a phone held
    at a lone light), named by its track: NO POWER, too few stars."""
    print("\nstars: no stars, no power")
    clip, _, _ = draw(nstars=0, mover=None)
    f = stars.measure(clip, procs=0)
    check(f.no_power and "too few stars" in f.no_power[0][1] and f.fields["at_once"] < stars.MIN_CONTROLS + 1,
          "noise alone: no power, too few stars", f"{f.no_power}; {f.fields['at_once']} followed at once")
    clip, truth, _ = draw(nstars=0, mover=None, lone=(240.0, 130.0), seed=4)
    f = stars.measure(clip, track=truth, procs=0)
    check(f.fields["verdict"] == "NO POWER" and f.no_power and "too few stars" in f.fields["finding"],
          "a lone light, named by its track: no power, too few stars", f"{f.fields['verdict']}: {f.fields['finding']}")


def test_few_stars_cannot_say_it_moves():
    """Ten stars: the point is faster than all of them but, with ten, a star is fastest one time in eleven, so the
    stage cannot say it moves at 1 in 20, and says why."""
    print("\nstars: too few stars to say it moves at 1 in 20")
    clip, truth, _ = draw(nstars=10, seed=5, shake=6.0, inside=True)
    F = stars.field(clip, procs=0)
    T = mover_track(F, truth)
    j = stars.judge(F, T, {T.id})
    check(j["verdict"] == "CANNOT TELL" and "19 stars are needed" in (j["why"] or ""),
          "CANNOT TELL: 19 stars are needed to say it at 1 in 20", f"{j['verdict']}: {j['why']} ({j['controls']} controls)")


# ---------------------------------------------------------------- through a codec
def test_through_a_codec():
    """The shaken field and the noise through x264 at CRF 28: the point still MOVES at its rate, every star holds still,
    and the noise has no power."""
    print("\nstars: through x264 at CRF 28")
    from mcdonald import planted
    if not planted.has_x264():
        print("  SKIP  this ffmpeg has no libx264")
        return
    clip, truth, _ = draw(seed=7)
    enc = coded(clip)
    if not check(enc is not None, "the frames went through libx264"):
        return
    F = stars.field(enc, procs=0)
    T = mover_track(F, truth)
    j = stars.judge(F, T, {T.id})
    r = j["rate"]
    want = math.hypot(*MOVER)
    check(j["verdict"] == "MOVES" and abs(r["rate_px_s"] - want) <= 2 * r["err_px_s"],
          "the point MOVES, its rate within twice its error", f"{j['verdict']}: {r['rate_px_s']:.3f} ± {r['err_px_s']:.3f} px/s, drawn {want:.3f}")
    got = verdicts(F, skip={T.id})
    check(got and set(got) == {"HOLDS STILL"}, "every star holds still", str(got))
    noise, _, _ = draw(nstars=0, mover=None, seed=8)
    enc = coded(noise)
    f = stars.measure(enc, procs=0)
    check(f.no_power and "too few stars" in f.no_power[0][1], "noise through the codec: no power", str(f.no_power))


def test_a_bright_picture_is_said():
    """The same stars on a sky of 120 grey levels (a daytime or thermal picture, whose points are seldom stars): the
    case says the picture is not a night sky, and on the dark sky it does not."""
    print("\nstars: a picture that is not a night sky is said to be one")
    note = "not a night sky"
    clip, _, _ = draw(n=60, sky=120.0, seed=11)
    f = stars.measure(clip, procs=0)
    check(any(note in n for n in f.notes) and f.fields["median_grey"] > stars.NIGHT,
          "a sky of 120 grey levels: the note", f"median grey {f.fields['median_grey']:.0f}; {f.notes}")
    clip, _, _ = draw(n=60, seed=11)
    f = stars.measure(clip, procs=0)
    check(not any(note in n for n in f.notes), "a sky of 20: no note", f"median grey {f.fields['median_grey']:.0f}")


# ---------------------------------------------------------------- the plate solve's hook
def test_the_plate_solve_is_a_hook():
    """No solver here: `plate` gives None, and a solver given is handed the map and the frame's size."""
    print("\nstars: the plate solve is a hook (IDEAS F53)")
    m = [(10.0, 20.0, 300.0), (100.0, 50.0, 200.0)]
    check(stars.plate(m, W, H) is None, "with no solver, no plate solve")
    got = stars.plate(m, W, H, solver=lambda a, w, h: dict(k_px_per_rad=float(w), n=len(a)))
    check(got == {"k_px_per_rad": float(W), "n": 2}, "a solver given is called with the map and the frame's size", str(got))


# ---------------------------------------------------------------- the command
def _video(clip, path):
    raw = np.stack([np.clip(np.round(clip._f[n]), 0, 255).astype(np.uint8) for n in sorted(clip._f)])
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{clip.W}x{clip.H}",
                    "-framerate", "25", "-i", "-", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(path)],
                   input=raw.tobytes(), check=True)


def test_the_command():
    """`mcdonald stars` on a drawn video file: --at and --json give the verdict and the files; --track gives the same;
    --fov gives degrees a second at k = (W / 2) / tan(fov / 2); a clip of noise exits with no power."""
    print("\nstars: the command")
    from mcdonald import planted
    if not planted.has_x264():
        print("  SKIP  this ffmpeg has no libx264")
        return
    with tempfile.TemporaryDirectory() as td:
        clip, truth, _ = draw(seed=9)
        video = Path(td) / "drawn.mp4"
        _video(clip, video)
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent.parent / "src"), MCDONALD_HOME=td, TMPDIR=td)
        env.pop("MCDONALD_CATALOG", None)
        env.pop("MCDONALD_CASES", None)

        def run(*args):
            p = subprocess.run([sys.executable, "-m", "mcdonald.cli", "stars", str(video), *args, "--json"], capture_output=True,
                               env=env, encoding="utf-8", errors="replace")
            try:
                return p.returncode, json.loads(p.stdout), p.stderr
            except ValueError:
                return p.returncode, None, p.stderr
        x, y = truth[10]
        rc, d, err = run("--at", f"{x:.1f},{y:.1f}@10", "--out", str(Path(td) / "at"), "--fov", "40")
        if not check(d is not None, "--json gives one object on stdout", err[-300:]):
            return
        res = d["results"]
        o = res.get("object") or {}
        check(rc == 0 and res.get("verdict") == "MOVES", "the point MOVES", f"exit {rc}, {res.get('verdict')}: {res.get('finding')}")
        k = (W / 2.0) / math.tan(math.radians(20.0))
        check(o.get("rate_deg_s") is not None and abs(o["rate_deg_s"] - math.degrees(o["rate_px_s"] / k)) < 1e-9,
              "--fov 40: degrees a second at k = (W / 2) / tan(20 deg)", f"{o.get('rate_deg_s')} deg/s")
        names = {Path(f).name for f in d["files"]}
        want = {"drawn_stars_field.csv", "drawn_stars_tracks.csv", "drawn_stars_map.csv", "drawn_stars_object.csv", "drawn_stars.png"}
        check(want <= names and all(Path(f).exists() for f in d["files"]), "the field, the tracks, the map, the object's path and "
              "the figure are written", ", ".join(sorted(names)))
        with open(Path(td) / "at" / "drawn_stars_object.csv", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        check(len(rows) >= 100 and {"frame", "t_s", "x_px", "y_px", "sky_x_px", "sky_y_px"} <= set(rows[0]),
              "the object's path: its place in the picture and against the stars, frame by frame", f"{len(rows)} rows")
        trk = Path(td) / "track.csv"
        with open(trk, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["frame", "x", "y"])
            for n, (a, b) in truth.items():
                w.writerow([n, f"{a:.2f}", f"{b:.2f}"])
        rc2, d2, err2 = run("--track", str(trk), "--out", str(Path(td) / "track"))
        o2 = (d2 or {}).get("results", {}).get("object") or {}
        check(d2 is not None and d2["results"]["verdict"] == "MOVES" and abs(o2.get("rate_px_s", 0) - o["rate_px_s"]) < 3 * o["err_px_s"],
              "the same point named by its track: the same verdict and rate", f"{o2.get('rate_px_s')} against {o.get('rate_px_s')}")
        noise, _, _ = draw(nstars=0, mover=None, seed=10)
        video = Path(td) / "noise.mp4"
        _video(noise, video)
        rc3, d3, _ = run("--out", str(Path(td) / "noise"))
        from mcdonald.clip import EXIT_NOTHING
        check(rc3 == EXIT_NOTHING and d3 is not None and d3["no_power"] and "too few stars" in d3["error"],
              "noise: exit code 5, no power, too few stars", f"exit {rc3}: {d3 and d3['error']}")


def test_run_asks_the_stars_on_a_dark_sky():
    """`stars` as a stage of `run` (the amateur handoff's decision 7, Jacob 2026-11-22; method section 118): on a drawn
    dark star field with a point crossing it, in a file Apple's software wrote (a phone's copy), given with the point's
    track, `run` asks the stars where the layers step gave the object no rate against the background and the picture's
    grey level is under NIGHT. The stage is recorded with its own command, the point MOVES against the stars, and the
    report's row of the object's motion answers Yes from them. The same field drawn bright (a picture over NIGHT), the
    same dark field in a file no phone or consumer program wrote (a sensor's), and the stage skipped give no stars stage."""
    print("\nstars: a stage of run, on a dark sky")
    from mcdonald import planted
    if not planted.has_x264():
        print("  SKIP  this ffmpeg has no libx264")
        return
    only = ["ingest", "symbology", "track", "layers", "stars", "kinematics", "report"]
    home = os.environ.get("MCDONALD_HOME")
    with tempfile.TemporaryDirectory() as td:
        os.environ["MCDONALD_HOME"] = td
        try:
            _run_asks(td, only)
        finally:
            if home is None:
                os.environ.pop("MCDONALD_HOME", None)
            else:
                os.environ["MCDONALD_HOME"] = home


def _run_asks(td, only):
    """The test above, in a folder of its own as MCDONALD_HOME."""
    from mcdonald import stages
    clip, truth, _ = draw(seed=9, shake=30.0)          # a hand that shakes 30 px: the layers step finds no consensus a second
    plain = Path(td) / "plain.mp4"
    _video(clip, plain)
    video = Path(td) / "night.mov"                     # as Apple's software writes a phone's copy: a consumer camera's video
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(plain), "-c", "copy", "-metadata:s:v:0",
                    "handler_name=Core Media Video", str(video)], check=True)
    trk = Path(td) / "track.csv"
    trk.write_text("frame,x,y\n" + "".join(f"{n},{x:.2f},{y:.2f}\n" for n, (x, y) in truth.items()))
    case, _, files = stages.run_case(str(video), track=str(trk), workdir=str(Path(td) / "frames"), out=str(Path(td) / "case"),
                                     only=only, say=lambda *a: None, procs=0)
    lay = case.stages.get("layers") or {}
    st = case.stages.get("stars")
    check(lay and case.rate()[1] != "against the background" and st is not None,
          "the layers step gave no rate against the background on a dark sky, and run asked the stars",
          f"layers rate {case.rate()}; stages {list(case.stages)}")
    if st is None:
        return
    f = st["fields"]
    check(f["verdict"] == "MOVES" and f["median_grey"] < stars.NIGHT and abs(f["object"]["rate_px_s"] - 13.0) < 3 * f["object"]["err_px_s"] + 0.5
          and any(c.startswith("mcdonald stars ") and "--track" in c for c in case.commands) and not st["needs"],
          "the point MOVES against the stars at about its drawn 13 pixels a second; the stage's own command is recorded, and its "
          "need of a scale is left to the scale step", f"{f['verdict']}, {f['object'].get('rate_px_s')}, grey {f['median_grey']:.1f}")
    rows = {r["key"]: r for r in case.checklist()}
    check(rows["moves"]["answer"] == "Yes" and rows["moves"]["stage"] == "stars" and "against the stars" in rows["moves"]["said"]
          and "Against the stars, which show the camera's own motion" in case.bottom_line()
          and any(str(x).endswith("night_stars_object.csv") for x in files),
          "the report's row of the object's motion answers from the stars, and the bottom line says what they found",
          rows["moves"]["said"])
    skipped, _, _ = stages.run_case(str(video), track=str(trk), workdir=str(Path(td) / "frames"), out=str(Path(td) / "skip"),
                                    only=[s for s in only if s != "stars"], say=lambda *a: None, procs=0)
    bright = {n: g + 70.0 for n, g in clip._f.items()}
    lit0, lit = Path(td) / "lit.mp4", Path(td) / "lit.mov"
    _video(Frames(bright), lit0)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(lit0), "-c", "copy", "-metadata:s:v:0",
                    "handler_name=Core Media Video", str(lit)], check=True)
    day, _, _ = stages.run_case(str(lit), track=str(trk), workdir=str(Path(td) / "frames_lit"), out=str(Path(td) / "lit"),
                                only=only, say=lambda *a: None, procs=0)
    sensor, _, _ = stages.run_case(str(plain), track=str(trk), workdir=str(Path(td) / "frames_plain"), out=str(Path(td) / "plain"),
                                   only=only, say=lambda *a: None, procs=0)
    check("stars" not in skipped.stages and "stars" not in day.stages and "layers" in day.stages and "stars" not in sensor.stages
          and not sensor.consumer() and case.consumer(),
          "with the stage left out, on the same field drawn bright (grey over NIGHT), and on the same dark field in a file that "
          "no phone or consumer program wrote (a sensor's: ffmpeg alone), run asks no stars",
          f"{list(skipped.stages)}; {list(day.stages)}; {list(sensor.stages)}")


def _phone_copy(clip, td, name):
    """A drawn clip written as Apple's software writes a phone's copy (a consumer camera's video): its path."""
    plain = Path(td) / f"{name}.mp4"
    _video(clip, plain)
    video = Path(td) / f"{name}.mov"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(plain), "-c", "copy", "-metadata:s:v:0",
                    "handler_name=Core Media Video", str(video)], check=True)
    return video


def test_the_stars_k_goes_to_the_scale_step():
    """B4 29 (Jacob, 2026-11-28: "0.6.x, in the order 29, 24, AM26"; method section 143): where `run` asks the stars and
    they are named, the scale step takes their k -- a measurement, said as the stars', its error carried -- and the
    kinematics stage takes the object's rate against the stars on the sky as its angular rate, not its rate in the
    picture over k, which a camera that turns makes the camera's and the object's together. A drawn clip of the real
    sky over Leo, 40 degrees across on 640 x 360 (k 879.2 px a radian), the camera turning 3.2 degrees over 3 s in a hand
    that shakes it by 2 degrees, a point crossing at 1.5 degrees a second, in a phone's copy: k within 0.5 % and three of its stated errors, the field of view
    40 degrees, omega 1.5 degrees a second (its rate in the picture over k is not), the four unknowns' k constrained by
    the stars, the conclusion "range needed" with the rate on the sky, and the real-speed row's need only the distance.
    A field of view given wins and is set beside the stars' k; the distance given afterwards (`add_known`) gives omega
    times it."""
    print("\nstars: the stars' k goes to the scale step (B4 29)")
    from mcdonald import planted, stages, report as rp
    if not planted.has_x264():
        print("  SKIP  this ffmpeg has no libx264")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_sky import drawn_clip
    only = ["ingest", "symbology", "track", "layers", "stars", "scale", "kinematics", "report"]
    home = os.environ.get("MCDONALD_HOME")
    with tempfile.TemporaryDirectory() as td:
        os.environ["MCDONALD_HOME"] = td
        try:
            clip, truth, _, poses = drawn_clip(shake=2.0)     # a hand that shakes: the layers step finds no background
            video = _phone_copy(clip, td, "leo")
            trk = Path(td) / "track.csv"
            trk.write_text("frame,x,y\n" + "".join(f"{n},{x:.2f},{y:.2f}\n" for n, (x, y) in truth.items()))
            case, _, files = stages.run_case(str(video), track=str(trk), workdir=str(Path(td) / "frames"),
                                             out=str(Path(td) / "case"), only=only, say=lambda *a: None, procs=0)
            sf = (case.stages.get("scale") or {}).get("fields") or {}
            kf = (case.stages.get("kinematics") or {}).get("fields") or {}
            p = ((case.stages.get("stars") or {}).get("fields") or {}).get("plate") or {}
            if not check(p.get("solved") and sf.get("k_px_per_rad"), "run asked the stars, they were named, and the scale step has a k",
                         f"stages {list(case.stages)}; plate {p.get('solved')} {p.get('why') or ''}; k {sf.get('k_px_per_rad')}"):
                return
            k_true = poses[1].f
            dk = sf["k_px_per_rad"] / k_true - 1
            check(sf["k_from"].startswith(stages.STARS_K) and abs(dk) < 0.005 and abs(dk) <= 3 * sf["k_share"]
                  and abs(sf["fov_deg"] - 40.0) < 0.3 and "stars_k" in sf,
                  "k from the stars: as drawn, within 0.5 % and three of its stated errors, and the field of view 40 degrees",
                  f"{sf['k_px_per_rad']:.2f} against {k_true:.2f} ({100 * dk:+.3f} %, stated {100 * sf['k_share']:.2f} %); "
                  f"{sf['fov_deg']:.2f} deg; {sf['k_from']}")
            om, v = kf.get("omega_rad_per_s"), kf.get("v_px_per_s")
            check(om is not None and abs(math.degrees(om) - 1.5) < 0.02 and str(kf.get("omega_from")).startswith(stars.OMEGA_STARS)
                  and abs(math.degrees(v / sf["k_px_per_rad"]) - 1.5) > 0.1,
                  "omega is the point's rate on the sky against the stars, 1.5 degrees a second, not its rate in the picture over k",
                  f"{math.degrees(om or 0):.4f} deg/s; the picture's {math.degrees(v / sf['k_px_per_rad']):.3f}")
            led = {r["symbol"]: r for r in case.ledger()}
            label, head = case.conclusion()
            rows = {r["key"]: r for r in case.checklist()}
            check(led["k"]["status"] == "constrained" and led["k"]["by"].startswith(stages.STARS_K)
                  and label == rp.INDETERMINATE and "Against the stars, the object crosses the sky at about 1.5° a second." in head
                  and rows["real"]["answer"] == "Partly" and "the stars give how fast it crosses the sky" in rows["real"]["said"],
                  "the four unknowns' k constrained by the stars; the conclusion: range needed, with the rate on the sky; the "
                  "real-speed row: the stars give the rate, the distance the rest", f"{label}: {head[:110]} | {rows['real']['said']}")
            given, _, _ = stages.run_case(str(video), track=str(trk), workdir=str(Path(td) / "frames"), out=str(Path(td) / "fov"),
                                          only=only, say=lambda *a: None, procs=0, fov=30.0)
            gf = (given.stages.get("scale") or {}).get("fields") or {}
            routes = given.ledger()[0].get("routes") or {}
            check("ASSUMED" in (gf.get("k_from") or "") and gf.get("stars_k") and "the stars give" in
                  ((given.stages.get("scale") or {}).get("result") or {}).get("the stars", "")
                  and routes.get("used") == [stages.STARS_K] and routes.get("priors"),
                  "a field of view given wins; the stars' k is kept beside it, and the routes to k set the guess against the stars'",
                  str(routes.get("used")) + "; " + str([(r["name"], round(r["z"] or 0, 1)) for r in routes.get("priors") or []]))
            case_json = next(str(x) for x in files if str(x).endswith("_case.json"))
            again, _ = stages.add_known(case_json, workdir=str(Path(td) / "frames"), range_m=1000.0)
            ka = (again.stages.get("kinematics") or {}).get("fields") or {}
            check(ka.get("lower_bound_m_per_s") is not None and abs(ka["lower_bound_m_per_s"] - om * 1000.0) < 1e-6
                  and (again.stages.get("scale") or {}).get("fields", {}).get("k_from", "").startswith(stages.STARS_K)
                  and "as the camera held it" not in again.conclusion()[1],
                  "the distance given afterwards: the stars' k and rate again, and omega times the distance across the line of sight",
                  f"{ka.get('lower_bound_m_per_s')} m/s; {again.conclusion()[1][:100]}")
        finally:
            if home is None:
                os.environ.pop("MCDONALD_HOME", None)
            else:
                os.environ["MCDONALD_HOME"] = home


def test_the_stars_rate_where_they_cannot_give_it():
    """`stars.sky_rate` and `stars.scale_k` on a stage's fields (B4 29): MOVES and CANNOT TELL with the stars named give
    the rate on the sky with its error and k's; HOLDS STILL gives no rate (none of its own was measured) and says so;
    a field that did not solve gives neither, so nothing changes; a stage written before the stars' k has none."""
    print("\nstars: the rate on the sky where the stars cannot give it (B4 29)")
    from mcdonald import stages
    plate = dict(solved=True, n_matched=40, k_scale=dict(k_px_per_rad=1000.0, share=0.004, over="the object's frames"),
                 object=dict(rate_deg_s=0.6, err_deg_s=0.003, err_k_deg_s=0.004))
    moves = dict(plate=plate, verdict="MOVES", object=dict(rate_px_s=10.0))
    r = stars.sky_rate(moves)
    check(r and abs(math.degrees(r["omega_rad_per_s"]) - 0.6) < 1e-12 and abs(math.degrees(r["err_rad_per_s"]) - 0.005) < 1e-12
          and stars.scale_k(moves)[0] == 1000.0, "MOVES: the rate on the sky, its error with k's (0.003 and 0.004 make 0.005)",
          str(r))
    still = stars.sky_rate(dict(moves, verdict="HOLDS STILL"))
    check(still and still["omega_rad_per_s"] is None and "holds still with the stars" in still["how"],
          "HOLDS STILL: no rate of its own, and said", str(still))
    check(stars.sky_rate(dict(moves, plate=dict(solved=False))) is None and stars.scale_k(dict(moves, plate=dict(solved=False))) is None
          and stages.stars_said(dict(moves, plate={k: v for k, v in plate.items() if k != "k_scale"})) == (None, None)
          and stages.stars_said(None) == (None, None),
          "no solve: neither; a stage from before the stars' k: neither")


def test_a_field_of_view_on_a_hand_held_guard_clip_gives_no_angular_speed():
    """AM33 (the maintainer, 2026-12-04: "the headline must not give an angular speed unless it is measured against the
    stars or against the background"; method section 143; `stages.guard_omega`): on a phone's clip whose background
    gave the object no rate and whose stars gave none (here they are not asked), a field of view gives k but no angular
    rate, since the picture's rate over k is the hand's turn and the object's together. The drawn clip of the 29 test (a
    hand that shakes it by 2 degrees, a point at 1.5 degrees a second, a phone's copy) with a field of view of 30
    degrees: no omega, said why; no physical conclusion and no rate across the view in it; the real-speed row No. The
    field of view given afterwards (`add_known`): the same. A person's word that the camera stood still lifts the
    guard, as it lifts the headline's (method section 131): omega is then the picture's rate over k, as before."""
    print("\nstars: a field of view on a hand-held guard clip gives no angular speed (AM33)")
    from mcdonald import planted, stages
    if not planted.has_x264():
        print("  SKIP  this ffmpeg has no libx264")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_sky import drawn_clip
    only = ["ingest", "symbology", "track", "layers", "scale", "kinematics", "report"]      # no stars asked
    home = os.environ.get("MCDONALD_HOME")
    with tempfile.TemporaryDirectory() as td:
        os.environ["MCDONALD_HOME"] = td
        try:
            clip, truth, _, _ = drawn_clip(shake=2.0)
            video = _phone_copy(clip, td, "leo")
            trk = Path(td) / "track.csv"
            trk.write_text("frame,x,y\n" + "".join(f"{n},{x:.2f},{y:.2f}\n" for n, (x, y) in truth.items()))

            def run(out, **kw):
                case, _, files = stages.run_case(str(video), track=str(trk), workdir=str(Path(td) / "frames"),
                                                 out=str(Path(td) / out), only=only, say=lambda *a: None, procs=0, **kw)
                return case, files, (case.stages.get("kinematics") or {}).get("fields") or {}

            case, _, kf = run("fov", fov=30.0)
            k = ((case.stages.get("scale") or {}).get("fields") or {}).get("k_px_per_rad")
            label, head = case.conclusion()
            rows = {r["key"]: r for r in case.checklist()}
            check(case.nothing_behind() and k and kf.get("omega_rad_per_s") is None and kf.get("omega_from") == stages.GUARD_OMEGA,
                  "a hand-held guard clip with a field of view given: k, but no angular rate, and why",
                  f"guard {case.nothing_behind()}; k {k}; omega {kf.get('omega_rad_per_s')}; {kf.get('omega_from')}")
            check(label == "No physical conclusion" and "crossed the view" not in head and "degrees a second" not in head
                  and rows["real"]["answer"] == "No",
                  "no physical conclusion, no rate across the view in it, and the real-speed row No",
                  f"{label}: {head[:120]} | {rows['real']['answer']}: {rows['real']['said']}")
            _, files, _ = run("plain")
            case_json = next(str(x) for x in files if str(x).endswith("_case.json"))
            again, _ = stages.add_known(case_json, workdir=str(Path(td) / "frames"), fov=30.0)
            ka = (again.stages.get("kinematics") or {}).get("fields") or {}
            check(ka.get("omega_rad_per_s") is None and ka.get("omega_from") == stages.GUARD_OMEGA
                  and again.conclusion()[0] == "No physical conclusion",
                  "the field of view given afterwards: the same", f"{ka.get('omega_rad_per_s')}; {again.conclusion()[0]}")
            still, _, ks = run("still", fov=30.0, still_camera=True)
            v = ks.get("v_px_per_s")
            check(ks.get("omega_rad_per_s") is not None and v and abs(ks["omega_rad_per_s"] * k / v - 1) < 1e-6
                  and not ks.get("omega_from") and not still.nothing_behind(),
                  "a person's word that the camera stood still lifts the guard: omega is the picture's rate over k",
                  f"{ks.get('omega_rad_per_s')} against {v and v / k}; guard {still.nothing_behind()}")
        finally:
            if home is None:
                os.environ.pop("MCDONALD_HOME", None)
            else:
                os.environ["MCDONALD_HOME"] = home


def test_a_hand_held_clip_whose_blocks_fail_their_check_gives_no_angular_speed():
    """S3 with E26 (the maintainer, 2026-12-04, through the coordinator: "against the stars, or else against a passing
    blocks rate, or else no angular speed under the hand-held guard"; IDEAS AM33; method sections 143 and 146;
    `stages.guard_omega`, `report.Case.carry_said`). E26's drawn case (whole blocks of frames read the background across
    the track; method 146's test in test_reduction) on a phone's video: where the blocks' rate fails its own check, the
    kinematics stage gets no angular rate, said why; the headline gives the rate against the background in pixels and
    no turn across the view, and the bottom line says the headline gives no speed across the view. Where the check
    passes, E26's headline stands; on a video that is not a phone's (a gimbal's) the failed check leaves E26's words
    ("The headline's speeds stay the ones as the camera held it."); a person's word that the camera stood still, which
    the pixels contradict, does not lift it; a case file from before the check reads as 0.6.0 did."""
    print("\nstars: a hand-held clip whose blocks fail their check gives no angular speed (S3 with E26)")
    from mcdonald import layers, report, stages
    good = dict(median=830.4, p16=759.0, p84=929.0, min=700.0, max=950.0, windows=380, read_share=0.95, blocks_read=13,
                blocks_used=12, smooth_median=826.0, without_one=[812.0, 845.0], templates=dict(pairs=20, ratio=0.99, apart_deg=0.5))
    bad = dict(good, read_share=layers.CARRY_SHARE - 0.05)
    old = {k: v for k, v in good.items() if k not in ("blocks_used", "smooth_median", "without_one", "templates")}
    npw = ("layers", "the templates found no motion of the scene even over 30 frames in 98% of pairs, but the scene moved under a "
                     "pattern fixed on the sensor: whole blocks of frames read it at about 27 px a frame on 13 of 13 blocks (method 41)")

    def case(ab, phone=True, still=None):
        c = report.Case("t", "/tmp/x.mov")
        c.clip = dict(width=1280, height=720, fps=30.0)
        report.Found("ingest", {}, fields=dict(n0=1, n1=600, width=1280, height=720,
                                               **({"phone": dict(found=True)} if phone else {}))).into(c)
        c.add("track", {"frames": 600}, fields=dict(frames=600, first=1, last=600, object_size_px=9.0))
        report.Found("scale", {"k": "4102 px/rad"}, fields=dict(k_px_per_rad=4102.0, fov_deg=15.0)).into(c)
        sc = dict(blocks=13, read=13, speed_px_frame=dict(median=26.8, min=24.7, max=31.3), velocity_px_frame=[-26.4, -4.9], block_frames=60)
        report.Found("layers", {}, fields=dict(
            tracked=True, names={"striated": "striated"}, px_per_s={"all": dict(median=27.4)},
            over_track={"all": dict(median=27.4, windows=20, read_share=0.98)}, scene=sc, against_blocks=ab,
            held_still=dict(over_frames=5, share_of_pairs=0.976, again_over_frames=30, still_again_share=0.976, unmoved_share=0.0)),
            no_power=[npw]).into(c)
        sky = stages.guard_omega(c, None, still)          # as `run` and `add_known` give it to the kinematics stage
        kf = dict(v_px_per_s=27.4, omega_rad_per_s=27.4 / 4102.0)
        if sky:
            kf.update(omega_rad_per_s=sky["omega_rad_per_s"], omega_from=sky["how"], omega_err_rad_per_s=sky["err_rad_per_s"])
        report.Found("kinematics", {"v_px": "27 px/s"}, fields=kf).into(c)
        return c, sky

    c, sky = case(bad)
    label, head = c.conclusion()
    b, rows = c.bottom_line(), {r["key"]: r for r in c.checklist()}
    check(sky is not None and sky["omega_rad_per_s"] is None and sky["how"] == stages.GUARD_BLOCKS and c.omega_withheld() == stages.GUARD_BLOCKS,
          "a phone's video whose blocks' rate fails its check: no angular rate, and why", str(sky))
    check(label == "No physical conclusion" and head.startswith("The object moved about 830 pixels a second against the background.")
          and "crossed the view" not in head and "m/s" not in head and rows["real"]["answer"] == "No"
          and "The blocks' rate failed its own check: the blocks read only" in b
          and "So the headline gives no speed across the view: its motion in the picture includes the camera's own." in b
          and "The headline's speeds stay the ones as the camera held it." not in b,
          "its headline: the rate against the background in pixels, no turn across the view; the bottom line says why",
          f"{label}: {head[:120]} | {rows['real']['answer']}")
    p, psky = case(good)
    check(psky is None and p.conclusion()[1].startswith("The object crossed the view at about 12° a second against the background."),
          "where the blocks' rate passes its check, E26's headline stands", p.conclusion()[1][:90])
    g, gsky = case(bad, phone=False)
    check(gsky is None and g.conclusion()[1].startswith("The object crossed the view at about 0.38° a second, as the camera held it.")
          and "The headline's speeds stay the ones as the camera held it." in g.bottom_line(),
          "a gimbal's video (not a phone's): the failed check leaves E26's headline and words", g.conclusion()[1][:90])
    w, wsky = case(bad, still=True)
    check(wsky is not None and wsky["how"] == stages.GUARD_BLOCKS,
          "a person's word that the camera stood still, which the pixels contradict, does not lift it", str(wsky))
    o, osky = case(old)
    check(osky is None and o.conclusion()[1].startswith("The object crossed the view at about 0.38° a second, as the camera held it."),
          "a case file from before the check: as 0.6.0 read it", o.conclusion()[1][:90])


def test_the_angular_rate_is_said_to_two_figures():
    """AM39 (the maintainer, 2026-12-05: "in 0.6.2"; method section 143): the table of variables' angular rate and the
    checklist's real-speed row say omega through `report._deg` -- whole degrees from one degree a second up, two figures
    under it -- and the table's radians to two figures. Before, a rate of 0.01 to 0.1 rad/s read with two decimals and
    whole degrees (clip B's 0.75 degrees a second against the stars as "0.01 rad/s (1°/s)"), and the checklist said
    whole degrees ("about 0° a second" on clip A with a field of view given, 0.44). With the change taken out, the first
    two checks fail."""
    print("\nstars: the angular rate said to two figures (AM39)")
    from mcdonald import report

    def case(om):
        c = report.Case("t", "/tmp/x.mp4")
        c.clip = dict(width=1280, height=720, fps=30.0)
        c.add("track", {"frames": 300}, fields=dict(frames=300, first=1, last=300, object_size_px=9.0))
        report.Found("scale", {"k": "1000 px/rad"}, fields=dict(k_px_per_rad=1000.0, fov_deg=65.0)).into(c)
        report.Found("kinematics", {"v_px": f"{om * 1000:.1f} px/s"}, fields=dict(v_px_per_s=om * 1000.0, omega_rad_per_s=om)).into(c)
        return c

    def row(c):
        return next(r[2] for r in c.summary() if r[0] == "angular rate")

    said = {om: row(case(om)) for om in (0.0076, 0.0130, 0.0174, 0.0925, 0.2)}
    check(said[0.0130] == "0.013 rad/s (0.74°/s)" and said[0.0174] == "0.017 rad/s (1°/s)" and said[0.0925] == "0.092 rad/s (5°/s)",
          "the table: a rate from 0.01 to 0.1 rad/s to two figures, its degrees through _deg (not \"0.01 rad/s (1°/s)\")", str(said))
    real = {r["key"]: r for r in case(0.0076).checklist()}["real"]["said"]
    check("about 0.44° a second" in real, "the checklist's real-speed row: about 0.44° a second, not about 0°", real[:110])
    check(said[0.0076] == "0.0076 rad/s (0.44°/s)" and said[0.2] == "0.20 rad/s (11°/s)",
          "under 0.01 and from 0.1 rad/s up, as before", f"{said[0.0076]}; {said[0.2]}")


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{len(FAIL)} failed" if FAIL else "\nall passed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
