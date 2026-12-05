"""A redaction that changes nothing but its boxes (redact.py).

    python3 tests/test_redact.py

Jacob, 2026-12-02: show AARO and PURSUE the smallest change a redaction needs, against the released videos, whose
sound and frames bear the marks of a presentation's video export (the `mcdonald audio` paper). What this holds
`mcdonald redact` to, each claim checked here by decoding the files again and not by the module's own check:

- outside the boxes every pixel of every frame decodes to the original's value, in every plane; inside them every
  pixel is black (16 and 128 in limited-range YUV, 0 in grey), the box grown outward to the chroma grid;
- every frame keeps its time: the same number of frames at the same presentation times, however unevenly spaced (a
  missing frame; frames 19 and 20 ticks of 1/600 s apart, as PowerPoint for Mac writes them), with the boxes drawn by
  ffmpeg's drawbox, also when its filters are read from a file (a track's many boxes);
- with no box, the picture's coded frames are the original's, byte for byte;
- the sound's coded frames are the original's, byte for byte; `--mute` replaces only the coded frames that carry the
  span, at their own sizes, and the samples change only from one AAC frame before it to one after;
- a silent AAC frame of any size from 7 bytes up decodes to exact zeros (1, 2 and 6 channels), and so does the
  smallest the format has (6 bytes for two channels: how an encoder codes silence), so coded silence can be replaced;
- `--tone` does the same with a steady tone in place of silence (Jacob, 2026-12-04; SWGDE 18-M-001 section 9): the
  span decodes to one sine and nothing of the sound that was there, at the coder's line nearest 1000 Hz, in frames of
  the original's sizes; the check measures the span itself, and holds a copy to what its record says (silence where a
  tone is recorded is no success, nor a tone where silence is);
- `all` in place of a span takes the whole sound, with no box too; in a span longer than 3 s the tone is a quarter of
  its size between the span's first and last half second;
- a run of the tone's frames decodes to a sine of constant size at every sampling rate AAC has a table for (1, 2 and
  6 channels, the bass channel silent), each frame exactly the size asked;
- PCM sound takes the tone and silence over its samples, and no sample outside the span changes; PCM is compared by
  its stored bytes and its samples, not by its packets, which a copy can cut elsewhere;
- sound stored otherwise (AC-3) is refused, and `sound_refusal` says so beforehand, for the window;
- the check finds a span among the decoded samples by the decoded frames' own times (a sound that starts late; one
  delayed by a long first packet), pairs a record's stream with the copy's (sound stored first), and compares coded
  frames at their times in seconds; a frame of coded silence inside a tone is silent and counted, and sound that is
  mostly such is refused for the tone;
- what else the file carries is said (a place in its tags, a subtitle stream), kept unless `--drop` names it, and a
  thumbnail picture is always left out;
- `--drop place`, `tag:NAME`, `tags` and `chapters` leave out the place, one tag, every tag of the content and the
  chapters, and nothing else: the check still finds only the boxes changed, and says which tags were left out; a word
  it does not know is refused (Jacob, 2026-12-03, for the window's ticks);
- the record and the note (`_redaction_note.txt`) can go out with the copy: files by name only, what was left out and
  what is kept named without its values, the person's own words on what was redacted, and each file's SHA-256;
- the MP4 writer changes nothing on its own (three of the field set's files, 2026-12-04): a picture that starts off a
  whole millisecond (B-frames with no edit list, as Twitter's files) keeps every frame's time, on a movie clock that
  holds every stream's start exactly (a sound that starts late too, on ffmpeg 9); a creation time of exactly
  1970-01-01T00:00:00 is carried, though ffmpeg writes it as none; and a QuickTime file's keys (com.apple.quicktime.*,
  keywords) are carried as keys, an ordinary MP4's tags left as they are; a WMV's copy goes into Matroska, whose times a
  check can read (ASF keeps none for an H.264 frame), its tags the same though Matroska names them in capitals; a
  picture of odd height in 4:2:0 is copied in FFV1, in QuickTime when the original is an MP4 (Matroska's 1-ms clock
  would move its frames);
- `--viewing-copy` writes a smaller H.264 copy (High profile, 4:2:0) of the redacted copy, every frame at its time,
  labelled as a viewing copy; without it, a viewing copy left from an earlier redaction is removed;
- `--check` says when a copy is not frame for frame (another rate), when pixels changed outside the boxes (a lossy
  copy), when the pixels' shape changed (the aspect ratio), and when the sound was resampled;
- stopped on the way (the window's Cancel), it leaves nothing: no part file, and a copy made before is kept as it was;
  its check stops too, and counts the frames it has compared;
- it refuses what it cannot do faithfully: uneven frame times in a grey picture, which drawbox cannot fill and the
  pipe stamps again at the frame rate (here a missing frame); a second picture stream.

Portable: needs ffmpeg with libx264 and the AAC encoder, and no video data.
"""
import csv
import json
from fractions import Fraction
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

FAIL = []


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  [{detail}]" if detail else ""))
    if not cond:
        FAIL.append(label)


def ff(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)], check=True)


def frames(path, pix_fmt, W, H):
    """Every decoded frame as one flat array, in `pix_fmt`."""
    out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0", "-fps_mode",
                          "passthrough", "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"], capture_output=True).stdout
    n = W * H + (2 * ((W + 1) // 2) * ((H + 1) // 2) if pix_fmt == "yuv420p" else 0)
    return np.frombuffer(out, np.uint8).reshape(-1, n)


def times(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return [ln.strip().rstrip(",") for ln in out.split()]


def samples(path, ch=2):
    out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-f", "f32le",
                          "-c:a", "pcm_f32le", "-"], capture_output=True).stdout
    return np.frombuffer(out, "<f4").reshape(-1, ch)


def without(x, hz, rate):
    """The largest sample left of `x` (one row a moment) once a sine at `hz` is taken out: x[n+1] - 2 cos(w) x[n] +
    x[n-1] is zero for a sine at w of any size and start, and passes anything else."""
    x = np.asarray(x, float)
    return float(np.abs(x[2:] - 2 * np.cos(2 * np.pi * hz / rate) * x[1:-1] + x[:-2]).max())


def packet_sizes(path, sel="a:0"):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", sel, "-show_entries", "packet=size",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return [int(x.strip(",")) for x in out.split()]


def yuv_mask(W, H, rects):
    """Per frame, True where the (chroma-aligned) rects cover, laid out as a yuv420p frame is."""
    y = np.zeros((H, W), bool)
    c = np.zeros(((H + 1) // 2, (W + 1) // 2), bool)
    for x0, y0, x1, y1 in rects:
        y[y0:y1, x0:x1] = True
        c[y0 // 2:(y1 + 1) // 2, x0 // 2:(x1 + 1) // 2] = True
    return np.concatenate([y.ravel(), c.ravel(), c.ravel()]), y.ravel().size


def main():
    if shutil.which("ffmpeg") is None:
        print("SKIP: ffmpeg is not installed")
        return 0
    from test_cli import TMP, mcdonald, as_json
    from mcdonald import redact as R
    with tempfile.TemporaryDirectory(prefix="mcdonald-redact-test-") as td:
        td = Path(td)
        TMP[:] = [str(td)]
        W, H, N = 320, 240, 90
        src = td / "clip.mp4"
        (td / "sub.srt").write_text("1\n00:00:00,500 --> 00:00:02,000\na caption\n")
        ff("-f", "lavfi", "-i", f"testsrc2=size={W}x{H}:rate=30000/1001:duration=3.003", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=3", "-i", td / "sub.srt", "-map", "0", "-map", "1", "-map", "2",
           "-ac", "2", "-c:v", "libx264", "-bf", "2", "-g", "15", "-c:a", "aac", "-b:a", "128k", "-c:s", "mov_text",
           "-metadata", "location=+40.7128-074.0060/", src)
        track = td / "track.csv"
        with open(track, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["frame", "x", "y"])
            for n in range(20, 61, 5):                    # every fifth frame: the box is drawn between them
                w.writerow([n, 100 + 2 * n, 150 - n])

        print("\nboxes: static, for a span of frames, and along a track")
        rc, out, err = mcdonald("redact", src, "--box", "11,9,61,31", "--box", "200,180,40,40,10-30",
                                "--track", f"{track}:20x20", "--out", td / "out", "--json")
        env = as_json(out)
        check(rc == 0 and env is not None, "the command ran and printed its JSON", f"exit {rc}: {err[-300:]}")
        if env is None:
            return 1
        res = env["results"]
        red = Path(res["output"])
        check("✓ Redaction successful. Pixels inside the boxes are black, pixels outside are original." in err,
              "it says the window's sentence first: the redaction successful", err[-300:])
        rec = json.loads(next(Path(td / "out").glob("*_redaction.json")).read_text())
        check(red.exists() and red.suffix == ".mp4", "the redacted copy is written beside its record", red.name)
        check(rec.get("drawn_by") == "drawbox", "8-bit YUV: the boxes drawn by ffmpeg's drawbox, in one pass",
              str(rec.get("drawn_by")))
        a, b = frames(src, "yuv420p", W, H), frames(red, "yuv420p", W, H)
        check(len(a) == len(b) == N, "the same number of frames", f"{len(a)} -> {len(b)}")
        check(times(src) == times(red), "every frame at its own presentation time (ffprobe, decoded)")
        part = {b["box"]: b["frames"] for b in res.get("boxes_partial", [])}
        check(part == {"200,180,40,40": [10, 30], "following track.csv": [20, 60]},
              "the boxes that cover only some frames are named, with their frames", f"{part}")
        rc2, out2, _ = mcdonald("redact", "--check", src, red, "--record", next(Path(td / "out").glob("*_redaction.json")))
        check("Box following track.csv: covers only frames 20-60" in out2 and "a track must reach every frame" in out2,
              "... and said to a person, with what a track must cover",
              next((l.strip() for l in out2.splitlines() if "following track.csv" in l), "")[:140])
        boxes = [R.Box.parse("11,9,61,31"), R.Box.parse("200,180,40,40,10-30"), R.TrackBox.parse(f"{track}:20x20")]
        outside_same, inside_black, aligned_ok = True, True, True
        for n in range(1, N + 1):
            rects = R.rects_at(boxes, n, W, H, 1, 1)
            m, ny = yuv_mask(W, H, rects)
            outside_same &= bool(np.array_equal(a[n - 1][~m], b[n - 1][~m]))
            yin = b[n - 1][:ny][m[:ny]]
            cin = b[n - 1][ny:][m[ny:]]
            inside_black &= bool((yin == 16).all() and (cin == 128).all())
            aligned_ok &= all(r[0] % 2 == 0 and r[1] % 2 == 0 and r[2] % 2 == 0 and r[3] % 2 == 0 for r in rects)
        check(outside_same, "outside the boxes every pixel of every frame is the original's (Y, U and V)")
        check(inside_black, "inside the boxes every pixel is black: Y 16, U and V 128 (limited range)")
        check(aligned_ok, "every box grown outward to the 2-px chroma grid (11,9,61,31 -> 10,8 to 72,40)",
              str(R.aligned((11, 9, 72, 40), W, H, 1, 1)))
        m31, _ = yuv_mask(W, H, R.rects_at(boxes, 31, W, H, 1, 1))
        m30, _ = yuv_mask(W, H, R.rects_at(boxes, 30, W, H, 1, 1))
        check(m30.sum() > m31.sum(), "a box for frames 10-30 is drawn on frame 30 and not on 31")
        tb = R.TrackBox.parse(f"{track}:20x20")
        check(tb.at(22) == (134, 118, 154, 138) and tb.at(19) is None and tb.at(61) is None,
              "the track's box is centred on a position drawn between the tracked frames, and only within them",
              str(tb.at(22)))
        old_inline = R.FILTER_INLINE
        R.FILTER_INLINE = 100                           # as a long track's filters would be: passed in a file
        try:
            via_file = R.redact(src, boxes, td / "via_file" / "clip_redacted.mp4")
        finally:
            R.FILTER_INLINE = old_inline
        c = frames(via_file["output"], "yuv420p", W, H)
        check(np.array_equal(b, c) and not list((td / "via_file").glob("*.txt")),
              "the same filters read from a file draw the same frames, and the file is removed after",
              f"{len(R.box_runs(boxes, N, W, H, 1, 1))} drawbox filters")
        check(packet_sizes(src) == packet_sizes(red) and R.packet_hashes(src, 1) == R.packet_hashes(red, 1),
              "the sound's coded frames are the original's, byte for byte")
        s = res["sound"][0]
        check(s["coded_frames_identical"] and s["samples_changed"] == 0, "the check says so too")
        check(res["every_frame_at_its_time"] and res["picture"]["pixels_changed_outside_boxes"] == 0
              and res["picture"]["share_black_inside_boxes"] == 1.0, "the check agrees on the frames and the pixels")
        check(any("location" in c for c in rec["carried"]), "a place in the tags is said", "; ".join(rec["carried"]))
        check(any(o["kind"] == "subtitle" and o["state"] == "kept as it was" for o in res["other_streams"]),
              "the subtitle stream is kept, packet for packet")

        print("\nmuting a span of the sound in place")
        rc, out, err = mcdonald("redact", src, "--box", "0,0,8,8", "--mute", "1.0-1.5", "--out", td / "mute", "--json")
        env = as_json(out)
        check(rc == 0 and env is not None, "the command ran", f"exit {rc}: {err[-300:]}")
        red2 = Path(env["results"]["output"])
        check("✓ Redaction successful." in err, "a mute in place still counts as successful: only its span's frames replaced",
              err[-300:])
        m = json.loads(next(Path(td / "mute").glob("*_redaction.json")).read_text())["mutes"][0]
        x, y = samples(src), samples(red2)
        rate = 48000
        s0, s1 = round(m["silent_s"][0] * rate), round(m["silent_s"][1] * rate)
        c0, c1 = round(m["changed_s"][0] * rate), round(m["changed_s"][1] * rate)
        check(len(x) == len(y), "the same number of samples", f"{len(x)} -> {len(y)}")
        check(s0 <= 1.0 * rate and s1 >= 1.5 * rate, "the silent span covers 1.0-1.5 s", f"{m['silent_s']}")
        check(not y[s0:s1].any(), "the silent span decodes to exact zeros", f"{s1 - s0} samples")
        d = np.abs(x - y).max(1)
        check(not d[:c0].any(), "before the span the record gives, every sample is the original's", f"from {c0 / rate:.4f} s")
        big = np.nonzero(d > 1e-3)[0]                     # -60 dB: the edit, not the decoder's noise
        check(len(big) and big.min() >= c0 and big.max() < c1, "every change above -60 dB lies inside that span",
              f"{big.min() / rate:.4f}-{(big.max() + 1) / rate:.4f} s, record {m['changed_s']}")
        check(c1 - c0 <= (1.5 - 1.0) * rate + 4 * R.AAC_FRAME, "and that span is the mute plus at most two AAC frames either side",
              f"{(c1 - c0 - 0.5 * rate) / R.AAC_FRAME:.2f} frames")
        s = env["results"]["sound"][0]
        check(s.get("largest_change_outside_mutes", 1) < 1e-3 and d[c1:].max() < 1e-3,
              "after it, only the decoder's substituted noise differs (here AAC noise substitution), below -60 dB",
              f"{d[c1:].max():.1e}")
        check(packet_sizes(src) == packet_sizes(red2), "every coded sound frame keeps its size")
        hs, hm = R.packet_hashes(src, 1), R.packet_hashes(red2, 1)
        check(sum(p != q for p, q in zip(hs, hm)) == m["frames_replaced"], "only the frames the record names are replaced",
              f"{m['frames_replaced']}")

        rec_path = next(Path(td / "mute").glob("*_redaction.json"))
        check(s.get("coded_frames_replaced_outside_mutes") == 0, "no replaced frame lies away from the muted span",
              f"{s.get('coded_frames_replaced_outside_mutes')}")
        # the nearest plain-ffmpeg mute encodes the whole sound again: the check must not call that decoder noise
        again = td / "muted_again.mp4"
        ff("-i", red2, "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-af", "volume=0:enable='between(t,1,1.5)'",
           "-c:a", "aac", "-b:a", "128k", again)
        rc, out, _ = mcdonald("redact", "--check", src, again, "--record", rec_path, "--json")
        r = as_json(out)["results"]["sound"][0]
        rc, said_out, _ = mcdonald("redact", "--check", src, again, "--record", rec_path)
        check(r.get("coded_frames_replaced_outside_mutes", 0) > 0 and "encoded again, not muted in place" in said_out
              and "decoder's own noise" not in said_out,
              "a sound encoded again with the span silenced is said to be encoded again, not decoder noise",
              f"{r.get('coded_frames_replaced_outside_mutes')} frames away from the span")
        check(said_out.startswith("⚠ The copy differs"), "and the check of that copy, given the record, says first that it "
              "differs in more than the boxes", said_out[:120])
        rc, said_out, _ = mcdonald("redact", "--check", src, again)
        check("Redaction successful" not in said_out and "⚠" not in said_out,
              "without the record (no boxes known) the check gives no verdict line, only what it found", said_out[:120])

        rc, out, err = mcdonald("redact", src, "--mute", "1.0-1.5", "--out", td / "mute_only", "--json")
        env = as_json(out)
        red3 = Path(env["results"]["output"]) if env else None
        check(rc == 0 and red3 and R.packet_hashes(src, 0) == R.packet_hashes(red3, 0)
              and env["results"]["every_frame_at_its_time"],
              "with no box, the picture's coded frames are the original's, byte for byte, each at its time",
              f"exit {rc}: {err[-200:]}" if rc else "")
        check("✓ Redaction successful. Every pixel is original." in err,
              "and with no box it says every pixel is original, not that boxes are black", err[-300:])

        print("\nsilent AAC frames")
        ok = True
        for ch in (1, 2, 6):
            frames_ = [R.aac_silence(ch, n) for n in (7, 8, 9, 22, 23, 126, 127, 128, 134, 135, 300, 600)]
            ok &= all(f is None or len(f) == n for f, n in zip(frames_, (7, 8, 9, 22, 23, 126, 127, 128, 134, 135, 300, 600)))
            raw = b"".join(_adts(f, ch) for f in frames_ if f)
            p = subprocess.run(["ffmpeg", "-v", "error", "-f", "aac", "-i", "-", "-f", "f32le", "-c:a", "pcm_f32le", "-"],
                               input=raw, capture_output=True)
            z = np.frombuffer(p.stdout, "<f4")
            ok &= (not p.stderr) and len(z) == len([f for f in frames_ if f]) * 1024 * ch and not z.any()
        check(ok, "each is exactly its size and decodes to zeros, with no decoder error (1, 2, 6 channels)")
        small = {1: 4, 2: 6, 6: 19}                       # the smallest the format has: a pair shares one window
        ok = all(R.aac_silence(ch, n - 1) is None and len(R.aac_silence(ch, n) or b"") == n for ch, n in small.items())
        for ch, n in small.items():
            p = subprocess.run(["ffmpeg", "-v", "error", "-f", "aac", "-i", "-", "-f", "f32le", "-c:a", "pcm_f32le", "-"],
                               input=b"".join(_adts(R.aac_silence(ch, n + k % 2), ch) for k in range(8)), capture_output=True)
            z = np.frombuffer(p.stdout, "<f4")
            ok &= (not p.stderr) and len(z) == 8 * 1024 * ch and not z.any()
        check(ok, "the smallest silent frames (4 bytes for one channel, 6 for two, as an encoder codes silence, 19 for "
              "six) decode to zeros too, and a smaller frame is refused, not mangled",
              str({ch: len(R.aac_silence(ch, n) or b"") for ch, n in small.items()}))

        print("\na tone over a span of the sound, in place (SWGDE 18-M-001, section 9)")
        rc, out, err = mcdonald("redact", src, "--box", "0,0,8,8", "--tone", "1.0-1.5", "--out", td / "tone", "--json")
        env = as_json(out)
        check(rc == 0 and env is not None, "the command ran", f"exit {rc}: {err[-300:]}")
        red_t = Path(env["results"]["output"])
        trec_path = next(Path(td / "tone").glob("*_redaction.json"))
        m = json.loads(trec_path.read_text())["mutes"][0]
        line, hz = R.tone_line(rate)
        check(m.get("how") == "tone" and (line, round(hz, 2)) == (43, 1007.81) and m.get("tone_hz") == hz
              and m.get("tone_db") == -19.6 and m.get("tone_quiet_db") is None,
              "the record says a tone, its frequency (the coder's line 43 at 48 kHz: 1007.8 Hz) and its size, -19.6 dB",
              f"{m.get('how')}, {m.get('tone_hz')} Hz, {m.get('tone_db')} dB")
        y = samples(red_t)
        s0, s1 = round(m["tone_s"][0] * rate), round(m["tone_s"][1] * rate)
        c0, c1 = round(m["changed_s"][0] * rate), round(m["changed_s"][1] * rate)
        seg = y[s0:s1]
        check(len(x) == len(y) and s0 <= 1.0 * rate and s1 >= 1.5 * rate,
              "no sample is added or lost, and the span that holds the tone alone covers 1.0-1.5 s", f"{m['tone_s']}")
        left, was = without(seg, hz, rate), without(x[s0:s1], hz, rate)
        size = float(np.sqrt(2 * (seg.astype(float) ** 2).mean()))
        fit, fit_was = R.tone_left(seg, hz, rate, 1024, -s0), R.tone_left(x[s0:s1], hz, rate, 1024, -s0)
        check(left < 1e-5 and was > 1e-3 and abs(size / R.TONE_LEVEL - 1) < 0.01 and np.array_equal(seg[:, 0], seg[:, 1]),
              "the span decodes to one sine of that frequency and size in both channels and nothing else: with a sine of "
              "that frequency cancelled sample by sample, under -100 dB is left (of the 440 Hz sound that was there, -55 dB)",
              f"left {left:.1e} (the original's span: {was:.1e}), size {size:.4f} for {R.TONE_LEVEL:.4f}")
        check(fit < 1e-6 and 0.08 < fit_was < 0.1,
              "the check's own measure (`tone_left`: the tone fitted to each coded frame's samples and taken out) leaves "
              "under -120 dB of the tone, and the 440 Hz sound, 0.088 of full scale, that was there whole",
              f"{fit:.1e}, {fit_was:.3f}")
        d = np.abs(x - y).max(1)
        check(not d[:c0].any() and d[c1:].max() < 1e-3,
              "outside the span the record gives the sound is the original's (after it, the decoder's substituted noise)",
              f"{d[c1:].max():.1e}")
        check(packet_sizes(src) == packet_sizes(red_t)
              and sum(p != q for p, q in zip(hs, R.packet_hashes(red_t, 1))) == m["frames_replaced"],
              "every coded sound frame keeps its size, and only the frames the record names are replaced",
              f"{m['frames_replaced']}")
        st = env["results"]["sound"][0]
        sp = (st.get("spans") or [{}])[0]
        check("✓ Redaction successful." in err and sp.get("how") == "tone" and sp.get("ok") and sp.get("left", 1) < 1e-5
              and "putting a tone over the muted span" in err and "it holds only the tone (1,008 Hz)" in err,
              "the check measures the span itself: it holds only the tone, and the redaction is successful",
              next((ln.strip()[-110:] for ln in err.splitlines() if "Sound (stream" in ln), err[-200:]))
        note = next(Path(td / "tone").glob("*_redaction_note.txt")).read_text()
        check("Sound covered by a tone of 1,008 Hz at -20 dB relative to full scale: " in note
              and "coded frames replaced in place" in note, "the note says a tone covers the sound, and where",
              next((ln for ln in note.splitlines() if ln.startswith("Sound")), ""))
        f1 = R.check(src, red2, json.loads(trec_path.read_text())).fields      # silence, where the record says a tone
        f2 = R.check(src, red_t, json.loads(rec_path.read_text())).fields      # a tone, where the record says silence
        check(not R.concluded(f1)[0] and any("does not hold the tone alone" in ln for ln in R.said(f1)),
              "a copy whose span is silent where its record says a tone is no success, and the check says what it holds")
        check(not R.concluded(f2)[0] and any("is not silent: its peak is -20 dB" in ln for ln in R.said(f2)),
              "nor is a copy with a tone where its record says silence")

        print("\nthe whole sound: --tone all and --mute all, with no box")
        src5 = td / "five.mp4"                            # 5 s of sound: longer than the 3 s past which the tone is quieter
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=5", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=5", "-map", "0", "-map", "1", "-ac", "2", "-c:v", "libx264",
           "-c:a", "aac", "-b:a", "128k", src5)
        x5, h5 = samples(src5), R.packet_hashes(src5, 1)
        rc, out, err = mcdonald("redact", src5, "--tone", "all", "--out", td / "tone_all", "--json")
        env = as_json(out)
        red_a = Path(env["results"]["output"]) if env else None
        m = json.loads(next(Path(td / "tone_all").glob("*_redaction.json")).read_text())["mutes"][0] if env else {}
        check(rc == 0 and red_a is not None and R.packet_hashes(src5, 0) == R.packet_hashes(red_a, 0)
              and "✓ Redaction successful. Every pixel is original." in err,
              "--tone all with no box: the picture's coded frames are the original's, and it says every pixel is",
              f"exit {rc}: {err[-200:]}" if rc else "")
        y = samples(red_a)
        check(len(y) == len(x5) and m.get("tone_s", [1])[0] == 0 and m["tone_s"][1] >= 5.0
              and packet_sizes(src5) == packet_sizes(red_a) and len(h5) - 1 <= m["frames_replaced"] <= len(h5),
              "the tone runs from the sound's start to its end, in frames of the original's sizes",
              f"{m.get('tone_s')}, {m.get('frames_replaced')} of {len(h5)} frames")
        peak = lambda a, b: float(np.abs(y[round(a * rate):round(b * rate)]).max())     # noqa: E731
        check(m.get("tone_quiet_db") == -31.6 and abs(peak(0.05, 0.45) / R.TONE_LEVEL - 1) < 0.01
              and abs(peak(1.0, 4.0) / R.TONE_LEVEL - 0.25) < 0.01 and abs(peak(4.6, 4.95) / R.TONE_LEVEL - 1) < 0.01,
              "longer than 3 s, it is a quarter of its size (-12 dB) between its first and last half second, as the "
              "guideline suggests for a long span", f"{peak(0.05, 0.45):.4f}, {peak(1.0, 4.0):.4f}, {peak(4.6, 4.95):.4f}")
        whole = max(R.tone_left(y[:len(x5)], hz, rate, 1024, off) for off in (0,))
        sp = (env["results"]["sound"][0].get("spans") or [{}])[0]
        check(whole < 1e-6 and sp.get("ok") and sp.get("left", 1) < 1e-6 and "From 0.000 to" in err
              and "it holds only the tone" in err,
              "all of it is the tone alone, at its two sizes and falling and rising between them a step a frame: frame "
              "by frame, under -120 dB is left besides (the check's threshold is -80 dB), and the check says so",
              f"{whole:.1e}; the check's own {sp.get('left', 1):.1e}")
        # ffmpeg 7.1's and 9.0's AAC encoder ends with a frame of 7 bytes, too small for the tone; 9.1's (the Mac's
        # Homebrew, 2026-12-04) ends otherwise: the frames too small are counted from the file, by redact's own rules
        small = sum(R.aac_tone(2, n, 48000) is None and R.aac_silence(2, n) is not None for n in packet_sizes(src5))
        said = ("(1 of its coded frames, too small to hold the tone, was made silent)" if small == 1 else
                f"({small} of its coded frames, too small to hold the tone, were made silent)")
        check(m.get("frames_silent") == small and (said in err) == (small > 0),
              "a coded frame too small for the tone (the encoder's last, 7 bytes, on ffmpeg 7.1 and 9.0) is made silent, "
              "counted, and said", f"{m.get('frames_silent')} for {small}")
        rc, out, err = mcdonald("redact", src5, "--mute", "all", "--out", td / "mute_all", "--json")
        env = as_json(out)
        y = samples(env["results"]["output"]) if env else np.ones((1, 2))
        check(rc == 0 and len(y) == len(x5) and not y.any() and "it is silent." in err
              and "✓ Redaction successful. Every pixel is original." in err,
              "--mute all: the whole sound decodes to exact zeros, and the check says it is silent", err[-200:] if rc else "")

        late = td / "late.mp4"                            # its sound starts half a second into the video
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=5", "-itsoffset", "0.5", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=4", "-map", "0", "-map", "1", "-ac", "2", "-c:v", "libx264",
           "-c:a", "aac", "-b:a", "128k", late)
        t_late = float(R.probe(late)["streams"][1].get("start_time") or 0)
        rc, out, err = mcdonald("redact", late, "--tone", "2.0-3.0", "--mute", "1.0-1.5", "--out", td / "late_out", "--json")
        env = as_json(out)
        sps = env["results"]["sound"][0].get("spans", []) if env else []
        xl, yl = samples(late), samples(env["results"]["output"]) if env else np.ones((1, 2))
        i0, i1 = round((1.0 - t_late) * rate) + 1024, round((1.5 - t_late) * rate) - 1024
        check(rc == 0 and t_late > 0.4 and len(xl) == len(yl) and not yl[i0:i1].any() and np.abs(yl[i0 - 4096:i0 - 2048]).max() > 0.02
              and len(sps) == 2 and all(sp["ok"] for sp in sps) and max(sp.get("left", 0) for sp in sps) < 1e-6
              and "✓ Redaction successful." in err,
              "a sound that starts half a second into the video: the spans are found by the file's times, 1.0-1.5 s "
              "silent and 2.0-3.0 s the tone, and the check measures both where they are",
              f"sound from {t_late:.3f} s; " + ", ".join(f"{sp['how']} {sp['s'][0]:.3f}-{sp['s'][1]:.3f} ok {sp['ok']}" for sp in sps))
        noedit = td / "noedit.mp4"                        # its sound delayed by one long packet, with no edit list
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=3", "-itsoffset", "0.1", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=3", "-map", "0", "-map", "1", "-ac", "2", "-c:v", "libx264",
           "-bf", "0", "-c:a", "aac", "-b:a", "128k", "-use_editlist", "0", noedit)
        pk = R.packets(noedit, 1)
        fr = R.decoded_frames(noedit, 1)
        rc, out, err = mcdonald("redact", noedit, "--tone", "1.0-1.5", "--mute", "2.0-2.5", "--out", td / "noedit_out", "--json")
        env = as_json(out)
        sps = env["results"]["sound"][0].get("spans", []) if env else []
        check(pk[0][1] > 2 * 1024 and fr[0][1] == 1024 and fr[1][0] == Fraction(pk[1][0], rate),
              "a file can delay its sound with one long packet (as Twitter's files do): the packet lasts several frames "
              "and decodes to one, so a time is not a count of samples", f"packet 1 lasts {pk[0][1]} samples, decodes to {fr[0][1]}")
        check(rc == 0 and len(sps) == 2 and all(sp["ok"] for sp in sps) and max(sp.get("left", 0) for sp in sps) < 1e-6
              and "✓ Redaction successful." in err,
              "... and the check finds the spans among the decoded samples by the decoded frames' own times: the tone "
              "alone in one, silence in the other (they were looked for 0.1 s late)",
              ", ".join(f"{sp['how']} {sp['s'][0]:.3f}-{sp['s'][1]:.3f} ok {sp['ok']}" for sp in sps) or err[-200:])
        first = td / "first.mp4"                          # its sound is stream 0, its picture stream 1
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=3", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=3", "-map", "1", "-map", "0", "-ac", "2", "-c:v", "libx264",
           "-c:a", "aac", "-b:a", "128k", first)
        rc, out, err = mcdonald("redact", first, "--mute", "1.0-1.5", "--out", td / "first_out", "--json")
        env = as_json(out)
        sps = env["results"]["sound"][0].get("spans", []) if env else []
        check(rc == 0 and R.probe(first)["streams"][0]["codec_type"] == "audio" and len(sps) == 1 and sps[0]["ok"]
              and "✓ Redaction successful." in err and "Sound (stream 0)" in err and "silencing the muted span" in err,
              "a file with its sound stored first: the record numbers the stream as the copy does, picture first, and "
              "the check pairs them (a mute in such a file was said to have failed)",
              next((ln.strip()[:120] for ln in err.splitlines() if "Sound (stream" in ln), err[-200:]))
        ts = [t_ for t_, _ in R.packet_hashes(src, 1)[:3]]
        check(all(isinstance(t_, Fraction) for t_ in ts) and ts[1] - ts[0] == ts[2] - ts[1] == Fraction(1024, rate),
              "coded frames are compared at their times in seconds, whatever each file's time base (a copy that keeps "
              "them in another was said to be encoded again)", ", ".join(str(t_) for t_ in ts))
        gap = td / "gap.mp4"                              # 0.3 s of exact silence inside its sound: frames of 6 bytes
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=4", "-f", "lavfi", "-i",
           "aevalsrc='if(between(t,1.0,1.3),0,0.1*sin(2*PI*440*t))':s=48000:d=4", "-map", "0", "-map", "1", "-ac", "2",
           "-c:v", "libx264", "-c:a", "aac", "-b:a", "128k", gap)
        small = sum(1 for n in packet_sizes(gap) if n < 14)
        rc, out, err = mcdonald("redact", gap, "--tone", "all", "--out", td / "gap_out", "--json")
        env = as_json(out)
        m = json.loads(next(Path(td / "gap_out").glob("*_redaction.json")).read_text())["mutes"][0] if env else {}
        yg = samples(env["results"]["output"]) if env else np.ones((1, 2))
        sp = (env["results"]["sound"][0].get("spans") or [{}])[0] if env else {}
        check(rc == 0 and small >= 10 and m.get("frames_silent") == small and sp.get("ok") and sp.get("left", 1) < 1e-6
              and not yg[round(1.1 * rate):round(1.2 * rate)].any()
              and abs(np.abs(yg[round(0.5 * rate):round(0.6 * rate)]).max() / R.TONE_LEVEL - 1) < 0.01
              and f"({small} of its coded frames, too small to hold the tone, were made silent)" in err
              and "✓ Redaction successful." in err,
              "real sound holds frames of coded silence here and there (6 bytes; the tone needs 14): each is made "
              "silent and counted, the tone dips there, and the check still finds the tone alone, frame by frame",
              f"{small} small frames, {m.get('frames_silent')} counted, left {sp.get('left', 1):.1e}")
        null = td / "null.mp4"                            # coded silence: frames of 6 bytes, too small for the tone
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=2", "-f", "lavfi", "-i",
           "anullsrc=r=48000:cl=stereo:d=2", "-map", "0", "-map", "1", "-c:v", "libx264", "-c:a", "aac", null)
        rc, out, err = mcdonald("redact", null, "--tone", "all", "--out", td / "null_out")
        check(rc != 0 and "coded as silence, in frames too short to hold the tone" in err
              and not list((td / "null_out").glob("*redacted*")),
              "sound coded as silence in most of its frames cannot hold the tone: refused with a sentence, nothing written",
              err[-160:])
        rc, out, err = mcdonald("redact", null, "--mute", "all", "--out", td / "null_mute", "--json")
        env = as_json(out)
        yn = samples(env["results"]["output"]) if env else np.ones((1, 2))
        check(rc == 0 and min(packet_sizes(null)) == 6 and packet_sizes(null) == packet_sizes(env["results"]["output"])
              and not yn.any() and "✓ Redaction successful." in err,
              "--mute all takes it: a 6-byte frame of coded silence is replaced by a silent frame of 6 bytes (a pair's "
              "two channels sharing one window)", f"exit {rc}: {err[-200:]}" if rc else f"{min(packet_sizes(null))} bytes")
        rc, out, err = mcdonald("redact", src5, "--tone", "all", "--mute", "1.0-1.5", "--out", td / "overlap")
        check(rc != 0 and "two spans of sound to silence or cover overlap: 0 s to the end and 1 s to 1.5 s" in err
              and not list((td / "overlap").glob("*redacted*")),
              "two spans that overlap are refused, since the one written second would undo the first", err[-160:])

        print("\nframes of the tone")
        rates = [96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000]   # ADTS's order
        ok, worst, off = sorted(R.AAC_BANDS) == sorted(rates), 0.0, 0.0
        for r_ in rates:
            line, hz_ = R.tone_line(r_)
            ok &= abs(hz_ - 1000) <= r_ / 4096
            for ch, sizes in ((1, (8, 9, 23, 126, 300)), (2, (14, 15, 23, 126, 300)), (6, (38, 39, 60, 126, 300))):
                sizes = sizes * 12
                fr = [R.aac_tone(ch, n, r_, -1 if line % 2 and k % 2 else 1) for k, n in enumerate(sizes)]
                ok &= all(f is not None and len(f) == n for f, n in zip(fr, sizes))
                p = subprocess.run(["ffmpeg", "-v", "error", "-f", "aac", "-i", "-", "-f", "f32le", "-c:a", "pcm_f32le", "-"],
                                   input=b"".join(_adts(f, ch, rates.index(r_)) for f in fr if f), capture_output=True)
                z = np.frombuffer(p.stdout, "<f4").reshape(-1, ch)
                ok &= (not p.stderr) and len(z) == len(sizes) * 1024
                mid = z[20 * 1024:50 * 1024].astype(float)
                if ch == 6:                               # decoded as front left, right, centre, bass, back left, right
                    ok &= not mid[:, 3].any()
                    mid = np.delete(mid, 3, 1)
                worst = max(worst, without(mid, hz_, r_))
                off = max(off, float(np.abs(np.sqrt(2 * (mid ** 2).mean(0)) / R.TONE_LEVEL - 1).max()))
        check(ok and worst < 1e-5 and off < 0.01,
              "at each of AAC's twelve sampling rates a run of them decodes to one sine within half a line of 1000 Hz, of "
              "the tone's size, with under -100 dB besides (1, 2 and 6 channels, the bass silent), each frame its size",
              f"largest left {worst:.1e}, size off by {off:.2%}")
        quiet = [R.aac_tone(2, 40, 48000, -1 if k % 2 else 1, R.TONE_QUIET) for k in range(40)]
        p = subprocess.run(["ffmpeg", "-v", "error", "-f", "aac", "-i", "-", "-f", "f32le", "-c:a", "pcm_f32le", "-"],
                           input=b"".join(_adts(f, 2) for f in quiet), capture_output=True)
        z = np.frombuffer(p.stdout, "<f4").reshape(-1, 2)[10 * 1024:30 * 1024].astype(float)
        check(abs(np.sqrt(2 * (z ** 2).mean()) / R.TONE_LEVEL - 0.25) < 0.003,
              "the quiet frames of a long span decode to a quarter of that size", f"{np.sqrt(2 * (z ** 2).mean()):.4f}")
        check(R.aac_tone(1, 6, 48000) is None and R.aac_tone(2, 12, 48000) is None and R.aac_tone(2, 40, 7350) is None,
              "a frame too small to hold one, or a rate with no table, is refused, not mangled")
        rng = np.random.default_rng(7)                    # frames of any sizes, some silent: what `tone_left` rests on
        worst, kept = 0.0, 1.0
        for r_ in (48000, 44100, 8000):
            line, hz_ = R.tone_line(r_)
            steps = rng.integers(0, 12, 60)
            fr = [R.aac_silence(2, 40) if q > 8 else R.aac_tone(2, 40, r_, -1 if line % 2 and k % 2 else 1, int(q))
                  for k, q in enumerate(steps)]
            p = subprocess.run(["ffmpeg", "-v", "error", "-f", "aac", "-i", "-", "-f", "f32le", "-c:a", "pcm_f32le", "-"],
                               input=b"".join(_adts(f, 2, rates.index(r_)) for f in fr), capture_output=True)
            z = np.frombuffer(p.stdout, "<f4").reshape(-1, 2)[1024:].astype(float)
            worst = max(worst, R.tone_left(z, hz_, r_, 1024, 0), R.tone_left(z[300:], hz_, r_, 1024, -300))
            other = 0.05 * np.sin(2 * np.pi * 300 * np.arange(len(z)) / r_)[:, None]
            kept = min(kept, R.tone_left(z + other, hz_, r_, 1024, 0) / 0.05)
        check(worst < 1e-6 and kept > 0.9,
              "a run of the tone's frames at any sizes, some silent, taken frame by frame: each frame's samples are two "
              "sines (the tone's line and the next), and `tone_left` leaves under -120 dB; a 300 Hz sound under it is "
              "left whole", f"left {worst:.1e}; of the other sound {kept:.2f}")

        print("\nPCM sound: the tone and silence over its samples")
        mov = td / "pcm.mov"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=3", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=3", "-map", "0", "-map", "1", "-ac", "2", "-ar", "44100",
           "-c:v", "libx264", "-c:a", "pcm_s24be", mov)
        rc, out, err = mcdonald("redact", mov, "--box", "0,0,8,8", "--out", td / "pcm_box")
        check(rc == 0 and "✓ Redaction successful." in out + err
              and "every stored sample is the original's, bit for bit" in out + err,
              "a box alone: every stored sample is the original's, however the copy's packets are cut (resampled to 44.1 "
              "kHz, the copy's packets are not the original's, and it was called changed)", (out + err)[-200:] if rc else "")
        rc, out, err = mcdonald("redact", mov, "--mute", "2.0-2.5", "--tone", "1.0-1.5", "--out", td / "pcm_tone", "--json")
        env = as_json(out)
        xp, yp = samples(mov), samples(env["results"]["output"]) if env else np.ones((1, 2))
        r_ = 44100
        i0, i1, j0, j1 = round(1.0 * r_), round(1.5 * r_), round(2.0 * r_), round(2.5 * r_)
        keep = np.ones(len(xp), bool)
        keep[i0:i1] = keep[j0:j1] = False
        check(rc == 0 and len(xp) == len(yp) and np.array_equal(xp[keep], yp[keep]),
              "PCM, a tone over one span and silence over another: every sample outside the two is the original's",
              f"exit {rc}: {err[-200:]}" if rc else "")
        tone = yp[i0:i1].astype(float)
        check(not yp[j0:j1].any() and R.tone_left(tone[600:-600], 1000, r_) < 1e-5
              and abs(np.abs(tone).max() / R.TONE_LEVEL - 1) < 0.01 and abs(tone[0]).max() < 1e-6 and abs(tone[-1]).max() < 1e-3,
              "the silent span is zeros, and the other a 1000 Hz sine of the tone's size that rises from nothing and falls "
              "to it over 10 ms", f"left {R.tone_left(tone[600:-600], 1000, r_):.1e}, peak {np.abs(tone).max():.4f}")
        check("✓ Redaction successful." in err and "the muted spans' samples set to silence or replaced by a tone; outside "
              "it no sample changed." in err and "From 2.000 to 2.500 s it is silent." in err
              and "From 1.000 to 1.500 s it holds only the tone (1,000 Hz)." in err,
              "the check says so in PCM's own words: samples, not coded frames",
              next((ln.strip()[-150:] for ln in err.splitlines() if "Sound (stream" in ln), err[-200:]))

        print("\nsound it cannot change in place")
        ac3 = td / "ac3.mp4"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=1", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=1", "-map", "0", "-map", "1", "-c:v", "libx264", "-c:a", "ac3", ac3)
        rc, out, err = mcdonald("redact", ac3, "--tone", "all", "--out", td / "ac3_out")
        check(rc != 0 and "AAC-LC and PCM only" in err and not list((td / "ac3_out").glob("*redacted*")),
              "sound stored otherwise (here AC-3) is refused with a sentence, and nothing is written", err[-160:])
        why = [R.sound_refusal(R.probe(ac3), ".mp4"), R.sound_refusal(R.probe(src), ".mkv"),
               R.sound_refusal(R.probe(src), ".mp4"), R.sound_refusal(R.probe(src), ".mp4", tone=True),
               R.sound_refusal(R.probe(mov), ".mov", tone=True)]
        check("ac3" in (why[0] or "") and ".mkv" in (why[1] or "") and why[2:] == [None, None, None],
              "and `sound_refusal` says why beforehand, for the window: AC-3 sound, a Matroska copy; AAC-LC and PCM in "
              "MP4 or MOV can be changed", f"{why[0]}; {why[1]}")
        rc, out, err = mcdonald("redact", src, "--tone", "5", "--out", td / "bad_span")
        check(rc != 0 and "--tone takes T0-T1 in seconds with T1 > T0, or all" in err, "a span that is neither T0-T1 nor "
              "all is refused", err[-120:])

        print("\nwhat else the file carries")
        thumb = td / "thumb.mp4"
        ff("-i", src, "-f", "lavfi", "-i", "color=red:size=64x64:duration=1", "-map", "0:v", "-map", "0:a", "-map", "1:v",
           "-frames:v:1", "1", "-c:v:0", "copy", "-c:a", "copy", "-c:v:1", "mjpeg", "-disposition:v:1", "attached_pic", thumb)
        rc, out, err = mcdonald("redact", thumb, "--box", "0,0,8,8", "--out", td / "thumb", "--json")
        rec = json.loads(next(Path(td / "thumb").glob("*_redaction.json")).read_text()) if rc == 0 else {}
        check(rc == 0 and any("thumbnail" in w for _, w in rec.get("streams_left_out", [])),
              "a thumbnail picture is always left out", str(rec.get("streams_left_out")))
        rc, out, err = mcdonald("redact", src, "--box", "0,0,8,8", "--drop", "s", "--out", td / "drop", "--json")
        env = as_json(out)
        check(rc == 0 and any(o["kind"] == "subtitle" and o["state"] == "left out" for o in env["results"]["other_streams"]),
              "--drop s leaves the subtitles out, and the check says so")

        print("\n--check on copies that are not redactions")
        lossy, retimed, resampled = td / "lossy.mp4", td / "retimed.mp4", td / "resampled.mp4"
        ff("-i", src, "-map", "0:v", "-map", "0:a", "-c:v", "libx264", "-crf", "30", "-c:a", "copy", lossy)
        ff("-i", src, "-map", "0:v", "-map", "0:a", "-vf", "fps=1000/33", "-c:v", "libx264", "-c:a", "aac", "-ar", "44100",
           retimed)
        ff("-i", src, "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-c:a", "aac", "-ar", "44100", resampled)
        rc, out, _ = mcdonald("redact", "--check", src, lossy, "--json")
        r = as_json(out)["results"]
        check(r["frame_for_frame"] and r["picture"]["pixels_changed_outside_boxes"] > 0,
              "a lossy copy: frame for frame, but pixels changed everywhere", f"{r['picture']['pixels_changed_outside_boxes']}")
        rc, out, _ = mcdonald("redact", "--check", src, retimed, "--json")
        r = as_json(out)["results"]
        check(not r["frame_for_frame"] and "picture" not in r, "a copy on a 33-ms clock is not frame for frame",
              f"{r['frames']} frames, {r['frame_rate']}")
        rc, out, _ = mcdonald("redact", "--check", src, resampled, "--json")
        r = as_json(out)["results"]
        check(r["sound"][0].get("resampled") is True and r["picture"]["frames_differing"] == 0,
              "a copy with its sound resampled: the pictures alike, the sound not comparable sample for sample")

        # a header that misstates the rate: frames 33 ms apart stored on a 1/600-s clock, as PowerPoint for Mac does
        steady, mac = td / "steady30.mp4", td / "mac_like.mp4"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=3", "-c:v", "libx264", steady)
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=1000/33:duration=3", "-c:v", "libx264",
           "-video_track_timescale", "600", mac)
        rc, out, _ = mcdonald("redact", "--check", steady, mac, "--json")
        r = as_json(out)["results"]
        check(r["frame_rate"] == ["30", "30.303"] and r.get("header_frame_rate", [None, None])[1] != "30.303",
              "a copy whose header misstates its rate: the rate from the frames' own times, the header's kept beside it",
              f"{r['frame_rate']}, header {r.get('header_frame_rate')}")
        rc, out, _ = mcdonald("redact", "--check", steady, mac)
        check("30 -> 30.303 (from the frames' own times" in out, "... and said so to a person",
              next((l for l in out.splitlines() if "frame rate" in l), "")[:160])

        wide = td / "wide.mp4"
        ff("-i", steady, "-vf", "setsar=2/1", "-c:v", "libx264", "-qp", "0", wide)
        rc, out, _ = mcdonald("redact", "--check", steady, wide)
        check("aspect ratio changed, 1:1 -> 2:1" in out and "every pixel of every frame is the original's" in out,
              "a copy with the same pixels but another pixel shape: said so",
              next((l.strip() for l in out.splitlines() if "aspect" in l), "")[:120])

        # a redaction made with other software has no record: the check takes its boxes on the command line. Here a
        # copy in another lossless codec and container (FFV1 in QuickTime), its frames' times and its sound kept
        other = td / "other_software.mov"
        ff("-i", src, "-map", "0:v", "-map", "0:a", "-vf", "drawbox=x=40:y=60:w=100:h=40:color=black:t=fill",
           "-c:a", "copy", "-c:v", "ffv1", "-fps_mode", "passthrough", "-enc_time_base", "demux",
           "-video_track_timescale", "30000", other)
        rc, out, _ = mcdonald("redact", "--check", src, other, "--box", "40,60,100,40")
        check(rc == 0 and out.startswith("✓ Redaction successful. Pixels inside the boxes are black, pixels outside are "
                                         "original.") and "inside them, 100.0% of the pixels are black" in out
              and "each at its own time" in out and "bit for bit" in out,
              "--check with --box: a copy made by other software, in another lossless codec, is checked against its boxes",
              out[:150].replace("\n", " | "))
        rc, out, _ = mcdonald("redact", "--check", src, other, "--box", "40,60,60,40")
        check(out.startswith("⚠ The copy differs") and "pixel values changed outside the boxes" in out,
              "... and a box smaller than the one drawn is found out: pixels changed outside it",
              next((l.strip() for l in out.splitlines() if "Picture" in l), "")[:140])
        rc, out, err = mcdonald("redact", "--check", src, other, "--box", "40,60,100,40", "--record",
                                next(Path(td / "out").glob("*_redaction.json")))
        check(rc != 0 and "not from both" in err, "--check with both --box and --record is refused with a sentence",
              err.strip()[-120:])
        rc, out, err = mcdonald("redact", "--check", src, other, "--box", "40,60")
        check(rc != 0 and "--box takes X,Y,W,H" in err, "... and a box that is not one, too", err.strip()[-120:])

        print("\nframes not evenly spaced")
        gap = td / "gap.mp4"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=2", "-vf", r"select=lt(n\,20)+gt(n\,20)",
           "-fps_mode", "passthrough", "-c:v", "libx264", gap)
        for name, uneven, what in ((gap, "gap", "a missing frame"),
                                   (mac, "mac", "frames 19 and 20 ticks of 1/600 s apart (PowerPoint for Mac's)")):
            rc, out, err = mcdonald("redact", name, "--box", "10,10,40,20", "--out", td / uneven, "--json")
            env = as_json(out)
            r = env["results"] if env else {}
            red4 = Path(r.get("output", td / "none"))
            check(rc == 0 and times(name) == times(red4) and r.get("every_frame_at_its_time")
                  and r.get("picture", {}).get("pixels_changed_outside_boxes") == 0
                  and r.get("picture", {}).get("share_black_inside_boxes") == 1.0,
                  f"{what}: every frame at its own time, every pixel outside the box kept",
                  f"exit {rc}: {err[-200:]}" if rc else f"{len(times(red4))} frames")

        print("\nwhat the MP4 writer would change on its own (three of the field set's files, 2026-12-04)")
        # a picture that starts after its sound by a time that is not a whole millisecond: B-frames in a file with no
        # edit list (Twitter's files: 9028/90000 s), which an edit on the writer's 1-ms movie clock moved to 0.1 s
        late = td / "late_start.mp4"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=2", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=2", "-c:v", "libx264", "-bf", "2", "-c:a", "aac",
           "-use_editlist", "0", "-video_track_timescale", "90000", late)
        first = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=start_pts",
                                "-of", "csv=p=0", str(late)], capture_output=True, text=True).stdout.strip()
        rc, out, err = mcdonald("redact", late, "--box", "10,10,40,20", "--viewing-copy", "--out", td / "late",
                                "--json")
        r = (as_json(out) or {}).get("results", {})
        red_late = Path(r.get("output", td / "none"))
        vc = next(iter((td / "late").glob("*_viewing_copy.mp4")), td / "none")
        check(rc == 0 and int(first or 0) % 90 != 0 and times(late) == times(red_late)
              and r.get("every_frame_at_its_time") and times(vc) == times(late),
              "a picture that starts off a whole millisecond (B-frames, no edit list): every frame of the copy and of "
              "the viewing copy at its own time, on a movie clock that holds every stream's start exactly",
              f"first at {first}/90000 s")
        rc, out, err = mcdonald("redact", late, "--mute", "0.5-1", "--out", td / "late_mute", "--json")
        r = (as_json(out) or {}).get("results", {})
        check(rc == 0 and times(late) == times(Path(r.get("output", td / "none"))) and r.get("every_frame_at_its_time"),
              "... and so with no box, the picture copied as it was coded", f"exit {rc}: {err[-160:]}" if rc else "")

        # a creation time of exactly 1970-01-01T00:00:00, which ffmpeg's MP4 writer takes as none (fs081): stamped
        # here into every header box by hand, as such a file carries it
        stamped = td / "stamped_1970.mp4"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=1", "-c:v", "libx264", stamped)
        _stamp_1970(stamped)
        tag = lambda f: (R.probe(f)["format"].get("tags") or {}).get("creation_time")
        rc, out, err = mcdonald("redact", stamped, "--box", "10,10,40,20", "--out", td / "stamped", "--json")
        r = (as_json(out) or {}).get("results", {})
        red_st = Path(r.get("output", td / "none"))
        check(tag(stamped) == "1970-01-01T00:00:00.000000Z" and rc == 0 and tag(red_st) == tag(stamped)
              and r.get("tags_changed") == [],
              "a creation time of 1970-01-01T00:00:00 is carried (written into the copy's header boxes after ffmpeg, "
              "which writes it as none)", f"{tag(stamped)} -> {tag(red_st)}; changed {r.get('tags_changed')}")
        rc, out, err = mcdonald("redact", stamped, "--box", "10,10,40,20", "--drop", "tag:creation_time",
                                "--out", td / "stamped_out", "--json")
        r = (as_json(out) or {}).get("results", {})
        check(rc == 0 and tag(Path(r.get("output", td / "none"))) is None and r.get("tags_changed") == [],
              "... and left out when asked, not written back", f"exit {rc}")

        # QuickTime's keys (com.apple.quicktime.*, keywords: Final Cut's, fs022), which ffmpeg writes only when asked
        keyed, plain_tags = td / "keyed.mov", td / "plain_tags.mp4"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=1", "-c:v", "libx264", "-metadata",
           "com.apple.quicktime.title=A drawn clip", "-metadata", "keywords=drawn, test", "-metadata",
           "title=A drawn clip", "-metadata", "creation_time=2026-02-09T21:20:10Z", "-movflags", "+use_metadata_tags",
           keyed)
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=1", "-c:v", "libx264", "-metadata",
           "title=A drawn clip", plain_tags)
        keys_of = lambda f: (R.probe(f)["format"].get("tags") or {})
        rc, out, err = mcdonald("redact", keyed, "--box", "10,10,40,20", "--out", td / "keyed", "--json")
        r = (as_json(out) or {}).get("results", {})
        red_k = Path(r.get("output", td / "none"))
        check(R.stores_keys(keyed) and rc == 0 and r.get("tags_changed") == [] and R.stores_keys(red_k)
              and keys_of(red_k).get("com.apple.quicktime.title") == "A drawn clip"
              and keys_of(red_k).get("keywords") == "drawn, test"
              and keys_of(red_k).get("creation_time") == keys_of(keyed).get("creation_time")
              and "2026-02-09T21:20:10" in (keys_of(keyed).get("creation_time") or ""),   # ffmpeg 9 reads two values
              "a QuickTime file that keeps its tags as keys: every key carried, as keys, and its creation time once "
              "(written as a key, it stays one)", f"{sorted(keys_of(red_k))}; {keys_of(red_k).get('creation_time')}")
        # as Final Cut writes them (fs022): keys, and the creation time in the header boxes alone, which ffmpeg would
        # write as a key too, and ffmpeg 9 then read back twice
        boxed = td / "keyed_time_in_boxes.mov"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=1", "-c:v", "libx264", "-metadata",
           "com.apple.quicktime.title=A drawn clip", "-movflags", "+use_metadata_tags", boxed)
        _stamp_1970(boxed, 2082844800 + 1770672010)               # 2026-02-09T21:20:10Z
        rc, out, err = mcdonald("redact", boxed, "--box", "10,10,40,20", "--out", td / "boxed", "--json")
        r = (as_json(out) or {}).get("results", {})
        red_b = Path(r.get("output", td / "none"))
        check(keys_of(boxed).get("creation_time") == "2026-02-09T21:20:10.000000Z" and "creation_time" not in
              (R.key_names(boxed) or {"creation_time"}) and rc == 0 and r.get("tags_changed") == []
              and keys_of(red_b).get("creation_time") == keys_of(boxed).get("creation_time")
              and "creation_time" not in (R.key_names(red_b) or {"creation_time"})
              and keys_of(red_b).get("com.apple.quicktime.title") == "A drawn clip",
              "... and one whose creation time is in its header boxes alone keeps it there, not made a key as well "
              "(which ffmpeg 9 reads back as two values)",
              f"{keys_of(boxed).get('creation_time')} -> {keys_of(red_b).get('creation_time')}; "
              f"keys {sorted(R.key_names(red_b) or [])}")
        rc, out, err = mcdonald("redact", plain_tags, "--box", "10,10,40,20", "--out", td / "plain_tags", "--json")
        r = (as_json(out) or {}).get("results", {})
        red_p = Path(r.get("output", td / "none"))
        check(not R.stores_keys(plain_tags) and rc == 0 and not R.stores_keys(red_p) and r.get("tags_changed") == []
              and keys_of(red_p).get("title") == "A drawn clip",
              "... while an ordinary MP4's tags stay where players read them, not made keys", f"exit {rc}")

        # a WMV (the Navy's GIMBAL and GOFAST files are): its container keeps no time for an H.264 frame, so the copy
        # goes into Matroska, as FFV1's does
        wmv = td / "navy_like.wmv"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=1", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=44100:duration=1", "-c:v", "wmv2", "-c:a", "wmav2", "-metadata",
           "comment=A drawn clip", wmv)
        rc, out, err = mcdonald("redact", wmv, "--box", "10,10,40,20", "--out", td / "wmv", "--json")
        r = (as_json(out) or {}).get("results", {})
        red_w = Path(r.get("output", td / "none"))
        check(rc == 0 and red_w.suffix == ".mkv" and r.get("every_frame_at_its_time") and times(red_w) == times(wmv)
              and r.get("picture", {}).get("pixels_changed_outside_boxes") == 0 and r.get("tags_changed") == []
              and "COMMENT" in (R.probe(red_w)["format"].get("tags") or {}),
              "a WMV's copy goes into Matroska, which keeps each frame's time, and is checked like any other; its "
              "tags, which Matroska names in capitals, are the same tags",
              f"exit {rc}: {err[-160:]}" if rc else f"{red_w.name}; changed {r.get('tags_changed')}")

        # a picture of odd height in 4:2:0 (a 1956 film's 320 x 241, fs085), which x264 and x265 refuse; from an MP4
        # with sound, as that film is, so the copy is QuickTime, which keeps the 1/30-s clock and takes --mute in place
        odd = td / "odd_height.mp4"                  # testsrc keeps an odd height; testsrc2 rounds it to even
        ff("-f", "lavfi", "-i", "testsrc=size=160x121:rate=30:duration=2", "-f", "lavfi", "-i",
           "sine=frequency=440:sample_rate=48000:duration=2", "-pix_fmt", "yuv420p", "-c:v", "mpeg4",
           "-video_track_timescale", "30", "-c:a", "aac", odd)
        rc, out, err = mcdonald("redact", odd, "--box", "10,10,40,20", "--mute", "0.5-1", "--out", td / "odd", "--json")
        r = (as_json(out) or {}).get("results", {})
        red_o = Path(r.get("output", td / "none"))
        check(rc == 0 and R.main_video(R.probe(odd)).get("height") == 121 and red_o.suffix == ".mov"
              and r.get("every_frame_at_its_time") and times(red_o) == times(odd)
              and r.get("picture", {}).get("pixels_changed_outside_boxes") == 0
              and R.main_video(R.probe(red_o)).get("codec_name") == "ffv1" and r.get("tags_changed") == []
              and ((r.get("sound") or [{}])[0].get("spans") or [{}])[0].get("ok"),
              "a picture of odd height in 4:2:0 is copied in FFV1, which takes it, in QuickTime, which keeps its "
              "1/30-s clock and its sound's coded frames: every frame at its time, the span muted in place",
              f"exit {rc}: {err[-160:]}" if rc else red_o.name)

        print("\nwhat it refuses")
        grey_gap = td / "grey_gap.mkv"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x128:rate=30:duration=2", "-vf",
           r"select=lt(n\,20)+gt(n\,20),format=gray", "-fps_mode", "passthrough", "-c:v", "ffv1", grey_gap)
        rc, out, err = mcdonald("redact", grey_gap, "--box", "0,0,8,8", "--out", td / "grey_gap")
        check(rc == 4 and "evenly spaced" in err,
              "a grey video with a missing frame is refused (drawbox would convert it; the pipe cannot keep its times)",
              f"exit {rc}")
        two = td / "two.mkv"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=1", "-f", "lavfi", "-i",
           "testsrc=size=160x120:rate=30:duration=1", "-map", "0", "-map", "1", "-c:v", "libx264", two)
        rc, out, err = mcdonald("redact", two, "--box", "0,0,8,8", "--out", td / "two")
        check(rc == 2 and "second picture" in err, "a second picture stream is refused unless it is dropped", f"exit {rc}")
        rc, out, err = mcdonald("redact", two, "--box", "0,0,8,8", "--drop", "1", "--out", td / "two")
        check(rc == 0, "and taken when --drop leaves it out", f"exit {rc}: {err[-200:]}")
        rc, out, err = mcdonald("redact", src, "--box", "1,2,3", "--out", td / "bad")
        check(rc == 2, "a box that is not X,Y,W,H is a usage error", f"exit {rc}")

        print("\na grey picture (an infrared camera's)")
        grey = td / "grey.mkv"
        ff("-f", "lavfi", "-i", "testsrc2=size=160x128:rate=60:duration=1", "-pix_fmt", "gray", "-c:v", "ffv1", grey)
        rc, out, err = mcdonald("redact", grey, "--box", "5,5,20,20", "--out", td / "grey", "--json")
        env = as_json(out)
        if rc == 0 and env:
            g0 = subprocess.run(["ffmpeg", "-v", "error", "-i", env["results"]["output"], "-f", "rawvideo", "-pix_fmt",
                                 "gray", "-"], capture_output=True).stdout
            g = np.frombuffer(g0, np.uint8).reshape(-1, 128, 160)
            rec = json.loads(next(Path(td / "grey").glob("*_redaction.json")).read_text())
            check((g[:, 5:25, 5:25] == 0).all() and env["results"].get("picture", {}).get("pixels_changed_outside_boxes") == 0
                  and rec.get("drawn_by") == "pipe"
                  and env["results"].get("sample_aspect_ratio") == ["1:1", "1:1"],
                  "black is 0 in grey, nothing else changes, and the pixels keep their shape (filled in the pipe)",
                  f"{env['results']['codec'][1]}, {rec.get('drawn_by')}")
        else:
            check(False, "a grey video is redacted", f"exit {rc}: {err[-200:]}")

        print("\nleaving out what else the file carries; the note; a copy for viewing")
        meta = td / "chapters.txt"
        meta.write_text(";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=1500\ntitle=first part\n")
        tagged = td / "tagged.mp4"
        ff("-i", src, "-i", meta, "-map", "0", "-map_chapters", "1", "-c", "copy", "-metadata", "title=a test video",
           "-metadata", "location=+40.7128-074.0060/", "-metadata", "creation_time=2026-01-01T00:00:00Z", tagged)
        info0 = R.probe(tagged)
        check(info0.get("chapters") and "title" in info0["format"]["tags"] and "location" in info0["format"]["tags"],
              "the test file has a place, a title, a time and a chapter in it", str(sorted(info0["format"]["tags"])))
        note = "Box 1 hides the sensor's position."
        rc, out, err = mcdonald("redact", tagged, "--box", "40,30,60,40", "--drop", "place", "--drop", "tag:title",
                                "--drop", "chapters", "--viewing-copy", "--note", note, "--out", td / "leave", "--json")
        env = as_json(out)
        check(rc == 0 and env is not None, "the command ran", f"exit {rc}: {err[-300:]}")
        red5 = td / "leave" / "tagged_redacted.mp4"
        info5 = R.probe(red5) if red5.exists() else {"format": {}, "streams": []}
        t5 = info5["format"].get("tags", {})
        check(not any(R._is_place(k) for k in t5) and "title" not in t5 and t5.get("creation_time")
              and not info5.get("chapters")
              and any(s.get("codec_type") == "subtitle" for s in info5["streams"]),
              "--drop place, tag:title and chapters leave out the place, the title and the chapter, and keep the rest "
              "(the time, the subtitles)", str(sorted(t5)))
        f5 = env["results"] if env else {}
        check(R.concluded(f5)[0] and f5.get("tags_changed") == [] and {"location", "title"} <= set(f5.get("tags_left_out", [])),
              "the check still finds only the boxes changed, and names the tags left out as asked",
              f"left out {f5.get('tags_left_out')}, changed {f5.get('tags_changed')}")
        check(any(ln.startswith("Tags left out, as asked: ") for ln in R.said(f5)) if f5 else False,
              "... and says so to a person")
        rpath, npath = td / "leave" / "tagged_redaction.json", td / "leave" / "tagged_redaction_note.txt"
        rtext = rpath.read_text() if rpath.exists() else ""
        ntext = npath.read_text() if npath.exists() else ""
        rec5 = json.loads(rtext) if rtext else {}
        check(rec5.get("source") == "tagged.mp4" and rec5.get("output") == "tagged_redacted.mp4"
              and rec5.get("check", {}).get("original") == "tagged.mp4" and str(td) not in rtext,
              "the record names the files alone, never the folders they were in", f"{rec5.get('source')}, {rec5.get('output')}")
        check("40.7128" not in rtext and "first part" not in rtext and "a test video" not in rtext
              and "2026-01-01" not in rtext,
              "... and what the file carried without its values, left out or kept",
              f"left out {rec5.get('left_out')}; kept {rec5.get('carried')}")
        check(any(x.startswith("a place in its tags") for x in rec5.get("left_out", []))
              and "the tag title" in rec5.get("left_out", []) and "1 chapter, with their titles" in rec5.get("left_out", [])
              and "the tag creation_time" in rec5.get("carried", []) and rec5.get("note") == note
              and "carried_values" not in rec5,
              "it says what was left out, what is kept, and what was redacted in the person's words")
        sums = {R.sha256(tagged), R.sha256(red5)} if red5.exists() else set()
        check(npath.exists() and note in ntext and all(h in ntext for h in sums) and "Left out of the copy: a place" in ntext
              and "Redaction successful." in ntext and str(td) not in ntext and "40.7128" not in ntext,
              "the note in plain words: what was redacted, each file and its SHA-256, what was left out, the check, "
              "and no folder or value", npath.name)
        view = td / "leave" / "tagged_redacted_viewing_copy.mp4"
        vinfo = R.probe(view) if view.exists() else {"streams": [], "format": {}}
        vv = next((s for s in vinfo["streams"] if s.get("codec_type") == "video"), {})
        check(view.exists() and vv.get("codec_name") == "h264" and vv.get("profile") == "High"
              and vv.get("pix_fmt") == "yuv420p" and view.stat().st_size < red5.stat().st_size,
              "--viewing-copy: a smaller copy in H.264's High profile, which ordinary players play",
              f"{vv.get('profile')}, {view.stat().st_size if view.exists() else 0} < {red5.stat().st_size if red5.exists() else 0}")
        check(view.exists() and times(view) == times(red5) and len(times(view)) == N,
              "every frame of the viewing copy at the redacted copy's time")
        check(str(vinfo["format"].get("tags", {}).get("comment", "")).startswith("A viewing copy of tagged_redacted.mp4")
              and rec5.get("viewing_copy", {}).get("file") == view.name
              and rec5.get("viewing_copy", {}).get("sha256") == (R.sha256(view) if view.exists() else None)
              and rec5.get("viewing_copy", {}).get("frames_at_their_times") == N,
              "labelled a viewing copy in its tags, and named with its SHA-256 in the record")
        rc, out, err = mcdonald("redact", tagged, "--box", "40,30,60,40", "--drop", "tags", "--out", td / "leave", "--json")
        env = as_json(out)
        info6 = R.probe(red5)
        own = set(R.CONTAINER_TAGS)
        check(rc == 0 and set(info6["format"].get("tags", {})) <= own
              and not any("creation_time" in (s.get("tags") or {}) for s in info6["streams"])
              and env and R.concluded(env["results"])[0],
              "--drop tags: no tag of the content is left, in the file or its streams; still only the boxes changed",
              str(sorted(info6["format"].get("tags", {}))))
        check(not view.exists(), "a viewing copy from the earlier redaction is removed when none is asked for")
        rc, out, err = mcdonald("redact", tagged, "--box", "4,4,8,8", "--drop", "colour", "--out", td / "leave")
        check(rc == 2 and "place, tags, chapters or tag:NAME" in err, "a --drop it does not know is refused, and why",
              err.strip()[-120:])
        fake = {"format": {"tags": {"location": "+1+2/", "comment": "a note"}}, "streams": [
            {"index": 0, "codec_type": "video"}, {"index": 1, "codec_type": "audio"},
            {"index": 2, "codec_type": "data", "codec_name": "klv"}]}
        items = {i["said"].split(":")[0].split(" (")[0]: i for i in R.carried_items(fake, fake["streams"][0])}
        check(items.get("a place in its tags", {}).get("first") and items.get("a data stream", {}).get("first")
              and items.get("a data stream", {}).get("drop") == ["2"] and not items.get("the tag comment", {}).get("first", True),
              "for the window's ticks: a place and a data stream start ticked, a tag does not", str(sorted(items)))
        items = {i["said"].split(" (")[0]: i for i in R.carried_items(fake, fake["streams"][0], drop=["d"])}
        check(items.get("a data stream", {}).get("left_out"), "--drop d leaves the data stream out", str(items.keys()))

        print("\nstopped on the way (the window's Cancel)")
        import threading
        from mcdonald.clip import Stop

        class StopAfter:
            """A stop that is set once it has been asked `k` times: the job is stopped part of the way through."""
            def __init__(self, k):
                self.k, self.asked = k, 0

            def is_set(self):
                self.asked += 1
                return self.asked > self.k

        here = td / "stopped"
        here.mkdir()
        first = here / "clip_redacted.mp4"
        rec0 = R.redact(src, [R.Box(10, 10, 40, 20)], first, stop=threading.Event())
        before = first.read_bytes()
        check(rec0["frames"] == N and not list(here.glob("*.part*")),
              "an unset stop changes nothing: the copy is written whole, under its own name", str(rec0["frames"]))
        try:
            R.redact(src, [R.Box(100, 100, 40, 20)], first, stop=StopAfter(2), progress=lambda k, n: None)
            got = None
        except R.Cancelled as e:
            got = e
        check(isinstance(got, R.Cancelled) and isinstance(got, Stop),
              "drawbox: a stop on the way ends it with Cancelled, a Stop with a sentence", repr(got))
        check(first.read_bytes() == before and not list(here.glob("*.part*")) and not list(here.glob("*.txt")),
              "... the copy made before is kept as it was, and no part file is left",
              ", ".join(p.name for p in here.iterdir()))
        try:
            R.redact(grey, [R.Box(5, 5, 20, 20)], here / "grey_redacted.mkv", stop=StopAfter(8))
            got = None
        except R.Cancelled as e:
            got = e
        check(isinstance(got, R.Cancelled) and not list(here.glob("grey*")),
              "the pipe: stopped after a few frames, nothing of the copy is left", repr(got))
        try:
            R.check(src, first, rec0, stop=StopAfter(1))
            got = None
        except R.Cancelled as e:
            got = e
        check(isinstance(got, R.Cancelled), "the check stops too", repr(got))
        # asked to stop while ffmpeg encodes, ffmpeg is ended with whatever it started (`clip.end`, IDEAS WG5, docs/
        # method.md section 138). In front of it a shim, as each system has them: on Windows one that starts ffmpeg as a
        # child of its own and waits for it, as Chocolatey's ffmpeg.exe (the GitHub runner's) does; elsewhere one that
        # execs it. ffmpeg draws 20 s of frames at their own pace (-re). Before the fix, on Windows, the stop ended the
        # shim alone and then read ffmpeg's stderr to its end: all 20 s, every frame written
        import time
        shim = td / "shim.py"
        shim.write_text("import os, subprocess, sys\n" + ("sys.exit(subprocess.call(['ffmpeg', *sys.argv[1:]]))\n"
                                                         if sys.platform == "win32" else "os.execvp('ffmpeg', ['ffmpeg', *sys.argv[1:]])\n"))
        paced = td / "paced"
        paced.mkdir()
        cmd = [sys.executable, str(shim), "-v", "error", "-nostdin", "-y", "-re", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=30",
               "-t", "20", str(paced / "f%05d.png")]
        halt, asked = threading.Event(), {}

        def seen(k, n):                               # once five frames are written
            if k >= 5 and not halt.is_set():
                asked.update(t=time.monotonic(), n=k)
                halt.set()
        try:
            R._watched(cmd, 600, seen, halt)
            got = None
        except R.Cancelled as e:
            got = e
        back, n_back = time.monotonic(), len(list(paced.glob("f*.png")))
        time.sleep(1.5)
        n_later = len(list(paced.glob("f*.png")))
        check(isinstance(got, R.Cancelled) and asked and back - asked["t"] < 3 and n_back < 600 and n_later == n_back,
              "asked to stop while ffmpeg encodes, with a shim in front of it (on Windows one that starts ffmpeg as a "
              "child, as Chocolatey's does): it is back within 3 s, and nothing writes a frame afterwards",
              f"{type(got).__name__}: stopped at frame {asked.get('n')}, back {back - asked.get('t', back):.2f} s later "
              f"with {n_back} written, {n_later} 1.5 s after that")
        steps = []
        R.check(src, first, rec0, progress=lambda k, n: steps.append((k, n)))
        check(bool(steps) and steps[-1][1] == N and all(a < b for (a, _), (b, _) in zip(steps, steps[1:])),
              "the check counts the frames it has compared, of all of them", f"{steps[:2]} … {steps[-1:]}")
    print(f"\n{'ALL PASS' if not FAIL else 'FAILED: ' + '; '.join(FAIL)}")
    return 1 if FAIL else 0


def _stamp_1970(path, seconds=2082844800):
    """Write 1970-01-01T00:00:00 (2082844800 s from 1904), or `seconds`, as the creation and modification times of every
    mvhd, tkhd and mdhd box of a small MP4, as some files carry them and as ffmpeg's writer cannot (it takes 1970 as
    none, and writes a time it is given as a key too)."""
    b = bytearray(Path(path).read_bytes())
    for name in (b"mvhd", b"tkhd", b"mdhd"):
        at = b.find(name)
        while at >= 0:
            v = b[at + 4]
            w = 8 if v == 1 else 4
            b[at + 8:at + 8 + 2 * w] = seconds.to_bytes(w, "big") * 2
            at = b.find(name, at + 4)
    Path(path).write_bytes(bytes(b))


def _adts(raw, ch, sr_index=3):
    """`raw` (one AAC raw_data_block) behind an ADTS header, at 48 kHz, so that ffmpeg reads it on its own."""
    n = len(raw) + 7
    return bytes([0xFF, 0xF1, (1 << 6) | (sr_index << 2) | (ch >> 2), ((ch & 3) << 6) | (n >> 11), (n >> 3) & 0xFF,
                  ((n & 7) << 5) | 0x1F, 0xFC]) + raw


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):           # a pipe or a log file on Windows is cp1252, and the checks' words
        _s.reconfigure(encoding="utf-8", errors="replace")   # hold ⚠ and ✓ (the Windows CI runner, 2026-12-04)
    sys.exit(main())
