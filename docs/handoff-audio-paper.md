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

## What the paper needs from the tool, in order

| # | item | port | status |
|---|---|---|---|
| 1 | **An electronic clock is not "something turning"**: a family locked to a round-number clock (PR166: 1000/51 and 10000/39 Hz), held to crystal steadiness at its high harmonics | new (PR166, 2026-11-20) | **built 2026-11-22** (method §11, "An electronic clock is not something turning") |
| 2 | **The band edge**: a brick wall below the final encode's means an earlier, narrower encode (PR106: 11.18 kHz under the release's ~15 kHz) | Ac4 | **built 2026-11-22** (method §11, "The band edge") |
| 3 | **A clock's phase as an edit detector**: steps that scale with frequency are timing (cuts, joins); a fold finds periodic joins (PR113: +0.12 ms every 20.00 s) | Ac3 | to do |
| 4 | **Impulses**: clip-edge cuts, gunfire against a sourced rate table | Ac6 | to do |
| 5 | **One propeller speed or several** (synchrophasing) | Ac9 | to do |
| 6 | **Harmonic-sum detection**: completeness at 9-12 dB | Ac7 | to do |
| 7 | **More airframes**, each with a sourced shaft speed and measured second tone (MQ-9, MV-22, CH-47, E-2/C-2, ...) | -- | sourcing (an agent, 2026-11-22) |
| 8 | The window (`sound_qt`): the new readings in its plain sentences and figure | -- | to do |
| 9 | Validation for the paper: planted tones **through the file's own encode** (Ac5), planted cuts/joins (3), planted narrow encodes (2), planted clocks vs propellers (1); each with its false-alarm rate on the real tracks | Ac5 + new | to do |
| 10 | The corpus again with the finished tool: PURSUE R01-R08 (the census stopped at R06), AARO, the controls | -- | to do |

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
