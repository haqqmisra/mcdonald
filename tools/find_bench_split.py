"""Split the labelled infrared and visible clips of Svanström et al. (2021) into a part Find is developed on and a
part it is scored on once, at a release.

Find was not tuned on these clips up to 0.5.8: they were first run through it, as released, for an intercomparison
with two other detectors (2026-11-17/18), whose totals by class were read but no rule was set on them. From 0.6 on Find
is to be improved against them, so a third of them is put aside first, before any change is tried, as the held-out
third of PURSUE was (tools/sweep/holdout.tsv).

The clips were cut from longer recordings, so neighbouring clip numbers of one class are often the same flight. Clips
go to a part in blocks of BLOCK neighbours, never one by one, so that a flight is not split between the two parts.
Within each set and class the blocks are shuffled with a fixed seed and the first third (rounded) is held out.

    python3 tools/find_bench_split.py            # writes tools/find_bench_split.tsv from the data folder's indexes
    python3 tools/find_bench_split.py --check    # says whether the file on disk is what the seed gives

The held-out part is scored only at a release, once, and its numbers are not used to choose between versions of a
change. The infrared and visible clips were filmed at the same sites with two cameras side by side, so the two sets'
parts are not independent of each other; each is held out within its own set.
"""
import argparse
import csv
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))
from reference_data import root as data_root  # noqa: E402

SEED = 20261118
BLOCK = 4
SHARE = 1 / 3
OUT = os.path.join(HERE, "find_bench_split.tsv")
SETS = (("infrared", "svanstrom2021/tracks/index.tsv"), ("visible", "svanstrom2021/tracks_visible/index.tsv"))


def clips(index):
    """Each clip once, with its class and the distance bins of its labelled objects."""
    seen = {}
    with open(index) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            c = seen.setdefault(row["clip"], {"cls": row["cls"], "distance": set(), "objects": 0})
            c["distance"].add(row["distance"])
            c["objects"] += 1
    return seen


def split(root):
    rows = []
    for name, rel in SETS:
        by_cls = {}
        for clip, c in clips(os.path.join(root, rel)).items():
            by_cls.setdefault(c["cls"], []).append((int(re.search(r"(\d+)$", clip).group(1)), clip, c))
        for cls in sorted(by_cls):
            members = sorted(by_cls[cls])
            blocks = [members[i:i + BLOCK] for i in range(0, len(members), BLOCK)]
            order = list(range(len(blocks)))
            random.Random(f"{SEED}-{name}-{cls}").shuffle(order)
            held = set(order[:round(len(blocks) * SHARE)])
            for b, block in enumerate(blocks):
                for _, clip, c in block:
                    rows.append({"set": name, "clip": clip, "cls": cls, "distance": ",".join(sorted(c["distance"])),
                                 "objects": c["objects"], "block": b, "part": "holdout" if b in held else "dev"})
    return rows


def write(rows, path):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare the file on disk with what the seed gives")
    args = ap.parse_args()
    rows = split(data_root())
    if args.check:
        with open(OUT) as f:
            disk = list(csv.DictReader(f, delimiter="\t"))
        same = [{k: str(v) for k, v in r.items()} for r in rows] == disk
        print("the split on disk is the seed's" if same else "the split on disk DIFFERS from the seed's")
        sys.exit(0 if same else 1)
    write(rows, OUT)
    for name, _ in SETS:
        part = [r for r in rows if r["set"] == name]
        for p in ("dev", "holdout"):
            sel = [r for r in part if r["part"] == p]
            by = {}
            for r in sel:
                by[r["cls"]] = by.get(r["cls"], 0) + r["objects"]
            print(f"{name:9s} {p:8s} {len(sel):4d} clips {sum(r['objects'] for r in sel):4d} objects  "
                  + "  ".join(f"{k.lower()} {v}" for k, v in sorted(by.items())))


if __name__ == "__main__":
    main()
