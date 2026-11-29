"""The count the report's rotor sentence quotes (`report.ROTOR_RECORD`, `report.Case.rotor_said`; IDEAS N26; method
section 130), from the labelled infrared set's measurements.

    python3 tools/controls/rotor_count.py                 # the reference-data folder's table of record
    python3 tools/controls/rotor_count.py --runs RUNS     # a run of tools/controls/run_set.py (the set measured again)

Among the set's helicopter and bird tracks whose beat would have named a bird (the stage rule's call "bird", as
`summarise.call` reads it), how many carry a rotor's look (flicker's item 14: `beat.object.rotor.marked` not empty -- the
beat reaches a background aperture beside the object in step, or the light that beats sits off its middle). The table of
record is `controls/svanstrom_tracks.csv` for the calls (judged again with the code of each release, `summarise.py
--rejudge`) and `controls/set/<clip>_<object>/stage.json.gz` for the marks: the rotor's look is read on the frames (the
fold's offset needs the pictures), so the saved curves cannot give it again, and its record is the measurement's. With
`--runs` both come from that run's stage.json.gz. Prints each class's count, the tracks marked, and the line for
`report.ROTOR_RECORD`; `--json` gives them to a program (test_controls). Pure Python over small files: seconds."""
import argparse
import csv
import gzip
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))
sys.path.insert(0, str(HERE.parent.parent / "tests"))
sys.path.insert(0, str(HERE))

CLASSES = {"HELICOPTER": "helicopters", "BIRD": "birds"}


def _gz(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def marks(rec):
    """The rotor's marks of a measurement's object (`flicker`'s item 14): a list, empty where none; None where the
    record has no reading of it."""
    rot = ((((rec or {}).get("fields") or {}).get("beat") or {}).get("object") or {}).get("rotor")
    return None if rot is None else list(rot.get("marked") or [])


def count(folder, table=None):
    """{"helicopters": dict(marked, of, tracks), "birds": ...} over `folder`'s <clip>_<object>/stage.json.gz. With
    `table` (svanstrom_tracks.csv) the calls are the table's; else each record's own (`summarise.call`)."""
    from summarise import call
    folder = Path(folder)
    rows = None
    if table:
        with open(table, newline="", encoding="utf-8") as f:
            rows = [(r["clip"], r["object"], r["cls"], r["stage_call"]) for r in csv.DictReader(f)]
    else:
        rows = []
        for d in sorted(p for p in folder.iterdir() if p.is_dir() and (p / "stage.json.gz").exists()):
            clip, _, obj = d.name.rpartition("_")
            cls = clip.split("_")[1] if clip.count("_") >= 2 else ""
            rows.append((clip, obj, cls, call(_gz(d / "stage.json.gz"))["call"]))
    out = {name: dict(marked=0, of=0, tracks=[]) for name in CLASSES.values()}
    for clip, obj, cls, c in rows:
        name = CLASSES.get(cls)
        if not name or c != "bird":
            continue
        m = marks(_gz(folder / f"{clip}_{obj}" / "stage.json.gz"))
        out[name]["of"] += 1
        if m:
            out[name]["marked"] += 1
            out[name]["tracks"].append(f"{clip} {obj}: {', '.join(m)}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--runs", help="a run_set.py folder: its own calls and marks (default: the table of record)")
    ap.add_argument("--json", action="store_true", help="print the counts as JSON")
    a = ap.parse_args(argv)
    if a.runs:
        got = count(a.runs)
    else:
        import reference_data
        root = reference_data.root() / "controls"
        got = count(root / "set", root / "svanstrom_tracks.csv")
    if a.json:
        print(json.dumps(got, indent=1))
        return 0
    for name, c in got.items():
        print(f"{name}: {c['marked']} of {c['of']} whose beat would have named a bird carry a rotor's look")
        for t in c["tracks"]:
            print(f"    {t}")
    h, b = got["helicopters"], got["birds"]
    print(f'ROTOR_RECORD = dict(helicopters=({h["marked"]}, {h["of"]}), birds=({b["marked"]}, {b["of"]}), counted="...")')
    return 0


if __name__ == "__main__":
    sys.exit(main())
