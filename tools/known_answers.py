#!/usr/bin/env python3
"""Known answers at scale: objects whose truth is known, run through the package as a person would, and a scorecard
(ROADMAP 0.6, item 1; method sections 97-98).

The Galileo Project's three infrared sites near Las Vegas triangulate what two or three of them see at once, and some
of what they see has a transponder's track (ADS-B) or is a cloud. That gives answers mcDonald should reach from one
camera's video, or from the sites' lines of sight, without being told them. A fixed sample of such objects, drawn once
and split by observing night into a part to set rules on and a part to score them on, is run after every change to
`drift`, `kinematics`, `report.extent` or `flicker`:

    A  drift from lines of sight   `mcdonald drift --rays`: the verdict, T1, T2, T3; height and velocity against the truth
    B  drift from one camera       the same rays, the camera that read most alone: it must say "cannot say" (fliers
                                   and drifters: a single real object's camera)
    C  the beat's false alarms     `mcdonald flicker CLIP --track TRACK --json` on each camera's clip: a beat called
    D  two cameras at once         T3 given every camera's envelope against the longest track's camera alone
    E  speed across the line of sight   `mcdonald run ... --range R`: kinematics' least speed / the truth's
    F  size against ADS-B          the same case: the size the report prints (`Case.extent()` x R / k) / the aircraft's
    G  rank                        `mcdonald batch` on each camera's clip (Find on every frame, Follow, the stages
                                   `rank` reads: G_STAGES), then `mcdonald rank` against the controls' table: the batch
                                   object on the known object's boxes, its defect, or its p-value against each class,
                                   or NO POWER and why (method section 64); beside it, the same with the frame rate's
                                   range let go (a reading of the axes, not what `rank` says)
       with --class TABLE          (KA7, method section 126) `rank` again on the same records against the standing test's
                                   own class of aircraft at 60 frames a second, a private controls table made from the
                                   set part by --make-class; where the class shares the object's night (the set part)
                                   the p-value is the one with that night held out (cross-validation by night)

The data are not in the repository. The Galileo Project's are theirs and unpublished, so the inputs live in a private
folder (the KIT) given by path, and the run and its scorecard are written outside the repository (RUN). Only
aggregate numbers (counts, medians, rates) go into the method notes. The kit:

    KIT/kit.json      {"winds": [paths of model wind files], "ground_m": 600, "pointing_err": "0.7,0.4"}
    KIT/objects.tsv   id, group, kind, part, session, h_true_m, vE_m_s, vN_m_s, vU_m_s, speed_true_m_s
                      kind: flier (should not drift) | drifter (should) | mismatch (not one body) | unknown (not scored)
                      part: set | score
    KIT/clips.tsv     id, clip, video, track, camera, frames, fov_deg, lens_k1, lens_k2, range_m, range_steady,
                      vperp_true_m_s, size_true_m        (video and track relative to KIT; the first clip of an object
                                                          is the one T3 quotes: the longest track first)
                      G reads the detector's boxes from `<video stem>_track.csv` beside the video (frame, x, y, w, h:
                      the box's centre and size) where it is there, else the track with a half-width of G_HALF px
    KIT/rays/<id>.csv the lines of sight `drift --rays` reads (time, camera, azimuth, elevation, place)

Running (everything that imports the package goes through Slurm where there is a queue):

    python3 tools/known_answers.py KIT RUN --run [--part set] [--task K --of N] [--cpus 4] [--parallel P]
    python3 tools/known_answers.py KIT RUN --score [--part set]          # RUN/scorecard_set.md and .tsv
    python3 tools/known_answers.py KIT RUN --check [--part set]          # did every step leave its files? no outcomes
    python3 tools/known_answers.py KIT --compare RUN_A RUN_B [--part set]   # object by object: what moved
    sbatch --array=0-21 tools/known_answers.sbatch KIT RUN               # the set part on 22 tasks of 4 CPUs
    python3 tools/known_answers.py KIT RUN --make-class TABLE            # KA7: the set part's aircraft as a class (private)
    python3 tools/known_answers.py KIT RUN --run --steps class --class TABLE   # rank on G's records against it (seconds)

The code under test is this checkout's `src/` by default, or `--src DIR` (another checkout's src, e.g. a `git
archive` snapshot), or `--src none --python VENV/bin/python` (an installed release: the run records its version).
Each step's output is kept (RUN/obj/<id>/...), and a step whose output is there is not run again (--again).
`MCDONALD_GPU=none`: the CPU is the reference.

**The split.** The score part is scored only at a release. `--part score` refuses without `--release`, except that
`--run --only ID` (or `--check --only ID`) may be given it to see that the runner works on one object; `--score` and
`--compare` never read it without `--release`.

**What a right answer is**, by kind (the scorecard counts each):
- flier: drift "not drifting"; never "consistent with wind-borne drift"; one camera "cannot say"; no beat;
- drifter: "consistent with wind-borne drift (tentative)" or "cannot say"; "not drifting" is a miss (clouds held by
  the terrain on windy days are a known exception); one camera "cannot say"; no beat;
- mismatch (two objects' rays mixed): any claim of drift is a claim about a point that is not there; refused or
  "cannot say" is right;
- unknown: reported, never scored.

What `rank` should say (G): an aircraft is held against the labelled airplanes, birds, drones and helicopters; were it
drawn as the airplanes were, its p-value against them is uniform, so "unlike airplanes at 0.05" should come about 5 %
of the time, and "unlike every class that could tell" is the list putting an ordinary object at its top (a false
alarm). No class holds clouds: a cloud unlike every class is the list's false alarm on a kind the classes do not hold,
as AARO's balloons are in method section 64. A defect said of a known object is listed by rule. NO POWER is counted
with its reasons: the classes' range of width, contrast and frame rate (E5) decides whether `rank` can speak at all.

The standing test's own class (KA7). The labelled classes are all filmed at 30 frames a second, and these cameras run
at 60, so E5 leaves `rank` with NO POWER on every object here. `--make-class` writes the set part's matched aircraft
(a single object, no defect) as a class of `rank`'s controls table, `aircraft`, scored, with the observing night as
its `video` so that `rank.calibrate` holds a night out whole, and the matched clouds as checks (unscored). It reads the
set part only, always: the score part is the class's test. The table is the Galileo Project's data: it lives in the
private kit, never in the repository or the data folder. Against it, an aircraft unlike the class at 0.05 is a miss of
its own class (about 5 % if the class is valid), and a cloud unlike it is the class telling a cloud from an aircraft.
"""
import argparse
import csv
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

KINDS = ("flier", "drifter", "mismatch", "unknown")
PLURAL = {"flier": "fliers", "drifter": "drifters", "mismatch": "mismatches", "unknown": "unknowns"}
VERDICTS = ("drifting", "cannot say", "not drifting", "no run")
OUTCOMES = ("passes", "cannot say", "fails", "none")
STAGES = "ingest,track,scale,kinematics,camera,report"
WITHIN = (0.05, 0.20)         # the speed's ratio within 5 % and 20 % of the truth: the report's own words (method section 53)
SIZE_FACTOR = 1.5             # a size within this factor of the aircraft's (either way)
UNSEAL = "release"
LEVEL = 0.95                  # the exact (Clopper-Pearson) interval's level
# G: the stages of `run` that `mcdonald rank` reads (rank.extract, rank.defects, rank.axes_of: survey, verify, layers,
# kinematics, camera, groups, flicker, integrity and the report's checklist), with the track and scale they stand on.
# Left out: symbology (the overlay's boresight and north pointer) and tether (rank keeps its two fields but no rule
# or axis reads them). Held on the pilot: the same records, axes, defects and p-values as every stage (NOTES.md).
G_STAGES = "ingest,survey,track,verify,layers,scale,kinematics,camera,groups,flicker,integrity,report"
G_HALF = 3.0                  # px: a box's half-size where the kit has the track's centres alone (rank_controls' FLYER_HALF)
G_AT = 0.05                   # the level `rank`'s list counts at (rank.LEVEL)
# KA8: the kit's cameras stand on fixed mounts (the Galileo Project's ring and zenith cameras), so G gives `rank` the word
# `--still-camera`: a rate in the picture is then a rate against the background (method section 142). A kit of cameras
# that moved says "still_camera": false in its kit.json.
G_STILL = True
STEPS = "flicker,run,drift,one,batch,rank,class"
# KA7: the standing test's own class, made from the set part by --make-class (method section 126)
CLASS_SOURCE = "galileo-standing"       # the controls table's `source` for the class's rows and its checks
CLASS_OF = {"flier": "aircraft", "drifter": "cloud"}   # a kind's class in the table: aircraft scored, clouds a check
CLASS_LEVELS = (0.05, 0.10, 0.50)      # the held-out p-values' shares the scorecard reads (a valid class: about these)


# ---- the kit ---------------------------------------------------------------------------------------------------------
def read_tsv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return [dict(r) for r in csv.DictReader((ln for ln in f if not ln.startswith("#")), delimiter="\t")]


def num(x):
    """A float, or None for an empty cell or 'nan'."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def steady(x):
    """A yes/no cell: 1, 1.0, true or yes."""
    return str(x).strip().lower() in ("1", "1.0", "true", "yes")


def kit(path):
    """(config, objects {id: row}, clips {id: [rows, in T3's order]}) of a kit folder."""
    path = Path(path)
    cfg = json.loads((path / "kit.json").read_text())
    objs = {}
    for r in read_tsv(path / "objects.tsv"):
        if r["kind"] not in KINDS:
            raise SystemExit(f"{r['id']}: kind {r['kind']!r} is not one of {', '.join(KINDS)}")
        if r["part"] not in ("set", "score"):
            raise SystemExit(f"{r['id']}: part {r['part']!r} is not set or score")
        objs[r["id"]] = r
    clips = {}
    if (path / "clips.tsv").exists():
        for r in read_tsv(path / "clips.tsv"):
            clips.setdefault(r["id"], []).append(r)
    return cfg, objs, clips


def chosen(objs, part, only=None):
    """The ids of `part` ('set', 'score' or 'all'), or of `only`, in a fixed order."""
    ids = sorted(i for i, r in objs.items() if part == "all" or r["part"] == part)
    if only:
        missing = [i for i in only if i not in objs]
        if missing:
            raise SystemExit(f"not in the kit: {', '.join(missing)}")
        ids = [i for i in ids if i in set(only)]
    return ids


def guard(objs, ids, unsealed, one_ok=False):
    """Refuse to touch the score part without --release (one object may be run or checked with --only)."""
    held = [i for i in ids if objs[i]["part"] == "score"]
    if held and not unsealed and not (one_ok and len(ids) == 1):
        raise SystemExit(f"{len(held)} object(s) of the score part: it is read only at a release. Develop on --part set. "
                         f"To score it at a release add --{UNSEAL}; to see the runner work on one object of it, --only ID.")


# ---- the run ---------------------------------------------------------------------------------------------------------
def one_camera(rays_text):
    """The rays of the camera that read most, alone (ties: the first by name): (camera, text of a rays file)."""
    lines = [ln for ln in rays_text.splitlines() if ln.strip()]
    head = [ln for ln in lines if ln.startswith("#")]
    body = [ln for ln in lines if not ln.startswith("#")]
    cols = body[0].split(",")
    ci = cols.index("camera")
    count = {}
    for ln in body[1:]:
        c = ln.split(",")[ci]
        count[c] = count.get(c, 0) + 1
    cam = min(count, key=lambda c: (-count[c], c))
    keep = [ln for ln in body[1:] if ln.split(",")[ci] == cam]
    return cam, "\n".join(head + [f"# the camera that read most ({cam}, {len(keep)} of {len(body) - 1} readings), alone",
                                  body[0]] + keep) + "\n"


def stem(clip_row):
    return Path(clip_row["clip"]).stem


def code_env(args, cpus, home):
    """The environment a step of the code under test runs in."""
    env = dict(os.environ, MCDONALD_GPU="none", MPLBACKEND="Agg", MCDONALD_HOME=str(home), SLURM_CPUS_PER_TASK=str(cpus),
               OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    src = args.src
    if src != "none":
        env["PYTHONPATH"] = os.pathsep.join([str(Path(src).resolve())] + [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p])
    else:
        env.pop("PYTHONPATH", None)
    return env


def step(cmd, out_json, cwd, env, log, alone=True):
    """Run one command; its stdout is kept as out_json where it is JSON. Returns (exit, wall seconds, cpu seconds). The
    CPU is the children's of this process, so it is the step's own only when no other step runs beside it (`alone`;
    else NaN): under --parallel, take the run's CPU from the scheduler."""
    cwd.mkdir(parents=True, exist_ok=True)
    t0, r0 = time.time(), os.times()
    with open(log, "w") as se:
        se.write(" ".join(str(c) for c in cmd) + "\n\n")
        se.flush()
        p = subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=se, cwd=cwd, env=env, text=True)
    r1 = os.times()
    wall = time.time() - t0
    cpu = (r1.children_user - r0.children_user) + (r1.children_system - r0.children_system) if alone else math.nan
    if out_json is not None:
        try:
            json.loads(p.stdout)
            Path(out_json).write_text(p.stdout)
        except json.JSONDecodeError:
            pass
    return p.returncode, wall, cpu


SIZE_SNIPPET = r"""
import json, sys
from mcdonald import report
c = report.Case.load(sys.argv[1])
p, how = c.extent()
kf = (c.stages.get("kinematics") or {}).get("fields") or {}
sf = (c.stages.get("scale") or {}).get("fields") or {}
k, R = sf.get("k_px_per_rad"), kf.get("range_m")
default = getattr(report, "SPOT_DEFAULT", None)
size = p * R / k if (p and k and R and how != default) else None
print(json.dumps(dict(p_px=p, how=how, k_px_per_rad=k, range_m=R, size_m=size, default=how == default)))
"""

# G, run with the code under test where the batch's files are: each clip's known object matched to the batch object on
# its boxes (`rank.match`, the rule the controls were matched by), what `rank` said of that object, and the same
# p-values with the frame rate left out of E5's range (rank.RANGE): a reading of the axes, labelled as such.
MATCH_SNIPPET = r"""
import csv, json, sys
from pathlib import Path
from mcdonald import rank as R
ranked, truths_json, ctl = (Path(a) for a in sys.argv[1:4])
T = json.loads(truths_json.read_text())
recs = (R.read_json(ranked / "rank_records.json.gz") or {}).get("records") or []      # what rank read of the batch
rk = R.read_json(ranked / "rank.json") or {}
objs = {o["key"]: o for o in rk.get("objects") or []}
host = {k: o["key"] for o in objs.values() for k in o.get("also") or []}
good = R.usable(R.read_controls(ctl))
scored = [c for c in good if c["scored"]]
classes = sorted({c["class"] for c in scored})
edges = R.strata_edges(scored)
truths = []
for t in T:
    tr = {}
    with open(t["track"], newline="") as f:
        for r in csv.DictReader(ln for ln in f if not ln.startswith("#")):
            w, h = r.get("w"), r.get("h")
            tr[int(float(r["frame"]))] = (float(r["x"]), float(r["y"]), float(w) / 2 if w else t["half"], float(h) / 2 if h else t["half"])
    truths.append(dict(video=t["clip"], name=t["clip"], cls=t["kind"], track=tr))
matched, left = R.match(recs, truths)
on = {t["name"]: (R.key_of(r), n, sh) for t, r, n, sh in matched}
keep = R.RANGE
def short(o):
    if o is None:
        return None
    d = o.get("defects") or []
    return dict(key=o["key"], defect=d[0][0] if d else "", defect_why=d[0][1] if d else "", kind=o.get("kind"),
                stratum=o.get("stratum"), p_max=o.get("p_max"), nearest=o.get("nearest"),
                classes_with_power=o.get("classes_with_power", 0),
                ps={c: {k: v for k, v in (x or {}).items() if k in ("p", "why", "axis", "z", "n")} for c, x in (o.get("ps") or {}).items()})
def letgo(o):
    if o is None or o.get("defects") or o.get("kind") == "group" or not classes:
        return None
    R.RANGE = tuple(a for a in keep if a != "fps")
    try:
        ps = R.pvalues(o["axes"], scored, classes, edges)
    finally:
        R.RANGE = keep
    p, near, k = R.least_unlike(ps)
    return dict(p_max=p, nearest=near, classes_with_power=k,
                ps={c: {k_: v for k_, v in x.items() if k_ in ("p", "why", "axis", "z", "n")} for c, x in ps.items()})
out = []
for t in T:
    key, n, sh = on.get(t["clip"], (None, 0, 0))
    k = host.get(key, key)
    o = objs.get(k) if k else None
    mine = [x for x in objs.values() if x.get("video") == t["clip"]]
    out.append(dict(clip=t["clip"], truth_frames=len(next(x["track"] for x in truths if x["name"] == t["clip"])),
                    batch_objects=len(mine), matched=k, folded=bool(key and k != key), on=n, shared=sh,
                    object=short(o), axes=(o or {}).get("axes"), letgo=letgo(o),
                    others=[short(x) for x in mine if x["key"] != k]))
print(json.dumps(dict(format="known-answers-g/1", controls=str(ctl), classes=classes, edges=edges, range=list(keep),
                      n_class={c: sum(x["class"] == c for x in scored) for c in classes}, clips=out)))
"""

# KA7, run with the code under test: `rank`'s answer against the standing test's own class (`--class`) for each clip's
# known object (the batch object G matched, known.json's `matched`) and for the others, and beside it the held-out
# reading: the p-values against the class with the object's own night left out, the strata cut again on what is left.
# Where the class has no clip of that night (the score part) the two are the same, and the scorecard counts that.
CLASS_SNIPPET = r"""
import json, sys
from pathlib import Path
from mcdonald import rank as R
ranked, known_json, ctl, night = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
K = json.loads(known_json.read_text())
rk = R.read_json(ranked / "rank.json") or {}
objs = {o["key"]: o for o in rk.get("objects") or []}
scored = [c for c in R.usable(R.read_controls(ctl)) if c["scored"]]
classes = sorted({c["class"] for c in scored})
edges = R.strata_edges(scored)
rest = [c for c in scored if c["video"] != night]
edges_out = R.strata_edges(rest)
KEEP = ("p", "why", "axis", "z", "n")
def short(o):
    d = o.get("defects") or []
    return dict(key=o["key"], defect=d[0][0] if d else "", kind=o.get("kind"), stratum=o.get("stratum"), p_max=o.get("p_max"),
                nearest=o.get("nearest"), classes_with_power=o.get("classes_with_power", 0),
                ps={c: {k: v for k, v in (x or {}).items() if k in KEEP} for c, x in (o.get("ps") or {}).items()})
def held(o):
    if o.get("defects") or o.get("kind") == "group" or not classes:
        return None
    ps = R.pvalues(o["axes"], rest, classes, edges_out)
    p, near, k = R.least_unlike(ps)
    return dict(p_max=p, nearest=near, classes_with_power=k, stratum=R.stratum(o["axes"], edges_out),
                ps={c: {k_: v for k_, v in x.items() if k_ in KEEP} for c, x in ps.items()})
out = []
for c in K.get("clips") or []:
    o = objs.get(c.get("matched")) if c.get("matched") else None
    mine = [x for x in objs.values() if x.get("video") == c["clip"] and (o is None or x["key"] != o["key"])]
    out.append(dict(clip=c["clip"], matched=c.get("matched"), object=short(o) if o else None, held=held(o) if o else None,
                    others=[dict(short(x), held=held(x)) for x in mine]))
print(json.dumps(dict(format="known-answers-class/1", controls=str(ctl), classes=classes, edges=edges, edges_held=edges_out,
                      night=night, shares_night=len(rest) < len(scored), nights=len({c["video"] for c in scored}),
                      n_class={c: sum(x["class"] == c for x in scored) for c in classes},
                      n_held={c: sum(x["class"] == c for x in rest) for c in classes}, clips=out)))
"""


def there(path):
    """A step's output is there: the file has content, and a JSON file parses. A node that dies can leave a file's name
    with no data behind it (Cannon's Lustre, 2026-11-20: a step's .rc and its JSON written in the node's last seconds
    were empty), and such a step is run again."""
    try:
        if Path(path).stat().st_size == 0:
            return False
    except OSError:
        return False
    return load_json(path) is not None if str(path).endswith(".json") else True


def run_object(oid, K, args, run, cpus):
    """Every step of one object, in order: flicker and run on each clip, drift with every envelope, drift from one camera."""
    cfg, objs, clips = K
    base = Path(run) / "obj" / oid
    base.mkdir(parents=True, exist_ok=True)
    kitp = Path(args.kit).resolve()
    py = args.python
    times = {}
    alone = args.parallel <= 1
    with tempfile.TemporaryDirectory(prefix=f"ka-{oid}-", dir=args.work) as tmp:
        env = code_env(args, cpus, Path(tmp) / "home")
        envelopes = []
        for c in clips.get(oid, []):
            s = stem(c)
            video, track = kitp / c["video"], kitp / c["track"]
            d = base / "flicker" / s
            out = d / "flicker.json"
            if "flicker" in args.steps and (args.again or not there(out)):
                rc, w, u = step([py, "-m", "mcdonald", "flicker", video, "--track", track, "--json"], out, d, env, d / "flicker.log", alone=alone)
                (d / "flicker.rc").write_text(f"{rc} {w:.1f} {u:.1f}\n")
                times[f"flicker {s}"] = (rc, w, u)
            if there(out):                        # T3 is given every envelope there, made now or by an earlier run
                envelopes.append(out)
            if "run" in args.steps and num(c.get("fov_deg")) is not None:      # no field of view: a lens the one model cannot take
                d = base / "run" / s
                if args.again or not there(d / "size.json"):
                    cmd = [py, "-m", "mcdonald", "run", video, "--track", track, "--fov", c["fov_deg"], "--only", STAGES, "--out", d / "case"]
                    for flag, key in (("--lens-k1", "lens_k1"), ("--lens-k2", "lens_k2"), ("--range", "range_m")):
                        if num(c.get(key)) is not None:
                            cmd += [flag, c[key]]
                    rc, w, u = step(cmd, None, d, env, d / "run.log", alone=alone)
                    case = next(iter(sorted((d / "case").glob("*_case.json"))), None)
                    if case is not None:
                        step([py, "-c", SIZE_SNIPPET, case], d / "size.json", d, env, d / "size.log", alone=alone)
                    (d / "run.rc").write_text(f"{rc} {w:.1f} {u:.1f}\n")
                    times[f"run {s}"] = (rc, w, u)
        rays = kitp / "rays" / f"{oid}.csv"
        common = ["--winds", ",".join(str(Path(w) if Path(w).is_absolute() else kitp / w) for w in cfg["winds"]),
                  "--ground-m", str(cfg.get("ground_m", 0)), "--pointing-err", str(cfg.get("pointing_err", "0.7,0.4")), "--json"]
        if "drift" in args.steps and rays.exists():
            d = base / "drift"
            if args.again or not there(d / "drift.json"):
                cmd = [py, "-m", "mcdonald", "drift", "--rays", rays, *common, "--out", d / "drift"]
                if envelopes:
                    cmd += ["--flicker", ",".join(str(e) for e in envelopes)]
                rc, w, u = step(cmd, d / "drift.json", d, env, d / "drift.log", alone=alone)
                (d / "drift.rc").write_text(f"{rc} {w:.1f} {u:.1f}\n")
                times["drift"] = (rc, w, u)
        if "one" in args.steps and rays.exists() and objs[oid]["kind"] in ("flier", "drifter"):   # one real object's camera
            d = base / "one"
            if args.again or not there(d / "drift.json"):
                d.mkdir(parents=True, exist_ok=True)
                cam, text = one_camera(rays.read_text())
                (d / "rays_one.csv").write_text(text)
                rc, w, u = step([py, "-m", "mcdonald", "drift", "--rays", d / "rays_one.csv", *common, "--out", d / "drift"],
                                d / "drift.json", d, env, d / "drift.log", alone=alone)
                (d / "drift.rc").write_text(f"{rc} {w:.1f} {u:.1f}\n")
                times["one"] = (rc, w, u)
        cl = clips.get(oid, [])
        g = base / "g"
        if "batch" in args.steps and cl and (args.again or not there(g / "batch.rc")):
            g.mkdir(parents=True, exist_ok=True)
            cmd = [py, "-m", "mcdonald", "batch", *[kitp / c["video"] for c in cl], "--out", g / "batch", "--only", G_STAGES,
                   "--note", f"the standing test's measure G, object {oid}"]
            if args.again and (g / "batch").exists():
                cmd += ["--again"]
            rc, w, u = step(cmd, None, g, env, g / "batch.log", alone=alone)
            (g / "batch.rc").write_text(f"{rc} {w:.1f} {u:.1f}\n")
            times["batch"] = (rc, w, u)
        if "rank" in args.steps and cl and there(g / "batch" / "batch.json") and (args.again or not there(g / "known.json")):
            ctl = Path(args.controls).resolve()
            still = ["--still-camera"] if cfg.get("still_camera", G_STILL) else []
            rc, w, u = step([py, "-m", "mcdonald", "rank", g / "batch", "--controls", ctl, "--out", g / "rank", "--json", *still],
                            None, g, env, g / "rank.log", alone=alone)
            truths = []
            for c in cl:
                box = (kitp / c["video"]).with_name(f"{stem(c)}_track.csv")
                truths.append(dict(clip=Path(c["video"]).stem, kind=objs[oid]["kind"], half=G_HALF,
                                   track=str(box if box.exists() else kitp / c["track"])))
            (g / "truths.json").write_text(json.dumps(truths, indent=1) + "\n")
            if rc == 0:
                step([py, "-c", MATCH_SNIPPET, g / "rank", g / "truths.json", ctl], g / "known.json", g, env, g / "match.log", alone=alone)
            (g / "rank.rc").write_text(f"{rc} {w:.1f} {u:.1f}\n")
            times["rank"] = (rc, w, u)
        recs = g / "rank" / "rank_records.json.gz"
        if ("class" in args.steps and args.cls and cl and there(g / "known.json") and there(recs)
                and (args.again or not there(g / "known_class.json"))):
            cls = Path(args.cls).resolve()
            still = ["--still-camera"] if cfg.get("still_camera", G_STILL) else []
            rc, w, u = step([py, "-m", "mcdonald", "rank", "--records", recs, "--controls", cls, "--out", g / "rank_class", "--json",
                             *still],
                            None, g, env, g / "rank_class.log", alone=alone)
            if rc == 0:
                step([py, "-c", CLASS_SNIPPET, g / "rank_class", g / "known.json", cls, objs[oid].get("session", "")],
                     g / "known_class.json", g, env, g / "class.log", alone=alone)
            (g / "class.rc").write_text(f"{rc} {w:.1f} {u:.1f}\n")
            times["class"] = (rc, w, u)
    return times


def cost(oid, clips):
    """Rough CPU seconds an object takes, to deal the objects out: 40 s of drift, 0.05 s a clip frame for flicker and
    run, 0.9 s a clip frame for G's batch (the set part, 2026-11-20: 95.8 object-hours at 2 CPUs over 758,857 frames)."""
    return 40.0 + sum(0.95 * (num(c.get("frames")) or 3000) for c in clips.get(oid, []))


def deal(ids, clips, k, n):
    """Task k's share of n: the objects dealt costliest first, each to the task with least so far."""
    load, mine = [0.0] * n, []
    for i in sorted(ids, key=lambda i: (-cost(i, clips), i)):
        t = min(range(n), key=lambda j: (load[j], j))
        load[t] += cost(i, clips)
        if t == k:
            mine.append(i)
    return sorted(mine)


def meta(args, run):
    """What made RUN: the code under test (its version and file, as it reports them), the checkout's commit, the host."""
    import platform
    env = code_env(args, 1, Path(tempfile.gettempdir()))
    p = subprocess.run([args.python, "-c", "import mcdonald, numpy, scipy, json; print(json.dumps(dict(version=mcdonald.__version__, "
                        "file=mcdonald.__file__, numpy=numpy.__version__, scipy=scipy.__version__)))"],
                       capture_output=True, text=True, env=env)
    try:
        code = json.loads(p.stdout)
    except json.JSONDecodeError:
        code = dict(error=p.stderr[-500:])
    commit = ""
    if args.src != "none":                            # a checkout's src/: its commit (a snapshot has none; say so in its folder)
        src = Path(args.src).resolve()
        top = subprocess.run(["git", "-C", str(src), "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
        if top and Path(top).resolve() == src.parent:
            q = subprocess.run(["git", "-C", top, "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
            dirty = subprocess.run(["git", "-C", top, "status", "--porcelain", "--", "src"], capture_output=True, text=True).stdout.strip()
            commit = q.stdout.strip() + (" with changes to src/" if dirty else "")
        elif (src.parent / "SNAPSHOT_COMMIT").exists():
            commit = (src.parent / "SNAPSHOT_COMMIT").read_text().strip()
    d = Path(run) / "meta"
    d.mkdir(parents=True, exist_ok=True)
    name = f"{platform.node()}-{os.environ.get('SLURM_ARRAY_JOB_ID', os.environ.get('SLURM_JOB_ID', os.getpid()))}"
    (d / f"{name}.json").write_text(json.dumps(dict(code=code, src=args.src, python=args.python, commit=commit, kit=str(Path(args.kit).resolve()),
                                                    host=platform.node(), date=time.strftime("%Y-%m-%d %H:%M:%S")), indent=1) + "\n")
    return code


def run_all(args, K, ids):
    cfg, objs, clips = K
    mine = deal(ids, clips, args.task, args.of)
    if args.task == 0:
        code = meta(args, args.run)
        print(f"code under test: mcdonald {code.get('version')} from {code.get('file')}", flush=True)
    print(f"task {args.task} of {args.of}: {len(mine)} objects, {args.parallel} at a time on {args.cpus} CPUs each", flush=True)

    def one(oid):
        t0 = time.time()
        times = run_object(oid, K, args, args.run, args.cpus)
        bad = [k for k, v in times.items() if v[0] not in (0, 5)]          # 5: NO POWER, a finding, not a failure
        return oid, times, bad, time.time() - t0

    with ThreadPoolExecutor(max_workers=max(1, args.parallel)) as ex:          # costliest first, so none is left to the end
        for oid, times, bad, secs in ex.map(one, sorted(mine, key=lambda i: (-cost(i, clips), i))):
            print(f"{oid}: {len(times)} steps run ({secs:.0f} s)" + (f"; exit not 0 in {', '.join(bad)}" if bad else ""), flush=True)


# ---- reading what a run left -----------------------------------------------------------------------------------------
def load_json(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError):
        return None


def verdict_of(env):
    """The drift verdict as one of VERDICTS."""
    if not env or not isinstance(env.get("results"), dict):
        return "no run"
    v = (env["results"].get("verdict") or "").lower()
    if v.startswith("consistent"):
        return "drifting"
    if v.startswith("not drifting"):
        return "not drifting"
    if v.startswith("cannot say"):
        return "cannot say"
    return "no run"


def tests_of(env):
    """{T1: outcome, ...} of a drift envelope; a test it did not run is 'none'."""
    out = {t: "none" for t in ("T1", "T2", "T3", "T4")}
    for t in ((env or {}).get("results") or {}).get("tests") or []:
        o = t.get("outcome")
        out[t.get("test")] = o if o in OUTCOMES else ("none" if o is None else str(o))
    return out


def stage_file(run, oid, which):
    """The drift stage's own file (with the fitted path), for `which` in ('drift', 'one')."""
    d = Path(run) / "obj" / oid / which
    return next(iter(sorted(d.glob("drift*_drift.json"))), None) or next(iter(sorted(d.glob("*_drift.json"))), None)


def path_of(run, oid, which="drift"):
    f = stage_file(run, oid, which)
    s = load_json(f) if f else None
    return (s or {}).get("ground_path") or {}


def read_object(run, oid, clips):
    """Everything the scorecard needs of one object from RUN."""
    base = Path(run) / "obj" / oid
    env = load_json(base / "drift" / "drift.json")
    one = load_json(base / "one" / "drift.json")
    gp = path_of(run, oid)
    got = dict(verdict=verdict_of(env), tests=tests_of(env), one=verdict_of(one), one_tests=tests_of(one),
               one_gate=path_of(run, oid, "one").get("path_gate"), path=gp, clips=[], g=load_json(base / "g" / "known.json"),
               gc=load_json(base / "g" / "known_class.json"))
    for t in ((env or {}).get("results") or {}).get("tests") or []:
        if t.get("test") == "T3":
            got["t3"] = t
    for c in clips.get(oid, []):
        s = stem(c)
        fl = load_json(base / "flicker" / s / "flicker.json")
        rc = (base / "flicker" / s / "flicker.rc")
        fr = (fl or {}).get("results") or {}
        size = load_json(base / "run" / s / "size.json")
        case = next(iter(sorted((base / "run" / s / "case").glob("*_case.json"))), None)
        kf = (((load_json(case) or {}).get("stages") or {}).get("kinematics") or {}).get("fields") or {} if case else {}
        rcs = rc.read_text().split() if rc.exists() else []
        got["clips"].append(dict(clip=s, row=c, flicker=fl is not None, flicker_rc=int(rcs[0]) if rcs else None,
                                 no_power=bool((fl or {}).get("no_power")) and not fr.get("beats"), beats=bool(fr.get("beats")),
                                 jittered=bool(fr.get("jittered")), speed=num(kf.get("lower_bound_m_per_s")),
                                 size=(size or {}).get("size_m"), how=(size or {}).get("how"), case=case is not None))
    return got


# ---- statistics ------------------------------------------------------------------------------------------------------
def exact(k, n, level=LEVEL):
    """Clopper-Pearson interval for k of n, as (lo, hi) shares."""
    if n == 0:
        return (math.nan, math.nan)
    from scipy.stats import beta
    a = 1 - level
    lo = 0.0 if k == 0 else float(beta.ppf(a / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a / 2, k + 1, n - k))
    return lo, hi


def rate_said(k, n):
    if n == 0:
        return "none run"
    lo, hi = exact(k, n)
    return f"{k} of {n} ({100 * k / n:.0f} %; {100 * lo:.0f}-{100 * hi:.0f} %)"


BOOT = 2000                   # draws of the bootstrap over observing sessions
SEED = 20261119


def by_session(ids, objs, hit, seed=SEED, draws=BOOT):
    """(sessions with a hit, sessions, lo, hi): the share of `ids` for which `hit(id)` holds, its 95 % range from a
    bootstrap that draws whole observing sessions (the objects of one night share its winds and weather, so they are
    not independent). Nones where there are no ids."""
    import random
    ses = {}
    for i in ids:
        ses.setdefault(objs[i].get("session", ""), []).append(bool(hit(i)))
    if not ses:
        return None
    keys = sorted(ses)
    rng = random.Random(seed)
    shares = []
    for _ in range(draws):
        pick = [ses[rng.choice(keys)] for _ in keys]
        n = sum(len(x) for x in pick)
        shares.append(sum(sum(x) for x in pick) / n if n else 0.0)
    shares.sort()
    return sum(any(x) for x in ses.values()), len(keys), shares[int(0.025 * draws)], shares[int(0.975 * draws) - 1]


def boot_said(b):
    return "" if b is None else f"; on {b[0]} of {b[1]} nights, {100 * b[2]:.0f}-{100 * b[3]:.0f} % over nights"


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None and math.isfinite(x))
    if not xs:
        return None
    i = (len(xs) - 1) * q
    lo, hi = int(math.floor(i)), int(math.ceil(i))
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def spread(xs, fmt="{:.2f}"):
    xs = [x for x in xs if x is not None and math.isfinite(x)]
    if not xs:
        return "none"
    return f"{fmt.format(pct(xs, 0.5))} ({fmt.format(pct(xs, 0.1))}-{fmt.format(pct(xs, 0.9))}), n {len(xs)}"


# ---- the scorecard ---------------------------------------------------------------------------------------------------
def geometry(o, got):
    """(|height error| / true height, |velocity error| in m/s) of the fitted path, or Nones."""
    gp = got["path"]
    h, ht = num(gp.get("height_m")), num(o.get("h_true_m"))
    v = list(gp.get("v_m_s") or []) + [gp.get("climb_m_s")]          # east and north over the ground, and the climb
    vt = [num(o.get(k)) for k in ("vE_m_s", "vN_m_s", "vU_m_s")]
    dh = abs(h - ht) / ht if h is not None and ht else None
    dv = (math.sqrt(sum((a - b) ** 2 for a, b in zip(v, vt))) if isinstance(v, list) and len(v) == 3 and None not in vt
          and all(num(a) is not None for a in v) else None)
    return dh, dv


def score(K, run, ids):
    """(markdown, rows): the scorecard of `ids` in RUN."""
    cfg, objs, clips = K
    got = {i: read_object(run, i, clips) for i in ids}
    groups = sorted({objs[i]["group"] for i in ids}, key=lambda g: (KINDS.index(objs[next(i for i in ids if objs[i]['group'] == g)]["kind"]), g))
    by_group = {g: [i for i in ids if objs[i]["group"] == g] for g in groups}
    by_kind = {k: [i for i in ids if objs[i]["kind"] == k] for k in KINDS}
    rows, md = [], []

    def add(measure, who, what, k=None, n=None, value=None):
        rows.append(dict(measure=measure, who=who, what=what, k="" if k is None else k, n="" if n is None else n,
                         value="" if value is None else value))

    md.append(f"# Known answers: the scorecard of {len(ids)} objects\n")
    sessions = sorted({objs[i].get("session", "") for i in ids})
    for m in sorted((Path(run) / "meta").glob("*.json")):
        mt = load_json(m) or {}
        code = mt.get("code") or {}
        md.append(f"Code under test: mcdonald {code.get('version')} from `{code.get('file')}`"
                  + (f" (commit {mt['commit']})" if mt.get("commit") else "") + f"; NumPy {code.get('numpy')}, SciPy {code.get('scipy')}; "
                  f"{mt.get('host')}, {mt.get('date')}.\n")
    md.append(f"Run `{run}`; {len(sessions)} observing sessions; parts: "
              + ", ".join(f"{p} {sum(objs[i]['part'] == p for i in ids)}" for p in ("set", "score") if any(objs[i]['part'] == p for i in ids)) + ".\n")

    # A. drift from the lines of sight
    md.append("## A. Drift from the lines of sight (`drift --rays`, every camera's T3 envelope)\n")
    md.append("| group | kind | n | drifting / cannot say / not drifting / no run | T1 passes / cannot say / fails | T2 passes / cannot say / fails | T3 passes / cannot say / fails / none | refused (no one path) | height error in %: median (10-90 %) | velocity error in m/s |")
    md.append("|---|---|---|---|---|---|---|---|---|---|")
    for g in groups + [f"all {PLURAL[k]}" for k in KINDS if by_kind[k]]:
        mem = by_group[g] if g in by_group else by_kind[next(k for k in KINDS if g == f"all {PLURAL[k]}")]
        kind = objs[mem[0]]["kind"]
        vc = {v: sum(got[i]["verdict"] == v for i in mem) for v in VERDICTS}
        tc = {t: {o: sum(got[i]["tests"][t] == o for i in mem) for o in OUTCOMES} for t in ("T1", "T2", "T3")}
        refused = sum(got[i]["path"].get("misfit_gate") is False for i in mem)
        geo = [geometry(objs[i], got[i]) for i in mem]
        dh = [x for x, _ in geo if x is not None]
        dv = [y for _, y in geo if y is not None]
        md.append(f"| {g} | {kind} | {len(mem)} | {' / '.join(str(vc[v]) for v in VERDICTS)} | "
                  f"{' / '.join(str(tc['T1'][o]) for o in OUTCOMES[:3])} | {' / '.join(str(tc['T2'][o]) for o in OUTCOMES[:3])} | "
                  f"{' / '.join(str(tc['T3'][o]) for o in OUTCOMES)} | {refused} | "
                  f"{spread([100 * x for x in dh], '{:.1f}') if kind in ('flier', 'drifter') else ''} | "
                  f"{spread(dv, '{:.1f}') if kind in ('flier', 'drifter') else ''} |")
        for v in VERDICTS:
            add("A drift", g, f"verdict {v}", vc[v], len(mem))
        for t in ("T1", "T2", "T3"):
            for o in OUTCOMES:
                add("A drift", g, f"{t} {o}", tc[t][o], len(mem))
        add("A drift", g, "refused: no one path", refused, len(mem))
        if kind in ("flier", "drifter"):
            add("A drift", g, "height error median, %", value=None if not dh else round(100 * pct(dh, 0.5), 2))
            add("A drift", g, "height error 90th percentile, %", value=None if not dh else round(100 * pct(dh, 0.9), 2))
            add("A drift", g, "velocity error median, m/s", value=None if not dv else round(pct(dv, 0.5), 2))
            add("A drift", g, "velocity error 90th percentile, m/s", value=None if not dv else round(pct(dv, 0.9), 2))
    md.append("")
    key = []
    fl, dr, mm = by_kind["flier"], by_kind["drifter"], by_kind["mismatch"]
    if fl:
        k = sum(got[i]["verdict"] == "drifting" for i in fl)
        key.append(f"- \"drifting\" said of a flier: {rate_said(k, len(fl))} (a false alarm: should be none)"
                   + boot_said(by_session(fl, objs, lambda i: got[i]["verdict"] == "drifting")))
        add("A key", "flier", "drifting said (false alarm)", k, len(fl))
        k = sum(got[i]["verdict"] == "not drifting" for i in fl)
        key.append(f"- \"not drifting\" said of a flier: {rate_said(k, len(fl))}"
                   + boot_said(by_session(fl, objs, lambda i: got[i]["verdict"] == "not drifting")))
        add("A key", "flier", "not drifting said", k, len(fl))
    if dr:
        k = sum(got[i]["verdict"] == "drifting" for i in dr)
        key.append(f"- \"drifting\" said of a drifter: {rate_said(k, len(dr))}"
                   + boot_said(by_session(dr, objs, lambda i: got[i]["verdict"] == "drifting")))
        add("A key", "drifter", "drifting said", k, len(dr))
        k = sum(got[i]["verdict"] == "not drifting" for i in dr)
        key.append(f"- \"not drifting\" said of a drifter: {rate_said(k, len(dr))} (a miss)"
                   + boot_said(by_session(dr, objs, lambda i: got[i]["verdict"] == "not drifting")))
        add("A key", "drifter", "not drifting said (miss)", k, len(dr))
    if mm:
        k = sum(got[i]["verdict"] == "drifting" for i in mm)
        key.append(f"- \"drifting\" said of a mismatch (two objects' rays): {rate_said(k, len(mm))}"
                   + boot_said(by_session(mm, objs, lambda i: got[i]["verdict"] == "drifting")))
        add("A key", "mismatch", "drifting said", k, len(mm))
        k = sum(got[i]["path"].get("misfit_gate") is False for i in mm)
        key.append(f"- a mismatch refused as no one path: {rate_said(k, len(mm))}")
        add("A key", "mismatch", "refused: no one path", k, len(mm))
    norun = [i for i in ids if got[i]["verdict"] == "no run"]
    key.append(f"- runs with no verdict: {len(norun)}" + (f" ({', '.join(norun[:5])}{', ...' if len(norun) > 5 else ''})" if norun else ""))
    md += key + [""]

    # B. one camera
    md.append("## B. Drift from one camera alone (the camera that read most)\n")
    scored = [i for i in ids if objs[i]["kind"] in ("flier", "drifter")]
    vc = {v: sum(got[i]["one"] == v for i in scored) for v in VERDICTS}
    gate = sum(got[i]["one_gate"] is False for i in scored)
    not_cs = sum(got[i]["one"] not in ("cannot say", "no run") for i in scored)
    md.append(f"- verdicts (drifting / cannot say / not drifting / no run): {' / '.join(str(vc[v]) for v in VERDICTS)} of {len(scored)}")
    md.append(f"- anything but \"cannot say\" from one camera: {rate_said(not_cs, len(scored) - vc['no run'])} (should be none)")
    md.append(f"- refused by the path gate (one camera standing still cannot range): {gate} of {len(scored) - vc['no run']} run\n")
    for v in VERDICTS:
        add("B one camera", "flier+drifter", f"verdict {v}", vc[v], len(scored))
    add("B one camera", "flier+drifter", "not cannot say", not_cs, len(scored) - vc["no run"])
    add("B one camera", "flier+drifter", "path gate refused", gate, len(scored))

    # C. the beat's false alarms, clip by clip
    md.append("## C. The beat's false alarms (`flicker`, each camera's clip)\n")
    md.append("| who | clips | run | no power | a beat called | of those, given to the track | objects with a beat on any clip |")
    md.append("|---|---|---|---|---|---|---|")
    for who, mem in [(g, by_group[g]) for g in groups] + [(f"all {PLURAL[k]}", by_kind[k]) for k in ("flier", "drifter") if by_kind[k]]:
        cl = [c for i in mem for c in got[i]["clips"]]
        if not cl:
            continue
        ran = [c for c in cl if c["flicker"]]
        nop = sum(c["no_power"] for c in ran)
        beat = sum(c["beats"] for c in ran)
        jit = sum(c["jittered"] for c in ran)
        objb = sum(any(c["beats"] for c in got[i]["clips"]) for i in mem if got[i]["clips"])
        nobj = sum(bool(got[i]["clips"]) for i in mem)
        md.append(f"| {who} | {len(cl)} | {len(ran)} | {nop} | {rate_said(beat, len(ran) - nop)} | {jit} | {objb} of {nobj} |")
        add("C beat", who, "clips", len(ran), len(cl))
        add("C beat", who, "no power", nop, len(ran))
        add("C beat", who, "beat called (false alarm)", beat, len(ran) - nop)
        add("C beat", who, "beat given to the track", jit, len(ran))
        add("C beat", who, "objects with a beat on any clip", objb, nobj)
    md.append("")

    # D. two cameras at once
    md.append("## D. Two cameras at once (T3 with every camera's envelope, against the longest track's camera alone)\n")
    multi = [i for i in ids if objs[i]["kind"] in ("flier", "drifter") and sum(c["flicker"] for c in got[i]["clips"]) >= 2]
    first_beats = sum(bool(got[i]["clips"]) and got[i]["clips"][0]["beats"] for i in multi)
    any_beats = sum(any(c["beats"] for c in got[i]["clips"]) for i in multi)
    t3_fails = sum(got[i]["tests"]["T3"] == "fails" for i in multi)
    md.append(f"- objects with two cameras' envelopes or more: {len(multi)}")
    md.append(f"- a beat on the longest track's camera alone (what one camera would give T3): {rate_said(first_beats, len(multi))}")
    md.append(f"- a beat on any one of its cameras: {rate_said(any_beats, len(multi))}")
    md.append(f"- T3 fails with every camera given (the several-camera rule): {rate_said(t3_fails, len(multi))}\n")
    add("D two cameras", "flier+drifter", "objects with 2+ envelopes", len(multi), len(multi))
    add("D two cameras", "flier+drifter", "beat on the longest track's camera", first_beats, len(multi))
    add("D two cameras", "flier+drifter", "beat on any camera", any_beats, len(multi))
    add("D two cameras", "flier+drifter", "T3 fails, every camera", t3_fails, len(multi))

    # E. speed across the line of sight
    md.append("## E. The speed across the line of sight (`run`, the range given): kinematics' least speed / the truth's\n")
    md.append("| who | clips with a case | ratio: median (10-90 %) | within 5 % | within 20 % | above the truth by more than 5 % | the range steady (within 5 %): median (10-90 %) |")
    md.append("|---|---|---|---|---|---|---|")
    for who, kinds in (("fliers", ("flier",)), ("drifters", ("drifter",))):
        cl = [c for i in ids if objs[i]["kind"] in kinds for c in got[i]["clips"] if num(c["row"].get("fov_deg")) is not None]
        r = [(c["speed"] / num(c["row"]["vperp_true_m_s"]), steady(c["row"].get("range_steady")))
             for c in cl if c["speed"] is not None and num(c["row"].get("vperp_true_m_s"))]
        if not cl:
            continue
        ratio = [x for x, _ in r]
        level = [x for x, s in r if s]
        w5 = sum(abs(x - 1) <= WITHIN[0] for x in ratio)
        w20 = sum(abs(x - 1) <= WITHIN[1] for x in ratio)
        above = sum(x > 1 + WITHIN[0] for x in ratio)
        md.append(f"| {who} | {sum(c['case'] for c in cl)} of {len(cl)} | {spread(ratio, '{:.3f}')} | {rate_said(w5, len(ratio))} | "
                  f"{rate_said(w20, len(ratio))} | {rate_said(above, len(ratio))} | {spread(level, '{:.3f}')} |")
        add("E speed", who, "clips with a speed", len(ratio), len(cl))
        add("E speed", who, "ratio median", value=None if not ratio else round(pct(ratio, 0.5), 4))
        add("E speed", who, "ratio 10th percentile", value=None if not ratio else round(pct(ratio, 0.1), 4))
        add("E speed", who, "ratio 90th percentile", value=None if not ratio else round(pct(ratio, 0.9), 4))
        add("E speed", who, "within 5 %", w5, len(ratio))
        add("E speed", who, "within 20 %", w20, len(ratio))
        add("E speed", who, "above the truth by more than 5 %", above, len(ratio))
        add("E speed", who, "range steady: ratio median", value=None if not level else round(pct(level, 0.5), 4))
    md.append("")

    # F. size against the aircraft's
    md.append("## F. The size the report prints, against the aircraft's (the larger of span and length across the line of sight)\n")
    cl = [c for i in ids if objs[i]["kind"] == "flier" for c in got[i]["clips"]
          if num(c["row"].get("size_true_m")) and num(c["row"].get("fov_deg")) is not None]
    sized = [c for c in cl if c["size"] is not None]
    ratio = [c["size"] / num(c["row"]["size_true_m"]) for c in sized]
    inside = sum(1 / SIZE_FACTOR <= x <= SIZE_FACTOR for x in ratio)
    hows = {}
    for c in cl:
        hows[c["how"] or "no case"] = hows.get(c["how"] or "no case", 0) + 1
    md.append(f"- clips of aircraft of known type (the zenith cameras' fisheye left out): {len(cl)}; the report gives a size on {len(sized)}")
    md.append(f"- size / the aircraft's: {spread(ratio)}")
    md.append(f"- within a factor of {SIZE_FACTOR:g}: {rate_said(inside, len(ratio))}")
    md.append("- where the image extent came from: " + "; ".join(f"{h}: {n}" for h, n in sorted(hows.items(), key=lambda x: -x[1])) + "\n")
    add("F size", "fliers", "clips of known type", len(cl), len(cl))
    add("F size", "fliers", "a size printed", len(sized), len(cl))
    add("F size", "fliers", "ratio median", value=None if not ratio else round(pct(ratio, 0.5), 4))
    add("F size", "fliers", "ratio 10th percentile", value=None if not ratio else round(pct(ratio, 0.1), 4))
    add("F size", "fliers", "ratio 90th percentile", value=None if not ratio else round(pct(ratio, 0.9), 4))
    add("F size", "fliers", f"within a factor of {SIZE_FACTOR:g}", inside, len(ratio))

    md += score_g(got, objs, ids, groups, by_group, by_kind, add)
    md += score_class(got, objs, ids, groups, by_group, by_kind, add)

    # the run's health
    md.append("## The run\n")
    health = {"drift.rc": [], "one": [], "flicker.rc": [], "run.rc": [], "batch.rc": [], "rank.rc": [], "class.rc": []}
    for i in ids:
        b = Path(run) / "obj" / i
        for f in ("batch.rc", "rank.rc", "class.rc"):
            if (b / "g" / f).exists():
                health[f].append((b / "g" / f).read_text().split())
        for f in (b / "drift" / "drift.rc",):
            if f.exists():
                health["drift.rc"].append(f.read_text().split())
        if (b / "one" / "drift.rc").exists():
            health["one"].append((b / "one" / "drift.rc").read_text().split())
        for f in b.glob("flicker/*/flicker.rc"):
            health["flicker.rc"].append(f.read_text().split())
        for f in b.glob("run/*/run.rc"):
            health["run.rc"].append(f.read_text().split())
    for name, v in health.items():
        if not v:
            continue
        codes = {}
        for x in v:
            codes[x[0] if x else "unreadable"] = codes.get(x[0] if x else "unreadable", 0) + 1     # an empty file: a step cut off
        v = [x for x in v if x]
        wall = sum(float(x[1]) for x in v if len(x) > 1)
        cpu = [float(x[2]) for x in v if len(x) > 2 and math.isfinite(float(x[2]))]
        md.append(f"- {name.split('.')[0]}: {len(v)} runs, exit codes {dict(sorted(codes.items()))}, {wall / 3600:.2f} hours of wall time"
                  + (f", {sum(cpu) / 3600:.2f} CPU-hours" if len(cpu) == len(v) else " (CPU: the scheduler's, steps ran side by side)"))
        add("run", name.split(".")[0], "runs", len(v), len(v))
        add("run", name.split(".")[0], "wall hours", value=round(wall / 3600, 3))
        if len(cpu) == len(v):
            add("run", name.split(".")[0], "CPU-hours", value=round(sum(cpu) / 3600, 3))
    md.append("")
    return "\n".join(md) + "\n", rows


# ---- G: rank ---------------------------------------------------------------------------------------------------------
NO_POWER_WHY = (("frame rate", lambda w: w.startswith("outside the class's range") and "fps " in w),
                ("width", lambda w: w.startswith("outside the class's range") and "size_px " in w),
                ("contrast", lambda w: w.startswith("outside the class's range") and "; contrast " in "; " + w.split(": ", 1)[-1]),
                ("too few of the class at its contrast", lambda w: f"under the" in w and "needs" in w),
                ("no stratum (no contrast read)", lambda w: "no stratum" in w),
                ("no shared measurement", lambda w: "share a measurement" in w or "none of the scored" in w))


def g_state(c):
    """What `rank` said of one clip's known object: 'no batch', 'not found', 'defect', 'group', 'no power', 'power'."""
    if c is None:
        return "no batch"
    o = c.get("object")
    if not c.get("matched") or o is None:
        return "not found"
    if o.get("defect"):
        return "defect"
    if o.get("kind") == "group":
        return "group"
    return "power" if o.get("p_max") is not None else "no power"


def g_clips(got, mem):
    """[(object id, clip entry of known.json or None)] of the members' clips that G was run on, and how many clips."""
    out, n = [], 0
    for i in mem:
        n += len(got[i]["clips"])
        for c in ((got[i].get("g") or {}).get("clips") or []):
            out.append((i, c))
    return out, n


ENOUGH = 2   # rank.ENOUGH (RK1): "unlike every class" needs two classes that could tell, or every class of a smaller table


def unlike(r, cls=None, at=G_AT):
    """Whether a rank reading (`object` or `letgo`) is unlike every class with power at `at` (or unlike `cls`); as
    `rank.p_every`, enough classes must have power (RK1)."""
    if not r:
        return None
    if cls is None:
        if r.get("p_max") is None:
            return None
        return r["p_max"] <= at and r.get("classes_with_power", 0) >= min(ENOUGH, len(r.get("ps") or {}))
    p = ((r.get("ps") or {}).get(cls) or {}).get("p")
    return None if p is None else p <= at


def score_g(got, objs, ids, groups, by_group, by_kind, add):
    """Section G of the scorecard: what `rank` said of each clip's known object."""
    md = ["## G. `rank`: the batch object on the known object, held against the labelled classes (method section 64)\n"]
    head = next((got[i]["g"] for i in ids if got[i].get("g")), None)
    if head is None:
        md += ["Not run (`--steps batch,rank`).", ""]
        return md
    nc = head.get("n_class") or {}
    md.append(f"Controls: `{Path(head.get('controls') or '').name}`, the classes and their usable objects: "
              + ", ".join(f"{c} {nc.get(c)}" for c in head.get("classes") or []) + f"; strata cut at {head.get('edges')}; "
              f"E5's range on {', '.join(head.get('range') or [])}. A clip's known object is the batch object on the "
              "detector's boxes (`rank.match`: on 10 frames or more and half the shared frames, the box plus 2 px).\n")
    md.append("| who | clips | G run | the known object found and followed | a defect (first rule) | a group | no power | "
              "with power | unlike every class at 0.05 | unlike airplanes at 0.05 | other batch objects in the clips |")
    md.append("|---|---|---|---|---|---|---|---|---|---|---|")
    whos = [(g, by_group[g]) for g in groups] + [(f"all {PLURAL[k]}", by_kind[k]) for k in ("flier", "drifter", "unknown") if by_kind[k]]
    for who, mem in whos:
        cl, n = g_clips(got, mem)
        if not n:
            continue
        st = [g_state(c) for _, c in cl]
        found = [c for (_, c), s in zip(cl, st) if s not in ("no batch", "not found")]
        dfx = {}
        for c in found:
            d = c["object"].get("defect")
            if d:
                dfx[d] = dfx.get(d, 0) + 1
        pw = [c for (_, c), s in zip(cl, st) if s == "power"]
        every = sum(bool(unlike(c["object"])) for c in pw)
        air = [unlike(c["object"], "airplane") for c in pw]
        air = [x for x in air if x is not None]
        others = [o for _, c in cl for o in c.get("others") or []]
        md.append(f"| {who} | {n} | {len(cl)} | {rate_said(len(found), len(cl))} | "
                  + (", ".join(f"{k} {v}" for k, v in sorted(dfx.items(), key=lambda kv: -kv[1])) or "0") + " | "
                  f"{st.count('group')} | {st.count('no power')} | {len(pw)} | {rate_said(every, len(pw))} | "
                  f"{rate_said(sum(air), len(air))} | {len(others)} |")
        add("G rank", who, "clips", len(cl), n)
        add("G rank", who, "known object found and followed", len(found), len(cl))
        for k, v in dfx.items():
            add("G rank", who, f"defect {k}", v, len(found))
        add("G rank", who, "group", st.count("group"), len(found))
        add("G rank", who, "no power", st.count("no power"), len(found))
        add("G rank", who, "with power", len(pw), len(found))
        add("G rank", who, "unlike every class at 0.05", every, len(pw))
        add("G rank", who, "unlike airplanes at 0.05", sum(air), len(air))
        add("G rank", who, "other batch objects", len(others), len(cl))
    md.append("")
    key = []
    for kind in ("flier", "drifter"):
        cl, _ = g_clips(got, by_kind[kind])
        if not cl:
            continue
        # class by class: how often each class could tell, and why not (a clip's reasons for one class may be several)
        sing = [c for _, c in cl if g_state(c) in ("no power", "power")]
        table = {}
        for c in sing:
            for cls, x in (c["object"].get("ps") or {}).items():
                t = table.setdefault(cls, dict(power=0, **{name: 0 for name, _ in NO_POWER_WHY}))
                if x.get("p") is not None:
                    t["power"] += 1
                for name, test in NO_POWER_WHY:
                    t[name] += bool(test(x.get("why") or ""))
        if sing:
            key.append(f"- {PLURAL[kind]}' clips of a single object with no defect ({len(sing)}), class by class: "
                       + "; ".join(f"{cls} could tell on {t['power']}, not for " + (", ".join(f"{k} {v}" for k, v in t.items()
                                                                                         if k != "power" and v) or "no reason")
                                   for cls, t in sorted(table.items())))
        for cls, t in table.items():
            for k, v in t.items():
                add("G no power", PLURAL[kind], f"{cls}: {k}", v, len(sing))
        objs_found = sum(any(g_state(c) not in ("no batch", "not found") for c in ((got[i].get("g") or {}).get("clips") or []))
                         for i in by_kind[kind] if got[i].get("g"))
        objs_every = sum(any(g_state(c) == "power" and unlike(c["object"]) for c in ((got[i].get("g") or {}).get("clips") or []))
                         for i in by_kind[kind] if got[i].get("g"))
        n_obj = sum(bool(got[i].get("g")) for i in by_kind[kind])
        key.append(f"- {PLURAL[kind]} found and followed on at least one clip: {rate_said(objs_found, n_obj)}; unlike every class "
                   f"at 0.05 on at least one clip: {objs_every} of {n_obj}"
                   + boot_said(by_session([i for i in by_kind[kind] if got[i].get("g")], objs,
                                          lambda i: any(g_state(c) not in ("no batch", "not found") for c in got[i]["g"]["clips"]))))
        add("G key", PLURAL[kind], "objects found on a clip", objs_found, n_obj)
        add("G key", PLURAL[kind], "objects unlike every class on a clip", objs_every, n_obj)
        # the labelled reading: the frame rate let go from E5's range
        lg = [c["letgo"] for _, c in cl if c.get("letgo")]
        lp = [r for r in lg if r.get("p_max") is not None]
        near = {}
        for r in lp:
            near[r["nearest"]] = near.get(r["nearest"], 0) + 1
        ev = sum(bool(unlike(r)) for r in lp)
        air = [x for x in (unlike(r, "airplane") for r in lp) if x is not None]
        could = {}
        for r in lg:
            for cls, x in (r.get("ps") or {}).items():
                could[cls] = could.get(cls, 0) + (x.get("p") is not None)
        key.append(f"- {PLURAL[kind]}, the frame rate's range let go (a reading of the axes, NOT what `rank` says): "
                   f"{len(lp)} of {len(lg)} clips with a class able to tell (" + ", ".join(f"{k} on {v}" for k, v in sorted(could.items()))
                   + "); least unlike "
                   + (", ".join(f"{k} {v}" for k, v in sorted(near.items(), key=lambda kv: -kv[1])) or "none")
                   + f"; unlike every class at 0.05: {rate_said(ev, len(lp))}"
                   + (f"; unlike airplanes at 0.05: {rate_said(sum(air), len(air))}" if kind == "flier" else ""))
        add("G let go", PLURAL[kind], "clips with power", len(lp), len(lg))
        for k, v in could.items():
            add("G let go", PLURAL[kind], f"{k} could tell", v, len(lg))
        for k, v in near.items():
            add("G let go", PLURAL[kind], f"least unlike {k}", v, len(lp))
        add("G let go", PLURAL[kind], "unlike every class at 0.05", ev, len(lp))
        if kind == "flier":
            add("G let go", PLURAL[kind], "unlike airplanes at 0.05", sum(air), len(air))
    others = [o for i in ids for c in ((got[i].get("g") or {}).get("clips") or []) for o in c.get("others") or []]
    od = {}
    for o in others:
        k = o.get("defect") or ("group" if o.get("kind") == "group" else "with power" if o.get("p_max") is not None else "no power")
        od[k] = od.get(k, 0) + 1
    key.append(f"- other batch objects in the clips (not on the known object; what they are is not known): {len(others)}: "
               + ", ".join(f"{k} {v}" for k, v in sorted(od.items(), key=lambda kv: -kv[1])))
    md += key + [""]
    return md


# ---- KA7: the standing test's own class --------------------------------------------------------------------------------
def _cell(v):
    """A controls table's cell, exact: a float as Python's shortest round trip (rank.read_controls reads any float)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(int(v))
    return repr(float(v)) if isinstance(v, float) else str(v)


def make_class(K, run, ids, out):
    """KA7: write the set part's known objects that G matched as a controls table `mcdonald rank --controls` reads
    (rank.read_controls' columns, rank.AXES as G's known.json carries them): each flier's clip as `aircraft`, scored,
    each drifter's as `cloud`, a check (unscored); a defect or a group kept and marked (rank.usable leaves it out of
    any class). `video` is the observing night, so `rank.calibrate` leaves a night out whole. The set part only, always:
    the score part is the class's test, read once at a release. Returns a summary dict."""
    cfg, objs, clips = K
    bad = [i for i in ids if objs[i]["part"] != "set"]
    if bad:
        raise SystemExit(f"--make-class reads the set part only: {len(bad)} object(s) of the score part were asked for. "
                         "The class is scored on the score part at a release; it is never made from it.")
    rows, axes, missing = [], None, []
    for i in ids:
        o = objs[i]
        if o["kind"] not in CLASS_OF or not clips.get(i):
            continue
        k = load_json(Path(run) / "obj" / i / "g" / "known.json")
        if k is None:
            missing.append(i)
            continue
        for c in k.get("clips") or []:
            ob, ax = c.get("object"), c.get("axes")
            if not c.get("matched") or not ob or not ax:
                continue
            if axes is None:
                axes = list(ax)
            elif list(ax) != axes:
                raise SystemExit(f"{i} {c['clip']}: its axes are not the other clips' ({', '.join(sorted(set(ax) ^ set(axes)))}): "
                                 "G's files were made by versions of `rank` with different axes")
            rows.append(dict(source=CLASS_SOURCE, cls=CLASS_OF[o["kind"]], scored=o["kind"] == "flier", video=o.get("session", ""),
                             key=ob["key"], truth=f"{i}/{c['clip']}", on=c.get("on", 0), shared=c.get("shared", 0),
                             kind=ob.get("kind") or "single", defect=ob.get("defect") or "", axes=ax))
    if not rows:
        raise SystemExit(f"{run}: no known object matched in G's files of the set part (run --steps batch,rank first)")
    made = sorted({(((load_json(m) or {}).get("code") or {}).get("version"), (load_json(m) or {}).get("commit") or "")
                   for m in (Path(run) / "meta").glob("*.json")}, key=str)
    usable = [r for r in rows if r["scored"] and not r["defect"] and r["kind"] == "single"]
    nights = sorted({r["video"] for r in usable})
    head = ["# The Galileo Project's standing test, set part: a class of `mcdonald rank` for its cameras at 60 frames a second "
            "(KA7; the toolkit's docs/method.md section 126).",
            "# PRIVATE: the Galileo Project's data. Never in the mcdonald repository or its data folder; aggregate numbers only "
            "in public files.",
            f"# Made {time.strftime('%Y-%m-%d')} by tools/known_answers.py --make-class from {Path(run).resolve()}: "
            f"{len(ids)} objects of the set part; G's batches by "
            + ("; ".join(f"mcdonald {v}" + (f" ({c})" if c else "") for v, c in made) or "a version not recorded") + ".",
            f"# Class `aircraft` (scored): {len(usable)} clips of a single object with no defect, on {len(nights)} nights. "
            "Class `cloud`: a check, unscored. A defect or a group is kept and marked, and is in no class.",
            "# `video` is the observing night (the local day, UTC - 8 h): rank's calibration leaves a night's clips out together."]
    with open(out, "w", newline="") as f:
        f.write("\n".join(head) + "\n")
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["source", "class", "scored", "video", "key", "truth", "on", "shared", "kind", "defect"] + axes)
        for r in rows:
            w.writerow([r["source"], r["cls"], int(r["scored"]), r["video"], r["key"], r["truth"], r["on"], r["shared"], r["kind"],
                        r["defect"]] + [_cell(r["axes"].get(a)) for a in axes])
    con = sorted(r["axes"]["contrast"] for r in usable if r["axes"].get("contrast"))
    summ = dict(rows=len(rows), usable=len(usable), nights=len(nights), missing=missing,
                checks=sum(not r["scored"] and not r["defect"] and r["kind"] == "single" for r in rows),
                marked=sum(bool(r["defect"]) or r["kind"] != "single" for r in rows),
                median_contrast=statistics.median(con) if con else None, made=made)
    print(f"{out}: {summ['rows']} rows; class aircraft {summ['usable']} usable clips on {summ['nights']} nights (median contrast "
          f"{summ['median_contrast']}); {summ['checks']} clouds as checks; {summ['marked']} marked (a defect or a group)"
          + (f"; no G files for {len(missing)} objects: {', '.join(missing[:5])}" if missing else ""))
    return summ


def class_state(c):
    """What `rank` could say of one clip's known object against the class: 'not found', 'defect', 'group', 'no power',
    'power' (read from known_class.json's held-out reading, which is rank's own where the class has none of its night)."""
    o = c.get("object")
    if not c.get("matched") or o is None:
        return "not found"
    if o.get("defect"):
        return "defect"
    if o.get("kind") == "group":
        return "group"
    return "power" if (c.get("held") or {}).get("p_max") is not None else "no power"


def _p(r, cls):
    return num((((r or {}).get("ps") or {}).get(cls) or {}).get("p"))


def boot_groups(groups, seed=SEED, draws=BOOT):
    """The 95 % range of a share from a bootstrap that draws whole groups (nights): groups = [[bool...]...]."""
    import random
    groups = [g_ for g_ in groups if g_]
    if not groups:
        return None
    rng = random.Random(seed)
    shares = []
    for _ in range(draws):
        pick = [groups[rng.randrange(len(groups))] for _ in groups]
        n = sum(len(x) for x in pick)
        shares.append(sum(sum(x) for x in pick) / n if n else 0.0)
    shares.sort()
    return shares[int(0.025 * draws)], shares[int(0.975 * draws) - 1]


def score_class(got, objs, ids, groups, by_group, by_kind, add):
    """Section G with the standing test's own class (KA7): what `rank` says of each clip's known object against it, as
    the held-out reading where the class holds the object's night (cross-validation by night), and rank's own where it
    does not (the two are then the same: counted)."""
    heads = [(i, got[i]["gc"]) for i in ids if got[i].get("gc")]
    if not heads:
        return []
    h = heads[0][1]
    own = CLASS_OF["flier"]
    classes = h.get("classes") or []
    nc = h.get("n_class") or {}
    shares = [i for i, x in heads if x.get("shares_night")]
    md = ["## G with the standing test's own class (KA7, method section 126): `rank` against the set part's aircraft\n",
          f"Controls: `{Path(h.get('controls') or '').name}`: " + ", ".join(f"{c} {nc.get(c)} usable clips" for c in classes)
          + f" on {h.get('nights')} nights; strata cut at {h.get('edges')}. {len(shares)} of {len(heads)} objects share a night "
          "with the class. For those the p-value counted is the held-out one, with that night's clips left out of the class "
          "and its strata cut again (cross-validation by night): `rank`'s own answer there holds a clip against a class with "
          "itself in it. Where the class has none of an object's nights the two are the same, and are counted below.\n",
          f"| who | clips | the known object single, no defect | with power | unlike the {own} at 0.05 | at 0.10 | at or under 0.50 | "
          f"objects unlike on a clip at 0.05 |", "|---|---|---|---|---|---|---|---|"]
    whos = [(g, by_group[g]) for g in groups] + [(f"all {PLURAL[k]}", by_kind[k]) for k in ("flier", "drifter") if by_kind[k]]
    for who, mem in whos:
        cl = [(i, c) for i in mem for c in ((got[i].get("gc") or {}).get("clips") or [])]
        if not cl:
            continue
        st = [class_state(c) for _, c in cl]
        sing = [c for (_, c), s in zip(cl, st) if s in ("power", "no power")]
        pw = [(i, c) for (i, c), s in zip(cl, st) if s == "power"]
        ps = [_p(c["held"], own) for _, c in pw]
        ps = [p for p in ps if p is not None]
        le = {a: sum(p <= a for p in ps) for a in CLASS_LEVELS}
        objs_hit = sum(any(class_state(c) == "power" and (_p(c["held"], own) or 1) <= G_AT for c in got[i]["gc"]["clips"])
                       for i in mem if got[i].get("gc"))
        n_obj = sum(bool(got[i].get("gc")) for i in mem)
        md.append(f"| {who} | {len(cl)} | {len(sing)} | {len(pw)} | {rate_said(le[0.05], len(ps))} | {rate_said(le[0.10], len(ps))} | "
                  f"{rate_said(le[0.50], len(ps))} | {objs_hit} of {n_obj} |")
        add("G class", who, "clips", len(cl), len(cl))
        add("G class", who, "single, no defect", len(sing), len(cl))
        add("G class", who, "with power", len(pw), len(sing))
        for a in CLASS_LEVELS:
            add("G class", who, f"unlike the {own} at {a:.2f}", le[a], len(ps))
        add("G class", who, f"objects unlike on a clip at {G_AT:.2f}", objs_hit, n_obj)
    md.append("")
    key = []
    for kind in ("flier", "drifter"):
        cl = [(i, c) for i in by_kind[kind] for c in ((got[i].get("gc") or {}).get("clips") or [])]
        sing = [(i, c) for i, c in cl if class_state(c) in ("power", "no power")]
        if not sing:
            continue
        why = {name: 0 for name, _ in NO_POWER_WHY}
        drove = {}
        nights = {}
        for i, c in sing:
            x = ((c.get("held") or {}).get("ps") or {}).get(own) or {}
            for name, test in NO_POWER_WHY:
                why[name] += bool(test(x.get("why") or ""))
            if x.get("p") is not None:
                nights.setdefault(objs[i].get("session", ""), []).append(x["p"] <= G_AT)
                if x["p"] <= G_AT:
                    drove[x.get("axis")] = drove.get(x.get("axis"), 0) + 1
        k = sum(sum(v) for v in nights.values())
        n = sum(len(v) for v in nights.values())
        b = boot_groups(list(nights.values()))
        key.append(f"- {PLURAL[kind]}: {n} of {len(sing)} clips of a single object with no defect have power against the {own}; "
                   f"no power for " + (", ".join(f"{a} {v}" for a, v in why.items() if v) or "no reason")
                   + f". Unlike the {own} at {G_AT:.2f}: {rate_said(k, n)}" + (f", {100 * b[0]:.0f}-{100 * b[1]:.0f} % over nights"
                                                                                 if b else "")
                   + ("; the measure that set it apart: " + ", ".join(f"{a} {v}" for a, v in sorted(drove.items(), key=lambda kv: -kv[1]))
                      if drove else "")
                   + (" (the class's own false alarm: about 5 % if it is valid)" if kind == "flier" else
                      " (the class telling a cloud from an aircraft)"))
        for a, v in why.items():
            add("G class no power", PLURAL[kind], a, v, len(sing))
        for a, v in drove.items():
            add("G class drove", PLURAL[kind], str(a), v, k)
    same = [(c.get("object") or {}, c.get("held") or {}) for i, x in heads if not x.get("shares_night") for c in x.get("clips") or []
            if class_state(c) == "power"]
    agree = sum(_p(o, own) == _p(r, own) for o, r in same)
    if same:
        key.append(f"- where the class holds none of the object's nights, `rank`'s own answer and the held-out reading agree on "
                   f"{agree} of {len(same)} clips (they must: the class is then the same)")
    add("G class", "objects of nights not in the class", "rank's answer = the held-out reading", agree, len(same))
    others = [o for _, x in heads for c in x.get("clips") or [] for o in c.get("others") or []]
    op = [o for o in others if (o.get("held") or {}).get("p_max") is not None]
    ou = sum(_p(o["held"], own) is not None and _p(o["held"], own) <= G_AT for o in op)
    key.append(f"- other batch objects in the clips (what they are is not known): {len(others)}, {len(op)} with power against the "
               f"{own}, {ou} of them unlike it at {G_AT:.2f}")
    add("G class", "others", "with power", len(op), len(others))
    add("G class", "others", f"unlike the {own} at {G_AT:.2f}", ou, len(op))
    md += key + [""]
    return md


def write_score(K, run, ids, part):
    md, rows = score(K, run, ids)
    out = Path(run) / f"scorecard_{part}.md"
    out.write_text(md)
    with open(out.with_suffix(".tsv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["measure", "who", "what", "k", "n", "value"], delimiter="\t")
        w.writeheader()
        w.writerows(rows)
    print(md)
    print(f"written: {out} and {out.with_suffix('.tsv')}")


def check(K, run, ids, steps=frozenset(STEPS.split(",")), cls=None):
    """Whether every step of `steps` left its files, object by object: no outcome is read. The class step's file
    (known_class.json) is asked for only where a class table is given (`cls`)."""
    cfg, objs, clips = K
    missing = []
    for i in ids:
        b = Path(run) / "obj" / i
        want = [b / "drift" / "drift.json"] if "drift" in steps else []
        if "one" in steps and objs[i]["kind"] in ("flier", "drifter"):
            want.append(b / "one" / "drift.json")
        if clips.get(i) and steps & {"batch", "rank"}:
            want.append(b / "g" / "known.json")
        if clips.get(i) and "class" in steps and cls:
            want.append(b / "g" / "known_class.json")
        for c in clips.get(i, []):
            if "flicker" in steps:
                want.append(b / "flicker" / stem(c) / "flicker.rc")
            if "run" in steps and num(c.get("fov_deg")) is not None:
                want += [b / "run" / stem(c) / "run.rc", b / "run" / stem(c) / "size.json"]
        gone = [str(p.relative_to(Path(run))) for p in want if not p.exists()]
        print(f"{i}: {len(want) - len(gone)} of {len(want)} files" + (f"; missing {', '.join(gone)}" if gone else ""))
        missing += gone
    return missing


def compare(K, run_a, run_b, ids):
    """Object by object, what differs between two runs: verdicts, tests, beats, speeds and sizes."""
    cfg, objs, clips = K
    moved = 0
    for i in ids:
        a, b = read_object(run_a, i, clips), read_object(run_b, i, clips)
        diffs = []
        if a["verdict"] != b["verdict"]:
            diffs.append(f"verdict {a['verdict']} -> {b['verdict']}")
        for t in ("T1", "T2", "T3", "T4"):
            if a["tests"][t] != b["tests"][t]:
                diffs.append(f"{t} {a['tests'][t]} -> {b['tests'][t]}")
        if a["one"] != b["one"]:
            diffs.append(f"one camera {a['one']} -> {b['one']}")
        for ca, cb in zip(a["clips"], b["clips"]):
            if ca["beats"] != cb["beats"]:
                diffs.append(f"{ca['clip']} beat {ca['beats']} -> {cb['beats']}")
            for k in ("speed", "size"):
                x, y = ca[k], cb[k]
                if (x is None) != (y is None) or (x is not None and abs(x - y) > 1e-9 * max(1.0, abs(x))):
                    diffs.append(f"{ca['clip']} {k} {x} -> {y}")
        ga = {c["clip"]: c for c in ((a.get("g") or {}).get("clips") or [])}
        gb = {c["clip"]: c for c in ((b.get("g") or {}).get("clips") or [])}
        for clip in sorted(set(ga) & set(gb)):
            x, y = ga[clip], gb[clip]
            if g_state(x) != g_state(y):
                diffs.append(f"{clip} rank {g_state(x)} -> {g_state(y)}")
            ox, oy = x.get("object") or {}, y.get("object") or {}
            for k in ("defect", "nearest", "classes_with_power"):
                if ox.get(k) != oy.get(k):
                    diffs.append(f"{clip} rank {k} {ox.get(k)} -> {oy.get(k)}")
            px, py_ = num(ox.get("p_max")), num(oy.get("p_max"))
            if (px is None) != (py_ is None) or (px is not None and abs(px - py_) > 1e-12):
                diffs.append(f"{clip} rank p {px} -> {py_}")
            if len(x.get("others") or []) != len(y.get("others") or []):
                diffs.append(f"{clip} batch objects {x.get('batch_objects')} -> {y.get('batch_objects')}")
        if set(ga) != set(gb) and ga and gb:
            diffs.append(f"rank run on {len(ga)} -> {len(gb)} clips")
        ca = {c["clip"]: c for c in ((a.get("gc") or {}).get("clips") or [])}
        cb = {c["clip"]: c for c in ((b.get("gc") or {}).get("clips") or [])}
        for clip in sorted(set(ca) & set(cb)):
            x, y = ca[clip], cb[clip]
            if class_state(x) != class_state(y):
                diffs.append(f"{clip} class {class_state(x)} -> {class_state(y)}")
            px, py_ = num((x.get("held") or {}).get("p_max")), num((y.get("held") or {}).get("p_max"))
            if (px is None) != (py_ is None) or (px is not None and abs(px - py_) > 1e-12):
                diffs.append(f"{clip} class p {px} -> {py_}")
        for k in ("height_m", "speed_m_s"):
            x, y = num(a["path"].get(k)), num(b["path"].get(k))
            if (x is None) != (y is None) or (x is not None and abs(x - y) > 1e-9 * max(1.0, abs(x))):
                diffs.append(f"path {k} {x} -> {y}")
        if diffs:
            moved += 1
            print(f"{i} ({objs[i]['group']}): " + "; ".join(diffs))
    print(f"{moved} of {len(ids)} objects differ")
    return moved


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kit", help="the private folder of inputs (kit.json, objects.tsv, clips.tsv, rays/)")
    ap.add_argument("run", nargs="?", help="the run's folder (outside the repository)")
    ap.add_argument("--part", default="set", choices=["set", "score", "all"])
    ap.add_argument("--only", nargs="+", help="these objects only")
    ap.add_argument(f"--{UNSEAL}", action="store_true", help="read the score part: at a release, once")
    ap.add_argument("--run", dest="do_run", action="store_true", help="run the package on the part's objects")
    ap.add_argument("--score", action="store_true", help="write the scorecard")
    ap.add_argument("--check", action="store_true", help="say whether every step left its files (no outcomes)")
    ap.add_argument("--compare", nargs=2, metavar=("RUN_A", "RUN_B"))
    ap.add_argument("--steps", default=STEPS, help=f"which steps --run takes ({STEPS})")
    ap.add_argument("--controls", default=str(Path(os.environ.get("MCDONALD_DATA", "")) / "controls" / "rank_controls.tsv"),
                    help="the controls' table `rank` is given (G; default the data folder's controls/rank_controls.tsv)")
    ap.add_argument("--class", dest="cls", metavar="TABLE",
                    help="KA7: the standing test's own class (a private controls table made by --make-class); the step "
                         "`class` holds G's records against it")
    ap.add_argument("--make-class", metavar="TABLE", help="KA7: write the set part's matched aircraft (and clouds, as checks) "
                                                          "from RUN's G files as a controls table; the set part only")
    ap.add_argument("--src", default=str(REPO / "src"), help="the code under test: a src folder, or none (the interpreter's own)")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--cpus", type=int, default=int(os.environ.get("SLURM_CPUS_PER_TASK", "4")), help="CPUs a step may use")
    ap.add_argument("--parallel", type=int, default=1, help="objects at once in this process")
    ap.add_argument("--task", type=int, default=int(os.environ.get("SLURM_ARRAY_TASK_ID", "0")))
    ap.add_argument("--of", type=int, default=int(os.environ.get("SLURM_ARRAY_TASK_COUNT", "1")))
    ap.add_argument("--work", default=os.environ.get("TMPDIR") or tempfile.gettempdir(), help="where each step's frames go (removed after)")
    ap.add_argument("--again", action="store_true", help="run a step again even where its output is there")
    args = ap.parse_args(argv)
    args.steps = set(args.steps.split(","))
    K = kit(args.kit)
    cfg, objs, clips = K
    if args.compare:
        ids = chosen(objs, args.part, args.only)
        guard(objs, ids, getattr(args, UNSEAL))
        return 1 if compare(K, *args.compare, ids) < 0 else 0
    if not args.run:
        ap.error("RUN is needed")
    args.run = str(Path(args.run).resolve())           # each step runs in a folder of its own
    ids = chosen(objs, args.part, args.only)
    if args.make_class:
        if args.part != "set" or any(objs[i]["part"] != "set" for i in args.only or [] if i in objs):
            ap.error("--make-class reads the set part only (--part set): the score part is the class's test")
        make_class(K, args.run, ids, args.make_class)
        return 0
    if args.do_run:
        guard(objs, ids, getattr(args, UNSEAL), one_ok=True)
        if args.steps & {"rank"} and not Path(args.controls).is_file():
            ap.error(f"--controls {args.controls}: no such file (G needs the controls' table `rank` is held against)")
        if args.cls and not Path(args.cls).is_file():
            ap.error(f"--class {args.cls}: no such file")
        run_all(args, K, ids)
    if args.check:
        guard(objs, ids, getattr(args, UNSEAL), one_ok=True)
        return 1 if check(K, args.run, ids, args.steps, args.cls) else 0
    if args.score:
        guard(objs, ids, getattr(args, UNSEAL))
        write_score(K, args.run, ids, args.part if not args.only else "only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
