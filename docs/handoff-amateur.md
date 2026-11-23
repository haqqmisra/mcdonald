# Handoff: what seven amateur phone clips taught mcdonald, on branch `amateur` (2026-11-20 to 11-22)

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

## Decisions for Jacob, each with a recommendation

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
