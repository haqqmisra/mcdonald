"""File -> Record a video or sound…: a camera, a microphone or both recorded to a file the package measures, with a
record beside it of how the file was made (`capture.py`; `mcdonald capture` on the command line).

Why it is in the window (Jacob, 2026-12-02/03; docs/handoff-capture.md, CP2): the command line had it alone, against
the rule that the whole job can be done both ways, with a terminal and with the window only. The first use is a
recording made on board a flight, to test `mcdonald audio`.

The page is over the start page (it needs no video open), with one card, and follows the window's rules: no pop-up
window; one button does the job (Record, which becomes Stop); what was concluded comes first (whether there is
anything to warn of, before what the record says); the card is teal until the file is made, then a tick and grey;
the bar while it records has the oval that names the command, `capture`; the card is as tall as what it holds.

- The cameras and microphones are looked for in a thread when the page opens (`capture.sources`, which asks ffmpeg),
  and again on Look again. ffmpeg's own test pattern and tone are offered too, for a check with no device. The last
  choices are remembered, as is the folder, which is `recordings` in the storage folder until another is chosen.
- Record runs `capture.record` in a thread. Its `tick` gives the time, the frames and the sound's loudest level twice a
  second, shown as a level meter; its warnings (the sound clipped, a long silence, little room on the disk) are shown
  as they come. With a camera, the page shows what it sees up to 30 times a second, about 0.1 s behind (`Plan.preview`,
  a third output of the same ffmpeg; the file's frames are as without it). Stop sets the thread's `stop`; ffmpeg closes its file, and
  `capture.finish` makes the final file and its record.
- Then the result, conclusion first, and the next step: Open the recording (a picture: as any video is opened) or
  Measure the sound (sound alone: `audio.measure`, then the window's page of the sound).
- A recording that was cut off (the computer slept, the window was killed) leaves a `.part.mkv` in the folder; the
  card offers to make its file (`capture.finish`), as `mcdonald capture --finish` does.

While it records the page cannot be closed (its way back is off), and closing the window stops the recording and waits
for its file (`leave`): a recording left running would go on with no window to stop it.
"""
import os
import shlex
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from . import capture
from .mark_qt import ACCENT, PRIMARY, QUIET, SECONDARY, Command, Page, choose_folder, folding_button, heading, muted, room, \
    settings, with_command

MUTED = "#898781"
WARN = "#e0b04a"
GOOD = "#7fc48f"
TITLE = "Record a video or sound"
CARD = "Record"
NONE = "none"                 # what the settings keep for "no camera" / "no microphone"
TEST = "test"
FLOOR_DB = -60.0              # the level meter's empty end, in dB under full scale
RATES = ("15", "24", "25", "30", "60")
PLACES = (("", "Not said"), ("aircraft", "On an aircraft"), ("boat", "On a boat"), ("car", "In a car"),
          ("hand", "Held in the hand"))
STEP_MS = 500                 # how often `tick` comes (capture.record's period), and the meter is redrawn
PREVIEW_MS = 15               # how often the camera's picture is looked at for a new one (up to 30 a second come)
# Where the camera's view is shown while it records. Not on Windows: there a file being read cannot always be replaced,
# and ffmpeg failing to write one of its outputs (the view) can end the recording with it; a recording is worth more
# than a view of it
SHOWS_CAMERA = os.name == "posix"
PREVIEW_WORDS = {1: "once", 2: "twice", 3: "three times", 4: "four times", 5: "five times"}.get(
    capture.PREVIEW_RATE, f"{capture.PREVIEW_RATE} times")
LIVE = f"What the camera sees, up to {PREVIEW_WORDS} a second. The file keeps every frame as the camera sent it."
LAST = "The last picture the camera gave before the recording stopped."


def folder_default():
    from . import storage
    return storage.home() / "recordings"


def chosen_folder():
    f = settings().value("record/folder")
    return Path(f) if f else folder_default()


def duration(s):
    m, sec = divmod(float(s or 0.0), 60)
    return f"{int(m)} min {sec:.0f} s" if m else f"{sec:.1f} s"


def size_said(n):
    return f"{n / 2 ** 30:.1f} GB" if n >= 2 ** 30 else f"{n / 2 ** 20:.1f} MB" if n >= 2 ** 20 else f"{n / 2 ** 10:.0f} KB"


def for_window(text):
    """A warning of `capture`'s in the window's words: the command line's option is a choice on the card here."""
    text = text.replace(" (--rate asks for one)", " (Frames a second, under the camera's size and rate, asks for one)")
    text = text.replace("`mcdonald capture --list` says what can be recorded", "Look again lists what can be recorded")
    return text[:1].upper() + text[1:]


def conclusion(rec):
    """(nothing to warn of, the first sentence)."""
    what = " and ".join(w for w, k in (("picture", "video"), ("sound", "audio")) if rec.get(k))
    n = len(rec.get("warnings") or [])
    if not n:
        return True, f"Recorded {duration(rec['seconds'])} of {what}, with nothing to warn of."
    return False, f"Recorded {duration(rec['seconds'])} of {what}, with {n} warning{'s' if n != 1 else ''}:"


def command_line(video, audio, found, folder, platform=None, note=None, size=None, rate=None):
    """The same recording from a terminal: a device by its number in `mcdonald capture --list`, or `test`."""
    def spec(s, kind):
        if s is capture.TEST_VIDEO or s is capture.TEST_AUDIO:
            return TEST
        them = capture.numbered(found, kind)
        return str(them.index(s) + 1) if s in them else s.name
    args = ["mcdonald", "capture"]
    if video is not None:
        args += ["--video", spec(video, "video")]
    if audio is not None:
        args += ["--audio", spec(audio, "audio")]
    for flag, v in (("--size", size), ("--rate", rate), ("--platform", platform), ("--note", note)):
        if v:
            args += [flag, str(v)]
    args += ["--save", str(folder) + os.sep]
    return subprocess.list2cmdline(args) if os.name == "nt" else shlex.join(args)


def show(window):
    """File -> Record a video or sound…: the page, in front; the same page if it is open."""
    page = getattr(window, "record_page", None)
    if page is None:
        page = window.record_page = RecordPage(window)
        page.closed.connect(lambda: setattr(window, "record_page", None))
    window.show_page(page)
    return page


class Picture(QtWidgets.QWidget):
    """What the camera sees while it records: the newest small picture ffmpeg wrote, as wide as the room allows and as
    tall as its shape then needs (less where the page is short), so that its caption sits right under it."""

    def __init__(self):
        super().__init__()
        self.image = None
        policy = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setMinimumSize(240, 135)

    def set_image(self, image):
        shape = None if self.image is None else self.image.size()
        self.image = image
        if image is None or shape != image.size():
            self.updateGeometry()                     # a new shape: a new height for the width
        self.update()

    def _aspect(self):
        im = self.image
        return im.height() / im.width() if im is not None and not im.isNull() and im.width() else 9 / 16

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return int(round(w * self._aspect()))

    def sizeHint(self):
        return QtCore.QSize(640, self.heightForWidth(640))

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        a = self._aspect()
        pw, ph = (w, int(round(w * a))) if w * a <= h else (int(round(h / a)), h)
        target = QtCore.QRect((w - pw) // 2, 0, pw, ph)
        p.fillRect(target, QtGui.QColor("#101012"))
        if self.image is not None and not self.image.isNull():
            p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(target, self.image)
        p.end()


class RecordPage(Page):
    """The page: the card at the left, what the camera sees at its right while it records."""

    def __init__(self, window):
        super().__init__(window, TITLE, back=window.back_text())
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(16)
        self.card = RecordCard(window, self)
        left = QtWidgets.QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.addWidget(self.card)
        left.addStretch(1)
        holder = QtWidgets.QWidget()
        holder.setLayout(left)
        holder.setMinimumWidth(420)
        holder.setMaximumWidth(500)
        row.addWidget(holder, 0)
        right = QtWidgets.QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        self.picture = Picture()
        right.addWidget(self.picture)
        self.caption = muted(LIVE)
        right.addWidget(self.caption)
        right.addStretch(1)
        self.view = QtWidgets.QWidget()
        self.view.setLayout(right)
        row.addWidget(self.view, 1)
        self.space = QtWidgets.QWidget()               # beside the card when there is no picture to show
        row.addWidget(self.space, 1)
        self.body.addLayout(row, 1)
        self.show_view(False)
        self.take_focus = self.card.setFocus

    def show_view(self, on):
        self.view.setVisible(on)
        self.space.setVisible(not on)

    def recording(self, on):
        """While it records: kept when another page opens (it comes back to it), and no way back."""
        self.keep = on
        self.back.setEnabled(not on)
        self.back.setToolTip("stop the recording first" if on else "close this page and go back (Esc)")

    def closeEvent(self, e):
        if self.card.running():
            e.ignore()                                # a recording under way would go on with nothing to stop it
            self.card.say_status("Stop the recording first: it would go on with nothing to stop it.", WARN)
            return
        self.card.clear()
        super().closeEvent(e)

    def leave(self, most=600.0):
        """The window is closing: the recording is stopped and its file made (`RecordCard.leave`)."""
        return self.card.leave(most)


class RecordCard(QtWidgets.QFrame):
    """The card: what to record, where; Record; while it records, the time, the frames and the sound's level, and the
    warnings as they come; Stop; then what was recorded, conclusion first, and the next step."""
    looked = QtCore.Signal(object)                    # the sources found, or the exception that ended the looking
    ticked = QtCore.Signal(object)                    # capture.record's tick: {elapsed, frames, peak_db, ...}
    warned = QtCore.Signal(str)                       # a warning of capture.record's, as it comes
    done = QtCore.Signal(object)                      # the record, or the exception that ended the recording
    heard = QtCore.Signal(object)                     # the sound read (`audio.measure`), or the exception

    def __init__(self, window, page):
        super().__init__()
        self.window_, self.page = window, page
        self._accent, self._primary, self._quiet, self._secondary = ACCENT, PRIMARY, QUIET, SECONDARY
        self.found, self.thread_, self.stop_ = None, None, threading.Event()
        self.plan, self.rec, self.target, self.command, self.part = None, None, None, None, None
        self.sound_thread, self.sound_found = None, None
        self._tmp, self._seen_at, self._finishing = None, None, None
        self.setObjectName("record")
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(6)
        self.head = heading(CARD, 1.1)
        lay.addWidget(self.head)
        # what the last recording made, under the heading: what was concluded comes first; the rest folds under More
        self.result_box = QtWidgets.QWidget()
        self.result = QtWidgets.QVBoxLayout(self.result_box)
        self.result.setContentsMargins(0, 0, 0, 4)
        self.result.setSpacing(4)
        self.result_box.hide()
        self.more, self.details = None, None
        lay.addWidget(self.result_box)
        # one sentence, as the other cards have (Jacob, 2026-12-03); the rest is said where it matters
        self.intro = _small("Record a camera, a microphone or both, to a file that mcdonald measures.")
        lay.addWidget(self.intro)

        # what to record, and where
        self.form_box = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(self.form_box)
        form.setContentsMargins(0, 2, 0, 2)
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.camera = self._combo("the camera to record, or none")
        self.microphone = self._combo("the microphone to record, or none")
        self.place = self._combo("where the microphone is, which names some of the tones it hears")
        for key, words in PLACES:
            self.place.addItem(words, key)
        self.note = QtWidgets.QLineEdit()
        self.note.setPlaceholderText("a flight number, a seat, a place, a direction")
        self.note.setToolTip("anything to keep with the recording, in its record")
        form.addRow("Camera", self.camera)
        form.addRow("Microphone", self.microphone)
        form.addRow("Recorded on", self.place)
        form.addRow("Note", self.note)
        where = QtWidgets.QHBoxLayout()
        where.setContentsMargins(0, 0, 0, 0)
        self.folder = chosen_folder()
        self.where = QtWidgets.QLabel()
        self.where.setWordWrap(True)
        self.where.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.where.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        where.addWidget(self.where, 1)
        self.change = self._button("Change…", "choose another folder for recordings", self.choose_folder, QUIET)
        where.addWidget(self.change, 0, Qt.AlignmentFlag.AlignTop)
        form.addRow("Saved in", where)
        lay.addWidget(self.form_box)
        # the camera's size and rate, folded: the camera's own choice unless one is asked for
        self.camera_box = QtWidgets.QWidget()
        cf = QtWidgets.QFormLayout(self.camera_box)
        cf.setContentsMargins(18, 0, 0, 0)
        self.size = self._combo("the picture's size to ask of the camera")
        self.rate = self._combo("how many frames a second to ask of the camera")
        cf.addRow("Size", self.size)
        cf.addRow("Frames a second", self.rate)
        self.camera_fold = folding_button("The camera's size and rate", self.camera_box)
        lay.addWidget(self.camera_fold)
        lay.addWidget(self.camera_box)
        looking = QtWidgets.QHBoxLayout()
        self.status = _small("")
        looking.addWidget(self.status, 1)
        self.again = self._button("Look again", "look again for cameras and microphones plugged in since", self.look, QUIET)
        looking.addWidget(self.again, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(looking)
        # a recording that was cut off before its file was made: its file made here, as `capture --finish` makes it
        self.cut_box = QtWidgets.QWidget()
        cut = QtWidgets.QHBoxLayout(self.cut_box)
        cut.setContentsMargins(0, 0, 0, 0)
        self.cut_line = _small("", WARN)
        cut.addWidget(self.cut_line, 1)
        self.cut_button = self._button("Make its file", "make the file of a recording that was cut off", self.finish_part,
                                       SECONDARY)
        cut.addWidget(self.cut_button, 0, Qt.AlignmentFlag.AlignTop)
        self.cut_box.hide()
        lay.addWidget(self.cut_box)

        # while it records: the time and the frames, the sound's level beside the command's oval, the warnings
        self.live_box = QtWidgets.QWidget()
        live = QtWidgets.QVBoxLayout(self.live_box)
        live.setContentsMargins(0, 2, 0, 2)
        live.setSpacing(4)
        self.clock = QtWidgets.QLabel()
        f = self.clock.font()
        f.setPointSizeF(f.pointSizeF() * 1.2)
        f.setBold(True)
        self.clock.setFont(f)
        live.addWidget(self.clock)
        self.meter = QtWidgets.QProgressBar()
        self.meter.setRange(0, int(-FLOOR_DB * 10))
        self.meter.setTextVisible(True)
        self.meter.setToolTip("how loud the sound is now, in decibels under the most it can record")
        self.oval = Command()
        self.oval.say("capture")
        live.addLayout(with_command(self.meter, self.oval))
        self.warnings = QtWidgets.QVBoxLayout()
        self.warnings.setSpacing(2)
        live.addLayout(self.warnings)
        self.live_box.hide()
        lay.addWidget(self.live_box)

        self.go = self._button("Record", "start recording, until Stop is pressed", self.start, PRIMARY)
        self.go.setMinimumHeight(32)
        lay.addWidget(self.go)
        after = QtWidgets.QHBoxLayout()
        self.next_button = self._button("Open the recording", "open the recording as a video, to measure it",
                                        self.next_step, SECONDARY)
        after.addWidget(self.next_button)
        self.show_it = self._button("Show it in its folder", "open the folder that holds the recording and its record",
                                    self.open_folder, QUIET)
        after.addWidget(self.show_it)
        self.redo = self._button("Record again", "record another, with the same choices or others", self.record_again, QUIET)
        after.addWidget(self.redo)
        after.addStretch(1)
        self.after = QtWidgets.QWidget()
        self.after.setLayout(after)
        self.after.hide()
        lay.addWidget(self.after)

        self.timer = QtCore.QTimer(self)               # the camera's picture, looked at for a new one
        self.timer.setInterval(PREVIEW_MS)
        self.timer.timeout.connect(self._look_at_picture)
        self.looked.connect(self._looked)
        self.ticked.connect(self._ticked)
        self.warned.connect(self._warned)
        self.done.connect(self._done)
        self.heard.connect(self._heard)
        self.camera.currentIndexChanged.connect(self._camera_chosen)
        self.microphone.currentIndexChanged.connect(lambda _: self._say_ready())
        self._say_folder()
        self._look(False)
        self.look()

    # -- small makers
    def _combo(self, tip):
        c = QtWidgets.QComboBox()
        c.setToolTip(tip)
        c.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        c.setMinimumContentsLength(18)
        c.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        return c

    def _button(self, text, tip, fn, style):
        b = QtWidgets.QPushButton(text)
        b.setStyleSheet(style)
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setAutoDefault(False)
        b.clicked.connect(lambda _=False: fn())
        return b

    # -- the look: teal while there is something to do, a tick and grey once the file is made
    def _look(self, finished):
        self.finished = finished
        border = "#34343a" if finished else self._accent
        fill = "#16262a" if self.running() else "transparent"
        self.setStyleSheet(f"QFrame#record {{ border: 1px solid {border}; border-radius: 8px; background: {fill}; }}")

    def say_status(self, text, colour=MUTED):
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {colour};")
        self.status.setVisible(bool(text))

    # -- what can be recorded
    def look(self):
        """The cameras and microphones, looked for in a thread: ffmpeg is asked, and a camera's formats too."""
        if self.running():
            return
        self.again.setEnabled(False)
        self.go.setEnabled(False)
        self.say_status("Looking for cameras and microphones…")
        say = self.looked

        def job():
            try:
                got = capture.sources()
            except BaseException as e:                # whatever it is goes to the card, not to a dead thread
                got = e
            try:
                say.emit(got)
            except RuntimeError:                       # the page went meanwhile
                pass
        threading.Thread(target=job, daemon=True, name="mcdonald-sources").start()

    @QtCore.Slot(object)
    def _looked(self, got):
        self.again.setEnabled(True)
        failed = got if isinstance(got, BaseException) else None
        first = self.found is None                    # Look again keeps what is chosen now; the first look, what was last
        self.found = [] if failed is not None else list(got)
        s = settings()
        for combo, kind, word, test in ((self.camera, "video", "camera", capture.TEST_VIDEO),
                                        (self.microphone, "audio", "microphone", capture.TEST_AUDIO)):
            them = capture.numbered(self.found, kind)
            now = combo.currentData() if combo.count() else None
            wanted = (s.value(f"record/{kind}") if first or not combo.count() else
                      NONE if now is None else TEST if now is test else now.label)
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(f"No {word}", None)
            for src in them:
                label = (f"What this computer plays: {src.label}" if src.plays else src.label)
                combo.addItem(label + (" (the default)" if src.default and not src.plays else ""), src)
            combo.addItem(f"ffmpeg's test {'pattern' if kind == 'video' else 'tone'}, with no {word}", test)
            pick = None
            for i in range(combo.count()):
                src = combo.itemData(i)
                key = NONE if src is None else TEST if src is test else src.label
                if wanted is not None and key == wanted:
                    pick = i
            if pick is None:                           # first time: the first camera, the system's own microphone
                mics = [i for i in range(1, combo.count() - 1) if not combo.itemData(i).plays]
                pick = (next((i for i in mics if combo.itemData(i).default), mics[0] if mics else 0)
                        if kind == "audio" else (1 if them else 0))
            combo.setCurrentIndex(pick)
            combo.blockSignals(False)
        if first:
            self.place.setCurrentIndex(max(0, self.place.findData(s.value("record/platform") or "")))
        n_cam, n_mic = len(capture.numbered(self.found, "video")), len([x for x in self.found if x.kind == "audio" and not x.plays])
        if failed is not None:
            self.say_status(f"The cameras and microphones could not be listed: {failed}", WARN)
        else:
            self.say_status(f"Found {n_cam} camera{'s' if n_cam != 1 else ''} and {n_mic} microphone{'s' if n_mic != 1 else ''}"
                            " on this computer.")
        self._camera_chosen()
        self._say_cut()

    def _camera_chosen(self, *_):
        """The camera's sizes, where it lists them (Video4Linux), and its rates: its own choice first."""
        src = self.camera.currentData()
        self.size.clear()
        self.size.addItem("The camera's choice", None)
        if src is not None and src.via == "v4l2":
            fmt = capture.picked_format(src.formats)
            for wh in (src.formats or {}).get(fmt, (False, []))[1]:
                w, h = wh.split("x")
                self.size.addItem(f"{w} × {h} pixels", wh)
        self.rate.clear()
        self.rate.addItem("The camera's choice", None)
        for r in RATES:
            self.rate.addItem(r, r)
        s = settings()
        for combo, key in ((self.size, "record/size"), (self.rate, "record/rate")):
            i = combo.findData(s.value(key))
            combo.setCurrentIndex(i if i > 0 else 0)
        self.camera_fold.setVisible(src is not None and src is not capture.TEST_VIDEO)
        if src is None or src is capture.TEST_VIDEO:
            self.camera_fold.setChecked(False)
        self._say_ready()

    def _say_ready(self):
        chosen = self.camera.currentData() is not None or self.microphone.currentData() is not None
        busy = self.running() or self.sound_busy()
        self.go.setEnabled(chosen and self.found is not None and not busy)
        self.go.setToolTip("start recording, until Stop is pressed" if chosen else "choose a camera or a microphone first")

    # -- where
    def _say_folder(self):
        self.where.setText(f"{self.folder}  ({room(self.folder)})")

    def choose_folder(self):
        got = choose_folder(self.window_, "choose a folder for recordings", str(self.folder), remember="recordings")
        if got:
            self.folder = Path(got)
            settings().setValue("record/folder", str(self.folder))
            self._say_folder()
            self._say_cut()

    def _say_cut(self):
        """A recording cut off before its file was made, in the folder: the newest offered, with how many more."""
        parts = []
        if self.folder.is_dir() and not self.running():
            parts = sorted(self.folder.glob("*.part.mkv"), key=lambda p: p.stat().st_mtime, reverse=True)
        self.part = parts[0] if parts else None
        if self.part is not None:
            more = len(parts) - 1
            self.cut_line.setText(f"A recording was cut off before its file was made: {self.part.name}"
                                  + (f", and {more} more" if more else "") + ".")
        self.cut_box.setVisible(self.part is not None)
        self.cut_button.setEnabled(self.part is not None and not self.running())

    # -- recording
    def running(self):
        return self.thread_ is not None and self.thread_.is_alive()

    def sound_busy(self):
        return self.sound_thread is not None and self.sound_thread.is_alive()

    def chosen(self):
        """The plan the card's choices make, or a ValueError that says why not."""
        video, audio = self.camera.currentData(), self.microphone.currentData()
        if video is None and audio is None:
            raise ValueError("Choose a camera, a microphone or both.")
        size = self.size.currentData() if video is not None else None
        rate = self.rate.currentData() if video is not None else None
        place = self.place.currentData() or None
        note = self.note.text().strip() or None
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(prefix="mcdonald-record-") if video is not None and SHOWS_CAMERA else None
        try:
            plan = capture.Plan(video, audio, save=str(self.folder) + os.sep, size=size, rate=rate, platform=place,
                                note=note, preview=Path(tmp.name) / "view.jpg" if tmp else None)
            plan.inputs()                             # a Mac's camera with the test tone, and such: refused now
        except BaseException:
            if tmp is not None:
                tmp.cleanup()
            raise
        self._tmp = tmp
        self.command = command_line(video, audio, self.found or [], self.folder, place, note, size, rate)
        return plan

    def start(self):
        """Record: in a thread, until Stop."""
        if self.running():
            return self.stop()
        try:
            plan = self.chosen()
        except (ValueError, OSError) as e:
            self.say_status(str(e) if str(e).endswith(".") else f"{e}.", WARN)
            return None
        s = settings()
        for kind, combo, test in (("video", self.camera, capture.TEST_VIDEO), ("audio", self.microphone, capture.TEST_AUDIO)):
            src = combo.currentData()
            s.setValue(f"record/{kind}", NONE if src is None else TEST if src is test else src.label)
        s.setValue("record/platform", self.place.currentData() or "")
        s.setValue("record/size", self.size.currentData() or "")
        s.setValue("record/rate", self.rate.currentData() or "")
        self.plan, self.rec, self.target = plan, None, plan.target
        self.stop_ = threading.Event()
        stop, tick, warn, done = self.stop_, self.ticked, self.warned, self.done

        def job():
            try:
                got = capture.record(plan, stop=stop, tick=lambda st: _emit(tick, st), period=STEP_MS / 1000,
                                     say=lambda text: _emit(warn, text))
            except BaseException as e:                # whatever it is goes to the card, not to a dead thread
                got = e
            _emit(done, got)
        self.thread_ = threading.Thread(target=job, daemon=True, name="mcdonald-capture")
        self.thread_.start()
        self._recording(True, plan)
        return self.thread_

    def _recording(self, on, plan=None):
        """The card while it records: the form shut, the meter and Stop; and back again."""
        self.page.recording(on)
        for w in (self.form_box, self.camera_fold, self.camera_box, self.again, self.cut_box, self.intro):
            if on:
                w.setVisible(False)
        self.form_box.setEnabled(not on)
        self.result_box.hide()
        self.after.hide()
        self.live_box.setVisible(on)
        if on:
            self.head.setText("Recording")
            while self.warnings.count():
                w = self.warnings.takeAt(0).widget()
                if w is not None:
                    w.setParent(None)
            self.go.setText("Stop")
            self.go.setToolTip("stop recording, and make the file")
            self.go.setEnabled(True)
            sound = plan.audio is not None
            self.meter.setRange(0, int(-FLOOR_DB * 10) if sound else 0)      # with no sound, a bar that only says it goes on
            self.meter.setValue(0)
            self.meter.setFormat("")
            self._meter_colour(self._accent)
            self.oval.say("capture")
            self.clock.setText("Starting…")
            what = " and ".join(x for x in (plan.video and f"the picture from {plan.video.label}",
                                            plan.audio and f"the sound from {plan.audio.label}") if x)
            self.say_status(f"Recording {what} to {plan.target.name}.")
            self.page.show_view(plan.preview is not None)
            self.page.picture.set_image(None)
            self.page.caption.setText(LIVE)
            self._seen_at = None
            if plan.preview is not None:
                self.timer.start()
        else:
            self.timer.stop()
            self.go.setStyleSheet(QUIET)
        self._look(False)

    def stop(self):
        """Stop: ffmpeg is asked to close its file; then the final file and its record are made (`capture.finish`)."""
        if not self.running():
            return
        self.stop_.set()
        self.go.setEnabled(False)
        self.go.setText("Stopping…")
        self.clock.setText(self.clock.text().replace("Recording", "Recorded"))
        self.meter.setRange(0, 0)                     # making the file: a bar that only says it goes on
        self.say_status("Making the file: the recording is copied with nothing changed, read again, and its record "
                        "written beside it.")

    @QtCore.Slot(object)
    def _ticked(self, st):
        if self.stop_.is_set() or not self.running():
            return
        m, s = divmod(int(st.get("elapsed") or 0), 60)
        h, m = divmod(m, 60)
        clock = f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
        bits = [f"Recording {clock}"]
        if st.get("frames"):
            bits.append(f"{st['frames']:,} frames")
        self.clock.setText("  ·  ".join(bits))
        pk = st.get("peak_db")
        if pk is not None:
            if np.isfinite(pk):
                self.meter.setValue(int(max(0.0, min(-FLOOR_DB, pk - FLOOR_DB)) * 10))
                self.meter.setFormat(f"{pk:.0f} dB" + ("   clipped" if st.get("clipped") else ""))
            else:
                self.meter.setValue(0)
                self.meter.setFormat("silent")
            self._meter_colour(WARN if st.get("clipped") else self._accent)

    def _meter_colour(self, colour):
        self.meter.setStyleSheet(f"QProgressBar {{ border: 1px solid #34343a; border-radius: 4px; background: #101012; "
                                 f"text-align: center; color: #e8e6e3; }} QProgressBar::chunk {{ background: {colour}; "
                                 "border-radius: 3px; }")

    @QtCore.Slot(str)
    def _warned(self, text):
        lab = _small(f"⚠ {for_window(text)}", WARN)
        self.warnings.addWidget(lab)

    def _look_at_picture(self):
        p = self.plan.preview if self.plan is not None else None
        try:                                          # a new picture is a new file (renamed in) or a newer one
            s = p.stat() if p is not None else None
            at = (s.st_ino, s.st_mtime_ns, s.st_size) if s is not None else None
        except OSError:
            return
        if at is None or at == self._seen_at:
            return
        image = QtGui.QImage(str(p))
        if not image.isNull():                        # half written (an ffmpeg with no `atomic_writing`): the last one stays
            self._seen_at = at
            self.page.picture.set_image(image)

    @QtCore.Slot(object)
    def _done(self, got):
        self.thread_ = None
        self._look_at_picture()
        self.page.caption.setText(LAST)
        self._recording(False)
        if self._tmp is not None:
            self._tmp.cleanup()
            self._tmp = None
        self.live_box.hide()
        if isinstance(got, BaseException):
            self.head.setText(CARD)
            why = for_window(str(got))
            self._said((why if why.lower().startswith("nothing was recorded") else f"Nothing was recorded: {why[:1].lower()}{why[1:]}",
                        WARN), [], open_=False)
            self.form_box.show()
            self.again.show()
            self._camera_chosen()
            self.go.setText("Record")
            self.go.setStyleSheet(self._primary)
            self.say_status("")
            self._say_ready()
            self._say_cut()
            self._look(False)
            return
        if self.target is None and self._finishing is not None:
            self.target = self._finishing.with_name(got["file"])
        self._finishing = None
        self.rec = got
        self.said(got)

    # -- the result
    def _said(self, first, rest=(), open_=False, warnings=()):
        """`first` -- (text, colour) -- under the heading; the warnings under it, shown; the lines of `rest` folded
        under More (shown when `open_`)."""
        while self.result.count():
            w = self.result.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
        self.more, self.details = None, None
        lab = _small(first[0], first[1], select=True)
        f = lab.font()
        f.setBold(True)
        lab.setFont(f)
        self.result.addWidget(lab)
        for w in warnings:
            self.result.addWidget(_small(f"• {w}", WARN, select=True))
        if rest:
            self.details = QtWidgets.QWidget(self.result_box)
            box = QtWidgets.QVBoxLayout(self.details)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(4)
            for text, colour in rest:
                box.addWidget(_small(text, colour, select=True))
            self.more = folding_button("More", self.details, open_)
            self.more.setToolTip("what the record says, where the file is, and the same from a terminal")
            self.result.addWidget(self.more)
            self.result.addWidget(self.details)
        self.intro.hide()
        self.result_box.show()

    def said(self, rec):
        """What was recorded, conclusion first: whether there is anything to warn of, and the warnings; then, under More,
        the record in sentences (`capture.said`), where the file is and how big, and the command."""
        ok, first = conclusion(rec)
        lines = [(ln, None) for ln in capture.said(rec) if not ln.startswith(("Warning: ", "Recorded "))]
        lines = [(t.replace("How it was made, and the file's SHA-256", "How it was made, and a fingerprint of the file "
                                                                       "(its SHA-256), are in its record"), c) for t, c in lines]
        target = self.target or Path(rec["file"])
        lines.append((f"Saved as {target.name} ({size_said(rec['bytes'])}) with its record "
                      f"{capture.record_path(target).name}, in {target.parent}.", MUTED))
        self._said((("✓ " if ok else "⚠ ") + first, GOOD if ok else WARN), lines,
                   warnings=[for_window(w) + ("" if w.endswith(".") else ".") for w in rec.get("warnings") or []])
        if self.command:
            tech = QtWidgets.QLabel(f"The same from a terminal:\n{self.command}")
            tech.setObjectName("technical")           # the command line's words, which the plain-words test passes by
            tech.setWordWrap(True)
            tech.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
            tech.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            tech.setStyleSheet(f"color: {MUTED};")
            tech.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
            self.details.layout().addWidget(tech)
        self.head.setText("✓ Recorded")
        self.go.hide()
        picture = bool(rec.get("video"))
        self.next_button.setText("Open the recording" if picture else "Measure the sound")
        self.next_button.setToolTip("open the recording as a video, to measure it" if picture else
                                    "read what the recording's sound holds, as for a video's sound")
        self.next_button.setEnabled(True)
        self.after.show()
        self.say_status("")
        self._look(True)

    def lines(self):
        """The result's words, as shown: for the tests and an agent."""
        return [w.text() for w in self.result_box.findChildren(QtWidgets.QLabel)]

    def next_step(self):
        """Open the recording (a picture), or measure its sound (sound alone)."""
        if self.rec is None or self.target is None:
            return None
        if self.rec.get("video"):
            return self.window_.open_clip(str(self.target))
        return self.measure_sound()

    def measure_sound(self):
        """`mcdonald audio` on the recording, in a thread, then the window's page of the sound."""
        from . import audio
        if self.sound_busy():
            return None
        if self.sound_found is not None:
            return self._show_sound(self.sound_found)
        target, platform = str(self.target), (self.rec.get("notes") or {}).get("platform")
        out = str(self.target.with_suffix(""))
        self.next_button.setEnabled(False)
        self.live_box.show()
        self.clock.setText("Reading the sound…")
        self.oval.say("audio")
        self.meter.setRange(0, 0)
        while self.warnings.count():
            w = self.warnings.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
        say = self.heard

        def job():
            try:
                got = audio.measure(target, out=out, platform=platform)
            except BaseException as e:                # whatever it is goes to the card, not to a dead thread
                got = e
            _emit(say, got)
        self.sound_thread = threading.Thread(target=job, daemon=True, name="mcdonald-audio")
        self.sound_thread.start()
        return self.sound_thread

    @QtCore.Slot(object)
    def _heard(self, got):
        self.sound_thread = None
        self.live_box.hide()
        self.oval.say("capture")
        self.next_button.setEnabled(True)
        if isinstance(got, BaseException):
            self.say_status(f"The sound could not be read: {got}", WARN)
            return
        self.sound_found = got
        self.next_button.setText("Show what the sound holds")
        self._show_sound(got)

    def _show_sound(self, found):
        from . import sound_qt
        return sound_qt.show(self.window_, found, video=str(self.target), title="The sound of this recording")

    def open_folder(self):
        if self.target is not None:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(self.target.parent.resolve())))

    def record_again(self):
        """Record again: the choices back, as they were."""
        self.result_box.hide()
        self.after.hide()
        self.intro.show()
        self.form_box.show()
        self.again.show()
        self.head.setText(CARD)
        self.go.setText("Record")
        self.go.setStyleSheet(self._primary)
        self.go.show()
        self.show_it.setStyleSheet(QUIET)
        self.rec, self.target, self.sound_found = None, None, None
        self.page.show_view(False)
        self._camera_chosen()
        self.say_status("")
        self._say_cut()
        self._look(False)

    # -- a recording cut off
    def finish_part(self):
        """Make the file of a recording cut off, from its part file, in a thread (`capture.finish`)."""
        if self.part is None or self.running():
            return None
        part, done = self.part, self.done
        name = part.name[:-len(".part.mkv")] if part.name.endswith(".part.mkv") else part.stem
        self.target = None
        self.plan = None
        self.command = (subprocess.list2cmdline if os.name == "nt" else shlex.join)(["mcdonald", "capture", "--finish", str(part)])

        def job():
            try:
                got = capture.finish(part)
            except BaseException as e:                # whatever it is goes to the card, not to a dead thread
                got = e
            _emit(done, got)
        self.thread_ = threading.Thread(target=job, daemon=True, name="mcdonald-capture-finish")
        self.thread_.start()
        self.page.recording(True)
        for w in (self.form_box, self.camera_fold, self.camera_box, self.again, self.cut_box, self.intro, self.result_box,
                  self.after):
            w.hide()
        self.live_box.show()
        self.head.setText("Making the file")
        self.clock.setText(f"Making the file of {name}")
        self.meter.setRange(0, 0)
        self.oval.say("capture")
        self.go.setEnabled(False)
        self.go.setText("Making the file…")
        self.say_status("The recording is copied with nothing changed, read again, and its record written beside it.")
        self._look(False)
        self._finishing = part
        return self.thread_

    # -- going
    def clear(self):
        """The page goes (not while it records): its picture's folder is removed."""
        self.timer.stop()
        if self._tmp is not None and not self.running():
            self._tmp.cleanup()
            self._tmp = None

    def leave(self, most=600.0):
        """The window is closing: a recording under way is stopped and its file made, the window answering meanwhile,
        for `most` seconds at most. True if nothing was left running."""
        t = self.thread_
        if t is None or not t.is_alive():
            return True
        if not self.stop_.is_set():
            self.stop()
        note = getattr(self.window_, "note", None)
        if note is not None:
            note.setText("Stopping the recording: its file is being made, before this closes…")
        end = time.monotonic() + most
        while t.is_alive() and time.monotonic() < end:
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 50)
            t.join(0.05)
        return not t.is_alive()


def _emit(signal, value):
    try:
        signal.emit(value)
    except RuntimeError:                               # the window went meanwhile
        pass


def _small(text, colour=MUTED, select=False):
    lab = QtWidgets.QLabel(text)
    lab.setWordWrap(True)
    lab.setTextFormat(Qt.TextFormat.PlainText)
    lab.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
    if colour:
        lab.setStyleSheet(f"color: {colour};")
    if select:
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return lab
