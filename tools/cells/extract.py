"""Known objects' case files read back as one row an object: what the report says of each, and the three readings of its cell.

    python3 tools/cells/extract.py OUT.tsv --controls RUNS          # tools/cells/run_controls.py's folders (ir, visible, flyers)
    python3 tools/cells/extract.py OUT.tsv --aaro [BLIND_DIR]        # AARO's resolved cases, the blind run's files
    python3 tools/cells/extract.py OUT.tsv --plants BATCH_DIR ...    # planted videos through `mcdonald batch` (its plants.tsv)
    python3 tools/cells/extract.py OUT.tsv --standing SET_G --kit KIT  # the triangulated objects' SET part (private: counts only leave it)
    python3 tools/cells/extract.py OUT.tsv --batch BATCH_DIR         # a batch run of footage with no truth (PURSUE): cells only
    python3 tools/cells/extract.py OUT.tsv --complete PLANTS_TSV --label complete1   # planted objects found by the search or not

Each case is read with `report.Case.load` -- nothing is measured -- and its words are what the report as it stands says
from the case's stage fields (`cells.words_of`): the label where it names a bird, and every row of the checklist, the
beat row by its kind (table.py keeps the rows a known population can test). A case measured by an older release is so read again by today's report,
which is what a person reopening it would see. The cell is `cells.axes_of`'s.

One row an object (TSV): its source; `unit`, the video it is resampled with (a clip; for the triangulated objects the
object, whose two or three cameras' clips go together; for planted objects the planted video); clip and object; its
class (for planted objects, the PURSUE video planted in: its copies and seeds share its picture, so they go
together); `heldout` (1 where the clip is in the Find benchmark's held-out third, `tools/find_bench_split.tsv` read for
membership only, so that every rate can be given with and without those clips); the truths it bears on (`TRUTH`: 1 it is,
0 it is not, empty not known); the three readings and the cell; the label and the words ("row=answer" joined by ";").

Arithmetic over saved files: run it through the job scheduler all the same (it imports the package). The triangulated
objects' rows name objects of a private set: that table stays with the set, and only `table.py`'s counts leave it."""
import argparse
import csv
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from mcdonald import cells  # noqa: E402
from mcdonald.report import Case  # noqa: E402

TRUTH = ("bird", "camera_moved", "added", "group", "tied", "flashes", "beating", "planted")
COLUMNS = (["source", "unit", "clip", "object", "cls", "heldout"] + list(TRUTH)
           + ["size", "size_from", "contrast", "fps", "cell", "label", "words", "error"])


def split_parts():
    """{(set, clip): part} of the Find benchmark's split, read for membership only."""
    out = {}
    p = REPO / "tools" / "find_bench_split.tsv"
    if not p.exists():                       # every per-clip table marks the held-out clips: no silent empty column
        raise SystemExit(f"{p} is not there: the held-out clips cannot be marked")
    for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t"):
        out[(r["set"], r["clip"])] = r["part"]
    return out


def case_row(case, **kw):
    """One row from a loaded case and what is known of it."""
    ax = cells.axes(case)
    cell = cells.cell_of(ax)
    try:
        label = case.conclusion()[0]
        words = ";".join(f"{r}={a}" for r, a in cells.words_of(case, every=True))
        err = ""
    except Exception as e:                       # a case the report cannot read is said, not dropped
        label, words, err = "", "", f"{type(e).__name__}: {e}"
    row = dict(kw, size=ax["size"], size_from=ax["size_from"], contrast=ax["contrast"], fps=ax["fps"],
               cell=cells.key(cell), label=label, words=words, error=err)
    return row


def truths(**kw):
    return {t: kw.get(t, "") for t in TRUTH}


def from_controls(runs):
    """tools/cells/run_controls.py's folders: the labelled sets and the flyers."""
    parts = split_parts()
    sets = dict(ir="infrared", visible="visible")
    for which in ("ir", "visible", "flyers"):
        found = sorted((Path(runs) / which).glob("*/unit.json"))
        us = [json.loads(p.read_text()) for p in found]
        per_clip = {}
        for u in us:
            per_clip[u["clip"]] = per_clip.get(u["clip"], 0) + 1
        for unit, u in zip(found, us):
            base = dict(source=which, unit=f"{which}:{u['clip']}", clip=u["clip"], object=u["object"], cls=u["cls"])
            alone = per_clip[u["clip"]] == 1
            if which in sets:
                part = parts.get((sets[which], u["clip"]))
                base["heldout"] = "1" if part == "holdout" else "0" if part else ""
                # A camera on a pan-and-tilt platform that turns with its target (method section 44); a bird carries no
                # light. Alone in its clip, a labelled object is a single one, and nothing is known to move with a
                # drone, a helicopter or a bird (an airplane may draw a trail, a line that does move with it).
                t = truths(bird=int(u["cls"] == "BIRD"), camera_moved=1, added=0, group=0 if alone else "",
                           tied=0 if alone and u["cls"] != "AIRPLANE" else "", flashes=0 if u["cls"] == "BIRD" else "")
            else:                                     # a Galileo flyer: a bird, on a camera fixed to the ground
                base["heldout"] = ""
                t = truths(bird=1, camera_moved=0, added=0, flashes=0)
            js = sorted(unit.parent.glob("*_case.json"))
            if u.get("error") or not js:
                yield dict(base, **t, error=u.get("error") or "no case file")
                continue
            yield case_row(Case.load(js[0]), **base, **t)


def from_aaro(blind=None):
    """AARO's resolved cases as the blind run left them: the objects judged on the description's object, the known
    answers only (not the weak ones). A bird or not; nothing else of them is known per object."""
    sys.path.insert(0, str(REPO / "tools"))
    import known_set as K
    import reference_data
    blind = Path(blind) if blind else reference_data.root() / "aaro" / "blind"
    t = {r["clip"]: r for r in K.read_table(REPO / "tools" / "known_sets" / "aaro.tsv")["rows"]}
    on = {}
    for r in csv.DictReader((ln for ln in open(REPO / "tools" / "known_sets" / "aaro_followed.tsv", encoding="utf-8")
                             if not ln.startswith("#")), delimiter="\t"):
        on[(r["clip"], r["object"])] = r["on_object"] == "yes"
    for f in sorted(blind.glob("*_first.mcdonald")):
        clip = f.name[:-len("_first.mcdonald")]
        row = t.get(clip)
        if not row or row.get("use") != "known":
            continue
        bird = int(row["truth"].strip().lower() in ("bird", "birds", "migratory birds"))
        z = zipfile.ZipFile(f)
        for name in sorted(n for n in z.namelist() if n.endswith("_case.json") and "/object-" in n):
            obj = name.split("/")[-2]
            if not on.get((clip, obj)):
                continue
            d = json.loads(z.read(name))
            case = _from_dict(d)
            yield case_row(case, source="aaro", unit=f"aaro:{row['video']}", clip=clip, object=obj, cls=row["truth"],
                           heldout="", **truths(bird=bird, added=0))


def _from_dict(d):
    """A Case from a case file's dict (`Case.load`'s reading, from memory)."""
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix="_case.json", delete=False, encoding="utf-8") as fh:
        json.dump(d, fh)
        p = fh.name
    try:
        return Case.load(p)
    finally:
        Path(p).unlink(missing_ok=True)


def from_plants(dirs):
    """Planted videos through `mcdonald batch` (its `plants.tsv`, `plant.write_table`): each planted object the batch
    followed, read in the case of the object that followed it. A drawn light that beats at 2-25 Hz is `beating`; a steady
    one neither beats nor flashes; a strobe `flashes`; a twinkle is left out. Whether a drawn object was added to the
    picture is not asked of them: they were laid in afterwards, but drawn to look like the camera's own."""
    for d in dirs:
        d = Path(d)
        units = {}
        for r in csv.DictReader(open(d / "batch.tsv", encoding="utf-8"), delimiter="\t"):
            units.setdefault(r["file"], r.get("unit") or r.get("folder"))
        for r in csv.DictReader(open(d / "plants.tsv", encoding="utf-8"), delimiter="\t"):
            if r["followed"] != "True" or not r["measured"]:
                continue
            light, hz = r["light"], cells._num(r["hz"])
            if light == "constant":                       # a steady light: no beat, no flashes
                t = truths(beating=0, flashes=0)
            elif light in ("beat", "wander") and hz is not None and 2.0 <= hz <= 25.0:
                t = truths(beating=1)                     # whether a smooth beat is a "train of flashes" is not asked
            elif light == "strobe":                       # a strobe's short flashes, under 2 a second: a train
                t = truths(flashes=1)
            else:
                continue
            folder = units.get(r["file"])
            js = sorted((d / folder / f"object-{r['measured']}").glob("*_case.json")) if folder else []
            base = dict(source="plants", unit=f"plants:{r['video']}", clip=r["file"], object=f"{r['id']}@{r['measured']}",
                        cls=f"drawn/{dict(constant='steady', strobe='strobe').get(light, 'beat')}", heldout="", **t)
            if not js:
                yield dict(base, error="no case file")
                continue
            yield case_row(Case.load(js[0]), **base)


def from_complete(tables, label="complete"):
    """The search's misses on planted objects, from strand `complete`'s tables (`mcdonald plant --table` on a batch of
    planted PURSUE videos; one row a planted object, method section 152): each planted object found as a row of the
    batch's table or not (`row`), its cell from what was drawn -- its width at half its peak (`size`: a point's 2.355
    sigma, a body's diameter), the contrast the encoder left of it (`contrast_after`, read back from the planted file less
    the control: what the case's verify stage would read) and the video's frame rate. These are the drawn values, not a
    case's readings: no case is made of an object the search missed. The unit is the PURSUE video planted in (its seeds
    together), as the table's README asks."""
    for t in tables:
        for r in csv.DictReader(open(t, encoding="utf-8"), delimiter="\t"):
            ax = dict(size=cells._num(r["size"]), contrast=cells._num(r.get("contrast_after")) or cells._num(r["contrast_written"]),
                      fps=cells._num(r["fps"]))
            yield dict(source=label, unit=f"{label}:{r['video']}", clip=r["file"], object=r["id"], cls=f"drawn/{r['kind']}",
                       heldout="", **truths(planted=1), size=ax["size"], size_from="drawn width", contrast=ax["contrast"],
                       fps=ax["fps"], cell=cells.key(cells.cell_of(ax)), label="",
                       words=f"found={'a row' if r['row'] == 'True' else 'missed'}", error="")


def from_standing(set_g, kit):
    """The triangulated objects' SET part, as measure G of the standing test left it (`tools/known_answers.py`): each
    known object's clips, the batch object matched to it in each. Aircraft and clouds only (method section 97's groups:
    not the made mismatches, which are no one body, nor the low still objects, which are unknown), none a bird; fixed
    cameras; an aircraft is one object (but may draw a trail, so what moves with it is not asked). The score part is refused: an object whose kit row is not `part == set` is never read."""
    part = {}
    with open(Path(kit) / "objects.tsv", encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            part[r["id"]] = (r["part"], r["group"], r["kind"])
    for obj in sorted(Path(set_g, "obj").iterdir()):
        p, group, kind = part.get(obj.name, (None, None, None))
        if p != "set" or not group.startswith(("air", "cloud")):
            continue                  # the score part never; nor the made mismatches and the low still objects (no one body)
        kj = obj / "g" / "known.json"
        if not kj.exists():
            continue
        known = json.loads(kj.read_text())
        air = group.startswith("air")
        for c in known.get("clips") or []:
            k = c.get("matched")
            if not k:
                continue
            folder, _, n = k.partition("#")
            js = sorted((obj / "g" / "batch" / folder / f"object-{n}").glob("*_case.json"))
            base = dict(source="standing", unit=f"standing:{obj.name}", clip=c["clip"], object=k, cls=group, heldout="",
                        **truths(bird=0, camera_moved=0, added=0, group=0 if air else ""))     # a trail may move with it
            if not js:
                yield dict(base, error="no case file")
                continue
            yield case_row(Case.load(js[0]), **base)


def from_batch(run):
    """A batch run of footage with no truth (the PURSUE catalog): the cell of every object it measured (each `object-N`
    folder's case file), for the counts of PURSUE objects in each cell."""
    run = Path(run)
    seen = set()
    for r in csv.DictReader(open(run / "batch.tsv", encoding="utf-8"), delimiter="\t"):
        unit = r.get("unit") or r.get("folder")
        if not unit or unit in seen:
            continue
        seen.add(unit)
        for js in sorted((run / unit).glob("object-*/*_case.json"), key=lambda p: int(p.parent.name.split("-")[1])):
            yield case_row(Case.load(js), source="batch", unit=f"batch:{r['id']}", clip=r["id"], object=js.parent.name,
                           cls="", heldout="", **truths())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    ap.add_argument("--controls", metavar="RUNS")
    ap.add_argument("--aaro", nargs="?", const="", metavar="BLIND_DIR")
    ap.add_argument("--plants", nargs="+", metavar="BATCH_DIR")
    ap.add_argument("--standing", metavar="SET_G")
    ap.add_argument("--kit", metavar="KIT")
    ap.add_argument("--batch", metavar="BATCH_DIR")
    ap.add_argument("--complete", nargs="+", metavar="PLANTS_TSV", help="strand complete's plants.tsv: the search's misses")
    ap.add_argument("--label", default="complete", help="the source's name for --complete (which run it was)")
    a = ap.parse_args(argv)
    gens = []
    if a.controls:
        gens.append(from_controls(a.controls))
    if a.aaro is not None:
        gens.append(from_aaro(a.aaro or None))
    if a.plants:
        gens.append(from_plants(a.plants))
    if a.standing:
        if not a.kit:
            ap.error("--standing needs --kit")
        gens.append(from_standing(a.standing, a.kit))
    if a.batch:
        gens.append(from_batch(a.batch))
    if a.complete:
        gens.append(from_complete(a.complete, a.label))
    n = 0
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for g in gens:
            for row in g:
                w.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in COLUMNS})
                n += 1
    print(f"{n} rows -> {a.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
