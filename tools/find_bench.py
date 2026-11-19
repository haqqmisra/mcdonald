"""How often is Find's first row on the object? -- scored on clips whose objects are labelled, by the rule of the
RASTI methods paper's intercomparison.

`mcdonald look VIDEO --propose --more --json` (the window's Track -> Find the object) orders a list of what moves
against the background. tools/find_rank.py holds that list on the 11 recorded cases; this holds it on the labelled
clips of three sets, several hundred objects, so that a change to Find is judged object by object:

    infrared   Svanström et al. (2021): 365 clips, 320 x 256 at 30 fps, from a camera that follows its target;
               432 labelled objects of 60 frames or more (airplanes, birds, drones, helicopters)
    visible    the same set's 285 visible clips, 640 x 512 at 30 fps; 405 such objects
    galileo    the five Galileo flyers of the PR135 paper: 640 x 512 at 60 fps, a still camera, the bird's point track

    python3 tools/find_bench.py RUN --submit --sbatch "--nice=1000 --constraint=avx2"   # Find on the dev part, scored
    sbatch --array=0-87 tools/find_bench.sbatch RUN --run     # the same by hand: Find in 88 tasks of one CPU...
    sbatch tools/find_bench.sbatch RUN                        # ...and the score, once they are done
    python3 tools/find_bench.py --compare RUN_A RUN_B         # object by object: gained and lost at the top
    python3 tools/find_bench.py --same RUN_A RUN_B            # is Find's JSON the same, clip by clip?
    python3 tools/find_bench.py RUN --run --clips IR_BIRD_005 # one clip, here (inside a Slurm job), and its score

Everything but --submit imports the package (the score calls `propose.shortlist`): run it through Slurm (srun) where
there is a queue. --sets and --clips narrow any of them.

**The rule** (the paper's, `ctap_score.py` of the study): a row of Find's list is *on* an object when it shares 3
frames or more with the object's labelled track and more than 70 % of the frames they share put the row inside the
labelled box grown by 4 px on every side (galileo: within 10 px of the track's point, as its tracks have no box).
Per object: is the **first row** on it (`top`); is a row of the **shortlist** on it -- the rows a person is shown,
`propose.shortlist`: the first three and any other within a quarter of the best score, at most 8; is **any** row
(`look --more` keeps up to 30); the share of the object's frames covered by rows on it; their median distance from
the box's centre. Per clip (infrared and visible, whose labels are complete): Find's **output on nothing**, the first
row's positions (one on each frame it was seen) that fall on no labelled object, per frame of the clip; the same for
the shortlist; and the rows on no labelled object, as the study counted them. Frames of a labelled object too short
to have a track (under 60 frames) are left out of all of it. Find's wall and CPU seconds and peak memory per clip.

**What moves that is not labelled.** The labels mark the object each clip was filmed for, so a row on a second
aircraft, a car or a bird crossing the frame counts as output on nothing. tools/find_bench_movers.tsv
(tools/find_movers.py, method section 83) holds rows of Find's list on no labelled object that were looked at and
judged -- a real moving object (`mover`), scenery, or can't tell -- on the development part. Output on nothing is
reported both ways: all of it, as the paper counted it (`top_off_marks`, `top_off_per_frame`, `short_*`, `rows_off`),
and less the positions on a listed mover, held as a labelled object is (its judged track, a box max(3, size / 2) px
either side, grown by 4 px): `top_mover_marks`, `top_off_less_movers_per_frame` and the shortlist's. A first row on a
listed mover (`top_mover`; the objects' `top_is_mover`) is counted apart from one on nothing else.

A change to Find is worth keeping when, on the dev part, the first row is on more objects WITHOUT more output on
nothing (`top_off_per_frame` must not rise), the Galileo flyers keep the bird first, and tools/find_rank.py --link is
no worse on any of its 11 cases. Each object is put in one of four places on the list (`place`): `top`, `shortlist`
(on a shortlist row but not the first: what the first row was instead is in `top_is`), `below` (on a row under the
shortlist), `none` (on no row: `near_*` say how close the nearest row came).

**The split.** tools/find_bench_split.tsv (tools/find_bench_split.py) holds a third of each Svanström set out, in
blocks of neighbouring clips. Develop and choose ONLY on `--part dev` (the default). The held-out part is scored once,
at a release, by whoever cuts it; `--part holdout` (or `all`) refuses unless it is also given
--holdout-once-at-release. The galileo set has no split (all of it is development data, as in find_rank.py), and the
22 out-of-sample UAP clips of the paper are not here at all: they stay out of sample.

**Running Find** is what a person does: `python3 -m mcdonald look VIDEO --propose --more --json`, the package taken
from this checkout (src/ is put on PYTHONPATH), the frames and case folder in FIND_BENCH_WORK (node-local scratch:
$TMPDIR if unset) and removed after. RUN/find/<clip>.json is what it printed, .json.log what it said, .json.time
"wall user sys maxrss_kb exit" (/usr/bin/time), and under Slurm .json.cpu "cpu_s peak_mb" from the job step's
cgroup. A clip already in RUN is not run again (--again runs it again). `look` exits 5 when nothing moves; that is a
list of none, not a failure. With --task K --of N (under an array, SLURM_ARRAY_TASK_ID and _COUNT) a process takes its
share of the clips, dealt by their cost, longest first, so that the tasks end together. RUN/meta/ records the
checkout's commit, Python, NumPy and SciPy: the JSON is the same to the bit only across the same libraries.

**Find's CPU time** is the cgroup's: every process of the clip. Python 3.14 starts the pools' workers from a fork
server that `look` never waits for, so /usr/bin/time's user + sys (`cpu_look_s`; what the paper's study counted)
leaves them out: on the dev part the cgroup's count is a median 4 times look's own on the infrared clips and 8 times
on the visible ones (method section 78). On arthur with one CPU a task, under load, the dev part took 4,900 CPU-s
(infrared, 115 a minute of video), 15,100 (visible, 456 a minute) and 750 (the flyers; flyer 1 alone 284): about 5.8
CPU-hours, ten minutes from submission with 88 tasks while other jobs held part of the machine. A clip's CPU time
moved by up to 2.5 times with the machine's load (IR_BIRD_005: 29 to 78 CPU-s), so compare CPU times only between
runs made side by side; the scores and the JSON do not move. Each task's memory, the clip's processes together,
stayed under 450 MB.

**Outputs** of the score, in RUN (or --write DIR): bench_<part>_objects.tsv (one row per labelled object),
bench_<part>_clips.tsv (one per clip), bench_<part>_summary.txt (what it prints). The footage and the Svanström
tracks are in the reference-data folder ($MCDONALD_DATA, else data/mcdonald beside the repository:
tests/reference_data.py), the flyers' tracks in tests/golden/. It is not a test, but it runs on what the tests run on.
"""
import argparse
import csv
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
GOLDEN = REPO / "tests" / "golden"
sys.path.insert(0, str(REPO / "tests"))
import reference_data  # noqa: E402  (tests/reference_data.py: where the footage is)

SPLIT = HERE / "find_bench_split.tsv"
MOVERS = HERE / "find_bench_movers.tsv"     # rows on no labelled object, looked at and judged (tools/find_movers.py)
SETS = ("infrared", "visible", "galileo")
INDEX = {"infrared": "tracks/index.tsv", "visible": "tracks_visible/index.tsv"}        # in svanstrom2021/
PIXELS = {"infrared": 320 * 256, "visible": 640 * 512, "galileo": 640 * 512}
COMPLETE = ("infrared", "visible")     # sets whose every object is labelled: output on nothing can be counted

MARGIN = 4.0      # px added to every side of a labelled box
RADIUS = 10.0     # px from a point track (galileo)
SHARED = 3        # frames a row must share with an object's track...
SHARE = 0.7       # ...and more than this share of them on it
UNSEAL = "holdout_once_at_release"
PLACES = ("top", "shortlist", "below", "none")
GAP = 15          # frames: a gap in a judged row's track filled along a line, up to this


# ---- what is labelled ------------------------------------------------------------------------------------------------
def rate(s):
    a, _, b = s.partition("/")
    return float(a) / float(b or 1)


def box_track(path):
    """{frame: (x, y, half width, half height)} from a Svanström track CSV (frames from 1, the package's pixels)."""
    with open(path) as f:
        return {int(r["frame"]): (float(r["x_px"]), float(r["y_px"]), float(r["w_px"]) / 2, float(r["h_px"]) / 2)
                for r in csv.DictReader(ln for ln in f if not ln.startswith("#"))}


def svanstrom(name):
    """{clip: dict(set, clip, cls, video, frames, fps, objects, unscored)} for the infrared or visible set. An object
    is labelled with a track when it has 60 frames or more (index.tsv's `track`); the frames of a shorter one are
    `unscored`, as nothing can be said of a row there."""
    root = reference_data.root() / "svanstrom2021"
    clips = {}
    with open(root / INDEX[name], newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            c = clips.setdefault(r["clip"], dict(set=name, clip=r["clip"], cls=r["cls"], video=root / r["video"],
                                                 frames=int(r["frames"]), fps=rate(r["rate"]), objects=[], unscored=set()))
            if r["track"]:
                c["objects"].append(dict(id=f"{r['clip']}_{r['object']}", distance=r["distance"], track=box_track(root / r["track"]),
                                         w=float(r["w_med"]), h=float(r["h_med"]), bright_share=r["bright_share"], dark=r["dark"]))
            else:
                c["unscored"].update(range(int(r["first"]), int(r["last"]) + 1))
    return clips


def galileo():
    """The five flyers: clip frame = the paper's frame - src_frame0 (tests/golden/galileo_clips.csv)."""
    clips = {}
    with open(GOLDEN / "galileo_clips.csv", newline="") as f:
        for r in csv.DictReader(f):
            n, f0 = int(r["flyer"]), int(r["src_frame0"])
            with open(GOLDEN / f"flyer{n}_paper_track.csv") as t:
                track = {int(q["frame"]) - f0: (float(q["x"]), float(q["y"]), None, None) for q in csv.DictReader(t)}
            clips[f"flyer{n}"] = dict(set="galileo", clip=f"flyer{n}", cls="BIRD", video=reference_data.galileo() / r["clip"],
                                      frames=int(r["n_frames"]), fps=60.0, unscored=set(),
                                      objects=[dict(id=f"flyer{n}", distance="", track=track, w=0.0, h=0.0, bright_share="", dark="")])
    return clips


def split():
    """{(set, clip): 'dev' or 'holdout'} from tools/find_bench_split.tsv."""
    with open(SPLIT, newline="") as f:
        return {(r["set"], r["clip"]): r["part"] for r in csv.DictReader(f, delimiter="\t")}


def chosen(sets, part, names=None):
    """The clips of `sets` in `part` ('dev', 'holdout' or 'all'), as truth dicts, in a fixed order."""
    parts = split()
    listed = movers()
    out = []
    for s in sets:
        clips = galileo() if s == "galileo" else svanstrom(s)
        for name in sorted(clips):
            p = "dev" if s == "galileo" else parts.get((s, name))
            if p is None:
                raise SystemExit(f"{s} {name} is not in {SPLIT.name}: run tools/find_bench_split.py --check")
            if (part == "all" or p == part) and (not names or name in names):
                out.append(dict(clips[name], part=p, movers=listed.get(name, []) if s in COMPLETE else []))
    return out


def guard(part, unsealed):
    if part in ("holdout", "all") and not unsealed:
        raise SystemExit(f"--part {part} reads the held-out third, which is scored once, at a release (tools/find_bench_split.py). "
                         "Develop on --part dev. To score the holdout at a release, add --holdout-once-at-release.")


# ---- what moves that is not labelled ---------------------------------------------------------------------------------
def track_of(text):
    """{frame: (x, y)} from the list's "n:x,y n:x,y ..." form."""
    out = {}
    for item in text.split():
        n, xy = item.split(":")
        x, y = xy.split(",")
        out[int(n)] = (float(x), float(y))
    return out


def filled(track, gap=GAP):
    """The track with each gap of up to `gap` frames between two frames it has filled along the line between them."""
    ns = sorted(track)
    out = dict(track)
    for a, b in zip(ns, ns[1:]):
        if 1 < b - a <= gap:
            for n in range(a + 1, b):
                t = (n - a) / (b - a)
                out[n] = (track[a][0] + t * (track[b][0] - track[a][0]), track[a][1] + t * (track[b][1] - track[a][1]))
    return out


def judged(path=MOVERS):
    """The judged rows of tools/find_bench_movers.tsv (tools/find_movers.py): dicts of its columns, the track as
    {frame: (x, y)}; [] if there is no list."""
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader((ln for ln in f if not ln.startswith("#")), delimiter="\t"))
    for r in rows:
        r["track"] = track_of(r["track"])
        r["size_px"] = float(r["size_px"])
        for k in ("rank", "first", "last", "seen_in", "labelled"):
            r[k] = int(r[k])
    return rows


def as_object(r, oid=""):
    """A judged row held as a labelled object is: {frame: (x, y, half width, half height)}, its gaps of up to GAP
    frames filled, the box max(3, size / 2) px either side."""
    h = max(3.0, r["size_px"] / 2)
    return dict(id=oid, track={n: (x, y, h, h) for n, (x, y) in filled(r["track"]).items()})


def movers(path=MOVERS):
    """{clip: [the rows judged movers, as objects]}: ids <clip>_m<k>, with `what` and `labelled`."""
    out = {}
    for r in judged(path):
        if r["verdict"] == "mover":
            k = len(out.setdefault(r["clip"], []))
            out[r["clip"]].append(dict(as_object(r, f"{r['clip']}_m{k}"), what=r["what"], labelled=r["labelled"]))
    return out


# ---- the rule --------------------------------------------------------------------------------------------------------
def inside(box, x, y):
    """Is (x, y) on the labelled object: inside its box grown by MARGIN, or within RADIUS of a point track."""
    bx, by, hx, hy = box
    if hx is None:
        return math.hypot(x - bx, y - by) <= RADIUS
    return abs(x - bx) <= hx + MARGIN and abs(y - by) <= hy + MARGIN


def on(obj, row):
    """The frames on which `row` is on `obj` if the row is on it by the rule (3 frames shared or more, more than 70 %
    of them on it), else None."""
    tr = obj["track"]
    shared = [f for f in row.track if f in tr]
    good = [f for f in shared if inside(tr[f], *row.track[f])]
    return good if len(shared) >= SHARED and len(good) > SHARE * len(shared) else None


def off_marks(clip, row, movers=False):
    """How many of the row's positions fall on no labelled object, and how many it has, frames of an unscored
    (short, untracked) object left out. With `movers`, how many fall on no labelled object and on no listed mover."""
    n = off = 0
    held = clip["objects"] + (clip.get("movers", []) if movers else [])
    for f, (x, y) in row.track.items():
        if f in clip["unscored"]:
            continue
        n += 1
        if not any(f in o["track"] and inside(o["track"][f], x, y) for o in held):
            off += 1
    return off, n


# ---- Find's output ---------------------------------------------------------------------------------------------------
NO_TIME = dict(wall=math.nan, cpu=math.nan, cpu_main=math.nan, rss_mb=math.nan, peak_mb=math.nan, cpu_how="", exit=None)


def read_time(path):
    """dict(wall, cpu, cpu_main, rss_mb, peak_mb, cpu_how, exit) for Find's run on a clip, from <clip>.json.time, a
    /usr/bin/time line "wall user sys maxrss_kb exit" (its last line: a command that exits non-zero has "Command
    exited with non-zero status N" first), and <clip>.json.cpu, "cpu_s peak_mb" from the job step's cgroup.

    `cpu_main` is /usr/bin/time's user + sys: the `look` process and what it waits for (ffmpeg), but NOT the pool's
    workers, which Python 3.14 starts from a fork server that `look` never waits for. On the dev part that is about a
    tenth of what Find uses. `cpu` is the cgroup's count, every process of the clip, where there is one (`cpu_how`
    "cgroup"); else `cpu_main` ("process"). `rss_mb` is the largest process's peak, `peak_mb` the clip's processes
    together (the page cache of its frames included)."""
    t = dict(NO_TIME)
    path = str(path)
    try:
        w, u, s, m, x = open(path).read().strip().splitlines()[-1].split()[:5]
        t.update(wall=float(w), cpu=float(u) + float(s), cpu_main=float(u) + float(s), rss_mb=float(m) / 1024, exit=int(x), cpu_how="process")
    except (OSError, ValueError, IndexError):
        pass
    try:
        c, p = open(path[:-len(".time")] + ".cpu").read().split()[:2]
        t.update(cpu=float(c), peak_mb=float(p), cpu_how="cgroup")
    except (OSError, ValueError):
        pass
    return t


def read_find(path):
    """Find's rows from `look --propose --more --json`: [namespace(rank, score, strength, track {frame: (x, y)})], or
    None if there is no output."""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return None
    d = json.load(open(path))
    rows = [SimpleNamespace(rank=p["rank"], score=p["score"], strength=p.get("strength", ""),
                            track={int(k): tuple(v) for k, v in p["track"].items()})
            for p in (d.get("results") or {}).get("proposals", [])]
    return sorted(rows, key=lambda p: p.rank)


def shortlist_size(rows):
    """How many rows a person is shown: the package's own rule, not a copy of it."""
    from mcdonald import propose
    return len(propose.shortlist(rows))


# ---- running Find ----------------------------------------------------------------------------------------------------
def cost(clip):
    """Rough CPU seconds for Find on a clip, to deal the clips out: 3 s to start, 0.08 s a frame and 60 ns a pixel."""
    return 3.0 + clip["frames"] * (0.08 + 60e-9 * PIXELS[clip["set"]])


def deal(clips, k, n):
    """Task k's share of n: the clips dealt longest first, each to the task with least so far."""
    load, mine = [0.0] * n, []
    for c in sorted(clips, key=lambda c: (-cost(c), c["clip"])):
        t = min(range(n), key=lambda i: (load[i], i))
        load[t] += cost(c)
        if t == k:
            mine.append(c)
    return mine


def work_root():
    return Path(os.environ.get("FIND_BENCH_WORK") or os.environ.get("TMPDIR") or tempfile.gettempdir())


def cgroup():
    """The cgroup (v2) of this process under Slurm -- the job step's task, holding only what this process starts --
    or None (not Slurm, not Linux, no cgroup v2). There the CPU of every process a clip starts is counted, a pool's
    workers too. Outside Slurm the cgroup may hold a person's whole session, so it is not used."""
    if not os.environ.get("SLURM_JOB_ID"):
        return None
    try:
        rel = open("/proc/self/cgroup").read().splitlines()[-1].split(":", 2)[2]
    except (OSError, IndexError):
        return None
    d = Path("/sys/fs/cgroup") / rel.lstrip("/")
    return d if (d / "cpu.stat").exists() and (d / "cgroup.procs").exists() else None


def cpu_used(d):
    """CPU seconds the cgroup has used, all its processes, gone ones included."""
    for line in open(d / "cpu.stat"):
        if line.startswith("usage_usec"):
            return int(line.split()[1]) / 1e6
    return math.nan


def anon_mb(d):
    """The cgroup's processes' own memory now, MB: memory.stat's anon (the page cache of the frames left out)."""
    try:
        for line in open(d / "memory.stat"):
            if line.startswith("anon "):
                return int(line.split()[1]) / 2 ** 20
    except OSError:
        pass
    return math.nan


def settle(d, most=20.0, peak=None):
    """Wait until this process is the cgroup's only one: a fork server and its workers outlive `look` by a moment.
    With `peak`, a list, the most memory seen meanwhile is kept in it."""
    end = time.time() + most
    while time.time() < end and set((d / "cgroup.procs").read_text().split()) - {str(os.getpid())}:
        if peak is not None:
            peak[0] = max(peak[0], anon_mb(d))
        time.sleep(0.05)


def run_one(clip, run, again=False):
    """Find on one clip, as a person runs it; returns its time dict, or None if it was already there."""
    out = Path(run) / "find" / f"{clip['clip']}.json"
    if out.exists() and out.stat().st_size and not again:
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    tag = f"{clip['clip']}-{os.environ.get('SLURM_JOB_ID', os.getpid())}-{os.environ.get('SLURM_ARRAY_TASK_ID', 0)}"
    scr = work_root() / "find-bench-work" / tag
    scr.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(REPO / "src")] + [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]))
    cmd = [sys.executable, "-m", "mcdonald", "look", str(Path(clip["video"]).resolve()), "--propose", "--more", "--json",
           "--workdir", str(scr / "frames"), "--out", str(scr / "case")]
    tmp, timing, cpu = out.with_suffix(".json.part"), out.with_suffix(".json.time"), out.with_suffix(".json.cpu")
    cg = cgroup()
    if cg:
        settle(cg)
        c0, peak = cpu_used(cg), [anon_mb(cg)]
    timed = Path("/usr/bin/time").exists()
    t0, r0 = time.time(), os.times()
    try:
        with open(tmp, "w") as so, open(out.with_suffix(".json.log"), "w") as se:
            p = subprocess.Popen((["/usr/bin/time", "-f", "%e %U %S %M %x", "-o", str(timing)] if timed else []) + cmd,
                                 stdout=so, stderr=se, cwd=scr, env=env)
            while p.poll() is None:                     # the most memory the clip's processes hold together, 5 times a second
                if cg:
                    peak[0] = max(peak[0], anon_mb(cg))
                time.sleep(0.2)
            if not timed:
                r1 = os.times()
                timing.write_text(f"{time.time() - t0:.2f} {r1.children_user - r0.children_user:.2f} "
                                  f"{r1.children_system - r0.children_system:.2f} 0 {p.returncode}\n")
    finally:
        if cg:
            settle(cg, peak=peak)
            cpu.write_text(f"{cpu_used(cg) - c0:.2f} {peak[0]:.0f}\n")
        else:
            cpu.unlink(missing_ok=True)
        shutil.rmtree(scr, ignore_errors=True)
    if tmp.stat().st_size:
        tmp.replace(out)
    else:
        tmp.unlink()
        print(f"{clip['clip']}: no JSON (see {out.with_suffix('.json.log')})", file=sys.stderr)
    return read_time(timing)


def meta(run):
    """What made RUN: the checkout's commit, the libraries, the machine (RUN/meta/<host>-<job>.json)."""
    import platform
    import numpy
    import scipy
    try:
        head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--", "src"], capture_output=True, text=True).stdout.strip())
    except OSError:
        head, dirty = "", None
    d = Path(run) / "meta"
    d.mkdir(parents=True, exist_ok=True)
    name = f"{platform.node()}-{os.environ.get('SLURM_ARRAY_JOB_ID', os.environ.get('SLURM_JOB_ID', os.getpid()))}"
    (d / f"{name}.json").write_text(json.dumps(dict(commit=head, src_changed=dirty, python=platform.python_version(),
                                                    numpy=numpy.__version__, scipy=scipy.__version__, host=platform.node(),
                                                    date=time.strftime("%Y-%m-%d %H:%M:%S")), indent=1) + "\n")


def run_clips(clips, run, again, k=0, n=1):
    mine = deal(clips, k, n)
    if not mine:
        return
    if k == 0:
        meta(run)
    for c in mine:
        t = run_one(c, run, again)
        print(f"{c['set']:8s} {c['clip']:22s} " + ("already there" if t is None else
                                                    f"wall {t['wall']:6.1f} s  cpu {t['cpu']:6.1f} s ({t['cpu_how']}; look's own "
                                                    f"{t['cpu_main']:.1f})  peak {t['peak_mb']:5.0f} MB  exit {t['exit']}"),
              flush=True)


def submit(args, n_clips):
    """Find's array, and the score after it (whatever the array's ending), through sbatch."""
    extra = args.sbatch.split() if args.sbatch else []
    passed = ["--sets", *args.sets, "--part", args.part] + (["--" + UNSEAL.replace("_", "-")] if args.holdout_once_at_release else []) \
        + (["--clips", *args.clips] if args.clips else []) + (["--again"] if args.again else [])
    tasks = max(1, min(args.tasks, n_clips))
    Path("logs").mkdir(exist_ok=True)
    sb = [str(HERE / "find_bench.sbatch"), args.run, "--run", *passed]
    a = subprocess.run(["sbatch", "--parsable", f"--array=0-{tasks - 1}", *extra, *sb], capture_output=True, text=True, check=True).stdout.strip()
    b = subprocess.run(["sbatch", "--parsable", f"--dependency=afterany:{a}", "-J", "find_bench_score", "-c", "1", "--mem=2G",
                        "--time=00:15:00", "-o", "logs/%x_%j.out", *extra, str(HERE / "find_bench.sbatch"), args.run, *passed],
                       capture_output=True, text=True, check=True).stdout.strip()
    print(f"Find on {n_clips} clips: array job {a} ({tasks} tasks, logs/find_bench_{a}_*.out); "
          f"the score after it: job {b} (logs/find_bench_score_{b}.out, and {args.run}/bench_{args.part}_summary.txt)")


# ---- scoring ---------------------------------------------------------------------------------------------------------
def r2(v, nd=2):
    return "" if v is None or (isinstance(v, float) and math.isnan(v)) else round(v, nd)


def speed(track):
    """Median step of the labelled centre between consecutive frames, px."""
    steps = [math.hypot(track[f + 1][0] - track[f][0], track[f + 1][1] - track[f][1]) for f in track if f + 1 in track]
    return statistics.median(steps) if steps else math.nan


def nearest(obj, rows):
    """For an object no row is on: the row that came nearest -- (rank, frames shared, share of them on it, median px
    from the centre on them) of the row sharing frames with it whose median distance is least; and how many rows
    share any frame with it."""
    tr, best, n_time = obj["track"], None, 0
    for p in rows:
        shared = [f for f in p.track if f in tr]
        if not shared:
            continue
        n_time += 1
        d = statistics.median(math.hypot(p.track[f][0] - tr[f][0], p.track[f][1] - tr[f][1]) for f in shared)
        good = sum(inside(tr[f], *p.track[f]) for f in shared)
        if best is None or d < best[3]:
            best = (p.rank, len(shared), good / len(shared), d)
    return best, n_time


def score_clip(clip, rows, timing):
    """(object rows, the clip's row) for one clip scored by the rule; `timing` as `read_time` gives it."""
    timing = {**NO_TIME, **timing}
    n_short = shortlist_size(rows)
    on_map = {p.rank: [o["id"] for o in clip["objects"] if on(o, p) is not None] for p in rows}
    complete = clip["set"] in COMPLETE
    listed = clip.get("movers", []) if complete else []
    mover_map = {p.rank: [m["id"] for m in listed if on(m, p) is not None] if not on_map[p.rank] else [] for p in rows}
    top = rows[0] if rows else None
    objects = []
    for o in clip["objects"]:
        hits = [(p, g) for p in rows if (g := on(o, p)) is not None]
        first = min((p.rank for p, _ in hits), default=None)
        covered = {f for _, g in hits for f in g}
        errs = [math.hypot(p.track[f][0] - o["track"][f][0], p.track[f][1] - o["track"][f][1]) for p, g in hits for f in g]
        top_g = on(o, top) if top else None
        place = "none" if first is None else "top" if first == 1 else "shortlist" if first <= n_short else "below"
        row = dict(set=clip["set"], clip=clip["clip"], object=o["id"], cls=clip["cls"], distance=o["distance"], part=clip["part"],
                   frames=len(o["track"]), first_frame=min(o["track"]), last_frame=max(o["track"]),
                   w_px=r2(o["w"], 1), h_px=r2(o["h"], 1), bright_share=o["bright_share"], dark=o["dark"],
                   speed_px=r2(speed(o["track"])), rows=len(rows), shortlist=n_short,
                   first_rank=first or "", top=int(first == 1), in_shortlist=int(first is not None and first <= n_short),
                   any=int(first is not None), place=place,
                   cover=round(len(covered) / len(o["track"]), 3), err_px=r2(statistics.median(errs)) if errs else "",
                   top_err_px=r2(statistics.median(math.hypot(top.track[f][0] - o["track"][f][0], top.track[f][1] - o["track"][f][1])
                                                   for f in top_g)) if top_g else "",
                   top_score=top.score if top else "", top_strength=top.strength if top else "",
                   top_is="" if place == "top" or top is None else (" ".join(on_map[1]) or "nothing"),
                   top_is_mover="" if place == "top" or top is None else " ".join(mover_map[1]),
                   first_score=next((p.score for p, _ in hits if p.rank == first), "") if first else "",
                   near_rank="", near_shared="", near_share_on="", near_px="", rows_in_time="")
        if place == "none":
            best, n_time = nearest(o, rows)
            row["rows_in_time"] = n_time
            if best:
                row.update(near_rank=best[0], near_shared=best[1], near_share_on=round(best[2], 2), near_px=round(best[3], 1))
        objects.append(row)

    short = rows[:n_short]
    t_off, t_n = off_marks(clip, top) if top and complete else (0, 0)
    s_off = sum(off_marks(clip, p)[0] for p in short) if complete else 0
    # the same, less what is on a listed mover (a real moving thing with no label: tools/find_movers.py)
    t_less = off_marks(clip, top, movers=True)[0] if top and complete else 0
    s_less = sum(off_marks(clip, p, movers=True)[0] for p in short) if complete else 0
    scored = clip["frames"] - len(clip["unscored"])
    nothing = [p for p in rows if not on_map[p.rank] and not set(p.track) <= clip["unscored"]] if complete else []
    c = dict(set=clip["set"], clip=clip["clip"], cls=clip["cls"], part=clip["part"], frames=clip["frames"],
             minutes=round(clip["frames"] / clip["fps"] / 60, 4), objects=len(clip["objects"]), rows=len(rows), shortlist=n_short,
             top_score=top.score if top else "", top_is=(" ".join(on_map[1]) or "nothing") if top else "",
             top_marks=len(top.track) if top else 0,
             top_off_marks=t_off if complete else "", top_off_per_frame=r2(t_off / scored, 4) if complete and scored else "",
             short_off_marks=s_off if complete else "", short_off_per_frame=r2(s_off / scored, 4) if complete and scored else "",
             rows_off=len(nothing) if complete else "", short_rows_off=sum(1 for p in nothing if p.rank <= n_short) if complete else "",
             top_mover=" ".join(mover_map[1]) if top else "",
             top_mover_marks=t_off - t_less if complete else "", short_mover_marks=s_off - s_less if complete else "",
             top_off_less_movers_per_frame=r2(t_less / scored, 4) if complete and scored else "",
             short_off_less_movers_per_frame=r2(s_less / scored, 4) if complete and scored else "",
             rows_on_movers=sum(1 for p in nothing if mover_map[p.rank]) if complete else "",
             short_rows_on_movers=sum(1 for p in nothing if mover_map[p.rank] and p.rank <= n_short) if complete else "",
             wall_s=r2(timing["wall"]), cpu_s=r2(timing["cpu"]), cpu_how=timing["cpu_how"], cpu_look_s=r2(timing["cpu_main"]),
             peak_mb=r2(timing["peak_mb"], 0), rss_mb=r2(timing["rss_mb"], 0), exit=timing["exit"] if timing["exit"] is not None else "")
    return objects, c


def score(run, clips):
    """(object rows, clip rows, clips without output) for the clips in RUN/find/."""
    objs, rows, missing = [], [], []
    for clip in clips:
        path = Path(run) / "find" / f"{clip['clip']}.json"
        found = read_find(path)
        if found is None:
            missing.append(clip["clip"])
            continue
        o, c = score_clip(clip, found, read_time(str(path) + ".time"))
        objs += o
        rows.append(c)
    return objs, rows, missing


def pct(k, n):
    return f"{k:4d} of {n:4d} {100 * k / n:3.0f} %" if n else f"{k:4d} of {n:4d}   - "


def summary(objs, clips, missing):
    """The tables a person reads: by set, by class and by distance; where on the list the objects are; output on
    nothing and Find's cost."""
    out = []
    say = out.append
    for s in SETS:
        O = [o for o in objs if o["set"] == s]
        C = [c for c in clips if c["set"] == s]
        if not O:
            continue
        say(f"\n== {s}: {len(O)} labelled objects in {len(C)} clips")
        say(f"{'':22s} {'first row':>18s}   {'shortlist':>18s}   {'any row':>18s}   cover  err px")
        groups = [("all", O)] + [(k.lower(), [o for o in O if o["cls"] == k]) for k in sorted({o["cls"] for o in O})] \
            + ([(f"  {d.lower()}", [o for o in O if o["distance"] == d]) for d in ("CLOSE", "MEDIUM", "DISTANT")] if s != "galileo" else [])
        for name, G in groups:
            if not G:
                continue
            errs = [o["err_px"] for o in G if o["err_px"] != ""]
            say(f"{name:22s} {pct(sum(o['top'] for o in G), len(G))}   {pct(sum(o['in_shortlist'] for o in G), len(G))}   "
                f"{pct(sum(o['any'] for o in G), len(G))}   {statistics.mean(o['cover'] for o in G):5.2f}  "
                f"{statistics.median(errs) if errs else math.nan:5.2f}")
        say("where on the list:     " + "   ".join(f"{p} {sum(o['place'] == p for o in O)}" for p in PLACES)
            + f"   (first row instead, for those not on it: on another labelled object "
              f"{sum(o['place'] != 'top' and o['top_is'] not in ('', 'nothing') for o in O)}, on nothing "
              f"{sum(o['top_is'] == 'nothing' for o in O)}" + (f" (on a listed mover {sum(bool(o['top_is_mover']) for o in O)})" if s in COMPLETE else "")
            + f", no rows {sum(o['rows'] == 0 for o in O)})")
        multi = [c for c in C if c["objects"] > 1]
        say(f"by clip:               first row on a labelled object in {sum(c['top_is'] not in ('', 'nothing') for c in C)} of {len(C)} "
            f"clips (on nothing {sum(c['top_is'] == 'nothing' for c in C)}"
            + (f", of which on a listed mover {sum(bool(c['top_mover']) for c in C)}" if s in COMPLETE else "")
            + f", no rows {sum(c['top_is'] == '' for c in C)}); "
            f"{len(multi)} clips hold {sum(c['objects'] for c in multi)} of the {len(O)} objects, and one first row is on one of them")
        if s in COMPLETE:
            frames = sum(c["frames"] for c in C)
            say(f"output on nothing:     first row {sum(c['top_off_marks'] for c in C) / frames:.4f} positions a frame, "
                f"shortlist {sum(c['short_off_marks'] for c in C) / frames:.4f}; first row on no labelled object in "
                f"{sum(c['top_is'] == 'nothing' for c in C)} of {len(C)} clips; rows on nothing {sum(c['rows_off'] for c in C)} "
                f"({sum(c['short_rows_off'] for c in C)} in shortlists)")
            tm, sm = sum(c["top_mover_marks"] for c in C), sum(c["short_mover_marks"] for c in C)
            say(f"  less listed movers:  first row {(sum(c['top_off_marks'] for c in C) - tm) / frames:.4f} positions a frame "
                f"({tm} positions on a listed mover), shortlist {(sum(c['short_off_marks'] for c in C) - sm) / frames:.4f} ({sm}); "
                f"first row on a listed mover in {sum(bool(c['top_mover']) for c in C)} clips, on nothing else in "
                f"{sum(c['top_is'] == 'nothing' and not c['top_mover'] for c in C)}; rows on a listed mover "
                f"{sum(c['rows_on_movers'] for c in C)} ({sum(c['short_rows_on_movers'] for c in C)} in shortlists)")
        cpu = [c["cpu_s"] for c in C if c["cpu_s"] != ""]
        wall = [c["wall_s"] for c in C if c["wall_s"] != ""]
        peak = [c["peak_mb"] if c["peak_mb"] != "" else c["rss_mb"] for c in C if c["peak_mb"] != "" or c["rss_mb"] != ""]
        how = {c["cpu_how"] for c in C if c["cpu_s"] != ""}
        how = ("every process of each clip (cgroup)" if how == {"cgroup"} else
               "look's own process, NOT its pool's workers: about a tenth of Find's" if how == {"process"} else "mixed: " + ", ".join(sorted(how)))
        minutes = sum(c["minutes"] for c in C)
        if cpu:
            say(f"Find's cost:           {sum(cpu):.0f} CPU s ({sum(cpu) / minutes:.1f} a minute of video; {how}), wall {sum(wall):.0f} s "
                f"in all, longest clip {max(wall):.1f} s, most memory {max(peak):.0f} MB")
    if missing:
        say(f"\nno Find output for {len(missing)} clips: {' '.join(missing[:12])}{' ...' if len(missing) > 12 else ''}")
    return "\n".join(out)


def write(path, rows):
    if not rows:
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


# ---- two runs --------------------------------------------------------------------------------------------------------
def compare(a, b, clips):
    """Object by object: gained and lost at the top and in the shortlist; output on nothing, clip by clip; the cost."""
    oa, ca, ma = score(a, clips)
    ob, cb, mb = score(b, clips)
    both = {c["clip"] for c in ca} & {c["clip"] for c in cb}
    oa = {o["object"]: o for o in oa if o["clip"] in both}
    ob = {o["object"]: o for o in ob if o["clip"] in both}
    ca = {c["clip"]: c for c in ca if c["clip"] in both}
    cb = {c["clip"]: c for c in cb if c["clip"] in both}
    gone = sorted(set(ma) ^ set(mb))
    out = [f"A = {a}\nB = {b}\n{len(both)} clips in both, {len(oa)} labelled objects"
           + (f"; {len(gone)} clips left out, not in both: {' '.join(gone[:12])}{' ...' if len(gone) > 12 else ''}" if gone else "")]
    say = out.append
    for s in SETS:
        keys = [k for k in oa if oa[k]["set"] == s]
        if not keys:
            continue
        say(f"\n== {s}: {len(keys)} objects")
        for col, word in (("top", "first row"), ("in_shortlist", "shortlist"), ("any", "any row")):
            na, nb = sum(oa[k][col] for k in keys), sum(ob[k][col] for k in keys)
            gained = [k for k in keys if ob[k][col] and not oa[k][col]]
            lost = [k for k in keys if oa[k][col] and not ob[k][col]]
            say(f"{word:10s} A {na:4d}  B {nb:4d}  ({nb - na:+d}: {len(gained)} gained, {len(lost)} lost)")
            if col == "top":
                for tag, ks in (("gained", gained), ("lost", lost)):
                    for k in sorted(ks):
                        say(f"    {tag:6s} {k:28s} {oa[k]['cls'].lower():10s} {oa[k]['distance'].lower():7s} rank {oa[k]['first_rank'] or '-'} -> {ob[k]['first_rank'] or '-'}")
        C = [c for c in ca if ca[c]["set"] == s]
        if s in COMPLETE and C:
            frames = sum(ca[c]["frames"] for c in C)
            ta, tb = sum(ca[c]["top_off_marks"] for c in C), sum(cb[c]["top_off_marks"] for c in C)
            sa, sb = sum(ca[c]["short_off_marks"] for c in C), sum(cb[c]["short_off_marks"] for c in C)
            na = sum(ca[c]["top_is"] == "nothing" for c in C)
            nb = sum(cb[c]["top_is"] == "nothing" for c in C)
            ka = sum(ca[c]["top_is"] not in ("", "nothing") for c in C)
            kb = sum(cb[c]["top_is"] not in ("", "nothing") for c in C)
            say(f"clips whose first row is on a labelled object: A {ka}  B {kb} of {len(C)}")
            say(f"output on nothing, first row: A {ta / frames:.4f}  B {tb / frames:.4f} positions a frame ({tb - ta:+d} positions); "
                f"shortlist A {sa / frames:.4f}  B {sb / frames:.4f}; clips whose first row is on nothing A {na}  B {nb}")
            la = ta - sum(ca[c]["top_mover_marks"] for c in C)
            lb = tb - sum(cb[c]["top_mover_marks"] for c in C)
            ma = sum(bool(ca[c]["top_mover"]) for c in C)
            mb = sum(bool(cb[c]["top_mover"]) for c in C)
            say(f"  less listed movers:  first row A {la / frames:.4f}  B {lb / frames:.4f} positions a frame ({lb - la:+d}); "
                f"clips whose first row is on a listed mover A {ma}  B {mb}, on nothing else A {na - ma}  B {nb - mb}")
            up = sorted(((cb[c]["top_off_marks"] - ca[c]["top_off_marks"], c) for c in C), reverse=True)
            ups = [f"{c} {d:+d}" for d, c in up if d > 0]
            if ups:
                say(f"    more on nothing (first row) in {len(ups)} clips: " + ", ".join(ups[:15]) + (" ..." if len(ups) > 15 else ""))
        both_cpu = [c for c in C if ca[c]["cpu_s"] != "" and cb[c]["cpu_s"] != "" and ca[c]["cpu_how"] == cb[c]["cpu_how"]]
        cpa = [ca[c]["cpu_s"] for c in both_cpu]
        cpb = [cb[c]["cpu_s"] for c in both_cpu]
        if len(both_cpu) < len(C):
            say(f"Find's CPU seconds: {len(C) - len(both_cpu)} clips left out, counted another way in A than in B (cgroup / process)")
        if cpa:
            say(f"Find's CPU seconds: A {sum(cpa):.0f}  B {sum(cpb):.0f}  ({100 * (sum(cpb) / sum(cpa) - 1):+.0f} %)")
    return "\n".join(out)


def normal(d):
    """Find's JSON with the run's own folders (the frames' and the case's, which the sheet's name and the sentence
    asking for a look at it hold too) put as <frames> and <case>, wherever they are."""
    text = json.dumps(d, ensure_ascii=False)
    for key, word in (("workdir", "<frames>"), ("out", "<case>")):
        if d.get("inputs", {}).get(key):
            text = text.replace(json.dumps(d["inputs"][key], ensure_ascii=False)[1:-1], word)
    return json.loads(text)


def same(a, b, clips):
    """Is Find's JSON the same in two runs, clip by clip (but for the run's own folders)?"""
    n = 0
    diff, missing = [], []
    for c in clips:
        pa, pb = Path(a) / "find" / f"{c['clip']}.json", Path(b) / "find" / f"{c['clip']}.json"
        if not (pa.exists() and pa.stat().st_size and pb.exists() and pb.stat().st_size):
            missing.append(c["clip"])
            continue
        n += 1
        da, db = normal(json.load(open(pa))), normal(json.load(open(pb)))
        if da != db:
            ra, rb = read_find(pa), read_find(pb)
            what = [k for k in da if da.get(k) != db.get(k)]
            tracks = [p.track for p in ra] == [p.track for p in rb]
            diff.append(f"{c['clip']}: differs in {', '.join(what)}; rows {len(ra)} / {len(rb)}, "
                        f"{'the same tracks' if tracks else 'other tracks'}, first row's score {ra[0].score if ra else '-'} / {rb[0].score if rb else '-'}")
    text = [f"{n} clips in both: {n - len(diff)} the same, {len(diff)} not" + (f"; {len(missing)} not in both" if missing else "")]
    return "\n".join(text + diff)


# ---- the command -----------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", nargs="?", help="the run's folder: Find's JSON in RUN/find/, the tables written beside it")
    ap.add_argument("--run", dest="do_run", action="store_true", help="run Find on the clips not yet in RUN (in this process: inside a Slurm job)")
    ap.add_argument("--submit", action="store_true", help="submit Find's Slurm array (tools/find_bench.sbatch) and the score after it")
    ap.add_argument("--sbatch", default="", help="with --submit: more sbatch options, e.g. \"--nice=1000 --constraint=avx2\"")
    ap.add_argument("--tasks", type=int, default=88, help="with --submit: array tasks, one CPU each (default 88)")
    ap.add_argument("--task", type=int, default=None, help="with --run: this task's share (default SLURM_ARRAY_TASK_ID)")
    ap.add_argument("--of", type=int, default=None, help="with --run: of how many tasks (default SLURM_ARRAY_TASK_COUNT)")
    ap.add_argument("--sets", nargs="+", choices=SETS, default=list(SETS))
    ap.add_argument("--part", choices=("dev", "holdout", "all"), default="dev",
                    help="the split's part (default dev); holdout and all are scored once, at a release")
    ap.add_argument("--" + UNSEAL.replace("_", "-"), dest=UNSEAL, action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--clips", nargs="+", help="only these clips (names as in the indexes: IR_BIRD_005, flyer1)")
    ap.add_argument("--again", action="store_true", help="with --run: run Find again on clips already in RUN")
    ap.add_argument("--write", metavar="DIR", help="write the tables here, not in RUN (for a run folder that is not yours)")
    ap.add_argument("--compare", nargs=2, metavar=("RUN_A", "RUN_B"), help="object by object: what B gained and lost against A")
    ap.add_argument("--same", nargs=2, metavar=("RUN_A", "RUN_B"), help="is Find's JSON the same in both, clip by clip")
    args = ap.parse_args()
    guard(args.part, getattr(args, UNSEAL))
    clips = chosen(args.sets, args.part, set(args.clips) if args.clips else None)
    if not clips:
        raise SystemExit("no clips chosen")
    if args.compare:
        print(compare(*args.compare, clips))
        return
    if args.same:
        print(same(*args.same, clips))
        return
    if not args.run:
        ap.error("give the run's folder (or --compare / --same)")
    if args.submit:
        submit(args, len(clips))
        return
    if args.do_run:
        k = args.task if args.task is not None else int(os.environ.get("SLURM_ARRAY_TASK_ID", 0))
        n = args.of if args.of is not None else int(os.environ.get("SLURM_ARRAY_TASK_COUNT", 1))
        run_clips(clips, args.run, args.again, k, n)
        if n > 1:
            return
    objs, rows, missing = score(args.run, clips)
    dest = Path(args.write or args.run)
    dest.mkdir(parents=True, exist_ok=True)
    stem = f"bench_{args.part}"
    write(dest / f"{stem}_objects.tsv", objs)
    write(dest / f"{stem}_clips.tsv", rows)
    text = summary(objs, rows, missing)
    (dest / f"{stem}_summary.txt").write_text(text.lstrip() + "\n")
    print(text.lstrip())
    print(f"\nwrote {dest / stem}_objects.tsv, _clips.tsv, _summary.txt", file=sys.stderr)


if __name__ == "__main__":
    main()
