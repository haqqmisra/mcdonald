"""Opening a clip, and deciding where its results go.

Conventions the whole package depends on
- Frame numbers are ffmpeg's, 1-based: t = (n - 1) / fps.
- fps is an exact rational from ffprobe. Most sensor clips that present as
  "30 fps" are really 30000/1001, and a rounded 30 drifts a frame every ~33 s.
  Never round it, and never take it from a catalog column. It is the stream's
  r_frame_rate, except where that is the field rate (`frame_rate`).
- A shift (dx, dy) is where the content of frame a is found in frame b.
"""
import json
import os
import shutil
import subprocess
from collections import namedtuple
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from . import catalog as _catalog
from . import storage


class MissingTool(RuntimeError):
    pass


# What `mcdonald` exits with. 1 is left to Python: an uncaught exception, which is a bug.
# The others are failures the package expected and explains, so that something driving it
# from a script can tell "the clip is not there" from "mcdonald is broken".
EXIT_USAGE, EXIT_MISSING, EXIT_INPUT, EXIT_NOTHING = 2, 3, 4, 5
EXIT_CODES = """exit codes
  0  done
  1  a bug: a Python traceback, which should be reported
  2  the command line was wrong: an unknown command or option
  3  this machine lacks something: ffmpeg, or a window to open
  4  the input is not there, is not a video, or is a record id that resolves to none or several
  5  nothing to work on: no marks or track on these frames, or the link acquired nothing
"""


class Stop(SystemExit):
    """An expected failure: what to tell the person, and what to exit with. A SystemExit,
    so that a script calling into the package still stops with the message; the command
    line catches it for the code."""

    def __init__(self, message, exit_code=EXIT_INPUT):
        super().__init__(message)
        self.exit_code = exit_code


class NotAVideo(RuntimeError):
    """ffprobe could not read it, or there is no video stream in it."""


def require_ffmpeg():
    """ffmpeg and ffprobe are hard requirements and cannot be pip-installed.

    Checked up front so a run fails in the first second with an actionable
    message rather than deep inside frame extraction."""
    missing = [t for t in ("ffmpeg", "ffprobe") if shutil.which(t) is None]
    if missing:
        raise MissingTool(
            f"mcdonald reads videos with ffmpeg, and {' and '.join(missing)} was not found on this computer (it is not "
            "on the PATH). Install it (for example `dnf install ffmpeg`, `apt install ffmpeg` or "
            "`brew install ffmpeg`) and try again.")


@lru_cache(maxsize=1)
def every_frame():
    """ffmpeg's options for one frame out per frame in, none copied or dropped: `-fps_mode
    passthrough`, or `-vsync 0` where ffmpeg is older than 5.1 and has no -fps_mode.
    ffmpeg 9 (Homebrew's in 2026-09) has no -vsync at all, and every extraction and the
    player failed with "Option not found"; Ubuntu 22.04 still has 4.4."""
    try:
        opts = subprocess.run(["ffmpeg", "-hide_banner", "-h", "long"], capture_output=True, encoding="utf-8", errors="replace").stdout
    except OSError:
        opts = ""
    return ("-fps_mode", "passthrough") if "-fps_mode" in opts else ("-vsync", "0")


# ---- finding a clip -------------------------------------------------------------------
class Declined(Stop):
    """The person was asked whether to download a video, and said no."""


def resolve(arg, fetch=None):
    """A path, or a catalog record id such as DOW-UAP-PR144 / PR144 / 06:PR001.

    Returns (path, tag, record-or-None). `tag` is a short lowercase label used
    for output filenames: the record id where there is one, else the filename
    stem. A path always works; ids resolve in the catalog (see mcdonald.catalog).

    A record whose file is not on this computer, and that says where it can be
    had, is downloaded into the storage folder: `fetch(record, dest)` does it
    and returns dest, or None if the person would rather not (the window asks
    first, and shows how far along it is); by default it is fetched with its
    progress on stderr.

    A folder is never the video, so a name that is also a folder's is looked up as a name: every command
    writes its results to ./<tag>, and on a Mac's or Windows' disk, where case is not told apart, the
    `pr44` folder one command made is also `PR44`, which the next command was given (2026-10-21)."""
    cat = _catalog.active()
    p = Path(arg).expanduser()
    if p.exists() and not p.is_dir():
        rec = cat.by_path(p)
        return p, ((rec.get("id") or p.stem).lower() if rec else p.stem.lower()), rec

    release, _, key = arg.rpartition(":")
    hits = cat.by_id(key, release.zfill(2) if release else None)
    if len(hits) == 1:
        rec = hits[0]
        path = Path(rec["path"])
        if not path.exists() and rec.get("url"):
            try:
                got = (fetch or storage.download_on_terminal)(rec, path)
            except OSError as ex:
                raise Stop(f"{arg} is not on this computer, and could not be downloaded from {rec['url']}: {ex}")
            if got is None:
                raise Declined(f"{arg} was not downloaded.")
        return path, (rec.get("id") or path.stem).lower(), rec
    if not hits and p.is_dir():
        raise Stop(f"{arg} is a folder, not a video" + ("." if isinstance(cat, _catalog.NullCatalog) else
                                                         f", and no video in the {cat.label} catalog has that name."))
    if not hits and isinstance(cat, _catalog.NullCatalog):
        raise Stop(
            f"{arg}: no such file, and no catalog has been chosen to look that name up in.\n"
            "Give the path to the video file, or set MCDONALD_CATALOG to a records.csv "
            "(see mcdonald.catalog).")
    if not hits:
        raise Stop(f"{arg}: no such file, and no video with that name in the {cat.label} catalog.")
    raise Stop(
        f"{arg}: {len(hits)} videos in the {cat.label} catalog have that name"
        + "".join(f"\n  {r.get('release', '')}:{(r.get('title') or '')[:70]}" for r in hits)
        + ("\n(say which one as RELEASE:NAME, such as 06:PR001)" if hits else ""))


# ---- where results go -----------------------------------------------------------------
def case_dir(out, tag, create=True):
    """The directory this run's outputs belong in.

    --out DIR wins; else $MCDONALD_CASES/<tag>; else ./<tag> in the working
    directory. Never anywhere near the installed package: a tool must not write
    into its own source tree just because that is where the code lives."""
    if out:
        d = Path(out).expanduser()
    else:
        base = os.environ.get("MCDONALD_CASES", "").strip()
        d = (Path(base).expanduser() if base else Path.cwd()) / tag
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def out_prefix(out, tag, segment=None):
    """Path prefix for this run's files: <case dir>/<tag>, so that a file keeps
    saying which clip it came from after someone copies it out of the folder.

    `segment` is (first, last) of the frames the command was told to work on (`named`): with no --out, a segment's
    files go in a folder of its own in the video's, `<tag>/segment-<first>-<last>/`, as the window's do -- or in the
    video's own folder where that already holds this segment (`segments.folder_for`). The whole video's go in
    `<tag>/`."""
    if out or segment is None:
        return case_dir(out, tag) / tag
    from .segments import folder_for
    d = folder_for(case_dir(None, tag, create=False), tag, *segment)
    d.mkdir(parents=True, exist_ok=True)
    return d / tag


def named(n0, n1, clip):
    """The segment a command was told to work on, as `out_prefix` takes it: (first, last) of --n0/--n1 within the
    video `clip` is of (any Clip of it: its `total` is the video's), or None where neither was given or they are the
    whole video."""
    if n0 is None and n1 is None:
        return None
    a = max(1, int(n0) if n0 is not None else 1)
    b = min(clip.total, int(n1) if n1 is not None else clip.total)
    return None if (a, b) == (1, clip.total) else (a, b)


# ---- reading it -----------------------------------------------------------------------
def _fraction(text):
    try:
        f = Fraction(str(text))
    except (ValueError, ZeroDivisionError):
        return None
    return f if f > 0 else None


def frame_rate(stream):
    """(the frame rate as an exact fraction, a note or None) for an ffprobe video stream.

    It is r_frame_rate, the stream's base rate, except where that is twice avg_frame_rate.
    MPEG-1 and MPEG-2 streams that signal the field rate (VCD, DVD, and some interlaced
    encodes) say 60000/1001 there while a frame comes 30000/1001 times a second: the 2007 copy
    of the Navy's FLIR1 has 2289 frames in 76.4 s, and read at 59.94 every time and rate on it
    came out halved, and its flicker verdict changed. Elsewhere avg_frame_rate is not taken:
    on a phone's variable-rate file it is an average, not the clock."""
    r, a = _fraction(stream.get("r_frame_rate")), _fraction(stream.get("avg_frame_rate"))
    if r and a and r != a and abs(float(r / a) - 2) < 0.002:
        return a, (f"the header's {r} is the field rate (twice its average {a}); "
                   f"a frame comes {a} times a second, and that is the rate used")
    return (r or a), None


@lru_cache(maxsize=32)
def _packets(video, size, mtime):
    """How many packets the video stream has, counted by reading the container without decoding (0.25 s for FLIR1's
    76 s; a pass over the file's bytes, so seconds for a gigabyte). 0 where ffprobe cannot count them."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
                        "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(video)],
                       capture_output=True, encoding="utf-8", errors="replace")
    try:
        return int(r.stdout.strip().split(",")[0])
    except ValueError:
        return 0


def frame_count(video, stream, fmt, fps):
    """(how many frames the clip has, where that came from): its header's count where it gives one (MP4 does);
    else its video packets, counted (MKV, WebM and MPEG program streams give no count); else the container's
    duration at the frame rate.

    The container's duration is the last resort because it is the longest of its streams, sound included: the
    2007 FLIR1 file runs 76.54 s, 2294 frames at 29.97, and has 2289. Its packets are 2290 -- an MPEG program
    stream may end on a packet that is not a whole frame -- so a count may still be a frame or two long, never
    short. `Clip` lowers it to the last frame ffmpeg gives where a window to the end comes out shorter."""
    n = int(stream.get("nb_frames", 0) or 0)
    if n:
        return n, "header"
    try:
        st = Path(video).stat()
        n = _packets(str(video), st.st_size, st.st_mtime_ns)
    except OSError:
        n = 0
    if n:
        return n, "packets"
    return int(round(float(fmt.get("duration", 0) or 0) * float(fps))), "duration"


def rotation(stream):
    """The turn the container asks a player to give the frames before showing them, in degrees (0, 90, 180 or 270).
    A phone held upright codes its frames on their side and writes a display matrix beside them (ffprobe's side
    data `rotation`: -90 on an iPhone held upright, IMG_5611); files from before ffmpeg 5 carry the tag `rotate`
    instead. ffmpeg turns the frames as it decodes them (its autorotate, on unless `-noautorotate` is given), so
    the frames on disk, the player's and every stage's are upright: the size to work in is theirs, and the coded
    size is the container's record. Within a degree of 90 or 270 ffmpeg transposes, and the size swaps; at any
    other angle it keeps the frame's size. None where the stream says nothing."""
    rot = None
    for sd in stream.get("side_data_list") or []:
        if sd.get("rotation") is not None:
            rot = sd["rotation"]
    if rot is None:
        rot = (stream.get("tags") or {}).get("rotate")
    try:
        return float(rot) % 360.0 if rot is not None else None
    except (TypeError, ValueError):
        return None


def turned_on_its_side(rotation):
    """Whether a display rotation makes ffmpeg swap the frame's width and height (its autorotate transposes within
    a degree of 90 or 270)."""
    return rotation is not None and (abs(rotation - 90.0) < 1.0 or abs(rotation - 270.0) < 1.0)


def probe(video):
    """What ffprobe says of the clip, with `width` and `height` the size of the frames ffmpeg decodes -- the coded
    size turned by the container's display rotation (`rotation`); `coded_width` and `coded_height` are the
    container's own. Until 0.4.1 the coded size was taken, and on a portrait phone clip every stage that laid an
    array over the frames broke on it, and a field of view given across the picture was spread over the wrong
    side (1.78 times too many pixels a degree on IMG_5611)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video)],
                       capture_output=True, encoding="utf-8", errors="replace")
    d = json.loads(r.stdout or "{}") if r.returncode == 0 else {}
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    if v is None:
        why = (r.stderr.strip().splitlines() or ["there is no video stream in it"])[-1]
        raise NotAVideo(f"{Path(video).name} is not a video ffmpeg can read: {why}")
    fps, fps_note = frame_rate(v)
    frames, frames_from = frame_count(video, v, d["format"], fps)
    cw, ch = int(v["width"]), int(v["height"])
    rot = rotation(v)
    w, h = (ch, cw) if turned_on_its_side(rot) else (cw, ch)
    return {"width": w, "height": h, "coded_width": cw, "coded_height": ch,
            "rotation": int(round(rot)) % 360 if rot is not None else 0,
            "fps": fps, "fps_note": fps_note, "nb_frames": int(v.get("nb_frames", 0) or 0),
            "frames": frames, "frames_from": frames_from,
            "duration": float(d["format"].get("duration", 0)), "format": d["format"], "stream": v,
            "streams": d["streams"]}


def gop(video, fps, frames=600):
    """The codec's own rhythm, from the first `frames` frames' picture types (ffprobe, in the
    order they are shown): how often an I frame comes, how often an anchor (I or P) does, and
    the frequencies they beat at -- a brightness that follows the anchors is the codec's, not
    the object's (PR135: P every 4th frame, 30/4 = 7.49 Hz, which is where its points flicker).
    None where ffprobe gives no picture types.

    The frames are decoded to be typed, without the loop filter or the inverse transform (a
    quarter faster, and the types are the same): 600 frames of PR135 are 2.7 s. Each frame's
    type is the first thing on its own line; what else ffprobe prints about a frame (side
    data, "H.26[45] User Data Unregistered SEI message") is not a type.

    Since 2026-11-18 on the CPUs this process may use (`decoder_threads`), and once a process for a file: `flicker`
    asks it for every object of a video, and 600 frames of PR113 or PR144 at 1080p were 2.3-2.5 s of a case on one
    thread. The types are the same, byte for byte, on every PURSUE video and the data folder's other footage."""
    got = _gop(str(video), _stamp(video), fps, int(frames))
    return None if got is None else dict(got, lines_hz=list(got["lines_hz"]))          # a copy: the caller may keep it


def _stamp(video):
    """A file's size and time of change, which a reading kept for the rest of a process (`gop`) is kept under: another
    file at the same path is read again."""
    try:
        s = os.stat(video)
        return s.st_size, s.st_mtime_ns
    except OSError:
        return None


def decoder_threads():
    """How many threads ffprobe decodes with where only the order of the frames matters, not their pixels: the CPUs
    this process may use (`progress.cpus`). Frame threading gives the frames in the same order."""
    from .progress import cpus
    return str(max(1, int(cpus())))


@lru_cache(maxsize=16)
def _gop(video, stamp, fps, frames):
    r = subprocess.run(["ffprobe", "-v", "error", "-threads", decoder_threads(), "-skip_loop_filter", "all", "-skip_idct", "all",
                        "-select_streams", "v:0", "-read_intervals", f"%+#{frames}",
                        "-show_frames", "-show_entries", "frame=pict_type", "-of", "csv=p=0", str(video)],
                       capture_output=True, encoding="utf-8", errors="replace")
    types = "".join(ln[0] for ln in r.stdout.splitlines() if ln[:1] in ("I", "P", "B") and ln[1:2] in ("", ","))
    if not types:
        return None
    at = lambda kinds: [i for i, t in enumerate(types) if t in kinds]
    spacing = lambda idx: float(np.median(np.diff(idx))) if len(idx) > 1 else None
    i_period, anchor_period = spacing(at("I")), spacing(at("IP"))
    # the anchors' beat and its harmonics under Nyquist; of the I frames' only the fundamental -- its
    # harmonics at a GOP of 60 are every half hertz, near which any frequency is
    lines = sorted({round(k * fps / anchor_period, 3) for k in range(1, int(anchor_period))
                    if k * fps / anchor_period < fps / 2}) if anchor_period and anchor_period > 1 else []
    return dict(types=types[:60], frames_read=len(types), i_period=i_period, anchor_period=anchor_period,
                b_frames="B" in types, lines_hz=lines, i_hz=round(fps / i_period, 3) if i_period else None)


def picture_types(video, n0, n1):
    """Each frame's picture type, frames n0 to n1 (numbered from 1, in the order they are shown, as the frames are
    extracted), as one string ("IBBBPBBBP..."; "?" where the decoder gives none): for `flicker.places`, whether a held
    word keeps to its GOP. Read as `gop` reads them, from the first frame, so a stretch late in a long clip costs a
    pass over all before it (PR135, about 220 frames a second). None where ffprobe gives fewer than n1 frames."""
    r = subprocess.run(["ffprobe", "-v", "error", "-threads", decoder_threads(), "-skip_loop_filter", "all", "-skip_idct", "all",
                        "-select_streams", "v:0", "-read_intervals", f"%+#{int(n1)}",
                        "-show_frames", "-show_entries", "frame=pict_type", "-of", "csv=p=0", str(video)],
                       capture_output=True, encoding="utf-8", errors="replace")
    types = "".join(ln[0] for ln in r.stdout.splitlines() if len(ln.split(",")[0].strip()) == 1)
    return types[int(n0) - 1:int(n1)] if len(types) >= n1 else None


@lru_cache(maxsize=16)
def encoding(video, fps):
    """How the clip was encoded, for every command's envelope (`clip.encoding`): the codec, its
    profile, the pixel format, the bit rates, whether frames are reordered (B frames), and the
    GOP from the first 150 frames' types (`gop`) -- the codec's rhythm, a systematic for any
    brightness or step that repeats (flicker, hold-and-jump). An agent asked for it in the
    envelope, not only in `flicker`'s fields (PR135, item 23). About 0.7 s, once a process."""
    try:
        i = probe(video)
    except NotAVideo:
        return None
    s, f = i["stream"], i["format"]
    num = lambda v: int(v) if str(v or "").isdigit() else None
    lv = declared_levels(i)
    return dict(codec=s.get("codec_name"), profile=s.get("profile"), pix_fmt=s.get("pix_fmt"),
                reorder_depth=num(s.get("has_b_frames")), bit_rate=num(s.get("bit_rate")), container_bit_rate=num(f.get("bit_rate")),
                container=f.get("format_name"), gop=gop(video, fps, frames=150),
                levels={k: lv[k] for k in ("range", "tag", "matrix", "transfer", "stretched")})


# ---- the picture's levels -------------------------------------------------------------
# Video stores brightness (Y, luma) in studio range: black at 16, white at 235 (BT.601, BT.709), the codes past
# them headroom -- "superwhites" and "superblacks". ffmpeg's conversion to RGB, which is how every frame here is
# extracted, stretches 16-235 to 0-255 unless the stream says it is full range, so every Y above 235 becomes 255
# and every Y below 16 becomes 0. 48 of the 149 PURSUE videos say studio range ("tv"), 101 say nothing and are
# stretched the same, none says full range; 123 have some Y above 235, and the six members of PR135's flock have
# their cores there on most frames: clipped in the frames the package measured, not in the file (the visual-arts
# survey, section 3.1; docs/method.md section 50).
STUDIO = (16, 235)          # the 8-bit studio range's black and white codes
Levels = namedtuple("Levels", "floor ceiling step")
EXTRACTED = Levels(0.0, 255.0, 1.0)     # the extracted frames: 0-255, the stretch's cut at both ends


def declared_levels(info):
    """What the stream says of its levels, from `probe`'s dict: dict(range -- "studio", "full", or "unsaid" where a
    YUV stream says nothing (ffmpeg then takes it as studio) --, tag (ffprobe's color_range), matrix (color_space),
    transfer, primaries, pix_fmt, bits, luma -- whether its frames have an 8-bit luma plane to read as it is --,
    stretched -- whether the extraction stretches 16-235 to 0-255 and cuts the codes past them --).

    A `gray` stream and a `yuvj` one are full range, and a YUV stream tagged "pc" (or "jpeg"); the extraction keeps
    their codes (checked 2026-11-07 with ffmpeg 8.1: gray 236 -> 236, yuvj 252 -> 252, yuv420p tagged tv 236 -> 255).
    An RGB stream has no luma plane and no headroom to lose. Only 8-bit luma is read as it is: a 10-bit stream's
    headroom is not read here, and that is said (`luma` False)."""
    s = info.get("stream") or {}
    pix = str(s.get("pix_fmt") or "")
    tag = s.get("color_range")
    bits = 8
    for b in (16, 14, 12, 10, 9):
        if f"p{b}" in pix or pix.startswith(f"gray{b}"):
            bits = b
            break
    yuv = pix.startswith(("yuv", "nv", "gray"))
    full = pix.startswith(("yuvj", "gray")) or tag in ("pc", "jpeg")
    rng = "full" if full else "studio" if tag == "tv" else "unsaid" if yuv else None
    return dict(range=rng, tag=tag, matrix=s.get("color_space"), transfer=s.get("color_transfer"),
                primaries=s.get("color_primaries"), pix_fmt=pix or None, bits=bits, luma=bool(yuv and bits == 8),
                stretched=bool(yuv and not full))


def headroom_levels(declared):
    """The Levels of `Clip.headroom`'s picture: in the extracted frames' scale where the extraction stretches (Y 16 at
    0, 235 at 255, a code 255/219 wide), so that what the stretch cut survives, as -18.6 to 278.3; the codes as they
    are where it does not, or where there is no 8-bit luma to read them on (`Clip.headroom` is then the extracted grey)."""
    if declared.get("stretched") and declared.get("luma", True):
        k = 255.0 / (STUDIO[1] - STUDIO[0])
        return Levels(-STUDIO[0] * k, (255 - STUDIO[0]) * k, k)
    return EXTRACTED


class Clip:
    """Lossless frames of a clip (or of a frame window of it) on disk.

    workdir may be an existing dump made with `ffmpeg -vsync 0 <dir>/f%04d.png`
    (whole clip, numbered from 1); otherwise frames n0..n1 are extracted with
    their absolute numbers.

    extract=False opens the clip without extracting, for a caller that wants to
    show progress and offer a way out: a long clip is a minute or more of
    ffmpeg. `extracted()` says whether there is anything to do, `extract()`
    does it, `n_extracted()` counts."""

    END = "last_frame.json"     # where an extraction found the clip ending before its count: {video, bytes, last}

    def __init__(self, video, workdir=None, n0=None, n1=None, extract=True):
        self.video = Path(video)
        self.info = probe(video)
        self.fps = float(self.info["fps"])
        self.W, self.H = self.info["width"], self.info["height"]
        self.dir = Path(workdir) if workdir else storage.frames() / self.video.stem
        self.dir.mkdir(parents=True, exist_ok=True)
        total = self.info["frames"]
        known = self._known_end()
        self.total = min(total, known) if known else total
        self.n0, self.n1 = n0 or 1, min(n1 or self.total, self.total)
        self.pat = next((p for p in ("f%04d.png", "f%05d.png") if (self.dir / (p % self.n0)).exists()), "f%05d.png")
        if extract:
            self.extract()

    def _known_end(self):
        """The clip's last frame, where an extraction has found it before (and the file is the same size)."""
        try:
            d = json.loads((self.dir / self.END).read_text(encoding="utf-8"))
            return int(d["last"]) if int(d["bytes"]) == self.video.stat().st_size else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _ended_early(self):
        """After ffmpeg ran without error: if it stopped before the window's last frame, the clip ends there (a
        count from packets or the duration can be a frame or two long). The window ends at the last frame it gave,
        and that is kept beside the frames, so that the next Clip of this video does not take the window for an
        unfinished one and extract it again."""
        if (self.dir / (self.pat % self.n1)).exists():
            return
        last = self.n0 + self.n_extracted() - 1
        if self.n0 <= last < self.n1:
            self.n1 = self.total = last
            try:
                (self.dir / self.END).write_text(json.dumps({"video": self.video.name, "bytes": self.video.stat().st_size,
                                                             "last": last}), encoding="utf-8")
            except OSError:
                pass

    def extracted(self):
        """Whether every frame of the window is on disk. Not only its first and last: two windows of one clip
        extracted before, apart, leave this one's ends there and a gap between them (V_BIRD_020, 2026-10-20: frames
        240-249 missing between two partial extractions, read as lost frames)."""
        return self.n_extracted() == self.n1 - self.n0 + 1

    def n_extracted(self):
        """How many of the window's frames are on disk. ffmpeg writes them in order, so
        this counts up from n0 and stops at the first that is missing."""
        n = self.n0
        while n <= self.n1 and (self.dir / (self.pat % n)).exists():
            n += 1
        return n - self.n0

    def cost(self, n0=None, n1=None):
        """What having frames n0..n1 on disk will take, before anything is extracted:
        how many are not there yet, about how many bytes they will be, and how much room
        there is where they go. A lossless 1080p frame is most of a megabyte, so a whole
        clip is easily a gigabyte -- and where the temporary directory is a tmpfs, as it
        is on Fedora, that gigabyte is memory.

        The size is an estimate: from the frames already there if there are any, else
        0.12 of the raw size, which is the middle of what five 1080p sensor clips came
        to (0.09 to 0.14)."""
        n0, n1 = n0 or self.n0, n1 or self.n1
        pat = self.pat
        have = [p for p in (self.dir / (pat % n) for n in range(n0, n1 + 1)) if p.exists()]
        sample = have[:: max(1, len(have) // 20)]
        per = (sum(p.stat().st_size for p in sample) / len(sample)) if sample else 0.12 * self.W * self.H * 3
        missing = (n1 - n0 + 1) - len(have)
        return {"frames": n1 - n0 + 1, "missing": missing, "bytes": int(missing * per),
                "free": shutil.disk_usage(self.dir).free, "dir": str(self.dir), "in_memory": _is_tmpfs(self.dir)}

    def extract(self, stop=None):
        """Extract the window if it is not there. `stop` is polled while ffmpeg runs;
        if it turns true ffmpeg is ended and False comes back. What it had written
        is left behind: the last frame is missing, so the next run starts over."""
        if self.extracted():
            return True
        sel = f"select='between(n,{self.n0 - 1},{self.n1 - 1})'"
        # `-frames:v`: ffmpeg stops once the window's last frame is written. `select` alone lets it decode the rest of
        # the video to its end, frames it then drops (2026-11-18: PR113's frames 380-440 were 3.7 s of a 41-s case on
        # the card, most of it the 4,851 frames after 440). The files written are the same, byte for byte.
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(self.video), "-vf", sel, *every_frame(),
               "-frames:v", str(self.n1 - self.n0 + 1), "-start_number", str(self.n0), str(self.dir / self.pat)]
        if stop is None:
            subprocess.run(cmd, check=True)
            self._ended_early()
            return True
        p = subprocess.Popen(cmd)
        while p.poll() is None:
            if stop():
                p.terminate()
                p.wait()
                return False
            try:
                p.wait(timeout=0.1)
            except subprocess.TimeoutExpired:
                pass
        if p.returncode:
            raise subprocess.CalledProcessError(p.returncode, cmd)
        self._ended_early()
        return True

    def t(self, n):
        return (np.asarray(n) - 1) / self.fps

    def path(self, n):
        return self.dir / (self.pat % n)

    def rgb(self, n):
        return _load(str(self.path(n)))

    def rgb8(self, n):
        """Frame n as its file holds it, H x W x 3 bytes (`rgb8`): `rgb(n)` is this in float32. Not kept."""
        return rgb8(str(self.path(n)))

    def grey(self, n):
        return grey_of(self.rgb(n))

    # ---- the picture with its headroom (docs/method.md section 50) ----
    LUMA = "luma"       # the folder beside the frames that holds each frame's luma plane, its codes as the file has them

    @property
    def declared(self):
        return declared_levels(self.info)

    @property
    def headroom_levels(self):
        """The floor, ceiling and code step of `headroom`'s picture (clip.Levels)."""
        return headroom_levels(self.declared)

    def luma_path(self, n):
        return self.dir / self.LUMA / (self.pat % n)

    def extract_luma(self):
        """The window's luma planes (`extractplanes=y`: the codes as the file has them, nothing stretched or cut), as
        8-bit grey PNGs in `LUMA` beside the frames, where they are not there already. Written to a folder of this
        process's own and moved in frame by frame, so that a second process reading them never meets one half
        written. A second decode of the window: on 162 of PR135's frames at 1280x720, 14 s on one CPU and 43 MB, where
        the RGB frames are 61 MB (method section 50). False where the stream has no 8-bit luma plane."""
        if not self.declared["luma"]:
            return False
        have = self.dir / self.LUMA
        missing = [n for n in self.frames() if not self.luma_path(n).exists()]
        if not missing:
            return True
        a, b = missing[0], missing[-1]
        part = have / f".part-{os.getpid()}-{a}"
        part.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(self.video), "-vf",
                            f"select='between(n,{a - 1},{b - 1})',extractplanes=y", *every_frame(), "-pix_fmt", "gray",
                            "-frames:v", str(b - a + 1), "-start_number", str(a), str(part / self.pat)], check=True)
            for p in part.iterdir():
                os.replace(p, have / p.name)
        finally:
            shutil.rmtree(part, ignore_errors=True)
        return True

    def luma(self, n):
        """Frame n's luma plane as the file has it (H x W float32 codes, 0-255), or None where the stream has no 8-bit
        luma plane. Extracted with the rest of the window the first time one is asked for."""
        if not self.declared["luma"]:
            return None
        if not self.luma_path(n).exists():
            self.extract_luma()
        return _load_grey(str(self.luma_path(n)))

    def headroom(self, n):
        """Frame n's brightness with the headroom the extraction cuts kept: the luma in the extracted frames' scale (Y 16
        at 0 and 235 at 255, `headroom_levels`), so that a Y of 240 reads 260.8 where `grey` reads 255. Where the
        extraction stretches nothing (a full-range or RGB stream) it is `grey`. For a grey picture, which is most sensor
        video, it is `grey` wherever that is not cut; for a coloured one it weighs the channels as luma does
        (BT.601/709), not equally."""
        if not self.declared["stretched"] or not self.declared["luma"]:
            return self.grey(n)
        lv = self.headroom_levels
        return (self.luma(n) - STUDIO[0]) * np.float32(lv.step)

    def frames(self):
        return range(self.n0, self.n1 + 1)


def _is_tmpfs(path):
    """Is this directory held in memory? Linux only; elsewhere, not as far as we know."""
    try:
        mounts = [ln.split() for ln in Path("/proc/mounts").read_text().splitlines()]
    except OSError:
        return False
    path = Path(path).resolve()
    under = [(len(m[1]), m[2]) for m in mounts if len(m) > 2 and (path == Path(m[1]) or Path(m[1]) in path.parents)]
    return bool(under) and max(under)[1] == "tmpfs"


def cost_text(c):
    """A Clip.cost() for people, one sentence. The window's range chooser and the
    command line say the same thing."""
    if not c["missing"]:
        return f"All {c['frames']} frames are already saved as pictures, in {c['dir']}."
    gb = 1024.0 ** 3
    size = f"{c['bytes'] / gb:.1f} GB" if c["bytes"] >= 0.1 * gb else f"{c['bytes'] / 1024.0 ** 2:.0f} MB"
    text = (f"{c['missing']} of {c['frames']} frames still have to be saved as pictures, with nothing lost. This is done "
            f"once, and takes about {size} in {c['dir']}"
            + (", a folder that is kept in the computer's memory and not on its disk" if c["in_memory"] else "")
            + f" ({c['free'] / gb:.1f} GB free).")
    if c["bytes"] > 0.8 * c["free"]:
        text += " That is more than there is room for: choose a shorter part."
    return text


def grey_of(rgb):
    """The grey level of an H x W x 3 frame: (r + g + b) / 3, which is what `rgb.mean(2)` gives, bit
    for bit, for a float32 or float64 frame -- numpy reduces a three-long last axis slowly (61 ms a
    1080p frame against 11), and every stage reads every frame this way. Anything else (an integer
    frame, which `mean` would promote) takes `mean` itself."""
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype.kind != "f" or rgb.dtype.itemsize < 4:
        return rgb.mean(2)
    return (rgb[..., 0] + rgb[..., 1] + rgb[..., 2]) / 3


def chroma_of(rgb):
    """How far a frame's three channels lie apart, `rgb.max(2) - rgb.min(2)` (0 where it is grey),
    as three pairwise operations: the same numbers, exactly, in a fifteenth of the time."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)


def rgb8(path):
    """A frame's picture as its file holds it: H x W x 3 bytes. `_load` is this in float32 (`Clip.rgb`); Find's search
    on a graphics card (`propose`) sends these bytes to the card, a quarter the size of the floats, and makes them
    floats and grey there by the same arithmetic (`propose._grey_on`)."""
    return np.asarray(Image.open(path).convert("RGB"))


@lru_cache(maxsize=6)
def _load(path):
    a = rgb8(path).astype(np.float32)
    a.setflags(write=False)
    return a


@lru_cache(maxsize=6)
def _load_grey(path):
    a = np.asarray(Image.open(path).convert("L")).astype(np.float32)
    a.setflags(write=False)
    return a
