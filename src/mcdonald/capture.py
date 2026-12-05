"""`mcdonald capture` -- record a camera, a microphone or both straight to a file the rest of the package measures, with
a record beside it of how the file was made.

Why record here, and not with a phone's own camera app (Jacob, 2026-12-02: a recording made on board a flight, to test
`audio`):

- The sound is kept as the device gave it: its samples, stored without loss (FLAC), at the rate asked of the device,
  nothing filtered, no gain set by software. A phone's video app compresses the sound (AAC), and the phone chain of the
  audio study cuts what lies under 150 Hz, where a propeller's or a rotor's lines are.
- A camera that sends compressed frames (Motion JPEG, as most USB cameras do at full size) has them kept as sent, not
  encoded again. A camera that sends raw frames has them encoded once (H.264 at CRF 12, near lossless).
- Each frame keeps the time it came at (`-fps_mode passthrough`). None is copied to fill a gap and none dropped to keep
  a rate, so a frame the camera or the computer lost shows as a longer step between frames, and `clip.read_clock` uses
  each frame's own time.
- The record (`<file>.capture.json`) says when the first frame or sample came, by this computer's clock, and whether a
  time server sets that clock. It names the devices and says what each gave, the steps between frames and the sound's
  levels. It holds the ffmpeg commands, and the file's SHA-256, so that a copy can be told from the file as recorded.

How. ffmpeg's own device inputs are used: Video4Linux and PulseAudio (or ALSA) on Linux, AVFoundation on a Mac,
DirectShow on Windows. ffmpeg's test pattern and tone (`test`) need no device, for a check of the whole chain. There
are two passes:

1. The recording goes to `<name>.part.mkv`. Matroska can be read even when the recording is cut off (power lost, the
   computer asleep). The devices' own times are kept (`-copyts`). On Linux each device's times are this computer's
   clock, so a camera and a microphone opened one after the other stay lined up; on a Mac and on Windows one input
   holds both, on one clock. The same ffmpeg also sends the sound to this process, for the levels shown while it
   records: the loudest level and the mean, samples at full scale (clipped), and a long silence (a muted or wrong
   microphone).
2. `finish` copies it to the final file (`-c copy`, nothing encoded again), its times starting at zero and the gap
   between the picture's start and the sound's kept. Two channels the same in every sample are one microphone's sound
   copied by the computer, and one of them is kept: `audio`'s two-channel reading would call every line in two equal
   channels a sound "on a wire". A channel that is zero in every sample (a microphone on one input of a two-input
   interface) is left out the same way. The samples kept are the device's own, to the bit.

A `.part.mkv` stays where the second pass fails or never ran, and `mcdonald capture --finish PART` makes the final file
from it.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections import Counter, deque, namedtuple
from datetime import datetime, timezone
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import __version__
from .clip import ENDED_WITHIN, EXIT_USAGE, Stop, end, every_frame

# A device ffmpeg can record. kind: "video" or "audio"; via: ffmpeg's input format (v4l2, pulse, alsa, avfoundation,
# dshow, lavfi); name: what ffmpeg is given; label: what a person is shown; default: the system's own choice;
# plays: a PulseAudio monitor, which records what this computer plays rather than a microphone; formats: v4l2's
# {format: (compressed, [sizes])}.
Source = namedtuple("Source", "kind via name label default plays formats")
TEST_VIDEO = Source("video", "lavfi", "testsrc2", "ffmpeg's test pattern", False, False, None)
TEST_AUDIO = Source("audio", "lavfi", "sine", "ffmpeg's test tone (440 Hz in faint noise)", False, False, None)

SAMPLE_RATE = 48000          # Hz: asked of a microphone that is given a rate (PulseAudio, ALSA)
CHANNELS = 2                 # asked of PulseAudio and ALSA, which do not say how many a source has: a mono source comes as
                             # two equal channels, and `finish` keeps one
TEST_SIZE, TEST_RATE = "640x360", "30"
RAW_CRF = 12                 # H.264's quality for a camera that sends raw frames: near lossless
FULL_SCALE = 32767           # a 16-bit sample this large is at full scale: the sound was clipped
QUIET_DBFS = -80.0           # dBFS: a block whose loudest sample is under this is silence
QUIET_WARN_S = 5.0           # s of silence before the person is told the microphone may be muted or the wrong one
CLOCKS_APART_S = 5.0         # s: devices whose first times are further apart than this are on different clocks
STOP_WAIT_S = 15.0           # s given ffmpeg to close its file after it is asked to stop
LOW_SPACE = 2 * 1024 ** 3    # bytes free under which the person is warned at the start
GAP = 1.5                    # a step between frames longer than this many of the steps around it is a lost frame
LOCAL_STEPS = 15             # the steps around it: the median of this many, centred
RATE_MOVE = 0.15             # a local step this much off a stretch's first begins a new stretch (a change of rate)
RATE_RUN_S = 1.0             # a stretch at one rate shorter than this is joined to its neighbour
SLOW_RATE = 15.0             # frames a second under which a camera given no rate is said to have slowed (dim light)
PREVIEW_RATE = 30            # at most this many pictures a second of the camera's view the window shows while it records
                             # (`Plan.preview`; 4 until 0.6.1, which with `fps` showed each 0.4 s late: method 136)
PREVIEW_WIDTH = 640          # ... at most this wide


def _system():
    return "mac" if sys.platform == "darwin" else "windows" if sys.platform.startswith("win") else "linux"


def _run(cmd, timeout=20):
    """`cmd` run to its end, or for `timeout` s at most: then it is ended with whatever it started (`clip.end`) and
    taken as having said nothing. Not subprocess.run's timeout: that ends the program alone, and on Windows then waits
    for its output to close, which Chocolatey's ffmpeg.exe, a shim, leaves to the real ffmpeg it started (IDEAS WG5)."""
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    except OSError:
        return subprocess.CompletedProcess(cmd, 1, "", "")
    try:
        out, err = p.communicate(timeout=timeout)
        return subprocess.CompletedProcess(cmd, p.returncode, out, err)
    except subprocess.TimeoutExpired:
        end(p, hard=True)
        try:
            p.communicate(timeout=ENDED_WITHIN)
        except subprocess.TimeoutExpired:
            pass
        return subprocess.CompletedProcess(cmd, 1, "", "")
    finally:
        if p.poll() is None:                    # left by an error: not left to run on
            end(p, hard=True)
            p.wait()


@lru_cache(maxsize=4)
def _ffmpeg_lists(kind):
    return _run(["ffmpeg", "-hide_banner", f"-{kind}"]).stdout


@lru_cache(maxsize=1)
def input_queue():
    """`-thread_queue_size 1024` where this ffmpeg takes it before an input, else nothing. A device's input is given a
    longer queue so that a busy encoder does not hold up the camera or the microphone. ffmpeg 9.1 takes the option for
    an output only and refuses the whole command when it comes before an input, so nothing was recorded at all with it
    (Homebrew's and Windows' ffmpeg 9.1 on the Mac and Windows CI runners, 2026-12-04)."""
    p = _run(["ffmpeg", "-hide_banner", "-v", "error", "-thread_queue_size", "8", "-f", "lavfi", "-i",
              "anullsrc=duration=0.01", "-f", "null", "-"])
    return ("-thread_queue_size", "1024") if p.returncode == 0 else ()


def _ffmpeg_has(what, kind="devices"):
    """Whether this ffmpeg lists `what` among its input devices (kind "devices") or its encoders ("encoders")."""
    out = _ffmpeg_lists(kind)
    pat = r"^\s*D\S*\s+(\S+,)?" + re.escape(what) + r"\b" if kind == "devices" else r"^\s*\S+\s+" + re.escape(what) + r"\b"
    return any(re.search(pat, line) for line in out.splitlines())


# ---- what can be recorded ----------------------------------------------------------------------------------------
def _sources_listed(fmt):
    """`ffmpeg -sources FMT`: [(name, label, default)]. Lines are `  name [label] (media)`, the default starred."""
    p = _run(["ffmpeg", "-hide_banner", "-sources", fmt])
    out = []
    for line in (p.stdout + "\n" + p.stderr).splitlines():
        m = re.match(r"\s*(\*)?\s*(\S+) \[(.*)\]", line)
        if m and not line.lstrip().startswith("Auto-detected"):
            out.append((m.group(2), m.group(3), bool(m.group(1))))
    return out


def v4l2_formats(dev):
    """A Video4Linux device's formats, {name: (compressed, [sizes])}; {} for a node that is no camera (a UVC camera's
    second node carries its metadata, and refuses)."""
    p = _run(["ffmpeg", "-hide_banner", "-f", "v4l2", "-list_formats", "all", "-i", dev])
    out = {}
    for line in p.stderr.splitlines():
        rest = line.split("] ", 1)[-1]
        parts = re.split(r"\s*:\s+", rest.strip(), maxsplit=3)
        if len(parts) == 4 and parts[0] in ("Compressed", "Raw"):
            out[parts[1]] = (parts[0] == "Compressed", parts[3].split())
    return out


def _linux_sources():
    out = []
    if _ffmpeg_has("v4l2") or _ffmpeg_has("video4linux2"):
        for name, label, default in _sources_listed("v4l2"):
            fm = v4l2_formats(name)
            if fm:
                out.append(Source("video", "v4l2", name, label, default, False, fm))
    if _ffmpeg_has("pulse"):
        for name, label, default in _sources_listed("pulse"):
            out.append(Source("audio", "pulse", name, label, default, name.endswith(".monitor"), None))
    if not any(s.kind == "audio" for s in out) and _ffmpeg_has("alsa"):
        for name, label, default in _sources_listed("alsa"):
            if name != "null":
                out.append(Source("audio", "alsa", name, f"{label} ({name})", default, False, None))
    return out


def _mac_sources():
    """AVFoundation's list, as ffmpeg prints it: `[AVFoundation indev @ 0x..] [0] FaceTime HD Camera`. The screens it
    lists among the cameras (`Capture screen 0`) are left out."""
    p = _run(["ffmpeg", "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""])
    out, kind = [], None
    for line in p.stderr.splitlines():
        if "AVFoundation video devices" in line:
            kind = "video"
        elif "AVFoundation audio devices" in line:
            kind = "audio"
        else:
            m = re.search(r"\] \[(\d+)\] (.+)$", line)
            if m and kind and not m.group(2).startswith("Capture screen"):
                out.append(Source(kind, "avfoundation", m.group(1), m.group(2).strip(), False, False, None))
    return out


def _windows_sources():
    """DirectShow's list: `[dshow @ ..] "Integrated Camera" (video)` (ffmpeg 5 on), or under a heading `DirectShow video
    devices` (ffmpeg 4); the `Alternative name` lines are left out."""
    p = _run(["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"])
    out, section = [], None
    for line in p.stderr.splitlines():
        if "DirectShow video devices" in line:
            section = "video"
            continue
        if "DirectShow audio devices" in line:
            section = "audio"
            continue
        if "Alternative name" in line:
            continue
        m = re.search(r'\]\s+"(.+)"\s*(?:\(([^)]*)\))?\s*$', line)
        if m:
            kinds = [k for k in ("video", "audio") if k in (m.group(2) or section or "")]
            for k in kinds:
                out.append(Source(k, "dshow", m.group(1), m.group(1), False, False, None))
    return out


def sources():
    """Every camera and microphone ffmpeg can record on this computer, cameras first."""
    found = {"linux": _linux_sources, "mac": _mac_sources, "windows": _windows_sources}[_system()]()
    return [s for s in found if s.kind == "video"] + [s for s in found if s.kind == "audio"]


def numbered(found, kind):
    """The sources of one kind in the order they are listed, numbered from 1 (microphones before monitors)."""
    them = [s for s in found if s.kind == kind]
    return [s for s in them if not s.plays] + [s for s in them if s.plays]


def listed(found):
    """The list as a person reads it."""
    lines = []
    for kind, head in (("video", "Cameras"), ("audio", "Microphones")):
        them = numbered(found, kind)
        lines.append(f"{head}:")
        if not them:
            lines.append("  none found")
        for i, s in enumerate(them, 1):
            if s.plays and (i == 1 or not them[i - 2].plays):
                lines.append("  What this computer plays (to record its own sound):")
            extra = []
            if s.default:
                extra.append("the default")
            if s.via == "v4l2":
                extra.append(s.name)
                if any(c for c, _ in s.formats.values()):
                    extra.append("sends compressed frames, kept as sent")
            lines.append(f"  {i:>2}  {s.label}" + (f"   ({', '.join(extra)})" if extra else ""))
    lines.append("  test  ffmpeg's own test pattern and test tone, for a check with no device")
    return lines


def choose(found, kind, spec):
    """The source `spec` names: its number in the list, `default`, `test`, ffmpeg's own name for it, or part of its
    label (one source only). A ValueError says what did not match."""
    spec = str(spec).strip()
    word = "camera" if kind == "video" else "microphone"
    if spec.lower() == "test":
        return TEST_VIDEO if kind == "video" else TEST_AUDIO
    them = numbered(found, kind)
    if not them:
        raise ValueError(f"no {word} was found on this computer (`mcdonald capture --list` says what ffmpeg sees); "
                         f"`--{kind} test` records ffmpeg's own test {'pattern' if kind == 'video' else 'tone'}")
    if spec.isdigit():
        k = int(spec)
        if 1 <= k <= len(them):
            return them[k - 1]
        raise ValueError(f"there is no {word} {k}: the list has {len(them)} (`mcdonald capture --list`)")
    if spec.lower() == "default":
        mics = [s for s in them if not s.plays]
        return next((s for s in mics if s.default), (mics or them)[0])
    exact = [s for s in them if s.name == spec or s.label == spec]
    if len(exact) == 1:
        return exact[0]
    part = [s for s in them if spec.lower() in s.label.lower() or spec.lower() in s.name.lower()]
    if len(part) == 1:
        return part[0]
    if not part:
        raise ValueError(f"no {word} is named like {spec!r} (`mcdonald capture --list` shows them, numbered)")
    raise ValueError(f"{len(part)} {word}s are named like {spec!r}: give its number from `mcdonald capture --list`")


# ---- the plan: one ffmpeg command ----------------------------------------------------------------------------------
class Plan:
    """What to record, and where: the ffmpeg command of the first pass (`command`), the part file it writes, and the
    final file `finish` makes from it."""

    def __init__(self, video=None, audio=None, save=None, seconds=None, size=None, rate=None, sample_rate=SAMPLE_RATE,
                 channels=None, platform=None, note=None, now=None, preview=None):
        if video is None and audio is None:
            raise ValueError("say what to record: --video, --audio or both")
        if seconds is not None and not seconds > 0:
            raise ValueError("--seconds: give a time above zero")
        if size is not None and not re.fullmatch(r"\d+x\d+", size):
            raise ValueError(f"--size: give it as WIDTHxHEIGHT, such as 1920x1080, not {size!r}")
        if rate is not None and not re.fullmatch(r"\d+(\.\d+)?(/\d+)?", str(rate)):
            raise ValueError(f"--rate: give frames a second, such as 30 or 30000/1001, not {rate!r}")
        self.video, self.audio, self.seconds, self.size, self.rate = video, audio, seconds, size, rate
        self.sample_rate, self.platform, self.note = int(sample_rate), platform, note
        self.channels = channels if channels is not None else CHANNELS
        now = now or datetime.now(timezone.utc)
        ext = ".mkv" if video is not None else ".flac"
        stem = now.strftime("capture-%Y%m%d-%H%M%SZ")
        if save:
            p = Path(save).expanduser()
            self.target = (p / (stem + ext)) if (p.is_dir() or str(save).endswith(("/", os.sep))) else p
            if self.target.suffix.lower() not in (".mkv", ".flac"):
                self.target = self.target.with_name(self.target.name + ext)
            if video is not None and self.target.suffix.lower() == ".flac":
                raise ValueError("a recording with a picture is saved as .mkv, not .flac")
        else:
            self.target = Path(stem + ext)
        self.part = part_of(self.target)
        self.keep, self.video_format = None, None
        # the window's view of the camera while it records (`capture_qt`): a small picture, written again a few times a
        # second, from a third output of the same ffmpeg; None (the command line) leaves the command as it was
        self.preview = Path(preview) if preview else None

    def _video_input(self):
        s, args = self.video, list(input_queue())
        if s.via == "lavfi":
            size, rate = self.size or TEST_SIZE, self.rate or TEST_RATE
            return args + ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate={rate}," + _as_a_device("")]
        if s.via == "v4l2":
            fm = s.formats or {}
            pick = self.video_format = picked_format(fm)
            # ffmpeg leaves Video4Linux's frames on the kernel's monotonic clock (time since boot) unless told, while
            # PulseAudio's and ALSA's samples are on this computer's clock: in the first recording with a real camera
            # (2026-12-03) the sound sat 1.76e9 s from the picture and the second pass cut all of it
            args += ["-f", "v4l2", "-timestamps", "mono2abs"]
            if pick:
                args += ["-input_format", pick]
            size = self.size
            if size is None and pick and "1920x1080" in fm[pick][1]:
                size = "1920x1080"
            if size:
                args += ["-video_size", size]
            if self.rate:
                args += ["-framerate", str(self.rate)]
            return args + ["-i", s.name]
        raise AssertionError(s.via)

    def _audio_input(self):
        s, args = self.audio, list(input_queue())
        if s.via == "lavfi":
            # a tone in faint noise, as a microphone hears one: a tone alone, with nothing under it but 16-bit rounding,
            # has that rounding's lines at every multiple of 40 Hz (the step 440 and 48,000 share), and `audio` reads
            # them as mains hum and a supply (2026-12-02)
            layout = "mono" if self.channels == 1 else "stereo"
            sr = self.sample_rate
            return args + ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate={sr}[t];anoisesrc=color=pink:"
                           f"amplitude=0.002:seed=1:sample_rate={sr}[n];[t][n]amerge=inputs=2,pan=mono|c0=c0+c1,"
                           f"aformat=sample_fmts=s16:channel_layouts={layout}," + _as_a_device("a") + "[out0]"]
        if s.via in ("pulse", "alsa"):
            return args + ["-f", s.via, "-sample_rate", str(self.sample_rate), "-channels", str(self.channels),
                           "-i", s.name]
        raise AssertionError(s.via)

    def inputs(self):
        """The inputs' arguments, and the maps of the picture and the sound in them."""
        v, a = self.video, self.audio
        if (v is not None and v.via == "avfoundation") or (a is not None and a.via == "avfoundation"):
            if (v is not None and v.via != "avfoundation") or (a is not None and a.via != "avfoundation"):
                raise ValueError("on a Mac a camera and a microphone are recorded together, or the test sources alone")
            args = [*input_queue(), "-f", "avfoundation"]
            if v is not None:
                args += ["-framerate", str(self.rate or "30")]   # AVFoundation refuses its own default of 29.97 on most cameras
                if self.size:
                    args += ["-video_size", self.size]
            spec = f"{v.name if v else 'none'}:{a.name if a else 'none'}"
            return args + ["-i", spec], ("0:v:0" if v else None), ("0:a:0" if a else None)
        if (v is not None and v.via == "dshow") or (a is not None and a.via == "dshow"):
            if (v is not None and v.via != "dshow") or (a is not None and a.via != "dshow"):
                raise ValueError("on Windows a camera and a microphone are recorded together, or the test sources alone")
            args = [*input_queue(), "-rtbufsize", "512M", "-f", "dshow"]
            if v is not None and self.size:
                args += ["-video_size", self.size]
            if v is not None and self.rate:
                args += ["-framerate", str(self.rate)]
            spec = ":".join(([f"video={v.name}"] if v else []) + ([f"audio={a.name}"] if a else []))
            return args + ["-i", spec], ("0:v:0" if v else None), ("0:a:0" if a else None)
        args, vmap, amap, k = [], None, None, 0
        if v is not None:
            args += self._video_input()
            vmap, k = f"{k}:v:0", k + 1
        if a is not None:
            args += self._audio_input()
            amap = f"{k}:a:0"
        return args, vmap, amap

    def command(self):
        """The first pass: the recording into the part file, and the sound to this process's stdout (16-bit, two
        channels, the device's rate) for its levels."""
        ins, vmap, amap = self.inputs()
        cmd = ["ffmpeg", "-hide_banner", "-v", "warning", "-nostats", "-progress", "pipe:2", "-copyts"] + ins
        if vmap:
            cmd += ["-map", vmap]
            compressed = self.video.via == "v4l2" and self.video_format and (self.video.formats or {}).get(
                self.video_format, (False,))[0]
            if compressed:
                cmd += ["-c:v", "copy"]
                self.keep = f"the camera's own frames, as it sent them ({self.video_format})"
            elif _ffmpeg_has("libx264", "encoders"):
                cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(RAW_CRF), "-pix_fmt", "yuv420p"]
                self.keep = f"raw frames, encoded once (H.264 at CRF {RAW_CRF}, near lossless)"
            else:
                cmd += ["-c:v", "ffv1"]
                self.keep = "raw frames, encoded without loss (FFV1; large)"
            cmd += list(every_frame())
        if amap:
            cmd += ["-map", amap, "-c:a", "flac"]
        cmd += ["-f", "matroska", str(self.part)]
        if amap:
            cmd += ["-map", amap, "-ac", "2", "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"]
        if vmap and self.preview is not None:
            # a copy of the picture decoded, thinned and made small, for a person to see what the camera sees: an output
            # of its own, so the file's frames are as they were (copied as sent, or encoded once); written whole, then
            # renamed, where this ffmpeg can (`atomic_writing`), so that it is never read half written. Thinned by
            # `select`, which keeps a frame as it comes once 0.9/PREVIEW_RATE s have passed since the last kept, not by
            # `fps`, which holds each picture until a later frame has come (about 1.5 of its own steps: 0.4 s late at 4 a
            # second, measured with a Razer Kiyo Pro Ultra; 60 ms with `select` at 30). Frames kept at their own times
            # (passthrough), or ffmpeg would repeat them up to the camera's rate
            thin = f"select='isnan(t)+isnan(prev_selected_t)+gte(t-prev_selected_t,{0.9 / PREVIEW_RATE:.4f})'"
            cmd += ["-map", vmap, "-vf", f"{thin},scale=w='min({PREVIEW_WIDTH},iw)':h=-2", "-q:v", "5",
                    "-fps_mode", "passthrough", "-update", "1"]
            if _image2_atomic():
                cmd += ["-atomic_writing", "1"]
            cmd += ["-f", "image2", str(self.preview)]
        return cmd


def picked_format(formats):
    """Which of a Video4Linux camera's formats is recorded: Motion JPEG where it sends it, else another compressed one
    (both kept as sent), else its first (raw frames, encoded once); None where it lists none."""
    fm = formats or {}
    pick = next((f for f, (c, _) in fm.items() if c and f == "mjpeg"), None) or \
        next((f for f, (c, _) in fm.items() if c), None)
    return pick if pick is not None else next(iter(fm), None)


@lru_cache(maxsize=1)
def _image2_atomic():
    """Whether this ffmpeg's picture writer can write a file whole and then rename it (`-atomic_writing`)."""
    return "atomic_writing" in _run(["ffmpeg", "-hide_banner", "-h", "muxer=image2"]).stdout


def _as_a_device(a):
    """The end of a test source's filters: in time, as a device gives its frames or samples (`realtime`; ffmpeg's -re
    does not keep time where the times are this computer's clock, 2026-12-02: none written in 4 s, or 1,526 frames of
    30 a second), and on this computer's clock, as the Linux devices' times are, so that a test pattern and a real
    microphone line up (`-copyts` keeps them). `a`: "a" for the sound's filters."""
    return f"{a}realtime,{a}settb=AVTB,{a}setpts=PTS+{time.time():.6f}/TB"


def part_of(target):
    return Path(target).with_name(Path(target).stem + ".part.mkv")


# ---- recording --------------------------------------------------------------------------------------------------
class Levels:
    """The sound's levels while it records, from the 16-bit two-channel copy on ffmpeg's stdout."""

    def __init__(self, rate):
        self.rate, self.lock = rate, threading.Lock()
        self.samples, self.full, self.peak, self.block_peak, self.block_ms = 0, 0, 0, 0, 0.0
        self.quiet_s, self.quiet_longest, self.carry = 0.0, 0.0, b""

    def feed(self, data):
        data = self.carry + data
        n = len(data) // 4 * 4
        self.carry = data[n:]
        if not n:
            return
        x = np.frombuffer(data[:n], "<i2").reshape(-1, 2).astype(np.int32)
        a = np.abs(x)
        pk = int(a.max())
        with self.lock:
            self.samples += len(x)
            self.full += int((a >= FULL_SCALE).any(axis=1).sum())
            self.peak = max(self.peak, pk)
            self.block_peak = max(self.block_peak, pk)
            self.block_ms = float(np.mean(x.astype(np.float64) ** 2))
            if _db(pk) < QUIET_DBFS:
                self.quiet_s += len(x) / self.rate
                self.quiet_longest = max(self.quiet_longest, self.quiet_s)
            else:
                self.quiet_s = 0.0

    def take(self):
        """(the loudest since the last take, the mean of the last block, in dBFS)."""
        with self.lock:
            pk, ms = self.block_peak, self.block_ms
            self.block_peak = 0
        return _db(pk), (10 * np.log10(ms / FULL_SCALE ** 2) if ms > 0 else float("-inf"))


def _db(peak):
    return 20 * np.log10(peak / FULL_SCALE) if peak > 0 else float("-inf")


def record(plan, stop=None, tick=None, period=0.5, say=None):
    """Record what `plan` says until `stop` is set, `plan.seconds` have passed, or ffmpeg ends; then `finish`. Every
    `period` seconds `tick(state)` is given {elapsed, frames, peak_db, mean_db, clipped, quiet_s, warnings}; `say(text)`
    is told each warning once. Returns the record (`finish`)."""
    stop = stop or threading.Event()
    say = say or (lambda text: None)
    for p in (plan.target, plan.part):
        if p.exists():
            raise Stop(f"{p} is already there: give another name with --save, or move it", EXIT_USAGE)
    gone = _gone(plan.audio)
    if gone:
        raise Stop(gone, EXIT_USAGE)
    plan.target.parent.mkdir(parents=True, exist_ok=True)
    try:
        free = shutil.disk_usage(plan.target.parent).free
    except OSError:
        free = None
    if free is not None and free < LOW_SPACE:
        say(f"only {free / 1024 ** 3:.1f} GB is free where the recording goes: it stops when the disk is full")
    cmd = plan.command()
    kw = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE if plan.audio is not None else subprocess.DEVNULL,
              stderr=subprocess.PIPE)
    if os.name == "posix":
        kw["start_new_session"] = True          # Ctrl-C reaches this process, which asks ffmpeg to stop and close its file
    else:
        kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    asked, asked_mono = time.time(), time.monotonic()
    # the note beside the part file, written first: a recording cut off (power lost) is finished from it with its devices
    made = dict(asked=asked, asked_monotonic=asked_mono, rate_asked=plan.rate, devices=_devices(plan), keep=plan.keep,
                video_format=plan.video_format, lost={},
                stopped="not known: the recording was cut off", command=cmd, platform=plan.platform, note=plan.note)
    _write_json(_made_path(plan.part), made)
    try:
        proc = subprocess.Popen(cmd, **kw)
    except OSError as e:
        _made_path(plan.part).unlink()
        raise Stop(f"ffmpeg could not be started: {e}") from e
    levels = Levels(plan.sample_rate) if plan.audio is not None else None
    state = dict(frames=0, warnings=[], errors=deque(maxlen=12), lost=Counter(), started=None)

    def read_err():
        for raw in iter(proc.stderr.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip()
            if re.fullmatch(r"[a-z_0-9]+=.*", line):
                k, v = line.split("=", 1)
                if k == "frame" and v.strip().isdigit():
                    state["frames"] = int(v)
                    if int(v) > 0 and state["started"] is None:
                        state["started"] = time.time()
            elif line:
                if re.search(r"xrun|overrun|underrun|discontinuity|drop|queue blocking", line, re.I):
                    state["lost"][re.sub(r"\s*@\s*0x[0-9a-f]+", "", line)[:160]] += 1
                state["errors"].append(line)

    def read_out():
        for data in iter(lambda: proc.stdout.read(16384), b""):
            if state["started"] is None:
                state["started"] = time.time()
            levels.feed(data)

    readers = [threading.Thread(target=read_err, daemon=True)]
    if levels is not None:
        readers.append(threading.Thread(target=read_out, daemon=True))
    for t in readers:
        t.start()

    def ask_to_stop():
        try:
            proc.stdin.write(b"q")
            proc.stdin.flush()
            proc.stdin.close()
        except (OSError, ValueError):
            pass

    told, asked_stop, quiet_told = set(), None, False
    try:
        while proc.poll() is None:
            if asked_stop is None:
                stop.wait(period)
            else:                                   # asked: wait for ffmpeg to close its file, a period at a time
                try:
                    proc.wait(period)
                except subprocess.TimeoutExpired:
                    pass
            now = time.time()
            if plan.seconds and state["started"] is not None and now - state["started"] >= plan.seconds + 0.5:
                stop.set()
            if stop.is_set() and asked_stop is None:
                ask_to_stop()
                asked_stop = now
            if asked_stop is not None and now - asked_stop > STOP_WAIT_S:
                end(proc)                           # with what it started: a shim's ffmpeg records on (WG5)
            peak_db = mean_db = None
            if levels is not None:
                peak_db, mean_db = levels.take()
                if levels.full and "clipped" not in told:
                    told.add("clipped")
                    say("the sound reached full scale (it is clipped): turn the microphone's gain down")
                if levels.quiet_s >= QUIET_WARN_S and not quiet_told:
                    quiet_told = True
                    say(f"no sound louder than {QUIET_DBFS:.0f} dBFS for {QUIET_WARN_S:.0f} s: is the microphone muted, "
                        "or the wrong one?")
                elif levels.quiet_s == 0:
                    quiet_told = False
            if tick:
                tick(dict(elapsed=(now - state["started"]) if state["started"] else 0.0, frames=state["frames"],
                          peak_db=peak_db, mean_db=mean_db, clipped=levels.full if levels else 0,
                          quiet_s=levels.quiet_s if levels else 0.0, warnings=list(told)))
    except KeyboardInterrupt:
        ask_to_stop()
        try:
            proc.wait(STOP_WAIT_S)
        except subprocess.TimeoutExpired:
            end(proc)
    finally:
        try:
            proc.wait(STOP_WAIT_S)
        except subprocess.TimeoutExpired:
            end(proc, hard=True)
            proc.wait()
        for t in readers:
            t.join(5)
    if not plan.part.exists() or plan.part.stat().st_size < 1024 or state["started"] is None:
        why = "; ".join(list(state["errors"])[-3:]) or f"ffmpeg ended with code {proc.returncode}"
        for f in (plan.part, _made_path(plan.part)):
            try:
                f.unlink()
            except OSError:
                pass
        raise Stop(f"nothing was recorded: {why}")
    made.update(lost=dict(state["lost"]), stopped=("asked" if asked_stop is not None or stop.is_set() else
                                                   f"ffmpeg ended by itself (code {proc.returncode})"))
    _write_json(_made_path(plan.part), made)
    return finish(plan.part, plan.target, seconds=plan.seconds, made=made)


def _gone(source):
    """Why a PulseAudio source cannot be recorded now, or None. PulseAudio records from a name it does not know without
    an error (PipeWire's, on arthur, 2026-12-03: `-f pulse -i in.nothing` gave a second of sound and exit 0), so a
    microphone unplugged since the list was read would be recorded from a source the server chose, under the missing
    one's name in the record. Its list is asked again just before (`-sources pulse`); an empty list says nothing."""
    if source is None or source.via != "pulse":
        return None
    names = [n for n, _, _ in _sources_listed("pulse")]
    if names and source.name not in names:
        return (f"the microphone {source.label} is not there now ({source.name}): was it unplugged? "
                "`mcdonald capture --list` says what can be recorded")
    return None


def _devices(plan):
    out = {}
    for kind, s in (("video", plan.video), ("audio", plan.audio)):
        if s is not None:
            out[kind] = dict(label=s.label, via=s.via, name=s.name)
    return out


def _made_path(part):
    return Path(part).with_name(Path(part).name + ".json")


def _write_json(path, obj):
    tmp = Path(path).with_name(Path(path).name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, path)


# ---- the second pass: the final file, and its record ------------------------------------------------------------
def probe(path, packets=False):
    cmd = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json"]
    p = subprocess.run(cmd + [str(path)], capture_output=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise Stop(f"{Path(path).name} cannot be read: {p.stderr.strip()[-300:]}")
    return json.loads(p.stdout or "{}")


def _start(stream):
    try:
        return float(stream.get("start_time"))
    except (TypeError, ValueError):
        return None


def first_time(path, kind, packets=8):
    """The least time among the first `packets` packets of the file's first stream of `kind` ("v" or "a"), read from the
    packets themselves, or None where it has none. A stream's `start_time` will not do: in a Matroska file whose sound
    lies far in time from its picture (two clocks), ffprobe gave the picture's start for both (2026-12-03)."""
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", f"{kind}:0", "-read_intervals", f"%+#{packets}",
                        "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(path)],
                       capture_output=True, encoding="utf-8", errors="replace")
    t = []
    for line in p.stdout.split():
        try:
            t.append(float(line.strip(",")))
        except ValueError:
            pass
    return min(t) if t else None


def sound_of(path, amap="0:a:0"):
    """The sound's levels read from the file itself, all of it, channel by channel: {channels, samples, peak_dbfs,
    mean_dbfs, full_scale, same (two channels equal in every sample), zero (channels zero in every sample),
    longest_quiet_s}."""
    info = probe(path)
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    if a is None:
        return None
    ch, rate = int(a.get("channels") or 1), int(a.get("sample_rate") or SAMPLE_RATE)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", amap, "-f", "s16le", "-c:a", "pcm_s16le", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    block = rate * ch * 2                                   # one second
    n, full, peak, sq = 0, 0, np.zeros(ch, np.int64), np.zeros(ch)
    same, quiet, longest, carry = ch == 2, 0.0, 0.0, b""
    while True:
        data = p.stdout.read(block)
        if not data:
            break
        data = carry + data
        k = len(data) // (2 * ch) * (2 * ch)
        carry = data[k:]
        x = np.frombuffer(data[:k], "<i2").reshape(-1, ch).astype(np.int32)
        if not len(x):
            continue
        ax = np.abs(x)
        n += len(x)
        full += int((ax >= FULL_SCALE).any(axis=1).sum())
        peak = np.maximum(peak, ax.max(axis=0))
        sq += (x.astype(np.float64) ** 2).sum(axis=0)
        if same and not np.array_equal(x[:, 0], x[:, 1]):
            same = False
        if _db(int(ax.max())) < QUIET_DBFS:
            quiet += len(x) / rate
            longest = max(longest, quiet)
        else:
            quiet = 0.0
    p.wait()
    mean = sq / max(n, 1)
    db = lambda v: round(float(v), 2) if np.isfinite(v) else None
    return dict(channels=ch, rate=rate, samples=n, seconds=n / rate,
                peak_dbfs=[db(_db(int(v))) for v in peak],
                mean_dbfs=[db(10 * np.log10(m / FULL_SCALE ** 2)) if m > 0 else None for m in mean],
                full_scale=full, same=bool(same and n), zero=[int(v) == 0 for v in peak] if n else [],
                longest_quiet_s=round(longest, 1))


def frame_steps(path):
    """The picture's frames' own times, sorted (seconds), as the container holds them."""
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                        "-of", "csv=p=0", str(path)], capture_output=True, encoding="utf-8", errors="replace")
    t = []
    for line in p.stdout.split():
        try:
            t.append(float(line.strip(",")))
        except ValueError:
            pass
    return np.sort(np.array(t, float))


def _rate_runs(t, local):
    """The stretches over which the camera held one rate: [[from_s, to_s, frames a second], ...], times from the first
    frame. The first step is left out, as a camera's start (the retake's was 503 ms, its next 128). A stretch begins
    where the local step moves by more than RATE_MOVE from the stretch's first; stretches shorter than RATE_RUN_S are
    joined to the one before (the first to the one after)."""
    if len(local) < 2:
        return []
    runs, start = [], 1
    for i in range(1, len(local) + 1):
        if i == len(local) or abs(local[i] / local[start] - 1) > RATE_MOVE:
            runs.append([start, i])
            start = i
    kept = []
    for a, b in runs:
        if kept and t[b] - t[a] < RATE_RUN_S:
            kept[-1][1] = b
        elif kept and t[kept[-1][1]] - t[kept[-1][0]] < RATE_RUN_S:
            kept[-1][1] = b
        else:
            kept.append([a, b])
    t0 = t[0]
    return [[round(float(t[a] - t0), 2), round(float(t[b] - t0), 2), round((b - a) / float(t[b] - t[a]), 2)]
            for a, b in kept if t[b] > t[a]]


def picture_of(path):
    """{frames, seconds, rate_mean, step_ms (the commonest), steps_ms (the four commonest, with counts), rates (the
    stretches at one rate, from _rate_runs), rate_held (the rate of the longest stretch), gaps (steps longer than GAP
    of the steps around them: frames lost; the first step is left out, as a camera's start), longest_gap_ms,
    first_step_ms, longest_step_ms}."""
    t = frame_steps(path)
    if len(t) < 2:
        return dict(frames=int(len(t)), seconds=0.0, rate_mean=None, step_ms=None, steps_ms=[], rates=[],
                    rate_held=None, gaps=0, longest_gap_ms=None, first_step_ms=None, longest_step_ms=None)
    d = np.diff(t)
    ms = np.round(d * 1000).astype(int)
    counts = Counter(ms.tolist())
    common = counts.most_common(4)
    # the commonest step, with a step a millisecond longer or shorter (a 1-ms clock's rounding) counted in it
    step = max(counts, key=lambda v: counts[v] + counts.get(v - 1, 0) + counts.get(v + 1, 0))
    near = d[np.abs(ms - step) <= 1]
    step_s = float(np.median(near)) if len(near) else float(np.median(d))
    # each step against the steps around it, not against the whole recording's commonest: a camera that ran at half
    # its rate for a while (its exposure settling in dim light) lost no frames (the retake of 2026-12-03)
    half = LOCAL_STEPS // 2
    padded = np.concatenate([np.full(half, d[0]), d, np.full(half, d[-1])])
    local = np.median(np.lib.stride_tricks.sliding_window_view(padded, LOCAL_STEPS), axis=1)
    long_ = d > GAP * local
    long_[0] = False
    rates = _rate_runs(t, local)
    held = max(rates, key=lambda r: r[1] - r[0])[2] if rates else None
    span = float(t[-1] - t[0])
    return dict(frames=int(len(t)), seconds=round(span + step_s, 3), rate_mean=round((len(t) - 1) / span, 4) if span else None,
                step_ms=round(step_s * 1000, 3), steps_ms=[[v, c] for v, c in common], rates=rates, rate_held=held,
                gaps=int(long_.sum()), longest_gap_ms=round(float(d[long_].max()) * 1000, 1) if long_.any() else None,
                first_step_ms=round(float(d[0]) * 1000, 1), longest_step_ms=round(float(d.max()) * 1000, 1))


def clock_state():
    """Whether a time server sets this computer's clock: True, False, or None where it was not read (only Linux's
    systemd says, through `timedatectl`)."""
    if _system() != "linux" or shutil.which("timedatectl") is None:
        return None
    v = _run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], timeout=5).stdout.strip().lower()
    return True if v == "yes" else False if v == "no" else None


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def record_path(target):
    return Path(target).with_name(Path(target).stem + ".capture.json")


def finish(part, target=None, seconds=None, made=None):
    """The part file made final: copied with its times starting at zero (nothing encoded again; one channel of two
    that are the same, or of one that is silent, re-encoded without loss), the record written beside it, and the part
    file removed. Returns the record."""
    part = Path(part)
    if not part.exists():
        raise Stop(f"{part} is not there", EXIT_USAGE)
    if made is None:
        try:
            made = json.loads(_made_path(part).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            made = {}
    info = probe(part)
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None and a is None:
        raise Stop(f"{part.name} holds no picture and no sound")
    if target is None:
        name = part.name[:-len(".part.mkv")] if part.name.endswith(".part.mkv") else part.stem
        target = part.with_name(name + (".mkv" if v is not None else ".flac"))
    target = Path(target)
    if target.exists():
        raise Stop(f"{target} is already there: move it, then finish again", EXIT_USAGE)
    sv, sa = (first_time(part, "v") if v else None), (first_time(part, "a") if a else None)
    if (v is not None and sv is None) or (a is not None and sa is None):
        raise Stop(f"the recording is kept in {part}, but the first times of its "
                   f"{'picture' if v is not None and sv is None else 'sound'} cannot be read")
    starts = [s for s in (sv, sa) if s is not None]
    first = min(starts) if starts else None
    apart = sv is not None and sa is not None and abs(sv - sa) > CLOCKS_APART_S
    asked, asked_mono = made.get("asked"), made.get("asked_monotonic")
    if first is not None and first > 1e9 and (asked is None or abs(first - asked) < 3600) and not apart:
        started, started_from = first, "the devices' own times, on this computer's clock"
    elif first is not None and asked is not None and asked_mono is not None and abs(first - asked_mono) < 3600 and not apart:
        started, started_from = first - asked_mono + asked, ("the devices' own times, on this computer's time since it "
                                                             "started, set against its clock when the recording began")
    elif asked is not None:
        started, started_from = asked, "the moment ffmpeg was started (the devices' own times are on another clock)"
    else:
        started, started_from = None, None
    sound = sound_of(part) if a is not None else None
    keep_ch, kept_said = None, None
    if sound and sound["channels"] == 2:
        if sound["same"]:
            keep_ch, kept_said = 0, ("its two channels were the same in every sample, one microphone's sound copied by "
                                     "the computer, so one is kept")
        elif sound["zero"] == [False, True]:
            keep_ch, kept_said = 0, "its second channel was zero in every sample, so the first alone is kept"
        elif sound["zero"] == [True, False]:
            keep_ch, kept_said = 1, "its first channel was zero in every sample, so the second alone is kept"
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error"]
    amap = "0:a:0"
    if apart:                                   # two clocks: the file read twice, each stream's start moved to the other's
        cmd += ["-itsoffset", f"{first - sv:.6f}", "-i", str(part), "-itsoffset", f"{first - sa:.6f}", "-i", str(part)]
        amap = "1:a:0"
    else:
        cmd += ["-i", str(part)]
    if seconds:
        cmd += ["-t", f"{seconds:.6f}"]
    if v is not None:
        cmd += ["-map", "0:v:0", "-c:v", "copy"]
    if a is not None:
        cmd += ["-map", amap]
        if keep_ch is not None:
            cmd += ["-af", f"pan=mono|c0=c{keep_ch}", "-c:a", "flac"]
        else:
            cmd += ["-c:a", "copy"]
    when = (datetime.fromtimestamp(started, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            if started is not None else None)
    if when:
        cmd += ["-metadata", f"creation_time={when}"]
    cmd += ["-metadata", f"comment=recorded with mcdonald capture {__version__}; how: {record_path(target).name}"]
    cmd += ["-f", "matroska" if target.suffix.lower() == ".mkv" else "flac", str(target)]
    p = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if p.returncode or not target.exists():
        try:
            target.unlink()
        except OSError:
            pass
        raise Stop(f"the recording is kept in {part}, but the final file could not be made from it: "
                   f"{p.stderr.strip()[-300:]}; `mcdonald capture --finish {part}` tries again")
    final = probe(target)
    fv = next((s for s in final.get("streams", []) if s.get("codec_type") == "video"), None)
    fa = next((s for s in final.get("streams", []) if s.get("codec_type") == "audio"), None)
    # the final file held against the part before the part goes: every stream there, and all of the sound (on
    # 2026-12-03 a final file kept none of its sound, and its record gave the part's levels)
    kept = sound_of(target) if fa is not None else None
    want = min(sound["seconds"], seconds) if sound and seconds else (sound["seconds"] if sound else None)
    short = []
    if v is not None and (fv is None or first_time(target, "v") is None):
        short.append("its picture")
    if a is not None and (kept is None or not kept["samples"] or kept["seconds"] < want - max(0.5, 0.02 * want)):
        short.append(f"its sound ({kept['seconds'] if kept else 0:.1f} s of {want:.1f} s)")
    if short:
        try:
            target.unlink()
        except OSError:
            pass
        raise Stop(f"the recording is kept in {part}, but the final file made from it lacked {' and '.join(short)}, so "
                   f"it was not kept; `mcdonald capture --finish {part}` tries again")
    rec = dict(made_by=f"mcdonald capture {__version__}", file=target.name, bytes=target.stat().st_size,
               sha256=sha256(target), started_utc=when, started_from=started_from,
               clock=_clock_said(clock_state()),
               seconds=round(float(final.get("format", {}).get("duration") or 0.0), 3),
               stopped=made.get("stopped", "not known (finished from the part file)"),
               notes=dict(platform=made.get("platform"), note=made.get("note")))
    dev = made.get("devices", {})
    if fv is not None:
        pic = picture_of(target)
        rec["video"] = dict(device=dev.get("video", {}).get("label"), via=dev.get("video", {}).get("via"),
                            codec=fv.get("codec_name"), size=[fv.get("width"), fv.get("height")],
                            kept=made.get("keep"), rate_asked=made.get("rate_asked"), **pic)
    if fa is not None:
        sa_final = first_time(target, "a")
        sv_final = first_time(target, "v") if fv is not None else None
        after = (round(sa_final - sv_final, 3) if sa_final is not None and sv_final is not None else None)
        rec["audio"] = dict(device=dev.get("audio", {}).get("label"), via=dev.get("audio", {}).get("via"),
                            codec=fa.get("codec_name"), sample_rate=int(fa.get("sample_rate") or 0),
                            channels_recorded=sound["channels"] if sound else None,
                            channels_kept=int(fa.get("channels") or 0), channels_said=kept_said,
                            seconds=round(kept["seconds"], 3), peak_dbfs=kept["peak_dbfs"], mean_dbfs=kept["mean_dbfs"],
                            full_scale_samples=kept["full_scale"], longest_quiet_s=kept["longest_quiet_s"],
                            starts_after_picture_s=after,
                            clocks_apart=bool(apart))
    lost = made.get("lost") or {}
    rec["warnings"] = warnings_of(rec, lost)
    rec["ffmpeg"] = dict(version=_ffmpeg_version(), record=made.get("command"), finish=cmd)
    _write_json(record_path(target), rec)
    for f in (part, _made_path(part)):
        try:
            f.unlink()
        except OSError:
            pass
    return rec


def _clock_said(state):
    return dict(time_server=state, said=(
        "this computer's clock, set by a time server" if state is True else
        "this computer's clock, which no time server was setting: it may be off by seconds or more" if state is False else
        "this computer's clock (whether a time server sets it was not read)"))


def _ffmpeg_version():
    m = re.search(r"ffmpeg version (\S+)", _run(["ffmpeg", "-hide_banner", "-version"]).stdout)
    return m.group(1) if m else None


def warnings_of(rec, lost=None):
    out = []
    a, v = rec.get("audio"), rec.get("video")
    if a and a.get("full_scale_samples"):
        out.append(f"{a['full_scale_samples']:,} sample{'s' if a['full_scale_samples'] != 1 else ''} at full scale: "
                   "the sound was clipped there")
    if a and a.get("peak_dbfs") and all(p is None or p < QUIET_DBFS for p in a["peak_dbfs"]):
        out.append("the sound is silence throughout: the microphone was muted, or the wrong one")
    elif a and (a.get("longest_quiet_s") or 0) >= QUIET_WARN_S:
        out.append(f"a silence of {a['longest_quiet_s']:.0f} s: the microphone may have been muted for a while")
    if v and v.get("gaps"):
        out.append(f"{v['gaps']} step{'s' if v['gaps'] != 1 else ''} between frames longer than {GAP:g} of the steps "
                   f"around {'them' if v['gaps'] != 1 else 'it'} (the longest {v['longest_gap_ms']:.0f} ms): frames the "
                   "camera or the computer lost")
    if v and len(v.get("rates") or []) > 1:
        r = v["rates"]
        said = [f"{r[0][2]:.1f} frames a second until {r[0][1]:.1f} s"]
        said += [f"{x[2]:.1f} from {x[0]:.1f} s" for x in r[1:]]
        out.append("the camera changed its rate as it ran: " + ", then ".join(said) + ". Cameras do this as their "
                   "automatic exposure settles; the frames between were not lost")
    if v and (v.get("rate_held") or v.get("rate_mean")):
        held = v.get("rate_held") or v["rate_mean"]
        asked = v.get("rate_asked")
        try:
            asked = float(Fraction(str(asked))) if asked else None
        except (ValueError, ZeroDivisionError):
            asked = None
        if (asked and held < 0.75 * asked) or (not asked and held < SLOW_RATE):
            mixed = len(v.get("rates") or []) > 1 and v.get("rate_mean")
            out.append(f"the camera gave {held:.1f} frames a second"
                       + (f" for most of the recording ({v['rate_mean']:.1f} on average)" if mixed else "")
                       + (f", where {asked:g} were asked for" if asked else "")
                       + ": in dim light many cameras lengthen each exposure and slow down. More light, or the camera's "
                         "own setting for a steady rate, gives more" + ("" if asked else " (--rate asks for one)"))
    if a and a.get("clocks_apart"):
        out.append("the camera's and the microphone's times were on different clocks: their starts were lined up, so the "
                   "sound may be off the picture by the time the devices took to open")
    for line, n in (lost or {}).items():
        out.append(f"ffmpeg said {n} time{'s' if n != 1 else ''}: {line}")
    return out


def said(rec):
    """The record in sentences."""
    lines = []
    size = rec["bytes"] / 1024 ** 2
    m, s = divmod(rec["seconds"], 60)
    dur = f"{int(m)} min {s:.0f} s" if m else f"{s:.1f} s"
    lines.append(f"Recorded {dur} to {rec['file']} ({size:,.1f} MB).")
    v, a = rec.get("video"), rec.get("audio")
    if v:
        rate = f"{v['rate_mean']:.3f}".rstrip("0").rstrip(".") if v.get("rate_mean") else "?"
        lines.append(f"Picture: {v['frames']:,} frames of {v['size'][0]} by {v['size'][1]} from {v['device']}, "
                     f"{rate} a second; {v['kept']}. "
                     + (f"The commonest step between frames {v['step_ms']:.1f} ms; "
                        + (f"{v['gaps']} longer than {GAP:g} of it (frames lost)." if v["gaps"] else "none lost.")
                        if v.get("step_ms") else ""))
    if a:
        ch = a["channels_kept"]
        lines.append(f"Sound: {a['sample_rate']:,} samples a second from {a['device']}, {ch} channel{'s' if ch != 1 else ''}"
                     + (f" ({a['channels_said']})" if a.get("channels_said") else "") + ", kept without loss (FLAC).")
        pk = [p for p in (a.get("peak_dbfs") or []) if p is not None]
        mn = [p for p in (a.get("mean_dbfs") or []) if p is not None]
        if pk:
            lines.append(f"Its loudest {max(pk):.1f} dBFS, its mean {max(mn):.1f} dBFS"
                         + (f"; {a['full_scale_samples']:,} samples at full scale (clipped)." if a.get("full_scale_samples")
                            else "; nothing at full scale."))
        late = a.get("starts_after_picture_s")
        if late:
            lines.append(f"The sound starts {abs(late) * 1000:.0f} ms {'after' if late > 0 else 'before'} the first frame.")
    if rec.get("started_utc"):
        lines.append(f"It began at {rec['started_utc'].replace('T', ' ').replace('Z', ' UTC')}, by {rec['clock']['said']}.")
    for w in rec.get("warnings", []):
        lines.append(f"Warning: {w}.")
    lines.append(f"How it was made, and the file's SHA-256: {record_path(rec['file']).name}.")
    return lines


def next_steps(rec, target):
    out = []
    t = str(target)
    q = f'"{t}"' if " " in t else t
    if rec.get("video"):
        out.append(f"mcdonald look {q}")
    if rec.get("audio"):
        p = (rec.get("notes") or {}).get("platform")
        out.append(f"mcdonald audio {q}" + (f" --platform {p}" if p else ""))
    return out


# ---- the command ------------------------------------------------------------------------------------------------
def _progress_line(st, tty):
    m, s = divmod(int(st["elapsed"]), 60)
    h, m = divmod(m, 60)
    clock = f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
    bits = [f"recording {clock}"]
    if st.get("frames"):
        bits.append(f"{st['frames']:,} frames")
    if st.get("peak_db") is not None:
        pk = st["peak_db"]
        bits.append("sound " + ("silent" if not np.isfinite(pk) else f"loudest {pk:5.1f} dBFS"))
        if st.get("clipped"):
            bits.append(f"{st['clipped']:,} clipped")
    return "  " + "  ·  ".join(bits) + ("   (Enter or Ctrl-C stops)" if tty else "")


def main():
    from .audio import PLATFORMS
    from .report import emit, envelope, inputs_of, said_to_stderr
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples:\n"
               "  mcdonald capture --list                       what can be recorded here, numbered\n"
               "  mcdonald capture --audio default --platform aircraft --note \"seat 23A, over the wing\"\n"
               "  mcdonald capture --video 1 --audio 2 --seconds 60\n"
               "  mcdonald capture --video test --audio test --seconds 5   a check with no device\n"
               "  mcdonald capture --finish capture-20261202-183012Z.part.mkv   a recording that was cut off")
    ap.add_argument("--list", action="store_true", help="list the cameras and microphones that can be recorded, numbered")
    ap.add_argument("--video", metavar="CAMERA",
                    help="the camera: its number from --list, part of its name, or `test` (ffmpeg's test pattern)")
    ap.add_argument("--audio", metavar="MICROPHONE",
                    help="the microphone: its number from --list, part of its name, `default`, or `test` (a 440-Hz tone)")
    ap.add_argument("--seconds", type=float, help="stop after this long (default: when you press Enter or Ctrl-C)")
    ap.add_argument("--save", metavar="PATH",
                    help="the file to write (.mkv with a picture, .flac for sound alone), or a folder for it "
                         "(default: capture-<UTC time> in the current folder)")
    ap.add_argument("--size", metavar="WxH", help="the picture's size to ask of the camera, such as 1920x1080")
    ap.add_argument("--rate", metavar="FPS", help="frames a second to ask of the camera, such as 30")
    ap.add_argument("--sample-rate", type=int, default=SAMPLE_RATE,
                    help=f"samples a second to ask of the microphone on Linux (default {SAMPLE_RATE})")
    ap.add_argument("--channels", type=int, default=None,
                    help=f"channels to ask of the microphone on Linux (default {CHANNELS}; two the same are kept as one)")
    ap.add_argument("--platform", choices=list(PLATFORMS),
                    help="where the microphone was: kept in the record, and named in the `audio` command it suggests")
    ap.add_argument("--note", help="anything to keep with the recording: a flight number, a seat, a place, a direction")
    ap.add_argument("--finish", metavar="PART", help="make the final file from a recording that was cut off (its .part.mkv)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON on stdout")
    args = ap.parse_args()
    if args.channels is not None and not 1 <= args.channels <= 8:
        ap.error("--channels: give 1 to 8")
    if args.sample_rate < 8000:
        ap.error("--sample-rate: give 8000 or more")

    if args.finish:
        with said_to_stderr(args.json) as lines:
            rec = finish(args.finish)
            target = Path(args.finish).with_name(rec["file"])
            print("\n".join(said(rec)))
            for c in next_steps(rec, target):
                print(f"next: {c}")
        if args.json:
            emit(envelope("capture", inputs_of(args), files=[target, record_path(target)],
                          results=dict(rec, said=lines)))
        return 0

    needs_list = args.list or (args.video is None and args.audio is None)
    found = None
    if needs_list or (args.video not in (None, "test")) or (args.audio not in (None, "test")):
        found = sources()
    if needs_list:
        with said_to_stderr(args.json) as lines:
            print("\n".join(listed(found)))
            if not args.list:
                print("\nSay what to record: --video and --audio take a number from this list, part of a name, or "
                      "`test`; --audio default takes the computer's own choice. `mcdonald capture --help` says more.")
        if args.json:
            emit(envelope("capture", inputs_of(args),
                          results=dict(sources=[dict(kind=s.kind, via=s.via, name=s.name, label=s.label,
                                                     default=s.default, plays=s.plays,
                                                     number=numbered(found, s.kind).index(s) + 1) for s in found],
                                       said=lines)))
        return 0

    try:
        video = choose(found, "video", args.video) if args.video is not None else None
        audio = choose(found, "audio", args.audio) if args.audio is not None else None
        plan = Plan(video, audio, save=args.save, seconds=args.seconds, size=args.size, rate=args.rate,
                    sample_rate=args.sample_rate, channels=args.channels, platform=args.platform, note=args.note)
        plan.inputs()
    except ValueError as e:
        raise Stop(str(e), EXIT_USAGE) from e

    tty = sys.stderr.isatty() and not args.json
    stop = threading.Event()
    if sys.stdin is not None and sys.stdin.isatty() and not args.json:
        threading.Thread(target=lambda: (sys.stdin.readline(), stop.set()), daemon=True).start()
    if os.name == "posix":
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
    last = [0.0]

    def tick(st):
        if tty:
            sys.stderr.write("\r" + _progress_line(st, True).ljust(100)[:140])
            sys.stderr.flush()
        elif st["elapsed"] - last[0] >= 10:
            last[0] = st["elapsed"]
            print(_progress_line(st, False), file=sys.stderr)

    def say(text):
        if tty:
            sys.stderr.write("\n")
        print(f"  note: {text}", file=sys.stderr)

    with said_to_stderr(args.json) as lines:
        what = " and ".join(x for x in (video and f"the picture from {video.label}", audio and f"the sound from {audio.label}") if x)
        print(f"Recording {what} to {plan.target}" + (f" for {args.seconds:g} s" if args.seconds else "") + ".")
        rec = record(plan, stop=stop, tick=tick, say=say)
        if tty:
            sys.stderr.write("\n")
        print("\n".join(said(rec)))
        for c in next_steps(rec, plan.target):
            print(f"next: {c}")
    if args.json:
        emit(envelope("capture", inputs_of(args), files=[plan.target, record_path(plan.target)],
                      results=dict(rec, said=lines)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
