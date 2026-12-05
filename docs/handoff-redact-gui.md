# Handoff: a redaction card in the window (`mcdonald-gui`), for people who would otherwise use PowerPoint (2026-12-03)

## Now (2026-12-05): 0.6.1 released; WG5 and CP8 for 0.6.2

- **0.6.1 RELEASED 2026-12-05** (Jacob: "go ahead and push/release"). Tag v0.6.1 = d1896c0, main = dbaf285 (its version
  DOI 10.5281/zenodo.24862101 in CITATION.cff). The GitHub release carries the CHANGELOG entry; PyPI and the site went
  out from the tag. A fresh install from PyPI: 98 modules import, `mcdonald setup` Ready. Merged into rel-0.6.2 and
  dev-0.7 by the round's coordinator (session mcdonald-e0).
- **WG5** (merged into rel-0.6.2, 37d2d38): `redact._watched`, `capture.record`'s fallbacks and `capture._run` end
  ffmpeg with `clip.end`, so a stop on Windows behind Chocolatey's shim ends the real ffmpeg (method 138).
- **CP8, the Record page's view of the camera** (branch s062-preview; Jacob saw it on his Razer Kiyo Pro Ultra and
  approved it 2026-12-05; the coordinator merges it): `select` as frames come, up to 30 a second, the window looking
  every 15 ms. Measured on the camera: 402 ms behind at 4 a second before, 63 ms now; the recording unchanged (method
  136). Also on the branch, test_capture's unheard-stop check waits for 64 KB on the disk (wg1's run 161).
- Measuring scripts and notes: /scratch/mcdonald/round-062-2026-12-04/preview/.
- To try a branch's window, give the worktree's full path: `PYTHONPATH=/hugespace/models/mcdonald-<branch>/src
  python3 -m mcdonald.gui`. A path that names no folder runs main's install without an error (Jacob's first try of CP8).
- Open, not this session's: SI 2's option 4 (the plain ffmpeg command) needs `-movie_timescale` when a stream starts
  late and `-movflags +use_metadata_tags` for a file with QuickTime keys (his manuscript); fs054 (98 pairs of frames
  share a time stamp) stays refused.

## State (2026-12-03, end of the first session)

**Built on branch `redact-gui`** (worktree `/hugespace/models/mcdonald-redact-gui`): `redact` (9f4dd1b, the handoff
160512f) with **rel-0.6 merged in** (6314fb0, as 1b6cbfc), so the card is built on the window that goes out in 0.6.x
beside capture's. `redact` itself is unchanged and can still be merged into main alone, if SI 2 must go out first.

- **Cancel in `redact`** (c4dbaa6): `redact(stop=Event)`, `check(stop=, progress=)`, `Cancelled`; the copy is written
  as `<stem>.part<suffix>` and renamed when whole. test_redact 54 checks.
- **The card**: `src/mcdonald/redact_qt.py` (`RedactCard`, `Picture` for the upright/stored turn), File -> Redact this
  video… (`actions.py`, after Share for review), `FrameView.boxing` and `Blackout` in `mark_qt.py`, the window's
  `redact_video`, `start_boxing`, `stop_boxing`, `_boxed`. The copy is written as `<tag>_redacting.<ext>`, checked,
  then named `<tag>_redacted.<ext>` in the video's own folder (a segment's folder's parent).
- **Tests**: test_gui's `drive_redact` (32 checks): boxes at two zooms to the pixel, a segment's video with sound and a
  place in its tags, the copy decoded again, Cancel keeping the earlier copy byte for byte, a phone video stored on its
  side, two refusals, the one-sentence intro, the pointer and the fold under More. Method section 137 (reserved with the capture session, which has 136). CHANGELOG: a paragraph
  in redact's entry. CI lists: test_redact after test_satellites.
- **Screenshot** of the card after a redaction: `/scratch/mcdonald/redact-gui-2026-12-03/redact-card-folded.png`
  and `redact-card-folded-open.png` (offscreen, a test video; the result folded under More, then opened). `MCDONALD_REDACT_SHOT=PATH` makes drive_redact save one.

**Coordination with capture** (session "mcDonald: Capture feature", 2026-12-03; both want the window in one 0.6.x):
capture's row is `record`, File, "Record a video or sound…", after "Open a shared file…", on the start page
(`capture_qt.py`); it does not touch `FrameView` or the share card. Integration: a branch `rel-0.6.1` cut from v0.6.0
once it is tagged, both merged in (merge, not rebase), only on Jacob's word; whoever merges second reruns test_gui and
writes its count. Expected conflicts, each resolved by keeping both: the CHANGELOG's two Unreleased entries, the CI
lists (`... test_satellites test_capture test_redact test_measurement test_gui`), suites.sbatch (`... test_satellites
test_capture test_redact`), suite_counts.tsv's comment lines (each on its own line), method 136 then 137.

**Open, for Jacob:**
1. ~~Look at the card in the window~~: seen 2026-12-03, "looks great". He asked for one grey sentence under the
   heading and a pointer other than the diagonal double arrow; he chose a cross with a small black box (done,
   `redact-card-first-look.png` and `box-cursor-4x.png` beside the screenshot).
2. Start this segment over (`clear.set_aside`) moves a whole video's `<tag>_redacted.<ext>` and its record into
   `earlier/` with the rest of the results, since they start with the tag. Keep them where they are, as a shared
   file's thread is (`clear.KEEP`)? Not changed.
3. SI 2: a line on the card, once it ships (the handoff's rule: ask first).

## The sound's choice (2026-12-04, on `redact-gui`, not yet in rel-0.6.1)

Jacob: "add a tone option to --mute, as SWGDE recommends ... allow toggle between full sound, mute, and tone redact".
`redact-gui` was moved up to rel-0.6.1 (61c1d76) and holds one commit more:
- `--tone T0-T1`, and `all` for the whole sound with `--mute` or `--tone` (`redact.mute(tone=)`, `aac_tone`);
- the card's "Sound in the copy:" Full sound (as it starts), Mute, Tone (`redact_qt.SOUND`, `RedactCard.sound`);
- the check measures each silent or tone span (`tone_left`, `TONE_CLEAN`), PCM is compared by its bytes, and
  `--mute` takes coded silence. Method 137 has a block on all of it, with the judgement calls.
- Tried on ten real recordings (the field set, seven encoders): the check's defects with real sound are fixed
  (method 137: stream numbers, time bases, a long first packet, PCM's packets, coded silence).
- test_redact 113, test_gui 985 (drive_redact 55).
- Later on 2026-12-04 (the maintainer: "This looks great!", and two things): the card's label is "Describe what was
  redacted, for the note released with the copy:", and SI 2 has a fourth option, first, for commercial forensic
  software (so the window is option 2, the command option 3, plain ffmpeg option 4). For that option `--check` takes
  `--box` and `--track` for a copy that has no record. test_redact 117; test_gui stays 985.

**Found on those recordings, fixed 2026-12-04** (the maintainer: "fix the three copy-differs cases first, then
proceed with the rest"; method 137, "Not the sound's"). Each had made the card say "The copy differs from the original
in more than the boxes" for any redaction of the file; each now ends in "Redaction successful", and test_redact (126)
holds each on a drawn file, every new check seen to fail on the code before:
1. A picture that starts off a whole millisecond (fs063, Twitter; B-frames and no edit list): `mp4_clock` sets the
   movie's clock so every stream's start is a whole number of ticks (`-movie_timescale`, the least common multiple of
   1000 and the starts' denominators; 45000 for fs063), in the copy, the viewing copy and a copy with no box. The
   picture's own clock, tried first, moved a late sound by a fraction of a sample on Cannon's ffmpeg 9.0.2 (test_redact
   failed there, not on arthur's 7.1.5). **SI 2's plain ffmpeg command (step 4) needs `-movie_timescale M` when a
   stream starts after 0** (Jacob's manuscript, not changed here).
2. A creation time of exactly 1970-01-01T00:00:00 (fs081): ffmpeg writes it as none; `keep_created` writes it into the
   copy's mvhd, tkhd and mdhd after ffmpeg, unless the tag is left out.
3. QuickTime's keys (fs022, Final Cut): `-movflags +use_metadata_tags` when the original has a `keys` box
   (`stores_keys`), and only then. SI 2's plain command would need it for such a file. ffmpeg then writes the creation
   time as a key as well as in the header boxes, and ffmpeg 9 reads back both (fs022 "differs" on Cannon): a time
   held in the header boxes alone is kept out of the keys and written into the boxes by `keep_created`; one held as a
   key stays a key. Left, unseen by the check: fs022's title text
   item (`©nam`) comes out as a key named `title`, since ffmpeg writes no text items with keys (its
   com.apple.quicktime.title key is carried as it was).
4. Found redacting all 94 field files again: a WMV's copy (fs006, fs007, the Navy's GIMBAL and GOFAST) was H.264 in
   ASF, which keeps no frame times, so it could not be checked: such copies go into Matroska (`TIMED`), and the check
   compares tag names whatever their case (Matroska writes them in capitals).
5. Also found then: a picture of odd height in 4:2:0 (fs085, 320 x 241), which x264 refuses: copied in FFV1, and from
   an MP4 into QuickTime, which keeps the original's clock (Matroska's 1 ms would move the frames).

All 94 field files redacted again on the final code (183 redactions: a box with a viewing copy, and a mute with no
box for each MP4 and MOV; /scratch/mcdonald/redact-copydiffers-2026-12-04/, summary_final3.txt): 178 successful;
refused as they should be: fs004 and fs078 (their own frames carry no time stamps), fs093 (an MP3), fs066's mute
(HE-AAC); **open, not fixed:** fs054 (NBC News) gives 98 pairs of its frames one time stamp each, which no copy can
keep, and the check says so ("only 763 at their own time"). test_redact 126 passes on arthur's ffmpeg 7.1.5 and
Cannon's 9.0.2; each new check was seen to fail with its fix taken out, on the version where the fault shows.

Open, for Jacob: look at the card (`redact-card-sound*.png` beside the other screenshots, or the branch's window);
the tone's numbers (1000 Hz, -20 dB; -12 dB inside a span longer than 3 s, but for its first and last half second)
are choices of mine, not the guideline's; SI 2 would need a line on the choice (his manuscript). Then the commit
goes into rel-0.6.1 (the 0.6.1 session offered to merge it and rerun the counts), and test_redact runs on Cannon's
ffmpeg 9.0.2 as before.

## 0.6.1, ready for Jacob's look and the tag (2026-12-04)

`rel-0.6.1` (worktree /hugespace/models/mcdonald-rel061), local only, not pushed but to the CI branches; its head for
the tag is the commit after 1b58f4b that adds these lines (docs only):
- 7b09fe4 fixes the three copy-differs cases and two more (above, "Found on those recordings, fixed");
- 2643de4 is version 0.6.1 dated 2026-12-04 in the seven places, the CHANGELOG's two Unreleased entries made one
  `## 0.6.1` entry with a short summary and the two as sections;
- then the counts (test_redact 126) and this section (be5eb03);
- then, on Jacob's word relayed by session mcdonald-e0 (2026-12-04: the audio paper's code of record and versions-rate
  INTO 0.6.1 before the tag): 844ff46 merges audio-paper 86f52a4 (quiet speech read raised; test_audio 419), fb23ae8
  merges versions-rate 52be343 (a converted frame rate; test_camera 175, test_golden 318). Their CHANGELOG lines are
  sections of 0.6.1's entry. The release test on fb23ae8 (run 20261204-144920-rel-0.6.1-fb23ae8): 36 suites, 5,786
  PASS (job 83293), golden 318 (job 83292), the four exercise pages; every count as recorded.

Tests on that tree:
- arthur's release test (run 20261204-140729-rel-0.6.1-33516bb-wip, the same files as 2643de4): 36 suites, 5,776
  PASS, job 83287; golden 317, job 83286; all four exercise pages pass.
- Cannon's lanes (ffmpeg 9.0.2, run 20261204-115706, before the last creation-time change) pass but for test_gpu's
  usual stand-in check; test_redact 126 passes there on the final code (job 66149289).
- Mac and Windows CI: runs 142/143 on 2643de4 FAILED test_capture, test_redact and test_gui on both runners, all
  from ffmpeg 9.1 (Homebrew's, gyan.dev's) or Windows. 865e42c fixes them:
  - capture: ffmpeg 9.1 takes `-thread_queue_size` for an output only and refuses a command that gives it before an
    input, so nothing was recorded; `capture.input_queue()` asks ffmpeg once;
  - the window: "saves to <folder>" under the right column is a FolderLabel, which wraps after "\" as Qt already does
    after "/" (a Windows temp folder widened the column past the window; the redaction card's width check caught it);
  - test_redact on Windows printed "⚠" into a cp1252 log (its main guard and test_capture's now write UTF-8, as
    test_cli's does); on the Mac, 9.1's AAC encoder does not end on a 7-byte frame, so the check counts the frames
    too small for the tone from the file.
  Runs 144 (macOS) and 145 (Windows) on 865e42c PASS every suite (test_gui 931 and 880, test_capture 79, test_redact
  126).
- arthur's release tests of 865e42c and 173430d, on a loaded arthur: the first was cut at its time limits (test_audio at
  410 of 419, golden at 224 of 318; every suite that ended passed); the second failed seven of test_gui's Start over
  checks. That is a race older than 0.6.1, fixed in 9144a5e: MeasurePanel._finished updated the card while the
  measuring thread was still returning, so running() was True, Start over stayed grey and nothing asked again.
  running() is now False once `_finished` has run; test_gui holds the thread alive after its `done` so the slow order
  happens every time (seen to fail with the old measure_qt). Cannon's footage test on 173430d (ffmpeg 9.0.2): 297 PASS,
  0 FAIL, 12 SKIP (PR166 and the aircraft sound files are not in Cannon's copy of the footage, as on every Cannon run).
- **The tests of record for 0.6.1, on 9144a5e** (1b58f4b adds only the counts): arthur's release test, run
  20261204-212529-rel-0.6.1-9144a5e: 36 suites, 5,789 PASS (job 84483; test_capture 79, test_gui 987), golden 318
  (job 84482), the four exercise pages; Mac and Windows CI runs 152 and 153 PASS every suite (test_gui 932 and 881).
- Known on Windows, fixed in 0.6.2 and not in 0.6.1 (session mcdonald-e0's WG1): a stopped extraction stops only
  Chocolatey's ffmpeg shim; the real ffmpeg.exe, its child, writes on, and `_ffmpeg` waits for it (since 0.6.0). The
  fix (`clip.end`, taskkill /T) is on rel-0.6.2.

2026-12-05, on Jacob's pointer to this section: 22c9dcf points method's drift record and open-questions' strand
reports at /hugespace/local/mcdonald-rel-0.6-records (the 0.6.0 scratch folder is gone); e8195d9 dates 0.6.1
2026-12-05 in the four places (test_reduction ALL PASS through srun). The head for the tag is the commit that adds
this paragraph (docs only); its code and tests are 9144a5e's. main (a566d2b = origin/main) fast-forwards to it; no
window was open, and the running Slurm jobs (the catalog strand's batch) import a snapshot, not main's checkout.
Find's code (propose, find*, autolink) is unchanged since v0.6.0, so no SkyBench or C-TAP row is due for 0.6.1.

Left, Jacob's: look at the window on rel-0.6.1 (`cd /hugespace/models/mcdonald-rel061; PYTHONPATH=$PWD/src python3
-m mcdonald.gui`); if he releases on a day other than 2026-12-05, move the date in the four places again. Then, as
for 0.6.0 (the tag and a public push are his):

    cd /hugespace/models/mcdonald
    git merge --ff-only rel-0.6.1 && git push origin main
    git tag -a v0.6.1 -m "mcdonald 0.6.1" && git push origin v0.6.1
    gh release create v0.6.1 --title 0.6.1 --notes-file <(awk '/^## 0.6.1/{f=1} /^## 0.6.0/{f=0} f' CHANGELOG.md)

The tag starts PyPI's publish and the site; the GitHub release starts Zenodo's version DOI, which then goes into
CITATION.cff (as a566d2b did for 0.6.0). At the tag, tell session mcdonald-e0 (it merges v0.6.1 into rel-0.6.2 and
dev-0.7). SI 2's option 4, the plain ffmpeg command, needs `-movie_timescale` when a stream starts late and
`-movflags +use_metadata_tags` for a file that keeps QuickTime keys (his manuscript).

## Before: to finalize and merge (as of 2026-12-03 evening)

**Done late 2026-12-03** (Jacob: "go ahead and merge"). 0.6.0 is released (v0.6.0 8942b54; main = rel-0.6 = a566d2b with
its DOI). `rel-0.6.1` is in worktree /hugespace/models/mcdonald-rel061, cut from e2e6847:
- 7cce903 merges redact-gui (74f8eb8);
- 8e8042c merges capture (ddb7a3f), with the conflicts resolved as agreed;
- 49adfcf merges main (the release's date and DOI).

Tests:
- The release test in lanes on arthur, on 8e8042c, passed: 36 suites, 5,712 PASS, job 82135; golden 317, job 82134; the
  four exercise pages. test_gui is 971 = 889 + 41 + 41. test_reduction also passed on 49adfcf.
- Cannon's lanes, on ffmpeg 9.0.2 (job 66009172), passed test_redact 76 and test_capture 78 and gave test_gui 869 with
  its usual 4 skips. Its one failure, test_gpu's worker count, is the same as on rel-0.6 that morning (01acc3a).
- mcdonald-test's lanes do not list test_capture and test_redact yet: it adds them to the last lane.

Left for 0.6.1:
- the version and its date (`__init__.py`, and test_reduction's READMEs, CITATION.cff and CHANGELOG, the two
  Unreleased entries made one);
- Mac and Windows CI (pushing macos-ci and windows-ci is Jacob's word);
- Jacob looks at the window on rel-0.6.1;
- the tag; main and PyPI are Jacob's.

What was planned:

Jacob has seen the card in the window and approved it (2026-12-03: one grey sentence, the cross-with-a-box pointer,
the result folded under More, all done). The plan agreed with the capture session holds: **0.6.0 goes out as it is,
then 0.6.1 = the redaction card + the Record page.** Nothing new goes into 0.6.0, whose release test ran on e6dc1fc.

1. **Jacob's three answers** (any time): the "Also in the file" warning (a place in the tags) is folded under More
   with the rest -- keep, or show it / open the fold when there is one? Start this segment over: keep the redacted
   copy and record where they are (`clear.KEEP`)? SI 2's line on the card: yes or no?
2. **The Record page (capture's CP2)**, in a new session in `/hugespace/models/mcdonald-capture` (the capture session
   has ended): docs/handoff-capture.md's CP2, with this handoff's coordination section beside it.
3. **0.6.0 tagged** (session "mcDonald: path to 0.6.0"; the tag, main and PyPI are Jacob's).
4. **Integration**, in a new worktree: `git worktree add -b rel-0.6.1 ../mcdonald-rel061 v0.6.0`; merge `redact-gui`,
   then `capture` (merge, not rebase); resolve as agreed (CHANGELOG two Unreleased entries, CI lists `... test_satellites
   test_capture test_redact test_measurement ...`, suites.sbatch `... test_satellites test_capture test_redact`,
   suite_counts comment lines each its own, method 135, 136, 137). redact-gui holds rel-0.6 up to 6314fb0 only, so the
   merge brings the release line's later commits from v0.6.0, not from here.
5. **Tests before the version goes up:** test_redact and drive_redact have only run on arthur's ffmpeg 7.1; run them
   on Cannon's ffmpeg 9.0.2 (the harvard skill) before the CI runs, as the 0.6 line's ffmpeg 8/9 fixes were found there
   (6314fb0). Then the release test in lanes on arthur (`mcdonald-test --release`), Mac and Windows CI (macos-ci,
   windows-ci; pushing those branches is Jacob's word for this line), and test_gui's count written once both are in.
6. **0.6.1:** version and date in `__init__.py` (test_reduction holds the READMEs, CITATION.cff and CHANGELOG to it),
   README-technical's line on the window's card, then Jacob looks at the window on rel-0.6.1, and tags.

## Why

The audio paper (uap repository, `manuscript/audio/`) finds that many released UAP videos went through a PowerPoint
"Create a Video" export: every frame drawn again on a 33-ms clock, and the sound resampled and joined every 20 s. A
black rectangle drawn on a slide would explain why a video went through PowerPoint at all. The paper's Supplementary
Information 2 (`si_redaction.tex`, pushed to Overleaf, 88a0bff) is a two-page walkthrough of a redaction that
changes only its boxes: nine one-sentence steps, each with its ffmpeg command, then the two `mcdonald redact`
commands.

Jacob asked (2026-12-03) whether the people who actually redact will read it. They most likely work in Office and
prefer PowerPoint to a command line, so they will skip the commands. What would reach them is the gesture they use
now, a black rectangle dragged over the picture, in a tool that writes the right file. The window already exists for
people with no terminal (`gui.py`: "the window, for someone who has no terminal"; a gui-script, so on Windows it
opens no console). **Jacob's decision: build a redaction card in the window, in a new session.** SI 2 does not
mention the window; add a line there only once the card ships, and ask Jacob first.

## Where it stands

- **`mcdonald redact`** is on branch `redact` (worktree `/hugespace/models/mcdonald-redact`, 9f4dd1b). It is not
  merged into main, not released and not pushed. `test_redact` has 48 checks and `test_cli` 165; both pass. The
  CHANGELOG's top entry says what it does.
- **Build the card on a new branch `redact-gui`** from `redact`, in its own worktree
  (`git -C /hugespace/models/mcdonald worktree add /hugespace/models/mcdonald-redact-gui -b redact-gui redact`).
  Then `redact` can be merged and released on its own if SI 2 must go out first. When main moves, merge; do not
  rebase.
- **What the card calls** (`src/mcdonald/redact.py`):
  - `redact(video, boxes, out_path, mutes=(), drop=(), codec=None, progress=None)` writes the copy and returns the
    record, the dict saved as `<stem>_redaction.json`. Boxes are `Box(x, y, w, h)` for every frame, or
    `Box(x, y, w, h, n0, n1)` for frames n0 to n1 (1-based). Each box is grown outward to the 2-pixel colour grid
    (`aligned`). `progress(frames done, frames)` is called as it goes. It raises `clip.Stop` with a sentence for a
    person when it cannot do the job.
  - `check(original, copy, record)` returns a `Found`, and `said(found.fields)` gives its lines for a person, such as
    "Frames: all 1705 kept, each at its own time." and "Picture: outside the boxes, every pixel of every frame is
    the original's; inside them, 100.0% of the pixels are black."
  - The record's `carried` lists what else the file carries and keeps (a place in its tags, a data stream,
    subtitles), where a redaction can leak besides the picture.
  - `main()` is the command line, and the model for what the card does in order: redact, say what was left out and
    what else the file carries, check, write the record.
- **How it draws:** 8-bit YUV goes through ffmpeg's drawbox in one pass, each frame at its own time however unevenly
  spaced. Grey video and video of more than 8 bits go through a numpy pipe, which refuses uneven frame times. The
  output is lossless, so it is about ten times the original's size (flyer 1: 7.2 to 73.7 MB).

## What to build (first session)

1. **A menu row** in `actions.py`, such as "Redact this video…": id `redact`, with one line of help.
   `tests/test_gui.py` presses every row's key and checks its handler, so the row is tested from the start. The File
   menu is likely right, since redacting is not measuring. Look at where "Share for review…" sits.
2. **A card in the right column**, `redact_qt.py`, after `sound_qt.py` (a job in a thread, with its card) and
   `share_qt.py` (a card with a box to fill and one button). Jacob's three rules for the window (2026-10-07, in
   `share_qt.py`'s docstring): no pop-up window, so it is a card in the column; one button does the job; and what
   was concluded comes first.
   - **"Draw a box":** the next drag on the video is a box, not a mark. The ruler is the model: `FrameView` (its
     `ruler` and `_from` state, `mark_qt.py` about 509 and 577-606) and the window's "Measure a length" (about
     2659-2710). Draw each box filled black over the video, as it will look. `mark_qt.Box` is the automatic track's
     open box and is not the right item; make a filled one. Grow it to the colour grid as it is drawn (call
     `redact.aligned`), so the person sees the box that will be filled.
   - **The boxes listed** in the card, each with a way to remove it. Every box covers every frame. PURSUE redacts
     fixed elements, and a box that follows a track or covers a span of frames can leave the object showing in other
     frames (the reason the demo dropped its moving box). Spans and `--mute` can come later.
   - **One button, "Redact"**, runs `redact()` on the **whole original file**, not the segment open, and says so
     (as the sound row says "The whole video's sound is read, not only the segment open"). Run it in a thread, with
     the `BusyCard` (`show_busy`, `mark_qt.py` about 1206 and 4302) counting frames from `progress`. Pass `command=`
     the equivalent `mcdonald redact … --box …` line; the busy card shows it beside its bar.
   - **Then the result, conclusion first:** the lines of `said(check(...).fields)`; what else the file carries
     (`carried`), as something to look at before release; where the copy and its record were written; and a button
     that shows them in the folder. Write them where the CLI would, `<stem>_redacted.<ext>` and
     `<stem>_redaction.json` in the video's results folder (`QtMarker.several_base()`, `clip.out_prefix`).
3. **Cancel.** `redact()` has no way to stop yet. Add one, for example a `stop` event checked in the progress loop
   that ends the ffmpeg process and removes the half-written file, and test it.
4. **Tests** in `tests/test_gui.py`, which drives the window offscreen. Drag a box on a small made-up video, press
   Redact, and check that the card says every frame was kept and every pixel outside the box; that the file and the
   record exist; that a rotated video's box lands where it was drawn (next section); that a refused video's sentence
   shows in the card, not as a crash; and that Cancel leaves no file. Then write the new counts into
   `tools/suite_counts.tsv` (`python3 tools/suite_counts.py LOGS JOB --update`) in the same commit.

## Traps

- **Rotation.** The window shows a phone video's frames turned upright: ffmpeg's autorotate is on when frames are
  extracted (`clip.py` about 249-290; `clip.probe` gives the turned size and `rotation`). `redact` draws on the
  frames as stored (`-noautorotate`). A box drawn on an upright phone video (rotation 90 or 270) must be turned into
  stored pixels before it goes to `redact()`, or it lands in the wrong place. Make a test video with
  `ffmpeg -display_rotation 90 -i IN -c copy OUT`; `redact` keeps the rotation flag (tested 2026-12-03).
- **Pixels.** Check that `FrameView`'s scene coordinates are the video's pixels at every zoom, and in the loupe too.
- **Words.** The window's text follows the sciencespeak standard (since 2026-11-07), and `test_gui`'s `TRADE_WORDS`
  fails on trade words such as "clip", "px" and "fps". Say "video", "pixels" and "frames a second".
- **Refusals** come as `clip.Stop` with a sentence: a picture format it cannot fill, a second picture stream, or
  uneven frame times in grey or more-than-8-bit video. Show the sentence in the card.
- **Size and time.** A lossless copy of a long 1080p video is several GB, and encoding it takes minutes on a laptop.
  Say the size in the result.
- **Windows.** The window has been tried on Windows only by its automatic tests (README status line). ffmpeg comes
  from `winget install Gyan.FFmpeg`. A long filter graph is passed in a temporary file (`-/vf`, beside the output),
  so test a path with spaces in it.

## Not in this session

- **A one-file Windows installer** (no pip, ffmpeg found or bundled). That is what removes the last terminal step for
  someone who uses PowerPoint. Scope it separately, with Jacob.
- Spans of frames, boxes that follow a track, and a span of the sound in the card (the whole sound is there since
  2026-12-04: Full sound, Mute, Tone).
- Merging `redact` into main and releasing it (needed before SI 2 goes out).

## Done when

- File → Redact this video… opens the card; drag, Redact, and the card says what the check found, conclusion first.
- A rotated phone video's box lands where it was drawn; Cancel leaves nothing behind; a refused video says why.
- `test_gui` and `test_redact` pass, with their counts in `tools/suite_counts.tsv`; the CHANGELOG's `redact` entry
  gains a sentence on the card.
- Jacob has seen it in the window (send him a screenshot of the card after a redaction) before anything is merged.
