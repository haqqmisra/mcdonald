#!/usr/bin/env python3
"""One route in for footage of known objects: a table of truth, a part sealed before anyone looks, a blind run through
`mcdonald run`, and a scorecard (ROADMAP 0.6, item 2; docs/method.md section 123). AARO's resolved cases are its first
set (`tools/known_sets/aaro.tsv`; method section 46), and tools/aaro_blind.py is a thin caller of this.

    python3 tools/known_set.py check TABLE [--videos]       # the table's form; with --videos each video against its sha256
    python3 tools/known_set.py seal TABLE --by WHO [--seed N] [--share 1/3] [--note TEXT]
    python3 tools/known_set.py press TABLE CLIP [CLIP ...] --out DIR [--marked] [--held]
    python3 tools/known_set.py press TABLE --all --out DIR --slurm [--cpus 1 --mem 4G --time 1:00:00]
    python3 tools/known_set.py judge TABLE [--blind DIR] [--write]
    python3 tools/known_set.py score TABLE [--blind DIR] [--part open|held|all] [--read-held-once] [--json] [--out DIR]

The steps, in this order (method section 123 says why each is where it is):

1. **The table of truth** (`check`), written before any run: one row a clip of a known object -- a known object seen in
   two videos (AARO's Atmospheric Wakes, two sensors) is two rows of one object. Columns (tab-separated; empty where not
   known):

       set object clip video sha256 n0 n1 count truth confidence answer source use group
       range_m range_err_m range_source size_m size_err_m size_source speed_m_s speed_err_m_s speed_source marks inputs

   `object` is what is scored; `clip` names the run (`<clip>_<run>.mcdonald`); `video` is a path under the data folder
   ($MCDONALD_DATA, tests/reference_data.py) and `sha256` that file's; `n0`/`n1` the segment opened (both empty: the whole
   video); `count` the number of objects the description gives (the one press then takes that many of Find's rows);
   `truth` what the object is (its class, which the rule reads), `answer` the source's answer in brief and `source` where
   it is said; `use` is `known` (scored) or `weak` (reported beside, never scored); `group` joins rows that must fall in
   one part when the set is sealed (clips of one recording); the known range (m), size (m, across) and speed (m/s, across
   the line of sight) each with its error and source; `marks` the object's place where a second run is needed (`N=X,Y`
   frames, space-separated), used only where the first run followed something else; `inputs` the `run` options the
   description gives (`--fov 2.5`; only the known quantities of `stages.KNOWN`). The header block (`# key: value` lines)
   fixes the set's **scoring rule** before any run:

       # set: NAME                       every row's set
       # rule: LABEL | CLASSES | IF THE TRUTH IS ONE | IF NOT     one line a label; `*` for every class or every other label
       # order: OUTCOME; OUTCOME; ...    which outcome a run takes when its objects differ (the first that is among them)
       # skip: STAGE,STAGE               the stages every run skips (`run --skip`)
       # tolerance: range 0.2, speed 0.2, size x1.5    within 20 % (or a factor of 1.5) of the truth, plus its error
       # names: KEY=NAME ...             the scorecard's keys, where the set's record predates the route (AARO's)
       # about: TEXT                     the scorecard's first line
       # blind: PATH                     where the case files are, under the data folder (default: --blind)

2. **`seal`** puts a part aside before anyone looks (a fixed seed; the table's `group`s, or each object alone, as blocks
   never split; within each class of truth the blocks shuffled and a share held, as tools/find_bench_split.py does), and
   writes `<table>.seal.json`: the table's sha256, the seed, the draw, the date. Nothing is pressed or scored before the
   seal, nor after the table has changed. The held part is pressed only with `--held` and scored only with
   `--read-held-once`, which records the reading in the seal file and refuses a second one.
3. **`press`** is the blind run of one clip, the protocol of method section 46: the window's one press from the command
   line (Find over the segment, the rows its rule takes made object folders with nobody choosing, `run --each`), or with
   `--marked` a second run from the table's marks; every command to the run folder's commands.txt before it runs; the
   folder packed as one shared case file. `--slurm` submits an array, a clip a task (tools/known_set.sbatch).
4. **`judge`**: which object each run followed, on the described object or beside it, judged from Find's strips with
   the truth unread, one row an object folder in `<table stem>_followed.tsv` (clip, run, object, on_object yes/no,
   why). `judge` lists the object folders still to judge; nothing is scored until each is judged.
5. **`score`** reads the case files back (`Case.load`: nothing measured), takes each conclusion's label and each number
   the report gives, and scores them against the table by its rule: a scorecard as JSON and Markdown.

Scoring measures nothing; `press` measures, so on a shared machine run it through the job scheduler.
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import random
import re
import shlex
import subprocess
import sys
import tempfile
import time
import zipfile
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE.parent / "tests"))

import reference_data  # noqa: E402

COLUMNS = ("set", "object", "clip", "video", "sha256", "n0", "n1", "count", "truth", "confidence", "answer", "source", "use",
           "group", "range_m", "range_err_m", "range_source", "size_m", "size_err_m", "size_source", "speed_m_s",
           "speed_err_m_s", "speed_source", "marks", "inputs")
NEEDED = ("set", "object", "clip", "video", "sha256", "truth", "source", "use")
USES = ("known", "weak")
OUTCOMES = ("agree, informative", "agree, consistent", "disagree", "no power", "Find failed")
FAILED = "Find failed"
RUNS = ("first", "marked")                 # the one press; a second run from the table's marks (method section 46)
QUANTITIES = ("range", "size", "speed")    # the numbers a table may know: range_m, size_m, speed_m_s
NUMBER_OUTCOMES = ("within", "outside", "no number", "given")
HEAD_KEYS = ("set", "rule", "order", "skip", "tolerance", "names", "about", "blind")
NAME_KEYS = ("objects", "object", "truth", "answer")
SHARE = Fraction(1, 3)                     # the part held by default: a third, as the held-out third of PURSUE
LEVEL = 0.95


class Refused(SystemExit):
    """The route refuses: a table that is not whole, a part that is sealed, a reading made already."""


# ---- the table of truth ----------------------------------------------------------------------------------------------
def sha256(path, chunk=8 * 2 ** 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def _rule(text):
    """`LABEL | CLASSES | IF ONE | IF NOT` -> (label, classes or '*', outcome if the truth is one, outcome if not)."""
    parts = [p.strip() for p in text.split("|")]
    if len(parts) != 4 or not parts[0]:
        raise Refused(f"a rule is LABEL | CLASSES | OUTCOME IF THE TRUTH IS ONE OF THEM | OUTCOME IF NOT, not {text!r}")
    label, classes, yes, no = parts
    for o in (yes, no):
        if o not in OUTCOMES[:4]:
            raise Refused(f"rule {label!r}: {o!r} is not one of {'; '.join(OUTCOMES[:4])}")
    return label, ("*" if classes == "*" else frozenset(c.strip().lower() for c in classes.split(",") if c.strip())), yes, no


def _tolerance(text):
    """`range 0.2, speed 0.2, size x1.5` -> {quantity: ('rel', 0.2) | ('factor', 1.5)}."""
    out = {}
    for part in filter(None, (p.strip() for p in text.split(","))):
        q, _, v = part.partition(" ")
        v = v.strip()
        if q not in QUANTITIES or not v:
            raise Refused(f"a tolerance is QUANTITY VALUE ({', '.join(QUANTITIES)}; 0.2 for 20 %, x1.5 for a factor), not {part!r}")
        out[q] = ("factor", float(v[1:])) if v.startswith("x") else ("rel", float(v))
    return out


def read_table(path):
    """The table of truth: a dict with its path and sha256, its header (`head`), the rule (`rules`, `order`), `skip`,
    `tolerance`, `names`, its rows in order (each with its 0-based `index`) and `objects` ({object: [rows]}, in the
    table's order). Refuses a table that is not whole: a missing column, a row without its video's sha256, its truth or
    its source, a set without a rule, an object whose rows disagree on what it is."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    head, rules = {}, []
    lines = text.splitlines()
    body = [ln for ln in lines if ln.strip() and not ln.startswith("#")]
    for ln in lines:
        if not ln.startswith("#"):
            continue
        m = re.match(r"#\s*([a-z]+):\s*(.*)$", ln)
        if not m or m[1] not in HEAD_KEYS:
            continue                                          # a line of documentation
        if m[1] == "rule":
            rules.append(_rule(m[2]))
        elif m[1] in head:
            raise Refused(f"{path.name}: '{m[1]}' is given twice in the header")
        else:
            head[m[1]] = m[2].strip()
    if not body:
        raise Refused(f"{path.name}: no column header and no rows")
    cols = body[0].split("\t")
    missing = [c for c in COLUMNS if c not in cols]
    if missing:
        raise Refused(f"{path.name}: the columns {', '.join(missing)} are missing (the table's columns: {' '.join(COLUMNS)})")
    if "set" not in head:
        raise Refused(f"{path.name}: no '# set:' line in the header")
    if not rules:
        raise Refused(f"{path.name}: no scoring rule ('# rule:' lines): a set's rule is fixed in its table before any run")
    if not any(r[0] == "*" for r in rules):
        raise Refused(f"{path.name}: the rule says nothing of the labels it does not name: end it with '# rule: * | * | no power | no power'")
    if "order" not in head:
        raise Refused(f"{path.name}: no '# order:' line: which outcome a run takes when its objects' outcomes differ")
    order = [o.strip() for o in head["order"].split(";") if o.strip()]
    if sorted(order) != sorted(OUTCOMES[:4]):
        raise Refused(f"{path.name}: the order must name each of {'; '.join(OUTCOMES[:4])} once, not {head['order']!r}")
    names = {k: k for k in NAME_KEYS}
    for pair in head.get("names", "").split():
        k, _, v = pair.partition("=")
        if k not in NAME_KEYS or not v:
            raise Refused(f"{path.name}: a name is KEY=NAME with KEY one of {', '.join(NAME_KEYS)}, not {pair!r}")
        names[k] = v
    rows, clips = [], set()
    for i, ln in enumerate(body[1:]):
        cells = ln.split("\t")
        if len(cells) > len(cols):
            raise Refused(f"{path.name}, row {i + 1}: {len(cells)} cells for {len(cols)} columns")
        r = dict(zip(cols, [c.strip() for c in cells] + [""] * (len(cols) - len(cells))))
        r["index"] = i
        where = f"{path.name}, row {i + 1} ({r.get('clip') or '?'})"
        for c in NEEDED:
            if not r[c]:
                raise Refused(f"{where}: no {c}" + (" (the video's sha256 is how a run knows it read the table's video)" if c == "sha256" else ""))
        if not re.fullmatch(r"[0-9a-f]{64}", r["sha256"]):
            raise Refused(f"{where}: {r['sha256']!r} is not a sha256 (64 hexadecimal digits)")
        if r["set"] != head["set"]:
            raise Refused(f"{where}: set {r['set']!r}, the header's {head['set']!r}")
        if r["use"] not in USES:
            raise Refused(f"{where}: use {r['use']!r} is not one of {', '.join(USES)}")
        if r["clip"] in clips or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", r["clip"]):
            raise Refused(f"{where}: the clip's name is used twice, or is not letters, digits and . _ -")
        clips.add(r["clip"])
        if bool(r["n0"]) != bool(r["n1"]):
            raise Refused(f"{where}: a segment needs both n0 and n1 (both empty: the whole video)")
        try:
            seg = (int(r["n0"]), int(r["n1"])) if r["n0"] else None
            count = int(r["count"]) if r["count"] else None
            known = {q: float(r[_col(q)]) if r[_col(q)] else None for q in QUANTITIES}
            errs = {q: float(r[_col(q, "err")]) if r[_col(q, "err")] else 0.0 for q in QUANTITIES}
        except ValueError as ex:
            raise Refused(f"{where}: {ex}")
        if seg and not 1 <= seg[0] <= seg[1]:
            raise Refused(f"{where}: the segment {seg} is not first <= last, from frame 1")
        if count is not None and count < 1:
            raise Refused(f"{where}: a count is 1 or more")
        for q in QUANTITIES:
            if known[q] is not None and not r[f"{q}_source"]:
                raise Refused(f"{where}: a known {q} needs its source")
        r.update(segment=seg, n_objects=count, known=known, errors=errs, mark_set=marks_of(r["marks"], where),
                 run_inputs=inputs_of(r["inputs"], where))
        rows.append(r)
    objects = {}
    for r in rows:
        objects.setdefault(r["object"], []).append(r)
    for o, rs in objects.items():
        for c in ("truth", "confidence", "answer", "use", "group"):
            if len({x[c] for x in rs}) > 1:
                raise Refused(f"{path.name}: object {o!r}: its rows give different {c}s")
    tolerance = _tolerance(head.get("tolerance", ""))
    for r in rows:
        for q in QUANTITIES:
            if r["known"][q] is not None and q not in tolerance:
                raise Refused(f"{path.name}, {r['clip']}: a known {q} and no tolerance for it ('# tolerance:')")
    return dict(path=path, sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(), head=head, rules=rules, order=order,
                skip=head.get("skip") or None, tolerance=tolerance, names=names, rows=rows, objects=objects)


def _col(q, what=""):
    """A known quantity's column: range_m, size_m, speed_m_s; with what='err' its error's."""
    unit = "m_s" if q == "speed" else "m"
    return f"{q}_err_{unit}" if what == "err" else f"{q}_{unit}"


def marks_of(text, where=""):
    """The table's marks, `N=X,Y N=X,Y`, as `mark --set` values (`object@N=X,Y`)."""
    out = []
    for tok in text.split():
        if not re.fullmatch(r"\d+=-?[\d.]+,-?[\d.]+", tok):
            raise Refused(f"{where}: a mark is FRAME=X,Y, not {tok!r}")
        out.append(f"object@{tok}")
    return out


def inputs_of(text, where=""):
    """The `run` options a row gives (`--fov 2.5 --range 9000`): the known quantities of `stages.KNOWN` only."""
    words = shlex.split(text)
    if not words:
        return []
    from mcdonald.stages import KNOWN
    flags = {k.flag for k in KNOWN}
    for w in words[::2]:
        if w not in flags:
            raise Refused(f"{where}: {w!r} is not one of the known quantities `run` takes ({', '.join(sorted(flags))})")
    if len(words) % 2:
        raise Refused(f"{where}: each input is a flag and its value, not {text!r}")
    return words


def video_of(row):
    return reference_data.root() / row["video"]


# ---- the rule --------------------------------------------------------------------------------------------------------
def outcome(label, truth, rules):
    """One object's label against the truth, by the table's rule: the first rule that names the label (or `*`), its
    outcome where the truth is one of its classes (or `*`), else its other."""
    t = (truth or "").strip().lower()
    for lab, classes, yes, no in rules:
        if lab == "*" or lab == label:
            return yes if (classes == "*" or t in classes) else no
    raise Refused(f"no rule for {label!r}")                    # read_table asks for a `*` rule, so never here


def run_outcome(objects, truth, rules, order):
    """A run's outcome from its objects, [(label, on_object)]: only those on the described object count; with none, Find
    failed (for a first run) or the marks did (for a second). Otherwise the first outcome of `order` among them."""
    on = [outcome(label, truth, rules) for label, on_object in objects if on_object]
    if not on:
        return FAILED
    return next(v for v in order if v in on)


def within(got, truth, err, tol):
    """Is a number the report gives within the tolerance of the truth, widened by the truth's own error?"""
    kind, v = tol
    if kind == "factor":
        return truth / v - err <= got <= truth * v + err
    return abs(got - truth) <= v * abs(truth) + err


def number_outcome(q, got, row, tolerance):
    """within, outside, no number, or given (the row's inputs gave it to `run`), for quantity q of one report."""
    truth = row["known"][q]
    if q == "range" and "--range" in row["run_inputs"]:
        return "given"
    if got is None:
        return "no number"
    return "within" if within(got, truth, row["errors"][q], tolerance[q]) else "outside"


# ---- statistics ------------------------------------------------------------------------------------------------------
def clopper_pearson(k, n, level=LEVEL):
    """The exact two-sided interval for k successes in n (Clopper and Pearson 1934), by bisection on the binomial tail."""
    a = (1 - level) / 2
    tail_ge = lambda p: sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(k, n + 1))     # P(X >= k)
    tail_le = lambda p: sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(0, k + 1))     # P(X <= k)

    def solve(f, rising):
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2
            if (f(mid) < a) == rising:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
    lower = 0.0 if k == 0 else solve(tail_ge, True)
    upper = 1.0 if k == n else solve(tail_le, False)
    return lower, upper


def summarize(scored, first=()):
    """The scorecard's numbers over the known answers, each with its exact 95 % interval: the outcomes as they are (no
    power and Find failed beside agree and disagree, never folded into either: Shinkins et al. 2013); coverage, the
    share the report answered (agreed or disagreed); accuracy on the answered ones; and agreement over all, informative
    and consistent apart."""
    n = len(scored)
    tally = {v: sum(x == v for x in scored) for v in OUTCOMES}
    agree = tally["agree, informative"] + tally["agree, consistent"]
    answered = agree + tally["disagree"]
    ci = lambda k, m: list(clopper_pearson(k, m)) if m else None
    return dict(known=n, tally=tally, first={v: sum(x == v for x in first) for v in OUTCOMES},
                answered=answered, coverage=ci(answered, n), agree=agree, accuracy=ci(agree, answered),
                informative=tally["agree, informative"], informative_interval=ci(tally["agree, informative"], n),
                interval=ci(agree, n))


# ---- the seal --------------------------------------------------------------------------------------------------------
def seal_path(table):
    p = Path(table["path"] if isinstance(table, dict) else table)
    return p.with_name(p.stem + ".seal.json")


def _share(text):
    s = Fraction(str(text)).limit_denominator(1000)
    if not 0 <= s < 1:
        raise Refused(f"the share held is at least 0 and under 1, not {text}")
    return s


def draw(table, seed, share=SHARE):
    """The blocks (a `group`, or an object alone) and which are held: within each class of truth the blocks are shuffled
    with the seed and the first share of them (rounded) held, as tools/find_bench_split.py holds the Find benchmark's
    third. Returns [{block, truth, objects, part}] in the table's order. The same table and seed give the same draw."""
    blocks = {}
    for o, rs in table["objects"].items():
        key = rs[0]["group"] or o
        b = blocks.setdefault(key, dict(block=key, truth=rs[0]["truth"].strip().lower(), objects=[]))
        b["objects"].append(o)
    by = {}
    for b in blocks.values():
        by.setdefault(b["truth"], []).append(b)
    for cls in sorted(by):
        members = by[cls]
        order = list(range(len(members)))
        random.Random(f"{seed}-{table['head']['set']}-{cls}").shuffle(order)
        held = set(order[:round(len(members) * float(share))])
        for i, b in enumerate(members):
            b["part"] = "held" if i in held else "open"
    return list(blocks.values())


def seal(table, by, seed=None, share=SHARE, note="", when=None):
    """Write the table's seal file: refused where one is there already (a set is sealed once, before anyone looks)."""
    p = seal_path(table)
    if p.exists():
        raise Refused(f"{p.name} is there already: a set is sealed once, before anyone looks at it")
    when = when or datetime.date.today().isoformat()
    seed = int(seed if seed is not None else when.replace("-", ""))
    share = _share(share)
    blocks = draw(table, seed, share)
    s = dict(format="known-set-seal/1", set=table["head"]["set"], table=table["path"].name, table_sha256=table["sha256"],
             seed=seed, share=str(share), sealed=when, by=by, note=note, blocks=blocks,
             held=[o for b in blocks if b["part"] == "held" for o in b["objects"]],
             open=[o for b in blocks if b["part"] == "open" for o in b["objects"]], reading=None)
    _write_json(p, s)
    return s


def _write_json(p, d):
    tmp = p.with_name(p.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(d, indent=1) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def read_seal(table):
    """The table's seal, refused where there is none or the table has changed since it was sealed."""
    p = seal_path(table)
    if not p.exists():
        raise Refused(f"{table['path'].name} is not sealed: `known_set.py seal` puts its part aside before anything is run")
    s = json.loads(p.read_text(encoding="utf-8"))
    if s.get("table_sha256") != table["sha256"]:
        raise Refused(f"{table['path'].name} has changed since it was sealed on {s.get('sealed')} (its sha256 is not the "
                      f"seal's): a table is fixed before any run. Put a new set in as a new table")
    return s


def part_of(seal_, obj):
    return "held" if obj in set(seal_.get("held") or ()) else "open"


def guard(seal_, objects, held_ok, what):
    """Refuse an object of the held part without its flag."""
    held = [o for o in objects if part_of(seal_, o) == "held"]
    if held and not held_ok:
        flag = "--read-held-once" if what == "score" else "--held"
        raise Refused(f"{len(held)} object(s) of the held part ({', '.join(held[:3])}{', ...' if len(held) > 3 else ''}): "
                      f"it is {'pressed' if what == 'press' else 'scored'} once, for its one reading at a release ({flag})")


def record_reading(table, seal_, part, card_text, by=""):
    """Record the held part's one reading in the seal file; refused where it has been read already."""
    if seal_.get("reading"):
        r = seal_["reading"]
        raise Refused(f"the held part of {table['path'].name} was read on {r.get('when')} ({r.get('part')}): it is read once")
    seal_["reading"] = dict(when=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), part=part,
                            by=by, scorecard_sha256=hashlib.sha256(card_text.encode("utf-8")).hexdigest())
    _write_json(seal_path(table), seal_)
    return seal_["reading"]


# ---- the blind run ---------------------------------------------------------------------------------------------------
def _call(cmd, log, out_json=None):
    """Run one command, written to `log` (with the time, and after it its exit and how long it took) before it runs."""
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"# {time.strftime('%H:%M:%S')}\n{' '.join(shlex.quote(str(c)) for c in cmd)}\n")
    t = time.time()
    p = subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, text=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"# exit {p.returncode} after {time.time() - t:.0f} s\n")
    if out_json:
        Path(out_json).write_text(p.stdout, encoding="utf-8")
    return p


def press(video, folder, segment=None, objects=None, skip=None, inputs=()):
    """The protocol's first run: the window's one press (`auto_qt.AutoRun`) from the command line. Find over the segment;
    the rows the one press takes (`propose.one_press_rows`: the N likeliest where a count is given, else row 1 whatever its
    strength and every other row that is not weak), each an object folder by `mark --no-window --set` at the row's own
    seeds, recorded as an agent's with the row and the rule as the reason; then `run --each`. Returns the rows taken."""
    d = Path(folder)
    d.mkdir(parents=True, exist_ok=True)
    log, mc = d / "commands.txt", [sys.executable, "-m", "mcdonald.cli"]
    seg = ["--n0", segment[0], "--n1", segment[1]] if segment else []
    p = _call(mc + ["look", video, "--propose", *seg, "--out", d / "find", "--json"], log, d / "look.json")
    try:
        props = json.loads(p.stdout)["results"]["proposals"]
    except (ValueError, KeyError):
        props = []
    if not props:
        return []
    from mcdonald import propose
    rows = propose.one_press_rows(props, objects)             # the window's own rule: one function for both
    for j, i in enumerate(rows, 1):
        q = props[i]
        sets = [x for s in re.findall(r"--set (object@\d+=[-\d.]+,[-\d.]+)", q["to_accept"]) for x in ("--set", s)]
        _call(mc + ["mark", video, "--no-window", *seg, *sets, "--why",
                    f"row {i + 1} of {len(props)} of look --propose ({q['strength']}, {q['says']}), taken by the one press's "
                    "rule (auto_qt.AutoRun._found) with nobody looking", "--out", d / f"object-{j}", "--json"],
              log, d / f"mark-{j}.json")
    _call(mc + ["run", video, "--each", d, *seg] + (["--objects", objects] if objects else []) + (["--skip", skip] if skip else [])
          + list(inputs) + ["--json"], log, d / "run.json")
    return [r + 1 for r in rows]


def marked(video, folder, marks, segment=None, skip=None, inputs=(), why="the table's marks"):
    """The protocol's second run, where the first followed something other than the described object: one object folder
    from the table's marks (`mark --no-window --set`, recorded with where the marks came from), then `run --each` the
    same way. Returns 1, or 0 where the table gives no marks."""
    if not marks:
        return 0
    d = Path(folder)
    d.mkdir(parents=True, exist_ok=True)
    log, mc = d / "commands.txt", [sys.executable, "-m", "mcdonald.cli"]
    seg = ["--n0", segment[0], "--n1", segment[1]] if segment else []
    sets = [x for s in marks for x in ("--set", s)]
    _call(mc + ["mark", video, "--no-window", *seg, *sets, "--why", why, "--out", d / "object-1", "--json"], log, d / "mark-1.json")
    _call(mc + ["run", video, "--each", d, *seg] + (["--skip", skip] if skip else []) + list(inputs) + ["--json"],
          log, d / "run.json")
    return 1


def pack(video, folder, out, segment=None, note=""):
    """The run folder as one shared case file (`mcdonald share make`), the command logged with the rest."""
    mc = [sys.executable, "-m", "mcdonald.cli"]
    seg = ["--n0", segment[0], "--n1", segment[1]] if segment else []
    return _call(mc + ["share", "make", video, "--case", folder, *seg, "--by", "known_set", "--agent", "--note", note,
                       "--out", out], Path(folder) / "commands.txt")


NOTE = ("Run blind by tools/known_set.py press (docs/method.md sections 46 and 123): set {set}, clip {clip}, the {run} run. "
        "{how} Its inputs are the video and the facts its table gives as inputs; nothing of the truth. commands.txt has "
        "every command as it ran. Nobody confirmed a track sheet, so every report is provisional.")
HOW = {"first": "The window's one press from the command line: Find over the segment, the rows its rule takes, then run --each.",
       "marked": "A second run from the table's marks, where the first followed something else, then run --each."}


def press_clip(table, row, out, run="first", held_ok=False, folder=None, pack_it=True, say=print):
    """One clip's blind run, through the route's checks: the table sealed and unchanged, the clip not of the held part
    unless `held_ok`, the video the one the table names (its sha256). The run goes to `folder` (default OUT/<clip>/<run>)
    and, with `pack_it`, into OUT/<clip>_<run>.mcdonald. Returns the rows of Find's list taken (or [1] for marks)."""
    s = read_seal(table)
    guard(s, [row["object"]], held_ok, "press")
    video = video_of(row)
    if not video.exists():
        raise Refused(f"{video} is not here")
    got = sha256(video)
    if got != row["sha256"]:
        raise Refused(f"{video.name}: its sha256 is {got}, the table's {row['sha256']}: not the table's video")
    folder = Path(folder) if folder else Path(out) / row["clip"] / run
    if run == "first":
        rows = press(video, folder, row["segment"], row["n_objects"], table["skip"], row["run_inputs"])
    else:
        if not row["mark_set"]:
            raise Refused(f"{row['clip']}: the table gives no marks for a second run")
        rows = [1] if marked(video, folder, row["mark_set"], row["segment"], table["skip"], row["run_inputs"],
                             why=f"the object's place as the table of truth gives it ({table['path'].name}, clip {row['clip']}), "
                                 "for the second run of the protocol (the first followed something else)") else []
    if pack_it and rows:
        case = Path(out) / f"{row['clip']}_{run}.mcdonald"
        pack(video, folder, case, row["segment"], NOTE.format(set=table["head"]["set"], clip=row["clip"], run=run, how=HOW[run]))
        say(f"{row['clip']}: the {run} run is in {folder}, its case file {case}")
    return rows


def submit(table, rows, out, run, held_ok, cpus=1, mem="4G", hours="1:00:00", nice=1000, throttle=6, constraint=None):
    """`press --slurm`: one array task a clip (tools/known_set.sbatch), each a row of the table by its index. One CPU:
    the press keeps about one busy (AARO's five, 2026-11-28: 73-109 % of a CPU when given four), and on PR-007 and the
    Atmospheric Wakes' first sensor one CPU gave the same case files as four."""
    out = Path(out).resolve()
    (out / "logs").mkdir(parents=True, exist_ok=True)
    cmd = ["sbatch", "-n", "1", "-c", str(cpus), f"--mem={mem}", f"--time={hours}", f"--nice={nice}",
           f"--array={','.join(str(r['index']) for r in rows)}%{throttle}", "-o", str(out / "logs" / "%x_%A_%a.out")]
    cmd += [f"--constraint={constraint}"] if constraint else []
    cmd += [str(HERE / "known_set.sbatch"), str(Path(table["path"]).resolve()), str(out)]
    cmd += (["--marked"] if run == "marked" else []) + (["--held"] if held_ok else [])
    print(" ".join(shlex.quote(c) for c in cmd))
    return subprocess.run(cmd, cwd=HERE.parent).returncode


# ---- reading the case files back -------------------------------------------------------------------------------------
def read_case(path, numbers=False):
    """{object-N: dict(label, head, checklist[, numbers])} of one case file, read back with nothing measured, and the
    length of Find's list where the file holds `look.json` (else None)."""
    from mcdonald.report import Case
    out, listed = {}, None
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as td:
        names = z.namelist()
        look = next((n for n in names if n.endswith("/look.json") and n.count("/") == 1), None)
        if look:
            try:
                listed = len(json.loads(z.read(look))["results"]["proposals"])
            except (ValueError, KeyError, TypeError):
                listed = None
        for name in sorted(n for n in names if n.endswith("_case.json")):
            m = re.search(r"(object-\d+)/[^/]+_case\.json$", name)
            key = m[1] if m else "object-1"
            f = Path(td) / key / Path(name).name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(z.read(name))
            c = Case.load(f)
            label, head = c.conclusion()
            out[key] = dict(label=label, head=head, checklist={r["key"]: r["answer"] for r in c.checklist()})
            if numbers:
                out[key]["numbers"] = numbers_of(c)
    return out, listed


def labels_in(path):
    """{object-N: (label, headline, checklist answers)} of one case file (tools/aaro_blind.py's form)."""
    return {k: (v["label"], v["head"], v["checklist"]) for k, v in read_case(path)[0].items()}


def numbers_of(c):
    """The numbers one report gives that a table may know: its range where it worked one out (`Case.ranged`; a range
    given is the table's input), its speed across the line of sight (kinematics' omega R, or the speed from a reference
    of known size) and its size across (the image extent times R over k, never from the tracker's default spot)."""
    from mcdonald import report
    kf = (c.stages.get("kinematics") or {}).get("fields") or {}
    sf = (c.stages.get("scale") or {}).get("fields") or {}
    R, how, _ = c.ranged()
    speed = next((kf[k] for k in ("lower_bound_m_per_s", "scale_bar_m_per_s") if kf.get(k) is not None), None)
    p, ext = c.extent()
    k = sf.get("k_px_per_rad")
    size = p * R / k if (p and k and R and ext != report.SPOT_DEFAULT) else None
    return dict(range=R, size=size, speed=speed)


def read_judged(path):
    """{(clip, run, object-N): (on_object, why)} from a judgement file; refused where a row is not judged yes or no."""
    out = {}
    path = Path(path)
    if not path.exists():
        return out
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    cols = lines[0].split("\t") if lines else []
    if lines and cols[:5] != ["clip", "run", "object", "on_object", "why"]:
        raise Refused(f"{path.name}: the columns are clip, run, object, on_object, why")
    for ln in lines[1:]:
        clip, run, obj, on, why = (ln.split("\t") + [""] * 5)[:5]
        if on not in ("yes", "no"):
            raise Refused(f"{path.name}: {clip} {run} {obj} is not judged (on_object yes or no): judge every object before scoring")
        out[(clip, run, obj)] = (on == "yes", why)
    return out


def judged_path(table):
    p = Path(table["path"])
    return p.with_name(p.stem + "_followed.tsv")


def blind_of(table, blind=None):
    return Path(blind) if blind else reference_data.root() / table["head"].get("blind", "")


def _n(key):
    return int(key.rsplit("-", 1)[1])


def scorecard(table, blind, judged=None, part="open"):
    """Every object of the part, each run's object folders with their labels read from its case files and the judgement
    of which followed the described object, the outcomes by the table's rule, and the numbers where the table knows them.
    Returns (rows, summary, card): rows for the Markdown and the checks (keyed by the table's `names`), the summary, and
    the scorecard as its JSON (the set's record, for AARO tests/golden/aaro_blind.json to the byte)."""
    N, rules, order = table["names"], table["rules"], table["order"]
    judged = read_judged(judged if judged else judged_path(table))
    s = read_seal(table)
    rows, cases, numbers = [], [], {q: {v: 0 for v in NUMBER_OUTCOMES} for q in QUANTITIES}
    any_known = any(r["known"][q] is not None for r in table["rows"] for q in QUANTITIES)
    for obj, clips in table["objects"].items():
        if part != "all" and part_of(s, obj) != part:
            continue
        first, truth = clips[0], clips[0]["truth"]
        knows = [q for q in QUANTITIES if any(r["known"][q] is not None for r in clips)]
        runs, card_runs, listed = {}, {}, []
        for run in RUNS:
            paths = {r["clip"]: Path(blind) / f"{r['clip']}_{run}.mcdonald" for r in clips}
            if run != "first" and not any(p.exists() or any(k[:2] == (c, run) for k in judged) for c, p in paths.items()):
                continue
            objs, got, found, files = [], {}, True, {}
            for r in clips:
                file, path = paths[r["clip"]].name, paths[r["clip"]]
                found = found and path.exists()
                here, n_listed = read_case(path, numbers=bool(knows)) if path.exists() else ({}, None)
                if run == "first":
                    listed.append((len(here), n_listed, r["n_objects"]))
                keys = sorted({k for k in here} | {k[2] for k in judged if k[:2] == (r["clip"], run)}, key=_n)
                for k in keys:
                    if (r["clip"], run, k) not in judged:
                        raise Refused(f"{r['clip']} {run} {k} is not judged: `known_set.py judge` lists what is still to judge")
                    on, why = judged[(r["clip"], run, k)]
                    h = here.get(k) or dict(label=None, head=None, checklist={})
                    got[f"{file}:{k}"] = (h["label"], h["head"], h["checklist"])
                    objs.append((f"{file}:{k}", h["label"], on))
                    entry = dict(label=h["label"], on_object=on, why=why)
                    if knows:
                        entry["numbers"] = {}
                        for q in knows:
                            if r["known"][q] is None:
                                continue
                            v = (h.get("numbers") or {}).get(q)
                            o = number_outcome(q, v, r, table["tolerance"])
                            entry["numbers"][q] = dict(got=v, truth=r["known"][q], outcome=o)
                    files.setdefault(file, {})[k] = entry
                files.setdefault(file, {})
            verdict = run_outcome([(lab, on) for _, lab, on in objs], truth, rules, order)
            runs[run] = dict(found=found, objects=objs, got=got, verdict=verdict)
            card_runs[run] = dict(files=files, verdict=verdict)
        use = first["use"]
        scored_run = "marked" if "marked" in runs else "first"
        rows.append({N["object"]: obj, N["truth"]: truth, "confidence": first["confidence"], "use": use, "runs": runs,
                     "scored": runs[scored_run]["verdict"] if use == "known" else None})
        cases.append({N["object"]: obj, N["truth"]: truth, "confidence": first["confidence"], "use": use,
                      N["answer"]: first["answer"], "rows": rows_said(listed), "runs": card_runs})
        if use == "known" and knows:
            for entry in card_runs[scored_run]["files"].values():
                for e in entry.values():
                    if e["on_object"]:
                        for q, x in (e.get("numbers") or {}).items():
                            numbers[q][x["outcome"]] += 1
    known = [r for r in rows if r["use"] == "known"]
    summary = summarize([r["scored"] for r in known], [r["runs"]["first"]["verdict"] for r in known])
    if any_known:
        for q, t in numbers.items():
            m = t["within"] + t["outside"]
            t["interval"] = list(clopper_pearson(t["within"], m)) if m else None
        summary["numbers"] = {q: t for q, t in numbers.items() if any(t[v] for v in NUMBER_OUTCOMES)}
    card = {"about": table["head"].get("about", ""), N["objects"]: cases, "summary": summary}
    return rows, summary, card


def rows_said(listed):
    """Find's rows the first run took, file by file: '1 of 8 (count 1)'."""
    out = []
    for taken, n, count in listed:
        out.append(f"{taken} of {n if n is not None else '?'}" + (f" (count {count})" if count else ""))
    return "; ".join(out) if out else "not run"


def card_json(card):
    return json.dumps(card, indent=1) + "\n"


def markdown(rows, summary, table=None, heads=("object", "the truth"), names=None):
    """The scorecard as a Markdown table and a paragraph of its numbers."""
    N = names or (table["names"] if table else {k: k for k in NAME_KEYS})
    out = [f"| {heads[0]} | {heads[1]} | first run (the one press) | marked run | scored |", "|---|---|---|---|---|"]
    for r in rows:
        cells = []
        for run in RUNS:
            x = r["runs"].get(run)
            if x is None:
                cells.append("--")
                continue
            n, off = len(x["objects"]), sum(not on for _, _, on in x["objects"])
            labs = ", ".join(sorted({str(lab) for _, lab, _ in x["objects"]}))
            cells.append(f"{x['verdict']}: {n} object{'s' if n != 1 else ''}"
                         + (f" ({off} not the description's object)" if off else "") + f", {labs}")
        out.append(f"| {r[N['object']]} | {r[N['truth']]} ({r['confidence']}) | {cells[0]} | {cells[1]} | "
                   f"{r['scored'] or 'weak: not scored'} |")
    pc = lambda iv: f"{100 * iv[0]:.0f}-{100 * iv[1]:.0f} %" if iv else "--"
    n, t = summary["known"], summary["tally"]
    out.append("")
    out.append(f"Over the {n} known answers (exact 95 % intervals): " + ", ".join(f"{v} {k}" for v, k in t.items()) + ". "
               f"Coverage, the share the report answered: {summary['answered']} of {n} ({pc(summary['coverage'])}). "
               + (f"Accuracy on those: {summary['agree']} of {summary['answered']} ({pc(summary['accuracy'])}). "
                  if summary["answered"] else "Accuracy on those: none answered. ")
               + f"Agreement over all: {summary['agree']} of {n} ({pc(summary['interval'])}), of which informative "
               f"{summary['informative']} of {n} ({pc(summary['informative_interval'])}). The one press alone: "
               + ", ".join(f"{v} {k}" for v, k in summary["first"].items()) + ".")
    for q, x in (summary.get("numbers") or {}).items():
        m = x["within"] + x["outside"]
        out.append(f"\nThe {q}, on the reports of the described object: within the tolerance {x['within']} of {m}"
                   + (f" ({pc(x['interval'])})" if m else "") + f"; no number {x['no number']}; given {x['given']}.")
    return "\n".join(out)


def to_judge(table, blind, judged=None):
    """The object folders of the case files in `blind` that the judgement file does not hold yet: (clip, run, object-N,
    the row of Find's list it came from). Nothing of the truth or of the report's label is read."""
    done = read_judged(judged if judged else judged_path(table))
    out = []
    for r in table["rows"]:
        for run in RUNS:
            p = Path(blind) / f"{r['clip']}_{run}.mcdonald"
            if not p.exists():
                continue
            with zipfile.ZipFile(p) as z:
                names = z.namelist()
                keys = sorted({m[1] for n in names for m in [re.search(r"/(object-\d+)/[^/]+_case\.json$", n)] if m}, key=_n)
                for k in keys:
                    if (r["clip"], run, k) in done:
                        continue
                    row = ""
                    mk = next((n for n in names if n.endswith(f"/mark-{_n(k)}.json")), None)
                    if mk:
                        try:
                            why = json.loads(z.read(mk))["inputs"]["why"]
                            row = (re.match(r"row \d+ of \d+", why) or [""])[0]
                        except (ValueError, KeyError, TypeError):
                            pass
                    out.append((r["clip"], run, k, row))
    return out


# ---- the command line ------------------------------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(prog="known_set.py", description=(
        "One route in for videos of known objects (docs/method.md section 123). A table says what each object is, a "
        "part of the set is put aside before anyone looks, each video is run blind through mcdonald run, and a "
        "scorecard reads the reports back."))
    sub = ap.add_subparsers(dest="what", required=True)
    ck = sub.add_parser("check", help="check that a table is whole: its columns, its rule, and its seal if it has one")
    ck.add_argument("table", type=Path)
    ck.add_argument("--videos", action="store_true", help="also check each video against its sha256")
    se = sub.add_parser("seal", help="set a part of the set aside before anyone looks, and fix the table")
    se.add_argument("table", type=Path)
    se.add_argument("--by", required=True, help="who sealed it")
    se.add_argument("--seed", type=int, help="the seed of the draw (default: today's date, as 20261128)")
    se.add_argument("--share", default=str(SHARE), help="the share held, as 1/3 or 0.25 (default 1/3; 0 holds nothing)")
    se.add_argument("--note", default="", help="why the set is sealed so, in a sentence")
    pr = sub.add_parser("press", help="run videos blind: Find, the rows its rule takes, then run (or a second run from marks)")
    pr.add_argument("table", type=Path)
    pr.add_argument("clips", nargs="*", help="the videos to run, each by its name in the table's clip column")
    pr.add_argument("--all", action="store_true", help="every video of the set's open part")
    pr.add_argument("--index", type=int, help="the video in the table's row INDEX, counted from 0 (an array task's)")
    pr.add_argument("--out", type=Path, required=True, help="the folder for the runs and their case files")
    pr.add_argument("--marked", action="store_true", help="the second run, from the table's marks")
    pr.add_argument("--held", action="store_true", help="run videos of the held part too: only for their one reading")
    pr.add_argument("--slurm", action="store_true", help="submit the runs as a Slurm array, one video a task")
    pr.add_argument("--cpus", type=int, default=1, help="CPUs a task (default 1, as many as a run keeps busy)")
    pr.add_argument("--mem", default="4G", help="memory a task (default 4G)")
    pr.add_argument("--time", default="1:00:00", help="time a task (default 1:00:00)")
    pr.add_argument("--constraint", help="a node feature the tasks need, such as avx2")
    ju = sub.add_parser("judge", help="list the objects still to judge: on the described object or not")
    ju.add_argument("table", type=Path)
    ju.add_argument("--blind", type=Path, help="the folder of case files (default: the table's blind folder)")
    ju.add_argument("--write", action="store_true", help="add them to the judgement file, to be filled in")
    sc = sub.add_parser("score", help="score the case files against the table, reading them back with nothing measured")
    sc.add_argument("table", type=Path)
    sc.add_argument("--blind", type=Path, help="the folder of case files (default: the table's blind folder)")
    sc.add_argument("--judged", type=Path, help="the judgement file (default: <table>_followed.tsv beside the table)")
    sc.add_argument("--part", choices=("open", "held", "all"), default="open", help="which part to score (default open)")
    sc.add_argument("--read-held-once", action="store_true", help="score the held part: once, and the reading is recorded")
    sc.add_argument("--by", default="", help="who reads the held part")
    sc.add_argument("--json", action="store_true", help="print the scorecard as JSON")
    sc.add_argument("--out", type=Path, help="also write scorecard.json and scorecard.md into this folder")
    a = ap.parse_args(argv)
    try:
        return _main(a)
    except Refused as ex:
        print(f"refused: {ex.code}" if isinstance(ex.code, str) else ex, file=sys.stderr)
        return 2


def _main(a):
    T = read_table(a.table)
    if a.what == "check":
        print(f"{T['path'].name}: set {T['head']['set']}, {len(T['rows'])} clips of {len(T['objects'])} objects "
              f"({sum(rs[0]['use'] == 'known' for rs in T['objects'].values())} known, the rest weak); "
              f"{len(T['rules'])} rules; table sha256 {T['sha256'][:12]}")
        p = seal_path(T)
        if p.exists():
            s = read_seal(T)
            print(f"sealed on {s['sealed']} by {s['by']}: {len(s['held'])} held, {len(s['open'])} open"
                  + (f"; the held part read on {s['reading']['when']}" if s.get("reading") else ""))
        else:
            print("not sealed yet")
        bad = 0
        if a.videos:
            for r in T["rows"]:
                v = video_of(r)
                ok = v.exists() and sha256(v) == r["sha256"]
                bad += not ok
                print(f"  {'ok' if ok else 'ANOTHER FILE' if v.exists() else 'MISSING'}  {r['clip']}  {r['video']}")
        return 1 if bad else 0
    if a.what == "seal":
        s = seal(T, a.by, a.seed, a.share, a.note)
        print(f"sealed {T['path'].name} (seed {s['seed']}, share {s['share']}): {len(s['held'])} held, {len(s['open'])} open "
              f"-> {seal_path(T)}")
        return 0
    if a.what == "press":
        s = read_seal(T)
        by_clip = {r["clip"]: r for r in T["rows"]}
        if a.index is not None:
            rows = [T["rows"][a.index]]
        elif a.all:
            rows = [r for r in T["rows"] if a.held or part_of(s, r["object"]) == "open"]
        else:
            missing = [c for c in a.clips if c not in by_clip]
            if missing or not a.clips:
                raise Refused(f"name clips of the table ({', '.join(missing)} are not in it)" if missing else "name the clips, or --all")
            rows = [by_clip[c] for c in a.clips]
        guard(s, [r["object"] for r in rows], a.held, "press")
        run = "marked" if a.marked else "first"
        if a.slurm:
            return submit(T, rows, a.out, run, a.held, a.cpus, a.mem, a.time, constraint=a.constraint)
        for r in rows:
            got = press_clip(T, r, a.out, run, a.held)
            if not got:
                print(f"{r['clip']}: Find found nothing" if run == "first" else f"{r['clip']}: no marks")
        return 0
    blind = blind_of(T, a.blind)
    if a.what == "judge":
        left = to_judge(T, blind)
        p = judged_path(T)
        lines = [f"{c}\t{run}\t{k}\t\t{row + ': ' if row else ''}" for c, run, k, row in left]
        if a.write:
            new = not p.exists()
            with open(p, "a", encoding="utf-8") as f:
                f.write(("clip\trun\tobject\ton_object\twhy\n" if new else "") + "".join(ln + "\n" for ln in lines))
            print(f"{len(lines)} object folders added to {p}: fill in on_object (yes or no) and why, from Find's strips")
        else:
            print("\n".join(lines) if lines else "every object folder is judged")
        return 0
    s = read_seal(T)
    if a.part == "held" and not s["held"]:
        print(f"{T['path'].name}: its seal holds nothing back ({s['note'] or 'share ' + s['share']}), so there is no held part to score")
        return 0
    reading = a.part != "open" and bool(s["held"])
    if reading:
        guard(s, s["held"], a.read_held_once, "score")
        if s.get("reading"):
            raise Refused(f"the held part of {T['path'].name} was read on {s['reading']['when']}: it is read once")
    rows, summary, card = scorecard(T, blind, a.judged, a.part)
    text = card_json(card)
    if reading:
        r = record_reading(T, s, a.part, text, a.by)
        print(f"the held part's one reading, recorded in {seal_path(T).name} ({r['when']})", file=sys.stderr)
    md = markdown(rows, summary, T)
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "scorecard.json").write_text(text, encoding="utf-8")
        (a.out / "scorecard.md").write_text(md + "\n", encoding="utf-8")
    print(text, end="") if a.json else print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
