"""MIN_VIDEOS from a stated rule, not by judgement (`mcdonald.cells.MIN_VIDEOS`; docs/method.md section 141).

    python3 tools/cells/calibrate.py ROWS.tsv [ROWS.tsv ...] --out min_videos.tsv

The report gives each share with "the two numbers in brackets bound it at 95 % confidence" (`table.interval`). That
interval is of two kinds. Where some of a side's objects got the answer and some did not, it is the middle 95 % of
2,000 resamples of the videos. Where none or all got it, it is the exact (Clopper-Pearson) bound at the number of
videos. The rule asks two things of a side before it is given a share, each measured on the table's own sides, at a
number of videos and at every larger one:

- **It is honest:** its interval holds the true share at least RATE (90 %) of the time, in each kind (95 % allowed to
  fall short by at most 5 points). A bootstrap of a few units can be too narrow.
- **It says something:** its interval is, on the median side, narrower than WIDTH (50 percentage points). Narrower than
  that, an interval cannot hold both 0 % and 50 %: the share tells an answer that is never given from one given half
  the time, as often as a coin falls heads. Wider, it cannot even do that.

MIN_VIDEOS is the least number of videos that meets both.

How it is measured. Each side of the table (an answer, the truth it is tested on, one side, one cell; not "all", not the
search's `found`) with at least PARENT videos, and an answer given on some of its objects and not on others, is a
parent: its share over all its videos is taken as the truth. For each number of videos V in GRID, DRAWS samples of V
videos are drawn from each parent with replacement (a video's objects together), and the interval is made from each as
`table.interval` makes it. A draw where some got the answer and some did not is "mixed"; one where none or all did is
"none or all". The coverage of a kind at V is the share of its draws, over every parent, whose interval holds the
parent's share; the width at V is the median over the parents of each parent's median width. A parent where the answer
is never or always given is left out: its draws are all of the exact kind, and the rule is set where it can fail.

Writes one row per V (videos; parents; draws of each kind; the coverage of each and in all; the share of parents whose
mixed draws hold at RATE or more; the median width) and, in its head, the rule, the inputs and the number it sets.
Aggregate numbers only."""
import argparse
import csv
import sys
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "src"))

import table as T  # noqa: E402

RATE = 0.90                      # honest: the 95 % interval holds the truth at least 90 % of the time, in each kind
WIDTH = 0.50                     # says something: the median interval narrower than 50 points (cannot hold both 0 and 50 %)
PARENT = 40                      # a parent side has at least this many videos
GRID = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 17, 20, 25, 30, 40)
DRAWS = 400                      # draws of V videos from each parent, at each V
SEED = 141


def parents(rows, least=PARENT):
    """{key: [(said, of)] a video} of every side with at least `least` videos whose answer is given on some objects and
    not on others; the key is the table's (row, answer, truth, side, cell)."""
    out = {}
    answers = defaultdict(set)
    for r in rows:
        for k, a in r["said"].items():
            if k in T.TRUTHS_OF and k not in ("label", "found"):
                answers[k].add(a)
    from mcdonald.report import BIRD
    answers["label"] = {BIRD}
    for rk in sorted(T.TRUTHS_OF):
        if rk == "found":
            continue
        for truth in T.TRUTHS_OF[rk]:
            for side, val in (("are", "1"), ("not", "0")):
                by = defaultdict(lambda: defaultdict(list))
                for r in rows:
                    if r.get(truth) == val and rk in r["said"] and "-" not in r["cell"]:
                        by[r["cell"]][r["unit"]].append(r)
                for ck, per in by.items():
                    if len(per) < least:
                        continue
                    for ans in sorted(answers[rk]):
                        units = [(sum(o["said"][rk] == ans for o in us), len(us)) for us in per.values()]
                        k = sum(u[0] for u in units)
                        if 0 < k < sum(u[1] for u in units):
                            out[(rk, ans, T.TRUTH_NAME[truth], side, ck)] = units
    return out


def coverage(units, v, draws=DRAWS, key=""):
    """For one parent (`key` its name, which seeds its draws with SEED and `v`): {"mixed": [held, draws], "edge":
    [held, draws]} over `draws` samples of `v` videos, and the median width of the intervals."""
    k = np.array([u[0] for u in units], float)
    n = np.array([u[1] for u in units], float)
    truth = k.sum() / n.sum()
    rng = np.random.default_rng([SEED, v, zlib.crc32(str(key).encode())])
    got, width = {"mixed": [0, 0], "edge": [0, 0]}, []
    for _ in range(draws):
        pick = rng.integers(0, len(units), v)
        kk, nn = k[pick].sum(), n[pick].sum()
        _, lo, hi = T.interval([units[i] for i in pick], rng)
        g = got["mixed" if 0 < kk < nn else "edge"]
        g[0] += lo - 1e-12 <= truth <= hi + 1e-12
        g[1] += 1
        width.append(hi - lo)
    return got, float(np.median(width))


def curve(par, grid=GRID, draws=DRAWS):
    """One row per V: videos, parents, mixed and edge draws, their coverages and in all, at_rate, width."""
    out = []
    for v in grid:
        res = [coverage(u, v, draws, key) for key, u in par.items()]
        m = np.array([r[0]["mixed"] for r in res], float)
        e = np.array([r[0]["edge"] for r in res], float)
        own = [h / d for h, d in m if d >= 20]
        out.append(dict(videos=v, parents=len(res), mixed_draws=int(m[:, 1].sum()), edge_draws=int(e[:, 1].sum()),
                        mixed=round(float(m[:, 0].sum() / max(m[:, 1].sum(), 1)), 4),
                        edge=round(float(e[:, 0].sum() / max(e[:, 1].sum(), 1)), 4),
                        coverage=round(float((m[:, 0].sum() + e[:, 0].sum()) / (m[:, 1].sum() + e[:, 1].sum())), 4),
                        at_rate=round(float(np.mean([c >= RATE for c in own])) if own else float("nan"), 4),
                        width=round(float(np.median([r[1] for r in res])), 4)))
    return out


def least(rows, rate=RATE, width=WIDTH):
    """The least number of videos from which on (it and every larger one in the curve) the coverage of each kind of
    interval is at least `rate` and the median width under `width`; None where even the largest falls short. With
    `width` None, the coverage alone."""
    rows = sorted(rows, key=lambda r: int(r["videos"]))
    ok = lambda s: (min(float(s["mixed"]), float(s["edge"])) >= rate and (width is None or float(s["width"]) < width))
    for i, r in enumerate(rows):
        if all(ok(s) for s in rows[i:]):
            return int(r["videos"])
    return None


def read_curve(path):
    """The curve and its number as written: (rows, number)."""
    lines = [ln for ln in open(path, encoding="utf-8")]
    head = [ln for ln in lines if ln.startswith("#")]
    rows = list(csv.DictReader((ln for ln in lines if not ln.startswith("#")), delimiter="\t"))
    n = next(int(ln.split("MIN_VIDEOS =")[1].split()[0]) for ln in head if "MIN_VIDEOS =" in ln)
    return rows, n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("rows", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--draws", type=int, default=DRAWS)
    a = ap.parse_args(argv)
    par = parents(T.read(a.rows))
    rows = curve(par, draws=a.draws)
    n, honest = least(rows), least(rows, width=None)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        f.write("# MIN_VIDEOS from a stated rule (tools/cells/calibrate.py; docs/method.md section 141): the least number of "
                f"videos from which on a side's 95 % interval holds its true share at least {RATE * 100:.0f} % of the time, where some "
                f"got the answer and some did not (mixed) and where none or all did (edge), and is narrower than "
                f"{WIDTH * 100:.0f} percentage points on the median side\n")
        f.write(f"# measured on the table's own sides: {len(par)} parents of {PARENT} videos or more, each answer given on "
                f"some objects and not on others; {a.draws} draws of each number of videos, with replacement; seed {SEED}\n")
        f.write(f"# honest from {honest} videos; MIN_VIDEOS = {n}\n")
        w = csv.DictWriter(f, ["videos", "parents", "mixed_draws", "edge_draws", "mixed", "edge", "coverage", "at_rate", "width"],
                           delimiter="\t")
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['videos']:>3} videos: mixed {r['mixed']:.3f} of {r['mixed_draws']}, none or all {r['edge']:.3f} of "
              f"{r['edge_draws']}, in all {r['coverage']:.3f}; {r['at_rate'] * 100:.0f} % of parents' mixed draws at {RATE * 100:.0f} % or "
              f"more; median width {r['width']:.3f}", file=sys.stderr)
    print(f"honest from {honest} videos; MIN_VIDEOS = {n} from {len(par)} parents -> {a.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
