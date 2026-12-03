# Handoff: `mcdonald capture` (branch `capture`, from 2026-12-02)

Jacob, 2026-12-02: "could mcDonald include a 'capture' feature that records the video/audio stream directly, and then
allows the saved record to be used in analysis? ... I have an upcoming flight where I'd like to make an onboard
recording to test mcdonald audio". Then: "Start mcdonald capture on a branch."

- **Worktree** `/hugespace/models/mcdonald-capture`, branch `capture`, from `rel-0.6` c03644e (the 0.6.0 release line).
  Merging, releases and pushing are Jacob's word.
- **Scratch** `/scratch/mcdonald/capture-2026-12-02/` (trial recordings and logs; nothing there is needed).
- **What it is**: docs/method.md section 136; IDEAS.md CP1-CP7; README-technical's "Recording here (`capture`)".
- **Files**: `src/mcdonald/capture.py` (no interface in it but `main`), `cli.py`'s COMMANDS row,
  `tests/test_capture.py` (67 checks, no device), the suite in tools/suites.sbatch, platforms.yml, suites.yml and
  tools/suite_counts.tsv.

## State

Built and tested on ffmpeg's test sources only. `mcdonald capture --list` on arthur sees its USB camera (Motion JPEG,
`/dev/video0`; `/dev/video1` is the camera's metadata node, left out) and its microphones through PulseAudio (the USB
microphone interface is the default). No real device has been recorded by a session, on purpose: a recording of
arthur's room is Jacob's to make.

## Next, in order

1. **CP4, a real recording on arthur by Jacob**: `mcdonald capture --audio default --seconds 30`, then with the camera
   (`--video 1 --audio default --seconds 30`, clap once in view). Read the record for: frames lost, the sound's start
   against the picture's (the clap's frame against its sound), the levels against the interface's own meter, and
   whether PulseAudio's two channels of a mono microphone came out as one. Then `mcdonald audio FILE`.
2. **CP2, the window's page.** `capture.record(plan, stop=Event, tick=fn)` is there for it: device pickers from
   `capture.sources()`, a level meter from `tick`'s `peak_db`, Start/Stop setting the event from the GUI thread, the
   warnings as they come, the recording opened as a video afterwards. Card rules: teal until done, the oval saying
   `capture`, boxes as tall as their content.
3. **CP3, `integrity` reading the record** (the SHA-256 against the file, the start, the devices).
4. The Mac and Windows testers: AVFoundation and DirectShow are built from ffmpeg's printed lists only.

## For the flight (whatever the state of the branch)

A laptop with a USB microphone: `mcdonald capture --audio default --platform aircraft --note "flight, seat, engines"`.
The lid closed stops the recording (the computer sleeps); the part file survives and `--finish` makes the file. Record a
long stretch at cruise, and the climb and the descent. The flight number gives the type and registration, and an ADS-B
track later. A phone's video beside it, with a clap at the start, gives the phone's chain against a clean one.

## Found on the way

`audio` on a tone with no noise under it reads the 16-bit rounding's lines (every multiple of 40 Hz for 440 Hz at
48 kHz) as mains, an aircraft's 400-Hz power and tape sidebands (IDEAS CP7, measured): a question for the audio stage,
not for capture. The test tone carries faint pink noise since.
