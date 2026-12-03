"""What moves that the labels leave out: rows of Find's list on no labelled object, looked at and judged, kept as data
for the Find benchmark (tools/find_bench.py; method section 83).

The benchmark counts every position of a row on no labelled object as output on nothing. Svanström's labels mark the
one object each clip was filmed for (two or three in some); a second aircraft, a car on a road or a bird crossing the
frame has none, and a row on it is a row on something real. So the rows a person would be shown -- the first row, and
the rest of the shortlist (`propose.shortlist`) -- that are on no labelled object are drawn, looked at, and judged one
by one, and the verdicts are kept in tools/find_bench_movers.tsv. find_bench then reports output on nothing both ways:
all of it, and less what is on a listed mover.

    python3 tools/find_movers.py RUN --draw DIR       # the rows still to judge, drawn into DIR (and DIR/to_judge.tsv)
    python3 tools/find_movers.py RUN --add DIR/to_judge.tsv --by "who judged"   # the verdicts into the list
    python3 tools/find_movers.py --counts             # the list: rows by verdict and by class

RUN is a find_bench run (or a find_replay run): RUN/find/<clip>.json. **The development part only**: no option opens
the held-out third, and --add refuses a clip that is not in it (tools/find_bench_split.tsv). Reading the frames calls
ffmpeg once a clip; --draw runs through Slurm where there is a queue.

**What is drawn** for each row, in DIR/<clip>_r<rank>.png. Top: the whole frame at the row's middle frame, its whole
track as a line and the labelled boxes in green; then the row followed, six frames spread over the frames it was seen
on, each a crop centred on where the row puts it (corner marks, the middle left clear). Bottom: one place on the screen
-- where the row was in its middle frame -- in eight frames from before the row begins to after it ends. A crop is 2.5 of
the row's sizes across, between 32 and 64 px (infrared) or 48 and 96 px (visible), and its grey levels are stretched over
its own range (at least 40 levels), so that a faint thing shows. The row's
score and Find's words about it are not drawn: the verdict is from the pixels, not from Find.

**The rule** for the verdict (written down so that the rows of a later release are judged the same way):

- `mover`: a real object that moves through the scene -- an aircraft, a drone, a bird, a vehicle, a person, a boat --
  and the row is on it, one and the same thing, in every frame drawn. Its shape and size hold from frame to frame, and
  it changes place against the scenery around it: in the followed crops the scenery slides past it, or, under a still
  camera, the fixed crops show it come and go through a place that stays. A compact thing in clear sky, held by the
  row in every frame, is a mover (there is no standing scenery in a clear sky); one in the corner of a cloud is not
  unless it leaves the cloud behind. `labelled` is 1 when the mover is the clip's labelled object seen where its label
  is not (frames the label leaves out, or outside the label's box).
- `scenery`: what does not move of itself -- trees, branches, poles, masts, wires, roofs, lights on the ground, a
  horizon or a ridge, clouds and the texture of the sky, water and waves, the sun's glare -- or the frame's own noise
  and edges. A row that hops from one such thing to another is scenery. So is a row that moves only as the camera does.
- `cant_tell`: anything else -- too small or too faint to see a shape, too few frames, a thing that may be either.

The row is at the middle of its corner marks: a thing at their edge, with the middle on sky or ground, is not what the
row is on. A row whose middle stays beside the clip's labelled object (the object at the edge of its marks, moving with
it) is not a mover -- how near a row must come to its object is the benchmark's rule, not this list's -- but
`cant_tell`, "beside the labelled object". A row on a mover in some frames and on scenery in others is not a mover: it is scenery if scenery holds most of its
frames drawn, else cant_tell. A verdict holds for the row as drawn; the list keeps the row's own track (with the gaps
of up to GAP frames between frames it was seen on filled along a line), and a row of a later run is the same row when
it is on that track by the benchmark's rule (3 frames shared, more than 70 % of them within the box grown by 4 px; the
box `max(3, size / 2)` px either side) and the frames it shares are at least half of its own: such a row is not drawn
again. A later row on a listed mover is on it by the same rule (find_bench).

The list's file keeps, for each judged row: the set, clip and class, the run and rank it was judged on, its frames,
size, verdict, a few words of what it is, `labelled`, who judged it and when, and its track.
"""
import argparse
import csv
import json
import math
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import find_bench as fb  # noqa: E402

MOVERS = fb.MOVERS
VERDICTS = ("mover", "scenery", "cant_tell")
SETS = ("infrared", "visible")             # the sets whose labels are complete: output on nothing is counted there
COLUMNS = ("set", "clip", "cls", "judged_on", "rank", "first", "last", "seen_in", "size_px", "verdict", "what", "labelled",
           "by", "date", "track")
FOLLOWED, FIXED = 6, 8                     # crops drawn: the row followed, and one place in frames around it
HEADER = """\
# Rows of Find's list on no labelled object, looked at and judged: the Find benchmark's list of real movers the labels
# leave out (tools/find_bench.py reads it; tools/find_movers.py draws the rows and adds the verdicts; method section 83).
# Development part only (tools/find_bench_split.tsv): no clip of the held-out third was drawn or looked at.
# A row was judged from its drawing (tools/find_movers.py --draw): the whole frame with its track, the row followed in
# six crops, one place in eight frames around it -- never from Find's own score or words. The rule for the verdict
# (mover, scenery, cant_tell) is in tools/find_movers.py's header. `labelled` 1: a mover that is the clip's labelled
# object where its label is not. `by` says who judged the row and how; `judged_on` the run (and commit) it was drawn
# from. `track`: the row's own positions, frame:x,y; the benchmark fills gaps of up to 15 frames along a line and holds
# a mover as a labelled object, a box max(3, size_px / 2) px either side grown by 4 px.
"""


# ---- the list --------------------------------------------------------------------------------------------------------
def track_text(track):
    """A track in the list's form, "n:x,y n:x,y ..." (`find_bench.track_of` reads it)."""
    return " ".join(f"{n}:{x:.1f},{y:.1f}" for n, (x, y) in sorted(track.items()))


def read(path=MOVERS):
    return fb.judged(path)


def judged_already(row, judged):
    """The judged row that `row` (a find_bench row) is the same row as, or None."""
    for r in judged:
        o = fb.as_object(r)
        if fb.on(o, row) is not None and sum(n in o["track"] for n in row.track) >= 0.5 * len(row.track):
            return r
    return None


def counts(rows):
    """The list in a table: rows by verdict, by set and class."""
    by = {v: sum(r["verdict"] == v for r in rows) for v in VERDICTS}     # no quotes reused inside an f-string: 3.10+
    out = [f"{len(rows)} judged rows ({', '.join(f'{v} {by[v]}' for v in VERDICTS)})"]
    for s in SETS:
        R = [r for r in rows if r["set"] == s]
        if not R:
            continue
        out.append(f"\n{s}: {len(R)} rows in {len({r['clip'] for r in R})} clips; first rows {sum(r['rank'] == 1 for r in R)}")
        out.append(f"  {'class':12s} " + " ".join(f"{v:>10s}" for v in VERDICTS))
        for c in sorted({r["cls"] for r in R}):
            out.append(f"  {c.lower():12s} " + " ".join(f"{sum(r['verdict'] == v and r['cls'] == c for r in R):10d}" for v in VERDICTS))
        out.append(f"  {'first rows':12s} " + " ".join(f"{sum(r['verdict'] == v and r['rank'] == 1 for r in R):10d}" for v in VERDICTS))
        m = [r for r in R if r["verdict"] == "mover"]
        if m:
            out.append(f"  movers in {len({r['clip'] for r in m})} clips; the clip's labelled object where its label is not: "
                       f"{sum(r['labelled'] for r in m)}")
            for r in m:
                out.append(f"    {r['clip']:18s} rank {r['rank']}  frames {r['first']}-{r['last']}  {r['what']}")
    return "\n".join(out)


# ---- the rows to judge -----------------------------------------------------------------------------------------------
def to_judge(run, clips, judged):
    """[(clip truth, find_bench row, its JSON row, shortlist size)] on no labelled object, the first row or in the
    shortlist, not judged already."""
    out = []
    for c in clips:
        path = Path(run) / "find" / f"{c['clip']}.json"
        rows = fb.read_find(path)
        if not rows:
            continue
        js = {p["rank"]: p for p in json.load(open(path))["results"]["proposals"]}
        n_short = fb.shortlist_size(rows)
        mine = [r for r in judged if r["clip"] == c["clip"]]
        for p in rows[:n_short]:
            if any(fb.on(o, p) is not None for o in c["objects"]) or set(p.track) <= c["unscored"]:
                continue
            if judged_already(p, mine):
                continue
            out.append((c, p, js[p.rank], n_short))
    return out


def frames_of(video, ns, W, H):
    """{n: H x W x 3 uint8} for the frames `ns` (from 1), read in one pass of ffmpeg."""
    ns = sorted(set(ns))
    sel = "+".join(f"eq(n\\,{n - 1})" for n in ns)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select={sel}", "-vsync", "0", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    import numpy as np
    got = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    return dict(zip(ns, got))


def spread(ns, k):
    """k of the frames ns, spread evenly, the ends included."""
    if len(ns) <= k:
        return list(ns)
    return sorted({ns[round(i * (len(ns) - 1) / (k - 1))] for i in range(k)})


def plan(c, p, js):
    """The frames a row's drawing needs: (followed, fixed, middle)."""
    ns = sorted(p.track)
    followed = spread(ns, FOLLOWED)
    a, b = ns[0], ns[-1]
    pad = max(6, (b - a) // 2)
    lo, hi = max(1, a - pad), min(c["frames"], b + pad)
    fixed = sorted({round(lo + i * (hi - lo) / (FIXED - 1)) for i in range(FIXED)})
    return followed, fixed, ns[len(ns) // 2]


def stretched(a, least=40.0):
    """A crop's grey levels stretched from its 1st to its 99.8th percentile, over at least `least` levels (so that a
    clear sky's noise is not blown up into spots): a faint thing shows, and nothing is made where there is nothing."""
    import numpy as np
    lo, hi = np.percentile(a, 1.0), np.percentile(a, 99.8)
    hi = max(hi, lo + least)
    return (np.clip((a.astype(np.float32) - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)


def draw(c, p, js, frames, out, W, H):
    from PIL import Image, ImageDraw
    followed, fixed, mid = plan(c, p, js)
    size = float(js.get("size_px") or 4.0)
    # The crop's half-width, source px: 2.5 sizes, but no less than 16 (infrared) or 24 px (visible) and no more than
    # twice that. A row's size is the thing its peaks belong to (`thing_at`), up to 104 px across; a crop five times
    # that was the whole frame, and the judges could see nothing at the row's place (2026-11-18, 99 of 472 rows).
    least = 16 if c["set"] == "infrared" else 24
    half = int(min(2 * least, max(least, 2.5 * size)))
    shown = 150                                                               # crop, drawn px
    scale = 220 / H                                                           # the whole frame, drawn 220 px high
    ctx_w = int(round(W * scale))

    def boxes(dr, n, f, ox=0.0, oy=0.0, s=1.0):
        for o in c["objects"]:
            if n in o["track"]:
                x, y, hx, hy = o["track"][n]
                dr.rectangle([ox + (x - hx) * s, oy + (y - hy) * s, ox + (x + hx) * s, oy + (y + hy) * s], outline=(0, 230, 0))

    def crop(n, cx, cy):
        img = frames[n]
        x0, y0 = int(round(cx)) - half, int(round(cy)) - half
        tile = Image.new("RGB", (2 * half, 2 * half), (40, 40, 40))
        sx0, sy0, sx1, sy1 = max(0, x0), max(0, y0), min(W, x0 + 2 * half), min(H, y0 + 2 * half)
        if sx1 > sx0 and sy1 > sy0:
            tile.paste(Image.fromarray(stretched(img[sy0:sy1, sx0:sx1])), (sx0 - x0, sy0 - y0))
        tile = tile.resize((shown, shown), Image.NEAREST)
        dr = ImageDraw.Draw(tile)
        s = shown / (2 * half)
        boxes(dr, n, None, -x0 * s, -y0 * s, s)
        return tile, dr, s, x0, y0

    def corners(dr, x, y, r, col):
        L = max(3, r // 2)
        for sx in (-1, 1):
            for sy in (-1, 1):
                dr.line([(x + sx * r, y + sy * r), (x + sx * (r - L), y + sy * r)], fill=col)
                dr.line([(x + sx * r, y + sy * r), (x + sx * r, y + sy * (r - L))], fill=col)

    top_h, pad = max(220, shown + 14), 4
    width = max(ctx_w + pad + FOLLOWED * (shown + pad), FIXED * (shown + pad))
    sheet = Image.new("RGB", (width, 18 + top_h + pad + shown + 14), (20, 20, 20))
    sd = ImageDraw.Draw(sheet)
    ns = sorted(p.track)
    sd.text((4, 3), f"{c['clip']}  row {p.rank}  frames {ns[0]}-{ns[-1]} (seen in {len(ns)})   top: the frame at {mid}, the row's "
                    f"track; then the row followed.  bottom: one place, frames around the row", fill=(230, 230, 230))
    ctx = Image.fromarray(frames[mid]).resize((ctx_w, 220), Image.BILINEAR)
    cd = ImageDraw.Draw(ctx)
    boxes(cd, mid, None, 0, 0, scale)
    pts = [(p.track[n][0] * scale, p.track[n][1] * scale) for n in ns]
    if len(pts) > 1:
        cd.line(pts, fill=(255, 60, 60))
    x, y = p.track[mid]
    corners(cd, x * scale, y * scale, 8, (255, 60, 60))
    sheet.paste(ctx, (0, 18))
    X = ctx_w + pad
    r = int(min(0.6 * half, max(6, (size / 2 + 3))))
    for n in followed:
        cx, cy = p.track[n]
        tile, dr, s, x0, y0 = crop(n, cx, cy)
        corners(dr, shown // 2, shown // 2, int(r * s), (255, 60, 60))
        sheet.paste(tile, (X, 18))
        sd.text((X + 2, 18 + shown + 1), f"{n}", fill=(230, 230, 230))
        X += shown + pad
    cx, cy = p.track[mid]
    X, Y = 0, 18 + top_h + pad
    for n in fixed:
        tile, dr, s, x0, y0 = crop(n, cx, cy)
        if n in p.track:
            corners(dr, (p.track[n][0] - x0) * s, (p.track[n][1] - y0) * s, int(r * s), (255, 60, 60))
        sheet.paste(tile, (X, Y))
        sd.text((X + 2, Y + shown + 1), f"{n}" + ("" if n in p.track else " (not in row)"), fill=(230, 230, 230))
        X += shown + pad
    sheet.save(out)


def draw_all(run, dest, names=None):
    judged = read()
    clips = fb.chosen(list(SETS), "dev", names)
    todo = to_judge(run, clips, judged)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    by_clip = {}
    for t in todo:
        by_clip.setdefault(t[0]["clip"], []).append(t)
    lines = []
    for name, items in by_clip.items():
        c = items[0][0]
        d = json.load(open(Path(run) / "find" / f"{name}.json"))
        W, H = d["clip"]["width"], d["clip"]["height"]
        need = set()
        for _, p, js, _ in items:
            fo, fi, mid = plan(c, p, js)
            need |= set(fo) | set(fi) | {mid}
        frames = frames_of(c["video"], need, W, H)
        for _, p, js, n_short in items:
            png = dest / f"{name}_r{p.rank}.png"
            draw(c, p, js, frames, png, W, H)
            ns = sorted(p.track)
            lines.append(dict(set=c["set"], clip=name, cls=c["cls"], rank=p.rank, shortlist=n_short, first=ns[0], last=ns[-1],
                              seen_in=len(ns), size_px=js["size_px"], png=png.name, verdict="", what="", labelled=""))
        print(f"{name}: {len(items)} rows drawn", flush=True)
    with open(dest / "to_judge.tsv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(lines[0]) if lines else ["clip"], delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(lines)
    print(f"{len(lines)} rows of {len(by_clip)} clips to judge, in {dest} (to_judge.tsv)")


def add(run, judged_tsv, by, path=MOVERS, judged_on=None):
    """The verdicts of a judged to_judge.tsv into the list, with each row's track from RUN."""
    parts = fb.split()
    have = read(path)
    with open(judged_tsv, newline="", encoding="utf-8") as f:
        new = list(csv.DictReader(f, delimiter="\t"))
    meta = sorted(Path(run).glob("meta/*.json"))
    commit = json.load(open(meta[0])).get("commit", "") if meta else ""
    rows = []
    for r in new:
        if parts.get((r["set"], r["clip"])) != "dev":
            raise SystemExit(f"{r['set']} {r['clip']} is not on the development part: the list holds dev clips only")
        if r["verdict"] not in VERDICTS:
            raise SystemExit(f"{r['clip']} row {r['rank']}: verdict {r['verdict']!r} is not one of {', '.join(VERDICTS)}")
        js = {p["rank"]: p for p in json.load(open(Path(run) / "find" / f"{r['clip']}.json"))["results"]["proposals"]}[int(r["rank"])]
        track = {int(n): tuple(xy) for n, xy in js["track"].items()}
        rows.append(dict(set=r["set"], clip=r["clip"], cls=r["cls"], judged_on=judged_on or (Path(run).name + (f" {commit}" if commit else "")),
                         rank=r["rank"], first=min(track), last=max(track), seen_in=len(track), size_px=js["size_px"],
                         verdict=r["verdict"], what=r["what"].strip(), labelled=int(r.get("labelled") or 0), by=(r.get("by") or "").strip() or by,
                         date=time.strftime("%Y-%m-%d"), track=track_text(track)))
    header = [HEADER]
    if Path(path).exists():
        with open(path, encoding="utf-8") as f:
            header = [ln for ln in f if ln.startswith("#")]
    old = [dict(r, track=track_text(r["track"])) for r in have]
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.writelines(header)
        w = csv.DictWriter(f, fieldnames=list(COLUMNS), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(old + rows)
    print(f"{len(rows)} rows added to {path} ({len(old) + len(rows)} in all)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", nargs="?", help="a find_bench (or find_replay) run: RUN/find/<clip>.json")
    ap.add_argument("--draw", metavar="DIR", help="draw the rows still to judge into DIR, with DIR/to_judge.tsv")
    ap.add_argument("--add", metavar="TSV", help="a to_judge.tsv with its verdict, what and labelled columns filled: into the list")
    ap.add_argument("--by", help="with --add: who judged them, and how (a `by` column of the TSV, where filled, says it row by row)")
    ap.add_argument("--judged-on", help="with --add: the run's name in the list (default: its folder's name and commit)")
    ap.add_argument("--counts", action="store_true", help="the list: rows by verdict and class")
    ap.add_argument("--clips", nargs="+", help="with --draw: only these clips (of the development part)")
    args = ap.parse_args()
    if args.counts:
        print(counts(read()))
    elif args.draw:
        draw_all(args.run, args.draw, set(args.clips) if args.clips else None)
    elif args.add:
        if not (args.run and args.by):
            ap.error("--add needs RUN (the run the rows were drawn from) and --by")
        add(args.run, args.add, args.by, judged_on=args.judged_on)
    else:
        ap.error("--draw, --add or --counts")


if __name__ == "__main__":
    main()
