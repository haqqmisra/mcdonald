"""Does `mcdonald edits` find a clip's pieces -- its cuts, title cards, slowed stretches, replays and annotations --
and call a clean clip whole?

Drawn clips only, small and quick, each written as a video with ffmpeg and read back as the command reads any video:

- a dot on a dark sky moving on a wandering path (the clean clip: one piece, nothing else called);
- the same with one picture in 25 shown twice (a 24-to-25 conversion: not a slow-down);
- a black title card with strokes of text on it, held 1.2 s between two stretches of the dot;
- a cut between two textured scenes, each panning;
- a replay of the dot's first 4 s, after a card, enlarged 2.5 times at the original speed;
- a replay of the same, slowed 2 times by showing each picture twice;
- a white ellipse drawn round a star of a jittering star field over half a second, held a second, then gone;
- a textured scene under a sensor's overlay with a zoom of 2 times inside a burst of blank frames (a PURSUE clip's
  zoom): called whole -- no cut, no card, no replay;
- daytime footage from a hand-held camera replayed by matching pictures: cropped and enlarged 2 times after a card, 3
  times and slowed 2 times by showing each picture twice with no card, 2 times and slowed 4 times by blending, and a
  replay with a cut inside it; and a camera panning back over the same view, and over it again after a whip back to
  the start, called no replay;
- the reading kept per video in the storage folder: the same cold, warm and stale, and read again only when it must be.

Each is found with its frames, and its factor and enlargement where it has them; `run`'s guard names the original
piece for frames in a replay or across a join, and says nothing for frames of one piece of footage.

    python3 tests/test_edits.py        # or: pytest tests/

No video data needed: ffmpeg only.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald import edits  # noqa: E402

FAIL = []
W, H, FPS = 320, 180, 25
YY, XX = np.mgrid[:H, :W].astype(np.float32)


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}", flush=True)
    if not cond:
        FAIL.append(label)
    return cond


def write_video(path, frames, fps=FPS):
    """Grey or RGB frames (float, 0-255) as a lossless FFV1 video."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(fps), "-i", "-", "-c:v", "ffv1", "-pix_fmt", "yuv444p", str(path)], stdin=subprocess.PIPE)
    for f in frames:
        a = np.clip(np.rint(f), 0, 255).astype(np.uint8)
        if a.ndim == 2:
            a = np.repeat(a[..., None], 3, axis=2)
        p.stdin.write(a.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg could not write the drawn clip")
    return path


def path_of(n, seed=3):
    """A dot's wandering path for n frames: a slow drift, two swings and a random walk (so no straight line or simple
    curve matches it by chance), centred near the middle of the frame, about 40 px across."""
    rng = np.random.default_rng(seed)
    t = np.arange(n) / FPS
    walk = np.cumsum(rng.normal(0, 0.6, (n, 2)), axis=0)
    x = W / 2 + 6 * t + 9 * np.sin(2 * np.pi * 0.45 * t) + walk[:, 0]
    y = H / 2 + 7 * np.sin(2 * np.pi * 0.7 * t + 1) + walk[:, 1]
    return np.c_[x - x.mean() + W / 2, y - y.mean() + H / 2]


def sky(seed):
    return 6.0 + np.random.default_rng(seed).normal(0, 1.5, (H, W))


def dot(frame, x, y, sigma=1.4, peak=220.0):
    return frame + peak * np.exp(-((XX - x) ** 2 + (YY - y) ** 2) / (2 * sigma ** 2))


def dot_frames(track, seed=0, m=1.0, centre=None):
    """The dot along `track`, each frame a new sky's noise; enlarged m times about `centre` (a replay: the picture
    cropped round `centre` and blown up, the dot with it)."""
    c = np.array([W / 2, H / 2]) if centre is None else np.asarray(centre)
    out = []
    for i, (x, y) in enumerate(track):
        px, py = W / 2 + m * (x - c[0]), H / 2 + m * (y - c[1])
        out.append(dot(sky(seed * 10000 + i), px, py, sigma=1.4 * m))
    return out


def card(n, seed=50, flicker=()):
    """A black title card with white strokes of text on it, held n frames (the same picture, each frame), but for the
    frames `flicker`, where its level flickers by 6 grey levels (a slate's own flicker, as AARO's)."""
    f = np.full((H, W), 4.0)
    rng = np.random.default_rng(seed)
    for row in (60, 95):
        x = 40
        while x < W - 50:
            w = int(rng.integers(6, 16))
            f[row:row + 18, x:x + 2] = 235.0
            f[row:row + 2, x:x + w] = 235.0
            f[row + 16:row + 18, x:x + w] = 235.0
            x += w + 6
    return [f + (6.0 if i in flicker else 0.0) for i in range(n)]


def texture(size=900, seed=7):
    rng = np.random.default_rng(seed)
    t = np.zeros((size, size), np.float32)
    for s, a in ((1.0, 5), (2.5, 8), (6, 12), (15, 16)):
        n = ndimage.gaussian_filter(rng.normal(size=(size, size)).astype(np.float32), s)
        t += a * n / n.std()
    return t


def scene(tex, cx, cy, m=1.0, seed=0):
    x = cx + (XX - W / 2) / m
    y = cy + (YY - H / 2) / m
    g = 110 + ndimage.map_coordinates(tex, [y, x], order=1, mode="reflect")
    return g + np.random.default_rng(seed).normal(0, 1.0, g.shape)


def overlay(g):
    """A sensor's overlay at fixed places: a reticle, a box and a line of text."""
    g = g.copy()
    cx, cy = W // 2, H // 2
    g[cy - 1:cy + 1, cx - 30:cx - 8] = 250
    g[cy - 1:cy + 1, cx + 8:cx + 30] = 250
    g[cy - 30:cy - 8, cx - 1:cx + 1] = 250
    g[cy + 8:cy + 30, cx - 1:cx + 1] = 250
    g[150:156, 100:220] = 250
    return g


def measured(td, name, frames, fps=FPS):
    video = write_video(Path(td) / f"{name}.mkv", frames, fps)
    found = edits.measure(video, out=str(Path(td) / name))
    return found.fields, found


def kinds(f):
    return [p["kind"] for p in f["pieces"]]


# ---------------------------------------------------------------- the clean clips
def test_clean(td):
    print("\na clean clip: a dot on a dark sky")
    track = path_of(200)
    f, found = measured(td, "clean", dot_frames(track))
    check(kinds(f) == ["original"] and f["original"] == [[1, 200]], "one piece of original footage, every frame",
          f"{kinds(f)} {f['original']}")
    check(not f["cuts"] and not f["held"] and not f["slowed"] and not f["replays"] and not f["annotations"],
          "no cut, no held picture, no slowed stretch, no replay, no annotation",
          f"cuts {len(f['cuts'])}, held {len(f['held'])}, slowed {len(f['slowed'])}, replays {len(f['replays'])}, "
          f"annotations {len(f['annotations'])}")
    check(f["first"].startswith("No edit was found: all 200 frames"), "and says so first", f["first"])
    check(edits.guard(f, 20, 150) is None, "a run over its frames needs nothing")
    check(any(Path(p).suffix == ".png" and Path(p).exists() for p in found.files), "the timeline figure is written")

    print("\none picture in 25 shown twice: a 24-to-25 conversion, not a slow-down")
    frames = dot_frames(path_of(240, seed=4), seed=1)
    for i in range(24, 240, 25):
        frames[i] = frames[i - 1] + np.random.default_rng(900 + i).normal(0, 0.1, (H, W))
    f, _ = measured(td, "conversion", frames)
    check(not f["slowed"] and kinds(f) == ["original"], "no slowed stretch: one piece", f"{kinds(f)}")
    check(f["repeats"] >= 8, "its repeats are seen", f"{f['repeats']} repeats")


def test_zoom_burst(td):
    print("\na sensor's zoom inside a burst of blank frames, under its overlay (as PURSUE's)")
    tex = texture()
    frames = []
    for i in range(100):
        frames.append(overlay(scene(tex, 300 + 1.5 * i, 400, 1.0, seed=i)))
    for i in range(4):
        frames.append(overlay(np.full((H, W), 128.0) + np.random.default_rng(500 + i).normal(0, 0.5, (H, W))))
    for i in range(100):
        frames.append(overlay(scene(tex, 300 + 1.5 * (104 + i), 400, 2.0, seed=200 + i)))
    f, _ = measured(td, "zoomburst", frames)
    check(not f["cuts"], "the zoom across the blank frames is not a cut", f"{f['cuts']} {f['changes']}")
    check(not [h for h in f["held"] if h["kind"] == "card"], "the blank frames under the overlay are no card",
          f"{f['held']}")
    check(not f["replays"] and not f["annotations"], "no replay and no annotation")
    check(len(f["original"]) == 1 and len([p for p in f["pieces"] if p["kind"] == "original"]) == 1,
          "the original footage is one piece", f"{kinds(f)}")
    z = [c for c in f["changes"] if c["kind"] == "camera"]
    check(any(abs(c["s"] - 2.0) < 0.2 for c in z), "the pictures either side match as a zoom of about 2 times",
          ", ".join(f"x{c['s']:.2f} (ncc {c['ncc']:.2f})" for c in z))


# ---------------------------------------------------------------- the edits
def test_card(td):
    print("\na title card between two stretches of footage, its level flickering for three frames in its middle")
    a, b = path_of(100, seed=5), path_of(100, seed=6)
    frames = dot_frames(a, seed=2) + card(30, flicker=(14, 15, 16)) + dot_frames(b, seed=3)
    f, _ = measured(td, "card", frames)
    cards = [h for h in f["held"] if h["kind"] == "card"]
    check(len(cards) == 1 and abs(cards[0]["frames"][0] - 101) <= 1 and abs(cards[0]["frames"][1] - 130) <= 1,
          "the card is found, frames 101-130", f"{f['held']}")
    check(kinds(f) == ["original", "card", "original"], "pieces: footage, the card, footage", f"{kinds(f)}")
    g = edits.guard(f, 80, 160)
    check(g is not None and "cross a join" in g[1][0], "a run across it needs one piece measured", g[1][0] if g else "")
    g = edits.guard(f, 110, 120)
    check(g is not None and "a title card" in g[1][0], "a run inside it is told it is a card", g[1][0] if g else "")


def test_cut(td):
    print("\na cut between two scenes")
    t1, t2 = texture(seed=8), texture(seed=9)
    frames = [scene(t1, 300 + 2 * i, 300, seed=i) for i in range(80)]
    frames += [scene(t2, 450 - 2 * i, 500, seed=300 + i) for i in range(80)]
    f, _ = measured(td, "cut", frames)
    check(len(f["cuts"]) == 1 and f["cuts"][0]["frame"] == 81, "one cut, at frame 81",
          ", ".join(f"{c['frame']} ({c['ncc']:.2f})" for c in f["cuts"]))
    check(f["original"] == [[1, 80], [81, 160]], "two pieces of original footage", f"{f['original']}")
    pans = [c for c in f["changes"] if c["kind"] == "camera"]
    check(not f["held"] and not f["replays"], "nothing else called", f"{len(pans)} pans explained")
    check(edits.guard(f, 60, 100) is None, "with no editor's hand elsewhere in the video, `run` is not told of it (a "
          "sensor switching between its cameras looks the same)")
    frames += card(25, seed=54)
    f, _ = measured(td, "cutcard", frames)
    g = edits.guard(f, 60, 100)
    check(g is not None and "frame 81" in g[1][0], "with a title card in the video too, a run across the cut names it",
          g[1][0] if g else "")


def test_replays(td):
    print("\na replay enlarged 2.5 times at the original speed, and one slowed 2 times by repetition")
    track = path_of(100, seed=11)
    centre = track.mean(axis=0)
    first = dot_frames(track, seed=4)
    enlarged = dot_frames(track, seed=5, m=2.5, centre=centre)
    slow = [g for g in dot_frames(track, seed=6) for _ in range(2)]
    slow = [g + (np.random.default_rng(700 + i).normal(0, 0.1, (H, W)) if i % 2 else 0) for i, g in enumerate(slow)]
    frames = first + card(25, seed=51) + enlarged + card(25, seed=52) + slow
    f, _ = measured(td, "replays", frames)
    reps = f["replays"]
    check(len(reps) == 2, "two replays found", f"{len(reps)}: " + "; ".join(
        f"{r['replay_frames']} of {r['orig_frames']} x{r['enlarged_by']:.2f} slowed {r['slowed_by']:.2f}" for r in reps))
    if len(reps) >= 1:
        r = reps[0]
        check(abs(r["enlarged_by"] - 2.5) < 0.1 and abs(r["slowed_by"] - 1.0) < 0.03,
              "the first: enlarged 2.5 times, at the original speed", f"x{r['enlarged_by']:.3f}, slowed {r['slowed_by']:.3f}")
        check(r["orig_frames"][0] <= 10 and r["orig_frames"][1] >= 90 and 126 <= r["replay_frames"][0] <= 136,
              "of frames 1-100, shown from frame 126", f"{r['orig_frames']} at {r['replay_frames']}")
    if len(reps) >= 2:
        r = reps[1]
        check(abs(r["slowed_by"] - 2.0) < 0.06 and abs(r["enlarged_by"] - 1.0) < 0.05,
              "the second: slowed 2 times, not enlarged", f"x{r['enlarged_by']:.3f}, slowed {r['slowed_by']:.3f}")
    sl = f["slowed"]
    check(len(sl) == 1 and abs(sl[0]["k"] - 2.0) < 0.15 and abs(sl[0]["frames"][0] - 251) <= 2,
          "the repetition is a stretch slowed 2 times, from frame 251", f"{sl}")
    check(f["original"] == [[1, 100]], "the original footage is frames 1-100", f"{f['original']}")
    g = edits.guard(f, 140, 200)
    check(g is not None and "frames" in g[1][0] and "enlarged 2.5 times" in g[1][0],
          "a run inside the replay is pointed to its original", g[1][0] if g else "")


def test_annotation(td):
    print("\nan ellipse drawn round a star, growing for half a second, held a second, then gone")
    rng = np.random.default_rng(12)
    stars = rng.uniform([20, 20], [W - 20, H - 20], (25, 2))
    target = np.array([200.0, 90.0])
    frames = []
    a_x, a_y = 34.0, 22.0
    ang = np.arctan2((YY - target[1]) / a_y, (XX - target[0]) / a_x)
    ring = np.abs(np.hypot((XX - target[0]) / a_x, (YY - target[1]) / a_y) - 1.0) < 0.09
    for i in range(150):
        jx, jy = rng.normal(0, 1.5, 2)                       # the hand's shake: the stars move, the drawing does not
        g = sky(2000 + i)
        for x, y in np.vstack([stars, target]):
            g = dot(g, x + jx, y + jy, sigma=1.2, peak=150.0)
        if 40 <= i < 90:
            grown = min(1.0, (i - 40 + 1) / 12.0)            # drawn on over 12 frames (0.48 s)
            stroke = ring & (((ang + np.pi) / (2 * np.pi)) <= grown)
            g = np.where(stroke, 245.0, g)
        frames.append(g)
    f, _ = measured(td, "ellipse", frames)
    an = f["annotations"]
    check(len(an) == 1, "one annotation", f"{len(an)}")
    if an:
        a = an[0]
        check(abs(a["frames"][0] - 41) <= 3 and abs(a["frames"][1] - 90) <= 2, "frames 41-90", f"{a['frames']}")
        x0, y0, x1, y1 = a["box"]
        check(abs((x0 + x1) / 2 - target[0]) < 8 and abs((y0 + y1) / 2 - target[1]) < 8 and 50 < x1 - x0 < 90,
              "its box is round the ellipse", f"{[round(v) for v in a['box']]}")
        check(a["colour_name"] == "white" and 0.3 <= a["drawn_s"] <= 0.7, "white, drawn over about half a second",
              f"{a['colour_name']}, {a['drawn_s']:.2f} s")
        m = a["marks"]
        check(m is not None and m["inside"] and abs(m["x"] - target[0]) < 4 and abs(m["y"] - target[1]) < 4,
              "and it marks the star inside it", f"{m}")
    check(kinds(f) == ["original"] and not f["cuts"] and not f["held"], "the clip itself is one piece", f"{kinds(f)}")


def test_run_guard(td):
    print("\n`run`'s guard: a needs line for frames in a replay or across a join, and nothing else changed")
    from mcdonald import stages
    track = path_of(100, seed=11)
    frames = dot_frames(track, seed=4) + card(25, seed=51) + dot_frames(track, seed=5, m=2.5, centre=track.mean(axis=0))
    video = write_video(Path(td) / "guarded.mkv", frames)
    quiet = lambda *a, **k: None                       # noqa: E731

    def run(n0, n1, name):
        case, _, _ = stages.run_case(video, n0=n0, n1=n1, out=str(Path(td) / name), only=["ingest", "survey"], say=quiet)
        return case

    case = run(140, 200, "inreplay")
    st = case.stages.get("edits")
    check(st is not None and any("frames 1-100" in x or "frames 1-" in x for x in st["needs"]),
          "frames in the replay: the case names the original to measure instead", f"{st['needs'] if st else None}")
    case = run(10, 90, "inoriginal")
    check("edits" not in case.stages, "frames of the original footage: the case has no word of the edit",
          f"{list(case.stages)}")
    clean = write_video(Path(td) / "guardclean.mkv", dot_frames(path_of(150, seed=12), seed=7))
    case, _, _ = stages.run_case(clean, out=str(Path(td) / "clean"), only=["ingest", "survey"], say=quiet)
    check("edits" not in case.stages and not any("edit" in n for n in case.notes),
          "a clip with no edit: the case is as it was", f"{list(case.stages)}")


def test_command(td):
    print("\n`mcdonald edits VIDEO --json`")
    frames = dot_frames(path_of(60, seed=21), seed=9) + card(20, seed=53) + dot_frames(path_of(60, seed=22), seed=10)
    video = write_video(Path(td) / "cmd.mkv", frames)
    env = dict(os.environ, PYTHONPATH=str(Path(edits.__file__).resolve().parent.parent))     # the package under test
    env.pop("MCDONALD_CATALOG", None)
    r = subprocess.run([sys.executable, "-m", "mcdonald.cli", "edits", str(video), "--out", str(Path(td) / "cmdcase"),
                        "--json"], capture_output=True, encoding="utf-8", errors="replace", env=env)
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = None
    keys = {"command", "mcdonald", "inputs", "clip", "files", "results", "no_power", "needs", "notes", "exit", "error"}
    check(r.returncode == 0 and d is not None and set(d) == keys, "one envelope on stdout, exit 0",
          f"exit {r.returncode} {r.stderr[-300:] if d is None else ''}")
    if d:
        check(d["command"] == "edits" and [h["kind"] for h in d["results"]["held"]] == ["card"],
              "its results hold the card", f"{d['results'].get('held')}")
        check(all(Path(p).exists() for p in d["files"]), "the files it names exist", f"{d['files']}")


# ---------------------------------------------------------------- daytime replays, by the pictures
def hand(n, seed, start=(420.0, 450.0), speed=(1.0, 0.25)):
    """A hand-held camera's centre on the texture for n frames: a slow pan, a sway and a random walk (its wander is what
    a replay reproduces and a second filming does not)."""
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=float)
    walk = np.cumsum(rng.normal(0, 0.7, (n, 2)), axis=0)
    return np.c_[start[0] + speed[0] * t + 5 * np.sin(2 * np.pi * t / 47) + walk[:, 0],
                 start[1] + speed[1] * t + 3 * np.sin(2 * np.pi * t / 61 + 1) + walk[:, 1]]


def filmed(tex, cam, seed):
    return [scene(tex, x, y, 1.0, seed=seed * 10000 + i) for i, (x, y) in enumerate(cam)]


def enlarged(frame, m, centre, seed):
    """An editor's zoom of a frame: cropped round `centre` (x, y) to 1/m of it and enlarged m times, then re-encoded
    (a little noise)."""
    x = centre[0] + (XX - W / 2) / m
    y = centre[1] + (YY - H / 2) / m
    g = ndimage.map_coordinates(frame, [y, x], order=1, mode="nearest")
    return g + np.random.default_rng(seed).normal(0, 0.4, g.shape)


def pic_replays(f):
    return [r for r in f["replays"] if r.get("how") == "picture"]


def said_replay(r):
    return (f"{r['replay_frames']} of {r['orig_frames']} x{r['enlarged_by']:.2f} slowed {r['slowed_by']:.2f} "
            f"(ncc {r['ncc']:.2f}, crop {r['crop_px']:.2f} px, camera {r['wander_px']:.2f} px)")


def test_daytime_replays(td):
    print("\ndaytime footage replayed: found by matching its pictures")
    tex = texture(seed=21)
    orig = filmed(tex, hand(150, seed=1), seed=1)

    # enlarged 2 times at the original speed, after a card: frames 21-120 replayed from frame 176
    rep = [enlarged(orig[i], 2.0, (W / 2 + 25, H / 2 - 12), 900 + i) for i in range(20, 120)]
    f, _ = measured(td, "day2x", orig + card(25, seed=61) + rep)
    reps = pic_replays(f)
    check(len(reps) == 1, "enlarged 2 times after a card: one replay, found by the pictures",
          "; ".join(said_replay(r) for r in reps) or f"none ({len(f['replays'])} by the point)")
    if reps:
        r = reps[0]
        check(abs(r["enlarged_by"] - 2.0) < 0.06 and abs(r["slowed_by"] - 1.0) < 0.03,
              "enlarged 2 times, at the original speed", f"x{r['enlarged_by']:.3f}, slowed {r['slowed_by']:.3f}")
        check(abs(r["orig_frames"][0] - 21) <= 3 and abs(r["orig_frames"][1] - 120) <= 3
              and abs(r["replay_frames"][0] - 176) <= 3 and abs(r["replay_frames"][1] - 275) <= 3,
              "frames 176-275 replay frames 21-120", f"{r['replay_frames']} of {r['orig_frames']}")
        g = edits.guard(f, 200, 250)
        check(g is not None and "frames 2" in g[1][0] and "enlarged 2 times" in g[1][0],
              "a run inside it is pointed to its original", g[1][0] if g else "")

    # enlarged 3 times and slowed 2 times by showing each picture twice, straight after the original, with no card
    rep = [enlarged(orig[i], 3.0, (W / 2 - 30, H / 2 + 8), 1900 + 2 * i + k) for i in range(30, 110) for k in range(2)]
    f, _ = measured(td, "day3x", orig + rep)
    reps = pic_replays(f)
    check(len(reps) == 1, "enlarged 3 times and slowed 2 times, with no card: one replay",
          "; ".join(said_replay(r) for r in reps) or "none")
    if reps:
        r = reps[0]
        check(abs(r["enlarged_by"] - 3.0) < 0.1 and abs(r["slowed_by"] - 2.0) < 0.06,
              "enlarged 3 times, slowed 2 times", f"x{r['enlarged_by']:.3f}, slowed {r['slowed_by']:.3f}")
        check(abs(r["orig_frames"][0] - 31) <= 3 and abs(r["orig_frames"][1] - 110) <= 3
              and abs(r["replay_frames"][0] - 151) <= 4, "frames 151-310 replay frames 31-110",
              f"{r['replay_frames']} of {r['orig_frames']}")

    # enlarged 2 times and slowed 4 times by blending: each new picture a mix of the two originals either side
    blend = []
    for q in range(4 * 60):
        u = 40 + q / 4.0
        a, w = int(u), u - int(u)
        blend.append((1 - w) * orig[a] + w * orig[min(a + 1, len(orig) - 1)])
    rep = [enlarged(g, 2.0, (W / 2, H / 2), 2900 + q) for q, g in enumerate(blend)]
    f, _ = measured(td, "dayblend", orig + card(25, seed=62) + rep)
    reps = pic_replays(f)
    check(len(reps) == 1, "enlarged 2 times and slowed 4 times by blending: one replay",
          "; ".join(said_replay(r) for r in reps) or "none")
    if reps:
        r = reps[0]
        check(abs(r["enlarged_by"] - 2.0) < 0.06 and abs(r["slowed_by"] - 4.0) < 0.15,
              "enlarged 2 times, slowed 4 times", f"x{r['enlarged_by']:.3f}, slowed {r['slowed_by']:.3f}")
        check(abs(r["orig_frames"][0] - 41) <= 3 and abs(r["orig_frames"][1] - 100) <= 3,
              "of frames 41-100", f"{r['replay_frames']} of {r['orig_frames']}")

    # a replay with a cut inside it: the original is two shots, and the replay runs across their cut
    tex2 = texture(seed=22)
    two = filmed(tex, hand(100, seed=2), seed=2) + filmed(tex2, hand(100, seed=3, start=(380.0, 400.0)), seed=3)
    rep = [enlarged(two[i], 2.0, (W / 2 + 10, H / 2), 3900 + i) for i in range(40, 160)]
    f, _ = measured(td, "daycut", two + card(25, seed=63) + rep)
    reps = pic_replays(f)
    cuts_at = [c["frame"] for c in f["cuts"]]
    ok = (len(reps) == 2 and abs(reps[0]["orig_frames"][0] - 41) <= 3 and abs(reps[0]["orig_frames"][1] - 100) <= 3
          and abs(reps[1]["orig_frames"][0] - 101) <= 3 and abs(reps[1]["orig_frames"][1] - 160) <= 3
          and all(abs(r["enlarged_by"] - 2.0) < 0.06 and abs(r["slowed_by"] - 1.0) < 0.03 for r in reps))
    check(ok, "a cut inside a replay: its two parts, frames 226-285 of 41-100 and 286-345 of 101-160, enlarged 2 times",
          "; ".join(said_replay(r) for r in reps) or "none")
    check(any(abs(c - 101) <= 1 for c in cuts_at) and any(abs(c - 286) <= 1 for c in cuts_at),
          "and the cut found in the original (frame 101) and in the replay (frame 286)", f"cuts at {cuts_at}")

    print("\nthe same view filmed again: no replay")
    cam = hand(100, seed=4)
    back = hand(100, seed=5, start=tuple(cam[-1]), speed=(-1.0, -0.25))
    again = hand(100, seed=6, start=tuple(cam[0]))
    f, _ = measured(td, "panback", filmed(tex, np.r_[cam, back, again], seed=4))
    check(not f["replays"], "a camera panning over a view, back over it, and over it again: no replay",
          "; ".join(said_replay(r) for r in pic_replays(f)) + f" ({len(f['replays'])} replays)")
    whip = hand(100, seed=7, start=tuple(cam[0]))
    f, _ = measured(td, "whipback", filmed(tex, np.r_[cam, whip], seed=5))
    tried = len(edits.measure(Path(td) / "whipback.mkv").carry.picture_tried)
    check(not f["replays"] and tried >= 1, "whipped back to the start and over the view again: looked for, and no replay",
          f"{tried} stretch(es) followed; " + "; ".join(said_replay(r) for r in pic_replays(f)))


def test_kept(td):
    print("\nthe reading kept per video: the same reading cold, warm and stale, and every frame read only when it must be")
    from PIL import Image
    video = write_video(Path(td) / "kept.mkv", dot_frames(path_of(60, seed=31), seed=11) + card(20, seed=55)
                        + dot_frames(path_of(60, seed=32), seed=12))
    read, real = [], edits.scan

    def counted(*a, **k):
        read.append(1)
        return real(*a, **k)

    def same(a, b):
        return (json.dumps(a.fields, sort_keys=True) == json.dumps(b.fields, sort_keys=True) and a.result == b.result
                and a.no_power == b.no_power and a.notes == b.notes)

    def refuse(*a, **k):
        raise AssertionError("every frame read again")

    edits.scan = counted
    try:
        cold = edits.measure(video, keep=True)
        from mcdonald import storage
        check(len(read) == 1 and edits.kept_file(video).is_file() and storage.frames() not in edits.kept_file(video).parents,
              "cold: every frame read once, and the reading kept in the storage folder, not among the frames",
              str(edits.kept_file(video).relative_to(td)))
        warm = edits.measure(video, keep=True)
        check(len(read) == 1 and same(warm, cold), "warm: the kept reading -- the same fields, lines and notes -- and no "
              "frame read", f"{len(read)} reads")
        a = edits.measure(video, keep=True, out=str(Path(td) / "keptwarm"))
        b = edits.measure(video, out=str(Path(td) / "keptcold"))      # not kept: every frame read again
        pa, pb = (np.asarray(Image.open(f.files[1])) for f in (a, b))
        check(len(read) == 2 and Path(a.files[0]).read_bytes() == Path(b.files[0]).read_bytes()
              and pa.shape == pb.shape and np.array_equal(pa, pb),
              "its JSON file and its figure from the kept reading are a fresh read's, byte for byte and pixel for pixel")
        st = os.stat(video)
        os.utime(video, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
        stale = edits.measure(video, keep=True)
        check(len(read) == 3 and same(stale, cold), "stale, the file's time of change moved: read again, the same reading")
        edits.READING += 1
        edits._VERSION = None
        try:
            stale = edits.measure(video, keep=True)
            check(len(read) == 4 and same(stale, cold), "stale, another version of the reading: read again, the same reading")
        finally:
            edits.READING -= 1
            edits._VERSION = None
        edits.measure(video, keep=True)
        check(len(read) == 5, "and this version, finding the other version's reading kept, reads again")
        edits.measure(video, keep=True, fresh=True)
        check(len(read) == 6, "fresh: every frame read again")
        write_video(video, dot_frames(path_of(140, seed=33), seed=13))       # another file at the same path
        os.utime(video, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))      # with the time of change the kept one has
        other = edits.measure(video, keep=True)
        check(len(read) == 7 and not other.fields["held"] and cold.fields["held"],
              "another file at the same place, with the same time of change, is read, not taken for the first",
              f"held {other.fields['held']}")
        edits._GUARDED.clear()
        edits.scan = refuse
        g = edits.guarded(video, 10, 100)
        check(g is None, "`run`'s guard in a new process takes the kept reading, and reads no frame")
    finally:
        edits.scan = real
        edits._GUARDED.clear()

    print("\n`mcdonald edits VIDEO --json` twice: the second from the kept reading, the same envelope")
    video = write_video(Path(td) / "keptcmd.mkv", dot_frames(path_of(60, seed=34), seed=14) + card(20, seed=56)
                        + dot_frames(path_of(60, seed=35), seed=15))
    env = dict(os.environ, PYTHONPATH=str(Path(edits.__file__).resolve().parent.parent))
    env.pop("MCDONALD_CATALOG", None)
    got = []
    for _ in range(2):
        r = subprocess.run([sys.executable, "-m", "mcdonald.cli", "edits", str(video), "--out", str(Path(td) / "keptcmd"),
                            "--json"], capture_output=True, encoding="utf-8", errors="replace", env=env)
        try:
            got.append((json.loads(r.stdout), r.stderr))
        except ValueError:
            got.append((None, r.stderr))
    ok = all(d is not None for d, _ in got)
    check(ok and got[0][0] == got[1][0] and "kept from an earlier run" in got[1][1] and "kept from" not in got[0][1],
          "the same envelope both times; the second says on stderr that the reading was kept",
          "" if ok else got[-1][1][-300:])


def main():
    with tempfile.TemporaryDirectory() as td:
        os.environ["MCDONALD_HOME"] = td                 # frames `run` extracts go here, not the person's storage folder
        for t in (test_clean, test_zoom_burst, test_card, test_cut, test_replays, test_annotation, test_run_guard,
                  test_command, test_daytime_replays, test_kept):
            t(td)
    print(f"\n{'ALL PASS' if not FAIL else str(len(FAIL)) + ' FAILED: ' + '; '.join(FAIL)}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
