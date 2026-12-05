# Handoff: `mcdonald audio` brought to a methods paper (branch `audio-paper`, from 2026-11-22)

Jacob, 2026-11-22: "it is fine to do any and all development to finish mcdonald audio (including GUI) if we write a
paper", and "start on the tests and any development needed before writing a draft; use any cluster resources through
Slurm". Venue: **Acta Acustica** (EAA; diamond open access, no charge), a *Technical and Applied Article*: methods from
accident investigation, forensic audio and flyover acoustics applied to the sound of released sensor video. No
pre-submission inquiry (Jacob). Merging, versions and releases stay Jacob's word.

Worktree `/hugespace/models/mcdonald-audio-paper`; working files `/scratch/mcdonald/audio-paper-2026-11-22/`
(`tracks.py` lists every sound track: PURSUE from `records.csv`, AARO's 34, the DVIDS controls).
The analysis side (corpus runs, plant studies, figures) lives in the PURSUE repository:
`analysis/tools/audio_*.py`, `acoustics_survey/` (the prototypes of 2026-10-16/17) and
`analysis/methods/acoustics_methods_survey.md` (§8: the ranked ports Ac1-Ac10).

## STATE 2026-12-03: QUIET SPEECH MERGED; THE CODE OF RECORD MOVES TO THIS HEAD (start here)

Jacob, 2026-12-03, on the Argyle speech screen's finding that Silero's gate hears no voice under about -50 dBFS:
"sure give it a try". Built on branch `audio-quiet-speech` from 7947509 (worktree
`/hugespace/models/mcdonald-quiet-speech`): a quiet record is also read raised, and what its gate hears that the
as-recorded gate did not is added, marked raised (`SPEECH_RAISE`, `--speech-raise off`; method §11 "Speech"). The
as-recorded reading is unchanged, so every other field of every reading is too. Study: uap
`analysis/corpus/audio_quiet_speech/`. Jacob, 2026-12-03: "yes, merge and make edits": merged into `audio-paper`
(fast-forward to a2916b7), and the code of record for the paper moves to this head (7947509 plus the raised
reading). The sealed tests (T1-T4) stay 606a883's; T3's word errors were not read again. Record run on arthur
20261203-124717: the 29 suites of record pass (4,865 PASS, 1 SKIP; test_audio 419, test_golden 313; test_breaks 23
and test_phone 44, not in the counts of record, pass too). The paper (Overleaf) says so: the SI's opening paragraph
and "Impulses and speech" (the raised reading, measured on development material only, and its cost: words on 3 of
120 AeroSonicDB backgrounds and 1 of 946 Argyle files), the main text's "Other readings".

## STATE 2026-11-30: THE TWO-CHANNEL READING ADDED

Jacob, 2026-11-30: "build it on a branch. it will be some time before the paper is submitted, so let's include it" --
a reading of a file's two channels (`channels`; method §11 "The two channels"; IDEAS Ac30), so that the stage tells a
phone filming a screen from a recorder's own sound line. It was built on branch `audio-twomic` from 606a883: reading
432fc5d, docs and goldens after it, src unchanged since 432fc5d. The code of record for the paper moves from 606a883 to
this branch's head, which is 606a883 plus the reading. Every other field of every reading is unchanged: the round-5
corpus harness (PURSUE 152, AARO 34) and T4's field-set reader (94) on the snapshot were compared field by field with
606a883 (uap `analysis/corpus/audio_twomic/compare_*.txt`): 279 identical, one differing only by a NaN in both. The
sealed tests (T1-T4) stay 606a883's. The reading's own test is a known-answer set built blind by an agent
(`/models/data/mcdonald/channels_2026-11-30`; private phone items in scratch), read once by a protocol fixed first (uap
`analysis/corpus/audio_channels_test/`): no false two microphones in 78; 15 of 72 pairs found (all 17 out of the wind
but two; none of 55 under a drone's rotor wash); spacing low (median 0.75). The 0.6 line (open question A3 on rel-0.6)
merges `audio-paper` when its code is final: it is again final at this head, with the reading.

## STATE 2026-11-27 (later): ROUND 4 ADOPTED; THE FINAL CODE

**Round 4 is on the branch** (this commit's parent chain: round 3 e790b2e, then round 4). Three agents removed the wrong
names the new mixing test found on development recordings (scratch `/hugespace/scratch/mcdonald/audio-paper/round4/`,
`LEAD.md` there; each agent's report in `agents/<name>/REPORT.md`): a comb names an airframe only inside its blade-pass
range measured in flight plus a margin (0.2 % propellers, 0.3 % rotors; `_in_flight`, `FLIGHT_MARGIN*`), on every naming
path; a blade-pass on a slower machine's comb names nothing (`_slower_comb`), and a comb with no fundamental in the band
needs four of five members (`SEARCH_MOST_UNDER`); and a UH-1Y entry (Jacob: "Add it, cite NAVAIR"), named by two geared
tones (34.50 x and 139.5 x), with "one comb is one aircraft's" between contending entries (`_contenders`). Development
mixing study: wrong or false readings 12 (8 pairs) -> 0; the lead's validation set dev_2026-11-25 (never tuned on):
4 -> 1 (a UH-1Y over AARO PR-017, whose own lines near 1,095 Hz complete an Osprey); UH-1Y named alone on 5 of 9 of its
spans; nothing else named; named alone and half levels unchanged for the other aircraft. ALL SUITES PASS (job 54264,
4,701 checks). The section below is the state before round 4.

## STATE 2026-11-27: ROUND 3 ADOPTED, ROUND 4 (wrong names in mixes) IN PROGRESS

**Round 3 is on the branch** (Jacob, 2026-11-26: "Adopt it without the passage rule and update the paper"): a C-130's or
C-130J's comb of two members (`_few_members`), a helicopter's geared tones ranked and summed at a found comb
(`tones_summed`, the CH-47's `geared["more"]`), and a guard for the propeller entries (a searched tone on a member of
another searched comb is that comb's: `SEARCH_OWN_K`). The round, its measurements, what was tried and dropped, and what
was found about 72e7113 itself are in the PURSUE analysis repository, `analysis/corpus/audio_round3_prototype/README.md`
(and the lead's notes beside it); the ceiling study that started it is `analysis/corpus/audio_ideal_detector_72e7113/`.
On development data: planted cabins at 24 dB 358 -> 383 of 692 (through a phone 297 -> 319), no false-naming count
moved, Argyle none of 593. ALL SUITES PASS (job 49985: 4,662 checks, audio 222, golden 307).

**Not yet done for this code, on purpose:** the final studies, the sealed set, the paper. Jacob's decisions of
2026-11-26/27 (asked as multiple choices): (1) the planted study of cabin recordings is replaced by a new MIXING TEST
(the PURSUE analysis, `analysis/tools/audio_mixtest.py`; protocol in `analysis/corpus/audio_mixtest_heldout_2026-11-25/`):
the sealed set's spans mixed into the tracks on a broadband scale, floor to plateau, with the ideal detector beside it
and intervals from whole clips and tracks; (2) the sealed set is read alone once more by the final code, paired with
72e7113's reading; (3) **fix first, then test:** the pilot on development recordings found 2 of 143 mixed pairs named as
the WRONG aircraft at some level (by 72e7113 too), so the mixing test is first run at full scale on development
recordings, guards are built, and only the final code reads the sealed set. So the code of record for the paper is NOT
this commit but round 4's result; `main` is untouched; nothing is pushed.

## STATE 2026-11-26: ROUND 2 IS DONE

**Code of record: 72e7113** (branch `audio-paper`; frozen snapshot `/scratch/mcdonald/audio-paper-2026-11-22/snap-72e7113`;
ALL SUITES PASS on b6f5a25, the same code: job 42474, 4,643 checks). `main` holds the branch as it was before the round
(fcb8957, merged on Jacob's word of 2026-11-25); round 2 is NOT merged into `main`:
`git -C /hugespace/models/mcdonald merge --ff-only audio-paper` does it (a fast-forward). Nothing is pushed or tagged.

**The result** (uap `analysis/corpus/audio_paper/round2_numbers.txt`, uap commit 5fab8f9d; "Round 2: log" below has every
step): the new sealed set, read once by each code, 44 -> 64 of 121 right, none wrong, none of 90 other aircraft named
(the code of record named one); planted cabins at 24 dB 41 % -> 52 % (through a phone 18 % -> 43 %), and 88 % where the
second tone itself stands 6 dB over the track's noise; every false-naming count equal or lower.

**Paper:** draft 4 is a LOCAL commit in `manuscript/audio` (4ea1e1c; not pushed to Overleaf: Jacob's word), preview at uap
`analysis/corpus/audio_paper/main_draft4_preview.pdf`. It runs to six pages by 21 lines of references (draft 3 filled
five exactly). Cuts are Jacob's to choose; candidates, each about two to four lines: the sentence on synthetic tones
(Validation), the "Public benchmarks" paragraph under Table 2, the earlier version's counts on the sealed set, the
tone-level sentence, the table's third MV-22 row's range. Left out for length, with their numbers in
`round2_numbers.txt`: the open validation set (25 -> 39 of 64), the first sealed set as development data (40 -> 54 of
72), AeroSonicDB's training clips (1 -> 0 of 1,479), the comparison with the earlier version on the planted study, the
CH-47's tone family, and what turns at the C-130's tone (a nine-piston hydraulic pump: its source, FAA data sheet
E-282, was read from an archive capture and needs a person's re-read; `refs_check.md`).

**Jacob's:** push the paper; merge round 2 into `main`, tag, release, Zenodo; the 17 usual first citations for order
tracking that no agent could read (uap `analysis/methods/audio_order_tracking_refs.md` marks each); co-authors, funding.
**Spent:** `heldout_2026-11-25` (read once by each code) and `dev_2026-11-25` (read at each integration round as the
validation set; never tuned on). For a later round: the reserve of 65 reviewed, never-analysed spans
(scratch `audio-paper/reserve_reviewed_unused_2026-11-25.tsv`), and IDEAS Ac18-Ac22 (flight decks; a UH-1Y entry once
its rotor speed is sourced; the tone's window from the comb's own uncertainty; the two-member comb; what turns at the
unexplained tones). `/models/data/mcdonald/README.md` and its checksum list still name none of the held-out sets.
Scratch to delete when no longer wanted: `round2/agents/wpb/cache` (18 GB), `round2/agents/*/cache*`, `bank`.

## ROUND 2 AS IT WAS SET UP (Jacob, 2026-11-25; done 2026-11-26)

Jacob, on the paper's abstract ("recordings made inside aircraft were named correctly in 41 % of trials at the loudest
level tested"): "Can't we do better than 41%?" Then: "That is fine. We want mcdonald audio to be as good as we possibly
can. Set this work up in a handoff." **Goal:** name recorded aircraft more often, with no more false namings, then test
the result fairly on a NEW sealed held-out set and update the paper.

**Read first:** the diagnosis, uap `analysis/corpus/audio_diag_named41/README.md` (tool `analysis/tools/audio_diag_named41.py`,
uap commit 43bb4897); then "Completion round: log" below (how a round works: changes prototyped off the branch in their
own git workspace, each round frozen as a snapshot, jobs only on frozen snapshots, Cannon mirror compared Cannon to
Cannon); `docs/method.md` §11; memory note `mcdonald-audio-paper`.

**What the diagnosis found** (development recordings only, frozen code 50d5c53, planted at 24 dB, release encode): 287 of
700 runs named (41 %). Of the runs not named:
- **111 are a misread fundamental:** the targeted search finds the propeller's comb but reads its fundamental more than
  0.15 % (the second tone's window) off what the same recording reads alone, so it looks for the second tone in the
  wrong place. CH-47 909460: F read 11.188 Hz for 11.243 in all 37 of its failures, while its 691-Hz tone stands 6 dB
  over the planted line. If every misread were then named: at most 57 %.
- **About 140 have a second tone too weak to hear:** in five cabin recordings the tone is 23-40 dB under the planted
  line (the study sets the planted line, not the tone, at 24 dB). Ten to 15 dB more sensitivity alone: about 47-49 %.
- **About 160 never find the comb**, or a guard refuses it (69 of these are MV-22 967062, not named even alone).

**Rules for the round (as the completion round's; set before any change):**
- **Seal a NEW held-out set before any code change.** The 2026-11-23 set was read once and is spent; it is development
  data now, and its 32 misses are worth diagnosing. Follow `/models/data/mcdonald/aircraft_audio/heldout_2026-11-23/README.md`
  exactly (an agent did it in a few hours): DVIDS via a stealth Chromium under xvfb, scripts in
  `/hugespace/scratch/mcdonald/audio-paper/airframes3/scripts/` (`dvids_search.py`, `dvids_pages_browser.py`,
  `get_clip.py`); labels from each clip's page and keyframes only; nothing measured in the sound but loudness; spans
  in flight, on board; `SHA256SUMS`; read once, on the final code. Exclude every clip already used: the 291 ids in
  `/hugespace/scratch/mcdonald/audio-paper/dvids_ids_already_used_2026-11-23.txt`, the clips of `heldout_2026-11-22`,
  `heldout_2026-11-23` and `dev_2026-11-23` (their `pages.json`), and any clip from the same unit and date as one of them.
  Aim for at least 72 spans of the table's airframes (more MV-22s whose nacelle angle the frames show) and look-alikes.
- **Grow the open development set** (`dev_2026-11-23` holds only 2 spans of table airframes) from other shoots, the same
  way, for tuning. Development data: the 11 training recordings (`audio_validate.REAL`), the dev sets, both earlier
  held-out sets, the planted studies, and Argyle.
- **After every rule change, rerun everything** and compare with the round's baseline: the planted studies on the 35
  tracks (synthetic and real; decoys), the Argyle 593 pieces (Cannon), ENF-WHU, the corpus, and the diagnostic.
  **False namings must not rise:** at 50d5c53, synthetic decoys 3 of 1050 (all by the search), real decoys 12 of 1680
  (the C-130J idling 10, the MQ-9 2), real recordings as another airframe 0 of 3048 encoded and 1 of 3048 through a
  phone, Argyle none, AeroSonicDB's training folds none.
- **Job sizing:** `-c 1` for serial code (more array tasks for speed); `cpuuse JOBID` on each new kind of Cannon job;
  arthur jobs at `--nice` 1000 or more, `--constraint=avx2` where they read `/scratch`.
- **Jacob's word:** merging, tagging, releases, and pushing the code. Ask him first whether to merge `main` (c87311a,
  which added the suite-count check to the test job) into `audio-paper` before the round. Overleaf: fetch first; push the
  paper when he asks (he did for draft 3 and its abstract).

**Work, in order:**
1. **WP-A, the fundamental (most of the gain).** Find why `airframe_search` reads F off on these mixes (it refines F from
   its harmonics' own peaks in +-0.3 % windows, twice, since round r10). Candidates: weight harmonics by their own
   strength and by order (a high harmonic places F k times more precisely); leave out harmonics that sit on the
   track's own lines (`before`); or look for the tone over F's own uncertainty and accept it only if the comb refitted
   at tone/R still holds, with the same chance test as `companion`. Start with CH-47 909460 and C-130 387408/387446,
   C-130J 1016616 (the diagnosis lists the runs). Check the series path too (3 of its 84 failures misread F).
2. **WP-B, hear weaker second tones: order tracking.** Every entry's second tone is geared to its propeller or rotor
   (the T56 gearbox, the H-60's tail rotor, the CH-47's and MV-22's transmissions), so it keeps step with the
   blade-pass. Follow the blade-pass's phase through the record from its strongest member, resample the sound to a
   constant shaft angle (computed order tracking; cite the standard references after reading them), and read the tone
   at order R in one long spectrum; chance from orders 2-8 % off R, as the finer-comb rule does. Expected gain about
   10-15 dB on records of one to two minutes. It may also cure IDEAS Ac14 (a track's own steady line standing in for a
   second tone, the MQ-9 decoys on PR111 and PR-017): a line that does not keep step with the blade-pass loses.
3. **WP-C, combs never found** (126 runs besides MV-22 967062), and 967062 itself; after A and B.
4. **Freeze, suites, final runs** as the completion round did ("Final runs" in its log; uap
   `analysis/tools/audio_final_runs.sh SNAP TAG`, the new sealed set by name once: add it to `audio_heldout.py`'s sets).
   Benchmarks a naming change touches: AeroSonicDB (its test fold was read once already; report a second read as such,
   or use AeroSonicDB 3K v2 as a fresh test, `analysis/methods/audio_benchmark_survey.md`) and DREGON if a series' F
   changes. RECORD 139, Kabealo, and ATCO2/ATCOSIM only if their code changes. Argyle on Cannon.
5. **Paper** (`manuscript/audio`, five pages): the new numbers (abstract, Validation, Limits), the new sealed set in
   place of the old, the abstract rechecked with the sciencespeak skill; method notes §11, CHANGELOG, IDEAS.

**Done when:** the named share at 24 dB rises clearly on development data with no rise in false namings, the new sealed
set has been read once on the frozen code, and the paper carries the result, good or bad.

## Round 2: log (from 2026-11-25)

**How the round is run.** Workspace `/hugespace/scratch/mcdonald/audio-paper/round2/` (arthur): `RULES.md` (what every
agent works by), `eval.sh SNAP OUT diag|airframes|real|heldout22|heldout23` (one study on one frozen copy; `--summary`
prints its table), `proto/` (its own git, from the branch at 4b6a21f: `audio.py` is the code of record 50d5c53 but for
`refine`'s docstring), `agents/<name>/` (each agent's clone, snapshots, outputs and `REPORT.md`), `rounds/rN/` (frozen
integration rounds). Agents: `sealer` (the new sealed set `heldout_2026-11-25` and an open `dev_2026-11-25`; working
folder scratch `audio-paper/airframes4/`), `wpa` (the fundamental), `wpb` (the order-tracked second tone), `wpc` (combs
never found, guards, MV-22 967062), `hdiag` (why the spent held-out sets' recordings, read alone, are not named), `lit`
(references read and checked, and the gear trains behind each second tone: uap
`analysis/methods/audio_order_tracking_refs.md`). The lead merges the agents' changes by hand into `proto`, freezes a
round, and reruns everything on it.

- 2026-11-25: Jacob: "Go ahead and merge to main first." `main` (c87311a) merged into `audio-paper` (48c1422, no file in
  common); `refine`'s docstring corrected (4b6a21f); ALL SUITES PASS on 4b6a21f (job 29121: 4,551 checks, audio 114,
  golden 304); the counts of record raised to them (fcb8957); **`main` fast-forwarded to fcb8957** (local; not pushed, not
  tagged, version still 0.5.10). Round 2's work goes on the branch `audio-paper` from there.
- 2026-11-25, `hdiag` (report `round2/agents/hdiag/REPORT.md`; per-span tables in its `out/`): why the spent held-out sets,
  read alone, are not named. 11-23 set, 32 misses: a guard refusing a sound case 9, the tone absent with the comb strong 9
  (six are flight decks or cockpits: a T56 flight deck has the tone 3.8-4.8 dB over its floor, a cabin 12.9-23.9), F
  misread 3, the tone under the thresholds 3 (by 0.3-5.6 dB), off the entry 3, nothing to hear 3, comb missed 2. Ceiling
  with the curable ones cured: 57 of 72, 59 with a third MV-22 entry; 11-22 set 32 of 36. **Why the search misreads F:**
  where every member is over SEARCH_CAP the capped sum is exactly flat (CH-47 420225: 44 grid points, 2.2 % wide) and the
  grid takes the flat top's low edge; `_comb_f0` cannot climb back from more than 0.6 %; 32 of 40 misreads are low, and
  the CH-47's F is 0.4-1.2 % low on 15 of 23 spans. The refined F is not held to MATCH (P-3 465041 ended 1.72 % off an
  MV-22's and is 0.04 short of being named). **About the aircraft:** the MV-22 has three rotor settings in steps (333,
  397, about 410 rpm: 20.41-20.60 Hz, the same 55.49x tone; the table's note on 409 rpm was wrong); the CH-47's 61.44x is
  the 6th member of a family on 10.24x (115.2, 345.6, 691.2 Hz); the P-3's tone holds near 1,583-1,599 Hz and does not
  follow the blade-pass; the C-27J carries the C-130J's tone (5.3905). `hdiag` is now building these into the table.
- 2026-11-25, `lit` (uap `analysis/methods/audio_order_tracking_refs.md`): the T56 C-130's and C-130J's tones fit a
  nine-piston engine-driven hydraulic pump on a geared pad (2.403 an engine turn for 2.4006-2.4015 measured; the C-130J's
  on the condition of nine pistons); the P-3 has no such pump; the H-60's ratio from tooth counts is 4.6136; the CH-47's
  61.4387 is six a turn of its synchronizing shafts; the MV-22's is not found; MQ-9: three blades, 1,591 rpm at 100 %.
  The main-to-tail-rotor ratio as a helicopter's name is published prior art (DE 39 29 077, US 6,307,810): the H-60 entry
  is an instance of it; no fixed-ratio tone naming a propeller aircraft was found in print. 17 of the usual first
  citations could not be read from this host (the note marks each): a person with library access before they are cited.
- 2026-11-25, **r1 = `wpb`'s tone followed in step** (`follow_comb`, `tone_in_step`; proto 0ea4896, frozen `rounds/r1`):
  the rotorcraft's tones keep the ratio (CH-47 61.4414 within 3 parts in 10^4 on 19 spans while the rotor wanders
  0.1-0.5 %), a lock of frequency, not of phase at the microphone (coherence 2-8 s), so the gain is robustness, not
  depth: diag 287 -> 324 of 700 (CH-47 909460 18 -> 49: the follower finds the comb's F itself, and a tone in step is
  not refused for lying on the CH-47's own 115-Hz series), real 281 -> 316 of 692, heldout23 40 -> 42, no false-naming
  count moved (3 / 12 / 0 / 1, the same runs). The four-engine C-130s keep the windows' tests (their heard blade-pass is
  four propellers' sum; following adds noise). A comb that holds still claims nothing. Three of the five "weak-tone"
  training recordings are spans cut from several takes, the tone in one part and the comb in another.
- **THE NEW HELD-OUT SET IS SEALED (2026-11-25 18:45):** `/models/data/mcdonald/aircraft_audio/heldout_2026-11-25/`,
  read-only, 211 spans from 148 DVIDS clips (15,471 s), `sha256sum SHA256SUMS` =
  e71e3fb1a9d70cd48649ea4acc7dff6b08ec0a9ba70ac99cc54c074aeb0e3c36 (653 files; re-sealed at 19:07 after four lines of
  its README were corrected: the first sealing's list, 136b3be3..., differs in the README's line alone, checked by the
  lead against the copy kept in scratch `airframes4/tmp/SHA256SUMS_sealed_first`). Table airframes 121 spans (112 in flight,
  9 on the ground): T56/54H60 C-130 24, C-130J 23, H-60 21, CH-47 20, V-22 33 (4 airplane mode, 7 helicopter mode, 22 not
  seen); C-2A/E-2 none found. Look-alikes and negatives 90 spans of 31 kinds (UH-1Y 12, MQ-9 from the ground 9, A400M,
  C-130H NP2000, C-146, C-295, E-3 and KC-135 4 each, A-29, CH-46, CH-53E, CH-53K, P-8, NH90, T-6 3 each, and others).
  Sourced by the agent `sealer` as the 2026-11-23 set was (page text and keyframes; loudness and a Whisper screen; NO
  frequency analysis), same layout and columns; 93 spans carry an inferred part of the label (its README lists them);
  repeats of used footage posted by a second DVIDS unit were caught by title, date, and length and dropped. No code
  change of the round had reached the branch when it was sealed (prototypes in scratch only). READ IT ONCE, on the final
  frozen code (and on 50d5c53 beside it). An open `dev_2026-11-25/` (76 spans planned) and a reserve of reviewed,
  never-analysed clips follow.
- 2026-11-25, `sealer`'s report (working folder scratch `audio-paper/airframes4/`): **`dev_2026-11-25/`** built, 105 spans from
  70 clips (table 53: T56 C-130 13, C-130J 8, H-60 21, CH-47 10, V-22 12; look-alikes 52), sharing no clip or shoot with
  the sealed set. **The lead holds it as a VALIDATION set: no agent tunes on it** (`eval.sh ... dev25`); it is read at each
  integration round to see whether rules set on the older sets hold on recordings nobody tuned on, before the sealed set
  is spent. A reserve of 65 reviewed, never-analysed spans (50 clips) is listed in scratch
  `audio-paper/reserve_reviewed_unused_2026-11-25.tsv`; used ids now 602 (`dvids_ids_already_used_2026-11-25_after_round2.txt`).
  Found on the way: (1) `get_clip.py` stamped contact-sheet tiles with the wrong time on old renditions (a later keyframe
  than asked); in the earlier sets no label changes airframe, but five span starts take in boarding or a slate (11-23:
  128149, 137639, 336023 from 30 s; dev 11-23: 158563; 11-22: 302350), 146457's airplane mode was not seen, and P-3 160670
  is a narrated report; corrected sheets in `airframes4/oldsets/`. (2) 892431 of the 11-23 set (CH-47) is the same shoot
  as training clip 892553 (same unit and subject, a day apart): one of that set's 12 CH-47 spans was not independent.
  (3) `/models/data/mcdonald/README.md` and its checksum list name none of the held-out or dev sets: add rows at release.
  Not found on DVIDS: any on-board C-2A or E-2; AH-64, AH-1Z, MH-6, Mi-17 on board.
- 2026-11-25, `wpa` (report `round2/agents/wpa/REPORT.md`; clone head 2399f48 = its frozen s3): **the search's F.** The
  capped sum is exactly flat wherever the same bins fall in the harmonics' windows; the three "best places" were the
  three lowest grid points of one flat stretch (CH-47 909460 reads 11.188 on every track because 2 x 11.1875 + 0.125 =
  22.5: the number comes from the bin grid), and `_comb_f0` could not climb back. Now: each flat stretch one place at its
  middle (`_search_places`), a harmonic's place its hump's centre of power (`_search_humps`), a ladder that lets a
  harmonic join only within 3 sigma of the fit so far, weights k^2 / sigma^2 (`_search_f0`), and a fitted F outside the
  entry's range names nothing (`in_range`). Alone: misreads 117 -> 23 (22 of them with no tone at the right F), but named
  only 287 -> 293 of 700; heldout23 40 -> 42, heldout22 18 -> 17 (MV-22 389015 lost: the old low reading had happened to
  reach its tone); synthetic plants 1,074 -> 1,122; no false naming new (real decoys 12 -> 11). What it unlocks is then
  refused by guards (comb found, tone z >= 6, refused: 28 -> 71 runs): `wpc`'s. Its s4 (the tone looked for over the
  comb's 3 sigma, F from the tone; branch `wpa-s4`) is measured and NOT merged: +9 namings, three wrong candidates
  stopped only by later tests.
- 2026-11-25, `orders` (report saved by the lead, `round2/agents/orders/REPORT.md`; catalog `out/CATALOG.md`): every
  development recording stacked on the order axis. Each airframe carries a set of orders that recur from unit to unit
  (CH-47 47 windows with 12 or more of 27 witnesses; chance 0.04): the CH-47's synchronizing shafts (10.24, 20.48,
  30.72, 61.44 x), its 12,263-rpm shafts (18.167 x), its engines' output shafts (22.32 x), and four unexplained; the
  H-60's tail rotor, 57.51 x (992 Hz, on 11 of 11 units), 20.26 x, 11.44 x, 113.67 x; the T56's pump (8.129), 4 a turn of
  the engine (13.535 x), and the supply's harmonics (the "P-3's tone", 1,590 Hz, is the supply's 4th); the C-130J's pump,
  a 929.5-Hz family heard with the ramp open, 2.33 x (the power turbine). The CH-47's table tone is the one that
  depends on where the camera is (0 of 5 spans with a cockpit; 10.24 x in 4 of 4). T56 flight decks carry nothing that
  would name them. No alternative tone accepted ALONE is clean for any airframe (chance on the tracks 3 % at 550-700 Hz,
  4-10 % over 800 Hz). **Built: `tones_together`** (table key `geared`): the CH-47's 7 sources and the H-60's 5 counted at
  one common fundamental; named with 5 (4) sources where the comb stands, or all 7 (5) whatever the comb. On development
  spans and cached mixes against r1: CH-47 spans 20 -> 26 of 34, H-60 13 -> 15 of 19, CH-47 cabins planted 69 -> 89 of 140
  at 24 dB, no look-alike named (0 of 60), the same 7 wrong namings on mixes; chance 0 of 6,560 and 0 of 7,008 null
  placements. It touched 44 spans of `dev_2026-11-25` before the set was reserved (results unread, quarantined).
- 2026-11-25, `hdiag` as `tables` (notes `round2/agents/hdiag/TABLES.md`; clone head 988f7c4): **a third MV-22 entry**
  (3 blades, 410 rpm, 20.50 Hz, its own window +-0.75 % through a new `_match(a)`; Karem US 6,641,365 and 218 windows on
  24 clips); **the multiples rule** (a comb whose standing members all lie on multiples of one m >= 2 is the comb of
  m x F; m = 2 spared where the blade-pass lies under the band); **the CH-47's family** (10.24 x and 30.72 x TOGETHER
  stand in for a 61.44 x not heard; the 3rd member alone named an H-60 a CH-47, so never alone); the table's notes. On
  its own: heldout23 41, heldout22 19, real + 20 encoded and + 5 through a phone (all CH-47), no false naming new.
  `audio_validate` scores an MV-22 named at its other setting as wrong (5 runs of DVIDS 431732, which holds two
  settings): count them apart (`agents/hdiag/scripts/count_planted.py`).
- 2026-11-25, **integration** (`round2/proto`, branch `integ`; the lead merges by hand; `freeze.sh` + `eval.sh` + `cmp.py`):
  r2 = r1 + `orders` + `wpa` (75b73a7; `in_range` joins `comb_ok`); r3 = r2 + `tables` (c2124ba; `multiple` joins
  `comb_ok`, the family's naming takes `comb_ok`, the in-range guard and the follower read an entry's own window). 156
  portable checks pass on r3. Their studies (diag, airframes, real, heldout22, heldout23, dev25) are queued. Still
  out: `wpc` (guards, combs never found), `wpb`'s second pass (the chance door, steady combs, passages, co-modulation).
- 2026-11-25 night, **r2 and r3 against the code of record** (`python3 round2/cmp.py round2/rounds/rN/out`):

  | study | 50d5c53 | r2 | r3 |
  |---|---|---|---|
  | diag (training cabins planted at 24 dB, of 700) | 287 | 352 | 353 |
  | real, training, 24 dB encoded, of those named alone (of 692): the paper's 41 % | 281 | 342 | 343 (50 %) |
  | real, training, 24 dB through a phone (of 692) | 124 | 233 | 234 (34 %) |
  | synthetic plants named (of 2,080) | 1,074 | 1,122 | 1,122 |
  | heldout23 read alone, table spans right (of 72) / wrong | 40 / 0 | 46 / 0 | 47 / 0 |
  | **dev25, the validation set, table spans right (of 64) / wrong** | 25 / 0 | 36 / 0 | 37 / 0 |
  | synthetic decoys named (of 1,050) | 3 | 3 | 3 |
  | real decoys named (of 1,680) | 12 | 11 | 11 |
  | cabins named as another airframe, encoded / phone (of 3,048) | 0 / 1 | 0 / 1 | 0 / 1 |
  | look-alikes named: heldout23 (30), dev25 (41) | 0, 0 | 0, 0 | 0, 0 |

  The gain is the helicopters' (dev25: CH-47 2 -> 6 of 10, H-60 10 -> 17 of 21; the C-130s do not move: 6 of 13 and 5 of
  8). heldout22: + CH-47 787980 and 547600, - MV-22 389015; its unverified "uh60?" span (1000475 from 0 s) is named an
  H-60. r3's five "wrong" namings by the harness's old scoring are DVIDS 431732 named at 397 AND at 410 rpm (it holds
  both): `audio_validate.py` now gives the new entry its own name (`name_of`: " 410") and counts an MV-22 named at
  another of its settings apart (`other_setting`; uap, uncommitted). Audio golden cases on r3 (a scratch copy of the
  branch with r3's `audio.py`): 52 pass, 1 fails as it should (the MV-22 door gunner is named at two settings; the check
  expects one name). **Argyle on r3** (Cannon, `results_r2r3`, job 63775103, 95 % of 8 CPUs): no airframe named in the
  593 pieces, mains 467, as 50d5c53. **AeroSonicDB's 1,479 TRAINING clips on r3** (`round2/tools/aero_dev.py`; the test
  fold untouched): one background clip named a C-2A by a lone line (147.468 Hz) whose "second tone" is the 21st
  harmonic of the clip's own 26.317-Hz series -- **and 50d5c53 names it too**: the claim above that the training folds
  gave no false naming rested on five check clips. The lines' path has no "tone on another comb" test; `wpb` has it.
- 2026-11-26, `wpc` (report `round2/agents/wpc/REPORT.md`, section 0; rebased by the agent onto r3): **r4 = r3 + the guards'
  cures** (9e6f49d): a rotor's or proprotor's comb read member by member to x24 against the record's own spectrum
  (`_long_comb`, Fisher's method over the members' ranks, and over those off every 2nd, 3rd, 5th, and 7th): where it stands
  it does for the sum's z and for the fundamental's two tests, so a camera that never recorded x1, or a phone's 150-Hz
  cut, no longer hides a rotor; `denser` / `other_comb` spare the rotor's OWN shaft orders only (by frequency and
  strength); `read_low`; `shaft_of`. Against r3, run by run, nothing lost: diag 353 -> 364, heldout23 47 -> 52,
  heldout22 21 -> 27, real 24 dB encoded 343 -> 351 and through a phone 234 -> 294, every false-naming count r3's.
  MV-22 967062 (never named alone) is a montage of two rotor speeds and is now named at 333 rpm where the harness
  expects 397. **Its second commit (a fixed-wing comb of two members in place of SEARCH_MOST, 91b55ab; diag 378,
  heldout23 54) is NOT taken:** on Argyle it named piece 20250509T071500_p4 a T56 C-130 (68.75 and 137.5 Hz with a
  steady 559.6-Hz line through ten minutes at 3 am: a source at the site, the very case the agent said it did not guard).
- 2026-11-26, **AeroSonicDB's training clips found a false naming of r4's**: the background clip
  000000_2022-12-08_16-17-03 (10 s, no aircraft) named an Osprey at 397 rpm: a true rotor's comb on 19.77 Hz (21 of 22
  members to x24; a three-bladed light helicopter at 394 rpm has that blade-pass) and a peak of z 9.6 at the tone's place,
  where the same test passes at 5 of 42 places beside it. **The lead's rule (6c17527): on a record under SEARCH_SHORT = 20
  windows the search's tone must stand unrivalled among the places beside it** (`_tone_rivals`: ratios 2-8 % off, the
  comb's own shaft orders left out). Of the 31 held-out spans the search names by the windows' tone, the 6 on 18 windows
  or fewer have no rival; the 3 that have one run 51-134 windows (`round2/tools/tone_null*.py`).
- 2026-11-26, `wpb`'s second pass (report `round2/agents/wpb/REPORT2.md`; branch `t2r3`, d1129a5), merged: (1) the lines'
  second door: a tone in fewer windows than COMPANION_SHARE (0.15 at least, 5 windows) is heard where so many are less
  likely than 1e-7 at the record's own rate; (2) a tone held through one passage with the comb (`_tone_stretch`); (3) a
  fixed-wing comb and tone heard at different times are not one aircraft's (`_apart`, hypergeometric chance 0.05):
  refuses the synthetic MQ-9 decoy's namings through PR111's own 554-Hz line (the first test with power on an Ac14
  case; it has power only where the track's line comes and goes); (4) a lines' second tone that is a member of another
  comb of the record is that comb's (`_tone_on_other_comb`): removes the AeroSonicDB C-2A naming the code of record
  makes, at the price of 6 of 1,633 lines' namings in the synthetic study (four of them a track's own line read as the
  planted tone). NOT built or not shipped: a governed propeller's tone held in long blocks (nothing tells it from a
  track's own steady line: co-modulation, steadiness, and the tone's harmonics were measured and do not separate).
  On r3 alone the stack gave diag 361, heldout23 49, synthetic decoys 3 -> 1.
- 2026-11-26, **r6 = r4 + the short-record rule + `wpb`'s second pass** (proto 96614d1; 200 portable checks pass). Its
  studies, the validation set, AeroSonicDB's training clips, Argyle, and the audio golden cases are running.
  The PURSUE and AARO corpus on r3: PR117, PR118, and PR119 named a T56 C-130 as before, nothing else named.
- 2026-11-26, **r6 against the code of record** (`round2/rounds/r6/out`): diag 287 -> 372 of 700 (53 %); real, training at
  24 dB 281 -> 358 of 770 encoded and 124 -> 297 through a phone; synthetic plants 1,074 -> 1,146; heldout23 40 -> 54 of 72,
  heldout22 20 -> 28 of 38, **dev25 (validation) 25 -> 39 of 64**, none wrong anywhere; synthetic decoys 3 -> 1, real decoys
  12 -> 11, another airframe 0 / 1 (the same run), look-alike spans 0 of 30 and 0 of 41, Argyle none (`results_r2r6`),
  AeroSonicDB's training clips 1 -> 0 of 1,479. By family on dev25: T56 C-130 6 of 13, C-130J 5 of 8, H-60 17 of 21,
  CH-47 6 of 10, V-22 5 of 12.
- 2026-11-26, **to the branch as one change** (fb22c4f; b6f5a25, 72e7113): `audio.py` and `tests/test_audio.py` = round2/proto
  51f4da4 (r6 + the window's words: `plainly` leads with an airframe the search named and says which evidence named it;
  a rotor's hum is called a rotor's); the golden check of the MV-22 door gunner accepts the Osprey at two settings, and
  three golden checks are new (1009490 from 30 s and 749465 at the 410-rpm setting; 967062 by its long comb); method
  §11 "Round 2"; CHANGELOG; IDEAS Ac14 and Ac18-Ac22. **ALL SUITES PASS** on b6f5a25 (job 42474: 4,643 checks, audio
  203, golden 307); counts of record raised (72e7113).
- **FROZEN 2026-11-26 11:00: commit 72e7113**, snapshot `/scratch/mcdonald/audio-paper-2026-11-22/snap-72e7113` (read-only;
  `snap-72e7113.SHA256SUMS` beside it, 348 files; its `audio.py` is byte for byte round2/proto's 51f4da4). Final runs from
  it (uap `analysis/tools/audio_final_runs.sh`, which gained `diag`, `heldout23`, `dev25`, `aero_train`, and `heldout_r2`):
  first every development study (validate, enf, corpus, mains, conc, heldout_old, diag, heldout23, dev25, aero_train;
  Argyle on Cannon, `results_72e7113`), to be set against r6's numbers; **then the sealed set, once, by 72e7113 and by
  50d5c53**. `audio_heldout.py` records the search's evidence in each row; `audio_validate.py` knows the 410-rpm entry.
- **FINAL RESULTS on 72e7113 (2026-11-26; uap `analysis/corpus/audio_paper/round2_numbers.txt`, gathered by
  `analysis/tools/audio_round2_numbers.py` with the code of record beside the frozen code).** The frozen snapshot gives
  r6's counts in every study (checked line for line before the sealed set was opened).
  - **THE SEALED SET (`heldout_2026-11-25`), read once by each code** (uap `analysis/corpus/audio_heldout_r2_50d5c53`,
    `audio_heldout_r2_72e7113`): of 121 spans of the table's airframes the code of record names **44 right (36 %)**, the
    round's code **64 right (53 %)**, neither any wrong; paired, 20 spans gained and none lost (exact McNemar p = 2e-6).
    T56 C-130 12 -> 12 of 24, C-130J 12 -> 13 of 23, H-60 10 -> 12 of 21, CH-47 8 -> 11 of 20, V-22 2 -> 16 of 33; in flight
    only 43 -> 61 of 112; spans under 40 s 13 -> 26 of 57. Of the 90 spans of other aircraft (31 kinds) the code of
    record names one (an A-29's span, 969523 from 122 s, as a C-130J) and the round's code none. This set is harder than
    the 2026-11-23 one for both codes (34 spans under 18 s; 93 labels with an inferred part).
  - Development data: planted cabins at 24 dB, of the 692 runs the code of record names alone, 281 (41 %) -> 358 (52 %)
    encoded and 124 (18 %) -> 297 (43 %) through a phone (at 12 dB 110 -> 182 and 27 -> 141); the diagnostic 287 -> 372
    of 700, and **where the second tone itself stands 6 dB or more over the track's noise 196 -> 259 of 296 (66 % ->
    88 %)**: the 41 % was set by tones under the noise (246 of the 700 runs have the tone 10 dB or more under it);
    synthetic plants 1,074 -> 1,146 of 2,080; the 2026-11-23 set 40 -> 54 of 72 and the 2026-11-22 set 20 -> 28 of 38
    (one lost: MV-22 389015), the validation set 25 -> 39 of 64, none wrong.
  - False namings: synthetic decoys 3 -> 1 of 1,050; real decoys 12 -> 11 of 1,680; a cabin as another airframe 0 of
    3,048 encoded and 1 of 3,048 through a phone (the same run); look-alike spans named: 2026-11-23 none of 30 (the
    C-27J's two as a C-130J, as before), validation none of 41; AeroSonicDB's training clips 1 -> 0 of 1,479; Argyle
    none in 593 pieces (mains 467); the corpus as before (PR117-PR119 a T56 C-130, nothing else on PURSUE or AARO).
  - Unchanged, as they must be: clocks, edge, timing, joins (the planted studies' tables identical), ENF-WHU (98 of 130,
    0 of 50), the steadiness study, the corpus's summaries.
- Planned for the final test: the new sealed set is read once by the final code AND by the code of record (50d5c53),
  span for span, so the gain is a paired comparison on recordings neither code was set on.

## STATE 2026-11-24: THE COMPLETION ROUND IS DONE

Code of record **50d5c53** (r17; all suites pass, golden 304); the sealed held-out set and the benchmarks' test splits
were read once on 4a5422c (differs only in the background band edge's sentence). Results: "Completion round: log" below,
the PURSUE repo's `analysis/methods/audio_benchmark_protocols.md` ("Results of the final run") and
`analysis/corpus/audio_paper/numbers.txt`. Paper: `manuscript/audio` (Overleaf repo); draft 3, five pages, pushed
2026-11-25 (b69dce4; full draft 2 in its `archive/`). Ledger: uap `analysis/corpus/audio_ledger.md`. Uap commits aad1324a, d1cd49ff.
**Jacob's word:** push the Overleaf commits; merge/tag/release (merge the then-main in first, full suites, README
counts; fix `refine`'s docstring, below); Zenodo package + version DOI; co-authors, funding, thanks; send the dataset
requests (uap `analysis/methods/audio_benchmark_request_{carioca1,enf-whu,pave,gaudi-di}.md`) and ask IEEE DataPort for
the SP Cup 2016 ENF data. Next version: IDEAS Ac11-Ac17. The sealed set is spent: a new held-out set before any rule
change that affects naming.

**Pigeon Run (2026-11-24, after the round):** Alex Delacroix located the Pigeon Run ADS-B and AMOS data (PR NAS, recent;
CfA NAS SAT-06, older). The flyover checks were set on Argyle, so Pigeon Run is their first independent propeller test.
Protocol fixed before any data, on 50d5c53: uap `analysis/corpus/pigeon_run_audio/PROTOCOL.md`; reply draft asking
Richard Cloete for the data on Cannon in the same folder (Jacob sends). Its result would go into the paper's
"An outdoor microphone" section as a test, not development.

**Work for the next session (2026-11-24), in order; none of it is urgent:**
1. **Pigeon Run, when the data reach Cannon** (Richard Cloete; reply draft in uap
   `analysis/corpus/pigeon_run_audio/`, Jacob sends). Follow `PROTOCOL.md` there exactly, on the frozen
   `snap-50d5c53` (already on Cannon at `GalileoProject/jacob/argyle_audio_pilot/code/snap-50d5c53`), reusing the Argyle
   scripts in `argyle_audio_pilot/flyover/scripts/` (an ADS-B reader for the `GP_PR_ADSB-*.csv` columns first, checked
   on ADS-B alone). Read the sound only in the protocol's order; no rule changes before both tests are scored. Then
   the result into the paper ("An outdoor microphone", "Limits") and the numbers sheet. Position: never in git.
   Since 2026-11-24 the site team has given the tower's position and the site's weather (5-min WS-5000,
   2025-12-06 to 2026-07-21): both in that folder as git-ignored `PRIVATE_*` files. The position picks the passes and
   is itself tested (the solved offset in metres goes in the paper; the position never does). The follow-up reply asks
   Richard for the ADS-B first; the session then sends him the list of AMOS hours (`PROTOCOL.md`, "What to ask for").
   Cannon jobs: `-c 1` for serial code, more array tasks for speed, and `cpuuse JOBID` on each new kind of job
   (CLAUDE.md, 2026-11-24: FASRC flagged this round's `-c 2` audio arrays; the scripts are fixed).
2. **Three references to confirm** in `manuscript/audio/refs.bib`: RECORD 139's title (`REC139`; Zenodo answered 403
   from arthur), van Doorn et al.'s first names (`vanDoorn2024`), and the ATCO2 author list (`ZuluagaGomez2023`).
3. **When Jacob says release:** merge the then-main into audio-paper, full suites (`mcdonald-test --release`), README
   suite counts, CHANGELOG, IDEAS cells, `refine`'s docstring (FLIR has one supply); then the paper's Zenodo package
   (recompute every number from the archive before the DOI: memory "check calculations before a DOI").
4. **Next version only** (after the paper): IDEAS Ac11-Ac17. Any change that affects naming needs a new sealed
   held-out set first; the 2026-11-23 set is spent.

## START HERE: THE COMPLETION ROUND (Jacob, 2026-11-23, for a new session)

Jacob, after draft 1.4: "There is no rush on the release or paper. I'd like the paper to represent a completion of
mcdonald audio. We should have exhausted everything that can be learned from the PURSUE sensor video audio tracks, and
we should score as high on benchmark/comparison tests as feasible." So the paper waits for this round. Snapshot
63c185f and Overleaf draft 1.4 (c0c0da9) stay as the CHECKPOINT: every later number is compared with it.

**Rules for the round (set before any change):**
- *Seal a NEW held-out set first.* Source fresh on-board DVIDS clips of every table airframe and of look-alikes (other
  units, dates; an agent, as on 2026-11-22), write spans.tsv + SHA256SUMS into
  /models/data/mcdonald/aircraft_audio/heldout_<date>/, and do not read them until the final frozen code. The
  2026-11-22 held-out set is now partly spent (two rules were diagnosed on it); report it beside the new one.
- *Benchmarks: tune on their dev/train splits only; run each test split ONCE, on the final frozen code.* State in the
  paper which rules were set on what.
- *Every rule change is checked on everything:* the 35 tracks, the Argyle 593 pieces, the planted studies, ENF-WHU
  (lesson of 2026-11-22/23: each fix for one fault made a false naming elsewhere, caught only by rerunning all of it).
  Keep each round's results (as analysis/corpus/audio_validate_rounds/).
- Slurm on arthur at nice >= 5000 for sweeps; Cannon (harvard skill) as large as needed, `--approved` (see answers below). The Argyle site position and
  per-pass tables stay out of git (argyle_audio_pilot/flyover/.gitignore).

**WP1. Known faults, found on the planted/outdoor studies (fair to fix there):**
- CH-47 cabin 909460 through the phone chain named a T56 C-130 (16 of 280 runs): trace which lines served as the
  blade-pass and the 8.129x tone; suspect the phone's 150-Hz high-pass thinning the 11.25-Hz comb so `_denser_comb` /
  the series-in-a-denser-comb rule no longer fire. Also the other real-plant misnamings (951831 -> C-130J beside CH-47;
  846222 MV-22 -> CH-47; 826283 phone -> C-130 beside C-130J).
- Flyover: the checks keep turning aircraft (Argyle P151, P166, P226) and a held fit at r0 = 13 m (P198): add a
  straight-path test (residual structure, or the fit on each half) and reject fits at a bound; helicopters (rotor tone
  not fixed: 10 passes at r0 0.76, v 0.86); the "rest tone trades" warning marked 7 of 12 bad passes -- use it.
- Faint mains: 38 Argyle pieces with only x6 + x10 lines (two-line rule); the doubtful single-line 60.033 Hz reading.
- The CH-47 -> C-130J guard (SEARCH_FIRST) is to be revisited only against the NEW held-out set (see WP2).

**WP2. Decisions that need the new held-out set:** SEARCH_FIRST for fixed-wing propellers only (it cost an MV-22 cabin);
the search's tone window vs the comb's own F uncertainty, or F refined from the tone (cost a CH-47 and an MV-22);
more airframes with sourced speeds (MQ-9; P-3 with its 23.385x tone; C-130H with NP2000; UH-1Y; CH-53E; E-2D).

**WP3. Exhaust the PURSUE (and AARO) sound.** A per-track ledger (uap analysis/corpus/audio_ledger.md): every line,
family, edge, step, gap and impulse of every track with sound, each "explained by X" or "unexplained, tried A, B, C".
Leads already in the final corpus run (`audio_63c185f_summary.tsv`, the findings' "Unexplained" lists):
- *Lines that recur across unrelated tracks* -- the phone, the display, the playback chain, or the release's own
  encoder? 1520.3 Hz in PR117, PR118 and PR119 (and 1584.8 in PR119); 905-906 Hz in PR118 and AARO Flyby (a phone in a
  cockpit); 1170-1183 Hz in PR113, PR166 and Flyby; 218.7 Hz in PR113 and PR166 (and 472-474 Hz in both); 1594-1596 Hz
  in PR-017. Test each against the silent tracks' noise floor, the DVIDS controls and a phone filming a screen.
- *The 124 silent PURSUE tracks (and AARO's 26)*: exact zeros or not, encoder priming and padding, track length against
  the video's, any bitstream difference -- was the sound stripped by the release, or never recorded?
- *Sound against picture*: A/V offset; do PR113's 20-s joins (and D009's) line up with the picture's cadence breaks
  (mcdonald `integrity`); do PR117/PR118's cut edges match picture cuts.
- *Same platform?* PR106, PR107 and PR111's two supplies and 199.80-Hz families compared (one aircraft or several).
- *Clocks*: PR166's 19.608 and 256.409 Hz, FLIR's 42.667 Hz and 99.774 Hz, PR111's 243.78 Hz against known device
  clocks (displays, recorders, inverters); PR166's 123 other lines.
- *The rest*: PR072's 688/2064.6/201 Hz; PR44's 1105.6/2211.4 Hz; PR106's 93.09-Hz series and 1.17-Hz sidebands;
  PR107's wandering 99.89-Hz series and 301.88 Hz; PR113's 176.60 (held, not decided) and 472.09-Hz series; Puerto
  Rico's six series (a DHC-8 control); the Mercury tapes' 7.58-Hz family; D014's second hum family; D008's 58.07 Hz;
  D027's one-source step; PR-002's 59.72 Hz with odd harmonics.
- *Crew speech* (Gimbal, Go Fast, PR111, PR44; Whisper transcripts in uap data/text/): IN SCOPE (Jacob, 2026-11-23).
- Any new PURSUE tranche: rerun the corpus on the then-current code (release-watch tooling).

**WP4. Benchmarks with published numbers.** First an agent survey: public datasets for each reader, with the metric
and the best published score, license and access. Candidates to VERIFY (not assumed to exist or to fit): ENF-WHU
detection against Hua et al.'s own detectors (same protocol); ENF edit/splice detection sets (the Carioca databases of
Nicolalde Rodriguez, Esquef et al.); AeroSonicDB's aircraft-detection task and baselines (Downward & Nordby 2023);
double-compression and transcoding detection sets for AAC/MP3 (the codec-family and band-edge readers); rotorcraft and
propeller recordings with known rpm. Then tune on dev splits, score test splits once, and tabulate against the
published numbers. Our own studies (planted, held-out, Argyle false alarms and flyovers, AeroSonicDB flyovers) stay.

**WP5. Close:** one frozen snapshot, every study rerun (`audio_paper_numbers.py` lists them), full suites, paper v2
(benchmark table; the PURSUE ledger as a table or supplement), CHANGELOG/IDEAS/method §11, then Jacob's release steps.

**Jacob's answers (2026-11-23):**
- *Crew speech is IN SCOPE* (Gimbal, Go Fast, PR111, PR44, and any other track with speech): what it records about the
  platform, the crew's work, the recording chain and its timing, from the file alone. Whisper transcripts are in uap
  data/text/ (they are a start, not the reading).
- *Dataset authors: Jacob contacts them himself.* When a benchmark needs data or splits that are not public, draft the
  request (as a .md in the uap repo, beside the benchmark survey) and tell Jacob; do not write to anyone.
- *Compute: use whatever the round needs.* No CPU-hour cap for this work. On Cannon the harvard skill's `submit`
  refuses jobs over 100 CPU-hours; for this round's jobs rerun them with `--approved` (Jacob's standing yes, 2026-11-23).
  Still general partitions only (no blackhole/ITC partitions without his word), no GPUs unless needed and said; on
  arthur, sweeps at nice >= 5000.

## Completion round: log (from 2026-11-23 night)

**How the round works.** Code changes are prototyped OFF the branch, in `/hugespace/scratch/mcdonald/audio-paper/
completion/proto` (its own git, starting from 63c185f's `src`), until the new held-out set is sealed; then they come to
the branch as one reviewed change. Each development round is frozen (`completion/rounds/rN/snap`, `ROUND.txt`) before
any job reads it -- never run jobs on `proto/src` (a round was spoiled that way: tasks started after an edit read the new
code). Planted studies run on arthur (same ffmpeg 7.1.5 as the checkpoint) and, for speed, on Cannon
(`GalileoProject/jacob/audio_rounds`, a mirror of the 38 tracks, the cabin recordings and the harness; ffmpeg 9.0.2
there, so Cannon rounds are compared with Cannon's own run of 63c185f, "r0", never with arthur's numbers). The final
frozen validation runs on arthur. Argyle reruns on Cannon (`argyle_audio_pilot/code/snap-rN`, `results_rN`).

**Agents (2026-11-23/24):** new held-out set (sealed `heldout_2026-11-23`, open `dev_2026-11-23`; sourced without any
frequency analysis); benchmark survey (uap `analysis/methods/audio_benchmark_survey.md`, four request drafts for Jacob:
`audio_benchmark_request_{carioca1,enf-whu,pave,gaudi-di}.md`); benchmark harnesses (`audio_benchmark_protocols.md`,
`analysis/tools/audio_bench_*.py`; test splits NOT scored until the final code); silent tracks (`audio_silent_tracks.md`:
all 150 are byte-identical digital zero; the files cannot say removed or never recorded; records decide 20); crew
speech (`audio_crew_speech.md`); sound against picture (`audio_vs_picture.md`).

**THE NEW HELD-OUT SET IS SEALED (2026-11-24 ~01:00):** `/models/data/mcdonald/aircraft_audio/heldout_2026-11-23/`,
read-only, 102 spans from 78 DVIDS clips, `sha256sum SHA256SUMS` = 189dd446b4fceb9e987a6dd0765941f21a94a30426bf2150a7f1aaae9dee7d90
(240 files, 237 MB). Table airframes: T56/54H60 C-130 18 spans (16 clips), C-130J family 14 (14), H-60 12 (9), CH-47 12 (9),
V-22 16 (12; 2 airplane mode, 2 helicopter mode, 12 not seen), C-2A/E-2 NONE (none found). Look-alikes: C-27J 2, P-3 4,
C-130H NP2000 4, CH-53E 4, UH-1Y 4, UH-1N 1, MH-65 4, MQ-9 from the ground 4, jets 3 (C-17, KC-135, KC-46). Sourced by an
agent from page text and keyframes only, with loudness and a Whisper speech/music screen: NO frequency analysis; labels
needing care are in its README. Open development set beside it: `dev_2026-11-23/` (17 spans, 15 clips: C-130H NP2000,
P-3, CH-53E, UH-1Y, MH-65, MQ-9, CH-47). Sources for new speeds: `/hugespace/scratch/mcdonald/audio-paper/airframes3/
rpm_sources_more.txt` (C-27J: same Dowty R391 at 1,020.7 rpm as the C-130J, EASA TCDS P.087 -> 102.0 Hz). Prototype
changes (below) began while the sourcing ran, in scratch, never touching the set; nothing has read it. READ IT ONCE, on
the final frozen code. The 2026-11-22 set is reported beside it (partly spent: rules were diagnosed on it).

**Rounds (proto commits; each frozen):**
- r1 (c1f3a7e): (A) a lone line on a finer comb heard ABOVE it names nothing -- the CH-47-through-a-phone -> T56 trap:
  the phone's 150-Hz cut leaves the rotor's x6 (67.48 Hz) alone with x13-x16 over it, and a real ~549-Hz cabin line sits
  at 8.134 x 67.49; (B) the search's tone and fundamental must peak in their window, not lean in from a neighbour
  (AC-130J's 550.1 for a T56's 551.4; a CH-47's ~547-549 for a C-130J's 547.3); (C) a searched comb whose members belong
  to another comb at a rational ratio is that comb's (MV-22 16.62 -> "CH-47" 11.08); a searched fundamental on another
  comb is not heard (CH-47 x9 101.27 for a C-130J's 101.54). All four traced misnamings gone.
- r2 (ac668ab): mains -- the one-line rule takes a steady line only (Argyle's 60.033 came from a line wandering 3.4 Hz);
  two steady lines whose fundamentals agree to 0.003 Hz (or 3 sigma) make the mains (36 Argyle pieces with x6 + x10).
- r3 (213e6f1): a possible bus yields to a clock family holding its own lines and more: PR113's "399.587-Hz power" was
  the 2nd and 4th harmonics of a steady tone family on 998.97 Hz (x1-x4), 31 ppm under 1000/1.001 -- withdrawn.
- r4 (2201612): flyover checks in the tool (`fly_checks`, `measured`): range at a bound, turnover r0/v < 1 s, and other
  rest tones fitting as well. On Argyle (the DEV set for this rule) kept 52 -> 44: r0/ADS-B 0.95 (16-84 % 0.84-1.06), v
  0.99 (0.97-1.02); helicopters 5 kept, all within 10 %. Residual structure and split fits did NOT separate bad passes.
  Test set for it: RECORD 139 / AeroSonicDB (benchmark harnesses).
- r5 (9d4f26a): a clock or supply heard through the frame rate (`_framed`): FLIR1's 31 unexplained lines -> 2; 29 are
  k x 42.667 +- j x 29.968 Hz (chance 5e-8). FLIR1's "second supply" at 401.27 Hz = 2 x 170.667 + 2 x 29.968: WITHDRAWN
  (paper draft 1.4 lines 515-516, survey §2, census, method.md line 2181).
- r6 (54d61b3): the search's F from its harmonics' own peaks (the grid's best F can sit 0.3 % off: the two held-out
  namings lost on 5864c2a); framed families named by frequency.
- r3 on arthur cost ~6 % of the synthetic plants' namings (19 tracks: 503 -> 471; false 2 -> 2): weak search namings
  at 6-12 dB (some had been right only by leakage into a misplaced tone window) and C-130J/T56 singles vetoed by chance
  finer combs on line-rich tracks. r7 (c778f0d): the peak test only refuses a window edge with a higher bin just outside;
  the finer-comb guard against the record's own density (same places on spacings 2-8 % off); the search tries its 3 best
  fundamentals.

- r8-r9 (2026-11-24): a P-3 entry (23.38x) and a C-130H-with-NP2000 entry (engine tone predicted at 4.0645x, found at
  4.0640 on one of five development cabins); the steady-line requirement of the one-line mains rule REVERTED (it cost 9 of
  ENF-WHU's 98 mains). Cannon round r9 vs r0: synthetic namings up 13 %, but false ones 3 -> 32 and on real recordings
  2 -> 47 (phone 6 -> 39): C-130 cabins whose 8.13x the track masked were named P-3, and T56 plants completed the NP2000
  entry (its blade-pass is the 54H60's 2nd harmonic, its tone the same engine's). Both entries WITHDRAWN in r15.
- r10: the search refines F in the comb's own +-0.3 % windows, twice (a weak T56 comb had slid 0.2 % until its tone sat on
  a strong line 1.3 Hz off: 4 of 20 draws -> 0). r11: `mains_track` (the co-wandering pair of harmonics, else x2) -- on
  ENF-WHU (dev) MSE 33e-5 vs the authors' 54e-5 (STFT), 20e-5 (RFA), 13e-5 (fP-MLE); dating within 5 s 115 of 130 (46 of
  121 with the timing demodulator). r12: a second tone must beat the record's own peak rate beside it (binomial; noise put
  an 8-dB peak in the P-3 tone's +-2.4-Hz band in a fifth of windows). r13: the band edge of the background (median over
  1-s segments) said where it shows an earlier stage the loud passages do not (PR111: 11.22-kHz wall under its clipped
  speech, as PR106/PR107; D010). r14: SEARCH_FIRST for fixed-wing propellers only. r15: P-3 and NP2000 entries out; the
  T56 entry's `companion_alt` 23.38x names "a T56 airframe, a C-130 or a P-3".
- A blind periodic chunk-mark reader (the 19.9993-s marks the speech study found on PR36/PR44/PR113/PR-002) was tried and
  NOT shipped (chance periods on speech-filled tracks; the marks sit on quiet stereo channels the mono mix hides): IDEAS
  Ac11. Step times placed to the sample (PR113's joins are at 20.0005 s, not the tool's 19.989): IDEAS Ac12.
- Branch commits: add372f (r12), a8189b0 (r13 + golden checks for PR113's 998.97-Hz family, FLIR1's framed clock, PR111's
  background edge), 994c23f (r14), 810a83f (r15), 7ee752b (IDEAS). Branch audio.py == proto r15. Suites on add372f: all
  pass but one golden (PR113's possible bus, now withdrawn on purpose; check rewritten).
- Final runs: `analysis/tools/audio_final_runs.sh SNAP TAG [studies]` in the uap repo (validate, enf, enfbench, corpus,
  mains, conc, heldout_old; heldout_new and bench ONLY by name, once). Held-out harness takes HELDOUT_SET (the sealed set's
  keys: c130_54h60, c130j, h60, ch47, v22_*; look-alikes c27j/p3/c130h_np2000 scored as "named as its engine family").

- r16 (= branch 4a5422c): the T56 family tone withdrawn too (round r15: MQ-9-like decoys named C-130 via tracks' own
  lines near 1,590 Hz). Cannon r16 vs r0 (same ffmpeg): synthetic plants named by lines or search 1041 vs 893 (+17 %; CH-47
  at 12 dB 36 vs 4), by lines 727 vs 738; false 5 vs 3 (two are one decoy comb x 8.129 landing on PR111's own 553.4-Hz
  line); real recordings encoded 434 vs 363 found, false 1 vs 1; phone 186 vs 178, false 1 vs 5 (CH-47 -> T56 gone).
- **FROZEN 2026-11-24 ~03:00: commit 4a5422c**, snapshot `/scratch/mcdonald/audio-paper-2026-11-22/snap-4a5422c`
  (read-only; `snap-4a5422c.SHA256SUMS` beside it, 346 files). ALL SUITES PASS on it (golden 304, run
  20261124-022500-audio-paper-4a5422c). Final runs launched from it: validate, enf, enfbench, corpus, mains, conc,
  heldout_old on arthur; **the sealed held-out set (heldout_new) and the benchmarks' test splits, ONCE**; Argyle pieces
  (Cannon results_4a5422c) and flyover fits (fits_free_4a5422c.jsonl, fits_held_4a5422c.jsonl). Outputs:
  uap analysis/corpus/*_4a5422c and audio_bench_*; numbers: `AUDIO_TAG=4a5422c python3 analysis/tools/audio_paper_numbers.py`.

- **Results on 4a5422c (2026-11-24).** Sealed held-out set, read once: 72 table spans -> 40 right, 0 wrong, 32 none
  (T56 12/18, C-130J 9/14, H-60 9/12, CH-47 5/12, V-22 5/16, 0 of the 4 with the nacelles seen); 30 others -> none,
  except the C-27J's 2 spans named C-130J (its family). Old held-out: 18 of 36 (16 at 63c185f), 0 wrong. Planted:
  synthetic lines-or-search 1074 vs 935 at 63c185f, by lines 758 vs 772, false 3 vs 2 (all search: MQ-9 x2 on PR111, nofund
  on PR107); real encoded found 281 vs 243 (of 692, 24 dB), wrong 0 vs 2; phone wrong 1 vs 18 (951831 CH-47 +C-130J by
  search); real decoys 12/1680 (C-130J idling 10; MQ-9 ground 2, by the search, via PR111's 553.4 and PR-017's 569.3
  Hz = 8.129 x 68.08 / 70.0: IDEAS Ac14). ENF-WHU 98/130, 0/50 (as r12); mains track dating 115/130, MSE 32.5e-5. Argyle
  593: mains 467 (434), no false namings, clocks, bus, codec or hum; flyover checks keep 44 of 52 (fits identical to
  63c185f), range 0.95 (0.84-1.06), speed 0.99 (0.97-1.02). Benchmarks (test, once): RECORD 139 measured 0 of 231 (93
  fits all wrong, all refused); AeroSonicDB 0 of 99 aircraft / 317 background named; DREGON room 1 10 of 25, all within
  2 % (0.99 of the fastest rotor), room 2 0 of 19, motors 2 of 21 within 1 % of the name (ratio fixed per motor); Kabealo
  P 0.30 R 0.76 at 10 ms; ATCO2 val small.en 48.8 % normalized (19 OOM tasks rerun at 4 GB, job 27779). Details:
  uap analysis/methods/audio_benchmark_protocols.md, "Results of the final run".
- **r17 = 50d5c53 (2026-11-24, after the final runs): the background's band edge** is said apart only past a brick wall
  the loud passages run 1 kHz beyond (`_background_apart`). Found on the corpus: 4a5422c called Gimbal (14.07/13.80 kHz,
  both steep, either side of the 5 % threshold; one open path by its speech) and NASA D010 two stages. The field feeds
  only the finding's text and the rule is strictly stricter, so the sealed set and the benchmarks were NOT reread; the
  rest was rerun on snap-50d5c53 (validate, enf, corpus, mains, conc, heldout_old on arthur; Argyle on Cannon,
  results_50d5c53) to show it. ALL SUITES PASS on 50d5c53 (run 20261124-032742-audio-paper-50d5c53). Paper's code of record: 50d5c53.

- **For the release (not done, to keep the code of record exact):** `audio.py` `refine`'s docstring still says "FLIR's 399.10 and 401.27" (401.27 is the 42.667-Hz clock x frame rate; FLIR1 has one supply).

**Ledger (uap `analysis/corpus/audio_ledger.md`, `audio_ledger_lines.md`):** 175 unexplained lines on 33 tracks tested
against harmonics/fractions/mixing of the track's families, sidebands of any line by a low family, sums/differences,
codec frame rates, TV line rates and their aliases, round clocks, small combs; chance by moving each track's lines by a
random factor. Findings above, plus: PR106's supply is 399.58-399.61 from its own x5-x10 (not 399.75); PR106/PR111 share
9 lines (0.28 by chance), PR107/PR111 2 (0.02); lines recurring across unrelated tracks are at chance level; small
families (PR44 1105.6 x1/x2; D013 3.745 Hz x4-x6; Flyby 386.37 and 1170.82 families with +-35.69-Hz sidebands).

## Where draft 1.4 left things (2026-11-23 evening)

Done on 2026-11-23: main (0.5.10) merged in (63c185f; ALL SUITES PASS, golden 302); every number the paper quotes
rerun on the frozen snapshot `/scratch/mcdonald/audio-paper-2026-11-22/snap-63c185f` (uap `analysis/corpus/*_63c185f`,
gathered in `analysis/corpus/audio_paper/numbers.txt` by `analysis/tools/audio_paper_numbers.py`); the paper drafted in
full (Overleaf `manuscript/audio`, draft 1.4 = c0c0da9: 10 pages, 3 tables, 5 figures from
`analysis/tools/audio_paper_figs.py`, references checked against their sources in `refs_check.md`); the Argyle
flyover test against ADS-B (uap `argyle_audio_pilot/flyover/`; the site's position and per-pass tables kept local and
out of git); CHANGELOG, IDEAS and method §11 brought up to date. What is left:

1. **Jacob's items in the paper** (grep CHECK in main.tex): co-authors and the contact address; funding and thanks;
   the release version and its DOI; a Zenodo package of the paper's inputs and outputs (rule: recompute every number
   from the archive before the DOI -- numbers.txt is the list). TM55's issue date is still unconfirmed (refs_check.md).
2. **Jacob's read of the draft**, then the release: merge/tag/push are his word (CI on macOS/Windows first; version DOI
   into CITATION.cff).
3. **For the NEXT version, not this paper** (each to be checked on a NEW held-out set and all planted studies): the
   CH-47-through-a-phone -> T56 confusion (909460, 16/280 runs; mechanism untraced); SEARCH_FIRST for fixed-wing
   propellers only; the search's tone window vs the comb's F uncertainty (the two lost held-out namings); the flyover
   checks keep turning aircraft and a held r0 of 13 m (P198) -- a turn/heading check; helicopters' rotor tone in the
   flyover model.
4. Galileo: reply draft in uap `analysis/corpus/argyle_audio_pilot/galileo_reply_draft.md` (not sent; Jacob's).
   Pigeon Run (MA) is a second site: >1 yr of AMOS with ADS-B recorded alongside (storage unknown; OpenSky account).

Known limits to state, not fix: 400 vs 400/1.001 undecided (council ask: an on-screen GPS/IRIG clock, or the native
export frame rate); one-source timing steps on outdoor mains lines; planted cuts in phone recordings found 75/208 with
a +0.16 ms bias; 38 Argyle pieces with only x6 + x10 mains lines; no surveyed microphone position at Argyle (found from the passes instead, 2026-11-23); the
P-3's 23.385x tone and the C-130H-with-NP2000 not in the table.

## What the paper needs from the tool, in order

| # | item | port | status |
|---|---|---|---|
| 1 | **An electronic clock is not "something turning"**: a family locked to a round-number clock (PR166: 1000/51 and 10000/39 Hz), held to crystal steadiness at its high harmonics | new (PR166, 2026-11-20) | **built 2026-11-22** (method §11, "An electronic clock is not something turning") |
| 2 | **The band edge**: a brick wall below the final encode's means an earlier, narrower encode (PR106: 11.18 kHz under the release's ~15 kHz) | Ac4 | **built 2026-11-22** (method §11, "The band edge") |
| 3 | **A clock's phase as an edit detector**: steps that scale with frequency are timing (cuts, joins); a fold finds periodic joins (PR113: +0.12 ms every 20.00 s) | Ac3 | **built 2026-11-22** (method §11, "A clock's phase as an edit detector") |
| 4 | **Impulses**: clip-edge cuts, gunfire against a sourced rate table | Ac6 | **built 2026-11-22** (method §11, "Impulses"); rapid fire not counted |
| 5 | **One propeller speed or several** (synchrophasing) | Ac9 | not built (minor; the comb's `held` already says synchrophased-or-electronic) |
| 6 | **Harmonic-sum detection**: completeness at 9-12 dB | Ac7 | **built 2026-11-22** as `airframe_search` (method §11, "A targeted search") |
| 7 | **More airframes**, each with a sourced shaft speed and measured second tone (MQ-9, MV-22, CH-47, E-2/C-2, ...) | -- | **built 2026-11-22**: CH-47 and MV-22 (x2) in the table, three traps fixed (method §11, "Rotorcraft"); more held-out clips wanted |
| 8 | The window (`sound_qt`): the new readings in its plain sentences and figure | -- | done 2026-11-22: plainly() carries clocks, edge, joins, bursts; page note updated; figure marks clock lines |
| 9 | Validation for the paper: planted tones **through the file's own encode** (Ac5), planted cuts/joins (3), planted narrow encodes (2), planted clocks vs propellers (1); each with its false-alarm rate on the real tracks | Ac5 + new | **done 2026-11-22** on 1288187: uap `analysis/corpus/audio_validate/summary.txt` (earlier rounds kept as audio_validate_<commit>/) |
| 10 | The corpus again with the finished tool: PURSUE R01-R08 (the census stopped at R06), AARO, the controls | -- | **done 2026-11-22** on 1288187: uap analysis/corpus/audio_v2/, audio_aaro_v2/; census section "2026-11-22" |

Each item lands with portable checks in `tests/test_audio.py`, golden checks in `tests/test_golden.py`
(`test_audio_cases`) and a paragraph in `docs/method.md` §11. Suites through Slurm:
`sbatch tools/suites.sbatch golden` from the worktree.

## Log
- 2026-11-22: branch and worktree made from main 6aa845b (0.5.9). Steadiness survey of every family's members
  (`steady.py`) to set item 1's rule.
- 2026-11-22, item 1 built. Held is not yet electronic: PR118's synchrophased propellers are as narrow as a crystal
  over 30 s, so a family is electronic only with a mark (no_low, odd_only, long, round) or locked to a known clock.
  Steadiness at full resolution is the power concentration in one tone's width (`COMB_CONC` 0.45): electronic and
  supplies 0.50-0.96, propellers/rotors 0.12-0.37 (`/scratch/.../conc.py`) -- a figure for the paper. Side effects
  (numbers that moved): the frame comb is now followed in stages, so it keeps FLIR's 1198.71-Hz field line, and FLIR's
  bus is shown at full resolution (`BUS_SHOWN_K`) instead of through that line; PR166, PR111, PR106 and FLIR gain clock
  families. PR166's video is not in the reference-data folder (the golden resolves it through `MCDONALD_CATALOG`):
  copy it there with the README row before a release.
- 2026-11-22, item 2 built. Remembered FFmpeg AAC low-pass formula was WRONG for FFmpeg 7.1 (measured: 96 kb/s stereo
  15.8 kHz, not 15.0), and `-c copy` loses the encoder's handler tag, so only Elemental's "ETI ISO" handler gives an
  expectation. New reading: PR166's band ends in a 38-dB wall at 3.92 kHz (an 8-kHz stage: a phone or radio channel);
  not yet in analysis/cases/pr166/README.md.
- 2026-11-22, item 7 sourced by an agent (clips, sheets, measurements: `/hugespace/scratch/mcdonald/audio-paper/airframes/`,
  `measurements.json`, `spans*.tsv`). Ready: **CH-47** (3 blades a rotor, 225 rpm = 100 % N2, 11.25 Hz -- TM
  55-1520-240-T-1 para 2-1.1; measured 11.237-11.256 Hz in 9 spans from 5 units; second tone 690.4-691.5 Hz at
  61.430-61.451x, 9 of 9 spans; held out 971765, 152565) and **MV-22** (3 blades; 333 rpm airplane, 397 helicopter --
  AOPA/Schiff 2009; 412 in Karem's patent US 6,641,365; measured 16.594-16.615 Hz (332 rpm) and 19.800-19.830 Hz (396
  rpm), 20.43-20.49 at 409 rpm on takeoff/landing; second tone 55.49x at 332 and 396 rpm, not seen at 409). Needs
  more: C-2A (8-bladed NP2000, 1,106 rpm from GlobalSecurity, ASME 85-GT-176 unread; one clip; 3.749x, which equals
  the T56 core's 2.4015 turns x 12.49 / 8 -- the T56's 8.13x would then be an engine tone, not a propeller one).
  KC-130J inconclusive (edited clips), E-2D no onboard clip, MQ-9 rpm still unsourced. **Traps to fix:** the MV-22
  in airplane mode is never identified (its x3, 49.8 Hz, is taken for off-grid 50-Hz hum and the rest for its
  sidebands); the CH-47's 22.5-Hz series is read as 60-Hz mains with sidebands at +-7.5 and +-15 Hz; on spans of
  minutes the rotor drifts 0.22-0.24 % and the CH-47 tone's spread (0.27-0.32 %) breaks COMPANION_SPREAD (0.15 %).
- 2026-11-22, item 3 built. **Correction: PR113 loses 0.74 ms (not 0.12) at each 20-s join** -- the survey's fits sat
  inside the low-pass's smear and its 2-kHz line wrapped; checked with wide fits. The PURSUE repo's
  acoustics_methods_survey.md §2 and audio_census.md still say 0.12 ms: correct them with the corpus rerun. New: D009's
  mains step on a 19.98-s period (one source); AARO Puerto Rico +14.6 ms at 136.9 s (bus + frame witness) -- check
  by hand before the paper uses it. Design lessons: significance as a likelihood ratio (dt/sigma is fooled by wraps);
  witnesses judged on the wrapped jump; suppression radius 2(W+G).
- 2026-11-22, item 7 built. 19 clips + airframes_spans.tsv + airframes_measurements.json copied into
  /models/data/mcdonald/aircraft_audio/ (README row, SHA256SUMS updated). A real false identification found and fixed:
  CH-47 892553's 102.14-Hz comb (from x2) + a 5.39x tone read as a C-130J -> a match now needs the fundamental heard.
  Held-out test is thin (CH-47 1 of 4; MV-22 none): another sourcing pass for independent clips before the paper.
- 2026-11-22, validation harness (uap analysis/tools/audio_validate.py): 38 tracks x 4 studies (airframes 9 kinds x 5
  levels x 2 draws x resampled/encoded; clocks; edge; timing), array job 18363 on snapshot 8429378. First table: airframes
  67-88 % at +18 dB encoded, no airframe read as another; but sideband decoys read as T56 on PR072/D013/PR106 and a
  C-130J plant on D026 completed a T56 off Apollo 14's 67.7-Hz sideband -- both from this branch's new guards (fixed:
  sideband guard counts only other comb members; denser-comb guard needs half its places under f0 filled); propellers
  called electronic 1 in ~32 (no_low where the 4-s lines heard x1/x2; long fooled by an even-only comb) -- fixed.
  Rerun of the failing tracks: job 18423 into /scratch/.../val_fix. The edge study's "unknown" readings are the
  harness's FFmpeg emulation (bit rate follows content, so Elemental's 96-kb/s match fails); its summary reads against
  the 15-kHz wall it set. Corpus rerun with the new tool: jobs 18364/18365 -> analysis/corpus/audio_v2/, audio_aaro_v2/.
  Impulses (item 4) built; targeted search (item 6) built, trial job 18369.
- 2026-11-22, commit 89f09e5: targeted search (capped harmonic sum; denser-comb and other-comb rules, each set after a
  false naming on the rotorcraft clips; finds the CH-47 held-out spans and four MV-22 gunnery clips, nothing on PURSUE/
  AARO), impulses (cut edges from the level's rise -- the survey's onset reading was the padding's artifact; bursts vs
  GUNS), timing threshold vs the record's own null (STEP_NULL), the sideband/denser-comb/clock-mark fixes. Snapshot
  /scratch/mcdonald/audio-paper-2026-11-22/snap-89f09e5 (arthur only): validation array 18927 -> uap
  analysis/corpus/audio_validate/ (the 8429378 run kept as audio_validate_8429378/), corpus 18928/18929 -> audio_v2/,
  audio_aaro_v2/, concentration study 18968 -> analysis/corpus/audio_concentration.json, suites 18948.
  PR166 case README corrected: its sound passed an 8-kHz stage (41-dB fall at 3.9-4.0 kHz), not "no earlier encode".
  AARO Puerto Rico's +14.6 ms step is unconfirmed by wide fits (method text says so). PR166/168/169 are now in the
  reference-data folder (the `tune` session, 2026-11-22).
- 2026-11-22, FINAL ROUND on commit 1288187 (snapshot /scratch/mcdonald/audio-paper-2026-11-22/snap-1288187):
  * airframes, encoded, by lines: +18 dB T56 67 %, C-130J 90 %, H-60 86 %, CH-47 80 %, MV-22 84/80 %; +24 dB 76-93 %;
    +12 dB 0-31 %; lines or search at 6/9/12 dB: 7-21 % / 14-34 % / 33-56 % (T56 15/17/32 %). False namings in 2,100
    decoy runs (MQ-9-like, sidebands, comb without fundamental): lines 1 (PR072's own 554-Hz tone, known), with search 2;
    no planted airframe ever read as another.
  * clocks (encoded, 70 runs each): electronic called -- long comb 34/58 at 18/24 dB, no-low comb 65/66; wandering
    propeller 0 and 0; synchrophased propeller 1 and 1 (held 42/63: "steady, not decided").
  * edge: release-only on a 15-kHz track 10/10 final; an earlier AAC-64 / MP3-64 / 22.05-kHz stage on such a track read
    earlier 10/10, 9/10, 8/10; on content-limited tracks 4-7 of 21 (the rest have no sound above the earlier edge); one
    false "earlier" in 21 content-limited release-only arms.
  * timing (8 tracks with two carriers): 0.74-ms joins 7/19 found where 2x the floor (PR113 6/6 at 0.67-0.75 ms; PR111
    1/3; FLIR, Puerto Rico 0), dt error -0.04 to +0.01 ms; 2-ms joins 13/19 (two aliased on FLIR); 0.1 ms none;
    stray steps 0-2 per size over 38 joins. The tool's formal floor is optimistic on FLIR and Puerto Rico: the paper
    must quote measured sensitivity per track.
  * steadiness (analysis/corpus/audio_concentration.json): mechanical 0.13-0.28 (n 7), electronic 0.54-0.96 (n 7).
  * suites on 1288187: job 19252.
  Next (for the draft): figures from these files; another sourcing pass for held-out MV-22/CH-47 clips; the census and
  survey corrections are written (uap, uncommitted: Jacob to say).
- 2026-11-22, for the merge: branch `tune` (51b3528, worktree /hugespace/models/mcdonald-tune, another session) also
  touches tests/test_golden.py (test_exercises' docstring only; ours is test_audio_cases), docs/method.md (its sections
  110-112 at the end; ours is §11 in place), CHANGELOG.md (`## Unreleased` above 0.5.9; this branch has no CHANGELOG
  entry yet) and IDEAS.md (TU1-TU6; this branch has not touched IDEAS). Its src/mcdonald/pursue_videos.csv lists PR166,
  PR168, PR169, which this branch's goldens otherwise reach through MCDONALD_CATALOG. Before release, this branch still
  needs: a CHANGELOG entry, the IDEAS status cells of Ac3-Ac9, and README-technical's suite counts.
- 2026-11-22, merge note for src/mcdonald/sound_qt.py: `tune` turns the sound page to "paper" (ReadingView(paper=True),
  the head band paper.PAPER[0], muted paragraphs color paper.FAINT, the picture centred). This branch changed the TEXT of
  the page's closing muted paragraph ("The whole video's sound is read ... cuts and joins."). The two meet on that
  paragraph: keep tune's colour (paper.FAINT) and this branch's words. Any new colour on that page: paper.PAPER/FAINT/INK.
- 2026-11-22 evening, the IMPROVED planted studies (uap audio_validate.py `real`, `joins`; snapshot 394daad; Jacob:
  "the signal plant tests could be improved"): real DVIDS cabin recordings injected into all 38 tracks (level set on the
  blade-pass line over the track's local noise; encode and phone arms; 2 draws), random cuts/inserts/crossfades/mutes,
  Wilson intervals. RESULTS -- much weaker than the synthetic tones, and the paper must lead with these:
  * real recordings named (encoded, lines / lines or search): 12 dB 3 % / 14 %, 18 dB 15 % / 26 %, 24 dB 28 % / 39 %;
    the phone chain about halves it; held-out CH-47 (971765, 152565) lines 0-6 %, with search 11-34 %. Synthetic tones
    had given 67-90 % at 18 dB: an upper bound only. By recording at 24 dB: AC-130J 826283 81 %, H-60 71 %, CH-47
    909460 54 % ... MV-22 846222 10 %, 967062 0 (not named alone either). No track is easy (PR39 0/26 to PR072 17/26).
  * false namings: real decoys 12/1680; the C-130J idling on the ground named as a C-130J in flight 3x; and a SYSTEMATIC
    one: CH-47 cabins (951831, 971765; also 892553) carry a 102.1-Hz comb with a tone at 5.39x -- the C-130J's
    signature -- so injected CH-47s were named C-130J 4x at 24 dB. The second-tone rule has a real counterexample:
    find what on the CH-47 turns at 6,126 rpm, and decide a rule (e.g. a C-130J reading beside a CH-47 one is "either").
  * joins on real tracks: cuts 3x the floor and over found 11/20, dt -0.01 to +0.06 ms; crossfades found 20/34 but most
    aliased (10 ms > the period); MUTES CALLED A STEP 4/38 (11 %) -- a weakness to fix (the clear flag across a mute);
    1 stray step in 24 draws.
  * merge of main (tune) into audio-paper: 44d7c0c, ALL SUITES PASS (golden 300, gui 873, audio 92).
  * Galileo Project: the three Nevada Roulette arrays are LWIR cameras only (FACTS.md), their MP4s carry no sound.
  * In progress: two sourcing agents (held-out cabin clips -> scratch airframes2/; native-frame-rate 400-Hz bus
    recordings -> scratch bus400/); ENF-WHU (ghua-ac/ENF-WHU-Dataset, MIT, 2.8 GB) cloning to scratch enf_whu/.
- 2026-11-22, item "400/1.001" (an agent; /hugespace/scratch/mcdonald/audio-paper/bus400/, 21 tracks, summary.tsv):
  UNDECIDED. No public recording with an aircraft's 400-Hz bus and a checkable chain; nothing native 30/25/60 fps shows
  400.00. Found: (1) AARO's FLIR official copy and the 2007 leak give the same bus, 399.0951 Hz, to 0.1 ppm, though the
  official copy was relabelled 29.97 -> 30 by repeated frames: the release chain leaves the sound's speed alone (a 30/1
  label says nothing of the source). (2) F/A-18 supplies are not held to 400.000: FLIR's two at -2262 and +3175 ppm,
  against a crystal-referenced VSCF spec of 0.05 % (US 4,618,920; SAE 892228 on the F/A-18's 30/40-kVA VSCF) -- so
  399.60 by chance is ~1 % (PR106/107/111 probably one jet, one coincidence). (3) The field rate cannot decide (bus/field
  ratio 20/3 either way); PR111's 199.80 family is half the bus (-2.7 ppm), no second clock. Decisive: an on-screen
  GPS/IRIG clock ticking >= 60 s (to ~70 ppm), or AARO/NORTHCOM giving the native export's frame rate -- a council ask.
  MIL-STD-704F copy at bus400/refs/dl704/atec704f.pdf (Table I: 393-407 Hz steady, 4 Hz/min modulation).
  Recorders: TEAC V-80AB-F tape -> MDR-80 (MPEG-2) on C/D and E/F; Mercury HD ordered 2022.
- 2026-11-22 night, HELD-OUT cabin clips (an agent; scratch airframes2/, kept in /models/data/mcdonald/aircraft_audio/
  heldout_2026-11-22/ with spans.tsv, measurements.json, rpm_sources_notes.txt): 38 held-out on-board spans of the
  table's airframes -> 19 right, 0 wrong, 19 none (CH-47 7/10, MV-22 5/11, C-130J 3/6, MC-130H 1/3, H-60 3/6); 15 spans
  of airframes not in the table -> nothing. Misses: fundamental not heard (4), tone z < 6 (2), sparse comb (2).
  Built from it (5864c2a): the C-2A entry (NP2000, 1,106 rpm, 3.749x; goldens 778962 lines, 1016683 search); P-3 out of
  the T56 entry (its cabins carry 23.385x, not 8.13x); the search grid 0.05 % steps (it never tried 11.25 Hz).
  The second tone follows the ENGINE: C-130 8.129 x 4 / 13.54 = C-2A 3.749 x 8 / 12.50 = 2.4015 x the engine shaft.
  Not ready: UH-1Y (rpm "about 300" only), CH-53E (tail 2.20-2.24x scatter), C-130H with NP2000 (rpm unsourced), AH-64
  (no on-board sound).
- 2026-11-22 night, ENF-WHU (Hua et al. 2021, MIT; scratch /hugespace/scratch/mcdonald/enf_whu/, uap
  analysis/tools/audio_enf_whu.py -> analysis/corpus/audio_enf_whu/; baseline on 394daad kept as
  audio_enf_whu_baseline_394daad/): mains found H1 55/130 -> 63/130 with the new `mains_search` (fb098fc); H0 0/50
  both; wandering hum claimed in 7/50 H0 (false hum readings -- look at it); error median +1 mHz where found right;
  recordings 016-024 carry a 60.29-60.31-Hz device hum on the 50-Hz grid (read off-grid, as FLIR's 60.32). Dating by
  the hum against the day's true frequency: 45-46/120 within 5 s (shorter records better). Planted cuts in
  mains-only recordings: 75/208 found, dt biased +0.16 ms (unexplained); 33 steps in the 130 uncut recordings (false,
  or the phones' own dropped samples -- cannot tell). Threshold ROC for mains_search: job 19880 -> enf_whu/roc.json.
- 2026-11-22 late, weak-mains search final (bff966f): grid +-0.2 % (1 % was worse: PR107 false at z 6.5, ENF-WHU
  accuracy 58 % vs 81 % within 10 mHz), peak outside the range searched -> rejected (PR-002's 59.72 Hz had been read off
  the edge), lines other families explain left out. Threshold kept at z >= 6, present >= 3: ENF-WHU mains 61/130, H0
  0/50, no new call on the 36 tracks. Curve in uap analysis/corpus/audio_mains_threshold/summary.txt (z >= 3: +52, 81 %
  within 10 mHz, H0 1/50, PR107 called). Lost by the narrow range: D026's 60.149 Hz (a transport, like its sisters'
  60.13-60.17 that the lines find). PR-002 (AARO, Africa 2024): a steady 59.72-Hz line with odd harmonics x3, 5, 7 in
  the mean spectrum (16, 8, 9 dB) -- a local ~60-Hz supply or a square-wave clock; the census still says "two
  unexplained tones". uap commit 1d30112 (ENF-WHU, threshold, real/joins plant results).
- 2026-11-22/23 night, Jacob: "fix the mute false steps and the CH-47 C-130J confusion -- go ahead with the Galileo Argyle
  pilot -- let's try to do better than 61/130 for ENF-WHU". Done (commits 7788771 .. bf14774; method §11 bullet list
  "Later the same night"):
  - mutes: gap-aware demodulation + gaps said; planted mutes called a step 1/41 (was 4/38). uap audio_validate_v3/.
  - CH-47 -> C-130J: SEARCH_FIRST; 0/1120 (was 12/1120).
  - ENF-WHU: 61 -> 98/130, H0 0/50 (mains_high, line+comb, coherence, line-read frequency); uap audio_enf_whu/ (rounds in
    audio_enf_whu_rounds/), rule study in audio_mains_threshold/rules/. Known: 38 Argyle pieces with only x6 + x10 lines
    (two-line rule not added); a coherence-found mains not refit from its lines; x13 lines near 780 Hz unclaimed.
  - Argyle pilot (agent; scratch audio-paper/argyle/, uap argyle_audio_pilot/): no mic position recorded anywhere -> no
    flyover test (ask Galileo: mic + ADS-B antenna position/height); 66 % of AMOS hours silent at the floor (4,544 live,
    1,331 with ADS-B); files 3600.000 s with ~0.14 s between them; digital soft mutes in the chain (exact zeros).
    Final run (b764dbd): no airframe/clock/bus/codec/hum readings in 593 live pieces; mains 431 (73 %) all on grid.
    Total 7.8 CPU-h on Cannon `test`.
  - Remaining for the paper: one-source timing steps on outdoor mains lines (46 in 593 pieces) are said as "one source
    cannot tell" -- report them; the validation's airframes/real/joins/timing ran on 424ace5 (only mains code changed since).
- 2026-11-23, Jacob: "We can keep the audio branch for a later release with the audio paper." Not in 0.5.10. Before its
  release: merge the then-main (0.5.10 = main 30d27b6 + tune 91cde5d; tune touches report.py, report_qt, run.py,
  case_cli.py, several.py -- no overlap with this branch), full suites on the tip, CHANGELOG, README counts, IDEAS cells.
- 2026-11-23 (session after 0.5.10; Jacob: "Finish mcdonald audio and its Acta Acustica paper"):
  * main 9271e75 merged into audio-paper: 63c185f, clean. Full suites on 63c185f: ALL SUITES PASS (golden 302, audio 95; `mcdonald-test --on arthur --golden`,
    run 20261123-162847-audio-paper-63c185f (job 22724).
  * FROZEN SNAPSHOT for every number in the paper: /scratch/mcdonald/audio-paper-2026-11-22/snap-63c185f (arthur).
    Reruns (uap repo, outputs kept apart from the earlier rounds): validation airframes/clocks/edge/timing job 22725 and
    real/joins 22726 -> analysis/corpus/audio_validate_63c185f/; ENF-WHU 22727 -> audio_enf_whu_63c185f/; the tracks'
    mains 22728 -> audio_track_mains_63c185f/; corpus 22729/22730 -> audio_63c185f/, audio_aaro_63c185f/ (+ _summary.tsv);
    steadiness 22731 -> audio_concentration_63c185f.json. The harness scripts gained output overrides (AUDIO_ENF_OUT,
    AUDIO_CONC_OUT, a third argument to audio_track_mains.py).
  * The planted studies use 35 tracks, not 38: PR119 (2.8 s), PR168 and PR169 (digital silence) are skipped by the
    harness. The earlier text's "38 sound tracks" was wrong.
  * Galileo answered (Slack, 2026-11-23): microphone 3.35 m above the ground at Argyle and Pigeon Run, ADS-B antenna
    top ~0.5 m below it on the same tower (drawing GP-ARG-A013 in uap manuscript/audio/). No latitude/longitude: the
    flyover test now locates the tower from the passes themselves (an agent; uap argyle_audio_pilot/flyover/). Pigeon Run
    (MA): over a year of AMOS data, maybe not on AWS, not calibrated to pascals, higher gain; ADS-B there unknown.
    Still unanswered: why 66 % of Argyle hours sit at the floor; the exact-zero mutes.
  * Release prep done on the branch: CHANGELOG "Unreleased" entry, IDEAS Ac3-Ac7 shipped, Ac9 dropped. README-technical
    has no suite-count table to update; method §11's "Tested" counts are old (54/25) -- update from the suite logs.
  * Paper: draft 1 in uap manuscript/audio/main.tex (all sections, three tables, five figures from
    analysis/tools/audio_paper_figs.py -> analysis/corpus/audio_paper/). Numbers marked CHECK await the reruns.
  * HELD-OUT ON THE FINAL CODE (uap analysis/tools/audio_heldout.py -> analysis/corpus/audio_heldout_63c185f/): 38 spans
    of table airframes -> **16 right, 0 wrong, 22 none** (CH-47 6/11, MV-22 3/12, C-130J 3/6, T56 MC-130H 1/3, H-60 3/6);
    13 spans of airframes not in the table -> none. The 19/0/19 was measured on the live worktree BEFORE 5864c2a. Lost:
    MV-22 673626 80+150 (search z 29.3, tone z 7.1) to SEARCH_FIRST (7788771, the CH-47 -> C-130J fix: this MV-22's
    fundamental is weaker than its x2); CH-47 787980 57+36 and MV-22 389015 90+20 already on 5864c2a: the 0.05 % grid
    puts F 0.3 % off on a comb heard from x2, and the tone (61.44 x F) is then looked for ~1.8 Hz away, past
    COMPANION_TOL. Diagnostic: /scratch/mcdonald/audio-paper-2026-11-22/diag/. NOT fixed, on purpose: tuning on these
    spans would spend the held-out set. Ideas for a later version, tested on a NEW held-out set: SEARCH_FIRST for
    fixed-wing propellers only (its own reason is a propeller cabin's loud blade-pass; the false naming was a C-130J);
    the tone's window widened by ratio x the comb's own F uncertainty, or F refined from the tone.
  * FINAL VALIDATION on 63c185f (uap analysis/corpus/audio_validate_63c185f/summary.txt; every number the paper quotes is
    gathered by uap analysis/tools/audio_paper_numbers.py -> analysis/corpus/audio_paper/numbers.txt). Synthetic: as on
    1288187 (lines 67-90 % at 18 dB, 76-93 % at 24; decoys 1 by lines + 1 by search of 1050). Clocks: long comb 36/59 of
    70 at 18/24 dB, no-low 65/66; propellers called a clock 0 (wandering), 1 and 1 (synchrophased). Real recordings
    (training, over named-alone runs): encoded lines 3/15/28 %, with search 10/22/35 % at 12/18/24 dB; phone 15/16 % at
    24. Joins: cuts >= 3x floor 11/20 (dt -0.01..+0.06 ms); mutes called a step 0/38; 1 stray in 24 draws.
  * **NOT "no planted airframe named as another" for real recordings**: encoded 2/3048 (951831 CH-47 -> C-130J beside
    CH-47 on D012; 846222 MV-22 -> CH-47 on PR-002) + 1 MV-22 at its other rotor speed; PHONE 18/3048, 16 of them CH-47
    909460 through the phone chain named a T56 C-130 (on PR36, D008/9/12, PR113, D028/29, PR166, AARO PR, Satellite,
    FLIR, Go Fast, Gimbal). Mechanism NOT traced -- the next version's first task (suspect: the phone's 150-Hz high-pass
    thins the CH-47 comb's low members, so the denser-comb guard no longer sees 11.25 Hz; check which line served as the
    8.129x tone). PR117-PR119 are not this: 4 and 7 lines in all, no 11.25-Hz multiples, no 691-Hz tone, series 0.4 %
    above a governed CH-47's x6. Real decoys: 11/1680, all the C-130J idling on the ground named a C-130J in flight.
  * Argyle rerun on 63c185f (the agent; uap argyle_audio_pilot/results_63c185f/): no airframe/clock/bus/codec/hum; mains
    434/593 (73 %), 59.9595-60.0330 (one doubtful single-line reading at 60.033); one-source steps 46 in 33 pieces.
  * Paper: Overleaf 34c96ef (draft 1.2), every number from the final runs except the flyover test (pending, agent).
    References checked against their sources (refs_check.md in the Overleaf folder).
