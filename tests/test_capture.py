"""Does `mcdonald capture` record what it says, keep the sound's samples and the frames' own times, and say what it did?

- The device lists, read from what ffmpeg prints: Video4Linux's formats (a name with colons in it, a node that is no
  camera), PulseAudio's sources (the default starred, a monitor kept apart), AVFoundation's (the screens left out) and
  DirectShow's (ffmpeg 5's form and ffmpeg 4's). Choosing one by number, `default`, part of a name, `test`; a name two
  share, and a number past the list, refused.
- The plan: the file's name and kind, sizes and rates refused when malformed, and the ffmpeg command for each kind of
  device: a camera that sends Motion JPEG copied, raw frames encoded once, PulseAudio asked for two channels, a Mac's
  and a Windows computer's devices opened as one input.
- Recordings of ffmpeg's test pattern and tone, in time (no device needed): the final file, the part file gone, the
  frames' count and their even steps, the record's SHA-256 against the file, the clip read by `clip.probe` as 30 a
  second, the tone at 440 Hz in `audio.decode`; sound alone to FLAC; a recording stopped from another thread; the
  command with --json.
- The window's view of the camera (`Plan.preview`): a third output only when asked, the file's frames as without it.
- A PulseAudio microphone no longer listed is refused before ffmpeg starts: PulseAudio would record another under its name.
- The second pass on part files made here, as a cut-off recording leaves them (`--finish`): the times start at zero
  with the gap between picture and sound kept; two equal channels kept as one and a silent channel left out, the
  samples kept to the bit; a clipped sound, a silent one, and frames lost, each said; two clocks far apart lined up,
  and said.

    python3 tests/test_capture.py        # or: pytest tests/

No video data and no camera or microphone needed: ffmpeg's own test sources stand in for the devices.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald import capture  # noqa: E402
from mcdonald.capture import Source  # noqa: E402

FAIL = []
ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="mcd-capture-"))


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}", flush=True)
    if not cond:
        FAIL.append(label)
    return cond


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def samples(path, amap="0:a:0"):
    """Every channel's 16-bit samples, (n, channels)."""
    info = capture.probe(path)
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    ch = int(a["channels"])
    raw = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", amap, "-f", "s16le", "-c:a", "pcm_s16le", "-"]).stdout
    return np.frombuffer(raw, "<i2").reshape(-1, ch)


# ---------------------------------------------------------------- the device lists
V4L2_FORMATS = """[video4linux2,v4l2 @ 0x55912056e200] Compressed:       mjpeg :          Motion-JPEG : 640x480 1280x720 1920x1080 3264x2448
[video4linux2,v4l2 @ 0x55912056e200] Raw       :     yuyv422 :           YUYV 4:2:2 : 640x480 800x600 1920x1080
[in#0 @ 0x55912056df40] Error opening input: Immediate exit requested
"""
PULSE = """Auto-detected sources for pulse:
  alsa_input.usb-IPEVO_V4K-02.mono-fallback [IPEVO V4K Mono] (none)
  alsa_output.usb-Schiit_Modi_5-00.analog-stereo.monitor [Monitor of Modi 5 Analog Stereo] (none)
* alsa_input.usb-Shure_MVX2U-01.mono-fallback [Shure MVX2U GEN 2 Mono] (none)
"""
AVF = """[AVFoundation indev @ 0x7f8] AVFoundation video devices:
[AVFoundation indev @ 0x7f8] [0] FaceTime HD Camera
[AVFoundation indev @ 0x7f8] [1] Capture screen 0
[AVFoundation indev @ 0x7f8] AVFoundation audio devices:
[AVFoundation indev @ 0x7f8] [0] MacBook Pro Microphone
[AVFoundation indev @ 0x7f8] [1] Shure MVX2U GEN 2
: Input/output error
"""
DSHOW5 = """[dshow @ 000001] "Integrated Camera" (video)
[dshow @ 000001]   Alternative name "@device_pnp_\\\\?\\usb#vid_04f2"
[dshow @ 000001] "Microphone Array (Realtek(R) Audio)" (audio)
[dshow @ 000001]   Alternative name "@device_cm_{33D9A762}\\wave_{3D1B}"
dummy: Immediate exit requested
"""
DSHOW4 = """[dshow @ 000001] DirectShow video devices (some may be both video and audio devices)
[dshow @ 000001]  "USB2.0 HD UVC WebCam"
[dshow @ 000001]     Alternative name "@device_pnp_\\\\?\\usb#vid_13d3"
[dshow @ 000001] DirectShow audio devices
[dshow @ 000001]  "Microphone (Realtek High Definition Audio)"
[dshow @ 000001]     Alternative name "@device_cm_{33D9A762}\\wave_{AB}"
"""


class Faked:
    """`capture._run` answering with canned output, by the command's arguments."""

    def __init__(self, answers):
        self.answers, self.was = answers, None

    def __enter__(self):
        self.was = capture._run

        def fake(cmd, timeout=20):
            for key, (out, err) in self.answers.items():
                if key in " ".join(cmd):
                    return subprocess.CompletedProcess(cmd, 0, out, err)
            return subprocess.CompletedProcess(cmd, 1, "", "")
        capture._run = fake
        capture._ffmpeg_lists.cache_clear()
        return self

    def __exit__(self, *exc):
        capture._run = self.was
        capture._ffmpeg_lists.cache_clear()


def test_the_device_lists():
    print("\nthe device lists, from what ffmpeg prints")
    with Faked({"-list_formats all -i /dev/video0": ("", V4L2_FORMATS)}):
        fm = capture.v4l2_formats("/dev/video0")
    check(fm.get("mjpeg") == (True, ["640x480", "1280x720", "1920x1080", "3264x2448"])
          and fm.get("yuyv422", (None, []))[0] is False and "1920x1080" in fm["yuyv422"][1],
          "Video4Linux: compressed and raw formats with their sizes, a name with colons in it (YUYV 4:2:2) read whole",
          str(fm))
    with Faked({"-list_formats all -i /dev/video1": ("", "Error opening input: Inappropriate ioctl for device")}):
        check(capture.v4l2_formats("/dev/video1") == {}, "a node that is no camera (a UVC camera's metadata) has no formats")
    with Faked({"-sources pulse": (PULSE, "")}):
        got = capture._sources_listed("pulse")
    check([g[1] for g in got] == ["IPEVO V4K Mono", "Monitor of Modi 5 Analog Stereo", "Shure MVX2U GEN 2 Mono"]
          and [g[2] for g in got] == [False, False, True], "PulseAudio: every source, the default starred", str(got))
    with Faked({"-f avfoundation -list_devices": ("", AVF)}):
        mac = capture._mac_sources()
    check([(s.kind, s.name, s.label) for s in mac] == [("video", "0", "FaceTime HD Camera"),
                                                       ("audio", "0", "MacBook Pro Microphone"),
                                                       ("audio", "1", "Shure MVX2U GEN 2")],
          "AVFoundation: cameras and microphones by number, the screens left out", str(mac))
    with Faked({"-f dshow": ("", DSHOW5)}):
        w5 = capture._windows_sources()
    with Faked({"-f dshow": ("", DSHOW4)}):
        w4 = capture._windows_sources()
    check([(s.kind, s.name) for s in w5] == [("video", "Integrated Camera"), ("audio", "Microphone Array (Realtek(R) Audio)")],
          "DirectShow as ffmpeg 5 on prints it: each device with its kind, the alternative names left out", str(w5))
    check([(s.kind, s.name) for s in w4] == [("video", "USB2.0 HD UVC WebCam"),
                                            ("audio", "Microphone (Realtek High Definition Audio)")],
          "DirectShow as ffmpeg 4 prints it: under its headings", str(w4))


def _found():
    fm = {"mjpeg": (True, ["640x480", "1920x1080"]), "yuyv422": (False, ["640x480"])}
    return [Source("video", "v4l2", "/dev/video0", "IPEVO V4K", False, False, fm),
            Source("video", "v4l2", "/dev/video2", "Raw Cam", False, False, {"yuyv422": (False, ["1280x720"])}),
            Source("audio", "pulse", "out.monitor", "Monitor of Modi 5", False, True, None),
            Source("audio", "pulse", "in.ipevo", "IPEVO V4K Mono", False, False, None),
            Source("audio", "pulse", "in.shure", "Shure MVX2U GEN 2 Mono", True, False, None)]


def test_choosing_a_device():
    print("\nchoosing a device")
    found = _found()
    mics = capture.numbered(found, "audio")
    check([s.label for s in mics] == ["IPEVO V4K Mono", "Shure MVX2U GEN 2 Mono", "Monitor of Modi 5"],
          "the microphones numbered before what the computer plays", str([s.label for s in mics]))
    check(capture.choose(found, "audio", "2").name == "in.shure", "by its number in the list")
    check(capture.choose(found, "audio", "default").name == "in.shure", "`default`: the one the system marks")
    check(capture.choose(found, "audio", "shure").name == "in.shure", "by part of its name, any case")
    check(capture.choose(found, "audio", "test") is capture.TEST_AUDIO and capture.choose(found, "video", "test")
          is capture.TEST_VIDEO, "`test`: ffmpeg's test tone and pattern")
    for spec, word in (("mono", "2 microphones"), ("9", "there is no microphone 9"), ("zoom", "no microphone is named")):
        try:
            capture.choose(found, "audio", spec)
            check(False, f"{spec!r} refused")
        except ValueError as e:
            check(word in str(e), f"{spec!r} refused, with why", str(e)[:90])
    try:
        capture.choose([], "video", "1")
        check(False, "no camera: refused")
    except ValueError as e:
        check("no camera was found" in str(e) and "--video test" in str(e),
              "no camera at all: said so, and the test pattern offered", str(e)[:90])
    text = "\n".join(capture.listed(found))
    check("Cameras:" in text and "IPEVO V4K   (/dev/video0, sends compressed frames, kept as sent)" in text
          and "Shure MVX2U GEN 2 Mono   (the default)" in text and "What this computer plays" in text and "test" in text,
          "the list as a person reads it", text.replace("\n", " | ")[:200])


def test_the_plan():
    print("\nthe plan: the file and the ffmpeg command")
    found = _found()
    cam, raw, mic = found[0], found[1], found[4]
    p = capture.Plan(cam, mic, now=capture.datetime(2026, 12, 2, 18, 30, 12, tzinfo=capture.timezone.utc))
    check(p.target == Path("capture-20261202-183012Z.mkv") and p.part == Path("capture-20261202-183012Z.part.mkv"),
          "a picture: capture-<UTC time>.mkv, recorded into its .part.mkv", str(p.target))
    s = capture.Plan(None, mic, save=str(TMP), now=capture.datetime(2026, 12, 2, 18, 30, 12, tzinfo=capture.timezone.utc))
    check(s.target == TMP / "capture-20261202-183012Z.flac", "sound alone, into a folder: .flac", str(s.target))
    check(capture.Plan(None, mic, save=str(TMP / "cabin")).target == TMP / "cabin.flac", "a name with no ending gets one")
    for kw, word in ((dict(video=cam, audio=None, save="x.flac"), ".mkv"), (dict(video=None, audio=None), "say what"),
                     (dict(video=cam, audio=None, size="1920"), "WIDTHxHEIGHT"),
                     (dict(video=cam, audio=None, rate="fast"), "frames a second"),
                     (dict(video=None, audio=mic, seconds=0), "above zero")):
        try:
            capture.Plan(**kw)
            check(False, f"refused: {kw}")
        except ValueError as e:
            check(word in str(e), f"refused with why: {word}", str(e)[:80])
    cmd = p.command()
    j = " ".join(cmd)
    check("-f v4l2 -timestamps mono2abs -input_format mjpeg -video_size 1920x1080 -i /dev/video0" in j and "-c:v copy" in j
          and "the camera's own frames" in p.keep,
          "a camera that sends Motion JPEG: asked for it at 1920x1080 on this computer's clock, and its frames copied", p.keep)
    check("-f pulse -sample_rate 48000 -channels 2 -i in.shure" in j and "-copyts" in j
          and j.endswith("-map 1:a:0 -ac 2 -c:a pcm_s16le -f s16le pipe:1") and "-c:a flac" in j,
          "PulseAudio asked for 48,000 a second and two channels; the times kept; FLAC to the file, 16-bit to the levels")
    check(any(a in cmd for a in ("passthrough", "0")) and ("-fps_mode" in cmd or "-vsync" in cmd),
          "every frame kept at its own time (-fps_mode passthrough)")
    r = capture.Plan(raw, None, size="1280x720", rate="30")
    jr = " ".join(r.command())
    check("-input_format yuyv422 -video_size 1280x720 -framerate 30 -i /dev/video2" in jr
          and ("-c:v libx264" in jr or "-c:v ffv1" in jr) and "raw frames, encoded" in r.keep,
          "raw frames: encoded once", r.keep)
    mac = capture.Plan(Source("video", "avfoundation", "0", "FaceTime", False, False, None),
                       Source("audio", "avfoundation", "1", "Shure", False, False, None))
    ins, vm, am = mac.inputs()
    check(ins[-2:] == ["-i", "0:1"] and "-framerate" in ins and ins[ins.index("-framerate") + 1] == "30"
          and (vm, am) == ("0:v:0", "0:a:0"), "a Mac: camera and microphone as one input, at 30 a second", " ".join(ins))
    win = capture.Plan(Source("video", "dshow", "Integrated Camera", "Integrated Camera", False, False, None),
                       Source("audio", "dshow", "Microphone (Realtek)", "Microphone (Realtek)", False, False, None))
    ins, vm, am = win.inputs()
    check(ins[-1] == "video=Integrated Camera:audio=Microphone (Realtek)" and (vm, am) == ("0:v:0", "0:a:0"),
          "Windows: camera and microphone as one DirectShow input", ins[-1])
    # ffmpeg 9.1 takes -thread_queue_size for an output only, and refuses a command that gives it before an input:
    # nothing was recorded on the Mac and Windows CI runners (2026-12-04). Here an ffmpeg that refuses it is stood in
    run, capture._run = capture._run, lambda cmd, timeout=20: subprocess.CompletedProcess(cmd, 1, "", "refused")
    try:
        capture.input_queue.cache_clear()
        bare = [" ".join(capture.Plan(capture.TEST_VIDEO, capture.TEST_AUDIO).inputs()[0]), " ".join(mac.inputs()[0]),
                " ".join(win.inputs()[0])]
    finally:
        capture._run = run
        capture.input_queue.cache_clear()
    check(not any("thread_queue_size" in b for b in bare) and all(" -i " in b for b in bare),
          "an ffmpeg that refuses -thread_queue_size before an input (9.1) is not given it, on any input",
          bare[1])
    try:
        capture.Plan(Source("video", "avfoundation", "0", "FaceTime", False, False, None), capture.TEST_AUDIO).inputs()
        check(False, "a Mac's camera with the test tone: refused")
    except ValueError as e:
        check("together" in str(e), "a Mac's camera with the test tone: refused, with why", str(e)[:80])


# ---------------------------------------------------------------- recordings of the test sources
def test_a_recording_of_the_test_sources():
    print("\na recording of the test pattern and tone, in time")
    plan = capture.Plan(capture.TEST_VIDEO, capture.TEST_AUDIO, save=str(TMP / "both.mkv"), seconds=3,
                        platform="aircraft", note="a check")
    ticks, said = [], []
    t0 = time.time()
    rec = capture.record(plan, tick=ticks.append, say=said.append)
    took = time.time() - t0
    f = TMP / "both.mkv"
    check(f.exists() and not plan.part.exists() and not capture._made_path(plan.part).exists(),
          "the final file written, the part file and its note gone")
    check(took >= 3.0, "it records in time, not as fast as ffmpeg can draw", f"{took:.1f} s for 3 s")
    v, a = rec.get("video") or {}, rec.get("audio") or {}
    check(abs(v.get("frames", 0) - 90) <= 3 and v.get("gaps") == 0 and abs(v.get("step_ms", 0) - 33.3) < 1.0,
          "90 frames or so, steps of 33 ms, none lost", f"{v.get('frames')} frames, step {v.get('step_ms')} ms")
    check(abs(rec["seconds"] - 3.0) < 0.2, "--seconds 3: three seconds kept", f"{rec['seconds']} s")
    check(a.get("channels_recorded") == 2 and a.get("channels_kept") == 1 and "the same in every sample" in a.get("channels_said", ""),
          "the test tone's two equal channels kept as one, and said so", a.get("channels_said", ""))
    check(rec["sha256"] == hashlib.sha256(f.read_bytes()).hexdigest() and rec["bytes"] == f.stat().st_size,
          "the record's SHA-256 and size are the file's")
    on_disk = json.loads(capture.record_path(f).read_text(encoding="utf-8"))
    check(on_disk["sha256"] == rec["sha256"] and on_disk["notes"] == {"platform": "aircraft", "note": "a check"}
          and on_disk["ffmpeg"]["record"][0] == "ffmpeg", "the record beside the file: its hash, the notes, the commands")
    when = capture.datetime.fromisoformat(rec["started_utc"].replace("Z", "+00:00")).timestamp()
    check(rec["started_from"].startswith("the devices' own times") and abs(when - t0) < 5,
          "the start by this computer's clock, within seconds of when it was asked", rec["started_utc"])
    check(ticks and ticks[-1]["frames"] >= v.get("frames", 0) and ticks[-1]["mean_db"] is not None and not said
          and len(ticks) < 4 * took, "the levels and the frames given twice a second while it records; nothing to warn of",
          f"{len(ticks)} ticks, last {ticks[-1] if ticks else None}")
    from mcdonald import clip as vf
    info = vf.probe(f)
    check(info["fps"] == 30 and info["clock"]["kind"] in ("even", "rounded"),
          "the package reads it as 30 frames a second on an even clock", str(info["clock"].get("kind")))
    from mcdonald import audio
    x = audio.decode(f)
    spec = np.abs(np.fft.rfft(x[: 16000 * 2]))
    peak = np.argmax(spec) * 16000 / (2 * 16000)
    check(abs(peak - 440) < 1.0, "`audio` decodes its sound: the tone at 440 Hz", f"{peak:.1f} Hz")
    lines = capture.said(rec)
    check(any("Picture: " in s for s in lines) and any("Sound: " in s for s in lines) and any("began at" in s for s in lines),
          "the record in sentences", " | ".join(lines)[:200])
    check(capture.next_steps(rec, f)[-1].endswith("--platform aircraft"), "the next command named, with the platform")


def test_sound_alone_and_a_stop_from_another_thread():
    print("\nsound alone, stopped from another thread")
    plan = capture.Plan(None, capture.TEST_AUDIO, save=str(TMP / "alone"), channels=1)
    stop, going = threading.Event(), threading.Event()

    def stopper():                           # as the window would: from its own thread, once the recording is going
        if going.wait(60):
            time.sleep(2.0)
        stop.set()
    threading.Thread(target=stopper, daemon=True).start()
    noted = []

    def tick(st):
        if st["elapsed"] > 0:
            going.set()
            if not noted:
                try:
                    noted.append(json.loads(capture._made_path(plan.part).read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    noted.append({})
    rec = capture.record(plan, stop=stop, tick=tick)
    n = noted[0] if noted else {}
    check(n.get("devices", {}).get("audio", {}).get("label") == capture.TEST_AUDIO.label and n.get("stopped", "").startswith("not known")
          and n.get("command", [None])[0] == "ffmpeg",
          "while it records, the note beside the part file already names the devices and the command (for --finish after a cut)",
          str(n.get("devices")))
    f = TMP / "alone.flac"
    a = rec.get("audio") or {}
    check(f.exists() and capture.probe(f)["streams"][0]["codec_name"] == "flac" and "video" not in rec,
          "sound alone: a FLAC file, no picture")
    check(a.get("channels_recorded") == 1 and a.get("channels_kept") == 1 and a.get("channels_said") is None
          and a.get("sample_rate") == 48000, "one channel asked, one kept, nothing to say of it", str(a.get("channels_said")))
    check(1.5 < rec["seconds"] < 6.0 and rec["stopped"] == "asked", "stopped when asked, its file closed",
          f"{rec['seconds']} s, {rec['stopped']}")


def test_a_stop_ffmpeg_does_not_hear():
    """ffmpeg is ended with whatever it started (`clip.end`, IDEAS WG5, docs/method.md section 138) when it does not
    close its file STOP_WAIT_S after it is asked to, and when a device list's run passes its time limit (`_run`). In
    front of it a shim, as each system has them: on Windows one that starts ffmpeg as a child of its own and waits for
    it, as Chocolatey's ffmpeg.exe (the GitHub runner's) does; elsewhere one that execs it. Before the fix, on Windows,
    the shim alone was ended: the real ffmpeg recorded on, and `_run` waited for its end."""
    print("\na stop ffmpeg does not hear, with a shim in front of it")
    shim = TMP / "shim.py"
    shim.write_text("import os, subprocess, sys\n" + ("sys.exit(subprocess.call(['ffmpeg', *sys.argv[1:]]))\n"
                                                     if sys.platform == "win32" else "os.execvp('ffmpeg', ['ffmpeg', *sys.argv[1:]])\n"))

    class Deaf(capture.Plan):                     # ffmpeg reads nothing from its stdin: the "q" that asks it to stop goes unheard
        def command(self):
            cmd = super().command()
            return [sys.executable, str(shim), "-nostdin", *cmd[1:]]
    plan = Deaf(capture.TEST_VIDEO, None, save=str(TMP / "deaf.mkv"))
    stop, asked = threading.Event(), {}

    def tick(st):                                 # once the recording is on the disk, so that there is a file to grow:
        try:                                      # x264's lookahead and Matroska's buffer hold the first 4 s back on
            on_disk = plan.part.stat().st_size    # arthur, and a stop at 1 s left Windows' hard end nothing (wg1 run 161)
        except OSError:
            on_disk = 0
        if not stop.is_set() and (on_disk >= 65536 or st["elapsed"] > 15):
            asked.update(t=time.monotonic(), on_disk=on_disk)
            stop.set()
    wait_was, capture.STOP_WAIT_S = capture.STOP_WAIT_S, 1.0
    try:
        try:
            got = capture.record(plan, stop=stop, tick=tick)
        except capture.Stop as e:
            got = e
    finally:
        capture.STOP_WAIT_S = wait_was
    back = time.monotonic()
    files = [f for f in (plan.part, plan.target) if f.exists()]
    sizes = [f.stat().st_size for f in files]
    time.sleep(1.5)
    later = [f.stat().st_size if f.exists() else -1 for f in files]
    check(asked and asked["on_disk"] >= 65536 and files and back - asked["t"] < 10 and sizes == later,
          "asked to stop once 64 KB of it is on the disk, an ffmpeg that does not hear it is ended a stop-wait later with "
          "what it started (on Windows the real ffmpeg behind a shim): back within 10 s, and the file does not grow "
          "afterwards", f"{asked.get('on_disk')} bytes on disk at the stop, back {back - asked.get('t', back):.1f} s after "
          f"it; {[f.name for f in files]} {sizes} then {later}; {got.get('stopped') if isinstance(got, dict) else got}")
    paced = TMP / "paced"
    paced.mkdir()
    t0 = time.monotonic()
    got = capture._run([sys.executable, str(shim), "-v", "error", "-nostdin", "-y", "-re", "-f", "lavfi", "-i",
                        "testsrc=size=160x90:rate=30", "-t", "20", str(paced / "f%05d.png")], timeout=2)
    back, n_back = time.monotonic() - t0, len(list(paced.glob("f*.png")))
    time.sleep(1.5)
    n_later = len(list(paced.glob("f*.png")))
    check(got.returncode == 1 and got.stdout == "" and back < 5 and 0 < n_back < 600 and n_later == n_back,
          "a device list's run past its time limit is ended with what it started: back within 5 s of 20, nothing "
          "written afterwards", f"code {got.returncode}, back in {back:.1f} s with {n_back} frames, {n_later} 1.5 s later")


def test_the_windows_view_of_the_camera():
    print("\nthe window's view of the camera while it records (`Plan.preview`)")
    found = _found()
    cam, mic = found[0], found[4]
    plain = " ".join(capture.Plan(cam, mic).command())
    seen = capture.Plan(cam, mic, preview=TMP / "view.jpg").command()
    j = " ".join(seen)
    check("image2" not in plain and j.startswith(plain) and seen[-1] == str(TMP / "view.jpg")
          and "-map 0:v:0 -vf select='isnan(t)+isnan(prev_selected_t)+gte(t-prev_selected_t,0.0300)'," in j
          and "-fps_mode passthrough -update 1" in j and "fps=" not in j[len(plain):],
          "asked for, a third output after the command line's own, its frames thinned as they come (`select`, not `fps`, "
          "which holds each picture for a later frame) and small; not asked, none", j[len(plain):][:150])
    check("image2" not in " ".join(capture.Plan(None, mic, preview=TMP / "view.jpg").command()),
          "sound alone: no picture to show")
    view = TMP / "view.jpg"
    plan = capture.Plan(capture.TEST_VIDEO, None, save=str(TMP / "viewed.mkv"), seconds=3, preview=view)
    shown, new, looks, done = [], [], [], threading.Event()

    def tick(st):
        if view.exists():
            shown.append(view.read_bytes()[:2])

    def watch():                                  # each new picture, as the window looks for one (a new file, or newer)
        last = None
        while not done.is_set():
            looks.append(time.monotonic())
            try:
                s = view.stat()
                at = (s.st_ino, s.st_mtime_ns, s.st_size)
            except OSError:
                at = None
            if at is not None and at != last:
                new.append(time.monotonic())
                last = at
            time.sleep(0.003)
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        rec = capture.record(plan, tick=tick)
    finally:
        done.set()
        watcher.join(5)
    v = rec.get("video") or {}
    w = next((s for s in capture.probe(view)["streams"] if s.get("codec_type") == "video"), {}) if view.exists() else {}
    check(shown and all(b == b"\xff\xd8" for b in shown) and w.get("width") == 640,
          "while it records, a picture of what the camera sees, a JPEG whole each time it is read, 640 wide",
          f"{len(shown)} reads, {w.get('width')} wide")
    steps = sorted(b - a for a, b in zip(new, new[1:]))
    rate = (len(new) - 1) / (new[-1] - new[0]) if len(new) > 2 else 0.0
    # What a reader sees depends on the computer's timers too. Where they wake a 3-ms look within 6 ms (arthur: 3.1 ms,
    # loaded or not), the pattern's frames come evenly and nearly every one is seen. Where they wake it 15-37 ms late (a
    # Mac runner, whose macOS gathers timers together), the pattern's own clock (`realtime`) gives its frames in bursts
    # as well, and a reader sees 12-22 a second of the 30 that ffmpeg writes (method 136). There the bound is twice what
    # 0.6.1's view gave on any computer: `fps=4` changed the picture at most 4 times a second, 250 ms apart.
    look = sorted(b - a for a, b in zip(looks, looks[1:]))
    look_ms = 1000 * look[len(look) // 2] if look else 0.0
    least, apart = (15, 0.05) if look_ms <= 6 else (8, 0.125)
    check(len(new) > 2 and rate >= least and steps[len(steps) // 2] < apart,
          f"... a new picture about as often as the pattern's 30 frames a second, at most {capture.PREVIEW_RATE} (4 until "
          "0.6.1, each 0.4 s late): at least 15 a second, half of them under 50 ms apart; where this computer wakes a "
          "3-ms look after more than 6 ms (a Mac runner), at least 8, half under 125 ms (twice 0.6.1's 4 a second)",
          (f"{len(new)} pictures in {new[-1] - new[0]:.1f} s, {rate:.1f} a second, steps median "
           f"{1000 * steps[len(steps) // 2]:.0f} ms" if len(new) > 2 else f"{len(new)} pictures")
          + f"; looks {look_ms:.1f} ms apart, so at least {least}")
    check(abs(v.get("frames", 0) - 90) <= 3 and v.get("gaps") == 0 and abs(rec["seconds"] - 3.0) < 0.2,
          "and the file's frames as without it: 90 or so in 3 s, none lost", f"{v.get('frames')} frames, {rec['seconds']} s")


def test_a_microphone_gone():
    print("\na microphone that is not there now")
    keep = capture._sources_listed
    capture._sources_listed = lambda fmt: [("in.shure", "Shure MVX2U", True)] if fmt == "pulse" else []
    plan = capture.Plan(None, Source("audio", "pulse", "in.gone", "A USB microphone", False, False, None), save=str(TMP / "gone"))
    try:
        capture.record(plan)
        check(False, "a PulseAudio source no longer listed: refused")
    except SystemExit as e:
        check("is not there now" in str(e) and "A USB microphone" in str(e) and not plan.part.exists()
              and not capture._made_path(plan.part).exists(),
              "a PulseAudio source no longer listed is refused before ffmpeg starts (PulseAudio would record another one "
              "under its name), and nothing is written", str(e)[:90])
    finally:
        capture._sources_listed = keep
    check(capture._gone(capture.TEST_AUDIO) is None and capture._gone(None) is None, "the test tone is never asked after")


def test_the_command():
    print("\nthe command")
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    p = run([sys.executable, "-m", "mcdonald.cli", "capture", "--list", "--json"], env=env, encoding="utf-8")
    try:
        e = json.loads(p.stdout)
    except ValueError:
        e = {}
    check(p.returncode == 0 and e.get("command") == "capture" and isinstance(e.get("results", {}).get("sources"), list),
          "--list --json: the sources as fields", p.stderr[-200:])
    out = TMP / "cli.mkv"
    p = run([sys.executable, "-m", "mcdonald.cli", "capture", "--video", "test", "--audio", "test", "--seconds", "2",
             "--save", str(out), "--json"], env=env, encoding="utf-8")
    try:
        e = json.loads(p.stdout)
    except ValueError:
        e = {}
    r = e.get("results", {})
    check(p.returncode == 0 and e.get("files") == [str(out), str(capture.record_path(out))] and r.get("video", {}).get("frames")
          and r.get("said"), "--json: the files and the record as fields, with what was said",
          f"exit {p.returncode}; {p.stderr[-200:]}")
    p = run([sys.executable, "-m", "mcdonald.cli", "capture", "--audio", "test", "--seconds", "1", "--save", str(out)],
            env=env, encoding="utf-8")
    check(p.returncode == 2 and "already there" in p.stderr, "a file that is there is not written over", p.stderr[-120:])
    p = run([sys.executable, "-m", "mcdonald.cli", "capture", "--video", "test", "--save", str(TMP / "x.flac")],
            env=env, encoding="utf-8")
    check(p.returncode == 2 and ".mkv" in p.stderr, "a picture into .flac: refused as a usage error", p.stderr[-120:])
    p = run([sys.executable, "-m", "mcdonald.cli", "capture", "--finish", str(TMP / "none.part.mkv")], env=env,
            encoding="utf-8")
    check(p.returncode == 2 and "is not there" in p.stderr, "--finish on a file that is not there", p.stderr[-120:])
    from mcdonald import cli
    check("capture" in cli.COMMANDS and len("capture") <= max(len(c) for c in cli.COMMANDS if c != "capture"),
          "a command, its name no wider than the window's oval")


# ---------------------------------------------------------------- the second pass, on part files made here
EPOCH = 1764700000.0


def part(name, video=True, audio="sine=frequency=440:sample_rate=48000", vshift=EPOCH, ashift=EPOCH + 0.25,
         seconds=3, vfilter=None, rate=30):
    """A part file as `record` leaves one: Matroska, the devices' times kept (here an epoch's, as on this computer's
    clock), FLAC sound."""
    p = TMP / f"{name}.part.mkv"
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-copyts"]
    k, maps = 0, []
    if video:
        cmd += ["-itsoffset", f"{vshift:.6f}", "-t", str(seconds), "-f", "lavfi", "-i", f"testsrc2=size=320x240:rate={rate}"]
        maps += ["-map", f"{k}:v:0", "-c:v", "libx264" if capture._ffmpeg_has("libx264", "encoders") else "ffv1"]
        if vfilter:
            maps += ["-vf", vfilter]
        maps += list(capture.every_frame())
        k += 1
    if audio:
        cmd += ["-itsoffset", f"{ashift:.6f}", "-t", str(seconds), "-f", "lavfi", "-i", audio]
        maps += ["-map", f"{k}:a:0", "-c:a", "flac"]
    r = run(cmd + maps + ["-f", "matroska", str(p)])
    assert r.returncode == 0, r.stderr.decode()[-300:]
    return p


def test_finishing_a_part_file():
    print("\nthe second pass: a recording cut off, finished afterwards")
    p = part("cut", audio="sine=frequency=440:sample_rate=48000,aformat=channel_layouts=stereo,pan=stereo|c0=c0|c1=0*c0")
    left = samples(p)[:, 0].copy()
    rec = capture.finish(p)
    f = TMP / "cut.mkv"
    info = capture.probe(f)
    starts = {s["codec_type"]: float(s["start_time"]) for s in info["streams"]}
    check(f.exists() and not p.exists() and starts["video"] == 0.0 and abs(starts["audio"] - 0.25) < 0.002,
          "times from zero, the sound's quarter second after the picture kept", str(starts))
    check(rec["audio"]["starts_after_picture_s"] == 0.25, "the gap in the record", str(rec["audio"]["starts_after_picture_s"]))
    kept = samples(f)
    check(kept.shape[1] == 1 and np.array_equal(kept[:, 0], left), "a silent second channel left out, the first kept to the bit",
          rec["audio"]["channels_said"])
    check(rec["started_utc"].startswith("2025-12-02T18:26:40") and rec["stopped"].startswith("not known"),
          "the start from the devices' own times; how it stopped not known", rec["started_utc"])
    check(rec["video"]["kept"] is None and rec["video"]["frames"] == 90, "the picture copied, every frame",
          str(rec["video"]["frames"]))

    p = part("twin", video=False, audio="sine=frequency=1000:sample_rate=44100,aformat=channel_layouts=stereo")
    one = samples(p)[:, 1].copy()
    rec = capture.finish(p)
    f = TMP / "twin.flac"
    kept = samples(f)
    check(kept.shape[1] == 1 and np.array_equal(kept[:, 0], one) and rec["audio"]["sample_rate"] == 44100,
          "two equal channels kept as one, to the bit, at the rate recorded", rec["audio"]["channels_said"])

    p = part("pair", video=False, audio="sine=frequency=500:sample_rate=48000[a];sine=frequency=700:sample_rate=48000[b];"
                                        "[a][b]join=inputs=2:channel_layout=stereo[out0]")
    before = samples(p).copy()
    rec = capture.finish(p)
    check(np.array_equal(samples(TMP / "pair.flac"), before) and rec["audio"]["channels_kept"] == 2
          and rec["audio"]["channels_said"] is None, "two different channels both kept, to the bit")


def test_what_is_said_of_a_poor_recording():
    print("\nwhat is said of a poor recording")
    rec = capture.finish(part("loud", video=False, audio="sine=frequency=300:sample_rate=48000,volume=12"))
    check(rec["audio"]["full_scale_samples"] > 1000 and any("clipped" in w for w in rec["warnings"]),
          "a clipped sound: its samples at full scale counted, and said", str(rec["warnings"][:1]))
    rec = capture.finish(part("hush", video=False, audio="anullsrc=r=48000:cl=mono", seconds=6))
    check(any("silence throughout" in w for w in rec["warnings"]), "a silent one: said to be silence throughout",
          str(rec["warnings"]))
    rec = capture.finish(part("lost", audio=None, vfilter="select=not(between(n\\,40\\,45))"))
    v = rec["video"]
    check(v["gaps"] == 1 and 230 < v["longest_gap_ms"] < 240 and v["frames"] == 84 and len(v["rates"]) == 1
          and any("lost" in w for w in rec["warnings"]),
          "six frames lost: one step of 233 ms, said", f"{v['gaps']} gaps, longest {v['longest_gap_ms']} ms")
    # the retake of 2026-12-03: a camera at a quarter of its rate while its exposure settled, then at half of it
    rec = capture.finish(part("settles", audio=None, seconds=6,
                              vfilter="select=if(lt(n\\,75)\\,not(mod(n\\,4))\\,not(mod(n\\,2)))"))
    v = rec["video"]
    r = v["rates"]
    check(v["gaps"] == 0 and len(r) == 2 and abs(r[0][2] - 7.5) < 0.1 and abs(r[1][2] - 15) < 0.1
          and abs(r[1][0] - 2.5) < 0.2 and not any("the computer lost" in w for w in rec["warnings"])
          and any("changed its rate" in w and "until 2.5 s" in w for w in rec["warnings"]),
          "a camera that went from 7.5 to 15 frames a second: two stretches, said, and no frame called lost",
          f"{v['gaps']} gaps, rates {r}")
    rec = capture.finish(part("clocks", vshift=EPOCH, ashift=123.0))
    info = capture.probe(TMP / "clocks.mkv")
    starts = {s["codec_type"]: float(s["start_time"]) for s in info["streams"]}
    check(starts["video"] == 0.0 and abs(starts["audio"]) < 0.002 and rec["audio"]["clocks_apart"]
          and any("different clocks" in w for w in rec["warnings"]),
          "two clocks far apart: both starts at zero, and said", str(starts))
    check(rec["started_utc"] is None, "and no start time claimed: neither clock was this computer's when asked",
          str(rec["started_utc"]))
    # the first recording with a real camera (2026-12-03): the picture on the kernel's time since boot, the sound on
    # this computer's clock; ffprobe gave the picture's start for both, and the final file kept none of the sound
    p = part("boot", vshift=1099170.0, ashift=EPOCH, seconds=6)
    rec = capture.finish(p, seconds=5)
    kept = samples(TMP / "boot.mkv")
    check(len(kept) >= 0.98 * 5 * 48000 and rec["audio"]["clocks_apart"] and rec["audio"]["seconds"] >= 4.9
          and abs(rec["audio"]["starts_after_picture_s"]) < 0.002,
          "the picture on time since boot and the sound on the clock: all the sound kept, the starts lined up, said",
          f"{len(kept)} samples, {rec['audio']['seconds']} s")
    p = part("uptime", vshift=1099170.0, ashift=1099170.25)
    rec = capture.finish(p, made=dict(asked=EPOCH + 0.5, asked_monotonic=1099169.5))
    check(rec["started_utc"] == "2025-12-02T18:26:41.000Z" and "time since it started" in rec["started_from"]
          and rec["audio"]["starts_after_picture_s"] == 0.25 and not rec["audio"]["clocks_apart"],
          "both on time since boot: one clock, the gap kept, and the start in UTC from the clock's reading when it began",
          f"{rec['started_utc']}; {rec['started_from']}")
    rec = capture.finish(part("dim", audio=None, rate=7.5, seconds=4))
    check(any("gave 7.5 frames a second" in w and "dim light" in w for w in rec["warnings"]),
          "a camera that slowed to 7.5 frames a second: said, with the likely cause", str(rec["warnings"])[:120])
    rec = capture.finish(part("dim30", audio=None, rate=7.5, seconds=4), made=dict(rate_asked="30"))
    check(any("where 30 were asked for" in w for w in rec["warnings"]), "and against a rate that was asked for")
    try:
        capture.finish(TMP / "clocks.part.mkv")
        check(False, "a part file finished twice")
    except SystemExit as e:
        check("is not there" in str(e), "a part file already finished is not there to finish again", str(e)[:80])


def main():
    if shutil.which("ffmpeg") is None:
        print("ffmpeg is not on this computer: nothing to test")
        return 1
    try:
        for name, fn in list(globals().items()):
            if name.startswith("test_") and callable(fn):
                fn()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(FAIL)} failed" if FAIL else "\nall passed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):           # a pipe or a log file on Windows is cp1252, and the checks' words
        _s.reconfigure(encoding="utf-8", errors="replace")   # hold ⚠ and ✓ (the Windows CI runner, 2026-12-04)
    raise SystemExit(main())
