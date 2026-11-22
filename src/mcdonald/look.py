"""`mcdonald look` — see the clip, with no window.

The Qt window has three ways of finding the object: an overview of the whole
clip as tiles, the detector's candidates drawn on a frame, and a loupe under
the cursor. All three lived inside the window, so something driving the package
from a command line -- an agent with no display, which can open an image file
but cannot click -- could not see the clip at all. These are the same three, as
files.

    mcdonald look CLIP                          # the overview: evenly spaced frames, tiled and labelled
    mcdonald look CLIP --n0 380 --n1 440        # the same, of part of it
    mcdonald look CLIP --frame 408              # one frame, the detector's candidates ringed and numbered,
                                                #   and each candidate enlarged on a sheet beside it
    mcdonald look CLIP --frame 408 --size 21 --dark
    mcdonald look CLIP --frame 408 --at 1009,313    # the loupe: that place enlarged, with a scale to read from
    mcdonald look CLIP --n0 1 --n1 120 --propose    # what moves against the background, best first: each a strip
                                                #   of the clip's own pixels, and the marks that would take it
    mcdonald look CLIP --n0 1 --n1 120 --propose --more   # every thing that was kept, not only the best few

--propose is the window's Track -> Find the object (mcdonald.propose): the things
that move against the background, as a short list for someone to choose from, or
to reject. It extracts the frames it searches, so give it --n0/--n1 on a long clip.
It orders a list; it does not say which thing is the object.

Every form takes --json, which prints what was written and, for --frame, the
candidates as numbers. The candidates are there to be looked at, not trusted:
the detector finds compact sources, and which of them is the object -- or
whether none is -- is the judgment of whoever is looking. If that is an agent,
the marks it goes on to place with `mcdonald mark --set` say so.

Coordinates. The frame is written at its own size with nothing added round it,
so a position in the file is a position in the clip: pixel centres at integers,
as everywhere in the package. The enlarged views keep to that -- pixel (x, y)
fills a block that is *centred* on (x, y), and the ticks are drawn at pixel
centres -- which tests/test_measurement.py pins with a red pixel, as
tests/test_gui.py does for the windows.

The overview does not extract the clip. Its frames come from one pass of ffmpeg
that keeps only the frames asked for, selected by number, so they are the
frames they say they are; a whole 1080p clip would otherwise be a gigabyte of
PNGs to look at forty of them.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import autolink
from . import forensics as vf
from .progress import PROCS_HELP
from .clip import every_frame, time_of
from .figures import pil_font
from .mark import CLASSES, COLOURS, MarkSet
from .report import emit, envelope

RING = "#35e0c8"                                   # not a class colour: a candidate is nobody's mark
DEFECT = "#8a8a8a"                                 # a candidate on a defect of the sensor
INK, PAPER = "#f2f0e9", "#111111"


# ---- the overview -----------------------------------------------------------------------
def overview_frames(n0, n1, tiles):
    return [int(n) for n in np.unique(np.linspace(n0, n1, min(tiles, n1 - n0 + 1)).round())]


def thumbnails(clip, frames, width):
    """{frame: PIL image} at `width` px. From the extracted frames where they are all on
    disk already; else one pass of ffmpeg selecting exactly these frame numbers."""
    h = int(round(width * clip.H / clip.W / 2)) * 2
    if all(clip.path(n).exists() for n in frames):
        return {n: Image.fromarray(clip.rgb(n).astype(np.uint8)).resize((width, h), Image.LANCZOS) for n in frames}
    with tempfile.TemporaryDirectory(prefix="mcdonald-look-") as td:
        sel = "+".join(f"eq(n,{n - 1})" for n in frames)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip.video), "-vf", f"select='{sel}',scale={width}:{h}",
                        *every_frame(), "-frames:v", str(len(frames)), f"{td}/%05d.png"], check=True)
        got = sorted(Path(td).glob("*.png"))
        return {n: Image.open(p).convert("RGB").copy() for n, p in zip(frames, got)}


# A dark clip's overview (IDEAS AM8, method section 107): shrunk by averaging, a 3-px star or a night point vanishes, and a
# sky recorded at 2 of 255 shows black. A clip is dark where the median, over the frames shown, of each frame's median
# level is under DARK_LEVEL: a level an sRGB screen draws at under 0.5 % of white's brightness, black to the eye beside
# the sheet's own labels. Its sheet is then shrunk by each block's brightest pixel and stretched from each frame's median
# to its STRETCH_TOP percentile (at least STRETCH_SPAN levels apart), and the sheet says so; --stretch / --no-stretch choose.
DARK_LEVEL = 16
STRETCH_TOP = 99.97
STRETCH_SPAN = 8.0
STRETCH_GAMMA = 0.6        # lifts what is faint above the floor, as a night sky's sheet needs (the uap prototype's)
STRETCHED = ("A dark video: each tile is shrunk by the brightest pixel of each block, and stretched from its median level to "
             "its brightest few. So faint points show, but these are not the levels as recorded (--no-stretch shows them).")


def level(thumbs):
    """The median, over the tiles, of each tile's median grey level (0-255): how dark the clip is (`DARK_LEVEL`). The
    tiles are averaged down, which moves a median little."""
    return float(np.median([np.median(np.asarray(im, np.float32).mean(axis=2)) for im in thumbs.values()]))


def stretch_frame(rgb, width, h):
    """One frame for a dark clip's sheet: stretched from its median grey to its STRETCH_TOP percentile, and shrunk to
    width x h by the brightest pixel of each block, so that a point of a few pixels survives."""
    rgb = np.asarray(rgb, np.float32)
    g = rgb.mean(axis=2)
    lo = float(np.median(g))
    hi = max(float(np.percentile(g, STRETCH_TOP)), lo + STRETCH_SPAN)
    st = np.clip((rgb - lo) / (hi - lo), 0.0, 1.0) ** STRETCH_GAMMA * 255.0
    H, W = g.shape
    b = max(1, int(np.ceil(W / width)))
    Hp, Wp = -(-H // b) * b, -(-W // b) * b
    pad = np.zeros((Hp, Wp, 3), np.float32)
    pad[:H, :W] = st
    small = pad.reshape(Hp // b, b, Wp // b, b, 3).max(axis=(1, 3))
    return Image.fromarray(small.round().astype(np.uint8)).resize((width, h), Image.BILINEAR)


def stretched(clip, frames, width):
    """{frame: PIL image}: `stretch_frame` of each, from the extracted frames where they are all on disk, else from one
    pass of ffmpeg selecting exactly these frames at their own size (the clip is not extracted)."""
    h = int(round(width * clip.H / clip.W / 2)) * 2
    if all(clip.path(n).exists() for n in frames):
        return {n: stretch_frame(clip.rgb(n), width, h) for n in frames}
    with tempfile.TemporaryDirectory(prefix="mcdonald-look-") as td:
        sel = "+".join(f"eq(n,{n - 1})" for n in frames)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip.video), "-vf", f"select='{sel}'",
                        *every_frame(), "-frames:v", str(len(frames)), f"{td}/%05d.png"], check=True)
        got = sorted(Path(td).glob("*.png"))
        return {n: stretch_frame(np.asarray(Image.open(p).convert("RGB")), width, h) for n, p in zip(frames, got)}


def overview(clip, out, tiles=40, width=384, cols=8, stretch=None, said=None):
    """Evenly spaced frames of the clip's window as one sheet, each labelled with its
    frame number and time. Returns the frames shown. `stretch` None decides by the clip's own
    levels (`level`, `DARK_LEVEL`), True or False chooses; a stretched sheet says so on a bar
    above its tiles. `said`, a dict, is given the level and whether the sheet was stretched."""
    frames = overview_frames(clip.n0, clip.n1, tiles)
    thumbs = thumbnails(clip, frames, width)
    frames = [n for n in frames if n in thumbs]
    dark = level(thumbs)
    if stretch if stretch is not None else dark < DARK_LEVEL:
        thumbs = stretched(clip, frames, width)
        frames = [n for n in frames if n in thumbs]
        stretch = True
    if said is not None:
        said.update(level=dark, stretched=bool(stretch))
    cols = min(cols, len(frames))
    rows = (len(frames) + cols - 1) // cols
    th, bar, font = next(iter(thumbs.values())).size[1], 26, pil_font(18)
    import textwrap
    head = textwrap.wrap(f"{STRETCHED} The video's median level is {dark:.1f} of 255.", max(24, cols * width // 10)) if stretch else []
    top = bar * len(head)
    sheet = Image.new("RGB", (cols * width, top + rows * (th + bar)), PAPER)
    dr = ImageDraw.Draw(sheet)
    for k, line in enumerate(head):
        dr.text((6, k * bar + 3), line, fill=INK, font=font)
    for i, n in enumerate(frames):
        x, y = i % cols * width, top + i // cols * (th + bar)
        sheet.paste(thumbs[n], (x, y))
        dr.text((x + 6, y + th + 3), f"frame {n}    {time_of(clip, n):.2f} s", fill=INK, font=font)     # its own time on an uneven clock
    sheet.save(out)
    return frames


# ---- one frame --------------------------------------------------------------------------
def _cross(dr, x, y, colour, arms=(4, 14), width=2):
    a, b = arms
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        dr.line([(x + a * dx, y + a * dy), (x + b * dx, y + b * dy)], fill=colour, width=width)


def _ticks(dr, x0, y0, w, h, to_px, step, font, every=1):
    """A scale along the top and left edges, in the clip's coordinates, inside the image."""
    for v in range(int(np.ceil(x0 / step)) * step, int(x0 + w) + 1, step):
        px = to_px(v, y0)[0]
        dr.line([(px, 0), (px, 9)], fill=INK, width=1)
        if (v // step) % every == 0:
            dr.text((px + 3, 1), str(v), fill=INK, font=font, stroke_width=2, stroke_fill="#000000")
    for v in range(int(np.ceil(y0 / step)) * step, int(y0 + h) + 1, step):
        py = to_px(x0, v)[1]
        dr.line([(0, py), (9, py)], fill=INK, width=1)
        if (v // step) % every == 0 and py > 16:
            dr.text((12, py - 9), str(v), fill=INK, font=font, stroke_width=2, stroke_fill="#000000")


def marks_on(ms, n):
    return [(c, ms.marks[c][n], COLOURS[CLASSES.index(c) % len(COLOURS)] if c in CLASSES else "#ffffff")
            for c in ms.marks if n in ms.marks[c]] if ms else []


def frame_view(clip, n, cands, out, ms=None, grey=()):
    """Frame n at its own size -- a position in this file is a position in the clip -- with
    the candidates ringed and numbered strongest first, any marks drawn, and a scale. The
    candidates numbered in `grey` (staying put on the screen: `forensics.defect_map`) are ringed in grey."""
    img = Image.fromarray(clip.rgb(n).astype(np.uint8))
    dr = ImageDraw.Draw(img)
    font, small = pil_font(20, bold=True), pil_font(14)
    _ticks(dr, 0, 0, clip.W, clip.H, lambda x, y: (x, y), 100, small, every=2)
    for rank, (x, y, _) in enumerate(cands, 1):
        r, ink = 16, DEFECT if rank in grey else RING
        dr.ellipse([x - r, y - r, x + r, y + r], outline=ink, width=2)
        dr.text((x + r + 3, y - r - 6), str(rank), fill=ink, font=font, stroke_width=2, stroke_fill="#000000")
    for _, (x, y), colour in marks_on(ms, n):
        _cross(dr, x, y, colour)
    img.save(out)
    return out


def crop_view(clip, n, x, y, out=None, box=96, zoom=6, cands=(), ms=None, label=None):
    """The loupe: `box` px of frame n about (x, y), enlarged `zoom` times without
    interpolation, with a scale in the clip's coordinates. Returns the image.

    Pixel (i, j) becomes the block [zoom*(i-x0), zoom*(i-x0+1)), whose middle is where
    anything *at* (i, j) is drawn: a position p maps to (p - x0 + 0.5) * zoom - 0.5."""
    x0, y0 = int(round(x)) - box // 2, int(round(y)) - box // 2
    rgb = np.pad(clip.rgb(n).astype(np.uint8), ((box, box), (box, box), (0, 0)), mode="constant")
    tile = Image.fromarray(rgb[y0 + box:y0 + 2 * box, x0 + box:x0 + 2 * box]).resize((box * zoom, box * zoom), Image.NEAREST)
    dr = ImageDraw.Draw(tile)

    def to_px(u, v):
        return (u - x0 + 0.5) * zoom - 0.5, (v - y0 + 0.5) * zoom - 0.5
    _ticks(dr, x0, y0, box - 1, box - 1, to_px, 10, pil_font(13), every=2)
    for rank, (cx, cy, _) in enumerate(cands, 1):
        if x0 <= cx < x0 + box and y0 <= cy < y0 + box:
            px, py = to_px(cx, cy)
            dr.ellipse([px - 5 * zoom, py - 5 * zoom, px + 5 * zoom, py + 5 * zoom], outline=RING, width=2)
            dr.text((px + 5 * zoom + 3, py - 5 * zoom - 4), str(rank), fill=RING, font=pil_font(18, bold=True),
                    stroke_width=2, stroke_fill="#000000")
    for _, (mx, my), colour in marks_on(ms, n):
        if x0 <= mx < x0 + box and y0 <= my < y0 + box:
            _cross(dr, *to_px(mx, my), colour, arms=(2 * zoom, 5 * zoom))
    if label is None:                                # the place asked about, unless this is a candidate's tile
        _cross(dr, *to_px(x, y), INK, arms=(zoom, 3 * zoom), width=1)
    if out:
        tile.save(out)
    return tile


def candidate_sheet(clip, n, cands, out, box=64, zoom=4, cols=5, ms=None):
    """Every candidate enlarged, in the detector's order, captioned with its number,
    position and response: what "which of these is the object?" is answered from."""
    if not cands:
        return None
    cell, bar, font = box * zoom, 24, pil_font(16)
    cols = min(cols, len(cands))
    rows = (len(cands) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, rows * (cell + bar)), PAPER)
    dr = ImageDraw.Draw(sheet)
    for i, (x, y, v) in enumerate(cands):
        cx, cy = i % cols * cell, i // cols * (cell + bar)
        sheet.paste(crop_view(clip, n, x, y, box=box, zoom=zoom, cands=cands, ms=ms, label=i + 1), (cx, cy))
        dr.text((cx + 5, cy + cell + 3), f"#{i + 1}   ({x:.1f}, {y:.1f})   response {v:.0f}", fill=INK, font=font)
    sheet.save(out)
    return out


def tpl_box(x, y, size, W, H):
    """A box round a candidate for `symbology --method template --tpl-box`: 2 x max(11, 1.3 size) px
    about it, inside the frame. The agent's box round PR135's "N" was 23 px (762,202,785,225)."""
    h = int(max(11, round(1.3 * size)))
    xi, yi = int(round(x)), int(round(y))
    return max(xi - h, 0), max(yi - h, 0), min(xi + h + 1, W), min(yi + h + 1, H)


def caption_rows(cands, size, W):
    """(y0, y1) of a burned-in caption, if the candidates say there is one: six or more in one band
    no taller than 2.5 sizes, spread over a third of the frame's width or more. On PR135's frame
    100 about twenty of 61 were letters of the caption across the bottom ("Public disclosure of
    this information is postponed..."), which the static masks miss because it goes after 4.6 s
    (item 10). `--mask-rows` takes the band out; which frames it is on, only a look can say."""
    if len(cands) < 6:
        return None
    ys = np.array(sorted(c[1] for c in cands))
    best = None
    for i in range(len(ys)):
        j = np.searchsorted(ys, ys[i] + 2.5 * size, side="right")
        if j - i >= 6 and (best is None or j - i > best[1] - best[0]):
            best = (i, j)
    if best is None:
        return None
    y0, y1 = ys[best[0]], ys[best[1] - 1]
    xs = [c[0] for c in cands if y0 <= c[1] <= y1]
    if max(xs) - min(xs) < W / 3:
        return None
    return int(np.floor(y0 - size)), int(np.ceil(y1 + size))


def look_at_frame(clip, n, out_prefix, size=9.0, dark=False, at=None, masks=None, ms=None, rows=None, defects=True):
    """Everything `--frame` writes. Returns (files, results)."""
    masks = vf.static_masks(clip) if masks is None else masks
    cands = vf.frame_candidates(clip, n, masks, rows, float(size), bool(dark), autolink.MIN_RESP)
    dm = vf.defect_map(clip, masks, rows) if defects else None
    on = {i for i, (x, y, _) in enumerate(cands, 1) if dm and vf.at_defect(x, y, dm["defects"])}
    stem = f"{out_prefix}_look_f{n:05d}_{size:g}px{'_dark' if dark else ''}"
    files = [frame_view(clip, n, cands, f"{stem}.png", ms, grey=on),
             candidate_sheet(clip, n, cands, f"{stem}_candidates.png", ms=ms)]
    if at:
        crop_view(clip, n, at[0], at[1], f"{out_prefix}_look_f{n:05d}_at_{at[0]:g}_{at[1]:g}.png", cands=cands, ms=ms)
        files.append(f"{out_prefix}_look_f{n:05d}_at_{at[0]:g}_{at[1]:g}.png")
    results = {"frame": n, "t_s": round(time_of(clip, n), 4),
               "detector": {"size_px": float(size), "dark": bool(dark), "min_resp": autolink.MIN_RESP,
                            "static_masks_from_frames": [clip.n0, clip.n1]},
               "candidates": [{"rank": i, "x": round(x, 2), "y": round(y, 2), "response": round(v, 1),
                               "stays_put_on_screen": i in on, "tpl_box": list(tpl_box(x, y, size, clip.W, clip.H))}
                              for i, (x, y, v) in enumerate(cands, 1)],
               "sensor_defects": None if dm is None else dict(dm, frames_from=[clip.n0, clip.n1]),
               "caption_rows": caption_rows(cands, float(size), clip.W),
               "marks_on_this_frame": {c: list(xy) for c, xy, _ in marks_on(ms, n)}}
    return [f for f in files if f], results


# ---- the command ------------------------------------------------------------------------
PAGE_ROWS = 8          # proposals on one sheet: 25 on one were a 1172 x 5900 picture no viewer shows at a readable size


def proposal_sheet(clip, props, out, per_page=PAGE_ROWS):
    """One row for each proposal: its number, what it is like, and its strip; `per_page` rows to a
    sheet. The first sheet is `out`, the next `<out>_2.png` and so on (an agent's item 7: with
    --more, 25 rows came out as one 1172 x 5900 PNG, shrunk about 3 times by any viewer, and the
    strips could not be read). Returns the sheets written."""
    from . import propose
    font = pil_font(15)
    rows = [propose.strip(clip, p) for p in props]
    w = max(r[0].shape[1] for r in rows)
    files = []
    for k in range(0, len(props), per_page):
        page = list(zip(range(k + 1, k + per_page + 1), props[k:k + per_page], rows[k:k + per_page]))
        sheet = Image.new("RGB", (w, sum(r[0].shape[0] + 44 for _, _, r in page)), PAPER)
        dr, y = ImageDraw.Draw(sheet), 0
        for i, p, (pix, shown) in page:
            dr.text((6, y + 3), f"{i}.  {p.strength()} ({p.score:.1f})   {p.describe()}"[:int(w / 7.4)], fill=INK, font=font)
            dr.text((6, y + 23), "frames " + ", ".join(map(str, shown)), fill=RING, font=font)
            sheet.paste(Image.fromarray(pix), (0, y + 44))
            y += pix.shape[0] + 44
        path = out if not k else out.replace(".png", f"_{k // per_page + 1}.png")
        sheet.save(path)
        files.append(path)
    return files


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__[__doc__.index("    mcdonald look CLIP "):])
    ap.add_argument("video")
    ap.add_argument("--frame", type=int, metavar="N", help="look at this frame: candidates ringed, and each enlarged")
    ap.add_argument("--at", metavar="X,Y", help="with --frame: also enlarge this place")
    ap.add_argument("--propose", action="store_true",
                    help="find what moves against the background in --n0..--n1, best first: a sheet of strips, and with "
                         "--json the marks that would take each. It proposes; which one is the object is yours to say")
    ap.add_argument("--more", action="store_true",
                    help="with --propose: list every spot that was kept (up to 30), not only the best few -- the window's "
                         "\"Show more\". In a hard clip, where every row says weak, the object may be further down")
    ap.add_argument("--objects", type=int, metavar="N",
                    help="with --propose: how many objects you are looking for. The commands to take that many, the "
                         "likeliest first, are printed (then `mcdonald run VIDEO --each DIR --objects N`)")
    ap.add_argument("--procs", type=int, default=None, help=PROCS_HELP)
    ap.add_argument("--size", type=float, default=9.0, help="the size of source the detector looks for, px (default 9)")
    ap.add_argument("--dark", action="store_true", help="look for an object darker than its surroundings")
    ap.add_argument("--n0", type=int, help="first frame: of the overview, or of the frames the static masks are made from")
    ap.add_argument("--n1", type=int)
    ap.add_argument("--tiles", type=int, default=40, help="how many frames the overview shows (default 40)")
    ap.add_argument("--stretch", action=argparse.BooleanOptionalAction, default=None,
                    help="the overview of a dark video: --stretch shrinks each frame by the brightest pixel of each block and "
                         "stretches it from its median level to its brightest few, so that a star or a faint point shows; "
                         f"--no-stretch shows the levels as recorded. Default: stretched where the video's median level is under "
                         f"{DARK_LEVEL} of 255, and the sheet says so")
    ap.add_argument("--marks", metavar="JSON", help="draw these marks too (default: the case directory's, if there are any)")
    ap.add_argument("--mask-rows")
    ap.add_argument("--workdir")
    ap.add_argument("--out", metavar="DIR", help="case directory (default: ./<tag>; with --n0/--n1, the segment's own "
                                                 "folder in it, ./<tag>/segment-<n0>-<n1>)")
    ap.add_argument("--json", action="store_true", help="print what was written, and the candidates, as JSON on stdout")
    args = ap.parse_args()
    say = (lambda *a: print(*a, file=sys.stderr)) if args.json else print

    video, tag, _ = vf.resolve(args.video)
    segment = None if args.n0 is None and args.n1 is None else vf.named(args.n0, args.n1, vf.Clip(video, args.workdir, extract=False))
    out = vf.out_prefix(args.out, tag, segment)
    folder = segment if not args.out else None        # the folder of the marks it says how to place: this one's, by name
    inputs = {k: v for k, v in vars(args).items() if v not in (None, False) and k != "json"}
    if args.propose:
        from . import propose
        from .progress import to_stderr
        clip = vf.Clip(video, args.workdir, args.n0, args.n1, extract=False)
        say(vf.cost_text(clip.cost()))
        clip.extract()
        progress = to_stderr()
        props = propose.find(clip, vf.static_masks(clip, progress=progress), procs=args.procs, progress=progress, keep=30)
        if propose.searched_on():
            say(f"Find searched the frames {propose.searched_on()}.")
        kept, props = len(props), props if args.more else propose.shortlist(props)
        if not props:
            text = (f"nothing in frames {clip.n0}-{clip.n1} moves against the background in a line for three frames or more: "
                    "look with --frame, and mark it with `mcdonald mark --set`")
            if args.json:
                emit(envelope("look", inputs, clip, [], {"proposals": []}, no_power=[("proposals", text)], exit_code=vf.EXIT_NOTHING, error=text))
            raise vf.Stop(text, vf.EXIT_NOTHING) if not args.json else SystemExit(vf.EXIT_NOTHING)
        sheets = proposal_sheet(clip, props, f"{out}_look_proposals_{clip.n0}_{clip.n1}.png")
        path = sheets[0] if len(sheets) == 1 else f"{sheets[0]} (and {', '.join(sheets[1:])})"
        say(f"{len(props)} spot{'s' if len(props) != 1 else ''} that move against the background in frames {clip.n0}-{clip.n1}, best first:")
        for i, p in enumerate(props, 1):
            say(f"  {i}. {p.strength():6s} {p.score:5.1f}   {p.describe()}")
        if kept > len(props):
            say(f"  ({kept - len(props)} more were kept and scored lower: --more lists them)")
        say(f"wrote {path}  -- look at it. This orders a list; it does not say which spot is the object, or that any is.")
        n_take = max(1, min(int(args.objects or 1), len(props)))
        if args.objects and n_take < args.objects:
            say(f"you are looking for {args.objects} objects; {len(props)} spot{'s were' if len(props) != 1 else ' was'} found. "
                "A spot listed as a group of points can be split into its members by `run --each --objects N`.")
        say(("to take one:  " if n_take == 1 else f"to take the {n_take} likeliest:\n  ")
            + "\n  ".join(propose.accept_command(args.video, p, i, len(props), folder) for i, p in enumerate(props[:n_take], 1)))
        if args.json:
            emit(envelope("look", inputs, clip, sheets,
                          {"proposals": [dict(p.to_dict(), rank=i, to_accept=propose.accept_command(args.video, p, i, len(props), folder))
                                         for i, p in enumerate(props, 1)]},
                          needs=[f"a look at {path}: the list is what moves against the background, ordered by how much like an "
                                 "object it moves. Which one is the object, or whether none is, is the judgment of whoever is "
                                 "looking, and the marks that record it say whose it was"],
                          notes=["The positions are centroids of a smoothed residual, good to a few pixels: they are for seeding "
                                 "the link, which measures the track with the package's own detector. A weak proposal is often "
                                 "symbology that moves, or terrain under a pan."]))
        return 0
    if args.frame is None:
        clip = vf.Clip(video, args.workdir, args.n0, args.n1, extract=False)
        path = f"{out}_look_overview_{clip.n0}_{clip.n1}.png"
        got = {}
        frames = overview(clip, path, args.tiles, stretch=args.stretch, said=got)
        say(f"{video.name}: {clip.W}x{clip.H}, {clip.info['fps']} fps, frames {clip.n0}-{clip.n1}")
        if got["stretched"]:
            say(f"{STRETCHED} The video's median level is {got['level']:.1f} of 255.")
        say(f"wrote {path}  -- {len(frames)} frames, {frames[0]} to {frames[-1]}. Narrow it with --n0/--n1; "
            "look at one frame with --frame N")
        if args.json:                                   # the stretch's keys only where it was stretched: any other sheet's are as they were
            emit(envelope("look", inputs, clip, [path], {"frames_shown": frames, "frames_in_clip": clip.total,
                                                         **({"stretched": True, "level": got["level"]} if got["stretched"] else {})}))
        return 0

    # one frame. The static masks need the scene to move under the symbology, so they are
    # made from a window of frames about this one unless --n0/--n1 say which
    total = vf.Clip(video, args.workdir, extract=False).n1
    if not 1 <= args.frame <= total:
        raise vf.Stop(f"--frame {args.frame}: {video.name} has frames 1-{total}")
    n0 = args.n0 or max(1, args.frame - 30)
    n1 = args.n1 or min(total, args.frame + 30)
    if not n0 <= args.frame <= n1:
        raise vf.Stop(f"--frame {args.frame} is outside --n0/--n1 ({n0}-{n1})", vf.EXIT_USAGE)
    clip = vf.Clip(video, args.workdir, n0, n1, extract=False)
    say(vf.cost_text(clip.cost()))
    clip.extract()
    at = None
    if args.at:
        try:
            at = tuple(float(v) for v in args.at.split(","))
            assert len(at) == 2
        except (ValueError, AssertionError):
            raise vf.Stop(f"--at {args.at}: give it as X,Y in pixels, e.g. --at 1009,313", vf.EXIT_USAGE)
    marks = args.marks or f"{out}_marks.json"
    ms = MarkSet(tag, video, clip.fps).load(marks) if Path(marks).exists() else None
    files, results = look_at_frame(clip, args.frame, out, args.size, args.dark, at, ms=ms, rows=vf.parse_rows(args.mask_rows))
    c = results["candidates"]
    say(f"frame {args.frame}: {len(c)} candidate{'' if len(c) == 1 else 's'} at {args.size:g} px "
        f"{'dark' if args.dark else 'bright'}, strongest first")
    for k in c:
        say(f"  #{k['rank']:<3} ({k['x']:7.1f}, {k['y']:7.1f})   response {k['response']:<5.0f} --tpl-box {','.join(map(str, k['tpl_box']))}"
            + ("   stays put on the screen" if k["stays_put_on_screen"] else ""))
    say("The detector finds compact sources; which one is the object, if any, is yours to say. "
        "An object much larger or smaller than --size is missed outright: try 5, 9, 15, 21, 31, 45, and --dark.")
    say("If one of them is the north pointer's glyph (a white or grey \"N\"), `mcdonald symbology VIDEO --method template "
        "--tpl-box ...` reads it, with the box printed beside it.")
    dm = results["sensor_defects"]
    if dm is not None:
        grey = [k["rank"] for k in c if k["stays_put_on_screen"]]
        say(f"defects of the sensor in frames {clip.n0}-{clip.n1}: " +
            (f"{len(dm['defects'])} spots that stay put on the screen while the scene moves"
             + (f"; candidate{'s' if len(grey) > 1 else ''} {', '.join(f'#{r}' for r in grey)} {'are' if len(grey) > 1 else 'is'} one "
                "(ringed in grey): a spot the sensor draws, or symbology the masks missed -- or an object the sensor follows "
                "to within a pixel" if grey else "")
             if dm["defects"] else
             "none found" if dm["scene_moved"] is not None and dm["scene_moved"] >= 0.5 else
             "not looked for, because the scene holds still here and its own points would stay put too"))
    if results["caption_rows"]:
        y0, y1 = results["caption_rows"]
        say(f"a row of candidates across rows {y0}-{y1} looks like a burned-in caption: if it is, `--mask-rows {y0}:{y1}:FIRST:LAST` "
            "(the frames it is on) takes it out, here and in every other command")
    for f in files:
        say(f"wrote {f}")
    if args.json:
        emit(envelope("look", inputs, clip, files, results,
                      no_power=[] if c else [("candidates", f"nothing compact at {args.size:g} px "
                                                            f"{'dark' if args.dark else 'bright'} on this frame")]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
