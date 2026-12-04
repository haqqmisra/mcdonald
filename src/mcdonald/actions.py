"""What the marking windows do, written down once.

Every action either window offers -- its keys, what a menu calls it, one line
of help -- is a row of `ACTIONS`. The Qt window's menus and shortcuts, its
Help -> Keys page, the matplotlib window's key handler and the epilog of
`mcdonald mark --help` are all made from these rows, so a key cannot be bound
in one place and described differently in another. Before this table the list
existed three times by hand, and the person at the window could read none of
them: they were in two docstrings and a `keyPressEvent`.

No toolkit is imported here. A window binds a row to something it can do by
the row's id (`handlers()` in each), and tests/test_gui.py presses every key
of every row at each window and checks that the row's handler ran, and only
that one.

Keys are spelled as Qt's portable key sequences are ("Ctrl+Shift+Z",
"Backspace", ","), since that is also what a menu shows; `mpl_key` gives the
name matplotlib reports for the same key. On macOS Qt reads "Ctrl" as the
command key and draws it as one, which is what a person there expects.
"""
import textwrap
from typing import NamedTuple

from .mark import CLASSES

MENUS = ["File", "Edit", "Mark", "View", "Go", "Track", "Measure", "Help"]


class Group(NamedTuple):
    """Rows that a list of keys shows as one line: the six classes, the four arrows."""
    keys: str
    help: str


class Action(NamedTuple):
    id: str                 # what a window's handlers are keyed by
    menu: str               # one of MENUS; "Edit>Nudge the mark" is a submenu
    text: str               # what the menu calls it
    keys: tuple             # the first is the one a menu shows
    help: str               # one line: the status bar under a menu, Help -> Keys, --help
    mpl: bool = False       # the matplotlib window has it too
    check: bool = False     # a state that is on or off, shown ticked
    sep: bool = False       # a separator above it in the menu
    group: Group = None


class Gesture(NamedTuple):
    """The mouse. Listed with the keys, bound by the windows themselves."""
    keys: str
    help: str
    mpl: bool = False


SNAP_PX = 12.0              # how far shift+click reaches for a spot; the window's, and the help's

# Everything below that a person reads is written in plain words (docs/history/handoff-ui.md, "The player,
# and plain words", has the vocabulary; tests/test_gui.py's drive_plain_words holds it): a video, not a clip; a spot the computer found, not a detector's candidate; a kind of
# mark, not a class. "frame", "mark", "track" and "link" are the four words of the trade that are
# kept, and Help -> Getting started says what each means before it uses them.
_WHAT = {"object": "the object", "object2": "a second object",
         "boresight": "the boresight, the cross that shows where the camera points",
         "north": "the north arrow, if the screen shows one",
         "reference": "an object whose true size you know",
         "horizon": "the horizon, the line between sky and ground"}
_CLASS = Group("1..%d" % len(CLASSES), "choose what your clicks mark: " + ", ".join(CLASSES).replace("object2", "object #2"))
_NUDGE = Group("Ctrl+arrows", "move this mark by 1 pixel; a mark you move this way counts as placed by hand")
_FINE = Group("Ctrl+Shift+arrows", "move it by a tenth of a pixel")
_ARROWS = (("left", "Left", -1, 0), ("right", "Right", 1, 0), ("up", "Up", 0, -1), ("down", "Down", 0, 1))
NUDGES = {f"nudge_{name}{'_fine' if fine else ''}": (dx * (0.1 if fine else 1.0), dy * (0.1 if fine else 1.0))
          for fine in (False, True) for name, _, dx, dy in _ARROWS}

ACTIONS = [
    # what the command line does with an argument or a flag, for someone who has no command line
    Action("open_clip", "File", "Open a video…", ("Ctrl+O",), "open another video: choose the file, then the segment of it to open"),
    Action("open_id", "File", "Open by catalog name…", ("Ctrl+Shift+O",),
           "open a video by its short name in a catalog, such as PR149 or PR144. A catalog is a list of videos that "
           "says which file each name stands for"),
    Action("whole_video", "File", "Another segment of this video…", (),
           "the whole of this video again, to choose another segment of it. Each segment keeps its own results, and those "
           "you opened before are listed there, with their reports"),
    Action("open_marks", "File", "Open marks…", (), "go on from marks you saved before: a file whose name ends in _marks.json"),
    Action("open_share", "File", "Open a shared file…", (),
           "open a file someone sent you (its name ends in .mcdonald): their results on a video, the stretches to look at, "
           "and their notes -- you go on from where they left off"),
    # Jacob, 2026-12-02: a recording made here, on board a flight, to test `mcdonald audio` (`mcdonald capture`; CP2)
    Action("record", "File", "Record a video or sound…", (),
           "record a camera, a microphone or both, to a file mcdonald measures. The sound is kept as the microphone "
           "gave it and each frame at the time it came, and a record beside the file says how it was made. Then open "
           "the recording, or measure its sound"),
    Action("share", "File", "Share for review…", (),
           "make one file to send someone: this video's results, the stretches to look at, and your note. The video "
           "itself is not in it; their mcdonald finds or downloads the same one"),
    # Jacob, 2026-12-03: the people who redact released videos would otherwise drag a black rectangle over a slide, and
    # a presentation's video export draws every frame again (docs/handoff-redact-gui.md; `mcdonald redact`)
    Action("redact", "File", "Redact this video…", (),
           "black out parts of the picture. Drag a box over each part, and a copy of the whole video is written with "
           "the boxes filled solid black. Nothing else changes: every other pixel, each frame's time, the sound. The "
           "copy is then checked against the original, and the card says what the check found"),
    Action("save", "File", "Save", ("S", "Ctrl+S"),
           "save your marks, the track, and a strip of small pictures that shows each mark on its frame, so you can check them",
           mpl=True, sep=True),
    Action("save_to", "File", "Save to a different folder…", ("Ctrl+Shift+S",),
           "choose the folder where everything for this video is saved, and save there"),
    # Jacob, 2026-11-22, after PR169: "a way to "clear" the memory of a specific case, if they want to start over"
    # (`mcdonald clear` on the command line; the quiet button on the one button's card)
    Action("start_over", "File", "Start this segment over…", (),
           "start over. The marks, tracks and reports saved for this segment are set aside, and the video is as it was "
           "when first opened. Nothing is deleted: the results go into a folder named earlier, inside the results "
           "folder. You are asked first, in the card on the right"),
    Action("quit", "File", "Save and quit", ("Q", "Ctrl+Q"), "save and close the window", mpl=True, sep=True),

    Action("undo", "Edit", "Undo", ("Ctrl+Z",), "undo your last change to the marks"),
    Action("redo", "Edit", "Redo", ("Ctrl+Shift+Z", "Ctrl+Y"), "do again what you just undid"),
    Action("delete", "Edit", "Delete this mark", ("Backspace", "Delete"), "delete the mark of this kind on this frame",
           mpl=True, sep=True),
    *(Action(f"nudge_{name}{'_fine' if fine else ''}", "Edit>Move the mark a little",
             f"{name.capitalize()} {'0.1' if fine else '1'} pixel", (("Ctrl+Shift+" if fine else "Ctrl+") + key,),
             "", sep=fine and name == "left", group=_FINE if fine else _NUDGE)
      for fine in (False, True) for name, key, _, _ in _ARROWS),
    # Edit -> Preferences, as Adobe's programs on Windows and most on Linux have it (Jacob, 2026-10-15); on a Mac, Qt
    # moves it to mcDonald -> Settings, with the command key and the comma, where a Mac's own programs keep it
    Action("preferences", "Edit", "Preferences…", ("Ctrl+,",),
           "where videos, their frames and results are saved, how many of this computer's CPU cores the measuring "
           "may use, where the sound plays, and which graphics card; remembered for next time", sep=True),

    *(Action(f"class_{i + 1}", "Mark", c.replace("object2", "object #2").capitalize(), (str(i + 1),), f"your clicks mark {_WHAT[c]}",
             mpl=True, check=True, group=_CLASS) for i, c in enumerate(CLASSES)),

    Action("fit", "View", "Fit the frame to the window", ("R",), "show the whole frame, as large as the window allows", mpl=True),
    Action("overview", "View", "Overview of the whole video", ("O",),
           "overview: small pictures from the whole video; click one to go there"),
    Action("candidates", "View", "Show spots the computer finds", ("C",),
           "put a ring on each small bright or dark spot the computer finds on this frame. The first time is slow: it "
           "first works out which parts of the picture never change", check=True, sep=True),
    Action("other_frames", "View", "Marks of this kind on the other frames", ("T",),
           "show or hide the marks of this kind that are on the other frames", check=True),
    Action("advanced", "View", "Advanced Mode", (),
           "show the three steps -- find the object, follow it, measure -- as buttons of their own, with marking by "
           "hand under them, in place of the one button that does the whole job. Use it when the computer chose the "
           "wrong spot, or found nothing", check=True, sep=True),

    Action("prev", "Go", "Back one frame", (",", "Left"), "go back one frame", mpl=True),
    Action("next", "Go", "On one frame", (".", "Right"), "go on one frame", mpl=True),
    Action("back10", "Go", "Back 10 frames", ("<", "Shift+Left"), "go back 10 frames", mpl=True),
    Action("on10", "Go", "On 10 frames", (">", "Shift+Right"), "go on 10 frames", mpl=True),
    Action("first", "Go", "First frame", ("Home",), "go to the first frame", mpl=True),
    Action("last", "Go", "Last frame", ("End",), "go to the last frame", mpl=True),
    Action("prev_marked", "Go", "Back to a marked frame", ("[",), "go back to the nearest frame that has a mark of this kind",
           sep=True),
    Action("next_marked", "Go", "On to a marked frame", ("]",), "go on to the nearest frame that has a mark of this kind"),
    Action("play", "Go", "Play or stop", ("Space",), "play the video at its true speed, or stop it", sep=True),
    Action("slower", "Go", "Slower", ("-",), "play slower"),
    Action("faster", "Go", "Faster", ("=", "+"), "play faster"),

    Action("auto", "Track", "Find, follow and measure the object", ("A",),
           "the whole job at one press: the computer looks for spots that move against the background, takes the most "
           "likely one as the object, follows it, works out how it moved, and writes the report. Nothing is asked on the "
           "way. Look at the report's track sheet afterwards, and if the computer chose the wrong spot, press "
           "Advanced Mode and choose it yourself, or mark it by hand"),
    Action("find", "Track", "Find the object…", ("F",),
           "find: the computer looks for spots that move against the background and lists them, the most likely first, "
           "each as a strip of small pictures cut from the video. If the object is on the list, choose it: marks are put "
           "along its path, saved as proposed and never as placed by hand, and linking starts. If it is not there, click "
           "the object yourself. The computer only offers; you say which spot is the object"),
    Action("link", "Track", "Link from the marks, or stop", ("L",),
           "link: the computer follows the object from your marks, forward and backward from each, and draws the track as "
           "it grows. Press again to stop. It chooses the size of spot to look for from your marks. Frames where forward "
           "and backward do not agree are shown in orange: look at those. If it loses the object, mark the object where "
           "you see it again and link again -- only the new frames are worked out"),

    Action("measure", "Measure", "Measure this video…", ("M",),
           "measure: run every measuring step on this video, with the track linked from your marks, and write one report "
           "-- what `mcdonald run` does. It shows you the track sheet first and asks if the track is on the object in "
           "every frame, because every number after that needs it to be"),
    Action("report", "Measure", "Show the report", ("Ctrl+R",),
           "the report for this video, once there is one: what was measured, what this video cannot tell us, and what "
           "would settle it"),
    Action("several", "Measure", "The objects of this video…", (),
           "for a video with more than one object: the list of them. In Find's list, tick each object and press the "
           "button under the list. Each ticked object is followed and measured in turn, in a folder of its own, and gets "
           "its own report. The list says how each one stands, and opens its report"),
    Action("sound", "Measure", "The sound of this video…", (),
           "what the video's sound holds, if it has any. It may hold the hum of the power it was recorded on, which says "
           "whether it plays at its true speed, or a propeller or rotor that names the aircraft. It also says how many times "
           "the sound was saved. The whole video's sound is read, not only the segment open"),
    Action("folder", "Measure", "Open the results folder", (),
           "open the folder where everything for this video is saved", sep=True),

    Action("first_run", "Help", "Getting started", (), "the job, step by step: find the object, click it twice, link, look, "
           "save, measure, read the report"),
    Action("keys", "Help", "Keys and mouse", ("F1",), "this list"),
    Action("check_update", "Help", "Check for updates", (), "ask now whether a newer mcDonald is out, and update it if you want", sep=True),
    Action("about", "Help", "About mcdonald", (), "the version, when it came out, the license, and where to donate"),
]

# A row's words for a tooltip, the box that appears when the pointer rests on a button: one short sentence, 15 words
# at most (Jacob, 2026-11-22: "make sure any of the yellow box "hover over" text is one short sentence at most"). A
# row's `help` is also the status bar's line under a menu, Help -> Keys and mouse and `mark --help`, where a long line
# is right; so a row whose help is longer than a tooltip may be has its short form here, and `tip` gives either.
TIPS = {
    "open_clip": "open another video, then choose the segment of it to open",
    "open_id": "open a video by its short name in a catalog, such as PR149",
    "whole_video": "the whole of this video again, to choose another segment of it",
    "open_marks": "go on from marks you saved before, in a file ending _marks.json",
    "open_share": "open a file someone sent you, with their results and their notes",
    "record": "record a camera, a microphone or both, to a file mcdonald measures",
    "share": "make one file to send someone, with this video's results and your note",
    "redact": "black out parts of the picture, in a copy that changes nothing else",
    "save": "save your marks and the track, with small pictures to check them",
    "start_over": "set aside what is saved for this segment, and begin again",
    "preferences": "where files are saved, how many CPU cores to use, the sound, the graphics card",
    "overview": "small pictures from the whole video, to click one and go there",
    "candidates": "ring each small bright or dark spot the computer finds on this frame",
    "advanced": "show find, follow and measure as three steps, with marking by hand under them",
    "auto": "find the object, follow it, measure it and write the report, at one press",
    "find": "look for spots that move against the background, and list them",
    "link": "follow the object from your marks, or stop following",
    "measure": "run every measuring step on this video and write one report",
    "report": "show the report for this video, once there is one",
    "several": "the list of this video's objects, each with its own report",
    "sound": "what the video's sound holds, if it has any",
    "first_run": "the job, step by step",
}


def tip(a, key=False):
    """What a tooltip says of row `a`: its short form (`TIPS`), else its help where that is one short sentence
    already, else what the menu calls it (a nudge's help is its group's). With `key`, its first key after it in
    parentheses, as the buttons have it: "(a)"."""
    said = TIPS.get(a.id) or a.help or a.text
    return f"{said} ({spoken(a.keys[0])})" if key and a.keys else said


# Help -> About, in the README's own words: test_reduction holds each to README.md.
ABOUT = ("mcdonald is a frame-by-frame analysis toolkit for measuring the kinematics of an unknown object in a "
         "single-camera video.")
QUOTE = ("Science is in default for having failed to mount any truly adequate studies of this problem.",
         "James E. McDonald")
COPYRIGHT = "Copyright (c) 2026 Jacob Haqq Misra. Released under the BSD 3-Clause License."
HOME = "https://github.com/haqqmisra/mcdonald"
DONATE = ("To support its development, you can donate to the mcDonald UAP Toolkit through Blue Marble Space, a "
          "501(c)(3) nonprofit.", "donate to the mcDonald UAP Toolkit", "https://www.zeffy.com/en-US/donation-form/project-janus-mcdonald-uap-toolkit")

GESTURES = [
    Gesture("click", "place a mark of the kind you chose", mpl=True),
    Gesture("shift+click", f"the same, but the mark goes on the nearest spot the computer found (within {SNAP_PX:g} pixels) "
                           "at the spot size shown. The mark is saved as snapped, and never counts as placed by hand"),
    Gesture("scroll", "zoom in or out around the mouse pointer", mpl=True),
    Gesture("middle-drag", "move the picture", mpl=True),
    Gesture("right-drag, ctrl+drag", "move the picture, for a mouse with no middle button"),
]

MPL_NOTE = ("The matplotlib window's toolbar can zoom and move the picture too. While one of its tools is on, clicks do "
            "not place marks.")

# Help -> Getting started: the job, in the order it is done, for someone who has only the window.
# A key is named by its row -- {link} -- so the page cannot come to say a key the menus do not.
FIRST_RUN = [
    ("Four words",
     "A video is a row of still pictures, called frames. A mark is a click that says: on this frame, the object is here. "
     "A track is the place of the object on every frame. To link is to let the computer follow the object from your "
     "marks, and so make a track."),
    ("One press",
     "Press {auto}, or Begin in the box on the right. The computer looks for spots that move against the background and "
     "takes the most likely one as the object. It follows the object, works out how it moved and writes a report, asking "
     "nothing on the way. When the report opens, look at its track sheet, and say at the top whether the ring is on the "
     "object in every frame. If you know the horizontal field of view, the distance to the object or the physical length "
     "of a reference object in the picture, give it. You can do that when you choose the segment, or later on the report "
     "with Add what you know. The report then gives a real speed, not only a speed on the screen. Over the sea, the "
     "camera's height and a click on the sea's horizon say how far away the object can be. So does how far you could see "
     "that day, for a dark object in the haze. The kind of camera says how far away the object is at least, from how "
     "sharp it looks. If the computer chose the wrong spot, or found nothing, press Advanced Mode (the button under the "
     "box, or {advanced}) and do the steps one at a time, as below. Auto Mode brings the one button back."),
    ("Let the computer look first",
     "Press {find}. The computer looks for spots that move against the background and lists them, the most likely "
     "first. Each is shown as a strip of small pictures cut from the video. If the object is on the list, press This is it "
     "next to it, and go on to Look at the strip, below. If the video has more than one object, tick each of them and "
     "press the button under the list. Each is then followed and measured in turn and gets its own report, where you "
     "look at its track afterwards. The computer only offers. Other features move too, such as numbers that slide across "
     "the screen. If the object is faint, is seen for only a moment, or is one of many moving objects, it may not be on "
     "the list at all. Then find it yourself:"),
    ("Find when",
     "Open the overview ({overview}): small pictures from the whole video. Click the one where you see something, and "
     "the window goes there. {play} plays the video at its true speed. {prev} and {next} go back or on one frame. You "
     "can also drag the bar under the picture. If the video has sound, it plays with the picture, here and while you "
     "choose the segment; the speaker beside the stop button turns it off."),
    ("Find where",
     "Scroll to zoom in around the mouse pointer. The close-up at the top right shows the pixels under the pointer. If "
     "you cannot tell which spot is the object, {candidates} puts a ring on each spot the computer finds on this frame. "
     "The first time is slow, once for each video."),
    ("Two clicks",
     "Click the object. Go on a few frames and click it again. One mark says which spot is the object. Two marks also "
     "give its speed and direction, which a fast object needs. This is the one step the computer cannot do for you. It "
     "cannot know which spot in the picture is the object, and a person who looks can. {delete} takes a mark away, and "
     "{undo} undoes your last change."),
    ("Link",
     "Press {link}. The computer follows the object from your marks, forward and backward from each one, and draws the "
     "track as it grows. Frames where forward and backward do not agree are shown in orange: look at those. If it "
     "loses the object, mark the object where you see it again and link again. Only the new frames are worked out."),
    ("Look at the strip",
     "When linking ends, a strip of small pictures opens, one for each place on the track. Every picture should show "
     "the same object. A track that sits on a bit of cloud for a few frames gives a clean but wrong speed, and only "
     "looking can catch that."),
    ("Save",
     "Press {save} to save the marks, the track, and a strip that shows every mark drawn on its frame. The strip is then "
     "shown to you. Until you have seen a mark drawn on the picture, you are trusting a number; you have not checked "
     "it. The window says which folder it saves to, at the bottom right."),
    ("Measure",
     "Press {measure} to measure the video. It works out how the background moves, how the object moves against each "
     "part of the background, what that motion allows, and whether the object acts like part of the picture or like "
     "something laid over it. First you are shown the track sheet, one small picture for every frame, and asked if the circle is "
     "on the object in every one. Say no if you cannot tell. Fill in only what you know, such as how wide the camera "
     "sees or how far away the object was, and leave the rest empty."),
    ("Read the report",
     "The report opens when measuring ends, and {report} opens it again. Its first line says which segment of the "
     "video it is about. Its first part, Conclusion, says what can be said about the object, or that nothing can be yet, "
     "and how sure it is. Under it, a table lists each test with its answer: Yes, No, Partly, Can't tell or Not yet. A "
     "test that could not decide has not passed. The reasoning behind the answers is folded under the table. The part "
     "called \"Missing quantities\" names what is missing, and what would give it. Save as PDF, at the top of the whole "
     "report, keeps it as one file with its pictures in it, to keep or to send. The card on the right is a summary: the "
     "conclusion and the numbers found. It leaves the table of tests to the whole report, which the card's Full report "
     "button opens. On the card, Along the track says whether the "
     "object's speed in the picture held steady or changed, and between what and what. Four rows need no distance, field "
     "of view or speed of the camera. Turn says whether its path bends, goes round in a loop or swings about, and how "
     "tight. Straight and steady says whether an object going straight at a steady speed would draw this track, and "
     "whether it was closing on the camera or receding. \"Roughly\" there means the track strays from that course by "
     "more than its own small shake, so the camera moved, or the object did. Moves in a frame says how far it goes in "
     "one frame, in its own widths. Time to the camera says when it would reach the camera at the rate its size grows, "
     "where it is big enough to have a size. Scale, Range, Aspect and Camera's speed are the four quantities a real "
     "speed needs. Each is shown with its value, with how far it can be, or as unknown. Hold the pointer over a row to "
     "see what it is. The full report says how each was found, or how to find it."),
    ("The sound",
     "If the video has sound, a card under the steps says so: press Measure the sound ({sound}). The computer reads the "
     "whole sound track and says first, in one sentence, what it holds. That may be the hum of the power it was recorded "
     "on, which also says whether the video plays at its true speed. It may be an aircraft, named by the sound of its "
     "propellers, or a sign that the sound was saved more than once. Many videos have no sound, and then there is no "
     "card."),
]


def first_run(key=str):
    """FIRST_RUN with each {row id} replaced by that row's key as the menus show it;
    `key` dresses a key for the page it is going onto."""
    keys = {a.id: key(spoken(a.keys[0]) if a.keys else f"{a.menu} -> {a.text}") for a in ACTIONS}
    return [(head, text.format(**keys)) for head, text in FIRST_RUN]


def for_window(window):
    """The rows a window has: 'qt' has them all, 'mpl' those marked."""
    return [a for a in ACTIONS if window == "qt" or a.mpl]


def mpl_key(key):
    """What matplotlib calls a key: 'Ctrl+S' is 'ctrl+s', 'Backspace' 'backspace'."""
    return key.lower()


def spoken(key):
    """A key as a person reads it: 'S' in a list of keys would be read as shift+s."""
    return key.lower()


def listing(window="qt"):
    """[(keys, help, the matplotlib window has it)], one entry per line of a key
    list: the mouse first, then the rows in menu order, a group once."""
    out, seen = [(g.keys, g.help, g.mpl) for g in GESTURES if window == "qt" or g.mpl], set()
    for a in for_window(window):
        if a.group is None:                          # a row with no key is found in its menu
            out.append(("  ".join(spoken(k) for k in a.keys) or f"{a.menu} menu", a.help, a.mpl))
        elif a.group not in seen:
            seen.add(a.group)
            out.append((spoken(a.group.keys), a.group.help, a.mpl))
    return out


def controls(width=100):
    """The key list as text, for `mcdonald mark --help`."""
    rows = listing("qt")
    pad = max(len(k) for k, _, _ in rows) + 2
    L = ["Keys and mouse (* the Qt window only)", ""]
    for keys, text, mpl in rows:
        body = textwrap.wrap(text, width - pad - 6, break_on_hyphens=False) or [""]
        L.append(f"  {' ' if mpl else '*'} {keys:<{pad}}{body[0]}")
        L += [" " * (pad + 4) + ln for ln in body[1:]]
    return "\n".join(L + ["", MPL_NOTE, ""])
