"""The rates table: how often each testable answer of a report is given on known objects, cell by cell, with intervals
from resampling videos (docs/method.md sections 140-141; `mcdonald.cells`).

    python3 tools/cells/table.py ROWS.tsv [ROWS.tsv ...] --out src/mcdonald/cells_rates.tsv
    python3 tools/cells/table.py ROWS.tsv ... --out X.tsv --without-heldout     # leaving out the Find benchmark's held-out clips
    python3 tools/cells/table.py ROWS.tsv ... --counts PURSUE.tsv --out X.tsv    # also how many PURSUE objects each cell holds

ROWS are `extract.py`'s tables. For every word (a checklist row's answer, the beat row by its kind, and the label where it
names a bird), every truth it bears on (`cells.ROWS`, and `beating` for the planted objects' beat row), each side of that
truth ("are": the objects that are what the word says; "not": the objects that are not), and each cell (and "all", every
cell together), one row: the videos and objects of that side whose report has that row, how many gave that answer, the
share, and its 95 % interval from BOOT resamples of the videos (a video's objects resampled together; each row its own
seed, from SEED and the row's key, so that no row's interval moves with another's objects); where
none or all gave it, the exact (Clopper-Pearson) bound at the number of videos in place of the degenerate percentile.

Nothing is chosen here: the bins are `cells`', fixed before any rate was read, and every row of every side is written,
however few its videos (the package says "too few" under `cells.MIN_VIDEOS`, set by `calibrate.py`)."""
import argparse
import csv
import sys
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))

from mcdonald import cells  # noqa: E402

# the truths each word bears on, by the row it is in
TRUTHS_OF = dict(beat=("bird", "beating"), label=("bird", "beating"), camera=("camera_moved",), added=("added",),
                 single=("group",), flash=("flashes",), found=("planted",), **{"with": ("tied",)})
TRUTH_NAME = dict(bird="bird", beating="beating", camera_moved="camera moved", added="added", group="group", flashes="flashes",
                  tied="tied", planted="planted")
CLASS_WORDS = dict(BIRD="birds", AIRPLANE="airplanes", DRONE="drones", HELICOPTER="helicopters", air_low="airplanes",
                   air_mid="airplanes", air_high="airplanes", cloud="clouds", clouds="clouds", birds="birds",
                   **{"migratory birds": "birds", "balloon": "balloons", "foil balloon": "balloons",
                      "balloon cluster": "balloons", "sky lanterns": "sky lanterns", "aircraft": "airplanes",
                      "aircraft + sensor artefact": "airplanes", "not anomalous (wind-borne)": "wind-borne objects",
                      "drawn/beat": "lights drawn into real video with a beat", "drawn/steady": "steady lights drawn into real video",
                      "drawn/strobe": "strobes drawn into real video"})


def clopper_pearson(k, n, a=0.05):
    from scipy.stats import beta
    lo = 0.0 if k == 0 else float(beta.ppf(a / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a / 2, k + 1, n - k))
    return lo, hi


def interval(units, rng):
    """(rate, lo, hi) of [(said, of)] a unit, resampled by unit."""
    k = np.array([u[0] for u in units], float)
    n = np.array([u[1] for u in units], float)
    K, N, V = k.sum(), n.sum(), len(units)
    r = K / N
    idx = rng.integers(0, V, (cells.BOOT, V))
    got = k[idx].sum(1) / n[idx].sum(1)
    lo, hi = float(np.quantile(got, 0.025)), float(np.quantile(got, 0.975))
    if K == 0:                                    # degenerate: the exact bound at the number of videos
        lo, hi = 0.0, max(hi, clopper_pearson(0, V)[1])
    elif K == N:
        lo, hi = min(lo, clopper_pearson(V, V)[0]), 1.0
    return r, lo, hi


def row_rng(*key):
    """A row's own resampling, seeded by SEED and the row's key: one row's interval does not move when another row's
    objects are added or taken away (a generator shared by every row moved them all, 2026-12-04)."""
    return np.random.default_rng([cells.SEED, zlib.crc32("|".join(map(str, key)).encode())])


def read(paths, without_heldout=False):
    rows = []
    for p in paths:
        for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t"):
            if r.get("error") or not r.get("cell") or r.get("source") == "batch":
                continue
            if without_heldout and r.get("heldout") == "1":
                continue
            r["said"] = dict(w.split("=", 1) for w in r["words"].split(";") if w) if r["words"] else {}
            r["said"]["label"] = r["label"]          # every case has a label: the label word is "Beats like a bird" or not
            rows.append(r)
    return rows


def population(objs):
    """The classes of a side's objects in words, the commonest first: "drones, airplanes and helicopters"."""
    from collections import Counter
    word = lambda c: CLASS_WORDS.get(c) or ("clouds" if c.startswith("cloud") else "airplanes" if c.startswith("air_") else
                                            "objects drawn into real video" if c.startswith("drawn/") else c.lower())
    c = Counter(word(o["cls"]) for o in objs)
    names = [k for k, _ in c.most_common()]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def build(rows):
    """The table's rows."""
    from mcdonald.report import BIRD
    answers = defaultdict(set)                    # every answer each row key gives anywhere
    for r in rows:
        for k, a in r["said"].items():
            if k in TRUTHS_OF and k != "label":
                answers[k].add(a)
    answers["label"] = {BIRD}
    out = []
    for rk in sorted(TRUTHS_OF):
        for truth in TRUTHS_OF[rk]:
            for side, val in (("are", "1"), ("not", "0")):
                have = [r for r in rows if r.get(truth) == val and rk in r["said"]]
                if not have:
                    continue
                by_cell = defaultdict(list)
                for r in have:
                    by_cell[r["cell"]].append(r)
                    by_cell["all"].append(r)
                for ck, objs in sorted(by_cell.items()):
                    if ck != "all" and "-" in ck:
                        continue                  # a cell with a missing reading places nothing
                    per = defaultdict(list)
                    for o in objs:
                        per[o["unit"]].append(o)
                    srcs = sorted({o["source"] for o in objs})
                    for ans in sorted(answers[rk]):
                        units = [(sum(o["said"][rk] == ans for o in us), len(us)) for us in per.values()]
                        rate, lo, hi = interval(units, row_rng(rk, ans, truth, side, ck))
                        out.append(dict(row=rk, answer=ans, truth=TRUTH_NAME[truth], side=side, cell=ck,
                                        population=population(objs), sources=",".join(srcs), videos=len(per),
                                        objects=len(objs), said=sum(u[0] for u in units), rate=f"{rate:.4f}",
                                        lo=f"{lo:.4f}", hi=f"{hi:.4f}"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("rows", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--without-heldout", action="store_true", help="leave out the clips of the Find benchmark's held-out third")
    ap.add_argument("--counts", metavar="PURSUE_TSV", help="extract.py's rows of a footage batch: how many objects each cell holds")
    ap.add_argument("--note", default="", help="a line for the table's head (what made it)")
    a = ap.parse_args(argv)
    rows = read(a.rows, a.without_heldout)
    out = build(rows)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        f.write("# The rates in a case's own cell (mcdonald.cells; docs/method.md sections 140-141), made by "
                "tools/cells/table.py" + (f": {a.note}" if a.note else "") + "\n")
        f.write(f"# from {len(rows)} known objects in {len({r['unit'] for r in rows})} videos; bins: size {cells.SIZE_EDGES} px, "
                f"contrast {cells.CONTRAST_EDGES} gray levels, frame rate {cells.FPS_EDGES} a second; {cells.BOOT} resamples "
                f"of videos, seed {cells.SEED}" + ("; the Find benchmark's held-out clips left out" if a.without_heldout else "") + "\n")
        w = csv.DictWriter(f, cells.COLUMNS, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} rows from {len(rows)} objects -> {a.out}", file=sys.stderr)
    if a.counts:
        from collections import Counter
        c = Counter(r["cell"] for r in csv.DictReader(open(a.counts, encoding="utf-8"), delimiter="\t") if not r.get("error"))
        v = defaultdict(set)
        for r in csv.DictReader(open(a.counts, encoding="utf-8"), delimiter="\t"):
            if not r.get("error"):
                v[r["cell"]].add(r["unit"])
        for k in sorted(c):
            print(f"{k}\t{c[k]}\t{len(v[k])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
