# Handoff: `mcdonald capture` (branch `capture`, from 2026-12-02)

Jacob, 2026-12-02: "could mcDonald include a 'capture' feature that records the video/audio stream directly, and then
allows the saved record to be used in analysis? ... I have an upcoming flight where I'd like to make an onboard
recording to test mcdonald audio". Then: "Start mcdonald capture on a branch."

- **Worktree** `/hugespace/models/mcdonald-capture`, branch `capture`, from `rel-0.6` c03644e (the 0.6.0 release line).
  Merging, releases and pushing are Jacob's word.
- **Scratch** `/scratch/mcdonald/capture-2026-12-02/` (trial recordings and logs; nothing there is needed).
- **What it is**: docs/method.md section 136; IDEAS.md CP1-CP7; README-technical's "Recording here (`capture`)".
- **Files**: `src/mcdonald/capture.py` (no interface in it but `main`), `cli.py`'s COMMANDS row,
  `tests/test_capture.py` (78 checks, no device), the suite in tools/suites.sbatch, platforms.yml, suites.yml and
  tools/suite_counts.tsv. The window's page (CP2): `src/mcdonald/capture_qt.py`, the `record` row in `actions.py`,
  small edits in `mark_qt.py` and `sound_qt.py`, test_gui's `drive_record`.

## State

**2026-12-03, Jacob's first real recordings** (`/scratch/capture-20261203-173138Z.flac`, `...173224Z.mkv`; method 136):
the microphone alone was right (quiet: loudest -44 dBFS). The camera with the microphone **lost all its sound**: the
camera's frames were on the kernel's time since boot, the sound on the computer's clock, and the second pass cut the
sound away while the record gave the part file's levels. Fixed (Video4Linux `-timestamps mono2abs`, first times from the
packets, the final file held against the part before the part is deleted, levels from the final file) and tested (71
checks). The camera gave 7.7 frames a second (likely a dim room); a slow camera is now warned of.

**The retake** (`/scratch/capture-20261203-190400Z.mkv`, brighter room, `--rate 30`, the microphone turned away from
the clap): all the sound kept, 0.52 s after the picture, one clock; the clap's sound (4.528 s) within a frame of the
hands meeting (frame 4.512 s; 128-ms frames then). The camera went from 7.7 to 15.5 frames a second as its exposure
settled; the record had called that 48 lost frames, now fixed (steps held against their neighbours, `rates`,
`rate_held`). The clap's -34.6 dBFS says nothing of the gain: the microphone faced away. CP4 on Linux is done.

Built and tested on ffmpeg's test sources first. `mcdonald capture --list` on arthur sees its USB camera (Motion JPEG,
`/dev/video0`; `/dev/video1` is the camera's metadata node, left out) and its microphones through PulseAudio (the USB
microphone interface is the default). No real device has been recorded by a session, on purpose: a recording of
arthur's room is Jacob's to make.

**CP2, the window's page, built 2026-12-03** (c5a09e3, counts 754df8b; method 136, "The window's page"), by the
session that had built redact-gui, after a /clear: File -> Record a video or sound…, after Open a shared file…, and a
quiet Record… on the start page (both live with no video open). A page (`capture_qt.RecordPage`) with one card (`RecordCard`):
- *Choices:* the camera, the microphone (looked for in a thread; ffmpeg's test pattern and tone last), where the
  microphone is, a note, the folder (`recordings` in the storage folder), and, folded, the camera's size and rate.
  The last choices are remembered (settings `record/*`).
- *Recording:* Record becomes Stop. A level meter sits beside the `capture` oval, warnings come as they happen, and
  the camera's view shows four times a second (`Plan.preview`: a third output of the same ffmpeg, on Linux and Mac
  only). The page cannot be closed while it records.
- *Result:* ✓ grey, conclusion first, warnings under it, the rest under More. Then Open the recording, or for sound
  alone Measure the sound (the sound page now takes a file other than the open video's: `sound_qt.show(video=,
  title=)`). A `.part.mkv` in the folder is offered to be made into its file, and closing the window mid-recording
  stops it and waits for its file.
- *Found on the way:* PipeWire's PulseAudio records from a source name it does not know, with no error. So `record`
  now refuses a PulseAudio source that is no longer listed (`_gone`). **A test of mine recorded a few seconds from
  arthur's default microphone that way before I knew** (2026-12-03, a stand-in source named `in.nothing`): it went to a
  temporary folder and was deleted unexamined. test_gui's stand-in devices are now never recorded.
- *Tests:* test_capture 72 -> 78; test_gui 888 -> 929, of which drive_record has 40 and its tooltip check 1. The counts
  are in tools/suite_counts.tsv. One run of test_gui (82126, beside redact-gui's suites) failed 7 checks of drive_one_button's
  Start over, just after its Stop; two reruns on the same commit passed: a timing flake, not this branch's.
- *Screenshots:* `/scratch/mcdonald/capture-2026-12-02/cp2/record-{1-ready,2-recording,3-done}.png` (offscreen, test
  sources). `MCDONALD_RECORD_SHOT=DIR` makes drive_record save them.
- *To try it on arthur:* `cd /hugespace/models/mcdonald-capture && PYTHONPATH=$PWD/src python3 -m mcdonald.gui`, then
  Record… (a relative PYTHONPATH from another folder runs main's install).
- *The start page's row* (Jacob's screenshot, 2026-12-03): with Record… the fourth button, "Open by catalog name…" was cut
  in arthur's desktop font; the column (620) now widens to what the row needs (651 there; `HomePage._fit`, 138b1df).

## Next, in order

1. **Jacob looks at the Record page** (the screenshots, or the window on this branch) before anything merges. Open
   choices: (a) the first time, the first camera is chosen with the default microphone; sound alone first instead?
   (b) recordings go to `<storage>/recordings`; (c) no view of the camera before Record (only while recording), and
   none on Windows; (d) a first line under the card's heading? It has "Record a camera, a microphone or both, to a
   file that mcdonald measures."
2. **CP3, `integrity` reading the record** (the SHA-256 against the file, the start, the devices).
3. The Mac and Windows testers: AVFoundation and DirectShow are built from ffmpeg's printed lists only. The window's
   page is tested on them by CI only once this branch runs there (drive_record records ffmpeg's test sources).
4. **Integration, DONE late 2026-12-03:** see docs/handoff-redact-gui.md, "Next: to finalize and merge", for the
   commits, the tests and what is left for 0.6.1. What was planned: `rel-0.6.1` from v0.6.0,
   `redact-gui` then `capture` merged in on Jacob's word. This branch's `mark_qt.py` edits, kept away from
   redact-gui's: HomePage's open-button tuple and its unpack (`record_button`), `ANYTIME` gains "record", the
   handlers' last line (`"record": self.record`), `record()` right after `open_by_id`, and two lines in `closeEvent`
   after `_stop_all`. test_gui's driver list: `(drive_record, (td,))` after `drive_sound`, and redact's `drive_redact`
   goes before it (CP2's section after drive_redact, as agreed). test_gui's count after both: 888 + 41 + 41 = 970 if
   neither moves the other's, to be confirmed by the rerun. redact-gui's 41 includes the "leave out" ticks, note and
   viewing copy (built by the SI 2 session, approved by Jacob 2026-12-03; committed on redact-gui as 7154ac3, local
   only; its suites passing in job 82116). suite_counts.tsv on merge: test_gui 970 after the rerun, test_capture
   78 from here, test_redact 71, test_measurement 855 and test_phone 62 from redact-gui (6314fb0's ffmpeg 8/9 checks,
   not on this branch), both comment lines kept.

## For the flight (whatever the state of the branch)

A laptop with a USB microphone: `mcdonald capture --audio default --platform aircraft --note "flight, seat, engines"`.
The lid closed stops the recording (the computer sleeps); the part file survives and `--finish` makes the file. Record a
long stretch at cruise, and the climb and the descent. The flight number gives the type and registration, and an ADS-B
track later. A phone's video beside it, with a clap at the start, gives the phone's chain against a clean one.

## Found on the way

`audio` on a tone with no noise under it reads the 16-bit rounding's lines (every multiple of 40 Hz for 440 Hz at
48 kHz) as mains, an aircraft's 400-Hz power and tape sidebands (IDEAS CP7, measured): a question for the audio stage,
not for capture. The test tone carries faint pink noise since.

## Agreed with the redaction session (2026-12-03)

Jacob wants the redaction card and the capture page in the window together, in one 0.6.x release. The redaction
session ("mcDonald: Redaction GUI", branch `redact-gui`, worktree /hugespace/models/mcdonald-redact-gui) and this one
agreed on the following:

- **Method sections:** 136 is capture's, 137 redact's.
- **The menu row:** CP2 adds `record`, File, "Record a video or sound…", right after "Open a shared file…"
  (`open_share`). It has no shortcut and no FIRST_RUN line unless Jacob asks for one.
- **The start page:** a quiet "Record…" button joins the open buttons (mark_qt.py, the `for text, act, main in (...)`
  tuple and the `self.buttons` unpack). The page itself lives on the start page and in a new `capture_qt.py`, not in
  an opened video's right column; redact's card sits there, beside `share_card`, and FrameView gains its box mode.
- **mark_qt.py edits:** message the redaction session before the first one. (CP2 was built by that session itself,
  after a /clear, so there was no one to message: its edits were placed away from redact-gui's, listed under Next 4.)
- **The card's pattern, shared with redact:** the job runs in a thread; Cancel is a `threading.Event`; a `clip.Stop`
  shows as the card's sentence; the card is teal until done, then ✓ grey (BusyCard.finish), with the oval
  `command="capture"`.
- **Integration:** a branch `rel-0.6.1`, cut from v0.6.0 once it is tagged; each branch merges in (merge, not rebase),
  on Jacob's word. Whoever merges second reruns test_gui and rewrites its count.
- **Merge conflicts, resolved by keeping both:**
  - the CHANGELOG's two Unreleased entries;
  - the IDEAS rows at the table's end;
  - the CI lists, as "test_satellites test_capture test_redact test_measurement test_gui";
  - suite_counts.tsv's comment lines (redact writes its note on a new line).
- **redact-gui is built** (2026-12-03): ee1ff8e (code b80c975), not merged. It takes test_gui from 888 to 915 (1
  SKIP) and adds test_redact at 54. Its mark_qt.py edits are a `Blackout` item; FrameView's box mode (`boxed`,
  `boxing`); `redact_card` in `_reset`, `_stop_all` and `free()`; `"redact"` on handlers()' open_share/share line; and
  redact_video/start_boxing/stop_boxing/_boxed just before "# -- finding the object". None of them is near HomePage's
  open buttons. On merge, method.md's end is to be resolved as 135, 136, 137. CP2's own test_gui section comes after
  drive_redact.

