"""The standard case report: one clip, every stage, in a fixed shape.

The shape is not arbitrary. It is the structure the hand-written workups
converged on over two dozen clips, and each section earns its place:

    Conclusion         the one sentence a reader takes away, and how firm it is -- tentative,
                       or none -- then the checklist: each test as a question in plain words with
                       its answer in a word (Yes, No, Partly, Can't tell, Not yet) and why in a
                       line; and, folded under it, what can be said in one paragraph, with the bounds
    What the clip is   container, cadence, geometry, provenance if any
    The four unknowns  k, R, theta and v_own: constrained, assumed, bounded or missing, by which route, and
                       the released datum that would close each (ROADMAP 0.4, objective 6)
    Measurements       per stage, with the inputs each one needed
    What has no power  the tests this clip cannot decide -- never dropped
    What would close it  the specific missing quantity, named
    Reproduce          the exact commands

"What has no power" and "What would close it" are the two sections that make
the rest trustworthy. A report that lists only what it found reads as a
result; the same report with its blind spots named reads as a measurement.
Most clips in this subject deserve the second.

A `Case` accumulates stage results as they are produced, so a partial run
still writes a coherent report saying which stages ran.
"""
import contextlib
import io
import json
import math
import platform
import re
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from . import __version__
from .kinematics import A_SOUND, aspect_from_tau, backtest_short, bound_said, path_said, pm
from .projective import TILT_OWN, TILT_STRAIGHTER, depth_said, held_to, lens_could, lens_said, pct, swings_said, trend_px


STOPPED_BEFORE = "stopped before "     # a note, then the step that never started: stages.run_case writes it, stopped_in() reads it
# A brightness beat in this band is the rate of a wingbeat -- gulls and crows near 3 Hz, pigeons near 8, small birds
# to the low twenties -- and the conclusion then names a bird as the leading explanation (Jacob, Galileo flyer 2,
# 2026-10-07). Below it a blinking light (an aircraft's strobe, about once a second) beats; above it nothing a camera
# at 60 frames a second resolves. The alternatives are named with it: the flicker stage cannot tell them apart.
WINGBEAT_HZ = (2.0, 25.0)
BIRD = "Beats like a bird"             # the conclusion's label for a beat in that band (Jacob, 2026-10-12): the window draws a bird by it
# ... and a bird is named only from a beat at least this share of the object's brightness: a floor set from a null at a
# stated rate (2026-11-07; docs/method.md section 43; `tools/sweep/floor.py set`), where 8 % had been chosen by eye on
# 2026-10-19. The null: the Svanstrom labelled infrared set's 307 known aircraft, drones and helicopters (286 clips), each
# measured by `flicker` on its label boxes as `run` measures, by both rules, at d46d3a8 (flicker as 0.4.3 released it).
# The rule, written down before they were measured again: the smallest floor at which no more than BIRD_FLOOR_RATE of
# them are named a bird, the median over 2,000 resamples of their clips -- the stage's rule 7.0 % (5-95 % 4.7-15.4), the
# paper's 5.1 % (3.1-7.9) -- the larger, rounded up to 0.5 %. At it the stage's rule names 3 of the 307 (1.0 %; by clip
# 0.0-2.3 %; the exact one-sided 95 % bound 2.5 %, so "about 1 in 100", never "under"): helicopter 043 at 21 % over a
# fence line, drone 059 at 15 % at 10.0 Hz (a third of the frame rate), helicopter 024 at 7.8 %; the paper's 2 (0.7 %,
# bound 2.0 %). Birds named: 30 and 27 of 125. At one object in twelve a bird it prices a false bird at 1.1 (stage) and
# 1.5 (paper) times a missed one, where the beat's tests alone priced it at 0.2-0.3 (the biology survey's B24). The set
# does not pin its exact value -- chosen on half the clips, it ranks at or under the median of 41 candidate floors on the
# other half 45-47 % of the time (`tools/sweep/pbo.py`, E9) -- but a floor beats none out of sample on every half. Tested
# once, frozen, on the set's visible-band clips, which it was not set on: 2 of 190 non-bird tracks named (1.1 %, bound
# 3.3 %), not shown above its rate. A fainter beat is still said, as one, with the rate.
# Since then two of the three named non-birds have gone, and the floor is as it was set: drone 059 on 2026-11-13 (its
# held pictures read as a cadence in blocks; method section 35) and helicopter 043 on 2026-11-17 (its beat follows its
# track's own jitter, not a fence line; section 69). The record names 1 of the 307 under either rule (0.3 %; bound 1.5 %).
BIRD_FLOOR = 0.07
BIRD_FLOOR_RATE = 0.01   # ... the share of known aircraft, drones and helicopters the floor lets be named a bird: the words say it
# A thing of known size in the picture gives the speed across the line of sight at that thing's distance: no faster
# where the object is no farther away. Under the speed of sound, that bound is the finding (JAIS Technical Note, PR149:
# "supersonic relative velocities can be excluded"; Jacob, 2026-10-22, exercise 2): the window draws sound's wavefronts by it
SUBSONIC = "Subsonic motion"
# A field of view (or angle marks) turns pixels into angles, and nothing gives the distance: the size and the speed both
# follow from a distance, so the headline says where a bird, a weather balloon and a fighter jet would be (Jacob,
# 2026-10-22, exercise 3: "This gives a sense of what is learned by obtaining FOV")
INDETERMINATE = "Indeterminate, range needed"
# A field of view and a distance give omega R, the speed across the line of sight: the least the speed relative to the
# platform can be. Past the speed of sound that settles it; under it, the motion toward or away from the camera could
# still take it past, until an angle or a range rate is given (Jacob, 2026-10-22, agreed: "those look good to me")
SUPERSONIC = "Supersonic motion"
ANGLE_NEEDED = "Indeterminate, angle needed"
KEPT_IN_VIEW = "The camera kept it in view, so its speed is not measured here."
# The window's card says the conclusion in one short sentence under its label, for the whole of it is in the full report
# (Jacob, 2026-11-23: "condense this down to a single short sentence ... for all verdicts"): `Case.in_short`, at most
# this many words, which the tests hold for every conclusion they make
IN_SHORT_WORDS = 20
FLAMES = ("sky lantern", "candle flames")   # flicker's bands for a flame (item 11, 2026-10-20): per object, its own phase -- a
                                            # look-alike the members being out of step does not clear, so the bottom line says so
# The rotor's look in the labelled infrared set's measurements of record (flicker's item 14; `Case.rotor_said`): (tracks
# with the mark, tracks) among the helicopters and the birds whose beat would have named a bird, counted from the set's
# table by tools/controls/rotor_count.py, which test_controls holds this to (IDEAS N26; method section 130). Until 0.6.0
# the sentence said "6 of 8 helicopters ... against 1 of 50 birds", a count of 2026-10-25 (30 of the set's birds and 20
# Galileo birds outside it) that the record of 2026-11-07 had left behind.
ROTOR_RECORD = dict(helicopters=(3, 7), birds=(0, 31), counted="2026-11-28")
# The groups stage's `places` outcomes the group sentences read (`Case.group_places`; groups.KEEP and groups.WANDER, kept
# here so that the window imports no part of the stage; test_reduction holds them equal)
PLACES_KEEP, PLACES_WANDER = "keep their places", "wander"
# how the camera's own speed is known (`Case.camera_speed`): the aircraft's speed given, or a still camera given (section 131)
CAMERA_SPEED_BY = "given (the aircraft's speed)"
STILL_SPEED_BY = "given: the camera stood still"
# The four unknowns of the velocity equation (JAIS Technical Note: omega = v_px f / k, omega R = |v_obj - v_own| sin theta),
# and for each the datum a release could give that would close it (ROADMAP 0.4, objective 6: the Note's census of what
# the released videos withhold, made a table of every case, which 1.0 sums over the corpus)
LEDGER_CLOSES = {
    "k": "the sensor's field of view at this zoom -- printed on the display, or the footprint's width with the slant "
         "range on a data bar (FVW / SLR)",
    "R": "the slant range to the object (a laser range, a data bar's SLR with the object at the cross), or its position "
         "from a second sensor",
    "θ": "the object's direction of motion, or its range at two times (a range rate)",
    "v_own": "the platform's ground speed and track, from a data bar or the flight's log",
}

def floor_said():
    """BIRD_FLOOR_RATE in words: "1 in 100"."""
    return f"1 in {round(1 / BIRD_FLOOR_RATE):,}"


def short_breaks(text):
    """Why `text` is not one short sentence, or "" where it is one: more than `IN_SHORT_WORDS` words, no full stop at
    its end, or a second sentence or clause chained on inside it (a full stop, a colon, a semicolon, a question or an
    exclamation mark before a space). The tests hold `Case.in_short` to it for every conclusion they make."""
    words = len(text.split())
    if words > IN_SHORT_WORDS:
        return f"{words} words"
    if not text.endswith("."):
        return "no full stop at its end"
    return "more than one sentence" if re.search(r"[.!?:;]\s", text) else ""


def own_beats(ff):
    """{name: beat} of the flicker stage's fields: the beats that are the object's (or members') own -- none
    unless the stage found a beat, and of a group's members only those whose beat passed the tests
    (`strong`, since 2026-10-09; a case from before has every member's)."""
    if not ff.get("beats"):
        return {}
    strong = ff.get("strong")
    return {n: b for n, b in (ff.get("beat") or {}).items() if strong is None or n in strong}


def bird_beats(ff):
    """{name: beat} of the flicker stage's fields: the beats that would name a bird, by the rule `Case.conclusion` keeps -- a
    beat of its own that comes back, at a wingbeat's rate, at BIRD_FLOOR of the brightness or more. What the sensor's shake
    may make is not asked here: this is what `run` reads the shake for (flicker's item 17)."""
    return {n: b for n, b in own_beats(ff).items() if b.get("comes_back", True) and WINGBEAT_HZ[0] <= b["hz"] <= WINGBEAT_HZ[1]
            and (b.get("amplitude") is None or b["amplitude"] >= BIRD_FLOOR)}


# numbers for the sentences that place a bird, a balloon and a jet: their sizes are a kind's, so two figures say all
# they can ("1.5 km", "3,500 m/s"); and the kind an object is near in size, by the same sizes (`figures.BIRDS`, `OBJECTS`)
def _two(x):
    return float(f"{x:.2g}")


# the fan's one-sidedness given a number, under a stated measure (the pure-mathematics survey's M2, its section 3.2): for
# a direction drawn isotropically cos theta is uniform, so the speed over the speed across the line of sight, 1 / sin
# theta, is more than m with probability 1 - sqrt(1 - 1 / m^2)
ISOTROPIC = ("With its direction drawn isotropically (nothing favouring one), the speed is within 15 % of this half the "
             "time, more than twice it one time in 7.5 and more than ten times it one time in 200")


# what `Case.extent` calls the size a track was followed at: a scale for finding a thing (on a track given with no size, the
# default), not a width measured. Good enough for "about"; a limit is not to be built on it (PR051's drift, `run --track`
# with no size: 9 px, where the thing is 53 wide at half its peak, gave "at most 0.36 m", five times too small).
SPOT_SIZE = "the spot size the track was followed at"
SPOT_DEFAULT = "the tracker's default spot size"          # SPOT_SIZE where nothing set it: no marks, no --size (2026-11-13)
SPOT_NOT_MEASURED = "an assumption, not a measurement"   # what is said of SPOT_DEFAULT wherever it would stand for a size
SPOTS = (SPOT_SIZE, SPOT_DEFAULT)
LENGTH_SIZE = "measured: its length at half its peak brightness, the median over its track"

# The checklist under the conclusion (Ravi Kopparapu, 2026-11-01: a report "that even an undergraduate student can
# understand"; Jacob: "a checklist form that lists off each test, in a nicely formatted table, with a simple answer of the
# test result"): each test as a question in plain words, and its answer in one of five words. "Can't tell" is a verdict
# (the package's third rule: a test that cannot decide has not passed), never dropped for a "No".
YES, NO, PARTLY, CANT, NOT_YET = "Yes", "No", "Partly", "Can't tell", "Not yet"
# ... and the integrity row's two (2026-11-07, the diagnostic survey's Dx7): its checks have never been tried on a real insert
# (the corpus holds no known one; a synthetic disc stands in, method section 2) and one false flag of theirs is known (a line
# of birds in AARO's PR-016, dark rings read as a drawn line), so what they find is said as agreement, not as a Yes or No
CONSISTENT, INCONSISTENT = "Consistent", "Inconsistent"
ANSWERS = (YES, NO, PARTLY, CANT, NOT_YET, CONSISTENT, INCONSISTENT)
CHECKS = {
    "video": "Does the video have repeated frames or sudden changes of brightness?",
    "camera": "Did the camera move while it filmed this?",
    "moves": "Does the object move against the background?",
    "straight": "Does it move in a straight line at a steady speed across the picture?",
    "closing": "Is it coming toward the camera, or going away?",
    "beat": "Does its brightness beat, as a bird's wingbeat would?",
    "lookalike": "Could something other than a bird beat like this?",
    "flash": "Does it flash in a regular train, like an aircraft's light?",
    "single": "Is it a single object?",
    "with": "Does anything move along with it (a line, a load, a companion)?",
    "through": "Does it move through what is around it, rather than drift with it?",
    "added": "Is it consistent with the camera's own picture, rather than added afterwards?",
    "real": "Can its real speed and size be worked out?",
    "chosen": "Did a person pick out the object by eye?",
    "checked": "Has a person checked that the track stays on the object in every frame?",
}


# The hand-held guard (IDEAS AM4, method section 106; seven phone clips sent to the maintainer, 2026-11-20): on a phone's
# or a consumer camera's clip whose background gave no motion to set the object's against, the object's motion in the
# picture is the camera's and the object's together, and nothing in the case separates them. The bottom line says so in
# place of the turn, the comparison, the change of velocity and the ways of moving; the headline and the checklist agree.
NOTHING_BEHIND = ("With nothing behind the object to measure against, its motion in the picture is the camera's and the "
                  "object's together, and nothing here separates them.")
NOT_READ = "So the bends, the sudden changes and the ways of moving its track shows are not read as the object's."
NOTHING_BEHIND_HEAD = "Nothing behind it could be measured against, so that is the camera's motion and the object's together."
# ... and where the stars stood in for that background (`stars` in `run`, the amateur handoff's decision 7; method section
# 118): the frames still had nothing to follow, and the stars' own sentences follow these (`Case.stars_said`)
NOTHING_FOLLOWED = ("Nothing behind the object could be followed from frame to frame, so its motion in the picture is the "
                    "camera's and the object's together.")
STARS_HEAD = {"MOVES": "That is the camera's motion and the object's together; against the stars, it moves about {r} pixels a second.",
              "HOLDS STILL": "That is the camera's motion and the object's together; against the stars, it holds still.",
              "CANNOT TELL": "That is the camera's motion and the object's together, and the stars cannot tell the two apart."}
# The same, as the card's one short sentence (TU9; at most IN_SHORT_WORDS words)
# where the stars give the object's angular rate (B4 29; method section 143): how the kinematics stage says it
# (`stars.sky_rate`), and the headline's first sentence at each distance
OMEGA_STARS = "the object's rate against the stars"
STARS_CROSSED = "Against the stars, the object crosses the sky at about {d} a second."
STARS_K = "the stars"              # as `stages.STARS_K`: a k from the stars starts so
STARS_SHORT = {"MOVES": "Against the stars, it moves about {r} pixels a second.",
               "HOLDS STILL": "It holds still against the stars, so its motion in the picture was the camera's.",
               "CANNOT TELL": "The stars cannot tell its motion from the camera's."}
# The labelled set the beat is weighed on (IDEAS AM5, method section 106): thermal infrared video from other cameras, which
# a phone's or a consumer camera's video is not drawn from
OTHER_CAMERAS = ("The labelled tracks that would weigh it are thermal infrared video from other cameras, not a phone's or a "
                 "consumer camera's. So it carries no weight here.")


def _near_vertical(line, picture=True):
    """How near straight down (or up) the picture a line lies, in words: "about 13° from straight down the picture"."""
    off = line.get("off_vertical_deg") or 0.0
    return (("under 1°" if off < 1 else f"about {off:.0f}°") + f" from straight {'up' if line.get('above') else 'down'}"
            + (" the picture" if picture else ""))


def hang_said(tf):
    """The tether stage's first outcome in the paragraph's sentences: does something hang under the object (IDEAS.md
    H5)? [] for a report made before the stage asked, for nothing tied, and where the object hardly moved on the
    screen (that is listed with the tests that could not decide). The claim is about the picture: a feature keeps to
    a line under the object or over it, near straight down the picture. Nothing here gives the camera's tilt, so
    the words never say straight down in the world; and a line at a random angle lies within 18 degrees of straight
    down one time in five, so the words say how often a chance line is as near as this one."""
    h = tf.get("hang") or {}
    line, out = h.get("line") or {}, h.get("outcome")
    if out not in ("hangs", "beside it", "cannot say") or h.get("of") in (None, "fellow member") and out != "cannot say":
        return []
    if out == "cannot say":
        if h.get("cannot") not in ("few", "roll"):
            return []
        return ["Whether anything hangs under the object cannot be said: "
                + ("what moves with it shows on too few frames to read the angle of the line between them."
                   if h["cannot"] == "few" else
                   f"the picture itself turned by about {(line.get('scene') or tf.get('scene') or {}).get('roll_deg') or 0:.0f}° "
                   "over these frames.")]
    where = "over" if line.get("above") else "under"
    at_it = h.get("of") == "line at the object"
    if out == "beside it":
        return [f"The line from the object to it lies about {line['off_vertical_deg']:.0f}° from straight "
                f"{'up' if line.get('above') else 'down'} the picture. So it is beside the object, not hanging under it."]
    odds = int(90.0 / max(line["off_vertical_deg"], 1e-6))
    L = [(f"A line starts at the object and points {'up' if line.get('above') else 'down'} the picture, {_near_vertical(line, False)}. "
          f"It shows on {100 * (tf.get('at_object') or {}).get('seen_on', 0):.0f}% of the frames, on that side of the object only."
          if at_it else f"It stays on a line {where} the object, {_near_vertical(line)}."),
         "Two things joined by a hanging line would lie that way. So would two separate objects, one keeping its place "
         + ("over" if line.get("above") else "under") + " the other.",
         ("A line at a random angle lies that close to straight up and down the picture "
          + (f"about one time in {odds}." if odds <= 50 else "fewer than one time in 50."))]
    roll = (line.get("scene") or {}).get("roll_deg")
    if roll is not None and roll >= 2:
        L.append(f"The picture itself turned by about {roll:.0f}° meanwhile.")
    L.append("Straight down the picture need not be straight down in the world: this video does not give the camera's tilt.")
    return L


# A caption under each of the report's figures, saying what to look at (sciencespeak's "Words on figures", 2026-11-07):
# by the end of the file's name, as `figures.report_figures` names them
FIGURE_CAPTIONS = (
    ("_track_frame", "The object's path drawn over a frame from the middle of its track. Each dot is half a second apart and "
                     "labelled with its time; the object is shown enlarged in a corner."),
    ("_size_speed", "How big the object would be, and how fast it would cross the line of sight, at each distance it could "
                    "be. Both grow with the distance, so one line carries both; where the field of view is not known, each "
                    "line is one field of view."),
    ("_speed", "The object's speed across the picture along its track, with the band its own scatter allows. A band that "
               "rises and falls means its speed changed."),
    ("_admissible", "Every distance, and every speed toward or away from the camera, that fits what was measured. The "
                    "shaded area is what the video allows."),
    ("_load", "How hard the object's turn would press on it at each speed. The red curve is the turn that was measured. Each "
              "bar is one kind of object, drawn at the greatest load it is built or known to bear, across the speeds it "
              "flies at. A kind could have flown the turn only where its bar reaches left of the curve."),
    ("_beat", "The object's brightness over time, and how strongly each rhythm is in it. A peak the background beside the "
              "object does not share is the object's own beat."),
    ("_controls", "Each dot is one labelled track of thermal video: birds in blue, aircraft, drones and helicopters in amber. "
                  "A filled dot had a rhythm of its own; an open dot shows only its strongest peak. The red dot is this object. "
                  "Above the dashed line, in the shaded band, a beat names a bird. Birds sit high even with no rhythm of their "
                  "own, because they are faint: much of the gap between the colours is faintness, not a beat."),
)


def template_extent(tc):
    """(p, how): the image extent of an object followed by its own picture, from the camera stage's check of its scale on
    the scene round it (`camera.template_check`, method section 120). Where the scene grew with it, its box with the
    camera's zoom taken out; where the scene held its scale, or the box held its size, its box on the median frame; where
    whether the camera zoomed is not measured, none: a size from a picture that grew for a reason not known is no size."""
    grew = tc["hi"] / tc["lo"]
    box = "the object's box, followed by its own picture"
    if tc["verdict"] == "zoom":
        return tc["size_px"], f"{box}: its median over the track with the camera's zoom taken out, in its first frame's pixels"
    if tc["verdict"] == "own":
        return tc["size_px"], (f"{box}, on the median frame. It grew {grew:.1f} times along the track while the scene round it "
                               "held its scale")
    if tc["verdict"] == "held":
        return tc["size_px"], f"{box}, on the median frame"
    return None, (f"not measured: its picture grew {grew:.1f} times along the track, and whether the camera zoomed or it came "
                  "nearer is not measured")


def tau_source(ta):
    """Where a measured tau (`Case.tau`) comes from, for the summary's time-to-contact row: its size along the track, and
    for an object followed by its own picture, how that size is read (method section 145); "given" for one a caller gave."""
    if ta.get("from") == "given":
        return "given"
    own = ("; its size on each frame is its own picture's scale against one frame's, matched with no sky in it"
           if ta.get("stage") == "camera" else "")
    return ("from its size along the track, which grows as a straight approach draws it (the looming law, its blur's share "
            f"taken out), at its last frame{own}; R / |Ṙ| with no range or field of view")


def template_tau(tc):
    """The tau reading of an object followed by its own picture (`camera.template_check`, method section 120): where the
    scene round it held its scale, its own picture's size on each frame (`approach.tau_own`, method section 145);
    otherwise none, with why, and `said`, the
    checklist's line. A growth the scene shared is the camera's zoom, and one not set against the scene is neither a
    zoom nor an approach: nothing reads a time to contact from it."""
    if tc["verdict"] == "own":
        return tc.get("tau")
    grew = tc["hi"] / tc["lo"]
    if tc["verdict"] == "zoom":
        said = (f"its picture grew {grew:.1f} times as the scene round it did, so the camera zoomed. With the zoom taken out, "
                f"its size held to within {tc['own_within']:.{2 if tc['own_within'] < 1.1 else 1}f} times, so no approach or "
                "retreat shows in it")
        return dict(route=None, said=said, why=(
            f"its size held to within {tc['own_within']:.2f} times once the camera's zoom is taken out. Over the {tc['read']} "
            f"frame pairs where the scene round it was read, the scene grew {tc['scene']:.2f} times and its picture "
            f"{tc['object']:.2f} times. So no approach or retreat shows in it"))
    if tc["verdict"] == "held":
        said = f"its picture held its size along the track, to within {grew:.2f} times, so no approach or retreat shows in it"
        return dict(route=None, said=said, why=said)
    return dict(route=None, said=(f"its picture grew {grew:.1f} times along the track, but whether the camera zoomed or it came "
                                  "nearer is not measured"),
                why=(f"its picture grew {grew:.1f} times along the track. Whether the camera zoomed or it came nearer is not "
                     f"measured. {tc['why'][0].upper() + tc['why'][1:]}"))


def plainer(text):
    """A stage's own words with the trade's units and names made plain, for a checklist row's line."""
    for pat, to in ((r"\bclips?\b", "video"), (r"\bpx/s\b", "pixels a second"), (r"\bpx\b", "pixels"), (r"\bfps\b", "frames a second")):
        text = re.sub(pat, to, text)
    return text


def _far(m, two=True):
    r = _two if two else (lambda x: float(f"{x:.3g}"))            # a distance given: three figures of it
    return f"{r(m / 1000):g} km" if m >= 1000 else f"{r(m):g} m"


def _span(a, b):
    return f"{_two(a):g}–{_two(b):g} m" if b < 1000 else f"{_far(a)}–{_far(b)}"


def _num(v):
    return f"{_two(v):,.0f}"


def _deg(rad):
    """A turn rate in the picture as degrees a second: whole degrees from 1° up, two figures under it, so that an
    object the camera held does not "move about 0° a second" (clip W's 0.09°, 2026-11-01)."""
    d = math.degrees(rad)
    return f"{d:.0f}°" if d >= 1 else f"{_two(d):g}°"


def _omega_row(rad):
    """The table of variables' angular rate: radians a second to two figures (two decimals from 0.1 up), degrees through
    `_deg` (IDEAS AM39, the maintainer, 2026-12-05: "in 0.6.2"). Until then a rate from 0.01 to 0.1 rad/s read with two
    decimals and whole degrees: clip B's 0.75 degrees a second against the stars as "0.01 rad/s (1°/s)"."""
    return (f"{rad:.2f}" if rad >= 0.1 else f"{rad:.2g}") + f" rad/s ({_deg(rad)}/s)"


def _sky_deg(rad):
    """A rate on the sky against the stars as degrees a second, to two figures at every size (B4 29): measured to a
    fraction of a percent, 1.5 degrees a second is not "about 2"."""
    return f"{_two(math.degrees(rad)):g}°"


def _kinds():
    """Every kind an object is held against, (name, smallest, largest) in order of size: the bird's band, the bands
    (`figures.BANDS`) and the things of one size (`figures.OBJECTS`)."""
    from .figures import BANDS, BIRDS, OBJECTS
    return sorted([("bird", *BIRDS)] + list(BANDS) + [(n, s, s) for n, s in OBJECTS], key=lambda k: (k[1], k[2]))


def _like(size):
    """"about a fighter jet's size", "about a bird's or a weather balloon's size", "smaller than a bird": a kind is
    near where the size is in a bird's band, within a band by a quarter either way, or within 2.5 times a thing's."""
    from .figures import BANDS, BIRDS, OBJECTS
    kinds = ((["a bird's"] if BIRDS[0] <= size <= BIRDS[1] else [])
             + [" or ".join(f"a {w}'s" for w in n.split(" or ")) for n, lo, hi in BANDS if lo / 1.25 <= size <= hi * 1.25]
             + [f"a {n}'s" for n, s in OBJECTS if s / 2.5 <= size <= s * 2.5])
    if kinds:
        return f"about {' or '.join(kinds)} size"
    biggest = max(OBJECTS, key=lambda o: o[1])
    return ("smaller than a bird" if size < BIRDS[0] else f"larger than a {biggest[0]}" if size > biggest[1] * 2.5 else
            "between a " + " and a ".join(n for n, _ in OBJECTS) + " in size")


def clock(seconds):
    """A time in the video as the window's segment step shows it (`mark_qt.clock`): 0:30.00."""
    return f"{int(seconds // 60)}:{seconds % 60:05.2f}"


def written_again(report_md):
    """The report at `report_md` written again from its case file where this version words it otherwise, so that
    the report's page says what the card (read from the case file by this version) says. A tester, 2026-10-18: the
    cards said "A bird is the leading explanation" and the report "doesn't say bird at all" -- most likely a report
    written by a version before 0.2.14, which named no bird, beside cards that read its beat by a later one's rules
    (on 0.2.20 the same segment measured again finds no beat at all). Nothing is measured: `mcdonald report
    CASE.json` does the same. True where the file was written."""
    md = Path(report_md)
    try:
        now = Case.load(md.with_name(md.name[:-len("_case.md")] + "_case.json")).markdown()
        if md.read_text(encoding="utf-8") == now:
            return False
        md.write_text(now, encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return True


def _ffmpeg_version():
    try:
        out = subprocess.run(["ffmpeg", "-version"], capture_output=True, encoding="utf-8", errors="replace").stdout
        return out.splitlines()[0].strip()
    except Exception:
        return "unknown"


def clip_block(clip):
    """The clip, as every envelope and every case gives it: its size, its exact rate, the frames
    worked on, and how it was encoded (`clip.encoding`, with the GOP). A video that `mcdonald plant` wrote -- a test
    article with synthetic objects in it, not footage -- has `planted` too (`plant.test_article`: how many objects, and
    the file's own comment); any other video has no such field."""
    from .clip import encoding
    from .plant import test_article
    article = test_article(getattr(clip, "info", None))
    ck = (getattr(clip, "info", None) or {}).get("clock") or {}
    # the frames' own clock where it is not the header's (`clip.read_clock`; method section 100): only there, so that every
    # other clip's block is as it was
    told = ck.get("kind") in ("rounded", "uneven") or (ck.get("kind") == "even" and ck.get("rate") != ck.get("header"))
    return dict(width=clip.W, height=clip.H, fps=float(clip.fps), fps_exact=str(clip.info["fps"]),
                fps_note=clip.info.get("fps_note"), n0=clip.n0, n1=clip.n1,
                duration_s=float(clip.info.get("duration") or 0),
                encoding=encoding(str(clip.video), float(clip.fps)) if getattr(clip, "video", None) else None,
                **({"planted": article} if article else {}),
                **({"clock": {k: ck[k] for k in ("kind", "header", "mean", "rate", "steps", "period", "said")}} if told else {}))


def envelope(command, inputs, clip=None, files=(), results=None, no_power=(), needs=(), notes=(), exit_code=0,
             error=None):
    """What `--json` prints, the same shape from every command, so that something
    driving the package reads one structure and not six kinds of prose.

    It is a Case's stage, opened out: what went in, which files were written, what was
    found, and the two lists that make a result a measurement -- what this clip cannot
    decide (`no_power`, as [test, why] pairs, never dropped) and what would close the gap
    (`needs`). `exit` is the process's exit code and `error` the sentence that went with
    it; clip.EXIT_CODES says what the codes mean."""
    c = None if clip is None else dict(video=str(clip.video), **clip_block(clip))
    from . import gpu
    notes = list(notes)
    if gpu.computed_on():                             # only where a graphics card took part, among the things worth
        notes.append(COMPUTED_ON.format(card=gpu.computed_on()))      # knowing: the envelope's fields stay as they are
    return dict(command=command, mcdonald=__version__, inputs=inputs, clip=c, files=[str(f) for f in files if f],
                results=results or {}, no_power=[list(x) for x in no_power], needs=list(needs), notes=notes,
                exit=exit_code, error=error)


# The note an envelope carries where a graphics card took part in the command (`gpu.computed_on`)
COMPUTED_ON = ("computed on a graphics card, {card}: where it finds how far each small patch of a frame moved its numbers "
               "are the CPU's exactly, and its other arithmetic agrees with the CPU's to about one part in a million; "
               "printed words, verdicts and numbers are the CPU's, and numbers kept in the case file can differ slightly "
               "(--gpu none measures on the CPU)")      # as the report's line says (`Case.computed_on_said`; 2026-11-19, G9.2)


def _listed(words):
    """'1 and 2', '1, 2 and 3'."""
    words = [str(w) for w in words]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def made_one_said(made):
    """What a case says of several found objects made one object because someone said they are the same one (Jacob,
    2026-11-22: "an option to indicate that two different found objects are actually the same one"), as sentences:
    who said so and when; whose marks the track was followed from; a frame both had marked at different places; and
    what the track did where one object's marks meet the next one's (`stages.seams`) -- where it does not join them,
    and what Find's test of two rows found there (`seams_tested_said`, method section 127) -- said plainly: the
    person's word is the authority, as a hand mark is, and what the link found is not hidden. `made` is `Case.made_one`: {joins: `MarkSet.joined`'s records, seams}; the last record is the
    one said, the ones before it are named after it."""
    joins, seams = made.get("joins") or [], made.get("seams")
    if not joins:
        return []
    j = joins[-1]
    rows = j.get("what") == "rows"
    one = "row" if rows else "object"
    ks = [int(k) for k in j.get("of") or []]
    day, by = str(j.get("when") or "")[:10], str(j.get("by") or "someone")
    out = [(f"Rows {_listed(ks)} of Find's list were taken as one object" if rows else f"Objects {_listed(ks)} were made one object")
           + f" because {by}{',' if ',' in by else ''} said they are the same object" + (f" ({day})." if day else ".")]
    counts = [(int(k), len(v)) for k, v in sorted((j.get("marks") or {}).items(), key=lambda kv: int(kv[0])) if v]
    if counts:
        out.append(f"Its track was followed from the marks of {'both' if len(ks) == 2 else 'all of them'}: "
                   + _listed(f"{n} from {one} {k}" for k, n in counts) + ".")
    both = [int(n) for n in j.get("both") or []]
    if both:
        out.append((f"More than one of them had a mark on frame {both[0]}, at different places" if len(both) == 1 else
                    f"More than one of them had a mark on frames {_listed(both)}, at different places")
                   + f"; {one} {ks[0]}'s was kept.")
    for e in joins[:-1]:                             # made one before, of others made one before that
        was = "Rows" if e.get("what") == "rows" else "Objects"
        out.append(f"{was} {_listed(e.get('of') or [])} had been made one the same way" + (f" ({str(e.get('when'))[:10]})." if e.get("when") else "."))
    tested, verdict = seams_tested_said(seams or [])
    if seams is not None:
        apart = [s for s in seams if not s.get("reached")]
        for s in apart:
            how = (f"passes {s['px']:.0f} pixels from" if s.get("px") is not None else "does not reach")
            out.append(f"The track does not join them at frame {s['at']}. Followed from {s['of']}'s mark on frame {s['before']}, "
                       f"it {how} {s['to']}'s mark on frame {s['at']}.")
        if seams and not apart and verdict is None:
            out.append("Followed from those marks, the track passes through the marks of " + ("both." if len(ks) == 2 else "all of them."))
        out += tested
        gaps = [s for s in seams if s.get("reached") and s.get("missing")]
        for s in gaps:
            out.append(f"Between frames {s['before']} and {s['at']} the track has no position on {s['missing']} "
                       f"frame{'s' if s['missing'] != 1 else ''}: the object was not seen there.")
    out.append(SEAM_VERDICT.get(verdict, SEAM_VERDICT[None]).format(rate=seam_rate_said()))
    return out


# How often two different objects pass the seam test (`stages.seam_test`), (passed, tried): measured on the Find
# benchmark's development part (method section 127; 2026-11-28, Cannon job 64611551), pairs among the first 12 rows of
# Find's list on two different labelled objects, or on one and on nothing, made one as `several.join` makes them, every
# place where their marks meet tested. The 7 are a row whose first marks are on the labelled helicopter before it moves
# to a street lamp (6) and a bird's row before its label begins (1): at the seam, one object each
SEAM_RATE = (7, 1971)


def seam_rate_said(rate=None):
    """`SEAM_RATE` in words: "in none of 452 tries", "in 1 of 452 tries"."""
    k, n = SEAM_RATE if rate is None else rate
    return f"in {'none' if k == 0 else f'{k:,}'} of {n:,} tries"
# What the report of objects made one ends with (`made_one_said`), by what the seam test found (`seams_tested_said`):
# every seam arrives both ways; one does not; or no seam could be tested (or a case file made before the test).
SEAM_VERDICT = {
    "one": ("This is the test Find uses to take two of its rows as one object. On labelled videos it took two different "
            "objects for one {rate}. Look at the track sheet."),
    "not": "So no test here shows that they are one object. Look at the track sheet.",
    "part": "So the test does not show that they are one object everywhere they meet. Look at the track sheet.",
    None: "No test here checks that they are one object. Look at the track sheet.",
}


def seams_tested_said(seams):
    """(sentences, verdict) of the seam test (`stages.seam_test`, method section 127) where objects made one meet: the
    track followed on from one object's marks alone arrives on the next one's first mark, and followed back from the
    next one's marks alone on the first one's last, or it does not, said for the first seam that fails (or the first,
    where none fails) and counted for the rest. The verdict (`SEAM_VERDICT`'s key) is "one" where every seam was
    tested and arrives both ways; "not" where one was tested and does not; "part" where those tested arrive and
    others could not be tested (each side needs two marks); and None where none could be, and for every case file made
    before the test, whose seams have no `asked` (its report reads back with the words it had)."""
    tested = [s for s in seams if "asked" in s]
    if not tested:
        return [], None
    asked = [s for s in tested if s["asked"]]
    if not asked:
        s = tested[0]
        return [f"Where their marks meet at frame {s['at']}, one of them has only one mark on its side, so the track cannot "
                "be followed from either one's marks alone."], None
    fails = [s for s in asked if not s["arrives"]]
    s = (fails or asked)[0]

    def way(px, gate, end, frame):
        if px is not None and px <= (gate if gate is not None else 6.0):
            return f"arrives on {end}"
        if px is None:
            return f"is lost before {end}, on frame {frame}"
        return f"arrives {px:.0f} pixels from {end}, on frame {frame}"
    out = [f"Followed on from {s['of']}'s marks alone, the track "
           + way(s.get("forward"), s.get("forward_gate"), f"{s['to']}'s first mark", s["at"]) + ".",
           f"Followed back from {s['to']}'s marks alone, it "
           + way(s.get("backward"), s.get("backward_gate"), f"{s['of']}'s last mark", s["before"]) + "."]
    if len(tested) > 1:
        out.append(f"Their marks meet at {len(tested)} places. " + (
            f"The track gets there both ways at {len(asked) - len(fails)} of them." if fails else
            "The track gets there both ways at every one." if len(asked) == len(tested) else
            f"The track gets there both ways at {len(asked)} of them, and at the other {len(tested) - len(asked)} "
            "one of them has a single mark, so the test cannot be made there."))
    verdict = "not" if fails else "one" if len(asked) == len(tested) else "part"
    return out, verdict


def emit(env):
    """The envelope, alone on stdout. With --json everything said to a person goes to stderr."""
    print(json.dumps(env, indent=1, default=plain))


def inputs_of(args):
    """A command's parsed options as the envelope's `inputs`: what was given, not every default left unset."""
    return {k: v for k, v in vars(args).items() if v not in (None, False) and k != "json"}


@contextlib.contextmanager
def said_to_stderr(on=True):
    """With --json, stdout is for the envelope alone: what the command says to a person
    goes to stderr instead, and is kept, line by line, to go into the envelope as `said`.
    The list this yields is filled when the block ends. With `on` false it does nothing."""
    lines = []
    if not on:
        yield lines
        return

    class Tee(io.TextIOBase):
        def write(self, text):
            sys.stderr.write(text)
            kept.append(text)
            return len(text)

        def flush(self):
            sys.stderr.flush()

    kept = []
    try:
        with contextlib.redirect_stdout(Tee()):
            yield lines
    finally:
        lines[:] = [ln for ln in "".join(kept).splitlines() if ln.strip()]


def plain(v):
    """numpy's numbers and arrays as JSON's; anything else as its string."""
    return v.tolist() if hasattr(v, "tolist") else str(v)


def _double_said(hz, dbl):
    """flicker's words for a beat's double ("its double", or folded through the frame rate), imported where used:
    flicker imports this module."""
    from .flicker import double_said
    return double_said(hz, dbl)


class Found:
    """What one stage found. Every stage function returns one, and nothing in it knows
    who asked: `mcdonald run`, the stage's own command and a window all read the same
    object, so a number cannot differ between them.

        fields    the findings as numbers and plain values, units in the names
                  (`v_px_per_s`). What --json prints and what a test should read.
        result    label -> the line the case report prints. Made from the same
                  values as `fields`, formatted for a reader.
        no_power  [(test, why)]: what this clip cannot decide -- never dropped
        needs     what would close the gap, each a named missing quantity
        files     what the stage wrote
        notes     sentences for the report's "What the clip is"
        carry     what the next stage is handed that is not a finding: a track,
                  an AngularScale, a fit. Never serialised.
    """

    def __init__(self, stage, result=None, fields=None, no_power=(), needs=(), files=(), notes=(), carry=None):
        self.stage = stage
        self.result = dict(result or {})
        self.fields = dict(fields or {})
        self.no_power = [tuple(x) for x in no_power]
        self.needs = list(needs)
        self.files = [str(f) for f in files if f]
        self.notes = list(notes)
        self.carry = carry

    def into(self, case, command=None):
        """Record it as a stage of a case."""
        case.add(self.stage, self.result, command=command, no_power=self.no_power, needs=self.needs,
                 fields=self.fields, files=self.files)
        for n in self.notes:
            case.note(n)
        return self

    def envelope(self, command, inputs, clip=None, said=(), exit_code=0, error=None):
        """The stage's own command's --json: the fields are the results. `said` is what
        the command printed for a person, kept beside them as lines."""
        results = dict(self.fields)
        if said:
            results["said"] = list(said)
        return envelope(command, inputs, clip, self.files, results, self.no_power, self.needs, self.notes,
                        exit_code, error)


class Case:
    """One clip's results, accumulated stage by stage."""

    def __init__(self, tag, video, clip=None, record=None):
        self.tag = tag
        self.video = str(video)
        self.record = record
        self.clip = None if clip is None else clip_block(clip)
        self.segment = None                  # [first, last] frame of the segment the person chose; the clip may be fewer of them
        self.measured_by = __version__       # the version whose stages found what is in it: kept when the case is written again
        self.computed_on = None              # the graphics card that took part in the measuring (`gpu.computed_on`); None: the CPU alone
        self.stages = {}
        self.commands = []
        self.notes = []
        self.identified_by = None            # set when the marks the track came from were not all a hand's
        # set when the marks are several found objects', made one because someone said so (`MarkSet.joined`): {joins: the
        # marks file's records, seams: where one's marks meet another's, and whether the track followed from them got there}
        self.made_one = None
        self.figures = []                    # the summary's two pictures, beside the report
        self.started = datetime.now(timezone.utc).isoformat(timespec="seconds")

    @classmethod
    def load(cls, path):
        """A case read back from the `_case.json` that `write` left, as it was: its stages (results, fields,
        what had no power, what is needed, files), notes, commands and who decided which thing is the
        object. So a case can be amended -- a track sheet looked at afterwards (`stages.confirm_sheet`) --
        and its report written again without measuring anything."""
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        case = cls(d["tag"], d["video"], record=d.get("record"))
        case.clip, case.segment = d.get("clip"), d.get("segment")
        case.measured_by = d.get("measured_by") or d.get("mcdonald")      # a case from before it was kept: the version that wrote it
        case.computed_on = d.get("computed_on")
        case.stages = {n: dict(result=st.get("result") or {}, no_power=[tuple(x) for x in st.get("no_power") or []],
                               needs=list(st.get("needs") or []), fields=dict(st.get("fields") or {}),
                               files=list(st.get("files") or []))
                       for n, st in d.get("stages", {}).items()}
        from .stages import SHEET_PROVISIONAL, SHEET_PROVISIONAL_BEFORE      # the note in the words of before 2026-11-07, read as now
        case.commands = list(d.get("commands") or [])
        case.notes = [SHEET_PROVISIONAL if n == SHEET_PROVISIONAL_BEFORE else n for n in d.get("notes") or []]
        case.identified_by = d.get("identified_by")
        case.made_one = d.get("made_one")
        case.figures = list(d.get("figures") or [])
        if case.identified_by:                          # JSON keeps a dict's keys as strings; the frames are numbers
            case.identified_by["not_by_hand"] = {int(n): h for n, h in case.identified_by.get("not_by_hand", {}).items()}
        case.started = d.get("started", case.started)
        return case

    def add(self, stage, result=None, command=None, no_power=None, needs=None, fields=None, files=None):
        """Record one stage. no_power is a list of (test, why) this clip
        cannot decide; needs is what would close the gap. `result` is what the
        report prints, `fields` the same findings as numbers (see Found)."""
        self.stages[stage] = dict(result=result or {}, no_power=list(no_power or []),
                                  needs=list(needs or []), fields=dict(fields or {}),
                                  files=list(files or []))
        if command:
            self.commands.append(command)
        return self

    def note(self, text):
        self.notes.append(text)
        return self

    def identified(self, not_by_hand, n_marks):
        """Record that which thing is the object was not (only) a person's judgment.
        `not_by_hand` is {frame: MarkSet.how}. The package's founding claim is that no
        detector can say which thing is the object and a person looking can; a report built
        on marks an agent placed, or marks snapped to the detector, says so on its face,
        above the bottom line, because every number below it inherits that judgment."""
        if not_by_hand:
            self.identified_by = dict(marks=n_marks, not_by_hand={int(n): h for n, h in not_by_hand.items()})
        return self

    def _identified(self):
        d = self.identified_by
        if not d:
            return []
        hows = d["not_by_hand"]
        agents = [n for n, h in hows.items() if h.startswith("agent:")]
        proposed = [n for n, h in hows.items() if h.startswith("proposed")]
        typed = [n for n, h in hows.items() if h.startswith("typed:")]
        who = ("an agent, not by a person looking at the frames" if len(agents) == len(hows) else
               "a person, who typed the positions as numbers read off a picture rather than placing them by hand on "
               "the frames" if len(typed) == len(hows) else
               "the detector's proposal, which a person looking at its strip accepted: the suggestion and the positions "
               "are the detector's, the yes was theirs" if len(proposed) == len(hows) else
               "the detector (snapped marks), not by a hand" if not agents and not proposed else
               "an agent or the detector, not by a hand")
        reasons = sorted({h for h in hows.values() if h.startswith("agent:")})
        L = [f"> **Which spot is the object was decided by {who}.** The track was linked from {d['marks']} "
             f"mark{'s' if d['marks'] != 1 else ''}, of which {len(hows)} {'were' if len(hows) != 1 else 'was'} not placed by hand. "
             "Every object measurement below inherits that identification, and no test here checks it: "
             "look at the track strip and the contact strip before quoting any of them."
             + (" The agent's reason: " + "; ".join(f"“{r[len('agent:'):].strip()}”" for r in reasons) + "." if reasons else "")]
        return L + [""]

    def _marks_detail(self):
        """The frame-by-frame record of the marks that were not a hand's: kept, but folded, near the end.
        `<details>` folds it on a page that knows it (GitHub; the window's report page)."""
        d = self.identified_by
        if not d:
            return []
        hows = d["not_by_hand"]
        return ["## Where the marks came from", "",
                f"<details><summary>Frame by frame: {len(hows)} mark{'s' if len(hows) != 1 else ''} not placed by hand</summary>",
                ""] + self._identified() + [f"- frame {n}: {h}" for n, h in sorted(hows.items())] + ["", "</details>", ""]

    # ---- the summary: the Technical Note's variables ----------------------------------
    def summary(self):
        """The variables of the velocity equation (JAIS Technical Note, Eqs. 1-6), most often known first:
        [(name, symbol, value or None, how)]. v_px from the track; FOV, k and omega from a graticule or an
        assumed field of view; p, the image extent; then what a source has to give (R, theta or Rdot, v_own)
        and what follows from them. A value of None is not available from this clip, and `how` says what
        would give it."""
        st = lambda name: self.stages.get(name, {}).get("fields") or {}
        kf, sf, tf = st("kinematics"), st("scale"), st("track")
        c = self.clip or {}
        fps = kf.get("fps") or c.get("fps")
        W = c.get("width")
        v = kf.get("v_px_per_s")
        k = sf.get("k_px_per_rad")
        om = kf.get("omega_rad_per_s")
        R, th, rdot = kf.get("range_m"), kf.get("theta_deg"), kf.get("range_rate_m_per_s")
        par = kf.get("parallax") or {}
        v_own = par.get("v_own")
        res = kf.get("resolution") or {}
        fit = kf.get("fit") or {}
        def needs(**have):
            gone = [n for n, v in have.items() if v is None]
            return "needs " + (", ".join(gone[:-1]) + " and " + gone[-1] if len(gone) > 1 else gone[0]) if gone else ""
        rows = []
        band = kf.get("band") or {}
        if v is not None and fps:
            how = f"fitted to {fit.get('n', '?')} points of the track against wall-clock time"
            if band and not band["constant"]:
                how += (f"; the speed band (the track's own covariance, section 32) says the speed ran from {band['v_min'][1]:.0f} "
                        f"to {band['v_max'][1]:.0f} px/s along the track: {path_said(band)}"
                        + ("" if kf.get("uniform", True) else ": **the motion is not uniform, so this line's rate is neither, and not a rate it held**"))
            elif band:
                how += (f"; constant within its band, ±{band['band_err_px_per_s']:.0f} px/s (the track's own covariance, section 32)"
                        + (f": {bound_said(band['change_bound'])}" if band.get("change_bound") else ""))
            if band.get("backtest"):
                how += f"; held to its own track, the band is {backtest_short(band['backtest'])}"
            elif not kf.get("uniform", True):
                how += "; **the motion is not uniform, so this does not describe it**"
            value = f"{v / fps:.1f} px/frame ({v:.0f} px/s)"
            if band and (kf.get("uniform", True) or band["constant"]):
                value = f"{v / fps:.1f} px/frame ({pm(v, band['v_mean_err_px_per_s'])} px/s)"
            rows.append(("pixel velocity", "v_px", value, how))
        elif self.stopped_in() and "kinematics" not in self.stages and tf:
            rows.append(("pixel velocity", "v_px", None, f"not measured: the measuring was stopped {self.stopped_in()}. "
                                                         "Measure again to get it"))
        else:
            rows.append(("pixel velocity", "v_px", None, "needs a track of the object"))
        lf = st("layers")
        names, per = lf.get("names") or {}, lf.get("px_per_s") or {}
        for part in ("striated", "isotropic"):             # against each layer of the background (the layers check)
            got = per.get(part) if lf.get("tracked") else None
            label = names.get(part, part)
            rows.append((f"pixel velocity against the {part} background" + (f" ({label})" if label != part else ""), f"v_px,{part}",
                         None if not got or not fps else f"{got['median'] / fps:.1f} px/frame ({got['median']:.0f} px/s)",
                         "median of one-second fits against that layer" if got else
                         ("the layers check was not run (Measure → Slow checks)" if "layers" not in self.stages else
                          f"no {part} background measured along the track")))
        # on a stretched picture (section 40) the field is given both ways, k up the picture and across, the stretch itself
        # with where it was read, and the extent in square pixels, between p / a and p; on square pixels nothing here changes
        fov, fov_v, a = sf.get("fov_deg"), sf.get("fov_v_deg"), sf.get("pixel_aspect") or 1.0
        deg = lambda f: f"{f:.1f}°" if f >= 1 else f"{f:.2g}°"
        rows.append(("horizontal field of view", "FOV", None if fov is None else deg(fov) + (f" by {deg(fov_v)} up" if fov_v else ""),
                     sf.get("fov_from") or "not in the video: needs a graticule reading or a sourced field of view"))
        rows.append(("angular scale", "k", None if k is None else f"{k:.0f} px/rad ({k * math.pi / 180:.1f} px/deg"
                     + (f" up the picture, {sf['k_x_px_per_rad'] * math.pi / 180:.1f} across" if sf.get("k_x_px_per_rad") else "") + ")",
                     sf.get("k_from") or "needs a graticule, a reference object of known size, or a field of view"))
        if a != 1.0:
            rows.append(("pixel aspect", "a", f"{a:.4g} wide to tall",
                         f"{sf.get('pixel_aspect_from') or 'given'}: the picture's pixels are drawn {a:.4g} times wider than tall, so k is "
                         "read up the picture and the rate is turned into square pixels along the track before it becomes an angle"))
        if sf.get("lens"):
            rows.append(("the lens's radial term", "k1", f"{sf['lens']['k1']:g}",
                         f"given: x_d = x_u (1 + k1 r²), r in units of the focal length ({sf['lens']['f_px']:.0f} px/rad at the axis)"))
            if sf["lens"].get("k2"):
                rows.append(("the lens's second radial term", "k2", f"{sf['lens']['k2']:g}", "given: x_d = x_u (1 + k1 r² + k2 r⁴)"))
        rows.append(("angular rate", "ω = v_px f / k", None if om is None else _omega_row(om),
                     self.omega_said() or (("from v_px, f and k" if a == 1.0 else
                      f"from v_px in square pixels along the track ({kf.get('v_square_px_per_s') or 0:.0f} px/s), f and k") if om is not None
                     else "needs k")))
        bs = self.blocks_speeds()                       # the turn against the background, from the blocks (E26; method 146)
        if bs:
            rows.append(("angular rate against the background", "ω_bg",          # two figures at least: PR088's 0.0115 rad/s
                         _omega_row(bs["omega"]),
                         "from the rate against whole blocks of frames and k; it passed its own check (method 146), so the "
                         "speeds below are built on it, not on ω"))
        p, p_how = self.extent()
        rows.append(("image extent", "p", None if p is None else f"{p:.0f} px" + (f" ({p / a:.0f}–{p:.0f} square px)" if a != 1.0 else ""),
                     f"{p_how}: {SPOT_NOT_MEASURED}" if p_how == SPOT_DEFAULT else p_how))
        R_ratio, R_by, _ = self.ranged() if R is None else (None, None, False)
        R_max = None if R is not None or R_ratio is not None else kf.get("range_max_m")    # a limit, where nothing gives a value
        rows.append(("range", "R", f"{R:,.0f} m" if R is not None else f"{R_ratio:,.0f} m" if R_ratio is not None else
                     f"at most {R_max:,.0f} m" if R_max else None,
                     "given" if R is not None else R_by if R_ratio is not None else "given: the farthest it can be" if R_max else
                     "needs a sourced range"))
        th_tau = aspect_from_tau(self.omega_last(), self.tau()["tau_s"]) if th is None and self.omega_last() is not None and self.tau() else None
        b, om = self.depth_rate_max(), kf.get("omega_rad_per_s")
        th_low = math.degrees(math.atan(om / b)) if th is None and th_tau is None and b and om is not None else None
        rows.append(("aspect angle / range rate", "θ, Ṙ",
                     (f"θ = {th_tau:.0f}°" if th_tau is not None else f"θ ≥ {th_low:.0f}°" if th_low is not None else None) if th is None else
                     f"θ = {th:.0f}°" + (f" (Ṙ = {rdot:g} m/s)" if rdot is not None else ""),
                     ("given" if rdot is None else "from Ṙ, ω and R") if th is not None else
                     "from τ (its size along the track) and ω at its last frame: tan θ = ω τ, no range" if th_tau is not None else
                     f"no closing seen: |Ṙ / R| under {pct(b)} a second (its speed along the track held), so tan θ > ω / that "
                     "-- if it flew straight at a steady speed, which its track fits" if th_low is not None else
                     "needs a range history, a sourced angle, or τ from a size that grows"))
        v_cam, v_by = self.camera_speed()            # the aircraft's speed given, or 0 for a still camera (section 131)
        rows.append(("platform velocity", "v_own", None if v_cam is None else f"{v_cam:.0f} m/s", v_by or "needs the aircraft's speed"))
        lb, bar = kf.get("lower_bound_m_per_s"), kf.get("scale_bar_m_per_s")
        top = kf.get("upper_bound_m_per_s") if R_max else None
        if bs:                                           # the blocks' turn in place of the picture's (E26)
            lb, top = bs["least"], bs["top"] if R_max else None
        if lb is not None and bs:
            rows.append(("transverse relative speed", "ω_bg R", f"{lb:.0f} m/s",
                         "from ω_bg and R: the least the speed against the background can be, give or take the errors in R and "
                         "k; a rate from whole blocks of frames, not yet held against aircraft of known speed"))
        elif lb is not None:
            rows.append(("transverse relative speed", "ωR = |v_obj − v_own| sin θ", f"{lb:.0f} m/s",
                         "from ω and R: the least the speed can be, give or take the errors in R and k (on aircraft of "
                         "known speed, within 20 % nine times in ten). " + ISOTROPIC))
        elif top is not None:
            fast = bs["fast"] if bs else kf.get("upper_bound_fastest_m_per_s")
            rows.append(("transverse relative speed", "ω_bg R" if bs else "ωR",
                         f"at most {_two(top):,g} m/s" + (f" ({_two(fast):,g} at its fastest)" if fast else ""),
                         ("from ω_bg and the farthest range given: the rate against the background, read from whole blocks of "
                          "frames, " if bs else
                          "from ω and the farthest range given: the picture's rate, against the line of sight as the camera held "
                          "it, ") + (("its median second (in its fastest second, " if bs else
                                      "its speed along its path on average, the distance it travelled over the time (at its fastest, ")
                                     + f"{_two(fast):,g} m/s); " if fast else "") +
                         "less if the object is nearer. Its motion toward or away from the camera is not measured"))
        elif bar is not None and kf.get("range_ratio"):
            rows.append(("transverse relative speed", "|v_obj − v_own| sin θ", f"{bar:.0f} m/s",
                         f"from the reference object at R_obj/R_ref = {kf['range_ratio']:g} (given): k cancels"))
        elif bar is not None:
            rows.append(("transverse relative speed", "|v_obj − v_own| sin θ", f"{bar:.0f} m/s × R_obj/R_ref",
                         "from the reference object: k cancels, the range ratio remains; no more than this where R_obj ≤ R_ref"))
        else:
            rows.append(("transverse relative speed", "ωR = |v_obj − v_own| sin θ", None, needs(k=k, R=R)))
        S = p * R / k if (p and R and k and p_how != SPOT_DEFAULT) else None
        ref = sf.get("reference") or {}
        if S is None and p and kf.get("range_ratio") and ref.get("px") and ref.get("length_m"):
            # beside a thing of known length at a known ratio of its distance, k cancels: S = p (R_obj / R_ref) L / l
            S = p * kf["range_ratio"] * ref["length_m"] / ref["px"]
            rows.append(("object size", "S = p (R_obj/R_ref) L / l", f"{S:.1f} m",
                         f"from p and the reference of known length ({ref['length_m']:g} m over {ref['px']:g} px) at the range ratio "
                         f"given ({kf['range_ratio']:g}): k cancels"))
        elif S is None and p and k and R_max and p_how not in SPOTS:
            rows.append(("object size", "S = pR/k", f"at most {_two(p * R_max / k):,g} m", "from p, k and the farthest range given"))
        elif S is None and p and k and R_max:
            rows.append(("object size", "S = pR/k", None, "needs its width in pixels: a limit is not built on the spot size the track "
                                                          "was followed at"))
        elif S is None and p and R and k and p_how == SPOT_DEFAULT:
            rows.append(("object size", "S = pR/k", None, f"needs its size in the picture: {SPOT_DEFAULT} is {SPOT_NOT_MEASURED}"))
        else:
            rows.append(("object size", "S = pR/k", None if S is None else f"{S:.1f} m", "from p, R and k" if S else needs(p=p, R=R, k=k)))
        rel = kf.get("relative_speed_m_per_s") if th is not None else None
        rows.append(("relative speed", "|v_obj − v_own|", None if rel is None else f"{rel:.0f} m/s", 
                     "from ω, R and θ" if rel is not None else needs(k=k, R=R, **{"θ (or Ṙ)": th})))
        rows.append(("object velocity", "v_obj", None, "needs the relative speed, its direction, and v_own as a vector"))
        # what survives the missing variables (section 33): facts of the track that need none of the four
        tn, pj, sm = kf.get("turn"), kf.get("projective"), kf.get("smear")
        el = tn.get("ellipse") if tn and tn.get("how") == "ellipse" else None
        if el:                                       # a loop, read whole (section 33, M4): the radius is the turn's own
            rows.append(("turn radius in body widths", "r_turn / D", pm(tn["r_turn_over_D"], el["r_turn_over_D_err"]),
                         f"a loop through {el['arc_deg']:,.0f}°, read as the ellipse a circle draws at any tilt ({el['major_px']:.0f} by "
                         f"{el['minor_px']:.0f} px, its plane {el['tilt_deg']:.0f}° from facing the camera, round at "
                         f"{el['omega_rad_per_s']:.2f} rad/s): {el['speed_widths_per_s']:.1f} body widths a second, "
                         f"{el['accel_widths_per_s2']:.1f} a second² toward its centre, from its width ({tn['width_px']:.1f} px); no range, "
                         "field of view, platform speed or foreshortening needed; a turn, or the camera's own motion"))
        elif tn:
            rows.append(("turn radius in body widths", "r_turn / D",
                         f"about {tn['r_turn_over_D']:,.0f}" if tn["bent"] else f"at least {tn['r_turn_over_D_low']:,.0f} (95 %)"
                         if tn["r_turn_over_D_low"] is not None else "no bend at all",
                         ("a turn" if tn["turned"] else ("a hair off straight: the camera's as easily as the object's" if tn.get("lens")
                                                         else "a hair off straight: the camera's or the lens's as easily as the object's")
                          if tn["bent"] else "did not turn") + f"; from the track's bend ({tn['sagitta_px']:.1f} ± {tn['sagitta_err_px']:.1f} px "
                         f"over {tn['length_px']:.0f}) and its width ({tn['width_px']:.1f} px); no range, field of view or platform speed needed"
                         + ("; the picture's radius: with the turn's plane at random to the line of sight its own is "
                            f"{TILT_OWN[0]:g} to {TILT_OWN[1]:g} times it nine times in ten" if tn["bent"] else
                            f"; a turn whose plane holds the line of sight looks straight ({TILT_STRAIGHTER[0][0]} times tighter for "
                            f"{100 * TILT_STRAIGHTER[0][1]:.0f} % of the ways its plane can lie)")
                         + (swings_said(tn["swings"]) if tn.get("swings") else "")))
        elif kf.get("fit") and not (kf.get("fit") or {}).get("held"):
            rows.append(("turn radius in body widths", "r_turn / D", None, "needs the object's width"))
        if pj:
            if pj["closing"] is not None and pj.get("fits") is False:
                rows.append(("constant velocity, as a pinhole draws it", "1/(t_z − t)", f"describes its trend to {trend_px(pj)} px",
                             f"{'constant velocity' if pj['closing'] else 'constant image speed'} follows the track's trend as a free "
                             f"quadratic does ({pj['rms_quad']:.1f} px rms), but misses it by {pj['misfit']:.0f} times its own jitter "
                             f"({pj['jitter_px']:.2f} px): not a straight line at a steady speed to the jitter -- the camera's motion or "
                             f"the object's own is in it, so no time to the camera's plane; straight to {pj['straight_rms']:.1f} px"
                             + (f"; {depth_said(pj['depth'], trend=True)}" if pj.get("depth") else
                                f"; {pj['depth_none']}" if pj.get("depth_none") else "") + lens_could(pj)))
            elif pj["closing"] is True:
                rows.append(("constant velocity, as a pinhole draws it", "1/(t_z − t)",
                             f"passes: {'closing' if pj['T'] > 0 else 'receding'}, T = {abs(pj['T']):.2f} s"
                             + (f", θ = {pj['psi_deg']:.0f}°" if pj.get("psi_deg") is not None else ""),
                             f"the speed is about R / {abs(pj['T']):.2f} s at the {'last' if pj['T'] > 0 else 'first'} frame, for a range R there; "
                             f"straight to {pj['straight_rms']:.1f} px, {pj['rms']:.1f} px rms against a free quadratic's {pj['rms_quad']:.1f}"
                             + held_to(pj)
                             + (f"; but its picture also grew {self.template()['hi'] / self.template()['lo']:.1f} times, and a zoom, "
                                "not measured here, draws the same path" if (self.template() or {}).get("verdict") in
                                ("not measured", "partly") else "")))
            elif pj["closing"] is False:
                dep = pj.get("depth")
                rows.append(("constant velocity, as a pinhole draws it", "1/(t_z − t)", "passes, no closing seen"
                             + (f": depth changing under {pct(dep['rate_max_per_s'])} a second" if dep else ""),
                             f"straight to {pj['straight_rms']:.1f} px at constant image speed ({pj['rms_const']:.1f} px rms"
                             + held_to(pj) + "): " + (depth_said(dep) if dep else pj.get("depth_none") or "nothing of the range's change")))
            else:
                rows.append(("constant velocity, as a pinhole draws it", "1/(t_z − t)", "fails",
                             f"straight to {pj['straight_rms']:.1f} px; neither constant velocity ({pj['rms']:.1f} px rms) nor constant image "
                             f"speed ({pj['rms_const']:.1f}) describes it as a free quadratic does ({pj['rms_quad']:.1f})" + lens_could(pj)))
            if pj.get("lens"):
                rows[-1] = rows[-1][:3] + (rows[-1][3] + lens_said(pj["lens"]),)
        if sm is not None:
            rows.append(("smear", "Π_s", f"{sm:.2f} widths a frame", "the displacement in one frame over the object's width: above 1 it streaks "
                                                                     "within a frame; above 2 an interlaced source's fields separate"))
        rows += self._envelope_rows()
        ta, tr = self.tau(), self.tau_reading()
        if ta:
            rows.append(("time to contact", "τ = R / |Ṙ|", f"{pm(abs(ta['tau_s']), ta.get('tau_err_s'))} s, " + ("closing" if ta["tau_s"] > 0 else "receding"),
                         tau_source(ta)
                         + ("" if self.omega_last() is None else
                            f"; with ω at the last frame, tan θ = ω τ: θ = {aspect_from_tau(self.omega_last(), ta['tau_s']):.0f}°")))
        elif tr:
            lc = tr.get("light") or {}
            rows.append(("time to contact", "τ = R / |Ṙ|", None, (tr.get("why") or "not measured")
                         + (f"; its brightness would give τ = {pm(lc['tau'], lc['tau_err'])} s at the track's middle if the change were "
                            "its range's alone (a steady source; the picture's gamma makes that long by up to 2.2)" if lc.get("tau") else "")))
        ff = st("flicker")
        beats = own_beats(ff)
        beat = next(iter(beats.values()), None)
        if len(beats) > 1:                                 # a group: each member's own beat, out of step with the others
            hz = sorted(b["hz"] for b in beats.values())
            measured = max(len(ff.get("beat") or {}), len(beats))
            rows.append(("brightness beat", "f_b", f"{len(beats)}{'' if measured == len(beats) else f' of {measured}'} members: "
                                                   f"{hz[0]:.1f}–{hz[-1]:.1f} Hz",
                         "each member's own, out of step with the others: a rhythm of the video would beat them as one. "
                         "A wingbeat, a tumbling body and a blinking light all beat"))
        elif beat:
            rows.append(("brightness beat", "f_b", f"{beat['hz']:.1f} Hz" + (f" (and {beat['double_hz']:.1f} Hz, {_double_said(beat['hz'], beat['double_hz'])})" if beat.get("double_hz") else ""),
                         f"the object's own, over frames {beat['first']}–{beat['last']}: clear of the codec's rhythm, not shared by the "
                         "background beside it" + ("" if beat.get("comes_back", True) else
                                                  (f". It beats in {beat['windows_apart']} windows apart of the "
                                                   f"{beat['windows_independent']} its track holds, as often as chance gives, "
                                                   "and the whole track does not beat"
                                                   if (beat.get("windows_apart") or 0) >= 2 and beat.get("windows_independent")
                                                   else ". One stretch only: the whole track does not beat, and no window apart "
                                                        "from it does"))
                         + (f". The whole picture shakes at that rate by {beat['shaken']['px']:.2g} pixels, so the camera may make it"
                            if beat.get("shaken") else "")
                         + ". A wingbeat, a tumbling body and a blinking light all beat"))
        elif ff:
            # a "no beat" says the band it covers: the finding's own clause, or, for a case measured before the finding
            # had one (2026-11-17), the same clause made here from the fields it recorded (`flicker.with_band`)
            from .flicker import with_band
            none = with_band(ff.get("finding"), ff) if ff.get("beats") is False else ff.get("finding")
            rows.append(("brightness beat", "f_b", None, none or next((w for _, w in (self.stages.get("flicker", {}).get("no_power") or [])), "not measured")))
        blinks = ff.get("blink") or {}
        for name, k in blinks.items():                     # a light that flashes in a train, its own (flicker's item 13)
            if not k.get("train") or k.get("shared"):
                continue
            word = {"brightness": "brightness", "white": "hottest pixels" if k.get("black_hot") else "brightest pixels",
                    "red": "reddest pixels"}.get(k.get("best"), "brightness")
            rows.append(("flashing light" + (f" ({name})" if len(blinks) > 1 else ""), "f_light",
                         f"{k['per_minute']:.0f} a minute ({k['hz']:.2f} Hz)",
                         f"a train of {k['flashes']} flashes in its {word}, not shared by the background beside it"
                         + ("; an aircraft's anti-collision light flashes 40–100 a minute" if k.get("rule") == "anti-collision" else
                            "; within the 180 a minute allowed where two anti-collision lights' beams overlap"
                            if k.get("rule") == "overlap" else "")
                         + ("; the beat is the flashes'" if k.get("marked") else "")
                         + ". A glint off something that turns flashes too"))
        return rows

    def extent(self):
        """(p, how): the object's image extent in pixels -- the length given, else its measured width at half its
        peak, else the spot size the track was followed at where the marks or --size set it, else -- in place of the
        tracker's default spot only -- its length at half its peak as the camera stage measured it on every tracked
        frame (the median of `size_trend`'s stretches; since 2026-11-13), else that default -- or (None, what would
        give it). Whether the measured length should also come before a spot the marks set is the maintainer's to
        decide (IDEAS.md N5): it would move hand-marked reports' sizes. A spot the marks or --size set is what someone said the object is, and is read as before. One
        nothing set (a track file, no marks and no --size: the track stage's `object_size_from` "default") is the
        tracker's default (`SPOT_DEFAULT`), no measurement, and nothing turns it into metres, a kind of object or a
        distance (`SPOT_NOT_MEASURED`; IDEAS.md N5: an A320 at 8.0 km was "about 98 m across, larger than a fighter
        jet"). Cases made before 2026-11-13 do not say where their spot came from, and are read as before. On the Galileo Project's aircraft of known size the
        length read 1.29 times the larger of their span and length across the line of sight (0.94-1.67, 10-90 %), the
        spot 2.80 times (method section 53)."""
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        tf = self.stages.get("track", {}).get("fields") or {}
        cf = self.stages.get("camera", {}).get("fields") or {}
        res = kf.get("resolution") or {}
        if kf.get("size_px"):
            return kf["size_px"], "given"
        if res.get("object_fwhm_px"):
            return res["object_fwhm_px"], "measured: the object's width at half its peak"
        default = tf.get("object_size_from") == "default"
        tc = cf.get("template")                              # a box followed by its own picture (method section 120)
        if tc and tf.get("object_size_from") != "given":
            return template_extent(tc)
        if tf.get("object_size_px") and not default:          # a spot the marks or --size set: read first, as before
            return tf["object_size_px"], SPOT_SIZE
        lengths = (cf.get("size_trend") or {}).get("stretches_px")
        if lengths and default:                               # only in place of the tracker's default (IDEAS.md N5)
            return float(statistics.median(lengths)), LENGTH_SIZE
        if tf.get("object_size_px"):
            return tf["object_size_px"], SPOT_DEFAULT if default else SPOT_SIZE
        return None, "needs a track, or the object's length given"

    def body_lengths(self):
        """The speed in body lengths a second against the class table (`envelopes.body_lengths`, method section 61): the
        kinematics stage's reading where a length was given; else, where the camera stage measured the object's length in
        place of the tracker's default spot (`extent`'s LENGTH_SIZE), the same reading from that length, made here because
        that stage runs after kinematics. None in a case from before the reading."""
        from . import envelopes
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        b = kf.get("body_lengths")
        if not b or b.get("size_px"):
            return b
        p, how = self.extent()
        if p and how == LENGTH_SIZE and kf.get("v_px_per_s") is not None:
            return envelopes.body_lengths(kf["v_px_per_s"], p, how, None, b.get("platform"))
        return b

    def _envelope_rows(self):
        """The summary's rows for the two readings against the class table (method section 61): the speed in body lengths
        as a lower bound, and the turn as a load-factor curve. Each row carries its own NO POWER, with why."""
        from . import envelopes
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        rows = []
        if kf.get("body_lengths") is not None:
            rows.append(("speed in body lengths", "v / L") + envelopes.lengths_said(self.body_lengths()))
        if kf.get("load_curve") is not None:
            lc = kf["load_curve"]
            if (not lc.get("power") and (lc.get("platform") or {}).get("moving") and not (lc.get("platform") or {}).get("given")
                    and self.nothing_behind()):
                # the hand-held guard (AM4): not "the camera moved", which the checklist then could not say; the same NO POWER
                lc = dict(lc, why="its motion in the picture is the camera's and the object's together, and a camera's own turn "
                                  "bends the track as the object's does")
            rows.append(("turn as a load factor", "n = √(1 + (ΩV/g)²)") + envelopes.load_said(lc))
        return rows

    # what the first line and the bottom line say of a rate read over a picture that held still on screen. The first line
    # says what was found, not why (IDEAS GL9; method section 129; since 0.6.0, with open question C2): a picture that
    # held still, a camera following the object over an empty sky and a background crossing faster than either search
    # can follow (PR051's 4X hold: over 200 pixels a picture on its data bar) all give no motion; the bottom line names
    # the three. Until 0.6.0: "The picture behind it held still on screen, so its motion against the background is not
    # measured."
    AS_HELD = "in the picture, as the camera held it"
    HELD_STILL_SAID = "No motion of the background behind it was found, so its motion against the background is not measured."

    def behind_held_still(self):
        """Whether the picture behind the object held still on screen while it was measured: the layers step's own
        no-power ("the scene is held still on screen even over 30 frames in 77% of pairs: a background rate there is
        an upper limit, not a measurement"). A camera following the object over a sky with nothing to read, and a
        camera held still over a slow scene, both look so, and the step cannot tell them apart (a pattern on the
        sensor can hold a match at zero). The object's rate against the background is then not measured, whatever
        number the step read of it: what the track gives is its motion in the picture, as the camera held it. Clip W
        (2026-11-01): the phone followed the object, which moved 98 px/s against the clouds while the track read 6
        px/s, and the first line said "the object moved about 0° a second in the image".

        Also true where the step's blocks of frames read the background moving under a pattern fixed on the sensor
        (`moved_under`, 2026-11-13): the rate against the background is not measured there either, and only the words
        differ -- the picture did not hold still."""
        from .layers import UNDER_WORDS
        return any("held still on screen" in str(why) or UNDER_WORDS in str(why)
                   for _, why in (self.stages.get("layers") or {}).get("no_power") or [])

    def moved_under(self):
        """Where the layers step found no motion pair by pair and its blocks of frames read the background moving under a
        pattern fixed on the sensor (`layers.scene_state`: "under"), that reading with the background's speed in pixels
        a second (`px_per_s`), the share of the frame pairs it stands for (`still_again_share`) and the blocks read;
        else None. "Held still on screen" is then not what the pixels show (IDEAS.md GL4): on PR41 the step held 96 % of
        its pairs at no motion while 13 of 13 blocks read the sea crossing the picture at 25-31 pixels a frame. Read from
        the step's fields, so a case file written before this, with the old no-power beside a block reading, says it too."""
        from .layers import scene_state
        st = scene_state((self.stages.get("layers") or {}).get("fields"), (self.clip or {}).get("fps"))
        return st if st and st["state"] == "under" and st.get("px_per_s") else None

    def consumer(self):
        """Whether the clip is a phone's or a consumer camera's (IDEAS AM4, AM5; method section 106): the container says a
        phone made it (an iPhone's maker or model tag, or a timed-metadata track: `phone.is_phones`, and the ingest step
        then keeps a phone row); or nothing is drawn on its frames (the symbology step's "no overlay": under
        `symbology.OVERLAY_MIN` of the picture stays drawn across the clip, where a military sensor's burned-in display
        holds a few percent) and its file was written by a phone or consumer software (the ingest's history,
        `phone.history`'s `consumer`: a camera's tags, Apple's Core Media, an editing app's blank credits list). The
        second half is asked because "no overlay" alone is found on some PURSUE videos (a middle window of 301 frames
        drew nothing on 15 or more of the 144), all of them written by DVIDS' transcoder. Every PURSUE reference case
        reads its display's pointer by chroma or by hue. A case file from before has no history, and is read as not.

        Since 2026-11-22 (the amateur handoff's decision 10; method section 119) a display takes such a file out of the
        population only where it holds across the clip (`symbology.display_holds`: something stays drawn across it, or a
        pointer passed its test on a phone's video). Clip D's symbology step "solved" a pointer by color on 59 of its
        175 frames, colored things of a daytime scene, and the clip was kept out: no guard, no copy line, and the
        thermal set still weighed it."""
        ing = (self.stages.get("ingest") or {}).get("fields") or {}
        if ing.get("phone"):
            return True
        from .symbology import display_holds
        sy = (self.stages.get("symbology") or {}).get("fields") or {}
        return bool(sy) and not display_holds(sy) and bool((ing.get("history") or {}).get("consumer"))

    def copy_said(self):
        """The report's one line near its top for a phone's or a consumer camera's clip (`consumer`) with no camera record
        (IDEAS AM7, method section 107): that the file is a copy, which kind of program wrote it, that its time is the
        copy's, and the one request that would change the most -- the original from the phone's photo library. From the
        ingest step's history (`phone.history`), set only for such a clip; None for every other case, and for a case
        file from before."""
        ing = (self.stages.get("ingest") or {}).get("fields") or {}
        phone = ing.get("phone") or {}
        if phone.get("found") or not self.consumer():
            return None
        return (phone.get("history") or ing.get("history") or {}).get("line")

    # ---- a person's word that the camera stood still (`--still-camera`; D1, method section 131) ----------------------
    def still_camera(self):
        """What came of a person's word that the camera stood still and did not turn: the kinematics stage's `still_camera`
        (`stages.platform_of` with their word: given, moving, why; where the layers step read the background moving across
        the picture, contradicts and saw). None where it was not given: every such case reads as it did."""
        return ((self.stages.get("kinematics") or {}).get("fields") or {}).get("still_camera")

    def still_holds(self):
        """A still camera given, and nothing the pixels show against it: the camera's own speed is then 0 (`camera_speed`),
        the hand-held guard is lifted (`nothing_behind`: a tripod, not a hand), and the readings against the class table
        take it (`envelopes`)."""
        st = self.still_camera()
        return bool(st and not st.get("contradicts"))

    def camera_speed(self):
        """The camera's own speed v_own, m/s, and how it is known: the aircraft's speed given (`--own-ship`, the parallax
        ladder's), or 0 where a person said the camera stood still and the pixels do not disagree (`still_holds`). (None,
        None) where neither is given."""
        v = (((self.stages.get("kinematics") or {}).get("fields") or {}).get("parallax") or {}).get("v_own")
        if v is not None:
            return v, CAMERA_SPEED_BY
        return (0.0, STILL_SPEED_BY) if self.still_holds() else (None, None)

    def still_said(self):
        """The paragraph's first sentences on a still camera given (sciencespeak): its own speed 0, and the object's motion
        in the picture its own; or, where the layers step read the background moving, the disagreement, said and not
        settled. [] where it was not given."""
        st = self.still_camera()
        if not st:
            return []
        if st.get("contradicts"):
            saw = st.get("saw") or "the pictures show the camera moving"
            return ["It was given that the camera stood still and did not turn.", f"But {saw}.",
                    "Either the camera moved after all, or the background moved on its own, as clouds do in a wind.",
                    "Nothing here tells which, so the report does not take the camera to have stood still."]
        return ["It was given that the camera stood still and did not turn, so its own speed is 0.",
                "The object's motion in the picture is then its own, not the camera's."]

    def still_clause(self):
        """The checklist's camera row's words, added where a still camera was given: the person's word beside what the
        pixels say, and where the two disagree, that they do."""
        st = self.still_camera() or {}
        return "; it was given that it stood still" + (", which this disagrees with" if st.get("contradicts") else "")

    def nothing_behind(self):
        """The hand-held guard (IDEAS AM4, method section 106): a phone's or a consumer camera's clip (`consumer`) whose
        background the layers step measured no motion of, to set the object's against -- the picture held still on
        screen, nothing in it to follow, or the blocks of frames read it moving for part of the track only. The object's
        motion in the picture is then the hand's (or the car's, the tripod's) and the object's together, and nothing in
        the case separates them: the turn, the pigeon, the change of velocity and the ways of moving read the camera's
        shake as the object's flight (clip C, one of seven phone clips sent to the maintainer: "a pigeon turning at
        twice the pull of gravity turns on about 33 of its widths", while the layers step had no power). Where the
        blocks read the background moving across most of the track (`moved_under`'s `most`), the camera's motion is
        read, and the case is as before. False where the layers step did not run, or measured the object against the
        background."""
        if "layers" not in self.stages or not self.consumer():
            return False
        if self.still_holds():                        # a person said it stood still: a tripod, not a hand (section 131)
            return False
        if self.rate()[1] == "against the background":
            return False
        under = self.moved_under()
        return not (under and under["most"])

    def against_stars(self):
        """Where `run`'s stars stage judged the object against the stars (the amateur handoff's decision 7; method
        section 118): (verdict, the object's dict, the stage's fields) for MOVES, HOLDS STILL or CANNOT TELL; None where
        the stage did not run (every case before it, and any whose background gave a rate or whose picture is not a
        night's), had no power (too few stars: clip A and clip C), or found no object. A case file from before has no
        such stage, and reads as it did."""
        sf = (self.stages.get("stars") or {}).get("fields") or {}
        o, v = sf.get("object"), sf.get("verdict")
        if not o or v not in ("MOVES", "HOLDS STILL", "CANNOT TELL") or o.get("rate_px_s") is None:
            return None
        return v, o, sf

    def stars_row(self):
        """(answer, words) for the checklist's "Does the object move against the background?" where the stars judged
        it (`against_stars`), else None: Yes where it moves against them, No where it holds still with them, Can't tell
        with the part of the test that failed."""
        got = self.against_stars()
        if not got:
            return None
        from .stars import _n
        v, o, sf = got
        r, n = _n(o["rate_px_s"]), o.get("controls") or 0
        fast = int(round((o.get("share_as_fast") or 0) * n))
        deg = ((sf.get("plate") or {}).get("object") or {}).get("rate_deg_s", o.get("rate_deg_s"))
        on_sky = f" ({_n(deg)} degrees a second on the sky)" if deg is not None else ""
        if v == "MOVES":
            return YES, (f"about {r} pixels a second against the stars{on_sky}, faster than "
                         + (f"all {n} stars" if not fast else f"all but {fast} of the {n} stars") + " measured over the same frames")
        if v == "HOLDS STILL":
            return NO, (f"it holds still with the stars, to within {_n(max(o.get('wander_px_s') or 0, o['rate_px_s']))} pixels a "
                        "second, so its motion in the picture was the camera's")
        why = {"few": f"only {n} stars were measured with it, and 19 are needed to say it moves",
               "as fast": f"{fast} of the {n} stars measured over the same frames moved as fast",
               "wander": "the stars themselves wander as much as it moved in the picture"}.get(o.get("reason"),
                                                                                                "its own error is too large to tell")
        return CANT, f"about {r} pixels a second against the stars{on_sky}, but {why}"

    def guard_head(self):
        """The first line's sentence under the hand-held guard: NOTHING_BEHIND_HEAD, or where the stars judged the object
        (`against_stars`), what they said (STARS_HEAD)."""
        got = self.against_stars()
        if not got:
            return NOTHING_BEHIND_HEAD
        from .stars import _n
        return STARS_HEAD[got[0]].format(r=_n(got[1]["rate_px_s"]))

    def guard_short(self, rate):
        """The card's one sentence under the hand-held guard (TU9, with the stars as a step of `run`): the picture's rate
        as the camera's motion and the object's together, or, where the stars judged the object (`against_stars`), what
        they said (STARS_SHORT)."""
        got = self.against_stars()
        if not got:
            return (f"The object moved about {rate:.0f} pixels a second in the picture, the camera's motion and its "
                    "own together.")
        from .stars import _n
        return STARS_SHORT[got[0]].format(r=_n(got[1]["rate_px_s"]))

    def stars_said(self):
        """The bottom line's sentences on the object against the stars, where they judged it (`against_stars`); and,
        where the stars were identified, the picture's scale they give and the object's rate on the sky. [] otherwise."""
        got = self.against_stars()
        if not got:
            return []
        from .stars import _heading_words, _n
        v, o, sf = got
        n = o.get("controls") or 0
        fast = int(round((o.get("share_as_fast") or 0) * n))
        same = f"{'None' if not fast else fast} of the {n} stars measured over the same frames moved as fast."
        moved = (f"Against the stars, which show the camera's own motion, it moves about {_n(o['rate_px_s'])} pixels a "
                 f"second, give or take {_n(o['err_px_s'])}.")
        if v == "MOVES":
            L = [moved, same]
        elif v == "HOLDS STILL":
            L = [f"It holds still with the stars, to within {_n(max(o.get('wander_px_s') or 0, o['rate_px_s']))} pixels a "
                 "second, so its motion in the picture was the camera's."]
        else:
            why = o.get("reason")
            L = [moved, "The stars cannot tell whether that is its own motion: " + (
                same[0].lower() + same[1:] if why == "as fast" else
                f"only {n} stars were measured with it, and 19 are needed to say it moves." if why == "few" else
                "the stars themselves wander as much as it moved in the picture." if why == "wander" else
                "its own error is too large to tell.")]
        p = sf.get("plate") or {}
        if p.get("solved"):
            L.append(f"The stars were identified, which puts the picture's scale at about {_n(p['k_px_per_deg'])} pixels a degree.")
            po = p.get("object") or {}
            if po.get("rate_deg_s") is not None and v != "HOLDS STILL":
                L.append(f"On the sky, it moves about {_n(po['rate_deg_s'])} degrees a second, toward the "
                         f"{_heading_words(po['heading_deg'])}.")
        return L

    def on_the_sky(self):
        """Whether the kinematics stage's angular rate is the object's rate against the stars on the sky (B4 29; method
        section 143; `stages.kinematics(against_stars=)`): `run` asked the stars, the background gave the object no rate,
        and the stars were named, so omega is not v_px over k. False for every case without it, and for one written before."""
        kf = (self.stages.get("kinematics") or {}).get("fields") or {}
        return kf.get("omega_rad_per_s") is not None and str(kf.get("omega_from") or "").startswith(OMEGA_STARS)

    def omega_said(self):
        """The summary's words on where omega came from, where the stars gave it or said it is not read (B4 29); else
        None, and the row says what it said before."""
        kf = (self.stages.get("kinematics") or {}).get("fields") or {}
        how = kf.get("omega_from")
        if not how:
            return None
        e = kf.get("omega_err_rad_per_s")
        return how + (f", ±{_deg(e)} a second" if e and kf.get("omega_rad_per_s") is not None else "")

    def omega_withheld(self):
        """Why the kinematics stage gave the object no angular rate where a scale was known, in its own words
        (`omega_from`): the stars say it holds still with them (B4 29), or a phone's or consumer camera's video set it
        against neither the stars nor the background (`stages.guard_omega`; the maintainer's choice S3, 2026-12-04;
        IDEAS AM33). None where it gave one, or had no k to give one with."""
        kf = (self.stages.get("kinematics") or {}).get("fields") or {}
        k = ((self.stages.get("scale") or {}).get("fields") or {}).get("k_px_per_rad")
        return kf.get("omega_from") if kf.get("omega_rad_per_s") is None and k else None

    def as_held_words(self):
        """" as the camera held it", which a speed from the picture's rate carries; nothing where the rate is the
        object's against the stars (`on_the_sky`)."""
        return "" if self.on_the_sky() else " as the camera held it"

    def not_against_said(self):
        """The first line's sentence or two on why the rate is not one against the background: the picture behind held
        still on screen, or it moved under a pattern fixed on the sensor -- for part of the track where the match between
        frames followed the background in the rest (PR44: a pan of six seconds in a track of fourteen)."""
        under = self.moved_under()
        if not under:
            return self.HELD_STILL_SAID
        v = f"about {under['px_per_s']:.0f} pixels a second"
        ab = self.against_blocks()
        if ab:                                          # the rate against the background, from the blocks (method 129)
            return (f"Against the background, it moved about {ab['median']:.0f} pixels a second. Whole blocks of frames read "
                    f"that background crossing the picture at {v}.")
        return ((f"The background behind it moved across the picture at {v}." if under["most"] else
                 f"The background behind it moved across the picture for at least part of the track, at {v} where it was read.")
                + " A pattern fixed on the camera's sensor hid that motion from the match between frames, so the object's motion "
                "against the background is not measured.")

    def held_still_said(self):
        """The bottom line's sentences on it, after a rate read over a picture that held still -- or, where the blocks
        of frames read the background moving under the sensor's pattern, over one that did not."""
        under = self.moved_under()
        if under:
            lf = (self.stages.get("layers") or {}).get("fields") or {}
            frames = (lf.get("scene") or {}).get("block_frames") or 60
            return [(f"The background behind the object moved across the picture at about {under['px_per_s']:.0f} pixels a second while it was tracked."
                     if under["most"] else
                     "The background behind the object moved across the picture for at least part of the track, at about "
                     f"{under['px_per_s']:.0f} pixels a second where it was read."),
                    f"That speed was read from whole blocks of {frames} frames.",
                    f"It comes from {under['read']} of the {under['blocks']} blocks where the match between single frames found no motion.",
                    f"A pattern fixed on the camera's sensor held that match at no motion in {under['still_again_share']:.0%} of the frame pairs."] + (
                    self.blocks_bottom() if self.against_blocks() else
                    ["So the object's motion against the background is not measured.",
                     "The speed above is its motion as the camera held it.",
                     "A camera that follows an object keeps it nearly still in the picture while the background streams past."])
        return ["The picture behind the object held still on screen while it was tracked.",
                "So this is its motion as the camera held it, not against the background, which is not measured.",
                "A camera following the object across an empty sky looks the same as a camera held still over a slow scene, "
                "and nothing here can tell the two apart.",
                "A background that crosses the picture faster than the search can follow looks the same too."]

    def blocks_bottom(self):
        """The bottom line's sentences after the blocks' reading, where the object's rate is taken against it
        (`against_blocks`): what the speed above is measured against and over how much of the track, and the object's
        motion as the camera held it beside it."""
        ab, held = self.against_blocks(), self.as_held()
        return ([f"So the speed above is against the background, at each frame inside the blocks that were read: {ab['read_share']:.0%} of "
                 "the track."]
                + ([f"In the picture alone, the object moved about {held:.0f} pixels a second, as the camera held it."] if held is not None else [])
                + ["A camera that follows an object keeps it nearly still in the picture while the background streams past."]
                + (self.carry_said() or []))

    def rate(self):
        """(px/s, against what): the object's rate against the background where the layers check measured
        it (its largest motion group): the median of one-second windows over the whole track, every second once
        (`layers.over_track`), or in a case file written before it, of the windows where the background was read --
        "in the picture, as the camera held it" where that background held still on screen (`behind_held_still`),
        and against the background again where whole blocks of frames read it moving across most of the track
        (`against_blocks`, since 0.6.0); else its rate across the picture; (None, None) with no track."""
        lf = self.stages.get("layers", {}).get("fields") or {}
        per = lf.get("px_per_s") or {}
        ab = self.against_blocks() if lf.get("tracked") else None
        if ab:                                   # also where the templates had no window of their own (PR079)
            return ab["median"], "against the background"
        if lf.get("tracked") and (per.get("all") or {}).get("median"):
            return self.as_held(), self.AS_HELD if self.behind_held_still() else "against the background"
        v = (self.stages.get("kinematics", {}).get("fields") or {}).get("v_px_per_s")
        return (v, "across the picture") if v is not None else (None, None)

    def as_held(self):
        """The layers step's own rate of the object, px/s: against the templates' reading of the background, every
        second once (`layers.over_track`), or in a case file from before it, over the windows where it was read; None
        without one. Where the templates found no motion this is its motion as the camera held it."""
        lf = self.stages.get("layers", {}).get("fields") or {}
        per = lf.get("px_per_s") or {}
        whole = (lf.get("over_track") or {}).get("all")
        return whole["median"] if whole else (per.get("all") or {}).get("median")

    def against_blocks(self):
        """The object's rate against the background read from whole blocks of frames (IDEAS GL7; method section 129;
        Jacob, 2026-11-28, open question C2: "take the blocks' rate"): the layers step's `against_blocks` (its spread,
        px/s, from `layers.over_blocks`) where the step found no motion pair by pair and its blocks of frames read the
        background moving under a pattern fixed on the sensor across most of the track (`moved_under`'s `most`); else
        None. Until 0.6.0 the rate there stayed the one as the camera held it, and only the words said the background
        moved (PR41: 27 pixels a second as the camera held it, about 830 against the blocks). Where the blocks stand for
        part of the track only (PR44: a pan of six seconds in fourteen), the rate stays the one as the camera held it.
        A case file written before 0.6.0 has no such field, and reads as it did."""
        under = self.moved_under()
        ab = ((self.stages.get("layers") or {}).get("fields") or {}).get("against_blocks")
        return ab if under and under["most"] and ab and ab.get("median") is not None else None

    def blocks_said(self):
        """The first line's two sentences after a rate against the blocks (`against_blocks`): how fast the background
        crossed the picture, and why that was read from whole blocks of frames."""
        under = self.moved_under()
        return (f"The background behind it moved across the picture at about {under['px_per_s']:.0f} pixels a second, read "
                "from whole blocks of frames. A pattern fixed on the camera's sensor hid that motion from the match between "
                "single frames.")

    # ---- the headline's speeds from the blocks' rate (open question E26 (a); IDEAS SP1-SP4; method section 146) --------
    def blocks_carry(self):
        """Whether the rate against whole blocks of frames (`against_blocks`) passes the check of its own that lets the
        headline's speeds be built on it (`layers.carries`; Jacob, 2026-11-29, open question E26: "the speeds from the
        blocks' rate in 0.6.x behind a check of their own"): (True, None), (False, why), or (None, None) where there is
        no such rate or the case file was written before the check (2026-12-04), which then reads as it did."""
        ab = self.against_blocks()
        if not ab:
            return None, None
        from .layers import carries
        return carries(ab, (self.stages.get("scale", {}).get("fields") or {}).get("pixel_aspect") or 1.0)

    def blocks_speeds(self):
        """The headline's turn and speeds built on the rate against the blocks, where it carries (`blocks_carry`) and the
        scale is known; else None. A dict: `omega`, the turn across the view against the background (rad/s: the rate's
        median over k, on square pixels); with a distance given, `least` (omega R, its speed across the line of sight)
        and, with an angle too, `full` (`kinematics.relative_speed`); with a farthest range, `top` (omega R_max) and
        `fast`, the same at its fastest second (the windows' largest), where that is faster. These stand where the
        kinematics step's (omega_rad_per_s, lower_bound_m_per_s, relative_speed_m_per_s, upper_bound_m_per_s and
        upper_bound_fastest_m_per_s) stood, which are the object's motion in the picture as the camera held it."""
        ok, _ = self.blocks_carry()
        k = (self.stages.get("scale", {}).get("fields") or {}).get("k_px_per_rad")
        if not ok or not k:
            return None
        from .kinematics import relative_speed
        ab, kf = self.against_blocks(), self.stages.get("kinematics", {}).get("fields") or {}
        om = ab["median"] / k
        R, theta, top_R = kf.get("range_m"), kf.get("theta_deg"), kf.get("range_max_m")
        fast = ab.get("max") / k if ab.get("max") and ab["max"] > ab["median"] else None
        return dict(omega=om, least=om * R if R is not None else None,
                    full=relative_speed(om, R, theta) if R is not None and theta is not None else None,
                    top=om * top_R if top_R is not None else None,
                    fast=fast * top_R if fast is not None and top_R is not None else None)

    def carry_said(self):
        """The bottom line's sentences on the check (`blocks_carry`): what passed, or why the headline's speeds stay the
        ones as the camera held it -- or, on a phone's or consumer camera's video, why it gives none (`omega_withheld`:
        `stages.guard_omega`, S3, AM33), where a person's word that the camera stood still did not keep them. None where
        no check was made (no rate against the blocks, or a file from before)."""
        ok, why = self.blocks_carry()
        if ok is None or not (self.stages.get("scale", {}).get("fields") or {}).get("k_px_per_rad"):
            return None                                 # no scale, no speed: nothing for the check to decide
        ab = self.against_blocks()
        if not ok and self.omega_withheld():         # a hand-held camera: no speed across the view at all (S3, AM33)
            return [f"The blocks' rate failed its own check: {why}.",
                    "So the headline gives no speed across the view: its motion in the picture includes the camera's own."]
        if not ok:
            return ["The headline's speeds stay the ones as the camera held it.", f"The blocks' rate failed its own check: {why}."]
        t = ab.get("templates") or {}
        from .layers import AGREE_PAIRS
        return (["The headline's speeds are built on the rate against the background, which passed a check of its own.",
                 f"The blocks read {ab['read_share']:.0%} of the track.",
                 "The rate stayed within its own spread with any one block left out, and with the background taken to "
                 "change smoothly between blocks."]
                + ([f"Where the match between single frames read the background too, its speed was {t['ratio']:.2f} times the "
                    "blocks'."] if t.get("pairs", 0) >= AGREE_PAIRS else []))

    def blocks_turn_said(self):
        """The headline's sentence after a turn against the background (`blocks_speeds`): how fast the blocks read the
        background crossing the picture."""
        return (f"Whole blocks of frames read the background crossing the picture at about {self.moved_under()['px_per_s']:.0f} "
                "pixels a second.")

    def ranged(self):
        """(R, how, assumed): the object's range where the case gives one -- given; else from a reference of known length
        and the range ratio, with k: the reference is at R_ref = L k / l, the object R_obj / R_ref times as far (ROADMAP
        0.4, objective 5: "the range ratio for a reference object"). The speed across the line of sight from the reference
        needs no k (it cancels); the range does, and is as assumed as k is. (None, None, False) where neither."""
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        sf = self.stages.get("scale", {}).get("fields") or {}
        if kf.get("range_m") is not None:
            return float(kf["range_m"]), "given", False
        ref, ratio, k = sf.get("reference") or {}, kf.get("range_ratio"), sf.get("k_px_per_rad")
        if not (ref.get("px") and ref.get("length_m") and ratio and k):
            return None, None, False
        R_ref = ref["length_m"] * k / ref["px"]
        assumed = "ASSUMED" in (sf.get("k_from") or "")
        return (ratio * R_ref, f"the reference of known length ({ref['length_m']:g} m over {ref['px']:g} px) is at L k / l = "
                               f"{R_ref:,.0f} m, and the object {ratio:g} times as far (the range ratio, given)"
                               + (": as assumed as k is" if assumed else ""), assumed)

    def range_bounds(self):
        """(R_min, R_max, given): the range the stages bound -- a range given (or worked out from a reference and its
        range ratio, `ranged`) is both; else the focus's floor below, the horizon's and the haze's ceilings above and the
        farthest range given (the ledger's rows, as numbers); None where nothing bounds it."""
        st = lambda name: self.stages.get(name, {}).get("fields") or {}
        R = self.ranged()[0]
        if R is not None:
            return float(R), float(R), True
        hz, ha, fo = st("horizon").get("bounds") or {}, st("haze"), st("focus").get("bound") or {}
        top = [v for v in (hz.get("range_max_m"), ha.get("bound_m"), st("kinematics").get("range_max_m")) if v and math.isfinite(v)]
        low = [v for v in (fo.get("floor_m"),) if v and math.isfinite(v)]
        return (max(low) if low else None), (min(top) if top else None), False

    def omega_last(self):
        """The object's angular rate at its last frame, rad/s: the speed band's rate there (`band["v_end"]`) over k. tau is
        read at the last frame, so theta = atan(omega tau) wants omega there too -- on a thing closing on the camera its
        rate in the picture grows, and the track's average would put theta low (a drawn approach: 2° for 6°). None
        without the band or k."""
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        if self.on_the_sky():                        # the object's rate against the stars: the line's, not the picture's band
            return kf.get("omega_rad_per_s")
        k = (self.stages.get("scale", {}).get("fields") or {}).get("k_px_per_rad")
        band = kf.get("band") or {}
        return band["v_end"][1] * (kf.get("square_per_px") or 1.0) / k if band.get("v_end") and k else None

    def template(self):
        """The camera stage's check of a template link's scale on the scene round the object (`camera.template_check`,
        method section 120): dict(verdict, why, lo, hi, ...), or None for a track not followed by its own picture."""
        return ((self.stages.get("camera") or {}).get("fields") or {}).get("template")

    def tau_reading(self):
        """The object's tau reading (`kinematics.tau_of`, method section 33): for a track followed by its own picture, its
        own picture's size as the camera stage read it, where the scene round it held its scale (`template_tau`); else the
        flicker stage's, the
        track named "object", else the first; None where neither read one."""
        tc = self.template()
        if tc:
            return template_tau(tc)
        taus = (self.stages.get("flicker", {}).get("fields") or {}).get("tau") or {}
        return taus.get("object") or next(iter(taus.values()), None)

    def focus_runs(self):
        """Where the camera's focus changed on the object (`focus.hunting`, IDEAS AM6, method section 107): the camera
        stage's runs of frames in which its image swells into a lens's disc and shrinks back, [] where it found none."""
        return ((self.stages.get("camera") or {}).get("fields") or {}).get("focus") or []

    def focus_said(self):
        """The bottom line's sentences on the focus runs (AM6): [] where there are none."""
        runs = self.focus_runs()
        if not runs:
            return []
        where = ", ".join(f"{e['frames'][0]}-{e['frames'][1]}" for e in runs)
        return [f"Its image swells into a round disc and shrinks back over frames {where}, as a lens draws a point out of focus.",
                "That is most likely the camera's focus changing, not the object's size, so those frames are left out of its size."]

    def tau(self):
        """The object's tau where one is measured: the flicker stage's from its size along the track (route "looming"),
        else a `looming` in the kinematics fields (`kinematics.looming_fit`'s, given by a caller); dict(tau_s (positive
        closing), tau_err_s, from) or None. A size reading on a track where the camera's focus changed (`focus_runs`)
        is not taken: its size changed with the lens, not the range (AM6)."""
        r = self.tau_reading()
        if r and r.get("route") and not self.focus_runs():
            return {"tau_s": r["tau_s"], "tau_err_s": r.get("tau_err_s"), "from": r["route"],
                    **({"stage": "camera"} if self.template() else {})}
        lm = (self.stages.get("kinematics", {}).get("fields") or {}).get("looming") or {}
        if lm.get("tau_last") is not None:
            band = lm.get("t_z_band")
            return {"tau_s": lm["tau_last"], "tau_err_s": (band[1] - band[0]) / 2 if band else None, "from": "given"}
        return None

    def admissible(self):
        """The admissible region in (R, Rdot) (`kinematics.admissible_region`, method section 33) from what the case
        holds: the turn rate (needs k), the range's bounds (`range_bounds`), the extent and k for the size, tau where
        the kinematics stage measured one. None without a turn rate."""
        from .kinematics import admissible_region
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        om = kf.get("omega_rad_per_s")
        bs = self.blocks_speeds()                    # the turn against the background, where the blocks carry it (E26)
        if om is None or ((kf.get("fit") or {}).get("held") and not bs):
            return None
        k = (self.stages.get("scale", {}).get("fields") or {}).get("k_px_per_rad")
        lo, hi, _ = self.range_bounds()
        tau = (self.tau() or {}).get("tau_s")
        if bs:                                       # a median over the track: no last frame's turn to go with tau
            om, tau = bs["omega"], None
        elif tau is not None and self.omega_last() is not None:    # tau is the last frame's: so is omega, with it
            om = self.omega_last()
        p, how = self.extent()
        return admissible_region(om, k=k, p_px=None if how == SPOT_DEFAULT else p, R_min=lo, R_max=hi, tau_s=tau,
                                 rate_max=self.depth_rate_max(),
                                 ceiling="farthest range given" if hi is not None and hi == kf.get("range_max_m") else "range ceiling")

    def depth_rate_max(self):
        """|Rdot / R| at most this, per second, where the track fits constant velocity to its own jitter with no closing
        seen (`projective.depth_bound`, the pure-mathematics survey's M5): its speed along the track held, so its depth
        cannot have changed faster. None where the track does not fit (the bound is then said only as a condition)."""
        pj = (self.stages.get("kinematics", {}).get("fields") or {}).get("projective") or {}
        dep = pj.get("depth")
        return dep["rate_max_per_s"] if dep and pj.get("closing") is False and pj.get("fits") else None

    def survives(self):
        """What survives the missing variables (method section 33), as sentences: the turn, the constant-velocity
        test, the smear, and the admissible region -- from the kinematics stage's fields."""
        from . import projective
        from .kinematics import admissible_said
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        said = projective.said(kf.get("projective"), kf.get("turn"), kf.get("smear"))
        ta, pj = self.tau(), kf.get("projective") or {}
        if ta and ta.get("from") == "looming":
            e = ta.get("tau_err_s")
            when = pm(abs(ta["tau_s"]), e)
            said["time to contact"] = ((f"its size grows as a straight approach draws it: it would reach the camera's plane {when} s "
                                        "after its last frame at this rate (tau, R / |Rdot|)") if ta["tau_s"] > 0 else
                                       f"its size shrinks as a straight retreat draws it: it was at the camera's plane {when} s before "
                                       "its last frame (tau, R / |Rdot|)")
            if pj.get("closing") is True and pj.get("fits") is not False and (pj["T"] > 0) == (ta["tau_s"] > 0):
                lo_hi = [b - pj["t_last"] for b in pj["t_z_band"]] if pj.get("t_z_band") else None
                agree = (abs(abs(pj["T"]) - abs(ta["tau_s"])) <= 2 * math.hypot(e or 0.0, (lo_hi[1] - lo_hi[0]) / 2 if lo_hi else 0.0)
                         if (e or lo_hi) else None)
                said["time to contact"] += (f"; its path, read alone, puts that at {abs(pj['T']):.2f} s"
                                            + ("" if agree is None else ", which agrees" if agree else
                                               ", which does not agree: the two cannot both be a straight line at a steady speed"))
        reg = self.admissible()
        if reg and not reg.get("empty") and admissible_said(reg):
            said["what the clip allows"] = admissible_said(reg)
        if kf.get("models"):                         # which motion models survive, as a computed set (E22)
            said["motion models"] = projective.models_said(kf["models"])
        return said

    def k_routes(self):
        """The routes to k this case has, as `scale.route`s (E17, method 49): the graticule (a measurement; its error is not
        stated, so it cannot be tested), the field of view assumed or given stretch by stretch (a prior: compared, never
        combined), the camera's slew (its best state's c with the error of its windows: a measurement of k with the
        depression given or read off a data bar, else a floor, k >= c), a floor where the pointer did not register the
        turn, and a reference of known length at a range given (k = l R / L; no error stated). Then `scale.combine`."""
        from . import scale as sca
        st = lambda name: self.stages.get(name, {}).get("fields") or {}
        sf, sl, kf = st("scale"), st("slew"), st("kinematics")
        out = []
        k, k_from = sf.get("k_px_per_rad"), sf.get("k_from") or ""
        stars_k = sf.get("stars_k")                  # the stars named in the picture (B4 29; method section 143)
        if k:
            deg = k * math.pi / 180
            if "ASSUMED" in k_from:
                out.append(sca.route("the field of view " + ("given stretch by stretch" if "fields given" in k_from else "assumed"),
                                     deg, kind="prior"))
            elif not (stars_k and k_from.startswith(STARS_K)):
                out.append(sca.route("the graticule" if k_from.startswith("graticule") else "the scale given", deg))
        if stars_k:
            deg = stars_k["k_px_per_rad"] * math.pi / 180
            out.append(sca.route(STARS_K, deg, deg * stars_k["share"]))
        best = next((r for r in sl.get("states") or [] if r.get("state") == sl.get("c_state") and r.get("c_px_per_deg")), None)
        c = sl.get("c_px_per_deg")
        if c:
            err = (best or {}).get("c_err_px_per_deg")
            if sl.get("k_px_per_deg") and sl.get("depression_deg") is not None:
                ce = math.cos(math.radians(sl["depression_deg"]))
                out.append(sca.route("the camera's slew", sl["k_px_per_deg"], err / ce if err else None, shares=("the depression",)))
            else:
                out.append(sca.route("the camera's slew (k cos(depression), so k is at least it)", c, err, kind="floor"))
        elif sl.get("c_at_least_px_per_deg") and sl.get("floor_stands"):
            out.append(sca.route("the camera's slew, where the pointer did not register the turn", sl["c_at_least_px_per_deg"], kind="floor"))
        ref, R = sf.get("reference") or {}, kf.get("range_m")
        if ref.get("px") and ref.get("length_m") and R and not kf.get("range_ratio"):
            out.append(sca.route("the reference of known length at the range given", ref["px"] * R / ref["length_m"] * math.pi / 180))
        return out, sca.combine(out)

    def ledger(self):
        """The four unknowns of the velocity equation -- k, R, theta and v_own -- each a dict(symbol, name, status,
        value, by, closes). `status` is "constrained" (measured, or given from a source), "assumed" (a field of view
        taken without a source, as `scale` says of every --fov), "bounded" (a bound only, from a stage that needs no
        motion: `slew`'s c on k, a ceiling on R from `horizon` or `haze` and a floor from `focus`) or "missing"; `by`
        is the route, and `closes` the datum a release could give that would close it (LEDGER_CLOSES). Written from
        the stages' fields, as the summary is: the stages run on their own reach a case through their --case."""
        st = lambda name: self.stages.get(name, {}).get("fields") or {}
        sf, kf, sl = st("scale"), st("kinematics"), st("slew")
        rows = []

        def row(symbol, name, status, value, by):
            rows.append(dict(symbol=symbol, name=name, status=status, value=value, by=by,
                             closes=None if status == "constrained" else LEDGER_CLOSES[symbol]))
        k, k_from = sf.get("k_px_per_rad"), sf.get("k_from") or ""
        c, floor = sl.get("c_px_per_deg"), sl.get("c_at_least_px_per_deg") if sl.get("floor_stands") else None
        if k:
            row("k", "angular scale", "assumed" if "ASSUMED" in k_from else "constrained",
                f"{k * math.pi / 180:.1f} px/deg" + (f" up the picture, {sf['k_x_px_per_rad'] * math.pi / 180:.1f} across"
                                                     if sf.get("k_x_px_per_rad") else ""), k_from or "given")
        elif sl.get("k_px_per_deg"):
            row("k", "angular scale", "constrained", f"{sl['k_px_per_deg']:.0f} px/deg",
                f"the camera's slew (mcdonald slew), at a depression of {sl['depression_deg']:g}° given")
        elif c or floor:
            row("k", "angular scale", "bounded", f"at least {c or floor:.0f} px/deg",
                "the camera's slew (mcdonald slew): " + ("its scene against its north pointer gives c = k cos(depression)"
                                                          if c else "a floor where the pointer did not register the turn"))
        elif sf.get("reference"):                          # a thing of known length gives a scale at its own distance, not k
            row("k", "angular scale", "missing", None, "no graticule, field of view or slew; the reference of known length "
                                                       "gives the speed across the line of sight without it (k cancels)")
        else:
            row("k", "angular scale", "missing", None, "no graticule, field of view or slew")
        routes, comb = self.k_routes()
        if len(routes) >= 2:                               # E17: the routes set against each other, combined only where they agree
            from .scale import combined_said
            rows[-1]["by"] = f"{rows[-1]['by']}; {len(routes)} routes: " + combined_said(comb)
            rows[-1]["routes"] = comb
        R, R_by, R_assumed = self.ranged()
        ref, ratio = sf.get("reference") or {}, kf.get("range_ratio")
        if R is not None:
            row("R", "range", "assumed" if R_assumed else "constrained", f"{R:,.0f} m", R_by)
        else:
            hz, ha, fo = st("horizon").get("bounds") or {}, st("haze"), st("focus").get("bound") or {}
            top = [(v, why) for v, why in ((hz.get("range_max_m"), "the horizon (mcdonald horizon)"),
                                           (ha.get("bound_m"), f"the haze, to a factor of about {ha.get('factor', 4):g} "
                                                               "(mcdonald haze)"),
                                           (kf.get("range_max_m"), "the farthest range given")) if v and math.isfinite(v)]
            low = [(v, why) for v, why in ((fo.get("floor_m"), "sharp as a point, if focused far (mcdonald focus)"),)
                   if v and math.isfinite(v)]
            said = ([f"at most {_far(min(top)[0], two=False)}" + (f", by {min(top)[1]}" if len(top) + len(low) > 1 else "")]
                    if top else []) + ([f"at least {_far(max(low)[0], two=False)}"
                                        + (f", by {max(low)[1]}" if len(top) + len(low) > 1 else "")] if low else [])
            # a reference of known length is a range of its own, at L k / l: the object's is that times a ratio
            yard = ("" if not (ref.get("px") and ref.get("length_m")) else
                    f"; the reference of known length is at L k / l = {ref['length_m'] * k / ref['px']:,.0f} m, and the object's "
                    "range is that times R_obj / R_ref, not given" if k and not ratio else
                    f"; with k, the reference of known length and the range ratio given ({ratio:g}) would give it: "
                    "R = (R_obj / R_ref) L k / l" if ratio else "")
            if said:
                row("R", "range", "bounded", "; ".join(said),
                    ("; ".join(why for _, why in top + low) if len(top) + len(low) == 1 else "with no motion and no size") + yard)
            else:
                row("R", "range", "missing", None, "not given, and no bound measured" + yard)
        th, rdot = kf.get("theta_deg"), kf.get("range_rate_m_per_s")
        ta, om = self.tau(), self.omega_last()
        if th is not None:
            row("θ", "aspect angle", "constrained", f"{th:.0f}°", "from a range rate, omega and R" if rdot is not None else "given")
        elif ta and om is not None and not (kf.get("fit") or {}).get("held"):
            row("θ", "aspect angle", "constrained", f"{aspect_from_tau(om, ta['tau_s']):.0f}°",
                f"tau ({pm(abs(ta['tau_s']), ta.get('tau_err_s'))} s, from its size along the track) and omega at its last frame: "
                "tan θ = ω τ, no range")
        elif ta:
            row("θ", "aspect angle", "missing", None, f"tau is measured ({pm(abs(ta['tau_s']), ta.get('tau_err_s'))} s, from its size "
                                                       "along the track); with k, omega would give θ = atan(ω τ)")
        elif self.depth_rate_max() is not None and kf.get("omega_rad_per_s") is not None:
            b = self.depth_rate_max()
            row("θ", "aspect angle", "bounded", f"at least {math.degrees(math.atan(kf['omega_rad_per_s'] / b)):.0f}°",
                f"no closing seen: its speed along the track held, so its range changed by less than {pct(b)} of itself a "
                f"second, and tan θ = ω R / |Ṙ| > ω / {b:.3g} -- if it flew straight at a steady speed, which its track fits")
        else:
            dep = (kf.get("projective") or {}).get("depth")
            row("θ", "aspect angle", "missing", None, "not given, and no range history"
                + (f"; if it flew straight at a steady speed its range changed by less than {pct(dep['rate_max_per_s'])} of "
                   "itself a second (its speed along the track), but its track does not fit that to its own jitter"
                   if dep and (kf.get("projective") or {}).get("fits") is False else
                   f"; its range changed by less than {pct(dep['rate_max_per_s'])} of itself a second (its speed along the "
                   "track held); with k, omega would bound θ" if dep else ""))
        v_own, v_by = self.camera_speed()
        if v_own is not None:
            row("v_own", "platform speed", "constrained", f"{v_own:.0f} m/s", "given" if v_by == CAMERA_SPEED_BY else v_by)
        else:
            row("v_own", "platform speed", "missing", None, "not given")
        return rows

    def value_of_information(self):
        """How much knowing each missing unknown would settle a stated question about the object's own speed
        (`kinematics.value_of_information`, D8; method section 61), from what the case holds: the rate, the frame's width,
        and whichever of k, R, the aspect angle and the camera's speed the ledger has as constrained -- a field of view
        that is a guess counts as missing -- with the stages' bounds on the range, the slew's floor on k, tau and the depth
        bound. None with no rate of the object's own (no track, or one the camera held)."""
        from .kinematics import value_of_information
        st = lambda name: self.stages.get(name, {}).get("fields") or {}
        kf, sf, sl = st("kinematics"), st("scale"), st("slew")
        v, W = kf.get("v_px_per_s"), sf.get("fov_px") or (self.clip or {}).get("width")
        if self.on_the_sky():                        # the object's own rate is its rate against the stars (B4 29)
            om, kk = kf.get("omega_rad_per_s"), sf.get("k_px_per_rad")
            v = om * kk / (kf.get("square_per_px") or 1.0) if om is not None and kk else None
        if v is None or not W or (kf.get("fit") or {}).get("held"):
            return None
        assumed = "ASSUMED" in (sf.get("k_from") or "")
        k = sf.get("k_px_per_rad") if sf.get("k_px_per_rad") and not assumed else None
        if k is None and sl.get("k_px_per_deg"):
            k = sl["k_px_per_deg"] * 180.0 / math.pi
        floor = sl.get("c_px_per_deg") or (sl.get("c_at_least_px_per_deg") if sl.get("floor_stands") else None)
        R, _, R_assumed = self.ranged()
        lo, hi, _ = self.range_bounds()
        ta = self.tau()
        key = (v, W, k, floor, R, R_assumed, lo, hi, kf.get("theta_deg"), (ta or {}).get("tau_s"), self.depth_rate_max(),
               self.camera_speed()[0], kf.get("square_per_px"))
        if getattr(self, "_voi", (None, None))[0] != key:
            known_R = R is not None and not R_assumed
            self._voi = (key, value_of_information(
                v * (kf.get("square_per_px") or 1.0), W, k=k, k_min=floor * 180.0 / math.pi if floor and k is None else None,
                R=R if known_R else None, R_min=None if known_R else lo, R_max=None if known_R else hi,
                theta_deg=kf.get("theta_deg"), tau_s=(ta or {}).get("tau_s") if kf.get("theta_deg") is None else None,
                rate_max=self.depth_rate_max(), v_own=self.camera_speed()[0]))
        return self._voi[1]

    def _ledger(self):
        L = ["## The four unknowns", "", "| unknown | where it stands | value | by | what would close it |",
             "|---|---|---|---|---|"]
        for r in self.ledger():
            L.append(f"| {r['name']}, {r['symbol']} | {r['status']} | {'**' + r['value'] + '**' if r['value'] else '—'} "
                     f"| {r['by']} | {r['closes'] or '—'} |")
        return L + [""] + self._asks()

    def _asks(self):
        """Under the four unknowns: which missing quantity is worth asking for first (`value_of_information`), in a few
        sentences and a table. Nothing where there is no rate, or nothing is missing."""
        from .kinematics import VOI_NAMES, VOI_PRECISION, VOI_PRECISION_DEG, _left, information_said
        voi = self.value_of_information()
        if not voi or not voi.get("power"):
            return []
        pc = lambda x: "under 1 %" if 0 < x < 0.005 else "over 99 %" if 0.995 < x < 1 else f"{100 * x:.0f} %"
        L = ["### Which missing quantity to ask for first", "",
             "The table above says what is missing. This one asks how much each missing quantity would settle two questions "
             "about the object's own speed. "
             f"Each is taken as given by a source to within {100 * VOI_PRECISION:.0f} %, or {VOI_PRECISION_DEG:.0f}° for the aspect angle. "
             "The answer depends on how one weighs what is not known, so it is worked out two ways. "
             "The even way gives the same weight to every field of view, every range, every speed toward or away from the "
             "camera, and every speed of the camera itself. "
             "The second way gives every factor of ten the same weight, and every direction, so that no choice of units changes it. "
             "A quantity is ranked first only where both ways agree. "
             "This ranks what to ask for; it says nothing about the object.", ""]
        L += [f"- {s}" for s in information_said(voi)] + [""]
        L += ["| question | missing quantity | weighed evenly: chance now | once known | share settled | every factor of ten alike: chance now | once known | share settled |",
              "|---|---|---|---|---|---|---|---|"]
        for i, q in enumerate(voi["questions"]):
            a, b = (voi["measures"][m]["questions"][i] for m in ("evenly", "invariant"))
            for s in voi["unknown"]:
                cells = []
                for x in (a, b):
                    k = x["asks"][s]
                    # a share of a question one way leaves (all but) settled is a share of nothing: a dash, as the sentence says
                    cells += [pc(x["p"]), f"{pc(k['p_lo'])} to {pc(k['p_hi'])}",
                              "—" if k["share"] is None or not _left(x) else f"{100 * k['share']:.0f} %"]
                L.append(f"| Is its own speed {q['what']}? | {VOI_NAMES[s]} | " + " | ".join(cells) + " |")
        return L + ["", "\"Chance now\" is the share of everything the video allows that answers yes. \"Once known\" is where that "
                    "chance would lie, nine times in ten, after the quantity was given. \"Share settled\" is how much of the "
                    "question's uncertainty the quantity would remove, counted in bits.", ""]

    def _summary(self):
        c = self.clip or {}
        L = ["## Summary of variables", ""]
        L += ["| variable | symbol | value | how |", "|---|---|---|---|"]
        for name, sym, val, how in self.summary():
            cell = lambda t: t.replace("|", "\\|")      # |v_obj − v_own| is a magnitude, not a column
            L.append(f"| {name} | {cell(sym)} | {'**' + cell(val) + '**' if val else '—'} | {cell(how)} |")
        return L + [""]

    # ---- rendering ------------------------------------------------------------------
    def _provenance(self):
        r = self.record
        if not r:
            return ("No catalog record for this file, so this report says nothing about its "
                    "provenance: who released it, and whether they disclosed any alteration, "
                    "has to be established separately. Pixel tests cannot substitute for that.")
        bits = [f"**{r.get('title', 'record')}**"]
        if r.get("release"):
            bits.append(f"release {r['release']}")
        if r.get("disclosure"):
            bits.append(f"the release states: *{r['disclosure']}*")
        else:
            bits.append("no alteration statement in the release text")
        return " — ".join(bits) + "."

    @staticmethod
    def _num(v):
        """A number out of a stage result, which may hold a formatted string."""
        if isinstance(v, (int, float)):
            return float(v)
        try:
            return float(str(v).split()[0])
        except (ValueError, IndexError):
            return None

    def clock_said(self):
        """The clip's clock, under the file's line (method sections 100-101), where it is not what the header says or the
        frames hold fewer pictures than frames: "The header says 30 frames a second, but the frames come 25 times a
        second. They hold about 24 different pictures a second: one frame in 25 repeats the one before." None on every
        other clip, whose report is as it was."""
        from .clip import _rate_said
        c = self.clip or {}
        ck = c.get("clock")
        pic = ((self.stages.get("survey") or {}).get("fields") or {}).get("pictures")
        if not ck and not pic:
            return None
        rate = _rate_said(ck["rate"] if ck else c["fps_exact"])
        if ck:
            said = ((f"The frames come {rate} times a second on average, as the header says, each at its own time."
                     if ck["rate"] == ck["header"] else
                     f"The header says {_rate_said(ck['header'])} frames a second, but the frames come {rate} times a second"
                     + (" on average, each at its own time." if ck["kind"] == "uneven" else ".")))
            if pic:
                said += (f" They hold about {pic['pictures']:.0f} different pictures a second: one frame in {pic['every']:.0f} "
                         "repeats the one before.")
            return said
        return (f"The frames come {rate} times a second, and they hold about {pic['pictures']:.0f} different pictures a "
                f"second: one frame in {pic['every']:.0f} repeats the one before.")

    def segment_said(self, measured=True):
        """The segment of the video the person chose, in the video's time as the segment step shows it and in frames,
        and the frames measured where they were fewer (and `measured`): the part round the object's track (an object is
        measured over the frames it is in and a little either side, `stages.around`). A tester, 2026-10-19: "I don't think
        it mentions the segment chosen by the user" -- the report named only the frames measured. A case written before
        the segment was kept has none: its clip is all it says."""
        c = self.clip or {}
        if not c.get("fps"):
            return ""
        at = lambda n: clock((n - 1) / c["fps"])
        a, b = self.segment or (c["n0"], c["n1"])
        said = f"**Segment:** {at(a)} to {at(b)} of the video, {(b - a + 1) / c['fps']:.1f} s (frames {a}–{b})"
        if measured and (c["n0"], c["n1"]) != (a, b):
            said += f". Measured over {at(c['n0'])} to {at(c['n1'])} (frames {c['n0']}–{c['n1']}), the part of it round the object's track"
        return said + "."

    def older(self):
        """The version that measured this case, where it is not this one; else None. Such a case is read by this
        version's rules: a beat that version's stages found may be named a bird now where its own report did not
        (the bird was first named in 0.2.14), and its stages might not find that beat at all today."""
        return self.measured_by if self.measured_by and self.measured_by != __version__ else None

    def computed_on_said(self):
        """The line under the report's heading where a graphics card took part in the measuring. Its arithmetic agrees
        with the CPU's to a part in a million, and since 0.6.0 its matching of templates between frames gives the CPU's
        numbers exactly (`forensics.EXACT`: the peak's numbers exact on both, method section 133, IDEAS.md G9.2; until
        then a template whose numbers lay within their rounding of a decision was matched again by the CPU's
        arithmetic, `forensics.AGREE`, method section 74), and a box with no picture is matched by neither
        (`forensics.FLAT`; IDEAS.md G9). The census is the maintainer's words (decision 8,
        2026-11-19): on the fifteen reference case files and PR49's stretch, 33 objects measured on the card and on the
        CPU from the same code, no printed word, verdict or number differed, with the shake test's inverse slope given
        to three figures (decision 7); fields kept in the case file can differ slightly, most in later digits, a jitter term
        near zero by 14 % (method section 74 has the jobs). Split in two and "slightly" by his word of 2026-11-19. Before G9 (2026-11-14, fourteen files): 11 of 31 objects printed a different number, none a word."""
        return (f"The steps that compare one frame with another were computed on a graphics card, {self.computed_on}. "
                "Where those steps find how far each small patch of a frame moved, the card's numbers are the CPU's exactly. "
                "Its other arithmetic agrees with the CPU's to about one part in a million. "
                "In tests on 33 objects, the card's reports showed the same words, verdicts and numbers as the CPU's. "
                "Numbers kept in the case file can differ slightly. "
                "`mcdonald --gpu none run ...` measures on the CPU.")

    def older_said(self):
        return (f"Measured with mcdonald {self.older()} and read with {__version__}. This is what that version found, in this "
                "version's words. Measure it again for this version's own numbers.")

    def stopped_in(self):
        """Where the measuring was stopped, if it was -- "during layers", or "before kinematics" when
        it was stopped between two steps -- or None. The steps after it did not run."""
        during = next((name for name, st in self.stages.items()
                       if any("stopped before it finished" in str(why) for _, why in st.get("no_power") or [])), None)
        before = next((n[len(STOPPED_BEFORE):] for n in self.notes if n.startswith(STOPPED_BEFORE)), None)
        return f"during {during}" if during else f"before {before}" if before else None

    def _scaled(self):
        """(omega, k, p, how, held, point) for the two sentences below: the kinematics step's turn rate in the picture
        (the Technical Note's omega = v_px f / k, the number the summary's table holds), the scale, the object's size in
        the picture and where it came from, whether the camera held the object in view (its turning is then the
        camera's, not measured here: the Note's tracked objects), whether the object is no wider than a point, and how much
        wider than tall the picture draws a pixel (1 on square pixels; section 40: the extent p is then in the file's
        pixels, between p / a and p square ones)."""
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        sf = self.stages.get("scale", {}).get("fields") or {}
        p, how = self.extent()
        return (kf.get("omega_rad_per_s"), sf.get("k_px_per_rad"), p, how,
                bool((kf.get("fit") or {}).get("held")), (kf.get("resolution") or {}).get("resolved") is False, sf.get("pixel_aspect") or 1.0)

    def at_each_distance(self, short=False):
        """The headline's sentences where the turn rate is known (a field of view, or angle marks) and the distance is not:
        how fast the object crosses the view and how big it is there, then, a sentence each, how far away each kind of
        object of its size would be and how fast it would then cross the line of sight, at least (omega R; `_kinds`, which
        the size-and-speed figure marks too). An object no wider than a point here is no bigger than that in the picture,
        so each would be at least that far away; one the camera held in view has no speed here, only where each would be.
        Written to sciencespeak since 2026-11-07 (Jacob: "make /sciencespeak the new standard"): one finding a sentence.
        With `short`, the one sentence the window's card says (`in_short`): how fast it crossed the view, or that the
        camera kept it there."""
        omega, k, p, how, held, point, a = self._scaled()
        sky = self.on_the_sky()                     # its rate against the stars (B4 29): its own, whatever the picture did
        held = held and not sky
        still = not held and not sky and self.behind_held_still()
        # the turn against the background, where the blocks carry it (E26); the stars' rate first, where they gave one
        # (`stars.wanted` asks them only where the background gave no rate, so the two do not meet in `run`)
        bs, as_held = (None if sky else self.blocks_speeds()), omega
        if bs:
            omega, held, still = bs["omega"], False, False
        across_ = " against the background." if bs else ", as the camera held it." if still else "."
        if short:
            return ("The camera kept the object in view, so how fast it crossed the view is not measured." if held else
                    STARS_CROSSED.format(d=_sky_deg(omega)) if sky else
                    "The object crossed the view at about " + _deg(omega) + " a second" + across_)
        if held:
            S = ["The camera kept the object in view, so how fast it crossed the view is the camera's turning, not measured here."]
        elif sky:
            S = [STARS_CROSSED.format(d=_sky_deg(omega))]
        else:
            S = ["The object crossed the view at about " + _deg(omega) + " a second" + across_]
            if bs:
                S += [self.blocks_turn_said(), f"As the camera held it, the object crossed the view at about {_deg(as_held)} a second."]
            if still:
                S.append(self.not_against_said())
        no_speed = held or still                    # a speed across the line of sight needs the rate against the world
        if p and how == SPOT_DEFAULT:               # the tracker's default is no measurement: no kind placed by it (IDEAS.md N5)
            S.append(f"Its size in the picture is not measured: the track was followed at a {p:.0f}-pixel spot, "
                     f"{SPOT_NOT_MEASURED}.")
        if not p or not k or how == SPOT_DEFAULT:
            if not no_speed:
                S.append(f"At 100 m away that is at least {_num(omega * 100)} m/s across the line of sight, and at 1 km "
                         f"{_num(omega * 1000)} m/s.")
            return " ".join(S + ["How far away it is decides what it is."])
        least = "at least " if point else ""
        # on a stretched picture the extent in the file's pixels is between p / a and p square ones, so each distance is a span
        R, R_far, spread = (lambda size: size * k / p), (lambda size: size * k * a / p), a != 1.0
        what, across = ("no wider than a point here, " if point else ""), ("" if point else " across")
        if not spread:
            S.append(f"It is {what}{p:.0f} pixels{across} ({math.degrees(p / k):.2g}°).")
        else:
            S.append(f"It is {what}{p:.0f} pixels{across} in the file, {math.degrees(p / k / a):.2g}–{math.degrees(p / k):.2g}° "
                     f"in angle, because the picture is drawn {a:.4g} times wider than tall.")
        S.append("What it is depends on how far away it is.")
        for i, (name, lo, hi) in enumerate(_kinds()):             # smallest first, a sentence each
            kind = " or ".join(("an " if w[0] in "aeiou" else "a ") + w for w in name.split(" or "))
            sizes = {"tethered aerostat": "a moored balloon or blimp, "}.get(name, "") + (f"{lo:g}–{hi:g} m" if hi > lo else f"{lo:g} m")
            far = least + (_span(R(lo), R_far(hi)) if hi > lo or spread else _far(R(lo))) + " away"
            fast = "" if no_speed else ((f"{_num(omega * R(lo))}–{_num(omega * R_far(hi))}" if hi > lo or spread else _num(omega * R(lo)))
                                        + " m/s")
            S.append(f"As {kind} ({sizes}), it would be {far}"
                     + ((" and moving at least " + fast + (" across the line of sight" if i == 0 else "")) if fast else "") + ".")
        return " ".join(S)

    def at_the_distance(self, short=False):
        """(the headline's sentences, the least speed, the speed) where a scale and a distance are both given (Jacob,
        2026-10-22: "it is worth thinking about how the headline conclusion should change if both FOV and range are
        provided"): its size at that distance and the kind it is near in size, and omega R -- the speed across the line
        of sight, which is the least the speed as the camera held it can be, its motion toward or away from the
        camera not measured. The speed itself only where an angle is given too (theta, or a range rate). None where
        the case has no turn rate or no distance (one put together by hand, with only a speed). With `short`, the
        sentences are the one the window's card says (`in_short`): the speed at that distance, without its size there."""
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        omega, k, p, how, held, point, a = self._scaled()
        R, theta = kf.get("range_m"), kf.get("theta_deg")
        if omega is None or R is None:
            return None
        bs = self.blocks_speeds()                         # against the background, where the blocks carry it (E26)
        if bs:
            held = False
        held_ = " against the background" if bs else self.as_held_words()     # nothing where it is the stars' (B4 29)
        least_ = lambda: bs["least"] if bs else (omega * R if kf.get("lower_bound_m_per_s") is None else kf["lower_bound_m_per_s"])
        full_ = lambda: None if theta is None else bs["full"] if bs else kf.get("relative_speed_m_per_s")
        where = f"At the given distance of {_far(R, two=False)}" + (f", moving at {theta:.0f}° to the line of sight" if theta is not None else "")
        size = across = None
        if p and k and how != SPOT_DEFAULT:               # the tracker's default is no measurement: no size from it (N5)
            S_m = p * R / k
            across = ("no more than " if point else "") + (f"about {_two(S_m):g} m across" if a == 1.0 else
                                                            f"about {_two(S_m / a):g}–{_two(S_m):g} m across")
            size = f"{across}, {_like(S_m)}"
        if short:                                         # an object held in view: its size there is what was found
            there = f"At the given {_far(R, two=False)}"
            if held:
                return (f"{there}, it is {across}." if across else KEPT_IN_VIEW), None, None
            least, full = least_(), full_()
            moving = (f"it moves about {_num(full)} m/s{held_} (Mach {full / A_SOUND:.2g})" if full is not None else
                      f"it moves at least {_num(least)} m/s across the line of sight (Mach {least / A_SOUND:.2g})")
            return f"{there}, {moving}.", least, full
        if held:
            return " ".join(([f"{where}, it is {size}."] if size else []) + [KEPT_IN_VIEW]), None, None
        least, full = least_(), full_()
        moving = (f"it moves about {_num(full)} m/s{held_} (Mach {full / A_SOUND:.2g})" if full is not None else
                  f"it moves at least {_num(least)} m/s across the line of sight{held_} (Mach {least / A_SOUND:.2g})")
        words = [f"{where}, it is {size}.", moving[0].upper() + moving[1:] + "."] if size else [f"{where}, {moving}."]
        return " ".join(words), least, full

    def at_the_farthest(self, short=False):
        """(the headline's sentences, the most the speed can be) where a scale and a farthest range are given and nothing
        gives the distance (`--range-max`; 2026-10-30, PR051's drift against the ground behind it): `at_the_distance` as a
        limit -- its size at that range and omega R there, each the most it can be, for both fall with the range. A speed
        that changed along the track is said twice, on average and at its fastest, for an average is no limit, and the most
        is the fastest. Only the speed across the line of sight is bounded: its motion toward or away from the camera is
        not, as for a reference object of known size; and the size only where its width is measured or given, for a spot
        size is no limit (`SPOT_SIZE`). The most is None where the camera held the object in view. None where the case has
        no turn rate, or no farthest range."""
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        omega, k, p, how, *_ = self._scaled()
        R = kf.get("range_max_m")
        if omega is None or R is None or self.ranged()[0] is not None:
            return None
        where = f"No farther than the given {_far(R, two=False)}"
        size = f"at most about {_two(p * R / k):g} m across" if p and k and how not in SPOTS else None
        bs = self.blocks_speeds()                    # against the background, where the blocks carry it (E26)
        top, fast = (bs["top"], bs["fast"]) if bs else (kf.get("upper_bound_m_per_s"), kf.get("upper_bound_fastest_m_per_s"))
        if short:                                    # the one sentence the window's card says (`in_short`): the limit itself
            if top is None:
                return (f"{where}, it is {size}." if size else KEPT_IN_VIEW), None
            most = fast or top
            return (f"{where}, it moves at most {_two(most):,g} m/s across the line of sight (Mach {most / A_SOUND:.2g}).", most)
        S = [f"{where}, it is {size}."] if size else []
        if top is None:
            return " ".join(S + [KEPT_IN_VIEW]), None
        most = fast or top
        moves = (f"moves at most {_two(top):,g} m/s across the line of sight" + (" against the background" if bs else self.as_held_words())
                 + ((f" in its typical second, and {_two(fast):,g} m/s in its fastest" if bs else
                     f", on average along its path, and {_two(fast):,g} m/s at its fastest") if fast else ""))
        S.append(f"It {moves}." if size else f"{where}, it {moves}.")
        S.append(f"That is under the speed of sound (Mach {most / A_SOUND:.2g})." if most < A_SOUND else f"That is Mach {most / A_SOUND:.2g}.")
        return " ".join(S), most

    def conclusion(self):
        """(label, headline): what a reader takes away, and how firm it is. The label is
        "Beats like a bird" where its brightness beats at a wingbeat's rate (or a group's members' do: a flock),
        whether or not the track has been checked by eye (Jacob, 2026-10-12: "Anything with a bird wingbeat
        frequency should be reported as 'Flaps like a bird'", and later that day "Beats like a bird");
        "Tentative conclusion" where the track has not
        been checked by eye (the sheet unconfirmed);
        "No conclusion" where nothing was measured about an object, or the measuring was stopped; "No
        physical conclusion" where the object's motion was measured in the picture but cannot become a
        real speed or size, and no bird is named, whatever else the headline says (2026-10-21); "Subsonic
        motion" where a reference object of known size puts the speed across the line of sight under the speed of sound
        and no bird is named (Jacob, 2026-10-22: "Knowing the range ratio provides an upper bound on relative
        velocity"), the banner and the report's note saying whether the track has been checked by eye, as
        for a bird; "Indeterminate, range needed" where a field of view gives the turn rate and nothing gives
        a distance or a size, with where each kind of object of its size would be (`at_each_distance`, the same
        day); with a distance too (`at_the_distance`), "Supersonic motion" where even the speed across the line
        of sight is past the speed of sound, "Indeterminate, angle needed" where it is under it and no angle is
        given, and "Subsonic motion" or "Supersonic motion" where an angle gives the speed itself; with a farthest
        range (`at_the_farthest`), "Subsonic motion" where the most it can be across the line of sight is under the speed
        of sound, as for a reference object of known size, and "Indeterminate, range needed" where it is not, for a limit
        past the speed of sound says nothing of the speed; and "Conclusion" otherwise. Written from the stages' fields, as
        the bottom line is, which has the detail under it (Jacob, 2026-10-07: "the tentative conclusion (or lack thereof)
        at the top").

        The headline is short sentences, one finding each (sciencespeak, the standard since 2026-11-07). Integrity is said
        only where its checks decided: one that flags it, or ones that pass. Where none could decide (PR135: none of
        eight) the headline says nothing of it -- before 2026-11-07 it said "it behaves like imagery from this sensor
        chain" there, which a test that cannot decide had not earned."""
        return self._concluded()[:2]

    def in_short(self):
        """The conclusion in one short sentence, for the window's card (Jacob, 2026-11-23: under the label "the text is too
        long, and all of this text is already included in the full report. Can you condense this down to a single short
        sentence? This should be for all verdicts"). It is the finding the label rests on, with its number: the beat where
        a bird is named, else how the object moved -- its speed where one is given or bounded, how fast it crossed the view
        where only that is known, its rate in the picture where nothing more is -- and, where no motion was measured, the
        first of what was. Before all of them, an integrity check that flags the object as possibly added to the video
        (since 0.6.0: handoff-tune decision 12, Jacob's "yes" to open question B8), whatever the label. The headline's
        other sentences (the look-alikes, a feature that moves with it, integrity's pass, the size at a distance) are the
        full report's. At most `IN_SHORT_WORDS` words."""
        return self._concluded()[2]

    def _concluded(self):
        """(label, headline, the one short sentence): `conclusion` and `in_short`, made together so that the short
        sentence is always about what the label says -- or, before it, the warning that the object may have been added
        to the video."""
        from .stages import SHEET_PROVISIONAL
        st = lambda name, part: self.stages.get(name, {}).get(part) or {}
        kf, ff, tf = st("kinematics", "fields"), st("flicker", "fields"), st("tether", "fields")
        integ = st("integrity", "result")
        tentative = SHEET_PROVISIONAL in self.notes
        if self.stopped_in():
            stopped = f"The measuring was stopped {self.stopped_in()}, so the steps after it did not run."
            return "No conclusion yet", stopped + " Measure again for the rest.", stopped
        if not self.stages:
            return "No conclusion", "No step produced a result.", "No step produced a result."
        if "track" in self.stages and not self.stages["track"]["result"]:
            untracked = "No object was tracked, so nothing here measures one."
            return "No conclusion", untracked + " The report describes the video.", untracked
        rate, against = self.rate()
        speed = kf.get("relative_speed_m_per_s", self._num((st("kinematics", "result") or {}).get("speed_m_s")))
        bar = kf.get("scale_bar_m_per_s")            # from a reference object of known size: no FOV, no range
        bits = []                                    # each a run of whole sentences
        moved, named, also = None, None, []          # the card's one sentence: how it moved, the beat that names a bird, the rest
        flag = None                                  # ... or before them all, an integrity check's flag (B8)
        here = self.at_the_distance() if speed is not None else None
        limit = self.at_the_farthest() if speed is None else None
        if here is not None:                         # a scale and a distance: its size there, and the least speed
            bits.append(here[0])
            moved = self.at_the_distance(short=True)[0]
        elif speed is not None:
            bits.append(f"The object moved about {speed:.0f} m/s as the camera held it, with the given range and scale.")
            moved = bits[-1]
        elif limit is not None:                      # a scale and a farthest range: the most its size and speed can be
            bits.append(limit[0])
            moved = self.at_the_farthest(short=True)[0]
        elif bar is not None:                        # at the reference's distance (or the ratio's): no faster where it is nearer
            ratio = kf.get("range_ratio")
            moved = ((f"At {ratio:g} times the reference object's distance, it moved about" if ratio else
                      "No farther than the reference object, it moved at most")
                     + f" {bar:.0f} m/s across the line of sight (Mach {bar / A_SOUND:.2f}).")
            bits.append((f"At {ratio:g} times the distance of the reference object of known size (as given), the object moved "
                         f"about {bar:.0f} m/s across the line of sight as the camera held it." if ratio else
                         "If it is no farther away than the reference object of known size, the object moved at most about "
                         f"{bar:.0f} m/s across the line of sight as the camera held it.")
                        + (f" That is under the speed of sound (Mach {bar / A_SOUND:.2f})." if bar < A_SOUND else
                           f" That is Mach {bar / A_SOUND:.2f}."))
        elif kf.get("omega_rad_per_s") is not None:  # a scale and no distance: what each kind would be, and where
            bits.append(self.at_each_distance())
            moved = self.at_each_distance(short=True)
        elif rate is not None:                       # what is missing is said in the paragraph under it, once
            moved = f"The object moved about {rate:.0f} pixels a second {against}."
            guard = self.nothing_behind()             # the hand-held guard (AM4)
            bits.append(moved
                        + (" " + self.guard_head() if guard else
                           " " + self.not_against_said() if against == self.AS_HELD else
                           " " + self.blocks_said() if self.against_blocks() else "")
                        + " Its real speed and size cannot be found from this video alone.")
            if guard:                                # the card's one sentence says it too: the rate alone would read as its flight
                moved = self.guard_short(rate)
        beats = own_beats(ff)
        hypothesis = False
        # a bird is named only from a beat that comes back -- the whole track beats, or windows apart agree (the headline
        # rule, Jacob, 2026-10-17); a case from before has no such mark, and its beats came back
        band = lambda b: WINGBEAT_HZ[0] <= b["hz"] <= WINGBEAT_HZ[1]
        loud = lambda b: b.get("amplitude") is None or b["amplitude"] >= BIRD_FLOOR      # a case from before has it
        winged = lambda bs: [b for b in bs if band(b) and loud(b) and not b.get("shaken")]
        back = [b for b in beats.values() if b.get("comes_back", True)]
        beat = next(iter(winged(back)), None) or next(iter(back), None) or next(iter(beats.values()), None)
        flock = winged(back) if len(beats) > 1 else []
        once = [b for b in beats.values() if band(b) and not b.get("comes_back", True)]
        if len(flock) > 1:
            hypothesis = True
            hz = sorted(b["hz"] for b in flock)
            short = len(ff.get("short") or [])             # members seen too briefly for a beat (PR135's, after the jump)
            measured = max(len(ff.get("beat") or {}), len(beats))     # members measured, whether or not their beat passed
            who = f"Its {measured} members" if len(flock) == measured else f"{len(flock)} of its {measured} members"
            named = f"{who} each beat {hz[0]:.1f}–{hz[-1]:.1f} times a second, the rate of a wingbeat."
            bits.insert(0, "A flock of birds is the leading explanation. "
                           f"{who} each beat {hz[0]:.1f}–{hz[-1]:.1f} times a second, the rate of a wingbeat. "
                           "Each keeps its own rhythm, out of step with the others, where a rhythm of the video would beat "
                           "them as one. Tumbling bodies or blinking lights would beat too."
                           + (f" {short} more {'was' if short == 1 else 'were'} seen too briefly to tell." if short else ""))
        elif beat and beat.get("shaken"):             # the camera's own shake sits at it (flicker's item 17; agent aot, 2026-10-31)
            also.append(f"Its brightness beats {beat['hz']:.1f} times a second, but the whole picture shakes at that rate too.")
            bits.append(f"Its brightness beats {beat['hz']:.1f} times a second, but the whole picture shakes at that rate by "
                        f"{beat['shaken']['px']:.2g} pixels. The camera may make the beat, so no bird is named.")
        elif beat and beat.get("comes_back", True) and band(beat) and loud(beat):
            hypothesis = True
            named = f"Its brightness rises and falls {beat['hz']:.1f} times a second, the rate of a wingbeat."
            bits.insert(0, "A bird is the leading explanation. "
                           f"Its brightness rises and falls {beat['hz']:.1f} times a second, the rate of a wingbeat."
                           + (f" It also beats {beat['double_hz']:.1f} times a second, {_double_said(beat['hz'], beat['double_hz'])}."
                              if beat.get("double_hz") else "")
                           + " That rhythm is its own, not the video's. A tumbling body or a blinking light would beat too, "
                           "and nothing here tells them apart.")
        elif once:                                    # at a wingbeat's rate, but in one stretch: too little to name a bird
            b = once[0]
            also.append(f"Its brightness beats {b['hz']:.1f} times a second in one stretch only, too little to name a bird.")
            bits.append(f"Its brightness beats {b['hz']:.1f} times a second in one stretch, frames {b['first']}–{b['last']}, "
                        "and not elsewhere along its track. That is a rhythm of its own, but too little to name a bird.")
        elif beat and band(beat) and not loud(beat):  # a wingbeat's rate, but no stronger than false calls on aircraft beat
            also.append(f"Its brightness beats {beat['hz']:.1f} times a second, too faintly to name a bird.")
            bits.append(f"Its brightness beats {beat['hz']:.1f} times a second, a rhythm of its own, but by only "
                        f"{100 * beat['amplitude']:.1f} % of its brightness. Known aircraft, drones and helicopters can beat "
                        f"that strongly too. About {floor_said()} of them reach {100 * BIRD_FLOOR:g} %, so this is too "
                        "faint to name a bird.")
        elif beat and not beat.get("comes_back", True):  # under a wingbeat's rate, and one stretch all the same (a Galileo airliner's 1.7 Hz)
            also.append(f"Its brightness beats {beat['hz']:.1f} times a second in one stretch only.")
            bits.append(f"Its brightness beats {beat['hz']:.1f} times a second in one stretch, frames {beat['first']}–{beat['last']}, "
                        "and not elsewhere along its track.")
        elif beat:
            bits.append(f"Its brightness beats {beat['hz']:.1f} times a second, a rhythm of its own and not the video's.")
            also.append(bits[-1])
        # something that only moves with it is the bottom line's, where it is said how far and at what angle (Jacob,
        # 2026-10-22, PR149's faint dark spot: "leave it out of the headline, it is confusing"); a pendulum is a finding
        if tf.get("companion") and (tf.get("swing") or {}).get("swings"):
            bits.append("A feature moves with it, swinging like a pendulum.")
            also.append(bits[-1])
        if integ.get("object_verdicts"):              # said only where a check decided: none that could not is a pass
            verdicts = integ["object_verdicts"]
            flagged = [k for k, v in verdicts.items() if v == "FLAG"]
            passed = [k for k, v in verdicts.items() if v == "PASS"]
            if flagged:
                bits.append(f"{len(flagged)} integrity check{'s flag' if len(flagged) != 1 else ' flags'} it as possibly added to "
                            f"the video: {', '.join(flagged)}.")
                also.append(f"{len(flagged)} integrity check{'s flag' if len(flagged) != 1 else ' flags'} it as possibly "
                            "added to the video.")
                flag = also[-1]                       # the card's one sentence, whatever the label (B8, below)
            elif passed:
                bits.append("The integrity checks that could decide find it behaves like the rest of the camera's picture.")
                also.append(bits[-1])
        if not bits and tf.get("companion"):         # all there is: said, rather than "nothing was measured"
            bits.append("A feature moves with it.")
            also.append(bits[-1])
        if not bits:
            return "No conclusion", "Nothing was measured about the object.", "Nothing was measured about the object."
        head = " ".join(bits)
        # an integrity check that flags the object as possibly added to the video is the card's one sentence, whatever the
        # label: nothing else on the card matters as much if it may not be in the scene at all (handoff-tune decision 12;
        # Jacob, 2026-11-28, open question B8: "yes"; method section 130). Else a bird named, how it moved, or the rest
        short = flag or named or moved or also[0]     # one of them is there wherever `bits` is
        if hypothesis:
            return BIRD, head, short
        # a speed on the screen and no m/s is no physical conclusion, whatever the headline says beside it: a companion,
        # a beat no bird's, integrity's reading (Jacob, 2026-10-21, PR149's "something moves with it" had made it tentative)
        if limit is not None and limit[1] is not None and limit[1] < A_SOUND:   # a limit under it: as a reference object's
            return SUBSONIC, head, short
        if speed is None and bar is None and kf.get("omega_rad_per_s") is not None:
            return INDETERMINATE, head, short
        if here is not None and here[1] is not None:  # a scale and a distance, and the camera did not hold it
            _, least, full = here
            if full is not None:
                return (SUBSONIC if full < A_SOUND else SUPERSONIC), head, short
            return (SUPERSONIC if least >= A_SOUND else ANGLE_NEEDED), head, short
        if speed is None and bar is None and rate is not None:
            return "No physical conclusion", head, short
        if speed is None and bar is not None and bar < A_SOUND:
            return SUBSONIC, head, short
        return ("Tentative conclusion" if tentative else "Conclusion"), head, short

    @staticmethod
    def group_places(gf):
        """How the report's group sentences read a group (IDEAS RG3; method section 129; Jacob, 2026-11-28: "places"):
        from the groups stage's `places` reading where it made one (method section 60) -- "keep" where the members keep
        their places, "flock" where they wander and nothing says one rigid body turning would do that, "turns" where
        they wander and that is not ruled out (`places.one_body_not_ruled_out`: fewer than five members, or the other
        reading did not say several), "cannot" where the reading could not say -- and, in a case file from before that
        reading (2026-11-13), from `rigid` as before ("keep", "flock" or None). None for one object, and for a group
        neither reading was made of. Until 0.6.0 the sentences read `rigid`, which on drawn formations carrying the
        detector's real errors was "neither" for 29 % of them, and called 8-14 % of turning rigid bodies a flock."""
        gf = gf or {}
        if not gf.get("several"):
            return None
        pl = gf.get("places")
        if not isinstance(pl, dict) or not pl.get("outcome"):
            return {True: "keep", False: "flock"}.get(gf.get("rigid"))
        if pl["outcome"] == PLACES_KEEP:
            return "keep"
        if pl["outcome"] == PLACES_WANDER:
            return "turns" if pl.get("one_body_not_ruled_out") else "flock"
        return "cannot"

    @staticmethod
    def flame_said(flame, several, gf):
        """The bottom line's sentences for beats inside a flame's band (FLAMES): a sky lantern's flame puffs at 4.7-8.7 Hz,
        a bundle of candles flickers near 10, each with its own phase, so neither the beat nor the members being out of
        step tells a flame from a wingbeat. What can, here, is the group (`group_places`: the groups stage's `places`
        reading since 0.6.0, its `rigid` before): lanterns let go together drift on one wind and keep their places; a
        flock rearranges (PR135's six: 16 px, against 0.1 for a drone show). One rigid body that turns changes its
        members' distances in the picture too, and where that is not ruled out the sentence says so. For one object, or
        a group whose places were not read, the sentences say that nothing here decides it."""
        s = (("Those beats are" if len(flame) > 1 else "That beat is") + " also the rate at which a flame flickers: a sky "
             "lantern puffs 4.7 to 8.7 times a second, and a bundle of candles flickers near 10. A flame keeps a rhythm of its "
             "own too, so " + ("being out of step cannot tell a flame from a wingbeat. " if several else
                               "the beat cannot tell a flame from a wingbeat. "))
        shape = Case.group_places(gf)
        if shape == "flock":
            return s + "The group does not keep its shape. A flock rearranges, while lanterns drifting on one wind would keep their places."
        if shape == "turns":
            return s + ("The group's shape changes in the picture, while lanterns drifting on one wind would keep their places. "
                        "One rigid body that turns would change it too.")
        if shape == "keep":
            return s + "The group keeps its shape, as lanterns drifting on one wind would, so a flame is not ruled out."
        if shape == "cannot":
            return s + "Whether the group keeps its shape cannot be told, and nothing else here decides it."
        return s + ("Whether the group keeps its shape was not read, and nothing else here decides it." if several else
                    "Nothing here decides it for one object. Its height, its heat or its drift with the wind would.")

    @staticmethod
    def group_row_said(gf):
        """The end of the checklist's "Is it a single object?" row for a group (`group_places`): how its members keep or
        change their places, and where one rigid body that turns is not ruled out, that it would look the same. Nothing
        where the places could not be told or were not read."""
        return {"keep": ", keeping their places as the parts of one body would",
                "flock": ", changing places as a flock does",
                "turns": ", changing places as a flock does, though one rigid body that turns would look the same"}.get(
                    Case.group_places(gf), "")

    @staticmethod
    def rotor_said(rotor, several):
        """The bottom line's sentences for a beat with a rotor's look (flicker's item 14): it reaches the background beside
        the object in step, or the light that beats sits off its middle. Said beside the headline, as the flame's is; it
        changes no call, for its thresholds were chosen on the helicopters it was found on."""
        out = []
        for name, r in rotor:
            marks = r.get("marked", ())
            bits = (["its beat reaches the background beside it in step"] if "background" in marks else []) + \
                   ([f"the light that beats sits {r['offset_px']:.1f} pixels off its middle"] if "off its middle" in marks else [])
            s = (name.capitalize() + ": " if several else "") + " and ".join(bits) + ", as a helicopter's rotor does."
            out.append(s[0].upper() + s[1:])
        h, b = ROTOR_RECORD["helicopters"], ROTOR_RECORD["birds"]
        return (" ".join(out) + f" In a labelled infrared set, {h[0]} of {h[1]} helicopters whose beat would have named a bird "
                f"showed this, against {b[0]} of {b[1]} birds whose beat did. It is a reading beside the conclusion, not a test, "
                "until it is held to helicopters it was not chosen on.")

    @staticmethod
    def beside_the_beat_said(ff, beats):
        """The bottom line's sentences for two readings beside the beat (flicker's `position_beat` and `band_lines`, method
        section 59; 2026-11-13). The first: whether the object's position carries the rhythm of its brightness -- said where it
        does, and where it does not with the camera's own motion taken out (against the registered scene, or against the
        other members of its group); as the picture has it, a rhythm is said with the camera's shake as its other reading,
        and none found is left to the measurements. The second: a rhythm in a look-alike band that the background beside
        the object does not show and the beat test did not judge, because it reads the strongest only. Readings: neither
        changes a call."""
        import math
        out = []
        pb = ff.get("position_beat") or {}
        got = {n: pb[n] for n in beats if (pb.get(n) or {}).get("power") and pb[n].get("at_beat")}
        how = {"scene": "with the scene's own motion taken out", "members": "measured against the other objects in view"}
        # a rhythm no larger than a brightness beating over an uneven background makes of a light-weighted position
        # (`beatpos.LEVER_K` times the background's level, from drawn scenes) is said, and not counted as the position's
        # own; where that reach was not read (no background beside the object), nothing is said of it
        def beyond(ab):
            wb = ab.get("without_brightness")
            return True if not wb else wb.get("beyond_background")
        gain = "A camera's gain can change a brightness, but it cannot move a position."
        step = "A brightness that beats over a background this uneven shifts a measured position by as much, so this adds little."
        if len(beats) > 1 and got:
            own = [r for r in got.values() if r["how"] != "picture"]
            k = sum(bool(r["at_beat"]["line"] and r.get("own") is True) for r in own)
            if own and k:
                out += [f"The positions of {k} of the {len(own)} members rise and fall at their own beats, each measured against the others, "
                        "which takes the camera's motion out.", gain]
            elif own:
                out.append(f"None of the {len(own)} members' positions shows a rhythm of its own at its beat, each measured against the others.")
        elif got:
            r = next(iter(got.values()))
            ab = r["at_beat"]
            rate = {"the beat": "the same rate", "its double": "twice that rate", "its half": "half that rate"}[ab["at"]]
            amp = math.hypot(*ab["amplitude_px"])
            if ab["line"] and beyond(ab) is False:
                out += [f"Its position rises and falls at {rate}, by {amp:.2f} pixels.", step]
            elif ab["line"] and ab.get("at_the_codec_line_hz") is not None:
                out += [f"Its position rises and falls at {rate}, by {amp:.2f} pixels.",
                        "That rate is also one of the video's own rhythms, so this adds little."]
            elif ab["line"] and beyond(ab) is True and r["how"] != "picture":
                out += [f"Its position rises and falls at {rate}, by {amp:.1f} pixels, {how[r['how']]}.", gain]
            elif ab["line"] and beyond(ab) is True:
                out += [f"Its position in the picture rises and falls at {rate}, by {amp:.1f} pixels.",
                        "The camera's own motion was not taken out, so that may be the camera's shake."]
            elif not ab["line"] and r["how"] != "picture":
                out += [f"Its position shows no rhythm at that rate, {how[r['how']]}.",
                        f"One of {r['needed_px']:.1f} pixels would have shown three times in four."]
        from .beatlines import lines_of
        for n, f in (ff.get("band_lines") or {}).items():
            for b in [b for b in lines_of(f) if not b["the_beat"]][:1]:
                who = f"{n.capitalize()}: its" if len(ff.get("band_lines") or {}) > 1 else "Its"
                p = "under 0.001" if b["p"] < 0.001 else f"{b['p']:.3f}"
                out += [f"{who} brightness {'also ' if n in beats else ''}rises and falls {b['hz']:.1f} times a second, by {100 * b['amplitude']:.1f}%.",
                        f"The background beside it shows no such rhythm (chance {p}).",
                        "The beat test did not hold it to be a beat: its own checks say why." if b.get("the_peak") else
                        "The beat test did not judge it, because that test reads only the strongest rhythm."]
        return out

    @staticmethod
    def blink_said(lights, several):
        """The bottom line's sentences for a light that flashes in a train (flicker's item 13): the rate, what flashes at it
        (an aircraft's anti-collision light, 40-100 times a minute; to 180 where two lights' beams overlap), and whether the
        beat is the flashes'. A glint off something that turns flashes too, so the sentences say so; it is a reading
        beside the headline, as the flame's is."""
        out = []
        for name, k in lights:
            word = {"brightness": "brightness", "white": "hottest pixels" if k.get("black_hot") else "brightest pixels",
                    "red": "reddest pixels"}.get(k.get("best"), "brightness")
            verb = "flashes" if word == "brightness" else "flash"
            who = "Its" if not several else name.capitalize() + "'s"
            out.append(f"{who} {word} {verb} in a regular train: {k['flashes']} flashes at {k['per_minute']:.0f} a minute "
                       f"({k['hz']:.2f} Hz).")
            if k.get("rule") == "anti-collision":
                out.append("That is the rate an aircraft's anti-collision light must flash at, 40 to 100 a minute.")
            elif k.get("rule") == "overlap":
                out.append("That is faster than one anti-collision light may flash, but within the 180 a minute allowed where "
                           "two lights' beams overlap.")
            if k.get("marked"):
                out.append(f"Without the flashes its beat keeps only {k['beat_kept']:.0%} of its strength, so the flashes make the beat.")
        return " ".join(out) + " A glint off something that turns flashes too, at the rate it turns."

    def _background(self, part):
        """A layer of the background in words: the two texture classes by what they look like, a name given as given."""
        names = (self.stages.get("layers", {}).get("fields") or {}).get("names") or {}
        name = names.get(part, part)
        if name in ("striated", "striated layer"):
            return "the streaked background"
        if name in ("isotropic", "isotropic layer"):
            return "the evenly textured background"
        return name if name.startswith("the ") else "the " + name

    @staticmethod
    def _missing_said(missing):
        """What a real speed still needs, from the kinematics stage's names for them, in the glossary's words."""
        plain = {"k": "the angular scale (how many pixels one degree spans)", "R": "the range (the distance to the object)",
                 "theta": "the aspect angle (between its path and the line of sight)", "v_own": "the camera's own speed"}
        xs = list(dict.fromkeys(plain.get(m.split()[0], plainer(m)) for m in missing))
        if len(xs) == 1:
            return [f"Its real speed needs {xs[0]}, which this video does not give."]
        n = {2: "two", 3: "three", 4: "four", 5: "five"}.get(len(xs), str(len(xs)))
        return [f"Its real speed needs {n} quantities this video does not give.",
                "These are " + ", ".join(xs[:-1]) + " and " + xs[-1] + "."]

    def track_said(self, motion=True):
        """What the track says with no range, field of view or camera's speed (method section 33), as the paragraph's
        sentences: the turn, the straight-line test, the time to reach the camera from its size, and what the video
        allows. The plain counterpart of `survives`, whose technical sentences the kinematics stage keeps; written from
        the same fields (sciencespeak, 2026-11-07). `motion` False (the hand-held guard, `nothing_behind`): only what
        its size says, since its path in the picture is the camera's and the object's together."""
        from .kinematics import BOUND_WORDS
        from .projective import TILT_OWN, TILT_STRAIGHTER
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        tn, pj = (kf.get("turn") or {}, kf.get("projective") or {}) if motion else ({}, {})
        # a still camera given (section 131): said first, and the camera's own motion is then no longer one of the ways
        # a path bends or misses a straight line (`still`)
        S, defined, still = self.still_said(), [], self.still_holds()

        def jitter():                                # the glossary's term, defined where it first appears
            if defined:
                return "its own jitter"
            defined.append(True)
            return "its own jitter (the small scatter of its measured position from frame to frame)"
        turns = [("a quadcopter turning at twice the pull of gravity", 15), ("a pigeon turning at twice the pull of gravity", 33),
                 ("a fighter turning at nine times the pull of gravity", 47), ("an airliner turning at one and a half times the pull of gravity", 60)]
        like = lambda r: min(turns, key=lambda t: abs(math.log(t[1] / r))) if r and r > 0 else None
        e = tn.get("ellipse") if tn.get("how") == "ellipse" else None
        if e:
            span = e["arc_deg"] / math.degrees(e["omega_rad_per_s"])
            S += [f"The track goes round in a loop, {e['arc_deg']:,.0f}° in {span:.1f} s.",
                  f"Read whole, the loop is a turn whose radius is {pm(tn['r_turn_over_D'], e['r_turn_over_D_err'])} times the "
                  f"object's width, its plane {e['tilt_deg']:.0f}° from facing the camera.",
                  "A circle's picture keeps its radius at any tilt, so this needs no range or field of view."]
            c = like(tn["r_turn_over_D"])
            if c:
                S.append(f"For comparison, {c[0]} turns on about {c[1]} of its widths.")
            S.append("It is the object's own turn, since the camera stood still." if still else
                     "It is a turn, or the camera's own motion while it followed the object.")
        elif tn:
            r, taken = tn.get("r_turn_over_D"), bool(tn.get("lens"))
            if tn.get("turned"):
                # Ravi, 2026-11-07: "what is 362?" -- each number said with what it is: the stretch's length along the track's
                # main direction, and how far the path's middle sits off the straight line between its ends (the sagitta)
                S.append(f"Its path curves. Over the {tn['length_px']:.0f} pixels its track spans, the middle of the path sits about "
                         f"{tn['sagitta_px']:.0f} pixels off the straight line between its ends.")
                S.append(f"That is a turn whose radius is about {r:,.0f} times the object's width.")
                c = like(r)
                if c:
                    S.append(f"For comparison, {c[0]} turns on about {c[1]} of its widths.")
                S.append(f"The turn may be tilted toward or away from the camera, so its true radius is {TILT_OWN[0] * r:,.0f} to "
                         f"{TILT_OWN[1] * r:,.0f} body widths, nine times in ten.")
                S.append("A straight line at a steady speed draws a straight track at any range, so this is a turn"
                         + ("" if still else ", or the camera moving sideways") + ("." if taken else ", or the lens."))
            elif tn.get("bent"):
                S.append(f"Over the {tn['length_px']:.0f} pixels its track spans, the middle of the path sits about "
                         f"{tn['sagitta_px']:.1f} pixels off the straight line between its ends: a turn whose radius is about "
                         f"{r:,.0f} times the object's width.")
                S.append("That is a hair off straight: nothing that manoeuvres flies that straight." if still and taken else
                         "That is a hair off straight, as easily the " + ("lens's" if still else "camera's" + ("" if taken else " or the lens's"))
                         + " as the object's: nothing that manoeuvres flies that straight.")
            else:
                low = tn.get("r_turn_over_D_low")
                S.append(f"The track's path does not bend beyond {jitter()}, so any turn's radius is at least {low:,.0f} times "
                         "the object's width (95 % sure)." if low is not None else "The track's path does not bend at all.")
                (m1, p1), (m2, p2) = TILT_STRAIGHTER
                S.append("A turn whose plane holds the line of sight looks straight, though: one "
                         f"{m1} times tighter looks this straight for {100 * p1:.0f} % of the ways its plane can lie.")
            sw = tn.get("swings")
            if sw:
                S.append("The path also swings from side to side more than a bend would, but not enough to call it a loop.")
            if taken:
                S.append(f"The lens given was taken out of the track first; it had moved it by up to {tn['lens']['moved_px']:.1f} pixels.")
        if pj and pj.get("closing") is not None and pj.get("fits") is False:
            S.append("A straight line at a steady speed follows the track's trend, but misses the track itself by "
                     f"{pj['misfit']:.0f} times {jitter()}.")
            S.append("The object's own motion is in it, so the track gives no time to reach the camera." if still else
                     "The camera's motion, or the object's own, is in it, so the track gives no time to reach the camera.")
            if pj.get("depth"):
                S.append(f"If its trend is a straight flight at a steady speed, its distance changed by less than "
                         f"{pct(pj['depth']['rate_max_per_s'])} a second.")
        elif pj and pj.get("closing") is True:
            T = pj["T"]
            S.append("The track fits a straight line at a steady speed, " + ("closing on the camera." if T > 0 else "receding from the camera."))
            S.append(f"At that rate it would pass the camera {T:.2f} s after its last frame." if T > 0 else
                     f"It passed the camera {-T:.2f} s before its first frame.")
            S.append(f"Its speed is then about {pj['v_over_R']:.2f} times its range at the last frame, each second"
                     + (f", at {pj['psi_deg']:.0f}° to the line of sight." if pj.get("psi_deg") is not None else "."))
            tc = self.template() or {}
            if tc.get("verdict") in ("not measured", "partly"):     # its picture grew, a zoom not told from an approach (section 120)
                S.append(f"But its picture also grew {tc['hi'] / tc['lo']:.1f} times, and whether the camera zoomed is not measured. "
                         "A zoom draws the same path, spreading out from the middle of the picture.")
        elif pj and pj.get("closing") is False:
            S.append("The track fits a straight line at a steady speed across the line of sight, with no closing seen.")
            if pj.get("depth"):
                S.append(f"If it flew straight at a steady speed, its distance changed by less than {pct(pj['depth']['rate_max_per_s'])} a second.")
            elif not pj.get("depth_none"):
                S.append("The track says nothing of how its range changed.")
        elif pj:
            S.append("Neither a straight line at a steady speed nor a steady speed across the picture fits the track as well as "
                     "a smooth curve does.")
            S.append("So the object did not move in a straight line at a steady speed" + ("." if still else ", unless the camera moved."))
        got = pj.get("lens_could") if pj else None
        if got and got.get("fits") and got["rms_px"] < pj["rms_quad"]:
            S.append(f"A lens that moves the frame's corner {100 * abs(got['corner']):.0f} % {'in' if got['corner'] < 0 else 'out'} "
                     "would account for the whole miss.")
        ta = self.tau()
        if ta and ta.get("from") == "looming":
            e = ta.get("tau_err_s")
            when = pm(abs(ta["tau_s"]), e)
            if ta["tau_s"] > 0:
                S += ["Its size grows along the track as a straight approach would draw it.",
                      f"At that rate it would pass the camera {when} s after its last frame."]
            else:
                S += ["Its size shrinks along the track as a straight retreat would draw it.",
                      f"It passed the camera {when} s before its last frame."]
            # its path, read alone, gives the same time where it fits a straight approach: whether the two agree (`survives`)
            if pj.get("closing") is True and pj.get("fits") is not False and (pj["T"] > 0) == (ta["tau_s"] > 0):
                lo_hi = [x - pj["t_last"] for x in pj["t_z_band"]] if pj.get("t_z_band") else None
                agree = (abs(abs(pj["T"]) - abs(ta["tau_s"])) <= 2 * math.hypot(e or 0.0, (lo_hi[1] - lo_hi[0]) / 2 if lo_hi else 0.0)
                         if (e or lo_hi) else None)
                S.append(f"Its path, read alone, puts that at {abs(pj['T']):.2f} s"
                         + ("." if agree is None else ", which agrees." if agree else
                            ", which does not agree, so the two cannot both be a straight line at a steady speed."))
        if not motion:                                 # the hand-held guard: what the region, the envelopes and the opener rest on is
            return S                                   # the path in the picture, the camera's and the object's together
        reg = self.admissible()
        if reg and not reg.get("empty"):
            words = dict(BOUND_WORDS, **{"speed cap": "where the speed cap meets its turn rate"})
            lows = [words[w] for w, side in reg["bounds"] if side == "low"]
            highs = [words[w] for w, side in reg["bounds"] if side == "high"]
            if lows or reg.get("tau_s") or reg.get("rate_max") or highs != [words["speed cap"]]:
                sp = reg["samples"]["speed"]
                S.append(f"The range could be anywhere from {reg['R_lo']:,.0f} m ({', '.join(lows) if lows else 'nothing bounds it below'}) "
                         f"to {reg['R_hi']:,.0f} m ({', '.join(highs)}).")
                S.append(f"With speeds capped at {reg['v_cap']:.0f} m/s, its speed relative to the camera is then between "
                         f"{reg['speed_min']:.0f} and {reg['speed_max']:.0f} m/s.")
                if reg.get("size_min") is not None:
                    S.append(f"Its size is then {reg['size_min']:.3g} to {reg['size_max']:.3g} m.")
                S.append(f"Weighting every range and range rate evenly, 90 % of the speeds fall between {sp[0]:.0f} and {sp[2]:.0f} m/s, "
                         f"{reg['share_subsonic']:.0%} of them under the speed of sound.")
        from . import envelopes                        # the two readings against the class table, where each has power (section 61)
        S += envelopes.lengths_plain(self.body_lengths()) + envelopes.load_plain(kf.get("load_curve"))
        if S:
            S.insert(0, "The track still says something without the range or the field of view." if still else
                     "The track still says something without the range, the field of view or the camera's own speed.")
        return S

    # the event study's verdict in the paragraph (method section 51), after the sentence that dates the change
    BREAK_VERDICT = {"the camera's": "The background's motion changed by as much at that moment, so the change is the camera's.",
                     "partly the camera's": "The background's motion changed the same way at that moment, but not by the same "
                                            "amount, so only part of the change is the camera's.",
                     "not the camera's": "The background kept its motion through that moment, so the change is not the camera's.",
                     "undecidable": "A second either side of that moment does not show the background's motion clearly enough to "
                                    "say whether the change was the camera's."}

    def breaks_said(self):
        """The paragraph's sentences on a sudden change of velocity beyond the track's wander (`breaks`, method section 51):
        when it happened, with its interval, by how much, how rare it is on tracks with the same wander and no change, and
        whether the background changed with it (the camera's, not the camera's, partly, or can't tell) -- with any camera
        event inside the interval named. Nothing where no such change was found."""
        from .breaks import matched
        kf = self.stages.get("kinematics", {}).get("fields") or {}
        b = kf.get("breaks") or {}
        if not b.get("found"):
            return []
        a, z = b["interval_s"]
        fa, fz = b.get("frames_interval") or (None, None)
        when = (f"at {b['t_s']:.1f} s, to within a frame or two" if fa is not None and fz - fa <= 2 else
                f"at {b['t_s']:.1f} s, somewhere between {a:.1f} and {z:.1f} s")
        S = [f"Its velocity changed suddenly {when}, by about {b['dv_px_per_s']:.0f} pixels a second.",
             "Its path weaves slowly all along the track, but " + (
                 f"none of {b['draws']} tracks drawn with that weaving alone shows so large a change."
                 if b["p"] * (b["draws"] + 1) < 1.5 else
                 f"tracks drawn with that weaving alone show so large a change only {100 * b['p']:.1f} % of the time.")]
        sc = b.get("scene") or {}
        if sc.get("power"):
            S.append(self.BREAK_VERDICT[sc["verdict"]])
        elif sc:
            S.append(("The picture behind it held still on screen" if "held still on screen" in sc.get("why", "") and not self.moved_under() else
                      "The background's motion was not measured around that moment")
                     + ", so nothing here can say whether that change was the camera's.")
        from .camera import EVENT_NEAR                  # the camera stage's own "at the event": a date sharp to the frame is matched as its steps are
        ev = matched(b, (self.stages.get("camera", {}).get("fields") or {}).get("events"), near=EVENT_NEAR)
        if ev:
            S.append(f"The camera's own event at frame {ev[0]['frame']}, {ev[0]['what']}, falls inside that interval, so the change "
                     "is the camera's until shown otherwise.")
        return S

    def models_plain(self):
        """Which ways of moving the track keeps, as the paragraph's sentences (E22, `projective.models_plain`): the model
        confidence set of a straight line across the picture, a straight flight toward or away from the camera and a
        steady turn. Kept apart from `track_said` so that each can be reworded alone."""
        from .projective import models_plain
        return models_plain((self.stages.get("kinematics", {}).get("fields") or {}).get("models"))

    def bottom_line(self):
        """The reasoning under the conclusion, folded under the checklist: assembled from the stages, and deliberately
        hedged where it must be. Short sentences, one finding each, the trade's words and symbols left to the tables
        (sciencespeak, the standard since 2026-11-07).

        Read from the stages' fields, which are numbers; a case put together by hand with
        only `result` strings is still read, through `_num`. A rate is called the object's
        only where a stage measured the object: the look at the background that `run`
        takes without a track (`layers.glance`) is the scene's motion, and an earlier
        version of this paragraph printed it as "The object moves ..."."""
        L = []
        st = lambda name, part: self.stages.get(name, {}).get(part) or {}
        kin, kf = st("kinematics", "result"), st("kinematics", "fields")
        lf = st("layers", "fields")
        com = st("comotion", "result")
        integ = st("integrity", "result")
        RELATIVE = ("The camera stood still, as given, so that speed is the object's own, not partly the camera's."   # section 131
                    if self.still_holds() else "It is a relative speed: it already includes the camera's own motion.")

        if "track" in self.stages and not self.stages["track"]["result"]:
            L += ["No object was tracked, so nothing here measures one.", "What follows describes the video."]
        if self.stopped_in():
            L.append(f"**The measuring was stopped {self.stopped_in()}, so the steps after it did not run.** "
                     "Measure again to get the rest.")

        per = lf.get("px_per_s") or {}
        against = [(c, per[c]["median"]) for c in ("striated", "isotropic") if per.get(c)] if lf.get("tracked") else []
        v = kf.get("v_px_per_s", self._num(kin.get("v_px")))
        not_uniform = (not kf["uniform"]) if "uniform" in kf else str(kin.get("uniform_motion", "")).startswith("NO")
        still = self.behind_held_still()
        if lf.get("tracked") and self.against_blocks():   # against the background whole blocks of frames read (method 129)
            L.append(f"Against the background, the object moves about {self.rate()[0]:.0f} pixels a second, its typical speed over "
                     "each second inside the blocks of frames that read it.")
            L += self.held_still_said()
        elif still and (against or (lf.get("tracked") and per.get("all"))):   # no rate against a background that held still
            L.append(f"The object moves about {self.rate()[0]:.0f} pixels a second in the picture, its typical speed over each "
                     "second of the track.")
            L += self.held_still_said()
        elif against:
            L += [f"Against {self._background(c)}, the object moves about {r:.0f} pixels a second, its typical speed over each "
                  "second of the track." for c, r in against]
            if len(against) > 1:
                L.append("The two differ because the background is not one surface, so neither on its own is the object's speed.")
        elif lf.get("tracked") and per.get("all"):
            L += [f"Against the background's largest moving part, the object moves about {per['all']['median']:.0f} pixels a "
                  "second, its typical speed over each second.", "The two kinds of background texture could not be told apart."]
        elif v is not None and not not_uniform:
            band = kf.get("band") or {}
            L.append(f"The object moves about {v:.0f} pixels a second across the picture.")
            if band and not band["constant"]:
                L += [f"Along the track its speed ran from {band['v_min'][1]:.0f} to {band['v_max'][1]:.0f} pixels a second.",
                      f"The track's own scatter puts the speed's uncertainty at ±{band['band_err_px_per_s']:.0f} pixels a second."]
            elif band:
                L.append(f"Its speed held steady to within ±{band['band_err_px_per_s']:.0f} pixels a second.")
                cb = band.get("change_bound")
                if cb:
                    x = f"{cb['dv_max_px_per_s']:.{0 if cb['dv_max_px_per_s'] >= 10 else 1}f} pixels a second over the {cb['span_s']:.1f} s"
                    L.append(f"A steady change in its speed of more than {x} would have shown (95 % sure)." if cb["by"].startswith("a steady") else
                             f"Its speed along the track changed by less than {x} (95 % sure).")
        elif v is not None:
            band = kf.get("band") or {}
            if band and not band["constant"]:
                L += ["The object's speed across the picture changed.",
                      f"It went from {band['v_start'][1]:.0f} pixels a second at {band['v_start'][0]:.1f} s to {band['v_end'][1]:.0f} "
                      f"at {band['v_end'][0]:.1f} s, with the least {band['v_min'][1]:.0f} and the most {band['v_max'][1]:.0f}."]
                if band.get("v_path_px_per_s") is not None:
                    L.append(f"Along its path it averaged {pm(band['v_path_px_per_s'], band['v_path_err_px_per_s'])} pixels a second, "
                             f"and from start to finish {pm(band['v_mean_px_per_s'], band['v_mean_err_px_per_s'])}.")
                L += [f"Its velocity changed by {pm(band['dv_px_per_s'], band['dv_err_px_per_s'])} pixels a second, turning "
                      f"{band['turn_deg']:.0f}° in direction.",
                      f"A straight-line fit gives {v:.0f} pixels a second, but that is not a speed it held."]
            else:
                L.append(f"A straight-line fit to the track gives {v:.0f} pixels a second, but the motion is not uniform, so that "
                         "number does not describe it.")

        speed = kf.get("relative_speed_m_per_s", self._num(kin.get("speed_m_s")))
        missing = kf.get("missing", kin.get("missing"))
        bar, ref = kf.get("scale_bar_m_per_s"), st("scale", "fields").get("reference") or {}
        here = self.at_the_distance() if speed is not None else None
        limit = self.at_the_farthest() if speed is None else None
        bs = self.blocks_speeds()                    # the speeds against the background, where the blocks carry them (E26)
        if here is not None and here[1] is not None and here[2] is None:   # no angle: omega R is the least it can be
            L += [f"With the given scale and range, it moves {here[1]:.0f} m/s across the line of sight (Mach {here[1] / A_SOUND:.2f}).",
                  f"That is the least its speed {'against the background' if bs else 'as the camera held it'} can be, because its "
                  "motion toward or away from the camera is not measured.", "An angle or a range rate would give it.",
                  "The number carries the errors of the range and the scale given."]
            L += (["A rate read from whole blocks of frames has not yet been held against aircraft of known speed."] if bs else
                  ["With both well known, it came within 5 % of aircraft's known speeds half the time, and within 20 % "
                   "nine times in ten."])
            L.append(RELATIVE)
        elif speed is not None:
            L += [f"With the given scale and range, that is {(here[2] if bs and here and here[2] is not None else speed):.0f} m/s "
                  "relative to the camera" + (", against the background." if bs else "."), RELATIVE]
        if here is not None and max(here[1] or 0, here[2] or 0) >= A_SOUND:
            L += ["Faster than sound relative to the camera is not faster than sound through the air.",
                  "Two aircraft meeting head-on can pass the speed of sound between them."]
        elif limit is not None:                      # the conclusion's words as a limit: what it bounds, and what it does not
            _, k, p, how, *_ = self._scaled()
            R = kf["range_max_m"]
            firm = p and k and how not in SPOTS
            size = f"at most {_two(p * R / k):g} m across ({p:.0f} pixels: {how})" if firm else None
            if limit[1] is None:
                L.append("The camera kept it in view, so its speed is not measured here.")
                if firm:
                    L.append(f"At the farthest range given, it is {size}.")
            else:
                top, fast = (bs["top"], bs["fast"]) if bs else (kf["upper_bound_m_per_s"], kf.get("upper_bound_fastest_m_per_s"))
                L.append(f"With the given scale, and nothing farther than {_far(R, two=False)}, it moves at most "
                         f"{_two(top):,g} m/s across the line of sight"
                         + ((f" in its typical second, and {_two(fast):,g} m/s in its fastest." if bs else
                             f" on average along its path, and {_two(fast):,g} m/s at its fastest.") if fast else "."))
                if firm:
                    L.append(f"It is {size}.")
                L += ["Both fall with the range, so a nearer object is slower and smaller." if firm else
                      "That falls with the range, so a nearer object is slower.",
                      "That is an upper limit, and it leaves two things out.",
                      "Its motion toward or away from the camera is not measured.",
                      "And the rate is the one against the background, read from whole blocks of frames." if bs else
                      "And the rate is the one in the picture, against the line of sight as the camera held it.",
                      "If the camera was turning to hold the ground at that range, this is its speed over the ground only at that range.",
                      "A nearer object with the same rate has more of the camera's own speed across the line of sight in it, up to all of it."]
                if not firm and p and k:
                    L += [f"Its size has no limit here, because {p:.0f} pixels is {how}, not a measured width.",
                          "Its width in pixels (`--size-px`) would give one."]
        elif bar is not None:
            ratio = kf.get("range_ratio")
            said = f" ({ref['length_m']:g} m over {ref['px']:g} pixels)" if ref.get("length_m") and ref.get("px") else ""
            L.append(f"With the reference object of known size{said}, the object moves {bar:.0f} m/s across the line of sight"
                     + (f" at {ratio:g} times that reference's distance, as given." if ratio else " if it is as far away as that reference."))
            if not ratio:
                L += ["It would be slower if nearer, and faster if farther.", "No field of view or range is needed for this."]
            L.append(RELATIVE)
            if bar < A_SOUND:                         # the conclusion's "Subsonic motion": the bound, and what it leaves out
                L += ["That is an upper limit, as in the JAIS Technical Note.",
                      "Where the object is no farther away than " + (f"{ratio:g} times that reference's distance" if ratio else "that reference")
                      + f", it crosses the line of sight at no more than Mach {bar / A_SOUND:.2f}, under the speed of sound.",
                      "Its motion toward or away from the camera is not measured."]
        elif v is not None and (missing or kf.get("omega_rad_per_s") is not None):
            if kf.get("omega_rad_per_s") is not None:   # the headline's kinds of object: what they rest on
                p, how = self.extent()
                k, (r, against_) = st("scale", "fields").get("k_px_per_rad"), self.rate()
                sq, a = kf.get("square_per_px") or 1.0, st("scale", "fields").get("pixel_aspect") or 1.0
                om = r * sq / k if r is not None and k else kf["omega_rad_per_s"]
                if self.on_the_sky():                   # against the stars, on the sky (B4 29): the stage's own omega
                    om, against_ = kf["omega_rad_per_s"], "against the stars"
                w = f"{om:.2f}" if om >= 0.1 else f"{om:.2g}"          # a slow turn keeps two figures, not "0.00"
                L.append(f"With the scale, the object turns across the view at {_deg(om)} a second ({w} radians a second) "
                         f"{against_ or 'across the picture'}.")
                if self.on_the_sky():
                    L.append(f"At a distance of R meters, it would move at least {w} × R meters a second across the line "
                             "of sight.")
                elif self.behind_held_still() and not self.against_blocks():
                    L += [f"At a distance of R meters, it would move {w} × R meters a second across the line of sight, "
                          "relative to where the camera pointed.",
                          ("The background moved behind it and could not be followed from frame to frame, so its motion against the "
                           "background is not measured, and this is no floor on its speed." if self.moved_under() else
                           "The camera held a still picture, so its motion against the background is not measured, and this is "
                           "no floor on its speed.")]
                else:
                    L.append(f"At a distance of R meters, it would move at least {w} × R meters a second across the line "
                             "of sight, " + ("against the background." if self.against_blocks() and self.blocks_carry()[0] is not None
                                             else "as the camera held it."))
                L.append(f"Its size in the picture is not measured: the track was followed at a {p:.0f}-pixel spot, "
                         f"{SPOT_NOT_MEASURED}." if p and how == SPOT_DEFAULT else
                         f"It would be {p:.0f}/{k:.0f} × R meters across ({p:.0f} pixels: {how})." if p and k and a == 1.0 else
                         f"It would be {p / a:.0f}–{p:.0f}/{k:.0f} × R meters across ({p:.0f} pixels in the file: {how})." if p and k else
                         "Its size in the picture is not known.")
                L += ["The conclusion places each kind of object where its size would put it.",
                      "A distance from another source would say which, if any, it is."]
                if a != 1.0:                            # the stretch, where it came from, and the rate both ways (section 40)
                    fps = kf.get("fps") or (self.clip or {}).get("fps") or 1.0
                    L += [f"The picture's pixels are drawn {a:.4g} times wider than tall "
                          f"({st('scale', 'fields').get('pixel_aspect_from') or 'given'}).",
                          f"So the scale is read up the picture: {k * math.pi / 180:.1f} pixels a degree, and {k * a * math.pi / 180:.1f} across.",
                          f"The track's rate is {v / fps:.1f} pixels a frame in the file's own pixels, and "
                          f"{(kf.get('v_square_px_per_s') or v * sq) / fps:.1f} in square pixels along its own direction.",
                          "The scale turns that second number into an angle."]
            if missing:
                L += self._missing_said(missing)

        sky = self.stars_said()                      # the stars as the background, where `run` asked them (decision 7)
        if self.nothing_behind():                    # the hand-held guard (AM4): the path is the camera's and the object's
            L += ([NOTHING_FOLLOWED] + sky if sky else [NOTHING_BEHIND]) + [NOT_READ] + self.track_said(motion=False)
        else:
            L += sky
            L += self.track_said()
            L += self.models_plain()
            L += self.breaks_said()
        L += self.focus_said()                       # the camera's focus changing on it (AM6): nothing where it did not

        ff = st("flicker", "fields")
        beats = own_beats(ff)
        beat = next(iter(beats.values()), None)
        if len(beats) > 1:
            measured = max(len(ff.get("beat") or {}), len(beats))
            who = f"Its {measured}" if measured == len(beats) else f"{len(beats)} of its {measured}"
            L += [f"{who} members beat " + ", ".join(f"{b['hz']:.1f}" for b in beats.values()) + " times a second.",
                  "Each keeps its own rhythm, out of step with the others, where a rhythm of the video would beat them as one."]
        elif beat:
            L.append(f"Its brightness beats {beat['hz']:.1f} times a second"
                     + (f", and also {beat['double_hz']:.1f}, {_double_said(beat['hz'], beat['double_hz'])}" if beat.get("double_hz") else "")
                     + (f", in one stretch, frames {beat['first']}–{beat['last']}" if not beat.get("comes_back", True) else "") + ".")
            L.append(f"The whole picture shakes at that rate too, by {beat['shaken']['px']:.2g} pixels, so the beat may be the camera's."
                     if beat.get("shaken") else "That rhythm is the object's own, not the video's.")
        flame = [b for b in beats.values() if any(d.get("source") in FLAMES for d in b.get("lookalike") or [])]
        if flame:                                            # flicker's item 11: a flame is a look-alike the beat cannot clear
            L.append(self.flame_said(flame, len(beats) > 1, st("groups", "fields")))
        rotor = [(n, b["rotor"]) for n, b in beats.items() if (b.get("rotor") or {}).get("marked")]
        if rotor:                                            # flicker's item 14: a beat that reaches past the body
            L.append(self.rotor_said(rotor, len(beats) > 1))
        lights = [(n, k) for n, k in (ff.get("blink") or {}).items() if k.get("train") and not k.get("shared")]
        if lights:                                           # flicker's item 13: a light that flashes in a train
            L.append(self.blink_said(lights, len(ff.get("blink") or {}) > 1))
        L += self.beside_the_beat_said(ff, beats)            # two readings beside the beat (method section 59): they change no call

        tf = st("tether", "fields")
        if tf.get("fellow_member"):
            c = tf["fellow_member"]
            L.append(f"The {c['sign']} feature {c['r_over_size']:.1f} object widths away that moves with it is {c['member']} of "
                     "its group, not something tied to it.")
        if tf.get("companion"):
            c, sw = tf["companion"], tf.get("swing") or {}
            L.append(f"A {c['sign']} feature moves with it, {c['r_over_size']:.1f} object widths away and "
                     f"{c['direction_deg']:+.0f}° from straight down.")
            if c.get("followed_on") is not None and c["followed_on"] < 0.9:     # counted only where it is seen (0.5.2)
                L.append(f"It shows there on {100 * c['followed_on']:.0f}% of the frames.")
            if sw.get("swings"):
                L.append(f"It swings with a period of {sw['period_used_s']:.2f} s, like a pendulum {sw['line_length_m']:.2f} m long"
                         + (" (tentative: under two cycles)." if sw.get("tentative") else "."))
            elif sw.get("swings") is False and sw.get("period_refused_s"):      # a period the wander null refused (0.5.2)
                L.append("Its angle drifts back and forth, but no more regularly than a slow random drift would. "
                         "So no swing is claimed, and there is no length to read.")
            elif sw.get("swings") is False:
                L.append("It holds a steady angle, so there is no swing and no length to read.")
        L += hang_said(tf)

        if com.get("verdict"):
            rel = self._num(com.get("rel_D", 0)) or 0.0
            v_ = com["verdict"]
            L.append("No frame pair gave both its position and the motion of the texture round it." if v_ == "NO POWER" else
                     f"Against the texture just around it, the object moves {rel:.1f} of its own widths: "
                     + ("within its width, so it is carried with that texture." if v_ == "CARRIED" else
                        "through it, not locked to any feature of it." if v_ == "MOVES THROUGH" else
                        "more than nothing, but not clearly beyond the texture's own shear."))

        if integ.get("object_verdicts"):
            iv = integ["object_verdicts"]
            flagged = [k for k, v_ in iv.items() if v_ == "FLAG"]
            passed = [k for k, v_ in iv.items() if v_ == "PASS"]
            if flagged:
                L.append(f"**{len(flagged)} integrity check{'s flag' if len(flagged) != 1 else ' flags'} the object** as something "
                         f"laid over the picture: {', '.join(flagged)}.")
            elif passed:
                L.append(f"{len(passed)} of the {len(iv)} integrity checks could decide on this video, and "
                         f"{'it passes' if len(passed) == 1 else 'all pass'}: the object behaves like the rest of the camera's picture.")
        np_total = sum(len(s["no_power"]) for s in self.stages.values())
        if np_total:
            L += [f"{np_total} test{'s' if np_total != 1 else ''} could not decide on this video; "
                  f"{'they are' if np_total != 1 else 'it is'} listed under Measurements.",
                  "A test that cannot decide has not passed."]
        return " ".join(L) or "No stage produced a result."

    def checklist(self):
        """Each test the report rests on, as a question in plain words (CHECKS), its answer in a word (ANSWERS) and why
        in a line: [dict(key, test, answer, said, stage)], in a fixed order -- the video, the camera, the object's motion,
        its brightness, its company, whether it was added, whether a real speed follows, and the person's part. Read from
        the stages' fields, as the conclusion and the bottom line are, so a case file from before has one too, and the
        window's card reads the same rows. A test whose stage did not run has no row: the table says nothing it did not
        check. A test that could not decide answers "Can't tell" (the package's third rule) -- the camera's row wherever
        the picture behind the object held still on screen, which is the layers step's no-power and not a still camera
        -- and a bend or a change of speed on a camera that moved says so, since the picture's motion is then partly
        the camera's."""
        st = lambda name, part="fields": self.stages.get(name, {}).get(part) or {}
        npw = lambda name: next((w for _, w in (self.stages.get(name, {}).get("no_power") or [])), None)
        rows = []
        add = lambda key, stage, answer, said: rows.append(dict(key=key, test=CHECKS[key], answer=answer, said=said, stage=stage))
        # the beat row carries its kind too (`controls.KINDS`): what the labelled set weighs it by (`reasons`)
        beat_row = lambda kind, answer, said: (add("beat", "flicker", answer, said), rows[-1].update(kind=kind))

        # the video: what the survey found of its frames
        if "survey" in self.stages:
            sv = st("survey")
            rep = int(sv.get("repeated_frames") or 0)
            tr = sv.get("transients") or []
            n_tr = len(tr) if isinstance(tr, (list, tuple)) else int(tr or 0)
            found = ([f"{rep} repeated frame{'s' if rep != 1 else ''}"] if rep else []) + \
                    ([f"{n_tr} sudden change{'s' if n_tr != 1 else ''} of brightness"] if n_tr else [])
            add("video", "survey", YES if found else NO,
                " and ".join(found) + (": a step between two frames is not always a frame's worth of motion" if rep else "")
                if found else "every frame is new, and the brightness holds")

        # the camera: whether the background moved across the screen (the layers check, over about a second). A picture
        # that held still on screen is the step's own no-power, not a still camera: a camera following the object over a
        # sky with nothing to read and a camera held still over a slow scene both hold a match at zero, and the step
        # cannot tell them apart (`behind_held_still`; the first line's "as the camera held it"). So the row answers
        # "Can't tell" there, in the first line's words, and never "No": the step has no reading that says a scene was
        # read and held (0.4.1 answered "No" from the held-still share, on ten of the fourteen reference cases, where
        # its own first line said the camera's motion was not measured; 2026-11-02). The step's rule is its no-power
        # above half the pairs; the share is read too, for a case file written before that no-power had its words.
        hs = st("layers").get("held_still") or {}
        still = hs.get("still_again_share") if hs.get("share_of_pairs") is not None else None
        held = self.behind_held_still() or (still is not None and still > 0.5)
        # ... unless the step's blocks of frames read the background moving under a pattern fixed on the sensor
        # (`moved_under`, 2026-11-13): the camera's row then answers "Yes", as it does where the pairs read it moving,
        # and the row of the object's motion "Can't tell", in the words it has where a track crossed a moving background
        under = self.moved_under()
        camera_still, camera_moved = still is not None and still >= 0.9 and not under, still is not None and still <= 0.1
        # the hand-held guard (AM4, `nothing_behind`): a phone's or a consumer camera's clip with no motion of the background
        # to set the object's against answers "Can't tell" to both the camera's row and the object's motion, never a "Yes"
        # from blocks of frames that read it moving on part of the track only (clip A: 3 of 7), which the bottom line
        # would then contradict. Every other case is as it was.
        guard = self.nothing_behind()
        held_said = None                                # the camera row's words where the picture held still (decision 8, below)
        if still is not None:
            longer = hs.get("again_over_frames") or hs.get("over_frames")
            zooms = [z for z in (st("camera").get("zoom_steps") or []) if z.get("applied", True)]
            zoom = ("; the picture zoomed " + {1: "once", 2: "twice"}.get(len(zooms), f"{len(zooms)} times")) if zooms else ""
            tc = st("camera").get("template") or {}
            if tc.get("taken_out"):                      # the object's own picture and the scene round it (method section 120)
                zoom += f". The camera zoomed {tc['hi'] / tc['lo']:.1f} times: the object and the scene round it grew together"
            both = "a camera following it over an empty sky and a still camera over a slow scene both give"
            if held and not under:                    # the camera row's words, and the first line's (HELD_STILL_SAID)
                held_said = ("the picture behind it held still on screen" if camera_still else
                             f"the picture behind it held still on screen in {still:.0%} of the frame pairs")
            if under and guard:
                add("camera", "layers", CANT, f"the frame pairs found nothing behind the object to follow, and only {under['read']} of "
                                              f"{under['blocks']} blocks of frames read a motion (about {under['px_per_s']:.0f} pixels a "
                                              "second): on a phone's or a consumer camera's video, too little to say the camera moved" + zoom)
            elif under:
                add("camera", "layers", YES, (f"the background moved across the picture at about {under['px_per_s']:.0f} pixels a second, read from "
                                              "whole blocks of frames under a pattern fixed on the camera's sensor" if under["most"] else
                                              f"the background moved across the picture for at least part of the track: {under['read']} of "
                                              f"{under['blocks']} blocks of frames read it at about {under['px_per_s']:.0f} pixels a second, under a "
                                              "pattern fixed on the camera's sensor") + zoom)
            elif held and camera_still:
                add("camera", "layers", CANT, f"the picture behind the object held still on screen (in {still:.0%} of the frame pairs, even over "
                                              f"{longer} frames), which {both}, so whether the camera moved is not measured" + zoom)
            elif held:
                add("camera", "layers", CANT, f"the picture behind the object held still on screen in {still:.0%} of the frame pairs and moved across "
                                              f"it in the rest; {both} the held pairs, so how much the camera moved is not measured" + zoom)
            elif camera_moved:
                add("camera", "layers", YES, f"the background moved across the picture in {1 - still:.0%} of the frame pairs (over {longer} frames)" + zoom)
            else:
                add("camera", "layers", PARTLY, f"the picture held still in {still:.0%} of the frame pairs over {longer} frames, and moved in the rest" + zoom)
        elif "layers" in self.stages and npw("layers"):
            add("camera", "layers", CANT, "the background could not be followed: too little texture in it, or too few frames")
        if rows and rows[-1]["key"] == "camera" and self.still_camera():
            rows[-1]["said"] += self.still_clause()     # a person's word beside what the pixels say (section 131)

        # the object's motion
        rate, against = self.rate()
        kf = st("kinematics")
        by_stars = self.stars_row()                         # the stars as the background, where `run` asked them (decision 7)
        if by_stars:
            add("moves", "stars", *by_stars)
        elif rate is not None:
            if guard:                                       # the hand-held guard (AM4): no "Yes" for the camera's and its motion together
                add("moves", "layers" if against == self.AS_HELD else "kinematics", CANT,
                    f"about {rate:.0f} pixels a second across the picture, but nothing behind it could be measured against: that is "
                    "the camera's motion and the object's together")
            elif (against == "across the picture" and (camera_moved or under)) or (against == self.AS_HELD and under):
                add("moves", "kinematics", CANT, f"it moves about {rate:.0f} pixels a second across the picture, but so did the background, "
                                                 "and its rate against the background was not measured")
            elif held_said and against != "against the background" and round(rate):
                # the camera row's "Can't tell" for a picture that held still (a sensor holding its target, or a still
                # camera over a slow scene), and this row in its words: never a "Yes ... across the picture, which held
                # still" beside it (Jacob, 2026-11-22, the amateur handoff's decision 8; handoff-tune decision 5: PR169)
                add("moves", "layers" if against == self.AS_HELD else "kinematics", CANT,
                    f"about {rate:.0f} pixels a second across the picture, but {held_said}, so its motion against the "
                    "background is not measured")
            else:
                where = ("against the background, read from whole blocks of frames" if self.against_blocks() else
                         "against the background" if against == "against the background" else
                         "across the picture, which held still" if camera_still else "across the picture")
                add("moves", "layers" if against == "against the background" else "kinematics", YES if round(rate) else NO,
                    f"about {rate:.0f} pixels a second {where}" if round(rate) else f"under half a pixel a second {where}")
        band, pj, tn = kf.get("band") or {}, kf.get("projective") or {}, kf.get("turn") or {}
        if kf.get("fit"):
            if band.get("constant") is None:
                n = (kf.get("fit") or {}).get("n")
                add("straight", "kinematics", CANT, f"only {n} frames: too few to tell" if n else "too few frames to tell")
            else:
                bends, loops = bool(tn.get("turned")), tn.get("how") == "ellipse"
                path = ("it loops" if loops else "its path bends" if bends else "its path is a hair off straight" if tn.get("bent")
                        else "its path is straight" if tn else "")
                camera = (" (the camera moved, so some of this may be its motion)" if camera_moved else
                          " (in the picture: the camera's motion and the object's together)" if guard else "")
                if band["constant"] and not bends and not loops:
                    add("straight", "kinematics", YES, f"its speed held to within ±{band['band_err_px_per_s']:.0f} pixels a second"
                                                       + (f", and {path}" if path else ""))
                elif band["constant"]:
                    add("straight", "kinematics", NO, f"its speed held, but {path}"
                                                      + (f" (a turn of about {tn['r_turn_over_D']:,.0f} body widths)" if bends and not loops else "") + camera)
                else:
                    add("straight", "kinematics", NO, f"its speed ran from {band['v_min'][1]:.0f} to {band['v_max'][1]:.0f} pixels a second"
                                                      + (f", and {path}" if bends or loops else f", though {path}" if path else "") + camera)
        ta, tr = self.tau(), self.tau_reading()
        dep = pj.get("depth")
        unknown = (self.template() or {}).get("verdict") in ("not measured", "partly")
        if ta:
            t = ta["tau_s"]
            add("closing", ta.get("stage") or ("flicker" if ta.get("from") == "looming" else "kinematics"), YES,
                f"coming closer: its size grows along the track as a straight approach would; it would reach the camera's distance "
                f"about {abs(t):.1f} s after its last frame" if t > 0 else
                f"going away: its size shrinks along the track as a straight retreat would; it was at the camera's distance about "
                f"{abs(t):.1f} s before its last frame")
        elif unknown:                                   # its picture grew, by a zoom or an approach not told apart (section
            add("closing", "camera", CANT, tr["said"])  # 120): a path that spreads out from the middle is either one too
        elif pj.get("closing") is True and pj.get("fits"):
            add("closing", "kinematics", YES, f"its path fits a straight approach: it would reach the camera's distance about {abs(pj['T']):.1f} s "
                                              "after its last frame" if pj["T"] > 0 else
                                              f"its path fits a straight retreat: it was at the camera's distance about {abs(pj['T']):.1f} s before its first frame")
        elif dep and pj.get("closing") is False and pj.get("fits"):
            add("closing", "kinematics", NO, f"not by more than {pct(dep['rate_max_per_s'])} of its distance a second, if it flew straight at a steady "
                                             "speed, which its track fits")
        elif self.focus_runs() and tr:                  # its size changed with the lens (AM6): no approach is read from it
            add("closing", "camera", CANT, "its image swelled and shrank back, most likely as the camera's focus changed, so its "
                                           "size says nothing of an approach or a retreat")
        elif tr and tr.get("said"):                     # a box followed by its own picture (method section 120)
            add("closing", "camera", CANT, tr["said"])
        elif tr and tr.get("why"):
            why = tr["why"]
            add("closing", "flicker", CANT, "its size held along the track, so no approach or retreat shows in it" if why.startswith("its size held") else
                                            "its size could not be read on enough frames to say" if "was read on" in why else
                                            "it is too small in the picture for its size to say" if "its size is its blur's" in why else
                                            "its size changed too little along the track to say" if "a fit needs" in why else plainer(why))
        elif pj:
            add("closing", "kinematics", CANT, f"its path fits a straight line at a steady speed only roughly (to {trend_px(pj)} pixels), so "
                                               "its approach cannot be read from it" if pj.get("fits") is False else
                                               "its path does not fit a straight line at a steady speed, so its approach cannot be read from it")

        # its brightness: the beat, what else could beat so, and a train of flashes
        ff = st("flicker")
        if "flicker" in self.stages:
            beats = own_beats(ff)
            in_band = lambda b: WINGBEAT_HZ[0] <= b["hz"] <= WINGBEAT_HZ[1]
            loud = lambda b: b.get("amplitude") is None or b["amplitude"] >= BIRD_FLOOR
            winged = [b for b in beats.values() if in_band(b) and loud(b) and not b.get("shaken") and b.get("comes_back", True)]
            beat = next(iter(winged), None) or next(iter(beats.values()), None)
            own = []                                     # the beats the look-alike row is about: said to be the object's own
            if len(beats) > 1 and len(winged) > 1:
                hz = sorted(b["hz"] for b in winged)
                measured = max(len(ff.get("beat") or {}), len(beats))
                beat_row("named", YES, f"{len(winged)} of its {measured} members each beat at {hz[0]:.1f}–{hz[-1]:.1f} times a second, "
                                            "each its own rhythm and out of step with the others")
                own = winged
            elif beat and beat.get("shaken"):
                beat_row("shaken", CANT, f"it beats at {beat['hz']:.1f} times a second, but the whole picture shakes at that rate too, "
                                             "so the camera may make it")
            elif beat and beat.get("comes_back", True) and in_band(beat) and loud(beat):
                beat_row("named", YES, f"{beat['hz']:.1f} times a second, the rate of a wingbeat: its own rhythm, not the video's")
                own = [beat]
            elif beat and in_band(beat) and not beat.get("comes_back", True):
                beat_row("once", PARTLY, f"{beat['hz']:.1f} times a second in one stretch only, frames {beat['first']}–{beat['last']}, "
                                               "and not along the rest of its track")
                own = [beat]
            elif beat and in_band(beat):
                beat_row("faint", PARTLY, f"{beat['hz']:.1f} times a second, but by only {beat['amplitude']:.0%} of its brightness, under the "
                                          f"{100 * BIRD_FLOOR:g}% that about {floor_said()} known aircraft, drones and helicopters reach")
                own = [beat]
            elif beat:
                beat_row("band", NO, f"it beats at {beat['hz']:.1f} times a second, {'slower' if beat['hz'] < WINGBEAT_HZ[0] else 'faster'} "
                                           f"than a wingbeat ({WINGBEAT_HZ[0]:g}–{WINGBEAT_HZ[1]:g} a second)")
            elif ff.get("beats") is None and (npw("flicker") or ff.get("beat")):
                # the stage refused (its NO POWER: the background beats with it, the codec's line, members in step): a peak it
                # measured on the way is not a "No" (the package's third rule; before 2026-11-07 it read "No" wherever a peak
                # had been measured: 2 of the labelled set's 432 tracks under the stage's rule, 5 under the paper's)
                beat_row("refused", CANT, plainer(npw("flicker")) if npw("flicker") else "the test could not decide on this video")
            elif ff.get("beats") is False or (ff.get("beat") and not beats):
                need = self.beat_power()
                # the band the test covered, where the stage recorded it, and why where it stops short of the frame
                # rate's (`beat_band`; 2026-11-17): a "No" over 1.5-5 Hz is not a "No" over a wingbeat's 2-25
                within, why = self.beat_band()
                if need is not None and need > BIRD_FLOOR:   # a "No" only where a bird's beat would have shown (`beat_power`)
                    beat_row("deaf", CANT, f"no rhythm of its own{within} stands out, but this track is too noisy to show a bird's: a beat "
                                                 f"would need {need:.0%} of its brightness to be found three times in four, and a bird is "
                                                 f"named from {100 * BIRD_FLOOR:g}%{why}")
                else:
                    beat_row("none", NO, f"no rhythm of its own{within} stands out above the background beside it{why}")
            elif npw("flicker"):
                beat_row("refused", CANT, plainer(npw("flicker")))
            if own:
                flame = any(d.get("source") in FLAMES for b in own for d in b.get("lookalike") or [])
                rotor = any((b.get("rotor") or {}).get("marked") for b in own)
                add("lookalike", "flicker", YES, "a tumbling body or a blinking light would beat too"
                    + ("; a sky lantern's flame puffs at this rate as well" if flame else "")
                    + ("; the beat reaches past its body, as a rotor's does" if rotor else "") + ": nothing here tells them apart")
            blinks = ff.get("blink") or {}
            if blinks:
                trains = [k for k in blinks.values() if k.get("train") and not k.get("shared")]
                if trains:
                    k = trains[0]
                    add("flash", "flicker", YES, f"{k['flashes']} flashes at {k['per_minute']:.0f} a minute"
                        + (", the rate of an aircraft's anti-collision light" if k.get("rule") == "anti-collision" else
                           ", within what two overlapping anti-collision lights may flash at" if k.get("rule") == "overlap" else "")
                        + "; a glint off something that turns flashes too")
                else:
                    add("flash", "flicker", NO, "no regular train of flashes")

        # its company: a group, a thing tied to it, the texture round it
        gf = st("groups")
        if gf.get("several") is not None:
            if gf["several"]:
                n = gf.get("members_followed") or gf.get("member_tracks")
                add("single", "groups", NO, (f"{n} objects move together" if n else "several objects move together")
                    + self.group_row_said(gf))
            else:
                add("single", "groups", YES, "one point on most frames; nothing moves with it as a group")
        tt = st("tether")
        hg = tt.get("hang") or {}                           # "does something hang under it?" (IDEAS.md H5): absent before it
        hl = hg.get("line") or {}
        if tt.get("fellow_member"):
            c = tt["fellow_member"]
            add("with", "tether", YES, f"a {c['sign']} feature {c['r_over_size']:.1f} object widths away: a fellow member of its group, not something tied to it")
        elif tt.get("companion"):
            c, sw = tt["companion"], tt.get("swing") or {}
            period = sw.get("period_used_s") or sw.get("period_s")
            of_it = hg.get("of") == "companion"
            add("with", "tether", YES, f"a {c['sign']} feature {c['r_over_size']:.1f} object widths away "
                + (f"hangs on a line {'over' if hl.get('above') else 'under'} it, {_near_vertical(hl)}" if of_it and hg.get("outcome") == "hangs" else
                   "moves with it, beside it and not under it" if of_it and hg.get("outcome") == "beside it" else "moves with it")
                + (f", swinging with a period of {period:.1f} s like a pendulum {sw['line_length_m']:.2f} m long"
                   + (" (tentative: under two cycles)" if sw.get("tentative") else "") if sw.get("swings") and period and sw.get("line_length_m") else
                   ", with no regular swing" if sw.get("swings") is False and sw.get("period_refused_s") else
                   ", at a steady angle (no swing)" if sw.get("swings") is False else "")
                + ("; whether it hangs under it cannot be said" if of_it and hg.get("outcome") == "cannot say" else ""))
        elif hg.get("of") == "line at the object" and hg.get("outcome") == "hangs":
            add("with", "tether", YES, f"a line starts at the object and points {'up' if hl.get('above') else 'down'} the picture, "
                                       f"{_near_vertical(hl, False)}: something hangs {'over' if hl.get('above') else 'under'} it")
        elif hg.get("outcome") == "cannot say" and hg.get("cannot") == "roll":   # nothing found on a picture that turned
            add("with", "tether", CANT, f"the picture itself turned by about {(tt.get('scene') or {}).get('roll_deg') or 0:.0f}° over "
                                        "these frames, so what hangs under the object would not have shown")
        elif tt.get("finding") and tt.get("searched_px") and tt.get("hang"):   # the ring, and since H5 the object's own picture
            near, far = tt["searched_px"]
            add("with", "tether", NO, f"nothing between {near:.0f} and {far:.0f} pixels from it keeps step with it, and "
                                      + ("no line points down the picture from the object" if (tt.get("at_object") or {}).get("strength") is not None
                                         else "closer in could not be searched"))
        elif tt.get("finding") and tt.get("searched_px"):   # said of the ring that was searched (0.5.2; PR28's stem starts at the object)
            near, far = tt["searched_px"]
            add("with", "tether", NO, f"nothing between {near:.0f} and {far:.0f} pixels from it keeps step with it; closer in was not searched")
        elif tt.get("finding"):
            add("with", "tether", NO, f"nothing within {tt.get('r_max') or 40:.0f} object widths keeps step with it")
        elif "tether" in self.stages and npw("tether"):
            add("with", "tether", CANT, "too few frames of the track to look" if "frames" in npw("tether") else plainer(npw("tether")))
        com = st("comotion", "result")
        if com.get("verdict"):
            v, rel = com["verdict"], self._num(com.get("rel_D", 0)) or 0.0
            if v == "NO POWER":
                add("through", "comotion", CANT, "no frame pair gave both its position and the motion of the texture round it")
            else:
                add("through", "comotion", YES if v == "MOVES THROUGH" else NO if v == "CARRIED" else CANT,
                    f"it moves {rel:.1f} of its own widths relative to the texture round it"
                    + (": within its own width, so carried with it" if v == "CARRIED" else
                       ": through it, not locked to any feature of it" if v == "MOVES THROUGH" else
                       ": more than nothing, but not clearly beyond the texture's own shear"))

        # whether it was added: the integrity tests on the object
        iv = st("integrity", "result").get("object_verdicts") or {}
        if iv:
            flagged = [k for k, v in iv.items() if v == "FLAG"]
            passed = [k for k, v in iv.items() if v == "PASS"]
            untried = "; no check has been tested on a real insert"    # the validation's own limit (method section 2)
            if flagged:
                add("added", "integrity", INCONSISTENT, f"{len(flagged)} of the {len(iv)} checks say it behaves like something laid over the "
                                                        "picture: " + ", ".join(flagged) + untried
                    + (", and the layer order's has flagged a line of birds" if any(k.startswith("layer order") for k in flagged) else ""))
            elif passed:
                add("added", "integrity", CONSISTENT, f"{len(passed)} of the {len(iv)} checks could decide on this video, and "
                                                      f"{'it passes' if len(passed) == 1 else 'all pass'}; the rest could not" + untried)
            else:
                add("added", "integrity", CANT, f"none of the {len(iv)} checks could decide on this video")

        # a real speed: what the four unknowns allow
        if kf.get("fit") or rate is not None:
            speed, lb, bar = kf.get("relative_speed_m_per_s"), kf.get("lower_bound_m_per_s"), kf.get("scale_bar_m_per_s")
            top, om, R = kf.get("upper_bound_m_per_s"), kf.get("omega_rad_per_s"), kf.get("range_m")
            bs = self.blocks_speeds()               # against the background, where the blocks carry it (E26; method 146)
            if bs:
                speed = None if speed is None else bs["full"] if bs["full"] is not None else bs["least"]
                lb, top, om = bs["least"], bs["top"], bs["omega"]
            ledger = {r["symbol"]: r for r in self.ledger()}
            guess = " (the field of view is a guess, so this is too)" if (ledger.get("k") or {}).get("status") == "assumed" else ""
            (p, how), k = self.extent(), st("scale").get("k_px_per_rad")
            size = f", and about {p * R / k:.1f} m across" if speed is not None and p and k and R and how != SPOT_DEFAULT else ""
            if speed is not None:
                add("real", "kinematics", YES, f"about {speed:.0f} m/s relative to the camera, with the distance and the scale given" + size + guess)
            elif lb is not None:
                add("real", "kinematics", PARTLY, f"at least {lb:.0f} m/s across the line of sight at the given distance; its motion toward or "
                                                  "away from the camera is not measured" + guess)
            elif bar is not None:
                ratio = kf.get("range_ratio")
                add("real", "kinematics", PARTLY, f"about {bar:.0f} m/s across the line of sight, at {ratio:g} times the distance of the thing of "
                                                  "known size (as given)" if ratio else
                                                  f"at most about {bar:.0f} m/s across the line of sight, if it is no farther away than the thing of known size")
            elif top is not None and kf.get("range_max_m"):
                add("real", "kinematics", PARTLY, f"at most {_two(top):,g} m/s across the line of sight, with nothing beyond "
                                                  f"{_far(kf['range_max_m'], two=False)}" + guess)
            elif om is not None and self.on_the_sky():   # the stars give its rate across the sky (B4 29)
                add("real", "kinematics", PARTLY, f"the stars give how fast it crosses the sky, about {_sky_deg(om)} a second; "
                                                  "the distance to it would give the rest" + guess)
            elif om is not None:
                add("real", "kinematics", PARTLY, "the field of view gives how fast it crosses the view, about "
                                                  + (f"{_deg(om)} a second against the background" if bs else f"{_deg(om)} a second")
                                                  + "; the distance to it would give the rest" + guess)
            else:
                need = [w for sym, w in (("k", "the camera's field of view"), ("R", "the distance to the object"))
                        if (ledger.get(sym) or {}).get("status", "missing") in ("missing", "bounded")]
                add("real", "kinematics", NO, "it needs " + " and ".join(need) if need else "the scale and the distance are not known")

        # the person's part: who chose the object, and whether the track was checked
        if "track" in self.stages and self.stages["track"]["result"]:
            d = self.identified_by
            if d:
                hows = list(d["not_by_hand"].values())
                agents = [h for h in hows if h.startswith("agent:")]
                proposed = [h for h in hows if h.startswith("proposed")]
                typed = [h for h in hows if h.startswith("typed:")]
                who = ("an AI agent placed the marks, not a person looking at the frames" if len(agents) == len(hows) else
                       "a person typed the positions as numbers, rather than placing the marks on the frames" if len(typed) == len(hows) else
                       "the computer suggested which spot is the object, and the suggestion was taken" if len(proposed) == len(hows) else
                       "the marks were snapped to what the computer found, not placed by hand" if not agents and not proposed else
                       "an AI agent or the computer placed the marks, not a hand")
                add("chosen", "track", NO, who + "; every measurement of the object rests on that choice")
            else:
                # said only as far as it is known (2026-11-07): marks placed by hand, or a track file that says it was linked
                # from them, are a person's choice; a track file that says nothing of who made it is not -- before, 29 of the
                # 31 reference objects, each measured on a paper's track given with --track, answered "a person placed the
                # marks on the frames by hand", which nothing the run read had said
                by, made = self.placed()
                if by == "hand":
                    add("chosen", "track", YES, made)
                elif by == "not by hand":
                    add("chosen", "track", NO, made + "; every measurement of the object rests on that choice")
                else:
                    add("chosen", "track", CANT, made)
        vf = st("verify")
        if "verify" in self.stages and "reviewed" in vf:
            # how it was looked at is in the stage's result, "yes (how)": what was looked at, and when, said (2026-11-07)
            how = (re.match(r"yes \((.*)\)$", str(st("verify", "result").get("reviewed") or "")) or [None, ""])[1]
            add("checked", "verify", YES if vf["reviewed"] else NOT_YET,
                "until then, every number about the object is not yet sure: look at the track sheet" if not vf["reviewed"] else
                # what was checked, as it was (2026-11-07): `run --i-looked` is said before this run draws its sheet
                "a person said with --i-looked, before this run drew its track sheet, that they had looked at the sheet: "
                "the look was at an earlier run's sheet, not this one" if how == "--i-looked" else
                "the track sheet was looked at when it was shown, before anything was measured, and the ring is on the object "
                "in every frame" if how == "asked with the sheet on the screen" else
                "the track sheet was looked at after the report was written, and the ring is on the object in every frame"
                if how.startswith("looked at afterwards") else
                "the track sheet was looked at, and the ring is on the object in every frame")
        return rows

    def placed(self):
        """(who, the row's words): who or what placed the points the object's track came from, as far as the case records
        it -- "hand" (marks placed by hand, or a track file that says it was linked from them), "not by hand" (a track file
        that says its marks were not a hand's, or an agent's), or None where nothing says. Marks that were not a hand's are
        `identified_by`'s, read before this. A case from before 2026-11-07 records nothing of a track file, and is read
        from the command that measured it: `run --marks` with every mark a hand's is a person's choice; `run --track` alone
        is not known."""
        tf = (self.stages.get("track") or {}).get("fields") or {}
        by = tf.get("placed_by")
        name = Path(str(tf.get("source") or "the track file")).name
        if by is None and "placed_by" not in tf:                 # a case from before: its run command says what it was given
            run = next((c for c in self.commands if c.startswith("mcdonald run ")), "")
            by = "hand" if " --marks " in f"{run} " else None
        if by == "hand":
            linked = tf.get("placed_said") == "linked"
            return by, ("a person placed marks on the object by hand, and the computer linked the track between them" if linked else
                        "a person placed the marks on the frames by hand")
        if by == "not by hand":
            why = tf.get("placed_said") or ""
            return by, (f"the track file says its points were not placed by a hand on the frames ({why})" if why else
                        "the track file says its points were not placed by a hand on the frames")
        return None, f"the track was read from a file, {name}, that does not say who or what placed its points"

    def beat_band(self):
        """The band the flicker stage looked for a rhythm in, for the checklist's beat row where it found none, in the
        row's words: (" between 1.5 and 12.0 times a second", why). `why` is "" unless the band stops short of the frame
        rate's, where it is the sentences that say so and what makes it (`flicker.listened_why`), after a full stop and
        with none at their end, as a row's line has none. ("", "") where the stage did not record the band
        (`flicker.listened_in`: a case from before 2026-10-29, or a hand-made one): the row is then as it was."""
        from .flicker import listened_in, listened_why
        b = listened_in(self.stages.get("flicker", {}).get("fields") or {})
        if b is None:
            return "", ""
        why = listened_why(b, who="the test", plain=True)
        return f" between {b['lo']:g} and {b['top']:.1f} times a second", f". {why[:-1]}" if why else ""

    def beat_power(self):
        """The faintest beat the flicker stage could have found on this track, as a share of the object's brightness: the
        closed form's amplitude for a beat to be found three times in four in the track's own noise, with the background's
        own flicker (`flicker.analytic`'s `with_floor`; its white-noise term where there is no background), the least over
        the objects measured. None where the stage recorded none.

        The beat row answers "No" only where this is at most BIRD_FLOOR -- where a beat strong enough to name a bird would
        have been found -- and "Can't tell" above it (2026-11-07). The rule is the stage's own power at the floor the report
        already names a bird from; nothing in it was chosen on the outcome. Measured on the labelled infrared set (432
        tracks; the reasons notes of session 18): the old "No" put 31 bird and 17 other tracks that could not have shown a
        bird's beat beside 42 and 246 that could; such a "No" was 4.5 times as common on birds (by clip 2.6-8.2; 22 of 293
        clips whose every track said No, 45 % of them birds against 22 % of all clips: the diagnostic survey's FX4), so it
        pointed toward a bird, where the "No" left (0.42, 0.31-0.55) points away. The amplitude follows the object's own
        residual after one sinusoid, so a real beat that wanders raises it (x1.5-3 when planted; the survey's claim 4): a
        track it calls too noisy may hold a beat the tests did not keep -- "Can't tell" either way."""
        an = (self.stages.get("flicker", {}).get("fields") or {}).get("analytic") or {}
        got = [a.get("with_floor") if a.get("with_floor") is not None else a.get("amplitude") for a in an.values() if a]
        got = [float(v) for v in got if v is not None]
        return min(got) if got else None

    # ---- what the conclusion rests on, and how sure it is (E7, S17; session 18, 2026-11-07) ------------------------------
    # The beat row's lead sentence, by its kind (`controls.KINDS`): what the reason says before its weight
    BEAT_LEAD = {
        "named": "Its brightness beats at a wingbeat's rate along its track, strongly enough to name a bird.",
        "faint": "Its brightness beats at a wingbeat's rate, but too faintly to name a bird.",
        "once": "Its brightness beats at a wingbeat's rate in one stretch only.",
        "none": "No rhythm of its own stands out, on a track that could have shown a bird's.",
        "deaf": "No rhythm of its own stands out, but the track is too noisy to show a bird's.",
        "band": "It has a rhythm of its own, but not at a wingbeat's rate.",
        "refused": "The test of its beat could not decide on this video.",
        "shaken": "Its brightness beats, but the whole picture shakes at the same rate.",
    }
    ONE_CURVE = "The tests of the beat all read one brightness curve, so they count once here."
    UNDECIDED = ("deaf", "refused", "shaken")   # a test that could not decide carries no weight, whatever the set's mix gives it

    def reasons(self):
        """What the conclusion rests on, heaviest first: at most four, in plain words under the conclusion (the ideas bank's
        E7; the rule a US lender follows when it declines, Regulation B's "principal reasons", at most four in practice).
        [dict(key, said, weight, lr, lo, hi, premise)]: `weight` is "for a bird" or "against a bird" where the labelled set
        weighs it (`controls.weigh`: how many times as common on birds as on the rest, with its interval), "bound" where it
        follows by arithmetic from what was given (a speed from a scale and a distance), and "none" where nothing weighs it
        -- no control population, too few tracks, or a test that could not decide. The reason the label stands on comes
        first (`premise`); then the weighed ones, by the weight that survives their interval (|ln| of its end nearer 1);
        then the rest in the checklist's order. The beat counts once, whatever its tests: they read one curve and pass
        together (`controls`). Read from the checklist, so a case file from before has reasons too. Empty where the report
        draws no conclusion."""
        from . import controls
        label, _ = self.conclusion()
        if label.startswith("No conclusion"):
            return []
        rows = {r["key"]: r for r in self.checklist()}
        rule = (self.stages.get("flicker", {}).get("fields") or {}).get("rule") or "stage"
        out = []
        speed_label = label in (SUBSONIC, SUPERSONIC, ANGLE_NEEDED, INDETERMINATE, "No physical conclusion", "Conclusion", "Tentative conclusion")
        b = rows.get("beat")
        if b and b.get("kind"):
            w = controls.weigh(b["kind"], rule, BIRD_FLOOR)
            flock = b["kind"] == "named" and "members" in b["said"]
            lead = ("Its members each beat at a wingbeat's rate, out of step with one another." if flock else self.BEAT_LEAD[b["kind"]])
            if self.consumer():                      # AM5: the labelled set is thermal infrared from other cameras, not this
                weight, said = "none", OTHER_CAMERAS     # population (its numbers are kept; they are not a weight here)
            elif b["kind"] in self.UNDECIDED:
                weight, said = "none", (controls.said(w) if w["weight"] in ("none", "no power") else
                                        f"On {controls.SET}, such answers were about {controls._times(w['lr'])} times as common on "
                                        f"{'birds' if w['lr'] > 1 else controls.OTHERS} as on {controls.OTHERS if w['lr'] > 1 else 'birds'}, "
                                        "from the set's mix of faint objects rather than any beat. A test that could not decide is not "
                                        "evidence, so it carries no weight here.")
            else:
                weight = {"for": "for a bird", "against": "against a bird"}.get(w["weight"], "none")
                said = w["said"]
            fin = lambda x: None if x is None or math.isinf(x) or math.isnan(x) else round(x, 3)    # JSON has no infinity
            out.append(dict(key="beat", premise=label == BIRD, weight=weight, lr=fin(w["lr"]), lo=fin(w["lo"]), hi=fin(w["hi"]),
                            said=" ".join([lead, said] + (["The labelled tracks are of single birds, so this is one member's weight."]
                                                          if flock else []) + [self.ONE_CURVE])))
        r = rows.get("real")
        if r and speed_label:
            said = (f"Its speed: {r['said']}. That follows by arithmetic from what was given, so it is as sure as those inputs; "
                    "no control population weighs it." if r["answer"] in (YES, PARTLY) else
                    f"No real speed: {r['said']}. Without them its motion is in pixels, and nothing here weighs it.")
            out.append(dict(key="real", premise=True, weight="bound" if r["answer"] in (YES, PARTLY) else "none",
                            lr=None, lo=None, hi=None, said=said))
        if label == BIRD and rows.get("lookalike"):
            out.append(dict(key="lookalike", premise=False, weight="none", lr=None, lo=None, hi=None,
                            said=f"Something else could beat like this: {rows['lookalike']['said'].replace(': nothing', '; nothing')}. No known population of tumbling "
                                 "bodies or blinking lights has been measured, so this carries no weight either way."))
        a = rows.get("added")
        if a and a["answer"] in (CONSISTENT, INCONSISTENT):
            out.append(dict(key="added", premise=False, weight="none", lr=None, lo=None, hi=None,
                            said=f"{'Consistent' if a['answer'] == CONSISTENT else 'Not consistent'} with the camera's own picture: "
                                 f"{a['said']}. No known inserts weigh these checks, so this carries no weight."))
        f = rows.get("flash")
        if f and f["answer"] == YES:
            out.append(dict(key="flash", premise=False, weight="none", lr=None, lo=None, hi=None,
                            said=f"It flashes in a regular train: {f['said']}. No population of lights has been measured yet, so this "
                                 "carries no weight."))

        def strength(x):
            end = x["lo"] if x["weight"] == "for a bird" else x["hi"] if x["weight"] == "against a bird" else None
            if end:                                  # the weight that survives the interval: its end nearer 1
                return abs(math.log(end))
            return -1.0
        out.sort(key=lambda x: (not x["premise"], -strength(x)))        # stable: the rest keep the checklist's order
        return out[:4]

    # GRADE's four levels (Guyatt et al. 2008; the GRADE working group's "certainty of evidence"), as a proposal: the names are
    # the maintainer's to choose (the ideas bank's F56: never A-D, which GEIPAN uses for identified-to-unexplained)
    GRADE_LEVELS = ("High", "Moderate", "Low", "Very low")
    SOUND_RANGE = (295.0, 343.0)      # the speed of sound from 11 km up (-56 C) to sea level (20 C): the line a label is drawn at

    def grade(self):
        """How sure the conclusion is, from four of GRADE's domains, each computed by the tool from the case and never
        given by the analyst (the ideas bank's S17): dict(level, downgrades, domains=[dict(domain, concern -- "none",
        "serious" or "very serious" --, why=[...])], said). It starts at the top level and goes down one for each serious
        concern, two for a very serious one. None where the report draws no conclusion.

        - **Risk of bias**: is the track on the object, the object the one a person chose, the picture the camera's? A
          concern each: nobody has said the track sheet was looked at; the object picked by an agent or the computer, or
          by nobody recorded (no concern once the sheet has been looked at, since a person then saw the choice); an
          integrity check not consistent with the camera's picture. Serious for one, very serious for two or more.
        - **Inconsistency**: readings that should agree, and do not -- a named beat the whole track's test does not find
          (only windows of it do); a flock where under half the members measured beat; integrity's checks that both pass
          and flag it.
        - **Indirectness**: is the evidence about a clip like this one? Where the conclusion is weighed on the labelled set
          (a bird named), the clip outside that population (`controls.inside`: the frame rate, a track under 150 frames,
          a flock); where it rests on a field of view, a field of view that is a guess.
        - **Imprecision**: does the band about what is claimed cross the line the label is drawn at? A named beat whose
          amplitude, less twice its own error (the closed form's sigma sqrt(3 / n)), falls under BIRD_FLOOR; a speed whose
          band, twice its own spread along the track, reaches the speed of sound anywhere from 11 km up to sea level.

        The thresholds are the report's own lines (BIRD_FLOOR, the speed of sound) and two standard errors; "under half the
        members" and "a track under 150 frames" (the labelled set's 17 non-bird tracks there, the diagnostic survey's DXC5)
        are judgement calls, flagged as such in the session's notes."""
        from . import controls
        label, _ = self.conclusion()
        if label.startswith("No conclusion"):
            return None
        rows = {r["key"]: r for r in self.checklist()}
        ff = (self.stages.get("flicker", {}).get("fields") or {})
        kf = (self.stages.get("kinematics", {}).get("fields") or {})
        domains = []
        # risk of bias
        why = []
        looked = (rows.get("checked") or {}).get("answer") == YES
        if "checked" in rows and not looked:
            why.append("nobody has said they looked at the track sheet")
        chosen = (rows.get("chosen") or {}).get("answer")
        if not looked and chosen == NO:
            why.append("the object was picked by an agent or the computer, not by a person")
        elif not looked and chosen == CANT:
            why.append("who picked the object is not recorded")
        if (rows.get("added") or {}).get("answer") == INCONSISTENT:
            why.append("an integrity check says it may have been added to the video")
        domains.append(dict(domain="risk of bias", why=why))
        # inconsistency
        why = []
        named = {n: x for n, x in bird_beats(ff).items() if not x.get("shaken")}
        if label == BIRD and named and all(x.get("whole_passes") is False for x in named.values()):
            why.append("its beat is found in stretches of the track, not over the whole of it")
        measured = len(ff.get("beat") or {})
        if label == BIRD and measured > 1 and len(named) < measured / 2:
            why.append(f"only {len(named)} of the {measured} members measured beat as a wingbeat")
        iv = ((self.stages.get("integrity", {}).get("result") or {}).get("object_verdicts") or {}).values()
        if "FLAG" in iv and "PASS" in iv:
            why.append("integrity's checks disagree: some pass it and some flag it")
        domains.append(dict(domain="inconsistency", why=why))
        # indirectness
        why = []
        if label == BIRD:
            fps = (self.clip or {}).get("fps") or kf.get("fps")
            frames = ((self.stages.get("track") or {}).get("fields") or {}).get("frames")
            why += controls.inside(fps=fps, frames=frames, flock=len(named) > 1)
            if self.consumer():                      # AM5: the set it is weighed on is not this kind of video
                why.append("the labelled tracks it is weighed on are thermal infrared video from other cameras, not a phone's or a "
                           "consumer camera's")
        elif label in (SUBSONIC, SUPERSONIC, ANGLE_NEEDED, INDETERMINATE):
            if any(r_["symbol"] == "k" and r_["status"] == "assumed" for r_ in self.ledger()):
                why.append("the field of view it rests on is a guess")
        domains.append(dict(domain="indirectness", why=why))
        # imprecision
        why = []
        if label == BIRD:
            an = ff.get("analytic") or {}
            for n, x in named.items():
                a = an.get(n) or {}
                if x.get("amplitude") is not None and a.get("sigma") and a.get("frames"):
                    se = a["sigma"] * math.sqrt(3.0 / a["frames"])
                    if x["amplitude"] - 2 * se < BIRD_FLOOR:
                        why.append(f"its beat, {x['amplitude']:.0%} of its brightness give or take {2 * se:.0%}, may be under the "
                                   f"{100 * BIRD_FLOOR:g}% a bird is named from")
                        break
        elif label in (SUBSONIC, SUPERSONIC):
            v = next((kf.get(k) for k in ("relative_speed_m_per_s", "scale_bar_m_per_s", "upper_bound_m_per_s", "lower_bound_m_per_s")
                      if kf.get(k) is not None), None)
            band = kf.get("band") or {}
            rel = (band.get("band_err_px_per_s") or 0.0) / kf["v_px_per_s"] if kf.get("v_px_per_s") else 0.0
            bs = self.blocks_speeds()               # the label's own speed where the blocks carry it (E26), and their spread
            if bs:
                ab = self.against_blocks()
                v = next((x for x in (bs["full"], bs["fast"] or bs["top"], bs["least"]) if x is not None), v)
                seconds = max(1.0, ab.get("windows", 1) / ((self.clip or {}).get("fps") or 30.0))   # one-second windows apart
                rel = 1.2533 * (ab["p84"] - ab["p16"]) / 2 / math.sqrt(seconds) / ab["median"]   # the median's standard error
            if v is not None and v * (1 - 2 * rel) <= self.SOUND_RANGE[1] and v * (1 + 2 * rel) >= self.SOUND_RANGE[0]:
                why.append(f"its speed, about {v:.0f} m/s, is within reach of the speed of sound, which is "
                           f"{self.SOUND_RANGE[0]:.0f} m/s high up and {self.SOUND_RANGE[1]:.0f} m/s at sea level")
        domains.append(dict(domain="imprecision", why=why))
        down = 0
        for d in domains:
            d["concern"] = "none" if not d["why"] else "very serious" if d["domain"] == "risk of bias" and len(d["why"]) > 1 else "serious"
            down += {"none": 0, "serious": 1, "very serious": 2}[d["concern"]]
        level = self.GRADE_LEVELS[min(down, len(self.GRADE_LEVELS) - 1)]
        said = f"How sure: {level.lower()}." + "".join(f" {self._sentence(d['why'])}" for d in domains if d["why"])
        return dict(level=level, downgrades=down, domains=domains, said=said)

    @staticmethod
    def _sentence(parts):
        """'a, b and c.' as one sentence, its first letter a capital."""
        s = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
        return s[:1].upper() + s[1:] + "."

    def screened(self):
        """The object's beat against the labelled tracks, in the words the discriminant plot rests on (`controls.screen`):
        "consistent with" the birds, the others "not screened out" or "screened out", with the counts. None where the
        object has no rhythm of its own at a wingbeat's rate."""
        from . import controls
        ff = (self.stages.get("flicker", {}).get("fields") or {})
        beats = [b for b in own_beats(ff).values() if WINGBEAT_HZ[0] <= b["hz"] <= WINGBEAT_HZ[1] and b.get("amplitude") is not None]
        if not beats:
            return None
        b = max(beats, key=lambda x: x["amplitude"])
        got = controls.screen(b["hz"], b["amplitude"], ff.get("rule") or "stage", BIRD_FLOOR)
        return got["said"] if got else None

    def _reasons(self):
        """Under the conclusion's sentence, before the checklist: how sure it is (`grade`), said where the label is said, and
        what it rests on, the heaviest first (`reasons`)."""
        g, rs = self.grade(), self.reasons()
        out = [f"*{g['said']}*", ""] if g else []
        if rs:
            out += ["What it rests on, the heaviest first:", ""] + [f"{i}. {r['said']}" for i, r in enumerate(rs, 1)] + [""]
        return out

    def _checklist(self):
        """The checklist as the report's table, under the conclusion's sentence, with the bottom line's paragraph folded
        under it (Jacob, 2026-11-01: the table "might be more useful ... than the long paragraph at the top"). A case
        with no row -- nothing ran -- has the paragraph as before."""
        rows = self.checklist()
        if not rows:
            return [self.bottom_line(), ""]
        cell = lambda s: str(s).replace("|", "\\|")
        return (["| What was checked | Answer | In short |", "|---|---|---|"]
                + [f"| {cell(r['test'])} | **{r['answer']}** | {cell(r['said'])} |" for r in rows]
                + ["", "<details><summary>The reasoning, in one paragraph</summary>", "", self.bottom_line(), "", "</details>", ""])

    def cell_rates(self):
        """How often each answer of this report that a known population can test was given on known objects in the
        object's own cell of size, contrast and frame rate (`cells.lookup`; ROADMAP 0.6 item 5, method sections
        140-141): dict(axes, cell, key, said, rows). Read from the stages' fields and the package's table, so a case
        file from before has them too; nothing here decides anything."""
        from . import cells
        return cells.lookup(self)

    def _rates(self):
        """The report's section for `cell_rates`: two sentences that place the object in its cell and say what the
        table counts, then each testable answer on two lines, one for each kind of known object, with how often they got
        that answer there. [] where there is nothing to place (no testable answer, or a reading of the cell missing)."""
        got = self.cell_rates()
        if not got or not got["rows"]:
            return []
        cell = lambda s: str(s).replace("|", "\\|")
        L = ["## How often known objects get these answers", "",
             f"This object is {got['said']}. Each answer below is set beside how often known objects of that size, "
             "contrast and frame rate got it. Each share is counted over videos, not objects, and the two numbers in "
             "brackets bound it at 95 % confidence.", "",
             "| Answer | Known objects of this size, contrast and frame rate | How often they got it |", "|---|---|---|"]
        for r in got["rows"]:
            for i, sd in enumerate(r["sides"]):
                L.append(f"| {cell(r['answer_said']) if i == 0 else ''} | {cell(sd['who'])} | {cell(sd['said'])} |")
        return L + [""]

    def markdown(self):
        """The report, most wanted first: the conclusion, or the lack of one (Jacob, 2026-10-07: at the top), the
        checklist of the tests with an answer each, the paragraph of reasoning folded under it (2026-11-01),
        the Technical Note's variables and what is missing, the two figures; then, folded, the measurements
        stage by stage (with the record, the notes and what had no power), where the marks came from, and
        the commands."""
        c = self.clip or {}
        L = [f"# {self.tag.upper()}: case report", ""]
        if c:
            L += [self.segment_said(), ""]
            L.append(f"`{self.video.split('/')[-1]}`, {c['width']}x{c['height']}, "
                     f"{c['fps_exact']} fps ({c['fps']:.3f}). Generated by mcdonald {__version__}.")
            L.append("")
            said = self.clock_said()
            if said:
                L += [said, ""]
        if c.get("planted"):                         # a video `mcdonald plant` wrote: said before anything measured on it
            from .plant import said as planted_said
            L += [f"> {planted_said(c['planted'])}", ""]
        if self.computed_on:
            L += [f"> {self.computed_on_said()}", ""]
        if self.older():
            L += [f"> {self.older_said()}", ""]
        from .stages import SHEET_PROVISIONAL        # the one note that qualifies every number: kept where it is seen
        if SHEET_PROVISIONAL in self.notes:
            L += [f"> {SHEET_PROVISIONAL}", ""]
        if self.copy_said():                         # a consumer camera's copy with no record: what to ask for (AM7)
            L += [f"> {self.copy_said()}", ""]
        if self.made_one:                            # several found objects, one on someone's say: on the report's face too
            said = made_one_said(self.made_one)
            L += ["> " + " ".join([f"**{said[0]}**"] + said[1:]), ""]
        label, head = self.conclusion()
        L += ["## Conclusion", "", f"**{label}.** {head}", ""]
        L += self._reasons()
        L += self._checklist()
        L += self._rates()
        L += self._summary()
        L += self._ledger()

        needs = [(n, x) for n, st in self.stages.items() for x in st["needs"]]
        L += ["## Missing quantities", ""]
        L += [f"- **{x}** ({n})" for n, x in needs] if needs else ["Nothing outstanding was identified."]
        L.append("")

        pics = [f for f in self.figures if Path(f).exists() or not Path(f).is_absolute()]
        if pics:
            L += ["## Figures", ""]
            for f in pics:
                L += [f"![{Path(f).stem}]({quote(Path(f).name)})", ""]
                said = next((c for end, c in FIGURE_CAPTIONS if Path(f).stem.endswith(end)), None)
                if said and Path(f).stem.endswith("_controls") and self.consumer():   # AM5: not this clip's population
                    said += (" The labelled tracks are thermal infrared video from other cameras, so this object's place among "
                             "them carries no weight.")
                if said:
                    L += [f"*{said}*", ""]
                if Path(f).stem.endswith("_controls") and self.screened():
                    L += [self.screened(), ""]

        L += ["## Measurements", "", "<details><summary>Stage by stage</summary>", ""]
        L += ["### the record", "", "- " + self._provenance()]
        if c:
            L.append(f"- Frame rate is the exact rational {c['fps_exact']}. Where that is not a "
                     "whole number, a rounded 30 drifts a frame every ~33 s.")
            if c.get("fps_note"):
                L.append(f"- The frame rate is not the header's: {c['fps_note']}.")
        L += [f"- {n}" for n in self.notes if n != SHEET_PROVISIONAL and not n.startswith(STOPPED_BEFORE)]
        L.append("")
        for name, st in self.stages.items():
            if not st["result"] and not st["no_power"]:
                continue
            L.append(f"### {name}")
            L.append("")
            for k, v in st["result"].items():
                if isinstance(v, dict):
                    L.append(f"- {k}: " + ", ".join(f"{a} = {b}" for a, b in v.items()))
                elif isinstance(v, list):
                    L.append(f"- {k}: " + ", ".join(str(x) for x in v))
                else:
                    L.append(f"- {k}: {v}")
            L += [f"- no power -- {t}: {w}" for t, w in st["no_power"]]
            L.append("")
            # the pictures the stage wrote, under it: they sit beside the report, so a name is a link any Markdown
            # viewer follows (the window's report page shows them at its width)
            for f in st.get("files") or []:
                if str(f).lower().endswith((".png", ".jpg", ".jpeg")):
                    L += [f"![{name}: {Path(f).name}]({quote(Path(f).name)})", ""]
        L += ["</details>", ""]

        L += self._marks_detail()
        L += ["## Reproduce on command line", "", "<details><summary>The commands</summary>", "", "```bash"]
        L += self.commands or ["# no commands recorded"]
        L += ["```", "", "</details>", ""]
        return "\n".join(L) + "\n"

    def json(self):
        return json.dumps(dict(tag=self.tag, video=self.video, record=self.record, identified_by=self.identified_by,
                               clip=self.clip, segment=self.segment, stages=self.stages, commands=self.commands, figures=self.figures,
                               notes=self.notes, started=self.started, measured_by=self.measured_by,
                               computed_on=self.computed_on, ledger=self.ledger(),
                               value_of_information=self.value_of_information(),
                               **({"made_one": self.made_one} if self.made_one else {}),      # no key in any other case's file
                               mcdonald=__version__, python=platform.python_version(),
                               ffmpeg=_ffmpeg_version()),
                          indent=1, default=plain)

    def write(self, prefix):
        open(f"{prefix}_case.md", "w", encoding="utf-8").write(self.markdown())
        open(f"{prefix}_case.json", "w", encoding="utf-8").write(self.json())
        print(f"wrote {prefix}_case.{{md,json}}", file=sys.stderr)
        return f"{prefix}_case.md"


def into_case(found, case_json, command=None):
    """`--case CASE_JSON` on a stage run on its own (`horizon`, `haze`, `focus`, `slew`): its measurement recorded in a
    case already measured, as if `run` had made it -- findings, what had no power, the command -- and the report written
    again, whose table of the four unknowns then carries the bound. Returns the report's path."""
    case = Case.load(case_json)
    found.into(case, command=command)
    return case.write(str(case_json)[:-len("_case.json")])


def case_option(ap):
    """The --case option the stages that need no `run` share."""
    ap.add_argument("--case", metavar="CASE_JSON", help="a case's _case.json: record this measurement in it and write its "
                    "report again (its table of the four unknowns carries what this finds)")


def command_line():
    """The command as it was typed, for a case's record: `cli` presents each tool its own name and tail."""
    import shlex
    return " ".join([sys.argv[0]] + [shlex.quote(a) for a in sys.argv[1:]])
