# tests

Seven suites, answering six different questions.

## `test_measurement.py` and `test_reduction.py` — does this install work?

Portable. Neither needs video data; together they run 207 checks in about a
minute, and they are what to run after installing.

```bash
python3 tests/test_measurement.py        # masks, registration, layers, detection
python3 tests/test_reduction.py          # symbology, kinematics, scale, comotion, report
```

`test_reduction.py` anchors several checks to published values — PR113's
graticule k and omega, PR149's 192–255 kn scale-bar bound, the 8 % small-angle
overstatement the Technical Note quantifies — so a change that would move a
number in a manuscript fails here first. It also pins the behaviours that exist
to stop a wrong number: that a bad track is sigma-clipped, that non-uniform
motion is refused rather than averaged, and that a case report never drops a
NO POWER entry. And whose rate the bottom line says it is: until 2026-09-20
`mcdonald run` printed the sea's screen speed over one frame pair as "The object
moves 340 px/s against the striated" (the object against the sea on those frames
is 599), so a case whose layers stage only looked at the background must not
say "object moves", one that measured the object against each layer must name
the layers, and what `mcdonald layers` prints is checked to be written from the
same fields.

Every check builds a scene whose answer is known by construction and asks the
library to recover it: a known rigid shift, two backgrounds moving at
different rates, striated versus isotropic texture, planted repeated frames, a
compact source on a known path, a redaction block that must be masked beside a
dark scene that must not be. It also checks the packaging contract — that a
run never writes into the installed package, that the catalog is genuinely
optional, and that ffmpeg is present.

`test_measurement.py` also covers `autolink`, the step from hand marks to an
automatic track, on a scene built to be PR113's situation: an object faster
than the linker's gate, larger than the detector's default scale, and weaker
than something else in the frame. Its checks pin findings that are easy to
lose. The detector's scale is *not* the smallest that comes within tolerance of
the marks — a 5 px filter does that on an 18 px disc, on its rim, and the track
then rides the rim — but the one whose candidate sits closest to them. When the
object goes, the link stops; `link_track` alone, on the same candidates, starts
again on the decoy, which the test shows rather than asserts. A mark placed
after a loss is a new seed, linked both ways, and the detector is not run again
on a frame it has seen. And where the forward and backward links disagree the
frames are flagged — that one from candidates written out by hand, so that what
"disputed" means is in the test and not only in the code.

It also opens a clip that ffmpeg draws, without extracting it, stops an
extraction, and lets one finish: what the window's progress bar stands on. And
it watches one without extracting it (`reel.Reel`, what the range chooser
plays): the frames of a seek, of reading on, of 110 steps backward and of the
end of the file are each compared with the extracted frame of the same number.
The drawn clip has a sound track on purpose. It is the sound track that makes
ffmpeg, left to write a constant rate, copy the first frame after a seek and
put every later one a frame out; without sound the check passes with the fix
taken out. A file shorter than its header says is found to be, and one ffmpeg
cannot read is an error said once. And
`mcdonald.propose`, on autolink's scene: the disc that moves is the first
proposal, at its velocity, and the brighter disc that never moves — the
strongest thing in every frame — is not proposed at all; the seeds are places it
was seen, off the frame's edge, and the package's own linker started from them is
on the disc; the gate is generous along a fast track and tight across it; and the
list shown is short where one thing stands out and longer where none does. And
`mcdonald.progress`, which every long loop of the measuring stages goes through:
`pooled` gives what `Pool.map` gives, in order, says how far it has got after
every item and stops at the next when asked; time left is said only once there
is a rate to say it from.

The two-layer check is the one worth watching. It prints what a single
consensus over both layers *would* have said, which is the wrong number this
whole library exists to avoid.

**The lens's radial term** (`test_reduction`'s `test_the_lens_known`, on drawn tracks; `test_camera`'s `test_run_lens` through a
whole case, given afterwards and forgotten; `test_cli`, `test_gui`): k1's normalisation against a camera's fit, distort and
undistort exact inverses, what is refused, an approach that passes through a pinhole at the wrong time, a crossing that
fails and fits drawn back, the scale along the track against the angle swept, a lens-shaped miss said and a real curve not.

**Checks on drawn data read by a traffic light** (`traffic.py`, E20, 2026-11-07; docs/method.md section 48). A check that
counts an event over random draws -- a band's misses, a test's false alarms, a planted signal found -- states its rate and
its draws, and the count is read against its binomial distribution as the Basel Committee reads a bank's exceptions: green
passes, yellow prints a `WARN` line and does not fail, red fails (green while that many or fewer come 95 % of the time at
the stated rate, red past 99.99 %). The suites print how many warned at the end. A WARN is a count that is unlikely, not
impossible: look at it, and look again if it stays.

## `test_audio.py` — does the sound track still say what it records?

Portable, under a minute. `mcdonald audio` reads a sound track the way an accident investigator reads a cockpit
recording. Its 24 checks plant what is known and ask for it back: a four-bladed propeller at 67.75 Hz with the T56's
second tone at 8.13x (PR117's case), a six-bladed one heard as a single line and read as the C-130J only with its
second tone, the codec's frame products named as the codec and never as a propeller, the mains and the 400-Hz bus as
clocks, a series that wanders called neither. The false-alarm check: twenty records of noise alone give no tone at all.
And the command end to end, on a drawn clip with a propeller's sound and one whose sound is silence (NO POWER, exit 5).
The real sound tracks are in `test_golden.py` (`test_audio_cases`).

## `test_stabilize.py`, `test_aspect.py`, `test_waves.py` — the three stages merged on 2026-10-19

Portable, each made of clips or seas drawn here, with the answer known by construction (merged from their branches;
the method is `docs/method.md` §14-16):

- **`test_stabilize.py`**: a small display filmed through a known homography per frame. The display has a reticle and
  a ring, the detector's fixed pattern and fresh grain; the hand wanders, rolls, changes distance and keystones, and
  a frame is now and then repeated. The stage's answer, carried back through the truth, must be one fixed map for
  every frame. Then: a held track is carried back onto the clip; a native recording is left alone; black inside the
  picture is drawing, and a pillarbox is not.
- **`test_aspect.py`**: a dark blob looping on a grainy field. With a steady brightness it must not be called; with
  its brightness following its heading by 25 % it must be. A track that never turns, and a clean circle, must say
  they have no power.
- **`test_waves.py`**: synthetic seas. A wind sea at a known scale must come back within a quarter, on one second
  (the stepped-phase fit) and on four seconds seen obliquely (the shell, along the waves). A narrow swell, and the same
  frames shuffled in time, must be refused. About 4 minutes on two CPUs.

```bash
python3 tests/test_stabilize.py; python3 tests/test_aspect.py; python3 tests/test_waves.py
```

## `test_slew.py` — does a slew give k cos(depression), and say when it cannot? (merged 2026-10-20)

Portable, seconds; synthetic series only (the method is `docs/method.md` §17). A camera holds the ground while the
pointer turns at a steady rate, then slews: c must come back within 2 %, with the hold rate and the elevation's tilt;
a pointer on a 0.45-deg grid within 6 % at every phase of the grid, the forward fit pulled low and the reverse not; a
slew under the grid step, a pointer blind to the slew and no slew at all give no k (a floor or nothing); a gap too long
to bridge is two stretches, one at the slew's start is bridged. The rendered end-to-end check is a tool, not a suite:
`tools/slew_selftest.py` (a video through `symbology`, `layers` and `slew`, about 4 minutes on four CPUs), and the
real-footage known answer is `tools/slew_ptz_check.py` (a broadcast camera with per-frame pan/tilt/focal; needs the
reference data's `ptzslam_soccer/`).

Since 2026-10-20 it also holds the zoom states (`docs/method.md` §17, "Zoom states"): a clip whose field halves at a
burst of blank frames, a slew either side. The automatic windows fall one in each state, c comes back in each (500 and
1000), and their ratio is checked against the imagery's x2; given as x1.5 the check fails and the stage says so;
across an unknown burst the states are on different chains and nothing is compared; a floor from a pointer blind to
the second slew does not refuse the first state's claim (taken as one field it does); a window given by hand across
the step is refused. And the rates: a pointer drawn a frame late is found at a lag of +1, and a pointer that only
curves slowly under a scene that moves on its own (PR076's case) correlates under 0.5.

```bash
python3 tests/test_slew.py
```

## `test_zoom.py` — does the zoom fit find a step across a blank, and say "unknown" where it cannot? (2026-10-20)

Portable, about 20 seconds; rendered scenes only. One textured ground seen at two magnifications, the later view
moved on by up to a fifth of the picture, under the MTS-B's overlay drawn in (a cyan reticle and glyph, black boxes,
white text), with and without a sensor's fixed pattern (a vignette ring and column stripes). x2 and x1/3 must come
back within 2 % and the narrower frame's middle where the view moved to; the same field either side must be "no step"
-- and "unknown" without a stretch to take the fixed pattern out. Each trap of `docs/history/handoff-zoom-slew.md` is a check:
a scene against a blank white frame and two blank frames under the overlay are "unknown", not x1; haze behind a fixed
pattern is "unknown" (with the pattern left in it fits x1 at a high ZNCC); x10 is past the grid and "unknown". The
bursts: three within half a second are one, the first settled frame waits for the gain, and a blank that keeps its
contrast (AARO's Puerto Rico switches) is found by its level. Since 2026-10-27: a frame flat over part of it (a title
card's, a black bar's) must keep every ZNCC within 1 and give the true step or "unknown" (its float32 variance once
read as ZNCC 1551 on PR051's upload); and a x2 with no blank between two frames, found as a step of the picture's
contrast and fitted end to end through `zoom.measure` from rendered frames, is a boundary of x2.00 while a gain step
beside it is no boundary. The real clips are `tools/zoom_check.py`.

```bash
python3 tests/test_zoom.py
```

## `test_horizon.py` — the sea's horizon: found, followed, and the range or height it bounds (2026-10-27)

Portable, about 30 seconds; rendered scenes and closed forms. The dip from 7,000 ft with and without refraction, a ray
just under the horizon meeting the sea at the horizon's distance and one steeply down at h / sin(depression), and a
ray's lowest height (zero when it grazes the horizon). A sea under a sky, the horizon tilted 1.5 deg and the point
given 5 px off it: the line to 0.4 px and its tilt to 0.1 deg; followed over 40 frames while it drifts 48 px and turns,
under an overlay (masked, as the command masks it); a frame of noise has no line. An object 2 deg below the line gets
the range bound at the band's farthest corner (said with its condition, "IF it is seen against the sea"), one above
it a least height, one on it no bound; no height given is no power, saying what is missing.

```bash
python3 tests/test_horizon.py
```

## `test_focus.py` — sharp means far: a floor on range from an object as sharp as a point (2026-10-27)

Portable, seconds; rendered frames. Thirty points of the scene 2 px wide at half their peak on a noisy ground, and the
object either one more such point or a flat-topped disc 9 px across. The points' width comes back near 2 px; the sharp
object gets a floor on range equal to 1.22 lambda / (blur x disc) worked by hand (at 900 px/deg and 3 um, 4.1 km),
said with its condition, and with a 10-cm pupil given, the pupil over the disc; the disc gets no bound and its width
is said; a clip with no points has no blur and no bound. The disc's arithmetic: what an object's width leaves over the
blur in quadrature, never under half a blur.

```bash
python3 tests/test_focus.py
```

## `test_haze.py` — the air as a ruler: a dark object's contrast in haze bounds its range (2026-10-27)

Portable, seconds; frames rendered through BT.709's transfer function. A sky, and an object whose own light is black,
half its sky's, or brighter, seen 5 km off through air of 20-km visibility (Koschmieder). The black one is bounded at its
own range, the grey one beyond it (a bound, never short), the bright one not at all; a black reference at 3 km gives
sigma back, and the object's bound with it; neither visibility nor reference is no power. Video levels are not light: a
grey of 128 is about a quarter of white's.

```bash
python3 tests/test_haze.py
```

## `test_streak.py` — the dash a fast object draws: the exposure, and a flicker inside the frame (2026-10-27)

Portable, seconds; rendered frames, the point drawn step by step while a 180-degree shutter is open. A steady point
crossing at 51 px a frame gives the exposure (half a frame) and no flicker (the F ratio's false alarm 0.33); blinking at
360 Hz, beads along each dash 4.25 px apart, found at 365 Hz at a false alarm of 4e-28; crossing at 2 px a frame, no dash
long enough to read.

```bash
python3 tests/test_streak.py
```

## `test_stars.py` — a point of light against the stars, and no power without them (2026-11-20)

Portable, a minute or two; drawn star fields (the method is `docs/method.md` §104-105). Forty stars on a noisy sky,
filmed by a hand that shakes, zooms 3 % and turns 0.6 degrees, through a lens with a radial term, with a point crossing
at 13 px a second: the point MOVES at its rate within twice its error, every star followed two seconds or more HOLDS
STILL, and the lens's term, the zoom and the turn come back; no lens term is found where none was drawn. The point
hidden twice and a star hidden for a second are each one track again. Noise alone and a lone light on noise have NO
POWER; ten stars are too few to say a point moves at 1 in 20. The same through x264 at CRF 28, and the command on a
drawn video file (`--at`, `--track`, `--fov`, `--json`, exit 5 on noise).

```bash
python3 tests/test_stars.py
```

## `test_camera.py` — the camera's zoom, its events, a track let go; a readout's ticks; a field-rate MPEG (2026-10-20, merged from `flir1` 2026-10-21)

Portable, seconds; synthetic scenes (the methods are `docs/method.md` §20-21). An MPEG-1 drawn at 30000/1001, whose
header gives the field rate, must read as 30000/1001 with a note, the same as a lossless copy that carries the rate. An
object drifting while the picture zooms x2 about a point near the middle: the step's frame, its ratio within 8 % and
its centre within 2 px, and the track in one scale at one rate either side; an object that only grows, one at the
zoom's centre, and a size step with a jump no zoom about the middle makes: no zoom, a zoom with no centre, and one not
confirmed. A rate that steps once: one breakpoint, to a frame, at an event a frame away and not at one fourteen away;
eight steady draws: none; 3000 frames: one, found by the pruned search. The released-track null both ways, and against
the scene (2026-10-28: a ground that slid through the picture while the camera followed, then held still -- the object
let go keeps its motion, within and the same way; three times faster, not; the same speed the other way, 180 deg off;
with no `--after` the release's frame is asked for; a 4/3 pixel aspect read in square px). A readout
drawn with ticks at known frames, one dithering: each to a frame, the rate within 3 %, and a hold cut before the next
tick was due. A track held at the boresight: held, not "not uniform". Since 2026-10-20 (night): a whole case drawn
and run with `--fields` and `--fov-px` (the camera's and the scale's k from them; a field of view given afterwards
moving the camera's degrees; `--fields` with `--fov` refused); a display's black border with a readout drawn right
under its top edge, inside the blocks the masks make, found and timed all the same, and a redaction box on a moving
scene that makes no box of text; letters from fixed text (`HELP`, and `CAFE` drawn with its glyphs touching, cut at
the pitch) and a readout's side read as one where the grammar puts a letter (37L, 38L, 39H). The real clip's checks are
FLIR1's in `test_golden.py`, and GIMBAL's and GOFAST's under `atflir`.

```bash
python3 tests/test_camera.py
```

## `test_drift.py` — does each drift test give the outcome the evidence holds? (2026-10-21; merged from `drift` 2026-10-29)

Portable; scenes built so that each answer is known (the method is `docs/method.md` §34), in the tests' order since
2026-10-28 (the three main tests, then other evidence). Stepped range readouts, timed to the frame, must give a body
holding its height (passes T1) and one climbing at 12 m/s (fails), and with the bearings the straight line's velocity
to 3 m/s; a body drifting with the winds passes T2 from the ranges, a drone crossing the heading at 25 m/s fails, one
at 10 m/s cannot say and one at 4 m/s passes as the drifter does (the rule since 2026-11-17: the nearest sample's
shortfall against two errors of the fit and a model's own error on the difference, 4.8 m/s; until then the rule read
a side, never failed, and that drone could not be said), its edges to the digit, and its pass carrying no verdict. From
the aircraft's own track (an aircraft turning 1.65°/s round the object, its line of sight with 0.1° of noise): the
object's velocity over the ground to 0.4 m/s, its height and climb, the aircraft's own wind and airspeed from its
turn, the same path from the rays given as ground points, and a straight-flying aircraft that cannot say; a drifter
passes T2, a flier at 25 m/s through the air fails, one at 5 m/s cannot say; which winds bear on the object's height
(a model's hours within one of the clip, held at its top level; a sounding that brackets it; a surface report far below
it read but not counted; the profile between that report and the aircraft's own wind). Since 2026-11-02 (the
single-camera survey's F4, F5 and F6): a straight flight fixes nothing whatever the fit's velocity error says -- its
path leaves a line by under 2 m, so the path gate shuts, T1 and T2 say why, a phantom landing with a 0.4 m/s error is
refused all the same, the survey's own phantom trial (20 km off, 80 readings, landed at 2 % of the range and passed
before) cannot say, positions rounded to an arcsecond leave a line by under 10 m and a 30° turn by hundreds, the orbit
opens the gate with a range bound under 0.05; 5-8 readings cannot say and say that 9 are needed and why (the resamples
each keeps, exact: none at 6 or 7, 4.8 at 8, 69 at 9), 9 readings fit with about 69 resamples, `fit_track` on 7 does
not crash; a model wind file with only a 100-m level counts at 400 m and not at 500 or 3,960, the note naming its
levels, and T2 at 3,960 m cannot say. A beat fails T3 only where it
holds across the video; one stretch of many is not counted, and T3 passes on the whole stretch. Other evidence, T4:
pieces leaving the remains at 0.65 of the object's lengths a second at 40° must bound its airspeed under 2 (T4a
passes), at 3 must fail and at 1.5 cannot say; cloud is a strong tracer only at the object's own depth; a steady sink
passes T4b and a 5-m wreck falling at g fails, each read by the quadratic in time and by the track's own speed band
(the wreck's band sees the change and gives no bound, so its reach is a + 3σ); on a drawn track with a slow wander
(range 0.65 s against the bootstrap's 0.5-s blocks, the Yemen remains' case) the band's bound on a steady change of
speed is over three of the bootstrap's errors and sets the reach; a reach of 15 m passes and 8 m cannot say (the pass
needs 10 m since 2026-11-02), a 10-m or a 20-m body's measured fall fails (the fail rule's own 20-m constant, tried
first); T4 fails on a failing part and passes on a passing one, and a pass on
the remains alone carries no verdict. Then the verdict's rule, and the known answers, each from its
inputs and then by the command line on its clip when `$MCDONALD_DATA` holds it (skipped otherwise; the clip gives the
frame rate):
Hellfire/Yemen (`golden/hellfire_drift/`), every number of the case to its rounding, every test passing, T4b's reach
16.5 m ("about 17") by the remains' band (-0.17 ± 0.14 L/s², a steady change over 0.45 would have shown) beside the
quadratic's -0.08 ± 0.06, the pieces' bands 0.79 and 0.62 L/s within 10 % of the lines';
AARO's Puerto Rico lanterns (`golden/puerto_rico_drift/`: 7.3-7.4 m/s toward 240°, 181 m above the field, T1 and T2
pass, T3 passes on the whole stretch (its one-window beat not counted), T4 cannot say, tentative drift); Santa
Barbara's Huey, a helicopter known to have hovered in calm air (`golden/santa_barbara_drift/`: T1, T2 and T4 have
nothing to run on, T3 fails on its rotor's held 10.645 Hz, not drifting); Puerto Rico's gates (its path off a line by
855 m, bound 0.0025, 14 winds counted as before, the model gate's p 0.054 reported). 126 checks, about 2.5 minutes
(Slurm 19899, 2026-11-02).

Since 2026-11-17 (the drift paper's release; method §66-68):
- *Cameras on the ground* (`--rays`, `mcdonald.sightlines`; §66), drawn only: three cameras 2 and 10 km apart read a
  drifter and a flier at the same instants (the path, T1 and T2 with no video and no frame rate); one camera, and two
  45 m apart, are refused in the cameras' words; a camera's own pointing error in azimuth and in elevation is carried
  and one constant for all is not enough; each camera's own scatter and its share of every resample; the command line
  with ISO or unix times and no video, the winds' hour from the rays' own; the aircraft's route untouched, and the
  two inputs one fit where the cameras share a reference.
- *Planted fliers* (`mcdonald.fliers`, `--plant`; §67): on a drawn orbit round a drifter, plants at zero airspeed
  pass 16 times in 16 and the rate stated is the count, plants at 40 m/s fail in every direction, plants at 10 m/s
  cannot be judged, the case's own rays planted again come out as the case (outcome, airspeeds needed and tolerance),
  the same seed gives the same result to the last digit in one process or two, and the winds are ridden in turn; no
  plants and the reason for a straight flight, six readings, no wind that counts and a failed case asked to lend its
  own motion as the air; through `measure` every other field is the same with and without `plant`; by the command
  line on the lanterns (skipped without the clip) a drifter passes 8 in 8 and 40 m/s fails 8 in 8. And on three drawn
  cameras of unequal scatter, with the rays handed to every fit caught on the way: each ray of each plant keeps its
  camera and the size of its own miss at its own reading, a reading's two misses take one sign drawn afresh, the
  poorer camera stays the poorer, every fit is handed the cameras' pointing error; through `measure` and through
  `mcdonald drift --rays ... --plant` with no video.
- *T2 from the lines of sight, the two rules of that day:* a body 110 m/s through the air whose velocity is known to
  6 m/s fails (the fail rule before the velocity's gate), one 20 m/s through it and a drifter get the gate's own
  words and fields, the edge is the whole tolerance plus 10 m/s, from cameras too; a model's own error is 2 m/s: a
  cloud 2.2 m/s off a model's winds passes, one 3.5 m/s off (which passed at 3 m/s) cannot be said, and the wind in
  which holding still "fits as well" is a 2 m/s one.
- *T2 from the ranges against soundings* (`tools/wind_model_igra.py`; §68): the tool on a drawn station (the reader,
  a model that holds the sounding's winds, a drifter passing on every heading, bodies crossing at 25 and 50 m/s
  failing either way, at 10 m/s not said, at 5 m/s passing, and the rule before still given by the tool); its table
  of the model's error on the real soundings (`golden/wind_model_soundings.csv`), with the allowance `WIND_DIFF_ERR`
  held to the stations it was set on and to those it was not; and the built rule's scores on the stations it was
  not set on (`golden/wind_model_t2_ranges.csv`: drifters 96.8 %, bodies at 5/10/25/50 m/s passing 94.8/82.9/29.8/
  13.8 % and failing 0/0/22.7/72.2 %).
- *The verdict:* T2 is a strong test only from lines of sight; a pass from the ranges alone is "cannot say" with the
  reason saying so, and beside a tracer the verdict reads "passed T4a and failed none" (the Yemen clip).
- *T3 from several cameras* compares another camera's floor as measured, not rounded to a whole per cent (a 4 % beat
  against floors of 1.3 and 1.4 %).
- *T3 says the band it listened in* (drawn envelopes, each judged with the record of its band and without): the whole
  band of a video whose clock is its frame rate; a band cut short by a cadence, with why; a cadence by most of its
  blocks and one with a period; a pass on one stretch; a fail and a test without power, as before; an envelope that
  records no band, as before (the Yemen clip's sentence is held to the letter, and PR051's second leg's with its
  band); several cameras: one band, differing bands with what each other camera's own test said, every camera cut
  short, a camera without power or without a record, and a beat taken back from above another camera's band. Nothing
  but the readings differs with the band recorded.
- *T3 says where a beat was seen and given to the track* (drawn envelopes as `flicker` writes them with its control
  against the track's own jitter, each judged with `jittered` and without; method sections 34 and 69): one camera's
  pass names the beat, its strength and the share it kept, and does not quote a floor beside it; the outcome and every
  number are the envelope's; a band cut short is still said; a record given to the track does not hold where another
  object of the envelope beats. Several cameras: every camera whose beat went to its track is said, whichever camera
  leads, jitter defined once, and the list of bands gives no floor for it. The rule: such a record does not agree
  with another camera's held beat, and its camera takes one back only where that beat is three times as strong as
  the one it set aside. Without the field every reading and outcome is as before. Fifteen deliberate breaks, each
  caught by the check meant for it.
361 checks, about four and a half minutes on four CPUs of arthur (2026-11-17; 276 s with the machine busy). Most of
that is the runs that keep the stage's own 2,000 resamples a fit, about 6 s each: the lanterns' planted fliers by the
command line (17 fits, about 55 s), the cameras' command-line runs (30 s), PR051's two fits and the lanterns' two.
The tests that go through the stage without checking that count take 60 or 200 resamples (`resamples(n)`).

```bash
python3 tests/test_drift.py
```

## `test_tether.py` — does a hanging thing's swing still give its line?

Portable, about a minute. `mcdonald tether` asks whether something is tied to the
object and swings; a pendulum's period read off the video gives its line in
metres with no range and no field of view (`docs/method.md` § 6). Its 78 checks
are built the same way as the two above, with the answer known by construction:
a period becomes the line it was made from; a planted companion is told from the
frame's edges and from the scene; the overlay's strokes are masked and a dark
line is not; repeated frames stay out of the series; and a window under two
cycles is said to be tentative. Since 0.5.2 it also holds the stage's four fixes.
A drawn slow wander that the two-cycle rule alone calls a pendulum of 2.12 m is
refused by the wander null, and a pendulum drawn under the same wander is kept. A
companion straight above the object, whose angle sits at ±180°, reads as the same
pendulum. A feature tied to the object, a piece of the scene and a mark on the
screen are told apart by whose motion they make, with the track's own error on
all of them. And three drawn clips go through the whole stage: a companion that a
stronger spot of the scene passes, 9 px away and right over it, is found again on
every frame where it hangs; a pendulum is followed along its swing and gives its
period; and where nothing is tied the record holds no swing, and the finding says
the ring that was searched. Since session 23 it holds the stage's first answer too,
"does something hang under it?" (`docs/method.md` § 55): a drawn dot under the
object hangs, whichever end of the pair the track sits on and whether it swings
or not; level with the object it is beside it; nothing tied is said of the ring
and of the object's own picture; an object that hardly moves on the screen, or a
picture that turns by more than the gate, is "cannot say". The companion's place
read against the object's own picture comes back to a tenth of a pixel on a plain
sky. A bar that starts at the object and points down the picture is a line that
starts at it, a bar through the object is not, and a bright stem that the stroke
mask takes with a bright head is given back to that reading. The scene's own
turn and scale are read back from a turned picture, and a scene with depth
sliding past (a shear along its motion) is not read as a turn. And PR135's six
recorded birds, as fifteen pairs, do not hang. It runs with the suites here
(`tools/suites.sbatch`) and on the Mac and Windows runners.

```bash
python3 tests/test_tether.py
```

What it does to real clips is `test_golden.py`'s tether cases and the table in
`docs/method.md` § 6: PR071's steady string, nothing tied on PR055, the swing on
WA9ONY-5 (`docs/tether-validation.md`), and since 0.5.2 the cases its defects were
found on: AARO's known balloon PR-004 (the companion, and no pendulum), PR105 (the
companion never followed away), PR077 object 1 and PR135 object 2 (no pendulum on
a bird), PR149, PR29 and PR28 (nothing tied, nothing in the record, the ring
said). The gate's numbers were set against a null, which `tools/tether_null.py`
rebuilds from the reference-data folder (`tether_null/`), and the swing's
threshold on drawn wanders (`tools/tether_wander_rate.py`). The hang answer's
goldens ride on the same cases: WA9ONY-5 and PR-004 hang, PR105's lower point
hangs, PR28's stem is a line that starts at the object, PR071's string hangs,
PR135's neighbour is beside it, and PR055, PR077, PR149 and PR29 have nothing
tied; `tools/tether_null.py stage` and `hang` count the four answers on the null.

## `test_golden.py` — do the real clips still give the published numbers?

Needs the video files, which are too large for the repository. They live in
the **reference-data folder**: `$MCDONALD_DATA`, or `data/mcdonald` beside the
repository when that is unset (`/models/data/mcdonald` on merlin). Its
`README.md` lists every file and where it came from; `tests/reference_data.py`
is the one place the tests and `tools/find_rank.py` look for it. A PURSUE clip
that is not there is looked for where the active catalog keeps it (the folder
`mcdonald` downloads into). A case whose video is nowhere skips, and says why.

```bash
python3 tests/test_golden.py             # ~5 min: a 200-frame window of PR144
python3 tests/test_golden.py --full      # tens of minutes: the whole clip, and the exercises
python3 tests/test_golden.py --exercises # the default run and the exercises (PR44, PR149, PR113: ~40 min more)
python3 tests/test_golden.py --aaro      # seconds: the AARO scorecard alone (it runs with the rest too)
```

`--aaro` holds AARO's resolved cases run blind (docs/method.md section 46; ROADMAP 0.5.0) as a regression
with nothing measured again: each case file in the data folder's `aaro/blind/` is read back (`Case.load`), and
every object's conclusion label, every run's verdict and the agreement of record with its exact interval must be
those of `golden/aaro_blind.json`, the scorecard of record (`tools/aaro_blind.py` prints it). A change to the
report's conclusion that moves one of them fails here; the scorecard, the method's table and the data folder's
README then move with it. It skips, saying so, where the case files are not there.

`--exercises` runs each page of `docs/exercises` as a tester would on the command
line: the page's `look` and `run` lines as written (with `--json`), and between
them the line `look` prints to take its first row, which must be the line the page
shows. The report must start as the page quotes it, word for word. The video is
placed in a storage folder of the test's own, so nothing is downloaded. Testers
check their own work against these pages, so a change that moves an answer fails
here, and the page changes with it. That every page is listed, offered in the
issue form and shows only real commands and options is `test_reduction`'s.

It first takes PR113 from the Technical Note's two documented clicks to the
four vendored positions the published 142 px/frame was measured over (about a
minute): the detector chosen from the marks, a 142 px/frame object acquired, and
the track within 0.05 px of `golden/pr113_transit_curated.csv`.

The default run then measures frames 300–500 of PR144 and compares against a
baseline recorded on 2026-09-19. It reads the numbers as fields from
`layers --json`, checks that the prose printed beside them is those fields
rounded, and passes `--fresh`: `layers` keeps its templates beside the frames,
and a run that finds them there takes 25 s and tests no registration at all —
which is what this test had been doing on the machine it was written on. `--full` runs the documented whole-clip
command and compares against the published values in `docs/method.md` § 4.

The object track is vendored in `golden/pr144_track.csv`, so only the video
has to be found.

PR051's upload (the reference-data folder's `pr051/`) is the known answer for a
scene measurement on a picture that repeats and catches up over terrain
streaked across the picture: `layers` on pairs of whole frames over 5.0-9.5 s
of its first framing, the overlay boxed by hand, chained by `slew.scene_path`
and set against TGT A's motion across the line of sight read off the data bar
every 0.5 s (`pr051_databar_track.csv`). The chain must hold in one stretch and
rise within 10 % of the bar's path (method §31: it needed each template's own
error to chain at all). The same upload over 70-76 s is the known answer for the
released-track null against the scene (method §20, `camera --scene`): the ground
held still while the gate held the object (the camera not turning against it,
under 3 square px/s), the object's walk out of the gate from its blink crosses
the ground at 0.0070-0.0090 deg/s, up and to the left, and the dash after it is
the fastest stretch; the track is `golden/pr051_release_track.csv`.

The flicker stage is held to its controls, both ways: the birds keep their beats
-- PR135's six on the paper's tracks as one flock, each within a quarter of a
hertz of the paper's (7.85, 7.38, 7.85, 7.11, 7.64, 7.60), and Galileo's five
flyers within half a hertz of the paper's (flyer 5 as 3.9 Hz with its double
7.8) -- and the things that are not birds have none: PR23 on the track the
window's one press followed (`golden/pr23_object_track.csv`; it crosses a hot
roof at frames 131-138, and was once "a bird" at 2.1 Hz), and the WA9ONY-5
balloon. The flyers' clips are in the reference-data folder's `galileo/`
(`MCDONALD_GALILEO` names another folder), the balloon's in `footage/`
(`MCDONALD_FOOTAGE`); their tracks, `galileo_clips.csv` and PR135's
`pr135_tracks.csv` are in `golden/`.

And two helicopters whose lights flash (`flicker`'s item 13, method §19).
Svanström V_HELICOPTER_054's white light is a train at 1.00 Hz in its
brightest pixels, and its dark body hides it from the aperture's sum.
V_HELICOPTER_030's red light is a train at 0.74 Hz in its reddest pixels.
Neither is shared by the background beside it. The clips are in the
reference-data folder's `svanstrom2021/`, their labelled tracks in `golden/`.

### Changing a baseline

A golden number changes only when the measurement genuinely should have
changed. If one moves, find out why before updating it: these are consensus
medians over dozens of templates, and a broken mask or a mis-set zero-exclusion
zone moves them by tens of pixels per second, not by ones. Record the reason in
the commit message — some of these numbers have been published.


## `test_published.py` — can we still produce every published number?

Walks the quantitative claims of the Technical Note (JAIS 2026-08-I012054) and
the PR144 working notes one at a time. Most need no video — they are the
reduction applied to already-recorded tracks — so it runs in a second.

```bash
python3 tests/test_published.py
python3 tests/test_published.py --tracks DIR   # recorded tracks from another folder
```

The recorded tracks it reduces are vendored in `golden/`.

A failure here means a published number can no longer be produced by the code
that is supposed to produce it. That is a retraction risk, not a test nit.

Two findings it pins deliberately, because both are easy to lose:

- **PR149's "43 frames spanning 3.2 s"** is the exit timestamp, not the
  duration; the tracked interval is 2.70 s (n = 17 → 98). And **"straight to
  2.6 px rms"** is the x component alone — the workup recorded 2.6 px (x) and
  3.4 px (y), so the 2-D scatter is 4.2 px.
- **PR113's 142 px/frame is not regenerable from `pr113_transit.csv`.** That
  file is a per-frame component dump ordered by area with no column saying
  which component is the object, so a blind refit returns 52 px/frame off
  unrelated blobs. The number comes from the object's displacement over
  e048–e051, recorded only in `pr113_track.py`'s docstring. Reproducing it
  needs the frames plus that hand identification.


## `test_cli.py` — can the whole job be done from the command line alone?

Portable: ffmpeg, no video data, about a minute. The third shell, held to the
windows' standard. It runs `mcdonald <command>` as a subprocess, so the exit
code and a stdout with nothing on it but JSON are the real ones, on
`test_measurement`'s planted clip written out as a lossless (FFV1) video: a disc
on a known path, and a brighter decoy that never moves.

```bash
python3 tests/test_cli.py
```

It does what an agent would — look, ask the detector, place marks with `--set`,
link, read the answer — and holds the command line to this: `look`'s overview
tiles are the frames their labels say (each is compared with the true frame and
its neighbours), and it extracts nothing to make them; the planted object is
among a frame's candidates and is *not* the strongest, which is why choosing is
a judgment and not a sort; a position read off the enlarged view is a position
in the clip, to the pixel centre (one red pixel, as `test_gui.py` asks of the
windows); a mark placed with `--set` is an agent's in the JSON, the CSV, the
automatic track's header and above the case report's bottom line, and never in
`by_hand()`; apart from `how`, the file is the one a window saves from the same
marks; the link follows the object for as long as it is in the frame and has no
concerns, and one made from marks on two different things has some; every
command prints the same envelope, with its numbers as fields (`kinematics
--json` gives the planted rate as `v_px_per_s`, and `run --json` has the same
number to the last digit, because both call one function; `layers` on under a
second of clip says so in `no_power` rather than printing an empty table); and
2, 4 and 5 are exits with a sentence, not tracebacks.

**More than one object** (`test_several_objects_are_a_case_each`, 2026-10-06): on a
second drawn video with two discs (`TwoPlanted`), each disc's marks in a folder of
its own and `run --each` on the folder above them: a case of each, in turn, into
its own folder; one page that lists them with each track sheet not yet looked
at; an object measured in the queue has the same fields, to the digit, as that
object measured alone with `run --marks` over the same frames; `report
--i-looked` on one case brings its line on the page up to date; a second `--each`
measures nothing again; `--each` with `--marks` is refused with exit 2, and a
folder with no object in it is exit 5 with what to put there. Since 2026-10-08,
`--objects 3` on the second run: the list's first line holds the count against
what was followed ("You looked for 3 objects: 2 were followed; 1 was not
found"), `report --index` remembers it, and `--objects` without `--each` is
refused with exit 2.

**Known afterwards** (`drive_known_afterwards`, 2026-10-09): on the case measured
from the agent's marks, `report --fov 30 --range 8046.72` works the speed out
again, and its scale and kinematics fields, its conclusion, and the report from
the conclusion through what is missing are those of `run` told the same from the
start, to the last digit; nothing else in the case changes, it keeps what it was
told (`known`), and the command is in Reproduce; `--forget range` takes the range
and the speed away and keeps the field of view; giving and forgetting one thing
at once, or `--diameter` (which changes more than the speed), is exit 2; and
`report --help` lists every option that can be given afterwards.

**A case started over** (`test_a_case_started_over_is_set_aside`, 2026-11-22): a case as the commands make it --
the whole video's marks, link and report, two objects' folders and their list, a segment with marks of its own --
with a stranger's notes, a PDF under a name of its own, zoom states and a shared file's thread beside it.
`mcdonald clear DIR --dry-run` changes nothing and names what would move: the folder's listing as the commands left
it. `clear DIR` moves exactly those names into `earlier/<date>_<time>/`, every file to the byte and the time; the
other segment's folder, the frames, the video, the notes, the zoom states and the thread are as they were.
`segments` lists the other segment alone, `run --each` finds no object (exit 5), and `share` sends nothing from
`earlier`. Asked again with nothing saved it says so and exits 0. `clear VIDEO --n0 --n1` finds the segment's
folder; `--delete` removes for good and leaves what was set aside before. On the function alone: two starts over
in one minute are two folders, and where a move fails the ones made are put back.

**Two found objects said to be one** (`test_two_found_objects_said_to_be_one`, 2026-11-22): on the two-disc video,
the first disc marked in two folders (one frame marked in both, 4 px apart) and the second in a third.
`run --each --same 1,2` makes the two one object before it measures: four marks, each with the reason it was
recorded with, object 1's mark kept on the frame both had, the frames it was seen on carried, the record of who said
so in the marks file, the two old folders whole under `earlier/`, and nothing deleted. Its report says above the
conclusion that the objects were made one and that the track passes through the marks of both; the list says so on
its line; no other case's file has the field. Joined then with the other disc, the report says "The track does not
join them at frame 15", and that objects 1 and 2 had been made one before. A group's member, a group whose member is
an object, a number that is no object and `--same` without `--each` are exit 2 with a sentence.

## `test_share.py` — does one file to send someone open where its sender left off?

Portable, needs ffmpeg and no video data (test_cli's drawn clip); 25 checks in about three
minutes. A shared file (`share.py`, 0.2.18) is held to what it promises: what goes in comes
out (the marks, each still saying who placed it, the tracks, every object's folder, the files
sent with it, the stretches to look at and the thread of notes, oldest first); the video is
named by its file's name, size and SHA-256 and found again, never carried, and a different
file of the same name is said to be different; opening never writes over anything and refuses
a name that would land outside its folder; an answer carries the thread on; an agent's file
made from tracks alone says it is an agent's; and `share make`, `share show` and `share open
--no-window` each work with `--json`. Since 2026-10-16 it also holds the comparison that
`tools/rerun_cases.py` makes between a case file's report and a fresh measurement of it:
the same numbers made another day, by another version, in another folder, differ in nothing;
a number that moved, a test that lost its NO POWER, or a path to a different file is a
difference, named by where. Since 2026-10-17 that comparison is the package's (`mcdonald.rerun`)
and an installed command, `mcdonald share rerun FILE`: a case measured on the drawn clip, shared,
reruns to its numbers with exit 0, and the same file with one number in its report changed
does not (exit 1, the difference named).

## `test_sweep.py` — does the beat sweep's pass still decide as it did?

Portable, Python and numpy only; 10 checks in a second. The parts of `tools/sweep/` (ROADMAP.md
0.3, objective 9: the whole-video beat pass as scripts anyone with the videos can run) that
decide something: the windows a video is cut into (PR073's eight, as the pass cut them); Find's
proposals made objects (one seen in two windows is one, a dark and a bright one never are); the
strict list (windows that come back apart at one frequency, or a whole track over its drift at
5 %); and the held-out third, drawn again from its seed and left out of the summary until the
gates are frozen.

## `test_controls.py` — does the flicker stage still hear the controls as it did? (2026-11-07)

The controls harness (ROADMAP.md 0.5.0; docs/method.md section 44). One of everything, judged from
saved curves in a minute or two and with no video: what `flicker.judge` was given when each control
was measured from its video (the curves of the object, its background apertures and its lights, its
size and track, the planted dots of the encoding control), kept in the reference-data folder's
`controls/curves/` and judged again under both beat rules. `golden/controls.csv` says what each one
is and what it must give: birds keep their beats (the Galileo flyers, PR135's flock, a distant, a
medium and a close bird of the labelled infrared set), non-birds get none (a drone, an airplane and a
helicopter of the set, a distant one of each; the WA9ONY-5 balloon, PR23, PR055, PR071), the strobe
helicopters keep their trains, the one false alarm of record stays as it is (HELICOPTER_024; until
2026-11-17 there were two: HELICOPTER_043's beat follows its track's own jitter and is held to a
non-bird's silence since, method section 69), NO POWER stays NO POWER. Every replay must also give the outcome its video gave, the hertz to a thousandth.

Beside each control, the exact bound its outcome gives (B28): a silent negative control bounds the
false-alarm rate only under 97.5 %, four under 60 %. So the sample is a regression, and the rates come
from the whole set: `controls/svanstrom_tracks.csv`, every one of the 432 labelled tracks
(`tools/controls/`), whose rates are held to RECORD with their exact and by-clip intervals -- each
false-alarm rate with its exact upper bound, the coverage (the share answered) by class beside it,
and the rates by stratum of what a clip offers (length, size, contrast, distance, frame rate) -- and
each sampled track must give its own row of it. It also says which of `test_golden`'s checks and which
exercise answers are controls (an answer from outside the tool) and which are regressions; prints
the exotica list (T9: what is held, what is missing); and holds the ledger of looks at the held-out
third (`tools/sweep/looks.tsv`, B17) and the agreement stated as a difference with a by-video interval.
Without the reference-data folder it skips the curves and still checks the rest.

After a change to the photometry (what the curves are, not what is judged from them) the saved curves
are stale: `tools/controls/README.md` says how to make them again.

## `test_plant.py` — does `mcdonald plant` write what its truth table says? (2026-11-13)

Portable, about a minute; no video data. It needs an ffmpeg with libx264 and says so where there is none. A drawn
video (a textured scene drifting 2 px a frame under a redaction block, with grain, through libx264) has six objects
planted in it. After the encoder each is within 0.25 px of where the truth table has it (the median; 1 px at most),
at 0.75 to 1.15 of its contrast and 0.75 to 1.25 of its width, read on the planted video less the control. Two runs
with one seed are the same file, byte for byte; with nothing planted the file is the control's, and the control is
the drawn video to an encoder's error. Nothing is written under the block; an object brighter than the picture is cut
at its ceiling and the table says so. The scene's drift is read to 0.15 px a frame, and an object planted with the
scene moves as it does. A planted file says what it is (its tags, `clip.planted`, the report's first lines) and is
refused where it could pass for footage. The lights are what they are called; a draw does not depend on what follows
it. And end to end: Find lists the planted objects that move against the scene, not the one planted with it, and none
of them in the control.

```bash
python3 tests/test_plant.py

## `test_beat.py` — do the readings beside the beat say what they should, and leave the call alone? (2026-11-13)

Four readings of `mcdonald flicker` that report and never decide (docs/method.md section 59), each on drawn data with a
known answer. **The beat in the position** (`beatpos`): tracks drawn from a wander and jitter with no rhythm are given
one about one time in a hundred; a planted wobble is found at its frequency, with its amplitude; a rhythm at the codec's
own rate is the video's, and a wobble under it is found all the same; a video that holds every third picture is not
read, and says why; a point that bobs as it beats carries its beat in
its position and a point whose brightness alone beats does not, through the stage; a camera's shake is in every member's
track and in none of their differences, and it leaves a track taken against the registered scene; and the trap -- a
brightness that beats over an uneven background leans a light-weighted centroid with no motion at all -- is held to the
background's own level. **A line in a look-alike band** (`beatlines`): a 4.4 % line at 10.5 Hz behind an 8 % drift is
found, with its chance; a line the background shares is not the object's; curves with no line are given one about one
time in a hundred; a track too short says NO POWER. **The shape of a beat on a look-alike** (`beatshape`): a beat of one
depth is not said to change and one that deepens is; a blob whose brightness alone beats has no line in its width
outside a fixed core where a planted change of width shows, one whose width beats has, and a point or a clipped blob is
NO POWER. **The mark's base rate**: 70 % of the band at 30 frames a second, all of it at 60. And **the call is as it was
without them**: three drawn clips measured with the readings and with them taken out give the same call, the same
fields, notes and result lines, the readings only adding.

**And one reading that does decide: the track's own jitter** (2026-11-17; method section 69). A steady ragged patch under
a track that hops half a pixel beats over its whole track without the reading, and with it the beat is the track's
(`jittered`, "no beat of its own", a note saying what would show one). A spot that beats under the same hop keeps its
beat, and so does a bird whose track bobs with its wings. Drawn curves made by where the disc sits are the track's 40
times in 40; a beat beside an unrelated jitter is kept 40 in 40; a jitter in time with the beat at the beat's frequency
only is kept 40 in 40, where a fit with the beat left in keeps none. Each was made to fail once.

```bash
python3 tests/test_beat.py        # about two minutes; no video data
```

## `test_gpu.py` — is the graphics card's arithmetic the CPU's? (2026-11-12)

Portable, about a minute; no video data, and no graphics card needed. Since 2026-11-12 the steps that match one
frame against another can compute on an NVIDIA card (`mcdonald.gpu`, `docs/method.md` § 52). The CPU's arithmetic is
the reference and is not touched: the card's version of a routine stands beside it, and this suite holds the one to
the other.

The card's routines are written against three modules a `gpu.Card` carries: an array module, its FFT and its filters.
On a card they are CuPy's. Here they are also run with NumPy's and SciPy's in their place (`gpu.stand_in`,
`MCDONALD_GPU=stand-in`), so the same code is checked on GitHub's runners, which have no card. Where the process has
a real card, every comparison is made on it as well, and a `NOTE` line says so where it has none. In a batch job
that means asking for the card: `sbatch --gres=gpu:1 tools/suites.sbatch` runs every suite with the card's arithmetic
wherever a stage has it, which is how the goldens are held on both.

What it checks:

- **The choice and the rules.** `MCDONALD_GPU` (`mcdonald --gpu`, Preferences): none, the first card, a card by name
  or number. Inside a Slurm job a card is used only if the job was given one. A pool's worker never computes on the
  card. `mcdonald setup` says which card computes. `found`'s cards say which mcdonald can use (an NVIDIA card with
  CUDA's library), which is what Preferences offers.
- **The add-on, installed for the person** (`mcdonald.addon`, 2026-11-13; Preferences' button and `mcdonald setup
  --install-gpu`). Which build a computer takes, from what its driver says: CUDA 13's only where the driver runs
  CUDA 13 and every card is one its libraries still run. pip is given CuPy's own requirement and a constraints file
  that pins what is installed: no upgrade, nothing of mcdonald's. Its progress is counted in megabytes; no network, a
  package that would have to be replaced and a full disk are each said in a plain sentence; a stop while it downloads
  ends pip. The process that installed it finds the package without starting again. pip is stood in for
  (`pip_stand_in`): no check installs anything or uses the network. test_gui's `drive_the_add_on` holds the window's
  side with the same stand-in.
- **The band-pass** on the card is the CPU's to the last bit: it does SciPy's own arithmetic there.
- **The shift field**, every template of a pair in one batch: the same templates keep their rows as on the CPU; each
  shift is within 0.01 px and a hundredth of the template's own error; a pair's agreed shift is within 0.001 px. On
  cloud and on streaks, with masks, near the frame's edges, with the zone about zero left out and allowed, with a
  reach larger than the frame, with 64-px templates, and with some rows of templates only.
- **The spot detector's** response is the direct sum's, and the same spots come out in the same order.
- **A card short of memory** takes a pair in several batches, and one that runs out halves what it sends: each
  template's numbers are the same to the bit. **A card that stops** is said once on stderr, and the CPU's own
  numbers come back, then and for the rest of the process.
- **One thread talks to the card.** A pass made as the window makes one, in a thread of its own with automatic
  collection off: on a real card the arithmetic is done in the thread "mcdonald-card" whichever thread asks, and
  the cycle collector runs in no thread but the main one, through the passes, the plans let go and the threads' ends.
- **A case says what computed it**, its report and a command's `--json` say so, and `rerun` measures a CPU's case on
  the CPU and holds a card's to the card's agreement. The card's templates are kept beside the frames apart from the
  CPU's.
- **The stages, whole**: `layers` (both its rounds) and `integrity`'s background motion on two drawn clips, one
  sliding and one held nearly still, by the CPU and by the card's code with the frames read ahead by threads
  (`progress.Ahead`). The same pairs are read the same way and the rates agree to 0.01 px/s. A stage whose card stops
  part-way hands the pairs left to a pool of CPUs (`forensics.pooled_or_on_card`).

The tolerances are not "to the last bit" for the shift field, and the suite's docstring says why: the correlations are
single precision on both, by different transforms in a different order, so the maps differ by a few 1e-7; a template
whose peak is nearly flat along a streak turns that into 1e-3 px along the streak, where its own error is a thousand
times larger.

## `test_unknowns.py` — what a track says with none of the four unknowns, and which to ask for (2026-11-13)

Portable, about half a minute; no video data. Three readings added to the kinematics stage and the report
(`docs/method.md` § 61), each held to answers worked by hand:

- **The class table** (`class_envelopes.csv`): every number has its source beside it; an approach speed is 1.3 stall
  speeds; a row with no greatest speed still gives its class a length.
- **Speed in body lengths a second.** On drawn bodies at fifty aspects the rate over the largest extent is never above
  the true speed over the true length, and equals it wherever the body's own length shows longest. A lower limit
  excludes a class only from above, and only past the tail wind the table allows. No reading where the camera moved, and
  no class from a blur.
- **A turn as a load factor.** The turn rate from a drawn loop (the same at any tilt) and from a bend, with the band
  the unknown tilt gives it (held on 200 drawn arcs); the fastest each class could have flown the turn; the class that
  cannot fly that slowly; no reading from a track that swings about with no loop claimed. Galileo flyer 4, a bird over
  a camera that stands still, is the known turn.
- **Which unknown to ask for.** The chance that the speed is under 30 m/s, with one unknown, against the formula under
  each of two ways of weighing what is not known; with two unknowns, the bits each would settle against an integral;
  an unknown is ranked first only where the two ways agree. The report's table under the four unknowns.
- **The camera stood still, given** (`--still-camera`, § 131). The word weighed against what the layers step saw: no
  layers step and a picture that held still take it; the background moving in most pairs, or by whole blocks of frames
  under a fixed pattern, disagree, and that is said. On flyer 4's track: both readings speak where it holds, the
  camera's speed is 0 among the four unknowns and in the table of what to ask for, the paragraph says the word first and
  drops its hedges on the camera's motion; where the pixels disagree neither reading is made. Nothing given, nothing
  of it is in the case.

Checks on drawn data that count events state their rate and their draws (`traffic.py`).

## `test_gui.py` — do the marking windows do what their keys say?

Portable, no video, about three minutes (the Qt window's child measures three
cases). `MarkSet`, where the marks live, is
covered headless in `test_reduction.py`; this covers the two windows over it.

```bash
python3 tests/test_gui.py                 # the Qt window, and every matplotlib backend that opens
python3 tests/test_gui.py PySide6 TkAgg   # just these
python3 tests/test_gui.py --on-screen     # on the desktop rather than Xvfb
```

**One list of checks, two windows.** A small rig per front end turns "press
this key" and "click at these image coordinates" into that toolkit's own
events, and the same checks then run against both: stepping, two clicks →
velocity, classes, zoom about the cursor, pan, save, reload, quit. The harness
then compares the marks files the two windows wrote from the same clicks; they
agree to 1e-13 px. That is what stops two front ends drifting apart.

Events go in where real ones do — `fig.canvas.callbacks` for matplotlib; for Qt,
`QApplication.sendEvent` for the mouse and `QTest.keyClick` for keys, which
passes through the shortcut map as a real key does (every key in the Qt window
is a `QAction`'s shortcut, and an event sent straight to a widget never meets
the map) — never to a handler directly. That matters:
the first run found that in the matplotlib window `s` also opened matplotlib's
save-figure dialog, `l` put the image on a log axis, a click made with the
toolbar's zoom tool armed was also a mark, and a middle-drag snapped back on
every other motion event. Calling the handlers directly finds none of those.

**The table of actions.** Both windows' keys, the Qt window's menus, Help →
Keys and `mcdonald mark --help` are made from `mcdonald/actions.py`. Against
each window: every row has a handler and there are no others; every key of
every row runs that row's handler and only that one (two `QAction`s given the
same shortcut silently cancel each other — the check fails naming both); the
other window's keys do nothing. For the Qt window, every row is in the menu the
table names, with its shortcuts and a line of help; and with Help → Keys in
front -- a page over the video, since 2026-10-07 -- the video's own keys are
off, and Esc brings the video and its keys back.

**Getting in with no terminal.** `mark_qt.open_session` is the way in for
`mcdonald-gui` and `mcdonald mark` alike, on a clip ffmpeg draws: the range
chooser says what a range costs and where, refuses one that will not fit, and
is a player that extracts nothing: the frame on its screen is compared with the
extracted frame of the same number after a jump, a step, ten steps back, playing
forward (timed against the clip's own speed), playing backward and playing the
chosen part, and the keys are sent by the route a real key takes; only the
chosen range is extracted; a long clip already on disk is asked about all the
same; the case
directory is shown, and not made until something is saved; a missing clip, a
file that is not a video and a failed save are dialogs in the command line's
words; File → Open marks takes a four-line file written by hand, refuses
junk, and questions marks made on another clip; File → Open a video opens the
next video in the same window, in place. The dialogs that would wait for a
person are replaced by their answers; what they lead to is not.
`test_the_launcher` checks the gui-script is declared, that it explains itself
with no display rather than letting Qt abort, and what `--desktop-entry` writes.

**One window** (`drive_one_window`, 2026-10-07). The window opens with nothing
in it and the start screen as a small dialog over it, which put away leaves
the window empty and whose Quit is leaving; a video opens into it in place,
which part of it asked on a page of the window with the video's keys off, the
frames saved behind a bar on another page; a second video takes the first's
place, or leaves it when its page is cancelled; and through all of it the
window is the only window on the screen.

**One button** (`drive_one_button`). On the planted video the side panel opens
simple, with the one button and the three steps hidden; pressed, it finds the
object, takes the first row of Find's list (the marks say the run took them,
nobody looking), follows it onto the planted path and measures it asking
nothing, with nothing put under or said over the video on the way -- not the
list, not the track's check, not a note; the report opens on a page of the
window, its conclusion first, with the line that nobody has looked at the
track sheet; Advanced shows the three steps, step 2 with the track's pictures
behind "Check the track"; pressed again it measures again, and Stop stops it;
and on a part where nothing moves it stops with a sentence that points at
Advanced.

**Starting over, and the count** (`drive_one_button`, 2026-11-22). The report's card
shows no test's question and no answer in a word, on the window's own case or on
an object's; the full report's page has the table. With nothing saved there is no
Start over; with results saved it is at the foot of the card, greyed while a step
runs. Pressed, the card asks in one sentence with Start over and Keep them, no
other window opens, and the card is as tall as what it holds; Keep them changes
nothing; from the File menu in Advanced Mode the card comes back to ask, and
Keep them puts the three steps back. On yes every name saved for the segment is in
`earlier/<date>_<time>/`, the window has no marks, track, list from Find or
report card, the lights are off, the button says Begin, and one line says where
the results went; `segments` and `several` see nothing saved. A two-object case
the press made with no count said: opened with none said, the card says Measure
again with its lights lit, and the press measures the folders again and sets
nothing aside; told 1, the card says Begin with its lights off, and the press sets them aside, runs Find
afresh, takes the first row as a single case, and says where the old results went
when it ends. On drawn marks: hand marks are never outdated; the press's own one
object is outdated from 2 up; the press's own folders when their list's count is
not the one said, or when there are more of them than are looked for; never with
a person's tick among them. A mark put by hand and not yet saved is saved, then
set aside with the rest.

**The same object** (`drive_same_object`, 2026-11-22). On the two-object case the press made: each object's card
has a quiet "Same object as…" and the window's own card none; pressed, the card asks in one line with the other
object to choose, Join them and Cancel, no other window opens, and the card is as tall as what it holds; Cancel
changes nothing. Join them leaves one folder with its marks alone, the two old folders whole under `earlier/`, the
marks of both with the record that a person in the window said they are one, and the one object followed and
measured as a press does it. Then there is one card, a report that says above its conclusion what was done and what
the track did where the marks meet, the list written again, and the line under the button saying where the old
folders went. At Find's list, two ticked rows show "They are one object" beside the other button (one tick does
not); pressed, the marks of both are the window's own object, each saved as proposed, with the record; saved, the
file carries it; one undo takes back the marks and the record.

**Tooltips** (2026-11-22). A tooltip is one short sentence at most: 15 words, one line, no second sentence, no colon
or semicolon chain, no table; a key or the command line's option in parentheses at its end is not counted
(`tip_breaks`). Every `check` of the Qt window's drivers first walks every widget of the application, each widget's
actions, every table cell, list row and choice (`long_tips`), and after each driver one check says that no tooltip
seen during it broke the rule, so every state the suite reaches is held. `test_tooltips_are_one_short_sentence`
holds the same with no window: no `setToolTip` in the package is given a string over the rule, and every row of
`actions.ACTIONS` (`actions.tip`), of `stages.KNOWN` (`stages.tip`) and of the tables tooltips are taken from has a
short form within it.

**What is known of the video** (`drive_what_is_known`, 2026-10-09). The segment
step asks, folded under the count until opened, in plain words and the units a
person thinks in (miles, feet, knots); a thing of known size without its length
on the screen is refused under the form, and that length is measured on the
player in the video's own pixels; what was given is remembered for the video in
meters. The one press takes it and asks nothing: the report has the field of
view, the range and a speed, and the Measure form shows them. The report card
says what the speed rests on, with Change; emptied and worked out again, the
speed goes and the card asks for what would give one, the video's memory and
the Measure form following; something that cannot be read is said in the card;
and "Work out the speed" with 3 kilometers is `mcdonald report CASE --range 3000`
on a copy of the same case, to the last digit.

**The window proposes the object.** Track → Find the object on the synthetic
clip, which has two things that move: both are listed, the brighter first, each
row a strip with Show and This is it; Show draws the path and places nothing;
This is it places marks that are every one `proposed` and none a hand's, saying
what was proposed and who accepted, as one step to undo; the link starts and is
on the object to 0.1 px by the package's own detector; and a click afterwards is
still a hand's. `test_reduction` pins the report's sentence for such marks, and
`test_cli` that `look --propose` lists the same thing with the command that
takes it, and exits 5 where nothing moves.

**A spot, or an edge or a stroke?** (`test_measurement`, with the proposer's
other checks.) Find put PR113's object eleventh, behind the edges of redaction
blocks, the rim of the picture and the strokes of a scrolling heading tape —
compact peaks in the residual, and none a compact thing in the frame.
`propose.all_round` is checked on drawn shapes whose answer is known: a disc is
1.00, an edge and a corner 0.00, a thin bar straight or slanted under 0.3, a
centroid a few pixels off still finds the disc, and the wrong polarity finds
nothing; and the score puts a spot seen in four frames before an edge seen in
nine, and leaves the edge on the list. What it does to real clips is not a unit
test: it is the table at the top of `docs/history/handoff-ui.md`, six clips with recorded
tracks, to be run again after any change to `propose.py`. `test_gui` checks that
the Find panel says how many more things it kept and shows them when asked, and
that a part too short to look in is said to be; `test_cli`, that `look --propose
--more` lists them and `--json` carries `background_all_round`.

**Marks the linker can use.** (`test_measurement`, the same function.) Find
"worked" on PR055 and the link from its marks found nothing: a disc slower than
its own width is a rim in the residual, so the marks were a radius off the
centre. `SlowDisc` is that situation drawn — 24 px across, 1.5 px a frame — and
the checks are that the residual's peaks are 12 px off while the proposal is
within 1.3, that it reports the thing's own width and calls it a spot, that the
link from its marks is on the disc at a fitting spot size, and that marks on
the rim get nothing or a small spot riding the rim; `thing_at`, asked at the rim
of discs 8 to 72 px across, answers with the centre and the width. Then the
three ways a proposal's track was found to go wrong on real clips, each from
hand-made points: a point where the thing has faded is left out (PR055, into a
dark gap between clouds); a later piece is joined on only if it is like the
thing (the gap itself, 104 px, was); what runs *beside* a thing lends it no
frames (PR142's faint copy, 20 px behind); a long track that winds keeps its
points, and a stray one goes without taking its neighbours. The linker, for its
part, now says *which* mark has no spot near it and what to do. And pools are
no larger than the CPUs the process may use (`progress.cpus`): in a two-CPU
Slurm job a pool asked for six has two. What all this does to real clips is
`tools/find_rank.py --link` — the place of the recorded object on the list and
the link from its marks, for every clip with a recorded track — which is a
benchmark, not a test, because the tracks are not in the repository.

**Plain words.** What the window says is written for someone outside the
field, and text drifts back toward the trade's words one tooltip at a time. So
`drive_plain_words` reads the words off the live widgets — the menus and their
lines of help, every label, tip, placeholder and title, both Help pages, the
Find and Measure panels; most of it is made at run time, and a search of the
source finds half — and looks for the trade's: clip, detector, candidate, px,
fps, DN, extract, static masks, velocity, polarity, provisional, case report.
The text it replaced had 95 of them. Two things are let through on purpose: the
report's own headings, which Getting started quotes so that they can be found,
and a mark's record (`how`), which is the files' wording. It also checks that
the four words the window keeps — frame, mark, track, link — are said before
they are used. It needs no word list from outside the repository.

**The measurements, from the window.** Measure → Measure this video is
`stages.run_case`, which `mcdonald run` is a command line over, behind a form.
On `test_cli`'s planted video: the form has a field for every row of
`stages.KNOWN` and `mcdonald run --help` an option for each, in the same words;
a field that is not a number is refused in a dialog; the track sheet is made and
shown, laid out for a screen, and nothing is measured from the track until the
question under it is answered; closing it unanswered is a no, and the report
says provisional; the panel offers the frames round the track where that is
fewer than everything open, and measures the ones it said; each long step says
which stage it is and counts, and the bar counts with it, runs busy where a
step cannot count, and stands still while it is the person's turn; Stop during
`layers` ends it at the next frame pair and the report says that stage was
stopped; the report is shown, not left on a disk. Then `mcdonald run` is run on
the files the window saved, and every stage's fields and the bottom line must
be the same, to the last digit. Help → Getting started is checked to name its
keys from the table.

**More than one object, from the window** (`drive_several`, 2026-10-06): on the
two-disc video, Find lists both; each row has a tick, a tick brings up the one
button under the list and outlives the list being drawn again; the button puts
Find away and opens the list of objects, each a folder with its marks saved as
proposed, and the window's own marks untouched; Stop ends the step under way,
leaves the next object as it is, and offers the rest; "Measure the rest" takes
both to the end, the rows say how far each was followed, the step cards say how
the objects stand; an object measured from the window's list has the same
fields as `mcdonald run --marks` on its folder; the page lists them; a report
opens with the banner that nobody has looked at its track sheet, and pressing
it is said in the report, in the row and on the page; "Open in the window"
brings an object's marks in, moves the folder the window saves to, and follows
that object there; and what the list and the ticks say is in plain words.

The clip is synthetic — a compact source on a known path — so two clicks must
give back the velocity it was built with, to 1e-6 px/frame. It also has one red
pixel, which pins the half-pixel convention against the *rendered* window: the
red block on screen has to be centred on the pixel's integer coordinates, in
both toolkits. Qt's scene would otherwise put it half a pixel out.

The Qt window has a section of its own: the timeline, playback against the
clock at 1× and ¼× with every frame accounted for as shown or skipped,
read-ahead, undo and redo, the detector finding the planted source to half a
pixel *without marking anything*, the overview, and the unsaved-marks question
on closing. And the link: `l` chooses the detector from the marks (the controls
are set wrong on purpose first), links every frame onto the planted source,
back from the first mark as well as on from the last, draws it, shows the strip,
says when a moved mark has made it stale, costs nothing the second time, stops
on a second `l`, links a second object alongside the first, draws a disputed
frame as one, and saves `_autotrack.csv` files that say how they were made.
Then the fine work: shift+click snaps to the detector's centroid and the mark
owns up to it, ctrl+arrows nudge and undo as one step, a dozen scrub requests
decode one frame, and extraction runs behind a bar that can be cancelled.

Each window runs in its own subprocess under two deadlines. A toolkit that
hangs *before* a window opens is the environment's problem and is skipped with
the reason; a hang *after* is ours, and fails — from outside, that is what a
modal dialog looks like. Where `Xvfb` exists the windows are hosted off screen,
so the suite runs the same on a laptop and on a host with no display.

`TkAgg` needs both `tkinter` and `PIL.ImageTk`, which some distributions package
separately (Fedora: `python3-tkinter` and `python3-pillow-tk`). It is the
default backend on Windows and macOS, so a skip there is worth closing before a
release.

## `golden/` — what is vendored, and from where

Every table a test or `tools/find_rank.py` reads is here, so nothing outside the
repository is needed except the footage (above). The tracks were recorded in the
PURSUE case analyses and are frozen copies; change one only with a reason in the
commit message.

| File | What | Read by |
|---|---|---|
| `pr113_transit_curated.csv`, `pr113_transit.csv` | PR113 transit: the four curated positions; the raw detections | golden, published, find_rank |
| `pr144_track.csv` | PR144 object track with per-layer background shifts (the layers run) | golden, published, find_rank |
| `pr144_north.csv` | PR144 north-pointer angle per frame | published |
| `pr149_transit.csv`, `pr142_transit.csv`, `pr148_transit.csv` | the R05/R06 transits | published, find_rank |
| `pr055_track.csv`, `pr055_sphere_track.csv` | PR055 sphere track (whole clip; the tether window) | find_rank, golden |
| `pr071_object_track.csv`, `pr23_object_track.csv`, `wa9ony5_balloon_track.csv` | tether and no-beat cases | golden |
| `aaro_pr004_object4_track.csv`, `aaro_pr004_object8_track.csv`, `pr105_upper_track.csv`, `pr077_object1_track.csv`, `pr135_object2_track.csv`, `pr149_object1_track.csv`, `pr29_head_track.csv`, `pr28_head_track.csv` | the cases tether's four defects were found on (0.5.2): AARO's known balloon PR-004 as the blind run linked it, PR105's upper point, two birds of the reference case files, and three with nothing tied | golden |
| `pr135_tracks.csv` | the PR135 paper's tracks of the six birds A–F | golden |
| `flyer1_paper_track.csv` … `flyer5_paper_track.csv`, `galileo_clips.csv` | the paper's Galileo flyer tracks and clip table (Zenodo DOI 10.5281/zenodo.23021686) | golden, find_rank |
| `svanstrom_v054_track.csv`, `svanstrom_v030_track.csv` | Svanström et al. 2021 visible helicopters V_HELICOPTER_054 and _030, their labelled boxes (the uap repository's `heli_lights.py tracks`) | golden (`flicker` item 13: their lights' trains) |
| `puerto_rico_drift/` | AARO's Puerto Rico 2013 lanterns (a known drifter), the inputs of `mcdonald drift` from the aircraft's own track: the ACFT block (`platform.csv`) and the TGT block's ground points with the terrain's height (`los.csv`, the lanterns' offsets from the boresight where tracked), all read every 2.5 s off `$MCDONALD_DATA/aaro/videos/DOD_110692805-1920x1080-9000k.mp4`; the airport's METARs and the San Juan sounding (`obs_winds.csv`); ERA5 at 10 and 100 m in five cells (Open-Meteo archive, 26-27 Apr 2013); `flicker`'s envelope, trimmed (the uap repository's `analysis/cases/aaro_puerto_rico/drift_inputs/`, 2026-10-21) | drift |
| `santa_barbara_drift/` | Santa Barbara County's UH-1H Huey hovering in calm air to hoist hikers (12 Aug 2018), filmed by a sheriff's circling OH-58A (`$MCDONALD_DATA/santa_barbara_2018/yt_7N8_g3pCK2o.mkv`, its pilot's upload): `flicker`'s envelope, trimmed (10.645 Hz over frames 13250-13530, the whole track and windows apart: a held beat), and the Huey's hot core tracked over those frames (`huey.csv`), to rerun `flicker` on the clip (the uap repository's `analysis/cases/santa_barbara_hoist_2018/drift/`, 2026-10-21) | drift |
| `hellfire_drift/` | Hellfire/Yemen, every input `mcdonald drift` reads, from the display of the copy in `$MCDONALD_DATA/hellfire_yemen/`: the remains and two pieces held on the reticle; the slant and horizontal ranges' 0.1-NM steps, timed to the frame; the aircraft's height; the north pointer's bearings; three archived days of model winds (Open-Meteo, 30 Oct 2024); `flicker`'s envelope, trimmed to what `drift` reads (the uap repository's `analysis/cases/hellfire_yemen/drift_inputs/`) | drift |

