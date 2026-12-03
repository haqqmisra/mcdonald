"""AARO's resolved cases run blind: the scorecard, read from the case files (ROADMAP 0.5.0; docs/method.md section 46).

    python3 tools/aaro_blind.py                      # from $MCDONALD_DATA/aaro/blind (tests/reference_data.py finds it)
    python3 tools/aaro_blind.py --blind DIR          # from another folder of .mcdonald files
    python3 tools/aaro_blind.py --markdown           # the table for the folder's README
    python3 tools/aaro_blind.py press CASE           # the protocol's first run of one case, into ./aaro-blind/CASE/first

Every video AARO has published with a stated resolution was run through `mcdonald run` with only what the video and
its public description give (the protocol is the method's section 46): first the one press, with nobody choosing the
object, and, where Find took something other than the object the description is about, a second run from marks
placed on that object. Each run is a shared case file in the folder. This reads each file's reports back
(`Case.load`, nothing measured), takes each conclusion's label, and scores it against AARO's answer by the rule fixed
before the runs (`verdict`). The scorecard of record -- AARO's class and confidence, which object each run followed,
and why it was judged on or off the description's object -- is tests/golden/aaro_blind.json; tests/test_golden.py
holds the files' labels and the verdicts to it.

Since 2026-11-28 AARO's cases are the first set through the route every set of known objects goes in by,
tools/known_set.py (method section 123), and this is a thin caller of it: the cases, their segments and counts are the
table of truth tools/known_sets/aaro.tsv, which run followed which object is tools/known_sets/aaro_followed.tsv, the rule
is the table's (the `verdict` of 2026-11-07, unchanged), and `press` is the route's own, with the same commands as
before. `known_set.py score tools/known_sets/aaro.tsv --json` prints tests/golden/aaro_blind.json to the byte.

Scoring measures nothing: the words and numbers are the case files'. `press` is the protocol's first run of one
video: the window's one press (`auto_qt.AutoRun`) from the command line, `look --propose`, the rows the one press takes
made object folders by `mark --no-window --set`, then `run --each` with the quick pass's skip. Every command goes to the
run folder's commands.txt before it runs. It measures, so on a shared machine run it through the job scheduler.
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import known_set as K  # noqa: E402

RECORD = HERE.parent / "tests" / "golden" / "aaro_blind.json"
TABLE = HERE / "known_sets" / "aaro.tsv"
QUICK = "layers,integrity"          # the quick pass: neither enters the label with no scale or distance given (the table's skip)
# The names `press` takes, as before the route: each case's own, the Atmospheric Wakes case's two sensors apart.
PRESS_NAMES = {"wakes-s1": "Atmospheric Wakes, sensor 1", "wakes-s2": "Atmospheric Wakes, sensor 2"}

# The report's labels (report.py) that decline: no class, no speed regime. A "Conclusion" or "Tentative conclusion"
# reached here names neither, since none of these runs is given a scale or a distance.
DECLINES = ("No physical conclusion", "Indeterminate, range needed", "Indeterminate, angle needed", "No conclusion",
            "No conclusion yet", "Tentative conclusion", "Conclusion")
BIRD, SUBSONIC, SUPERSONIC = "Beats like a bird", "Subsonic motion", "Supersonic motion"
BIRDS = ("bird", "birds", "migratory birds")
OUTCOMES = K.OUTCOMES
clopper_pearson, summarize, labels_in, press = K.clopper_pearson, K.summarize, K.labels_in, K.press


def table():
    return K.read_table(TABLE)


def segments(t=None):
    """[(name press takes, video under aaro/videos/, the segment or None, the description's count or None)], the table's
    rows in its order (SEGMENTS until 2026-11-28)."""
    t = t or table()
    return [(PRESS_NAMES.get(r["clip"], r["object"]), Path(r["video"]).name, r["segment"], r["n_objects"]) for r in t["rows"]]


def verdict(label, aaro_class):
    """One object's report against AARO's answer, by the rule fixed before the runs (method section 46), now the table's.

    AARO's resolutions say two things: what the object is, and that it showed no anomalous performance. The report's
    label speaks to the second, and for a bird to the first. So a bird's beat agrees with birds and disagrees with any
    other class; a speed under the speed of sound agrees with any prosaic class, and one over it disagrees; every other
    label is the report declining ("no power"), an outcome of its own. An agreement is **informative** where the label
    names AARO's class (a bird's beat on birds) and **consistent** where no prosaic answer could have failed it
    ("Subsonic motion" beside a balloon): both are counted, apart (the coordinator's scoring, 2026-11-07, from the
    diagnostic-accuracy survey; fixed before AARO's answers were read)."""
    return K.outcome(label, aaro_class, table()["rules"])


def case_verdict(objects, aaro_class):
    """A run's outcome from its objects: [(label, on_object)]. Only the objects on the description's object count; with
    none, Find failed (for a first run) or the marks did (for a second). Any disagreement is the run's; else an
    informative agreement; else a consistent one; else no power."""
    t = table()
    return K.run_outcome(objects, aaro_class, t["rules"], t["order"])


def scorecard(blind):
    """Every case of the table, each run's objects with their labels read from its case files (one a video: the
    Atmospheric Wakes case has two), the judgement of which followed the description's object, and the verdicts, through
    the route (`known_set.scorecard`). Returns (rows, summary)."""
    rows, summary, _ = K.scorecard(table(), blind)
    return rows, summary


def markdown(rows, summary):
    return K.markdown(rows, summary, table(), heads=("case", "AARO's answer"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["press"]:
        t = table()
        names = {PRESS_NAMES.get(r["clip"], r["object"]): r for r in t["rows"]}
        ap = argparse.ArgumentParser(prog="aaro_blind.py press", description=K.press.__doc__.split("\n")[0])
        ap.add_argument("case", choices=list(names))
        ap.add_argument("--out", type=Path, default=Path("aaro-blind"), help="the cases' folder (default ./aaro-blind)")
        a = ap.parse_args(argv[1:])
        folder = a.out / re.sub(r"[^a-z0-9]+", "-", a.case.lower()).strip("-") / "first"
        try:
            rows = K.press_clip(t, names[a.case], a.out, folder=folder, pack_it=False)
        except K.Refused as ex:
            sys.exit(ex.code)
        print(f"{a.case}: rows {rows} of Find's list taken; the run is in {folder}" if rows else f"{a.case}: Find found nothing")
        return 0
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--blind", type=Path, default=K.reference_data.root() / "aaro" / "blind")
    ap.add_argument("--markdown", action="store_true", help="print the README's table")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows, summary = scorecard(a.blind)
    if a.json:
        print(json.dumps(dict(rows=[{k: v for k, v in r.items()} for r in rows], summary=summary), indent=1, default=str))
    else:
        print(markdown(rows, summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
