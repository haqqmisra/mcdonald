"""`mcdonald redact` -- black out parts of a video and change nothing else; and `--check`, which says exactly what a
copy of a video changed.

A video released to the public often needs part of its picture hidden: a block of the sensor's data, a place name, a
face. Hiding them needs only those pixels changed. The released UAP videos show far more change than that. Many were
drawn again on a 33-ms frame clock, and the sound of some was decoded, cut into 20-s pieces, resampled and encoded
again, as a presentation's video export does (the `mcdonald audio` paper). None of that is needed to hide a box.

This command makes the smallest change a redaction needs:

- **The boxes, filled solid.** Each box is filled with black in every plane of the picture. It is never blurred or
  pixelated, which can leave what was hidden readable. A box is given in pixels, for the whole video or a span of
  frames, or it follows a track (`--track`).
- **Nothing else in the picture.** The frames are encoded again losslessly, so every pixel outside the boxes keeps
  the original's value exactly. The file is larger: lossless coding keeps the sensor's noise.
- **Every frame keeps its time.** No frame is added, dropped or moved. The number of frames and each frame's time stamp
  are the original's, however unevenly the frames are spaced (a missing frame, a phone's variable rate). An MP4's movie
  clock is set so that every stream's start is exact on it, since ffmpeg's 1-ms default moves a picture that starts off
  a whole millisecond; a copy goes into Matroska where the original's container keeps no frame times (a WMV), and an
  FFV1 copy of an MP4 into QuickTime, whose clock is the original's.
- **The sound, bit for bit.** Every other stream (sound, subtitles, data) is copied, not encoded again. To hide a
  span of the sound, such as a voice, `--tone` replaces only the coded sound frames that cover it, in place, with a
  steady tone, and `--mute` with silence; `all` in place of the span takes the whole sound. A tone tells a listener
  that something was redacted, where silence can pass for a quiet moment of the recording: the forensic guideline's
  advice (SWGDE 18-M-001, section 9). The tone is near 1000 Hz at a tenth of full scale; in a span longer than 3 s it
  falls to a quarter of that between the span's first and last half second.
- **Everything else, listed.** It says what else the file carries (metadata tags such as a location, a data stream,
  chapters), because a redaction can leak there. It leaves out what `--drop` names: a stream, `place` (a location in
  the tags), `tags` (every tag of the content), `tag:NAME` (one tag) or `chapters`. A thumbnail picture is always left
  out, because it is a frame of the unredacted video. Every tag not left out is kept, including two that ffmpeg's MP4
  writer would drop: a creation time of exactly 1970-01-01T00:00:00 and a QuickTime file's own keys.
- **A note to release beside it.** The record (`_redaction.json`) and a note in plain words (`_redaction_note.txt`)
  give the boxes, what was left out, the tools, the check's findings, each file's SHA-256 and, with `--note`, what was
  redacted in the person's own words. Both name files only, never the folders they were in, and name what else the file
  carries without its values, so that they can go out with the copy.
- **A copy for viewing, if asked.** The lossless copy is about ten times the original's size, and the players built
  into Windows and macOS may not play it (lossless H.264 is the High 4:4:4 Predictive profile). `--viewing-copy` also
  writes `_redacted_viewing_copy.mp4`: H.264 at CRF 18, each frame at its own time, labelled in its name and its tags
  as a viewing copy, smaller and not exact.

Then it checks its own work. `--check ORIGINAL COPY` does the same for any two files: the frames and their times,
every pixel outside the boxes, the sound's coded frames and samples, the other streams and the tags. A copy that is
not frame for frame (another frame rate, size or number of frames, as a presentation's export is) is said to be one,
with each way it differs.

How: ffmpeg decodes the picture, draws the boxes with its drawbox filter and encodes it again in one pass, each frame
with its own time stamp, as `ffmpeg -i IN -vf drawbox=...:color=black:t=fill -c copy -c:v libx264 -qp 0 -fps_mode
passthrough -enc_time_base demux` does. drawbox fills 8-bit YUV in place; it would convert a grey picture or one of
more than 8 bits, which changes pixels, so those frames go through a pipe and are filled here instead.

What it cannot do: decide what must be hidden; keep the original's coded bytes for the picture where there are boxes
(each frame is coded again, losslessly; with no box the picture is copied); keep uneven frame times in a grey picture
or one of more than 8 bits (the pipe stamps the frames again at the frame rate); fill a picture format outside
`PLANAR`; mute or put a tone over sound that is not AAC-LC or PCM, or that is not in an MP4 or MOV file.
"""
import bisect
import functools
import hashlib
import json
import math
import re
import shutil
import struct
import subprocess
from datetime import datetime
from fractions import Fraction
from pathlib import Path

import numpy as np

from . import clip as vclip
from .clip import EXIT_INPUT, EXIT_MISSING, EXIT_USAGE, Stop
from .report import Found

# Picture formats the boxes can be drawn in without converting the frames: name -> (bytes a sample, bits, chroma
# shift across, chroma shift down, planes). A format outside this list would have to be converted, which changes pixels.
PLANAR = {
    "gray": (1, 8, 0, 0, 1), "gray10le": (2, 10, 0, 0, 1), "gray12le": (2, 12, 0, 0, 1), "gray16le": (2, 16, 0, 0, 1),
    "yuv420p": (1, 8, 1, 1, 3), "yuvj420p": (1, 8, 1, 1, 3), "yuv422p": (1, 8, 1, 0, 3), "yuvj422p": (1, 8, 1, 0, 3),
    "yuv444p": (1, 8, 0, 0, 3), "yuvj444p": (1, 8, 0, 0, 3), "yuv420p10le": (2, 10, 1, 1, 3),
    "yuv422p10le": (2, 10, 1, 0, 3), "yuv444p10le": (2, 10, 0, 0, 3), "yuv420p12le": (2, 12, 1, 1, 3),
    "yuv422p12le": (2, 12, 1, 0, 3), "yuv444p12le": (2, 12, 0, 0, 3),
}
# The lossless encoders, and the formats each takes (ffmpeg 7.1's lists, cut to PLANAR).
CODECS = {
    "x264": ("libx264", ["-qp", "0", "-preset", "medium"],
             {"gray", "gray10le", "yuv420p", "yuvj420p", "yuv422p", "yuvj422p", "yuv444p", "yuvj444p",
              "yuv420p10le", "yuv422p10le", "yuv444p10le"}),
    "x265": ("libx265", ["-x265-params", "lossless=1:log-level=error"],
             {"gray", "gray10le", "gray12le", "yuv420p", "yuvj420p", "yuv422p", "yuvj422p", "yuv444p", "yuvj444p",
              "yuv420p10le", "yuv422p10le", "yuv444p10le", "yuv420p12le", "yuv422p12le", "yuv444p12le"}),
    "ffv1": ("ffv1", ["-level", "3"], set(PLANAR)),
}
# The formats ffmpeg's drawbox fills in place (ffmpeg 7.1), black at 16 and 128, or 0 and 128 in the full-range yuvj
# formats, as Layout's. For any other it inserts a conversion to one of these and back, which changes pixels.
DRAWBOX = {"yuv420p", "yuvj420p", "yuv422p", "yuvj422p", "yuv444p", "yuvj444p"}
FILTER_INLINE = 32000                          # a longer filter graph (a track's many boxes) is passed in a file
MP4_LIKE = {".mp4", ".m4v", ".mov"}           # containers whose coded frames lie whole in the file, for --mute in place
TIMED = MP4_LIKE | {".mkv", ".ts", ".m2ts", ".mts"}   # containers that keep each H.264 or H.265 frame's own time
AAC_FRAME = 1024                               # samples in one AAC-LC frame
CONTAINER_TAGS = ("encoder", "major_brand", "minor_version", "compatible_brands")   # the writer's, not the content's
LOCATION_TAGS = ("location", "com.apple.quicktime.location.iso6709", "location-eng", "©xyz", "gps")
STREAM_TAGS_OWN = ("language", "handler_name", "vendor_id", "encoder")   # a stream's tags that say how it is stored
EPOCH_1904 = 2082844800                        # seconds from 1904, QuickTime's zero, to 1970, Unix's (`keep_created`)
HEADER_BOXES = ("mvhd", "tkhd", "mdhd")        # an MP4's boxes that carry its creation and modification times
DROP_WORDS = ("place", "tags", "chapters")      # what --drop takes besides streams, and tag:NAME
# The tone that covers a redacted span of sound (`--tone`; SWGDE 18-M-001 section 9: "a single tone", "consistent and
# distinct but not distracting", and for a span of more than two to three seconds a quieter signal between distinct
# ones at its start and end). The guideline gives no numbers: these are choices, not measurements.
TONE_HZ = 1000                                 # the common censor tone; AAC takes the nearest line of its own
TONE_SF = 187                                  # AAC: the scale factor at which one spectral line of 1 is TONE_LEVEL
TONE_LEVEL = 2.0 ** ((TONE_SF - 100) / 4 - 25)  # the tone's peak, of full scale: 0.105, -19.6 dB (a line-up tone's -20)
TONE_QUIET = 8                                 # scale-factor steps down inside a long span: a quarter, -12 dB,
#                                                reached a step a frame in AAC (0.17 s at 48 kHz)
TONE_LONG, TONE_EDGE = 3.0, 0.5                # a span longer than LONG s is quieter but for its first and last EDGE s
TONE_RAMP = (0.010, 0.150)                     # PCM: s to rise and fall at the span's ends, and between the two levels
TONE_CLEAN = 1e-4                              # the check: at most this of full scale (-80 dB) besides the tone, or in
#                                                silence. The tone's own copies leave 1e-7 (AAC) and 1.3e-5 (PCM, where
#                                                it changes size); any sound left under it would leave itself
TONE_FIT = 0.003                               # the check, PCM: the tone is fitted, and taken out, over pieces this long (s)
PCM = r"pcm_([suf])(\d+)(le|be)?"              # the PCM codecs written in place: signed, unsigned or float, 8 to 64 bits
VIEWING = ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-profile:v", "high"]


# ---------------------------------------------------------------------------------------------------- reading files

def _run(cmd, what):
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise Stop(f"{what}: {r.stderr.decode('utf-8', 'replace').strip()[-400:]}")
    return r.stdout


def probe(path):
    """ffprobe's streams, format and chapters for `path`, as a dict."""
    out = _run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-show_chapters", "-show_data_hash", "md5",
                "-of", "json", str(path)], f"ffprobe could not read {path}")
    return json.loads(out)


def _rate_of(header, times):
    """The frame rate to report, and the header's when it disagrees: the header's (ffprobe's r_frame_rate) unless the
    frames' own times give a mean more than 1 % away from it. PowerPoint for Mac stores frames 19 and 20 ticks of 1/600 s
    apart, and ffprobe then gives 600/1 or a multiple of the true rate."""
    mean = None
    if len(times) > 1 and max(times) > min(times):
        mean = Fraction(len(times) - 1) / (max(times) - min(times))
    if mean is None or (header and abs(float(mean / header) - 1) <= 0.01):
        return str(header), None
    return f"{float(mean):.3f}", str(header)


def _rate(s):
    """An ffprobe rate such as '30000/1001' as a Fraction, or None for 0/0."""
    try:
        r = Fraction(s)
    except (ValueError, ZeroDivisionError, TypeError):
        return None
    return r if r > 0 else None


def packet_times(path, index):
    """The presentation times of stream `index`'s packets, in its time base, sorted, without the packets the
    container says to discard (an edit list's): one per frame a player shows."""
    out = _run(["ffprobe", "-v", "error", "-select_streams", str(index), "-show_entries", "packet=pts,flags",
                "-of", "csv=p=0", str(path)], f"ffprobe could not list the packets of {path}")
    pts = []
    for line in out.decode().split():
        p, _, flags = line.partition(",")
        if "D" in flags:
            continue
        if p in ("", "N/A"):
            raise Stop(f"{path}: a frame has no time stamp, so its time cannot be kept or checked")
        pts.append(int(p))
    return sorted(pts)


def packet_hashes(path, index, with_tb=False):
    """[(time in seconds, md5 of the coded packet)] for stream `index`: its coded frames, compared without decoding
    them. The time is a Fraction, the packet's pts in the time base ffmpeg reads it in: a copy can keep every packet
    at its time in another time base (a Twitter file's sound in 1/441000 s came back in 1/44100 s, and every frame
    was called replaced). With `with_tb`, (that time base, the list)."""
    out = _run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", f"0:{index}", "-c", "copy",
                "-f", "framemd5", "-"], f"ffmpeg could not read the packets of {path}")
    tb, rows = None, []
    for line in out.decode().splitlines():
        if line.startswith("#tb"):
            tb = Fraction(line.split(":", 1)[1].strip())
            continue
        if line.startswith("#") or not line.strip():
            continue
        f = [x.strip() for x in line.split(",")]
        rows.append((int(f[2]) * tb if tb else int(f[2]), f[-1]))
    return (tb, rows) if with_tb else rows


def decoded_frames(path, index):
    """[(the time in seconds of a decoded frame's first sample, a Fraction; its samples)] for sound stream `index`, as
    ffmpeg decodes it: where each decoded sample lies in time. Times alone do not say: some files delay their sound
    with one long packet (a Twitter file's first two packets last 5839 and 1435 samples and decode to 1024 each), and
    a decoder leaves out what the file says to skip at the start. None when a frame has no time."""
    out = _run(["ffprobe", "-v", "error", "-select_streams", str(index), "-show_entries",
                "stream=time_base:frame=pts,best_effort_timestamp,nb_samples", "-of", "json", str(path)],
               f"ffprobe could not decode the sound of {path}")
    got = json.loads(out)
    try:
        tb = Fraction(got["streams"][0]["time_base"])
        rows = [(int(q["pts"] if q.get("pts") not in (None, "N/A") else q["best_effort_timestamp"]) * tb,
                 int(q["nb_samples"])) for q in got.get("frames", [])]
    except (KeyError, IndexError, ValueError, ZeroDivisionError):
        return None
    return rows or None


def stream_md5(path, index):
    """The MD5 of stream `index`'s coded bytes, one packet after another, however they are cut into packets."""
    out = _run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", f"0:{index}", "-c", "copy", "-f", "md5",
                "-"], f"ffmpeg could not read the packets of {path}")
    return out.decode().strip()


def packets(path, index):
    """[(pts, duration, byte position, size)] of stream `index`'s packets, in file order. (Read as JSON: ffprobe's
    CSV puts the fields in its own order, not the order asked for.)"""
    out = _run(["ffprobe", "-v", "error", "-select_streams", str(index), "-show_entries",
                "packet=pts,duration,pos,size", "-of", "json", str(path)], f"ffprobe could not list the packets of {path}")
    rows = []
    for q in json.loads(out).get("packets", []):
        try:
            rows.append((int(q["pts"]), int(q["duration"]), int(q["pos"]), int(q["size"])))
        except (KeyError, ValueError):
            raise Stop(f"{path}: a sound packet has no time, length or place in the file, so it cannot be muted in place")
    return rows


def sha256(path, block=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(block), b""):
            h.update(b)
    return h.hexdigest()


def sar_of(v):
    """A stream's sample aspect ratio (the shape of its pixels) as "W:H", or None where it is not stored (0:1)."""
    r = v.get("sample_aspect_ratio")
    return None if r in (None, "", "0:1", "N/A") else r


def main_video(info):
    """The video stream to redact: the first that is not a thumbnail picture."""
    for s in info["streams"]:
        if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic"):
            return s
    raise Stop("there is no video stream in this file", EXIT_INPUT)


def evenly_spaced(pts, tb, rate):
    """True when every frame's time is the first frame's plus a whole number of frame periods, to within one tick of
    the time base: the frames can then be written again at that rate with their times unchanged."""
    if len(pts) < 2:
        return True
    period = 1 / (rate * tb)                        # ticks a frame, as a Fraction
    return all(abs(p - pts[0] - round(i * period)) <= 1 for i, p in enumerate(pts))


# ---------------------------------------------------------------------------------------------------- the boxes

class Box:
    """A rectangle to fill, in pixels: x, y (its top left), w, h; for frames n0..n1 (1-based, as ffmpeg numbers them),
    or every frame where n0 and n1 are None."""

    def __init__(self, x, y, w, h, n0=None, n1=None):
        self.x, self.y, self.w, self.h, self.n0, self.n1 = x, y, w, h, n0, n1

    @classmethod
    def parse(cls, spec):
        m = re.fullmatch(r"\s*(-?\d+),(-?\d+),(\d+),(\d+)(?:,(\d+)-(\d+))?\s*", spec)
        if not m:
            raise ValueError(f"--box takes X,Y,W,H or X,Y,W,H,N0-N1 in pixels and frame numbers, not {spec!r}")
        x, y, w, h = (int(m.group(i)) for i in range(1, 5))
        n0, n1 = (int(m.group(5)), int(m.group(6))) if m.group(5) else (None, None)
        if w <= 0 or h <= 0 or (n0 is not None and (n0 < 1 or n1 < n0)):
            raise ValueError(f"--box {spec!r}: a box needs a width and a height, and frames N0-N1 with 1 <= N0 <= N1")
        return cls(x, y, w, h, n0, n1)

    def at(self, n):
        if self.n0 is not None and not self.n0 <= n <= self.n1:
            return None
        return (self.x, self.y, self.x + self.w, self.y + self.h)

    def spec(self):
        return dict(x=self.x, y=self.y, w=self.w, h=self.h, frames=None if self.n0 is None else [self.n0, self.n1])


class TrackBox:
    """A box of w x h pixels centred on a track: at each frame from the track's first to its last, the position read
    there or drawn on a straight line between the frames either side of a gap."""

    def __init__(self, path, w, h):
        from .forensics import read_track
        self.path, self.w, self.h = str(path), w, h
        pos = read_track(path)
        if not pos:
            raise ValueError(f"{path}: the track has no positions")
        self.frames = sorted(pos)
        self.xy = np.array([pos[n] for n in self.frames], float)

    @classmethod
    def parse(cls, spec):
        m = re.fullmatch(r"(.+):(\d+)x(\d+)", spec.strip())
        if not m:
            raise ValueError(f"--track takes TRACK.csv:WxH (the box's size in pixels), not {spec!r}")
        return cls(m.group(1), int(m.group(2)), int(m.group(3)))

    def at(self, n):
        if not self.frames[0] <= n <= self.frames[-1]:
            return None
        x = float(np.interp(n, self.frames, self.xy[:, 0]))
        y = float(np.interp(n, self.frames, self.xy[:, 1]))
        return (math.floor(x - self.w / 2), math.floor(y - self.h / 2),
                math.ceil(x + self.w / 2), math.ceil(y + self.h / 2))

    def spec(self):
        return dict(track=self.path, w=self.w, h=self.h, frames=[self.frames[0], self.frames[-1]])


def aligned(rect, W, H, sx, sy):
    """`rect` (x0, y0, x1, y1) inside the frame and grown outward to the chroma grid (2 px for 4:2:0), so that every
    plane of the picture is filled over the same area; None where nothing of it is in the frame."""
    x0, y0, x1, y1 = rect
    gx, gy = 1 << sx, 1 << sy
    x0, y0 = max(0, x0 // gx * gx), max(0, y0 // gy * gy)
    x1, y1 = min(W, -(-x1 // gx) * gx), min(H, -(-y1 // gy) * gy)
    return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None


def rects_at(boxes, n, W, H, sx, sy):
    return [r for r in (aligned(b.at(n), W, H, sx, sy) for b in boxes if b.at(n) is not None) if r]


def box_runs(boxes, n, W, H, sx, sy):
    """[(rect, first, last)]: for each box, the runs of frames (1-based, of n) over which its rectangle, on the chroma
    grid, stays the same. A box over every frame is one run; a box that follows a track, one run per position."""
    runs = []
    for b in boxes:
        cur = None
        for k in range(1, n + 1):
            r = b.at(k)
            r = aligned(r, W, H, sx, sy) if r is not None else None
            if cur is not None and r == cur[0]:
                cur[2] = k
                continue
            if cur is not None:
                runs.append(tuple(cur))
            cur = [r, k, k] if r is not None else None
        if cur is not None:
            runs.append(tuple(cur))
    return runs


def drawbox_graph(runs, n):
    """ffmpeg's filters for `runs` (box_runs'): a solid black drawbox for each, on frames first-1 to last-1 as ffmpeg
    counts them (from 0) unless it covers all n."""
    parts = []
    for (x0, y0, x1, y1), a, b in runs:
        f = f"drawbox=x={x0}:y={y0}:w={x1 - x0}:h={y1 - y0}:color=black:t=fill"
        if not (a == 1 and b >= n):
            f += f":enable='between(n,{a - 1},{b - 1})'"
        parts.append(f)
    return ",".join(parts)


class Layout:
    """One raw frame of a PLANAR format as numpy planes, and the value black takes in each."""

    def __init__(self, pix_fmt, W, H, full_range):
        nbytes, bits, sx, sy, planes = PLANAR[pix_fmt]
        self.pix_fmt, self.W, self.H, self.sx, self.sy = pix_fmt, W, H, sx, sy
        self.dtype = np.uint8 if nbytes == 1 else np.dtype("<u2")
        cw, ch = (W + (1 << sx) - 1) >> sx, (H + (1 << sy) - 1) >> sy
        self.shapes = [(H, W)] + [(ch, cw)] * (planes - 1)
        self.size = sum(a * b for a, b in self.shapes) * nbytes
        gray = planes == 1
        self.black = [0 if (full_range or gray) else 16 << (bits - 8)] + [128 << (bits - 8)] * (planes - 1)

    def planes(self, buf):
        a = np.frombuffer(buf, self.dtype) if isinstance(buf, (bytes, bytearray)) else buf
        out, i = [], 0
        for h, w in self.shapes:
            out.append(a[i:i + h * w].reshape(h, w))
            i += h * w
        return out

    def fill(self, frame, rects):
        """Black over each rect, in every plane (rects already on the chroma grid)."""
        for k, p in enumerate(self.planes(frame)):
            s = (0, 0) if k == 0 else (self.sx, self.sy)
            for x0, y0, x1, y1 in rects:
                p[y0 >> s[1]:-(-y1 >> s[1]), x0 >> s[0]:-(-x1 >> s[0])] = self.black[k]

    def mask(self, rects):
        """Per plane, True where the rects cover."""
        ms = [np.zeros(s, bool) for s in self.shapes]
        for k, m in enumerate(ms):
            s = (0, 0) if k == 0 else (self.sx, self.sy)
            for x0, y0, x1, y1 in rects:
                m[y0 >> s[1]:-(-y1 >> s[1]), x0 >> s[0]:-(-x1 >> s[0])] = True
        return ms


# ---------------------------------------------------------------------------------------------------- streams kept

def _matches(spec, s, info):
    """Whether stream `s` is named by an ffmpeg-style specifier: an index (`2`), a type (`a`, `s`, `d`, `t`, `v`), or
    a type and its number among that type (`a:1`)."""
    spec = spec.strip()
    if spec.isdigit():
        return s["index"] == int(spec)
    kinds = {"v": "video", "a": "audio", "s": "subtitle", "d": "data", "t": "attachment"}
    kind, _, k = spec.partition(":")
    if kind not in kinds:
        raise ValueError(f"--drop takes a stream's index (2), its type (a, s, d, t) or type:number (a:1), not {spec!r}")
    if s.get("codec_type") != kinds[kind]:
        return False
    if not k:
        return True
    same = [t for t in info["streams"] if t.get("codec_type") == kinds[kind]]
    return k.isdigit() and int(k) < len(same) and same[int(k)]["index"] == s["index"]


def drop_parts(drop):
    """(the stream specifiers, what to leave out of the tags and chapters) in --drop's values: `place`, `tags`,
    `chapters` and `tag:NAME` are words, anything else a stream (`_matches`). Raises Stop for one that is neither."""
    streams, meta = [], dict(place=False, tags=False, chapters=False, keys=set())
    for d in drop:
        d = str(d).strip()
        if d.lower() in DROP_WORDS:
            meta[d.lower()] = True
        elif d.lower().startswith("tag:") and d[4:].strip():
            meta["keys"].add(d[4:].strip().lower())
        elif re.fullmatch(r"\d+|[vasdt](:\d+)?", d):
            streams.append(d)
        else:
            raise Stop(f"--drop takes a stream (its index, such as 2; its type, a, s, d or t; or a:1), or place, tags, "
                       f"chapters or tag:NAME, not {d!r}", EXIT_USAGE)
    return streams, meta


def _boxes(b, start, end):
    """(type, offset, size, header size) of each MP4 box in b[start:end]."""
    off = start
    while off + 8 <= end:
        size, typ = struct.unpack(">I4s", b[off:off + 8])
        hdr = 8
        if size == 1:
            size, hdr = struct.unpack(">Q", b[off + 8:off + 16])[0], 16
        elif size == 0:
            size = end - off
        if size < hdr or off + size > end:
            return
        yield typ.decode("latin1"), off, size, hdr
        off += size


def _movie(path):
    """An MP4 or MOV file's movie box: (its offset in the file, its bytes), or (None, b"") where there is none."""
    with open(path, "rb") as f:
        end, off = f.seek(0, 2), 0
        while off + 8 <= end:
            f.seek(off)
            head = f.read(16)
            size, typ = struct.unpack(">I4s", head[:8])
            if size == 1:
                size = struct.unpack(">Q", head[8:16])[0]
            elif size == 0:
                size = end - off
            if size < 8:
                break
            if typ == b"moov":
                f.seek(off)
                return off, f.read(size)
            off += size
    return None, b""


def _movie_boxes(b):
    """Every box inside a movie box `b` that holds others or matters here, with its path: [(path, offset, size,
    header size)]. A `meta` box is a full box in ISO files (four bytes of version and flags before its children) and a
    plain one in QuickTime's movie box; which it is shows by where its first child's header reads as one."""
    out = []

    def walk(start, end, path):
        for typ, off, size, hdr in _boxes(b, start, end):
            here = path + (typ,)
            out.append((here, off, size, hdr))
            if typ in ("moov", "trak", "mdia", "udta"):
                walk(off + hdr, off + size, here)
            elif typ == "meta":
                full = (b[off + hdr:off + hdr + 4] == bytes(4)
                        and b[off + hdr + 8:off + hdr + 12] in (b"hdlr", b"keys", b"ilst"))
                walk(off + hdr + (4 if full else 0), off + size, here)
    walk(0, len(b), ())
    return out


def mp4_clock(info, tb, suffix):
    """The MP4 writer's options that keep each frame's time: the video track's clock the original's, and the movie's
    one on which every stream's start is a whole number of ticks. The movie's clock times an edit, and a stream that
    starts after 0 (a picture later than its sound, B-frames in a file with no edit list; a sound started late) starts
    with an empty edit. On the writer's default 1-ms clock a picture's start of 9028/90000 s became 0.1 s and every
    frame moved by 0.3 ms (Twitter's files, field set fs063, 2026-12-04). The picture's own clock is not enough
    either: ffmpeg 9 then moved a sound that starts at 22976/48000 s by a fraction of a sample (1/15360 s is 3.125
    samples). So the movie's clock is the least common multiple of 1000 (the default) and the starts' denominators
    (here 750): with no stream starting late, the default."""
    if suffix not in MP4_LIKE:
        return []
    clock = 1000
    for s in info.get("streams", []):
        try:
            start = int(s["start_pts"]) * Fraction(s["time_base"])
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
        if start > 0:
            clock = math.lcm(clock, start.denominator)
    opts = ["-video_track_timescale", str(tb.denominator)]
    if 1000 < clock < 2 ** 31:                          # the box holds 32 bits; past it the default stands
        opts += ["-movie_timescale", str(clock)]
    return opts


def stores_keys(path):
    """Whether an MP4 or MOV file keeps its tags as QuickTime's keys (`mdta`: a `keys` box, as Apple's cameras and
    Final Cut write com.apple.quicktime.* and keywords). ffmpeg writes such keys only with `-movflags
    use_metadata_tags`, and without it leaves them out of a copy (field set fs022, 2026-12-04)."""
    return key_names(path) is not None


def key_names(path):
    """The names of an MP4 or MOV file's QuickTime keys (its movie's `meta`/`keys` box), or None if it has none."""
    if Path(path).suffix.lower() not in MP4_LIKE:
        return None
    _, b = _movie(path)
    for p, off, size, hdr in (_movie_boxes(b) if b else []):
        if p[-1] == "keys" and "meta" in p:
            names, at, end = set(), off + hdr + 8, off + size     # after the version, flags and count
            while at + 8 <= end:
                n = int.from_bytes(b[at:at + 4], "big")
                if n < 8:
                    break
                names.add(b[at + 8:at + n].decode("utf-8", "replace"))
                at += n
            return names
    return None


def _seconds_1904(value):
    """A creation_time tag as whole seconds from 1904-01-01, QuickTime's zero, as MP4's header boxes hold it; None for
    none, or for a time they cannot hold."""
    try:
        t = int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()) + EPOCH_1904
    except (ValueError, OverflowError, TypeError):
        return None
    return t if 0 < t < 2 ** 63 else None


def keep_created(path, seconds):
    """Write `seconds` (from 1904) as the creation and modification times of an MP4's movie, tracks and media where
    they were written as 0, in place; returns how many boxes. ffmpeg's writer leaves them 0 in two cases: (1) a
    creation_time of exactly 1970-01-01T00:00:00 (QuickTime's 2082844800), which it takes as none, so a copy of a file
    stamped so lost its tag (field set fs081, 2026-12-04); (2) a file whose tags are written as QuickTime's keys, where
    `redact` keeps a time the original holds only in its header boxes out of the keys (`-metadata creation_time=`),
    because ffmpeg writes it there as well, and ffmpeg 9's reader then gives both values, a changed tag (fs022 on
    Cannon's ffmpeg 9.0.2). A time the original holds as a key stays a key."""
    at, b = _movie(path)
    if at is None:
        return 0
    n = 0
    with open(path, "r+b") as f:
        for p, off, size, hdr in _movie_boxes(b):
            if p[-1] not in HEADER_BOXES:
                continue
            v = b[off + hdr]
            w = 8 if v == 1 else 4
            if w == 4 and seconds >= 2 ** 32:
                continue                                  # a 32-bit box cannot hold it: left as it is
            fields = off + hdr + 4
            if any(b[fields:fields + 2 * w]):
                continue                                  # written with a time: left as it is
            f.seek(at + fields)
            f.write(seconds.to_bytes(w, "big") * 2)
            n += 1
    return n


def plan_streams(info, video, drop):
    """(kept stream indices, [(index, why left out)]) for every stream but the one redacted."""
    kept, left = [], []
    streams, _ = drop_parts(drop)
    for s in info["streams"]:
        if s["index"] == video["index"]:
            continue
        if s.get("disposition", {}).get("attached_pic"):
            left.append((s["index"], "a thumbnail picture: a frame of the unredacted video"))
            continue
        if any(_matches(d, s, info) for d in streams):
            left.append((s["index"], "left out by --drop"))
            continue
        if s.get("codec_type") == "video":
            raise Stop(f"stream {s['index']} is a second picture, which would be copied unredacted: leave it out with "
                       f"--drop {s['index']}, or redact it on its own", EXIT_USAGE)
        kept.append(s["index"])
    return kept, left


def _is_place(key):
    return any(t in key.lower() for t in LOCATION_TAGS)


def tags_left_out(info, video, kept, drop):
    """{output stream number, or None for the file's own: [the tag names left out]}, as the original names them: what
    `drop` asks (`drop_parts`) among the file's tags and the tags of the streams written, in the order written (the
    picture first). The writer's own tags (`CONTAINER_TAGS`) and a stream's tags on how it is stored
    (`STREAM_TAGS_OWN`) are not the content's and are never left out."""
    _, meta = drop_parts(drop)

    def chosen(k):
        return meta["tags"] or (meta["place"] and _is_place(k)) or k.lower() in meta["keys"]
    out = {}
    fmt = [k for k in (info.get("format", {}).get("tags") or {}) if k.lower() not in CONTAINER_TAGS and chosen(k)]
    if fmt:
        out[None] = fmt
    by_index = {s["index"]: s for s in info["streams"]}
    for n, i in enumerate([video["index"], *kept]):
        ks = [k for k in (by_index[i].get("tags") or {}) if k.lower() not in STREAM_TAGS_OWN and chosen(k)]
        if ks:
            out[n] = ks
    return out


def carried_items(info, video, drop=()):
    """What else the file carries, item by item: where a redaction can leak besides the picture. Each item is a dict:
    `drop`, the --drop values that leave it out; `said`, a sentence naming it without its values (for the record and
    the note, which go out with the copy); `values`, what it holds (for the person's own screen only); `first`, whether
    the window's tick to leave it out starts ticked (a place, and a data stream: a sensor's KLV metadata); and
    `left_out`, whether `drop` leaves it out."""
    items = []
    _, meta = drop_parts(drop)
    tags = info.get("format", {}).get("tags", {}) or {}
    place = [k for k in tags if _is_place(k)]
    if place:
        items.append(dict(drop=["place"], said="a place in its tags (" + ", ".join(place) + ")",
                          values="; ".join(dict.fromkeys(str(tags[k]) for k in place)), first=True,
                          left_out=meta["place"] or meta["tags"]))
    for k in tags:                                      # each other tag on its own, to be left out on its own
        if k.lower() not in CONTAINER_TAGS and not _is_place(k):
            items.append(dict(drop=[f"tag:{k}"], said=f"the tag {k}", values=str(tags[k]), first=False,
                              left_out=meta["tags"] or k.lower() in meta["keys"]))
    streams, _ = drop_parts(drop)
    for s in info["streams"]:
        if s["index"] == video["index"] or s.get("disposition", {}).get("attached_pic"):
            continue
        kind = s.get("codec_type")
        name = s.get("codec_name") or s.get("codec_tag_string") or "unknown"
        gone = any(_matches(d, s, info) for d in streams)
        if kind == "data":
            items.append(dict(drop=[str(s["index"])], values="", first=True, left_out=gone,
                              said=f"a data stream ({name}, stream {s['index']}): a sensor's KLV metadata travels this way"))
        elif kind in ("subtitle", "attachment"):
            items.append(dict(drop=[str(s["index"])], values="", first=False, left_out=gone,
                              said=f"a {kind} stream ({name}, stream {s['index']})"))
        st = {k: v for k, v in (s.get("tags") or {}).items()
              if k.lower() not in STREAM_TAGS_OWN and k.lower() != "creation_time"}
        for k, val in (st.items() if not gone else ()):
            items.append(dict(drop=[f"tag:{k}"], said=f"stream {s['index']}'s tag {k}", values=str(val),
                              first=False, left_out=meta["tags"] or k.lower() in meta["keys"]))
    if info.get("chapters"):
        n = len(info["chapters"])
        items.append(dict(drop=["chapters"], said=f"{n} chapter{'s' if n != 1 else ''}, with their titles", values="",
                          first=False, left_out=meta["chapters"]))
    return items


def carried(info, kept):
    """Sentences on what else the file carries and keeps, with what it holds: for the person's own screen."""
    v = main_video(info)
    return [i["said"] + (f": {i['values']}" if i["values"] else "") for i in carried_items(info, v)
            if not any(d.isdigit() and int(d) not in kept for d in i["drop"])]


# ---------------------------------------------------------------------------------------------------- the redaction

def choose_codec(video, pix_fmt, asked, suffix):
    """(codec key, output suffix): `asked` if given; else the source's family (H.265 for H.265, else H.264), and
    FFV1 for a format neither takes, or a picture of odd width or height whose colour is halved across it (x264 and
    x265 refuse 320 x 241 in 4:2:0: field set fs085, a 1956 film). FFV1 goes into QuickTime (.mov) from an MP4, which
    keeps the original's clock as Matroska's 1-ms clock would not, and into Matroska from a container that cannot hold
    it. H.264 and H.265 go into Matroska where the original's container keeps no time for their frames (`TIMED`): a
    WMV's ASF, whose clock is 1 ms and whose own tags Matroska keeps (fs006 and fs007, 2026-12-04)."""
    have = _run(["ffmpeg", "-hide_banner", "-encoders"], "ffmpeg could not list its encoders").decode()
    sub = PLANAR.get(pix_fmt, (1, 8, 0, 0, 1))
    odd = (sub[2] and int(video.get("width", 0)) % 2) or (sub[3] and int(video.get("height", 0)) % 2)
    ok = lambda k: re.search(rf"\b{CODECS[k][0]}\b", have) is not None and pix_fmt in CODECS[k][2]  # noqa: E731
    if asked:
        if not ok(asked):
            raise Stop(f"this ffmpeg cannot write {pix_fmt} with {CODECS[asked][0]}", EXIT_MISSING)
        key = asked
    else:
        order = ["x265", "x264", "ffv1"] if video.get("codec_name") == "hevc" else ["x264", "x265", "ffv1"]
        if pix_fmt.startswith("gray"):            # ffmpeg decodes a 4:0:0 H.264 or H.265 picture as 4:2:0
            order = ["ffv1"]
        if odd:                                   # x264 and x265 take no odd width or height in 4:2:0 or 4:2:2
            order = ["ffv1"]
        key = next((k for k in order if ok(k)), None)
        if key is None:
            raise Stop(f"this ffmpeg has no lossless encoder for {pix_fmt}", EXIT_MISSING)
    if key == "ffv1" and suffix in (".mp4", ".m4v"):
        suffix = ".mov"                               # QuickTime keeps the original's clock; Matroska's is 1 ms
    if key == "ffv1" and suffix not in (".mkv", ".mov", ".avi", ".nut"):
        suffix = ".mkv"
    if key in ("x264", "x265") and suffix not in TIMED:
        suffix = ".mkv"                               # WMV's ASF (the Navy's GIMBAL and GOFAST files) and AVI keep no
    return key, suffix                                # H.264 frame's time: the copy could not be checked


class Cancelled(Stop):
    """The job was stopped by the person (`stop`, a threading.Event, set): nothing it was writing is left behind."""

    def __init__(self, message="stopped before it was done; nothing was written"):
        super().__init__(message)


CHECK_STOPPED = "the check was stopped before it was done"


def _cancel(stop, said=None):
    if stop is not None and stop.is_set():
        raise Cancelled(*([said] if said else []))


def _watched(cmd, n_all, progress=None, stop=None):
    """Run ffmpeg's `cmd`: `progress(frames done, n_all)` as it reports, and ended within about half a second once
    `stop` is set, which raises `Cancelled`. Returns (its exit code, what it said on stderr). Ended with whatever it
    started (`clip.end`): Chocolatey's ffmpeg.exe is a shim, and ending the shim alone left the real ffmpeg encoding to
    the end while the stop waited for its stderr (IDEAS WG5, docs/method.md section 138). A stopped ffmpeg's output is
    then waited for to close for `clip.ENDED_WITHIN` s at most, not read to its end."""
    watch = progress is not None or stop is not None
    cmd = cmd + (["-progress", "pipe:1", "-nostats"] if watch else [])
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE if watch else subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        if watch:
            for line in p.stdout:                     # a block of lines every half second
                if stop is not None and stop.is_set():
                    vclip.end(p, hard=True)
                    try:                              # its output closes once all it started has ended
                        p.communicate(timeout=vclip.ENDED_WITHIN)
                    except subprocess.TimeoutExpired:
                        pass
                    raise Cancelled()
                if progress and line.startswith(b"frame="):
                    progress(int(line[6:] or 0), n_all)
        err = p.stderr.read().decode("utf-8", "replace")
        p.wait()
    except BaseException:                             # ffmpeg ended before the part file is removed (Windows)
        vclip.end(p, hard=True)
        p.wait()
        raise
    return p.returncode, err


def ffmpeg_version():
    """`ffmpeg 7.1.5`: the version that wrote the copy, for the record and the note."""
    try:
        first = _run(["ffmpeg", "-hide_banner", "-version"], "ffmpeg could not say its version").decode().split("\n")[0]
    except Stop:
        return "ffmpeg"
    m = re.match(r"ffmpeg version (\S+)", first)
    return f"ffmpeg {m.group(1)}" if m else first.strip()


def redact(video, boxes, out_path, mutes=(), drop=(), codec=None, progress=None, stop=None, note=""):
    """Write `out_path`: `video` with `boxes` filled black, losslessly, every frame at its own time, every other
    stream copied, `mutes` [(t0, t1) seconds, or (t0, t1, "tone")] silenced or covered by a tone in place (t1 None:
    to the sound's end). Returns the record (a dict) that `check` reads.

    Where drawbox fills the picture in place (DRAWBOX), one ffmpeg decodes, draws and encodes, and each frame keeps
    its own time stamp however the frames are spaced. Otherwise the frames go through a pipe and are filled here, then
    stamped again at the frame rate, so they must be evenly spaced. With no box the picture is copied as it was coded.
    `progress(frames done, frames)` is called as it goes, if given.

    The copy is written under a passing name (`<stem>.part<suffix>`) and given its own name only when it is whole,
    so a copy made before is not lost to one that fails or is stopped. `stop` (a threading.Event), when set, ends
    ffmpeg within about half a second, removes the part written and raises `Cancelled`.

    `drop` leaves out streams and, by the words `drop_parts` takes, tags and chapters: each tag is written empty, which
    ffmpeg takes as none. `note` is what was redacted in the person's own words, for the record and the note.

    The record holds the paths as given, for the caller; `released` makes the one that goes out with the copy."""
    video, out_path = Path(video), Path(out_path)
    info = probe(video)
    v = main_video(info)
    pix_fmt, W, H = v.get("pix_fmt"), int(v["width"]), int(v["height"])
    rate, tb = _rate(v.get("r_frame_rate")), Fraction(v["time_base"])
    pts = packet_times(video, v["index"])
    n_all = len(pts)
    kept, left = plan_streams(info, v, drop)
    gone_tags = tags_left_out(info, v, kept, drop)
    _, meta = drop_parts(drop)
    no_chapters = meta["chapters"] and bool(info.get("chapters"))
    items = carried_items(info, v, drop)
    gone_all = {k for ks in gone_tags.values() for k in ks}
    created = (None if "creation_time" in gone_all
               else _seconds_1904((info.get("format", {}).get("tags") or {}).get("creation_time")))
    full = pix_fmt.startswith("yuvj") or v.get("color_range") == "pc"
    suffix, key = out_path.suffix.lower(), None
    if not boxes:
        how = "copy"
    else:
        if pix_fmt not in PLANAR:
            raise Stop(f"the picture is {pix_fmt}, which `redact` cannot fill without converting every pixel "
                       f"(it takes {', '.join(sorted(PLANAR))})")
        # drawbox's black is 16 in yuv420p even when the stream is flagged full range, where black is 0
        how = "drawbox" if pix_fmt in DRAWBOX and (pix_fmt.startswith("yuvj") or not full) else "pipe"
        if how == "pipe" and (rate is None or not evenly_spaced(pts, tb, rate)):
            raise Stop(f"this video's frames are not evenly spaced in time, and its picture ({pix_fmt}) is one that "
                       f"ffmpeg's drawbox would convert; `redact` keeps each frame's time in such a picture only when "
                       f"its frames are evenly spaced, and does not handle this one yet")
        key, suffix = choose_codec(v, pix_fmt, codec, suffix)
    out_path = out_path.with_suffix(suffix)
    if mutes and suffix not in MP4_LIKE:
        raise Stop("the sound can be silenced or covered by a tone (--mute, --tone) only in MP4 and MOV files, whose "
                   "coded sound frames lie whole in the file", EXIT_USAGE)
    spans = sorted((Fraction(m[0]), None if m[1] is None else Fraction(m[1])) for m in mutes)
    for (a0, a1), (b0, b1) in zip(spans, spans[1:]):      # one span written over another would undo it
        if a1 is None or b0 < a1:
            def words(t0, t1):
                return f"{float(t0):g} s to " + ("the end" if t1 is None else f"{float(t1):g} s")
            raise Stop(f"two spans of sound to silence or cover overlap: {words(a0, a1)} and {words(b0, b1)}", EXIT_USAGE)
    names = key_names(video) if suffix in MP4_LIKE else None
    keys = names is not None
    lone = keys and "creation_time" not in names          # the time in the header boxes, not among the keys
    stamp = suffix in MP4_LIKE and created is not None and (lone or created == EPOCH_1904)   # `keep_created`
    out_path.parent.mkdir(parents=True, exist_ok=True)
    part = out_path.with_name(out_path.stem + ".part" + suffix)   # ffmpeg reads the container from the last suffix
    _cancel(stop)

    def out_opts(src):
        """The output options: the picture encoded (or copied), every kept stream of input `src` copied, its tags and
        chapters kept, the MP4 clock the original's."""
        if how == "copy":
            pic = ["-c:v:0", "copy"]
        else:
            enc, extra, _ = CODECS[key]
            colour = []
            for opt, field in (("-color_range", "color_range"), ("-colorspace", "color_space"),
                               ("-color_primaries", "color_primaries"), ("-color_trc", "color_transfer")):
                if v.get(field) and v[field] not in ("unknown", "reserved", "unspecified"):
                    colour += [opt, v[field]]
            pic = ["-c:v:0", enc, *extra, "-pix_fmt", pix_fmt, *colour]
        return ([a for i in kept for a in ("-map", f"{src}:{i}")] + ["-c", "copy", *pic, "-fps_mode", "passthrough"]
                + (["-enc_time_base:v:0", "demux"] if how == "drawbox" else [])
                + ["-map_metadata", str(src), "-map_metadata:s:0", f"{src}:s:{v['index']}",
                   "-map_chapters", "-1" if no_chapters else str(src)]
                + [a for n, ks in gone_tags.items() for k in ks
                   for a in (("-metadata", f"{k}=") if n is None else (f"-metadata:s:{n}", f"{k}="))]
                + mp4_clock(info, tb, suffix) + (["-movflags", "+use_metadata_tags"] if keys else [])
                + (["-metadata", "creation_time="] if stamp and lone else [])
                + (["-tag:v", "hvc1"] if key == "x265" and suffix in MP4_LIKE else [])
                + [str(part)])

    head = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    stopped = False
    try:
        if how in ("copy", "drawbox"):
            filled, vf, script = 0, [], None
            if how == "drawbox":
                lay = Layout(pix_fmt, W, H, full)
                runs = box_runs(boxes, n_all, W, H, lay.sx, lay.sy)
                cover = np.zeros(n_all + 1, bool)
                for _, a, b in runs:
                    cover[a:b + 1] = True
                filled = int(cover.sum())
                graph = drawbox_graph(runs, n_all)
                if len(graph) > FILTER_INLINE:
                    script = out_path.with_name(out_path.name + ".drawbox.txt")
                    script.write_text(graph)
                    vf = ["-/vf", str(script)]
                elif graph:
                    vf = ["-vf", graph]
            cmd = head + ["-noautorotate", "-i", str(video), "-map", f"0:{v['index']}"] + vf + out_opts(0)
            try:
                code, err = _watched(cmd, n_all, progress, stop)
            finally:
                if script is not None:
                    script.unlink(missing_ok=True)
            if code:
                raise Stop(f"ffmpeg failed while writing {out_path.name}: {err.strip()[-400:]}")
            n = n_all
        else:
            lay = Layout(pix_fmt, W, H, full)
            start = Fraction(pts[0]) * tb if pts else Fraction(0)
            rot = []
            for sd in v.get("side_data_list", []) or []:
                if sd.get("side_data_type") == "Display Matrix" and sd.get("rotation") not in (None, 0):
                    rot = ["-display_rotation:v:0", str(sd["rotation"])]
            dec_cmd = head[:-1] + ["-noautorotate", "-i", str(video), "-map", f"0:{v['index']}", "-fps_mode", "passthrough",
                                   "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"]
            enc_cmd = (head + ["-f", "rawvideo", "-pix_fmt", pix_fmt, "-s", f"{W}x{H}",
                               "-framerate", f"{rate.numerator}/{rate.denominator}", *rot]
                       + (["-itsoffset", f"{float(start):.9f}"] if start else [])
                       + ["-i", "-", "-i", str(video), "-map", "0:v:0"]
                       + (["-vf", "setsar=" + sar_of(v).replace(":", "/")] if sar_of(v) else [])   # raw frames carry none
                       + out_opts(1))
            dec = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE)
            encp = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            n, filled = 0, 0
            try:
                while True:
                    buf = dec.stdout.read(lay.size)
                    if not buf:
                        break
                    if len(buf) < lay.size:
                        raise Stop(f"the decoder stopped inside frame {n + 1}")
                    n += 1
                    rects = rects_at(boxes, n, W, H, lay.sx, lay.sy)
                    if rects:
                        frame = np.frombuffer(buf, lay.dtype).copy()
                        lay.fill(frame, rects)
                        buf = frame.tobytes()
                        filled += 1
                    encp.stdin.write(buf)
                    if progress and n % 200 == 0:
                        progress(n, n_all)
                    if stop is not None and stop.is_set():
                        stopped = True
                        vclip.end(dec, hard=True)     # each with what it started (a shim's ffmpeg, WG5)
                        vclip.end(encp, hard=True)
                        break
            finally:
                dec.stdout.close()
                dec.wait()
                try:
                    encp.stdin.close()
                except OSError:                           # a killed encoder's pipe
                    pass
                err = encp.stderr.read().decode("utf-8", "replace")
                encp.wait()
            if stopped:
                raise Cancelled()
            if dec.returncode or encp.returncode:
                raise Stop(f"ffmpeg failed while writing {out_path.name}: {err.strip()[-400:]}")
    except BaseException:                             # failed or stopped: no part left behind
        part.unlink(missing_ok=True)
        raise

    try:
        _cancel(stop)
        if stamp:
            keep_created(part, created)
        muted = []
        for m in mutes:
            muted += mute(part, m[0], m[1], tone=len(m) > 2 and m[2] == "tone")
        _cancel(stop)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    part.replace(out_path)
    from . import __version__
    return dict(tool="mcdonald redact", version=__version__, ffmpeg=ffmpeg_version(), note=str(note or "").strip(),
                source=str(video), source_sha256=sha256(video), output=str(out_path),
                output_sha256=sha256(out_path), boxes=[b.spec() for b in boxes], frames=n, frames_with_boxes=filled,
                codec=CODECS[key][0] if key else "copy", drawn_by=how, pix_fmt=pix_fmt, streams_kept=kept,
                streams_left_out=left, tags_left_out=sorted({k for ks in gone_tags.values() for k in ks}),
                chapters_left_out=len(info.get("chapters") or []) if no_chapters else 0, mutes=muted,
                left_out=[i["said"] for i in items if i["left_out"]],
                carried=[i["said"] for i in items if not i["left_out"]],
                carried_values=[i["said"] + (f": {i['values']}" if i["values"] else "") for i in items
                                if not i["left_out"]])


# ---------------------------------------------------------------------------------------------------- muting sound

class _Bits:
    def __init__(self):
        self.bits = []

    def put(self, value, n):
        self.bits += [(value >> (n - 1 - i)) & 1 for i in range(n)]

    def bytes(self):
        b = self.bits + [0] * (-len(self.bits) % 8)
        return bytes(int("".join(map(str, b[i:i + 8])), 2) for i in range(0, len(b), 8))


# The elements of an AAC frame for each channel configuration: SCE (one channel), CPE (a pair), LFE (the bass).
AAC_ELEMENTS = {1: ["SCE"], 2: ["CPE"], 3: ["SCE", "CPE"], 4: ["SCE", "CPE", "SCE"], 5: ["SCE", "CPE", "CPE"],
                6: ["SCE", "CPE", "CPE", "LFE"], 8: ["SCE", "CPE", "CPE", "CPE", "LFE"]}
_ID = {"SCE": 0, "CPE": 1, "LFE": 3, "FIL": 6, "END": 7}
# Where each scale-factor band of a long window starts, in spectral lines, by sampling rate (ISO/IEC 14496-3, the
# tables of swb_offset_long_window; copied from FFmpeg 7.1's aactab.c and held by test_redact's decoded tones).
_B96 = (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 64, 72, 80, 88, 96, 108, 120, 132, 144, 156, 172, 188,
        212, 240, 276, 320, 384, 448, 512, 576, 640, 704, 768, 832, 896, 960, 1024)
_B64 = (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 64, 72, 80, 88, 100, 112, 124, 140, 156, 172, 192, 216,
        240, 268, 304, 344, 384, 424, 464, 504, 544, 584, 624, 664, 704, 744, 784, 824, 864, 904, 944, 984, 1024)
_B48 = (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 48, 56, 64, 72, 80, 88, 96, 108, 120, 132, 144, 160, 176, 196, 216, 240,
        264, 292, 320, 352, 384, 416, 448, 480, 512, 544, 576, 608, 640, 672, 704, 736, 768, 800, 832, 864, 896, 928, 1024)
_B32 = _B48[:-1] + (960, 992, 1024)
_B24 = (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 52, 60, 68, 76, 84, 92, 100, 108, 116, 124, 136, 148, 160, 172, 188,
        204, 220, 240, 260, 284, 308, 336, 364, 396, 432, 468, 508, 552, 600, 652, 704, 768, 832, 896, 960, 1024)
_B16 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 72, 80, 88, 100, 112, 124, 136, 148, 160, 172, 184, 196, 212, 228, 244, 260,
        280, 300, 320, 344, 368, 396, 424, 456, 492, 532, 572, 616, 664, 716, 772, 832, 896, 960, 1024)
_B8 = (0, 12, 24, 36, 48, 60, 72, 84, 96, 108, 120, 132, 144, 156, 172, 188, 204, 220, 236, 252, 268, 288, 308, 328, 348,
       372, 396, 420, 448, 476, 508, 544, 580, 620, 664, 712, 764, 820, 880, 944, 1024)
AAC_BANDS = {96000: _B96, 88200: _B96, 64000: _B64, 48000: _B48, 44100: _B48, 32000: _B32, 24000: _B24, 22050: _B24,
             16000: _B16, 12000: _B16, 11025: _B16, 8000: _B8}
# Spectral codebook 1 (four lines to a code, each -1, 0 or 1): the code, of 5 bits, for one line at +1 or -1 and the
# other three at zero, by (the line's place among the four, its sign). Four zeros are the single bit 0.
_AAC_ONE = {(0, 1): 0x10, (0, -1): 0x11, (1, 1): 0x13, (1, -1): 0x17, (2, 1): 0x16, (2, -1): 0x15, (3, 1): 0x14,
            (3, -1): 0x12}


def _ics_none(b):
    """An individual_channel_stream with no scale-factor bands (max_sfb = 0), so every spectral line is zero: 22 bits."""
    b.put(100, 8)                                 # global_gain (any value: no band uses it)
    b.put(0, 1); b.put(0, 2); b.put(0, 1)         # ics_reserved_bit, window_sequence ONLY_LONG, window_shape sine
    b.put(0, 6); b.put(0, 1)                      # max_sfb = 0, predictor_data_present
    b.put(0, 1); b.put(0, 1); b.put(0, 1)         # pulse, tns, gain control: none


def _ics_line(b, bands, line, sign, sf):
    """An individual_channel_stream whose one spectral line `line` is +1 or -1 (`sign`) at scale factor `sf`, and every
    other line zero: the bands below the line's in a section of the zero codebook, its own band in codebook 1."""
    band = max(i for i in range(len(bands) - 1) if bands[i] <= line)
    b.put(sf, 8)                                  # global_gain: the band's scale factor
    b.put(0, 1); b.put(0, 2); b.put(0, 1)         # ics_reserved_bit, window_sequence ONLY_LONG, window_shape sine
    b.put(band + 1, 6); b.put(0, 1)               # max_sfb, predictor_data_present
    n = band
    if n:                                         # a section of `band` bands in codebook 0: its length in 5-bit
        b.put(0, 4)                               # pieces, 31 meaning "and more"
        while n >= 31:
            b.put(31, 5)
            n -= 31
        b.put(n, 5)
    b.put(1, 4); b.put(1, 5)                      # a section of one band in codebook 1
    b.put(0, 1)                                   # its scale factor: no difference from global_gain
    b.put(0, 1); b.put(0, 1); b.put(0, 1)         # pulse, tns, gain control: none
    for q in range(bands[band], bands[band + 1], 4):
        if q <= line < q + 4:
            b.put(_AAC_ONE[(line - q, sign)], 5)
        else:
            b.put(0, 1)


def _aac_frame(channels, size, ics=None):
    """One AAC-LC frame (a raw_data_block, ISO/IEC 14496-3) of exactly `size` bytes: each channel written by
    `ics(bits, element)`, then fill elements to make up the size. Written to the same length as the frame it replaces,
    so the file's tables of frame sizes and positions are unchanged; None when `size` is too small to hold it.

    With no `ics`, the smallest silent frame the format has: a pair's two channels share one window description
    (common_window), with no scale-factor bands. It is what an encoder writes for silence, 6 bytes for two channels."""
    if channels not in AAC_ELEMENTS:
        return None
    b, tags = _Bits(), {}
    for el in AAC_ELEMENTS[channels]:
        b.put(_ID[el], 3)
        b.put(tags.get(el, 0), 4)
        tags[el] = tags.get(el, 0) + 1
        if el == "CPE" and ics is None:
            b.put(1, 1)                           # common_window = 1: one ics_info for the pair
            b.put(0, 1); b.put(0, 2); b.put(0, 1); b.put(0, 6); b.put(0, 1)   # as in _ics_none: max_sfb = 0
            b.put(0, 2)                           # ms_mask_present: none
            for _ in range(2):
                b.put(100, 8)                     # global_gain
                b.put(0, 1); b.put(0, 1); b.put(0, 1)     # pulse, tns, gain control: none
        elif el == "CPE":
            b.put(0, 1)                           # common_window = 0
            ics(b, el); ics(b, el)
        else:
            (ics or (lambda b_, el_: _ics_none(b_)))(b, el)
    room = 8 * size - (len(b.bits) + 3)           # bits left after the elements and ID_END
    if room < 0:
        return None
    while room > 7:                               # fill elements; byte alignment takes the last 0-7 bits
        cnt = (room - 7) // 8
        if cnt <= 14:
            b.put(_ID["FIL"], 3); b.put(cnt, 4)
            room -= 7 + 8 * cnt
        else:
            cnt = min(269, (room - 15) // 8)      # count 15 + esc_count: 14 to 269 bytes
            b.put(_ID["FIL"], 3); b.put(15, 4); b.put(cnt - 14, 8)
            room -= 15 + 8 * cnt
        if cnt:
            b.put(0, 4); b.put(0, 4)              # extension_type EXT_FILL, fill_nibble
            for _ in range(cnt - 1):
                b.put(0xA5, 8)                    # fill_byte
    b.put(_ID["END"], 3)
    out = b.bytes()
    return out if len(out) == size else None


@functools.lru_cache(maxsize=None)
def aac_silence(channels, size):
    """One AAC-LC frame of exactly `size` bytes that decodes to silence: every channel with no scale-factor bands
    (max_sfb = 0), so every spectral line is zero. None when `size` is too small to hold one: under 4 bytes for one
    channel, 6 for two (a frame of coded silence, as encoders write it, is replaced by one of its own size)."""
    return _aac_frame(channels, size, lambda b, el: _ics_none(b)) or _aac_frame(channels, size)


def tone_line(rate):
    """(the spectral line, its frequency in Hz) of the tone in AAC at sampling rate `rate`: the line nearest TONE_HZ.
    A run of frames with line j alone, the same in every frame when j is even and its sign turned from each frame to
    the next when j is odd, decodes to a steady sine at j * rate / 2048 Hz exactly: in the overlap of two frames one
    frame's half window falls as a cosine and the next's rises as a sine, and line j's two waves there are a quarter
    turn apart, so their sum is one sine of constant size (measured: test_redact, at every rate of AAC_BANDS)."""
    line = round(TONE_HZ * 2 * AAC_FRAME / rate)
    return line, line * rate / (2 * AAC_FRAME)


@functools.lru_cache(maxsize=None)
def aac_tone(channels, size, rate, sign=1, quiet=0):
    """One AAC-LC frame of exactly `size` bytes for a run that decodes to the tone (`tone_line`): one spectral line at
    +1 or -1 (`sign`) in every channel but the bass (LFE), which is silent, at TONE_LEVEL, or `quiet` scale-factor
    steps under it (each a factor 2 ** -0.25; TONE_QUIET of them a quarter). None when `size` is too small (under 8
    bytes for one channel, 14 for two, 38 for six) or the rate has no table."""
    bands = AAC_BANDS.get(rate)
    if bands is None:
        return None
    line, _ = tone_line(rate)
    sf = TONE_SF - int(quiet)
    return _aac_frame(channels, size, lambda b, el: _ics_none(b) if el == "LFE" else _ics_line(b, bands, line, sign, sf))


def tone_left(x, hz, rate, frame=None, start=0):
    """The largest sample left of `x` (one row a moment, one column a channel) once the tone at `hz` is taken out of
    it: what is there besides the tone. The tone is fitted to each piece of `x` by least squares and the fit taken
    away, so its size and start need not be known, and may change from piece to piece.

    AAC (`frame` its length in samples, 1024, and `start` the row of `x` at which a frame starts): in a run of the
    tone's frames (`aac_tone`), whatever the size of each, the samples of one frame are exactly the sum of two sines,
    at the tone's line and at the coder's next line (half the sampling rate over `frame` higher), which sounds only
    while the tone changes size. Each frame is fitted with those two, and the tone's own copies leave the decoder's
    rounding, 1e-7. Anything else is left whole, but for what lies within some 50 Hz of the two lines.

    PCM (no `frame`): pieces of TONE_FIT s, each fitted with a sine at hz whose size and start may drift evenly
    across the piece. A steady tone leaves its rounding, and `tone_envelope`'s slow change of size 1.3e-5; the fit
    takes with it what lies within some 200 Hz of the tone."""
    x = np.asarray(x, np.float64)
    x = x[:, None] if x.ndim == 1 else x
    w = 2 * np.pi * hz / rate
    if frame:
        n, t = int(frame), np.arange(int(frame))
        A = np.stack([np.cos(w * t), np.sin(w * t), np.cos((w + np.pi / n) * t), np.sin((w + np.pi / n) * t)], 1)
        first = int(start) % n
    else:
        n = max(16, round(TONE_FIT * rate))
        t = np.arange(n) - (n - 1) / 2
        A = np.stack([np.cos(w * t), np.sin(w * t), t / n * np.cos(w * t), t / n * np.sin(w * t)], 1)
        first = 0
    k = max(0, len(x) - first) // n
    left = 0.0
    if k:
        X = x[first:first + k * n].reshape(k, n, -1)
        left = float(np.abs(X - A @ (np.linalg.pinv(A) @ X)).max())
    for part in (x[:first], x[first + k * n:]):    # a part of a frame at either end: the same sines span it
        if len(part) >= 2 * A.shape[1]:
            Ap = A[:len(part)]
            left = max(left, float(np.abs(part - Ap @ (np.linalg.pinv(Ap) @ part)).max()))
    return left


def tone_envelope(t, t0, t1):
    """The tone's size (of full scale) at times `t` (s) in a span from t0 to t1, for PCM: TONE_LEVEL, a quarter of it
    between the first and the last TONE_EDGE s of a span longer than TONE_LONG, and rising from nothing and falling to
    it over TONE_RAMP[0] s at the span's ends (a raised cosine), so that the tone starts and stops without a click."""
    t = np.asarray(t, float)

    def step(x, w):                               # 0 below 0, 1 above w, half a cosine between
        return 0.5 - 0.5 * np.cos(np.pi * np.clip(x / w, 0.0, 1.0))
    ramp = min(TONE_RAMP[0], (t1 - t0) / 4)
    env = step(t - t0, ramp) * step(t1 - t, ramp)
    if t1 - t0 > TONE_LONG:
        body = step(t - (t0 + TONE_EDGE), TONE_RAMP[1]) * step((t1 - TONE_EDGE) - t, TONE_RAMP[1])
        env = env * (1.0 - (1.0 - 2.0 ** (-TONE_QUIET / 4)) * body)
    return TONE_LEVEL * env


def _pcm_bytes(x, kind, bits, big):
    """Samples `x` (-1 to 1; one row a moment, one column a channel) as PCM: signed or unsigned whole numbers or
    floats (`kind` s, u, f) of `bits` bits, the high byte first with `big`."""
    if kind == "f":
        return np.ascontiguousarray(x.astype((">" if big else "<") + f"f{bits // 8}")).tobytes()
    v = np.rint(x * (2 ** (bits - 1) - 1)).astype(np.int64) + (2 ** (bits - 1) if kind == "u" else 0)
    raw = v.astype("<i8").reshape(-1).view(np.uint8).reshape(-1, 8)[:, :bits // 8]
    return np.ascontiguousarray(raw[:, ::-1] if big else raw).tobytes()


def sound_refusal(info, suffix, tone=False):
    """Why the sound of a file probed as `info`, copied to a file ending `suffix`, cannot be silenced (or, with `tone`,
    covered by a tone) in place: a short clause for a sentence (the window's "not here, since ..."), or None where it
    can. `mute` raises for the same cases."""
    sound = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    if not sound:
        return "it has no sound"
    if suffix not in MP4_LIKE:
        return f"the sound of a {suffix} file cannot be changed where it lies"
    for s in sound:
        codec = s.get("codec_name", "")
        if codec == "aac":
            if s.get("profile") != "LC":
                return f"its sound is {s.get('profile')} AAC, which is not written here"
            if int(s.get("channels") or 0) not in AAC_ELEMENTS:
                return f"its sound has {s.get('channels')} channels, a layout not written here"
            if tone and int(s.get("sample_rate") or 0) not in AAC_BANDS:
                return f"the tone is not written for sound sampled at {s.get('sample_rate')} Hz"
        elif not re.fullmatch(PCM, codec):
            return f"its sound is stored as {codec}, not as AAC-LC or PCM"
    return None


def mute(path, t0, t1, tone=False):
    """Silence [t0, t1) seconds of every sound stream of `path` (an MP4 or MOV), in place, changing only the bytes
    of the coded frames that carry it; with `tone`, a steady tone in place of silence. `t1` None is the sound's end.
    Returns, for each stream, what was changed and what is now silent (`silent_s`) or the tone alone (`tone_s`).

    AAC overlaps each frame with the next: a frame's coded block sounds over its own 1024 samples and the next 1024.
    So the frames over [t0, t1) and the one before are replaced, the span sounds as exact zeros, and the samples
    changed run from one frame before it to the end of the frame that holds t1 (at most 21 ms either side at 48 kHz).
    PCM is set to zero over the span alone.

    The tone (TONE_HZ, TONE_LEVEL, and the quieter body of a long span) is, in AAC, one spectral line a frame
    (`aac_tone`), which nothing of the sound that was there survives; over the frame before the span and the frame
    after it, the tone rises and falls as the original fades, and inside a long span it falls to its quieter size a
    scale-factor step a frame. A coded frame too small to hold the tone is coded silence (6 to 9 bytes for two
    channels, where the tone needs 14): an encoder starts or ends with one, and real recordings hold a few where the
    sound was silent (10 of 1,486 frames in one of the field set's files). Such a frame is made silent and counted
    (`frames_silent`), and the tone dips for that frame, 21 ms at 48 kHz. Where more than half the span's frames are
    such, the tone is refused: it would be silent most of the time, and silence is what it is there not to be mistaken
    for. In PCM it is a sine written over the span's samples (`tone_envelope`), the same in every channel."""
    info = probe(path)
    done = []
    with open(path, "r+b") as f:
        for s in info["streams"]:
            if s.get("codec_type") != "audio":
                continue
            codec, rate, ch = s.get("codec_name", ""), int(s["sample_rate"]), int(s["channels"])
            tb = Fraction(s["time_base"])
            pk = packets(path, s["index"])
            if not pk:
                continue
            end = max(p + d for p, d, _, _ in pk)
            a, b = Fraction(t0) / tb, (end if t1 is None else Fraction(t1) / tb)
            if codec == "aac":
                if s.get("profile") != "LC":
                    raise Stop(f"stream {s['index']} is {s.get('profile')} AAC; --mute writes AAC-LC frames only")
                hit = [i for i, (p, d, _, _) in enumerate(pk) if p < b and p + d > a]
                if not hit:
                    continue
                idx = list(range(max(0, hit[0] - 1), hit[-1] + 1))
                first, last = pk[idx[0]], pk[idx[-1]]
                silent = (pk[idx[1]][0] if len(idx) > 1 else last[0] + last[1], last[0] + last[1])
                changed = (first[0], last[0] + 2 * last[1])
                long = tone and (silent[1] - silent[0]) * tb > TONE_LONG
                frame_s = Fraction(AAC_FRAME, rate)
                if tone:
                    if rate not in AAC_BANDS:
                        raise Stop(f"stream {s['index']} is sampled at {rate} Hz, a rate --tone is not written for")
                    if sorted(d for _, d, _, _ in pk)[len(pk) // 2] * tb * rate != AAC_FRAME:
                        raise Stop(f"stream {s['index']}: its coded frames are not {AAC_FRAME} samples long, and --tone "
                                   "writes such frames only")
                    line, hz = tone_line(rate)
                small, writes = 0, []
                for k, i in enumerate(idx):
                    p, d, pos, size = pk[i]
                    if tone:                      # the sign turns with an odd line; inside a long span, away from its
                        deep = min((p - silent[0]) * tb, (silent[1] - p - d) * tb) - TONE_EDGE    # ends, a step
                        quiet = min(TONE_QUIET, int(deep // frame_s) + 1) if long and deep >= 0 else 0   # quieter a frame
                        frame = aac_tone(ch, size, rate, -1 if line % 2 and k % 2 else 1, quiet)
                        if frame is None and aac_silence(ch, size) is not None:
                            frame = aac_silence(ch, size)     # too small for the tone (coded silence, or the frame
                            small += 1                        # an encoder starts or ends with): silent, and counted
                    else:
                        frame = aac_silence(ch, size)
                    if frame is None:
                        raise Stop(f"stream {s['index']}: the coded frame at {float(p * tb):.3f} s is too short "
                                   f"({size} bytes) to hold a {'frame of the tone' if tone else 'silent frame'}")
                    writes.append((pos, frame))
                if 2 * small > len(idx):
                    raise Stop(f"stream {s['index']}: most of the sound there ({small} of {len(idx)} coded frames) is "
                               "coded as silence, in frames too short to hold the tone; it can be muted instead, or "
                               "left as it is")
                for pos, frame in writes:         # nothing is written unless every frame can be
                    f.seek(pos)
                    f.write(frame)
                span = [float(silent[0] * tb), float(silent[1] * tb)]
                rec = dict(stream=s["index"], codec="aac", frames_replaced=len(idx),
                           changed_s=[float(changed[0] * tb), float(changed[1] * tb)])
                if tone:
                    rec["frames_silent"] = small
            elif re.fullmatch(PCM, codec):
                kind, bits, order = re.fullmatch(PCM, codec).groups()
                width = int(bits) // 8
                zero = _pcm_bytes(np.zeros((1, 1)), kind, int(bits), order == "be")
                lo_s, hi_s = float(a * tb), float(b * tb)
                hz = float(TONE_HZ)
                for p, d, pos, size in pk:
                    lo, hi = max(a, p), min(b, p + d)
                    if hi <= lo:
                        continue
                    s0, s1 = math.ceil((lo - p) * tb * rate), math.ceil((hi - p) * tb * rate)
                    s1 = min(s1, size // (width * ch))
                    if s1 <= s0:
                        continue
                    f.seek(pos + s0 * width * ch)
                    if tone:
                        t = float(p * tb) + np.arange(s0, s1) / rate
                        x = tone_envelope(t, lo_s, hi_s) * np.sin(2 * np.pi * TONE_HZ * (t - lo_s))
                        f.write(_pcm_bytes(np.repeat(x[:, None], ch, 1), kind, int(bits), order == "be"))
                    else:
                        f.write(zero * ((s1 - s0) * ch))
                span = [lo_s, hi_s]
                rec = dict(stream=s["index"], codec=codec, changed_s=[lo_s, hi_s])
            else:
                raise Stop(f"stream {s['index']} is {codec}; --mute writes AAC-LC and PCM only")
            if tone:
                level = 20 * math.log10(TONE_LEVEL)
                rec.update(how="tone", tone_s=span, tone_hz=hz, tone_db=round(level, 1),
                           tone_quiet_db=round(level - 5 * TONE_QUIET * math.log10(2), 1)
                           if span[1] - span[0] > TONE_LONG else None)
            else:
                rec.update(silent_s=span)
            done.append(rec)
    return done


# ---------------------------------------------------------------------------------------------------- the check

def _decode(path, index, pix_fmt):
    return subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-noautorotate", "-i", str(path), "-map",
                             f"0:{index}", "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"],
                            stdout=subprocess.PIPE)


def _samples(path, index, ch=1, chunk=1 << 20):
    """Stream `index` decoded, as 32-bit floats, in chunks of whole moments (`ch` values each)."""
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", f"0:{index}",
                          "-f", "f32le", "-c:a", "pcm_f32le", "-"], stdout=subprocess.PIPE)
    try:
        while True:
            b = p.stdout.read(chunk // ch * ch * 4)
            if not b:
                break
            yield np.frombuffer(b[:len(b) // 4 * 4], "<f4")
    finally:
        p.stdout.close()
        p.wait()


def compare_pictures(a, b, va, vb, boxes, progress=None, stop=None):
    """Frame by frame, both decoded in the original's format: how many frames differ at all, and outside the boxes
    the number of pixels that differ and the largest difference; inside, the share of pixels at black. `progress(n)`
    is told the frames compared now and then; `stop`, when set, ends it with `Cancelled`."""
    pix_fmt, W, H = va["pix_fmt"], int(va["width"]), int(va["height"])
    full = pix_fmt.startswith("yuvj") or va.get("color_range") == "pc"
    lay = Layout(pix_fmt, W, H, full)
    pa, pb = _decode(a, va["index"], pix_fmt), _decode(b, vb["index"], pix_fmt)
    n = frames_differ = out_px = out_max = in_px = in_black = 0
    changed_frames_outside = []
    bbox = None
    try:
        while True:
            ba, bb = pa.stdout.read(lay.size), pb.stdout.read(lay.size)
            if not ba or not bb or len(ba) < lay.size or len(bb) < lay.size:
                break
            n += 1
            if n % 50 == 0:
                _cancel(stop, CHECK_STOPPED)
                if progress:
                    progress(n)
            if ba == bb:
                continue
            frames_differ += 1
            rects = rects_at(boxes, n, W, H, lay.sx, lay.sy) if boxes else []
            masks = lay.mask(rects)
            black = lay.black
            outside_here = 0
            for k, (x, y, m) in enumerate(zip(lay.planes(ba), lay.planes(bb), masks)):
                d = x != y
                o = d & ~m
                c = int(o.sum())
                if c:
                    outside_here += c
                    out_max = max(out_max, int(np.abs(x.astype(np.int32) - y.astype(np.int32))[o].max()))
                    if k == 0:
                        ys, xs = np.nonzero(o)
                        r = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
                        bbox = r if bbox is None else (min(bbox[0], r[0]), min(bbox[1], r[1]),
                                                       max(bbox[2], r[2]), max(bbox[3], r[3]))
                if m.any():
                    in_px += int(m.sum())
                    in_black += int((y[m] == black[k]).sum())
            if outside_here:
                out_px += outside_here
                changed_frames_outside.append(n)
    except Cancelled:
        for p in (pa, pb):                            # ended at once, not left to fail on a closed pipe
            vclip.end(p, hard=True)                   # with what it started (a shim's ffmpeg, WG5)
        raise
    finally:
        for p in (pa, pb):
            p.stdout.close()
            p.wait()
    return dict(frames_compared=n, frames_differing=frames_differ, frames_changed_outside_boxes=len(changed_frames_outside),
                first_frame_changed_outside=changed_frames_outside[0] if changed_frames_outside else None,
                pixels_changed_outside_boxes=out_px, largest_change_outside_boxes=out_max,
                changed_area_outside_boxes=list(bbox) if bbox else None,
                share_black_inside_boxes=round(in_black / in_px, 6) if in_px else None)


def compare_sound(a, b, sa, sb, mutes=(), stop=None, held=()):
    """The two sound streams: coded frames alike (none decoded), else their samples, where they differ. `mutes` are
    the record's [start, end) spans of samples it changed (seconds): differences outside them are counted apart, with
    their largest size, because a decoder can differ there although the coded frames are the original's (AAC's
    noise substitution draws random noise, and its draws shift after an edit).

    PCM has no coded frames: a demuxer cuts its samples into packets where the file's chunks lie, and a copy's chunks
    can lie elsewhere (a sound resampled to 44.1 kHz came back in other packets, with every sample kept). So PCM is
    compared by its stored bytes whole, then sample by sample (as 32-bit floats: exact to 24 bits).

    Times are turned into decoded samples by the copy's decoded frames (`decoded_frames`).

    `held` are the record's spans that are silent or the tone alone ({how, s, hz}): what the copy holds in each is
    measured, an AAC frame in from either end (in PCM, past the tone's rise and fall too). For silence, the largest
    sample. For a tone, the largest sample left once the tone is taken out (`tone_left`; in AAC frame by frame, on the
    grid of the coded frames' times): what is there besides the tone. `ok` is at most TONE_CLEAN of either (for PCM
    of few bits, its rounding), and for a tone a peak between half its quiet level and one and a half times its
    level."""
    res = dict(stream=sa["index"], codec=[sa.get("codec_name"), sb.get("codec_name")],
               sample_rate_hz=[int(sa["sample_rate"]), int(sb["sample_rate"])],
               channels=[int(sa["channels"]), int(sb["channels"])])
    (tba, ha), hb = packet_hashes(a, sa["index"], with_tb=True), packet_hashes(b, sb["index"])
    same_setup = (sa.get("codec_name") == sb.get("codec_name") and sa.get("extradata_hash") == sb.get("extradata_hash")
                  and res["sample_rate_hz"][0] == res["sample_rate_hz"][1] and res["channels"][0] == res["channels"][1])
    res["coded_frames"] = [len(ha), len(hb)]
    res["coded_frames_identical"] = same_setup and ha == hb
    if same_setup and re.fullmatch(PCM, sa.get("codec_name") or ""):
        res["pcm"] = True
        res["coded_frames_identical"] = bool(ha == hb or stream_md5(a, sa["index"]) == stream_md5(b, sb["index"]))
    elif same_setup and len(ha) == len(hb):
        res["coded_frames_replaced"] = sum(x != y for x, y in zip(ha, hb))
        if mutes and tba:                         # replaced frames that start more than an AAC frame from every mute
            pad = Fraction(2 * AAC_FRAME, int(sa["sample_rate"]))
            res["coded_frames_replaced_outside_mutes"] = sum(
                1 for x, y in zip(ha, hb) if x != y
                and not any(Fraction(t0) - pad <= x[0] <= Fraction(t1) + pad for t0, t1 in mutes))
    if res["coded_frames_identical"]:
        res.update(samples_changed=0, changed_spans_s=[])
        return res
    if res["sample_rate_hz"][0] != res["sample_rate_hz"][1] or res["channels"][0] != res["channels"][1]:
        res["resampled"] = res["sample_rate_hz"][0] != res["sample_rate_hz"][1]
        return res                                # not sample for sample: nothing more to compare here
    ch, rate = res["channels"][0], res["sample_rate_hz"][0]
    gap = rate // 100                             # differences closer than 10 ms are one span
    na = nb = changed = 0                         # samples (per channel) in each, and those that differ
    spans = []
    pcm = re.fullmatch(PCM, sb.get("codec_name") or "")
    # where a time lies among the copy's decoded samples (rows): from its decoded frames' own times and lengths
    frames = None
    if mutes or held:
        try:
            frames = decoded_frames(b, sb["index"])
        except Stop:
            pass
    if frames:
        at = [float(t) for t, _ in frames]
        first = np.concatenate([[0], np.cumsum([n for _, n in frames])]).tolist()

        def row(t):
            k = bisect.bisect_right(at, float(t)) - 1
            if k < 0:
                return 0
            return first[k] + min(frames[k][1], max(0, round((float(t) - at[k]) * rate)))
    else:                                         # no frame times: the first row sounds at the stream's start
        try:
            t_first = Fraction(int(sb.get("start_pts") or 0)) * Fraction(sb.get("time_base") or 1)
        except (ValueError, ZeroDivisionError):
            t_first = Fraction(0)

        def row(t):
            return round((Fraction(t) - t_first) * rate)
    edits = [(row(t0), row(t1)) for t0, t1 in mutes]
    outside, outside_peak = 0, 0.0
    grid = None                                   # AAC: a row at which a coded frame's samples start
    if sb.get("codec_name") == "aac" and any(sp.get("how") == "tone" for sp in held):
        if frames:
            grid = first[min(1, len(frames) - 1)] % AAC_FRAME
        else:
            try:
                grid = row(packets(b, sb["index"])[0][0] * Fraction(sb["time_base"])) % AAC_FRAME
            except (Stop, IndexError, KeyError, ValueError, ZeroDivisionError):
                pass
    inside = []
    for sp in held:
        how = sp.get("how") or "silence"
        trim = AAC_FRAME + (math.ceil((TONE_RAMP[0] + TONE_FIT) * rate) if pcm and how == "tone" else 0)
        inside.append(dict(how=how, s=list(sp["s"]), hz=sp.get("hz"), samples=0, peak=0.0, left=0.0,
                           frames_silent=sp.get("frames_silent", 0),
                           rows=(row(sp["s"][0]) + trim, row(sp["s"][1]) - trim)))
    from itertools import zip_longest
    for xa, xb in zip_longest(_samples(a, sa["index"], ch), _samples(b, sb["index"], ch)):
        _cancel(stop, CHECK_STOPPED)
        xa = np.zeros(0, "<f4") if xa is None else xa
        xb = np.zeros(0, "<f4") if xb is None else xb
        for sp in inside:                         # the copy's samples inside a silent or tone span
            lo, hi = max(sp["rows"][0], nb) - nb, min(sp["rows"][1], nb + len(xb) // ch) - nb
            if hi - lo < 3:
                continue
            y = xb[:len(xb) // ch * ch].reshape(-1, ch)[lo:hi].astype(np.float64)
            sp["samples"] += hi - lo
            sp["peak"] = max(sp["peak"], float(np.abs(y).max()))
            if sp["how"] == "tone" and grid is not None:
                sp["left"] = max(sp["left"], tone_left(y, sp["hz"], rate, AAC_FRAME, grid - (nb + lo)))
            elif sp["how"] == "tone":
                sp["left"] = max(sp["left"], tone_left(y, sp["hz"], rate))
        k = min(len(xa), len(xb)) // ch * ch      # the chunks are the same length until one stream ends
        dk = np.abs(xa[:k].reshape(-1, ch) - xb[:k].reshape(-1, ch)).max(1)
        rows = np.nonzero(dk > 0)[0] + na
        far = np.ones(len(rows), bool)
        for e0, e1 in edits:
            far &= (rows < e0) | (rows >= e1)
        if far.any():
            outside += int(far.sum())
            outside_peak = max(outside_peak, float(dk[rows[far] - na].max()))
        extra = max(len(xa), len(xb)) // ch - k // ch
        if extra:                                 # one stream runs on: every sample past the other's end differs
            rows = np.concatenate([rows, na + k // ch + np.arange(extra)])
        changed += len(rows)
        if len(rows):
            cut = np.nonzero(np.diff(rows) > gap)[0]
            for s0, s1 in zip(np.r_[rows[0], rows[cut + 1]].tolist(), np.r_[rows[cut], rows[-1]].tolist()):
                if spans and s0 - spans[-1][1] <= gap:
                    spans[-1][1] = s1
                else:
                    spans.append([s0, s1])
        na += len(xa) // ch
        nb += len(xb) // ch
    if edits:
        res.update(samples_changed_outside_mutes=outside, largest_change_outside_mutes=outside_peak)
    clean = max(TONE_CLEAN, 8 * 2.0 ** -int(pcm.group(2))) if pcm and pcm.group(1) != "f" else TONE_CLEAN
    for sp in inside:
        del sp["rows"]
        if sp["how"] == "tone":
            sp["ok"] = bool(sp["samples"] == 0 or (sp["left"] <= clean and TONE_LEVEL * 2.0 ** (-TONE_QUIET / 4) / 2
                                                   <= sp["peak"] <= 1.5 * TONE_LEVEL))
        else:
            sp["ok"] = bool(sp["peak"] <= clean)
            del sp["left"], sp["hz"], sp["frames_silent"]
    if inside:
        res["spans"] = inside
    res.update(samples=[na, nb], samples_changed=changed,
               changed_spans_s=[[round(s / rate, 6), round((e + 1) / rate, 6)] for s, e in spans])
    return res


def check(original, copy, record=None, progress=None, stop=None):
    """What `copy` changed from `original`, as a Found. `record` (a redaction's, or None) gives the boxes, so that the
    pixels inside them are not counted as changes, and the mutes. `progress(frames compared, frames)` is called as the
    pictures are compared, if given; `stop` (a threading.Event), when set, ends it with `Cancelled`."""
    _cancel(stop, CHECK_STOPPED)
    ia, ib = probe(original), probe(copy)
    va, vb = main_video(ia), main_video(ib)
    boxes = []
    for spec in (record or {}).get("boxes", []):
        if "track" in spec:
            boxes.append(TrackBox(spec["track"], spec["w"], spec["h"]))
        else:
            fr = spec.get("frames") or [None, None]
            boxes.append(Box(spec["x"], spec["y"], spec["w"], spec["h"], *fr))
    ra, rb = _rate(va.get("r_frame_rate")), _rate(vb.get("r_frame_rate"))
    ta, tb_ = Fraction(va["time_base"]), Fraction(vb["time_base"])
    pa, pb = packet_times(original, va["index"]), packet_times(copy, vb["index"])
    times_a, times_b = [p * ta for p in pa], [p * tb_ for p in pb]
    f = dict(original=str(original), copy=str(copy),
             size_px=[[int(va["width"]), int(va["height"])], [int(vb["width"]), int(vb["height"])]],
             pix_fmt=[va.get("pix_fmt"), vb.get("pix_fmt")], codec=[va.get("codec_name"), vb.get("codec_name")],
             frames=[len(pa), len(pb)])
    (fa, ha), (fb, hb) = _rate_of(ra, times_a), _rate_of(rb, times_b)
    f["frame_rate"] = [fa, fb]
    if ha or hb:                                        # a header whose rate the frames' own times do not bear out
        f["header_frame_rate"] = [str(ra), str(rb)]
    f["same_size"] = f["size_px"][0] == f["size_px"][1]
    f["sample_aspect_ratio"] = [sar_of(va), sar_of(vb)]
    f["frames_at_their_times"] = sum(x == y for x, y in zip(times_a, times_b))
    f["frame_for_frame"] = f["same_size"] and len(pa) == len(pb)
    f["every_frame_at_its_time"] = f["frame_for_frame"] and f["frames_at_their_times"] == len(pa)
    if f["frame_for_frame"] and va.get("pix_fmt") == vb.get("pix_fmt") and va.get("pix_fmt") in PLANAR:
        f["picture"] = compare_pictures(original, copy, va, vb, boxes, stop=stop,
                                        progress=(lambda k: progress(k, len(pa))) if progress else None)
    # sound: the n-th sound stream of each
    sa = [s for s in ia["streams"] if s.get("codec_type") == "audio"]
    sb = [s for s in ib["streams"] if s.get("codec_type") == "audio"]
    muted, held = {}, {}
    for m in (record or {}).get("mutes", []):
        muted.setdefault(m["stream"], []).append(tuple(m["changed_s"]))
        held.setdefault(m["stream"], []).append(dict(how=m.get("how", "silence"), hz=m.get("tone_hz"),
                                                     s=m.get("tone_s") or m.get("silent_s") or m["changed_s"],
                                                     frames_silent=m.get("frames_silent", 0)))
    # (a record numbers a stream as the copy does: the copy puts the picture first, where an original may not)
    f["sound"] = [compare_sound(original, copy, x, y, muted.get(y["index"], ()), stop=stop,
                                held=held.get(y["index"], ())) for x, y in zip(sa, sb)]
    f["sound_streams"] = [len(sa), len(sb)]
    # every other stream: kept as it was, changed, or left out
    others = []
    for s in ia["streams"]:
        if s["index"] == va["index"] or s.get("codec_type") == "audio":
            continue
        same_kind = [t for t in ib["streams"] if t.get("codec_type") == s.get("codec_type")
                     and t.get("codec_name") == s.get("codec_name") and t["index"] != vb["index"]]
        state = "left out"
        if same_kind and not s.get("disposition", {}).get("attached_pic"):
            state = ("kept as it was" if any(packet_hashes(copy, t["index"]) == packet_hashes(original, s["index"])
                                             for t in same_kind) else "changed")
        others.append(dict(stream=s["index"], kind=s.get("codec_type"), codec=s.get("codec_name"), state=state))
    f["other_streams"] = others
    # a tag's name is compared whatever its case: Matroska writes names in capitals (WMV's IsVBR comes back ISVBR)
    tga = {k.lower(): v for k, v in (ia.get("format", {}).get("tags") or {}).items()}
    tgb = {k.lower(): v for k, v in (ib.get("format", {}).get("tags") or {}).items()}
    asked = {k.lower() for k in (record or {}).get("tags_left_out", [])}   # left out as asked: not a change
    f["tags_left_out"] = sorted(k for k in tga if k in asked and k not in tgb and k not in CONTAINER_TAGS)
    f["tags_changed"] = sorted(k for k in set(tga) | set(tgb) if tga.get(k) != tgb.get(k) and k not in CONTAINER_TAGS
                               and k not in f["tags_left_out"])
    if record:
        f["record"] = {k: record[k] for k in ("boxes", "mutes", "codec", "streams_left_out", "tags_left_out")
                       if k in record}
    f["boxes_partial"] = boxes_partial(record, len(pa), f["frame_rate"][0])
    return Found("redact", fields=f, notes=[])


def boxes_partial(record, n, rate):
    """The boxes that cover only some of the n frames, with the frames and seconds they cover. Whatever such a box hides
    shows in the other frames: a box that follows a track covers only the track's frames, and a track that starts after
    its object first shows leaves it visible until then."""
    try:
        r = Fraction(rate)
    except (ValueError, ZeroDivisionError, TypeError):
        r = None
    out = []
    for spec in (record or {}).get("boxes", []):
        fr = spec.get("frames") or [None, None]
        a, b = fr[0] or 1, fr[1] or n
        if a <= 1 and b >= n:
            continue
        name = (f"following {Path(spec['track']).name}" if "track" in spec
                else f"{spec['x']},{spec['y']},{spec['w']},{spec['h']}")
        out.append(dict(box=name, track="track" in spec, frames=[a, b],
                        seconds=[round(float((a - 1) / r), 3), round(float((b - 1) / r), 3)] if r else None))
    return out


def _db(x):
    return f"{20 * math.log10(x):.0f} dB relative to full scale" if x > 0 else "nothing at all"


def spans_said(s):
    """(what was done to one sound stream's muted spans, in a few words; what the check measured inside them, as
    sentences): silence, the tone, or both."""
    spans = s.get("spans", [])
    kinds = {sp["how"] for sp in spans} or {"silence"}
    if s.get("pcm"):
        did = ("the muted span's samples set to silence" if kinds == {"silence"} else "the muted span's samples replaced "
               "by a tone" if kinds == {"tone"} else "the muted spans' samples set to silence or replaced by a tone")
    else:
        did = ("silencing the muted span" if kinds == {"silence"} else "putting a tone over the muted span"
               if kinds == {"tone"} else "silencing or putting a tone over the muted spans")
    held = []
    for sp in spans:
        if not sp.get("samples"):
            continue
        t = f"From {sp['s'][0]:.3f} to {sp['s'][1]:.3f} s it "
        if sp["how"] == "tone":
            small = sp.get("frames_silent")
            dips = (f" ({small} of its coded frames, too small to hold the tone, {'was' if small == 1 else 'were'} made "
                    "silent)" if small else "")
            held.append(t + (f"holds only the tone ({sp['hz']:,.0f} Hz){dips}." if sp["ok"] else "does not hold the "
                             f"tone alone: with a {sp['hz']:,.0f} Hz sine taken out, {_db(sp['left'])} is left, and its "
                             f"peak is {_db(sp['peak'])}{dips}."))
        else:
            held.append(t + ("is silent." if sp["ok"] else f"is not silent: its peak is {_db(sp['peak'])}."))
    return did, " ".join(held)


def said(f):
    """The check, for a person: one line for each thing that a redaction could have changed."""
    lines = []
    if not f["frame_for_frame"]:
        why = []
        if not f["same_size"]:
            why.append("size {}x{} -> {}x{}".format(*f["size_px"][0], *f["size_px"][1]))
        if f["frames"][0] != f["frames"][1]:
            why.append(f"frames {f['frames'][0]} -> {f['frames'][1]}")
        if f["frame_rate"][0] != f["frame_rate"][1]:
            why.append(f"frame rate {f['frame_rate'][0]} -> {f['frame_rate'][1]}")
            if "header_frame_rate" in f:
                why[-1] += (" (from the frames' own times; the headers say "
                            f"{f['header_frame_rate'][0]} -> {f['header_frame_rate'][1]})")
        lines.append("Picture: NOT a frame-for-frame copy (" + "; ".join(why) + "). Its frames were drawn again, "
                     "so no pixel can be compared with the original's.")
    else:
        t = f["frames_at_their_times"]
        lines.append(f"Frames: all {f['frames'][0]} kept, " + ("each at its own time." if t == f["frames"][0] else
                     f"but only {t} at their own time."))
        sar = f.get("sample_aspect_ratio", [None, None])
        if sar[0] != sar[1]:
            lines.append(f"Shape: the pixels' stored aspect ratio changed, {sar[0] or 'none'} -> {sar[1] or 'none'}, so a "
                         f"player may show the picture at another width.")
        p = f.get("picture")
        if p is None:
            lines.append(f"Picture: stored as {f['pix_fmt'][1]} against {f['pix_fmt'][0]}; not compared pixel by pixel.")
        elif p["pixels_changed_outside_boxes"] == 0:
            inside = p["share_black_inside_boxes"]
            lines.append(f"Picture: outside the boxes, every pixel of every frame is the original's"
                         + (f"; inside them, {inside:.1%} of the pixels are black." if inside is not None else "."))
        else:
            lines.append(f"Picture: {p['pixels_changed_outside_boxes']:,} pixel values changed outside the boxes, in "
                         f"{p['frames_changed_outside_boxes']} of {p['frames_compared']} frames (largest change "
                         f"{p['largest_change_outside_boxes']} levels, over x,y {p['changed_area_outside_boxes']}).")
    for s in f["sound"]:
        if s.get("coded_frames_identical"):
            lines.append(f"Sound (stream {s['stream']}): every " + ("stored sample" if s.get("pcm") else "coded frame")
                         + " is the original's, bit for bit.")
        elif s.get("resampled") is not None:
            lines.append(f"Sound (stream {s['stream']}): encoded again, {s['codec'][0]} at {s['sample_rate_hz'][0]} Hz "
                         f"-> {s['codec'][1]} at {s['sample_rate_hz'][1]} Hz ({s['coded_frames'][0]} -> "
                         f"{s['coded_frames'][1]} coded frames)"
                         + ("; resampled, so not comparable sample for sample." if s["resampled"] else "."))
        else:
            spans = ", ".join(f"{a:.3f}-{b:.3f} s" for a, b in s.get("changed_spans_s", [])[:6])
            rep = s.get("coded_frames_replaced")
            did, held = spans_said(s)
            if s.get("pcm"):                          # no coded frames to count: its samples, in the span and outside
                if "samples_changed_outside_mutes" in s:
                    n_out, peak = s["samples_changed_outside_mutes"], s["largest_change_outside_mutes"]
                    lines.append(f"Sound (stream {s['stream']}): {did}; outside it "
                                 + ("no sample changed." if not n_out else f"{n_out:,} samples changed, the largest by "
                                    f"{_db(peak)}.") + (" " + held if held else ""))
                else:
                    lines.append(f"Sound (stream {s['stream']}): {s['samples_changed']:,} samples changed"
                                 + (f", over {spans}." if spans else "."))
                continue
            if "samples_changed_outside_mutes" in s and s.get("coded_frames_replaced_outside_mutes"):
                n_out, peak = s["samples_changed_outside_mutes"], s["largest_change_outside_mutes"]
                lines.append(f"Sound (stream {s['stream']}): {rep} of {s['coded_frames'][0]} coded frames replaced, "
                             f"{s['coded_frames_replaced_outside_mutes']} of them away from the muted span: the sound "
                             "was encoded again, not muted in place. Outside the span "
                             + ("no sample changed." if not n_out else f"{n_out:,} samples differ, the largest by "
                                f"{20 * math.log10(peak):.0f} dB relative to full scale."))
            elif "samples_changed_outside_mutes" in s:
                n_out, peak = s["samples_changed_outside_mutes"], s["largest_change_outside_mutes"]
                lines.append(f"Sound (stream {s['stream']}): {rep} of {s['coded_frames'][0]} coded frames replaced, "
                             f"{did}; outside it " + ("no sample changed." if not n_out else
                             f"{n_out:,} samples differ, the largest by {20 * math.log10(peak):.0f} dB relative to "
                             "full scale, where the coded frames are the original's: the decoder's own noise (AAC's "
                             "noise substitution draws new random noise after an edit), not a change to the recording.")
                             + (" " + held if held else ""))
            else:
                lines.append(f"Sound (stream {s['stream']}): " + (f"{rep} of {s['coded_frames'][0]} coded frames "
                             "replaced; " if rep is not None else "encoded again; ") + f"{s['samples_changed']:,} "
                             "samples changed" + (f", over {spans}." if spans else "."))
    if f["sound_streams"][0] != f["sound_streams"][1]:
        lines.append(f"Sound: {f['sound_streams'][0]} streams in the original, {f['sound_streams'][1]} in the copy.")
    for o in f["other_streams"]:
        lines.append(f"Stream {o['stream']} ({o['kind']}, {o['codec']}): {o['state']}.")
    lines.append("Tags changed: " + (", ".join(f["tags_changed"]) if f["tags_changed"] else "none")
                 + " (the writer's own, such as the encoder's name, aside).")
    if f.get("tags_left_out"):
        lines.append("Tags left out, as asked: " + ", ".join(f["tags_left_out"]) + ".")
    for b in f.get("boxes_partial", []):
        when = f" ({b['seconds'][0]:.2f}-{b['seconds'][1]:.2f} s)" if b["seconds"] else ""
        lines.append(f"Box {b['box']}: covers only frames {b['frames'][0]}-{b['frames'][1]}{when} of "
                     f"{f['frames'][0]}; what it hides shows in the others"
                     + (" (a track must reach every frame where its object shows)." if b["track"] else "."))
    return lines


def concluded(f):
    """(whether only the boxes changed, the sentence that says so first): for the window's card and the note. The
    sentence is Jacob's (2026-12-03); it is said only when every frame's time, the sound and the other streams are the
    original's too, and the check's lines under it say so one by one."""
    pic = f.get("picture") or {}
    # a sound is kept when its coded frames are the original's, or muted in place: only the frames over a muted span
    # replaced (the decoded samples beside it may still differ by AAC's noise substitution, which draws new noise),
    # and the span itself silent, or the tone and nothing else, as the record says (`compare_sound`'s spans)
    sound_kept = all((s.get("coded_frames_identical") or s.get("coded_frames_replaced_outside_mutes") == 0
                      or (s.get("pcm") and s.get("samples_changed_outside_mutes") == 0))
                     and all(sp.get("ok", True) for sp in s.get("spans", [])) for s in f.get("sound", []))
    others_kept = all(o["state"] != "changed" for o in f.get("other_streams", []))
    black = pic.get("share_black_inside_boxes")          # None: no box (a redaction of the sound or the tags alone)
    ok = bool(f.get("every_frame_at_its_time") and pic.get("pixels_changed_outside_boxes") == 0
              and black in (1.0, None) and sound_kept and others_kept and not f.get("tags_changed"))
    if ok:
        return True, ("Redaction successful. Pixels inside the boxes are black, pixels outside are original."
                      if black is not None else "Redaction successful. Every pixel is original.")
    return False, "The copy differs from the original in more than the boxes. Read what the check found, below."


def released(rec):
    """The record as it goes out with the copy: each file by its name only, never the folders it was in (they carry a
    person's folders and user name), and what else the file carries named without its values (`carried`, not
    `carried_values`), so that the record does not give away what the redaction left out or kept back. A track box's
    file stays as it was given on the command line, where `--check --record` finds it (the window draws no tracks)."""
    name = lambda p: Path(str(p)).name                  # noqa: E731
    r = {k: v for k, v in rec.items() if k != "carried_values"}
    for k in ("source", "output"):
        if k in r:
            r[k] = name(r[k])
    if r.get("viewing_copy"):
        r["viewing_copy"] = dict(r["viewing_copy"], file=name(r["viewing_copy"]["file"]))
    if isinstance(r.get("check"), dict):
        c = dict(r["check"])
        for k in ("original", "copy", "output"):
            if k in c:
                c[k] = name(c[k])
        r["check"] = c
    return r


def viewing_copy(copy, out_path, progress=None, stop=None, of=None):
    """A smaller copy of the redacted `copy`, for watching: H.264 at CRF 18 in 4:2:0 (`VIEWING`), which the players built
    into Windows and macOS play, each frame at its own time and turned upright, with the sound copied (or AAC, where
    MP4 does not take it). Lossy coding changes pixels a little, so it is not exact, and it says so in its name and its
    comment tag (`of`, the redacted copy's name when `copy` is still under a passing one). Returns {file, sha256,
    frames, frames_at_their_times, codec}; written under a passing name and named when whole, as `redact` writes, and
    `stop` ends it with `Cancelled`, leaving nothing."""
    copy, out_path = Path(copy), Path(out_path).with_suffix(".mp4")
    info = probe(copy)
    v = main_video(info)
    tb = Fraction(v["time_base"])
    pts = packet_times(copy, v["index"])
    sound = [s for s in info["streams"] if s.get("codec_type") == "audio"][:1]
    a = (["-map", f"0:{sound[0]['index']}", "-c:a", "copy" if sound[0].get("codec_name") in ("aac", "mp3") else "aac"]
         if sound else [])
    W, H = int(v["width"]), int(v["height"])
    even = ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2"] if W % 2 or H % 2 else []
    label = f"A viewing copy of {of or copy.name}: smaller, and not exact."
    names, created = key_names(copy), _seconds_1904((info.get("format", {}).get("tags") or {}).get("creation_time"))
    keys, lone = names is not None, names is not None and "creation_time" not in names
    part = out_path.with_name(out_path.stem + ".part.mp4")
    cmd = (["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(copy), "-map", f"0:{v['index']}", *a, *even, *VIEWING,
            "-fps_mode", "passthrough", "-enc_time_base:v:0", "demux", *mp4_clock(info, tb, ".mp4"),
            "-map_metadata", "0", "-map_chapters", "-1", "-metadata", f"comment={label}",
            *(["-metadata", "creation_time="] if lone and created is not None else []),
            "-movflags", "+faststart" + ("+use_metadata_tags" if keys else ""), str(part)])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        code, err = _watched(cmd, len(pts), progress, stop)
        if code:
            raise Stop(f"ffmpeg failed while writing {out_path.name}: {err.strip()[-400:]}")
        if created is not None and (lone or created == EPOCH_1904):
            keep_created(part, created)
        vb = main_video(probe(part))
        tv = Fraction(vb["time_base"])
        got = packet_times(part, vb["index"])
        same = sum(x * tb == y * tv for x, y in zip(pts, got))
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    part.replace(out_path)
    return dict(file=str(out_path), sha256=sha256(out_path), frames=len(got), frames_at_their_times=same,
                codec="libx264 crf 18 yuv420p")


def sound_said(m):
    """One of a record's `mutes`, in words: "Sound silenced: 1.003 to 1.515 s (stream 1)", or covered by a tone."""
    a, b = m.get("tone_s") or m["silent_s"]
    if m.get("how") == "tone":
        quiet = (f", {m['tone_quiet_db']:.0f} dB between its first and last {TONE_EDGE:g} s" if m.get("tone_quiet_db")
                 is not None else "")
        return (f"Sound covered by a tone of {m['tone_hz']:,.0f} Hz at {m['tone_db']:.0f} dB relative to full scale"
                f"{quiet}: {a:.3f} to {b:.3f} s (stream {m['stream']})")
    return f"Sound silenced: {a:.3f} to {b:.3f} s (stream {m['stream']})"


def note_text(rec):
    """The note to release beside the copy, in plain words, from a record (`released` first: names only, no values):
    what was redacted in the person's words, the files and their SHA-256, the boxes, what was left out, the sound
    silenced or covered by a tone, the check's findings, and the tools."""
    rec = released(rec)
    f = rec.get("check") or {}
    lines = ["A redaction that changes only its boxes", ""]
    lines += ["What was redacted:", "  " + (rec.get("note") or "(not described)").replace("\n", "\n  "), ""]
    lines += ["Files (SHA-256):", f"  original      {rec['source']}  {rec['source_sha256']}",
              f"  redacted copy {rec['output']}  {rec['output_sha256']}"]
    vc = rec.get("viewing_copy")
    if vc:
        lines.append(f"  viewing copy  {vc['file']}  {vc['sha256']}  (smaller, and not exact: for watching only)")
    lines += ["", "Boxes, filled solid black (pixels from the top left: left edge, top edge, width, height):"]
    for b in rec.get("boxes", []):
        fr = b.get("frames")
        span = f", frames {fr[0]} to {fr[1]}" if fr else ", every frame"
        lines.append(f"  following the track {b['track']}, {b['w']} x {b['h']}" if "track" in b
                     else f"  {b['x']}, {b['y']}, {b['w']}, {b['h']}{span}")
    gone = list(rec.get("left_out", [])) + [why.split(":")[0] for _, why in rec.get("streams_left_out", [])
                                            if "thumbnail" in why]
    lines += ["", "Left out of the copy: " + ("; ".join(gone) if gone else "nothing")]
    for m in rec.get("mutes", []):
        small = m.get("frames_silent")
        lines.append(sound_said(m) + (f", {m['frames_replaced']} coded frames replaced in place"
                                      if "frames_replaced" in m else ", its samples replaced in place")
                     + (f" ({small} of them too small to hold the tone, made silent)" if small else ""))
    if rec.get("carried"):
        lines.append("Also in the file, kept as it was: " + "; ".join(rec["carried"]))
    if f:
        ok, first = concluded(f)
        lines += ["", "The check of the copy against the original:", "  " + first] + ["  " + ln for ln in said(f)]
    lines += ["", f"Made with mcdonald {rec.get('version', '')} (mcdonald redact) and {rec.get('ffmpeg', 'ffmpeg')}."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------------------------------- command line

def main():
    import argparse
    from . import forensics as vf
    from .report import emit, inputs_of, said_to_stderr
    ap = argparse.ArgumentParser(prog="mcdonald redact", description=__doc__.split("\n\n")[0],
                                 epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("videos", nargs="+", help="the video to redact; with --check, the original and then the copy")
    ap.add_argument("--box", action="append", default=[], metavar="X,Y,W,H[,N0-N1]",
                    help="a rectangle to fill black, in pixels from the top left; for frames N0 to N1 only "
                         "(1-based) if given. Repeat for more boxes")
    ap.add_argument("--track", action="append", default=[], metavar="TRACK.csv:WxH",
                    help="a W x H box that follows a track (frame, x, y), filled from its first frame to its last "
                         "only: the track must reach every frame where the object shows")
    ap.add_argument("--mute", action="append", default=[], metavar="T0-T1",
                    help="silence the sound from T0 to T1 seconds, replacing only the coded frames that carry it; "
                         "`all` for the whole sound")
    ap.add_argument("--tone", action="append", default=[], metavar="T0-T1",
                    help="as --mute, with a steady tone in place of silence, which tells a listener that something "
                         "was redacted (the forensic guideline's advice, SWGDE 18-M-001); `all` for the whole sound")
    ap.add_argument("--drop", action="append", default=[], metavar="WHAT",
                    help="leave out a stream (its index, 2; its type, a, s, d or t; or type:number, a:1), a place in "
                         "the tags (place), every tag (tags), one tag (tag:NAME) or the chapters (chapters). Repeat "
                         "for more")
    ap.add_argument("--note", default="", metavar="TEXT",
                    help="what was redacted, in your own words, for the note released with the copy")
    ap.add_argument("--viewing-copy", action="store_true",
                    help="also write a smaller copy for watching (_redacted_viewing_copy.mp4): H.264, not exact")
    ap.add_argument("--codec", choices=sorted(CODECS), help="the lossless encoder (default: the source's family)")
    ap.add_argument("--check", action="store_true", help="compare ORIGINAL and COPY and say what the copy changed")
    ap.add_argument("--record", help="with --check: the redaction's record (_redaction.json), for its boxes; for a "
                                     "copy made by other software, give its boxes with --box instead")
    ap.add_argument("--out", metavar="DIR", help="case directory for results (default: ./<tag>, or $MCDONALD_CASES/<tag>)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON on stdout")
    args = ap.parse_args()

    with said_to_stderr(args.json) as lines:
        if args.check:
            if len(args.videos) != 2:
                ap.error("--check takes two files: the original, then the copy")
            a, _, _ = vf.resolve(args.videos[0])
            b = Path(args.videos[1])
            if not b.exists():
                raise Stop(f"{b} is not there")
            record = json.loads(Path(args.record).read_text()) if args.record else None
            if args.box or args.track:                    # a copy made by other software has no record: its boxes
                if record:
                    raise Stop("--check takes its boxes from --record or from --box and --track, not from both")
                try:
                    record = {"boxes": [Box.parse(s).spec() for s in args.box]
                              + [TrackBox.parse(s).spec() for s in args.track]}
                except ValueError as e:
                    raise Stop(str(e))
            for spec in (record or {}).get("boxes", []):       # a released record names a track by its file alone
                if "track" in spec and not Path(spec["track"]).exists():
                    spec["track"] = str(Path(args.record).parent / Path(spec["track"]).name)
            found = check(a, b, record)
            if record:                                    # the boxes known: the window's sentence first (Jacob),
                # then, where no box was given (a record of the sound's or the tags' redaction alone), nothing more
                ok, first = concluded(found.fields)
                print(("✓ " if ok else "⚠ ") + first)
            print(f"{b.name} against {Path(a).name}:")
            for ln in said(found.fields):
                print("  " + ln)
        else:
            if len(args.videos) != 1:
                ap.error("give one video to redact (or --check ORIGINAL COPY)")
            try:
                boxes = [Box.parse(s) for s in args.box] + [TrackBox.parse(s) for s in args.track]
                mutes = []
                for flag, how, given in (("--mute", "silence", args.mute), ("--tone", "tone", args.tone)):
                    for s in given:
                        if s.strip().lower() == "all":
                            mutes.append((Fraction(0), None, how))
                            continue
                        m = re.fullmatch(r"\s*([\d.]+)-([\d.]+)\s*", s)
                        if not m or float(m.group(2)) <= float(m.group(1)):
                            raise ValueError(f"{flag} takes T0-T1 in seconds with T1 > T0, or all, not {s!r}")
                        mutes.append((Fraction(m.group(1)), Fraction(m.group(2)), how))
            except (ValueError, OSError) as e:
                raise Stop(str(e), EXIT_USAGE)
            if not boxes and not mutes and not args.drop:
                ap.error("nothing to redact: give --box, --track, --mute, --tone or --drop")
            path, tag, _ = vf.resolve(args.videos[0])
            path = Path(path)
            prefix = vclip.out_prefix(args.out, tag)
            out = Path(f"{prefix}_redacted{path.suffix.lower() or '.mp4'}")
            if out.resolve() == path.resolve():
                raise Stop("the redacted copy would be written over the original", EXIT_USAGE)
            rec = redact(path, boxes, out, mutes, args.drop, args.codec, note=args.note)
            out = Path(rec["output"])
            for s, why in rec["streams_left_out"]:
                print(f"left out stream {s}: {why}")
            for m in rec["mutes"]:
                if m.get("how") == "tone":
                    print(f"tone over stream {m['stream']}: {m['tone_hz']:,.0f} Hz alone {m['tone_s'][0]:.3f}-"
                          f"{m['tone_s'][1]:.3f} s, samples changed {m['changed_s'][0]:.3f}-{m['changed_s'][1]:.3f} s"
                          + (f"; {m['frames_silent']} coded frames too small to hold the tone, made silent"
                             if m.get("frames_silent") else ""))
                    continue
                print(f"muted stream {m['stream']}: silent {m['silent_s'][0]:.3f}-{m['silent_s'][1]:.3f} s, samples "
                      f"changed {m['changed_s'][0]:.3f}-{m['changed_s'][1]:.3f} s")
            for c in rec["left_out"]:
                print(f"left out: {c}")
            if rec["carried_values"]:
                print("Also in the file, kept as it was (leave it out with --drop if it must not go out):")
                for c in rec["carried_values"]:
                    print(f"  {c}")
            found = check(path, out, rec)
            rec["check"] = found.fields
            view = Path(f"{prefix}_redacted_viewing_copy.mp4")
            if args.viewing_copy:
                rec["viewing_copy"] = viewing_copy(out, view)
            else:
                view.unlink(missing_ok=True)              # one from an earlier redaction would not match this copy
            rpath, npath = Path(f"{prefix}_redaction.json"), Path(f"{prefix}_redaction_note.txt")
            rpath.write_text(json.dumps(released(rec), indent=1, default=str))
            npath.write_text(note_text(rec), encoding="utf-8")
            found.files += [str(out), str(rpath), str(npath)] + ([str(view)] if args.viewing_copy else [])
            found.fields = dict(found.fields, output=str(out))
            ok, first = concluded(found.fields)           # the window's sentence first, as SI 2 option 2 says (Jacob)
            print(("✓ " if ok else "⚠ ") + first)
            print(f"{out.name}: {rec['frames']} frames, " + ("the picture copied as it was coded" if rec["codec"] == "copy"
                  else f"{rec['frames_with_boxes']} with a box, {rec['codec']} lossless"))
            for ln in said(found.fields):
                print("  " + ln)
            print(f"wrote {out}" + (f"\nwrote {view} (a viewing copy: smaller, not exact)" if args.viewing_copy else "")
                  + f"\nwrote {rpath}\nwrote {npath}")
    if args.json:
        emit(found.envelope("redact", inputs_of(args), None, said=lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
