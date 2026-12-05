# Doing the whole job from the command line, with no window

For an agent: something that reads text and JSON, can open an image file, and
cannot click. Everything the marking window does has a command, and this is
the job done with commands only, on the clip the package's own tests use for
it — DOW-UAP-PR113, where two marks reproduce the published 142 px/frame.
Every command and number below was run on 2026-09-20 with `mcdonald` 0.2.0.

First, `mcdonald setup --json`: whether ffmpeg, the storage folder, the catalog and the
download route are there (`ready` true), and for each that is not, what would fix it.

Read `docs/method.md` for what the measurements mean and how each one fails.
This page is about driving the tools, and about one thing that is yours to
get right: **which judgments are yours, and how they are recorded.**

## The judgment that is yours

The package's founding claim is that no detector can say which thing in the
frame is the object, and someone looking can. When a person clicks the object,
that is a hand mark. When you place the mark, *you* made that judgment, and the
files say so: a mark placed with `--set` is recorded as `agent: <your reason>`
(`MarkSet.how`), it is never counted as a hand mark (`by_hand()` excludes it),
and that travels into the marks CSV, the automatic track's header, and the top
of any case report built on it — "Which thing is the object was decided by an
agent, not by a person looking at the frames."

That is not a penalty; it is the record. Three things follow from it.

- **Say why.** `--why` is recorded with every mark you set. "candidate 1 of 6
  at 21 px dark on 408; the only compact dark source that moves against the
  graticule" is a reason someone can check. No `--why` leaves a record that
  says only that an agent did it, and the command tells you so.
- **A mark copied from the detector cannot check the detector.** If you set a
  mark at a candidate's coordinates, the link will report that "the track
  passes within 0.0 pixels of all 2 marks". That is circular: the mark *is* the detector's
  position. It still does the mark's real work — it says *which* candidate,
  and a pair gives the velocity — but the residuals carry no information. A
  position you read off the enlarged view yourself is independent; say in
  `--why` which you did.
- **`concerns: []` is not a verdict.** A link with no concerns is one the
  numbers found nothing wrong with. Whether the marks were on the object is
  the one thing nothing here can know, which is why `needs` always asks for a
  look at the track strip. Look at it (it is a PNG), and if you cannot tell,
  say that rather than proceeding.

## 1. See the clip

```bash
# record ids such as PR113 are looked up in the PURSUE list the package carries; a video
# not on this computer yet is downloaded first (progress on stderr). A path always works.
mcdonald look PR113 --out cases/pr113 --json
```

Writes `pr113_look_overview_1_5291.png`: 40 evenly spaced frames of the whole
clip, each labelled `frame N   t s`. Every command here names its folder with
`--out`; without it, results go to `./pr113/`, and those of a segment named
with `--n0/--n1` to its own `./pr113/segment-<n0>-<n1>/`, as the window keeps
them (`look --propose` then prints `--segment A-B` on the lines to take its
rows; `mcdonald segments PR113` lists the segments with results). It does **not** extract the clip (one pass
of ffmpeg, selecting frames by number; about 11 s for this 5291-frame 1080p
clip). `results.frames_shown` lists them. Narrow it with `--n0/--n1`, as many
times as it takes:

```bash
mcdonald look PR113 --n0 380 --n1 440 --tiles 40 --out cases/pr113 --json
```

An object of 25 px in a 1920 px frame is 5 px in an overview tile. The overview
is for finding *when*; the next step is for finding *where*.

### Or ask what moves

```bash
mcdonald look PR149 --n0 1 --n1 120 --propose --out cases/pr149 --json
```

extracts those frames, looks for what moves against the background
(`mcdonald.propose`: the window's Track → Find the object), and writes
`…_look_proposals_1_120.png` — a row for each thing, best first, with a strip of
the clip's own pixels along it. `results.proposals[]` has each as fields:
`rank`, `strength` (`strong`, `fair`, `weak`), `score`, `says`, `frames`,
`dark`, `size_px`, `velocity_px_per_frame`, `against_background_px_per_frame`,
`going_the_same_way` (other things moving likewise at the same time: a layer,
terrain under a pan, a heading tape), `background_all_round` (0 to 1: how much
of the way round it the frame shows background — a compact thing is 0.3 to
0.9, the edge of a redaction block or a stroke of a scrolling symbol near 0),
`track`, `mark_at` and `to_accept`, the `mcdonald mark --set …` command that takes
it; `points`, how many compact points it holds (2 or more: a group, whose marks
would follow the middle of it — ask `mcdonald groups` once it is linked, below);
`scrolling_tape`, true for one of a row of marks that slide across the
screen together, the numbers of a heading or altitude tape; and `pieces`, the
stretches of frames it was found in, as `[first, last]` pairs. A row has more
than one where an object that turned was found before the turn and after it,
and Follow could carry the spot from each stretch into the next: the row is
then one object, and its `mark_at` has marks in every stretch. And `body`, the
stretches of the spots it was seen as at the same time, in the same form. A row
has more than one where a large object, such as a helicopter close to the
camera, was found as several spots at once: its body, its tail and a rotor
blade, say. Their outlines in the picture are then one patch, and the row is
one object. Its marks follow the spot of the row itself. On PR149 the first
is the contact, `strong`; the rest are the ship's masts, `weak`. The list is the
best few; `--more` lists everything that was kept, up to 30, eight rows to a
sheet (`…_2.png` and on). Where every row says `weak` — PR113, a four-frame transit — the order is
little evidence: look at all of the strips, and give a range with a second or
two either side of the object and not much more.

It proposes; it does not decide. **Open the sheet.** If one of the rows is the
object, run its `to_accept` with the `--why` finished in your own words — what
you saw in the strip that makes it the object. The marks are then yours
(`agent:`), as any `--set` mark is: you looked and said yes. If none is, say so
and go on to the next section. A `weak` first row is a reason to look harder,
not to accept: on PR113 the weak rows above the real transit are a scrolling
heading tape and terrain under a pan.

## 2. Ask the detector about a frame

```bash
mcdonald look PR113 --frame 408 --size 21 --dark --out cases/pr113 --json
```

Writes the frame at its own size with the candidates ringed and numbered
(`…_look_f00408_21px_dark.png` — a position in that file is a position in the
clip), and a sheet with every candidate enlarged and captioned
(`…_candidates.png`), which is the one to open. As numbers:

```json
"results": {
 "frame": 408, "t_s": 13.5667,
 "detector": {"size_px": 21.0, "dark": true, "min_resp": 5.0, "static_masks_from_frames": [378, 438]},
 "candidates": [
  {"rank": 1, "x": 1010.88, "y": 313.01, "response": 43.7},
  {"rank": 2, "x": 966.4,  "y": 364.05, "response": 39.2}, ...]
}
```

Each candidate also has `tpl_box`, a box round it for `mcdonald symbology --method
template --tpl-box` (if it is the north pointer's glyph), and `stays_put_on_screen`:
it is on one of `sensor_defects.defects`, the places where a spot holds still
on the screen while the scene moves — a hot pixel of the sensor, symbology the
masks missed, or an object the sensor follows to within a pixel (PR135's
tracking segment has 62). Where the scene holds still they are not looked for,
since the scene's own points would hold still too (`scene_moved`). A row of
candidates across the frame is offered as `caption_rows`: a burned-in caption,
for `--mask-rows`.

On this frame #1 is a compact dark blob and #2 is a graticule tick. **Rank is
the detector's response, not likelihood of being the object** — in the test
clip the strongest candidate is a decoy that never moves. The detector is tuned
to one size and misses an object much larger or smaller outright (at the 9 px
default PR113's object is 71 px from the nearest candidate): try `--size` 5, 9,
15, 21, 31, 45, with and without `--dark`. Compare frames: the object is the
candidate that *moves* in a way the symbology and the scene do not.

The static masks (burned-in symbology, redaction blocks) are built from the
frames `--n0..--n1`, by default 30 either side of `--frame`; those frames are
extracted losslessly once (the command says what that costs first).

**Where the frames go.** Every command keeps a clip's frames in
`$MCDONALD_HOME/frames/<video stem>/` (`~/Documents/mcdonald` when
`MCDONALD_HOME` is not set; downloaded videos go beside them in `videos/`), or in
`--workdir DIR` if given, and reuses them: a second command, or a second batch
job, on the same frames extracts nothing. A lossless 1080p frame is most of a
megabyte, so a whole clip is a gigabyte or more. For batch jobs, set
`MCDONALD_HOME` (or `--workdir`) to a directory on disk that every job can see,
the same one for every job on a clip, and remove the frames when the work is
done. The cost line says where the frames will go and whether that directory
is in memory.

**What computes.** Every command uses the CPUs it may (`--cpus N` or
`MCDONALD_CPUS` for fewer; in a batch job, the job's allocation), to 32 worker
processes: more measure no sooner (`--cpus N` with a larger N is used as given). Where the
computer has an NVIDIA graphics card and CuPy is installed, the steps that match
one frame against another (`layers`, `integrity`'s background passes) run on the
card, several times sooner, and give the CPU's measurement to about one part in
a million. `mcdonald setup` says which card is in use, and where a card is
there and CuPy is not, `mcdonald setup --install-gpu` installs it (1.4 to
1.8 GB from PyPI, the build for the card's driver, nothing already installed
replaced; `--json` for one object, exit 0 when the card computes). `--gpu none` (or
`MCDONALD_GPU=none`) keeps a command on the CPU, and `--gpu NAME` picks a card.
Find (`look --propose`, and Find in `batch`) searches on the card only where that
was measured to be faster than the CPU cores the command may use. That is large
frames, and smaller ones when few cores do the work. Its list is the same either way, to
the last digit, so this changes only the time. `--find-card yes` asks for the
card on frames of any size, `--find-card no` keeps Find on the CPU cores
(`MCDONALD_FIND_CARD` says the same), and `look --propose` says on stderr where
Find searched and why.
In a batch job a card is used only if the job was given one (for Slurm,
`--gres=gpu:1`): ask for it, or the job runs on the CPU and says so. A case's
`_case.json` records the card that took part (`computed_on`, null for the CPU
alone), and a command's `--json` says so among its `notes`. If you are comparing
numbers to the last digit with a case measured on the CPU, measure on the CPU.

To read a position yourself, or to check one:

```bash
mcdonald look PR113 --frame 411 --at 702,604 --size 21 --dark --out cases/pr113
```

`…_at_702_604.png` is 96 px about that place, enlarged six times without
interpolation, with a scale in the clip's coordinates along its top and left
edges and a cross at the place asked about. Pixel centres are at integers: the
block drawn for pixel (x, y) is centred on (x, y).

## 3. Place marks, and link

```bash
mcdonald mark PR113 --n0 400 --n1 420 --no-window --link --json --out cases/pr113 \
    --set object@408=1010.9,313.0 --set object@411=702.4,604.2 \
    --why "candidate 1 of 6 at 21 px dark on 408, and the matching dark source on 411: the only compact dark source that moves against the graticule"
```

They are recorded as an agent's. If you are a person who read the positions off
`look`, add `--typed`: they are then recorded as typed by a person, and a report
built on them says a person decided, and how.

One mark is a seed; a second gives the velocity, which an object this fast
cannot be linked without. Marks accumulate in `<tag>_marks.json` across calls
(`--unset object@408` removes one), so marks with different reasons are
different calls. Classes: `object`, `object2`, `boresight`, `north`,
`reference`, `horizon`. `--n0/--n1` is the range the link searches, back from
the first mark and on from the last; without them it is 30 frames either side
of the marks, and the command says so.

It writes what the window's save writes — `_marks.json`, `_marks.csv`,
`_marks.png` (the contact strip: every mark drawn back onto the pixels, which
is how a coordinate gets checked rather than trusted) — and with `--link`,
`_autotrack.csv` and `_autotrack_strip.png`. What came back here:

```json
"results": {
 "speed_px_per_frame": 141.41, "velocity_px_per_frame": [-102.833, 97.067],
 "marks": {"object": {"408": {"x": 1010.9, "y": 313.0, "placed_by": "agent", "how": "agent: candidate 1 of 6 …"}, …}},
 "link": {"object": {
   "frames_linked": 4, "first": 408, "last": 411,
   "detector": {"size_px": 21.0, "dark": true, "min_resp": 5.0, "object_response_at_marks": 31.7,
                "like": 0.5, "floor": 15.9},
   "px_from_each_mark": {"408": 0.03, "411": 0.04},
   "px_at_which_the_link_from_the_mark_before_arrives": {"411": 0.04},
   "disputed_frames": [], "lost_after": null, "lost_going_back_from": null,
   "searched": [400, 420], "stopped": false,
   "summary": "4 of 4 frames linked, 408–411, looking for dark spots 21 pixels wide; …",
   "concerns": []}}
},
"needs": ["a look at cases/pr113/pr113_autotrack_strip.png: nothing here can know whether the marks were on the object, …"],
"notes": ["2 of 2 marks were placed by an agent, not by a person looking at the frame. …"]
```

141.4 px/frame against the published 142. (The 0.03 px residuals are the
circular case above: these two marks were the detector's own positions.)

The link is given the detector's 25 strongest spots a frame, and between two
marks the weaker ones within 10 px of the line between them too; it takes only
spots answering at least half as strongly as the object does at the weakest of
its marks (`floor`). The spot size is chosen from the marks: the size whose spot
sits nearest them, climbing while a larger one is nearer or answers more strongly
at them (a matched filter answers most at the object's own size, which a mark a
few pixels off its centre does not stop).

When no spot size holds the marks, the link follows the marks' motion instead
(`autolink.follow_by_motion`, since 2026-09-27, PR43): each frame less the median
of its four neighbours brought onto its background is bright only where a thing
is in that frame and in none of theirs, so a thing drawn out along its path by its
own speed -- which Find calls "more like an edge or a line than a spot" and no
spot detector holds -- is followed from each mark both ways, a peak at least 5
times the motion's noise and a quarter of the object's own. The summary then
starts "followed by its motion, not as a spot", every row's `source` in the
track file is `motion`, its header says so, and `size` is a nominal width for the
stages that look at the object's pixels. PR43 from Find's two marks: 25 of 26
frames, 50-75, within 1.4 px of both marks. Check the strip as for any link. It
declines, and the sentence says why before "Nothing was linked", when a mark has no
motion within 12 px of it (a mark beside a moving thing), when there is one mark,
or when the thing moves less than its own width a frame -- a slow wide disc, whose
motion is only its rim; mark its centre and the spot link follows it.

`concerns` is what the summary says in prose, as sentences you can test for:
a mark with no link under it, the track more than 6 px from a mark, a forward
link that does not arrive at the next mark, frames where the forward and
backward links disagree, gaps, a link that was stopped -- and where the frames it
disagrees on pass over burned-in symbology, a redaction block or a defect of the
sensor, it says that too (PR135's disputed 213-225 were the group crossing the
north pointer's "N"). Any of them means look before going on. After a loss, mark the object where it reappears and run the
command again.

## 4. Measure

Every measuring command takes the marks file, and links from it first:

```bash
mcdonald run PR113 --marks cases/pr113/pr113_marks.json --n0 400 --n1 420 --out cases/pr113 --json
mcdonald layers PR113 --marks cases/pr113/pr113_marks.json --n0 400 --n1 420 --out cases/pr113 --json
```

`run` writes `<tag>_case.md` and `_case.json` -- the report leads with its
conclusion: a label (`Conclusion`, `Tentative conclusion` while the track sheet
is unconfirmed, `Beats like a bird` where its brightness beats at a wingbeat's rate, `Subsonic motion` where a
thing of known size (`--ref-px`, `--ref-m`) puts the speed across the line of sight under the speed of sound -- an
upper bound where the object is no farther away than that thing, as the JAIS Technical Note bounds PR149's --
`Indeterminate, range needed` where a field of view or angle marks give the turn rate and nothing gives a
distance (the headline then says how far away a bird, a weather balloon and a fighter jet of their sizes would
be, and how fast across the line of sight); with a distance too (`--range`), `Supersonic motion` where even the
speed across the line of sight (omega R, the least the relative speed can be) is past the speed of sound,
`Indeterminate, angle needed` where it is under it and the case has no angle (`run`, `report` and the window
do not take one yet; `mcdonald kinematics --theta` or `--range-rate` reduces with one), and `Subsonic motion`
or `Supersonic motion` where a case's angle gives the speed itself; `No physical conclusion` where the motion was measured in the
picture but cannot become a real speed, `No conclusion`, `No conclusion yet`
when stopped) and one sentence, then the bottom line's paragraph -- and with
`--json` prints the case in the envelope: `results.conclusion` (`label`,
`headline`), `results.bottom_line`, `results.checklist` (each test as `key`,
`test`, `answer`, `said`, `stage`; the beat's row also its `kind`),
`results.reasons` (what the conclusion rests on, at most four, the heaviest
first: `key`, `said`, `premise`, `weight` -- `for a bird` or `against a bird`
where the labelled infrared set weighs it, with `lr`, how many times as common
on birds as on aircraft, drones and helicopters, and its 95 % interval `lo`,
`hi` (null for no upper end); `bound` where it follows by arithmetic from what
was given; `none` where nothing weighs it), `results.grade` (how sure:
`level` -- `High`, `Moderate`, `Low` or `Very low` --, `downgrades`, and
`domains`, each of risk of bias, inconsistency, indirectness and imprecision
with its `concern` and `why`; null where nothing was concluded), `results.rates`
(how often known objects of the object's own size, contrast and frame rate got each answer a known population can
test, method §140-141: `axes` -- `size` (pixels) with `size_from`, `contrast` (gray levels), `fps` --, `cell` and `key` (its bins; a
`-` where a reading is missing, and then `rows` is empty), `said` (the cell in words), and `rows`, each `row`,
`answer`, `truth` and `answer_said` with its `sides`: `side` (`are`, the known objects that are what the answer is
about; `not`, those that are not; `both` where neither was measured), `who`, `videos`, `objects`, `rate` (the
table's row: `said` of `objects`, `rate`, `lo`, `hi` over videos; null under 6 videos, `cells.MIN_VIDEOS`) and `said`; it decides
nothing: no threshold reads it), `results.stages`
(the lines the report prints), `results.fields` (each stage's findings as numbers),
`results.identified_by`, and — never dropped — `no_power` (what this clip
cannot decide, as `[test, why]`) and `needs` (what would close the gap). A test
that had no power has not passed. `run` makes a track sheet and marks the
object stages provisional until someone asserts `--i-looked`; do not pass it
unless you opened the sheet. Opened later, the case need not be measured again:

```bash
mcdonald report cases/pr113/pr113_case.json --i-looked
```

reads the case back from its file, records the sheet as looked at, and writes
the report again; `mcdonald report CASE.json` alone writes it again as it was,
and with `--pdf [FILE]` also as one PDF with its pictures in it (beside the case
as `<tag>_report.pdf` unless a file is named) -- the file to hand a person who
asked for the report.
Something learned about the video afterwards -- a field of view, a range, a
thing of known size -- is given the same way, and the speed is worked out again
from the case's track with nothing else measured: `mcdonald report CASE.json
--fov 2.5 --range 9000` (`--forget range` takes one away). The options are
`run`'s that change only that arithmetic (`--fov`, `--graticule`, `--lens-k1`, `--pixel-aspect`, `--range`,
`--range-max`, `--ref-px`, `--ref-m`, `--range-ratio`, `--size-px`,
`--ground-speed`, `--own-ship`, `--line-of-sight`, `--still-camera`), in `run`'s units, and the numbers are the ones `run` gives when
told the same from the start. The case keeps what it was told:
`results.fields.ingest.known`; `--json`'s `inputs.known` is what this call gave
(null for one forgotten). Give only what a source gives: an assumed field of
view is said to be assumed, and a speed from a thing of known size is at that
thing's distance.
The report shows the pictures each step drew under it (the track sheet, the
strips, the layers figure), as links a Markdown viewer follows.

`run` also reads the overlay (`symbology`: the boresight, the north pointer's
angle and how it turns, the corner brackets). A pointer drawn in white or grey
is found by its shape, which needs a box round it: where it finds none by colour
it says so in `no_power` after 20 frames, and `fields.symbology.glyphs_to_try`
lists the glyphs a template follows at a fixed radius from the boresight, each
with the `--tpl-box` for `mcdonald symbology --method template`. Which one is
north is yours to say (`look --frame N --size 5` rings them); on PR135 the "N"
and a hot pixel are listed.

A phone's clip (an iPhone's maker or model tag, or timed-metadata tracks) has its own record
read at ingest: `fields.ingest.phone` (`found`, `why` where not, `stream`,
`records`, `zoom` with `least`, `most`, `usual` and the `runs` of frames it moves
over, `provenance` with `make`, `model`, `software`, `lens`, `focal_35mm`, the
two creation times and `flags`, `csv` the `<tag>_phone.csv`). The record is
checked on the object's size (`fields.scale.phone_check`: `verdict` agrees,
disagrees or no power, `slope`, `err`, `r`, `why`); unless it disagrees, k comes
from it where you gave no `--fov` or `--graticule` (`fields.scale.k_from` begins
"the phone's record", `k_share` the share it may be off by, `phone_k` kept for
`report CASE`), and `fields.camera.record` says whether the zoom was taken out
of the track. `mcdonald phone VIDEO --json` reads the record alone (exit 5
where there is none); `run --no-phone` refuses it. Any other clip gets none of
these fields.

A video that has been through an editing app -- a phone's clip with a title
card, the same footage again enlarged or slowed, an arrow drawn on it -- is read
first with `mcdonald edits VIDEO --json`: `results.first` says which frames are
the original footage to measure, `results.pieces` lists every piece in order
(`kind` original, card, blank, held, replay with `of`, `slowed_by` and
`enlarged_by`, or slowed with `k` and `edited`), and `results.annotations` the
strokes and stickers drawn on it, each with the point it `marks` (the object the
sender means). Mark and measure inside one piece of original footage. `run`
reads the edit too: where the frames it measures cross a cut or the edge of a
card, a replay or an editor's slowed stretch, or lie in one, its case has an
`edits` stage whose `needs` names the original footage instead.

With a track, `run`'s layers stage is the whole `layers` measurement — the
object against each background layer, about a second per frame pair — so allow
minutes, or `--skip layers,integrity` for a quick pass. Tell it what the layers
are (`--names "striated=sea,isotropic=cloud tops"`) if you know; the bottom line
names them. Linked from marks, the stages that look at the object's pixels (the
sheet, integrity) are told the size and polarity the marks chose; with `--track`
say `--size` and `--dark` yourself if the object is not a bright 9 px source.

### How much of a ground speed is the aircraft's?

A speed given for the object along the ground -- a report's "480 mph" -- may be
mostly the aircraft's own motion, seen through an object nearer than the ground.
With the aircraft's speed, `kinematics` (and `run`) give the ladder:

```bash
mcdonald kinematics PR135 --track cases/pr135/pr135_autotrack.csv \
    --ground-speed 480mph,265 --own-ship 150kias@15000ft,85 --json
```

`fields.parallax.rows`: for each speed the object might have of its own (0, 5,
10 … 100 m/s), the `k` = h_A / (h_A - h_O) that give the ground speed, and
`h_ratio` = h_O / h_A (in metres with the aircraft's height). With the aircraft's
heading and the ground motion's bearing each row is one or two k; without them,
the range every direction allows. A still object has to move along the ground
exactly against the heading; `stationary_off_deg` is how far it is from that, and
the still row's `closest` the least speed of its own it could have and the k (and
height) where it has it; `k` is None where the ground moves the aircraft's way and
faster, and the least is then the aircraft's own speed, just under it. An aircraft
that climbs or descends gives its climb as `--own-ship`'s fourth part (`-500fpm`,
`-2.5m/s`) with `--line-of-sight BEARING,DEPRESSION` (the bearing it looked toward,
minus a north pointer's angle, and how far below the horizontal): the climb is taken
as `climb / tan(depression)` more of the aircraft's speed along the line of sight
(`fields.parallax.climb`), and without the line of sight or the two directions it is
not used and `climb_unused` says why. An indicated
airspeed (`kias@height`) is turned into true airspeed in the standard atmosphere,
with the band a day 15 C colder or warmer gives. Neither number is in the video:
without them it is a `no_power` entry that names which is missing.

### More than one object in the video

A case is about one object. If the list from `look --propose` (or your own look at the frames)
holds several things that are each an object -- flyer 1 of the Galileo bird controls has four --
give each a folder of its own under one, named `object-1`, `object-2` …, and make a case of each
with one command:

```bash
mcdonald mark CLIP --no-window --set object@813=116,70 --set object@911=137,101 --why "row 1 of 5 …" --out cases/clip/object-1
mcdonald mark CLIP --no-window --set object@1658=307,71 --set object@1703=379,231 --why "row 2 of 5 …" --out cases/clip/object-2
mcdonald run CLIP --each cases/clip --json
```

(The `to_accept` commands that `look --propose` prints are these, without the `--out`.) `run --each`
links and measures every `object-N` in turn, each over the frames its marks are on (and the frames
its marks file says the thing was seen on, an optional `"seen": [first, last]` that the window
writes for Find's marks) and two seconds either side, into its own folder -- what `run --marks … --n0 … --n1 … --out cases/clip/object-N`
gives, to the digit -- and writes `cases/clip/<tag>_objects.md` and `.json`, the list. With `--json`,
`results.objects[]` has each as fields: `object`, `folder`, `marks`, `marked_frames`, `placed_by`,
`chosen_as` (your `--why`, as the marks record it), `measured`, `frames` (what it was measured
over), `followed` (`frames`, `first`, `last`, `size_px`, `dark`; null where the link found
nothing), `stopped`, `conclusion`, `grade` (as `run --json`'s), `bottom_line`, `track_sheet_looked_at`, `report`, `track_sheet`; and
`results.states` says `done`, `stopped`, `failed` or `waiting` for each. `no_power` and `needs`
are every case's, each with its object's number in front.

Nobody is asked about a track sheet while it runs: every one of the reports is provisional. Open
each `track_sheet`, and for each that is right say so -- `mcdonald report
cases/clip/object-1/<tag>_case.json --i-looked` -- which also brings the list up to date
(`mcdonald report cases/clip --index` writes it again at any time). An object whose link found
nothing is a case that says so; mark it again in its folder and run `--each` once more: what
already has a report from the same marks is not measured again (`--again` does). The options that
say what is known of the video (`--fov`, `--range` …), `--skip` and `--only` go to every case.

**How many objects.** If you know how many there are, say so: `look --propose --objects N` prints
the commands to take the N likeliest rows (weak ones too), and `run --each DIR --objects N` holds
the count against what was followed -- `results.asked` and `results.tally` (`followed`, `members`,
`groups`, `others`, `missing`, `sentence`), and the list's first line -- and, where fewer things were
found than N and one of them is a group of points (its `groups` stage: `several` true, two or more
`members_followed`), makes each member seen on 60 frames or more an object of its own, measured after
the rest: a folder with the member's positions as its track (`<tag>_autotrack.csv`, written, not
linked), marks every ten frames, and `<tag>_group.json` (`object`, `member`, `siblings`); its row has
`group: {object, member}`, and the group's row names its members. A member's case skips `groups`,
takes its `flicker` from the group's stage (`of_group` in its fields: measured with its fellows, the
beat its own where it is out of step with one of them), and its `tether` stage reports a fellow member
found moving with it as `fellow_member`, not `companion`. PR135 (frames 1240–1389, `--objects 6`):
Find lists the flock as two groups of three; each is measured as a flock, then its three birds each
on their own, with the paper's six beats. The count never invents a thing: fewer rows than N gives
the rows there are, and `missing` says the rest. A thing followed on what another was -- two tracks within 2 px
on 10 frames or more, and on half or more of the frames both were followed on -- is counted once,
through one kept before it (a group before a member, a member before a thing found alone), named as
the most single it is on (a member before a thing alone before a group): its row has `same_as`
(`same_as`, `on`, `shared`), `tally.same` maps it to the one it is counted as, and the list's first
line names it (PR135 at 6: Find's third row, seen on 3 frames, was one of the second group's birds,
on member object 8's track on all 21 frames both were followed on). Exercise 4 (`docs/exercises/04-pr135.md`) is this, step by step.

**Two of them are the same object.** Find lists what it saw. One object seen twice, with frames between where it
was not seen, is two rows, and so two folders and two reports. If you know that objects 1 and 2 are one object,
say so before measuring:

```bash
mcdonald run CLIP --each cases/clip --same 1,2 --json
```

The marks of both become object 1's, the lower number. Each mark keeps what it was recorded as. The marks file
gains a record, `joined`: who said they are one, when, and which marks came from which object. Where both had a
mark on the same frame at different places, object 1's is kept, and the frame is listed in `both`. The two old
folders are set aside in `cases/clip/earlier/<date>_<time>/`; nothing is deleted. The one object is then followed
and measured like any other. `results.joined[]` has `kept`, `of`, `marks`, `came_from`, `both`, `seen` and `into`
for each `--same` given.

The report says above its conclusion that the objects were made one because someone said so. It then tests the
join where the marks of one meet the marks of the next. The object is followed on from the first object's marks
alone, with no mark ahead, to see whether the track arrives on the second object's first mark. It is then followed
back from the second object's marks alone. This is the test Find uses to take two of its rows as one object. The
report says "Followed on from object 1's marks alone, the track arrives on object 2's first mark." Or it says that
the track is lost before that mark, or how far from it the track arrives. Where the track gets there both ways, the report gives the test's
rate on two different objects; where it does not, it says that no test here shows they are one object. Either way
your word decides, and you should look at the track sheet. The same is in the case file as `made_one` (`joins`, and
`seams`: `before`, `at`, `of`, `to`, `reached`, `px`, `missing`, and the test's `asked`, `forward`, `backward` and
`arrives`), and on the object's line of the list. A member of a group, and a group whose members are objects,
cannot be joined: exit 2, with the reason. Three or more numbers make one object of all of them, and `--same` can
be given more than once.

### Starting a case over

A results folder is the case's memory. `mark`, `run`, `run --each` and the window all go on from what
they find there: marks saved earlier, a track, the folders of several objects. To begin again with
nothing saved, set those results aside:

```bash
mcdonald clear cases/clip --dry-run --json      # what would be set aside, and what would stay; nothing changes
mcdonald clear cases/clip --json                # done: moved into cases/clip/earlier/<date>_<time>/
mcdonald clear CLIP --n0 380 --n1 440           # by the video's name: that segment's own folder, ./clip/segment-380-440/
```

`clear` moves every file named for the case (`<tag>_…`: the marks, the track, each step's tables and
pictures, the report, the list of objects) and every `object-N` folder. They go into a dated folder
inside the results folder, `earlier/<date>_<time>/`. Nothing is deleted unless you give `--delete`.
To bring a result back, move it out of that folder.

It leaves six things where they are:

- the video and its saved frames;
- another segment's folder (`segment-A-B`);
- any file or folder not named for the case;
- what was set aside before (`earlier`);
- the zoom states `mcdonald zoom` wrote (`<tag>_zoom.json`), which a later `run` reads as given;
- a shared file's thread (`<tag>_share.json`).

`results.moved` lists the names that were set aside and `results.into` is the dated folder (null with
`--delete`, or where nothing was saved). `results.kept` and `results.left` list what stayed.
`results.objects`, `marks`, `tracks`, `reports` and `files` count what moved, and `results.said` has
the same in sentences. With nothing saved it says so and exits 0. `segments`, `run --each` and `share`
never read the `earlier` folder. The window's **Start over** is the same function (`clear.set_aside`).

### Many videos, with nobody looking

`mcdonald batch` does the whole job on a list of videos, or on the whole catalog, with no one choosing an object:

```bash
mcdonald batch PR113 PR149 --out runs --json            # these videos, one after the other
mcdonald batch --list videos.txt --out runs --pool 4    # a list, four videos side by side on this computer
mcdonald batch --catalog --out runs --slurm --sbatch="--nice=100"   # every video, as a scheduler's job arrays
mcdonald batch --out runs --status --json               # how each video stands; nothing is run
mcdonald batch --out runs                               # go on with what is left
```

A list is a text file with one video a line: a path, a record id or a release's file name. To take
only part of a video, add its first and last frame (`PR113 400-420`; on the command line,
`PR113:400-420`).

In each video it searches every frame with Find, 400 frames at a time. Where Find saw one spot at
different times, and the spot can be followed from one time to the next, the two are taken as one
spot. A bird that turns is such a spot. The batch keeps each spot that Find saw on 40 frames or
more, with background all round it, and that is not part of a scrolling tape. A spot seen in two
stretches of 400 frames is one spot. Each spot it keeps becomes an object: a folder `object-N`, marks
at Find's own positions, then `run --each` as above. To measure only the most likely few, give
`--most M`. The first M by Find's own score are then measured, and the rest are listed. Some objects
are groups of points that move together, such as a flock. Each point of a group that was followed
on 60 frames or more then becomes an object of its own, with its own folder and row. `--no-members`
leaves the groups whole. `--quick` leaves out the two long steps, `layers` and `integrity`. To stop after the link, give `--only track,report`:
each object is followed and nothing is measured. To stop after Find, give `--most 0`: the spots
are listed and none is followed. Find keeps 30 spots in each stretch, and `--keep N` keeps more.

**What the rule leaves out.** A spot in view for fewer than 40 frames is counted and not measured,
however clear it is. An object that crosses the picture in four frames is such a spot (PR113's is).
Each row has its video's counts: `brief` (spots seen too briefly), `brief_spots` (those refused for
that alone) and `brief_longest`. For a short event, use `look --propose` on the frames it is in.

**The marks are a rule's, and say so.** Each mark is recorded as an agent's, with the reason
"taken by `mcdonald batch` ... with nobody looking". Every report says an agent chose the object,
and every report is provisional. A row of the table is a spot that lasted. It is not an object
anyone has identified: it may be a wave, a feature of the ground or a symbol on the display.
One object can have several rows, where Find lost it for a long time and found it again. A group of
points is a row, and so is each of its points followed on its own. The point's row names its group
(`member_of`, `member`). The group's row says how many points became objects (`members_split`).
So count labels as reports, not as objects. Nothing a batch writes should be
quoted before a person has looked at the object's track sheet.

**What it leaves in `--out`.** One folder a video (`runs/pr113/`; a part of a video in
`runs/pr113/segment-400-420/`), with:

- `object-N/`: each object's marks, track, track sheet and report, as `run --each` writes them;
- `<tag>_objects.md` and `.json`: the list of them;
- `<tag>_batch.mcdonald`: one file to send, which `mcdonald share rerun` measures again to its numbers;
- `find/wNN.json`: Find's proposals for each stretch, and `<tag>_refused.png`, samples of what was not kept;
- `<tag>_batch.json` and `batch_state.json`: what was found and refused, and how the video stands.

And over all the videos, `batch.tsv`, `batch.json` and `batch.md`: one row an object. A video with
no object is a row too, and says why: nothing lasted, the picture never changes, or it failed, with
the error. `mcdonald batch --out runs --table` writes the table again from the folders as they are.

With `--json`, `results.units[]` has each video's `name`, `state` (`waiting`, `running`, `stalled`,
`stopped`, `failed`, `done`), `step`, `error`, `make_same` and `wall_s`, and `results.tally` the
counts: `by_outcome`, `by_label`, `by_grade`, `no_power_by_stage`, `other_make`. Each row of
`batch.json` has the video (`id`, `file`, `first`, `last`), how Find saw the object (`found_strength`,
`found_score`, `found_frames`, and `found_pieces`, the times it was seen and joined), a group's points
(`members_split`, and for a point's own row `member_of` and `member`), how far it was followed (`followed_frames`, `followed_first`,
`followed_last`), the report's `label`, `headline` and `grade`, `rate_px_per_s`, `beat_hz`,
`checklist` (each test's answer), `reasons`, `no_power_by_stage`, `seconds`, and `mcdonald`, `make` and
`rule`: the version, the options and the version of the batch's rule that made it.

**It can be stopped and started again.** A video that is done is not done twice. One that was
stopped half way goes on from the stretches and objects it had finished. Options that change
results (`--most`, `--quick`, `--window`, `--no-members`) are kept with each video, and so is the version of the
batch's rule for what is one object (the column `rule`). A video done with other
options, or by another version, is left as it is. The status and every row say so. To do it
again, give `--again`: its old folder is moved aside. To take only some videos, give
`--units NAMES`, and to take all but some, `--except NAMES`. A line about the batch, given with
`--note TEXT`, is kept with it and printed at the head of the table. The exit code is 0 when
every video is done and 1 when one failed or is not done yet.

**The audit.** For each object the batch draws 59 frames of its track at random, more often near
the track's ends, where a wrong frame moves the measured rate most. `object-N/<tag>_audit.png`
shows the object ringed in each, numbered. Look at it, then record what you saw:

```bash
mcdonald batch --audit runs/pr113/object-1 --wrong none --by "your name" --agent
mcdonald batch --audit runs/pr113/object-1 --wrong 3,17 --by "your name" --agent
```

If the ring is on the object in every one, at most 5 % of the track's weight rests on wrong frames
(95 % confidence). The audit checks the frames of the track. It does not check that the spot is an
object worth a report: that is still the look at the track sheet, and `report --i-looked`.

### Which objects of a batch are unlike known ones?

`mcdonald rank` orders a batch's objects by how unlike they are to tracks of known objects. It is a
list for a person to look through. It changes no report, and it never calls an object unexplained.

```bash
mcdonald rank runs --json                    # against the known classes in the data folder
mcdonald rank runs --masks --json            # also find tracks on the overlay (reads the videos)
mcdonald rank runs --apart held_out.tsv      # count a held-out list of videos apart
```

It works in three steps. First, rows that are one object are counted once, and records with a
defect are set aside, each with its reason. A defect is a record that would look unlike everything
for reasons of its own: a track on the overlay (the symbols drawn on the picture), a spot fixed on
the sensor, a track that lost its spot. (A track is the object's position in each frame, joined
up.) Second, every other object is held against
each known class on the same measurements. The classes are birds, drones, airplanes and helicopters
from a labelled infrared set, put through the same steps as the batch. Third, each object gets a
p-value against each class. That is a share of the class's tracks of about the object's contrast:
those at least as far from the class's middle as the object. A class may have too few such tracks,
or none as wide or at that frame rate. Then the class can't tell, and the row says why.

`rank.md` is the page, `rank.tsv` has every object with every class's p-value and every measurement,
and `rank.json` has the same with the summary. With `--json`, `results.summary` has the counts:
`defects` by rule and `ranked`. For each level it has the objects unlike every class (`raw`) and
what remains after correcting for the number tested (`bh`, `by`). It also has their share, with an
interval from drawing whole videos again (`share`). `results.calibration` says, class by class, how the known tracks
themselves fare when each is held out: about 5 % should fall at or under 0.05. `results.top` is the
head of the list, each with the class it is least unlike, its p-value and the measure that drove it.

A small p-value says that the object is unlike these labelled tracks, by that measure. It does not
say what the object is. The labelled tracks are of small, bright objects in short videos. Many of a
batch's objects are wider or fainter than any of them, and the row says so.

### Is it several points?

A linked track is one position a frame. If what you marked is a group -- a
cluster of points, "6X small objects grouped together" -- ask:

```bash
mcdonald groups PR135 --track cases/pr135/pr135_autotrack.csv --out cases/pr135 --json
```

It looks for points within `--radius` (120 px) of the track on every frame,
leaves out what stays put on the sensor and what moves with the background
rather than the track, follows each member, and holds every pair's separation
against the members' own position noise: `rigid` true is a formation that keeps
its places, false is members that change places (as a flock does). On PR135
1240-1401 it follows six members, each within 0.3 px of the agent's own
hand-checked tracks, and says false. `run` asks it of every track linked as a
spot of 9 px or less; a larger thing has a rim of its own and is not asked.
It cannot say what the members are.

Beside `rigid` it gives two readings whose thresholds come from tests on drawn groups
(`docs/method.md`, section 60). Each may answer "cannot say".

- `one_body.outcome`: "one rigid body" or "several". It needs four members or more that were
  followed together on 60 frames. A rigid body that turns changes its shape in the picture in a
  way that separate objects do not have to follow. A group whose shape stretches as a whole
  reads as one body too, and so does a formation that holds its shape.
- `places.outcome`: "keep their places" or "wander". It reads every distance between two
  members against the group's size, so a zoom, a roll or a shift of the picture changes
  nothing. A steady change counts as keeping a place; a distance that wanders off and does not
  come back does not. One rigid body that turns changes these distances too, so "wander" means
  several objects only when the first reading says "several"
  (`places.one_body_not_ruled_out` is then false).

Both say the group moved only when the motion keeps going and is larger than the detector's
own errors make it. That means more than about 3 times the members' jitter (the scatter of a
position from frame to frame) and more than a pixel. On PR135 1240-1392 they say "several" and
"wander". On a drone show filmed by the Galileo Project's cameras they say "one rigid body" and
"keep their places".

### Does it flicker?

```bash
mcdonald flicker PR135 --members cases/pr135/pr135_members.csv --out cases/pr135 --json
mcdonald flicker PR144 --track cases/pr144/pr144_autotrack.csv --out cases/pr144 --json
```

Each member's (or the object's) brightness, frame by frame, in an aperture that
does not beat by itself as the object moves a fraction of a pixel a frame, and
its strongest beat. It is held against three things that fake one: apertures of
background beside the object (a beat must be 3 times theirs, and not shared by
them), the codec's own rhythm (`codec.lines_hz`, read from the clip's frame
types: PR135 has an anchor every 4th frame, 7.49 Hz), and, with members, whether
they beat as one (a rhythm of the video does; members at different frequencies,
or out of step, over the frames both have, do not). And, since 2026-10-09 (PR23,
called "a bird" from one dip), against two that the apertures beside it cannot
catch: frames where the object is lost against what is behind it (its brightness
over the ring under a quarter of its own: a hot roof crossed) are left out and
listed (`lost`), past a tenth of them no beat is looked for; and the beat must
stand over the curve's own slow change, which the 0.5-s running mean turns into a
peak near 2 Hz (`curves.*.over_drift` against `drift_needed`, from 1,000 curves of
the wander and jitter fitted to its spectrum: one in a hundred of those drawn curves
pass; of empty apertures in real frames 9 in 100 under 4.5 Hz and 4 in 100 above,
`flicker.DRIFT_RATE`, docs/method.md §39). A strongest
that is only the band's edge, the spectrum still rising below 1.5 Hz, is no beat
either (`edge`). `beats` true is a beat that is the object's own; it does not say
what makes it (wings, tumbling, a blinking light). Each track is measured over its own frames, 60 or more (members of a
flock come and go: PR135's are seen from different frames), the background
apertures beside the one seen longest, and each pair of members over the frames
the two share, 60 or more (`pairs[].frames`); a member seen on fewer is listed
under `short`. `run` measures it on the members `groups` found, or on the
object; several members beating in the wingbeat band, out of step, make "a
flock of birds" the report's leading explanation.

### What could the search have found? Planted objects

A search that lists what it found does not say what it could have missed. `mcdonald plant` tests that. It writes
synthetic objects into a stretch of a video and keeps a table of where each one is in every frame, the truth table.
Run the search on the result, and hold the list against the table.

```bash
mcdonald plant PR149 --n0 1 --n1 400 --draw 20 --seed 1 --out plants/pr149 --json
mcdonald look plants/pr149/pr149_planted_1_400_s1.mp4 --propose --more --json --out plants/pr149/look > look.json
mcdonald plant --score plants/pr149/pr149_planted_1_400_s1_truth.json --proposals look.json --json
```

**The result is a test video, not footage.** Its name has `planted` in it, its file tags say so, and the truth table
lies beside it. Every command's `--json` on such a video has `clip.planted`, and a report made from it says so above
its conclusion. Never pass one on as a video of anything. The command refuses to write one beside the video it came
from, in the storage folder's videos or in the reference-data folder.

The first command writes five files. The planted video holds the stretch with the objects in it, encoded again as
the video is encoded. The truth table comes as JSON and as CSV. A picture, `..._truth.png`, shows each object as the
encoder left it (the encoder is the program that compresses the video). The same place in the control is under it.
Open the picture before you trust a recovery rate. The control,
`..._none.mp4`, is the same stretch encoded the same way with nothing added. Run the search on the control too. What
the search lists there is the scene's own. What changes between the original's list and the control's is the work of
the second encoding alone.

`--draw K` draws K objects over grids of contrast, blur and speed (`--contrast`, `--sigma`, `--speed`), bright or
dark (`--polarity`). `--kinds` says which kinds, in turn:

| kind | what is planted |
|---|---|
| `dot` | a point of constant brightness on a straight path: the plain case, and the test that a steady light gets no beat |
| `body` | a disc of a given width that hides what is behind it |
| `still` | a point held still on the screen |
| `beat`, `bird` | a point whose brightness beats, steadily or at a rate that wanders as a wingbeat does |
| `twinkle` | a point that flickers at random, as a star does through moving air, and moves with the scene |
| `strobe` | a point with short flashes over a steady light |
| `scene` | a point that moves with the scene: a feature of the background, which the search should not list |
| `flock`, `formation` | three to six points together, wandering or keeping their places |

At most `--at-once` objects are in the frame together (4 unless you say), each for `--life` frames at most, and never
nearer than `--apart` pixels. One seed gives one video, byte for byte, so a truth table and its seed are enough to
make a planted video again. `--plants FILE` plants a list you wrote, or a truth table's objects again. `--label`
writes a line of text into every frame, for a copy meant to be shown.

`results` of the first command: `stretch` (the frames used: the stretch starts at the video's nearest earlier I
frame, so `n0` may be less than you asked), `settings` (what was repeated of the video's encoding, `types_same`,
`bit_rate`, `bit_rate_made`, and `not_recovered`), `levels`, `overlay`, `scene` (how fast the background moves),
`skipped`, and `plants[]`: each with `id`, `kind`, `shape`, `sigma`, `contrast` (asked) and `contrast_written`,
`dark`, `light`, `path`, `first`, `last`, `frames_on`, `frames_clipped`, `frames_hidden`, `speed_px_per_frame` and
`speed_against_scene`. The frame-by-frame positions are in the truth file (`plants[].track`), numbered by the planted
video's own frames: `frame` 1 is `stretch.n0` of the video it came from.

`--score` gives `plants[]` (each with `found`, `rank`, `strength`, `score`, `shared`, `px`, `polarity`, `points`),
`others[]` (the rows on no planted path), `found`, `planted` and `rows`. An object is found where a row lies within
12 pixels of its path on over 70 % of the frames they share. Two limits on what a rate means. A planted point alone in
the frame is easier to find than a real member of a flock. And the planted video is a second encoding by another
encoder, so compare with the control before you blame the search.

### How strong is a beat, against what the cameras do? The noise model

The flicker stage holds an object's beat against four background apertures beside it. A background aperture is a
small circle of sky or scene near the object, measured as if it were the object. Four circles say little about how
strong a beat noise alone can make. So `mcdonald noise` reads every background aperture of a whole batch. From them it
builds the corpus noise model.

```bash
mcdonald noise --read runs --out noise/readings --json                       # every video folder of a batch, read
mcdonald noise --build noise/readings --batch runs --out noise/model --json  # the model, its tail and a figure
mcdonald noise --model noise/model --hz 7.1 --share 0.12 --contrast 35 --frames 300 --aperture 6 --standing 2.4 --json
mcdonald noise --fdr noise/model --readings noise/readings --out noise/model --json   # which beats of the batch stand
```

The third line places one beat. Give its frequency, its strength as a share of the object's brightness, the object's
contrast and the frames it was read over. The answer is a centile: the share of background apertures whose strongest
line at that frequency is weaker. They are taken from one group, with the same frame rate, contrast, aperture size and
track length as the object. Each video counts once. The interval comes from drawing the videos again at random.
`--leave FOLDER` leaves out the object's own video. `--standing` gives a p-value for a line. Past the batch's largest,
a fitted tail gives it.

The fourth line gives a p-value for every object of the batch, and the false discovery rate over all of them. The
false discovery rate is the share of the beats found that are noise. Two methods compute it: Benjamini-Hochberg, and
Benjamini-Yekutieli, which holds when the tests depend on each other. `noise_pass.tsv` has every object's numbers.

These are readings. No call of the flicker stage reads them. A report quotes one of them. Where the video is one of the
PURSUE videos, each beat of the object's own gets its centile in the flicker stage's notes. It is read from a table the
package ships, made from the model in the reference-data folder, with the video's own backgrounds left out. Give
`--model package` to read a beat against that table yourself. A p-value says a line stands
out of the noise. It does not say whose line it is: the video's own rhythm and the background's share are the stage's
to judge. The model in the reference-data folder (`noise/`) is the PURSUE pass's, and method section 63 says how far
its tail can be trusted.

## The envelope

Every command takes `--json` and prints one object, alone on stdout;
everything written for a person goes to stderr. That includes progress: a long
step is a line, `[   42 s] step 5 of 9 · Layers`, and where
stderr is not a terminal its count follows every ten seconds (`57 of 196, about
3:40 left`). A stage that is minutes long is not hung while that count moves.

| field | |
|---|---|
| `command`, `mcdonald` | which command, which version |
| `inputs` | the options it ran with |
| `clip` | `video`, `width`, `height`, `fps`, `fps_exact` (the rational; never round it), `n0`, `n1`, `duration_s`, `encoding`: `codec`, `profile`, `pix_fmt`, `reorder_depth` (B frames), `bit_rate`, `container`, and `gop` from the first 150 frames' types -- `types`, `i_period`, `anchor_period`, `lines_hz` (where the codec's rhythm beats: a brightness or a step at one of them may be the codec's) -- and `levels`: `range` (`studio`, `full`, or `unsaid`: a YUV stream that does not say, which ffmpeg takes as studio), `tag` (ffprobe's `color_range`), `matrix`, `transfer`, `stretched` (true: the frames are extracted with Y 16-235 stretched to 0-255, every code past them cut to 0 or 255; method §42); and, only on a test video that `mcdonald plant` wrote, `planted`: how many synthetic objects are in it (`planted`) and the file's own `comment`; and, only where the frames' own times are not the header's clock (method §100), `clock`: `kind` (`rounded`: an even rate laid on a coarser clock, read evenly at its own rate; `uneven`: each frame's own time kept; `even`: an even rate that is not the header's), `header`, `mean`, `rate` (the one `fps_exact` gives), `steps` ([ms, count], the commonest), `period` (frames) and `said` (the pattern in words) |
| `files` | what it wrote |
| `results` | what it found; per command |
| `no_power` | `[test, why]`: what this clip cannot decide |
| `needs` | what would close the gap |
| `notes` | things worth knowing that are not results |
| `exit`, `error` | the exit code, and the sentence that went with it |

Every command has its results as fields: numbers, with the unit in the name
(`v_px_per_s`, `median` under `px_per_s`), never a sentence to be parsed. What
the command printed for a person is beside them as `results.said`, line by
line, and it is written *from* the fields, so the two cannot disagree. Each
measuring command is a command line over one function (`layers.measure`,
`integrity.examine`, `tracksheet.sheet`, `symbology.measure`,
`comotion.measure`, `stages.kinematics`), and `run` calls the same functions:
`results.fields.kinematics.v_px_per_s` from `run` and `results.v_px_per_s` from
`kinematics` are the same number to the last digit, and `tests/test_cli.py`
holds them to it.

| command | `results` |
|---|---|
| `layers` | `px_per_s.{striated,isotropic,all}` each `{median, p16, p84, min, max, windows}` (one-second windows); `tracked` says whether those are the object's rate against the layer or the layer's own screen speed; `layer_against_layer`; `object_over_parallax.{ratio, directions_apart_deg}`; `motion_groups`; `names`; `held_still.{share_of_pairs, still_again_share, unmoved_share}` and, where there are such pairs, `not_read_share` (pairs whose templates matched well away from zero and did not agree: the scene moved there, and the pair has no reading). What the scene did, for anything that would say "held still", is `mcdonald.layers.scene_state(fields)`: `read`, `under` (the templates found no motion and the blocks read the scene moving: `px_per_frame`, `read`, `blocks`, `most`) or `held`. Where blocks were read along a track, `against_blocks` (since 0.6.0, method §129): the object's rate against the scene's velocity in each block read, `{median, p16, p84, min, max, windows}` px/s, `read_share` (the track's frame pairs inside the blocks read) and `blocks_read`; the report's rate (`Case.rate()`) is its median, "against the background", where the state is `under` and `most` |
| `scene` | `blocks`, `read`, `speed_px_frame.{median, min, max}` and `velocity_px_frame` of the blocks read, `fine` (read again by the band above), `two_layers`, `templates_read`, `not_read` ({reason: how many}), `block_frames`, `floor_dn_rms`, and `rows[]`: one block each with `start`, `frames`, `vx`, `vy` (px/frame of the file, +x right, +y down, as `layers`' shifts), `z` and `null_z`, `S` (the band's share carried), `fine_vx`, `fine_vy`, `fine_z`, `layer2_vx`, `layer2_vy`, `vx2`, `vy2`, `S2` (the next place in S), `gain`, `gain_back` (the stack along v and along -v), `hold` (the block's two halves' coherence), `passed`, `reason`. In `layers`, the same as its own field `scene`, where a clip is held still in over half its pairs; `run` asks for it too, and its report says the background moved where enough blocks were read (method §41) |
| `kinematics` | `v_px_per_s`, `direction_deg`, `uniform` (false: do not quote `v_px_per_s`), `fit`, `omega_rad_per_s`, `relative_speed_m_per_s`, `lower_bound_m_per_s`, `upper_bound_m_per_s` and `upper_bound_fastest_m_per_s` (with `--range-max`: the most the speed across the line of sight can be, on average along its path (the line's rate or the band's `v_path_px_per_s`, the larger; until 0.4.2 the band's net velocity) and, where the speed changed, at its fastest; against the line of sight as the camera held it, method §36), `range_max_m`, `body_lengths_per_s` (the body's own length only if the object is resolved: for a point, `--size-px` is its blur; and the object's own speed only where the camera did not move through the air: `platform` says whether it did -- `moving` true with `--own-ship` or where the layers step saw the background move, null where the picture behind the object held still on screen, false where nothing says so or where `--still-camera` was given and the pixels do not disagree (`given` true) -- with `why`; true or null puts the speed in body lengths in NO POWER), `resolution` (in `run` and the window, where there are frames and a `--size-px`: `blur_fwhm_px`, how wide a point is drawn, from the clip's sharpest `spots`; `object_fwhm_px`; `resolved`, the object over 1.5 times the blur -- false puts the speed in body lengths in NO POWER, null means not measured: fewer than 8 spots, as on a clip of plain sea or sky, or the object clipped (`object_clipped` of `object_fits` frames: a flat top, on the extracted frames, `picture` `extracted`, unless the headroom the extraction cuts was asked for (`headroom=True`); `object_top` its median top; method §50); `mcdonald kinematics` has no frames and gives none), `scale_bar_m_per_s` (at the reference's range, or at `range_ratio` times it when `--range-ratio` was given; the field carries the ratio or null), `breaks` (method §51, where the speed band was fitted on 40 points or more: a change of velocity beyond the track's own wander -- `found` (p under `alpha`, 0.05), `p` (against `draws` tracks drawn with the band's covariance and no break; times `windows` on a track longer than the band's window), `t_s` and `frame` (the date: the change follows that point), `interval_s` and `frames_interval` (95 %), `dv_xy` and `dv_px_per_s` (the change), `looked_s` and `frames_looked` (the trimmed ends outside it are no power); where one is found, `scene`: `power` (false with `why`: the layers step held the scene still on screen, or did not run, or measured too little around the date), else `object`, `scene`, `abnormal` (px/s, [x, y], a second either side) each with `_err`, `p_abnormal`, `share` (the scene's change along the object's, as a share of it) with `share_err` and `z_scene`, and `verdict`: "the camera's", "not the camera's", "partly the camera's" or "undecidable"), `missing`, `band.model_free` (the band's jitter read with no model, method §48: by coordinate `nugget_px`, `reml_px`, `ratio` with `ratio_range` (99 % under the band's own model), `rho1` with `rho1_null`, `p`; `beat` true where the path bends at the frame scale more than the band's model draws, at 1 % false alarm; null on frames that are not consecutive), `models` (which motion models survive, method §48: `kept` of `line`, `projective`, `turn` at `alpha` 0.10, `p` by model, `power` false where the set keeps all three, `rms_px`, `block`; null under 20 points), `body_lengths` and `load_curve` (method §61, two readings against the sourced class table `class_envelopes.csv`, each with `power` and, where false, `why`; neither adds to `no_power`. `body_lengths`: `per_s`, the rate over the object's length in the picture, a lower bound (`bound` "at least") on its speed in body lengths a second, `unit` ("blur widths" for an object no wider than a point: then no class is read), `conditions`, and `classes`: `within`, `faster` (classes that fly faster in their own lengths: not excluded), `with_wind` ([class, the tail wind in m/s it would need]) and `outside`; NO POWER with no `--size-px` and wherever `platform.moving` is not false. `load_curve`: `how` ("loop" or "bend"), `omega_rad_per_s` with `lo` and `hi` (the turn's own rate: a loop's error, or the tilt's band on a bend), `heading_deg`, and `limits`, one a class with a sourced limit load: `load_limit_g`, `v_max_m_s` = g√(n² − 1)/Ω (Ω the rate the heading turns, `omega_rad_per_s` here; not the angular rate across the view), `v_max_most_m_s` (at `lo`: the cautious figure), `flies_m_s`, `binds`, `could` (false: the class cannot fly that slowly, so the turn was not its), and with a size `length_max_m` and `too_long`; NO POWER where the camera moved or may have turned, and where the track gives no one turn rate), `still_camera` (only where `--still-camera` was given, method §131: `platform`'s dict with the person's word, `given` true and `moving` false; where the layers step read the background moving, `moving` true, `contradicts` true and `saw`, what the pixels showed, in words -- both readings are then NO POWER and the camera's speed stays missing; where it holds, v_own is 0 in the four unknowns and `missing` leaves it out), `value_of_information` (from `mcdonald kinematics`; `run` and `report` give it as `results.value_of_information` and the case file as its own key: for each of two questions, is the object's own speed under 30 m/s, and under the speed of sound, how many `bits` of the answer each missing unknown would settle under two measures, `evenly` and `invariant`, with `p`, the chance now, and `p_lo` to `p_hi` once known; `questions[].first` is the unknown both measures put first, null where they disagree: it ranks what to ask for and says nothing of the object) |
| `flicker` | `codec.{types, i_period, anchor_period, b_frames, lines_hz, i_hz}`, `frames`, `first`, `last`, `resolution_hz`, `noise_floor` (the background apertures' own beat, in the object's brightness), `curves.{name: {hz, amplitude, stands, half_power_hz, resolution_hz, at_the_codec_line_hz, edge}}` for each track and background aperture (a track's also `over_drift` and `drift_needed`), `spans`, `short`, `lost.{track: [frames]}` (lost against what is behind it: left out), `strong` (the tracks whose beat passed their own tests; only these count), `pairs[]` (members: `hz`, `frames`, `apart_hz`, `phase_deg`, `independent`), `beats` (true: the object's own; false: nothing past the background, or past its own drift; null: shared, in step, at the codec's rhythm with nothing to tell them apart, or lost on too many frames), `finding` -- and, since 2026-09-29, `windows.{track: [{first, last, hz, amplitude, stands, floor, shared, over_drift, drift_needed, edge, fundamental_hz, double_hz, passes}]}` (the beat looked for in 2-s windows along the track, each held to the same tests; a window holding a lost frame is not used), `beat.{track: {hz, double_hz, first, last, amplitude, stands, source, hz_range, windows_passing, windows}}` (what is reported: the clearest window that passes where it is clearer than the whole track or the whole track does not pass, as a fundamental with its double named -- a peak of its own, clear of the beat's lobe and over the drift there -- a wingbeat's brightness changes twice a stroke, so the second harmonic is often the stronger peak; flyer 5 of the Galileo paper: 3.9 Hz and its double 7.8 over the two seconds of flapping, where one spectrum over the whole 5.9 s track peaked at 5.1 Hz between them), and `trimmed.{start, end}` where frames at the ends had the aperture off the frame -- and, since 2026-11-13, four readings beside the call, which change none of it (docs/method.md §59): `lookalike_share.{share, band_hz, marked_hz}` and each beat's `lookalike_share` (how much of the band carries a look-alike's mark at this frame rate: 0.70 at 30 frames a second, so a mark is weak evidence); `band_lines.{track: {power, why, bands: [{band, hz_band, hz, amplitude, stands, p, background, shared, line, the_beat, the_peak}], false_alarm}}` (each look-alike band's strongest line, held against the background apertures: `line` true is a line they do not show, `the_beat` true the stage's own beat again, `the_peak` true the stage's strongest rhythm where it called no beat); `morphology.{track: {hz, marks, depth.{pieces, depth, p, changes}, steadiness, width.{power, why, width.{p, line}, planted}}}` for a beat marked with a look-alike the sensor chain or a supply makes (its depth along the track against steady beats, its width outside a fixed core); and `position_beat.{track: {power, why, how, own, within_background, hz, hz_err, p, line, amplitude_px, needed_px, at_beat.{position_hz, p, line, agrees, at_the_codec_line_hz, without_brightness.{px_per_brightness, reach_px, beyond_background}}, codec, sampling_lines_hz}}` (the beat in the position: `how` is "scene", "members" or "picture" -- with "picture" the camera's motion is not out and `own` is null: whose motion a rhythm is cannot be told; `own` is also null where the rhythm is no more than a beating brightness makes over that background (`within_background`), or at one of the video's own lines; `power` is false, with `sampling_lines_hz`, where the video holds its pictures at a steady rate, and there the position is not read) -- and, since 2026-11-20, only where the frames' clock is not even or one picture in 10-60 repeats in a rhythm (method §101), `clock.{kind, said, lines_hz, read_on, pictures, beat_at_hz}`: the clock's own rhythms (`lines_hz`), how the curves were read (`read_on`: the frames as they are, even times between the frames' own, or the pictures' own times), the repeats' rhythm (`pictures.{every, pictures, on, repeats, places}`) and the clock's rhythm a beat sits at |
| `groups` | `points_per_frame.{median, min, max}` (moving with the track), `several` (false: one thing, or nothing point-like), `members_followed`, `on_the_sensor`, `track_against_background_px` and `scene_told_apart` (under 20 px, points of the scene cannot be told from members, and all are counted), `noise_px`, `pairs[]` each with `separation_px`, `separation_range_px`, `wander_px` (about a straight line in time) and `wander_over_noise`, `rigid` (true: every pair within 2 times the noise; false: the median pair over 3 times and 1 px; null: neither, or too few), `finding`; beside it, where `several`, two calibrated readings on the members that share 60 frames or more: `one_body.{outcome, finding, members, frames, rank, off_rank_px, jitter_px, ratio, ratio_line, floor_px, kpss, p}` (`outcome` "one rigid body", "several" or "cannot say": fewer than four members, or under 60 frames together) and `places.{outcome, finding, members, frames, scaled, one_body_not_ruled_out, pairs[]}` (`outcome` "keep their places", "wander" or "cannot say"; `one_body_not_ruled_out` true where they wander and `one_body` did not say "several": one rigid body that turns changes its members' distances in the picture too; each pair with `separation_px`, `wander_px`, `jitter_px`, `ratio`, `kpss`, `p`, `adf`, `adf_line`, `large`, `keeps_going`, `returns`, `outcome`; `scaled` false for two members, whose separation a zoom would change too); a reading that cannot say is in `no_power`; in `run`, `skipped_because_size_px` for a thing larger than a point |
| `tether` | `object_size_px` (measured in the stack unless `--size`), `moved_on_screen_px`, `repeated_frames`, `stack_noise_dn`, `stroke_mask` (the overlay's thin bright strokes were masked), `hangs`, the stage's first outcome (IDEAS.md H5): "hangs", "beside it", "nothing tied" or "cannot say" -- whether something that moves with the object keeps to a line under it or over it, within 18 deg of the picture's vertical; `hang` (its record: `outcome`, `of` ("companion", "line at the object", "fellow member" in `run`, or null), `line`, `vertical` (always "the picture's": nothing here knows which way is down in the world), `why` and `cannot` where it cannot be said ("still", "unsure", "few", "roll", "small"), `rule.{vertical_deg, chance, frames}`, `said`); `line`, the line from the object to its companion or null (`off_vertical_deg`, its angle from the picture's vertical at the median of the frames that show it, whichever end is up; `angle_deg` from straight down, + right; `above`; `spread_deg`, `sd_deg`; `within`, the share of the frames inside the gate; `length_px`, `length_spread`; `chance`, how often a line at a random angle lies as near the vertical; `same_picture_on` and `read_against`: whether the companion's place was read by sliding the object's own picture over it; `scene.{roll_deg, scale, read_on, steps}`, the picture's own turn and change of scale over the line's frames, null where too little scene could be read); `scene`, the same over the whole track; `at_object`, a line that starts at the object, read on rings about it inside the ring that is searched (`direction_deg`, `strength`, `mirror`, `seen_on`, `beside_on`, `reach_px`, `out_to_px`, `line`, and `starts`: whether it is one); `searched_px` ([inner, outer]: the ring about the object that was searched for a companion, in px; nearer in is the object's own picture, which `at_object` reads), `candidates[]` each with `r_px`, `r_over_size`, `direction_deg` (0 = straight down the image, + right), `sign`, `contrast_dn`, `dog_dn`, `z` (on the object stack), `z_control` (the same place on the stack of the track run backwards), `seen_on_frames` (share of single frames it is there at exactly that offset), `jitter_px` (across its own spread) and, since 0.5.2, how it was re-found frame by frame from the stack's offset, never past its leash: `followed_on` (the share of the frames it was seen on), `followed_frames`, `stretches`, `followed_jitter_px` (its scatter about a smooth path), `scene_share` and `scene_moved_px` (the share of the scene's motion against the object that it makes, and how far the scene moved: about 0 tied to the object, 1 a piece of the scene), `screen_share` and `screen_moved_px` (the same against the screen), and the verdict `co_moving`, or why not: `scene`, `screen`, `seldom` (seen on too few frames), `jumps` (no smooth path); `companion` (the one kept, or null); `swing` (the companion's alone, null where nothing is tied: until 0.5.2 a refused candidate's could stand here) with `frames`, `repeated_frames_dropped`, `span_s`, `separation_px`, `separation_range_px`, `step_over_separation`, `smooth`, `angle_mean_deg`, `angle_sd_deg`, `period_s`/`power` (periodogram), `period_fit_s`/`period_err_s` (the sinusoid, the estimator; a block bootstrap of its residuals), `amplitude_deg`, `residual_deg`, `wander` (the period against a slow wander of the angle's own size and correlation, since 0.5.2: `p`, the share of drawn wanders as strong, `period_s`, `power`, `cycles`, `r1`, `bins`, `draws`), `swings` (a period by the cycles in the window that also beats the wander), `period_refused_s` (a period the wander null refused: no swing), `tentative` (true from 1.5 cycles, false from 2), `period_used_s`, `cycles`, `line_length_m` = g T^2 / 4 pi^2 and `line_length_err_m` (the pivot is the balloon's centre), `finding`; `--seed DX,DY` follows a companion from a given offset; `--no-stroke-mask` when the line on the object is itself bright |
| `comotion` | `verdict`, `finding`, `pairs`, `whole.{rel_D, rel_D_per_s, obj_D, flow_D, dt, …}`, `legs`, `sweep`, `flow_near_zero_zone` |
| `stars` | `verdict` ("MOVES", "HOLDS STILL", "CANNOT TELL" or "NO POWER"; null with no object named), `finding`, `object.{named_by, rate_px_s, err_px_s, vx_px_s, vy_px_s, direction_deg (clockwise from up), rate_deg_s, err_deg_s (with --fov or --graticule), span_s, frames, frames_measured, scatter_px, t0, t1, picture_speed_px_s, asked_px_s, controls (the stars measured over the object's own frames), field_controls, bound_px_s (19 in 20 of them under it), controls_median_px_s, share_as_fast, p}`, `candidates[]` (with no object: the tracks that move against the others, each `track`, `rate_px_s`, `err_px_s`, `t0`, `t1`, `x`, `y`, `frame`, `share_as_fast`), `frames`, `frames_fitted`, `frames_total`, `points_median`, `stars_fitted_median`, `miss_median_px`, `segments`, `lens_k1`, `lens_test.{k1, chi2_drop, kept, why, stars_drift_with_px_s, stars_drift_without_px_s}`, `tracks`, `tracks_followed`, `control_s`, `stars_median_px_s`, `stars_p95_px_s`, `zoom_range`, `turn_range_deg`, `k_px_per_rad`, `k_from` (the plate solve's where it solved and neither --fov nor --graticule was given), `plate` (null with --no-plate; `{solved: false, why, frames_tried}` where no frame solved; else `{solved, frame, k_px_per_deg, k_px_per_rad, k_ref_px_per_rad (at the first fitted frame's zoom, as the rates), fov_deg, fov_h_deg, fov_diag_deg, ra_deg, dec_deg (J2000), roll_deg (the picture's up, east of north), errors.{centre_arcmin, roll_deg, k_rel_fit, k_rel_lens, k_rel} (the stated errors: k's allows a lens term no fit could show), err_k_px_per_deg, lens, rms_px, n_matched, matched[] ({point, hr, name, v, x, y, miss_px}), hypotheses, tried, chance, alpha, alpha_each (each blind try's share), parts[] (each part of the field that shares no stars with the others: {part, frames, solved, frame, frames_fitted, k_px_per_deg, ra_deg, dec_deg, roll_deg, n_matched, rms_px, chance}), frames_fitted, frames_total, tracks_named, stars_fitted_median, miss_median_px, k_range_px_per_deg, turn_deg, object.{frames, ra_deg, dec_deg (first and last), rate_deg_s, err_deg_s, err_k_deg_s (from k's error), heading_deg (east of north), scatter_deg}, sky (with --time and --place).{time_of_frame, centre_az_deg, centre_alt_deg, zenith_from_up_deg, horizon_px, bodies_in_picture[] ({body, mag, x, y, alt_deg, point_px, miss_px, sep_deg, chance}), object_az_deg, object_alt_deg, object_rate_against_horizon_deg_s, object_heading_deg, object_sunlit.{state, least_height_km, twilight, frame}}}`), `needs`. Rates are in pixels at the first frame's zoom |
| `sky` | `time`, `place.{lat_deg, lon_deg, height_m}`, `sun` and `moon` and `planets[]` (each `{body, az_deg, alt_deg (as seen), alt_geometric_deg, ra_j2000_deg, dec_j2000_deg, distance_au, rate_deg_s, heading_deg (clockwise from up as seen facing it), mag}`, the Moon with `lit_fraction`, `phase`), `twilight` ("day", "civil twilight", "nautical twilight", "astronomical twilight", "night"), `stars[]` (to --vmax: `{hr, name, v, az_deg, alt_deg, rate_deg_s, heading_deg}`), `vmax`; with --at: `at.{az_deg, alt_deg, radius_deg, alt_min_deg, rate_deg_s, heading_deg}`, `near[]` (nearest first: `{kind, name, hr, mag, sep_deg, rate_deg_s, heading_deg, chance (a random line of sight above alt_min, here and now, with a body as bright that close), chance_from, object_rate_deg_s, rate_ratio, heading_diff_deg}`), `sunlit.{state ("lit", "daylight", "never", "ground"), least_height_km, centre, first_light, whole_disc (each {state, distance_km, height_km}), sun_alt_deg, twilight, earth_radius_km}`; `satellites` (with --tle, or a `source` given to `sky.measure`: `{tle, built, sgp4_installed, up[]}`, each satellite above the horizon `{body, kind, az_deg, alt_deg, alt_geometric_deg, ra_j2000_deg, dec_j2000_deg, range_km, height_km, rate_deg_s, heading_deg, lit}`; a satellite in `near[]` has kind "satellite", `range_km`, `height_km`, `lit`, and no magnitude; in this version --tle's `tle_source` is a stub, `built` false, and `needs` says so). No time or no place: exit 5 |
| `symbology` | `boresight.{x, y, how}`, `method`, `trial` (a method chosen by `auto` is tried on 20 frames first: `{frames, solved}`, and none solved ends it there), `pointer_colour.{hue_deg, how, width_deg}` (only where `hue` found the pointer drawn in a colour that is not warm: the hue it read off the frames), `frames_solved`, `radius`, `radius_is_fixed` (false: the angles are unreliable), `position_step_px` and `theta_step_deg` (hue places the glyph to half a pixel; the template, whose peak is placed between pixels by a parabola, and chroma, a centroid, have no step: null -- unless `drawn_at_whole_pixels`, the template finding the glyph on whole pixels in 90 % of frames, as PR135's "N" is: then the step is the video's, 1 px), `theta_deg_per_px_of_boresight` (theta is only as good as the boresight), `rotation[]` each with `dtheta_dt`, `dtheta_dt_se` (the fit's standard error), `resolvable_deg_per_s` (the larger of one step over the window and twice `dtheta_dt_se`: a slower rotation is not seen), `resolvable_by` (`one step` or `scatter`) and `sense`, `corner_brackets` |
| `tracksheet` | `frames`, `detected`, `interpolated`, `outside_every_track`, `contrast_dn.{median, minimum}`, `weak_frames` (a tracked position with no source under it) |
| `streak` | `exposure_share`, `exposure_s`, `length_px` and `exposure_from` ("the dash fitted whole" where the fit holds on three frames or more with a length of 4 px or more, else "the half-peak length"), `half_peak.{exposure_share, exposure_s, length_px}` (the half-peak reading, reported until 2026-11-07), `speed_px_per_frame`, `blur_px`, `blur_from`, `scene_out_frames` and `scene_left_frames` (read less the median of the neighbours 4-6 frames away, or as they are: `--scene-in` reads all as they are), `fit.{frames, tried, lengths, z, min_px, exposure_share, exposure_s, length_px, width_px, angle_off_deg, share_first, share_last, flux_clock}` (`flux_clock.{n, dlnE_dt, dlnE_err, change, T, band, level_change, rms}`: T from the dash's flux as 1/R^2, s after the track's last frame, only if the object is a steady point), `centres` ({frame: [x, y]} where the fit holds; `--centres CSV` writes them as a track), `projective.{track, centres}` each `{T, t_z_err, closing, fits, jitter_px, misfit, straight_rms}`, the beads' `dashes_read`, `band_hz`, `bead_spacing_px`, `bead_hz`, `bead_ratio`, `bead_p_noise_alone` (a reading, never a flicker found), and `rows[]`: a frame each with `speed_px_per_frame`, `length_px` (half-peak), `peak`, `read_on`, `fit` ({x, y, length_px, angle_off_deg, width_px, amp, flux, z, rms} or null), `fit_holds`, `fit_why`, `level` |
| `integrity` | the whole of `_integrity_report.json`: `record`, `container`, `levels` (the clip's levels, read on its luma as the file has it, method §50: `declared` (as `clip.encoding.levels`, with `pix_fmt`, `bits`, `luma`), `extraction`, `nominal`, `frames_read`, `lowest`, `highest`, the shares of pixels `below` and `above` the nominal range and `at_0` and `at_255`, `scene` the same with the symbology and blocks left out, and with a track `object`: `frames`, `past_nominal` (the core past 235, or under 16 for a dark object), `extraction_cuts` (frames whose extracted core is cut at 255 or 0 where the file's is not), `median`, `extreme`; null where the stream has no 8-bit luma), `scene`, `object.{test}.{verdict, finding, …}` (the halo's clipped core a flat top on the picture with its headroom since 0.4.4), `selftest`, and `object_described_as.{size_px, dark}` |
| `run` | `conclusion` (`label`, `headline`, and `in_short`: the one short sentence the window's card says under the label, or where an integrity check flags the object, that flag, whatever the label: since 0.6.0), `bottom_line`, `identified_by`, `stages` (the report's lines), `fields` (each stage's fields, as above) |
| `run --each DIR` | `asked`, `tally.{asked, followed, members, groups, others, missing, same, sentence}` (with `--objects`); `objects[]` (one a folder: `object`, `folder`, `chosen_as`, `group` ({object, member} for a member of a group's), `same_as` ({same_as, on, shared} for one followed on what another was), `marks`, `marked_frames`, `placed_by`, `measured`, `frames`, `followed`, `stopped`, `bottom_line`, `track_sheet_looked_at`, `report`, `track_sheet`, `error`), `list` (the page, `<tag>_objects.md`), `states` |
| `report DIR --index` | `objects[]` and `list`, as `run --each` gives them, read again from the folders |
| `batch` | `out`; `units[]` (one a video: `k`, `name`, `folder`, `id`, `state`, `step`, `error`, `make_same`, `mcdonald`, `started`, `finished`, `alive_s`, `wall_s`, `host`, `job`, `attempts`, `peak_rss_mb`, `frames_on_disk`); `tally.{videos, by_outcome, objects, by_object_state, by_label, by_grade, no_power_by_stage, makes, this_make, other_make, sheets_looked, audits_looked, unit_seconds}`; with `--slurm`, `script`, `submit`, `jobs`, `table_job`, `classes[]` (`minutes`, `mem_mb`, `units`, `array`); with `--audit`, `audits.{object-N: {seed, draws, frames, whole, rule, drawn[] ({k, frame, x, y, weight, times}), sheet, looked ({by, agent, when, wrong, wrong_draws, bound, exact} or null)}}`. The table's rows are in `DIR/batch.json`, not in the envelope |
| `plant` | `stretch`, `settings`, `levels`, `overlay`, `scene`, `skipped`, `plants[]` (above); with `--score`: `plants[]` (`found`, `rank`, `strength`, `score`, `shared`, `px`, `polarity`, `points`), `others[]`, `found`, `planted`, `rows` |

A stage that could not decide is in `no_power`, not missing: `layers` on a
window shorter than a second has `px_per_s` all null *and* says so there.
`comotion` with no usable pair, `symbology` with no pointer found, `stars` with too few stars and `sky` with no time
or place exit 5.

## Exit codes

| | |
|---|---|
| 0 | done |
| 1 | a bug: a Python traceback, which should be reported, not worked round |
| 2 | the command line was wrong: an unknown command or option, a `--set` that cannot be read or is not on the clip |
| 3 | this machine lacks something: ffmpeg, or a window to open |
| 4 | the input is not there, is not a video, or is a record id that resolves to none or several |
| 5 | nothing to work on: no marks, no object marked for `--link`, or the link acquired nothing |

With `--json` the envelope is printed for 2–5 as well, with `exit` and `error`
set. After a 5 from `--link` the marks are still saved; `no_power` holds what
the linker said.

## What a person can do that you cannot, and the other way about

Nothing, by design: a thing the window can do and the command line cannot is a
bug, and the reverse. The window's overview, candidates and loupe are `look`;
its Find the object is `look --propose`;
its click is `--set`; its `l` is `--link`; its `s` is what `--no-window`
writes; File → Open marks is `--load`; its Measure menu is `run`, the form in
it is `run`'s options (both are made from `stages.KNOWN`), and the question it
asks under the track sheet is `--i-looked`. If a person opens a marks file you
wrote, the window shows each of your marks as `agent`, with your reason.

## How to write what you found

The person who asked for the measurement is usually not in the field. Ravi Kopparapu, handing an
agent a witness's phone clip (2026-11-01): "Please write the output file explaining clearly and in
simple language that even an undergraduate student can understand. For plots, please clearly label
the axis or any text that explains what it means in the similar language." Write that way by
default: the short answer first, then each step as the question it answers, one figure for each
with its axes named in words, every symbol said in words where it is first used, and a table of how
sure each claim is and what would make it surer. The report's own conclusion line and the window's
pages are written in those words already (`docs/method.md` keeps the trade's); match them, and
keep "no power" as an answer rather than a number the video cannot support.
