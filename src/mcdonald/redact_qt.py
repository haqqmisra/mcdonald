"""File -> Redact this video…: black boxes drawn on the video, and a copy of the whole file with them filled and nothing
else changed (`redact.py`; `mcdonald redact` on the command line).

Why it is in the window (Jacob, 2026-12-03; docs/handoff-redact-gui.md): the people who redact released videos most
likely work in Office and drag a black rectangle over a slide, and a presentation's video export draws every frame
again and resamples the sound (the `mcdonald audio` paper). What reaches them is the same gesture, a rectangle dragged
over the picture, in a tool that writes the right file.

Jacob's three rules for the window (2026-10-07) hold here: no pop-up window -- it is a card in the right column; one
button does the job (Redact); and what was concluded comes first -- the card says whether only the boxes changed
before it lists what the check found, what else the file carries, and where the copy went.

- "Draw a box": the next drag on the video is a box, not a mark (`FrameView.boxing`, as the ruler's drag is a
  length). It is drawn filled black as the copy will have it, grown to the picture's colour grid as it is drawn
  (`redact.aligned`), and listed in the card with a way to remove it. Every box covers every frame: a box that
  covers only some frames can leave what it hides showing in the others.
- "Redact" runs `redact.redact` on the whole original file, not the segment open, in a thread behind a wait's card
  that counts the frames, then `redact.check` on the copy. Cancel stops either (`stop`), and nothing is left.
- The copy and its record go where `mcdonald redact` writes them, `<tag>_redacted.<ext>` and `<tag>_redaction.json`
  in the video's results folder (not a segment's). The copy is written under a passing name and given its own only
  once it is checked, so a copy made before stays until a new one replaces it.
- Above Redact (Jacob, 2026-12-03, for SI 2 of the audio paper): what else the file carries, each with a tick that
  leaves it out of the copy (`redact.carried_items`; a place and a data stream start ticked); a box for what was
  redacted, in the person's own words, for the note released with the copy (option 4, step 8 of SI 2); and a tick for a
  smaller copy for viewing (`redact.viewing_copy`), since the lossless copy is about ten times the original's size
  and the players built into Windows and macOS may not play it. The record and the note
  (`<tag>_redaction_note.txt`) are written as they go out with the copy (`redact.released`): files by name only, and
  what the file carries without its values.

- "Sound in the copy" (Jacob, 2026-12-04): Full sound, Mute or Tone, for the whole video's sound. Full sound copies it
  as it is, and is how the card starts. Mute makes it silent and Tone puts a steady tone in its place, both by
  replacing its coded frames where they lie (`redact.mute`; `mcdonald redact --mute all`, `--tone all`). A tone tells
  a listener that the sound was redacted, where silence can pass for a quiet recording: the forensic guideline's
  advice (SWGDE 18-M-001, section 9). With Mute or Tone chosen, Redact works with no box drawn. A sound that cannot be
  changed in place (`redact.sound_refusal`) leaves the two greyed, each saying why when the pointer rests on it; a
  video with no sound has no such row.

The video is shown upright, and a phone's video is stored on its side (`clip.rotation`: ffmpeg turns its frames as
it decodes them, and `redact` fills the frames as stored). `Picture` turns a box drawn on the upright picture into
the stored pixels `redact` fills, and back, so that it lands where it was drawn.
"""
import json
import os
import shlex
import subprocess
import threading
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from . import clip as vclip
from . import redact

MUTED = "#898781"
WARN = "#e0b04a"
GOOD = "#7fc48f"
TITLE = "Redact this video"


class Picture:
    """The video's picture as it is stored, against the picture as the window shows it (upright). `refused` is the
    sentence that says why `redact` cannot fill it, or None."""

    def __init__(self, video):
        info = self.info = redact.probe(video)
        v = redact.main_video(info)
        self.pix_fmt = v.get("pix_fmt")
        self.W, self.H = int(v["width"]), int(v["height"])           # as stored
        rot = vclip.rotation(v) or 0.0
        near = min((0, 90, 180, 270, 360), key=lambda k: abs(rot - k))
        self.turn = near % 360 if abs(rot - near) < 1.0 else None     # the quarter turns ffmpeg gives the frames
        fmt = redact.PLANAR.get(self.pix_fmt)
        self.sx, self.sy = (fmt[2], fmt[3]) if fmt else (0, 0)
        self.shown = (self.H, self.W) if self.turn in (90, 270) else (self.W, self.H)
        self.refused = None
        if fmt is None:
            self.refused = (f"its picture is stored as {self.pix_fmt}, which cannot be filled without changing every "
                            "pixel of it")
        elif self.turn is None:
            self.refused = f"it is shown turned by {rot:g} degrees, and only quarter turns can be redacted here"
        else:
            try:
                redact.plan_streams(info, v, ())
            except vclip.Stop as e:
                self.refused = str(e)

    def stored(self, r):
        """A box (x0, y0, x1, y1) on the upright picture, in the stored picture's pixels."""
        x0, y0, x1, y1 = r
        W, H = self.W, self.H
        if self.turn == 90:                           # shown: the stored picture turned a quarter to the left
            return (W - y1, x0, W - y0, x1)
        if self.turn == 270:                          # ... to the right (a phone held upright)
            return (y0, H - x1, y1, H - x0)
        if self.turn == 180:
            return (W - x1, H - y1, W - x0, H - y0)
        return tuple(r)

    def upright(self, r):
        """A box in the stored picture's pixels, on the upright picture: `stored` undone."""
        x0, y0, x1, y1 = r
        W, H = self.W, self.H
        if self.turn == 90:
            return (y0, W - x1, y1, W - x0)
        if self.turn == 270:
            return (H - y1, x0, H - y0, x1)
        if self.turn == 180:
            return (W - x1, H - y1, W - x0, H - y0)
        return tuple(r)

    def snap(self, r):
        """The box on the upright picture that the copy fills for a box drawn there: grown outward to the colour grid
        of the stored picture (2 pixels for most videos), as `redact` grows it; None where nothing of it is inside."""
        a = redact.aligned(self.stored(r), self.W, self.H, self.sx, self.sy)
        return None if a is None else self.upright(a)

    def box(self, r):
        """`redact.Box` for a box on the upright picture (already snapped): the stored pixels, on every frame."""
        x0, y0, x1, y1 = redact.aligned(self.stored(r), self.W, self.H, self.sx, self.sy)
        return redact.Box(x0, y0, x1 - x0, y1 - y0)


def video_folder(window):
    """The video's own results folder, where `mcdonald redact` writes: the segment's folder's parent when a segment of
    it is open (`segments`)."""
    from . import segments
    base = Path(window.several_base())
    return base.parent if segments.NAME.match(base.name) else base


# the sound of the copy: (what `sound()` gives, the button's words, its tooltip). Jacob's words (2026-12-04): "full
# sound, mute, and tone"
SOUND = (("keep", "Full sound", "the sound is copied as it is, bit for bit"),
         ("mute", "Mute", "the whole video's sound is silent in the copy"),
         ("tone", "Tone", "a steady tone replaces the whole video's sound, to show that it was redacted"))


def command_line(video, boxes, folder, drop=(), viewing=False, note="", sound="keep"):
    """The same job from a terminal, as a person would type it there."""
    args = ["mcdonald", "redact", str(video)] + [a for b in boxes for a in ("--box", f"{b.x},{b.y},{b.w},{b.h}")]
    args += {"mute": ["--mute", "all"], "tone": ["--tone", "all"]}.get(sound, [])
    args += [a for d in drop for a in ("--drop", d)] + (["--viewing-copy"] if viewing else [])
    args += (["--note", note] if note else []) + ["--out", str(folder)]
    return subprocess.list2cmdline(args) if os.name == "nt" else shlex.join(args)


def size_said(n):
    return f"{n / 2 ** 30:.1f} GB" if n >= 2 ** 30 else f"{n / 2 ** 20:.1f} MB" if n >= 2 ** 20 else f"{n / 2 ** 10:.0f} KB"


def conclusion(fields):
    """(only the boxes changed, the sentence that says so first): `redact.concluded`."""
    return redact.concluded(fields)


VIEWING_FIRST = True          # the tick for a viewing copy starts ticked: the copy most people will watch


class RedactCard(QtWidgets.QFrame):
    """The card, in the right column, for the video that is open. `boxes` are the boxes drawn, on the upright picture
    and on the colour grid, in the order drawn; `items` their pictures on the video."""
    step = QtCore.Signal(int, int, int)               # 0 writing / 1 checking, frames done, frames
    done = QtCore.Signal(object)                      # (record, Found, record's path), or the exception that ended it

    def __init__(self, window):
        super().__init__()
        from .mark_qt import ACCENT, PRIMARY, QUIET, heading
        self.window_, self.boxes, self.items = window, [], []
        self.video = Path(window.video_path())
        self.thread_, self.stop_, self.busy, self.written = None, threading.Event(), None, None
        self.setObjectName("redact")
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum)
        self._accent, self._styles = ACCENT, (PRIMARY, QUIET)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(6)
        self.head = heading(TITLE, 1.1)
        lay.addWidget(self.head)
        # what the last redaction found, under the heading: what was concluded comes first (filled by `said`; the
        # introduction goes while it is shown, as the sound's card's does once the sound is read). The rest folds
        # under More, closed (Jacob, 2026-12-03): `more`, `details`
        self.result_box = QtWidgets.QWidget()
        self.result = QtWidgets.QVBoxLayout(self.result_box)
        self.result.setContentsMargins(0, 0, 0, 4)
        self.result.setSpacing(4)
        self.result_box.hide()
        self.more, self.details = None, None
        lay.addWidget(self.result_box)
        self.show_it = QtWidgets.QPushButton("View the files")
        self.show_it.setToolTip("open the folder that holds the redacted video and the files beside it")
        self.show_it.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.show_it.setAutoDefault(False)
        self.show_it.clicked.connect(self.open_folder)
        self.show_it.hide()
        lay.addWidget(self.show_it)
        try:
            self.picture = Picture(self.video)
        except (vclip.Stop, OSError, ValueError, KeyError) as e:
            self.picture = None
            refused = str(e)
        else:
            refused = self.picture.refused
            if refused is None and tuple(self.picture.shown) != (window.clip.W, window.clip.H):
                refused = (f"the window shows it {window.clip.W} by {window.clip.H} pixels, and its file stores "
                           f"{self.picture.W} by {self.picture.H}")
        self.refused = refused
        # one sentence, as the other cards have (Jacob, 2026-12-03); the rest is said where it matters: the whole video
        # in the wait's card and the menu's help, nothing else changed and the copy's size in the result
        self.intro = _small("Drag a box over each part of the picture to black out in a copy of the whole video.")
        lay.addWidget(self.intro)
        self.refusal = _small(f"This video cannot be redacted here: {refused}." if refused else "", WARN)
        self.refusal.setVisible(bool(refused))
        lay.addWidget(self.refusal)
        self.draw_button = QtWidgets.QPushButton("Draw a box")
        self.draw_button.setStyleSheet(QUIET)
        self.draw_button.setToolTip("the next drag on the video draws a box to black out")
        self.draw_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.draw_button.setAutoDefault(False)
        self.draw_button.clicked.connect(self.draw)
        lay.addWidget(self.draw_button)
        self.list_box = QtWidgets.QVBoxLayout()
        self.list_box.setContentsMargins(0, 0, 0, 0)
        self.list_box.setSpacing(2)
        lay.addLayout(self.list_box)
        # the sound of the copy: as it is, silent, or a tone in its place (Jacob, 2026-12-04); no row with no sound
        self.sound_label = _small("Sound in the copy:", None)
        lay.addWidget(self.sound_label)
        self.sound_row = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(self.sound_row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        self.sound_why = self._sound_refusals(refused)
        self.sound_buttons, self.sound_group = {}, QtWidgets.QButtonGroup(self)
        for key, words, tip in SOUND:
            b = QtWidgets.QRadioButton(words)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            why = (self.sound_why or {}).get(key)
            b.setToolTip(f"not here, since {why}" if why else tip)
            b.setChecked(key == "keep")
            b.toggled.connect(lambda on=False: on and self._changed())
            self.sound_group.addButton(b)
            self.sound_buttons[key] = b
            h.addWidget(b)
        h.addStretch(1)
        lay.addWidget(self.sound_row)
        for w in (self.sound_label, self.sound_row):
            w.setVisible(self.sound_why is not None and not refused)
        # what else the file carries, each with a tick that leaves it out; what was redacted; a copy for viewing
        self.carried_, self.ticks = [], []
        if not refused:
            try:
                self.carried_ = redact.carried_items(self.picture.info, redact.main_video(self.picture.info))
            except (vclip.Stop, KeyError, ValueError):
                self.carried_ = []
        self.also = _small("Metadata in the file, tick to remove:", None)
        lay.addWidget(self.also)
        for item in self.carried_:
            row, tick = _tick(item["said"] + (f": {item['values']}" if item["values"] else ""), item["first"],
                              "ticked, it is left out of the copy")
            tick.toggled.connect(lambda _=False: self._changed())
            self.ticks.append(tick)
            lay.addWidget(row)
        self.also.setVisible(bool(self.carried_))
        self.note_label = _small("Describe what was redacted, for the note released with the copy:", None)
        lay.addWidget(self.note_label)
        self.note = QtWidgets.QPlainTextEdit()
        self.note.setPlaceholderText("For example: Box 1 hides the sensor's position.")
        self.note.setToolTip("what each box hides, in your own words, for the note beside the copy")
        self.note.setTabChangesFocus(True)
        line = self.note.fontMetrics().lineSpacing()
        self.note.setFixedHeight(int(3 * line + 14))
        self.note.textChanged.connect(self._changed)
        lay.addWidget(self.note)
        # the redacted copy keeps every pixel: about ten times the original's size, and the players built into Windows
        # and macOS may not play it (lossless H.264 is the High 4:4:4 Predictive profile)
        row, self.viewing = _tick("Also make a smaller copy for viewing: it plays anywhere, but is not exact",
                                  VIEWING_FIRST, "the redacted copy keeps every pixel, so it is large and plays in fewer "
                                  "players")
        self.viewing.toggled.connect(lambda _=False: self._changed())
        lay.addWidget(row)
        for w in (self.note_label, self.note, row):
            w.setVisible(not refused)
        self.go = QtWidgets.QPushButton("Redact")
        self.go.setStyleSheet(PRIMARY)
        self.go.setToolTip("write a copy of the whole video with what is chosen here, then check it")
        self.go.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.go.setAutoDefault(False)
        self.go.setMinimumHeight(32)
        self.go.clicked.connect(self.start)
        lay.addWidget(self.go)
        self.step.connect(self._step)
        self.done.connect(self._done)
        self._look(False)
        self._say_boxes()

    def _sound_refusals(self, refused):
        """{"mute": why the sound cannot be made silent in place, or None; "tone": the same for the tone}, or None
        when the video has no sound (or cannot be redacted at all). The copy's file type is the one `redact` chooses
        when there are boxes: a picture only FFV1 takes goes to a QuickTime file from an MP4, and from other
        containers to a Matroska file, whose sound is not changed here."""
        if refused or self.picture is None:
            return None
        info = self.picture.info
        if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
            return None
        suffix = self.video.suffix.lower() or ".mp4"
        try:
            _, suffix = redact.choose_codec(redact.main_video(info), self.picture.pix_fmt, None, suffix)
        except vclip.Stop:
            pass
        return {"mute": redact.sound_refusal(info, suffix), "tone": redact.sound_refusal(info, suffix, tone=True)}

    def sound(self):
        """What the copy's sound is to be: "keep" (as it is), "mute" or "tone"."""
        if not self.sound_why:
            return "keep"
        return next((k for k, b in self.sound_buttons.items() if b.isChecked() and not self.sound_why.get(k)), "keep")

    def set_sound(self, key):
        """Choose Full sound, Mute or Tone, as a click on its button does."""
        self.sound_buttons[key].click()

    # -- the look: teal while there is something to do, a tick and grey once the copy is written and checked
    def _look(self, finished):
        self.finished = finished
        self.head.setText(f"✓ {TITLE}" if finished else TITLE)
        border = "#34343a" if finished else self._accent
        self.setStyleSheet(f"QFrame#redact {{ border: 1px solid {border}; border-radius: 8px; }}")
        primary, quiet = self._styles
        self.go.setStyleSheet(quiet if finished else primary)
        self.show_it.setStyleSheet(quiet)

    def _changed(self):
        """The boxes changed: the card is to do again, and what the last redaction found gives way to the
        introduction (the copy it wrote stays where it is until the next replaces it)."""
        self._look(False)
        self.result_box.hide()
        self.show_it.hide()
        self.intro.show()
        self._say_boxes()

    # -- the boxes
    def draw(self):
        """The next drag on the video is a box (`QtMarker.start_boxing`)."""
        if self.refused or self.running():
            return
        self.window_.start_boxing(self)

    def snap(self, r):
        return self.picture.snap(r) if self.picture is not None else None

    def add(self, box):
        """A box drawn on the video (upright pixels, on the colour grid): listed, and drawn black on the video."""
        from .mark_qt import Blackout
        if self.running():
            return
        self.boxes.append(tuple(box))
        item = Blackout(box, len(self.boxes))
        self.window_.view.scene().addItem(item)
        self.items.append(item)
        self._changed()

    def remove(self, i):
        if self.running() or not 0 <= i < len(self.boxes):
            return
        del self.boxes[i]
        item = self.items.pop(i)
        if item.scene() is not None:
            item.scene().removeItem(item)
        for k, it in enumerate(self.items):            # numbered as listed
            it.number = k + 1
            it.update()
        self._changed()

    def _say_boxes(self):
        from .mark_qt import QUIET
        while self.list_box.count():
            w = self.list_box.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
        for i, (x0, y0, x1, y1) in enumerate(self.boxes):
            row = QtWidgets.QWidget()
            h = QtWidgets.QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            lab = QtWidgets.QLabel(f"Box {i + 1}: {x1 - x0} × {y1 - y0} pixels, its top left corner at ({x0}, {y0})")
            lab.setWordWrap(True)
            lab.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
            h.addWidget(lab, 1)
            b = QtWidgets.QPushButton("Remove")
            b.setStyleSheet(QUIET)
            b.setToolTip("take this box away")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setAutoDefault(False)
            b.setEnabled(not self.running())
            b.clicked.connect(lambda _=False, i=i: self.remove(i))
            h.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
            self.list_box.addWidget(row)
        n = len(self.boxes)
        for w in (*self.ticks, self.viewing, self.note):
            w.setEnabled(not self.running())
        for key, b in self.sound_buttons.items():     # greyed where this video's sound cannot be changed in place
            b.setEnabled(not self.running() and not (self.sound_why or {}).get(key))
        self.draw_button.setText("Draw another box" if n else "Draw a box")
        self.draw_button.setEnabled(not self.refused and not self.running())
        self.go.setEnabled((bool(n) or self.sound() != "keep") and not self.refused and not self.running())

    # -- the job
    def running(self):
        return self.thread_ is not None and self.thread_.is_alive()

    def paths(self):
        """(the folder; the copy, its suffix as the original's until `redact` chooses; the copy's name until it is
        checked; the record): where `mcdonald redact` writes them."""
        folder, tag, suffix = video_folder(self.window_), self.window_.ms.tag, self.video.suffix.lower() or ".mp4"
        return (folder, folder / f"{tag}_redacted{suffix}", folder / f"{tag}_redacting{suffix}",
                folder / f"{tag}_redaction.json")

    def chosen(self):
        """(the --drop values the ticks ask for, whether to make a viewing copy, what was redacted in the note)."""
        drop = [d for item, tick in zip(self.carried_, self.ticks) if tick.isChecked() for d in item["drop"]]
        return drop, self.viewing.isChecked(), self.note.toPlainText().strip()

    def start(self):
        """Redact: the whole original file, in a thread, behind a wait's card that counts its frames."""
        from .mark_qt import BusyCard, show_busy
        sound = self.sound()
        if self.running() or (not self.boxes and sound == "keep") or self.refused:
            return None
        self.window_.stop_boxing()
        folder, out, passing, record = self.paths()
        boxes = [self.picture.box(b) for b in self.boxes]
        drop, viewing, note = self.chosen()
        mutes = {"mute": [(0, None, "silence")], "tone": [(0, None, "tone")]}.get(sound, [])
        view, note_path = folder / f"{out.stem}_viewing_copy.mp4", folder / f"{record.stem}_note.txt"
        self.command = command_line(self.video, boxes, folder, drop, viewing, note, sound)
        n = len(boxes)
        heard = {"mute": " Its sound is made silent.", "tone": " A tone takes the place of its sound."}.get(sound, "")
        doing = (f"Filling {n} box{'es' if n != 1 else ''} on every frame of {self.video.name}, and writing a copy that "
                 f"keeps every other pixel.{heard}" if n else
                 f"Writing a copy of {self.video.name} with its picture as it is.{heard}")
        self.busy = BusyCard(self.window_, "Redacting", f"{doing} Then the copy is checked against the original.",
                             0, fmt="%v of %m frames", command="redact")
        self.busy.cancel_button.setToolTip("stop, and write nothing")
        self.busy.cancel_button.clicked.connect(self.stop)
        show_busy(self.window_, self.busy)
        self.stop_ = threading.Event()
        self.result_box.hide()
        self.show_it.hide()
        video, stop, step, done = self.video, self.stop_, self.step, self.done

        def job():
            try:
                folder.mkdir(parents=True, exist_ok=True)
                rec = redact.redact(video, boxes, passing, mutes=mutes, drop=drop, note=note,
                                    progress=lambda k, m: step.emit(0, k, m), stop=stop)
                made = Path(rec["output"])
                try:
                    found = redact.check(video, made, rec, progress=lambda k, m: step.emit(1, k, m), stop=stop)
                    final = out.with_suffix(made.suffix)
                    if viewing:                         # made from the checked copy, named for it, before either is named
                        rec["viewing_copy"] = redact.viewing_copy(made, view, progress=lambda k, m: step.emit(2, k, m),
                                                                  stop=stop, of=final.name)
                    made.replace(final)                # checked: under its own name, in place of any copy before it
                except BaseException:
                    made.unlink(missing_ok=True)
                    raise
                if not viewing:
                    view.unlink(missing_ok=True)       # one from an earlier redaction would not match this copy
                rec["output"] = found.fields["copy"] = str(final)
                rec["check"] = found.fields
                record.write_text(json.dumps(redact.released(rec), indent=1, default=str))
                note_path.write_text(redact.note_text(rec), encoding="utf-8")
                got = (rec, found, record)
            except BaseException as e:                # whatever it is goes to the card, not to a dead thread
                got = e
            try:
                done.emit(got)
            except RuntimeError:                       # the window went meanwhile
                pass
        self.thread_ = threading.Thread(target=job, daemon=True, name="mcdonald-redact")
        self.thread_.start()
        self._say_boxes()
        return self.thread_

    def stop(self, wait=0.0):
        """Cancel: the job stops within about half a second and leaves nothing (`redact.Cancelled`). `wait` seconds at
        most for it, as the window closes."""
        self.stop_.set()
        if self.busy is not None and not self.busy.done:
            self.busy.label.setText("Stopping: what was written so far is being removed.")
        if wait and self.thread_ is not None:
            self.thread_.join(wait)

    @QtCore.Slot(int, int, int)
    def _step(self, phase, k, n):
        b = self.busy
        if b is None or self.stop_.is_set():
            return
        if b.maximum() != n or phase != getattr(b, "phase_", 0):
            b.bar.setRange(0, n)
            b.phase_ = phase
            if phase == 1:
                b.label.setText("Checking the copy against the original, frame by frame: every pixel outside the boxes, "
                                "each frame's time, and the sound.")
            elif phase == 2:
                b.label.setText("Making the copy for viewing: smaller, and not exact.")
        b.setValue(k)

    @QtCore.Slot(object)
    def _done(self, got):
        if self.busy is not None:
            self.busy.close()
            self.busy = None
        self.thread_ = None
        self._say_boxes()
        if isinstance(got, redact.Cancelled):
            self._said(("Stopped. Nothing was written, and a copy made before is as it was.", MUTED))
            return
        if isinstance(got, BaseException):
            self._said((f"It could not be redacted: {got}", WARN))
            return
        rec, found, record = got
        self.written = (Path(rec["output"]), record)
        self.said(rec, found.fields, record)

    def _said(self, first, rest=(), open_=False):
        """`first` -- (text, colour) -- under the heading, and the lines of `rest` folded under More (shown when
        `open_`): what was concluded is all the card shows until More is pressed (Jacob, 2026-12-03)."""
        from .mark_qt import folding_button
        while self.result.count():
            w = self.result.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
        self.more, self.details = None, None

        def label(text, colour):
            lab = _small(text, colour)
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            return lab
        lab = label(*first)
        if rest:
            f = lab.font()
            f.setBold(True)
            lab.setFont(f)
        self.result.addWidget(lab)
        if rest:
            self.details = QtWidgets.QWidget(self.result_box)   # its parent first: shown open, it stays shown
            box = QtWidgets.QVBoxLayout(self.details)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(4)
            for text, colour in rest:
                box.addWidget(label(text, colour))
            self.more = folding_button("More", self.details, open_)
            self.more.setToolTip("what the check found, what else the file carries, and where the copy is")
            self.result.addWidget(self.more)
            self.result.addWidget(self.details)
        self.intro.hide()
        self.result_box.show()

    def said(self, rec, fields, record):
        """What the redaction found, conclusion first: whether only the boxes changed. Folded under More, closed when
        only the boxes changed and open when not (its sentence sends the reader to them): what the check found, line by
        line; what else the file carries; where the copy and its record are, and how big the copy is; the command."""
        ok, first = conclusion(fields)
        hows = {m.get("how", "silence") for m in rec.get("mutes", [])}
        if ok and hows:                               # the sound, as chosen: silent, or a tone in its place
            first += " A tone is in place of the sound." if hows == {"tone"} else " The sound is silent."
        if ok and rec.get("left_out"):
            first += " Left out, as ticked: " + "; ".join(rec["left_out"]) + "."
        lines = [(ln, None) for ln in redact.said(fields)]
        kept = rec.get("carried_values", rec.get("carried", []))
        if kept:
            lines.append(("Also in the file, and kept as it was. Look at these before the copy goes out:", WARN))
            lines += [(f"• {c}", WARN) for c in kept]
        for s, why in rec.get("streams_left_out", []):
            lines.append((f"Left out of the copy: stream {s}, {why}.", MUTED))
        here = lambda name: Path(name) if Path(name).is_absolute() else Path(record).parent / Path(name).name  # noqa: E731
        copy = here(rec["output"])                     # a record from disk names its files alone, beside it
        size, was = copy.stat().st_size, self.video.stat().st_size
        view = rec.get("viewing_copy")
        view_said = (f", a smaller copy for viewing, {Path(view['file']).name} ({size_said(here(view['file']).stat().st_size)},"
                     " not exact)" if view else "")
        note = record.with_name(f"{record.stem}_note.txt")
        lines.append((f"Written: {copy.name} ({size_said(size)}, where the original is {size_said(was)}){view_said}, "
                      f"the note to release with it, {note.name}, and its record {record.name}, in {copy.parent}.", MUTED))
        self._said((("✓ " if ok else "⚠ ") + first, GOOD if ok else WARN), lines, open_=not ok)
        tech = QtWidgets.QLabel(f"The same from a terminal:\n{self.command}")
        tech.setObjectName("technical")               # the command line's words, which the plain-words test passes by
        tech.setWordWrap(True)
        tech.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        tech.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        tech.setStyleSheet(f"color: {MUTED};")
        tech.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self.details.layout().addWidget(tech)
        self.show_it.show()
        self._say_boxes()
        self._look(ok)

    def lines(self):
        """The result's words, as shown: for the tests and an agent."""
        return [w.text() for w in self.result_box.findChildren(QtWidgets.QLabel)]

    def open_folder(self):
        if self.written:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(self.written[0].parent.resolve())))

    def clear(self):
        """The video goes: its boxes come off the view, and a job under way is stopped."""
        self.stop(wait=5.0)
        for item in self.items:
            if item.scene() is not None:
                item.scene().removeItem(item)
        self.items = []


def _tick(text, ticked, tip):
    """(a row, its tick box): a tick box with its words beside it, wrapped to the card's width (a QCheckBox's own text
    does not wrap); a click on the words ticks it too."""
    row = QtWidgets.QWidget()
    h = QtWidgets.QHBoxLayout(row)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(6)
    tick = QtWidgets.QCheckBox()
    tick.setChecked(bool(ticked))
    tick.setToolTip(tip)
    tick.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    lab = _small(text, None)
    lab.setToolTip(tip)
    lab.mousePressEvent = lambda e: tick.isEnabled() and tick.toggle()
    h.addWidget(tick, 0, Qt.AlignmentFlag.AlignTop)
    h.addWidget(lab, 1)
    return row, tick


def _small(text, colour=MUTED):
    lab = QtWidgets.QLabel(text)
    lab.setWordWrap(True)
    lab.setTextFormat(Qt.TextFormat.PlainText)
    lab.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
    if colour:
        lab.setStyleSheet(f"color: {colour};")
    return lab
