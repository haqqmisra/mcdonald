# Changelog

Every version that went out, newest first. The version is written in one place,
`src/mcdonald/__init__.py`; each release from 0.2.4 on is a git tag and is on PyPI.

## 0.6.3 (2026-12-22)

### Follow works when the first or last mark is at the picture's edge (EM1, EM2, 2026-12-29)

A user marked an object that crossed the whole picture, and Follow linked nothing. No spot can be found within 15 pixels
of the picture's edge, and the size of the spot to look for was chosen at the first and last mark alone. Now, where
nothing else follows the object, an end mark that close to the edge is passed over and the next one inward is used.
At least half the marks must stay. The summary, the track file and `--json` name the marks passed over, and no frame at
them or past them is said to be followed. Marks that were followed before give the same track.

In a test on 112 objects in 84 videos, 8.2 % of the links made this way left their object (5.5 to 11.7 % at 95 %).
Ordinary links did so in 10.1 % of cases in the same test. An end mark farther from the edge is never passed over, because
those links left their object about twice as often.

Where nothing can be linked, the message now judges each end mark by itself. It names a mark too close to the edge and
says what to do. Method section 196.

### A run with no cap no longer says objects are "listed" (WS9, 2026-12-08)

Since 0.6.0, `mcdonald batch` measures every object it finds unless `--most` sets a cap. With no cap, the step that
picks the objects still measured every object. It also put each one on the list of those past the cap. No number moved,
but the words were wrong. Each run said "the first N are measured, N listed". Each case file it made said "The first
None were measured and N more are listed". All 111 case files of the catalog's run of 2026-12-04 carry that
sentence. Now nothing is listed unless a cap is given. test_batch checks the run's words and the case file (on 0.6.2
the check fails).

### Many objects' report cards fold to a line each (2026-12-11)

Where a video has three objects or more, the right column now shows each object's report card folded to one line: the
conclusion's badge, the object's number in the colour its track has on the video, its label, how many frames it was
followed on, and ⚠ while nobody has checked its track by eye. A line over the cards says how many there are. Click a
line to open that card and go to where its track starts; the arrow at the top right of an open card folds it again.
**Unfold all** and **Fold all** do every card at once, and a card someone opened or folded stays that way. With one or
two objects the cards come in full, as before. The maintainer asked for this: a provisional catalog file with 30
objects (PR091) made the column 19,740 pixels tall, about 20 screens; folded it is 2,255.

### A shared file's card stays inside the window's right column (2026-12-07)

The card of a shared file names its sender at the top, on one line. A long name, such as "mcdonald's catalog route
(an AI agent)", made the card wider than the right column, and the right side of every line on it was cut off (PR052's
provisional file, seen by Jacob). The name now wraps. The card also shows what a file says as written: the
apostrophe in that name was shown as `&#x27;`.

### A shared file's card names each conclusion once (2026-12-07)

The card listed each object with its conclusion in turn: "1 No physical conclusion, 3 No physical conclusion, ...". It
now gives a line for each conclusion: "Objects 1, 3, 4, 6, 8 and 9: no physical conclusion".

## 0.6.2 (2026-12-07)

### The camera's view keeps up while it records (CP8, 2026-12-05)

While the window records, it shows what the camera sees. That view now changes up to 30 times a second, about 0.1 s
behind the camera. Before, it changed four times a second and each picture came about half a second late. The
maintainer saw this with his Razer Kiyo Pro Ultra. The delay came from the filter that thinned the camera's frames: it
held each picture until a later frame came. A different filter now keeps a frame as soon as it arrives. The window
also looks for a new picture every 15 ms, where it looked every 250 ms. The recording itself is unchanged: the same
frames, kept as the camera sent them (docs/method.md section 136).

### `mcdonald rank` on cameras that stood still (KA8, 2026-12-04)

`rank` took an object's speed, in its own widths a second, only where the case measured it against the background.
On a camera that stands still, the picture behind the object holds still. The case then says "in the picture, as the
camera held it", and `rank` left the speed out. So 141 of the 144 aircraft videos in the standing test's own class
had no speed. `mcdonald rank --still-camera` says that every camera of the batch stood still, on a fixed mount or a
tripod. Then the speed in the picture is the speed against the background. A case run with `--still-camera` says so
for itself. The word is not used where the layers step saw the background move.

Only a batch said still changes. The labelled classes, the checks from the All-domain Anomaly Resolution Office
(AARO) and the PURSUE list read as before, and no case report changes. With the word, the class tested one night at a
time calls 5 of its 142 aircraft videos unlike it at 0.05 (6 before). It calls 8 of the 12 clouds unlike it (3
before), because clouds drift at a quarter of their width a second and the aircraft at 2.6. None of the three usable
Galileo flyers comes out unlike it. The standing test gives the word for the Galileo Project's fixed cameras, and the
controls table reads the five flyers with it. The class and the flyers' rows were made again with this code. They wait,
staged, for the maintainer's word. Method section 142.

### `mcdonald rank`: "unlike every class" needs two classes (RK1, 2026-12-04)

At 0.6.0 two ordinary balloons came out unlike every class: AARO's PR-006 object 2 and the Middle East Red Balloon.
The drone class alone judged each of them. The airplanes and the birds refused them for their width, and the
helicopters had too few tracks of their contrast. "Unlike every class" now needs at least two classes that could
tell. A table of one class, as the standing test's own class of aircraft, needs its one class. An object that one
class alone sets apart keeps its place and its p-value in the list, and the page counts it apart.

Measured on the 0.6.0 table, the labelled tracks held out stay under the level: 5 of 296 at 0.05 (7 of 314 before).
No known object of another kind is called unlike every class (2 of 12 before). On the PURSUE list 1 object of 298 is,
not 6. Letting each class judge objects a little wider than its own freed the balloons too. But it let other objects
be judged by one class at the edge of its widths. The rank page's counts change, and it has three new sentences. No row, rank or
p-value moves, and no case report changes. Method section 142. test_rank 88 checks (65 at 0.6.1), test_controls 206
(204).
### An approach's time to contact from the object's own picture (method section 145)

Some objects are followed by their own picture, and some of those grow while the scene round them holds its scale.
Their time to contact is now read from that picture on each frame, not from the followed box. The box carried a margin
of sky and a template refreshed from recent frames. On drawn solid bodies coming nearer, the box's time to contact was
within 10 % of the truth on 62 % of its readings. Its error held the truth on 58 % of them, where 95 % would be right.
The object's own picture is within 10 % on 79 %, and within two of its errors on 92 %. A reading also needs the
outline's shape to hold, as an approach's does. Its error now allows for misses that run on from frame to frame. Of
1,070 drawn bodies that did not approach, none was said to. No reference report changes, because none of them follows
an object by its own picture.
### The stars' scale and the object's rate on the sky, in the report (B4 29; method section 143)

`run` asks the stars on a phone's night video where nothing behind the object was followed. Where the plate solve
names them, the scale step now takes their k, the pixels a radian. It says so: "the stars (the plate solve, N stars
named, ...), to within S". The kinematics stage now takes the object's rate across the sky against the stars as its
angular rate. Its rate in the picture over k would include the camera's own turn. Where it holds still with the
stars, the stage gives no rate and says why. The headline then says "Against the stars, the object crosses the sky
at about X a second." Its speeds at a distance no longer say "as the camera held it". A field of view given by a
person still wins, and the routes to k set the stars' k beside it. Report-changer: on two phone videos whose stars
were named, the headline goes from "No physical conclusion" to "Indeterminate, range needed". It gives the object's
rate across the sky, 0.75 and 0.62 degrees a second, and each kind of object at its distance. The 15 reference case
files do not change.

### No angular speed on a hand-held video with nothing to measure it against (AM33; method section 143)

On a phone's video, the object's motion in the picture is the hand's and its own together. Before, a field of view
given there turned that motion into an angular speed. The headline read it as the object's: "The object crossed the
view at about 0.44° a second." Now the report gives an angular speed there only where it was measured against the
stars, or against the background. Against the background means frame by frame, or from whole blocks of frames whose
rate passes its own check (the entry on the blocks' rate, below). Elsewhere it gives none, and says why. Where
nothing behind the object was followed, the headline is the one it gives with no field of view. Where the blocks'
rate failed its check, the headline gives the object's rate against the background in pixels a second. The bottom
line then says: "So the headline gives no speed across the view: its motion in the picture includes the camera's
own." Where a person says the camera stood still, the speed is given as before. Videos from other cameras do not
change. Report-changer: four runs of phone videos with a field of view given,
nothing behind the object measured against. The headline goes from "Indeterminate, range needed. The object crossed
the view at about 0.44° [1°; 0.15°; 5°] a second, as the camera held it." to "No physical conclusion. The object
moved about 8 [17; 51; 231] pixels a second across the picture." The checklist's row on its real speed goes from
Partly to No. The angular rate in the table becomes a dash, with why. Without a field of view nothing changes, and
the 15 reference case files do not change.

### The camera's turn on the sphere, with the focal length fitted (AM26; method section 144)

`stars` now fits each frame's turn about the lens, and one focal length for the whole field. It tries this only where
five stars or more are followed at once, enough to judge a point. It keeps the fit where the camera turned 3 degrees
or more and the focal length comes back within 2 %. Before, each frame's shift, turn and zoom of the picture left a
pan's curvature in the lens's term. On drawn pans of 5 to 30 degrees, 50 degrees across, it kept a lens term of -0.06
to -0.09 that was never drawn. The turn gives the focal length within 0.6 % and the lens's term within 0.001. The
stars then drift 10 to 50 times less against each other. The turn's focal length is said but never used as k: on one
phone video it missed the named stars' k by 10 %. Its stated error is to be calibrated in 0.7: on one long video the
fit is kept on one of our computers and refused on the other. Report-changer: on the same two videos, two lines about
the stars change. They drift two to three times less against each other, and one object moves 182 times its error in
place of 113. The verdicts, k and the headline stay the same. The 15 reference case files do not change.

### The angular rate to two figures (AM39; method section 143)

The table of variables and the checklist now give the object's angular rate to two figures under one degree a second.
Before, the table gave 0.75 degrees a second as "0.01 rad/s (1°/s)", and the checklist gave 0.44 as "about 0° a
second". Report-changer: on two phone videos whose stars gave the rate, the table's row
goes from "0.01 rad/s (1°/s)" to "0.013 rad/s (0.75°/s)" and "0.011 rad/s (0.62°/s)". On PR135's first object with a
field of view given, the checklist's row goes from "about 0° a second" to "about 0.024° a second". The 15 reference
case files do not change.

- **With a field of view, the headline's speeds are built on the rate against the background, where that rate passes
  a check of its own** (`layers.carries`, `report.Case.blocks_speeds`; method section 146; IDEAS.md SP1-SP9; open
  question E26, the maintainer's choice (a) of 2026-11-29). Since 0.6.0 the report gives an object's rate against the
  background where whole blocks of frames read the background moving across most of the track. But with a field of
  view, the turn across the view and every speed after it were still built on the motion in the picture as the camera
  held it. Now, where the blocks' rate passes its check, they are built on the rate against the background: with a
  field of view alone, at each distance; with a distance, the least speed and its label; with a farthest range, the
  most. The card, the checklist's row, the table of variables, the admissible region and the "within reach of the
  speed of sound" test follow it. The check has four parts. Three are set from a null or from drawn faults: the blocks
  read 80 % or more of the track; enough read blocks lie under the track that one misread block cannot move the rate
  (10 or more); and where single frames read the background too (5 or more pairs inside read blocks), they agree with
  the blocks. The fourth, that the rate holds with any one block left out and with the background taken to change
  smoothly between blocks, is set by judgement until drawn scenes with a reversal or a ramp inside a block measure it.
  The bottom line says which part failed, or that all passed. Where it fails, and in a case file made before
  this, the report is as before. A rate against the background has not yet been held against aircraft of known speed,
  and the bottom line says so where it gives such a speed. None of the 15 reference case files has a field of view on
  an object whose blocks were read, so no reference report and no exercise page changes. Of the 15 objects in them
  whose report gives a rate against the background, 3 pass the check. On PR41 with its field of view
  (1,923 pixels a degree, from its north marker), the headline now reads "The object crossed the view at about 0.43° a
  second against the background", where it read 0.00017° a second as the camera held it, and each kind of object gets
  a speed at its distance ("As a bird (0.2–2 m), it would be 1.8 km–18 km away and moving at least 13–130 m/s across
  the line of sight"), where 0.6.0 gave none. PR135 with its sensor's field of view fails on its 3 blocks: its headline
  is as before, and its bottom line says why.
  The new sentences (the rest of the report is unchanged):
  - the first line, with a field of view: "The object crossed the view at about N° a second against the background.
    Whole blocks of frames read the background crossing the picture at about N pixels a second. As the camera held it,
    the object crossed the view at about N° a second." (it was "The object crossed the view at about N° a second, as
    the camera held it. Against the background, it moved about N pixels a second. Whole blocks of frames read that
    background crossing the picture at about N pixels a second."), and each kind of object "... and moving at least
    N m/s across the line of sight";
  - with a distance: "It moves at least N m/s across the line of sight against the background" (it was "... as the
    camera held it"), and "A rate read from whole blocks of frames has not yet been held against aircraft of known
    speed." in place of the sentence on aircraft of known speed;
  - with a farthest range: "at most N m/s in its typical second, and N m/s in its fastest" from the blocks' rate,
    with "And the rate is the one against the background, read from whole blocks of frames.";
  - where the check passed: "The headline's speeds are built on the rate against the background, which passed a check
    of its own. The blocks read N% of the track. The rate stayed within its own spread with any one block left out,
    and with the background taken to change smoothly between blocks." and, with 5 or more pairs, "Where the match
    between single frames read the background too, its speed was N times the blocks'.";
  - where it failed: "The headline's speeds stay the ones as the camera held it. The blocks' rate failed its own
    check: " and one of "the blocks read only N% of the track, and it needs N%", "only N blocks were read along the
    track, so one misread block could move the rate (it needs 10)", "where single frames also read the background,
    they gave N times the blocks' speed, N° off their direction", "the rate moves beyond its own spread if the
    background changes smoothly between blocks", "the rate moves beyond its own spread when any one block is left
    out", "the picture's pixels are not square, so that rate has no one angle";
  - in the bottom line, "At a distance of R meters, it would move at least N × R meters a second across the line of
    sight, against the background." where it ended "as the camera held it.", in a case file made from now on whether
    the check passes or not (PR135 too): its number was the blocks' turn already;
  - the checklist's row "the field of view gives how fast it crosses the view, about N° a second against the
    background" (two figures under a degree, where 0.6.0's "about 0° a second" stays for a turn as the camera held
    it), and a row of the table of variables, "angular rate against the background", ω_bg.
  The layers step's `against_blocks` field gains `blocks_used`, `smooth_median`, `without_one` and `templates`; its rate
  and its lines are the same.
- **`mcdonald drift --plant` on the route from the ranges (the Yemen clip's)** (`fliers.plant_line`; method section
  147; IDEAS.md FL2; open question E23 (a)). Where the wind test runs from the slant and horizontal ranges and the
  bearings, `--plant` answered that planting was not built yet. Now it plants bodies on the fitted line, moving with
  the air plus an airspeed in eight directions from the aircraft's heading. Each is read at the case's own frames with
  the case's own misses about its line, and goes through the same fit and the same wind test. After the verdict the
  stage says the slowest flier the test excludes straight across the heading, and that along the heading it excludes
  none. On the Yemen clip: "On this geometry and these winds, a body flying 30 m/s or more straight across the
  aircraft's heading would have failed the wind test. Flying along the heading, no planted body failed at any speed:
  there the test reads only the airspeed the aircraft would need." (it was "No bodies were planted: fliers are planted
  only where the wind test runs from lines of sight, and this case's runs from the ranges, where planting is not built
  yet."). A drifter planted there passes 32 times in 32. The verdict, every test and every other field are the same with
  `--plant` and without, and nothing of 0.5.9 moves: the drift stage is run by neither `run` nor `report`. The line's
  fit takes `resamples` (300, as before); a plant uses none, since the wind test does not read the bootstrap, so 288
  plants take 5 seconds.
### Find under a pan that changes speed (method section 148)

A camera that follows a distant target often pans slowly, and since 0.6.0 Find measures that pan over 4 seconds. But
such a camera changes speed. Where it starts to move faster, the pan over 4 seconds is an average, and it is wrong for
the frames before the change. Find then took that wrong pan for the motion of the background. A pole that the camera
held nearly still seemed to move against it, and became the first row. Find now checks the pan on each frame. Moving
the frames half a second away by the pan must match this frame better than leaving them where they are. Where it does
not, Find takes the pan of the 2 seconds before the frame, or else of the 2 seconds after, if that one passes. Where
neither passes, Find measures no pan on that frame, as it did before 0.6.0. On the Find benchmark's development videos,
the first row is now on 169 of 286 visible objects (from 168), and none is lost. The first row's output on no labelled
object falls by 7 % in visible light. The shortlist as a whole has 4 % more of it, in six videos. Infrared's counts
and the five Galileo flyers are unchanged, and so is every case of `tools/find_rank.py --link`. No report changes: `run` does
not use Find. At 0.6.0's release the benchmark's held-out third showed more output on nothing in visible light. On the
development videos it had not risen since 0.5.11, so its cause there is not known. That third is read again only at a
release.
### A stop on Windows stops ffmpeg (WG1, 2026-12-04)

On Windows, a stop did not stop ffmpeg where it was installed by Chocolatey, a package manager. Chocolatey puts a small
program, a shim, in ffmpeg's place. The shim starts the real ffmpeg and waits for it. The package ended the shim alone,
and the real ffmpeg went on to save every frame. In 0.6.0 and 0.6.1, opening another video, or pressing Cancel, while a
video's frames were being saved waited until all of them were saved; before 0.6.0 the saving went on unseen. GitHub's
Windows test machine showed it: all 600 frames saved after a stop at the 15th.

Now a stop ends the shim and every program it started (`clip.end`; docs/method.md section 138). A run stopped while its
list of the video's frames is read now ends that list at once there too. A video's sound also stops at once now (WG4).
Chocolatey's ffplay, which plays it, is a shim as well, and the sound used to play on to the end of its part. No file
and no number changes. The ffmpeg that winget installs, as the READMEs advise, comes with no shim, as far as is known.
The window's test of this (test_gui) fails again on Windows when the saving is not stopped part way, as it does
elsewhere. New checks hold that nothing saves a frame once the wait is over, and that no sound plays on after a stop.

`mcdonald redact` and `mcdonald capture` had the same fault, and use the same fix (WG5, 2026-12-05). A redaction
cancelled on Windows waited for ffmpeg to finish the whole copy, and a long one could wait with no end (method 138). A
recording whose ffmpeg did not close its file when asked could have gone on recording after the package stopped waiting
for it. Reading the list of cameras and microphones could also wait past its 20-s limit. The copies and recordings made
are unchanged.

### Windows: closing the window while a track strip is being written no longer fails (WG8, 2026-12-05)

After the window follows an object from frame to frame, it makes a strip of small pictures along its path, the track
strip, for a person to check. It writes that strip into a folder of its own, and removes the folder when the video goes
or the window closes. On Windows a file that is still being written cannot be removed. So a window closed just after
a follow, while its strip was being written, failed to close: GitHub's Windows test machine showed it once. The window
now waits a few seconds for the strip to be finished before the folder goes. A virus scanner or a viewer can still
hold a file in that folder. Then the folder is left for Windows to clear with its other temporary files, and the
window closes. Nothing the package measures or writes changes (docs/method.md section 138).

### Rates in the report's own cell (ROADMAP 0.6 item 5; strand `cells`, 2026-12-04)

A report now says how often each of its answers was given on known objects like the one it measured. A new section,
"How often known objects get these answers", follows the checklist. It places the object in a cell of three readings
of its own record. These are its length (up to 8 pixels, 8 to 13, or more), its contrast against its surroundings (up
to 80 gray levels, 80 to 120, or more) and the video's frame rate. Each answer a known population can test is then set
beside how often known objects in that cell got it. One line gives the objects that are what the answer is about, and
one the objects that are not. The answers are the label "Beats like a bird", the beat by its kind, and the rows on the
camera, a single object, anything moving with it, a train of flashes and the picture's consistency. Each share is
counted over videos, with a 95 % interval from drawing the videos again at random. A side with fewer than 6 videos in
the cell says "too few to say", and a side with none says "none measured". No rate is borrowed from a neighboring cell.
The 6 comes from a stated rule, tested on the table's own sides. From 6 videos on, the 95 % interval holds the true
share at least 90 % of the time, and on the median side it is narrower than 50 percentage points. So a share can at
least tell an answer that is never given from one given half the time.
`run --json` and `report --json` carry the same as `rates`. No threshold and no verdict reads the rates. The
conclusion, the checklist and every number the report gave before are unchanged.

The answers' rates come from 1,812 known objects. The labelled infrared set (432 objects) and visible set (405)
and the five Galileo flyers were each run through the whole of `mcdonald run` on their own tracks. AARO's 47 resolved
objects, the standing test's set part (86 objects, counts only) and objects drawn into PURSUE's video were read from
their own runs' case files. Method section 141 gives what the rates say. "Beats like a bird" was given to 1 % of the
known objects that are not birds (0 to 8 % by cell), and to 24 % of the birds (0 to 42 % by cell). So the label is
seldom wrong on them, and its absence says little. On cameras that turned with their target, the camera's row said
"Can't tell" on 25 to 93 % by cell. No still camera is known at PURSUE's 30 frames a second. Birds are too few to say
in three of the nine cells PURSUE's objects fill. The table also holds how often the search found an object drawn
into PURSUE's video as a row of its table: 2,098 of 14,274 (15 %), from 7 to 43 % by cell. No report reads that: it stays in the table and the method.
No rule was set or moved on these rates.

New: `mcdonald.cells` and its table `cells_rates.tsv`; `tools/cells/` (`run_controls.py`, `extract.py`, `table.py`,
and `calibrate.py` with its curve `min_videos.tsv`); test_controls' `test_cells` (15 checks); method sections 140-141;
IDEAS CE1-CE19.

## 0.6.1 (2026-12-05)

Two new commands, each with a page in the window, for footage before and after it is measured. `mcdonald capture`
records a camera and a microphone into a file the package can measure, with a record of how it was made.
`mcdonald redact` hides part of a video so that it can be released, making only the change a redaction needs, and
checks the copy against the original. Two readings change. `mcdonald audio` also reads a quiet recording raised for
speech, as the audio paper's code of record does. `mcdonald versions` tells a frame rate converted by repeating frames
from one that was only relabelled.

### `mcdonald redact`, the smallest change a redaction needs (2026-12-02 to 2026-12-04)

A released video often needs part of its picture hidden. The released UAP videos show far more change than that: the
`mcdonald audio` paper finds frames drawn again on a 33-ms clock and sound cut into 20-s pieces and resampled, as a
presentation's video export leaves them. `mcdonald redact` makes only the change a redaction needs. Its boxes are
filled solid black, never blurred; the frames are encoded again losslessly, so every pixel outside the boxes keeps its
value; every frame keeps its time; every other stream is copied. `--mute` silences a span of AAC-LC or PCM sound by
replacing only the coded frames that carry it, at their own sizes, in place (and `--tone` covers it with a steady
tone: below). It lists what else the file carries (a
place in its tags, a data stream, subtitles), leaves out what `--drop` names, and always leaves out a thumbnail, which
is a frame of the unredacted video. `--check ORIGINAL COPY` says what any copy changed: frames and their times, pixels
outside the boxes, the sound's coded frames and samples, the other streams and the tags. The boxes are drawn by
ffmpeg's drawbox filter in the one ffmpeg that decodes and encodes, so each frame keeps its own time stamp however
unevenly the frames are spaced (a missing frame; PowerPoint for Mac's frames 19 and 20 ticks of 1/600 s apart): the
plain ffmpeg command a person can run, which the audio paper's Supplementary Information 2 walks through, and the
same output, frame for frame, as the first version's pipe on Galileo flyer 1 and the PowerPoint test video. drawbox
would convert a grey picture or one of more than 8 bits, so those still go through the pipe, which stamps the frames
again at the frame rate and refuses uneven frame times. With no box (`--mute` or `--drop` only) the picture is copied
as it was coded. The pixels keep their shape: the pipe had written no aspect ratio, and `--check` now says when a
copy's changed. It names every box that covers only some frames: a box that follows a track covers only the track's frames, and
on Galileo flyer 1 the published track starts at 11.0 s, two seconds after the bird first shows. `--check` takes a
frame rate from the frames' own times when the header misstates it (PowerPoint for Mac stores frames on a 1/600-s
clock), and says so. A sound encoded again with a span silenced (ffmpeg's nearest equivalent of `--mute`) is said
to be encoded again: the check counts the replaced coded frames away from the muted span, and calls differences
outside it the decoder's noise only when there are none. New suite `test_redact` (54 checks then, portable).

**In the window** (File → Redact this video…, 2026-12-03), for the people who redact: they would otherwise drag a black rectangle over a slide. The card makes the next drag on the video a box, drawn black as the copy will have it, on the picture's colour grid, at any zoom; it lists the boxes, each with a way to remove it; and its one button, Redact, writes a copy of the whole video, not only the segment open, where `mcdonald redact` writes it. Then it says whether only the boxes changed; what the check found, what else the file carries, where the copy is and how big fold under More. A phone's video, stored on its side, is filled where the box was drawn on the upright picture. Cancel stops the job and leaves nothing: the copy is written under a passing name and named only once it is whole and checked, so a copy made before stays. A video it cannot redact says why in the card. Method section 137; test_gui's `drive_redact`.

**Leaving out, the note, and a copy for viewing** (2026-12-03, for the audio paper's Supplementary Information 2).
`--drop` also takes `place`, `tags`, `tag:NAME` and `chapters`; the check counts a tag left out as asked as no change,
and says which. The card lists what else the file carries above Redact with a tick each that leaves it out, a place
and a data stream ticked to start with. The record and a new note in plain words, `_redaction_note.txt`, can go out
with the copy: they name files alone, never their folders, and what the file carries without its values, and the note
gives what was redacted in the person's own words (`--note`, the card's box), each file's SHA-256, the boxes, what was
left out, the check and the tools. `--viewing-copy` (the card's tick, ticked to start with) also writes a smaller H.264
copy that ordinary players play, each frame at its time, labelled as a viewing copy, since the lossless copy (High
4:4:4 Predictive) may not play in the players built into Windows and macOS. The card's conclusion, and the note's
first line, is Jacob's: "Redaction successful. Pixels inside the boxes are black, pixels outside are original." (with
no box, "Every pixel is original"); `mcdonald redact` prints it first too, and `--check` does when `--record` gives the
boxes. A sound muted in place counts as kept, when only the coded frames over its span were replaced. The card's button
is "View the files" and its label "Metadata in the file, tick to remove:". test_redact 76 checks, drive_redact 40.

**The sound: full, silent, or a tone in its place** (2026-12-04). A forensic guideline for redaction (SWGDE's Video and
Audio Redaction Guidelines, 18-M-001, section 9) advises against silence, which a listener can take for a quiet part
of the recording, and for a steady tone. `--tone T0-T1` puts one over a span of the sound as `--mute` puts silence: by
replacing only the coded frames that carry the span, each at its own size, in place. In AAC each frame of the tone holds
one spectral line and nothing else, so nothing of the sound that was there is left; it decodes to one steady sine near
1000 Hz (1,008 Hz at 48 kHz) at a tenth of full scale, and in a span longer than 3 s it is a quarter of that between
the span's first and last half second. PCM takes a 1000 Hz sine over its samples. `all` in place of the span takes the
whole sound, with `--mute` or `--tone`, and needs no box. The check now measures each span itself and holds the copy
to its record: a silent span must be silent, and a tone span must hold the tone with at most -80 dB of anything else.
In the window, the card has "Sound in the copy:" with Full sound, Mute and Tone for the whole video's sound; it starts
at Full sound, which copies the sound as it is, and with Mute or Tone it needs no box. The guideline gives no
frequency or level: 1000 Hz, -20 dB, and the 3 s, half second and -12 dB of a long span are this tool's choices.
A frame of coded silence inside the span is too small to hold the tone: it is made silent and counted, and where
most of the span is such the tone is refused. Tried on eleven real recordings, which found defects of the check
that a plain `--mute` met too, now fixed: any redaction of a video with 44.1 kHz PCM sound was said to
have failed, because a copy's PCM packets can be cut elsewhere with every sample kept (PCM is now compared by its
stored bytes, then its samples); a mute in a file with its sound stored before its picture was said to have failed
(the record numbers streams as the copy does); a copy that keeps its coded frames in another time base was said to
be encoded again; a span was looked for late in a sound that starts late or is delayed by one long packet, as
Twitter's files are (times are now placed by the decoded frames' own); and `--mute` stopped at sound coded as
silence, whose frames were a byte smaller than the silent frame it wrote. test_redact 113 checks, drive_redact 55.
`--check ORIGINAL COPY --box X,Y,W,H` holds a copy made with other software to its boxes and gives the verdict
(`--check` had ignored `--box`); the card asks "Describe what was redacted, for the note released with the copy:"
(the maintainer, 2026-12-04). test_redact 117.

Three files of the field set showed the MP4 writer changing a copy on its own, so the card said "The copy differs"
for any redaction of them. All three are fixed (the maintainer, 2026-12-04):
- **A picture that starts off a whole millisecond** (Twitter's files, and any file with B-frames and no edit list):
  every frame came back up to half a millisecond off. The writer timed the picture's late start on a 1-ms clock; the
  copy now uses a clock on which every stream's start is exact (`-movie_timescale`). The viewing copy is fixed the
  same way.
- **A creation time of exactly 1970-01-01T00:00:00**: ffmpeg takes it as none and wrote none. It is now written into
  the copy's headers after ffmpeg, unless it is left out.
- **A QuickTime file's own keys** (`com.apple.quicktime.*`, `keywords`, as Final Cut writes them): left out before,
  now carried as keys, with the creation time where the original kept it (ffmpeg would also write it as a key, which
  ffmpeg 9 reads back as two values). An ordinary MP4's tags stay as players read them.
- **Two more, found redacting the whole field set again.** A WMV (the Navy's GIMBAL and GOFAST files): its copy
  could not be checked, because WMV's container keeps no time for the lossless H.264 picture. Such a copy now goes
  into Matroska (`.mkv`), and the check compares tag names whatever their case, as Matroska writes them in capitals.
  A picture of odd height (a 1956 film's 320 x 241), which the H.264 encoder refuses: it is now copied in FFV1, and
  from an MP4 into QuickTime (`.mov`), which keeps each frame's time where Matroska would round it to the millisecond.

Redacted again with these fixes, the field set's 94 files gave 178 successful redactions of 183. Four were refused,
as they should be: two files whose frames carry no time stamps, an MP3, and HE-AAC sound for `--mute`. One copy
differs because its original gives 98 pairs of frames one time stamp each, which no copy can keep. test_redact 126
checks, passing on ffmpeg 7.1 and 9.0.

### `mcdonald capture` records a camera and a microphone (2026-12-02 to 2026-12-03)

A recording can now be made with the package itself, and measured like any other file. `mcdonald capture` records a
camera, a microphone or both, and keeps a record beside the file of how it was made. The sound is kept as the
microphone gave it, without loss and with nothing filtered; a phone's camera app compresses the sound and may cut its
low tones. Each frame keeps the moment it arrived, so a frame the camera lost shows as a gap rather than being filled
in. The record gives the start in UTC by the computer's clock, the devices, any frames lost, the sound's levels and any
clipping, notes such as a flight and a seat, and a fingerprint of the file (its SHA-256), so a copy can be checked
against it. A recording cut off by a flat battery can still be finished. `--video test --audio test` checks the whole
chain with ffmpeg's own test pattern and tone, no device needed. The method's section 136 and a new suite, test_capture
(79 checks), say how it works. On Linux it has recorded a USB microphone and a USB camera; the first recording
with both lost its sound, because the camera's frames and the microphone's samples were timed on two clocks, and
that is fixed and tested. A recording is now kept only once the final file is checked to hold all its sound and picture; a Mac's and a Windows
computer's devices are read from what ffmpeg prints, and are untried. ffmpeg 9.1 refused the command whole, so
nothing was recorded with it: an input's longer queue is now asked for only where the ffmpeg in use takes it (found
with Homebrew's 9.1 on the Mac test runner and gyan.dev's on the Windows one, 2026-12-04).

The window records too: File -> Record a video or sound…, or Record… on the start page, with no video open. One card
chooses the camera and the microphone, says where the microphone is and takes a note. Its one button records and then
stops. While it records, a bar shows how loud the sound is, warnings come as they happen, and the page shows what the
camera sees four times a second. The file itself is unchanged by that view. Then the card says first what was recorded
and whether there is anything to warn of, and opens the recording as a video or measures its sound. A recording that
was cut off is offered to be finished, and closing the window mid-recording stops it and keeps the file. A microphone
unplugged since the list was read is now refused: the sound server would quietly record another one under its name.

Also in the window: the line under the right column that says where a video's files are saved now wraps at the
folder's separators. A long Windows folder was one unbroken word to Qt, which breaks after "/" but not after "\\", and
it widened the column past the window. Copying the line still gives the folder as it is. And after a measuring was
stopped or ended, Start over could stay grey: the window asked whether the measuring was still under way while its
thread was still returning, and nothing asked again (seen once, in a release test on a busy computer).

### `mcdonald audio`: quiet speech read raised (2026-12-03; the audio paper's code of record)

Silero's voice gate, which `--speech` puts before Whisper, hears no voice quieter than about −50 dBFS in the speech
band, however far it stands over the noise, and a quiet outdoor microphone's background lies near −100 dBFS. A quiet
record is now also read raised: what its gate hears there that the as-recorded gate did not is transcribed and added,
marked as raised. A voice mixed into the Argyle recordings is heard from −70 dBFS (none below −50 before); the
development word errors are unchanged; the cost is a few words on birds and other sounds (3 of 120 AeroSonicDB
backgrounds, 1 of 946 Argyle files). `--speech-raise off` reads as before (method §11, "Speech: what was said").

### `mcdonald versions` tells a converted frame rate from a relabelled one (2026-12-01)

A copy whose header gave another frame rate for the same frames was always said to be "relabelled, not resampled, and
its times are off by the ratio". That is wrong for a copy converted by repeating frames, which keeps its running time.
FLIR1's official copies are such copies: 30 frames a second against the 2007 copy's 30000/1001, with a frame repeated
at 985 and at 1986. Two rates 1001 to 1000 apart call for 2.28 repeated frames over 2287, and the copy has 2.

`versions.rate_change` now sets the frames the two rates call for against the frames the copy's lag steps add up to.
Where they agree within a frame, on a clip long enough to call for one, the copy is said to be converted: its times
hold to within a frame, and each repeated frame is a one-frame stop in anything measured from frame to frame. Otherwise
the old note stands. Each copy's case file field `rate_change` carries the verdict and both counts. The method's
section 24, the module's account of FLIR1 and the two tests say so (test_camera 4 more checks, test_golden 1 more).

## 0.6.0 (2026-12-03)

Known answers at scale (ROADMAP 0.6). The Galileo Project's triangulated objects are now a standing test of the wind
test, the size, the speed and the beat. Footage of known objects goes in by one route and is run blind, AARO's resolved
cases first. Find lists one object once more often, and tests a join a person makes. A report reads an object's rate
against the background where whole blocks of frames show it, gives a beat's place among the PURSUE videos' own
backgrounds, and takes "the camera stood still" as something known. A graphics card now gives the CPU's numbers
exactly. `mcdonald audio` reads a sound track's history, as its methods paper describes. Seven phone clips taught the
package each frame's own clock, `edits`, `stars`, `sky` and satellites. Every change to what a report says was chosen
by the maintainer (docs/open-questions.md).


- **The standing test's held part, read once at this release** (method section 98). On 162 objects the Galileo
  Project triangulated and nobody had looked at, no aircraft is called drifting (0 of 70), one camera alone never says
  more than "cannot say" (117 of 117), and no beat is called on any aircraft or cloud. The speed across the line of
  sight comes within 20 % of the truth on 150 of 170 aircraft clips, and the size reads 1.34 times the aircraft's.
- **Fixed: with ffmpeg 8 or later, a phone's copy was not said to be one** (found by the Windows test run, whose
  ffmpeg is 9.1). A QuickTime file can hold its creation time twice, in its header and as a tag. ffprobe 8 and later
  join the two with a ";", and the time could not then be read, so the sentence that the file was written hours after
  the phone's own time went missing. The first time that reads is now taken. ffmpeg 7 and earlier gave one time, and
  read as before.
- **`rank`'s table of known objects made again with this release's batch** (method section 64). It now holds 344 of
  the labelled infrared set's 432 objects, where it held 309, and each class still calls 5 % or so of its own members
  unlike it at the 5 % level, as a fair class should. Two ordinary balloons from AARO's cases now come out unlike every
  class, each judged by the drones alone at the edge of their width range (IDEAS RK1).
- **Find, on labelled clips it was never developed on** (the benchmark's held-out third, read once at this release;
  method section 78). On 138 objects in 119 infrared clips, Find's first row is on the object 109 times, where 0.5.11
  had 94 (68 % to 79 %), and it lands on nothing half as often. On 119 objects in 95 visible clips the first row is
  unchanged (88), and it lands on nothing about a quarter more often.
- **One route in for videos of known objects** (`tools/known_set.py`, `tools/known_set.sbatch`, `tools/known_sets/`;
  method section 123; IDEAS.md KS1-KS4; ROADMAP 0.6 item 2). A set of videos whose objects are known now goes in by
  one route, in five steps. First comes a table of truth. It says what each object is and where that answer comes
  from, which file is its video, and what is known of its range, size and speed. The table also fixes the rule a
  report is scored by, before anything is run. Second, a seal sets a part of the set aside before anyone looks, and
  fixes the table. That part is run and scored once, at a release; the tool writes down that one reading and refuses a
  second. Third, each video is run blind, by the window's one press from the command line. Fourth, a person judges
  from Find's pictures which object each run followed, without the answers. Last, a scorecard reads the reports back,
  with nothing measured again. AARO's resolved cases are the first set through the route, and their scorecard through
  it is the scorecard of record, to the byte. `tools/aaro_blind.py` now calls the route and prints what it printed
  before. Five of the cases, run blind again through the route, give the same case files as the code before it.
  No report changes.
- **The standing test gives `rank` a kind of its own for the Galileo Project's cameras** (2026-11-28;
  `tools/known_answers.py --make-class` and `--class`; `tests/test_controls.py`; method section 126; IDEAS.md KA7,
  KA8, KA9). `rank` holds each object of a batch against labelled tracks of known kinds. A track is an object's
  position in each frame, joined up. Every labelled track was filmed at 30 frames a second, and these cameras run at
  60, so `rank` could not speak about them at all. The test's own aircraft now make a kind of their own. They are 144
  videos of 67 aircraft that Find and Follow found on the part kept for setting rules, on 11 nights. Their table is the
  Galileo Project's data and stays in the project's private folder. `rank` reads it when it is named with
  `--controls`. Held out one night at a time, 4 % of these aircraft came out unlike the rest at the 5 % level, as a
  sound kind should. Three of 12 clouds came out unlike the aircraft. The kind tells objects apart mostly by how much
  their size changes along the track. It did not tell the project's three usable filmed birds from aircraft. A video
  at 30 frames a second cannot be held against it, so no report, list or number of the package changes. The part kept
  for scoring is read once, at the release.
- **The report says how a beat compares with the background of the PURSUE cameras themselves** (`noisemodel.corpus`,
  `tools/ship_noise.py`; method section 132; IDEAS.md S3; open question C4). The flicker stage holds an object's beat
  against four small circles of background beside it. In 0.5.7 `mcdonald noise` measured the background beside every
  object of the PURSUE videos, but no report used it. Now the flicker stage's notes use it, for the PURSUE videos alone.
  They say where each beat of the object's own stands among those backgrounds. This is what PR41's bird now reads:
  "Its beat is stronger than 97 % of the rhythms that the background alone shows at its rate, beside objects in 14
  other PURSUE videos. Another set of such videos would put it between 91 and 100 %, nineteen times in twenty." The
  backgrounds come from the 66 videos outside the held-out third, and the video's own are left out. The package ships
  the table it reads, so no data folder is needed. Any other video says nothing new. No label, call or other number
  moves, and the stage's floors stay as they were. The flicker command prints the same reading, and `mcdonald noise
  --model package` reads any beat against the same table.
- **Where whole blocks of frames read the background moving, the report gives the object's rate against them**
  (`layers.over_blocks`, `report.Case.against_blocks`; method section 129; IDEAS.md GL7, GL9; the maintainer's choice
  of 2026-11-28, open question C2). Some sensors put a fixed pattern on every picture. That pattern holds the match
  between single frames at no motion while the scene streams past. Since 0.5.7 the layers step reads the scene there by
  whole blocks of frames, and the report said the background moved. But the object's rate stayed its motion in the
  picture, "as the camera held it", which is not its motion against the background. Now, where the blocks read the
  background across most of the track, the rate is the object's against them, frame by frame inside the blocks. PR41's
  object moved about 830 pixels a second against the background, where the report said 27. The first line, the card's
  sentence, the bottom line and the checklist all say so. The checklist's "Does the object move against the background?"
  answers Yes there, where it answered Can't tell. Where the blocks read only part of the track, the report is as
  before. A case file made before this has no such reading and reads as it did. And where no motion of the background
  was found at all, the first line now says just that: "No motion of the background behind it was found, so its motion
  against the background is not measured." It said that the picture held still on screen. But a background that crosses
  faster than either search can follow gives no motion too, as on PR051's 4X hold. On the 15 reference case files the
  rate moves on 15 of the 32 objects (PR135's six birds from 93-132 to 545-553 pixels a second), and the words alone on 8
  more; no label moves. Exercise pages 1 and 4 quote the new first lines.
- **A group's sentences follow whether its members keep their places** (`report.Case.group_places`; method section
  130; IDEAS.md RG3; the maintainer's choice of 2026-11-28, open question C1). The bottom line's flame sentence and the
  checklist's "Is it a single object?" row said whether a group keeps its shape from the groups step's older reading,
  `rigid`. On drawn formations with the detector's real errors, that reading could not decide on 29 % of them. It also
  called 8 to 14 % of turning rigid bodies a flock. They now read the calibrated `places` reading of 0.5.7, which
  kept 99.7-99.9 % of those formations. Where one rigid body that turns would change the members' distances too, the
  sentences say so, not "as a flock does". The words of the groups step's two readings were also mended: four sentences
  of 26 or 27 words were split, and a count of one takes the singular. No reference case file holds a group, so none
  of their reports changes.
- **An integrity flag is the card's one sentence** (`report.Case.in_short`; method section 130; IDEAS.md TU12; the
  maintainer's choice of 2026-11-28, open question B8). Where an integrity check flags the object as possibly added to
  the video, the window's card now says that, whatever the label: "1 integrity check flags it as possibly added to the
  video." Before, only the full report said it. No reference case file has such a flag.
- **The rotor sentence's count comes from the labelled set's record** (`report.ROTOR_RECORD`,
  `tools/controls/rotor_count.py`; method section 130; IDEAS.md N26; the maintainer's choice of 2026-11-28, open
  question C5). A beat with a rotor's look gets a sentence beside the conclusion. It said "6 of 8 helicopters whose beat
  would have named a bird showed this, against 1 of 50 birds", a count of 2026-10-25. Counted again on the labelled
  infrared set's measurements, it is 3 of 7 helicopters and 0 of 31 birds. The count is now kept beside the sentence, and
  test_controls holds it to the set's table. One reference report shows the sentence, PR088's object 2.
- **Two found objects said to be one: the report now tests it** (2026-11-28; method section 127; IDEAS.md TU10). A
  person can say that two objects Find found are one object: "Same object as…" in the window, or `mcdonald run
  --each DIR --same 1,2`. Until now the report then said only that the track passes through the marks of both. That
  says little, because the track is drawn through every mark, whatever the marks are on. Now the report follows the
  object on from the first object's marks alone, with no mark ahead, and sees whether the track arrives on the second
  object's first mark. It then does the same backward. This is the test Find already uses to take two rows of its list
  as one object. On the Find benchmark's labelled videos, two of Find's rows on different objects passed it 7 times
  in 1,971 tries. The report says what the test found: "Followed on from object 1's marks alone, the track arrives
  on object 2's first mark." Or it says that the track is lost before that mark, or how far from it the track arrives.
  Your word still decides. Only reports of objects made one change, and none of the 15 reference case
  files has one.
- **Find lists a large object seen as several spots once** (2026-11-28; method section 128; IDEAS.md TU11). A
  helicopter close to the camera has a body, a tail boom and rotor blades, and Find could list each as a row of its
  own. The one press then followed and measured the same helicopter two to five times. Now two rows seen at the same
  time are taken as one object where their outlines in the picture are one patch. An outline is the patch round a
  spot that stands out of the sky. The better row keeps its place and lists the other as a part (`body` in `--json`).
  On the Find benchmark's development part, the one press would follow 12 labelled objects as two rows or more, in
  place of 16. Three helicopters and an airplane are now followed once, and two more helicopters less often. No
  labelled object moved down a list, and the first row is on the same objects as before. Rows on two different
  labelled objects seen at the same time were never taken as one (0 of 117 pairs). It is not in `mcdonald batch`,
  which keeps its own rule.
- **A known quantity: the camera stood still** (`--still-camera` on `run` and `report`; a tick in the window; method
  section 131; IDEAS.md KN1, Av10, Av11). Two readings need a camera that neither moved nor turned. One is the
  object's speed in its own lengths a second. The other is its turn, read as a load against the kinds of flying
  object. The layers step can show that a camera moved. It can never show that one stood still, because a camera
  following the object draws a picture that holds still too. So in `run` both readings could not decide on any video.
  A person who knows the camera was on a tripod or a fixed mount can now say so. On the segment step and on the report
  card it is a tick: "The camera stood still and did not turn". The Measure form has a tick of its own. Given, the two
  readings speak, and the camera's own speed is 0 among the four unknowns. The paragraph no longer offers the camera's
  motion as a reason for a bend. The report says first: "It was given that the camera stood still and did not turn,
  so its own speed is 0." A phone said to stand still is no longer read as held in a hand. A person may say it
  wrongly. Where the background moved across the picture, the report says that the two disagree. "But the background
  moved across the picture in 64% of the frame pairs. Either the camera moved after all, or the background moved on
  its own, as clouds do in a wind." Neither reading is then made. With nothing given, every report is as it was: the 15 reference files
  rerun to the same reports. It cannot be given with the aircraft's speed (`--own-ship`).
- **Fixed: a batch taken up again after its computer died could lose a stretch of a video without saying so** (KA6;
  the maintainer's A6; method section 124). `mcdonald batch` keeps each step's results in small files, so that a run
  that stops goes on from where it was. On 2026-11-20 a computer on Harvard's cluster died during a batch. Files it had
  written in its last seconds were left with their names and no data. Taken up again, the batch read an empty file of
  Find's as a stretch of 400 frames searched with nothing in it. Every spot in that stretch would have been lost, and
  no table would have said so. Now each file reaches the disk before it gets its name. When a video is taken up again,
  each of Find's files is read back first. One that is empty, cut short or unreadable is searched again, and the
  video's log and its row in the table say so. A video marked done whose record is empty is taken up again too. No
  number changes: a small batch of real videos gives the same table with and without the fix, and after a crash.
- **`mcdonald batch` counts a bird that turns as one object** (B5; method section 124; IDEAS.md TU1, BA1, BA2). Find
  sees an object that turns as two spots, one before the turn and one after. Since 2026-11-22 the window and `run`
  join the two where the spot can be followed from one into the other. The batch did not. So a turning bird was two
  rows of its table, or none where each piece lasted fewer than 40 frames. The batch now joins them too. Its rule for
  what is one object has a version number, 2, and each row of the table gives it. A table made by the old rule is
  never mixed with a new one without a word.
- **`mcdonald batch` measures every object, and each point of a group as an object of its own** (D2; method section
  125; IDEAS.md BA3). The batch measured the twelve most likely objects of each video and listed the rest. It now
  measures them all; `--most M` still keeps a cap. Some objects are groups of points that move together, such as a
  flock. Each point of a group that was followed on 60 frames or more is now measured as an object of its own, with
  its own folder and row. `--no-members` leaves the groups whole. The points are not in the video's shared case file,
  which measures each object again alone: a point's beat was measured beside the other points of its group.
- **`drift`: Test 1 cannot say where a climb is faster than a balloon's but within its errors** (IDEAS.md TB4; method
  section 135; the maintainer's question C6). Test 1 asks whether the object holds its height or rises as a balloon
  does, at 8 metres a second or less. It fails a climb faster than that by two errors. A climb faster than 8 m/s but
  within two errors of it passed, with the words "no faster than a balloon". On the triangulated objects, 18 aircraft
  fell there, and every one truly climbs faster than a balloon. No cloud did. Test 1 now cannot say there, by both
  routes, and says why. No verdict moves: the wind test fails all 18 aircraft.
- **`drift`: a camera that did not listen at a beat's rate can no longer explain that beat away** (IDEAS.md N20;
  method section 134; the maintainer's question C6). A beat that holds in one camera's video fails Test 3, unless
  another camera watching at the same time could have seen it and did not. That second camera was judged by the
  faintest beat it could have shown. Its band, the slowest to the fastest rhythm it listened for, was not asked. So a camera that
  listened only up to 4.8 beats a second could explain away a beat of 9 a second. Now such a camera does not count,
  and the reading says why. None of the drift paper's 239 objects and none of the standing test's 173 is affected.
- **`drift`'s wind test from several cameras now leads its brightness reading with the camera that listened furthest**
  (`drift.lead_camera`; method section 134; the maintainer's question C6). Test 3 asks whether the object's brightness
  beats, as a wing or a rotor would. With several cameras, its reading opens with one camera's band: the slowest
  to the fastest rhythm that camera listened for. It used the first camera that passed. Where that camera's pictures repeated in a
  steady pattern, it could hear only up to about 5 beats a second. The reading then opened with that narrow band,
  though another camera had listened up to 24 beats a second. Now it opens with the camera whose band reaches
  highest, and lists the others after it, as before. On the drift paper's 196 objects seen by several cameras, the
  opening changes on 38. On the standing test's 126 it changes on 17. No outcome and no verdict moves.
- **Fixed: closing the window while it asked which part of a video to open left the program running with no
  window** (2026-11-28). A long video opened from the file manager first asks which part of it to open. Closing the
  window at that point hid the question but never ended it, so the program went on waiting for an answer, unseen. Two
  such programs had run for five and seven days on the maintainer's computer, one with its video reader still going.
  Closing the window now ends a video still opening, as opening another video already did. test_gui holds it, and
  fails with the fix taken out.
- **Amateur clips: every frame's own time, and the rate the frames really come at** (`clip.read_clock`, `clip.Rate`,
  `clip.picture_rate`; method sections 100 and 101; IDEAS.md AM1, S9). A video file gives its frame rate in its header.
  It also stores the time at which each frame is shown. Until now the stages took the header's rate. Four of the seven
  phone videos sent to the maintainer say 30 frames a second. Their frames come 25 times a second: an editing app laid
  them on a clock that ticks 30 times a second. So every speed in pixels a second measured on them, and every rhythm
  in hertz, was 20 % too high. Now every frame's time is read from the file, and the header is checked against it.
  Where the two disagree, the stages use the frames' own rate. The report then says so under the file's line: "The
  header says 30 frames a second, but the frames come 25 times a second." Where the steps between frames vary with no
  pattern, a track's speeds are read at each frame's own time. One frame in 25 may repeat the one before, in a regular
  rhythm. The report then says the frames hold about 24 different pictures a second, and `flicker` reads the
  brightness at the pictures' own times. Every video in the data folder, every PURSUE video and every reference case
  reads exactly as before.
- **Amateur clips: `mcdonald stars`, the stars as the fixed background of a night sky** (`stars.py`; method sections
  104 and 105; IDEAS.md AM3, F53). A phone held at a night sky shakes, drifts, turns and zooms. So every point of light
  moves in the picture, and `layers` finds no texture to match on a black sky. On seven phone videos sent to the
  maintainer, `run` could not say whether the object or the hand had moved. Where stars are in view, they are the
  fixed background. The new command finds the points of light on each frame. It fits the camera's own shift, turn and
  zoom to a map of those points. Where the stars show it, it also fits the lens's barrel or pincushion. It then
  measures a point against a fit made without that point. The point is named by a place (`--at X,Y@FRAME`) or by
  mcdonald's track of it (`--track`), its position in each frame. Every other point followed for two seconds or more is
  the comparison. The point `MOVES` against the stars where at most 1 in 20 of them is as fast, and its rate is at
  least four times its own error. It `HOLDS STILL` where its rate is within the stars' own wander, and that wander is
  smaller than its motion in the picture. Where fewer than four other points are followed at the same time, the answer
  is `NO POWER`: too few real stars. The rate is given in pixels a second, and in degrees a second with `--fov` or
  `--graticule`. The command writes the object's path, the picture's zoom and turn, every track and a figure. It also
  writes the star map that a plate solve would take; the solve itself is left as a hook (IDEAS F53). On drawn star
  fields, through x264 too, a point crossing at 13 pixels a second `MOVES` at its rate, and every star holds still.
  On the phone videos, the circled point of clip E moves against the stars at about 17 pixels a second. It does so
  for 21 seconds, faster than all 69 stars measured beside it. The point an arrow marks in clip B cannot be told apart
  from the lit trees below it: one of its 30 stars there moves as fast. The two videos with no stars, clip A and
  clip C, have `NO POWER`. `run` does not call the new command, so no existing report changes. A new suite,
  `tests/test_stars.py`, adds 34 checks.
- **Amateur clips: an object the camera keeps in view is followed by its own picture** (`autolink.follow_by_template`;
  `mark --no-window --link --follow template`, `run --follow template`; method sections 108 and 109; IDEAS.md AM14,
  S2). One of seven phone videos sent to the maintainer was filmed from a car. In it, the phone keeps a dark,
  lens-shaped object near the middle of a cloudy sky. Road walls, lamp poles and lorries sweep past in front of it. The
  object moves with the clouds round it, so nothing about it moves against the background, and Find does not list it.
  The link can now follow such an object by its own picture. Each mark gives a template: the object's pixels and the
  sky just round them. On every frame the template is matched round where the object should be, at a few sizes, because
  the phone zooms. A frame counts only where the match beats what the template does on the background beside the
  object. It must also be nearly as good as on the frames just before. Where a pole passes in front, the frame is lost,
  and the track does not jump to something else. The object is taken up again only where it matches as well as before.
  Every mark is a new start, as in the spot link. The track file then gives the object's box on each frame, and the
  track sheet draws that box. On that video, from three marks, it held the object on 445 of the 525 frames from 256 to
  780. It lost the frames where a pole, a bridge or the frame's edge hid it. This way of linking is used only when
  asked for, so every other link, case and report is as it was.
- **Amateur clips: when an object followed by its own picture grows, the scene round it says whether the camera
  zoomed** (`camera.template_check`, `autolink.template_of`; method section 120; IDEAS.md AM23). A link that follows an
  object by its own picture (method section 108) knows how much larger the object is drawn on each frame. That growth
  can be the camera zooming or the object coming nearer. The track file now gives that scale on every frame with its
  error, a new column `scale_err`. The camera stage then reads how much the scene round the object grew between pairs
  of frames, from the same templates the layers check matches. If the scene grew as the object did, the camera zoomed.
  Then the zoom is taken out of the track, and the object's size is its box in the first frame's pixels. If the scene held
  its scale, the object came nearer or grew, and its time to contact is read from its box. Where the scene cannot be
  read, as over an empty sky, the report says the object's picture grew and that the cause is not measured. Then
  nothing reads an approach or a size from it. On clip D, one of seven phone videos sent to the maintainer, the
  object's picture grew 6.5 times. The scene round it grew with it on the frame pairs where it could be read, so the
  report now says the camera zoomed. A track that does not come from this kind of link is measured as before, so every
  other case and report is unchanged.
- **Amateur clips: `mcdonald edits` finds a video's pieces before anything is measured** (`edits`; method sections
  102 and 103; IDEAS.md AM2, AM10). Most videos of unidentified objects that reach a person have been through an
  editing app. A title card, the same footage again enlarged or slowed, or an arrow drawn on it is common. Measured as
  one piece, the start of a replay reads as a jump of the object. Its enlargement reads as growth. `mcdonald edits
  VIDEO` reads every frame once and says which frames are which. It finds cuts, title cards and other held pictures.
  It finds stretches that show each picture 2 to 4 times as long as the rest of the video. Those were slowed in
  editing, or filmed at a slower picture rate. It finds replays along the path of a bright point on a dark sky, with
  how much each is enlarged and slowed. And it finds what was drawn on the video in editing, such as arrows, circles
  and stickers, with the point each one picks out. Its first line says which frames are the original footage to
  measure, and a figure shows the pieces in time. On seven phone clips sent to the maintainer it found the three
  replays, the three title cards, the two slowed replays and the five drawings known in them, and nothing else. `mcdonald run` now reads the video's edit too. The frames it measures may cross a cut or the edge of a card,
  a replay or a slowed replay, or lie in one. Then the report's missing quantities name the original footage to
  measure instead. Every other case is as it was: the 15 reference case files rerun to the same reports, and on all
  843 videos of the reference-data folder no reference case's frames touch such a piece. On PURSUE it finds no
  replay, and title cards only in the four releases that were edited with them, such as PR051 and PR055.

- **Amateur clips: `mcdonald run` reads a video's edit once, not at every run** (`edits.measure(keep=)`, `edits.kept`;
  method section 121; IDEAS.md AM24). Since the edits strand, `run` reads every frame of the whole video to find its
  title cards, cuts and replays. A window's run, a `batch` and a shared file's rerun start afresh for each object, so
  the same video was read again and again. Its reading is now kept in the storage folder, in readings/edits/.
  It is used again only for the same file, unchanged, read by the same version of `edits`. The file's size, its time
  of change and a fingerprint of its first and last million bytes must all match. Any other file, or any change, is read
  again. `mcdonald edits VIDEO --fresh` reads every frame again. The reports are the same either way. The 15 reference case files rerun to
  the same 812 outputs with the reading made afresh, kept from an earlier run, or kept by another version. Kept, they
  rerun in 6,605 s instead of 7,788.
- **Amateur clips: `mcdonald edits` finds replays in daylight by their pictures** (`edits.replays_by_picture`; method
  section 122; IDEAS.md AM25). A replay shows earlier footage again, often enlarged, slowed or both. Until now `edits`
  found one only along the path of a bright point on a dark sky. It now also compares the pictures. Each picture after a
  join is shrunk and looked for in the earlier pictures. A panning camera shows the same piece of scene in many
  frames, so a single picture cannot say when it was filmed. The camera's own small shake can: the replay's next few
  seconds must repeat the shake of the original. Then every picture of the replay must match its original, with the
  crop held still. Filming the same view again does not pass, because the shake differs. A camera that held still
  cannot be told apart from that, and `edits` says so. On drawn videos it finds replays enlarged 2 and 3 times and
  slowed 2 and 4 times, with each factor to 1 %. It finds a replay with a cut inside it in two parts. It never called
  a replay where the same view was filmed twice (0 of 160 drawn videos). On the 843 videos of the reference-data
  folder it calls no replay, and everything else `edits` reads is as it was. The search takes about a seventh longer
  than before, once for each video.

- **Amateur clips: a hand-held phone's shake is not read as the object's flight** (`report.Case.nothing_behind`,
  `Case.consumer`; method section 106; IDEAS.md AM4). Seven phone clips sent to the maintainer showed a lone light on a
  black sky. With nothing behind the light, `layers` had nothing to measure the object's motion against. Yet the
  checklist said the object moved against the background. The reasoning read a curve, a pigeon's turn, a sudden change
  of velocity and a straight flight toward the camera into the hand's shake. Now, on a phone's or a consumer
  camera's video, the checklist answers "Can't tell" both to whether the camera moved and to whether the object moves
  against the background. A video is a phone's or a consumer camera's when the phone left its own tags, or when
  nothing is drawn on its frames and a phone or consumer software wrote the file. The reasoning puts one sentence in place of the turn, the comparison, the change and
  the ways of moving. It says that the object's motion in the picture is the camera's and the object's together, and
  that nothing here separates them. The case keeps every number. Every PURSUE reference case reads its sensor's display, so none changes.
- **Amateur clips: the thermal set does not weigh a phone's video** (`report.Case.reasons`, `Case.grade`; method
  section 106; IDEAS.md AM5). The beat's reason weighed a phone's clip against 432 labelled tracks of thermal infrared
  video. Those tracks come from other cameras, so on a phone's or a consumer camera's video the reason now carries no
  weight and says why. The figure of the labelled set says so under it, and a bird named on such a video is marked as
  indirect evidence in how sure the conclusion is.
- **Amateur clips: focus hunting is named** (`focus.hunting`, `camera.measure`, `report.Case.focus_runs`; method section
  107; IDEAS.md AM6). A phone's autofocus breathes on a point of light at night. The point swells into a round disc and
  shrinks back while its position goes on as before. The camera step names that as the camera's focus changing, where
  it lists the steps in the object's size. Those frames are left out of the object's size and of any reading of an
  approach. Nothing of the kind is found on the reference cases.
- **Amateur clips: `phone` says what a copy says of itself** (`phone.history`, `phone.history_into`; method section
  107; IDEAS.md AM7). A video sent on by an app or a messenger has no frame-by-frame record, and `phone` still exits 5.
  It now says which kind of program wrote the file: Apple's own software, or one built on ffmpeg, as many editing apps
  are. It says whether the sound was dropped, and that the file's time is when the copy was made. It also names the one
  request that would change the most: the original from the phone's photo library, with the date, time, place and
  direction of filming. `run` keeps the same in its first step where the video has no record, nothing drawn on it,
  and a phone or consumer software wrote it. The report then says it in one line above the conclusion.
- **Amateur clips: `look` shows a dark video** (`look.overview`, `--stretch` / `--no-stretch`; method section 107;
  IDEAS.md AM8). The overview shrank each frame by averaging, so a star or a faint point vanished, and a night sky
  recorded at 2 of 255 showed black. On a dark video, one whose median level is under 16 of 255, each tile is now shrunk
  by the brightest pixel of each block and stretched from its median level to its brightest few. The sheet says so.
- **Amateur clips: `comotion` keeps a table for each call** (`comotion.csv_name`; method section 107; IDEAS.md AM9).
  Two calls into one folder wrote the same file, so the second replaced the first. Another window of frames, baseline,
  step or ring is now named in the file's name, as `<tag>_comotion_256-556_b30.csv`. The default call keeps its name, so
  no report's link changes.
- **Satellites: `mcdonald sky` matches an object to a satellite, on its place, its rate and its direction together**
  (`satellites.py`, `_vendor/sgp4/`, `sky.py`; method sections 116 and 117; IDEAS.md AM18, AM19, F37). A satellite's
  orbit is fixed at one moment by a short list of numbers, its element set. Give `mcdonald sky` the element sets, and it
  places every cataloged satellite in the sky. It uses SGP4 (Simplified General Perturbations 4), the method the sets
  are made for. The current sets come from CelesTrak, which needs no account. Past sets come from Space-Track, which
  needs one. Its login stays in a file on the maintainer's own computer, and only mcdonald reads it. Give the command
  also the path that `mcdonald stars` measured for a video, with the time and the place the video was filmed. It then
  looks for a satellite in the object's place, crossing the sky at the object's rate and in its direction. It searches
  the whole stretch of time the stated time allows. It names a satellite only when all three agree. It then says how
  often so good a match turns up by chance. That chance comes from random paths across the same sky, searched over the
  same stretch of time. It also says whether the satellite was lit by the Sun. The SGP4 code is Brandon Rhodes' sgp4,
  copied into the package under the MIT license with 11 import lines changed. It matches the published test cases to a
  fraction of a millimeter. On a drawn video of the International Space Station crossing the stars, the command named
  it, and no random path matched as well. Made wrong four ways, the same video matched nothing. `run` does not call
  `sky`, so no existing report changes.
- **Amateur clips: `mcdonald sky`, what was in the sky for a time and a place** (`sky.py`, `_vendor/astronomy.py`,
  `bright_stars.csv`; method sections 114 and 115; IDEAS.md AM15, AM17, F37, F39). Give the new command a time and a
  place. It gives the Sun's height and the light it means: day, civil, nautical or astronomical twilight, or night. It
  gives the Moon's place and phase, the planets with their brightness, and the bright stars above the horizon. Each
  comes with its bearing, its height and how fast it crosses the sky. Give it a direction too, and it lists the bodies
  near that direction. Each comes with the chance that a random direction in the sky, at that time and place, has a
  body as bright that close. A place alone never says what a light is, and the command says so. For that direction it
  also gives the least height at which sunlight reaches it. A satellite shines by reflected sunlight, so it must be
  higher than that. Satellites themselves come next. The command already has the place where their positions will
  plug in, and the same test of whether each one is in sunlight. The positions come from Astronomy Engine by Don Cross, copied into the package unchanged (under the
  MIT licence; see THIRD_PARTY_NOTICES.md). They agree with those of NASA's Jet Propulsion Laboratory (its Horizons
  service) to within 17 seconds of arc. The stars are the 9,096 of the Yale Bright Star Catalogue, 341 of them with the
  names the International Astronomical Union gives them. The maintainer chose these: the engine copied in rather than
  installed, the Yale catalogue, and satellites left for the next round. Without a time and a place the command cannot
  place anything. `run` does not call the new command, so no existing report changes.
- **Amateur clips: `stars` names the stars, and measures in degrees** (`platesolve.py`, `stars.measure`; method
  sections 114 and 115; IDEAS.md AM16, F53). A pattern of stars is a map. `mcdonald stars` now matches the brightest
  points of a frame to the catalogue's stars, with no time or place needed. Where they match, it knows how many pixels
  make a degree, how wide the picture is, and where the camera pointed. It follows the named stars through every frame.
  So it measures the object's path across the sky in degrees a second. Give it a time and a place too, and it gives the
  bearing and height. It also draws the horizon in the picture and places the Moon and planets in it. A match must do
  far better than chance. On 1,200 drawn pictures with no true match (random points, mirror images and scrambled star
  fields), none matched. Where nothing matches, the command says why and leaves the scale unknown. On a real camera's
  test frames from the European Space Agency's tetra3, it reads 89.3 pixels a degree; the lens predicts 88.5. On two of
  the phone clips sent to the maintainer it names Deneb, Schedar and dozens of other stars. There, the circled point of
  clip E crosses the sky at 0.63 degrees a second. The two clips with no stars are refused. `--no-plate` leaves the
  match out. A new suite, `tests/test_sky.py`, adds 101 checks.
- **Amateur clips: `run` asks the stars on a phone's night video** (`stars.wanted`, `stars.in_run`, `stages.run_case`,
  `report.Case.stars_row`, `Case.stars_said`; method sections 118 and 119; IDEAS.md AM20). On a phone's or a consumer
  camera's night video, the layers step often finds nothing behind the object to follow. Where the picture is dark,
  with a typical brightness under 50 of 255, `run` now asks `mcdonald stars` as a step of its own, right after the
  layers step. The checklist's row "Does the object move against the background?" then answers from the stars. It
  says Yes where the object moves against them, No where it holds still with them, and Can't tell where they cannot
  decide. Where the stars are identified, the reasoning also gives the picture's scale and the object's rate across
  the sky. With too few stars the report reads as before. The step is held to phones and consumer cameras. On a
  sensor's dark video, the points it follows can be the display's own drawing or the scene, not stars. No PURSUE video
  is a phone's, and no reference case is dark, so none changes. `--skip stars` leaves the step out.
- **Amateur clips: a held sensor picture says Can't tell on both background rows** (`report.Case.checklist`; method
  section 118; IDEAS.md AM21). This changes existing reports, as the maintainer decided on 2026-11-22. Where a sensor's
  picture held still on screen, the checklist said Can't tell to "Did the camera move?". The next row still said the
  object moves against the background: "Yes, about 72 pixels a second across the picture, which held still". A camera
  following its target over an empty sky and a still camera over a slow scene both give that picture. So the row now
  says Can't tell too. Its words are those of the report's first line: "about 72 pixels a second across the picture,
  but the picture behind it held still on screen, so its motion against the background is not measured". The change
  reaches that one row on 8 of the 32 reference objects (PR097's objects 1-5 and 8, PR141's two), and nothing else.
  The exercise pages quote only the conclusions, which do not change.
- **Amateur clips: a display must hold across a phone's video** (`symbology.pointer_test`, `symbology.display_holds`,
  `phone.consumer_file`, `report.Case.consumer`; method section 119; IDEAS.md AM22). One of the phone videos, filmed
  by day from a car, was read as a sensor's. The step that reads a display had found a "north pointer" by its color on
  59 of 175 frames, but it was colored things of the scene. On a file that a phone or consumer software wrote, a
  pointer must now pass a test of its own. It must be found on most frames, keep one distance from a fixed center, and
  turn steadily. Otherwise the step says that no display's pointer was found. A display takes such a file out of the
  phone's group only where it holds across the video. That video now gets the line about its copy, and the thermal set
  gives it no weight. Every PURSUE video was written by the encoder of the Defense Department's video service, DVIDS,
  so the test never applies to one.
- **Drift from one camera says "cannot say" sooner, in the same words** (`drift.counted_only`; method section 99;
  IDEAS.md KA3, N14). Lines of sight from one camera that stands still cannot fix how far away an object is. So
  `mcdonald drift --rays` cannot say whether it drifts with the wind, and says why. Before saying so, it fitted the
  path again to 2,000 copies of the lines of sight, each drawn from the readings at random, to measure how much the
  fit could vary. Each of those fits was slow, because nothing fixes the distance. On the standing test's 128 objects
  seen by one camera, a run took 20 seconds at the median and up to 13 minutes. Now the copies are drawn and counted
  as before, but not fitted. A run takes 2 seconds at the median and 12 seconds at most. The verdict, each test's
  words and the fitted path are the same. The output no longer gives how much those fits varied, and the path's
  errors come from the one fit alone. Lines of sight from several cameras, and from an aircraft's own flight, are
  handled as before. So the drift paper's three videos, its 239 Galileo objects and the results the tests hold give
  the same answers, to the last digit.
- **The standing test asks `rank` about its known objects** (`tools/known_answers.py`, measure G;
  `tests/test_controls.py`; method sections 97 and 98; IDEAS.md KA2, KA6, KA7). The standing test now asks `rank` about
  its known aircraft and clouds, and `rank` cannot answer for these cameras. `rank` orders the objects of a batch by how
  unlike they are to labelled tracks of four kinds: airplanes, birds, drones and helicopters. A track is an object's
  position in each frame, joined up. The test runs `mcdonald batch` on each camera's video of the known objects, then
  `rank`, and counts what `rank` says of each. On the part kept for setting rules, Find and Follow found the aircraft in
  79 % of the videos and the clouds in 19 %. `rank` could compare none of them with any kind. Every labelled track was
  filmed at 30 frames a second, and these cameras run at 60. Most of the aircraft are also fainter than all but 13 of
  the labelled airplanes. So `rank` raised no false alarm here, because it could not speak at all. The test's own
  aircraft, held out one night at a time, would make a sound kind of their own. Whether to build that is the
  maintainer's choice. The runner now runs a step again where a computer that failed left its output empty. No number
  of the package changes.
- **A standing test of known answers** (`tools/known_answers.py`, `tools/known_answers.sbatch`; method sections 97
  and 98; IDEAS.md KA1; ROADMAP 0.6, item 1). The Galileo Project runs three infrared sites near Las Vegas. Where two
  or three of its cameras see an object at once, the lines from the cameras cross, and that fixes where it is. Some of
  those objects are aircraft that broadcast their own tracks, and many are clouds moving with the wind. So the right
  answer is known for each. A new sample of 335 such objects was drawn on 2026-11-19, apart from the 239 that the drift
  paper's rules were set on. It was split by observing night into a part to set rules on (173 objects) and a part to
  score them on (162). One command runs the package on a part as a person would, and writes a scorecard. The scorecard
  gives the wind test's verdicts from the cameras together and from one camera alone. It counts false beats on clouds
  and aircraft in each camera's video. It sets the speed across the line of sight (the line from the camera to the
  object) and the size the report prints against each aircraft's. The data belong to the Galileo Project and are
  unpublished. They stay in a private folder that the command is given, so no data are in the repository. The method
  notes quote only counts and rates. The score part is read only at a release. No number of the package changes.
- **The window's Find makes its lists sooner, and the same lists** (`propose.search`, `progress.fed`; method section
  93; IDEAS.md WS1). Find looks at each frame for spots that move. For each spot it can also ask what the picture says
  about it: is there sky or ground all round it, and how large is the thing it belongs to. Most spots never join a
  path, so `look`, `batch` and the benchmark have asked only about the spots of the things on the list since the last
  round. The window's Find, which shows its list as it goes, still asked about every spot on the processors. Now it
  asks as the others do, each list asking only about spots no list before it asked about. Its helper processes are
  now given a few frames at a time, so that what a list asks is done at once and does not wait behind every frame
  still to search, and after each part of the video it begins asking about the things found so far. Every list the
  window can show is the same, to the last digit, as before: 213 lists on 13 videos, from 320 by 256 to 1080p, the
  longest 1,705 frames, and the list after pressing Stop. On a video with many spots the window's Find takes 2.5 times
  less time and a third of the computer time (an infrared bird video: 12 seconds on 4 cores became 5). On PR135 and
  PR113 it takes a fifth to a third less; elsewhere it is as it was. On the graphics card it is as it was. The rule
  that sends Find to the card where that is faster (25,000 pixels of a frame for each core) now also picks the faster
  for the window, in 51 of 54 tests; before, on an infrared bird video with 4 cores, it kept the window on processors
  that took 2.5 times as long as the card. No number of the package changes.
- **A case on the graphics card is up to a quarter sooner where the card checks its close calls** (`forensics.integral`,
  `forensics._settled`; method section 94; IDEAS.md WS2). Where the card's matching of two frames comes within its
  rounding of a decision, the processors match those patches again, so that the card decides as the processors do.
  That needs three tables of running sums over the frame, and making them took more time than the matching itself:
  13 of the 21 seconds this checking took on PR44. The tables are now made in place, three at a time, and begun while
  the card matches the frames, from the frame the card has already filtered. They are the same tables, to the last
  digit. With the card, PR44's case took 78 seconds instead of 102, PR144's 79 instead of 86, PR113's 27.5 instead of
  30. The processors' own matching uses the faster tables too. Every number, sentence, table and figure is the same.

- **Find under a slow pan, and the distant object a camera holds still** (`propose.long_again`, `long_peaks`,
  `order`'s `LONG_SPOT`; method sections 95 and 96; IDEAS.md FN1, FN2). A camera that follows a distant target often
  pans by a tenth of a pixel a frame. Find could not see so slow a pan, so it took the scene as still. It then counted
  the houses, masts and trees that the pan carried as things that move. Find now measures the background's motion
  again over 4 seconds, where such a pan has moved several pixels. It uses that motion only where moving the picture by
  it matches the later picture better than leaving it. So a lone target in a bare sky is not taken for the background.
  Where it is used, Find moves the frames it compares by it, and measures every row's motion against it. Find also
  compares frames 2 seconds apart, where a target the camera holds nearly still has moved clear of itself (section 90's
  long pass). Such a row is listed only if it is a spot with background all round it. That line was set from the rows
  this pass makes on nothing, at a false-alarm rate of 5 %. On the Find benchmark's development videos, the first row is
  on 212 of 294 infrared objects (from 196) and on 167 of 286 visible ones (as before). The first row's points on no
  labelled object fall in both sets: by a fifth in infrared and by a tenth in visible light. The five Galileo flyers
  keep the bird first. Find takes about 30 % more processor time, and two thirds more on the still 60-frame flyers.
- **Every reading of the tether stage sees the picture as read** (`tether.ROUNDED = False`; method section 84; IDEAS.md
  TC1; the maintainer's decision of 2026-11-19). The tether stage reads each frame of the object's window two or three
  times. On a colour video the grey level of a pixel is the mean of three colour channels. So it can lie a third of the
  way between two whole levels. When the window fitted in 600 MB, the second and third readings saw that level rounded
  to a whole one, and the first reading saw it as read. Now every reading sees the picture as read, whatever the
  window's length. This changes the tether numbers of the 18 reference objects whose colour window was that short. The
  stage's finding changes by a figure on six of them: PR097's objects 2, 3, 4, 5 and 8, and PR099's object 1, where
  "the scene moves 116 px" becomes "131 px". No answer to "does something hang under it?" changes, and no companion.
- **The shake test gives its second slope to three figures** (`integrity.three_figures`; method section 74; the
  maintainer's decision of 2026-11-19). The integrity stage's shake test asks whether the object shakes with the
  background, and prints two slopes for each direction. The second is one over a fitted slope, so near a correlation
  of zero it is a large number. It was printed to five or six figures, and its last figure differed between the
  graphics card and the processor. It is now printed to three significant figures: "-646.25" becomes "-646". The case
  file keeps the whole number. Of the reference cases, five of PR135's six objects print it differently.
- **The report's line about the graphics card gives the new count of tests** (`report.Case.computed_on_said`; method
  section 74; the maintainer's words of 2026-11-19). The line now says: "In tests on 33 objects, the card's reports
  showed the same words, verdicts and numbers as the CPU's; numbers kept in the case file can differ in their later
  digits." It also says that where the card's small difference could tip a decision about how two frames match, the
  CPU makes that decision itself. The count was checked on this code. The fifteen reference case files and PR49's
  stretch were measured on the card and on the processors: no line of the 33 objects' reports differs. Numbers kept
  in the case file differ in 99 of its fields, all but three by less than a quarter of a percent. A few rows of its
  table of each frame's shifts differ too.
- **The fifteen reference case files, made again** (the data folder's `cases/`; method sections 74 and 84). The three
  changes above and the one before them, which leaves a box with no picture out of the search, change reports. So every
  reference case file was measured again on the processors, by the commands its reports record. The new files are kept outside the data
  folder until the release, with a script that swaps them in. The new files differ from the 0.5.8 files in 1,080
  places. Each was matched to the tether change, the box with no picture or the slope's figures. The rest is the
  remake's own record, such as the time each list of objects was written. No conclusion, bottom line, grade, answer of the checklist, beat, count or verdict
  moves. The report lines that change are the tether finding on six objects, three lines of PR41 ("96%" becomes "97%"),
  and the shake test's line on five of PR135's objects. Each new file measures again to its own numbers.
- **Find for a camera that follows its target, measured and left for the maintainer** (method sections 90 and 91;
  IDEAS.md FR3, FK1, FC1 to FC4). A camera on a pan-tilt mount that follows a distant airplane or a hovering
  helicopter keeps it almost still in the picture, and Find, which compares frames a few frames and half a second
  apart, misses it. This round compared each frame with frames 2 seconds away as well, kept what that finds only where
  it is a spot with clear sky or ground all round it, measured the camera's slow pan over those 4 seconds, and counted
  a held object's motion once. The threshold for "a spot" was set so that 1 in 20 of the things the comparison finds on
  no object pass. On the benchmark's development videos, the infrared first row is on 215 objects instead of 196, the
  infrared videos whose first row is on nothing fall from 35 to 20, and the infrared first row is on nothing less often
  than before. In the visible videos the first row is on one more object, but it is on nothing 12 % more often: a house
  carried across the picture by a pan, the top of a pole, and a van that is real but has no label. By the benchmark's
  rule that rise refuses the change. Find is unchanged; the change, with its tests, waits as a patch for the
  maintainer's decision. No number of the package changes.
- **A later window of a video is extracted sooner, with the same files** (`Clip.extract`, `Clip.extract_luma`;
  method sections 86 and 87; IDEAS.md SK1 to SK3). To take frames 7980 to 8400 of a video, ffmpeg decoded every frame
  from the first and threw away the 7,979 before the window: 6 of the 8 seconds the extraction took. Each extraction
  now also notes every frame it decodes, with the frame's own timestamp, and keeps that list beside the frames. A later
  window of the same video starts decoding at a key frame shortly before it (a frame stored whole, which decodes
  without the frames before it) and picks its frames by their timestamps. The new files are used only where every
  frame decoded is the next one on the list; otherwise the window is extracted from the start, as before. The first
  window of a video is still extracted from the start, because only decoding from the first frame shows how its frames
  are numbered. This helps a case file whose objects lie at several places in one video, and the brightness planes
  that a run and a batch read for each object. Rerunning the 15 reference case files, their extractions took 101
  seconds instead of 116; PR097's eight objects took 9 instead of 18. The files are the same, byte for byte and under
  the same frame numbers, on all 843 videos in the data folder (10,843 windows). No number changes.
- **The tether stage keeps a long window's frames in memory between its readings, with the same results**
  (`tether.Frames`, `tether.cache_budget`; method section 85; IDEAS.md TC2). The tether stage reads each frame of the
  object's window two or three times. It kept the frames between readings only when the whole window fitted in 600 MB.
  A longer window was read from disk, decoded and masked each time. Now it keeps each frame exactly as it was first
  read, as many as its share of the free memory allows: a quarter of it, between 600 MB and 2 GB. It reads again only
  the rest. On a long window the stage now takes a third less time. On processors alone, PR44's 27 seconds became 17,
  and PR41's and PR089's 66 or 67 became 45; with the graphics card, PR44's 16.6 seconds became 11.5. A case with such a
  window is 3 to 11 % sooner. While the stage runs it holds up to 2 GB more memory. Every number, sentence, table and
  figure is the same, to the last digit and pixel, on all 15 reference case files.
- **Found: the tether stage's later readings of a colour video saw its brightness rounded, but only in short windows**
  (method section 84; IDEAS.md TC1). A colour video's grey level is the mean of its three colour channels, so it can
  lie a third of the way between two whole levels. When the window fitted in memory, the frames were kept with that
  level rounded to a whole one. The stage's second and third readings then saw the rounded picture; the first saw the
  picture as read. A longer window saw the picture as read all three times. Of the 32 reference objects, 25 are colour
  video, and on the 18 of those whose window was short enough the later readings saw the rounded picture. The old rule
  is kept for now, by name, so no number changes. Dropping it, so that every reading sees the picture as read, is the
  maintainer's decision. It would change some of the tether numbers of those 18 objects, and a figure or two in the
  sentence of six. No answer to "does something hang under it?" changes. Section 84 lists every number and sentence.
- **Find uses a graphics card where that is faster, with the same list** (`propose.search`, `propose.search_on`;
  method sections 81, 82 and 82.1; IDEAS.md G2). Where a computer has an NVIDIA card and CuPy, Find can now search each
  frame on the card. The work over whole frames runs there: lining up the neighbouring frames, the differences, the
  smoothing, the medians and the order of the brightest spots. Each step repeats the CPU's own arithmetic, so every
  number is the CPU's to the last digit. The Fourier transforms that find how far the scene moved stay on the CPU, on
  threads beside the card, because a card computes them a little differently. The list is the same, row for row, on
  all 441 development videos of the benchmark, the five Galileo flyers and the 11 recorded cases. So the card changes
  only how long Find takes. Find uses it only where tests showed it to be faster, where a frame has at least 25,000
  pixels for each CPU core Find may use. With 32 cores, the most Find uses unless told otherwise, that is frames of
  1280 by 720 and larger; with 13 cores, frames of 640 by 512 too; with 3, frames of 320 by 256. In 72 tests, on nine
  videos with 2 to 64 cores, this chose the faster of the two in all but one setting. There, 1280 by 720 video on 32
  cores, the card was chosen and took 5 to 13 % longer. On 1080p video the card made the list 1.1 to 1.2 times as fast
  as 32 cores, and 2.4 to 2.9 times as fast as 4. It used a third to a sixth of the computer time.
  `mcdonald --find-card yes` asks for the card on frames of any size, and `--find-card no` or `--gpu none` keeps Find
  on the CPU cores. The window's Preferences has the same choice, and says from what frame size the card is used on
  that computer. `look --propose` says where Find searched. A case made after Find on the card does not say that a card
  took part, since Find's numbers are the CPU's. Find also counts each row's points on its helper processes once they
  are free, which saves up to a few seconds on a 1080p list, with or without a card. No number of the package changes.
- **A bird case measured by the paper's rule is 7 to 19 seconds sooner, and every file is the same** (`planted.begin`,
  `flicker.ahead`; method section 79; IDEAS.md G15). Under the paper's rule, the flicker stage checks each beat it
  keeps against the video's own encoding. It plants steady dots in the clip's frames and encodes them as the clip was
  encoded, on one processor so that the result repeats exactly. That took 8 to 10 seconds, and the stage waited for it
  at its end. Now the dots start in the background as the case starts, and the stage takes them when it asks. It takes
  them only if every input is the one it asks with; otherwise it makes its own, as before. With the graphics card a
  bird case is 7 to 9 seconds sooner (PR135's object 2 took 43 seconds instead of 50), and on processors alone 9 to 19.
  Every number, sentence, table and figure is the same, to the last digit and pixel, on all 15 reference case files.
- **The overlay's glyph search is about a second sooner** (`symbology.make_glyph_template`; method section 79; IDEAS.md
  G16). It now cuts each glyph's pattern from gradients it has already made, instead of making them again for every
  glyph it tries. The tether stage also checks each candidate in the thread that read the frame, not in the main
  thread; that gains no time that stands out of the noise. The results are the same to the last digit.
- **A stopped run stops reading the video's frame list** (`integrity.frame_list`; method section 80; IDEAS.md G17).
  The integrity stage's list of every frame is read from the whole video as a case starts. When the run was stopped,
  that reading went on to the video's end. It now stops with the run, and the next run reads the list again. A list
  read to its end is the same as before.
- **Find takes less computer time, with the same list** (`propose.search`; method section 73; IDEAS.md FR2). For
  every spot that changed between frames, Find asked which object it belongs to and whether sky surrounds it. That
  was most of its time, yet most spots never line up into a path. Now, when the list is made once at the end, as in
  `mcdonald look` and `mcdonald batch`, it asks only about the spots on the paths it lists. On a busy infrared video
  this takes 40 to 60 % less computer time; on a quiet one, or in visible light, up to a quarter less. The list is the
  same to the last digit on all 441 development videos of the benchmark. The window's Find, which shows its list as it
  goes, works as before. The profile that found this (section 73) also shows where the rest goes. Starting Find's
  helper processes costs under a second, and the search itself takes the rest.
- **Why Find's first row is sometimes not on the object, measured** (method sections 70 and 71; IDEAS.md FK1 to
  FK4). On the benchmark's development videos, 29 videos had the first row on nothing while a lower row was on the
  object. Each was looked at. Most often the object was held still by a camera that follows it, in a sky with nothing
  to show the camera's motion, so Find saw it barely move; above it came pieces of still scenery joined into one row,
  or a chance line of three spots. In five videos the first row was on a real moving object that has no label. Four
  changes to the order were measured on every development video and set aside, each with its numbers. The one that
  helps most, counting a slow object's motion once where the scene holds still, puts 5 more infrared objects first
  and 3 fewer visible ones; whether Find should rank a still spot that high is left to the maintainer. No number of
  the package changes.
- **Find keeps a small object's row on the object, not on a large bright region beside it** (`propose.thing_at`;
  method section 72; IDEAS.md FR1). Find takes each spot that changed and asks which object in the picture it belongs
  to. It answered with the strongest object within reach, up to 45 pixels away. Beside a faint airplane over a bright
  airfield, that was the airfield, so the row was drawn on the ground. Now the spot must lie on the object it is given.
  On the benchmark's development videos (section 78), the first row is on 6 more infrared objects (196 of 294, from
  190) and 4 more visible ones (167 of 286, from 163). In infrared, the first row's points on nothing fell by a
  quarter. In visible light they rose by 7 %, in videos whose first row was already on nothing. The bird stays first
  on all five Galileo flyers. The 11 recorded cases keep their places on the list. One of them, PR055's enlarged disc,
  now links where it linked nothing, 15 pixels from the disc's centre. Find's lists change; no case report or golden
  does. `tests/test_measurement.py` holds it on a drawn spot beside a bright field.
- **A benchmark for Find on labelled clips** (`tools/find_bench.py`, `tools/find_bench.sbatch`; method section 78;
  IDEAS.md FB1). It runs Find as a user does, `mcdonald look VIDEO --propose --more --json`, on the labelled clips of
  Svanström et al. (2021) and on the five Galileo flyers. It scores the list by the rule of the RASTI paper's
  comparison with C-TAP: is the first row on the object, is a row of the shortlist, is any row. It also counts the
  first row's positions on no labelled object, per frame, and Find's time. `--compare` sets two runs side by side,
  object by object. It scores only the development two thirds of the clips unless told otherwise
  (`tools/find_bench_split.tsv`). On 0.5.8's saved output it gives the paper's numbers object by object: 432 of
  432 infrared objects, 405 of 405 visible ones and the 5 flyers agree on every column. Find's CPU time is counted
  over all of its processes. The study counted only the main one, which misses the helper processes that do most
  of the work: it gave a quarter to an eighth of the true time. No number of the package changes.
  `tests/test_controls.py` holds the rule on a drawn object.

**A case sooner, with no number changed: the decoding nobody used, and pictures read beside the work** (the gpu-speed
strand, 2026-11-18; IDEAS.md G13 and G14; method section 76). Measured first: with a graphics card, three reference
cases spent 13 % of their time waiting on the card and 23 % waiting on ffmpeg. Most of that decoding was of frames
nothing used. Every change below gives the same files or the same arrays as before, on the CPU and on the card.
- *A segment's frames.* ffmpeg now stops at the segment's last frame. It used to decode the rest of the video and
  throw it away: for PR113's frames 380-440, 4,851 frames, twice (the pictures, then their brightness planes).
- *The integrity stage's list of frames* (each frame's type and size, for the report's lines on the file). Reading it
  decodes the whole video, and it took 13 s of PR113's case on one CPU. It now starts when the case starts and runs
  beside it, on all the CPUs the job has. A batch reads it once for each video, not once for each object.
- *The codec's rhythm* (`flicker`'s first 600 frames' types): on all the job's CPUs, and once for each video.
- *The integrity stage's tests of the object* read their frames ahead on several threads, and the static-pattern test
  filters only the part of each frame it reads.
- A graphics card's own video decoder was tried and not used: its frames are not the same as the CPU's.

What it gained: the three cases took 156 s with the card where they took 205, and 261 s on eight CPUs where they
took 298. PR113's short stretch of a long video went from 48 s to 25 on the card. Every file each case wrote was the same, to the last bit,
before and after, on the CPU and on the card. The list of frames and the codec's rhythm read the new way were the
same, byte for byte, on all 193 videos of the reference data. The fourteen reference case files, measured again
before and after, gave the same files to the last bit on the CPU and on the card. Every test suite passes on the CPU.

- **Find's list can be made again in seconds, to try a change to its order** (`tools/find_replay.py`; method section
  83; IDEAS.md FT1). Find spends nearly all its time searching each frame for what moves, and under a second making
  its list from what it found. The new tool runs Find once on each video of the benchmark and keeps what the list is
  made from. A change to how the list is ordered can then be tried on all 441 development videos in a minute and a
  half, instead of hours. On every one of them the list made again is Find's own, to the last digit. Since Find now
  asks which object a spot belongs to only for spots it lists (FR2), the tool asks it for every spot on a path, so that
  a changed order can use them too. The order is now one function, `propose.order`, which Find and the tool both call.
  No number of the package changes.
- **The Find benchmark tells a real moving thing with no label from output on nothing** (`tools/find_movers.py`,
  `tools/find_bench_movers.tsv`; method section 83; IDEAS.md FT2). The benchmark's labels mark the object each video
  was filmed for. A row on a second aircraft, a car on a road or a bird crossing the frame counted as a mistake. Every
  such row a person would be shown, 472 on the development videos, was drawn and looked at. Each was judged a real
  moving object, scenery, or can't tell, and the judgements are kept with the rule they followed. 60 rows are real
  movers: birds, second drones and aircraft, cars and a tractor, two people walking. The benchmark now gives the output
  on nothing both ways. In infrared, the first row's output on nothing is 0.0207 positions a frame, and 0.0147 without
  what lies on a listed mover; in visible light it is 0.0245, and 0.0131 without them. A first row on a listed mover is
  counted apart: 6 of the 35 infrared videos whose first row is on no labelled object, and 7 of 23 in visible light.
  The rule a change to Find must meet is unchanged.
**The graphics card decides as the CPU does** (IDEAS.md G9, G9.1; method section 74; 2026-11-18). A case measured on
the card could say another number than the same case measured on the CPU. On PR49 frames 2680-2930 the report said
the object moved about 15 pixels a second against the background on the card. On the CPU it said 22. Two things
changed.
- **A box with no picture in it is no place to look.** This holds on the CPU too, so it changes reports. Part of a
  frame can be a constant: a patch of sky with no texture, a black border, a picture clipped at 255. Matching a
  template there compared it with nothing but the arithmetic's own rounding. The "matches" it gave were anywhere from
  0.1 to 1.0. On PR49 half of a pair's places were such places. There 6 % of the templates found their best match,
  on the card and on the CPU at different places. A place or a template with less than a thousandth of a grey level
  of detail is now left out, as a masked one is (`forensics.FLAT`). Of the reference cases only PR097 and PR41 have
  such places. On PR41 three sentences change: each says 97 % of the frame pairs
  where it said 96 %. On PR079 one number in the case's data changes and nothing in its report. The other thirteen
  reference cases are unchanged.
- **A number near a decision is the CPU's.** The card reads numbers from each match, and some lie within their own
  rounding of a decision. The decision can be which place is the best match, whether a match is good enough to count,
  or which kind of texture it is. There the card's path matches that template again by the CPU's arithmetic, and it
  keeps the CPU's numbers (`forensics.AGREE`). The CPU's own numbers do not change. On the fifteen reference cases and PR49's stretch,
  the card and the CPU now say the same in every verdict and every word, and the same bottom line. Three reports still
  differ in the last printed digit of one number, the shake test's second slope. The card's matching takes about 2.6
  times as long, and a whole case about as long as before.

**`share rerun` holds a path in a list of files as a path, whatever its shape** (IDEAS.md G6, 2026-11-18). Since
0.5.8 a string is compared by its file name only where it looks like a path. That is an absolute path, or a string
with no space in it and a file's ending. A relative path with a space in it had none of that shape. It comes from a
run with a relative `--out` into a folder named "my cases", or from a video named "PR 113.mp4". So it was held to the
letter, and a rerun in another folder "differed" in each of its files. A string in a stage's list of files, or in the
case's list of figures, is now a path whatever it looks like (`rerun.PATH_KEYS`). Every other string is still held to
the letter, each sentence among them. On the fourteen reference cases nothing changes, since all their paths are
absolute. The old rule and the new find the same differences on their 31 objects.

- **The graphics card and the CPU give the same numbers, to the last digit, where they match one frame with another**
  (`forensics.EXACT`; method section 133; IDEAS.md G9.2; the maintainer's answer B9). To measure how the background
  moves, a small patch of one frame is looked for in the next. At each place, how well it matches is a number between
  -1 and 1. Both computers make a map of these numbers in single precision, each in its own order, so their maps
  differ by a few parts in ten million. The numbers read at the best place differed by as much. Until now the card
  matched a patch again the CPU's way wherever that difference could tip a decision. Now the few numbers that are
  read, at the best place and around it, are worked out exactly, in double precision and in one fixed order. The best
  place is the one with the highest exact value. It is chosen among every place the map's rounding could have hidden
  it in, so both computers choose it, and the card matches nothing again. The fifteen reference cases and PR49's
  stretch hold 33 objects. On all of them the card's case files are now the CPU's to the last digit, in every number
  of the matching, every table and every figure. No line of a report differs. Only one step still differs a little:
  `flicker`'s check for camera shake, which the card works out its own way. Its kept numbers differ by a part in
  100,000 or less, and none of them is printed. The card's matching is also quicker where it used to match often
  again: PR097 takes 323 s on the card, where it took 371. A report the card took part in says so under its heading.
  That line now says the card's matching gives the CPU's numbers exactly. It said the CPU made the close calls itself.

  This moves the CPU's own numbers too, in every reference case file. Most move by a few parts in ten million. A few
  percent of the patches had two places that matched equally well to seven digits, and the map's rounding had picked
  one. These now take the place whose exact match is the higher, which can be many pixels away. On the CPU, a whole
  case takes about a tenth longer (the fifteen files 4,509 s on 8 CPUs, where they took 4,098). Twelve printed lines
  change on six objects, each in a number. Two bottom lines change. PR097 object 7 moves about 13 pixels a second
  against the streaked background (the background of waves and ridges), where it said 14. PR49's stretch moves about
  17, where it said 16. PR41's rate against the streaked background is 46 pixels a second where it was 50. These are
  the numbers that differed between the card and the CPU before. No verdict, word or count of tests changes. The
  method section lists every changed line.

### In 0.6.0 too: `mcdonald audio` for its methods paper (2026-11-22 to 2026-11-28)

The sound stage grew from a reader of propellers and power supplies into a reader of a file's history: what clocks
ran while it was recorded, what encodes it passed through, and where it was cut and joined. Every rule was tested on
signals planted in the 35 PURSUE and AARO sound tracks long enough to read, through the release's own encode
(docs/method.md §11; the studies are in the PURSUE analysis repository). It goes out with its paper in Acta Acustica.

**An electronic clock is not something turning.** A digital circuit makes a comb of lines, as a propeller does. PR166's
"harmonic series on 19.61 Hz" was read as "something turning steadily". A family is now an electronic clock when its
lines are held as a crystal holds them (at least 45 % of a member's nearby power in one steady tone's width) and it
shows a mark a turning machine does not make: its lowest harmonics missing, odd harmonics only, a comb held past its
40th harmonic, or a fit to a round clock such as 10000/n Hz that chance would rarely give. Held but unmarked is said
as "an electronic clock or a machine, not decided". PR166 now carries two electronic clocks, on 19.608 and 256.409 Hz.

**The band edge.** A brick wall well under the file's own encoder's (AWS Elemental's 14.8-15.1 kHz on every PURSUE
and AARO file) was made by an earlier, narrower stage; a wall just under half a common sample rate names it. PR106's
sound passed an earlier encode (11.18 kHz), and PR166's an 8-kHz stage (3.92 kHz).

**Cuts and joins from a clock's phase.** A cut moves every steady line's phase by 2 pi f dt. The stage now reads each
clock's lines for steps, judges them jointly, and says a step is timing only when two independent sources agree.
Each step says the period it is known modulo. A muted passage is a gap, not a zero. PR113 was joined every 19.99 s,
losing 0.74 ms at each join (not the 0.12 ms first measured).

**Impulses.** A record that starts or ends at full level was cut mid-sound. Regular bursts of shots are compared with
sourced gun rates, and only on an aircraft.

**The two channels (2026-11-30).** The stage read the two channels mixed into one. It now compares them: one signal
copied to both channels, a signal per channel, a silent channel, or two microphones a short distance apart hearing one
place, whose agreement falls from low to high frequencies. For two microphones it gives their spacing where a diffuse
field fits, whether each steady tone came through the air or from inside the recorder, stretches where one signal was
mixed in, and whether voices were heard through the air or mixed in on a wire. Corbell's earlier copies of PR123/PR124
and of AARO's Al Taqaddum clip read as two microphones (the Omaha copy about 13 cm apart); PURSUE's sensor tracks read
as lines (method §11, "The two channels").

**More airframes, and a targeted search.** The CH-47, the MV-22 at both rotor speeds, and the C-2A join the table, each
with a sourced speed and a measured second tone. The P-3 leaves the T56 entry (its cabins carry another tone). A
harmonic-sum search finds an airframe too faint for lines. On 38 held-out cabin spans the stage names 16 correctly,
none wrongly, and nothing on 13 spans of airframes not in the table. Guards set by false namings: a series needs its
fundamental, a series inside a denser comb names nothing, and a rotor's comb is not mains with sidebands.

**Faint mains.** Where no line rule finds the mains, the stage looks for its higher harmonics as lines, its comb summed
over the record, and its harmonics wandering together. On ENF-WHU (130 recordings with mains, 50 without) it finds the
mains in 98 and in none of the 50 (55 before).

**An outdoor microphone.** On 100 hours of the Galileo Project's Argyle microphone it names no airframe, clock, supply,
or codec family; each such false reading of an earlier version is now a rule.

**In the window.** The sound page's plain sentences carry the clocks, the band edge, the joins, and the bursts, and its
figure marks the clock lines.

**The completion round (2026-11-23/24).** Every rule below was found on a planted study, the outdoor microphone, or
the PURSUE/AARO tracks, checked on all of them, and then read once on a new held-out set sealed before it reached the
code (docs/method.md §11, "The completion round"):
- *Fewer false namings.* A lone line on a finer comb heard above it names nothing (a CH-47 cabin heard through a phone
  had been named a T56 C-130). A second tone must beat the record's own rate of peaks in a band as wide beside it. The
  targeted search reads its fundamental from the harmonics' own peaks, tries its three best, wants its tone and
  fundamental to peak inside their windows, and gives a comb at a rational ratio of another comb to that comb.
- *More found.* The search's loud-fundamental rule is for fixed-wing propellers only: weak CH-47 and MV-22 cabins are
  now found far more often.
- *The mains.* Two steady lines that agree make the mains (a quiet microphone outdoors hears only the grid's 6th and
  10th); `mains_track` follows the mains frame by frame (the two harmonics that wander together; on ENF-WHU it dates a
  recording against the grid's record within 5 s in 115 of 130 cases).
- *Clocks.* A clock heard through the video's frame rate is read as such (AARO's FLIR video: 29 of 31 unexplained lines;
  its "second 400-Hz supply" was one of them). A possible 400-Hz supply yields to a clock family that holds its lines
  and more (PR113: a 998.97-Hz family, 1000 Hz slowed by 1.001).
- *The band edge* of the background is read apart from the loud passages', and said only where the background stops at a
  brick wall the loud passages run at least 1 kHz past (PR111's clipped speech over an 11.22-kHz wall); two steep edges
  a few hundred hertz apart are one filter heard at two loudnesses (Gimbal, NASA D010).
- *A pass's speed and range* say whether they are measurements: not where the curve turns over faster than the window,
  the range sits at a bound, or other rest tones fit as well.
- Tried and withdrawn: a P-3 entry, the T56 family's 23.38x tone, and a C-130H-with-NP2000 entry (each named the wrong
  aircraft in the planted studies); a blind reader of periodic chunk marks (IDEAS Ac11).

**Round 5 (2026-11-27 to 2026-11-28): the reference version. Three more aircraft, rotors heard through phones, passes,
small drones, speech, and a file's history read more closely.** Nine agents worked on development recordings only, after
a new sealed set had been put aside, and every change was run on every study before it was kept (docs/method.md §11,
"Round 5"). On the mixing test's five development sets the round names the right aircraft in 9,761 readings where the
code of record named 8,298, and in 7,811 through a phone where it named 5,151, with no new wrong name: the three wrong
or false readings left are the old code's own. Read alone, no recording of any development set is named as the wrong
aircraft. The new sealed set is read once, by the final version.
- *Three more aircraft.* The CH-53E Super Stallion, named by its tail rotor's hum and its main rotor's beat at the
  drive's fixed ratio (Roscoe 1993's shaft speeds); the UH-1N Twin Huey, by its tail rotor and a 771-Hz cabin tone (the
  FAA's type data sheet and MIL-STD-810H); and the T-6 Texan II, by its power turbine, whose ratio to the propeller was
  read from the engine's FAA data sheet before it was measured. The table now holds ten aircraft.
- *Through a phone.* The report says where the recording's lowest pitches were cut, and which of the table's rotors turn
  under that cut; a cut over 120 Hz is more than a phone's own microphone makes (a call's, a voice memo's, or a
  messaging app's copy). A rotor whose lowest tones were cut is read from its higher ones. A second comb read under the
  cut is not taken for a second setting of the same aircraft unless the two are heard at different times, and a comb
  read over the cut is not a rotor where a propeller of the table turns in its window. Read alone through the test's
  phone, 157 of 486 recordings are named where 115 were, none wrongly.
- *Fainter aircraft.* Where nothing else names an aircraft, its tones are added up window by window before any threshold
  is set, and held to every test the other readings ask. The gap to an ideal detector told where the tones are was
  measured stage by stage: most of it is the comb's test, and about 1-2 dB is to be had without more false names.
- *New guards, each set by a false name found in development.* A comb on an audio codec's own frame rate (46.875 Hz at
  48 kHz) names nothing. A naming tone under the record's own low cut names only where it stands out by itself. The
  T-6's and the C-2A's tones must lie nearer their own ratio than their propeller's shaft order beside it (the C-2A's
  sits on its 30th, so a C-2A heard only through those two lines is not named). A propeller's shaft orders are no 400-Hz
  power supply.
- *An aircraft heard passing* (`passes`), found anywhere in 16-6,000 Hz without being told where to look, with its speed
  and closest range where every check holds. RECORD 139's A320, which the band-limited `flyover` could not follow, is
  measured on 42 of its 47 development microphones (closest range 0.93 of the truth, speed 1.01). Outdoors it detects
  aircraft within about 5 km. It is read on any recording not made on an aircraft.
- *A small drone* (`drones`): two or more rotors whose speeds keep changing, as a multirotor's flight controller drives
  them, with their speed. No drone is named in 2,174 development recordings without one; a geared engine, a slower
  machine's orders, and a passing aircraft's tones are refused.
- *Shots.* A shot's echoes and the small sounds beside it are counted with it, and records of 2 s or more are read: on
  gunshot clips that no benchmark protocol scored, the onsets per shot fell from 1.92 to 1.18, precision within 10 ms
  rose from 0.42 to 0.72, and recall from 0.81 to 0.85. A regular run of voiced sounds is a voice's syllables and is set
  against no gun, "most within" a gun's rate means more than half, and a gun's rate is set only on an aircraft: the
  eight NASA tapes and the lecture that were "within the rate of the GAU-23/A" no longer are, and the AC-130's live fire
  reads as before.
- *What was said.* `mcdonald audio VIDEO --speech` transcribes the speech with Whisper (the optional
  `mcdonald[speech]`): large-v3-turbo by default, `--speech small.en` for speed, `--speech large-v3` for the most
  accurate reading, `--speech-prompt radio` for air traffic and crew radio phraseology, and `--speech-vad off` for keyed
  radio that the voice gate drops. Each setting was measured on development air-traffic speech; the gate stays on by
  default because without it Whisper writes words on noise. Nothing else waits for it.
- *A file's history, read more closely.* Joins found from the sound's level alone, channel by channel, placed to the
  sample: PR36, PR44, PR113, and AARO's PR-002 were each processed in pieces of about 20 s, each join losing about 34
  samples (0.7 ms). A step's instant is placed on the clock lines to a few milliseconds, so PR113's period is 20.0000 s
  (it was 19.986) and NASA D009's pieces are 20 s too. PR106's two 400-Hz supplies, 0.2 Hz apart, are read apart. Two
  steep band edges a few hundred hertz apart are told as one filter heard at two loudnesses (Gimbal, NASA D010, AARO's
  PR-017) or two stages (PR111).
- *Faster where less is asked.* `flicker`'s look-alikes read only the sound's lines, not the round's slower readings.
- Tried and withdrawn: scanning an aircraft's whole speed range for the added-up tones; several ways of reading a rotor
  under a phone's cut (each lost right names or made a second setting); stricter rules for when a pass's speed and range
  are measurements. Not built: the CH-53K, the AH-64, the MQ-9, the P-3's own tones, and other aircraft without a
  sourced speed or recordings.

**Rounds 3 and 4 (2026-11-26 to 2026-11-27): named more often in noise, never as the wrong aircraft, and a seventh
aircraft.** A test that mixes held-out on-board recordings into the corpus's sound tracks, from 36 dB under the track to
24 dB over it, now measures how loud an aircraft must be to be named (the PURSUE analysis, `audio_mixtest.py`; its
protocol was sealed before it was read). Round 3 raised the named share of such mixes; round 4 removed every wrong name
the test found on open recordings. On the sealed set the final version names half of the aircraft it names alone with
them 3 dB under the rest of the track; it named no aircraft as another in 22,128 readings, and other aircraft in 2 of
13,104. Read alone, it names 71 of 133 sealed recordings of its seven aircraft, none wrongly, and none of 78 others.

- *A C-130's comb of two members* (`_few_members`). In noise a C-130 keeps its blade-pass and the double and loses the
  rest. Two members now name it where the tone lies within 0.06 % of its ratio and is one steady line.
- *A helicopter's geared tones added up* (`tones_summed`). Each tone is ranked against the same reading at speeds 2-8 %
  off, and the ranks are combined, so tones too faint to stand alone count together.
- *A comb names an aircraft only at the speeds it flies* (`_in_flight`). Governed propellers and rotors hold their speed
  to a few tenths of a per cent. The window was 3 % wide; it is now the range measured in flight, plus 0.2 % for a
  propeller and 0.3 % for a rotor.
- *A blade-pass that belongs to a slower machine names nothing* (`_slower_comb`). A CH-47's sixth and ninth rotor tones
  sit at a C-130's and a C-130J's blade-pass.
- *The UH-1Y*, the Marines' four-bladed Huey, joins the table. Its rotor beats beside an Osprey's, and it had been
  named one. It is named only by two of its geared tones together; a comb that holds both aircraft's tones names
  neither.

**Round 2 (2026-11-25 to 2026-11-26): an aircraft is named more often, and no more often wrongly.** Cabin recordings
planted in the corpus's sound tracks were named in 41 % of runs. A sealed set of on-board recordings read alone gave 40
of 72 right. Each change below was set on open recordings only, after a new sealed set was sourced, and was checked on
recordings no rule was tuned on. The method notes give each rule's numbers (docs/method.md §11, "Round 2").

The result, on the frozen code. A new sealed set of 121 on-board recordings was read once by the new version and once
by the old. The old version named 44 of them and the new one 64, neither any wrongly, and the new one named none of 90
recordings of other aircraft. Planted cabin recordings are now named in 52 % of runs, and in 43 % through a phone's
recording (18 % before). Where the second tone itself stands clear of the track's noise, 88 % are named.

- *The search reads the comb's pitch where its tones peak.* A strong comb made the search's sum flat over a stretch
  up to 2 % wide, and the search took the stretch's low end. A CH-47's rotor read 11.188 Hz for 11.243, so its second
  tone was looked for 4 Hz away. The pitch now comes from the tones' own centers, each weighed by how well it is known.
- *A rotor's second tone is followed in step with the rotor* (`tone_in_step`). A rotor's speed wanders by a few tenths
  of a per cent, and a tone geared to it wanders with it, too far for a 4-s window to hold. The tool now follows the
  rotor's own tones through the recording and reads the second tone at its fixed ratio to them. A steady tone from
  another source does not keep step, and loses. A comb that holds still proves nothing this way, and names nothing.
- *A helicopter is named by several of its tones together* (`tones_together`). Every recording was laid on one axis,
  the multiple of the rotor's hum. On it a CH-47 carries seven tones that recur from unit to unit, and an H-60 five:
  shafts, the tail rotor, and gears. One of them alone is too easy to meet by chance. Five of a CH-47's seven standing
  together with its rotor's hum name it, and so do four of an H-60's five.
- *The Osprey has three rotor speeds, not two.* The table gains its top setting, near 410 turns a minute, used for
  takeoff, hover, and landing. The earlier note that the second tone was too weak there to say was wrong.
- *A rotor is heard without its lowest tones.* Many cameras record nothing under 20 Hz, and a phone cuts everything
  under 150 Hz. A rotor's comb is now read tone by tone up to its 24th, so the missing low tones no longer hide it.
  Through a phone's recording, planted cabins are named more than twice as often as before.
- *Guards against chance.* On a recording under 40 seconds the search's second tone must stand above every place beside
  it. A second tone that belongs to another comb in the recording is that comb's. A propeller's comb and a tone heard
  at different times are not one aircraft's.
- *What the window says.* An aircraft the search names now leads the window's sentence, with the evidence that named it.
- *Not shipped.* Four ideas named something wrongly, or could not be told from chance. They are a propeller comb of
  only two tones, a second tone looked for over a wider stretch, a steady propeller's tone read in longer windows, and
  any single tone standing in for the table's. A cabin whose second tone is not there to hear is still not named. Most
  such recordings are from the flight deck, where a C-130's pump tone does not reach.

## 0.5.11 (2026-11-29)

**Python 3.10 and 3.11 work again** (2026-11-28; a tester's report). mcdonald says it needs Python 3.10 or newer, but
from 0.5.0 to 0.5.10 it measured nothing on 3.10 or 3.11. Setup passed, and every measurement then stopped with a
SyntaxError in `phone.py`. One line there used a form of f-string that only Python 3.12 accepts. It now uses
`format()`, which writes the same text. The automatic tests had run on 3.12 alone, so none of them saw it.
- With that line fixed, the tests on 3.10 and 3.11 found the window would not have lasted either. PySide6 6.12.0, the
  newest release of the Qt library the window is built on, loses one reference to Python's `None` on each Qt call
  that returns nothing. Python 3.10 and 3.11 then stop the program once `None` runs out of references ("Fatal Python
  error: none_dealloc"), which in the window takes a few minutes. Python 3.12 and newer never free `None`, so the loss
  does no harm there. On 3.10 and 3.11, mcdonald now installs PySide6 6.11 at most; `pip install --upgrade mcdonald`
  moves a 6.12.0 back to 6.11.3. On 3.12 and newer nothing changes.
- One test called a function that is new in Python 3.11 and now falls back on 3.10. Tests are not part of the
  installed package.
- The automatic tests on GitHub now also run on Python 3.10 and 3.11. They compile every file, import every module
  and count `None`'s references over five Qt calls. Only an older Python can catch either problem.
- Every test passes on Python 3.10, 3.11 and 3.14, including the 304 checks on real footage. On 3.10 that includes
  the older NumPy (2.2) and SciPy (1.15) it installs. No measured number changed.

## 0.5.10 (2026-11-23)

**The report's card says its conclusion in one short sentence** (2026-11-23; IDEAS.md TU9). The card is the summary
in the window's right-hand column. Under its label it repeated the first paragraph of the full report, which ran to
75 words on PR169. It now gives one sentence of 20 words or fewer: the finding the label rests on, with its number.
- Under "Beats like a bird": "Its brightness rises and falls 5.9 times a second, the rate of a wingbeat."
- Where a speed is given or bounded, the speed: "At the given 3 km, it moves at least 6,800 m/s across the line of
  sight (Mach 20)."
- Where only the picture's rate is known: "The object moved about 72 pixels a second across the picture."
- The other sentences of the conclusion are in the full report, one press away. These are the look-alikes, a feature
  that moves with the object, what the integrity checks found, and the object's size at a given distance.
- The box that asks for what you know is shorter too: "Its real speed needs the field of view and the distance, or a
  reference object of known size." The button beside it still says "Add what you know".
- On PR169 the card is about a quarter shorter: 629 pixels tall, from 827.
- `mcdonald run --json` and `report --json` carry the sentence as `conclusion.in_short`, beside `label` and
  `headline`. The report itself is unchanged.

**Every tooltip in the window is one short sentence** (2026-11-22; IDEAS.md TU7). A tooltip is the small box that
appears when the pointer rests on a button or a row. Many had grown to two or three sentences, and the longest ran
to 47 words. Each now says what the control does in 15 words or fewer. Nothing that mattered is lost.
- Each menu entry keeps its full line of help in the status bar and under Help → Keys and mouse.
- The rows of the report's card now say what each number is. How each was found, or how to find it, is in the full
  report. Help → Getting started says so.
- A mark's row in the table of marks says who placed it. Its whole record stays in the marks file and the report.
- The boxes for what you know of the video say what to type. What the report does with each is in `mcdonald run
  --help` and the technical README.
- Edit → Preferences… now says under the CPU cores box that the answers are the same with any number.
- On the segment step, the Shortcuts button still shows its table of keys when pressed.

**Find lists an object once where it turns** (2026-11-22; method section 110; IDEAS.md TU1). Find builds its list from
short runs of steady motion. An object that turns slows down as it turns, and Find loses it there, so one object
could come out as two or three rows. PR169 is a 14-second infrared video of one bird that turns twice. Find listed it
as three spots, and the one-press run wrote three reports. Find now asks the Follow step about such rows. It starts
at the end of the earlier row and follows the spot forward, frame by frame, with nothing to guide it. If it arrives
on the first mark of the later row, and the same holds going backward, the two rows are one object. The better row
then takes the other's frames, and the other leaves the list. The row says so: "found 3 separate times (frames 3–39,
68–251, 261–406) and taken as one object, because the spot can be followed from each into the next". Its marks are
placed in each of those stretches. PR169 is now one row, one track over 396 of its 408 frames, and one report. On
441 labelled test clips the step joined 25 pairs of rows, and each pair was one object. No labelled object moved
down a list. Find takes about 4 % longer. Rows more than 60 frames apart stay separate. So do rows with frames
between them where the spot cannot be seen. `mcdonald batch` does not use the step yet. New in
`look --propose --json`: each row's `pieces`, the stretches of frames it was found in.

**Exercise 1 is now PR169** (2026-11-22; IDEAS.md TU5; `docs/exercises/01-pr169.md`). It is still called
Birdwatching. PR169 is 14 seconds long, and the whole exercise takes 5 to 10 minutes. PR44's took 25 to 35. The page
also shows a bird that Find sees three separate times and lists once. PR44's page is gone from the list.

**The list of PURSUE videos has release 08's three** (2026-11-22): PR166, PR168 and PR169 can be opened by name.
LLE-UAP-PR004's title follows the release's own change, from "October 2023" to "January 2024".

**The report's page is white, and its plots sit in it** (2026-11-22; IDEAS.md TU8). The window is dark, and the
report's plots are drawn on white. On the dark page each plot stood in a white box, as if pasted in. The full report
now opens as a sheet of paper in the window: dark text on white, as the saved PDF has always been. A plot's white
is the page's white, so nothing frames it. Each picture sits in the middle of the page, with its caption close under
it in smaller, quieter type. The list of objects and the sound's page are on paper too. Help and the rest of the
window stay dark. No report's words or numbers change.

**The window draws its figures as files, on Linux too** (2026-11-22). While the window measured a video on a Linux
desktop, the plotting library built a hidden window of its own for every figure, on the thread that measures. Such
windows may only be made on the window's own thread, so this could leave a run hanging. Figures are now drawn
straight to files inside the window, as they always were on a Mac and on Windows. No figure changes.

**A beat's picture keeps its title on the page** (2026-11-22). Where a beat had a double, the title over the right
panel ("5.93 Hz (double 11.86)") ran off the figure's edge. It now ends at the panel's edge.

**Two found objects can be said to be the same one** (2026-11-22; method section 112; IDEAS.md TU6). Find lists
what it saw. An object seen twice, with frames between where it was not seen, is listed as two rows, and each row
gets its own folder and report. Until now only the program could decide that two were one, where their tracks lay
on the same pixels.
- *In the window, after a run:* each object's card has a quiet **Same object as…** button. It opens one line in the
  card: "This is the same object as", a choice of the other objects, **Join them** and **Cancel**. No dialog opens.
  On **Join them** the marks of both become one object's, the one with the lower number, and it is followed and
  measured again. The line under the button then says which objects are now which, and where the old folders went.
- *In the window, at Find's list:* with two or more rows ticked, **They are one object** sits beside **Follow and
  measure the ticked ones**. It takes the marks of all the ticked rows as one object and follows it.
- *On the command line:* `mcdonald run VIDEO --each DIR --same 1,2` does the same before it measures, and `--json`
  says what was joined.
- *What is kept:* each mark still says how it was placed. The marks file records who said the objects are one, and
  when. The old folders are set aside in `earlier/<date>_<time>/` inside the results folder. Nothing is deleted.
- *What the report says:* above its conclusion, that the objects were made one because a person said so. It then
  says what the track did where the marks of one meet the marks of the next. Either the track passes through the
  marks of both, or "The track does not join them", with the frames. Your word decides, and the report does not hide
  what the track found. No other report changes.

**A case can be started over** (2026-11-22; method section 111; IDEAS.md TU3). A case's results folder holds what
the next run goes on from: the marks, the track, the reports and each object's folder. Until now, only deleting
files by hand made mcdonald forget them.
- *In the window:* a quiet **Start over** button sits at the foot of the Measure the object box whenever something
  is saved for the open segment. File → Start this segment over… does the same. The box asks first: "Start over? The
  marks, tracks and reports saved for this segment will be set aside in a folder named earlier. Nothing is deleted,
  and the video stays open." On **Start over** the results are set aside, and the window is as it was when the video
  was first opened. One line then says where the results went. **Keep them** changes nothing. No dialog opens.
- *On the command line:* `mcdonald clear DIR` does the same for a results folder. `mcdonald clear VIDEO --n0 A --n1 B`
  finds a segment's folder as every command does. `--dry-run` lists what would be set aside and changes nothing.
  `--delete` removes the results for good. `--json` prints what moved and where.
- *What is set aside:* every file named for the case, and every `object-N` folder. They go into
  `earlier/<date>_<time>/` inside the results folder. To bring a result back, move it out of that folder.
- *What stays:* the video, its saved frames, other segments' folders and files not named for the case. The zoom
  states that `mcdonald zoom` wrote stay too, because a later run reads them, and so does a shared file's thread. A
  file made by `mcdonald share` leaves the `earlier` folder out.

**The one press keeps to the number of objects you say** (2026-11-22; method section 111; IDEAS.md TU2). On the
segment step you can say how many objects you are looking for. Where results were already saved, the one button
ignored that number and measured the saved objects again. On PR169 it had followed one bird as three objects, and
it measured all three again after the count was set to 1. The press now compares the count with what is saved.
Where the saved objects were the press's own choice, made for another count, the button says **Begin** and the press
starts over by itself. It sets the old results aside, looks again, and takes as many objects as you said. When it
ends, the box says where the old results went. With the same count, **Measure again** measures the saved objects again, as before. Objects that a
person chose are never set aside this way: marks placed by hand, a row chosen from Find's list, or rows ticked
there. The press goes on from them as before, and **Start over** is there to press. One more thing changed in the box. A
video opened again whose folder already held several objects showed **Begin** with its three lights off. It now
shows **Measure again** with the lights lit, which is what the press does there. No report changes.

**The window's report card no longer lists the tests** (2026-11-22; IDEAS.md TU4). The card in the right column
showed each test of the report as a question, with its answer in a word, above the numbers. A case has up to 15 such
rows, and a video with several objects has a card for each, so the column grew long. The card now shows the
conclusion, the numbers found and More, which still holds the reasoning. The table of tests is where it was in the
full report, under the conclusion's sentence. Press Full report on the card to read it. No report changes, and
`run --json` and `report --json` keep their `checklist` field. Help → Getting started says the same.

## 0.5.9 (2026-11-19)

**`mcdonald drift` refuses lines of sight that no single straight path passes through** (2026-11-19; method section
92; IDEAS.md TB1). With cameras on the ground (`--rays`), the stage fits one straight path to every camera's lines of
sight. Until now it judged that path even where the cameras were watching different objects. One cloud in the drift
paper's table was called "not drifting" that way. Two cameras held a slow cloud while a third site watched a small,
fast object. The stage now asks how far each camera's pointing would have to be off for one straight path to pass
through all the lines of sight. Where a camera would need more than 19 times the pointing error stated for it, the
height test (T1) and the wind test (T2) say they cannot say, and say why: "no single straight path fits these lines
of sight", with the camera, the angle and the degrees. The 19 comes from a null: 6,073 aircraft tracked by their
transponders, none of them in the paper's sample. The rule refuses one such aircraft in 500 (12 of 6,073). It
refuses the paper's mismatched cloud and two other objects known to be wrong matches. Of mismatches made on purpose
it refuses 93 to 95 in 100 where one of the two objects is an aircraft. Where both are clouds it refuses 51 in 100:
two clouds in one wind move alike. On the paper's 239 objects only the mismatched cloud moves, from "not drifting" to
"cannot say". An aircraft's own track (`--platform`, `--los`) is not touched, and the four known answers' files are
the same to the byte. New fields in the path: `misfit`, `misfit_camera`, `misfit_angle`, `misfit_deg`,
`misfit_rms_deg`, `misfit_gate`, and each camera's `pointing_asked_deg`.

## 0.5.8 (2026-11-17)

**The wind-drift tests, made ready for the drift paper** (2026-11-17; ROADMAP 0.5.8; method sections 34 and 66 to
69). `mcdonald drift` asks whether an object moved with the wind. Its second test, T2, compares the object's motion
with the winds. This release gives T2 a new input, a way to say how slow a flier it would have caught, and three
changed rules. Its third test, T3, asks whether the object's brightness beats. T3 gains a control against a beat that
only follows the track, and it now says what it covered. Each rule was decided by the maintainer on measurements made
that day. Three of the four known answers change in their numbers or words, as listed below. None changes its verdict.
- *AARO's Puerto Rico lanterns:* T2's tolerance and one number in its reading.
- *The Yemen video:* T2's reading, seven fields added to it, and the verdict's reason.
- *PR051's second leg:* the verdict's reason, and T3's reading, which now names its band.
- *The Santa Barbara helicopter:* nothing.

*Three rules of the wind test changed.*
- **A fast flier fails, however poorly its velocity is known.** From lines of sight, T2 fails a body that needs
  10 m/s more through the air than its tolerance allows. The tolerance already counts two errors of the fitted
  velocity. Until now T2 first asked whether those two errors were under 5 m/s, and said "cannot say" where they
  were not. So an airliner at 120 m/s, known to 10 m/s, could not be called a flier. T2 now asks the fail rule
  first. Short of that margin it says "cannot say" as before, and it still never passes such a body. On the Galileo
  Project's 80 aircraft with known tracks, T2 now fails all 80. Before, it failed 30 with each camera's own pointing
  error at its default, and 2 with the larger error the cameras measure. Three of 119 clouds also fail now. They
  move at 19 to 122 m/s, which no cloud does. No known answer's file changes.
- **A weather model's wind is allowed 2 m/s of error, where it was allowed 3** (`MODEL_WIND_ERR`). The 3 m/s was
  chosen on the same clouds it was scored on. Against weather balloons, which move with the air, 2 m/s covers what a
  drifter needs 91 times in 100. A true drifter then passes 80 times in 100, and a body flying 5 m/s through the
  air passes 20 times, where it passed 33. A body at 10 m/s passes 4 times in 1,000. The clouds need more than the
  balloons do, and fewer of them pass: 55 of 119, where 68 did. Balloons flown at Las Vegas on the same days show
  that this is the clouds and not the model.
  - *AARO's Puerto Rico lanterns:* the tolerance goes from 10.5 to 9.5 m/s. The reading says "a model's own error
    (2)" where it said "(3)". They need 1.4 to 3.6 m/s and pass as before.
- **From the ranges on a display, T2 has a new rule, and its pass no longer decides the verdict.** This is the route
  of the Yemen video. The old rule passed when the model's winds put the object's sideways motion on the correct
  side of the aircraft's heading, at every hour and place given. It read no size and could not fail. Measured
  against balloons, it passed a true drifter 27 times in 100 and a body flying 50 m/s 12 times. The new rule asks
  how far the sideways motion is from the nearest hour and place given. It passes within two errors of the fit plus
  4.8 m/s, the size a model's error on such a difference stays under nine times in ten (`WIND_DIFF_ERR`). It fails
  10 m/s or more beyond that. Scored on balloon stations it was not set on, a drifter passes 97 times in 100. A
  body crossing at 50 m/s fails 72 times in 100. But bodies flying 5 and 10 m/s pass 95 and 83 times in 100, so the
  pass cannot tell a drifter from a slow flier. T2 from the ranges is therefore no longer a strong test. Only T2
  from lines of sight, or a tracer at the object's depth, can carry "consistent with wind-borne drift".
  - *The Yemen video:* T2 still passes. The nearest hour and place is 2.7 m/s short of the measured motion, against
    6.3 allowed. Its verdict is unchanged and now rests on the pieces it shed: "passed T4a and failed none", where
    it said "passed T2, T4a". T2's reading is new, and seven fields are added to it. Every field it had keeps its
    value.
  - *PR051's second leg:* only the verdict's reason changes its words. It now reads "no strong test (T2 from lines
    of sight, or T4a ...) passed".
  - *The Santa Barbara helicopter:* nothing changes.

*`mcdonald drift --rays`: cameras on the ground, each with its own clock and its own pointing* (method section 66).
The drift test finds an object's height and its velocity from lines of sight that cross. Until now those could come
only from one aircraft's display as the aircraft turned (`--platform`, `--los`). Several cameras standing kilometres
apart see an object at once, and their lines of sight cross without any camera moving. They now go in directly:

```bash
mcdonald drift --rays rays.csv --cameras cameras.csv --winds model.json --ground-m 600
```

- *The rays file* has a row for each reading: its time, the camera's name, the azimuth, and the elevation or the
  depression. The time may be seconds from any zero, a unix time or an ISO time. The cameras' places go in the rows
  or in a small cameras file. Several cameras may read at the same instant.
- *No video is needed.* The `video` argument is now optional for the whole command. Only the inputs timed by a
  video's frames need it, or `--fps`, and the command says so. A call that gives a video does what it did.
- *Each camera has its own pointing error.* An aircraft's display has one true north, and the test carries one
  shared error for every azimuth. A calibrated camera is off by its own small angle, in azimuth and in elevation.
  Two cameras' errors change the angle at which their lines of sight cross, and with it the range. The test now
  carries a constant error of each camera in both angles. `--pointing-err AZ,EL` says how well a camera's pointing is
  known. By default it is the error given for one reading (`--los-sigma`, 0.3 and 0.1 degrees), which is a judgement.
  The Galileo cameras measure about 0.7 and 0.4 degrees.
- *Each camera's readings have their own scatter,* and the resampling that gives the errors draws each camera's own
  readings.
- *One camera cannot say.* A camera standing still cannot range what it sees, and the test says so in those words.
  Two cameras under 40 metres apart are refused as well.
- *The winds' hour* comes from the rays' own times where those are unix or ISO times, unless `--when` is given.
- `--reference shared` fits the cameras as an aircraft's rays, with one azimuth reference for all. With the times of
  the earlier workaround it gives the earlier numbers to the last digit (239 of 239 Galileo runs).

On the Galileo Project's 239 triangulated objects, with each camera's own pointing at the default and the three
rules above: no aircraft is called drifting, and T2 fails all 80. T2 passes 55 of the 119 clouds. Against the
aircraft's own transponder speeds, two stated errors hold the truth on 66 % of aircraft, where one shared reference
gave 50 %.

For the paper the same 239 objects were run as the maintainer decided. Each ring camera is a camera of its own, and
each camera's pointing is taken as known to 0.7 and 0.4 degrees. The beat test reads brightness records made with
its new control against a tracker's jitter (below). The verdicts, as drifting, cannot say and not drifting:

| group | objects | drifting | cannot say | not drifting |
|---|---|---|---|---|
| aircraft with known tracks | 80 | 0 | 0 | 80 |
| clouds | 119 | 44 | 74 | 1 |
| pairs of clouds matched by mistake | 40 | 11 | 29 | 0 |

- All 80 aircraft are called not drifting, each by T2. The one nearest its tolerance is 41.5 m/s beyond it.
- The one cloud called not drifting is two different things matched as one object. Its lines of sight miss the
  fitted path by 3.6 degrees. Nothing in `drift` yet refuses such a fit (IDEAS.md TB1, after this release).
- Without the jitter control, five more clouds failed the beat test.

*`mcdonald drift --plant`: how slow a flier the wind test would have caught* (method section 67). How fast a flier
T2 catches differs from one video to the next. Asked with `--plant`, `drift` now measures it on the video's own
geometry and winds. It plants bodies at the place and height the lines of sight fixed. Each moves with the air plus
a speed through it, from 5 to 50 m/s, in eight directions. Each is seen along the real lines of sight, with errors
the size of the real ones, and goes through the same fit and the same test. The result is a table by speed and a few
sentences. They give the speed from which every planted body failed and the speeds at which the test could not say.
They also say whether any flier passed as a drifter, and how often a planted drifter passed.
- *The air.* Where the object passed the wind test, the bodies are planted in air that moved as the object did. Where
  it did not, they ride the winds given, one after another (`--plant-air` chooses).
- *From an aircraft or from cameras.* It works on lines of sight from either (`--platform` and `--los`, or `--rays`).
  On cameras each planted body keeps each camera's own errors, and its fit carries each camera's pointing error.
- *AARO's Puerto Rico lanterns,* with the rules above. A body flying 25 m/s or more through the lanterns' air fails
  whichever way it flies. From 5 to 20 m/s the test cannot say, but for one body of 32 at 20 m/s. No flier passes as
  a drifter, and a planted drifter passes 32 times in 32. The drift paper's figure was made under 0.4.3, when the
  tolerance was 7.2 m/s; it is 9.5 now. Then, five of eight fliers at 20 m/s failed and two of eight at 5 m/s
  passed.
- *Forty of the Galileo Project's triangulated clouds,* with the rules above, each ring camera a camera of its own
  and its pointing known to 0.7 and 0.4 degrees. 27 of the 40 pass the wind test and are planted in their own air.
  On those 27 a planted drifter passes 98 times in 100. The test fails 42 in 100 of the planted fliers at 15 m/s, 82
  at 20 m/s, 96 at 25 m/s and 99 at 30 m/s. From 40 m/s it fails every one. At 10 m/s and under it fails none: there
  it mostly cannot say. A planted flier passes as a drifter 23 times in 100 at 5 m/s and 2 times in 100 at 10 m/s.
  So the test catches a fast flier and cannot tell a slow one, such as a bird, from a drifter. On the other 13
  clouds the lines of sight do not fix the velocity at this pointing error, or the cloud is beyond the tolerance.
  The same clouds measured that morning, before the rules changed and with one shared reference, gave 33 and 5 in
  100 passing at 5 and 10 m/s, and every flier failing from 30 m/s.
Nothing changes for a call that does not ask. It takes minutes: 289 fits, each as long as the video's own.

*How far a weather model's wind is from the air's own motion* (method section 68; `tools/wind_model_igra.py`). The
measurement behind two of the rules above. The known answers are weather balloons: 8,129 flights at 18 stations in
2026. One to six kilometres up, the model's wind is about 2.1 m/s from the balloon's, half the time. One time in ten
it is more than 4.3 to 4.6 m/s off. Balloons are fed into the models, so a model is at its best where one flew. The
model's error on the difference between the winds at the Yemen video's two heights is about 3 m/s across a heading.
The video's least shortfall is 2.7 m/s, so it fits drift, and it fits a body flying 5 to 10 m/s as well. The tool
repeats the measurement from public data and scores the new rule; two tables hold its numbers, and a test holds them.

*A beat that only follows the track is no longer called the object's own* (method section 69; IDEAS.md N8).
`mcdonald flicker` reads an object's brightness in a small disc that rides the track. A track has jitter, the small
scatter of the object's measured position from frame to frame. Over an object wider than the disc, each small jump
puts the disc on a brighter or a darker part. The brightness then rises and falls with the track, and the stage heard
that as a beat. On the Galileo Project's cameras it called such a beat on 7 of 303 videos of clouds, and `mcdonald
drift` then failed 5 of 119 clouds on its beat test. A cloud has no wingbeat.
- *What is new.* For every beat it would call the object's own, the stage now asks how much of it follows the
  track's jitter. It learns how the brightness follows the jitter at rates away from the beat, and takes that part
  out. A beat that keeps under half its strength is the track's. The finding then reads "the beat is the track's,
  not the object's: no beat of its own", and a note says what would show a beat of the object's own. The reading
  can take a beat away. It never gives one, so no object that was silent can gain a beat.
- *What it was held to first.* It was measured before it was built, on every known bird a track could be had for.
  That is 147 beats of known birds, on hand-labelled tracks, on the papers' tracks and on mcDonald's own. Every one
  keeps 70 % or more of its strength. The seven cloud beats keep 8 to 32 %. The line of one half sits in the gap
  between them. Unrelated jitter from another video takes a beat under half 9 times in 10,000.
- *What changes in a report.* No reference case changes its conclusion, and no known bird loses its beat. The
  fourteen reference case files were measured again: all 31 objects conclude as before. Each beat gains its reading,
  and no other measured number moves.
- *One false alarm of record is gone.* A helicopter of the labelled infrared set (IR_HELICOPTER_043) was named a
  bird at 2.09 Hz. Its beat follows its track, and it now has no beat of its own. A drone that the paper's rule
  refused (IR_DRONE_011) now has no beat of its own either. No labelled bird's answer moves.
- *The report's weights follow the record.* The report says how much more common an answer was on labelled birds
  than on labelled aircraft, drones and helicopters. With one false alarm fewer, a named bird is 74 times as common
  on birds, where it was 37. Under the paper's rule it is 66, where it was 33. Both now rest on one helicopter.
- *The screening sentence.* For a beat between 7.9 % and 21 % of the brightness, the report now says: "None of the
  288 others the test could judge beat so strongly, so on this test they are screened out, though up to 1.0 in 100
  might be". It said before that the others were not screened out by it.
- *The reference reports.* 22 of the 31 change in these sentences and nowhere else. In one of them the weight of
  "no rhythm of its own" also moves, from 2.6 to 2.7 times.
- *The labelled set's table of record* (`controls/svanstrom_tracks.csv` in the reference-data folder) is made again
  with it. Two of its 432 rows differ. The suites need the new table.
- *On the Galileo Project's videos.* All 513 were measured again. The seven cloud beats are now the track's, and
  the beat test of `mcdonald drift` fails 0 of 119 clouds, where it failed 5. It fails 0 of 80 aircraft, as before.
  One aircraft's beat in one stretch is also the track's. Another aircraft keeps a beat that the reading does not
  explain: a small spot crossing the 4-pixel blocks the video is compressed in. No video that had no beat gains one.
- *What was tried and not built.* Reading the brightness again on a smoothed track cleared the clouds. It also cost
  known birds their beats: 13 of 21 reference birds at one second of smoothing. A track holds the camera's own shake
  and the object's real path, and a smoothed track leaves the object.
- *Each beat records the reading* in `beat.<name>.jitter`. It holds the share kept, the share of the curve the fit
  took, and the jitter's size. The objects whose beat went to the track are named in `fields.jittered`.
- *Not done.* The reading is made on the reported beat, not window by window. It does not look for a weaker beat of
  the object's own under the one it gives to the track. Both are measured first, after this release (IDEAS.md N21,
  N22).

*The beat test of `mcdonald drift` says where a beat was seen and given to the track* (method section 34; IDEAS.md
TB5, TB6). With the control above, a brightness record can say "no beat of its own" of a video on which a beat was
seen and set aside. T3 read only the answer. On one cloud it said "only a beat over 5% of its brightness would have
shown", beside a beat of 21 % that the control had given to the track.
- *One camera.* The pass now names that beat, its strength and the share it kept:

  > no beat of its own between 1.5 and 24.0 Hz. A beat was seen at 1.72 Hz, 21% of its brightness, but it follows the
  > track's own jitter. Jitter is the small scatter of the object's measured position from frame to frame. With the
  > jitter's share taken out, 8% of the beat is left, where a beat of the object's own keeps 50% or more. So it is
  > counted as the track's, not the object's. A weaker beat of the object's own could be hidden under it, and only a
  > stronger one would have shown.

  It no longer quotes the smallest beat that would have shown. Under a beat given to the track, a weaker beat of
  the object's own is not judged.
- *Several cameras.* The reading leads with the first camera that passes. It now also names every camera whose
  beat went to its track, whichever camera leads. Until now it said nothing of another camera's.
- *The rule for several cameras.* A beat one camera holds fails T3 unless another camera, able to see it, does not.
  A record given to the track is not a beat of the object's, and no longer counts as one that agrees. Its camera
  takes another camera's beat back only where that beat is three times as strong as the one it set aside. That
  last part is a judgement, for the maintainer to confirm.
- *What moves.* Nothing but words, and three new fields that record the beat set aside. A record made before the
  control reads exactly as before, so the four known answers are the same to the byte. On the Galileo Project's 239
  objects no outcome and no verdict moves. Eight readings now say that a beat was set aside: seven clouds and one
  aircraft. Five lead with the camera whose beat it was. Three lead with another camera.

*The beat test now says which frequencies it listened in* (method sections 34, 35 and 53; IDEAS.md N10, N18). A beat
is a regular rise and fall in the object's brightness. `mcdonald flicker` listens for one between 1.5 times a second
(1.5 Hz) and a top frequency, which depends on how often the video's picture is new. On most videos that is every
frame. On some, most frames nearly repeat the one before in a steady pattern, and the stage then stops at a lower
top. Until now "no beat" read the same in both cases. It now names its band in three places:
- *`mcdonald flicker`:* every "no beat" ends with the band it covers: "a beat was listened for between 1.5 and 12.0
  Hz".
- *`mcdonald drift`:* the beat test, T3, names the band on every pass: "no beat of its own between 1.5 and 24.0 Hz".
  With several cameras it gives each camera's band where they differ, and says whether the other cameras pass too.
- *The report:* the checklist's row reads "no rhythm of its own between 1.5 and 12.0 times a second stands out above
  the background beside it". The row under Measurements gains the same band.

Where the band stops short of what the frame rate could carry, each of the three also says why:

> Faster beats, up to the 24.0 Hz this frame rate could carry, were not listened for. 78% of the frames nearly repeat
> the one before in a steady pattern, so the picture is new only 12.1 times a second. A source that delivers pictures
> at that rate does this. So does compression that copies a still scene from frame to frame, and then the object's
> own picture may still be new on every frame. This test cannot tell which, so a beat faster than 4.8 Hz may have
> gone unheard.

- *Why it matters.* On the Galileo Project's cameras this is one video in five, 98 of 494. Their files store one
  frame in five whole and copy what has hardly changed into the four between. On those videos the stage listened up
  to about 5 Hz, where the frame rate carries 24. Beats of 6 to 23 Hz planted in those videos' own brightness were
  found 0 times in 576. For 184 of the 198 objects another camera listened up to 24 Hz. For 14 no camera did, and
  their readings now say that a faster beat may have gone unheard.
- *The stage's own line is corrected.* It said "the video holds pictures in a cadence ..., so it carries 12.1
  pictures a second". That is true of a source that delivers 12 pictures a second. It is false of a camera that
  delivers 60, where the compression copies a still sky. The line now says what was measured and both things that
  make it.
- *Nothing else changes.* No band, number, answer or verdict moves. A result that does not record its band reads as
  it did, and a band is never guessed. Of the four known answers of `drift`, only PR051's second leg records one. Its
  video shows 30 pictures a second on 60 frames, and its T3 now reads "no beat of its own between 1.5 and 12.0 Hz",
  with why. The fourteen reference case files were measured again. Every number, answer and conclusion is the same.
  On each of their seven objects with no beat, two sentences grew: the row under Measurements and the checklist's
  row. All seven were listened to over the whole band, 1.5 to 12.0 Hz.
- *Not done.* The stage does not yet ask the object's own frames before it lowers the top. That would give a fast
  object on a still sky its whole band back. It is measured first, after this release (IDEAS.md N16).

*Smaller.*
- With several cameras' brightness records (`--flicker a.json,b.json`), the beat test asks whether another camera
  could have seen a third of a beat. It compared with that camera's smallest visible beat rounded to a whole per
  cent, so 1.49 % read as 1 % and 1.51 % as 2 %. It now compares the number as measured. No known answer changes.
- `--plant` checks itself by planting the object's own lines of sight again. That check now also compares the
  tolerance, which is what moves if a planted body's fit is not given the object's own settings.

**`mcdonald layers --dense`: where each layer of the background is, and how its motion changes across one** (2026-11-16;
ROADMAP 0.6 objective 3, IDEAS.md A14; method section 65). `layers` reads the background with 128-pixel templates every
96 pixels: on a 1080p frame about 80, enough to find one or two layers but not to say where they are. Asked with
`--dense`, it also places the same templates every 16 pixels on 24 pairs of frames that moved. That is about 36 times
as many matches, and a third of a second a pair on a graphics card. The design is the maintainer's choice from the
measurements of 2026-11-15:
- *What it is for:* a map of the background's layers, and the parallax between and within them (the shift of a nearer
  surface against a farther one as the camera moves).
- *Which matches count:* each video is held against two empty pairs. One is its own second frame turned half a turn; the
  other is that frame with its detail scrambled, or another video's frame (`--null-from`). A match counts only above
  the peak height at which neither keeps more than 1 % of its templates.
It writes a row a pair (`<tag>_dense.csv`), every kept match with its layer (`<tag>_dense_map.csv`) and a figure of the
map (`<tag>_dense.png`). Two layers are named by speed on the screen, the faster and the slower, with where each lies.
Across the larger layer it reads how the motion spreads, turns and stretches. A surface whose distance changes across
the picture stretches it; so can a roll of the camera, and nothing here tells them apart. On 14 reference videos it
found a second layer only on PR144, the one video with two. There the sea and the cloud tops moved 94 pixels a second
apart. It found none on the others. Nothing else `layers` gives changes, and no report reads it. On the card and on the CPU it keeps the same matches: 1 of 104,812
moved by more than 0.01 pixel on PR144. In the window it is an option under Advanced: on the Measure step, below the
layers check, "Also map where each layer of the background is", off until ticked (the maintainer's choice). On the
command line, `mcdonald run --dense` asks the same of the layers step.

**Planted objects through `mcdonald batch`: what the batch finds, video by video** (2026-11-16; ROADMAP 0.6
objective 4; method section 62.1). `mcdonald plant` writes synthetic objects into a stretch of a real video, with a
table of where each one is on every frame. A planted video now goes through `mcdonald batch` like any other video.
Then `mcdonald plant --table PLANTED --control CONTROLS` holds the batch's folders against those tables. For each
planted object it says three things: whether Find listed it, whether the batch's own rule made an object of it, and
whether the batch then followed it. Beside each video it gives what the batch makes of the same stretch with
nothing planted in it. The batch itself is not changed.

The first run planted 3,856 objects in 80 copies of stretches of 8 PURSUE videos. The batch followed 19 % of them
over half their frames, from 8 % on PR051 to 26 % on PR135. Of the plain bright points that move and stay on screen,
it followed 67 %. Most of the rest were never on Find's list. Of those Find listed and the batch did not take, nearly
all were seen on fewer than 40 frames. Find sees a slow or faint object on some frames and not on others, and the
batch's rule counts only the frames it was seen on. Where nothing was planted, the batch found 25 objects in 7,900 frames, and 21 of
them are in the videos themselves.

**The planted beats through the batch** (2026-11-17; method section 62.2). The same planted videos went through the
batch again, with `flicker` measuring each object the batch followed. Of the planted objects whose brightness beats,
`flicker` found the beat at its planted frequency on 56 % of those the batch followed. It found 74 % of the deep beats
and 37 % of the shallow ones. On objects of constant brightness it called a beat on 3 of 473. Where nothing was
planted it called 4 beats, and all 4 are in the videos themselves: the second encoding makes none. With a graphics
card, `flicker` measures a beating object about three times faster, and every beat it reports is the same.

**Fixed: most objects of a long planted stretch had no "contrast after the second encoding".** `mcdonald plant` reads back
the frames each object is on. It uses them to say how much of the object's contrast the second encoding left, and to
draw the table's picture of the objects. It asked for all those frames at once, and past about 100 the video tool
refused without a word. A stretch of 1000 frames with fifty objects asks for about 300. So 2,892 of the run's 3,856
objects had no such contrast, and the pictures showed none of their frames. The frames are now read 64 at a time.

**`mcdonald batch --slurm` asks for the time a video needs when it measures only some steps** (2026-11-17). The batch
asked the scheduler for the same time an object whatever it measured: the time of every step. A run that only follows
each object (`--only track,report`) takes about a twentieth of that, and its jobs asked for 12 hours where they ran in
3 to 11 minutes. Each step's share of an object's time is now taken from the catalog run of 2026-11-13: the two long
steps, `layers` and `integrity`, are four fifths of it. The memory asked for is as before.

**Find sooner, with the same list to the bit** (2026-11-15; IDEAS.md G11 and G12). Two changes, and nothing Find
gives is changed by either: every row, field and sentence of its list is as it was, and so are
`tools/find_rank.py --link --keep`'s table and kept files.

- *Joining the spots into chains.* Find joins the spots it finds into chains: spots that line up at a steady speed over
  three frames or more. One process does the joining, after each block of 90 frames, while the other processes search
  the next block. It began a chain at every pair of spots that could be one thing, and followed each pair to its end
  before it began the next. On many CPUs the searching processes then waited for it: on PR051's first 3,000 frames at
  32 CPUs, the joining took 71 s of the 87 s. Now every pair is followed at once, one frame at a time, with the same
  arithmetic in the same order. The joining takes 2 s. The chains are the same, in the same order, on all 68 of
  PR051's blocks and on 3,000 drawn inputs, and a new test holds them to the old way.
- *Looking round each spot.* For each spot, Find asks how much of the way round it the background can be seen. It
  smoothed a whole window about the spot and made a mask of the window for each of 16 sectors. Now it smooths only the
  middle, where it looks for the spot's core, and takes the sectors from one sort, made once for each shape of window.
  On PR113, a 1080p clip with many spots, this was 226 ms of the 752 ms a frame took. A frame's search is now about a
  tenth sooner. Every spot of 280 frames on seven clips is the same, and a new test holds the smoothing to the old way
  pixel for pixel.

On PR051's first 3,000 frames, `find` now takes 57 s at 32 CPUs and 338 s at 4, where the code before took 86 s
and 412 s (the two run one after the other on the same machine).

## 0.5.7 (2026-11-15)

**`mcdonald batch`'s table takes the scheduler's pauses out of its times, and counts only the videos of another
make apart** (2026-11-14; method section 54 gains what the first run over the catalog gave). A Slurm job that is
suspended keeps its clock running, so a video measured across a pause counted the pause as its own time: a queue paused
for 75 minutes put 4,450 s into one object's `layers`. A person may now write `DIR/batch_pauses.tsv` (from, to, what);
each row of the table then says whether its last try ran across a pause (`paused`: yes, perhaps, no), how long
(`paused_s`) and how long it really ran (`running_s`), and the tally adds the running seconds. A table read by a later
version than made it was called "another make" whole (144 of 144); now its own make is the one most of its done videos
have, and only the others are counted apart. README-technical's timing table gives the catalog's record at 4 CPUs.

**`mcdonald noise`: what the sensors' own backgrounds do, over a whole pass** (ROADMAP 0.6 objective 6; IDEAS.md S3, E24,
D7; 2026-11-15; method section 63). The flicker stage holds a beat against four small circles of background beside the
object, the background apertures. Four of them cannot say how strong a line noise alone makes. The new command reads
every background aperture that a `mcdonald batch` run left behind. It reads each one exactly as the stage read it, and
gives three readings. **They are readings only. No call, no floor and no sentence of a report changes.**

- *How strong a beat is.* `mcdonald noise --model DIR --hz F --share A --contrast C --frames N --aperture R` places a
  beat among the background lines at its frequency. The answer is a centile: the share of those lines that are weaker.
  They come from apertures like the object's, with the same frame rate, contrast, aperture size and track length.
  Each video counts once. PR41's bird of the bird paper is stronger than 97 % of them (92 % to 100 %).
- *A p-value past the strongest background.* A fitted curve, a generalised Pareto, extends the background lines' tail
  past the strongest of them. The real tail is heavier than that of Gaussian noise. The held-out third's 2,286
  background apertures were kept out of the model to test it, and 1.3 % of them pass at p 0.01. The p is measured down
  to about 1 in 2,000. It holds within a factor of ten a little past that, and further out only its order is known. A
  cautious p, from the heaviest tail the data allow, is given beside it.
- *The false discovery rate over the pass* (`--fdr`): the share of the beats found that would be noise. The pass has
  38 "Beats like a bird" rows outside the held-out third. At a rate of 5 %, 25 of them survive by Benjamini and
  Hochberg's method and 20 by Benjamini and Yekutieli's, which allows for tests that depend on each other. Ten survive
  neither even at 10 %: their calls rest on 2-s windows, which one line over the whole track does not show. The
  held-out third's one bird row, PR152's object 9, does not survive. The stage's own continuum p cannot do this alone:
  its 2,000 drawn curves cannot give a p small enough for 602 rows.
- *The model of record* is in the reference-data folder's new `noise/` folder: 2,028 background apertures in 65
  videos. It was made from the catalog run of 2026-11-13 and 14, whose flicker readings are those of the code then.
  `tests/test_noise.py` holds the readings to the stage's own, and PR41's bird to the model of record.

**`mcdonald rank`: a batch's objects held against known classes, the record's defects first** (ROADMAP 0.6
objective 5; IDEAS T12, P9, Av14, D9; 2026-11-15; method section 64). A new command and module, `rank.py`, that reads a
finished batch and writes a list for a person. No report changes, no call changes, and nothing is named anomalous.

- *Rows to objects, and defects first.* A row followed onto another row's track is counted through it; a group stays
  one object. Then the defects, each by a test the package has with its line stated: not followed, a stage that
  failed, integrity's FLAGs (the overlay's layer order apart), a track on the display's overlay or a redaction block
  for a quarter of its frames or more (`--masks`: the package's static masks of each case's own clip), a group read as
  one blend, a spot fixed on the sensor (`forensics.on_the_sensor`'s test on the object's own track), the report's "does
  not move against the background", a track with no compact spot under it on most of its frames, a beat refused for
  held pictures. A defect is listed with its reason and never ranked.
- *The axes.* Every object on fixed axes, missing as missing. Scored: the strongest line's amplitude and (where it stands
  above the slow wander) its frequency, the brightness's spread, its frame-to-frame spread over the background's, the
  size's change (not across a zoom), the rate against the background in widths a second and its spread. Shown only:
  rates in pixels and the path on the screen (the sensor's scale and the camera's motion are in them).
- *The p-value.* Against each class, a full-conformal p-value within the object's contrast stratum: the share of the
  class's objects at least as far from its middle, the score the largest robust distance over the axes both have, with
  the axis that drove it. NO POWER, with its reason, where the class has under 19 objects there, the object lies outside
  the class's width, contrast or frame rate, or it is a group.
- *The controls.* Known objects through `mcdonald batch` with the very code that made the catalog, matched to their
  labels (`tools/rank_controls.py`): the labelled infrared set's 365 clips (309 of its 432 labelled objects found and
  followed), the Galileo flyers, AARO's resolved segments.
- *Measured on the catalog run* (code abdc399; the labels are that code's). 786 rows are 696 objects; 129 are defects
  of the record (88 not followed, 16 lost, 8 on the overlay by integrity, 7 on the sensor, 6 added, 4 on the static
  masks). 305 objects have a class to compare with; 172 single objects have none, mostly because they are wider or
  fainter than every labelled object of a class. At 0.05, 18 of 305 are unlike every class that could tell (5.9 %;
  3.3-8.7 % over videos), as many as chance gives; none survives Benjamini-Hochberg or Benjamini-Yekutieli. The held-out
  third, counted apart: 2 of 87. Held out with its own video, each labelled class's p-values against itself hold the
  level (4.9-6.5 % at 0.05). A look at the top twenty found seven records no test had caught -- the overlay's north
  pointer, its corner bracket, redaction blocks -- and with them set aside (`--looked`), 12 of 298. The rest of the top
  are steady lights, objects over sea and cloud, a ground feature, the bird paper's PR44 bird and unsplit pairs: known
  kinds outside the labelled set's narrow range, or the record's. Of the known objects of other kinds (AARO's resolved
  balloons and aircraft, the Galileo flyers) with a class to compare, none comes out unlike every class (10 of 22).

New suite `tests/test_rank.py` (in `tools/suites.sbatch` and the workflows' lists). `cli.py` gains the `rank` line; README-technical and
docs/agents.md a section each. The controls' table the command reads by default is `controls/rank_controls.tsv` in the
data folder (placed 2026-11-15: 342 known objects, 309 of them the labelled infrared set's; its README paragraph and
checksum with it).

**The window's Find on a long video: its list at most every few seconds, and Stop gives the list of all it looked at**
(2026-11-15). While it looked, the window's Find made its whole list again after every 90 frames. It joined,
described, folded and scored every chain found so far. One process did this, the same one that takes each frame's
results from the others. So on a long video the lists took most of the time, and the bar stood still while each was
made. On PR051's first 3,000 frames the window took 844 s at 4 CPUs and 547 s at 32. `find`, which makes its list
once, took 466 s and 102 s. Now the window makes its list at most every 3 seconds. It also waits four times as long
as the last list took, so the lists take at most a fifth of the time. The last list, made after the last frame, is
the same as before to the bit: every row, field and sentence. On PR051 the window now takes 433 s at 4 CPUs and
108 s at 32. While a list is made the step says so, in the window and in a terminal: "Making the list of what was
found so far". Stop used to keep the list of the last 90-frame block. It now waits for one more list, of every frame
looked at. Taking a row or closing the panel still ends the search at once.

Making a list is also about three times quicker, with the same rows to the bit. The step that folds the pieces of one
object into one row now compares each piece only with rows within 60 frames of it. Three of its smaller steps no
longer repeat work. On PR051's list at frame 540, that step took 1.7 s instead of 6.2 s; at frame 3,000 it took
6.2 s instead of 17.9 s. `find`, `mcdonald batch` and `look --propose` gain the same: PR051's last list took 13 s instead
of 19 s at 4 CPUs. `tools/find_rank.py --link --keep` held it: the same tables line for line on its 11 cases, and
the same keep folders byte for byte.

**A pool starts on macOS under a deep temporary folder** (2026-11-15). On macOS the package's pools start their
workers from a fork server, which listens on a socket file inside the temporary folder (TMPDIR). macOS allows such a
path 103 characters, and Python before 3.14 does not move it when TMPDIR is deeper than that: no pool could start, and
every step that uses one failed (in a batch, "Find failed on every window (AF_UNIX path too long)"). 0.5.6's own test
run on a Mac met it, through a test's temporary folder. Now `progress.server_can_listen` checks the path first, and
where the fork server could not listen the package spawns its workers instead: slower to start, the same work. Linux,
Windows and Python 3.14 are unchanged. Measured with Python 3.12 and a deep TMPDIR: 0.5.6 cannot start a pool, and
this version can.

## 0.5.6 (2026-11-15)

**The package's own cut of the labelled set's table follows the record made again** (2026-11-14). `controls_beat.csv`,
which the report's evidence weights and screening words read, is made from the data folder's table and had not been made
again when that table was. Four rows change (IR_BIRD_035, IR_DRONE_059, IR_DRONE_098, IR_BIRD_032). In the reports: the
weight of a track too noisy to show a bird's beat moves from about 4.5 to 4.7 times as common on birds (five reference
objects; 4.4 to 4.5 on one); the weight of a named bird that the reference reports quote is unchanged (about 33 times).
At the stage's rule and an 8 % floor a named bird's ratio goes from 35.6 to 71.2, because one non-bird fewer is named
(IR_DRONE_059, whose 10-Hz beat was its source's held pictures). Method section 47 has the table again.

**`tether` answers "does something hang under it?"** (IDEAS.md H5, ROADMAP 0.5.x; 2026-11-13; method section 55).
The stage found what moves with an object and asked whether it swings. Most of what moves with an object does not
swing in the seconds a clip gives, and the stage then had no more to say: of AARO's known balloon PR-004, of PR105's
points in a line, of PR28's stem. It now ends in one of four answers on every object (`hangs` in its record and in
`--json`): **hangs**, **beside it**, **nothing tied** or **cannot say**.

- *What is read.* The line from the object to what moves with it: its angle from the picture's vertical on every
  frame that shows it, whichever end is up (the track can sit on either end of a pair). Where the two are the same
  point-spread pattern, the companion's place is read by sliding the object's own picture over it, to a fraction of
  a pixel. The scene's own turn and change of scale are read beside the line, from the part of the scene's shifts
  across its motion: a scene with depth sliding past is otherwise read as a turn (PR105's level clouds summed to 34
  degrees that way). And the object's own picture, inside the ring the stage searched before, is read on rings for a
  line that starts at the object, so the checklist no longer says "closer in was not searched".
- *The rule.* It hangs where the line lies within 18 degrees of the picture's vertical at the median of its frames.
  A line with no tie to the vertical lies that near one time in five; that is the smallest round rate that keeps
  PR-004, whose line lies 12 to 15 degrees off on all eight of its tracks. It is a statement about the picture:
  nothing here knows which way is down in the world. The report says "straight down the picture", how often a line at
  a random angle lies as near, and that a separate object keeping its place under this one would lie the same way.
- *Held to a null.* The stage itself on 82 recorded tracks and on two null tracks of each: hangs on 0 of 160 tracks
  that nothing keeps step with, on 2 of 68 objects with nothing known under them and on 9 of 9 known answers
  (WA9ONY-5's load; PR-004's eight tracks). The two are PR097's objects 7 and 8, where a neighbour of a tight group
  flies 14 pixels straight under the tracked one: the geometry cannot tell that from a load. PR105's lower point,
  PR28's stem and PR071's string hang. Run once afterwards on 434 tracks it had not seen (the labelled infrared set's
  airplanes, birds, drones and helicopters, and two more), it said "hangs" on 2: both, looked at, are the ground band
  under the object keeping its pace.
- *What a report says now.* The paragraph gains sentences where something hangs or is beside the object, and the
  checklist's row "Does anything move along with it?" says "hangs on a line under it", "beside it and not under it",
  or, for nothing tied, "nothing between 18 and 540 pixels from it keeps step with it, and no line points down the
  picture from the object". Nothing of it is in the headline. Every reference report but PR113's changes its "with" row
  in its words (30 of 31 objects), and 11 paragraphs gain sentences (PR097's objects 7 and 8 "hang": a neighbour
  flying 14 pixels under each; nine others are beside it); no headline, no label and no other sentence or number moves. The reference case files are not remade.
- `tools/tether_null.py stage` and `hang` rebuild the counts; `mcdonald tether`'s figure draws the line and the
  picture's vertical; `tests/test_tether.py` has 78 checks (45 before), and `tests/test_golden.py` holds each known
  answer.

**`horizon` says which way refraction breaks each bound, and refuses a duct** (IDEAS.md W8; 2026-11-13). The stage
takes the air's bending of light, the refraction coefficient, as 0 to 0.25. The real air near the sea does not keep
to that, and each bound breaks one way only:

- *A range "at most" is too short where the air bends light more* (warm air over a cold sea). From 7,000 ft, for an
  object 2 degrees below the horizon, the sea lies 7 % farther at a coefficient of 0.5 and 17 % farther at 0.75.
- *A height "at least" is too high over a sea warmer than the air*, where light bends away from the sea. For an
  object 0.5 degrees above the horizon, the lowest height is 9 % less at -0.25 and 15 % less at -0.5.

Every run that gives a bound now says so. There is a note in the case and a line under the bound in what the
command prints. The fields carry it as `bounds.breaks_if_kappa_above` or `breaks_if_kappa_below`. Someone who knows
the air can give another band with `mcdonald horizon --kappa=LOW,HIGH`, and the words follow it.

A coefficient of 1 or more is a duct: light is bent as much as the Earth curves, and there is no horizon. The
geometry used to divide by zero at 1 and hand back a negative range above it. The stage's own band never reached
that. Now the stage says it cannot decide, with the reason. The command refuses a `--kappa` typed so (exit 2)
before it looks for the video.

The stage's own band is unchanged, so no bound it gave before moves (test_horizon holds the two published ones).
`run` and the window's form take no band yet. No reference case file and no golden uses `horizon`. Method §27.

**`integrity`'s shake test keeps every number it prints** (found by the work on `share rerun`, IDEAS.md G6;
2026-11-13). The test compares the object's acceleration on screen with the background's, on each axis. Its
sentence gave four numbers an axis and the count of frames, and its fields kept two numbers of the stronger axis
alone. A rerun on another computer could then differ in a printed digit with no number to judge it by. PR135's
objects 1, 2 and 4 did: "-646.24" on one computer and "-646.25" on the other. Now both axes' numbers are fields
(`r_x`, `sigma_x`, `slope_x`, `slope_inverse_x`, the same for y, and `frames`), for the object and for the made-up
disc the stage tests beside it. The three old fields keep their names and meaning. No verdict and no sentence
changes; a case measured again gains fields.

**A row of bright points is no longer read as lines drawn on the picture** (open since session 18;
2026-11-13). `integrity` asks whether the object lies under the symbology it crosses: the text and lines the display
draws over the picture. On PR-016, a row of birds in a video that AARO (the U.S. All-domain Anomaly Resolution
Office) resolved, it flagged one bird as possibly added. Each bird is ringed dark by the sensor's edge enhancement,
and the rings join along the row into a net of dark strokes. The test took the net for a drawn line that the bird
was painted over. Where the row slid along itself, it took the trail of the dark gaps for text that the bird was
painted over. Three rules now hold what is drawn apart from what is not:

- *A drawn line is thin.* A group of strokes counts as a line only where it is no wider across than half a stroke's
  width (2.5 pixels at 1080 rows). PR-016's nets are 6 to 8 pixels across.
- *Text held for a stretch stays.* A place counts as text only where it is at the text's level on three quarters or
  more of the frames the object is clear of it.
- *A scene that holds still decides no text.* Where most of the picture never changes, a dark stroke of the scene
  and a line of text look alike. There the text reading now says it cannot decide.

On PR-016 the check no longer flags the bird, and neither does it flag PR47's bird in a row of three. The drawn
tests still find a tracking gate and a number on the display, over and under an object, as before. On the labelled
infrared set it flags none of 431 tracks, before or after. The cost: in a video whose scene holds still, a paste
under drawn text is no longer caught by the text reading. No reference case file changes: none of their objects
crossed symbology drawn frame by frame. Method §25; a golden on PR-016's own track.

**Held pictures in a broken cadence lower the beat band's top; a drone is no longer named a bird** (IDEAS.md Dx6;
2026-11-13). A video made from a slower source repeats frames in a cadence, and a beat is then heard only up to the
source's own limit. The test for a cadence read the whole track at once, so one burst of extra repeats inside a
cadence hid it. IR_DRONE_059 of the labelled infrared set is a 20-a-second source in a 30-a-second file, with one
such burst of 18 frames. Its repeats' own rhythm, 10.0 times a second, was named a bird's beat at 15 % of its
brightness. A track of 180 frames or more is now also read in blocks of 60 frames. Where more than half the blocks
hold a cadence, the track does, and the band's top follows the source (8 Hz here).

- Against main 4847926 judged again (the revised "comes back" rule in it), 3 of the labelled set's 432 tracks
  move, under both beat rules.
  IR_DRONE_059 loses its bird's name and its beat. IR_DRONE_098 loses a weaker call of the same kind (9.99 Hz at
  4.8 %, which was under the floor and so never named). IR_BIRD_032, a bird named at 2.04 Hz, keeps its call and
  its name. No bird of the record loses a call or a name. Non-birds named: 3 to 2 of 307.
- On words with no slower clock (random repeats, repeats in runs, the pattern a video's compression makes), the block reading calls a
  cadence in at most 0.15 % of tracks at 180 frames, and in none found from 450 frames.
- No reference case file changes its call. PR44's object, the nearest, holds a cadence in two of its five blocks,
  which is not most.

**What `flicker` says of frames that are nearly the same** (IDEAS.md N7; 2026-11-13). The stage compares whole
frames to find repeated pictures. Compression that copies a still sky makes most of a frame the same as the one
before, while the object's own picture is new. On the Galileo cameras' videos the stage then said "the video holds
pictures ... 64% of frames repeat the one before ... they are missing samples", which is not true of the object:
on those frames a bird still moved 1.8 pixels, as on the rest. Outside a cadence the line now says: "64% of frames
are nearly the same as the one before, more evenly than at random, not in a cadence. A held picture does that. So
does compression that copies a still scene from frame to frame, while the object's own picture is new. Either way
the video's clock is its frame rate, and a beat is heard up to 24.0 Hz". No number changes.

**The zoom's regression reading on real videos, with one fault mended** (IDEAS.md E15; 2026-11-13). `mcdonald zoom
--rd` reads a zoom step from the pairs of frames either side of it, with an interval. It tries the same reading at
ten places where nothing happened. It had never finished on a real video. On five videos with known steps it now has:

- Each of the four steps of two (PR057a, PR27, and PR105's step in and back out) is read to about 0.4 %, and each
  interval holds the known ratio. PR144's step reads x5.86 (5.77 to 5.90) beside x5.884 by hand.
- At 46 places where nothing happened, none was called a step: under 6.3 % at the 95 % level.
- The interval alone is not a test of "nothing happened". At 7 of those 46 places it did not hold x1, six of them
  on PR105, where the picture's scale drifts by a few parts in a thousand a frame. The reading is right about the
  picture there. What keeps it from being called a step is the 8 % band a step must clear, so "no step" from this
  reading means "under 8 %".
- The fault: at nine bursts that the stage itself calls unknown, the regression said "a step". It had taken every
  pair's scale without asking whether that pair's own fit could be trusted. Now it takes only pairs whose own fit
  is a step or no step, and pairs that all give one value are no estimate. Eight of the nine now have too few pairs.
  Two known steps are no longer read this way (PR057a's step near six and Puerto Rico's step of three), as their
  trusted pairs disagree or are too few. The single pair across the burst, which the zoom's states are built from,
  is unchanged.

**The labelled set's record made again** (2026-11-13). The controls harness holds the flicker stage to a table of
all 432 tracks of the labelled infrared set and to rates read from it. Two changes to the judging moved it, and the
table was judged again from its saved curves, with no video. The revision of "a beat that comes back" moved one row:
IR_BIRD_035, which the stage had refused, now answers "no beat" (birds answered 110 to 111 of 125, and 108 to 109
under the paper's rule). The cadence read in blocks moved three rows, as above. No bird of the record lost a call or
a name. Non-birds named: 3 to 2 of 307. Method §44's rates follow the new table.

**Four readings beside the beat, which change no call** (2026-11-13; `mcdonald flicker`, `mcdonald run`; docs/method.md
section 59; ROADMAP 0.3 objectives 4 and 5). The bird conclusion, the gates and every beat are as they were. The controls
harness gives main's 118 checks line for line, and the labelled set's 432 tracks judged again give main's table row for
row. A new suite, `tests/test_beat.py`, measures three drawn videos with the readings and without them, and every field
the stage had is the same.

- *The beat in the position* (`position_beat`; `beatpos.py`). A bird's body rises and falls with each wing stroke, so
  its position carries the beat too. The stage reads the object's own position on every frame for a rhythm. It holds
  that rhythm against 1,000 tracks drawn from the track's own wander and jitter, and reads it at the frequency of the
  brightness beat, at twice it and at half. A camera's gain can change a brightness, but it cannot move a position. The
  reading says how the camera's own motion stood. It is taken out against the registered scene, or against the other
  members of a group. Where it is not taken out, the reading says so, and does not say whose motion the rhythm is. The
  five Galileo flyers and PR135's six birds carry their beats in their positions, by 0.11 to 0.72 pixels. Of AARO's 40
  recorded objects that can be read, one shows a rhythm. On real backgrounds a rhythm is found by chance about 6 times
  in 100 with no frequency given, and about 4 in 100 at a frequency given beforehand. Three traps are built in. A video's own coding rate moves a position too
  (Galileo flyer 1: 12 times a second, stronger than its wingbeat), so a rhythm at that rate is said apart. And a
  brightness that beats over an uneven background shifts a measured position with no motion at all, so a rhythm is held
  to what the object's own background can make (flyer 3's rhythm is no more than that). And a video that holds its
  pictures at a steady rate, as one made from a slower source does, leaves a rhythm of its own in the positions that
  are left. There the reading is not made, and says why.
- *A line in a look-alike band* (`band_lines`; `beatlines.py`). The beat test reads only the strongest rhythm in the
  brightness. On an object the camera holds, that is often a slow change, and a faster rhythm is never judged. Each
  band of the look-alike table is now searched for its own line. The line is held against 2,000 curves of grain searched
  the same way, and against the background beside the object. Where a band holds a line that is not the stage's own
  beat, the notes and the report say so. That includes the stage's own strongest rhythm where its tests did not hold it
  to be a beat (PR089's object 3: 10.5 times a second, 5 % of its brightness). On drawn curves with no line, it finds one
  0 to 1 times in 100. On 286 labelled objects that are not birds it says a line on 5, each a real rhythm in the
  brightness.
- *The shape of a beat that a camera's electronics or a power supply could make* (`morphology`; `beatshape.py`; the
  10-Hz morphology tests). Three readings, none of which decides. The first is the beat's depth along the track, against
  planted beats of one steady depth. The second is its steadiness, as read before. The third is the object's width
  outside a fixed core of 3 pixels, with a planted change of width as the reading's own test of power. A changing depth
  rules out a lamp or a gain. It does not rule out held pictures: the rhythm of a video that repeats frames changes depth
  along a track as a wing's does (IR_DRONE_059: 2.6 to 14.4 %).
- *How common a look-alike's mark is* (`lookalike_share`). At 29.97 and 30 frames a second, 70 % of the frequencies a
  beat is looked for at carry a look-alike's mark. At 59.94 and 60, all of them do. The finding now says so where it
  says a mark, in a clause: *at this frame rate such marks cover 71% of the frequencies a beat is looked for at, so a
  mark is weak evidence*. This clause is the one change to a sentence a released report already had. Every reference
  report whose beat is marked with a look-alike gains it in its brightness-beat line.
- `flicker --scene-shift` now registers the scene even where no beat of the object's own asks for it, so that the
  position can be read against it.

**`mcdonald batch`: many videos with nobody looking** (ROADMAP 0.6, objective 1; 2026-11-13). The beat sweep of October
was a folder of scripts, and it measured each object by `flicker` alone. It is now one command, with the whole of
`mcdonald run` behind each object: `mcdonald batch --catalog --out DIR --slurm`, or `--list FILE`, or videos named on
the line (`PR149:1-158` for a part of one). `docs/method.md` section 54 says what its rules are.

- *What it does to a video.* It searches every frame with Find, 400 frames at a time. A spot seen on 40 frames or
  more becomes an object, if it has background all round it and is not part of a scrolling tape. The same spot in two
  stretches is one object. The first twelve by Find's own score are followed and measured (`--most`). The rest are
  listed. These are the sweep's rules, moved into the package, and `tools/sweep/` now calls them.
- *What it leaves.* Each video gets a folder with its objects (`object-N`, as `run --each` makes them), their list,
  Find's proposals and one file to send (`<tag>_batch.mcdonald`). `share rerun` measures that file again to its
  numbers. Over all the videos there is one table, `batch.tsv`, `batch.json` and `batch.md`, with a row for each
  object. A video with no object is a row too, and says why: nothing lasted, the picture never changes, or it failed.
- *What a row is.* A row is a spot that lasted, not an object anyone has identified. One object that Find lost and
  found again has several rows. A group that Find lists as one spot is one row. A spot in view for under 40 frames is
  counted in its video's rows and never measured: PR113's four-frame transit is such a count.
- *Nobody chose, and it says so.* The marks are recorded as an agent's, with the rule as the reason. Every report
  says an agent decided which spot is the object, and that its numbers are provisional.
- *It can be stopped and started again.* A video that is done is not done twice. One stopped half way goes on from
  the stretches and objects it had finished. The version and the options that decide results are kept with each
  video. A video made otherwise is left as it is, and `--status`, every row and the head of `batch.md` say so.
- *Where it runs.* One video after another; or `--pool N`, side by side with the CPUs shared out; or `--slurm`, as
  job arrays by size class. The job script names no partition and no account: `--sbatch` passes the site's own
  arguments through, and `--slurm-print` submits nothing.
- *How deep it goes.* Every step by default. `--quick` leaves out the two long steps. `--only track,report` stops
  after the link, and `--most 0` after Find. `--keep N` keeps more of Find's rows than the 30 a person is shown.
- *A video that is not searched.* Where no part of the picture ever changes by as much as Find needs to see a spot,
  the video is a row that says so. It is a strict check: no PURSUE video falls under it.
- *The audit* (IDEAS.md E8). For each object, 59 frames of its track are drawn at random, more often near the track's
  ends, and shown ringed on one sheet (`<tag>_audit.png`). `mcdonald batch --audit FOLDER --wrong none --by NAME`
  records a look. With none wrong, under 5 % of the track's weight is on wrong frames (95 % confidence). A second
  picture, `<tag>_refused.png`, samples what the rules refused.

No report of an existing case changes: the batch adds a command, and it calls the stages as `run --each` does. Two
small changes ride with it. `share make` can leave named pictures out of a file too large to send, and lists them
(`left_out`). The rule for which rows the one press takes is one function (`propose.one_press_rows`), for the window
and for the command line.

**`mcdonald batch` on the graphics card, several videos at once** (2026-11-14; docs/method.md section 52).
`mcdonald batch --slurm --card N` submits one job that is given the graphics card, in place of the job arrays, and
it runs the videos N side by side, each with `--cpus-per-video` CPUs. The tasks of an array given the one card would
each hold it, so they ran one after another. Each video's process opens the card for itself and plans what it sends
there within its part of the card's memory, told how many share it (`MCDONALD_CARD_SHARED`; `gpu.part`): before,
each planned on half of whatever was free when it asked, so the first to ask took the most, and eight 1080p videos
together filled 15.5 GB of the card's 15.9. A part decides how much is sent at once, never a number. Each video's
log and `batch_state.json` say what computed it (`card`, and `card_why` where it was the CPU). Eight parts of 1080p
PURSUE videos in one job of 32 CPUs, every step: 447 s eight at a time on the card, 476 s four at a time, 1,297 s one
after another, and 961 s eight at a time on the CPUs alone. Every case is the same to the bit as the same video
measured alone on the card; with the parts the card held at most 8.8 GB where it held 13.8 without them.

**A half-installed add-on is no longer taken for an installed one** (2026-11-14). Preferences said the card was ready
wherever a folder named `cupy` could be found, also one that pip had begun and not finished (a window closed, a lost
line, a full disk). Now the add-on counts as installed when its compiled core is there for this Python and pip's
record of it, the last file it writes, is in place (`gpu.whole`).

**The report no longer says the picture held still behind an object where the pixels show it moving** (2026-11-13;
IDEAS.md GL4, found on PR058). Two things, one in the measurement and one in the words:

- *A pair of frames whose templates did not agree was called held still.* On PR058 a sea streaked along its own
  motion crosses the picture at 20 pixels a frame behind an object the sensor follows. Half of `layers`' frame pairs
  were "held still even over a second", and the report said "The object moved about 588 pixels a second in the
  picture, as the camera held it. The picture behind it held still on screen". In those pairs nearly every template
  was matched well along the sea's own shift, but they did not agree to the 6 pixels a consensus asks, and the second
  look, over a second, searched 245 pixels for a sea that had gone 600. A pair is now held where its templates match at
  no shift. One whose templates are matched well away from zero, most of them on one side, moved and was not read:
  it has no shift, and it is not counted as held (`held_still.not_read_share`). PR058 now reads "The object moved
  about 620 pixels a second against the background" (held still in 5 % of pairs, not read in 45 %). On five still
  cameras no pair of 5,213 comes near the rule; on the fourteen reference case files it takes 11 pairs of 11,948 (ten
  on PR088's object 2, one on PR113, whose checklist says "held still in 46 %" for 48 %).
- *Where whole blocks of frames read the background moving, the words follow them.* `layers` cannot follow a scene
  under a pattern fixed on the sensor, and says so (its NO POWER); `scene` reads such a scene by whole blocks of 60
  frames. The report took the NO POWER for "The picture behind it held still on screen" on clips whose blocks read the
  background crossing the picture at hundreds of pixels a second. Now, where more blocks are read than a clip with no
  moving scene gives one time in a hundred, it says so: "The background behind it moved across the picture at about
  805 pixels a second. A pattern fixed on the camera's sensor hid that motion from the match between frames, so the
  object's motion against the background is not measured." (PR41). The checklist's camera row answers Yes there, and
  the row of the object's motion Can't tell. **No rate changes**: the object's rate is still its motion as the camera
  held it. This changes the words of 17 of the 31 reference reports: PR077's two objects, PR079, PR085, PR088's two,
  PR099's three, PR135's six, PR41 and PR44 (on PR077 object 1, PR099 object 2 and PR44 "for at least part of the
  track"). Where no block is read the words stand, with one sentence more under them, on the 8 others (PR097's six,
  PR141's two): a background that crosses the picture faster than the search can follow looks the same as one that
  held still. The exercise pages for PR44 and PR135 quote the new first lines.

**A north pointer is read in the colour it is drawn in** (2026-11-13; IDEAS.md GL5, found on PR058). `symbology
--method hue` read no frame of PR058's magenta "N": it asked for a warm glyph, red over blue, as PR144's orange one
is, and a magenta glyph has as much blue as red. It now reads the pointer's colour off the frames where no warm glyph
shows. And the boresight was the mean of the four coloured glyphs nearest the middle of the picture; where a reticle
shows three of its four ticks, the fourth was the pointer itself. A reticle's two or three ticks are now recognised as
such. PR058: boresight (640.5, 359.5) for (650.6, 306.8); the pointer read on 613 of 615 frames at a radius of
195.2 ± 0.6 pixels, turning 0.200 degrees a second. Every frame read before on the pointer clips is read at the same
place (PR43, PR48, PR149, PR27 to the byte; PR144, PR057a, PR060, PR061 one or two frames more each). The reference
case PR41 gains 125 of the 132 frames it had lost the same way (its pointer is read on 259 of 266, and its turn reads
-0.409 degrees a second for -0.413). Hue now also reads the cyan and magenta pointers of PR43, PR48, PR27, PR060 and
PR061. Found and not changed: PR141's reports carry a "pointer" that is no pointer (coloured features at four fixed
places and a circle through them); a guard is on the ideas bank.

**`mcdonald plant`: what could the search have found?** (ROADMAP 0.6, objective 4, begun 2026-11-13; method §62).
A search that lists what it found does not say what it would have missed. The new command writes synthetic objects
into a stretch of a video's own frames. It encodes the stretch again as the video is encoded, and keeps a truth table
of where each object is in every frame. Find, the link, `flicker` and `run` then run on the planted video as on any
other, and what they find is held against the table.

- **What can be planted.** A point or a body, of a given contrast, width and speed, bright or dark. A flock or a
  formation of three to six points. A light that is constant, beats steadily, beats at a wandering rate as a wing
  does, flickers at random as a star does, or flashes. A path that is straight, held still, wanders, copies a
  recorded track moved elsewhere in the frame, or moves with the scene. `--draw K` draws K of them over grids, a few
  in the frame at once and 60 pixels apart. One seed gives one file, byte for byte, on one build of the encoder.
- **A planted video is a test video, never footage.** Its name has `planted` in it, its file tags say so, and its
  truth table lies beside it. Every command's `--json` on such a video has `clip.planted`. A report made from it says
  "This is a test video, not footage" above its conclusion. The command refuses to write one beside the video it
  came from, in the storage folder's videos or in the reference-data folder. No other video gains a field, and no
  existing report changes: the fourteen reference case files measured again differ in nothing (31 objects).
- **The control.** Beside every planted video the command writes the same stretch encoded the same way with nothing
  planted. All 144 release videos were written by another encoder, whose settings no file records. So the planted
  video is a second encoding, matched to what the file gives: the profile, the frame rate, the B frames, the I frames
  in their places and the bit rate of that stretch. The control shows what the second encoding alone changes. The
  truth table also gives each object's contrast as the encoder left it, read against the control.
- **The score.** `mcdonald plant --score TRUTH --proposals LOOK.json` says which planted objects are on Find's list,
  at which place, and which rows are on no planted path. Each share comes with a 95 % interval (Wilson's).
- **The first tables** (a pilot on five videos, 50 planted stretches, 2,748 planted points). A steady point that
  moves a pixel a frame or more is found nine times in ten from 60 grey levels of contrast up. It is found half the
  time at 15 to 30 grey levels, and one time in ten under 15. A point that crawls under a third of a pixel a frame is
  found less than half the time, even when it is bright. Members of a planted flock are found 37 % of the time, and
  members of a formation 25 %. Something planted to move with the scene is never listed. A planted path is "found"
  where nothing was planted 5 times in 2,748. `flicker` calls a beat on 1 of 369 steady points it followed.
- **Planted copies against real objects.** On 185 hand-labelled objects in Svanström's infrared videos, Find lists
  82 % of the objects and 74 % of their fairly planted copies. A copy that moves is found a little more often than
  its object. A copy that crawls is found less often. So a rate from planted points is not the rate for real objects,
  and each table says which it is.
- **Found on the way.** Find takes about two fifths of the computing of a planted stretch. The encoder takes about a
  third, and it must run on one thread to give the same file twice. So planting at scale does not need Find on a
  graphics card. Up to 24 planted objects in the frame at once leave a test object's recovery as it was. Find folds a
  second object that runs within 30 pixels of a better one into that one's row. A dark point that Find lists first
  when planted alone is not listed at all when a bright point crosses it (IDEAS.md PL1 to PL4).

`tests/test_plant.py` holds the command on a drawn video, in `tools/suites.sbatch` and both workflows' lists. It checks
that each object lies within a quarter of a pixel of its table after the encoder, and that one seed gives one file. It
also checks the control, the marks of a test video, the lights, the draw and the score, and runs Find end to end.
`tools/plant_chain.py` and `tools/plant_tables.py` ran the pilot; the run at scale will go through `mcdonald batch`.

**What a track says against known kinds of flying object, and which missing quantity to ask for first** (2026-11-13).
These are the last additions the plan for 0.4 listed for `kinematics` (IDEAS.md Av11, Av10 and D8; `docs/method.md` § 61).
Three readings are added to the kinematics step and the report. None changes a number an earlier report gave. Each is
new, says when it cannot decide and why, and is not counted among the tests that could not decide.

- *A table of known kinds, each number with its source* (`class_envelopes.csv`, `mcdonald.envelopes`). It holds sizes,
  speeds and the greatest load each kind is built or measured to bear. The kinds are birds in two sizes, airliners,
  light aircraft, fighter jets, helicopters, camera drones with several rotors, balloons, and the five groups of
  unmanned aircraft of the US Department of Defense. The numbers come from published flight speeds, type certificates,
  official fact sheets and the Code of Federal Regulations. The table does not say what an object is: small fast bodies
  of every kind share the top of its scale.
- *Speed in body lengths a second, as a lower limit.* The object's rate in the picture, over its length in the
  picture, is its speed in its own lengths. That needs no range (the distance to the object) and no field of view. The
  picture shows only the motion across the line of sight, so the true figure can only be higher. The report names the
  kinds whose range holds that number, and the kinds it does not exclude. It also names the kinds the number is above
  even with a strong tail wind. It gives no reading where the camera moved, and reads no kind of object from a blur.
  On 209 videos of aircraft of known type and speed (the Galileo Project's) it stayed under the truth in 99 % of them
  and wrongly excluded none.
- *A turn as a load factor.* A turning body carries more than its weight, and how much depends on its speed, which
  the video does not give. So how fast the object's heading turned gives each kind a speed limit, from its greatest
  load. At one radian a second, a body built for 2.5 times its weight flew no faster than 22 m/s. A new figure draws
  the curve (`<tag>_load.png`). There is no reading where the camera moved or may have turned. There is none from a
  path that swings about without making a loop (PR077's object 1).
- *Which missing quantity to ask for first.* Under the table of the four unknowns, the report now takes two
  questions: is the object's own speed under 30 m/s, and is it under the speed of sound? It says how much each missing
  quantity would settle each question, under two ways of weighing what is not known. One is ranked first only where
  both ways agree. This ranks what to ask for and says nothing about the object. `mcdonald kinematics --json`,
  `run --json` and `report --json` carry it as `value_of_information`.
- *Edge crossings (IDEAS.md A16) were measured and set aside.* An object's brightness as it leaves the frame gives the
  width of its blurred picture. A line drawn anywhere in the picture gives the same. And no recorded track leaves a
  frame slowly enough to time.

New fields of `mcdonald kinematics --json`: `body_lengths`, `load_curve`, `value_of_information`; `turn.ellipse` and
`turn.swings` gain `omega_err_rad_per_s`. A new suite, `tests/test_unknowns.py`. The fourteen reference case files,
measured again, gain those fields and nothing else changes (the gate: additions only on all 31 objects). Their
reports each gain two rows of the summary, both saying the reading cannot decide and why, and the section on which
missing quantity to ask for first.

**A group of points: one rigid body or several, and do its members keep their places** (ROADMAP 0.5.x; IDEAS M7,
B23, E21, S14; 2026-11-13).

`mcdonald groups` has two new readings. They sit beside its "rigid or shuffling" call, which stands as it was. Each
can answer "cannot say".

- *One rigid body, or several.* The points of one rigid body can only change their arrangement in the picture in the
  ways a turning body allows. The stage takes the best such body out of the members' positions and looks at what is
  left. It needs four members or more, followed together on 60 frames. A formation that holds its shape reads as one
  body too, and so does a group whose shape stretches as a whole.
- *Do the members keep their places.* Every distance between two members is read against the group's size, so a
  zoom, a roll or a shift of the picture changes nothing. A steady change counts as keeping a place. A distance that
  wanders off and does not come back does not.

Both say a group moved only where three things hold. The motion keeps going, by a test against the group's own
jitter (the scatter of a position from frame to frame) drawn again. It is larger than about 3 times that jitter. And
it is larger than a pixel. The last two thresholds are not chosen by eye. They are what the detector's own errors
reach 1 time in 100, measured on 277 dots planted in real frames of 12 videos and found again.

Measured on 100,480 drawn groups of 2 to 8 members and 60 to 300 frames. Groups that keep their places were called
"wander" 0 times in 32,640, and rigid groups "several" 0 times in 32,640. That held for white jitter, for jitter with
memory, for a camera that repeats its pictures and for the detector's own errors. Members that each drift 4 pixels on
a path of their own are called "wander" 53 to 100 % of the time, and "several" 65 to 98 %. The share grows with the
number of members and the length of the track. A drift of 1 pixel is not called, on purpose. One rigid body that
turns also changes the distances between its members in the picture. So a "wander" that the first reading did not
call "several" says that one turning body is not ruled out. With fewer than five members it always says so.

On the controls: PR135's six birds read "several" and "wander" (8 of their 15 distances wander, by up to 15 pixels).
Four videos of two birds from the labelled infrared set read "wander". A drone show filmed by the Galileo Project's
cameras reads "one rigid body" and "keep their places" on all 20 groups of six drones tried, to within half a pixel.
PR105's three points in a line, read from an earlier measurement, keep their places to within 3 pixels. The stage
cannot follow as separate points AARO's two lanterns, PR098's lines of points or PR47's three rings, so it says
nothing of them.

No reference report changes: the fourteen reference case files hold no group (PR135's six birds are measured one by
one there, with the groups step left out). A report of a group gains two lines under Measurements, and a reading that
cannot say is counted among the tests that could not decide. The report's own sentences about a group still read the
old call; which they should read is a decision for the maintainer. PR135's exercise page, where its flock goes
through this step in a whole run, holds its answers unchanged. Method note: `docs/method.md`, section 60.

**`drift` asks more of its own inputs before it decides: four report-changers from the second drift screen** (IDEAS.md
DR2-DR5; 2026-11-13). All four are in the route that works from the aircraft's own track (`--platform`, `--los`) or in
what the tests say when an input is missing. Of the three known answers, the Yemen video and the Santa Barbara hoist
do not change by one digit. The Puerto Rico lanterns keep every outcome and their verdict, and two of their quoted
errors widen, from the second point below:

| Puerto Rico lanterns | before | now |
|---|---|---|
| T1 | "it holds its height: -0.60 +- 0.04 m/s" | "it holds its height: -0.60 +- 0.05 m/s" |
| T2 | "... within their own spread (6.2 m/s), two errors of the fit (1.0) and a model's own error (3) ..." | "... two errors of the fit (1.3) ..." |
| T2's tolerance (`--json` output) | 10.18 m/s | 10.50 m/s |
| the aircraft's own wind (`--json` output) | 9.51 m/s from 70.6 deg +- 0.25 | 9.51 m/s from 70.6 deg +- 0.55 |

- *Errors from the lines of sight themselves* (DR3). The path's errors were those given beforehand (`--los-sigma`,
  0.3 and 0.1 deg by default) even where the lines of sight fitted far better. Now the errors given stand unless the
  fit is closer than they allow 99 times in 100. Then the scatter of the lines of sight about the path takes their
  place. On lines of sight drawn six times tighter than the errors given, two such errors hold the true velocity 95
  times in 100.
- *The display's own north* (DR2). Every line of sight rests on the display's reference for true north. A constant
  error in it turns them all alike, and their scatter cannot show it. The path's errors now carry such an error:
  how far one degree moves the velocity and the climb, times how well the reference is known. By default that is the
  error given for an azimuth, a compass direction (0.3 deg), and `--az-ref-err` gives another. This default is a judgement, not a measurement.
- *The heading box is tested, not trusted* (DR2). The aircraft's own wind comes from its positions and its heading
  through a turn. The stage took the heading box as the direction of flight. It now fits one constant angle between
  the two and uses it where the positions ask for it. On drawn turns with a true box it does so 3 times in 1,000. The
  wind's own error now counts in T2, and a turn too short to fix the wind gives none.
- *One wind far from the object's height* (DR4). A single wind was taken as the wind at the object's height, with no
  allowance, wherever it lay within a factor of 4 in height. Weather balloons show how much the wind changes with
  height (8,125 flights from 18 stations). Nine times in ten it changes by less than 10.3 m/s over a kilometre, and
  by less than 6.1 over 400 m. T2 now allows for that change. It cannot pass on a wind read more than about 280 m
  from the object's height. On those flights the old rule failed 19 of 100 objects that truly drifted, given one wind
  1.4 km away. The new one fails fewer than 1.
- *A fast piece fails without the depression* (DR5). Some pieces leave an object at two of its lengths a second or
  more. They show that it flies, whatever the depression of the line of sight. T4a said "cannot say" when no
  depression was given. It now fails.
- *The smallest beat a track could have shown* (DR5). For a result out of `mcdonald run` or a case file, T3 quoted three
  times the background's own beat. It now quotes the track's own floor, which is higher on 18 of the 28 reference
  objects, by up to 17 times. No outcome changes. The sentence does: one object's "only a beat over 2 %" becomes 8 %.

New fields in the `--json` output: `ground_path.errors_from`, `sigma_deg`, `az_reference_*`, `velocity_err_rays_m_s`; T2's
`winds_own_err_m_s`, `winds_level_gap_m`, `wind_change_m_s`; `aircraft_wind.heading_offset_*`, `fixed`. New data:
`winds_igra/` in the data folder, with `tools/shear_igra.py` and `tests/golden/shear_soundings.csv`. Method section 34
has each rule, its null and what it costs.

**A report measured on a graphics card says how far its numbers can differ from the CPU's** (2026-11-14). The line
under the heading said only that the card's arithmetic agrees with the CPU's to about one part in a million. Measured on
the fourteen reference cases, from the same code on the CPUs and on the card: 11 of 31 objects printed a different
number and none a different word or verdict. The numbers that differ are built from many yes-or-no decisions, such as
the share of frame pairs in which the scene held still, where a pair near its threshold falls one way on the card and
the other on the CPU. The line now says so, and the `--json` note with it. Method section 52 has the numbers.

**Find on a long video several times sooner, with the same list** (2026-11-14). In the 144-video catalog run Find
was half of all the time: 0.26 s a frame at 4 CPUs on most videos, but 0.75-0.89 s on the longest, and 14 hours on
NASA-UAP-D024. The search made its whole list again after every block of 90 frames -- joined, described, folded and
scored every chain found so far -- in one process while the others waited, so its cost grew faster than the video.
`propose.find` (what `mcdonald batch`, `look --propose` and the tools call) now makes the list once, after the last
block; the window's Find still shows the list as it grows. And the fold and the count of each row's company now hold
a row only against rows seen near it in time, which are the only ones that could ever count. PR051's first 3,000
frames at 4 CPUs: 3,138 s before, 518 s now (924 s for the window's Find, which still redraws its list). The list is
the same to the bit: every row, every field and every sentence.

**A run on a computer without a graphics card, about a tenth sooner again, with the same numbers** (2026-11-14).
Two more steps did part of their work twice. `integrity` reads the background's motion with zero shift left out
and, where that reads under a third of the frame pairs (a scene held nearly still on screen), with zero shift
allowed: the second reading was a pass of its own, every frame read, filtered and matched again; now both come from
the one search of each pair. And `layers`' first pass hands a computer's worker processes short chains of pairs
that share frames (a, a+5, a+10, a+15), so that each frame is read and filtered once, not twice. Each pair is read
exactly as before. Whole runs at 8 CPUs, alternating before and after: PR149 150 and 140 s to 128 and 125 s, PR135
object 2 134 and 129 s to 111 and 99 s. The fourteen reference case files measured again: no difference at one part
in a billion.

**`tether` finds the overlay's strokes on a graphics card**, where the stage has one: the same mask to the pixel
(an opening only picks minima and maxima), 2.6 ms a crop on the card against 55 ms on a CPU core. On the 48-core
workstation the gain is small (PR088 object 2 with the card: 289 and 281 s to 282 and 272 s, every number the same);
on a computer with fewer cores, where the frames' reading is the wait, it is more.

Measured and not built: `stabilize` on a graphics card (IDEAS.md G7, 2026-11-14). The pass the card can do as the
CPU does it, to a millionth of a pixel, runs about as fast on 32 worker processes. Most of a run is in one process
(the first pass over the frames and the median picture of the display), and the card would shorten that several
times over; but there a millionth of a pixel changes which points of the display's drawing are matched, and the held
video's frame then sits up to a pixel or two elsewhere, as still as before. Whether to change how those points are
chosen, so that a card's run and a CPU's agree, is the maintainer's choice.

For whoever runs the tests: `test_cli`'s checks of the update helper wait up to 30 s, not 10 (four of them are fixed
sleeps; a slow Windows runner ran past 10 s once, and passed on the rerun).

## 0.5.5 (2026-11-14)

**A long track measured sooner again, with the same numbers** (2026-11-13/14). More of what one process did alone
now runs beside the rest, each piece the same function on the same arguments: the scene's held-still pairs looked
up once, not once a pair (`layers`); the second pass's frames read ahead on a graphics card; a beat's steadiness,
the motion models and the paper rule's test of the whole track each beside the work they do not depend on; the two
coordinates of the speed band fitted side by side; `tether`'s stacks filled by bands of rows. And the background
apertures' windows that 0.5.4 began to judge (`flicker.background_windows`) go to a small pool of processes: on PR088
object 2 (3,559 frames) they had added 107 s to the flicker step, the apertures taking turns on threads. Held by the
fourteen reference case files measured again before and after (31 objects, no difference at one part in a billion)
and by every suite. A stage run inside someone else's pool of processes (the controls' rejudge) does its pooled
work in line there, where a pool of its own would not start (`progress.workers`).

**`layers` on a computer without a graphics card in about half the time, with the same numbers** (the maintainer's
choice of 2026-11-14). Each template of a frame pair used to read its own search region's box sums out of the
frame's summed-area tables, and the regions overlap about forty times over. Now every placement's normalisation and
mask count are read once a frame (`forensics.placed`), as the graphics card's path does, and each region takes its
part. Each value is the same four table entries subtracted in the same order, so every field is the same to the bit
(held in test_measurement against the way it was). PR26 object 2 (331 frames, 1080p, 4 CPUs): its track and
`layers` 596 and 673 s before, 382 and 324 s after; the first pass 408-454 s to 205-248. The fourteen reference case
files measured again: no difference at one part in a billion, so they stand as they are.

**The add-on for graphics cards says its own system's download.** PyPI's wheels for Windows are 1,303 and 1,727 MB,
not Linux's 1,350 and 1,820; the window's words and its bar now use this system's (`addon.download_mb`).

## 0.5.4 (2026-11-14)

**A beat is now held against the clip's own sound** (a change to reports; the maintainer's choice of 2026-11-13).
`flicker` lists the rhythms a supply, a codec or the sampling can put into a brightness curve, its look-alikes, and
marks a beat that sits at one. Since 0.3.0 that list was meant to hold the rhythms the clip's own sound carries too
(`mcdonald audio`: a propeller's blade-pass, an aircraft's 400-Hz power, folded through the frame rate). It never
did: the stage asked for the sound by a name its judging did not have, and the error was taken for a clip with no
sound. Now the video is handed to the judging (`flicker.judge(video=)`), and a beat at a heard rhythm is marked with
it. A mark, not a verdict: whether a beat stands is decided as before.

Where a report can change, measured: of the 145 videos of the reference-data folder, the sound of eight carries a
rhythm that lands in the band a beat is looked for in (PR106, PR107, PR111, PR113's per-file copy, PR117, PR118,
PR119 and NASA-UAP-D008's tape). None of them is a reference case with a beat: all fourteen case files, measured
again with and without the change, differ in nothing (31 objects). Reading the sound takes half a second a video at
the median, seven at the most. Held by test_audio (a drawn clip with a propeller's 68-Hz series and an object
beating at 8 Hz, where 68 Hz folds at 30 frames a second).

**A long track is measured in two thirds of the time, with the same numbers** (2026-11-13). The whole run of a
3,678-frame track (PR088's object 2) took the same 406 s at 32 worker processes as at 88: more than half of it was
one process doing arithmetic that no pool had a share of. Three such places now share it out among threads of that
process, each piece the same function on the same numbers as before, so nothing a report says changes:

- *`flicker`'s judging.* Each background aperture judged as the object, and the object's own windows along the
  track, are read beside the stage's other work (`progress.Beside`, `flicker.controls_started`): the step went from
  107 to 43 s.
- *`tether`'s two passes over the frames.* Each frame's own arithmetic (its noise, its weights) is done in the thread
  that read the frame (`Frames.each(also=)`), the two stacks are filled beside each other, the background's steps are
  read beside the pass and the followers look at a frame beside each other: 121 to 65 s.
- *`camera`'s look at the object's shape on every frame* reads the frames on threads: 22 to 11 s.

PR088's object 2 at 32 workers: 406 to 280 s with the graphics card, 426 to 295 s without; at 8 workers with the
card, 468 to 349 s. A short track gains little (PR135's 270 frames: 60 to 54 s with the card). Held three ways: each
threaded pass against the same pass in one thread, to the last bit (test_tether, test_camera, test_measurement); and
all fourteen reference case files measured again before and after, 31 objects, no number or sentence different at
one part in a billion.

**Two more steps on a graphics card** (ROADMAP 0.6, objective 3; 2026-11-13), each held to the CPU's in test_gpu:

- *`flicker`'s camera-shake pass* (`scene_shift`): every frame registered against the stretch's mean frame, or the
  frame before, on the card (`flicker._lk_shift_on`). A frame takes 2.5 ms there against 69 ms on one CPU core at
  1280 x 720 (5.7 against 198 ms at 1920 x 1028), and the two shifts lie under a millionth of a pixel apart.
- *`layers`' third pass* (the scene under a sensor's pattern): a block's mean and its pairs' templates on the card.

*The card's own code for the matches* (IDEAS.md G3, the maintainer's choice of 2026-11-13). On an NVIDIA card the
templates' matches are read without making each template's map of matches (`forensics._peaks_fused`). Every number
is the earlier card pass's to the last bit, and a frame pair takes about a fifth less (11.2 ms against 14.1 at
1280 x 720). With NumPy standing in, or on a card that will not take the code, the earlier pass runs. And on the
card's path the peaks of a pair are read at once (`forensics._peak_read_many`) with the numbers of the function that
reads them one by one on the CPU. The two together: a pair in 8.6 ms where it took 14.1 (1280 x 720), in 25.0 where
35.6 (1920 x 1028), 30 to 43 % less.

Measured and not built: the spot detector on the card for Find and Follow (IDEAS.md G2). The response is ten to
twenty times sooner there, but most of a frame's time is the picking of the spots, which one process would do more
slowly than the pool does, and the card's list is not the CPU's list (the same spots on 201 of 240 frames tried).

**`share rerun` holds every sentence to the letter** (IDEAS.md G6, found 2026-11-12, fixed 2026-11-13). A rerun is
made in another folder, so a string that is a file's path is compared by its file name. Until now any two strings
that both held a slash were taken for paths: "median 103 px/s (...)" and "median 250 px/s (...)" were the same
wherever the words after "px/s" were. Now only a path is compared that way (`rerun.is_path`: an absolute path, or a
string with no space in it and a file's ending); a rate, a ratio and a sentence are compared whole. A path written
on Windows is read by its file name on any system.

What the old rule hid, measured on the fourteen reference case files rerun on the workstation (31 objects; the
files were made on another CPU, so their numbers differ in the last digits there, as the benchmark of 2026-11-12
found): 21 sentences on 11 objects, each a printed number that moved by one in its last digit ("29.3" and "29.4
px/s"). Fifteen repeat a number field that differs too, so the old check already said so. Six do not: `integrity`'s
shake test prints both axes' slopes and keeps only the stronger axis's numbers, so PR135's "-646.24" against
"-646.25" was held by nothing. No object's verdict changes: each of the 31 already differed in a number field.
Two reruns of all 31 on the same computer, a day and five commits apart and in different folders, differ in nothing
under the new rule (test_share; test_gpu's check of the card's tolerance now has a slash in its sentence).
**The add-on for graphics cards, installed from the window** (IDEAS.md G5; built 2026-11-13). Where the computer has
an NVIDIA card and CuPy is not installed, Preferences could only say which command to type in a terminal, which a
person at the window has not got.

- **Edit → Preferences… has a button, Install the add-on**, beside the graphics card's row, where a card waits for
  it. The line under it says what it downloads: about 1.4 GB for CUDA 13's build and 1.8 GB for CUDA 12's, 1.9 and
  2.8 GB once in place. pip runs behind a wait's card at the top of the right column, with a bar that counts the
  megabytes and a Cancel. mcDonald stays open and usable meanwhile, and the card computes from the next step that
  starts: the window is not opened again. When it is over the card says so, with a tick, and stays until it is
  closed. Nothing pops up.
- **`mcdonald setup --install-gpu`** does the same from a terminal, for an agent (`--json` for one object; exit 0
  when the card computes, 3 when there is nothing to install it for or it failed). `mcdonald setup`'s "graphics card"
  line names it, and the pip command for this computer's driver.
- **Which build**: CUDA 13's where the card's driver runs CUDA 13 and every card here is one CUDA 13's libraries
  still run (the GTX 1600 and RTX 2000 series on), else CUDA 12's. The driver is asked directly, with nothing
  installed for it (`gpu.cuda`). The driver alone does not decide: NVIDIA's 580 drivers report CUDA 13 on a GTX 1080,
  which CUDA 13's libraries dropped. A driver older than CUDA 12 is said before anything is downloaded.
- **pip touches nothing that is installed** (`mcdonald.addon`). It is given CuPy's own requirement, never
  `mcdonald[gpu]`, so a working copy (`pip install -e`) or a copy from GitHub stays what it is. It is also given a
  constraints file that pins every installed package at its version, so it can add packages and replace none; that
  is why the window can stay open, on Windows too, where a running program's files are locked. Wheels only, nothing
  left in pip's cache, no questions asked.
- **A failure is said on the page in plain words**: no network, no room on the disk (checked before the download),
  no build for this Python, a package that would have to be replaced. Under it, what pip said and the command to
  type by hand, which can be copied.
- Tried for real on the workstation, in fresh venvs: CUDA 13's add-on in 22 s (1,353 MB), CUDA 12's in 34 s
  (1,823 MB), each with the card computing in the process that installed it, and test_gpu's comparisons passing on
  the card after. Not tried on Windows. Tests use a stand-in for pip: none installs anything or uses the network
  (test_gpu, test_gui's `drive_the_add_on`).

**No more than 32 worker processes unless asked** (the maintainer, 2026-11-13: "is there an optimal number of CPUs
for mcDonald GUI to use? Right now the default is the system maximum"). Measured on the 96-thread workstation: whole
`mcdonald run`s of PR149 (158 frames, 1080p), PR135's object 2 (270 frames, 720p) and PR088's object 2 (3,678
frames) at 8 to 88 workers, with the graphics card and without, were fastest at 32 to 48 workers and up to 15 %
slower at 64 and 88. Under 32, a worker for each hardware thread stays the default: in a job of 4 or 8 whole cores,
two workers a core beat one a core by 5 to 20 %. So nothing changes on a computer with 32 CPUs or fewer. A larger
number from `--cpus`, `MCDONALD_CPUS`, Preferences or `--procs` is used as given. The answers are the same at any
count (`progress.MOST_WORKERS`, `default_workers`; Preferences says the default; test_measurement, test_gui).

**Four corrections from the Galileo Project's triangulated objects** (branch nevada-fixes, 2026-11-13).
The Galileo Project's three infrared camera sites near Las Vegas triangulate what they see together, so its objects
have known ranges, heights and speeds: aircraft with known tracks (ADS-B) and clouds moving with the wind. Run as known
answers (method section 53; the uap repository's `galileo/nevada/README.md`), they found four things the reports said
that the measurements do not support (IDEAS.md N1-N6). Each changes what some reports say; no measurement changes.

- **Drift's T2 allows a model's own error** (N1; `drift.MODEL_WIND_ERR`, 3 m/s). Clouds need 3-4 m/s through the air
  against Open-Meteo's winds, more than the winds' hour-to-hour spread, so T2 said "cannot say" for most of them. With
  the allowance it passes 80-94 % of clouds and none of 44 aircraft. Only model winds carry it (each wind now says its
  `source`). The reading says what it costs: with a model's winds, a body flying a few metres a second through the air
  is not told from a drifter. **And T2 now weighs holding still** (N2): a body holding still needs the wind's own speed
  through the air, so T2 passes only where drifting needs less than that at every wind, and otherwise cannot say. In a
  light wind a hovering body passed as a drifter before. The Puerto Rico lanterns still pass (1.4-3.6 m/s against
  4.5-9.5).
- **A beat comes back by windows apart only beyond chance** (N3; `flicker.CHANCE_P`, `windows_chance`). On a long track
  two passing windows apart are what chance gives: 14 of 16 beats on clouds and aircraft were. Such a beat is now held to
  the one-stretch rule, and `drift` weighs envelopes made before this from their own windows. Each window's chance is the
  clip's own: its background apertures' windows over the object's stretch, judged as the object's, at least 2 in 100
  (`CHANCE_FLOOR`, `background_windows`). With the census's 9 % instead, short tracks lost two of the labelled set's 30
  named birds; now all 30 stay, and every call is the record's but one refusal. T3's false beats on the Galileo
  Project's clouds and aircraft go from 14 and 3 to 5 and 0. **T3 with two cameras**
  (N4; `--flicker a.json,b.json`): a beat that one camera sees and another, watching at the same time and able to see a
  third of it, does not, is the first camera's view, and T3 passes on it.
- **No size from the default spot** (N5; `report.extent`). With a track file and no size, the report turned the
  tracker's default 9-pixel spot into metres and kinds of object ("an A320 at 8.0 km: about 98 m across"). It now uses
  the camera stage's length at half the object's peak, measured on every tracked frame (the A320: 45 m, its projected
  length 36 m), and says the size is not measured where only that default is known. A spot the marks or `--size` set
  is read as before. Reports made from a track file with no marks and no size change their size, their kinds and their
  distances; the rest do not (the track stage now records `object_size_from`; older cases are read as before).
- **The speed's errors, and the lens's second term** (N6). "The least its speed can be" carries the range's and the
  scale's errors: on aircraft it came within 5 % half the time and 20 % nine times in ten, and the report now says so.
  `--lens-k2` (`run`, `report`, `kinematics`; `lens.Lens.k2`) takes a calibration's second radial term: the Galileo
  lenses' k2 +0.73 had left rates near the frame's edge 12 % high. With no k2 every number is as before. The window's
  card asks for it beside k1 ("and its second bending term, if given").

For whoever runs the tests: `tests/test_drift.py` is now in `tools/suites.sbatch` and both workflows' lists; it was in
none.

## 0.5.3 (2026-11-12)

**The slow steps can run on a graphics card** (ROADMAP 0.6, objective 3; built 2026-11-12, the day the development
workstation had one). Never required: with no card, or without the add-on, every step runs on the CPU as before, and
the CPU's arithmetic is the reference.

- **`layers` and `integrity`'s background passes on an NVIDIA card** (`mcdonald.gpu`, `forensics._shift_field_on`).
  The card matches all of a pair's templates in one batch, threads read the frames ahead of it, and one process does
  the pass. On the workstation (a 48-core Xeon 678X and an RTX 5070 Ti) the *layers* check of PR113's frames 380-440
  takes 26.6 s on four CPU cores, 10.0 s on all 88 threads and 2.8 s on the card; of frames 1-900, 60 s on 88 threads
  and 35 s on the card. A whole `mcdonald run` of PR135 object 2 (270 frames) takes 107 s on eight cores and 71 s with
  the card.
- **The measurement is the CPU's.** The band-pass on the card is the CPU's to the last bit. The same templates keep
  their rows; each shift is within a hundredth of its own error; a pair's agreed shift within 0.0001 px on PR113. On
  PR135's whole case 26 of 4,040 values differ at all, the farthest by 1.3 parts in 100,000; no sentence, count or
  verdict differs, and the seven tables are byte for byte the same. `docs/method.md` §52 has the tables and the reason
  it is not "to the last bit" (single-precision correlations by another transform in another order).
- **Install**: `pip install "mcdonald[gpu]"` (CuPy with CUDA 12's libraries from PyPI: any NVIDIA card from the GTX
  900 series on, with only its driver installed), or `mcdonald[gpu-cuda13]`; `docs/install.md` has a section. Linux
  and Windows. A Mac's card, an AMD or an Intel one is named and said not to be used yet.
- **The choice**: `mcdonald --gpu NAME|NUMBER|none` (before or after the command), `MCDONALD_GPU`, and **Edit →
  Preferences…**, whose graphics card row is now live: it offers the cards mcdonald can compute on, says what runs on
  the card, and where CuPy is missing says how to install it. `mcdonald setup` has a "graphics card" line. Inside a
  batch job a card is used only if the job was given one (Slurm's `--gres=gpu:1`), as CPUs are counted by the
  allocation and not the machine.
- **A card is used only where a stage says so** (`gpu.on`), for the whole of a pass, never wherever one is to hand:
  a stage's numbers do not depend on whether it ran in one process or on a pool. A pool's workers never compute on
  the card. A card out of memory is sent half as much at once; one that stops is said once on stderr and the CPUs take
  the pairs left. One thread of its own talks to the card and never ends, because CuPy's FFT plans run Python's cycle
  collector in the thread that lets them go, and the window allows the collector in its own thread only.
- **A case says what computed it** (`computed_on` in `_case.json`, a line under the report's heading when a card took
  part, and a note in a command's `--json`). `mcdonald share rerun` measures a case again by the arithmetic it was measured by: a case the CPU measured,
  which is every case until now, on the CPU also where there is a card, held to one part in a billion as before; a
  case a card took part in is held to the card's agreement, one part in 10,000, and the comparison says so.
- **Held by** `tests/test_gpu.py` (new; in `tools/suites.sbatch` and both workflows): the card's code against the
  CPU's on drawn scenes, with NumPy standing in for the card where there is none (GitHub's runners), and on the real
  card where the job has one. `sbatch --gres=gpu:1 tools/suites.sbatch golden` runs every suite with the card's
  arithmetic wherever a stage has it.
- Also there and held, not yet used by a stage: the spot detector's response on the card
  (`forensics._spot_response_on`). Find and Follow still run on pools of CPUs.

Also in 0.5.3 (2026-11-10, a2bf7ed): the noise figure's legend is in two columns, not three; with conda-forge's
matplotlib and FreeType it ran off `one_noise.png` and `beat_noise.png`. For whoever runs the tests:
`tests/test_measurement.py` and `tests/test_reduction.py` take `--part K/N`, so the two long suites can run side by
side in parts.

## 0.5.2 (2026-11-10; on main that day, no tag of its own: on PyPI with 0.5.3)

A correctness patch for `mcdonald tether`: four defects found on 2026-11-09/10 by running the released stage on AARO's
known cases, on the reference case files and on three PURSUE clips with something under the object (IDEAS.md, H1-H4;
the maintainer, 2026-11-10: "0.5.2 goes ahead as a correctness patch for `tether`"). Two released reference reports
carried a pendulum that was noise.

- **The follower no longer leaves the companion, and a pendulum is no longer read off one that did** (H1;
  `tether.Follower`, `merge_ways`, `followed_how`, `judge`). After each frame the stage moved its gate to whatever it
  had last found, the strongest feature in a gate a quarter of the separation wide, and a candidate that passed the
  stack's tests and moved "smoothly" became the companion whatever its angle did. On PR105 the follower went with the
  scene, 14 to 1,290 px from the object, and the stage reported "steady to +-18.8 deg". On PR077 object 1 it went round
  the object through 320 degrees ("like a pendulum 9.71 m long (tentative)"), on PR135 object 2 through 150 ("2.52 m"):
  both are birds of the bird paper's Table 1, and both sentences were in their reference reports. PR149's record held
  `swings: true`, 0.159 m, beside "nothing tied to the object". Now a candidate is found again on the frames from where
  the stack put it: the strongest compact feature within 12 px of the stack's offset starts a stretch, the nearest to
  where it was last seen continues it, it may swing to 0.75 of its distance from the stack's offset and no farther, and
  it is counted on the frames that show it. The frames are gone through in order and in reverse and the two put
  together, so a companion is held from before it first passes the stack's offset, and past a stronger spot of the
  scene going by. `fields.swing` is the companion's alone: null where nothing is tied. PR105 reads "a bright feature
  moves with the object 26 px away at +0 deg from straight down ... re-found on 46% of the frames to 0.4 px;
  the companion's angle does not swing: steady to +-4.9 deg over 36.0 s".
- **A swing's period is held against a slow wander** (H2; `tether.wander_null`, `WANDER_P`). An angle that only
  wanders shows a cycle or two in a short window most of the time, and the two-cycle rule alone read "2.0 m" off
  AARO's known balloon PR-004 from two 6-7-s windows. The angle's strongest Lomb-Scargle power is now ranked among
  2,000 Ornstein-Uhlenbeck series of its own variance and correlation, drawn at the same sampling, and a swing is
  claimed only where under 1 in 1,000 is as strong. That threshold was measured, not assumed: on 57 kinds of drawn
  wander, 31,867 series (`tools/tether_wander_rate.py`), the two-cycle rule alone calls a swing in up to 78 % (29 % at
  the median); with the null at p <= 0.01 the whole rule still calls one in up to 3.3 %; at p <= 0.001 in 1 in 100 at
  the worst (0 to 1.0 % by kind), while a pendulum four times the wander's size is found in 84 to 100 % of series. The
  one known swing, WA9ONY-5's payload, passes (none of 2,000; 2.58 +- 0.02 s, 1.66 +- 0.03 m, tentative as before); PR-004 keeps its
  companion on all eight of its tracks and has no pendulum on any. A period the null refuses is in the record as
  `period_refused_s`, and the finding says how often a wander shows one as strong.
- **The companion gate is set against a null** (H3; `tools/tether_null.py`). 11 of 45 AARO tracks got a "companion" 112 to
  760 px away, scene or symbology, and PR29 "a pendulum of 0.65 +- 0.01 m" from a feature 277 px away on 8 % of frames:
  any strong feature the follower could follow "smoothly" was kept, and smooth was a share of the separation. Each of
  80 recorded tracks, 19,941 frames (AARO's 45, 29 of the reference objects, the stage's goldens, PR105, PR28, PR29) was
  run again on two tracks that nothing in the picture keeps step with: itself backwards in time, and itself shifted by
  half its length. The released stage, by its own command on those null tracks, names a false companion on 38 of the 154
  it runs on (a quarter) and reads a pendulum off 13 of them; the gate as now set names one on 2 of the 160 (1.3 %; 0.2
  to 4.4 %), with every known
  companion kept (WA9ONY-5's payload, PR071's string, PR105's lower point, PR-004 on its eight tracks). What it took: a
  feature re-found on a frame is 5 times the frame's noise, not 2.5 (within 12 px of a place a 2.5-sigma feature is there
  by chance on a quarter of frames); a companion is **held**, in stretches of 45 frames or more on 0.3 of the frames
  (counting every frame seen instead: 28 of the 160); and it makes under half of the scene's motion against the object
  and of the screen's (without that test: 30), the places regressed and not the steps, which share the track's own
  error. The control's 0.6 was held to the same null and stays. On the real tracks: of AARO's eleven far "companions"
  three are left, a feature on the horizon that keeps the distant object's pace (PR-010, in two windows) and features
  on the picture's straight borders, which the object moves along (PR-009); the method says why the tests here cannot
  refuse them. Of the twelve companions in the reference reports the neighbours in a flock stay (PR097, PR135), and the
  dark features hugging PR077 object 1, PR085 and PR44, at the inner edge of the ring where a sharpening ring puts its
  dark side, are companions no longer; PR097's objects 7 and 8 gain one each, a dark feature 14 px straight under the
  object on seven frames in ten, where a smear down the sensor's column would be.
- **Of several features that move with the object, the nearest is the companion reported**, among those held about as
  well (to a tenth of the frames). A swinging payload leaves several points of its arc on the stack, and each leads to
  the same payload; a neighbour 40 object sizes off is not what is tied to it.
- **"Nothing tied to the object" says where it looked** (H4). PR28's stem hangs straight under the head, inside the
  ring the stage searches. The finding now reads "nothing tied to the object between 18 and 540 px of it (1.3 to 40
  object sizes); nearer than 18 px is the object's own picture, and was not searched", the record carries `searched_px`,
  and the checklist's row says "nothing between 18 and 540 pixels from it keeps step with it; closer in was not
  searched". Finding a line that starts at the object is not in this release (IDEAS.md, H5).
- **The report follows the stage** in the three places it prints a swing (the headline's "swinging like a pendulum", the
  paragraph, the checklist's "with" row): a period the wander null refused is a pendulum in none of them ("Its angle
  drifts back and forth, but no more regularly than a slow random drift would. So no swing is claimed, and there is no
  length to read."; "with no regular swing"), and a companion seen on some of the frames says on how many. A report made
  before reads as it did.
- **`mcdonald tether` exits 5 again where the object moves under 20 px on the screen** and nothing can be told from the
  overlay: the test had kept the title's old wording since 0.5.0's sweep of "thing", and the command exited 0.
- **An object given as under 5 px no longer ends the stage.** Its stack reaches 42 object sizes, under the 200 px the
  object's size and extent were read over, and both readers raised (`run` recorded the stage as no power). Found on the
  null tracks of PR097 object 6, 4 px.
- **Tests.** `tests/test_tether.py`, 45 checks (24 before): a drawn wander the two-cycle rule calls a 2.12-m
  pendulum, refused, and a pendulum under the same wander, kept; a companion above the object, whose angle sits at +-180;
  the object's, the scene's and the screen's motion told apart, with the track's own error on both; a stack narrower than
  200 px read; and three drawn
  clips: a companion past a stronger spot going by 9 px away and right over it, a pendulum followed along its swing, and
  nothing tied, with no swing in the record and the ring that was searched. `tests/test_golden.py`: PR-004 (its rows 4
  and 8: the companion, no pendulum), PR105 (never more than a few px from where it hangs), PR077 object 1 and PR135
  object 2 (no pendulum), PR149, PR29 and PR28 (nothing tied, nothing in the record, the ring said), beside PR071,
  PR055 and WA9ONY-5 as before; their small tracks are in `tests/golden/`. `tests/test_reduction.py` holds the report's
  words. `docs/method.md` section 6 has the null, the rates, the controls' table and how the stage still fails;
  `tools/tether_null.py` and `tools/tether_wander_rate.py` rebuild its numbers, from `tether_null/` in the
  reference-data folder. `docs/tether-validation.md` shows the stage's own figure of each of its three clips.
- **The window's suite no longer skips the window in a job sent from the desktop.** `tests/test_gui.py` hosts the
  windows on an Xvfb of its own, and handed that child the desktop session's `XAUTHORITY`: another server's cookie file,
  with which Qt could not open there. The window went untested, and the suite and `tools/suites.sbatch` still said all
  passed (33 checks and 6 skips where there are 769). The variable is left out for the Xvfb child now.
- **For someone reading the JSON**: `companion` and each of `candidates[]` gain `followed_on`, `held_on`, `stretches`,
  `followed_jitter_px`, `scene_share`, `scene_moved_px`, `screen_share`, `screen_moved_px` and the reason a candidate is
  not the object's (`scene`, `screen`, `seldom`, `jumps`); `swing` gains `wander` and `period_refused_s` and loses
  `with_the_object` and `object_against_scene_px`, which the candidate's shares replace; `_tether_candidates.csv` has the
  new columns after the old ones, and `_tether_companion.csv` lists the frames the companion was seen on.

## 0.5.1 (2026-11-09)

Two things the JAIS Technical Note's reproducibility package found (2026-11-09; Jacob: the paper will be mcdonald's
first citation, "worth a little more development").

- **A pass from the marks holds its line over a gap** (`autolink._link_held`, `HOLD_MAX`). From two marks alone on
  PR149, frames 17 and 96, the link lost the contact for 20-odd frames where it crosses the ship, and `link_track`,
  made for a tracker that learns the velocity as it goes, opened its gate 12 px a frame meanwhile: forward it took the
  hull's lower edge 141 px from where the object should have been, and backward a crane 166 px off, then rode the crane
  to the first mark, because a spot that stays put on the screen is one step from the prediction on every frame once it
  has been taken (21 of 65 linked frames on the object, a curved track at 437-376 px/s). Now a pass whose velocity the
  marks give predicts at that velocity over a gap, never looks more than 60 px from where the object should be however
  long it has gone unseen, and takes the marks' velocity again after the gap, not the jump's; frame to frame it is
  link_track as before. From the same two marks the link holds its gap and arrives 0.1 px from the mark on 96: 40
  frames, 604 px/s, straight to 10 px rms, the paper's track. From eleven marks, and on PR113, nothing changes. The
  concerns say it: "the object was not seen there, and the link takes no spot more than 60 px from where the object
  should be". Drawn in test_measurement: an object unseen for 23 frames past a row of brighter spots, which the linker
  before took on 36 frames.
- **`share rerun` compares measurements, not the review state** (`rerun.review_state`). The two archived case files gave
  back every number and still "did not rerun": the file says a person looked at the track sheet (`--i-looked`), a run
  made again cannot, and the comparison counted that and the note it removes as four differences. The review state is now
  taken out of both reports before they are compared and said beside the result ("the review state is not compared. The
  file says its track sheet was looked at ... A run made again cannot say that"), in `review_state` of each object's
  result with `--json`; any other difference still fails the file. test_share holds both.

## 0.5.0 (2026-11-08)

The controls: ROADMAP 0.5.0's cut (the controls harness, the bird floor set from a null, AARO's resolved cases run
blind, the checklist's rows, reason codes and a grade, levels), the 0.4.x additions built beside it, and everything the
package says to people in sciencespeak and every figure in Jacob's house style.

- **Everything mcdonald says to people is written to one standard, sciencespeak** (Jacob, 2026-11-07: "make /sciencespeak
  the new standard to replace /simplespeak"; a tester's ask of 2026-11-01 for a report "that even an undergraduate student
  can understand"). Its reader is the educated non-specialist -- "the typical Scientific American reader", "an
  undergraduate level of scientific understanding" -- and its targets were measured on Scientific American and Quanta
  prose: about 20 words a sentence or fewer, none over 40, the field's own terms defined where they first appear, the
  trade's words and symbols (px, rms, theta, v_own) kept to tables and the command line.
- **The report's headline and its paragraph** (`Case.conclusion`, `Case.bottom_line`) are short sentences, one finding
  each: PR135's paragraph went from 38 words a sentence, the longest 124, to 17, the longest 34, with the same facts. The
  labels (Beats like a bird, Subsonic motion and the rest) are unchanged. The plain sentences for the turn, the
  straight-line test, the time to the camera and what the video allows are the report's own (`Case.track_said`); the
  kinematics stage keeps its technical ones for the command line and the folded Measurements. Two faults went with the
  rewrite: the headline said "it behaves like imagery from this sensor chain" wherever no integrity check flagged it, even
  where none could decide (PR135: none of eight), and now says nothing of integrity there; and a rate read over a
  background that held still on screen was said against that background in one sentence and not measured in the next.
  "The thing of known size" is a reference object of known size; a companion is a feature; a slow turn keeps two figures
  ("0.0073 × R", not "0.00").
- **Each of the report's figures has a caption** saying what to look at, and the provisional note at the top says what the
  track sheet is. Case files written before keep their note and read as before.
- **The window's text** follows it too: the help pages split into short sentences, and the object, a spot (what the computer
  found) or a feature is named, never a thing; test_gui holds the window to it (no "thing", no sentence over 40 words).
  The command line's output and help, the list of several objects and the stages' findings say it the same way, and
  Find's saved row text says "spots found" (older case files read as before).
  "Velocity" and "provisional" are no longer banned words. The card's More holds the reasoning alone: it says what a real
  speed still needs, in plain words, where a list in the stages' symbols used to follow it.
- **The docs** (README, the website's pages, the four exercise pages) are rewritten to it, the exercises' quoted first
  lines with them. The technical README and the method stay as they were, at Jacob's word.
- **The words on the figures** -- axis labels, legends and titles -- follow it: the quantity in words and its unit, what
  each line is, the finding. Colours and layout wait for Jacob's house style.
- **Every figure is in Jacob's house style** (2026-11-07, after the figures of his 2026 EBM/THAI paper, with his
  changes): a full black box with the ticks in on all four sides and no grid; tick labels 10 pt, axis labels 11 pt in
  bold, titles 12 pt and short (a name; the finding is the report's caption); the paper's colours -- blue first, amber
  second, red for measured points; legends inside the plot, borderless on white, or under it; no panel letters; and no
  text over a line. `figures.setup` sets it, `figures.dress` puts the frame on any figure, `figures.clear` moves a legend
  or a label off the lines (a label by at most 24 pixels, so that it stays by what it names) and reports what it cannot,
  and `figures.save` runs both. The report's figures were redrawn to it (the speed, the size and speed against distance,
  what the video allows, the track, the beat, the fold, the noise), the beat figure leaving the PR135 paper's own look,
  and the eleven stages' figures with them. The track figure now writes each time beside its dot on a side the path
  leaves clear, and leaves out a time where the path doubles back so tightly that none is clear (its dot stays); the
  enlarged object and the rate go to corners the path keeps clear of. The members figure names its members in a key, the
  aspect figure gives its changes in per cent, the waves figure names its band of scales, and the layers figure counts
  groups in whole numbers and shows both of two equal background lines. The suites fail on any figure with text over a line, over other text or off
  the figure (`MCDONALD_FIGURE_CLASHES`, set by `tools/suites.sbatch`), and test_reduction holds the report's figures to
  the box, the ticks, bold labels and short titles.

**ROADMAP 0.5.0's cut, built (session 18, 2026-11-07; method sections 43-47 and 50).**

- **The controls harness** (I1, T9, B28, B17; method §44). The Svanström et al. (2021) labelled infrared set, read from its
  MATLAB `groundTruth` objects with scipy alone (`tools/controls/svanstrom_labels.py`), is in the data folder as 432 tracks
  of 60 frames or more (125 birds, 82 airplanes, 168 drones, 57 helicopters); `tools/controls/run_set.py` runs `flicker` on
  all of them as `mcdonald run` would, under both rules, as a Slurm array, saving everything the judging was given so that
  the set is judged again with no video after any change to a gate (`summarise.py --rejudge`). The run of 2026-10-19 is
  rebuilt to the digit where nothing changed, and every call that moved since is a named release. At the 7 % floor the
  report names 30 of the 125 bird tracks and 3 of the 307 others (1.0 %, one-sided 95 % bound 2.5 %) under the stage's
  rule, 27 and 2 (bound 2.0 %) under the paper's; the rates are given by class, by distance, track length, size, contrast
  and frame rate, with the share answered beside each (helicopters 81 %, drones 96 %), and a stratum with under ten tracks
  states none. `tests/test_controls.py`, a new suite, judges 27 controls again from saved curves in minutes -- birds near
  and far, the Galileo flyers, PR135's flock, a drone, an airplane and a helicopter of the set, the balloon, PR23, PR055,
  PR071, the two strobe helicopters, a bird the test does not hear, a refusal -- each with the exact bound its outcome
  gives, and holds the false alarms of record as they are: DRONE_059 (a 10.00-Hz beat at a third of the frame rate, from
  held pictures the cadence test misses by 0.843 against 0.85) and HELICOPTER_024 (7.8 %) and _043 (21 %). Which golden
  checks are controls and which regressions is listed (B28: 20 and 18), the held-out third's ledger of looks is
  `tools/sweep/looks.tsv` (B17; its agreement 6.8 % against 6.3 %, -8.0 to +10.6 points, `tools/sweep/agreement.py`), and
  the exotica list says what the harness lacks. The set's labels were made differently by class (birds' and airplanes'
  boxes run on straight lines between key frames on 86-95 % of frames, drones' and helicopters' on 5 %).
- **The bird floor is set from a null, at a stated rate** (B24, E9, E19; method §43). It is **7 %** where 8 % had been
  chosen by eye: the smallest floor at which no more than 1 in 100 known aircraft, drones and helicopters of the labelled set
  are named a bird (the median over 2,000 resamples of their clips, by a rule written down before the set was measured
  again). The headline and the checklist say the measured rate -- "About 1 in 100 of them reach 7 %" -- where they said false
  alarms "stay under 8 %", which beats at 15 and 21 % did not. At one object in twelve a bird, a false bird now costs
  1.1-1.5 missed ones. Tested once, frozen, on the visible-band clips: 2 of 190 non-birds named, not shown above 1 in 100.
  `tools/sweep/floor.py` (set, test, challenger, strata) and `tools/sweep/pbo.py` (the probability of backtest overfitting,
  0.45-0.47 for the floor's exact value; a floor beats none out of sample on every half). The amplitude alone, at the same
  rate, does as well on this set, which lacks what the beat's tests are for. No reference case's call moves.
- **AARO's resolved cases, run blind** (method §46). The 14 known answers and 2 weak ones, run through the one press with
  only what each video and its public description give, the label held against AARO's by a rule fixed before the runs.
  Coverage 0 of 14 (exact 95 % interval 0-23 %): every one of the 54 objects says "No physical conclusion", since no
  description gives a field of view, a distance or a reference size. No disagreement and no false bird (the beat test had
  power on 9 of the 12 non-bird cases); on the two flocks the one press found no wingbeat on the one point it followed,
  where AARO cites one. The protocol was blind in its inputs, not in its operator, and says so. The 17 case files are in the
  data folder's `aaro/blind/`; `tools/aaro_blind.py` scores and reruns them; `test_golden.py --aaro` holds the scorecard.
- **The checklist says only what its tests decided** (the diagnostic-accuracy survey of 2026-11-07, Dx1 and Dx7; method
  §47). The beat row's "No" mixed a track that could have shown a bird's beat with one too noisy to (on the labelled set
  such a "No" was about three times as common on birds); it is "Can't tell" wherever a beat strong enough to name a bird
  would not have been found three times in four, and so is a refusal that had a measured peak. `run --track` no longer
  says "a person placed the marks by hand" whatever made the track: the track stage records who placed it, and the row
  says "Can't tell" where nothing does. `run --i-looked` is said as what it is. Integrity's row answers "Consistent" or
  "Inconsistent" with the camera's own picture, never a bare No: its checks have never been tried on a real insert. The
  track sheet carries the release's id, not its title (22 of PURSUE's 144 titles describe the object). On the 31
  reference objects: 29 chosen rows to Can't tell, 6 beat rows to Can't tell, 3 integrity rows to Consistent; no label,
  headline or number moves.
- **Reason codes and a grade beside the conclusion** (E7, S17, S20; method §47). At most four reasons, the heaviest first,
  each weighed on the labelled set where it can be (a bird named at the 7 % floor is 25 times as common on birds, 33 under
  the paper's rule); the beat's tests read one curve and count once; what no control population weighs says so. Beside it a
  grade from four of GRADE's domains, each computed -- risk of bias, inconsistency, indirectness, imprecision -- High,
  Moderate, Low or Very low (not GEIPAN's letters), in the report, the card's More, the lists of objects and the JSON; every
  reference object grades Low or Very low until its track sheet is looked at. A figure sets the case's beat against every
  labelled track's (`<case>_controls.png`), with "consistent with the birds", "not screened out" or "screened out" and its
  bound, and a caption saying that much of the gap is the set's birds being faint. The set's table ships with the package
  (`controls_beat.csv`).
- **"Clipped" is a flat top, and the clip's levels are a fact of the clip** (V1; method §50). A core is clipped where its
  top sits at the picture's ceiling or is flat (five of its 3 x 3 pixels within a code of the top, 50 codes over its
  surroundings), not where it reaches grey 250: 0.03 % of unclipped peaks drawn through x264 are called clipped, 89 % of
  peaks cut at 255 are caught (5-21 % of those cut below it before the encoder, which the technical README says).
  `Clip.luma`/`Clip.headroom` read the file's own luma with the headroom the extraction cuts; integrity's record and every
  envelope give the clip's levels. PR144's halo test goes from NO POWER to INCONCLUSIVE; no checklist row or conclusion
  moves. The blur test keeps the extracted frames: with the headroom a flock's other birds come in as the scene's points.

**0.4.x additions (session 18; method sections 42, 45, 48, 49 and 51).**

- **A phone's own record of its clip** (the phone scope's WP1 and WP4; method §42). `mcdonald phone VIDEO` reads an
  iPhone's `LivePhotoInfo` timed-metadata track with ffmpeg alone (found by its key, not a stream number) into
  `<tag>_phone.csv`, with what the file says of the device, lens, software and history. `run` reads it for a phone's clip
  only: the record is first checked on the clip's own pictures (where its zoom moves, the object's size must follow), a
  record that disagrees is said so and not used, and otherwise k comes from the lens and the zoom ("the phone's record", to
  within 10 %), the ledger's k is constrained rather than assumed, and the camera stage takes the zoom on every frame
  (`camera --phone`; `run --no-phone` refuses it). No reference case moves.
- **`mcdonald streak` reads the dash better** (F11, F12, F41, F51; method §45). Each frame is read less the median of its
  registered neighbours where that is quieter round the dash, and the dash is fitted whole -- the trailed point-spread
  function of Vereš et al. (2012) -- for its centre, length, direction, width and flux: 0.82 px rms on 609 drawn dashes
  where the half-peak length read 3.82. On PR43 the exposure reads 20.3 ms (was 16.3), its centres give T 0.72 ± 0.03 s
  against the track's 0.76, and its flux as a clock 0.39 s; the case file's track stays the measurement of record.
- **Which motion models survive, the jitter read without a model, and a traffic light for the suites** (E22, E6, E20;
  method §48). The model confidence set of a line, constant velocity in projection and a turn; where the track wanders about
  the best of them (44 of 45 recorded tracks) the paragraph says the set ranks the predictions and names no motion, since a
  straight track with a wander keeps the line only 63-95 % of the time at a stated 90 %; PR43 keeps the straight flight
  alone. The band's jitter from second differences beside its fitted nugget flags a beat the nugget took in (0.5 % of tracks
  with no beat flagged, 1 % stated). Forty checks on drawn data in the suites pass, warn or fail by a binomial zone, as the
  Basel Committee reads a bank's exceptions. A group member's position noise is read from its second differences too
  (the air-and-sea survey's W-TU11): rigid groups drifting across the picture had read "neither" or "shuffling".
- **Non-uniform motion dated, and set against the scene** (E2, E3, B16; method §51). A sudden change of velocity beyond the
  track's own wander is dated with an interval (a sup-Wald scan, its null drawn from the track's own covariance: 1.45 % at a
  stated 5 %) and set against the scene's change at the same moment: the camera's, not the camera's, partly, or can't tell.
  13 of the 31 reference objects gain a dated change: PR144's at 23.27 s is the camera's; on the other twelve the picture
  behind held still, so the report says it cannot tell. PR135's six change together at 44.556 s with no more spread than at
  ordinary moments.
- **The routes to k, held to finance's tools** (E14-E17; method §49). `slew` reads each claim's pointer as a stale price:
  its lead-lag behind the picture (Hoffmann, Rosenbaum & Yoshida on the pointer's own updates), the most turn it owed
  while it sat still, and Dimson's slope summed over a lead and a lag. A pointer further behind than the bootstrap's
  one-second blocks, or behind at all where Dimson's slope does not bear the claim out, is refused by name: PR051's dial,
  about two seconds behind, whose 7-14 s had claimed 2843 px/deg for a truth of 2230, and PR057a's 24.4-32.4 s window; a
  stall is said beside the claim and refuses nothing. Drawn with no lag, none of 248 claims was refused. A zoom state's
  windows, and a case's routes to k, are combined only where a chi-square says they agree (each slew window's error
  scaled by 1.5, read off the null); where they disagree the report says which and does not combine. `zoom --rd`
  measures a zoom as a regression discontinuity with placebo cutoffs; `scale.ladder` pools a sensor's zoom steps (the
  pointer sweep's 95: x1.9998 ± 0.3 %, x5.916 ± 0.5 %). No reference case's k or speed moves.
- **`python3 -m mcdonald`** runs the command line, as the console script does.

## 0.4.3 (2026-11-07)

Pushed on 2026-11-07 with 0.4.2 and 0.4.1 under it, which were cut on 2026-11-02 and 2026-11-01 and never pushed on their own: one
tag, `v0.4.3`, carries the three entries, and a `pip install --upgrade` from 0.4.0 gets all of it.

The scene under the sensor's pattern, from branch `scene` (the biology survey's B3 and B4, 2026-11-01; the maintainer's four decisions of 2026-11-02: the reading beside NO POWER, not in its place; `slew` takes it only on request; PR135 is not a null; one release for the pair). On 13 of the 14 reference case files `layers` says NO POWER -- the scene held still even over 30 frames -- and seven of them have a scene moving under the sensor's fixed pattern, which this release reads. The reference case files are remade after it (their layers stage gains `scene` and the line; no number of theirs changes from this release).


- **`mcdonald scene`: does the scene move under the sensor's pattern?** (method §41; the biology survey's B3 and B4.) A reading of whole
  blocks of 60 frames, with no templates, for the clips `layers` holds still. 0 of 326 blocks with no scene read (95 % bound 0.91 % a block);
  PR144 within about 1 % of its layers; PR41 and PR088 object 2 follow their pointers. `layers` runs it on a clip left still in over half its
  pairs, into `<tag>_scene.csv` and a `scene` field of its own, with each pixel's block mean taken out for a third pass of its templates.
  `<tag>_layers.csv` is the same to the byte, and `camera` and the rate against the background do not read it.
- **The report says it beside NO POWER** (the maintainer's choice, 2026-11-02): `run` asks `layers` for the reading, and where a block was read
  the layers stage has one more line, beside its NO POWER, not in its place.
- **`slew --scene-blocks` judges the blocks by a rule of their own** (`slew.fit_blocks`, method §41; 2026-11-02). `slew`'s fit is in places,
  with a check that the pointer's rate follows the scene's frame by frame, which a velocity held over 60 frames cannot pass: on the real clips it
  refused every window. With the scene from blocks each zoom state is now one window judged in rates -- each block's velocity against the
  pointer's rate over the same frames, the hold an offset, c the inverse slope with the pointer as the noisy side -- and the blocks' agreement
  with the pointer is tested against circular shifts of the pointer's block rates at a level of 1 in 20, which takes 21 blocks (42 s); fewer
  refuse by name, and so does a pointer the blocks do not follow. The claim then passes `slew`'s own checks (the pointer's lever, the
  bootstrap's width over the blocks, a hold allowed to drift, the tilt). Measured against drawn pointers with no relation to the blocks:
  on PR088 object 2's real blocks the shift test alone 4.5 % and a claim 0.6 %; on PR41's, whose velocity trends over the clip, the test
  alone 6.5-17.6 % and a claim 0-1 %; on a drawn scene of one slow swing the test alone 10-12 % and a claim 1.6-2.1 % -- the shift test
  holds its level on a series without a trend and is no guard on one with, where the hold's steadiness and the bootstrap's width hold the
  claim to about 1 in 100. Followed at a known c, the real blocks give it back within 2 % (median), nine in ten within 3-4 %. PR088 object 2 gives k cos(e) = 1,491 px/deg (16-84 % 1,284-1,802) from 51 blocks
  with no shift reaching their agreement (1,018 with no hold fitted; the survey's bracket was 652-1,349); PR135 refuses (11 blocks, and no
  agreement); PR41's case segment refuses (6 blocks); its whole clip's 33 blocks agree with the pointer (r 0.79, no shift reaching it) at 1,640 px/deg (16-84 % 1,422-1,996)
  and are refused because a hold allowed to drift moves c by 31 %: PR41's velocity trends over the clip, and a drifting hold cannot be told from it. A block over which the pointer turned unevenly
  (a pan reversing inside it, more than 3 scatters off a line) is left out and counted: the soccer camera's three readable blocks each hold a
  reversal and would read c two to five times wrong.

## 0.4.2 (2026-11-02; pushed with 0.4.3 on 2026-11-07, no tag of its own)

A correctness release, with nothing new in it (the review of 2026-11-02; ROADMAP decision 11). The biology and the single-camera
surveys of 2026-11-01 held the toolkit to known truth -- curves drawn under the null, dots planted in real frames and found by the
detector, aircraft of known range, a reference clip's own raster -- and found stated rates that are not what the code does, and
one reference case misread. Each item below says what the code said, what it did, and what it says now; every number that moves in
a reference case file is named, and the fourteen case files are remade once after 0.4.3.

- **The continuum null reads its noise curves as it reads the curve** (`flicker.continuum`, `_over_powerlaw`, `_gain`;
  `docs/method.md` §10, §39; the evolutionary biology survey's D1 and its check, 2026-11-01). The paper's null holds a
  peak against noise curves shaped to the curve's own continuum, but the curve has been through the stage's 0.5-s running
  mean -- a filter, 0.7 at 1.5 Hz and 1.2 at 3 -- and has its own peak left out of its own power-law fit, and the noise
  curves had neither: with the null true the stated 1 % ran at 5-7 % (drawn curves through the stage's own path, 90-600
  frames, white to 1/f and a random walk with grain), and 6 of the reference case files' 112 background apertures passed it,
  four of them at 2.25-2.5 Hz where the filter peaks. Now the power law is fitted with the filter's gain divided out, the
  noise curves are drawn from it and taken through the same running mean, and each is fitted with its own strongest left
  out: 0.8-1.4 % on white, pink and 1/f curves, about 2 % on a random walk with grain (the drift test's own kind of curve,
  and its trap: said in the docstring and §39), and 2 of the 112 background apertures, neither of them noise (a
  neighbour's beat in each). Every object's ratio is unchanged; its `p` and 99 % level move (about 5.2 on 150 frames, where
  it was 4.2), so every reference case file's continuum row moves, and five of the 28 reference lines, at ratios 4.8-5.7,
  are no longer lines at 0.01: PR077 object 2 (p 0.001 -> 0.025), PR097 objects 3 and 4 (0.000 -> 0.014 and 0.011), PR099
  object 2 (0.004 -> 0.022) and PR141's infrared object (0.008 -> 0.024); PR097 object 8 (0.003 -> 0.008) keeps its line.
  Under the paper's rule, which the case files use, PR097 object 4, PR099 object 2 and PR141's infrared object lose the
  beat and the headline ("Beats like a bird" -> "No physical conclusion"); PR077 object 2 keeps its bird from its clearest
  2-s window (10.3 Hz, two windows apart agree) where the whole track no longer passes; and PR097 object 3 goes from Partly
  (7.7 % over the whole track, under the 8 % floor) to a bird at 6.5 Hz from its clearest window, as the stage's rule
  already had it. At the remake of the case files with 0.4.3 (2026-11-02) a sixth line moved that the reading of the 28 lines had
  not named: PR097 object 7's whole-track 6.63 Hz no longer passes, its clearest window's 4.84 Hz stands 4.3 times over the
  continuum (a chance of 0.059 where 0.0042 is needed), and under the paper's rule it too loses the beat and the headline; so
  four of Table 1's lines lose "Beats like a bird" in the remade set and one gains it (the files' README has the table). Under the stage's rule, whose whole-track test is the drift test, nothing moves; the one-stretch rule
  (§13) is stricter by it. `CONTINUUM_P` stays 0.01 and now means it. Tests: `tests/test_measurement.py` (the continuum
  test's red curves now go through `deviation`, as every curve the stage hands the null has).
- **The drift test's words say its measured rate** (`flicker.DRIFT_RATE`, `drift_rate_said`; the module's item 5,
  `drift`; `docs/method.md` §39; the genetic survey's null census and its check, 2026-11-01). The stage's whole-track
  rule keeps a beat only where it stands over its own slow wander further than 99 in 100 drawn curves of that wander and
  jitter do -- and on empty apertures in real frames, paths that follow nothing through 116 release videos judged as an
  object is (3,092 apertures of 150 frames), 8.7 % pass that line: 9.3 % of those whose strongest lies under 4.5 Hz, 4.3 %
  of the rest; the check's 286 apertures in 13 PURSUE videos, 7.3 %. Not the null's reading (curves drawn from an
  aperture's own fit pass 1.3 %) but the curve model's shape: a real curve carries a hump at 1.5-4.5 Hz, scene texture
  swept through the aperture, that a random walk and white grain do not draw, and each aperture's hump is its own. An AR(1)-coloured jitter chosen per curve was tried and refused (5.9 % against 7.3 % on the check's 286 apertures; §39).
  The whole stage rule, ABOVE beside it, passes 0.36 % of them (every one at 1.5-2.8 Hz) against the 0.15 % stated from its
  background apertures. The test is unchanged; wherever its line is printed -- the stage's line for each curve, the
  finding of a beat the rule kept -- the measured rate for the beat's band stands beside it, and the docstrings and the
  method that said "1 in 100" say what is measured. No reference case's call moves; their flicker findings gain the clause.
- **The picture's stretch is a known: `--pixel-aspect A[,FROM]` on `run`, `kinematics` and `report CASE`** (`stages.KNOWN`,
  `kinematics.AngularScale.aspect`, `kinematics.square_along`; `docs/method.md` §40; the single-camera survey's F1 and the
  biology survey's B8, 2026-11-01). A file whose raster was stretched to fill the frame has two scales, and one k on it read a
  rate across the picture as the stretch times what it is: PR113's file holds a 720x480 tape picture shown as 1920x1080, the
  Technical Note's 35.4 px/deg was read up the ladder, and the object crosses the frame diagonally, so `run --graticule 35.4`
  printed 121°/s and a field of 54° where the picture supports about 103°/s and about 40° by 30°. The stretch -- how much
  wider than tall the file draws a pixel, and after a comma where it was read (`symbols`, `scene`, or one's own words) --
  now makes k the scale up the picture in square pixels (the angle marks' scale as read; a field of view over W / a), the scale
  across a k, the field of view both ways, and the turn rate from the track's own direction, hypot(v_x / a, v_y) / k; a width in
  the file's pixels is between p / a and p square ones, so the first line's distances for a bird, a balloon and a jet span both;
  the rate in the file's own pixels stays beside it (PR113's 142 px/frame is that number). The report's summary, ledger and
  bottom line and the window's card say the stretch and its source. Nothing moves on square pixels: a drawn 45° track on a
  picture stretched by 4/3 comes back at its rate exactly, one k reads it 1.18 times high, and a = 1 leaves every field
  as it was. The camera stage, which took a pixel aspect of its own, is handed `run`'s; the horizon step's k is in square
  pixels; the lens's term and a stretch together are refused. **Nothing measures the stretch yet**: the surveys read PR113's
  twice -- the display's rotating ladder draws 1.753 wide to tall (322 frames, 95 % 1.751-1.755) at 36.25 px/deg up the
  picture, and the scene under a real roll 1.29 (15 pairs, 95 % 1.24-1.38; known stretches come back within 2 %), the 4/3 of
  a 4:3 picture in 16:9 -- two stretches of two things, rebuilt to the digit this session; a reader held to a null for each
  route is an open row. Exercise 3 (`docs/exercises/03-pr113.md`) now gives the marks' scale and the stretch
  (`report CASE --graticule 36.25 --pixel-aspect "1.333,a 4:3 tape shown in 16:9"`) and quotes what the report then says;
  `tests/test_golden.py --exercises 03` runs one page. Tests: `test_the_pictures_stretch_known` (test_reduction),
  `drive_known_afterwards` (test_cli).
- **The speed band held to planted truth: the detector's memory is not the object's path** (`kinematics.MEMORY_FRAMES`,
  `_read_band`; `docs/method.md` §32 "The detector's memory"; the biology survey's B2 and the single-camera survey's F9,
  2026-11-01). Straight dots of known speed planted in real decoded frames of six PURSUE clips, encoded with each clip's own
  settings and found by the toolkit's centroid (111 tracks, 222 velocity components) showed the band's net velocity holding
  the truth within its stated ±1.96 errors 68 % of the time, where white jitter of the same size gave 96 % and the same
  errors shuffled in time 97 %: the detector's error has a memory of about two frames (lag-1 autocorrelation 0.38 -- the
  picture's blocks drag a centroid), REML gives it to the Matérn as a wander of 1-9 frames' range, and the net velocity,
  read on the latent path, then counts it as the object's own and states an error from the nugget alone; the wander's
  likelihood gain called 88 % of those straight dots "not constant". A coordinate whose fitted range is under
  MEMORY_FRAMES (10, and the wander's sill no larger than MEMORY_SILL_PX, 1.25 px) is now read as the line's: the GLS slope under the fitted covariance with the larger of its error
  and the ends', at every frame and in the net velocity; its change of velocity nil, so E12's bound speaks for it; its
  wander no evidence that the velocity changes (`dlnl_path`). On the planted dots held apart (PR077, PR055) the coverage
  is 94.3 % (calibration clips 93.2 %, all 93.6), and 9 % of the straight dots are "not constant". On 19 Galileo aircraft against
  ADS-B (33,609 frames at 60 fps, the truth in pixels with the lens inside it) the band's rate frame by frame held the
  truth 63.5 % of the time before and 95.4 % after (held-out aircraft 96.4 %): the shortfall was in bands under 0.15 px/s, where the model's smoothness and not the data set the width, so the band states no rate at a frame finer than RATE_FLOOR, 1/60 px a frame, added in quadrature (1 px/s at 60 fps: a floor, not a factor); on the planted dots at 30 fps the floor costs a little width (99.8 % frame by frame; 96.9 % without it, 97.7 before the change). The recorded tracks' wanders have
  ranges of 12 frames and up, so no reference case's band moves: the fields `memory`, `dlnl_path` and `rate_floor_px_per_s` are new, the per-frame sds carry the floor (visible only where a band was under 0.5 px/s wide at 30 fps: none of the 30 recorded), nothing else in them changes; the golden FLIR1 exit and fields tracks' y (the 2007 MPEG's field alternation, ranges of 5 frames with sills about 1 px) are read as the picture's, and PR051's drift (a 6-frame memory with a 14.6-px sill: the pointer stepping as a held picture catches up) is not, by the sill guard. Tests: `tests/test_reduction.py` (a drawn short-memory wander read as the line's and constant, its
  velocity held; a wander of the path's length untouched; K8, E1, E12 as before).
- **The speed along the path beside the net speed** (`kinematics.speed_band`'s `v_path_px_per_s`, `v_fast_px_per_s` with
  their errors, `path_said`; `report_qt.path`; `figures.speed_band`; `docs/method.md` §32, §36; the biology survey's T3).
  The report's "on average over the stretch" was the net displacement over the time, which on a path that doubles back
  is far under the speed along it (PR41: 0.8 against 40 px/s; over 1.5 times apart on 25 of 44 recorded tracks). From
  200 paths drawn from the band's posterior (seeded; the continuous-time speed of Noonan et al. 2019) the band now gives
  the speed along the path, the distance travelled over the time, with its error, and the fastest; where the speed
  changed, the stage's line, the summary's speed row, the bottom line, the window's card ("Along its path") and the
  figure name both speeds, "along its path" and "start to finish". `Reduction.upper_bound` takes the path speed where the
  speed changed (it took the net: PR077's object 1 ran near 150 px/s along a path whose net was 5.7); no reference case
  carries `--range-max`, so no reference bound moves; the farthest-range test's PR051 drift bound goes from 5.7 to 9.9 m/s on average (its path is 1.73 times its line start to finish), its fastest 32 m/s as before (`tests/test_reduction.py`, re-pinned with the reason). On drawn tracks the path speed's 95 % holds the drawn path's speed about nine times in ten
  and reads 1.00 of it (0.994 at the median of 24); the drawn fastest reads 1.025 times the kriged mean's fastest at the median on the 45 recorded tracks (1.069 at most), nearer the truth, which the kriged mean's reads low; on the planted straight dots the path speed reads 1.0000 of the truth and its 95 % holds it 94.9 %.
- **The speed in body lengths is not free of the camera's own motion** (`stages.platform_of`, `stages.kinematics(layers=)`;
  `kinematics.body_lengths_per_s`; `docs/method.md` §5; the biology survey's Part 3 §1). The row was said to need no k, no
  R and no field of view, which holds for the object's own motion; the image rate also holds the platform's, and a thing
  still in the air seen from a camera moving at v_own crosses at v_own sin φ / R over a size D / R, so the row reads
  v_own sin φ / D for it: a 1-m thing seen from an aircraft at 100 m/s scores up to 100 lengths a second standing still
  (PR135's "28.6 body-lengths/s" is 212 px/s over 7.4 px, the 212 px/s the paper reads as the aircraft's). The row now
  says it is the object's own only where the camera does not move through the air, and is NO POWER with the arithmetic
  where the camera's speed is given (`--own-ship`), where the layers step saw the background move across the picture, and
  where the picture behind the object held still on screen (a camera following it looks so, and the step cannot tell);
  the number stays in the fields with `platform` beside it. No reference case gives a size, so none changes.
- **`drift`'s refusal from the aircraft's own track reads the rays, not where the fit landed; too few readings and a
  model wind above its levels say so** (`drift.unfixed`, `path_off_line`, `range_bound`, `model_test`, `boot_kept`,
  `track_winds`; `docs/method.md` §34; the single-camera survey's F4, F5 and F6, 2026-11-01, fixed 2026-11-02). T1
  and T2 from `--platform --los` refused a path only where two bootstrap errors of its velocity were over 5 m/s, and on
  a cost flat along range -- a straight-flying aircraft -- that reads where the 28 starts landed: a landing beside the
  aircraft at 1-2 % of the true range gives a velocity nearly the aircraft's own with a small error in m/s, since the
  error scales with the range found, and it passed on 2 of 196 drawn straight flights at the default sigma (1.0 %) and
  2 of 30 at a tighter one (6.7 %), T2 then calling a body drifting with the wind a flier. Two gates now come before
  any number of the fit (Park et al. 2015, Result 2; Nardone, Lindgren & Gong 1984): the aircraft's path must leave a
  straight line at a steady velocity, in the fit's own coordinates, by more than twice its readings' a priori error
  (10 m; a straight flight's own rounding at an arcsecond leaves under 10 m, the path gate), and the Cramér-Rao bound
  on the logarithm of the range at the fit must be under 1 (the range known to better than a factor e). With them no
  drawn straight flight passes (NNN of NNN, the same trials; the rounding null and the turns in the session's notes);
  T1 and T2 read "cannot say" with the reason, and the old 5-m/s rule stays behind them as the rule that T2 cannot
  tell a drifter from a slow flier. An F test of an accelerating path over the straight one is reported (`model_p`)
  and not yet a refusal: Puerto Rico's lanterns give p = 0.054. The stage admitted 6 readings while its bootstrap
  fitted only resamples with 8 distinct ones, which 6 or 7 never give, and crashed on the empty sample (IndexError);
  8 readings kept 4.8 of 2,000. The least number of readings is now computed from the resamples kept (9: the first to
  keep the 20 the 5th and 95th percentiles need; `READINGS_MIN`, `BOOT_MIN`), fewer read "cannot say" saying how many
  are needed and why, and `fit_track` on fewer gives the covariance's errors instead of an error. A model wind file
  counted at any height (a file with only a 100-m level counted at 3,960 m, and T2 passed or failed on it); it now
  counts within its levels and, held beyond them, only within a factor of 4 of the object's height above the model's
  own ground, as an observed level does, the note naming the heights it covers, and T2 with no wind at the object's
  height says which files fall short. The known answers do not move: Puerto Rico's path leaves a line by 855 m, its
  bound is 0.0025, all 2,000 resamples are fitted, the same 14 winds count and T1, T2 pass as before; Yemen and Santa
  Barbara do not use the track route. Tests: `tests/test_drift.py` (a straight flight fixes nothing whatever the fit's
  error says, the survey's own phantom trial, the rounding null, a 30° turn; 5-8 readings; a 100-m file at 400 and
  3,960 m).
- **The checklist's camera row says Can't tell where the picture held still on screen** (`report.Case.checklist`;
  `docs/method.md` §38). It answered "Did the camera move while it filmed this?" with No wherever the layers step found
  the picture held still in nine of ten frame pairs, and Partly down to one in ten. That held-still share is the step's
  own no-power, not a still camera: a camera following the object over a sky with nothing to read and a camera held
  still over a slow scene both hold a match at zero, and the step cannot tell them apart -- which is why 0.4.1's first
  line says such an object moved "as the camera held it" and that its motion against the background is not measured.
  The row now agrees with that line: Can't tell, with why ("the picture behind the object held still on screen, which a
  camera following it over an empty sky and a still camera over a slow scene both give, so whether the camera moved is
  not measured"; where some pairs moved, how many), wherever the step's no-power holds (above half the pairs); Yes where
  the background moved across the picture; Partly where it held in half the pairs or fewer. It never answers No, since
  the step has no reading that tells a scene that held from a following camera over nothing. On the reference case files
  the row moves on 25 of 31 objects in ten of the fourteen files (PR135's six birds among them, from No; PR44 and PR097's
  flock from Partly); PR144, PR149 and PR43 keep Yes, PR113 Partly. No number changes.

**ROADMAP:** no row of its own (a 0.4.1 defect found 2026-11-02); if the coordinator wants one: "done 0.4.2".

**Decisions for Jacob.**
1. The new words on the card's camera row (above). My recommendation: as written; they repeat the first line's reason.
2. The "moves" row still answers **Yes** to "Does the object move against the background?" with "about 103 pixels a
   second across the picture, which held still" where the camera's row now says Can't tell. The number is the object's
   motion in the picture, as the camera held it, and the first line says its motion against the background is not
   measured. Candidates: (a) leave it (0.4.1's choice, the pin says so); (b) Yes with "across the picture, as the camera
   held it" (the first line's words); (c) Can't tell, "it moves about 103 pixels a second across the picture, but the
   picture behind it held still on screen, so its motion against the background is not measured" (the same shape as the
   camera-moved case). I recommend (c) for consistency with the question asked, but did not build it: it changes PR135's
   answer on a row the brief did not name, and the words are Jacob's.
- **`mcdonald streak` no longer calls a flicker inside the frame; it reports the beads as a reading and says why**
  (`streak.measure`, `NOISE_ALONE`, `STEADY_PASS`; `docs/method.md` §30; the single-camera survey's D4 of 2026-11-01,
  F2). The stage searched a fast object's dash for beads -- a flicker far above the frame rate -- and called the peak of
  the dash line's power over the lines beside it a flicker under a false alarm of 1e-3. Measured on steady dashes drawn
  with no flicker, that test passed 7-9 % with no codec and, through x264, 29-52 % on real PURSUE frames and 80-98 % on
  a flat sky (CRF 18-28; the survey's 7.5 %, 28-47 % and 77-100 %): a codec flattens the lines beside a dash to nothing
  and textures the dash, so a steady dash reaches any ratio a flicker does (13 to 1,500 times through CRF 23). The
  brief's remedies were built and measured: the spectra are now summed in hertz, each dash's by its own speed, which is
  right and stays; the band's top moved off the blur's roll-off changed nothing (the passes follow the edge); and a null
  drawn in the clip -- eight steady dashes beside the object through the clip's own encoder -- left 91-97 % of steady
  dashes passing on a flat sky, because a second encode of decoded frames at the first stream's bit rate runs at a far
  lower quantizer and draws clean dashes (the first encoder's operating point is not in its output). So the report now
  gives the beads' spacing, rate and power over the lines beside them with the chance noise alone would give it, says
  that is a reading and not a flicker found, and says under no power that a flicker inside the frame is not decided,
  with the measured shares. PR43: at its scene's blur no light curve and no beads read, before and after; at an assumed
  2 px "none" before (2.6 times, 0.08) and "nothing stands out" after, the same numbers. Tests: `tests/test_streak.py`
  (steady dashes through x264 reach the old test's 1e-3 on most and the stage calls none; the blink is read at its rate).

## 0.4.1 (2026-11-01; pushed with 0.4.3 on 2026-11-07, no tag of its own)

A checklist of the tests under the conclusion, the parallax ladder's still row after N. Long's revision, and a phone's video running with the report saying whose motion a rate is. The last is from a witness's iPhone clip sent to the maintainer (clip W; the uap repository's `analysis/methods/mcdonald_phone_video_scope.md`, its WP0, WP3's report line and WP8), and an agent's tester feedback on it of 2026-10-28; and `drift`'s Test 4b with its error and reach from the track's own speed band (merged from `drift-band`, 2026-11-02).

- **`drift`'s T4b reads the remains' fall from the track's own speed band** (`drift.fall`, `drift.test_wreck`;
  `docs/method.md` §34; from the Yemen case's band study, 2026-11-02). The remains' screen-down acceleration was a
  quadratic in time with a moving-block bootstrap error (blocks of 15 frames), and the reach -- the size under which a
  falling wreck of every body is excluded -- g cos δ over a + 3σ. The 0.4.0 speed band on the Yemen remains found a
  wander with a range of 0.55-0.75 s, longer than the 0.5-s blocks, so the bootstrap's error was too small: the band
  reads -0.17 ± 0.14 L/s² down the screen against the quadratic's -0.08 ± 0.06 (2.4 times the error), and its 95 %
  bound on a steady change of speed it could have missed, 0.45 L/s² either way, puts the honest reach at 16.5 m
  ("about 17 m"), not 75. `fall` now returns the band's acceleration, its sigma, that bound, the wander's range, the
  nugget and the backtest's light beside the bootstrap's numbers (the bootstrap's draws are unchanged, so a figure
  script that reproduces them still does); `test_wreck` takes the band and sets the reach by its bound where it gives
  one (`reach_by`), by a + 3σ where the band saw the change or the track has none, and its reading gives both
  accelerations and the bound in plain words. The pass threshold is 10 m (`WRECK_MIN_M`, was 20): the test asks
  whether the remains sink steadily, and a 16-m reach excludes every drone and every bird there is; the fail rule keeps
  its 20-m constant apart (`WRECK_FAIL_M`: the remains accelerate down at half a 20-m body's fall or more, three errors
  clear) and is tried first, so that a measured fall is never called a steady sink (a 20-m body's fall measured to
  0.05 L/s² reaches 14 m and would otherwise pass). T4a reads the pieces' speeds against the remains from the
  difference tracks' bands too (`pieces_band_L_per_s`: 0.79 and 0.62 L/s on Yemen against the lines' 0.82 and 0.68);
  its rule stays on the lines'. The Yemen known answer: T1, T2, T3 and T4a unchanged to the digit, every test passing,
  T4b now "no falling wreck of any body smaller than about 17 m"; the synthetic 5-m wreck still fails and the steady
  sink passes. Tests: `tests/test_drift.py` (a drawn track with a slow wander, whose band's bound outreaches three of
  the bootstrap's errors; the thresholds; the known answers' new numbers).

- **The checklist under the conclusion** (`report.Case.checklist`; a tester's ask, 2026-11-01: a report "that even an
  undergraduate student can understand"). Under the conclusion's sentence the report now has a table of the tests it
  rests on, each a question in plain words -- did the camera move, does the object move against the background, does it
  fly straight at a steady speed, is it coming closer, does its brightness beat as a wingbeat would, could something else
  beat like that, does it flash like an aircraft's light, is it one thing, does anything move with it, was it added to the
  video, can a real speed be worked out, did a person pick it out and check the track -- answered in a word (Yes, No,
  Partly, Can't tell, Not yet) with why in a line. A test that could not decide answers "Can't tell", never "No"; a row's
  stage that did not run has no row; a bend or a change of speed seen on a camera that moved says so. The paragraph of
  reasoning is folded under the table (on the page, in the PDF and on GitHub), not gone. The window's report card has the
  same rows, the answer in a word and why in the tooltip, above the numbers; `mcdonald run --json` carries them as
  `results.checklist`. The rows are read from the stages' fields, so a case file from an earlier version gets its
  checklist when its report is opened or written again.
- **The parallax ladder's still row gives the least speed an object needs of its own** (`kinematics.parallax_ladder`,
  `closest`; `--ground-speed` with `--own-ship`). With the aircraft's heading and the ground motion's bearing, a still
  object fits only where the ground motion runs exactly against the heading; where it does not, the row gave the k that
  made |v_G + (k - 1) v_A| smallest and that number as the speed still needed, which is k times a speed: on PR043 with
  N. Long's homography (ground point 2350 m/s toward 69.6 deg, aircraft 76.4 m/s on 272.7 deg at 1611 m) it printed
  922.9 m/s. It now gives the least |v_G + (k - 1) v_A| / k and where: 29.1 m/s of its own, 1564 m up. Where the ground
  moves the aircraft's way and faster than it (PR023 on the same table), there is no nearest height: the speed needed
  falls toward the aircraft's own the nearer its height, and the line says so. The ladder's other rows were right and
  agree with Long's revised paper (2026-11-01): 30 m/s at 1559-1568 m, Mach 1 at 1338 m, Mach 5 at 432 m, where his
  figure has a bird above 1560 m, 1340 m and 434 m. No reference case file carries a ladder, so none changes.
- **The parallax ladder takes the aircraft's climb** (`--own-ship SPEED,HEADING,ALTITUDE,CLIMB` with the new
  `--line-of-sight BEARING,DEPRESSION`, on `run`, `kinematics`, `report CASE` and the Measure form). A ray through a
  thing at a fixed height sweeps the ground as the aircraft climbs or descends, as if the aircraft moved
  climb / tan(depression) faster along the line of sight; the ladder now takes the aircraft's speed with that added,
  says so, and says why where it cannot (no line of sight, or no directions). A still thing simulated under PR043's
  descending camera is found still and at its height within 2 m, where the level ladder put it 53 m too low looking
  ahead or made it move 12.7 m/s looking aside. On PR043 itself, with Long's descent (5.01 m/s), his slant range for
  the depression (17.9 deg) and the video's own north pointer for the bearing (270 deg), the least speed of its own is
  24.0 m/s at 1573 m, where his figure's curve ends at 23.5 m/s at 1570 m and the level ladder stops at 29.1; and his
  cut-off's speed (658.5 m/s) comes at 1133 m, where his text has 1132 (level: 1126).
- **A clip coded on its side opens upright** (`clip.probe`, `clip.rotation`, `clip.turned_on_its_side`). A phone held
  upright codes its frames on their side and writes a display matrix beside them; ffmpeg turns them as it decodes, but
  `probe` took the coded size, so W and H were each other's: `layers`, `tether` and `symbology` broke on the shapes,
  the track sheet was laid out on its side with its ring in the sea, and `--fov` was spread over 1920 px in place of
  1080 -- a silent 1.78x in every angle. The size is now the decoded frames' (a swap within a degree of 90 or 270, as
  ffmpeg's autorotate transposes), with `coded_width`, `coded_height` and `rotation` kept for the record; the player
  and the window follow. The test draws the same frames upright and on their side, both ways round, with the matrix
  set on a stream copy (`-display_rotation`; a re-encode drops it), and holds the frames, the linked track, the
  player's pipe and a click in the window to the upright twin.
- **`integrity` reads a stream with no codec name** (an iPhone's `mebx` timed-metadata tracks, a timecode track):
  `container_report` names it by its tag and records the rotation and the coded size. It crashed on it, and under
  `run` every iPhone clip lost the integrity test as "no power".
- **A rate over a picture that held still is the camera's hold** (`report.Case.behind_held_still`). Where the layers
  step says the scene held still on screen -- its own no-power: a camera following the object over a sky with nothing
  to read, and a camera held still over a slow scene, both look so, and the step cannot tell them apart -- the first
  line said "the object moved about 0° a second in the image" and "against the background", while the object moved
  98 px/s against the clouds. It now gives the rate in the picture as the camera held it, says that its motion
  against the background is not measured, builds no speed across the line of sight on it, and gives a rate under a
  degree to its figures (`_deg`); the bottom line says the same of the layers' number. Ten of the fourteen reference
  cases carry that no-power: their first lines change in wording and in no number, and the PR44 and PR135 exercise
  pages quote the new clause.
- **`run` pages its track sheet** (`tracksheet.paged`): ten columns and at most eight rows a page, so each page can be
  checked on one screen at full size ("an 11520 x 4254 JPEG can't be checked on one screen"); the verify step names
  the pages and its Reproduce line carries `--cols 10 --pages N`. The command line's own `tracksheet` keeps its
  30-column sheet and the window its own layout.
- **`symbology` asks first whether there is any overlay**: with the survey's static masks under 0.1 % of the picture
  drawn (`OVERLAY_MIN`; a burned-in display is a few percent) it says "no overlay" as no power and reads no frame for
  a pointer, where it had fitted one 646 px from the boresight to whatever was warm; the command samples a dozen
  frames to ask.
- **The other things a size is held against** (`figures.BANDS`): a party balloon or a small drone (0.3-1 m), a
  balloon cluster (2-5 m) and a tethered aerostat (5-20 m), in size order between the bird's band, the weather
  balloon and the fighter jet, in the headline's "what it is depends on how far away it is", in the kind a measured
  size is near, and on the size-and-speed figure. PR113's exercise line changes by those clauses.
- **`audio --platform aircraft|boat|car|hand`**: on a boat or in a car a steady series is read first as the platform's
  own engine, a four-stroke's firing rate cylinders x rpm / 120 (`engine_speeds`: 33.76 Hz is 4 cylinders at 1013
  rpm, 6 at 675, 8 at 506), a 400-Hz supply as an inverter's or a generator's, which is no clock, and no airframe is
  matched on its blade-pass alone; an airframe's second tone names it whatever the platform. The default is an
  aircraft for a catalog record and otherwise not given, when both readings are named. A boat's diesel had been read
  as "a propeller" and its supply as "an aircraft's 400-Hz power" with "tape-transport sidebands".
- **`docs/agents.md` says how to write what was found**: in the words of the person who asked for a report an
  undergraduate could read, the short answer first and every symbol said in words.

## 0.4.0 (2026-11-01)

ROADMAP 0.4, the first session (2026-10-27): finishing k from the camera's own motion, PR051 as a known answer, and
four bounds on range or the exposure that need no motion.

- **`zoom` finds a zoom with no blank over streaming ground** (method §17; from PR062 in the metallic-orb class study,
  2026-10-28). Frames where the whole picture changes at once (1.8 times the usual change or more,
  `zoom.change_spikes`) are candidates beside the level's and contrast's steps; the number fitted grows with the clip
  (24, or 12 a minute); and frames given with `--events` are always fitted (they went through the same cut by size). On
  PR062 the first pass missed all three zooms in, and its chain put two minutes at twice the field; now all six are
  found with nothing given.
- **`symbology` fits the circle the pointer draws** (method, `mcdonald symbology`; from PR062, 2026-10-28). An MTS-B's
  "N" need not circle the reticle: PR062's circles a point 8.6 px off it, and the stage called its frames mislocated
  and read its angles 3 degrees off. Where the glyph sweeps 60 degrees or more its circle is fitted, glyphs off it
  dropped, and the angles read about its centre; `--pointer-centre X,Y` carries a centre to a clip of the same display
  whose pointer sweeps too little.
- **`focus` reads a dark object's edge** (method §28, the ideas bank's MEO11 and the near-thing test of V5; from the
  metallic-orb class study, 2026-10-28). A dark object wider than its points, or clipped at black, was refused ("its
  sharpness bounds nothing"); its edge is now fitted with an exact blurred disc, across its motion, the clipped core
  left out, and bounds the defocus disc two ways (assuming nothing of the camera's blur; assuming the points'), each
  divided by the square root of how far its core reaches toward black, so that a small thing far out of focus -- a
  faint disc with a sharp edge -- cannot pass as in focus. `--ground-scale M_PER_PX` gives r/R >= 1 / (1 + b s / A)
  with no k. A bright object wider than a point still gets no bound, and says why. Checked on rendered frames and on
  the Middle East Object's stare (sigma 1.27 px against the hand fit's 1.30-1.42). With no points in the scene (ground
  streaming past smears them all) the edge is read all the same and the bound assuming nothing given.
- **A zoom with no blank** (`mcdonald zoom`; `docs/method.md` §17). An electronic zoom, and the ATFLIR's, steps the
  picture's level or contrast instead of blanking it: those steps (`events.picture_steps`, now shared with `mcdonald
  events`, and `zoom --events CSV`) are fitted as a burst is, and one the fit measures is a boundary of the zoom states
  (`kind` "picture"); one it does not is kept apart, the scale taken to hold across it. PR051's leak (an MTS-B going
  from 2X to ULTN with no blank) measures x0.498 against its data bar's x1/1.999.
- **A zoom fit's window variance in float64** (`forensics._zoom_score`). Over a frame flat in part (a title card, a
  black bar) the float32 sums left rounding in place of the variance: a card "matched" a scene at ZNCC 1551 on PR051's
  upload, and a replay came out a step of x4.165. A window with no fine detail is now no match.
- **A marginal zoom fit confirmed by pairs further out** (`zoom.confirm`). A fit that lacks only its lead over the best
  scale a quarter or more away is fitted again from the pairs 1-3 frames further out, and is a step where two of them
  pass every rule on their own, within 3 % of it and of each other. AARO's Puerto Rico switch at 142.6 s (x1/3 by its
  readout) is now a step; PR27's 89-s haze, which fits x3.127 from every pair to the digit, stays unknown.
- **A strong zoom fit leads a weak rival** (`forensics.ZOOM_STRONG`, `ZOOM_ZNCC_LEAD`): a fit at ZNCC 0.5 or more leads
  a rival that matches at under half its ZNCC, whatever their prominences (PR144's x5.8 at 0.85 against x2.8 at 0.35).
- **`integrity` fits the zoom across each transient with `zoom_fit`** (the maintainer's decision, 2026-10-27), as
  `mcdonald zoom` fits a burst, in place of `zoom_ratio`, which looked within 60 px of the boresight and read x1.0 at
  every switch of the Puerto Rico clip. Its report and record now say step x s, no change of scale, or not measured and
  why: integrity's records change, the reference case files' among them when they are next remade.
- **`camera` reads `zoom`** (`camera --zoom JSON`, and `run`'s camera stage where a `<tag>_zoom.json` is in the case's
  folder or the whole video's): the steps the picture measured inside a track are taken out of it at the imagery's
  ratio and checked on the object's size; bursts with no measured step are the camera's events.
- **`slew --hold-rate`**: the platform's share of the pointer's turn, known from its own motion (a ground point's
  bearing rate, v_perp / R), taken out of the pointer, so a steady pan gives k on a moving platform too (it is otherwise
  the hold's twin). PR051's NAR stretch, whose k the data bar gives (2230 px/deg), still gives only a floor (1087): its
  scene moves in jumps and most pairs are held.
- **`slew`**: one row a zoom state where a "no step" burst joins two stretches (their windows had been counted twice),
  its figure one row a state under a row for the clip (PR27's was 64 inches tall), and a zoom state shorter than half
  a second no longer stops it (PR40's, five frames).
- **`mcdonald horizon`** (§27): the sea's horizon as a ruler. From a point on the horizon the line is found and followed
  along the track; with k and the camera's height, a thing seen against the sea below it is nearer than where its line
  of sight meets the sea, and a thing above it at least as high as that line's lowest point, each at the conservative
  corner of its band (refraction 0 to 0.25 among it).
- **`mcdonald focus`** (§28): sharp means far. An object as sharp as the scene's own points, with the sensor focused far,
  is at least D / (the defocus disc it could hide) away; with no pupil given, the optics' diffraction bounds D.
- **`mcdonald haze`** (§29): the air as a ruler. A dark object's contrast against its sky, in linear light (BT.709),
  bounds its range with the reported visibility or something dark at a known range in the frame (Koschmieder; good to
  a factor of about four, as Hartmann found).
- **`mcdonald streak`** (§30): the dash a fast object draws in one frame, read along the track: the exposure, and a
  flicker far above the frame rate as beads along the dash, tested as an F ratio against the lines beside it.
- **The four unknowns** (the second session, 2026-10-28; ROADMAP 0.4, objective 6, as a first form): every report has a
  table, after the summary of variables, of k, R, θ and v_own -- constrained, assumed (a field of view with no source),
  bounded or missing, by which route, and the datum a release could give that would close each -- in its JSON too
  (`ledger`). `horizon`, `focus`, `haze` and `slew` take `--case CASE_JSON`, which records their measurement in a case
  and writes its report again: a ceiling on R from the horizon or the haze, a floor from focus, slew's c (a floor on k).
- **`layers`: a picture that repeats and catches up** (the maintainer's choice, 2026-10-28; `docs/method.md` §3). A
  pair held still inside a hold of a repeated picture was measured again over a second and took the second's mean
  rate, counting the catch-up steps twice; where a window's held pairs and catch-ups alternate (four switches or more,
  catch-ups 12 px or more over k frames), a held pair whose own field agrees on zero is unmoved: zero, not measured
  again (`layers.repeating`, how `UNMOVED`, `held_still.unmoved_share`). And a pair called held whose own field, zero
  allowed, agrees on a shift past the zero zone keeps it (`held_but_moved`): a streaky scene moving along its streaks
  keeps its same-place correlation high. PR135's island is the same to the byte; on PR051's upload (`--k 2 --step 2`)
  12 % of pairs reach a consensus (5 % before), the rest short of templates. `layers`' cached templates are measured
  again once (the cache's name has the rule in it).
- **A tinted grey picture is not masked by its tint** (the fourth session, 2026-10-28; `forensics.static_masks`:
  `tinted`, `TINT_FIFTH`, `TINT_SHARE`; method §3). A colour cast that follows the picture's own brightness (most of
  the brightest fifth of the sampled frames carries it) is the picture's tint, not coloured symbology, and neither
  the static chroma mask nor each frame's own takes it; the static-and-sharp mask for white symbology stays. PR051's
  upload: 46-54 DN of chroma on the terrain's bright band, 18.7 % of the frame, under the fifth that calls a clip
  colour; the masks had taken half the picture and `layers` kept 29 templates of 85 a pair.
- **The field with zero left out is read first, from the one search** (the fourth session; `forensics.shift_field`
  `zeros=`, `shift_field_auto`, `moved`; `layers.second_pass`). A same-position ZNCC of 0.9 or more no longer says
  "held still" by itself: on terrain streaked along its own motion that score stays above 0.9 through a step of 15-35
  px, and the field read with zero allowed split between the streaks matched on themselves at zero and the step (a
  group of 7 px for a step of 18, or zero winning). Both fields come from one correlation now, and the one with zero
  left out is taken wherever a fifth of its templates are sure or it has a consensus; a held picture keeps a handful
  of templates there (the peaks sit on the zone's rim) and falls back to zero allowed as before.
- **The vote along the streaks** (the fourth session; `forensics.consensus`, `VOTE_LEAD`, `VOTE_FLOOR_PX`; method
  §31). Where a pair has fewer than three templates sure both ways, every template's peak is a vote for a place --
  the ridge templates at their own place along their streaks -- and the largest cluster is the group where it leads
  every other cluster a ridge's length away by two sigmas of a split vote; its error along the ridge is at least the
  votes' own scatter. PR051's catch-up steps of 70-140 px (0-2 sharp templates, 63 ridged) lead by 2.0-3.4 sigma; a
  hold read with zero left out forms no cluster; drawn streaks vote as one, and a vote split 13 px apart is none.
  With the three together every pair of PR051's 4.5-13.5 s has a consensus (two steps bridged where 126 were) and
  the chain runs whole at 0.91-0.93 of the data bar's path (`test_golden` now holds it through 13.5 s); PR135's
  layers are the same to the bit.
- **A hold is unmoved inside the zero zone, with nearly every template agreeing** (the fourth session;
  `layers.AT_ZERO` 4 px, `REPEAT_SHARE` 0.8). A repeated capture of one picture lands 0.3-1.9 px from the last
  (PR051), and at 0.5 px half of its holds were measured again over a second and lost; a catch-up whose match
  failed is matched at zero by a few templates only (16 of 79) and is not a hold.
- **Each template's own error, and a template sure only across its streaks** (the third session, 2026-10-28; ROADMAP
  0.4's K9; `docs/method.md` §31). Every template of `forensics.shift_field` carries the error its correlation peak
  gives (the peak's curvature, calibrated on drawn textures, 3.5 times the least-squares value in sigma with a 0.02-px
  floor), kept as its information matrix; one whose runner-up is within the gap of its peak is sure only across the line
  to it, and in a pair's consensus counts as a member across its ridge while fixing nothing along it. The consensus is
  the group's mean weighed by each member's information, scaled down to the members' own scatter and robust to one far
  out, with a covariance: `layers` writes each pair's sigma to its CSV (`err_x_px`, `err_y_px`) and reports the
  pairs' median (`shift_error_px`); `slew`'s chain weighs each step's pairs by it and carries the path's own error
  (`scene_path_err_px` in each window); `comotion`'s annulus takes the same mean. A pair needs eight members as
  before, three of them sure both ways. `layers`' cached templates are measured again once.
- **`tools/pointer_sweep.py`** (and `.sbatch`): the k-from-slew sweep with zoom states over any list of clips, in place
  of the research repository's `pointer_slew_states.py`, with a summary of the measured steps, the states and the
  c-ratio checks.
- Reference data: `pursue/DOD_111719715.mp4` (PR051) and `pr051/` (its two unredacted copies, watermarked, a local
  reference not to be redistributed, and the data bar read by eye).
- Tests: `test_horizon`, `test_focus`, `test_haze` and `test_streak`, new; `test_zoom` (a zoom with no blank end to end,
  a frame flat in part, the confirmation rule), `test_camera` (the picture's zoom in a track) and `test_slew` (the
  figure, a five-frame state) added to.
- **The released-track null against the scene** (`camera --scene LAYERS_CSV`, `--pixel-aspect`; the fifth session,
  2026-10-28; `docs/method.md` §20). Where no readout gives the camera's rate but the ground is in the picture, the
  track is taken relative to the scene's path (a `layers` CSV over the same frames), the camera's rate before the
  release is the scene's drift through the picture while it held the object, and the comparison needs no readout and
  no scale. The null now compares every stretch after the release, names the first, and reads the departure as a
  whole (a line from the release to the track's end or its first jump of more than twice the object's width), and
  says whether the camera moved at all after it let go. PR051 (the MTS-B's "instant acceleration", a golden check):
  the ground held still while the gate held the object, the object then crossed the ground at 0.0079 deg/s for 1.8 s
  and became a dash at 0.11 deg/s with the camera unmoved at either, so the release explains neither.

- **The speed band** (the sixth session, 2026-10-28; ROADMAP 0.4, K1 and K8; `docs/method.md` §32). The rate along
  the track with an error from the track's own covariance (`kriging.py`: a line, a Matérn-3/2 wander and a nugget,
  fitted by REML; `kinematics.speed_band`): the average velocity over the stretch with an honest error, the rate at
  every frame with its band, the velocity's change over the stretch as a number with its sigma, and whether the
  velocity changes at all as a likelihood ratio against a line with white jitter. A track that is not uniform is
  described -- the speed ran from so much to so much, this on average -- instead of refused; the line's rate and its
  `uniform` flag are unchanged. The nugget says how well the detector holds the object (0.1-1.5 px on the recorded
  tracks), and the band is tighter than the scatter of single pairs of frames by two to nine times. The rate frame by frame is written
  to `<tag>_speed.csv` with its figure `<tag>_speed.png` among the report's; `mcdonald kinematics` takes `--out`.
  Held on tracks drawn from the fitted covariance (`kinematics.simulate_track`): the band's coverage, no false
  alarm on a line with jitter, a planted acceleration seen; and on the vendored recorded tracks against the kriging
  survey's anchor, PR43's streak among them (12 to 31 px/frame where the Note reads 7 to 33).

- **What survives the missing variables** (the same session; ROADMAP 0.4, objective 3; `docs/method.md` §33). Facts of
  the track that need no range, field of view or platform speed, in the summary's rows and a paragraph of the bottom
  line: the projective constant-velocity test (`projective.fit`: a straight image track whose distance from its
  vanishing point goes as 1/(t_z - t) -- passes closing or receding with the time to go T and the speed R / T, passes
  with no closing seen, or fails; with k the aspect angle at the last frame; PR43 passes, T = 0.91 s, 35° at a 65.6°
  field), the turn radius in body widths (`projective.turn`: did not turn, a hair off straight, or a turn, on the scale
  of a quadcopter's 15, a pigeon's 33, an airliner's 60; PR43 about 1,900), the smear number, tau from looming or the
  light curve with the aspect angle from it (`kinematics.looming_fit`, `tau_from_light_curve`, `aspect_from_tau`; held
  on rendered scenes, not yet fed by a stage), the admissible region in (R, Rdot) (`kinematics.admissible_region`,
  `Case.admissible`, `<tag>_admissible.png`: the ranges the stages bound, a speed cap, the size through k, tau's line,
  sampled evenly for the speed, aspect and size the clip allows), and the time-distance diagram as the speed figure's
  lower panel.

- **The two in the window, in plain words** (the seventh session, 2026-10-28). The report's card has a row under the
  speed, "Along the track": steady within its band, or the least to the most it ran at (PR43: 11.6 to 31.4 px/frame).
  The rows of what survives the missing variables say it plainly: Turn (did not turn, a hair off straight, or its path
  bends with the radius in widths), Straight and steady (fits, coming closer or going away; fits, no closing seen; or
  does not fit), Moves in a frame (in its own widths). Every row of the card shows how it was found when the pointer
  is held over it, and a short value no longer wraps. Help -> Getting started says what the three rows are, and the
  Measure panel's jewel for the speed step says it measures them.

- **tau from a stage** (the same session; ROADMAP 0.4, I6; `docs/method.md` §33). The flicker stage reads the
  object's size and the level of the ring about it on every frame beside its brightness (`<tag>_flicker.csv`: "object
  size", "object level") and gives them to `kinematics.tau_of`: the time to contact from a size that grows (or shrinks)
  as a straight approach draws it -- the looming law with the blur's reach as an offset (without it a disc closing at
  2.0 s read 3.3), the size read on most of the frames it was tried on, slips to a neighbour dropped, a trend four of
  its sigmas from none (widened for the size's own wander), tau placed to 30 %. Into the case: a summary row, the
  aspect angle from tau and the rate at the last frame (the ledger's theta constrained with no range), tau's line
  through the admissible region, the bottom line's sentence beside the path's own crossing time, and the card's "Time
  to the camera". A point's light curve, with the gain taken out by its ring, is said only as what it would give if
  the change were the range's. Held on rendered approaches through the stage (closing 1.95 ± 0.13 s for 2.03, the
  aspect 6° for 6.1°; receding; a size that holds; a point) and on the 31 objects of the reference case files, none of
  which claims a tau. `looming_fit` fits the offset by default (`offset=False` for the plain law) and refines t_z
  between its grid points.
- **The four unknowns on the report's card** (the eighth session, 2026-10-29; ROADMAP 0.4, objective 6). On every card
  with a speed in the picture, Scale, Range, Aspect and Camera's speed are shown whether or not they were found: the
  value (with ", assumed" where it rests on a guessed field of view), a bound ("2.5 km to 57 km", "at most 1.2 km"), or
  "not known", written quietly; the pointer over each says how it was found, or why not, and what would give it -- the
  report's table of the four unknowns, in the card.
- **The range from a reference's range ratio** (the same session; ROADMAP 0.4, objective 5). A thing of known length
  in the picture is a range of its own, L k / l; with k and the range ratio given, the object's range is that times
  the ratio (`Case.ranged`): in the summary, the four unknowns (as assumed as k is) and the admissible region's
  bounds. Beside such a reference the object's size needs no k (S = p (R_obj / R_ref) L / l). Without the ratio, or
  without k, the range's row says what the reference would give; k's row no longer suggests a reference gives k.
- **`horizon` and `haze` are steps of `run`** (the same session; ROADMAP 0.4, objectives 2 and 6). `run --height
  7000ft` with a point on the sea's horizon (`--horizon FRAME,X,Y`, or a horizon mark in the marks) does `mcdonald
  horizon`; `run --visibility 20km` or `--haze-reference FRAME,X,Y,METERS` does `mcdonald haze` -- each its command's
  own call with its command's own k, the command recorded, the bound in the four unknowns and the admissible region.
  The window's Measure form has the four rows ("Provide additional information about this video"), and a jewel for
  each step that will run. Neither runs, nor is planned, without what it needs (as co-motion without its D).
  `focus` is not a step yet: it is being reworked on another branch.
- **Asked in plain words too: the camera's height, the sea's horizon, how far one could see** (the same session, Jacob's
  choice). "Do you know anything else about this video?" -- on the segment step and in the report card -- asks "How high
  was the camera over the sea?" (meters or feet), "Where is the sea's horizon?" (a click on the video: the frame on the
  screen and the point, on either player) and "How far could you see that day?" (kilometers or miles). The one press
  uses them; on the card, "Work out the speed" does the horizon's and the haze's steps on the track already followed
  (`stages.LATER`, `add_known`; `mcdonald report CASE --height 2000m --horizon N,X,Y --visibility 12mi`), to the
  numbers `run` gives. Kept for the video, and shown in the Measure form. `--visibility` takes miles (`12mi`).
- **`focus` is a step of `run` too, started by the camera's band** (the same session, Jacob's choice, after the
  `metallic-orbs` branch with focus's edge reading was merged). `run --band visible|nir|swir|mwir|lwir` (with
  `--pupil`, `--focus-at`, `--ground-scale`) does `mcdonald focus` on the track -- its own call, its own k, the
  object's polarity -- and its floor is the range's among the four unknowns. Not on every case with a scale: the floor
  rests on the camera being focused far, and only the band says someone is thinking about the optics. The plain form
  asks it too: "What kind of camera was it?" (daylight, near infrared, short-wave infrared, heat (mid-wave), heat
  (long-wave)); on the card, and with `mcdonald report CASE --band`, it is done on the track already followed.
- **The card's words, as Jacob chose them** (the same session): the four unknowns say "unknown" (not "not known"), "To
  find it: ..." under the pointer, and ", a guess" for a field of view given without a source; the straight-line row
  says "fits, closing on the camera" or "fits, receding", the report's own words (and "Time to the camera", "... s
  ago, receding"). The report's table of the four unknowns keeps its words.
- **A track with no bend at all is said, not a crash** (the same session; `projective.said`, the summary's turn row). A
  drawn track dead straight left the turn's 95 % bound empty, and the kinematics stage raised on it: now "no bend at
  all: it did not turn".
- **`streak` reads the exposure through the blur exactly, and the blur off the scene** (the same session; `docs/method.md`
  §30). A dash's length at half its peak is the motion during the exposure once the dash is a couple of blurs long (its
  ends are the motion's), not the motion and a blur: subtracting the blur whole read every dash short (a half-frame
  shutter as 0.46 of a frame at 51 px a frame, 0.34 at 20 px through a 3.5-px blur). `streak.motion_px` takes the blur
  back exactly. The blur is read off the scene's compact points by default (`forensics.point_blur`, as `focus` reads it;
  `--blur` gives it; 2 px, said, where the scene has too few). PR43: its points read 3.6 px; its dash 15.6 ms, 0.47 of a
  frame (11.5 before), and under three of its blurs, so no light curve -- the "no beads" read at 2 px does not stand.
- **The projective test is held to the track's own jitter** (the ninth session, 2026-10-29; ROADMAP 0.4, objective 3, the
  pure-mathematics survey's M1; `docs/method.md` §33). Its three models were compared only with one another, which says
  which is least wrong, not whether any is right: PR077's object, looping through 705° in ten seconds, passed "no closing
  seen", and PR135's members, carrying the camera's slew, passed "receding" ("fits, receding" on the card). The model
  chosen is now held to the track's own jitter (the larger of the speed band's nugget and the nugget of its covariance
  fitted to the model's residual) and fits only within four times it; otherwise the track "describes its trend to N
  px" (the card: "roughly, to within N pixels", in Jacob's words), and no time to the camera's plane, speed over range or aspect is given. Of the 25
  recorded tracks that passed, 24 now describe their trend (4.6 to 234 times their jitter); PR43 fits (1.0). On drawn
  tracks at constant velocity the check calls at most 5 % of them trend-only, none with white jitter. Every report
  with a passing track changes.
- **"No closing seen" is a bound** (the same session; the survey's M5; §33). The speed band's change of speed along the
  track bounds how fast the depth could have changed under the projective model: "if it flew straight at a steady
  speed, its depth changed by less than X % a second ... at least T s from the camera's plane", in place of "the track
  says nothing of how its range changed" (`projective.depth_bound`; its error floored by a free quadratic's, since a band
  that fits no wander reads the velocity as unchanging to within nothing). On a track that fits it bounds the ledger's
  θ with k and cuts the admissible region to a wedge (`admissible_region(rate_max=)`); on one that describes its trend it
  is said as a condition. PR23's object: under 1.6 % a second; PR149's contact: under 4.6 %. The band records its change
  of velocity by axis (`dv_xy`, `dv_err_xy`).
- **t_z's error is the track's own covariance's** (the eleventh session, 2026-10-30; the survey's M5, its other half;
  §33). Where the projective test fits, t_z's band came from a residual bootstrap, which resamples the points as if
  each were drawn alone: on drawn approaches whose centroid drifts for a few frames its 16-84 % held the truth 39 % of
  the time and its 2.5-97.5 % 70 %. Now the residual's covariance (a line, a Matérn wander and a nugget, REML, as the
  speed band fits a track) is carried through the fit's least squares (`projective.tz_err`, the sandwich; new field
  `t_z_err`, the band t_z within one of it): 68-76 % and 91-98 % on every drawn case. The depth bound's own route (the
  band's change of velocity through v_end / v_start = ((T + L) / T)²) was tried and is six times too wide for t_z.
  PR43: T = 0.91 ± 0.10 s (0.72-1.10 at 95 %), where the bootstrap gave about 0.07 a side.
- **A turn past 150° is read whole, as an ellipse; a shorter one says its tilt** (the same session; the survey's M4;
  §33). A body going round a circle draws, at any range, field of view and tilt, the affine image of uniform circular
  motion: an ellipse whose semi-major axis is the circle's radius unforeshortened. `projective.turn` read every turn by
  its sagitta, a formula for a small bend, which put a drawn 286° turn of 25 body widths at 12 and a whole circle at
  thousands. Past 150° (the phase swept and the path's own heading; it goes round, not back and forth; it describes
  the track better than a free quadratic) the turn is now the ellipse's (`projective.ellipse`): the radius in body
  widths with its error, the tilt of its plane, the turn rate, and the speed and the acceleration toward the centre in
  body widths -- 25.0 for 25 at every tilt from 180° up. PR077's object, looping through 585° at 1.0 rad/s, was "a hair
  off straight, about 117 widths"; it is now a loop of 23.5 widths, its plane 84° from facing the camera (or the
  camera's own motion). Under 150° the sagitta's radius is said as the picture's, the turn's own 0.12 to 6.6 times it
  nine times in ten, and "did not turn" says how a turn hides (its plane holding the line of sight: ten times tighter
  for 4 % of orientations, forty for 1 %). The card's row for a loop says "it loops, radius N widths"
  (Jacob's words, 2026-10-30).
- **The admissible region's extent is the clip's; a spread is a draw's** (the same session; the survey's M2; §33). The
  same region was 31 % or 97 % under the speed of sound by how "drawn evenly" is read (Bertrand's paradox). Its sentence
  now gives the extent first and exactly (the least and the most speed, the size from the range's ends), "that much is
  the clip's", then the spread drawn evenly in R and Ṙ (as before) and beside it with the range log-uniform and the
  direction isotropic, the draw no choice of units or axes changes (`admissible_region`'s `invariant`); the figure's
  caption the same. The transverse-speed row adds the isotropic odds: within 15 % of ωR half the time, more than twice
  it one time in 7.5, more than ten times one time in 200.
- **Held pictures tested, not counted** (the eleventh session, 2026-10-29; the survey's M3, brought forward from 0.8;
  `flicker.cadence`, method §35). A tenth of the frames repeating no longer lowers the beat band's top by itself; only a
  cadence does -- a slower source on the frame grid, its held frames a balanced word (at every window length from 2 to
  12 frames, 0.85 or more of the windows within one held frame of the word's share, and above 200 random words of its
  share and length), and not a word the GOP's places foretell better with its I frames fresh (the encoder's). The
  source's rate comes from the slope, its period from the slope's continued fraction. Holds in runs or at random are
  missing samples: the top stays the frame grid's, and they go to Lomb-Scargle as missing, as before. On the census of
  the data folder, 3 of PURSUE's 214 ten-second windows that lowered the band are cadences (PR055's sphere at 16 pictures
  a second, PR051 at 9.9), none of Galileo's 25, 51 of the 70 in PR051's YouTube copy (a 29.97 source doubled), and the
  Svanström helicopters' 25 on 30. On the reference case files the top goes back to the grid's 12 Hz for PR44 (from
  5.96), PR141's two objects (9.5), PR149 (9.3: its "no beat" now covers 0-12 Hz) and PR097's object 8 (10.7); the
  Galileo flyers' to 24 Hz. The stage says how the pictures are held, and the look-alike table lists a cadence only.

- **`mcdonald drift`: did it drift with the wind?** (`docs/method.md` §34; merged from `drift` 2026-10-29, Jacob's choice for 0.4.0, so
  that the drift paper's cited version is installable). Three main tests and a fourth on other
  evidence, each `passes` (consistent with drifting), `fails` (not drifting) or `cannot say` with its reason, and a
  tentative verdict. T1, the display's ranges give its height and climb; T2, a straight line in space from the ranges
  and the north pointer's bearings, against archived model winds and the aircraft's heading; T3, `flicker`'s beat.
  T4, other evidence, runs whichever of its parts the inputs allow: T4a, pieces it shed (or cloud at its own depth,
  from `comotion`'s envelope), bound its airspeed in its own lengths a second; T4b, the remains' fall excludes a heavy
  wreck. The verdict is "consistent with wind-borne drift (tentative)" when T2 or T4a (a tracer at its own depth)
  passes and none fails, "not drifting" when any fails, else "cannot say". T3 fails only on a beat that holds across
  the video (`flicker`'s `comes_back`); a beat in one stretch is not counted and T3 passes on the whole stretch (AARO's
  Puerto Rico lanterns: one window of 109; until 2026-10-22 it could not say), while a hovering rotorcraft's steady
  beat still decides (the Santa Barbara hoist, 2026-10-21). A T3 pass is no longer called "a weak pass" (it is still
  never a strong test). It names no object. Writes `<out>_drift.json`, T4's parts under it (`parts`).
  - The main tests first (2026-10-28, Jacob): few videos show a strike or anything shed, while the height, the winds
    and the beat run on any intact display. The tracer and the remains, T1 and T2 until then, became T4's parts T4a and
    T4b, and the height, the winds and the beat (T3-T5) became T1-T3. The rules, the numbers and the verdicts are
    unchanged (the work runs in the same order, so the bootstrap draws the same numbers).
  - T1/T2 from the aircraft's own track (`--platform`, `--los`, `--obs-winds`, `--ground-m`, `--when`; 2026-10-21):
    where the display shows the aircraft's position and the line of sight's ground point but no range, the rays from
    a turning aircraft are fitted with a straight, steady path (WGS84, bootstrap errors), its climb is T1, and T2
    compares its velocity over the ground with every wind at its height (model files, now with the archive's 10- and
    100-m levels too; observed winds; the aircraft's own wind from its turn), passing within the winds' spread, failing
    10 m/s beyond it, and saying it cannot when a straight-flying aircraft cannot range what it sees.
  - An outline test (the object's fill against a fixed-wing planform; `--outline-*`, `--psf`, `--dark`) was dropped the
    same day as weak: it could only exclude a fixed wing, passed the hovering Huey, and could not say on the lanterns.
    The beat, which was T6, became T5 (and T3 on 2026-10-28).
  - Every test's question is put so that a drifting body answers yes (2026-10-22, after the drift paper): the remains'
    test asks "do its remains sink steadily?" (was "did anything heavy fall?") and the beat "is its brightness free of
    a beat at a wingbeat's or a rotor's rate?" (was whether it beats). T4's own question is "does other evidence in the
    video, where there is any, agree with drift?". The rules and outcomes are unchanged.
  - Known answers: the Hellfire/Yemen clip (`$MCDONALD_DATA/hellfire_yemen/`, its readings vendored in
    `tests/golden/hellfire_drift/`): every test passes, tentative drift. AARO's Puerto Rico lanterns, a known drifter
    (`$MCDONALD_DATA/aaro/videos/`, readings in `tests/golden/puerto_rico_drift/`): 7.4 m/s toward 240°, 181 m above
    the field, T1 and T2 pass from the aircraft's track, T3 passes (a beat in one window of 109, not counted), T4
    cannot say (nothing shed or struck), tentative drift. Santa Barbara's UH-1H Huey, a helicopter known to have hovered
    in calm air (`$MCDONALD_DATA/santa_barbara_2018/`, inputs in `tests/golden/santa_barbara_drift/`): T1, T2 and T4
    cannot say (no range or line of sight reaches it, nothing shed or struck), T3 fails on its main rotor's 10.645 Hz
    held across the stretch: not drifting. PR055: it moves through the cloud it is in at 1.3-3.7 of its diameters a
    second, the cloud places it only within the layer (T4a): cannot say.
  - Tests: `tests/test_drift.py` (synthetic scenes for each test and the verdict; the three known answers from their
    inputs, and by the command line on their clips when `$MCDONALD_DATA` holds them).
- **Jumps named in the speed band** (the eleventh session, 2026-10-29; ROADMAP 0.4, the economics survey's E4;
  `docs/method.md` §32). The band dropped a point four of its own leave-one-out sigmas off its fit, once: nothing said
  which kind of jump it was, nothing held how often it fired on a clean track, and a track past 450 points was never
  cleaned. Each increment's rate is now held against its neighbours' robust scale (Lee & Mykland's test, both
  coordinates together, floored at 0.1 px of jitter and at a grid's rounding), against a threshold drawn on the track's
  own frames and gaps (a clean track has a jump named one time in a hundred: 0-1.5 % on nine kinds of drawn track), and
  each jump found is named as X-13 names outliers: a glitch or an excursion -- left out of the fit as the track's slips
  -- or a step, kept and named (`kinematics.jumps`, `jumps_said`; the band's `jumps`; the stage's "jumps" line, the CSV's
  header, the steps marked on the speed figure). On the recorded tracks 25 of 45 have a jump named and 12 lose points:
  PR149's two glitches (12 and 9 px) had held its band to a tenth-of-a-second wander, and with them out its change of
  speed is seen (25 ± 4 px/s, 5.6 sigma) and its depth bound tightens from 4.6 % to 0.62 % a second; no projective
  verdict moves (PR43 still fits at 1.0).
- **The speed band held to its own track, with a light** (the same session; the economics survey's E1; §32). The band
  states an error at every point, as a bank's value-at-risk model does, and is now checked as a supervisor checks the
  bank's, with no truth to hand: its one-step innovations (`kriging.Model.innovations`, the residual whitened by the
  fitted covariance) counted past ±1.96 (Kupiec), their misses tested for clustering (Christoffersen), what is left in
  them (Ljung-Box, ARCH) and the tails (Jarque-Bera). A light -- green, yellow or red, the Basel zones on the count of
  misses, yellow besides where another test fails -- and its reasons in plain words (`kinematics.backtest`,
  `backtest_said`, `backtest_short`; the band's `backtest`; the stage's "band backtest" line, the light in the
  summary's speed row and the speed CSV's header). Green 97-98 % of the time on tracks drawn from the band's own
  covariance. On the recorded tracks 4 of 44 are green, 38 yellow (a rhythm or something slow left on 56 of 88
  coordinates, the misses together on 17), 2 red (PR088's object 2 and the golden PR144, whose middle-fitted
  covariance is too narrow at their ends): the band is right on average along most of them, not frame by frame.
- **A beat held as covariance** (the same session; the pure-mathematics survey's M8; §32). Where the backtest finds a
  rhythm left, the band is fitted again with a beat beside its wander, the Matérn-3/2 times cos 2πfτ (a covariance by
  Schur's product theorem; with its first harmonic where that is what is then left: `kriging.beat32`, `covariance`,
  `Model(beat=, harmonic=)`), and keeps it where its backtest is the better for it; the rate, the average and the
  change are the wander's. On drawn tracks with a 4-Hz beat the band alone is yellow every time and with the beat held
  green 37 times in 40 (at 8 Hz, 40 of 40). On the recorded tracks a beat is kept on 19 (3.1-13 Hz; PR135's six at
  7.2-8.0), Ljung-Box failing on 37 coordinates in place of 56; PR135's members stay yellow, with something slow left
  (the camera's turn at 44.5 s), and flyer 1's beat is tried and left (with it the band missed more often).
- **"Constant" is an upper bound** (the same session; the economics survey's E12; §32). A band that says its speed is
  constant says that no change was seen (the pile-up problem: its change read 0 ± nothing); it now gives the largest
  steady change of speed it could have missed, from a free quadratic's exact interval -- "a steady change of its speed
  of more than X px/s over the T s would have shown (95 %)" -- and where it sees a wander but no change over the
  stretch, the larger of its own change's far end and the quadratic's (`kinematics.change_bound`, `bound_said`; the
  band's `change_bound`; the band's line, the summary's speed row, the bottom line). On drawn lines with a steady
  change too small to show, the bound holds it 96-98 % of the time (and the wandering band's 196 times in 197). No
  recorded band says constant; 11 recorded tracks whose change is within its noise get the bound. The window's card
  says a constant band as "steady: changed by at most N px/frame" (Jacob's words, 2026-10-30).
- **`slew` takes a data bar in place of the pointer** (the eleventh session, 2026-10-29; ROADMAP 0.4, objectives 1 and
  5: k held against a real clip of known range; `docs/method.md` §17). `slew --platform CSV --los CSV` -- the files
  `mcdonald drift` reads, the aircraft's position and the line of sight's ground point at each reading the display
  prints -- gives the line of sight's azimuth (drawn straight between readings), the platform's share of its turn frame
  by frame (the ground the boresight was on, seen from where the aircraft has got to) and the depression, so no hold is
  fitted and a turret following something round an orbit gives k. On AARO's Puerto Rico clip, where the north arrow
  had been refused (six times low under a steady hold), it gives 1720-1773 px/deg over 82-100, 82-107 and 82-117 s
  against the case's 1657 +- 79 (within 1.5 of its sigmas; the case's own number was pulled about 3 % low by
  regressing the scene on the bar's 29-m grain, and taken the other way gives 1696-1727), and 1844 over 100-117 s,
  where the ground point jumps from the hills to the sea and the hold's range is not the picture's. A golden check
  (`test_puerto_rico_k_from_the_data_bar`) runs on the vendored readings and scene shifts.
- **tau held against the Puerto Rico lanterns' known range** (the same session; §33). Over 1640-2231 the range opens
  2131 -> 2567 m (tau about -97 s): the size route reads the lanterns resolved and shrinking at -0.0127 +- 0.0066 a
  second against the range's -0.0103 and, at 1.9 sigma, claims no closing -- right; the light route (not tried on a
  resolved object) does not follow the range, because the lanterns' own light changed more than their range did, and
  its gate claims nothing; without the ring's level taken out it would have read a false approach at +85 s. Golden
  check `test_puerto_rico_lanterns_tau_against_their_range` on the stage's vendored curves.
- **A track that never moves is held, and `kinematics` says so** (the same session; a bug the Yemen clip exposed). The
  object the MQ-9 holds on its reticle, read against the reticle, is one point to 0.01 px: its second differences had
  no noise to measure, so the held test (a residual within twice the noise) failed and the track was "NOT uniform", and
  `mcdonald kinematics` then crashed printing the residual as a share of a span of 0. The noise is now taken as at
  least a tenth of a pixel (`kinematics.HELD_FLOOR_PX`), so such a track is held -- no projective test, no depth bound:
  its motion is the camera's -- and the command prints "the track does not move".
- **A size read out to the extent's cap is no size** (the same session; `kinematics.TAU_CAP_PX`; a bug the Yemen clip
  exposed). Inside the MQ-9's tracker gate the object's radial profile never fell to a tenth of its height, so
  `flicker.extent` returned its cap, 80 px, on most frames, and tau's row said "its size held, 80.0 px in radius" of a
  thing 22 x 10 px. A size at the cap is now a frame tried with nothing read; an object so read is not resolved, and its
  light curve is tried. On the recorded objects of the 0.4 controls no verdict changes (where an 80 appeared it was
  already dropped as a slip).
- **The projective test and the depth bound held against the Yemen clip's laser** (the same session; §33). The MQ-9
  flew straight and level, so the object's line of sight -- the north pointer's azimuth and the depression from the
  laser's slant range, drawn by a camera that does not turn -- is the test's premise: it fits, closing, with T = 80.7 s
  (16-84 % 75.9-87.2) against the laser's 92.6 (13 % short, outside its band), and the depth bound, |Zdot/Z| <= 2.1 % a
  second, holds the laser's 1.08. Golden check `test_yemen_line_of_sight_against_the_laser` on the drift stage's
  vendored readings.
- **`focus` held against a real known range** (the same session; §28). On the Puerto Rico lanterns (2.1-2.6 km, the
  ground point 3.6-3.9 km) the dark edge, read with the ground's scale from `slew --platform --los`'s k, bounds r/R at
  0.11-0.34 for a 5-20 cm pupil against the truth's 0.59-0.66: it holds, loosely; with the ground streaming past, no
  point is sharp and no floor in metres is given, as it should not be.
- **The Santa Barbara Huey against its known range** (the same session; §33). Its rotor disc, drawn by the frames'
  spread, gives k = 86-99 px/deg at the hoist site's 297 m (+-7 %), the known-size route the drift paper's Huey lacked;
  the size route cannot size a body past flicker's 80-px extent and claims nothing, and `focus` finds no sharp point in
  the night's hillside: neither says anything false, and neither reaches the orbit's slow closing (tau 170-190 s).
- **The rate against the background is the whole track's** (the twelfth session, 2026-10-30; §1). The report's "moved
  about N pixels a second against the background" was the median of `layers`' one-second windows, which exist only
  where the background was read: PR44's exercise went from 22 to 28 when 82f6c13 read other stretches of a still
  background, the bird flying 20-40 px/s along them. The windows now cover the whole track, every second once
  (`layers.over_track`: each pair against a running median of the layer's readings, carried across the frames where it
  was not read) -- 32.3 and 32.6 on the two builds; PR44's page quotes 33. Not a net rate (25.7 and 26.0 there): on
  PR135, whose relative motion turns back with the camera, it fell from 99 to 8 px/s on a member whose every second
  read about a hundred; PR135, read along its whole track, is unchanged. The windows of the background's own readings
  stay in the layers line; a case file written before keeps their median. A report moves where the background was
  read on only part of the track.
- **The card's Turn row for a loop, and a steady speed's bound** (the same session; Jacob's words, 2026-10-30). A turn
  read whole as an ellipse says "it loops, radius N widths" (a bend read by its sagitta keeps "its path bends"); a band
  whose speed held steady says "steady: changed by at most N px/frame", from E12's bound, where it said "steady, ±N".
- **A beat in one stretch, against its own continuum** (session 13; Jacob's answer for 0.4.0). A beat from one 2-s window
  with no window apart agreeing now stands only where it is a line against the continuum of that stretch, as seldom as
  1 in 100 over all the stretches its track offered (`flicker.once_held`, `ONCE_P`, method section 13); otherwise it is no
  beat of its own, the finding says why, and tau's light route runs. It held to a null: 0.8 % of 11,400 drawn tracks with
  no line keep a false beat, against 15.8 % before. Four airliners that "beat" 1.7-4.9 Hz in one window at a track's
  end no longer do. And one stretch under a wingbeat's rate now says so, where it read "a rhythm of its own and not the
  video's". A report moves where its only beat was one stretch: PR088's object 1 and PR097's object 8 by the default rule,
  and no reference case file.
- **Each member of a group against its own background** (session 13; exercise 4's bisect). A member's whole track and
  windows are held to four apertures of its own, clear of its fellows, over its own frames and in its own brightness, not
  to the one set about the member seen longest: a link's tail on one bird had changed another's call. Reads about three
  times the apertures on a group. A lone object is measured exactly as before.
- **`--range-max`: the farthest the object can be, a limit where `--range` is a value** (method §36; PR051's release
  written up, 2026-10-30). A row of `stages.KNOWN` (`run`, `report CASE`, `kinematics`, the Measure form; "nothing beyond"
  in the plain form): the speed across the line of sight and the size at that range, each as the most it can be, R
  `bounded` in the ledger and the admissible region stopped there; a track whose speed changed is said on average and at
  its fastest, and the size is a limit only from a width given or measured, not a spot size. The report calls it a speed
  against the line of sight as the camera held it, for a camera that holds the ground is turning, and over the ground a
  nearer object has the aircraft's speed in it (PR051's drift: at most 5.7 m/s on that line at the ground's 41.7 km, and
  over the ground 5.8 m/s there and more if nearer). Nothing changes unless it is given, but for one thing found on the
  way: a field of view under a degree and a turn rate under 0.01 rad/s keep their figures in the summary, where 0.08 deg
  read 0.1° and PR051's drift 0.00 rad/s.
- **`BALANCED` calibrated, and a word's balance no longer jumps at an exact fraction** (the thirteenth session, 2026-10-30;
  `flicker.balance`, method §35). The line of 0.85 was a judgement; it is now the least line that holds false alarms to 5
  % at every share and length the stage hears a beat on, on random words and on words held in runs or by GOP place,
  gates together: 4.75 % at 60 frames (0.84 gives 7.1 %), 1.7 at 90, 0.7 at 120, none of 2,000 from 300. The number stays;
  the second gate is the line's help at short words of few holds and adds nothing else, and §35 says what no line
  covers (an encoder holding nearly every P frame of a short GOP, rate control at a near steady cost, a slower source with
  scattered timing) and which real words sit either side of it. The reading itself changes: "within one of a L" left a
  word with a whole a L the single count, so 10 pictures a second on 30 read 0.78 at a share of exactly 2/3 and 0.90
  one frame off it. It now reads the two whole counts about a L. On the census DOD_110982722's cadence windows go from
  40 to 63 of 98 and PR34's from 34 to 35 of 35, and nothing else is called a cadence; a word with no whole a L reads as
  before. No reference case's band top or call moves; PR149's least balance reads 0.64, not 0.51, and the random words'
  low end rises, so that 51 census words change how they are said ("at random", "in runs", "more evenly").
- **The Puerto Rico lanterns over their range's doubling** (session 13, no change to a stage). Followed frame by frame over 54.7-117.8 s,
  the range 2131 -> 4474 m, where the case's tracker stopped at 74 s. They do not fade: the lantern switches, by over x4 within half a
  second on 15 % of frames, is not to be seen for 5.1 s at 4.2 km, and comes back black. The stage says nothing false on it. Over the
  whole lever the size route claims receding, tau -113 +- 31 s against the range's -111, good to a factor of two by neighbouring
  windows. The light's bright state follows the range, R^-1.8 in a 22-px disc; its median does not, and its tau runs -53 to -147 s with
  the aperture for -77. In windows of 3-5 s a switch can pass the light's gate as a false closing; from 10 s none does. Method section
  33; golden check `test_puerto_rico_lanterns_over_the_doubling`, on 42 KB of the stage's curves. Method section 17: the ground point's
  jump is not shown to cause `slew`'s 1844 px/deg over 100-117 s (the range drawn straight through it leaves 1800-1896).
- **The size's trend, not only its steps** (the thirteenth session, 2026-10-30; §20). The camera stage said "the
  object's size holds steady" of any track with no step, though the size of fifteen closing airliners grew threefold.
  "zoom steps" now says "none: no step in the object's size", and a new "size trend" row (`camera.size_trend`, also in
  the stage's fields and the command's output) says whether it grows, shrinks, holds within 25 %, or goes up and down: six stretches
  of the track all in order, and its first and last thirds 25 % apart. Of drawn sizes that hold, at most 0.25 % pass with
  no memory and 1.0 % with a memory a tenth of the track's length. A line through the sizes passed 12-14 % at 4 sigma.
  None of the fourteen reference cases has a camera stage, so none changes.
- **The depth bound from the mean taken geometrically, held to the truth** (the same session; §33). `projective.depth_read`,
  which `depth_bound` now wraps; `fit`'s `depth_none`. The mean speed is the ends' geometric mean under the model, so
  every change of speed has its bound, past twice the mean too, but that exact form alone held the truth only 61 % of the
  time at r 2.4 and 27 % at 3.6: the band's end rates lag a steep curve, and the old split had hidden it by overshooting. A tenth of the
  change joins its error, and a bound is refused, with the reason said, past four times the mean speed, where the ends'
  geometric mean is over 1.75 times from the mean speed, or on a closing trend whose own change of speed lies outside the
  band's. PR097 objects 1, 2 and 6 lose their bounds (their ends are 2-2.5 times the mean: 15.9, 10.0 and 38 % a second before);
  flyer 3 tightens from 9.0 to 7.9 %; PR077's object 2 gains one, 13 %; PR149 and PR23 are unmoved.

- **The lens's radial term as a known, `--lens-k1`** (method §37; session 13, from the Galileo aircraft). A known of `run`,
  `report` (given afterwards, `--forget lens-k1`), `kinematics`, Measure's form and the plain questions, kept in the case:
  the k1 of x_d = x_u (1 + k1 r²), r in focal lengths, as a calibration gives it, with the field of view or angle marks
  that give f (through the lens: 50.2° over 640 px at -0.43 is 754 px/rad, not a pinhole's 683). The track is drawn back
  before the projective test and the turn, at their input, so `projective.fit` is unchanged; k becomes the lens's own
  scale along the track (1.000-1.008 of the true one on 19 known-range tracks, where a pinhole's was 0.91-1.01). A lens
  under the jitter passes a pinhole's test at the wrong time (T 19 % short, drawn), which only the known lens shows. With
  none given, a miss that a lens alone accounts for, better than a free quadratic, says so: 98 % of a lens's misses and
  1.4 % of real curves', drawn, and none of the 44 recorded tracks that miss. M1's null holds with k1 in and out (at most
  4.8 % on its 32 cases, 400 draws); off the axis it failed, 10.2 %, until the jitter was read in the picture and carried
  through the lens (at most 4.3 %).
- **A loop is read only past the track's own wander** (Jacob's "revisit", 2026-10-31; §33). The turn's gates (150°, a
  rms 0.8 of a free quadratic's, a minor axis three white errors from nothing) held lines, curves and sways, but on a
  null of drawn tracks with no turn in them read a wander in two coordinates as a loop up to 67 % of the time, a
  camera's pans 47 %, and a sway with a wander on it 85 %; each recorded "loop" drawn again from its own covariance passed
  them up to half the time. No threshold on those numbers mends it. `projective.against_wander` asks the track directly: the
  likelihood gain of the ellipse beside a wander over a wander alone, at least 40, and the minor axis three errors from
  nothing under the covariance left: at most 5.1 % on wander and 6.0 % on a sway, the worst case of each at 1000 and
  200 draws. The radius's error is the same covariance's with the rate let go (white at a fixed rate it held the truth within one
  error 4-29 % of the time; now 50-81 %): flyer 4's 27.4 ± 0.4 widths is ± 15. A track an ellipse follows but which fails
  these keeps its sagitta and says it swings about, no loop claimed (`swings_said`); the card says "it swings about, N widths
  either side". **Reports move:** of the old loops PR097 object 3 stays; PR077 object 1, PR41, PR085, PR088 object 1, PR097
  objects 1, 2 and 4, PR099 object 3 and PR135 objects 1 and 4 swing about, as do FLIR1's exit and Svanström V030.
- **t_z's error from the whole stretch, with two ranges of wander** (the same day; §33). It was read on the middle 450
  points, 7.5 s of a 20-s track at 60 fps, and on 54 stretches of airliners' approaches of known range held the truth
  within one error 4 % of the time (median 14 errors off, the 20-85 of session 11). Read over the whole stretch, the model's own
  columns as its mean, a short wander beside one held at the stretch's length (`projective.two_ranges`), it holds 43 %,
  67 % at 1.96 errors and 80 % at three, its median 8 % of T where T's true error is 10 %, and on drawn tracks with memory it
  is better than it was everywhere. The rest is model error the fit takes up and no residual shows: a steady change of speed
  of a share ε a second moves T by ε T² / 2, so the sentence now says what 1 % a second would do (`speed_moves`). Yemen's miss
  was the old bootstrap's: 80.7 ± 55 s holds the laser's 92.6. **Reports move:** PR43's T 0.91 s, 16-84 % 0.81-1.01, becomes
  0.43-1.39, nearly all of it its last point (0.76 ± 0.04 s without frame 75).
- **`run --marks M --track T` keeps the marks' polarity** (session 13; agent aot). A link chooses a spot size and polarity, and with both given no link ran, so a dark object was measured as bright, silently. They now come from the track's own header where it is a link's, and otherwise from the marks by the link's own sweep; `--dark` and `--size` still win. No reference case gives both.
- **The camera's shake stops a bird** (session 13; agent aot). Five of Amazon's labelled aircraft were named birds, beating on a
  camera shaking 0.4-1.1 px at 3.5 Hz. `run` and the window now read the whole picture's shift wherever a beat would name a bird,
  and name none where the shift has a line at the beat (15 times its neighbours) and the beat is no bigger than a shake that size
  can make (5 of the brightness a pixel, or less). The rule fires on all five, and on none of 37 recorded birds or 36 labelled
  ones. "Stands 10 times over the band" is gone: it fired on every recorded bird under 4.3 Hz, the shake's spectrum being red.
  A bird's case takes minutes longer (72 to 421 s on 421 frames at 1080p, one CPU) and gains a note. No headline moves on a
  reference case file. `flicker --scene-shift` gives the same reading.
- **The link no longer steps backward on a fast thing** (`autolink.went_back`; method, "A thing drawn out along its path"). PR43's
  link took frame 75, a faint blob 9 px behind frame 74's position after the dash had left the picture: one point of 25, which
  set the track's jitter at 8 px and made T 0.91 ± 0.48 s. On a thing expected to move 4 of its widths or more, a peak half a
  width or more behind its last position is now not the thing; PR43 links 24 frames, 50-74, T 0.76 s. From 1,414 drawn dashes: a
  real step refused on 0.28 % of tracks (under 0.63 % at 95 %), 1 frame of 1,719 lost on dashes that really brake or turn. It
  catches the clear case: of planted residues, mostly among real steps, it refuses 4 %. PR43 is the one real track that takes
  this way; ten others forced through it lost no recorded point. PR43's reference case keeps frame 75 until its rerun.
- **A speed from a range is said as the camera held it** (Jacob, 2026-10-31). "relative to the camera's platform" was false on any camera that
  turns, as the number comes from the rate in the picture: `--range`'s five sentences and the bottom line now say "as the camera held it", as
  `--range-max` does. Exercise 2's page moves with them.
- **Exercise 4's page moved to what the tool says** (Jacob, 2026-10-31): five birds and one it will not name. Object 4's old "Beats like a bird"
  leaned on a fellow bird's background apertures; on its own it beats for one stretch. Objects 2, 5 and 6 move in their rates, object 1 to "2 of its 3
  members".
- **A command mcdonald prints quotes its video's path**: `look`'s line to take a row, `segments`' line to open one, and `slew`'s two steps. A path with a
  space broke them anywhere, and on Windows the test's own reading of the line lost the backslashes (found by the first Windows run since 0.3.9).

## 0.3.10 (2026-10-27)

A tester's three, and four stages that failed on a clip with little left to see.

From a tester's run on a Mac (Ravi Kopparapu, 2026-10-26): a ruler that can be seen, a way back to the whole video,
and a folder for each segment, listed with its report -- in the window and on the command line.

- **The ruler is yellow on a dark edge.** "Measure on the video" drew a thin teal line that blended into a building
  against the sky, and the tester did not see that anything had been measured. It is now a yellow line on a dark
  edge, with a bar across each end and its length in pixels on a dark label, and it stays after the drag to show
  what was measured: on the video (`FrameView.drawForeground`) and on the segment step's player (`Screen`), drawn
  by one function (`mark_qt.paint_rule`). A length can be measured from the report card while the report's page
  is open: the video comes to the front first.
- **Two ways back from the report.** The report page's "Back to the video" went to the segment, with no way to the
  rest of the video short of closing it and opening it again. It now has **Back to the segment** and **Back to the
  whole video**; the second, also File → Another segment of this video, opens the whole video on the segment step
  to choose another segment (`QtMarker.whole_video`). Cancelled there, the segment that was open comes back.
- **A folder for each segment.** A segment of a video -- chosen on the window's segment step, or named with
  `--n0/--n1` to any command -- keeps its results in a folder of its own in the video's,
  `<tag>/segment-<first>-<last>/` (objects' folders inside it, as before), so measuring a second segment no longer
  writes over the first one's report (`mcdonald/segments.py`, `clip.named`, `clip.out_prefix`). The whole video's
  results stay in `<tag>/`, and so do results already there for the segment they hold; nothing is moved. `--out`
  still names any folder outright. The window's segment step lists the segments opened before, each with its
  report's label, **Open** and **Report**; **`mcdonald segments VIDEO`** (`--json`) lists them on the command line,
  downloading nothing. **`mark --segment A-B`** puts marks in a segment's folder without changing the frames the
  link searches, and `look --propose --n0 A --n1 B` prints it on the lines that take its rows, so that look, mark
  and run meet in one folder. The exercise pages' paths follow (`pr44/segment-7980-8400/pr44_case.md`); they need
  this version.
- **The segment step's card stays inside its column.** "Do you know anything else about this video? (optional)" was
  one line, and with something given "— 1 given" was added to it: wider than the right column, it pushed the card
  past the column's edge. The question and "(optional)" are now two lines, and the count replaces "(optional)"; "How
  many objects are you looking for?" wraps beside its box. The card's narrowest is 328 px, from 389.

Four stages read a clip that leaves little to see -- AARO's "Middle East Object": a 560-px strip between blurred panels,
crossed by a reticle, boxes and a horizon line, the object in view in stretches (`docs/method.md` §26).

- **`layers` takes 64-px templates where too few 128-px ones fit.** Under 16 clean, textured 128-px templates on a
  typical frame (a consensus needs 8), the matcher read every slew "held still" (92 % of the clip's pairs). With 64-px
  templates the object reads 393 px/s against the ground, against a hand chain's ~400. `fields["templates"]` says which
  were used; a clip where 16 or more fit is measured as before (`layers.template_size`).
- **A link does not take a spot that stays put on the screen.** The reticle's bar, which the object crossed hidden, and
  the north pointer's "N", which it passed slowly, each held a link for 12-40 frames. A place where a spot is found on a
  quarter of the frames is left out, unless a mark is on it: an object the sensor follows stays put itself, with its
  marks on it (`autolink.Places`).
- **A track out of view is measured over its longest stretch.** `flicker` held a track's position across gaps where the
  camera had lost the object, read the ground there as the object "lost", and looked for no beat. Gaps over 0.5 s now cut
  the track, and the longest stretch is measured (`flicker.stretches`, `fields["stretches"]`; said in the case's notes).
- **A warm pointer taller than an "N", in a box.** `--method hue --box` takes a glyph up to 60 px where a box is given
  (the MTS-B's red triangle is 36-42 px); with none, 30 as before. Where chroma's radius wanders in a colour picture, the
  no-power entry says to use it.

## 0.3.9 (2026-10-25)

Faint, small and smeared points are measured in apertures that fit them, a bird is named only from a beat strong
enough to tell it from a close helicopter, a beat with a rotor's look is said, and a beat whose double folds
through the frame rate is named by its own frequency.

- **An object's size where its frames disagree.** A faint, smeared point over a banded sea (PURSUE PR089's bird C
  after a sensor blank) gave a size on only some of its frames, some of them 43-66 px, and got a 58-px aperture on
  a dot 5-9 px across, so nothing could be measured. Where the frames disagree, the size is now read once off the
  median of the object's stamps along the track, turned to its travel and read on the half ahead of it; where they
  agree, nothing changes, and a picture too small for any stamp keeps the point's aperture (`flicker.sizes`,
  `stacked_extent`; `fields["extent_read"]`). C: 48 -> 8 px.
- **A small disc for a point-like thing.** For a thing under 10 px across, the disc is capped at 6 px and stays on
  the smoothed track, while the ring and the background apertures stay clear of the whole thing (`POINT_DISC`,
  `POINT_EXTENT`). On 38 birds with known beats, 19 are now named, against 15; on the Svanström et al. 2021 infrared
  set, false bird calls fall from 12 to 2 of 307 tracks (uap `analysis/sweeps/svanstrom/README.md`).
- **A bird is named only from a beat of 8 % or more.** A fainter beat at a wingbeat's rate is said as "too faint to
  name a bird" (`report.BIRD_FLOOR`): the close helicopters that the small disc made beat were all under it.
- **A rotor's look, said beside the headline.** A beat in step with the background beside the object, or one sitting
  off its middle, is marked (flicker item 14, `beat[..]["rotor"]`) and said in the bottom line. It changes no call:
  6 of 8 helicopter calls in the infrared set looked like this, against 1 of 50 birds, and the thresholds were chosen
  on those calls.
- **A beat whose double folds is named by its fundamental.** Re-measured with the small disc, PR089's bird C beat at
  10.50 Hz, but its double, at 21 Hz, folds through 30 frames a second to 9.0 Hz. That double stood taller than the
  beat, and the stage named 8.99 Hz. A strongest line with a peak of its own at (fps - f)/2 is now read as that beat's
  folded double: the fundamental is reported, and the double is named "folded through the frame rate"
  (`flicker.harmonics`; `test_measurement`).
- The website, mcdonald.bluemarblespace.org, is built and published with every version tag.

## 0.3.8 (2026-10-22)

PR135 downloads again, and the nine other videos DVIDS re-wrapped since the list inside the package was written.

- **PR135 downloads again, and nine others.** On a laptop with 0.3.7, opening PR135 by its name ended in "could not be
  downloaded ... 22771452 of 22766393 bytes arrived": DVIDS had re-wrapped ten of release 06's videos (PR133, PR135,
  PR140, PR143, PR144, PR148, PR150, PR151, PR159, LLE-UAP-PR001) since the shipped list was written, each 4-7 kB
  larger, and the download held a file to the list's size. Every frame and the sound are the same as before, bit for
  bit (`ffmpeg -f framemd5`). The download now takes the length DVIDS says it is sending as whole, and the list's
  only when DVIDS gives none; the ten sizes are brought up to date. A web page sent in place of the video (a network
  that wants you to sign in first) is refused with a sentence that says so (`storage.download`; `test_measurement`).

## 0.3.7 (2026-10-22)

What the report says once you add what you know -- "Subsonic motion" from a thing of known size, "Indeterminate,
range needed" from a field of view, "Supersonic motion" or "Indeterminate, angle needed" with a distance too --
and the form's questions in plain technical words; Help → Check for updates; Auto Mode at every start.

- **"Subsonic motion": what a thing of known size tells you.** A thing of known size in the picture (a ship, given with
  `--ref-px` and `--ref-m`, or "Add what you know" on the card) gives the speed across the line of sight at that thing's
  distance, and no more where the object is no farther away: the upper bound of the JAIS Technical Note. Where that
  bound is under the speed of sound, the report's label is now "Subsonic motion" in place of "Conclusion" or
  "Tentative conclusion", with a speed dial for its badge on the card, and its sentence gives the bound and its Mach
  number: PR149 with a 175 m ship, "at most about 115 m/s across the line of sight ... under the speed of sound (Mach
  0.33)". The bottom line says the same, and that motion toward or away from the camera is not measured. A bird is
  still named first; a track not yet checked by eye is still said on the card and at the top of the report; a bound at
  or over the speed of sound keeps the label it had. Exercise 2 quotes the new first line (`report.SUBSONIC`;
  `test_reduction`, `test_gui`).
- **"Indeterminate, range needed", with a bird, a balloon and a jet placed.** Given a field of view (or angle marks)
  and no distance, the report's label was "No physical conclusion", as if the field of view had taught nothing.
  Now it is "Indeterminate, range needed" (a ↔ on the card), and its first line says how fast the object turns
  across the view, how big it is there, and how far away a bird (0.2–2 m), a weather balloon (2 m) and a fighter
  jet (17 m) of their sizes would be, with the least speed across the line of sight each would then have -- the
  sizes the size-and-speed figure marks. PR113 at 54°: a balloon 180 m away at 410 m/s, a jet 1.5 km away at 3,500
  m/s. An object no wider than a point is put at least that far away (`report.INDETERMINATE`,
  `Case.at_each_distance`; `test_reduction`, `test_cli`, `test_gui`). Exercise 3 quotes it.
- **With a field of view and a distance: "Supersonic motion", "Indeterminate, angle needed" or "Subsonic motion".**
  The first line said "the object moved about N m/s relative to the camera's platform" where N was omega R, the
  speed across the line of sight: the least the speed can be, its motion toward or away from the camera not
  measured. Now it says "at least", gives the object's size at that distance and the kind it is near in size, and
  the label follows the least speed: past the speed of sound, "Supersonic motion" (a dial past the limit; the
  paragraph under it says that two aircraft meeting head-on can pass it between them); under it, "Indeterminate,
  angle needed" (an angle on the card); where a case carries an angle or a range rate, the speed itself,
  "Subsonic motion" or "Supersonic motion" (`run`, `report` and the window do not ask for an angle yet). PR113 at 54° and 3 km: "about 33 m across, about a fighter jet's size, and moving at least
  6,800 m/s across the line of sight". An object the camera held in view gets its size and no speed
  (`Case.at_the_distance`; `test_reduction`, `test_gui`). Exercise 3 suggests trying a distance.
- **"Something moves with it" is no longer in the first line.** A thing found moving with the object -- PR149's faint
  dark spot, 17 object sizes behind it, found at the least strength the tether step allows -- is said in the
  paragraph under it (More, on the card), with how far away it is and at what angle; in the first line it read as a
  finding and confused. One that swings like a pendulum, the thing that step is for, stays in the first line.
  Exercises 1, 2 and 4 quote the shorter lines (`test_reduction`).
- **The questions of "Add what you know" in plain technical words.** "Horizontal field of view (FOV)", "Distance
  to the object", "Physical length of a reference in the picture" and "and its length in pixels on the screen"
  (they were "How wide the camera sees, left to right", "How far away the object is", "How long something in the
  picture really is" and "and how long it is on the screen"); the card's question, its line of what was given,
  the form's tips and messages, Help, `--help` and the Measure form's names follow. The segment step keeps its
  three sentences, which the longer words would push past a small screen.
- **Metric units first in "Add what you know".** The form on the segment step and on the report card starts in
  kilometers, meters and meters a second (it started in miles, feet, miles an hour and knots); a unit a person picks
  is still remembered (`known_qt.UNITS`; `test_gui`). Exercise 2 no longer asks you to change feet to meters.
- **"Measure the sound" quieter than "Measure the object".** Still in colour while the sound is to be measured, but
  as a second thing to do: a dim teal frame and an outlined button, where the main card has the filled one
  (`mark_qt.SECONDARY`, `DIM_ACCENT`; `test_gui`). Measured, it still turns grey with a tick.
- **Check for updates, at any time.** Help → Check for updates in the window asks now whether a newer mcDonald is
  out, whatever was asked earlier that day and even after "Don't ask again", and offers it as the start does; it says
  so when this is the newest, when the internet could not be reached (with the pip command), and when the copy was not
  installed by pip. On the command line, `mcdonald setup` has a `version` line that asks the same thing (`--offline`
  leaves it out). Both READMEs say so (`update.now`; `test_cli`, `test_gui`).
- **Every window starts in Auto Mode, and only you turn Advanced Mode on.** Advanced Mode was remembered from one start to
  the next, and the window turned it on by itself: a click on the video (which put a mark there), opening a video whose
  marks were put by hand, or taking Find's ticked rows. Now each window opens in Auto Mode; Advanced Mode comes on when
  you press Advanced Mode (or View → Advanced Mode), and with the two buttons that ask for work by hand (No on the
  track's pictures, and the queue's Open in the window). In Auto Mode a click on the video is not a mark: a line over the
  video says how to turn on Advanced Mode (`test_gui`).

## 0.3.6 (2026-10-22)

A fourth exercise, and one thing followed twice counted once.

- **Fixed: one thing followed twice was counted twice.** PR135 looked for as six objects: Find listed the flock as two
  groups and a third row seen on 3 frames; followed, that row was one of the second group's birds, and the list said "7
  were followed ... 1 more than you looked for". Two tracks on the same pixels (within 2 px) on 10 frames or more, and
  on half or more of the frames both were followed on, are now one thing, counted once: "You looked for 6 objects: 6
  were followed, 6 of them the members of 2 groups (objects 1, 2); object 3 followed the same thing as object 8." The
  list's row for it says so (`same_as` in `run --each --json`, `tally.same`); the window shows no card or track of its
  own for it, and the queue panel says "The same thing as object 8." Its report stays in its folder. A group and its own
  members are not compared, and one on a group's track and a member's is named as the member (one point). Among the earlier several-object runs this also counts PR44's bird, listed as two rows on
  2026-10-19, once (`several.same_things`; `test_reduction`, `test_gui`).
- **Exercise 4, "Six at once" (PR135)** (`docs/exercises/04-pr135.md`): type 6 on the segment step, and the one press
  takes the flock apart into its six birds, each with a report of its own (6.9 to 7.9 Hz), beside the two flocks'.
  `test_golden --exercises` takes a page of several objects: a `mark` line a row, each with its own `--out`, and `run
  --each`, each object's report and the list's first line held to the page.

## 0.3.5 (2026-10-22)

The window from Jacob's testing, three exercises that need this version, and two fixes.

- **The exercises are Birdwatching (PR44), A ship for a ruler (PR149) and A known field of view (PR113).** PR23's
  is gone. PR149 gives the ship in the picture as a thing of known size (920 px, 175 m: about 115 m/s across the
  line of sight at the ship's distance), PR113 a field of view (54 degrees: a turn rate of 2.27 rad/s, and the
  speed at each distance on the report's figure), each in the window (Add what you know) and on the command line
  (`report --ref-px --ref-m`, `report --fov`). `test_golden --exercises` runs a page's `report` step too and
  holds its report's opening to the page. Each page needs 0.3.5: the window's **Begin**, and PR149's first label.
- **The window, from Jacob's testing (2026-10-21).** The one-press box says "Automatically find, follow, and measure
  the object" over a button that says **Begin**, and its three lights (Find, Follow, Measure) share the box's width.
  **Advanced Mode** (the button under the boxes, or View → Advanced Mode) puts the three steps in the box's place, and
  the same button, now **Auto Mode**, puts the box back; it was a line that unfolded the steps under the box. Find's
  step had its number half way across its box (its empty row for a second button could not grow, so the box gave the
  width to the number); it now lines up with Follow and Measure. The command's oval beside a working bar is as wide
  as the longest command's name, so the bar keeps its width from one step to the next, and the jewels sit in the
  middle under the bar. The frames' wait says "Saving N frames from NAME" and nothing else (where they are kept is
  in its tooltip), and the right column keeps the side panel's width while that card is alone in it.
- `waves`: the default patches fit inside a picture smaller than one 384-px patch and its margins. A 640x328 copy (the
  Burlison MQ-9 clip) got one patch starting above its top edge, cut to a crop that was not square, and every run
  stopped at `assert H == W`. Such a picture is now tiled with the largest square that fits (232 px there). So are
  the Nimitz FLIR1 copies (352x240 and 352x264), which stopped the same way. A picture at least 480 px on its short side
  is tiled as before (`test_waves.py`). Of the 116 videos in the data folder, one more is tiled differently: PR35
  (800x444) gets two 348-px patches inside the margin, where it had one of 384 px that reached into it.
- **Fixed: a speed on the screen was labelled a conclusion.** With pixels a second and no meters a second, and no bird,
  the report's label is "No physical conclusion" whatever else its first line says. Something said beside the speed --
  "something moves with it", integrity's "it behaves like imagery from this sensor chain", a beat that names no bird
  -- had made it "Tentative conclusion" (or "Conclusion" once the track sheet was looked at). Exercise 2 showed it:
  PR149 before the ship is given (the page now quotes the new label). PR113, PR144 and PR43's reference cases read
  that way too. Of 257 saved cases read again, 34 change label, all to "No physical conclusion"; none with meters a
  second or a bird changes (`test_reduction`).

## 0.3.4 (2026-10-21)

A fix for testers on a Mac or Windows, and a new first exercise.

- **Fixed: a folder named like a video was taken for the video.** Every command writes its results to `./<tag>`,
  and on a Mac's or Windows' disk, where case is not told apart, the `pr44` folder `mcdonald look PR44` made is also
  `PR44`. The next command (`mcdonald mark PR44 ...`) stopped with "PR44 is not a video ffmpeg can read: Is a
  directory", and so did the second step of both exercises. A folder is never the video now: the name is looked up in
  the catalog, and a folder that is no video's name is said to be one (`clip.resolve`; `test_reduction`).
- **Exercise 1 is "Birdwatching" (PR44)** (`docs/exercises/01-pr44.md`): 14 seconds of a video opened by name, the
  one press, and "Beats like a bird" at 3.1 Hz, with what the report's beat figure shows. PR23 is exercise 2, "A spot
  over a town". The README links the first; both need 0.3.4 for their command-line steps on a Mac or Windows.

## 0.3.3 (2026-10-21)

Commands that read the camera and its display -- `slew` (k from the camera's own slew), `zoom`, `camera` (also a
stage of `run`), `readout`, `events`, `versions` and `symbology --method atflir` -- a light that flashes in a train
and the look-alike bands in `flicker`, jewels under the window's bars, and exercises for testers.

- **`flicker`: a light that flashes in a train** (item 13; `docs/method.md` §19; merged from `blinks` 2026-10-21). An aircraft's
  anti-collision light flashes 40-100 times a minute, and a train of short flashes is a comb whose harmonics fill the
  beat band.
  - On every frame each tracked thing's 3 brightest and 3 reddest pixels are read beside its sum (`lights`), in a disc
    that covers its whole silhouette (`reach`). A helicopter's dark body hides a light from the sum.
  - In each curve the flashes are found (`flashes`; timed by their centroid), their times folded at 0.6-3 Hz by Z^2
    against random sets, and the lowest near-strongest rate taken (`blinks`).
  - Controls sit beside the object twice its light disc away. A beat that keeps under half its amplitude without the
    flashes is marked "anti-collision light" (`blink_reading`, `deflash`).
  - Writes `fields["blink"]`, `fields["light_reach_px"]`, a note, and a sentence in the report's bottom line. No call
    changes.
  - Known answers: of 837 labelled Svanström tracks, exactly the two helicopters with lights seen (V_054 white
    1.00 Hz, V_030 red 0.75 Hz) and none of the other 835.
  - Tests: `test_measurement` (planted trains, random flashes, a sinusoid, a flat-topped flash, a dark body with a red
    or white light, the bottom line) and `test_golden` (V_054 and V_030; tracks vendored in `tests/golden/`).
  - Which controls were read is kept (`controls_read`, of `controls_n`), and the note counts only those: controls off
    the frame are not quiet ones. The light curves are written to `<out>_flicker.csv` ("<name> white", "<name> red").
    (Branch `blinks2`, 2026-10-21.)
  - `--black-hot` (`flicker`, `run`): on a black-hot thermal display a light, which is hot, is dark. Item 13 then reads
    the darkest pixels, and the sum's sign follows. Kept among the case's known options. Tested on a black-hot
    `_Flasher`: a train with the option, none without. (Branch `blinks2`, 2026-10-21.)
  - The summary has a "flashing light" row for an object's own train, rate a minute first. The window's report card
    shows it as "Light" (Jacob, 2026-10-21). (Branch `blinks2`.)
- **A clip's window is extracted only when every frame of it is on disk** (`Clip.extracted`). It checked the first and
  last frames only, so two windows of one clip extracted apart left a third's ends there and a gap between them, read
  as lost frames (V_BIRD_020 in the Svanström sweep, 2026-10-20). Branch `blinks2`, 2026-10-21.
- **`mcdonald slew`: k from the camera's own slew** (ROADMAP V2, `docs/method.md` §17). The scene's horizontal shift
  (`layers`) regressed on the north pointer's turn (`symbology`) over a slew, with the platform's share of the turn (the
  hold) as a term in time, gives k cos(depression): a floor on k and a ceiling on the field of view, or the field itself
  with `--depression`. Fitted the reverse way round (the pointer is the noisy one); three outcomes (registered, a floor,
  against); a floor stands only where another slew of the same clip registers. Validated on series
  (`tests/test_slew.py`) and on rendered pans (`tools/slew_selftest.py`, five variants). PR148: NO POWER.
- `symbology --search DX,UP,DOWN`: how far the template looks from the glyph's first place (default unchanged).
- `slew --pixel-aspect`: a picture drawn wider than it was made (a 4:3 sensor shown full-height in 16:9, 1.333) is read
  in square pixels. The pointer's convention tested on PR051: the line of sight's azimuth, unit gain to 3.5 %.
- `slew --still`: a still platform (no hold term), where a steady pan gives k. `layers --mask-box X0,Y0,X1,Y1[:N0:N1]`:
  graphics drawn in place mid-picture masked by boxes, not whole rows (`forensics.parse_boxes`). The known answer
  from AARO's Puerto Rico 2013 video: k from its display's target track, and the stage's correct refusal of it.
- `slew` measured against real footage with a known answer: a broadcast camera (PTZ-SLAM's soccer sequence, per-frame
  pan/tilt/focal), c 73 px/deg against 72.0 (`tools/slew_ptz_check.py`). The pointer's path filter follows a camera
  that turns round (a consensus parabola where the line misses) and still drops a run of mislocks.
- **`mcdonald zoom`: the camera's zoom states** (`docs/method.md` §17, "Zoom states"; `docs/history/handoff-zoom-slew.md`).
  The bursts of blank or flash frames the MQ-9's MTS-B changes its field in, found from a 192-px pass over the clip
  (contrast collapse, or a jump of the level with the contrast intact), merged under a second apart, and each fitted
  from the last good frame before it to the first settled one after: `forensics.zoom_fit`, the later frame shrunk by s
  and found anywhere in the earlier, the overlay filled and zeroed, each side's fixed pattern taken out. Each burst is
  a step (x s), no step, or unknown. The scale is the one whose peak stands highest over its own correlation surface
  (in robust SDs), not the highest ZNCC, which the smallest templates win on repeating texture; it is a number only at
  8 MADs or more, leading every scale a quarter or more away (and x1) by x1.25, off the grid's edge, and "no step" only
  with the fixed pattern taken out. PR27 x2.000 at 82 s (its 89-s and 134-s traps unknown), PR057a x2.001 at 32.8 s,
  AARO's Puerto Rico x4.966 and x3.096 where its readout says 5 and 3 (`tools/zoom_check.py`). `scale.zoom_chain` now
  calls `zoom_fit` (it unpacked a tuple as a dict).
- **`slew` across a zoom.** Automatic windows are found within each zoom state and cut at every burst; claims and
  floors are compared within a state only (a floor in one state no longer refuses a claim in another); across a
  measured step the ratio of the states' c is checked against the imagery's; a window given across a step is
  refused; one line per state. `--zoom JSON` reads `mcdonald zoom`'s file, `--no-zoom` keeps the old behaviour, and by
  default the states are found on the spot. Two more checks from the PR27/PR057a/PR076 sweep: a claim whose pointer
  rate and scene rate correlate under r 0.5 at every lag within 6 frames is refused (PR076's 46-s window, r 0.24),
  and the lag is fitted and c's shift for a frame either way reported (PR27: -2 frames, 1.1 %).
- `symbology`: its caveat now says what the pointer is taken to be -- the line of sight's azimuth, a dial -- as `slew`'s
  "assumes" does; it said "north as projected into the image", which PR051, AARO's Puerto Rico clip and PR27/PR057a
  showed wrong for the MTS-B and the WESCAM.
- **The window: jewels under the bar.** Under each step's moving bar -- Find, Follow, Measure, and the one-press card --
  a row of round jewels, one for each bar the step goes through before the next can begin, takes the place of the line
  that said what it was doing: lit when that bar is over, a ring on the one under way, dark for those to come; the
  tooltip names each in plain words. Find has the picture's still parts (where they are not made yet) and the search;
  Follow those, the spot size and the following, each now a bar of its own from empty; Measure a jewel for each stage
  it goes through (`stages.planned`); a queue of several objects a jewel for each object. The line is kept for when the
  step is not busy ("Check track sheet", "The report is ready"). The bar itself is fatter, as tall as the command's
  oval beside it (it was 8 pixels), and says in its middle how far it has got, in per cent, once that is known.
- Donations go to mcdonald's own form at Blue Marble Space (`zeffy.com/.../project-janus-mcdonald-uap-toolkit`), in
  Help -> About, both READMEs and `.github/FUNDING.yml`: "you can donate to the mcDonald UAP Toolkit through Blue
  Marble Space". About no longer links the GitHub page.
- **Exercises for testers** (`docs/exercises/`): short exercises on the PURSUE videos, each with the steps in the
  window and on the command line and the answer to expect, so a tester can check their own work. The first is PR23,
  "Your first video": open it by name, the one press, and a report that says "No physical conclusion" at about 242
  pixels a second. Results come back through an issue form (`.github/ISSUE_TEMPLATE/exercise-result.yml`), and the
  README links both. `test_golden --exercises` (and `--full`) runs each page's command-line steps as written and holds
  the report to the page's quote, word for word; `test_reduction` holds every page to the list, the form and the
  commands that exist.

Merged from the branch `flir1` on 2026-10-21 (`docs/history/handoff-camera.md`), built on 2026-10-20 from the Navy's 2004 FLIR1
as a test of the toolkit (`docs/history/agent-run-nimitz-flir1-2026-10-20.md`):

- **The frame rate of a field-rate MPEG (a bug).** `clip.probe` took ffprobe's `r_frame_rate`, which on MPEG-1/2
  streams that signal the field rate (VCD, DVD) is twice the frame rate: the 2007 FLIR1 copy was read at 59.94, every
  time and rate on it halved, and `flicker` gave a different verdict on the same pixels as a copy that carried the rate.
  `clip.frame_rate` takes `avg_frame_rate` where `r_frame_rate` is twice it, and says so (`fps_note`, in the record and
  the report); `audio` folds through the same rate. No reference clip changes (125 scanned).
- **`mcdonald camera`, and a `camera` stage of `run`** (`docs/method.md` §20): a zoom inside the track found from the
  object's size and its jump about the zoom's centre (FLIR1: x2 at frame 2235, three frames before its readout); the
  track in one scale; its rate's steps (optimal partitioning, Schwarz criterion) set beside the camera's events (the
  zoom steps and `--events`); and with a scale and `--los-rate` the released-track null: is the object's departure
  faster than the camera had been turning, with the assumed field's error in the comparison.
- **`mcdonald readout`** (`docs/method.md` §21): a readout's ticks timed to the frame from the values a person reads off
  a strip; the rate they make; and whether its holding still to the end can say the camera stopped (FLIR1's azimuth:
  0.2466 +- 0.0051 deg/s over 8 ticks; its last value holds to the end, where the next tick was not due).
- `kinematics`: a track that covers under 5 px with a residual within its noise is `held` (a rate of about zero
  describes it), not "not uniform" -- FLIR1's locked stretch was called non-uniform for 0.65 px over a 2.4 px span.
- Tests: `tests/test_camera.py` (synthetic, in `tools/suites.sbatch`); FLIR1 goldens in `tests/test_golden.py`, on the
  reference data's new `nimitz_flir1/` (the 2007 copy, its lossless FFV1 copy, DVIDS's official file); vendored
  `tests/golden/flir1_exit_track.csv` and `flir1_az_stretches.csv`.

Later the same day, on the same branch (the handoff's "Open" list, and its choices tried on the PURSUE reference cases):

- **`camera`: only a zoom its position confirms is taken out of the track.** On the reference cases the stage "found"
  zooms in five of PR135's six birds (a half-maximum blob that takes in a neighbour or a wing for a few frames) and in
  PR43's streak, and took them out of the tracks: one stretch came out at 386 +- 183 px/s. A step's two sides must now
  hold frame by frame, and only a step its offset confirms, or one whose ratio is given, is applied; the rest are
  reported as the object's own size steps, with why (`why_not`, `width_ratio`). On 22 reference objects none is applied;
  FLIR1's zoom still is.
- `camera`: each breakpoint says whether the track jumps there (`jump_px`, `jump_sigma`): a tracker on another feature,
  a frame dropped, a cut -- not a rate of the object's. In `run`'s report more than 6 stretches are summed up (each is in
  the camera CSV), and a stage with no camera event known says so. `camera --events auto` takes the overlay's events.
- **`mcdonald events`** (`docs/method.md` §22): the overlay's own events found from its pixels -- text boxes and each
  one's changes timed to the half frame with their dithering, clocks, the strokes round the object (its gate), the
  picture's level and contrast steps, held frames, contrast collapses. On FLIR1 the box found for the azimuth times 12
  of the 13 hand-read ticks to the same half frame, and the zoom readout's 1.0 -> 2.0 at 2238.
- **`symbology --method atflir`** (`mcdonald.atflir`, `docs/method.md` §23): the Navy's ATFLIR display, which draws no
  pointer, read as fields (azimuth, elevation, zoom, field of view, camera) placed by the picture's box; each field's
  looks, stretches and changes; a sheet to read the looks off; and with `--read` each field's values and the azimuth's
  slew rate.
- **`mcdonald versions`** (`docs/method.md` §24): several copies of one clip -- their containers, detail kept, blocks the
  encoder held, held frames (the recording's, held in all; each copy's own), the lag between them and where it steps (a
  frame repeated or dropped), a relabelled frame rate, and the best source. FLIR1: the 2007 copy (the official copies
  keep 0.65 of its detail, hold 20-36 % of their blocks from frame to frame against its 7 %, and repeat a frame at
  985 and 1986).
- **`readout` timed a tick 40 frames late (a bug).** Its templates compared the grey, so the sky brightening behind
  FLIR1's azimuth at frame 1486 moved the 1 L -> 2 L tick from 1437 (where a strip shows it) to 1477.5. They now compare
  the text's strokes (`forensics.strokes`). FLIR1's slew is 0.2466 +- 0.0051 deg/s (was 0.2518 +- 0.0042), and its exit's
  fastest stretch +1.5 sigma over it with the field's 10 % (+4.3 exact; was +1.3 and +4.0). The FLIR1 goldens hold the
  new numbers.
- **`integrity` sees symbology drawn frame by frame** (`docs/method.md` §25): a gate that moves and text drawn for a
  stretch, which no whole-clip mask holds (FLIR1: "never crosses the symbology" while the object crossed the gate's
  bars and passed under the `5°`). Decided only where object and symbology are on opposite sides of the picture's level;
  otherwise the crossing is reported with no power. Where nothing is crossed the words are as before.
- **A Clip whose header gives no frame count** counts its video packets (MKV, WebM, MPEG program streams), not the
  container's duration, which its sound may outlast (FLIR1: 2294 from the duration, 2290 packets, 2289 frames). Where
  an extraction to the end finds the clip shorter, the window ends there and that is kept beside the frames
  (`last_frame.json`), so the window is no longer extracted again on every run.
- The size/speed figure and the scale stage's ladder add a 0.7 deg field of view: a targeting pod's narrow field (ATFLIR
  NAR), which 3-30 deg left out by a factor of four.
- `share rerun --strict` on the reference files now differs by additions only (the camera stage, `kinematics`' `held`
  and `noise_px`, the ladder's 0.7 deg row, and a camera "no power" in the bottom line's count where a track is under 8
  frames): no number of theirs changes (PR113, PR149, PR144, PR43, PR41; 2026-10-20).

Later again (the second handoff's "Open" list, 2026-10-20 evening):

- **`camera --fields`: the field of view as the display gives it** (`docs/method.md` §20). FLIR1's zoom readout says 2.0
  over 2158-2209 (from 1) while the pod went from NAR x2 (0.35 deg) to MFOV x2 (1.5 deg), then WFOV (6 deg) and back to
  NAR x1 before its exit: a change of x4.3 that its readout does not show and its object, at the copy's blur, cannot.
  `--fields FIRST-LAST:DEG,...` takes each change out of the track as a zoom, about `--centre`, sets it among the
  camera's events, and checks it on the object's size: confirms, contradicts, or no power (under 1.5 blurs, `--blur`).
  On FLIR1 2070-2250 the three x2 zooms are confirmed, the changes of field no power; the released-track null is as
  before.
- **`symbology --method atflir` reads the field's mnemonic** (`--read "fov:A=NAR,E=MFOV"`) and, with the zoom read, gives
  the picture's field frame by frame in `camera --fields` form (`ATFLIR_FIELDS`); a change of the mnemonic's look is
  flagged as a change of scale. It had timed FLIR1's (2167, 2220) before anyone read them.
- **Suggested readings from the clip's own clock** (`mcdonald.glyphs`, `symbology --method atflir --clock X0,Y0,X1,Y1
  --clock-at FRAME:DIGIT`): the clock's last digit, once a person says what it reads on one frame, gives ten templates
  in the display's own font; each look of each field is matched glyph by glyph, and its likeliest digits are printed
  beside it on the sheet. Suggestions, never readings: `?` where no digit matches well.
- **`versions --width`**: the copies compared at up to the smallest one's full width (default 480 as before). At 480 a
  1280-px base and its 1920 x 1080 rendition look alike; at 1280 the rendition, taken back down, keeps 0.73 of PR135's
  base's fine detail.

Later that night (the third handoff's "Open" list, `docs/history/handoff-camera.md`):

- **`run --fields` and `--fov-px`**, rows of what a person may know (`stages.KNOWN`), so the window's Measure form has
  them too: the display's fields reach a case's camera stage as `camera --fields` takes them, and the scale stage's k is
  over `--fov-px`, the picture's box where it is narrower than the frame. `run --fov 0.7` on FLIR1 had put the 0.7 deg
  across all 352 px of the frame, not the 244 of its picture. With `--fov-px` and no field, the scale stage's ladder and
  the size/speed figure's lines span the box. `--fov-px` can be given afterwards (`report CASE --fov-px`).
- **A field of view given to a case afterwards moved its speeds but not its camera stage's degrees (a bug).**
  `add_known` worked out the scale and kinematics again and left the camera stage's rates in the old scale, or in none;
  they are now worked out again with them (`camera.rescale`, arithmetic on its stretches).
- **`events` found no text drawn against a black border (a bug).** It looked for text everywhere but `static_masks`'
  blocks, the dark grown by 8 px against a redaction's codec ringing, which took in FLIR1's field of view (`NAR`, under
  the picture's top edge) and all of GIMBAL's top line, its azimuth among it, on a sky black above the clouds. It now
  looks everywhere but the dark itself and a ring round it, with the lines along the dark taken out, and takes a word
  the copy has blurred into one band as text (`events.text_strokes`, `_band`). The other readers of the blocks are
  unchanged. On PR27 and PR144 the boxes found are the same as before.
- **`events` reads each cell's noise again from its quiet frames**, those more than 6 from a change found: a readout
  that ticks every 20 frames had raised even the lower part of its distribution, and its ticks of one or two segments
  did not stand out. GIMBAL's azimuth, under `symbology --method atflir`: 12 of 13 ticks within a frame, none false (was
  9); GOFAST's change where no tick is goes. Its cost: PR27's one box of scene gives 40 changes over 600 frames (was 19).
- **Letters for the suggested readings** (`symbology --method atflir --letters BOX=TEXT`, and the words given in `--read`
  for the field of view and the camera): templates from text a person has read once, cut at the display's pitch where
  the blur joined its glyphs, and each field read by the ATFLIR's grammar (`atflir.GRAMMAR`: the azimuth's digits and
  then L or R). Letters matched beside the digits everywhere outscore them on true digits, so they are not. FLIR1's
  azimuth side is suggested right on 10 of 11 hand-read stretches (`?` on the other, none wrong), and its digit on 10
  (was 8; glyphs the blur joined are now cut at the pitch). The mnemonic is not read: `NAR` comes out `N??`.
- Tests: `test_camera` (a whole case drawn and run with `--fields`; text against a border and a redaction box on a
  moving scene; letters from fixed text and a joined word); goldens: FLIR1's mnemonic box, its azimuth's side, GIMBAL's
  ticks read off every frame (they had been read off every tenth).
- `versions`: frames held in every copy are "the recording's, or those of a copy every one of these was made from":
  DVIDS's renditions of one upload all carry its encoder's holds (PR149's every 4-5 frames).
- Tests: `test_camera` 90 checks (was 68): a zoom then a change of field the object cannot show; a field the picture
  did not follow, contradicted; an ATFLIR display whose mnemonic and zoom change; a clock and a readout in one font.
  Goldens: FLIR1's fields; FLIR1's clock as templates (the azimuth's digit suggested right on 8 of 11 stretches);
  `atflir` on GIMBAL and GOFAST against hand-read ticks (GIMBAL's azimuth 9 of 13, GOFAST's 5 of 6 and its elevation 3
  of 3, held at what it does now).

Merged from the branch `beat-controls` on 2026-10-20 (`docs/history/handoff-beat-controls.md`), readings in `flicker` and the report for
ROADMAP 0.3 objective 4 (`docs/method.md` §18). None changes a call, a gate or a headline:

- **Look-alikes that are bands** (`LOOKALIKE_BANDS`, `fold_band`): an aircraft's 400-Hz power as recorded aircraft
  sound has it (398.41-401.27 Hz: 8.41-11.27 Hz at 30 fps), a lamp on it, a bundle of candles near 10 Hz, a sky
  lantern's 4.7-8.7 Hz; rotors, propellers, multirotors and a cryocooler's drive, which fold over the whole band at
  video rates, are listed and mark nothing, and the notes say once that frequency excludes none of them. A beat inside
  a band is marked with it ("inside the band of ..."). **More beats now carry a look-alike mark**: most bird beats sit
  inside the lantern's band, and PR077 and PR088's object 2 inside the heard bus's.
- **Steadiness against a clock** (`steadiness`; the information-theory survey's D2): the pieces of the stretch an
  object was followed over, fitted by least squares and compared in their Cramér-Rao bounds, against 200 steady beats
  planted at its frequency in its own noise; `fields["steadiness"]`, the text report and the look-alike note. About
  1.2 s a beat.
- **A flame in the bottom line** (`report.flame_said`): where a beat is inside a flame's band, the report's bottom line
  says a flame flickers there with its own phase, so neither the beat nor members out of step tell it from a wingbeat,
  and which way the group's rigidity (`groups`) points -- lanterns on one wind keep their places, a flock rearranges.
  The headline is not touched.
- **`flicker --scene-shift`**: the scene's own motion at each beat (a cooler's or a gimbal's jitter), every frame
  registered by Lucas-Kanade against the stretch's mean frame (frame to frame where it pans), with 0.05 px planted at
  the beat as its test and the object's own centroid beside it. Synthetic: a 0.3-px jitter read 0.300 px, a still scene
  0.0002 with the plant back at 0.998. PURSUE: PR077, PR135 A and PR41 0.0002-0.0015 px, plants back at 0.98-1.14,
  their own centroids 0.18-0.75 px: no jitter at their beats. Off by default: it reads the stretch twice more.
- `pictures()`: an attempt to read held pictures by the object's own motion (the Svanström and Sphere chains, which it
  misreads) lost PURSUE's real holds and was dropped; the rule is as it was, its misreads in its docstring (method §18).
- A test's premise changed: `test_measurement`'s beat "clear of every look-alike" was 8.5 Hz, which is now inside two
  bands; it is 3.5 Hz.
- Case files made before this will not `share rerun --strict` to their numbers once it merges: the new fields are
  differences to `rerun`. See the handoff.

## 0.3.2 (2026-10-19)

**Known issue, on Windows only** -- as this went out, the Windows runner failed two of the window's checks of
opening another video while the last is on its way in. Found the same night to be the test's, not the window's:
there the next video opened and stayed, as it should, but the runner had saved all of the first video's frames in
a second, before the stop came, which the check did not allow for, and the next check then found nothing to stop.
The test was fixed after the release (tests are not in the package); nothing in 0.3.2 changes.

Four things in the window (Jacob, 2026-10-19):

- **Where the sound plays**, in Edit → Preferences…: "Play the sound on" lists System default and then each output
  ffplay can play to, by the names its SDL gives them, with "Play a test sound" (a short tone there, and the page says
  whether it played). Remembered. SDL opens the output named in `SDL_AUDIO_DEVICE_NAME`, by its own name to the letter,
  so the names come from the SDL library ffplay is linked against (asked in a process of its own), and where SDL is
  built into ffplay -- the Windows builds -- from the sound endpoints' names in the registry; on a Mac where the library
  is not found, from system_profiler. One the player refuses (unplugged since, or named otherwise) is played around:
  the sound starts again on the system default. One chosen that is not connected now stays the choice, and the page
  says so. Checked in two containers with two pretend outputs: Ubuntu 24.04 (SDL2 2.30) and Fedora 44 (sdl2-compat
  2.32 over SDL3 3.4), each output reached and an unknown name played around.
- **The graphics card (GPU)**, in Preferences too: the cards that can compute -- dedicated ones first, named as sold
  -- and "None: the CPU only"; greyed out where there is none, saying so, and naming a card that is there but cannot
  compute. A card can compute where Vulkan lists it as a GPU (Linux, Windows), where it is NVIDIA's with CUDA's
  library, or where Metal runs on it (macOS). A server's management chip, a virtual machine's screen and a card on
  Windows' basic driver are not counted at all. On merlin the FirePro 2270 (TeraScale 2, on the radeon driver) is
  found and not offered: the only Vulkan device there is llvmpipe, the CPU. Nothing uses a graphics card yet: the
  choice is remembered for when something does (`gpu.py`).
- **A control that cannot be used is grey.** The window's palette gave every state the same colours, so a disabled
  menu entry (Undo with nothing to undo), drop-down or button without its own style looked like one that could be
  used; they now take the grey the quiet buttons already used when disabled.
- **Opening another video while one is on its way in stops that one first.** File → Open, a drop or a recent video
  while the last one's segment was being chosen, or its frames saved, opened the new one inside the old one's wait --
  and the old one then came back over it once its own wait was over. Now the old one's question is answered no, or its
  wait cancelled, and the new one opens once it has gone. The window is also drawn empty, saying what it is opening,
  before the next file is looked at: the old video's last frame stayed on the screen until the next page was drawn.

**The command beside the bar** (Jacob, 2026-10-19: "when the progress bar is working, I'd also like a colored oval
box to display the CLI command being invoked; not the full command, just the first word after mcdonald"). Wherever the
window shows a moving bar, an indigo oval to its left names the command that does the same from a terminal: `look`
while Find looks, `mark` while it follows, and while it measures the stage under way's own command (`tracksheet`,
`layers`, `groups`, `flicker`, `tether`, `integrity`...; `run` for the parts that have none) -- on the three steps, the
one-press card and the queue of several objects alike; `mark` while a video is downloaded or its frames saved, `audio`
while its sound is read, `share` while a shared folder is measured again. The window calls the code those commands
call, not the commands, so the oval is the name to look up. `stages.COMMAND` holds a command for each stage, and
`run_case(started=)` says which stage has begun.

Three new commands, merged from their branches on 2026-10-19 (command line only so far; no page in the window yet;
README-technical has an example of each and what each cannot do):

- **`mcdonald stabilize`** holds a screen filmed by a phone still: one homography a frame from the display's own
  drawing, and the display's video written out (frame n = frame n) for every other command to run on. `--to-clip`
  carries a track made on that video back onto the clip. The fifth tranche's six Oman clips hold. `docs/method.md` §14.
- **`mcdonald aspect`** asks whether an object looks the same from every side: does its brightness or size follow its
  heading? A sphere's do not. It needs no range, field of view or beat. `docs/method.md` §15.
- **`mcdonald waves`** reads the sea as a ruler: metres per pixel from the dispersion of the waves a clip shows, with
  no field of view, range or telemetry, along the line of sight unless the depression is given. PR149 passes; most
  PURSUE sea is refused, saying why. `docs/method.md` §16.

## 0.3.1 (2026-10-19)

From a tester's runs on a Mac with 0.2.20 (PR44, opened at 30-56 s; 2026-10-18 and 19):

- **The report can be saved as one file.** "Save as PDF…" at the top of the report's page in the window (and of the
  list of a video's objects) writes the whole report as a PDF with its pictures in it, where the person says; before,
  the page had only "Open the folder" and "Back to the video". `mcdonald report CASE.json --pdf [FILE]` writes the
  same file (`<tag>_report.pdf` beside the case unless a file is named; with `--index`, the list's). The PDF is the
  page's words in the page's order, set for paper by the same function the page uses (`paper.dress`): every folded
  part open, each picture no wider than the text, a long picture in page-high strips, and a track sheet too large for
  paper named, not printed. Letter or A4 by where the computer is.
- **The report says the segment chosen**, at its top, in the video's time as the segment step shows it ("Segment:
  0:30.00 to 0:56.00 of the video, 26.0 s (frames 901–1681)"), and the frames measured where they are fewer: an object
  is measured over the frames round its track. The case file keeps it (`segment`, outside what `share rerun`
  compares); the list of several objects says it too.
- **A report and its card say the same.** The tester's cards said "A bird is the leading explanation" and the report
  "doesn't say bird at all". A card reads its case file by the running version's rules; the report is the file written
  when the case was measured, and a report from before 0.2.14 names no bird (the same segment measured again on 0.2.20
  finds no beat at all, so most likely those cases were older). The report's page now writes the report again from its
  case file wherever this version would word it otherwise (`report.written_again`, what `mcdonald report CASE.json`
  does), and a case keeps the version that measured it (`measured_by`): the report and the card say "Measured with
  mcdonald X, and read with Y ... Measure it again to have this version's own numbers" where they differ.
- **The list of several objects leads each object with its report's conclusion**, where a bird is named; it showed
  only the bottom line, which never names one.
- **The size-and-speed figure has the birds on it, and no k.** A band for a bird's size (about 0.2-2 m across the
  wings) is drawn with the weather balloon and the fighter jet, and in the accent, said as the object's own, where its
  brightness beats like a bird's. The axes are named in words -- size, speed across the line of sight, distance to the
  object -- and a known scale is named by its field of view: the equations with k and ωR are gone from it (they stay
  in the report's table of variables).

## 0.3.0 (2026-10-19)

ROADMAP.md's 0.3, "the beat, held to account; the reference cases as files", as the maintainer scoped it on 2026-10-17:
the goldens green; the flicker gates decided by evidence; a case file for every video of the two papers that reruns to
its numbers; the beat sweep reproducible from the repository's tools; and every frequency with its error. The roadmap
itself is new (`ROADMAP.md`, 2026-10-16): one theme a minor version to 1.0. What 0.3 leaves for 0.3.x: the sky's rhythms
in the look-alike table, the beat in the position, the report's grade and checklist, and levels.

### The beat, held to account

- **Every frequency has its error, and the codec's mark and the members' independence are held to it**, not to the
  resolution (ROADMAP 0.3, objective 2; the information-theory survey's D1 and D6; docs/method.md section 12). Until now
  a peak within 1/T of a codec line was "at the codec's line": 0.5 Hz on a 2-s window, so on the 93 of 112 sensor videos
  whose codec puts a line at 7.49-7.5 Hz no window passed from 7.0 to 8.0 Hz, the middle of the bird band, and the
  planted beats were moved off the line, so their completeness never showed it.
  - `flicker.hz_error`: a block bootstrap in the curve's own residual (200 resamplings in 0.5-s blocks), never under the
    Cramer-Rao bound or the spectrum's own step. Planted in grain, the truth falls within three errors 97-100 % of the
    time above the detection threshold. Every object's peak, window, pair and reported beat carries `hz_err`, and
    `mcdonald flicker` and the finding print it ("7.39 ± 0.02 Hz").
  - The codec's mark (`at_line`): within 3 errors of the line, which has no width of its own. A rhythm on the line is
    marked every time; a strong beat 0.25 Hz beside it in a 2-s window, 0-7 % of the time (100 % before). The rhythms
    locked to every k-th frame in the look-alike table are held to the same error; a supply's, a heard and a held
    picture's rhythm keep the resolution. The one-bit reading and the multitaper's lines use the same mark.
  - Members apart (`common`): by more than 3 of their combined errors over all the pairs judged at once (Sidak: 3.75
    for fifteen pairs), or out of step, as before. Each pair says `apart_z`, `z_needed` and its resolution.
  - `flicker.sliced` (with the slower nulls): beats of 10 and 20 % planted 0.1-0.4 Hz either side of each codec line
    in a 2-s window of each background aperture, and 1 Hz off it as the control, with what the old mark recovers
    beside it (`by_resolution`). `flicker.analytic` (D6): the amplitude a beat needs, in closed form from the noise,
    the frames and the band's look-elsewhere, beside the planted beats (`injection.analytic`, `slice.analytic`) and
    each object (`fields["analytic"]`), with how long a clip must be for a beat of 5, 10 and 20 %.
  - Windows record what the old mark said of them (`codec_by_resolution_hz`, `passes_by_resolution`), and each beat
    how many windows passed by it (`windows_passing_by_resolution`).
  - Moved numbers. PR135 (the golden): the whole-track frequencies are unchanged and now carry errors of 0.02-0.11 Hz
    against a resolution of 0.20. The windows that pass went from 0 to 9, 3, 9 and 7 of 14 for A, B, E and F (the
    four within half a hertz of the line) and from 4 to 14 and 10 for C and D. Where a window is clearer than the whole
    track the stage reports it, so E is reported at 7.90 ± 0.07 Hz (its whole track 7.69 ± 0.03, the paper's 7.64), C
    at 8.02, D 7.09, F 7.74. The golden now holds the paper's whole-track rates to the stage's whole-track peaks (all
    within 0.06 Hz). B's one-bit reading is clear of the line; F's still is not. One pair went the other way: D-F, 0.475
    Hz apart, 3.5 of their errors, under 3.75, and 38 degrees in phase, is no longer apart by frequency (the flock is
    still theirs). The saved-curve controls give the same calls as before: the Galileo birds and PR135 beat; PR23,
    PR055, PR071, WA9ONY-5 and PR144 do not. On real data the mark cuts both ways: strong beats beside the line are
    freed, weak ones whose frequency is poorly known are held (PR073 o00's 8-Hz windows, ±0.24 Hz).
  - The codec slice's worklist (D3), through the new mark, the continuum null and the encoding control: by the stage's
    rule none of its ten objects is called -- the mark was not what refused them, their windows fail the background's
    floor; by the paper's rule seven are (PR085 o04/o08/o11, PR098 o06/o08/o58), candidates for a look.
- **The flicker gates decided, and the bird headline held to a beat that comes back** (the maintainer, 2026-10-17:
  ROADMAP.md's decision 6, on a gate study of 760 saved curve sets with the held-out third left out; docs/method.md
  sections 7, 8 and 13). `GATE_ASTRO` and `GATE_SEIS` stay off and their tests stay reported readings: the
  astronomer's gate lost 4 of 27 known birds' beats and none of the 3 false alarms among 2,887 background apertures
  judged as the object, the seismologist's lost 3 birds to remove 2 of them, and alone each passes 58 % of those
  apertures. The report now names a bird (or a flock) only from a beat that **comes back** -- the whole track beats,
  or two passing windows that do not overlap agree within 0.5 Hz (`flicker.apart_windows`; each beat's `whole_passes`,
  `windows_apart`, `comes_back`). A beat in one stretch is said as one, in the conclusion, the summary and the bottom
  line, and the flicker finding adds "that is one stretch". On the same curve sets the rule keeps 25 of the 27 birds'
  headlines (it loses PR085's and PR088's Table 1 bout-flappers, which the paper's rule calls over the whole track)
  and drops 17 of the pass's 46 one-stretch calls. A case from before the rule has no mark and reads as before. Run
  once, after the decisions, on the held-out third (441 objects in 29 videos, never tuned on): the stage calls 27 (6.1
  %, against 6.4 % on the tuning set); their background apertures pass as the object 3 times in 1,657 (0.18 %, against
  0.10 %), and neither gate would have removed one; the headline rule keeps 7 of the 27 and drops 20 one-stretch
  calls, 15 of them in LLE-PR002, a phone video the whole-video pass had marked as likely noise.
- **The held-out third** (the ideas bank's D5): `tools/sweep/holdout.py` drew 42 of the sweep's 126 videos on
  2026-10-17, by release, with a hash anyone can repeat (`tools/sweep/holdout.tsv`), before any of the gate work; the
  videos the gate work needs by name (goldens, controls, reference cases, the codec slice's worklist, the headline
  rule's two examples) were not eligible.
- **The bird paper's method, in the flicker stage** (the maintainer, 2026-10-16: "It is fine to use the paper's aperture
  and nulls"; docs/method.md section 10). The reference case files measured with the toolkit's own defaults called 11
  of the 19 Table 1 objects beside PR135's six at the paper's frequency and refused 8, which the paper had measured its
  own way. Each piece of that way is now the stage's:
  - `--aperture R[,R1,R2[,BG]]` (`flicker.fixed`; a row of the known-quantities table, so `run`, `flicker` and the
    Measure form all have it): a disc of the object's own size and its ring, never re-centred, in place of the aperture
    that follows the object's size -- where a flock's members fly close, that one takes in its neighbours.
  - The continuum null (`flicker.continuum`, `fields["continuum"]`, printed by `mcdonald flicker`): the peak against a
    power law fitted to the curve's own spectrum, against 2,000 noise curves of that continuum; its original code
    reproduces the review that judged Table 1 exactly, and the port agrees with it on every verdict.
  - The planted-dot encoding control (`mcdonald.planted`, new; `fields["encoding"]`): constant dots like the object,
    planted in the clip's own frames and grain, encoded with libx264 like the clip (on one thread, so that it gives one
    answer) and measured as it is; the encoder makes a beat only where the dots carry a line at it and the beat is under
    three times that line. It decides where one object's beat sits at the codec's rhythm, which the stage had left
    undecided ("nothing tells the two apart"): measured alone, PR135's B (7.38 Hz against the codec's 7.49) is its own,
    the dots reaching 0.4 % there against its 22.5 %. About 20 s, in that case only; without libx264 it says so and
    decides nothing.
  - `--avoid TRACK.csv[,...]` (`flicker.clear_offsets`): the background apertures keep clear of the other tracked
    things in the frame; measured one by one, PR135's E and F had theirs on neighbouring birds. Only when asked, so
    that an object in a queue still gives what it gives alone.
  - `--beat-rule stage|paper` (`flicker.RULE`, per measurement): how a whole curve's beat is judged (`whole_passes`).
    `paper` is the paper's: the continuum null, the background apertures' amplitude at the beat's own frequency, and the
    encoding control; the 2-s windows keep the stage's tests under both. **The stage's rule stays the default, decided
    by the controls** (1,201 saved curve sets): the background apertures judged as the object pass 0.15 % of 4,700
    times by the stage's rule and 2.0 % by the paper's. The paper's rule is for an object someone has looked at, as the
    paper used it.
  `mcdonald run` records `--aperture`, `--beat-rule` and `--avoid` in its command, so a case reruns as it was made.
- **The astronomer's tests** (from the astronomy methods survey, its ports 1-4; module docstring item 7), each in the
  fields, printed by `mcdonald flicker` and said in the notes where it disagrees with a beat the stage called:
  - `fields["astro"][track]["lombscargle"]`: the strongest beat again by the generalised Lomb-Scargle periodogram
    (VanderPlas 2018; astropy's exact method's numbers) over the frames that are samples -- a held picture or a frame
    the object was lost on is a missing sample -- with Baluev's (2008) false-alarm probability over the band, and the
    sampling's own rhythms read off its spectral window.
  - `["scramble"]`: the curve's strongest held against 200 copies of itself scrambled in 0.25-s chunks (Thompson et al.
    2018; Theiler et al. 1992), said above 4 Hz, where the scrambling does not also destroy the slow wander.
  - `["common_mode"]` and `["pixel_phase"]`: the frame's own level and contrast and the background apertures' common
    mode (SysRem, Tamuz et al. 2005), and where within its pixel the object sits, regressed out of the object's curve,
    with its beat before and after.
  - `fields["controls"]` and `["false_alarm"]`: every background aperture put through the object's own tests as if it
    were the object, so what passes is a false alarm by construction; `["injection"]`: beats planted in them at 2, 5,
    10 and 20 % across the band, the completeness. With the slower nulls, which `mcdonald flicker` runs unless told
    `--no-nulls` (`mcdonald run` does not: the method note had said it did).
  - `fields["fold"]` and `<case>_fold.png`: the frames folded on the beat into a bright and a dim half (epoch folding;
    Kepler's difference image), their difference saying where in the picture the brightness that beats is.
- **The seismologist's tests** (from the seismology methods survey, its ports 1, 3, 4, 6, 8 and 11; item 8), likewise
  reported: the multitaper spectrum with the harmonic F-test at the beat, over the stretch and in 2-s windows
  (`fields["seis"][track]["line"]`, `["line_windows"]`: a wingbeat's wandering rate is no stationary line over a whole
  track, and is one within 2 s); the coherence with each background aperture and the frame's level and contrast
  (`["coherence"]`); the noise as a distribution and the centile the object's windows sit at (`["noise"]`,
  `<case>_noise.png`); the Sompi method's lines, a frequency and a decay from a few cycles (`["sompi"]`), which also
  reads a track of 20-59 frames too short for the stage (`fields["short_record"]`); the comb and the glide of the
  fundamental (`["comb"]`, `["glide"]`); members' phases held together, with the array F-statistic
  (`fields["in_step"]`); the fold by phase (`phase_inside`, `phase_outside`); and the one-bit reading (`["onebit"]`).
- **The look-alikes** (the SETI methods survey's first port; docs/method.md section 9): a lamp on 50-Hz mains, an
  aircraft's lights on its 400-Hz power and a video at 30 frames a second fold to 10 Hz (9.19-10.39 at 29.97), where
  small birds beat. `flicker.lookalikes` is the table for a clip -- the supplies and their lamps folded through the
  frame rate (`flicker.alias`), a rhythm locked to every third to sixth frame, the held pictures' cadence, and the
  rhythms its own sound carries (`audio.heard`) -- in `fields["lookalikes"]`; a beat at one is marked with it, not
  refused, and the finding and the notes say what tells a supply's line from a wingbeat.
- **Frames lost at the troughs of the object's own beat are kept**, where they are its troughs (the maintainer,
  2026-10-15; PR097's dark dots, beating at 25-60 % of their brightness, fall under a quarter of their level at every
  trough, and the guard built for PR23's hot roof refused the clearest of them). In two halves, calibrated on the 142
  objects of the whole-video pass that the stage had refused for lost frames: troughs are suspected from six short runs
  or more in the lower half of the curve's own strongest beat (`flicker.lost_at_beat`, `LOST_RUNS` 6), and kept for good
  only where the beat the stage then finds is theirs, within 1 Hz of their frequency or its double
  (`flicker.at_the_troughs`); for every other track the frames are lost, as before. PR097's dots keep their beats
  (6.94, 6.69 and 2.34 Hz); PR23's roof crossing and the WA9ONY-5 balloon say what they said before.

### The reference cases, and reproducing them

- **`mcdonald share rerun FILE.mcdonald`** (`mcdonald.rerun`): every object of a shared file measured again by the very
  command its report records -- the same marks or track, frames, known quantities, polarity, aperture, beat rule, the
  other objects kept clear of, skipped stages -- into a fresh folder, and the new report held against the file's,
  number for number (paths by their file name; a float within one part in a billion); exit 1 where it does not rerun,
  and with `--strict` a report that tracked nothing does not count. The check every reference case is held to, so that
  anyone who installed the package can reproduce a case; `tools/rerun_cases.py` in the repository is the same, looking
  in the reference-data folder too. In the window, a shared file with measured objects has **Measure it again** on its
  card: the objects measured in a thread behind a wait's card, and the card then says whether the numbers come back the
  same.
- **The reference case files** (ROADMAP 0.3, objective 8): a `.mcdonald` file in the reference-data folder's `cases/`
  for each of the 14 videos the two papers rest on -- PR113, PR149, PR43 and PR144 (the Technical Note), PR135 and the
  nine other bird videos of the Scientific Reports Table 1 -- measured the paper's way and made with this release; each
  reruns to its numbers under `mcdonald share rerun --strict` (the folder's README has the table against the papers).
  The reference-data folder holds the nine other Table 1 videos (PR41, PR44, PR077, PR079, PR085, PR088, PR097, PR099,
  PR141) for them.

### The beat sweep, from the repository's tools

- **`tools/sweep/`** (ROADMAP 0.3, objective 9): `sweep.sh WORK` runs the whole-video beat pass through Slurm from
  nothing but the package and the videos. `windows.py` finds each video by the release's file name in the package's
  catalog (downloading it into the storage folder the first time) and cuts it into windows of 400 frames overlapping by
  30; every frame is extracted once (`extract.sbatch`); Find runs over every window (`propose.sbatch`); each video's
  proposals become objects, each linked from Find's own marks and put through the flicker stage (`post.sbatch`,
  `post.py`, `collect.py`); `summary.py` writes the candidates and the strict list, leaving the held-out third out
  until told `--held-out`; `review.sbatch` measures the strict list again by the paper's rule; `cadcheck.py` asks
  whether the encoder or the cadence makes a beat. Run on PR23 and PR073, it cuts the pass's own windows and finds its
  objects exactly.

### The sound: `mcdonald audio`

- **`mcdonald audio VIDEO`** (`mcdonald.audio`; the aviation survey's Av3, brought forward from 0.8 at the maintainer's
  word; docs/method.md section 11): what a video's sound track records, read as an accident investigator reads a
  cockpit recording -- the codec's frame products (named first: they look like machinery), the video's frame comb and
  field rate, an aircraft's 400-Hz power or the mains as a clock on the playback speed (read at full resolution from
  up to three 30-s pieces, a line on two combs counting for neither, every bus said against 400 and 400/1.001),
  sidebands and a tape's wow, any other harmonic series as something turning steadily, and, against a small table of
  airframes whose propellers' speed in flight is sourced (the T56 C-130, the C-130J, the H-60), the airframe, named only
  with its second tone at a measured ratio: an MQ-9 heard from the ground puts its blade-pass over a T56's. Silence is
  NO POWER (exit 5). On PURSUE: PR117-PR119, phone captures of an AC-130's display, are a T56 gunship in flight (67.76
  Hz, second tone at 8.129x), not the AC-130J of AARO's description; PR106/PR107 carry the bus at 399.66/399.74 Hz;
  PR113 carries the NTSC field rate (59.944 Hz) and the mains (60.011 Hz) apart. Planted in 35 real tracks (3,150
  runs): found at +18 dB 76-92 %, at +24 dB 79-97 %; no airframe ever read as another; decoys read as an airframe in 4
  of 1,260 runs. Every heard rhythm is folded through the frame rate into flicker's look-alike table: PR117's propeller
  sits at 7.75 Hz, where birds beat.
- `--flyover LO-HI [--rest HZ] [--temp-c C]` (`audio.flyover`, `audio.pass_of`): a source passing the microphone, its
  speed and closest range from the Doppler curve of its tones (Ferguson 1992). Against ADS-B on AeroSonicDB (148
  fixed-wing propeller passes): 75 pass its own checks, and their closest range over their altitude is 0.92 (16-84 %
  0.66-1.19).
- In the window: **Measure → The sound of this video…**, a page that leads with one plain sentence, the picture of the
  sound (saved in the results folder) and, folded, the command's own words and **A source passing the microphone**
  (the flyover, worked out in a thread, `mcdonald audio --flyover`'s answer to the letter); a **Measure the sound** card
  in the right column when the video has sound, teal until measured, then ticked and grey; and the sound played with
  the picture (ffplay, which comes with ffmpeg) in the player and while choosing the segment, from the frame on the
  screen and at the player's speed, its speaker beside the stop button.

### The window

- Measure's optional part offers to keep the apertures beside the object clear of the other objects followed in the
  video (the command line's `--avoid`), shown only where there are others and not ticked unless asked. With
  **Measure it again** and the flyover above, what this release added to the commands the window does too.

### Tests and CI

- The no-video suites run on GitHub's Linux runners on every push to main and every pull request
  (`.github/workflows/suites.yml`), and on demand on Mac and Windows: nine suites, as `tools/suites.sbatch` runs them,
  with `test_audio` (it had never run there) and the new `test_sweep`. On this release's tree, through Slurm:
  measurement 389, reduction 201, published 32, tether 24, audio 54, cli 105, share 25, sweep 10, gui 653 checks, and
  golden 70 on the real clips; and the Mac and Windows runners before the tag.

## 0.2.20 (2026-10-15)

- A crash in the window on a Mac, from 0.2.19: Measure stopped the program right after the track sheet's question
  (on GitHub's Mac runner in three runs of three; 0.2.18 and 0.2.17 passed). Python's cycle collector runs in
  whichever thread is allocating, and it freed a closed Preferences page -- 0.2.19's page referred back to itself --
  in Measure's thread; a Qt widget destroyed outside the thread that made it is a crash. The page no longer refers
  back to itself, and while there is a window the collector runs only in the window's thread, from a timer, as
  pyqtgraph does (`mark_qt.Collector`): any other widget caught in such a cycle is now freed safely too. Tests:
  `drive_collector` (no collection outside the window's thread through the whole drive; 76 on 0.2.19) and a check
  in `drive_preferences` that the page is freed when it closes.
  The Windows runner, which had crashed at the same place now and then since 0.2.15, passed three runs of three.
- A shared file's stretch, played from its card, stops on its last frame even when the window was held up while it
  played; it went past it (the Mac runner: frames 3-9 stopped on 10), since the player's catching up stopped only
  at the end of the part. Tests: in `drive_sharing`, the window held up on purpose (stopped on 21 before).

## 0.2.19 (2026-10-15)

- The file dialogs open where the person last looked (Jacob, 2026-10-15: "when I open a shared file (or video), can
  the file chooser remember where I last looked?"): **File → Open a shared file…** starts in the folder the last
  shared file came from, **File → Open marks…** in the last marks folder, and the video dialogs (File → Open, and
  "where is this video on this computer?" when a shared file's video is not found) in the folder the last video was
  chosen from, as File → Open already did. A remembered folder that is no longer there is ignored. Tests:
  `drive_remembered_folders` in test_gui.
- Boxes in the right column are only as tall as what they hold (Jacob, 2026-10-15: "Only make the box as tall as
  needed for the content. General design principle for mcDonald"): the "Saving the frames as pictures" and
  "Downloading" cards filled the column's whole height while a video opened, and in a tall window the three steps of
  Advanced grew with the spare room (175 pixels for 120). Opened, "Mark the object by hand" still lets its table of
  marks take the room. Tests: `drive_boxes_fit` and a check in `drive_one_window` in test_gui (`too_tall`, which
  every framed card of the column is held to).
- **Edit → Preferences…** (Ctrl+,) in place of the Preferences menu (Jacob, 2026-10-15); on a Mac, Qt puts it in
  the application menu as mcDonald → Settings, where a Mac's own programs keep it. The page has a section for each
  setting, for more to be added: **where data is saved** (the folder, the room there, and Change…, as on the first
  screen; it says that nothing already saved is moved) and **CPU cores**, as before. Its way back, and Help's
  pages', says "Back" rather than "Back to the video" when no video is open. Tests: `drive_preferences` in test_gui.
- A video downloaded and then saved as pictures shows the two waits one under the other, as the steps they are
  (Jacob, 2026-10-15): once the download is done its card stays, quiet -- grey, a tick, "Downloaded PR113", where
  the video is kept -- and the frames' card comes under it; both go when the frames are saved, or at once if the
  person stops (no segment chosen, Cancel, an error). Tests: in `drive_getting_in` in test_gui.

## 0.2.18 (2026-10-15)

- One file to send someone so that they go on where you left off (Jacob, 2026-10-15): **File → Share for review…**
  writes `<tag>_<who>_<date>.mcdonald` -- the video's results (marks still saying who placed them, tracks, every
  object's folder), the part to open, the stretches to look at, and a thread of notes, each with who wrote it and
  whether a person or an agent did. The video is not in it: it is named by catalog name, file name, size and
  SHA-256, and found (or downloaded) on the other computer, which says whether it is the same file. **File → Open a
  shared file…**, a drop, the first screen's third button, or `mcdonald mark FILE` opens it into a folder of its own,
  with the part, the marks, every object's track, and a card in the right column: the thread (newest first), a
  button per stretch that plays it and stops at its end, the attached figures, and a box whose button saves the
  answer as a file to send back. `mcdonald share make|show|open` does the same from the command line, `--object
  LABEL=TRACK.csv` for an agent with tracks alone. Unpacking takes only data and pictures and refuses a name that
  would land outside its folder. Tests: `tests/test_share.py` (16), and `drive_sharing` in test_gui (8).

## 0.2.17 (2026-10-12)

- The window: no right column until a video is open, so "Measure the object" is not on the home page. Choosing
  the segment, the player is on the left and what is asked -- the segment, how many objects, what else is known,
  the space it needs, Open -- is a card on the right, "Select the video segment".
- A brightness beat at a wingbeat's rate (one bird, or a flock) is labelled "Beats like a bird" in place of
  "Tentative conclusion": in the report, the command line's summary and --json, and the window's card, where its
  badge is a drawn bird.
- A most for the CPU cores: `mcdonald --cpus N`, and Preferences -> CPU cores in the window, remembered. Every
  stage's workers stay within it.
- Fixed: the flicker stage heard a video's hold cadence as a beat. PR34 is 10 pictures a second shown at 30 fps,
  each picture held three frames; the stage reported "a beat at 5.02 Hz (and at 10.03, its double), 31% of its
  brightness, 6 of 8 windows" -- the cadence and its half -- "clear of the codec's rhythm", as the codec check
  looks only at the encoder's anchor frames. The stage now finds the held frames from the frames it already reads
  (`pictures`: a frame is held where it differs from the one before by under 0.2 of the typical change between
  pictures, the 80th percentile -- held frames differ by the encoder's noise, 0.01-0.05 grey levels on PR34, and can
  be most of them), carries the picture rate, and hears a beat only below 0.8 of that rate's Nyquist frequency
  (PR34: 10.2 pictures a second, beats heard up to 4.1 Hz; no beat). `fields["pictures"]` = {rate, held, top_hz};
  the finding says when a strongest peak is above it. PR44 (15 pictures a second) keeps its 3.06 Hz.
- Fixed: a beat heard near the Nyquist frequency. PR27 passed six 2-s windows at 13.5 Hz, 0.9 of the 15-Hz limit,
  on frame-to-frame noise with no rhythm in the curve. A beat -- of the whole track or of a window -- now passes only
  up to 0.8 of the Nyquist frequency (12 Hz at 30 fps; `TOP`), and windows carry `above_top`. PR27: no beat.
  PR41 (6.43 Hz), PR099 (4.90 Hz), PR44 (3.06 Hz) and PR088 (10.3 Hz) are unchanged.
- Not done, and why: a check of the brightness folded on the frame number (a pattern of the recording chain repeats
  with the frame count) was tried for PR088 and withdrawn -- a real beat whose period is near a whole number of
  frames folds just as strongly (a pure 10.28-Hz sine over PR088's 74 frames: 1.32 of its std; PR088: 1.01).

## 0.2.16 (2026-10-10)

- Every CPU: a worker for each CPU this process may use (a batch job's allocation), as far as free memory
  allows (about 100 MiB and 200 bytes a pixel each), where every stage used 10; --procs on groups, flicker,
  tether and symbology too. groups, flicker and symbology's pointer reading now read their frames on a pool,
  tether's on threads, and the static masks on threads. Nothing measured changes: the same numbers to the
  bit on any number of workers.
- New: every case the flicker stage flags with a beat of its own comes with `<case>_beat.png`
  (`figures.beat`), in the style of the PR135 paper's Fig. 2: for each track that beats, its
  brightness deviation over 4.5 s about the stretch reported, beside the background aperture as the
  control, and amplitude spectra over the whole track -- the object's, every background aperture's,
  the codec's rhythm marked, and, where the beat reported comes from a 2-s window, that window's
  spectrum dashed and the window shaded, so a beat heard in one stretch looks like one (PR094's
  4.97 Hz does; PR41's 6.44 Hz stands in the whole track too). Listed in the stage's files, so the
  report shows it under flicker, and among the report's figures. Nothing measured changes.
- Fixed: the flicker stage's aperture was 4 px with its ring at 7-10 px whatever the object's size, so on
  things 15-100 px across the ring lay on the thing, its brightness over the ring came out near nothing,
  and the stage called something anyone could see "lost" and looked for no beat (PR056, PR086, PR116,
  PR47; PR052). The object's extent is now read off its own frames -- its radial profile, a median on
  each ring so that roofs and wave crests beside it do not count -- and a thing wider than the 4-px
  aperture is measured whole: an aperture 1.2 times its extent, a ring and background apertures beyond
  it, re-centred each frame on its own centroid. A point keeps the 4-px aperture, ring and background
  apertures exactly (PR23, PR135's six, Galileo's flyers: unchanged). `fields` carry `extent_px`,
  `aperture_px`, `ring_px` per track, `background_px` and `recentred`; a note says when it happened.
  PR086, PR056, PR116 and PR47 are now tested (no beat of their own); PR41 keeps its 6.43 Hz, measured
  at 12 % of its brightness where the point aperture read 3 %.

## 0.2.15 (2026-10-09)

- Fixed: the flicker stage called PR23 "a bird" from a beat at 2.1 Hz that was one dip -- the
  object lost against a hot roof for seven frames -- read through the running mean, which makes a
  peak near 2 Hz of any slow change. Frames where the object is lost against what is behind it are
  now left out (and listed); a beat must stand over the curve's own slow wander and jitter, fitted
  to its spectrum (one in a hundred curves that only wander pass); a strongest that is only the
  band's edge is no beat; a fundamental is named only from a peak of its own; and the beat reported
  is one that passed. The running mean is the paper's 0.5 s at any frame rate (15 frames at 30 fps
  as before; 30 at 60, where it was 15). Held against PR135's six birds and the five Galileo flyers
  (all keep their beats) and PR23, a pico balloon, PR055 and PR071 (none has one).
- `tests/test_tether.py` runs with the other portable suites: in `tools/suites.sbatch`, on the
  Mac and Windows runners, and in the READMEs' install checks. Nothing measured changes.
- Fixed: the Measure form's own button never asked the track-sheet question (every report made
  through Advanced → Measure → Measure was provisional since 0.2.14); the Advanced line comes back
  under the one button when its run ends short, where its sentence points at it.
- The window's look, reviewed before more testers: dialog buttons without the desktop theme's icons,
  the program named mcDonald in every title, the Mark menu in sentence case, one accent for the
  chosen segment and a proposed path, the frame said once on the control bar, the wait card
  counting frames.
- What is known of the video is asked for: on the segment step, folded under the count ("Do you
  know anything else about this video?": how wide the camera sees, how far away the object is, a
  thing of known size measured on the player, the speeds a report gave), remembered for the video
  and used by the one press; and on the report card when the report could not give a real speed
  ("Add what you know", then "Work out the speed", nothing measured again). On the command line,
  `mcdonald report CASE --fov ... --range ...` (and `--forget`) does the same; the numbers are
  `run`'s when told the same from the start. A case keeps what it was told (`known`).
- A speed from a thing of known size is now the report's conclusion and is in its bottom line,
  where both had said that nothing converts to a speed.

## 0.2.14 (2026-10-08)

- One window: pages over the video in place of pop-up windows (the start screen is the one
  dialog, and the home page); one button that finds the object, follows it and measures it,
  with Advanced revealing the three steps; the report leads with its conclusion.
- More than one object in a video: ticks on Find's rows, or `run --each DIR` on folders
  `object-1`, `object-2` …; a case and a report for each, one list of them, and every track
  drawn on the video in its own colour.
- How many objects are looked for: the segment step asks, and `run --each --objects N` holds the
  count against what was followed; a group of points is split into its members, each followed
  over its own frames, and a flock of birds is named in the report.
- `mcdonald tether`: is something tied to the object, and does it swing? A pendulum period
  becomes metres of line; a stage of `run`.
- The window's look audited: one accent colour, one button style, a column to read in.

## 0.2.13 (2026-10-05)

- Find sees the slow crawlers in a still scene: a still-scene pass in `look --propose`.

## 0.2.12 (2026-09-29)

- The beat (a periodic brightness or size change) is measured in windows along the track,
  named by its fundamental, and shown in the report.

## 0.2.11 (2026-09-27)

- The link follows an object by its motion when no spot size holds it (PR43's streak links).
- The link's gate at the marks grows with the spot size.
- Registration: the ZNCC variance is computed in float64, and the second pass runs once a
  window, not once a pair.
- Ready for Windows: every file UTF-8, a download that cannot start says why, and a Windows CI job.
- Help -> About and the README say where to donate (Project Janus at Blue Marble Space).

## 0.2.10 (2026-09-26)

- Six speedups that give the same numbers: Follow 74 s -> 8 s, Measure a quarter shorter, the
  window's start halved.
- The window fits the screen and remembers its size, shows notes as a toast, lists recent
  videos and takes dropped files, and never waits on the network.

## 0.2.9 (2026-09-26)

- Step 2's track-check lines, shortened.

## 0.2.8 (2026-09-26)

- Progress lines name every step in one to three words.
- Open by catalog name: the question on two lines, with the three ways to write a name.

## 0.2.7 (2026-09-25)

- The applications-menu entry starts this install's window, not the first one on the PATH.

## 0.2.6 (2026-09-25)

- `mcdonald setup` adds the window to the applications menu.

## 0.2.5 (2026-09-25)

- `pip install mcdonald` gives the window too: PySide6 is a dependency.

## 0.2.4 (2026-09-25)

- First release on PyPI: `pip install mcdonald`, no git needed. The repository went public.

## 0.2.3 (2026-09-25)

- Help -> About: version, release date, what it is, the quote, the license.

## 0.2.2 (2026-09-25)

- mcdonald updates itself: the window asks, the command line prints the command.

## 0.2.1 (2026-09-25)

- The version goes up with every change sent out, written in one place.

## 0.2.0 (2026-09-20 to 2026-09-24)

- The reduction: symbology, kinematics, scale, co-motion, figures, and the `mcdonald run`
  driver from a video to a case report.
- `tests/test_published.py` walks every published number it can reproduce.
- The marking window (`mcdonald mark`, `mcdonald-gui`): find the object, mark it, link a track,
  play the clip, measure from the window, with progress and Stop on every long step.
- The command line does the whole marking job with no window: `look`, `mark --set`, `--json`
  everywhere, exit codes.

## 0.1.0 (2026-09-19)

- The measurement nucleus as an installable package: background layers, clip integrity, the
  track sheet, and the catalog adapter.
