"""`mcdonald batch` (ROADMAP.md 0.6, objective 1; docs/method.md section 54): many videos with nobody looking, held on
clips drawn here.

    python3 tests/test_batch.py

What it holds the batch to:

- the rules that need no video: how a video is cut, which of Find's proposals are objects and in what order, a list
  file's forms, the audit's draw and its bound, a unit's lock, the job script;
- a list of drawn videos run through a pool, stopped half way and started again, gives the table a run left alone
  gives; what was done is not done twice; `--status` says how each video stands;
- a video that fails is a row with its error and does not stop the rest; one whose picture does not change, and one
  with nothing in it that lasts, are rows that say so;
- each video has its folder, its objects, its index and one case file, which measures again to its numbers;
- each object has its audit: the draw, the sheet, and where a look at it is recorded;
- options that decide results are kept with each video: a video done with others is left, and said.

Portable: needs ffmpeg, and no video data.
"""
import inspect
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcdonald import batch, gpu, propose, several, share  # noqa: E402

FAIL = []
W, H = 540, 300
FRAMES = 70


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  [' + str(detail) + ']' if detail != '' else ''}", flush=True)
    if not cond:
        FAIL.append(label)
    return cond


def socket_fits(folder):
    """Can a pool's fork server start with TMPDIR at `folder`? Where its socket is a file (macOS: Linux's are abstract,
    Windows spawns), it lies at TMPDIR/pymp-XXXXXXXX/listener-XXXXXXXX, and macOS holds such a path to 103 bytes. On the
    macOS runner of 0.5.6 this test's folder under /var/folders/... made it 109: no pool could start, every window of
    Find failed, and no drawn video had an object (2026-11-15)."""
    import multiprocessing.util as mu
    if sys.platform == "win32" or getattr(mu, "abstract_sockets_supported", False):
        return True
    return len(os.path.join(str(folder), "pymp-12345678", "listener-12345678")) <= 103


def env_of(td, **more):
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent.parent / "src"), MCDONALD_HOME=str(Path(td) / "home"),
               **more)
    if socket_fits(td):                                     # the run's own temporary files in the test's folder, where they can be
        env["TMPDIR"] = str(td)                             # (see socket_fits); elsewhere the machine's own temporary folder
    for k in ("MCDONALD_CATALOG", "MCDONALD_CASES", "MCDONALD_DATA", "MCDONALD_CPUS", "SLURM_JOB_ID", "SLURM_ARRAY_JOB_ID",
              gpu.SHARED_VAR):
        env.pop(k, None)
    if not gpu.given() and "MCDONALD_GPU" not in more:      # without the job's id the videos would not know that this job
        env["MCDONALD_GPU"] = gpu.NONE                       # was not given the card, and would open it
    return env


def mcdonald(*args, td=None, **more):
    """(exit code, stdout, stderr) of `mcdonald batch ...`."""
    p = subprocess.run([sys.executable, "-m", "mcdonald.cli", "batch", *map(str, args)], capture_output=True, env=env_of(td, **more),
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


def drawn(td, name, discs, n=FRAMES, seed=7, still=False):
    """A video drawn here, lossless: a smooth sky that never moves, a bright disc that never moves either, and `discs`
    crossing it: [(x0, y0, vx, vy, first frame, last frame, contrast, radius)]."""
    from PIL import Image
    from scipy import ndimage
    src = Path(td) / f"src-{name}"
    src.mkdir(parents=True, exist_ok=True)
    yy, xx = np.mgrid[0:H, 0:W]
    rng = np.random.default_rng(seed)
    bg = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 6.0) * 80 + 60 + 250 * (np.hypot(xx - 120.0, yy - 230.0) <= 9.0)
    for k in range(1, n + 1):
        g = bg.copy()
        if not still:
            for x0, y0, vx, vy, a, b, c, r in discs:
                if a <= k <= b:
                    g = g + c * (np.hypot(xx - (x0 + vx * (k - a)), yy - (y0 + vy * (k - a))) <= r)
        Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).save(src / f"f{k:05d}.png")
    out = Path(td) / f"{name}.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "30000/1001", "-start_number", "1", "-i", str(src / "f%05d.png"),
                    "-c:v", "ffv1", "-pix_fmt", "gray", str(out)], check=True)
    shutil.rmtree(src)
    return out


def proposal(rank, frames, xy, dark=False, seen=None, score=5.0, round_=0.9, tape=False):
    return dict(rank=rank, strength="strong" if score >= 10 else "fair" if score >= 4 else "weak", score=score,
                seen_in=seen or len(frames), background_all_round=round_, scrolling_tape=tape, dark=dark, size_px=9.0, says="drawn",
                track={str(n): [xy[0] + n, xy[1]] for n in frames}, against_background_px_per_frame=1.0,
                mark_at={str(frames[0]): [xy[0] + frames[0], xy[1]], str(frames[-1]): [xy[0] + frames[-1], xy[1]]})


# ---------------------------------------------------------------- the rules, with no video
def test_rules():
    print("\nhow a video is cut, and which of Find's proposals are objects")
    check(batch.cut(2657, 400, 30)[-1] == (2591, 2657) and len(batch.cut(2657, 400, 30)) == 8 and batch.cut(322) == [(1, 322)],
          "a video is cut as the beat sweep cut it: PR073's eight windows, a short video one window")
    w = batch.cut(5291)
    check(w[0][0] == 1 and w[-1][1] == 5291 and all(b - a + 1 <= batch.WINDOW for a, b in w)
          and all(w[i + 1][0] <= w[i][1] - batch.OVERLAP + 1 for i in range(len(w) - 1)),
          "every frame is in a window, each window overlapping the next by 30 frames or more", f"{len(w)} windows")
    windows = {"w00": [proposal(1, range(1, 61), (100, 200), score=6.0), proposal(2, range(1, 61), (100, 200), dark=True, score=12.0),
                       proposal(3, range(10, 30), (500, 500)), proposal(4, range(1, 61), (300, 100), round_=0.1),
                       proposal(5, range(1, 61), (300, 250), tape=True)],
               "w01": [proposal(1, range(50, 120), (102, 201), score=3.0), proposal(2, range(50, 120), (700, 100), score=11.0)]}
    kept, refused = batch.long_lived(windows)
    why = sorted((p["tag"], p["rank"], tuple(p["why"])) for p in refused)
    check(len(kept) == 4 and why == [("w00", 3, ("brief",)), ("w00", 4, ("edge",)), ("w00", 5, ("tape",))],
          "kept: seen on 40 frames or more, with background all round, not a tape; each of the rest with why not", str(why))
    k2, r2 = batch.long_lived(windows, seen=15, round_=0.05)
    check(len(k2) == 6 and [(p["tag"], p["rank"], p["why"]) for p in r2] == [("w00", 5, ["tape"])]
          and batch.refusals(windows["w00"][2], seen=15) == [] and batch.refusals(windows["w00"][3], round_=0.05) == []
          and batch.refusals(windows["w00"][2]) == ["brief"],
          "the rule's two numbers can be asked about (the plants' table does): at 15 frames and 0.05 round, the brief one and the "
          "edge are taken, the tape is not", str([(p["tag"], p["rank"], p["why"]) for p in r2]))
    objs = batch.merged(kept)
    spans = sorted((o["a"], o["b"], o["dark"], len(o["src"])) for o in objs)
    check(spans == [(1, 60, True, 1), (1, 119, False, 2), (50, 119, False, 1)],
          "the bright one seen in both windows is one object; the dark one beside it another; one far off a third", str(spans))
    both = next(o for o in objs if len(o["src"]) == 2)
    check(sorted(both["marks"]) == [1, 50, 60, 119] and both["score"] == 6.0,
          "an object seen in two windows has its marks from both, and the better of its two scores", str(sorted(both["marks"])))
    order = [(o["dark"], o["a"]) for o in batch.ordered(objs)]
    check(order == [(True, 1), (False, 50), (False, 1)], "measured in the order of Find's score, the best first", str(order))

    rows = [dict(strength="weak"), dict(strength="fair"), dict(strength="weak"), dict(strength="strong")]
    check(propose.one_press_rows(rows) == [0, 1, 3] and propose.one_press_rows(rows, 2) == [0, 1]
          and propose.one_press_rows(rows, 9) == [0, 1, 2, 3] and propose.one_press_rows([]) == [],
          "the one press's rule is one function for the window and the command line: the first row, and any other not weak; "
          "or the N most likely where a count is given")

    print("\na list file, and what decides a video's results")
    with tempfile.TemporaryDirectory(prefix="mcdonald-batch-test-") as td:
        f = Path(td) / "list.txt"
        f.write_text("# a comment\nPR113 400 420\nPR149 1-158   # the contact\n/some where/a video.mp4\nDOD_1.mp4\n", encoding="utf-8")
        got = batch.read_list(f)
        check(got == [("PR113", 400, 420), ("PR149", 1, 158), ("/some where/a video.mp4", None, None), ("DOD_1.mp4", None, None)],
              "a list: one video a line, a segment as two numbers or A-B, comments left out", str(got))
        f.write_text("# the sweep's\nid\trelease\tfile\tpass\nPR19\t01\tDOD_111688723.mp4\tyes\nPR001\t06\tDOD_9.mp4\tno\n", encoding="utf-8")
        check(batch.read_list(f) == [("DOD_111688723.mp4", None, None), ("DOD_9.mp4", None, None)],
              "a list with named columns (tools/sweep/videos.tsv) is read by them: the video by its file")
    base = dict(window=400, overlap=30, most=12, skip=[], only=[], audit=59, keep_frames=False)
    a, b = batch.make_of(base), batch.make_of(dict(base, keep_frames=True, note="another line"))
    c, d = batch.make_of(dict(base, most=3)), batch.make_of(dict(base, skip=["layers"]))
    check(a == b and a != c and a != d and len({batch.make_id(x) for x in (a, c, d)}) == 3 and a["mcdonald"] == batch.__version__,
          "a video's make: the version and the options that reach the measuring, not where its frames are kept nor its note")
    sig = inspect.signature(propose.peaks).parameters
    check(batch.STILL == sig["floor"].default and batch.STILL_SIGMA == sig["sigma"].default,
          "a picture that does not change is held to Find's own floor for a candidate, smoothed as Find smooths",
          f"{batch.STILL} and {sig['floor'].default}")

    print("\nthe audit's draw, and what a look at it bounds")
    track = {n: (100.0 + n, 50.0) for n in range(11, 311)}
    w = batch.leverage(track)
    check(abs(w.sum() - 1) < 1e-12 and w[0] == w[-1] and w[0] > 3.9 * w[len(w) // 2] and abs(w[len(w) // 2] - 0.5 / len(w)) < 1e-6,
          "a frame's weight is half its leverage on a straight-line fit: even in the middle, four times that at the ends",
          f"{w[0] / w[len(w) // 2]:.2f}")
    d1, d2 = batch.audit_draw(track, "a.mp4", "object-1"), batch.audit_draw(track, "a.mp4", "object-1")
    d3 = batch.audit_draw(track, "a.mp4", "object-2")
    check(d1 == d2 and d1["drawn"] != d3["drawn"] and sum(x["times"] for x in d1["drawn"]) == 59 and not d1["whole"]
          and [x["k"] for x in d1["drawn"]] == list(range(1, len(d1["drawn"]) + 1))
          and [x["frame"] for x in d1["drawn"]] == sorted(x["frame"] for x in d1["drawn"]),
          "59 draws, the same every time for one object and others for another, numbered in the video's order",
          f"{len(d1['drawn'])} frames")
    short = batch.audit_draw({n: (1.0, 1.0) for n in range(5, 45)}, "a.mp4", "object-1")
    check(short["whole"] and len(short["drawn"]) == 40 and short["draws"] == 40, "a track of 59 frames or fewer is checked whole")
    ub = batch.upper_bound(0, 59)
    check(abs(ub - (1 - 0.05 ** (1 / 59))) < 1e-9 and ub < 0.05 and batch.upper_bound(0, 58) > 0.05,
          "59 draws with none wrong bound the wrong share under 5 %, and 58 do not", f"{100 * ub:.2f} %")
    from math import comb
    p2 = batch.upper_bound(2, 59)
    tail = sum(comb(59, j) * p2 ** j * (1 - p2) ** (59 - j) for j in range(3))
    check(abs(tail - 0.05) < 1e-9 and 0.09 < p2 < 0.12 and batch.upper_bound(59, 59) == 1.0,
          "with some wrong the bound is the exact binomial one: the share at which so few wrong would be seen 1 time in 20",
          f"{100 * p2:.1f} % for 2 of 59")

    print("\na video's lock, and the job script")
    with tempfile.TemporaryDirectory(prefix="mcdonald-batch-test-") as td:
        one, two = batch.Lock(td), batch.Lock(td)
        check(one.take() and not two.take(), "one process a video: a second cannot take a lock that is held")
        one.release()
        check(two.take(), "and can once it is released")
        two.release()
        (Path(td) / batch.LOCK).write_text(json.dumps(dict(host=batch.socket.gethostname(), pid=2 ** 22 + 12345)), encoding="utf-8")
        check(batch.Lock(td).dead() and one.take(), "a lock left by a process that is no longer running is taken over at once")
        one.release()
        (Path(td) / batch.LOCK).write_text(json.dumps(dict(host="elsewhere", pid=1)), encoding="utf-8")
        fresh = not batch.Lock(td).dead()
        old = time.time() - batch.STALE - 5
        os.utime(Path(td) / batch.LOCK, (old, old))
        check(fresh and batch.Lock(td).dead(), "one made on another computer only when it has shown no sign of life for ten minutes")
    units = [dict(k=0, frames=150, width=1920, height=1080, n0=None, n1=None), dict(k=1, frames=9000, width=1920, height=1080, n0=None, n1=None),
             dict(k=2, frames=200, width=1280, height=720, n0=None, n1=None), dict(k=5, frames=9000, width=1280, height=720, n0=101, n1=300)]
    cs = batch.classes(units, 8)
    check(sum(len(c["units"]) for c in cs) == 4 and cs == sorted(cs, key=lambda c: c["minutes"])
          and all(c["mem_mb"] >= batch.resources(u, 8)[0] for c in cs for u in units if u["k"] in c["units"]),
          "the videos in size classes: each in one, a class's memory its largest video's", str([(c["minutes"], c["units"]) for c in cs]))
    check(batch.resources(units[1], 8)[1] > batch.resources(units[3], 8)[1] + 25 and batch.resources(units[1], 4)[1] > batch.resources(units[1], 8)[1]
          and batch.resources(units[1], 8)[0] > batch.resources(units[3], 8)[0] > batch.resources(units[3], 4)[0],
          "a segment is sized by its own frames; fewer CPUs by more time and less memory; a larger picture by more memory")
    check(batch._ranges([0, 1, 2, 5, 7, 8]) == "0-2,5,7-8", "an array's tasks as sbatch takes them")
    u = dict(file="DOD_1.mp4", folder="pr1")
    check(batch.frames_dir("/a/one", u) != batch.frames_dir("/a/two", u) and batch.frames_dir("/a/one", u) == batch.frames_dir("/a/one", u)
          and batch.frames_dir("/a/one", u) != batch.frames_dir("/a/one", dict(u, folder="pr1/segment-1-9")),
          "a unit's frames are in a folder of its own: not another batch's of the same video, nor another part's")
    named = [dict(k=0, name="pr113", id="DOW-UAP-PR113", tag="pr113"), dict(k=1, name="fbi-uap-pr001", id="FBI-UAP-PR001", tag="pr001"),
             dict(k=2, name="lle-uap-pr001", id="LLE-UAP-PR001", tag="pr001")]
    try:
        batch.chosen(named, ["pr999"])
        refused = False
    except SystemExit:
        refused = True
    check([x["k"] for x in batch.chosen(named, ["PR113", "2"])] == [0, 2] and [x["k"] for x in batch.chosen(named, None, ["fbi-uap-pr001"])] == [0, 2]
          and len(batch.chosen(named)) == 3 and refused,
          "--units and --except take videos by name, record id or number, and a name that is no video's is refused")
    with tempfile.TemporaryDirectory(prefix="mcdonald-batch-test-") as td:
        batch.write_json(Path(td) / batch.PLAN, dict(format=batch.FORMAT, options=base, units=[
            dict(u, name=f"v{u['k']}", folder=f"v{u['k']}", tag=f"v{u['k']}", id=f"V{u['k']}", file=f"v{u['k']}.mp4") for u in
            (dict(x, k=i) for i, x in enumerate(units))]))
        said = []
        r = batch.submit(td, cpus=8, throttle=6, extra="--nice=100 -p some_partition", dry=True, say=said.append)
        script = (Path(td) / "batch.sbatch").read_text(encoding="utf-8")
        lines = (Path(td) / "batch_submit.sh").read_text(encoding="utf-8")
        asks = sorted(ln.split()[1].split("=")[0] for ln in script.splitlines() if ln.startswith("#SBATCH"))
        check(asks == ["--job-name", "--ntasks"] and "--partition" not in script and "--account" not in script
              and '--unit "$SLURM_ARRAY_TASK_ID"' in script and "--table" in script,
              "the job script names no partition and no account; a task of an array is one video, and alone it writes the table")
        check(lines.count("-p some_partition") == len(r["classes"]) + 1 and "--dependency=afterany:" in lines and "%" in lines
              and not r["jobs"] and sum(len(c["units"]) for c in r["classes"]) == 4,
              "what the person passes for sbatch is on every line; the table's job waits for the arrays; --slurm-print submits nothing")
        rc = batch.submit(td, cpus=4, extra="--nice=100", dry=True, say=said.append, card=8)
        card = (Path(td) / "batch_submit.sh").read_text(encoding="utf-8").splitlines()[3:]
        big = sorted((batch.resources(u, 4)[0] for u in units), reverse=True)
        c = rc["classes"][0]
        check(len(card) == 2 and card[0].count("--gres=gpu:1") == 1 and "--array" not in card[0] and " -c 16 " in card[0]
              # the script's path is quoted where it needs to be (a Windows path, a folder with a space): it ends .sbatch' there
              and card[0].endswith(" --pool 4)") and "batch.sbatch" in card[0].split(" --pool")[0][-14:]
              and "--units" not in card[0] and "--dependency=afterany:$j0" in card[1]
              and "--gres" not in card[1] and c["card"] == 4 and c["mem_mb"] >= sum(big) and c["mem_mb"] % batch.MEM_STEP == 0
              and c["minutes"] >= 2 * max(batch.resources(u, 4, base["most"])[1] for u in units) and not rc["jobs"],
              "--card: one job given the graphics card in place of the arrays, its videos side by side (no more than there are), "
              "each with its CPUs, the memory of them all; the table's job after it", card[0][card[0].find(" -c "):][:60])
        batch.submit(td, cpus=4, dry=True, say=said.append, card=2, only=["v1", "v3"])
        some = (Path(td) / "batch_submit.sh").read_text(encoding="utf-8").splitlines()[3]
        check(some.endswith("--pool 2 --units 1,3)") and " -c 8 " in some,
              "and with videos chosen (--units, --except) it is told which, by number", some[-30:])
        script = (Path(td) / "batch.sbatch").read_text(encoding="utf-8")
        check('if [ "$#" -gt 0 ]' in script and script.index('--unit "$SLURM_ARRAY_TASK_ID"') < script.index('"$@"') < script.index("--table"),
              "the job script run with words after it (the card's job: --pool N) runs them; an array's task is still one video")
        if shutil.which("bash") and sys.platform != "win32":
            r = subprocess.run(["bash", str(Path(td) / "batch.sbatch"), "--status"], capture_output=True, text=True, env=env_of(td))
            check(r.returncode == 0 and "4 waiting" in r.stdout + r.stderr, "and does so: the script given --status says how the videos stand",
                  (r.stdout + r.stderr).strip()[-80:])
    planted = dict(k=0, frames=1000, width=1920, height=1080, n0=None, n1=None)
    tr, quick = batch.stage_share(only=["track", "report"]), batch.stage_share(skip=list(batch.QUICK))
    S = batch.STAGE_SHARE
    check(batch.stage_share() == 1.0 and 0.15 < quick < 0.25 and abs(tr - (S["track"] + S["report"] + S["ingest"]) / sum(S.values())) < 1e-12
          and batch.classes([planted], 4, 40)[0]["minutes"] == 720 and batch.classes([planted], 4, 40, tr)[0]["minutes"] == 60
          and batch.resources(planted, 4, 40, tr)[0] == batch.resources(planted, 4, 40)[0],
          "a video measured in fewer stages is sized by their share of an object's time (ingest is always run): a planted stretch of 1000 frames with "
          "40 objects followed and reported (--only track,report) is an hour's class, not twelve hours'; its memory is the same",
          f"{tr:.3f}, {quick:.3f}")
    with tempfile.TemporaryDirectory(prefix="mcdonald-batch-test-") as td:
        batch.write_json(Path(td) / batch.PLAN, dict(format=batch.FORMAT, options=dict(base, most=40, only=["report", "track"]),
                                                     units=[dict(planted, name="v0", folder="v0", tag="v0", id="V0", file="v0.mp4")]))
        r = batch.submit(td, cpus=4, dry=True, say=lambda *a: None)
        rc = batch.submit(td, cpus=4, dry=True, say=lambda *a: None, card=2)
        check([c["minutes"] for c in r["classes"]] == [60] and rc["classes"][0]["minutes"] < 60,
              "and the lines written for a batch take the stages from its plan, for arrays and for the card's job alike",
              str([c["minutes"] for c in r["classes"]] + [rc["classes"][0]["minutes"]]))


def test_the_pool_tells_each_video_how_many_share_the_card():
    """`--pool N` starts each video's process with its share of the CPUs and with how many processes share the
    graphics card (`gpu.SHARED_VAR`): in a job given the card each one opens it for itself, and plans its batches on it
    within its part of the card's memory (`gpu.part`). A pool inside a pool's share multiplies."""
    print("\na pool's videos: their CPUs, and how many share the graphics card")
    from mcdonald.progress import CPUS_VAR, cpus
    seen = []

    class Started:
        def __init__(self, cmd, env=None, **kw):
            seen.append(dict(cmd=cmd, env=env))
            self.returncode = 0

        def poll(self):
            return 0

    with tempfile.TemporaryDirectory(prefix="mcdonald-batch-test-") as td:
        batch.write_json(Path(td) / batch.PLAN, dict(format=batch.FORMAT, options=dict(window=400, overlap=30, most=12, skip=[], only=[],
                                                                                     audit=59, keep_frames=False), units=[
            dict(k=k, name=f"v{k}", folder=f"v{k}", tag=f"v{k}", id=f"V{k}", file=f"v{k}.mp4", n0=None, n1=None) for k in range(3)]))
        keep, outer = batch.subprocess.Popen, os.environ.pop(gpu.SHARED_VAR, None)
        batch.subprocess.Popen = Started
        try:
            batch.run_pool(td, 3, say=lambda *a: None)
            alone = list(seen)
            seen.clear()
            os.environ[gpu.SHARED_VAR] = "2"
            batch.run_pool(td, 8, say=lambda *a: None)
        finally:
            batch.subprocess.Popen = keep
            os.environ.pop(gpu.SHARED_VAR, None)
            if outer is not None:
                os.environ[gpu.SHARED_VAR] = outer
    check(len(alone) == 3 and all(x["env"][gpu.SHARED_VAR] == "3" and x["env"][CPUS_VAR] == str(max(1, cpus() // 3))
                                  and x["cmd"][-2:] == ["--unit", str(i)] for i, x in enumerate(alone)),
          "three videos side by side: each is told it has a third of the CPUs, and is one of three on the card",
          str([(x["env"][CPUS_VAR], x["env"][gpu.SHARED_VAR]) for x in alone]))
    check(len(seen) == 3 and all(x["env"][gpu.SHARED_VAR] == "6" for x in seen),
          "a pool of 8 with three videos to do runs three; in a process that is itself one of two on the card, each is one of six")


# ---------------------------------------------------------------- drawn videos, through the command
SAME = ("id", "file", "unit", "folder", "first", "last", "state", "outcome", "proposals", "found", "measured", "object", "object_state",
        "found_strength", "found_score", "found_frames", "found_first", "found_last", "found_dark", "followed_frames", "followed_first",
        "followed_last", "size_px", "dark", "label", "headline", "grade", "rate_px_per_s", "rate_is", "beat_hz", "checklist", "reasons",
        "no_power", "no_power_by_stage", "needs", "mcdonald", "make", "audit_frames")


def table(out):
    d = json.loads((Path(out) / "batch.json").read_text(encoding="utf-8"))
    return d, [{k: r.get(k) for k in SAME} for r in d["rows"]]


def states(out):
    return {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(out).glob("*/batch_state.json"))}


def end_tree(proc):
    """End a batch and the videos it started: asked to stop where the system can ask, ended outright where it cannot."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=120)
    except subprocess.TimeoutExpired:
        proc.kill()


def test_stop_and_go(td):
    print("\na list of drawn videos through a pool, stopped half way and started again")
    vids = Path(td) / "videos"
    vids.mkdir()
    one = drawn(vids, "one", [(80, 80, 5.0, 1.0, 1, FRAMES, 120, 5.0)])
    two = drawn(vids, "two", [(80, 60, 5.0, 1.0, 1, FRAMES, 120, 5.0), (470, 200, -5.0, -0.5, 4, FRAMES, -110, 5.0)], seed=11)
    brief = drawn(vids, "brief", [(80, 80, 6.0, 1.0, 10, 30, 120, 5.0)], seed=3)
    still = drawn(vids, "still", [], seed=5, still=True, n=45)
    gone = drawn(vids, "gone", [(80, 80, 5.0, 1.0, 1, FRAMES, 120, 5.0)], seed=13, n=45)
    lst = Path(td) / "list.txt"
    lst.write_text(f"# drawn for the test\n{one}\n{two}\n{brief}\n{still}\n{gone}\n", encoding="utf-8")
    a, b = Path(td) / "a", Path(td) / "b"

    # planned, with nothing run: --status
    rc, out, err = mcdonald("--list", lst, "--out", a, "--quick", "--status", "--json", td=td)
    d = json.loads(out) if rc == 0 and out.strip() else None
    check(d is not None and set(d) >= {"command", "results", "no_power", "needs", "exit"} and d["command"] == "batch"
          and [u["state"] for u in d["results"]["units"]] == ["waiting"] * 5 and not list(a.glob("*/object-*")),
          "--status plans and says how each video stands, alone on stdout as JSON, with nothing run", f"exit {rc}")
    plan = json.loads((a / batch.PLAN).read_text(encoding="utf-8"))
    check([u["name"] for u in plan["units"]] == ["one", "two", "brief", "still", "gone"] and plan["options"]["skip"] == sorted(batch.QUICK)
          and plan["units"][0]["frames"] == FRAMES, "the plan lists the videos with their frames, and keeps the options")
    gone.unlink()                                             # planned, and no longer there when its turn comes

    # started in a pool of two, and stopped once a video is being measured
    proc = subprocess.Popen([sys.executable, "-m", "mcdonald.cli", "batch", "--out", str(a), "--pool", "2"], env=env_of(td),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {}))
    t0, seen = time.time(), {}
    while time.time() - t0 < 600 and proc.poll() is None:
        try:
            seen = states(a)
        except (OSError, ValueError):                         # a state caught between two names: read it the next time round
            seen = {}
        if any(str(s.get("step", "")).startswith("measuring") for s in seen.values()):
            break
        time.sleep(0.2)
    end_tree(proc)
    rc, out, err = mcdonald("--out", a, "--status", "--json", td=td)
    st = {u["name"]: u["state"] for u in json.loads(out)["results"]["units"]}
    steps = {k: v.get("step") for k, v in seen.items()}          # what each video was doing when the stop came
    check(any(v != "done" for k, v in st.items() if k in ("one", "two")) and "running" not in st.values()
          and set(st.values()) <= {"done", "stopped", "stalled", "waiting", "failed"},
          "stopped half way: --status says which videos are done, which were stopped and which wait",
          f"{st}; last steps seen {steps}")
    half = sorted(p.name for p in (a / "two").glob("object-*")) if (a / "two").exists() else []

    # started again: it goes on, and ends with every video an answer
    rc, out, err = mcdonald("--out", a, "--pool", "2", td=td)
    done = states(a)
    check(rc == 1 and {k: v["state"] for k, v in done.items()} == dict(one="done", two="done", brief="done", still="done", gone="failed"),
          "started again, it goes on to the end: four videos done and the one that is not there failed; the exit says a video failed",
          f"exit {rc}; {dict((k, v['state']) for k, v in done.items())}; had {half}")
    check(max(v["attempts"] for k, v in done.items() if k in ("one", "two")) == 2, "a video stopped half way was taken up a second time")
    logs = "".join(f.read_text(encoding="utf-8", errors="replace") for f in sorted((a / "logs").glob("unit_*.log")))
    check(all("card" in v and (v["card"] or v["card_why"]) for v in done.values()) and logs.count("graphics card:") >= 5
          and ("on the graphics card" in out) == any(v["card"] for v in done.values()),
          "each video says in its log what computes it, and keeps it in its state: the graphics card, or why not",
          str({k: v["card"] or v["card_why"] for k, v in done.items()})[:120])

    # a run left alone, in another folder: the same table
    gone = drawn(vids, "gone", [(80, 80, 5.0, 1.0, 1, FRAMES, 120, 5.0)], seed=13, n=45)
    rc, out, err = mcdonald("--list", lst, "--out", b, "--quick", "--status", td=td)
    gone.unlink()
    rc, out, err = mcdonald("--out", b, "--pool", "3", td=td)
    da, ra = table(a)
    db, rb = table(b)
    diff = [(x["unit"], x["object"], k, x[k], y[k]) for x, y in zip(ra, rb) for k in SAME if x[k] != y[k]]
    check(len(ra) == len(rb) == 6 and not diff, "stopped and started again, the table is the one a run left alone gives: every row, "
          "every label and number", f"{len(ra)} and {len(rb)} rows; {diff[:3]}")
    by = {(r["unit"], r["object"]): r for r in da["rows"]}
    # where a video gave no object, its own row says why (on the macOS runner of 0.5.6 Find kept nothing in "one" and
    # "two", 2026-11-14): say it, and the tail of its log, so a failure there can be read from the runner's log alone
    why = {r["unit"]: (r.get("outcome"), str(r.get("note"))[:160]) for r in da["rows"] if r["object"] is None}
    ks = {u["name"]: u.get("k", i) for i, u in enumerate(json.loads((a / batch.PLAN).read_text(encoding="utf-8"))["units"])}
    tails = {u: (a / "logs" / f"unit_{ks[u]}.log").read_text(encoding="utf-8", errors="replace").splitlines()[-6:]
             for u in ("one", "two") if (u, None) in by and u in ks and (a / "logs" / f"unit_{ks[u]}.log").exists()}
    check(set(by) == {("one", 1), ("two", 1), ("two", 2), ("brief", None), ("still", None), ("gone", None)},
          "one row an object, and one for each video with none", f"{sorted(by, key=str)}; why none: {why}; logs: {tails}")
    if ("two", 2) not in by:                                  # the rest of this test reads that row
        check(False, "an object's row: how Find saw it, how far it was followed, its report's label, how sure, its rate, "
                     "each test's answer", "no row for the second object of 'two'")
        return a, b, vids
    r = by[("two", 2)]
    check(r["object_state"] == "measured" and r["label"] and r["grade"] and r["followed_frames"] >= 40 and r["dark"] is True
          and r["found_frames"] >= 40 and r["rate_px_per_s"] and 140 < r["rate_px_per_s"] < 160 and r["checklist"].get("checked") == "Not yet"
          and r["sheet_looked"] is False and r["mcdonald"] == batch.__version__ and r["seconds"] > 0,
          "an object's row: how Find saw it, how far it was followed, its report's label, how sure, its rate, each test's answer",
          f"{r['label']}, {r['grade']}, {r['rate_px_per_s']} px/s")
    check(by[("brief", None)]["outcome"] == "nothing found" and "seen too briefly" in by[("brief", None)]["note"]
          and by[("brief", None)]["proposals"] >= 1 and (a / "brief" / "brief_refused.png").exists(),
          "a video with nothing that lasts is a row that says so, with a picture of what was refused", by[("brief", None)]["note"])
    check(by[("still", None)]["outcome"] == "still picture" and "is the same at" in by[("still", None)]["note"],
          "a video whose picture does not change is a row that says so, and is not searched", by[("still", None)]["note"][:60])
    check(by[("gone", None)]["state"] == "failed" and by[("gone", None)]["error"] and "gone.mkv" in by[("gone", None)]["error"],
          "a video that fails is a row with its error, and the others were done", str(by[("gone", None)]["error"])[:80])
    t = da["tally"]
    check(t["videos"] == 5 and t["objects"] == 3 and t["by_outcome"] == {"measured": 2, "failed": 1, "nothing found": 1, "still picture": 1}
          and sum(t["by_label"].values()) == 3 and t["other_make"] == 0,
          "the table's counts: videos by what became of them, objects by their report's label", str(t["by_outcome"]))
    tsv = (a / "batch.tsv").read_text(encoding="utf-8").splitlines()
    md = (a / "batch.md").read_text(encoding="utf-8")
    check(len(tsv) == 7 and len(set(len(ln.split("\t")) for ln in tsv)) == 1 and tsv[0].split("\t")[:3] == ["id", "release", "file"]
          and "check_checked" in tsv[0] and "provisional" in md and "| two |" in md and "failed:" in md,
          "batch.tsv has a row an object under one header; batch.md says the reports are provisional and lists each video")

    print("\nwhat is done is not done twice; other options are another make")
    before = {k: (v["finished"], v["attempts"]) for k, v in states(a).items()}
    stamp = (a / "two" / "object-1" / "two_case.json").stat().st_mtime_ns
    rc, out, err = mcdonald("--out", a, td=td)
    after = {k: (v["finished"], v["attempts"]) for k, v in states(a).items()}
    check(all(after[k] == before[k] for k in ("one", "two", "brief", "still")) and after["gone"][1] == before["gone"][1] + 1
          and (a / "two" / "object-1" / "two_case.json").stat().st_mtime_ns == stamp,
          "run again, the done videos are left as they are, and the failed one is tried again")
    rc, out, err = mcdonald("--out", a, "--most", "1", "--status", "--json", td=td)
    us = {u["name"]: u for u in json.loads(out)["results"]["units"]}
    check(us["two"]["state"] == "done" and us["two"]["make_same"] is False and "another version or with other options" in err,
          "with another cap the done videos are of another make: left as they are, and --status says so")
    rc, out, err = mcdonald("--out", a, "--again", "two", td=td)
    d2, r2 = table(a)
    aside = [p for p in a.iterdir() if p.name.startswith("two.before-")]
    two_rows = [r for r in d2["rows"] if r["unit"] == "two"]
    check(len(aside) == 1 and (aside[0] / "object-2" / "two_case.json").exists() and len(two_rows) == 1 and two_rows[0]["found"] == 2
          and two_rows[0]["measured"] == 1 and d2["tally"]["other_make"] == 1 and "another version of mcdonald, or with other options, than the rest" in
          (a / "batch.md").read_text(encoding="utf-8"),
          "--again does a video again by the new options, its old folder moved aside; two objects found, one measured, one listed; "
          "and the table says which videos are of another make", f"{len(two_rows)} rows, other make {d2['tally']['other_make']}")
    return a, b, vids


def test_folder(a, b, vids, td):
    print("\na video's folder: its objects, its index, its audit, and one case file")
    f = b / "two"
    names = sorted(p.name for p in f.iterdir())
    kept = Path(td) / "home" / "frames"
    check({"batch_state.json", "find", "object-1", "object-2", "two_batch.json", "two_batch.mcdonald", "two_objects.json", "two_objects.md"}
          <= set(names) and (not kept.exists() or not any(kept.iterdir())),
          "the folder holds Find's proposals, each object, the index, the rows and the case file; the frames are gone", str(names))
    idx = json.loads((f / "two_objects.json").read_text(encoding="utf-8"))
    how = idx["objects"][0]["chosen_as"]
    check(len(idx["objects"]) == 2 and how.startswith("agent: spot ") and "with nobody looking" in how and idx["objects"][0]["placed_by"] == ["agent"],
          "each object's marks are recorded as taken by the batch's rule with nobody looking, never as a person's", how[:70])
    case_md = (f / "object-1" / "two_case.md").read_text(encoding="utf-8")
    check("decided by an agent, not by a person looking at the frames" in case_md and "provisional" in case_md,
          "and its report says so on its face, and that its numbers are provisional")
    m = share.read(f / "two_batch.mcdonald")
    check(m["made"]["agent"] and m["made"]["by"] == "mcdonald batch" and "nobody looking" in m["thread"][0]["text"]
          and sum(1 for x in m["files"] if x["path"].endswith("_case.json")) == 2 and m["video"]["name"] == "two.mkv",
          "the case file is a shared file like any other: the video by name and SHA-256, both objects, a note saying how it was made")

    from mcdonald import rerun
    said, was = [], dict(os.environ)
    os.environ.update(env_of(td))                             # the run made again is this checkout's, its frames this test's
    try:
        r = rerun.rerun_file(b / "one" / "one_batch.mcdonald", Path(td) / "rerun", say=said.append, strict=True, also=[vids])
    except Exception as e:                                    # noqa: BLE001
        r = dict(reruns=False, error=f"{type(e).__name__}: {e}", objects={})
    finally:
        os.environ.clear()
        os.environ.update(was)
    check(r["reruns"] and list(r["objects"]) == ["object-1"] and not r["objects"]["object-1"]["differences"],
          "the case file measures again to its numbers by `mcdonald run` on its marks: what the batch gives is what `run` gives",
          r.get("error") or str(r["objects"].get("object-1", {}).get("differences", [])[:2]))

    obj = b / "two" / "object-1"
    au = json.loads((obj / "two_audit.json").read_text(encoding="utf-8"))
    from PIL import Image
    sheet = Image.open(obj / "two_audit.png")
    check(au["frames"] > 59 and au["draws"] == 59 and not au["whole"] and au["looked"] is None and au["sheet"] == "two_audit.png"
          and sheet.size[0] == 10 * 96 * 3 and len(au["drawn"]) <= 59,
          "each object has its audit: 59 draws from its track, and a sheet with a tile for each frame drawn", f"{len(au['drawn'])} frames of {au['frames']}")
    d = au["drawn"][0]
    tile = np.asarray(sheet.convert("L"), float)[:96 * 3, :96 * 3]
    check(tile[96 * 3 // 2 - 6:96 * 3 // 2 + 6, 96 * 3 // 2 - 6:96 * 3 // 2 + 6].mean() > tile.mean() + 60,
          "and the tile is the video's own pixels round the track: the bright disc is in its middle", f"frame {d['frame']}")
    rc, out, err = mcdonald("--audit", obj, td=td)
    check(rc == 0 and "Nobody has recorded a look" in out, "--audit says what was drawn, and that nobody has looked yet", out.strip()[:80])
    rc, out, err = mcdonald("--audit", obj, "--wrong", "none", "--by", "A. Reader", "--json", td=td)
    got = json.loads(out)["results"]["audits"]["object-1"]["looked"] if rc == 0 else {}
    check(got.get("by") == "A. Reader" and got.get("wrong") == [] and got.get("agent") is False and 0.049 < got.get("bound", 1) < 0.05
          and "under 5.0 %" in err,
          "a look with none wrong is recorded with who looked, and bounds the wrong share of the track's weight under 5 %", err.strip()[-90:])
    rc, out, err = mcdonald("--audit", obj, "--wrong", "3,7", "--by", "an agent", "--agent", td=td)
    again = json.loads((obj / "two_audit.json").read_text(encoding="utf-8"))["looked"]
    check(again["wrong"] == [3, 7] and again["agent"] and again["bound"] > 0.08 and "an agent (an AI agent)" in out,
          "a look that found frames wrong records which, and the bound that follows", f"{100 * again['bound']:.1f} %")
    rc, out, err = mcdonald("--audit", obj, "--wrong", "999", td=td)
    check(rc != 0 and "numbered 1 to" in err, "a number the sheet does not have is refused", f"exit {rc}")
    rc, out, err = mcdonald("--out", b, "--table", td=td)
    row = next(r for r in json.loads((b / "batch.json").read_text(encoding="utf-8"))["rows"] if r["unit"] == "two" and r["object"] == 1)
    check(row["audit_looked"] is True and row["audit_wrong"] == 2 and row["audit_bound"] == again["bound"],
          "--table writes the table again from the folders as they are now: the look is in the object's row")

    print("\na scheduler's pause, taken out of the times")
    from datetime import datetime, timezone
    t0, t1 = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc), datetime(2026, 1, 1, 11, 0, tzinfo=timezone.utc)
    ps = [(datetime(2026, 1, 1, 10, 30, tzinfo=timezone.utc), datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc), "held")]
    check(batch._overlap(t0, t1, ps) == 1800 and batch._overlap(t0, t0, ps) == 0 and batch._overlap(None, t1, ps) == 0,
          "the seconds of a unit's run that lie in a pause")
    (b / batch.PAUSES).write_text("# from\tto\twhat\n2000-01-01T00:00+00:00\t2100-01-01T00:00+00:00\tthe whole test, held\n", encoding="utf-8")
    rc, out, err = mcdonald("--out", b, "--table", td=td)
    d = json.loads((b / "batch.json").read_text(encoding="utf-8"))
    two = next(r for r in d["rows"] if r["unit"] == "two" and r["object"] == 1)
    check(rc == 0 and two["paused"] == "yes" and two["paused_s"] > 0 and abs(two["running_s"] + two["paused_s"] - two["unit_seconds"]) < 0.2
          and two["seconds_paused"] == two["seconds"] and d["tally"]["paused"].get("yes", 0) >= 4
          and "held some jobs stopped" in (b / "batch.md").read_text(encoding="utf-8"),
          "with batch_pauses.tsv a unit's time in a pause is taken out (`running_s`), an object's is counted, and batch.md says so",
          f"{two['unit_seconds']} s, of it {two['paused_s']} paused")
    (b / batch.PAUSES).unlink()
    rc, out, err = mcdonald("--out", b, "--table", td=td)
    d = json.loads((b / "batch.json").read_text(encoding="utf-8"))
    check(all(r.get("paused") is None for r in d["rows"]) and d["tally"]["paused"] == {"not said": 5},
          "with no pauses given, nothing is taken out and the rows say nothing was said")


def test_segment(td):
    print("\na named part of a video, and a video given on the command line")
    vids = Path(td) / "videos"
    one = vids / "one.mkv"
    c = Path(td) / "c"
    rc, out, err = mcdonald(f"{one}:11-70", "--out", c, "--quick", "--most", "1", "--json", td=td)
    try:
        d = json.loads(out)
    except ValueError:
        d = {}
    check(d.get("command") == "batch", "with --json a run prints one object alone on stdout, whatever its steps say on the way",
          f"stdout begins {out[:60]!r}")
    rows = json.loads((c / "batch.json").read_text(encoding="utf-8"))["rows"] if (c / "batch.json").exists() else []
    check(rc == 0 and len(rows) == 1 and rows[0]["first"] == 11 and rows[0]["last"] == 70 and rows[0]["folder"] == "one/segment-11-70"
          and rows[0]["followed_first"] >= 11 and (c / "one" / "segment-11-70" / "object-1" / "one_case.json").exists()
          and d.get("results", {}).get("tally", {}).get("objects") == 1,
          "a part of a video (VIDEO:FIRST-LAST) is searched and measured alone, in its segment's folder", f"exit {rc}; {err[-200:] if rc else ''}")
    from mcdonald import segments
    seg = segments.listed(c / "one", "one")
    check(len(seg) == 1 and (seg[0].n0, seg[0].n1) == (11, 70), "and `mcdonald segments` lists it as it lists any segment")

    print("\nhow deep a batch goes: Find only, Find and the link only, and how many of Find's rows are kept")
    two = vids / "two.mkv"
    f = Path(td) / "find-only"
    rc, out, err = mcdonald(two, "--out", f, "--most", "0", "--keep", "5", td=td)
    d, rows = table(f)
    wins = json.loads((f / "two" / "find" / "w00.json").read_text(encoding="utf-8"))
    check(rc == 0 and len(rows) == 1 and d["rows"][0]["outcome"] == "listed" and d["rows"][0]["found"] == 2 and not list((f / "two").glob("object-*"))
          and "none was measured" in d["rows"][0]["note"] and d["tally"]["by_outcome"] == {"listed": 1},
          "--most 0 stops after Find: the spots that lasted are listed and none is followed or measured", d["rows"][0]["note"])
    check(len(wins["proposals"]) <= 5 and wins["proposals"][0]["rank"] == 1 and {"track", "mark_at", "seen_in", "score"} <= set(wins["proposals"][0])
          and d["make"]["rule"]["keep"] == 5 and batch.make_of(dict(d["options"], keep=30)) != d["make"],
          "--keep says how many of Find's rows each stretch keeps, as `look --propose --json` gives them; it is part of the make",
          f"{len(wins['proposals'])} rows")
    g = Path(td) / "link-only"
    rc, out, err = mcdonald(two, "--out", g, "--only", "track,report", td=td)
    d, rows = table(g)
    case = json.loads((g / "two" / "object-1" / "two_case.json").read_text(encoding="utf-8"))
    check(rc == 0 and len(rows) == 2 and all(r["followed_frames"] >= 40 for r in d["rows"]) and set(case["stages"]) <= {"ingest", "track"}
          and (g / "two" / "object-1" / "two_autotrack.csv").exists() and d["rows"][0]["seconds"] < 0.5 * 20,
          "--only track,report stops after the link: each object is followed, its track kept, and nothing is measured",
          f"stages {sorted(case['stages'])}; {d['rows'][0]['seconds']} s")


def test_files_reach_the_disk_before_their_name(td):
    print("\na file is on the disk before it has its name (KA6)")
    calls, real_fsync, real_replace = [], batch.os.fsync, batch.os.replace

    def fsync(fd):
        calls.append(("fsync", os.path.isdir(f"/proc/self/fd/{fd}") if sys.platform.startswith("linux") else None))
        return real_fsync(fd)

    def replace(a, b):
        calls.append(("replace", Path(b).name))
        return real_replace(a, b)
    batch.os.fsync, batch.os.replace = fsync, replace
    try:
        f = batch.write_json(Path(td) / "durable.json", dict(a=1, b=[1, 2]))
    finally:
        batch.os.fsync, batch.os.replace = real_fsync, real_replace
    kinds = [c[0] for c in calls]
    check(kinds[:2] == ["fsync", "replace"] and json.loads(f.read_text(encoding="utf-8")) == dict(a=1, b=[1, 2])
          and not list(Path(td).glob(".durable.json.*")),
          "write_json sends the file to the disk (fsync) before it renames it, and leaves no part behind", str(calls))
    if sys.platform != "win32":
        check(kinds == ["fsync", "replace", "fsync"] and (calls[2][1] in (True, None)),
              "and then the folder's entry for it", str(calls))
    w = Path(td) / "w00.json"
    for text, why in ((b"", "empty"), (b"\0" * 64, "empty"), (b'{"window": "w00", "n0": 1, "n1": 4', "unreadable"),
                      (json.dumps(dict(window="w01", n0=1, n1=40, proposals=[])).encode(), "not this window's"),
                      (json.dumps(dict(window="w00", n0=1, n1=40)).encode(), "not this window's")):
        w.write_bytes(text)
        got = batch.window_file(w, "w00", 1, 40)
        check(got == (None, why), f"a window's file that is {why} ({len(text)} bytes) is not taken as searched", str(got))
    w.write_bytes(json.dumps(dict(window="w00", n0=1, n1=40, proposals=[])).encode())
    check(batch.window_file(w, "w00", 1, 40)[0] == dict(window="w00", n0=1, n1=40, proposals=[]) and
          batch.window_file(Path(td) / "w99.json", "w99", 1, 40) == (None, "missing"),
          "a window searched with nothing in it reads back as searched; one with no file is missing")


def test_resumed_after_a_crash(td):
    print("\na video taken up again after its computer died: files left with a name and no data (KA6)")
    vids = Path(td) / "videos"
    v = drawn(vids, "crash", [(60, 60, 3.0, 1.0, 1, 120, 120, 5.0)], n=120, seed=17)
    whole, died, done = Path(td) / "crash-whole", Path(td) / "crash-died", Path(td) / "crash-done"
    opts = ("--window", "60", "--overlap", "10", "--only", "track,report", "--most", "2")
    rc, out, err = mcdonald(v, "--out", whole, *opts, td=td)
    dw, rw = table(whole)
    rec = json.loads((whole / "crash" / "crash_batch.json").read_text(encoding="utf-8"))
    check(rc == 0 and len(rec["windows"]) == 3 and len(rw) == 1 and rw[0]["object"] == 1 and rw[0]["followed_frames"],
          "left alone, the video's three windows give one object, followed", f"exit {rc}; {len(rec['windows'])} windows; {rw}")
    # as a computer that died during Find's second window leaves it: the first two files named and empty or cut short,
    # the unit's state "running" for a process that is gone, nothing after Find
    shutil.copytree(whole, died)
    u = died / "crash"
    for p in list(u.glob("object-*")) + list(u.glob("crash_objects.*")) + list(u.glob("crash_batch.mcdonald")) + list(u.glob("*.png")):
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    keep = ("format", "make", "unit", "video", "picture", "frames", "size", "fps", "windows", "frames_mb")
    (u / "crash_batch.json").write_text(json.dumps({k: v for k, v in rec.items() if k in keep}), encoding="utf-8")
    st = json.loads((u / "batch_state.json").read_text(encoding="utf-8"))
    st.update(state="running", step="Find, window 2 of 3 (frames 51-110)", finished=None, pid=2 ** 22 + 7, host="a-computer-that-died")
    (u / "batch_state.json").write_text(json.dumps(st), encoding="utf-8")
    w0, w1 = (whole / "crash" / "find" / "w00.json").read_bytes(), (whole / "crash" / "find" / "w01.json").read_bytes()
    (u / "find" / "w00.json").write_bytes(b"")
    (u / "find" / "w01.json").write_bytes(w1[:len(w1) // 2])
    rc, out, err = mcdonald("--out", died, td=td)
    said = out + err
    dd, rd = table(died)
    again = json.loads((u / "crash_batch.json").read_text(encoding="utf-8")).get("searched_again") or []
    diff = [(k, x[k], y[k]) for x, y in zip(rw, rd) for k in SAME if x[k] != y[k]]
    check(rc == 0 and [(x["window"], x["why"]) for x in again] == [("w00", "empty"), ("w01", "unreadable")]
          and "is empty: the window is searched again" in said and "is unreadable: the window is searched again" in said,
          "taken up again, a window whose file is empty or cut short is searched again, and the run says so",
          f"exit {rc}; {again}")
    same_files = [(batch.read_json(u / "find" / n) or {}).get("proposals") == json.loads(b)["proposals"]
                  for n, b in (("w00.json", w0), ("w01.json", w1))]
    check(all(same_files) and len(rd) == len(rw) == 1 and not diff and "searched again" in (dd["rows"][0]["note"] or ""),
          "and the table is the one the video left alone gives, every label and number; its row says what was searched again",
          f"{same_files}; {diff[:3]}; note {dd['rows'][0]['note']}")
    # a unit whose state reached the disk as done and whose record did not
    shutil.copytree(whole, done)
    (done / "crash" / "crash_batch.json").write_bytes(b"")
    rc, out, err = mcdonald("--out", done, td=td)
    dn, rn = table(done)
    diff = [(k, x[k], y[k]) for x, y in zip(rw, rn) for k in SAME if x[k] != y[k]]
    check(rc == 0 and "does not read back whole: it is taken up again" in out + err and len(rn) == 1 and not diff,
          "a video whose state says done but whose record is empty is taken up again, and gives the same table",
          f"exit {rc}; {diff[:3]}")


def drawn_frames(td, name, grey, n):
    """A video drawn here, lossless, from `grey(k)` (H x W grey levels) for frames 1 to n."""
    from PIL import Image
    src = Path(td) / f"src-{name}"
    src.mkdir(parents=True, exist_ok=True)
    for k in range(1, n + 1):
        Image.fromarray(np.clip(np.round(grey(k)), 0, 255).astype(np.uint8)).save(src / f"f{k:05d}.png")
    out = Path(td) / f"{name}.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "30000/1001", "-start_number", "1", "-i", str(src / "f%05d.png"),
                    "-c:v", "ffv1", "-pix_fmt", "gray", str(out)], check=True)
    shutil.rmtree(src)
    return out


def turning(td):
    """PR169 drawn as test_measurement's TurningClip draws it: a spot 7 px wide that flies right at 6 px a frame, slows to
    a third of a pixel a frame as it turns through a right angle (frames 25-40), and flies down. Find sees it before the
    turn and after it, two rows of fewer than 40 frames each."""
    from scipy import ndimage
    rng = np.random.default_rng(7)
    sky = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 6.0) * 80 + 60
    yy, xx = np.mgrid[0:H, 0:W]
    p, path = np.array([60.0, 80.0]), {}
    for n in range(1, 71):
        path[n] = (float(p[0]), float(p[1]))
        u = min(max((n - 25) / 15, 0.0), 1.0)
        ang = 0.5 * np.pi * u
        p = p + 6.0 * (1.0 - 0.95 * np.sin(np.pi * u)) * np.array([np.cos(ang), np.sin(ang)])
    grey = lambda n: sky + 120 * np.exp(-0.5 * ((xx - path[n][0]) ** 2 + (yy - path[n][1]) ** 2) / 2.0 ** 2)
    return drawn_frames(Path(td) / "videos", "turning", grey, 70), path


def flock(td, n=120):
    """Three bright points that fly together, each weaving on its own about its place in the group (2 px, at its own
    period), 20-30 px apart: a group that `groups` follows point by point."""
    from scipy import ndimage
    rng = np.random.default_rng(23)
    sky = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 6.0) * 80 + 60
    yy, xx = np.mgrid[0:H, 0:W]
    places = [(0.0, 0.0, 17.0), (24.0, 14.0, 11.0), (8.0, -22.0, 23.0)]

    def at(k, i):
        dx, dy, period = places[i]
        return (80 + 3.0 * k + dx + 2.0 * np.sin(2 * np.pi * k / period), 150 + 0.5 * k + dy + 2.0 * np.cos(2 * np.pi * k / (period + 4)))

    def grey(k):
        g = sky.copy()
        for i in range(3):
            x, y = at(k, i)
            g = g + 120 * (np.hypot(xx - x, yy - y) <= 3.5)
        return g
    return drawn_frames(Path(td) / "videos", "flock", grey, n), at


def test_the_rule_of_version_2(td):
    print("\nthe batch's rule, version 2: Find's join (B5)")
    base = dict(window=400, overlap=30, most=None, skip=[], only=[], audit=59, keep_frames=False)
    mk = batch.make_of(base)
    check(batch.RULE == 2 and mk["rule"]["version"] == 2 and mk["rule"]["join"] is True and batch.rule_of(mk) == 2
          and batch.rule_of(dict(mk, rule={k: v for k, v in mk["rule"].items() if k not in ("version", "join")})) == 1,
          "a unit's make says which version of the batch's rule made it, and one made before versions were kept is version 1")
    w = Path(td) / "w07.json"
    w.write_text(json.dumps(dict(window="w07", n0=1, n1=40, proposals=[])), encoding="utf-8")
    check(batch.window_file(w, "w07", 1, 40, join=True) == (None, "made without Find's join")
          and batch.window_file(w, "w07", 1, 40)[0] is not None,
          "a window's file that rule 1 made, with no join, is not taken as searched by rule 2")
    v, path = turning(td)
    one, two = Path(td) / "turn-1", Path(td) / "turn-2"
    rc, out, err = mcdonald(v, "--out", two, "--only", "track,report", td=td)
    d, rows = table(two)
    r = d["rows"][0] if d["rows"] else {}
    wins = json.loads((two / "turning" / "find" / "w00.json").read_text(encoding="utf-8"))
    on = [p for p in wins["proposals"] if len(p["pieces"]) == 2]
    check(rc == 0 and len(rows) == 1 and r.get("object") == 1 and r.get("found_pieces") == 2 and r.get("rule") == 2
          and r.get("followed_frames", 0) >= 60 and wins["join"] is True and len(on) == 1,
          "a spot that turns, which Find sees as two rows of fewer than 40 frames each, is one object of the rule, found in "
          "two pieces and followed through the turn", f"exit {rc}; {[(x.get('object'), x.get('found_pieces'), x.get('followed_frames')) for x in d['rows']]}")
    # WS9: with no cap (the default, MOST = None) nothing is past the cap. `objs[None:]` once listed every object as well
    # as measuring it: the run said "the first N are measured, N listed" and the case file "The first None were measured
    # and N more are listed" (0.6.0 to 0.6.2).
    import re
    import zipfile
    rec = json.loads((two / "turning" / "turning_batch.json").read_text(encoding="utf-8"))
    shared = two / "turning" / ((rec.get("case_file") or {}).get("file") or "-")
    words = zipfile.ZipFile(shared).read("share.json").decode("utf-8") if shared.is_file() else ""
    check(rc == 0 and shared.is_file() and "first None" not in words and "more are listed" not in words
          and not re.search(r"the first \d+ are measured", out + err),
          "with no cap every object is measured and none is said to be listed: the run and the case file",
          f"{shared.name if shared.is_file() else 'no case file'}; {'first None' in words}; "
          f"{re.findall(r'the first [0-9]+ are measured[^;]*', out + err)}")
    plan = json.loads((two / batch.PLAN).read_text(encoding="utf-8"))
    rc2, out2, err2 = mcdonald("--out", two, "--most", "3", "--status", td=td)
    capped = json.loads((two / batch.PLAN).read_text(encoding="utf-8"))["options"]["most"]
    rc3, out3, err3 = mcdonald("--out", two, "--most", "all", "--status", td=td)
    lifted = json.loads((two / batch.PLAN).read_text(encoding="utf-8"))["options"]["most"]
    check(plan["options"]["most"] is None and batch.MOST is None and capped == 3 and lifted is None and rc2 == rc3 == 0,
          "by default every object is measured (the plan keeps no cap); --most M sets a cap and --most all lifts it",
          f"{plan['options']['most']}, {capped}, {lifted}")
    brief = [p for p in wins["proposals"] if len(p["pieces"]) == 1 and p["seen_in"] >= 6 and
             np.median([np.hypot(xy[0] - path[int(k)][0], xy[1] - path[int(k)][1]) for k, xy in p["track"].items()]) < 2.0]
    check(not brief, "and neither of its pieces is left on the list as a row of its own", str([(p["frames"], p["seen_in"]) for p in brief]))
    # the same video by rule 1's list: its window searched without the join, read by rule 2's code, is searched again
    shutil.copytree(two, one)
    for p in (one / "turning").glob("object-*"):
        shutil.rmtree(p)
    rec = json.loads((one / "turning" / "turning_batch.json").read_text(encoding="utf-8"))
    (one / "turning" / "turning_batch.json").write_text(json.dumps({k: rec[k] for k in ("format", "make", "unit", "video", "picture",
                                                                                         "frames", "size", "fps", "windows")}), encoding="utf-8")
    st = json.loads((one / "turning" / "batch_state.json").read_text(encoding="utf-8"))
    (one / "turning" / "batch_state.json").write_text(json.dumps(dict(st, state="stopped")), encoding="utf-8")
    (one / "turning" / "find" / "w00.json").write_text(json.dumps(dict(wins, join=False)), encoding="utf-8")
    rc, out, err = mcdonald("--out", one, td=td)
    d1, rows1 = table(one)
    check(rc == 0 and "made without Find's join: the window is searched again" in out + err and rows1 == rows,
          "a folder whose window was searched without the join is searched again, and gives version 2's table", f"exit {rc}")


def test_members_of_a_group(td):
    print("\nthe second pass: each member of a group an object of its own (D2)")
    v, at = flock(td)
    m, no = Path(td) / "flock-m", Path(td) / "flock-no"
    rc, out, err = mcdonald(v, "--out", m, "--quick", td=td)
    d, rows = table(m)
    groups = [r for r in d["rows"] if r.get("members_split")]
    members = [r for r in d["rows"] if r.get("member_of") is not None]
    print(f"    rows: {[(r['object'], r.get('several'), r.get('members'), r.get('members_split'), r.get('member_of'), r.get('member'), r.get('followed_frames'), r.get('label')) for r in d['rows']]}")
    check(rc == 0 and groups and len(members) >= 2 and all(r["member_of"] in {g["object"] for g in groups} for r in members)
          and sum(g["members_split"] for g in groups) == len(members) and d["tally"]["members"] == len(members),
          "a group's members, each followed on 60 frames or more, are objects of their own, each a row that names its group",
          f"exit {rc}; {len(groups)} groups, {len(members)} members")
    if not members:
        return
    k = members[0]["object"]
    mf = m / "flock" / f"object-{k}"
    case = json.loads((mf / "flock_case.json").read_text(encoding="utf-8"))
    idx = json.loads((m / "flock" / "flock_objects.json").read_text(encoding="utf-8"))
    chosen = next(o["chosen_as"] for o in idx["objects"] if o["object"] == k)
    check(all(r["object_state"] == "measured" and r["label"] for r in members) and "groups" not in case["stages"]
          and {"track", "flicker", "tether", "kinematics"} <= set(case["stages"]) and (mf / "flock_audit.json").exists()
          and chosen.startswith("agent: member ") and "`mcdonald batch` made it an object of its own, with nobody looking" in chosen,
          "each member is measured with every stage asked for but the groups stage, has its audit, and its marks say the "
          "batch's second pass took it with nobody looking", f"stages {sorted(case['stages'])}; {chosen[:60]}")
    mani = share.read(m / "flock" / "flock_batch.mcdonald")
    paths = [x["path"] for x in mani["files"]]
    check(not [p for p in paths for r in members if f"/object-{r['object']}/" in p] and any("/object-1/" in p for p in paths)
          and "members of groups" in mani["thread"][0]["text"] and f"object-{k}/*" in mani.get("left_out", []),
          "the case file holds the objects of Find's rule and leaves the members out, and its note says so")
    # stopped half way through the members: the one not finished is measured again, the others are left
    stamps = {r["object"]: (m / "flock" / f"object-{r['object']}" / "flock_case.json").stat().st_mtime_ns for r in members}
    (mf / "flock_case.json").unlink()
    rec = json.loads((m / "flock" / "flock_batch.json").read_text(encoding="utf-8"))
    rec["members_measured"], rec["audited"] = False, False
    (m / "flock" / "flock_batch.json").write_text(json.dumps(rec), encoding="utf-8")
    st = json.loads((m / "flock" / "batch_state.json").read_text(encoding="utf-8"))
    (m / "flock" / "batch_state.json").write_text(json.dumps(dict(st, state="stopped")), encoding="utf-8")
    rc, out, err = mcdonald("--out", m, td=td)
    d2, rows2 = table(m)
    again = {r["object"]: (m / "flock" / f"object-{r['object']}" / "flock_case.json").stat().st_mtime_ns for r in members}
    check(rc == 0 and again[k] != stamps[k] and all(again[j] == stamps[j] for j in stamps if j != k) and rows2 == rows,
          "taken up again half way through the members, the one not finished is measured again and the rest are left; the "
          "table is the same", f"exit {rc}")
    rc, out, err = mcdonald(v, "--out", no, "--quick", "--no-members", td=td)
    dn, rn = table(no)
    check(rc == 0 and not [r for r in dn["rows"] if r.get("member_of") is not None] and dn["make"]["members"] is False
          and len(dn["rows"]) == len(d["rows"]) - len(members) and dn["make"] != d["make"],
          "--no-members leaves the groups whole: no member rows, and another make", f"{len(dn['rows'])} rows")


def main():
    if shutil.which("ffmpeg") is None:
        print("SKIP  ffmpeg is not here")
        return 0
    test_rules()
    test_the_pool_tells_each_video_how_many_share_the_card()
    with tempfile.TemporaryDirectory(prefix="mcdonald-batch-test-") as td:
        test_files_reach_the_disk_before_their_name(td)
        a, b, vids = test_stop_and_go(td)
        test_folder(a, b, vids, td)
        test_segment(td)
        test_resumed_after_a_crash(td)
        test_the_rule_of_version_2(td)
        test_members_of_a_group(td)
    print(f"\n{'ALL PASS' if not FAIL else 'FAILED: ' + '; '.join(FAIL)}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
