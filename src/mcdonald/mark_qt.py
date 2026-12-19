"""`mcdonald mark`, the Qt window — for finding the object, not only marking it.

The matplotlib window (`mark.Marker`) is enough when you already know which
twenty frames the object is in. This one is for the clip you have not seen:
scrub the whole of it on a timeline, play it at true speed, open an overview of
every part of it at once, ask the detector which compact sources it sees, and
mark under a loupe. Then press `l` and watch what the linker makes of the marks:
the automatic track is drawn over the clip as it grows, which is where "did it
lock onto the object?" ought to be answered -- in front of the person who knows
which thing the object is, before anything is built on the track.

It is a second shell over the same `MarkSet`. Everything that matters lives
there, both windows save through `mark.save_all`, and tests/test_gui.py runs
one list of checks against both, so the two cannot drift apart unnoticed.

Three things carry over from the matplotlib window on purpose.

- Frames are lossless PNGs named by absolute frame number. There is no video
  element here and there must never be one: playback is those same PNGs shown
  against a clock, so the frame on screen is frame n by construction.
- Coordinates are the package's: pixel centres at integers, as numpy indexes
  them and imshow draws them. A Qt scene would put pixel (0, 0) over [0, 1), so
  the pixmap is offset by half a pixel and scene coordinates *are* image
  coordinates. tests/test_gui.py pins this against the rendered pixels.
- Time is (n - 1) / fps, with fps the exact rational.

Playback. A lossless 1080p frame takes about 50 ms to decode and lasts 33, so
frames are decoded ahead of the cursor on several threads (`FrameStore`). The
clock decides which frame is due; if decoding falls behind, frames are skipped
rather than time stretched, and the status bar says how many.

PySide6 only, which is LGPL. PyQt is GPL or commercial, and importing it here
would choose the package's licence before anyone had decided it.

The keys are rows of `actions.ACTIONS`, and so are the menus: every row is a
QAction with its shortcut, which is how someone with only this window finds out
what it can do. Help -> Keys lists them with the mouse.
"""
import gc
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import OrderedDict
from functools import lru_cache
from concurrent.futures import CancelledError, ThreadPoolExecutor
from fractions import Fraction
from html import escape
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from . import __released__, __version__, actions, autolink, catalog, progress, segments, several, share, storage
from . import forensics as vf
from .clip import Declined
from .actions import SNAP_PX
from .mark import CLASSES, COLOURS, LINKED, MarkSet, save_all, seed_text, status_line
from .reel import Reel

MASKS = autolink.MASKS                             # one sentence, wherever that wait is met
FOLLOW_SHORT = {"masks": "Static masks", "scale": "Spot size"}   # step 2's line; the linking stage says its own
# what each of the bars of steps 1 and 2 is for, in the tooltip of the jewels under them (Jewels)
PART_WORDS = {"masks": "Working out which parts of the picture never change",
              "search": "Looking for what moves against the background",
              "scale": "Choosing the spot size from the marks",
              "follow": "Following it from frame to frame"}
AUTO = "#f2f0e9"                                  # the automatic track: never a class colour, those are hand marks
DISPUTED = "#eda100"                              # where its forward and backward links disagree
OBJECTS = ["#4fd1c5", "#e8a23a", "#c792ea", "#82aaff", "#f78c6c", "#c3e88d"]    # several objects' tracks: one colour each, by number

MUTED = "#898781"             # text that helps but is not the point: guidance, hints
ACCENT = "#4fd1c5"            # the icon's teal: what to do next, what is done, what is chosen -- the one accent
PRIMARY = (f"QPushButton {{ background: {ACCENT}; color: #0b1a1c; font-weight: bold; padding: 6px 14px; border-radius: 5px; "
           "border: none; } QPushButton:hover { background: #7fe3d8; } QPushButton:disabled { background: #2d4a4a; color: #7a8a8a; }")
DISABLED = "#6b6a66"          # what cannot be used now: greyed out
QUIET = f"QPushButton {{ padding: 6px 14px; }} QPushButton:disabled {{ color: {DISABLED}; }}"   # a button that is not the thing to do now
DIM_ACCENT = "#2c5a5e"        # the teal, quietly: a frame round something to do that is not the main thing
# a thing to do beside the main one: the teal in an outline, not a fill (Jacob, 2026-10-22: "Measure the sound" "a more
# subdued color so that it looks secondary to the main 'Measure the object' feature")
SECONDARY = (f"QPushButton {{ background: transparent; color: {ACCENT}; border: 1px solid {DIM_ACCENT}; padding: 6px 14px; "
             f"border-radius: 5px; }} QPushButton:hover {{ background: #16262a; border-color: {ACCENT}; }} "
             f"QPushButton:disabled {{ color: {DISABLED}; }}")
COMMAND_FILL = "#5c6bc0"      # the oval that names a command (Command): a colour of its own, not the teal of what to do next
SPEEDS = [Fraction(1, 8), Fraction(1, 4), Fraction(1, 2), Fraction(1), Fraction(2), Fraction(4)]
RGB32 = QtGui.QImage.Format.Format_RGB32


class Style(QtWidgets.QProxyStyle):
    """Fusion, with one thing changed: no icons on dialog buttons. On a Linux desktop the platform theme puts
    its own pictures on OK, Cancel, Save (a red circle, a green tick) that nothing else in the window has; the
    segment chooser stripped its own, and the alerts, the catalog prompt and the unsaved-marks question still
    wore them (2026-10-09). One hint covers every QDialogButtonBox, QMessageBox and QInputDialog."""

    def styleHint(self, hint, option=None, widget=None, data=None):
        if hint == QtWidgets.QStyle.StyleHint.SH_DialogButtonBox_ButtonsHaveIcons:
            return 0
        return super().styleHint(hint, option, widget, data)


def application():
    """The QApplication, made on first use. Dark, so that the frame is the
    brightest thing on the screen: a white surround costs contrast on exactly
    the frames that matter, a faint object on a night sky."""
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication(sys.argv[:1])
        app.setApplicationName("mcdonald")
        app.setStyle(Style("Fusion"))
        pal, c = QtGui.QPalette(), QtGui.QColor
        for role, col in (("Window", "#1d1d1f"), ("WindowText", "#dddddd"), ("Base", "#141415"),
                          ("AlternateBase", "#1d1d1f"), ("Text", "#dddddd"), ("Button", "#2a2a2d"),
                          ("ButtonText", "#dddddd"), ("ToolTipBase", "#2a2a2d"), ("ToolTipText", "#dddddd"),
                          ("Highlight", ACCENT), ("HighlightedText", "#0b1a1c"), ("PlaceholderText", "#898781")):
            pal.setColor(getattr(QtGui.QPalette.ColorRole, role), c(col))
        for role in ("WindowText", "Text", "ButtonText"):      # set above for every state alike, so a control that could not
            pal.setColor(QtGui.QPalette.ColorGroup.Disabled,    # be used looked like one that could: a menu's Undo with nothing
                         getattr(QtGui.QPalette.ColorRole, role), c(DISABLED))     # to undo, Preferences' GPU with none (2026-10-19)
        app.setPalette(pal)
        app.setWindowIcon(icon())
        if sys.platform == "win32":             # else the taskbar shows Python's icon, not the window's
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("bmsis.mcdonald")
            except (AttributeError, OSError):
                pass
        app.collector = Collector(app)
    return app


class Collector(QtCore.QObject):
    """Python's cycle collector, run in the window's own thread and nowhere else (2026-10-15). Left to itself it runs
    in whichever thread happens to be allocating, and frees there every widget caught in a reference cycle -- a closed
    page with an attribute that refers back to it. Measure's thread allocates the most, so that is where it ran; a Qt
    widget destroyed outside the thread that made it is a crash. 0.2.19's Preferences page was such a cycle, and the
    Mac runner crashed in three runs of three, right after the track sheet's answer (SIGBUS; SIGABRT after "QObject:
    shared QObject was deleted directly", "Pure virtual function called"; SIGSEGV), at the step where Windows had been
    crashing now and then since 0.2.15. So automatic collection is off while there is a window, and this timer does
    what it would have done, with its thresholds, from the window's thread -- as pyqtgraph does, for the same reason."""

    def __init__(self, parent, interval_ms=1000):
        super().__init__(parent)
        self.threshold = gc.get_threshold()
        gc.disable()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(interval_ms)

    def check(self):
        c0, c1, c2 = gc.get_count()
        if c0 > self.threshold[0]:
            gc.collect(0)
            if c1 > self.threshold[1]:
                gc.collect(1)
                if c2 > self.threshold[2]:
                    gc.collect(2)


def icon():
    """mcdonald's icon (tools/make_icons.py), each size its own drawing: the small ones are
    bolder, as the large one blurs to nothing at 16 pixels."""
    got = QtGui.QIcon()
    for png in sorted((Path(__file__).parent / "icons").glob("mcdonald-[0-9]*.png")):
        got.addFile(str(png))
    return got


def native_keys(keys):
    """A key list as this platform draws it: on macOS Qt's Ctrl is the command key."""
    if sys.platform != "darwin":
        return keys
    return keys.replace("ctrl+", "⌘").replace("shift+", "⇧")


def fit_to_screen(widget, w, h, share=0.9):
    """Size a window to what it wants, or to `share` of its screen where that is less. The main
    window was 1500 x 920 whatever the screen, and on a 1440 x 900 MacBook Air the panel of steps
    was off the right edge."""
    room = widget.screen().availableGeometry()
    widget.resize(min(w, int(room.width() * share)), min(h, int(room.height() * share)))


@lru_cache(maxsize=None)
def media_icon(kind, colour="#dddddd"):
    """The transport glyphs -- to the start, play, pause, to the end, stop -- drawn as shapes at
    64 px, so that they are sharp at any size on any screen (the style's are 16- and 32-pixel
    pictures, scaled; soft at 26 px, and on a Retina screen); the sound on or off, a speaker. And a bird in flight, its wings up,
    for the report's "Beats like a bird" (2026-10-12), and a speed dial with its needle low, for "Subsonic motion"
    (2026-10-22; sound's wavefronts round their source read as a © at 16 px), or past the limit, for "Supersonic
    motion", and an angle for "Indeterminate, angle needed" (the font's ∠ is thin and sits low): no font has to have
    them."""
    k = 64 / 24
    pm = QtGui.QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor(colour))
    P, R = QtCore.QPointF, QtCore.QRectF
    tri = lambda x0, x1: QtGui.QPolygonF([P(x0 * k, 4 * k), P(x1 * k, 12 * k), P(x0 * k, 20 * k)])
    if kind == "play":
        p.drawPolygon(tri(6, 20))
    elif kind == "pause":
        for x in (5, 14):
            p.drawRoundedRect(R(x * k, 4 * k, 5 * k, 16 * k), k, k)
    elif kind == "stop":
        p.drawRoundedRect(R(5 * k, 5 * k, 14 * k, 14 * k), 1.5 * k, 1.5 * k)
    elif kind == "start":
        p.drawRect(R(4 * k, 4 * k, 3 * k, 16 * k))
        p.drawPolygon(QtGui.QPolygonF([P(20 * k, 4 * k), P(8 * k, 12 * k), P(20 * k, 20 * k)]))
    elif kind == "end":
        p.drawPolygon(tri(4, 16))
        p.drawRect(R(17 * k, 4 * k, 3 * k, 16 * k))
    elif kind in ("sound", "mute"):                    # a speaker; its waves, or a cross for no sound
        p.drawPolygon(QtGui.QPolygonF([P(3 * k, 9 * k), P(7 * k, 9 * k), P(12 * k, 4 * k), P(12 * k, 20 * k),
                                       P(7 * k, 15 * k), P(3 * k, 15 * k)]))
        pen = QtGui.QPen(QtGui.QColor(colour), 2 * k)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "sound":
            for r in (4.0, 7.5):
                p.drawArc(R((12 - r) * k, (12 - r) * k, 2 * r * k, 2 * r * k), -50 * 16, 100 * 16)
        else:
            p.drawLine(P(15 * k, 8.5 * k), P(21 * k, 15.5 * k))
            p.drawLine(P(21 * k, 8.5 * k), P(15 * k, 15.5 * k))
    elif kind == "bird":                              # two wings, each a crescent, meeting at the body
        w = QtGui.QPainterPath(P(1 * k, 9 * k))
        w.cubicTo(P(5 * k, 4 * k), P(9.5 * k, 5 * k), P(12 * k, 12 * k))
        w.cubicTo(P(14.5 * k, 5 * k), P(19 * k, 4 * k), P(23 * k, 9 * k))
        w.cubicTo(P(18.5 * k, 7.5 * k), P(14.5 * k, 9.5 * k), P(12 * k, 17 * k))
        w.cubicTo(P(9.5 * k, 9.5 * k), P(5.5 * k, 7.5 * k), P(1 * k, 9 * k))
        p.drawPath(w)
    elif kind in ("subsonic", "supersonic"):          # a speed dial, the stretch past the limit heavier; its needle low, or past it
        dial = R(2.5 * k, 4 * k, 19 * k, 19 * k)     # centred at (12, 13.5), radius 9.5; angles in sixteenths of a degree
        pen = QtGui.QPen(QtGui.QColor(colour), 2 * k)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(dial, 52 * 16, 158 * 16)
        a = math.radians(150 if kind == "subsonic" else 15)   # the needle, 7 long
        p.drawLine(P(12 * k, 13.5 * k), P((12 + 7 * math.cos(a)) * k, (13.5 - 7 * math.sin(a)) * k))
        pen.setWidthF(3.2 * k)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        p.drawArc(dial, -30 * 16, 70 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(colour))
        p.drawEllipse(P(12 * k, 13.5 * k), 2.2 * k, 2.2 * k)
    elif kind == "angle":                             # two arms and the arc between them: "Indeterminate, angle needed"
        pen = QtGui.QPen(QtGui.QColor(colour), 2.2 * k)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(QtGui.QPolygonF([P(19.5 * k, 5 * k), P(4.5 * k, 19 * k), P(20 * k, 19 * k)]))
        pen.setWidthF(1.8 * k)
        p.setPen(pen)
        p.drawArc(R(-3.5 * k, 11 * k, 16 * k, 16 * k), 0, 43 * 16)    # radius 8 about the corner, across its 43 degrees
    p.end()
    return QtGui.QIcon(pm)


def qimage_from_rgb(a):
    """An H x W x 3 array as a QImage that owns its pixels."""
    a = np.ascontiguousarray(np.asarray(a).astype(np.uint8))
    h, w = a.shape[:2]
    return QtGui.QImage(a.data, w, h, 3 * w, QtGui.QImage.Format.Format_RGB888).convertToFormat(RGB32)


# ---- frames -----------------------------------------------------------------------------
class FrameStore(QtCore.QObject):
    """Decoded frames, a few seconds either side of where you are.

    Decoding runs on a small thread pool and both routes release the GIL, so it
    scales: measured on 1080p lossless PNGs, one thread gives 20 frames/s and
    four give 73. The cache is bounded in bytes, least recently used out first."""
    arrived = QtCore.Signal(int)
    thumb_arrived = QtCore.Signal(int, QtGui.QImage)

    def __init__(self, clip, budget_mb=768, workers=None):
        super().__init__()
        self.clip = clip
        self._on_disk = callable(getattr(clip, "path", None))
        self._pool = ThreadPoolExecutor(workers or min(6, max(1, progress.cpus() - 2)),
                                        thread_name_prefix="mcdonald-decode")
        self._lock = threading.RLock()
        self._have, self._pending = OrderedDict(), {}
        self._bytes, self._budget = 0, budget_mb * 2 ** 20

    def _decode(self, n):
        if self._on_disk:
            img = QtGui.QImage(str(self.clip.path(n)))
            if not img.isNull():
                return img if img.format() == RGB32 else img.convertToFormat(RGB32)
        return qimage_from_rgb(self.clip.rgb(n))

    def get(self, n):
        """Frame n, now: from the cache, from a decode already under way, or decoded here."""
        with self._lock:
            img = self._have.get(n)
            if img is not None:
                self._have.move_to_end(n)
                return img
            fut = self._pending.get(n)
        try:
            img = fut.result() if fut else self._decode(n)
        except CancelledError:
            img = self._decode(n)
        self._keep(n, img)
        return img

    def want(self, ns):
        """Decode these ahead, in this order, and drop queued work nobody wants any more."""
        ns = [n for n in ns if self.clip.n0 <= n <= self.clip.n1]
        with self._lock:
            for n, f in list(self._pending.items()):
                if n not in ns and f.cancel():       # cancelling runs _done here and now, which forgets it
                    self._pending.pop(n, None)
            for n in ns:
                if n not in self._have and n not in self._pending:
                    f = self._pending[n] = self._pool.submit(self._decode, n)
                    f.add_done_callback(lambda f, n=n: self._done(n, f))

    def _done(self, n, f):
        if f.cancelled() or f.exception() is not None:
            with self._lock:
                self._pending.pop(n, None)
            return
        self._keep(n, f.result())
        self.arrived.emit(n)

    def _keep(self, n, img):
        with self._lock:
            self._pending.pop(n, None)
            if n not in self._have:
                self._have[n] = img
                self._bytes += img.sizeInBytes()
            self._have.move_to_end(n)
            while self._bytes > self._budget and len(self._have) > 1:
                _, old = self._have.popitem(last=False)
                self._bytes -= old.sizeInBytes()

    def cached(self):
        with self._lock:
            return sorted(self._have)

    def thumb(self, n, width):
        """Frame n reduced to `width`, off the GUI thread; comes back through thumb_arrived."""
        def job():
            img = self._decode(n).scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
            self.thumb_arrived.emit(n, img)
        self._pool.submit(job)

    def close(self):
        self._pool.shutdown(wait=False, cancel_futures=True)


# ---- what is drawn over the frame -------------------------------------------------------
class Cross(QtWidgets.QGraphicsItem):
    """A mark: four arms with a gap at the centre, so that it points at the
    object without covering it. Constant size on screen whatever the zoom."""

    def __init__(self, x, y, colour, arms=(4, 14), width=2.0):
        super().__init__()
        self.xy, self._colour, self._arms, self._width = (x, y), QtGui.QColor(colour), arms, width
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.setPos(x, y)
        self.setZValue(10)

    def boundingRect(self):
        r = self._arms[1] + 3
        return QtCore.QRectF(-r, -r, 2 * r, 2 * r)

    def paint(self, p, option, widget=None):
        a, b = self._arms
        lines = [QtCore.QLineF(dx * a, dy * a, dx * b, dy * b) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        for pen in (QtGui.QPen(QtGui.QColor(0, 0, 0, 190), self._width + 2.5), QtGui.QPen(self._colour, self._width)):
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            p.drawLines(lines)


class Ring(QtWidgets.QGraphicsItem):
    """A detector candidate: a ring and its rank, 1 the strongest."""

    def __init__(self, x, y, rank, strength):
        super().__init__()
        self.xy, self._rank, self.strength = (x, y), rank, strength
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.setPos(x, y)
        self.setZValue(5)

    def boundingRect(self):
        return QtCore.QRectF(-14, -14, 60, 30)

    def paint(self, p, option, widget=None):
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for pen in (QtGui.QPen(QtGui.QColor(0, 0, 0, 170), 3.0), QtGui.QPen(QtGui.QColor("#f2f0e9"), 1.2)):
            p.setPen(pen)
            p.drawEllipse(QtCore.QPointF(0, 0), 11, 11)
        p.setPen(QtGui.QColor("#f2f0e9"))
        p.drawText(QtCore.QPointF(14, 4), str(self._rank))


class Box(QtWidgets.QGraphicsItem):
    """Where the automatic track puts the object on this frame. A box, so that it
    can never be mistaken for a hand mark, and open, so that the object shows."""
    HALF = 15

    def __init__(self, x, y, disputed=False, label="", colour=None):
        super().__init__()
        self.xy, self.disputed, self.label, self.colour = (x, y), disputed, label, colour
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.setPos(x, y)
        self.setZValue(8)

    def boundingRect(self):
        h = self.HALF + 3
        return QtCore.QRectF(-h, -h, 2 * h + 14, 2 * h)

    def paint(self, p, option, widget=None):
        h = self.HALF
        front = QtGui.QPen(QtGui.QColor(DISPUTED if self.disputed else self.colour or AUTO), 1.4,
                           Qt.PenStyle.DashLine if self.disputed else Qt.PenStyle.SolidLine)
        for pen in (QtGui.QPen(QtGui.QColor(0, 0, 0, 190), 3.5), front):
            p.setPen(pen)
            p.drawRect(QtCore.QRectF(-h, -h, 2 * h, 2 * h))
        if self.label:
            p.drawText(QtCore.QPointF(h + 3, -h + 9), self.label)


class Blackout(QtWidgets.QGraphicsRectItem):
    """A box to black out (File -> Redact this video…, `redact_qt`): filled solid black over the video, as the copy will
    have it, on every frame, with a thin line round it so that it shows on a dark picture too. `rect` is (x0, y0, x1, y1)
    in the video's pixels as shown, edges not centres: pixel (x, y) covers the scene from x - 0.5 to x + 0.5
    (`FrameView`). `number` is drawn in its corner, as the card lists it."""

    def __init__(self, rect, number=None, drawing=False):
        x0, y0, x1, y1 = rect
        super().__init__(QtCore.QRectF(x0 - 0.5, y0 - 0.5, x1 - x0, y1 - y0))
        self.rect_, self.number = tuple(rect), number
        self.setBrush(QtGui.QColor(0, 0, 0))
        pen = QtGui.QPen(QtGui.QColor(RULER if drawing else ACCENT), 1.5, Qt.PenStyle.DashLine if drawing else Qt.PenStyle.SolidLine)
        pen.setCosmetic(True)                         # a screen pixel wide at any zoom
        self.setPen(pen)
        self.setZValue(5)                             # over the frame, under the marks and the track's boxes

    def paint(self, p, option, widget=None):
        super().paint(p, option, widget)
        if self.number is not None:
            p.save()
            corner = p.transform().map(self.rect().topLeft())
            p.resetTransform()                        # the number at the screen's size, whatever the zoom
            p.setPen(QtGui.QColor(ACCENT))
            p.drawText(corner + QtCore.QPointF(4, 14), str(self.number))
            p.restore()


_BOX_CURSOR = []


def box_cursor():
    """The pointer while a box to black out is being drawn (Jacob, 2026-12-03, in place of the diagonal double arrow):
    a thin cross, white on a dark edge, whose centre is the pixel the drag starts on, and at its lower right a small
    black box with a white edge, which says what the drag draws. Drawn once, at twice the size for sharp screens."""
    if not _BOX_CURSOR:
        size, ratio, c = 32, 2.0, 11                  # its size and the cross's centre (the hot spot), in screen pixels
        pix = QtGui.QPixmap(int(size * ratio), int(size * ratio))
        pix.setDevicePixelRatio(ratio)
        pix.fill(Qt.GlobalColor.transparent)
        p = QtGui.QPainter(pix)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, False)
        arms = [QtCore.QLineF(c + 0.5, 1, c + 0.5, c - 2), QtCore.QLineF(c + 0.5, c + 3, c + 0.5, 2 * c),
                QtCore.QLineF(1, c + 0.5, c - 2, c + 0.5), QtCore.QLineF(c + 3, c + 0.5, 2 * c, c + 0.5)]
        for colour, width in ((QtGui.QColor(0, 0, 0, 200), 3.0), (QtGui.QColor("#ffffff"), 1.0)):
            p.setPen(QtGui.QPen(colour, width))
            p.drawLines(arms)
        p.setPen(QtGui.QPen(QtGui.QColor("#ffffff"), 1.0))
        p.setBrush(QtGui.QColor(0, 0, 0))
        p.drawRect(QtCore.QRectF(c + 5.5, c + 6.5, 13, 10))
        p.end()
        _BOX_CURSOR.append(QtGui.QCursor(pix, c, c))
    return _BOX_CURSOR[0]


RULER = "#ffd84a"             # a length measured on the video: yellow on a dark edge (paint_rule)


def paint_rule(p, a, b, text):
    """The ruler from `a` to `b` in the painter's own pixels, the screen's: a yellow line on a dark edge, a short bar across
    each end, and `text` (its length) on a dark label past the end it is being dragged to. Seen on sky, cloud, sea, a
    building or a thermal camera's dark: the teal line it was before "blended with the background" of a building against
    the sky, and the person did not see that it had measured anything (Ravi Kopparapu, on a Mac, 2026-10-26)."""
    p.save()
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length = math.hypot(dx, dy)
    ux, uy = (dx / length, dy / length) if length >= 1 else (0.7071, 0.7071)
    lines = [QtCore.QLineF(a, b)]
    if length >= 1:
        for c in (a, b):                              # the ends: 7 screen pixels either side, across the line
            lines.append(QtCore.QLineF(c.x() + 7 * uy, c.y() - 7 * ux, c.x() - 7 * uy, c.y() + 7 * ux))
    for colour, width in (("#000000", 6.0), (RULER, 2.5)):     # the dark edge first, the line on it
        pen = QtGui.QPen(QtGui.QColor(colour), width)
        if colour == "#000000":
            pen.setColor(QtGui.QColor(0, 0, 0, 200))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLines(lines)
    if text:
        font = p.font()
        font.setBold(True)
        p.setFont(font)
        r = QtCore.QRectF(p.fontMetrics().boundingRect(text)).adjusted(-6, -3, 6, 3)
        reach = max(r.width(), r.height()) / 2 + 10
        r.moveCenter(QtCore.QPointF(b.x() + ux * reach, b.y() + uy * reach))
        w, h = p.device().width(), p.device().height()  # kept on the screen, at an edge too
        r.moveLeft(max(2.0, min(r.left(), w - r.width() - 2)))
        r.moveTop(max(2.0, min(r.top(), h - r.height() - 2)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(0, 0, 0, 210))
        p.drawRoundedRect(r, 4, 4)
        p.setPen(QtGui.QColor(RULER))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
    p.restore()


class FrameView(QtWidgets.QGraphicsView):
    """The frame, with zoom about the cursor and pan. Reports presses in image coordinates."""
    pressed = QtCore.Signal(QtCore.QPointF, bool)             # where, in image coordinates, and whether shift was held
    hovered = QtCore.Signal(QtCore.QPointF)
    measured = QtCore.Signal(QtCore.QPointF, QtCore.QPointF)  # the ruler's two ends, in image coordinates
    boxed = QtCore.Signal(object)                             # a box drawn to black out: (x0, y0, x1, y1), `boxing`'s
    resized = QtCore.Signal()

    def __init__(self, w, h):
        super().__init__()
        self.W, self.H = w, h
        self.image_rect = QtCore.QRectF(-0.5, -0.5, w, h)
        sc = QtWidgets.QGraphicsScene(self)
        self.setScene(sc)
        self.pix = sc.addPixmap(QtGui.QPixmap())
        self.pix.setOffset(-0.5, -0.5)               # pixel centres at integers: see the module docstring
        # room to pan an edge of the frame to the middle of the window
        self.setSceneRect(self.image_rect.adjusted(-w / 2, -h / 2, w / 2, h / 2))
        self.setBackgroundBrush(QtGui.QColor("#0c0c0d"))
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTransformationAnchor(QtWidgets.QGraphicsView.ViewportAnchor.NoAnchor)
        self.setResizeAnchor(QtWidgets.QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._fitted, self._pan, self._pan_left = True, None, QtCore.QPointF()
        self.ruler, self._from, self._rule = False, None, None  # measuring a length: a drag, not a mark
        # drawing a box to black out (redact_qt): a drag, not a mark. `boxing` takes the pixels the drag covers,
        # (x0, y0, x1, y1) with x1 and y1 past the last, and gives the box that will be filled (grown to the picture's
        # colour grid), or None; the box is drawn as it will look while the drag goes on (`_drawing`)
        self.boxing, self._drawing, self._from_screen = None, None, None

    def draw_rule(self, a, b):
        """The ruler's line and its length, over the frame (`paint_rule`, as the screen draws it at any zoom); None, None
        takes it away."""
        self._rule = None if a is None else (QtCore.QPointF(a), QtCore.QPointF(b))
        self.viewport().update()

    def drawForeground(self, p, rect):
        super().drawForeground(p, rect)
        if self._rule is None:
            return
        a, b = self._rule
        p.save()
        p.resetTransform()                            # the screen's pixels: the line and its label as thick at any zoom
        paint_rule(p, self.to_view(a.x(), a.y()), self.to_view(b.x(), b.y()), f"{math.hypot(b.x() - a.x(), b.y() - a.y()):.1f} pixels")
        p.restore()

    # -- coordinates: through the float transform. mapToScene() takes whole pixels only
    def to_image(self, pos):
        return self.viewportTransform().inverted()[0].map(QtCore.QPointF(pos))

    def to_view(self, x, y):
        return self.viewportTransform().map(QtCore.QPointF(x, y))

    def magnification(self):
        return self.transform().m11()

    def visible(self):
        """(x0, x1, y0, y1) of the view in image coordinates."""
        a, b = self.to_image(QtCore.QPointF(0, 0)), self.to_image(QtCore.QPointF(self.viewport().width(), self.viewport().height()))
        return a.x(), b.x(), a.y(), b.y()

    def fit(self):
        self.fitInView(self.image_rect, Qt.AspectRatioMode.KeepAspectRatio)
        self._fitted = True
        self._resample()

    def zoom_by(self, f, about):
        """Scale by f, keeping the image point under viewport position `about` where it is."""
        f = float(np.clip(self.magnification() * f, 0.05, 64.0)) / self.magnification()
        was = self.to_image(about)
        self.scale(f, f)
        now = self.to_image(about)
        self.translate(now.x() - was.x(), now.y() - was.y())
        self._fitted = False
        self._resample()

    def _resample(self):
        # reduced, a frame is smoothed so that a two-pixel object survives the
        # decimation; enlarged, it is the clip's own pixels, never interpolated
        smooth = self.magnification() < 1.0
        self.pix.setTransformationMode(Qt.TransformationMode.SmoothTransformation if smooth
                                       else Qt.TransformationMode.FastTransformation)

    # -- events
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._fitted:
            self.fit()
        self.resized.emit()

    def wheelEvent(self, e):
        notches = e.angleDelta().y() / 120.0
        if notches:
            self.zoom_by(1.25 ** notches, e.position())
        e.accept()

    def mousePressEvent(self, e):
        left = e.button() == Qt.MouseButton.LeftButton
        if e.button() in (Qt.MouseButton.MiddleButton, Qt.MouseButton.RightButton) or \
                (left and e.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self._pan, self._pan_left = e.position(), QtCore.QPointF()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif left and self.boxing is not None:
            self._from, self._from_screen = self.to_image(e.position()), e.position()
        elif left and self.ruler:
            self._from = self.to_image(e.position())
            self.draw_rule(self._from, self._from)
        elif left:
            p = self.to_image(e.position())
            if self.image_rect.contains(p):
                self.pressed.emit(p, bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        e.accept()

    def mouseMoveEvent(self, e):
        if self._pan is not None:
            # scroll bars move in whole pixels; carry the remainder so a slow drag is not lost
            d = e.position() - self._pan + self._pan_left
            dx, dy = int(d.x()), int(d.y())
            self._pan, self._pan_left = e.position(), QtCore.QPointF(d.x() - dx, d.y() - dy)
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - dx)
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - dy)
            self._fitted = False
        elif self._from is not None and self.boxing is not None:
            self._show_drawing(self.box_of(self._from, self.to_image(e.position())))
        elif self._from is not None:
            self.draw_rule(self._from, self.to_image(e.position()))
        self.hovered.emit(self.to_image(e.position()))
        e.accept()

    def mouseReleaseEvent(self, e):
        if self._from is not None and self.boxing is not None and e.button() == Qt.MouseButton.LeftButton:
            a, b, self._from = self._from, self.to_image(e.position()), None
            moved = e.position() - self._from_screen
            self._show_drawing(None)
            if max(abs(moved.x()), abs(moved.y())) >= 4:  # a click is not a box: a drag of a few screen pixels at least
                box = self.box_of(a, b)
                if box is not None:
                    self.boxed.emit(box)
        elif self._from is not None and e.button() == Qt.MouseButton.LeftButton:
            a, b, self._from = self._from, self.to_image(e.position()), None
            self.draw_rule(a, b)
            self.measured.emit(a, b)
        self._pan = None
        # still drawing a box (a click, or a drag that moved the picture): its pointer stays
        self.setCursor(box_cursor() if self.boxing is not None else Qt.CursorShape.CrossCursor)
        e.accept()

    def keyPressEvent(self, e):
        e.ignore()                                   # the window owns the keys; a scroll area would eat the arrows

    def box_of(self, a, b):
        """The box a drag from `a` to `b` (scene points) fills: every pixel the dragged rectangle touches, inside the
        frame, then as `boxing` grows it; None where nothing of it is in the frame."""
        x0, x1 = sorted((a.x(), b.x()))
        y0, y1 = sorted((a.y(), b.y()))
        r = (max(0, math.floor(x0 + 0.5)), max(0, math.floor(y0 + 0.5)),
             min(self.W, math.ceil(x1 + 0.5)), min(self.H, math.ceil(y1 + 0.5)))
        if r[2] <= r[0] or r[3] <= r[1]:
            return None
        return self.boxing(r) if self.boxing is not None else r

    def _show_drawing(self, box):
        if self._drawing is not None:
            self.scene().removeItem(self._drawing)
            self._drawing = None
        if box is not None:
            self._drawing = Blackout(box, drawing=True)
            self.scene().addItem(self._drawing)


class Timeline(QtWidgets.QWidget):
    """The whole clip as a bar: where you are, where the marks are, what is decoded.

    With `trim` on (the range chooser's), the chosen part has a handle at each end, and a
    handle is dragged as a video editor's trim is: `trimmed(first, last)` as it moves, and
    `scrubbed` to the frame under it, so that the picture is the frame the part starts or
    ends on. Anywhere else on the bar still goes to that place."""
    scrubbed = QtCore.Signal(int)
    trimmed = QtCore.Signal(int, int)
    PAD = 10
    GRIP = 8                                          # pixels either side of an end that pick up its handle

    def __init__(self, n0, n1, fps):
        super().__init__()
        self.n0, self.n1, self.fps = n0, n1, fps
        self.n, self.marks, self.cached, self.linked, self.disputed = n0, {}, [], [], []
        self.part = None                              # (first, last) of a chosen part, drawn as a band: the range chooser's
        self.trim, self._dragging = False, None       # handles on the part's ends, and which one is held
        self.setFixedHeight(22 + 4 * len(CLASSES))
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def x_of(self, n):
        span = max(self.n1 - self.n0, 1)
        return self.PAD + (n - self.n0) / span * (self.width() - 2 * self.PAD)

    def n_at(self, x):
        span = max(self.n1 - self.n0, 1)
        f = (x - self.PAD) / max(self.width() - 2 * self.PAD, 1)
        return int(np.clip(round(self.n0 + f * span), self.n0, self.n1))

    def show_state(self, n, marks, cached, linked=(), disputed=()):
        self.n, self.marks, self.cached, self.linked, self.disputed = n, marks, cached, linked, disputed
        self.update()

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QtGui.QColor("#141415"))
        p.fillRect(QtCore.QRectF(self.PAD, 4, w - 2 * self.PAD, h - 8), QtGui.QColor("#232326"))
        px = max((w - 2 * self.PAD) / max(self.n1 - self.n0, 1), 1.0)
        if self.part:
            a, b = self.x_of(self.part[0]), self.x_of(self.part[1])
            band = QtGui.QColor(ACCENT)               # the one accent, faint: not a second colour for "chosen"
            band.setAlpha(70)
            p.fillRect(QtCore.QRectF(a, 4, max(b - a, 2.0), h - 8), band)
            if self.trim:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QtGui.QColor(ACCENT))
                for x in (a, b):
                    p.drawRoundedRect(QtCore.QRectF(x - 3, 1, 6, h - 2), 2, 2)
                p.setBrush(Qt.BrushStyle.NoBrush)
        for n in self.cached:                        # decoded and ready: what playback can show without waiting
            p.fillRect(QtCore.QRectF(self.x_of(n) - px / 2, h - 7, px, 3), QtGui.QColor("#4a4944"))
        for n in self.linked:                        # where the automatic track has the object: gaps show as gaps
            p.fillRect(QtCore.QRectF(self.x_of(n) - px / 2, 5, px, 4), QtGui.QColor(AUTO))
        for n in self.disputed:                      # and where its two links disagree
            p.fillRect(QtCore.QRectF(self.x_of(n) - max(px, 2) / 2, 4, max(px, 2), 6), QtGui.QColor(DISPUTED))
        for i, c in enumerate(CLASSES):
            for n in self.marks.get(c, {}):
                p.fillRect(QtCore.QRectF(self.x_of(n) - 1.5, 12 + 4 * i, 3, 3.4), QtGui.QColor(COLOURS[i]))
        p.setPen(QtGui.QPen(QtGui.QColor("#f2f0e9"), 1.4))
        x = self.x_of(self.n)
        p.drawLine(QtCore.QPointF(x, 1), QtCore.QPointF(x, h - 1))

    def _handle_at(self, x):
        """0 or 1 for the start's or the end's handle under x, or None; the nearer if both."""
        if not (self.trim and self.part):
            return None
        d = [abs(x - self.x_of(n)) for n in self.part]
        k = 0 if d[0] < d[1] or (d[0] == d[1] and x < self.x_of(self.part[0])) else 1
        return k if d[k] <= self.GRIP else None

    def _drag_to(self, n):
        a, b = self.part
        a, b = (min(n, b), b) if self._dragging == 0 else (a, max(n, a))
        self.trimmed.emit(a, b)
        self.scrubbed.emit(n if self._dragging == 0 else max(n, a))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._dragging = self._handle_at(e.position().x())
            if self._dragging is None:
                self.scrubbed.emit(self.n_at(e.position().x()))

    def mouseReleaseEvent(self, e):
        self._dragging = None

    def mouseMoveEvent(self, e):
        x = e.position().x()
        n = self.n_at(x)
        if e.buttons() & Qt.MouseButton.LeftButton:
            if self._dragging is not None:
                self._drag_to(n)
            else:
                self.scrubbed.emit(n)
        near = self._dragging is not None or self._handle_at(x) is not None
        self.setCursor(Qt.CursorShape.SizeHorCursor if near else Qt.CursorShape.ArrowCursor)
        what = "drag to move the segment's start" if self._handle_at(x) == 0 else \
            "drag to move the segment's end" if self._handle_at(x) == 1 else ""
        QtWidgets.QToolTip.showText(e.globalPosition().toPoint(),
                                    f"frame {n}, at {clock((n - 1) / self.fps)}" + (f" — {what}" if what else ""), self)


class Loupe(QtWidgets.QLabel):
    """The pixels under the cursor, enlarged and never interpolated, with the
    cursor's own position to a fraction of a pixel."""
    HALF, ZOOM = 10, 10

    def __init__(self):
        super().__init__()
        side = (2 * self.HALF + 1) * self.ZOOM
        self.setFixedSize(side, side)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # before the pointer has been over the video: not an empty black square, which read as broken
        blank = QtGui.QPixmap(side, side)
        blank.fill(QtGui.QColor("#141415"))
        p = QtGui.QPainter(blank)
        p.setPen(QtGui.QColor(MUTED))
        p.drawText(QtCore.QRectF(12, 0, side - 24, side), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                   "the pixels under the mouse pointer, close up")
        p.end()
        self.setPixmap(blank)

    def look(self, img, x, y, marks):
        r, z = self.HALF, self.ZOOM
        cx, cy = int(round(x)), int(round(y))
        crop = img.copy(cx - r, cy - r, 2 * r + 1, 2 * r + 1).scaled(self.width(), self.height(),
                                                                     Qt.AspectRatioMode.IgnoreAspectRatio,
                                                                     Qt.TransformationMode.FastTransformation)
        p = QtGui.QPainter(crop)

        def at(u, v):                                # image coordinates -> loupe pixels
            return (u - cx + r + 0.5) * z, (v - cy + r + 0.5) * z
        for (mx, my), colour in marks:
            u, v = at(mx, my)
            if 0 <= u <= self.width() and 0 <= v <= self.height():
                p.setPen(QtGui.QPen(QtGui.QColor(colour), 2))
                p.drawLine(QtCore.QPointF(u - 9, v), QtCore.QPointF(u + 9, v))
                p.drawLine(QtCore.QPointF(u, v - 9), QtCore.QPointF(u, v + 9))
        u, v = at(x, y)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 150), 1))
        p.drawLine(QtCore.QPointF(u, 0), QtCore.QPointF(u, self.height()))
        p.drawLine(QtCore.QPointF(0, v), QtCore.QPointF(self.width(), v))
        p.end()
        self.setPixmap(QtGui.QPixmap.fromImage(crop))


class Toast(QtWidgets.QLabel):
    """A line for the person, shown over the foot of the video for a while and then gone. The status
    bar carried these, and a sentence of 200 characters was cut at the window's edge; what has to
    stay is in the step's card. A click puts it away; `text()` still says what was said last."""

    def __init__(self, over):
        super().__init__(over)
        self.setWordWrap(True)
        self.setStyleSheet("QLabel { background: rgba(22, 22, 24, 232); color: #e8e6df; border: 1px solid #3a3a40; "
                           "border-radius: 6px; padding: 8px 12px; }")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("click to put this away")
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.quiet = False                            # while the one-press run goes nothing is said over the video (auto_qt)
        self.hide()

    def setText(self, text):
        super().setText(text)
        if not text.strip() or self.quiet:
            self._timer.stop()
            self.hide()
            return
        self.place()
        self.show()
        self.raise_()
        self._timer.start(int(min(20000, max(7000, 55 * len(text)))))     # long enough to read, then gone

    def place(self):
        over = self.parentWidget()
        w = max(200, min(over.width() - 24, 880))
        self.setFixedSize(w, self.heightForWidth(w))
        self.move(12, max(0, over.height() - self.height() - 12))

    def mousePressEvent(self, e):
        self._timer.stop()
        self.hide()


class TrackStrip(QtWidgets.QLabel):
    """`forensics.track_strip`, the pipeline's own check, with the frame number
    under each tile. Click a tile to go to that frame."""
    chosen = QtCore.Signal(int)

    def __init__(self, path, frames, height=None):
        super().__init__()
        strip = QtGui.QPixmap(path)
        if height and not strip.isNull() and strip.height() > height:      # smaller, to sit under the video
            strip = strip.scaledToHeight(height, Qt.TransformationMode.SmoothTransformation)
        self.frames, self.tile = list(frames), strip.width() / max(len(frames), 1)
        sheet = QtGui.QPixmap(strip.width(), strip.height() + 20)
        sheet.fill(QtGui.QColor("#141415"))
        p = QtGui.QPainter(sheet)
        p.drawPixmap(0, 0, strip)
        p.setPen(QtGui.QColor("#dddddd"))
        for i, n in enumerate(self.frames):
            p.drawText(QtCore.QRectF(i * self.tile, strip.height(), self.tile, 20), Qt.AlignmentFlag.AlignCenter, str(n))
        p.end()
        self.setPixmap(sheet)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        i = int(e.position().x() // self.tile)
        if 0 <= i < len(self.frames):
            self.chosen.emit(self.frames[i])


def heading(text, scale=1.3):
    """A heading: bold, larger."""
    label = QtWidgets.QLabel(text)
    font = label.font()
    font.setPointSizeF(font.pointSizeF() * scale)
    font.setBold(True)
    label.setFont(font)
    return label


def muted(text=""):
    """Text that helps but is not the point: guidance, hints."""
    label = QtWidgets.QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(f"color: {MUTED};")
    return label


def folding_button(text, body, open_=False):
    """A button with an arrow that shows and hides `body`."""
    b = QtWidgets.QToolButton()
    b.setText(text)
    b.setCheckable(True)
    b.setAutoRaise(True)
    b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def show(on):
        b.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        body.setVisible(on)
    b.toggled.connect(show)
    b.setChecked(open_)
    show(open_)
    return b


class SoundControl(QtCore.QObject):
    """A player's sound (Jacob, 2026-10-16: "If the clip has audio, can it play in the GUI when the user plays back the
    video?"): the speaker beside its stop button, and the sound it plays (`speaker`). The main window's player and the
    segment chooser's each have one.
    - The button shows once the video is known to have sound (`speaker.sound_of`, asked in a thread; kept per video in
      `known`, the window's, so the chooser's answer is the window's too). On by default and remembered (player/sound);
      grey, with a tip that names ffplay, where ffplay is not installed.
    - The player says where it plays from and to (`play`) and when it stops (`stop`); `resume` is how the player starts
      it again when the button is pressed while it plays.
    - A player that waits for late frames (the segment chooser: a frame skipped is a frame nobody looked at) falls
      behind the sound; `follow` starts the sound again from the frame on the screen when the two are more than
      DRIFT_S apart. The main window skips late frames, so its picture keeps time with the sound."""
    checked = QtCore.Signal(str, str)                 # a video, and whether it has sound: from the thread that asks
    DRIFT_S = 0.3

    def __init__(self, video, known=None, resume=None, on_state=None):
        super().__init__()
        self.video, self.known = str(video), (known if known is not None else {})
        self.resume, self.on_state = resume, on_state
        self.state, self.speaker, self._from, self._speed, self._started = None, None, None, 1.0, 0.0
        b = self.button = QtWidgets.QToolButton()
        b.setCheckable(True)
        b.setIconSize(QtCore.QSize(18, 18))
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setIcon(media_icon("mute"))
        b.toggled.connect(self._toggled)
        b.hide()                                      # until the video is known to have sound
        self.checked.connect(self._checked)

    def check(self):
        if self.video in self.known:
            self._checked(self.video, self.known[self.video])
            return

        def job(video=self.video, say=self.checked):
            from . import speaker
            state = speaker.sound_of(video)
            try:
                say.emit(video, state)
            except RuntimeError:                       # its player went meanwhile
                pass
        threading.Thread(target=job, daemon=True, name="mcdonald-sound-check").start()

    @QtCore.Slot(str, str)
    def _checked(self, video, state):
        self.known[video] = state
        if video != self.video:
            return
        self.state = state
        from . import speaker
        b = self.button
        try:
            b.setVisible(state == "sound")
            if state == "sound":
                can = speaker.available() is not None
                b.setEnabled(can)
                b.blockSignals(True)
                b.setChecked(can and settings().value("player/sound", True, type=bool))
                b.blockSignals(False)
                self._say()
        except RuntimeError:                           # the player and its button are gone: nothing to show it on
            return
        if self.on_state is not None:
            self.on_state(self, state)

    def wanted(self):
        return self.state == "sound" and self.button.isEnabled() and self.button.isChecked()

    def play(self, t, until=None, speed=1.0):
        """The sound from `t` seconds (to `until`) at `speed`, if the video has sound and it is on; else none."""
        if not self.wanted():
            self.stop()
            return
        from . import speaker
        if self.speaker is None:
            self.speaker = speaker.Speaker(self.video)
        self.speaker.device = sound_device()           # where Preferences says, as it says now
        self.speaker.play(t, until, speed)
        self._from, self._speed, self._started = t, float(speed), time.monotonic()

    def playing(self):
        return self.speaker is not None and self.speaker.playing()

    def stop(self):
        if self.speaker is not None:
            self.speaker.stop()
        self._from = None

    def drift(self, t):
        """How far the sound is ahead of the picture, in seconds, when the picture is `t` seconds in (0 when silent)."""
        if self._from is None:
            return 0.0
        return self._from + (time.monotonic() - self._started) * self._speed - t

    def follow(self, t, until=None):
        """The sound started again from `t`, the picture's place, when the two have drifted apart."""
        if self._from is not None and abs(self.drift(t)) > self.DRIFT_S:
            self.play(t, until, self._speed)

    def _toggled(self, on):
        settings().setValue("player/sound", bool(on))
        self._say()
        if not on:
            self.stop()
        elif self.resume is not None:
            self.resume()

    def _say(self):
        b = self.button
        on = b.isChecked()
        b.setIcon(media_icon("sound" if on else "mute"))
        b.setToolTip("the sound cannot play because ffplay, which comes with ffmpeg, was not found" if not b.isEnabled() else
                     "the sound plays with the video, press to turn it off" if on else
                     "the sound is off, press to hear it as the video plays")


class Page(QtWidgets.QFrame):
    """A page of the window's middle, over the video: what used to open as a dialog beside the window
    (the report, the overview, the strip after a save, Help, which part of the video to open) is one of
    these, with its title, a way back, and its body below (Jacob, 2026-10-07: "minimize pop-up windows ...
    keep everything inside the main window"). The window shows one at a time, and the video's own keys
    are off while a page is in front -- space on the report page must not play the video behind it.
    Closing a page (its button, Esc) brings back what was under it. `keep` marks a page that is waiting
    for an answer: another page opened meanwhile goes over it and comes back to it, instead of closing
    it. `take_focus` is where a key should go once the page is in front."""
    closed = QtCore.Signal()

    def __init__(self, window, title, back="← Back to the video", keep=False):
        super().__init__()
        self.window_, self.title_, self.keep, self._gone = window, title, keep, False
        self.setObjectName("page")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(8)
        top = QtWidgets.QHBoxLayout()
        self.head = heading(title)
        self.head.setWordWrap(True)
        top.addWidget(self.head, 1)
        self.tools = QtWidgets.QHBoxLayout()           # a page's own buttons, beside the way back
        top.addLayout(self.tools)
        self.back = QtWidgets.QPushButton(back)
        self.back.setToolTip("close this page and go back (Esc)")
        self.back.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.back.setAutoDefault(False)
        self.back.clicked.connect(self.close)
        top.addWidget(self.back, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)
        self.body = QtWidgets.QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(8)
        lay.addLayout(self.body, 1)
        QtGui.QShortcut(QtGui.QKeySequence("Escape"), self, activated=self.close,
                        context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def take_focus(self):
        self.setFocus()

    def closeEvent(self, e):
        super().closeEvent(e)
        if self._gone:
            return
        self._gone = True
        if self.window_ is not None:
            self.window_.page_closed(self)
        self.closed.emit()


class HomePage(QtWidgets.QWidget):
    """The window's middle with no video in it: what the start screen was, as a dialog over the window until
    2026-10-08 (Jacob: "even the initial pop-up window could be embedded into the main window") -- what this
    is, the two ways to name a video, the videos opened last, a place to drop a file, and where the data
    goes. `refresh` brings the recent list and the storage line up to date."""
    HINT = ("Open a video here, from the File menu, or by dropping a video file on this window. A file someone sent you "
            "(its name ends in .mcdonald) opens the same ways.")
    WIDTH = 620                  # the column's width, or what its row of open buttons needs if more (`_fit`)

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        outer = QtWidgets.QHBoxLayout(self)
        outer.addStretch(1)
        column = self.column = QtWidgets.QWidget()
        column.setMaximumWidth(self.WIDTH)
        column.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        outer.addWidget(column, 100)
        outer.addStretch(1)
        lay = QtWidgets.QVBoxLayout(column)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(14)
        top = QtWidgets.QHBoxLayout()
        badge = QtWidgets.QLabel()
        badge.setPixmap(icon().pixmap(72, 72))
        top.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        top.addSpacing(12)
        names = QtWidgets.QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(heading("mcDonald UAP Toolkit", 1.7))
        version = muted(f"version {__version__}")
        names.addWidget(version)
        names.addStretch(1)
        top.addLayout(names, 1)
        lay.addLayout(top)
        # Jacob's own words (2026-09-24), kept: "kinematics" is his, and the plain-words test leaves "technical" text alone
        about = QtWidgets.QLabel("<b>mcdonald</b> measures the kinematics of an unknown object in a single-camera video.<br><br>"
                                 "Start by opening a video by filename or by catalog name. (Current catalog includes all "
                                 "PURSUE cases.)")
        about.setObjectName("technical")
        about.setWordWrap(True)
        lay.addWidget(about)
        opens = QtWidgets.QHBoxLayout()
        self.buttons = []
        for text, act, main in (("Open a video…", "open_clip", True), ("Open by catalog name…", "open_id", False),
                                ("Open a shared file…", "open_share", False), ("Record…", "record", False)):
            b = QtWidgets.QPushButton(text)
            b.setMinimumHeight(38)
            b.setStyleSheet(PRIMARY if main else QUIET)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, act=act: window.do(act))
            opens.addWidget(b, 1)
            self.buttons.append(b)
        self.open_button, self.catalog_button, self.share_button, self.record_button = self.buttons
        self.record_button.setToolTip(actions.tip(ROWS["record"]))
        self.opens = opens
        lay.addLayout(opens)
        self.hint = muted(self.HINT)
        lay.addWidget(self.hint)
        self.recent_box = QtWidgets.QFrame()
        self.recent_box.setObjectName("recent")
        self.recent_box.setStyleSheet("QFrame#recent { border: 1px solid #34343a; border-radius: 8px; }")
        self.recent_col = QtWidgets.QVBoxLayout(self.recent_box)
        self.recent_col.setContentsMargins(12, 8, 12, 8)
        self.recent_col.setSpacing(2)
        self.recent_buttons = []
        lay.addWidget(self.recent_box)
        box = QtWidgets.QFrame()
        box.setObjectName("where")
        box.setStyleSheet("QFrame#where { border: 1px solid #34343a; border-radius: 8px; }")
        row = QtWidgets.QHBoxLayout(box)
        row.setContentsMargins(12, 8, 8, 8)
        self.where = muted()
        self.where.setToolTip("it holds downloaded videos, their frames, and a folder of results for each video")
        self.change = QtWidgets.QPushButton("Change…")
        self.change.setStyleSheet(QUIET)
        self.change.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.change.setAutoDefault(False)
        self.change.clicked.connect(lambda _=False: window.change_storage())
        row.addWidget(self.where, 1)
        row.addWidget(self.change)
        lay.addWidget(box)
        lay.addStretch(1)
        self.refresh()

    def _fit(self):
        """The column as wide as its row of open buttons needs, and WIDTH when that is enough: with Record… the fourth,
        "Open by catalog name…" was cut at 620 in arthur's desktop font (Jacob, 2026-12-03; Red Hat Text 11)."""
        opens = getattr(self, "opens", None)
        if opens is None:
            return
        opens.invalidate()
        m = self.column.layout().contentsMargins()
        self.column.setMaximumWidth(max(self.WIDTH, opens.sizeHint().width() + m.left() + m.right()))

    def showEvent(self, e):
        self._fit()
        super().showEvent(e)

    def refresh(self):
        """The videos opened last, and where the data goes, as they stand now."""
        for b in self.recent_buttons:
            self.recent_col.removeWidget(b)
            b.setParent(None)
        self.recent_buttons = []
        while self.recent_col.count():
            item = self.recent_col.takeAt(0)
            if item.widget() is not None:
                item.widget().setParent(None)
        recent = recent_videos()
        self.recent_box.setVisible(bool(recent))
        if recent:
            self.recent_col.addWidget(muted("Recent"))
            for path, name, part in recent:
                b = QtWidgets.QPushButton(name + (f"   frames {part[0]}–{part[1]}" if part else ""))
                b.setObjectName("recent")
                b.setFlat(True)
                b.setAutoDefault(False)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setStyleSheet("QPushButton { text-align: left; padding: 4px 6px; border-radius: 4px; } "
                                "QPushButton:hover { background: #2a2a2f; }")
                b.setToolTip(path)                    # where it is; the frames it opens on are in its name, beside it
                b.clicked.connect(lambda _=False, p=path: self.window_.open_clip(p))
                self.recent_col.addWidget(b)
                self.recent_buttons.append(b)
        self.where.setText(f"Data will be saved to {storage.home()} ({room(storage.home())}). This can require several GB.")

    def busy(self, on, text="", bar=True):
        """While a video is on its way (the card on the right says how far, if there is a `bar`): no invitation to
        open one."""
        self.hint.setText((f"{text}. The bar on the right says how far it has got." if bar else f"{text}…") if on else self.HINT)
        for b in self.buttons:
            b.setVisible(not on)
        self.recent_box.setVisible(not on and bool(self.recent_buttons))
        self.change.setVisible(not on)


class ReadingView(QtWidgets.QTextBrowser):
    """Text to read -- the report, the list of objects, Help -- in a column no wider than a page, centred
    when the window is wider: a line of 150 characters is not read, it is scanned.

    With `paper` the page is a sheet of paper in the dark window: dark ink on white, as the PDF of a report is
    (`paper.SHEET`, `paper.INK`). A report's plots are drawn on white, for paper, and on the window's dark page each
    stood in a white rectangle of its own (Jacob, 2026-11-22: "the white border of the plot makes it look like it was
    pasted in ... or just make the background color of the report white"). On a white page a plot's white is the
    page's, and it sits in the text with no border. The pages that show a case's pictures or lead to them are paper:
    the report, the list of objects, the sound's page. Help is the window's own and stays dark."""
    WIDTH = 1000

    def __init__(self, paper=False):
        super().__init__()
        self.paper = bool(paper)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setMaximumWidth(self.WIDTH)
        # everything wraps to the column and a picture is never wider than it (measure_qt.fit_pictures), and a
        # table at 100 % of the width comes out a pixel over, which Qt answers with a scrollbar: none, ever
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        pal = self.palette()
        if self.paper:
            from . import paper as sheet
            for group in (QtGui.QPalette.ColorGroup.Active, QtGui.QPalette.ColorGroup.Inactive, QtGui.QPalette.ColorGroup.Disabled):
                pal.setColor(group, QtGui.QPalette.ColorRole.Base, QtGui.QColor(sheet.SHEET))
                pal.setColor(group, QtGui.QPalette.ColorRole.Text, QtGui.QColor(sheet.INK))
                pal.setColor(group, QtGui.QPalette.ColorRole.Link, QtGui.QColor(sheet.PAPER[2]))
        else:
            pal.setColor(QtGui.QPalette.ColorRole.Link, QtGui.QColor(ACCENT))    # the default blue is not read on a dark page
        self.setPalette(pal)

    def setHtml(self, html):
        super().setHtml(html)
        self.document().setDocumentMargin(28)         # room round the text, as the report's renderer gives it

    def column(self):
        """The layout that centres it: a page's body takes this, not the view itself."""
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self, 100)
        row.addStretch(1)
        return row


class BusyCard(QtWidgets.QFrame):
    """A long wait -- the frames being saved as pictures, a download -- as a card at the top of the right
    column, with a bar that counts and a Cancel (Jacob, 2026-10-07: "the progress bar should appear on the
    right column, not in the middle"). It was a QProgressDialog, and is shaped like one, so that the loop
    that drives it is unchanged: `setValue`, `value`, `maximum`, `wasCanceled`, `cancel`. Shown alone, with
    no window, it is a small window of its own. `command` is the command that does the same from a terminal,
    named beside the bar (`Command`). `stays` marks a wait that is no part of opening a video (the add-on for graphics
    cards being installed): the home page goes on inviting a video, the cards of an opening come and go without it
    (`QtMarker.end_waits`, `Opening.cancel`), and when it is over it has a Close, since nothing else takes it away."""

    def __init__(self, window, title, text, total, fmt=None, command=None, stays=False):
        super().__init__()
        self.window_, self.title_, self._cancelled, self.stays = window, title, False, stays
        self.setObjectName("busy")
        self.setStyleSheet(f"QFrame#busy {{ border: 1px solid {ACCENT}; border-radius: 8px; background: #16262a; }}")
        # only as tall as what it holds: alone in the column, while a video opens, it was the column's whole height
        # (Jacob, 2026-10-15: "only make the box as tall as needed for the content")
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum)
        self.setWindowTitle("mcDonald")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(6)
        self.done = False
        self.head = heading(title, 1.1)
        lay.addWidget(self.head)
        self.label = muted(text)
        lay.addWidget(self.label)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, total)
        self.bar.setValue(0)
        if fmt:                                       # "12 of 240 frames" rather than a percentage, where there is a count
            self.bar.setFormat(fmt)
        self.command = Command()                      # the command that does the same, from a terminal
        self.command.say(command)
        lay.addLayout(with_command(self.bar, self.command))
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        self.cancel_button = QtWidgets.QPushButton("Cancel")
        self.cancel_button.setToolTip("stop this, and open nothing")
        self.cancel_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.clicked.connect(self.cancel)
        row.addWidget(self.cancel_button)
        lay.addLayout(row)
        if window is None:
            self.resize(420, 160)

    def setValue(self, v):
        self.bar.setValue(int(v))

    def value(self):
        return self.bar.value()

    def maximum(self):
        return self.bar.maximum()

    def wasCanceled(self):
        return self._cancelled

    def cancel(self):
        self._cancelled = True
        self.cancel_button.setEnabled(False)

    def finish(self, title, text):
        """Done, and kept: the next wait's card comes under it, and both go when that one is over (Jacob,
        2026-10-15: the download and the frames saved as pictures, "one can appear below the other, since it is a
        sequential step; then they can both vanish once complete"; `QtMarker.end_waits`). Grey, with a tick, and
        no bar or Cancel, as a step that is done is in the side panel: teal is for what is under way."""
        self.done = True
        self.head.setText(f"✓ {title}")
        self.label.setText(text)
        self.bar.setValue(self.bar.maximum())
        self.bar.hide()
        self.command.say(None)
        self.cancel_button.hide()
        self.setStyleSheet("QFrame#busy { border: 1px solid #34343a; border-radius: 8px; background: transparent; }")
        if self.stays:
            self._closes()
        elif self.window_ is not None:
            self.window_.home.busy(False)

    def stopped(self, title, text):
        """Over, and not done (the add-on could not be installed): quiet as a finished card is, with no tick, and what
        went wrong in its line. For a card that `stays`: it has a Close."""
        self.finish(title, text)
        self.head.setText(title)

    def _closes(self):
        """Cancel becomes Close: the wait is over, and the person puts its card away."""
        b = self.cancel_button
        b.clicked.disconnect()
        b.clicked.connect(self.close)
        b.setText("Close")
        b.setToolTip("put this away")
        b.setEnabled(True)
        b.show()

    def closeEvent(self, e):
        super().closeEvent(e)
        w = self.window_
        if w is not None:
            w.busy_slot.removeWidget(self)
            self.setParent(None)
            w.say_column()
            if not self.stays:
                w.home.busy(False)


class Overview(Page):
    """The whole clip at once, as evenly spaced tiles, on a page over the video. Click one to go there."""
    chosen = QtCore.Signal(int)
    TILE = 224

    def __init__(self, parent, clip, store, n_tiles=72):
        super().__init__(parent, "Overview of the whole video: click a picture to go to its frame")
        self.frames = [int(n) for n in np.unique(np.linspace(clip.n0, clip.n1, min(n_tiles, clip.n1 - clip.n0 + 1)).round())]
        self.list = QtWidgets.QListWidget()
        self.list.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
        self.list.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.list.setMovement(QtWidgets.QListView.Movement.Static)
        self.list.setIconSize(QtCore.QSize(self.TILE, int(self.TILE * clip.H / clip.W)))
        self.list.setSpacing(6)
        self._row = {}
        blank = QtGui.QPixmap(self.list.iconSize())
        blank.fill(QtGui.QColor("#232326"))
        for n in self.frames:
            it = QtWidgets.QListWidgetItem(QtGui.QIcon(blank), f"{n}    {(n - 1) / clip.fps:.2f} s")
            it.setData(Qt.ItemDataRole.UserRole, n)
            self._row[n] = it
            self.list.addItem(it)
        self.list.itemClicked.connect(lambda it: self.chosen.emit(it.data(Qt.ItemDataRole.UserRole)))
        self.body.addWidget(self.list, 1)
        self.filled = 0
        store.thumb_arrived.connect(self._fill)
        for n in self.frames:
            store.thumb(n, self.TILE)

    def _fill(self, n, img):
        it = self._row.get(n)
        if it is not None:
            it.setIcon(QtGui.QIcon(QtGui.QPixmap.fromImage(img)))
            self.filled += 1

    def take_focus(self):
        self.list.setFocus()


# ---- undo -------------------------------------------------------------------------------
class _Put(QtGui.QUndoCommand):
    """Place, move or (with xy None) delete one mark. The MarkSet is what changes;
    this only remembers what was there."""

    def __init__(self, window, cls, n, xy, how=None, nudge=False):
        was = window.ms.marks.get(cls, {}).get(n)
        super().__init__(f"{'delete' if xy is None else 'move' if was else 'place'} {cls} on frame {n}")
        self.w, self.cls, self.n, self.xy, self.how, self.nudge = window, cls, n, xy, how, nudge
        self.was, self.was_how = was, window.ms.how_of(cls, n)

    def _set(self, xy, how):
        if xy is None:
            self.w.ms.remove_last(self.cls, self.n)
        else:
            self.w.ms.add(self.cls, self.n, *xy, how=how)
        self.w.marks_changed()

    def redo(self):
        self._set(self.xy, self.how)

    def undo(self):
        self._set(self.was, self.was_how)

    def id(self):
        return 1 if self.nudge else -1

    def mergeWith(self, other):
        """A run of nudges on one mark is one step to undo, back to where it started."""
        if not (other.nudge and other.cls == self.cls and other.n == self.n):
            return False
        self.xy = other.xy
        return True


# ---- the window -------------------------------------------------------------------------


class _Joined(QtGui.QUndoCommand):
    """The record that the marks just placed are several rows of Find's list taken as one object (`MarkSet.joined`):
    undone with them, so that marks taken back do not leave it said."""

    def __init__(self, window, record):
        super().__init__("say that the rows are one object")
        self.w, self.record = window, record

    def redo(self):
        self.w.ms.joined = list(self.w.ms.joined) + [self.record]

    def undo(self):
        self.w.ms.joined = [j for j in self.w.ms.joined if j is not self.record]


class Stripes(QtWidgets.QWidget):
    """A bar that says the computer is working: diagonal stripes that move while how far it has got is not
    known (Jacob, 2026-09-25: a still bar did not say so), and once it is -- `fraction` set -- a plain bar
    that fills, the stripes stopped, with how far it has got in its middle (Jacob, 2026-10-20: "make the progress
    bar fatter, with the completion percentage in the middle"). As tall as the command's oval beside it, so that the
    two are one line; it was 8 pixels."""

    def __init__(self, height=None):
        super().__init__()
        font = self.font()
        font.setBold(True)
        self.setFont(font)
        self.setFixedHeight(height or QtGui.QFontMetrics(oval_font(font)).height() + 4)
        self.fraction, self._phase = None, 0
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._step)

    def _step(self):
        if self.fraction is not None:                 # it is advancing now: the stripes have said their piece
            self._timer.stop()
        self._phase = (self._phase + 1) % 16
        self.update()

    def set_fraction(self, fraction):
        self.fraction = fraction
        if fraction is None and self.isVisible() and not self._timer.isActive():
            self._timer.start()
        self.update()

    def showEvent(self, e):
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def percent(self):
        """What its middle says: how far it has got, in whole per cent, never 100 before it is all done; nothing
        while that is not known."""
        if self.fraction is None:
            return ""
        return f"{math.floor(min(max(self.fraction, 0.0), 1.0) * 100 + 1e-9)}%"

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        track = QtGui.QPainterPath()
        track.addRoundedRect(QtCore.QRectF(0, 0, w, h), h / 2, h / 2)
        p.setClipPath(track)
        p.fillRect(0, 0, w, h, QtGui.QColor("#1d3b3e"))
        done = 0 if self.fraction is None else int(w * min(max(self.fraction, 0.0), 1.0))
        p.fillRect(0, 0, done, h, QtGui.QColor(ACCENT))
        if self.fraction is not None:
            # the number in the middle: dark where the bar has filled under it, light where it has not
            text, box = self.percent(), QtCore.QRectF(0, 0, w, h)
            for colour, part in (("#0b1a1c", QtCore.QRectF(0, 0, done, h)), ("#e6e4dc", QtCore.QRectF(done, 0, w - done, h))):
                p.save()
                p.setClipRect(part, Qt.ClipOperation.IntersectClip)
                p.setPen(QtGui.QColor(colour))
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
                p.restore()
            return
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(ACCENT))
        for x in range(-16 + self._phase, w + h, 16):
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, h), QtCore.QPointF(x + 7, h),
                                           QtCore.QPointF(x + 7 + h, 0), QtCore.QPointF(x + h, 0)]))


class Jewels(QtWidgets.QWidget):
    """A row of round jewels under a step's bar, one for each bar the step fills before the next step can begin
    (Jacob, 2026-10-20: "show a row of round "jewels" beneath the progress bar to show how many steps (how many
    progress bars) are needed to proceed to the next step; each "jewel" should light up when the step is complete").
    They took the place of the line under the bar that said what it was doing. A lit jewel is done, the one with a
    ring is under way, a dark one is still to come; the tooltip says what each is for. `set(names, done)`: what the
    bars are for, in plain words, and how many of them are over."""

    SIZE, GAP = 12, 6

    def __init__(self):
        super().__init__()
        self.names, self.done = [], 0
        self.setFixedHeight(self.SIZE + 4)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.hide()

    def set(self, names, done):
        names = list(names)
        done = max(0, min(int(done), len(names)))
        if (names, done) == (self.names, self.done):
            return
        self.names, self.done = names, done
        # one short sentence (Jacob, 2026-11-22), where it listed every bar on a line of its own: which bar is under way
        self.setToolTip(f"{names[done]}, {done + 1} of {len(names)}" if done < len(names) else
                        f"all {len(names)} done" if names else "")
        self.update()

    def lit(self):
        """How each jewel is drawn: "done", "now" or "todo"."""
        return ["done" if i < self.done else "now" if i == self.done else "todo" for i in range(len(self.names))]

    def minimumSizeHint(self):
        return QtCore.QSize(min(len(self.names), 8) * 8, self.SIZE + 4)       # narrower than that, they shrink to fit

    def sizeHint(self):
        n = len(self.names)
        return QtCore.QSize(n * self.SIZE + max(0, n - 1) * self.GAP, self.SIZE + 4)

    def sizes(self):
        """How large each jewel is drawn, and the gap between two: as large as they are meant to be, unless the column is
        too narrow for that many -- then smaller, never cut off."""
        n = max(len(self.names), 1)
        gap = self.GAP
        d = min(float(self.SIZE), (self.width() - 2 - (n - 1) * gap) / n)
        if d < 6:
            gap = 3
            d = max(3.0, (self.width() - 2 - (n - 1) * gap) / n)
        return d, gap

    def span(self, d=None, gap=None):
        """Where the row of jewels begins and ends: in the middle, under the middle of the bar (Jacob, 2026-10-21: "Put
        the jewels centered beneath the progress bar")."""
        if d is None:
            d, gap = self.sizes()
        n = len(self.names)
        wide = n * d + max(0, n - 1) * gap
        x0 = max(1.0, (self.width() - wide) / 2)
        return x0, x0 + wide

    def paintEvent(self, e):
        n = len(self.names)
        if not n:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        d, gap = self.sizes()
        y = (self.height() - d) / 2
        x0 = self.span(d, gap)[0]
        teal = QtGui.QColor(ACCENT)
        for i, state in enumerate(self.lit()):
            r = QtCore.QRectF(x0 + i * (d + gap), y, d, d)
            if state == "done":                       # lit: a teal stone, bright where the light falls on it
                g = QtGui.QRadialGradient(r.left() + d * 0.35, r.top() + d * 0.3, d * 0.75)
                g.setColorAt(0.0, QtGui.QColor("#d9fbf6"))
                g.setColorAt(0.35, teal)
                g.setColorAt(1.0, QtGui.QColor("#1f7f76"))
                p.setPen(QtGui.QPen(QtGui.QColor("#7fe3d8"), 1))
                p.setBrush(QtGui.QBrush(g))
            elif state == "now":                      # under way: dark, with the teal ring of the step under way
                p.setPen(QtGui.QPen(teal, 2))
                p.setBrush(QtGui.QColor("#16262a"))
                r = r.adjusted(1, 1, -1, -1)
            else:                                     # still to come: an unlit stone
                g = QtGui.QRadialGradient(r.left() + d * 0.35, r.top() + d * 0.3, d * 0.75)
                g.setColorAt(0.0, QtGui.QColor("#55555c"))
                g.setColorAt(1.0, QtGui.QColor("#2a2a2f"))
                p.setPen(QtGui.QPen(QtGui.QColor("#45454c"), 1))
                p.setBrush(QtGui.QBrush(g))
            p.drawEllipse(r)


class FolderLabel(QtWidgets.QLabel):
    """A label that names a folder and wraps at the folder's separators. Qt breaks a line after a "/" but never after
    a "\\", so a Windows path was one long word, as wide as itself: the Windows CI runner's temporary folder widened
    the right column past the window (2026-12-04). A zero-width space after each separator lets it break there; text()
    and a copy (Ctrl+C or the menu) give the path without them."""
    BREAK = "\u200b"

    def __init__(self, *args):
        super().__init__(*args)
        QtWidgets.QApplication.clipboard().dataChanged.connect(self._bare_copy)

    def setText(self, text):
        super().setText(re.sub(r"([\\/])", "\\1" + self.BREAK, text))

    def text(self):
        return super().text().replace(self.BREAK, "")

    def _bare_copy(self):
        board = QtWidgets.QApplication.clipboard()
        got = board.text()
        if self.BREAK in got and self.hasSelectedText() and got == self.selectedText():
            board.setText(got.replace(self.BREAK, ""))


class Command(QtWidgets.QLabel):
    """Which command does what the bar beside it is busy with -- `mcdonald look`, `mcdonald layers` -- its first word
    in a coloured oval (Jacob, 2026-10-19: "when the progress bar is working, I'd also like a colored oval box to
    display the CLI command being invoked; not the full command, just the first word after mcdonald"). The window
    calls the code the command calls, not the command, so this is the name to look up from a terminal. It is the
    command line's word, not the window's, so the plain-words test passes it by (objectName "technical"). It is as wide
    as the longest command's name, whichever it names, so that the bar beside it keeps its width from one step to the
    next (Jacob, 2026-10-21: "define fixed widths for each of these")."""

    def __init__(self):
        super().__init__()
        from .cli import COMMANDS
        self.setObjectName("technical")
        self.setFont(oval_font(self.font()))
        fm = self.fontMetrics()
        h = fm.height() + 4
        self.setFixedHeight(h)                        # half its height round at each end: an oval, whatever the font
        self.setFixedWidth(max(fm.horizontalAdvance(name) for name in COMMANDS) + 2 * 9)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(f"QLabel {{ background: {COMMAND_FILL}; color: #ffffff; border-radius: {h // 2}px; "
                           "padding: 0px; }")
        self.hide()

    def say(self, name):
        """Show the command `name`; nothing (None, "") hides the oval."""
        self.setText(name or "")
        self.setToolTip(f"the command that does this in a terminal is “mcdonald {name}”" if name else "")
        self.setVisible(bool(name))


def oval_font(base):
    """The command oval's font: the system's fixed font, bold, at the point size of `base` (the text round it: a Mac's
    fixed font is smaller). The bar beside it is as tall as this makes the oval."""
    font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont)
    if base.pointSizeF() > 0:
        font.setPointSizeF(base.pointSizeF())
    font.setBold(True)
    return font


def with_command(bar, command, jewels=None):
    """A bar with the command's oval to its left, as one row, and the step's jewels, when it has them, under the bar
    alone. The oval's column keeps its width while the oval is not shown, so the bar's ends do not move."""
    grid = QtWidgets.QGridLayout()
    grid.setHorizontalSpacing(8)
    grid.setVerticalSpacing(4)
    grid.setColumnMinimumWidth(0, command.minimumWidth())
    grid.setColumnStretch(1, 1)
    grid.addWidget(command, 0, 0)
    grid.addWidget(bar, 0, 1)
    if jewels is not None:
        grid.addWidget(jewels, 1, 1)
    return grid


class Step(QtWidgets.QFrame):
    """One step of the job in the side panel: a number, what it is, a line on what it does,
    its button, and a line on how it stands. The step to do next is drawn as such; one
    that is done says so with a tick; one that cannot be done yet is quiet. While it is busy
    the line on how it stands gives way to the jewels under its bar (`Jewels`)."""

    def __init__(self, number, title, text, button):
        super().__init__()
        self.setObjectName("step")
        self.number, self.button = number, button
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(10, 8, 10, 10)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(4)
        self.badge = QtWidgets.QLabel(str(number))
        self.badge.setFixedSize(26, 26)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = QtWidgets.QLabel(title)
        font = self.title.font()
        font.setBold(True)
        font.setPointSizeF(font.pointSizeF() * 1.1)
        self.title.setFont(font)
        self.text = QtWidgets.QLabel(text)
        self.text.setWordWrap(True)
        self.text.setStyleSheet(f"color: {MUTED};")
        self.state = QtWidgets.QLabel()
        self.state.setWordWrap(True)
        self.state.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.extra = QtWidgets.QHBoxLayout()           # a second button, when there is one (the report): `add_button`
        # with nothing in it this row could not grow, and the card gave its width to the number instead: Find's text
        # began half way across (Jacob, 2026-10-21: "odd spacing/padding on its left half")
        self.extra.addStretch(1)
        self.busy = Stripes()                          # moving while the computer works on this step
        self.busy.hide()
        self.command = Command()                       # and the command that does the same, beside it
        self.jewels = Jewels()                         # and under it, how many bars the step has and how many are over
        grid.addWidget(self.badge, 0, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(self.title, 0, 1)
        grid.addWidget(self.text, 1, 1)
        grid.addWidget(button, 2, 1)
        grid.addLayout(self.extra, 3, 1)
        grid.addLayout(with_command(self.busy, self.command, self.jewels), 4, 1)
        grid.addWidget(self.state, 5, 1)
        grid.setColumnStretch(1, 1)
        self.stage = None
        self.show_stage("todo")

    def add_button(self, b):
        """A second button beside the step's own, on a row that keeps to the left."""
        self.extra.insertWidget(self.extra.count() - 1, b)

    def show_stage(self, stage, state="", press=True, command="", jewels=None):
        """'next' (the one to do now), 'busy', 'done', or 'todo' (not yet). `press` False: the step is the
        one to do, but not by its button (the track's check, answered under the video). `command`: while it is
        busy, the command that does the same from a terminal (`stages.COMMAND`). `jewels`: (what each of its bars
        is for, how many are over), while it is under way -- busy, or waiting on the person part way through. The
        line `state` is kept, but not shown while it is busy: the jewels say how it stands (Jacob, 2026-10-20: "remove
        the descriptive text below the progress bar")."""
        self.state.setText(state)
        self.state.setVisible(bool(state) and stage != "busy")
        self.busy.setVisible(stage == "busy")
        self.command.say(command if stage == "busy" else "")
        if jewels is not None and jewels[0]:
            self.jewels.set(*jewels)
        self.jewels.setVisible(jewels is not None and bool(jewels[0]))
        if (stage, press) == (self.stage, getattr(self, "press", True)):
            return
        self.stage, self.press = stage, press
        now = stage in ("next", "busy")
        self.setStyleSheet(
            f"QFrame#step {{ border: 1px solid {ACCENT if now else '#34343a'}; border-radius: 8px; "
            f"background: {'#16262a' if now else 'transparent'}; }}")
        self.badge.setText("✓" if stage == "done" else str(self.number))
        self.title.setStyleSheet("" if stage != "todo" else f"color: {MUTED};")
        self.badge.setStyleSheet(
            f"border-radius: 13px; font-weight: bold; "
            + (f"background: {ACCENT}; color: #0b1a1c;" if stage in ("next", "busy", "done") else
               "background: #34343a; color: #b8b6ae;"))
        self.button.setDefault(stage == "next" and press)
        self.button.setStyleSheet(PRIMARY if stage == "next" and press else QUIET)


ROWS = {a.id: a for a in actions.ACTIONS}
# A mark's tooltip in the table of marks: who placed it, in one short sentence (Jacob, 2026-11-22). Its record, as
# long as its reason, is the marks file's and the report's ("Where the marks came from"), not a tooltip's.
HOW_TIPS = {"proposed": "the computer proposed this mark, and it was taken",
            "snapped": "snapped to the spot the computer found there",
            "agent": "placed by an agent from the command line, with its reason in the marks file",
            "typed": "typed as numbers by a person",
            "other": "not placed by hand on the frame"}
# What a key or a menu entry needs: nothing (ANYTIME); a video open, and the video in front rather than a page
# over it (the rest) -- a key pressed on the report page must not play the video behind it; or a video open,
# whatever is in front (PAGE_OK: these open their own page, or bring the video back)
ANYTIME = {"open_clip", "open_id", "quit", "first_run", "keys", "about", "check_update", "advanced", "preferences", "record"}
PAGE_OK = {"whole_video", "open_marks", "save", "save_to", "start_over", "report", "folder", "several", "auto", "find", "measure",
           "sound"}
# Seconds the window waits, as a video goes or the window closes, for a link's thread to end once told to stop: it
# stops within a frame of following, or as the track strip it is writing is finished (method, "The window's close").
# One that is still building the picture's masks, which does not look at the stop, is left running past this.
LINK_WAIT = 5.0


def remove_folder(tmp):
    """The window's own temporary folder (a TemporaryDirectory) removed, as a video goes or the window closes -- or
    left, where it cannot be. On Windows a file that is open cannot be deleted (WinError 32, a PermissionError): one
    a link's thread is still writing, or one a virus scanner or an image viewer has open. Windows CI run 170
    (2026-12-05) failed there: the window's close raised out of closeEvent. Closing must not fail for a folder, so
    what is left stays for the system's own cleaning of its temporary folder (Storage Sense, systemd-tmpfiles)."""
    try:
        tmp.cleanup()
    except OSError:
        pass


class QtMarker(QtWidgets.QMainWindow):
    """The Qt front end. Marker-shaped: same constructor, same `n`, `cls`, `ms`,
    `goto`, `finish`, `run`, so `mark.main` and the tests can treat the two alike.

    It is the one window (Jacob, 2026-10-07: "minimize pop-up windows whenever possible ... keep
    everything inside the main window"). It opens with nothing in it (`QtMarker()`), the start
    screen as a small dialog over it, and `load` puts a video into it in place. What used to be a
    dialog beside it -- which part of the video to open, the wait while the frames are saved, the
    report, the overview, the strip after a save, the Help pages -- is a `Page` in its middle, over
    the video, with a way back; the track sheet's question is a panel under the video, as the
    track's check is; and the start screen is the home page itself (2026-10-08). Only the desktop's
    own file dialogs, the alerts and About are still windows of their own."""
    candidates_ready = QtCore.Signal(object, object)          # the request key, and the candidates or an Exception
    link_progress = QtCore.Signal(int, object)                # a class and its autolink.Link, from the linking thread
    link_finished = QtCore.Signal()                           # every class has been linked, or it was stopped
    strip_ready = QtCore.Signal(object)                       # [(class, the track strip's path, its frames)]
    devices_found = QtCore.Signal(object, object, object)     # the sound outputs, the graphics cards and the add-on to offer, from the thread that looks
    sound_tried = QtCore.Signal(str, object)                  # an output ("" the system default), and whether the test tone played

    def __init__(self, clip=None, ms=None, out_prefix=None, cases=None, workdir=None):
        app = application()                           # before any widget, this one included
        super().__init__()
        self.app = app
        self.cases, self.workdir = cases, workdir     # for File -> Open: where the next clip's case and frames go
        self._closing = False
        self.clip = self.ms = self.out = None
        self.n, self.cls = 0, 0
        self.fps = Fraction(30)
        self._pages, self.chooser = [], None          # the pages over the video, the one in front last; the segment chooser while it asks
        self._opening = None                          # a video on its way in (Opening): its download, segment or frames
        self.split = self.view = self.timeline = self.store = self._tmp = self.work = None
        self._undo = QtGui.QUndoStack(self)
        self._undo.cleanChanged.connect(self._retitle)
        self._masks_lock = threading.Lock()
        # a drag on the timeline asks for a frame at every mouse move, and a frame not yet
        # decoded takes 60 ms: go to the newest request only, when the event queue lets us
        self._scrub_to, self._scrub_timer = None, QtCore.QTimer(self)
        self._scrub_timer.setSingleShot(True)
        self._scrub_timer.setInterval(0)
        self._scrub_timer.timeout.connect(lambda: self.goto(self._scrub_to))
        # playback: the clock says which frame is due; the timer only asks it often
        self._clock = QtCore.QElapsedTimer()
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(4)
        self._timer.timeout.connect(self._tick)
        # the detector, off the GUI thread: a second a frame, and ~20 s once for the static masks
        self._cand_wait = QtCore.QTimer(self)
        self._cand_wait.setSingleShot(True)
        self._cand_wait.setInterval(200)
        self._cand_wait.timeout.connect(self._ask_detector)
        self.candidates_ready.connect(self._got_candidates)
        # the link: autolink on its own thread (and its own processes), reporting frame by frame
        self.link_progress.connect(self._on_link)
        self.link_finished.connect(self._on_link_finished)
        self.strip_ready.connect(self._strips_ready)
        # Preferences' sound outputs and graphics cards, looked for in a thread each time the page opens
        self._outputs = self._cards = None
        self._trying = False                          # a test tone playing
        self._offer = None                            # the add-on for graphics cards, where there is one to install (`addon.offer`)
        self._addon = None                            # ... being installed now (`AddOn`)
        self._addon_said = ""                         # ... and how the last try ended, where that is not "in use": Preferences' line
        self._addon_here = False                      # ... installed since the window opened: not offered again
        self.devices_found.connect(self._devices_found)
        self.sound_tried.connect(self._sound_tried)
        self._reset()
        self._build()
        self._place_window()
        self.setAcceptDrops(True)                     # a video dropped on the window opens it, as on the first screen
        if clip is not None:
            self.load(clip, ms, out_prefix)
        else:
            self._say_empty()

    def _reset(self):
        """The state that belongs to one video, as it is before any is open."""
        self._img = None
        self.objects_expected = None                  # how many objects they are looking for, if they said (the segment step)
        self.known_values = {}                        # what else they know of it (known_qt): the segment step, the report card
        self._show_track = True
        self._overlay, self.crosses, self.boxes, self.rings, self.box = [], [], {}, [], None
        self.saved_strip = self.overview = None
        self._cursor = None
        self._playing, self._speed = False, SPEEDS.index(Fraction(1))
        self._play_from, self.shown, self.skipped = 0, 0, 0
        self._cand_on, self._cand_cache, self._cand_busy, self._masks = False, {}, None, None
        # One link per class that can be tracked; the candidates are kept, so that linking again
        # after one more mark runs the detector only on frames it has not seen at that scale
        self.links, self._link_marks, self._link_paths, self._link_said = {}, {}, {}, {}
        self._link_thread, self._link_stop, self._link_busy = None, threading.Event(), False
        self._link_jobs = []         # (thread, its stop) of each link whose thread may still run: all are ended as a video goes
        self._link_cache, self.track_strip, self._snap_wait = {}, None, None
        self._strips, self.track_ok, self._link_now = None, None, None     # the last strips made; the answer to them; the link's last report
        self._follow_parts, self._follow_part = [], 0     # the bars of a follow, and which is under way: for step 2's jewels
        self.measure_panel = self.report_page = None   # Measure: made when first asked for
        self._sound, self._listener, self.sound_page = {}, None, None     # what each video's sound holds, once read (sound_qt)
        self._sound_of, self.sound = {}, None          # whether each video has sound; the open one's SoundControl
        self.several_panel = None                      # more than one object, a report each (several_qt): made when first asked for
        self.find_panel, self._proposal_path = None, None
        self._rows, self._hand_opened, self._work_dragged = [], False, False
        # several objects' tracks (a queue of cases: object-N folders), drawn on the video as they are written
        self.object_tracks, self._object_seen, self._object_paths, self.object_boxes = {}, {}, {}, {}
        self._stop_at = None                          # a stretch being played (the shared card's buttons): the frame it stops at
        card = getattr(self, "share_card", None)      # a shared file's card belongs to the video it came with
        if card is not None:
            card.hide()
            card.setParent(None)
        self.share_card = None
        card = getattr(self, "redact_card", None)     # and the boxes drawn to black out, to the video they were drawn on
        if card is not None:
            card.clear()
            card.hide()
            card.setParent(None)
        self.redact_card = None

    def load(self, clip, ms, out_prefix):
        """A video into this window, in place of whatever is open: its frames, its marks, and the folder it
        saves to. The side panel, the menus and the window's place on the screen stay as they are."""
        if self.clip is not None:
            self.unload()
        self.clip, self.ms, self.out = clip, ms, out_prefix
        self.n, self.cls = clip.n0, 0
        info = getattr(clip, "info", None)
        self.fps = info["fps"] if info else Fraction(clip.fps).limit_denominator(1_001_000)
        self._reset()
        self.objects_expected = remembered_objects(clip)   # said on the segment step, or last time for this video
        from . import known_qt
        self.known_values = known_qt.remembered(clip)      # and what else they know of it
        self._undo.clear()
        self.store = FrameStore(clip)
        self.store.arrived.connect(self._frame_arrived)
        # the track strips on their way to the screen; `remove_folder` removes it, and leaves what cannot go
        self._tmp = tempfile.TemporaryDirectory(prefix="mcdonald-", ignore_cleanup_errors=True)
        self._build_video()
        self.sound.check()
        self.stack.addWidget(self.split)
        self.side.setEnabled(True)
        self.say_column()
        for box, v in ((self.size_box, 9), (self.dark_box, False), (self.auto_box, True)):
            box.blockSignals(True)
            (box.setValue if box is self.size_box else box.setChecked)(v)
            box.blockSignals(False)
        self.link_label.setText("")
        self.show_hand(False)
        self._say_speed()
        self.auto.reset()
        self.show_video()
        self.goto(self.n)
        self.marks_changed()
        self._undo.setClean()
        self._say_case()
        self._retitle()
        self.where_label.setText(f"{Path(str(ms.video)).name}  ·  frames {clip.n0}–{clip.n1}  ·  {float(self.fps):.4g} frames a second  ·  "
                                 f"{clip.W}×{clip.H}")
        self.view.setFocus()

    def unload(self):
        """What is open goes: the threads told to stop and waited for, the frames' cache closed, the video's
        page and its panels deleted. The window is then as it opened, with nothing in it."""
        self._stop_all()
        self.stack.removeWidget(self.split)
        self.split.deleteLater()
        self.split = self.view = self.timeline = self.store = self._tmp = self.work = self.sound = None
        self.note = Toast(self.home)
        self.clip = self.ms = self.out = None
        self._reset()
        self._undo.clear()
        self._say_empty()

    def _stop_all(self):
        """Before the video goes, or the window: what runs for it ends -- a sheet waiting for an answer gets
        "no", the step under way ends and the report of what ran is written -- and the pages over it close."""
        self._timer.stop()
        self._sound_stop()
        self.sound_card.say("none")
        if self.redact_card is not None:              # a copy being written: stopped, and what it wrote removed
            self.redact_card.stop(wait=5.0)
        self._cand_wait.stop()
        for _, stop in self._link_jobs:              # every link's thread: told now, waited for before the folder goes
            stop.set()
        self._link_stop.set()
        self.auto.reset()
        for panel in (self.measure_panel, self.several_panel):
            if panel is not None:
                panel.close()
                if panel.running():
                    self.note.setText("Stopping the measuring: the step under way ends, and the report of the steps that ran is "
                                      "written, before this closes…")
                    panel.wait_for_the_step()
        if self.find_panel is not None:
            self.find_panel.close()
        for p in list(self._pages):
            p.close()
        if self.store is not None:
            try:
                self.store.arrived.disconnect(self._frame_arrived)
            except (RuntimeError, TypeError):
                pass
            self.store.close()
        self._end_links()                             # a track strip half written is finished before its folder goes
        if self._tmp is not None:
            remove_folder(self._tmp)

    def _end_links(self, most=LINK_WAIT):
        """Every link's thread, told to stop, waited for: `most` seconds at most in all. After following, a link's
        thread writes its track strips into the window's folder, and on Windows the folder cannot be removed while
        one is being written (CI run 170, 2026-12-05). True if none is left running."""
        end = time.monotonic() + most
        for t, stop in self._link_jobs:
            stop.set()
            t.join(max(0.0, end - time.monotonic()))
        self._link_jobs = [(t, stop) for t, stop in self._link_jobs if t.is_alive()]
        return not self._link_jobs

    def _place_window(self):
        """Where the window was closed last time, at that size, with the panel as it was; the first
        time, 1500 x 920 or 0.9 of the screen, whichever is less (a MacBook Air is 1440 x 900)."""
        s = settings()
        geometry, state = s.value("window/geometry"), s.value("window/state")
        if not (geometry and self.restoreGeometry(geometry)):
            fit_to_screen(self, 1500, 920)
        if state:
            self.restoreState(state)

    def _dropped(self, e):
        """The local video file in a drag, if there is one."""
        for url in e.mimeData().urls() if e.mimeData().hasUrls() else ():
            if url.isLocalFile() and Path(url.toLocalFile()).is_file():
                return str(Path(url.toLocalFile()))              # Qt says C:/x/y on Windows; the rest of the window says C:\x\y
        return None

    def dragEnterEvent(self, e):
        if self._dropped(e):
            e.acceptProposedAction()

    def dropEvent(self, e):
        path = self._dropped(e)
        if path:
            e.acceptProposedAction()
            if path.lower().endswith(share.SUFFIX):
                self.open_share(path)
            else:
                self.open_clip(path)

    # -- layout --------------------------------------------------------------------------
    def _button(self, text, act, checkable=False):
        """A button for a row of the table: its help and its key are the tooltip."""
        b = QtWidgets.QToolButton()
        b.setText(text)
        b.setToolTip(actions.tip(ROWS[act], key=True))
        b.setCheckable(checkable)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda _=False: self.do(act))
        return b

    def _build(self):
        """The window's frame, built once: the middle (a stack -- nothing, the video, or a page over it), the
        side panel, the status bar, the menus. The video's own page is `_build_video`, made for each video."""
        rows = ROWS
        self.stack = QtWidgets.QStackedWidget()
        self.home = HomePage(self)
        self.stack.addWidget(self.home)
        self.note = Toast(self.home)                  # a line for the person, over the foot of the video, for a while
        self.setCentralWidget(self.stack)
        self.class_buttons = []
        for i, c in enumerate(CLASSES):
            b = self._button(f"{i + 1} {c.replace('object2', 'object #2')}", f"class_{i + 1}", checkable=True)
            b.setStyleSheet(f"QToolButton {{ color: {COLOURS[i]}; padding: 2px 7px; }} "
                            f"QToolButton:checked {{ background: {COLOURS[i]}; color: #0b0b0b; }}")
            self.class_buttons.append(b)

        # the side panel. First the one button that does the whole job (auto_qt: the computer finds the
        # object, follows it, measures it, asking nothing -- Jacob, 2026-10-07: "an all-in-one button press
        # option that goes through all steps without asking for any confirmations"); under it, shown only
        # when Advanced is on, the job as three steps -- find, follow, measure -- with marking by hand, the
        # way when the computer cannot find it, folded away beneath them (Jacob, 2026-09-24: "Most users
        # will want to use the auto-find features and only resort to clicking as a last resort"). Since 2026-10-21 the
        # steps take the one button's place rather than coming under it: `set_advanced`
        def key_of(act):
            return actions.spoken(rows[act].keys[0])

        def step_button(text, act, tip, go=None):
            b = QtWidgets.QPushButton(text)
            b.setToolTip(f"{tip} ({key_of(act)})")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setAutoDefault(False)
            b.clicked.connect(go or (lambda _=False: self.do(act)))
            return b
        self.find_button = step_button("Find the object", "find", actions.tip(rows["find"]))
        self.link_button = step_button("Follow the object", "link",
                                       "the computer follows the object from its marks and draws the track as it grows")
        self.measure_button = step_button("Measure", "measure", actions.tip(rows["measure"]), go=lambda _=False: self.measure_step())
        self.report_button = QtWidgets.QPushButton("Open the report")
        self.report_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.report_button.setAutoDefault(False)
        self.report_button.clicked.connect(lambda _=False: self.do("report"))
        self.steps = [
            Step(1, "Find the object", "The computer looks for spots that move against the background. You choose "
                                       "which one is the object.", self.find_button),
            Step(2, "Follow it", "The computer follows the object through every frame, and shows you the track to "
                                 "check.", self.link_button),
            Step(3, "Measure", "Works out how the object moved, and writes a report.", self.measure_button)]
        self.steps[2].add_button(self.report_button)
        self.several_button = QtWidgets.QPushButton("Show the objects")
        self.several_button.setToolTip(actions.tip(rows["several"]))
        self.several_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.several_button.setAutoDefault(False)
        self.several_button.clicked.connect(lambda _=False: self.do("several"))
        self.several_button.hide()
        self.steps[2].add_button(self.several_button)
        self.check_button = QtWidgets.QPushButton("Check the track")
        self.check_button.setToolTip("small pictures along the track, to check the box is on the object")
        self.check_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.check_button.setAutoDefault(False)
        self.check_button.clicked.connect(lambda _=False: self._show_track_strip(self._strips))
        self.steps[1].add_button(self.check_button)
        self.link_label = QtWidgets.QLabel()           # what the link says, as it goes and at the end: step 2 shows it

        from . import auto_qt, report_qt
        self.auto = auto_qt.AutoRun(self)
        self.auto_card = auto_qt.AutoCard(self)
        self.report_card = report_qt.ReportCard(self)   # the report, under the button, with the video still in sight
        side = self.side = QtWidgets.QWidget()
        col = QtWidgets.QVBoxLayout(side)
        col.setContentsMargins(10, 10, 10, 10)
        col.setSpacing(10)
        # Advanced Mode puts the three steps where the one button's card was, and Auto Mode puts the card back (Jacob,
        # 2026-10-21: "clicking an "Advanced Mode" (renamed) button replaces the "Measure the object" box with the three
        # Find/Follow/Measure boxes"); the button that does it is under the reports, the same place in both modes
        self.steps_box = QtWidgets.QWidget()
        col.addWidget(self.auto_card)
        col.addWidget(self.steps_box)                  # as tall as its steps; the marks' table, when open, takes the room (show_hand)
        col.addWidget(self.report_card)
        # over the objects' cards: how many there are, and one press that folds them all or opens them all (Jacob,
        # 2026-12-11: "easier to see how many there are and find the object of interest")
        self.cards_head = QtWidgets.QWidget()
        head = QtWidgets.QHBoxLayout(self.cards_head)
        head.setContentsMargins(0, 4, 0, 0)
        self.cards_count = muted()
        self.cards_count.setWordWrap(False)
        self.cards_count.setStyleSheet(f"color: {MUTED}; font-size: 10px; letter-spacing: 1px;")
        self.cards_fold = QtWidgets.QToolButton()
        self.cards_fold.setAutoRaise(True)
        self.cards_fold.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cards_fold.clicked.connect(lambda _=False: self.fold_cards())
        head.addWidget(self.cards_count, 1)
        head.addWidget(self.cards_fold)
        self.cards_head.hide()
        col.addWidget(self.cards_head)
        self._cards_open = {}                         # an object's folder -> True (open) or False (folded): the person's choice
        self.object_cards, self.object_cards_box = {}, QtWidgets.QVBoxLayout()     # a card for each of several objects' reports
        self.object_cards_box.setContentsMargins(0, 0, 0, 0)
        self.object_cards_box.setSpacing(10)
        col.addLayout(self.object_cards_box)
        self.mode_button = QtWidgets.QPushButton()
        self.mode_button.setStyleSheet(QUIET)
        self.mode_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mode_button.setAutoDefault(False)
        self.mode_button.clicked.connect(lambda _=False: self.set_advanced(not self.advanced))
        mode = QtWidgets.QHBoxLayout()
        mode.addWidget(self.mode_button)
        mode.addStretch(1)
        col.addLayout(mode)
        steps = QtWidgets.QVBoxLayout(self.steps_box)
        steps.setContentsMargins(0, 0, 0, 0)
        steps.setSpacing(10)
        for st in self.steps:
            steps.addWidget(st)

        # by hand: the classes, the loupe, the marks, the detector's settings
        self.hand_toggle = QtWidgets.QToolButton()
        self.hand_toggle.setText("Mark the object by hand")
        self.hand_toggle.setToolTip("click the object yourself on two or more frames when the computer cannot find it")
        self.hand_toggle.setCheckable(True)
        self.hand_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.hand_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.hand_toggle.setAutoRaise(True)
        self.hand_toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        steps.addWidget(self.hand_toggle)
        self.hand = QtWidgets.QWidget()
        hand = QtWidgets.QVBoxLayout(self.hand)
        hand.setContentsMargins(4, 0, 0, 0)
        why = QtWidgets.QLabel("If Find does not show the object, click it on two frames or more (a few frames apart), "
                               "then press Follow the object. Pick what you are marking first:")
        why.setWordWrap(True)
        why.setStyleSheet(f"color: {MUTED};")
        hand.addWidget(why)
        grid = QtWidgets.QGridLayout()
        for i, b in enumerate(self.class_buttons):
            grid.addWidget(b, i // 3, i % 3)
        hand.addLayout(grid)
        look = QtWidgets.QHBoxLayout()
        self.loupe = Loupe()
        look.addWidget(self.loupe)
        words = QtWidgets.QVBoxLayout()
        self.cursor_label = QtWidgets.QLabel("Move the mouse pointer over the video: the close-up shows the pixels under it, "
                                             "and this line says where it is and how bright.")
        self.cursor_label.setWordWrap(True)
        self.cursor_label.setStyleSheet(f"color: {MUTED};")
        words.addWidget(self.cursor_label)
        self.velocity_label = QtWidgets.QLabel()
        self.velocity_label.setWordWrap(True)
        self.velocity_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        words.addWidget(self.velocity_label)
        words.addStretch(1)
        look.addLayout(words, 1)
        hand.addLayout(look)
        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["what", "frame", "x", "y", "how"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(150)
        self.table.cellClicked.connect(self._row_clicked)
        hand.addWidget(self.table, 1)
        det = QtWidgets.QHBoxLayout()
        self.cand_box = QtWidgets.QCheckBox(f"show spots ({key_of('candidates')})")
        self.cand_box.setToolTip(actions.tip(rows["candidates"]))
        self.cand_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cand_box.toggled.connect(self.set_candidates)
        self.size_box = QtWidgets.QSpinBox()
        self.size_box.setRange(3, 60)
        self.size_box.setValue(9)
        self.size_box.setSuffix(" pixels")
        self.size_box.setToolTip("how big a spot the computer looks for")
        self.size_box.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.size_box.setKeyboardTracking(False)
        self.size_box.valueChanged.connect(lambda _: (self._candidates_stale(), self.view is not None and self.view.setFocus()))
        self.dark_box = QtWidgets.QCheckBox("dark")
        self.dark_box.setToolTip("look for an object that is darker than what is around it, not brighter")
        self.dark_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.dark_box.toggled.connect(lambda _: self._candidates_stale())
        self.auto_box = QtWidgets.QCheckBox("choose for me")
        self.auto_box.setChecked(True)
        self.auto_box.setToolTip("let the computer choose the spot size, and bright or dark, from your marks")
        self.auto_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        det.addWidget(self.cand_box)
        det.addWidget(self.size_box)
        det.addStretch(1)
        hand.addLayout(det)
        det2 = QtWidgets.QHBoxLayout()                 # two rows: in one the panel was wider than its dock
        det2.addWidget(self.dark_box)
        det2.addWidget(self.auto_box)
        det2.addStretch(1)
        hand.addLayout(det2)
        steps.addWidget(self.hand, 1)
        self.hand.hide()
        self.hand_toggle.toggled.connect(self.show_hand)
        from . import sound_qt
        self.sound_card = sound_qt.SoundCard(self)    # "Measure the sound": shown when the video has sound
        col.addWidget(self.sound_card)
        col.addStretch(1)
        # where 's' writes. It was a flag's default, relative to a working directory that
        # someone who started this from a desktop never chose and cannot see
        self.case_label = FolderLabel()
        self.case_label.setWordWrap(True)
        self.case_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.case_label.setStyleSheet(f"color: {MUTED};")
        col.addWidget(self.case_label)
        area = self.side_area = QtWidgets.QScrollArea()     # the right column scrolls: an opened card is brought into view
        area.setWidgetResizable(True)
        area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)     # it scrolls down, never sideways
        area.setWidget(side)
        area.setMinimumWidth(380)
        column = QtWidgets.QWidget()                  # the right column: a wait's card above the panel, when there is one
        column.setMinimumWidth(380)                   # as wide with a wait's card alone as with the panel: its bar was squeezed
        col_lay = QtWidgets.QVBoxLayout(column)
        col_lay.setContentsMargins(0, 0, 0, 0)
        col_lay.setSpacing(0)
        self.busy_slot = QtWidgets.QVBoxLayout()
        self.busy_slot.setContentsMargins(10, 10, 10, 0)
        self.busy_slot.setSpacing(10)                 # a download's card, done, over its frames' card: spaced as the panel's cards are
        col_lay.addLayout(self.busy_slot)
        self.ask_area = QtWidgets.QScrollArea()       # what a page over the video asks, as a card: which segment to open
        self.ask_area.setWidgetResizable(True)
        self.ask_area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.ask_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.ask_area.hide()
        col_lay.addWidget(self.ask_area, 1)
        col_lay.addWidget(area, 1)
        col_lay.addStretch(0)                         # what is left under a wait's card when it is all the column holds
        self.panel_area = area
        dock = QtWidgets.QDockWidget("Steps")
        dock.setObjectName("steps")                   # named, so that the window can remember where it is
        dock.setWidget(column)
        dock.setFeatures(QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetMovable)
        dock.setTitleBarWidget(QtWidgets.QWidget())   # a panel, not a docked tool window with a title bar
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        self.dock = dock

        self.status = QtWidgets.QLabel()
        self.statusBar().addWidget(self.status, 1)
        self.where_label = QtWidgets.QLabel()         # the video that is open, and which part: at the right, always
        self.where_label.setStyleSheet(f"color: {MUTED}; padding-right: 6px;")
        self.statusBar().addPermanentWidget(self.where_label)
        self.statusBar().setSizeGripEnabled(False)
        self._build_menus()
        self.advanced = None
        self.set_advanced(False)                      # every window starts in Auto Mode, whatever the last one was in

    def _build_video(self):
        """The video's page: the frame, its controls, the timeline, and under them the work area that Find
        and Measure open in. Made for each video that is loaded; the frame around it is `_build`."""
        rows, clip = ROWS, self.clip
        self.view = FrameView(clip.W, clip.H)
        self.view.pressed.connect(self._place)
        self.view.measured.connect(self._measured)
        self.view.boxed.connect(self._boxed)
        self.view.hovered.connect(self._hover)
        self.timeline = Timeline(clip.n0, clip.n1, float(self.fps))
        self.timeline.scrubbed.connect(self._scrub)

        bar = QtWidgets.QHBoxLayout()
        bar.setContentsMargins(8, 4, 8, 0)
        self.time_label = QtWidgets.QLabel()
        # As wide as the widest it can say, and never wider or narrower: digits differ in width in most
        # fonts, and a label that grew and shrank with them pushed the buttons beside it left and right
        # while the video played (Jacob, PR23, 2026-09-25).
        widest = 0
        for d in "0123456789":
            self.time_label.setText(re.sub(r"\d", d, self._time_text(clip.n1)))
            widest = max(widest, self.time_label.sizeHint().width())
        self.time_label.setFixedWidth(max(120, widest + 4))
        bar.addWidget(self.time_label)
        bar.addStretch(1)
        # to the start, a frame back, play and pause, a frame on, to the end, stop (Jacob, 2026-09-25: all of them there)
        for icon_, text, act in (("start", "⏮", "first"), (None, "◂1", "prev"), ("play", "▶", "play"),
                                 (None, "1▸", "next"), ("end", "⏭", "last")):
            b = self._button(text, act)
            if icon_ is not None:
                b.setIcon(media_icon(icon_))
                b.setIconSize(QtCore.QSize(18, 18))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            if act == "play":
                b.setIconSize(QtCore.QSize(26, 26))
                self.play_button = b
            bar.addWidget(b)
        stop = QtWidgets.QToolButton()
        stop.setIcon(media_icon("stop"))
        stop.setIconSize(QtCore.QSize(18, 18))
        stop.setToolTip("stop, and go back to the first frame (space, then Home)")
        stop.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        stop.clicked.connect(self.stop_play)
        self.stop_button = stop
        bar.addWidget(stop)
        self.sound = SoundControl(self.video_path(), self._sound_of, resume=self._sound_play, on_state=self._sound_known)
        bar.addWidget(self.sound.button)              # the sound with the picture, when the video has any
        bar.addStretch(1)
        self.speed_label = QtWidgets.QComboBox()
        self.speed_label.addItems([f"{v}× speed" for v in SPEEDS])
        self._speed_tip = (f"how fast it plays ({actions.spoken(rows['slower'].keys[0])} and "
                           f"{actions.spoken(rows['faster'].keys[0])})")
        self.speed_label.setToolTip(self._speed_tip)
        self.speed_label.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.speed_label.activated.connect(lambda i: self.change_speed(i - self._speed))
        bar.addWidget(self.speed_label)
        self.frame_box = QtWidgets.QSpinBox()
        self.frame_box.setRange(clip.n0, clip.n1)
        self.frame_box.setPrefix("frame ")
        self.frame_box.setSuffix(f" of {clip.n1}")
        self.frame_box.setToolTip("type a frame number to go to it")
        self.frame_box.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.frame_box.setKeyboardTracking(False)
        self.frame_box.valueChanged.connect(self._frame_typed)
        bar.addWidget(self.frame_box)

        mid = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(mid)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addWidget(self.view, 1)
        self.check_slot = QtWidgets.QVBoxLayout()      # "Check the track", when there is a track to check: under the video
        lay.addLayout(self.check_slot)
        lay.addLayout(bar)
        lay.addWidget(self.timeline)
        # under the video and its controls, a work area: Find and Measure open there, in the window, not in
        # windows of their own (Jacob, 2026-09-25); the line between the two can be dragged
        self.work = QtWidgets.QWidget()
        self.work_layout = QtWidgets.QVBoxLayout(self.work)
        self.work_layout.setContentsMargins(6, 6, 6, 6)
        self.work.hide()
        self.split = QtWidgets.QSplitter(Qt.Orientation.Vertical)
        self.split.setObjectName("work_split")
        self.split.addWidget(mid)
        self.split.addWidget(self.work)
        self.split.setChildrenCollapsible(False)
        self._work_dragged = False                    # once the person has moved the line, their place stands for the session
        self.split.splitterMoved.connect(lambda *_: setattr(self, "_work_dragged", True))
        self.note = Toast(self.view)                  # a line for the person, over the foot of the video, for a while
        self.view.resized.connect(lambda: self.note.isVisible() and self.note.place())
        self.view.setAcceptDrops(False)               # (a view takes drops for its scene; this one has nothing to give them to)

    # -- the pages over the video --------------------------------------------------------------
    def show_page(self, page):
        """A page in front, until it is closed. Another page in front goes, unless it is waiting for an
        answer (`Page.keep`): this one then opens over it, and closing this one comes back to it."""
        for other in list(self._pages):
            if other is not page and not other.keep:
                other.close()
        if page in self._pages:
            self._pages.remove(page)
        self._pages.append(page)
        if self.stack.indexOf(page) < 0:
            self.stack.addWidget(page)
        self._show_front()

    def page_closed(self, page):
        """A page has closed (`Page.closeEvent`): out of the stack, and what was under it is in front."""
        if page in self._pages:
            self._pages.remove(page)
        if self.stack.indexOf(page) >= 0:
            self.stack.removeWidget(page)
        # Not deleteLater: whoever holds the page (a test, the panel that made it) may still ask it things. Once
        # Qt's own close() is over, it is Python's, and goes when nothing holds it any more.
        QtCore.QTimer.singleShot(0, lambda: page.setParent(None))
        self._show_front()

    def _show_front(self):
        front = self._pages[-1] if self._pages else (self.split if self.split is not None else self.home)
        self.stack.setCurrentWidget(front)
        if hasattr(front, "take_focus"):
            front.take_focus()
        elif front is self.split:
            self.view.setFocus()
        self._pages_changed()

    def show_video(self):
        """The video in front: the pages over it close, except one waiting for an answer, which stays."""
        for p in list(self._pages):
            if not p.keep:
                p.close()
        self._show_front()

    def _pages_changed(self):
        """Which keys and menu entries are live: see ANYTIME and PAGE_OK."""
        on_video = self.split is not None and self.stack.currentWidget() is self.split
        loaded = self.clip is not None
        for i, act in self.acts.items():
            act.setEnabled(i in ANYTIME or (loaded and (on_video or i in PAGE_OK)))
        self.acts["start_over"].setEnabled(self.can_start_over())     # ... and only with something saved to start over from

    def set_advanced(self, on):
        """Advanced Mode: the three steps and marking by hand in place of the one button's card (View -> Advanced Mode,
        or the button under the cards, which then says Auto Mode); off, Auto Mode, the card alone. Not remembered, and
        never turned on by the window itself (Jacob, 2026-10-22: "Auto Mode should be enabled by default, the user should
        have to click to get Advanced Mode"): every window starts in Auto Mode, and a click on the video there is not a
        mark (`_place`). Only a button that asks for work by hand turns it on as well: No on the track's pictures, and
        the queue's Open in the window."""
        on = bool(on)
        if on == self.advanced:
            return
        self.advanced = on
        self.mode_button.setText("Auto Mode" if on else ROWS["advanced"].text)
        self.mode_button.setToolTip("back to the one button that finds, follows and measures the object" if on else
                                    actions.tip(ROWS["advanced"]))
        self.auto_card.setVisible(not on)
        self.steps_box.setVisible(on)
        if on:
            self._open_hand()
        if hasattr(self, "acts"):
            self._sync_actions()
        self.say_steps()

    def change_storage(self):
        """The home page's Change…, and Preferences': a new storage folder, and both say so."""
        if choose_storage(self):
            self.home.refresh()
            if getattr(self, "prefs_page", None) is not None:
                self.prefs_page.storage.setText(storage_line())

    def draw_now(self):
        """The window drawn as it is now, not when the event loop next turns: before work that does not turn it. What
        the person does meanwhile waits for that turn; nothing of it is acted on here."""
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def end_waits(self):
        """Every wait's card in the right column goes, the done ones with the last: what they waited for is over.
        One that is no part of an opening stays (`BusyCard.stays`: the add-on being installed)."""
        for card in [self.busy_slot.itemAt(i).widget() for i in range(self.busy_slot.count())]:
            if card is not None and not getattr(card, "stays", False):
                card.close()

    def back_text(self):
        """What a page's way back says: there is no video to go back to on the home page."""
        return "← Back to the video" if self.clip is not None else "← Back"

    def watch_update(self, check):
        """An update check (`mcdonald.update.Check`) still on its way when the window opens: offered when it
        comes, never waited for. Yes closes the window, for the helper to update the program and open it again."""
        if check is None or getattr(check, "offered", False):
            return
        self._update_check = check
        self._update_poll = QtCore.QTimer(self)
        self._update_poll.setInterval(250)

        def answered():
            if check.is_alive():
                return
            self._update_poll.stop()
            check.offered = True
            if check.found and offer_update(check.found):
                self._closing = True
                self.close()
        self._update_poll.timeout.connect(answered)
        self._update_poll.start()

    def asking(self, panel):
        """`panel` in the right column, in place of the side panel, while a page over the video asks what it holds
        (the segment step's card); None puts the side panel back."""
        old = self.ask_area.takeWidget()              # the holder: taken, so that the scroll area does not delete it
        if old is not None:
            for card in old.findChildren(QtWidgets.QFrame, options=Qt.FindChildOption.FindDirectChildrenOnly):
                card.hide()
                card.setParent(None)                  # the page's own, still: it may be asked things after
            old.deleteLater()
        if panel is not None:
            holder = QtWidgets.QWidget()
            lay = QtWidgets.QVBoxLayout(holder)
            lay.setContentsMargins(10, 10, 10, 10)
            lay.addWidget(panel)
            lay.addStretch(1)
            panel.show()
            self.ask_area.setWidget(holder)
        self.ask_area.setVisible(panel is not None)
        self.say_column()

    def say_column(self):
        """What the right column holds: the side panel once a video is open, the card of a page that asks, and a
        wait's card. With none of them it is not there at all -- the home page has the window to itself (Jacob,
        2026-10-12: "Measure the object" only once a video is open)."""
        asking = self.ask_area.widget() is not None
        self.panel_area.setVisible(self.clip is not None and not asking)
        self.dock.setVisible(self.clip is not None or asking or self.busy_slot.count() > 0)

    def _say_empty(self):
        """The window with nothing in it: the side panel grey, the steps quiet, the home page in front."""
        self.home.refresh()
        self.side.setEnabled(False)
        self.say_column()
        for st in self.steps:
            st.show_stage("todo")
        for b in (self.report_button, self.several_button, self.check_button):
            b.hide()
        self.auto_card.say()
        self.report_card.hide()
        for card in list(self.object_cards.values()):
            self.object_cards_box.removeWidget(card)
            card.setParent(None)
        self.object_cards.clear()
        self.status.setText("")
        self.where_label.setText("")
        self.case_label.setText("")
        self._retitle()
        self._show_front()

    def _build_menus(self):
        """Every row of actions.ACTIONS as a QAction: in a menu, with its shortcut, and its
        help in the status bar while the pointer is on it. There is no keyPressEvent: a key
        that is not in the table does nothing, and one that is cannot go missing from the menus."""
        self._handlers = self.handlers()
        self.acts, menus, classes = {}, {}, QtGui.QActionGroup(self)
        for name in actions.MENUS:
            menus[name] = self.menuBar().addMenu(f"&{name}")
        for a in actions.for_window("qt"):
            if a.menu not in menus:                   # "Edit>Nudge the mark": a submenu, made when first met
                top, sub = a.menu.split(">")
                menus[a.menu] = menus[top].addMenu(sub)
            act = self.acts[a.id] = QtGui.QAction(a.text, self)
            act.setShortcuts([QtGui.QKeySequence(k) for k in a.keys])
            act.setStatusTip(a.help or a.group.help)
            act.setCheckable(a.check)
            # macOS moves an action it takes for Quit or About into the application menu,
            # going by its text. Only Quit and Preferences may go: Preferences is mcDonald -> Settings there
            roles = {"quit": QtGui.QAction.MenuRole.QuitRole, "preferences": QtGui.QAction.MenuRole.PreferencesRole}
            act.setMenuRole(roles.get(a.id, QtGui.QAction.MenuRole.NoRole))
            if a.id.startswith("class_"):
                classes.addAction(act)
            act.triggered.connect(lambda _=False, i=a.id: self.do(i))
            if a.sep:
                menus[a.menu].addSeparator()
            menus[a.menu].addAction(act)
            self.addAction(act)                       # the window's too, so the shortcut does not depend on the menu bar

    def handlers(self):
        """What each row of actions.ACTIONS is, in this window. Those that reach the video's own widgets
        do so when pressed, not here: the window may be built before any video is open."""
        h = {"open_clip": self.open_clip, "open_id": self.open_by_id, "whole_video": self.whole_video, "open_marks": self.open_marks,
             "open_share": self.open_share, "share": self.share_for_review, "redact": self.redact_video,
             "save_to": self.save_to, "start_over": self.start_over,
             "save": self.finish, "quit": self.save_and_quit, "undo": lambda: self._undo.undo(), "redo": lambda: self._undo.redo(),
             "delete": self.delete_here, "fit": lambda: self.view.fit(), "overview": self.open_overview,
             "candidates": lambda: self.set_candidates(not self._cand_on), "other_frames": self.toggle_other_frames,
             "prev": lambda: self.goto(self.n - 1), "next": lambda: self.goto(self.n + 1),
             "back10": lambda: self.goto(self.n - 10), "on10": lambda: self.goto(self.n + 10),
             "first": lambda: self.goto(self.clip.n0), "last": lambda: self.goto(self.clip.n1),
             "prev_marked": lambda: self._marked_neighbour(-1), "next_marked": lambda: self._marked_neighbour(+1),
             "play": self.toggle_play, "slower": lambda: self.change_speed(-1), "faster": lambda: self.change_speed(+1),
             "link": self.toggle_link, "keys": self.show_keys,
             "find": self.find_object, "auto": lambda: self.auto.toggle(),
             "advanced": lambda: self.set_advanced(not self.advanced),
             "measure": self.measure, "report": self.show_report, "folder": self.open_folder,
             "several": self.show_several, "sound": self.show_sound,
             "first_run": self.show_first_run, "about": self.show_about, "preferences": self.show_preferences,
             "check_update": self.check_for_updates, "record": self.record}
        h.update({f"class_{i + 1}": lambda i=i: self.set_class(i) for i in range(len(CLASSES))})
        h.update({act: lambda d=d: self.nudge(*d) for act, d in actions.NUDGES.items()})
        return h

    def do(self, act):
        """One way in for a menu, a shortcut and a button."""
        self._handlers[act]()
        self._sync_actions()

    def _sync_actions(self):
        """The ticks in the menus, from the state they stand for. Qt ticks a checkable action
        when it is triggered, whether or not what it asked for then happened."""
        on = {"candidates": self._cand_on, "other_frames": self._show_track, "advanced": self.advanced,
              **{f"class_{i + 1}": i == self.cls for i in range(len(CLASSES))}}
        for act, state in on.items():
            self.acts[act].setChecked(bool(state))

    @QtCore.Slot()
    def _retitle(self, *_):
        """The video first, then the program, as a document's window is titled; a star for unsaved marks. The
        program is mcDonald wherever it is named as a product -- the home page, About, the update offer, here --
        and mcdonald as the command (2026-10-09)."""
        if self.ms is None:
            self.setWindowTitle("mcDonald")
            return
        self.setWindowTitle(f"{self.ms.tag}{'' if self._undo.isClean() else ' *'} — mcDonald")

    # -- where we are ----------------------------------------------------------------------
    def goto(self, n):
        n = int(np.clip(n, self.clip.n0, self.clip.n1))
        forward = n >= self.n
        self.n = n
        self._img = self.store.get(n)
        self.view.pix.setPixmap(QtGui.QPixmap.fromImage(self._img))
        ahead = 32 if self._playing else 8
        step = 1 if forward else -1
        self.store.want([n + step * k for k in range(1, ahead + 1)] + [n - step * k for k in range(1, 5)])
        self.draw()

    def _time_text(self, n):
        """The clock: where this frame is in time, of how long. The frame's number is the box at the right of the
        bar, once (it was here too, 2026-10-09)."""
        fps = float(self.fps)
        return f"<b>{clock((n - 1) / fps)}</b> / {clock((self.clip.n1 - 1) / fps)}"

    def draw(self):
        """Everything that depends on the frame or the marks, redrawn from the MarkSet."""
        sc = self.view.scene()
        for it in self._overlay:
            sc.removeItem(it)
        self._overlay = []
        here = self.ms.marks.get(CLASSES[self.cls], {})
        if self._show_track and len(here) > 1:
            ns = sorted(here)
            path = QtGui.QPainterPath(QtCore.QPointF(*here[ns[0]]))
            for k in ns[1:]:
                path.lineTo(*here[k])
            line = sc.addPath(path, QtGui.QPen(QtGui.QColor(COLOURS[self.cls]), 0, Qt.PenStyle.DotLine))
            line.setZValue(4)
            self._overlay.append(line)
            for k in ns:
                if k != self.n:
                    dot = Cross(*here[k], COLOURS[self.cls], arms=(0, 3), width=1.5)
                    dot.setZValue(4)
                    sc.addItem(dot)
                    self._overlay.append(dot)
        self.crosses = []
        for ci, c in enumerate(CLASSES):
            xy = self.ms.marks.get(c, {}).get(self.n)
            if xy:
                item = Cross(xy[0], xy[1], COLOURS[ci])
                sc.addItem(item)
                self._overlay.append(item)
                self.crosses.append(item)
        self.boxes = {}
        for ci, link in self.links.items():
            if self.n in link.track:
                box = self.boxes[ci] = Box(*link.track[self.n], disputed=link.source.get(self.n) == "disputed",
                                           label="" if ci == 0 else str(ci + 1))
                sc.addItem(box)
                self._overlay.append(box)
        self.box = self.boxes.get(self._link_class())
        self.object_boxes = {}
        for k, track in self.object_tracks.items():   # several objects: each on its frames, in its colour, with its number
            if self.n in track:
                box = self.object_boxes[k] = Box(*track[self.n], label=str(k), colour=OBJECTS[(k - 1) % len(OBJECTS)])
                sc.addItem(box)
                self._overlay.append(box)
        self.rings = []
        if self._cand_on and not self._playing:
            got = self._cand_cache.get(self._cand_key())
            if got is None:
                self._cand_wait.start()
            else:
                for rank, (x, y, v) in enumerate(got, 1):
                    ring = Ring(x, y, rank, v)
                    sc.addItem(ring)
                    self._overlay.append(ring)
                    self.rings.append(ring)
        self.status.setText(status_line(self.clip, self.ms, self.n, self.cls))
        self.time_label.setText(self._time_text(self.n))
        self.frame_box.blockSignals(True)
        self.frame_box.setValue(self.n)
        self.frame_box.blockSignals(False)
        for i, b in enumerate(self.class_buttons):
            b.setChecked(i == self.cls)
        self._sync_actions()
        self._timeline_state()
        self._look()

    @QtCore.Slot(int)
    def _frame_arrived(self, n):                     # from a decoding thread, queued onto this one
        self._timeline_state()

    def _timeline_state(self):
        if self.timeline is None:                     # a frame decoded for a video that has since been unloaded
            return
        link = self.link
        self.timeline.show_state(self.n, self.ms.marks, self.store.cached(),
                                 sorted(link.track) if link is not None else (), link.disputed() if link is not None else ())

    def marks_changed(self):
        """The table and the velocity, which change with the marks and not with the frame."""
        rows = [(c, n, xy) for c in CLASSES for n, xy in sorted(self.ms.marks.get(c, {}).items())]
        self.table.setRowCount(len(rows))
        for r, (c, n, (x, y)) in enumerate(rows):
            how = self.ms.how_of(c, n)
            for k, text in enumerate((c, str(n), f"{x:.2f}", f"{y:.2f}", self.ms.kind(c, n))):
                it = QtWidgets.QTableWidgetItem(text)
                it.setForeground(QtGui.QColor(COLOURS[CLASSES.index(c)]))
                if how:                               # who placed it, in a short sentence: the record itself is the file's
                    it.setToolTip(HOW_TIPS.get(self.ms.kind(c, n), HOW_TIPS["other"]))
                self.table.setItem(r, k, it)
        self._rows = rows
        self._say_link()
        v = self.ms.velocity()
        self.velocity_label.setText(
            "two marks on the object give its speed and direction" if v is None else
            f"moves ({v[0]:+.2f}, {v[1]:+.2f}) pixels each frame (right, down)\n"
            f"speed: {np.hypot(*v) * float(self.fps):.0f} pixels each second, at {float(self.fps):.4g} frames a second\n"
            f"linking starts from (frame, x, y) = {seed_text(self.ms.seed())}")
        self._retitle()
        self.draw()
        self._open_hand()
        self.say_steps()

    def set_class(self, i):
        self.cls = i
        self.draw()

    def _open_hand(self):
        """In Advanced Mode, "Mark the object by hand" opens by itself, once, where there is a mark put by hand: its table
        and buttons are there. It does not turn Advanced Mode on: until 2026-10-22 a mark by hand did, a click on the
        video in Auto Mode or a video whose marks were a hand's."""
        if self.advanced and not self._hand_opened and self.ms is not None \
                and any(self.ms.kind(c, n) == "hand" for c, frames in self.ms.marks.items() for n in frames):
            self._hand_opened = True
            self.show_hand(True)

    def show_hand(self, on=True):
        """Open or fold "Mark the object by hand"."""
        self.hand_toggle.blockSignals(True)
        self.hand_toggle.setChecked(on)
        self.hand_toggle.blockSignals(False)
        self.hand_toggle.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.hand.setVisible(on)
        self.side.layout().setStretchFactor(self.steps_box, 1 if on else 0)    # folded, the steps are no taller than they need
        self.status.setVisible(on)                     # what is being marked, and how many: for marking by hand

    def start_ruler(self, done):
        """Measure a length on the frame: the next drag on the video is a ruler, not a mark (Jacob, 2026-09-25:
        the ship's length in PR149, to give as the reference object). `done(length_px)` is called at the end;
        starting again, or `stop_ruler`, gives up. The video comes to the front first: the report card's form can ask
        for it while the report's page is over the video."""
        self.show_video()
        self.stop_boxing()                            # a drag is one thing at a time: a length, not a box
        self._ruler_done = done
        self.view.ruler = True
        self.view.setCursor(Qt.CursorShape.SizeAllCursor)
        self.note.setText("Measuring a length: drag along it on the video, from one end to the other. Zoom in with "
                          "the wheel for a sharper end.")

    def start_point(self, done):
        """A point on the frame: the next click on the video (or a drag: its middle) is `done(frame, x, y)` in the
        video's own pixels, not a mark -- where the sea's horizon is, for the horizon step (the plain form's "Where is
        the sea's horizon?", 2026-10-29). Made with the ruler, as `start_ruler`."""
        self.start_ruler(done)
        self._ruler_point = True
        self.view.setCursor(Qt.CursorShape.CrossCursor)
        self.note.setText("Click the line where the sea meets the sky, on the video.")

    def stop_ruler(self):
        self.view.ruler, self._ruler_done, self._ruler_point = False, None, False
        self.view.setCursor(Qt.CursorShape.CrossCursor)

    def set_known(self, values):
        """What the person knows of this video (`known_qt`: the segment step, the report card, the Measure form),
        with `values` over it -- None takes one away: remembered for the video, and shown in the Measure form,
        whose fields the one press and the queue of several objects read."""
        now = dict(self.known_values)
        for k, v in values.items():
            if v is None:
                now.pop(k, None)
            else:
                now[k] = v
        self.known_values = now
        if self.clip is not None and getattr(self.clip, "video", None) is not None:
            from . import known_qt
            known_qt.remember(self.clip, values)
        if self.measure_panel is not None:
            self.measure_panel.show_known(now)

    def _measured(self, a, b):
        length = math.hypot(b.x() - a.x(), b.y() - a.y())
        done, point = getattr(self, "_ruler_done", None), getattr(self, "_ruler_point", False)
        self.stop_ruler()
        if point:                                     # a point, not a length: the click, or the drag's middle
            x, y = (a.x() + b.x()) / 2, (a.y() + b.y()) / 2
            self.note.setText(f"The sea's horizon: at ({x:.0f}, {y:.0f}) on frame {self.n}.")
            if done is not None:
                done(self.n, x, y)
            return
        self.note.setText(f"{length:.1f} pixels, from ({a.x():.1f}, {a.y():.1f}) to ({b.x():.1f}, {b.y():.1f}) on frame "
                          f"{self.n}.")
        if done is not None:
            done(length)

    def show_work(self, panel):
        """Open a panel (Find, Measure) in the work area under the video; any other there is put away
        (hidden, not closed: a search or a measurement under way goes on). The video comes to the front
        first, from under any page that was over it."""
        self.show_video()
        if panel.parentWidget() is not self.work:
            self.work_layout.addWidget(panel)
        for i in range(self.work_layout.count()):
            other = self.work_layout.itemAt(i).widget()
            if other is not None and other is not panel:
                other.hide()
        panel.show()
        self.work.show()
        self.fit_work(panel)

    def fit_work(self, panel):
        """The work area takes what its panel needs -- Find's list of rows, Measure's form -- and no more
        than 0.45 of the height; the video has the rest. Until 2026-09-26 it took 0.45 whatever was in
        it, and the video was a third of the window over an empty box. Once the person has dragged the
        line, their place stands."""
        if self._work_dragged or self.work.isHidden():
            return
        h = max(self.split.height(), 600)
        need = getattr(panel, "wanted_height", panel.sizeHint().height)() + 16
        want = min(max(need, 160), int(h * 0.45))
        self.split.setSizes([h - want, want])

    def work_changed(self):
        """A panel was closed: with none left open, the video has the room again."""
        def later():
            if self.work is None:                     # the video went with its work area
                return
            if not any(self.work_layout.itemAt(i).widget() is not None and self.work_layout.itemAt(i).widget().isVisibleTo(self.work)
                       for i in range(self.work_layout.count())):
                self.work.hide()
            self.say_steps()
        QtCore.QTimer.singleShot(0, later)

    def say_steps(self):
        """Where the job stands, on the three steps: which is done, which is next -- and on the one button
        above them (`auto_qt.AutoCard.say`), which reads the steps."""
        if not hasattr(self, "steps") or self.clip is None:
            return
        obj = self.ms.marks.get(CLASSES[0], {})
        kinds = {self.ms.kind(CLASSES[0], n) for n in obj}
        panel = self.find_panel
        link = self.links.get(0)
        followed = bool(link is not None and link.track) and not self._link_busy     # a track still growing is not followed yet
        report = Path(f"{self.out}_case.md").exists()
        mp = self.measure_panel
        measuring = mp is not None and getattr(mp, "running", lambda: False)()
        find, follow, measure = self.steps
        for st in self.steps:
            st.busy.set_fraction(None)
        if obj:
            find.show_stage("done", f"{len(obj)} mark{'s' if len(obj) != 1 else ''} on the object"
                                    + (", chosen from what Find showed" if kinds == {"proposed"} else
                                       ", put by hand" if "proposed" not in kinds else ""))
        elif panel is not None and panel.running():
            fr, line = panel.progress()
            find.busy.set_fraction(fr)
            find.show_stage("busy", line[:1].upper() + line[1:] + ".", command="look", jewels=panel.jewels())   # `look --propose`
        elif panel is not None and panel.proposals:
            find.show_stage("next", f"{len(panel.proposals)} found. Under the video, press “This is it” on the "
                                    "object, or open “Mark the object by hand” below if it is not there.")
        else:
            find.show_stage("next")
        self.find_button.setText("Show what Find found" if panel is not None and panel.proposals and not obj else
                                 "Find the object")
        self.link_button.setText("Stop following" if self._link_busy else
                                 "Follow again" if followed else "Follow the object")
        self.link_button.setEnabled(bool(obj) or self._link_busy)
        said = self.link_label.text()
        if self._link_busy:
            now = self._link_now
            follow.busy.set_fraction(self._follow_fraction(now))
            follow.show_stage("busy", FOLLOW_SHORT.get(now.stage, now.say) if now is not None else "Starting…",
                              command="mark", jewels=self._follow_jewels())     # `mark --no-window --link`
        elif followed and self.track_ok is None and self._strips is None:
            follow.show_stage("next", "Making track pictures…", press=False)
        elif followed and self.track_ok is None and self._strips:
            follow.show_stage("next", "Check the track below the video" if self.track_strip is not None and self.track_strip.isVisible()
                              else "Press “Check the track” to see the pictures along it, and say whether the box is on the object",
                              press=False)
        elif followed and self.track_ok is False:
            follow.show_stage("next", "You said the track goes off the object. Go to a frame where it is wrong, click the "
                                      "object there (Mark the object by hand), then press Follow again.")
        else:
            follow.show_stage("done" if followed else "next" if obj else "todo",
                              "Track checked: on the object" if followed and self.track_ok else said)
        self.check_button.setVisible(followed and not self._link_busy and bool(self._strips))
        stopping = measuring and mp._stop.is_set()
        self.measure_button.setText("Stopping…" if stopping else "Stop measuring" if measuring else "Measure")
        self.measure_button.setEnabled((measuring and not stopping) or ((followed or bool(obj)) and not self._link_busy and not measuring))
        if measuring:
            fr, line = mp.progress()
            measure.busy.set_fraction(fr)
            if mp.sheet_path and not mp._answered.is_set():
                measure.show_stage("next", line, press=False, jewels=mp.jewels())     # the person's turn, part way through
            else:
                measure.show_stage("busy", ("Regenerating · " if report else "") + line[:1].upper() + line[1:],
                                   command=mp.command, jewels=mp.jewels())
        else:
            took = mp.elapsed.text() if mp is not None and "in all" in mp.elapsed.text() else ""
            measure.show_stage("done" if report else "next" if followed and self.track_ok is True else "todo",
                               ("The report is ready" + (f" ({took})." if took else ".")) if report else "")
        self.report_button.setVisible(report and not measuring)
        # More than one object (several_qt): each is a folder with its own report, and the window has no object of
        # its own while they are measured. The three steps then say how those stand.
        sp = self.several_panel
        self.several_button.setVisible(sp is not None and bool(sp.rows))
        if sp is not None and sp.rows and not obj and not measuring and not self._link_busy:
            n = len(sp.rows)
            ready = sum(1 for r in sp.rows.values() if r.thing.report is not None)
            if not (panel is not None and panel.running()):
                find.show_stage("done", f"{n} object{'s' if n != 1 else ''} chosen from what Find showed, each in a folder of its own")
            if sp.running():
                fr, line = sp.progress()
                follow.show_stage("todo", "Each one is followed when its turn comes.")
                measure.busy.set_fraction(fr)
                measure.show_stage("busy", line, command=sp.command, jewels=sp.jewels())
            else:
                follow.show_stage("done" if ready else "todo", "Each one was followed when its turn came." if ready else "")
                measure.show_stage("done" if ready == n else "next",
                                   f"{ready} of {n} report{'s' if n != 1 else ''} {'are' if ready != 1 else 'is'} ready. "
                                   "Press “Show the objects” for the list.", press=False)
        self.refresh_report_cards()
        self.auto_card.say()

    def _follow_fraction(self, link):
        """How far following has got, for step 2's bar: the share of the spot sizes tried while it chooses
        one, then the share of the open frames the detector has been run on; None while it builds the masks.
        Each is a bar of its own, filled from empty, with a jewel under it (`_follow_jewels`); until 2026-10-20
        the sizes were the first fifth of one bar and the frames the rest."""
        if link is None or link.stage == "masks":
            return None
        if link.stage == "scale":
            return min(1.0, len(link.sweep) / (2 * len(autolink.SIZES)))
        if link.n_lo is None or link.n_hi is None:
            return None
        return min(1.0, max(0, link.n_hi - link.n_lo + 1) / (self.clip.n1 - self.clip.n0 + 1))

    def _follow_jewels(self):
        """(what each bar of the follow is for, how many are over), for the jewels under step 2's bar."""
        many = len({ci for ci, _ in self._follow_parts if ci != "masks"}) > 1
        return ([(f"{CLASSES[ci]}, " if many and ci != "masks" else "") + PART_WORDS[what if ci != "masks" else "masks"]
                 for ci, what in self._follow_parts], self._follow_part)

    # -- marks -----------------------------------------------------------------------------
    def _place(self, p, snap=False):
        if not self.advanced:                         # marking by hand is Advanced Mode's, which only the person turns on
            how = "press Advanced Mode below the cards" if self.mode_button.isVisible() else "choose View → Advanced Mode"
            self.note.setText(f"To mark the object by hand, {how}. A click on the video puts a mark there.")
            return
        if snap:
            self._snap(p.x(), p.y())
        else:
            self._undo.push(_Put(self, CLASSES[self.cls], self.n, (p.x(), p.y())))

    def _snap(self, x, y):
        """Put the mark on the detector's nearest candidate, if there is one close by, and
        record that. Asks the detector first if this frame has not been through it."""
        key = self._cand_key()
        if key not in self._cand_cache:
            self._snap_wait = (key, self.cls, x, y)
            self._ask_detector(force=True)
            return
        self._snap_wait = None
        kind = f"{'dark' if key[2] else 'bright'} {key[1]}-pixel"
        near = min(self._cand_cache[key], key=lambda c: np.hypot(c[0] - x, c[1] - y), default=None)
        d = None if near is None else float(np.hypot(near[0] - x, near[1] - y))
        if d is None or d > SNAP_PX:
            self.note.setText(f"No mark was placed: the computer found no {kind} spot within {SNAP_PX:g} pixels of your click"
                              + ("" if d is None else f" (the nearest is {d:.0f} pixels away)")
                              + ". Click without shift to mark by hand, or change the spot size.")
            return
        how = f"snapped to the {key[1]} px {'dark' if key[2] else 'bright'} candidate {d:.1f} px from a click at ({x:.1f}, {y:.1f})"
        self._undo.push(_Put(self, CLASSES[self.cls], self.n, (near[0], near[1]), how=how))      # `how` is the record, in the files' words
        self.note.setText(f"The mark was put on the {kind} spot the computer found, {d:.1f} pixels from your click. "
                          "That place is the computer's, not yours, and the saved files say so.")

    def nudge(self, dx, dy):
        xy = self.ms.marks.get(CLASSES[self.cls], {}).get(self.n)
        if xy is not None:                           # a nudged mark is a hand's again, wherever it came from
            self._undo.push(_Put(self, CLASSES[self.cls], self.n, (xy[0] + dx, xy[1] + dy), nudge=True))

    def _scrub(self, n):
        self._scrub_to = n
        if not self._scrub_timer.isActive():
            self._scrub_timer.start()

    def delete_here(self):
        if self.ms.marks.get(CLASSES[self.cls], {}).get(self.n) is not None:
            self._undo.push(_Put(self, CLASSES[self.cls], self.n, None))

    def _row_clicked(self, row, _col):
        c, n, _ = self._rows[row]
        self.cls = CLASSES.index(c)
        self.goto(n)

    def _marked_neighbour(self, step):
        ns = [n for n in self.ms.frames(CLASSES[self.cls]) if (n - self.n) * step > 0]
        if ns:
            self.goto(min(ns) if step > 0 else max(ns))

    # -- the cursor ------------------------------------------------------------------------
    def _hover(self, p):
        self._cursor = (p.x(), p.y())
        self._look()

    def _look(self):
        if self._cursor is None or self._img is None:
            return
        x, y = self._cursor
        marks = [(self.ms.marks[c][self.n], COLOURS[i]) for i, c in enumerate(CLASSES)
                 if self.n in self.ms.marks.get(c, {})]
        self.loupe.look(self._img, x, y, marks)
        ix, iy = int(round(x)), int(round(y))
        if 0 <= ix < self.clip.W and 0 <= iy < self.clip.H:
            c = self._img.pixelColor(ix, iy)
            self.cursor_label.setText(f"x {x:.1f}   y {y:.1f}     brightness {(c.red() + c.green() + c.blue()) / 3:.0f} of 255"
                                      f"     zoom ×{self.view.magnification():.2g}")

    # -- playback --------------------------------------------------------------------------
    def speed(self):
        return SPEEDS[self._speed]

    def stop_play(self):
        """The stop button: playing ends, and the first frame is on the screen."""
        if self._playing:
            self.toggle_play()
        self.goto(self.clip.n0)

    def toggle_play(self):
        if self._playing:
            self._playing = False
            self._stop_at = None
            self._timer.stop()
            self._sound_stop()
        else:
            if self.n >= self.clip.n1:
                self.goto(self.clip.n0)
            self._playing, self._play_from, self.shown, self.skipped = True, self.n, 0, 0
            self._clock.start()
            self._timer.start()
            self._sound_play()
        self.play_button.setText("⏸" if self._playing else "▶")
        self.play_button.setIcon(media_icon("pause" if self._playing else "play"))
        self._say_speed()
        self.draw()

    def change_speed(self, step):
        self._speed = int(np.clip(self._speed + step, 0, len(SPEEDS) - 1))
        if self._playing:                            # restart the clock, or the change would apply to time already played
            self._play_from = self.n
            self._clock.start()
            self._sound_play()                        # and the sound, from here, at the new speed
        self._say_speed()

    def _say_speed(self):
        self.speed_label.setCurrentIndex(self._speed)
        self.speed_label.setToolTip(f"last played {self.shown} frames, {self.skipped} skipped" if self._playing or self.shown
                                    else self._speed_tip)

    def _tick(self):
        due = self._play_from + int(Fraction(self._clock.nsecsElapsed(), 10 ** 9) * self.fps * self.speed())
        if due > self.n:
            due = min(due, self.clip.n1 if self._stop_at is None else self._stop_at)    # a stretch's end, held up or not
            self.skipped += due - self.n - 1         # frames the clock passed while one was decoding
            self.shown += 1
            self.goto(due)
            self._say_speed()
        if self.n >= self.clip.n1 or (self._stop_at is not None and self.n >= self._stop_at):
            self.toggle_play()

    def play_stretch(self, a, b):
        """Go to frame `a` and play to frame `b`, where it stops (the shared card's "Look at" buttons). Frames outside
        the part that is open are brought into it, and said."""
        a0, b0 = a, b
        a, b = max(self.clip.n0, int(a)), min(self.clip.n1, int(b))
        if a > b:
            self.note.setText(f"Frames {a0}–{b0} are not in the part of the video that is open ({self.clip.n0}–{self.clip.n1}). "
                              "Open the video again (File → Open a video…) and choose a part that has them.")
            return
        if self._playing:
            self.toggle_play()
        self.goto(a)
        self._stop_at = b
        self.toggle_play()
        self._stop_at = b                             # toggle_play starting does not clear it; stopping does
        if (a, b) != (a0, b0):
            self.note.setText(f"Playing frames {a}–{b}: the part of {a0}–{b0} that is open.")

    # -- the sound --------------------------------------------------------------------------
    def video_path(self):
        """The open video's file, as the sound is kept by (the synthetic clips of the tests have only the marks')."""
        v = getattr(self.clip, "video", None)
        return str(v if v is not None else self.ms.video)

    def _sound_known(self, control, state):
        """Whether the open video has sound: its card in the right column shows if it has."""
        if control is self.sound:
            self.sound_card.say(state)

    def has_sound(self):
        return self.sound is not None and self.sound.state == "sound"

    def _sound_play(self):
        """The sound from the frame on the screen to where playing will stop, at the window's speed -- or nothing, if
        the video has none, it is turned off, or nothing is playing."""
        if self.sound is None:
            return
        if not self._playing:
            self.sound.stop()
            return
        end = self.clip.n1 if self._stop_at is None else self._stop_at
        fps = float(self.fps)
        self.sound.play((self.n - 1) / fps, end / fps, float(self.speed()))     # frame n starts at (n - 1) / fps

    def _sound_stop(self):
        if self.sound is not None:
            self.sound.stop()

    # -- the detector ----------------------------------------------------------------------
    def _cand_key(self):
        return self.n, self.size_box.value(), self.dark_box.isChecked()

    def set_candidates(self, on):
        self._cand_on = bool(on)
        self.cand_box.blockSignals(True)
        self.cand_box.setChecked(self._cand_on)
        self.cand_box.blockSignals(False)
        if not on:
            self.note.setText("")
        self.draw()

    def _candidates_stale(self):
        if self._cand_on:
            self.draw()

    def _ask_detector(self, force=False):
        key = self._cand_key()
        if not (self._cand_on or force) or self._playing or key in self._cand_cache or self._cand_busy is not None:
            return
        self._cand_busy = key
        self.note.setText(MASKS if self._masks is None else f"Looking for spots on frame {key[0]}…")

        def job():
            try:                                     # what the linker would be given on this frame, threshold and all
                out = vf.frame_candidates(self.clip, key[0], self._static_masks(), None, float(key[1]), key[2],
                                          autolink.MIN_RESP)
            except Exception as ex:                  # shown in the window; a dead thread would say nothing
                out = ex
            self.candidates_ready.emit(key, out)
        threading.Thread(target=job, daemon=True, name="mcdonald-detector").start()

    def _static_masks(self):
        """Once per clip, whichever of the detector and the link asks first."""
        with self._masks_lock:
            if self._masks is None:
                self._masks = vf.static_masks(self.clip)
            return self._masks

    @QtCore.Slot(object, object)
    def _got_candidates(self, key, out):
        self._cand_busy = None
        if isinstance(out, Exception):
            self.note.setText(f"Looking for spots did not work: {out}")
            return
        self._cand_cache[key] = out
        self.note.setText(f"{len(out)} spot{'' if len(out) == 1 else 's'} found on frame {key[0]}; number 1 stands out the most. "
                          "The computer finds small spots. You say which one is the object.")
        self.draw()
        if self._snap_wait is not None:              # a shift+click was waiting for this
            wkey, cls, x, y = self._snap_wait
            if wkey == key and wkey == self._cand_key() and cls == self.cls:
                self._snap(x, y)
            elif wkey == self._cand_key():
                self._ask_detector(force=True)
            else:
                self._snap_wait = None

    # -- the link --------------------------------------------------------------------------
    def _link_class(self):
        """The class whose link the timeline and the labels follow: the current one if it
        can be tracked, else the object."""
        return self.cls if CLASSES[self.cls] in LINKED else 0

    @property
    def link(self):
        return self.links.get(self._link_class())

    def linking(self):
        return self._link_busy

    def toggle_link(self):
        if self._link_busy:
            self._link_stop.set()
            return
        order = sorted((ci for ci, c in enumerate(CLASSES) if c in LINKED and self.ms.marks.get(c)),
                       key=lambda ci: ci != self._link_class())
        if not order:
            self.link_label.setText("Mark the object first. Linking starts from a mark, and a second mark gives the "
                                    "speed and direction that a fast object needs.")
            return
        self._link_stop = threading.Event()          # a new one: the last link's thread may still hold the old
        self._link_busy = True
        self.track_ok, self._strips, self._link_now = None, None, None      # a new track, not yet looked at
        if self.track_strip is not None:
            self.track_strip.close()
        for ci in [ci for ci in self.links if ci not in order]:      # its marks are gone, so its track goes too
            del self.links[ci]
            self._link_said.pop(ci, None)
            self._draw_link_path(ci)
        for ci in order:
            self._link_marks[ci] = dict(self.ms.marks[CLASSES[ci]])
            self.links.pop(ci, None)
            self._link_said[ci] = ""
            self._draw_link_path(ci)
        auto = self.auto_box.isChecked()
        size, dark = (None, None) if auto else (float(self.size_box.value()), self.dark_box.isChecked())
        building, stop, marks = self._masks is None, self._link_stop, dict(self._link_marks)
        clip, folder = self.clip, self._tmp.name      # the thread's own: a video opened meanwhile is not its
        # its bars: the picture's parts that never change, where they are not made yet; then for each thing marked the
        # spot size, unless it was given, and the following
        self._follow_parts = ([("masks", None)] if building else []) + [
            part for ci in order for part in ([(ci, "scale")] if auto else []) + [(ci, "follow")]]
        self._follow_part = 0

        def job():
            done = []
            try:
                if building:
                    self.link_progress.emit(order[0], autolink.Link("masks", MASKS))
                for ci in order:
                    last = None
                    for last in autolink.link_from_marks(clip, marks[ci], masks=self._static_masks(), size=size,
                                                         dark=dark, stop=stop.is_set, cache=self._link_cache):
                        self.link_progress.emit(ci, last)
                    if last is not None and last.track:
                        done.append((ci, last))
                    if stop.is_set():
                        break
            except Exception as ex:                  # shown in the window; a dead thread would say nothing
                self.link_progress.emit(order[0], autolink.Link("done", f"Linking did not work: {ex}", done=True))
            self.link_finished.emit()
            strips = []
            try:
                for ci, last in done:                # after 'finished': 'l' pressed meanwhile starts a new link
                    if stop.is_set():                # stopped (the video going, the window closing): none is shown, none made
                        return
                    path = os.path.join(folder, f"track_strip_{CLASSES[ci]}.png")
                    strips.append((ci, path, vf.track_strip(clip, last.track, path)))
            except OSError:                          # the window closed under us and took the directory with it
                return
            if strips and not stop.is_set():
                self.strip_ready.emit(strips)
        self._link_thread = threading.Thread(target=job, daemon=True, name="mcdonald-link")
        self._link_thread.start()
        self._link_jobs = [(t, s) for t, s in self._link_jobs if t.is_alive()] + [(self._link_thread, stop)]
        self._say_link_button()

    def _draw_link_path(self, ci):
        old = self._link_paths.pop(ci, None)
        if old is not None:
            self.view.scene().removeItem(old)
        link = self.links.get(ci)
        if link is not None and len(link.track) > 1:
            ns = sorted(link.track)
            path = QtGui.QPainterPath(QtCore.QPointF(*link.track[ns[0]]))
            for a, b in zip(ns, ns[1:]):             # a gap in the track is a gap in the line, not a chord across it
                (path.lineTo if b == a + 1 else path.moveTo)(*link.track[b])
            self._link_paths[ci] = self.view.scene().addPath(path, QtGui.QPen(QtGui.QColor(AUTO), 0))
            self._link_paths[ci].setZValue(3)

    @QtCore.Slot(int, object)
    def _on_link(self, ci, link):
        if ci == self._link_class() or not self._link_now:
            self._link_now = link                      # where it has got to, for step 2's bar
        parts = self._follow_parts
        at = (("masks", None) if link.stage == "masks" else (ci, "scale") if link.stage == "scale" else (ci, "follow"))
        if at in parts:                                # done: that thing's following is over too
            self._follow_part = max(self._follow_part, parts.index(at) + (link.stage == "done"))
        if link.track or link.done or ci not in self.links:
            self.links[ci] = link
        if link.size is not None and ci == self._link_class():   # show the choice where the detector's controls are
            for box in (self.size_box, self.dark_box):
                box.blockSignals(True)
            self.size_box.setValue(int(round(link.size)))
            self.dark_box.setChecked(bool(link.dark))
            for box in (self.size_box, self.dark_box):
                box.blockSignals(False)
        self._draw_link_path(ci)
        said = link.say
        if link.done and not link.track and self._streak_reason(ci):
            said = self._streak_reason(ci) + " " + said
        self._link_said[ci] = said
        self._say_link()
        self.draw()

    def _streak_reason(self, ci):
        """Why a follow from Find's marks found nothing, when Find itself called the thing "more like an
        edge or a line than a spot": it moves fast enough to be drawn out along its path (PR43, Jacob,
        2026-09-27: about 20 px a frame), Find sees it by its motion, and the follower's spot detector
        has nothing spot-like to hold at any size -- nor has a line-shaped one, among the ground's own
        lines. The link then follows its motion (`autolink.follow_by_motion`); this is said when even
        that found nothing, before the follower's own sentence, so the person is not sent to redo a mark."""
        cls = CLASSES[ci]
        hows = [self.ms.how_of(cls, n) or "" for n in self.ms.frames(cls)]
        if hows and all(h.startswith("proposed") and "edge or a line" in h for h in hows):
            return ("What Find found is drawn out into a line, not a spot -- it moves fast enough to smear along its path -- "
                    "and neither a spot nor its motion could be followed from these marks.")
        return None

    @QtCore.Slot()
    def _on_link_finished(self):
        self._link_busy = False
        if self._link_stop.is_set() or not any(l.track for l in self.links.values()):
            self._strips = []                         # stopped, or nothing linked: no pictures are coming to check
        self._say_link_button()

    def _say_link_button(self):
        self.say_steps()

    def _say_link(self):
        lines = []
        for ci in sorted(self._link_said):
            if not self._link_said[ci]:
                continue
            text = (f"{CLASSES[ci]}: " if len(self._link_said) > 1 else "") + self._link_said[ci]
            link = self.links.get(ci)
            if link is not None and link.track and self._link_marks.get(ci) != self.ms.marks.get(CLASSES[ci], {}):
                text += "\nThe marks have changed since this track was made. Press l to link again: only the new frames are worked out."
            lines.append(text)
        self.link_label.setText("\n\n".join(lines))
        self.say_steps()

    @QtCore.Slot(object)
    def _strips_ready(self, strips):
        """The link's pictures have come. Put under the video for a check -- unless the one-press run is going
        (Jacob, 2026-10-07: nothing may pop up that looks like a choice to make); then they wait behind step 2's
        "Check the track", and the report's track sheet is where that run's track is checked."""
        if not strips:
            return
        self._strips = strips
        if self.auto.running():
            self.say_steps()
        else:
            self._show_track_strip(strips)

    def _show_track_strip(self, strips):
        """The pipeline's own check, put in front of the person who knows which thing
        the object is. CHECK WHAT IT LOCKED ONTO, as link_track's docstring says. Under the
        video, which comes to the front from under any page over it."""
        if not strips:
            return
        self._strips = strips
        self.show_video()
        if self.track_strip is not None:
            self.check_slot.removeWidget(self.track_strip)
            self.track_strip.deleteLater()
        d = self.track_strip = QtWidgets.QFrame()     # in the window, under the video: not a window of its own
        d.setObjectName("check")
        d.setStyleSheet(f"QFrame#check {{ border: 1px solid {ACCENT}; border-radius: 8px; background: #16262a; }}")
        lay = QtWidgets.QVBoxLayout(d)
        lay.setContentsMargins(12, 8, 12, 8)
        top = QtWidgets.QHBoxLayout()
        words = QtWidgets.QVBoxLayout()
        head = QtWidgets.QLabel("Check the track: is the box on the object in every picture?")
        font = head.font()
        font.setPointSizeF(font.pointSizeF() * 1.15)
        font.setBold(True)
        head.setFont(font)
        words.addWidget(head)
        tip = QtWidgets.QLabel("Small pictures cut from the video along the track. Click one to go to its frame, or play "
                               "the video to see the box follow the object.")
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color: {MUTED};")
        words.addWidget(tip)
        top.addLayout(words, 1)
        no = QtWidgets.QPushButton("No, it goes off the object")
        no.setToolTip("click the object yourself on a frame where the box is wrong, then follow again")
        yes = QtWidgets.QPushButton("Yes, it is on the object")
        yes.setStyleSheet(PRIMARY)
        for b in (no, yes):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setAutoDefault(False)
            top.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        yes.clicked.connect(lambda: self.answer_track(True))
        no.clicked.connect(lambda: self.answer_track(False))
        lay.addLayout(top)
        d.strips = {}
        for ci, path, frames in strips:
            strip = d.strips[ci] = TrackStrip(path, frames, height=110)
            strip.chosen.connect(lambda n, ci=ci: (self.set_class(ci), self.goto(n)))
            row = QtWidgets.QHBoxLayout()
            if len(strips) > 1:
                row.addWidget(QtWidgets.QLabel(CLASSES[ci]))
            area = QtWidgets.QScrollArea()
            area.setWidget(strip)
            area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            area.setFixedHeight(strip.pixmap().height() + area.horizontalScrollBar().sizeHint().height() + 4)
            row.addWidget(area, 1)
            lay.addLayout(row)
        d.strip = d.strips[min(d.strips)]
        d.yes, d.no = yes, no
        self.check_slot.addWidget(d)
        d.show()
        self.say_steps()

    def answer_track(self, ok):
        """The person's answer to the track's strip. Yes: step 3 is next. No: marking by hand
        opens, at the first frame of the track, to put the object right where it went wrong."""
        self.track_ok = bool(ok)
        if self.track_strip is not None:
            self.track_strip.close()
        if not ok:
            self.set_advanced(True)                   # putting a track right is work by hand: the steps and the table
            self.show_hand(True)
            self.set_class(self._link_class())
            self.note.setText("Go to a frame where the box is not on the object (the pictures, or the bar under the "
                              "video), click the object there, and press Follow again.")
        self.say_steps()

    # -- overview --------------------------------------------------------------------------
    def open_overview(self):
        self.overview = Overview(self, self.clip, self.store)
        self.overview.chosen.connect(self._from_overview)
        self.show_page(self.overview)

    def _from_overview(self, n):
        self.overview.close()
        self.goto(n)

    # -- what the rows of the table are, where that is more than a line ------------------------
    def toggle_other_frames(self):
        self._show_track = not self._show_track
        self.draw()

    def save_and_quit(self):
        self.finish(show_strip=False)                # the window is going; the terminal says where the strip is
        self.close()

    def _say_case(self):
        self.case_label.setText(f"saves to {Path(self.out).parent.resolve()}")
        self.case_label.setToolTip("To change it, use File → Save to a different folder")

    def save_to(self, folder=None):
        folder = folder or choose_folder(self, "save this video's files in…", str(Path(self.out).parent))
        if folder:
            self.out = str(Path(folder) / self.ms.tag)
            # remembered for the next video: its folder goes beside this one's, if this is named for the video
            settings().setValue("cases", str(Path(folder).parent if Path(folder).name == self.ms.tag else Path(folder)))
            self._say_case()
            self.finish()

    def open_marks(self, path=None):
        """--load, from the window: continue from a marks file saved earlier."""
        path = path or choose_file(self, "open marks", str(Path(self.out).parent), "Marks (*_marks.json *.json);;All files (*)",
                                   remember="marks")
        if not path or not self.settle_unsaved():
            return
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8"))
            other = MarkSet(self.ms.tag, self.ms.video, self.ms.fps).load(path)
            if not isinstance(d.get("classes"), dict):
                raise ValueError("it has no 'classes' part")
        except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError) as ex:
            complain(self, f"{Path(path).name} is not a marks file: {ex}")
            return
        theirs = Path(str(d.get("video") or "")).name
        if theirs and theirs != Path(self.ms.video).name and not confirm(
                self, f"These marks were made on {theirs}, but this video is {Path(self.ms.video).name}. "
                      "A mark is a place on the frames of one video. Do you still want to open them on this one?"):
            return
        self.ms.marks, self.ms.how = other.marks, other.how
        self.ms.joined = other.joined                 # ... with their record of objects made one, where the file has it
        self._undo.clear()
        self._undo.resetClean()                       # they are not what this case directory holds: closing asks
        outside = sum(1 for c in other.marks.values() for n in c if not self.clip.n0 <= n <= self.clip.n1)
        self.marks_changed()
        self.note.setText(f"Opened {other.count()} marks from {Path(path).name}." +
                          (f" {outside} of them are on frames outside {self.clip.n0}–{self.clip.n1}, the part that is open. They are kept."
                           if outside else ""))

    def open_clip(self, video=None):
        """Another video, into this window in place of what is open: which part of it to open is asked on
        a page here, and the wait for its frames is here too. One still on its way in is stopped first, and this
        one opens once it has gone (`stop_opening`)."""
        video = video or choose_video(self)
        if not video or not self.settle_unsaved():
            return
        if self.stop_opening(lambda: self.open_clip(video)):
            return
        if self.clip is not None:                     # the one that was open goes first, so that the column and the middle
            self.unload()                             # are reset while the next is chosen (Jacob, 2026-10-07); cancelled,
        open_session(video, cases=self.cases, workdir=self.workdir, window=self)      # the window stays empty, as at the start

    def whole_video(self):
        """File -> Another segment of this video, and the report page's "Back to the whole video": the whole of the video
        that is open, on the segment step, to choose another segment of it (a tester, 2026-10-26: "if i want to select a
        different segement, i have to close this and reopen again"). Each segment keeps its results in a folder of its
        own, and the step lists those opened before (`segments`). The segment that is open goes first, as for any video
        opened (`open_clip`); thought better of, it opens again as it was, unless another video was asked for meanwhile."""
        if self.clip is None or not self.settle_unsaved():
            return
        if self.stop_opening(self.whole_video):
            return
        video, was, folder = self.ms.video, (self.clip.n0, self.clip.n1), str(Path(self.out).parent)
        base = self.several_base()
        base = base.parent if segments.NAME.match(base.name) else base
        self.unload()
        open_session(video, workdir=self.workdir, window=self, ask=True, results=str(base))
        if self.clip is None and self._opening is None:
            open_session(video, *was, out=folder, workdir=self.workdir, window=self)

    def stop_opening(self, then):
        """A video still on its way in -- its segment being chosen, its download, its frames being saved -- is
        stopped, and `then`, the one asked for since, starts once it has gone. False when none was on its way.
        Jacob, 2026-10-19: "When opening a new clip, make sure the old clip closes while the new one loads": the
        second opened inside the first's wait, and the first then came back over it."""
        if self._opening is None:
            return False
        self._opening.cancel(then)
        return True

    def open_by_id(self):
        key = ask_catalog_id(self)
        if key:
            self.open_clip(key)

    def record(self):
        """File -> Record a video or sound…, and the start page's Record…: a page over what is there, with a card that
        records a camera, a microphone or both (`capture_qt`; `mcdonald capture`). No video need be open."""
        from . import capture_qt
        return capture_qt.show(self)

    def open_share(self, path=None):
        """File -> Open a shared file: what someone sent (share.py), opened where they left off."""
        path = path or choose_file(self, "open a shared file", str(Path.home()), "Shared mcdonald files (*.mcdonald);;All files (*)",
                                   remember="shared")
        if not path or not self.settle_unsaved():
            return
        if self.stop_opening(lambda: self.open_share(path)):
            return
        if self.clip is not None:
            self.unload()
        open_shared(path, cases=self.cases, workdir=self.workdir, window=self)

    def share_for_review(self):
        """File -> Share for review: the card that makes a file to send, in the right column."""
        if self.clip is None:
            self.note.setText("Open a video first: a shared file is about a video, and its results.")
            return
        from . import share_qt
        if self.share_card is not None and self.share_card.m:
            self.show_share(self.share_card)          # a file that came in: its card has the answer box already
        else:
            self.show_share(share_qt.ShareCard(self))
        self.share_card.note.setFocus()

    def show_share(self, card):
        """A shared file's card at the top of the right column, in place of any before it."""
        old = self.share_card
        if old is not None and old is not card:
            old.hide()
            old.setParent(None)
        self.share_card = card
        self.side.layout().insertWidget(0, card)
        card.show()
        self.panel_area.ensureWidgetVisible(card)

    # -- redacting -----------------------------------------------------------------------------
    def redact_video(self):
        """File -> Redact this video…: the card that draws boxes to black out and writes the copy (`redact_qt`), at the top
        of the right column. Opened again, it is the same card, with its boxes."""
        if self.clip is None:
            self.note.setText("Open a video first: its boxes are drawn on the video.")
            return None
        from . import redact_qt
        if self.redact_card is None:
            self.redact_card = redact_qt.RedactCard(self)
        card = self.redact_card
        self.show_video()
        self.side.layout().insertWidget(0, card)
        card.show()
        self.panel_area.ensureWidgetVisible(card)
        if not card.boxes and not card.refused:
            card.draw()                               # the first thing to do: draw a box
        return card

    def start_boxing(self, card):
        """The next drag on the video is a box to black out, not a mark: drawn as the copy will fill it, and given to
        `card` (`RedactCard.add`). As `start_ruler`, a drag on the video in place of a click."""
        self.show_video()
        self.stop_ruler()
        self.view.boxing = card.snap
        self.view.setCursor(box_cursor())
        self.note.setText("Drawing a box to black out: drag over the part of the picture that must not be seen. Zoom in "
                          "with the wheel to place its edges.")

    def stop_boxing(self):
        if self.view is not None:
            self.view.boxing = None
            self.view._show_drawing(None)
            self.view.setCursor(Qt.CursorShape.CrossCursor)
        if self.note.text().startswith("Drawing a box"):
            self.note.setText("")

    def _boxed(self, box):
        self.stop_boxing()
        if self.redact_card is not None:
            self.redact_card.add(box)
            x0, y0, x1, y1 = box
            self.note.setText(f"A box of {x1 - x0} × {y1 - y0} pixels, filled black on every frame.")

    # -- finding the object ------------------------------------------------------------------
    def find_object(self):
        """Track -> Find the object: what moves against the background, to say yes or no to (find_qt)."""
        from . import find_qt
        if self.find_panel is None:
            self.find_panel = find_qt.FindPanel(self)
        self.find_panel.refresh()
        self.show_work(self.find_panel)
        if not self.find_panel.running() and not self.find_panel.proposals:
            self.find_panel.start()

    def show_proposal(self, p):
        """Draw a proposal's path and go to where it starts -- or, with None, take the path away."""
        if self._proposal_path is not None:
            self.view.scene().removeItem(self._proposal_path)
            self._proposal_path = None
        if p is None:
            return
        ns = p.frames
        path = QtGui.QPainterPath(QtCore.QPointF(*p.track[ns[0]]))
        for n in ns[1:]:
            path.lineTo(*p.track[n])
        pen = QtGui.QPen(QtGui.QColor(ACCENT), 0, Qt.PenStyle.DashLine)
        self._proposal_path = self.view.scene().addPath(path, pen)
        self._proposal_path.setZValue(3)
        self.goto(ns[0])
        self.note.setText("")          # nothing over the video: the note that said what the line was covered it (Jacob on PR43, 2026-09-27)

    def take_proposal(self, p, how):
        """The person said yes to a proposal: marks of the object along it, as one step to undo,
        each saying that it was proposed; then the link, as after clicks."""
        self.show_proposal(None)
        self.set_class(0)
        self._undo.beginMacro("take a proposal")
        for n, (x, y) in sorted(p.seeds().items()):
            self._undo.push(_Put(self, CLASSES[0], n, (x, y), how=how))
        self._undo.endMacro()
        self.goto(min(p.seeds()))
        self.note.setText(f"{len(p.seeds())} marks were put along its path and saved as proposed. Linking has started from them. "
                          "When it ends, look at the strip, and click the object on any frame where the track is wrong.")
        if not self._link_busy:
            self.do("link")

    def take_as_one(self, items):
        """The person said that several rows of Find's list are one object (Jacob, 2026-11-22: "an option to indicate
        that two different found objects are actually the same one"): marks of the object along each of them, as one
        step to undo, each saying which row was proposed and that a person took it; the record that they were taken as
        one, by whom and when (`MarkSet.joined`), which the report says on its face; then the link, as after "This is
        it" for one row. `items` is [(row number, Proposal, how its marks are recorded)], the likeliest first: where two
        rows have a spot on the same frame at different places, the likelier row's is the mark, and the frame is recorded."""
        from datetime import datetime
        self.show_proposal(None)
        self.set_class(0)
        came, both, placed = {}, [], {}
        self._undo.beginMacro("take several rows as one object")
        for i, p, how in items:
            for n, (x, y) in sorted(p.seeds().items()):
                if n in placed:
                    if placed[n] != (x, y):
                        both.append(n)
                    continue
                placed[n] = (x, y)
                self._undo.push(_Put(self, CLASSES[0], n, (x, y), how=how))
                came.setdefault(i, []).append(n)
        self._undo.push(_Joined(self, dict(what="rows", of=[i for i, _, _ in items], by=several.BY_FIND,
                                           when=datetime.now().astimezone().isoformat(timespec="seconds"),
                                           marks={str(i): v for i, v in came.items()}, both=sorted(set(both)))))
        self._undo.endMacro()
        self.goto(min(placed))
        self.note.setText(f"{len(placed)} marks were put along the {len(items)} rows, as one object, and saved as proposed. "
                          "Linking has started from them. When it ends, look at the strip, and click the object on any frame "
                          "where the track is wrong.")
        if not self._link_busy:
            self.do("link")

    # -- more than one object ---------------------------------------------------------------
    def take_several(self, items, quiet=False):
        """Find's ticked rows -- or the rows the one-press run chose (`quiet`: nothing shown) -- each an object with a
        folder of its own, followed and measured in turn (several_qt)."""
        from . import several_qt
        if self.several_panel is None:
            self.several_panel = several_qt.SeveralPanel(self)
        self.show_proposal(None)
        if not quiet:
            self.show_work(self.several_panel)        # under the video, in either mode: it does not turn Advanced Mode on
        self.several_panel.take(items)
        self.say_steps()

    def several_base(self):
        """The segment's results folder (the video's, before segments had their own), where its objects' folders are -- also
        when the window has gone into one of them."""
        folder = Path(self.out).parent
        return folder.parent if several.NAME.match(folder.name) else folder

    # -- starting over ---------------------------------------------------------------------
    # Jacob, 2026-11-22, after PR169 (one bird, followed as three objects, and measured as three again when he had
    # said 1): "It may be helpful for the user to have a way to "clear" the memory of a specific case, if they want to
    # start over." What the case remembers is in its results folder, and `clear.set_aside` moves it out of the way
    # (`mcdonald clear` is the same function). The question is asked in the one button's card (`auto_qt.AutoCard`).
    def saved_before(self):
        """Is there anything to start over from: marks in the window, or results in the open segment's folder
        (marks, a track, a report, objects' folders: `clear.holds`)?"""
        from . import clear
        return self.clip is not None and (bool(self.ms.count()) or clear.holds(self.several_base(), self.ms.tag))

    def free(self):
        """Is nothing running that writes into the results folder: no step, the sound not being read, no report's
        speed being worked out again?"""
        cards = [self.report_card] + list(self.object_cards.values())
        return (self.clip is not None and not self.auto.running() and not self.auto.busy_elsewhere()
                and self._listener is None and not any(c.working() for c in cards)
                and not (self.redact_card is not None and self.redact_card.running()))

    def can_start_over(self):
        """... and is nothing running that would write there meanwhile?"""
        return self.free() and self.saved_before()

    def start_over(self):
        """File -> Start this segment over…, and the card's quiet button: asked in the card, never in a dialog."""
        if self.clip is None:
            return
        if self.can_start_over():
            self.auto_card.ask_over()
        elif self.saved_before():
            self.note.setText("Something is still running. Let it end, or stop it, and then start over.")
        else:
            self.note.setText("Nothing is saved for this segment yet, so there is nothing to start over from.")

    def begin_again(self):
        """Start over, said yes to: what is saved for the open segment is set aside (`clear.set_aside`: moved into
        `earlier/<date>_<time>/` in its results folder, nothing deleted), and the video is in the window as if just
        opened -- no marks, no track, no list from Find, no objects, no report -- by loading the same frames again
        (`unload`, `load`: whatever the window held for the video goes with them, so nothing is left to forget).
        Marks not saved yet are saved first: they are set aside with the rest, not lost. What the person said on the
        segment step stays said (how many objects, what is known), and a shared file's card stays, made again from
        its file with what was typed in it. Returns what `set_aside` did. Where the results cannot be moved it raises
        the OSError with nothing changed, in the folder or in the window. For a caller that has seen `can_start_over`
        (nothing is running that writes there)."""
        from . import clear
        base, tag = self.several_base(), self.ms.tag
        if not self._undo.isClean():
            self.finish(show_strip=False)
        got = clear.set_aside(base, tag)
        clip, video, fps = self.clip, self.ms.video, self.ms.fps
        said, card = (self.objects_expected, dict(self.known_values)), self.share_card
        self.load(clip, MarkSet(tag, video, fps, f"{base / tag}_marks.json"), str(base / tag))
        self.objects_expected, self.known_values = said
        if card is not None and card.m:               # it came with a shared file: the thread and the answer stay
            from . import share_qt
            again = share_qt.ShareCard(self, card.m, card.folder, card.check)
            for box in ("note", "stretches"):
                getattr(again, box).setPlainText(getattr(card, box).toPlainText())
            again.name.setText(card.name.text())
            self.show_share(again)
        return got

    def refresh_report_cards(self):
        """The report's card for the window's own case, and one for each of the video's objects that has a report
        (a queue of several: the one-press run's, or Find's ticks), in the right column."""
        from . import report_qt
        self.report_card.refresh()
        own = self.report_card.path()
        all_things = several.things(self.several_base()) if self.clip is not None else []
        joinable = [t for t in all_things if several.can_join(all_things, t) is None]     # for "Same object as…" on each card
        free = self.free()
        twice = several.same_things(all_things)           # followed on what another was: its list row says so, and no card
        all_things = [t for t in all_things if t.k not in twice]
        self._refresh_object_tracks(all_things)
        things = [t for t in all_things if t.report is not None and (own is None or t.report.resolve() != own.resolve())]
        keep = {t.k for t in things}
        for k in [k for k in self.object_cards if k not in keep]:
            card = self.object_cards.pop(k)
            self.object_cards_box.removeWidget(card)
            card.setParent(None)
        for t in things:
            card = self.object_cards.get(t.k)
            if card is None:
                card = self.object_cards[t.k] = report_qt.ReportCard(self, thing=t)
                self.object_cards_box.addWidget(card)
            card.thing = t
            card.refresh()
            card.offer_same([(u.k, f"Object {u.k}") for u in joinable if u.k != t.k] if t in joinable else [], free)
        # many objects: their cards a line each, unless the person opened one (FOLD_FROM); the line over them counts them
        shown = [c for c in self.object_cards.values() if not c.isHidden()]
        many = len(shown) >= report_qt.FOLD_FROM
        for c in shown:
            c.set_folded(not self._cards_open.get(str(c.thing.folder), not many))
        self.object_cards_box.setSpacing(6 if many else 10)       # a list of lines, closer together than cards in full
        n, of = len(shown), len(all_things)
        self.cards_count.setText((f"{n} OBJECTS" if n == of else f"{n} OF {of} OBJECTS MEASURED") if n else "")
        self.cards_head.setVisible(n > 1)
        self._say_cards_fold()

    def card_folded(self, card, folded):
        """An object's card folded or opened by the person: kept for its object, over the rule that folds many. One
        opened is brought into view in the right column."""
        self._cards_open[str(card.thing.folder)] = not folded
        self._say_cards_fold()
        if not folded:
            QtCore.QTimer.singleShot(0, lambda: self.side_area.ensureWidgetVisible(card, 0, 10) if card.isVisible() else None)

    def fold_cards(self):
        """The line over the objects' cards: every card folded, or, where any is folded, every one unfolded."""
        shown = [c for c in self.object_cards.values() if not c.isHidden()]
        open_ = any(c.folded for c in shown)
        for c in shown:
            self._cards_open[str(c.thing.folder)] = open_
            c.set_folded(not open_)
        self._say_cards_fold()

    def _say_cards_fold(self):
        shown = [c for c in self.object_cards.values() if not c.isHidden()]
        folded = any(c.folded for c in shown)
        self.cards_fold.setText("Unfold all" if folded else "Fold all")
        self.cards_fold.setToolTip("show every object's report in full" if folded else "fold every object's report to one line")

    def join_objects(self, objects):
        """An object's card said that it and another are the same object ("Same object as…", Join them): `several.join`
        makes their marks one object's, the lower-numbered one's, and sets their folders aside in the results folder's
        `earlier`; then the queue follows and measures it -- as a press does, with its bar, jewels and oval, in Auto
        Mode (`AutoRun.rest`), or on step 3's card in Advanced Mode -- and the cards and the list follow. The line
        under the button says once which objects are now which and where the old folders went. Refused while
        anything runs. Returns what `join` did, or None."""
        if not self.free():
            self.note.setText("Something is still running. Let it end, or stop it, and then join them.")
            return None
        base = self.several_base()
        inside = several.NAME.match(Path(self.out).parent.name)
        try:
            got = several.join(self.clip, base, objects, by=several.BY_WINDOW)
        except (ValueError, OSError) as ex:
            if self.advanced:                         # the one button's card is not in sight: over the video
                self.note.setText(f"The objects could not be made one: {ex}")
            else:
                self.auto.why = f"The objects could not be made one: {ex}"
            self.say_steps()
            return None
        said = several.joined_said(got, base)
        if inside and int(inside.group(1)) in got["of"]:      # the window had gone into one of them: that folder is set aside
            clip, tag, video, fps = self.clip, self.ms.tag, self.ms.video, self.ms.fps
            keep = self.objects_expected, dict(self.known_values), self.advanced
            self.load(clip, MarkSet(tag, video, fps, f"{base / tag}_marks.json"), str(base / tag))
            self.objects_expected, self.known_values = keep[:2]
        for k in [k for k in self.object_tracks if k in got["of"]]:       # their tracks go from the video until it is followed again
            self.object_tracks.pop(k, None)
            self._object_seen.pop(k, None)
        self._draw_object_paths()
        if self.advanced:
            from . import several_qt
            if self.several_panel is None:
                self.several_panel = several_qt.SeveralPanel(self)
            self.several_panel.refresh()
            self.several_panel.start()
            self.note.setText(said)
        else:
            self.auto.rest(said)
        self.say_steps()
        return got

    def _refresh_object_tracks(self, things):
        """Each object's automatic track (`object-N/<tag>_autotrack.csv`, written when its link ends), read when the
        file is new or changed, and drawn: a dotted line in the object's colour, and on each of its frames a box
        with its number (Jacob, 2026-10-08: "neither of the tracks shows up on the video")."""
        changed = False
        seen = {}
        for t in things:
            csv = Path(f"{t.prefix}_autotrack.csv")
            if not csv.exists():
                continue
            key = csv.stat().st_mtime_ns
            seen[t.k] = key
            if self._object_seen.get(t.k) != key:
                try:
                    self.object_tracks[t.k] = vf.read_track(csv)
                except (OSError, ValueError):
                    continue
                self._object_seen[t.k] = key
                changed = True
        for k in [k for k in self.object_tracks if k not in seen]:
            del self.object_tracks[k]
            self._object_seen.pop(k, None)
            changed = True
        if changed:
            self._draw_object_paths()
            self.draw()

    def _draw_object_paths(self):
        sc = self.view.scene()
        for item in self._object_paths.values():
            sc.removeItem(item)
        self._object_paths = {}
        for k, track in self.object_tracks.items():
            ns = sorted(track)
            if len(ns) < 2:
                continue
            path = QtGui.QPainterPath(QtCore.QPointF(*track[ns[0]]))
            for a, b in zip(ns, ns[1:]):             # a gap in the track is a gap in the line
                (path.lineTo if b == a + 1 else path.moveTo)(*track[b])
            item = sc.addPath(path, QtGui.QPen(QtGui.QColor(OBJECTS[(k - 1) % len(OBJECTS)]), 0, Qt.PenStyle.DotLine))
            item.setZValue(3)
            self._object_paths[k] = item

    def show_several(self):
        """Measure -> The objects of this video: the list of them, with how each stands."""
        from . import several_qt
        if self.several_panel is None:
            self.several_panel = several_qt.SeveralPanel(self)
        if not self.several_panel.rows:
            self.note.setText("This video has no list of objects yet. If it has more than one object, press Find the object, "
                              "tick each of them on the list, and press the button under the list.")
            return
        self.show_work(self.several_panel)

    def open_object(self, thing):
        """One of several objects, brought into the window: its marks, its folder as the folder to save to, and
        following started from the marks -- the track to watch and to check, and to put right by hand."""
        if not self.settle_unsaved():
            return
        try:
            other = MarkSet(self.ms.tag, self.ms.video, self.ms.fps).load(str(thing.marks))
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as ex:
            complain(self, f"{Path(thing.marks).name} could not be opened: {ex}")
            return
        self.ms.marks, self.ms.how = other.marks, other.how
        self.ms.joined = other.joined                 # ... and that they are several found objects' made one, where its file says so
        self._undo.clear()
        self._undo.setClean()                         # they are what that folder holds
        self.out = str(thing.prefix)
        self._say_case()
        self.set_advanced(True)                       # brought in for the work only a hand can do
        self.set_class(0)
        self.marks_changed()
        frames = sorted(self.ms.marks.get(CLASSES[0], {}))
        if frames:
            self.goto(frames[0])
        self.note.setText(f"Object {thing.k} is open here: its marks, and its folder to save to. Following has started from "
                          "the marks. When it ends, look at the track, and click the object on any frame where it is wrong.")
        if frames and not self._link_busy:
            self.do("link")
        self.say_steps()

    # -- the measurements ------------------------------------------------------------------
    def measure(self):
        """Measure -> Measure this clip: the panel that makes a case of it (measure_qt)."""
        from . import measure_qt
        if self.measure_panel is None:
            self.measure_panel = measure_qt.MeasurePanel(self)
        self.measure_panel.refresh()
        self.show_work(self.measure_panel)

    def measure_step(self):
        """Step 3's button: Measure, and while it measures, Stop -- as Follow's is Stop following."""
        mp = self.measure_panel
        if mp is not None and mp.running():
            mp.stop()
            self.say_steps()
        else:
            self.measure()

    def show_report(self):
        from . import measure_qt
        path = Path(f"{self.out}_case.md")
        if not path.exists():
            self.note.setText(f"There is no report for this video yet. Measure → Measure this video makes one ({path.name}).")
            return None
        self.report_page = measure_qt.show_report(self, str(path))
        return self.report_page

    def show_sound(self):
        """Measure -> The sound of this video: read in a thread, then a page over the video (`sound_qt`)."""
        from . import sound_qt
        return sound_qt.listen(self)

    def open_folder(self):
        folder = Path(self.out).parent
        folder.mkdir(parents=True, exist_ok=True)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(folder.resolve())))

    def show_first_run(self):
        """Help -> Getting started: the job in the order it is done, its keys taken from the table."""
        if getattr(self, "first_run_page", None) is not None:
            self.first_run_page.close()
        d = self.first_run_page = Page(self, "Getting started", back=self.back_text())
        d.closed.connect(lambda: setattr(self, "first_run_page", None))
        page = ReadingView()
        bold = lambda text: escape(text).replace("\x02", "<b>").replace("\x03", "</b>")     # escape first: a key may be '<'
        page.setHtml("".join(f"<h3>{i}. {escape(head)}</h3><p>{bold(text)}</p>" for i, (head, text) in
                             enumerate(actions.first_run(lambda k: f"\x02{native_keys(k)}\x03"), 1))
                     + "<p>Every key is in the menus, and under Help → Keys and mouse.</p>")
        d.body.addLayout(page.column(), 1)
        d.page = page
        self.show_page(d)

    def show_about(self):
        """Help -> About: what this is, which version, from when, where to donate, and under what license."""
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle("About mcDonald")
        box.setIconPixmap(icon().pixmap(64, 64))
        box.setTextFormat(Qt.TextFormat.RichText)
        said, who = actions.QUOTE
        give, where, url = actions.DONATE
        give = (escape(give).replace(where, f"<a style='color: {ACCENT};' href='{url}'>{where}</a>")
                .replace(")(", ")\u2060("))            # a word joiner: Qt breaks 501(c)(3) between its brackets
        lic = escape(actions.COPYRIGHT).replace("BSD 3-Clause License",
                                                 f"<a style='color: {ACCENT};' href='{actions.HOME}/blob/main/LICENSE'>BSD 3-Clause License</a>")
        box.setText(f"<h3>mcDonald UAP Toolkit</h3>"
                    f"<p>Version {escape(__version__)}, released {escape(__released__)}</p>"
                    f"<p>{escape(actions.ABOUT)}</p>"
                    f"<p><i>“{escape(said)}”</i><br>— {escape(who)}</p>"
                    f"<p>{give}</p>"
                    f"<p style='color: {MUTED};'>{lic}</p>")
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        box.exec()

    def check_for_updates(self):
        """Help -> Check for updates (Jacob, 2026-10-22: "could we add 'check for updates' to the GUI under the 'help'
        menu?"): asked now (`update.now`), whatever was asked today and whatever "Don't ask again" said, on a thread,
        so that the window does not wait on the network; the row says "Checking for updates…" meanwhile. A newer
        version is offered as at a start, and a yes closes the window for the helper to update it and open it again;
        anything else is said in a box, as About is."""
        from . import update
        if getattr(self, "_update_asked", None) is not None and self._update_asked.is_alive():
            return
        act = self.acts["check_update"]
        act.setEnabled(False)
        act.setText("Checking for updates…")
        self._update_answer = {}
        self._update_asked = threading.Thread(target=lambda got=self._update_answer: got.update(r=update.now()),
                                              daemon=True, name="mcdonald-update-check")
        self._update_asked.start()
        self._update_wait = QtCore.QTimer(self)
        self._update_wait.setInterval(200)
        self._update_wait.timeout.connect(self._update_answered)
        self._update_wait.start()

    def _update_answered(self):
        from . import update
        if self._update_asked.is_alive():
            return
        self._update_wait.stop()
        act = self.acts["check_update"]
        act.setEnabled(True)
        act.setText("Check for updates")
        what, v = self._update_answer.get("r", ("unreachable", None))
        if what == "newer":
            if offer_update(v, asked=True):
                self._closing = True
                self.close()
            return
        by_hand = f"To update it by hand, in a terminal:\n    {update.said(update.command())}"
        inform(self, {"newest": f"You have the newest mcDonald: version {__version__}.",
                      "by hand": f"This mcDonald (version {__version__}) was not installed by pip from PyPI or GitHub, so it "
                                 f"does not update itself. The newest on PyPI is version {v}. Update it where it came from.",
                      }.get(what, "mcDonald could not ask which version is the newest. Is this computer on the internet?\n\n"
                                  + by_hand))

    def show_keys(self):
        """Help -> Keys: the table, with the mouse, for someone who has only this window."""
        if getattr(self, "keys_page", None) is not None:
            self.keys_page.close()
        d = self.keys_page = Page(self, "Keys and mouse", back=self.back_text())
        d.closed.connect(lambda: setattr(self, "keys_page", None))
        rows = "".join(f"<tr><td style='padding: 3px 18px 3px 0; white-space: pre;'><b>{escape(native_keys(k))}</b></td>"
                       f"<td style='padding: 3px 0;'>{escape(text)}</td></tr>" for k, text, _ in actions.listing("qt"))
        page = ReadingView()
        page.setHtml(f"<p>Everything here is also in the menus, which show the same keys.</p><table>{rows}</table>")
        d.body.addLayout(page.column(), 1)
        d.page = page
        self.show_page(d)

    def show_preferences(self):
        """Edit -> Preferences (on a Mac, mcDonald -> Settings, where Qt moves it), a page over the video (nothing pops
        up), a section for each setting (Jacob, 2026-10-15: "Other preference settings will be added in time"):
        - where data is saved: the storage folder, as the first screen's Change… changes it (`choose_storage`);
        - CPU cores: the most the measuring may use. Remembered (`use_remembered_cpus`), and used from the next step
          that starts: one under way keeps what it has. MCDONALD_CPUS set before the window started wins;
        - sound: where a video's sound plays (Jacob, 2026-10-19: "in case they want to adjust to something other than
          the system default"), the outputs as ffplay's SDL names them (`speaker.outputs`), and a test tone;
        - the graphics card (GPU) (the same day: "greyed out if no GPU is available; we will add actual GPU features
          later", and "only show devices with real GPU features"): the cards found that mcdonald can compute on
          (`gpu.found`, `gpu.usable`), remembered (`use_remembered_gpu`) and, since 2026-11-12, used: the steps with a
          card version of their arithmetic run on it (`gpu.card`) from the next one that starts. Where a card waits
          for CuPy, the row has a button that installs it (2026-11-13: `install_addon`, `AddOn`). Under it, where Find
          searches (decision 12, 2026-11-19: `_say_find_card`): on the card where it was measured faster, always on
          the card, or always on the CPU, remembered (`use_remembered_gpu`).
        The outputs and the cards are looked for in a thread each time the page opens, and filled in when found."""
        if getattr(self, "prefs_page", None) is not None:
            self.prefs_page.close()
        d = self.prefs_page = Page(self, "Preferences", back=self.back_text())
        d.closed.connect(lambda: setattr(self, "prefs_page", None))

        d.body.addWidget(heading("Where data is saved", 1.1))
        row = QtWidgets.QHBoxLayout()
        d.storage = QtWidgets.QLabel(storage_line())    # no closure on the page that refers back to it: see Collector
        d.storage.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(d.storage)
        d.change = QtWidgets.QPushButton("Change…")
        d.change.setAutoDefault(False)
        d.change.setToolTip("choose another folder to save data in")
        d.change.clicked.connect(lambda _=False: self.change_storage())
        row.addWidget(d.change)
        row.addStretch(1)
        d.body.addLayout(row)
        said = muted("Videos downloaded from the catalog, each video's frames saved as pictures, and each video's results. "
                     "This can take several GB. Nothing already saved is moved: after a change, a video opened again saves "
                     "its frames again in the new folder, and one from the catalog is downloaded again. A video open now "
                     "keeps its results where they are.")
        said.setMaximumWidth(760)                     # lines a person reads, not the window's whole width
        d.body.addWidget(said)
        d.body.addSpacing(12)

        d.body.addWidget(heading("CPU cores", 1.1))
        have = progress.cpus(allowed=False)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("How many the measuring may use:"))
        box = d.cores = QtWidgets.QSpinBox()
        box.setRange(0, have)
        box.setSpecialValueText(cores_by_default(have))
        box.setSuffix(f" of {have}")
        box.setKeyboardTracking(False)
        box.setToolTip("fewer leaves more of the computer for other work, and the measuring takes longer")
        chosen = int(os.environ.get(progress.CPUS_VAR, "0") or 0)
        box.setValue(0 if chosen >= have else chosen)
        fixed = bool(os.environ.get(CPUS_FROM_OUTSIDE, ""))
        box.setEnabled(not fixed)
        box.valueChanged.connect(choose_cpus)
        row.addWidget(box)
        row.addStretch(1)
        d.body.addLayout(row)
        d.body.addWidget(muted(
            f"This was set to {chosen} before the window opened ({progress.CPUS_VAR}), and cannot be changed here."
            if fixed else "Remembered for next time. A step already under way keeps what it has; the next one uses this. "
                          "The answers are the same with any number."         # said in the box's tooltip until 2026-11-22
                          + (f" More than {progress.MOST_WORKERS} measure no sooner, because each one takes time to start."
                             if have > progress.MOST_WORKERS else "")))
        d.body.addSpacing(12)

        d.body.addWidget(heading("Sound", 1.1))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Play the sound on:"))
        box = d.sound_device = QtWidgets.QComboBox()
        box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        box.setMinimumContentsLength(34)              # a device's name can be long; the list shows the whole of it
        box.setToolTip("choose where a video's sound plays, such as headphones or speakers")
        box.activated.connect(self.choose_sound)
        row.addWidget(box)
        d.sound_test = QtWidgets.QPushButton("Play a test sound")
        d.sound_test.setAutoDefault(False)
        d.sound_test.setToolTip("a short tone where the sound plays, to hear that it is the right place")
        d.sound_test.clicked.connect(lambda _=False: self.test_sound())
        row.addWidget(d.sound_test)
        row.addStretch(1)
        d.body.addLayout(row)
        d.sound_said = muted()
        d.sound_said.setMaximumWidth(760)
        d.body.addWidget(d.sound_said)
        d.body.addSpacing(12)

        d.body.addWidget(heading("Graphics card (GPU)", 1.1))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Which one to use:"))
        box = d.gpu = QtWidgets.QComboBox()
        box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        box.setMinimumContentsLength(34)
        box.setToolTip("the graphics card the slow steps run on")
        box.activated.connect(self.choose_gpu)
        row.addWidget(box)
        d.gpu_install = QtWidgets.QPushButton("Install the add-on")      # there only where a card waits for it (`_say_gpu`)
        d.gpu_install.setAutoDefault(False)
        d.gpu_install.setStyleSheet(SECONDARY)        # a job still to do, beside the main one: teal, quietly
        d.gpu_install.setToolTip("download the add-on for this graphics card and put it in place")
        d.gpu_install.clicked.connect(lambda _=False: self.install_addon())
        d.gpu_install.hide()
        row.addWidget(d.gpu_install)
        row.addStretch(1)
        d.body.addLayout(row)
        d.gpu_said = muted()
        d.gpu_said.setMaximumWidth(760)
        d.gpu_said.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)     # a command in it can be copied
        d.body.addWidget(d.gpu_said)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Find searches the frames:"))
        box = d.find_card = QtWidgets.QComboBox()
        for words, value in FIND_CARD_CHOICES:
            box.addItem(words, value)
        box.setToolTip("the list Find gives is the same on the card and on the CPU")     # one short sentence (the rule of TU7)
        box.activated.connect(self.choose_find_card)
        row.addWidget(box)
        row.addStretch(1)
        d.body.addLayout(row)
        d.find_card_said = muted()
        d.find_card_said.setMaximumWidth(760)
        d.body.addWidget(d.find_card_said)
        d.body.addStretch(1)
        self._say_sound(d)
        self._say_gpu(d)
        self.show_page(d)
        self._look_for_devices()

    def _look_for_devices(self):
        """The sound outputs and the graphics cards, looked for in a thread (system_profiler, PowerShell and SDL's own
        list take a moment): each time Preferences opens, so that headphones plugged in since are in the list."""
        def job(say=self.devices_found):
            from . import addon, gpu, speaker
            outputs, cards = speaker.outputs(), gpu.found()
            try:
                offer = addon.offer(cards)            # asks the card's driver which add-on it takes, where one is missing
            except Exception:                         # a driver that answers in a way not foreseen: nothing is offered
                offer = None
            try:
                say.emit(outputs, cards, offer)
            except RuntimeError:                       # the window went meanwhile
                pass
        threading.Thread(target=job, daemon=True, name="mcdonald-devices").start()

    @QtCore.Slot(object, object, object)
    def _devices_found(self, outputs, cards, offer):
        from . import speaker
        self._outputs, self._cards = list(outputs), list(cards)
        self._offer = None if self._addon_here else offer
        if sound_device() in self._outputs:
            speaker.refused.discard(sound_device())   # there again: played to again
        d = getattr(self, "prefs_page", None)
        if d is not None:
            self._say_sound(d)
            self._say_gpu(d)

    def _say_sound(self, d, said=None):
        """Preferences' sound row, from the outputs found so far (`_outputs`, None while they are looked for): System
        default first (Jacob's words), then each output, and one chosen before that is not here now, said so."""
        from . import speaker
        box, chosen, have = d.sound_device, sound_device(), self._outputs
        box.blockSignals(True)
        box.clear()
        box.addItem("System default", "")
        for name in have or ():
            box.addItem(name, name)
        if chosen and box.findData(chosen) < 0:
            box.addItem(chosen if have is None else f"{chosen} (not connected now)", chosen)
        box.setCurrentIndex(max(0, box.findData(chosen or "")))
        for i in range(box.count()):
            box.setItemData(i, box.itemText(i), Qt.ItemDataRole.ToolTipRole)
        box.blockSignals(False)
        can = speaker.available() is not None
        box.setEnabled(can)
        d.sound_test.setEnabled(can and not self._trying)
        d.sound_said.setText(said or (
            "The sound is played by ffplay, which was not found. It comes with ffmpeg: install ffmpeg as the install "
            "notes say, then open mcDonald again." if not can else
            "Looking for the sound devices…" if have is None else
            f"{chosen} is not connected now: the sound plays on the system default until it is." if chosen and chosen not in have else
            "Remembered for next time. System default is the computer's own choice." + ("" if have else " No other sound devices were found.")))

    def choose_sound(self, i):
        """Preferences' choice of where the sound plays: remembered, and the sound playing now moves there."""
        d = getattr(self, "prefs_page", None)
        if d is None:
            return
        choose_sound_device(d.sound_device.itemData(i) or None)
        self._say_sound(d)
        if self.sound is not None and self.sound.playing():
            self._sound_play()

    def test_sound(self):
        """Preferences' Play a test sound: a short tone where the sound plays, in a thread; the page says how it went."""
        from . import speaker
        d, device = getattr(self, "prefs_page", None), sound_device()
        if d is None or self._trying:
            return
        self._trying = True
        self._say_sound(d, f"Playing a short tone on {device or 'the system default'}…")

        def job(say=self.sound_tried):
            ok = speaker.try_output(device)
            try:
                say.emit(device or "", ok)
            except RuntimeError:
                pass
        threading.Thread(target=job, daemon=True, name="mcdonald-sound-test").start()

    @QtCore.Slot(str, object)
    def _sound_tried(self, device, ok):
        self._trying = False
        d = getattr(self, "prefs_page", None)
        if d is not None:
            where = device or "the system default"
            self._say_sound(d, f"The tone played on {where}. If you heard nothing, choose another and try again." if ok else
                            f"{where} could not be used: the sound plays on the system default instead." if device else
                            "The tone could not be played.")

    def _say_gpu(self, d):
        """Preferences' graphics card row, from the cards found so far (`_cards`, None while they are looked for): only
        those mcdonald can compute on are offered (Jacob, 2026-10-19: "only show devices with real GPU features",
        `gpu.usable`: since 2026-11-12 an NVIDIA card with CUDA), and the row is greyed out when there is none, naming
        the cards that are not it and saying why. It is greyed out too where the card is there and CuPy is not
        (`gpu.installed`), and where MCDONALD_GPU was set before the window opened. Before anything is chosen, the
        first card is the choice.

        Where the card is there and CuPy is not, the row has a button, Install the add-on (`install_addon`, IDEAS.md
        G5: a person at the window has no terminal to type pip's command in), and the line says what it downloads; or
        why it cannot be installed from here (`addon.offer`'s "cannot"). While it installs, the line points at the
        wait's card; after a try that did not end with the card in use, it says how the try ended (`_addon_said`)."""
        from . import gpu
        box, cards, chosen = d.gpu, self._cards, gpu_setting()
        offered = gpu.usable(cards or [])
        others = [c["name"] for c in cards or () if not c.get("cuda")]
        computing = any(c.get("compute") for c in cards or () if not c.get("cuda"))   # a card, but not one for mcdonald
        ready, fixed = gpu.installed(), os.environ.get(GPU_FROM_OUTSIDE, "")
        box.blockSignals(True)
        box.clear()
        if not offered:
            box.addItem("Looking…" if cards is None else "None found", "")
        else:
            for c in offered:
                box.addItem(c["name"], c["name"])
            if chosen not in ("", GPU_NONE) and box.findData(chosen) < 0:
                box.addItem(f"{chosen} (not found now)", chosen)
            box.addItem("None: the CPU only", GPU_NONE)
            box.setCurrentIndex(max(0, box.findData(chosen)) if chosen else 0)
        box.blockSignals(False)
        box.setEnabled(bool(offered) and ready and not fixed)
        o, busy, last = self._offer, self._addon is not None, self._addon_said
        can = bool(offered) and not ready and not fixed and o is not None and not o["cannot"]
        d.gpu_install.setVisible(can or busy)
        d.gpu_install.setEnabled(can and not busy)
        why = ("is not one mcDonald can compute on yet (it uses NVIDIA cards)" if computing else "cannot be used for computing",
               "are not ones mcDonald can compute on yet (it uses NVIDIA cards)" if computing else "cannot be used for computing")
        d.gpu_said.setText(
            "Looking for graphics cards…" if cards is None else
            f"This was set to {fixed} before the window opened ({gpu.GPU_VAR}), and cannot be changed here." if offered and fixed else
            GPU_INSTALLING.format(card=offered[0]["name"]) if offered and busy else
            last if offered and last else
            GPU_USED if offered and ready else
            GPU_CANNOT.format(card=offered[0]["name"], why=o["cannot"]) if offered and o is not None and o["cannot"] else
            GPU_INSTALL.format(card=offered[0]["name"], gb=o["download_mb"] / 1000, disk=o["disk_mb"] / 1000) if can else
            GPU_BY_HAND.format(card=offered[0]["name"]) if offered else
            f"The graphics card here, {others[0]}, {why[0]}, so there is none to choose." if len(others) == 1 else
            f"The graphics cards here ({', '.join(others)}) {why[1]}, so there is none to choose." if others else
            "No graphics card (GPU) was found on this computer.")
        self._say_find_card(d, bool(offered) and ready)

    def _say_find_card(self, d, usable):
        """Preferences' row for where Find searches (`propose.search_on`; the maintainer's decision 12, 2026-11-19): on the
        card where it was measured to be faster (the default), always on the card, or always on the CPU. Its list is the
        same either way, so the line says that only the time differs, and what the default means on this computer: the
        frame size from which the card is used, with the CPU cores the measuring may use here. Greyed out with no card
        to use, with None chosen above, and where MCDONALD_FIND_CARD was set before the window opened."""
        from . import propose
        box, chosen = d.find_card, find_card_setting()
        fixed, none = os.environ.get(FIND_CARD_FROM_OUTSIDE, ""), gpu_setting() == GPU_NONE
        box.blockSignals(True)
        box.setCurrentIndex(max(0, box.findData(propose.find_card_asked() if fixed else chosen)))
        box.blockSignals(False)
        box.setEnabled(usable and not none and not fixed)
        cores = progress.default_workers()
        d.find_card_said.setText(
            "" if self._cards is None else
            f"This was set to {fixed} before the window opened ({propose.FIND_CARD_VAR}), and cannot be changed here."
            if fixed and usable else
            FIND_CARD_NONE if usable and none else
            FIND_CARD_NO_CARD if not usable else
            FIND_CARD_SAID[chosen].format(cores=cores, frames=find_card_frames(cores)))

    def choose_find_card(self, i):
        d = getattr(self, "prefs_page", None)
        if d is not None:
            choose_find_card(d.find_card.itemData(i) or "auto")
            self._say_find_card(d, d.find_card.isEnabled())

    def choose_gpu(self, i):
        d = getattr(self, "prefs_page", None)
        if d is not None:
            choose_gpu(d.gpu.itemData(i) or "")
            if self._addon_said:                      # "Choose the card in Preferences to use it": chosen
                self._addon_said = ""
                self._say_gpu(d)
            else:                                     # where Find searches follows: greyed out with None
                from . import gpu
                self._say_find_card(d, bool(gpu.usable(self._cards or [])) and gpu.installed())

    def install_addon(self):
        """Preferences' Install the add-on: pip in a thread, behind a wait's card at the top of the right column
        (`AddOn`). The window stays open and usable; the card is used from the next step that starts."""
        o = self._offer
        if self._addon is not None or not o or o["cannot"]:
            return
        self._addon_said = ""
        self._addon = AddOn(self, o)
        self._addon.start()
        d = getattr(self, "prefs_page", None)
        if d is not None:
            self._say_gpu(d)

    def _frame_typed(self, n):
        self.goto(n)
        self.view.setFocus()

    # -- saving ----------------------------------------------------------------------------
    def finish(self, show_strip=True):
        try:
            Path(self.out).parent.mkdir(parents=True, exist_ok=True)
            said = save_all(self.clip, self.ms, self.out)
        except OSError as ex:
            complain(self, f"Nothing was saved: {ex}\n\nUse File → Save to a different folder to choose another place.")
            return
        for ci, link in sorted(self.links.items()):
            if link.track:
                how = {n: self.ms.how_of(CLASSES[ci], n) for n in link.marks}
                auto, strip = autolink.save_track(self.clip, link, self.out, CLASSES[ci], how, video=self.ms.video)
                said.append(f"wrote {auto} and {strip}  -- the automatic track of the {CLASSES[ci]}: {link.say}")
        print("\n".join(said))
        self._undo.setClean()
        self.note.setText(said[0])
        strip = f"{self.out}_marks.png"
        if show_strip and os.path.exists(strip) and self.ms.count():
            self._show_strip(strip)

    def _show_strip(self, path):
        """The contact strip, put in front of the person who placed the marks. It is
        the check that a coordinate is where they meant it, so it is not left on disk."""
        if self.saved_strip is not None:
            self.saved_strip.close()
        d = self.saved_strip = Page(self, "Saved — now look at it")
        d.closed.connect(lambda: setattr(self, "saved_strip", None))
        pic = QtWidgets.QLabel()
        pic.setPixmap(QtGui.QPixmap(path))
        area = QtWidgets.QScrollArea()
        area.setWidget(pic)
        d.body.addWidget(area, 1)
        d.body.addWidget(QtWidgets.QLabel("Until you have seen a mark drawn on the picture, you are trusting a number. "
                                          "You have not checked it.\n" + path))
        self.show_page(d)

    def unsaved_answer(self):
        """Ask what to do with unsaved marks: 'save', 'discard' or 'cancel'."""
        B = QtWidgets.QMessageBox.StandardButton
        b = QtWidgets.QMessageBox.question(self, "Unsaved marks", "Save the marks before closing?",
                                           B.Save | B.Discard | B.Cancel, B.Save)
        return {B.Save: "save", B.Discard: "discard"}.get(b, "cancel")

    def settle_unsaved(self):
        """Before the marks go, by closing or by opening something else: False if the
        person would rather stay."""
        if self._undo.isClean():
            return True
        answer = self.unsaved_answer()
        if answer == "save":
            self.finish(show_strip=False)
        return answer != "cancel"

    def closeEvent(self, e):
        if not (self._closing or self.settle_unsaved()):
            e.ignore()
            return
        # A video still on its way in goes with the window, as it does when another is opened (`stop_opening`). Its
        # segment chooser waits in a loop of its own until it is answered, and a page is not closed with its window:
        # a long video opened from the file manager, its window then closed while it asked which part, left the
        # program running with no window for days (two such, found 2026-11-28).
        if self._opening is not None:
            self._opening.cancel(None)
        elif self.chooser is not None:
            self.chooser.reject()
        if self.clip is not None:
            self._stop_all()
        if getattr(self, "record_page", None) is not None:      # a recording under way: stopped, and its file made
            self.record_page.leave()
        if self._addon is not None:
            self._addon.leave()
        s = settings()                                # where and how large, and the panel: as they are now, next time
        s.setValue("window/geometry", self.saveGeometry())
        s.setValue("window/state", self.saveState())
        e.accept()

    def run(self):
        self.show()
        if self.view is not None:
            self.view.setFocus()
        self.app.exec()


def extract_with_progress(clip, parent=None, watch=None):
    """Extract the clip's frames behind a progress bar with a Cancel on it: a page of `parent`, the
    window, when there is one. True when the frames are there, False if the person thought better of
    it. `watch` is called with the page each time it is updated."""
    app = application()
    if clip.extracted():
        return True
    total = clip.n1 - clip.n0 + 1
    box = BusyCard(parent if isinstance(parent, QtMarker) else None, "Saving the frames as pictures",
                   f"Saving {total} frames from {clip.video.name}", total, fmt="%v of %m frames", command="mark")
    box.label.setToolTip(f"done once for this video, and kept in {clip.dir}")   # one line, nothing else (2026-10-21)
    show_busy(parent, box)
    stop, result = threading.Event(), {}

    def job():
        try:
            result["ok"] = clip.extract(stop=stop.is_set)
        except Exception as ex:
            result["error"] = ex
    worker = threading.Thread(target=job, daemon=True, name="mcdonald-extract")
    worker.start()
    while worker.is_alive():
        box.setValue(min(clip.n_extracted(), total))
        if watch:
            watch(box)
        app.processEvents()
        if box.wasCanceled():
            stop.set()
        QtCore.QThread.msleep(40)
    box.close()
    if "error" in result:
        raise result["error"]
    return bool(result.get("ok"))


def show_busy(parent, box):
    """A BusyCard at the top of the window's right column -- or alone, where there is no window."""
    if isinstance(parent, QtMarker):
        parent.busy_slot.addWidget(box)
        box.show()
        parent.say_column()
        if not box.stays:
            parent.home.busy(True, box.title_)
    else:
        box.show()
    application().processEvents()


# ---- getting in, and being told, with no terminal ----------------------------------------------
_windows = []                                         # a window made for a video has nobody else to hold it


def complain(parent, text):
    """What the command line would have printed before stopping, in front of someone who
    has no command line. It is printed as well: a terminal that is there should not be
    left knowing less than the dialog."""
    print(f"mcdonald: {text}", file=sys.stderr)
    application()
    QtWidgets.QMessageBox.critical(parent, "mcDonald", text)


def inform(parent, text):
    """An answer someone asked for (Help -> Check for updates), in a box as About's is."""
    application()
    box = QtWidgets.QMessageBox(parent)
    box.setWindowTitle("mcDonald")
    box.setIconPixmap(icon().pixmap(64, 64))
    box.setText(text)
    box.exec()


def confirm(parent, text):
    B = QtWidgets.QMessageBox.StandardButton
    return QtWidgets.QMessageBox.question(parent, "mcDonald", text, B.Yes | B.No, B.No) == B.Yes


def offer_update(version, asked=False):
    """A newer mcdonald is out (`version`, from mcdonald.update): ask once a day whether to
    put it in place, and whenever the person `asked` (Help -> Check for updates). True if the
    answer was yes and the helper has it: the caller then closes, for the helper to update and
    open the window again."""
    from . import update
    if not version or (update.recently("asked") and not asked):
        return False
    application()
    box = QtWidgets.QMessageBox()
    box.setWindowTitle("mcDonald")
    box.setIconPixmap(icon().pixmap(64, 64))
    box.setText(f"A newer mcDonald is out: version {version}. This is version {__version__}.")
    box.setInformativeText("Update now? mcDonald will close, update itself, and open again. "
                           "It takes a minute or two, and needs the internet.")
    R = QtWidgets.QMessageBox.ButtonRole
    yes = box.addButton("Update now", R.AcceptRole)
    yes.setStyleSheet(PRIMARY)
    later = box.addButton("Not now", R.RejectRole)
    never = box.addButton("Don't ask again", R.DestructiveRole)
    box.setDefaultButton(yes)
    box.setEscapeButton(later)
    box.exec()
    if box.clickedButton() is never:
        update.remember(never=True)
        return False
    if box.clickedButton() is not yes:
        update.remember(asked=time.time())
        return False
    try:
        update.start()
    except OSError as ex:
        complain(None, f"The update could not start: {ex}\n\nTo update by hand, in a terminal:\n    "
                       + update.said(update.command()))
        return False
    return True


def settings():
    """What is worth remembering between one start from the desktop and the next: which
    catalog, where the last clip was, the folders the file dialogs last chose from
    (`folders/<kind>`), and the storage folder. An environment variable always wins over it."""
    return QtCore.QSettings("mcdonald", "mcdonald")


def cases_folder():
    """Where case directories go when nobody said. From a terminal that is the working
    directory; someone who started from the desktop has none they chose, so it is the
    folder they last saved a video's files in (File -> Save to a different folder), and
    before they have, the storage folder; the window shows where that is."""
    return os.environ.get("MCDONALD_CASES", "").strip() or settings().value("cases") or str(storage.home())


def use_remembered_storage():
    """The storage folder (`mcdonald.storage`) is named by MCDONALD_HOME, which a person at
    a window cannot set: theirs is remembered from the first screen, and put where
    everything this process starts will see it. Before they have chosen one it is
    Documents/mcdonald, with Documents as the desktop names it."""
    if not os.environ.get("MCDONALD_HOME", "").strip():
        docs = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.DocumentsLocation)
        os.environ["MCDONALD_HOME"] = settings().value("storage") or str(Path(docs or Path.home()) / "mcdonald")


CPUS_FROM_OUTSIDE = "_MCDONALD_CPUS_FROM_OUTSIDE"   # said by `use_remembered_cpus`: MCDONALD_CPUS came from outside


def use_remembered_cpus():
    """The most CPU cores the measuring may use (`progress.cpus`) is MCDONALD_CPUS, which a person at a window
    cannot set: theirs is remembered from Preferences, and put where every pool this process starts will see
    it. One set before the window started wins, and Preferences says so."""
    if os.environ.get(progress.CPUS_VAR, "").strip():
        os.environ[CPUS_FROM_OUTSIDE] = "1"
        return
    try:
        progress.limit_cpus(int(settings().value("cpus") or 0))
    except (TypeError, ValueError):                   # a value from some other version: all of them
        progress.limit_cpus(None)


def cores_by_default(have):
    """Preferences' words for its default, 0: every CPU core, or on a computer with more than
    `progress.MOST_WORKERS` that many (more measure no sooner)."""
    usual = min(have, progress.MOST_WORKERS)
    return f"all {have}" if usual >= have else f"{usual} of {have}, the default"


def choose_cpus(n):
    """Preferences' choice: at most `n` CPU cores from the next step on, remembered; 0 is the default (all of them,
    or `progress.MOST_WORKERS` on a computer with more). A number above the default is the person's, and used."""
    n = int(n or 0)
    progress.limit_cpus(n if 0 < n != progress.default_workers(allowed=False) else None)
    settings().setValue("cpus", n)


def sound_device():
    """Where a video's sound plays (Preferences): an output's name as ffplay's SDL knows it, or None for the system
    default."""
    return str(settings().value("sound/device", "") or "") or None


def choose_sound_device(name):
    """Preferences' choice: the sound plays on `name` (None: the system default) from the next sound on, remembered.
    One the player refused before is tried again: chosen, it may well be plugged in now."""
    from . import speaker
    settings().setValue("sound/device", name or "")
    speaker.refused.discard(name)


GPU_NONE = "none"           # the graphics card setting that says none: the CPU only
GPU_FROM_OUTSIDE = "_MCDONALD_GPU_FROM_OUTSIDE"     # said by `use_remembered_gpu`: MCDONALD_GPU came from outside, and what it was
# Preferences' line under the graphics card's choice: where one is used, and where one could be once CuPy is installed
GPU_USED = ("The steps that compare one frame with another run on this card, and finish many times sooner. "
            "They give the same measurement as on the CPU. A step already under way keeps what it has; the next one uses this.")
GPU_INSTALL = ("{card} can do the slow steps many times sooner, once the add-on for graphics cards is installed. "
               "Press Install the add-on to download it: about {gb:.1f} GB, and {disk:.1f} GB once it is in place. "
               "That takes a few minutes, or longer on a slow connection. "
               "mcDonald stays open meanwhile, and uses the card from the next step on. "
               "Until then every step runs on the CPU, with the same measurement.")
GPU_INSTALLING = ("The add-on for {card} is being installed. The bar on the right says how far it has got. "
                  "mcDonald can be used meanwhile.")
GPU_CANNOT = ("{card} can do the slow steps many times sooner with the add-on for graphics cards, but mcDonald cannot "
              "install it here. {why} Until then every step runs on the CPU, with the same measurement.")
# ... and where there is a card, no add-on, and nothing known of what to install (the card's driver was not asked)
GPU_BY_HAND = ("{card} can do the slow steps many times sooner, once the add-on for graphics cards is installed. "
               "In a terminal, type: mcdonald setup --install-gpu and open mcDonald again. "
               "Until then every step runs on the CPU, with the same measurement.")
ADDON_TITLE = "Installing the add-on for graphics cards"
ADDON_WORDS = {"looking": "Downloading the add-on for {card}: about {gb:.1f} GB, once. mcDonald can be used meanwhile.",
               "downloading": "Downloading the add-on for {card}: about {gb:.1f} GB, once. mcDonald can be used meanwhile.",
               "installing": "The download is done. Putting the add-on in place takes a minute or two more.",
               "trying": "The add-on is in place. Starting {card} for the first time takes some seconds."}
ADDON_FAILED = ("The add-on was not installed. {why}\n\nWhat pip, the program that installs it, said:\n{pip}\n\n"
                "To install it by hand, close mcDonald and type in a terminal:\n{command}")


# Preferences' row for where Find searches (`propose.search_on`), its choices and the line under it
FIND_CARD_CHOICES = (("On the card where that is faster", "auto"), ("Always on the card", "yes"), ("Always on the CPU", "no"))
FIND_CARD_FROM_OUTSIDE = "_MCDONALD_FIND_CARD_FROM_OUTSIDE"   # MCDONALD_FIND_CARD came from outside, and what it was
FIND_CARD_SAID = {
    "auto": ("Find makes the same list on the card and on the CPU, to the last digit. So this changes only how long it "
             "takes. In tests the card was faster on large frames, and on small ones when few CPU cores did the work. "
             "With the {cores} CPU cores the measuring uses here, Find uses the card for frames of {frames}. "
             "It uses the CPU for smaller ones."),
    "yes": ("Find searches every video on the card, even where the CPU cores would be faster. "
            "Its list is the same either way, to the last digit."),
    "no": ("Find searches every video on the CPU cores, even where the card would be faster. "
           "Its list is the same either way, to the last digit.")}
FIND_CARD_NONE = "With None chosen above, Find searches on the CPU, as every step does."
FIND_CARD_NO_CARD = "Without a graphics card in use, Find searches on the CPU."
# frame sizes a person knows, smallest first, for the line under the choice
FIND_CARD_SIZES = ((320, 256), (640, 480), (640, 512), (1280, 720), (1920, 1080), (2560, 1440), (3840, 2160))


def find_card_frames(cores):
    """The frames Find searches on the card with `cores` CPU cores, in words: the least size it takes, in pixels, with
    the smallest common frame size at least that large (`propose.card_faster`). With 32: "800,000 pixels or more, such
    as 1280 by 720"."""
    from . import propose
    lo, hi = 0, 10 ** 9                       # the rule only grows with the frame: the least size it takes, by halving
    if not propose.card_faster(hi, cores):
        return "no size"
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if propose.card_faster(mid, cores) else (mid, hi)
    least = hi
    common = next(((w, h) for w, h in FIND_CARD_SIZES if w * h >= least), None)
    return f"{round(least, -3):,} pixels or more" + (f", such as {common[0]} by {common[1]}" if common else "")


def find_card_setting():
    """Preferences' choice of where Find searches: "auto" (the default), "yes" or "no"."""
    v = str(settings().value("gpu/find", "auto") or "auto")
    return v if v in ("auto", "yes", "no") else "auto"


def choose_find_card(value):
    """Preferences' choice of where Find searches, from the next search on, remembered; one set before the window
    opened (MCDONALD_FIND_CARD) wins."""
    from . import propose
    settings().setValue("gpu/find", value or "auto")
    if not os.environ.get(FIND_CARD_FROM_OUTSIDE, ""):
        propose.choose_find_card(value)


def gpu_setting():
    """Preferences' graphics card: its name, GPU_NONE, or "" before one is chosen (and then it is the first found).
    `use_remembered_gpu` puts it where the measuring reads it (`gpu.card`)."""
    return str(settings().value("gpu", "") or "")


def use_remembered_gpu():
    """The graphics card the measuring computes on (`gpu.card`) is MCDONALD_GPU, which a person at a window cannot
    set: theirs is remembered from Preferences, and put where this process and every one it starts will see it. One
    set before the window started wins, and Preferences says so."""
    from . import gpu, propose
    outside = os.environ.get(propose.FIND_CARD_VAR, "").strip()      # where Find searches: the same, apart
    if outside:
        os.environ[FIND_CARD_FROM_OUTSIDE] = outside
    else:
        propose.choose_find_card(find_card_setting())
    outside = os.environ.get(gpu.GPU_VAR, "").strip()
    if outside:
        os.environ[GPU_FROM_OUTSIDE] = outside
        return
    gpu.choose(gpu_setting())


def choose_gpu(name):
    """Preferences' choice: compute on the card `name` (GPU_NONE: the CPU only; "": the first found) from the next step
    on, remembered."""
    from . import gpu
    settings().setValue("gpu", name or "")
    if not os.environ.get(GPU_FROM_OUTSIDE, ""):
        gpu.choose(name)


class AddOn(QtCore.QObject):
    """The add-on for graphics cards being installed (`addon.install`), from Preferences' button to the card's first
    answer (`addon.use_now`): pip in a thread, behind a wait's card at the top of the right column that counts the
    download, with the oval of the command that does the same (`mcdonald setup --install-gpu`). The window stays open
    and usable, because the add-on replaces nothing mcDonald has loaded (`addon`'s rules). Cancel stops the download;
    once pip is putting the add-on in place it is left to finish, since half of it is worse than none. When it is
    over the card says how it went and stays, quiet, until it is closed (`BusyCard.stays`), and Preferences' row says
    the same. Nothing pops up."""
    ended = QtCore.Signal(object, object)             # addon.install's result, and addon.use_now's answer where it installed

    def __init__(self, window, offer):
        super().__init__()
        self.window_, self.offer, self.stop, self.thread = window, offer, threading.Event(), None
        self.shared = {}                              # "state": addon.install's last, written by its thread and read by `_tick`
        self.words = dict(card=offer["card"], gb=offer["download_mb"] / 1000)
        self.card = BusyCard(window, ADDON_TITLE, ADDON_WORDS["looking"].format(**self.words), int(offer["download_mb"]),
                             fmt="%v of %m MB", command="setup", stays=True)
        self.card.command.setToolTip("the command that does this in a terminal is “mcdonald setup --install-gpu”")
        self.card.cancel_button.setToolTip("stop the download, and install nothing")
        self.card.cancel_button.clicked.connect(self.drop)
        self.ended.connect(self._ended)
        self.timer = QtCore.QTimer(self)              # the bar is told ten times a second, however often pip counts
        self.timer.setInterval(100)
        self.timer.timeout.connect(self._tick)

    def start(self):
        show_busy(self.window_, self.card)
        extra, by_hand, stop, ended, shared = self.offer["extra"], self.offer["command"], self.stop, self.ended, self.shared

        def job():
            from . import addon
            try:
                r = addon.install(extra, progress=lambda state: shared.update(state=state), stop=stop)
                now = None
                if r["ok"]:
                    shared.update(state=dict(phase="trying"))
                    now = addon.use_now()
            except BaseException as e:                # whatever it is goes to the window, not to a dead thread
                r, now = dict(ok=False, stopped=False, why="mcDonald could not run pip.", pip=[f"{type(e).__name__}: {e}"],
                              command=by_hand), None
            try:
                ended.emit(r, now)
            except RuntimeError:                       # the window went meanwhile
                pass
        self.thread = threading.Thread(target=job, daemon=True, name="mcdonald-addon")
        self.thread.start()
        self.timer.start()

    def drop(self):
        """Cancel: pip is stopped if it is still downloading, and the card goes when it has ended."""
        self.stop.set()
        self.card.label.setText("Stopping the download…")

    def leave(self):
        """The window is closing: a download is stopped with it; an add-on being put in place is left to finish."""
        self.stop.set()
        if self.thread is not None:
            self.thread.join(2)

    def _tick(self):
        card, state = self.card, self.shared.get("state")
        if state is None or (card.wasCanceled() and state["phase"] != "installing"):
            return
        phase = state["phase"]
        card.label.setText(ADDON_WORDS[phase].format(**self.words))
        if phase in ("installing", "trying"):
            card.bar.setRange(0, 0)                   # no count now: the bar moves to say it is working
            card.cancel_button.setEnabled(False)
            card.cancel_button.setToolTip("the add-on is being put in place, and that is not stopped half-way")
        else:
            card.bar.setRange(0, max(1, round(state["of"])))
            card.bar.setValue(round(state["mb"]))

    @QtCore.Slot(object, object)
    def _ended(self, r, now):
        w, card, name = self.window_, self.card, self.offer["card"]
        self.timer.stop()
        if self.thread is not None:                   # it holds this object's signal: it ends before the window lets go of
            self.thread.join(5)                       # this object, which then goes in the window's thread, not in its
        w._addon = None
        if r["stopped"]:
            card.close()
        elif not r["ok"]:
            from . import update
            w._addon_said = ADDON_FAILED.format(why=r["why"], pip="\n".join(line[:300] for line in r["pip"][-4:]) or "nothing",
                                                command=update.said(r["command"]))
            card.stopped("The add-on was not installed",
                         f"{r['why']} Preferences has what pip said, and the command to type by hand.")
        else:
            from . import gpu
            in_use, why, again = now
            w._addon_here, w._offer = True, None
            rest = ("" if in_use else
                    f"Close mcDonald and open it again to use {name}." if again else
                    f"Choose {name} in Preferences to use it." if gpu.asked() == gpu.NONE else
                    f"{name} is not in use yet: {why}.")
            w._addon_said = f"The add-on is installed. {rest}" if rest else ""
            card.finish("The add-on is installed",
                        rest or f"{name} does the slow steps from the next step on, with the same measurement.")
        self.thread = None
        d = getattr(w, "prefs_page", None)
        if d is not None:
            w._say_gpu(d)


def choose_storage(parent=None):
    """The first screen's Change…: a new storage folder, remembered, and where the next
    video's files are saved as well. False if they thought better of it."""
    folder = choose_folder(parent, "choose a folder to save data", str(storage.home()))
    if not folder:
        return False
    os.environ["MCDONALD_HOME"] = folder
    settings().setValue("storage", folder)
    settings().remove("cases")
    return True


def storage_line():
    """The storage folder and the room there, as Preferences says it."""
    return f"{storage.home()}   ({room(storage.home())})"


def room(path):
    """How much room there is where `path` is, or is going to be, in words."""
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        free = shutil.disk_usage(p).free
        return f"{free / 1e12:.1f} TB free" if free >= 1e12 else f"{free / 1e9:.0f} GB free"
    except OSError:
        return "room unknown"


def download_with_progress(rec, dest, parent=None):
    """resolve()'s fetch, for someone at a window: ask first, saying how large the video is
    and where it will be kept; then a progress bar with a Cancel on it. dest when it is
    there, None if they said no or stopped it."""
    app = application()
    name = rec.get("id") or dest.stem
    size = int(rec.get("bytes") or 0)
    if not confirm(parent, f"{name} is not on this computer yet.\n\nDownload it from DVIDS? "
                           f"It is {size / 1e6:,.0f} MB, and will be saved to\n{dest.parent}\n"
                           f"({room(dest.parent)})."):
        return None
    box = BusyCard(parent if isinstance(parent, QtMarker) else None, f"Downloading {name}",
                   f"Downloading {name} ({size / 1e6:,.0f} MB) from DVIDS. This is done once.\nIt is kept in {dest.parent}", 1000,
                   command="mark")
    show_busy(parent, box)
    stop, result, got = threading.Event(), {}, [0, size]

    def job():
        try:
            result["ok"] = storage.download(rec["url"], dest, size or None, lambda done, total: got.__setitem__(slice(None), [done, total]),
                                            stop.is_set)
        except Exception as ex:
            result["error"] = ex
    worker = threading.Thread(target=job, daemon=True, name="mcdonald-download")
    worker.start()
    while worker.is_alive():
        done, total = got
        if total:
            box.setValue(min(1000, done * 1000 // total))
        app.processEvents()
        if box.wasCanceled():
            stop.set()
        QtCore.QThread.msleep(40)
    if box.window_ is not None and not stop.is_set() and "error" not in result:
        box.finish(f"Downloaded {name}", f"{name} ({size / 1e6:,.0f} MB) is kept in {dest.parent}")     # its frames' card comes under it
    else:
        box.close()
    if stop.is_set():
        return None
    if "error" in result:
        raise result["error"]
    return dest


def dialog_title(title):
    """A dialog's title: what it asks, in sentence case, and the program after it ("Choose a video — mcDonald")."""
    return f"{title[:1].upper()}{title[1:]} — mcDonald"


def remembered_folder(remember, where):
    """Where a file dialog opens: the folder the person last chose a file of this kind from (`remember` names the
    kind: "clips", "shared", "marks"), if it is still there, else `where`, the caller's sensible default. Jacob,
    2026-10-15: "when I open a shared file (or video), can the file chooser remember where I last looked?"."""
    if remember:
        last = settings().value(f"folders/{remember}") if remember != "clips" else settings().value("clips")
        if last and Path(str(last)).is_dir():
            return str(last)
    return where


def remember_folder(remember, folder):
    """The folder a file of this kind was just chosen from, kept for the next dialog of the kind. "clips" keeps its
    old key, so the folder remembered before this was added is not lost."""
    if remember and folder:
        settings().setValue("clips" if remember == "clips" else f"folders/{remember}", str(folder))


def choose_file(parent, title, where, what, remember=None):
    """A file dialog. With `remember`, it opens in the folder a file of that kind was last chosen from, and keeps
    the folder of the one chosen now (see remembered_folder)."""
    path, _ = QtWidgets.QFileDialog.getOpenFileName(parent, dialog_title(title), remembered_folder(remember, where), what)
    if path:
        remember_folder(remember, Path(path).parent)
    return path or None


def choose_folder(parent, title, where, remember=None):
    folder = QtWidgets.QFileDialog.getExistingDirectory(parent, dialog_title(title), remembered_folder(remember, where)) or None
    if folder:
        remember_folder(remember, folder)
    return folder


def choose_video(parent=None):
    """A file dialog, for `mcdonald mark` with no clip named, and for File -> Open; it opens where the last video
    was chosen from."""
    application()
    return choose_file(parent, "choose a video", "", "Video (*.mp4 *.mov *.mkv *.avi *.m4v *.ts *.mpg *.wmv);;All files (*)",
                       remember="clips")


def use_remembered_catalog():
    """MCDONALD_CATALOG is how a catalog is named, and a person at a window cannot set
    it. Theirs is remembered from the time they chose it."""
    if not os.environ.get("MCDONALD_CATALOG", "").strip():
        path = settings().value("catalog")
        if path and Path(path).exists():
            catalog.use(catalog.PursueCatalog(path))


def ask_catalog_id(parent=None):
    """A record id to open, or None. With no catalog, first the chance to choose one."""
    application()
    if isinstance(catalog.active(), catalog.NullCatalog):
        if not confirm(parent, "No catalog has been chosen yet, so a name such as PR144 cannot be looked up.\n\n"
                               "A catalog is a file called records.csv. It lists videos, and says which video file "
                               "each short name stands for. Do you want to choose one now?"):
            return None
        path = choose_file(parent, "choose the catalog file (records.csv)", "", "Catalog (*.csv);;All files (*)")
        if not path:
            return None
        cat = catalog.PursueCatalog(path)
        if not cat.videos():
            complain(parent, f"{Path(path).name} does not list any videos that mcdonald can read. It needs these "
                             "columns: type, title, release, redacted, blurb, out_path.")
            return None
        catalog.use(cat)
        settings().setValue("catalog", path)
    text, ok = QtWidgets.QInputDialog.getText(parent, dialog_title("open by catalog name"),
                                              f"Name of the video in the {catalog.active().label} catalog\n"
                                              "(such as DOW-UAP-PR23, 06:PR144, PR149)")
    return text.strip() or None if ok else None


def clock(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:05.2f}"


class Screen(QtWidgets.QWidget):
    """A frame of the reel, as large as there is room for and never stretched. It can measure a length on
    the picture, as the main window's ruler does (`start_ruler`): the segment step's "Measure on the video"
    for a thing of known size (2026-10-09)."""

    def __init__(self, w, h):
        super().__init__()
        self._pix, self._smooth, self._hint = None, True, QtCore.QSize(w, h)
        self._ruler, self._ruler_scale, self._line, self._drag, self._point = None, 1.0, None, False, False
        self.setMinimumSize(480, max(90, int(480 * h / w)))
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def sizeHint(self):
        return self._hint

    def pixmap(self):
        return self._pix

    def show_frame(self, pix, smooth=True):
        self._pix, self._smooth = pix, smooth
        self.update()

    def drawn(self):
        """Where the frame is drawn in the widget, or None before there is one."""
        if self._pix is None:
            return None
        size = self._pix.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QtCore.QRect(QtCore.QPoint((self.width() - size.width()) // 2, (self.height() - size.height()) // 2), size)

    def paintEvent(self, e):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor("#0c0c0d"))
        if self._pix is not None:
            p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, self._smooth)
            p.drawPixmap(self.drawn(), self._pix)
        if self._line is not None and self._pix is not None:
            a, b = self._on_screen()
            paint_rule(p, a, b, f"{self._length():.1f} pixels")

    # -- a ruler -------------------------------------------------------------------------------
    # The line is kept in the picture's own pixels, from the corner of where it is drawn, so that it stays on the thing
    # measured when the window is resized; it stays after the drag, until the next one, to show what was measured.
    def start_ruler(self, done, scale=1.0):
        """The next drag on the picture measures a length: `done(length)` at its end, in the video's own pixels,
        `scale` of them to one of the picture's (the reel is drawn smaller than the video)."""
        self._ruler, self._ruler_scale, self._line, self._drag = done, scale, None, False
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def stop_ruler(self):
        self._ruler, self._line, self._drag = None, None, False
        self.unsetCursor()
        self.update()

    def start_point(self, done, scale=1.0):
        """The next click on the picture (or a drag: its middle) is a point, `done(x, y)` in the video's own pixels,
        `scale` of them to one of the picture's; nothing is left drawn."""
        def ended(_length):
            a, b = self._line
            self._line = None
            self.update()
            done((a.x() + b.x()) / 2 * scale, (a.y() + b.y()) / 2 * scale)
        self.start_ruler(ended, scale)
        self._point = True

    def _per(self):
        """The picture's pixels to one of the widget's."""
        return self._pix.width() / max(self.drawn().width(), 1)

    def _in_picture(self, pos):
        o, per = self.drawn().topLeft(), self._per()
        return QtCore.QPointF((pos.x() - o.x()) * per, (pos.y() - o.y()) * per)

    def _on_screen(self):
        o, per = QtCore.QPointF(self.drawn().topLeft()), self._per()
        return tuple(o + q / per for q in self._line)

    def _length(self):
        a, b = self._line
        return math.hypot(b.x() - a.x(), b.y() - a.y()) * self._ruler_scale

    def mousePressEvent(self, e):
        if self._ruler is not None and e.button() == Qt.MouseButton.LeftButton and self._pix is not None:
            self._line, self._drag = [self._in_picture(e.position())] * 2, True
            self.update()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag:
            self._line[1] = self._in_picture(e.position())
            self.update()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if not self._drag:
            return super().mouseReleaseEvent(e)
        self._line[1] = self._in_picture(e.position())
        length, done, point = self._length(), self._ruler, self._point
        self._ruler, self._drag, self._point = None, False, False      # the line stays, with its length
        self.unsetCursor()
        self.update()
        if done is not None and (length > 0 or point):  # a point is a click as well as a drag
            done(length)


class RangeChooser(Page):
    """Which part of the clip to open, found by watching it, and what that part will cost: a page of
    the window while it asks (`choose_range`), with its own Open and Cancel.

    --n0 and --n1 were flags only, and without them the whole clip was extracted: PR148 is
    1793 frames and 1.3 GB, into a temporary directory that on Fedora is memory. Someone
    who has not seen the clip cannot name frame numbers, so this is a player: play it
    forward or backward at the clip's true speed or slower, step a frame or ten, drag the
    bar, and say "the part starts here" and "ends here" at the frame on the screen. Nothing
    is extracted to do it: the frames come from an ffmpeg pipe (`reel.Reel`), with the
    package's frame numbers. The keys for moving about are the main window's, from the
    same rows of `actions.ACTIONS`; there is no menu here, so each button's tip names its
    key and a line under them names the main ones.

    The player is the page; what is asked about it -- the segment, how many objects, what else is known,
    what it costs, Open and Cancel -- is `panel`, a card the window puts in its right column (Jacob,
    2026-10-12: "the left pane is the player and other queries and results are on the right"). Alone,
    with no window, the card is beside the player on the page itself."""
    frame_arrived = QtCore.Signal(int)
    finished = QtCore.Signal(int)                     # 1 with `result` the segment, 0 for none
    OWN = {"back": ("Shift+Space",), "start": ("[",), "end": ("]",), "part": ("P",), "stop": ("Shift+Home",)}

    def __init__(self, clip, parent=None, width=960, opened=()):
        super().__init__(parent, clip.video.name, keep=True)
        self._done, self.result = None, None
        self.clip, self.fps = clip, clip.info["fps"]
        self.reel = Reel(clip.video, clip.info, width=width, on_frame=self._tell)
        self.total = total = self.reel.total
        self.n, self.shown = clip.n0, None            # the frame wanted, and the one on the screen
        self._playing, self._speed, self._stop_at, self._sound_due = 0, SPEEDS.index(Fraction(1)), None, False
        self._clock, self._play_from = QtCore.QElapsedTimer(), self.n
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(4)
        self._timer.timeout.connect(self._tick)
        name, fps = clip.video.name, float(self.fps)
        self.setWindowTitle(f"Select a segment of the video ({name})")
        self.back.hide()                              # its own Open and Cancel are the way out (Esc is Cancel)
        self.head.setToolTip(f"{name}, {total} frames, {clock(total / fps)} long, {fps:.4g} frames a second, {clip.W}×{clip.H}")
        # the card of questions: in the window's right column, or beside the player when there is no window
        self.panel = QtWidgets.QFrame()
        self.panel.setObjectName("segment")
        self.panel.setStyleSheet(f"QFrame#segment {{ border: 1px solid {ACCENT}; border-radius: 8px; background: #16262a; }}")
        ask = self.ask_layout = QtWidgets.QVBoxLayout(self.panel)
        ask.setContentsMargins(10, 8, 10, 10)
        ask.setSpacing(8)
        ask.addWidget(heading("Select the video segment", 1.1))
        ask.addWidget(muted("Play the video, then drag the two handles on the bar under it to where the object's "
                            "segment starts and ends. Leave a second or two either side, so the computer can see the background "
                            "without the object."))
        QtGui.QShortcut(QtGui.QKeySequence("Escape"), self.panel, activated=self.reject,
                        context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        lay = QtWidgets.QVBoxLayout()                 # the player
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        row.addLayout(lay, 1)
        self.body.addLayout(row, 1)
        self.preview = Screen(self.reel.w, self.reel.h)
        lay.addWidget(self.preview, 1)
        self.bar = Timeline(1, total, fps)
        self.bar.trim = True
        self.bar.scrubbed.connect(self.goto)
        self.bar.trimmed.connect(self._trim)
        lay.addWidget(self.bar)

        rows, self.buttons_by_id = {a.id: a for a in actions.ACTIONS}, {}
        moves = {"first": lambda: self.goto(1), "back10": lambda: self.step(-10), "prev": lambda: self.step(-1),
                 "play": lambda: self.toggle_play(+1), "next": lambda: self.step(+1), "on10": lambda: self.step(+10),
                 "last": lambda: self.goto(self.reel.last), "slower": lambda: self.change_speed(-1),
                 "faster": lambda: self.change_speed(+1)}
        own = {"back": (lambda: self.toggle_play(-1), "play backward"),
               "start": (lambda: self.first.setValue(self.on_screen()), "the segment starts at the frame on the screen"),
               "end": (lambda: self.last.setValue(self.on_screen()), "the segment ends at the frame on the screen"),
               "part": (self.play_part, "play the segment you chose, from its start to its end"),
               "stop": (self.stop, "stop, and go back to the first frame")}

        def keys_of(act):
            return rows[act].keys if act in moves else self.OWN[act]
        for act in list(moves) + list(own):           # every move has its keys, whether or not it has a button
            for k in keys_of(act):                    # live while this page has the focus; the window's own keys are off then
                QtGui.QShortcut(QtGui.QKeySequence(k), self, activated=moves[act] if act in moves else own[act][0],
                                context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

        def button(text, act, kind=QtWidgets.QToolButton, icon=None):
            """A button for a move, its tip the row's help and its first key."""
            do, tip = (moves[act], actions.tip(rows[act])) if act in moves else own[act]
            b = self.buttons_by_id[act] = kind()
            b.setText(text)
            if icon is not None:
                b.setIcon(media_icon(icon))
                b.setIconSize(QtCore.QSize(18, 18))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            b.setToolTip(f"{tip} ({native_keys(actions.spoken(keys_of(act)[0]))})")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if isinstance(b, QtWidgets.QPushButton):
                b.setAutoDefault(False)
            b.clicked.connect(lambda _=False: do())
            return b

        ctl = QtWidgets.QHBoxLayout()
        self.where = QtWidgets.QLabel()
        # Its width is set by the layout alone, never by what it says: a label sized by its text grew
        # and shrank with the digits while the video played, and the buttons beside it jittered
        # (Jacob, 2026-09-25). At least as wide as the widest frame it can say; longer news wraps.
        self.where.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.where.setWordWrap(True)
        widest = 0
        for d in "0123456789":
            self.where.setText(re.sub(r"\d", d, f"<b>{clock(99.0)}</b> / {clock(99.0)} &nbsp;about frame "
                                                 f"{self.clip.n1} of {self.clip.n1}"))
            widest = max(widest, self.where.sizeHint().width())
        self.where.setMinimumWidth(max(220, widest + 4))
        ctl.addWidget(self.where, 1)
        # to the start, a frame back, play and pause, a frame on, to the end, stop (Jacob, 2026-09-25: all of them there)
        ctl.addWidget(button("⏮", "first", icon="start"))
        ctl.addWidget(button("◂1", "prev"))
        play = button("▶", "play", icon="play")
        play.setIconSize(QtCore.QSize(28, 28))
        ctl.addWidget(play)
        ctl.addWidget(button("1▸", "next"))
        ctl.addWidget(button("⏭", "last", icon="end"))
        ctl.addWidget(button("⏹", "stop", icon="stop"))
        self.sound = SoundControl(clip.video, getattr(parent, "_sound_of", None), resume=self._sound_play)
        ctl.addWidget(self.sound.button)              # its sound, when it has any: the window's speaker, the same setting
        self.sound.check()
        right = QtWidgets.QHBoxLayout()
        right.addStretch(1)
        self.speed_box = QtWidgets.QComboBox()
        self.speed_box.addItems([f"{v}× speed" for v in SPEEDS])
        self.speed_box.setToolTip("how fast it plays, slower to find the object's first and last frames "
                                  f"({native_keys(actions.spoken(keys_of('slower')[0]))} and "
                                  f"{native_keys(actions.spoken(keys_of('faster')[0]))})")
        self.speed_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.speed_box.activated.connect(lambda i: self.change_speed(i - self._speed))
        self.speed_label = self.speed_box              # what says the speed
        right.addWidget(self.speed_box)
        shortcuts = QtWidgets.QToolButton()
        shortcuts.setText("Shortcuts")
        shortcuts.setAutoRaise(True)
        shortcuts.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lines = [("space", "play and stop"), ("shift and space", "play backward"),
                 ("← and →", "one frame back or on"), ("shift and ← or →", "ten frames"),
                 ("Home and End", "the first and the last frame"), ("shift and Home", "stop, and back to the first frame"),
                 ("[ and ]", "start or end the segment here"), ("Enter", "open the segment"),
                 ("P", "play the segment")]
        # Pressed, it shows the page's keys as a table under itself. That is not a tooltip: its tooltip, what the pointer
        # shows at rest, is one short sentence like every other (Jacob, 2026-11-22), and the table is `keys_table`
        shortcuts.setToolTip("press to see the keys that work on this page")
        self.keys_table = ("<table>" + "".join(f"<tr><td><b>{escape(k)}</b>&nbsp;&nbsp;</td><td>{escape(v)}</td></tr>"
                                               for k, v in lines) + "</table>")
        shortcuts.clicked.connect(lambda: QtWidgets.QToolTip.showText(
            shortcuts.mapToGlobal(QtCore.QPoint(0, shortcuts.height())), self.keys_table, shortcuts))
        right.addWidget(shortcuts)
        ctl.addLayout(right, 1)
        lay.addLayout(ctl)

        part = QtWidgets.QGroupBox("Segment to open")
        grid = QtWidgets.QGridLayout(part)
        self.first, self.last = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        for r, (box, n, text, act, tip) in enumerate(((self.first, clip.n0, "Set start", "start", "the first frame of the segment"),
                                                      (self.last, clip.n1, "Set end", "end", "the last frame of the segment"))):
            box.setRange(1, total)
            box.setValue(n)
            box.setPrefix("frame ")
            box.setKeyboardTracking(False)
            box.setToolTip(tip + ", typed here or set with the button beside it")
            box.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            grid.addWidget(button(text, act, QtWidgets.QPushButton), r, 0)
            grid.addWidget(box, r, 1)
            box.valueChanged.connect(self._changed)
            box.editingFinished.connect(self.preview.setFocus)
        self.span = QtWidgets.QLabel()
        self.span.setWordWrap(True)
        grid.addWidget(self.span, 2, 0, 1, 2)
        two = QtWidgets.QHBoxLayout()
        two.addWidget(button("Play segment", "part", QtWidgets.QPushButton))
        whole = QtWidgets.QPushButton("Whole video")
        whole.setToolTip("choose all of the video, from its first frame to its last")
        whole.setAutoDefault(False)
        whole.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        whole.clicked.connect(lambda: (self.first.setValue(1), self.last.setValue(total)))
        two.addWidget(whole)
        two.addStretch(1)
        grid.addLayout(two, 3, 0, 1, 2)
        grid.setColumnStretch(1, 1)
        self.segments = list(opened)              # the segments of this video opened before (`segments.listed`)
        self.segment_list = self._segment_list()
        if self.segment_list is not None:
            ask.addWidget(self.segment_list)
        ask.addWidget(part)
        lay = ask                                     # the rest is the card's

        # how many objects they are looking for, if they know (Jacob, 2026-10-08): the run follows that many of the
        # likeliest things Find lists, and a group of points among them is split into its members
        count = QtWidgets.QHBoxLayout()
        asked = QtWidgets.QLabel("How many objects are you looking for?")
        asked.setWordWrap(True)                       # two lines in a narrow column: on one, with the box, it was wider than it
        count.addWidget(asked)
        self.count = QtWidgets.QSpinBox()
        self.count.setRange(0, 50)
        self.count.setSpecialValueText("I don't know")
        self.count.setKeyboardTracking(False)
        self.count.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.count.setToolTip("how many objects to follow, or leave it to follow every likely one")
        self.count.editingFinished.connect(self.preview.setFocus)
        count.addWidget(self.count)
        count.addStretch(1)
        lay.addLayout(count)
        # what else they know of it, if anything (Jacob, 2026-10-09: "prompt the user to ask if any additional quantities
        # are known"): folded, never in the way; the one press takes it from here, and the report card asks again
        from .known_qt import KnownForm
        self.known = KnownForm(ruler=self._ruler, where="on the video", narrow=True,     # a question over each box: the card is narrow
                               point=self._point)
        self.known.layout().insertWidget(0, muted("These turn the object's speed on the screen into a real speed. "
                                                  "Leave empty what you don't know."))
        self.known_toggle = folding_button(self.KNOWN, self.known)
        self.known.changed.connect(self._say_known)
        self.known_said = QtWidgets.QLabel()
        self.known_said.setWordWrap(True)
        self.known_said.setStyleSheet("color: #e8a23a;")
        self.known_said.hide()
        lay.addWidget(self.known_toggle)
        lay.addWidget(self.known)
        lay.addWidget(self.known_said)
        self.known_values = {}

        self.cost = QtWidgets.QLabel()
        self.cost.setWordWrap(True)
        lay.addWidget(self.cost)
        foot = QtWidgets.QHBoxLayout()
        foot.addStretch(1)
        B = QtWidgets.QDialogButtonBox.StandardButton
        self.buttons = QtWidgets.QDialogButtonBox(B.Open | B.Cancel)
        self.buttons.button(B.Open).setText("Open this segment")
        self.buttons.button(B.Open).setDefault(True)
        self.buttons.button(B.Open).setStyleSheet(PRIMARY)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        for b in self.buttons.buttons():              # space plays; it must not press whichever of these has the focus
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        foot.addWidget(self.buttons)
        lay.addLayout(foot)
        lay.addStretch(1)
        if parent is None:                            # alone: the card beside the player
            self.panel.setFixedWidth(400)
            row.addWidget(self.panel)

        self.frame_arrived.connect(self._arrived)
        for k in ("Return", "Enter"):                 # Enter opens, while the player has the focus (not a frame number being typed)
            QtGui.QShortcut(QtGui.QKeySequence(k), self.preview, activated=self.accept, context=Qt.ShortcutContext.WidgetShortcut)
        if parent is None:                            # alone, a window of its own: as large as the screen allows
            room = QtGui.QGuiApplication.primaryScreen().availableGeometry()
            self.resize(self.sizeHint().boundedTo(QtCore.QSize(int(room.width() * 0.92), int(room.height() * 0.92))))
        self.preview.setFocus()
        self._changed()
        self._say_speed()
        self.goto(self.n)

    KNOWN = "Do you know anything else about this video?\n(optional)"     # two lines: one was wider than the column (_say_known)

    def take_focus(self):
        self.preview.setFocus()

    def _say_known(self):
        """How many are given, in place of "(optional)", on a line of its own under the question. "— 1 given" added after
        "(optional)" on one line made it wider than the right column, and the card went past the column's edge, its buttons
        and boxes cut off (a tester measuring a reference, 2026-10-26); under Xvfb's fonts even the line alone was."""
        n = self.known.given()
        self.known_toggle.setText(self.KNOWN.replace("(optional)", f"({n} given)") if n else self.KNOWN)
        self.known_said.hide()

    def _segment_list(self):
        """The segments of this video opened before, each with what its report says, a way to open it again and its report
        (Ravi Kopparapu, 2026-10-26: "may be there is a way to have a list of selected segment videos and corresponding
        reports"): a folder each (`segments`). None where there are none."""
        if not self.segments:
            return None
        box = QtWidgets.QGroupBox("Segments you opened before")
        rows = QtWidgets.QGridLayout(box)
        rows.setColumnStretch(0, 1)
        rows.setVerticalSpacing(6)
        fps = float(self.fps)
        self.segment_buttons = []
        for r, seg in enumerate(self.segments):
            said = QtWidgets.QLabel(f"<b>{clock((seg.n0 - 1) / fps)} to {clock((seg.n1 - 1) / fps)}</b><br>"
                                    + escape(seg.label or ("No report yet" if not seg.reports else "Report")))
            said.setWordWrap(True)
            said.setToolTip(f"frames {seg.n0}–{seg.n1}, in {seg.folder}")      # what its report says is its label, and its report
            rows.addWidget(said, r, 0)
            again = QtWidgets.QPushButton("Open")
            again.setToolTip("open this segment again, with its marks and its report")
            again.clicked.connect(lambda _=False, seg=seg: self.open_segment(seg))
            buttons = [again]
            if seg.reports:
                report = QtWidgets.QPushButton("Report")
                if len(seg.reports) == 1:
                    report.setToolTip("its report, on a page over this one")
                    report.clicked.connect(lambda _=False, path=seg.reports[0][1]: self.show_report(path))
                else:                                 # several objects: a report each
                    report.setToolTip("a report for each object in it")
                    menu = QtWidgets.QMenu(report)
                    for k, path in seg.reports:
                        menu.addAction("The segment" if k is None else f"Object {k}",
                                       lambda path=path: self.show_report(path))
                    report.setMenu(menu)
                buttons.append(report)
            for c, b in enumerate(buttons, 1):
                b.setStyleSheet(QUIET)
                b.setAutoDefault(False)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                rows.addWidget(b, r, c, Qt.AlignmentFlag.AlignTop)
            self.segment_buttons.append(buttons)
        return box

    def open_segment(self, seg):
        """A segment from the list opened again: the handles on it, then as Open this segment does; its folder is found again
        by its frames (`segments.folder_for`)."""
        self.first.setValue(max(1, min(self.total, seg.n0)))
        self.last.setValue(max(1, min(self.total, seg.n1)))
        self.accept()

    def show_report(self, path):
        """A segment's report on a page over this one; its way back comes back here."""
        if self._playing:
            self.pause()
        from . import measure_qt
        return measure_qt.show_report(self.window_, str(path))

    def _ruler(self, done):
        """A length measured on the player: the next drag on it, in the video's own pixels. Playing stops, so the
        thing holds still under the drag."""
        if self._playing:
            self.pause()
        self.preview.start_ruler(done, self.clip.W / self.reel.w)
        self.preview.setFocus()

    def _point(self, done):
        """A point clicked on the player, on the frame on the screen: `done(frame, x, y)` in the video's own pixels.
        Playing stops, so the frame holds still under the click."""
        if self._playing:
            self.pause()
        self.preview.start_point(lambda x, y: done(self.shown if self.shown is not None else self.n, x, y),
                                 self.clip.W / self.reel.w)
        self.preview.setFocus()

    def accept(self):
        try:
            self.known_values = self.known.values()
        except ValueError as e:                       # said under the form, which is opened: nothing is opened until it reads
            self.known_toggle.setChecked(True)
            self.known_said.setText(str(e))
            self.known_said.show()
            return
        self.done(1)

    def reject(self):
        self.done(0)

    # -- the part ----------------------------------------------------------------------------
    def chosen(self):
        return self.first.value(), self.last.value()

    def on_screen(self):
        """The frame a person means by "here": the one they can see."""
        return self.shown if self.shown is not None else self.n

    def _changed(self, *_):
        a, b = self.chosen()
        if b < a:                                     # whichever was just moved wins; the other follows it
            (self.last if self.sender() is self.first else self.first).setValue(a if self.sender() is self.first else b)
            return
        fps = self.clip.fps
        self.span.setText(f"{clock((a - 1) / fps)} to {clock((b - 1) / fps)} · {(b - a + 1) / fps:.1f} s, {b - a + 1} frames")
        c = self.clip.cost(a, b)
        fits = c["bytes"] <= 0.8 * c["free"]
        self.cost.setText(short_cost(c))
        self.cost.setToolTip(cost_tip(c))
        self.cost.setStyleSheet("" if fits else "color: #e8a23a;")
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Open).setEnabled(fits)
        self.bar.part = (a, b)
        self.bar.update()

    def _trim(self, a, b):
        """A handle on the bar was dragged: the part follows it."""
        for box, v in ((self.first, a), (self.last, b)):
            box.blockSignals(True)
            box.setValue(v)
            box.blockSignals(False)
        self._changed()

    # -- moving about --------------------------------------------------------------------------
    def goto(self, n, direction=+1):
        """Show frame n. A place on the bar is come to from the front, which is quickest; a
        step back says so, and then what is behind it is fetched as well."""
        self.n = int(np.clip(n, 1, self.reel.last))
        self.reel.want(self.n, direction, around=not self._playing)
        if not self._display(self.n):
            self._say_where()

    def step(self, k):
        if self._playing:
            self.pause()
        self.goto(self.on_screen() + k, +1 if k > 0 else -1)

    def _tell(self, n):                               # on the reel's thread
        try:
            self.frame_arrived.emit(n)
        except RuntimeError:                          # the page closed while ffmpeg was reading
            pass

    @QtCore.Slot(int)
    def _arrived(self, k):
        """Frame k has been read. If it is the one wanted, show it; if the one wanted is still
        on its way and k is nearer to it than what is on the screen, show that meanwhile --
        which is what is seen while the bar is dragged."""
        if self.shown != self.n and not self._playing and (
                k == self.n or self.shown is None or abs(k - self.n) < abs(self.shown - self.n)):
            self._display(k)
        self.bar.show_state(self.on_screen(), {}, self.reel.cached())

    def _display(self, k):
        data = self.reel.get(k)
        if data is None:
            return False
        img = QtGui.QImage(data, self.reel.w, self.reel.h, 3 * self.reel.w, QtGui.QImage.Format.Format_RGB888)
        self.preview.show_frame(QtGui.QPixmap.fromImage(img), smooth=not self._playing)
        self.shown = k
        self.bar.show_state(k, {}, self.reel.cached())
        self._say_where()
        return True

    def _say_where(self):
        if self.reel.error:
            self.where.setText("This video cannot be shown here. You can still type the first and last frame below.")
            return
        k, fps = self.shown, self.clip.fps
        text = "getting the video ready…" if k is None else \
            (f"<b>{clock((k - 1) / fps)}</b> / {clock((self.reel.last - 1) / fps)} &nbsp;<span style='color: {MUTED}'>"
             f"{'frame' if self.reel.exact else 'about frame'} {k} of {self.reel.last}</span>")
        if k is not None and k != self.n and not self._playing:
            text += f"<span style='color: {MUTED}'> — finding frame {self.n}…</span>"
        self.where.setText(text)

    # -- playing -------------------------------------------------------------------------------
    def playing(self):
        return self._playing

    def speed(self):
        return SPEEDS[self._speed]

    def toggle_play(self, direction=+1):
        if self._playing:
            self.pause()
        else:
            self.play(direction)

    def play(self, direction=+1, stop_at=None):
        here = self.on_screen()
        if direction > 0 and here >= (stop_at or self.reel.last):
            here = 1                                  # at the end, play starts again from the beginning
        elif direction < 0 and here <= 1:
            here = self.reel.last
        self._playing, self._stop_at = (1 if direction > 0 else -1), stop_at
        self.goto(here, self._playing)
        self._play_from = here
        self._clock.start()
        self._timer.start()
        self._sound_play()                            # once the picture moves: the reel may take a moment to start
        self._say_play()

    def play_part(self):
        if self._playing:
            self.pause()
        a, b = self.chosen()
        self.shown = None if self.shown != a else a   # "here" is the start of the part, not where the screen was
        self.n = a
        self.play(+1, stop_at=b)

    def stop(self):
        """The stop button: playing ends, and the first frame is on the screen."""
        if self._playing:
            self.pause()
        self.goto(1)

    def pause(self):
        self._playing, self._stop_at, self._sound_due = 0, None, False
        self._timer.stop()
        self.sound.stop()
        self.goto(self.on_screen())                   # stopped: ask for what is round this frame, either way
        if self.preview.pixmap() is not None:
            self.preview.show_frame(self.preview.pixmap(), smooth=True)
        self._say_play()

    def change_speed(self, step):
        self._speed = int(np.clip(self._speed + step, 0, len(SPEEDS) - 1))
        if self._playing:                             # start the clock again, or the change would apply to time already played
            self._play_from = self.on_screen()
            self._clock.start()
            self._sound_play()
        self._say_speed()

    def _sound_play(self):
        """The sound from the frame on the screen, to where playing will stop, at this speed: forward only (ffplay
        plays no sound backward), and none while paused. It starts at the next tick that shows the frame the clock
        wants (`_tick`), not now: the reel can take a moment to send the first frames, and a sound started before
        the picture moves would be started again at once, a stutter."""
        self.sound.stop()
        self._sound_due = self._playing > 0

    def _say_speed(self):
        self.speed_box.setCurrentIndex(self._speed)

    def _say_play(self):
        play = self.buttons_by_id["play"]
        play.setText("⏸" if self._playing else "▶")
        play.setIcon(media_icon("pause" if self._playing else "play"))

    def _tick(self):
        """The clock says which frame is due. If it is not here yet, show the furthest one
        that is and start the clock again from it: here time is stretched, not skipped,
        because a frame skipped is a frame of the clip nobody looked at."""
        d = self._playing
        end = (self._stop_at or self.reel.last) if d > 0 else 1
        gone = int(Fraction(self._clock.nsecsElapsed(), 10 ** 9) * self.fps * self.speed())
        due = self._play_from + d * gone
        due = min(due, end) if d > 0 else max(due, end)
        here = self.on_screen()
        if due == here and self.shown is not None:
            return
        self.n = due
        self.reel.want(due, d)
        if not self._display(due):
            k = self.reel.nearest(due, *((here + 1, due) if d > 0 else (due, here - 1)))
            if k is not None:
                self._display(k)
            self.n = self._play_from = self.on_screen()
            self._clock.start()
        if d > 0:
            t, until = (self.on_screen() - 1) / float(self.fps), end / float(self.fps)
            if self._sound_due and self.shown == self.n:   # the picture is moving: its sound, from here
                self._sound_due = False
                self.sound.play(t, until, float(self.speed()))
            else:                                     # time stretched for a late frame: the sound waits for the picture
                self.sound.follow(t, until)
        if self.shown == end:
            self.pause()

    def done(self, r):
        """The answer: 1 with `result` the segment, 0 for none. The reel stops, and the page closes."""
        if self._done is not None:
            return
        self._done, self.result = r, self.chosen() if r else None
        self._timer.stop()
        self.sound.stop()
        self.reel.close()
        self.finished.emit(r)
        self.close()

    def closeEvent(self, e):
        if self._done is None:                        # closed without an answer (Esc, the window going): none
            self.done(0)
        super().closeEvent(e)


def cost_tip(c):
    """clip.cost_text in one short sentence, for the tip of the range chooser's foot: how many frames are still to be
    saved, and where. The size and the room are the foot's own words (`short_cost`); the whole sentence is the
    command line's."""
    return (f"all {c['frames']} frames are already saved, in {c['dir']}" if not c["missing"] else
            f"{c['missing']} of {c['frames']} frames still have to be saved, in {c['dir']}")


def short_cost(c):
    """clip.cost_text in a few words, for the foot of the range chooser; the whole sentence,
    with the folder, is its tip."""
    gb = 1024.0 ** 3
    size = f"{c['bytes'] / gb:.1f} GB" if c["bytes"] >= 0.1 * gb else f"{c['bytes'] / 1024.0 ** 2:.0f} MB"
    free = f"{c['free'] / 1024.0 ** 4:.1f} TB" if c["free"] >= 1024.0 ** 4 else f"{c['free'] / gb:.0f} GB"
    if not c["missing"]:
        return "Ready: this segment is already saved."
    if c["bytes"] > 0.8 * c["free"]:
        return f"Too large: about {size}, with {free} free. Choose a shorter segment."
    return f"Needs about {size} of space ({free} free)."


LONG = 900                  # frames: a clip longer than this is asked about even when it is all on disk (30 s at 30 a second)


def choose_range(clip, parent=None, results=None):
    """(n0, n1) from the person, or None if they thought better of opening it. The chooser is a page of
    `parent`, the window, while it asks (`parent.chooser`), and a window of its own where there is no
    window. The part chosen last time for this video is where it starts, and is remembered for next time.
    `results` is (the video's results folder, its tag): the segments opened before, with their reports, are
    listed on the page (`segments.listed`)."""
    window = parent if isinstance(parent, QtMarker) else None
    d = RangeChooser(clip, window, opened=segments.listed(*results) if results and window is not None else ())
    key = f"parts/{clip.video.name}"
    last = remembered_part(clip)
    if last:
        d.first.setValue(last[0])
        d.last.setValue(last[1])
        d.goto(last[0])
    d.count.setValue(remembered_objects(clip) or 0)
    from . import known_qt
    d.known.set_values(known_qt.remembered(clip))
    loop = QtCore.QEventLoop()
    d.finished.connect(loop.exit)
    if window is not None:
        window.chooser = d
        window.asking(d.panel)                        # the questions in the right column, the player on the page
        window.show_page(d)
    else:
        d.show()
    code = d._done if d._done is not None else loop.exec()
    if window is not None:
        window.chooser = None
        window.asking(None)
    if code != 1:
        return None
    got = d.result
    settings().setValue(key, f"{got[0]},{got[1]}")
    settings().setValue(f"objects/{clip.video.name}", int(d.count.value()))     # read again by `load`, for the one press
    known_qt.remember(clip, d.known_values)                                     # and so is this
    if window is not None:
        window.objects_expected = int(d.count.value()) or None
    return got


def remembered_objects(clip):
    """How many objects the person said they were looking for in this video, last time; None if they did not say
    (or the clip has no video file: a test's drawn frames)."""
    video = getattr(clip, "video", None)
    if video is None:
        return None
    try:
        return int(settings().value(f"objects/{Path(video).name}") or 0) or None
    except (TypeError, ValueError):
        return None


def remembered_part(clip):
    """(n0, n1) of the part of this video opened last time, if it is still a part of it."""
    try:
        a, b = (int(v) for v in str(settings().value(f"parts/{clip.video.name}") or "").split(","))
    except ValueError:
        return None
    return (a, b) if 1 <= a <= b <= clip.n1 else None


def open_session(video, n0=None, n1=None, out=None, load=None, workdir=None, cases=None, parent=None, window=None, ask=False,
                 results=None):
    """From the name of a clip to the window with it open, or None. Everything that can go wrong on
    the way is said in a dialog, in the words the command line uses for it.

    `window` is the QtMarker to open it in, in place of whatever it has (File -> Open; the start, with
    the window up and empty); without one, a window is made and shown first, so that what is asked on
    the way is asked inside it: the download, which part, the wait for the frames. With no range given,
    the person is asked which part, by watching it, and shown what it costs -- where there are frames
    still to extract, and also where there are none but the clip is long. A whole clip that happens to
    be on disk already costs nothing to open and a great deal afterwards: PR113 is 5291 frames, and
    Measure on all of them is hours. `out` is this clip's case directory; `cases` is a folder to make
    one in, for a start from the desktop, where there is no working directory anyone chose. A segment of the
    video, chosen on the segment step or named, has a folder of its own in the video's (`segments`, as every command's
    --n0/--n1 has) -- that is `results`, where it is not the one `cases` gives -- unless `out` named one; the whole
    video's is the video's. `ask` asks which segment whatever it costs (`QtMarker.whole_video`).

    Another video asked for while this one is on its way in stops it, and opens in its place (`Opening`)."""
    application()
    w = window if window is not None else parent if isinstance(parent, QtMarker) else None
    made = w is None
    if made:
        w = QtMarker(cases=cases, workdir=workdir)
        w.show()
        _windows[:] = [x for x in _windows if x.isVisible()] + [w]
    token, own = Opening.begin(w, Path(str(video)).name)
    try:
        got = _open_session(w, made, token, video, n0, n1, out, load, workdir, cases, ask, results)
    finally:
        token.end(own)
    if own and token.then is not None:
        token.then()                                  # the video asked for while this one was on its way in
        return w if w.clip is not None else None
    return got


class Opening:
    """A video on its way into a window (`open_session`, `open_shared`): its download, which segment of it, its
    frames saved as pictures. Another video asked for meanwhile -- File -> Open, a drop, a recent one -- stops it
    (`cancel`: the segment's question answered no, a wait's Cancel pressed) and opens once it has gone (`then`, which
    the outermost of them starts). Before, the second opened inside the first one's wait, and the first came back
    over it when that wait was over (Jacob, 2026-10-19: "make sure the old clip closes while the new one loads")."""

    def __init__(self, window):
        self.window, self.then, self.cancelled = window, None, False

    @staticmethod
    def begin(w, name):
        """`w`'s Opening, made if there is none (and then the caller's own), with the window saying what is opening.
        It is drawn now: looking at the file (ffprobe; a shared file's SHA-256) does not turn the event loop, and the
        last frame of the video that had gone stayed on the screen until the next page was drawn."""
        own = w._opening is None
        if own:
            w._opening = Opening(w)
        w.home.busy(True, f"Opening {name}", bar=False)
        w.draw_now()
        return w._opening, own

    def end(self, own):
        if own:
            self.window._opening = None
        self.window.home.busy(False)

    def cancel(self, then):
        self.then, self.cancelled = then, True
        w = self.window
        if w.chooser is not None:
            w.chooser.reject()
        for i in range(w.busy_slot.count()):
            card = w.busy_slot.itemAt(i).widget()
            if isinstance(card, BusyCard) and not card.done and not card.stays:
                card.cancel()


def _open_session(w, made, token, video, n0, n1, out, load, workdir, cases, ask=False, results=None):
    def not_opened():
        if made and not token.cancelled:              # a window made for this video goes with it, unless the next is coming
            w._closing = True
            w.close()
        return None
    try:
        path, tag, _ = vf.resolve(video, fetch=lambda rec, dest: download_with_progress(rec, dest, w))
        clip = vf.Clip(path, workdir, n0, n1, extract=False)
        base = Path(results) if results and not out else vf.case_dir(out or (Path(cases) / tag if cases else None), tag, create=False)
        if ask or n0 is None and n1 is None and (clip.cost()["missing"] or clip.n1 - clip.n0 + 1 > LONG):
            got = choose_range(clip, w, results=None if out else (base, tag))
            if got is None:
                return not_opened()
            clip = vf.Clip(path, workdir, *got, extract=False)
        if not extract_with_progress(clip, w) or token.cancelled:
            return not_opened()
    except Declined:                                               # they were asked, and said no: back to where they were
        return not_opened()
    except (SystemExit, vf.NotAVideo, vf.MissingTool) as ex:        # resolve() stops a command line with its message
        complain(w, str(ex))
        return not_opened()
    except (OSError, subprocess.CalledProcessError) as ex:
        complain(w, f"The frames of {Path(str(video)).name} could not be saved as pictures: {ex}")
        return not_opened()
    finally:
        w.end_waits()                                 # a download's card, done, went on showing above the frames' card
    segment = None if out else vf.named(clip.n0, clip.n1, clip)
    if segment:                                       # a segment, chosen here or named: a folder of its own (`segments`)
        base = segments.folder_for(base, tag, *segment)
    prefix = base / tag
    ms = MarkSet(tag, path, clip.fps, load or f"{prefix}_marks.json")
    if cases is not None:
        w.cases = cases
    if workdir is not None:
        w.workdir = workdir
    w.load(clip, ms, str(prefix))
    remember_recent(path)
    return w


def open_shared(path, cases=None, workdir=None, window=None):
    """A shared file (share.py) to the window, opened where its sender left off, or None.

    It is unpacked into a folder of its own beside the person's results (never over them); the video it is about is
    found by its catalog name -- downloaded, with the bar on the right, if it is not here -- or by its file's name, or
    else asked for; checked to be the same file (its size and SHA-256); and the part it names is opened with the
    sender's marks and every object's track drawn. The card at the top of the right column has the thread, the
    stretches to look at, the files that came with it, and the box for the answer."""
    application()
    w = window
    made = w is None
    if made:
        w = QtMarker(cases=cases, workdir=workdir)
        w.show()
        _windows[:] = [x for x in _windows if x.isVisible()] + [w]
    token, own = Opening.begin(w, Path(path).name)
    try:
        got = _open_shared(w, token, path, cases, workdir)
    finally:
        token.end(own)
    if own and token.then is not None:
        token.then()                                  # the video asked for while this one was on its way in
        return w if w.clip is not None else None
    return got


def _open_shared(w, token, path, cases, workdir):
    try:
        m = share.read(path)
        folder, m = share.unpack(path, cases or w.cases or cases_folder())
    except (OSError, share.ShareError) as ex:
        complain(w, str(ex))
        return None
    video = None
    try:
        video = share.find_video(m, fetch=lambda rec, dest: download_with_progress(rec, dest, w), also=[Path(path).parent])
    except Declined:
        pass
    except (vf.Stop, OSError) as ex:
        complain(w, str(ex))
    if token.cancelled:                               # its download stopped for another video: nothing more is asked
        return None
    if video is None:
        video = choose_file(w, f"where is {m['video']['name']} on this computer?", str(storage.videos()),
                            "Videos (*.mp4 *.mov *.m4v *.mkv *.avi *.ts *.mpg);;All files (*)", remember="clips")
        if not video:
            complain(w, f"The shared file is about {share.describe_video(m['video'])}, which is not on this computer. "
                        f"What came with it is in {folder}; open the file again once the video is here.")
            return None
    same, said = share.check_video(video, m["video"])
    n0, n1 = (m.get("part") or (None, None))[:2]
    marks = Path(folder) / f"{m.get('tag')}_marks.json"
    got = open_session(video, n0, n1, out=str(folder), load=str(marks) if marks.exists() else None,
                       workdir=workdir, window=w)
    if got is None:
        return None
    from . import share_qt
    got.show_share(share_qt.ShareCard(got, m, folder, (same, said)))
    got.refresh_report_cards()
    first = sorted(int(s["first"]) for s in m.get("look") or [])
    if first:
        got.goto(max(got.clip.n0, min(got.clip.n1, first[0])))
    return got


RECENT = 5


def remember_recent(path):
    """This video, first on the first screen's list of recent ones."""
    s = settings()
    kept = [p for p in recent_paths() if p != str(path)]
    s.setValue("recent", [str(path)] + kept[:RECENT - 1])


def recent_paths():
    v = settings().value("recent")
    return [v] if isinstance(v, str) else [str(p) for p in (v or [])]        # a list of one comes back as a string


def recent_videos():
    """[(path, its name for the first screen, (n0, n1) or None)]: the videos opened last, newest first,
    those still on this computer; a catalog video is named by its short name too."""
    out = []
    for p in recent_paths():
        if not Path(p).is_file():
            continue
        try:
            _, tag, rec = vf.resolve(p)
        except Exception:                             # not a video any more, or nothing ffmpeg can read: not offered
            continue
        name = Path(p).name if rec is None else f"{tag.upper()} — {Path(p).name}"
        part = None
        try:
            a, b = (int(x) for x in str(settings().value(f"parts/{Path(p).name}") or "").split(","))
            part = (a, b)
        except ValueError:
            pass
        out.append((p, name, part))
    return out
