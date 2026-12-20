# Handoff: widths per beat (branch `beat-distance`, started 2026-12-06)

This page is for a collaborator, and for the coding agent that works with them. It says what the branch holds, what
has been measured, and what is open. The branch starts from the released 0.6.1.

## The idea

A bird's airspeed, wingbeat frequency, and wingspan are tied together. Across 86 species measured in flight, a bird
flies about 3.3 of its wingspans in one wingbeat, whatever its size. A video gives the same ratio with no range and
no field of view:

    widths per beat = rate across the picture / (width in the picture x beat)

The rate is in pixels a second, the width in pixels, and the beat in hertz (Hz). The rate and the width both shrink
with distance in the same way, so the distance cancels. The flicker of an object says it could be a bird. This ratio
asks whether it also moves like one. In `IDEAS.md` it is row B19.

## What the branch holds

- **`src/mcdonald/bird_beat_table.csv`**: the 86 species. Airspeeds and wingspans are from Alerstam et al. (2007).
  Wingbeats are from Bruderer et al. (2010), and from Pennycuick (2001) for three species. The file's first lines give
  the sources. Bruderer's rows for a subspecies count with their species. So the common buzzard takes the median of
  his three rows, 3.5 Hz (3.4 at sea level). Until 2026-12-08 its row took Pennycuick's 3.63 Hz, because the join
  looked for the species' name alone. The buzzard's ratio went from 2.79 to 2.98, and no median or range here moved.
- **`src/mcdonald/perbeat.py`**: `species` and `spans_per_beat` (the table and its ratio), `widths_per_beat` (the
  ratio in a video), `read_through_a_camera` and `band` (what a bird would read through a camera), and `limits` (the
  band's two ends for the one-sided test, issue #4). `SMEAR` and `smeared` hold a bolometer's fading tail.
- **`tools/perbeat_smear.py`**: measures the `SMEAR` table through `aspect.gauss_fit`, on drawn rods that trail a
  fading tail, and draws the cross behind the note in `limits`.
- **`tools/perbeat_rows/`**: how the rows were built. `join_tables.py` builds the 49 added species from the
  transcribed tables and Protocol S1, and checks them against `bird_beat_table_added.csv`. `data.py` and
  `reference_by_study.csv` hold the PR169 note's 129 rows, one per species and study. Its README says what each file is.
- **`tests/test_perbeat.py`**: 65 checks, each against an answer known beforehand. It needs no video.

No stage calls the module yet, and no report prints the ratio. That is on purpose: the reference came first.

## What has been measured

**The species' ratio.** The median is 3.28 wingspans a wingbeat, and species differ by a factor of 1.25. Birds that
flap without pause read 3.27, and birds that flap in bursts read 3.28. Speed over wingspan alone scatters three times
as much, so the beat is what ties the three together.

**What a camera reads is wider.** The span lies across the direction of travel, so the viewing angle does not shorten
the two together. Seen from the side, the span nearly vanishes and the ratio reads high. Seen along its path, the
speed vanishes and the ratio reads low. `band` draws headings, viewing angles, and wind:

| The camera | 5 % | 50 % | 95 % | 99 % |
|---|---|---|---|---|
| Stands still, looking 10° to 50° from level | 1.4 | 4.0 | 9.4 | 12 |
| Stands still, looking 0° to 15° from level | 0.6 | | | |
| Stands still, looking 50° to 90° from level | 2.3 | | | |
| On an aircraft at 40 m/s | 4.7 | 12 | 27 | 37 |
| On an aircraft at 80 m/s | 10 | 24 | 49 | 65 |

From an aircraft the rate is the bird's motion relative to the aircraft, so a slow bird reads "too fast for its
size". The band belongs to one camera: its low side moves with the viewing angle, and its high side with the
aircraft's speed.

**Labeled birds on a still camera** (`IDEAS.md`, row B19). On a public set of labeled thermal videos, birds read a
median of 3.28 in fitted widths per beat (5 % to 95 %: 1.64 to 5.54). As a way to tell birds from other objects, the
ratio does no better than widths a second alone. Its use is as a check that a beat fits the motion.

## What limits it

- **The width must be the object's own.** A spot no wider than the video's blur reads too wide, so its ratio is a
  lower limit. A spot size set for the tracker is a setting, not a width.
- **The rate must be the object's own.** A camera that follows an object removes motion from the picture, and a
  camera that sweeps past one adds it. Motion "in the picture, as the camera held it" is not motion against the
  background.
- **Both limits push the ratio down** where the camera follows the object. So a reading is a floor, and the test
  has one side: an object can fail as a bird by covering too many widths per beat. From an aircraft, "too many" is
  set by the aircraft's speed (the table above).
- **The beat must be the wingbeat.** A beat taken at twice the wingbeat halves the ratio.

## What is open

1. **A second table.** A collaborator has joined 129 species from Pennycuick (1990, 1996, 2001) and Bruderer &
   Boldt (2001) with Bruderer et al. (2010). Its rows need a person's check against the printed tables, and so do
   ours: both were read from the papers by software. Then join the two, and say where they differ.

   *Joined (2026-12-08), by the table's own rules.* `src/mcdonald/bird_beat_table_added.csv` holds the 49 species the
   table did not, and `perbeat.joined()` reads both: 135 species. Of the note's species, 62 were already in the table
   and kept its rows, and 2 were subspecies of one it holds. 16 are Bruderer birds. Alerstam lists one of them, the
   crag martin, under an older name (*Hirundo rupestris*), and its row takes Alerstam's numbers. Alerstam leaves out
   the other 15, because it took only Bruderer & Boldt's birds in migratory flight (their letter M). So these 15 rows
   take their airspeeds and spans from Bruderer & Boldt, and the file's `bb_status` column gives each row's letter.
   33 are Pennycuick's 1990 and 1996 birds, mostly seabirds and herons. Alerstam lists 3 of them, the great egret under
   an older name (*Egretta alba*), and those rows take its numbers too. The file's `flap_glide` column gives Pennycuick's
   letter for how often each 1990 bird flap-glides. Re-read from Protocol S1's text, all 86 of the table's
   airspeeds, spans, masses and track counts agree with Alerstam.

   | Reference | Species | Median spans a wingbeat | 5 % to 95 % |
   |---|---|---|---|
   | The table | 86 | 3.28 | 2.33 to 4.54 |
   | Joined | 135 | 3.21 | 2.04 to 4.86 |
   | Joined, without Pennycuick 1990 and 1996 | 102 | 3.30 | 2.31 to 4.91 |

   Pennycuick's birds read lower: a median of 2.67 for his 27 added 1990 species and 2.48 for the 6 from 1996. Much of
   that is flap-gliding. The 9 birds he saw flap-gliding most (letters E and F) read 2.03, against 2.77 for those he
   saw flap-gliding least (A and B). Joined,
   birds that flap without pause read 3.11 and birds that flap in bursts 3.48, where the table alone gave 3.27 and
   3.28. The still camera's band hardly moves: its 5th percentile, looking 10° to 50° from level, goes from 1.40 to 1.31
   (1.41 without Pennycuick). Which reference a report uses is open. The Bruderer rows still need a person's check.

   Two questions stand before the joined table can be the default (from the review of pull request #2):

   - **Does the reference depend on size?** The ratio falls with wingspan in the 86 species too: in the logarithm, a
     slope of -0.16 against the logarithm of the span (p < 0.0001). Pennycuick's birds are larger, but at equal span
     they still read 12 % to 17 % lower, depending on how the size trend is fitted. Part of that is flap-gliding (the
     `flap_glide` column). A reference may need to be read at the object's size, which a still camera does not
     give without a range.
   - **Do the two kinds of flight differ?** Joined, birds that flap in bursts read 3.48 and birds that flap without
     pause 3.11. The bursts median moved from 3.28 on four added species. Without Pennycuick's birds a rank test
     (Mann-Whitney) gives p = 0.054, and on the 86 species alone p = 0.07, so it is not yet a difference to rely on.
2. **Known birds on still cameras.** Hold the band to more flyers filmed by cameras that stand still, with each
   camera's viewing angle in the band.
3. **The row in a report.** A row beside the beat, for a still camera and a resolved object only: the widths per
   beat, and the band it is held to. It says "can't tell" everywhere else.

   *Agreed on issue #4 (2026-12-10), and the band's part done.* Only the top can rule a bird out, so it takes the
   least a camera may show of a bird, the body, and the bottom keeps the span: `limits`, with `span_shown` from 0 to
   1 in `read_through_a_camera`. A camera earns one share for both ends only where labelled birds on that kind of
   camera show what it reads. The wind is the band's to set, like the elevation: with wind up to the bird's own
   airspeed, 5 % of birds read above the body's 99 % point drawn with half (5.2 % here). The detector's smear is
   `tau`, a tail that fades behind the object, measured for each camera (the Boson's is about 7.6 ms, `IDEAS.md`
   F20). It matters most where the top is set, by small fast birds: 7.6 ms lowers the body's 95 % point from 13.9 to
   10.3, so `tau` must be the camera's own and is 0 unless given. Still for the row: "at least" where the width is no
   wider than the blur, and both readings or "can't tell" where the beat may be half the wingbeat or twice it. A beat
   read at half puts 37 % of birds above the body's 99 % point. Open: labelled birds moving two pixels a frame or more,
   where the top matters.

   *The least a fit reads (2026-12-20).* The body is not the least. The wings and the body make a cross, a cross is
   rounder than a rod, and its fitted long axis can be shorter than the body alone. How much shorter depends on how much
   of the span shows and on how bright the wings are beside the body. `perbeat.LEAST` holds the least, measured on
   crosses drawn 4 to 16 px long under blurs of 0.5 to 2 px (`tools/perbeat_smear.py --cross`). `limits` takes the top
   from it, with the wings' brightness as the setting `wings`, from 0 (not seen) to 1 (as bright as the body, the
   default). A tail behind the cross only raises what is read, so the table without one is the least.

   The body's 95 % point, for a still camera looking 10° to 50° from level:

   | Wings' brightness over the body's | 0 | 0.1 | 0.25 | 0.5 | 0.75 | 1 |
   |---|---|---|---|---|---|---|
   | No detector smear | 13.8 | 14.4 | 15.4 | 17.2 | 19.7 | 27.3 |
   | `tau` 7.6 ms | 10.3 | 10.7 | 11.4 | 12.7 | 14.5 | 20.1 |

   So the safe default doubles the top, and the test then rules out only what is very fast for its width. Most of the
   rise is in the last step: two thin rods of the same length and brightness fit as a round spot, half as long as either.
   A camera that shows warm bodies and fainter wings would earn a lower value, and with it a test that can rule out more.
   What has to be measured is the wings' brightness over the body's, on labelled birds large enough to show both.
4. **The one-sided test from an aircraft.** The band above assumes the aircraft's speed is known and the camera does
   not follow the object. Hold it to a video where the aircraft's speed is known before any report uses it.
5. **Wingbeat or its double.** Whether the ratio, over many objects, can tell a wingbeat from twice the wingbeat.
6. **What the simulation leaves out.** The video's blur, a bird that climbs or dives, a bird that glides between
   bursts, and an infrared camera that sees the warm body more than the wings. (The smear and the body are now
   `tau` and `span_shown`; the blur stays out of the band and makes a reading "at least".)

## Working on the branch

- Every new number comes with a check against a known answer: a made video, a simulation, or a labeled control.
  A measurement that cannot decide says "can't tell", and that is a result.
- Anything the package prints for people is written for an educated reader outside the field. The field's terms are
  defined once, and each caveat gets its own sentence.
- Run the checks with `python3 tests/test_perbeat.py`. The whole set runs with `sbatch tools/suites.sbatch` on a
  machine with a queue. `docs/agents.md` shows how an agent drives the package from the command line.
- Open an issue before a change that alters what a report says, so that where it lands can be agreed first.
