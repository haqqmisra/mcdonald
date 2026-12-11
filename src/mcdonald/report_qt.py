"""The report in the right column, under the one button: what a reader takes away, in a card.

Jacob, 2026-10-07: "The report should open in the right-hand column, underneath the 'Measure the
Object' box, so that the video is still visible in the main window. ... Imagine how the Apple
developers would choose to present content, using minimal words and even icons." So: a small
caption, a badge and the label (a tick for a conclusion, a question mark for a tentative one, a bird for one that beats like a bird,
a dash for none), the one sentence, a line with a button when nobody has checked the track by
eye, then the numbers that were found as label-and-value rows (`facts`: how each was found in its
tooltip; the four unknowns a real speed needs -- scale, range, aspect and the camera's speed -- on
every card with a rate, found, bounded or "unknown", with how to find each (the report's ledger;
Jacob's words, 2026-10-29); the speed band as "Along the track" under the speed, and what the track says with no range,
field of view or platform speed -- the turn, the straight-and-steady test, the smear, the time to
the camera from its size -- in plain words), "More" for the bottom line's paragraph, which says what a
real speed still needs, and two quiet buttons: the full report (`measure_qt.show_report`, a page over the video)
and the folder.

The report's checklist -- each test as a question, its answer in a word (`report.Case.checklist`; Ravi Kopparapu,
2026-11-01) -- is not on the card. It was, above the numbers, from 2026-11-01; Jacob, 2026-11-22, after PR169: "The
Yes/No questions and answers should only appear on the full report and not on the summary box on the right-hand
pane; it is too long/cluttered otherwise." A case has up to fifteen such rows, each a wrapped question, and a video
with several objects has a card for each. The table is where it was in the full report, under the conclusion's
sentence, and in `run --json` (`results.checklist`); what the conclusion rests on is still under More.

An object's card (one of several: `thing`) has one more quiet button, "Same object as…" (Jacob, 2026-11-22: "an
option to indicate that two different found objects are actually the same one"). Find lists what it saw, and one
object seen twice is two rows, two folders and two cards. The button opens one line in the card -- "This is the same
object as" a choice of the other objects, Join them, Cancel -- and Join them is `QtMarker.join_objects`:
`several.join` makes their marks one object's and sets their old folders aside, and the queue follows and measures
it. No dialog. A group's member, and a group whose members are objects, have no such button (`several.can_join`).

An object's card folds to one line (Jacob, 2026-12-11: "when there are lots of objects found, it gets to be tiring
scrolling through such a long list ... collapse the full info boxes when many objects are found, so it is easier to
see how many there are and find the object of interest"). A catalog file can hold 30 objects, and a card in full is
about 600 pixels tall (PR091's 30: a column of 19,740 pixels; folded, 2,255). The line has the badge, the object's
number in the colour its track has on the video, the label, how many frames it was followed on, and ⚠ while its track
has not been checked by eye. The arrow at the right of an open card's caption folds it; a click on a folded card opens
it and goes to where its track starts, as a click on an open card does. Where a video has FOLD_FROM objects or more,
their cards come folded; a card the person opened or folded stays as they left it, and the line over the cards counts
them and folds or unfolds them all (`QtMarker.fold_cards`).

Nothing is measured or decided here. The card reads the case back from its `_case.json`
(`report.Case.load`), the file `mcdonald run` writes, and shows what `Case.conclusion`,
`Case.summary` and `Case.bottom_line` say; "I looked at the track sheet" is `stages.confirm_sheet`,
the same amendment the report page's banner and `mcdonald report --i-looked` make.

Where the report could not give a real speed, the card asks for what would give one (Jacob,
2026-10-09: "prompt the user to ask if any additional quantities are known (FOV, object of known
reference size, range to object, etc.)"): the horizontal field of view, the distance to the object, a
thing of known size in the picture. "Add what you know" opens the segment step's form in the card
(`known_qt.KnownForm`), and "Work out the speed" is `stages.add_known`, what `mcdonald report CASE
--fov ...` does: the speed worked out again from the case's track, nothing measured again. Where it
could, the card says what the speed rests on, with a way to change it.
"""
import math
import re
import threading
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import known_qt, stages
from .kinematics import band_said, path_said
from .mark_qt import ACCENT, MUTED, OBJECTS, PRIMARY, QUIET, folding_button, heading, media_icon, muted
from .projective import trend_px
from .report import ANGLE_NEEDED, BIRD, INDETERMINATE, SUBSONIC, SUPERSONIC, Case, _far

# the label of a conclusion: its glyph and colour, as a badge ("bird" and the dials are drawn: `media_icon`)
LOOK = {"Conclusion": ("✓", ACCENT), "Tentative conclusion": ("?", "#e8a23a"), BIRD: ("bird", "#e8a23a"),
        SUBSONIC: ("subsonic", ACCENT), SUPERSONIC: ("supersonic", ACCENT), INDETERMINATE: ("↔", "#e8a23a"),
        ANGLE_NEEDED: ("angle", "#e8a23a"), "No physical conclusion": ("≈", "#898781"),
        "No conclusion": ("–", "#898781"), "No conclusion yet": ("…", "#898781")}
DRAWN = {"bird": "its brightness beats at the rate of a bird's wingbeat",
         "subsonic": "slower than sound, relative to the camera's aircraft",
         "supersonic": "faster than sound relative to the camera's aircraft, as two aircraft meeting head-on can be",
         "angle": "its speed across the picture is known, but not its motion toward the camera"}
FOLD_FROM = 3               # objects in a video from which their cards come folded, a line each: three in full fill more than a screen
WARN = "#e8a23a"            # the track not yet checked by eye: the banner's amber, as ⚠ on a folded card's line
OPEN_MARGINS, FOLDED_MARGINS = (10, 8, 10, 10), (10, 5, 8, 5)     # a card's edges, in full and folded to its line
# What each row of the card is, in one short sentence, for its tooltip (Jacob, 2026-11-22: a tooltip is one short
# sentence at most). Until then the tooltip was how the number was found, or how to find it (the summary's `how`, the
# ledger's "To find it"): sentences of 20 to 60 words, which the full report has in its Summary of variables and its
# table of the four unknowns. `facts` still returns that text; `gloss` is what the pointer shows.
GLOSS = {"Followed": "how many frames it was followed on, and which",
         "Speed, in the picture": "how fast it crosses the picture, in pixels a frame",
         "Along the track": "whether its speed in the picture held steady or changed",
         "Along its path": "its speed along its path, and its net speed start to finish",
         "Field of view": "how wide an angle the camera sees, side to side",
         "Scale": "the angular scale, how many pixels one radian spans",
         "Pixels, wide to tall": "the shape of one pixel, its width over its height",
         "Turn rate": "how fast its direction from the camera turns",
         "Size, in the picture": "how wide it is in the picture, in pixels",
         "Range": "the range, the distance from the camera to the object",
         "Aspect": "the aspect angle, between its path and the line of sight",
         "Camera's speed": "how fast the camera itself was moving",
         "Relative speed, across": "its speed across the line of sight, relative to the camera",
         "Size": "how large the object really is",
         "Relative speed": "its speed relative to the camera",
         "Velocity": "its own velocity, with the camera's motion taken out",
         "Beat": "how many times a second its brightness rises and falls",
         "Light": "whether it flashes in a regular train, as an aircraft's light does",
         "Turn": "how tightly its path bends, in its own widths",
         "Straight and steady": "whether a straight path at a steady speed would draw this track",
         "Moves in a frame": "how far it moves in one frame, in its own widths",
         "Time to the camera": "when it would reach the camera at the rate its size grows",
         "Speed, in its own lengths": "its speed in its own lengths a second, at the least",
         "Turn, as a load": "the pull of its turn, in multiples of gravity, at the speeds it could have"}


def gloss(label):
    """A row's tooltip: what the row is (`GLOSS`), "" for one with no words of its own."""
    return "its speed against that part of the background" if label.startswith("Against the ") else GLOSS.get(label, "")
# the summary's rows, in the fewest words
SHORT = {"pixel velocity": "Speed, in the picture", "horizontal field of view": "Field of view", "angular scale": "Scale",
         "pixel aspect": "Pixels, wide to tall", "angular rate": "Turn rate", "image extent": "Size, in the picture", "range": "Range",
         "aspect angle / range rate": "Aspect", "platform velocity": "Camera's speed",
         "transverse relative speed": "Relative speed, across", "object size": "Size", "relative speed": "Relative speed",
         "object velocity": "Velocity", "brightness beat": "Beat", "flashing light": "Light",
         "turn radius in body widths": "Turn", "constant velocity, as a pinhole draws it": "Straight and steady",
         "smear": "Moves in a frame", "time to contact": "Time to the camera",
         "speed in body lengths": "Speed, in its own lengths", "turn as a load factor": "Turn, as a load"}


def short(name):
    m = re.match(r"pixel velocity against the \w+ background(?: \((.+)\))?", name)
    if m:
        return "Against the " + (m.group(1) or name.split("against the ")[1].split(" background")[0])
    return SHORT.get(name, name[:1].upper() + name[1:])


def _places(e):
    """The decimals an error of e is written to: two figures under 10 (pm's rule, `kinematics.pm`)."""
    return min(3, max(0, 1 - int(math.floor(math.log10(e))))) if 0 < e < 10 else 0


def along(band, fps):
    """The speed band (method section 32) in the card's words, in px/frame as the speed's own row: steady, with the
    largest change it could have missed (E12's bound; Jacob's words, 2026-10-30), or the least to the most it ran at
    along the track."""
    if band["constant"]:
        cb = band.get("change_bound")
        if cb:
            m = cb["dv_max_px_per_s"] / fps
            return f"steady: changed by at most {m:.{_places(m)}f} px/frame"
        e = band["band_err_px_per_s"] / fps
        return f"steady, ±{e:.{_places(e)}f} px/frame"
    return f"{band['v_min'][1] / fps:.1f} to {band['v_max'][1] / fps:.1f} px/frame"


def path(band, fps):
    """The two speeds of a track whose speed changed, in the card's words (B6; the words await Jacob's, 2026-11-02): the
    speed along its path, the distance it travelled over the time, and the net speed start to finish, in px/frame as
    the speed's own row -- on a path that doubles back the second is far the smaller, and neither is a rate it held."""
    e = band["v_path_err_px_per_s"] / fps
    return (f"{band['v_path_px_per_s'] / fps:.{_places(e)}f} px/frame along its path, "
            f"{band['v_mean_px_per_s'] / fps:.{_places(e)}f} start to finish")


def _turned(kf, case):
    tn = kf["turn"]
    if tn.get("how") == "ellipse":             # read whole, past 150° (M4): it goes round (Jacob's words, 2026-10-30)
        return f"it loops, radius {tn['r_turn_over_D']:,.0f} widths"
    if tn.get("swings"):                       # the ellipse follows it, but its own wander draws one as well: no loop is claimed
        return f"it swings about, {tn['swings']['reach_widths']:,.0f} widths either side"
    return (f"its path bends, radius {tn['r_turn_over_D']:,.0f} widths" if tn["turned"] else
            "a hair off straight" if tn["bent"] else "did not turn")


def _straight(kf, case):
    pj = kf["projective"]
    if pj["closing"] is None:
        return "does not fit"
    if pj.get("fits") is False:                # the model follows the trend only: the rest is the camera's or the object's own
        return f"roughly, to within {trend_px(pj)} pixels"     # the report's "describes its trend to N px" (Jacob, 2026-10-29)
    if pj["closing"] is False:
        return "fits, no closing seen"
    return "fits, closing on the camera" if pj["T"] > 0 else "fits, receding"     # the report's words (Jacob, 2026-10-29)


def _contact(kf, case):
    tau = case.tau()["tau_s"]
    return f"in {tau:.1f} s" if tau > 0 else f"{-tau:.1f} s ago, receding"


# what survives the missing variables (section 33), each row's value in the card's words; the rest are the summary's
# values to their first bracket
def _lengths(kf, case):
    """The speed in body lengths a second on the card (method section 61): a lower limit, in blur widths for a point."""
    b = case.body_lengths()
    return f"at least {b['per_s']:.2g} {'blur widths' if b['unit'] == 'blur widths' else 'lengths'} a second"


def _load(kf, case):
    """The turn as a load on the card: how fast the object's heading turned; the limits it gives are in the tooltip."""
    return f"its heading turns {math.degrees(kf['load_curve']['omega_rad_per_s']):.2g}° a second"


PLAIN = {"turn radius in body widths": _turned, "constant velocity, as a pinhole draws it": _straight,
         "smear": lambda kf, case: f"{kf['smear']:.{2 if kf['smear'] < 1 else 1}f} of its widths", "time to contact": _contact,
         "speed in body lengths": _lengths, "turn as a load factor": _load}
# The four unknowns of the velocity equation (`Case.ledger`, ROADMAP 0.4 objective 6), at their summary rows: on a card
# with a rate to turn into a speed all four are shown -- found (", a guess" where it rests on one), bounded, or unknown --
# with how, and how to find it, in the tooltip (the words Jacob chose, 2026-10-29)
UNKNOWNS = {"angular scale": "k", "range": "R", "aspect angle / range rate": "θ", "platform velocity": "v_own"}
NOT_KNOWN = "unknown"


def _bound(case, r):
    """A bounded unknown's value in the card's words: the range's from `range_bounds` (at most, at least, or from
    one to the other), k's as the ledger says it."""
    if r["symbol"] != "R":
        return r["value"]
    lo, hi, _ = case.range_bounds()
    return (f"{_far(lo, two=False)} to {_far(hi, two=False)}" if lo and hi else
            f"at most {_far(hi, two=False)}" if hi else f"at least {_far(lo, two=False)}")


def unknown(case, name, val, how, ledger):
    """(value, how) of one of the four unknowns on the card, or None where the card leaves it out (no value, and no
    rate the card asks about)."""
    r = ledger.get(UNKNOWNS[name])
    if r is None or (not val and case.rate()[0] is None):
        return None
    give = f". To find it: {r['closes']}" if r["closes"] else ""
    if r["status"] == "missing":
        return NOT_KNOWN, r["by"][:1].upper() + r["by"][1:] + give
    if r["status"] == "bounded":
        return _bound(case, r), f"{r['value']} ({r['by']}){give}"
    value = val.split(" (")[0] if val else r["value"]
    return (value + (", a guess" if r["status"] == "assumed" else "")), (how or r["by"]) + give


def facts(case):
    """The card's rows, [(label, value, how)]: what was followed, then the summary's rows that have a value, in
    the fewest words -- the speed band's row under the speed's, the four unknowns where there is a rate (found,
    bounded or NOT_KNOWN), and what the track says with none of them in plain words -- each with the summary's
    `how` for its tooltip."""
    kf = case.stages.get("kinematics", {}).get("fields") or {}
    tf = case.stages.get("track", {}).get("fields") or {}
    fps = kf.get("fps") or (case.clip or {}).get("fps")
    ledger = {r["symbol"]: r for r in case.ledger()}
    rows = []
    if tf.get("frames"):
        rows.append(("Followed", f"{tf['frames']} frames, {tf.get('first')}–{tf.get('last')}", ""))
    for name, _, val, how in case.summary():
        if name in UNKNOWNS:
            got = unknown(case, name, val, how, ledger)
            if got:
                rows.append((short(name),) + got)
            continue
        if not val:
            continue
        rows.append((short(name), PLAIN[name](kf, case) if name in PLAIN else val.split(" (")[0], how))   # the rest is in the full report
        if name == "pixel velocity" and kf.get("band") and fps:
            first, second = band_said(kf["band"], fps)
            rows.append(("Along the track", along(kf["band"], fps), f"{first}; {second}"))
            if path_said(kf["band"]):
                rows.append(("Along its path", path(kf["band"], fps), path_said(kf["band"], fps)))
    return rows


class Box(QtWidgets.QFrame):
    """A frame that keeps its clicks: one inside the card's form must not take the video to the track's start."""

    def mousePressEvent(self, e):
        e.accept()


class Elided(QtWidgets.QLabel):
    """One line of text, cut short with … where the column is too narrow for all of it; `text` is all of it."""

    def __init__(self, text=""):
        super().__init__()
        self._all = ""
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(24)
        self.setText(text)

    def setText(self, text):
        self._all = text
        self._cut()

    def text(self):
        return self._all

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._cut()

    def _cut(self):
        super().setText(self.fontMetrics().elidedText(self._all, QtCore.Qt.TextElideMode.ElideRight, max(self.width(), 24)))


def arrow(kind, tip):
    """A small arrow that folds or opens a card: it takes its own click, so the video stays where it is."""
    b = QtWidgets.QToolButton()
    b.setArrowType(kind)
    b.setAutoRaise(True)
    b.setToolTip(tip)
    b.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
    return b


def paint_badge(badge, label, size):
    """A conclusion's label as a round badge `size` px across: its glyph, or the drawn bird or dial, on its colour."""
    glyph, colour = LOOK.get(label, ("–", MUTED))
    if glyph in DRAWN:
        badge.setText("")
        icon = size * 8 // 11
        badge.setPixmap(media_icon(glyph, "#0b1a1c").pixmap(QtCore.QSize(icon, icon), badge.devicePixelRatioF()))
        badge.setToolTip(DRAWN[glyph])
    else:
        badge.setPixmap(QtGui.QPixmap())
        badge.setText(glyph)
        badge.setToolTip("")
    badge.setStyleSheet(f"border-radius: {size // 2}px; font-weight: bold; background: {colour}; color: #0b1a1c;")


class ReportCard(QtWidgets.QFrame):
    """The report's card. `refresh` reads the case again when its file has changed; `looked` is the
    button that says the track sheet has been looked at; `full` opens the whole report as a page;
    `ask` is the box that asks what else is known of the video, and `known` its form."""
    worked = QtCore.Signal(object)                    # add_known's answer, from its thread: (case, md), or what went wrong

    def __init__(self, window, thing=None):
        super().__init__()
        self.window_, self.thing, self.case, self.md, self._seen = window, thing, None, None, None
        self._working = False                         # "Work out the speed" is on its thread: it will write the report again
        self.setObjectName("report")
        self.setStyleSheet("QFrame#report { border: 1px solid #34343a; border-radius: 8px; }")
        self.setToolTip("click to go to the frame where its track starts")
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.outer = outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(*OPEN_MARGINS)
        outer.setSpacing(0)
        self.folded, self.line = False, None
        if thing is not None:                         # one of several objects: the card folded is this one line
            self.line = QtWidgets.QWidget()
            h = QtWidgets.QHBoxLayout(self.line)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            self.line_badge = QtWidgets.QLabel()
            self.line_badge.setFixedSize(18, 18)
            self.line_badge.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            self.line_name = QtWidgets.QLabel()
            font = self.line_name.font()
            font.setBold(True)
            self.line_name.setFont(font)
            self.line_name.setMinimumWidth(QtGui.QFontMetrics(font).horizontalAdvance("Object 00"))   # the labels in a column
            self.line_name.setToolTip("its number and colour on the video")
            self.line_said = Elided()                 # the label: cut short with … only where the column is too narrow
            self.line_said.setStyleSheet(f"color: {MUTED};")
            self.line_frames = QtWidgets.QLabel()     # how many frames it was followed on: the long tracks stand out
            self.line_frames.setStyleSheet(f"color: {MUTED};")
            self.line_frames.setToolTip("how many frames it was followed on")
            self.line_warn = QtWidgets.QLabel("⚠")
            self.line_warn.setStyleSheet(f"color: {WARN};")
            self.line_warn.setToolTip("its track has not been checked by eye yet")
            self.unfold = arrow(QtCore.Qt.ArrowType.RightArrow, "show this object's report in full")
            self.unfold.clicked.connect(lambda _=False: self.set_folded(False, by_hand=True))
            h.addWidget(self.line_badge)
            h.addWidget(self.line_name)
            h.addWidget(self.line_said, 1)
            h.addWidget(self.line_frames)
            h.addWidget(self.line_warn)
            h.addWidget(self.unfold)
            outer.addWidget(self.line)
            self.line.hide()
        self.body = QtWidgets.QWidget()               # the card in full
        outer.addWidget(self.body)
        lay = QtWidgets.QVBoxLayout(self.body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        caption = muted("REPORT" if thing is None else f"OBJECT {thing.k}  ·  REPORT")
        caption.setStyleSheet(f"color: {MUTED}; font-size: 10px; letter-spacing: 1px;")
        if thing is None:
            lay.addWidget(caption)
        else:                                         # ... and its caption has the arrow that folds it, at the right
            cap = QtWidgets.QHBoxLayout()
            cap.addWidget(caption, 1)
            self.fold = arrow(QtCore.Qt.ArrowType.DownArrow, "fold this report to one line")
            self.fold.clicked.connect(lambda _=False: self.set_folded(True, by_hand=True))
            cap.addWidget(self.fold)
            lay.addLayout(cap)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(8)
        self.badge = QtWidgets.QLabel()
        self.badge.setFixedSize(22, 22)
        self.badge.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        top.addWidget(self.badge, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        self.label = heading("", 1.1)
        self.label.setWordWrap(True)
        top.addWidget(self.label, 1)
        lay.addLayout(top)
        self.headline = QtWidgets.QLabel()
        self.headline.setWordWrap(True)
        self.headline.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.headline)
        self.older = muted()                          # measured by another version: read by this one's rules, and said so
        lay.addWidget(self.older)
        # the track not yet checked by eye: one line, and the button that says it has been
        self.banner = QtWidgets.QFrame()
        self.banner.setObjectName("unchecked")
        self.banner.setStyleSheet("QFrame#unchecked { background: #3a2f16; border: 1px solid #8a6a1f; border-radius: 6px; }")
        row = QtWidgets.QHBoxLayout(self.banner)
        row.setContentsMargins(8, 5, 6, 5)
        note = QtWidgets.QLabel("⚠  Track not yet checked by eye")
        note.setToolTip("nobody has yet said that the track sheet shows the object in every frame")
        row.addWidget(note, 1)
        self.looked = QtWidgets.QPushButton("I looked")
        self.looked.setToolTip("say that you looked at the track sheet and the ring is on the object")
        self.looked.setStyleSheet(PRIMARY)
        self.looked.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.looked.setAutoDefault(False)
        self.looked.clicked.connect(self.confirm)
        row.addWidget(self.looked)
        lay.addWidget(self.banner)
        # what else is known of the video: asked for where the report could not give a real speed, and said where it
        # could -- what the speed rests on is a thing given, not measured (2026-10-09)
        self.ask = Box()
        self.ask.setObjectName("ask")
        self.ask.setStyleSheet("QFrame#ask { background: #16262a; border: 1px solid #2c5a5e; border-radius: 6px; }")
        self.ask.setCursor(QtCore.Qt.CursorShape.ArrowCursor)
        al = QtWidgets.QVBoxLayout(self.ask)
        al.setContentsMargins(8, 6, 8, 8)
        al.setSpacing(6)
        top = QtWidgets.QHBoxLayout()
        self.ask_text = QtWidgets.QLabel()
        self.ask_text.setWordWrap(True)
        top.addWidget(self.ask_text, 1)
        self.ask_button = QtWidgets.QPushButton("Add what you know")
        self.ask_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.ask_button.setAutoDefault(False)
        self.ask_button.clicked.connect(lambda _=False: self.open_known())
        top.addWidget(self.ask_button, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        al.addLayout(top)
        self.known = known_qt.KnownForm(ruler=window.start_ruler, narrow=True, point=getattr(window, "start_point", None))
        al.addWidget(self.known)
        self.known_said = QtWidgets.QLabel()
        self.known_said.setWordWrap(True)
        al.addWidget(self.known_said)
        self.known_buttons = QtWidgets.QWidget()
        kb = QtWidgets.QHBoxLayout(self.known_buttons)
        kb.setContentsMargins(0, 0, 0, 0)
        kb.addStretch(1)
        self.cancel_known = QtWidgets.QPushButton("Cancel")
        self.cancel_known.setStyleSheet(QUIET)
        self.cancel_known.clicked.connect(lambda _=False: self.close_known())
        self.work_out = QtWidgets.QPushButton("Work out the speed")
        self.work_out.setStyleSheet(PRIMARY)
        self.work_out.setToolTip("work the speed out again from the track already followed, in a second or two")
        self.work_out.clicked.connect(lambda _=False: self.work_it_out())
        for b in (self.cancel_known, self.work_out):
            b.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            b.setAutoDefault(False)
            kb.addWidget(b)
        al.addWidget(self.known_buttons)
        self.close_known()
        lay.addWidget(self.ask)
        self.worked.connect(self._worked)
        # what was found, as rows: the trade's units are the report's own words (the plain-words test skips "technical").
        # The report's checklist is not here (Jacob, 2026-11-22: the full report's alone; see the module's words)
        self.facts = QtWidgets.QWidget()
        self.facts.setObjectName("technical")
        self.grid = QtWidgets.QGridLayout(self.facts)
        self.grid.setContentsMargins(0, 2, 0, 0)
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(3)
        self.grid.setColumnStretch(1, 1)                # the values take what the labels leave: a short one on one line
        lay.addWidget(self.facts)
        # More: the bottom line's paragraph, and what is missing
        self.more_text = muted()
        self.more_text.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.more = folding_button("More", self.more_text)
        lay.addWidget(self.more)
        lay.addWidget(self.more_text)
        buttons = QtWidgets.QHBoxLayout()
        self.full = QtWidgets.QPushButton("Full report")
        self.full.setToolTip("the whole report, on a page over the video")
        self.full.clicked.connect(self.open_full)
        self.folder = QtWidgets.QPushButton("Folder")
        self.folder.setToolTip("open the folder with the report, the sheets, the tables of numbers and the pictures")
        self.folder.clicked.connect(self.open_folder)
        for b in (self.full, self.folder):
            b.setStyleSheet(QUIET)
            b.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            b.setAutoDefault(False)
            buttons.addWidget(b)
        self.same = self.same_box = None
        if thing is not None:                         # one of several objects: it may be another one of them, seen again
            self.same = QtWidgets.QPushButton("Same object as…")
            self.same.setToolTip("say that this object and another one found here are the same object")
            self.same.setStyleSheet(QUIET)
            self.same.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            self.same.setAutoDefault(False)
            self.same.clicked.connect(lambda _=False: self.open_same())
            self.same.hide()
            buttons.addWidget(self.same)
        buttons.addStretch(1)
        lay.addLayout(buttons)
        if thing is not None:
            self.same_box = Box()
            self.same_box.setObjectName("same")
            self.same_box.setStyleSheet("QFrame#same { background: #16262a; border: 1px solid #2c5a5e; border-radius: 6px; }")
            self.same_box.setCursor(QtCore.Qt.CursorShape.ArrowCursor)
            sl = QtWidgets.QVBoxLayout(self.same_box)
            sl.setContentsMargins(8, 6, 8, 8)
            sl.setSpacing(6)
            line = QtWidgets.QHBoxLayout()
            line.addWidget(QtWidgets.QLabel("This is the same object as"))
            self.same_as = QtWidgets.QComboBox()
            self.same_as.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            line.addWidget(self.same_as)
            line.addStretch(1)
            sl.addLayout(line)
            answers = QtWidgets.QHBoxLayout()
            answers.addStretch(1)
            self.same_cancel = QtWidgets.QPushButton("Cancel")
            self.same_cancel.setStyleSheet(QUIET)
            self.same_cancel.clicked.connect(lambda _=False: self.same_box.hide())
            self.same_join = QtWidgets.QPushButton("Join them")
            self.same_join.setStyleSheet(PRIMARY)
            self.same_join.setToolTip("make the two one object, and follow and measure it from the marks of both")
            self.same_join.clicked.connect(lambda _=False: self.join())
            for b in (self.same_cancel, self.same_join):
                b.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
                b.setAutoDefault(False)
                answers.addWidget(b)
            sl.addLayout(answers)
            lay.addWidget(self.same_box)
            self.same_box.hide()
        self.hide()

    # -- one of several objects: the same object as another -----------------------------------------
    def offer_same(self, others, free):
        """`others` are the other objects this one could be made one with, [(number, name)] -- none for a group's
        member or a group whose members are objects (`several.can_join`) -- and `free` whether
        nothing is running (`QtMarker.refresh_report_cards` says both, at every step): the button is there when there
        is another, greyed while anything runs, and the question goes when it could no longer be answered."""
        if self.same is None:
            return
        can = bool(others)
        self.same.setVisible(can)
        self.same.setEnabled(bool(free))
        if not can or not free:
            self.same_box.hide()
        if [self.same_as.itemData(i) for i in range(self.same_as.count())] != [k for k, _ in others]:
            chosen = self.same_as.currentData()
            self.same_as.clear()
            for k, name in others:
                self.same_as.addItem(name, k)
            if chosen in [k for k, _ in others]:
                self.same_as.setCurrentIndex([k for k, _ in others].index(chosen))

    def open_same(self):
        """Same object as…: the one line, in the card."""
        if self.same_as.count():
            self.same_box.show()

    def join(self):
        """Join them: this object and the one chosen, one object (`QtMarker.join_objects`)."""
        other = self.same_as.currentData()
        self.same_box.hide()
        if other is not None and self.thing is not None:
            self.window_.join_objects([self.thing.k, int(other)])

    def path(self):
        """The case's report, if there is one: the object's, or the window's own."""
        w = self.window_
        if w.clip is None:
            return None
        if self.thing is not None:
            md = self.thing.report
            return md if md is not None and md.exists() and self.thing.case_json.exists() else None
        md, js = Path(f"{w.out}_case.md"), Path(f"{w.out}_case.json")
        return md if md.exists() and js.exists() else None

    def open_full(self):
        """The whole report as a page over the video."""
        if self.thing is None:
            self.window_.do("report")
        elif self.md is not None:
            from .measure_qt import show_report
            d = show_report(self.window_, str(self.md))
            d.looked.clicked.connect(lambda *_: self.refresh(force=True))

    def open_folder(self):
        if self.thing is None:
            self.window_.do("folder")
        elif self.md is not None:
            from PySide6 import QtGui
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(self.md.resolve().parent)))

    def refresh(self, force=False):
        """Shown, from the case's file, whenever there is a report for this video; read again when the file
        has changed (or `force`), and only then: this is called at every step's progress."""
        md = self.path()
        if md is None:
            self.hide()
            self._seen = None
            return
        js = Path(str(md)[:-len("_case.md")] + "_case.json")
        key = (str(js), js.stat().st_mtime_ns)
        if key == self._seen and not force:
            self.show()
            return
        try:
            case = Case.load(js)
        except (OSError, ValueError, KeyError, TypeError):
            self.hide()
            return
        self._seen, self.case, self.md = key, case, md
        self._fill(case)
        self.show()

    def _fill(self, case):
        label = case.conclusion()[0]
        paint_badge(self.badge, label, 22)
        self.label.setText(label)
        if self.line is not None:                     # the folded line: the badge, the number in its track's colour, the label
            paint_badge(self.line_badge, label, 18)
            k = self.thing.k
            self.line_name.setText(f"Object {k}")
            self.line_name.setStyleSheet(f"color: {OBJECTS[(k - 1) % len(OBJECTS)]};")
            self.line_said.setText(label)
            tf = (case.stages.get("track") or {}).get("fields") or {}
            self.line_frames.setText(f"{tf['frames']} frames" if tf.get("frames") else "")
            self.line_frames.setVisible(bool(tf.get("frames")))
            self.line_warn.setVisible(stages.SHEET_PROVISIONAL in case.notes)
        # one short sentence under the label: the whole conclusion is the full report's (Jacob, 2026-11-23)
        self.headline.setText(case.in_short())
        self.older.setText(case.older_said() if case.older() else "")
        self.older.setVisible(bool(case.older()))
        self.banner.setVisible(stages.SHEET_PROVISIONAL in case.notes)
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        rows = facts(case)
        for r, (k, v, how) in enumerate(rows):
            key = muted(k)
            key.setWordWrap(False)
            value = QtWidgets.QLabel(v)
            for w in (key, value):
                w.setToolTip(gloss(k))               # what the row is; how it was found is the full report's
            value.setStyleSheet(f"color: {MUTED};" if v == NOT_KNOWN else "font-weight: bold;")   # the found ones stand out
            value.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignTop)
            value.setWordWrap(True)
            value.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            self.grid.addWidget(key, r, 0)
            self.grid.addWidget(value, r, 1)
        self.facts.setVisible(bool(rows))
        # the reasoning alone: it says what a real speed still needs in plain words, and the four unknowns' rows say how to find
        # each (the stages' own list of needs, in their symbols, is the full report's "Missing quantities"; sciencespeak, 2026-11-07)
        self.more_text.setText(self.more_said(case))
        said = self.asking(case)
        self.ask.setVisible(said is not None)
        if said is not None and self.known.isHidden():    # not while the form is open: what it says is the person's
            self.ask_text.setText(said[0])
            self.ask_button.setText(said[1])
            self.ask_button.setStyleSheet(PRIMARY if said[2] else QUIET)

    @staticmethod
    def more_said(case):
        """More's text: how sure the conclusion is and what it rests on, the heaviest first (`Case.grade`, `Case.reasons`;
        session 18, the words await Jacob's), then the bottom line's paragraph."""
        g, rs = case.grade(), case.reasons()
        parts = ([g["said"]] if g else []) + ([f"What it rests on, the heaviest first:\n" + "\n".join(f"{i}. {r['said']}" for i, r in enumerate(rs, 1))]
                                               if rs else [])
        return "\n\n".join(parts + [case.bottom_line()])

    # -- what else is known of the video ------------------------------------------------------------
    @staticmethod
    def asking(case):
        """(what the box says, its button, whether it asks) for a case with a rate to turn into a speed; None for
        one without (no track, or no fit to it)."""
        kf = case.stages.get("kinematics", {}).get("fields") or {}
        if not kf.get("fit"):
            return None
        if kf.get("relative_speed_m_per_s") is None and kf.get("scale_bar_m_per_s") is None and kf.get("upper_bound_m_per_s") is None:
            k = (case.stages.get("scale", {}).get("fields") or {}).get("k_px_per_rad")
            r = kf.get("range_m")
            # short, for the box shares its row with the button, and the button asks (Jacob, 2026-11-23: "is it possible
            # to shorten this sentence to save some space?"); the form under the button names each quantity in full
            need = ("the distance" if k is not None and r is None else
                    "the field of view" if k is None and r is not None else
                    "the field of view and the distance")
            return f"Its real speed needs {need}, or a reference object of known size.", "Add what you know", True
        said = known_qt.describe(stages.known_of(case))
        return (f"Worked out from what you gave: {said}." if said else "Worked out from what was given."), "Change", False

    def open_known(self):
        """The form, in the card, filled with what this report was worked out with."""
        if self.case is None:
            return
        self.known.set_values(stages.known_of(self.case))
        for x in (self.known, self.known_buttons):
            x.show()
        self.ask_button.hide()
        self.known_said.hide()
        self.work_out.setEnabled(True)

    def close_known(self):
        for x in (self.known, self.known_buttons, self.known_said):
            x.hide()
        self.ask_button.show()

    def _say(self, text, warn=False):
        self.known_said.setText(text)
        self.known_said.setStyleSheet("color: #e8a23a;" if warn else f"color: {MUTED};")
        self.known_said.show()

    def work_it_out(self):
        """What was typed, as `stages.add_known` takes it -- only what changed -- on a thread of its own; the card
        is read again when it is done, and the window keeps what was given for the video."""
        if self.case is None or self.md is None:
            return
        try:
            values = self.known.values()
        except ValueError as e:
            self._say(str(e), warn=True)
            return
        was = stages.known_of(self.case)
        change = {n: v for n, v in values.items() if v != was.get(n) and not (v is None and n not in was)}
        if not change:
            self.close_known()
            return
        w = self.window_
        js = str(self.md)[:-len("_case.md")] + "_case.json"
        c = self.case.clip or {}
        same = w.clip is not None and (c.get("n0"), c.get("n1")) == (w.clip.n0, w.clip.n1)
        workdir, masks = (str(w.clip.dir) if w.clip is not None else None), (w._masks if same else None)
        self.work_out.setEnabled(False)
        self._say("Working it out…")
        self._change, self._working = change, True

        def job():
            try:
                got = stages.add_known(js, workdir=workdir, masks=masks, **change)
            except BaseException as e:                # whatever it is goes on the card, not to a dead thread
                got = e
            try:
                self.worked.emit(got)
            except RuntimeError:                       # the card went meanwhile
                pass
        threading.Thread(target=job, daemon=True, name="mcdonald-known").start()

    def working(self):
        """Is the speed being worked out again (`stages.add_known`, on its thread)? It writes the report when it ends,
        so a start over waits for it (`QtMarker.can_start_over`)."""
        return self._working

    @QtCore.Slot(object)
    def _worked(self, got):
        self._working = False
        if isinstance(got, BaseException):
            self.work_out.setEnabled(True)
            self._say(f"It could not be worked out: {got}", warn=True)
            return
        _, md = got
        self.window_.set_known(self._change)          # kept for the video: the next run starts from it
        from . import several
        several.listed(str(md)[:-len("_case.md")] + "_case.json")     # one of several objects: its line in their list too
        self.close_known()
        self.refresh(force=True)
        page = getattr(self.window_, "report_page", None)
        if page is not None and page.isVisible():
            from .measure_qt import render
            render(page.page, self.md)
        self.window_.say_steps()

    def first_frame(self):
        """The first frame of the track the report is about, if it has one."""
        tf = (self.case.stages.get("track") or {}).get("fields") or {} if self.case is not None else {}
        return tf.get("first")

    def set_folded(self, folded, by_hand=False):
        """An object's card as one line, or in full. `by_hand`: the person's own choice, which the window keeps for it
        (`QtMarker.card_folded`) over the rule that folds many (FOLD_FROM)."""
        if self.line is None or (folded == self.folded and not by_hand):
            return
        self.folded = folded
        self.line.setVisible(folded)
        self.body.setVisible(not folded)
        self.outer.setContentsMargins(*(FOLDED_MARGINS if folded else OPEN_MARGINS))
        self.setToolTip("click to see its report in full, and go to where its track starts" if folded else
                        "click to go to the frame where its track starts")
        if by_hand:
            self.window_.card_folded(self, folded)

    def mousePressEvent(self, e):
        """A click on the card: the video goes to where its track starts, with the track drawn there; a folded card
        opens too."""
        if self.folded:
            self.set_folded(False, by_hand=True)
        n = self.first_frame()
        if n is not None and self.window_.clip is not None:
            self.window_.show_video()
            self.window_.goto(int(n))
        super().mousePressEvent(e)

    def confirm(self):
        """The track sheet looked at afterwards: the case amended (`stages.confirm_sheet`), the card read again,
        and the report page too if it is open."""
        if self.md is None:
            return
        js = str(self.md)[:-len("_case.md")] + "_case.json"
        try:
            stages.confirm_sheet(js, "looked at afterwards, and said so in the window")
        except (OSError, ValueError) as e:
            from .mark_qt import complain
            complain(self, f"The report could not be changed: {e}")
            return
        from . import several
        several.listed(js)                            # one of several objects: its line in their list too
        self.refresh(force=True)
        page = getattr(self.window_, "report_page", None)
        if page is not None and page.isVisible():
            from .measure_qt import render
            render(page.page, self.md)
            page.banner.setVisible(False)
        self.window_.say_steps()
