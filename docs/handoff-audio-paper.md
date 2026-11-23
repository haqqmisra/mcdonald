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

## START HERE (next session, from 2026-11-23)

0.5.10 is released (main 9271e75, tag v0.5.10, version DOI 10.5281/zenodo.24471817). Jacob, 2026-11-23: finishing
`mcdonald audio` and its paper is the next priority; this branch is released later, with the paper.

1. **Bring the branch up to the release.** Merge `main` (9271e75) into `audio-paper` (ab2a557). Expect a clean merge:
   0.5.10's tune work touched report.py, report_qt, run.py, case_cli.py, several.py and clear; this branch touches
   audio.py, sound_qt.py (closing paragraph), tests/test_audio.py, tests/test_golden.py (test_audio_cases only), and
   docs. Then run the FULL suites on the tip through Slurm (`~/.claude/skills/harvard/scripts/mcdonald-test --on
   arthur --golden`, or the slurm skill). Note: sound_qt's `ReportView(paper=True)` / `paper.FAINT` came from tune earlier.
2. **Freeze the numbers.** The final code is bf14774 (logic) + docs. The paper's numbers must come from ONE frozen
   snapshot after the merge. Rerun, on that snapshot, everything the paper quotes: the planted-signal study
   (`analysis/tools/audio_validate.sbatch airframes clocks edge timing real joins` -> new `audio_validate_<commit>/`),
   ENF-WHU (`audio_enf_whu.sbatch`), the tracks' mains (`audio_track_mains.py`), the corpus (`audio_corpus.py
   --tag=`), and optionally the Argyle 593 pieces on Cannon (scripts in `analysis/corpus/argyle_audio_pilot/scripts/`,
   ~1.5 CPU-h on `test`). Sweeps at nice >= 5000. Paths in the uap repo.
3. **Draft the paper** in `manuscript/audio/` (Overleaf git repo: pull, edit, commit, push; never force). The outline
   is in main.tex (comments); refs.bib entries marked CHECK must be checked against their sources. House rules: neutral,
   not debunking; serial comma; American spelling; plain words, every symbol defined; figures at printed width.
   The validation leads with REAL-recording plants (lines 15/28 % at 18/24 dB; with search 26/39 %), not the
   synthetic upper bound; held-out cabins 19 right / 0 wrong / 19 none of 38; ENF-WHU mains 98/130, none of 50 false
   (rules set on ENF-WHU + the 36 tracks -- say so); Argyle outdoor microphone; known limits listed below.
4. **Before the release:** CHANGELOG entry, README-technical suite counts, IDEAS Ac3-Ac9 status cells, then Jacob's
   word on merge/tag/push (CI on macOS/Windows first; version DOI into CITATION.cff).

Known limits to state, not fix: 400 vs 400/1.001 undecided (council ask: an on-screen GPS/IRIG clock, or the native
export frame rate); one-source timing steps on outdoor mains lines; planted cuts in phone recordings found 75/208 with
a +0.16 ms bias; 38 Argyle pieces with only x6 + x10 mains lines; no microphone position at Argyle (ask Galileo); the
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
