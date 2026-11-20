# Handoff: development toward 0.6 on branch `dev-0.6` (from 2026-11-18)

Jacob, 2026-11-18: "I'm going to focus on using the current frozen version of mcdonald to finalize the wind drift
paper. In the meantime, move forward with GPU development and other improvements on the path to the next major
version release, keeping things on a branch. Focus on technical improvements and also improving find (new benchmark
test available in the RASTI paper). Use agents and any cluster resources via /slurm."

- `main` is left at 0.5.8 for the paper (plus the paper sessions' own commits). Everything here is on the branch
  `dev-0.6`, worktree `/hugespace/models/mcdonald-dev`, local and not pushed. Nothing goes to main without Jacob's word.
- Each piece of work was a strand: an agent in its own worktree and branch, held to the rules in the coordination file
  (`/scratch/mcdonald/dev-2026-11-18/COORDINATOR.md`), with its notes in `/scratch/mcdonald/dev-2026-11-18/<strand>/`.
- This file is also ROADMAP decision 14's file of open questions for this branch: **the decisions are at the end.**

## On `dev-0.6` now

| what | where | held to |
|---|---|---|
| A third of Svanström's labelled clips held out from Find's development, before any change was tried (blocks of 4 neighbouring clips, fixed seed): infrared 246 clips to develop on, 119 held out; visible 190 and 95 | `tools/find_bench_split.py/.tsv` | `--check` |
| The Find benchmark inside the package: Find run as a user runs it, scored by the RASTI paper's rule (first row, shortlist, any row, output on nothing, CPU by cgroup); `--compare` object by object | `tools/find_bench.py`, method §78, IDEAS FB1 | agrees with the paper's tables object by object (infrared 432/432, visible 405/405, flyers 5/5) |
| **The case sooner, the same to the bit** (G13, G14): ffmpeg stops at the last frame wanted instead of decoding to the video's end; the whole-video frame list and the picture types read on the job's CPUs, once a video per process, begun with the case; integrity's object tests read their crops ahead | `clip`, `integrity`, `stages`; method §76 | every file of every case the same to the bit, CPU and card: 3 timed cases, all reference case files, a batch; frame lists on all 193 videos of the data folder. Three cases 205 -> 156 s on the card, 298 -> 261 s on 8 CPUs |
| **Find keeps a small object's row on the object** (FR1, "M1"): a size step of `thing_at` counts only if the peak lies on its thing, so a large bright region beside a small object no longer takes the row | `propose.thing_at`; method §72 | dev part: infrared first row 190 -> 196, any row 243 -> 249, clips whose first row is on nothing 41 -> 35, output on nothing 0.0277 -> 0.0207 a frame; visible first row 163 -> 167, clips on nothing 27 -> 23, output on nothing 0.0228 -> 0.0245 (decision 2); flyers 5/5; find_rank all 11 first, PR055 90-350 now links 153 frames (none before) |
| **Find takes less computer time, with the same list** (FR2): what the frame says about a peak is asked only of the peaks a listed thing is made of | `propose.search`; method §73 | the same list to the bit on all 441 dev clips and find_rank; busy infrared clips 40-60 % less CPU, 1080p about a tenth |
| Why Find's first row is not on the object (FK1-FK4): measured, four order changes set aside | method §70-71 | notes only; no number changes |
| `rerun` holds a path in a case's file lists as a path whatever its shape (G6; the core of G6 was already fixed in 0.5.8) | `rerun.PATH_KEYS` | the reference files: same 1,110 differences, no verdict changes |
| **Find's order made again in seconds** (FT1): capture a clip's chains, peaks and background once, then make the list again with any change to `describe`/`score`/`distinct`; the whole dev part in 14 s on 8 processes | `tools/find_replay.py`, `propose.order`; method §83 | the captured list to the bit on 441 of 441 dev clips and the flyers; equal to `look`'s JSON |
| **Real movers the labels leave out** (FT2): every first-row or shortlist row on no labelled object in dev-0.6's run, drawn and judged by eye (agents, two blind passes, 58 of 59 movers agreed): 60 movers (14 second fliers and 2 vehicles in infrared; cars, birds, walkers in visible), 359 scenery, 53 can't tell; the benchmark reports output on nothing both ways | `tools/find_movers.py`, `tools/find_bench_movers.tsv` (dev clips only) | first row's output on nothing less movers: infrared 0.0207 -> 0.0147, visible 0.0245 -> 0.0131 a frame |
| **A bird object sooner, the same to the bit** (G15-G17): flicker's encoding control (libx264 on one thread) begun ahead where the stage will ask for it; glyph templates cut from gradients made once; the frame list's ffprobe stopped with the run. PNG levels measured, not changed (G18: faster to write, slower to read) | `planted`, `flicker`, `symbology`, `integrity`; method §79-80 | every file, figure and line said the same to the bit, CPU and card, 15 reference files and a batch; bird objects by the paper's rule 7-19 s sooner (PR135 object 2 on a quiet card 50.3 -> 43.0 s) |
| **A later window of a video sooner, the same bytes** (SK1): a window after a video's first is extracted from the key frame before it, numbered by what the first `select` decode printed (kept in the frames folder as `numbering/<video>.numbering`); every frame decoded from the key frame is checked against that numbering before a file is used, else `select` as before. Held: H.264/HEVC in MP4/MOV, H.264/FFV1 in Matroska, one video stream | `clip.Clip._seek`, `_plan`, `numbering`; method §86-87 | 10,843 windows of all 843 videos in the data folder and 2,503 luma windows the same files byte for byte and by name; every GOP decoded from its key frame equal to a full decode; reference extractions 116 -> 101 s (PR44's second window 8.7 -> 3.3 s); a batch under 1 % |
| **tether's long windows a third sooner, no number moved** (TC2): kept frames held to the bit in the fewest bytes (uint8 whole, uint16 a colour video's thirds, else float), in a budget of max(600 MB, min(2 GiB, a quarter of the job's free memory)), handed back on the reading threads; 0.5.8's rounding kept by name (`tether.ROUNDED = True`) | `tether.kept`, `cache_budget`; method §84-85 | the 15 reference files to their numbers and the card's case files to the bit; PR44 tether 26.7 -> 17.0 s, PR41 67 -> 45, PR089 66 -> 45 on 8 CPUs; the largest process 1-2 GB bigger |
| PR089, the 15th reference case file (added by the PR135 paper session on Jacob's word; its test change is also on main as 8e8d789) | `tests/test_golden.py` | golden 266 |

Every suite passed on the merged code, 4d9287e (everything through rank-ka2 and drift-onecam; jobs 17305 CPU and 17306 card, 29 suites each, gui 803 + 1 skip, golden 266, 0 FAIL); before it on 2795fbb (everything through find-next; jobs 17054 CPU and 17055 card, gui 803 + 1 skip, golden 266, 0 FAIL; and its Find gives find-next's own lists on all 441 dev clips, differing only in the version string and the run's scratch paths: bench 16972/16973); before it on a6f52bc (16970/16971) and d03dbb1 (with main's 0.5.9 and the standing test; jobs 16913 CPU and 16914 card, gui 803 + 1 skip, golden 266, 0 FAIL); before it on 37d3b4c (everything to Find on the card where faster; jobs 15302 CPU and 15303 card, 29 suites each, gui 803 + 1 skip, golden 266, 0 FAIL); before it on f94e86c: jobs 12777 on CPUs and 12778 on the card (RTX
5070 Ti), 29 suites each, gui 797 + 1 skip, golden 266, 0 FAIL; and all 15 reference case files rerun to their
numbers with `--strict` on it (array 12776). Earlier merges were held the same way (2b8b182: 12421/12422; abdea63:
11835/11836).

## Not on `dev-0.6`: waiting for a decision

- **G9, the card and the CPU giving the same sentence** (branch `gpu-agree`, d7c3dd0; method §74). What was found: the
  card and the CPU disagreed mostly not at a threshold but on *flat boxes*: placements whose picture is constant, where
  the correlation is rounding noise divided by almost nothing, so its "best match" falls anywhere (14 % of PR49's
  placements; PR097 3.3 %, PR41 0.1 %). The fix has two parts:
  - `forensics.FLAT` (1e-3 grey levels, on CPU and card): a box flatter than that is not matched. The least picture
    that has any change in it measures 1.0e-3 to 2.2e-3, so no box with a real change is dropped. **This moves the
    CPU's numbers** (decision 5).
  - `forensics.AGREE` (card only): a template whose card numbers fall within their measured rounding of a decision is
    matched again the CPU's way. The card's matching takes 2.6 times as long; a whole case is no slower.
  - Result on 15 files + PR49: no verdict, word or count differs between card and CPU (before: 11 of 31 objects
    printed a different number; PR49 said 15 against 22 px/s, now 16 on both). Three objects differ in one printed digit
    of the shake test's inverse slope (decision 7).

- **G2, Find's per-frame search on the card** (branch `find-card`, a640968; method §81-82). The card's list is the CPU's to the bit: its kernels repeat SciPy's and NumPy's arithmetic step for step (CUDA compiled without fused multiply-add), the transforms stay on the CPU, and everything after the frames is the CPU's. Find's JSON is the same on all 441 dev clips and the flyers; find_rank's 2,424 rows and its links word for word. Time on 1080p: 1.1-1.3x a 32-CPU run for the whole of Find (the search 1.3-1.5x), 2.4-2.8x a 4-CPU run; 3-6 times fewer CPU-seconds; slower than 32 CPUs at 640x512 and below. Under the 2x asked for, so it waits (decision 12). Two changes in it apply with or without a card: `points_in` on the pool once it is idle, and `gpu.exactly()` (a case made after an exact card step no longer says a card computed it).

## Running now

Nothing: every strand has reported (2026-11-19).


## Decisions for Jacob, each with a recommendation

1. **The RASTI paper's CPU figure for Find is too low, roughly tenfold.** The study timed Find with `/usr/bin/time`,
   which does not count the pool's workers under Python 3.14 (started from a fork server). IR_BIRD_005 on 4 CPUs:
   4.2 CPU-s by `/usr/bin/time`, 49.9 by the job's cgroup (job 10801). The paper's "21 against 2 CPU-seconds a
   minute of video" understates Find. *Recommendation:* recount all three tools' CPU by cgroup before the paper quotes a
   cost (the timing only; the scores do not change). The study and the paper are yours; nothing there was touched.
2. **FR1's visible output on nothing per frame rises 7 %** (0.0228 -> 0.0245) while fewer visible clips are wrong at the
   top (27 -> 23, none newly). The rise is four clips whose first row was on nothing before and after, now longer.
   *Recommendation:* accept (it is on dev-0.6); say if marks per frame, the paper's measure, should rule instead.
3. **M3+M4, a long still pass at 2 s and a drift that must be a peak of its own** (IDEAS FR3; patch in
   `/scratch/mcdonald/dev-2026-11-18/find-reach/m3m4.patch`). Infrared first row 196 -> 217, clips wrong at the top
   35 -> 21; but output on nothing per frame rises in both sets (infrared 0.0207 -> 0.0292, visible 0.0245 -> 0.0323)
   and visible gains nothing, with 2 clips newly wrong. *Recommendation:* not as it stands; it reaches the largest
   class of misses (distant objects a following camera holds still), so worth another round aimed at its false rows.
4. **FK1: in a scene held still, count a slow object's motion and its path once, not twice** (patch
   `/scratch/mcdonald/dev-2026-11-18/find-rank/candidate_stillmax.patch`). Infrared +5 first, output on nothing -9 %;
   visible 1 gained and 4 lost (a car, a mast tip, a road sign, an airliner outside its label's frames), output on
   nothing +5 %. *Recommendation:* not the default; perhaps an option for a camera that follows its target, measured
   again then.
5. **G9's `FLAT` changes released sentences.** PR41 object 1: three lines "96%" -> "97%" (held still over those too;
   the layers NO POWER's "even over 30 frames"; the sensor's fixed pattern held at no motion), 27 layers fields, no word
   or verdict. PR079 object 1: one field (`ridge_share` 0.873729 -> 0.873518), no line. *Recommendation:* keep FLAT (a
   flat box's correlation is noise on the CPU too) and remake or re-accept those two case files; without it the card
   can agree on flat clips only by matching again every template near a flat box (43 % of PR49's).
6. **G9's `AGREE` on by default on the card.** *Recommendation:* yes; a whole case is no slower.
7. **The shake test's inverse slope is printed to 5-6 figures** from a near-zero correlation, and its last digit
   differs between card and CPU on 3 objects. *Recommendation:* print it to 3 significant figures (a wording change in
   every report that prints it), or accept the last digit.
8. **The report's line about the card** says "11 of 31 showed a difference like this". With G9 it should give the new
   census; the words are yours.
9. **Later (G9.2):** exact double-precision values at the peak's 3x3, the runner-up and the norms, on card and CPU,
   would make the two the same to the bit without matching again (about 0.9 ms a template on the CPU), but they move
   every CPU number by about 1e-7, so every case file would be remade. *Recommendation:* not before a release that
   remakes the case files anyway.
10. **Should the benchmark's gate on output on nothing leave out rows on real movers with no label?** *Recommendation:* no; keep the gate on all output and report the second figure beside it (whether Find should put a car on a road first is a question of what Find is for). The 60 movers are agents' looks at still crops, not labels: drawings in `/scratch/mcdonald/dev-2026-11-18/find-tools/judge/`, verdicts in `tools/find_bench_movers.tsv` (column `by`).
11. **Number a video's first window from the container's packets (SK2)?** It would make a single run's far window sooner too (PR44 8.7 -> about 3.3 s of extraction), and the packets give the decoder's numbering on 842 of 843 videos; but a damaged packet, a deeper reorder than the stream declares or a frame the decoder cannot recover would shift every number after it, and only a decode from frame 1 shows that. *Recommendation:* no, unless you accept that assumption.
12. **Find on the card (G2): the list is the CPU's to the bit, the gain small on arthur.** (a) leave it on its branch; (b) merge it and use the card only where it is faster (1080p frames, or a run given fewer than about 16 CPUs: a person's own computer, or a batch whose jobs share the CPUs), a speed choice only since the list is identical; (c) keep going (one fused kernel for medians, threshold and maxima, several frames a launch, reading off the interpreter's lock). *Recommendation:* (b), as an option off by default at first: it gives 3-6 times fewer CPU-seconds with the same list, which a catalog run on shared CPUs can use; the cost is CUDA code that must follow SciPy's arithmetic, which test_gpu holds and would catch on a SciPy upgrade.
13. **tether's passes do not all see the same pixels on colour video (TC1).** The first pass reads the grey as read; a window under 600 MB then gives later passes the grey rounded to whole levels; a longer window gives them the grey as read. 25 of the 32 reference objects are colour; 18 have windows that fit (PR077 1-2, PR088 1, PR097 1-8, PR099 1-2, PR141 1-2, PR144, PR149, PR43). With every pass on the grey as read (`ROUNDED = False`), only those 18 move (7-56 numbers each), no hang outcome changes, and the finding changes on six: PR097 object 2 16.7 -> 16.5 and +-3.0 -> +-2.9, object 3 11.4 -> 11.2, object 4 +-3.8 -> +-3.7, object 5 +-3.6 -> +-3.7, object 8 scale 0.5 % -> 0.6 %, PR099 object 1 "the scene moves 116 px" -> "131 px"; goldens PR071, WA9ONY-5, PR-004, PR29 print slightly different values and pass. Rounding every pass instead moves 24 objects. *Recommendation:* `ROUNDED = False` (the grey as read is the measurement; the long windows already use it), then remake the 18 objects' case files.

## After the answers (2026-11-19)

- **On dev-0.6 (f909928):** G9 (FLAT, AGREE on by default); tether's passes on the grey as read (`ROUNDED = False`); the
  shake test's inverse slope printed to three figures (`integrity.three_figures`; the fields keep full precision); the
  card line in Jacob's words. Checked on the final code: card against CPU on the 15 case files and PR49, no printed line
  differs on any of 33 objects (jobs 12943/12944, 14450). Suites on CPU and card all pass (13076-13094).
- **The reference case files remade, STAGED, not installed:** `/hugespace/local/mcdonald-cases-dev06/` (`files/`,
  `CHANGES.md` = the old -> new sentences per object for Jacob, `install_cases.sh` with `--dry-run`, the two README
  changes, SHA256SUMS). Every one of 1,080 differences from the 0.5.8 files is put down to tether's grey (the 18
  objects), FLAT (PR41, PR079) or the slope's printing (PR135 objects 1-5); none unexplained; no conclusion, bottom
  line, grade, checklist answer, beat, count or verdict moves; each remade file reruns to its own numbers. **Until the
  swap, dev-0.6 does not rerun the 0.5.8 files of those 25 objects to their numbers -- by design.** The swap breaks main's
  rerun of them in turn, so it goes with the release of this branch, on Jacob's word: run `install_cases.sh`, then merge
  branch `apply`'s last commit 780d005 (test_golden's checks that hold the new files; they fail on the old ones).
- **The RASTI paper's CPU** recounted and in the paper (uap f15256d; rasti 38e19f9, pushed): Find 115 / 327 / 4,481
  CPU-s a minute of video at 320x256 / 640x512 / 4K (it said 21 / 36 / 492); C-TAP's and MOG2's figures were right.
- **Find on the card, where measured faster** (decision 12; merged 37d3b4c; method §81-82.1): `propose.card_faster` takes the card when a frame has at least 25,000 pixels for each worker of the run's pool (from a 72-cell grid of 4 frame sizes x 2-64 workers: 392 s in all against 391 s for the faster in every cell, 760 s always on the CPUs); with arthur's default 32 workers that is 1280x720 and up. `--find-card auto|yes|no` / `MCDONALD_FIND_CARD` and a Preferences row override it. The list is the CPU's to the bit (441 of 441 dev clips; find_rank's 2,424 rows and links); a Find on the card alone does not make a case "computed on a card". Known: 1280x720 at 32 workers goes to the card and is 5-13 % slower; the window's Find (which lists as it goes) gains more from the card than the rule assumes, because on the CPUs it still asks about every peak as it searches -- making it ask lazily, as `find` does (FR2), would speed the window on the CPUs too (a next strand).
- **The following-camera round** (decisions 3 and 4; notes on dev-0.6 6eb98ad, method §90-91, IDEAS FC1-FC4): no form passes the gate. The strongest (FC1: M3+M4, the long pass's rows listed only if they look like a spot, `all_round` >= 0.44 set from a null of 544 long-pass rows on nothing at 5 %; the background measured again over 4 s; FK1 only on long-pass rows over a still background): infrared first row 196 -> 215 (21 gained, 2 lost; helicopters 18 -> 26 of 36, distant 56 -> 65 of 99), clips wrong at the top 35 -> 20, output on nothing 0.0207 -> 0.0201; visible 167 -> 168, clips wrong 23 -> 23, but output on nothing 0.0245 -> 0.0274 (+12 %: a house under a slow pan, a pole top, a real van not in the movers list); flyers 5/5; find_rank unchanged; Find 1.2-3x the CPU on clips held still. Patch `/scratch/mcdonald/dev-2026-11-18/follow-cam/follow-cam.patch` (applies on c244387; tested). Found on the way: M4 as first written would have changed the sensor defects in case reports (`defect_map` shares the code); fixed in the patch (FC4). Decision 14 below.
- **Small, for Jacob when convenient:** (a) the card line's second clause, "numbers kept in the case file can differ in
  their later digits", understates two kept numbers (a flicker jitter term near zero, 14 % apart; one frame's template
  count on PR097 object 8): keep, or say "slightly"; (b) its first sentence after the census is 33 words (sciencespeak
  asks under 25): split at the semicolon?; (c) the `--json` envelope's `COMPUTED_ON` note still says such a number
  "usually differs in its last digit": align it with the report line?

## Jacob's answers (2026-11-19, multiple choice)

| # | decision | answer |
|---|---|---|
| 1 | the RASTI paper's CPU figure | recount all three tools' CPU by cgroup (timing only), update the study's tables; the paper's cost sentences follow from them |
| 2 | FR1's visible marks per frame | keep M1 as merged; judge by clips wrong at the top, marks per frame beside it |
| 3 | M3+M4 | another round aimed at its false rows, together with FK1, as one round for a camera that follows its target |
| 4 | FK1 | into that following-camera round |
| 5, 6 | G9 | FLAT and AGREE both, AGREE on by default on the card; remake or re-accept PR41's and PR079's case files |
| 7 | the shake test's inverse slope | print it to 3 significant figures |
| 8 | the report's card line | the new census in the same form: "In tests on 33 objects, the card's reports showed the same words, verdicts and numbers as the CPU's; numbers kept in the case file can differ in their later digits." |
| 9 | G9.2, exact peaks in double | only with a release that remakes the case files anyway |
| 10 | the benchmark's gate | all output on no label; the figure less real movers beside it |
| 11 | SK2, the first window from packets | no: a video's first window decodes from frame 1 |
| 12 | G2, Find on the card | merge it and use the card automatically where it is faster (1080p and larger frames, or runs given fewer than about 16 CPUs) -- not the recommended "off by default" |
| 13 | TC1, tether's grey | every pass on the grey as read (`ROUNDED = False`); remake the 18 objects' case files |

14. **The following-camera form (FC1): leave it, take it as the default, or offer it as an option?** It fails the gate in visible (+12 % output on nothing) while infrared gains 19 objects first and 15 fewer clips wrong at the top. *Recommendation:* leave it (the gate you kept); a later round could look at visible's pans (the still pass finds objects in panning scenes too, so turning it off there loses 10 visible objects).

## Jacob's answers, second set (2026-11-19, multiple choice)

| decision | answer |
|---|---|
| 14, the following-camera form (FC1) | leave it; the patch stays saved |
| the card line | split in two, "can differ slightly" (done) |
| the `--json` card note | match the report line (done) |
| when to release dev-0.6 | **keep building toward 0.6**: no 0.5.9; the remade case files stay staged |
| next work | 0.6 item 1, the triangulated objects as a standing test; Find's next round; the window's Find and the next speed shares |
| the merged worktrees | remove the twelve, keep `apply` (its worktree holds the case-file test commit 780d005) |

## Fifth round (2026-11-19 evening)

- **main released 0.5.9** (the drift paper's session: the misfit gate in `drift`, method §92, tag v0.5.9, Zenodo
  10.5281/zenodo.24381952). Merged into dev-0.6 (f7ee70f); dev-0.6's version string is now 0.5.9. The staged case files
  in `/hugespace/local/mcdonald-cases-dev06/` were made when it read 0.5.8: remake them at the release that swaps them in.
- **The triangulated objects as a standing test** (ROADMAP 0.6 item 1; merged d03dbb1; `tools/known_answers.py`, method
  §97-98, IDEAS KA1-KA5). The tool reads a private kit by path; nothing of the Galileo Project's is in the repository.
  A new sample, drawn by rules on the triangulation's own catalog before any outcome was seen, disjoint from the drift
  paper's 239, split by observing night (15 nights a part): set part 173 objects, score part 162 (aircraft at three
  heights, clouds from two and three sites, made mismatches, low near-still objects shown not scored). Checked first: at
  v0.5.8 its drift step gives the paper's verdicts on 239 of 239. Set part, dev-0.6 = 0.5.8 object by object: aircraft
  0/0/70 (drifting / cannot say / not), clouds 14/44/0, one camera alone never anything but "cannot say" (128 of 128),
  beats called on 1 of 180 aircraft clips and 2 of 121 cloud clips, speed / truth median 0.98 aircraft and 0.99 clouds,
  size / aircraft's 1.34 (0.90-1.76). With 0.5.9's gate, 21 of 30 made mismatches are refused and 0 of 143 real objects.
  Private kit and runs: `/scratch/mcdonald/dev-2026-11-18/tri-test/private/` (6.7 GB) and Cannon
  `GalileoProject/jacob/nevada/standing/`. A full run is about 85 CPU-hours on Cannon for both parts.

- **The window's Find asks lazily, and the card's close calls settled sooner** (merged a6f52bc; method §93-94, IDEAS WS1-WS3). The window's Find now asks only of the peaks it lists, fed a few frames at a time (`progress.fed`): all 213 lists shown on 13 clips the same to the bit; IR_BIRD_005 at 4 workers 12.4 -> 4.8 s, PR135 42 -> 29 s; `card_faster` now picks the faster for the window too (51 of 54 cells, the 3 misses near even). G9's CPU re-match had become the card's largest share (PR44 20.6 of layers' 38.8 s): its summed-area tables are now made in place and beside the card, the same to the bit; four objects on the card 267 -> 236 s (PR44 102 -> 78). Left: WS3, pipelining layers' pairs (about 5 s of PR44).

- **Find under a slow pan, and the distant object a following camera holds still** (merged 2795fbb; method §95-96, IDEAS FN1-FN5). FN1: where the still pass looks, the frames 2 s either side are registered, and the pan is used only where moving the frame fits better than leaving it (without that test a bare sky's target was taken for the background). FN2: the long pass over 4 s (FC1's M3/M4) with its frames moved by the pan, its rows listed only if `all_round` >= 0.39 (the 95th percentile of 467 long-pass things on nothing). Dev part: infrared first row 196 -> 212 (16 gained, 0 lost; helicopters 18 -> 25 of 36, distant 56 -> 65 of 99), clips wrong at the top 35 -> 25, output on nothing 0.0207 -> 0.0166 a frame; visible 167 -> 167 (2 gained, 2 lost), output on nothing 0.0245 -> 0.0224; flyers 5/5; find_rank the same on every case; no report or golden moves. Find costs about 28 % more CPU. Known left (FN5): a camera move inside the 4-s reach is averaged onto frames where the camera holds still.

Decisions from it (with the strand's recommendations):

15. **Which measures gate a release**: hard gates -- no aircraft called drifting, one camera never anything but "cannot
    say", every step runs; everything else tracked before/after; the score part read once at each release.
16. **Where the private kit lives for good**: `/models/data/galileo_project/nevada/standing/` on arthur (unpublished,
    beside the paper's clips and winds) plus Cannon's folder; and whether the Galileo team agrees to aggregate numbers
    in the public method notes.
17. **KA3, a fix in `drift.py`** (the paper session's file): refuse one camera before the bootstrap -- 17 of 128
    one-camera runs took over 5 minutes to say "cannot say".
18. **Ask the Galileo team to open 2026-02-28 to 03-26** (still owner-only on Cannon): a month of new nights for the
    score part and more three-site clouds.
19. **`rank` on the sample (KA2)** is not built: about 40 CPU-hours a part through `batch`.

## Jacob's answers, third set (2026-11-20, multiple choice)

| decision | answer |
|---|---|
| 15, what of the standing test gates a release | the three hard gates: no aircraft called drifting; one camera alone never anything but "cannot say"; every step runs. Everything else listed before and after; the score part read once at each release |
| 16, where the private kit lives | `/models/data/galileo_project/nevada/standing/` on arthur (done 2026-11-20, with a README) plus Cannon's `GalileoProject/jacob/nevada/standing/`; the draw's scripts in uap `galileo/nevada/standing/` (ab925fd, local) |
| 18 and 16's second half, asks of the Galileo team | **nothing for now**: the aggregate numbers in method sections 97-98 stay on this unpushed branch until he decides |
| 17, the one-camera refusal (KA3) | **do it on dev-0.6** (not handed to the paper session) |
| 19, `rank` on the sample (KA2) | build it now, **at a low priority** (other, more urgent analyses are running) |
| next | **pause after these two**, so he can read the branch |

**Before any push of dev-0.6:** method sections 97-98 and the CHANGELOG's standing-test entry carry aggregate numbers from the Galileo Project's unpublished data; they need the team's agreement or must come out first.

## After the third set (2026-11-20)

- **KA3 built and merged** (drift-onecam; method §99): rays from one camera standing still are refused before their
  resamples are fitted -- the resamples are still drawn and counted (the generator ends where it did), the path is still
  fitted (T2's range bound, model test and the misfit reading stay). Same verdict and test words on all 128 one-camera
  runs of the standing test's set part; median 19.6 -> 2.1 s, slowest 789 -> 11.8 s (all 128: 4.4 h -> 6.6 min). On this
  route only: the bootstrap's spread fields are None, the errors are the covariance's alone, `boots_fitted` is False,
  and the printed path line says why none was fitted. No released output goes through it (the paper's three videos,
  PR051, section 34's known answers and the goldens never use one camera's `--rays`); the 239 objects identical. Suites
  pass (17268). Open for Jacob: refuse before the path's fit too (every one-camera run under a second, but the fitted
  path, range bound, model test and misfit reading would go; the strand recommends no); count several cameras at one
  place (one site's ring) the same way (safe, but changes a several-camera route; his word).
- **`rank` on the standing test (KA2) built and merged** (rank-ka2; measure G; method §97-98): on the set part `rank` has
  **NO POWER** on all 144 found aircraft clips and the 12 usable cloud clips -- its labelled classes are all 30 frames a
  second and these cameras 60, and most aircraft are fainter than all but 13 labelled airplanes -- so it can neither
  call an aircraft unlike the airplanes nor raise a false alarm. Find found and followed the known object on 79 % of the
  aircraft clips and 19 % of the cloud clips. Cost: about 184 CPU-hours on Cannon's test partition (five times the
  estimate: Find lists up to 12 objects a clip and each is measured by every stage at 60 fps). Found on the way
  (KA6): after a Cannon node failure, a resumed `batch` took a Find window file left empty as already searched -- a
  silent loss of that window's spots; an fsync before the rename, or reading each window back on resuming, would fix it.
  Not done: the score part's one-object runner check (the permission check refused the agent's Cannon job; the script is
  `/scratch/mcdonald/dev-2026-11-18/rank-ka2/cannon/ka_gcheck.sbatch`).

Questions from these two (no hurry):

20. **KA7: a private 60-frames-a-second aircraft class** built from the set part's matched aircraft (a controls table
    outside the data folder, given with `--controls`; the score part checks it at a release). The set part's own aircraft
    behave as a valid class (5 % of p-values at or under 0.05). *Recommendation:* build it, so `rank` has power on the
    Galileo cameras.
21. **KA6: make `batch` safe to resume after a crash** (fsync before rename; check each window on resuming). *Recommendation:*
    yes, on dev-0.6; no number changes.
22. **The score part's runner check for G** (one object, outcome not read): run it, or leave it for the release?
23. **drift's one camera (KA3 follow-ups):** also skip the path's fit (recommended no); and count several cameras at one
    place (one site's ring) the same way (his word).

