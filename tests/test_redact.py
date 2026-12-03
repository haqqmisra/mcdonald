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
- a silent AAC frame of any size from 7 bytes up decodes to exact zeros (1, 2 and 6 channels);
- what else the file carries is said (a place in its tags, a subtitle stream), kept unless `--drop` names it, and a
  thumbnail picture is always left out;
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


def samples(path):
    out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-f", "f32le",
                          "-c:a", "pcm_f32le", "-"], capture_output=True).stdout
    return np.frombuffer(out, "<f4").reshape(-1, 2)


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

        rc, out, err = mcdonald("redact", src, "--mute", "1.0-1.5", "--out", td / "mute_only", "--json")
        env = as_json(out)
        red3 = Path(env["results"]["output"]) if env else None
        check(rc == 0 and red3 and R.packet_hashes(src, 0) == R.packet_hashes(red3, 0)
              and env["results"]["every_frame_at_its_time"],
              "with no box, the picture's coded frames are the original's, byte for byte, each at its time",
              f"exit {rc}: {err[-200:]}" if rc else "")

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
        check(R.aac_silence(2, 6) is None, "a frame too small to hold one is refused, not mangled")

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
        steps = []
        R.check(src, first, rec0, progress=lambda k, n: steps.append((k, n)))
        check(bool(steps) and steps[-1][1] == N and all(a < b for (a, _), (b, _) in zip(steps, steps[1:])),
              "the check counts the frames it has compared, of all of them", f"{steps[:2]} … {steps[-1:]}")
    print(f"\n{'ALL PASS' if not FAIL else 'FAILED: ' + '; '.join(FAIL)}")
    return 1 if FAIL else 0


def _adts(raw, ch, sr_index=3):
    """`raw` (one AAC raw_data_block) behind an ADTS header, at 48 kHz, so that ffmpeg reads it on its own."""
    n = len(raw) + 7
    return bytes([0xFF, 0xF1, (1 << 6) | (sr_index << 2) | (ch >> 2), ((ch & 3) << 6) | (n >> 11), (n >> 3) & 0xFF,
                  ((n & 7) << 5) | 0x1F, 0xFC]) + raw


if __name__ == "__main__":
    sys.exit(main())
