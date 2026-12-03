"""Find's list made again in seconds from what it was made of -- for a change to its order, tried on every clip of the
Find benchmark (tools/find_bench.py) without running Find again.

Find (`mcdonald.propose.search`) does two things. It searches every frame for what moves against the background and
chains what it finds, which is nearly all of its time (13,400 CPU-s for the benchmark's development part); then it makes
its list from the chains (`propose.order`: the things described, scored, folded and scored again), which is under a
second a clip. A change to the order -- `things`, `describe`, `score`, `distinct`, `is_tape`, the shortlist -- leaves the
chains as they were. So Find is run once, keeping what the list is made of (a *capture*), and the list is then made
again from it by whatever propose.py is on the path, in seconds, and scored as find_bench scores a run:

    python3 tools/find_replay.py CAP --capture --submit --sbatch "--nice=1000 --constraint=avx2"   # Find on the dev part, kept
    sbatch --array=0-87 tools/find_replay.sbatch CAP --capture          # the same by hand: 88 tasks of one CPU
    sbatch -c 8 tools/find_replay.sbatch CAP RUN                        # the list made again by this checkout, and scored
    python3 tools/find_replay.py CAP RUN --check                        # ...and where it differs from the list captured
    python3 tools/find_replay.py CAP RUN --against BENCH                # ...and from a find_bench run's JSON, row by row
    python3 tools/find_replay.py CAP RUN --set FOLD_BLOCK=32            # with a constant of propose.py set, for a trial
    python3 tools/find_bench.py --compare RUN_A RUN_B                   # then as any two runs: gained and lost

Everything here imports the package: run it through Slurm (srun or sbatch) where there is a queue. --sets, --part and
--clips choose clips as find_bench does, with its split and its guard: the held-out third is refused without
--holdout-once-at-release, and the galileo set is development data.

**The capture** runs Find in this process as `mcdonald look VIDEO --propose --more --json` runs it -- the clip's frames
extracted, the static masks, `propose.find(clip, masks, keep=30)` with the pools it would have -- and keeps, in
CAP/<clip>.pkl.gz: the raw chains, each of their peaks asked what its frame says of it (the background all round it,
the thing it belongs to: `propose._in_frame`); every frame's peaks, of both passes; the background's velocity on every
frame; the clip's size, rate and frames; and the 30 rows Find listed, every field to the bit. Since 2026-11-18 (method
section 73) a frame's peaks are asked that only when a thing is made of them, so a capture asks it of the peaks of
every chain, not only of the chains `things` kept: a changed `things` may keep others, and they are asked as Find would
ask them (the same function of the same frame and peak). It is made of the chains, not of the frames: a change to
`chains`, to the search of a frame (`_frame`, `peaks`, `onto`, `still_peaks`) or to what a peak is asked
(`thing_at`, `all_round`) needs Find run again (find_bench). CPU: as find_bench counts it, the cgroup's, every process of
the clip. A capture costs less than find_bench's run of `look` (no sheet of strips is drawn, and a task starts one fork
server for all its clips): on the development part 10,600 CPU-s against 14,800, in 88 tasks of one CPU about 25 minutes
on arthur under load, 53 MB.

**The replay** makes the list with `propose.order(propose.things(chains), ...)`, the same function `search` makes it
with, and writes RUN/find/<clip>.json in look's form (results.proposals: every field `look --json` gives a row,
`to_accept` too), with the capture's Find time beside it (.json.time, .json.cpu), so that find_bench.py scores it, and
scores it (RUN/bench_<part>_*.tsv, _summary.txt). A row's `points` (`propose.points_in`, which reads the frames and
orders nothing) is the captured row's where a row of the same track, size and polarity was listed, else null, and the
count of those is said. RUN/replay.tsv has each clip's ordering CPU seconds, made again. The development part's 441
clips took 77 s in one process on arthur, 14 s with 8. --check says, clip by clip,
whether the list made again is the captured one, every field of every row to the bit: on the code that captured it,
it must be on every clip. --against BENCH compares results.proposals with BENCH/find/<clip>.json, a find_bench run's
(look's own JSON), row by row: made from a capture of the same code, they must be equal.

A capture holds Python objects (pickle): read it with the Python, NumPy and package it was made with, or one whose
numbers are the same. It is development data in a scratch folder, not a file of the repository.
"""
import argparse
import ast
import gzip
import json
import math
import os
import pickle
import shutil
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import find_bench as fb  # noqa: E402  (tools/find_bench.py: the clips, the split, the dealing, the CPU, the score)

KEEP = 30           # rows `look --more` keeps


# ---- the capture -----------------------------------------------------------------------------------------------------
def capture(clip, masks=None, procs=None, keep=KEEP, video=""):
    """Find on `clip`, as `look --propose` runs it, and what its list is made of: dict(chains, found, still, vbg, W, H,
    fps, n0, n1, keep, video, rows). `chains` are the raw chains (`propose.chains`, both passes), each peak with what its
    frame says of it; `rows` the list Find gave, each row's fields (vars) to the bit. `clip` is anything `propose.find`
    takes (a drawn clip too)."""
    from mcdonald import forensics as vf
    from mcdonald import propose
    kept = {}
    things0, order0 = propose.things, propose.order

    def things(raw):
        # The things Find makes, and after them every raw chain as a thing of its own, so that `search` asks what the
        # frame says of all their peaks (`asked`) on its own pool, as it asks it of the things' peaks. `order` takes
        # them off again before the list is made: Find's list is its own.
        joined = things0(raw)
        kept.update(n=len(joined))
        return joined + [[list(fr), list(pts), (0.0, 0.0), 0] for fr, pts in raw]

    def order(joined, found, vbg, still, slow=None):
        n = kept["n"]
        kept.update(chains=[(fr, pts) for fr, pts, _, _ in joined[n:]], found=found, vbg=vbg, still=still, slow=slow)
        return order0(joined[:n], found, vbg, still, slow)

    propose.things, propose.order = things, order
    try:
        # join=False: the capture is of the order (`propose.order`), which a replay makes again from the chains. The step
        # after it, rows made one on the link's say (`propose.joined`, method section 110), reads frames; a replay has none.
        props = propose.find(clip, vf.static_masks(clip) if masks is None else masks, procs=procs, keep=keep, join=False)
    finally:
        propose.things, propose.order = things0, order0
    return dict(chains=kept.get("chains", []), found=kept.get("found", {}), still=kept.get("still", {}), vbg=kept.get("vbg", {}),
                slow=kept.get("slow"), W=clip.W, H=clip.H, fps=clip.fps, n0=clip.n0, n1=clip.n1, keep=keep, video=str(video),
                rows=[dict(vars(p)) for p in props])


def capture_one(c, cap):
    """Find on one benchmark clip, kept in CAP/<clip>.pkl.gz; its time dict, or None if it was already there."""
    from mcdonald import forensics as vf
    dest = Path(cap) / f"{c['clip']}.pkl.gz"
    if dest.exists():
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    scr = fb.work_root() / "find-replay-work" / f"{c['clip']}-{os.environ.get('SLURM_JOB_ID', os.getpid())}-{os.environ.get('SLURM_ARRAY_TASK_ID', 0)}"
    scr.mkdir(parents=True, exist_ok=True)
    video = str(Path(c["video"]).resolve())                           # as find_bench gives it to `look`, which names it in to_accept
    # Every process of the clip is counted by the cgroup. Find's pools end with it (`search` joins them); the fork server
    # they were started from stays with this process, idle, for the next clip, so there is nothing to wait for.
    cg = fb.cgroup()
    c0 = fb.cpu_used(cg) if cg else math.nan
    t0, r0 = time.time(), os.times()
    peak, done = [fb.anon_mb(cg) if cg else math.nan], threading.Event()

    def watch():                                    # the most memory the clip's processes hold together, 5 times a second
        while not done.wait(0.2):
            peak[0] = max(peak[0], fb.anon_mb(cg))
    watcher = threading.Thread(target=watch, daemon=True) if cg else None
    if watcher:
        watcher.start()
    try:
        clip = vf.Clip(Path(video), scr / "frames", None, None, extract=False)
        clip.extract()
        k = capture(clip, video=video)
        r1 = os.times()
        done.set()
        k.update(set=c["set"], clip=c["clip"], wall_s=time.time() - t0, cpu_main_s=(r1.user - r0.user) + (r1.system - r0.system),
                 cpu_s=(fb.cpu_used(cg) - c0) if cg else math.nan, cpu_how="cgroup" if cg else "process", peak_mb=peak[0])
        part = dest.with_suffix(".part")
        with gzip.open(part, "wb") as f:
            pickle.dump(k, f, protocol=pickle.HIGHEST_PROTOCOL)
        part.replace(dest)
        return k
    finally:
        done.set()
        shutil.rmtree(scr, ignore_errors=True)


def capture_clips(clips, cap, k=0, n=1):
    for c in fb.deal(clips, k, n):
        got = capture_one(c, cap)
        print(f"{c['set']:8s} {c['clip']:22s} " + ("already there" if got is None else
                                                    f"rows {len(got['rows']):2d}  chains {len(got['chains']):5d}  wall {got['wall_s']:6.1f} s  "
                                                    f"cpu {got['cpu_s']:6.1f} s ({got['cpu_how']})"), flush=True)


def submit(args, n_clips):
    """The capture's Slurm array (tools/find_replay.sbatch)."""
    import subprocess
    extra = args.sbatch.split() if args.sbatch else []
    passed = ["--capture", "--sets", *args.sets, "--part", args.part] \
        + (["--" + fb.UNSEAL.replace("_", "-")] if getattr(args, fb.UNSEAL) else []) + (["--clips", *args.clips] if args.clips else [])
    tasks = max(1, min(args.tasks, n_clips))
    Path("logs").mkdir(exist_ok=True)
    a = subprocess.run(["sbatch", "--parsable", f"--array=0-{tasks - 1}", *extra, str(HERE / "find_replay.sbatch"), args.cap, *passed],
                       capture_output=True, text=True, check=True).stdout.strip()
    print(f"Find kept on {n_clips} clips: array job {a} ({tasks} tasks, logs/find_replay_{a}_*.out), into {args.cap}")


# ---- the replay ------------------------------------------------------------------------------------------------------
def _key(row):
    """What `points` depends on that the order can change: the track, the size, the polarity."""
    return (tuple(sorted(row["track"].items())), row["size_px"], row["dark"])


def remake(k, keep=None):
    """The list made again from capture `k` by the propose.py on the path: [Proposal], best first, and how many rows'
    `points` were not captured (a track Find did not list)."""
    from mcdonald import propose
    props = (propose.order(propose.things(k["chains"]), k["found"], k["vbg"], k["still"], k.get("slow"))[:keep or k["keep"]]
             if k["chains"] else [])
    points = {_key(r): r["points"] for r in k["rows"]}
    unknown = 0
    for p in props:
        p.frame_size = (k["W"], k["H"])
        key = _key(vars(p))
        p.points = points.get(key)
        unknown += key not in points
        p.why = p.describe()
    return props, unknown


def look_json(k, props):
    """The list as `look --propose --more --json` prints it (results.proposals), with the clip's size and frames."""
    from mcdonald import propose
    return dict(command="look", replay=True, clip=dict(width=k["W"], height=k["H"], fps=k["fps"], n0=k["n0"], n1=k["n1"]),
                results=dict(proposals=[dict(p.to_dict(), rank=i, to_accept=propose.accept_command(k["video"], p, i, len(props), None))
                                        for i, p in enumerate(props, 1)]))


def same_rows(a, b):
    """Are two lists of rows (field dicts) the same, every field to the bit? NaN equals NaN here; 0.0 and -0.0 do not."""
    return pickle.dumps(_bits(a)) == pickle.dumps(_bits(b))


def _bits(v):
    if isinstance(v, float):
        return ("f", v.hex())
    if isinstance(v, dict):
        return ("d", [(_bits(x), _bits(y)) for x, y in v.items()])
    if isinstance(v, (list, tuple)):
        return (type(v).__name__, [_bits(x) for x in v])
    return v


def _settings(pairs):
    """propose.NAME = VALUE for each NAME=VALUE (a Python literal), said; in this process and in each worker."""
    from mcdonald import propose
    for kv in pairs or ():
        name, value = kv.split("=", 1)
        if not hasattr(propose, name):
            raise SystemExit(f"propose has no {name}")
        setattr(propose, name, ast.literal_eval(value))


def replay_one(job):
    """(clip, rows written, unknown points, ordering CPU s, differs from the capture, differs from BENCH or None)."""
    path, run, check, against = job
    k = pickle.load(gzip.open(path))
    name = k["clip"]
    t0 = time.process_time()
    props, unknown = remake(k)
    took = time.process_time() - t0
    d = look_json(k, props)
    out = Path(run) / "find" / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(d, ensure_ascii=False))
    cpu_main = k.get("cpu_main_s", 0.0)
    out.with_suffix(".json.time").write_text(f"{k['wall_s']:.2f} {cpu_main:.2f} 0.00 0 0\n")
    if k.get("cpu_how") == "cgroup" and k["cpu_s"] == k["cpu_s"]:
        out.with_suffix(".json.cpu").write_text(f"{k['cpu_s']:.2f} {k.get('peak_mb', math.nan):.0f}\n")
    differs = None if not check else not same_rows([dict(vars(p)) for p in props], k["rows"])
    other = None
    if against:
        b = Path(against) / "find" / f"{name}.json"
        bench = json.loads(b.read_text()) if b.exists() and b.stat().st_size else None
        other = "no JSON" if bench is None else (json.loads(json.dumps(d["results"]["proposals"], ensure_ascii=False))
                                                 != (bench.get("results") or {}).get("proposals", []))
    return name, len(props), unknown, took, differs, other


def _init_worker(pairs):
    _settings(pairs)


def replay(cap, run, clips, check=False, against=None, procs=1, pairs=()):
    """Every chosen clip in CAP made again into RUN/find/; a line of what it took, and what differs."""
    names = {c["clip"] for c in clips}
    files = [f for f in sorted(Path(cap).glob("*.pkl.gz")) if f.name[:-len(".pkl.gz")] in names]
    missing = sorted(names - {f.name[:-len(".pkl.gz")] for f in files})
    (Path(run) / "find").mkdir(parents=True, exist_ok=True)
    jobs = [(str(f), str(run), check, str(against) if against else None) for f in files]
    t0 = time.time()
    if procs > 1:
        import multiprocessing
        with multiprocessing.get_context().Pool(procs, _init_worker, (list(pairs),)) as pool:
            got = pool.map(replay_one, jobs, chunksize=1)
    else:
        got = [replay_one(j) for j in jobs]
    wall = time.time() - t0
    with open(Path(run) / "replay.tsv", "w") as f:
        f.write("clip\trows\tpoints_unknown\torder_cpu_s\tdiffers_from_capture\tdiffers_from_bench\n")
        for name, n, unknown, took, differs, other in got:
            f.write(f"{name}\t{n}\t{unknown}\t{took:.4f}\t{'' if differs is None else int(differs)}\t{'' if other is None else other if isinstance(other, str) else int(other)}\n")
    say = [f"{len(got)} clips made again from {cap} in {wall:.1f} s ({procs} process{'es' if procs > 1 else ''}): ordering CPU "
           f"{sum(g[3] for g in got):.1f} s; {sum(g[2] for g in got)} rows of {sum(g[1] for g in got)} with no captured `points`"]
    if pairs:
        say.append("with propose." + ", propose.".join(pairs))
    if missing:
        say.append(f"no capture for {len(missing)} chosen clips: {' '.join(missing[:12])}{' ...' if len(missing) > 12 else ''}")
    if check:
        bad = [g[0] for g in got if g[4]]
        say.append(f"--check: {len(got) - len(bad)} of {len(got)} clips give the captured list to the bit"
                   + (f"; differ: {' '.join(bad[:20])}{' ...' if len(bad) > 20 else ''}" if bad else ""))
    if against:
        bad = [g[0] for g in got if g[5] is True]
        none = [g[0] for g in got if g[5] == "no JSON"]
        say.append(f"--against {against}: {len(got) - len(bad) - len(none)} of {len(got)} clips give look's rows exactly"
                   + (f"; differ: {' '.join(bad[:20])}{' ...' if len(bad) > 20 else ''}" if bad else "")
                   + (f"; no JSON there for {len(none)}" if none else ""))
    return "\n".join(say)


# ---- the command -----------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cap", help="the capture's folder (CAP/<clip>.pkl.gz)")
    ap.add_argument("run", nargs="?", help="the replay's run folder: RUN/find/<clip>.json, scored as find_bench scores a run")
    ap.add_argument("--capture", action="store_true", help="run Find on the clips not yet in CAP, keeping what its list is made of "
                                                           "(in this process: inside a Slurm job)")
    ap.add_argument("--submit", action="store_true", help="with --capture: submit the array (tools/find_replay.sbatch)")
    ap.add_argument("--sbatch", default="", help="with --submit: more sbatch options, e.g. \"--nice=1000 --constraint=avx2\"")
    ap.add_argument("--tasks", type=int, default=88, help="with --submit: array tasks, one CPU each (default 88)")
    ap.add_argument("--task", type=int, default=None, help="with --capture: this task's share (default SLURM_ARRAY_TASK_ID)")
    ap.add_argument("--of", type=int, default=None, help="with --capture: of how many tasks (default SLURM_ARRAY_TASK_COUNT)")
    ap.add_argument("--sets", nargs="+", choices=fb.SETS, default=list(fb.SETS))
    ap.add_argument("--part", choices=("dev", "holdout", "all"), default="dev",
                    help="the split's part (default dev); holdout and all are scored once, at a release")
    ap.add_argument("--" + fb.UNSEAL.replace("_", "-"), dest=fb.UNSEAL, action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--clips", nargs="+", help="only these clips")
    ap.add_argument("--check", action="store_true", help="say where the list made again differs from the captured one")
    ap.add_argument("--against", metavar="BENCH", help="say where it differs from a find_bench run's rows (BENCH/find/<clip>.json)")
    ap.add_argument("--set", dest="pairs", nargs="+", default=[], metavar="NAME=VALUE",
                    help="propose.NAME = VALUE (a Python literal) for the replay, for a trial")
    ap.add_argument("--procs", type=int, default=None, help="replay processes (default: the CPUs this process may use)")
    ap.add_argument("--no-score", action="store_true", help="make the lists again, do not score them")
    args = ap.parse_args()
    fb.guard(args.part, getattr(args, fb.UNSEAL))
    clips = fb.chosen(args.sets, args.part, set(args.clips) if args.clips else None)
    if not clips:
        raise SystemExit("no clips chosen")
    if args.capture:
        if args.submit:
            submit(args, len(clips))
            return
        k = args.task if args.task is not None else int(os.environ.get("SLURM_ARRAY_TASK_ID", 0))
        n = args.of if args.of is not None else int(os.environ.get("SLURM_ARRAY_TASK_COUNT", 1))
        capture_clips(clips, args.cap, k, n)
        return
    if not args.run:
        ap.error("give the replay's run folder, or --capture")
    _settings(args.pairs)
    procs = args.procs
    if procs is None:
        from mcdonald.progress import cpus
        procs = cpus()
    text = replay(args.cap, args.run, clips, args.check, args.against, max(1, procs), args.pairs)
    print(text)
    (Path(args.run) / "replay.txt").write_text(text + "\n")
    if args.no_score:
        return
    objs, rows, missing = fb.score(args.run, clips)
    stem = Path(args.run) / f"bench_{args.part}"
    fb.write(f"{stem}_objects.tsv", objs)
    fb.write(f"{stem}_clips.tsv", rows)
    summary = fb.summary(objs, rows, missing)
    Path(f"{stem}_summary.txt").write_text(summary.lstrip() + "\n")
    print("\n" + summary.lstrip())


if __name__ == "__main__":
    main()
