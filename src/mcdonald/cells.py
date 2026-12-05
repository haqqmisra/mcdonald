"""Rates in the case's own cell: how often each answer of a report is given on known objects like this one.

ROADMAP 0.6, item 5 (the 0.6.x line: "every word a report's conclusion can use has a rate on things that are and things
that are not"); docs/method.md sections 140-141; IDEAS.md CE1-CE19 and E13.

**The cell.** An object's cell is three readings of its record that no answer of the report sets: its size (the length
at half its peak along its track, `axes`), its contrast against its surround, and the video's frame rate. Each is cut
into bins at round numbers near the PURSUE objects' own terciles (the catalog run of 2026-11-13: 698 objects measured in
99 videos; the edges were fixed from those three readings alone, before any rate was read): size at 8 and 13 px,
contrast at 80 and 120 gray levels, the frame rate into under 20, 20 to 27 (24 and 25), 27 to 35 (29.97, 30, 30.3) and
35 or more (60) frames a second. So every PURSUE object lies in one of 36 cells, or in none where its record lacks a
reading.

**The rates.** `cells_rates.tsv`, beside this file, is made by the repository's `tools/cells/table.py` from known objects
measured by the whole of `mcdonald run` (`tools/cells/run_controls.py`): the labelled infrared and visible-band sets on
their own tracks, the Galileo Project's flyers, AARO's resolved cases run blind, the triangulated objects' set part (in
counts only) and the planted objects; and the search's misses on planted objects (`found`, which no report reads). One
row a word, a side and a cell: of the known objects in that cell that are what
the word says (side "are") or are not ("not"), how many videos and objects there were, on how many the report gave that
answer, the share, and its 95 % interval from resampling **videos** (a video's objects go together; `BOOT` resamples, a
fixed seed). Where every object or none gave the answer, the percentile interval is degenerate and the exact
(Clopper-Pearson) bound at the number of videos is taken in its place: a video is the independent unit, so the bound is
no tighter than the videos allow.

**Too few is unknown.** A side with fewer than `MIN_VIDEOS` videos in the cell has no rate there: the report says that no
known objects of this size, contrast and frame rate were measured (or too few), and never borrows a neighboring cell's
rate. The rates are measurements beside the report's words. Nothing in the package decides by them: no threshold and no
verdict reads this table.
"""
import csv
import math
import statistics
from functools import lru_cache
from pathlib import Path

TABLE = Path(__file__).with_name("cells_rates.tsv")

# The bins (docs/method.md section 140). Edges are round numbers near the terciles of the PURSUE objects measured by the
# catalog run of 2026-11-13 (s23, code abdc399; 698 objects): the length 7.7 and 13.1 px, the contrast 81 and 121 gray
# levels. A value equal to an edge falls below it.
SIZE_EDGES = (8.0, 13.0)            # px: the object's length at half its peak, the median along its track
CONTRAST_EDGES = (80.0, 120.0)      # gray levels: the object's contrast against its surround (verify), the median
FPS_EDGES = (20.0, 27.0, 35.0)      # frames a second: under 20 (10), 20-27 (24, 25), 27-35 (29.97, 30, 30.3), 35 or more (60)
AXES = ("size", "contrast", "fps")
EDGES = dict(size=SIZE_EDGES, contrast=CONTRAST_EDGES, fps=FPS_EDGES)
MIN_VIDEOS = 6      # a side with fewer videos in a cell has no rate there. Set by a stated rule (method section 141,
                    # tools/cells/calibrate.py, its curve tools/cells/min_videos.tsv): the least number of videos from
                    # which on, on the table's own sides, the 95 % interval holds the true share at least 90 % of the time
                    # (honest from 2 videos) and is narrower than 50 points on the median side (so it can tell an answer
                    # never given from one given half the time; 52 points at 5 videos, 46 at 6)
BOOT = 2000         # resamples of videos for each interval (tools/cells/table.py)
SEED = 140

# Where the size comes from, in the order it is taken (`axes`)
SIZE_FROM = ("length", "extent", "fwhm", "spot")
SIZE_WORDS = dict(length="its length at half its peak along its track", extent="its width as the brightness stage read it",
                  fwhm="its width at half its peak", spot="the spot size it was followed at")


# ---- the cell ---------------------------------------------------------------------------------------------------------
def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def axes_of(stages, clip=None):
    """The three readings of a case's record that make its cell: dict(size, size_from, contrast, fps), each None where the
    record lacks it. `stages` is a case's {name: dict(fields=...)} and `clip` its clip record.

    - size: the object's length at half its peak, the median of the camera stage's stretches along its track
      (`camera.size_trend`, measured on every tracked frame); else its width as `flicker` read it (`extent_px`); else the
      kinematics stage's width at half its peak; else the spot size it was followed at, where marks or --size set it
      (never the tracker's default, which is no measurement);
    - contrast: the verify stage's contrast against the surround, the median over the track (gray levels);
    - fps: the clip's frame rate."""
    f = lambda n: ((stages or {}).get(n) or {}).get("fields") or {}
    size, how = None, None
    st = (f("camera").get("size_trend") or {}).get("stretches_px")
    if st:
        size, how = statistics.median(float(v) for v in st), "length"
    if size is None:
        ext = f("flicker").get("extent_px") or {}
        got = [_num(v) for k, v in ext.items()] if isinstance(ext, dict) else []
        got = [v for v in got if v]
        if got:
            size, how = (_num(ext.get("object")) or statistics.median(got)), "extent"
    if size is None:
        fw = _num((f("kinematics").get("resolution") or {}).get("object_fwhm_px"))
        if fw:
            size, how = fw, "fwhm"
    if size is None:
        tf = f("track")
        if tf.get("object_size_px") and tf.get("object_size_from") not in ("default", None):
            size, how = _num(tf["object_size_px"]), "spot"
    contrast = _num((f("verify").get("contrast_dn") or {}).get("median"))
    fps = _num((clip or {}).get("fps"))
    return dict(size=size, size_from=how, contrast=contrast, fps=fps)


def axes(case):
    """`axes_of` for a `report.Case`."""
    return axes_of(case.stages, case.clip)


def bin_of(v, edges):
    """The bin of `v` among `edges` (0 below the first; a value equal to an edge falls below it), None for no value."""
    return None if v is None else sum(v > e for e in edges)


def cell_of(ax):
    """(size bin, contrast bin, frame-rate bin) of `axes_of`'s readings, each None where the reading is missing."""
    return tuple(bin_of(ax.get(a), EDGES[a]) for a in AXES)


def key(cell):
    """A cell as the table writes it: "1,2,2" (a missing bin "-")."""
    return ",".join("-" if b is None else str(b) for b in cell)


def bin_said(axis, b):
    """One bin in words: "8 to 13 pixels long", "more than 120 brightness levels from its surroundings", "27 to 35 frames a
    second"."""
    e = EDGES[axis]
    unit = dict(size="pixels long", contrast="brightness levels from its surroundings", fps="frames a second")[axis]
    if b is None:
        return dict(size="of unknown size", contrast="of unknown contrast", fps="at an unknown frame rate")[axis]
    lo = e[b - 1] if b > 0 else None
    hi = e[b] if b < len(e) else None
    if axis == "fps":
        return f"under {hi:g} {unit}" if lo is None else f"{lo:g} {unit} or more" if hi is None else f"{lo:g} to {hi:g} {unit}"
    return f"up to {hi:g} {unit}" if lo is None else f"more than {lo:g} {unit}" if hi is None else f"{lo:g} to {hi:g} {unit}"


def cell_said(cell):
    """A cell as the end of a sentence: "8 to 13 pixels long, 80 to 120 brightness levels from its surroundings, and
    filmed at 27 to 35 frames a second"."""
    size, contrast, fps = (bin_said(a, b) for a, b in zip(AXES, cell))
    return f"{size}, {contrast}, and filmed at {fps}"


# ---- the words --------------------------------------------------------------------------------------------------------
# Each checklist row that says something of the object a known population can test, and what it is a claim about: the
# truth a known object is sorted by. The beat row is read by its kind (`controls.KINDS`), finer than its answer.
TRUTHS = {
    "bird": ("birds", "known objects that are not birds"),
    "beating": ("objects drawn into real video with a beat at a wingbeat's rate", "objects drawn with a steady light"),
    "camera moved": ("cameras that turned with their target", "cameras that stood still"),
    "added": ("objects laid over the picture afterwards", "objects in the camera's own picture"),
    "group": ("groups of objects", "single objects"),
    "tied": ("objects with something tied to them or hanging under them", "objects with nothing tied to them"),
    "flashes": ("lights that flash", "birds, which carry no light"),
    "planted": ("objects drawn into real video", "places where nothing was drawn"),     # the search's misses (table only)
}
# the truths each row's answers bear on, the first the one a person's sentence leads with
ROWS = dict(label=("bird", "beating"), beat=("bird", "beating"), camera=("camera moved",), added=("added",),
            single=("group",), flash=("flashes",), **{"with": ("tied",)})


def words_of(case, every=False):
    """[(row key, answer)] of what this case's report says that a known population can test: the label where it names a
    bird, and the checklist's rows in `ROWS`, the beat row by its kind; with `every`, every row of the checklist."""
    from .report import BIRD
    out = []
    label = case.conclusion()[0]
    if label == BIRD:
        out.append(("label", BIRD))
    for r in case.checklist():
        if every or r["key"] in ROWS:
            out.append((r["key"], r.get("kind") or r["answer"]))
    return out


# ---- the table --------------------------------------------------------------------------------------------------------
COLUMNS = ("row", "answer", "truth", "side", "cell", "population", "sources", "videos", "objects", "said", "rate", "lo", "hi")


@lru_cache(maxsize=1)
def table():
    """{(row, answer, truth, side, cell key): row dict} from `cells_rates.tsv`; {} where the file is not there."""
    if not TABLE.exists():
        return {}
    out = {}
    with open(TABLE, newline="", encoding="utf-8") as f:
        for r in csv.DictReader((ln for ln in f if not ln.startswith("#")), delimiter="\t"):
            for k in ("videos", "objects", "said"):
                r[k] = int(r[k])
            for k in ("rate", "lo", "hi"):
                r[k] = _num(r[k])
            out[(r["row"], r["answer"], r["truth"], r["side"], r["cell"])] = r
    return out


def rate(row, answer, side, cell, rates=None, truth=None):
    """One side's rate for an answer in a cell, on a truth (the row's first where None): the table's row, or None where
    the cell has under MIN_VIDEOS videos of that side (or none)."""
    r = (table() if rates is None else rates).get((row, answer, truth or ROWS[row][0], side, key(cell)))
    return r if r and r["videos"] >= MIN_VIDEOS else None


def count(row, answer, side, cell, rates=None, truth=None):
    """How many videos and objects of a side the table holds in a cell for this answer, whatever their number."""
    r = (table() if rates is None else rates).get((row, answer, truth or ROWS[row][0], side, key(cell)))
    return (r["videos"], r["objects"]) if r else (0, 0)


def lookup(case, rates=None):
    """The rates of every testable answer of a case in its own cell: dict(axes, cell, key, said -- the cell in words --,
    rows), each row dict(row, answer, truth, answer_said, sides) and each side dict(side, who, rate -- the table's row,
    or None under MIN_VIDEOS videos --, videos, objects, said -- the rate in words). rows is [] where a reading of the cell
    is missing: then no rate can be placed. A second truth (objects drawn into real video) is given only where the cell
    has some; an answer with no known object of either kind in the cell has one side, "both", none measured; the beat's
    "named" is said once, as the label, where the label is "Beats like a bird"."""
    from .report import BIRD
    ax = axes(case)
    cell = cell_of(ax)
    rows = []
    if None not in cell:
        got = table() if rates is None else rates
        said_ = words_of(case)
        for row, answer in said_:
            if (row, answer) == ("beat", "named") and ("label", BIRD) in said_:
                continue                    # the label "Beats like a bird" is this answer: said once, as the label
            for truth in ROWS[row]:
                raw = {side: got.get((row, answer, truth, side, key(cell))) for side in ("are", "not")}
                if truth != ROWS[row][0] and not any(raw.values()):
                    continue
                sides = []
                for side, r in raw.items():
                    use = r if r and r["videos"] >= MIN_VIDEOS else None
                    n = (r["videos"], r["objects"]) if r else (0, 0)
                    named = (r or {}).get("population") if truth in ("bird", "beating") else None   # by class, or by the truth
                    sides.append(dict(side=side, who=named or TRUTHS[truth][side == "not"], rate=use,
                                      videos=n[0], objects=n[1], said=side_said(use, n)))
                if not any(sd["videos"] for sd in sides):      # no known object of either kind here: one line says so
                    sides = [dict(side="both", who="known objects of either kind", rate=None, videos=0, objects=0,
                                  said="none measured")]
                rows.append(dict(row=row, answer=answer, truth=truth, answer_said=answer_said(row, answer, truth), sides=sides))
    return dict(axes=ax, cell=list(cell), key=key(cell), said=cell_said(cell), rows=rows)


# ---- the words a person reads -------------------------------------------------------------------------------------------
def pct(x):
    """A share as a percentage: "0 %", "0.4 %", "27 %"."""
    v = 100.0 * x
    return "0 %" if v == 0 else f"{v:.1f} %" if v < 1 else f"{v:.0f} %"


def side_said(r, n):
    """One side's rate in words: "24 of 40: 60 % (45 to 74 %, from 20 videos)"; where none or all gave it, the bound
    alone ("at most 26 %"); else why there is none: "none measured" (no known object of that side in the cell) or "too
    few to say: 4 videos" (under MIN_VIDEOS)."""
    if r is None:
        v, _ = n
        return "none measured" if v == 0 else f"too few to say: {v} video{'s' if v != 1 else ''}"
    span = (f"at most {pct(r['hi'])}" if r["said"] == 0 else f"at least {pct(r['lo'])}" if r["said"] == r["objects"] else
            f"{pct(r['lo'])[:-2]} to {pct(r['hi'])}")
    return f"{r['said']} of {r['objects']}: {pct(r['rate'])} ({span}, from {r['videos']} videos)"


# the answers as the rates table names them: each row's question, short
ASKED = dict(camera="Did the camera move?", added="Consistent with the camera's own picture?", single="A single object?",
             flash="A regular train of flashes?", **{"with": "Anything moving along with it?"})


def answer_said(row, answer, truth=None):
    """An answer as the rates table names it: "Beats like a bird (the conclusion)", "Its beat: no rhythm of its own, on
    a track too noisy to show a bird's", "Did the camera move? Partly"; on objects drawn into real video, with that said."""
    from .controls import KINDS
    s = ("Beats like a bird (the conclusion)" if row == "label" else f"Its beat: {KINDS.get(answer, answer)}" if row == "beat"
         else f"{ASKED.get(row, row)} {answer}")
    return s + (", on objects drawn into real video" if truth == "beating" else "")
