"""What a video's sound track records: is there sound, which steady tones are in it, and what each one says.

An accident investigator reads a cockpit recording's spectrum for the engines, propellers and rotors that were
turning (the NTSB's "Sound Spectrum Study"); forensic audio reads the mains hum as a clock (electric network
frequency). A UAP video that carries sound can be read the same way, and the pixels cannot give what it gives:

- **the codec's own frames.** An AAC encoder works in frames of 1,024 samples, so near-silence carries faint lines
  at multiples of 46.875 Hz (48 kHz) or 43.07 Hz (44.1 kHz), an MP3 encoder at multiples of 1/1,152 of its rate.
  They are named first, because they look like machinery and are not (PURSUE's PR39: five AAC lines at 48 kHz). A
  family from a rate the file is not at is an earlier encode.
- **a supply, as a clock.** The mains (50 or 60 Hz) and an aircraft's 400-Hz bus hold their frequency, so a
  harmonic series on one gives the speed the file plays at against real time: a retimed clip moves its hum. The
  aircraft bus may stray 393-407 Hz in steady state (MIL-STD-704, from memory), the mains about 0.2 % at most
  (taken wide). PR106 and PR107 carry the bus at 399.7 Hz; PR113 the 60-Hz mains and its NTSC tape's 29.97-Hz
  frame buzz.
- **a propeller or rotor, as the platform.** A propeller with B blades turning at R rpm sounds at its blade-pass
  B R / 60 and its harmonics. Both C-130 propellers turn at about 1,020 rpm in flight, so a T56 C-130 (four blades)
  hums at 68 Hz and a C-130J (six) at 102 -- a fifth apart. PR117-PR119, phone captures of an AC-130's sensor
  display over the Gulf of Oman in 2021, hum at 67.75 Hz with its harmonics: a four-bladed gunship in flight,
  not the AC-130J of AARO's description (the aviation methods survey, with controls from DVIDS cabin audio). Each
  airframe also carries a second steady tone at a fixed ratio to its blade-pass in flight (8.13x on the T56, 5.39x
  on the C-130J), and that is the check: PR117-PR119's is at 8.129x.
- **where each folds through the frame rate.** The airframe shakes a phone at its blade-pass, a lamp flickers at
  twice the mains: folded through the video's frame rate (`flicker.alias`) each lands somewhere in the band a
  beat is looked for in -- PR117's 67.75 Hz at 30 frames a second at 7.75 Hz, where birds beat. These are the
  clip's own look-alikes, heard rather than assumed (`lookalike_entries`, for `flicker.lookalikes`).

How. The first audio stream is decoded to mono at `FS` (ffmpeg), at most `MAX_S` of it. Each `WIN_S` window
(`HOP_S` apart) is a Hann periodogram; a bin's *excess* is its level in dB over the running median of the
`MEDIAN_HZ` either side, so a tone stands out of whatever noise is under it. A **line** is a peak at least
`EXCESS_DB` over that median, in `BAND`, found in at least `STEADY_SHARE` of the windows at the same frequency
(within `SAME_HZ`), its frequency refined between bins. The lines are then explained, in order, by
the codec's frame families, the video's frame rate, an aircraft bus, the mains, and any other harmonic series
(`families`). A steady series is read against the known airframes of `PROPELLERS` (`propeller`), with the
airframe's second tone looked for in every window where it should be (`companion`); a lone line near an airframe's
blade-pass is read as it only with that second tone, and is otherwise "near", no reading.

What it cannot do, and the traps:
- **The blade count is not in the series.** Four blades at R and six at 2R/3 make the same lines. The reading
  rests on the shaft speed being known -- in flight, a governed propeller's -- and `propeller` gives every
  (blades, rpm) pair the series allows beside any airframe it matches.
- **The ground is different.** On the ground a propeller turns slower: C-130Js loading and taxiing hummed at
  65.75-75 Hz on the DVIDS controls, near a T56's 68 in flight. A match says "in flight"; a phase of flight from
  elsewhere (the report, the pictures) has to say the aircraft was airborne.
- **Silence is an answer.** Most PURSUE sensor videos carry a sound track that is digital silence; that is NO
  POWER, not "nothing heard".
- **A phone's own processing** (gain control, noise suppression) changes levels, not frequencies; an absent line
  is weak evidence.
- The resolution is 1/`WIN_S`; a record shorter than two windows is read as three half-length windows, at a
  coarser resolution, and says so.
"""
import json
import subprocess
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import ndimage

from .clip import frame_rate
from .report import Found

FS = 16000            # Hz: the analysis rate; every line looked for is under BAND's top
WIN_S = 4.0           # s: one window (0.25-Hz bins)
HOP_S = 2.0           # s: windows start this far apart
MIN_S = 1.0           # s: shorter than this is not read
MAX_S = 900.0         # s: at most this much of a long recording is read (from --from)
SILENT_DBFS = -90.0   # a track whose loudest sample is under this is digital silence
BAND = (12.0, 4000.0)  # Hz: lines are looked for here (from 12 Hz: an H-60's main rotor beats at 17.2)
MEDIAN_HZ = 25.0      # Hz either side: the running median a bin's excess is measured over
EXCESS_DB = 12.0      # dB over that median: a peak
SAME_HZ = 0.6         # Hz: peaks of different windows this close are one line
STEADY_SHARE = 0.5    # a line is in at least this share of the windows
STEADY_SD = 0.002     # its frequency's spread across windows is at most this share of it (or 0.15 Hz) to be steady
CODEC_TOL = 0.3       # Hz: a codec's frame products are exact
CODEC_FRAMES = (("AAC", 1024), ("MP3", 1152))
CODEC_RATES = (48000, 44100, 32000, 24000, 22050, 16000)
CODEC_COMB_HZ = 0.003  # Hz: a comb whose fundamental lies this close to a codec's frame rate (rate / frame) is that
                       # encoder's frames, not a machine's, and names nothing (`_on_codec_frames`). Round 5 (agent rotors):
                       # an AAC encoder at 48 kHz frames at 46.875 Hz, inside the CH-53E's tail-rotor window; a CH-47 cabin
                       # planted at 12 dB in PR39's 5.8-s track (DOD_111689057, the `real` study) was named a CH-53E on a
                       # searched comb fitted at 46.875 Hz with a chance 6.6-z peak at 21.0 Hz. Of the 857 CH-53E namings
                       # of the development mixes (all on CH-53E spans; its tail rotor really turns there: 614 within
                       # 0.3 Hz), 2 lie within 0.003 Hz of 46.875 and 32 within 0.02
CODEC_COMB_SIGMAS = 2.0  # ... and, where the record's own lines read that codec's frame family (`families`' codec), within
                       # this many of the comb's own fitted uncertainty (`_search_f0`'s sd): on a record of a few windows
                       # the fit places a comb only so closely, and the frame family's comb is read off its rate by that
                       # much. Integration round r9b (the full development mixes): on PR39's 5.8-s track
                       # DOD_111689057 (3 windows, the codec's family read) a V-22 and a C-130J cabin were named CH-53E on
                       # combs fitted at 46.878 and 46.879 Hz (sd 0.0061, 0.0066), and an MQ-9 decoy (`airframes`) from a
                       # candidate at 46.875
CODEC_K = 64          # up to this multiple of a frame rate
CODEC_CHANCE = 0.01   # a family not at the file's own rate must be this unlikely from the lines' density (over all tried)
CODEC_MIN = 3         # members a codec family needs, CODEC_LOW_N of them at k <= CODEC_LOW (chance coincidences on a
CODEC_LOW, CODEC_LOW_N = 8, 2   # record with many lines -- PR113's 79 -- otherwise make families of two)
FRAME_TOL = 0.1       # Hz: a line at k x the video's frame rate (the family needs k = 1: 2x and 6x 29.97 are where
                      # 60-Hz hum sits, as on the Gemini 7 audio)
FRAME_K = 140         # the frame rate's comb is claimed to here (4.2 kHz at 29.97): an NTSC chain's sync buzz runs high
                      # (AARO's 2004 FLIR video: 59.94-Hz harmonics to the 39th, 2.34 kHz)
FRAME_REL = 5e-5      # past k = 8, a comb harmonic sits within this share of k x the fitted frame rate (or FRAME_TOL / 2)
FIELD = 60 / 1.001    # Hz: NTSC's field rate, 59.94 -- 0.06 Hz from 60-Hz mains, so one line in a 4-s window (bins 0.25 Hz)
CROSS_A, CROSS_B = 8, 2   # an earlier encode's frame products mixed with this one's: a fr1 +- b fr2, a <= CROSS_A,
                          # b <= CROSS_B, needing its own b fr2 heard and CODEC_MIN lines in all (PR36: 187.5 - 86.13 = 101.37)
SIDEBAND_TOL = 0.15   # Hz: two lines symmetric about a supply's harmonic within this are its sidebands ...
SIDEBAND_HZ = (0.5, 20.0)  # ... at this offset: the hum modulated (Apollo 14's tapes: 60.15 +- 7.5 Hz)
HUM_DB = 15.0         # a line within 1 % of 50 or 60 Hz this strong that wanders is mains hum through a transport
HUM_SD = 0.02         # ... wandering by at most this share of it (a tape's wow and flutter; a 49.97-Hz line wandering
                      # +-2.6 Hz beside a Galileo microphone is no hum)
SHIFTED = 0.06        # a steady series within this share of 50 or 60 Hz (but outside 1 %) may be mains retimed
SERIES_TOL = 0.003    # a series member sits within this share of k F (and at least 0.25 Hz)
SERIES_K = 16
SERIES_MIN = 3        # members to call a series, among its first SERIES_LOW harmonics, one at k <= 2
SERIES_LOW = 6
SERIES_LO = 8.0       # Hz: a series' fundamental may lie this low, under the band, heard by its multiples (a CH-47's
                      # blade-pass is 11.25 Hz; looked for from 15 Hz, its comb was read as 22.5 Hz, its odd members left over)
DENSE_TOL = (0.06, 1e-3)   # Hz, share: a line on a denser comb sits this close to j g
DENSE_MORE = 4        # a supply or sidebands whose lines lie on a denser comb with this many more members than they
                      # explain, two of them under the supply's fundamental, are that comb's (a rotor's), not a supply's
SUPPLY_TOL = 0.0005   # a supply's harmonic sits within this share of k f0 (and at least SUPPLY_FLOOR); a supply is exact,
SUPPLY_FLOOR = 0.1    # Hz; and wider let chance lines in among many (FLIR's 103: 60.25 x 8 beside 60.32 x 3, 5, 9)
SUPPLY_SD = 0.0015    # ... and holds its frequency across windows to this share of it (or 0.06 Hz): a supply is steady
                      # (PR113's mains: 0.01 % at 1,140 Hz); PR107's wandering lines near 100, 200, 300 Hz are not mains
MAINS = ((50.0, 40), (60.0, 40))            # nominal, highest harmonic looked for
SUPPLY_LOW, SUPPLY_LOW_N_K = 3, 10            # a supply needs a member at k <= 3 and two at k <= 10
MAINS_STRAY = 0.002   # a grid strays at most about this share of its nominal frequency (taken wide)
FIELD_RATE_IF = 0.012  # Hz: "mains" this close to 59.94 may be an NTSC chain's field rate instead (no video to say which)
GRID_REL = 0.0008     # a grid holds its nominal to well within this (US interconnections count excursions over 36-90 mHz
                      # as events); mains further off is a local supply -- a generator, an inverter, a ship's service
                      # power (60 Hz +-3 %) -- or a retimed copy (FLIR's odd-harmonic 60.32 Hz)
BUS = (400.0, 10)
BUS_RANGE = (393.0, 407.0)                  # MIL-STD-704 normal steady state (from memory)
PULLDOWN = 400 / 1.001  # Hz: a 400-Hz supply heard 0.1 % slow, as an NTSC pull-down (30 -> 29.97) slows a sound track
PULLDOWN_PPM = 50.0     # a bus this close to PULLDOWN is either a supply running there or 400.000 pulled down: either way
                        # said (PR106, PR107, PR111 and PR113 sit within 30 ppm of it)
REFINE_S = 30.0       # s: a piece read at once, for the clocks' fine frequencies (0.033-Hz resolution; longer, a supply's
                      # own wander smears it: Puerto Rico's bus drifts 398.415 -> 398.380 Hz in 2 minutes)
REFINE_PIECES = 3     # pieces, spread over the record; a supply counts where it is found in most of them
REFINE_DB = 10.0      # dB over the zoomed band's median: a line in the full-record spectrum
REFINE_TOP = 4        # peaks kept a harmonic in the zoomed band
REFINE_SAME = 0.02    # Hz: per-harmonic estimates (hz / k) this close to a group's median are one supply (or 1/T on a short
                      # record); two supplies 0.2 Hz apart -- PR107's 399.60 and 399.82 -- are one line in a 4-s window
REFINE_MIN_K = 3      # harmonics a supply found in the full record needs
BUS_SHOWN_K = 6       # ... and a bus only possible in 4-s windows (its lines shared with the frame comb) is shown by this
                      # many off that comb in the whole record
MATCH = 0.015         # a series within this share of an airframe's blade-pass in flight matches it (an entry may carry
                      # a narrower window of its own, `match`: `_match`)
COMPANION_TOL = 0.0015  # an airframe's second tone sits within this share of its ratio x the blade-pass heard ...
                        # (measured: within 0.05 %; a wider search lets noise peaks in on short records)
COMPANION_DB = 8.0     # ... as a peak this far over the local median (it is looked for where it should be, so lower
COMPANION_SHARE = 0.3  # than a line's EXCESS_DB) in at least this share of the windows,
COMPANION_P = 0.01     # the chance of so many windows with a peak in the tone's band, at the record's own rate beside it
COMPANION_RARE_SHARE, COMPANION_RARE_P, COMPANION_RARE_N = 0.15, 1e-7, 5   # ... or in fewer windows (this share and this
                       # many at least) where that chance is this small. The chance governs, the share does not bind. Mapped
                       # 2026-11-25 on 3,663 cached planted mixes and the 203 development spans read alone, over chances 1e-3
                       # to 1e-10 and shares 0.10-0.25: at 1e-7 two held-out spans are heard that the share refused (T56
                       # 326533 from 330 s: 42 of 149 windows, chance 4.5e-16; C-130J 581701: 21 of 104, 6.3e-8) and no
                       # decoy; the nearest tone that is not the airframe's stands at 7.7e-6 (the C-130J idling on the
                       # ground, 16 of 59 windows, which the share's rule names in other draws), the next at 2.1e-4 (a
                       # CH-47 cabin's 146- and 549-Hz lines as a C-2A's), and on look-alike cabins at 0.085. From 1e-5 up
                       # the idling C-130J is named once more; at 1e-4 a third span is heard (C-130J 853390, 8.3e-5)
COMPANION_STRETCH, COMPANION_STRETCH_P = 6, 1e-4   # ... or through one passage: a contiguous stretch of this many windows
                       # or more, half of them holding the tone, whose chance at the record's own rate, times the stretches
                       # tried, is at most this (see `_tone_stretch`). Mapped 2026-11-25 on the same mixes and spans, on
                       # the lines' combs: at 1e-4 two held-out spans the share refused (C-130J 853390, 8 of 8 windows in a
                       # row, 2.2e-7; 581701, 7 of 7, 2.7e-6) and 13 planted cabins more at 24 and 18 dB, no decoy; the
                       # nearest tone that is not the airframe's at 4.8e-3 (a track's own 554-Hz line under a planted
                       # MQ-9-like series), then 1.9e-2. At 1e-2 that decoy is named. Through the search's combs the same
                       # reading named a P-3's shaft orders an MV-22 (held-out 465041, 14 of 28 windows): not built there
COMPANION_STRETCH_COMB = 0.5   # ... with the comb heard in at least this share of the stretch's windows
COMPANION_SPREAD, COMPANION_SPREAD_HZ = 0.0015, 0.3  # its frequency spread across them at most 0.15 % (or 0.3 Hz):
                      # real second tones spread 0.02-0.11 %, noise in a +-0.4 % band about 0.23 % (1.3 Hz at 550)
SINGLE_MATCH = 0.0075  # a lone line (no harmonics) within this share of an airframe's blade-pass, AND its second tone
                       # heard, is read as that airframe; without the tone it is only near (PR113's 68.92, PR39's 101.37)
FLIGHT_MARGIN = 0.002        # a comb names a propeller airframe only where its fundamental lies within this share of the
                             # entry's blade-pass range measured in flight (`measured_flight_hz`), on every path that names
                             # (`_in_flight`). MATCH is where a comb is LOOKED for, 3 % wide (a lone line's window 1.5 %),
                             # and the aircraft fly in far less: a C-130J's blade-pass is 102.04-102.07 Hz on 16 clips.
                             # Round 4 (2026-11-27), measured on every development recording (the training clips and the
                             # sets of 2026-11-22/23): (1) each span's blade-pass read window by window, as its second
                             # tone's own place over the ratio (the entries' ranges; their notes say on how many clips);
                             # (2) in the mixing study on those sets (1,197 pairs, -36 to +24 dB and alone; 5,945 right and
                             # family namings by the adopted code) the fundamental each path reads against the same
                             # stretch's own, read alone: within 0.15 % for every one of 2,003 namings of the C-130, the
                             # C-130J, and the C-2A (a lines' series, a lone line, the search), spread 0.01 %, at every
                             # level -- 0.2 % is that and a third; (3) each clip's namings against the range of the OTHER
                             # clips' medians (leave one clip out): none of 2,532 lies more than 0.2 % outside (one more
                             # than 0.15 %). Refused there: a C-130J named in a CH-47's cabin (a comb on 101.52 Hz, the
                             # rotor's 9th harmonic) and on the double-encoded tracks' own line at 101.37 Hz (PR36 and PR39:
                             # 187.5 - 86.13 Hz, inside a lone line's window) with a cabin's line near 546 Hz -- a T56
                             # C-130's cabin mixed into PR39, and ten of the old planted study's eleven real decoys named
                             # (a C-130J idling on the ground, planted in PR36) -- each 0.3-0.45 % beyond the margin; and a
                             # C-130 named on a CH-47's sixth rotor harmonic (a lone line at 67.502 Hz) by 0.02 %, which is
                             # luck: 6 x 11.233-11.293 Hz is 67.40-67.76 Hz, and the T56's range starts at 67.65
FLIGHT_MARGIN_ROTOR = 0.003  # ... and a rotor's or proprotor's within this. A rotor wanders 0.2-0.5 % within a record (a
                             # CH-47's blade-pass 11.19-11.35 Hz through one span, DVIDS 376270), so a record's one
                             # fundamental is less well defined and the paths read it less closely: 1 to 99 % of 2,809
                             # right namings (H-60, CH-47, the Osprey at 333 and 397 rpm) lie -0.27 to +0.27 % from the
                             # stretch's own (spread 0.06 %; the search on a CH-47, the worst, -0.37 to +0.28; its series
                             # -0.10 to +0.19; a tone in step -0.10 to +0.18), 98.9 % within 0.3 %, the farthest 0.46 %,
                             # and no worse in a mix at -36 to -18 dB (spread 0.08 %) than alone (0.06 %). Leave one clip
                             # out: 9 of 3,314 namings lie more than 0.3 % outside (CH-47 1 of 1,317, the Ospreys 0 of 953,
                             # H-60 8 of 1,044: four of them one helicopter on the ground, DVIDS 955590 from 45 s, whose
                             # rotor turns 17.09-17.19 Hz there), 2 more than 0.35 %. Refused: a CH-47 named in an H-60's
                             # cabin (11.37 Hz, 0.36 % beyond the margin), in an HC-130's (11.19 Hz, 0.08 % beyond), an
                             # Osprey at 397 rpm in a UH-1Y's (19.70 Hz, 0.21 % beyond). NOT refused: a CH-47 named in a
                             # P-3's cabin (11.32 Hz: a sixth of its 67.9-Hz blade-pass, inside the margin).
                             # The ranges are where the recorded aircraft were flown, not bounds on the aircraft: a
                             # C-130H crew's limits sheet allows a T56 98-102 % of its speed in flight, the UH-60A/L's
                             # operating limits its rotor 95-101 % with power on, a CH-47F's study cards 97-101 % (the
                             # CH-47D's manual forbids flight at or under 98 % only with one instrument out); the clips'
                             # medians lie within 0.6 % of 100 %. A rotor trimmed to 98 % is not named. Nor do they part
                             # aircraft whose speeds overlap at a ratio: a T56's blade-pass over six (11.28-11.41 Hz) and a
                             # CH-47's (11.233-11.293), a UH-1Y's rotor (19.66-19.89 Hz on 12 spans) and an Osprey's
BLADES = (2, 3, 4, 5, 6, 8)
# An electronic clock: a family of lines held as a crystal holds them. A governed propeller, a rotor, a fan or a pump
# holds its speed to a few hundredths of a per cent, and its harmonics wander with it; a digital circuit's period holds
# to a few parts in a million. Measured 2026-11-22 on every sound track with sound (PURSUE, AARO, the DVIDS controls),
# lines over 500 Hz, their spread across 4-s windows: the video's frame comb 39 ppm median (90th percentile 86), the
# 400-Hz and mains supplies 67 (139), the unexplained combs of PR106, PR111 and PR166 5-21; the harmonics of propellers
# and rotors 349-16,000 (PR117-PR119, the T56, C-130J and H-60 cabins). PR166's "harmonic series on 19.61 Hz" was
# 1000/51 Hz exactly, with 41 harmonics to 3 kHz (the PURSUE analysis, analysis/cases/pr166).
CRYSTAL_HZ = 500.0    # Hz: from here up a line's spread across 4-s windows says what holds it (below, the windows' own
                      # error, 0.01-0.03 Hz, is most of it)
CRYSTAL_PPM = 100.0   # a line over CRYSTAL_HZ whose frequency spreads at most this (parts in a million) is held as a
                      # crystal holds it
CLOCK_REL, CLOCK_HZ = 3e-5, 0.03   # a clock family's member sits within this share of k F (or this many Hz)
CLOCK_MIN, CLOCK_MIN_HELD = 3, 2   # members, and of them held as a crystal holds them over CRYSTAL_HZ
CLOCK_RANGE = (10.0, 2000.0)       # Hz: a clock family's fundamental
CLOCK_P = 1e-3        # the chance of so many lines falling on one family by accident, counted over every family tried
CLOCK_BASES = (10000.0, 32768.0)   # round clocks a fundamental is named against, as C / n: every 1000/n and 100/n is a
                                   # 10000/n, every 1024/n or 512/n a 32768/n (2^15 Hz, a watch crystal); each also / 1.001
COMB_DB = 10.0        # at full resolution, a comb's member is a peak this far over its surroundings ...
COMB_WIDTH = 2.0      # ... at most this many times as wide as a steady tone's (-3 dB, the window's 1.44 bins)
COMB_CONC = 0.45      # ... and its members over CRYSTAL_HZ hold, at the median, at least this share of the power near
                      # them (COMB_NEAR) in their main lobe: a tone that wanders spreads its power, even where it breaks
                      # into narrow sidebands (a slow 0.06 % wander does), so its width alone does not tell. Measured
                      # 2026-11-22 (one 30-s piece): electronic combs and supplies 0.50-0.96 (the frame combs of PR113 and
                      # FLIR 0.50 and 0.60, PR166's two 0.61 and 0.88, PR111's 0.96, the 400-Hz buses 0.72-0.84);
                      # propellers and rotors 0.12-0.37 (PR117 0.37, PR118 0.28, the DVIDS T56, C-130J and H-60 cabins
                      # 0.12-0.29)
COMB_NEAR = 0.0007    # the near band: this share of the member's frequency either side (at least 6 bins)
COMB_HELD = 3         # members over CRYSTAL_HZ a family needs for its steadiness to be judged at full resolution
COMB_TOP = 3900.0     # Hz: the comb is followed to here (FS / 2 less the anti-alias filter's band)
# Held steady is not yet electronic: PR118's synchrophased T56 propellers hold their 20th-24th harmonics one steady tone
# wide over 30 s, 16 ppm from k F. A family is read as an electronic clock only with a mark a turning machine does not
# make (`clock_signs`): its lowest harmonics missing while higher ones stand (PR166's 10000/39 Hz, from x5), odd
# harmonics only (a square wave: PR111's 243.78 Hz), a long comb held to its high orders (LONG_K, LONG_N: PR166's 1000/51
# Hz, 30 members to x105), a fit to a round clock that accident seldom gives, or a small fraction of a clock already found.
LONG_K, LONG_N = 40, 20   # a comb held to its LONG_K-th harmonic and beyond, with LONG_N members or more
NOMINAL_PPM = 100.0   # a crystal runs within about this of its nominal frequency, so a round clock is matched this loosely
ROUND_CHANCE = 0.01   # ... and counts as a mark only where a match that close comes by accident this seldom

# Known airframes: what their propellers sound like. Each entry carries its sources; add one only with them.
PROPELLERS = [
    # The P-3 has the same T56 and four-bladed 54H60s near 68 Hz; its cabins carry no 8.13x tone but one at 23.38x
    # (23.374-23.387 on three: CBP 403628, Navy 160670, 77795), which C-130 cabins carry faintly too (AC-130H/U, MC-130H:
    # 3-4 dB in the mean, in 14-30 % of the windows). Neither naming held up in the planted studies: a P-3 entry of its
    # own (named where the 8.13x was not heard) named C-130 cabins whose 8.13x a track masked (round r9), and the 23.38x
    # as the T56 family's second tone named MQ-9-like decoys on tracks with their own steady line near 1,590 Hz (r15).
    # So a P-3 is not named. And its tone is not at a ratio at all (round 2, 2026-11-25; 7 spans of 5 P-3 clips): on
    # DVIDS 465041 it holds 1,583.2-1,583.6 Hz through three spans while the blade-pass moves from 68.03 to 67.74 Hz
    # (0.43 %), so "the ratio" reads 23.27, 23.28, 23.38; across the five clips it stands at 1,583-1,599 Hz (apparent
    # ratio 23.27-23.43). A fixed tone near 1,590 Hz, which is what a track's own line mimics; the 8.13x tone is on none
    # of the seven (z 1-4.5). A C-130H re-fitted with
    # eight-bladed NP2000s keeps the 1,020 rpm (136 Hz) and, the second tone following the engine, the T56's 552.8 Hz at
    # 4.0645x -- predicted, then found at 4.0640 on one of five cabins (DVIDS 808050), and since on 3 of 9 spans of 7
    # clips (808050 and 1029111, a cargo bay, strongly: 4.0642 and 4.0674; 893627 weakly; the other six are flight decks
    # but one; blade-pass 135.8-136.1 Hz). Not an entry: its blade-pass is the
    # 54H60's second harmonic and its tone the same engine's, so a T56 C-130 completes it (round r9). The C-27J has the
    # C-130J's AE2100 and Dowty R391 at 1,020.7 rpm (EASA TCDS P.087), the same 102-Hz blade-pass, and carries the
    # C-130J's tone exactly: 5.3905 and 5.3907 x on the two spans of the one on-board clip found (RAAF, DVIDS 873979;
    # blade-pass 102.05-102.06 Hz), with its second harmonic at 10.78 x. By its sound a C-27J is named a C-130J.
    # The second tone of both C-130 entries (and of the C-2A's and the NP2000 C-130H's: 550-553 Hz whatever the blades)
    # is a sound of the cargo compartment: over its surroundings it stands 12.9-23.9 dB in five T56 cabins, gun decks,
    # and cargo bays and 3.8-6.8 dB on five T56 flight decks in flight (four not named), 19.9-22.7 dB in three C-130J
    # cargo bays and 3.8-8.0 dB on six C-130J flight decks (three not named): held-out sets of 2026-11-22/23.
    dict(name="C-130 with T56 engines and four-bladed 54H60 propellers (C-130B/E/H, AC-130H/U/W, MC/HC/EC-130)",
         plain=("a C-130 with four-bladed propellers", "T56 engines: the older C-130s, and the AC-130H, U and W gunships"),
         blades=4, rpm=1020.0,
         measured_flight_hz=(67.65, 68.45), measured_ground_hz=(66.25, 70.75),
         companion=dict(ratio=8.129, what="a steady tone at 8.13 x the blade-pass (553 Hz at 68 Hz)",
                        measured="8.127-8.130 in flight on DVIDS 387408/387446 (41 windows each)",
                        # `within`: how closely the tone's own peak keeps the ratio, for a comb of two members
                        # (`_few_members`). The lines' reading on 12 spans alone (round 3): 8.1265-8.1321, 0.03 % under
                        # to 0.04 % over
                        within=0.0006),
         sources="AOPA, 'Lockheed Martin C-130H Hercules' (2017): 1,021 rpm; T56 13,820 rpm through 13.54:1. "
                 "Measured on DVIDS 387408/387446 (AFSOC AC-130H/U, 2011): 68.00-68.25 Hz in flight; 66.25-66.75 "
                 "taxiing, 70.25-70.75 at engine start. On 18 held-out spans in flight (16 clips, 2012-2021: AC-130U/W, "
                 "MC-130H, HC-130N/P, C-130H) 67.65-68.45 Hz, the tone at 8.129 x wherever it stood (14 of them)"),
    dict(name="C-130J with AE2100 engines and six-bladed Dowty R391 propellers (C-130J, AC-130J, MC/HC/KC-130J)",
         plain=("a C-130J with six-bladed propellers", "the newer C-130s, and the AC-130J gunship"),
         blades=6, rpm=1020.0,
         # (in flight, round 4: the tone's own place over 5.390, the median of each span's windows with the tone, on 17
         # spans of 16 clips -- the two of the C-27J among them -- 102.044-102.072 Hz, 0.03 % wide: 1,020.4-1,020.7 rpm, the
         # one setting its electronic control holds; single windows 101.92-102.15, 2.5 to 97.5 %. Was (102.0, 102.0))
         measured_flight_hz=(102.04, 102.08), measured_ground_hz=(65.75, 75.0),
         companion=dict(ratio=5.390, what="a steady tone at 5.39 x the blade-pass (550 Hz at 102 Hz)",
                        measured="5.390 in flight on six DVIDS C-130J/AC-130J clips; on the ground it scatters (7.4-8.2); "
                                 "a C-27J carries it too (5.3905, 5.3907 on DVIDS 873979)",
                        # (`within`, as the T56 entry's: 5.3891-5.3910 on 17 spans alone, within 0.02 %)
                        within=0.0006),
         sources="EASA TCDS P.087 (R391: maximum continuous 1,020.7 rpm); Lockheed Martin Service News v26n3 (one "
                 "1,020-rpm setting in flight but flight idle). Measured on DVIDS 826283 (AC-130J live fire) and "
                 "1012667 (C-130J cockpit): 102.0 Hz in flight; 65.75-75 Hz loading and taxiing, 102 on the "
                 "takeoff roll"),
    dict(name="H-60 helicopter with a four-bladed main rotor at 258 rpm (UH-60, MH-60, HH-60)",
         plain=("an H-60 helicopter", "the Black Hawk and its kin"),
         blades=4, rpm=258.0, kind="rotor",
         measured_flight_hz=(17.20, 17.28), measured_ground_hz=(17.20, 17.28),
         companion=dict(ratio=4.611, what="the tail rotor's blade-pass at 4.61 x the main rotor's (79.5 Hz at 17.2 Hz)",
                        measured="4.605-4.614 on five DVIDS UH-60 clips (878819, 694543, 833893, 911411, 920268)"),
         # Its geared tones, read together (`tones_together`). From the stack of every development recording on the order
         # axis (round 2, agent `orders`: 12 spans of 11 clips from 11 units, 2015-2026, with the comb there): the tail
         # rotor's blade-pass and its double on 10 and 5 units, 57.51 x on all 11 (992 Hz, 22 dB over its floor: 230.05 a
         # turn of the main rotor; what turns there was not found), 20.26 x on 9 (349.5 Hz), 11.44 x on 8 (197.6 Hz), 113.67 x
         # on 9 (1,962 Hz); each keeps its order while the rotor's speed differs from clip to clip (slopes of log hz on
         # log F 0.84-1.11). None alone is fit to name: a C-130J's own lines sit at two of them, read at its 17.0-Hz
         # propeller shaft (976 Hz on 8 of 23 spans at 57.51 x; its flight deck's 195-Hz line on 9 at 11.44 x), and the
         # 57.51 x read as a second tone named two C-130J cabins.
         geared=dict(need=(4, 5), tones=(
             dict(ratios=(4.611, 9.2285), what="the tail rotor's blade-pass and its double (79.5 and 158.7 Hz)"),
             dict(ratios=(57.512,), what="a tone at 57.51 x (992 Hz)"), dict(ratios=(20.261,), what="a tone at 20.26 x (349.5 Hz)"),
             dict(ratios=(11.444,), what="a tone at 11.44 x (197.6 Hz)"), dict(ratios=(113.671,), what="a tone at 113.67 x (1,962 Hz)"))),
         sources="Main rotor 258 rpm, four-bladed main and tail rotors (YUH-60A specification, as given by This Day in "
                 "Aviation). Measured on DVIDS UH-60 clips: main rotor blade-pass 17.20-17.28 Hz (its x4, 68.8-69.1 Hz, "
                 "is near a T56's 68), tail rotor 79.2-79.7 Hz; the rotor runs at its governed speed on the ground too. "
                 "The tail rotor also makes a series of its own on half its blade-pass (39.7 Hz: 79.3, 119.0, 158.7 Hz on "
                 "DVIDS 955590; its 158.7 Hz, 9.227 x, on 10 of 18 held-out spans). The main rotor's harmonics do not fix "
                 "its blade-pass to the tone's 0.15 %: their own peaks give 17.20-17.28 Hz on DVIDS 653963"),
    dict(name="CH-47 Chinook helicopter with two three-bladed rotors at 225 rpm (CH-47D/F, MH-47)",
         plain=("a CH-47 Chinook helicopter", "the tandem-rotor Chinook"),
         blades=3, rpm=225.0, kind="rotor",
         # (in flight, round 4: the tone's own place over 61.44, the median of each span's windows with the tone, on 21 spans
         # of 16 clips: 11.233-11.293 Hz, 99.8-100.4 % of 225 rpm; 15 clips within 11.233-11.271, one at 11.293 (DVIDS
         # 376270, wandering 11.19-11.35 Hz). Was (11.237, 11.256), from seven clips. One training span, DVIDS 152565 from
         # 460 s -- a cabin with troops, phase not certain -- holds 22 windows at 10.92 Hz, 97 % of the rotor's speed, the
         # manual's lowest in normal operation: not in the range)
         measured_flight_hz=(11.233, 11.293), measured_ground_hz=None,
         # The tone is the 6th member of a family on 10.24 x the blade-pass (115.2 Hz; 30.72 x the rotor's shaft speed).
         # On the 25 CH-47 spans of the held-out sets of 2026-11-22/23 (z >= 8 within 0.4 % on some axis): x1 115.2 Hz
         # stands on 19, x3 345.6 Hz on 20, x6 691.2 Hz on 18; a glass cockpit (DVIDS 892431) has x1 and x3 (21 dB) and no
         # x6. `family`: x1 and x3 TOGETHER stand in for an x6 not heard, each by the tone's own test. Measured on 201
         # development items read alone (34 of them CH-47s; the tool's tests at the search's every candidate with its
         # comb found): x1 and x3 together pass on no other aircraft (highest z there 1.4 at x1); x3 ALONE passes on an
         # H-60 cockpit with every guard passed (DVIDS 955590, z 8.1) -- so not alone; and the rotor's 92nd shaft order
         # sits at 30.667 x, 0.17 % under x3 (x1 has none within 0.9 %). x7 (806 Hz) is no member to use: the 400-Hz
         # supply's second harmonic stands at 800-804 Hz.
         companion=dict(ratio=61.44, what="a steady tone at 61.44 x the blade-pass (691 Hz at 11.25 Hz)",
                        measured="61.430-61.470 on nine spans of seven DVIDS CH-47 cabin clips from five units, 2012-2025",
                        family=dict(ratios=(10.24, 30.72),
                                    what="two steady tones at 10.24 and 30.72 x the blade-pass (115 and 346 Hz at 11.25 Hz), "
                                         "the lower members of the family whose sixth is the tone at 61.44 x",
                                    measured="as multiples of 10.24: 10.237-10.244 (x1) and 10.234-10.245 (x3) on 19 and 20 of "
                                             "25 held-out CH-47 spans")),
         # Its geared tones, read together (`tones_together`). From the stack of every development recording on the order
         # axis (round 2, agent `orders`: 34 spans of 28 clips from 27 units, 2010-2026): three shafts whose speeds are
         # sourced show their own turning -- the 6,912-rpm synchronizing shafts at 10.24 x and its 2nd, 3rd, and 6th multiples
         # (115.2 Hz; 249,441 / 8,120 / 3 = 10.2398 from the transmission's tooth counts; the table's 61.44 x is the 6th), heard
         # on 20, 18, 20, and 21 units; the 12,263-rpm shafts into the combining transmission at 18.167 x and its double
         # (204.4 Hz; 12,263 / 225 / 3 = 18.167: Rose 1990), on 17 and 15; the engines' 15,063-rpm output shafts at 22.32 x
         # (251.1 Hz; 22.316), on 12 -- and four tones as common whose source was not found: 124.11 x (1,396 Hz) on 22,
         # 133.83 x (1,506 Hz) on 21, 158.72 x (1,786 Hz) on 22, 131.40 x (1,478 Hz) on 20. Each keeps its order while the
         # rotor's speed differs from clip to clip (slopes 0.88-1.11) and stands higher followed in step with the comb on
         # 11-23 spans of those where the following can tell. Left out: its 400-Hz supply's harmonics (71.43 x and 71.12 x,
         # 804 and 800 Hz, on 22 and 20 units: geared to the rotor here, but where every track's own supply sits) and the
         # rotor's own shaft orders (35.33 x = 106 a turn, the upper planetary stage's mesh).
         geared=dict(need=(5, 7), tones=(
             dict(ratios=(10.24, 20.48, 30.72, 61.44), what="the synchronizing shafts' own turning (115.2 Hz) and its multiples"),
             dict(ratios=(18.167, 36.333), what="the 12,263-rpm shafts' own turning (204.4 Hz) and its double"),
             dict(ratios=(22.319,), what="the engines' output shafts' own turning (251.1 Hz)"),
             dict(ratios=(124.107,), what="a tone at 124.11 x (1,396 Hz)"), dict(ratios=(133.832,), what="a tone at 133.83 x (1,506 Hz)"),
             dict(ratios=(158.719,), what="a tone at 158.72 x (1,786 Hz)"), dict(ratios=(131.4,), what="a tone at 131.40 x (1,478 Hz)")),
             # Further tones, for the summed reading only (`tones_summed`; `tones_together` does not count them): the other
             # orders of round 2's stack (agent `orders`, catalog_c6) heard on 17 or more of its 27 units, as many as the
             # 12,263-rpm shafts' own turning is: the rotor shaft's high orders, which are its transmission's gear meshes
             # (shaft orders 104, 106, 212, 316, 322, 530, 752, 781, 860, and 983: on 17-22 units; one source, since a comb
             # on the shaft speed would hold them all), 171.39 x and its double (18 units), 266.24 x (19), 194.57 x (17).
             # Left out, as above: the supply's harmonics; and 348.2 x (3,918 Hz), over the band. With them the summed
             # reading names 39 of 70 plants of DVIDS 951831 at 24 dB, with the seven sources alone 30 (round 3). One
             # source for the meshes also because shaft orders 106 and 212 (35.33 and 70.67 x) of a blade-pass of 11.31 Hz
             # are 399.6 and 799.2 Hz, where a track's own 400-Hz supply and its second harmonic sit: a supply counts once.
             more=(
                 dict(ratios=(104 / 3, 106 / 3, 212 / 3, 316 / 3, 322 / 3, 530 / 3, 752 / 3, 781 / 3, 860 / 3, 983 / 3),
                      what="the rotor shaft's high orders, its transmission's gear meshes (390 to 3,686 Hz)"),
                 dict(ratios=(171.387, 342.7903), what="a tone at 171.39 x (1,928 Hz) and its double"),
                 dict(ratios=(266.2389,), what="a tone at 266.24 x (2,996 Hz)"),
                 dict(ratios=(194.5747,), what="a tone at 194.57 x (2,189 Hz)"))),
         sources="TM 55-1520-240-T-1 (CH-47D), para. 2-1.1: rotor speed 225 rpm at 100 % N2, '3/rev ... 11.25 cycles per "
                 "second'. Measured on DVIDS 892553, 909460, 951831, 970010, 934130 (in flight, cabin), held out 971765 and "
                 "152565: blade-pass 11.237-11.256 Hz, under the 12-Hz band, so heard as its multiples (22.5, 33.75, 45 ...)"),
    dict(name="MV-22/CV-22 Osprey in airplane mode, three-bladed proprotors at 333 rpm",
         plain=("an MV-22 or CV-22 Osprey, flying as an airplane", "the tilt-rotor Osprey, its rotors turned forward"),
         blades=3, rpm=333.0, kind="proprotor",
         # (round 4: by the tone's own place over 55.49 on 14 spans of 11 clips, 16.588-16.625 Hz. Was (16.594, 16.615))
         measured_flight_hz=(16.588, 16.625), measured_ground_hz=None,
         companion=dict(ratio=55.49, what="a steady tone at 55.49 x the blade-pass (921 Hz at 16.6 Hz)",
                        measured="55.49-55.55 on three DVIDS spans in airplane mode; the same ratio at 396 rpm"),
         sources="Schiff, 'Flying schizophrenic', AOPA Pilot, November 2009: 333 rpm in airplane mode, 397 in helicopter mode; "
                 "Karem, US 6,641,365 B2 (2003): 412 and 333 rpm. Measured on DVIDS 846222, 1009490, 859674 (cockpit and "
                 "ramp, airplane mode): blade-pass 16.594-16.615 Hz (332 rpm)"),
    dict(name="MV-22/CV-22 Osprey with its proprotors at 397 rpm (helicopter and low-speed flight)",
         plain=("an MV-22 or CV-22 Osprey, its rotors at helicopter speed", "the tilt-rotor Osprey"),
         blades=3, rpm=397.0, kind="proprotor",
         # (round 4: by the tone's own place over 55.49 on 9 spans of 8 clips, 19.797-19.809 Hz; the lines' readings on
         # the seven training clips reached 19.830. Was (19.800, 19.830))
         measured_flight_hz=(19.797, 19.830), measured_ground_hz=None,
         companion=dict(ratio=55.49, what="a steady tone at 55.49 x the blade-pass (1,099 Hz at 19.8 Hz)",
                        measured="55.41-55.50 on six DVIDS gunnery clips at 396 rpm (55.38 on a seventh, noisy)"),
         sources="Schiff, AOPA Pilot, November 2009: 397 rpm in helicopter mode. Measured on DVIDS 431732, 749465, 525296, "
                 "967062, 930394, 971712, 770489 (ramp and cabin gunnery in flight): blade-pass 19.800-19.830 Hz (396 rpm). "
                 "On takeoff, on landing, and in the hover the rotors run at a third setting near 410 rpm, with the same "
                 "tone: the next entry (an earlier note here read 'too little of the tone to say')"),
    # The Osprey's third setting (round 2, 2026-11-25). 39 MV-22/CV-22 clips read whole in 8-s windows (the two held-out
    # sets of 2026-11-22/23 and the training clips): where a comb and a tone of 13 dB at 55.25-55.75 x it stand together
    # (821 windows) the blade-pass sits at 16.57-16.64 Hz (294 windows), 19.75-19.86 (309), or 20.41-20.60 (218 windows
    # on 24 clips, median 20.53; by the tone 1,133.8-1,142.1 Hz, ratio 55.50, 16-84 % 55.44-55.58), and between the upper
    # two (19.98-20.33 Hz) in 2 windows of 821: three settings, in steps. The top one is 0.9 % wide, the others 0.4-0.5 %
    # (5 clips at 408-409 rpm, 17 at 410-411). Hovering for a fast rope (DVIDS 424142, 400171: 20.55-20.56 Hz, the tone
    # at 55.43-55.48 x, 10-11 dB), taking off, and landing (training clips 1009490, 315033, 859674: 9-10 windows each).
    # Its window is its own, +-0.75 % (`match`): a CH-53E's main rotor beats at 20.74-21.10 Hz (8 held-out cabins), inside
    # MATCH's 1.5 % of 20.6 Hz. And 102.06 Hz, a C-130J's blade-pass, is 5 x 20.41 Hz, with tones of the C-130J's own at
    # 1,138.4 and 1,140.7 Hz on one cabin (DVIDS 547512): hence the search's rule that a comb standing only on multiples
    # of one m is the comb of m x F.
    dict(name="MV-22/CV-22 Osprey with its proprotors at 410 rpm (hover, takeoff, and landing)",
         plain=("an MV-22 or CV-22 Osprey, its rotors at hover speed", "the tilt-rotor Osprey"),
         blades=3, rpm=410.0, kind="proprotor", match=0.0075,
         measured_flight_hz=(20.39, 20.60), measured_ground_hz=None,
         companion=dict(ratio=55.49, what="a steady tone at 55.49 x the blade-pass (1,138 Hz at 20.5 Hz)",
                        measured="55.44-55.58 (median 55.50) in 218 eight-second windows of 24 DVIDS clips; 55.43-55.48 on "
                                 "two spans in the hover"),
         sources="Karem, US 6,641,365 B2 (2003): 412 rpm in helicopter mode. Measured on 24 DVIDS MV-22/CV-22 clips "
                 "(training 1009490, 315033, 859674, 431732, 749465; held out 2026-11-22/23: 424142, 400171, 67418, 1013464, "
                 "484662, 736049, 976883, 672282, and others): blade-pass 20.41-20.60 Hz (408-412 rpm), per-clip medians "
                 "20.39-20.59"),
    dict(name="C-2A Greyhound with T56 engines and eight-bladed NP2000 propellers at 1,106 rpm (also the E-2C/D)",
         plain=("a C-2A Greyhound with eight-bladed propellers", "the Navy's carrier transport, and the E-2 Hawkeye"),
         blades=8, rpm=1106.0,
         measured_flight_hz=(147.37, 147.52), measured_ground_hz=None,
         companion=dict(ratio=3.749, what="a steady tone at 3.749 x the blade-pass (553 Hz at 147.5 Hz)",
                        measured="3.747-3.751 in three spans of two DVIDS C-2A clips (VRC-40 2026, VRC-30 2020)",
                        # `ceiling` (`_tone_over`, as the T-6's): halfway to the eight-bladed propeller's 30th shaft order,
                        # 30 / 8 = 3.75, 0.027 % above the ratio. The pump's 2.4015 strokes an engine turn times the
                        # gearbox's 12.495 engine turns a propeller turn (13,820 / 1,106 rpm) is 30.006 a propeller turn:
                        # the C-2A's tone sits on that shaft order within what is measured (in step 3.7491-3.7493 on two
                        # clips, 3.7502 read plain on one cabin span; the lines 3.7481-3.7492; 348 namings in development
                        # mixes, median 3.7482), so lines at 8 and 30 times one spacing near 147.4 Hz -- two lone lines, or
                        # a comb of members 8, 16, 24 and 30 alone, drawn -- had named a C-2A. Round 5 (2026-11-28): on the
                        # C-2A's 2 spans x 14 tracks of development mixes (672 readings) the ceiling costs 6 of 348 right
                        # readings, all at -36 to -6 dB with the tone read at 3.7502-3.7526 (two lone lines, four by the
                        # search's place between bins), none of the spans read alone (1016683 from 226 s is then named by
                        # its tone in step, 3.7491), and makes no wrong reading
                        ceiling=(3.749 + 30 / 8) / 2),
         sources="US 5,961,067 (Hall & Meade, Allison, 1999): the E-2C's T56 propeller at 1,106 rpm; Jamison, MS thesis, "
                 "University of Tennessee, 2006 (trace.tennessee.edu/utk_gradthes/1704): the NP2000 kept that speed. Measured "
                 "on DVIDS 1016683 and 778962 (cockpit, and cabin with the ramp open, in flight): blade-pass 147.37-147.52 Hz. "
                 "Its tone, like the T56 C-130's 8.129x, sits at 2.4015 x the engine's own shaft speed (the gearbox's 13.54:1 on "
                 "the C-130, NASA TM-87014): the second tone follows the engine. No E-2 recorded on board was found"),
    # The UH-1Y (round 4, 2026-11-27): the look-alike that was named an Osprey. Its four-bladed main rotor beats at
    # 19.53-19.91 Hz, inside the window of the Osprey's 397-rpm entry (19.55-20.15 Hz; 5 of 55 pieces of 22 s lie inside
    # the Osprey's own 19.80-19.83 Hz), and where a track's own peaks or a short record's put something at 55.49 x that,
    # the comb completed an Osprey: a UH-1Y cabin (DVIDS 158563) mixed 6 dB over AARO's PR-017 track (DOD_111415215,
    # 31 s: 8-13-dB peaks all through 1,088-1,098 Hz, in 7 of 14 windows within the tone's band, chance 0.002) by the
    # lines, and a 22-s piece of another (426492, 44 s into its span from 523 s: comb on 19.561 Hz, a hump of z 6.3 in
    # 10 windows) by the search. Read whole, none of the 12 development spans with sound (10 clips, 10 unit-months of 5
    # units, 2012-2025: held-out sets of 2026-11-22/23 and dev_2026-11-23) holds anything at 55.49 x its blade-pass
    # (z 0.7-3.7; followed in step, z under 2), and none of 41 Osprey spans anything at 34.50 x (z 5.5 at most). What a
    # UH-1Y cabin does hold, on 12 of 12: a tone at 34.50 x the blade-pass, 138 to a turn of the rotor (a gear mesh of
    # its transmission by the count; what turns there was not found in print), 9-31 dB over its floor in the mean of the
    # 4-s windows (z 26-2,400), and followed in step with the comb at 34.483-34.517 x (median 34.496; `tone_in_step`,
    # higher than every one of its null places on every span); and a second at 139.5 x (558 to a turn), 139.43-139.56
    # followed, likewise the highest on all 12, and standing in the windows on 10 (6-26 dB). Its lines near 64.3 and
    # 129.3 x (round 2's stack) do not keep step: they hold their own frequency (about 1,270 Hz) and are not geared.
    # The comb's own members do not tell a four-bladed rotor from a three-bladed proprotor: of the five places between
    # the blade-pass's harmonics on half of it (the rotor's 6th, 10th, 14th ... shaft orders) three or more stand on 5 of
    # the 12 spans and on 2 of 16 Osprey spans with their own tone on a comb in the same window; of the 11 odd quarters
    # at most 3 on any UH-1Y span, of the 11 thirds (a proprotor's own shaft orders) six or more on 1 Osprey span of 16.
    dict(name="UH-1Y Venom helicopter with a four-bladed main rotor at 296 rpm (the AH-1Z Viper has the same rotor and drive)",
         plain=("a UH-1Y Venom helicopter", "the Marine Corps' four-bladed Huey; the AH-1Z Viper shares its rotor and gearboxes"),
         # Its window is its own, +-1.1 % (`match`: 19.516-19.950 Hz; measured 19.53-19.91). The top of MATCH's window,
         # 19.95-20.03 Hz, is not a clean place: a third of the mains and of the NTSC field rate (20.00 and 19.98 Hz:
         # NASA D3A's hum makes the search's best comb there, z 16), and 34.50 x 20.03 Hz is a CH-47's own 691-Hz tone
         # (on 27 of 34 development CH-47 spans a line stands at 34.50 x some place of MATCH's window, on 3 of them with
         # another at 139.5 x, all at 19.96-19.98 Hz; so do 2 of the 3 bare tracks that hold both, PR113 and AARO's
         # Puerto Rico video, at 19.95-19.96); at its foot an AH-64's rotor beats near 19.3-19.5 Hz (MIL-STD-810H,
         # Table 514.8C-XIVa: 4.82-4.86 Hz a turn, four blades)
         blades=4, rpm=296.0, kind="rotor", match=0.011,
         measured_flight_hz=(19.53, 19.91), measured_ground_hz=None,
         companion=dict(ratio=34.50, what="a steady tone at 34.50 x the blade-pass, 138 to a turn of the rotor (681 Hz at 19.73 Hz)",
                        measured="34.483-34.517 followed in step with the comb on 12 spans of 10 DVIDS UH-1Y cabin clips, "
                                 "2012-2025 (median 34.496); 9-31 dB over its floor in 4-s windows on all 12",
                        # `partner`: a second geared tone the name needs as well (`companion`, `airframe_search`). One
                        # tone alone is not enough here: on the 35 bare PURSUE and AARO tracks the tone's own test
                        # passes at 3.7 % of the comb places of this window (10 tracks hold a line somewhere in
                        # 675-690 Hz), and an Osprey at 397 rpm, whose own tone is often too weak to hear, has its
                        # comb in the same window: with one tone the entry would make of an Osprey over such a track
                        # what the Osprey's entry made of a UH-1Y. On 2 tracks (DOD_110779879, DOD_110872545) the
                        # line sits at 34.50 x a true Osprey's blade-pass
                        partner=dict(ratio=139.5, what="a steady tone at 139.5 x the blade-pass, 558 to a turn of the rotor "
                                                       "(2,753 Hz at 19.73 Hz)",
                                     measured="139.43-139.56 followed in step with the comb on the same 12 spans (median "
                                              "139.48); 6-26 dB over its floor in 4-s windows on 10 of them")),
         # (The citation of record is NAVAIR's, Jacob's decision of 2026-11-27: the one exact published figure found,
         # 296 rpm, is a forum post -- PPRuNe Rotorheads thread 571701, post 16, 2018-12-07, by a self-described lead
         # structural design engineer of the H-1 upgrade's rotors, who also gives the rotor and drive as the AH-1Z's --
         # and a forum post is not cited. The entry's 296 rpm is the measurement's 295.6, rounded, which that post and
         # NAVAIR's "about 300" both agree with. Notes and copies: round4/agents/uh1y/sources/.)
         sources="Main rotor 'spinning at about 300 RPM': NAVAIR news, 'First all-up AH-1Z, 2nd UH-1Y make first ground "
                 "runs' (R. Locksley, H-1 Integrated Test Team). Four-bladed main rotor of 48 ft and four-bladed tail rotor "
                 "of 9.75 ft, new drive systems shared by the AH-1Z and UH-1Y: Shimp, 'AH-1Z Initial Flying Qualities "
                 "Development', NAWCAD (DTIC ADA393523). No flight manual, type certificate, or gear ratio was found: the "
                 "rotor's exact speed is the measurement's, and the tail rotor's is not sourced. Measured on DVIDS 158563, 894384, 539650, 816388, 456976, 991692, 917166, 837905, "
                 "862217, 426492 (cabin and door gunners in flight): blade-pass 19.58-19.91 Hz over whole spans (294-299 "
                 "rpm) and 19.53-19.89 Hz in 55 pieces of 22 s (median 19.71: 295.6 rpm); it wanders 0.2-1.0 % within a span"),
    # The CH-53E (round 5, 2026-11-27, agent `rotors`): named by its TAIL rotor's comb. In its own cabin the seven-bladed
    # main rotor's comb (20.9 Hz) is faint -- its long comb stands on none of 12 spans of the sets of 2026-11-22/23 -- while
    # the four-bladed tail rotor's blade-pass stands 12-30 dB with its harmonics, so the entry's comb is the tail rotor's
    # and its second tone the main rotor's blade-pass, at the drive's fixed ratio (the main-to-tail ratio as a
    # helicopter's name, as the H-60 entry reads it the other way round). Measured on 18 in-flight spans of 15 DVIDS
    # clips of 13 unit-months (2013-2026: the sets of 2026-11-22/23/25 and dev_2026-11-23/25), each read on the tail
    # rotor's own axis (its line followed through the record from its harmonics, `follow_comb`, and the record put on its
    # phase): the main rotor's blade-pass at 0.4479 x the tail's (0.4474-0.4485, 14 spans), and the engines' power
    # turbines at 5.108 x (5.105-5.113, 13 spans); every shaft speed of the drive Roscoe gives (below) sits within 0.07 %
    # of what the recordings hold (main rotor 0.4481 x, intermediate gearbox input 1.5275 x against 1.5272 measured on
    # 9 unit-months, nose gearboxes' output 2.2614 x against 2.2620 on 5, power turbines 5.1073 x). The rotor's speed
    # differs from flight to flight: the tail's blade-pass 45.66-47.36 Hz (98.0-101.6 % of 699 rpm), and it wanders up to
    # 1.3 % within a span. A CH-53K (tail 48.0-48.1 Hz on 4 spans of 3 clips, its main rotor at 0.448 x too) lies over
    # the range; it carries none of the CH-53E's gear-mesh tones (14.21, 28.24, 39.60, 61.00 x: on 17 of 19 CH-53E spans).
    # The Navy's MH-53E Sea Dragon has the same rotors; no recording of one was measured.
    dict(name="CH-53E Super Stallion helicopter, its four-bladed tail rotor at 699 rpm",
         plain=("a CH-53E Super Stallion helicopter", "the Marine Corps' three-engine heavy-lift helicopter, named by its tail rotor"),
         blades=4, rpm=699.0, kind="rotor", hum="tail rotor's hum",
         # (the part of the measured 45.66-47.36 Hz that MATCH's window about 46.6 Hz holds: the search looks for the comb
         # only there, so two spans that flew at 98.0 % and 101.6 % are not found)
         measured_flight_hz=(45.91, 47.29), measured_ground_hz=None,
         companion=dict(ratio=0.4479, what="the seven-bladed main rotor's blade-pass at 0.448 x the tail rotor's (20.9 Hz at 46.6 Hz)",
                        measured="0.4474-0.4485 on 14 in-flight spans of 11 DVIDS CH-53E clips, 2013-2026 (median 0.4479), "
                                 "read on the tail rotor's axis"),
         # Its geared tones, read together (`tones_together`): the sources of the drive Roscoe gives the speed of, and three
         # gear-mesh tones (what turns there was not found; each is a band of sidebands spaced about the main rotor's own
         # turning, its peak within 0.1 % of the order listed), with the order each was measured at on the tail rotor's axis
         # and on how many of the 14 unit-months of in-flight spans it stands (z >= 8, 5 dB). Chance, measured where nothing
         # is geared to the entry (every development span of another aircraft, 476, and the 38 bare tracks, each at 32
         # placements of the range moved by factors 0.60-1.67: 16,928): 4 sources with the comb standing (SEARCH_Z) 0, all 7
         # whatever the comb 0 (6 whatever the comb 2); at the true place on the 514 items that are not a CH-53E, none
         # (the most, 4 without the comb: an MH-65 montage with music, an MV-22 cabin, PURSUE's DOD_110872545).
         # On the 18 in-flight CH-53E spans: 11.
         geared=dict(need=(4, 7), tones=(
             dict(ratios=(0.4479, 0.8958, 1.3437), what="the main rotor's blade-pass and its 2nd and 3rd harmonics (20.9, 41.7, "
                                                         "62.6 Hz; 11 of 14 unit-months)"),
             dict(ratios=(1.5272,), what="the intermediate gearbox's input shaft, 4,271 rpm (71.2 Hz; 9)"),
             dict(ratios=(2.2620,), what="the nose gearboxes' output shafts, 6,323 rpm (105.4 Hz; 5)"),
             dict(ratios=(5.1082,), what="the engines' power turbines, 14,280 rpm (238 Hz; 9)"),
             dict(ratios=(14.135, 28.27), what="a tone at 14.14 x (659 Hz) and its double (12 and 13)"),
             dict(ratios=(39.635,), what="a tone at 39.64 x (1,847 Hz; 13)"),
             dict(ratios=(61.06,), what="a tone at 61.06 x (2,845 Hz; 13)"))),
         sources="Roscoe, M. F., 'Performance characteristics evaluation of the CH-53E Super Sea Stallion helicopter', M.S. "
                 "thesis, University of Tennessee, Knoxville, August 1993 (flight tests at the Naval Air Test Center, 1985): "
                 "'fully articulated seven-bladed main rotor', 'four-bladed tail rotor'; the drive: power turbines 14,280 rpm "
                 "(100 % Nf), nose gearboxes 6,323 rpm, '179 rpm for the main rotor (which equates to 100% Nr)', "
                 "intermediate gearbox 4,271 rpm, tail gearbox 2,628 rpm, '699 rpm which is the rotational speed of the tail "
                 "rotor at 100% Nr' -- the tail's blade-pass 46.6 Hz, the main's 20.9 Hz (0.4481 x). Measured on DVIDS 869019, "
                 "888073, 850888, 888080, 302350, 837495, 860434, 715633, 541358, 409265, 849808, 487684, 995381, 534789, "
                 "860825, 989085 (cabin, ramp, and cockpit in flight): tail blade-pass 45.66-47.36 Hz"),
    # The UH-1N (round 5, 2026-11-27, agent `rotors`): the Air Force's twin-engine Huey (the Bell 212). Its two-bladed
    # main rotor beats at 10.8 Hz, under the band (heard from its 2nd member, as a CH-47's), its two-bladed tail rotor at
    # 55.4 Hz: 27.7 / 5.40 = 5.1296 x by the military standard's speeds (below), and 5.1292 and 5.1298 x on the two
    # cabin spans of the development sets (DVIDS 1020574, 1st Helicopter Squadron 2026; 790040, 459th Airlift Squadron
    # 2021), each read on the main rotor's own axis (`follow_comb`; round 2's stack). Every cabin and cockpit span in
    # flight (those two and DVIDS 970636, 459th Airlift Squadron 2025: three shoots) holds a tone at 71.35 x (771 Hz,
    # 13-35 dB over its floor; what turns there was not found -- the transmission's input shaft, 6,600 rpm, turns at
    # 10.185 x, and its 7th order would sit at 71.30 x): the name needs it too (`partner`, as the UH-1Y's 139.5 x), for
    # a tone near 55 Hz alone is where tracks carry hum's sidebands. Heard from the ground at the hover (DVIDS 862578,
    # 92nd Air Refueling Wing 2022; 855771, 413th Flight Test Squadron 2022) the tail line stands at 5.132 and 5.128 x (read
    # on the tail's own axis), and the 771-Hz tone does not: it is a sound of the cabin. In flight the main rotor turned
    # 10.64-10.79 Hz (98.5-99.9 % of 324 rpm; the data sheet's power-on range is 314-324 rpm). The UH-1H and the two-
    # bladed AH-1 turn the same rotor speed and tail ratio (the standard gives them the same row), but no recording of
    # either was measured, nor whether they carry the 771-Hz tone.
    dict(name="UH-1N Twin Huey helicopter with a two-bladed main rotor at 324 rpm (the Bell 212)",
         plain=("a UH-1N Huey helicopter", "the twin-engine Huey, with a two-bladed rotor"),
         blades=2, rpm=324.0, kind="rotor",
         measured_flight_hz=(10.64, 10.80), measured_ground_hz=None,
         companion=dict(ratio=5.1296, what="the tail rotor's blade-pass at 5.13 x the main rotor's (55.4 Hz at 10.8 Hz)",
                        measured="5.1292 and 5.1298 on two DVIDS UH-1N cabin spans in flight (2021, 2026); 5.128 and 5.132 "
                                 "heard from the ground at the hover (two more clips, 2022)",
                        partner=dict(ratio=71.35, what="a steady tone at 71.35 x the blade-pass (771 Hz at 10.8 Hz)",
                                     measured="71.34-71.43 on three DVIDS UH-1N cabin and cockpit spans in flight (2021, 2025, "
                                              "2026), 13-35 dB over its floor")),
         sources="MIL-STD-810H, Method 514.8, Annex C, Table 514.8C-XIVa (Department of Defense, 31 January 2019): UH-1, main "
                 "rotor 1P 5.40 Hz with 2 blades, tail rotor 1T 27.7 Hz with 2 blades (the main rotor's blade-pass 10.8 Hz, the "
                 "tail's 55.4 Hz). FAA Type Certificate Data Sheet H4SW, Revision 37 (2021), Bell 212: rotor limits, power "
                 "on, maximum 324 rpm, minimum 314 rpm; '100% (33,000 rpm) corresponds to 6600 rpm engine output shaft speed'. "
                 "Measured on DVIDS 1020574, 790040, 970636 (cabin and cockpit in flight): main blade-pass 10.64-10.79 Hz"),
    # The T-6 Texan II (round 5, 2026-11-27). Its engine is a free turbine, so the second tone is the power turbine's
    # own turning, geared to the propeller by the reduction gearbox at a ratio the engine's data sheet gives: Np 100 % =
    # 29,906 rpm at a propeller shaft speed of 1,995 rpm (FAA TCDS E26NE), 14.990 turbine turns a propeller turn, so
    # 14.990 / 4 = 3.7476 x the four-bladed propeller's blade-pass (500 Hz at 133.4 Hz). Predicted before it was looked
    # for, then found in the cockpits of 7 of 8 development shoots in flight (2017-2026: Air Force T-6As of two wings,
    # five shoots; Navy T-6Bs, two): followed in step with the comb at 3.7467-3.7481 x on 14 of 15 spans (median
    # 3.7475), 7-27 dB over its floor. (DVIDS 791336 is a second edit of 787777's flight, the same sound at 100 s: not
    # counted.) It lies 0.064 % under the propeller's 15th shaft order (15 / 4 = 3.75), inside the tone's window; read
    # in step at 3.75 the peak lands at the window's edge toward 3.7476 (3.7481) on 13 of the 14 spans, and on the 14th
    # stands lower (z 10) than at 3.7475 (z 28): the line is the turbine's, not a shaft order; and a comb on the shaft
    # speed itself (33.36 Hz) holds the blade-pass and the tone's place as its own members, which the guards give to
    # that comb (a portable check). The gas generator turns freely and carries nothing at a ratio. The ratio is the
    # engine's: other PT6As turning a four-bladed propeller at 2,000 rpm (a King Air 200's PT6A-42, 0.0663:1, E4EA; a
    # TBM's PT6A-64/66D, Np 33,235 rpm at 2,205) put their turbine at 3.771 or 3.768 x, 0.6 % off, outside the window;
    # the A-29's PT6A-68C turns a five-bladed propeller, putting it at 2.998 x, on its own comb's third member (not an
    # entry). On 207 development recordings of other fixed-wing propeller aircraft read alone (MQ-9 from the ground,
    # P-3, A400M, C-146, C-145, C-23, CN-235, A-29, NP2000 C-130H, and AeroSonicDB's PC-12, Dash 8, Saab 340, King Air,
    # Metro, and pistons) no T-6 is named. On the ground the cockpit holds no tone (DVIDS 787777 from 926 s, 133.95 Hz
    # while taxiing): not an entry.
    dict(name="T-6 Texan II with a PT6A-68 engine and a four-bladed propeller at 2,000 rpm (T-6A, T-6B)",
         plain=("a T-6 Texan II trainer", "the Air Force's and the Navy's turboprop trainer"),
         blades=4, rpm=2000.0,
         # (in flight, by the tone's own place over 3.7476 in 4-s windows, the median of each span's windows with the tone:
         # 133.415-133.512 Hz on 15 spans of 8 shoots, 2,001-2,003 rpm)
         measured_flight_hz=(133.41, 133.52), measured_ground_hz=None,
         companion=dict(ratio=3.7476, what="the power turbine's own turning at 3.748 x the blade-pass (500 Hz at 133.4 Hz)",
                        measured="3.7467-3.7481 followed in step with the comb on 14 spans of 7 DVIDS T-6 cockpit shoots in "
                                 "flight, 2017-2026 (median 3.7475); 14.990 / 4 = 3.7476 from the engine's data sheet",
                        # `ceiling` (`_tone_over`): the tone is heard only nearer its own ratio than the propeller's 15th
                        # shaft order, 15 / 4 = 3.75, 0.064 % above it: under halfway, 3.7488. Measured (round 5): the T-6's
                        # 15 development spans read alone, by the lines 3.7470-3.7488 x, in step 3.7467-3.7481; the false
                        # naming it ends, an AeroSonicDB background clip with no aircraft (000000_2022-12-11_10-08-08), at
                        # 3.750 (lone lines at 133.42 and 500.34 Hz). In development mixes (every 10th pair of the
                        # baseline's plans) the lines heard real T-6 tones at 3.7443-3.7497: 9 of their 61 namings lie over
                        # the ceiling and are lost; under the ratio the window stays COMPANION_TOL wide, as every entry's,
                        # for no order of the shaft lies near there (14 / 4 = 3.5)
                        ceiling=(3.7476 + 15 / 4) / 2),
         sources="FAA TCDS A00009WI Rev. 20 (Beechcraft 3000: military T-6A, and T-6B/C/D): propeller shaft speed 2,000 rpm "
                 "at take-off and maximum continuous; one Hartzell HC-E4A-2 hub with E9612 blades (four, by Hartzell's "
                 "designation, FAA TCDS P15EA Note 1, and on the DVIDS frames). FAA TCDS E26NE Rev. 17 (PT6A-68): 'Np100% = "
                 "29,906 RPM (propeller shaft speed 1,995 RPM)', reduction ratio 0.0667:1. Measured on DVIDS 568694, 791340, "
                 "787777, 800154, 800816, 880475, 856088, 1013749 (cockpit, in flight): blade-pass 133.41-133.51 Hz"),
]
# Not in the table, for want of a sourced propeller speed: the MQ-9. Heard from the ground in flight (DVIDS 776121) its
# blade-pass sweeps 67-76 Hz with Doppler, over a T56's 68, but its second tone sits at an integer 9.00 x (611 Hz at 68)
# -- a ratio Doppler cannot move. Hence the rule that a blade-pass alone identifies nothing. (On 4 of 8 held-out spans
# of 5 more clips the 9.00 x measures 8.998-9.010 with the blade-pass anywhere from 76 to 109 Hz, taxiing and passing:
# an exact integer, the comb's own 9th member, not a second machine's tone.)


# ---- reading the file ---------------------------------------------------------------------------------
def probe(path):
    """The file's streams: {audio: [{codec, sample_rate, channels}], fps: Fraction or None, duration_s}."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                       capture_output=True, encoding="utf-8", errors="replace")
    d = json.loads(r.stdout or "{}") if r.returncode == 0 else {}
    if not d:
        raise FileNotFoundError(f"{Path(path).name}: ffprobe cannot read it")
    audio = [dict(codec=s.get("codec_name"), sample_rate=int(s.get("sample_rate") or 0), channels=s.get("channels"),
                  bit_rate=int(s["bit_rate"]) if str(s.get("bit_rate") or "").isdigit() else None, profile=s.get("profile"),
                  handler=(s.get("tags") or {}).get("handler_name"), muxer=(d.get("format", {}).get("tags") or {}).get("encoder"))
             for s in d.get("streams", []) if s.get("codec_type") == "audio"]
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"
              and s.get("disposition", {}).get("attached_pic", 0) == 0), None)
    fps = frame_rate(v)[0] if v else None
    if fps:                                  # the frames' own clock where it is not the header's (clip.read_clock; method section 100)
        from fractions import Fraction
        from .clip import frame_count, read_clock
        ck = read_clock(path, v, frame_count(path, v, d.get("format", {}), fps)[0], fps, None)
        fps = Fraction(ck["rate"]) if ck["rate"] else fps
    return dict(audio=audio, fps=fps, duration_s=float(d.get("format", {}).get("duration") or 0))


def decode(path, t0=0.0, seconds=None, fs=FS):
    """The first audio stream, mono, at fs, from t0 for at most `seconds`: float32 samples."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if t0:
        cmd += ["-ss", f"{t0:.3f}"]
    cmd += ["-i", str(path)]
    if seconds:
        cmd += ["-t", f"{seconds:.3f}"]
    cmd += ["-map", "0:a:0", "-ac", "1", "-ar", str(fs), "-f", "f32le", "-"]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise FileNotFoundError(f"{Path(path).name}: ffmpeg could not decode its sound: "
                                f"{p.stderr.decode(errors='replace').strip().splitlines()[-1:]}")
    return np.frombuffer(p.stdout, dtype="<f4")


def loudness(x):
    """(peak dBFS, mean (RMS) dBFS); -inf for exact zeros."""
    x = np.asarray(x, float)
    peak, rms = (float(np.max(np.abs(x))), float(np.sqrt(np.mean(x ** 2)))) if len(x) else (0.0, 0.0)
    db = lambda v: 20 * np.log10(v) if v > 0 else float("-inf")
    return db(peak), db(rms)


# ---- the band edge: an encode's history ---------------------------------------------------------------------
# A lossy encoder throws away the top of the band with a brick-wall low-pass; an analogue chain or a microphone rolls
# off. The highest brick wall a file shows is its most restrictive encode's, so a wall well under the one its own
# encoder makes is an earlier, narrower encode's (the PURSUE acoustics survey, 2026-10-16: PR106 at 11.18 kHz, under
# the release's 14.8-15.1 kHz). Above the lowest wall nothing is left, so the encodes after it cannot be seen.
EDGE_S = 300.0          # s: the band edge is read from at most this much, at the file's own sample rate
EDGE_DOWN = 30.0        # dB under the 1-4 kHz level, smoothed over 100 Hz: where the sound ends
EDGE_WALL, EDGE_STEEP = 20.0, 10.0   # dB fallen from 200-600 Hz under the edge to 200-600 Hz over it: a brick wall; steep
EDGE_UNDER = 0.05       # a wall more than this share under the file's own encoder's is an earlier, narrower encode's
EDGE_BG_GAP = 1000.0    # Hz: the loud passages must run this far past the background's brick wall to show they did
                        # not pass it (a louder sound through one filter reads its edge higher, by up to the slope's width)
# One filter heard at two loudnesses, or two stages (IDEAS Ac15, 2026-11-27): Gimbal's loud passages end at 14.07 kHz and
# its background at 13.80, both steep; NASA D010's at 5.26 (gradual) and 4.64 kHz (steep). Through one filter the two
# spectra keep one shape through its fall (their difference stays as it was below it), and the quieter one only crosses
# the -30-dB mark sooner; where the background went through a stage the loud passages did not, their difference rises
# by the depth of its wall just above it (PR111: about 40 dB at its 11.22-kHz wall).
EDGE_TWO_HZ = 200.0     # Hz: two edges this far apart (or more) are compared
EDGE_BELOW = (2000.0, 500.0)   # Hz under the lower edge: the two spectra's difference measured here, as it was ...
EDGE_ABOVE = 600.0      # Hz: ... and its rise over that within this above the lower edge,
EDGE_FLOOR_DB = 10.0    # ... where the loud passages stand this far over their own floor (the level past the final wall)
EDGE_PART_DB = 10.0     # dB: a rise of this much: two stages; of under EDGE_ONE_DB: one filter at two loudnesses
EDGE_ONE_DB = 5.0
# Encoders recognised by their tags, with where their low-pass falls as measured (kb/s per channel -> Hz). A file
# re-wrapped without re-encoding (`ffmpeg -c copy`) loses its encoder's tag, so only a tag that comes with the encoder
# itself gives an expectation: AWS Elemental's handler, on every PURSUE and AARO file.
ENCODERS = [
    dict(name="AWS Elemental's AAC encoder (the PURSUE and AARO files')", tag=("handler", "ETI ISO"), codec="aac",
         sample_rate=48000, edges={48000: (14800.0, 15100.0)},
         source="measured on the PURSUE release's own tracks: nine brick walls at 14.8-15.1 kHz, AAC-LC 48 kHz stereo 96 "
                "kb/s (the acoustics survey, 2026-10-16)"),
]
# FFmpeg's own AAC encoder, for a note only (its tag does not say it encoded rather than copied): measured 2026-11-22 on
# white noise through FFmpeg 7.1, 48 kHz, kb/s per channel -> its edge (Hz)
FFMPEG_AAC_EDGES = {24000: 7550.0, 32000: 12050.0, 48000: 15800.0, 64000: 17300.0, 96000: 19550.0}
EARLIER_RATES = (8000, 11025, 16000, 22050, 24000, 32000, 44100)   # sample rates whose anti-alias filter cuts just
                                                                     # under half of them: an earlier stage at one


def band_edge(path, info=None, t0=0.0, seconds=EDGE_S, average="mean", _x=None):
    """Where the sound's band ends, how sharply, and what that says of the encodes it went through: {sample_rate,
    edge_hz, kind ('brick wall', 'steep', 'gradual'), drop_db, level_db (under the 1-4 kHz level just below the edge),
    encoder, expected_hz, reading, rates}. `reading`: 'final' (the file's own encoder's wall), 'earlier' (a wall under
    it: an earlier, narrower encode), 'above' (over it: not that encoder's setting), 'unknown' (a wall, no encoder to
    hold it to), 'content' (no wall: the sound runs out, and an earlier encode cannot be seen), or None."""
    from scipy.signal import welch
    info = info or probe(path)
    a = (info.get("audio") or [{}])[0]
    fs = int(a.get("sample_rate") or 48000)
    x = np.asarray(decode(path, t0, seconds, fs=fs), float) if _x is None else _x
    if len(x) < fs or np.max(np.abs(x)) < 10 ** (SILENT_DBFS / 20):
        return None
    f, P = welch(x, fs, nperseg=fs, noverlap=fs // 2, average=average)         # 1-Hz bins
    L = 10 * np.log10(P + 1e-30)
    ref = float(np.median(L[(f >= 1000) & (f <= 4000)]))
    Ls = np.convolve(L, np.ones(100) / 100, mode="same")
    spectrum = (f, Ls - ref)
    top = fs / 2 - 300
    up = np.flatnonzero((f > 3000) & (f < top) & (Ls > ref - EDGE_DOWN))
    if not len(up):
        return dict(sample_rate=fs, edge_hz=None, kind=None, reading=None, why="no sound over 3 kHz")
    fc = float(f[up[-1]])
    lvl = lambda lo, hi: float(np.median(L[(f >= lo) & (f <= hi)])) if np.any((f >= lo) & (f <= hi)) else None
    below, above = lvl(fc - 600, fc - 200), lvl(fc + 200, min(fc + 600, fs / 2 - 50))
    drop = None if above is None else below - above
    kind = None if drop is None else "brick wall" if drop >= EDGE_WALL else "steep" if drop >= EDGE_STEEP else "gradual"
    out = dict(sample_rate=fs, edge_hz=round(fc), kind=kind, drop_db=None if drop is None else round(drop, 1),
               level_db=round(below - ref, 1), encoder=None, expected_hz=None, reading=None,
               rates=[r for r in EARLIER_RATES if r < fs and 0.85 * r / 2 <= fc <= r / 2 + 50])
    per = (a.get("bit_rate") or 0) / max(1, a.get("channels") or 1)
    enc = next((e for e in ENCODERS if str(a.get(e["tag"][0]) or "").startswith(e["tag"][1]) and a.get("codec") == e["codec"]
                and fs == e["sample_rate"]), None)
    if enc:
        near = min(enc["edges"], key=lambda b: abs(b - per)) if per else None
        if near and abs(near - per) <= 0.1 * near:
            out["encoder"], out["expected_hz"], out["source"] = enc["name"], enc["edges"][near], enc["source"]
    if per and a.get("codec") == "aac" and fs == 48000:
        near = min(FFMPEG_AAC_EDGES, key=lambda b: abs(b - per))
        if abs(near - per) <= 0.1 * near:
            out["ffmpeg_hz"] = FFMPEG_AAC_EDGES[near]
    if kind == "gradual":
        out["reading"] = "content"
    elif kind in ("brick wall", "steep"):
        e = out["expected_hz"]
        out["reading"] = ("unknown" if e is None else "earlier" if fc < (1 - EDGE_UNDER) * e[0] else
                          "above" if fc > (1 + EDGE_UNDER) * e[1] else "final")
    # the background's edge too: the median over 1-s segments, which a few loud seconds do not set. Where the loud
    # passages run well past a wall the background stops at, they did not go through that stage (PR111's keyed speech,
    # clipped, reaches 13.1 kHz over its background's 11.22-kHz brick wall)
    if average == "mean":
        bg = band_edge(path, info, t0, seconds, average="median", _x=x)
        cmp_ = _two_loudnesses(out, bg, spectrum, fs)
        if cmp_:
            out["edges_compared"] = cmp_
        if _background_apart(out, bg):
            out["background"] = {k: bg.get(k) for k in ("edge_hz", "kind", "drop_db", "reading", "expected_hz", "encoder", "rates")}
        bg and bg.pop("_spectrum", None)
    elif _x is not None:                             # the call from the loud passages' reading: its spectrum, to compare
        out["_spectrum"] = spectrum
    return out


def _two_loudnesses(loud, bg, spectrum, fs):
    """The loud passages' edge against the background's (Ac15): where the background (the median over 1-s segments)
    ends EDGE_TWO_HZ or more under the loud passages (the mean) at a steep edge or a wall, how far the two spectra's
    difference rises just above the lower edge over what it was below it, counted where the loud passages still stand
    EDGE_FLOOR_DB over their floor. {bg_edge_hz, loud_edge_hz, below_db, rise_db, verdict: 'one filter' | 'two stages' |
    None} or None."""
    if not (bg and loud and bg.get("edge_hz") and loud.get("edge_hz") and bg.get("kind") in ("brick wall", "steep")
            and loud["edge_hz"] - bg["edge_hz"] >= EDGE_TWO_HZ and bg.get("_spectrum") is not None):
        return None
    f, Lm = spectrum
    _, Ld = bg["_spectrum"]
    fb = bg["edge_hz"]
    D = Lm - Ld
    below = (f >= fb - EDGE_BELOW[0]) & (f <= fb - EDGE_BELOW[1])
    past = f >= min(fs / 2 - 300, loud["edge_hz"] + 600)
    floor = float(np.median(Lm[past])) if past.any() else -np.inf
    above = (f >= fb) & (f <= fb + EDGE_ABOVE) & (Lm >= floor + EDGE_FLOOR_DB)
    if below.sum() < 100 or above.sum() < 50:
        return None
    d0 = float(np.median(D[below]))
    rise = float(np.percentile(D[above], 90)) - d0
    verdict = "two stages" if rise >= EDGE_PART_DB else "one filter" if rise < EDGE_ONE_DB else None
    return dict(bg_edge_hz=fb, loud_edge_hz=loud["edge_hz"], bg_kind=bg["kind"], below_db=round(d0, 1),
                rise_db=round(rise, 1), verdict=verdict)


def _background_apart(loud, bg):
    """Did the loud passages bypass a stage the background went through? Only where the background stops at a brick
    wall under the release's own (an earlier stage's, or one no encoder accounts for) and the loud passages run at least
    EDGE_BG_GAP past it. A steep edge is not enough: through one steep filter a louder sound reads its edge higher, and
    two readings either side of the earlier-encode threshold are not two stages (round r17, 2026-11-24, on the corpus:
    Gimbal's 14.07 kHz over its background's 13.80, both steep, on one always-open path by its speech; NASA D010's
    5.26-kHz gradual edge over a steep 4.64; PR111's 13.11 kHz over its background's 11.22-kHz wall, 63 dB down, kept)."""
    cmp_ = (loud or {}).get("edges_compared")
    return bool(bg and loud and bg.get("edge_hz") and loud.get("edge_hz") and bg.get("kind") == "brick wall"
                and bg.get("reading") in ("earlier", "unknown") and loud["edge_hz"] >= bg["edge_hz"] + EDGE_BG_GAP
                and (cmp_ is None or cmp_.get("verdict") != "one filter"))


def edge_said(e):
    """The band edge, said (for `finding`)."""
    if not e or not e.get("edge_hz"):
        return ""
    k, fc = e["kind"], e["edge_hz"] / 1000
    head = f"The band ends at {fc:.2f} kHz" + (f", a {k} ({e['drop_db']:.0f} dB down within 400 Hz)" if k != "gradual" else
                                               f", gradually ({e['drop_db']:.0f} dB down within 400 Hz)")
    r = e.get("reading")
    exp = e.get("expected_hz")
    if r == "earlier":
        txt = (f"{head}: under the {exp[0] / 1000:.1f}-{exp[1] / 1000:.1f} kHz this file's own encoder cuts at ({e['encoder']}), "
               + ("so the sound went through an earlier, narrower encode first" if k == "brick wall" else
                  "so probably an earlier stage cut it (a steep edge, not a wall: a lower sample rate, a narrower encode")
               + (" (or came from a narrow-band source: a phone or radio channel)." if k == "brick wall" else
                  ", or the source's own band)."))
    elif r == "final":
        txt = f"{head}: this file's own encoder's low-pass ({e['encoder']}: {exp[0] / 1000:.1f}-{exp[1] / 1000:.1f} kHz); any earlier encode cut no lower."
    elif r == "above":
        txt = f"{head}: over the {exp[1] / 1000:.1f} kHz {e['encoder']} cuts at here, so not that encoder's own setting."
    elif r == "unknown":
        txt = (f"{head}: a lossy encode's low-pass, this file's or an earlier one's; the file does not say which encoder made "
               "it" + (f" (had FFmpeg encoded it at this rate, its wall would be near {e['ffmpeg_hz'] / 1000:.1f} kHz)" if e.get("ffmpeg_hz") else "")
               + ".")
    else:
        txt = f"{head}: the sound itself runs out (a microphone or a channel), so no encode's wall can be read."
    if e.get("rates") and r in ("earlier", "unknown"):
        txt += f" It also sits just under half of {', '.join(f'{q / 1000:g}' for q in e['rates'])} kHz: an earlier stage at that sample rate would cut there."
    c = e.get("edges_compared")
    if c and c.get("verdict") == "one filter" and not e.get("background"):
        txt += (f" The background (the record's quieter seconds) ends lower, at {c['bg_edge_hz'] / 1000:.2f} kHz ({c['bg_kind']}), "
                f"but the two spectra keep one shape through the fall (their difference rises {c['rise_db']:.0f} dB past "
                "it): one filter heard at two loudnesses, not two stages.")
    elif c and c.get("verdict") is None and not e.get("background"):
        txt += (f" The background ends lower, at {c['bg_edge_hz'] / 1000:.2f} kHz ({c['bg_kind']}); whether that is one filter "
                f"at two loudnesses or a stage of its own is not decided (their difference rises {c['rise_db']:.0f} dB past it).")
    b = e.get("background")
    if b:
        what = {"earlier": "an earlier, narrower stage's wall", "final": "this file's own encoder's wall",
                "content": "where its sound runs out", "unknown": "a lossy encode's wall", "above": "over this encoder's setting"}
        txt += (f" The background (the record's quieter seconds) stops lower, at {b['edge_hz'] / 1000:.2f} kHz, a brick wall: "
                f"{what.get(b.get('reading'), 'not read')}. The loud passages run past it to {fc:.2f} kHz, so they did not go "
                "through that stage: sound mixed in, or cut in, after it.")
    return txt


def edge_plainly(e):
    """The band edge in plain words, where it says something (an earlier saving); else None."""
    if not e or e.get("reading") not in ("earlier", "unknown") or not e.get("edge_hz"):
        return None
    fc = e["edge_hz"] / 1000
    how = "sharply" if e["kind"] == "brick wall" else "steeply"
    if e["reading"] == "earlier":
        txt = (f"The highest pitches stop {how} at {fc:.1f} kHz, lower than this file's own saving stops them (about "
               f"{e['expected_hz'][0] / 1000:.0f} kHz): the sound was saved at least once before, in a form that kept less, "
               "or came through a telephone or radio channel.")
    else:
        txt = (f"The highest pitches stop {how} at {fc:.1f} kHz, as saving sound in a compressed form makes them; the file "
               "does not say whether this saving did it or an earlier one.")
    if e.get("rates"):
        r = e["rates"][0]
        txt += f" That is just under {r / 2000:g} kHz, where sound stored {r:,} times a second has to stop."
    return txt


# ---- the spectrum and its lines -----------------------------------------------------------------------
def windows(n, fs=FS, win_s=WIN_S, hop_s=HOP_S):
    """(start samples, window length). A record shorter than two windows is read as three half-length windows,
    half overlapping (so a tone's steadiness can still be judged, at a coarser resolution); one shorter than two
    seconds as one window."""
    w = int(round(win_s * fs))
    if n < 2 * w:
        if n < 2 * fs:
            return [0], n
        w = n // 2
        return [0, w // 2, n - w], w
    return list(range(0, n - w + 1, int(round(hop_s * fs)))), w


def excess(seg, fs=FS, top=BAND[1]):
    """(frequencies, the periodogram in dB, its excess in dB over the running median of MEDIAN_HZ either side),
    up to a little past `top`."""
    seg = np.asarray(seg, float)
    n = len(seg)
    P = np.abs(np.fft.rfft((seg - seg.mean()) * np.hanning(n))) ** 2
    f = np.fft.rfftfreq(n, 1 / fs)
    keep = f <= top + 2 * MEDIAN_HZ
    f, P = f[keep], P[keep]
    L = 10 * np.log10(P + 1e-30)
    size = max(3, int(round(2 * MEDIAN_HZ / (f[1] - f[0]))) | 1)
    return f, L, L - ndimage.median_filter(L, size=size, mode="nearest")


def _peaks(f, L, ex, band=BAND, above=EXCESS_DB):
    """[(hz refined between bins, excess dB)] of the local maxima standing `above` in `band`."""
    df = f[1] - f[0]
    half = max(1, int(round(0.5 / df)))        # a Hann window's main lobe: wider, and a weaker tone 1 Hz from a strong
                                               # one is lost (PR36's codec line at 101.37 hid a tone at 102.3)
    out = []
    for i in np.flatnonzero((f >= band[0]) & (f <= band[1]) & (ex > above)):
        lo, hi = max(0, i - half), min(len(ex), i + half + 1)
        if ex[i] < ex[lo:hi].max() or i == 0 or i == len(L) - 1:
            continue
        a, b, c = L[i - 1], L[i], L[i + 1]
        d = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
        out.append((float(f[i] + np.clip(d, -0.5, 0.5) * df), float(ex[i])))
    return out


def lines(x, fs=FS, band=BAND, above=EXCESS_DB, win_s=WIN_S, hop_s=HOP_S):
    """The steady tones of a record: ([{hz, hz_sd, excess_db, windows, share, steady}] strongest first, the number of
    windows read, the frequency resolution, and every window's peaks of COMPANION_DB or more as (hz, dB, window) --
    what `companion` looks in). A tone is a peak `above` the local median found at the same frequency (SAME_HZ) in
    STEADY_SHARE of the windows; silent windows are left out."""
    x = np.asarray(x, float)
    starts, w = windows(len(x), fs, win_s, hop_s)
    found, weak, used = [], [], 0
    for k, s in enumerate(starts):
        seg = x[s:s + w]
        if not len(seg) or np.max(np.abs(seg)) < 10 ** (SILENT_DBFS / 20):
            continue
        f, L, ex = excess(seg, fs, band[1])
        pk = [(hz, e, k) for hz, e in _peaks(f, L, ex, band, min(above, COMPANION_DB))]
        weak += pk
        found += [p for p in pk if p[1] > above]
        used += 1
    groups, cur = [], []
    for p in sorted(found):
        if cur and p[0] - cur[-1][0] > SAME_HZ:
            groups.append(cur)
            cur = []
        cur.append(p)
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        best = {}
        for hz, e, k in g:                        # one peak a window: its strongest
            if k not in best or e > best[k][1]:
                best[k] = (hz, e)
        hzs = np.array([v[0] for v in best.values()])
        exs = np.array([v[1] for v in best.values()])
        share = len(best) / used if used else 0.0
        if used > 1 and share < STEADY_SHARE:
            continue
        hz = float(np.median(hzs))
        sd = float(np.std(hzs)) if len(hzs) > 1 else None
        out.append(dict(hz=round(hz, 3), hz_sd=None if sd is None else round(sd, 3), excess_db=round(float(np.median(exs)), 1),
                        windows=len(best), share=round(share, 2),
                        steady=sd is None or sd <= max(0.15, STEADY_SD * hz)))
    out.sort(key=lambda d: -d["excess_db"])
    return out, used, 1.0 / (min(w, len(x)) / fs) if len(x) else None, weak


# ---- what the lines are -------------------------------------------------------------------------------
def _fit_f0(members):
    """The fundamental that fits [(k, hz, weight)] best: sum k hz w / sum k^2 w."""
    num = sum(k * hz * w for k, hz, w in members)
    den = sum(k * k * w for k, _, w in members)
    return num / den


def _held(L, rel=SUPPLY_SD):
    """A line steady enough to be a supply's: its spread across windows (None when read in one) within rel."""
    return L["hz_sd"] is None or L["hz_sd"] <= max(0.06, rel * L["hz"])


def _supply(ls, nominal, kmax, lo, hi, tol=SUPPLY_TOL):
    """The best harmonic series on a fundamental in [lo, hi] (a supply's): (f0, [(k, line)]) or None. Candidates
    are each line over k; a member is within tol of k f0 and holds its frequency (`_held`)."""
    ls = [L for L in ls if _held(L)]
    best = None
    for L in ls:
        for k in range(1, kmax + 1):
            f0 = L["hz"] / k
            if not lo <= f0 <= hi:
                continue
            byk = {}
            for M in ls:
                j = int(round(M["hz"] / f0))
                if 1 <= j <= kmax and abs(M["hz"] - j * f0) <= max(SUPPLY_FLOOR, tol * M["hz"]):
                    if j not in byk or M["excess_db"] > byk[j]["excess_db"]:
                        byk[j] = M                      # one line a harmonic (PR-017: two lines both "x4")
            mem = sorted(byk.items())
            ks = [j for j, _ in mem]
            # a supply is heard low down: a harmonic at k <= SUPPLY_LOW and two at k <= SUPPLY_LOW_N_K, or its
            # fundamental alone (judged by the caller); chance fits among many lines sit high (Puerto Rico's "50.43 Hz
            # mains" at x5, 15, 22, 30, 33; PR-017's at x26, 27)
            ok = ks == [1] or (min(ks or [99]) <= SUPPLY_LOW and sum(k <= SUPPLY_LOW_N_K for k in ks) >= 2)
            score = (len(ks), sum(M["excess_db"] for _, M in mem))
            if mem and ok and (best is None or score > best[0]):
                best = (score, f0, mem)
    if best is None:
        return None
    _, f0, mem = best
    f0 = _fit_f0([(j, M["hz"], M["excess_db"]) for j, M in mem])
    return f0, sorted(mem, key=lambda m: m[0])


def _series(ls, tol=SERIES_TOL, kmax=SERIES_K, nmin=SERIES_MIN, lo=SERIES_LO, hi=500.0):
    """Harmonic series among `ls`, greedily: [(F, [(k, line)])], each the fundamental explaining most lines, the
    largest such F where several explain the same ones (so 67.75 and not 33.875), and needing a member at k <= 2."""
    left = list(ls)
    out = []
    while len(left) >= nmin:
        best = None
        for L in left:
            for k in range(1, 5):
                F = L["hz"] / k
                if not lo <= F <= hi:
                    continue
                byk = {}
                for M in left:
                    j = int(round(M["hz"] / F))
                    if 1 <= j <= kmax and abs(M["hz"] - j * F) <= max(0.25, tol * M["hz"]):
                        if j not in byk or M["excess_db"] > byk[j]["excess_db"]:
                            byk[j] = M                  # one line a harmonic: its strongest
                mem = sorted(byk.items())
                ks = set(byk)
                if len([j for j in ks if j <= SERIES_LOW]) < nmin or min(ks) > 2:
                    continue
                score = (len(ks), F)
                if best is None or score > best[0]:
                    best = (score, F, mem)
        if best is None:
            break
        _, F, mem = best
        F = _fit_f0([(j, M["hz"], M["excess_db"]) for j, M in mem])
        out.append((F, sorted(mem, key=lambda m: m[0])))
        taken = {id(M) for _, M in mem}
        left = [M for M in left if id(M) not in taken]
    return out


def _on(hz, g):
    """A line at hz sits on the comb of spacing g (DENSE_TOL)."""
    j = round(hz / g)
    return j >= 1 and abs(hz - j * g) <= max(DENSE_TOL[0], DENSE_TOL[1] * hz)


BUS_COMB_P = 1e-3     # a "400-Hz supply" whose lines sit on a denser comb holding so many more of the record's lines that
                      # accident gives it this seldom (counted over the spacings tried) is that comb's members, not a
                      # supply: a T-6 cockpit's propeller (DVIDS 568694: 133.4 Hz, its shaft orders on 33.36 Hz) put x3
                      # (400.26 Hz) and x6 where a bus's x1 and x2 would be, read as "an aircraft's 400-Hz power" ...
BUS_COMB_HELD = 0.5   # ... unless that comb's members over CRYSTAL_HZ are held as a crystal holds them (at least this share):
                      # then it is the supply's own family (FLIR's quarter of its bus, PR106's and PR111's half)


def _bus_comb(f0, members_hz, free, mmax=16, gmin=2.5):
    """The denser comb a possible 400-Hz supply's lines are members of (`free`: the record's lines not yet claimed, the
    supply's among them): a spacing f0 / m (m = 2..mmax) on which DENSE_MORE more lines than the supply's sit (DENSE_TOL),
    two of them under f0, so many that the record's own lines fall there by accident under BUS_COMB_P (each other line
    within its tolerance of some multiple, 2 tol / g, Poisson, times the spacings tried), and not held as a crystal
    (BUS_COMB_HELD). {g, m, lines, under, chance} or None. `_denser_comb` (the mains') also asks half the comb's places
    under f0 to be filled; a propeller's shaft orders fill few (568694: x1, x2, x4, x8 of twelve), so the chance stands
    in for that."""
    tried = [m for m in range(2, mmax + 1) if f0 / m >= gmin]
    best = None
    for m in tried:
        g = f0 / m
        on = [L for L in free if _on(L["hz"], g)]
        if not all(any(abs(L["hz"] - h) <= 1e-6 for L in on) for h in members_hz):
            continue
        others = [L for L in free if not any(abs(L["hz"] - h) <= 1e-6 for h in members_hz)]
        k = sum(1 for L in others if _on(L["hz"], g))
        under = {round(L["hz"] / g) for L in on if L["hz"] < f0 - g / 2}
        if len(on) < len(members_hz) + DENSE_MORE or len(under) < 2:
            continue
        lam = sum(min(1.0, 2 * max(DENSE_TOL[0], DENSE_TOL[1] * L["hz"]) / g) for L in others)
        chance = min(1.0, len(tried) * _poisson_tail(k, lam))
        hi = [L for L in on if L["hz"] >= CRYSTAL_HZ and L.get("hz_sd") is not None]
        held = bool(hi) and sum(_crystal(L) for L in hi) >= BUS_COMB_HELD * len(hi)
        if chance <= BUS_COMB_P and not held and (best is None or chance < best["chance"]):
            best = dict(g=round(g, 4), m=m, lines=len(on), under=len(under), chance=float(f"{chance:.3g}"))
    return best


def _denser_comb(f0, n_members, ls, mmax=16, gmin=2.5, free=None):
    """A comb of spacing f0 / m (m = 2..mmax) that explains DENSE_MORE more of the free lines than a supply on f0 does,
    with half its places under f0 (in the band, two at least) filled, where a supply makes no line: {g, m, lines, under,
    slots} or None. (Without the half, a line-rich tape -- Apollo 14's -- finds some sparse comb under its hum.) A rotor's comb read as mains with
    sidebands (the MV-22's 16.6 Hz x3 = 49.8 Hz, the CH-47's shaft orders on 3.75 Hz with 60 = x16) is the comb's."""
    free = [L["hz"] for L in ls if L["is"] is None] if free is None else free
    best = None
    for m in range(2, mmax + 1):
        g = f0 / m
        if g < gmin:
            break
        on = [h for h in free if _on(h, g)]
        under = {round(h / g) for h in on if h < f0 - g / 2}
        slots = [j for j in range(1, m) if j * g >= BAND[0]]          # the comb's places under f0, in the band
        if (len(on) >= n_members + DENSE_MORE and len(under) >= 2 and len(under) >= len(slots) / 2
                and (best is None or len(on) > best["lines"])):
            best = dict(g=round(g, 4), m=m, lines=len(on), under=len(under), slots=len(slots))
    return best


FRAMED_J = 3          # sidebands +- j x the frame rate, j <= this
FRAMED_MIN = 5        # lines a family's framed products need ...
FRAMED_P = 1e-4       # ... and so many that the record's own line density gives them this seldom (Poisson)


def _framed(ls, fams):
    """A clock or supply heard through the video's frame rate: unexplained lines at k F +- j fr (j = 1..FRAMED_J), F a
    clock or supply found, fr the frame rate heard, so many that the lines' own density would put them there with a
    chance under FRAMED_P. AARO's FLIR1 (2004): 29 of its 31 lines left unexplained lie at k x 42.667 +- j x 29.968 Hz
    (0.4 expected by chance), a digital signal repeated or gated once a frame; one of them, 401.270 Hz = 2 x 170.667 +
    2 x 29.968, had been read as a second 400-Hz supply. [{f0_hz, frame_hz, of, members: [{k, j, hz}], chance, label}]."""
    from scipy.stats import poisson
    fr = (fams.get("frame") or {}).get("hz")
    if not fr:
        return []
    bases = [(f"the family on {c['f0_hz']:.3f} Hz", c["f0_hz"]) for c in fams.get("clocks", [])]   # (named by its
    # frequency: the full-resolution step may yet call it an electronic clock)
    for key, what in (("bus", "the 400-Hz power"), ("mains", "the mains")):
        if (fams.get(key) or {}).get("f0_hz"):
            bases.append((what, fams[key]["f0_hz"]))
    out = []
    for label, F in bases:
        free = [L for L in ls if L["is"] is None]
        if not free:
            break
        tol = lambda h: max(CLOCK_HZ * 2, SUPPLY_TOL * h)
        preds = sorted({(k, s * j): k * F + s * j * fr for k in range(1, int(BAND[1] / F) + 2)
                        for j in range(1, FRAMED_J + 1) for s in (1, -1)}.items(), key=lambda kv: kv[1])
        preds = [(kj, h) for kj, h in preds if BAND[0] <= h <= BAND[1]]
        mem = []
        for L in free:
            hit = next(((kj, h) for kj, h in preds if abs(L["hz"] - h) <= tol(L["hz"])), None)
            if hit:
                mem.append((hit[0], L))
        if len(mem) < FRAMED_MIN:
            continue
        # the expected count: each free line falls in the predictions' windows with the share of the band they cover
        cover = min(1.0, sum(2 * tol(h) for _, h in preds) / (BAND[1] - BAND[0]))
        chance = float(poisson.sf(len(mem) - 1, len(free) * cover))
        if chance > FRAMED_P:
            continue
        lab = f"{label}, heard through the frame rate (+- j x {fr:.3f} Hz)"
        out.append(dict(f0_hz=F, frame_hz=fr, of=label, chance=chance, label=lab,
                        members=[dict(k=k, j=j, hz=L["hz"]) for (k, j), L in mem], _lines=[L for _, L in mem]))
    return out


def _finer_comb_above(F, blades, ls, peaks, nwin, mmax=16, need=4):
    """A comb of spacing g = F / m (m = 2..mmax, m not dividing the propeller's blade count: its own shaft orders are no
    other machine's) with `need` of its places between F and 4 F, off F's own harmonics, standing -- as a line or as a
    peak in COMPANION_SHARE of the windows: {g, m, places}. A rotor's comb heard through a phone keeps its members over the
    phone's low cut and loses those under it: a CH-47's x6 (67.5 Hz) then stands alone, a lone line at a T56's blade-pass,
    with its 13th to 16th harmonics (146-180 Hz) over it (and a ~549-Hz line of its own at 8.13 x 67.5)."""
    for m in range(2, mmax + 1):
        if blades % m == 0:
            continue
        g = F / m
        if g < 2.5:
            break
        places = [j * g for j in range(m + 1, 4 * m) if j % m]
        def stands(q):
            tol = max(DENSE_TOL[0], DENSE_TOL[1] * q)
            if any(abs(L["hz"] - q) <= tol for L in ls):
                return True
            if not nwin:
                return False
            return len({w for hz, e, w in peaks if abs(hz - q) <= tol}) / nwin >= COMPANION_SHARE
        n = sum(stands(q) for q in places)
        if n < need:
            continue
        # against the record's own density: the same places on spacings 2-8 % off g (a line-rich track -- PR106's 29 lines
        # -- put 4 lines on a comb of 12.77 Hz under a planted C-130J's 102.1 by chance, round r3)
        null = [sum(stands(j * g * (1 + d)) for j in range(m + 1, 4 * m) if j % m)
                for d in np.r_[np.arange(-0.08, -0.019, 0.004), np.arange(0.02, 0.081, 0.004)]]
        if n >= 2 + float(np.percentile(null, 95)):
            return dict(g=round(g, 4), m=m, places=n, null95=float(np.percentile(null, 95)))
    return None


# ---- an electronic clock ------------------------------------------------------------------------------------
def _crystal(L):
    """A line over CRYSTAL_HZ held across the windows to CRYSTAL_PPM: as a crystal holds it, not as a governor does.
    A line read in one window has no spread, and is not judged."""
    return (L["hz"] >= CRYSTAL_HZ and L.get("hz_sd") is not None
            and L["hz_sd"] <= CRYSTAL_PPM * 1e-6 * L["hz"])


def _clock_tol(hz):
    return max(CLOCK_HZ, CLOCK_REL * hz)


def _fit_through_origin(pairs):
    """(F, its standard error) of hz = k F over [(k, hz)], unweighted."""
    k = np.array([p[0] for p in pairs], float)
    h = np.array([p[1] for p in pairs], float)
    F = float(np.sum(k * h) / np.sum(k * k))
    r = h - k * F
    sd = float(np.sqrt(np.sum(r * r) / max(1, len(k) - 1))) if len(k) > 1 else 0.0
    return F, max(sd / float(np.sqrt(np.sum(k * k))), 1e-7 * F)


def clock_named(F, sigma):
    """A fundamental read as a round clock divided down, C / n for C in CLOCK_BASES (each also pulled down by 1.001):
    {fraction, hz, period_ms, pulled_down, chance} for the simplest that lies within 3 sigma or NOMINAL_PPM of F (a real
    crystal runs tens of ppm from its nominal), or None. `chance` is how often a fundamental lands that close to some
    C / n by accident: near 19.6 Hz the 10000/n lie 0.038 Hz apart, and 100 ppm is 0.002 Hz, so a match there is weak
    evidence (chance about 0.3 over both bases and both speeds); near 256 Hz they lie 6.6 Hz apart, and a match is strong."""
    tol = max(3 * sigma, NOMINAL_PPM * 1e-6 * F)
    chance, cands = 0.0, []
    for C in CLOCK_BASES:
        for pull in (1.0, 1.001):
            eff = C / pull
            chance += min(1.0, 2 * tol / (F * F / eff))
            n = int(round(eff / F))
            if n >= 1 and abs(F - eff / n) <= tol:
                fr = Fraction(int(C), n)
                cands.append((fr.numerator + fr.denominator, pull, fr))
    if not cands:
        return None
    _, pull, fr = min(cands, key=lambda c: c[0])
    hz = float(fr) / pull
    return dict(fraction=f"{fr.numerator}/{fr.denominator}" if fr.denominator != 1 else f"{fr.numerator}",
                pulled_down=pull != 1.0, hz=round(hz, 6), period_ms=round(1000.0 / hz, 4), chance=round(min(1.0, chance), 4))


def clock_related(F, sigma, known):
    """F as a small fraction p/q (p, q <= 4, not 1/1) of a clock already found ([(name, hz)]): [(name, "half", ...)]."""
    words = {(1, 2): "half", (1, 3): "a third of", (1, 4): "a quarter of", (2, 1): "twice", (3, 1): "three times",
             (4, 1): "four times", (2, 3): "two thirds of", (3, 2): "three halves of", (3, 4): "three quarters of",
             (4, 3): "four thirds of"}
    out = []
    for name, hz in known:
        for (p, q), w in words.items():
            if abs(F - hz * p / q) <= max(3 * sigma, 5e-5 * F):
                out.append(dict(of=name, p=p, q=q, said=f"{w} {name}"))
    return out


def clock_signs(c, got=None, lines_hz=()):
    """The marks of an electronic clock a turning machine does not make, for a family `c` (its comb at full resolution
    `got`, where read): no_low, odd_only, long, round, locked (see LONG_K and the note above it)."""
    ks = got["ks"] if got else [m["k"] for m in c["members"]]
    if len(ks) >= 6 and sum(k % 2 == 0 for k in ks) >= 0.8 * len(ks):
        ks = [k // 2 for k in ks if k % 2 == 0]       # nearly all even: a comb on twice the spacing, read as that
    held = bool(got) and got["held"]
    signs = []
    F = c["f0_hz"]
    heard_low = any(abs(L - k * F) <= max(0.3, 0.003 * L) for L in (lines_hz or ()) for k in (1, 2))
    if held and min(ks) >= 3 and not heard_low:
        signs.append("no_low")
    if len(ks) >= 4 and all(k % 2 for k in ks):
        signs.append("odd_only")
    if held and max(ks) >= LONG_K and len(ks) >= LONG_N:
        signs.append("long")
    if (c.get("named") or {}).get("chance", 1.0) <= ROUND_CHANCE:
        signs.append("round")
    if c.get("related"):
        signs.append("locked")
    return signs


def clock_kind(signs, related=()):
    """'video' (locked to the video's frame rate: its sync), 'power' (to a supply: the 400-Hz power or the mains),
    'electronic' (another mark), or 'steady' (held, but nothing a turning machine could not do as well)."""
    of = {r["of"] for r in related}
    if "the video's frame rate" in of:
        return "video"
    if of & {"the 400-Hz power", "the mains"}:
        return "power"
    return "electronic" if set(signs) - {"locked"} else "steady"


def clock_label(c):
    """What a clock family's lines are called, by its kind."""
    F = c["f0_hz"]
    return {"video": f"the video's own timing, on {F:.3f} Hz", "power": f"locked to the power supply, on {F:.3f} Hz",
            "electronic": f"an electronic clock on {F:.3f} Hz"}.get(c.get("kind"), f"a steady family on {F:.3f} Hz")


def _clock_families(ls, known=()):
    """Families of unexplained lines locked to one clock and held as a crystal holds them: each a fundamental F
    (CLOCK_RANGE) with CLOCK_MIN members within CLOCK_REL of k F, CLOCK_MIN_HELD of them over CRYSTAL_HZ and `_crystal`,
    no member over CRYSTAL_HZ that wanders, and so many members that accident cannot account for them: the chance of
    the rest falling on the family given its first (a Poisson count against each other line's 2 tol / F), times the
    families tried, at most CLOCK_P. Greedily, the least likely by accident first. They are not low harmonics' sums:
    a comb from an electronic period need not start at its fundamental (PR166's 10000/39 Hz is heard from x5)."""
    from scipy.stats import poisson
    out = []
    while True:
        free = [L for L in ls if L["is"] is None and L["steady"]]
        seeds = [L for L in free if _crystal(L)]
        if len(seeds) < CLOCK_MIN_HELD:
            break
        tried, best = 0, None
        for S in seeds:
            for k in range(1, int(S["hz"] // CLOCK_RANGE[0]) + 1):
                F = S["hz"] / k
                if F > CLOCK_RANGE[1]:
                    continue
                tried += 1
                mem = {}
                for L in free:
                    j = int(round(L["hz"] / F))
                    if j < 1 or abs(L["hz"] - j * F) > _clock_tol(L["hz"]):
                        continue
                    if L["hz"] >= CRYSTAL_HZ and not _crystal(L):
                        mem = None                  # a wandering line where the clock would be: not a crystal's family
                        break
                    if j not in mem or L["excess_db"] > mem[j]["excess_db"]:
                        mem[j] = L
                if not mem or len(mem) < CLOCK_MIN or sum(_crystal(L) for L in mem.values()) < CLOCK_MIN_HELD:
                    continue
                lam = sum(min(1.0, 2 * _clock_tol(L["hz"]) / F) for L in free if L is not S)
                p1 = float(poisson.sf(len(mem) - 2, lam))       # P(at least len(mem) - 1 others by accident)
                if best is None or (p1, -F) < (best[0], -best[1]):
                    best = (p1, F, mem)
        if best is None:
            break
        p1, F, mem = best
        p = min(1.0, p1 * tried)
        if p > CLOCK_P:
            break
        F, sig = _fit_through_origin([(j, L["hz"]) for j, L in mem.items()])
        held = [L for L in mem.values() if _crystal(L)]
        fam = dict(f0_hz=round(F, 5), sigma_hz=round(sig, 6), source="lines",
                   members=[dict(k=j, hz=L["hz"], ppm=None if L.get("hz_sd") is None else round(1e6 * L["hz_sd"] / L["hz"], 1))
                            for j, L in sorted(mem.items())],
                   held_ppm=round(float(np.median([1e6 * L["hz_sd"] / L["hz"] for L in held])), 1),
                   odd_only=len(mem) >= 3 and all(j % 2 for j in mem), chance=float(f"{p:.3g}"), tried=tried,
                   named=clock_named(F, sig), related=clock_related(F, sig, known))
        fam["signs"] = clock_signs(fam)
        fam["kind"] = clock_kind(fam["signs"], fam["related"])
        fam["label"] = clock_label(fam)
        out.append(fam)
        for L in mem.values():
            L["is"] = fam["label"]
    return out


def _padded(xw, fs, pad=4):
    """(frequencies, dB) of a windowed piece, zero-padded `pad` times: bins of 1 / (pad T)."""
    n = len(xw) * pad
    P = np.abs(np.fft.rfft(xw, n)) ** 2
    return np.fft.rfftfreq(n, 1 / fs), 10 * np.log10(P + 1e-30)


def _comb_piece(f, L, T, F, sig, top=COMB_TOP):
    """A family on F followed at full resolution through one piece's padded spectrum, out to `top`: its members
    {k: (hz, dB over the surroundings, width as a share of a steady tone's, the share of the power near it in its main
    lobe)} where a peak stands COMB_DB out within
    the family's tolerance of k F (half a bin, or 4 sigma k), and F and sigma refitted as k grows (to 8, 32, 128, all)."""
    res, df = 1.0 / T, f[1] - f[0]
    one = 1.44 * res                                   # a steady tone's -3 dB width under a Hann window
    mem = {}
    for kmax in (8, 32, 128, 10 ** 6):
        for k in range(1, min(kmax, int(top / F)) + 1):
            c = k * F
            tol = max(res / 2, 4 * sig * k)
            i0, i1 = np.searchsorted(f, c - tol), np.searchsorted(f, c + tol)
            if i1 <= i0:
                continue
            j = i0 + int(np.argmax(L[i0:i1 + 1]))
            if j <= 0 or j >= len(L) - 1 or L[j] < L[j - 1] or L[j] < L[j + 1]:
                continue
            near = max(6 * res, COMB_NEAR * c)
            bw = max(2.0, 20 * res, 3 * near)
            b0, b1 = np.searchsorted(f, c - bw), np.searchsorted(f, c + bw)
            bg = np.r_[L[b0:max(b0, j - int(near / df))], L[min(b1, j + int(near / df)):b1]]
            if len(bg) < 8:
                continue
            floor = float(np.median(bg))
            ex = L[j] - floor
            if ex < COMB_DB:
                continue
            # the share of the power near the member that sits in its main lobe, the noise taken off
            n0, n1 = np.searchsorted(f, f[j] - near), np.searchsorted(f, f[j] + near)
            m0, m1 = np.searchsorted(f, f[j] - 1.5 * res), np.searchsorted(f, f[j] + 1.5 * res)
            Pn, nz = 10 ** (L[n0:n1] / 10), 10 ** (floor / 10)
            conc = float(np.sum(np.maximum(10 ** (L[m0:m1] / 10) - nz, 0)) / max(np.sum(np.maximum(Pn - nz, 0)), 1e-30))
            a, b, cc = L[j - 1], L[j], L[j + 1]
            d = 0.5 * (a - cc) / (a - 2 * b + cc) if (a - 2 * b + cc) != 0 else 0.0
            lo = j
            while lo > 0 and L[lo] > L[j] - 3:
                lo -= 1
            hi = j
            while hi < len(L) - 1 and L[hi] > L[j] - 3:
                hi += 1
            mem[k] = (float(f[j] + np.clip(d, -0.5, 0.5) * df), round(float(ex), 1), round((hi - lo) * df / one, 2), round(conc, 3))
        if len(mem) >= 2:
            F, s = _fit_through_origin([(k, v[0]) for k, v in mem.items()])
            sig = max(s, res / 50 / max(mem))
        if kmax >= int(top / F):
            break
    return F, sig, mem


def comb(pieces, F, sig, top=COMB_TOP):
    """A family on F at full resolution, over the record's pieces [(f, dB, T)]: {f0_hz, sigma_hz, members, held_hi,
    held_ppm_fit, pieces, resolution_hz}. A member counts where most pieces find it; `held_hi` counts members over
    CRYSTAL_HZ no wider than COMB_WIDTH steady tones and holding COMB_CONC of the power near them; `held` where at least
    COMB_HELD are over CRYSTAL_HZ and, at their median, they do both -- a wandering shaft's high harmonics smear or break
    into sidebands, a crystal's stay one tone wide."""
    per = [_comb_piece(f, L, T, F, sig, top) for f, L, T in pieces]
    need = max(1, (len(per) + 1) // 2)
    ks = {}
    for _, _, mem in per:
        for k, v in mem.items():
            ks.setdefault(k, []).append(v)
    mem = {k: tuple(float(np.median([v[i] for v in vs])) for i in range(4)) for k, vs in ks.items() if len(vs) >= need}
    if len(mem) < 2:
        return None
    F, s = _fit_through_origin([(k, v[0]) for k, v in mem.items()])
    hi = {k: v for k, v in mem.items() if v[0] >= CRYSTAL_HZ}
    narrow = [k for k, v in hi.items() if v[2] <= COMB_WIDTH and v[3] >= COMB_CONC]
    conc = float(np.median([v[3] for v in hi.values()])) if hi else None
    width = float(np.median([v[2] for v in hi.values()])) if hi else None
    fit_ppm = (float(np.sqrt(np.mean([((v[0] - k * F) / (k * F)) ** 2 for k, v in hi.items()]))) * 1e6) if hi else None
    return dict(f0_hz=round(F, 6), sigma_hz=round(max(s, min(p[1] for p in per)), 7), members=len(mem),
                top_k=max(mem), top_hz=round(mem[max(mem)][0], 2), held_hi=len(narrow), over=len(hi),
                concentration=None if conc is None else round(conc, 3), width=None if width is None else round(width, 2),
                held=len(hi) >= COMB_HELD and conc >= COMB_CONC and width <= COMB_WIDTH,
                fit_ppm=None if fit_ppm is None else round(fit_ppm, 1), pieces=len(per),
                resolution_hz=round(1.0 / pieces[0][2], 4),
                ks=sorted(mem))


def _rates(fps):
    """The frame rates a video tagged `fps` may really run at: the tag, and its NTSC twin (30 <-> 30/1.001)."""
    out = [fps]
    n = round(fps)
    if abs(fps - n) < 0.001 and n:
        out.append(n / 1.001)
    elif abs(fps * 1.001 - round(fps * 1.001)) < 0.001:
        out.append(round(fps * 1.001))
    return out


def _frame_comb(ls, fps):
    """The video's frame rate heard in its sound: a line at the rate itself (k = 1), its harmonics, and the comb they
    make to FRAME_K, fitted from the lines themselves (a tag of 30 on an NTSC chain's 29.97: FLIR, PR113). Its 2nd
    harmonic is the NTSC field rate, 59.94, which a 4-s window cannot tell from 60-Hz mains. {fps, hz, ntsc, field_hz,
    members} or None."""
    free = [L for L in ls if L["is"] is None]
    best = None
    for rate in _rates(fps):
        k1 = [L for L in free if abs(L["hz"] - rate) <= FRAME_TOL]
        if not k1:
            continue
        L1 = max(k1, key=lambda L: L["excess_db"])
        fr, mem = L1["hz"], {1: L1}
        for kmax, tol in ((4, None), (8, None), (16, FRAME_REL), (32, FRAME_REL), (64, FRAME_REL), (FRAME_K, FRAME_REL)):
            for L in free:
                j = int(round(L["hz"] / fr))
                if not 1 <= j <= kmax or (j in mem and mem[j] is not L and mem[j]["excess_db"] >= L["excess_db"]):
                    continue
                lim = FRAME_TOL if tol is None or j <= 8 else max(FRAME_TOL / 2, tol * L["hz"])
                if abs(L["hz"] - j * fr) <= lim and (j <= 8 or _held(L)):
                    mem[j] = L
            fr = _fit_f0([(j, L["hz"], L["excess_db"]) for j, L in mem.items()])
        if best is None or len(mem) > len(best[1]):
            best = (fr, mem)
    if best is None:
        return None
    fr, mem = best
    ntsc = abs(fr * 1.001 - round(fr * 1.001)) < abs(fr - round(fr))
    return dict(fps=round(fps, 4), hz=round(fr, 4), ntsc=ntsc, field_hz=round(2 * fr, 4) if 2 in mem else None,
                members=[dict(k=k, hz=L["hz"]) for k, L in sorted(mem.items())], _lines=list(mem.values()))


PLATFORMS = ("aircraft", "boat", "car", "hand")
# What a 400-Hz supply is on each recording platform (None: not given). Only an aircraft's bus is held to MIL-STD-704's
# 393-407 Hz and so is a clock; an inverter or a generator on a boat or in a vehicle runs at 400 Hz too, held to nothing
# public. Clip W (filmed from a boat; 2026-10-28): an agent's run read the lines of its diesel and its supply as "an
# aircraft's 400-Hz power" with "tape-transport sidebands" and "a propeller".
SUPPLY = {"aircraft": "an aircraft's 400-Hz power",
          "boat": "a 400-Hz supply (on a boat: an inverter's or a generator's; an aircraft's bus runs at 400 Hz too)",
          "car": "a 400-Hz supply (in a vehicle: an inverter's or a charger's; an aircraft's bus runs at 400 Hz too)",
          "hand": "a 400-Hz supply (an inverter's or a charger's near the microphone; an aircraft's bus runs at 400 Hz too)",
          None: "a 400-Hz supply (an aircraft's bus, or an inverter's or a generator's on a boat or in a vehicle: "
                "--platform says which)"}
# what turns steadily on each platform, before any airframe is matched
TURNING = {"aircraft": "a propeller, rotor, fan or pump",
           "boat": "on a boat, most likely its own engine or its shaft",
           "car": "in a vehicle, most likely its own engine",
           "hand": "a fan, a pump or an engine near the microphone",
           None: "a propeller, rotor, fan, pump or engine -- or a steady call, as insects and frogs hold one: the recording "
                 "platform is not given (--platform)"}
ENGINE_CYLINDERS = (3, 4, 6, 8)


def engine_speeds(f0):
    """What a harmonic series on f0 can be as a piston engine's firing: a four-stroke fires each cylinder every second
    turn, so its firing rate is cylinders x rpm / 120 (a boat's diesel at 33.76 Hz: 4 cylinders at 1013 rpm, 6 at 675,
    8 at 506 -- clip W); a two-stroke fires every turn, cylinders x rpm / 60. The series cannot tell the cylinder
    count, any more than it tells a propeller's blades (`propeller`)."""
    return dict(four_stroke=[dict(cylinders=c, rpm=round(120 * f0 / c, 1)) for c in ENGINE_CYLINDERS],
                two_stroke=[dict(cylinders=c, rpm=round(60 * f0 / c, 1)) for c in ENGINE_CYLINDERS])


def engine_said(e):
    """"4 cylinders at 1013 rpm, 6 cylinders at 675 rpm, 8 cylinders at 506 rpm (a four-stroke; a two-stroke at half those)"."""
    return (", ".join(f"{q['cylinders']} cylinders at {q['rpm']:.0f} rpm" for q in e["four_stroke"] if q["cylinders"] in (4, 6, 8))
            + " (a four-stroke; a two-stroke at half those)")


def platform_of(path):
    """The recording platform where none is given: an aircraft for a video the catalog knows (PURSUE's sensor videos
    are flown), else not given, and the wording then names both readings."""
    try:
        from . import catalog as _catalog
        return "aircraft" if _catalog.active().by_path(Path(path)) else None
    except Exception:
        return None


def _poisson_tail(n, lam):
    """P(N >= n) for N Poisson with mean lam."""
    from scipy.stats import poisson
    return float(poisson.sf(n - 1, lam))


TONE_COMB_HZ = 0.3     # a second tone within this of a multiple of another comb read in the record is that comb's: the
                       # search's tolerance (`on_other` in `airframe_search`) without its share of the frequency -- the
                       # search predicts the tone's place from a fundamental it knows to 0.05 %, the lines read the tone
                       # itself (a line that IS a clock's member was read up to 0.13 Hz from its place) -- at 0.55 Hz an
                       # MV-22's 1,099-Hz tone was given to the 11th of PR107's own 99.9-Hz series half a hertz away
TONE_COMB_CHANCE = 0.05   # ... of a comb whose multiples lie far enough apart: a tone falls within the tolerance of one
                       # of them by chance in twice the tolerance over the fundamental of the places it could take, and a
                       # comb that would claim more than this share of them claims none (under 12 Hz at 0.3 Hz)
TONE_COMB_LINE_HZ = 0.03  # ... as far up as its fundamental places a multiple within the tolerance: the order times the
                       # fundamental's uncertainty (the members' scatter about the fit, no member taken as read better
                       # than this; a clock's own sigma) ...
TONE_COMB_REACH = 2    # ... and no further than this many times the highest member read: a comb heard to its 16th is
                       # extended to its 32nd (the background clip's series, read to x16, holds the tone at x21); PR166's
                       # 19.6-Hz series, read to x4, had claimed a planted MV-22's 921-Hz tone as its 47th


def _comb_sigma(c):
    """The uncertainty of a comb's fundamental (Hz): a clock's own `sigma_hz`; a series', from its members' scatter
    about k x f0 (each taken as read no better than TONE_COMB_LINE_HZ). None with no member."""
    if c.get("sigma_hz"):
        return float(c["sigma_hz"])
    ks = np.array([m["k"] for m in c.get("members", [])], float)
    hz = np.array([m["hz"] for m in c.get("members", [])], float)
    if not len(ks):
        return None
    s = float(np.sqrt(np.sum((hz - ks * c["f0_hz"]) ** 2) / max(len(ks) - 1, 1)))
    return max(s, TONE_COMB_LINE_HZ) / float(np.sqrt(np.sum(ks ** 2)))


def _tone_on_other_comb(a, F, tone_hz, fams):
    """Is the second tone heard for airframe `a` on blade-pass F a member of another comb of the record? {f0_hz, k,
    off_hz, kind} for the first series or clock of `fams` with a multiple k >= 2 within TONE_COMB_HZ of `tone_hz`,
    where that comb is not too dense to claim anything (TONE_COMB_CHANCE), reaches that far (its fundamental places the
    multiple within the tolerance, `_comb_sigma`, and k is at most TONE_COMB_REACH times its highest member read), and
    it is not the airframe's own: the
    comb on F itself (within 1 %, as the search holds), its shaft orders (F / m, m dividing the blade count), or a
    comb on one of the entry's own geared ratios (its tone's `family`, its `geared` tones: a CH-47's 691-Hz tone is the
    6th harmonic of its own 115-Hz series). A series on the tone itself (k = 1) is the tone's own harmonics. Else None."""
    tol = TONE_COMB_HZ
    own = list((a["companion"].get("family") or {}).get("ratios", ())) + [r for t in (a.get("geared") or {}).get("tones", ())
                                                                        for r in t["ratios"]]
    for kind in ("series", "clocks"):
        for c in fams.get(kind) or []:
            G = c.get("f0_hz")
            if not G or abs(G - F) <= 0.01 * F or 2 * tol / G > TONE_COMB_CHANCE:
                continue
            k = int(round(tone_hz / G))
            if k < 2 or abs(tone_hz - k * G) > tol:
                continue
            sg = _comb_sigma(c)
            if sg is None or k * sg > tol or k > TONE_COMB_REACH * max(q["k"] for q in c["members"]):
                continue
            m = int(round(F / G))
            if m >= 2 and a["blades"] % m == 0 and abs(F - m * G) <= max(0.25, SERIES_TOL * F):
                continue
            if any(abs(G / (r * F) - 1) <= 2 * COMPANION_TOL for r in own):
                continue
            return dict(f0_hz=round(G, 3), k=k, off_hz=round(tone_hz - k * G, 3), kind="series" if kind == "series" else "clock")
    return None


def families(ls, sample_rate=None, fps=None, peaks=(), nwin=0, platform=None):
    """Explain the lines, in order: the codec's frame families, the video's frame rate, a 400-Hz supply (an aircraft's
    bus, or on another `platform` an inverter's or a generator's: `SUPPLY`), the mains, then any other harmonic
    series. Each line gets `is` (the first family it belongs to) and `also` (others it fits). Returns {codec, frame,
    bus, mains, series} and the lines, labelled."""
    supply = SUPPLY.get(platform) or SUPPLY[None]
    for L in ls:
        L["is"], L["also"] = None, []

    def claim(L, label):
        if L["is"] is None:
            L["is"] = label
        elif label != L["is"] and label not in L["also"]:
            L["also"].append(label)

    fams = dict(codec=[], frame=None, bus=None, mains=None, series=[])
    cands = []
    for codec, frame in CODEC_FRAMES:
        for rate in CODEC_RATES:
            fr = rate / frame
            mem = [(int(round(L["hz"] / fr)), L) for L in ls
                   if 1 <= round(L["hz"] / fr) <= CODEC_K and abs(L["hz"] - round(L["hz"] / fr) * fr) <= CODEC_TOL]
            cands.append((len(mem), rate == sample_rate, codec, rate, fr, mem))
    taken = set()
    for _, own, codec, rate, fr, mem in sorted(cands, key=lambda c: (c[0], c[1]), reverse=True):
        mem = [(k, L) for k, L in mem if id(L) not in taken]       # a sub-rate's lines are a stronger family's
        if len(mem) < CODEC_MIN or sum(k <= CODEC_LOW for k, _ in mem) < CODEC_LOW_N:
            continue
        # and more than the record's lines would put on its comb by chance: each line within CODEC_TOL of a multiple
        # with chance 2 CODEC_TOL / fr (a machine's 65 lines on 7.65 Hz had made "MP3 frames at 44.1 kHz" of five)
        lam = sum(1 for L in ls if L["hz"] <= CODEC_K * fr) * 2 * CODEC_TOL / fr
        if not own and _poisson_tail(len(mem), lam) > CODEC_CHANCE / len(cands):
            continue
        label = f"{codec} frames at {rate / 1000:g} kHz"
        fams["codec"].append(dict(what=label, frame_hz=round(fr, 4), sample_rate=rate, this_files_rate=own,
                                  members=[dict(k=k, hz=L["hz"]) for k, L in sorted(mem, key=lambda m: m[0])]))
        for _, L in mem:
            claim(L, label)
            taken.add(id(L))
    fams["codec_cross"] = []
    for c in list(fams["codec"]):
        fr1 = c["frame_hz"]
        for codec, frame in CODEC_FRAMES:
            for rate in CODEC_RATES:
                fr2 = rate / frame
                if abs(fr2 - fr1) < 0.5 or any(abs(q["frame_hz"] - fr2) < 0.01 for q in fams["codec"]):
                    continue
                mem = []
                for L in ls:
                    if L["is"] is not None:
                        continue
                    for a in range(0, CROSS_A + 1):
                        hit = next(((a, b, sg) for b in range(1, CROSS_B + 1) for sg in (1, -1)
                                    if abs(L["hz"] - (a * fr1 + sg * b * fr2)) <= CODEC_TOL), None)
                        if hit:
                            mem.append((hit, L))
                            break
                own = [m for m in mem if m[0][0] == 0]
                if own and len(mem) >= CODEC_MIN:
                    label = f"{codec} frames at {rate / 1000:g} kHz, an earlier encode, mixed with {c['what']}"
                    fams["codec_cross"].append(dict(what=label, frame_hz=round(fr2, 4), sample_rate=rate, with_hz=fr1,
                                                    members=[dict(a=a, b=sg * b, hz=L["hz"]) for (a, b, sg), L in mem]))
                    for _, L in mem:
                        claim(L, label)
    if fps:
        comb = _frame_comb(ls, float(fps))
        if comb:
            for L in comb.pop("_lines"):
                claim(L, "the video's frame rate" + (" (its field rate, 59.94 Hz: video sync buzz, not mains)"
                                                    if comb["ntsc"] and abs(L["hz"] - 2 * comb["hz"]) < FRAME_TOL else ""))
            fams["frame"] = comb
    free = [L for L in ls if L["is"] is None]
    nominal, kmax = BUS
    bus_ok = lambda got: got and (len(got[1]) >= 2 or (got[1][0][0] == 1 and got[1][0][1]["excess_db"] >= 20))
    got = _supply(free, nominal, kmax, *BUS_RANGE)
    fams["bus_possible"] = None
    fams["not_bus"] = None
    if bus_ok(got):
        comb_ = _bus_comb(got[0], [L["hz"] for _, L in got[1]], free)
        if comb_:                                   # a propeller's or rotor's comb, not a supply
            fams["not_bus"] = dict(f0_hz=round(got[0], 3), members=[dict(k=k, hz=L["hz"]) for k, L in got[1]], comb=comb_)
            got = None
    if bus_ok(got):
        f0, mem = got
        fams["bus"] = dict(f0_hz=round(f0, 3), members=[dict(k=k, hz=L["hz"]) for k, L in mem],
                           speed=round(f0 / nominal, 5),
                           speed_range=(round(f0 / BUS_RANGE[1], 4), round(f0 / BUS_RANGE[0], 4)))
        for _, L in mem:
            claim(L, supply)
    elif fams["frame"] and not fams["not_bus"]:
        # a line on two combs is evidence for neither (sonar's harmonic line association): 3 x 400/1.001 = 20 x 59.94,
        # so where the video's field comb is heard a bus's 3rd, 6th and 9th harmonics are its lines too (PR113, FLIR).
        # A bus that stands only with them is possible, not shown.
        comb_ids = {id(L) for L in ls if L["is"] == "the video's frame rate" or str(L["is"]).startswith("the video's frame rate")}
        both = _supply([L for L in ls if L["is"] is None or id(L) in comb_ids], nominal, kmax, *BUS_RANGE)
        own_lines = [L for k, L in mem_ if id(L) not in comb_ids] if (mem_ := (both or (None, []))[1]) else []
        # ... and none where the lines it keeps belong to a clock family that holds more: PR113's "399.587-Hz power" kept
        # only its x5 and x10, the 2nd and 4th of a steady tone family on 998.97 Hz (x1-x4; 1000/1.001 less 31 ppm)
        rival = None
        if bus_ok(both) and own_lines:
            known_ = [(n, h) for n, h in (("the video's frame rate", (fams.get("frame") or {}).get("hz")),) if h]
            for c in _clock_families([dict(L) for L in ls if L["is"] is None], known_):     # on copies: a trial
                hz = [q["hz"] for q in c["members"]]
                holds = all(any(abs(L["hz"] - h) <= 1e-6 for h in hz) for L in own_lines)
                if holds and len(hz) >= len(own_lines) + 2:
                    rival = c
                    break
        if bus_ok(both) and rival is None:
            f0, mem = both
            fams["bus_possible"] = dict(f0_hz=round(f0, 3), members=[dict(k=k, hz=L["hz"], shared=id(L) in comb_ids) for k, L in mem],
                                        why="its harmonics at x" + ", x".join(str(k) for k, L in mem if id(L) in comb_ids)
                                            + " are also the video's frame comb's, and those left do not make a supply")
            for k, L in mem:
                if id(L) not in comb_ids:
                    claim(L, "possibly %s (x%d)" % (supply, k))
    free = [L for L in ls if L["is"] is None]
    best = None
    for nominal, kmax in MAINS:
        got = _supply(free, nominal, kmax, nominal * 0.99, nominal * 1.01)
        if got and len(got[1]) >= 2 and (best is None or len(got[1]) > len(best[1][1])):
            best = (nominal, got)
    if best and fams["frame"] and abs(best[1][0] - 2 * fams["frame"]["hz"]) <= 0.03:
        best = None                                 # the video's field rate, whose comb the frame family already holds
    fams["not_mains"] = None
    if best:
        dense = _denser_comb(best[1][0], len(best[1][1]), ls)
        if dense:                                   # a rotor's comb, not the mains
            fams["not_mains"] = dict(f0_hz=round(best[1][0], 3), comb=dense)
            best = None
    if best:
        nominal, (f0, mem) = best
        fams["mains"] = dict(nominal_hz=nominal, f0_hz=round(f0, 3), members=[dict(k=k, hz=L["hz"]) for k, L in mem],
                             speed=round(f0 / nominal, 5),
                             speed_range=(round(f0 / (nominal * (1 + MAINS_STRAY)), 4),
                                          round(f0 / (nominal * (1 - MAINS_STRAY)), 4)),
                             field_rate_if=(nominal == 60.0 and abs(f0 - FIELD) <= FIELD_RATE_IF),
                             grid=abs(f0 / nominal - 1) <= GRID_REL)
        for _, L in mem:
            claim(L, f"{nominal:g}-Hz mains")
    # sidebands: two lines symmetric about a supply's harmonic are the hum modulated (a tape transport's flutter),
    # not two machines -- the Apollo 14 debriefing tapes' 52.6 and 67.7 Hz about 60.15
    fams["sidebands"] = []
    sups = [(fams.get("mains"), "the mains"), (fams.get("bus"), "the 400-Hz power")]
    # every hum's fundamental, not only the mains family's: a record can hold two (Mercury-Redstone 4's 60.13 and
    # 60.78), and a fundamental alone is enough to look for its sidebands
    for L in ls:
        if any(abs(L["hz"] - n) <= 0.01 * n for n, _ in MAINS) and L["excess_db"] >= HUM_DB \
                and not (fams.get("mains") and abs(L["hz"] - fams["mains"]["f0_hz"]) < 0.05):
            sups.append((dict(f0_hz=L["hz"]), "the mains hum"))   # (a rotor's pairs are kept out by the sideband guard)
    for sup, name in sups:
        if not sup:
            continue
        f0 = sup["f0_hz"]
        for k in range(1, 9):
            h = k * f0
            for L in [L for L in ls if L["is"] is None]:
                d = abs(L["hz"] - h)
                if not SIDEBAND_HZ[0] <= d <= SIDEBAND_HZ[1] or L["is"] is not None:
                    continue
                mirror = 2 * h - L["hz"]
                M = next((M for M in ls if M is not L and abs(M["hz"] - mirror) <= SIDEBAND_TOL), None)
                # the mirror heard as a line, or in COMPANION_SHARE of the windows among the weaker peaks (one sideband
                # can be a line while its mirror is not, and the line alone would then be read as something else)
                share = len({w for hz, e, w in peaks if abs(hz - mirror) <= max(SIDEBAND_TOL, 0.25)}) / nwin if nwin else 0
                if M is None and share < COMPANION_SHARE:
                    continue
                # the two and the harmonic on a comb of spacing d, with five more members of it heard (not the pair,
                # the hum or its harmonics): a series, not sidebands (the Apollo 14 tapes' 60.15 -+ 7.53 Hz fall off
                # 7.53 x 8 by 0.09 Hz; a planted decoy about 60.0 with 3 x 60 = 24 x 7.5 has nothing else on it)
                g = h / max(1, round(h / d))               # the spacing as the harmonic places it (d itself is read
                                                            # to a few hundredths: off by j of them at the j-th member)
                others = [Q for Q in ls if Q is not L and Q is not M and abs(Q["hz"] - h) > SIDEBAND_TOL
                          and not _on(Q["hz"], f0) and _on(Q["hz"], g)]     # not the pair, the hum or its harmonics
                # and its low orders heard (two of g, 2g, 3g, 4g in the band, the pair and the hum counting): a rotor's
                # comb starts at its blade-pass; lines of other combs falling on g by chance do not fill its bottom
                # (line-rich tracks -- PR106, PR111, PR166, D009 -- had let a planted hum's sidebands through)
                low = [j * g for j in range(1, 5) if j * g >= BAND[0]]
                low_heard = sum(any(abs(Q["hz"] - q) <= max(DENSE_TOL[0], DENSE_TOL[1] * q) for Q in ls) for q in low)
                if abs(g - d) <= 0.02 * d and _on(L["hz"], g) and len(others) >= 5 and low_heard >= 2:
                    continue
                lo, hi = sorted((L["hz"], mirror if M is None else M["hz"]))
                fams["sidebands"].append(dict(of=name, k=k, harmonic_hz=round(h, 3), offset_hz=round(d, 2), hz=(lo, hi),
                                              mirror_as="line" if M is not None else f"peaks in {100 * share:.0f}% of windows"))
                for X in (L, M):
                    if X is not None:
                        claim(X, f"a sideband of {name} (x{k}), at -+{d:.2f} Hz: the hum modulated")
    # mains hum carried through a tape or disc transport: near 50 or 60 Hz, strong, but wandering -- no clock
    fams["hum"] = None
    if not fams.get("mains"):
        for nominal, _ in MAINS:
            cand = [L for L in ls if L["is"] is None and abs(L["hz"] - nominal) <= 0.01 * nominal
                    and L["excess_db"] >= HUM_DB and not _held(L) and not _denser_comb(L["hz"], 1, ls)
                    and (L.get("hz_sd") is None or L["hz_sd"] <= HUM_SD * nominal)]
            if cand:
                L = max(cand, key=lambda L: L["excess_db"])
                mem = [L] + [M for M in ls if M["is"] is None and M is not L and 2 <= round(M["hz"] / L["hz"]) <= 5
                             and abs(M["hz"] - round(M["hz"] / L["hz"]) * L["hz"]) <= max(1.0, 0.01 * M["hz"])]
                fams["hum"] = dict(nominal_hz=nominal, hz=L["hz"], hz_sd=L["hz_sd"], members=[M["hz"] for M in mem])
                for M in mem:
                    claim(M, f"{nominal:g}-Hz hum through a transport (it wanders)")
                break
    # an electronic clock: a family held as a crystal holds it, before anything is read as turning (PR166)
    known = [(n, h) for n, h in (("the 400-Hz power", (fams.get("bus") or {}).get("f0_hz")),
                                 ("the mains", (fams.get("mains") or {}).get("f0_hz")),
                                 ("the video's frame rate", (fams.get("frame") or {}).get("hz"))) if h]
    fams["clocks"] = _clock_families(ls, known)
    # a clock (or supply) heard through the video's frame rate: its harmonics with sidebands at +- j x the frame rate
    fams["framed"] = _framed(ls, fams)
    for g in fams["framed"]:
        for L in g.pop("_lines"):
            claim(L, g["label"])
    free = [L for L in ls if L["is"] is None]
    every = [L["hz"] for L in ls if L["is"] is None or str(L["is"]).startswith(("MP3", "AAC"))]
    series_found = _series(free)
    for F, mem in series_found:
        # steady: its lowest member, and at least half of them (a rotor's high harmonics drift as it manoeuvres;
        # PR107's wandering 99.6 Hz is the lowest member, and wanders)
        steady = mem[0][1]["steady"] and sum(L["steady"] for _, L in mem) >= len(mem) / 2
        ks = [k for k, _ in mem]
        odd = len(ks) >= 3 and 1 in ks and all(k % 2 for k in ks)        # a square or switched wave, not a rotor
        near_mains = next((n for n, _ in MAINS if 0.01 * n < abs(F - n) <= SHIFTED * n), None)
        fams["series"].append(dict(f0_hz=round(F, 3), members=[dict(k=k, hz=L["hz"], excess_db=L["excess_db"]) for k, L in mem],
                                   steady=steady, odd_only=odd,
                                   mains_if=None if not (steady and near_mains) else dict(nominal_hz=near_mains, speed=round(F / near_mains, 4)),
                                   propeller=propeller(F, peaks, nwin, wander=float(np.median([L["hz_sd"] / L["hz"] for _, L in mem
                                                                               if L.get("hz_sd") is not None] or [0.0])),
                                                       has_first=any(k == 1 for k, _ in mem))
                                   if steady and not odd else None,
                                   engine=engine_speeds(F) if steady and not odd else None))
        # a series that is every m-th member of a denser comb is that comb's: a machine turning slower (an engine at
        # idle beside a Galileo microphone: 65 lines on 7.65 Hz, its 9th harmonic read as a T56's blade-pass, its 73rd
        # as the second tone, its 5th as an MP3 frame rate)
        dense = _denser_comb(F, len(mem), ls, free=every)
        if dense:
            fams["series"][-1]["denser"] = dense
            pr = fams["series"][-1].get("propeller")
            for m in (pr or {}).get("matches_in_flight", []):
                if m.get("identified"):
                    m["identified"], m["in_denser_comb"] = False, dense["g"]
        for _, L in mem:
            claim(L, f"a harmonic series on {F:.2f} Hz")
    # a series whose fundamental is a multiple (or the spacing) of a dense comb found for another is that comb's too (a
    # machine's comb on 7.645 Hz had left its x4 and x7 series, 30.59 and 53.52 Hz, said on their own)
    gs = [s_["denser"] for s_ in fams["series"] if s_.get("denser")]
    for s_ in fams["series"]:
        if s_.get("denser"):
            continue
        d = next((d for d in gs if round(s_["f0_hz"] / d["g"]) >= 1
                  and abs(s_["f0_hz"] - round(s_["f0_hz"] / d["g"]) * d["g"]) <= max(DENSE_TOL[0], DENSE_TOL[1] * s_["f0_hz"])), None)
        if d:
            s_["denser"] = dict(d, m=int(round(s_["f0_hz"] / d["g"])))
            for m in (s_.get("propeller") or {}).get("matches_in_flight", []):
                if m.get("identified"):
                    m["identified"], m["in_denser_comb"] = False, d["g"]
    # a series on a codec's frame rate is the encoder's frame family: within CODEC_COMB_HZ, or, where the lines read that
    # family, CODEC_COMB_SIGMAS of the series' own uncertainty (`_series_sd`), as the search's comb (round 5, integ5d)
    framed_rates = [c_["frame_hz"] for c_ in fams.get("codec", []) if c_.get("frame_hz")]
    for s_, (F_, mem_) in zip(fams["series"], series_found):
        if _on_codec_frames(F_, _series_sd(mem_), framed_rates):
            s_["on_codec_frames"] = True
            for m in (s_.get("propeller") or {}).get("matches_in_flight", []):
                if m.get("identified"):
                    m["identified"], m["on_codec_frames"] = False, True
    # a second tone that is a member of another comb of the record is that comb's, not the airframe's: the search
    # refuses it (`on_other`), and the lines' path had not (an AeroSonicDB background clip, no aircraft: a lone 147.47-Hz
    # line read as a C-2A's blade-pass with "its second tone" at 552.86 Hz, the 21st harmonic of the record's own
    # series on 26.32 Hz; `_tone_on_other_comb`)
    for s_ in fams["series"]:
        for m in (s_.get("propeller") or {}).get("matches_in_flight", []):
            c = m.get("companion") or {}
            if m.get("identified") and c.get("found_hz") and not c.get("by_family"):
                a = next(q for q in PROPELLERS if q["name"] == m["airframe"])
                on = _tone_on_other_comb(a, s_["f0_hz"], c["found_hz"], fams)
                if on:
                    m["identified"], m["tone_on_other_comb"] = False, on
    # a known airframe's blade-pass heard as a single line, its harmonics too weak to make a series (an AC-130J in
    # flight: 102 Hz alone in most windows)
    matched = {m["airframe"] for s in fams["series"] if s["propeller"] for m in s["propeller"]["matches_in_flight"]
               if m.get("identified")}
    fams["single"], fams["near"] = [], []
    for a in PROPELLERS:
        bpf = a["blades"] * a["rpm"] / 60
        cand = [L for L in ls if a["name"] not in matched and L["steady"] and L["is"] is None
                and abs(L["hz"] - bpf) <= _match(a) * bpf]
        if not cand:
            continue
        L = max(cand, key=lambda L: L["excess_db"])
        comp = companion(a, L["hz"], peaks, nwin)
        entry = dict(airframe=a["name"], hz=L["hz"], blade_pass_hz=round(bpf, 2), off=round((L["hz"] - bpf) / bpf, 4),
                     companion=comp, within_ground_range_of=propeller(L["hz"])["within_ground_range_of"])
        # ... and only where the line lies where that airframe's blade-pass does in flight (`_in_flight`): the line two
        # encodes leave at 101.37 Hz (PR36 and PR39: 187.5 - 86.13) with a cabin's line near 546 Hz, 5.39 x it, was named
        # a C-130J -- in a T56 C-130's cabin mixed into PR39 (the mixing study on development recordings, round 4) and
        # ten times with a C-130J idling on the ground planted in PR36; a C-130J's blade-pass is 102.04-102.07 Hz
        flight = _in_flight(a, L["hz"])
        if not flight:
            entry["off_flight_range"] = True
        short = a["name"].split(" with ")[0]
        finer = _finer_comb_above(L["hz"], a["blades"], ls, peaks, nwin)
        if finer:
            entry["on_finer_comb"] = finer
        # a codec's frame line, not a blade-pass: within CODEC_COMB_HZ, or CODEC_COMB_SIGMAS of the line's own uncertainty
        # (`_line_sd`) of a frame rate, the family read or not -- a lone line has no other member for the family to be read
        # from, so where it lies is all that tells it from the encoder's (round 5, the lead's validation set on integ5d:
        # a small UAS heard from the ground under AARO's DOD_110692805 at -24 dB, a lone line at 46.878 Hz named CH-53E)
        framed = _on_codec_frames(L["hz"], _line_sd(L), any_rate=True)
        if framed:
            entry["on_codec_frames"] = True
        theirs = (_tone_on_other_comb(a, L["hz"], comp["found_hz"], fams)
                  if comp and comp["found_hz"] and not comp.get("by_family") else None)
        if theirs:
            entry["tone_on_other_comb"] = theirs
        # one comb is one aircraft's: another entry's second tone heard on this line too, and it names neither
        also = ([b["name"] for b in _contenders(a, L["hz"])
                 if any((companion(b, L["hz"], peaks, nwin) or {}).get(k) for k in ("found_hz", "heard_alone_hz"))]
                if comp and comp["found_hz"] else [])
        if also:
            entry["contended_by"] = also
        if (abs(entry["off"]) <= _match(a, SINGLE_MATCH) and comp and comp["found_hz"] and not finer and not theirs and flight
                and not also and not framed):
            fams["single"].append(entry)
            claim(L, f"the blade-pass of {short}")
            for M in ls:                            # its harmonics, too few or too weak to have made a series
                j = int(round(M["hz"] / L["hz"]))
                if M is not L and 2 <= j <= SERIES_LOW and abs(M["hz"] - j * L["hz"]) <= max(0.25, SERIES_TOL * M["hz"]):
                    claim(M, f"the blade-pass of {short} (x{j})")
        else:
            fams["near"].append(entry)
    # an airframe's second tone, once heard, is that and not an unexplained line
    for m in [m for s in fams["series"] if s["propeller"] for m in s["propeller"]["matches_in_flight"]
              if m.get("identified")] + fams["single"]:
        c = m.get("companion")
        if c and c["found_hz"]:
            for L in ls:
                if abs(L["hz"] - c["found_hz"]) <= max(0.5, 0.003 * L["hz"]):
                    claim(L, f"the second tone of {m['airframe'].split(' with ')[0]}")
    return fams, ls


# ---- the clocks again, at full resolution ---------------------------------------------------------------
def _zoom(xw, fs, lo, hi, df):
    """(frequencies, dB) of the windowed record `xw` between lo and hi, every df Hz (a chirp-z zoom of its DFT)."""
    from scipy.signal import zoom_fft
    m = max(16, int(np.ceil((hi - lo) / df)) + 1)
    Z = zoom_fft(xw, [lo, hi], m=m, fs=fs, endpoint=True)
    return np.linspace(lo, hi, m), 10 * np.log10(np.abs(Z) ** 2 + 1e-30)


def _zoom_peaks(f, L, top=REFINE_TOP, above=REFINE_DB, sep=0.0):
    """[(hz, dB over the band's median)] of the band's strongest local maxima, `sep` Hz apart at least."""
    med = np.median(L)
    cand = []
    for i in np.flatnonzero((L[1:-1] >= L[:-2]) & (L[1:-1] > L[2:]) & (L[1:-1] - med >= above)) + 1:
        a, b, c = L[i - 1], L[i], L[i + 1]
        d = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
        cand.append((float(f[i] + np.clip(d, -0.5, 0.5) * (f[1] - f[0])), float(L[i] - med)))
    keep = []
    for p in sorted(cand, key=lambda p: -p[1]):
        if all(abs(p[0] - q[0]) > sep for q in keep):
            keep.append(p)
        if len(keep) >= top:
            break
    return keep


def _supplies(xw, fs, T, lo, hi, kmax, on_comb=lambda hz: False, min_k=REFINE_MIN_K):
    """Supplies whose fundamental lies in [lo, hi], from the whole record: each harmonic k's band [k lo, k hi] zoomed,
    its strongest peaks divided by k, and those per-harmonic values grouped (REFINE_SAME); a group needs min_k
    harmonics, none of them on another family's comb (`on_comb`). Strongest group first:
    [{f0_hz, ks, sd_hz, db}]."""
    res = 1.0 / T
    pad = max(1.0, 10 * res)              # a band wide enough that its median is the noise, not the line's own lobe
    est = []
    for k in range(1, kmax + 1):
        f, L = _zoom(xw, fs, k * lo - pad, k * hi + pad, res / 4)
        for hz, db in _zoom_peaks(f, L, sep=2 * res):
            if lo <= hz / k <= hi and not on_comb(hz):
                est.append((hz / k, k, db))
    est.sort()
    same = max(REFINE_SAME, res)
    groups = []
    for e in est:                         # against each group's median, so near values do not chain two supplies into one
        g = next((g for g in groups if abs(e[0] - np.median([q[0] for q in g])) <= same), None)
        if g is None:
            groups.append([e])
        else:
            g.append(e)
    out = []
    for g in groups:
        byk = {}
        for v, k, db in g:
            if k not in byk or db > byk[k][1]:
                byk[k] = (v, db)
        if len(byk) < min_k or all(k % 2 == 0 for k in byk):
            continue                      # even harmonics only: a family at twice the frequency, not this one's
        vals = np.array([v for v, _ in byk.values()])
        # inverse variance: a harmonic's estimate of the fundamental has variance ~ 1 / (k^2 SNR), so a strong line
        # outweighs a noise peak that happened to fall in the group at a high k
        w = np.array([k * k * 10 ** (db / 10) for k, (_, db) in byk.items()])
        out.append(dict(f0_hz=round(float(np.sum(vals * w) / np.sum(w)), 4), ks=sorted(byk),
                        sd_hz=round(float(np.std(vals)), 4), db=round(float(np.mean([d for _, d in byk.values()])), 1)))
    return sorted(out, key=lambda d: (-len(d["ks"]), -d["db"]))


def _pieces(x, fs, piece_s, n_max):
    """Windowed pieces of the record (Hann), up to n_max of piece_s seconds spread over it; [(xw, T)]."""
    n = len(x)
    L = min(n, int(piece_s * fs))
    k = 1 if n < 1.5 * L else min(n_max, max(1, int(n // L)))
    starts = np.linspace(0, n - L, k).astype(int) if k > 1 else [max(0, (n - L) // 2)]
    out = []
    for s0 in starts:
        seg = x[s0:s0 + L]
        if np.max(np.abs(seg)) < 10 ** (SILENT_DBFS / 20):
            continue
        out.append(((seg - seg.mean()) * np.hanning(L), L / fs))
    return out


def _combined(per_piece, same):
    """Supplies found piece by piece, [[{f0_hz, ks, db}]], combined: those found in most pieces, each with its median
    f0 and the harmonics heard in any. Most harmonics first."""
    allsup = [(d, i) for i, sups in enumerate(per_piece) for d in sups]
    groups = []
    for d, i in sorted(allsup, key=lambda q: q[0]["f0_hz"]):
        g = next((g for g in groups if abs(d["f0_hz"] - np.median([q[0]["f0_hz"] for q in g])) <= same), None)
        (groups.append([(d, i)]) if g is None else g.append((d, i)))
    need = max(1, (len(per_piece) + 1) // 2)
    out = []
    for g in groups:
        if len({i for _, i in g}) < need:
            continue
        f0s = [d["f0_hz"] for d, _ in g]
        out.append(dict(f0_hz=round(float(np.median(f0s)), 4), ks=sorted({k for d, _ in g for k in d["ks"]}),
                        sd_hz=round(float(np.std(f0s)), 4), pieces=len({i for _, i in g}),
                        db=round(float(np.mean([d["db"] for d, _ in g])), 1)))
    return sorted(out, key=lambda d: (-len(d["ks"]), -d["db"]))


def refine(x, fams, fs=FS, piece_s=REFINE_S, n_pieces=REFINE_PIECES):
    """The clocks again, at full resolution, where a 4-s window's 0.25-Hz bins blend lines: the frame rate's field line
    apart from 60-Hz mains (59.94 against 60.00), and one 400-Hz supply apart from two (PR107's 399.60 and 399.82;
    FLIR's one supply, 399.10, apart from its 401.27, a clock heard through the frame rate). Read in pieces of piece_s seconds (a supply's own wander smears a longer one), up to
    n_pieces of them, a supply counting where most pieces find it. Adds `refined` to the frame, bus (or bus_possible)
    and mains families and moves their f0 (and speed range) to it; a bus also says how far it sits from 400 and from
    400/1.001 (`pulldown_if`), and names a second supply where there is one. Returns fams."""
    x = np.asarray(x, float)
    pieces = _pieces(x, fs, piece_s, n_pieces)
    if not pieces or pieces[0][1] < 4.0:
        return fams
    T = pieces[0][1]
    same = max(REFINE_SAME, 1.0 / T)
    fr = fams.get("frame")
    if fr:
        got = _combined([[g for g in _supplies(xw, fs, t, fr["hz"] - 0.06, fr["hz"] + 0.06, 8, min_k=2)
                          if abs(g["f0_hz"] - fr["hz"]) <= 0.03] for xw, t in pieces], same / 4)
        if got:
            fr["refined"] = dict(hz=got[0]["f0_hz"], ks=got[0]["ks"], pieces=got[0]["pieces"], resolution_hz=round(1 / T, 4))
            fr["hz"] = got[0]["f0_hz"]
            fr["ntsc"] = abs(fr["hz"] * 1.001 - round(fr["hz"] * 1.001)) < abs(fr["hz"] - round(fr["hz"]))
            if fr.get("field_hz"):
                fr["field_hz"] = round(2 * fr["hz"], 4)
    on_comb = (lambda hz: abs(hz - round(hz / fr["hz"]) * fr["hz"]) <= max(2.0 / T, 5e-5 * hz)) if fr else (lambda hz: False)
    for key in ("bus", "bus_possible"):
        b = fams.get(key)
        if not b:
            continue
        sup = _combined([_supplies(xw, fs, t, BUS_RANGE[0], BUS_RANGE[1], BUS[1], on_comb) for xw, t in pieces], same)
        if not sup:
            continue
        most = len(sup[0]["ks"])
        near = [d for d in sup if len(d["ks"]) >= most - 2]
        main = min(near, key=lambda d: abs(d["f0_hz"] - b["f0_hz"]))   # the supply the 4-s reading heard
        others = [d for d in sup if d is not main and len(d["ks"]) > REFINE_MIN_K]     # a second supply, more surely
        ppm4 = (main["f0_hz"] / BUS[0] - 1) * 1e6
        ppmp = (main["f0_hz"] / PULLDOWN - 1) * 1e6
        b["refined"] = dict(f0_hz=main["f0_hz"], ks=main["ks"], sd_hz=main["sd_hz"], pieces=main["pieces"],
                            resolution_hz=round(1 / T, 4), ppm_from_400=round(ppm4), ppm_from_pulldown=round(ppmp),
                            pulldown_if=abs(ppmp) <= PULLDOWN_PPM, second=others[0] if others else None)
        b["f0_hz_4s"], b["f0_hz"] = b["f0_hz"], main["f0_hz"]
        b["speed"] = round(main["f0_hz"] / BUS[0], 5)
        b["speed_range"] = (round(main["f0_hz"] / BUS_RANGE[1], 4), round(main["f0_hz"] / BUS_RANGE[0], 4))
        if key == "bus_possible" and len(main["ks"]) >= BUS_SHOWN_K and not fams.get("bus"):
            # possible in 4-s windows, where its only lines were shared with the frame comb, but shown in the whole
            # record by harmonics off that comb (AARO's FLIR video: 399.095 Hz at x1, 2, 4, 5, 7-10; the 4-s pass
            # once took a field-comb line, 40 x 29.968 = 1198.71, for its x3). PR113's, at x3, 5, 6, 10, stays possible.
            b["shown_at_full_resolution"] = b.pop("why", None)
            fams["bus"], fams["bus_possible"] = b, None
    m = fams.get("mains")
    if m:
        nom = m["nominal_hz"]
        sup = _combined([_supplies(xw, fs, t, m["f0_hz"] - 0.1, m["f0_hz"] + 0.1, 10, on_comb) for xw, t in pieces], same)
        if sup and m.get("weak") and m.get("from_lines"):
            # a mains found faint and read from its own lines keeps that reading: at full resolution its unheard
            # harmonics take other peaks (an Argyle piece's x6, 8, 10 lines on 60.004 refined to 59.970 through x2, 4, 7, 9)
            m["refined_aside"] = dict(f0_hz=sup[0]["f0_hz"], ks=sup[0]["ks"])
            sup = None
        if sup:
            main = sup[0]
            m["refined"] = dict(f0_hz=main["f0_hz"], ks=main["ks"], sd_hz=main["sd_hz"], pieces=main["pieces"],
                                resolution_hz=round(1 / T, 4))
            m["f0_hz_4s"], m["f0_hz"] = m["f0_hz"], main["f0_hz"]
            m["speed"] = round(main["f0_hz"] / nom, 5)
            m["speed_range"] = (round(main["f0_hz"] / (nom * (1 + MAINS_STRAY)), 4), round(main["f0_hz"] / (nom * (1 - MAINS_STRAY)), 4))
            m["field_rate_if"] = nom == 60.0 and not fr and abs(main["f0_hz"] - FIELD) <= FIELD_RATE_IF
            m["grid"] = abs(main["f0_hz"] / nom - 1) <= GRID_REL
    return fams


# ---- two supplies in one short piece (IDEAS Ac13, 2026-11-27) ------------------------------------------------
# PR106 (5 s) carries both of the supplies PR107 and PR111 carry, 399.82 and 399.60 Hz: 0.22 Hz apart, about one bin of
# its one 5-s piece, so the full-resolution step's one fit over every harmonic blends them into 399.75, its x5 at
# 1997.9 Hz is read as a sideband of the bus, and its 199.80-Hz family is not seen as half of a supply. From the 3rd
# harmonic up the two stand apart (k x 0.22 Hz over two bins), so each is read from the harmonics that part them.
# Run after the namings (`measure`), so the targeted search reads the record exactly as before.
PART_SPAN = 0.4       # Hz: per harmonic, peaks within this of k times the bus read in 4-s windows are looked at
PART_LOBES = 2.0      # bins: two supplies part at the harmonics where they lie this far apart (a Hann window's half lobe)
PART_MIN_K = 3        # harmonics each supply needs where they part ...
PART_BOTH = 2         # ... and harmonics holding both, apart, at least this many


def _part(est, res):
    """Two supplies among per-harmonic estimates [(f0 = hz / k, k, dB)], where the harmonics part them: [(f0, ks,
    parted_ks), (f0, ks, parted_ks)] (the lower first) or None."""
    if len(est) < 2 * PART_MIN_K:
        return None
    vals = np.array(sorted(v for v, _, _ in est))
    best = None
    for i in range(1, len(vals)):
        ma, mb = float(np.median(vals[:i])), float(np.median(vals[i:]))
        for _ in range(3):                           # two means, by the estimates nearest each
            a = [v for v in vals if abs(v - ma) <= abs(v - mb)]
            b = [v for v in vals if abs(v - ma) > abs(v - mb)]
            if not a or not b:
                break
            ma, mb = float(np.median(a)), float(np.median(b))
        d = mb - ma
        if d < max(REFINE_SAME, 2 * res / BUS[1]):
            continue
        kp = int(np.ceil(PART_LOBES * res / d))
        groups = []
        for m in (ma, mb):
            on = [(v, k, db) for v, k, db in est if k >= kp and abs(v - m) <= max(REFINE_SAME, res / k)
                  and abs(v - m) < 0.5 * d]
            byk = {}
            for v, k, db in on:
                if k not in byk or db > byk[k][1]:
                    byk[k] = (v, db)
            groups.append(byk)
        if any(len(g) < PART_MIN_K for g in groups):
            continue
        both = sorted(set(groups[0]) & set(groups[1]))
        if len(both) < PART_BOTH:
            continue
        score = sum(len(g) for g in groups)
        if best is None or score > best[0]:
            out = []
            for g in groups:
                w = np.array([k * k * 10 ** (db / 10) for k, (_, db) in g.items()])
                v = np.array([v for v, _ in g.values()])
                out.append((float(np.sum(w * v) / np.sum(w)), sorted(g), both))
            best = (score, out)
    return best[1] if best else None


def part_supplies(x, fams, fs=FS, piece_s=REFINE_S, n_pieces=REFINE_PIECES):
    """Two 400-Hz supplies a fraction of a hertz apart, read apart (IDEAS Ac13) where the full-resolution step found one:
    in each piece, every harmonic's peaks near k times the bus, divided by k, split into the two groups that the most
    harmonics hold, each read from the harmonics at which the two stand PART_LOBES bins apart. Where most pieces part
    them, the bus becomes the one nearer the 4-s reading, the other its second supply; lines on the second supply's
    harmonics are said to be it, and a clock family at a small fraction of either is locked to it. Returns the parting
    {supplies: [{f0_hz, ks}], parted_ks, blend_hz, resolution_hz} or None (fams unchanged)."""
    b = fams.get("bus")
    if not b or (b.get("refined") or {}).get("second"):
        return None
    pieces = _pieces(np.asarray(x, float), fs, piece_s, n_pieces)
    if not pieces:
        return None
    f4 = b.get("f0_hz_4s") or b["f0_hz"]
    got = []
    for xw, T in pieces:
        res = 1.0 / T
        est = []
        for k in range(1, BUS[1] + 1):
            pad = max(1.0, 10 * res)
            f, L = _zoom(xw, fs, k * (f4 - PART_SPAN) - pad, k * (f4 + PART_SPAN) + pad, res / 4)
            for hz, db in _zoom_peaks(f, L, sep=2 * res):
                if abs(hz / k - f4) <= PART_SPAN and BUS_RANGE[0] <= hz / k <= BUS_RANGE[1]:
                    est.append((hz / k, k, db))
        pt = _part(est, res)
        if pt:
            got.append((pt, res))
    if len(got) < max(1, (len(pieces) + 1) // 2):
        return None
    lo = float(np.median([g[0][0][0] for g in got]))
    hi = float(np.median([g[0][1][0] for g in got]))
    pt = got[0][0]
    main, other = ((hi, pt[1][1]), (lo, pt[0][1])) if abs(hi - f4) <= abs(lo - f4) else ((lo, pt[0][1]), (hi, pt[1][1]))
    out = dict(supplies=[dict(f0_hz=round(main[0], 4), ks=main[1]), dict(f0_hz=round(other[0], 4), ks=other[1])],
               parted_ks=pt[0][2], blend_hz=b["f0_hz"], resolution_hz=round(got[0][1], 4), pieces=len(got))
    b["parted"] = out
    b["f0_hz"] = out["supplies"][0]["f0_hz"]
    b["speed"] = round(b["f0_hz"] / BUS[0], 5)
    b["speed_range"] = (round(b["f0_hz"] / BUS_RANGE[1], 4), round(b["f0_hz"] / BUS_RANGE[0], 4))
    r = b.setdefault("refined", {})
    r.update(f0_hz=b["f0_hz"], ks=main[1], ppm_from_400=round((b["f0_hz"] / BUS[0] - 1) * 1e6),
             ppm_from_pulldown=round((b["f0_hz"] / PULLDOWN - 1) * 1e6),
             pulldown_if=abs((b["f0_hz"] / PULLDOWN - 1) * 1e6) <= PULLDOWN_PPM,
             second=dict(f0_hz=round(other[0], 4), ks=other[1], parted=True))
    f2 = other[0]
    for c in fams.get("clocks", []):
        rel = clock_related(c["f0_hz"], c.get("sigma_hz") or 0.0, [("the 400-Hz power", f2), ("the 400-Hz power", b["f0_hz"])])
        if rel and not any(q["of"] == "the 400-Hz power" for q in c.get("related", [])):
            c["label_was"] = c.get("label")
            c["related"] = list(c.get("related", [])) + rel[:1]
            c["signs"] = sorted(set(c.get("signs", [])) | {"locked"})
            c["kind"] = clock_kind(c["signs"], c["related"])
            c["label"] = clock_label(c)
    return out


def refine_combs(x, fams, ls=(), fs=FS, piece_s=REFINE_S, n_pieces=REFINE_PIECES):
    """Every clock family and every steady harmonic series followed at full resolution (`comb`). A clock family gets
    its fundamental to a few parts in a million there, and so its name (`clock_named`). A series whose members over
    CRYSTAL_HZ stay one steady tone wide -- COMB_HELD of them, and most of those it has there -- is held as a crystal
    holds it: an electronic clock, not a turning machine, and is moved to the clocks (its lines relabelled; its
    propeller and engine readings kept under `turning_if`). PR166's 19.61-Hz series, three low harmonics in 4-s
    windows, is 1000/51 Hz with dozens of members at full resolution. First, the lines' namings of airframes are held
    against the record's mean spectrum (`lines_on_slower_comb`). Returns fams."""
    lines_on_slower_comb(x, fams, ls, fs)
    pieces = _pieces(np.asarray(x, float), fs, piece_s, n_pieces)
    if not pieces or pieces[0][1] < 4.0:
        return fams
    spec = [(*_padded(xw, fs), T) for xw, T in pieces]
    known = [(n, h) for n, h in (("the 400-Hz power", (fams.get("bus") or {}).get("f0_hz")),
                                 ("the mains", (fams.get("mains") or {}).get("f0_hz")),
                                 ("the video's frame rate", (fams.get("frame") or {}).get("hz"))) if h]
    for c in fams.get("clocks", []):
        got = comb(spec, c["f0_hz"], max(c["sigma_hz"], 1e-6 * c["f0_hz"]))
        if got:
            c["comb"] = got
            if got["members"] >= len(c["members"]):
                c["f0_hz"], c["sigma_hz"] = round(got["f0_hz"], 6), got["sigma_hz"]
                c["named"] = clock_named(c["f0_hz"], c["sigma_hz"])
                c["related"] = clock_related(c["f0_hz"], c["sigma_hz"], known)
        c["signs"] = clock_signs(c, got, [L["hz"] for L in ls])
        c["kind"] = clock_kind(c["signs"], c["related"])
        old, c["label"] = c.get("label"), clock_label(c)
        for L in ls:
            if old and L.get("is") == old:
                L["is"] = c["label"]
        _claim_comb(ls, c)
    for s in fams.get("series", []):
        if not s.get("steady") or s.get("clock"):
            continue
        kmax = max(m["k"] for m in s["members"])
        got = comb(spec, s["f0_hz"], 0.02 / kmax)
        s["comb"] = got
        if not got:
            continue
        s["held"] = got["held"]
        c = dict(f0_hz=round(got["f0_hz"], 6), sigma_hz=got["sigma_hz"], source="a series, at full resolution",
                 members=[dict(k=m["k"], hz=m["hz"]) for m in s["members"]], held_ppm=None,
                 odd_only=s.get("odd_only", False), chance=None, comb=got,
                 named=clock_named(got["f0_hz"], got["sigma_hz"]), related=clock_related(got["f0_hz"], got["sigma_hz"], known))
        c["signs"] = clock_signs(c, got, [L["hz"] for L in ls])
        c["kind"] = clock_kind(c["signs"], c["related"])
        if s["held"] and c["kind"] != "steady":         # held, and a mark a turning machine does not make
            label = f"a harmonic series on {s['f0_hz']:.2f} Hz"
            new = c["label"] = clock_label(c)
            s["clock"] = c
            s["turning_if"] = dict(propeller=s.get("propeller"), engine=s.get("engine"))
            s["propeller"], s["engine"] = None, None
            fams.setdefault("clocks", []).append(c)
            for L in ls:
                if L.get("is") == label:
                    L["is"] = new
            _claim_comb(ls, c)
    return fams


def _claim_comb(ls, c):
    """The 4-s lines a clock family explains once its fundamental is known at full resolution (PR166's 1999.98 Hz is
    1000/51's 102nd harmonic): unexplained lines within the family's tolerance of k F."""
    F, sig = c["f0_hz"], c.get("sigma_hz") or 0.0
    for L in ls:
        if L.get("is") is not None:
            continue
        j = int(round(L["hz"] / F))
        if j >= 1 and abs(L["hz"] - j * F) <= max(_clock_tol(L["hz"]), 4 * sig * j):
            L["is"] = c["label"]
            c.setdefault("claimed_hz", []).append(L["hz"])


# ---- a clock's phase as an edit detector ---------------------------------------------------------------------
# A steady line's phase runs on through a mute; a cut removes time, and every line's phase then jumps by 2 pi f dt, the
# same dt for every line (electric network frequency forensics: Grigoras 2005; Nicolalde Rodriguez, Apolinario &
# Biscainho 2010). So a timing step is a jump that grows with frequency and agrees across lines; a jump of one line,
# or of one family alone, may be that source's own. The PURSUE acoustics survey (2026-10-16) found PR113's sound
# rejoined every 20.00 s with about 0.12 ms lost at each join, on lines of two independent sources (video sync, mains).
STEP_BW = 1.0         # Hz: a carrier is demodulated and low-passed to this (a neighbour nearer than 2 STEP_BW beats)
STEP_DT = 0.05        # s: the phase is read this often
STEP_W, STEP_G = 1.0, 0.4    # s: straight lines fitted to the phase over STEP_W either side of an instant, STEP_G away
                             # (the low-pass smears a step over about +-0.4 s; fits inside that read it short)
STEP_NOISE_S = 10.0   # s: a carrier's phase noise is the running median of its fits' scatter over this either side (at
                      # a step the scatter rises, and would hide the step it measures)
STEP_CLEAR = 6.0      # dB: a carrier counts where its level is within this of its median on both sides
STEP_Z = 6.0          # a step: the instant's combined dt this many times its error, the error scaled by the record's own
                      # spread (median absolute deviation) of that ratio, so heavy tails are taken as they are
STEP_CHI2_P = 1e-3    # ... and the carriers agree on one dt (chi-square) at least this well
STEP_MERGE = 0.3      # s: steps closer than this are one
STEP_NULL = 1.5       # a step's ratio must also be this times the 99th percentile of the same search at the record's own
                      # instants with no step near (AARO's Puerto Rico video: 4 carriers, two at 2-3.6 kHz, gave a
                      # "+14.6 ms" step at z 8.9 that wide fits do not bear out)
STEP_CARRIERS, STEP_PER_FAMILY = 8, 3
STEP_MAX_HZ = 1200.0  # Hz: carriers over this know dt only within their short period (0.25-0.5 ms at 2-4 kHz) and, read
                      # with no lower line to place it, alias a step of a millisecond onto none (the planted-join study,
                      # FLIR and Puerto Rico)
STEP_MAX_NOISE = 0.8  # rad: a carrier whose jumps scatter more than this (median absolute deviation) is no clock
PERIOD_TOL = 0.3      # s: steps on one period lie within this of offset + n P (a step's instant is read to +-0.2 s)
# A step's instant placed on the clock lines themselves (IDEAS Ac12, 2026-11-27): the scan reads the phase every 0.05 s
# through a 1-Hz low-pass and fits 0.4 s away from the instant, so it knows a step's time only to about +-0.2 s, and
# PR113's eight joins gave a period of 19.986 s from it. Each carrier's phase in 10-ms blocks, fitted with a cubic (its
# wander) plus a jump at every block edge near the scan's instant, places the step where the carriers' summed
# chi-square is least (the PURSUE analysis's audio_vs_picture.md: PR113's joins at 20.00, 40.01, ... 160.01 s, a period
# of 20.0005 +- 0.0009 s; D009's at 19.98825 +- 0.00029 s)
PLACE_BLK = 0.01      # s: the blocks the phase is read in (a 60-Hz line turns 0.6 of a cycle in one)
PLACE_HALF = 0.8      # s: the jump is tried at every block edge within this of the scan's instant (its reach, +-0.2 s,
                      # four times over)
PLACE_SPAN = 1.2      # s: and the phase is fitted this far beyond them on each side (one window for every trial)
PLACE_DEG = 3         # the wander's polynomial: a cubic over the 4-s window (a supply drifts 0.035 Hz in two minutes)
PLACE_NOISE = 0.7     # rad: a carrier noisier than this a block (second differences) cannot place a jump
PLACE_BLKS = (0.01, 0.02, 0.04)   # s: where no carrier is steady enough in 10-ms blocks, longer ones (noise down by
                      # their root; ENF-WHU's phone recordings: most of their mains steps could not be placed in 10 ms)
PLACE_REACH = 0.4     # s: a placement further than this from the scan's instant (twice the scan's own reach) is not
                      # taken (planted cuts on D026 and FLIR placed 0.3-0.5 s off, on a wandering carrier's curve)
PERIOD_SIGMAS = 4.0   # a placed step lies within this many of its errors (and PERIOD_TOL) of the fitted period's mark
STEP_SCAN_ERR = 0.2   # s: the error of an instant the scan alone gives (one that could not be placed)
STEP_DT_PLACED = True  # a placed step's dt is its carriers' jump in the placement's own fit (each on the branch nearest the
                       # scan's dt), not the scan's: planted cuts in ENF-WHU's phone recordings read +0.020 ms (16-84 %
                       # -0.071 to +0.091) against the scan's +0.197 (+0.098 to +0.353), the bias of +0.16 ms seen
                       # since 2026-11-22; on the corpus tracks' planted cuts |error| 0.076 / 0.038 ms against 0.088 / 0.078
PERIOD_P = 1e-3       # a period of steps is said to be pieces joined where so many on it come by accident this seldom
PIECE_UNIT = 1.0      # s: pieces are tried as a whole number of these long (PR113's and D009's: 20.000 s) ...
PIECE_N = 2           # ... with the step's dt taken up to this many of its lowest carrier's periods either way ...
PIECE_SIGMAS = 2.0    # ... the period plus the lost time within this many errors of a whole number ...
PIECE_MAX_ERR = 0.002  # s: ... where it is known to this (a period read to a few milliseconds says nothing of it)


MUTE_DB = 30.0        # dB: a 10-ms block this far under the record's running level is a gap in the sound (a mute)
MUTE_RUN_S = 5.0      # s: ... the running level is the median over this either side
MUTE_PAD = 2          # blocks: a gap's edges, widened by this (the encoder smears an edge over a frame or two)


def _mutes(x, fs):
    """Per 10-ms block, whether the sound there is a gap: its power MUTE_DB under the running median of the record's.
    A mute silences the sound and loses no time; where it is a gap rather than a zero, a clock's phase runs on across it
    (planted mutes of 50-300 ms had been called timing steps in 4 of 38)."""
    from scipy.ndimage import median_filter, binary_dilation
    blk = int(round(fs / 100))
    n = len(x) // blk
    if n < 3:
        return np.zeros(n, bool)
    db = 10 * np.log10(np.mean(np.asarray(x[:n * blk], float).reshape(n, blk) ** 2, axis=1) + 1e-30)
    run = median_filter(db, size=2 * int(round(MUTE_RUN_S * 100)) + 1, mode="nearest")
    gap = db < run - MUTE_DB
    return binary_dilation(gap, iterations=MUTE_PAD) if gap.any() else gap


def _gaps(mute, min_s=0.02):
    """The gaps as [{t_s, ms}] (10-ms blocks), those of min_s or more."""
    out, i, n = [], 0, len(mute)
    while i < n:
        if mute[i]:
            j = i
            while j < n and mute[j]:
                j += 1
            k = max(1, j - i - 2 * MUTE_PAD)           # without the edges' widening
            if k / 100 >= min_s:
                out.append(dict(t_s=round((i + (MUTE_PAD if i > 0 else 0)) / 100, 2), ms=round(10.0 * k, 0)))
            i = j
        else:
            i += 1
    return out


def _demod(x, fs, hz, bw=STEP_BW, dt=STEP_DT, chunk=1 << 20, mute=None):
    """(times, unwrapped phase, amplitude) of the line at `hz`: mixed to zero, averaged over 10-ms blocks (100 Hz),
    low-passed to bw (Butterworth, forward and back) and read every dt. Blocks in a gap (`mute`, per block) are left
    out rather than counted as zero -- the low-pass of the rest, divided by the low-pass of where there was sound -- and
    where under half the filter's weight had sound the amplitude is 0 (not clear)."""
    from scipy.signal import butter, sosfiltfilt
    blk = int(round(fs / 100))
    n = len(x) // blk * blk
    out = np.empty(n // blk, complex)
    for s0 in range(0, n, chunk // blk * blk):
        s1 = min(n, s0 + chunk // blk * blk)
        t = np.arange(s0, s1, dtype=np.float64) / fs
        z = x[s0:s1] * np.exp(-2j * np.pi * ((hz * t) % 1.0))
        out[s0 // blk:s1 // blk] = z.reshape(-1, blk).mean(axis=1)
    sos = butter(4, bw, fs=100.0, output="sos")
    if mute is not None and len(mute) >= len(out) and mute[:len(out)].any():
        m = (~mute[:len(out)]).astype(float)
        w = sosfiltfilt(sos, m)
        y = (sosfiltfilt(sos, out.real * m) + 1j * sosfiltfilt(sos, out.imag * m)) / np.maximum(w, 1e-3)
        y[w < 0.5] = 0.0
    else:
        y = sosfiltfilt(sos, out.real) + 1j * sosfiltfilt(sos, out.imag)
    step = int(round(dt * 100))
    y = y[::step]
    tt = (np.arange(len(y)) * step + 0.5) * blk / fs
    return tt, np.unwrap(np.angle(y)), np.abs(y)


def _jumps(tt, ph, amp, w=STEP_W, g=STEP_G):
    """At every instant, the phase on the right's line less the left's, at the instant (wrapped to +-pi), the scatter of
    both fits, and whether the carrier is clear on both sides: (instants, jump, noise, clear)."""
    from numpy.lib.stride_tricks import sliding_window_view as win
    dt = tt[1] - tt[0]
    nw, ng = max(4, int(round(w / dt))), max(1, int(round(g / dt)))
    if len(tt) < 2 * (nw + ng) + 1:
        return (np.empty(0),) * 4
    db = 20 * np.log10(amp + 1e-30)
    med = np.median(db)
    X = np.arange(nw) - (nw - 1) / 2
    W = win(ph, nw)                                  # W[i] = ph[i:i + nw]
    A = win(np.abs(db - med) <= STEP_CLEAR, nw).all(axis=1)
    mean = W.mean(axis=1)
    slope = (W * X).sum(axis=1) / (X * X).sum()
    res = np.sqrt(np.maximum(((W - mean[:, None] - slope[:, None] * X) ** 2).sum(axis=1) / (nw - 2), 0))
    idx = np.arange(nw + ng, len(tt) - nw - ng)
    L, R = idx - ng - nw, idx + ng                  # window starts
    cL, cR = (nw + 1) / 2 + ng, -((nw - 1) / 2 + ng)   # the instant, in each window's own centred X
    left = mean[L] + slope[L] * cL
    right = mean[R] + slope[R] * cR
    jump = (right - left + np.pi) % (2 * np.pi) - np.pi
    clear = A[L] & A[R]
    noise = np.hypot(res[L], res[R])
    fill = np.where(clear, noise, np.median(noise[clear]) if clear.any() else np.median(noise))
    from scipy.ndimage import median_filter
    run = median_filter(fill, size=2 * int(round(STEP_NOISE_S / dt)) + 1, mode="nearest")
    return tt[idx], jump, run, clear


def _carriers(fams, ls):
    """Candidate steady lines to follow: [(hz, family)] from the clocks found (frame comb, supplies, clock families,
    held series), each harmonic known at full resolution."""
    out = []
    fr = fams.get("frame")
    if fr:
        ks = (fr.get("refined") or {}).get("ks") or [m["k"] for m in fr["members"] if m["k"] <= 8]
        out += [(k * fr["hz"], "the video's frame rate") for k in ks]
    for key, name in (("bus", "the 400-Hz power"), ("mains", "the mains")):
        b = fams.get(key)
        if b:
            if b.get("weak"):
                # found by its summed comb, not its lines: a carrier only where a line stands (its unheard harmonics
                # had made one-source steps in 37 of 593 Argyle pieces, 9 before)
                ks = [m["k"] for m in b["members"] if m.get("hz") is not None]
            else:
                ks = (b.get("refined") or {}).get("ks") or [m["k"] for m in b["members"]]
            out += [(k * b["f0_hz"], name) for k in ks]
    for c in fams.get("clocks", []):
        ks = (c.get("comb") or {}).get("ks") or [m["k"] for m in c["members"]]
        out += [(k * c["f0_hz"], f"a steady family on {c['f0_hz']:.2f} Hz") for k in ks[:24]]
    for s in fams.get("series", []):
        if s.get("held") and not s.get("clock"):
            out += [(k * s["comb"]["f0_hz"], f"a harmonic series on {s['f0_hz']:.2f} Hz") for k in s["comb"]["ks"][:12]]
    out = [(hz, f) for hz, f in out if BAND[0] <= hz <= min(COMB_TOP, STEP_MAX_HZ)]
    # a carrier with another line within 2 STEP_BW beats with it (two supplies 0.2 Hz apart: PR107)
    others = [L["hz"] for L in ls] + [hz for hz, _ in out]
    return [(hz, f) for hz, f in out if sum(abs(o - hz) < 2 * STEP_BW for o in others) <= 2]


def _phase_blocks(x, fs, hz, lo, hi, blk=PLACE_BLK, mute=None):
    """A carrier's phase in blocks of blk s over [lo, hi): (block centres, unwrapped phase, its noise a block -- the
    robust spread of second differences over sqrt 6, which a step or a slow wander barely moves -- and the blocks with
    sound). Unwrapped against its own 50-ms running mean, so that one noisy block cannot slip the rest a whole turn."""
    a, b = max(0, int(round(lo * fs))), min(len(x), int(round(hi * fs)))
    h = max(1, int(round(blk * fs)))
    nb = (b - a) // h
    if nb < 8:
        return None
    t = np.arange(a, a + nb * h, dtype=np.float64) / fs
    c = (np.asarray(x[a:a + nb * h], float) * np.exp(-2j * np.pi * ((hz * t) % 1.0))).reshape(nb, h).mean(axis=1)
    tb = (a + (np.arange(nb) + 0.5) * h) / fs
    ref = np.unwrap(np.angle(np.convolve(c, np.ones(5) / 5, "same")))
    ph = ref + (np.angle(c) - ref + np.pi) % (2 * np.pi) - np.pi
    d2 = np.diff(ph, 2)
    noise = float(1.4826 * np.median(np.abs(d2 - np.median(d2)))) / np.sqrt(6)
    ok = np.ones(nb, bool)
    if mute is not None and len(mute):                # a gap's blocks (10-ms blocks of `_mutes`) carry no phase
        mb = (tb * 100).astype(int)
        ok = ~np.asarray(mute)[np.clip(mb, 0, len(mute) - 1)]
    return tb, ph, noise, ok


def _place_step(x, fs, hzs, t_s, mute=None, half=PLACE_HALF, span=PLACE_SPAN, blk=PLACE_BLK, deg=PLACE_DEG):
    """A step's instant from the carriers `hzs` (IDEAS Ac12): each carrier's phase in blk-s blocks over t_s +- (half +
    span), fitted with a polynomial (its wander) plus a jump at a trial instant (every block edge within `half` of t_s);
    the carriers' residuals, each over its own variance at its best instant, summed (a chi-square). The instant is where
    that sum is least, refined between block edges by the parabola through its three lowest points; its error is
    where the sum rises by 1 (at least a block over sqrt 12). {t_s, t_err_s, chi_drop (the jump against none there),
    used (carriers placing it), at_edge} or None where no carrier is steady enough at these blocks."""
    lo, hi = t_s - half - span, t_s + half + span
    use = []
    for hz in hzs:
        r = _phase_blocks(x, fs, hz, lo, hi, blk, mute)
        if r is not None and r[2] <= PLACE_NOISE and r[3].sum() >= 4 * (deg + 2):
            use.append(r + (hz,))
    if not use:
        return None
    n = min(len(u[0]) for u in use)
    tb = use[0][0][:n]
    edges = tb[(tb >= t_s - half) & (tb <= t_s + half)] - blk / 2
    if len(edges) < 3:
        return None
    rss = np.zeros((len(use), len(edges)))
    rss0 = np.zeros(len(use))
    dof = np.zeros(len(use))
    beta = np.zeros((len(use), len(edges)))         # each carrier's jump at each trial edge, and its variance factor
    hhs = np.ones((len(use), len(edges)))
    for k, (tbk, ph, _, ok, _hz) in enumerate(use):
        tt, ph, ok = (tbk[:n] - t_s) / (half + span), ph[:n], ok[:n]
        P = np.column_stack([tt ** p for p in range(deg + 1)])[ok]
        y = ph[ok]
        Q, _ = np.linalg.qr(P)
        r0 = y - Q @ (Q.T @ y)
        rss0[k] = float(r0 @ r0)
        H = (tbk[:n][ok][:, None] > edges[None, :]).astype(float)      # the jump at each trial edge ...
        Hr = H - Q @ (Q.T @ H)                                          # ... less what the polynomial explains
        hh = (Hr * Hr).sum(axis=0)
        proj = (Hr * r0[:, None]).sum(axis=0)
        rss[k] = rss0[k] - np.where(hh > 1e-12, proj ** 2 / np.maximum(hh, 1e-12), 0.0)
        beta[k] = proj / np.maximum(hh, 1e-12)
        hhs[k] = np.maximum(hh, 1e-12)
        dof[k] = max(1, int(ok.sum()) - deg - 2)
    var = np.maximum(rss.min(axis=1), 1e-12) / dof
    chi = (rss / var[:, None]).sum(axis=0)
    chi0 = float((rss0 / var).sum())
    i = int(np.argmin(chi))
    t0 = float(edges[i])
    if 0 < i < len(edges) - 1:                       # between edges: the parabola's vertex, within half a block
        a_, b_, c_ = chi[i - 1], chi[i], chi[i + 1]
        den = a_ - 2 * b_ + c_
        if den > 0:
            t0 += float(np.clip(0.5 * (a_ - c_) / den, -0.5, 0.5)) * blk
    within = edges[chi <= chi[i] + 1.0]
    err = max(blk / np.sqrt(12), 0.5 * float(within.max() - within.min()) if len(within) else blk)
    return dict(t_s=float(t0), t_err_s=float(err), chi_drop=round(chi0 - float(chi[i]), 1), used=len(use),
                at_edge=bool(i in (0, len(edges) - 1)), hz=[float(u[4]) for u in use],
                jump_rad=[float(b) for b in beta[:, i]], jump_err_rad=[float(np.sqrt(v / h)) for v, h in zip(var, hhs[:, i])])


def timing(x, fams, ls=(), fs=FS):
    """Timing steps in the sound, from the phase of its steady lines: {carriers, families, clear_share, sigma_ms,
    floor_ms, steps, period, record_s}. Each carrier's jumps are scaled by its own spread over the record (median
    absolute deviation), so a carrier's heavy tails are taken as they are. At an instant where some carrier jumps 4 times
    that, and that is the most marked instant within STEP_W + STEP_G, the step dt is the one that makes the most carriers'
    jumps best against a step of none -- the likelihood ratio over a grid of dt, each carrier's jump less 2 pi f dt
    wrapped, a carrier off by more than 3 of its errors counted as off and no worse -- refitted on the carriers that
    agree within 3 errors. A step: that ratio at least STEP_Z squared (z, its root), on two carriers or more. Each
    step: {t_s, dt_ms, z, chi2_p, carriers, agree, families, against, timing (two independent families agree)}.
    `floor_ms` is the smallest step it would call where all carriers are clear. None where no line is steady enough."""
    from scipy.stats import chi2
    x = np.asarray(x, float)
    cand = _carriers(fams, ls)
    if not cand or len(x) < 4 * (STEP_W + STEP_G) * fs:
        return None
    mute = _mutes(x, fs)
    tracks = []
    for hz, fam in cand:
        tt, ph, amp = _demod(x, fs, hz, mute=mute)
        t, j, n, c = _jumps(tt, ph, amp)
        if not len(t) or not c.any():
            continue
        zc = j / np.maximum(n, 1e-4)
        k = max(1.0, 1.4826 * float(np.median(np.abs(zc[c]))))
        spread = 1.4826 * float(np.median(np.abs(j[c])))            # a carrier whose jumps scatter widely is no clock
        if spread <= STEP_MAX_NOISE:
            tracks.append(dict(hz=hz, family=fam, t=t, jump=j, noise=np.maximum(n, 1e-4) * k, clear=c, spread=spread))
    tracks.sort(key=lambda q: (q["spread"] > 0.3, q["hz"]))     # the steady ones, lowest first: they place dt
    keep, per = [], {}
    for q in tracks:
        if per.get(q["family"], 0) < STEP_PER_FAMILY and len(keep) < STEP_CARRIERS:
            keep.append(q)
            per[q["family"]] = per.get(q["family"], 0) + 1
    if len(keep) < 2:
        return None
    keep.sort(key=lambda q: q["hz"])
    n = min(len(q["t"]) for q in keep)
    t = keep[0]["t"][:n]
    om = np.array([2 * np.pi * q["hz"] for q in keep])
    J = np.array([q["jump"][:n] for q in keep])
    S = np.array([q["noise"][:n] for q in keep])
    C = np.array([q["clear"][:n] for q in keep])
    Z = np.where(C, J / S, 0.0)
    score = (Z ** 2).sum(axis=0)
    clear = C.sum(axis=0) >= 2
    marked = np.flatnonzero((np.abs(Z) >= 4).any(axis=0) & (C.sum(axis=0) >= 2))
    radius = 2 * (STEP_W + STEP_G)                   # a step's side-lobes reach this far (the fits, and the low-pass's smear)
    peaks = []                                       # the most marked instant within `radius`
    for i in marked[np.argsort(-score[marked])]:
        if all(abs(t[i] - t[q]) > radius for q in peaks):
            peaks.append(i)

    def best_dt(i):
        on = np.flatnonzero(C[:, i])
        if len(on) < 2:
            return None
        span = 0.5 / (om[on].min() / (2 * np.pi))
        grid = np.linspace(-span, span, 4001)
        zj = (J[on, i] / S[on, i])[:, None]
        rr = ((J[on, i][:, None] - om[on][:, None] * grid[None, :] + np.pi) % (2 * np.pi) - np.pi) / S[on, i][:, None]
        lr = (zj ** 2 - np.minimum(rr ** 2, 9.0)).sum(axis=0)     # a carrier off by over 3 errors adds no more
        g = int(np.argmax(lr))
        return on, grid[g], float(lr[g])

    # the same search at instants with no step marked near them, every second: its largest ratio there is what the
    # search finds by itself among these carriers (with high lines, many dt fit some of them by accident)
    away = []
    marked_t = t[marked] if len(marked) else np.array([])
    for i in range(0, n, max(1, int(round(1.0 / (t[1] - t[0]))))):
        if C[:, i].sum() >= 2 and (not len(marked_t) or np.min(np.abs(marked_t - t[i])) > radius):
            away.append(i)
    null = [b[2] for b in (best_dt(i) for i in away) if b]
    null_top = float(np.percentile(null, 99)) if len(null) >= 20 else None
    threshold = max(STEP_Z ** 2, STEP_NULL * null_top) if null_top is not None else STEP_Z ** 2
    steps = []
    for i in sorted(peaks):
        b = best_dt(i)
        if b is None:
            continue
        on, d0, lr0 = b
        r = (J[on, i] - om[on] * d0 + np.pi) % (2 * np.pi) - np.pi
        agree = on[np.abs(r) <= 3 * S[on, i]]
        if len(agree) < 2 or lr0 < threshold:      # the step against none, as a likelihood ratio (z = its root)
            continue
        unw = om[agree] * d0 + ((J[agree, i] - om[agree] * d0 + np.pi) % (2 * np.pi) - np.pi)
        wa = (om[agree] / S[agree, i]) ** 2
        dt = float(np.sum(wa * unw / om[agree]) / np.sum(wa))
        sig = float(1 / np.sqrt(np.sum(wa)))
        chi = float(np.sum(((unw - om[agree] * dt) / S[agree, i]) ** 2))
        # a carrier bears witness only where the step it is asked to show stands 3 of its errors out of its noise
        # -- wrapped: a step of a whole number of a carrier's periods moves its phase by nothing it can show
        witness = [q for q in on if abs((om[q] * dt + np.pi) % (2 * np.pi) - np.pi) >= 3 * S[q, i]]
        fams_ag = sorted({keep[q]["family"] for q in agree if q in witness})
        against = sorted({keep[q]["family"] for q in witness if q not in set(agree)})
        lowest = min((keep[q]["hz"] for q in agree), default=None)
        # the instant placed on the agreeing carriers' own phase (Ac12); the scan's instant where they cannot place it
        pl = None
        for blk_ in PLACE_BLKS:                      # the shortest blocks in which some carrier is steady enough
            try:
                pl = _place_step(x, fs, [keep[q]["hz"] for q in agree], float(t[i]), mute, blk=blk_)
            except Exception:                        # the scan's instant stands without it
                pl = None
            if pl is not None:
                pl["blk_s"] = blk_
                break
        placed = pl is not None and not pl["at_edge"] and abs(pl["t_s"] - float(t[i])) <= PLACE_REACH
        dt_pl = None
        if placed:                                   # dt from the jumps at the placed instant, each on the branch nearest
            w_, v_ = [], []                          # the scan's dt (a carrier knows dt only modulo its own period)
            for hz, jr, je in zip(pl["hz"], pl["jump_rad"], pl["jump_err_rad"]):
                o_ = 2 * np.pi * hz
                v_.append((jr + 2 * np.pi * np.round((o_ * dt - jr) / (2 * np.pi))) / o_)
                w_.append((o_ / max(je, 1e-6)) ** 2)
            dt_pl = float(np.sum(np.array(w_) * np.array(v_)) / np.sum(w_))
        steps.append(dict(t_s=round(pl["t_s"], 4) if placed else round(float(t[i]), 2),
                          t_err_s=round(float(pl["t_err_s"]), 4) if placed else STEP_SCAN_ERR,
                          t_scan_s=round(float(t[i]), 2), placed=placed,
                          place_chi=None if pl is None else pl["chi_drop"], place_blk_s=None if pl is None else pl["blk_s"],
                          dt_ms=round(1e3 * (dt_pl if (STEP_DT_PLACED and dt_pl is not None) else dt), 4),
                          err_ms=round(1e3 * sig, 4), dt_scan_ms=round(1e3 * dt, 4),
                          dt_placed_ms=None if dt_pl is None else round(1e3 * dt_pl, 4),
                          ambiguity_ms=None if not lowest else round(1e3 / lowest, 3),   # dt is known modulo this: the
                          # period of the lowest carrier that agrees (a 3.3-ms cut on PR113's 176.6-Hz lines read -2.7)
                          z=round(float(np.sqrt(lr0)), 1),
                          chi2_p=float(f"{chi2.sf(chi, max(1, len(agree) - 1)):.3g}"), carriers=int(len(on)),
                          agree=int(len(agree)), families=fams_ag, against=against,
                          consistent=True, timing=len(fams_ag) >= 2))
    Sm = np.array([float(np.median(q["noise"][:n][q["clear"][:n]])) for q in keep])
    sig_all = 1 / np.sqrt(np.sum((om / Sm) ** 2))
    res = dict(carriers=[dict(hz=round(q["hz"], 3), family=q["family"], spread_rad=round(q["spread"], 3)) for q in keep],
               families=sorted({q["family"] for q in keep}), clear_share=round(float(clear.mean()), 3),
               record_s=round(len(x) / fs, 2), sigma_ms=round(1e3 * sig_all, 5),
               floor_ms=round(1e3 * np.sqrt(threshold) * sig_all, 4), ambiguity_ms=round(1e3 / (om.min() / (2 * np.pi)), 3),
               threshold_z=round(float(np.sqrt(threshold)), 1), null_z99=None if null_top is None else round(np.sqrt(null_top), 1),
               steps=steps, period=None, gaps=_gaps(mute))
    dts = np.full(n, np.nan)
    tim = [q for q in steps if q["timing"]]
    res["period"] = _period(tim if len(tim) >= 3 else steps, t, dts, clear)
    return res


def _period(steps, t=None, dt=None, clear=None):
    """Steps on one period: the period P that the step times fit best as offset + n P (each within PERIOD_TOL), from
    the gaps between them, refitted on the steps on it. {p_s, offset_s, steps_on, marks, dt_ms_median, missing} or None
    (under three steps on one period). `marks` counts every mark of the period inside the record's readable span;
    `missing`, those with no step called (masked by a loud event, or too small there)."""
    if len(steps) < 3:
        return None
    ts = np.array([q["t_s"] for q in steps])
    best = None
    for P in sorted({round(float(g), 2) for g in np.diff(ts)} | {round(float(g) / m, 2) for g in np.diff(ts) for m in (2, 3)}):
        if P < 1.0:
            continue
        for t0 in ts:
            k = np.round((ts - t0) / P)
            on = np.abs(ts - (t0 + k * P)) <= PERIOD_TOL
            if on.sum() >= 3:
                Pf = float(np.polyfit(k[on], ts[on], 1)[0])
                span = (ts[on].max() - ts[on].min()) / Pf + 1          # marks between its first and last step
                sc = (int(on.sum()), -(span - on.sum()), P)             # most steps on it, then fewest marks missed
                if best is None or sc > best[0]:
                    best = (sc, Pf, float(t0), on)
    if best is None:
        return None
    _, P, t0, on = best
    k = np.round((ts[on] - t0) / P)
    off = float(np.polyfit(k, ts[on], 1)[1]) % P
    lo, hi = (t[0], t[-1]) if t is not None and len(t) else (ts.min(), ts.max())
    marks = [m for m in np.arange(off, hi + PERIOD_TOL, P) if m >= lo - PERIOD_TOL]
    out = dict(p_s=round(P, 3), offset_s=round(off, 2), steps_on=int(on.sum()), marks=len(marks),
               missing=len(marks) - int(on.sum()),
               dt_ms_median=round(float(np.median([q["dt_ms"] for q, o in zip(steps, on) if o])), 4))
    fit = _period_fit(steps, on, P, t0)
    if fit:
        out.update(fit)
    # the chance of so many steps on one period by accident (Ac11's test, on the steps): given the two that set it, each
    # other mark holds one of the record's steps within the window a step had to fall in, at the record's own rate of
    # steps, over every (gap, m) period and anchor `_period` tries
    from scipy.stats import binom
    T = max(1e-6, float(hi - lo))
    tol = fit["tol_s"] if fit else PERIOD_TOL
    h = fit["placed"] if fit else int(on.sum())
    pp = 1 - np.exp(-2 * tol * len(steps) / T)
    trials = 3 * len(steps) * (len(steps) - 1)
    out["chance"] = float(f"{min(1.0, trials * float(binom.sf(h - 3, max(1, len(marks) - 2), pp))):.3g}") if h >= 3 else 1.0
    # pieces of a whole number of seconds that each lost the step: P + dt (+ n times the lowest carrier's period, which
    # dt is known only modulo) -- D009's 19.98825 s and -4.715 ms on its 60-Hz mains give 20.000 s with n = 1 (the
    # PURSUE analysis's audio_vs_picture.md), so the period ties the step's size to its spacing, as one source's own
    # phase jumps would not
    amb = [q.get("ambiguity_ms") for q, o in zip(steps, on) if o and q.get("ambiguity_ms")]
    if fit and amb:
        A_ = float(np.median(amb)) * 1e-3
        dts = np.array([q["dt_ms"] for q, o in zip(steps, on) if o]) * 1e-3
        dt_err = 1.2533 * float(np.std(dts, ddof=1)) / np.sqrt(len(dts)) if len(dts) > 2 else A_
        err = float(np.hypot(fit["p_err_s"], dt_err))
        cands = [(n_, fit["p_s"] + float(np.median(dts)) + n_ * A_) for n_ in range(-PIECE_N, PIECE_N + 1)]
        n_, L = min(cands, key=lambda c: abs(c[1] - round(c[1] / PIECE_UNIT) * PIECE_UNIT))
        if round(L / PIECE_UNIT) >= 1 and abs(L - round(L / PIECE_UNIT) * PIECE_UNIT) <= PIECE_SIGMAS * err \
                and err <= PIECE_MAX_ERR:
            out["piece"] = dict(s=round(L, 6), err_s=round(err, 6), whole_s=round(L / PIECE_UNIT) * PIECE_UNIT,
                                lost_ms=round(1e3 * (float(np.median(dts)) + n_ * A_), 3), periods_added=n_,
                                chance=round(min(1.0, (2 * PIECE_N + 1) * 2 * PIECE_SIGMAS * err / PIECE_UNIT), 4))
    return out


def _period_fit(steps, on, P, t0):
    """The period refitted on the steps' placed instants, each weighed by its error (Ac12): {p_s, p_err_s, offset_s,
    offset_err_s, rms_ms, placed} -- the errors scaled by the scatter where it is wider than they say, and a step
    further than PERIOD_SIGMAS of its errors from its mark left out once. None where under three of the steps on the
    period were placed."""
    idx = [i for i, o in enumerate(on) if o and steps[i].get("placed")]
    if len(idx) < 3:
        return None
    ts = np.array([steps[i]["t_s"] for i in idx])
    es = np.array([max(1e-4, steps[i].get("t_err_s") or STEP_SCAN_ERR) for i in idx])
    k = np.round((ts - t0) / P)
    for left_out in (False, True):
        if len(set(k)) < 3:
            return None
        A = np.column_stack([np.ones_like(k), k]) / es[:, None]
        cov = np.linalg.inv(A.T @ A)
        c = cov @ (A.T @ (ts / es))
        r = ts - (c[0] + c[1] * k)
        scale = max(1.0, float(np.sqrt(np.sum((r / es) ** 2) / max(1, len(ts) - 2))))
        keep = np.abs(r) <= PERIOD_SIGMAS * scale * es
        if keep.all() or left_out:
            break
        ts, es, k = ts[keep], es[keep], k[keep]
    # the mark nearest the record's start (it may lie before it): k0 periods from mark 0 of the fit
    k0 = -np.round(c[0] / c[1])
    v = np.array([1.0, k0])
    return dict(p_s=round(float(c[1]), 6), p_err_s=round(float(scale * np.sqrt(cov[1, 1])), 6),
                offset_s=round(float(c[0] + k0 * c[1]), 4), offset_err_s=round(float(scale * np.sqrt(v @ cov @ v)), 4),
                rms_ms=round(1e3 * float(np.sqrt(np.mean(r ** 2))), 2), placed=int(len(ts)),
                tol_s=round(float(PERIOD_SIGMAS * scale * np.median(es)), 4))


def timing_said(r):
    """The timing scan, said (for `finding`)."""
    if not r:
        return ""
    fams = ", ".join(r["families"])
    head = (f"Timing, from the phase of {len(r['carriers'])} steady lines ({fams}): clear over {100 * r['clear_share']:.0f} % "
            f"of the record")
    steps = [q for q in r["steps"] if q["consistent"]]
    timing_ = [q for q in steps if q["timing"]]
    quiet = [g for g in r.get("gaps", []) if all(abs(q["t_s"] - g["t_s"]) > 0.6 for q in steps)]
    gaps = ""
    if quiet:
        at = ", ".join(f"{g['t_s']:.1f} s ({g['ms']:.0f} ms)" for g in quiet[:6])
        gaps = (f" The sound falls silent at {at}{' and more' if len(quiet) > 6 else ''}, and the lines run on across "
                f"{'it' if len(quiet) == 1 else 'each'} unbroken: muted there, with no time lost.")
    if not steps:
        return head + f"; no timing step of {r['floor_ms']:.3f} ms or more where they are clear." + gaps
    pr = r.get("period")
    txt = head + f"; {len(steps)} step{'s' if len(steps) != 1 else ''} on which the lines agree"
    if timing_:
        dts = ", ".join(format(q["dt_ms"], "+.3f") for q in timing_[:6])
        ats = ", ".join(format(q["t_s"], ".1f") for q in timing_[:6])
        amb = min((q.get("ambiguity_ms") or 1e9) for q in timing_[:6])
        txt += (f", {len(timing_)} of them on lines of independent sources -- the sound itself was cut or rejoined "
                f"(dt {dts} ms at {ats} s; each known only modulo the period of its lowest line, here {amb:.2f} ms or more)")
    else:
        txt += " but each on one source's lines only (a timing step, or that source's own jump: one source cannot tell)"
    if pr and pr.get("p_err_s") is not None:
        txt += (f"; on a period of {pr['p_s']:.4f} +- {pr['p_err_s']:.4f} s, its marks at {pr['offset_s']:+.3f} +- "
                f"{pr['offset_err_s']:.3f} s and every period after ({pr['steps_on']} of its {pr['marks']} marks called, "
                f"placed on the lines to {pr['rms_ms']:.1f} ms rms; median step {pr['dt_ms_median']:+.3f} ms; so many on "
                f"one period by accident: {pr['chance']:.1g})")
        if pr["chance"] <= PERIOD_P:
            txt += ": the sound was processed in pieces that long and joined"
        pc = pr.get("piece")
        if pc:
            txt += (f". Period and step together fit pieces of {pc['whole_s']:g} s that each lost "
                    f"{pc['lost_ms']:+.3f} ms ({pc['s']:.4f} +- {pc['err_s']:.4f} s"
                    + (f", the step taken {pc['periods_added']:+d} of its lowest line's periods" if pc["periods_added"] else "")
                    + f"; a fit this close to a whole second by accident: {pc['chance']:.2g})")
    elif pr:
        txt += (f"; on a period of {pr['p_s']:.3f} s from {pr['offset_s']:.2f} s ({pr['steps_on']} of its {pr['marks']} marks "
                f"called, median step {pr['dt_ms_median']:+.3f} ms): the sound was processed in pieces that long and joined")
    return txt + "." + gaps


def timing_plainly(r):
    """The timing scan in plain words, where it found joins; else None."""
    if not r:
        return None
    t = [q for q in r["steps"] if q["timing"]]
    pr = r.get("period")
    if not t and not pr:
        return None
    if pr and pr.get("chance", 0.0) <= PERIOD_P:
        return (f"The sound was cut into pieces {pr['p_s']:.1f} seconds long and joined again: at every join each steady "
                f"tone skips forward by the same small time, about {abs(pr['dt_ms_median'] or 0):.2f} thousandths of a "
                "second, as when a little of the sound is lost at each join.")
    if not t:
        return None
    ats = ", ".join(format(q["t_s"], ".1f") for q in t[:6])
    return (f"The sound skips at {ats} seconds: every steady tone jumps there by the "
            "same small time, as when sound is cut out or joined.")


# ---- chunk marks: the joins seen in the level, placed to the sample (IDEAS Ac11, 2026-11-27) ------------------
# A sound processed in pieces and joined again can leave a mark at each join in the level itself: on PURSUE's PR36,
# PR44 and PR113 and AARO's PR-002 (the PURSUE analysis's audio_crew_speech.md) the level falls 12-36 dB within a
# quarter of a millisecond every 19.99929 s, exactly, and comes back over 2-20 ms (a fade-in from nought, as a
# decoder's first frame of a piece encoded on its own makes; on PR44's left channel a steady offset falls to nought and
# ramps back). Pieces of 20.000 s that each lose 0.71 ms (34 samples at 48 kHz) join 19.99929 s apart: PR113's clock
# lines step by +0.74 ms at the same joins. The marks show only where the background is steady: on the quiet channel of
# a two-channel file whose other channel carries speech (PR44, PR-002) they are lost in the mix, so each channel is read
# on its own at the file's own rate; speech, music, or loud sound brings drops of its own many times a second (3-60 a
# second on the NASA tapes, PR072, PR117-PR119, AARO's Satellite and Gimbal), and such a channel is not read. The marks
# are found blind: every drop's instant, then the period on which the most of them fall, with the chance of so many
# from the channel's own rate of drops, counted over every period tried.
MARK_BLK = 0.00025    # s: the level is read in blocks this long (12 samples at 48 kHz)
MARK_REF_S = 0.020    # s: a drop is measured against the median level of this much before it
MARK_DB = 12.0        # dB: the mean level over the next MARK_AFTER_S this far under that median is a drop (the marks:
MARK_AFTER_S = 0.001  # s   12-36 dB)
MARK_MIN_B = 6        # samples a block holds at least, and the next MARK_AFTER_N at least: at 8 kHz (ENF-WHU's phone
MARK_AFTER_N = 24     # recordings) two-sample blocks fell 12 dB by chance 11-18 times a second; 48 kHz unchanged
MARK_ABRUPT_DB = 6.0  # dB: ... and the block before it still within this of the median (a fall within one block)
MARK_BACK_S = 0.040   # s: ... and the level back within MARK_BACK_DB of the median within this (a notch: the marks come
MARK_BACK_DB = 3.0    # back in 2-20 ms; the end of a sound, or a mute, does not)
MARK_FLOOR_DBFS = -120.0  # a channel whose level before a drop is under this is digital silence there
MARK_MERGE_S = 0.005  # s: drops closer than this are one
MARK_PLACE_S = 0.0005  # s: a drop's sample: where the energy over this before it most exceeds the energy over this after
MARK_RATE_MAX = 2.0   # drops a second: a channel with more (speech, music, loud sound) cannot show marks; not read. The
                      # channels with marks hold 0.04-0.12 a second (PR36, PR44, PR113, PR-002's quiet one)
MARK_P_MIN = 1.0      # s: a period this long at least (a codec's or a video's frames are other readings)
MARK_M = 3            # a period is tried at each drop-to-drop gap over 1, 2 and 3 (marks missing between them)
MARK_TOL = 0.0003     # s: a drop on the period lies within this of its mark (the marks of PR36, PR44, PR113 and
                      # PR-002 scatter 0.03-0.09 ms rms about their period)
MARK_MIN = 3          # drops a period needs
MARK_P = 1e-3         # the chance of so many drops on one period from the channel's own rate, over all periods tried
MARK_TOP = 200        # candidate periods followed (those that the most drop-to-drop gaps vote for)
MARK_ANCHORS = 8      # ... each grown out from at most this many of its voters' drops
MARK_SIMS = 199       # a period called is held to the channel's own rate once more, by simulation: this many records
MARK_SIMS_P = 0.01    # of as many drops at random instants, of which at most this share may do as well (the binomial
                      # bound alone called 1 of 200 random records of 1 drop a second over 60 s)
MARK_SUB_DB = 4.0     # dB: a mark between the deep ones (PR113's odd joins fall 4-8 dB over 1 ms) ...
MARK_SUB_NULL = 2000  # ... counted against the same fall at this many of the record's own instants
MARK_SUB_Q = 0.99     # ... a mark stands where its fall exceeds this quantile of theirs


def _decode_channel(path, ch, fs, t0=0.0, seconds=None):
    """One channel of the first audio stream at fs (the file's own rate), from t0 for at most `seconds`: float32."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if t0:
        cmd += ["-ss", f"{t0:.3f}"]
    cmd += ["-i", str(path)]
    if seconds:
        cmd += ["-t", f"{seconds:.3f}"]
    cmd += ["-map", "0:a:0", "-af", f"pan=mono|c0=c{int(ch)}", "-ar", str(int(fs)), "-f", "f32le", "-"]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise FileNotFoundError(f"{Path(path).name}: ffmpeg could not decode channel {ch}")
    return np.frombuffer(p.stdout, dtype="<f4")


def _block_levels(x, fs):
    """(dB levels of MARK_BLK blocks, block length in samples)."""
    B = max(MARK_MIN_B, int(round(fs * MARK_BLK)))
    n = len(x) // B
    xr = np.asarray(x[:n * B], np.float32).reshape(n, B)
    return 10 * np.log10(np.einsum("ij,ij->i", xr, xr, dtype=np.float64) / B + 1e-30), B


def _mark_drops(x, fs):
    """The channel's drops: [(sample, depth_db)], each a fall of MARK_DB within one block under the median of the
    MARK_REF_S before it, back within MARK_BACK_DB of it within MARK_BACK_S, its instant placed to the sample."""
    from scipy.ndimage import median_filter
    lev, B = _block_levels(x, fs)
    n = len(lev)
    blk = B / fs                                     # MARK_BLK, or longer at a low rate
    nr = 2 * int(round(MARK_REF_S / blk / 2))
    na = max(1, int(round(max(MARK_AFTER_S, MARK_AFTER_N / fs) / blk)))
    nb = int(round(MARK_BACK_S / blk))
    if n < 2 * (nr + nb):
        return []
    med = median_filter(lev, size=nr + 1, mode="nearest")      # med[j]: the median of blocks j - nr/2 .. j + nr/2
    ref = np.full(n, -np.inf)
    ref[nr + 1:] = med[nr // 2:n - nr // 2 - 1]                # ref[i]: the median of blocks i - nr - 1 .. i - 1
    after = np.full(n, np.inf)
    after[:n - na + 1] = np.convolve(lev, np.ones(na) / na, mode="valid")
    prev = np.r_[np.inf, lev[:-1]]
    cand = np.flatnonzero((ref - after >= MARK_DB) & (prev >= ref - MARK_ABRUPT_DB) & (ref > MARK_FLOOR_DBFS))
    cand = cand[(cand > nr) & (cand < n - nb)]
    out, last = [], -10 ** 12
    w = max(2, int(round(MARK_PLACE_S * fs)))
    for i in cand:
        if i - last < MARK_MERGE_S / blk or not np.any(lev[i + 1:i + nb] >= ref[i] - MARK_BACK_DB):
            continue
        last = i
        a, b = max(w, (i - 1) * B), min(len(x) - w, (i + 2) * B)
        if b <= a:
            continue
        seg = np.asarray(x[a - w:b + w], np.float64) ** 2
        c = np.cumsum(np.r_[0.0, seg])
        nn = np.arange(w, w + b - a)                 # positions in seg
        ratio = (c[nn] - c[nn - w] + 1e-30) / (c[nn + w] - c[nn] + 1e-30)
        out.append((int(a + int(np.argmax(ratio))), float(ref[i] - after[i])))
    return out


def _mark_period(ts, T):
    """The period on which the most drops (times ts, s) fall: each drop-to-drop gap over m = 1..MARK_M votes for a
    period; the MARK_TOP periods most voted for are grown out from their voters' drops, refitted on the drops they gather
    (within MARK_TOL of a mark). The chance: given the two drops that set it, each other mark inside the record holds a
    drop by accident at the channel's own rate of drops (a binomial), times the number of (gap, m) periods there were to
    try. {p_s, p_err_s, offset_s (the mark nearest the record's start), offset_err_s, hits, marks, rms_ms, chance, times,
    ks, trials, rate_per_s} or None."""
    from scipy.stats import binom
    ts = np.sort(np.asarray(ts, float))
    N = len(ts)
    pmax = T / (MARK_MIN - 1)
    if N < MARK_MIN or pmax < MARK_P_MIN:
        return None
    lam = N / T
    p = 1 - np.exp(-lam * 2 * MARK_TOL)
    ii, jj = np.triu_indices(N, 1)
    d = ts[jj] - ts[ii]
    votes, voters = [], []
    for m in range(1, MARK_M + 1):
        ok = (d / m >= MARK_P_MIN) & (d / m <= pmax)
        votes.append(d[ok] / m)
        voters.append(ii[ok])
    votes, voters = np.concatenate(votes), np.concatenate(voters)
    trials = len(votes)
    if not trials:
        return None
    _, inv, cnt = np.unique(np.round(votes / (2 * MARK_TOL)).astype(np.int64), return_inverse=True, return_counts=True)
    best = None
    for u in np.argsort(-cnt, kind="stable")[:MARK_TOP]:
        if cnt[u] < MARK_MIN - 1:
            break
        sel = np.flatnonzero(inv == u)
        P0 = float(np.mean(votes[sel]))
        for a in np.unique(voters[sel])[:MARK_ANCHORS]:
            o, P, got = ts[a], P0, {0: ts[a]}
            while True:                              # gather the drop nearest each mark, refit, and again
                grew = False
                for k in range(int(np.floor((ts[0] - o) / P)) - 1, int(np.ceil((ts[-1] - o) / P)) + 2):
                    if k in got:
                        continue
                    m_t = o + k * P
                    j = int(np.searchsorted(ts, m_t))
                    near = min((ts[q] for q in (j - 1, j) if 0 <= q < N), key=lambda v: abs(v - m_t))
                    if abs(near - m_t) <= MARK_TOL:
                        got[k], grew = near, True
                if len(got) >= 2:
                    kk = np.array(sorted(got), float)
                    P, o = (float(v) for v in np.polyfit(kk, [got[k] for k in sorted(got)], 1))
                if not grew:
                    break
            h = len(got)
            if h < MARK_MIN:
                continue
            # the marks inside the span a drop can be read in (one at the record's very start has no level before it)
            K = max(h, int(np.floor((T - MARK_BACK_S - o) / P)) - int(np.ceil((MARK_REF_S - o) / P)) + 1)
            chance = min(1.0, trials * float(binom.sf(h - 3, K - 2, p)))
            if best is None or (chance, -h) < (best["chance"], -best["hits"]):
                kk = np.array(sorted(got), float)
                tt = np.array([got[k] for k in sorted(got)])
                r = tt - (o + kk * P)
                A = np.column_stack([np.ones_like(kk), kk])
                s2 = max(float(np.sum(r ** 2)) / max(1, h - 2), (MARK_TOL / 10) ** 2) if h > 2 else MARK_TOL ** 2
                cov = s2 * np.linalg.inv(A.T @ A)
                k0 = -np.round(o / P)
                v = np.array([1.0, k0])
                best = dict(p_s=P, p_err_s=float(np.sqrt(cov[1, 1])), offset_s=float(o + k0 * P),
                            offset_err_s=float(np.sqrt(v @ cov @ v)), hits=int(h), marks=int(K),
                            rms_ms=round(float(1e3 * np.sqrt(np.mean(r ** 2))), 3), chance=chance,
                            times=[round(float(q), 6) for q in tt], ks=[int(q - kk[0]) for q in kk])
    if best is not None:
        best.update(trials=int(trials), rate_per_s=round(float(lam), 4))
    return best


def _mark_sims(N, T, chance, sims=MARK_SIMS, rng=None):
    """The share of `sims` records of N drops at random instants over T s whose best period has a chance as small as
    `chance` or smaller, counted with the record itself ((1 + k) / (1 + sims)): the binomial bound checked against the
    channel's own rate, where the search's own freedom (each period refitted as it grows) could make it optimistic."""
    rng = rng or np.random.default_rng(N)
    k = 0
    for _ in range(sims):
        ts = np.sort(rng.uniform(MARK_REF_S, T - MARK_BACK_S, N))
        q = _mark_period(ts, T)
        if q is not None and q["chance"] <= chance:
            k += 1
            if (1 + k) / (1 + sims) > MARK_SIMS_P:
                break
    return (1 + k) / (1 + sims)


def _sub_marks(x, fs, lattice, m, T, rng=None):
    """Marks between the deep ones: at offset + (k + j / m) P, j = 1..m-1, the fall of the 1-ms level under the median
    of the 20 ms before, against the same fall at MARK_SUB_NULL of the record's own instants: each fall's share of
    theirs as high (its chance), the shares combined by Fisher's method. {m, between, stand (falls over the null's
    MARK_SUB_Q quantile and MARK_SUB_DB), threshold_db, chance (Fisher's), falls_db}."""
    from scipy.stats import chi2
    lev, B = _block_levels(x, fs)
    n = len(lev)
    blk = B / fs
    nr = int(round(MARK_REF_S / blk))
    na = max(1, int(round(max(MARK_AFTER_S, MARK_AFTER_N / fs) / blk)))
    if n < 4 * nr:
        return None

    def fall(t_s):
        i = int(round(t_s * fs / B))
        if i - nr - 1 < 0 or i + na >= n:
            return None
        return float(np.median(lev[i - nr - 1:i - 1]) - np.mean(lev[i:i + na]))
    P, o = lattice["p_s"] / m, lattice["offset_s"]
    between = [o + q * P for q in range(int(np.ceil(-o / P)), int(T / P) + 1)
               if q % m and MARK_REF_S < o + q * P < T - MARK_BACK_S]
    if not between:
        return None
    rng = rng or np.random.default_rng(0)
    null = [v for v in (fall(t) for t in rng.uniform(MARK_REF_S + 0.002, T - 0.01, MARK_SUB_NULL)) if v is not None]
    if len(null) < 100:
        return None
    null = np.sort(np.asarray(null))
    thr = max(MARK_SUB_DB, float(np.quantile(null, MARK_SUB_Q)))
    falls = [fall(t) for t in between]
    got = [v for v in falls if v is not None]
    if not got:
        return None
    ps = [(1 + len(null) - np.searchsorted(null, v, side="left")) / (1 + len(null)) for v in got]
    return dict(m=m, between=len(between), stand=int(sum(v >= thr for v in got)), threshold_db=round(thr, 1),
                chance=float(chi2.sf(-2 * np.sum(np.log(ps)), 2 * len(ps))),
                falls_db=[None if v is None else round(v, 1) for v in falls])


def chunk_marks(path, info=None, t0=0.0, seconds=None, timing_r=None):
    """The joins seen in the level (IDEAS Ac11): each channel read on its own at the file's own rate (two that carry the
    same sound, once), its drops found and placed to the sample, and the period most of them fall on, with its chance
    from the channel's own rate of drops. Where the deep marks fall on m times a shorter period (PR113's every other
    join is shallow), the marks between them are looked for at their instants. Where the clock lines (`timing_r`) found
    joins on a period, the two are compared, and the lines' step (the sound lost at each join) added to the marks'
    period gives the pieces' length. {channels: [{channel, drops, rate_per_s, read, why, period}], sample_rate, period
    (the channel's with the least chance, where it is under MARK_P), lines, piece} or None where there is no sound."""
    info = info or probe(path)
    a = (info.get("audio") or [{}])[0]
    if not a:
        return None
    fs = int(a.get("sample_rate") or 48000)
    nch = max(1, min(2, int(a.get("channels") or 1)))
    chans, xs = [], []
    for ch in range(nch):
        x = _decode_channel(path, ch, fs, t0, seconds)
        if ch == 1 and len(xs) and len(xs[0]) == len(x) and len(x):
            e0 = e1 = e01 = 0.0                       # in pieces, in double precision, without whole copies
            for a in range(0, len(x), 1 << 20):
                u, v = np.asarray(xs[0][a:a + (1 << 20)], np.float64), np.asarray(x[a:a + (1 << 20)], np.float64)
                e0, e1, e01 = e0 + float(u @ u), e1 + float(v @ v), e01 + float(u @ v)
            if e0 > 0 and e1 > 0 and abs(10 * np.log10(e1 / e0)) < 0.5 and e01 / np.sqrt(e0 * e1) > 0.999:
                chans[0]["channel"] = "both"         # the same sound on both: read once
                break
        xs.append(x)
        chans.append(dict(channel=("left", "right")[ch] if nch == 2 else "mono"))
    best = None
    for c, x in zip(chans, xs):
        T = len(x) / fs
        if T < 2 * MARK_P_MIN or not len(x) or np.max(np.abs(x)) < 10 ** (SILENT_DBFS / 20):
            c.update(drops=0, rate_per_s=0.0, read=False, why="silent or short")
            continue
        drops = _mark_drops(x, fs)
        rate = len(drops) / T
        c.update(drops=len(drops), rate_per_s=round(rate, 3))
        if rate > MARK_RATE_MAX:
            c.update(read=False, why=f"{rate:.1f} drops a second (speech or loud sound): marks cannot be told from them")
            continue
        c["read"] = True
        pr = _mark_period([s / fs for s, _ in drops], T)
        if pr is None:
            continue
        if pr["chance"] <= MARK_P:
            pr["sims_p"] = round(_mark_sims(len(drops), T, pr["chance"]), 4)
            if pr["sims_p"] > MARK_SIMS_P:
                pr["chance_bound"], pr["chance"] = pr["chance"], max(pr["chance"], pr["sims_p"])
        on = {round(q, 6) for q in pr["times"]}
        pr["depth_db"] = [round(dd, 1) for s, dd in drops if round(s / fs, 6) in on]
        pr["samples"] = [int(round(q * fs)) for q in pr["times"]]
        if pr["chance"] <= MARK_P:
            for m in (2, 3):                         # every m-th join deep, the others shallow (PR113)
                sub = _sub_marks(x, fs, pr, m, T)
                if sub and sub["chance"] * 2 <= MARK_P:      # two divisions tried
                    pr.update(deep_every=m, between=sub, p_s=pr["p_s"] / m, p_err_s=pr["p_err_s"] / m)
                    pr["offset_s"] = float(pr["offset_s"] - np.round(pr["offset_s"] * m / (pr["p_s"] * m)) * pr["p_s"])
                    break
        for k in ("p_s", "p_err_s", "offset_s", "offset_err_s"):
            pr[k] = round(float(pr[k]), 7)
        pr["chance"] = float(f"{pr['chance']:.3g}")
        c["period"] = pr
        if pr["chance"] <= MARK_P and (best is None or pr["chance"] < best["chance"]):
            best = dict(pr, channel=c["channel"])
    out = dict(channels=chans, sample_rate=fs, period=best, lines=None, piece=None)
    tp = (timing_r or {}).get("period") or {}
    if best and tp.get("p_err_s") is not None:
        P = best["p_s"]
        m = int(round(P / tp["p_s"])) if tp["p_s"] < P else 1     # the deep marks every m-th of the lines' joins
        err = float(np.hypot(m * tp["p_err_s"], best["p_err_s"]))
        agree = bool(m >= 1 and abs(m * tp["p_s"] - P) <= 3 * err)
        if agree and m > 1 and tp.get("offset_s") is not None:
            q = P / m                                # the lines' marks must fall on the marks' grid at P / m
            d = (tp["offset_s"] - best["offset_s"]) / q
            agree = bool(abs(d - round(d)) * q <= 3 * np.hypot(tp.get("offset_err_s") or 0.0, best["offset_err_s"]) + MARK_TOL)
            if agree:
                best = dict(best, deep_every=m, p_s=round(P / m, 7), p_err_s=round(best["p_err_s"] / m, 7),
                            by_lines=True)
                P = best["p_s"]
                best["offset_s"] = round(float(best["offset_s"] - np.round(best["offset_s"] / P) * P), 7)
        out["period"] = best
        out["lines"] = dict(p_s=tp["p_s"], p_err_s=tp["p_err_s"], every=m, agree=agree, dt_ms=tp.get("dt_ms_median"))
        if agree and tp.get("dt_ms_median") is not None:
            on = [q for q in timing_r.get("steps", []) if q.get("consistent")]
            dts = np.array([q["dt_ms"] for q in on]) if on else np.array([tp["dt_ms_median"]])
            dt_err = float(1.2533 * np.std(dts, ddof=1) / np.sqrt(len(dts))) if len(dts) > 2 else abs(float(dts[0]))
            lost = float(np.median(dts))
            out["piece"] = dict(s=round(P + 1e-3 * lost, 6), err_s=round(float(np.hypot(best["p_err_s"], 1e-3 * dt_err)), 6),
                                lost_ms=round(lost, 3), lost_err_ms=round(dt_err, 3), lost_samples=round(lost * fs / 1e3, 1))
    return out


def marks_said(r):
    """The chunk marks, said (for `finding`); "" where none were found."""
    pr = (r or {}).get("period")
    if not pr:
        return ""
    fs = r.get("sample_rate") or 48000
    ch = {"both": "both channels (the same sound)", "mono": "the sound"}.get(pr["channel"], f"the {pr['channel']} channel")
    deep = (" (" + ("the clock lines' steps show the joins between them)" if pr.get("by_lines") else
                    f"the {pr['between']['between']} between fall at their instants too, chance "
                    f"{pr['between']['chance']:.1g})")) if pr.get("deep_every") else ""
    at = (f"at {pr['hits']} of the {pr['marks']} deep marks, on every {_ordinal(pr['deep_every'])} join{deep}; the joins every"
          if pr.get("deep_every") else f"at {pr['hits']} of {pr['marks']} marks of one period:")
    deep = ""
    txt = (f"Chunk marks: on {ch} the level falls {min(pr['depth_db']):.0f}-{max(pr['depth_db']):.0f} dB within a quarter of a "
           f"millisecond and comes back, {at}{deep} "
           f"{pr['p_s']:.6f} s +- {max(1.0, pr['p_err_s'] * 1e6):.0f} us, the marks at {pr['offset_s'] * 1e3:+.3f} +- "
           f"{pr['offset_err_s'] * 1e3:.3f} ms and every period after (sample {int(round(pr['offset_s'] * fs))} at "
           f"{fs / 1000:g} kHz), {pr['rms_ms']:.2f} ms rms about them; so many by accident at this channel's "
           f"{pr['rate_per_s']:.2f} drops a second: {pr['chance']:.1g}"
           + (f" ({round(pr['sims_p'] * (MARK_SIMS + 1)) - 1} of {MARK_SIMS} records of as many drops at random instants "
              "did as well)" if pr.get("sims_p") else "")
           + ". The sound was processed in pieces and joined.")
    li = r.get("lines")
    if li:
        txt += (f" The clock lines' steps fall on the same joins ({li['p_s']:.4f} +- {li['p_err_s']:.4f} s)." if li["agree"]
                else f" The clock lines' steps fall on another period ({li['p_s']:.4f} +- {li['p_err_s']:.4f} s).")
    pc = r.get("piece")
    if pc:
        txt += (f" With the lines' step at each join ({pc['lost_ms']:+.3f} +- {pc['lost_err_ms']:.3f} ms, "
                f"{pc['lost_samples']:.0f} samples) the pieces were {pc['s']:.5f} +- {pc['err_s']:.5f} s long.")
    return txt


def marks_plainly(r):
    """The chunk marks in plain words; None where none were found."""
    pr = (r or {}).get("period")
    if not pr:
        return None
    pc = r.get("piece")
    return (f"The sound was handled in pieces and put back together: every {pr['p_s']:.4f} seconds, exactly, its level "
            "dips for a moment where one piece ends and the next begins."
            + (f" Each piece was {pc['s']:.3f} seconds long, and a little of the sound, about {abs(pc['lost_ms']):.2f} "
               "thousandths of a second, was lost at each join." if pc else ""))


# ---- impulses: cut edges, and shots in bursts ----------------------------------------------------------------
# Onsets of broadband energy over 300 Hz, at 5-ms resolution, standing IMP_DB over the running median of the 2 s
# around them (the PURSUE acoustics survey's transients.py, 2026-10-16). One at the record's first or last 0.25 s is
# where it was cut, mid-sound; others, four or more in a burst at a regular spacing, are a periodic source -- a gun,
# a hammer -- whose rate the burst gives. A rate names nothing by itself: the table below says only which sourced
# rates it is within.
IMP_HP = 300.0        # Hz: high-passed here, so the hum and the rotors are out
IMP_BLOCK = 0.005     # s: energy read in blocks this long
IMP_MED_S = 2.0       # s: the running median the onsets stand over
IMP_DB, IMP_HOLD_DB = 10.0, 4.0   # dB over it: an onset, and the level it lasts while over
IMP_EDGE_S = 0.25     # s: an onset this near the record's start or end is where it was cut
IMP_MIN_S = 2.0       # s: a record this long holds the running median's own window, and is read (it was 4 s until
                      # round 5, which left PR119's 2.78 s and 522 of Kabealo's 847 one-device clips unread; on the 521
                      # development clips of 2.3-4 s the events score as the longer ones do: within 10 ms precision
                      # 0.61, recall 0.90)
BURST_GAP_S = 1.0     # s: onsets closer than this are one burst
BURST_MIN = 4         # onsets a burst needs for its spacing to be read
BURST_REGULAR = 0.25  # ... and their spacings' spread (median absolute deviation over the median) under this for a rate
# One sound event, one count (round 5, 2026-11-27; set on Kabealo et al.'s gunshots, development clips only: the 521
# one-device clips under 4 s and the 1,301 single array channels, which the benchmark never scored). The onsets
# above came 1.92 to each labelled shot there (2.5 on the scored clips): a shot's echoes off the range's berms and
# buildings came after it as onsets of their own, 0.05-0.7 s later (each device at its own delays: P20's at
# 0.10-0.15 s, P19's at 0.10-0.15 and 0.3-1 s), a median 12.5 dB weaker and short (15 ms over the median, against
# a shot's 55 ms); and small sounds (wind, handling, the range) stood 10-20 dB over a quiet median but 20-45 dB under
# the shot beside them. So an onset is first timed at its blast's peak, then grouped with the event it echoes, and an
# event far under a much louder one near it is not counted.
IMP_PEAK_S = 0.010    # s: an onset's time is the largest excursion of its first two blocks (its blast's peak), not the
                      # start of its first block, which leads the shot by up to a block (dev: onset - label -5.0 ms
                      # median from the block's start)
ECHO_S = 1.0          # s: an echo arrives within this of its shot (a reflector within 170 m); later sounds stand alone
ECHO_CABIN_S = 0.15   # s: ... but inside an aircraft's or a vehicle's cabin every reflection arrives within the cabin's
                      # own round trip (a C-130's 12-m hold 70 ms, a C-17's 27 m 160 ms), and the ground's echo, seconds
                      # later from altitude, is far too weak to count. Found on the AC-130J's live fire (DVIDS 826283,
                      # development): with 1 s, six sounds 0.35-0.96 s after a shot and 6.4-8.5 dB under it were grouped
                      # as its echoes, where the gun fires every 0.29-0.31 s
CABINS = ("aircraft", "car")   # the platforms (PLATFORMS) recorded inside a cabin
ECHO_DB = 6.0         # dB: ... at least this much (half the amplitude) under the shot's loudest block ...
ECHO_HELD_S = 0.1     # s: ... and stands over the running median for at most this: a shot that follows, weaker
                      # because a phone's gain control has dropped, holds longer (dev: 95 such shots, held a median
                      # 135 ms; echoes 15 ms)
IMP_SHARP_DB = 20.0   # dB: an impulse -- a shot, a slam -- rises this much (a hundredfold in power) within two blocks;
                      # only such a sound leaves echoes of its own and masks the small sounds near it. Kabealo's
                      # labelled shots (development) rose a median 30.5 dB, 84.5 % of them 20 dB or more; the speech of
                      # the PURSUE and AARO tracks a median 4.8-9.8 dB, 0-5 % of its onsets 20 dB or more (12 dB or
                      # more: 6-45 %). Grouping and masking after every onset had made speech's syllables look like
                      # regular bursts (D029: 12 -> 28 regular bursts, one said within the GAU-23/A's rate; AARO's
                      # Satellite Flaring narration 1 -> 4)
MASK_S, MASK_DB = 2.0, 20.0   # s, dB: an event more than MASK_DB under the loudest onset within MASK_S of it is not
                              # counted: a click or a gust beside a shot a hundred times as strong (the dev clips'
                              # small sounds stood a median 33 dB under the shot). A far weaker gun firing within 2 s
                              # of a much louder one is lost with them.
# A run of syllables is not a burst of shots (round 5, Ac23). Eight PURSUE records -- NASA debriefings, air-ground
# tapes, and a lecture -- were said to be "most within the rate of the GAU-23/A": their syllables come in regular runs
# at 80-200 a minute. A syllable is voiced: the 60 ms after its onset repeat at the speaker's pitch period. Measured on
# every regular burst of the development material (the PURSUE and AARO tracks, 425 DVIDS spans with the AC-130J's live
# fire, Kabealo's development clips, ATCOSIM and UWB-ATCC development utterances): the median normalized correlation
# at the best lag of 3.3-12.5 ms (80-300 Hz) over a burst's events was 0.69 for 312 runs of speech (5 % under 0.28)
# and 0.19 for 447 bursts of gunfire (99 % under 0.39; the AC-130J's 0.27-0.35, the AC-130W's 401135 0.17-0.27,
# Kabealo's shots 0.20). Silero's gate agreed (every speech run inside its speech, no burst of shots) but is optional.
VOICE_F0 = (80.0, 300.0)    # Hz: a speaking voice's pitch
VOICE_S = 0.060             # s: read after each event's onset (a syllable's vowel follows its consonant within it)
SYLLABLE_VOICED = 0.4       # a regular run whose events' median periodicity reaches this is syllables: set against no gun
GUNS = [dict(name="GAU-23/A 30-mm cannon (AC-130W and AC-130J)", most_per_min=200.0,
             source="Northrop Grumman: at most 200 rounds a minute (the PURSUE acoustics survey, 2026-10-16)"),
        dict(name="105-mm howitzer (AC-130)", most_per_min=10.0,
             source="Air Force Technology: up to 10 rounds a minute (the PURSUE acoustics survey)")]


def impulses(x, fs=FS, platform=None):
    """Impulses in a record: {events (sound events: onsets with their echoes grouped and clutter beside a far louder
    sound left out), onsets, echoes, masked, edges (start, end), bursts [{t0_s, t1_s, n, spacing_s, per_min, regular}],
    within (the guns of GUNS whose most a minute a regular burst's rate does not exceed)}; None for a record under
    IMP_MIN_S.
    `platform` (PLATFORMS): inside a cabin (CABINS) an echo is looked for within ECHO_CABIN_S, else within ECHO_S; a
    gun's rate (`within`) is set only on an aircraft."""
    x = np.asarray(x, float)
    if len(x) < IMP_MIN_S * fs:
        return None
    onsets, n = _impulse_onsets(x, fs)
    ev = _impulse_events(onsets, ECHO_CABIN_S if platform in CABINS else ECHO_S)   # one a sound event: its echoes
                                                                                  # grouped, clutter beside a far louder one out
    T = n * IMP_BLOCK
    edges = _edges(x, fs)
    # bursts are read on the blocks the events were found in, as before round 5: the peak's place within its first two
    # blocks moves a spacing by up to 10 ms, and on NASA D029's speech that alone carried a sixth of its twelve regular
    # bursts under 210 a minute, so that "most within the GAU-23/A's rate" was newly said of a debriefing tape
    inner = [q for q in ev if IMP_EDGE_S <= q["block_s"] <= T - IMP_EDGE_S - 0.05]
    bursts, cur = [], []
    for q in inner:
        if cur and q["block_s"] - cur[-1]["block_s"] > BURST_GAP_S:
            bursts.append(cur)
            cur = []
        cur.append(q)
    if cur:
        bursts.append(cur)
    out, hp = [], None
    for b in bursts:
        if len(b) < BURST_MIN:
            continue
        sp = np.diff([q["block_s"] for q in b])
        med = float(np.median(sp))
        reg = float(np.median(np.abs(sp - med)) / med) if med > 0 else 1.0
        rate = round(60.0 / med, 1) if med > 0 else None
        voiced = None
        if reg <= BURST_REGULAR:                        # a regular run: syllables, or a machine's strikes?
            if hp is None:
                from scipy.signal import butter, sosfiltfilt
                hp = sosfiltfilt(butter(4, IMP_HP, btype="high", fs=fs, output="sos"), x)
            voiced = round(float(np.median([_voiced(hp, q["block_s"], fs) for q in b])), 3)
        syllables = voiced is not None and voiced >= SYLLABLE_VOICED
        out.append(dict(t0_s=b[0]["block_s"], t1_s=b[-1]["block_s"], n=len(b), spacing_s=round(med, 3), per_min=rate,
                        regular=reg <= BURST_REGULAR, voiced=voiced, syllables=syllables,
                        within=[] if syllables else
                        [g["name"] for g in GUNS if rate and reg <= BURST_REGULAR and rate <= g["most_per_min"] * 1.05]))
    reg_b = [b for b in out if b["regular"]]
    # "most within" (round 5, Ac23): more than half of the regular bursts, syllables among them; at half or more, NASA
    # D013's two runs of 7.5-ms clicks under 210 a minute, of its four, had it said of a radio tape
    # and only on an aircraft, as `impulses_said` has said it since 2026-11-22 (beside a Galileo microphone birds and
    # insects call in bursts at such rates): the field had been set on the ground too, where nothing said it (ENF-WHU:
    # 60 of 338 recordings; AeroSonicDB: 56 of 1,479)
    within = [g["name"] for g in GUNS if platform == "aircraft" and reg_b
              and sum(g["name"] in b["within"] for b in reg_b) > len(reg_b) / 2]
    echoes = sum(q["echoes"] for q in ev)
    return dict(events=len(ev), inner=len(inner), edges=edges, bursts=out, within=within, record_s=round(T, 2),
                onsets=len(onsets), echoes=echoes, masked=len(onsets) - len(ev) - echoes,
                note="rapid fire (several shots a second, held) raises the running median and is not counted; an echo "
                     "is counted with its shot, and a sound far under a louder one near it is not counted")


def _voiced(hp, t0, fs=FS):
    """How voiced the VOICE_S after t0 is: the largest normalized correlation of the high-passed record with itself at a
    lag of one pitch period (VOICE_F0), 0-1 (a vowel's harmonics repeat at its pitch period; a blast does not)."""
    a = int(round(t0 * fs))
    v = np.asarray(hp[a:a + int(round(VOICE_S * fs))], float)
    lo, hi = int(fs / VOICE_F0[1]), int(fs / VOICE_F0[0])
    if len(v) < 2 * lo:
        return 0.0
    v = v - v.mean()
    best = 0.0
    for L in range(lo, min(hi, len(v) // 2) + 1):
        p, q = v[:-L], v[L:]
        d = np.sqrt(float(p @ p) * float(q @ q))
        if d > 0:
            best = max(best, float(p @ q) / d)
    return best


def _impulse_onsets(x, fs=FS):
    """The onsets `impulses` reads, and the number of blocks: [{t_s (the largest excursion in its first IMP_PEAK_S),
    block_s (its first block's start), db (over the running median), peak_db (its loudest block, dB), ms (held over
    the median), rise_db (the louder of its first two blocks over the block before it: the zero-phase high-pass rings
    a little ahead of a click, so its first block can be a ring's; None at the record's start)}]."""
    from scipy.signal import butter, sosfiltfilt
    from scipy.ndimage import median_filter
    y = sosfiltfilt(butter(4, IMP_HP, btype="high", fs=fs, output="sos"), np.asarray(x, float))
    h = int(round(IMP_BLOCK * fs))
    n = len(y) // h
    e = 10 * np.log10(np.mean(y[:n * h].reshape(n, h) ** 2, axis=1) + 1e-14)
    on = e - median_filter(e, size=int(round(IMP_MED_S / IMP_BLOCK)) | 1, mode="reflect")   # mirrored: a loud first
                                                                                         # block is not its own median
    ev, i, w = [], 0, max(1, int(round(IMP_PEAK_S * fs)))
    while i < n:
        if on[i] >= IMP_DB:
            j = i
            while j < n and on[j] >= IMP_HOLD_DB:
                j += 1
            a = i * h
            pk = a + int(np.argmax(np.abs(y[a:a + w])))
            ev.append(dict(t_s=round(pk / fs, 4), block_s=round(i * IMP_BLOCK, 3), db=round(float(on[i:j].max()), 1),
                           peak_db=round(float(e[i:j].max()), 1), ms=(j - i) * IMP_BLOCK * 1e3,
                           rise_db=round(float(e[i:i + 2].max() - e[i - 1]), 1) if i else None))
            i = j
        else:
            i += 1
    return ev, n


def _impulse_events(onsets, echo_s=ECHO_S):
    """Onsets grouped into sound events, each the first onset of its group with `echoes`, the number grouped with it.
    An onset within echo_s after an impulse (an event whose first onset rose IMP_SHARP_DB in a block), ECHO_DB or more
    under it, and held over the median for at most ECHO_HELD_S, is its echo (an echo is weaker, so the first onset
    stays the event's loudest); then an event more than MASK_DB under the loudest impulse within MASK_S of it is left
    out."""
    sharp = lambda q: (q.get("rise_db") or 0.0) >= IMP_SHARP_DB
    groups = []                                         # [first onset, echoes], in time order
    for q in onsets:
        echo_of = None
        for g in reversed(groups):                      # the latest event it can echo first, then earlier ones
            if q["t_s"] - g[0]["t_s"] > echo_s:
                break
            if sharp(g[0]) and q["peak_db"] <= g[0]["peak_db"] - ECHO_DB and q["ms"] <= ECHO_HELD_S * 1e3:
                echo_of = g
                break
        if echo_of is not None:
            echo_of[1] += 1
        else:
            groups.append([q, 0])
    out = []
    for q, k in groups:
        near = [o["peak_db"] for o in onsets if abs(o["t_s"] - q["t_s"]) <= MASK_S and sharp(o)]
        if not near or q["peak_db"] >= max(near) - MASK_DB:
            out.append(dict(q, echoes=k))
    return out


EDGE_RISE_S = 0.01     # s: a record that reaches its usual level this soon after its sound begins (or falls from it this
                       # late before its sound ends) was cut mid-sound; a fade takes a tenth of a second or more
EDGE_NEAR_DB = 6.0     # dB: "its usual level": within this of its median 5-ms level


def _edges(x, fs=FS):
    """Whether the record starts and ends mid-sound: {start, end, start_s, end_s} -- the time from its first (last) block
    over 20 dB under its median level to its first (last) block within EDGE_NEAR_DB of that median, measured on 5-ms
    blocks of the whole band (the encoder's priming silence before the sound is skipped)."""
    h = int(round(IMP_BLOCK * fs))
    n = len(x) // h
    L = 10 * np.log10(np.mean(np.asarray(x[:n * h], float).reshape(n, h) ** 2, axis=1) + 1e-14)
    on = L > -90
    if on.sum() < 20:
        return dict(start=False, end=False, start_s=None, end_s=None)
    M = float(np.median(L[on]))
    up = np.flatnonzero(L > M - 20)
    near = np.flatnonzero(L > M - EDGE_NEAR_DB)
    if not len(up) or not len(near):
        return dict(start=False, end=False, start_s=None, end_s=None)
    rise = (near[0] - up[0]) * IMP_BLOCK
    fall = (up[-1] - near[-1]) * IMP_BLOCK
    return dict(start=bool(up[0] * IMP_BLOCK < IMP_EDGE_S and rise <= EDGE_RISE_S),
                end=bool((n - 1 - up[-1]) * IMP_BLOCK < IMP_EDGE_S and fall <= EDGE_RISE_S),
                start_s=round(rise, 3), end_s=round(fall, 3))


def impulses_said(r, platform="aircraft"):
    if not r:
        return ""
    cut = [w for w, v in (("start", r["edges"]["start"]), ("end", r["edges"]["end"])) if v]
    txt = (f"Impulses: {r['inner']} inside the record"
           + ((f" (and {r['echoes']} echo, counted with its sound)" if r["echoes"] == 1 else
               f" (and {r['echoes']} echoes, counted with their sounds)") if r.get("echoes") else "")
           + (f"; it starts or ends mid-sound ({' and '.join(cut)}): cut there" if cut else ""))
    reg = [b for b in r["bursts"] if b["regular"] and not b.get("syllables")]
    syl = [b for b in r["bursts"] if b["regular"] and b.get("syllables")]
    if syl:
        txt += f"; {len(syl)} regular run{'s' if len(syl) > 1 else ''} of voiced sounds (a voice's syllables, set against no gun)"
    if reg:
        txt += ("; regular bursts at " + ", ".join(f"{b['per_min']:.0f} a minute ({b['n']} at {b['spacing_s']:.3f} s, from "
                                                    f"{b['t0_s']:.1f} s)" for b in reg[:4]))
        if r["within"] and platform == "aircraft":
            # a gun's rate is said only of a recording made on an aircraft: beside a Galileo microphone birds and insects
            # call in bursts at such rates (18 % of its live pieces)
            txt += f"; most within the rate of {'; '.join(r['within'])} (a rate names no gun by itself)"
    return txt + "."


def impulses_plainly(r, platform="aircraft"):
    if not r:
        return None
    reg = [b for b in r["bursts"] if b["regular"] and not b.get("syllables")]   # a voice's syllables strike nothing
    if reg:
        b = max(reg, key=lambda b: b["n"])
        return (f"Sharp sounds come in regular bursts, {b['per_min']:.0f} a minute ({b['n']} in a row from {b['t0_s']:.0f} "
                "seconds), as " + ("a gun or another machine that strikes at a steady rate makes them." if platform == "aircraft"
                                   else "a machine that strikes at a steady rate, or a calling bird or insect, makes them."))
    return None


# ---- speech: what was said, read by a speech recognizer (optional; round 5, 2026-11-27) ------------------------------
# The line readers above treat speech as noise. A transcript needs a speech recognizer: OpenAI's Whisper (Radford et
# al. 2023) through faster-whisper (CTranslate2), an optional dependency (`pip install "mcdonald[speech]"`); the model's
# weights are fetched from Hugging Face the first time. Until round 5 the toolkit had none: the PURSUE corpus's
# transcripts (uap scripts/transcribe_av.py) and the benchmark harness used small.en with Silero's voice-activity gate
# (VAD), beam 5, which read ATCO2's test hour at 48.8 % normalized word error (large-v2 zero-shot: 29.1 %). The
# settings below were measured on DEVELOPMENT speech that no benchmark protocol scored: 478 utterances of ATCOSIM's
# training shard 0 (simulated controller speech) and 565 of UWB-ATCC's test split (real VHF air traffic over Czechia,
# the nearest free corpus to ATCO2, whose free hour was scored whole). Normalized word error (van Doorn et al.'s
# normalizer), with the gate, beam 5, no prompt -> with the radio prompt: small.en 25.2 / 70.1 % -> 22.1 / 54.3 %;
# large-v3-turbo 19.4 / 60.8 % -> 17.6 / 52.0 %; large-v3 16.3 / 56.6 % -> 16.1 / 49.9 % (ATCOSIM / UWB-ATCC).
SPEECH_MODEL = "large-v3-turbo"   # the default: 6 points off small.en's word error on ATCOSIM and 9 off UWB-ATCC's,
                                  # at 1.7-2.7 times its time on a processor (int8, 4 threads, NASA D012's 211 s of crew
                                  # and air-ground speech: 4.1-11.4 s a minute of sound, against small.en's 2.4-4.3;
                                  # the lower figure with arthur's AMX units, the higher held to AVX2 as on most PCs)
SPEECH_FAST = "small.en"          # the fast choice (as before round 5)
SPEECH_BEST = "large-v3"          # the most accurate measured, at 1.8-3 times the default's time (12.4-20.8 s a minute);
                                  # distil-large-v3 and v3.5 read air traffic no better than small.en (ATCOSIM 27.0 and
                                  # 23.2 %) and take no prompt; medium.en ran as the default does at a slower decoder
SPEECH_BEAM = 5                   # beam 1 cost 0.8-2.6 points on ATCOSIM for every model
SPEECH_VAD = True                 # Silero's gate stays on: without it every model wrote words on noise -- on 15-21 of
                                  # the 22 PURSUE/AARO channels with no speech (by the crew-speech study's reading) and on
                                  # 22-120 of 120 AeroSonicDB background clips (small.en through large-v3), against none
                                  # with it. It drops some keyed radio speech (it heard none of D009's 115 s of air-ground
                                  # speech; large-v3 left 68 of 565 UWB-ATCC utterances empty with it, 15 without):
                                  # `vad=False` for such a recording, knowing that words on noise come with it
SPEECH_PROMPTS = {
    # Whisper reads its prompt as the text before the recording: a short transcript in the phraseology of air traffic
    # (callsigns, the NATO alphabet, numbers spoken digit by digit) steers it to write what radio traffic says
    "radio": ("Air traffic control radio. Alpha, bravo, charlie, delta, echo, foxtrot, golf, hotel, india, juliett, "
              "kilo, lima, mike, november, oscar, papa, quebec, romeo, sierra, tango, uniform, victor, whiskey, x-ray, "
              "yankee, zulu. Zero, one, two, three, four, five, six, seven, eight, niner. Lufthansa four two seven, "
              "descend flight level one two zero, turn left heading two seven zero, contact radar one two seven "
              "decimal one two five. Roger, wilco, affirm, negative, squawk seven three one five, cleared to land "
              "runway two four."),
}
SPEECH_STOCK = ("thank you", "thanks for watching", "thank you for watching", "you", "bye", "subtitles by",
                "please subscribe")   # Whisper's stock phrases on noise (the crew-speech study's list): a segment that
                                      # is only one of these is not taken as speech (dev cost: 0.1 point on ATCOSIM)
SPEECH_GUARD_DB = 10.0  # dB: without the gate, a segment is kept only where the speech band (300-3,400 Hz) stands this
                        # much over the record's quiet (the 10th percentile of its 10-ms levels) somewhere in it (its
                        # 90th percentile). On the development sets it cost nothing (turbo 19.76 / 58.59 % either way);
                        # it cut turbo's no-speech channels with words 11 -> 4 of 22 (216 -> 97 words) and AeroSonicDB
                        # backgrounds 35 -> 14 of 120, and kept D009's 408 words. Never to none at any level tried
                        # (6-20 dB): hence the gate stays the default
SPEECH_RAISE = True     # a quiet record is also read raised (`speech(raise_quiet=)`, `--speech-raise off`): Silero's
                        # gate answers to a voice's absolute level, not to how far it stands over the noise. Read as
                        # recorded, a voice is heard whole at -40 dBFS in the speech band (300-3,400 Hz), in part at
                        # -50, and not at all below, alone in digital silence as over a quiet outdoor microphone, whose
                        # speech band lies at -90 to -105 dBFS (the Galileo Project's Argyle recordings). Measured
                        # 2026-12-03 on branch audio-quiet-speech (the PURSUE analysis,
                        # analysis/corpus/audio_quiet_speech/; development material only, large-v3-turbo): a
                        # conversation mixed into six Argyle pieces was heard as recorded in 6 of 6 at -40 dBFS and in
                        # none at -60 to -100; with the raised reading in 6 of 6 at -70 (a median 32 of its 51 words)
                        # and 5 at -75, at the pieces' own noise; alone in silence down to -95. Nothing the as-recorded
                        # reading writes changes: ATCOSIM 19.43 % either way, UWB-ATCC 60.86 -> 60.82 % (empty 64 -> 55
                        # of 565), the crew-speech study's 29 speech channels 22,702 -> 22,894 words (agreement with
                        # large-v3 ungated 0.202 -> 0.203). Its cost, mostly birds: words on 3 of 120 AeroSonicDB
                        # backgrounds (4 words, "I'm sorry.", "Yes.", "Wow."; two on a bird's tonal calls and bird song)
                        # and on 1 of the 946 Argyle pieces and windows (111 h; "Oh," on an engine's hum, heard by a
                        # person), none on the 22 no-speech channels. Whisper's confidence does not part them (a floor
                        # at -0.8 mean log-probability drops 3 of the 4 and 16 % of the 177 true added segments), so the
                        # added segments are marked "raised". Reading the raised record instead of the record cost
                        # UWB-ATCC 61.3 -> 66.2 % (empty 63 -> 130) and D026 R 1,802 -> 1,200 words: hence it only adds
SPEECH_QUIET_DB = -50.0    # dBFS: a record whose quiet (`_speech_band`) lies below this is raised so its quiet stands here
SPEECH_GAIN_MAX_DB = 60.0  # dB: the most a record is raised
SPEECH_LIMIT_DB = -1.0     # dBFS: the raised record's peak; the gain is held back over 0.25 s around anything louder
SPEECH_ADD_MIN_S = 0.5     # s: a span the raised record's gate hears, outside the as-recorded gate's, is read if this long


def speech(path_or_x, t0=0.0, seconds=None, model=None, prompt=None, device="cpu", threads=0, vad=None, beam=None,
           raise_quiet=None):
    """What was said: {model, device, prompt, vad, segments [{t0_s, t1_s, text, no_speech, logprob, raised?}], words,
    seconds, raised_db, raised_words, decode_s}, or {available: False, note} where faster-whisper is not installed.
    `prompt` is a key of SPEECH_PROMPTS or a text of its own; `path_or_x` a file (decoded from t0 for `seconds`) or
    samples at FS. On a CPU the model runs in int8, on a graphics card ("cuda") in float16. Gated, a quiet record is
    also read raised (`raise_quiet`, default SPEECH_RAISE): the spans its gate hears that the as-recorded gate did not
    are read from the raised record and added, marked raised; `raised_db` is the gain (0: not raised)."""
    try:
        import faster_whisper  # noqa: F401 -- the optional dependency
    except ImportError:
        return dict(available=False, note='no speech recognizer installed: pip install "mcdonald[speech]" '
                                          "(faster-whisper)")
    import time as _time
    x = decode(path_or_x, t0, seconds) if isinstance(path_or_x, (str, Path)) else np.asarray(path_or_x, np.float32)
    name = model or SPEECH_MODEL
    m = _speech_model(name, device, threads)
    text = SPEECH_PROMPTS.get(prompt, prompt) if prompt else None
    t = _time.time()
    gate = SPEECH_VAD if vad is None else bool(vad)
    x = x.astype(np.float32)
    kw = dict(language="en", beam_size=beam or SPEECH_BEAM, condition_on_previous_text=False, initial_prompt=text)
    band = None if gate else _speech_band(x)
    out = _speech_kept(m.transcribe(x, vad_filter=gate, **kw)[0], band)
    xr, gain_db = _speech_raised(x) if gate and (SPEECH_RAISE if raise_quiet is None else raise_quiet) else (x, 0.0)
    added = []
    if gain_db > 0:
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        new = _spans_less(get_speech_timestamps(xr, VadOptions()), get_speech_timestamps(x, VadOptions()),
                          int(SPEECH_ADD_MIN_S * FS))
        if new:                                         # Whisper reads just these spans of the raised record
            clips = [round(v / FS, 3) for a, b in new for v in (a, b)]
            added = _speech_kept(m.transcribe(xr, vad_filter=False, clip_timestamps=clips, **kw)[0], None)
            for q in added:
                q["raised"] = True
            out = sorted(out + added, key=lambda q: q["t0_s"])
    return dict(available=True, model=name, device=device, prompt=prompt, vad=gate, segments=out,
                words=sum(len(q["text"].split()) for q in out), seconds=round(len(x) / FS, 2),
                raised_db=round(gain_db, 1), raised_words=sum(len(q["text"].split()) for q in added),
                decode_s=round(_time.time() - t, 1))


def _speech_kept(segs, band):
    """Whisper's segments as the speech reading keeps them: not empty, not a stock phrase alone, and (ungated, `band`
    given) where the speech band stands out of the record's quiet."""
    out = []
    for q in segs:
        s = q.text.strip()
        if not s or s.lower().strip(" .!?,") in SPEECH_STOCK:
            continue
        if band is not None and _speech_over(band, q.start, q.end) < SPEECH_GUARD_DB:
            continue                                    # ungated: nothing in the speech band stands out of the quiet
        out.append(dict(t0_s=round(q.start, 2), t1_s=round(q.end, 2), text=s, no_speech=round(q.no_speech_prob, 3),
                        logprob=round(q.avg_logprob, 3)))
    return out


def _speech_raised(x):
    """(x raised so that its speech band's quiet stands at SPEECH_QUIET_DB, gain in dB): never lowered, at most
    SPEECH_GAIN_MAX_DB, and held back (over 0.25 s on either side, in 10-ms steps) wherever x is loud, so that no sample
    passes SPEECH_LIMIT_DB. A record already at that level, or digital silence, is returned as it is, with gain 0."""
    _, quiet = _speech_band(x)
    G = min(SPEECH_GAIN_MAX_DB, SPEECH_QUIET_DB - quiet) if quiet > -200 else 0.0
    if G <= 0 or not len(x):
        return x, 0.0
    h, W, lim = FS // 100, 25, 10 ** (SPEECH_LIMIT_DB / 20)
    n = -(-len(x) // h)
    peak = np.abs(np.pad(x, (0, n * h - len(x)))).reshape(n, h).max(axis=1)
    g = np.clip(lim / np.maximum(ndimage.maximum_filter1d(peak, 2 * W + 1, mode="nearest"), 1e-12), 1.0, 10 ** (G / 20))
    g = ndimage.uniform_filter1d(ndimage.minimum_filter1d(g, 2 * W + 1, mode="nearest"), W + 1, mode="nearest")
    gs = np.interp(np.arange(len(x)), np.arange(n) * h + h / 2, g)
    return np.clip(x * gs, -lim, lim).astype(np.float32), float(G)


def _spans_less(spans, heard, min_n):
    """The parts of the gate's spans (sample dicts) outside every span `heard`, as (start, end), each min_n samples or more."""
    heard = sorted((h["start"], h["end"]) for h in heard)
    out = []
    for s in spans:
        a, b = s["start"], s["end"]
        for h0, h1 in heard:
            if h1 <= a or h0 >= b:
                continue
            if h0 > a:
                out.append((a, h0))
            a = max(a, h1)
            if a >= b:
                break
        if b > a:
            out.append((a, b))
    return [(a, b) for a, b in out if b - a >= min_n]


def _speech_band(x, fs=FS):
    """(10-ms levels of the 300-3,400 Hz band in dB, the record's quiet: their 10th percentile, digital silence left out)."""
    from scipy.signal import butter, sosfiltfilt
    y = sosfiltfilt(butter(4, [300, 3400], btype="band", fs=fs, output="sos"), np.asarray(x, float))
    h = fs // 100
    n = len(y) // h
    L = 10 * np.log10(np.mean(y[:n * h].reshape(n, h) ** 2, axis=1) + 1e-14) if n else np.full(1, -200.0)
    live = L[L > -100]
    return L, (float(np.percentile(live, 10)) if len(live) else -200.0)


def _speech_over(band, t0, t1):
    """How far the speech band stands over the record's quiet within t0-t1 s (its 90th percentile), dB."""
    L, quiet = band
    w = L[int(t0 * 100):max(int(t1 * 100), int(t0 * 100) + 1)]
    return float(np.percentile(w, 90)) - quiet if len(w) else -99.0


@lru_cache(maxsize=1)                 # one model held at a time: large-v3 takes 5-6 GB to load in int8
def _speech_model(name, device="cpu", threads=0):
    from faster_whisper import WhisperModel
    return WhisperModel(name, device=device, compute_type="int8" if device == "cpu" else "float16", cpu_threads=threads)


def speech_said(r):
    if not r:
        return ""
    if not r.get("available"):
        return f"Speech: not read ({r['note']})."
    how = r["model"] + (f", prompt {r['prompt']}" if r.get("prompt") and r["prompt"] in SPEECH_PROMPTS else "") + \
        ("" if r.get("vad", True) else ", no voice gate: words on noise are possible")
    if r.get("raised_db"):
        how += f", also read raised {r['raised_db']:.0f} dB for the gate"
    if not r["segments"]:
        return f"Speech ({how}): none heard."
    return (f"Speech ({how}; a guide to what was said, not a record of it" +
            ("; [raised]: heard only when raised, where birds too can be taken for words" if r.get("raised_words") else "")
            + "): " + " ".join(f"[{q['t0_s']:.1f}-{q['t1_s']:.1f} s{', raised' if q.get('raised') else ''}] {q['text']}"
                              for q in r["segments"]))


# ---- a targeted search: each known airframe's comb summed over the record -------------------------------------
# A line must stand 12 dB over its surroundings in half the 4-s windows; a weak propeller does not, though its power,
# averaged over every window and summed over its harmonics, stands well clear of the noise. For each airframe of the
# table not already named, the record's mean excess spectrum (linear, over the windows) is summed at k F, k = 1..SEARCH_K,
# over F within MATCH of its blade-pass in flight, against the same sum at a few thousand other fundamentals (its own
# null, median and median absolute deviation); and its second tone and its fundamental (in band) are each held to the
# spectrum around them. The sonar practice of harmonic-sum detection (the acoustics survey's Ac7).
SEARCH_K = 6          # harmonics summed (those in the band)
SEARCH_CAP = 10.0     # each harmonic's mean excess counts at most this (10 dB): one strong line of another source must
                      # not carry a comb (an MV-22 cockpit's 33.2 and 66.4 Hz had made a CH-47 comb on 11.07 Hz)
SEARCH_FIRST = 0.5    # an in-band fundamental at least this share of the comb's loudest other member
SEARCH_PRESENT = 2.5  # a harmonic counts as there at this mean excess (4 dB) ...
SEARCH_MOST = 0.6     # ... and this share of the comb's harmonics in the band must be there
SEARCH_Z = 6.0        # the summed comb, against the record's own null
SEARCH_TRY = 3        # the comb's best places tried in turn (the grid's local maxima)
SEARCH_TONE_Z = 6.0   # the second tone (and the fundamental, where in band), against the spectrum within 50 Hz of it
                      # (4 let weak real tones of PR111 complete a T56 from a planted MQ-9-like comb)
SEARCH_SHORT = 20     # windows (about 40 s): on a shorter record the mean of so few windows throws peaks of its own, and
                      # the tone must stand unrivalled among the places beside it (`_tone_rivals`). A 10-s background clip
                      # with no aircraft in it (AeroSonicDB's training fold, 000000_2022-12-08_16-17-03, four windows) held
                      # a true rotor's comb on 19.77 Hz, 21 of 22 members to x24 -- an Osprey's blade-pass at 397 rpm to
                      # 0.4 %, and a three-bladed light helicopter's at 394 rpm -- and a peak of z 9.6 where the Osprey's
                      # tone belongs: the same test passed at 5 of 42 places beside it, one of them higher, and the
                      # long comb's round (r4) named it an Osprey. Read alone, the 31 held-out spans the search names by
                      # the windows' tone: every one of the 6 with 18 windows or fewer has no rival (z 14-57); the 3 that
                      # have one run 51, 69, and 134 windows (their rivals another geared tone of the same machine)
SEARCH_BESIDE = (0.02, 0.08, 0.0015)   # ... the places beside it: ratios this far off either side, in steps of half a window
SEARCH_SKIRT = 1.5    # bins: a strong line stands over SEARCH_CAP this far either side of its peak (a Hann window's skirt),
                      # so the capped sum finds a comb with its harmonics' windows that far off their peaks (with 0.5, a
                      # quarter of the synthetic C-130J plants at 24 dB were read more than 0.15 % off)
SEARCH_NOISE = 1.4427  # a noise bin's mean excess: an exponential's mean over its median, 1 / ln 2
# A searched comb's fundamental is fitted through its harmonics' humps in the mean excess spectrum (`_search_f0`). How
# well a hump's centre of power places its harmonic, in bins of that spectrum (0.25 Hz in 4-s windows), as a sum of
# squares: SEARCH_FIT at best; SEARCH_FIT_WIDE of the hump's width beyond a steady tone's (SEARCH_STEADY: a rotor that
# wanders smears harmonic k over k times as many bins, and its harmonics then peak at different F -- an H-60's, DVIDS
# 1018491, at 17.21 (x1), 17.29 (x2), 17.26 (x3)); and SEARCH_FIT_WEAK over the root of its height above the noise.
# Set 2026-11-25 on the synthetic plants of all 35 tracks (the planted F known: at 24 dB the fit is within 0.15 % of it in
# 93-100 % of the plants of each kind, median error 0.001-0.003 %; the code of record's reading as tried here, 74-100 %)
# and on the training cabins planted and the 2026-11-22 and 2026-11-23 spans read alone (truth: the second tone's own
# place / ratio): the fit's error hardly moves over SEARCH_FIT 0.08-0.2, SEARCH_FIT_WEAK 0-0.4, SEARCH_SIGMAS 2-4;
# SEARCH_FIT_WIDE 0 loses the H-60s (11 % of the planted 878819 off by 0.15 %, for 2 %) and 1 the C-130Js (7 % for 2 %).
SEARCH_STEADY = 0.6      # bins: a steady tone's hump (rms width) in a Hann window's mean spectrum, 0.58-0.62
SEARCH_FIT = 0.12        # bins (0.03 Hz)
SEARCH_FIT_WIDE = 0.5
SEARCH_FIT_WEAK = 0.2    # bins (0.05 Hz)
SEARCH_SIGMAS = 3.0      # a harmonic's hump joins the fit within this many sigma of where the fit so far puts it


# A rotor's comb is long: CH-47 and MV-22 cabins hold their 7th to 17th harmonics (CH-47 951831 to its 35th) as high as
# their first six, and the first six are where a sound track is worst -- a camera's microphone cuts under 20-40 Hz (four
# held-out MV-22 clips hold nothing at 16.6 Hz, 41-49 dB down), a quiet track's floor under 100 Hz is refilled by the
# release's encode (PR39: 17 dB), and the six-harmonic sum, capped, cannot stand SEARCH_Z out of a null its own comb
# widens (a CH-47 cabin planted in PR36: every harmonic at 9-24 dB, z 5.7; the null's spread 0.38 without it, 1.25 with).
# So a rotor's or proprotor's comb is also read member by member to SEARCH_K_LONG, each ranked against the record's own
# spectrum beside it (`_long_comb`). Where it stands it does for the sum's z and for the fundamental's two tests, and for
# nothing else: SEARCH_MOST of its first six harmonics must still stand (PR111 holds a faint comb of its own near
# 20.01 Hz and a line at 55.50 x that; a decoy's hum at 60 and 180 Hz, its x3 and x9, lifted the long comb over its
# level with one of the first six standing, and the mix was named an MV-22 at 397 rpm), and every other guard holds.
SEARCH_K_LONG = 24    # a rotor's comb is followed to this harmonic (270 Hz on a CH-47, 400 to 475 on an MV-22)
SEARCH_COMB_P = 1e-6  # ... and stands where its members' ranks are this unlikely together (Fisher's method) ...
SEARCH_OFF = (2, 3, 5, 7)   # ... and those of its members off every m-th, m each of these, ...
SEARCH_OFF_P = 1e-3   # ... this unlikely on their own. Measured (2026-11-25, on the round's base) on the 35 PURSUE and AARO
                      # tracks alone: none of 140 searches at the four rotor entries' places passes, and of 1,400 at
                      # fundamentals drawn between 10 and 22 Hz five, all on a comb D009 does hold (18.53 Hz, 20 of 24
                      # members); on 172 development spans read alone: the airframe's own comb in 23 of 25 CH-47 spans,
                      # 12 of 21 MV-22 at 333 rpm, 8 of 18 H-60 (its comb ends near x8), and on other airframes' spans
                      # six UH-1Y cabins at the MV-22's 397-rpm entry (a UH-1Y's rotor does beat at 19.6-19.8 Hz; none
                      # has the tone) and two C-130J cabins at an H-60's entry, on their 17.0-Hz shaft orders (refused
                      # by SEARCH_BLADE_DB). At 1e-4 two held-out MV-22 spans whose fundamental the camera never
                      # recorded missed it (484662 from 325 s: 1.5e-4; 836873 from 150 s: 5e-4)
SEARCH_OWN_DB = 10.0  # a finer comb under a rotor's or proprotor's searched comb is that rotor's own shaft orders, not
                      # another machine, where it lies on a multiple of the shaft speed (blade-pass / blades) AND its
                      # members between the searched comb's stand this far under that comb's own (dB, medians): a
                      # CH-47's 3.75 and 7.5 Hz stand 10-20 dB under (training 951831, eight spans of the earlier
                      # held-out and open sets). Another airframe's comb read on a rotor's entry stands from 5 under to
                      # 9 over (a CH-47 on an MV-22's 2/3, an MV-22 on a CH-47's 3/2: the MV-22 clip 1013464 would be
                      # named a CH-47 with these guards off for rotors, round r1's trap); the one case 9 under (CH-47
                      # 909460 read as an MV-22 on its x3, x6, x9) is refused by SEARCH_MOST as well.
                      # Not for a fixed-wing entry: there the strength test let a decoy through (a 102-Hz comb heard
                      # from x2 over PR107's own lines near 100 Hz, the places on F / 2 standing 10 dB under: named a
                      # C-130J). Not freed either: an H-60's 4.3 and 8.6 Hz (6-7 dB under), an MV-22's half orders
                      # (8.3 Hz, F / 2: no multiple of its shaft speed).
SEARCH_OWN_LOW = 0.5  # a series on F / m more than this share of whose members are F's own harmonics is F's comb read low
READ_HIGH_M = 4       # ... and a series or lone line on m F, m from 2 to this, is F's own comb heard from above where F's
                      # comb stands member by member (`read_high`, round 5): a low cut (a phone's 35-100 Hz; the release's
                      # harness models one at 150 Hz) leaves a rotor's comb to the lines from its 3rd or 4th member up.
                      # Not further: a CH-47's x6 is a T56's blade-pass (67.5 Hz), which other rules see to
SEARCH_BLADE_DB = 6.0  # a rotor entry's comb on a propeller entry's shaft speed, whose member at that propeller's blade
                      # count stands this far over its next highest member, is the propeller's shaft orders: a T56's or
                      # a C-130J's propellers turn at 17.0 Hz, where an H-60's rotor (17.2) and an MV-22's proprotors
                      # (16.6) beat. Measured on development spans read alone (2026-11-25): on 40 spans of H-60s and
                      # MV-22s their own x4 or x6 stands at most 0.8 dB over the next highest member (the fundamental or
                      # x2-x3 are the highest); on C-130, C-130J, and P-3 cabins it stands 4-20 dB over (P-3 465041 from
                      # 300 s: 8.4 at an MV-22's entry, 10.9 at an H-60's; C-130J 581701 14.4, 950446 12.9). A drawn H-60
                      # comb of four near-equal members had its x4 the highest by 2.5 dB (PR160)


SEARCH_SHAFT_FREED = True  # a rotor's comb read over the record's own low cut (`freed`: its fundamental not asked) is
                       # asked whether a propeller turns inside the rotor's window (`shaft_in_window`, round 5, agent
                       # `phone`): the fundamental was the one test that told a rotor's comb from a propeller's shaft
                       # orders there (a C-130's, a C-130J's, or a P-3's 17.0 Hz in an H-60's window), and `shaft_of`
                       # asks only at the comb's own F. A C-130J cabin (held-out 2026-11-25, DVIDS 826391 from 78 s) mixed
                       # 18 dB over NASA D024 read a 25-Hz cut; its shaft orders on 17.007 Hz, the blade-pass 17.7 dB over
                       # every other order, gave an H-60 comb on 17.30 Hz (1.7 % off, out of `shaft_of`'s reach) its x2
                       # and x6 from their flanks, and a line at 80.0 Hz stood for its tone
SEARCH_MOST_UNDER = 0.8   # a comb whose fundamental lies under the band (a CH-47's 11.25 Hz, heard from its 2nd member)
                       # and that does not stand as a long comb needs this share of its members in the band: four of
                       # its five. Every other entry's comb is asked two things of its fundamental (the loudest of the
                       # comb, and SEARCH_TONE_Z out of the spectrum around it), and this one has no fundamental to
                       # ask: with SEARCH_MOST, three weak members of five anywhere in a window three per cent wide
                       # were a "CH-47's comb". A T56's propellers give two of the three in any cabin: their blade-pass
                       # (x6 of 11.33 Hz) and their shaft's 2nd order (34 Hz, x3; it stands in 11 of 26 C-130 and P-3
                       # cabins read alone); a faint line of the cabin's or of the track's makes the third. Measured on
                       # the mixing test of development spans (2026-11-27; 1,197 pairs of a span and a track, 28,728
                       # readings): the CH-47's comb passed its every test in 186 readings of OTHER aircraft, 161 of
                       # them on three of five with no long comb (103 on x2, x3, and x6), and all 6 readings that named
                       # a CH-47 wrongly are among those 161 (4 pairs: a P-3 by its own 695.75-Hz line, twice; an H-60
                       # by its own 698.75 Hz; an HC-130 by a track's 688 Hz). On CH-47s it passed in 1,269 readings,
                       # 19 of them such. A CH-47's own comb is long (`_long_comb`): of its 737 right namings by the
                       # windows' tone in that study 708 stand as long combs, 27 more hold four or five of five, and 2
                       # are lost to this rule (DVIDS 787980 at -30 and -24 dB in one track)


SEARCH_OWN_K = 24      # a tone the windows hold that lies on a member (the 2nd to this one, within a bin or 0.05 %) of
                       # ANOTHER comb the search itself scored SEARCH_Z or more, at any entry, as high as the candidate's
                       # own, is that comb's member and names nothing: what `on_other` rules for the combs the lines
                       # read. Round 3 (2026-11-26): an MQ-9 heard from the ground (held-out 2026-11-23, DVIDS 887881
                       # from 0 s) has its comb on 69.19 Hz, outside a T56's range, and its 8th member at 553.5 Hz is
                       # 8.129 x 68.05 Hz, where a faint second comb passes every test of a T56 C-130's but the sum's
                       # z (4.5 for 6): one threshold from a false naming, by a mechanism no other guard sees (the
                       # MQ-9's lines sweep with Doppler, so the lines read no series for `on_other` to know). With
                       # SEARCH_Z lowered to 4 that span is named a C-130 without this rule and refused with it.
                       # For the propeller entries only: asked of the rotors' entries too (round r7b) it lost 4 of
                       # 1,179 synthetic namings and no other in any study, all H-60s drawn at 6 and 9 dB (tracks 000,
                       # 008, 012): at the tail rotor's 79.5 Hz a bin is 0.3 % of the tone, and a track's own comb as
                       # strong as so faint a rotor's has a member within it by chance


# ---- the record's own low cut (round 5, agent `phone`) ---------------------------------------------------------
# A phone's video sound, or a camera's, is cut under some frequency: measured on the phones we hold (the floor of the
# mean spectrum by band against camcorders' cabins of the same aircraft, or against a flat source), 35-100 Hz: a phone
# in an AC-130 (PURSUE PR117/PR118) -10 dB at 55 Hz and -24 at 30; an iPhone 13 (2026, iOS 26.5), AARO's "Flyby", and an
# editing app's copy of a phone clip -9 to -12 dB at 40-45 Hz and -21 to -26 at 28-32. (The harness's phone, a voice
# band from 150 Hz, cuts harder.) A rotor's lowest members lie there (an H-60's 17.2 Hz, a CH-47's 22.5 and 33.75, an
# Osprey's 16.6-20.5), and what the chain did not keep is no evidence either way (`airframe_search`'s `freed`). The cut is
# read from the record itself, from the floor of its mean spectrum (lines left out: each band's LOW_CUT_PCT-th
# percentile), as the top of the run of bands from the bottom of the spectrum up whose floors all lie LOW_CUT_DB or more
# under the floor at LOW_CUT_REF; BAND[0] where the lowest does not. It is a reading of the chain, not of any comb.
# Measured with it (development spans alone through the release encode and four chains; the 38 released tracks): the
# tracks read 12 Hz but for the phones' PR117-PR119 (42 Hz) and "Flyby" (30), two NASA tape transfers (72, 16), and
# PR106/PR107 (30, 72); the cabins alone mostly 12, some 16-50 (their cameras' own cuts); through the harness's phone
# 42-150, through the iPhone-like chain 12-60, through the PR117-like chain 12-72.
LOW_CUT_EDGES = (8, 12, 16, 20, 25, 30, 36, 42, 50, 60, 72, 85, 100, 120, 150)   # Hz: the bands the floor is read in
LOW_CUT_REF = (200.0, 500.0)   # Hz: the floor the low bands are held against
LOW_CUT_PCT = 20.0             # the percentile of a band's bins that is its floor
LOW_CUT_DB = 20.0              # dB under the reference: a band the chain did not keep
TONE_UNDER_CUT = True          # a naming tone under the record's own low cut names only where the windows' own test hears it
                               # (`stands`): the integrated reading and the tone in step are not asked there (round 5, r9b)
LOW_CUT_PHONES = (35, 100)     # Hz: the low cuts of the phones measured (above); a cut over the top of this range is
LOW_CUT_CALL = 120.0           # ... more than a phone's own microphone makes: a call's, a voice memo's, or a messaging
                               # app's copy (they cut under 150-300 Hz; the harness's phone, a voice band, reads 42-150)


def _rotors_under(cut):
    """The table's rotors and proprotors whose blade-pass lies under the record's low cut (as `airframe_search`'s `up`)."""
    return [a for a in PROPELLERS if a.get("kind") in ("rotor", "proprotor")
            and a["blades"] * a["rpm"] / 60 * (1 + _match(a)) < cut]


def _short_name(airframe):
    return airframe.split(" with ")[0].split(" in airplane mode")[0].split(" helicopter")[0].split(",")[0]


def _serial(v):
    """a, b, and c (the serial comma)."""
    v = list(v)
    return v[0] if len(v) == 1 else f"{v[0]} and {v[1]}" if len(v) == 2 else ", ".join(v[:-1]) + ", and " + v[-1]


def low_cut_said(cut):
    """The record's low cut, said (for `finding`); "" where nothing is cut (BAND[0])."""
    if cut is None or cut <= BAND[0]:
        return ""
    txt = (f"Under {cut:.0f} Hz the record's floor lies {LOW_CUT_DB:g} dB or more under its floor at {LOW_CUT_REF[0]:g}-"
           f"{LOW_CUT_REF[1]:g} Hz: a low cut (a microphone's, a phone's, or an earlier copy's), which moves no frequency.")
    rot = _rotors_under(cut)
    if rot:
        bp = [a["blades"] * a["rpm"] / 60 for a in rot]
        names = list(dict.fromkeys(_short_name(a["name"]) for a in rot))
        txt += (f" The blade-pass of {_serial(names)} ({min(bp):.1f}-{max(bp):.1f} Hz) lies under it: their combs are read "
                "from their members over the cut, and a fundamental not heard there is no evidence either way.")
    if cut >= LOW_CUT_CALL:
        txt += (f" A cut this high is over the {LOW_CUT_PHONES[0]}-{LOW_CUT_PHONES[1]} Hz of the phones measured: a call's, "
                "a voice memo's, or a messaging app's copy.")
    return txt


def low_cut_plainly(cut):
    """The record's low cut in plain words, where something is cut; else None (written to `sciencespeak`)."""
    if cut is None or cut <= BAND[0]:
        return None
    txt = (f"The lowest pitches are missing, under about {cut:.0f} Hz. The microphone, the phone's or camera's own "
           "processing, or a later copy took them out. That moves no pitch, so a tone that is heard is as exact as in any "
           "recording.")
    rot = _rotors_under(cut)
    if rot:
        bp = [a["blades"] * a["rpm"] / 60 for a in rot]
        every = len(rot) == len([a for a in PROPELLERS if a.get("kind") in ("rotor", "proprotor")])
        osprey = any(a.get("kind") == "proprotor" for a in rot)
        at = f"at {min(bp):.0f} Hz" if round(min(bp)) == round(max(bp)) else f"at {min(bp):.0f} to {max(bp):.0f} Hz"
        txt += (f" Every helicopter the tool knows, and the Osprey, makes its lowest rotor tone under that, {at}." if every
                else f" The rotors of some helicopters{', and the Osprey' + chr(39) + 's,' if osprey else ''} make their "
                     f"lowest tone under that, {at}.")
        txt += (" That tone is the rate at which the blades pass. Here it cannot be heard, and that it is not heard says "
                "nothing. The tool reads such a rotor from its higher tones.")
    if cut >= LOW_CUT_CALL:
        txt += (f" A cut this high is more than a phone's own microphone makes: the phones measured cut under "
                f"{LOW_CUT_PHONES[0]} to {LOW_CUT_PHONES[1]} Hz. A phone call, a voice memo, or a messaging app's copy cuts "
                "this high. The original file from the phone may keep more.")
    return txt


def low_cut(x, fs=FS):
    """The record's own low cut (Hz): the top of the run of LOW_CUT_EDGES' bands, from the lowest up, whose floors in the
    mean power spectrum of the 4-s windows all lie LOW_CUT_DB or more under the floor at LOW_CUT_REF; BAND[0] where the
    lowest band's does not."""
    starts, w = windows(len(x), fs)
    acc, n = None, 0
    for s0 in starts:
        seg = np.asarray(x[s0:s0 + w], float)
        if not len(seg) or np.max(np.abs(seg)) < 10 ** (SILENT_DBFS / 20):
            continue
        P = np.abs(np.fft.rfft((seg - seg.mean()) * np.hanning(len(seg)))) ** 2
        acc = P if acc is None else acc + P
        n += 1
    if not n:
        return BAND[0]
    f = np.fft.rfftfreq(w, 1 / fs)
    L = 10 * np.log10(acc / n + 1e-30)
    sel = (f >= LOW_CUT_REF[0]) & (f < LOW_CUT_REF[1])
    if not sel.any():
        return BAND[0]
    ref = float(np.percentile(L[sel], LOW_CUT_PCT))
    cut = BAND[0]
    for a, b in zip(LOW_CUT_EDGES[:-1], LOW_CUT_EDGES[1:]):     # from the bottom up, while the bands lie under
        band = (f >= a) & (f < b)
        if band.sum() < 4 or float(np.percentile(L[band], LOW_CUT_PCT)) > ref - LOW_CUT_DB:
            break
        cut = float(b)
    return max(cut, BAND[0])


def _mean_excess(x, fs=FS, top=BAND[1]):
    """(frequencies, the mean over the windows of each bin's power over its running median (linear), windows read)."""
    starts, w = windows(len(x), fs)
    acc, n, f = None, 0, None
    for s0 in starts:
        seg = np.asarray(x[s0:s0 + w], float)
        if not len(seg) or np.max(np.abs(seg)) < 10 ** (SILENT_DBFS / 20):
            continue
        f, L, ex = excess(seg, fs, top)
        P = 10 ** (ex / 10)
        acc = P if acc is None else acc + P
        n += 1
    return (f, acc / n, n) if n else (None, None, 0)


def _peak_near(f, E, hz, tol):
    sel = np.abs(f - hz) <= tol
    return float(E[sel].max()) if sel.any() else 0.0


def _peak_in(f, E, hz, tol):
    """E's highest value within tol of hz, unless it sits at the window's edge with the next bin outside higher: then
    a stronger line beside the window leans into it, and only a local maximum inside counts (0 if none). An AC-130J's
    550.1-Hz tone had stood in, 1.3 Hz off, for a T56's 8.129 x 67.83 = 551.4 Hz; a CH-47 cabin's ~549-Hz line for a
    C-130J's 5.39 x 101.54 = 547.3. (Requiring a local maximum inside the window outright lost weak plants, whose peak
    bin falls beside noise: 6 % of the planted namings, round r3.)"""
    idx = np.flatnonzero(np.abs(f - hz) <= tol)
    if not len(idx):
        return 0.0
    j = idx[int(np.argmax(E[idx]))]
    lo, hi = idx[0], idx[-1]
    leaning = (j == lo and lo > 0 and E[lo - 1] > E[lo]) or (j == hi and hi < len(E) - 1 and E[hi + 1] > E[hi])
    if not leaning:
        return float(E[j])
    best = 0.0
    for i in idx:
        if 0 < i < len(E) - 1 and E[i] >= E[i - 1] and E[i] >= E[i + 1]:
            best = max(best, float(E[i]))
    return best


def _z_local(f, E, hz, tol, span=50.0, guard=2.0, peak=False):
    """The bin's height at hz (within tol) against the spectrum within `span` of it, `guard` either side left out
    (with `peak`, the highest local maximum within tol: `_peak_in`)."""
    v = _peak_in(f, E, hz, tol) if peak else _peak_near(f, E, hz, tol)
    sel = (np.abs(f - hz) <= span) & (np.abs(f - hz) > guard)
    if sel.sum() < 20:
        return 0.0
    med = float(np.median(E[sel]))
    mad = 1.4826 * float(np.median(np.abs(E[sel] - med))) or 1e-9
    return (v - med) / mad


def _search_places(vals):
    """The local maxima of a grid of capped sums, best first, each flat stretch counted once, at its middle. The capped sum
    is flat wherever the same bins fall in the harmonics' windows, so its best `SEARCH_TRY` grid points used to be
    neighbours on one flat stretch, taken at its low end: a CH-47 cabin's comb (DVIDS 909460, 11.243 Hz) was read at
    11.188 Hz on every track it was planted in, where the window of its 2nd harmonic first reaches the 22.5-Hz bin."""
    vals = np.asarray(vals)
    runs, j = [], 0
    while j < len(vals):
        k = j
        while k + 1 < len(vals) and vals[k + 1] == vals[j]:
            k += 1
        if (j == 0 or vals[j - 1] < vals[j]) and (k == len(vals) - 1 or vals[k + 1] < vals[j]):
            runs.append((float(vals[j]), (j + k) // 2))
        j = k + 1
    return [i for _, i in sorted(runs, key=lambda r: -r[0])]


def _search_humps(f, E, lo, hi):
    """The peaks standing (SEARCH_PRESENT) in the mean excess spectrum whose top bin lies in [lo, hi], highest first:
    [(centre, top, sigma)]. A hump is its top bin and the bins beside it down to half its height above the noise (a
    wandering line's ragged top is one hump, not a peak a bin); its centre is its centre of power, over the hump and a bin
    either side (a steady tone's is then right to a hundredth of a bin, where the top bin's parabola, with a neighbour
    leaning in, was not); sigma is how well that centre places the line (SEARCH_FIT and what follows it)."""
    res = f[1] - f[0]
    tops = [j for j in np.flatnonzero((f >= lo) & (f <= hi))
            if 0 < j < len(E) - 1 and E[j] >= SEARCH_PRESENT and E[j] >= E[j - 1] and E[j] >= E[j + 1]]
    taken, out = set(), []
    for j in sorted(tops, key=lambda j: -E[j]):
        if j in taken:
            continue
        half = SEARCH_NOISE + 0.5 * (E[j] - SEARCH_NOISE)
        a = b = j
        while a - 1 > 0 and half <= E[a - 1] <= E[j] and (a - 1) not in taken:
            a -= 1
        while b + 1 < len(E) - 1 and half <= E[b + 1] <= E[j] and (b + 1) not in taken:
            b += 1
        taken.update(range(a, b + 1))
        q = np.arange(max(a - 1, 0), min(b + 1, len(E) - 1) + 1)
        w = np.maximum(E[q] - SEARCH_NOISE, 0.0)
        c = float(np.sum(w * f[q]) / np.sum(w))
        wide2 = max(float(np.sum(w * (f[q] - c) ** 2) / np.sum(w)) / res ** 2 - SEARCH_STEADY ** 2, 0.0)
        sd = res * float(np.sqrt(SEARCH_FIT ** 2 + SEARCH_FIT_WIDE ** 2 * wide2
                                 + SEARCH_FIT_WEAK ** 2 / max(E[j] - SEARCH_NOISE, 0.3)))
        out.append((c, float(E[j]), sd))
    return out


def _search_f0(f, E, F0, kmax=SEARCH_K):
    """A searched comb's fundamental from its harmonics' own humps in the mean excess spectrum, with its uncertainty:
    (F, sigma_F, [(k, hump's centre, its top)]) or None where no harmonic stands as a peak. F0 is where the capped sum
    found the comb, good only to the sum's windows: each harmonic's hump may lie anywhere its window (and a strong
    line's skirt, SEARCH_SKIRT) reaches from k F0. A ladder: from each hump in turn as the first rung (F = centre / k),
    the other harmonics join, nearest in k first, where a hump of theirs lies within SEARCH_SIGMAS sigma of where the
    fit so far puts it -- so a higher harmonic can sharpen F (it places F k times more closely: weight k^2 / sigma^2)
    but not drag it to a neighbour's line or a bump of the noise, which had 4-26 % of synthetic plants at 24 dB read more
    than 0.15 % off when every peak in the window was fitted. The ladder holding most capped power is the comb's; of
    equals, the more closely fitted. sigma_F is the fit's own, widened where the rungs scatter more than their sigmas.
    (`_comb_f0`, in windows of +-1.5 bins about k F0 and refusing a peak at a window's edge, gave nothing for a start
    half a bin off: see `_search_places`.)"""
    res = f[1] - f[0]
    ks = [k for k in range(1, kmax + 1) if BAND[0] <= k * F0 <= COMB_TOP]
    humps = {}
    for k in ks:
        reach = max(res / 2, 0.003 * k * F0) + SEARCH_SKIRT * res
        humps[k] = _search_humps(f, E, k * F0 - reach, k * F0 + reach)

    def fit(rungs):
        w = np.array([k * k / sd ** 2 for k, (c, h, sd) in rungs])
        F = float(np.sum(w * np.array([c / k for k, (c, h, sd) in rungs])) / np.sum(w))
        sF = float(1.0 / np.sqrt(np.sum(w)))
        if len(rungs) >= 3:
            chi2 = sum((c - k * F) ** 2 / sd ** 2 for k, (c, h, sd) in rungs) / (len(rungs) - 1)
            sF *= max(1.0, float(np.sqrt(chi2)))
        return F, sF

    best = None
    for k0 in ks:
        for first in humps[k0]:
            rungs = [(k0, first)]
            F, sF = fit(rungs)
            for k in sorted((k for k in ks if k != k0), key=lambda k: abs(k - k0)):
                near = [q for q in humps[k] if abs(q[0] - k * F) <= SEARCH_SIGMAS * float(np.hypot(k * sF, q[2]))]
                if near:
                    rungs.append((k, max(near, key=lambda q: q[1])))
                    F, sF = fit(rungs)
            score = (round(sum(min(h, SEARCH_CAP) for _, (c, h, sd) in rungs), 6), -sF)
            if best is None or score > best[0]:
                best = (score, F, sF, sorted((k, c, h) for k, (c, h, sd) in rungs))
    return None if best is None else best[1:]


def _given(fams):
    """The fundamentals of the families already read that no rotor makes: the mains, the 400-Hz power, the video's frame
    rate, a codec's frames, the clocks. A harmonic sitting on one of their multiples is no evidence of a comb."""
    out = [fams[k]["f0_hz"] for k in ("mains", "bus") if (fams.get(k) or {}).get("f0_hz")]
    if (fams.get("frame") or {}).get("hz"):
        out.append(fams["frame"]["hz"])
    return out + [c["frame_hz"] for c in fams.get("codec", [])] + [c["f0_hz"] for c in fams.get("clocks", [])]


def _long_comb(f, E, F, given=(), kmax=SEARCH_K_LONG, _cache=None):
    """A long comb read member by member against the record's own spectrum: {stands, p_all, p_off, members, stand}.
    Each harmonic k F (k <= kmax, in the band, not on a multiple of a family already read: `given`) is ranked among the
    record's own places beside it: the share of the windows as wide as its own (+-0.3 %, half a bin at least), within
    MEDIAN_HZ of it and clear of this comb's harmonics, whose highest bin of the mean excess spectrum stands as high --
    never less than one window's share, so that one line, however strong, counts for one rank and cannot carry a comb (as
    SEARCH_CAP sees to in the sum). The ranks are combined by Fisher's method (-2 sum ln p, chi-squared with twice as many
    degrees of freedom): p_all over every member, and p_off[m] over those that are no multiple of m, for m in SEARCH_OFF.
    A comb on m F -- another machine's (a C-130J's 102.06-Hz blade-pass is x5 and x10 of 20.41 Hz, where an MV-22's
    proprotors turn in the hover), or the same comb with F read low -- fills every m-th place and no other, so the comb
    stands on F only where p_all reaches SEARCH_COMB_P AND its members off every second, third, fifth, and seventh each
    reach SEARCH_OFF_P without the rest. That is also what the fundamental is asked for (a comb heard from x2 is not told
    from a comb on 2 F), so a comb that stands needs no fundamental: a camera's microphone that cut the rotor's 17 to
    20 Hz kept its x3, x5, and x7. Three members at least in each set, else that set says nothing (p 1)."""
    from scipy.stats import chi2
    res = f[1] - f[0]
    cache = {} if _cache is None else _cache
    ranks = []
    for k in range(1, kmax + 1):
        h = k * F
        if not BAND[0] <= h <= COMB_TOP:
            continue
        if any(round(h / G) >= 1 and abs(h - round(h / G) * G) <= max(0.3, 5e-4 * h) for G in given):
            continue
        tol = max(res / 2, 0.003 * h)
        i0, i1 = np.searchsorted(f, [h - tol, h + tol + 1e-9])
        if i1 <= i0:
            continue
        nb = int(i1 - i0)
        if nb not in cache:                       # the highest bin in every window nb bins wide
            cache[nb] = ndimage.maximum_filter1d(E, size=nb | 1, mode="nearest")
        lo, hi = np.searchsorted(f, [max(BAND[0], h - MEDIAN_HZ), h + MEDIAN_HZ])
        ff = f[lo:hi]
        clear = np.ones(hi - lo, bool)
        for j in range(max(1, int((h - MEDIAN_HZ) / F)), int((h + MEDIAN_HZ) / F) + 2):
            clear &= np.abs(ff - j * F) > max(res / 2, 0.003 * j * F) + tol
        places = int(clear.sum())
        if places < 8 * nb:
            continue
        v = float(E[i0:i1].max())
        ranks.append((k, v, (nb + int((cache[nb][lo:hi][clear] >= v).sum())) / (nb + places)))

    def fisher(sub):
        if len(sub) < 3:
            return 1.0
        return float(chi2.sf(-2 * float(np.sum(np.log([p for _, _, p in sub]))), 2 * len(sub)))
    p_all = fisher(ranks)
    p_off = {m: fisher([q for q in ranks if q[0] % m]) for m in SEARCH_OFF}
    return dict(stands=bool(p_all <= SEARCH_COMB_P and max(p_off.values()) <= SEARCH_OFF_P), p_all=p_all, p_off=p_off,
                members=len(ranks), stand=sum(v >= SEARCH_PRESENT for _, v, _ in ranks))


def _long_comb_place(f, E, bpf, given=(), match=MATCH):
    """Where within `match` of a blade-pass the long comb stands, and stands best (smallest p_all): that fundamental, on
    the search's own grid (the search then reads it from the comb's humps: `_search_f0`), or None where it stands
    nowhere."""
    res = f[1] - f[0]
    cache, best = {}, None
    for F in np.arange(bpf * (1 - match), bpf * (1 + match), min(res / 4, 5e-4 * bpf)):
        q = _long_comb(f, E, float(F), given, _cache=cache)
        if q["stands"] and (best is None or q["p_all"] < best[1]):
            best = (float(F), q["p_all"])
    return None if best is None else best[0]


# ---- a blade-pass on a slower machine's comb (round 4, 2026-11-27) ---------------------------------------------------
# One cabin recording is one aircraft. Mixed into the released sound tracks on a broadband scale (the mixing test,
# development spans: 1,197 pairs of a span and a track, 28,728 readings), a CH-47's cabin was named a CH-47 AND a
# C-130J by the search (held-out 2026-11-23, DVIDS 866542 at -18 dB in DOD_111721747: a comb "on 101.52 Hz", z 6.2, whose
# fundamental is the rotor's 9th harmonic, with the track's own 547-Hz line where a C-130J's tone belongs) and a CH-47
# AND a T56 C-130 by the lines (DVIDS 836233 at 0 dB in DOD_111721693: a lone line at 67.50 Hz, the rotor's 6th harmonic,
# with that track's own 547-Hz line as "its" tone); and a UH-1Y's cabin an Osprey at 397 rpm (the open set of
# 2026-11-23, DVIDS 158563 at +6 dB: a series on 19.70 Hz, every second member of the UH-1Y's own comb on 9.85 Hz).
# The guards that know a blade-pass for a member of a slower comb read that comb from the lines (`_denser_comb`,
# `_finer_comb_above`, `on_other`) or from the places between the blade-pass's harmonics up to its 6th (`denser`), and in
# a noisy mix the lines read little: at those three readings the slower comb is no series and too few of its places
# between stand, while member by member to its 24th (`_long_comb`) it stands at a chance of 1e-10 to 1e-15.
# So a blade-pass -- a searched propeller's fundamental, a lone line, or a series' fundamental taken for an entry's --
# is held against the record's mean spectrum at F / k, k from 2 down to SERIES_LO: where a long comb stands there, F is
# its k-th member and names nothing (`_slower_comb`). Not for k that divides the entry's blade count: F / k is then a
# multiple of the propeller's or rotor's own shaft speed (as in `_finer_comb_above`); and a propeller's shaft orders
# cannot make the long comb stand at any other k, since they fill only every m-th place of a comb on F / k (m the
# part of k that the blade count does not hold), which `_long_comb`'s members off every 2nd, 3rd, 5th, and 7th refuse.
# Measured on that study (every reading of 1,197 pairs, release encode and through a phone): of the 951 lone lines,
# series, and searched combs that stood at an entry's blade-pass on a span of ANOTHER aircraft, with or without a tone,
# 388 are members of such a comb (353 on CH-47 spans, at a C-130's, a C-130J's, and a C-2A's blade-pass: the rotor's
# 6th, 9th, and 13th members; 23 on UH-1Y spans, at an Osprey's and a C-2A's; 12 on Osprey spans, 11 of them at a
# C-130J's 102 Hz, the proprotors' 5th member at 410 rpm), the three that were named among them. Of the 6,327 on the
# entry's own aircraft that have a k to ask, none; the nearest of 2,758 right namings reads a chance of 2.2e-5 where
# 1e-6 is asked (a C-2A at k = 11) and 4.5e-2 where 1e-3 is asked of the members off every 2nd (an Osprey at k = 2).
def _slower_comb(f, E, F, blades, given=()):
    """The slower comb a blade-pass at F is a member of: {f0_hz, k, p, stand} for the first k (from 2, F / k no lower
    than SERIES_LO, k not dividing `blades`) at which a long comb stands on F / k in the mean excess spectrum (f, E)
    (`_long_comb`: member by member to its 24th, and off every 2nd, 3rd, 5th, and 7th); else None."""
    for k in range(2, int(F / SERIES_LO) + 1):
        if blades % k == 0:
            continue
        q = _long_comb(f, E, F / k, given)
        if q["stands"]:
            return dict(f0_hz=round(F / k, 3), k=k, p=float(f"{q['p_all']:.2g}"), stand=f"{q['stand']}/{q['members']}")
    return None


def lines_on_slower_comb(x, fams, ls=(), fs=FS):
    """The lines' namings held against the record's mean spectrum: an airframe named by a lone line (`single`) or by a
    series (`matches_in_flight`, identified) whose blade-pass is a member of a slower comb that stands as a long comb
    (`_slower_comb`) is not named -- the lone line's entry is moved to `near`, the series' match is no longer
    identified, each with `on_slower_comb`, and the lines it had claimed are unexplained again. The mean spectrum is
    read only where the lines named something. Returns fams. (Called from `refine_combs`, which every reader of a
    record calls with the samples after `families`: `families` itself has only the lines.)"""
    named = [m for m in fams.get("single", [])] + [m for s_ in fams.get("series", [])
                                                   for m in (s_.get("propeller") or {}).get("matches_in_flight", []) if m.get("identified")]
    if not named:
        return fams
    f, E, n = _mean_excess(np.asarray(x, float), fs)
    if f is None or n < 3:
        return fams
    given = _given(fams)
    blades = {a["name"]: a["blades"] for a in PROPELLERS}

    def unclaim(short):
        for L in ls:
            if str(L.get("is")).startswith((f"the blade-pass of {short}", f"the second tone of {short}")):
                L["is"] = None
    for m in list(fams.get("single", [])):
        slower = _slower_comb(f, E, m["hz"], blades[m["airframe"]], given)
        if slower:
            m["on_slower_comb"] = slower
            fams["single"].remove(m)
            fams.setdefault("near", []).append(m)
            unclaim(m["airframe"].split(" with ")[0])
    for s_ in fams.get("series", []):
        for m in (s_.get("propeller") or {}).get("matches_in_flight", []):
            if m.get("identified"):
                slower = _slower_comb(f, E, s_["f0_hz"], blades[m["airframe"]], given)
                if slower:
                    m["identified"], m["on_slower_comb"] = False, slower
                    unclaim(m["airframe"].split(" with ")[0])
    return fams


def _tone_rivals(f, E, F, ratio, blades, tz):
    """How many places beside an airframe's second tone stand as high as the tone does (its local z, `tz`): the same
    reading at ratios SEARCH_BESIDE off `ratio`, either side, the comb's own shaft orders (multiples of F / blades) left
    out -- they are the machine's own lines, and no rival. (rivals, places read.)"""
    res = f[1] - f[0]
    lo, hi, step = SEARCH_BESIDE
    shaft = F / blades
    rivals = places = 0
    for o in np.r_[-np.arange(lo, hi + step / 2, step), np.arange(lo, hi + step / 2, step)]:
        c = ratio * F * (1 + o)
        tol = max(res, COMPANION_TOL * c)
        if abs(c - round(c / shaft) * shaft) <= tol + res:
            continue
        places += 1
        rivals += _z_local(f, E, c, tol, peak=True) >= tz
    return int(rivals), places


APART_MIN = 0.5        # the comb is heard in at least this share of the windows that hold the second tone ...
APART_GAP = 0.3        # ... or is not heard this much more often in the other windows: a comb too faint to stand in any one
                       # window is missing from none of them (the suite's T56 under the line threshold), and one that comes
                       # and goes everywhere is not apart from the tone
APART_N = 3            # ... the tone held (COMPANION_DB) in this many windows at least, and as many without it: fewer cannot say
APART_P = 0.05         # ... and so few of the tone's windows with the comb less likely than this, were the comb's windows
                       # dealt among all of them by chance (the hypergeometric tail): with the tone in three windows a
                       # faint comb misses two of them one time in five. Track 018's refusals stand at 0.003-0.024
# One aircraft's comb and tone are heard at the same times. A track's own line standing in for the tone (IDEAS Ac14)
# sounds when the track's source sounds, and a comb from elsewhere is then drowned: on the round's track 018 (its own
# 554.0-Hz line, in 5-7 of 29 windows) a planted MQ-9-like series stood in 17-40 % of those windows and in 87-96 % of
# the others, and the search, which sums the whole record, named a T56 C-130 (3 of the 4 wrong namings of the search on
# the diagnostic's cached mixes; the fourth, an MQ-9 heard from the ground, has its comb in 44 % of the tone's windows
# and 45 % of the others: not apart). Of 18 combs aimed at that line on purpose and named, 10 are refused. Of 1,297
# namings of the planted or the track's own airframe on those mixes and on the development spans read alone (the
# lines' 781, the search's windows' 416, in step 100), none (measured on round r1's code, 2026-11-25). Asked of
# fixed-wing entries only (see the search): of their 58 right namings by the search's windows the lowest has the comb
# in 0.50 of the tone's 4 windows (PR118's own T56 under a planted MQ-9 recording; chance 0.31), the next 0.75; the
# refusals stand at 0.43 or less. Three rotorcraft cabins stood between (0.50, 0.50, and 0.55; the last at chance 0.005).


def _comb_with_tone(x, F, tone_hz, fs=FS):
    """Are the comb on F and the second tone heard in the same windows? (the share of the windows holding the tone --
    COMPANION_DB over its surroundings where it should be -- in which the comb stands as high, at its lowest member in the
    band or at two members; the number of such windows; the comb's share of the other windows; their number)."""
    starts, w = windows(len(x), fs)
    ks = [k for k in range(1, SEARCH_K + 1) if BAND[0] <= k * F <= COMB_TOP]
    half = max(0.5, COMPANION_TOL * tone_hz)
    n, with_comb = {True: 0, False: 0}, {True: 0, False: 0}
    for s0 in starts:
        seg = np.asarray(x[s0:s0 + w], float)
        if not len(seg) or np.max(np.abs(seg)) < 10 ** (SILENT_DBFS / 20):
            continue
        f, L, ex = excess(seg, fs, BAND[1])
        sel = np.abs(f - tone_hz) <= half
        held = bool(sel.any() and ex[sel].max() >= COMPANION_DB)
        m = [bool(ex[np.abs(f - k * F) <= max(0.25, SERIES_TOL * k * F)].max() >= COMPANION_DB) for k in ks]
        n[held] += 1
        with_comb[held] += bool(m and (m[0] or sum(m) >= 2))
    share = lambda held: with_comb[held] / n[held] if n[held] else None
    return share(True), n[True], share(False), n[False]


def _apart(x, F, tone_hz, fs=FS):
    """The comb's share of the tone's windows where comb and tone are heard at different times (under APART_MIN there
    and APART_GAP more elsewhere, APART_N windows of each kind at least, and so few less likely than APART_P by chance);
    else None."""
    with_tone, held_in, without, others = _comb_with_tone(x, F, tone_hz, fs)
    if (held_in >= APART_N and others >= APART_N and with_tone < APART_MIN and without - with_tone >= APART_GAP):
        from scipy.stats import hypergeom
        a, b = int(round(with_tone * held_in)), int(round(without * others))
        if hypergeom.cdf(a, held_in + others, a + b, held_in) <= APART_P:
            return round(with_tone, 2)
    return None


# ---- a propeller's comb of two members (round 3, 2026-11-26) -------------------------------------------------------
# A C-130's or a C-130J's cabin planted in a track keeps its blade-pass and the double over the track's noise and loses
# x3 to x6, and SEARCH_MOST asks four of six: of the 49 planted C-130 and C-130J cabins at 24 dB that an ideal detector
# hears and the tool does not name, 33 have a tone the search hears, and in 23 of them fewer than four members stand.
# Round 2 let two members do (x1 the highest, x2 by the fundamental's own test) and withdrew it: an outdoor microphone
# beside a machine was named a T56 C-130 (Argyle, hour 20250509T071500, piece 4: lines at 68.75 and 137.5 Hz, and a
# line near 559.6 Hz). What that source is, from the stored readings of its six pieces: a comb held at 68.746-68.751
# Hz from piece to piece and on another day (a T56's blade-pass in flight was never read there: the entry's range is
# 67.65-68.45 Hz), and a line that is no tone -- its median stands at 558.4-560.2 Hz from piece to piece and it spreads
# 1.15-1.58 Hz within each, so "its ratio" is 8.123-8.149, and in piece 0 its median lies 0.016 % from 8.129 x the comb
# (only the sum's z, 5.2 for 6, kept round 2's rule from naming that piece too). A tight window on the ratio alone
# therefore does not refuse it. So a comb of two members is taken only where everything else about it is as closely the
# airframe's as the measurements allow (`_few_members`), for the entries whose ratio is known that closely (`within`):
# the fundamental inside the blade-pass range measured in flight, the tone's own peak within `within` of ratio x F,
# and that peak one line, not a hump that wanders.
SEARCH_FEW_RANGE = 0.0025   # the comb's fundamental within this share of the entry's blade-pass range measured in flight
                            # (`measured_flight_hz`). Of 192 true cabins' fitted F with the tone heard (planted at
                            # 12-24 dB, and spans alone) every T56's lies inside the range itself and every C-130J's
                            # within 0.12 % of its one value, 102.0 Hz; the Argyle source's 68.749 +- 0.021 Hz is
                            # 0.19 % past the margin
SEARCH_FEW_BESIDE = (1.0, 3.0, 0.10)   # Hz, Hz, share: the mean excess spectrum from 1 to 3 Hz either side of the tone's
                            # peak stands on average under this share of the peak's height (both above the noise). Read
                            # (2026-11-26) on true tones within 0.06 % of their place (planted cabins at 12-24 dB and
                            # spans alone): 160 of 167 pass (95 % read under 0.09), and all 30 that this rule names
                            # among them (0.087 at most); on a drawn line 18 dB up in single windows that wanders about
                            # its place (stand-ins for the Argyle source, which round 2's rule names in 127 of 132: 600 s
                            # of noise, the comb at 68.75 or 68.2 Hz): wandering by 1.0 Hz (standard deviation) 0 of 75
                            # pass (0.115 at least), by 1.5 Hz 0 of 77 (0.14 at least); by 0.3 Hz, as a real tone
                            # does, 66 of 66, and a steady line 75 of 75. The ratio's own test passes 74 of those 132
                            # stand-ins: a line that wanders has its highest hump near the place as often as not


def _tone_hump(f, E, c, ctol):
    """The second tone's own peak in the mean excess spectrum, looked for within ctol of c: (its center of power, its
    height, how much stands beside it -- the mean of the spectrum SEARCH_FEW_BESIDE[0] to [1] Hz from that center,
    either side, as a share of the height, both above the noise), or None where no peak stands there (SEARCH_PRESENT).
    A held tone is one line (a share near 0); a line that wanders by a hertz or more is a hump several hertz wide."""
    humps = _search_humps(f, E, c - ctol, c + ctol)
    if not humps:
        return None
    center, top, _ = humps[0]
    lo, hi, _ = SEARCH_FEW_BESIDE
    beside = (np.abs(f - center) > lo) & (np.abs(f - center) <= hi)
    share = float(np.mean(E[beside]) - SEARCH_NOISE) / max(top - SEARCH_NOISE, 1e-9) if beside.any() else 0.0
    return center, top, share


def _few_members(a, f, E, F, fit, h, c, ctol, fams):
    """A fixed-wing propeller's comb of two members with its tone, where SEARCH_MOST alone refuses the comb: {found, and
    each test's reading}. `h`: the comb's heights at F; `fit`: `_search_f0`'s; c, ctol: the tone's place and window.
    Found where all of these hold (the search has already held the comb to every other guard and the tone to its own):
    - the blade-pass and its double both stand, the blade-pass the higher of the six (a propeller heard in its own cabin
      is loudest there: an NP2000 C-130H's 136 Hz over its 68-Hz shaft order is not a 54H60's comb), the double by the
      fundamental's own test (SEARCH_TONE_Z out of the spectrum around it, not SEARCH_PRESENT alone: a track's places
      between 120 and 300 Hz stand SEARCH_PRESENT at 20 % of drawn frequencies and pass the local test at 4.6 %, round 2),
      and both rungs of the fit (the double where the blade-pass's own peak puts it);
    - F lies in the entry's blade-pass range measured in flight (SEARCH_FEW_RANGE): MATCH is three per cent wide, a
      C-130J's blade-pass in flight 0.08 % (101.996-102.079 Hz on 22 spans), a T56's 1.2 % (67.65-68.45 Hz);
    - the tone's own peak lies within the entry's `within` of ratio x F (COMPANION_TOL, 0.15 %, is the window a poorly
      known fundamental needs; with the blade-pass's own line fitted, 89 % of 166 true tones lie within 0.06 % and 94 %
      within 0.10 %, planted cabins at 12-24 dB and spans alone);
    - that peak is one line (`_tone_hump`, SEARCH_FEW_BESIDE);
    - neither the fundamental nor its double is a sideband the lines read about a supply or a hum (a tape's flutter puts
      60.15 + 7.53 = 67.68 Hz and its double on a T56's comb: the Apollo 14 tapes), and the tone is not one the lines
      gave to an airframe they named (a C-130J's 550-Hz tone is 8.129 x 67.7 Hz too: C-130J DVIDS 826283 planted in NASA
      D027 was named a C-130 as well, round 2)."""
    res = f[1] - f[0]
    lo, hi = a["measured_flight_hz"]
    rungs = [k for k, _, _ in fit[2]] if fit else []
    z2 = _z_local(f, E, 2 * F, max(res / 2, 0.003 * 2 * F), peak=True) if len(h) >= 2 else None
    hump = _tone_hump(f, E, c, ctol)
    taken = [m["companion"]["found_hz"] for m in fams.get("single", []) if (m.get("companion") or {}).get("found_hz")]
    taken += [m["companion"]["found_hz"] for s_ in fams.get("series", [])
              for m in (s_.get("propeller") or {}).get("matches_in_flight", [])
              if m.get("identified") and (m.get("companion") or {}).get("found_hz")]
    side = [hz for sb in fams.get("sidebands", []) for hz in sb.get("hz", ())]
    out = dict(in_flight=bool(lo * (1 - SEARCH_FEW_RANGE) <= F <= hi * (1 + SEARCH_FEW_RANGE)),
               first_highest=bool(len(h) >= 2 and h[0] >= SEARCH_PRESENT and h[0] >= max(h)),
               second_z=None if z2 is None else round(float(z2), 1),
               second=bool(len(h) >= 2 and h[1] >= SEARCH_PRESENT and z2 >= SEARCH_TONE_Z and 1 in rungs and 2 in rungs),
               tone_off=None if hump is None else round((hump[0] - c) / c, 5),
               tone_beside=None if hump is None else round(hump[2], 3),
               sideband=next((round(hz, 2) for hz in side for k in (1, 2) if abs(k * F - hz) <= max(0.3, 5e-4 * hz)), None),
               tone_taken=next((round(t, 2) for t in taken if abs(c - t) <= ctol), None))
    out["found"] = bool(out["in_flight"] and out["first_highest"] and out["second"] and hump is not None
                        and abs(hump[0] - c) <= a["companion"]["within"] * c and hump[2] <= SEARCH_FEW_BESIDE[2]
                        and out["sideband"] is None and out["tone_taken"] is None)
    return out


def _over_cut_standing(f, E, F, cut):
    """How many of a comb's first SEARCH_K members from max(BAND[0], cut) up stand (SEARCH_PRESENT) in the mean excess
    spectrum (round 5)."""
    res = f[1] - f[0]
    hs = [k * F for k in range(1, SEARCH_K_LONG + 1) if max(BAND[0], cut) <= k * F <= COMB_TOP][:SEARCH_K]
    return sum(_peak_near(f, E, h, max(res / 2, 0.003 * h)) >= SEARCH_PRESENT for h in hs)


def _settings_apart(x, F1, F2, cut=BAND[0], fs=FS):
    """Two combs of one machine at two settings (F1, F2) heard at different times: each heard with the other in under
    APART_MIN of its own windows, APART_N windows at least of each heard without the other, and so few windows with both
    less likely than APART_P by chance (the hypergeometric tail, as `_apart` asks of a comb and its tone). A comb is
    heard in a window where its lowest member over the cut, or two of its first SEARCH_K members over it, stand
    COMPANION_DB. Both ways, not one: a 397-rpm Osprey's cabin through a phone (held-out 2026-11-22 DVIDS 673626) held a
    16.61-Hz comb in 18 windows, 9 of them with its own 19.80-Hz comb -- a second comb heard half the time beside the first
    is no conversion."""
    starts, w = windows(len(x), fs)
    lo = max(BAND[0], cut)
    ks = lambda F: [k for k in range(1, SEARCH_K_LONG + 1) if lo <= k * F <= COMB_TOP][:SEARCH_K]  # noqa: E731
    k1, k2 = ks(F1), ks(F2)
    n1 = n2 = n12 = nw = 0
    for s0 in starts:
        seg = np.asarray(x[s0:s0 + w], float)
        if not len(seg) or np.max(np.abs(seg)) < 10 ** (SILENT_DBFS / 20):
            continue
        f, L, ex = excess(seg, fs, BAND[1])
        heard = lambda F, kk: (lambda m: bool(m and (m[0] or sum(m) >= 2)))(  # noqa: E731
            [bool(ex[np.abs(f - k * F) <= max(0.25, SERIES_TOL * k * F)].max() >= COMPANION_DB) for k in kk])
        h1, h2 = heard(F1, k1), heard(F2, k2)
        nw += 1
        n1 += h1
        n2 += h2
        n12 += h1 and h2
    if n1 - n12 < APART_N or n2 - n12 < APART_N or n12 >= APART_MIN * n1 or n12 >= APART_MIN * n2:
        return False
    from scipy.stats import hypergeom
    return bool(hypergeom.cdf(n12, nw, n1, n2) <= APART_P)


def airframe_search(x, fams, fs=FS):
    """For each airframe of `PROPELLERS` not already named: {airframe, f0_hz, z, tone_hz, tone_z, first_z, identified}.
    Identified where the summed comb stands SEARCH_Z out of the record's own null and its second tone (and its
    fundamental, where in band) SEARCH_TONE_Z out of the spectrum around them; or, failing the windows' tone, where the
    tone followed in step with a comb the lines or the search found stands (`tone_in_step`: then `evidence` is "in
    step", `in_step` holds its reading, `comb_from` says which comb, and z and tone_z are None unless the search's own
    comb was the one followed); or, failing both, where enough of the airframe's geared tones stand together at one
    fundamental (`tones_together`, for an entry with `geared`: then `evidence` is "together" and `together` holds the
    reading); or, failing that too, where its geared tones ranked and summed at a found comb's fundamental stand
    (`tones_summed`: then `evidence` is "summed", `summed` holds the reading, and `comb_from` says which comb; the
    readings that did not stand are in `summed_tried`). A candidate that passes the windows' tests with its comb and its
    tone heard at different times is not
    identified by them (`tone_apart`: the share of the tone's windows the comb is heard in, under APART_MIN, while it is
    heard APART_GAP more often in the others; `refused_apart` on the entry's row where that refused one of its candidates
    and none was identified by the windows). A fixed-wing candidate whose blade-pass is a member of a slower comb
    that stands member by member is not identified (`on_slower_comb`: `_slower_comb`'s reading), nor one whose comb has
    no fundamental in the band and too few of its members without being long (`few_under_band`: SEARCH_MOST_UNDER).
    [] where the record is too short."""
    f, E, n = _mean_excess(x, fs)
    if f is None or n < 3:
        return []
    res = f[1] - f[0]
    named = {m["airframe"] for s_ in fams.get("series", []) for m in (s_.get("propeller") or {}).get("matches_in_flight", [])
             if m.get("identified")} | {m["airframe"] for m in fams.get("single", [])}

    def heights(F):
        ks = [k for k in range(1, SEARCH_K + 1) if BAND[0] <= k * F <= COMB_TOP]
        return [_peak_near(f, E, k * F, max(res / 2, 0.003 * k * F)) for k in ks]

    def comb(F):
        h = heights(F)
        return float(np.mean(np.minimum(h, SEARCH_CAP))) if h else 0.0, h

    def _stand_db(v):
        """The median, in dB, of the heights that stand (SEARCH_PRESENT); -inf where none does."""
        v = [q for q in v if q >= SEARCH_PRESENT]
        return float(np.median(10 * np.log10(v))) if v else -np.inf

    def denser(F, blades=None):
        """A comb on F / m (m = 2..8) with half its places between F's harmonics filled: F's comb is part of it (a
        T56 comb on 67.5 Hz is every sixth member of a CH-47's on 11.25). With `blades` (a rotor's or proprotor's
        entry), not where F / m is a multiple of the shaft speed F / blades and those places stand far under F's own
        harmonics: the rotor's own shaft orders."""
        ours = _stand_db(heights(F))
        for m in range(2, 9):
            g = F / m
            spots = [j * g for j in range(1, SEARCH_K * m) if j % m and BAND[0] <= j * g <= min(COMB_TOP, SEARCH_K * F)]
            v = [_peak_near(f, E, h, max(res / 2, 0.003 * h)) for h in spots]
            # ... unless, on a rotor's entry, the comb is on a multiple of the rotor's shaft speed (m divides the blade
            # count) and its members between F's stand far under F's own (SEARCH_OWN_DB): then it is the rotor's own shaft
            # orders, heard faintly under its blade-pass comb (a CH-47's 3.75 Hz), and no machine turning slower, whose
            # comb has F's harmonics as ordinary members of its own
            if len(spots) >= 4 and np.mean([q >= SEARCH_PRESENT for q in v]) >= 0.5 and \
                    not (blades and blades % m == 0 and _stand_db(v) <= ours - SEARCH_OWN_DB):
                return round(g, 3)
        return None

    def other_comb(F, ks, h, blades=None):
        """Another comb G = (a / b) F (b >= 2, a, b <= 6, a and b coprime, G not a multiple of F) holding most of F's
        harmonics that stand and two of its own places off F's comb standing too: F's comb is G's (an MV-22's 16.62-Hz
        comb, too faint for a series, had made a CH-47 comb on 11.08 Hz of its x2 and x4)."""
        there = [k for k, v in zip(ks, h) if v >= SEARCH_PRESENT]
        if not there:
            return None
        for b in range(2, 7):
            for a in range(1, 7):
                if np.gcd(a, b) != 1 or a == 1 and b == 1:
                    continue
                G = a * F / b
                on = [k for k in there if (k * b) % a == 0]          # k F = (k b / a) G
                if len(on) < max(2, 0.5 * len(there)):
                    continue
                places = [j * G for j in range(1, SEARCH_K * b + 1) if (j * a) % b and BAND[0] <= j * G <= min(COMB_TOP, SEARCH_K * F)]
                v = [_peak_in(f, E, q, max(res / 2, 0.003 * q)) for q in places]
                stand = sum(q >= SEARCH_PRESENT for q in v)
                # (not a rotor's own shaft orders -- G a multiple of F / blades: b divides the blade count -- far under
                # its comb: as in `denser`)
                if stand >= 2 and stand >= 0.5 * len(places) and \
                        not (blades and blades % b == 0
                             and _stand_db(v) <= _stand_db([q for k, q in zip(ks, h) if k in on]) - SEARCH_OWN_DB):
                    return round(G, 3)
        return None

    # the combs already read in the record: a searched comb or tone on one of them is that comb's (an MV-22 cockpit's
    # 16.6-Hz comb and its 5.5-Hz shaft orders had made a CH-47 comb on 11.07 Hz, its tone on their 41st)
    others = [s_["f0_hz"] for s_ in fams.get("series", [])] + [c["f0_hz"] for c in fams.get("clocks", [])]
    others += [m["hz"] for m in fams.get("single", [])]

    lines_of = {s_["f0_hz"]: [m["hz"] for m in s_.get("members", [])] for s_ in fams.get("series", [])}

    def read_low(G, F):
        """A series on G = F / m (m = 2, 3, 4) most of whose lines are F's own harmonics is F's comb with its fundamental
        read low, not another comb: an MV-22's 19.8, 59.4, and 99.0 Hz with one line of the track at 29.7 made a series
        on 9.90 Hz (D025), and the search then gave the MV-22's every harmonic, and its tone (55.49 F is 110.98 x F / 2),
        to "another comb"."""
        m = round(F / G)
        if not (2 <= m <= 4 and abs(F - m * G) <= 0.01 * F and lines_of.get(G)):
            return False
        mine = [hz for hz in lines_of[G] if round(hz / F) >= 1 and abs(hz - round(hz / F) * F) <= max(0.3, 0.003 * hz)]
        return len(mine) > SEARCH_OWN_LOW * len(lines_of[G])

    def read_high(G, F, lc):
        """A series or lone line on G = m F (m = 2 to READ_HIGH_M) is F's own comb heard from above, not another comb,
        where F's comb stands member by member (`_long_comb`, which asks its members off every 2nd, 3rd, 5th, and 7th
        place to stand without the rest: a comb on m F fills only every m-th). Round 5 (agent `phone`): a phone's or a
        camera's low cut takes a rotor's lowest members, and the lines then read what is left as a series on 2 F or 3 F
        -- a CH-47 cabin (held-out 2026-11-22, DVIDS 955248) through a phone with a 45-Hz cut: series on 22.48 Hz (its
        x4, x6 ... x18) and on 33.75 Hz (x3, x9, x15), with its own comb standing on 11.242 Hz at 22 of 23 members --
        and `on_other` gave three quarters of the comb's members to "another comb"."""
        m = round(G / F)
        return bool(lc and lc["stands"] and 2 <= m <= READ_HIGH_M and abs(G - m * F) <= max(0.06, SERIES_TOL * G))

    def on_other(hz, F, lc=None):
        return next((G for G in others if abs(G - F) > 0.01 * F and abs(hz - round(hz / G) * G) <= max(0.3, 5e-4 * hz)
                     and round(hz / G) >= 1 and not read_low(G, F) and not read_high(G, F, lc)), None)

    def shaft_of(F):
        """The propeller entry whose shaft orders a rotor entry's comb on F is: F within MATCH of that propeller's shaft
        speed, and the member at its blade count (its blade-pass) standing, SEARCH_BLADE_DB over every other member of
        the comb (to SEARCH_K_LONG). A C-130's, a C-130J's, or a P-3's propellers turn at 17.0 Hz, inside an H-60's window
        and at the edge of an MV-22's (where `in_range` already turns away a fit that has left the window). Asked only of
        a comb the long comb carries (see where it is called)."""
        for b in PROPELLERS:
            if b.get("kind") in ("rotor", "proprotor"):
                continue
            n_b, bp = b["blades"], b["blades"] * b["rpm"] / 60
            if abs(n_b * F - bp) > MATCH * bp:
                continue
            hk = {k: _peak_near(f, E, k * F, max(res / 2, 0.003 * k * F)) for k in range(1, SEARCH_K_LONG + 1)
                  if BAND[0] <= k * F <= COMB_TOP}
            rest = [v for k, v in hk.items() if k != n_b]
            if hk.get(n_b, 0.0) >= SEARCH_PRESENT and rest and \
                    10 * np.log10(hk[n_b]) - 10 * np.log10(max(max(rest), 1e-9)) >= SEARCH_BLADE_DB:
                return b["name"].split()[0]
        return None

    def shaft_in_window(a):
        """The propeller entry that turns inside rotor entry `a`'s window, read at its own shaft speed: the highest peak
        of the record (a local maximum: not the flank of a line beyond the stretch) at its blade count times the window,
        where that propeller's MATCH reaches into it, is its blade-pass, and it stands SEARCH_BLADE_DB over every other
        order of that shaft (to SEARCH_K_LONG), another of which stands too -- `shaft_of`'s test, at the propeller's
        place rather than the comb's fitted F. Asked of a comb whose fundamental is not asked (`freed`;
        SEARCH_SHAFT_FREED). (Its highest bin alone took a T56's 68.0 Hz, beyond an Osprey's window at 333 rpm, from the
        flank it lays on the window's edge, and three Osprey cabins planted in AC-130 tracks were lost so.)"""
        bp_a = a["blades"] * a["rpm"] / 60
        lo, hi = bp_a * (1 - _match(a)), bp_a * (1 + _match(a))
        for b in PROPELLERS:
            if b.get("kind") in ("rotor", "proprotor"):
                continue
            n_b, bp = b["blades"], b["blades"] * b["rpm"] / 60
            s_lo, s_hi = max(lo, bp / n_b * (1 - MATCH)), min(hi, bp / n_b * (1 + MATCH))
            sel = [j for j in np.flatnonzero((f >= n_b * s_lo) & (f <= n_b * s_hi))
                   if 0 < j < len(E) - 1 and E[j] >= E[j - 1] and E[j] >= E[j + 1]]
            if s_lo >= s_hi or not sel:
                continue
            G = float(f[max(sel, key=lambda j: E[j])]) / n_b
            hk = {k: _peak_near(f, E, k * G, max(res / 2, 0.003 * k * G)) for k in range(1, SEARCH_K_LONG + 1)
                  if BAND[0] <= k * G <= COMB_TOP}
            rest = [v for k, v in hk.items() if k != n_b]
            # (a shaft's orders: another of them stands too -- a lone line there is no propeller's: an Osprey at 333 rpm
            # through a phone, planted in DOD_111689030, held-out 2026-11-23 DVIDS 872282, beside the track's own line at
            # 101.25 Hz, every other order of 16.875 Hz at the floor)
            if hk.get(n_b, 0.0) >= SEARCH_PRESENT and rest and max(rest) >= SEARCH_PRESENT and \
                    10 * np.log10(hk[n_b]) - 10 * np.log10(max(rest)) >= SEARCH_BLADE_DB:
                return b["name"].split()[0]
        return None

    # the combs the lines have named, by airframe (for `contended`)
    named_at = {}
    for s_ in fams.get("series", []):
        for m in (s_.get("propeller") or {}).get("matches_in_flight", []):
            if m.get("identified"):
                named_at.setdefault(m["airframe"], []).append(s_["f0_hz"])
    for m in fams.get("single", []):
        named_at.setdefault(m["airframe"], []).append(m["hz"])

    def stands(ratio, F, blades):
        """A tone at ratio x F by the second tone's own test here: SEARCH_TONE_Z out of the spectrum around it,
        SEARCH_PRESENT, and on a short record unrivalled among the places beside it. (stands, its z.)"""
        cb = ratio * F
        tb = max(res, COMPANION_TOL * cb)
        zb = _z_local(f, E, cb, tb, peak=True)
        return bool(zb >= SEARCH_TONE_Z and _peak_in(f, E, cb, tb) >= SEARCH_PRESENT
                    and (n >= SEARCH_SHORT or _tone_rivals(f, E, F, ratio, blades, zb)[0] == 0)), round(float(zb), 1)

    def partner(a, F):
        """An entry's `partner` tone on the comb on F (a UH-1Y's 139.5 x beside its 34.50 x), which its name needs as
        well: {ratio, hz, z, stands}; None for an entry without one."""
        pt = a["companion"].get("partner")
        if not pt:
            return None
        ok, zb = stands(pt["ratio"], F, a["blades"])
        return dict(ratio=pt["ratio"], hz=round(pt["ratio"] * F, 2), z=zb, stands=ok)

    def contended(a, F):
        """One comb is one aircraft's (`_contenders`): the other entry whose second tone stands on the comb on F too --
        by the tone's own test here (`stands`; the tone alone, with or without its partner), or because the lines have
        named that entry on this comb -- or None. A 22-s piece of a UH-1Y cabin (DVIDS 426492, 44 s into its span from
        523 s) had been named an Osprey at 397 rpm: its comb on 19.561 Hz, a peak of z 6.3 at 55.49 x that in 10 windows,
        and its own tone at 34.50 x."""
        for b in _contenders(a, F):
            if any(abs(G - F) <= 0.01 * F for G in named_at.get(b["name"], ())) or stands(b["companion"]["ratio"], F, b["blades"])[0]:
                return b["name"]
        return None

    given = _given(fams)
    # the record's own low cut (a phone's, or a camera's): a rotor's comb is read member by member from above it
    cut = low_cut(x, fs)
    # the codec frame families the lines read in this record (`_on_codec_frames`, CODEC_COMB_SIGMAS)
    framed_rates = [c_["frame_hz"] for c_ in fams.get("codec", []) if c_.get("frame_hz")]
    combs_found = []          # every comb the search scores SEARCH_Z or more, at any entry: (fitted F, z) (`SEARCH_OWN_K`)
    null = np.array([comb(F)[0] for F in np.geomspace(9.0, 400.0, 2500)])
    med = float(np.median(null))
    mad = 1.4826 * float(np.median(np.abs(null - med))) or 1e-9

    def comb_up(F):
        """The summed comb of a rotor whose blade-pass lies under the record's own cut: its first SEARCH_K members over
        the cut, capped as in `comb` (its own null below: the same sum at every fundamental of the null's grid)."""
        v = [_peak_near(f, E, k * F, max(res / 2, 0.003 * k * F)) for k in range(1, SEARCH_K_LONG + 1)
             if cut <= k * F <= COMB_TOP][:SEARCH_K]
        return float(np.mean(np.minimum(v, SEARCH_CAP))) if v else 0.0
    if cut > BAND[0]:
        null_up = np.array([comb_up(F) for F in np.geomspace(9.0, 400.0, 2500)])
        med_up = float(np.median(null_up))
        mad_up = 1.4826 * float(np.median(np.abs(null_up - med_up))) or 1e-9
    out = []
    W_cache = [None]          # the record's windows for `integrated`, read once, only where it is asked
    for a in PROPELLERS:
        if a["name"] in named:
            continue
        bpf = a["blades"] * a["rpm"] / 60
        # a step of a twentieth of a per cent: in steps of res/4 a CH-47's 11.25 Hz was never tried (0.56 % apart), and
        # its tone, 61.44 times further out, was looked for 2.5 Hz off (held-out sourcing, 2026-11-22)
        grid = np.arange(bpf * (1 - _match(a)), bpf * (1 + _match(a)), min(res / 4, 5e-4 * bpf))
        # a rotor's or proprotor's blade-pass under the record's own low cut (`low_cut`; round 5), where the chain took the
        # comb's bottom (`freed`, below), is read as one under the band is (a CH-47's): from its members over the cut, its
        # fundamental not asked, five of its first six members over the cut standing (SEARCH_MOST_UNDER) unless its long
        # comb stands, its summed comb over those six against its own null. The places tried are the search's own
        up = a.get("kind") in ("rotor", "proprotor") and cut > BAND[0] and bpf * (1 + _match(a)) < cut
        vals = [comb(F)[0] for F in grid]
        # the grid's local maxima, best first (at most SEARCH_TRY): a track's own strong line near the blade-pass can hold
        # the best place while the airframe's comb stands at the next (an H-60 planted at 17.24 Hz beside a track's line
        # at 17.37, round r3)
        vals = np.asarray(vals)
        places = _search_places(vals)
        # a rotor's comb read member by member to SEARCH_K_LONG: where it stands, that place is tried too (last, and
        # whatever the six-harmonic sum makes of it)
        rotor = a.get("kind") in ("rotor", "proprotor")
        FL = _long_comb_place(f, E, bpf, given, _match(a)) if rotor else None
        if FL is not None:
            grid, vals = np.append(grid, FL), np.append(vals, comb(FL)[0])
        tried, seen = [], []
        for i in places + ([len(grid) - 1] if FL is not None else []):
            own_place = FL is not None and i == len(grid) - 1
            if len(tried) >= SEARCH_TRY and not own_place:
                continue
            F = F0 = float(grid[i])
            # F from its harmonics' own peaks, with its uncertainty: the summed comb is flat over each harmonic's window
            # (+-0.3 %, or half a bin: 0.56 % at a CH-47's 22.5 Hz), so the grid's F is good only to that, and the second
            # tone, 61.44 x F out on a CH-47, would be looked for 2-3 Hz away (two held-out cabins, 2026-11-23; DVIDS
            # 909460 planted, 2026-11-25); read where the harmonics that stand peak (`_search_f0`)
            # (the long comb's own place from all its members' humps: the high ones place F k times more closely)
            fit = _search_f0(f, E, F, kmax=SEARCH_K_LONG if own_place else SEARCH_K)
            sd = None
            if fit:
                F, sd = fit[0], fit[1]
            # two places of the grid on one comb (its flat top broken by the noise in a weak harmonic's window) are one:
            # fits that agree within their uncertainties
            if any(abs(F - G) <= max(1e-4 * G, 2 * ((sd or 0.0) + gs)) for G, gs in seen):
                continue
            seen.append((F, sd or 0.0))
            # ... and only where the chain did take the comb's bottom: its lowest member in the band (the fundamental; a
            # CH-47's x2) fails the fundamental's own test (SEARCH_TONE_Z out of the spectrum around it). Where it passes it
            # is asked as before (an H-60 cabin whose camera's floor lies 20 dB down under 50 Hz, held-out 2026-11-25
            # DVIDS 556528 from 4 s, holds its 17.2-Hz fundamental at z 12)
            bottom = F if F >= BAND[0] else 2 * F
            freed = up and _z_local(f, E, bottom, max(res / 2, 0.003 * bottom), peak=True) < SEARCH_TONE_Z
            low_f = cut if freed else BAND[0]
            z = (comb_up(F0) - med_up) / mad_up if freed else (vals[i] - med) / mad
            if z >= SEARCH_Z:
                combs_found.append((F, float(z)))
            h = comb(F)[1]
            # a rotor's first SEARCH_K members over the record's own low cut (`low_cut`, round 5): what SEARCH_MOST,
            # SEARCH_MOST_UNDER, and the multiples' rule below ask of its comb where the chain took its bottom (`freed`).
            # Under the cut the chain kept nothing, and a CH-47 heard through a phone from its 4th member up stood at none
            # of x2 and x3. Elsewhere it is read as before
            if freed:
                kh = [(k, _peak_near(f, E, k * F, max(res / 2, 0.003 * k * F))) for k in range(1, SEARCH_K_LONG + 1)
                      if cut <= k * F <= COMB_TOP][:SEARCH_K]
            else:
                kh = [(k, v) for k, v in zip([k for k in range(1, SEARCH_K + 1) if BAND[0] <= k * F <= COMB_TOP], h)]
            most = float(np.mean([v >= SEARCH_PRESENT for _, v in kh])) if kh else 0.0
            c = a["companion"]["ratio"] * F
            # the tone's window is not widened by F's uncertainty (widened by 3 sigma of the tone's place, an HC-130's
            # cabin, held-out 718954, was named a CH-47: one weak harmonic at 44.66 Hz gave F to 0.07 %, and a cabin line
            # 1.7 Hz from the tone's place stood in the wider window)
            ctol = max(res, COMPANION_TOL * c)
            # a comb whose fitted F has left the airframe's range is not that airframe's: a P-3's shaft orders on 16.98 Hz,
            # reached from the top of an MV-22's range (16.65 Hz + 1.5 %), held-out 465041
            in_range = abs(F - bpf) <= _match(a) * bpf
            # ... and named only where the airframe flies (`_in_flight`; round 4): MATCH is where a comb is looked for,
            # and the fitted F of a comb that is not the airframe's lands anywhere in it -- a P-3's 34 and 68 Hz as a
            # CH-47's x3 and x6 on 11.32-11.33 Hz, an H-60 cabin's lines on 11.37 Hz, a CH-47's rotor harmonics as a
            # C-130J's comb on 101.52 Hz. Not part of comb_ok: a comb misread by a few tenths of a per cent is still
            # offered to the follower, which finds its fundamental again by itself (`tone_in_step` asks it of that one)
            flight = _in_flight(a, F)
            tz = _z_local(f, E, c, ctol, peak=True)
            near = np.flatnonzero(np.abs(f - c) <= ctol)
            tone_at = float(f[near[int(np.argmax(E[near]))]]) if len(near) else c     # where the tone's window peaks
            # (the fundamental's window is half a bin: where the line's peak falls in the next bin the one bin held is
            # called leaning and a true fundamental is refused -- an MV-22's 16.6 Hz at 27 dB read z -1.5 in PR072. Left
            # so: widened to a bin either side it took a line 0.10 Hz off for the fundamental, and an MV-22 at 333 rpm
            # planted in PR44 was named at 397 rpm too, on PR44's own 60-Hz and 1,105-Hz lines, round 2)
            fz = _z_local(f, E, F, max(res / 2, 0.003 * F), peak=True) if F >= low_f else None
            lc = _long_comb(f, E, F, given) if rotor else None
            long = bool(lc and lc["stands"])
            dense = denser(F, a["blades"] if rotor else None) if z >= SEARCH_Z or long else None
            ks = [k for k in range(1, SEARCH_K + 1) if BAND[0] <= k * F <= COMB_TOP]
            there = [k * F for k, v in zip(ks, h) if v >= SEARCH_PRESENT]
            taken = [hz for hz in there if on_other(hz, F, lc)]
            theirs = (len(taken) >= 0.5 * len(there)) if there else False
            tone_theirs = on_other(c, F, lc)
            # ... and so is a fundamental on another comb: a CH-47 cabin's rotor 9th harmonic (101.27 Hz) had stood for a
            # C-130J's blade-pass, 0.27 Hz off, with a 547.3-Hz cabin line at 5.39 x 101.54
            first_theirs = on_other(F, F, lc) if F >= BAND[0] else None
            coarser = other_comb(F, ks, h, a["blades"] if rotor else None) if z >= SEARCH_Z or long else None
            # a comb whose standing members all lie on multiples of one m >= 2 is the comb of m x F, not F's: a C-130J's
            # 102.06-Hz blade-pass is every 5th place of a comb on 20.41 Hz, an Osprey's blade-pass at 410 rpm, and one
            # C-130J cabin (DVIDS 547512) has tones of its own at 1,138.4 and 1,140.7 Hz, 55.49 x 20.5; an NP2000
            # C-130H's 136 Hz is every 2nd place of a T56's 68 (round r9). On the 173 spans of the three development
            # sets none of the 119 candidates named stood so, and 120 with z >= SEARCH_Z that did were all refused
            # already by another guard (a P-3's 34 and 68 Hz as a CH-47's x3 and x6 with a tone z of 18)
            # (But a rotor whose blade-pass lies under the band is heard from x2, and at a low level its x2, x4, and x6 are
            # what stand: m = 2 is no sign there. Refusing it lost two of 751 namings of the planted cabin recordings, a
            # CH-47, DVIDS 971765, at 6 and 12 dB on PURSUE track DOD_111721747; with the exception, none.)
            # (Round 4: such a comb, three of its five members and no long comb, is no longer taken at all:
            # SEARCH_MOST_UNDER. The exception still keeps a long comb whose first six stand only at x2, x4, and x6.)
            on_multiples = int(np.gcd.reduce([k for k, v in kh if v >= SEARCH_PRESENT] or [0]))
            multiple = round(on_multiples * F, 3) if on_multiples >= 2 and not (on_multiples == 2 and F < low_f) else None
            # loudest at its blade-pass, as in its own cabin: a comb heard from x2 is no propeller's (PR107's own ~100-Hz
            # lines had stood in for a planted comb's missing fundamental)
            # ... and near the loudest of all (within SEARCH_FIRST): a CH-47 cabin's 204-Hz comb, heard at x2, 4 and 6 of 102.1
            # with nothing at x3 and x5 and the rotor's 9th harmonic (101.25 Hz) beside x1, has a tone at 5.39 x 102.1 and
            # was named a C-130J where it was injected into PURSUE tracks; on every T56, C-130J and C-2A clip the fundamental
            # is 1.6-140 times the next member, on those CH-47s 0.02-0.25
            first = _peak_near(f, E, F, max(res / 2, 0.003 * F))
            # (for a fixed-wing propeller only: its cabin is loudest at the blade-pass; a rotorcraft's is heard from the
            # rotor's multiples -- an MV-22 cabin whose fundamental stood under its x2 had been lost, held-out 2026-11-22)
            fixed = a.get("kind") not in ("rotor", "proprotor")
            loud = F < low_f or (bool(h) and first >= 0.5 * float(np.median(h))
                                   and (not fixed or len(h) < 2 or first >= SEARCH_FIRST * max(h[1:])))
            # the comb's own tests apart from the tone's: a comb that passes them and lacks only the windows' tone is
            # read again with the tone followed in step (`tone_in_step`, below)
            # (a long comb that stands member by member needs neither the six-harmonic sum's z nor its fundamental:
            # `_long_comb`; SEARCH_MOST of its first six harmonics must still stand, and every other guard holds)
            # ... and where the long comb is what carries the comb -- the sum's z or one of the fundamental's tests
            # fails -- it must not be a propeller's shaft orders (`shaft_of`). Asked only then: a comb with the sum's z
            # and its fundamental is asked nothing more than before, and asked of every rotor's comb the test refused
            # four drawn H-60 combs in PR072 (6-12 dB, release encode: the encode's floor under 60 Hz buried x1 to x3
            # and left x4, 68.9 Hz, 6 dB the highest; round 2, the official `airframes` study on 56d4dbc)
            carried = long and not (z >= SEARCH_Z and loud and (fz is None or fz >= SEARCH_TONE_Z))
            shaft = shaft_of(F) if carried else None
            # ... and where the chain took the comb's bottom, whether a propeller turns in the window (`shaft_in_window`)
            if shaft is None and freed and SEARCH_SHAFT_FREED:
                shaft = shaft_in_window(a)
            # a comb with no fundamental in the band shows more of itself: four of its five members, or the long comb
            # (SEARCH_MOST_UNDER)
            under = bool(F < low_f and not long and most < SEARCH_MOST_UNDER)
            comb_ok = ((z >= SEARCH_Z or long) and most >= SEARCH_MOST and dense is None and not theirs and (loud or long)
                       and first_theirs is None and (fz is None or fz >= SEARCH_TONE_Z or long) and coarser is None
                       and in_range and multiple is None and shaft is None and not under)
            # ... and no comb on a codec's frame rate (CODEC_COMB_HZ: the encoder's own lines)
            frames = _on_codec_frames(F, sd, framed_rates)
            comb_ok = comb_ok and not frames
            tone_ok = tz >= SEARCH_TONE_Z and _peak_in(f, E, c, ctol) >= SEARCH_PRESENT
            # ... and, for an entry with a `ceiling` (the T-6's), its peak, read between the bins, not over it (`_tone_over`)
            tone_ok = tone_ok and not _tone_over(a, F, _tone_place(f, E, c, ctol))
            # on a short record the tone must stand unrivalled beside it (SEARCH_SHORT)
            rivals = None
            if tone_ok and n < SEARCH_SHORT:
                rivals = _tone_rivals(f, E, F, a["companion"]["ratio"], a["blades"], tz)[0]
                tone_ok = rivals == 0
            # a fixed-wing propeller's comb of two members, where SEARCH_MOST alone refuses the comb (`_few_members`):
            # asked only of a comb that passes every other test of comb_ok and whose tone the windows hold. comb_ok
            # itself is left as it was, so such a comb is no more a candidate for a tone followed in step than before
            few = None
            if (fixed and a["companion"].get("within") and not comb_ok and tone_ok and most < SEARCH_MOST
                    and z >= SEARCH_Z and dense is None and not theirs and loud and first_theirs is None
                    and fz is not None and fz >= SEARCH_TONE_Z and coarser is None and in_range and multiple is None):
                few = _few_members(a, f, E, F, fit, h, c, ctol, fams)
            # ... and its blade-pass no member of a slower machine's comb that stands member by member (`_slower_comb`): a
            # CH-47's 9th harmonic, 101.47 Hz, had stood for a C-130J's blade-pass in a mix in which the lines read no
            # series of the rotor's for `first_theirs` to know. For a fixed-wing propeller (a rotor's entry lies too
            # low to be a member of a comb in the band, but for an Osprey's at F / 2, where `denser` already looks);
            # asked of a comb that passes every other test, and then one of the comb's own tests (so such a comb is no
            # candidate for a tone followed in step either)
            slower = _slower_comb(f, E, F, a["blades"], given) if fixed and (comb_ok or bool(few and few["found"])) else None
            comb_ok = comb_ok and slower is None
            ok = (comb_ok or bool(few and few["found"])) and flight and slower is None and tone_theirs is None and tone_ok
            # ... and comb and tone heard at the same times: a tone held in windows the comb is missing from, while the
            # comb stands in the others, is another source's (`_apart`). For a fixed-wing propeller only, whose comb a
            # governor holds through the record with its fundamental in the band: a rotor's comb fades and returns
            # (a CH-47 cabin cut from several takes, DVIDS 152565, has its comb in 55 % of the 38 windows with its tone
            # and 90 % of the others; a synthetic CH-47 at 6 dB stood in none of its tone's 8 windows and 31 % of the rest)
            apart = _apart(x, F, c, fs) if ok and fixed else None
            ok = ok and apart is None
            # the tone's family standing in for a tone not heard (a CH-47's 115.2 and 345.6 Hz for its 691.2): every
            # member by the tone's own tests, and none on another comb; every other test as above
            fam, by_family = a["companion"].get("family"), None
            if not ok and fam and not tone_ok:
                mem = [(r, _z_local(f, E, r * F, max(res, COMPANION_TOL * r * F), peak=True),
                        _peak_in(f, E, r * F, max(res, COMPANION_TOL * r * F)), on_other(r * F, F, lc)) for r in fam["ratios"]]
                by_family = [dict(ratio=r, hz=round(r * F, 2), z=round(float(v), 1), peak=round(float(pk), 2),
                                  on_other=None if oth is None else round(oth, 3)) for r, v, pk, oth in mem]
                ok = comb_ok and flight and all(v >= SEARCH_TONE_Z and pk >= SEARCH_PRESENT and oth is None for r, v, pk, oth in mem)
            # an entry's partner tone, which its name needs as well (a UH-1Y's 139.5 x)
            with_ = partner(a, F) if ok else None
            ok = ok and (with_ is None or with_["stands"])
            # one comb is one aircraft's: named by neither where another entry's second tone stands on it too
            rival_z = max([stands(b["companion"]["ratio"], F, b["blades"])[1] for b in _contenders(a, F)], default=None) if ok else None
            also = contended(a, F) if ok else None
            ok = ok and also is None
            tried.append(dict(airframe=a["name"], f0_hz=round(F, 3), f0_sd_hz=None if sd is None else round(sd, 4),
                              fit_k=[k for k, _, _ in fit[2]] if fit else [], in_range=bool(in_range), in_flight=bool(flight),
                              z=round(z, 1), present=round(most, 2), denser_hz=dense,
                              on_other=round(len(taken) / len(there), 2) if there else None,
                              tone_on_other=None if tone_theirs is None else round(tone_theirs, 3),
                              tone_hz=round(c, 2), tone_at_hz=round(tone_at, 2), tone_z=round(tz, 1),
                              first_z=None if fz is None else round(fz, 1),
                              other_comb_hz=coarser, first_on_other=None if first_theirs is None else round(first_theirs, 3),
                              multiple_hz=multiple, tone_family=by_family, tone_rivals=rivals,
                              long_comb=long if rotor else None, long_p=None if lc is None else float(f"{lc['p_all']:.2g}"),
                              long_off_p=None if lc is None else float(f"{max(lc['p_off'].values()):.2g}"),
                              long_stand=None if lc is None else f"{lc['stand']}/{lc['members']}", shaft_of=shaft,
                              identified=bool(ok), comb_ok=bool(comb_ok), tone_apart=apart, few_members=few,
                              under_cut=bool(freed),
                              on_slower_comb=slower, few_under_band=under, windows=n,
                              **({} if not frames else dict(on_codec_frames=True)),
                              **({} if with_ is None else dict(partner=with_)),
                              **({} if rival_z is None else dict(contender_z=rival_z)),
                              **({} if also is None else dict(contended_by=also))))
        # the first candidate that passes every test; else the best-scoring one, as it was read
        pick = next((q for q in tried if q["identified"]), tried[0] if tried else None)
        if pick is not None:
            pick["candidates"] = len(tried)
            # the row says so where a candidate was refused only for its tone heard apart from its comb (the best-scoring
            # candidate, which the row shows when none is identified, need not be that one)
            ap = next((q for q in tried if q["tone_apart"] is not None), None)
            if ap is not None and not pick["identified"]:
                pick["refused_apart"] = dict(f0_hz=ap["f0_hz"], tone_hz=ap["tone_hz"], share=ap["tone_apart"])
        if pick is None or not pick["identified"]:
            # a comb found (by the lines or here) whose tone the 4-s windows do not hold: the tone followed through the
            # whole record in step with the blade-pass. A CH-47's rotor wanders 0.1-0.5 % and spreads its 691-Hz tone over
            # 3-14 bins of a window; and where the comb's fundamental was misread the comb is found again by itself
            # (a tone in step is not refused for lying on another comb of the record, as the windows' tone is: in step
            # with this comb, that other comb is geared to it, the same machine's -- a CH-47's 691-Hz tone is the 6th
            # harmonic of its own 115.1-Hz series, and the windows' guard had refused it in 41 of 70 plants of DVIDS 909460)
            # (no comb that is a member of a slower machine's comb, whether or not the lines had named it: a lone line on
            # a CH-47's 9th harmonic, 101.35 Hz, with a track's own 547-Hz line "in step" with it had named a C-130J --
            # held-out 2026-11-22, DVIDS 854804 at 0 dB through a phone in DOD_111721693, the one wrong reading of 12 that
            # the lines' and the search's own tests left in the round's focused study; `_slower_comb`)
            steps = [q for q in _step_candidates(fams, a, tried) if _slower_comb(f, E, q[0], a["blades"], given) is None]
            for F, how in steps[:FOLLOW_TRY]:
                st = tone_in_step(x, F, a, fs)
                # ... under the record's own low cut only where the windows hear the tone too (TONE_UNDER_CUT)
                if (st["found"] and TONE_UNDER_CUT and st.get("tone_hz") and st["tone_hz"] < cut
                        and not stands(a["companion"]["ratio"], st["f0_hz"], a["blades"])[0]):
                    st = dict(st, found=False, why="the tone under the record's own low cut, not standing in the windows")
                # ... with the entry's partner tone, where it has one, standing in the windows at the comb as followed
                with_ = partner(a, st["f0_hz"]) if st["found"] else None
                if st["found"] and with_ is not None and not with_["stands"]:
                    st = dict(st, found=False, why="the entry's partner tone does not stand", partner=with_)
                if st["found"] and contended(a, st["f0_hz"]) is not None:       # one comb is one aircraft's
                    st = dict(st, found=False, why="another entry's second tone stands on this comb too",
                              contended_by=contended(a, st["f0_hz"]))
                if st["found"]:
                    base = next((q for q in tried if q["comb_ok"] and abs(q["f0_hz"] / F - 1) < 1e-6), None)
                    pick = dict(base or dict(airframe=a["name"], z=None, tone_z=None, first_z=None, windows=n),
                                f0_hz=round(st["f0_hz"], 3), tone_hz=st["tone_hz"], identified=True, evidence="in step",
                                comb_from=how, in_step=st, candidates=len(tried), **({} if with_ is None else dict(partner=with_)))
                    break
                if pick is not None:
                    pick.setdefault("in_step_tried", []).append(dict(st, start_hz=round(F, 3), comb_from=how))
        if (pick is None or not pick["identified"]) and a.get("geared"):
            # ... and its geared tones read together (`tones_together`): enough sources at one fundamental name it where
            # its one second tone is not heard (a CH-47's glass cockpit, DVIDS 892431, or its hellhole camera, 418867)
            # or the comb fails a test on the rotor's own lines
            tg = tones_together(f, E, a)
            fb = tg["f0_hz"] if tg["f0_hz"] >= BAND[0] else 2 * tg["f0_hz"]
            freed_tg = up and _z_local(f, E, fb, max(res / 2, 0.003 * fb), peak=True) < SEARCH_TONE_Z
            tg["comb_z"] = round(float((comb_up(tg["f0_hz"]) - med_up) / mad_up if freed_tg
                                       else (comb(tg["f0_hz"])[0] - med) / mad), 1)
            need = a["geared"]["need"]
            # (a comb on a codec's frame rate is the encoder's, and does not stand for the airframe's: CODEC_COMB_HZ)
            framed = _on_codec_frames(tg["f0_hz"])
            tg["found"] = bool(tg["standing"] >= need[1] or (tg["standing"] >= need[0] and tg["comb_z"] >= SEARCH_Z and not framed))
            if tg["found"] and contended(a, tg["f0_hz"]) is not None:           # one comb is one aircraft's
                tg["found"], tg["contended_by"] = False, contended(a, tg["f0_hz"])
            if tg["found"]:
                pick = dict(pick or dict(airframe=a["name"], z=None, tone_z=None, first_z=None, windows=n),
                            f0_hz=round(tg["f0_hz"], 3), identified=True, evidence="together", together=tg, candidates=len(tried),
                            under_cut=bool(freed_tg))
            elif pick is not None:
                pick["together"] = tg
        if (pick is None or not pick["identified"]) and a.get("geared"):
            # ... and its geared tones summed (`tones_summed`) at the fundamental of a comb already found: tones that each
            # fall short of standing, ranked among the places beside them and added up. The combs are those a tone in step
            # is looked for on, a lone line apart: a series of the lines, and the search's own that passed every test of
            # the comb (the search's own also where a lone line beside it had taken its place in that list: H-60 878819
            # planted in PURSUE track 24). Without a comb nothing is read: scanned over an entry's range the summed tones
            # reach by chance what they are asked for at one fundamental (see SUMMED_P)
            combs = []
            # (and where the airframe flies: the tones are read at the comb's own fundamental, `_in_flight`)
            for F, how in ([q for q in _step_candidates(fams, a, tried) if q[1] != "line"]
                           + [(q["f0_hz"], "search") for q in tried if q["comb_ok"]]):
                if all(abs(F / G - 1) > 0.002 for G, _ in combs) and _in_flight(a, F):
                    combs.append((F, how))
            for F, how in combs[:FOLLOW_TRY]:
                sm = dict(tones_summed(f, E, a, F), comb_from=how)
                if sm["found"] and contended(a, F) is not None:                 # one comb is one aircraft's
                    sm["found"], sm["contended_by"] = False, contended(a, F)
                if sm["found"]:
                    base = next((q for q in tried if q["comb_ok"] and abs(q["f0_hz"] / F - 1) < 1e-6), None)
                    pick = dict(base or pick or dict(airframe=a["name"], z=None, tone_z=None, first_z=None, windows=n),
                                f0_hz=round(F, 3), identified=True, evidence="summed", comb_from=how, summed=sm,
                                candidates=len(tried), **{k: pick[k] for k in ("in_step_tried", "together") if pick and k in pick})
                    break
                if pick is not None:
                    pick.setdefault("summed_tried", []).append(sm)
        if (pick is None or not pick["identified"]) and INTEGRATED and a.get("measured_flight_hz"):
            # ... and, failing every reading above, the tones integrated over every window (`integrated`) at the
            # search's own comb candidates (and the lines' series), each held to every test of the comb that `comb_ok`
            # asks -- the six-harmonic sum's z at INTEGRATED_COMB_Z where SEARCH_Z is asked of the windows' tone -- and
            # every guard on the tone; the first that passes names the entry
            if W_cache[0] is None:
                fw, Ew, _ = _excess_windows(x, fs)
                W_cache[0] = _Windows(fw, Ew) if fw is not None and len(Ew) >= 3 else False
            cands = []
            for F0, how in ([(q["f0_hz"], "search") for q in tried] + [q for q in _step_candidates(fams, a, tried) if q[1] == "series"]):
                if all(abs(F0 / G - 1) > 0.002 for G, _ in cands):
                    cands.append((float(F0), how))
            cands = cands[:FOLLOW_TRY + 1]
            if INTEGRATED_SCAN and W_cache[0]:
                # (the realistic ceiling's reading, `match` round 5: the entry's whole range in flight scanned, the
                # places whose comb stands and whose tones pass, best first, each then held to every test below)
                from scipy.stats import norm

                def comb_z_scan(F_, rotor_=rotor):
                    z_ = (comb(F_)[0] - med) / mad
                    if rotor_:
                        z_ = max(z_, float(norm.isf(max(_long_comb(f, E, F_, given)["p_all"], 1e-300))))
                    return float(z_)
                for F0, _ in integrated_places(integrated(W_cache[0], a, comb_z_scan), short=n < SEARCH_SHORT)[:INTEGRATED_SCAN_TRY]:
                    if all(abs(F0 / G - 1) > 0.002 for G, _ in cands):
                        cands.append((float(F0), "scan"))
            tried_ig = []
            sd_of = {q["f0_hz"]: q.get("f0_sd_hz") for q in tried}
            for F0, how in (cands if W_cache[0] else []):
                # the comb's own tests at F0, as in the candidates' loop (`comb_ok`), the sum's z at INTEGRATED_COMB_Z
                F = F0
                h = comb(F)[1]
                ks = [k for k in range(1, SEARCH_K + 1) if BAND[0] <= k * F <= COMB_TOP]
                most = float(np.mean([v >= SEARCH_PRESENT for v in h])) if h else 0.0
                zsum = (comb(F)[0] - med) / mad
                lc = _long_comb(f, E, F, given) if rotor else None
                long = bool(lc and lc["stands"])
                fz = _z_local(f, E, F, max(res / 2, 0.003 * F), peak=True) if F >= BAND[0] else None
                # a series of the lines on m F (m >= 2) whose lines are all F's harmonics, while F's own members off
                # every m-th stand too, is F's comb read from its m-th member, not another comb (a CH-47 cabin's comb
                # read by the lines on 22.47 Hz, its x2, and on 33.70, its x3: round 5, 2026-11-25 set, 8 of 45
                # readings the integrated tone names refused for it) -- `read_low`'s case the other way up
                def read_high_ig(G, F=F):         # not `read_high`: that name is the search's own closure (agent `phone`)
                    m_ = int(round(G / F))
                    if m_ < 2 or abs(G - m_ * F) > 0.01 * G or not lines_of.get(G) or not INTEGRATED_READ_HIGH:
                        return False
                    if not all(round(hz / F) >= 1 and abs(hz - round(hz / F) * F) <= max(0.3, 0.003 * hz) for hz in lines_of[G]):
                        return False
                    off = [k for k in range(1, 13) if k % m_ and BAND[0] <= k * F <= COMB_TOP
                           and _peak_near(f, E, k * F, max(res / 2, 0.003 * k * F)) >= SEARCH_PRESENT]
                    return len(off) >= 2

                def on_other_ig(hz, F=F):
                    return next((G for G in others if abs(G - F) > 0.01 * F and abs(hz - round(hz / G) * G) <= max(0.3, 5e-4 * hz)
                                 and round(hz / G) >= 1 and not read_low(G, F) and not read_high_ig(G, F)), None)
                there = [k * F for k, v in zip(ks, h) if v >= SEARCH_PRESENT]
                taken = [hz for hz in there if on_other_ig(hz)]
                gm = int(np.gcd.reduce([k for k, v in zip(ks, h) if v >= SEARCH_PRESENT] or [0]))
                first = _peak_near(f, E, F, max(res / 2, 0.003 * F))
                fixed_ = not rotor
                loud = F < BAND[0] or (bool(h) and first >= 0.5 * float(np.median(h))
                                       and (not fixed_ or len(h) < 2 or first >= SEARCH_FIRST * max(h[1:])))
                carried = long and not (zsum >= SEARCH_Z and loud and (fz is None or fz >= SEARCH_TONE_Z))
                # a rotor's comb heard from its multiples (a camera's microphone cut under 20-40 Hz; the CH-47's under
                # the band) is asked nothing of its fundamental here, as the long comb asks nothing of it: its tone
                # followed in step with the comb is what names it (INTEGRATED_ROTOR_FIRST)
                # -- but not a rotor whose blade-pass lies within MATCH of a propeller entry's shaft speed (an H-60's 17.2 Hz
                # by the T56's and the C-130J's 17.0): such a comb's members fall among those cabins' own lines, and its
                # fundamental is what tells the rotor from them (s3 named C-130J DVIDS 826391 an H-60 in 5 of 1,410
                # readings of the 2026-11-25 set with the fundamental's z -2.1 to 1.6)
                near_shaft = any(abs(bpf / (b["blades"] * b["rpm"] / 60 / b["blades"]) - 1) <= MATCH for b in PROPELLERS
                                 if b.get("kind") not in ("rotor", "proprotor"))
                free_first = rotor and not INTEGRATED_ROTOR_FIRST and not near_shaft
                why = []
                if not (zsum >= INTEGRATED_COMB_Z or long):
                    why.append(f"comb z {zsum:.1f}")
                if most < SEARCH_MOST:
                    why.append("too few members")
                if not (loud or long or free_first):
                    why.append("not loudest at its blade-pass")
                if fz is not None and fz < SEARCH_TONE_Z and not long and not free_first:
                    why.append("fundamental")
                if abs(F - bpf) > _match(a) * bpf:
                    why.append("out of range")
                if F < BAND[0] and not long and most < SEARCH_MOST_UNDER:
                    why.append("few members under the band")
                if not why:
                    if denser(F, a["blades"] if rotor else None) is not None:
                        why.append("denser")
                    if there and len(taken) >= 0.5 * len(there):
                        why.append("on another comb")
                    if F >= BAND[0] and on_other_ig(F) is not None:
                        why.append("fundamental on another comb")
                    if other_comb(F, ks, h, a["blades"] if rotor else None) is not None:
                        why.append("coarser comb")
                    if gm >= 2 and not (gm == 2 and F < BAND[0]):
                        why.append("on multiples")
                    if carried and shaft_of(F) is not None:
                        why.append("a propeller's shaft orders")
                    if fixed_ and _slower_comb(f, E, F, a["blades"], given) is not None:
                        why.append("slower comb")
                rd_ = None
                if not why:
                    # the tones, integrated: a fixed-wing propeller's tone read at R F' for F' within the tone's window
                    # of the comb's F (COMPANION_TOL), a rotor's in step with its windows' own fundamentals about F
                    if rotor:
                        pl = [F]
                    else:
                        # (the places reach no farther than the windows' test does: the tone's window less the bins
                        # a cell reads beside its place)
                        c0 = a["companion"]["ratio"] * F
                        reach = max(0.0, max(res, COMPANION_TOL * c0) - (INTEGRATED_HALF + 1) * res) / c0
                        d_ = np.arange(-reach, reach + 1e-12, res / (2.0 * c0)) if reach > 0 else np.zeros(1)
                        pl = list(F * (1 + d_))
                    ig = integrated(W_cache[0], a, places=pl)
                    found = integrated_places(ig, short=n < SEARCH_SHORT)
                    if free_first and not ((loud or long) and (fz is None or fz >= SEARCH_TONE_Z or long)):
                        # a comb asked nothing of its fundamental is named by its own naming tone only, never by the
                        # geared tones alone: an H-60's geared tones read at 17.2 Hz are a C-130J cabin's own lines
                        # read at its propellers' 17.0 Hz (the H-60 entry's note), and so named, with the fundamental
                        # z -1.6 to 1.6, C-130J DVIDS 826391 an H-60 in 5 of 1,410 readings of the 2026-11-25 set
                        # (round 5, s3); every H-60 that s3 gained by its tail rotor's tone keeps its name
                        found = [q_ for q_ in found if q_[1]["by"] == "tone"]
                    if not found:
                        zt_ = np.fmax(np.nan_to_num(ig["tone"]["plain"], nan=-99.0), np.nan_to_num(ig["tone"]["lr"], nan=-99.0))
                        why.append(f"tones under their thresholds (tone z {float(np.max(zt_)):.1f})")
                    else:
                        Fi, rd_ = found[0]
                        F = Fi if rotor else F
                        c = a["companion"]["ratio"] * F
                        if rotor and rd_["by"] == "tone" and rd_.get("tone_sum") is not None and INTEGRATED_STEADY_BESIDE:
                            # a tone followed in step is no steady line beside its place: the windows' fixed bins within
                            # the follower's reach (INTEGRATED_WANDER, and a bin) must not hold more than the followed
                            # tone does, away from the tone's own window (a C-130J cabin's line near 78.5 Hz, caught
                            # 0.9 Hz under an H-60's tail rotor's place by a comb on 17.23 Hz that the follower moved
                            # window by window: DVIDS 826391, round 5)
                            reach = c * INTEGRATED_WANDER + 2 * res
                            ctw = max(res, COMPANION_TOL * c)
                            fb = W_cache[0].f[:len(W_cache[0].sums["plain"])]
                            beside = (np.abs(fb - c) > ctw) & (np.abs(fb - c) <= reach)
                            if beside.any() and float(W_cache[0].sums["plain"][beside].max()) >= rd_["tone_sum"]:
                                why.append("a steady line beside the followed tone's place")
                        if not _in_flight(a, F):
                            why.append("not in flight")
                        # the guards the round's other agents put on every other naming path, asked here too (the
                        # lead's merge, round 5): a comb on the codec's own frame rate is the encoder's, not a machine's
                        # (agent `rotors`: a CH-47 cabin named a CH-53E on 46.875 Hz), and a tone over its entry's
                        # `ceiling` is the propeller's shaft order, not the engine's (agent `props`: the T-6)
                        # (asked of the candidate's own place and of the followed one, with the candidate's fitted
                        # uncertainty: an MQ-9 decoy's comb found at 46.875 Hz and followed to 46.853 had been named, r9b)
                        if _on_codec_frames(F, sd_of.get(F0), framed_rates) or _on_codec_frames(F0, sd_of.get(F0), framed_rates):
                            why.append("a comb on the codec's frame rate")
                        # a naming tone under the record's own low cut counts only where the windows' own test hears it
                        # (TONE_UNDER_CUT): the chain kept nothing there that does not stand out by itself, and a sum of
                        # sub-threshold windows reads the chain's leavings. Integration round r9b: through the harness's
                        # phone (cut read 72 and 85 Hz) an H-60's and a C-295's cabins were named CH-53E by its main
                        # rotor's 21-Hz blade-pass integrated (the windows' tone z 0.1 and 0.7)
                        if (TONE_UNDER_CUT and rd_["by"] == "tone" and a["companion"]["ratio"] * F < cut
                                and not stands(a["companion"]["ratio"], F, a["blades"])[0]):
                            why.append("the naming tone under the record's own low cut, not standing in the windows")
                        if _tone_over(a, F, _tone_place(f, E, c, max(res, COMPANION_TOL * c))):
                            why.append("a tone over the entry's ceiling")
                        if on_other_ig(c, F) is not None:
                            why.append("tone on another comb")
                        if fixed_ and _apart(x, F, c, fs) is not None:
                            why.append("apart")
                        if fixed_ and next((G for G, zG in combs_found if abs(G - F) > 0.01 * F and 2 <= round(c / G) <= SEARCH_OWN_K
                                            and abs(c - round(c / G) * G) <= max(res, 5e-4 * c)), None) is not None:
                            why.append("tone on another searched comb")
                        if fixed_:
                            # a stronger line just beside the tone's window, leaning in, is not the tone (`_peak_in`):
                            # the windows' summed power highest outside the window, within 2 Hz of it
                            ct = max(res, COMPANION_TOL * c)
                            fb = W_cache[0].f[:len(W_cache[0].colsum)]
                            inside = np.abs(fb - c) <= ct
                            beside = (np.abs(fb - c) > ct) & (np.abs(fb - c) <= ct + 2.0)
                            if inside.any() and beside.any() and W_cache[0].colsum[beside].max() > W_cache[0].colsum[inside].max():
                                why.append("a stronger line beside the tone's window")
                        side = [hz for sb in fams.get("sidebands", []) for hz in sb.get("hz", ())]
                        if fixed_ and any(abs(k * F - hz) <= max(0.3, 5e-4 * hz) for hz in side for k in (1, 2)):
                            why.append("a sideband")
                        lines_tones = [m_["companion"]["found_hz"] for m_ in fams.get("single", []) if (m_.get("companion") or {}).get("found_hz")]
                        lines_tones += [m_["companion"]["found_hz"] for s_ in fams.get("series", [])
                                        for m_ in (s_.get("propeller") or {}).get("matches_in_flight", [])
                                        if m_.get("identified") and (m_.get("companion") or {}).get("found_hz")]
                        if any(abs(c - t_) <= max(res, COMPANION_TOL * c) for t_ in lines_tones):
                            why.append("a tone the lines gave to another airframe")
                        if contended(a, F) is not None:
                            why.append("contended")
                        else:
                            # ... or by the contender's own tone read the same way, integrated, on this comb
                            for b in _contenders(a, F):
                                rb = integrated(W_cache[0], b, places=[F])
                                zt_b = np.fmax(np.nan_to_num(rb["tone"]["plain"], nan=-99.0), np.nan_to_num(rb["tone"]["lr"], nan=-99.0))
                                if zt_b.max() >= INTEGRATED_TONE_Z:
                                    why.append(f"contended by {b['name'].split(' with ')[0].split(' helicopter')[0]}, integrated")
                                    break
                tried_ig.append(dict(f0_hz=round(F, 3), comb_from=how, comb_z=round(float(zsum), 1), **(rd_ or {}), refused=why))
                if not why:
                    pick = dict(pick or dict(airframe=a["name"], z=None, tone_z=None, first_z=None, windows=n),
                                f0_hz=round(F, 3), tone_hz=round(a["companion"]["ratio"] * F, 2), identified=True,
                                evidence="integrated", comb_from=how, integrated=dict(rd_, comb_z=round(float(zsum), 1)),
                                candidates=len(tried))
                    break
            if pick is not None and not pick["identified"] and tried_ig:
                pick["integrated_tried"] = tried_ig
        if pick is not None:
            out.append(pick)
    # a searched tone on a member of another comb the search itself found is that comb's (round 3, the lead; SEARCH_OWN_K)
    rotors = {a["name"] for a in PROPELLERS if a.get("kind") in ("rotor", "proprotor")}
    for q in out:
        if (q["identified"] and not q.get("evidence") and q.get("tone_hz") and q.get("z") is not None
                and q["airframe"] not in rotors):
            c = q.get("tone_at_hz") or q["tone_hz"]         # the peak the windows hold, not the place it was looked for
            G = next((G for G, zG in combs_found
                      if abs(G - q["f0_hz"]) > 0.01 * q["f0_hz"] and zG >= q["z"] and 2 <= round(c / G) <= SEARCH_OWN_K
                      and abs(c - round(c / G) * G) <= max(res, 5e-4 * c)), None)
            if G is not None:
                q["tone_on_candidate"] = round(G, 3)
                q["identified"] = False
    # one tone is one airframe's: a comb of two members named by a tone that also names another entry of the search's
    # is withdrawn (a C-130J's 550-Hz tone is 8.129 x 67.7 Hz too, where a T56's blade-pass is looked for; the lines'
    # own namings are seen to in `_few_members`)
    for q in out:
        fm = q.get("few_members")
        if q["identified"] and fm and fm["found"] and not q.get("evidence"):
            other = next((o for o in out if o is not q and o["identified"] and o.get("tone_hz")
                          and abs(o["tone_hz"] - q["tone_hz"]) <= max(res, COMPANION_TOL * q["tone_hz"])), None)
            if other is not None:
                fm["tone_shared"] = other["airframe"].split(" with ")[0]
    for q in out:
        if (q.get("few_members") or {}).get("tone_shared"):
            q["identified"] = False
    # one aircraft, one setting at a time (round 5, agent `phone`, the lead's rule): a setting named with its fundamental
    # not asked (read over the record's own cut: `under_cut`) yields to another setting of the same aircraft named in the
    # same record with its fundamental asked (by the lines, or by the search off the cut), or with more of its first
    # SEARCH_K members over the cut standing -- unless the two combs are heard at different times (`_settings_apart`: an
    # Osprey changes its proprotors' speed between airplane and helicopter flight, and DVIDS 967062 is a montage of both).
    # A 397-rpm Osprey's cabin through a phone, held-out 2026-11-22 DVIDS 673626: its own comb on 19.80 Hz (6 of 6 over
    # the cut, long comb p 4e-9, tone z 60) and a 16.61-Hz comb (5 of 6, long comb p 0.02, tone z 6.5) both named
    for q in out:
        if not (q["identified"] and q.get("under_cut")):
            continue
        kind = q["airframe"].split()[0]
        mine = _over_cut_standing(f, E, q["f0_hz"], cut)
        rivals = [(G, b) for b, Gs in named_at.items() if b != q["airframe"] and b.split()[0] == kind for G in Gs]
        rivals += [(o["f0_hz"], o["airframe"]) for o in out
                   if o is not q and o["identified"] and o["airframe"].split()[0] == kind and o["airframe"] != q["airframe"]
                   and (not o.get("under_cut") or _over_cut_standing(f, E, o["f0_hz"], cut) > mine)]
        for G, b in rivals:
            if not _settings_apart(x, q["f0_hz"], G, cut, fs):
                q["identified"], q["yields_to"] = False, b.split(" (")[0]
                break
    # the integrated reading names one aircraft, and none beside another (INTEGRATED_ONE): it is the weakest evidence of
    # the search, and where the record holds another of the table's aircraft named by any other reading (or a second one
    # integrated), a second aircraft at its evidence is more likely the first one's own lines -- a C-130J cabin named by
    # its lone line at 102.06 Hz was named an H-60 as well, on 17.33 Hz (DVIDS 826391 at -18 dB, the 2026-11-25 set,
    # on Cannon). An entry is one aircraft at one setting here: beside an Osprey named at 397 rpm by the windows'
    # tone, an Osprey at 333 rpm by the integrated reading adds nothing but doubt (DVIDS 673626, the 2026-11-22 set,
    # whose labels count another setting wrong). Cost, measured on the 2026-11-25 set's mixes: 9 of the path's 570 new
    # right readings, all in tracks that hold a T56 gunship of their own (PR117-PR119)
    if INTEGRATED_ONE:
        by_other = set(named) | {q["airframe"] for q in out if q["identified"] and q.get("evidence") != "integrated"}
        by_ig = {q["airframe"] for q in out if q["identified"] and q.get("evidence") == "integrated"}
        # ... and an Osprey's setting only where its comb stands higher than the comb at either other setting's
        # blade-pass (the search's own z there): DVIDS 673626, labelled 396 rpm and named at 397 by the windows'
        # tone at other levels, was named at 333 rpm by the integrated reading alone at -6 dB (the 2026-11-22 set,
        # Cannon)
        zrow = {q["airframe"]: (q.get("z") if q.get("z") is not None else -99.0) for q in out}
        kind_of = {e["name"]: e.get("kind") for e in PROPELLERS}
        for q in out:
            if q["identified"] and q.get("evidence") == "integrated":
                me = q["airframe"]
                rivals_ = [b for b in PROPELLERS if kind_of.get(me) == "proprotor" and b.get("kind") == "proprotor"
                           and b["name"] != me and b["companion"]["ratio"] == next(e for e in PROPELLERS if e["name"] == me)["companion"]["ratio"]]
                mine_z = (q.get("integrated") or {}).get("comb_z", -99.0)
                if (by_other - {me}) or (by_ig - {me}):
                    q["identified"] = False
                    q["integrated_withdrawn"] = "another aircraft named in the record"
                elif any(zrow.get(b["name"], -99.0) > mine_z for b in rivals_):
                    q["identified"] = False
                    q["integrated_withdrawn"] = "another setting's comb stands higher"
    return out


# ---- an airframe's geared tones read together ---------------------------------------------------------------------
# An airframe is a machine with many geared parts, and its cabin carries several tones at fixed ratios to the blade-pass:
# which of them are heard depends on where the camera is (a CH-47's 691-Hz tone is missing from 8 of 34 development spans
# on which four to seven of its other geared tones stand). An entry's `geared` lists them, grouped by what turns: a
# shaft's own line and its multiples are ONE source, because a hum with harmonics or a note of music matches a 1 : 2 : 3
# pattern as one thing. `tones_together` steps the fundamental over MATCH of the blade-pass and counts the sources with a
# tone standing at one common fundamental. Named where `need[0]` sources stand with the summed comb standing there too
# (SEARCH_Z), or `need[1]` whatever the comb: so many tones at fixed ratios with one free number are their own guard,
# and a rotor's comb fails the search's other tests on its own shaft orders (hdiag's class D) while its tones stand.
# Chance, measured where nothing is geared to the entry (round 2, agent `orders`: the 35 bare tracks and every
# development span of another airframe, each read at 32 placements of the entry's range moved by factors 0.60-1.67):
# CH-47, 6,560 placements: 5 sources with the comb 0, 7 sources 0 (4 with the comb 2, 6 alone 2); H-60, 7,008: 4 with the
# comb 0, 5 alone 0 (4 alone 16). At the entry's true place on the 205 (219) items that are not the airframe: none; the
# nearest are 3 sources with the comb (one span) and 4 without (three tracks, an MQ-9 heard from the ground, and a
# C-130J piece with music) for the CH-47; 2 with the comb and 3 without for the H-60. Read against round r1 on the same
# families: 205 development spans alone, CH-47 20 -> 26 of 34 and H-60 13 -> 15 of 19, no naming lost, none wrong on
# the 60 look-alike and decoy spans (the 11-22 set's unverified "uh60?" span is named an H-60 by all five sources);
# 3,675 cached planted mixes, CH-47 cabins 256 -> 350 of 700 and the H-60 cabin 140 -> 163 of 210, the wrong namings
# the same seven as r1's.
TOGETHER_STEP = 0.0003  # the fundamental is stepped by this share of the blade-pass (the tones' windows are wider)
TOGETHER_TOL = 0.0008   # each tone within this share of its order times the fundamental (or one bin of the windows): the
                        # orders' own scatter from clip to clip is 0.02-0.10 % (robust deviation), and the fundamental is
                        # free, so only the tones' places against each other count


def tones_together(f, E, a, match=MATCH):
    """An entry's geared tones (`geared`) looked for together on the mean excess spectrum (f, E): the fundamental stepped
    over `match` of the airframe's blade-pass, and at each step the sources counted that have a tone standing where its
    order puts it (the search's own two thresholds: the peak's mean excess SEARCH_PRESENT and SEARCH_TONE_Z out of the
    spectrum within 50 Hz). Returns {f0_hz (the fundamental with the most sources; the nearest the blade-pass among
    equals), standing (how many), of, tones [{ratio, hz}] (the tone found of each source standing)}; None for an entry
    with no `geared`."""
    src = a.get("geared")
    if not src:
        return None
    bpf = a["blades"] * a["rpm"] / 60
    res = f[1] - f[0]
    best = None
    for d in np.arange(-match, match + TOGETHER_STEP / 2, TOGETHER_STEP):
        F = bpf * (1 + d)
        if not _in_flight(a, F):                  # the fundamental is free only where the airframe flies (round 4)
            continue
        got = []
        for s_ in src["tones"]:
            for R in s_["ratios"]:
                c = R * F
                w = max(res, TOGETHER_TOL * c)
                if (c < f[-1] - 55 and _peak_in(f, E, c, w) >= SEARCH_PRESENT
                        and _z_local(f, E, c, w, peak=True) >= SEARCH_TONE_Z):
                    got.append(dict(ratio=R, hz=round(c, 2)))
                    break
        if best is None or (len(got), -abs(d)) > best[0]:
            best = ((len(got), -abs(d)), F, got)
    if best is None:
        return dict(f0_hz=round(float(bpf), 4), standing=0, of=len(src["tones"]), tones=[])
    return dict(f0_hz=round(float(best[1]), 4), standing=len(best[2]), of=len(src["tones"]), tones=best[2])


# ---- an airframe's geared tones summed ------------------------------------------------------------------------------
# `tones_together` counts the sources that stand, each by the search's own two thresholds, and what a source shows short
# of standing counts for nothing. Round 3 (2026-11-26, agent `rotor`): of the 103 plants at 24 dB that an ideal detector
# hears and the code of record 72e7113 does not name, 21 are one CH-47 cabin (DVIDS 951831), its comb found in 16 of them
# (z 7-42) with 0 to 4 of its 7 sources standing. Here each source is RANKED among the same reading at fundamentals 2-8 %
# off (what the record itself puts at such a place), and the ranks are combined by Fisher's method, as `_long_comb`
# combines a comb's members: so a source in a quiet stretch of the spectrum counts though it stands 3 or 4 spreads, and
# one among lines as high as itself counts little however high. Asked only at the fundamental of a comb already found (a
# series of the lines or a comb that passed the search's every test: one fundamental, not a scan), and of the entry's
# longer list (`more`). Measured before it was built, on the 3,675 cached planted mixes, the 205 development spans, and the
# 35 bare tracks (round3/agents/rotor: out/m1, m2, m4 and their tables):
# - The sources' heights added up, each capped at SEARCH_TONE_Z (a sum in place of the count): by chance the sum reaches 30,
#   five standing sources' worth, at 0.3 % of 6,560 placements off the airframe's range with the fundamental scanned, and
#   on 17 of 2,935 mixes and spans of other aircraft scanned over the entry's own range: a spread of the mean spectrum is no
#   measure of chance where the spectrum is rich in lines. At the comb's own fundamental 1 of the 21 reaches 30.
# - A tone read over the bins a wandering rotor spreads it through (the sum over +-0.15 % or +-0.3 % of its place, or the
#   highest bin of a wider window) ranks no better than the highest bin within TOGETHER_TOL: of the 21, 4 / 4 / 1 reach a
#   chance of 1e-4 with the peak within 0.08 / 0.15 / 0.3 %, and 4 / 2 with the sums. The noise summed grows as fast as the
#   tone's share; and the tones strong enough to matter keep a peak within 0.08 % though the rotor wanders 0.2-0.7 %.
# - The ranks of the table's seven sources: 4 of the 21 at a chance of 1e-4, 1 at 1e-5. With `more`, as built: 11 and 10
#   (6 at 1e-6). A CH-47's cabin holds more geared tones than seven, and they stand in each other's rings (124.11 x lies
#   within 8 % of 131.40 and 133.83 x; an unlisted tone at 128.8 x in DVIDS 951831 beside all three): hence SUMMED_OWN
#   for the listed ones.
# Chance of the function as built, where nothing is geared to the fundamental asked (out/null_s3): at 114,368 (CH-47) and
# 137,984 (H-60) fixed placements off the range on the bare tracks, every mix and span of another aircraft, and 660 pieces
# of 22 s cut from those spans, a chance of 1e-4 or less is read 2.9 and 1.4 times as often as its name says, of 1e-5 or
# less at 2 and 1 placements, of 1e-6 at none (lowest 3.6e-6); short records (under 20 windows) read no worse. Scanned
# over the entry's whole range (101 fundamentals an item, which the rule never does) the lowest on 4,400 such items is
# 2.5e-6: an MV-22 at 397 rpm holds lines at three of the H-60's five orders read at 7/8 of its blade-pass (17.35 Hz),
# and an H-60's cockpit (DVIDS 955590) at four of the CH-47's eleven read at 2/3 of its own (11.37 Hz); neither has a
# comb there. At the combs the rule does read on what is not the entry's airframe (38 on 6,586 mixes and spans, 20 on
# 1,306 pieces of 22 s) the lowest chance is 0.010; on 106 combs of other machines moved to the entry's place by playing
# their spans faster or slower (638 readings: out/shift_s3), 5.6e-5.
SUMMED_RING = (0.02, 0.08, 0.0006)   # a source's chance: the same reading at fundamentals this far off either side, in steps
                                     # of this (202 places; as SEARCH_BESIDE and FOLLOW_NULL)
SUMMED_OWN = 0.002      # ... a place within this share of another listed tone of the entry left out: the machine's own
SUMMED_P = 1e-5         # the sources' ranks, combined by Fisher's method, this unlikely together. On the cached mixes
                        # (against 72e7113): right namings 1,416 -> 1,449 of 3,675, none lost, no wrong one new (DVIDS
                        # 951831 at 24 / 18 / 12 dB 29 / 20 / 16 -> 39 / 24 / 18 of 70; H-60 878819 60 / 56 / 47 -> 63 /
                        # 57 / 48); at 1e-6, 951831 at 24 dB 35; at 1e-4, 40. On the 205 spans read alone one more CH-47
                        # (held-out 1000475 from 130 s) and nothing else. 1e-6 is the level no placement of the chance
                        # study reaches, scanned or not; 1e-5 rests on the comb besides (see above)


def tones_summed(f, E, a, F):
    """An entry's geared tones (`geared`: its `tones`, and `more` where it lists further ones) summed at one fundamental F,
    a comb's that the search found, on the mean excess spectrum (f, E). Each source's reading is the highest bin within
    TOGETHER_TOL of its order times F (the best of a shaft's line and its multiples); its rank p is the share of the
    places beside it -- the same reading with the fundamental moved SUMMED_RING either side, the entry's own other
    tones left out -- that read as high, never less than one place's share, so that one line, however strong, counts for
    one rank (as in `_long_comb`); the ranks are combined by Fisher's method (-2 sum ln p, chi-squared with twice as many
    degrees of freedom as sources). Returns {f0_hz, p (the combined chance), x2, sources (read), clear (those with no
    place beside them as high), tones [{ratio, hz, height, as_high, places} of each source's best: the places beside it
    that read as high, of those read], found}; None for an entry with no `geared`."""
    src = a.get("geared")
    if not src:
        return None
    from scipy.stats import chi2
    res = f[1] - f[0]
    lo, hi, step = SUMMED_RING
    offs = np.arange(lo, hi + step / 2, step)
    offs = np.r_[-offs[::-1], offs]
    sources = list(src["tones"]) + list(src.get("more", ()))
    every = [R for s_ in sources for R in s_["ratios"]]
    top = f[-1] - 55
    tones = []
    for s_ in sources:
        here, at, ring = -np.inf, None, np.full(len(offs), -np.inf)
        for R in s_["ratios"]:
            c = R * F
            if not f[0] + 5 < c < top:
                continue
            h = max(1, int(round(TOGETHER_TOL * c / res)))
            cs = c * (1 + offs)
            js = np.round((cs - f[0]) / res).astype(int)
            a0, a1 = max(0, js.min() - h), min(len(E), js.max() + h + 1)
            high = ndimage.maximum_filter1d(E[a0:a1], size=2 * h + 1, mode="nearest")
            v = np.where((cs < top) & (js >= a0) & (js < a1), high[np.clip(js - a0, 0, a1 - a0 - 1)], -np.inf)
            own = np.zeros(len(offs), bool)
            for R2 in every:
                if R2 != R:
                    own |= np.abs(np.log(R / R2) + np.log1p(offs)) <= SUMMED_OWN
            ring = np.maximum(ring, np.where(own, -np.inf, v))
            v0 = float(E[max(0, int(round((c - f[0]) / res)) - h):int(round((c - f[0]) / res)) + h + 1].max())
            if v0 > here:
                here, at = v0, dict(ratio=R, hz=round(float(c), 2))
        places = int(np.sum(ring > -np.inf))
        if at is None or not places:            # no tone of the source in the band: it says nothing
            continue
        tones.append(dict(at, height=round(here, 2), as_high=int(np.sum(ring >= here)), places=places))
    if not tones:
        return dict(f0_hz=round(float(F), 4), p=1.0, x2=0.0, sources=0, clear=0, tones=[], found=False)
    x2 = -2.0 * float(np.sum(np.log([(1 + t["as_high"]) / (1 + t["places"]) for t in tones])))
    p = float(chi2.sf(x2, 2 * len(tones)))
    return dict(f0_hz=round(float(F), 4), p=float(f"{p:.3g}"), x2=round(x2, 1), sources=len(tones),
                clear=sum(t["as_high"] == 0 for t in tones), tones=tones, found=bool(p <= SUMMED_P))


# ---- a comb and its tones integrated over every window (round 5, 2026-11-27, agent `match`) ---------------------------
# Every reading above sums the record first and thresholds after: the search's mean excess spectrum is a mean over the
# windows, so a tone heard in a tenth of them counts a tenth, and a rotor's tone that wanders 0.2-0.5 % is smeared over
# 3 to 14 bins of it. Cabin recordings are like that: an ideal detector told each recording's comb and tones (the
# PURSUE analysis, `analysis/tools/audio_ideal_detector.py`) finds the tone 10 dB over the recording's own floor in a
# median 12 % of the windows of a T56 C-130's spans, 20 % of a CH-47's, 42 % of an Osprey's, and the comb in 19-32 %
# (the 2026-11-25 set, 922 pairs). On the mixing test of that set (release encode), of the pairs the code of record
# names alone, the method's own tone test read at the tone's TRUE place (the span's own, as the ideal detector is told
# it) -- or its geared tones summed (`tones_summed`) -- is passed by half of them at -10.8 dB, where the ideal detector
# hears half at -20.8 dB; for a CH-47, whose rotor wanders, at -6.5 dB against -29.6 (the round's decomposition, agent
# `match`: round5/agents/match/NOTES.md).
# So here, for an entry not named otherwise, its tones are read window by window and summed before any threshold
# (`integrated`), at the search's own comb candidates (and the lines' series): the tone at R F read in every window
# (the higher of the two bins about its place, the highest within INTEGRATED_HALF bins, capped at INTEGRATED_CAP_TONE),
# each window's reading summed as it stands (`plain`) and as the per-window likelihood ratio of a tone of unknown
# strength, u - 1 - ln u for u > 1 (`lr`: a tone heard in a few windows counts where it stands); a fixed-wing
# propeller's tone at every place within the tone's window of the comb's fitted F (COMPANION_TOL, as the windows' test
# reads it); a rotor's or proprotor's in step with the comb window by window (each window's own fundamental within
# INTEGRATED_WANDER of the comb's, from its members to the 24th read between bins, capped at INTEGRATED_CAP_COMB), at
# R F_k. Each sum stands against the same reading at ratios INTEGRATED_RING off R, one bin apart, from the same record
# -- the comb's own shaft orders left out, and the ring's places that hold a steady line of their own
# (INTEGRATED_LINES robust spreads over its median) left out of the null as the ideal detector leaves them out of
# its own -- as a robust z; on a record under SEARCH_SHORT windows the tone must also stand over every place of its
# ring, lines and all (as `_tone_rivals`). An entry with geared tones (CH-47, H-60) sums them too, each source its
# best ratio and at most INTEGRATED_SOURCE_CAP, over the root of their number. The comb is held to every test of
# `comb_ok` (its members standing, loudest at the blade-pass, the fundamental's own test, denser, on another comb,
# coarser, multiples, a propeller's shaft orders, few under the band, the range, a slower comb), the capped sum's z at
# INTEGRATED_COMB_Z where the windows' tone is held to SEARCH_Z; and the tone to every guard after it (in flight, on
# another comb or another searched comb, apart, a sideband, a tone the lines gave to another airframe, contended --
# by the contender's tone in the windows or integrated).
INTEGRATED = True
INTEGRATED_SCAN = False      # the range in flight scanned for places as well (the ceiling study's reading; not adopted:
                             # on 782 replayed readings of the 2026-11-25 set it changed one, the search's own candidates
                             # already sit where the integrated tones pass)
INTEGRATED_SCAN_TRY = 3      # ... its best places tried
INTEGRATED_ROTOR_FIRST = False   # True: a rotor's comb held to the fundamental's two tests here too. False (adopted): not,
                             # but for a rotor beating within MATCH of a propeller's shaft speed (the H-60). With the tests
                             # kept the path named 177 new readings of the 2026-11-25 mixes; without them 623, none wrong
INTEGRATED_READ_HIGH = True  # a series of the lines on m F holding F's harmonics is F's comb (see `read_high`)
INTEGRATED_STEADY_BESIDE = True  # a followed tone outdone by a fixed line within the follower's reach is that line's
INTEGRATED_ONE = True        # the integrated reading names one aircraft, and none beside another (end of `airframe_search`)
INTEGRATED_TOP = 3000.0      # Hz: the highest tone place read (the UH-1Y's partner, 139.5 x 19.91 = 2,777 Hz)
INTEGRATED_CAP_COMB = 10.0   # a comb member's window power over the noise counts at most this (10 dB), as SEARCH_CAP
INTEGRATED_CAP_TONE = 20.0   # a tone's window power over the noise counts at most this (13 dB): one loud instant of
                             # a track's is one window's worth
INTEGRATED_CAP_LR = 12.0     # ... and its likelihood ratio at most this
INTEGRATED_HALF = 1          # bins: the tone read at the highest within this either side of its place
INTEGRATED_WANDER = 0.004    # a rotor's fundamental in each window within this share of the scan's (a CH-47's
                             # blade-pass wanders 0.1-0.5 % through a span)
INTEGRATED_COMB_K = 24       # a rotor's comb read to this member (and to INTEGRATED_COMB_TOP) to place each window's F
INTEGRATED_COMB_TOP = 420.0  # Hz
INTEGRATED_RING = (0.02, 0.08)   # the ring: ratios this far off either side of R (as SEARCH_BESIDE, SUMMED_RING)
INTEGRATED_LINES = 6.0       # a ring place this many robust spreads over the ring's median holds a line: left out
INTEGRATED_COMB_Z = 6.0      # the comb at the place: the capped sum's z against 2,500 fundamentals (SEARCH_Z), or the
                             # long comb standing. Lower is no safe door: a blind detector of the same statistics over
                             # the 2026-11-25 mixes names 4 other-aircraft readings of 13,104 with the comb at 6 and 35
                             # at 4 (an NP2000 C-130H as a C-2A, MQ-9s, a C-27J, a P-8: `match`'s blind_eval)
INTEGRATED_TONE_Z = 8.0      # the naming tone's z (plain or lr; for an entry with a partner tone, the UH-1Y's and the UH-1N's, the weaker of the two). Set on the
                             # blind detector's null tails: AeroSonicDB's 1,479 training clips reach 7.9 (plain) with the
                             # comb at z 4; the other aircraft of the 2026-11-25 mixes name 4 readings at 8 (one clip)
INTEGRATED_GEARED_Z = 12.0   # an entry's geared tones summed (plain or lr), each source at most ...
INTEGRATED_SOURCE_CAP = 6.0  # ... this z: a CH-47's seven sources reach 15.9 at most, an H-60's five 13.4


def _excess_windows(x, fs=FS, top=INTEGRATED_TOP + 2 * MEDIAN_HZ):
    """(frequencies, every non-silent window's excess over its running median (linear) [windows, bins], windows):
    `_mean_excess`'s windows before they are averaged, kept to `top`."""
    starts, w = windows(len(x), fs)
    rows, f = [], None
    for s0 in starts:
        seg = np.asarray(x[s0:s0 + w], float)
        if not len(seg) or np.max(np.abs(seg)) < 10 ** (SILENT_DBFS / 20):
            continue
        f, L, ex = excess(seg, fs, BAND[1])
        keep = f <= top
        rows.append(10 ** (ex[keep] / 10))
        f = f[keep]
    return (f, np.stack(rows), len(rows)) if rows else (None, None, 0)


def _ring_z(here, ring):
    """The robust z of each `here` [places] against its row of `ring` [places, ring] (nan: left out), the ring's
    places that hold a line (INTEGRATED_LINES over its median) left out."""
    r = np.array(ring, float)
    with np.errstate(all="ignore"):
        med = np.nanmedian(r, axis=1)
        mad = 1.4826 * np.nanmedian(np.abs(r - med[:, None]), axis=1)
        r = np.where(r > (med + INTEGRATED_LINES * np.maximum(mad, 1e-9))[:, None], np.nan, r)
        med = np.nanmedian(r, axis=1)
        mad = 1.4826 * np.nanmedian(np.abs(r - med[:, None]), axis=1)
    return (np.asarray(here, float) - med) / np.maximum(mad, 1e-9)


class _Windows:
    """One record's windows read for `integrated`: the excess brought to a noise mean of 1 (x ln 2), a tone's cell (the
    higher of two neighbouring bins, the highest within INTEGRATED_HALF), capped, as it stands and as a likelihood
    ratio, and their sums over the windows."""

    def __init__(self, f, Ew):
        self.f, self.res = f, float(f[1] - f[0])
        U = np.asarray(Ew, float) * np.log(2.0)
        self.n, self.nb = U.shape
        M2 = np.maximum(U[:, :-1], U[:, 1:])
        MT = np.minimum(M2, INTEGRATED_CAP_TONE)
        if INTEGRATED_HALF:
            MT = ndimage.maximum_filter1d(MT, size=2 * INTEGRATED_HALF + 1, axis=1, mode="nearest")
        u = np.maximum(MT, 1.0)
        self.tone = {"plain": MT, "lr": np.minimum(u - 1.0 - np.log(u), INTEGRATED_CAP_LR)}
        self.sums = {k: v.sum(axis=0) for k, v in self.tone.items()}
        self.colsum = U.sum(axis=0)                # each bin's power summed over the windows, as it stands
        self.UC = np.minimum(U, INTEGRATED_CAP_COMB)

    def b(self, hz):
        return np.clip(np.floor(np.asarray(hz) / self.res).astype(int), 0, self.nb - 2)


def _integrated_sources(a):
    """[(name, [ratios])]: the naming tone, the partner a name needs with it, and the geared sources (`geared` tones)."""
    out = [("tone", [a["companion"]["ratio"]])]
    pt = a["companion"].get("partner")
    if pt:
        out.append(("partner", [pt["ratio"]]))
    for i, s_ in enumerate((a.get("geared") or {}).get("tones", ())):
        out.append((f"geared{i}", list(s_["ratios"])))
    return out


def integrated(W, a, comb_z=None, places=None):
    """An entry's tones integrated over every window of the record (`_Windows` W): {places [F], tone {plain, lr} [z a
    place], geared {plain, lr} or None, unrivalled [a place], comb [z a place] or None, Fk}. At `places` (the blade-pass
    places to read: for a rotor each is where its windows' own fundamentals are looked for), or else the entry's range
    in flight scanned (the blind reading, `match`'s ceiling study). `comb_z(F)`, where given: the comb's z at each place.
    For the UH-1Y each tone reading is the weaker of its two tones; `unrivalled`: the naming tone's plain sum higher
    than every place of its ring, lines and all (asked on a record under SEARCH_SHORT windows, as `_tone_rivals`)."""
    rot = a.get("kind") in ("rotor", "proprotor")
    res = W.res
    src = _integrated_sources(a)
    rmax = max(r for _, rs in src for r in rs)
    if places is None:
        lo, hi = a["measured_flight_hz"]
        mu = FLIGHT_MARGIN_ROTOR if rot else FLIGHT_MARGIN
        lo, hi = lo * (1 - mu), hi * (1 + mu)
        step = INTEGRATED_WANDER / 2 if rot else res / (2.0 * rmax * (lo + hi) / 2)
        Fs = np.exp(np.arange(np.log(lo), np.log(hi) + step / 2, step))
        if not len(Fs):
            Fs = np.array([(lo + hi) / 2])
    else:
        Fs = np.asarray(places, float)
    nF, rows = len(Fs), np.arange(W.n)
    top = min(W.f[-1], INTEGRATED_TOP) - 30.0
    Fk = None
    if rot:
        ms = np.array([m for m in range(1, INTEGRATED_COMB_K + 1) if BAND[0] <= m * Fs.mean() <= INTEGRATED_COMB_TOP])
        g = res / (2.0 * ms.max())
        G = np.arange(Fs[0] * (1 - INTEGRATED_WANDER) - g, Fs[-1] * (1 + INTEGRATED_WANDER) + 2 * g, g)
        cG = np.zeros((W.n, len(G)))
        for m in ms:                               # each member read between bins
            pos = m * G / res
            i0 = np.clip(np.floor(pos).astype(int), 0, W.nb - 2)
            t = np.clip(pos - i0, 0.0, 1.0)
            cG += W.UC[:, i0] * (1 - t) + W.UC[:, i0 + 1] * t
        li = np.searchsorted(G, Fs * (1 - INTEGRATED_WANDER))
        hi_ = np.maximum(np.searchsorted(G, Fs * (1 + INTEGRATED_WANDER), side="right"), li + 1)
        Fk = np.stack([G[li[i] + np.argmax(cG[:, li[i]:hi_[i]], axis=1)] for i in range(nF)])

    def tone_z(R):
        lo_, hi_r = INTEGRATED_RING
        o = np.arange(lo_, hi_r + 1e-12, res / (R * Fs.mean()))
        d = np.r_[-o[::-1], o]
        shaft = Fs / a["blades"]
        out = {}
        for kind, mat in W.tone.items():
            if not rot:
                c = R * Fs
                cs = c[:, None] * (1 + d[None, :])
                own = np.abs(cs - np.round(cs / shaft[:, None]) * shaft[:, None]) <= max(0.3, res)
                here = np.where(c < top, W.sums[kind][W.b(c)], np.nan)
                ring = np.where((cs < top) & ~own, W.sums[kind][W.b(cs)], np.nan)
            else:
                here = np.full(nF, np.nan)
                ring = np.full((nF, len(d)), np.nan)
                for i in range(nF):
                    c = R * Fk[i]
                    if c.max() >= top:
                        continue
                    here[i] = mat[rows, W.b(c)].sum()
                    cs = c[None, :] * (1 + d[:, None])
                    c0 = R * Fs[i] * (1 + d)
                    own = np.abs(c0 - np.round(c0 / shaft[i]) * shaft[i]) <= max(0.3, res)
                    ok = (cs.max(axis=1) < top) & ~own
                    ring[i] = np.where(ok, mat[rows[None, :], W.b(cs)].sum(axis=1), np.nan)
            out[kind] = _ring_z(here, ring)
            if kind == "plain":
                out["sum"] = np.asarray(here, float)
                with np.errstate(all="ignore"):
                    out["unrivalled"] = np.asarray(here) > np.nanmax(np.where(np.isnan(ring), -np.inf, ring), axis=1)
        return out

    zs = {}
    unriv = tone_sum = None
    for name, rs in src:
        per = [tone_z(R) for R in rs]
        with np.errstate(all="ignore"):
            zs[name] = {k: np.nanmax(np.stack([q[k] for q in per]), axis=0) for k in ("plain", "lr")}
        if name == "tone":
            unriv = per[0]["unrivalled"]
            tone_sum = per[0]["sum"]
        elif name == "partner":
            unriv = unriv & per[0]["unrivalled"]
    need = dict(zs["tone"])
    if "partner" in zs:                             # the name needs both tones: the weaker of the two
        need = {k: np.fmin(zs["tone"][k], zs["partner"][k]) for k in need}
    geared = None
    gs = [v for k, v in zs.items() if k.startswith("geared")]
    if gs:
        with np.errstate(all="ignore"):
            geared = {}
            for k in ("plain", "lr"):
                # each source counts at most INTEGRATED_SOURCE_CAP: one strong line is one source's worth, as one line
                # counts for one rank in `tones_summed` (three strong tones of a CH-47's seven alone do not name it)
                P = np.minimum(np.stack([q[k] for q in gs]), INTEGRATED_SOURCE_CAP)
                geared[k] = np.nansum(P, axis=0) / np.sqrt(np.maximum(np.sum(np.isfinite(P), axis=0), 1))
    # a followed rotor's place is the mean of its windows' own fundamentals: what the guards, the range in flight and
    # the comb's z are asked at (the scan's own F only says where each window's was looked for: a comb on 11.38 Hz,
    # outside a CH-47's range, is followed from a scan place of 11.31)
    at = Fs if Fk is None else Fk.mean(axis=1)
    return dict(places=at, scan=Fs, tone=need, geared=geared, unrivalled=unriv, tone_sum=tone_sum,
                comb=None if comb_z is None else np.array([comb_z(float(F)) for F in at]), Fk=Fk, rotor=rot)


def integrated_places(r, short=False):
    """The places of an `integrated` reading whose tones pass their thresholds (and the comb's, where it was read),
    best first: [(F, {comb, tone, geared, by, Fk_sd, scan})]. `short`: a record under SEARCH_SHORT windows, where the
    naming tone must also stand unrivalled in its ring (a ten-second record throws peaks of its own)."""
    zc = np.full(len(r["places"]), 99.0) if r["comb"] is None else np.nan_to_num(r["comb"], nan=-99.0)
    zt = np.fmax(np.nan_to_num(r["tone"]["plain"], nan=-99.0), np.nan_to_num(r["tone"]["lr"], nan=-99.0))
    zg = (np.fmax(np.nan_to_num(r["geared"]["plain"], nan=-99.0), np.nan_to_num(r["geared"]["lr"], nan=-99.0))
          if r["geared"] else np.full(len(zc), -99.0))
    zt = np.where(r["unrivalled"], zt, -99.0) if short else zt
    ok = (zc >= INTEGRATED_COMB_Z) & ((zt >= INTEGRATED_TONE_Z) | (zg >= INTEGRATED_GEARED_Z))
    order = sorted(np.flatnonzero(ok), key=lambda i: -(max(zt[i] - INTEGRATED_TONE_Z, zg[i] - INTEGRATED_GEARED_Z)))
    return [(float(r["places"][i]), dict(comb=round(float(zc[i]), 1), tone=round(float(zt[i]), 1),
                                         geared=None if zg[i] < -98 else round(float(zg[i]), 1),
                                         comb_read=r["comb"] is not None,
                                         by="tone" if zt[i] >= INTEGRATED_TONE_Z else "geared",
                                         Fk_sd=None if r["Fk"] is None else round(float(np.std(r["Fk"][i]) / r["places"][i]), 5),
                                         scan=round(float(r["scan"][i]), 4),
                                         tone_sum=None if r.get("tone_sum") is None else float(r["tone_sum"][i])))
            for i in order]


FOLLOW_TRY = 3         # combs tried for a tone in step, an airframe (a series, a lone line, the search's own)


def _step_candidates(fams, a, tried=()):
    """The combs a tone in step is looked for on, for airframe `a`: [(blade-pass Hz, 'series' | 'line' | 'search')]. A
    harmonic series within MATCH of the blade-pass with its fundamental heard (or under the band), steady or not -- a
    rotor that wanders is refused as a propeller by the lines' rules, and is what the following is for -- and on no
    denser comb; a lone line within SINGLE_MATCH on no finer comb; the search's own combs that pass every test but
    the tone's. None that is a member of a slower comb (`lines_on_slower_comb`). The lines' first: their fundamental
    is read from lines, the search's from a sum."""
    bpf = a["blades"] * a["rpm"] / 60
    got = []
    for s_ in fams.get("series", []):
        F = s_["f0_hz"]
        if (abs(F / bpf - 1) <= _match(a) and not s_.get("denser") and not s_.get("odd_only")
                and (F < BAND[0] or any(m["k"] == 1 for m in s_["members"]))
                and not any(m.get("on_slower_comb") for m in (s_.get("propeller") or {}).get("matches_in_flight", [])
                            if m["airframe"] == a["name"])):
            got.append((F, "series"))
    for e in fams.get("near", []):
        if (e["airframe"] == a["name"] and abs(e["off"]) <= SINGLE_MATCH and not e.get("on_finer_comb")
                and not e.get("on_slower_comb")):
            got.append((e["hz"], "line"))
    got += [(q["f0_hz"], "search") for q in tried if q.get("comb_ok")]
    out = []
    for F, how in got:
        if all(abs(F / G - 1) > 0.002 for G, _ in out):
            out.append((F, how))
    return out


# ---- an airframe's second tone followed in step with its blade-pass ------------------------------------------------
# Order tracking without a tachometer (round 2, WP-B). A second tone geared to the rotor (a CH-47's 61.44x, an MV-22's
# 55.49x, an H-60's tail rotor) keeps step with the blade-pass, and a rotor wanders: a CH-47's by 0.1-0.5 % over tens of
# seconds, which spreads its 691-Hz tone over 0.7-3.5 Hz -- 3 to 14 of a 4-s window's bins -- and the windows' tests lose
# it. Here the comb's own phase is followed through the record from its members (`follow_comb`), the sound is put on an
# axis of blade-pass cycles (`_in_angle`), and the tone is read at its order in blocks of FOLLOW_BLOCK_S, against the
# same reading at orders 2-8 % off (`tone_in_step`). Measured on every development span read alone (2026-11-25; the
# training cabins, both spent held-out sets, the open set): on 19 CH-47 spans with the tone standing followed, the heard
# ratio is 61.4414 (16-84 % from 0.5 parts in 10^4 under to 1.8 over; the plain spectrum's peak lies 61.29-61.51 on the
# same spans), and on 20 the tone stands 3.3 dB higher followed than plain at the median (16-84 % +1.0 to +6.0), the
# plain tone taken wherever the comb's fundamental went. H-60 (14 spans) +1.1 dB, MV-22 at 333 rpm (9) +1.7 dB.
# What it is not: a phase lock at the microphone. The tone's phase against the ratio times the comb's phase moves 1
# radian (rms) in 0.5-2 s on every span measured (a hand-held camera in a cabin, and the follower's own noise), so the
# tone followed is a line about a tenth of a hertz wide, not a spike: in blocks of 4 / 16 / 32 s a CH-47's stands 20.9 /
# 23.1 / 25.3 dB (median of 17 spans), 2.2 dB a fourfold or twofold step where a held phase would give 6 and 3.
# What it cannot do: a comb that does not wander proves no lock (every steady line of the track keeps step with a steady
# comb), so the test claims a tone only where a line that did NOT keep step would have lost FOLLOW_LOSS_DB in the same
# resampling AND the tone stands higher followed than plain. The four-engine C-130s' heard blade-pass is the sum of four
# propellers, and its phase is not that of the engine whose tone is heard: followed, their tones stand no higher (T56
# -0.1 dB on 13 spans, C-130J -0.1 dB on 12, at the median), and the C-130J's comb holds too still for the test to have
# power on 10 of its 12. They keep the windows' tests.
FOLLOW_TOP = 420.0     # Hz: the comb's members are followed up to here (a CH-47's x2 to x16 lie under 180 Hz; over 420 Hz a
FOLLOW_K = 16          # member's band, +-3.2 Hz, no longer holds a wander of 0.6 %) and to this harmonic
FOLLOW_FD = 8.0        # Hz: the rate each member's own band is kept at
FOLLOW_TAUS = (0.5, 1.0, 2.0)  # s: the running mean of each pass (Hann): the last sets the band a wander is followed in,
                       # 0.75 Hz. On four CH-47 cabins (DVIDS 152565, 971765, 909460, 951831; the prototype follower) 2 s
                       # left the tone as high as 1 s or 4 s, or higher, in 16-s blocks (26.1 / 23.6 / 23.7 / 26.7 dB
                       # against 23.6 / 21.0 / 23.2 / 26.9 and 25.8 / 20.3 / 23.8 / 26.2)
FOLLOW_GATE_S = 4.0    # s: a member counts where its strength averaged over this stands FOLLOW_SNR over its band's noise
FOLLOW_SNR = 4.0       # (power ratio in the pass's band): through its fades its phase is noise, and the others carry it
FOLLOW_CAP = 100.0     # a member's signal-to-noise weighs at most this (20 dB), so a track's strong line on one member's
                       # place cannot lead the comb alone
FOLLOW_REL = 0.006     # the comb's mean fundamental is looked for within this share of the starting one (the targeted
                       # search misreads it by up to 0.5 %: CH-47 909460 planted in the tracks, 11.188 for 11.243 Hz)
FOLLOW_SHARE = 0.5     # the comb must be followed (a member standing) through this share of the record
FOLLOW_NOISE = 1.0     # rad: ... with the followed phase's own noise, carried to the tone's order (the order ratio times
                       # the phase's: 61.44 against members at x2-x16 on a CH-47), at most this at the median
FOLLOW_BLOCK_S = 16.0  # s: the tone is read in blocks this long (Hann, half overlapping), their spectra averaged: a hand-
                       # held camera moves through the cabin's sound field, and a 691-Hz tone's phase with it, so longer
                       # blocks gain less than their length (CH-47, median of 17 spans: +2.2 dB from 16 to 32 s, +0.2 more
                       # to 64 s), and a record of 30-120 s holds few of them
FOLLOW_MIN_S = 12.0    # s: a shorter record is not read; one under 32 s is read in three blocks of half its length (11 of
                       # the 34 development CH-47 spans run 12-24 s)
FOLLOW_TOL = 5e-4      # the tone sits within this share of its order, or one block's resolution where that is coarser (an
                       # H-60's 79.5-Hz tail rotor: 1 / (16 s x 79.5 Hz) = 8e-4). The followed ratio held within 2.9e-4
                       # of 61.44 on all 19 CH-47 spans with the tone standing, within 3.9e-4 of 55.49 on 8 MV-22 spans
                       # at 333 rpm, within 3.7e-4 of 8.129 on 13 T56 spans, and 0.4-2.6e-4 over 5.390 on 12 C-130J
                       # spans (COMPANION_TOL, for the windows, is 15e-4). With the prototype and a 0.3 % window a
                       # UH-1Y's own geared line at 61.27 x a seventh of its 78.8-Hz line read as a CH-47's tone in step
                       # (four cabins, z 650-2,745): 2.8e-3 off, it stays out of this window
FOLLOW_NULL = (0.02, 0.08)  # the same reading in windows as wide at orders this far off either side: the chance
FOLLOW_Z = 6.0         # the tone's height against those windows' (median and median absolute deviation) ... (as the
                       # search's. Of 16 readings with power for an airframe NOT planted, on the planted mixes of the
                       # diagnostic, the highest stood 2.0. Of 300 with power on look-alike and other airframes' spans read
                       # alone, 11 stood 6 or more with no null window as high -- other machines' own lines near the
                       # place -- and every one stood LOWER followed than plain: FOLLOW_GAIN_DB is what refuses them)
FOLLOW_RANK = 0        # ... with at most this many of them as high
FOLLOW_HELD_Z = 8.0    # `held` (reported, names nothing): on a comb that holds still, the tone this high in the plain reading
FOLLOW_LOSS_DB = 6.0   # the test has power where a steady line at the tone's place would lose this in the resampling ...
FOLLOW_GAIN_DB = 1.0   # ... and the tone must stand this much higher followed than plain, where plain it may sit anywhere the
                       # comb's fundamental went: a steady line beside the tone's place, smeared into it by the resampling,
                       # stands higher plain. (Eight UH-1Y cabin spans read as a CH-47, their own 689-Hz line near the
                       # place at z 15-132: 3.2-19.7 dB LOWER followed. Of the 300 readings above the nearest to passing
                       # stood 0.1 dB lower -- an MV-22 at 397 rpm read at 333 -- and the next 2.3 dB lower. CH-47 cabins
                       # with the tone standing and power: +1.0 to +7.1 dB on 14 of 16 spans; two read no higher
                       # followed, 955248 and 420225 from 0 s, and are not named by this test)


def _band(X, nf, n, fs, hz, fd):
    """The record's complex envelope about hz, at a rate near fd (flat to +-0.4 of it), from its spectrum X (`rfft` over
    nf points of n samples at fs): (envelope, its rate). A unit sinusoid at hz comes back as a unit phasor at rest."""
    from scipy import fft as sfft
    h = max(4, int(round(nf * fd / fs / 2)))
    j0 = int(round(hz * nf / fs))
    if j0 - h < 1 or j0 + h > len(X):
        return None, None
    q = np.abs(np.fft.fftfreq(2 * h, 1.0 / (2 * h)))
    w = np.clip((h - q) / (0.2 * h), 0.0, 1.0)
    z = sfft.ifft(np.concatenate([X[j0:j0 + h], X[j0 - h:j0]]) * (0.5 - 0.5 * np.cos(np.pi * w))) * (4.0 * h / nf)
    rate = 2 * h * fs / nf
    z = z[:int(n * 2 * h / nf)]
    return z * np.exp(-2j * np.pi * (hz - j0 * fs / nf) * np.arange(len(z)) / rate), rate


def _hann_mean(z, n, ramp=False):
    """A Hann-weighted running mean over n samples; at the record's ends over the samples there are (with `ramp`, the
    record continued past its ends by reflection through its end points, as a phase that keeps its slope)."""
    if n <= 1 or len(z) < 3:
        return z
    w = np.hanning(n + 2)[1:-1]
    if ramp:
        pad = min(n, len(z) - 1)
        return np.convolve(np.pad(z, pad, mode="reflect", reflect_type="odd"), w / w.sum(), mode="same")[pad:-pad]
    return np.convolve(z, w, mode="same") / np.convolve(np.ones(len(z)), w, mode="same")


def follow_comb(x, F0, rel=FOLLOW_REL, fs=FS, _X=None):
    """A comb's phase through the record, from its own members (no tachometer). The members k F0 (in BAND, to FOLLOW_TOP)
    are each brought to rest; the comb's mean fundamental is where their zoomed spectra (16-s blocks, each over its own
    median, capped) sum highest within `rel` of F0; then, in passes of narrowing band (FOLLOW_TAUS), each member's phase
    step from one instant to the next, divided by its order, is averaged over the members with weights of order squared
    times signal-to-noise (where the member stands: FOLLOW_GATE_S, FOLLOW_SNR), and the steps are summed. Steps, not
    phases: a member's phase unwrapped through its own fades slips whole turns. Returns {f0_hz (the mean fundamental as
    followed), zoom_hz (before following), z (the summed zoom spectra's peak against their own spread), t, phase (the
    comb's phase less 2 pi f0_hz t, radians, at times t), members (those standing at the median), snr {k: median},
    followed (the share of the record with a member standing), noise_rad (the followed phase's own noise at order 1, at
    the median), wander and range (the spread, and the farthest from its mean, of the fundamental read over 4-s steps of
    the phase, as shares)}; None where no member lies in the band."""
    from scipy import fft as sfft
    x = np.asarray(x, float)
    n = len(x)
    if _X is None:
        nf = sfft.next_fast_len(n, real=True)
        _X = (sfft.rfft(x - x.mean(), nf), nf)
    X, nf = _X
    ks = [k for k in range(1, FOLLOW_K + 1) if BAND[0] <= k * F0 <= FOLLOW_TOP]
    Y, fd = {}, None
    for k in ks:
        y, rate = _band(X, nf, n, fs, k * F0, FOLLOW_FD)
        if y is not None:
            Y[k], fd = y, rate
    if not Y:
        return None
    ks = sorted(Y)
    m = len(Y[ks[0]])
    t = np.arange(m) / fd
    # the comb's mean fundamental: the members' zoomed spectra on one axis of relative offset
    eps = np.linspace(-rel, rel, int(round(2 * rel / 2.5e-5)) + 1)
    nb = min(m, int(round(16.0 * fd)))
    w = np.hanning(nb)
    tot = np.zeros(len(eps))
    for k in ks:
        acc = sum(np.abs(np.fft.fft(Y[k][s:s + nb] * w, 8 * nb)) ** 2 for s in range(0, m - nb + 1, max(1, nb // 2)))
        ff = np.fft.fftfreq(8 * nb, 1 / fd)
        o = np.argsort(ff)
        ff, P = ff[o], acc[o]
        P = P / np.median(P[np.abs(ff) <= 0.4 * fd])
        at = eps * k * F0
        tot += np.sqrt(np.minimum(np.where(np.abs(at) <= 0.4 * fd, np.interp(at, ff, P), 1.0), FOLLOW_CAP))
    j = int(np.argmax(tot))
    med = float(np.median(tot))
    zc = (tot[j] - med) / (1.4826 * float(np.median(np.abs(tot - med))) or 1e-9)
    F1 = F0 * (1 + float(eps[j]))
    noise = {}
    for k in ks:
        Y[k] = Y[k] * np.exp(-2j * np.pi * k * (F1 - F0) * t)
        S = np.abs(np.fft.fft(Y[k] * np.hanning(m))) ** 2
        ff = np.abs(np.fft.fftfreq(m, 1 / fd))
        # the band's outer part (1.5-3 Hz off the member): its noise, as power a sample
        noise[k] = float(np.median(S[(ff >= 1.5) & (ff <= 3.0)])) / np.log(2) / float(np.sum(np.hanning(m) ** 2)) + 1e-30
    th = np.zeros(m)
    gate = max(1, int(round(FOLLOW_GATE_S * fd)))
    snr, total, stood = {}, np.zeros(m), np.zeros(m, bool)
    for p, tau in enumerate(FOLLOW_TAUS):
        ns = max(1, int(round(tau * fd)))
        share = min(1.0, 1.5 / tau / fd) if ns > 1 else 1.0       # of the band's noise that a Hann mean of tau lets through
        num, den = np.zeros(m - 1), np.zeros(m - 1)
        total = np.zeros(m)
        # the first pass on the low members only: a high member's wander (0.4 % of 400 Hz) leaves the widest pass's band
        for k in ([k for k in ks if k * F1 <= 150.0] or ks[:1]) if p == 0 else ks:
            u = _hann_mean(Y[k] * np.exp(-1j * k * th), ns)
            loc = np.abs(u) ** 2 / (noise[k] * share)
            snr[k] = float(np.median(loc))
            slow = _hann_mean(loc, gate)
            g = np.minimum(slow[1:], slow[:-1])
            wgt = k * k * np.where(g >= FOLLOW_SNR, np.minimum(g, FOLLOW_CAP), 0.0)
            num += wgt * np.angle(u[1:] * np.conj(u[:-1])) / k
            den += wgt
            total += k * k * np.where(slow >= FOLLOW_SNR, np.minimum(slow, FOLLOW_CAP), 0.0)
        step = np.where(den > 0, num / np.maximum(den, 1e-30), 0.0)
        # ... and the summed phase smoothed to this pass's band: an earlier, wider pass's noise outside it would stay
        th = _hann_mean(th + np.concatenate([[0.0], np.cumsum(step)]), ns, ramp=True)
        stood = total > 0
    Fm = F1 + float(np.polyfit(t, th, 1)[0]) / (2 * np.pi) if m > 2 else F1      # the phase's mean slope
    ts = np.arange(0.0, t[-1] - 4.0, 2.0)
    f4 = (np.interp(ts + 4, t, th) - np.interp(ts, t, th)) / (8 * np.pi) if len(ts) > 2 else np.zeros(1)
    f4 = f4 - (Fm - F1)                              # about the followed mean
    return dict(f0_hz=float(Fm), zoom_hz=float(F1), z=float(zc), t=t, phase=th - 2 * np.pi * (Fm - F1) * t,
                members=[k for k in ks if snr.get(k, 0.0) >= FOLLOW_SNR], snr={k: round(v, 1) for k, v in snr.items()},
                followed=float(np.mean(stood)),
                noise_rad=float(1.0 / np.sqrt(2.0 * np.median(total[stood]))) if stood.any() else None,
                wander=float(np.std(f4) / Fm), range=float(np.max(np.abs(f4)) / Fm))


def _in_angle(b, rate, fc, F, t=None, phase=None):
    """The sound about fc (its envelope b at `rate`, from `_band`) on an axis of the comb's phase 2 pi F t + phase(t),
    in constant steps: a tone at a fixed order of the comb is brought to rest however the comb wanders, and a tone
    that holds its own frequency is spread as far as the comb wandered. With no phase, the same sound as it is.
    Returns (the envelope about order fc / F, samples in a cycle of the comb)."""
    m = len(b)
    tb = np.arange(m) / rate
    theta = 2 * np.pi * F * tb
    if phase is not None:
        theta = np.maximum.accumulate(theta + np.interp(tb, t, phase))
    grid = np.linspace(theta[0], theta[-1], m)
    tt = np.interp(grid, theta, tb)
    ba = (np.interp(tt, tb, b.real) + 1j * np.interp(tt, tb, b.imag)) * np.exp(1j * (2 * np.pi * fc * tt - (fc / F) * (grid - grid[0])))
    return ba, m * 2 * np.pi / (theta[-1] - theta[0])


def _order_blocks(ba, per_cycle, R, block, span):
    """The spectrum of `_in_angle`'s envelope in blocks of `block` samples (Hann, half overlapping, four times zero-
    padded): (each order's offset from R as a share of R, power [block, order]) within `span`."""
    nb = min(len(ba), block)
    w = np.hanning(nb)
    rel = np.fft.fftfreq(4 * nb) * per_cycle / R
    sel = np.flatnonzero(np.abs(rel) <= span)
    sel = sel[np.argsort(rel[sel])]
    P = [np.abs(np.fft.fft(ba[s:s + nb] * w, 4 * nb)[sel]) ** 2 for s in range(0, len(ba) - nb + 1, max(1, nb // 2))]
    return rel[sel], np.array(P)


def _order_reading(ba, per_cycle, R, block, tol, blades=None, reach=None):
    """A tone's reading at order R: every block's spectrum over its own median at the null orders (FOLLOW_NULL), their
    mean, and its highest value within tol of R (or within `reach`, wider) against the highest in each window of +-tol
    at the null orders (those on a shaft order of a `blades`-bladed rotor left out: its own lines, not chance):
    {height (over the median), z, rank (null windows as high), windows, off (the peak's offset from R, as a share),
    blocks, null_max}; None with under two blocks or eight null windows."""
    rel, P = _order_blocks(ba, per_cycle, R, block, FOLLOW_NULL[1] + 2 * tol)
    if len(P) < 2:
        return None
    nul = (np.abs(rel) >= FOLLOW_NULL[0]) & (np.abs(rel) <= FOLLOW_NULL[1])
    M = (P / np.median(P[:, nul], axis=1, keepdims=True)).mean(axis=0)
    sel = np.flatnonzero(np.abs(rel) <= (reach or tol))
    j = sel[int(np.argmax(M[sel]))]
    cs = np.arange(FOLLOW_NULL[0] + tol, FOLLOW_NULL[1] - tol + 1e-12, 2 * tol)
    cs = np.r_[-cs[::-1], cs]
    if blades:           # R (1 + c) within a window of a multiple of the shaft's turn: the rotor's own order
        o = R * (1 + cs) * blades
        keep = np.abs(o - np.round(o)) > 2 * tol * R * blades
        cs = cs[keep] if keep.sum() >= 8 else cs
    if len(cs) < 8:
        return None
    s0 = np.array([M[np.abs(rel - c) <= tol].max() for c in cs])
    med = float(np.median(s0))
    mad = 1.4826 * float(np.median(np.abs(s0 - med))) or 1e-9
    return dict(height=float(M[j]), z=float((M[j] - med) / mad), rank=int(np.sum(s0 >= M[j])), windows=int(len(s0)),
                off=float(rel[j]), blocks=int(len(P)), null_max=float(s0.max()))


def tone_in_step(x, F, a, fs=FS, rel=FOLLOW_REL, ratio=None):
    """An airframe's second tone followed through the whole record in step with the blade-pass. `x` the samples, `F` a
    starting blade-pass (the comb is looked for within `rel` of it and followed: `follow_comb`), `a` the airframe's
    entry of `PROPELLERS` (`ratio`, where given, in place of its second tone's: another tone geared to the same shaft, as
    the CH-47's 10.24x and 30.72x beside its 61.44x). The sound about ratio x F is put on the axis of the comb's own
    phase (`_in_angle`) and read in
    blocks of FOLLOW_BLOCK_S (`_order_reading`), followed and plain. Returns {found, why (where not), f0_hz (the comb's
    mean fundamental as followed), tone_hz, ratio_heard, height_db and z and rank (followed), plain_db and plain_z (the
    same reading without following, anywhere the comb's fundamental went), gain_db (followed over plain), loss_db (what a
    steady line at the tone's place loses in the same resampling: the test's power), followed, noise_rad (at the tone's
    order), members, wander, blocks, comb_z, held with held_db and held_z (the tone standing plain, in its own window,
    on a comb that holds still: said, never used to name)}. Found where the comb as followed lies within MATCH of the airframe's blade-
    pass and is followed well enough (FOLLOW_SHARE, FOLLOW_NOISE), the test has power (FOLLOW_LOSS_DB), the tone stands
    FOLLOW_Z over the null orders' windows with FOLLOW_RANK of them as high at most, and stands FOLLOW_GAIN_DB higher
    followed than plain. A comb that does not wander claims nothing: `why` says so."""
    from scipy import fft as sfft
    c = a.get("companion")
    R = ratio or (c["ratio"] if c else None)
    out = dict(found=False, why=None, ratio=R)
    x = np.asarray(x, float)
    n = len(x)
    if not R:
        return dict(out, why="no second tone in the table")
    if n < FOLLOW_MIN_S * fs:
        return dict(out, why=f"shorter than {FOLLOW_MIN_S:g} s")
    nf = sfft.next_fast_len(n, real=True)
    X = sfft.rfft(x - x.mean(), nf)
    comb = follow_comb(x, F, rel, fs, _X=(X, nf))
    if comb is None:
        return dict(out, why="no member of the comb in the band")
    Fm = comb["f0_hz"]
    fc = R * Fm
    out.update(f0_hz=round(Fm, 4), comb_z=round(comb["z"], 1), members=comb["members"], followed=round(comb["followed"], 2),
               noise_rad=None if comb["noise_rad"] is None else round(R * comb["noise_rad"], 3),
               wander=round(comb["wander"], 6))
    b, rate = _band(X, nf, n, fs, fc, 0.72 * fc)
    if b is None:
        return dict(out, why="the tone's place lies outside the band")
    block = int(round(min(FOLLOW_BLOCK_S, len(b) / rate / 2.0) * rate))
    tol = max(FOLLOW_TOL, 1.0 / (block / rate * fc))
    ba, per = _in_angle(b, rate, fc, Fm, comb["t"], comb["phase"])
    bp, per_p = _in_angle(b, rate, fc, Fm)
    blades = a.get("blades")
    # plain, the tone may sit anywhere the comb's fundamental went (a steady line there is read at its full height, and
    # a followed mean fundamental pulled off by a stretch without the comb does not hide it: on DVIDS 1016616 the mean
    # sat 0.06 % low and the plain reading, held to the tone's own window, missed a steady tone by 10 dB)
    wide = tol + min(FOLLOW_REL, comb["range"])
    got, plain = _order_reading(ba, per, R, block, tol, blades), _order_reading(bp, per_p, R, block, tol, blades, reach=wide)
    if got is None or plain is None:
        return dict(out, why="too few blocks")
    # the test's power: a steady line at the tone's place (one that does not keep step), through the same resampling:
    # what its peak loses, wherever the resampling leaves it. A line that keeps step gains as much over its plain reading,
    # one that does not falls as far under it; FOLLOW_GAIN_DB lies between
    one = np.ones(len(b), complex)
    peak = lambda q, pc: float(_order_blocks(q, pc, R, block, wide)[1].mean(axis=0).max())
    loss = 10 * np.log10(peak(_in_angle(one, rate, fc, Fm, comb["t"], comb["phase"])[0], per) / peak(one, per_p))
    db = lambda v: round(float(10 * np.log10(max(v, 1e-12))), 1)
    out.update(tone_hz=round(fc * (1 + got["off"]), 2), ratio_heard=round(R * (1 + got["off"]), 4), height_db=db(got["height"]),
               z=round(got["z"], 1), rank=got["rank"], windows=got["windows"], plain_db=db(plain["height"]),
               plain_z=round(plain["z"], 1), plain_rank=plain["rank"], plain_ratio=round(R * (1 + plain["off"]), 4),
               gain_db=round(db(got["height"]) - db(plain["height"]), 1),
               loss_db=round(float(loss), 1), blocks=got["blocks"], block_s=round(block / rate, 1), tol=round(tol, 6))
    # held: on a comb that holds still, the tone standing in the long blocks at its ratio, read plain in the tone's own
    # window. Said, not used to name: a steady comb proves no lock, and a steady line of the track at the place would
    # read the same. (Read alone on the development spans it would add C-130J 853390 and 628650 and H-60 653963, which
    # the windows miss, and complete one wrong pair: a CH-47's 7th harmonic as an H-60's tail rotor, DVIDS 115468.)
    still = _order_reading(bp, per_p, R, block, tol, blades)
    out.update(held_db=db(still["height"]), held_z=round(still["z"], 1),
               held=bool(loss > -FOLLOW_LOSS_DB and abs(Fm / (a["blades"] * a["rpm"] / 60) - 1) <= _match(a)
                         and comb["followed"] >= FOLLOW_SHARE and still["z"] >= FOLLOW_HELD_Z and still["rank"] == 0))
    # the comb as followed, not as started: a P-3's shaft orders (17.0 Hz x k, x4 its blade-pass) had passed the search as an
    # MV-22's comb at 16.94 Hz, 1.7 % over 16.65, with a faint 939.0-Hz line 0.03 % from 55.49 x that; followed, the comb's
    # own fundamental is 16.981 Hz, 2.0 % off, and the line sits at 55.30 x it (held-out 465041 from 300 s)
    if abs(Fm / (a["blades"] * a["rpm"] / 60) - 1) > _match(a):
        return dict(out, why="the comb as followed lies outside the airframe's range")
    if not _in_flight(a, Fm):                     # ... or outside where the airframe flies (round 4)
        return dict(out, why="the comb as followed lies outside the range the airframe's blade-pass was measured at in flight")
    if comb["followed"] < FOLLOW_SHARE or comb["noise_rad"] is None or R * comb["noise_rad"] > FOLLOW_NOISE:
        return dict(out, why="the comb is too weak to follow at the tone's order")
    if loss > -FOLLOW_LOSS_DB:
        return dict(out, why="the comb does not wander enough for the lock to tell: a steady line would keep step too")
    if got["z"] < FOLLOW_Z or got["rank"] > FOLLOW_RANK:
        return dict(out, why="no tone at the order")
    # ... and not over the entry's `ceiling`, where it has one (`_tone_over`: the T-6's lies halfway to its propeller's
    # 15th shaft order); only for the entry's own second tone
    if ratio is None and _tone_over(a, 1.0, R * (1 + got["off"])):
        return dict(out, why="the tone lies over the entry's ceiling, nearer an order of its own shaft")
    if out["gain_db"] < FOLLOW_GAIN_DB:
        return dict(out, why="the tone stands no higher followed than plain: not in step")
    return dict(out, found=True)


# ---- mains too faint for a line: its comb summed over the record ------------------------------------------------
# A phone's recording of a room holds the mains (electric network frequency) faintly: on ENF-WHU (Hua et al. 2021; 130
# recordings with the true mains logged beside them) the line rules found it in 55, though its first harmonics stood
# 6-11 dB over their surroundings on average in nearly all -- under the 12 dB a line needs in half the windows, or heard
# at the 4th harmonic and above only, or at one harmonic alone. As `airframe_search` does for an airframe, the record's
# mean excess spectrum is summed (each harmonic capped) at k F, k = 1..8, F within MAINS_STRAY of 50 or 60 Hz, against the
# same sum at other fundamentals.
MAINS_SEARCH_K = 8
MAINS_SEARCH_Z = 6.0
MAINS_SEARCH_PRESENT = 3      # harmonics standing SEARCH_PRESENT (4 dB) on average, of the first MAINS_SEARCH_K
MAINS_LINE_Z = 3.0            # ... or, with one free line on a harmonic, this z
MAINS_LINE_PRESENT = 4        # ... and this many standing (ENF-WHU: 61 -> 93 of 130, none of 50 without, none on our tracks)


def _comb_f0(f, E, F, ks, heights, rel=1e-3):
    """A comb's fundamental from the mean excess spectrum: at each harmonic standing (`ks`), the local maximum nearest k F
    interpolated between bins (a parabola on log power), as f_k / k; their median weighted by k times the harmonic's
    height. A harmonic whose maximum is the edge of its window, not a peak, gives none. (One harmonic's argmax, zoomed
    over the record, read a grid's wander as noise -- an hour's spread 0.014 Hz, not 0.008 -- and a stray line beside
    the 6th as 59.947 Hz; one harmonic's parabola clipped at its window's edge had read 60.0625.)"""
    res = f[1] - f[0]
    est, wts = [], []
    for k in ks:
        sel = np.flatnonzero(np.abs(f - k * F) <= max(1.5 * res, rel * k * F))
        if len(sel) < 3:
            continue
        j = sel[int(np.argmax(E[sel]))]
        if j in (sel[0], sel[-1]) or not 0 < j < len(E) - 1:
            continue
        a, b, c = (np.log(E[q] + 1e-12) for q in (j - 1, j, j + 1))
        den = a - 2 * b + c
        if den >= 0:
            continue
        d = 0.5 * (a - c) / den
        if abs(d) > 0.5:
            continue
        est.append((f[j] + d * res) / k)
        wts.append(k * min(float(heights.get(k, 1.0)), SEARCH_CAP))
    if not est:
        return None
    o = np.argsort(est)
    est, wts = np.asarray(est)[o], np.asarray(wts)[o]
    return float(est[np.searchsorted(np.cumsum(wts), 0.5 * np.sum(wts))])


MAINS_HIGH_K = 20     # the mains from its lines at k <= this alone, where none is at k <= 3 ...
MAINS_HIGH_N = 3      # ... three of them at least, on one fundamental within MAINS_STRAY of 50 or 60 Hz


def _mains_lines(fams, ls, coherence=False):
    """A mains found faint: its harmonics among the lines left unexplained are its own (they had been listed as
    unexplained); then its frequency from those lines, each a mean over the windows, and its harmonics claimed again at
    that (a comb's reading 0.04 Hz off its own lines had made a "59.951-Hz local supply" of an Argyle piece's 59.995)."""
    m_ = fams["mains"]
    nom = m_["nominal_hz"]
    for rnd in range(2):
        for L in ls:
            k = round(L["hz"] / m_["f0_hz"])
            if (L["is"] is None and 1 <= k <= 40
                    and abs(L["hz"] - k * m_["f0_hz"]) <= max(SUPPLY_FLOOR, 2 * SUPPLY_TOL * L["hz"])
                    and (L.get("hz_sd") is None or L["hz_sd"] <= max(0.06, SUPPLY_SD * L["hz"]))):
                L["is"] = "the mains"
                q = next((q for q in m_["members"] if q["k"] == k), None)
                if q is None:
                    m_["members"].append(dict(k=k, hz=L["hz"]))
                elif q.get("hz") is None:
                    q["hz"] = L["hz"]
        heard = [(q["k"], q["hz"], next((L["excess_db"] for L in ls if L["hz"] == q["hz"]), 12.0))
                 for q in m_["members"] if q.get("hz") is not None and q["k"] >= 1]
        if rnd == 0 and heard and not coherence:
            F = _fit_f0(heard)
            if abs(F / nom - 1) <= MAINS_STRAY:
                f0 = round(float(F), 4)
                m_.update(f0_hz=f0, speed=round(f0 / nom, 5),
                          speed_range=(round(f0 / (nom * (1 + MAINS_STRAY)), 4), round(f0 / (nom * (1 - MAINS_STRAY)), 4)),
                          field_rate_if=(nom == 60.0 and abs(f0 - FIELD) <= FIELD_RATE_IF),
                          grid=abs(f0 / nom - 1) <= GRID_REL, from_lines=True)
    m_["members"].sort(key=lambda q: q["k"])


MAINS_TWO_HZ = 0.003   # two lines alone make the mains where their fundamentals agree this closely (or 3 sigma)
MAINS_TWO_WIN = 10     # ... each read in this many windows at least


def _agree(byk):
    """Two steady lines on one fundamental, k1 F and k2 F, that agree on F to MAINS_TWO_HZ (or three standard errors of
    their means): a grid's 6th and 10th over a quiet microphone outdoors (36 Argyle pieces: 359.908 / 6 = 59.9847 and
    599.856 / 10 = 59.9856 Hz). Two steady lines falling on k1 F and k2 F that close by chance, with F within MAINS_STRAY
    of 50 or 60 Hz, is about a millionth a pair."""
    (j1, A_), (j2, B_) = sorted(byk.items())
    if min(A_.get("windows") or 0, B_.get("windows") or 0) < MAINS_TWO_WIN:
        return False
    se = [(L.get("hz_sd") or 0.0) / (j * np.sqrt(max(1, L.get("windows") or 1))) for j, L in ((j1, A_), (j2, B_))]
    return abs(A_["hz"] / j1 - B_["hz"] / j2) <= max(MAINS_TWO_HZ, 3 * float(np.hypot(*se)))


def mains_high(ls, fams, nominals=None):
    """The mains from three lines or more on its harmonics (k <= MAINS_HIGH_K), none needed at k <= 3: a microphone
    outdoors hears a grid's 6th, 8th and 10th over its fundamental (39 Argyle pieces: 359.987, 479.991, 599.988 Hz left
    unexplained). Within MAINS_STRAY of the nominal only -- a wider fit finds chance combs among many lines (Puerto
    Rico's "50.43 Hz" at x5, 15, 22, 30, 33) -- and not the field rate's, nor part of a denser comb.
    {nominal_hz, f0_hz, ks, heard, high: True, weak: True} or None."""
    free = [L for L in ls if L["is"] is None and _held(L)]
    fr = fams.get("frame")
    best = None
    for nominal, _ in MAINS:
        if nominals is not None and nominal not in nominals:
            continue
        lo, hi = nominal * (1 - MAINS_STRAY), nominal * (1 + MAINS_STRAY)
        for L in free:
            for k in range(1, MAINS_HIGH_K + 1):
                f0 = L["hz"] / k
                if not lo <= f0 <= hi:
                    continue
                byk = {}
                for M in free:
                    j = int(round(M["hz"] / f0))
                    if 1 <= j <= MAINS_HIGH_K and abs(M["hz"] - j * f0) <= max(SUPPLY_FLOOR, SUPPLY_TOL * M["hz"]):
                        if j not in byk or M["excess_db"] > byk[j]["excess_db"]:
                            byk[j] = M
                if (len(byk) >= MAINS_HIGH_N or len(byk) == 2 and _agree(byk)) and (best is None or len(byk) > len(best[2])):
                    best = (nominal, f0, byk)
    if best is None:
        return None
    nominal, f0, byk = best
    f0 = _fit_f0([(j, M["hz"], M["excess_db"]) for j, M in byk.items()])
    if not (nominal * (1 - MAINS_STRAY) <= f0 <= nominal * (1 + MAINS_STRAY)):
        return None
    if fr and nominal == 60.0 and abs(f0 - 2 * fr["hz"]) <= 0.05:
        return None
    if _denser_comb(f0, len(byk), ls):
        return None
    return dict(nominal_hz=nominal, f0_hz=round(float(f0), 4), ks=sorted(byk), z=None, weak=True, high=True,
                heard=[dict(k=j, hz=M["hz"]) for j, M in sorted(byk.items())], lines=list(byk.values()))


def mains_search(x, fams, fs=FS, ls=(), nominals=None):
    """The mains, where no line rule found it: {nominal_hz, f0_hz, z, ks, line_k, weak: True} or None. Its comb summed
    over the record stands MAINS_SEARCH_Z out of the null with MAINS_SEARCH_PRESENT harmonics standing; or, where one
    line no other family explains sits on a harmonic k F (k <= MAINS_SEARCH_K: the supply rule needs two, at k <= 3),
    MAINS_LINE_Z with MAINS_LINE_PRESENT standing. Not where its fundamental is the video's field rate (59.94 beside an
    NTSC frame comb), nor where its comb is part of a denser one (a rotor's: F / m, m = 2-8, half the places between
    its harmonics filled), nor where its peak lies outside the range searched."""
    f, E, n = _mean_excess(x, fs)
    if f is None or n < 3:
        return None
    res = f[1] - f[0]

    # a harmonic on a line another family explains is no evidence of the mains (PR107's wandering 99.9-Hz series and its
    # 400-Hz power had made a "50-Hz mains" at x2, 4, 6, 8)
    taken = [L["hz"] for L in ls if L.get("is") is not None]
    free = [L["hz"] for L in ls if L.get("is") is None]

    every = [L["hz"] for L in ls]

    def heights(F):
        # a harmonic in another line's main lobe (two bins, not on the comb) is that line's leakage: PR-002's 59.723-Hz
        # line stood 35 times over its surroundings in the 60.0-Hz bin
        return [(k, 0.0 if any(abs(k * F - t) <= max(0.3, 3e-3 * t) for t in taken)
                 or any(max(res / 2, 5e-4 * k * F) < abs(k * F - t) <= 2 * res for t in every)
                 else _peak_near(f, E, k * F, max(res / 2, 5e-4 * k * F)))
                for k in range(1, MAINS_SEARCH_K + 1) if BAND[0] <= k * F <= COMB_TOP]

    def score(F):
        h = heights(F)
        return float(np.mean([min(v, SEARCH_CAP) for _, v in h])) if h else 0.0

    null = np.array([score(F) for F in np.geomspace(9.0, 400.0, 2500)])
    med = float(np.median(null))
    mad = 1.4826 * float(np.median(np.abs(null - med))) or 1e-9
    cands = []
    for nominal, _ in MAINS:
        if nominals is not None and nominal not in nominals:
            continue
        grid = np.arange(nominal * (1 - MAINS_STRAY), nominal * (1 + MAINS_STRAY), min(res / 4, 5e-5 * nominal))
        vals = [score(F) for F in grid]
        i = int(np.argmax(vals))
        cands.append((nominal, (vals[i] - med) / mad, float(grid[i])))
    fr = fams.get("frame")
    for nominal, z, F in sorted(cands, key=lambda c: -c[1]):
        if z < min(MAINS_SEARCH_Z, MAINS_LINE_Z):
            continue
        h = heights(F)
        ks = [k for k, v in h if v >= SEARCH_PRESENT]
        if len(ks) < min(MAINS_SEARCH_PRESENT, MAINS_LINE_PRESENT):
            continue
        if fr and nominal == 60.0 and abs(F - 2 * fr["hz"]) <= 0.05:
            continue                                      # the field rate, not the mains
        dense = False
        for m in range(2, 9):                             # part of a denser comb: a rotor's, not the mains
            g = F / m
            spots = [j * g for j in range(1, MAINS_SEARCH_K * m) if j % m and BAND[0] <= j * g <= MAINS_SEARCH_K * F]
            if len(spots) >= 4 and np.mean([_peak_near(f, E, q, max(res / 2, 5e-4 * q)) >= SEARCH_PRESENT for q in spots]) >= 0.5:
                dense = True
                break
        if dense:
            continue
        F = _comb_f0(f, E, F, ks, dict(h)) or F
        # ... and scored again there: the comb must stand at the frequency read, not only where the grid found it (a
        # 59.72-Hz line leaking into the range's edge had scored z 13, its harmonics' peaks then read as 59.987: PR-002)
        h = heights(F)
        ks = [k for k, v in h if v >= SEARCH_PRESENT]
        z = (score(F) - med) / mad
        if abs(F / nominal - 1) > MAINS_STRAY:
            # its peak lies outside the range searched: the comb scored at the range's edge is another's (PR-002's
            # 59.72 Hz; searching 1 % wide instead found more combs that are not the mains, and read them less well)
            continue
        # (not only steady lines: a phone's faint mains lines scatter 0.3-1.4 Hz from window to window on ENF-WHU, and
        # requiring steadiness lost 9 of its 98 true mains to cure one doubtful Argyle reading, 60.033 Hz -- round r3)
        line_k = sorted({round(L / F) for L in free if 1 <= round(L / F) <= MAINS_SEARCH_K
                         and abs(L - round(L / F) * F) <= max(SUPPLY_FLOOR, SUPPLY_TOL * L)})
        if (z >= MAINS_SEARCH_Z and len(ks) >= MAINS_SEARCH_PRESENT) or \
                (line_k and z >= MAINS_LINE_Z and len(ks) >= MAINS_LINE_PRESENT):
            return dict(nominal_hz=nominal, f0_hz=round(float(F), 4), z=round(float(z), 1), ks=ks, line_k=line_k,
                        weak=True)
    return None


# ---- the mains through time: its harmonics' spectra combined ------------------------------------------------------
# For dating a recording against a grid's record, or reading an edit as a jump, the mains is wanted frame by frame. Each
# harmonic's spectrum about k x the nominal frequency is read on one grid of the fundamental (f / k), weighted by how far
# that harmonic stands over its surroundings in the record, and summed; the peak of the sum is the frame's frequency
# (spectrum combining: Hajj-Ahmad, Garg & Wu 2013). On ENF-WHU's development data one harmonic's carrier phase (the
# `timing` demodulator) slipped where the hum was faint.
TRACK_FS = 1000        # Hz: the rate the record is brought to (8 harmonics of 60 Hz lie under 500)
TRACK_K = 8
TRACK_DELTA = 0.1      # Hz (of the fundamental): the band read about the nominal frequency
TRACK_STEP = 0.001     # Hz: the grid's step on the fundamental
TRACK_SNR_MIN = 2.0    # a harmonic standing less than this (power ratio over its surroundings) is left out
TRACK_PAIR_R = 0.5     # two harmonics' own tracks correlating this well are the grid's


def mains_track(x, nominal, fs=FS, frame_s=16.0, hop_s=1.0, ks=None, delta=TRACK_DELTA, window="rect"):
    """The mains frequency frame by frame: {t: frame centres (s), hz: [...], ks: harmonics used, how, r} or None where no
    harmonic stands. Each harmonic's spectrum about k x the nominal frequency is read on one grid of the fundamental
    (f / k) and its peak taken, frame by frame (frames of frame_s stepped by hop_s; a rectangular window, as ENF-WHU's
    authors' single-tone baseline, unless `window` is "hann"). The track is the mean of the two harmonics whose own
    tracks wander together best (correlation >= TRACK_PAIR_R) -- a grid moves every harmonic of its hum alike, while a
    device's line near k x the nominal holds still and noise jumps; where no two do, the 2nd harmonic (a transformer's
    acoustic hum, magnetostriction at twice the mains), else the strongest. (On ENF-WHU, development data: mean squared
    error at the 2nd harmonic's scale 33e-5 over its 130 recordings, median 8.5e-5; the authors' single-tone STFT
    54e-5. Weighting harmonics by their strength had dragged tracks onto strong lines that do not follow the grid.)"""
    from scipy.signal import resample_poly
    x = np.asarray(x, float)
    if fs != TRACK_FS:
        g = np.gcd(int(fs), TRACK_FS)
        x = resample_poly(x, TRACK_FS // g, int(fs) // g)
    fs = TRACK_FS
    w, h = int(frame_s * fs), int(hop_s * fs)
    if len(x) < w:
        w = len(x)
    starts = np.arange(0, len(x) - w + 1, h)
    if not len(starts):
        return None
    ks = [k for k in (ks or range(1, TRACK_K + 1)) if k * (nominal + delta) < fs / 2 - 5]
    grid = np.arange(nominal - delta, nominal + delta + TRACK_STEP / 2, TRACK_STEP)
    win = np.hanning(w) if window == "hann" else np.ones(w)
    n = np.arange(w)
    own, snr = {}, {}
    for k in ks:
        D = np.exp(-2j * np.pi * np.outer(n, k * grid) / fs) * win[:, None]
        ring = np.r_[np.linspace(k * nominal - 3 * k, k * nominal - 1 * k, 24), np.linspace(k * nominal + 1 * k, k * nominal + 3 * k, 24)]
        R = np.exp(-2j * np.pi * np.outer(n, ring) / fs) * win[:, None]
        P, Q = [], []
        for i0 in range(0, len(starts), 64):
            seg = np.stack([x[s0:s0 + w] for s0 in starts[i0:i0 + 64]])
            seg = seg - seg.mean(axis=1, keepdims=True)
            P.append(np.abs(seg @ D) ** 2)
            Q.append(np.abs(seg @ R) ** 2)
        P, Q = np.vstack(P), np.vstack(Q)
        S = P / (np.median(Q, axis=1, keepdims=True) + 1e-30)
        snr[k] = float(np.median(S.max(axis=1)))
        j = np.argmax(S, axis=1)
        f = grid[j].copy()
        inner = (j > 0) & (j < len(grid) - 1)
        a_, b_, c_ = S[inner, j[inner] - 1], S[inner, j[inner]], S[inner, j[inner] + 1]
        den = a_ - 2 * b_ + c_
        d = np.where(den < 0, 0.5 * (a_ - c_) / np.where(den < 0, den, -1), 0.0)
        f[inner] = grid[j[inner]] + np.clip(d, -0.5, 0.5) * TRACK_STEP
        own[k] = f
    use = [k for k in ks if snr[k] >= TRACK_SNR_MIN]
    if not use:
        return None
    t = ((starts + w / 2) / fs).tolist()
    best = None
    for i, a in enumerate(use):
        for b in use[i + 1:]:
            if own[a].std() > 0 and own[b].std() > 0:
                r = float(np.corrcoef(own[a], own[b])[0, 1])
                if best is None or r > best[0]:
                    best = (r, a, b)
    if best and best[0] >= TRACK_PAIR_R:
        r, a, b = best
        return dict(t=t, hz=((own[a] + own[b]) / 2).tolist(), ks=[a, b], r=round(r, 3),
                    how=f"the mean of x{a} and x{b}, which wander together (r {r:.2f})")
    k = 2 if 2 in use else max(use, key=lambda q: snr[q])
    return dict(t=t, hz=own[k].tolist(), ks=[k], r=None if not best else round(best[0], 3),
                how=f"x{k} alone ({'the 2nd harmonic, a transformer' + chr(39) + 's hum' if k == 2 else 'the strongest'}; no two harmonics wander together)")


# ---- mains from its harmonics wandering together ----------------------------------------------------------------
# A grid's frequency wanders (tens of mHz over minutes) and every harmonic of its hum wanders with it, k times as far;
# noise at k x 50 Hz does not. The peak near each k F (k = 1-8) is followed through 8-s windows (2-s hop, zero-padded
# 4 times, between bins), each read as f_k / k, and the three best agreements between harmonics (correlation) are
# scored against the same at 60 fundamentals off the grid, 0.8-1.2 F, in the same record. On ENF-WHU the 50 recordings
# without mains scored at most 2.9; the 36 PURSUE/AARO tracks at most 4.8 (AARO Puerto Rico at 59.94: its field rate).
COH_W, COH_HOP, COH_PAD, COH_FS = 8.0, 2.0, 4, 4000
COH_Z = 5.0
COH_NULL = 60


def mains_coherence(x, fams, fs=FS, nominals=None):
    """The mains, where neither lines nor `mains_search` found it, from its harmonics wandering together:
    {nominal_hz, f0_hz, z, k, weak: True, coherence: True} or None."""
    from scipy.signal import resample_poly
    if fs % COH_FS:
        return None
    y = resample_poly(np.asarray(x, float), 1, fs // COH_FS)
    nw, nh = int(COH_W * COH_FS), int(COH_HOP * COH_FS)
    if len(y) < nw + 10 * nh:
        return None
    nf = COH_PAD * nw
    df = COH_FS / nf
    top = int((MAINS_SEARCH_K * 60.0 * 1.25 + 3) / df)
    win = np.hanning(nw)
    L = np.array([np.log(np.abs(np.fft.rfft(y[s:s + nw] * win, nf)[:top]) ** 2 + 1e-30)
                  for s in range(0, len(y) - nw + 1, nh)], dtype=np.float32)
    rows = np.arange(len(L))

    def traces(F):
        out = {}
        for k in range(1, MAINS_SEARCH_K + 1):
            c = k * F
            lo, hi = int((c * (1 - MAINS_STRAY) - 2 * df) / df), int((c * (1 + MAINS_STRAY) + 2 * df) / df) + 1
            bl, bh = int((c - 2.5) / df), int((c + 2.5) / df)
            if hi + 1 >= top or lo < 1 or c < BAND[0] / 2:
                continue
            seg = L[:, lo:hi]
            j = np.clip(np.argmax(seg, axis=1), 1, seg.shape[1] - 2)
            a, b, cc = seg[rows, j - 1], seg[rows, j], seg[rows, j + 1]
            den = a - 2 * b + cc
            d = np.where(den != 0, 0.5 * (a - cc) / np.where(den != 0, den, 1), 0.0)
            out[k] = ((lo + j + np.clip(d, -0.5, 0.5)) * df / k, seg.max(axis=1) - np.median(L[:, bl:bh], axis=1))
        return out

    def stat(F):
        tr = traces(F)
        ks = sorted(tr)
        rs = sorted((float(np.corrcoef(tr[a][0], tr[b][0])[0, 1]) for i, a in enumerate(ks) for b in ks[i + 1:]
                     if np.std(tr[a][0]) > 0 and np.std(tr[b][0]) > 0), reverse=True)
        return (float(np.mean(rs[:3])) if rs else 0.0), tr

    rng = np.random.default_rng(5)
    best = None
    fr = fams.get("frame")
    for nominal, _ in MAINS:
        if nominals is not None and nominal not in nominals:
            continue
        s0, tr = stat(nominal)
        null = np.array([stat(G)[0] for G in rng.uniform(0.8 * nominal, 1.2 * nominal, COH_NULL)
                         if min(abs(G - 50.0), abs(G - 60.0)) / G >= 0.01])
        z = (s0 - null.mean()) / (null.std() + 1e-9)
        if not tr:
            continue
        k = max(tr, key=lambda q: float(np.median(tr[q][1])))
        F = float(np.mean(tr[k][0]))                  # the mean of the wandering trace: the grid's mean over the record
        if fr and nominal == 60.0 and abs(F - 2 * fr["hz"]) <= 0.05:
            continue                                      # the field rate, not the mains
        if z >= COH_Z and (best is None or z > best["z"]):
            best = dict(nominal_hz=nominal, f0_hz=round(F, 4), z=round(float(z), 1), k=int(k), weak=True, coherence=True)
    return best


def _tone_stretch(F, exp, near, peaks, nwin, p0, tol_hz, wander=0.0):
    """A second tone held through one passage of the record: the contiguous stretch of windows (COMPANION_STRETCH of them
    or more, half of them holding the tone -- `near`, {window: (hz, dB)}) least likely at the record's own rate `p0`,
    its chance multiplied by the number of stretches tried. Accepted where that is at most COMPANION_STRETCH_P, the
    tone's median frequency in the stretch lies within tol_hz of `exp` and spreads as a tone's does, and the comb on F
    (its lowest member in the band, or two members, among `peaks`) is heard in COMPANION_STRETCH_COMB of its windows:
    {from_window, windows, held, chance, comb_share, hz, spread_hz}; else None."""
    from scipy.stats import binom
    ws = sorted({k for _, _, k in peaks} | set(near))
    if not ws:
        return None
    n = max(max(ws) + 1, nwin)
    T = np.zeros(n, bool)
    T[list(near)] = True
    cs = np.r_[0, np.cumsum(T)]
    best, tried = (1.0, None), 0
    for m in range(COMPANION_STRETCH, n + 1):
        t = cs[m:] - cs[:-m]                          # the tone's windows in each stretch of m
        tried += len(t)
        ok = np.flatnonzero(2 * t >= m)
        if len(ok):
            p = binom.sf(t[ok] - 1, m, p0)
            j = int(np.argmin(p))
            if p[j] < best[0]:
                best = (float(p[j]), (int(ok[j]), m, int(t[ok[j]])))
    if best[1] is None or best[0] * tried > COMPANION_STRETCH_P:
        return None
    i, m, t = best[1]
    hzs = np.array([near[k][0] for k in range(i, i + m) if k in near])
    hz, spread = float(np.median(hzs)), float(np.std(hzs))
    if abs(hz - exp) > tol_hz or spread > max(COMPANION_SPREAD_HZ, COMPANION_SPREAD * exp, 1.5 * wander * exp):
        return None
    # the comb in the same windows: one aircraft's comb and tone are heard at the same times
    ks = [k for k in range(1, SEARCH_K + 1) if BAND[0] <= k * F <= COMB_TOP]
    has = {k: set() for k in ks}
    for q, e, w in peaks:
        if i <= w < i + m:
            for k in ks:
                if abs(q - k * F) <= max(0.25, SERIES_TOL * k * F):
                    has[k].add(w)
    comb = sum(1 for w in range(i, i + m) if ks and (w in has[ks[0]] or sum(w in has[k] for k in ks) >= 2)) / m
    if comb < COMPANION_STRETCH_COMB:
        return None
    return dict(from_window=i, windows=m, held=t, chance=best[0] * tried, comb_share=round(comb, 2), hz=hz, spread_hz=spread)


def _tone_over(a, F, hz):
    """Does a second tone heard at `hz` on the comb on F lie over its entry's `companion["ceiling"]` (a ratio), where the
    entry has one? The T-6's power turbine turns at 3.7476 x the blade-pass, 0.064 % under its propeller's 15th shaft
    order (3.75 x), inside the tone's window; lines at 4 and 15 times one spacing -- an AeroSonicDB background clip with
    no aircraft, its lone lines at 133.42 and 500.34 Hz, 3.750 x -- stand where a T-6's blade-pass and tone would (round
    5). Its ceiling lies halfway to that order: a tone nearer the shaft's order than the turbine's ratio is not its."""
    cl = (a.get("companion") or {}).get("ceiling")
    return bool(cl and hz and F and hz / F > cl)


def _tone_place(f, E, hz, tol):
    """Where E's highest bin within tol of hz peaks, read between the bins (a parabola on the log of the excess: a 4-s
    window's bins are 0.05 % wide at 500 Hz). None where no bin lies within tol."""
    idx = np.flatnonzero(np.abs(f - hz) <= tol)
    if not len(idx):
        return None
    j = int(idx[int(np.argmax(E[idx]))])
    place = float(f[j])
    if 0 < j < len(E) - 1:
        y0, y1, y2 = (np.log(max(float(E[i]), 1e-12)) for i in (j - 1, j, j + 1))
        den = y0 - 2 * y1 + y2
        if den < 0:
            place += float(np.clip(0.5 * (y0 - y2) / den, -0.5, 0.5)) * float(f[1] - f[0])
    return place


def companion(a, F, peaks=(), nwin=0, tol=COMPANION_TOL, wander=0.0, doors=True):
    """An airframe's second tone where its measured ratio to the blade-pass puts it, looked for among every window's
    peaks of COMPANION_DB or more (`peaks`, from `lines`): found where it is in COMPANION_SHARE of the `nwin` windows,
    its median frequency within tol of ratio x F -- or in fewer of them (COMPANION_RARE_SHARE) where so many windows
    are unlikely enough at the record's own rate (COMPANION_RARE_P), or held through one passage of the record with the
    comb (`_tone_stretch`); neither for the members of a tone's `family`, whose rule was measured with the share
    (`doors`). {what, expected_hz, found_hz, ratio_heard, share, chance (of so many windows at the record's own rate),
    by_chance (found by the second rule alone), stretch (the passage, where found by the third alone), measured}."""
    c = a.get("companion")
    if not c:
        return None
    exp = c["ratio"] * F
    near = {}
    for hz, e, k in peaks:
        if abs(hz - exp) <= max(0.5, COMPANION_TOL * exp) and (k not in near or e > near[k][1]):
            near[k] = (hz, e)
    share = len(near) / nwin if nwin else 0.0
    hzs = np.array([v[0] for v in near.values()])
    hz = float(np.median(hzs)) if near else None
    spread = float(np.std(hzs)) if len(hzs) > 1 else 0.0
    # a tone holds its frequency from window to window; noise's peaks in the search band scatter across it (pure noise
    # puts an 8-dB peak in a +-0.4 % band in about a quarter of the windows, centred on average)
    # two windows at least (a short record's one noise peak is a third of its windows), three for the spread to count
    shape = (hz is not None and len(near) >= 2 and abs(hz / F - c["ratio"]) <= tol * c["ratio"]
             and (len(near) >= 3 or nwin <= 3)
             and spread <= max(COMPANION_SPREAD_HZ, COMPANION_SPREAD * exp, 1.5 * wander * exp))
    # ... and more often than the record's own peaks fall in a band as wide beside it: the band grows with the tone
    # (+-2.4 Hz at 1,590 Hz, the P-3's), and noise alone then put a peak in it in about a fifth of the windows -- a comb
    # with no tone there had been named a P-3 (round r11's tests). The share against the same at offsets of 5-30 Hz.
    p0 = chance = None
    if near and nwin:
        half = max(0.5, COMPANION_TOL * exp)
        offs = [o for o in np.r_[-np.arange(5, 31, 2.5), np.arange(5, 31, 2.5)]]
        null = [len({k for hz_, e, k in peaks if abs(hz_ - (exp + o)) <= half}) / nwin for o in offs]
        p0 = float(np.clip(np.mean(null), 1e-3, 0.999))
        if shape:
            from scipy.stats import binom
            chance = float(binom.sf(len(near) - 1, nwin, p0))
    found = shape and share >= COMPANION_SHARE and (chance is None or chance <= COMPANION_P)
    # a tone in fewer windows than COMPANION_SHARE is still heard where so many windows are that unlikely at the record's
    # own rate: the share was set for a tone the whole record holds, and a cabin cut from several takes holds its tone in
    # some of them (held-out T56 326533 from 330 s: 28 % of the windows, chance 5e-16)
    rare = (doors and shape and not found and chance is not None and len(near) >= COMPANION_RARE_N
            and share >= COMPANION_RARE_SHARE and chance <= COMPANION_RARE_P)
    found = found or rare
    # ... or held through one passage of the record, with the comb: a cabin cut from several takes carries its tone in
    # the takes made near the engines (held-out C-130J 853390: every one of 8 windows in a row, 10 of the record's 39)
    stretch = None
    if doors and not found and p0 is not None and near:
        stretch = _tone_stretch(F, exp, near, peaks, nwin, p0, tol * c["ratio"] * F, wander)
        if stretch:
            found, hz, spread = True, stretch["hz"], stretch["spread_hz"]
    # ... and, for an entry with a `ceiling` (the T-6's), not over it (`_tone_over`)
    over = bool(found and _tone_over(a, F, hz))
    found = found and not over
    # a rotor drifts 0.2 % over minutes and its tone with it (a CH-47 hovering with a load: series 0.24 %, tone 0.32 %),
    # so the tone may spread 1.5 times its series' own share (`wander`) where that is more
    out = dict(what=c["what"], expected_hz=round(exp, 2), found_hz=round(hz, 2) if found else None,
               ratio_heard=round(hz / F, 4) if hz else None, share=round(share, 2), spread_hz=round(spread, 3),
               noise_share=None if p0 is None else round(p0, 3), chance=chance, by_chance=bool(rare), stretch=stretch,
               measured=c["measured"], **({"over_ceiling": round(hz / F, 4)} if over else {}))
    # the tone's family standing in for a tone not heard: every member of `family` found by this same test (a CH-47's
    # 115.2 and 345.6 Hz, the 1st and 3rd of the family whose 6th is its tone). Reported as the highest member's reading.
    # an entry's `partner`: a second geared tone the name needs too, by the share's rule (as a family's members). Where it
    # is missing the tone is reported heard alone (`heard_alone_hz`: what `_contenders` goes by) and names nothing
    pt = c.get("partner")
    if found and pt:
        q = companion(dict(a, companion=dict(ratio=pt["ratio"], what=pt["what"], measured=pt["measured"])), F, peaks, nwin, tol,
                      wander, doors=False)
        out["partner"] = dict(ratio=pt["ratio"], what=pt["what"], expected_hz=q["expected_hz"], found_hz=q["found_hz"],
                              ratio_heard=q["ratio_heard"], share=q["share"], chance=q["chance"])
        if not q["found_hz"]:
            out["heard_alone_hz"], out["found_hz"] = out["found_hz"], None
    fam = c.get("family")
    if not found and fam:
        mem = [companion(dict(a, companion=dict(ratio=r, what=fam["what"], measured=fam["measured"])), F, peaks, nwin, tol, wander,
                         doors=False) for r in fam["ratios"]]
        if all(m_["found_hz"] for m_ in mem):
            out = dict(mem[-1], by_family=[dict(ratio=r, found_hz=m_["found_hz"], ratio_heard=m_["ratio_heard"], share=m_["share"])
                                           for r, m_ in zip(fam["ratios"], mem)], not_heard=out)
    return out


def _on_codec_frames(F, sd=None, framed=(), any_rate=False):
    """Does F lie on a codec's frame rate (an AAC or MP3 frame at any of CODEC_RATES) within CODEC_COMB_HZ -- or, where
    the record's own lines read that frame family (`framed`: their frame rates), or for a lone line whatever they read
    (`any_rate`), within CODEC_COMB_SIGMAS of its own uncertainty `sd` (a comb's fit, a line's spread over its windows)?
    A comb there is the encoder's own frame lines, which hold their frequency exactly; a rotor's wanders over far more."""
    for _, n in CODEC_FRAMES:
        for rate in CODEC_RATES:
            fr = rate / n
            tol = CODEC_COMB_HZ
            if sd and (any_rate or any(abs(fr - g) <= 1e-3 for g in framed)):
                tol = max(tol, CODEC_COMB_SIGMAS * sd)
            if abs(F - fr) <= tol:
                return True
    return False


LINE_REFINE_SD = 0.0029  # Hz: the between-bin refinement's own error (`_peaks`, 4-s windows), rms over a bin: measured on
                         # steady tones every 0.0125 Hz from 46.75 to 47.00 Hz, 40 s at two strengths in noise, the lines'
                         # median read -0.005 to +0.005 Hz off (rms 0.0029), drawn toward each bin's centre and edge; a
                         # bias, so averaging the windows does not take it out


def _line_sd(L):
    """A line's frequency uncertainty (Hz): its spread over the windows that hold it over the root of their number, or,
    read in one window, the windows' resolution (1 / WIN_S); with the refinement's own error (LINE_REFINE_SD) beside it."""
    if L.get("hz_sd") is not None and (L.get("windows") or 0) >= 2:
        rnd = float(L["hz_sd"]) / np.sqrt(L["windows"])
    else:
        rnd = 1.0 / WIN_S
    return float(np.hypot(rnd, LINE_REFINE_SD))


def _series_sd(mem):
    """A series' fundamental's uncertainty (Hz): its best-placed member's (`_line_sd` over its order)."""
    v = [_line_sd(L) / k for k, L in mem]
    return min(v) if v else None


def _in_flight(a, F):
    """Does a comb on F lie where airframe `a` flies? Within FLIGHT_MARGIN (a propeller's entry) or FLIGHT_MARGIN_ROTOR
    (a rotor's or proprotor's) of the entry's blade-pass range measured in flight, `measured_flight_hz`; True for an
    entry with no such range. Asked on every path that names: a lines' series (`propeller`), a lone line (`families`),
    and the search's own comb, a tone in step, and the geared tones together or summed (`airframe_search`). A match
    says "in flight": an aircraft on the ground turns slower or anywhere (the entries' `measured_ground_hz`), and a
    comb in MATCH but out of this range is said (`off_flight_range`) and names nothing."""
    rng = a.get("measured_flight_hz")
    if not rng:
        return True
    m = FLIGHT_MARGIN_ROTOR if a.get("kind") in ("rotor", "proprotor") else FLIGHT_MARGIN
    return bool(rng[0] * (1 - m) <= F <= rng[1] * (1 + m))


def _match(a, match=MATCH):
    """The share of its blade-pass an airframe's comb is looked for within: MATCH, or the entry's own narrower `match`
    (the Osprey at 410 rpm: +-0.75 %, to stay clear of a CH-53E's main rotor 1.2 % above it)."""
    return min(match, a.get("match", match))


def _contenders(a, F, airframes=None):
    """The other entries of the table that a comb on F could be: those whose own window (`_match`) holds F and whose
    second tone lies at another ratio than `a`'s. One comb is one aircraft's (round 4): a UH-1Y's four-bladed rotor
    (19.53-19.91 Hz) beats inside the window of the Osprey's 397-rpm entry, and a comb there that holds BOTH second tones
    -- one of them a track's own peaks, or a short record's -- is named by neither, by the lines (`propeller`, and the
    lone line in `families`) or by the search (`airframe_search`). Entries that share a tone (the Osprey's three
    settings) are no contenders of each other; today the UH-1Y and the Osprey at 397 rpm are the only pair.
    Measured on development recordings mixed into the 35 tracks (round 4's mixing study, three sets, 1,197 pairs; and
    the 12 UH-1Y spans with every track, 420 pairs): the adopted code named a UH-1Y an Osprey in 8 readings of 5 pairs
    (3 spans; by a series, a lone line, the search's windows, and a tone in step), and this rule leaves none; it cost 2
    of the 643 readings that named an Osprey at 397 rpm (418 pairs of Osprey spans; both DVIDS 954696 from 185 s, over
    the Apollo 16 debriefing and over AARO's FLIR video, whose own lines stand at 34.50 x its blade-pass: z 6.3 in the
    first, where the Osprey's tone stands z 13). Named by the tone that stands higher instead, both would have kept
    their name, and the rule would have a way to name wrongly that it lacks: not built."""
    out = []
    for b in (PROPELLERS if airframes is None else airframes):
        bpf = b["blades"] * b["rpm"] / 60
        if b["name"] != a["name"] and b.get("companion") and a.get("companion") \
                and b["companion"]["ratio"] != a["companion"]["ratio"] and abs(F - bpf) <= _match(b) * bpf:
            out.append(b)
    return out


def propeller(F, peaks=(), nwin=0, blades=BLADES, airframes=PROPELLERS, match=MATCH, wander=0.0, has_first=True):
    """What a harmonic series on F can be as a propeller or rotor: every (blades, rpm) it allows -- the series
    cannot tell them apart -- and each known airframe whose blade-pass in flight it matches within `match`, with its
    second tone looked for among the lines `ls` (`companion`), and whether F also falls in that airframe's (or
    another's) measured ground range."""
    allows = [dict(blades=b, rpm=round(60 * F / b, 1)) for b in blades]
    matches, ground = [], []
    for a in airframes:
        bpf = a["blades"] * a["rpm"] / 60
        off = (F - bpf) / bpf
        if abs(off) <= _match(a, match):
            c = companion(a, F, peaks, nwin, wander=wander)
            # a propeller or rotor heard from its own cabin is loudest at its blade-pass: a comb without it (in band) is
            # not that airframe's, whatever tone sits at the ratio (a CH-47 cabin's 102.14-Hz comb from x2, with a
            # tone at 5.39x, had read as a C-130J)
            first = has_first or F < BAND[0]
            # ... and one outside the range the airframe's blade-pass was measured at in flight is not that airframe's
            # in flight (`_in_flight`): a UH-1Y's rotor series on 19.70 Hz with a line at 55.53 x it had read as an
            # Osprey at 397 rpm (19.797-19.830 Hz), the mixing study of round 4
            flight = _in_flight(a, F)
            matches.append(dict(airframe=a["name"], blades=a["blades"], rpm_flight=a["rpm"], blade_pass_hz=round(bpf, 2),
                                off=round(off, 4), shaft_rpm_here=round(60 * F / a["blades"], 1), sources=a["sources"],
                                companion=c, identified=bool(c and c["found_hz"] and first and flight),
                                **({} if first else dict(no_fundamental=True)),
                                **({} if flight else dict(off_flight_range=True))))
        if a.get("measured_ground_hz"):
            lo, hi = a["measured_ground_hz"]
            if lo - 0.5 <= F <= hi + 0.5:
                ground.append(dict(airframe=a["name"], measured_ground_hz=a["measured_ground_hz"]))
    # one comb is one aircraft's: where the second tones of two entries are both heard on this series, neither names
    # it (`_contenders`). A UH-1Y cabin 6 dB over AARO's PR-017 track (DOD_111415215): its series on 19.697 Hz with its
    # own tone in 14 of 14 windows (679.6 Hz, 20-38 dB) and the track's peaks near 1,093 Hz in 7, which had named an Osprey
    heard = {m["airframe"] for m in matches if m["companion"] and (m["companion"]["found_hz"] or m["companion"].get("heard_alone_hz"))}
    for m in matches:
        a = next(q for q in airframes if q["name"] == m["airframe"])
        also = [b["name"] for b in _contenders(a, F, airframes) if b["name"] in heard]
        if m["airframe"] in heard and also:
            m["identified"], m["contended_by"] = False, also
    return dict(allows=allows, matches_in_flight=matches, within_ground_range_of=ground)


def shaft_orders(x, rpm, fs=FS, orders=24):
    """The mean excess (dB) at each order 1..orders of a shaft turning at `rpm`, over the record's windows: a
    B-bladed propeller stands at multiples of B."""
    starts, w = windows(len(x), fs)
    shaft = rpm / 60.0
    acc, n = np.zeros(orders), 0
    for s in starts:
        seg = np.asarray(x[s:s + w], float)
        if not len(seg) or np.max(np.abs(seg)) < 10 ** (SILENT_DBFS / 20):
            continue
        f, L, ex = excess(seg, fs, shaft * orders + 5)
        for o in range(1, orders + 1):
            m = np.abs(f - o * shaft) <= 0.75
            acc[o - 1] += ex[m].max() if m.any() else 0.0
        n += 1
    return [round(float(v / n), 1) for v in acc] if n else None


def lookalike_entries(fields, fps):
    """The clip's own heard rhythms, folded through fps into the band a beat is looked for in: entries in
    `flicker.lookalikes`' form ({hz, what, source}), for its table."""
    from .flicker import LOW, TOP, alias
    if not fps or not fields:
        return []
    top = TOP * float(fps) / 2
    out, seen = [], set()

    def add(hz, what):
        a = alias(hz, float(fps))
        key = round(a, 2)
        if LOW <= a <= top and key not in seen:
            seen.add(key)
            out.append(dict(hz=round(a, 3), what=f"{what}, heard in the clip's sound and folded through {float(fps):.5g} "
                                                 "frames a second", source=f"{hz:.2f} Hz (sound)"))
    fam = fields.get("families") or {}
    aircraft = fields.get("platform") == "aircraft"
    for s in fam.get("series", []):
        if s.get("clock"):
            continue
        for m in s["members"]:
            add(m["hz"], f"a harmonic series on {s['f0_hz']:.2f} Hz (x{m['k']})"
                + ((": a propeller or rotor's" if aircraft else ": an engine's, a propeller's or a rotor's") if s["steady"] else ""))
    for m in fam.get("single", []):
        add(m["hz"], f"the blade-pass of {m['airframe'].split(' with ')[0]}")
    for c in fam.get("clocks", []):
        for m in c["members"][:6]:
            add(m["hz"], f"a steady family on {c['f0_hz']:.3f} Hz (x{m['k']})"
                + (": an electronic clock's" if c.get("kind") == "electronic" else ""))
    if fam.get("bus"):
        for k in (1, 2):
            add(k * fam["bus"]["f0_hz"], ("the aircraft's 400-Hz power" if aircraft else "the 400-Hz supply") + (", or a lamp on it" if k == 2 else ""))
    if fam.get("mains"):
        for k in (1, 2):
            add(k * fam["mains"]["f0_hz"], f"the {fam['mains']['nominal_hz']:g}-Hz mains" + (", or a lamp on it" if k == 2 else ""))
    return sorted(out, key=lambda d: d["hz"])


@lru_cache(maxsize=32)
def heard(path, fps, max_s=MAX_S):
    """The rhythms a file's sound carries, folded through fps (`lookalike_entries`), for `flicker.lookalikes`: []
    where there is no sound track, or it is silence."""
    f = measure(path, fps=Fraction(fps).limit_denominator(100000) if fps else None, max_s=max_s, light=True).fields
    return tuple(f.get("lookalikes") or ())


# ---- small electric uncrewed aircraft: the rotors of a multirotor (round 5, `drones`) ----------------------------
# A small multirotor is heard as harmonic combs on its rotors' blade-pass (or shaft rate), one a rotor, a few percent
# apart, whose speeds its flight controller changes all the time. No member holds still for a 4-s window (DREGON's
# second room: four rotors within 7 % of each other, each wandering 2-4 turns a second, gave no line and no series:
# IDEAS Ac16), so the combs are followed instead in short frames, each comb's chance set against combs whose members
# are moved a few percent off their harmonic places, and a second comb is looked for beside the first.
DRONE_WIN_S = 0.5        # s: a frame (Hann; 2-Hz bins, read on a finer grid): a rotor wandering 3 % a second moves
                         # 0.6 Hz at 40 Hz and 15 Hz at 1 kHz in a frame, under a member's spacing at every k
DRONE_HOP_S = 0.25       # s: frames start this far apart
DRONE_PAD = 2            # each frame is zero-padded to this many times its length
DRONE_TOP = 4000.0       # Hz: members are read up to here (BAND's top)
DRONE_LOG_STEP = 0.001   # the log-frequency grid's step (0.1 %): k F is the fundamental's cell shifted by ln k
DRONE_LO = 30.0          # Hz: the grid's bottom
DRONE_F = (40.0, 1000.0)  # Hz: the comb's fundamental (a shaft rate or a blade-pass) is looked for here. Small drones'
                         # rotors turn 50-200 turns a second (DREGON's MikroKopter 50-92; a DJI Phantom II 64 at takeoff
                         # thrust, Intaratep et al. 2016; the Matrice 300 heard at 46, its blade-pass 93, DroneNoise)
DRONE_K = 16             # members summed (those under DRONE_TOP)
DRONE_CAP = 10.0         # dB: each member's excess counts at most this (one strong line of another source must not
                         # carry a comb: as SEARCH_CAP)
DRONE_TOL_CELLS = 1      # cells either side a member may sit off its grid place (rounding of ln k)
DRONE_SLEW = 0.03        # the fundamental moves at most this share from one frame to the next (12 % a second;
                         # DREGON's logged rotors move up to ~10 turns a second in half a second, ~10 %)
DRONE_SEG_S = 6.0        # s: the combs are followed in pieces this long ...
DRONE_SEG_HOP_S = 3.0    # ... starting this far apart
DRONE_NULL_N = 24        # the chance: this many combs whose members k >= 2 are moved off k F ...
DRONE_NULL_OFF = (0.02, 0.08)  # ... by this share either way (at random, fixed seed), each followed the same way; the
                         # piece's comb scores z = (its path's mean - theirs) / their spread
DRONE_STATS_FRAMES = 300  # frames the null's level and spread at each fundamental are set from (median, MAD)
DRONE_FRAME_Z = 2.5      # a frame holds the followed comb where its standardized sum is this high
DRONE_MASK = (6.0, 0.005)  # Hz, share: the first comb's members are masked this far either side for the second (a
                         # frame's main lobe is +-4 Hz)
DRONE_PAIR = (0.03, 0.30)  # the second comb's fundamental lies this far from the first's (|ln ratio|): another rotor of
                         # the same aircraft at another speed (DREGON's four rotors 5-18 % apart; DroneNoise's Matrice
                         # 300 13 % in forward flight, 10-13 % hovering; the Yuneec H520E 5 %)
DRONE_Z = 8.0            # the first comb's chance (SEARCH_Z is 6 for one comb; here up to DRONE_TRIES combs in every
                         # piece of a record are tried). Set on development negatives: at 6, spans of aircraft cabins
                         # mixed with PURSUE tracks gave 3 of 858 readings a pair at z 6.0-7.4 (a C-130J piece with music
                         # under PR106; a UH-60 hover under D011; an MV-22 ramp under PR113); at 8, none
DRONE_PRESENT = 0.75     # ... held in this share of the piece's frames at least
DRONE_Z2 = 6.0           # the second comb's chance (its path searched only beside the first), as SEARCH_Z
DRONE_PRESENT2 = 0.7     # ... held in this share of the frames. Set on development negatives: two C-130Hs passing a
                         # camera together (DVIDS 752745: two Doppler-swept combs 19.5 % apart, the second held in 0.62
                         # of the frames) and an MQ-1's engine and propeller under D009 (0.62) were read as two rotors
                         # at 0.6; drones' second combs: median 0.79 (DroneNoise)
DRONE_STEP = 0.003       # the followed fundamental moves at least this share from frame to frame (median): a rotor
                         # under a flight controller. Measured on development pieces with both combs standing:
                         # drones 0.4-1.5 % (5-95 %), governed propellers, rotors, clocks and supplies 0.0-0.6 %
DRONE_WANDER = 0.007     # ... and over the piece by this share (sd of ln F): drones 0.7-5.4 % (5-95 %), the others
                         # 0.0-4.9 % (the high tail: speech and flyovers' Doppler, which DRONE_STEP refuses)
DRONE_LEVEL_DB = 25.0    # dB: the piece's half-second levels spread at most this (90th less 10th percentile): a rotor
                         # in flight is heard all through it. Development pieces with a drone: median 6.9 dB, at most 22.1
                         # (a flyover at 10 m); a UH-60 cabin clip gated on and off by its recorder 43.8 (DVIDS 985073,
                         # where speech bursts and the silence between them made two "combs"), speech 24-28
DRONE_HALF_J = 6         # half orders 1/2 .. 11/2 of the comb (and the quarter orders beside them) are read ...
DRONE_HALF_DB = 2.0      # ... and where the halves stand this much over the quarters the comb is a two-bladed blade-pass
                         # and the rotors turn at half of it (development: the Yuneec H520E hovering 3.6-5.1 dB at 153 Hz,
                         # a two-bladed blade-pass; DREGON on board -0.1 to 1.3 dB whichever its comb was). Said only
                         # where a multirotor is named; it names nothing itself
DRONE_LOCK_SMOOTH = 4    # frames (1 s): the paths are smoothed over this before a lock is judged
DRONE_LOCK_MOVE = 0.01   # a piece whose first comb moves at least this much (sd of ln F, smoothed) ...
DRONE_LOCK_SHARE = 0.15  # ... while the pair's ratio moves less than this share of it is one geared machine (an MQ-1 on a
                         # taxiway: 0.07; drones' rotors 0.18 at the 1st percentile, 0.63 at the median, DroneNoise)
DRONE_LOCK_ACROSS = 0.005  # pieces whose pairs hold one ratio within this (ln; two paths read it to 0.2-0.5 %) ...
DRONE_LOCK_PIECES = 3    # ... at least this many of them ...
DRONE_LOCK_SPAN = 0.03   # ... while their first combs lie this far apart (ln) are one geared machine too
DRONE_SUB_S = 60.0       # s: the comb is followed this long about a named piece ...
DRONE_SUB_BAND = 0.12    # ... within this (ln) of its fundamental there ...
DRONE_SUB_M = 16         # ... and its primitive sub-orders k/m, m = 4 to this, read against the places beside them:
DRONE_SUB_DB = 1.2       # where they stand this much (dB), the comb is the orders of a slower shaft (an engine, a
                         # gearbox: 8 or more lines a fundamental), not a small rotor's blade-pass, whose shaft makes
                         # halves or thirds at most (2- and 3-bladed propellers). Development drones over 60 s: at most
                         # 0.72 dB (131 named recordings); Argyle's outdoor microphone: a machine near the site 1.62 dB
                         # (eighths: two combs at 8 and 9 of a 12.7-Hz shaft), a road vehicle 1.99 (quarters)
DRONE_TRIES = 3          # combs looked for in a piece, each under the members of the ones before it masked
DRONE_OCTAVE = 0.1       # pieces whose combs lie within this (in octaves) of a whole number of octaves apart are one
                         # comb read on its shaft rate in one piece and its blade-pass in another
DRONE_KNOWN_TOL = 0.004  # a comb within this share of a multiple or fraction of a family the lines already explain
                         # (mains, bus, hum, the frame rate, the codec, a clock, a steady series) is that family's


def _drone_frames(x, fs=FS, chunk=400):
    """Frame times, each frame's excess (dB over the running median of MEDIAN_HZ either side) on the log grid from
    DRONE_LO to DRONE_TOP (float32), computed a chunk of frames at a time, and each frame's level (dB)."""
    n, h = int(DRONE_WIN_S * fs), int(DRONE_HOP_S * fs)
    if len(x) < n:
        return None, None, None, None
    idx = np.arange(0, len(x) - n + 1, h)
    w = np.hanning(n)
    f = np.fft.rfftfreq(n * DRONE_PAD, 1 / fs)
    keep = f <= DRONE_TOP + MEDIAN_HZ
    f = f[keep]
    df = f[1] - f[0]
    size = int(round(2 * MEDIAN_HZ / df)) | 1
    g = DRONE_LO * np.exp(np.arange(int(np.log(DRONE_TOP / DRONE_LO) / DRONE_LOG_STEP) + 1) * DRONE_LOG_STEP)
    pos = (g - f[0]) / df
    i0 = np.clip(np.floor(pos).astype(int), 0, len(f) - 2)
    wt = (pos - i0).astype(np.float32)
    out, lev = [], []
    for c0 in range(0, len(idx), chunk):
        X = np.stack([np.asarray(x[i:i + n], float) for i in idx[c0:c0 + chunk]])
        lev.append(10 * np.log10(np.mean(X ** 2, axis=1) + 1e-20))
        L = 10 * np.log10(np.abs(np.fft.rfft(X * w, n * DRONE_PAD, axis=1))[:, keep] ** 2 + 1e-20)
        E = (L - ndimage.median_filter(L, size=(1, size), mode="nearest")).astype(np.float32)
        out.append(E[:, i0] * (1 - wt) + E[:, i0 + 1] * wt)
    return (idx + n / 2) / fs, g, np.concatenate(out, axis=0), np.concatenate(lev)


def _drone_shifts(eps=None, k=DRONE_K):
    ks = np.arange(1, k + 1, dtype=float)
    return np.round(np.log(ks if eps is None else ks * (1 + eps)) / DRONE_LOG_STEP).astype(int)


def _drone_sum(Gc, g, sh, lo=DRONE_F[0], hi=DRONE_F[1]):
    """The capped excess summed over the members (shifts `sh` on the grid) under DRONE_TOP, for every fundamental of the
    grid in [lo, hi]: (fundamentals, frames x fundamentals)."""
    i0, i1 = np.searchsorted(g, lo), np.searchsorted(g, hi)
    tot = np.zeros((Gc.shape[0], i1 - i0), np.float32)
    for s_ in sh:
        j = np.arange(i0, i1) + s_
        ok = j < len(g)
        ok[ok] &= g[j[ok]] <= DRONE_TOP
        tot[:, ok] += Gc[:, j[ok]]
    return g[i0:i1], tot


def _drone_path(Z, allowed=None):
    """The path through Z (frames x fundamentals) of largest mean, moving at most DRONE_SLEW a frame (Viterbi):
    (cells, mean). `allowed` (frames x fundamentals, bool) bars the other cells."""
    J = int(np.ceil(np.log(1 + DRONE_SLEW) / DRONE_LOG_STEP))
    S = Z if allowed is None else np.where(allowed, Z, -1e9)
    T, N = S.shape
    acc = np.empty((T, N)); acc[0] = S[0]
    for t in range(1, T):
        acc[t] = S[t] + ndimage.maximum_filter1d(acc[t - 1], 2 * J + 1, mode="constant", cval=-1e18)
    p = np.zeros(T, dtype=int); p[-1] = int(np.argmax(acc[-1]))
    for t in range(T - 1, 0, -1):
        lo, hi = max(0, p[t] - J), min(N, p[t] + J + 1)
        p[t - 1] = lo + int(np.argmax(acc[t - 1, lo:hi]))
    return p, float(acc[-1, p[-1]]) / T


def _drone_path_mean(Z, allowed=None):
    """`_drone_path`'s mean alone (the null's: no path kept)."""
    J = int(np.ceil(np.log(1 + DRONE_SLEW) / DRONE_LOG_STEP))
    S = Z if allowed is None else np.where(allowed, Z, -1e9)
    acc = S[0].astype(float)
    for t in range(1, S.shape[0]):
        acc = S[t] + ndimage.maximum_filter1d(acc, 2 * J + 1, mode="constant", cval=-1e18)
    return float(acc.max()) / S.shape[0]


def _drone_refined(Z, p, Fg):
    """The path's fundamental per frame, refined between cells by a parabola through Z."""
    F = Fg[p].astype(float)
    for t, i in enumerate(p):
        if 0 < i < Z.shape[1] - 1:
            a, b, c = float(Z[t, i - 1]), float(Z[t, i]), float(Z[t, i + 1])
            d = a - 2 * b + c
            if d < 0:
                F[t] *= np.exp(DRONE_LOG_STEP * 0.5 * (a - c) / d)
    return F


def _drone_masked(Gc, g, F):
    """Gc with the cells near every member of the comb F (one fundamental a frame) set to 0."""
    M = Gc.copy()
    for t, Ft in enumerate(F):
        for kk in range(1, DRONE_K + 1):
            c = kk * Ft
            if c > g[-1]:
                break
            w_ = max(DRONE_MASK[0], DRONE_MASK[1] * c)
            M[t, np.searchsorted(g, c - w_):np.searchsorted(g, c + w_)] = 0.0
    return M


def _drone_halves(Gc, g, F, js=range(DRONE_HALF_J)):
    """How far the comb's half orders ((j + 1/2) F) stand over its quarter orders ((j + 1/4) F, (j + 3/4) F) along the
    followed path (dB, the mean capped excess of each, over the frames): a two-bladed rotor's shaft-rate members sit
    at the half orders of its blade-pass."""
    lg0 = np.log(g[0])

    def mean_at(r):
        hz = r * np.asarray(F)
        j = np.round((np.log(hz) - lg0) / DRONE_LOG_STEP).astype(int)
        ok = (j >= 0) & (j < len(g))
        return float(np.mean(Gc[np.arange(len(F))[ok], j[ok]])) if ok.any() else np.nan
    half = np.nanmean([mean_at(j + 0.5) for j in js])
    quarter = np.nanmean([mean_at(j + q) for j in js for q in (0.25, 0.75)])
    return round(float(half - quarter), 2)


def _drone_suborders(Z, Gc, g, Fg, a, b, f0, t_len):
    """The comb's primitive sub-orders k/m (m = 4..16, gcd(k, m) = 1, k/m < 6) against the places half a step beside
    them (dB of mean capped excess), with the comb followed through DRONE_SUB_S about the piece (frames a..b) within
    DRONE_SUB_BAND of its fundamental f0, over the frames where it stands: (the largest, its m)."""
    half_w = int(round((DRONE_SUB_S - DRONE_SEG_S) / 2 / DRONE_HOP_S))
    a0, b0 = max(0, a - half_w), min(t_len, b + half_w)
    lF = np.log(Fg)
    allowed = np.repeat((np.abs(lF - np.log(f0)) <= DRONE_SUB_BAND)[None, :], b0 - a0, axis=0)
    p, _ = _drone_path(Z[a0:b0], allowed)
    F = _drone_refined(Z[a0:b0], p, Fg)
    fr = np.where(Z[a0:b0][np.arange(b0 - a0), p] >= DRONE_FRAME_Z)[0]
    if len(fr) < 8:
        return None, None
    lg0 = np.log(g[0])
    Gw = Gc[a0:b0]

    def mean_at(order):
        hz = order * F[fr]
        j = np.round((np.log(hz) - lg0) / DRONE_LOG_STEP).astype(int)
        ok = (j >= 0) & (j < len(g)) & (hz <= DRONE_TOP)
        return float(np.mean(Gw[fr[ok], j[ok]])) if ok.any() else np.nan
    best, bm = None, None
    for m in range(4, DRONE_SUB_M + 1):
        ks = [k for k in range(1, 6 * m) if np.gcd(k, m) == 1]
        v = np.nanmean([mean_at(k / m) for k in ks]) - np.nanmean([mean_at((k + 0.5) / m) for k in ks])
        if best is None or v > best:
            best, bm = float(v), m
    return round(best, 2), bm


def _drone_known(F, fams):
    """The family the lines already explain that a comb on F belongs to (a multiple or fraction of it), or None."""
    fams = fams or {}
    bases = [("mains", (fams.get("mains") or {}).get("f0_hz")), ("bus", (fams.get("bus") or {}).get("f0_hz")),
             ("hum", (fams.get("hum") or {}).get("hz")), ("frame", (fams.get("frame") or {}).get("hz"))]
    bases += [("codec", c.get("frame_hz")) for c in fams.get("codec", [])]
    bases += [("clock", c.get("f0_hz")) for c in fams.get("clocks", [])]
    bases += [("steady series", s_.get("f0_hz")) for s_ in fams.get("series", []) if s_.get("steady") or s_.get("clock")]
    for what, b in bases:
        if not b:
            continue
        for r in (F / b, b / F):
            if r > 0.5 and abs(r - round(r)) <= DRONE_KNOWN_TOL * max(1, round(r)):
                return what
    return None


def drones(x, fams=None, fs=FS, seed=0):
    """A small electric multirotor in the sound: in pieces of DRONE_SEG_S, the strongest comb whose pitch may wander
    (followed frame by frame; up to DRONE_TRIES combs, each under the ones before masked), its chance against combs
    moved off their harmonic places, and a second comb 3-30 % from it (another rotor). A piece names a multirotor where
    both combs stand (DRONE_Z, DRONE_Z2), are held through most of it (DRONE_PRESENT, DRONE_PRESENT2), the first wanders
    as a controlled rotor does (DRONE_STEP, DRONE_WANDER), the sound holds its level through the piece
    (DRONE_LEVEL_DB), and no family the lines explain holds it. Returns None for a record too short for a frame, else a
    dict: `pieces` (those that name it), `best` (the comb that stood highest, named or not: its fundamental is the
    reading's rotor speed where none is named), `gates` (pieces passing each step), `near` (the closest misses),
    `multirotor`, and where named the combs' median fundamentals and whether the comb is a two-bladed blade-pass."""
    t, g, G, lev = _drone_frames(x, fs)
    if t is None:
        return None
    Gc = ndimage.maximum_filter1d(np.clip(G, 0, DRONE_CAP), 2 * DRONE_TOL_CELLS + 1, axis=1)
    del G
    sh = _drone_shifts()
    Fg, Sal = _drone_sum(Gc, g, sh)
    rng = np.random.default_rng(seed)
    eps = []
    for _ in range(DRONE_NULL_N):
        e = rng.uniform(*DRONE_NULL_OFF, size=DRONE_K) * rng.choice([-1, 1], size=DRONE_K)
        e[0] = 0.0
        eps.append(e)
    sel = np.sort(rng.choice(Gc.shape[0], min(DRONE_STATS_FRAMES, Gc.shape[0]), replace=False))
    N = np.concatenate([_drone_sum(Gc[sel], g, _drone_shifts(e))[1] for e in eps], axis=0)
    mu = np.median(N, axis=0)
    sd = 1.4826 * np.median(np.abs(N - mu), axis=0) + 1e-6
    del N
    Z = (Sal - mu) / sd
    del Sal
    lF = np.log(Fg)
    nseg, nhop = max(2, int(round(DRONE_SEG_S / DRONE_HOP_S))), max(1, int(round(DRONE_SEG_HOP_S / DRONE_HOP_S)))
    pieces, best, cands = [], None, []
    gates = dict(pieces=0, comb=0, wanders=0, known=0, second=0)    # pieces passing each step (how far a record got;
                                                                    # `wanders` includes the level's hold)
    for a in range(0, max(1, len(t) - nseg + 1), nhop):
        b = min(len(t), a + nseg)
        if b - a < 2:
            continue
        gates["pieces"] += 1
        passed = set()
        Gp, Zp = Gc[a:b], Z[a:b]
        for attempt in range(DRONE_TRIES):
            p, m = _drone_path(Zp)
            nm = np.array([_drone_path_mean((_drone_sum(Gp, g, _drone_shifts(e))[1] - mu) / sd) for e in eps])
            z = (m - nm.mean()) / (nm.std(ddof=1) + 1e-9)
            F = _drone_refined(Zp, p, Fg)
            lw = np.log(F)
            q = dict(t0_s=round(float(t[a] - DRONE_WIN_S / 2), 2), t1_s=round(float(t[b - 1] + DRONE_WIN_S / 2), 2),
                     f0_hz=round(float(np.median(F)), 2), f0_range_hz=(round(float(F.min()), 2), round(float(F.max()), 2)),
                     z=round(float(z), 1), present=round(float(np.mean(Zp[np.arange(b - a), p] >= DRONE_FRAME_Z)), 2),
                     step=round(float(np.median(np.abs(np.diff(lw)))), 4), wander=round(float(np.std(lw)), 4),
                     level_db=round(float(np.percentile(lev[a:b], 90) - np.percentile(lev[a:b], 10)), 1),
                     known=_drone_known(float(np.median(F)), fams), comb=attempt + 1)
            if best is None or q["z"] > best["z"]:
                best = q
            if not (q["z"] >= DRONE_Z and q["present"] >= DRONE_PRESENT):
                break                                   # no comb stands here: none weaker will
            passed.add("comb")
            ok = q["step"] >= DRONE_STEP and q["wander"] >= DRONE_WANDER and q["level_db"] <= DRONE_LEVEL_DB
            if ok:
                passed.add("wanders")
            if ok and not q["known"]:
                passed.add("known")
                # the second comb: the first's members masked, its path kept 3-30 % from the first's, the same chance
                Gm = _drone_masked(Gp, g, F)
                d_ = np.abs(lF[None, :] - lw[:, None])
                allowed = (d_ >= DRONE_PAIR[0]) & (d_ <= DRONE_PAIR[1])
                Z2 = (_drone_sum(Gm, g, sh)[1] - mu) / sd
                p2, m2 = _drone_path(Z2, allowed)
                nm2 = np.array([_drone_path_mean((_drone_sum(Gm, g, _drone_shifts(e))[1] - mu) / sd, allowed)
                                for e in eps[:DRONE_NULL_N // 2]])
                z2 = (m2 - nm2.mean()) / (nm2.std(ddof=1) + 1e-9)
                F2 = _drone_refined(Z2, p2, Fg)
                one_s = np.ones(DRONE_LOCK_SMOOTH) / DRONE_LOCK_SMOOTH
                f_sd = float(np.std(np.convolve(lw, one_s, "valid")))
                r_sd = float(np.std(np.convolve(np.log(F2) - lw, one_s, "valid")))
                q.update(second_hz=round(float(np.median(F2)), 2), ratio=round(float(np.exp(np.median(np.log(F2 / F)))), 4),
                         z2=round(float(z2), 1), present2=round(float(np.mean(Z2[np.arange(b - a), p2] >= DRONE_FRAME_Z)), 2),
                         f0_sd=round(f_sd, 4), ratio_sd=round(r_sd, 4),
                         locked=f_sd >= DRONE_LOCK_MOVE and r_sd < DRONE_LOCK_SHARE * f_sd)
                q["halves_db"] = _drone_halves(Gp, g, F)
                if q["z2"] >= DRONE_Z2 and q["present2"] >= DRONE_PRESENT2 and not q["locked"]:
                    q["sub_db"], q["sub_m"] = _drone_suborders(Z, Gc, g, Fg, a, b, float(np.median(F)), len(t))
                    q["slow_shaft"] = q["sub_db"] is not None and q["sub_db"] >= DRONE_SUB_DB
                    q["locked"] = q["locked"] or q["slow_shaft"]   # refused as one machine either way
                cands.append(q)
                if q["z2"] >= DRONE_Z2 and q["present2"] >= DRONE_PRESENT2:
                    passed.add("second")
                    pieces.append(q)                # a locked pair is judged with the others below, then dropped
                    if not q["locked"]:
                        break
            # this comb stands but is no rotor of a multirotor (held still, a known family, the level's swing, or no
            # second comb): its members are masked and the next comb is looked for under it (a DVIDS quadcopter clip's
            # steady 59.34-Hz camera hum, z 28, stood over the drone's own comb in every piece)
            Gp = _drone_masked(Gp, g, F)
            Zp = (_drone_sum(Gp, g, sh)[1] - mu) / sd
        for k_ in passed:
            gates[k_] += 1
    # a pair of combs whose ratio holds while both move is one machine geared to itself (an MQ-1's engine and its
    # propeller through a 2.43:1 gearbox: 0.8233, 0.8228 and 0.8234 in three pieces while the engine went 57-61 Hz),
    # not two rotors, whose speeds a flight controller sets apart
    geared = {i for i, q in enumerate(pieces) if q["locked"]}
    for i, qi in enumerate(pieces):
        mates = [j for j, qj in enumerate(pieces) if abs(np.log(qj["ratio"] / qi["ratio"])) <= DRONE_LOCK_ACROSS]
        fs_ = [np.log(pieces[j]["f0_hz"]) for j in mates]
        if len(mates) >= DRONE_LOCK_PIECES and max(fs_) - min(fs_) >= DRONE_LOCK_SPAN:
            geared.update(mates)
    if geared:
        gates["geared"] = len(geared)
        gates["slow_shaft"] = sum(1 for j in geared if pieces[j].get("slow_shaft"))
        cands += [dict(pieces[j], locked=True) for j in sorted(geared)]
        pieces = [q for j, q in enumerate(pieces) if j not in geared]
    gates["second"] = len({(q["t0_s"]) for q in pieces})
    out = dict(pieces=pieces, best=best, multirotor=bool(pieces), read_s=round(len(x) / fs, 1), gates=gates,
               near=sorted((q for q in cands if q not in pieces), key=lambda q: -q["z2"])[:3])
    return _drone_summary(out)


def _drone_summary(out):
    """`multirotor`, and where named the combs' median fundamentals (each piece brought to one octave), the span heard
    and whether the comb is a two-bladed blade-pass, from out["pieces"] (again after pieces are taken away)."""
    pieces = out["pieces"]
    out["multirotor"] = bool(pieces)
    for k in ("f0_hz", "second_hz", "heard_s", "halves_db", "two_bladed"):
        out.pop(k, None)
    if pieces:
        # the follower may take a rotor's shaft-rate comb in one piece and its two-bladed blade-pass (an octave up) in
        # another (a drawn quadrotor: 159.7, 153.1, 76.0 and 74.9 Hz): each piece is brought to the octave of the
        # piece whose comb stands highest before the median is taken
        ref = max(pieces, key=lambda q: q["z"])["f0_hz"]
        f1, f2 = [], []
        for q in pieces:
            m = np.log2(q["f0_hz"] / ref)
            m = int(round(m)) if abs(m - round(m)) <= DRONE_OCTAVE else 0
            f1.append(q["f0_hz"] / 2 ** m); f2.append(q["second_hz"] / 2 ** m)
        hv = float(np.median([q["halves_db"] for q in pieces]))
        out.update(f0_hz=round(float(np.median(f1)), 2), second_hz=round(float(np.median(f2)), 2),
                   heard_s=(pieces[0]["t0_s"], pieces[-1]["t1_s"]), halves_db=round(hv, 2),
                   two_bladed=hv >= DRONE_HALF_DB)
    return out


DRONE_PASS_V = 30.0      # m/s: a pass called this fast is an aircraft's: the pass reading's own floor (PASS_V, over a road's
                         # traffic); a small multirotor near enough to be heard flies slower (DroneNoise's flyovers 15 m/s;
                         # small multirotors' top speeds are about 20-25 m/s)
DRONE_PASS_TURNS = 1.0   # a pass's fitted curve speaks for its tones' heard stretch widened by this many turnovers (r0 / v)
                         # either side: where it was followed, and where its fit still predicts the tones' Doppler factor
DRONE_PASS_TOL = 0.015   # a pass's rest tone, times its Doppler factor at a named piece's middle, lies on a drone comb's
                         # member k F (k = 1..DRONE_K) within this share of F (the comb's own wander over the piece is
                         # ~1 %, a pass's rest tone is fitted to 0.1-0.3 %); by chance a tone falls so on either comb
                         # about 6 % of the time
DRONE_PASS_TONES = 2     # tones a pass needs on the combs, and at least half of its tones: then the combs ARE the passing
                         # aircraft's tones (Argyle: a propeller aircraft at ~3 km, 93 m/s, its nine tones on the comb's
                         # 2nd-10th members), not two rotors


def drones_vs_passes(d, ps, c=None):
    """A multirotor's pieces whose combs are an aircraft passing (`passes`, read on the same record): a pass at
    DRONE_PASS_V or faster, the piece inside its tones' stretch (DRONE_PASS_TURNS), and DRONE_PASS_TONES of its rest
    tones, Doppler-shifted to the piece's middle, on the combs' members (DRONE_PASS_TOL). Such pieces move to
    `aircraft_pieces`, with the pass that explains them, and the reading is summed up again from the rest."""
    if not d or not d.get("pieces") or not ps:
        return d
    kept, gone = [], []
    for q in d["pieces"]:
        tc, why = 0.5 * (q["t0_s"] + q["t1_s"]), None
        for p in ps:
            v, r0, tones = p.get("v_ms") or 0.0, p.get("r0_m") or 0.0, p.get("tones_hz") or []
            if v < DRONE_PASS_V or not tones or not p.get("span_s"):
                continue
            turn = DRONE_PASS_TURNS * r0 / max(v, 1e-9)
            if not (p["span_s"][0] - turn <= tc <= p["span_s"][1] + turn):
                continue
            cc = p.get("c") or c or SOUND_C
            fac = float(doppler(np.array([tc]), 1.0, v, r0, p["cpa_s"] - r0 / cc, cc)[0])
            on = [h for h in tones if any(abs(h * fac - k * F) <= DRONE_PASS_TOL * F
                                          for F in (q["f0_hz"], q["second_hz"]) for k in range(1, DRONE_K + 1))]
            if len(on) >= DRONE_PASS_TONES and 2 * len(on) >= len(tones):
                why = dict(v_ms=v, r0_m=r0, cpa_s=p["cpa_s"], factor=round(fac, 4), tones_on=len(on), tones=len(tones),
                           called=bool(p.get("called")))
                break
        (gone if why else kept).append(dict(q, aircraft=why) if why else q)
    if gone:
        d["aircraft_pieces"] = gone
        d.setdefault("gates", {})["aircraft"] = len(gone)
        d["pieces"] = kept
        _drone_summary(d)
    return d


def drones_said(d):
    """The measurement's sentence for a multirotor heard (None where none is)."""
    if not d or not d.get("multirotor"):
        return None
    qs = d["pieces"]
    lo = min(q["f0_range_hz"][0] for q in qs); hi = max(q["f0_range_hz"][1] for q in qs)
    return (f"A small multirotor: in {len(qs)} piece{'s' if len(qs) != 1 else ''} of {DRONE_SEG_S:g} s "
            f"({d['heard_s'][0]:.0f}-{d['heard_s'][1]:.0f} s) a harmonic comb on {d['f0_hz']:.1f} Hz ({lo:.0f}-{hi:.0f}) wanders "
            f"from frame to frame as a controlled rotor's does (median step {100 * np.median([q['step'] for q in qs]):.1f} % a "
            f"{DRONE_HOP_S:g} s), and a second comb {100 * abs(np.median([q['ratio'] for q in qs]) - 1):.0f} % "
            f"{'above' if np.median([q['ratio'] for q in qs]) > 1 else 'below'} it ({d['second_hz']:.1f} Hz) wanders on its own: "
            f"two rotors at two speeds (first comb z {max(q['z'] for q in qs):.0f}, second z {max(q['z2'] for q in qs):.0f}, "
            f"against combs moved off their harmonic places). "
            + (f"Its half orders stand {d['halves_db']:.1f} dB over the quarter orders beside them, as a two-bladed rotor's "
               f"shaft-rate members do: the comb is the blade-pass, and the rotors turn at about {d['f0_hz'] / 2:.0f} turns a "
               "second." if d.get("two_bladed") else
               f"Its rotors turn at about {d['f0_hz']:.0f} turns a second, or {d['f0_hz'] / 2:.0f} if the comb is a two-bladed "
               "propeller's blade-pass: the comb alone cannot say which."))


def drones_plainly(d):
    """The window's sentence for a multirotor heard (None where none is)."""
    if not d or not d.get("multirotor"):
        return None
    return (f"Two or more rotors are heard turning at slightly different speeds that keep changing, as a small "
            f"multirotor drone's do under its flight controller: one hums at {d['f0_hz']:.0f} Hz and its multiples, another "
            f"at {d['second_hz']:.0f} Hz. "
            + (f"Its rotors turn about {d['f0_hz'] / 2:.0f} times a second (two blades each)." if d.get("two_bladed") else
               f"Its rotors turn about {d['f0_hz']:.0f} or {d['f0_hz'] / 2:.0f} times a second."))


# ---- the two channels: two microphones, one line copied to both, or two lines (2026-11-30) ------------------------
# Jacob, 2026-11-30, on the audio paper's earlier public copies of PR123, PR124 and AARO's Al Taqaddum clip: the stage
# "should be able to ... tell if they are a phone filming a screen vs something resembling original audio". It read a
# downmix (`decode`), so it never saw what tells them apart. Two microphones a short distance apart in a room hear the
# same sound at low frequencies and different sound at high ones: in a diffuse field their magnitude-squared coherence
# falls as sinc^2(2 pi f d / c) to its first zero near c/2d (Cook, Waterhouse, Berendt, Edelman and Thompson 1955). One
# signal copied to both channels keeps a coherence near 1 at every frequency, and a signal per channel one near 0.
# First measured outside the toolkit (uap analysis/tools/audio_copy_chain.py, Slurm 80786): every Corbell copy fell by
# 0.74-0.94 from the low bands to 1-2.5 kHz, as an iPhone 13 recording does (0.75). Of the 36 released tracks with
# sound, 20 carry one signal in both channels (>= 0.989 in every band), 5 a signal per channel (<= 0.084), 8 two partly
# related signals without a fall, and 2 fall (PR072, a phone, 0.42; AARO's Flyby, filmed by the pilot, 0.59). That
# first test compared fixed bands, and it missed PR-017, a phone whose coherence dips to 0.12 at 356 Hz and returns to 1
# above 1.4 kHz, as the iPhone 13's returns above 2 kHz (the phones' own processing). So the dip is read from the low
# bands to the deepest band under CH_DIP_TOP. That rule was set after seeing those tracks: they are its development
# data, and the frozen set /models/data/mcdonald/channels_2026-11-30 (built blind to this code) is its test.
CH_NFFT = 2048          # samples at FS: 128-ms Hann windows (7.8-Hz bins) ...
CH_HOP = 1000           # ... every 62.5 ms, so that a CH_BLOCK_S block holds a whole number of them
CH_BAND_LO = 63.0       # Hz: the lowest 1/6-octave band read
CH_TOP = 4000.0         # Hz: the highest band read. Over it AAC's intensity stereo makes high bands one signal: the
                        # Omaha radar copy's (fs002) top band read 0.9 at 5.7 kHz under 0.07-0.40 from 1.6 to 3.6 kHz
CH_LOW_TOP = 160.0      # Hz: the low bands, where microphones up to a phone apart still agree (sinc^2 0.95 at 13 cm)
CH_DIP_TOP = 2500.0     # Hz: the dip is looked for under this (a first zero at 0.7-1.7 kHz for 10-25 cm)
CH_LOW_MIN = 0.8        # median coherence of the low bands that two microphones keep (wind outdoors lowers it)
CH_DIP = 0.4            # coherence lost from the low bands to the deepest band (a 3-band running median) under CH_DIP_TOP
CH_COPIED = 0.98        # nine bands in ten at least this: one signal in both channels (the released ones: >= 0.989,
                        # but PR111's 0.973 in one band near its encode's wall, where little is heard)
CH_COPIED_PCT = 10.0    # ... the percentile of the bands held to it
CH_RECOVER = 0.9        # a 3-band running median at least this above the dip: the channels agree again, as a phone's own
                        # processing makes them (PR-017 from 1.4 kHz, the iPhone 13 from 2 kHz): no diffuse field there,
                        # so the spacing is not said (PR-017's fall to 318 Hz alone fitted 40 cm, a phone's being ~15)
CH_COPIED_SM_DB = -40.0  # side-to-mid power at most this over the whole band: one signal copied, at any length
CH_SEPARATE = 0.15      # every band at most this: a signal per channel (the released ones: <= 0.084)
CH_SILENT_DB = 60.0     # a channel this far under the other (mean level), or digital silence, is silent
CH_MIN_S = 4.0          # s of sound under which only one signal copied, a silent channel and one channel are read
CH_COPIED_MIN_WIN = 15  # windows (about 1 s) a copy is read from: two microphones cannot hold 0.98 in nine bands of
                        # ten at any length (a diffuse pair's high bands sit near 0, plus a bias of about 1/windows)
CH_BLOCK_S = 1.0        # s: the spectra are summed per block; pieces, voices and the bootstrap are made of blocks
CH_BOOT_BLOCK_S = 5.0   # s: the spacing's interval resamples groups of blocks this long ...
CH_BOOT = 200           # ... this many times, where the record holds at least CH_BOOT_MIN of them
CH_BOOT_MIN = 4
CH_BOOT_SEED = 20261130
CH_FIT_POOR = 0.12      # rms residual over which the spacing's fit is poor (the copies' 0.06-0.08; Al Taqaddum's 0.18)
CH_D_GRID = (0.02, 0.60, 0.0025)   # m: the spacings tried
C_SOUND = 343.0         # m/s, in air at 20 C
CH_SIZES = ((0.06, "camera", "a camera's built-in pair, a few centimeters apart"),
            (0.25, "phone", "a phone's or a tablet's size"),
            (9.9, "wider", "wider than a phone: a stereo pair, or a stereo recording laid in"))
CH_PIECE_S = 1.0        # s: a stretch of one signal inside a two-microphone record is read in pieces this long, so its
                        # ends are found to about a second (a window across an end mixes the two: 0.975 there) ...
CH_PIECE_BAND = (300.0, 2000.0)    # Hz: ... over this band ...
CH_PIECE_COH = 0.99     # ... whose coherence is at least this ...
CH_PIECE_SM_DB = -25.0  # ... and side-to-mid power at most this (a sound in a room keeps its echoes apart) ...
CH_PIECE_MIN = 3        # ... in runs of at least this many pieces, none more than CH_PIECE_QUIET_DB under the median
CH_PIECE_QUIET_DB = 20.0
CH_VOICE_BAND = (1000.0, 3400.0)   # Hz: where two microphones a phone apart hear a voice differently
CH_VOICE_AIR = 0.8      # a voice's coherence under this: heard through the air
CH_VOICE_WIRE = 0.97    # at least this, with side-to-mid power at most CH_PIECE_SM_DB: one signal, mixed in on a wire
CH_LINE_S = 4.0         # s: a steady line's phase between the channels is read in windows this long (0.25-Hz bins) ...
CH_LINE_MAX_S = 300.0   # ... over at most this much of the record
CH_LINE_COH = 0.8       # a line whose channels agree less than this moved, or is several sources: not read
CH_PHASE_MIN = 3.0      # degrees: a steady phase difference past this and 3 of its standard errors: in the air
CH_D_ASSUMED = 0.10     # m: the spacing assumed where none was fitted, for the lowest line the phase can test


def decode_stereo(path, t0=0.0, seconds=None, fs=FS):
    """The first audio stream's first two channels at fs, from t0 for at most `seconds`: float32 (n, 2)."""
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if t0:
        cmd += ["-ss", f"{t0:.3f}"]
    cmd += ["-i", str(path)]
    if seconds:
        cmd += ["-t", f"{seconds:.3f}"]
    cmd += ["-map", "0:a:0", "-af", "pan=stereo|c0=c0|c1=c1", "-ar", str(fs), "-f", "f32le", "-"]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise FileNotFoundError(f"{Path(path).name}: ffmpeg could not decode its two channels: "
                                f"{p.stderr.decode(errors='replace').strip().splitlines()[-1:]}")
    return np.frombuffer(p.stdout, dtype="<f4").reshape(-1, 2)


def _ch_centres(fs=FS, top=CH_TOP):
    c = CH_BAND_LO * 2 ** (np.arange(0, 80) / 6.0)
    return c[c <= min(top, 0.45 * fs)]


def _ch_blocks(x2, fs=FS):
    """Per CH_BLOCK_S block, per bin up to CH_TOP: the summed cross spectrum of the two channels, their summed powers,
    and the windows summed: (f, Sxy [blocks, bins] complex, Sxx, Syy, n [blocks]). A block is `per` windows long,
    per * CH_HOP / fs s (CH_BLOCK_S at FS)."""
    hop = CH_HOP
    f = np.fft.rfftfreq(CH_NFFT, 1 / fs)
    keep = f <= min(CH_TOP, 0.45 * fs) * 2 ** (1 / 12)
    nf = 1 + (len(x2) - CH_NFFT) // hop if len(x2) >= CH_NFFT else 0
    per = max(1, int(round(CH_BLOCK_S * fs / hop)))
    nb = max(1, -(-nf // per))
    k = int(keep.sum())
    Sxy, Sxx, Syy = np.zeros((nb, k), complex), np.zeros((nb, k)), np.zeros((nb, k))
    n = np.zeros(nb, int)
    w = np.hanning(CH_NFFT)
    for a in range(0, nf, 256):
        idx = np.arange(a, min(nf, a + 256))
        seg = np.asarray(x2[idx[:, None] * hop + np.arange(CH_NFFT)], float)
        L = np.fft.rfft(seg[:, :, 0] * w, axis=1)[:, keep]
        R = np.fft.rfft(seg[:, :, 1] * w, axis=1)[:, keep]
        b = idx // per
        np.add.at(Sxy, b, L * np.conj(R))
        np.add.at(Sxx, b, np.abs(L) ** 2)
        np.add.at(Syy, b, np.abs(R) ** 2)
        np.add.at(n, b, 1)
    return f[keep], Sxy, Sxx, Syy, n


def _ch_curve(f, Sxy, Sxx, Syy, centres):
    """[(band centre Hz, median coherence of its bins, side-to-mid power dB)] from spectra summed over the given blocks."""
    Pxy, Pxx, Pyy = Sxy.sum(0), Sxx.sum(0), Syy.sum(0)
    coh = np.abs(Pxy) ** 2 / (Pxx * Pyy + 1e-30)
    side, mid = Pxx + Pyy - 2 * Pxy.real, Pxx + Pyy + 2 * Pxy.real
    out = []
    for fc in centres:
        m = (f >= fc * 2 ** (-1 / 12)) & (f < fc * 2 ** (1 / 12))
        if m.any():
            out.append((float(fc), float(np.median(coh[m])),
                        float(10 * np.log10((max(side[m].sum(), 0.0) + 1e-30) / (max(mid[m].sum(), 0.0) + 1e-30)))))
    return out


def _ch_band(f, Sxy, Sxx, Syy, lo, hi):
    """(median coherence of the bins in lo-hi Hz, side-to-mid power dB there, mid power) from spectra over some blocks."""
    m = (f >= lo) & (f < hi)
    Pxy, Pxx, Pyy = Sxy.sum(0)[m], Sxx.sum(0)[m], Syy.sum(0)[m]
    coh = np.abs(Pxy) ** 2 / (Pxx * Pyy + 1e-30)
    side, mid = max(float((Pxx + Pyy - 2 * Pxy.real).sum()), 0.0), max(float((Pxx + Pyy + 2 * Pxy.real).sum()), 0.0)
    return (float(np.median(coh)) if len(coh) else 0.0, float(10 * np.log10((side + 1e-30) / (mid + 1e-30))), mid)


def _ch_fit(curve, f_hi):
    """(d m, A, B, rms) of the best A sinc^2(2 pi f d / c) + B over the bands up to f_hi (A > 0); None where none fits."""
    fc = np.array([c[0] for c in curve if c[0] <= f_hi])
    y = np.array([c[1] for c in curve if c[0] <= f_hi])
    if len(fc) < 4:
        return None
    ds = np.arange(*CH_D_GRID)
    S = np.sinc(2 * fc[None, :] * ds[:, None] / C_SOUND) ** 2      # np.sinc(u) = sin(pi u) / (pi u), u = kd / pi
    sm, ym = S.mean(1, keepdims=True), y.mean()
    var = ((S - sm) ** 2).sum(1)
    A = np.where(var > 0, ((S - sm) * (y - ym)).sum(1) / np.where(var > 0, var, 1.0), 0.0)
    B = np.clip(ym - A * sm[:, 0], 0.0, 1.0)        # held to a field's own bounds: B >= 0, A + B <= 1
    A = np.clip(((S * (y - B[:, None])).sum(1)) / np.maximum((S ** 2).sum(1), 1e-30), 0.0, 1.0 - B)
    rms = np.sqrt((((A[:, None] * S + B[:, None]) - y) ** 2).mean(1))
    rms = np.where(A > 0, rms, np.inf)
    i = int(np.argmin(rms))
    return None if not np.isfinite(rms[i]) else (float(ds[i]), float(A[i]), float(B[i]), float(rms[i]))


def _ch_dip(curve):
    """(median coherence of the low bands, the deepest 3-band running median under CH_DIP_TOP, its band's centre)."""
    low = [c[1] for c in curve if c[0] <= CH_LOW_TOP]
    mid = [c for c in curve if CH_LOW_TOP < c[0] <= CH_DIP_TOP]
    if not low or len(mid) < 3:
        return None, None, None
    run = [float(np.median([q[1] for q in mid[max(0, i - 1):i + 2]])) for i in range(len(mid))]
    i = int(np.argmin(run))
    return float(np.median(low)), run[i], mid[i][0]


def _ch_lines(x2, ls, d, fs=FS):
    """Per steady line: the two channels' coherence, phase difference (degrees) with its standard error, and level
    difference (dB) at the line, from CH_LINE_S Hann windows; and what that makes it. A sound from one place in the air
    reaches two microphones with a steady phase difference (up to 360 f d / c degrees); a tone made inside the recorder,
    or mixed in, is the same in both channels -- as is a sound from straight ahead, so the same phase shows no more."""
    n = int(CH_LINE_S * fs)
    m = min(len(x2), int(CH_LINE_MAX_S * fs)) // n
    if m < 3:
        return []
    seg = np.asarray(x2[:m * n], float).reshape(m, n, 2)
    w, t = np.hanning(n), np.arange(n) / fs
    out = []
    for L in ls:
        hz = L.get("hz") or 0.0
        if not L.get("steady") or not (0 < hz < 0.45 * fs):
            continue
        e = w * np.exp(-2j * np.pi * hz * t)
        a, b = seg[:, :, 0] @ e, seg[:, :, 1] @ e
        P, pa, pb = np.sum(a * np.conj(b)), float(np.sum(np.abs(a) ** 2)), float(np.sum(np.abs(b) ** 2))
        msc = float(abs(P) ** 2 / (pa * pb + 1e-30))
        ph = float(np.degrees(np.angle(P)))
        sd = float(np.degrees(np.sqrt(max(1 - msc, 0.0)) / (np.sqrt(msc) * np.sqrt(2 * m)))) if msc > 0 else 180.0
        reach = 360.0 * hz * d / C_SOUND
        if msc < CH_LINE_COH:
            kind = "unsteady"
        elif abs(ph) > max(CH_PHASE_MIN, 3 * sd):
            kind = "air"
        elif reach < 2 * CH_PHASE_MIN:
            kind = "too low"
        else:
            kind = "same"
        out.append(dict(hz=hz, coh=round(msc, 3), phase_deg=round(ph, 1), phase_sd_deg=round(sd, 1),
                        level_db=round(10 * np.log10((pa + 1e-30) / (pb + 1e-30)), 1), reach_deg=round(reach, 1),
                        kind=kind, line_is=L.get("is")))
    return out


def _ch_spans(f, Sxy, Sxx, Syy, spans):
    """Per (t0 s, t1 s) span of the record: the coherence and side-to-mid power in CH_VOICE_BAND over the blocks it
    touches, and what that makes it: heard through the air, mixed in on a wire, or not told."""
    out = []
    nb = len(Sxy)
    for t0, t1 in spans:
        a, b = max(0, int(np.floor(t0 / CH_BLOCK_S))), min(nb, int(np.floor(t1 / CH_BLOCK_S)) + 1)
        if b <= a:
            continue
        coh, sm, _ = _ch_band(f, Sxy[a:b], Sxx[a:b], Syy[a:b], *CH_VOICE_BAND)
        kind = "air" if coh < CH_VOICE_AIR else "wire" if coh >= CH_VOICE_WIRE and sm <= CH_PIECE_SM_DB else "not told"
        out.append(dict(t0_s=round(float(t0), 2), t1_s=round(float(t1), 2), coh=round(coh, 3), sm_db=round(sm, 1),
                        kind=kind))
    return out


def _ch_pieces(f, Sxy, Sxx, Syy):
    """Stretches of one signal inside a two-microphone record: runs of CH_PIECE_MIN or more CH_PIECE_S pieces whose
    coherence over CH_PIECE_BAND reaches CH_PIECE_COH with side-to-mid power at most CH_PIECE_SM_DB, none of them quiet."""
    per = max(1, int(round(CH_PIECE_S / CH_BLOCK_S)))
    pcs = []
    for a in range(0, len(Sxy) - per + 1, per):
        coh, sm, mid = _ch_band(f, Sxy[a:a + per], Sxx[a:a + per], Syy[a:a + per], *CH_PIECE_BAND)
        pcs.append((a * CH_BLOCK_S, coh, sm, mid))
    live = [10 * np.log10(p[3]) for p in pcs if p[3] > 0]
    if not live:
        return []
    med = float(np.median(live))
    one = [p[3] > 0 and 10 * np.log10(p[3]) >= med - CH_PIECE_QUIET_DB and p[1] >= CH_PIECE_COH
           and p[2] <= CH_PIECE_SM_DB for p in pcs]
    out, i = [], 0
    while i < len(pcs):
        if one[i]:
            j = i
            while j + 1 < len(pcs) and one[j + 1]:
                j += 1
            if j - i + 1 >= CH_PIECE_MIN:
                out.append(dict(t0_s=pcs[i][0], t1_s=pcs[j][0] + CH_PIECE_S,
                                coh=round(min(p[1] for p in pcs[i:j + 1]), 4),
                                sm_db=round(max(p[2] for p in pcs[i:j + 1]), 1)))
            i = j + 1
        else:
            i += 1
    return out


def channels(path, info=None, t0=0.0, seconds=None, fields=None, fs=FS):
    """What the two channels of the first audio stream are (IDEAS Ac30): {layout, ...}, the layout one of `one channel`,
    `silent`, `one silent`, `copied` (one signal in both), `too short`, `separate` (a signal per channel), `two
    microphones` (one place heard by two microphones a short distance apart), `related` (none of these), or `parametric`
    (rebuilt from one channel by the encoder: not read). For two microphones, also: the spacing a diffuse field fits,
    with an interval; each steady line of `fields` heard in the air or the same in both channels; stretches of one
    signal inside the record; and the voiced bursts of `fields`' impulses, heard through the air or mixed in on a wire."""
    info = info or probe(path)
    a = (info.get("audio") or [{}])[0]
    nch = int(a.get("channels") or 0)
    out = dict(channels=nch)
    if nch < 2:
        out["layout"] = "one channel"
        return out
    if "HE-AACv2" in str(a.get("profile") or ""):
        out["layout"] = "parametric"
        return out
    x2 = decode_stereo(path, t0, seconds, fs)
    out["read_s"] = round(len(x2) / fs, 2)
    lv = [loudness(x2[:, i]) for i in (0, 1)]
    out["peak_dbfs"] = [round(v[0], 1) if np.isfinite(v[0]) else None for v in lv]
    out["mean_dbfs"] = [round(v[1], 1) if np.isfinite(v[1]) else None for v in lv]
    quiet = [v[0] < SILENT_DBFS for v in lv]
    if all(quiet):
        out["layout"] = "silent"
        return out
    if any(quiet) or abs(lv[0][1] - lv[1][1]) >= CH_SILENT_DB:
        out.update(layout="one silent", silent="right" if (quiet[1] or lv[1][1] < lv[0][1]) else "left")
        return out
    d_ = np.asarray(x2[:, 0], float) - np.asarray(x2[:, 1], float)
    s_ = np.asarray(x2[:, 0], float) + np.asarray(x2[:, 1], float)
    sm_all = float(10 * np.log10((np.sum(d_ ** 2) + 1e-30) / (np.sum(s_ ** 2) + 1e-30)))
    out["side_to_mid_db"] = round(sm_all, 1)
    edge = (fields or {}).get("edge") or {}
    top = min(CH_TOP, 0.9 * edge["edge_hz"]) if edge.get("edge_hz") else CH_TOP
    f, Sxy, Sxx, Syy, n = _ch_blocks(x2, fs)
    curve = _ch_curve(f, Sxy, Sxx, Syy, _ch_centres(fs, top))
    out["curve"] = [[round(c[0], 1), round(c[1], 3), round(c[2], 1)] for c in curve]
    out["top_hz"] = round(curve[-1][0]) if curve else None
    heard_s = float(n.sum()) * CH_HOP / fs
    cohs = [c[1] for c in curve]
    if sm_all <= CH_COPIED_SM_DB or (cohs and n.sum() >= CH_COPIED_MIN_WIN
                                     and float(np.percentile(cohs, CH_COPIED_PCT)) >= CH_COPIED):
        out.update(layout="copied", least=round(min(cohs), 3) if cohs else None,
                   nine_in_ten=round(float(np.percentile(cohs, CH_COPIED_PCT)), 3) if cohs else None)
        return out
    if heard_s < CH_MIN_S or not cohs:
        out["layout"] = "too short"
        return out
    out.update(least=round(min(cohs), 3), most=round(max(cohs), 3))
    if max(cohs) <= CH_SEPARATE:
        out["layout"] = "separate"
        return out
    low, deep, at = _ch_dip(curve)
    out.update(low=None if low is None else round(low, 3), deep=None if deep is None else round(deep, 3),
               deep_hz=None if at is None else round(at), dip=None if low is None else round(low - deep, 3))
    if low is None or low < CH_LOW_MIN or low - deep < CH_DIP:
        out["layout"] = "related"
        return out
    out["layout"] = "two microphones"
    above = [c for c in curve if c[0] > at]
    run = [float(np.median([q[1] for q in above[max(0, i - 1):i + 2]])) for i in range(len(above))]
    back = next((above[i][0] for i, v in enumerate(run) if v >= CH_RECOVER), None)
    if back:
        out["recovers_hz"] = round(back)
    f_hi = at * 2 ** (2 / 6)                        # the fall, and two bands past its deepest point
    fit = _ch_fit(curve, f_hi)
    if fit:
        d, A, B, rms = fit
        out.update(spacing_cm=round(100 * d, 1), fit_A=round(A, 2), fit_B=round(B, 2), fit_rms=round(rms, 3),
                   fit_top_hz=round(f_hi), poor=rms > CH_FIT_POOR)
        g = max(1, int(round(CH_BOOT_BLOCK_S / CH_BLOCK_S)))
        groups = [np.arange(i, min(i + g, len(Sxy))) for i in range(0, len(Sxy), g)]
        if len(groups) >= CH_BOOT_MIN:
            rng = np.random.default_rng(CH_BOOT_SEED)
            cen, ds = _ch_centres(fs, min(top, f_hi * 1.01)), []
            for _ in range(CH_BOOT):
                idx = np.concatenate([groups[j] for j in rng.integers(0, len(groups), len(groups))])
                b = _ch_fit(_ch_curve(f, Sxy[idx], Sxx[idx], Syy[idx], cen), f_hi)
                if b:
                    ds.append(100 * b[0])
            if len(ds) >= CH_BOOT // 2:
                out["spacing_cm_interval"] = [round(float(np.percentile(ds, 2.5)), 1),
                                              round(float(np.percentile(ds, 97.5)), 1)]
        if not out["poor"] and not back:
            out["size"] = next(s[1] for s in CH_SIZES if d < s[0])
    d_use = out["spacing_cm"] / 100.0 if out.get("size") else CH_D_ASSUMED
    out["lines"] = _ch_lines(x2, (fields or {}).get("lines") or [], d_use, fs)
    out["one_signal"] = _ch_pieces(f, Sxy, Sxx, Syy)
    bursts = [(b["t0_s"], b["t1_s"]) for b in ((fields or {}).get("impulses") or {}).get("bursts") or []
              if b.get("syllables")]
    out["voices"] = _ch_spans(f, Sxy, Sxx, Syy, bursts)
    return out


def channel_spans(path, spans, t0=0.0, seconds=None, fs=FS):
    """The voices' reading (`_ch_spans`) for given (t0 s, t1 s) spans, such as the speech option's segments."""
    x2 = decode_stereo(path, t0, seconds, fs)
    f, Sxy, Sxx, Syy, _ = _ch_blocks(x2, fs)
    return _ch_spans(f, Sxy, Sxx, Syy, spans)


def speech_channels_said(r, segs):
    """Each transcribed segment, heard through the air or mixed in on a wire (for the speech option's printout)."""
    out = []
    for q, s in zip(r, segs):
        how = {"air": "through the air", "wire": "on a wire (the same in both channels)", "not told": "not told"}[q["kind"]]
        out.append(f"  {q['t0_s']:6.1f}-{q['t1_s']:6.1f} s  {how} (coherence {q['coh']:.2f})  {s.get('text', '')[:60]}")
    return "\n".join(["speech on the two channels:"] + out)


def _hz_list(ls, digits=1, most=6):
    return _serial([f"{q['hz']:.{digits}f}" for q in ls[:most]]) + (" and more" if len(ls) > most else "") + " Hz"


def channels_said(c):
    """The two channels, said (for `finding`); "" where there is one channel or nothing to say."""
    if not c or c.get("layout") in (None, "one channel", "silent"):
        return ""
    lay = c["layout"]
    if lay == "parametric":
        return "The encoder rebuilt the two channels from one (parametric stereo), so how they differ cannot be read."
    if lay == "one silent":
        live = "left" if c.get("silent") == "right" else "right"
        return f"Only the {live} channel carries sound; the {c.get('silent')} one is silent."
    if lay == "copied":
        how = (f"coherence at least {c['least']:.2f} in every band to {c['top_hz'] / 1000:.1f} kHz"
               if c.get("least") is not None else f"side-to-mid power {c['side_to_mid_db']:.0f} dB")
        return (f"The two channels carry one signal ({how}): a mono recording, or one line copied to both. That does not "
                "say where it was recorded: a phone can record in mono too.")
    if lay == "too short":
        return f"The two channels differ, but under {CH_MIN_S:g} s of sound is too little to say how."
    if lay == "separate":
        return (f"The two channels carry different signals (coherence at most {c['most']:.2f} in every band): two lines "
                "or tracks, not two microphones hearing one place.")
    if lay == "related":
        return (f"The two channels are partly alike (coherence {c['least']:.2f} to {c['most']:.2f}), without the fall "
                "that two nearby microphones make: a mix, a tape's two tracks, or microphones in wind.")
    say = [f"Two microphones hear one place: the channels' coherence is {c['low']:.2f} under {CH_LOW_TOP:g} Hz and "
           f"falls to {c['deep']:.2f} near {c['deep_hz']:.0f} Hz, as two microphones a short distance apart hear a "
           "room's sound."]
    if c.get("spacing_cm") is not None:
        iv = c.get("spacing_cm_interval")
        if c.get("recovers_hz"):
            say.append(f"Above {c['recovers_hz']:.0f} Hz the channels agree again, as a phone's own processing can make "
                       "them, so their spacing is not read from the fall.")
        elif c.get("poor"):
            say.append(f"A diffuse field fits the fall poorly (rms {c['fit_rms']:.2f}), so their spacing is not read.")
        else:
            size = next(s[2] for s in CH_SIZES if s[1] == c.get("size"))
            say.append(f"A diffuse field fits a spacing of {c['spacing_cm']:.0f} cm"
                       + (f" ({iv[0]:.0f}-{iv[1]:.0f} cm)" if iv else "") + f": {size}.")
    say.append("The sound was recorded in the air where the video was made, not copied from a camera's or a sensor's "
               "own line.")
    air = [q for q in c.get("lines") or [] if q["kind"] == "air"]
    same = [q for q in c.get("lines") or [] if q["kind"] == "same"]
    if air:
        say.append("Heard in the air, with a steady phase between the channels: "
                   + _serial([f"{q['hz']:.1f} Hz ({q['phase_deg']:+.0f} deg, {q['level_db']:+.1f} dB)" for q in air[:6]])
                   + (" and more" if len(air) > 6 else "") + ".")
    if same:
        say.append(f"The same in both channels: {_hz_list(same)} (made in the recorder or mixed in, or a sound from "
                   "straight ahead).")
    for p in c.get("one_signal") or []:
        say.append(f"From {p['t0_s']:.0f} to {p['t1_s']:.0f} s the channels carry one signal (coherence {p['coh']:.3f} "
                   f"at {CH_PIECE_BAND[0]:.0f}-{CH_PIECE_BAND[1]:.0f} Hz): a sound mixed in on a wire, or copied from "
                   "one channel.")
    vs = c.get("voices") or []
    va, vw = [v for v in vs if v["kind"] == "air"], [v for v in vs if v["kind"] == "wire"]
    if va:
        say.append(f"{len(va)} voiced burst{'s' if len(va) != 1 else ''} heard through the air (coherence "
                   f"{min(v['coh'] for v in va):.2f}-{max(v['coh'] for v in va):.2f} at "
                   f"{CH_VOICE_BAND[0] / 1000:g}-{CH_VOICE_BAND[1] / 1000:g} kHz).")
    if vw:
        say.append(f"{len(vw)} voiced burst{'s' if len(vw) != 1 else ''} mixed in on a wire: "
                   + _serial([f"{v['t0_s']:.1f}-{v['t1_s']:.1f} s" for v in vw[:4]]) + ".")
    return " ".join(say)


def channels_plainly(c):
    """The two channels in plain words (None where there is nothing to say), written to `sciencespeak`."""
    if not c or c.get("layout") in (None, "one channel", "silent", "too short"):
        return None
    lay = c["layout"]
    if lay == "parametric":
        return "The way this sound was saved rebuilt its two channels from one, so they cannot be compared."
    if lay == "one silent":
        return "Only one of the two sound channels holds any sound."
    if lay == "copied":
        return ("Both sound channels hold the same sound, as when one microphone or one sound line feeds both. That "
                "alone does not say where the sound was recorded, because phones often record this way too.")
    if lay == "separate":
        return ("The two sound channels hold different sounds, as two separate sound lines would. They are not two "
                "microphones hearing one place.")
    if lay == "related":
        return ("The two sound channels are partly alike, but not in the way two nearby microphones are. A mix, the two "
                "tracks of a tape, or wind on the microphones can do this.")
    txt = ("Two microphones a short distance apart recorded this sound. They hear low pitches alike and high pitches "
           "differently, as two microphones in a room do.")
    if c.get("size"):
        txt += {"camera": " They are a few centimeters apart, like a camera's built-in pair.",
                "phone": f" They are about {c['spacing_cm']:.0f} centimeters apart, the size of a phone or a tablet.",
                "wider": " They are wider apart than a phone's, as a stereo microphone pair would be. A stereo sound added "
                         "later would look the same."}[c["size"]]
    txt += (" So the sound was picked up in the air where the video was made. It was not copied from a camera's or a "
            "sensor's own sound line.")
    air = [q for q in c.get("lines") or [] if q["kind"] == "air"]
    same = [q for q in c.get("lines") or [] if q["kind"] == "same"]
    if air:
        one = len(air) == 1
        txt += (f" {'A steady tone' if one else 'Steady tones'} at {_hz_list(air, 0, 3)} "
                f"{'reaches' if one else 'reach'} the two microphones at different moments. "
                f"{'It' if one else 'They'} came through the air, from something near the microphones.")
    if same:
        one = len(same) == 1
        txt += (f" {'A steady tone' if one else 'Steady tones'} at {_hz_list(same, 0, 3)} {'is' if one else 'are'} the "
                f"same in both channels. {'It was' if one else 'They were'} made inside the recorder, or "
                f"{'it' if one else 'they'} reached both microphones at once.")
    for p in c.get("one_signal") or []:
        txt += (f" From {p['t0_s']:.0f} to {p['t1_s']:.0f} seconds both channels hold exactly the same sound. That "
                "stretch was most likely added later, such as narration or music.")
    vs = c.get("voices") or []
    if any(v["kind"] == "air" for v in vs):
        txt += " The voices were heard through the air by the same two microphones."
    if any(v["kind"] == "wire" for v in vs):
        txt += " Some voices are the same in both channels: they were mixed in on a wire, not heard by the microphones."
    return txt


# ---- the stage ----------------------------------------------------------------------------------------
def measure(path, t0=0.0, seconds=None, fps=None, rpm=None, max_s=MAX_S, out=None, platform=None, light=False):
    """Read the sound track of `path` (from t0, for `seconds`, at most max_s): a Found. `fps` overrides the
    video's frame rate (an audio-only file has none); `rpm` asks for the shaft-order profile at that speed;
    `platform` (`PLATFORMS`) is what the sound was recorded on -- an aircraft for a catalog record when not given,
    else not given -- which decides what a 400-Hz supply and a steady series are called."""
    info = probe(path)
    rate = fps if fps else info["fps"]
    platform = platform or platform_of(path)
    fields = dict(audio_streams=info["audio"], fps=None if rate is None else float(rate),
                  fps_exact=None if rate is None else str(rate), duration_s=round(info["duration_s"], 2), platform=platform)
    no_power, needs, files = [], [], []
    if not info["audio"]:
        fields["finding"] = "No sound track: nothing to hear."
        no_power.append(("audio", "the file has no sound track"))
        return Found("audio", {"Sound": fields["finding"]}, fields, no_power=no_power)
    span = min(max_s, seconds or max_s, max(0.0, info["duration_s"] - t0) or max_s)
    x = decode(path, t0, span)
    peak, rms = loudness(x)
    fields.update(sample_rate=info["audio"][0]["sample_rate"], codec=info["audio"][0]["codec"],
                  read_s=round(len(x) / FS, 2), from_s=t0, peak_dbfs=round(peak, 1), mean_dbfs=round(rms, 1))
    if info["duration_s"] - t0 > span + 1:
        fields["read_part"] = f"the first {span:g} s from {t0:g} s of {info['duration_s']:.0f} s"
    if peak < SILENT_DBFS:
        fields["silent"] = True
        fields["finding"] = "The sound track is digital silence: nothing to hear."
        no_power.append(("audio", "the sound track is digital silence"))
        return Found("audio", {"Sound": fields["finding"]}, fields, no_power=no_power)
    fields["silent"] = False
    if len(x) < MIN_S * FS:
        fields["finding"] = f"Only {len(x) / FS:.1f} s of sound: too short to read."
        no_power.append(("audio", f"under {MIN_S:g} s of sound"))
        return Found("audio", {"Sound": fields["finding"]}, fields, no_power=no_power)
    ls, used, res, peaks = lines(x)
    fields.update(windows=used, resolution_hz=None if res is None else round(res, 3), lines=ls)
    fams, ls = families(ls, fields["sample_rate"], rate, peaks, used, platform=platform)
    if not fams.get("mains"):
        # a hum at one nominal leaves the other to look for (a 49.97-Hz hum beside a Galileo microphone had stopped the
        # search for its 60-Hz mains)
        hum = fams.get("hum")
        try:
            w = mains_high(ls, fams) or mains_search(x, fams, ls=ls) or mains_coherence(x, fams)
            held_hi = w and any(L["is"] is None and _held(L) and round(L["hz"] / w["f0_hz"]) >= 2
                                and abs(L["hz"] - round(L["hz"] / w["f0_hz"]) * w["f0_hz"]) <= max(SUPPLY_FLOOR, 2 * SUPPLY_TOL * L["hz"])
                                for L in ls)
            if w and hum and w["nominal_hz"] == hum["nominal_hz"]:
                # a transport's hum wanders at every harmonic, k times as far, and its loud comb sums high and wanders
                # together (coherence): only a held line at a higher harmonic shows the mains under a faint, scattered
                # fundamental (an Argyle piece's 360.02 beside its "59.98-Hz hum"; NASA D3A's and PR160's hum are hum)
                if (abs(w["f0_hz"] - hum["hz"]) <= max(0.15, 2 * (hum.get("hz_sd") or 0.0)) and held_hi
                        and not w.get("coherence")):
                    # the "hum" was the mains, too faint to hold a line's frequency window to window: its comb, summed
                    # over the record, is steady (an Argyle piece's "59.98-Hz hum through a transport" beside its
                    # unexplained 360.02)
                    was_hum = [L for L in ls if str(L["is"]).endswith("hum through a transport (it wanders)")]
                    fams["hum"] = None
                else:
                    others = [n for n, _ in MAINS if n != hum["nominal_hz"]]
                    w = (mains_high(ls, fams, nominals=others) or mains_search(x, fams, ls=ls, nominals=others)
                         or mains_coherence(x, fams, nominals=others))
        except Exception as e:                      # the lines stand without it
            w, fams["mains_search_error"] = None, str(e)
        if w and hum and fams.get("hum") is None:
            for L in was_hum:                       # the hum's lines are the mains' own, wandering as a faint line does
                k = max(1, round(L["hz"] / w["f0_hz"]))
                L["is"] = "the mains"
                w.setdefault("ks", [])
                w["heard"] = w.get("heard", []) + [dict(k=k, hz=L["hz"])]
        if w and w.get("high"):
            for L in w["lines"]:
                L["is"] = "the mains"
        if w:
            nom, f0 = w["nominal_hz"], w["f0_hz"]
            fams["mains"] = dict(nominal_hz=nom, f0_hz=f0, members=[dict(k=k, hz=None) for k in w.get("ks") or [w["k"]]],
                                 speed=round(f0 / nom, 5),
                                 speed_range=(round(f0 / (nom * (1 + MAINS_STRAY)), 4), round(f0 / (nom * (1 - MAINS_STRAY)), 4)),
                                 field_rate_if=(nom == 60.0 and abs(f0 - FIELD) <= FIELD_RATE_IF),
                                 grid=abs(f0 / nom - 1) <= GRID_REL, weak=True, search_z=w["z"],
                                 how="high lines" if w.get("high") else "coherence" if w.get("coherence") else
                                 ("line and comb" if w.get("line_k") and w["z"] < MAINS_SEARCH_Z else "comb"),
                                 line_k=w.get("line_k"))
            for q in w.get("heard", []):
                mm = fams["mains"]["members"]
                r_ = next((r_ for r_ in mm if r_["k"] == q["k"]), None)
                if r_ is None:
                    mm.append(q)
                elif r_.get("hz") is None:
                    r_["hz"] = q["hz"]
            _mains_lines(fams, ls, w.get("coherence"))
    try:
        refine(x, fams)
    except Exception as e:                          # the 4-s reading stands without it
        fams["refine_error"] = str(e)
    if (fams.get("mains") or {}).get("weak") and not fams["mains"].get("from_lines"):
        _mains_lines(fams, ls, fams["mains"].get("how") == "coherence")   # at the refined reading, its lines again
    try:
        refine_combs(x, fams, ls)
    except Exception as e:
        fams["comb_error"] = str(e)
    fields["families"] = fams
    try:
        fields["timing"] = timing(x, fams, ls)
    except Exception as e:                          # the lines stand without it
        fields["timing"], fields["timing_error"] = None, str(e)
    try:
        fams["searched"] = airframe_search(x, fams) if (platform or "aircraft") == "aircraft" else []
    except Exception as e:
        fams["searched"], fams["search_error"] = [], str(e)
    try:                                            # after the namings: they read the record as before
        pt = part_supplies(x, fams)
        if pt:
            f2 = pt["supplies"][1]["f0_hz"]
            for L in ls:                            # the second supply's own lines (PR106's x5, read as a sideband)
                k = round(L["hz"] / f2)
                if 1 <= k <= BUS[1] and abs(L["hz"] - k * f2) <= max(SUPPLY_FLOOR, SUPPLY_TOL * L["hz"]) \
                        and (L.get("is") is None or "sideband" in str(L.get("is"))):
                    L["is"] = "the second 400-Hz supply"
            for c in fams.get("clocks", []):        # a clock family now locked to a supply: its lines say so
                for L in ls:
                    if c.get("label_was") and L.get("is") == c["label_was"]:
                        L["is"] = c["label"]
            on2 = lambda hz: abs(hz - round(hz / f2) * f2) <= max(SUPPLY_FLOOR, SUPPLY_TOL * hz)
            fams["sidebands"] = [sb for sb in fams.get("sidebands", []) if not any(on2(h) for h in sb.get("hz", ()))]
    except Exception as e:
        fams["part_error"] = str(e)
    # `light` (round 5, the lead's merge): a caller that wants only the lines' families (`heard`, for flicker's
    # look-alikes: `lookalike_entries` reads families alone) skips the three slow readings round 5 added -- the drones,
    # the passes, and the chunk marks (and the low_cut_hz field) -- which took the footage suite past its time limit (job 65699)
    try:
        if not light:
            fields["drones"] = drones(x, fams)
    except Exception as e:                          # the lines stand without it
        fields["drones"], fields["drones_error"] = None, str(e)
    try:
        fields["impulses"] = impulses(x, platform=platform)
    except Exception as e:
        fields["impulses"], fields["impulses_error"] = None, str(e)
    if PASS_IN_MEASURE and platform != "aircraft" and not light:
        # a microphone that rides with an aircraft hears its own machinery without Doppler: no pass is read there
        try:
            fields["passes"] = passes(x)
        except Exception as e:                      # the rest stands without it
            fields["passes"], fields["passes_error"] = None, str(e)
    try:
        # a multirotor's combs that a passing aircraft's Doppler-shifted tones explain are that aircraft's
        drones_vs_passes(fields.get("drones"), fields.get("passes"))
    except Exception as e:
        fields["drones_vs_passes_error"] = str(e)
    if rpm:
        fields["shaft"] = dict(rpm=rpm, orders_db=shaft_orders(x, rpm))
    fields["lookalikes"] = lookalike_entries(fields, rate)
    try:
        fields["edge"] = band_edge(path, info, t0, min(span, EDGE_S))
    except Exception as e:                          # the lines stand without it
        fields["edge"], fields["edge_error"] = None, str(e)
    try:                                            # the bottom of the band, as `edge` is its top (round 5, `phone`)
        if not light:
            fields["low_cut_hz"] = round(float(low_cut(x)), 1)
    except Exception as e:                          # the lines stand without it
        fields["low_cut_hz"], fields["low_cut_error"] = None, str(e)
    try:
        if not light:
            fields["marks"] = chunk_marks(path, info, t0, span, fields.get("timing"))
    except Exception as e:                          # the lines stand without it
        fields["marks"], fields["marks_error"] = None, str(e)
    try:                                            # the two channels (IDEAS Ac30): read last, from the fields above
        if not light:
            fields["channels"] = channels(path, info, t0, span, fields)
    except Exception as e:                          # the rest stands without it
        fields["channels"], fields["channels_error"] = None, str(e)
    if rate is None:
        needs.append("the video's frame rate (--fps) to fold the heard rhythms into the beat band")
    if used and res and res > 1.0 / WIN_S + 1e-6:
        fields["short"] = True
    fields["finding"] = finding(fields)
    if passes_said(fields.get("passes")):
        fields["finding"] += " " + passes_said(fields["passes"])
    if out is not None and ls:
        try:
            files.append(figure(x, fields, f"{out}_audio.png"))
        except Exception as e:                      # a figure is never worth a failed measurement
            fields["figure_error"] = str(e)
    return Found("audio", {"Sound": fields["finding"]}, fields, no_power=no_power, needs=needs, files=files)


def finding(fields):
    """One paragraph: what the sound says, from the fields."""
    fam = fields.get("families") or {}
    ls = fields.get("lines") or []
    if not ls:
        ms = marks_said(fields.get("marks"))
        ds = drones_said(fields.get("drones"))       # a multirotor's tones wander: it is heard with no steady line
        return (f"Sound ({fields.get('peak_dbfs')} dBFS peak), but no steady tone {EXCESS_DB:g} dB over the noise "
                f"in half the {fields.get('windows')} windows." + (" " + edge_said(fields["edge"]) if fields.get("edge") else "")
                + (" " + low_cut_said(fields.get("low_cut_hz")) if low_cut_said(fields.get("low_cut_hz")) else "")
                + (" " + ms if ms else "") + (" " + ds if ds else "")
                + (" " + channels_said(fields.get("channels")) if channels_said(fields.get("channels")) else ""))
    say = [f"{len(ls)} steady tone{'s' if len(ls) != 1 else ''}."]
    for c in fam.get("codec", []):
        say.append(f"{len(c['members'])} are the codec's ({c['what']}, multiples of {c['frame_hz']:g} Hz)"
                   + ("" if c["this_files_rate"] else " -- not this file's rate: an earlier encode") + ".")
    for c in fam.get("codec_cross", []):
        say.append(f"{len(c['members'])} more are products of an earlier encode ({c['what'].split(',')[0]}, "
                   f"{c['frame_hz']:g} Hz) mixed with this one's frames: the file was encoded at least twice.")
    if fam.get("frame"):
        fr = fam["frame"]
        txt = f"The video's frame rate is heard ({fr.get('hz', fr['fps']):.4f} Hz" + (", NTSC's 30/1.001" if fr.get("ntsc") else "")
        if fr.get("field_hz"):
            txt += (f"; with its field rate, {fr['field_hz']:.3f} Hz: video sync buzz, which a 4-s window cannot tell "
                    "from 60-Hz mains")
        say.append(txt + f"; {len(fr['members'])} lines of its comb).")
    platform = fields.get("platform")
    aircraft = platform == "aircraft"
    supply = SUPPLY.get(platform) or SUPPLY[None]
    if fam.get("bus"):
        b = fam["bus"]
        if aircraft:
            say.append(f"An aircraft's 400-Hz power, at {b['f0_hz']:.3f} Hz: the clip plays at {b['speed_range'][0]:.3f}-"
                       f"{b['speed_range'][1]:.3f} of real speed (the bus's steady-state range).")
        else:
            say.append(f"{supply[0].upper()}{supply[1:]}, at {b['f0_hz']:.3f} Hz. Only an aircraft's bus is held to "
                       f"{BUS_RANGE[0]:g}-{BUS_RANGE[1]:g} Hz, so this gives the clip's speed ({b['speed_range'][0]:.3f}-"
                       f"{b['speed_range'][1]:.3f} of real) only if it is one; an inverter's or a generator's rate is no clock.")
        r = b.get("refined") or {}
        if r.get("pulldown_if"):
            say.append(f"It sits at 400/1.001 ({r['ppm_from_pulldown']:+d} ppm): either the supply runs there, or a 400.000-Hz "
                       "supply is heard 0.1 % slow, as an NTSC pull-down (30 to 29.97 frames a second) slows a sound track.")
        if r.get("second"):
            sc = r["second"]
            say.append(f"A second 400-Hz supply, at {sc['f0_hz']:.3f} Hz (x{', x'.join(map(str, sc['ks']))}): two generators "
                       "on separate buses, heard apart only in the whole record.")
    if fam.get("bus_possible"):
        b = fam["bus_possible"]
        say.append(f"Lines at x{', x'.join(str(m['k']) for m in b['members'] if not m['shared'])} of {b['f0_hz']:.3f} Hz may be "
                   f"{supply}, but {b['why']}: possible, not shown.")
    if fam.get("mains"):
        m = fam["mains"]
        say.append((f"{m['nominal_hz']:g}-Hz mains, at {m['f0_hz']:.3f} Hz: recorded or copied on ground power; the "
                    f"clip plays at {m['speed_range'][0]:.4f}-{m['speed_range'][1]:.4f} of real speed."
                    if m.get("grid", True) else
                    f"A {m['nominal_hz']:g}-Hz power hum at {m['f0_hz']:.3f} Hz ({100 * (m['f0_hz'] / m['nominal_hz'] - 1):+.2f} %, "
                    f"x{', x'.join(str(q['k']) for q in m['members'])}): further off than a grid strays, so a local supply (a "
                    "generator, an inverter, a ship's power) or a copy retimed by that much.")
                   + (" At 59.94 Hz it may instead be an NTSC chain's field rate (the file has no video to tell)."
                      if m.get("field_rate_if") else "")
                   + ({"high lines": f" (Found by its lines at x{', x'.join(str(q['k']) for q in m['members'] if q.get('hz'))} alone: "
                                       "its lowest harmonics are under the noise.)",
                       "comb": f" (Found by its comb summed over the whole record, z {(m.get('search_z') or 0):.0f}, not by single lines.)",
                       "line and comb": f" (Found by one line, at x{', x'.join(str(k) for k in (m.get('line_k') or []))}, with its comb summed "
                                        f"over the whole record, z {(m.get('search_z') or 0):.0f}.)",
                       "coherence": f" (Found by its harmonics wandering together through the record, z {(m.get('search_z') or 0):.0f}, "
                                    f"not by single lines.)"}.get(m.get("how", "comb"), "") if m.get("weak") else ""))
    for sb in fam.get("sidebands", []):
        say.append(f"Lines at {sb['hz'][0]:.2f} and {sb['hz'][1]:.2f} Hz are sidebands of {sb['of']} (x{sb['k']}, "
                   f"-+{sb['offset_hz']:.2f} Hz): the hum modulated at {sb['offset_hz']:.2f} Hz, as by a tape transport.")
    if fam.get("hum"):
        h = fam["hum"]
        say.append(f"Mains hum near {h['nominal_hz']:g} Hz ({h['hz']:.2f} Hz, wandering +-{h['hz_sd']:.2f} Hz): recorded or "
                   "copied on ground power through a tape or disc transport, whose wow it carries -- no clock.")
    for c in fam.get("clocks", []):
        say.append(clock_said(c))
    for g in fam.get("framed", []):
        say.append(f"{len(g['members'])} lines are {g['of']} heard through the video's frame rate: its harmonics with "
                   f"sidebands at +-1 to +-{FRAMED_J} x {g['frame_hz']:.3f} Hz (by chance, so many would fall there "
                   + ("less than once in ten thousand" if g["chance"] < 1e-4 else f"with a chance of {g['chance']:.0e}")
                   + "): a signal repeated, or gated, once a frame.")
    # series that are all members of one denser comb are said once, as that comb (a machine idling beside a microphone:
    # five "series" on 30.6, 53.5, 68.8, 84.1 and 130.0 Hz, all on 7.64 Hz)
    combs = {}
    for s in fam.get("series", []):
        if s.get("denser") and not s.get("clock"):
            combs.setdefault(round(s["denser"]["g"], 2), []).append(s)
    for g, ss in combs.items():
        d = max((s["denser"] for s in ss), key=lambda d: d["lines"])
        on = ", ".join(f"{s['f0_hz']:.2f}" for s in sorted(ss, key=lambda s: s["f0_hz"]))
        say.append(f"A dense comb on {d['g']:.3f} Hz ({d['lines']} lines{' -- its fundamental under the band, heard from its multiples' if d['g'] < BAND[0] else ''}): "
                   f"something turning at {d['g']:.2f} Hz or a multiple of it (an engine, a gearbox, a fan). "
                   f"The harmonic series on {on} Hz are members of it, every few of its lines, and are read as it, "
                   "not on their own: none is a propeller's blade-pass.")
    for s in fam.get("series", []):
        if s.get("clock") or s.get("denser"):
            continue                                # said with the clocks, or with its comb
        p = s["propeller"]
        head = f"A harmonic series on {s['f0_hz']:.2f} Hz (x{', x'.join(str(m['k']) for m in s['members'])})"
        if s.get("odd_only"):
            say.append(head + ": odd harmonics only, the mark of a square or switched electrical waveform (a tone, an "
                       "inverter), not of a rotating machine.")
            continue
        if s.get("mains_if"):
            mi = s["mains_if"]
            head += (f" -- {100 * (mi['speed'] - 1):+.1f}% from {mi['nominal_hz']:g} Hz: if it is the mains, the record plays "
                     f"at {mi['speed']:.3f} of real speed")
        if p is None:
            say.append(head + ": its tones wander, so it is neither a governed propeller nor a supply.")
            continue
        blades = ", ".join(f"{a['blades']} blades at {a['rpm']:.0f} rpm" for a in p["allows"] if a["blades"] in (3, 4, 6))
        if aircraft:
            txt = head + f": something turning steadily (a propeller, rotor, fan or pump); as a propeller, {blades} or others -- the series alone cannot say which."
        else:                                       # an engine first: a boat's or a vehicle's own, most likely
            txt = (head + f": a steady periodic sound ({TURNING.get(platform) or TURNING[None]}); as a four-stroke engine's "
                   f"firing, {engine_said(s.get('engine') or engine_speeds(s['f0_hz']))}; as a propeller, {blades} or others -- the "
                   "series alone cannot say which.")
        for m in p["matches_in_flight"]:
            if m.get("identified"):                 # its second tone names the airframe, whatever the platform was said to be
                txt += (f" In flight it is {m['airframe']}: {m['blade_pass_hz']:g} Hz expected, {100 * m['off']:+.1f}%.")
                txt += _companion_said(m.get("companion"))
            elif m.get("in_denser_comb"):
                txt += (f" It sits at the blade-pass of {m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz), but it is "
                        f"every {s['denser']['m']}th member of a denser comb on {s['denser']['g']:g} Hz ({s['denser']['lines']} "
                        "lines): something turning slower, not that propeller. Not identified.")
            elif m.get("on_slower_comb"):
                txt += (f" It sits at the blade-pass of {m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz), with a "
                        "line where that airframe's second tone would be, but" + _slower_comb_said(m) + " Not identified.")
            elif m.get("tone_on_other_comb"):
                txt += (f" It sits at the blade-pass of {m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz), and a "
                        "line stands where that airframe's second tone would be" + _other_comb_said(m) + " Not identified.")
            elif m.get("no_fundamental"):
                txt += (f" It sits at the blade-pass of {m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz), but its "
                        "fundamental is not heard, as a propeller's is in its own cabin: not identified.")
            elif m.get("off_flight_range") and (m.get("companion") or {}).get("found_hz"):
                txt += (f" It is near the blade-pass of {m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz, "
                        f"{100 * m['off']:+.1f}%), and a line stands where that airframe's second tone would be, but "
                        + _off_flight_said(m) + " Not identified.")
            elif m.get("contended_by"):
                txt += (f" It sits at the blade-pass of {m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz) with a "
                        "line where that airframe's second tone would be, and at the blade-pass of "
                        f"{' and of '.join(q.split(' with ')[0] for q in m['contended_by'])} with a line where that one's "
                        "would be: one comb is one aircraft's, and two second tones name neither. Not identified.")
            elif (m.get("companion") or {}).get("heard_alone_hz"):
                txt += (f" It matches the blade-pass in flight of {m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz, "
                        f"{100 * m['off']:+.1f}%), but not identified: one of the two tones its name needs is missing."
                        + _companion_said(m.get("companion")))
            elif aircraft or platform is None:
                txt += (f" It matches the blade-pass in flight of {m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz, "
                        f"{100 * m['off']:+.1f}%), but not identified: that airframe's second tone is not heard, and other "
                        "airframes share a blade-pass (an MQ-9 heard from the ground hums at 67-76 Hz, its second tone at "
                        "9.00 x)." + _companion_said(m.get("companion")))
        for g in p["within_ground_range_of"] if (aircraft or platform is None) else []:
            if not any(m["airframe"] == g["airframe"] for m in p["matches_in_flight"]):
                txt += (f" On the ground it could also be {g['airframe'].split(' with ')[0]} "
                        f"(measured {g['measured_ground_hz'][0]:g}-{g['measured_ground_hz'][1]:g} Hz there): "
                        "a phase of flight decides.")
        if s.get("held"):
            cb = s["comb"]
            txt += (f" At full resolution its {cb['over']} harmonics over {CRYSTAL_HZ:g} Hz hold as a crystal holds them "
                    f"(median {100 * cb['concentration']:.0f} % of their power in one tone's width): a synchrophased "
                    "propeller holds as steadily, so this does not say electronic.")
        say.append(txt)
    for m in fam.get("near", []):
        if m.get("off_flight_range") and (m.get("companion") or {}).get("found_hz") and not m.get("tone_on_other_comb"):
            say.append(f"A steady line at {m['hz']:.2f} Hz is {100 * m['off']:+.1f}% from the blade-pass in flight of "
                       f"{m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz), and a line stands where that "
                       "airframe's second tone would be, but " + _off_flight_said(m) + " No reading.")
            continue
        if m.get("on_slower_comb"):
            say.append(f"A steady line at {m['hz']:.2f} Hz is {100 * m['off']:+.1f}% from the blade-pass in flight of "
                       f"{m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz), with a line where that airframe's "
                       "second tone would be, but" + _slower_comb_said(m) + " No reading.")
            continue
        if m.get("tone_on_other_comb"):
            say.append(f"A steady line at {m['hz']:.2f} Hz is {100 * m['off']:+.1f}% from the blade-pass in flight of "
                       f"{m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz), and a line stands where that "
                       "airframe's second tone would be" + _other_comb_said(m) + " No reading.")
            continue
        if m.get("contended_by"):
            say.append(f"A steady line at {m['hz']:.2f} Hz is {100 * m['off']:+.1f}% from the blade-pass in flight of "
                       f"{m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz), with a line where that airframe's "
                       "second tone would be -- and another where the second tone of "
                       f"{' and of '.join(q.split(' with ')[0] for q in m['contended_by'])} would be, whose blade-pass it "
                       "also fits: two second tones name neither. No reading.")
            continue
        say.append(f"A steady line at {m['hz']:.2f} Hz is {100 * m['off']:+.1f}% from the blade-pass in flight of "
                   f"{m['airframe'].split(' with ')[0]} ({m['blade_pass_hz']:g} Hz), but alone, without that airframe's "
                   "second tone: no reading.")
    for m in fam.get("single", []):
        txt = (f"A single steady line at {m['hz']:.2f} Hz, {100 * m['off']:+.1f}% from the blade-pass in flight of "
               f"{m['airframe']} ({m['blade_pass_hz']:g} Hz), with its harmonics too weak to hear; it is read as that "
               "airframe because its second tone is there too." + _companion_said(m.get("companion")))
        others = [g for g in m["within_ground_range_of"] if g["airframe"] != m["airframe"]]
        if others:
            txt += (f" On the ground it could also be {others[0]['airframe'].split(' with ')[0]}: a phase of flight decides.")
        say.append(txt)
    nb = fam.get("not_bus")
    if nb:
        at_ = ", ".join("%.2f" % m_["hz"] for m_ in nb["members"])
        say.append(f"The lines at {at_} Hz would make a 400-Hz supply on "
                   f"{nb['f0_hz']:.2f} Hz, but they are members of a denser comb on {nb['comb']['g']:.3f} Hz holding "
                   f"{nb['comb']['lines']} of the lines (by accident {nb['comb']['chance']:.1g}): that comb's, not a supply.")
    other = [L for L in ls if L["is"] is None]
    if other:
        say.append("Unexplained: " + ", ".join(f"{L['hz']:.2f} Hz" for L in other[:6]) + (" ..." if len(other) > 6 else "") + ".")
    if fields.get("edge"):
        e = edge_said(fields["edge"])
        if e:
            say.append(e)
    lc = low_cut_said(fields.get("low_cut_hz"))
    if lc:
        say.append(lc)
    if fields.get("timing"):
        say.append(timing_said(fields["timing"]))
    ms = marks_said(fields.get("marks"))
    if ms:
        say.append(ms)
    cs = channels_said(fields.get("channels"))
    if cs:
        say.append(cs)
    if fields.get("impulses"):
        say.append(impulses_said(fields["impulses"], fields.get("platform")))
    for q in (fam.get("searched") or []):
        if q["identified"] and q.get("evidence") == "in step":
            st = q["in_step"]
            say.append(f"{q['airframe'].split(' with ')[0]}, by its second tone followed through the whole record in step "
                       f"with the blade-pass ({st['f0_hz']:.2f} Hz, from {len(st['members'])} of its harmonics): at "
                       f"{st['ratio_heard']:.3f} times the blade-pass ({st['tone_hz']:.1f} Hz) it stands {st['height_db']:.0f} dB "
                       f"over the orders beside it in {st['block_s']:g}-s blocks, {st['gain_db']:.0f} dB higher than read without "
                       f"following; a tone that did not keep step would have lost {-st['loss_db']:.0f} dB.")
        elif q["identified"] and q.get("evidence") == "together":
            tg = q["together"]
            say.append(f"{q['airframe'].split(' with ')[0]}, by {tg['standing']} of {tg['of']} of its geared tones standing "
                       f"together at one rotor speed (blade-pass {tg['f0_hz']:.2f} Hz): "
                       + ", ".join(f"{t['hz']:.1f}" for t in tg["tones"]) + " Hz"
                       + (f"; its comb summed there stands {tg['comb_z']:.0f} times the record's own spread."
                          if tg["comb_z"] >= SEARCH_Z else "; its comb is not heard there."))
        elif q["identified"] and q.get("evidence") == "summed":
            sm = q["summed"]
            say.append(f"{q['airframe'].split(' with ')[0]}, by its geared tones added up at its comb's rotor speed "
                       f"(blade-pass {sm['f0_hz']:.2f} Hz): of {sm['sources']} looked for, {sm['clear']} stand higher than every "
                       f"place beside them, and the ranks of all {sm['sources']} together are as unlikely by chance as "
                       f"{sm['p']:.0e}.")
        elif q["identified"] and q.get("long_comb") and (q["z"] < SEARCH_Z or (q.get("first_z") is not None
                                                                           and q["first_z"] < SEARCH_TONE_Z)):
            # named by its long comb: the six-harmonic sum or the fundamental alone would not have carried it
            say.append(f"A targeted search finds {q['airframe'].split(' with ')[0]}: {q['long_stand'].replace('/', ' of ')} "
                       f"harmonics of {q['f0_hz']:.2f} Hz stand, to its {SEARCH_K_LONG}th, as the record's own spectrum beside "
                       f"them seldom does (chance {q['long_p']:.0e}"
                       + (", its fundamental not heard" if q.get("first_z") is not None and q["first_z"] < SEARCH_TONE_Z else "")
                       + f"); its second tone stands {q['tone_z']:.0f} times the spectrum's around it (weaker than a line in "
                       "each window).")
        elif q["identified"]:
            say.append(f"A targeted search finds {q['airframe'].split(' with ')[0]}: its comb summed at {q['f0_hz']:.2f} Hz "
                       f"stands {q['z']:.0f} times the record's own spread, its second tone {q['tone_z']:.0f} times the "
                       "spectrum's around it"
                       + (f", and the tone its name needs beside it ({q['partner']['hz']:.1f} Hz) {q['partner']['z']:.0f} times"
                          if (q.get("partner") or {}).get("stands") else "")
                       + " (weaker than a line in each window).")
    ds = drones_said(fields.get("drones"))
    if ds:
        say.append(ds)
    la = fields.get("lookalikes") or []
    if la:
        say.append(f"Folded through {fields['fps']:.5g} frames a second, these sit at "
                   + ", ".join(f"{d['hz']:.2f}" for d in la) + " Hz in the beat band.")
    if fields.get("short"):
        say.append(f"(Shorter than two {WIN_S:g}-s windows: read in three half-length ones, resolution "
                   f"{fields['resolution_hz']:.2f} Hz.)")
    return " ".join(say)


def _whose_hum(airframe):
    """"the propellers' hum", "the rotor's hum" or "the rotors' hum" (an Osprey's two), for `plainly`; an entry's own
    `hum` where its comb is not its main rotor's (the CH-53E's, its tail rotor's)."""
    a = next((a for a in PROPELLERS if a["name"] == airframe), {})
    return a.get("hum") or {"rotor": "rotor's hum", "proprotor": "rotors' hum"}.get(a.get("kind"), "propellers' hum")


def plain_name(airframe, which=0):
    """An airframe of the table, as the window names it: "a C-130 with four-bladed propellers" (which=1: its kinds)."""
    a = next((a for a in PROPELLERS if a["name"] == airframe), None)
    return a["plain"][which] if a and a.get("plain") else ("" if which else airframe.split(" with ")[0])


def _listed(values, most=8, unit=""):
    """1.2, 3.4 and 5.6 Hz; past `most`, the first ones and 'and more'."""
    v = list(values)
    if len(v) > most:
        return ", ".join(v[:most]) + f"{unit}, and more"
    return (", ".join(v[:-1]) + " and " + v[-1] if len(v) > 1 else v[0]) + unit


def plainly(fields):
    """What the sound says, for someone outside the field: (the headline, [a sentence each]). The window's words
    (its page of the sound, `sound_qt`), written from the same fields as `finding`, which stays the measurement's."""
    if not fields.get("audio_streams"):
        return "This video has no sound track.", []
    if fields.get("silent"):
        return ("This video's sound is silent: there is nothing to hear.",
                ["Nothing in it can say where, or on what, the video was recorded."])
    ls = fields.get("lines")
    if ls is None:
        return f"There is too little sound to read ({fields.get('read_s', 0):g} seconds).", []
    fam = fields.get("families") or {}
    series = fam.get("series", [])
    named = []                                         # (airframe, hum heard, its second tone)
    for s in series:
        for m in (s.get("propeller") or {}).get("matches_in_flight", []):
            c = m.get("companion") or {}
            if m.get("identified") and c.get("found_hz"):
                named.append((m["airframe"], s["f0_hz"], c))
    for m in fam.get("single", []):
        named.append((m["airframe"], m["hz"], m.get("companion") or {}))
    bus, mains, hum, sidebands = fam.get("bus"), fam.get("mains"), fam.get("hum"), fam.get("sidebands", [])
    turning = [s for s in series if s.get("propeller") and not s.get("odd_only") and not s.get("mains_if") and not s.get("clock")
               and not any(m.get("identified") for m in s["propeller"].get("matches_in_flight", []))]
    retimed = [s for s in series if s.get("mains_if")]
    clocks = fam.get("clocks", [])
    electronic = [c for c in clocks if c.get("kind") == "electronic"]
    other = [L for L in ls if L.get("is") is None]
    nothing = False
    platform = fields.get("platform")
    aircraft = platform == "aircraft"
    supply = {"boat": "a boat's inverter or generator", "car": "a vehicle's inverter or charger",
              "hand": "an inverter or charger near the microphone"}.get(
                  platform, "an aircraft's electrical power, or an inverter or generator on a boat or in a vehicle")
    # the targeted search's namings (round 2: most namings are its own), the lines' first
    found = [q for q in (fam.get("searched") or []) if q.get("identified") and q["airframe"] not in {n_[0] for n_ in named}]
    turning = [s for s in turning                       # a series the search named is not "something turning" as well
               if not any(q["airframe"] == m["airframe"] for q in found for m in s["propeller"].get("matches_in_flight", []))]
    if named:
        head = f"The sound names the aircraft: {plain_name(named[0][0])}, in flight."
    elif found:
        head = f"The sound names the aircraft: {plain_name(found[0]['airframe'])}, in flight."
    elif (fields.get("drones") or {}).get("multirotor"):
        head = ("The sound holds a small multirotor drone: two or more rotors turning at slightly different speeds "
                "that keep changing.")
    elif bus and mains and mains.get("grid", True):
        head = ("The sound was recorded on an aircraft, then copied on the ground." if aircraft else
                f"The sound holds a 400-cycle power hum ({supply}) under mains hum: copied on the ground, or both were near.")
    elif bus and mains:
        head = (("The sound was recorded on an aircraft, then copied on equipment whose power hum is not public power's: "
                 "a generator's of its own, or the copy runs at the wrong speed.") if aircraft else
                f"The sound holds a 400-cycle power hum ({supply}) and a hum off public power's: a generator's, or the "
                "copy runs at the wrong speed.")
    elif bus:
        head = ("The sound was recorded on an aircraft: it holds the hum of an aircraft's electrical power." if aircraft
                else f"The sound holds a 400-cycle power hum: {supply}.")
    elif mains and mains.get("grid", True):
        head = "The sound was recorded, or copied, on the ground: it holds the hum of mains power."
    elif mains:
        head = (f"The sound holds a power hum {100 * abs(mains['f0_hz'] / mains['nominal_hz'] - 1):.1f} % off public power's: "
                "either the power was a generator's of its own, or the recording plays at the wrong speed.")
    elif hum:
        head = "The sound holds a hum of mains power that wavers: it was copied through a tape or record player."
    elif sidebands:
        head = "The sound holds a hum that a tape machine's motor makes rise and fall: it was copied from tape."
    elif retimed:
        head = "The sound holds a hum close to mains power's: the recording may not play at its true speed."
    elif electronic:
        head = ("The sound holds the hum of electronics: tones locked to an electronic clock, as a digital circuit makes "
                "them, not to anything that turns.")
    elif turning:
        head = "Something turning at a steady speed is heard: " + {
            "aircraft": "a propeller, a rotor, a fan or a pump.", "boat": "on a boat, most likely its own engine.",
            "car": "in a vehicle, most likely its own engine.", "hand": "a fan, a pump or an engine nearby."}.get(
                platform, "a propeller, a rotor, a fan, a pump or an engine.")
    elif (fam.get("frame") or {}).get("field_hz"):
        head = "The sound has passed through video equipment: it holds the hum that video's own timing makes."
    elif fam.get("codec_cross") and not other:
        head = "The sound holds nothing of its own: only what saving it, twice, left behind."
    elif not ls:
        return ("There is sound, but no steady tone in it.",
                ["What is heard, such as voices, wind or noise, does not name a machine or a power supply."]
                + [q for q in [edge_plainly(fields.get("edge")), low_cut_plainly(fields.get("low_cut_hz")),
                               marks_plainly(fields.get("marks")), channels_plainly(fields.get("channels"))] if q])
    else:
        head, nothing = "There is sound, with steady tones in it, but they name nothing known.", True
    rest = []
    for airframe, hz, c in named:
        kinds = plain_name(airframe, 1)
        whose = _whose_hum(airframe)
        by = c.get("by_family")
        if by and len(by) == 2:
            rest.append(f"Three tones agree: the {whose} at {hz:.2f} Hz, and two more of this aircraft's tones, at "
                        f"{by[0]['found_hz']:.1f} and {by[1]['found_hz']:.1f} Hz. No one of them would be enough. So "
                        f"whatever recorded the sound was aboard such an aircraft, or close to one"
                        + (f" ({kinds})." if kinds else "."))
            continue
        if (c.get("partner") or {}).get("found_hz"):          # an entry named by two geared tones (a UH-1Y)
            rest.append(f"Three tones agree: the {whose} at {hz:.2f} Hz, and two more of this aircraft's tones, at "
                        f"{c['found_hz']:.1f} and {c['partner']['found_hz']:.1f} Hz. No one of them would be enough. So "
                        f"whatever recorded the sound was aboard such an aircraft, or close to one"
                        + (f" ({kinds})." if kinds else "."))
            continue
        rest.append(f"Two tones agree: the {whose} at {hz:.2f} Hz, and a second tone at {c['ratio_heard']:.3f} "
                    f"times that ({c['found_hz']:.1f} Hz). Either alone would not be enough. So whatever recorded the "
                    f"sound was aboard such an aircraft, or close to one" + (f" ({kinds})." if kinds else "."))
    for q in found:
        whose = _whose_hum(q["airframe"])
        kinds = plain_name(q["airframe"], 1)
        aboard = ("So whatever recorded the sound was aboard such an aircraft, or close to one"
                  + (f" ({kinds})." if kinds else "."))
        if q.get("evidence") == "in step":
            st = q["in_step"]
            rest.append(f"The {whose} is heard at {st['f0_hz']:.2f} Hz and its multiples, and its pitch wanders a little. A "
                        f"second tone wanders with it, staying at {st['ratio_heard']:.2f} times the hum "
                        f"({st['tone_hz']:.0f} Hz). A tone from another source would not keep step. "
                        + (f"Another of this aircraft's tones is heard too, at {q['partner']['hz']:.0f} Hz. "
                           if (q.get("partner") or {}).get("stands") else "") + aboard)
        elif q.get("evidence") == "together":
            tg = q["together"]
            count = ("Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine")[min(max(tg["standing"], 2), 9) - 2]
            rest.append(f"{count} tones that this aircraft's shafts and gears make are heard together. Each is at "
                        f"the pitch that one rotor speed gives (the {whose} at {tg['f0_hz']:.2f} Hz). No one of them would "
                        "be enough. " + aboard)
        elif q.get("evidence") == "summed":
            rest.append(f"The {whose} is heard at {q['f0_hz']:.2f} Hz and its multiples. Tones that this aircraft's shafts "
                        "and gears make are heard with it, each at the pitch that rotor speed gives. Most are too faint to "
                        "stand out alone. Added up, they are there. " + aboard)
        else:
            by = q.get("tone_family")
            second = (f"So are two more of its tones, at {by[0]['hz']:.0f} and {by[1]['hz']:.0f} Hz."
                      if by and len(by) == 2 and all(m["z"] >= SEARCH_TONE_Z for m in by) and q["tone_z"] < SEARCH_TONE_Z else
                      f"So are two more of its tones, at {q['tone_hz']:.0f} and {q['partner']['hz']:.0f} Hz."
                      if (q.get("partner") or {}).get("stands") else
                      f"So is a second tone, at {q['tone_hz'] / q['f0_hz']:.2f} times that ({q['tone_hz']:.0f} Hz).")
            rest.append(f"The {whose} is too faint for any one tone to stand out. Added up over the whole recording it is "
                        f"there, at {q['f0_hz']:.2f} Hz and its multiples. {second} Either alone would not be enough. "
                        + aboard)
    if bus:
        lo, hi = bus["speed_range"]
        rest.append(f"An aircraft's electrical power hums at 400 Hz, and is held between {BUS_RANGE[0]:g} and "
                    f"{BUS_RANGE[1]:g} Hz. Here it is at {bus['f0_hz']:.2f} Hz: the video plays at its true speed, give or "
                    f"take {100 * (hi - lo) / 2:.1f} %." if aircraft else
                    f"A 400-cycle power hum is heard at {bus['f0_hz']:.2f} Hz: {supply}. Only an aircraft's power is held "
                    "close to 400, so this says nothing sure about the video's speed.")
        r = bus.get("refined") or {}
        if r.get("pulldown_if"):
            rest.append("That is 400 slowed by exactly one part in a thousand, the change made when video moves from 30 to "
                        "29.97 frames a second. So either the power ran at that, or the video plays a tenth of a percent slow.")
        if r.get("second"):
            rest.append(f"A second power hum is heard, at {r['second']['f0_hz']:.2f} Hz: two generators, each on its own line.")
    if fam.get("bus_possible"):
        rest.append(f"Some tones fit an aircraft's electrical power, at {fam['bus_possible']['f0_hz']:.2f} Hz, but others it "
                    "would need sit where the video's own hum is, so it is possible, not certain.")
    if mains:
        lo, hi = mains["speed_range"]
        rest.append(f"Mains power hums at {mains['nominal_hz']:g} Hz. Here it is at {mains['f0_hz']:.3f} Hz: the video "
                    f"plays at {100 * lo:.2f} to {100 * hi:.2f} % of its true speed." if mains.get("grid", True) else
                    f"A power hum is heard at {mains['f0_hz']:.2f} Hz, {100 * abs(mains['f0_hz'] / mains['nominal_hz'] - 1):.1f} % "
                    f"{'above' if mains['f0_hz'] > mains['nominal_hz'] else 'below'} {mains['nominal_hz']:g}: further off than "
                    "public power ever runs, so it is a local generator's (a ship's, say) or the recording was sped or slowed.")
        if mains.get("field_rate_if"):
            rest.append("It could also be the hum of video's own timing, 59.94 a second, which sits right beside mains power's.")
    if fam.get("frame"):
        fr = fam["frame"]
        rate = fr.get("hz") or fields.get("fps") or fr["fps"]
        rest.append(f"The video's own rate of {rate:.4g} frames a second is heard in the sound: video equipment hums at "
                    "it, so the sound has passed through some."
                    + (f" So is twice that, {fr['field_hz']:.2f} a second: that hum is video's timing, not mains power, though "
                       "it sits close to it." if fr.get("field_hz") else ""))
    dp = drones_plainly(fields.get("drones"))
    if dp:
        rest.append(dp)
    for c in clocks:
        rest.append(clock_plainly(c))
    ep = edge_plainly(fields.get("edge"))
    if ep:
        rest.append(ep)
    lp = low_cut_plainly(fields.get("low_cut_hz"))
    if lp:
        rest.append(lp)
    tp = timing_plainly(fields.get("timing"))
    if tp:
        rest.append(tp)
    mp = marks_plainly(fields.get("marks"))
    if mp:
        rest.append(mp)
    cp = channels_plainly(fields.get("channels"))
    if cp:
        rest.append(cp)
    ip = impulses_plainly(fields.get("impulses"), fields.get("platform"))
    if ip:
        rest.append(ip)
    for sb in sidebands:
        rest.append(f"The hum rises and falls {sb['offset_hz']:.2f} times a second, as the motor of a tape machine makes "
                    "it do.")
    if hum:
        rest.append(f"Mains hum near {hum['nominal_hz']:g} Hz ({hum['hz']:.2f} Hz) wavers by {hum['hz_sd']:.2f} Hz, as "
                    "a tape or record player makes it waver, so it cannot say how fast the video plays.")
    for s in retimed:
        mi = s["mains_if"]
        rest.append(f"A hum at {s['f0_hz']:.2f} Hz is {100 * (mi['speed'] - 1):+.1f} % from {mi['nominal_hz']:g} Hz: "
                    f"if it is mains hum, the recording plays at {100 * mi['speed']:.1f} % of its true speed.")
    if turning:
        rest.append(("Something turns at a steady speed: a tone at " if len(turning) == 1 else
                     "Things turn at steady speeds: tones at ")
                    + _listed([f"{s['f0_hz']:.2f}" for s in turning], unit=" Hz")
                    + (" and its multiples." if len(turning) == 1 else ", each with its multiples."))
        for s in turning:
            if s.get("held"):
                rest.append(f"The tones on {s['f0_hz']:.2f} Hz hold their pitch as steadily as an electronic clock's. Propellers "
                            "kept in step with each other hold that steadily too, so this does not say which it is.")
            if platform in ("boat", "car"):
                e = s.get("engine") or engine_speeds(s["f0_hz"])
                rest.append(f"On a {'boat' if platform == 'boat' else 'vehicle'} the tone at {s['f0_hz']:.2f} Hz is most likely its "
                            "own engine: " + ", ".join(f"{q['cylinders']} cylinders at {q['rpm']:.0f} rpm" for q in e["four_stroke"]
                                                       if q["cylinders"] in (4, 6, 8))
                            + " would all make it (the sound cannot tell how many), or its shaft.")
            for m in s["propeller"].get("matches_in_flight", []) if (aircraft or platform is None) else []:
                if any(q["airframe"] == m["airframe"] for q in found):      # the search named it: said above
                    continue
                if m.get("on_slower_comb"):
                    rest.append(f"The tone at {s['f0_hz']:.2f} Hz is where {plain_name(m['airframe'])} hums in flight, but it "
                                "is one of a long run of evenly spaced tones from something turning more slowly. So no "
                                "aircraft is named.")
                    continue
                rest.append(f"The tone at {s['f0_hz']:.2f} Hz is where {plain_name(m['airframe'])} hums in flight, but "
                            "the second tone that would name it is not heard, and other aircraft hum there too: an MQ-9 "
                            "drone, heard from the ground, hums at 67 to 76 Hz. So no aircraft is named.")
    for s in series:
        if s.get("odd_only"):
            rest.append(f"An electrical tone at {s['f0_hz']:.2f} Hz (only its odd multiples), such as a warning tone or "
                        "a power converter: not a turning machine.")
        elif s.get("propeller") is None and not s.get("mains_if") and not s.get("clock"):
            rest.append(f"Tones at {s['f0_hz']:.2f} Hz and its multiples wander: neither a power supply nor a machine "
                        "held at one speed.")
    for m in fam.get("near", []):
        if m.get("on_slower_comb"):
            rest.append(f"A steady tone at {m['hz']:.2f} Hz is close to where {plain_name(m['airframe'])} hums, but it is "
                        "one of a long run of evenly spaced tones from something turning more slowly: it does not name it.")
            continue
        rest.append(f"A steady tone at {m['hz']:.2f} Hz is close to where {plain_name(m['airframe'])} hums, but it is "
                    "alone: not enough to name it.")
    if fam.get("codec"):
        rest.append("Some tones are left by saving the sound in a compressed form, not by anything that was recorded.")
    if fam.get("codec_cross"):
        rest.append("Some come from an earlier saving, at another rate: the sound was saved at least twice.")
    if other:
        rest.append(("They are at " if nothing else "Tones that name nothing known: ")
                    + _listed([f"{L['hz']:.1f}" for L in other], 6, " Hz") + ".")
    la = fields.get("lookalikes") or []
    if la:
        rest.append(f"At this video's {fields['fps']:.4g} frames a second, these tones would look like a steady flicker "
                    f"of the object's brightness at {_listed([format(d['hz'], '.2f') for d in la], unit=' times a second')}. "
                    "A flicker at one of those rates may come from the same machine, not from wings.")
    if fields.get("read_part"):
        rest.append(f"Only the first {fields['read_s']:g} seconds of the sound were read, of {fields['duration_s']:.0f}.")
    return head, rest


def clock_plainly(c):
    """A clock family, in plain words (for `plainly`)."""
    cb = c.get("comb") or {}
    n, top = cb.get("members", len(c["members"])), cb.get("top_hz", max(m["hz"] for m in c["members"]))
    kind = c.get("kind") or "steady"
    lead = f"Tones at {c['f0_hz']:.2f} Hz and its multiples, {n} of them up to {top:.0f} Hz,"
    if kind == "video":
        return lead + " come from the video's own timing: video equipment hums at it."
    if kind == "power":
        return lead + f" are locked to the electrical power ({c['related'][0]['said']}): something on that power hums at it."
    if kind == "electronic":
        why = {"no_low": "the lowest of them are missing, as in the hum a digital circuit makes",
               "odd_only": "only every other one is there, as in a square wave",
               "long": "they run on to very high pitches, each as sharp as a pure tone",
               "round": "the rate is a round number divided down, as a digital clock's is",
               "locked": "they are locked to another clock in the sound"}
        txt = (lead + " keep their pitch as an electronic clock does, and " + "; ".join(why[m] for m in c["signs"] if m in why)
               + ". A propeller's or a rotor's tones would wander more than these.")
    else:
        txt = (lead + " hold their pitch as steadily as an electronic clock does. Propellers kept in step with each other "
               "hold that steadily too, so this alone does not say which it is.")
    nm = c.get("named")
    if nm and nm["chance"] <= ROUND_CHANCE:
        txt += f" {c['f0_hz']:.2f} Hz is {nm['fraction']}: one beat every {nm['period_ms']:g} thousandths of a second."
    return txt


def _ordinal(k):
    """21 -> '21st'."""
    return f"{k}{'th' if 10 <= k % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(k % 10, 'th')}"


def _slower_comb_said(m):
    """A blade-pass that is a member of a slower comb (`_slower_comb`), said (after "... but")."""
    o = m["on_slower_comb"]
    return (f" it is the {_ordinal(o['k'])} member of a slower comb on {o['f0_hz']:.2f} Hz that stands member by member in "
            f"the record's mean spectrum ({o['stand']} members to its 24th): something turning slower, not that propeller.")


def _other_comb_said(m):
    """A second tone that is another comb's member, said (after "a line stands where that airframe's second tone would be")."""
    o, c = m["tone_on_other_comb"], m.get("companion") or {}
    return (f" ({c.get('found_hz', 0):.2f} Hz), but that line is the {_ordinal(o['k'])} harmonic of the record's own "
            f"{'series' if o['kind'] == 'series' else 'clock'} on {o['f0_hz']:.2f} Hz, {abs(o['off_hz']):.2f} Hz from its place: "
            "that comb's, not the airframe's.")


def _off_flight_said(m):
    """Why a comb near an airframe's blade-pass, its second tone heard, is not that airframe in flight: its range there."""
    a = next((q for q in PROPELLERS if q["name"] == m["airframe"]), None)
    lo, hi = (a or {}).get("measured_flight_hz") or (m["blade_pass_hz"], m["blade_pass_hz"])
    return (f"that airframe's blade-pass in flight was measured at {lo:g}-{hi:g} Hz" if hi > lo else
            f"that airframe's blade-pass in flight was measured at {lo:g} Hz") + ", and this lies outside it."


def _companion_said(c):
    """The second tone, said."""
    if not c:
        return ""
    if c["found_hz"] is None and c.get("heard_alone_hz"):
        return (f" Its second tone is heard, at {c['heard_alone_hz']:.2f} Hz, but not the tone its name needs beside it "
                f"({c['partner']['what']}), near {c['partner']['expected_hz']:.1f} Hz.")
    if c["found_hz"] is None:
        return (f" Its second tone ({c['what']}) is not heard near {c['expected_hz']:.1f} Hz"
                + (f" (a peak there in {100 * c['share']:.0f}% of the windows, at {c['ratio_heard']:.3f} x)" if c.get("ratio_heard") else "")
                + ".")
    return (f" Its second tone is there: {c['found_hz']:.2f} Hz, {c['ratio_heard']:.3f} x the blade-pass "
            f"(measured {c['measured']})"
            + (f", in {100 * c['share']:.0f}% of the windows only, which the record's own rate of peaks there gives by chance "
               + ("less than once in a billion" if c["chance"] < 1e-9 else f"once in {1 / c['chance']:,.0f}") if c.get("by_chance") else "")
            + (f", through one passage of the record ({c['stretch']['held']} of {c['stretch']['windows']} windows in a row from "
               f"{HOP_S * c['stretch']['from_window']:.0f} s, with the comb)" if c.get("stretch") else "")
            + (f"; and the tone its name needs beside it, at {c['partner']['found_hz']:.2f} Hz, {c['partner']['ratio_heard']:.2f} x"
               if c.get("partner") and c["partner"].get("found_hz") else "")
            + ".")


MARKS = {"no_low": "its lowest harmonics missing while higher ones stand", "odd_only": "odd harmonics only, a square wave's",
         "long": "a long comb held to its high harmonics", "round": "a round clock divided down",
         "locked": "a small fraction of a clock already found"}


def clock_said(c):
    """A clock family, said (for `finding`)."""
    cb = c.get("comb") or {}
    n, top = cb.get("members", len(c["members"])), cb.get("top_hz", max(m["hz"] for m in c["members"]))
    head = f"A steady family on {c['f0_hz']:.4f} Hz ({n} lines to {top:.0f} Hz"
    if cb.get("concentration") is not None:
        head += f"; over {CRYSTAL_HZ:g} Hz {100 * cb['concentration']:.0f} % of their power in one tone's width"
    elif c.get("held_ppm") is not None:
        head += f"; over {CRYSTAL_HZ:g} Hz held to {c['held_ppm']:.0f} ppm across the windows"
    head += ")"
    kind = c.get("kind") or "steady"
    if kind == "video":
        txt = head + f": {c['related'][0]['said']}, the video's own timing."
    elif kind == "power":
        txt = head + f": locked to the power supply, at {c['related'][0]['said']}."
    elif kind == "electronic":
        txt = (head + ": an electronic clock, not a turning machine -- " + "; ".join(MARKS[m] for m in c["signs"] if m in MARKS)
               + " (a propeller's or a rotor's harmonics wander more, and are heard from the first).")
    else:
        txt = (head + ": held as a crystal holds it, but with nothing a turning machine could not do (a synchrophased "
               "propeller holds as steadily): an electronic clock or a machine, not decided.")
    nm = c.get("named")
    if nm:
        txt += (f" It fits {nm['fraction']} Hz" + (" slowed by 1.001" if nm["pulled_down"] else "")
                + f", a period of {nm['period_ms']:g} ms"
                + (f" (a fit this close comes by accident {100 * nm['chance']:.0f} % of the time, so the name is a guess)"
                   if nm["chance"] > ROUND_CHANCE else "") + ".")
    if (c.get("turning_if") or {}).get("propeller"):
        txt += " Read earlier as a harmonic series, something turning."
    return txt


def said(fields):
    """What `mcdonald audio` prints, from the fields."""
    out = []
    if fields.get("audio_streams"):
        a = fields["audio_streams"][0]
        out.append(f"sound: {a['codec']}, {a['sample_rate']} Hz, {a['channels']} ch"
                   + (f"; read {fields['read_s']:g} s" if fields.get("read_s") is not None else "")
                   + (f" ({fields['read_part']})" if fields.get("read_part") else "")
                   + (f"; peak {fields['peak_dbfs']} dBFS, mean {fields['mean_dbfs']} dBFS" if fields.get("peak_dbfs") is not None else ""))
    for L in fields.get("lines", [])[:16]:
        out.append(f"  {L['hz']:9.2f} Hz  +{L['excess_db']:4.1f} dB  in {L['windows']} of {fields['windows']} windows"
                   + (f", +-{L['hz_sd']:.2f} Hz" if L.get("hz_sd") is not None else "")
                   + ("" if L["steady"] else " (wanders)")
                   + (f"  -- {L['is']}" if L.get("is") else "")
                   + (f" (or {', '.join(L['also'])})" if L.get("also") else ""))
    if len(fields.get("lines", [])) > 16:
        out.append(f"  ... and {len(fields['lines']) - 16} more")
    sh = fields.get("shaft")
    if sh and sh.get("orders_db"):
        out.append(f"  shaft at {sh['rpm']:g} rpm, orders 1-{len(sh['orders_db'])} (dB): "
                   + " ".join(f"{i + 1}:{v:+.0f}" for i, v in enumerate(sh["orders_db"])))
    out.append(fields.get("finding", ""))
    return out


def figure(x, fields, path):
    """The mean excess spectrum up to just past the highest explained line, the lines marked by family. In the house style
    (figures.setup); the marks stop short of the top, where the legend sits clear of them."""
    from matplotlib.figure import Figure
    from . import figures as fg
    fg.setup()                                         # the house style; the figure itself is not pyplot's, so that
    ls = fields["lines"]                               # the window may draw it in a thread (no Qt canvas is made)
    fam = fields.get("families") or {}             # the second tone that named an airframe, which is not always a line
    named = [m for s in fam.get("series", []) for m in (s.get("propeller") or {}).get("matches_in_flight", [])
             if m.get("identified")] + list(fam.get("single", []))
    seconds = sorted({round(m["companion"]["found_hz"], 2) for m in named if (m.get("companion") or {}).get("found_hz")})
    top = min(BAND[1], max(200.0, 1.15 * max(L["hz"] for L in ls), 1.1 * max(seconds, default=0)))
    starts, w = windows(len(x))
    acc, n = None, 0
    for s in starts:
        seg = np.asarray(x[s:s + w], float)
        if np.max(np.abs(seg)) < 10 ** (SILENT_DBFS / 20):
            continue
        f, L, ex = excess(seg, FS, top)
        acc = ex if acc is None else acc + ex
        n += 1
    sel = (f >= BAND[0]) & (f <= top)
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(fg.FigureSize.NOTE, 3.6), layout="constrained")
    FigureCanvasAgg(fig)                               # an Agg canvas of its own: figures.clear measures text with its renderer
    ax = fig.subplots()
    y = (acc / n)[sel]
    ax.plot(f[sel], y, color=fg.BLUE, lw=1.6, zorder=3)
    kinds = [("series", "a harmonic series", fg.AMBER), ("power", "a supply (mains, 400-Hz bus)", fg.PURPLE),
             ("codec", "the video file's own frames", "0.5"), ("frame", "the video's frame rate", fg.CYAN),
             ("clock", "a steady family (an electronic clock)", "#1b7837")]
    def kind(L):
        lab = L.get("is") or ""
        return ("series" if lab.startswith("a harmonic") else
                "clock" if (lab.startswith("an electronic clock") or lab.startswith("a steady family")) else
                "power" if ("power" in lab or "mains" in lab) else "codec" if "frames at" in lab else
                "frame" if ("frame rate" in lab or "own timing" in lab) else None)
    marks = [(L["hz"], dict((a, c) for a, _, c in kinds)[kind(L)]) for L in ls if kind(L) is not None]
    used = {kind(L) for L in ls if kind(L) is not None}
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], color=c, lw=1.2, ls=(0, (4, 2)), label=lab) for a, lab, c in kinds if a in used]
    if seconds:
        handles.append(Line2D([], [], color=fg.RED, lw=1.2, ls=(0, (1, 1.5)), label="the second tone that names it"))
    ax.set_xlim(BAND[0], top)
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Louder than its\nsurroundings (dB)")
    if handles:                                        # the legend in a band over the spectrum; the marks stop under it
        fg.legend_above(ax, handles=handles, loc="upper center", ncol=2 if len(handles) > 1 else 1, inside_first=False)
    lo, hi = ax.get_ylim()
    mark = min(1.0, (float(np.nanmax(y)) - lo) / (hi - lo) + 0.04)
    for hz, col in marks:
        ax.axvline(hz, ymax=mark, color=col, lw=1.0, ls=(0, (4, 2)), zorder=1)
    for hz in seconds:
        ax.axvline(hz, ymax=mark, color=fg.RED, lw=1.2, ls=(0, (1, 1.5)), zorder=2)
    fg.save(fig, path)
    return path


# ---- CLI ----------------------------------------------------------------------------------------------
# ---- a source passing the microphone: speed and closest range from its Doppler curve ----------------------
SOUND_C = 343.0        # m/s: the speed of sound at 20 C; c = 331.3 + 0.606 T
FLY_FS = 4000          # Hz: the rate a pass is read at (its tones lie under 1 kHz)
FLY_WIN, FLY_HOP = 0.5, 0.05   # s: spectrogram window and hop for following a sweeping tone
FLY_STEP = 1.5         # Hz: a followed tone moves at most this far between frames
FLY_REL = 0.012        # a harmonic is looked for within this share of k x the tone (or of the fitted curve)
FLY_DB = 8.0           # dB over the frame's local median: a point of the track
FLY_GAP_S = 0.3        # s: a followed tone may fade this long (six frames) and be picked up again: near the closest
                       # point the ground's reflection puts nulls in it (the Lloyd's mirror); stopping at 0.25 s lost
                       # recessions, which the fit needs (checked against ADS-B on AeroSonicDB)
FLY_SCALE = 0.3        # Hz: the robust (soft-L1) loss's scale, on f / k
FLY_TURN_S = 1.0       # s: a curve that turns over (r0 / v) faster than this is not resolved by the 0.5-s window: r0 is
                       # then only an upper bound (Argyle: four fits at 0.04-0.21 s, all wrong; every good one 7.5 s or more)
FLY_RMS = 1.0          # Hz: a fit whose residual is larger does not follow one straight pass
FLY_BOUNDS = (5.0, 2e4)  # m: the fit's range bounds; a range at one of them is not measured


def doppler(t, f0, v, r0, tau0, c=SOUND_C):
    """The frequency heard at t from a source of rest frequency f0 passing at constant speed v on a straight line,
    closest (r0) at emission time tau0, in still air: f0 / (1 + (v/c) s/R), s = v (tau - tau0), R = sqrt(s^2 + r0^2),
    tau the emission time of what is heard at t = tau + R/c (solved in closed form). Ferguson (1992, JASA 92:1403)."""
    T = np.asarray(t, float) - tau0
    a = c * c - v * v
    u = (c * c * T - np.sqrt(np.maximum(c ** 4 * T * T - a * (c * c * T * T - r0 * r0), 0))) / a
    s_ = v * u
    return f0 / (1 + (v / c) * s_ / np.sqrt(s_ * s_ + r0 * r0))


def _fly_spectrogram(x, fs=FLY_FS):
    n = int(FLY_WIN * fs)
    N = 1 << int(np.ceil(np.log2(n * 8)))
    w = np.hanning(n)
    f = np.fft.rfftfreq(N, 1 / fs)
    T, S = [], []
    for s0 in range(0, len(x) - n + 1, int(FLY_HOP * fs)):
        T.append((s0 + n / 2) / fs)
        S.append(10 * np.log10(np.abs(np.fft.rfft(x[s0:s0 + n] * w, N)) ** 2 + 1e-20))
    return np.array(T), f, np.array(S)


def _refined(S, f, i, j):
    a, b, c = S[i, j - 1], S[i, j], S[i, j + 1]
    d = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) else 0.0
    return f[j] + np.clip(d, -0.5, 0.5) * (f[1] - f[0])


def _follow(T, f, S, lo, hi, ctx=40.0):
    """A sweeping tone followed by continuity: from the strongest point in [lo, hi], frame by frame either way, the
    strongest peak within FLY_STEP Hz of the last, until it is lost for FLY_GAP_S. [(t, hz)]."""
    cx = (f >= lo - ctx) & (f <= hi + ctx)
    E = S - np.median(S[:, cx], axis=1, keepdims=True)
    sel = np.flatnonzero((f >= lo) & (f <= hi))
    i0, j0 = np.unravel_index(np.argmax(E[:, sel]), (len(T), len(sel)))
    j0 = sel[j0]
    pts = {i0: j0}
    for step in (1, -1):
        j, miss, i = j0, 0, i0 + step
        while 0 <= i < len(T) and miss < int(round(FLY_GAP_S / FLY_HOP)):
            w = np.flatnonzero((np.abs(f - f[j]) <= FLY_STEP) & (f >= lo) & (f <= hi))
            jj = w[np.argmax(E[i, w])]
            if E[i, jj] >= FLY_DB:
                pts[i], j, miss = jj, jj, 0
            else:
                miss += 1
            i += step
    return [(T[i], _refined(S, f, i, j)) for i, j in sorted(pts.items()) if 0 < j < len(f) - 1]


def _near(T, f, S, centre, rel=FLY_REL, ctx=40.0, span=None):
    """[(t, hz)]: per frame (within `span`, if given), the strongest peak within rel of centre(t), FLY_DB over the
    local median."""
    out = []
    for i, t in enumerate(T):
        if span is not None and not span[0] <= t <= span[1]:
            continue
        c = centre(t)
        sel = np.flatnonzero(np.abs(f - c) <= rel * c)
        if not len(sel):
            continue
        j = sel[np.argmax(S[i, sel])]
        if 0 < j < len(f) - 1 and S[i, j] - np.median(S[i, np.abs(f - c) <= ctx]) >= FLY_DB:
            out.append((t, _refined(S, f, i, j)))
    return out


def _fly_fit(tracks, c, f0=None, start=None):
    """Robust least squares of `doppler` to [(k, [(t, hz)])] on hz / k: (f0, v, r0, tau0), f0 held if given."""
    from scipy.optimize import least_squares
    t = np.concatenate([[p[0] for p in tr] for _, tr in tracks])
    y = np.concatenate([[p[1] / k for p in tr] for k, tr in tracks])
    hi, lo = np.percentile(y, 95), np.percentile(y, 5)
    starts = [start] if start is not None else [[2 * hi * lo / (hi + lo), max(5.0, c * (hi - lo) / (hi + lo)), r, t[np.argmin(np.abs(y - (hi + lo) / 2))]]
                                                for r in (50, 150, 400, 1000, 2500)]
    lb, ub = [1.0, 1.0, 5.0, t.min() - 30], [1e4, 0.8 * c, 2e4, t.max() + 30]
    best = None
    for p0 in starts:
        p0 = [min(max(v, l + 1e-6), u - 1e-6) for v, l, u in zip(p0, lb, ub)]
        if f0 is None:
            r = least_squares(lambda p: doppler(t, *p, c=c) - y, p0, bounds=(lb, ub), loss="soft_l1", f_scale=FLY_SCALE)
            x = r.x
        else:
            r = least_squares(lambda p: doppler(t, f0, *p, c=c) - y, p0[1:], bounds=(lb[1:], ub[1:]), loss="soft_l1", f_scale=FLY_SCALE)
            x = np.r_[f0, r.x]
        if best is None or r.cost < best[0]:
            best = (r.cost, x, r)
    _, x, r = best
    resid = doppler(t, *x, c=c) - y
    rms = float(1.4826 * np.median(np.abs(resid)))
    try:
        cov = np.linalg.inv(r.jac.T @ r.jac) * rms ** 2
        err = list(np.sqrt(np.diag(cov)))
    except np.linalg.LinAlgError:
        err = [float("nan")] * len(r.x)
    if f0 is not None:
        err = [0.0] + err
    return x, err, rms, t


def flyover(x, lo, hi, fs=FLY_FS, rest_hz=None, temp_c=None, ks=(1, 2, 3), iters=3, retrack_base=True):
    """A source passing the microphone, from one sweeping tone: its speed, its closest range and when it passed.
    The tone in [lo, hi] (Hz) is followed through the record, its harmonics k x it with it, the Doppler curve of a
    straight, constant-speed pass fitted (robustly), then every harmonic re-tracked about the fitted curve and refitted.
    With `rest_hz` (the source's known tone at rest: an identified airframe's blade-pass) f0 is held; without it, f0 is
    fitted too, and over a partial pass it trades against v and r0 -- `profile` gives v and r0 at f0 held at each of
    several values, with the residual each leaves. c from temp_c (default 20 C). Needs a microphone that does not
    ride with the source: a cabin's own propellers have no Doppler.
    {f0_hz, v_ms, v_kn, r0_m, r0_ft, cpa_s, err, rms_hz, points, ks, cpa_inside, held, c, profile}."""
    c = SOUND_C if temp_c is None else 331.3 + 0.606 * temp_c
    T, f, S = _fly_spectrogram(np.asarray(x, float), fs)
    base = _follow(T, f, S, lo, hi)
    if len(base) < 20:
        return None
    tb, fb = np.array([p[0] for p in base]), np.array([p[1] for p in base])
    tracks = [(1, base)]
    for k in ks:
        if k != 1:
            tr = _near(T, f, S, lambda t, k=k: k * np.interp(t, tb, fb), span=(tb.min(), tb.max()))
            if len(tr) > 5:
                tracks.append((k, tr))
    def fit_any(tracks, start=None):
        """Held f0 as given; free, started from the curve's asymptotes (f0 the harmonic mean of the highest and lowest
        heard, v from their spread). Not from the lowest residual of an f0 scan: along the f0-v trade the residual is
        nearly flat, so its minimum is set by noise -- against ADS-B (AeroSonicDB) a scan's choice put 59 % of passes
        within 0.6-1.2 of the altitude, the asymptotes' 75 %."""
        return _fly_fit(tracks, c, rest_hz, start=start)

    prm, err, rms, t = fit_any(tracks)
    for _ in range(iters):
        # every harmonic re-tracked about the fitted curve (retrack_base=False keeps the followed tone as followed:
        # against ADS-B the two did alike)
        tracks = ([] if retrack_base else [(1, base)]) + \
                 [(k, tr) for k in ks if retrack_base or k != 1
                  for tr in [_near(T, f, S, lambda t, k=k, p=tuple(prm): k * doppler(t, *p, c=c))] if len(tr) > 5]
        if not tracks:
            break
        prm, err, rms, t = fit_any(tracks, start=list(prm))
    f0, v, r0, tau0 = (float(q) for q in prm)
    cpa = tau0 + r0 / c
    out = dict(f0_hz=round(f0, 3), v_ms=round(v, 1), v_kn=round(v * 1.94384, 0), r0_m=round(r0, 0), r0_ft=round(r0 / 0.3048, 0),
               cpa_s=round(cpa, 2), err=dict(f0_hz=round(err[0], 3), v_ms=round(err[1], 1), r0_m=round(err[2], 0)),
               rms_hz=round(rms, 3), points=int(len(t)), ks=[k for k, _ in tracks], cpa_inside=bool(t.min() < cpa < t.max()),
               held=rest_hz is not None, c=round(c, 1), span_s=(round(float(t.min()), 2), round(float(t.max()), 2)))
    if rest_hz is None:
        prof = []
        y = np.concatenate([[p[1] / k for p in tr] for k, tr in tracks])
        for g in np.linspace(0.8 * np.percentile(y, 3), 1.2 * np.percentile(y, 97), 21):
            q, _, r_, _ = _fly_fit(tracks, c, float(g), start=list(prm))
            prof.append(dict(f0_hz=round(float(g), 2), v_ms=round(float(q[1]), 1), r0_m=round(float(q[2]), 0), rms_hz=round(r_, 3)))
        out["profile"] = prof
    out["checks"] = fly_checks(out)
    out["measured"] = not out["checks"]
    return out


def fly_checks(r):
    """Why a pass's speed and closest range are not measurements ([] when they are): the closest point outside the
    stretch heard; a residual over FLY_RMS; a range at the fit's bound; a turnover faster than FLY_TURN_S; and, with
    the rest tone free, other rest tones fitting as well (the profile), with v and r0 trading along them. Against ADS-B
    on the Galileo Project's Argyle microphone (2026-11-23/24) the last two rejected 8 of 52 passes that the first ones
    kept, all 8 off by more than 25 % in range or 10 % in speed, and none of the 44 others; the five helicopters among
    them were all the helicopters that were wrong. Whether the speed is sensible for the aircraft is the user's check."""
    why = []
    if not r["cpa_inside"]:
        why.append("closest point outside the stretch heard")
    if r["rms_hz"] > FLY_RMS:
        why.append(f"residual {r['rms_hz']:.2f} Hz")
    if r["r0_m"] <= 1.01 * FLY_BOUNDS[0] or r["r0_m"] >= 0.99 * FLY_BOUNDS[1]:
        why.append("range at the fit's bound")
    elif r["v_ms"] > 0 and r["r0_m"] / r["v_ms"] < FLY_TURN_S:
        why.append(f"the tone turns over in {r['r0_m'] / r['v_ms']:.2f} s, faster than the window resolves")
    if not r["held"] and len(profile_fits(r)) > 1:
        why.append("other rest tones fit as well")
    return why


def pass_of(video, lo, hi, t0=0.0, seconds=None, rest_hz=None, temp_c=None):
    """`flyover` on a video's or a sound file's own sound, from `t0` s for `seconds` (to the end, if not given), its
    times given in the recording's own: what `mcdonald audio --flyover` and the window's sound page both ask for."""
    x = decode(video, t0, seconds, fs=FLY_FS)
    r = flyover(x, lo, hi, rest_hz=rest_hz, temp_c=temp_c)
    if r:
        r["cpa_s"] = round(r["cpa_s"] + t0, 2)
        r["span_s"] = tuple(round(v + t0, 2) for v in r["span_s"])
    return r


def profile_fits(r):
    """The profile's rest tones that fit about as well as the best: residual within 20 % of it, plus 0.05 Hz (a real
    pass's track scatters 0.3-0.5 Hz, from wind and the aircraft's own wander)."""
    return [p for p in (r or {}).get("profile", []) if p["rms_hz"] <= 1.2 * r["rms_hz"] + 0.05]


def flyover_said(r):
    """One paragraph for a pass."""
    if r is None:
        return "No sweeping tone was followed long enough to fit a pass."
    txt = (f"A pass: the tone at rest {r['f0_hz']:.2f} Hz{' (held)' if r['held'] else ''}, moving at {r['v_ms']:.0f} m/s "
           f"({r['v_kn']:.0f} kn), closest at {r['r0_m']:.0f} m ({r['r0_ft']:.0f} ft), heard closest at {r['cpa_s']:.1f} s; "
           f"{r['points']} points on x{', x'.join(map(str, r['ks']))}, residual {r['rms_hz']:.2f} Hz, sound at {r['c']:g} m/s.")
    if not r["cpa_inside"]:
        txt += " The closest approach is outside the stretch heard, so the range is an extrapolation."
    if r["v_ms"] > 0 and r["r0_m"] / r["v_ms"] < FLY_TURN_S and r["r0_m"] > 1.01 * FLY_BOUNDS[0]:
        txt += (f" The tone turns over in {r['r0_m'] / r['v_ms']:.2f} s, faster than the 0.5-s window can follow, so the "
                f"closest range is only an upper bound (under about {FLY_TURN_S * r['v_ms']:.0f} m).")
    if r.get("checks") is not None:
        txt += (" Speed and closest range are measurements." if not r["checks"] else
                " Speed and closest range are NOT measurements here: " + "; ".join(r["checks"]) + ".")
    if r.get("profile"):
        ok = profile_fits(r)
        if len(ok) > 1:
            txt += (f" With the rest tone free, f0 from {ok[0]['f0_hz']:.1f} to {ok[-1]['f0_hz']:.1f} Hz fits as well (within "
                    f"20 % of the best residual and 0.05 Hz), and with it v from {min(p['v_ms'] for p in ok):.0f} to {max(p['v_ms'] for p in ok):.0f} m/s "
                    f"and r0 from {min(p['r0_m'] for p in ok):.0f} to {max(p['r0_m'] for p in ok):.0f} m: hold the rest tone "
                    "(--rest, from an identified airframe) to pin them.")
    return txt


# ---- an aircraft heard passing, found without being told where (round 5, 2026-11-27) ------------------------
# `flyover` fits a pass in a band the user names, read at FLY_FS with one 0.5-s window. On RECORD 139 (DLR's A320
# 186 m over a ground array at 88 m/s) that found nothing to fit: the jet's tones (fan tones, 1.5-4 kHz) lie above
# FLY_FS / 2, sweep at up to 250 Hz/s (f0 v^2 / (c r0)) past FLY_STEP / FLY_HOP = 30 Hz/s, and fade for 1-2 s about
# the closest point (the fan's 90-degree directivity null), so each tone is two pieces, one either side. `passes`
# looks for the pass itself: sweeping tones anywhere in PASS_BAND, each followed at the window its sweep needs, the
# pieces that one straight pass explains fitted together (one rest tone each, one speed, range and time), and the
# same search run on the record played backwards as its chance: a straight pass only ever falls in pitch.
PASS_PROFILE = 0.1           # the rest tones' profile spans this share either side of the fit's
PASS_TRADE_SAID = "other rest tones fit as well"
PASS_SPAN = 1.5              # a pass called explains this many times its turnover (r0 / v) of tone at least: its curve's
                             # shape, not a fragment of it. AeroSonicDB's training background clips: the one pass that
                             # passed every other test held 4.4 s of tone for a 4.4-s turnover; its aircraft 1 of 52
                             # lost; RECORD 139's development microphones none (5.3-10.1 s against 1.9 s)
PASS_THETA = 1.0             # s: an aircraft's curve turns over (r0 / v) in a second or more: a road vehicle passing within
                             # 30 m at 20 m/s turns it in under two; AeroSonicDB's training aircraft 4.6-51 s (5-95 %)
                             # where measured, its background clips' three fits that passed the checks 0.28, 0.42, 3.7 s
PASS_LEVEL_DB = 4.0          # dB: an aircraft passing is louder about its closest point: within max(r0 / v, 1 s) of it
                             # the record (50 Hz-4 kHz) stands this far over the quietest quarter of the rest
                             # (`_pass_level`). AeroSonicDB's training aircraft called: 5th percentile 5.6 dB (198 of 204
                             # kept); RECORD 139's 7-s records 4.8-5.0 dB (the record barely reaches past r0 / v);
                             # cabin recordings the search had called a pass (UH-1Y, P-8A, C-130H flight deck) -3.7 to
                             # 1.8 dB; AeroSonicDB background clips 1.0-8.7 dB (6 called, 2 kept); the MQ-9 heard from
                             # the ground 9.1 and 10.2 dB
PASS_COVER = 0.4             # a pass whose tones are heard in under this share of the time they span (`_pass_coverage`)
PASS_RHO = 0.3               # ... AND whose record's level correlates with spherical spreading's shape under this
                             # (`_pass_level`) is pieces of something that comes and goes, and is not called. Speech:
                             # the Apollo 14 debriefing tape (NASA D026, PURSUE) made a "pass" of voiced fragments,
                             # 0.26 and 0.09; AeroSonicDB's training aircraft called: coverage 5th percentile 0.40,
                             # level correlation 0.39, none under both; RECORD 139 0.73-0.92 and 0.94-0.95
PASS_IN_MEASURE = True       # `measure` reads passes on every record not made on an aircraft
PASS_BAND = (16.0, 6000.0)   # Hz: tones looked for here (jets' fan tones reach 4 kHz on RECORD 139's approach)
PASS_WINS = (0.5, 0.25, 0.125)   # s: windows a tone is followed at; hop a tenth of each. 0.5 s is `flyover`'s own;
                             # 0.125 s keeps a 2.4-kHz fan tone sweeping 250 Hz/s within one resolution (RECORD 139,
                             # development microphones)
PASS_LO_HZ = 8.0             # Hz x s: a window W follows no tone under PASS_LO_HZ / W (four of its resolutions)
PASS_STEP = 0.75             # Hz x s: a tone moves at most PASS_STEP / W Hz a hop (W = 0.5 s: FLY_STEP's 1.5 Hz in
                             # FLY_HOP, 30 Hz/s; a quarter-length window follows 16 times the sweep, 480 Hz/s)
PASS_START_DB = 12.0         # dB over the local median: a piece starts at a point this strong (EXCESS_DB) ...
PASS_SEG_S = 1.0             # s: ... and is kept when it is followed this long
PASS_TRACKS = 16             # pieces taken a window, strongest first
PASS_PIECE_S = 120.0         # s: a long record is read in pieces this long, half of one apart (a pass heard over a
                             # minute, AeroSonicDB's 60-s clips, fits in one)
PASS_REL = 0.003             # a piece is explained by a pass where its frequency over the pass's Doppler factor holds
                             # (robust spread) to this share of its rest tone plus FLY_SCALE at the piece's resolution
                             # (0.3 Hz at 0.5 s: a real pass's track scatters 0.3-0.5 Hz at 68 Hz, Argyle)
PASS_SWEEP = 0.01            # ... and the factor falls at least this share over the piece (a steady line is no
                             # evidence for a pass, and any slow curve "explains" it)
PASS_MIN_S = 4.0             # s: a pass explains at least this much of its tones' time ...
PASS_OVER = 2.0              # ... and this many times what the best pass explains in the record played backwards,
                             # where every falling piece rises (its chance: the record's own sweeps)
PASS_V = (30.0, 300.0)       # m/s: an aircraft passing is called at these speeds: over a road's traffic (30 m/s,
                             # 108 km/h; PASS_V_SAY says "or a road vehicle" under 40) and under Mach 0.9
PASS_V_SAY = 40.0            # m/s: a source passing slower than this may be a road vehicle; said so
PASS_PIECES_MAX = 40         # pieces a stretch's search weighs at most (the longest)
PASS_PAIRS = 12              # ... and the longest this many are paired (one rest tone across a fade)
PASS_BRIDGE_S = 1.0          # s: a tone is looked for again this far beyond its piece, about the fitted curve
PASS_SEED_PTS = 60           # points of a piece a seed's fit takes (evenly spread): seeds only start the fits
PASS_SEED_NFEV = 60          # evaluations a seed's fit may take
PASS_SEEDS = 4               # passes suggested by the pieces that are fitted through (the most explained first): a
                             # one-sided set of tones fits anywhere along the trade, so the far side decides


def _pass_spectrogram(x, fs, W):
    """(T, f, E): Hann windows W s long, a tenth of one apart, zero-padded twice; E is each bin's level in dB over its
    own median in time, then over the local median in frequency (`_pass_excess`, blocks of max(40 Hz, PASS_LO_HZ / W))."""
    n = int(W * fs)
    N = 1 << int(np.ceil(np.log2(2 * n)))
    hop = max(1, int(round(W * fs / 10)))
    w = np.hanning(n)
    f = np.fft.rfftfreq(N, 1 / fs)
    keep = f <= min(PASS_BAND[1] + 200.0, fs / 2)
    f = f[keep]
    starts = np.arange(0, len(x) - n + 1, hop)
    T = (starts + n / 2) / fs
    S = np.empty((len(starts), len(f)))
    for i0 in range(0, len(starts), 256):
        idx = starts[i0:i0 + 256, None] + np.arange(n)[None, :]
        S[i0:i0 + 256] = 10 * np.log10(np.abs(np.fft.rfft(x[idx] * w, N, axis=1)[:, keep]) ** 2 + 1e-20)
    S -= np.median(S, axis=0, keepdims=True)         # what holds still all through (a steady line, the noise's
                                                     # slope, under which the band's foot stood as "tones": RECORD 139's
                                                     # 30-37 Hz) is no pass's: each bin over its own median in time
    return T, f, _pass_excess(f, S, max(40.0, PASS_LO_HZ / W))


def _pass_excess(f, S, ctx):
    """Each bin's level over the local median (float32): medians of blocks ctx Hz wide, interpolated between their
    centres (a running median over a spectrogram this long would cost a hundred times as much)."""
    B = max(3, int(round(ctx / (f[1] - f[0]))))
    nb = int(np.ceil(S.shape[1] / B))
    P = np.pad(S, ((0, 0), (0, nb * B - S.shape[1])), mode="edge").reshape(S.shape[0], nb, B)
    med = np.median(P, axis=2)
    cen = (np.arange(nb) * B + (B - 1) / 2.0)
    j = np.arange(S.shape[1])
    k = np.clip(np.searchsorted(cen, j) - 1, 0, max(nb - 2, 0))
    if nb > 1:
        a = np.clip((j - cen[k]) / (cen[k + 1] - cen[k]), 0.0, 1.0)
        M = med[:, k] * (1 - a) + med[:, k + 1] * a
    else:
        M = np.repeat(med[:, :1], S.shape[1], axis=1)
    return (S - M).astype(np.float32)


def _pass_pieces(T, f, E, W):
    """The record's tones in window W as pieces followed by continuity (strongest start first): from a point
    PASS_START_DB over its surroundings, frame by frame either way, the strongest peak within PASS_STEP / W Hz of the
    last that stands FLY_DB, over fades of up to FLY_GAP_S; each piece's points masked before the next is looked for.
    [dict(t, hz, db, W)] for pieces followed PASS_SEG_S or longer."""
    lo, hi = max(PASS_BAND[0], PASS_LO_HZ / W), PASS_BAND[1]
    sel = (f >= lo) & (f <= hi)
    if not sel.any() or len(T) < 3:
        return []
    Em = np.where(sel[None, :], E, -99.0)
    step = PASS_STEP / W
    gap = max(1, int(round(FLY_GAP_S / (T[1] - T[0]))))
    bw = max(2, int(round(step / (f[1] - f[0]))))
    out = []
    for _ in range(PASS_TRACKS * 3):
        i0, j0 = np.unravel_index(np.argmax(Em), Em.shape)
        if Em[i0, j0] < PASS_START_DB or len(out) >= PASS_TRACKS:
            break
        pts = {i0: j0}
        for d in (1, -1):
            j, miss, i = j0, 0, i0 + d
            while 0 <= i < len(T) and miss < gap:
                w = np.flatnonzero(np.abs(f - f[j]) <= step)
                jj = w[np.argmax(Em[i, w])]
                if Em[i, jj] >= FLY_DB:
                    pts[i], j, miss = jj, jj, 0
                else:
                    miss += 1
                i += d
        for i, j in pts.items():
            Em[i, max(0, j - bw):j + bw + 1] = -99.0
        ii = sorted(pts)
        if T[ii[-1]] - T[ii[0]] >= PASS_SEG_S and len(ii) >= 10:
            hz = np.array([_refined(E, f, i, pts[i]) if 0 < pts[i] < len(f) - 1 else f[pts[i]] for i in ii])
            out.append(dict(t=T[ii], hz=hz, db=np.array([E[i, pts[i]] for i in ii]), W=W))
    return out


def _pass_same(a, b):
    """Two pieces (at different windows) that are one tone: they overlap in time over half the shorter, and agree to
    PASS_REL x 2 there."""
    lo, hi = max(a["t"][0], b["t"][0]), min(a["t"][-1], b["t"][-1])
    if hi - lo < 0.5 * min(a["t"][-1] - a["t"][0], b["t"][-1] - b["t"][0]):
        return False
    tt = np.linspace(lo, hi, 20)
    fa, fb = np.interp(tt, a["t"], a["hz"]), np.interp(tt, b["t"], b["hz"])
    return float(np.median(np.abs(fa / fb - 1))) <= 2 * PASS_REL


def _pass_factor(t, prm, c):
    """The pass's Doppler factor (the curve of a 1-Hz tone) at times t, for prm = (v, r0, tau0)."""
    return doppler(t, 1.0, prm[0], prm[1], prm[2], c=c)


def _pass_explains(p, prm, c):
    """(rest tone, spread, tolerance, fall) of piece p under the pass prm: its frequency over the Doppler factor, that
    ratio's robust spread (1.4826 MAD, Hz), the spread allowed (PASS_REL of the rest tone plus FLY_SCALE at the piece's
    resolution), and how far the factor falls across the piece (a share)."""
    D = _pass_factor(p["t"], prm, c)
    y = p["hz"] / D
    f0 = float(np.median(y))
    return (f0, float(1.4826 * np.median(np.abs(y - f0))), PASS_REL * f0 + FLY_SCALE * FLY_WIN / p["W"],
            float(D.max() / D.min() - 1))


def _pass_support(pieces, prm, c):
    """The pieces a pass explains (spread within PASS_REL, fall at least PASS_SWEEP) and the seconds they cover."""
    got = []
    for k, p in enumerate(pieces):
        f0, spread, tol, fall = _pass_explains(p, prm, c)
        if spread <= tol and fall >= PASS_SWEEP:
            got.append(k)
    return got, float(sum(pieces[k]["t"][-1] - pieces[k]["t"][0] for k in got))


def _fly_fit_multi(tones, c, start, v_held=None, f0s_held=None):
    """Robust least squares of one straight pass to several tones, each with its own rest tone: tones = [(W, [(t, hz)])],
    start = (v, r0, tau0). The residual is in each tone's window's resolutions (1/W Hz), so a tone followed in a short
    window weighs as its coarser frequencies deserve; the loss's scale is FLY_SCALE at FLY_WIN. (v, r0, tau0, [f0], rms
    in Hz at FLY_WIN's scale, rms as a share, points)."""
    from scipy.optimize import least_squares
    t = np.concatenate([[q[0] for q in pts] for _, pts in tones])
    y = np.concatenate([[q[1] for q in pts] for _, pts in tones])
    wgt = np.concatenate([[W] * len(pts) for W, pts in tones])
    idx = np.concatenate([[i] * len(pts) for i, (_, pts) in enumerate(tones)]).astype(int)
    D0 = _pass_factor(t, start, c)
    f0s = [float(np.median(y[idx == i] / D0[idx == i])) for i in range(len(tones))]
    p0 = list(start) + f0s
    lb = [1.0, FLY_BOUNDS[0], t.min() - 30] + [0.5 * v for v in f0s]
    ub = [0.8 * c, FLY_BOUNDS[1], t.max() + 30] + [2.0 * v for v in f0s]
    p0 = [min(max(v, l + 1e-6), u - 1e-6) for v, l, u in zip(p0, lb, ub)]

    if f0s_held is not None:                         # the rest tones held (the rest tones' profile): fit the pass
        F = np.asarray(f0s_held, float)

        def res_f(q):
            return (doppler(t, 1.0, q[0], q[1], q[2], c=c) * F[idx] - y) * wgt
        r = least_squares(res_f, p0[:3], bounds=(lb[:3], ub[:3]), loss="soft_l1", f_scale=FLY_SCALE * FLY_WIN)
        r.x = np.r_[r.x, F]
    elif v_held is not None:                         # the speed held (the trade's profile): fit the rest
        def res_h(q):
            return (doppler(t, 1.0, v_held, q[0], q[1], c=c) * np.asarray(q[2:])[idx] - y) * wgt
        r = least_squares(res_h, p0[1:], bounds=(lb[1:], ub[1:]), loss="soft_l1", f_scale=FLY_SCALE * FLY_WIN)
        r.x = np.r_[v_held, r.x]
    else:
        r = None

    def res(p):
        return (doppler(t, 1.0, p[0], p[1], p[2], c=c) * np.asarray(p[3:])[idx] - y) * wgt
    if r is None:
        r = least_squares(res, p0, bounds=(lb, ub), loss="soft_l1", f_scale=FLY_SCALE * FLY_WIN)
    e = res(r.x)
    rel = (doppler(t, 1.0, r.x[0], r.x[1], r.x[2], c=c) * np.asarray(r.x[3:])[idx] - y) / y
    try:
        cov = np.linalg.inv(r.jac.T @ r.jac) * float(1.4826 * np.median(np.abs(e))) ** 2
        err = list(np.sqrt(np.abs(np.diag(cov))))
        if f0s_held is not None:
            err = err + [0.0] * len(F)
        elif v_held is not None:
            err = [0.0] + err
    except np.linalg.LinAlgError:
        err = [float("nan")] * len(r.x)
    return dict(prm=(float(r.x[0]), float(r.x[1]), float(r.x[2])), f0s=[float(v) for v in r.x[3:]], err=err,
                rms_res=float(1.4826 * np.median(np.abs(e))) / FLY_WIN, rel=float(1.4826 * np.median(np.abs(rel))),
                points=int(len(t)), t=t)


def _pass_seed(pts, c):
    """A seed's pass from one tone's points [(t, hz)]: `_fly_fit`'s model and loss, started from the curve's asymptotes
    at three ranges and stopped after PASS_SEED_NFEV evaluations (a seed only starts the fits that follow). (v, r0, tau0)."""
    from scipy.optimize import least_squares
    t = np.array([q[0] for q in pts])
    y = np.array([q[1] for q in pts])
    hi, lo = np.percentile(y, 95), np.percentile(y, 5)
    lb, ub = [1.0, 1.0, FLY_BOUNDS[0], t.min() - 30], [1e4, 0.8 * c, FLY_BOUNDS[1], t.max() + 30]
    best = None
    for r0 in (150.0, 600.0, 2000.0):
        p0 = [2 * hi * lo / (hi + lo), max(5.0, c * (hi - lo) / (hi + lo)), r0, t[np.argmin(np.abs(y - (hi + lo) / 2))]]
        p0 = [min(max(v, l + 1e-6), u - 1e-6) for v, l, u in zip(p0, lb, ub)]
        r = least_squares(lambda p: doppler(t, *p, c=c) - y, p0, bounds=(lb, ub), loss="soft_l1", f_scale=FLY_SCALE,
                          max_nfev=PASS_SEED_NFEV, x_scale="jac")
        if best is None or r.cost < best.cost:
            best = r
    return tuple(float(v) for v in best.x[1:])


def _pass_hypotheses(pieces, c):
    """Straight passes the pieces suggest: each piece alone (rest tone free) and each pair of pieces, the one ending
    before the other starts and higher, with ONE rest tone (a tone that fades about the closest point and comes back:
    RECORD 139's fan tones)."""
    def pts(p):                                       # a seed is fitted to PASS_SEED_PTS of a piece's points
        i = np.unique(np.linspace(0, len(p["t"]) - 1, min(len(p["t"]), PASS_SEED_PTS)).astype(int))
        return list(zip(p["t"][i], p["hz"][i]))
    hyps = []

    def known(*ps):                                   # a piece an earlier seed already explains needs no seed of its
        for h in hyps:                                # own (a harmonic of a tone fitted, the same tone in another window)
            if all(sp <= tol and fall >= PASS_SWEEP for _, sp, tol, fall in (_pass_explains(p, h, c) for p in ps)):
                return True
        return False
    for k in sorted(range(len(pieces)), key=lambda k: -(pieces[k]["t"][-1] - pieces[k]["t"][0])):
        p = pieces[k]
        if p["hz"][0] <= p["hz"][-1] * (1 + PASS_SWEEP / 2) or known(p):
            continue                                  # no fall across it: it starts no pass
        try:
            hyps.append(_pass_seed(pts(p), c))
        except Exception:                             # noqa: BLE001 -- a fit that fails suggests nothing
            pass
    longest = sorted(range(len(pieces)), key=lambda k: -(pieces[k]["t"][-1] - pieces[k]["t"][0]))[:PASS_PAIRS]
    order = sorted(longest, key=lambda k: pieces[k]["t"][0])
    for a in order:
        for b in order:
            pa, pb = pieces[a], pieces[b]
            if pb["t"][0] < pa["t"][-1] - 0.25 or pb["hz"][0] >= pa["hz"][-1] or pb["hz"][0] < 0.5 * pa["hz"][-1]:
                continue
            if known(pa, pb):
                continue
            try:
                hyps.append(_pass_seed(pts(pa) + pts(pb), c))
            except Exception:                         # noqa: BLE001
                pass
    return hyps


def _pass_best(pieces, c, top=1):
    """The straight passes that explain the most of the pieces' time, one per set of pieces explained, best first:
    [(seconds, [piece indexes], prm)] (at most `top`)."""
    seen = {}
    for prm in _pass_hypotheses(pieces, c):
        if not PASS_V[0] / 2 <= prm[0] <= PASS_V[1]:
            continue                                  # no aircraft (the trade may still put the fit here: seeds only)
        got, secs = _pass_support(pieces, prm, c)
        if got and (tuple(got) not in seen or secs > seen[tuple(got)][0]):
            seen[tuple(got)] = (secs, got, prm)
    return sorted(seen.values(), key=lambda s: -s[0])[:top]


def _pass_reversed(pieces, t_end):
    """The pieces as the record played backwards gives them."""
    return [dict(p, t=(t_end - p["t"])[::-1], hz=p["hz"][::-1], db=p["db"][::-1]) for p in pieces]


def _pass_in_piece(x, fs, c, t_off):
    """The best pass in one stretch of the record (times from the record's start), its time-reversed rival's support,
    and the pieces. None where no tone sweeps."""
    specs, pieces = {}, []
    for W in PASS_WINS:
        if len(x) < 4 * W * fs:
            continue
        T, f, E = _pass_spectrogram(x, fs, W)
        specs[W] = (T, f, E)
        for p in _pass_pieces(T, f, E, W):
            if not any(_pass_same(p, q) and (q["t"][-1] - q["t"][0]) >= (p["t"][-1] - p["t"][0]) for q in pieces):
                pieces = [q for q in pieces if not (_pass_same(p, q))] + [p]
    if not pieces:
        return None
    pieces = sorted(pieces, key=lambda p: -(p["t"][-1] - p["t"][0]))[:PASS_PIECES_MAX]
    seeds = _pass_best(pieces, c, top=PASS_SEEDS)
    t_end = len(x) / fs
    rev = _pass_best(_pass_reversed(pieces, t_end), c)
    return dict(seeds=seeds, rev_s=rev[0][0] if rev else 0.0, pieces=pieces, specs=specs, t_off=t_off, t_end=t_end)


def _pass_tol(W, f0):
    """The share of a tone's frequency within which it is looked for again about a fitted curve: PASS_REL plus one
    resolution of its window."""
    return PASS_REL + 1.0 / (W * max(f0, 1.0))


def _pass_refit(got, pieces, specs, prm, c, iters=2):
    """The pass fitted to every piece it explains, each its own tone; then each tone looked for again about its fitted
    curve (`_near`, within `_pass_tol`) over its own piece and PASS_BRIDGE_S either side, across the fades that broke
    it; refitted."""
    tones = [(pieces[k]["W"], list(zip(pieces[k]["t"], pieces[k]["hz"]))) for k in got]
    spans = [(pieces[k]["t"][0] - PASS_BRIDGE_S, pieces[k]["t"][-1] + PASS_BRIDGE_S) for k in got]
    fit = _fly_fit_multi(tones, c, prm)
    for _ in range(iters):
        new = []
        for (W, _), f0, span in zip(tones, fit["f0s"], spans):
            T, f, E = specs[W]
            q = _near(T, f, E, lambda t, f0=f0, p=fit["prm"]: f0 * float(_pass_factor(np.array([t]), p, c)[0]),
                      rel=_pass_tol(W, f0), ctx=max(40.0, PASS_LO_HZ / W), span=span)
            new.append((W, q) if len(q) >= 10 else None)
        if any(q is None for q in new):
            break
        tones = new
        fit = _fly_fit_multi(tones, c, fit["prm"])
    fit["tones"] = tones
    return fit


PASS_REST_REL = 0.0005       # the rest-frame spectrum's step, a share of the frequency
PASS_REST_Z = 7.0            # a tone the rest-frame spectrum holds this far over its own median (in median absolute
                             # deviations) is the pass's: drawn one-sided passes with no far side gave the walk's best
                             # 4.2-5.2 (10 draws); RECORD 139's development microphones' far-side tones 7.8-11.2
PASS_REST_FRAMES = 300       # frames (evenly spread) a rest-frame spectrum averages at most
PASS_TRADE = (0.04, 0.7)     # Mach numbers the trade's profile is walked over (14 to 240 m/s at 343 m/s)


def _pass_rest(T, f, E, prm, c, frames, lo, hi):
    """The record's spectrum in the source's own frame: each frame's excess read at f0 x the pass's Doppler factor,
    averaged over `frames` (clipped to -10 to 20 dB, so one loud frame does not make a tone). (f0 grid, mean excess)."""
    f0 = np.exp(np.arange(np.log(lo), np.log(hi), PASS_REST_REL))
    D = _pass_factor(T[frames], prm, c)
    q = (f0[None, :] * D[:, None] - f[0]) / (f[1] - f[0])
    j = np.clip(q.astype(int), 0, len(f) - 2)
    a = np.clip(q - j, 0.0, 1.0)
    Ef = np.clip(E[frames], -10.0, 20.0)
    rows = np.arange(len(frames))[:, None]
    R = Ef[rows, j] * (1 - a) + Ef[rows, j + 1] * a
    R[(q < 0) | (q > len(f) - 1)] = np.nan
    return f0, np.nanmean(R, axis=0)


def _pass_held(tones, c, fit, M, prev=None):
    """The pass fitted with its speed held at Mach M, started from the closest-approach time and the r0 / v of the free
    fit (which the trade keeps nearly fixed) and from the previous step's fit, the better kept: one-sided tones let the
    free fit run along the trade to a bound (RECORD 139: 272 m/s), from where a held fit alone does not come back."""
    v = M * c
    starts = [(v, max(FLY_BOUNDS[0] * 2, v * fit["prm"][1] / max(fit["prm"][0], 1.0)), fit["prm"][2])]
    if prev is not None:
        starts.append(prev)
    best = None
    for s in starts:
        g = _fly_fit_multi(tones, c, s, v_held=v)
        if best is None or g["rms_res"] < best["rms_res"]:
            best = g
    return best


def _pass_extend(fit, specs, c, t_end):
    """Where the tones followed lie on one side of the closest point only (RECORD 139's fan tones fade before it), their
    fit trades speed against range (the `profile`): walk the trade over PASS_TRADE, and for each pass on it read the
    rest of the stretch in the source's frame (`_pass_rest`); the pass whose rest-frame spectrum holds a tone highest
    over its own spread places the tones on the far side. Returns that tone's (W, curve points), or None."""
    W = min(specs)
    T, f, E = specs[W]
    t_fit = fit["t"]
    out = (T < t_fit.min() - 0.5) | (T > t_fit.max() + 0.5)
    frames = np.flatnonzero(out)
    if len(frames) < int(1.0 / (T[1] - T[0])):
        return None
    frames = frames[np.unique(np.linspace(0, len(frames) - 1, min(len(frames), PASS_REST_FRAMES)).astype(int))]
    lo, hi = max(PASS_BAND[0], PASS_LO_HZ / W), min(PASS_BAND[1], f[-1])   # rest tones anywhere the band reaches
    best = None
    prev = None
    for M in np.geomspace(*PASS_TRADE, 40):
        try:
            g = _pass_held(fit["tones"], c, fit, M, prev)
            prev = g["prm"]
        except Exception:                             # noqa: BLE001 -- a held fit that fails is no pass
            continue
        if g["rms_res"] > FLY_RMS:
            continue
        f0, R = _pass_rest(T, f, E, g["prm"], c, frames, lo, hi)
        ok = np.isfinite(R)
        if ok.sum() < 50:
            continue
        med = np.median(R[ok])
        mad = 1.4826 * np.median(np.abs(R[ok] - med)) or 1e-9
        k = int(np.nanargmax(R))
        z = (R[k] - med) / mad
        if best is None or z > best[0]:
            best = (z, g["prm"], float(f0[k]), M)
    if best is None:
        return None
    for M in best[3] * np.linspace(0.92, 1.08, 17):  # the coarse step is 7.6 %: walk it again in 1 % steps
        try:
            g = _pass_held(fit["tones"], c, fit, M, best[1])
        except Exception:                             # noqa: BLE001
            continue
        f0, R = _pass_rest(T, f, E, g["prm"], c, frames, lo, hi)
        ok = np.isfinite(R)
        if g["rms_res"] > FLY_RMS or ok.sum() < 50:
            continue
        med = np.median(R[ok])
        mad = 1.4826 * np.median(np.abs(R[ok] - med)) or 1e-9
        k = int(np.nanargmax(R))
        if (R[k] - med) / mad > best[0]:
            best = ((R[k] - med) / mad, g["prm"], float(f0[k]), M)
    if best[0] < PASS_REST_Z:
        return None
    z, prm, f0, _ = best
    q = _near(T, f, E, lambda t: f0 * float(_pass_factor(np.array([t]), prm, c)[0]), rel=_pass_tol(W, f0),
              ctx=max(40.0, PASS_LO_HZ / W), span=(0.0, t_end))
    q = [p for p in q if not t_fit.min() - 0.5 <= p[0] <= t_fit.max() + 0.5]
    return dict(z=float(z), f0=f0, prm=prm, tone=(W, q)) if len(q) >= 10 else None


def _pass_level(x, fs, cpa, theta):
    """(dL, rho): how much louder the record is (50 Hz-4 kHz, 0.25-s blocks) within max(r0 / v, 1 s) of the heard
    closest time than the quietest quarter of the rest (dB), and the correlation of its level with spherical spreading's
    shape, -10 log10(1 + ((t - cpa) / (r0 / v))^2). (None, None) where either side is under a second."""
    from scipy.signal import butter, sosfiltfilt
    y = sosfiltfilt(butter(4, [50.0, min(4000.0, 0.45 * fs)], btype="band", fs=fs, output="sos"), np.asarray(x, float))
    n = int(0.25 * fs)
    m = len(y) // n
    if m < 8:
        return None, None
    L = 10 * np.log10(np.mean(y[:m * n].reshape(m, n) ** 2, axis=1) + 1e-20)
    t = (np.arange(m) + 0.5) * 0.25
    near = np.abs(t - cpa) <= max(theta, 1.0)
    if near.sum() < 4 or (~near).sum() < 4:
        return None, None
    shape = -10 * np.log10(1 + ((t - cpa) / max(theta, 1e-3)) ** 2)
    return (round(float(np.median(L[near]) - np.percentile(L[~near], 25)), 1),
            round(float(np.corrcoef(L, shape)[0, 1]), 2) if np.std(L) > 0 else None)


def passes(x, fs=FS, temp_c=None):
    """An aircraft heard passing, found in the record without being told where to look: sweeping tones anywhere in
    PASS_BAND, followed at the window each one's sweep needs (PASS_WINS); the straight, constant-speed pass that
    explains most of their time (`doppler`, Ferguson 1992), each tone with its own rest frequency; and its chance: the
    same search on the record played backwards, where a straight pass's falling tones all rise. Read in stretches of
    PASS_PIECE_S. [dict] per pass found (most tone explained first): v_ms, r0_m, cpa_s (heard closest), tones_hz (rest),
    explained_s (tone-seconds) and backward_s (the reversed record's best), checks (`pass_checks`), profile, far_side,
    level_db and level_rho (`_pass_level`), kind (`pass_kind`); `called` -- an aircraft passed: every check but the
    rest tones' trade, v in PASS_V, r0 / v at least PASS_THETA, PASS_SPAN turnovers of tone, the record PASS_LEVEL_DB
    louder about the closest point, and not both intermittent and unfollowed by the level (PASS_COVER, PASS_RHO);
    `measured` -- called, and no check at all (speed and range are measurements)."""
    c = SOUND_C if temp_c is None else 331.3 + 0.606 * temp_c
    x = np.asarray(x, float)
    n_piece = int(PASS_PIECE_S * fs)
    starts = [0] if len(x) <= n_piece else list(range(0, len(x) - n_piece // 2, n_piece // 2))
    found = []
    for s0 in starts:
        r = _pass_in_piece(x[s0:s0 + n_piece], fs, c, s0 / fs)
        if r is None or not r["seeds"] or r["seeds"][0][0] < PASS_OVER * r["rev_s"]:
            continue
        best = None
        for secs, got, prm in r["seeds"]:
            if secs < PASS_OVER * r["rev_s"]:
                continue
            try:
                fit = _pass_through(got, r, prm, c)
            except Exception:                         # noqa: BLE001 -- a seed that will not fit is no pass
                continue
            if fit is not None and (best is None or (fit["explained_s"], -fit["rms_res"]) > (best["explained_s"], -best["rms_res"])):
                best = fit
        if best is None or best["explained_s"] < PASS_MIN_S:
            continue
        out = _pass_out(best, r, c)
        th = out["r0_m"] / max(out["v_ms"], 1e-9)
        out["level_db"], out["level_rho"] = _pass_level(x[s0:s0 + n_piece], fs, out["cpa_s"] - r["t_off"], th)
        if out["called"] and (out["level_db"] is None or out["level_db"] < PASS_LEVEL_DB):
            out["called"] = out["measured"] = False
            out["not_called"] = "the record is not louder about the closest point"
        elif out["called"] and (out["coverage"] or 0.0) < PASS_COVER and (out["level_rho"] is None
                                                                             or out["level_rho"] < PASS_RHO):
            out["called"] = out["measured"] = False
            out["not_called"] = "its tones come and go, and the record's level does not follow a pass"
        if not any(abs(out["cpa_s"] - q["cpa_s"]) < 2 * max(1.0, out["r0_m"] / max(out["v_ms"], 1.0)) for q in found):
            found.append(out)
    return sorted(found, key=lambda q: -q["explained_s"])


def _pass_profile(fit, c):
    """The rest tones' profile: every rest tone scaled by one factor (PASS_PROFILE either side of the fit's), the pass
    refitted with them held; [dict(scale, v_ms, r0_m, rms)]. Where the pass's tones lie on one side of the closest
    point, a range of scales fits as well and v and r0 trade along it (`flyover`'s profile, for many tones)."""
    out = []
    for g in np.linspace(1 - PASS_PROFILE, 1 + PASS_PROFILE, 11):
        try:
            q = _fly_fit_multi(fit["tones"], c, fit["prm"], f0s_held=[g * f for f in fit["f0s"]])
        except Exception:                             # noqa: BLE001
            continue
        out.append(dict(scale=round(float(g), 3), v_ms=round(q["prm"][0], 1), r0_m=round(q["prm"][1], 0),
                        rms=round(q["rms_res"], 3)))
    return out


def _pass_through(got, r, prm, c):
    """A seed fitted through: the pieces it explains refitted and re-tracked (`_pass_refit`), then, where the closest
    point lies outside them, the far side looked for along the trade (`_pass_extend`). The fit with explained_s, the
    seconds its tones cover, and `ext`."""
    fit = _pass_refit(got, r["pieces"], r["specs"], prm, c)
    ext = None
    if not (fit["t"].min() < fit["prm"][2] + fit["prm"][1] / c < fit["t"].max()):
        ext = _pass_extend(fit, r["specs"], c, r["t_end"])
        if ext is not None:
            tones = fit["tones"] + [ext["tone"]]
            fit = _fly_fit_multi(tones, c, ext["prm"])
            fit["tones"] = tones
    fit["ext"] = ext
    fit["profile"] = _pass_profile(fit, c)
    fit["seed_s"] = float(sum(r["pieces"][k]["t"][-1] - r["pieces"][k]["t"][0] for k in got))
    fit["explained_s"], fit["rest_tones"] = _pass_cover(fit)
    fit["coverage"] = _pass_coverage(fit)
    return fit


def _pass_coverage(fit):
    """The share of the stretch its tones span (first to last point) in which at least one of them is heard: each tone's
    points joined into runs across gaps of FLY_GAP_S or less. A pass's tones run through it (with a fade of a second
    or two about the closest point at most); harmonics of speech, which come and go word by word, do not."""
    runs = []
    for W, pts in fit["tones"]:
        t = np.sort(np.array([q[0] for q in pts]))
        if not len(t):
            continue
        cut = np.flatnonzero(np.diff(t) > FLY_GAP_S + W / 10) + 1
        for seg in np.split(t, cut):
            runs.append((seg[0] - W / 20, seg[-1] + W / 20))
    if not runs:
        return 0.0
    lo, hi = min(r[0] for r in runs), max(r[1] for r in runs)
    secs, end = 0.0, -np.inf
    for a_, b_ in sorted(runs):
        secs += max(0.0, b_ - max(a_, end))
        end = max(end, b_)
    return round(float(secs / max(hi - lo, 1e-9)), 3)


def _pass_cover(fit):
    """(seconds of tone the pass explains, its rest tones): tones within two tolerances of one another are one (the
    same tone found in two windows, or in pieces either side of a fade); each tone's time is the union of its pieces'."""
    groups = []
    for (W, pts), f0 in sorted(zip(fit["tones"], fit["f0s"]), key=lambda q: q[1]):
        t = [q[0] for q in pts]
        if groups and f0 <= groups[-1]["f0"] * (1 + 2 * _pass_tol(W, f0)):
            groups[-1]["spans"].append((min(t), max(t)))
            groups[-1]["n"] += len(t)
        else:
            groups.append(dict(f0=f0, spans=[(min(t), max(t))], n=len(t)))
    secs = 0.0
    for g in groups:
        end = -np.inf
        for a, b in sorted(g["spans"]):
            secs += max(0.0, b - max(a, end))
            end = max(end, b)
    return float(secs), [round(g["f0"], 2) for g in groups]


def _pass_out(fit, r, c):
    """The reading of a pass from its fit."""
    v, r0, tau0 = fit["prm"]
    cpa = tau0 + r0 / c
    t = fit["t"]
    ext = fit["ext"]
    out = dict(v_ms=round(v, 1), v_kn=round(v * 1.94384, 0), r0_m=round(r0, 0), r0_ft=round(r0 / 0.3048, 0),
               cpa_s=round(cpa + r["t_off"], 2), tones_hz=fit["rest_tones"],
               err=dict(v_ms=round(float(fit["err"][0]), 1), r0_m=round(float(fit["err"][1]), 0)),
               rms_hz=round(fit["rms_res"], 3), rel=round(fit["rel"], 5), points=fit["points"],
               explained_s=round(fit["explained_s"], 1), seed_s=round(fit["seed_s"], 1), backward_s=round(r["rev_s"], 1),
               cpa_inside=bool(t.min() < cpa < t.max()), span_s=(round(float(t.min()) + r["t_off"], 2),
                                                                 round(float(t.max()) + r["t_off"], 2)),
               windows=sorted({W for W, _ in fit["tones"]}), c=round(c, 1), held=False,
               far_side=None if ext is None else dict(z=round(ext["z"], 1), f0_hz=round(ext["f0"], 2)),
               coverage=fit.get("coverage"))
    out["profile"] = fit.get("profile") or []
    out["checks"] = pass_checks(out)
    # called (an aircraft passed): every check but the rest tones' trade (which leaves the pass, and blurs only its
    # speed and range: on AeroSonicDB's training aircraft the passes it marked were as often within 25 % of the
    # altitude as the others, 0.55 and 0.55), at an aircraft's speed and turnover; measured: no check at all
    out["called"] = (not [w for w in out["checks"] if w != PASS_TRADE_SAID] and PASS_V[0] <= v <= PASS_V[1]
                     and r0 / max(v, 1e-9) >= PASS_THETA and out["explained_s"] >= PASS_SPAN * r0 / max(v, 1e-9))
    out["measured"] = out["called"] and not out["checks"]
    try:
        out["kind"], out["comb_hz"], out["comb_members"] = pass_kind(r, fit, c)
    except Exception as e:                            # noqa: BLE001 -- the pass stands without its kind
        out["kind"], out["kind_error"] = None, str(e)
    return out


PASS_KIND_COMB = ((8.0, 30.0, "rotor"), (30.0, 300.0, "propeller"))   # Hz: a comb's spacing in the source's frame
                             # names its kind: a main rotor's blade-pass 10-27 Hz (H-60 17.2, CH-47 11.25, EC135 26.5,
                             # Bell 412 21.6, AW139 24.4), a propeller's 55-145 Hz (Dash 8-300 60.6, Saab 340 ~83,
                             # PC-12/47E 142, C-130 68, two-bladed light aircraft 80-90) or a piston engine's shaft rate
                             # 38-45 Hz (2,300-2,700 rpm; AeroSonicDB's DA42 39.5 Hz, read as a rotor at 40 Hz)
PASS_KIND_MEMBERS = 3        # members a comb needs among its first six harmonics, standing PASS_KIND_DB ...
PASS_KIND_DB = 3.0           # dB: ... in the rest-frame spectrum (each frame's excess at f0 x the factor, averaged)
PASS_KIND_TOL = 0.005        # a pass's rest tone sits within this share of a multiple of its comb (each tone's rest
                             # frequency is fitted on its own, to about 0.1-0.3 %)
PASS_KIND_FAN = 400.0        # Hz: a pass with no comb whose tones all lie over this is a jet's (fan and turbine tones)


def _tones_comb(tones):
    """A comb among a pass's own rest tones: the spacing F in PASS_KIND_COMB on which most of them sit within
    PASS_KIND_TOL of a multiple (to the 8th), one of them its 1st or 2nd; PASS_KIND_MEMBERS at least (with two, 19 of
    AeroSonicDB's 107 training jets called were read as propellers, by their shaft orders and stray tones; with three,
    2). (kind, F, members) or None.
    Followed tones come first: the rest-frame comb, summed over a broad peak, can settle on a third of a turboprop's
    blade-pass (a PC-12's 113.6 Hz read as a 37.7-Hz rotor)."""
    best = None
    for t in tones:
        for k0 in (1, 2):
            F = t / k0
            name = next((nm for lo, hi, nm in PASS_KIND_COMB if lo <= F < hi), None)
            if name is None:
                continue
            ks = {round(u / F) for u in tones if 1 <= round(u / F) <= 8 and abs(u / (round(u / F) * F) - 1) <= PASS_KIND_TOL}
            if len(ks) >= PASS_KIND_MEMBERS and min(ks) <= 2 and (best is None or (len(ks), F) > (best[2], best[1])):
                best = (name, round(F, 2), len(ks))
    return best


def pass_kind(r, fit, c):
    """What propels a found pass: a comb among its own rest tones (`_tones_comb`), else one in its spectrum in the
    source's own frame (`_pass_rest`, at the longest window, over the stretch its tones cover) of PASS_KIND_MEMBERS or
    more of its first six harmonics; the comb's spacing in PASS_KIND_COMB names a rotor or a propeller; no comb and
    every tone over PASS_KIND_FAN, a jet. (kind, comb spacing Hz, members) or (None, None, 0) where neither is said."""
    got = _tones_comb(fit["rest_tones"])
    if got:
        return got
    W = max(r["specs"])
    T, f, E = r["specs"][W]
    lo_t, hi_t = float(fit["t"].min()), float(fit["t"].max())
    frames = np.flatnonzero((T >= lo_t) & (T <= hi_t))
    if len(frames) < 10:
        return None, None, 0
    frames = frames[np.unique(np.linspace(0, len(frames) - 1, min(len(frames), PASS_REST_FRAMES)).astype(int))]
    f0, R = _pass_rest(T, f, E, fit["prm"], c, frames, max(PASS_BAND[0], PASS_LO_HZ / W), 2400.0)
    R = np.nan_to_num(R, nan=-10.0)
    tol = max(1.0 / W, 1.0) / 2                       # half a resolution, Hz
    best = (0, None, None, -np.inf)
    for lo, hi, name in PASS_KIND_COMB:
        for F in np.exp(np.arange(np.log(lo), np.log(hi), PASS_REST_REL * 4)):
            n, height = 0, 0.0
            for k in range(1, 7):
                s = np.abs(f0 - k * F) <= max(tol, PASS_REST_REL * k * F)
                if s.any() and R[s].max() >= PASS_KIND_DB:
                    n, height = n + 1, height + float(R[s].max())
            if (n, round(height, 1)) >= (best[0], round(best[3], 1)):   # the most members, then the loudest (a broad
                best = (n, F, name, height)           # rest-frame peak holds members over a range of spacings, its centre
                                                      # the loudest), then the higher spacing (F, not F / 2, on a tie)
    if best[0] >= PASS_KIND_MEMBERS:
        return best[2], round(float(best[1]), 2), best[0]
    if fit["rest_tones"] and min(fit["rest_tones"]) >= PASS_KIND_FAN:
        return "jet", None, 0
    return None, None, 0


PASS_KIND_SAID = {"rotor": "a rotor's comb", "propeller": "a propeller's comb", "jet": "no comb, tones only over "
                  f"{PASS_KIND_FAN:g} Hz: a jet's"}


def passes_said(ps):
    """A sentence for each pass called (`passes`), or "" where none is."""
    say = []
    for p in ps or []:
        if not p.get("called"):
            continue
        who = "An aircraft passed" if p["v_ms"] >= PASS_V_SAY else "A source passed (slow enough to be a road vehicle)"
        txt = (f"{who}: {len(p['tones_hz'])} tone{'s' if len(p['tones_hz']) != 1 else ''} fall in pitch as one straight "
               f"pass makes them (at rest {', '.join(f'{f:.1f}' for f in p['tones_hz'][:4])}"
               f"{' ...' if len(p['tones_hz']) > 4 else ''} Hz), closest at {p['cpa_s']:.1f} s, moving at {p['v_ms']:.0f} m/s "
               f"({p['v_kn']:.0f} kn), {p['r0_m']:.0f} m ({p['r0_ft']:.0f} ft) away at its closest; {p['explained_s']:.0f} s of "
               f"tone fit it, and played backwards the record gives a pass {p['backward_s']:.0f} s at most.")
        if p.get("kind"):
            txt += (f" Its spectrum in its own frame holds {PASS_KIND_SAID[p['kind']]}"
                    + (f" on {p['comb_hz']:.1f} Hz ({p['comb_members']} harmonics)." if p.get("comb_hz") else "."))
        txt += (" Speed and closest range are measurements." if not p["checks"] else
                " Speed and closest range are NOT measurements here: " + "; ".join(p["checks"]) + ".")
        ok = [q for q in p.get("profile") or [] if q["rms"] <= 1.2 * p["rms_hz"] + 0.05]
        if PASS_TRADE_SAID in p["checks"] and ok:
            txt += (f" (Its rest tones scaled together, v from {min(q['v_ms'] for q in ok):.0f} to "
                    f"{max(q['v_ms'] for q in ok):.0f} m/s and r0 from {min(q['r0_m'] for q in ok):.0f} to "
                    f"{max(q['r0_m'] for q in ok):.0f} m fit about as well.)")
        say.append(txt)
    return " ".join(say)


def pass_checks(r):
    """Why a found pass's speed and closest range are not measurements ([] when they are): as `fly_checks` (closest
    point outside the stretch heard, a range at the fit's bound, a turnover faster than its windows resolve), with the
    residual in the tones' own resolutions."""
    why = []
    if not r["cpa_inside"]:
        why.append("closest point outside the stretch heard")
    if r["rms_hz"] > FLY_RMS:
        why.append(f"residual {r['rms_hz']:.2f} (at a 0.5-s window's resolution, Hz)")
    if r["r0_m"] <= 1.01 * FLY_BOUNDS[0] or r["r0_m"] >= 0.99 * FLY_BOUNDS[1]:
        why.append("range at the fit's bound")
    elif r["v_ms"] >= 0.99 * 0.8 * r["c"]:
        why.append("speed at the fit's bound")       # the fit ran along the trade to 0.8 c (AeroSonicDB: 3 aircraft)
    elif r["v_ms"] > 0 and r["r0_m"] / r["v_ms"] < FLY_TURN_S * min(r["windows"]) / FLY_WIN:
        why.append(f"the tone turns over in {r['r0_m'] / r['v_ms']:.2f} s, faster than the window resolves")
    ok = [p for p in r.get("profile") or [] if p["rms"] <= 1.2 * r["rms_hz"] + 0.05]
    if len(ok) > 1 and max(p["v_ms"] for p in ok) > 1.1 * min(p["v_ms"] for p in ok):
        why.append(PASS_TRADE_SAID)
    return why


def main():
    import argparse
    from . import clip as vc
    from .report import emit, inputs_of, said_to_stderr

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="a video or a sound file, or a PURSUE record id")
    ap.add_argument("--from", dest="t0", type=float, default=0.0, help="start this many seconds in (default 0)")
    ap.add_argument("--seconds", type=float, help="read this many seconds (default: all, up to --max-s)")
    ap.add_argument("--max-s", type=float, default=MAX_S, help=f"read at most this much of a long recording (default {MAX_S:g} s)")
    ap.add_argument("--fps", type=lambda s: Fraction(s), help="frame rate to fold the heard rhythms through (default: the "
                                                               "video's own; needed for a sound file)")
    ap.add_argument("--rpm", type=float, help="also give the excess at each order of a shaft turning at this speed")
    ap.add_argument("--platform", choices=list(PLATFORMS),
                    help="what the sound was recorded on (default: an aircraft for a catalog record, else not given): on a "
                         "boat or in a car a steady series is read as the platform's own engine (cylinders and rpm) before "
                         "a propeller, and a 400-Hz supply as an inverter's or a generator's, which is no clock")
    ap.add_argument("--flyover", metavar="LO-HI", help="instead: fit a source passing the microphone (a ground recording of "
                    "an aircraft) from the sweeping tone between LO and HI Hz, over --from/--seconds: its speed and closest range")
    ap.add_argument("--rest", type=float, help="with --flyover: the tone's frequency at rest, if known (an identified "
                    "airframe's blade-pass: 68.0 for a T56 C-130 in flight), held instead of fitted")
    ap.add_argument("--temp-c", type=float, help="with --flyover: air temperature, for the speed of sound (default 20 C)")
    ap.add_argument("--speech", nargs="?", const="default", metavar="MODEL",
                    help=f"also transcribe what was said (needs faster-whisper: pip install \"mcdonald[speech]\"), with "
                         f"Whisper MODEL (default {SPEECH_MODEL}; {SPEECH_FAST} is faster, {SPEECH_BEST} more accurate)")
    ap.add_argument("--speech-prompt", metavar="KIND", help="with --speech: steer the transcript to a kind of speech: "
                    + ", ".join(SPEECH_PROMPTS) + " (air traffic and crew radio phraseology), or a text of your own")
    ap.add_argument("--speech-vad", choices=("on", "off"), default="on",
                    help="with --speech: the voice-activity gate (default on); off for keyed radio, which the gate can "
                         "drop, knowing that Whisper then writes words on noise")
    ap.add_argument("--speech-raise", choices=("on", "off"), default="on",
                    help="with --speech: a quiet record is also read raised, since the gate does not hear a voice "
                         "quieter than about -50 dBFS (default on); words heard only so are marked raised, and birds "
                         "can be among them")
    ap.add_argument("--speech-device", default="cpu", help="with --speech: cpu (default) or cuda (a graphics card)")
    ap.add_argument("--out", metavar="DIR", help="case directory for results (default: ./<tag>, or $MCDONALD_CASES/<tag>)")
    ap.add_argument("--json", action="store_true",
                    help="print the measurement as JSON on stdout, its numbers as fields (the envelope every command "
                         "prints); everything else goes to stderr")
    args = ap.parse_args()
    if args.flyover:
        lo, hi = (float(v) for v in args.flyover.split("-"))
        with said_to_stderr(args.json) as told:
            video, tag, _ = vc.resolve(args.video)
            r = pass_of(video, lo, hi, args.t0, args.seconds, rest_hz=args.rest, temp_c=args.temp_c)
            print(f"{Path(video).name}")
            print(flyover_said(r))
        found = Found("audio", {"Pass": flyover_said(r)}, dict(flyover=r, finding=flyover_said(r)),
                      no_power=[] if r else [("audio", "no sweeping tone to fit")])
        code = vc.EXIT_NOTHING if found.no_power else 0
        if args.json:
            env = found.envelope("audio", inputs_of(args), None, said=told, exit_code=code, error=None)
            env["inputs"]["video"] = str(video)
            emit(env)
        return code
    with said_to_stderr(args.json) as told:
        video, tag, _ = vc.resolve(args.video)
        out = vc.out_prefix(args.out, tag)
        found = measure(video, args.t0, args.seconds, args.fps, args.rpm, args.max_s, out=out, platform=args.platform)
        print(f"{Path(video).name}")
        print("\n".join(said(found.fields)))
        if args.speech:
            found.fields["speech"] = speech(video, args.t0, args.seconds or args.max_s,
                                            model=None if args.speech == "default" else args.speech,
                                            prompt=args.speech_prompt, device=args.speech_device,
                                            vad=args.speech_vad == "on", raise_quiet=args.speech_raise == "on")
            print(speech_said(found.fields["speech"]))
            ch = found.fields.get("channels") or {}
            segs = (found.fields["speech"] or {}).get("segments") or []
            if ch.get("layout") == "two microphones" and segs:
                ch["speech"] = channel_spans(video, [(q["t0_s"], q["t1_s"]) for q in segs], args.t0,
                                             args.seconds or args.max_s)
                print(speech_channels_said(ch["speech"], segs))
    code = vc.EXIT_NOTHING if found.no_power else 0
    if args.json:
        env = found.envelope("audio", inputs_of(args), None, said=told, exit_code=code, error=None)
        env["inputs"]["video"] = str(video)
        emit(env)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
