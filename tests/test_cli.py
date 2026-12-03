"""Can the whole job be done from the command line alone, by something that cannot click?

    python3 tests/test_cli.py

The windows are held to one list of checks by test_gui.py. This is the third
shell: no display, no window, only `mcdonald <command>` run as a subprocess --
so that the exit code, and a stdout with nothing on it but JSON, are the real
ones -- on a clip made here, with a disc on a known path and a brighter decoy
that never moves (test_measurement's PlantedClip, written out as a lossless
video). It does what an agent would: look at the clip, ask the detector, place
marks with --set, link, and read the answer as JSON.

What it holds the command line to:

- `look` shows the frames it says it shows, and a position read off one of its
  enlarged views is a position in the clip, to the pixel centre;
- `look --propose` lists what moves against the background, the planted object
  first and the brighter static decoy not at all, with the marks that take each;
- a mark placed with --set is an agent's, in every file it reaches, and never a
  hand mark; the case report says so above its bottom line;
- what --set writes is what the window's save writes, from the same marks;
- every command prints the same envelope for --json, alone on stdout, with its
  numbers as fields -- and a number `run` reports is the one the stage's own
  command reports, to the last digit, because both call one function;
- a failure the package expected has its own exit code and a sentence, and is
  told apart from a bug.

Portable: needs ffmpeg, and no video data.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcdonald import forensics as vf  # noqa: E402
from mcdonald import look, mark  # noqa: E402
from test_measurement import HeldLens, PlantedClip, TwoPlanted  # noqa: E402

FAIL = []
TMP = []                                          # the run's own temporary directory, once there is one
ENVELOPE = {"command", "mcdonald", "inputs", "clip", "files", "results", "no_power", "needs", "notes", "exit", "error"}


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}", flush=True)
    if not cond:
        FAIL.append(label)
    return cond


def mcdonald(*args, cwd=None, **more):
    """(exit code, stdout, stderr) of `mcdonald ...`, as something driving it would see them."""
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent.parent / "src"), **more)
    env.pop("MCDONALD_CATALOG", None)
    env.pop("MCDONALD_CASES", None)
    if TMP:                                       # a command given no --workdir extracts under the temporary directory:
        env["TMPDIR"] = TMP[0]                    # ours, not the machine's shared frame cache
        env["MCDONALD_HOME"] = TMP[0]             # and the frames go in the storage folder: ours, not the person's
    p = subprocess.run([sys.executable, "-m", "mcdonald.cli", *map(str, args)], capture_output=True, cwd=cwd, env=env,
                       encoding="utf-8", errors="replace")                 # the commands print UTF-8 on every platform
    return p.returncode, p.stdout, p.stderr


def as_json(stdout):
    try:
        return json.loads(stdout)
    except ValueError:
        return None


def said_instead(what, rc, out, err, most=4000):
    """A command asked for --json printed none: its exit code, its stdout and the end of its stderr, whole, so that the
    log of a run that failed once in six (`mark --set ... --link` on marks across the object and its decoy, 2026-11-07,
    which then printed only "None") says what the command did do. A signal that killed it is a negative exit code."""
    print(f"    {what}: no JSON on stdout. Exit code {rc}" + (f" (killed by signal {-rc})" if isinstance(rc, int) and rc < 0 else ""))
    print(f"    stdout ({len(out)} characters): {out[-most:]!r}")
    print(f"    stderr ({len(err)} characters), its end:")
    for line in err[-most:].splitlines():
        print(f"      | {line}")
    sys.stdout.flush()


def planted_video(td, clip=None, name="planted"):
    """PlantedClip as a video file: its frames, encoded losslessly (FFV1), so that what
    ffmpeg hands back is what was planted. (Or another drawn clip, under another name.)"""
    from PIL import Image
    clip = clip or PlantedClip(n1=24, seen=range(1, 25))
    src = Path(td) / f"src-{name}"
    src.mkdir()
    for n in range(clip.n0, clip.n1 + 1):
        Image.fromarray(np.clip(clip.grey(n), 0, 255).astype(np.uint8)).save(src / f"f{n:05d}.png")
    video = Path(td) / f"{name}.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-framerate", "30000/1001", "-start_number", "1", "-i", str(src / "f%05d.png"),
                    "-c:v", "ffv1", "-pix_fmt", "gray", str(video)], check=True)
    return clip, video


# ---------------------------------------------------------------- looking
def drive_looking(clip, video, td):
    print("\nlook: seeing the clip with no window")
    case, work = Path(td) / "case", Path(td) / "frames"
    # frames 1-12: the object is 41 px a frame and has left the frame by 13, after which every frame is the same
    rc, out, err = mcdonald("look", video, "--n0", 1, "--n1", 12, "--out", case, "--workdir", work, "--tiles", 6, "--json")
    d = as_json(out)
    check(rc == 0 and d is not None and set(d) == ENVELOPE, "--json is one object, alone on stdout, in the envelope every command prints",
          f"exit {rc}; {sorted(set(d or {}) ^ ENVELOPE) or 'every key'}")
    if not d:
        print(err[-600:])
        return None
    sheet, shown = Path(d["files"][0]), d["results"]["frames_shown"]
    check(sheet.exists() and shown == look.overview_frames(1, 12, 6) and not any(work.glob("*.png")),
          "the overview is written without extracting the clip", f"frames {shown}")
    # are they the frames they say? Each tile against the true frame of that number, and of its neighbours
    from PIL import Image
    tiles, width = np.asarray(Image.open(sheet).convert("L"), float), 384
    th = int(round(width * clip.H / clip.W / 2)) * 2
    wrong = []
    for i, n in enumerate(shown):
        tile = tiles[i // 8 * (th + 26):i // 8 * (th + 26) + th, i % 8 * width:(i % 8 + 1) * width]

        def off(k):
            true = np.asarray(Image.fromarray(np.clip(clip.grey(k), 0, 255).astype(np.uint8)).resize((width, th), Image.LANCZOS), float)
            return np.abs(tile - true).mean()
        if min((k for k in (n - 1, n, n + 1) if 1 <= k <= 12), key=off) != n:
            wrong.append(n)
    check(not wrong, "and each tile is the frame its label says, not a neighbour: ffmpeg selects by number", f"wrong: {wrong}" if wrong else "")

    n = 5
    rc, out, err = mcdonald("look", video, "--frame", n, "--size", 21, "--n0", 1, "--n1", 24, "--at", "244,104",
                            "--out", case, "--workdir", work, "--json")
    d = as_json(out)
    ok = check(rc == 0 and d is not None and len(d["files"]) == 3 and all(Path(f).exists() for f in d["files"]),
               "--frame writes the frame, a sheet of its candidates enlarged, and with --at the loupe", f"exit {rc}")
    if not ok:
        print(err[-600:])
        return None
    cands = d["results"]["candidates"]
    near = min(cands, key=lambda c: np.hypot(c["x"] - clip.truth(n)[0], c["y"] - clip.truth(n)[1]))
    dist = float(np.hypot(near["x"] - clip.truth(n)[0], near["y"] - clip.truth(n)[1]))
    check(dist < 1.5 and [c["rank"] for c in cands] == list(range(1, len(cands) + 1)),
          "the candidates are numbers as well as rings, and one of them is the planted object",
          f"#{near['rank']} of {len(cands)}, {dist:.2f} px from it")
    check(near["rank"] != 1, "and it is not the strongest: the decoy is, which is why choosing is a judgment and not a sort",
          f"#1 is at ({cands[0]['x']:.0f}, {cands[0]['y']:.0f}); the decoy is at {clip.DECOY}")
    check(Image.open(d["files"][0]).size == (clip.W, clip.H), "the frame is written at its own size: a position in the file is a position in the clip")
    return near


def test_a_position_read_off_the_loupe_is_a_position_in_the_clip():
    """The half-pixel question, asked of `look`'s enlarged view as test_gui asks it of the
    windows: one red pixel, and the red block has to be centred on its coordinates."""
    print("\nlook: pixel centres at integers, in the enlarged view too")

    class OneRed:
        W, H, n0, n1, fps = 200, 120, 1, 1, 30.0
        RED = (57, 43)

        def rgb(self, n):
            a = np.full((self.H, self.W, 3), 90, np.float32)
            a[self.RED[1], self.RED[0]] = (255, 0, 0)
            return a
    clip, zoom, box = OneRed(), 6, 96
    x, y = clip.RED
    for at in ((x, y), (x + 7.4, y - 11.2), (20.0, 10.0)):    # centred on it, off to one side, and hanging off the frame's corner
        tile = np.asarray(look.crop_view(clip, 1, at[0], at[1], box=box, zoom=zoom))
        x0, y0 = int(round(at[0])) - box // 2, int(round(at[1])) - box // 2

        def red(dx, dy):
            px, py = (x + dx - x0 + 0.5) * zoom - 0.5, (y + dy - y0 + 0.5) * zoom - 0.5
            r, g, b = tile[int(round(py)), int(round(px))][:3]
            return r > 200 and g < 60 and b < 60
        check(red(0, 0) and all(red(dx, dy) for dx in (-0.4, 0.4) for dy in (-0.4, 0.4))
              and not any(red(dx, dy) for dx, dy in ((-0.6, 0), (0.6, 0), (0, -0.6), (0, 0.6))),
              f"viewed about ({at[0]:g}, {at[1]:g}): red at the pixel's coordinates and 0.4 px either side, not at 0.6")


def test_the_contact_strip_draws_a_mark_where_it_is():
    """The same half-pixel question of the contact strip `mark` saves: the cross drawn for a mark on
    the red pixel must be centred on the red block. Until 2026-09-23 it was drawn a third of a pixel
    up and left of it at the strip's 3x."""
    print("\nmark: the contact strip's cross on the pixel it marks")
    from mcdonald import mark as M

    class OneRed:
        W, H, n0, n1, fps = 200, 120, 1, 1, 30.0
        RED = (57, 43)

        def rgb(self, n):
            a = np.full((self.H, self.W, 3), 90, np.float32)
            a[self.RED[1], self.RED[0]] = (255, 0, 0)
            return a
    clip = OneRed()
    ms = M.MarkSet("red", "red.mp4", clip.fps)
    ms.marks.setdefault("object", {})[1] = (float(clip.RED[0]), float(clip.RED[1]))
    with tempfile.TemporaryDirectory(prefix="mcdonald-strip-") as td:
        from PIL import Image
        a = np.asarray(Image.open(M.contact_strip(clip, ms, f"{td}/strip.png", box=90, zoom=3)).convert("RGB")).astype(int)
    red = np.argwhere((a[:, :, 0] > 200) & (a[:, :, 1] < 60) & (a[:, :, 2] < 60))
    cy, cx = red.mean(0)
    arms = np.argwhere((np.abs(a - np.array([int(M.COLOURS[0][i:i + 2], 16) for i in (1, 3, 5)])).sum(2) < 30))
    ay, ax = arms.mean(0) if len(arms) else (np.nan, np.nan)
    check(len(arms) and abs(ax - cx) < 0.6 and abs(ay - cy) < 0.6,
          "the cross is centred on the red block, not a third of a pixel up and left of it", f"cross ({ax:.2f}, {ay:.2f}), red ({cx:.2f}, {cy:.2f})")


# ---------------------------------------------------------------- marking and linking
def drive_marking(clip, video, td, found):
    print("\nmark --set --no-window: placing marks with no click, and linking from them")
    case, work = Path(td) / "case", Path(td) / "frames"
    a, b = 2, 6
    # as an agent would: the detector's position on one frame, a position read off the frame on the other
    sets = [f"object@{a}={clip.truth(a)[0] + 0.8:.1f},{clip.truth(a)[1] - 0.6:.1f}",
            f"object@{b}={clip.truth(b)[0] - 0.5:.1f},{clip.truth(b)[1] + 0.7:.1f}"]
    why = "the disc that moves: candidate 2 of 3 at 21 px on frame 5, not the brighter one, which never moves"
    rc, out, err = mcdonald("mark", video, "--no-window", "--link", "--json", "--n0", 1, "--n1", 24, "--out", case,
                            "--workdir", work, "--set", sets[0], "--set", sets[1], "--why", why)
    d = as_json(out)
    ok = check(rc == 0 and d is not None and set(d) == ENVELOPE and d["exit"] == 0 and d["error"] is None,
               "it exits 0 with the envelope, and nothing else on stdout", f"exit {rc}")
    if not ok:
        if d is None:
            said_instead("mark --set (two marks on the object) --link --json", rc, out, err)
        else:
            print(err[-800:])
        return
    names = {Path(f).name for f in d["files"]}
    check(names == {"planted_marks.json", "planted_marks.csv", "planted_marks.png", "planted_autotrack.csv", "planted_autotrack_strip.png"}
          and all(Path(f).exists() for f in d["files"]), "it writes what the window's 's' writes: marks, CSV, contact strip, and the automatic track with its strip",
          ", ".join(sorted(names)))
    v = d["results"]["velocity_px_per_frame"]
    check(v is not None and np.allclose(v, clip.V, atol=0.5), "two marks give the velocity", f"{v} for {clip.V}")

    # whose marks they are
    ms = mark.MarkSet("planted", video, clip.fps).load(case / "planted_marks.json")
    check(all(m["placed_by"] == "agent" and m["how"] == f"agent: {why}" for m in d["results"]["marks"]["object"].values()),
          "the marks are recorded as an agent's, with what it chose and why")
    check(ms.by_hand() == {} and set(ms.not_by_hand()) == {a, b} and ms.kind("object", a) == "agent",
          "and never pass for hand marks: by_hand() has none of them")
    rows = (case / "planted_marks.csv").read_text(encoding="utf-8").splitlines()
    head = [ln for ln in (case / "planted_autotrack.csv").read_text(encoding="utf-8").splitlines() if ln.startswith("#")]
    check("2 of 2 are NOT hand positions" in rows[1] and "agent's judgment" in rows[1] and not rows[0].startswith("# hand marks")
          and [ln for ln in head if "NOT placed by a hand" in ln and why in ln] == [
              f"# the marks on frames {a}, {b} were NOT placed by a hand on the frame -- agent: {why}"] and "linked from marks" in head[0],
          "the marks CSV and the automatic track's header both say so, with the reason -- once, not once per mark")
    by_hand = mark.MarkSet("planted", video, clip.fps)
    for n, (x, y) in ms.marks["object"].items():
        by_hand.add("object", n, x, y)
    saved = json.loads((case / "planted_marks.json").read_text(encoding="utf-8"))
    check(saved["classes"] == by_hand.to_dict()["classes"] and set(saved) - set(by_hand.to_dict()) == {"how"},
          "otherwise it is the file a window saves from the same marks: only `how` is added")

    # the link, as fields
    L = d["results"]["link"]["object"]
    track = vf.read_track(case / "planted_autotrack.csv")
    worst = max(np.hypot(x - clip.truth(n)[0], y - clip.truth(n)[1]) for n, (x, y) in track.items())
    size = L["detector"]["size_px"]                  # the detector closes a border of 1.5 sizes, at the scale it chose
    on_frame = [n for n in range(1, 25) if clip.truth(n)[0] < clip.W - int(1.5 * size)]
    check(L["frames_linked"] == len(track) and sorted(track) == on_frame and worst < 1.5,
          "the link follows the planted object for as long as it is in the frame, and not the brighter decoy",
          f"frames {min(track)}-{max(track)}, worst {worst:.2f} px from the truth")
    check(L["concerns"] == [] and L["disputed_frames"] == [] and all(v is not None and v < 2 for v in L["px_from_each_mark"].values()),
          "a link with nothing wrong with it has no concerns", L["summary"][:70])
    check(any("strip" in n for n in d["needs"]), "and still says what it cannot know: that the marks were on the object -- look at the strip")

    # a link that should worry whoever reads it says so in a field, not only in prose
    rc, out, err = mcdonald("mark", video, "--no-window", "--link", "--json", "--n0", 1, "--n1", 24, "--out", Path(td) / "case2",
                            "--workdir", work, "--set", sets[0], "--set", f"object@{b}={clip.DECOY[0]},{clip.DECOY[1]}")
    d2 = as_json(out)
    if d2 is None:
        said_instead("mark --set (one mark on the object, one on the decoy) --link --json", rc, out, err)
    L2 = ((d2 or {}).get("results", {}).get("link") or {}).get("object", {})
    check(d2 is not None and (L2.get("concerns") or d2["exit"] == 5), "marks that are not on one thing give a link with concerns, or none at all",
          "; ".join(L2.get("concerns", []))[:110] or (f"no JSON on stdout: exit {rc}" if d2 is None else str(d2.get("error"))))
    check(d2 is not None and any("no --why" in n for n in d2["notes"]), "and marks set without --why are told that the record has no reason in it")
    return case


def drive_the_report(video, td, case):
    print("\nrun --marks: a report built on an agent's marks says so on its face")
    rc, out, err = mcdonald("run", video, "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 24, "--out", case,
                            "--workdir", Path(td) / "frames", "--only", "ingest,track,verify,kinematics,report", "--json")
    d = as_json(out)
    ok = check(rc == 0 and d is not None and set(d) == ENVELOPE and d["command"] == "run", "run --json prints the case in the same envelope", f"exit {rc}")
    if not ok:
        print(err[-800:])
        return
    md = (case / "planted_case.md").read_text(encoding="utf-8")
    top = md[:md.index("## Measurements")]
    marks = md[md.index("## Where the marks came from"):]
    check("decided by an agent" not in top and "decided by an agent, not by a person" in marks
          and "reason: “the disc that moves" in marks and "agent: the disc that moves" in marks,
          "the report says who identified the object, with the reason given and each mark's record, under Where the marks "
          "came from (folded; Jacob, 2026-09-24: not at the top)")
    check(d["results"]["identified_by"]["not_by_hand"] and json.loads((case / "planted_case.json").read_text(encoding="utf-8"))["identified_by"],
          "and so do the JSON on stdout and the case file")
    con = d["results"].get("conclusion") or {}
    check(set(con) == {"label", "headline", "in_short"} and md.index("## Conclusion") < md.index("## Summary of variables")
          and f"**{con['label']}.** {con['headline']}" in md,
          "the report leads with its conclusion, which the envelope carries as a label and a headline", f"{con.get('label')}: {con.get('headline', '')[:80]}")
    from mcdonald import report as report_
    check(con["in_short"] and not report_.short_breaks(con["in_short"]) and len(con["in_short"]) < len(con["headline"]),
          "and in one short sentence, as the window's card says it under the label (`in_short`; Jacob, 2026-11-23)", con.get("in_short", ""))
    check(any("kinematics" in k for k in d["results"]["stages"]) and isinstance(d["no_power"], list),
          "the stages' results are fields, with what had no power beside them", ", ".join(d["results"]["stages"]))

    print("\nreport: the case read back from its file, and the track sheet looked at afterwards")
    unchecked = lambda text: "\n".join(x for x in text.splitlines() if not x.startswith(("| Has a person checked", "*How sure:")))   # the checklist's
    # last row changes, and how sure the conclusion is (S17): the look takes away its risk of bias
    before = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))
    check("provisional" in md, "run without --i-looked calls the object measurements provisional")
    rc, out, err = mcdonald("report", case / "planted_case.json", "--i-looked", "--json")
    r = as_json(out)
    md2 = (case / "planted_case.md").read_text(encoding="utf-8")
    after = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))
    check(rc == 0 and r is not None and set(r) == ENVELOPE and "provisional" not in md2 and "looked at afterwards" in md2
          and after["stages"]["verify"]["fields"]["reviewed"] is True
          and after["stages"]["kinematics"]["fields"] == before["stages"]["kinematics"]["fields"]
          and unchecked(md2[:md2.index("## Missing quantities")]) == unchecked(md[:md.index("## Missing quantities")]).replace(f"> {SHEET}\n\n", "")
          and "| **Not yet** | until then" in md and "| **Yes** | the track sheet was looked at" in md2
          and "Nobody has said they looked at the track sheet" in md and "Nobody has said they looked" not in md2
          and r["results"]["grade"]["downgrades"] < d["results"]["grade"]["downgrades"]
          and [x["key"] for x in r["results"]["reasons"]] == [x["key"] for x in d["results"]["reasons"]]
          and [x for x in md[md.index("## Missing quantities"):md.index("## Measurements")].splitlines()
               if x not in md2[md2.index("## Missing quantities"):md2.index("## Measurements")].splitlines()]
          == [f"- **{SHEET_NEEDED}** (verify)"]
          and any(c.startswith("mcdonald report") for c in after["commands"]),
          "report --i-looked: the sheet is recorded as looked at and the report written again -- nothing measured, the agent's "
          "identification still on its face, and the command in Reproduce", f"exit {rc}; {err[-160:]}")
    rc, out, err = mcdonald("report", case / "planted_case.json")
    check(rc == 0 and (case / "planted_case.md").read_text(encoding="utf-8") == md2, "and report alone writes the same report from the case file")
    check(md2.split("\n")[2].startswith("**Segment:** 0:00.00 to 0:00.77 of the video, 0.8 s (frames 1–24)"),
          "the report says the segment of the video it is about, in the video's time (a tester, 2026-10-19)", md2.split("\n")[2][:90])
    rc, out, err = mcdonald("report", case / "planted_case.json", "--pdf", "--json")
    r = as_json(out)
    pdf = case / "planted_report.pdf"
    check(rc == 0 and r is not None and pdf.exists() and pdf.read_bytes()[:5] == b"%PDF-" and pdf.stat().st_size > 20000
          and str(pdf) in r["files"] and (case / "planted_case.md").read_text(encoding="utf-8") == md2,
          "report --pdf: the whole report as one PDF beside the case, its pictures in it, to keep or send (a tester, 2026-10-18: "
          "no button to download the report)", f"exit {rc}; {pdf.stat().st_size if pdf.exists() else 0} bytes; {err.strip()[-120:]}")
    return d


def drive_known_afterwards(video, td, case):
    """Something learned after the measuring -- the field of view, the range, a thing of known size -- given to the
    case with `report` (Jacob, 2026-10-09: "prompt the user to ask if any additional quantities are known"): the
    speed worked out again from the case's track, nothing else measured again, and the numbers the ones `run` gives
    when it is told the same from the start, to the last digit."""
    print("\nreport --fov --range: what is known afterwards, given to a case already measured")
    frames, mine = Path(td) / "frames", Path(td) / "known-afterwards"      # a case of its own: others reuse `case`'s folder
    rc, out, err = mcdonald("run", video, "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 24, "--out", mine,
                            "--workdir", frames, "--only", "ingest,track,verify,kinematics,report", "--i-looked", "--json")
    js = mine / "planted_case.json"
    if not check(rc == 0 and js.exists(), "a case measured with nothing known of the video", err[-200:]):
        return
    before = json.loads(js.read_text(encoding="utf-8"))
    rc, out, err = mcdonald("report", js, "--fov", 30, "--range", 8046.72, "--workdir", frames, "--json")
    r = as_json(out)
    after = json.loads(js.read_text(encoding="utf-8"))
    ok = check(rc == 0 and r is not None and set(r) == ENVELOPE and r["inputs"]["known"] == {"fov": 30.0, "range_m": 8046.72}
               and after["stages"]["kinematics"]["fields"]["relative_speed_m_per_s"] is not None
               and before["stages"]["kinematics"]["fields"]["relative_speed_m_per_s"] is None,
               "report --fov --range: the case is worked out again with them, and now has a speed, and stdout is the envelope "
               "alone (the figures drawn again say where they went on stderr)", f"exit {rc}; stdout {out[:80]!r}; {err[-120:]}")
    if not ok:
        return
    fresh = Path(td) / "known-from-the-start"
    rc, out, err = mcdonald("run", video, "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 24, "--out", fresh,
                            "--workdir", frames, "--only", "ingest,track,verify,scale,kinematics,report", "--i-looked",
                            "--fov", 30, "--range", 8046.72, "--json")
    d = as_json(out)
    them = json.loads((fresh / "planted_case.json").read_text(encoding="utf-8")) if rc == 0 else {"stages": {}}
    part = lambda md, a, b: md[md.index(a):md.index(b)]
    md, md_fresh = (mine / "planted_case.md").read_text(encoding="utf-8"), (fresh / "planted_case.md").read_text(encoding="utf-8")
    check(d is not None and all(after["stages"][n]["fields"] == them["stages"][n]["fields"] for n in ("scale", "kinematics"))
          and list(after["stages"]) == list(them["stages"]) and r["results"]["conclusion"] == d["results"]["conclusion"]
          and part(md, "## Conclusion", "## Figures") == part(md_fresh, "## Conclusion", "## Figures"),
          "and its numbers are the ones `run --fov --range` gives from the start, to the last digit: the scale and the speed, "
          "the conclusion, the summary of variables and what is missing", r["results"]["conclusion"]["headline"][:90])
    check(all(after["stages"][n] == before["stages"][n] for n in before["stages"] if n not in ("ingest", "kinematics", "scale"))
          and {k: v for k, v in after["stages"]["ingest"]["fields"].items() if k != "known"}
          == {k: v for k, v in before["stages"]["ingest"]["fields"].items() if k != "known"}
          and after["stages"]["ingest"]["fields"]["known"] == {"fov": 30.0, "range_m": 8046.72}
          and after["commands"][-1] == f"mcdonald report {shlex.quote(str(js))} --fov 30 --range 8046.72",   # quoted as written (RUNNER~1)
          "nothing else in the case changed; it keeps what it was told, and the command is in Reproduce", after["commands"][-1])
    rc, out, err = mcdonald("report", js, "--forget", "range", "--workdir", frames, "--json")
    r = as_json(out)
    gone = json.loads(js.read_text(encoding="utf-8"))
    check(rc == 0 and r is not None and gone["stages"]["ingest"]["fields"]["known"] == {"fov": 30.0}
          and gone["stages"]["kinematics"]["fields"]["relative_speed_m_per_s"] is None
          and gone["stages"]["scale"]["fields"] == after["stages"]["scale"]["fields"]
          and r["results"]["conclusion"]["label"] == "Indeterminate, range needed",
          "report --forget range: the range is taken away and the speed with it; the field of view stays, and the label "
          "says a range is needed",
          r["results"]["conclusion"]["label"] if r else err[-200:])
    # a limit where the range was a value (2026-10-30): the same path, the number read as "at most"
    rc, out, err = mcdonald("report", js, "--range-max", 8046.72, "--workdir", frames, "--json")
    r = as_json(out)
    top = json.loads(js.read_text(encoding="utf-8"))
    kf = top["stages"]["kinematics"]["fields"]
    ok = check(rc == 0 and r is not None and r["inputs"]["known"] == {"range_max_m": 8046.72}
               and top["stages"]["ingest"]["fields"]["known"] == {"fov": 30.0, "range_max_m": 8046.72}
               and kf["upper_bound_m_per_s"] >= after["stages"]["kinematics"]["fields"]["lower_bound_m_per_s"]
               and kf["relative_speed_m_per_s"] is None and kf["lower_bound_m_per_s"] is None
               and "at most" in r["results"]["conclusion"]["headline"]
               and any(x["symbol"] == "R" and x["status"] == "bounded" for x in top["ledger"]),
               "report --range-max: the speed across the line of sight at that range, as the most it can be; R bounded, and "
               "no speed", r["results"]["conclusion"]["headline"][:110] if r else err[-200:])
    if ok:
        fresh = Path(td) / "limit-from-the-start"
        rc, out, err = mcdonald("run", video, "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 24, "--out", fresh,
                                "--workdir", frames, "--only", "ingest,track,verify,scale,kinematics,report", "--i-looked",
                                "--fov", 30, "--range-max", 8046.72, "--json")
        them = json.loads((fresh / "planted_case.json").read_text(encoding="utf-8")) if rc == 0 else {"stages": {}}
        check(all(top["stages"][n]["fields"] == them["stages"].get(n, {}).get("fields") for n in ("scale", "kinematics"))
              and any(c.endswith("--range-max 8046.72") or "--range-max 8046.72 " in c for c in them.get("commands", [])),
              "and `run --range-max` from the start gives the same, to the last digit, and its command says so",
              err[-200:] if rc else "")
        rc, out, err = mcdonald("report", js, "--range", 5000)
        rc2, out2, err2 = mcdonald("report", js, "--forget", "range-max", "--workdir", frames, "--json")
        r = as_json(out2)
        gone = json.loads(js.read_text(encoding="utf-8"))
        check(rc != 0 and "give one of them" in err and rc2 == 0 and gone["stages"]["ingest"]["fields"]["known"] == {"fov": 30.0}
              and gone["stages"]["kinematics"]["fields"]["upper_bound_m_per_s"] is None
              and r["results"]["conclusion"]["label"] == "Indeterminate, range needed",
              "a range and a limit together are refused in one sentence, and --forget range-max takes the limit away", err.strip()[-90:])
    # the picture's stretch, given afterwards (2026-11-02, method section 40): k up the picture, a k across, and the turn rate from
    # the track's own direction, in square pixels along it; `run` told the same from the start gives the same
    rc, out, err = mcdonald("report", js, "--pixel-aspect", "1.5,symbols", "--workdir", frames, "--json")
    r = as_json(out)
    st = json.loads(js.read_text(encoding="utf-8"))
    sf, kf = st["stages"]["scale"]["fields"], st["stages"]["kinematics"]["fields"]
    fit = kf.get("fit") or {}
    along = float(np.hypot(fit.get("vx", 0) / 1.5, fit.get("vy", 0)) / np.hypot(fit.get("vx", 0), fit.get("vy", 1)))
    ok = check(rc == 0 and r is not None and st["stages"]["ingest"]["fields"]["known"].get("pixel_aspect") == "1.5,symbols"
               and sf.get("pixel_aspect") == 1.5 and sf.get("pixel_aspect_from") == "given, read from the display's symbols"
               and abs(sf.get("k_x_px_per_rad", 0) - 1.5 * sf["k_px_per_rad"]) < 1e-9 and abs(kf.get("square_per_px", 0) - along) < 1e-9
               and abs(kf["omega_rad_per_s"] - kf["v_px_per_s"] * along / sf["k_px_per_rad"]) < 1e-9
               and any(x["symbol"] == "k" and "across" in (x["value"] or "") for x in st["ledger"])
               and "wider than tall" in r["results"]["conclusion"]["headline"],
               "report --pixel-aspect: the case keeps it with where it was read, k is up the picture and a k across, the turn rate "
               "is from the track's own direction in square pixels, and the first line says the picture is stretched",
               r["results"]["conclusion"]["headline"][:100] if r else err[-200:])
    if ok:
        fresh = Path(td) / "stretch-from-the-start"
        rc, out, err = mcdonald("run", video, "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 24, "--out", fresh,
                                "--workdir", frames, "--only", "ingest,track,verify,scale,kinematics,report", "--i-looked",
                                "--fov", 30, "--pixel-aspect", "1.5,symbols", "--json")
        them = json.loads((fresh / "planted_case.json").read_text(encoding="utf-8")) if rc == 0 else {"stages": {}}
        check(rc == 0 and all(st["stages"][n]["fields"] == them["stages"][n]["fields"] for n in ("scale", "kinematics"))
              and as_json(out)["results"]["conclusion"] == r["results"]["conclusion"],
              "and `run --fov --pixel-aspect` from the start gives the same scale, speed and conclusion, to the last digit", err[-200:] if rc else "")
        run_cmd = next((c for c in them.get("commands", []) if c.startswith("mcdonald run ")), "")
        check("--pixel-aspect 1.5,symbols" in run_cmd and "--fov 30" in run_cmd,
              "and the report's Reproduce line carries --pixel-aspect, so that `share rerun` measures the case again with the stretch "
              "(the remade PR113 of 2026-11-02 did not rerun to its numbers without it)", run_cmd[-160:])
        rc, out, err = mcdonald("report", js, "--forget", "pixel-aspect", "--workdir", frames, "--json")
        gone = json.loads(js.read_text(encoding="utf-8"))
        check(rc == 0 and "pixel_aspect" not in gone["stages"]["ingest"]["fields"]["known"]
              and "pixel_aspect" not in gone["stages"]["scale"]["fields"] and "square_per_px" not in gone["stages"]["kinematics"]["fields"]
              and gone["stages"]["scale"]["fields"] == after["stages"]["scale"]["fields"],
              "--forget pixel-aspect takes the stretch away, and the scale is what it was before it", err[-200:] if rc else "")
    rc, out, err = mcdonald("report", js, "--fov", 20, "--forget", "fov")
    rc2, out2, err2 = mcdonald("report", js, "--diameter", 9)
    check(rc == 2 and "--forget fov and --fov" in err and rc2 == 2 and "--diameter" in err2,
          "asked to give and forget the same thing, or given what changes more than the speed, it says so and changes nothing",
          err.strip().splitlines()[-1][:90] if err.strip() else "")
    rc, out, err = mcdonald("report", "--help")
    check(rc == 0 and all(f"--{f}" in out for f in ("fov", "range", "range-max", "ref-px", "ref-m", "range-ratio", "graticule", "size-px",
                                                     "pixel-aspect", "ground-speed", "own-ship", "line-of-sight", "still-camera",
                                                     "forget")),
          "report --help lists what can be given afterwards: run's options that change only the speed's arithmetic")


def drive_still_camera(video, td, case):
    """KN1 (D1; method section 131): "the camera stood still", a yes said by the flag alone. Given afterwards (`report
    --still-camera`) the case is worked out again on that word, as `run --still-camera` works it out from the start, to the
    last digit; `--forget still-camera` takes it away again; beside the aircraft's speed it is refused in one sentence."""
    print("\nreport --still-camera: the camera stood still, given to a case already measured")
    frames, mine = Path(td) / "frames", Path(td) / "still-afterwards"
    only = "ingest,track,verify,kinematics,report"
    rc, out, err = mcdonald("run", video, "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 24, "--out", mine,
                            "--workdir", frames, "--only", only, "--i-looked", "--json")
    js = mine / "planted_case.json"
    if not check(rc == 0 and js.exists(), "a case measured with nothing said of the camera", err[-200:]):
        return
    before = json.loads(js.read_text(encoding="utf-8"))
    rc, out, err = mcdonald("report", js, "--still-camera", "--workdir", frames, "--json")
    r = as_json(out)
    after = json.loads(js.read_text(encoding="utf-8"))
    kf = after["stages"]["kinematics"]["fields"]
    v_own = lambda c: next(x for x in c["ledger"] if x["symbol"] == "v_own")
    ok = check(rc == 0 and r is not None and r["inputs"]["known"] == {"still_camera": True}
               and after["stages"]["ingest"]["fields"]["known"] == {"still_camera": True}
               and kf.get("still_camera", {}).get("given") and not kf["still_camera"].get("contradicts")
               and "still_camera" not in before["stages"]["kinematics"]["fields"]
               and v_own(before)["status"] == "missing" and v_own(after)["status"] == "constrained" and v_own(after)["value"] == "0 m/s"
               and after["commands"][-1] == f"mcdonald report {shlex.quote(str(js))} --still-camera",
               "report --still-camera: worked out again on the word, the camera's speed 0 in the four unknowns, and the flag alone "
               "in Reproduce", (after["commands"][-1] if rc == 0 else err[-200:]))
    if not ok:
        return
    fresh = Path(td) / "still-from-the-start"
    rc, out, err = mcdonald("run", video, "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 24, "--out", fresh,
                            "--workdir", frames, "--only", only, "--i-looked", "--still-camera", "--json")
    d = as_json(out)
    them = json.loads((fresh / "planted_case.json").read_text(encoding="utf-8")) if rc == 0 else {"stages": {}, "commands": []}
    check(d is not None and after["stages"]["kinematics"]["fields"] == them["stages"]["kinematics"]["fields"]
          and r["results"]["conclusion"] == d["results"]["conclusion"] and r["results"]["checklist"] == d["results"]["checklist"]
          and any(c.startswith("mcdonald run ") and " --still-camera" in c for c in them["commands"]),
          "and `run --still-camera` from the start gives the same, to the last digit, its command saying so", err[-200:] if rc else "")
    rc, out, err = mcdonald("report", js, "--forget", "still-camera", "--workdir", frames, "--json")
    gone = json.loads(js.read_text(encoding="utf-8"))
    check(rc == 0 and gone["stages"]["ingest"]["fields"]["known"] == {}
          and gone["stages"]["kinematics"]["fields"] == before["stages"]["kinematics"]["fields"] and v_own(gone)["status"] == "missing",
          "report --forget still-camera: taken away, and the stage is what it was before it, to the last digit", err[-200:] if rc else "")
    rc, out, err = mcdonald("run", video, "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 24, "--out", Path(td) / "refused",
                            "--workdir", frames, "--only", only, "--still-camera", "--own-ship", "180kt")
    check(rc == 2 and "--still-camera" in err and "give one of them" in err,
          "beside the aircraft's speed it is refused before anything is measured, in one sentence", err.strip()[-110:])
    rc, out, err = mcdonald("run", "--help")
    check(rc == 0 and "--still-camera" in out and "tripod" in " ".join(out.split()), "run --help says what it means")


def drive_proposing(clip, video, td):
    """`look --propose`: the window's Find the object, for something that cannot click."""
    print("\nlook --propose: what moves against the background, to say yes or no to")
    case = Path(td) / "proposing"
    rc, out, err = mcdonald("look", video, "--n0", 1, "--n1", 24, "--propose", "--procs", 2, "--out", case, "--workdir", Path(td) / "frames", "--json")
    d = as_json(out)
    ok = check(rc == 0 and d is not None and set(d) == ENVELOPE and d["results"]["proposals"], "the same envelope, with the proposals as fields", f"exit {rc}")
    if not ok:
        print(err[-800:])
        return
    first = d["results"]["proposals"][0]
    far = max(np.hypot(x - clip.truth(int(n))[0], y - clip.truth(int(n))[1]) for n, (x, y) in first["track"].items())
    check(first["rank"] == 1 and far < 3.0 and not first["dark"] and abs(first["against_background_px_per_frame"] - np.hypot(41, 6)) < 1.5,
          "the first is the planted disc -- not the brighter one that never moves, which is no proposal at all", f"worst {far:.1f} px; {first['says']}")
    check(first["background_all_round"] > 0.5, "and says how much of the way round it the frame shows background: a spot, not an edge",
          str(first["background_all_round"]))
    rc2, out2, _ = mcdonald("look", video, "--n0", 1, "--n1", 24, "--propose", "--more", "--procs", 2, "--out", case,
                            "--workdir", Path(td) / "frames", "--json")
    more = json.loads(out2)["results"]["proposals"] if rc2 == 0 else []
    check(rc2 == 0 and len(more) >= len(d["results"]["proposals"]) and more[0]["track"] == first["track"],
          "--more lists everything that was kept, best first, as the window's Show more does", f"{len(d['results']['proposals'])} rows, {len(more)} with --more")
    check(Path(d["files"][0]).exists() and "proposals" in Path(d["files"][0]).name and any("judgment" in n for n in d["needs"]),
          "a sheet of strips is written to be looked at, and `needs` says the choice is the looker's")
    check(first["to_accept"].startswith("mcdonald mark ") and "--no-window --link" in first["to_accept"] and "--why" in first["to_accept"]
          and all(f"object@{n}=" in first["to_accept"] for n in first["mark_at"]),
          "each proposal comes with the command that takes it: marks at its seeds, and a --why to be finished by whoever looked")
    sets = [a for n, (x, y) in first["mark_at"].items() for a in ("--set", f"object@{n}={x},{y}")]
    rc, out, err = mcdonald("mark", video, "--no-window", "--link", "--n0", 1, "--n1", 24, "--out", case, "--workdir", Path(td) / "frames",
                            *sets, "--why", "proposal 1: I looked at its strip; the disc that moves", "--json")
    m = as_json(out)
    link = ((m or {}).get("results", {}).get("link") or {}).get("object", {})
    check(rc == 0 and link.get("frames_linked", 0) >= 10 and not link.get("concerns")
          and all(v["placed_by"] == "agent" for v in m["results"]["marks"]["object"].values()),
          "taken that way, the marks are the agent's, and the link from them has no concerns", link.get("summary", str((m or {}).get("error")))[:100])
    rc, out, err = mcdonald("look", video, "--n0", 14, "--n1", 24, "--propose", "--procs", 2, "--out", case, "--workdir", Path(td) / "frames", "--json")
    d = as_json(out)
    check(rc == 5 and d is not None and d["exit"] == 5 and not d["results"]["proposals"] and d["no_power"],
          "5: where nothing moves -- the disc has left the frame -- there is no proposal, and that is said, not an empty sheet", str((d or {}).get("error"))[:90])


# ---------------------------------------------------------------- failing
def drive_failing(video, td):
    print("\nexit codes: an expected failure is told apart from a bug")
    rc, out, err = mcdonald("nonsense")
    check(rc == 2 and "unknown command" in err, "2: an unknown command")
    rc, out, err = mcdonald("--help")
    check(rc == 0 and "exit codes" in out and all(f"\n  {k}  " in out for k in range(6)), "`mcdonald --help` lists what each code means")
    rc, bare, err = mcdonald()
    check(rc == 0 and bare == out and "mcdonald-gui" in "".join(bare.splitlines(True)[:4]),
          "`mcdonald` alone is the same help, and says first that `mcdonald-gui` is the graphical interface")
    from mcdonald import readme_cli
    root = Path(__file__).resolve().parent.parent
    printed = {n: mcdonald("readme", *([] if n == "technical" else [n])) for n in readme_cli.DOCS}
    check(all(rc == 0 and (root / readme_cli.REPO[n]).read_text(encoding="utf-8") in out for n, (rc, out, _) in printed.items()),
          "`mcdonald readme` prints the technical README, and `readme method|agents|install` the documents it names",
          ", ".join(f"{n} {len(out.splitlines())} lines" for n, (_, out, _) in printed.items()))
    import ast
    built = next(ast.literal_eval(n.value) for n in ast.parse((root / "setup.py").read_text(encoding="utf-8")).body
                 if isinstance(n, ast.Assign) and n.targets[0].id == "DOCS")
    manifest = (root / "MANIFEST.in").read_text(encoding="utf-8").split()
    check(sorted(built) == sorted(readme_cli.REPO.values()) and all(d in manifest for d in built),
          "and the build copies exactly those into the package (setup.py), from a source archive too (MANIFEST.in)")
    rc, out, err = mcdonald("mark", video, "--no-window", "--set", "object@2=nowhere", "--out", Path(td) / "c3")
    check(rc == 2 and "CLASS@FRAME=X,Y" in err, "2: a --set that cannot be read, with the form it should take", err.strip()[-70:])
    rc, out, err = mcdonald("mark", video, "--no-window", "--set", "object@2=9000,10", "--out", Path(td) / "c3")
    check(rc == 2 and "not on it" in err, "2: a mark that is not on the clip")
    rc, out, err = mcdonald("look", Path(td) / "no-such-clip.mp4", "--json")
    d = as_json(out)
    check(rc == 4 and d is not None and d["exit"] == 4 and "no such file" in d["error"] and "Traceback" not in err,
          "4: a clip that is not there -- and with --json the sentence is in the envelope")
    rc, out, err = mcdonald("look", Path(__file__))
    check(rc == 4 and "is not a video ffmpeg can read" in err and "Traceback" not in err, "4: a file that is not a video")
    rc, out, err = mcdonald("mark", video, "--no-window", "--out", Path(td) / "c4")
    check(rc == 5 and "there are no marks" in err, "5: nothing to work on -- no marks")
    rc, out, err = mcdonald("mark", video, "--no-window", "--link", "--json", "--n0", 1, "--n1", 24, "--out", Path(td) / "c5",
                            "--workdir", Path(td) / "frames", "--set", "boresight@3=270,150")
    d = as_json(out)
    check(rc == 5 and d is not None and d["exit"] == 5 and "no marks of object" in d["error"] and Path(d["files"][0]).exists(),
          "5: --link with no object marked; the marks are still saved, and the envelope says both")


def drive_the_other_commands(video, td, case, ran):
    print("\n--json on a measuring command: its numbers are fields, and the same numbers `run` has")
    track = case / "planted_autotrack.csv"
    rc, out, err = mcdonald("kinematics", video, "--track", track, "--out", Path(td) / "kin", "--json")   # its speed band's files go there, not in the cwd
    d = as_json(out)
    ok = check(rc == 0 and d is not None and set(d) == ENVELOPE and d["command"] == "kinematics", "kinematics --json: the same envelope", f"exit {rc}")
    if ok:
        v = d["results"].get("v_px_per_s")
        want = float(np.hypot(41.0, 6.0)) * 30000 / 1001  # PlantedClip moves (41, 6) px a frame, at the video's 30000/1001 fps
        check(isinstance(v, float) and abs(v / want - 1) < 0.002, "v_px is a number in the results, and the planted rate",
              f"{v} px/s; planted {want:.1f}")
        mine = ((ran or {}).get("results", {}).get("fields", {}).get("kinematics") or {}).get("v_px_per_s")
        check(mine == v, "and `run` reports the same number, to the last digit: it is the same function", f"run {mine}, kinematics {v}")
        check(any("v_px" in ln for ln in d["results"]["said"]) and f"{v:.1f} px/s" in " ".join(d["results"]["said"]),
              "what it printed for a person is beside the fields, and says the same")
    else:
        print(err[-800:])
    rc, out, err = mcdonald("kinematics", video, "--track", track, "--lens-k1", -0.2, "--out", Path(td) / "kin_lens")
    check(rc == 4 and "--fov" in err and "Traceback" not in err, "kinematics --lens-k1 with no scale: refused, saying what it needs", err[-90:])
    rc, out, err = mcdonald("kinematics", video, "--track", track, "--fov", 40, "--lens-k1", -0.2, "--out", Path(td) / "kin_lens", "--json")
    d = as_json(out)
    pj = (d or {}).get("results", {}).get("projective") or {}
    check(rc == 0 and pj.get("lens", {}).get("k1") == -0.2, "kinematics --lens-k1: the test is on the track drawn back, and says so",
          err[-200:] if rc else "")
    still = Path(td) / "still.csv"                  # a track exactly still: the Yemen object read against its reticle
    still.write_text("frame,x,y\n" + "".join(f"{n},318.10,163.20\n" for n in range(1, 25)))
    rc, out, err = mcdonald("kinematics", video, "--track", still, "--out", Path(td) / "kin_still")
    check(rc == 0 and "the track does not move" in out and "Traceback" not in err,
          "kinematics on a track that does not move at all: said, not a crash (2026-10-29)", f"exit {rc}")
    rc, out, err = mcdonald("scene", video, "--track", track, "--n0", 1, "--n1", 40, "--out", case, "--json")
    d = as_json(out)
    check(rc == 0 and d is not None and set(d) == ENVELOPE and d["command"] == "scene" and d["results"]["blocks"] == 0
          and Path(d["files"][0]).name.endswith("_scene.csv") and any(t == "scene" for t, _ in d["no_power"]),
          "scene --json on 24 frames: too short for a block, and that is a no_power entry, not an empty answer", str((d or {}).get("no_power"))[:90] or err[-200:])
    rc, out, err = mcdonald("layers", video, "--track", track, "--n0", 1, "--n1", 24, "--out", case, "--workdir", Path(td) / "frames",
                            "--procs", 2, "--json")
    d = as_json(out)
    check(rc == 0 and d is not None and d["results"]["px_per_s"]["all"] is None and any(t == "layers" for t, _ in d["no_power"]),
          "layers --json on 24 frames: under a second of clip gives no one-second window, and that is a no_power entry, not an empty table",
          str((d or {}).get("no_power"))[:90])

    rc, out, err = mcdonald("groups", video, "--track", track, "--workdir", Path(td) / "frames", "--out", case, "--json")
    d = as_json(out)
    check(rc == 0 and d is not None and set(d) == ENVELOPE and d["command"] == "groups" and d["results"]["several"] is False
          and d["results"]["frames"] > 0 and any("not a group" in ln for ln in d["results"]["said"]),
          "groups --json: the planted disc is one thing, not a group of points, as a field and as a line",
          f"exit {rc}; {str((d or {}).get('results', {}).get('finding'))[:70]}")
    rc, out, err = mcdonald("run", video, "--track", track, "--n0", 1, "--n1", 24, "--out", case, "--workdir", Path(td) / "frames",
                            "--size", 15, "--only", "ingest,track,groups,report", "--json")
    mine = ((as_json(out) or {}).get("results", {}).get("fields", {}).get("groups") or {})
    check(rc == 0 and mine.get("skipped_because_size_px") == 15.0 and mine.get("several") is None,
          "and `run` does not ask it of a thing linked as a spot larger than a point", str(mine)[:80])
    told = next(ln for ln in open(track, encoding="utf-8") if "source_candidates" in ln)
    rc, out, err = mcdonald("run", video, "--track", track, "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 24, "--out", case,
                            "--workdir", Path(td) / "frames", "--only", "ingest,track,report", "--json")
    kept = ((as_json(out) or {}).get("results", {}).get("fields", {}).get("track") or {})
    check(rc == 0 and f"size={kept.get('object_size_px'):g}," in told and f"dark={kept.get('object_is_dark')}," in told,
          "and with both --marks and --track, `run` takes the size and polarity the link wrote in the track's header", str(kept)[:100])

    rc, out, err = mcdonald("flicker", video, "--track", track, "--workdir", Path(td) / "frames", "--out", case, "--json")
    d = as_json(out)
    check(d is not None and set(d) == ENVELOPE and d["command"] == "flicker" and d["results"]["codec"]
          and (rc == 0 or (rc == 5 and d["no_power"])),
          "flicker --json: the envelope, the codec's rhythm read from the clip, and a short track said to be too short",
          f"exit {rc}; {(d or {}).get('no_power')}")

    print("\n--json on a command that writes a picture")
    rc, out, err = mcdonald("tracksheet", video, "--track", case / "planted_autotrack.csv", "--n0", 1, "--n1", 24, "--out", case,
                            "--workdir", Path(td) / "frames", "--cols", 8, "--tile", 128, "--procs", 2, "--json")
    d = as_json(out)
    ok = check(rc == 0 and d is not None and set(d) == ENVELOPE and d["command"] == "tracksheet", "the same envelope, alone on stdout", f"exit {rc}")
    if not ok:
        print(err[-800:])
        return
    check(any(f.endswith("_all_frames.jpg") for f in d["files"]) and d["results"]["said"] and "frames" in " ".join(d["results"]["said"]),
          "with the files it wrote, and what it said as lines", ", ".join(Path(f).name for f in d["files"]))
    r = d["results"]
    check(r["frames"] == 24 and r["detected"] + r["interpolated"] + r["outside_every_track"] == 24 and r["detected"] >= 10
          and isinstance(r["contrast_dn"]["median"], float) and isinstance(r["weak_frames"], list),
          "and what the sheet found as fields: frames detected, interpolated and outside the track, the contrast under it",
          f"{r['detected']} detected, {r['interpolated']} interpolated, {r['outside_every_track']} outside; median {r['contrast_dn']['median']:.0f} DN")
    rc, out, err = mcdonald("tracksheet", video, "--track", Path(td) / "no-such-track.csv", "--json")
    d = as_json(out)
    check(rc == 4 and d is not None and d["exit"] == 4 and d["error"], "and a track file that is not there is a 4 with a sentence, not a traceback",
          str((d or {}).get("error"))[:80])


from mcdonald.stages import SHEET_NEEDED, SHEET_PROVISIONAL as SHEET  # noqa: E402   the one line --i-looked takes off the top


def test_a_command_that_printed_no_json_is_shown_whole():
    """Where a command asked for --json gives none, the check that wanted it says what the command did say
    (`said_instead`): its exit code (a signal's, by name), its stdout and the end of its stderr. Until 2026-11-13 the
    check on marks across the object and its decoy printed "None", and a failure seen once in six runs on a loaded
    machine left nothing to find its cause by."""
    print("\ncli: a command that printed no JSON is shown whole")
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        said_instead("mark --link --json", -9, "", "linking the object from 2 marks\nBrokenProcessPool: a worker died\n")
        said_instead("mark --link --json", 1, "half a line", "Traceback (most recent call last):\nValueError: x\n")
    said = buf.getvalue()
    check("mark --link --json: no JSON on stdout. Exit code -9 (killed by signal 9)" in said
          and "stdout (0 characters): ''" in said and "      | BrokenProcessPool: a worker died" in said
          and "Exit code 1\n" in said and "stdout (11 characters): 'half a line'" in said and "      | ValueError: x" in said,
          "its exit code (a signal's, said so), its stdout and its stderr's end, line by line", said.splitlines()[0].strip())


def test_the_commands_print_utf8_into_a_pipe():
    """A pipe or a redirected file on Windows is cp1252 by default (ASCII here, forced): the lines the
    commands print have — and → in them, and an agent reading the output must not lose the command to
    a UnicodeEncodeError over one of them. Every command prints UTF-8 (`cli.utf8_streams`)."""
    print("\ncli: UTF-8 into a pipe")
    rc, out, err = mcdonald("--help", PYTHONIOENCODING="ascii:strict")
    check(rc == 0 and "—" in out and "measurement tools" in out, "--help, piped through an ASCII stream, arrives whole", f"exit {rc}; {err[-120:]}")
    rc, out, err = mcdonald("no-such-command", PYTHONIOENCODING="ascii:strict")
    check(rc == 2 and "—" in err and "unknown command" in err, "and so does stderr", f"exit {rc}; {err[:80]}")


def test_setup_says_what_is_there_and_what_to_do():
    """`mcdonald setup`, what the install instructions send people to after pip (Jacob, 2026-09-24):
    it runs with ffmpeg missing -- that is one of the things it is for -- and says how to get it."""
    print("\nsetup: after pip install")
    menu = tempfile.mkdtemp(prefix="mcdonald-menu-")          # setup writes the menu entry: here, not in the person's menu
    rc, out, err = mcdonald("setup", "--offline", "--json", XDG_DATA_HOME=menu)
    d = as_json(out)
    names = [c["name"] for c in (d or {}).get("checks", [])]
    check(rc == 0 and d and d["ready"] and names == ["Python", "ffmpeg", "the window", "storage", "graphics card", "catalog", "downloads", "version"],
          "--json: each check, and ready", f"exit {rc}; {names}")
    card = next((c for c in (d or {}).get("checks", []) if c["name"] == "graphics card"), {})
    check(card.get("ok") in (True, None) and card.get("found"),
          "the graphics card's line never says NO: a computer with none is ready, and every step runs on the CPU", str(card)[:160])
    from mcdonald import setup_cli, update
    was = update.now
    try:
        for answer, ok, words in ((("newer", "9.9.9"), None, ["9.9.9 is out", "pip install --upgrade"]),
                                  (("newest", "0"), True, ["the newest"]), (("unreachable", None), None, ["could not ask"]),
                                  (("by hand", "9.9.9"), None, ["PyPI has 9.9.9", "where it came from"])):
            update.now = lambda answer=answer: answer
            ok_, found, fix = setup_cli._newest()
            check(ok_ is ok and all(w in found + " " + fix for w in words),
                  f"setup's version line, asked now (Jacob, 2026-10-22): {answer[0]}", f"{found} | {fix}")
    finally:
        update.now = was
    if sys.platform.startswith("linux") and shutil.which("mcdonald-gui"):
        entry = Path(menu) / "applications" / "mcdonald.desktop"
        check(d and str(d.get("desktop", "")).startswith("added") == bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
              and entry.exists() == str(d.get("desktop", "")).startswith("added"),
              "on a Linux desktop setup puts mcdonald in the applications menu by itself (Jacob, 2026-09-25)", str(d and d.get("desktop")))
        rc, out, err = mcdonald("setup", "--offline", "--json", XDG_DATA_HOME=menu, DISPLAY=":0")
        check(entry.exists() and "Exec=" in entry.read_text(encoding="utf-8"), "given a desktop, it writes the entry")
        entry.unlink()
        rc, out, err = mcdonald("setup", "--offline", "--json", "--no-desktop", XDG_DATA_HOME=menu, DISPLAY=":0")
        check(not entry.exists() and (as_json(out) or {}).get("desktop") is None, "and --no-desktop leaves the menu alone")
    rc, out, err = mcdonald("setup", "--offline", XDG_DATA_HOME=menu)
    lines = [ln.strip() for ln in out.splitlines()]
    check(rc == 0 and "Ready." in lines and "mcdonald-gui" in lines and "mcdonald" in lines and "Run mcdonald readme" in out
          and all(len(ln) <= 80 for ln in out.split("Ready.", 1)[-1].splitlines()) and "BSD 3-Clause" in lines[-1],
          "as text: ready, the two interfaces and a prompt for an agent, in Jacob's words, 80 columns wide, and the licence last",
          out.strip().splitlines()[-1] if out.strip() else err[-120:])
    env = dict(os.environ, PATH="/nonexistent", PYTHONPATH=str(Path(__file__).resolve().parent.parent / "src"), XDG_DATA_HOME=menu)
    p = subprocess.run([sys.executable, "-m", "mcdonald.cli", "setup", "--offline"], capture_output=True, text=True, env=env)
    check(p.returncode == 3 and "NO  ffmpeg" in p.stdout and "install it" in p.stdout and "run `mcdonald setup` again" in p.stdout,
          "with no ffmpeg it still runs, says NO, how to install it, and exits 3", p.stdout[-160:])
    shutil.rmtree(menu, ignore_errors=True)


def test_the_whole_job_from_the_command_line():
    if shutil.which("ffmpeg") is None:
        print("\n  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        TMP[:] = [td]
        clip, video = planted_video(td)
        found = drive_looking(clip, video, td)
        case = drive_marking(clip, video, td, found)
        drive_proposing(clip, video, td)
        if case:
            ran = drive_the_report(video, td, case)
            drive_the_other_commands(video, td, case, ran)
            drive_known_afterwards(video, td, case)
            drive_still_camera(video, td, case)
        drive_failing(video, td)



def test_an_object_followed_by_its_own_picture_from_the_command_line():
    """`mark --no-window --link --follow template` (IDEAS AM14): an object the camera holds while the scene sweeps past
    it, followed by its own picture from two marks set by an agent; the envelope says how it was followed, and the track
    file carries the object's box on every frame. --follow without --link, or on `run` without marks, is a usage error,
    said in a sentence."""
    print("\nmark --link --follow template: the object as its own template, from the command line")
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        TMP[:] = [td]
        lens = HeldLens()
        video, _ = lens.write(td, n1=30)
        sets = [f"object@{n}={lens.truth(n)[0]:.1f},{lens.truth(n)[1]:.1f}" for n in (8, 26)]
        rc, out, err = mcdonald("mark", video, "--no-window", "--link", "--follow", "template", "--json", "--n0", 1, "--n1", 30,
                                "--out", Path(td) / "case", "--workdir", Path(td) / "frames", "--set", sets[0], "--set", sets[1],
                                "--why", "the dark lens the camera holds")
        d = as_json(out)
        ok = check(rc == 0 and d is not None and set(d) == ENVELOPE and d["exit"] == 0,
                   "it exits 0 with the envelope", f"exit {rc}")
        if not ok:
            said_instead("mark --link --follow template --json", rc, out, err)
            return
        link = d["results"]["link"]["object"]
        track = Path(td) / "case" / "lens_autotrack.csv"
        head = track.read_text(encoding="utf-8").splitlines() if track.exists() else []
        check(link["detector"]["follow"] == "template" and link["detector"]["dark"] is True and link["frames_linked"] >= 20
              and "own picture" in link["summary"],
              "the envelope says it was followed by its own picture, dark, and how many frames", link["summary"][:150])
        check(any(ln.startswith("frame,t_s,x_px,y_px,source,w_px,h_px,scale,score") for ln in head)
              and str(track) in d["files"], "the track file gives the object's box, scale and score on each frame",
              next((ln for ln in head if ln.startswith("frame")), "no header"))
        rc, out, err = mcdonald("mark", video, "--no-window", "--follow", "template", "--out", Path(td) / "case")
        check(rc == 2 and "--follow goes with --no-window --link" in err, "--follow without --link: a usage error, said",
              err.strip().splitlines()[-1][:120] if err.strip() else f"exit {rc}")
        rc, out, err = mcdonald("run", video, "--follow", "template", "--track", track)
        check(rc == 2 and "--follow goes with --marks or --each" in err, "and on `run` with a track and no marks",
              err.strip().splitlines()[-1][:120] if err.strip() else f"exit {rc}")


class Drifting(PlantedClip):
    """PlantedClip's sky, on a frame large enough for `comotion`'s ring of 128-px patches round an object 60 px across,
    drifting 2 px a frame to the right under a disc moving 1 px a frame the other way, and no decoy."""
    W, H = 960, 540
    V, DECOY = (-1.0, 0.5), (-1000.0, -1000.0)
    P0 = (480.0, 270.0)

    def grey(self, n):
        yy, xx = self._yx
        x, y = self.truth(n)
        return (np.roll(self._sky, 2 * (n - 1), axis=1) + self.CONTRAST * (np.hypot(xx - x, yy - y) <= self.RADIUS)).astype(np.float32)


def test_comotion_names_its_table_by_its_frames_and_baseline():
    """IDEAS AM9: `comotion` wrote <tag>_comotion.csv into --out whatever its frames and baseline, so two calls into one
    folder overwrote each other (seven phone clips sent to the maintainer, 2026-11-20: the long baselines had to go to a
    folder of their own). The default call keeps its name, so no report's link changes; another frame window, baseline,
    step or annulus is named in the file's name, and each call keeps its own."""
    print("\ncomotion: a table named by its frames and baseline")
    from mcdonald import comotion
    check(comotion.csv_name() == "" and comotion.csv_name((256, 556), 30) == "_256-556_b30" and comotion.csv_name(None, 5, 2) == "_s2"
          and comotion.csv_name(None, 5, 1, 20.0, 60.0) == "_r20-60",
          "the default call keeps its name; frames, baseline, step and annulus are named where they are not the default")
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        TMP[:] = [td]
        clip, video = planted_video(td, Drifting(n1=30, seen=range(1, 31)), name="drift")
        track = Path(td) / "drift_track.csv"
        track.write_text("frame,x,y\n" + "".join(f"{n},{clip.truth(n)[0]:.2f},{clip.truth(n)[1]:.2f}\n" for n in range(1, 31)))
        out, work = Path(td) / "case", Path(td) / "frames"
        made = {}
        for extra, name in (((), "drift_comotion.csv"), (("--baseline", 3), "drift_comotion_b3.csv"),
                            (("--n0", 1, "--n1", 20), "drift_comotion_1-20.csv")):
            rc, o, err = mcdonald("comotion", video, "--track", track, "--diameter", 60, *extra, "--out", out, "--workdir", work, "--json")
            d = as_json(o) or {}
            made[name] = (rc, [Path(f).name for f in d.get("files") or []], (out / name).exists())
        check(all(rc == 0 and files == [name] and there for name, (rc, files, there) in made.items())
              and sorted(f.name for f in out.glob("*_comotion*.csv")) == sorted(made),
              "three calls into one folder -- the default, another baseline, other frames -- keep three tables, each named "
              "by what made it", str(made))


def test_a_dark_clip_has_a_stretched_overview():
    """IDEAS AM8: `look`'s overview averages each frame down, so a 3-px star or a night point vanishes, and shows the
    levels as recorded, so a sky at 2 of 255 is black. On a dark clip (its median level under look.DARK_LEVEL) the sheet
    is shrunk by each block's brightest pixel and stretched, and says so above its tiles; --no-stretch shows the levels
    as recorded, and --stretch asks for it on any clip. A clip that is not dark gets the sheet it always had."""
    print("\nlook: a dark clip's overview is stretched, and says so")
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    from PIL import Image

    class Night(PlantedClip):
        """A sky at 2 of 255 with one star of a pixel at 60, and a faint disc moving across it."""
        CONTRAST = 20

        def grey(self, n):
            yy, xx = self._yx
            g = np.full((self.H, self.W), 2.0) + 58.0 * ((xx == 400) & (yy == 200))
            x, y = self.truth(n)
            return (g + self.CONTRAST * (np.hypot(xx - x, yy - y) <= 1.5)).astype(np.float32)
    with tempfile.TemporaryDirectory() as td:
        TMP[:] = [td]
        clip, video = planted_video(td, Night(n1=12, seen=range(1, 13)), name="night")
        out, work = Path(td) / "case", Path(td) / "frames"
        rc, o, err = mcdonald("look", video, "--out", out, "--workdir", work, "--tiles", 6, "--json")
        d = as_json(o) or {}
        sheet = Path((d.get("files") or [""])[0])
        r = d.get("results") or {}
        ok = check(rc == 0 and r.get("stretched") is True and r.get("level", 99) < look.DARK_LEVEL and sheet.exists()
                   and look.STRETCHED.split(":")[0] in err and not any(work.glob("*.png")),
                   "a dark clip: stretched by its own levels, said on stderr and in the fields, the clip not extracted",
                   f"exit {rc}; {r.get('level')}")
        if ok:
            img = np.asarray(Image.open(sheet).convert("L"), float)
            rc2, o2, _ = mcdonald("look", video, "--out", Path(td) / "plain", "--workdir", work, "--tiles", 6, "--no-stretch", "--json")
            plain = np.asarray(Image.open((as_json(o2) or {})["files"][0]).convert("L"), float)
            th = plain.shape[0] - 26                     # one row of six tiles and its label bar
            star_stretched = img[img.shape[0] - plain.shape[0]:, :][:th].max()
            check(rc2 == 0 and "stretched" not in (as_json(o2) or {}).get("results", {}) and img.shape[0] > plain.shape[0]
                  and star_stretched > 200 and plain[:th].max() < 45,
                  "the star of a pixel shows at full brightness on the stretched sheet, under its bar of words; with --no-stretch "
                  "the sheet is the old one, the star averaged away", f"{star_stretched:.0f} against {plain[:th].max():.0f}")
        rc, o, err = mcdonald("look", planted_video(td)[1], "--out", Path(td) / "day", "--workdir", work, "--tiles", 6, "--json")
        check(rc == 0 and "stretched" not in ((as_json(o) or {}).get("results") or {}) and look.STRETCHED.split(":")[0] not in err,
              "a clip that is not dark (PlantedClip's sky near 60 of 255): the sheet it always had")


def test_a_folder_for_each_segment():
    """A segment of a video has a folder of its own, on the command line as in the window (a tester on a Mac,
    2026-10-26, for a list of segments and their reports; Jacob: "go ahead and update the command line too"): a command
    told --n0/--n1 with no --out writes in <tag>/segment-<n0>-<n1>/, the whole video's in <tag>/; `look --propose`
    prints the line to take a row with `--segment`, so that look, mark and run meet in one folder without the link's
    frames changing; --out still names the folder outright; and `mcdonald segments` lists them, with what each report
    says, downloading nothing."""
    print("\nsegments: a folder for each, from the command line")
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        TMP[:] = [td]
        clip, video = planted_video(td)
        home, work = Path(td) / "here", Path(td) / "frames"
        home.mkdir()
        base = home / "planted"
        seg = base / "segment-1-12"
        rc, out, err = mcdonald("look", video, "--n0", 1, "--n1", 12, "--propose", "--procs", 2, "--workdir", work, "--json", cwd=home)
        d = as_json(out)
        props = (d or {}).get("results", {}).get("proposals") or []
        take = props[0]["to_accept"] if props else ""
        ok = check(rc == 0 and props and d["files"] and all(Path(f).resolve().parent == seg.resolve() for f in d["files"])
                   and take.endswith(" --segment 1-12"),
                   "look --n0 1 --n1 12 with no --out: its files in planted/segment-1-12/, and the line to take a row ends "
                   "with --segment 1-12", f"exit {rc}; {d and d['files']}; {take[-40:]!r}")
        if not ok:
            print(err[-600:])
            return
        rc, out, err = mcdonald(*shlex.split(take.replace("because ...", "because it moves"))[1:], "--workdir", work, "--json", cwd=home)
        d = as_json(out)
        link = ((d or {}).get("results", {}).get("link") or {}).get("object") or {}
        check(rc == 0 and (seg / "planted_marks.json").exists() and not (base / "planted_marks.json").exists()
              and link.get("frames_linked", 0) >= 6,
              "the line, run as printed: the marks and the link in the segment's folder; the link's frames as without "
              "--segment (the marks' 30 either side)", f"exit {rc}; {link.get('say', err[-200:])}")
        rc, out, err = mcdonald("run", video, "--marks", seg / "planted_marks.json", "--n0", 1, "--n1", 12, "--workdir", work,
                                "--only", "ingest,track,verify,kinematics,report", "--json", cwd=home)
        check(rc == 0 and (seg / "planted_case.md").exists() and not (base / "planted_case.md").exists(),
              "run with the same --n0/--n1: its report in the same folder", f"exit {rc}; {err[-200:] if rc else ''}")
        rc, out, err = mcdonald("run", video, "--marks", seg / "planted_marks.json", "--workdir", work,
                                "--only", "ingest,track,verify,kinematics,report", "--json", cwd=home)
        check(rc == 0 and (base / "planted_case.md").exists(), "the whole video, no range named: its report in planted/, as before",
              f"exit {rc}")
        rc, out, err = mcdonald("segments", video, "--json", cwd=home)
        d = as_json(out)
        rows = [(r["first"], r["last"], Path(r["folder"]).name, r["label"] is not None, len(r["reports"]))
                for r in ((d or {}).get("results") or {}).get("segments", [])]
        check(rc == 0 and rows == [(1, 12, "segment-1-12", True, 1), (1, 24, "planted", True, 1)]
              and d["results"]["segments"][0]["to_open"].endswith("--n0 1 --n1 12")
              and d["results"]["segments"][0]["time"] == "0:00.00 to 0:00.37",
              "mcdonald segments: each with results, in the video's order, its report's label, its times and the line "
              "that opens it", str(rows))
        rc, out, err = mcdonald("segments", video, cwd=home)
        check(rc == 0 and "2 segments with results in planted" in out and "frames 1-12  (0:00.00 to 0:00.37)" in out
              and os.path.join("planted", "segment-1-12", "planted_case.md") in out, "and in words, for a person", out[:200])
        rc, out, err = mcdonald("look", video, "--n0", 1, "--n1", 12, "--propose", "--procs", 2, "--workdir", work,
                                "--out", home / "mine", "--json", cwd=home)
        d = as_json(out)
        props = (d or {}).get("results", {}).get("proposals") or []
        check(rc == 0 and props and all(Path(f).resolve().parent == (home / "mine").resolve() for f in d["files"])
              and "--segment" not in props[0]["to_accept"],
              "--out names the folder outright, and the line to take a row is left for --out", f"exit {rc}")
        rc, out, err = mcdonald("mark", video, "--no-window", "--segment", "12-1", "--set", "object@3=10,10", cwd=home)
        check(rc == 2 and "no later than the last" in err, "a segment backwards is refused, in words", err.strip()[-120:])
        rc, out, err = mcdonald("segments", "PR999999", cwd=home)
        check(rc != 0 and "PR999999" in err and "Traceback" not in err, "a name that is no video is said, not a traceback",
              err.strip()[-120:])


def test_a_case_started_over_is_set_aside():
    """Jacob, 2026-11-22, after PR169 in the window (one bird, followed as three objects, measured as three again):
    "It may be helpful for the user to have a way to "clear" the memory of a specific case, if they want to start
    over." What a case remembers is in its results folder, and `mcdonald clear` (`clear.set_aside`, which the
    window's Start over is too) moves it into `earlier/<date>_<time>/` inside that folder. Held here: it moves
    exactly what the commands wrote there and nothing else -- not another segment's folder, the frames, the video,
    a file not named for the case, the zoom states or a shared file's thread; nothing is deleted unless asked;
    --dry-run changes nothing; a second time is a folder of its own; and `segments`, `run --each` and `share` do
    not take the folder for a segment, an object or part of what to send."""
    print("\nclear: a case started over, its results set aside")
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    from datetime import datetime
    from mcdonald import clear, segments, several, share
    with tempfile.TemporaryDirectory() as td:
        TMP[:] = [td]
        clip, video = planted_video(td)
        home, work = Path(td) / "here", Path(td) / "frames"
        home.mkdir()
        base, seg = home / "planted", home / "planted" / "segment-1-12"
        at = lambda n: f"object@{n}={clip.truth(n)[0]:.1f},{clip.truth(n)[1]:.1f}"
        # a case as the commands make it: the whole video's marks, link and report; a segment's marks; two objects' folders and their list
        rc1, out, err1 = mcdonald("mark", video, "--no-window", "--link", "--set", at(2), "--set", at(6), "--why", "the disc that moves",
                                  "--workdir", work, "--json", cwd=home)
        rc2, out, err2 = mcdonald("run", video, "--marks", base / "planted_marks.json", "--workdir", work,
                                  "--only", "ingest,track,verify,kinematics,report", "--json", cwd=home)
        rc3, out, err3 = mcdonald("mark", video, "--no-window", "--n0", 1, "--n1", 12, "--set", at(3), "--set", at(7), "--workdir", work, cwd=home)
        rcs = [mcdonald("mark", video, "--no-window", "--set", at(2 + k), "--set", at(8 + k), "--why", f"object {k}", "--out", base / f"object-{k}",
                        "--workdir", work, cwd=home)[0] for k in (1, 2)]
        rc4, out, err4 = mcdonald("report", base, "--index", "--json", cwd=home)
        wrote = sorted(p.name for p in base.iterdir() if p.name != seg.name)
        ok = check([rc1, rc2, rc3, rc4] + rcs == [0] * 6 and (seg / "planted_marks.json").exists()
                   and {"planted_marks.json", "planted_autotrack.csv", "planted_case.md", "planted_case.json", "planted_objects.md",
                        "planted_objects.json", "object-1", "object-2"} <= set(wrote),
                   "a case to start over: the video's marks, track and report, two objects' folders and their list, and a segment "
                   "with marks of its own", f"exits {[rc1, rc2, rc3, rc4] + rcs}; {len(wrote)} names in planted/")
        if not ok:
            print((err1 + err2 + err3 + err4)[-800:])
            return
        # what is not the case's, and what a later run reads as given
        (base / "notes.txt").write_text("mine\n", encoding="utf-8")
        (base / "PLANTED report.pdf").write_bytes(b"%PDF-")
        (base / "extra").mkdir()
        (base / "planted_zoom.json").write_text("{}", encoding="utf-8")
        (base / f"planted{share.KEPT}").write_text("{}", encoding="utf-8")
        stays = ["PLANTED report.pdf", "extra", "notes.txt", seg.name]
        tree = lambda root: sorted((str(p.relative_to(root)), p.stat().st_size, p.stat().st_mtime_ns) for p in Path(root).rglob("*") if p.is_file())
        before = tree(base), tree(work), video.stat().st_mtime_ns
        rc, out, err = mcdonald("clear", base, "--dry-run", "--json", cwd=home)
        d = as_json(out)
        r = (d or {}).get("results") or {}
        check(rc == 0 and d is not None and set(d) == ENVELOPE and d["command"] == "clear" and tree(base) == before[0]
              and r.get("moved") == wrote and r.get("dry_run") is True and Path(r.get("into") or "x").parent == base / clear.EARLIER
              and not (base / clear.EARLIER).exists() and "would set aside" in err and "Nothing was changed" in err,
              "clear --dry-run changes nothing, and says in the envelope every command prints what would be set aside: every "
              "name the commands wrote there", f"exit {rc}; {len(r.get('moved') or [])} names for {len(wrote)}")
        check(r.get("kept") == sorted(["planted_zoom.json", f"planted{share.KEPT}"]) and r.get("left") == sorted(stays)
              and (r.get("objects"), r.get("marks"), r.get("tracks"), r.get("reports")) == (2, 3, 1, 1),
              "and what would stay: another segment's folder, files and folders not named for the case, the zoom states a later "
              "run reads and a shared file's thread; with the counts a caller can say (2 objects' folders, 3 sets of marks, 1 "
              "track, 1 report)", f"kept {r.get('kept')}; left {r.get('left')}")
        rc, out, err = mcdonald("clear", base, "--json", cwd=home)
        d = as_json(out)
        r = (d or {}).get("results") or {}
        into = Path(r.get("into") or "x")
        try:
            datetime.strptime(into.name, clear.STAMP)
            dated = into.parent == base / clear.EARLIER
        except ValueError:
            dated = False
        after = tree(base)
        moved_whole = sorted((str(Path(n).relative_to(into.relative_to(base))), s, t) for n, s, t in after if n.startswith(clear.EARLIER))
        was = [(n, s, t) for n, s, t in before[0] if not n.startswith(seg.name) and Path(n).parts[0] not in stays + r.get("kept", [])]
        check(rc == 0 and dated and sorted(p.name for p in into.iterdir()) == wrote and moved_whole == was
              and sorted(Path(f).name for f in d["files"]) == wrote and all(Path(f).exists() for f in d["files"]),
              "clear moves exactly what the commands wrote into earlier/<date>_<time>/ in the results folder: every file as it "
              "was, to the byte and the time, the objects' folders whole", f"exit {rc}; into {into.name}; {len(moved_whole)} files for {len(was)}")
        check(sorted(p.name for p in base.iterdir()) == sorted(stays + r["kept"] + [clear.EARLIER])
              and [x for x in after if x[0].startswith(seg.name)] == [x for x in before[0] if x[0].startswith(seg.name)]
              and tree(work) == before[1] and video.stat().st_mtime_ns == before[2] and (base / "notes.txt").read_text(encoding="utf-8") == "mine\n",
              "and nothing else: the other segment's folder, the saved frames, the video, the notes and the zoom states are as "
              "they were", ", ".join(sorted(p.name for p in base.iterdir())))
        check(f"Set aside {len(wrote) - 2} files and 2 object folders (3 sets of marks, 1 track, 1 report) from" in err
              and "Nothing was deleted" in err and "Left where they were" in err and "Traceback" not in err,
              "it says what it did in sentences, on stderr with --json: what was set aside, where it is, that nothing was "
              "deleted, and what was left", err.strip().splitlines()[0][:110] if err.strip() else "")
        # the folder it made is no object, no segment, and no part of a file to send
        rc, out, err = mcdonald("segments", video, "--json", cwd=home)
        rows = [(s["first"], s["last"], Path(s["folder"]).name) for s in ((as_json(out) or {}).get("results") or {}).get("segments", [])]
        rc5, out, err5 = mcdonald("run", video, "--each", base, "--workdir", work, cwd=home)
        sent = {rel for rel, _ in share._case_files(base)}
        check(rows == [(1, 12, seg.name)] and segments.listed(base, "planted")[0].folder == seg and several.things(base) == []
              and rc5 == 5 and not clear.holds(base) and clear.EARLIER in share.SKIP_DIRS and share.KEPT in clear.KEEP
              and sent and not [x for x in sent if x.startswith(clear.EARLIER)],
              "the folder of what was set aside is not taken for a segment (`segments`), an object (`run --each` finds none) or "
              "part of a file to send (`share`): each sees a case with nothing saved", f"segments {rows}; run --each exit {rc5}")
        rc, out, err = mcdonald("clear", base, cwd=home)
        check(rc == 0 and "Nothing is saved for a case" in out and [p.name for p in (base / clear.EARLIER).iterdir()] == [into.name],
              "asked again with nothing saved, it says so in words on stdout, exits 0 and makes no folder", out.strip()[:90])
        # by the video's name, as every command names a case: a segment's own folder; and --delete
        first = tree(base / clear.EARLIER)
        rc, out, err = mcdonald("clear", video, "--n0", 1, "--n1", 12, "--json", cwd=home)
        r = ((as_json(out) or {}).get("results")) or {}
        check(rc == 0 and Path(r.get("folder") or "x").resolve() == seg.resolve() and "planted_marks.json" in (r.get("moved") or [])
              and (Path(r.get("into") or "x") / "planted_marks.json").exists() and not (seg / "planted_marks.json").exists()
              and Path(r.get("into") or "x").parent.resolve() == (seg / clear.EARLIER).resolve()    # a Mac's temporary folder is a link
              and tree(base / clear.EARLIER) == first,
              "clear VIDEO --n0 1 --n1 12 finds the segment's folder as every command does, and sets its marks aside inside it",
              f"exit {rc}; {r.get('folder')}")
        mcdonald("mark", video, "--no-window", "--n0", 1, "--n1", 12, "--set", at(3), "--set", at(7), "--workdir", work, cwd=home)
        kept_before = tree(seg / clear.EARLIER)
        rc, out, err = mcdonald("clear", seg, "--delete", "--json", cwd=home)
        r = ((as_json(out) or {}).get("results")) or {}
        check(rc == 0 and r.get("deleted") is True and r.get("into") is None and "planted_marks.json" in (r.get("moved") or [])
              and not (seg / "planted_marks.json").exists() and tree(seg / clear.EARLIER) == kept_before and "cannot be brought back" in err,
              "--delete removes the results for good, says so, and leaves what was set aside before where it is", f"exit {rc}")
        rc, out, err = mcdonald("clear", home / "nowhere", cwd=home)
        check(rc != 0 and "nowhere" in err and "Traceback" not in err, "a folder that is not there is said, not a traceback", err.strip()[-100:])
        # the function alone: two starts over in one minute are two folders; all of it moves, or none of it
        twice = Path(td) / "twice" / "clip"
        twice.mkdir(parents=True)
        when = datetime(2026, 11, 22, 11, 5)
        gots = []
        for k in (1, 2):
            (twice / "clip_marks.json").write_text(f"{k}", encoding="utf-8")
            gots.append(clear.set_aside(twice, when=when))
        check([Path(g["into"]).name for g in gots] == ["2026-11-22_1105", "2026-11-22_1105-2"]
              and [(Path(g["into"]) / "clip_marks.json").read_text(encoding="utf-8") for g in gots] == ["1", "2"]
              and gots[0]["tags"] == ["clip"] and clear.set_aside(twice)["moved"] == [] and len(clear.said(gots[0])) == 2,
              "set_aside: a second start over in the same minute has a folder of its own, so the first is not written over",
              ", ".join(Path(g["into"]).name for g in gots))
        both = Path(td) / "both"                      # one folder, two videos' results (--out): the window names its own
        (both / "object-1").mkdir(parents=True)
        for name in ("a_marks.json", "a_case.md", "b_marks.json", "object-1/b_marks.json"):
            (both / name).write_text("{}", encoding="utf-8")
        one, every = clear.set_aside(both, "a", dry_run=True), clear.set_aside(both, dry_run=True)
        check(clear.tags(both) == ["a", "b"] and one["moved"] == ["a_case.md", "a_marks.json", "object-1"] and one["left"] == ["b_marks.json"]
              and every["moved"] == ["a_case.md", "a_marks.json", "b_marks.json", "object-1"] and every["left"] == []
              and clear.holds(both, "a") and clear.holds(both, "c"),
              "given a tag (the window's open video), only that case's files are set aside, and every object's folder, which "
              "is the folder's whatever its files are named for; given none, every case the folder holds", f"{one['moved']}; {every['moved']}")
        alone = Path(td) / "alone" / "clip"           # one stage's command run alone: no marks, no report, no list to read a tag from
        (alone / "segment-3-9").mkdir(parents=True)
        for name in ("clip_layers.csv", "_mine.txt", "segment-3-9/clip_layers.csv", "segment-3-9/other_layers.csv"):
            (alone / name).write_text("x", encoding="utf-8")
        was = os.getcwd()
        os.chdir(alone)
        try:
            here = clear.set_aside(".", dry_run=True)
        finally:
            os.chdir(was)
        check(clear.tags(alone) == ["clip"] and clear.set_aside(alone, dry_run=True)["moved"] == ["clip_layers.csv"]
              and here["moved"] == ["clip_layers.csv"] and here["left"] == ["_mine.txt", "segment-3-9"]
              and clear.set_aside(alone / "segment-3-9", dry_run=True)["moved"] == ["clip_layers.csv"],
              "a folder with no marks, report or list has the tag every command gives it: its own name, or its video's folder's "
              "for a segment -- also when it is named as `.`", f"{here['moved']}; left {here['left']}")
        (twice / "clip_marks.json").write_text("3", encoding="utf-8")
        (twice / "clip_case.md").write_text("3", encoding="utf-8")
        real, moves = shutil.move, []

        def failing(src, dst):
            moves.append(src)
            if len(moves) == 2:
                raise OSError("the disk said no")
            return real(src, dst)
        clear.shutil.move = failing
        try:
            clear.set_aside(twice, when=datetime(2026, 11, 22, 11, 6))
            raised = False
        except OSError:
            raised = True
        finally:
            clear.shutil.move = real
        check(raised and (twice / "clip_marks.json").read_text(encoding="utf-8") == "3" and (twice / "clip_case.md").exists()
              and not (twice / clear.EARLIER / "2026-11-22_1106").exists(),
              "where one move fails the ones made are put back and the error is raised: all of it moves, or none of it")


def test_several_objects_are_a_case_each():
    """Jacob, 2026-10-06, after Galileo flyer 1's four things: "Is there a way ... to find/follow/measure
    multiple objects at once?" A case is one object; several objects are several cases, each in its own
    folder, made in turn by one command (`several.run_each`, which the window's queue also stands on), with
    one page that lists them. Held to `run`: an object measured in the queue is the object measured alone."""
    print("\nrun --each: more than one object in a video, a case each")
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    with tempfile.TemporaryDirectory() as td:
        TMP[:] = [td]
        clip, video = planted_video(td, TwoPlanted(n1=24, seen=range(1, 25)), "two")
        base, work = Path(td) / "two", Path(td) / "frames"
        for k, (truth, frames, why) in enumerate(((clip.truth, (2, 5), "the disc that crosses from the left"),
                                                  (clip.truth2, (9, 12), "the second disc, coming the other way, lower down")), 1):
            sets = [x for n in frames for x in ("--set", f"object@{n}={truth(n)[0]:.1f},{truth(n)[1]:.1f}")]
            rc, out, err = mcdonald("mark", video, "--no-window", "--n0", 1, "--n1", 24, "--out", base / f"object-{k}", "--workdir", work,
                                    *sets, "--why", why)
            if rc != 0:
                check(False, f"object {k}'s marks go in a folder of their own", err[-300:])
                return
        rc, out, err = mcdonald("run", video, "--each", base, "--workdir", work, "--skip", "integrity,symbology", "--json")
        d = as_json(out)
        ok = check(rc == 0 and d is not None and set(d) == ENVELOPE and d["command"] == "run" and len(d["results"]["objects"]) == 2,
                   "one command makes a case of each, and prints them in the envelope every command prints", f"exit {rc}")
        if not ok:
            print(err[-1200:])
            return
        rows = d["results"]["objects"]
        check(all(r["measured"] and r["followed"] and r["followed"]["frames"] >= 6 and r["bottom_line"] for r in rows)
              and d["results"]["states"] == {"object-1": "done", "object-2": "done"},
              "each was followed from its own marks and measured", "; ".join(f"object {r['object']}: {r['followed']}" for r in rows))
        check(all((base / f"object-{k}" / f"two_{x}").exists() for k in (1, 2) for x in ("case.md", "case.json", "autotrack.csv", "all_frames.jpg", "log.txt")),
              "each into its own folder: the report, the track and its sheet, and what was said while it was measured")
        page = base / "two_objects.md"
        text = page.read_text(encoding="utf-8") if page.exists() else ""
        check(Path(d["results"]["list"]) == page and "## Object 1" in text and "## Object 2" in text and "(object-2/two_case.md)" in text
              and text.count("not looked at yet") == 2 and "the second disc, coming the other way" in text,
              "and one page lists them: what each was chosen as, how far it was followed, its bottom line, and that nobody has "
              "yet looked at its track sheet", text[:80].replace("\n", " "))
        check(all(r["track_sheet_looked_at"] is False for r in rows) and all("provisional" in (base / f"object-{k}" / "two_case.md").read_text(encoding="utf-8") for k in (1, 2))
              and any("object 2: " in n and "track sheet" in n for n in d["needs"]),
              "nobody was asked about a track sheet, so each report is provisional and says what it needs")
        from mcdonald.report import Case
        heads = [Case.load(base / f"object-{k}" / "two_case.json").conclusion() for k in (1, 2)]
        check(all(f"- **{label}.** {head}" in text for label, head in heads) and all(r["conclusion"]["label"] == label for r, (label, _) in zip(rows, heads))
              and "**Segment:** 0:00.00 to 0:00.77 of the video, 0.8 s (frames 1–24)." in text and all(r["segment"] == [1, 24] for r in rows),
              "each object's line leads with its report's conclusion, where a bird is named, not the bottom line alone (a tester, "
              "2026-10-18), and the list says the segment of the video", heads[0][0])
        # the same object, measured alone: the same numbers
        a, b = rows[1]["frames"]
        alone = Path(td) / "alone"
        rc, out, err = mcdonald("run", video, "--marks", base / "object-2" / "two_marks.json", "--n0", a, "--n1", b, "--out", alone,
                                "--workdir", work, "--skip", "integrity,symbology", "--json")
        one = as_json(out)
        queued = json.loads((base / "object-2" / "two_case.json").read_text(encoding="utf-8"))
        same = one is not None and all(one["results"]["fields"][s] == queued["stages"][s]["fields"] for s in ("kinematics", "layers", "track")
                                       if s != "track") and one["results"]["bottom_line"] == rows[1]["bottom_line"]
        check(rc == 0 and same, "an object measured in the queue is the object measured alone with `run --marks`: the same fields, to the digit",
              f"v = {queued['stages']['kinematics']['fields'].get('v_px_per_s')} px/s over frames {a}-{b}")
        check((a, b) == (1, 24) and vf.Clip(video, work, 1, 24, extract=False).fps > 29,
              "over the frames its marks are on and two seconds either side, inside the video")
        # looked at afterwards: its line in the list follows
        rc, out, err = mcdonald("report", base / "object-1" / "two_case.json", "--i-looked")
        text = page.read_text(encoding="utf-8")
        check(rc == 0 and "its line in the list" in out + err and text.count("not looked at yet") == 1 and "looked at: the track is on the object" in text,
              "a track sheet looked at afterwards is said in that report and in its line of the list", (out + err).strip()[-90:])
        stamp = (base / "object-2" / "two_case.json").stat().st_mtime
        rc, out, err = mcdonald("run", video, "--each", base, "--workdir", work, "--skip", "integrity,symbology", "--objects", 3, "--json")
        d = as_json(out)
        text = page.read_text(encoding="utf-8")
        check(rc == 0 and (base / "object-2" / "two_case.json").stat().st_mtime == stamp and "looked at: the track is on the object" in text,
              "asked again, what has a report from the same marks is not measured again, and what was said of its sheet stands")
        # how many were looked for (Jacob, 2026-10-08), held against what was followed: on the list's first line, and as fields
        tally = (d or {}).get("results", {}).get("tally") or {}
        check(d is not None and d["results"]["asked"] == 3 and tally.get("followed") == 2 and tally.get("missing") == 1
              and "**You looked for 3 objects: 2 were followed; 1 was not found.**" in text.splitlines()[4]
              and tally["sentence"] in (out + err),
              "--objects 3 on two things found: the list's first line and the fields hold the count against what was followed, "
              "and nothing is invented to make the number", text.splitlines()[4][:80] if len(text.splitlines()) > 4 else text[:80])
        rc, out, err = mcdonald("report", base, "--index", "--json")
        ix = as_json(out)
        check(rc == 0 and ix is not None and [r["track_sheet_looked_at"] for r in ix["results"]["objects"]] == [True, False]
              and all(r["group"] is None for r in ix["results"]["objects"]),
              "report --index writes the list again from the folders, and gives it as fields")
        check("You looked for 3 objects" in page.read_text(encoding="utf-8") and json.loads((base / "two_objects.json").read_text(encoding="utf-8"))["asked"] == 3,
              "and the count is remembered by the list, so written again it still says it")
        rc, out, err = mcdonald("report", base, "--index", "--pdf")
        check(rc == 0 and (base / "two_objects.pdf").read_bytes()[:5] == b"%PDF-", "report --index --pdf: the list as one PDF beside it",
              f"exit {rc}; {err.strip()[-100:]}")
        rc, out, err = mcdonald("run", video, "--marks", base / "object-1" / "two_marks.json", "--objects", 2, "--workdir", work)
        check(rc == 2 and "--objects goes with --each" in err, "--objects without --each is refused: it counts the objects of a folder of them", f"exit {rc}")
        rc, out, err = mcdonald("run", video, "--each", base, "--marks", base / "object-1" / "two_marks.json")
        check(rc == 2 and "--marks cannot go with --each" in err, "--each with --marks is refused: each object's marks are in its own folder", f"exit {rc}")
        rc, out, err = mcdonald("run", video, "--each", Path(td) / "none", "--workdir", work)
        check(rc == 5 and "object-1" in err, "and a folder with no object in it is nothing to work on, said with what to put there", f"exit {rc}: {err.strip()[-80:]}")


def test_two_found_objects_said_to_be_one():
    """Jacob, 2026-11-22: "it would also be nice if the GUI had an option to indicate that two different found objects
    are actually the same one". Find lists what it saw, and one object seen twice is two rows and two folders.
    `several.join` (the window's "Same object as…"; here `run --each DIR --same N,M`) makes their marks one object's
    because someone says so: each mark keeps what it was recorded as, the marks file gains who said they are one and
    when, a frame both had marked at different places is reported, the old folders are set aside and nothing is
    deleted, and a group's member is refused. The one object is then measured as any other, and its report says on its
    face that it was made one and what the track did where the marks of one meet the next one's. Since 2026-11-28 each
    such seam is put to the test Find joins its rows by (method section 127): followed on from one object's marks
    alone the track arrives on the next one's first mark, and back, where they are one object; where they are not, it
    is lost or arrives off the mark, and the report says that no test here shows they are one."""
    print("\nrun --each --same: two found objects said to be the same one")
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    from mcdonald import clear, several
    with tempfile.TemporaryDirectory() as td:
        TMP[:] = [td]
        clip, video = planted_video(td, TwoPlanted(n1=24, seen=range(1, 25)), "two")
        base, work = Path(td) / "two", Path(td) / "frames"
        at = lambda truth, n, dx=0.0: f"object@{n}={truth(n)[0] + dx:.1f},{truth(n)[1]:.1f}"
        # one disc seen twice (objects 1 and 2, with frame 5 marked by both, 4 px apart), and the other disc (object 3)
        made = [("object-1", [at(clip.truth, 2), at(clip.truth, 5)], "the disc from the left, early"),
                ("object-2", [at(clip.truth, 5, 4.0), at(clip.truth, 8), at(clip.truth, 10)], "the disc from the left, later"),
                ("object-3", [at(clip.truth2, 15), at(clip.truth2, 18)], "the second disc, lower down"),
                ("object-4", [at(clip.truth2, 16), at(clip.truth2, 19)], "a point of a group")]
        rcs = [mcdonald("mark", video, "--no-window", "--n0", 1, "--n1", 24, "--out", base / name, "--workdir", work,
                        *[x for st in sets for x in ("--set", st)], "--why", why)[0] for name, sets, why in made]
        if not check(rcs == [0] * 4, "four objects' marks, each in a folder of its own", str(rcs)):
            return
        m2 = json.loads((base / "object-2" / "two_marks.json").read_text(encoding="utf-8"))
        m2["seen"] = [1, 14]                             # as Find's marks say the frames it was seen on
        (base / "object-2" / "two_marks.json").write_text(json.dumps(m2), encoding="utf-8")
        (base / "object-4" / f"two{several.GROUP}").write_text(json.dumps(dict(object=3, member=1, folder="object-3",
                                                                          members="object-3/two_members.csv", siblings=[])), encoding="utf-8")
        tree = lambda: sorted(str(p.relative_to(base)) for p in base.rglob("*"))
        before = tree()
        rc, out, err = mcdonald("run", video, "--each", base, "--same", "1,4", "--workdir", work)
        rc9, out9, err9 = mcdonald("run", video, "--each", base, "--same", "1,9", "--workdir", work)
        rc1, out1, err1 = mcdonald("run", video, "--marks", base / "object-1" / "two_marks.json", "--same", "1,2", "--workdir", work)
        check(rc == 2 and "Object 4 is member 1 of object 3's group" in err and "cannot be made one" in err and rc9 == 2
              and "There is no object 9" in err9 and rc1 == 2 and "--same goes with --each" in err1 and tree() == before
              and several.can_join(several.things(base), several.things(base)[2]) is not None,
              "a group's member is refused, and so is a group whose member is an object, a number that is no object, and "
              "--same without --each: exit 2 with a sentence, and nothing changed", err.strip().splitlines()[-1][:110])
        shutil.rmtree(base / "object-4")
        only = ("--only", "ingest,track,verify,kinematics,report")
        rc, out, err = mcdonald("run", video, "--each", base, "--same", "1,2", "--workdir", work, *only, "--json")
        d = as_json(out)
        j = ((d or {}).get("results") or {}).get("joined") or [{}]
        ok = check(rc == 0 and d is not None and len(j) == 1 and j[0].get("kept") == 1 and j[0].get("of") == [1, 2] and j[0].get("marks") == 4
                   and j[0].get("came_from") == {"1": 2, "2": 2} and j[0].get("both") == [5] and j[0].get("seen") == [1, 14]
                   and [r["object"] for r in d["results"]["objects"]] == [1, 3],
                   "run --each --same 1,2 makes the two one object, the lower number, before it measures: 4 marks, 2 from each, "
                   "the frame both had marked reported, the frames it was seen on carried; and --json says what was joined",
                   f"exit {rc}; {j[0].get('came_from')}; both {j[0].get('both')}; seen {j[0].get('seen')}")
        if not ok:
            print(err[-1500:])
            return
        into = Path(j[0]["into"])
        ms = mark.MarkSet("two", video, clip.fps).load(base / "object-1" / "two_marks.json")
        rec = ms.joined[-1] if ms.joined else {}
        check(into.parent == base / clear.EARLIER and sorted(p.name for p in into.iterdir()) == ["object-1", "object-2"]
              and (into / "object-2" / "two_marks.json").exists() and not (base / "object-2").exists()
              and sorted(p.name for p in base.iterdir()) == sorted([clear.EARLIER, "object-1", "object-3", "two_objects.json", "two_objects.md"])
              and several.things(base)[0].k == 1 and len(several.things(base)) == 2,
              "the two old folders are set aside whole in one dated folder under earlier/, and nothing is deleted; object 1's "
              "folder is made again", ", ".join(sorted(p.name for p in base.iterdir())))
        check(sorted(ms.marks["object"]) == [2, 5, 8, 10] and ms.marks["object"][5] == (round(clip.truth(5)[0], 1), round(clip.truth(5)[1], 1))
              and ms.how_of("object", 2) == "agent: the disc from the left, early" and ms.how_of("object", 10) == "agent: the disc from the left, later"
              and ms.seen == (1, 14) and rec.get("what") == "objects" and rec.get("of") == [1, 2] and rec.get("by") == several.BY_COMMAND
              and rec.get("marks") == {"1": [2, 5], "2": [8, 10]} and rec.get("both") == [5] and str(rec.get("when", ""))[:2] == "20",
              "its marks are theirs together: each still says what it was recorded as, object 1's mark is kept on the frame "
              "both had marked, and the file records who said they are one, when, and which marks came from which",
              f"{sorted(ms.marks['object'])}; by {rec.get('by')!r}")
        md = (base / "object-1" / "two_case.md").read_text(encoding="utf-8")
        said = next((ln for ln in md.splitlines() if ln.startswith("> **Objects 1 and 2 were made one object")), "")
        case = json.loads((base / "object-1" / "two_case.json").read_text(encoding="utf-8"))
        seams = (case.get("made_one") or {}).get("seams") or []
        check(said and md.index(said) < md.index("## Conclusion") and "because someone at the command line" in said
              and "said they are the same object" in said and "2 from object 1 and 2 from object 2" in said
              and "More than one of them had a mark on frame 5, at different places; object 1's was kept." in said
              and "Look at the track sheet." in said
              and [(s["before"], s["at"], s["of"], s["to"], s["reached"]) for s in seams] == [(5, 8, "object 1", "object 2", True)]
              and "made_one" not in json.loads((base / "object-3" / "two_case.json").read_text(encoding="utf-8")),
              "its report says on its face, above the conclusion, that the objects were made one, who said so, whose marks "
              "it was followed from, and where their marks meet; no other case's file has the field",
              said[:150] or md[:200])
        # the seam put to the test Find joins its rows by (method section 127): one disc's marks in two folders
        check([(s.get("asked"), s.get("arrives")) for s in seams] == [(True, True)] and seams[0]["forward"] <= 6.0
              and seams[0]["backward"] <= 6.0
              and "Followed on from object 1's marks alone, the track arrives on object 2's first mark." in said
              and "Followed back from object 2's marks alone, it arrives on object 1's last mark." in said
              and "This is the test Find uses to take two of its rows as one object." in said
              and "passes through the marks of both" not in said and "No test here checks" not in said,
              "one disc marked as two objects: followed on from object 1's marks alone, with no mark ahead, the link "
              "arrives on object 2's first mark, and back; the report says so, and that this is Find's test",
              f"{[(s.get('forward'), s.get('backward')) for s in seams]}; {said[-260:]}")
        page = (base / "two_objects.md").read_text(encoding="utf-8")
        row = d["results"]["objects"][0]
        check("- **made one object:** Objects 1 and 2 were made one object because someone at the command line" in page
              and "## Object 2" not in page and row["made_one"] and "arrives on object 2's first mark" in (row["made_one_said"] or "")
              and row["frames"] == [1, 24] and row["followed"] and row["followed"]["frames"] >= 6 and "Objects 1 and 2 are now object 1" in err,
              "the list says so on object 1's line, has no object 2, and the object was followed and measured over the frames "
              "of both", row.get("made_one_said", "")[:100])
        # two different objects, made one on someone's say all the same: one object in the record, and the report says what
        # the track did where their marks meet, whichever it was
        rc, out, err = mcdonald("run", video, "--each", base, "--same", "1,3", "--workdir", work, *only, "--json")
        md = (base / "object-1" / "two_case.md").read_text(encoding="utf-8") if (base / "object-1" / "two_case.md").exists() else ""
        said = next((ln for ln in md.splitlines() if ln.startswith("> **Objects 1 and 3 were made one object")), "")
        ms = mark.MarkSet("two", video, clip.fps).load(base / "object-1" / "two_marks.json")
        case = json.loads((base / "object-1" / "two_case.json").read_text(encoding="utf-8")) if md else {}
        seam = [x for x in (case.get("made_one") or {}).get("seams") or [] if x["at"] == 15] or [{}]
        told = ("The track does not join them at frame 15. Followed from object 1's mark on frame 10, it" in said if not seam[0].get("reached")
                else not seam[0].get("missing") or "Between frames 10 and 15 the track has no position on" in said)
        check(rc == 0 and said and md.index(said) < md.index("## Conclusion") and "4 from object 1 and 2 from object 3" in said
              and "Objects 1 and 2 had been made one the same way" in said and len(ms.joined) == 2
              and [x.k for x in several.things(base)] == [1] and len(list((base / clear.EARLIER).iterdir())) == 2
              and (seam[0].get("of"), seam[0].get("to"), seam[0].get("before")) == ("object 1", "object 3", 10) and told,
              "two different objects made one on someone's say are one object in the record, and the report says above its "
              "conclusion what the track did where their marks meet; the join before is still said",
              (said[said.find("Objects 1 and 2 had"):] or err[-300:])[:330])
        # ... and the seam test does not take them for one: disc 1 leaves the picture on frame 13, and disc 2 is 150 px
        # from disc 1's last mark (an anchored link passes through both all the same: section 112's "How it fails")
        check(seam[0].get("asked") is True and seam[0].get("arrives") is False and seam[0].get("forward") is None
              and "Followed on from object 1's marks alone, the track is lost before object 3's first mark, on frame 15." in said
              and "Followed back from object 3's marks alone, it" in said and "So no test here shows that they are one object." in said
              and "This is the test Find uses" not in said,
              "two discs made one: followed on from object 1's marks alone, the track is lost before object 3's first mark, "
              "and the report says that no test here shows that they are one object",
              f"{({k: seam[0].get(k) for k in ('forward', 'backward', 'arrives')})}; {said[said.find('Followed on'):][:240]}")
        # the seams, on drawn tracks: where the link from one object's last mark does not arrive at the next one's first
        from mcdonald import report, stages
        joins = [dict(what="objects", of=[1, 2], by=several.BY_WINDOW, when="2026-11-22T12:00:00-05:00",
                      marks={"1": [10, 20], "2": [40, 50]}, both=[])]
        marks = {10: (0.0, 0.0), 20: (10.0, 0.0), 40: (300.0, 200.0), 50: (310.0, 200.0)}
        track = {**{n: (float(n - 10), 0.0) for n in range(10, 31)}, **{n: (260.0 + n, 200.0) for n in range(40, 51)}}
        words = lambda seams: " ".join(report.made_one_said(dict(joins=joins, seams=seams)))
        lost = stages.seams(joins, marks, track, 9.0, {20: 0.4, 40: None, 50: 0.2})
        off = stages.seams(joins, marks, track, 9.0, {20: 0.4, 40: 37.2, 50: 0.2})
        fine = stages.seams(joins, marks, track, 9.0, {20: 0.4, 40: 1.0, 50: 0.2})
        none = stages.seams(joins, marks, {n: xy for n, xy in track.items() if n < 31}, 9.0, None)
        check([len(x) for x in (lost, off, fine, none)] == [1, 1, 1, 1] and (lost[0]["before"], lost[0]["at"], lost[0]["reached"], lost[0]["px"]) == (20, 40, False, None)
              and "The track does not join them at frame 40. Followed from object 1's mark on frame 20, it does not reach object 2's mark on frame 40." in words(lost)
              and off[0]["reached"] is False and "it passes 37 pixels from object 2's mark on frame 40." in words(off)
              and fine[0]["reached"] is True and fine[0]["missing"] == 9 and "Followed from those marks, the track passes through the marks of both." in words(fine)
              and "Between frames 20 and 40 the track has no position on 9 frames: the object was not seen there." in words(fine)
              and none[0]["reached"] is False and "does not reach object 2's mark on frame 40" in words(none)
              and words(fine).startswith("Objects 1 and 2 were made one object because a person, in the window, said they are the same object (2026-11-22).")
              and words(lost).endswith("No test here checks that they are one object. Look at the track sheet.")
              and report.made_one_said(dict(joins=[dict(joins[0], what="rows", by=several.BY_FIND)]))[0]
              == "Rows 1 and 2 of Find's list were taken as one object because a person, at Find's list in the window, said they are the same object (2026-11-22).",
              "where one object's marks meet the next one's, the report says what the track did: it does not reach the mark, it "
              "passes so many pixels from it, or it passes through both, with the frames between that have no position", words(off)[-140:])
        # the seam test's words, on drawn seams (`report.seams_tested_said`): both ways, one way lost, one way off, several
        # places, a side with a single mark
        test = lambda **k: {**fine[0], **dict(asked=True, forward=0.5, backward=0.8, arrives=True, forward_gate=6.0, backward_gate=6.0), **k}
        w = lambda *ss: words(list(ss))
        one, lost1 = w(test()), w(test(forward=None, backward=40.4, arrives=False))
        many, single = w(test(), test(before=50, at=60), test(before=60, at=70, backward=None, arrives=False)), w(dict(fine[0], asked=False,
                                                                                                                  forward=None, backward=None, arrives=False))
        check("Followed on from object 1's marks alone, the track arrives on object 2's first mark. Followed back from object 2's "
              "marks alone, it arrives on object 1's last mark." in one and one.endswith(report.SEAM_VERDICT["one"].format(rate=report.seam_rate_said()))
              and report.seam_rate_said((0, 452)) == "in none of 452 tries" and report.seam_rate_said((3, 1200)) == "in 3 of 1,200 tries"
              and "passes through the marks of both" not in one
              and "Followed on from object 1's marks alone, the track is lost before object 2's first mark, on frame 40. Followed "
              "back from object 2's marks alone, it arrives 40 pixels from object 1's last mark, on frame 20." in lost1
              and lost1.endswith("So no test here shows that they are one object. Look at the track sheet.")
              and "it is lost before object 1's last mark, on frame 60" in many
              and "Their marks meet at 3 places. The track gets there both ways at 2 of them." in many
              and "one of them has only one mark on its side, so the track cannot be followed from either one's marks alone" in single
              and single.endswith("No test here checks that they are one object. Look at the track sheet."),
              "where the seam was put to Find's test, the report says which way the track gets to the other's mark and which "
              "it does not, counts the places their marks meet, and says when a side has too few marks to test", lost1[-200:])


def test_a_newer_version_is_found_said_and_put_in_place():
    """At a start mcdonald asks GitHub what version main is, once a day, and only for a copy
    pip installed from there; the command line says it in one line on stderr, and the window's
    yes hands pip to a helper that waits for the window to close, then opens it again
    (Jacob, 2026-09-25). Here main is a file, and pip a script that leaves a note."""
    print("\nupdating: a newer version found, said, and put in place")
    import contextlib
    import io
    import time
    from mcdonald import __version__, update
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        main = td / "__init__.py"
        up = ".".join(map(str, update.key(__version__)[:-1] + (update.key(__version__)[-1] + 1,)))
        main.write_text(f'"""the package"""\n__version__ = "{up}"\n', encoding="utf-8")
        was = update.LATEST, update.STATE, update.installed_from, os.environ.pop(update.OFF, None), update.LATEST_PYPI
        update.LATEST, update.STATE = main.as_uri(), str(td / "state.json")
        try:
            update.installed_from = lambda: None
            check(update.newer() is None, "a working copy or a checkout is not checked")
            update.installed_from = lambda: "github"
            check(update.newer() == up, f"a copy from GitHub hears of {up}", str(update.newer()))
            main.write_text(f'__version__ = "{__version__}"\n', encoding="utf-8")
            check(update.newer() == up, "GitHub is asked once a day: what it said last holds until then")
            check(update.newer(now=time.time() + update.DAY + 1) is None, "a day on, it is asked again, and the same version is not newer")
            main.write_text(f'__version__ = "{up}"\n', encoding="utf-8")
            update.LATEST = (td / "gone.py").as_uri()
            check(update.newer(now=time.time() + 3 * update.DAY) is None, "no answer from GitHub is not a newer version")
            update.LATEST = main.as_uri()
            update.state_file().unlink()
            os.environ[update.OFF] = "1"
            check(update.newer() is None, f"{update.OFF} turns it off")
            del os.environ[update.OFF]
            update.remember(never=True)
            check(update.newer() is None, "and so does \"Don't ask again\"")
            # asked by hand (Help -> Check for updates, `mcdonald setup`; Jacob, 2026-10-22): now, whatever turned it off
            os.environ[update.OFF] = "1"
            update.remember(checked=time.time(), latest=__version__)
            check(update.now() == ("newer", up) and update.state()["latest"] == up,
                  "asked by hand, it asks now: not what it heard today, and whatever \"Don't ask again\" and the variable say; "
                  "what it hears is kept", str(update.now()))
            del os.environ[update.OFF]
            main.write_text(f'__version__ = "{__version__}"\n', encoding="utf-8")
            check(update.now() == ("newest", __version__), "the newest is said as such")
            update.LATEST = (td / "gone.py").as_uri()
            check(update.now() == ("unreachable", None), "no answer is said as no answer, not as the newest")
            update.LATEST = main.as_uri()
            update.installed_from = lambda: None
            pypi = td / "pypi.json"
            pypi.write_text(json.dumps({"info": {"version": up}}), encoding="utf-8")
            update.LATEST_PYPI = pypi.as_uri()
            check(update.now() == ("by hand", up), "a working copy is told PyPI's newest, and that it does not update itself")
            update.installed_from = lambda: "github"
            main.write_text(f'__version__ = "{up}"\n', encoding="utf-8")
            update.state_file().unlink()

            # a copy from PyPI asks PyPI, and updates from there (no git needed)
            pypi = td / "pypi.json"
            pypi.write_text(json.dumps({"info": {"version": up}}), encoding="utf-8")
            update.LATEST_PYPI, update.installed_from = pypi.as_uri(), lambda: "pypi"
            check(update.newer() == up and update.command()[-1] == "mcdonald",
                  "a copy from PyPI hears of it from PyPI, and pip updates it from there", " ".join(update.command()[-3:]))
            update.state_file().unlink()
            update.installed_from = lambda: "github"
            check(update.command()[-1].endswith("git+" + update.REPO), "a copy from GitHub is still updated from GitHub")

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                update.tell_cli(update.Check())
                update.tell_cli(update.Check())
            said = err.getvalue()
            check(said.count(f"version {up} is out") == 1 and "pip install --upgrade" in said,
                  "the command line says it once a day, on stderr, with the command", repr(said))

            # The helper: it waits for the window's process, runs pip, and opens the window again;
            # with no display it does all that with no window of its own.
            hidden = {k: os.environ.pop(k) for k in ("DISPLAY", "WAYLAND_DISPLAY") if k in os.environ}
            try:
                for works in (True, False):
                    note, opened = td / f"pip-{works}", td / f"opened-{works}"
                    window = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(2)"])
                    pip = [sys.executable, "-c", f"import pathlib, sys, time; pathlib.Path({str(note)!r}).write_text(str(time.time())); "
                                                 f"print('pip ran'); sys.exit({0 if works else 1})"]
                    again = [sys.executable, "-c", f"import pathlib; pathlib.Path({str(opened)!r}).write_text('x')"]
                    log = update.start(cmd=pip, again=again, pid=window.pid)
                    closed = None
                    # up to 30 s: 4 s of it are fixed (the stand-in window's 2 s, and the helper's own 2 s after it on
                    # Windows), then two Python processes start; a slow Windows runner ran past 10 s once (run 115)
                    for _ in range(300):
                        if closed is None and window.poll() is not None:
                            closed = time.time()
                        if (opened.exists() if works else log.exists() and "\npip ran" in log.read_text(encoding="utf-8")):
                            break
                        time.sleep(0.1)
                    window.wait()
                    ran = note.exists() and float(note.read_text(encoding="utf-8")) >= (closed or 0) - 0.5
                    if works:
                        check(ran and opened.exists(), "a yes: pip runs after the window closes, then the window opens again")
                        check(not log.parent.exists(), "and the helper leaves nothing behind", str(log.parent))
                    else:
                        time.sleep(0.5)
                        check(ran and not opened.exists() and "pip ran" in log.read_text(encoding="utf-8"),
                              "if pip fails the window is not reopened, and what pip said is kept", str(log))
                        shutil.rmtree(log.parent, ignore_errors=True)
            finally:
                os.environ.update(hidden)
        finally:
            update.LATEST, update.STATE, update.installed_from, update.LATEST_PYPI = was[:3] + was[4:]
            if was[3] is not None:
                os.environ[update.OFF] = was[3]
            else:
                os.environ.pop(update.OFF, None)


def main():
    print("mcDonald UAP Toolkit — the command line alone")
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{'ALL PASS' if not FAIL else str(len(FAIL)) + ' FAILED: ' + ', '.join(FAIL)}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):           # a pipe or a log file on Windows is cp1252, and the checks' names have arrows
        _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
