# Handoff: what seven amateur phone clips taught mcdonald, on branch `amateur` (2026-11-20 to 11-23)

Jacob, 2026-11-20, after seven phone clips sent to him were run through mcdonald 0.5.9 (the case, with the gap list, is
in the private uap repository: `analysis/cases/amateur_2026_11/README.md` and `mcdonald_gaps.md`): "Great, proceed with
the improvements to mcdonald learned from this."

- Everything is on the branch **`amateur`** (worktree `/hugespace/models/mcdonald-amateur`), made from `dev-0.6` 7531ede.
  `dev-0.6` itself was not touched (it is paused for Jacob's reading), nor `main`. Nothing is pushed or tagged; the
  version is still 0.5.9.
- Five strands, each an agent in its own worktree and branch, held to the rules in
  `/scratch/mcdonald/amateur-2026-11-20/COORDINATOR.md` (those of the dev-0.6 round, plus the clips' privacy), with
  their notes in `/scratch/mcdonald/amateur-2026-11-20/<strand>/NOTES.md`. The coordinator's log is `coord/NOTES.md`.
- **The decisions are at the end.**

## Second round (2026-11-22 evening to 11-23): Jacob's answers, and four strands

Jacob answered all 21 decisions below on 2026-11-22 (multiple choice; the log is
`/scratch/mcdonald/amateur-2026-11-20/coord/NOTES.md`). What was done on his word:

- **The 0.6 line joined (1, 20).** `tune-06` merged into `amateur` (3500738; IDEAS and method kept both, 110-112 before
  114-115), the checks run once (suites 19882 CPU, 19883 card: all pass, 33 suites + golden; the 15 reference files
  19884: every output as before but the catalogue's count, 144 -> 147 videos, from tune's release 8), then **`dev-0.6`
  fast-forwarded to c6f1cfc**.
- **The clips by letter (2).** clip A to clip G in every tracked file (c6f1cfc); the key is only in the private case
  folder. Jacob then chose to **rewrite the unpushed history** so no commit carries a file name (done at the round's end,
  see below), and to rename the witness's clip of the phone round (`handoff-phone.md`) as **clip W** from now on.
- **Kept as recommended:** 3, 4, 6, 9, 17. **Built:** 5 and 12 (the cache, daytime replays), 7 (`stars` in `run`),
  8 (Can't tell on a held sensor picture, an approved report-changer), 10 (both fixes), 11 (b) (the template's scale),
  18 (satellites), 15 and 21 (CI runs test_edits, test_stars, test_phone, test_sky, and now test_satellites).
  **Queued as IDEAS rows:** 13 (AM26 rotation model), 14 (AM27 uneven clock, AM28 dark repeats), 19 (AM29 rolling
  shutter, AM30 deeper catalogue, F38 ADS-B). **Cleared:** the six merged strand worktrees (branches kept) and the
  scratch named in 16 and 21.

| strand | what | where | held to |
|---|---|---|---|
| **sat** (AM18-AM19; method 116-117) | SGP4 2.27 vendored (MIT; 11 import lines made relative, stated); element sets from CelesTrak (no account, once a day) and Space-Track's `gp_history` (one query a case; the login file the maintainer makes, read only by mcdonald at run time); TEME to J2000; **the match** on place, rate and direction together over the whole time window allowed, named only where SGP4 itself agrees, lit or in shadow said, with its chance from 20,000 random paths and the path at 20 other times; `sky --elements celestrak\|spacetrack\|FILE --plate --time-error --place-error` | `satellites.py`, `_vendor/sgp4/`, `sky`; test_satellites 128 | Vallado et al. 2006: 33 cases, 700 lines within 2e-7; TEME->J2000 within 0.11" of ERFA; ISS within 0.37 km of Horizons; a drawn ISS pass named 0.0001 deg off, refused four ways wrong; false-match rate (17,032 objects): a 21-s path 0.001 / 0.018 / 0.19 / 1.1 % at +-1 s / 1 min / 10 min / 1 h, a 5-s path 0.009 / 0.19 / 1.6 / 6.8 %; "too common" beyond about 50 min (21 s) or 6 min (5 s); 30,032 objects in 13 s (1 min, 1 CPU), 120 s (1 h, 8 CPUs) |
| **runguard** (AM20-AM22; method 118-119) | `stars` a step of `run` where the clip is a phone's or a consumer camera's, `layers` had no power and the median grey is under 50; the moves row and bottom line answer from the stars, with deg/s and k where the plate solves; the background row Can't tell where the picture held still on screen; on a consumer file a display must hold across the clip, and the chroma pointer passes its own test | `stars.wanted/in_run`, `report`, `symbology.pointer_test/display_holds`, `stages` | the 15 reference files: exactly the 8 approved rows change (PR097 objects 1-5 and 8, PR141's two: Yes -> Can't tell), and PR169's; no PURSUE or AARO file changes population; clip E's moves row Yes against the stars (17 px/s, 0.62 deg/s, faster than all 66 stars), clip B Can't tell, A and C as before; clip D now a phone's (copy line, history; thermal set no weight) |
| **scale** (AM23; method 120) | the template link's scale and its error in the track file; `camera.template_check` reads the scene round the object against it: zoom, own (approach), partly, not measured, held; under zoom the zoom is taken out of the track, the size and the kinematics | `autolink`, `camera`, `stages`, `report`; test_camera 171 | drawn: 40 of 40 called right (zoom slope 0.993-1.007, approach within 0.001 of 0, mixed 0.69-0.73); find_rank identical; no reference report changes; clip D: zoom 6.5x found (scene 4.33x, object 4.40x on 41 pairs), size held within 1.5x with the zoom out, the 23.4-s "sudden change" gone (a zoom burst) |
| **edits2** (AM24-AM25; method 121-122) | the edit reading kept per video in `<storage>/readings/edits/` (size, ctime, head and tail hashes, version), shared by `run` and `edits` (`--fresh`); replays in daylight found by matching pictures (an FFT bank on the scan's thumbnails, the camera's own shake for timing, a steadiness and a sharpness test) | `edits.py`; test_edits 64 | reference reruns cold / warm / stale: 812 of 812 identical each, 7,788 -> 6,605 s warm; census of 843: no reading differs, no replay called, the guard silent on 24 spans; drawn: 130 of 160 true replays found, 0 of 160 re-filmed views called |

**Checks on the merged tree** (71df60f, snapshot `coord/snap_m2`): suites on the CPU (22654) and the card (22655): ALL SUITES PASS,
34 suites and golden; every count is c6f1cfc's plus the strands' (reduction 771, edits 64, camera 171, stars 38,
phone 61, satellites 128 new, golden 267; gpu 203 and 276; gui 879). The 15 reference files rerun --strict (22656)
against c6f1cfc's (19884): of 812 output files exactly the 8 approved rows differ. The five clips through `run` (22657,
scratch): clip D's zoom of 6.5 times found and the clip a phone's; clip E "Yes: about 17 pixels a second against the
stars (0.62 degrees a second on the sky), faster than all 66 stars"; clip B Can't tell (1 of 34 stars as fast); clips A
and C as before.

**History.** The unpushed commits were rewritten after these checks (`git filter-repo` over everything not on
`origin/main` or local `main`): the seven file names became the clip letters in every file and message; every tree at a
branch tip that had no name is byte for byte as before, so the checks above stand. `main` and every pushed commit are
untouched.

## Decisions from the second round, each with a recommendation

**Jacob's answers, 2026-11-23** (multiple choice): 22, 25, 26, 27, 30 and 31 kept as recommended; 23 and 28 kept, each
with a null to measure later; the next strand (24, 29 or AM26) **held for his reading** of the 0.6 line; 33 **left as it
is**. 32 (the first Space-Track fetch, and the clips' times and places) and 34 (scratch) remain his.

35. **Not yet in `amateur`: the tune session's TU9** (the report card's conclusion in one short sentence, Jacob's
    request of 2026-11-23; `tune` 91cde5d, on the 0.6 line as `tune-06` 0a60dcc, made on the rewritten history).
    `Case.conclusion()` becomes `_concluded()[:2]` with `in_short()` the third; every conclusion branch needs a short
    sentence or test_reduction's walk fails. This round's `stars` in `run` added branches (`against_stars`,
    `stars_said`, `guard_head`: "against the stars, it moves about N pixels a second"; "the stars cannot tell the two
    apart") that will need theirs. *Recommendation:* after your reading, merge `tune-06` into `amateur` in one sitting,
    add those short sentences, then the suites and the reference reruns once.

22. **Kinematics on one scale under a confirmed zoom** (scale). Without it clip D kept a "sudden change" that is a zoom
    burst. *Recommendation:* keep.
23. **The zoom check's 0.25 margin** is `record_check`'s judgement, not a null; a mixed drawn case clears it by 0.02.
    *Recommendation:* keep; measure a null on more mixed drawn cases.
24. **An approach's time to contact from a template link is not read** (the template's sky margin does not grow with the
    object). *Recommendation:* next, the object's own outline per frame (`object_box`).
25. **`stars` in `run` only on a phone's or a consumer camera's video** (runguard went beyond the brief: the grey test
    alone catches 27 of 147 PURSUE videos, where the plate solve names no star). *Recommendation:* keep.
26. **Clip D gets no hand-held guard rows**: its layers measured about 20 px/s against a mixed background (lorries,
    walls, clouds). *Recommendation:* keep the guard's rule; the mixed background is the follow work's open point.
27. **A "No" over a held picture is kept** (`rank` reads it). *Recommendation:* leave.
28. **The pointer test's 5-degree steadiness** is a drawing tolerance. *Recommendation:* a null from coloured phone
    scenes later.
29. **The stars' k is not fed to the scale step** (it would change conclusions wherever the stars are named; a
    report-changer). *Recommendation:* the next `stars` step, with your word.
30. **Daytime replays by picture find nothing on real data** (held to drawn clips and nulls; about one drawn replay in
    seven missed). *Recommendation:* keep it on (+14 % of the edit reading, once per video); add a real daytime
    known answer when one exists (AM13).
31. **The kept edit readings** (`<storage>/readings/edits/`, 6-70 kB a video) have no cap, and `mcdonald clear` leaves
    them. *Recommendation:* keep; a purge option later.
32. **Satellites: the first live Space-Track fetch is yours** (the account, the file, then one command; README-technical
    and method 116). The match needs the clip's time (to the second is best; a 21-s path stays worth reporting to
    about 50 minutes either side, a 5-s path to about 6) and place: for clips B and E, the sender's originals.
33. **A person's name in public history.** The phone round's handoff (`docs/handoff-phone.md`, on public `main` since
    2026-11-01, so in the releases v0.4.3 to v0.5.9 and their Zenodo archives) named the witness's external folder,
    which carries a surname, and the place and date of filming. The tree no longer does (clip W). Removing it from
    pushed history needs a force-push, and from Zenodo a new version cannot unpublish the old ones.
    *Recommendation:* your call; at least confirm with the witness that it is acceptable.
34. **Scratch to clear after reading** (the clips' outputs): `runguard/runs/{clips_before,clips_after,clips_after2,
    clips_m2,stars_at,tracks,clip_report_diffs.txt}`, `scale/runs/clipd_*` and `scale/tmp/` clip files, `sat/runs/clips`,
    the first round's `clock/runs`, `edits/runs`, `follow/runs`, `follow/frwork_*`, `guards/runs`, `stars/home*`,
    `coord/runs` (public data, kept as the baselines), `edits2/runs/ref_*` (2.2 GB, public).

## On `amateur` now

| what | where | held to |
|---|---|---|
| **The clock** (AM1; S9 begun): every frame's presentation time read from the packets; a clock read as even, even at another rate, rounded or uneven; the rate every stage uses changes only where the header's rate misplaces the last frame by more than half a frame; on an uneven clock each frame's own time (`clip.Rate`); the pictures' own rate from repeats in a rhythm (`clip.picture_rate`); `flicker` reads brightness at the pictures' own times; the report says the clock in a line where it differs from the header's | `clip.read_clock`, `Rate`, `seconds`, `time_of`, `picture_rate`; `flicker`, `kinematics`, `projective`, `look`, `mark`, `autolink`, `audio`, `report`, `stages`; method §100-101 | census of 875 videos before and after: only the four 25-on-30 phone clips change (30 -> 25 a second); every reference case to the bit; 5 tests, 25 checks, on drawn clips with 25-on-30, uneven and even clocks |
| **`mcdonald edits`** (AM2, AM10): a video's pieces before anything is measured -- held pictures and title cards, cuts, slowed stretches (each picture shown k times), replays (a later stretch showing the same footage enlarged and/or slowed), annotations drawn in editing (a stroke or a sticker that stays put on the screen while the picture changes, and the point it marks); `run`'s guard: a needs line naming the original footage where the frames measured cross an edit or lie in one | `edits.py`, `stages.run_case`; method §102-103 | 40 checks on drawn clips; census of 843 videos: no zoom burst, blank or field switch called a card or a replay; PURSUE's 7 cards are real titles (PR051, PR055, DOD_111719800, a NASA slate); the guard silent on all 24 reference spans |
| **`mcdonald stars`** (AM3; F53's hook): the stars as the fixed background of a night sky -- points on each frame, the camera's shift, turn and zoom fitted onto a map of the stars (a radial lens term kept only where it passes its tests), tracks joined across gaps, each measured against a fit without it, the other stars its controls; MOVES / HOLDS STILL / CANNOT TELL / NO POWER from that null | `stars.py`, `cli.py`; method §104-105 | 34 checks; drawn fields: a 13 px/s mover read 12.999 +- 0.053 (13.002 +- 0.033 through x264 CRF 28), 1 of 1,243 stars called moving over 40 fields, no track on 48 noise-only clips. Not called by `run` |
| **The hand-held guard and five smaller fixes** (AM4-AM9): on a phone's or consumer camera's video whose background had no power, the checklist answers Can't tell for "did the camera move" and "moves against the background", and the bottom line says the picture's motion is the camera's and the object's together in place of turns, envelopes and velocity changes (AM4); the thermal infrared set gives no weight on such video (AM5); focus hunting named and its frames kept out of size and approach (AM6); `phone` reads a copy's history with no camera record and asks for the original (AM7); `look`'s overview of a dark video shrunk by each block's brightest pixel and stretched (AM8); `comotion`'s table named by its frames and baseline (AM9) | `report`, `focus.hunting`, `camera`, `phone.history`, `look.overview`, `comotion.csv_name`, `stages`; method §106-107 | the population (a phone record, or no overlay and a file written by consumer software) holds no PURSUE video (DVIDS' Elemental H.264 never qualifies; "no overlay" alone reached 30 PURSUE windows); the 15 reference files, 32 objects: 0 report lines, JSON fields, CSV cells or pictures differ; 64 stored case JSONs rendered again give the same reports |
| **The object as its own template** (AM14; S2 begun): a link from a person's (or an agent's) marks that follows an object wider than a spot by its own picture -- zero-mean NCC at five scales round the last, a floor from the template's best score on the marked frames' background, an occluder a lost frame, taken up again only as well as before; `mark --link --follow template` and `run --follow template|auto`; the track file and the sheet carry the box | `autolink.follow_by_template`, `tracksheet.sheet(boxes=)`, `stages.run_case(follow=)`; method §108-109 | run only when asked; `find_rank --link` identical on its 11 cases; every reference file's 812 outputs identical; drawn clip: 71 of 90 frames held within a quarter of the object's height, every frame hidden by a sixth or more lost, taken up again after the wall |
| `test_phone` in `tools/suites.sbatch`; IDEAS AM11 (colour), AM12 (depth order against the scene), AM13 (an insert known-answer set), left for later | `tools/suites.sbatch`, `IDEAS.md` | -- |
| **The sky** (AM15-AM17; F37, F39, F53; added 2026-11-22 on Jacob's word): Astronomy Engine 2.1.19 vendored (MIT, byte for byte; `_vendor/astronomy.py`, `THIRD_PARTY_NOTICES.md`), the Yale Bright Star Catalogue shipped (9,096 stars, 341 IAU names; `bright_stars.csv`); **`mcdonald sky`**: for a time and a place the Sun and twilight, the Moon, the planets and the stars above the horizon, each with its rate and heading, and those inside a direction or a solved field with the chance of so close a body on random directions in the sky (never a name on position alone); the least sunlit height on a line of sight; a **blind plate solve in `stars`** (no time or place needed): k, the field, its centre and roll, every star named, the object's path in RA/Dec in deg/s, and with a time and place its bearing and height; a hook for satellites (`sky.satellites`, `tle_source`) | `sky.py`, `platesolve.py`, `stars.measure(plate=)`; method §114-115 | suites 19293 (33; test_sky 101); the reference files 0 differences (19173); the engine against JPL Horizons (worst: Moon 16.2", Jupiter 4.7"); twilight 24 of 24; 0 of 1,200 drawn null pictures solved; 793 of 1,000 drawn real-sky fields solved, none wrongly; tetra3's frames 89.26-89.34 px/deg (88.5 nominal) |

**Final checks on the merged tree** (a `git archive` snapshot of cb20ba9, `/scratch/mcdonald/amateur-2026-11-20/coord/snap_final`):

- Suites, CPU (job 18213) and card (18214): ALL SUITES PASS, 32 suites each. Against dev-0.6 4d9287e (17305):
  test_measurement 796 -> 840 (clock 25, follow 19), test_reduction 734 -> 755, test_cli 140 -> 150, test_focus 19 -> 33;
  new test_edits 40, test_stars 34, test_phone 53 (newly in the list); gui 803 + 1 skip, golden 266, gpu 203 + 1 skip on
  the CPU and 276 on the card; every other suite as before.
- The 15 staged reference case files (`/hugespace/local/mcdonald-cases-dev06/files`, 32 objects) rerun with
  `tools/rerun_cases.py --strict` (array 18211): every one to its own numbers, 0 differences. Against the same files
  rerun on 7531ede (array 17355): all 812 output files identical (case fields, JSON by key, Markdown and CSV by line with
  paths masked, figures by pixel; `coord/runs/compare_ref_final.txt`). Total rerun time 6,905 -> 7,309 s (+6 %, mostly
  `edits`' whole-video decode in `run`).
- The seven clips end to end (array 18212): below.

## What the seven clips get now (scratch only; numbers, no pictures)

| clip | before (0.5.9) | on `amateur` |
|---|---|---|
| Clip A (`run` 1-470, agent marks) | 30 fps, 15.7 s; "moves against the background: Can't tell, ... so did the background"; "Did the camera move? Yes"; bottom line on a turn like a quadcopter's and a sudden change at 6.1 s; reason: thermal set "2.7 times as common on aircraft" | 25 fps, 18.8 s, every px/s and Hz x25/30 (line's rate 9.2 -> 7.6 px/s); both rows Can't tell, "that is the camera's motion and the object's together"; focus hunting named (frames 145-213, x4.1) and kept out of size; the thermal set given no weight; a line that the file is an Apple copy, with the request for the original; `edits`: card 632-756, replay 757-1106 of 5-348 at x2.5 |
| Clip C (`run` 90-300) | 30 fps; "moves against the background? Yes ... which held still"; "a pigeon turning at twice the pull of gravity"; "velocity changed suddenly at 4.9 s"; "straight flight toward or away predicts best" | 25 fps (21.0 -> 17.5 px/s); Can't tell, the guard's sentence in place of the turn, pigeon, change and model comparison; focus hunting 183-205 (x3.4); `edits`: the unlabelled replay 306-475 of 136-304 at x3.1, from 12.2 s |
| Clip E | no background: nothing could be said of the point | `stars --at 665,443@57`: **MOVES**, 17.24 +- 0.15 px/s for 21.2 s on 460 frames, faster than all 69 stars, 116 times its own error, toward 101 deg clockwise from up; `edits`: the ellipse 29-56 round the point at (664, 442) |
| Clip B | -- | `stars --at 1047,413@244` (188-662): 15.2 +- 0.7 px/s, CANNOT TELL (1 of its 34 stars, among lit trees, as fast); `edits`: arrow 192-226, card 667-727, 728-1345 each picture shown 4 times |
| Clip D | Find never lists the object; the spot link holds 283 of 415 frames and reaches no later mark | `mark --link --follow template` from three marks: 445 of 525 frames (256-780), each loss a pole, lamp, bridge or the frame's edge; `run --follow template` runs every stage. Its report still answers "moves against the background? Yes, about 20 px/s" (the whole scene: lorries, walls and clouds; 9 px/s against the clouds alone) and still weighs the thermal set -- see decision 10 |
| Clip E, plate solve (`stars`, no time or place) | -- | solved: 49 stars (Deneb, Schedar, Caph, Alderamin ...), **27.50 +- 0.03 px/deg, field 62.7 x 37.8 deg**, centre RA 334.5, Dec +54.4; the lens term -0.026 (the -0.129 before was the camera's 22-degree turn); the mover **0.626 +- 0.003 deg/s toward 98 deg** east of north on the sky, RA 303.1 -> 324.8 over 21 s |
| Clip B, plate solve | -- | solved in two parts (Vega, Altair ...; 18.45 px/deg); the arrowed point 0.747 +- 0.009 deg/s, still CANNOT TELL against the stars |
| Clip G, clip F | -- | `edits`: clip G's arc, card, two slowed stretches, a slowed replay and stickers; nothing on telegram |
| (all) | `phone`: "no timed-metadata track" | `phone`: the writer (Apple Core Media, or an ffmpeg-based app's blank template), a dropped sound track, that the time is the copy's, and the request for the original |

## Decisions for Jacob, each with a recommendation (all answered 2026-11-22: see "Second round" above)

1. **Where `amateur` goes.** It is dev-0.6 7531ede plus this round, and changes no reference report. *Recommendation:*
   merge it into `dev-0.6` when you have read dev-0.6 (a fast-forward of dev-0.6 to `amateur` is possible: nothing was
   committed to dev-0.6 since 7531ede).
2. **The seven clips in the public repository, before any push.** Method sections 100-109, the IDEAS rows AM1-AM14, the
   CHANGELOG entries and some test docstrings name the clips by file name (clip A, clip B, clip C, clip D,
   clip E, clip G, clip F) with their measurements, described as "seven phone clips sent to the maintainer". No
   picture, frame or sender's name is in the repository. *Recommendation:* ask the sender; failing that, replace the
   names by "clip A" to "clip G" before any push (a mechanical edit). The same rule as the Galileo numbers already on
   dev-0.6 (sections 97-98).
3. **The clock: a rounded clock read evenly.** On the four 25-on-30 clips the 67-ms steps carry no more motion than the
   33-ms ones (1.12x, 1.02x by the point; 0.95x, 1.32x by mcdonald's track), so those times are the editor's rounding;
   reading them would plant a 5-Hz slow-down. *Recommendation:* keep (method 100).
4. **The clock's words: "they hold about 24 different pictures a second"** (what was measured), not "the camera took 24".
   *Recommendation:* keep.
5. **`run`'s edits guard.** It changes no reference report and costs a whole-video decode in every run (+6 % on the
   reference reruns here; the strand measured +9 %). *Recommendation:* keep, and cache the edit reading per video in the
   storage folder (not built).
6. **The guard on edited PURSUE videos.** A run on PR051 or PR055 (real title cards: "zoomed in", "slow to 60% speed",
   "Original Video") now gets an `edits` stage and a needs line naming the original footage. Neither is a reference case.
   *Recommendation:* accept: it is right.
7. **`stars` in `run`.** Not wired: an optional stage only where `layers` had no power and the frames' median grey is
   under 50 (all 15 reference stretches are 66-121), beside the guard's sentence. It touches `stages.STAGES`/`ORDER`/
   `COMMAND` and the window's `STAGE_WORDS`. *Recommendation:* yes, as the next strand.
8. **The phone work's open design point, on sensor video.** Where a sensor's picture held still, "Did the camera move?"
   says Can't tell while "moves against the background?" says Yes. That is so on 8 of the 32 reference objects (PR097
   objects 1-5 and 8, PR141's two). *Recommendation:* Can't tell there too; it changes those 8 rows and nothing else
   (a report-changer: your word).
9. **The phone population's container check** (a phone record, or no overlay and a file written by consumer software):
   "no overlay" alone reached 30 PURSUE windows (FBI and police video, cropped clips, windows of PR051 and PR113).
   *Recommendation:* keep the container check.
10. **Clip D falls outside that population.** The symbology step "solves" a north pointer by colour on 59 of its 175
    frames (radius 377 px, turning 13 deg/s) on a phone's daytime clip, so the clip counts as having an overlay: no guard,
    no copy line, and the thermal set still weighs it. *Recommendation:* a next fix: a burned-in display must hold across
    the clip before it takes a consumer-software file out of the population, and the chroma pointer needs a test of its
    own on phone video (the "no overlay" gate also fires on windows of PR051 and PR113 that have a display elsewhere: an
    older issue).
11. **The template link's next steps.** (a) Stitch pieces across a gap no pass crosses (clip D's mark 700 is untied
    across 556-604); (b) give the stages the template's scale: clip D's box grows 6.5x as the phone zooms, yet the
    camera stage sees no zoom and the closing row says its size could not be read; (c) a window control: an explicit
    "follow its own picture" choice first, `auto` as a default only after more clips. *Recommendation:* (b) first.
12. **`edits` next.** Replays in daytime footage by matching pictures (not built); slow-downs made by blending and k over 4;
    one-line cards read as blanks (PR051's "50% speed": `CARD_TEXT` 0.003 is a trade-off against sensor mode symbols);
    missed cuts between scenes of like detail (about a third; PR113's splice at 18.3 s); `batch` and Find skipping cards
    and replays; an annotation's marked point seeding `mark --set`; and `edits` reading its own presentation times where
    the clock's `clip.read_clock` now gives them. *Recommendation:* the daytime replays and the cache first.
13. **`stars` next.** A rotation model for long pans with the focal length fitted (clip E's kept lens term, k1 -0.129, is
    almost surely its 21-degree turn, not the lens; the model would also give k from the stars); then the plate solve
    (F53: `stars.plate` is the hook and the star map is written), which needs a solver and that solver's null.
14. **The clock next.** Kinematics still assumes even steps on an uneven clock (no real clip with one is known); a repeat
    detector for very dark video (clip E shows none).
15. **CI before any push.** `.github/workflows/suites.yml` does not run test_edits, test_stars or test_phone.
16. **Scratch to clear after reading** (private clips' outputs): `/scratch/mcdonald/amateur-2026-11-20/coord/amateur_final`,
    the follow strand's `clip D/`, `home/` and merlin's `/scratch/mcdonald/amateur-2026-11-20/follow-merlin/`; the edits
    census scans (2.4 GB, public data only).
17. **`stars` solves the plate by default on the command line** (`--no-plate` to skip; off in the function, so no caller's
    numbers move). It costs about 30 s on a clip with no stars. *Recommendation:* keep it on.
18. **Satellites next** (Jacob, 2026-11-22: "I do want satellites but we can get to that next"): SGP4 into `tle_source`
    (TEME to J2000; `sgp4` is MIT, its pure-Python form can be vendored as the engine was); current elements from CelesTrak
    need no account, **past ones need a Space-Track account**, whose login stays with Jacob in a file he makes and mcdonald
    reads (no agent handles it). With a solved field, a time and a place, a satellite is then matched on position, rate and
    direction together, at the survey's chance (0.02 % within 2 deg with rate and direction).
19. **Not built in `sky`:** a rolling-shutter correction (clip E's fit misses by 2.7 px a frame), fields narrower than
    about 10 deg (the catalogue's depth), F38's ADS-B. `stars` in `run` stays decision 7.
20. **Joining the 0.6 line.** Another session's round (`tune`, Jacob's fine-tuning: Find's rows joined, `mcdonald clear`
    and Start over, the report card, exercise 1 on PR169; its record `docs/handoff-tune.md`) is on branch `tune-06`, made
    from `amateur` 0c55fa5, all 32 suites passing there. `amateur` now also holds `sky` (4341246). They overlap in
    `cli.py` (COMMANDS: `clear`, `sky`), `stages.py`, `report.py`, `suites.sbatch`, CHANGELOG, IDEAS and method.md.
    *Recommendation:* merge `tune-06` into `amateur` (or both into dev-0.6) in one sitting, the conflicts resolved by
    keeping both sides, then the suites once on the result.
21. **CI**: `.github/workflows/suites.yml` does not run test_sky either (with decision 15). **Scratch to clear** (with
    decision 16): the sky strand's `runs/` on arthur and on merlin's own /scratch (numbers and plots, no frames).
