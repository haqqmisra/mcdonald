"""The measurements, from the window: `mcdonald run` for someone who has no terminal.

The window used to end where the measurements began. Measure -> Measure this clip
saves the marks and the link, asks what the person knows that the pixels cannot
say, and hands both to `stages.run_case` -- the function `mcdonald run` is a
command line over -- on a thread of its own. What comes back is put in front of
them: the track sheet first, with the question the command line asks as
`--i-looked`, and at the end the case report.

Nothing is measured here. The form is made from `stages.KNOWN`, the rows
`mcdonald run`'s options are made from, so the two cannot come to differ; what is
said while it runs is what the command line prints; and the report is the file
`run` writes, shown. A number in it is the number the command line gives because
it is the same call (tests/test_gui.py holds the two to that).

The gate is kept. `run_case` makes the track sheet before anything is measured
from the track and then asks `i_looked`; here that is a question on the screen,
under the sheet, and the measuring thread waits for the answer. Closing the
sheet, or the panel, is "no": the report then calls the object measurements
provisional, as it does for a command line that was not told `--i-looked`.
"""
import threading
import time
from html import escape
from pathlib import Path
from urllib.parse import unquote

from PySide6 import QtCore, QtGui, QtWidgets

from . import forensics as vf
from . import paper, stages
from .mark import CLASSES
from .mark_qt import (ACCENT, MUTED, PRIMARY, Page, ReadingView, complain, dialog_title, folding_button, heading, muted,  # noqa: F401  (several_qt takes heading and muted from here)
                      remember_folder, remembered_folder)
from .paper import DETAILS
from .progress import clock, left

ASK = ("Is the circle on the object in every frame?\n"
       "Every number measured from this track needs that to be true. A track that sits on a bit of cloud for seven "
       "frames gives a clean but wrong speed.")
MAIN = PRIMARY                                # the primary button's style: mark_qt's, under the name this module has used


RULED = ("fov_px", "ref_px", "size_px", "diameter")     # the optional fields that are a length on the screen: a ruler beside each
# what each step of the measuring is for, in the tooltip of the jewels under step 3's bar, one a step (mark_qt.Jewels)
STAGE_WORDS = {                                # each a few words: the jewels' tooltip is one short sentence (2026-11-22)
    "ingest": "Reading the video's size, its frames and how it was saved",
    "survey": "Looking for frames shown twice and sudden changes between frames",
    "symbology": "Reading what is drawn over the picture, such as the north pointer",
    "track": "Taking the object's track, or following it from the marks",
    "verify": "Making the track sheet, the object in every frame, to look at",
    "layers": "How the object moves against each part of the background",
    "stars": "On a dark sky, whether it moves against the stars",
    "scale": "What is known of how much of the world one pixel covers",
    "kinematics": "What its motion says of its speed and its path",
    "camera": "Whether the camera zoomed or turned while it followed the object",
    "groups": "Whether it is one object or several points",
    "flicker": "Whether its brightness beats, and whether the beat is its own",
    "tether": "Whether something is tied to it, such as a line",
    "comotion": "Whether it moves with the texture behind it, or through it",
    "horizon": "How far or how high it can be, from the sea's horizon",
    "haze": "How far a dark object can be, from how pale it looks",
    "focus": "How far away it is at least, from how sharp it is",
    "integrity": "Whether the video was changed, or the object added later",
    "report": "Writing the report",
}


def card(title):
    """A titled box of related choices, drawn quietly."""
    box = QtWidgets.QGroupBox(title)
    box.setStyleSheet("QGroupBox { border: 1px solid #34343a; border-radius: 8px; margin-top: 14px; padding: 10px 10px 6px 10px; "
                      "font-weight: bold; } QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }")
    return box


folding = folding_button                     # mark_qt's, under the name this module has used


def sheet_layout(clip, tile=None, tallest=30000, width=None):
    """The track sheet's layout for a screen. The command line's is 30 tiles across, a
    picture for an image viewer to zoom into; in a window that is one row to be scrolled
    sideways. Six across fits a screen and scrolls down -- and more on a long clip, because
    a pixmap taller than 32767 px cannot be shown at all. The tiles are 320 px, or less
    where the screen is narrower than six of them (a laptop: 1440 px), so that a row is
    seen whole and the ringed tiles are not off to the right."""
    if tile is None:
        width = width or QtGui.QGuiApplication.primaryScreen().availableGeometry().width()
        tile = max(180, min(320, (int(width * 0.9) - 70) // 6))
    th = int(round(tile * clip.H / clip.W))
    n = clip.n1 - clip.n0 + 1
    return dict(tile=tile, cols=max(6, -(-n * th // tallest)))


def around(track, clip, seconds=2.0):
    """The frames worth measuring for a track: the track, and `seconds` either side of it,
    inside what is open. Someone who opened a whole clip to find a four-frame transit has
    5291 frames open, and measuring all of them is hours: the object's rates come from the
    frames it is in, and the background's need a second or two round them."""
    return stages.around(track, clip, seconds)


def cost_text(n0, n1, chosen):
    """What the slow stages will take on these frames, said before they start."""
    pairs = max(n1 - n0 - 4, 0)
    L = []
    if "layers" in chosen:
        L.append(f"layers: {pairs} pairs of frames at about a second each, so about {_about(pairs * 1.7)}")
    if "dense" in chosen:
        L.append("the map of the background's layers: under a minute more with a graphics card, several minutes without one")
    if "integrity" in chosen:
        L.append(f"integrity: longer still, about {_about(pairs * 2.6 + 90)}")
    rest = (n1 - n0 + 1) * 0.4                      # groups and flicker, about 0.4 s a frame between them (PR135)
    if rest > 60 and ("groups" in chosen or "flicker" in chosen):
        L.append(f"looking for a group of points and for a beat in the brightness: about {_about(rest)}")
    return "; ".join(L) if L else "Without the two slow steps this takes less than a minute."


def _about(seconds):
    m = max(1, round(seconds / 60))
    return f"{m} minute{'s' if m != 1 else ''}" if seconds < 5400 else f"{seconds / 3600:.1f} hours"


# Slow checks left unticked until someone ticks them: integrity more than doubles the time, and is a
# question about the video rather than the object's motion (Jacob, 2026-09-25).
OFF_AT_FIRST = {"integrity"}


def _given(field):
    """Whether a field of the Measure form has something in it: a line typed in, or a tick (a row of `stages.KNOWN` whose
    kind is bool, such as --still-camera)."""
    return field.isChecked() if isinstance(field, QtWidgets.QCheckBox) else bool(field.text().strip())


class MeasurePanel(QtWidgets.QFrame):
    """The form, the button, and what is said while the case is made."""
    said = QtCore.Signal(str)                     # a line for the person, from the measuring thread
    step = QtCore.Signal(str, object, object)     # a long step: its name, and how far it has got of how many, if it can count
    begun = QtCore.Signal(str)                    # a stage has begun: its name (stages.COMMAND)
    sheet_made = QtCore.Signal(str)               # the track sheet is on disk: show it, and ask
    done = QtCore.Signal(object)                  # (case, files), or the exception that ended it

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.case, self.files, self.sheet, self.report = window, None, [], None, None
        self.sheet_path, self._answer, self._answered = None, False, threading.Event()
        self._range_for, self.pad_seconds = None, 2.0
        self._stop, self._thread, self.closed = threading.Event(), None, False
        self._heard = False                           # the window has had `done` from this thread (`running`)
        self.setWindowTitle(f"Measure — {window.ms.tag}")
        outer = QtWidgets.QVBoxLayout(self)          # a part of the window, under the video (Jacob, 2026-09-25):
        outer.setContentsMargins(0, 0, 0, 0)         # the heading and the button stay, what is between them scrolls
        top = QtWidgets.QHBoxLayout()
        top.addWidget(heading("Measure the object"), 1)
        from .find_qt import close_button
        # While it measures, the ✕ only puts the panel away: closing it stopped the measuring, and on PR23
        # a report came out with no pixel velocity because of it (Jacob, 2026-09-25). Stop is step 3's button.
        top.addWidget(close_button(self, lambda: self.put_away() if self.running() else self.close()))
        outer.addLayout(top)
        body = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(10)
        area = QtWidgets.QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setSizeAdjustPolicy(QtWidgets.QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)   # the panel asks for what its form needs
        area.setWidget(body)
        outer.addWidget(area, 1)
        self.body_area = area
        self.what = muted()
        lay.addWidget(self.what)

        frames = card("Frames to measure")
        fl = QtWidgets.QVBoxLayout(frames)
        self.near = QtWidgets.QRadioButton()
        self.whole = QtWidgets.QRadioButton()
        for b in (self.near, self.whole):
            b.toggled.connect(self._say_cost)
            fl.addWidget(b)
        self.frames_box = frames
        lay.addWidget(frames)

        slow = card("Slow checks")
        sl = QtWidgets.QVBoxLayout(slow)
        self.slow = {}
        for name, why in stages.SLOW.items():
            self.slow[name] = QtWidgets.QCheckBox(f"{name}: {why}")
            self.slow[name].setChecked(name not in OFF_AT_FIRST)
            self.slow[name].toggled.connect(self._say_cost)
            sl.addWidget(self.slow[name])
            if name == "layers":                      # the dense field (A14), offered under layers and off unless ticked
                sl.addWidget(self._dense_box())
        self.cost = muted()
        sl.addWidget(self.cost)
        lay.addWidget(slow)

        known = QtWidgets.QWidget()
        known.setObjectName("technical")              # the trade's terms are fine here (Jacob, 2026-09-24): the plain-words test skips it
        kl = QtWidgets.QVBoxLayout(known)
        kl.setContentsMargins(18, 0, 0, 0)
        kl.addWidget(muted("Leave empty what you do not know."))
        form = QtWidgets.QFormLayout()
        self.fields, self.rulers = {}, {}
        for k in stages.KNOWN:
            if k.kind is bool:                            # a yes or nothing (--still-camera): a tick, kept for the video as the others
                tick = QtWidgets.QCheckBox()
                tick.setToolTip(stages.tip(k))
                tick.toggled.connect(self._say_known)
                if k.name in stages.AFTER + stages.LATER:
                    tick.toggled.connect(lambda _=False, name=k.name: self._keep(name))
                self.fields[k.name] = tick
                form.addRow(k.term or k.label, tick)
                continue
            edit = QtWidgets.QLineEdit()
            edit.setToolTip(stages.tip(k))
            edit.setPlaceholderText(k.help if k.kind is str else k.unit)
            if k.kind is float:
                v = QtGui.QDoubleValidator(self)
                v.setLocale(QtCore.QLocale.c())       # a point is a point: what the command line reads
                edit.setValidator(v)
            edit.textChanged.connect(self._say_known)
            if k.name in stages.AFTER + stages.LATER:     # what the person knows of the video, kept for it (known_qt)
                edit.editingFinished.connect(lambda name=k.name: self._keep(name))
            self.fields[k.name] = edit
            label = k.term or (k.label + (f"  ({k.unit})" if k.unit else ""))
            if k.name in RULED:                           # a length on the screen: measured on the video, not guessed
                row = QtWidgets.QHBoxLayout()
                row.addWidget(edit, 1)
                ruler = QtWidgets.QPushButton("Measure on the video")
                ruler.setToolTip("drag along it on the video to measure its length in pixels")
                ruler.setAutoDefault(False)
                ruler.clicked.connect(lambda _=False, e=edit: self.window_.start_ruler(lambda px, e=e: self._ruled(e, px)))
                row.addWidget(ruler)
                self.rulers[k.name] = ruler
                form.addRow(label, row)
            else:
                form.addRow(label, edit)
        kl.addLayout(form)
        # the command line's --avoid (2026-10-17): the bird paper measured PR135's six with the apertures beside each clear
        # of the others; not done unless asked, so that an object measured in a queue gives what it gives alone
        self.avoid = QtWidgets.QCheckBox("Keep the apertures beside it clear of the other objects followed in this video")
        self.avoid.setToolTip("measure its brightness against background that no other followed object crosses (command line: --avoid)")
        self.avoid.hide()
        kl.addWidget(self.avoid)
        self.known_toggle = folding("Provide additional information about this video (optional)", known)
        lay.addWidget(self.known_toggle)
        lay.addWidget(known)

        # while it runs: where it has got to. Is it working, or has it hung? The bar is the answer: it
        # counts where the step can count (frame pairs, tiles), runs to and fro where it cannot, and the
        # clock beside it never stops
        self.bar = QtWidgets.QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        lay.addWidget(self.bar)
        self.now = QtWidgets.QLabel()
        self.now.setWordWrap(True)
        lay.addWidget(self.now)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self.log.setMinimumHeight(160)
        self.log_toggle = folding("Show details", self.log)
        lay.addWidget(self.log_toggle)
        lay.addWidget(self.log, 1)
        self.bar.hide()
        self.now.hide()
        self.log_toggle.hide()
        lay.addStretch(0)

        row = QtWidgets.QHBoxLayout()
        self.elapsed = muted()
        self.elapsed.hide()                           # step 3 says it, on the right
        row.addWidget(self.elapsed, 1)
        row.addStretch(1)
        self.halt = QtWidgets.QPushButton("Stop")
        self.halt.setToolTip("stop after the step that is running, and report the steps that ran")
        self.halt.setEnabled(False)
        self.halt.hide()
        self.halt.clicked.connect(self.stop)
        self.open_report = QtWidgets.QPushButton("Open the report")
        self.open_report.clicked.connect(lambda: self.window_.do("report"))
        self.open_report.hide()
        self.go = QtWidgets.QPushButton("Measure")
        self.go.setStyleSheet(MAIN)
        # not `connect(self.start)`: clicked passes its `checked` bool, which arrived as ask=False, and the form's
        # own button never asked the sheet question -- every report made that way was provisional (found 2026-10-09)
        self.go.clicked.connect(lambda _=False: self.start())
        for b in (self.halt, self.open_report, self.go):
            row.addWidget(b)
        outer.addLayout(row)
        self._began = self._step_began = 0.0
        self._step = (None, None, None)
        self.command = "run"                          # the command that does the stage under way, for step 3's oval
        self._plan, self._at = [], 0                  # the stages it will go through, and the one under way: step 3's jewels
        self._tick = QtCore.QTimer(self)
        self._tick.setInterval(500)
        self._tick.timeout.connect(self._say_time)

        self.said.connect(self.log.appendPlainText)
        self.step.connect(self._on_step)
        self.begun.connect(self._on_begun)
        self.sheet_made.connect(self._show_sheet)
        self.done.connect(self._finished)
        self.show_known(getattr(window, "known_values", {}))
        self.refresh()

    def _ruled(self, edit, px):
        """A length measured on the video, into its field, which is brought into view."""
        edit.setText(f"{px:.1f}")
        self.known_toggle.setChecked(True)
        self.body_area.ensureWidgetVisible(edit)
        edit.setFocus()

    def _say_known(self, *_):
        n = sum(1 for e in self.fields.values() if _given(e))
        self.known_toggle.setText("Provide additional information about this video (optional)" + (f" — {n} given" if n else ""))

    def show_known(self, known):
        """The fields of what can be known of the video (`stages.AFTER` and `LATER`) as the window keeps them: said on
        the segment step, on a report card, or here. The rest of the form is this panel's own."""
        for name in stages.AFTER + stages.LATER:
            v, edit = known.get(name), self.fields[name]
            edit.blockSignals(True)
            if isinstance(edit, QtWidgets.QCheckBox):
                edit.setChecked(bool(v))
            else:
                edit.setText("" if v is None else f"{v:.15g}" if isinstance(v, float) else str(v))
            edit.blockSignals(False)
        self._say_known()

    def _keep(self, name):
        """A field of what is known, typed here: kept for the video, as the segment step and the report card keep it."""
        k = next(k for k in stages.KNOWN if k.name == name)
        if k.kind is bool:
            value = True if self.fields[name].isChecked() else None
            if value != self.window_.known_values.get(name):
                self.window_.set_known({name: value})
            return
        text = self.fields[name].text().strip()
        try:
            value = k.kind(text) if text else None
        except ValueError:                            # said when Measure starts (`known`), not here
            return
        if value != self.window_.known_values.get(name):
            self.window_.set_known({name: value})

    # -- what it will be given ---------------------------------------------------------------
    def others(self):
        """The tracks of the other objects followed in this video (its results folder's object-N folders), not this one's."""
        w = self.window_
        if w.out is None:
            return []
        own = Path(w.out).parent.resolve()
        return sorted(p for p in Path(w.several_base()).glob("object-*/*_autotrack.csv") if p.parent.resolve() != own)

    def refresh(self):
        """Say what the case will be made from: the link of the object, if there is one."""
        w, link = self.window_, self.window_.links.get(0)
        self.avoid.setVisible(bool(self.others()))
        n_open = w.clip.n1 - w.clip.n0 + 1
        self.whole.setText(f"all {n_open} frames that are open, {w.clip.n0}–{w.clip.n1}")
        tracked = link is not None and bool(link.track)
        a, b = around(link.track, w.clip, self.pad_seconds) if tracked else (w.clip.n0, w.clip.n1)
        choice = tracked and (a, b) != (w.clip.n0, w.clip.n1)
        for x in (self.near, self.whole, self.frames_box):
            x.setVisible(choice)
        if choice:
            self.near.setText(f"frames {a}–{b}: the track, {min(link.track)}–{max(link.track)}, and {self.pad_seconds:g} "
                              f"seconds before and after it ({b - a + 1} frames)")
            if not (self.near.isChecked() or self.whole.isChecked()) or self._range_for != (a, b):
                self.near.setChecked(True)            # the object's rates come from the frames it is in
        else:
            self.whole.setChecked(True)
        self._range_for = (a, b)
        if tracked:
            self.what.setText(f"Works out how the object moved along the track followed from your marks (frames "
                              f"{min(link.track)}–{max(link.track)}), and writes a report. Your marks and the track are "
                              f"saved first, with everything else, in {Path(w.out).parent.resolve()}.")
            self.what.setToolTip("")                  # the link's own summary is step 2's line, and its track file's first lines
            size = self.fields["size"]
            if not size.text():
                size.setPlaceholderText(f"{link.size:g} pixels, {'dark' if link.dark else 'bright'}: chosen from your marks")
        else:
            self.what.setText(f"There is no track of the object yet, so this will describe the video but measure nothing "
                              f"about an object. To measure the object, do steps 1 and 2 first (Find the object, Follow "
                              f"it), and come back. Everything is saved in {Path(w.out).parent.resolve()}.")
        self._say_cost()

    def _dense_box(self):
        """The layers step's own option (Jacob, 2026-11-16: "an option under Advanced", off by default): the background's
        layers mapped, `mcdonald layers --dense`. Indented under the layers check, and only to be ticked while it is."""
        box = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(box)
        row.setContentsMargins(24, 0, 0, 0)
        self.dense = QtWidgets.QCheckBox("Also map where each layer of the background is, and how its motion changes across the picture")
        self.dense.setToolTip("also map where each moving part of the background lies (command line: --dense)")
        self.dense.setChecked(False)
        self.dense.setEnabled(self.slow["layers"].isChecked())
        self.slow["layers"].toggled.connect(self.dense.setEnabled)
        self.dense.toggled.connect(self._say_cost)
        row.addWidget(self.dense)
        return box

    def layers_asked(self):
        """What the layers step is asked for beyond itself, as run_case's keywords: the map of the layers where it is
        ticked and layers is too."""
        return {"dense": True} if self.dense.isChecked() and self.slow["layers"].isChecked() else {}

    def frames(self):
        """(first, last) of what will be measured: round the track, or everything open."""
        w = self.window_
        return self._range_for if self.near.isChecked() and self._range_for else (w.clip.n0, w.clip.n1)

    def _say_cost(self, *_):
        if not hasattr(self, "cost"):                 # a radio button toggled while the panel is still being built
            return
        self.cost.setText(cost_text(*self.frames(), [n for n, b in self.slow.items() if b.isChecked()] + ["groups", "flicker"]
                                    + (["dense"] if self.layers_asked() else [])))

    def known(self):
        """The form as run_case's keywords; an empty field is a thing not known. Raises
        ValueError naming the field that cannot be read."""
        out = {}
        for k in stages.KNOWN:
            if k.kind is bool:                            # a tick: given, or not
                if self.fields[k.name].isChecked():
                    out[k.name] = True
                continue
            text = self.fields[k.name].text().strip()
            if not text:
                continue
            try:
                out[k.name] = k.kind(text)
            except ValueError:
                raise ValueError(f"“{text}” is not a number ({k.label}).") from None
        if "names" in out:
            try:
                dict(p.split("=") for p in out["names"].split(","))
            except ValueError:
                raise ValueError("Give the names of the two background parts like this: striated=sea,isotropic=cloud tops") from None
        stages.check_known(**out)                     # what cannot be given together: the command line's sentence
        return out

    # -- running it ---------------------------------------------------------------------------
    def running(self):
        """Is the measuring under way? Not once the window has heard it end (`_finished`): the thread is still returning
        then, and Start over, which asks this from the same slot, stayed greyed with nothing left to make it look again
        (the release test on a loaded arthur, 2026-12-04). `wait_for_the_step` waits for the thread itself."""
        return self._thread is not None and self._thread.is_alive() and not self._heard

    def start(self, ask=True):
        """Measure. With `ask`, the track sheet is put in front of the person and the measuring waits for the
        answer; without (the one-press run, auto_qt), nothing is asked and the report says its numbers are
        not yet sure, as `mcdonald run` does without --i-looked."""
        if self.running():
            return
        w = self.window_
        if w.linking():                               # a track still growing is not the track the report should cite
            complain(self, "The link is still running. Let it end, or stop it, and then measure.")
            return
        try:
            kw = self.known()
        except ValueError as ex:
            complain(self, str(ex))
            return
        w.finish(show_strip=False)                    # the marks and the link, on disk: the report cites those files
        link = w.links.get(0)
        marks = f"{w.out}_marks.json"
        if link is not None and link.track:
            kw.update(track=f"{w.out}_autotrack.csv", marks=marks, dark=link.dark)
            kw.setdefault("size", link.size)
        elif w.ms.marks.get(CLASSES[0]) and Path(marks).exists():
            kw.update(marks=marks)                    # marked but not linked: run_case links, as `run --marks` does
        if not self.avoid.isHidden() and self.avoid.isChecked() and self.others():    # shown, even folded away
            kw.update(avoid=",".join(str(p) for p in self.others()))
        skip = [n for n, b in self.slow.items() if not b.isChecked()]
        kw.update(self.layers_asked())
        a, b = self.frames()
        clip = w.clip
        if (a, b) != (clip.n0, clip.n1):              # the same frames on disk, fewer of them: nothing is extracted
            clip = vf.Clip(w.ms.video, clip.dir, a, b)
        # The window's static masks, when it has made them (Find or Follow did) and the frames are the open ones:
        # run_case would make the same ones again, 23 s on this machine. On fewer frames they are the frames' own.
        masks = w._masks if clip is w.clip else None
        self._stop.clear()
        self._answered.clear()
        self.case, self.files, self.sheet_path = None, [], None
        self._measured = clip                         # the frames the sheet is made of, for scrolling it to the track
        self.log.clear()
        self.go.setEnabled(False)
        self.halt.setEnabled(True)
        for x in (self.halt, self.log_toggle):       # the bar and where it has got to are step 3's, on the right
            x.show()
        self.open_report.hide()
        self._began = self._step_began = time.monotonic()
        self.command = "run"
        self._plan, self._at = stages.planned(skip=skip, **kw), 0
        if "marks" in kw and "track" not in kw and "track" in self._plan:      # followed from the marks first, as run_case does
            self._plan.remove("track")
            self._plan.insert(1, "track")
        self._on_step("Starting…", None, None)
        self._tick.start()

        def tell(signal):
            def emit(*a):
                try:
                    signal.emit(*a)
                except RuntimeError:                  # the panel went while a stage was under way: nobody to tell
                    pass
            return emit

        def job():
            try:
                case, _, files = stages.run_case(w.ms.video, out=str(Path(w.out).parent), clip=clip, skip=skip,
                                                 i_looked=self._ask if ask else False, say=tell(self.said), progress=tell(self.step),
                                                 stop=self._stop.is_set, sheet=sheet_layout(clip), masks=masks,
                                                 segment=(w.clip.n0, w.clip.n1), started=tell(self.begun), **kw)
                tell(self.done)((case, files))
            except BaseException as ex:               # a SystemExit too: whatever it is goes on the screen, not to a dead thread
                tell(self.done)(ex)
        self._heard = False
        self._thread = threading.Thread(target=job, daemon=True, name="mcdonald-measure")
        self._thread.start()
        # The form has done its work: step 3 on the right has the bar, and its button stops it; the menu's
        # Measure brings the panel back, with its details (Jacob, 2026-09-25). Put away, not closed.
        self.hide()
        self.window_.work_changed()
        self.window_.say_steps()

    def put_away(self):
        self.hide()
        self.window_.work_changed()

    def stop(self):
        self._stop.set()
        self.halt.setEnabled(False)
        self._on_step("Stopping…", None, None)

    @QtCore.Slot(str, object, object)
    def _on_step(self, text, done, total):
        """A step has started, or got further. With a count the bar counts; without, it
        runs to and fro -- busy, and not pretending to know how far."""
        if text != self._step[0]:
            self._step_began = time.monotonic()
        self._step = (text, done, total)
        if total:
            self.bar.setRange(0, int(total))
            self.bar.setValue(int(done or 0))
        else:
            self.bar.setRange(0, 0)
        self._say_time()
        self.window_.say_steps()

    @QtCore.Slot(str)
    def _on_begun(self, name):
        self.command = stages.COMMAND.get(name, "run")
        if name in self._plan:                        # the ones before it are over, run or passed by (no track: nothing to do)
            self._at = max(self._at, self._plan.index(name))
        self.window_.say_steps()

    def _say_time(self):
        text, done, total = self._step
        if text is None:
            return
        now = time.monotonic()
        line = text
        if total:
            line += f" — {done} of {total}"
            eta = left(done, total, now - self._step_began)
            if eta is not None:
                line += f", about {clock(eta)} left in this step"
        self.now.setText(line)
        if self.running() or self._tick.isActive():
            self.elapsed.setText(f"{clock(now - self._began)} elapsed")
        self.window_.say_steps()

    def progress(self):
        """(fraction done or None, a line) for step 3's card, where the one bar for this step is
        (Jacob, 2026-09-25: one progress bar a step, on the right)."""
        text, done, total = self._step
        if self.sheet_path and not self._answered.is_set():
            return None, "Check track sheet"
        return (done / total if total else None), " · ".join(x for x in (self.now.text(), self.elapsed.text()) if x)

    def jewels(self):
        """(what each step of the measuring is for, how many are over), for the jewels under step 3's bar: one for each
        stage it goes through (`stages.planned`), each with a bar of its own."""
        return [STAGE_WORDS.get(name, name) for name in self._plan], self._at

    def _ask(self, sheet):
        """On the measuring thread: put the sheet in front of the person, and wait."""
        self._answer = False
        self._answered.clear()
        try:
            self.sheet_made.emit(str(sheet))
        except RuntimeError:                          # the panel has gone: nobody looked
            return False
        self._answered.wait()
        return self._answer

    def answer_sheet(self, looked):
        """The person's answer under the sheet -- and what closing it, or the panel, gives: no."""
        self._answer = bool(looked)
        self._answered.set()
        if self.sheet is not None:
            sheet, self.sheet = self.sheet, None
            sheet.close()
        self.said.emit("the track sheet: " + ("you looked, and the track is on the object in every frame" if looked else
                                              "not checked, so the numbers for the object are not yet sure"))

    @QtCore.Slot(str)
    def _show_sheet(self, path):
        """The sheet and its question, under the video (as the track's check is: the video stays in sight),
        while the measuring thread waits. Closing it unanswered is "no"."""
        self.sheet_path = path
        self._step = ("Check track sheet", None, None)
        self.bar.setRange(0, 1)                       # not busy: it is the person's turn, and the bar should not say otherwise
        self.bar.setValue(0)
        self._say_time()
        d = self.sheet = SheetPanel(self.window_, path)
        d.yes.clicked.connect(lambda: self.answer_sheet(True))
        d.no.clicked.connect(lambda: self.answer_sheet(False))
        d.closed.connect(lambda *_: self._answered.is_set() or self.answer_sheet(False))
        self.window_.show_work(d)
        link = self.window_.links.get(0)
        if not d.shown.isNull() and link is not None and link.track:    # the tiles the question is about first, not 57 with no track
            lay_ = sheet_layout(self._measured)
            c = self._measured
            row = max(0, (min(link.track) - c.n0) // lay_["cols"])
            y = 150 + row * int(round(lay_["tile"] * c.H / c.W))     # the sheet's head is 150 px, then rows of tiles
            QtCore.QTimer.singleShot(0, lambda: d.area.verticalScrollBar().setValue(max(0, y - 16)))

    @QtCore.Slot(object)
    def _finished(self, got):
        self._heard = True
        self.go.setEnabled(True)
        self.go.setText("Measure again")
        self.halt.setEnabled(False)
        self.halt.hide()
        self._tick.stop()
        took = clock(time.monotonic() - self._began)
        self.bar.setRange(0, 1)
        self.bar.setValue(0 if isinstance(got, BaseException) else 1)
        self.elapsed.setText(f"{took} in all")
        self._step = (None, None, None)
        if isinstance(got, BaseException):
            self.now.setText("it stopped")
            complain(self, f"Measuring stopped because something went wrong: {type(got).__name__}: {got}")
            return
        self.case, self.files = got
        self.now.setText("Stopped. The report covers the steps that ran." if self._stop.is_set() else "done")
        report = next((f for f in self.files if str(f).endswith("_case.md")), None)
        self.open_report.setVisible(bool(report and Path(report).exists()))
        self.window_.report_card.refresh(force=True)  # the report, in the right column, with the video still in sight
        self.report = self.window_.report_card if report and Path(report).exists() else None
        self.window_.say_steps()

    def showEvent(self, e):
        self.closed = False
        super().showEvent(e)

    def closeEvent(self, e):
        self.closed = True                            # put away for Find is not closed: only this is
        self._stop.set()                              # the stage under way ends at its next item, on its own thread
        if not self._answered.is_set():
            self.answer_sheet(False)
        super().closeEvent(e)
        self.window_.work_changed()

    def wait_for_the_step(self, most=60.0):
        """Before the program ends: the measuring thread, told to stop, given up to `most` seconds to end
        the step under way and write the report of the steps that ran. Until 2026-09-23 nothing waited
        for it -- it was a daemon thread, and the window closing ended the program under it, part way
        through writing a file. The window keeps answering meanwhile. True if it ended."""
        t = getattr(self, "_thread", None)
        if t is None or not t.is_alive():
            return True
        self._stop.set()
        end = time.monotonic() + most
        while t.is_alive() and time.monotonic() < end:
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 50)
            t.join(0.05)
        return not t.is_alive()


class SheetPanel(QtWidgets.QFrame):
    """The track sheet with the question under it, in the work area under the video. `closed` is
    emitted when it goes, answered or not."""
    closed = QtCore.Signal()

    def __init__(self, window, path):
        super().__init__(window)
        self.window_ = window
        from .find_qt import close_button
        lay = QtWidgets.QVBoxLayout(self)
        lay.setSpacing(6)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(heading(ASK.split("\n", 1)[0]), 1)
        self.yes = QtWidgets.QPushButton("Yes, on the object in every frame")
        self.yes.setStyleSheet(MAIN)
        self.no = QtWidgets.QPushButton("No, or I cannot tell")
        for b in (self.no, self.yes):
            b.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            b.setAutoDefault(False)
            top.addWidget(b)
        top.addWidget(close_button(self))
        lay.addLayout(top)
        lay.addWidget(muted(ASK.split("\n", 1)[1]))
        pic, self.shown = QtWidgets.QLabel(), QtGui.QPixmap(path)
        if self.shown.isNull():                       # too large for a pixmap, or not written: say so, never an empty box
            pic.setText("The sheet could not be shown here. It is in the results folder (Measure → Open the results "
                        "folder). Open it there, and then answer.")
        else:
            pic.setPixmap(self.shown)
        self.area = QtWidgets.QScrollArea()
        self.area.setWidget(pic)
        lay.addWidget(self.area, 1)
        where = muted(path)
        where.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(where)

    def wanted_height(self):
        return 100000                                 # the pictures are the question: all the room the work area gives

    def closeEvent(self, e):
        super().closeEvent(e)
        w = self.window_
        if w.work_layout is not None and self.parentWidget() is w.work:
            w.work_layout.removeWidget(self)
            self.setParent(None)
        self.closed.emit()
        w.work_changed()


PICTURE_WIDTH = 820      # pixels: a picture in the report page is shown no wider than this, and clicked open whole


def fit_pictures(page, folder, width=PICTURE_WIDTH):
    """Every picture in the page shown at most `width` wide, its shape kept, and linked to its file. The
    track sheet is thousands of pixels across; shown at its own size it would be the whole page, to be
    scrolled sideways. The pictures were files behind "Open the folder" until 2026-09-23, which someone
    who cannot open a folder of pictures with confidence never saw. Returns how many there were."""
    doc, n = page.document(), 0
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            fmt = frag.charFormat()
            if fmt.isImageFormat():
                im = fmt.toImageFormat()
                file = Path(folder) / unquote(im.name())               # the report names it as a link, quoted
                size = QtGui.QImageReader(str(file)).size()
                if size.isValid() and size.width() > 0:
                    w = min(width, size.width())
                    im.setWidth(w)
                    im.setHeight(size.height() * w / size.width())
                    im.setAnchor(True)
                    im.setAnchorHref(QtCore.QUrl.fromLocalFile(str(file)).toString())
                    cur = QtGui.QTextCursor(doc)
                    cur.setPosition(frag.position())
                    cur.setPosition(frag.position() + frag.length(), QtGui.QTextCursor.MoveMode.KeepAnchor)
                    cur.setCharFormat(im)
                n += 1
            it += 1
        block = block.next()
    return n


def sheet_unconfirmed(report_md):
    """Does this report's case have a track sheet nobody has said they looked at?"""
    js = Path(str(report_md)[:-len("_case.md")] + "_case.json")
    try:
        import json
        v = json.loads(js.read_text(encoding="utf-8")).get("stages", {}).get("verify")
    except (OSError, ValueError):
        return False
    return bool(v) and v.get("fields", {}).get("reviewed") is False


def render(page, report_md):
    """The report's Markdown on the page, set for reading as the PDF of it is (`paper.dress`: room
    round the text, headings that stand out, lines not packed tight, the conclusion in its band,
    tables ruled lightly, each picture a figure with its caption), in the page's colours -- paper's
    where the page is paper, else the window's -- and the pictures fitted. A folded part
    (`<details>`, the marks frame by frame) is a link that opens and closes it."""
    opened = getattr(page, "opened", set())             # which of the folded parts are open, by their order
    count = iter(range(1000))

    def fold(m):
        i = next(count)
        return f"[{'▾' if i in opened else '▸'} {m.group(1)}](mcdonald:details/{i})\n" + (m.group(2) if i in opened else "")
    text = DETAILS.sub(fold, Path(report_md).read_text(encoding="utf-8"))
    page.setMarkdown(text)
    page.setWordWrapMode(QtGui.QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)     # a long path breaks too
    doc = page.document()
    doc.setDocumentMargin(28)
    if getattr(page, "paper", False):               # a sheet of paper in the window: the PDF's colours (`ReadingView`)
        paper.dress(doc, page.font().pointSizeF(), *paper.PAPER, faint=paper.FAINT)
    else:
        paper.dress(doc, page.font().pointSizeF(), "#16262a", "#3a3a40", ACCENT, faint=MUTED)   # links in the icon's teal, as the headings
    fit_pictures(page, Path(report_md).resolve().parent)


def _confirm(d, report_md):
    """The banner's button: the track sheet looked at afterwards (`stages.confirm_sheet`), and the page shown again."""
    try:
        stages.confirm_sheet(str(report_md)[:-len("_case.md")] + "_case.json", "looked at afterwards, and said so in the window")
    except (OSError, ValueError) as e:
        complain(d, f"The report could not be changed: {e}")
        return
    from . import several
    several.listed(str(report_md)[:-len("_case.md")] + "_case.json")     # one of several objects: its line in their list too
    render(d.page, report_md)
    d.banner.setVisible(False)


def where_to_save(parent, start):
    """The desktop's own Save dialog for a PDF, starting at `start`: the path chosen, or "" (a test answers it)."""
    return QtWidgets.QFileDialog.getSaveFileName(parent, dialog_title("save the report as a PDF"), start, "PDF (*.pdf)")[0]


def save_pdf(d, report_md, name=None):
    """The report on page `d` as one PDF (`paper.write`, what `mcdonald report CASE --pdf` writes), where the person
    says: the desktop's own Save dialog, in the folder a report was saved to last (else Downloads), named `name` or
    for the video and, for one of several objects, the object. Said on the page when it is done, with a link that
    opens it, and what went wrong is said there too: nothing pops up."""
    md = Path(report_md)
    name = name or " ".join([f"{report_tag(md).upper()} report"] + report_folders(md)) + ".pdf"
    where = remembered_folder("pdf", QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.DownloadLocation)
                              or str(Path.home()))
    target = where_to_save(d, str(Path(where) / name))
    if not target:
        return
    target = Path(target if target.lower().endswith(".pdf") else target + ".pdf")
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
    try:
        paper.write(md, target)
    except OSError as e:
        d.saved.setText(f"<span style='color: #e8a23a'>The PDF could not be saved: {escape(str(e))}</span>")
        d.saved.show()
        return
    finally:
        QtWidgets.QApplication.restoreOverrideCursor()
    remember_folder("pdf", target.parent)
    d.saved.setText(f"Saved as <a href='{QtCore.QUrl.fromLocalFile(str(target)).toString()}' style='color: {ACCENT}'>"
                    f"{escape(str(target))}</a>")
    d.saved.show()


def report_tag(path):
    """The tag a report is named for: `<tag>_case.md`."""
    name = Path(path).name
    return name[:-len("_case.md")] if name.endswith("_case.md") else Path(path).stem


def report_folders(path):
    """The folders a report sits in below its video's, as names a person reads: its segment's (`segments`) and its
    object's (`several`), outermost first."""
    from . import segments, several
    out = []
    for folder in reversed(Path(path).resolve().parents[:2]):
        if segments.NAME.match(folder.name):
            out.append("frames {}–{}".format(*segments.NAME.match(folder.name).groups()))
        elif several.NAME.match(folder.name):
            out.append(folder.name)
    return out


def show_report(window, path):
    """A case report on a page of the window, over the video: the file `mcdonald run` writes, shown -- written
    again first from its case file where this version words it otherwise (`report.written_again`: a report from
    an older version), so that the page says what the card says.

    Two ways back (a tester, 2026-10-26: "there is a button on the report page that says 'go back to the video' but it
    takes me to the selected segment. Could we add two button on the report page? one for segment video and another
    for the original full video?"): to the segment that is open, and to the whole video, to choose another segment
    (`QtMarker.whole_video`). A report opened from the whole video's page (its list of segments) goes back to it."""
    from .report import written_again
    written_again(path)
    title = ", ".join([report_tag(path).upper()] + report_folders(path))
    d = Page(window, f"Report — {title}", back="← Back to the segment" if window.clip is not None else
             "← Back to the whole video" if window.chooser is not None else "← Back")
    d.setWindowTitle(f"Report — {Path(path).name}")
    if window.clip is not None:
        whole = QtWidgets.QPushButton("← Back to the whole video")
        whole.setToolTip("the whole video again, to choose another segment of it")
        whole.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        whole.setAutoDefault(False)
        whole.clicked.connect(lambda _=False: window.whole_video())
        d.whole = whole
    else:
        d.whole = None
    d.back.setToolTip("close this page and go back (Esc)" if window.clip is None else
                      "close this page and go back to the segment that is open (Esc)")
    lay = d.body
    where = muted(escape(str(Path(path).resolve())))
    where.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
    lay.addWidget(where)
    folder = QtWidgets.QPushButton("Open the folder")
    folder.setToolTip("open the folder with the report, the sheets, the tables and the pictures")
    folder.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
    folder.setAutoDefault(False)
    folder.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(Path(path).resolve().parent))))
    d.tools.addWidget(folder)
    # the report as one file to keep or send (a tester, 2026-10-18: "I couldn't find a button to download the report")
    save = QtWidgets.QPushButton("Save as PDF…")
    save.setToolTip("save the whole report as one PDF file, with its pictures")
    save.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
    save.setAutoDefault(False)
    save.clicked.connect(lambda _=False: save_pdf(d, path))
    d.tools.addWidget(save)
    if d.whole is not None:
        d.tools.addWidget(d.whole)
    d.saved = muted()                             # where the PDF went, once it has
    d.saved.setOpenExternalLinks(True)
    d.saved.hide()
    lay.addWidget(d.saved)
    # a track sheet nobody has said they looked at: said at the top, where it cannot be missed, with its answer beside it
    banner = QtWidgets.QFrame()
    banner.setObjectName("banner")
    banner.setStyleSheet("QFrame#banner { background: #3a2f16; border: 1px solid #8a6a1f; border-radius: 6px; }")
    bl = QtWidgets.QHBoxLayout(banner)
    bl.setContentsMargins(12, 8, 8, 8)
    note = QtWidgets.QLabel("The numbers for the object are not yet sure: nobody has said that the track sheet shows the "
                            "object in every frame.")
    note.setWordWrap(True)
    bl.addWidget(note, 1)
    looked = QtWidgets.QPushButton("I have looked at the track sheet now")
    looked.setToolTip("say that you looked at the track sheet and the ring is on the object")
    looked.setStyleSheet(MAIN)
    looked.clicked.connect(lambda: _confirm(d, path))
    bl.addWidget(looked)
    banner.setVisible(sheet_unconfirmed(path))
    lay.addWidget(banner)
    page = ReadingView(paper=True)                # dark ink on white, so that a plot's white is the page's (2026-11-22)
    page.setOpenLinks(False)                      # a link, or a picture clicked, opens outside the page, which stays the report
    def clicked(url):
        if url.scheme() == "mcdonald":                # a folded part: open or close it where it is
            at = page.verticalScrollBar().value()
            i = int(url.path().rsplit("/", 1)[-1] or 0)
            page.opened = getattr(page, "opened", set()) ^ {i}
            render(page, path)
            page.verticalScrollBar().setValue(at)
        else:
            QtGui.QDesktopServices.openUrl(url)
    page.anchorClicked.connect(clicked)
    page.setSearchPaths([str(Path(path).resolve().parent)])      # the report names its pictures; they sit beside it
    render(page, path)
    lay.addLayout(page.column(), 1)
    d.page, d.looked, d.banner = page, looked, banner
    d.take_focus = page.setFocus
    looked.clicked.connect(lambda *_: window.report_card.refresh(force=True))     # said on the page: the card follows
    window.show_page(d)
    return d
