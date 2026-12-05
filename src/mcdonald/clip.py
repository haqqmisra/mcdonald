"""Opening a clip, and deciding where its results go.

Conventions the whole package depends on
- Frame numbers are ffmpeg's, 1-based: t = (n - 1) / fps.
- fps is an exact rational from ffprobe. Most sensor clips that present as
  "30 fps" are really 30000/1001, and a rounded 30 drifts a frame every ~33 s.
  Never round it, and never take it from a catalog column. It is the stream's
  r_frame_rate, except where that is the field rate (`frame_rate`), or where the
  frames' own timestamps say otherwise (`read_clock`: a phone clip that says 30
  and shows 25 a second). Where those steps are uneven, `Clip.fps` is a `Rate`
  and `Clip.t(n)` is frame n's own time.
- A shift (dx, dy) is where the content of frame a is found in frame b.
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
from collections import Counter, OrderedDict, namedtuple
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


# ---- the clock: when each frame is shown, and the rate the stages use (docs/method.md sections 100-101) ---------------
# The header's rate is a claim about the frames' times, and the container holds the times themselves: every packet's
# presentation timestamp. On every camera's and sensor's file in the data folder (850 videos, 2026-11-20) they agree to
# the time base's tick. A phone clip that went through an editing app and a messenger can say 30 a second while its
# frames come 25 times a second, four steps of 1/30 s and one of 2/30 s: four of the seven phone clips sent to the
# maintainer on 2026-11-20 do, and every px/s and Hz measured on them at 30 was 20 % high. The pictures of those four
# move as much across a doubled step as across a single one (the bright point's step 1.02-1.12 times, the picture's
# change 0.99-1.05 times): they are evenly spaced, and the clock's steps are its own rounding of them. A clock whose
# steps fall with no such pattern is the frames' own (a phone that slows in the dark), and the stages that can use each
# frame's time take it (`Rate`).
CLOCK_PERIOD = 60        # frames: the longest period a pattern of steps is named by (flicker's CADENCE_Q names a cadence's)
CLOCK_SPACINGS = 3       # spacings of the long steps, at least, before they are called a rhythm (four long steps)
_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def _rate_said(fr):
    """A rate in words: a whole number as it is, else to two decimals (30000/1001 is 29.97)."""
    fr = Fraction(fr)
    return str(fr.numerator) if fr.denominator == 1 else f"{float(fr):.2f}".rstrip("0").rstrip(".")


def _count_said(k):
    return _WORDS[k] if 0 <= k < len(_WORDS) else str(k)


def _clock_ticks(video):
    """The frames' presentation timestamps, sorted (the order they are shown in), in the time base's ticks, as the
    container holds them (`_timestamps`: read without decoding, an edit list's discarded packets left out, kept for the
    process), or None where they cannot be read or two share one."""
    key = _identity(video)
    pk = _timestamps(key[0], key) if key else None
    return None if pk is None else pk[0]


def _step_groups(steps):
    """The step lengths (ticks) in groups, each length within one tick of the next in its group: [(least, most, count)]
    -- a time base that cannot hold the step exactly writes it a tick either way (33 and 34 ms for 1/29.97 s)."""
    out = []
    for v, c in sorted(Counter(steps).items()):
        if out and v - out[-1][1] <= 1:
            out[-1] = (out[-1][0], v, out[-1][2] + c)
        else:
            out.append((v, v, c))
    return out


def _period(w):
    """The least q up to CLOCK_PERIOD at which the word w repeats itself exactly, or None."""
    n = len(w)
    return next((q for q in range(1, min(CLOCK_PERIOD, n - 1) + 1) if w[q:] == w[:n - q]), None)


def read_clock(video, stream, frames, header=None, header_note=None):
    """The frames' clock against the header's rate: when each frame is shown, and the rate every stage is to use.

    {kind, header, mean, rate, frames, span_s, steps, period, said, note}. `kind`:
      "unread"  the timestamps do not name the frames (a packet without one, two sharing one, or as many packets as
                frames not, as on the 2007 copy of FLIR1): the header's rate, as before;
      "even"    every frame within one tick of the time base of where an even rate puts it: the header's where it holds
                (every video in the data folder), else the frames' own even rate;
      "rounded" an even rate laid on a coarser clock: two lengths of step, the longer coming in a regular rhythm (its
                spacings one length or two lengths a frame apart, CLOCK_SPACINGS of them at least). The frames are taken
                as evenly spaced at their own rate, the clock's rounding of them left out;
      "uneven"  any other: the frames' own times are kept, and `Clip.fps` carries them (`Rate`).
    `rate` (an exact fraction, as a string) is the header's, unless the header's rate puts the last frame more than half
    a frame from its own time: then it is the frames' -- over the whole periods of a "rounded" pattern that repeats
    exactly (25 on a 30-a-second clock, four steps of 1/30 s and one of 2/30 s, is 25 exactly), else their mean,
    (frames - 1) over the time from the first to the last. `mean` is that mean, `steps` the commonest steps [ms, count],
    `period` the pattern's in frames, `said` the pattern in words, and `note` why the rate is not the header's, or None.
    `header`/`header_note`: `frame_rate`'s, read here when not given."""
    if header is None:
        header, header_note = frame_rate(stream)
    out = dict(kind="unread", header=str(header) if header else None, mean=None, rate=str(header) if header else None,
               frames=int(frames or 0), span_s=None, steps=None, period=None, said=None, note=header_note)
    tb = _fraction(stream.get("time_base"))
    pts = _clock_ticks(video) if header and tb else None
    if pts is None or len(pts) != frames or len(pts) < 3:
        return out
    ticks = [p - pts[0] for p in pts]
    n, last = len(ticks), ticks[-1]
    hp, hq, ta, tbb = header.numerator, header.denominator, tb.numerator, tb.denominator
    # within a tick of (i / header) seconds, in integers: |t a p - i q b| <= p a
    if all(abs(t * ta * hp - i * hq * tbb) <= hp * ta for i, t in enumerate(ticks)):
        return dict(out, kind="even", mean=str(Fraction(n - 1) / (last * tb)) if last else None, span_s=float(last * tb),
                    steps=[[round(float(s * tb) * 1000, 3), c] for s, c in Counter(b - a for a, b in zip(ticks, ticks[1:])).most_common(4)])
    span = last * tb
    mean = Fraction(n - 1) / span
    steps = [b - a for a, b in zip(ticks, ticks[1:])]
    ms = lambda s: float(s * tb) * 1000
    common = [[round(ms(s), 3), c] for s, c in Counter(steps).most_common(4)]
    differs = abs((n - 1) - span * header) > Fraction(1, 2)          # the header's rate misplaces the last frame by over half a frame
    out.update(mean=str(mean), span_s=float(span), steps=common)
    H = _rate_said(header)
    groups = _step_groups(steps)
    if len(groups) == 1 and groups[0][1] - groups[0][0] <= 1 and all(abs(t * (n - 1) - i * last) <= n - 1 for i, t in enumerate(ticks)):
        rate = mean if differs else header
        R = _rate_said(rate)
        said = f"every step {ms(groups[0][0]):.0f} ms, {R} frames a second"
        return dict(out, kind="even", rate=str(rate), said=said,
                    note=(f"the header says {H} a second, but the frames' own times step evenly, {R} times a second, and "
                          f"{R} is the rate used" if differs else header_note))
    if len(groups) == 2 and all(g[1] - g[0] <= 1 for g in groups) and groups[1][0] <= 2 * groups[0][1] + 1:
        w = [int(s >= groups[1][0]) for s in steps]
        at = [i for i, v in enumerate(w) if v]
        gaps = [b - a for a, b in zip(at, at[1:])]
        # ... and no longer a run at either end than between them: a clock that slows half way through is no rhythm
        if len(gaps) >= CLOCK_SPACINGS and max(gaps) - min(gaps) <= 1 and at[0] < max(gaps) and len(w) - 1 - at[-1] < max(gaps):
            q = _period(w)
            exact = q is not None and all(g[0] == g[1] for g in groups)
            rate = (Fraction(q) / (sum(steps[:q]) * tb) if exact else mean) if differs else header
            R = _rate_said(rate)
            a, b = groups[0][0], groups[1][0]
            g = math.gcd(a, b)
            G = 1 / (g * tb)
            if exact and G.denominator == 1:
                m = sum(w[:q])
                pattern = (f"{_count_said(q - m)} step{'s' if q - m != 1 else ''} of {a // g}/{G} s and "
                           f"{_count_said(m)} of {b // g}/{G} s")
                clock = f"a clock that ticks {G} times a second"
            else:
                pattern = (f"steps of {ms(a):.0f} and {ms(b):.0f} ms, the longer one every "
                           + (f"{min(gaps)}" if min(gaps) == max(gaps) else f"{min(gaps)} or {max(gaps)}") + " frames")
                clock = "a coarser clock"
            said = f"{pattern}: {R} frames a second on {clock}"
            return dict(out, kind="rounded", rate=str(rate), period=q, said=said,
                        note=(f"the header says {H} a second, but the frames' own times come in {pattern}. That is {R} "
                              f"frames a second on {clock}, and {R} is the rate used" if differs else header_note))
    rate = mean if differs else header
    R = _rate_said(rate)
    lo, hi = min(steps), max(steps)
    said = f"steps that vary from {ms(lo):.0f} to {ms(hi):.0f} ms, {_rate_said(mean)} frames a second on average"
    return dict(out, kind="uneven", rate=str(rate), said=said,
                note=(f"the steps between the frames' own times vary, from {ms(lo):.0f} to {ms(hi):.0f} ms. "
                      + (f"The header says {H} a second, and their mean rate, {R}, is the rate used"
                         if differs else f"Their mean rate is the header's {H}, the rate used")
                      + "; a track's speed is read on each frame's own time"))


def frame_times(video, info):
    """Each frame's own presentation time in seconds from the first frame's, in the order they are shown (frame n at
    [n - 1]; float64), where the clock `info["clock"]` read them (`read_clock`); else None."""
    clock = (info or {}).get("clock") or {}
    if clock.get("kind") in (None, "unread"):
        return None
    pts = _clock_ticks(video)
    tb = _fraction(info["stream"].get("time_base"))
    if pts is None or tb is None or len(pts) != clock["frames"]:
        return None
    return np.array([p - pts[0] for p in pts], float) * float(tb)


class Rate(float):
    """A frame rate that also knows when each frame was shown: `Clip.fps` on a clock whose steps are uneven
    (`read_clock`, kind "uneven"). As a number it is the rate the stages use, so every `(n - 1) / fps` and `float(fps)`
    reads as it did, right on average; `at(n)` is frame n's own time in seconds from the first frame's, for a stage that
    can use it (`seconds`: the track's rates, `Clip.t`). A frame before the first or past the last is placed at the rate
    from the nearer end. Pickled with its times, so that a pool's worker has them too."""

    def __new__(cls, rate, times):
        self = super().__new__(cls, float(rate))
        self.times = np.array(times, float)
        self.times.setflags(write=False)
        return self

    def __reduce__(self):
        return Rate, (float(self), self.times)

    def at(self, n):
        n = np.asarray(n, float)
        T, last = self.times, len(self.times)
        inside = np.interp(n, np.arange(1, last + 1, dtype=float), T)
        return np.where(n < 1, T[0] + (n - 1) / float(self), np.where(n > last, T[-1] + (n - last) / float(self), inside))


def seconds(fps, frames):
    """The frames' times in seconds from frame 1: each frame's own where `fps` knows them (a `Rate`), else (n - 1) / fps,
    the arithmetic every stage used before, to the bit."""
    at = getattr(fps, "at", None)
    if at is not None:
        return at(frames)
    return (np.asarray(frames, float) - 1) / float(fps)


def time_of(clip, n):
    """Frame n's time in seconds from the first frame as a float, for a label or a field: `clip.t(n)` (each frame's own on
    an uneven clock), or (n - 1) / fps for something clip-like that has no `t`."""
    t = getattr(clip, "t", None)
    return float(t(n)) if callable(t) else (n - 1) / clip.fps


# ---- the pictures' own rate, from the frames that repeat the one before (docs/method.md section 100) -------------------
# A phone filming 24 pictures a second in the dark, made into 25 by an editor, repeats one picture a second: frames 16,
# 41, 66, 90, ... of clip A. integrity's survey finds the repeats (`forensics.repeats`); where they fall one in P, in a
# rhythm, the frames hold rate (1 - 1/P) different pictures a second. Holds of a tenth of the frames or more are
# `flicker.cadence`'s to read, by the word's balance; this reads the sparser ones, which that balance cannot tell from
# chance (a window of 12 frames holds none or one either way).
RHYTHM_LEAST = 10        # frames: the shortest period read here (a tenth held; flicker's HELD_MIN and its cadence above it)
RHYTHM_MIN = 5           # repeats on the rhythm, at least
RHYTHM_SHARE = 0.8       # and this share of the repeats found on it, a misread frame or two allowed
RHYTHM_FOUND = 0.6       # and this share of the rhythm's places found repeated: the detector misses some (5 of 19 on clip A)


def picture_rate(repeats, n0, n1, rate):
    """The pictures' own rate from the frames that repeat the one before (`forensics.repeats`, frames n0..n1 of a clip
    at `rate` frames a second): where they keep to a rhythm -- RHYTHM_SHARE of them within a frame of every P-th frame
    (a line fitted to them, P from RHYTHM_LEAST to CLOCK_PERIOD frames), RHYTHM_MIN at least, and RHYTHM_FOUND of the
    line's places found repeated -- {every (P), phase, on, repeats, places, pictures (rate (1 - 1/P), a second), said};
    else None. The false alarms of the rule on repeats at random are measured in method section 100."""
    reps = sorted({int(r) for r in repeats if n0 <= r <= n1})
    m = len(reps)
    if m < RHYTHM_MIN:
        return None
    r = np.array(reps, float)
    middle = float(np.median(np.diff(r)))           # a period's gap, where most of the rhythm's repeats are found
    if not RHYTHM_LEAST - 1.5 <= middle <= CLOCK_PERIOD + 1.5:
        return None
    best = None
    diff = r[None, :] - r[:, None]                  # each repeat against each other one taken as the rhythm's phase
    for P in np.arange(middle + 1.5, middle - 1.5, -0.01):     # the longest period first: half of one fits as many
        d = diff / P
        hits = (np.abs(d - np.round(d)) * P <= 1.0).sum(1)
        i = int(np.argmax(hits))
        if best is None or hits[i] > best[0]:
            best = (int(hits[i]), float(P), float(r[i]))
    if best[0] < max(RHYTHM_MIN, RHYTHM_SHARE * m):
        return None
    _, P, phase = best
    d = (r - phase) / P
    on = np.abs(d - np.round(d)) * P <= 1.0
    k = np.round(d[on])
    if np.ptp(k) > 0:
        P, phase = (float(v) for v in np.polyfit(k, r[on], 1))      # the line through the repeats on it
    if not RHYTHM_LEAST <= P <= CLOCK_PERIOD:
        return None
    places = int(np.floor((n1 - phase) / P) - np.ceil((n0 + 1 - phase) / P) + 1)   # frame n0 is never read as a repeat
    if places <= 0 or on.sum() < RHYTHM_FOUND * places:
        return None
    pictures = float(rate) * (1.0 - 1.0 / P)
    said = (f"one frame in {P:.0f} repeats the picture before it, in a regular rhythm: "
            f"about {pictures:.0f} different pictures a second")
    return dict(every=round(float(P), 2), phase=round(float(phase), 2), on=int(on.sum()), repeats=m, places=places,
                pictures=round(pictures, 2), said=said)


def rotation(stream):
    """The turn the container asks a player to give the frames before showing them, in degrees (0, 90, 180 or 270).
    A phone held upright codes its frames on their side and writes a display matrix beside them (ffprobe's side
    data `rotation`: -90 on an iPhone held upright, clip W); files from before ffmpeg 5 carry the tag `rotate`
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
    side (1.78 times too many pixels a degree on clip W)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video)],
                       capture_output=True, encoding="utf-8", errors="replace")
    d = json.loads(r.stdout or "{}") if r.returncode == 0 else {}
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    if v is None:
        why = (r.stderr.strip().splitlines() or ["there is no video stream in it"])[-1]
        raise NotAVideo(f"{Path(video).name} is not a video ffmpeg can read: {why}")
    fps, fps_note = frame_rate(v)
    frames, frames_from = frame_count(video, v, d["format"], fps)
    # the frames' own clock (`read_clock`): the rate is the header's wherever its steps hold to it, as on every video in the
    # data folder; on a clip whose frames come at another rate, theirs, with a note that says why
    clock = read_clock(video, v, frames, fps, fps_note)
    if clock["rate"] is not None and Fraction(clock["rate"]) != fps:
        fps, fps_note = Fraction(clock["rate"]), clock["note"]
    elif clock["kind"] == "uneven":
        fps_note = clock["note"]
    cw, ch = int(v["width"]), int(v["height"])
    rot = rotation(v)
    w, h = (ch, cw) if turned_on_its_side(rot) else (cw, ch)
    return {"width": w, "height": h, "coded_width": cw, "coded_height": ch,
            "rotation": int(round(rot)) % 360 if rot is not None else 0,
            "fps": fps, "fps_note": fps_note, "nb_frames": int(v.get("nb_frames", 0) or 0),
            "frames": frames, "frames_from": frames_from,
            "duration": float(d["format"].get("duration", 0)), "format": d["format"], "stream": v,
            "streams": d["streams"], "clock": clock}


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


# ---- a window far into its video, decoded from the key frame before it (docs/method.md section 86) ----
# Frame n is the n-th frame the decoder gives from the video's first: select's own count. Selecting a window n0..n1 by
# that count decodes every frame before n0 too, and drops it (PR44's frames 7980-8400: 6 of the extraction's 8 s).
# Every extraction by select now also has ffmpeg print each frame it decodes, its count and its timestamp, from the
# filter graph itself (`_PRINT`, before select: free), and that numbering of the video is kept -- for the process, and
# in the frames folder for the next (`numbering`). A later window is decoded from a key frame whose number the
# numbering gives (`Clip._seek`): ffmpeg starts at it (`-noaccurate_seek -ss` to its own timestamp, the stream's
# timestamps kept with `-copyts`), prints every frame it decodes, and writes the frames whose timestamps are frames
# n0..n1's (select by pts). The files are moved in only where every frame decoded from the key frame on is
# the numbering's next, in order -- the numbered ones by their timestamps, the ones past its end each the container's
# next packet, so that none was dropped or added -- what was written is exactly frames n0..n1, and ffmpeg said
# nothing. Anything else, and the window is extracted by select, as before. A frame is named by its timestamp only
# where they are whole numbers that rise from each frame to the next; never by a time computed from the frame rate,
# which a variable rate or an edit list moves.
SEEKS = {("mov,mp4,m4a,3gp,3g2,mj2", "h264"), ("mov,mp4,m4a,3gp,3g2,mj2", "hevc"),
         ("matroska,webm", "h264"), ("matroska,webm", "ffv1")}   # (container, codec): what a seek was held on, to the byte
NUMBERINGS = 8                  # videos whose numbering the process keeps, the latest
NUMBERING = "numbering"         # the folder beside a window's frames where each video's numbering is kept
_numberings = OrderedDict()     # (path, bytes, modified) -> (pts of frame 1, of frame 2, ...), as decoded from the first
_numberings_lock = threading.Lock()
_unheld = set()                 # the videos (identities) a seek did not hold on in this process: not tried again
_KEY = "mcdonald"               # the frame metadata the print filter adds and prints by
_PRINT = f"metadata=mode=add:key={_KEY}:value=1,metadata=mode=print:key={_KEY}:file=pipe\\\\:1"


@lru_cache(maxsize=1)
def _printing():
    """Whether this ffmpeg's metadata filter can print to a file (`file`, since ffmpeg 3.2): where it cannot, no numbering
    is kept and every window is extracted by select."""
    try:
        h = subprocess.run(["ffmpeg", "-hide_banner", "-h", "filter=metadata"], capture_output=True, encoding="utf-8", errors="replace").stdout
    except OSError:
        return False
    return re.search(r"^\s*file\b", h, re.M) is not None


def _identity(video):
    """The video's path, bytes and time of change: a numbering is kept under it, so that another file at the same path is
    numbered again."""
    p = Path(video)
    try:
        s = p.stat()
        return str(p.resolve()), s.st_size, s.st_mtime_ns
    except OSError:
        return None


def _printed(text, key=_KEY):
    """The timestamps a print filter of `key` printed, frame by frame in the order it saw them, or None where they cannot
    name frames: a frame without one, a count out of step, or a timestamp that does not rise from each frame to the
    next."""
    pts, lines = [], text.splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith("frame:") and i + 1 < len(lines) and lines[i + 1].startswith(key + "="):
            m = re.match(r"frame:(\d+)\s+pts:(-?\d+)\s", ln + " ")
            if m is None or int(m.group(1)) != len(pts):
                return None
            pts.append(int(m.group(2)))
    return pts if all(b > a for a, b in zip(pts, pts[1:])) else None


def _numbering_file(folder, video):
    """Where a video's numbering is kept in a frames folder: a suffix that a shared case file does not take in."""
    return Path(folder) / NUMBERING / f"{Path(video).name}.numbering"


def _read_numbering(folder, key):
    """The numbering kept in `folder` for the video whose identity is `key`, or None (none there, another file's, or not
    whole). Kept as its first timestamp and the steps between, each with how many times it repeats."""
    try:
        lines = _numbering_file(folder, key[0]).read_text(encoding="utf-8").splitlines()
        head = json.loads(lines[0])
        if head.get("format") != "mcdonald-numbering/1" or [head.get("path"), head.get("bytes"), head.get("modified")] != list(key):
            return None
        pts = [int(lines[1])]
        for ln in lines[2:]:
            step, times = (int(x) for x in ln.split())
            last = pts[-1]
            pts.extend(last + step * (i + 1) for i in range(times))
        return tuple(pts) if len(pts) == head.get("frames") and all(b > a for a, b in zip(pts, pts[1:])) else None
    except (OSError, ValueError, IndexError, TypeError, AttributeError):
        return None


def _write_numbering(folder, key, pts):
    """Keep the numbering in `folder` for the next process (written whole, then put in place)."""
    f = _numbering_file(folder, key[0])
    rows, i = [str(pts[0])], 1
    while i < len(pts):
        step, j = pts[i] - pts[i - 1], i
        while j < len(pts) and pts[j] - pts[j - 1] == step:
            j += 1
        rows.append(f"{step} {j - i}")
        i = j
    head = json.dumps({"format": "mcdonald-numbering/1", "video": Path(key[0]).name, "path": key[0], "bytes": key[1],
                       "modified": key[2], "frames": len(pts)})
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f"{f.name}.{os.getpid()}-{threading.get_ident()}")
        tmp.write_text("\n".join([head] + rows) + "\n", encoding="utf-8")
        os.replace(tmp, f)
    except OSError:
        pass


def numbering(video, folder=None):
    """The timestamps (pts, in the stream's time base) of frames 1, 2, ... of the video as far as they are known decoded
    from the first -- by this process, or by an earlier one that kept them in `folder` -- or None."""
    key = _identity(video)
    if key is None:
        return None
    with _numberings_lock:
        got = _numberings.get(key)
    if folder is not None:
        disk = _read_numbering(folder, key)
        if disk is not None and (got is None or len(disk) > len(got)):
            got = _keep_numbering(video, disk)
    return got


def _keep_numbering(video, pts, folder=None):
    """Keep `pts` (frames 1, 2, ... from the first) as the video's numbering, and in `folder` where it is given: the
    longer of it and what was kept, where the two agree on every frame both have; neither where they do not. Returns
    the numbering kept."""
    key = _identity(video)
    if not pts or key is None:
        return None
    pts = tuple(pts)
    with _numberings_lock:
        old = _numberings.pop(key, None)
        if old is not None:
            short, long_ = sorted((old, pts), key=len)
            if long_[:len(short)] != short:
                return None
            pts = long_
        _numberings[key] = pts
        while len(_numberings) > NUMBERINGS:
            _numberings.popitem(last=False)
    if folder is not None and len(pts) > len(_read_numbering(folder, key) or ()):
        _write_numbering(folder, key, pts)
    return pts


@lru_cache(maxsize=8)
def _timestamps(path, key):
    """(the timestamps of the video stream's packets, sorted; those of its key frames) as the container holds them --
    read without decoding, about a tenth of a second -- or None where one has no timestamp, two share one, or ffprobe
    cannot read them. A packet the container says to discard (an edit list's) is left out, as the decoder leaves out its
    frame."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts,flags", "-of", "csv=p=0", path],
                       capture_output=True, encoding="utf-8", errors="replace")
    pts, keys = [], set()
    for ln in r.stdout.splitlines():
        a = ln.strip().split(",")
        if len(a) < 2 or "D" in a[1]:
            continue
        try:
            p = int(a[0])
        except ValueError:
            return None
        pts.append(p)
        if "K" in a[1]:
            keys.add(p)
    pts.sort()
    if r.returncode or not pts or any(b == a for a, b in zip(pts, pts[1:])):
        return None
    return tuple(pts), frozenset(keys)


ENDED_WITHIN = 5.0      # s: how long a stopped ffmpeg's output is waited for to close, once it is ended (`_ffmpeg`)


def end(p, hard=False):
    """End the process `p` -- ffmpeg, ffprobe, ffplay -- and, on Windows, every process it started. Chocolatey's ffmpeg.exe
    (the GitHub Windows runner's) is a shim: a small program that starts the real ffmpeg.exe as a child of its own and
    waits for it. Ending the shim alone (`terminate`, `kill`: TerminateProcess) left that child running to the end of its
    work (docs/method.md section 138: all 600 frames of a stopped window saved, IDEAS WG1). `taskkill /T` ends the tree:
    the shim and what it started. Elsewhere a program found on the PATH is the program itself, or a script that `exec`s
    it, and is sent SIGTERM as before (SIGKILL where `hard`)."""
    if p.poll() is not None:
        return
    if sys.platform == "win32":
        taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
        try:
            subprocess.run([str(taskkill), "/F", "/T", "/PID", str(p.pid)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            pass                                  # no taskkill: the process alone, as before
        if p.poll() is not None:
            return
    if hard:
        p.kill()
    else:
        p.terminate()


def _ffmpeg(cmd, stop=None, err=False):
    """Run ffmpeg: (its exit code, its standard output, its standard error where `err` -- else that goes where this
    process's does), or None where `stop` said yes while it ran, and it was ended (`end`: with whatever it started).
    Its output is then waited for to close for ENDED_WITHIN s at most: a process it started that outlived it holds the
    output open, and the stop is not to wait for that one's end (section 138)."""
    pipe_err = subprocess.PIPE if err else None
    if stop is not None and stop():
        return None
    if stop is None:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=pipe_err, encoding="utf-8", errors="replace")
        return r.returncode, r.stdout or "", r.stderr or ""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=pipe_err, encoding="utf-8", errors="replace")
    try:
        while True:
            try:
                out, e = p.communicate(timeout=0.1)
                return p.returncode, out or "", e or ""
            except subprocess.TimeoutExpired:      # asked again: communicate keeps what it has read so far
                if stop():
                    end(p)
                    try:
                        p.communicate(timeout=ENDED_WITHIN)
                    except subprocess.TimeoutExpired:
                        pass
                    return None
    finally:
        if p.poll() is None:
            end(p, hard=True)
            p.wait()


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
        if self.info["clock"]["kind"] == "uneven":           # the frames' own times, for the stages that can use them
            own = frame_times(self.video, self.info)
            self.fps = Rate(self.info["fps"], own) if own is not None else self.fps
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

    how = None      # how the last window was extracted: "seek", or "select" and why (section 86's count)

    def extract(self, stop=None):
        """Extract the window if it is not there. `stop` is polled while ffmpeg runs;
        if it turns true ffmpeg is ended and False comes back. What it had written
        is left behind: the last frame is missing, so the next run starts over.

        From the key frame before the window where its frames are numbered already and the seek holds (`_seek`), else
        by select from the first frame, as before."""
        if self.extracted():
            return True
        done = self._seek(self.n0, self.n1, self.dir, stop=stop)
        if done is not None:
            return done
        sel = f"select='between(n,{self.n0 - 1},{self.n1 - 1})'"
        # `-frames:v`: ffmpeg stops once the window's last frame is written. `select` alone lets it decode the rest of
        # the video to its end, frames it then drops (2026-11-18: PR113's frames 380-440 were 3.7 s of a 41-s case on
        # the card, most of it the 4,851 frames after 440). The files written are the same, byte for byte.
        # `_PRINT` before select prints every frame decoded, for the numbering a later window seeks by (section 86): only
        # where a seek was held on such a video; elsewhere the command is what it was.
        printing = self._unseekable() is None
        cmd = ["ffmpeg", "-v", "error", "-y", *(["-copyts"] if printing else []), "-i", str(self.video),
               "-vf", f"{_PRINT},{sel}" if printing else sel, *every_frame(),
               "-frames:v", str(self.n1 - self.n0 + 1), "-start_number", str(self.n0), str(self.dir / self.pat)]
        got = _ffmpeg(cmd, stop)
        if got is None:
            return False
        if got[0]:
            raise subprocess.CalledProcessError(got[0], cmd)
        if printing:
            _keep_numbering(self.video, _printed(got[1]), self.dir)
        self._ended_early()
        return True

    def _unseekable(self):
        """Why this video's windows are not sought, or None: a container and codec a seek was not held on, or more than
        one video stream."""
        fmt, st = self.info["format"], self.info["stream"]
        if (fmt.get("format_name"), st.get("codec_name")) not in SEEKS:
            return f"{st.get('codec_name')} in {fmt.get('format_name')}, which a seek was not held on"
        if sum(s.get("codec_type") == "video" for s in self.info["streams"]) != 1:
            return "more than one video stream"
        if not _printing():
            return "this ffmpeg cannot print the frames it decodes"
        return None

    def _plan(self, n0, n1):
        """(the timestamps of frames 1, 2, ... as far as they can be checked, the number of the key frame to decode from)
        for a seek to n0..n1, or (None, why). The numbering decoded from the first frame (`numbering`), and past its end
        the container's packets in order, where its frames are the container's first packets, every one -- what the
        seek's own decoding then has to bear out; the key frame the last at or before n0 that the numbering names, so
        that its number is known."""
        key = _identity(self.video)
        if key in _unheld:
            return None, "a seek did not hold on this video earlier in this process"
        known = numbering(self.video, self.dir)
        if not known:
            return None, "its frames are not numbered yet"
        pk = _timestamps(key[0], key) if key else None
        if pk is None:
            return None, "the container's packets cannot be read, or two share a timestamp"
        full, keys = pk
        frames = full if full[:len(known)] == known else known
        if n1 > len(frames):
            return None, "its frames are numbered only to " + str(len(known))
        k = next((j for j in range(min(n0, len(known)), 0, -1) if frames[j - 1] in keys), None)
        if k is None or k == 1:
            return None, "the key frame before it that is numbered is the first frame"
        return frames, k

    def _seek(self, n0, n1, dest, then=None, outs=(), stop=None):
        """Frames n0..n1 into `dest` (named as `pat` names them), decoded from a numbered key frame at or before n0
        (section 86): True, or False where `stop` said so, or None where it was not done -- the video is not one a seek
        was held on, no key frame before n0 is numbered, or what ffmpeg decoded was not the numbering's frames, in order,
        every one -- and select must do it. `then`: filters after the frames are chosen; `outs`: ffmpeg's output
        options."""
        why = "it starts at the first frame" if n0 <= 1 else self._unseekable()
        frames, k = (None, why) if why else self._plan(n0, n1)
        tb = Fraction(self.info["stream"].get("time_base") or "0")
        if frames is not None and tb <= 0:
            frames, k = None, "no time base"
        if frames is None:
            self.how = f"select ({k})"
            return None
        start = _fraction(self.info["format"].get("start_time") or "0") or Fraction(0)
        # ffmpeg seeks to its -ss plus the file's start time, to the key frame at or before it: here the key frame's own
        # timestamp, a microsecond up at most, so that it is not passed over for the one before it
        us = max(0, math.ceil(frames[k - 1] * tb * 10 ** 6) - round(start * 10 ** 6))
        sel = f"{_PRINT},select='between(pts,{frames[n0 - 1]}-0.5,{frames[n1 - 1]}+0.5)'" + (f",{then}" if then else "")
        part = Path(dest) / f".seek-{os.getpid()}-{threading.get_ident()}-{n0}"
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-noaccurate_seek", "-ss", f"{us // 10 ** 6}.{us % 10 ** 6:06d}", "-copyts",
               "-i", str(self.video), "-vf", sel, *every_frame(), *outs, "-frames:v", str(n1 - n0 + 1), "-start_number", str(n0),
               str(part / self.pat)]
        try:
            part.mkdir(parents=True, exist_ok=True)
            got = _ffmpeg(cmd, stop, err=True)
            if got is None:
                self.how = "seek (stopped)"
                return False
            # every frame decoded from the key frame k on is the numbering's next: those before k are not used
            decoded = [p for p in (_printed(got[1]) or ()) if p >= frames[k - 1]]
            names = {p.name for p in part.iterdir()}
            if (got[0] or got[2].strip() or len(decoded) < n1 - k + 1 or tuple(decoded) != frames[k - 1:k - 1 + len(decoded)]
                    or names != {self.pat % n for n in range(n0, n1 + 1)}):
                self.how = "select (the seek did not give exactly these frames)"
                with _numberings_lock:
                    _unheld.add(_identity(self.video))
                return None
            for n in range(n0, n1 + 1):
                os.replace(part / (self.pat % n), Path(dest) / (self.pat % n))
            _keep_numbering(self.video, frames[:k - 1 + len(decoded)], self.dir)     # borne out to here
            self.how = "seek"
            return True
        except OSError as e:
            self.how = f"select (the seek failed: {e})"
            return None
        finally:
            shutil.rmtree(part, ignore_errors=True)

    def t(self, n):
        """Frame n's time in seconds from the clip's first frame: its own where the clock is uneven (`Rate`), else
        (n - 1) / fps."""
        at = getattr(self.fps, "at", None)
        if at is not None:
            return at(n)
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
            if self._seek(a, b, part, "extractplanes=y", ("-pix_fmt", "gray")) is None:   # from the key frame before a (section 86)
                printing = self._unseekable() is None
                cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", *(["-copyts"] if printing else []), "-i", str(self.video), "-vf",
                       (f"{_PRINT}," if printing else "") + f"select='between(n,{a - 1},{b - 1})',extractplanes=y", *every_frame(),
                       "-pix_fmt", "gray", "-frames:v", str(b - a + 1), "-start_number", str(a), str(part / self.pat)]
                got = _ffmpeg(cmd)
                if got[0]:
                    raise subprocess.CalledProcessError(got[0], cmd)
                if printing:
                    _keep_numbering(self.video, _printed(got[1]), self.dir)
            for p in part.iterdir():
                if p.is_file():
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
