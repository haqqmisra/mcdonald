"""Known objects through the whole of `mcdonald run`, on their own tracks, for the rates in a case's own cell.

    python3 tools/cells/run_controls.py OUT --set ir --list            # how many units (clips) the set has
    python3 tools/cells/run_controls.py OUT --set ir --task 7 --per 2  # the 15th and 16th clips (a job array's task)
    python3 tools/cells/run_controls.py OUT --set flyers               # every unit of a set, one after another

The sets (docs/method.md section 140):

- ``ir``: the labelled infrared set's 432 tracks (Svanstrom et al. 2021; the controls harness's, method section 44), a
  unit a clip (365);
- ``visible``: the same set's visible-band tracks (405 in 285 clips, `svanstrom_labels.py --visible`);
- ``flyers``: the five Galileo Project flyers on the bird paper's tracks (60 frames a second), a unit a flyer.

Each track goes through `stages.run_case` as `mcdonald run VIDEO --track TRACK --n0 FIRST --n1 LAST` puts an object through
it -- every stage, the CPU, no size given (the tracker's default spot, as a track file with no size has), the polarity
the harness read from the pixels (`--dark`), the clip's other labelled tracks avoided (`--avoid`), nobody saying the
sheet was looked at -- so that the case file holds every word the report can say of it, and the three axes of its cell
(`cells.axes`). Find is not run: the track is the label's, so nothing here touches the Find benchmark's clips' results.
Nothing is tuned per clip.

For each track, OUT/<set>/<clip>_<object>/ keeps the case file (`<tag>_case.json`, `<tag>_case.md`) and `unit.json`
(the label, its class and the seconds it took, or the error); the pictures and frame folders are removed after.
`tools/cells/table.py` reads them."""
import argparse
import csv
import json
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))
sys.path.insert(0, str(HERE.parent.parent / "tests"))

from mcdonald import forensics as vf  # noqa: E402
import reference_data  # noqa: E402

SETS = ("ir", "visible", "flyers")
KEEP = ("_case.json", "_case.md")       # what is kept of a case's folder: the rest is pictures and curves


def units(which):
    """[(unit name, [dict(clip, object, cls, distance, video, track (path), first, last, dark, avoid [paths]), ...])]."""
    if which in ("ir", "visible"):
        root = reference_data.root() / "svanstrom2021"
        index = root / ("tracks" if which == "ir" else "tracks_visible") / "index.tsv"
        with open(index, newline="", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f, delimiter="\t") if r["track"]]
        by = {}
        for r in rows:
            by.setdefault(r["clip"], []).append(dict(
                clip=r["clip"], object=r["object"], cls=r["cls"], distance=r["distance"], video=str(root / r["video"]),
                track=str(root / r["track"]), first=int(r["first"]), last=int(r["last"]), dark=r["dark"] == "1",
                avoid=[str(root / p) for p in r["avoid"].split(",") if p]))
        return list(by.items())
    if which == "flyers":
        golden = reference_data.GOLDEN
        out = []
        for r in csv.DictReader(open(golden / "galileo_clips.csv", encoding="utf-8")):
            k = int(r["flyer"])
            out.append((f"flyer{k}", [dict(clip=f"flyer{k}", object="o0", cls="BIRD", distance="", camera=r["camera"],
                                           video=str(reference_data.galileo() / r["clip"]), track=None, paper_track=str(golden / f"flyer{k}_paper_track.csv"),
                                           off=int(r["src_frame0"]), dark=False, avoid=[])]))
        return out
    raise ValueError(f"no such set: {which}")


def one(t, out, workdir):
    """One track through the whole run: its case written into `out`, the rest of the folder removed."""
    from mcdonald.stages import run_case
    out.mkdir(parents=True, exist_ok=True)
    track = t["track"]
    if track is None:                                    # a flyer: the paper's track in source frames, written in the clip's
        rows = list(csv.DictReader(open(t["paper_track"], encoding="utf-8")))
        track = str(out / "track.csv")
        with open(track, "w", encoding="utf-8") as f:
            f.write("# the bird paper's track of this flyer, its frames the clip's (tools/cells/run_controls.py)\nframe,x,y\n")
            for r in rows:
                f.write(f"{int(r['frame']) - t['off']},{r['x']},{r['y']}\n")
        got = vf.read_track(track)
        t = dict(t, first=min(got), last=max(got))
    t0 = time.time()
    rec = dict({k: v for k, v in t.items() if k not in ("avoid",)}, seconds=None, error=None)
    try:
        case, clip, files = run_case(t["video"], track=track, workdir=str(workdir), n0=t["first"], n1=t["last"],
                                     out=str(out), dark=t["dark"], avoid=",".join(t["avoid"]) or None, procs=1,
                                     say=lambda *a, **k: None)
        rec.update(label=case.conclusion()[0], tag=case.tag)
    except Exception as e:                               # a track the run cannot measure is a result too, and said
        rec.update(error=f"{type(e).__name__}: {e}", traceback=traceback.format_exc()[-3000:])
    rec["seconds"] = round(time.time() - t0, 1)
    for p in out.iterdir():                              # keep the case file; the pictures, curves and frames go
        if p.name == "unit.json" or p.name.endswith(KEEP):
            continue
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    (out / "unit.json").write_text(json.dumps(rec, indent=1, default=str), encoding="utf-8")
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", help="where each set's track folders go")
    ap.add_argument("--set", required=True, choices=SETS)
    ap.add_argument("--list", action="store_true", help="print how many units the set has, and stop")
    ap.add_argument("--task", type=int, help="this task's number (a job array's): units task*per to task*per + per - 1")
    ap.add_argument("--per", type=int, default=1, help="units a task (default 1)")
    ap.add_argument("--again", action="store_true", help="measure a track again that already has its unit.json")
    a = ap.parse_args(argv)
    us = units(a.set)
    if a.list:
        print(len(us))
        return 0
    todo = us if a.task is None else us[a.task * a.per:(a.task + 1) * a.per]
    base = Path(a.out) / a.set
    for name, ts in todo:
        work = Path(tempfile.mkdtemp(prefix=f"cells_{name}_"))
        try:
            for t in ts:
                d = base / f"{t['clip']}_{t['object']}"
                if (d / "unit.json").exists() and not a.again:
                    print(f"{d.name}: done before", flush=True)
                    continue
                rec = one(t, d, work)
                print(f"{d.name}: {rec['seconds']:.0f} s, {rec.get('error') or rec.get('label')}", flush=True)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
