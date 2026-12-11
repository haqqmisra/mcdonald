"""Does the marking window do what its keys say? Every handler, under every
interactive matplotlib backend this machine can open.

    python3 tests/test_gui.py                 # every backend that imports
    python3 tests/test_gui.py QtAgg TkAgg     # just these
    python3 tests/test_gui.py --on-screen     # on the desktop rather than Xvfb

`MarkSet` is covered headless in test_reduction.py. This is the other half:
the `Marker` window. Synthetic MouseEvent and KeyEvent objects go in through
`fig.canvas.callbacks`, the registry real events arrive through, so every
handler connected to the canvas runs — matplotlib's own included, which is how
this suite found that 's' also opened matplotlib's save-figure dialog and 'l'
put the image on a log axis. Calling `Marker.on_key` directly would have
missed both.

No video. The clip is synthetic, a compact source on a known path, so two
clicks on it must give back the velocity it was built with.

Each backend is driven in its own subprocess under a timeout: a GUI toolkit
that cannot reach a display may hang rather than raise (GTK4Agg did, here),
and two toolkits do not share a process. Where Xvfb exists the windows are
hosted off screen, so nothing flashes on the desktop, a modal dialog cannot
wait on a person, and a host with no display at all runs the same checks. A
backend that cannot open a window is skipped, with the reason. A hang once the
window is up is a failure: from here, that is what a modal dialog looks like.
"""
import contextlib
import io
import json
import math
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald import forensics as vf  # noqa: E402
from mcdonald import mark  # noqa: E402

BACKENDS = ["QtAgg", "GTK3Agg", "GTK4Agg", "TkAgg", "WxAgg", "MacOSX"]      # the matplotlib window's
WINDOWS = ["PySide6"] + BACKENDS                                           # and the Qt window
UP = "window up"              # the child says this once a window has opened
SAVED = "saved: "             # and this, with the marks file it wrote, at the end
CANNOT_OPEN = 77              # and exits with this when one cannot
FAIL, SKIP = [], []
ON_SCREEN = False
WANTED = []
# Every deadline times this: a shared CI machine (GitHub's macOS runner) is slower than a desk.
PATIENCE = float(os.environ.get("MCDONALD_TEST_PATIENCE", "1"))


# A tooltip -- the box that appears when the pointer rests on something -- is one short sentence at most (Jacob,
# 2026-11-22: "make sure any of the yellow box "hover over" text is one short sentence at most"): TIP_WORDS words or
# fewer, counted as a reader does, one line, no second sentence, no "X: Y; Z" chain, no table or list. A key named
# after it in parentheses, "(Ctrl+O)", or the command line's option, is not counted. A path, a frame range or a name
# alone is less than a sentence, and fine; so is none.
TIP_WORDS = 15
TIPS_SEEN = {}                # every tooltip that broke the rule since the last driver's own check: {text: why, where}
TIPS_WALKED = [0.0]           # when the widgets were last walked: at a check, at most every TIPS_EVERY seconds
TIPS_EVERY = 0.2              # ... a walk is some 40 ms of several thousand widgets, and a burst of checks is one state
# A report card says its conclusion in one short sentence under the label (Jacob, 2026-11-23: "the text is too long, and
# all of this text is already included in the full report. Can you condense this down to a single short sentence? This
# should be for all verdicts"): `report.Case.in_short`, held by `report.short_breaks` on every card the suite shows,
# walked with the tooltips. So is the line that says what a real speed needs ("is it possible to shorten this sentence
# to save some space?").
CARDS_SEEN = {}               # each such line that was not one short sentence: {text: why}
CARDS_READ = set()            # ... and every one read, so that the check says how many it held


def tip_breaks(text):
    """Why a tooltip's text breaks the rule, or None."""
    import re
    if not text or not text.strip():
        return None
    if re.search(r"<\s*(table|tr|td|li|ul|ol|br|p)\b", text, re.I):
        return "a table, a list or a break"
    plain = re.sub(r"<[^>]+>", "", text).strip()
    if "\n" in plain:
        return "more than one line"
    body = re.sub(r"\s*\([^()]*\)\s*$", "", plain)            # a key, or the command line's option, named after it
    if re.search(r"[.!?]\s+\S", body):
        return "more than one sentence"
    if "; " in body or re.search(r":\s", body):
        return "a chain of clauses (a colon or a semicolon)"
    n = len(body.split())
    return f"{n} words" if n > TIP_WORDS else None


def long_tips():
    """Every tooltip there is at this moment that breaks the rule: [(text, why, where)], over every widget of every
    window of the package's, every action of each, every item of each table, list and choice. (A status tip is the
    status bar's line, not a tooltip, and is not read.)

    Only the package's own windows and what is inside them, found from the top-level widgets. Not
    `QApplication.allWidgets()`: the figures' drawing makes matplotlib's own figure window and toolbar in this
    process, on the thread that measures, and never shows them; reading those from here while that thread made or
    closed one left a stopped measuring hanging (2026-11-22, one run in three). A toolbar of matplotlib's put inside a
    window of the package's would be read, as its child."""
    if "PySide6.QtWidgets" not in sys.modules:
        return []
    from PySide6 import QtCore, QtWidgets
    app = QtWidgets.QApplication.instance()
    if app is None:
        return []
    role = QtCore.Qt.ItemDataRole.ToolTipRole
    out = []
    tops = [t for t in app.topLevelWidgets() if type(t).__module__.startswith("mcdonald")]
    for w in [x for t in tops for x in [t] + t.findChildren(QtWidgets.QWidget)]:
        tips = [(w.toolTip(), type(w).__name__ + (f" {w.objectName()!r}" if w.objectName() else ""))]
        tips += [(a.toolTip(), f"action {a.text()!r}") for a in w.actions() if a.toolTip() != a.text().replace("&", "")]
        if isinstance(w, QtWidgets.QTableWidget):
            tips += [(w.item(r, c).toolTip(), f"table cell {r},{c}") for r in range(w.rowCount()) for c in range(w.columnCount())
                     if w.item(r, c) is not None]
        elif isinstance(w, QtWidgets.QListWidget):
            tips += [(w.item(i).toolTip(), f"list row {i}") for i in range(w.count())]
        elif isinstance(w, QtWidgets.QComboBox):
            tips += [(str(w.itemData(i, role) or ""), f"choice {i}") for i in range(w.count())]
        for text, where in tips:
            why = tip_breaks(text)
            if why:
                out.append((text, why, where))
    return out


def see_tips(now=False):
    """Walk the tooltips there are (`long_tips`) and keep those that break the rule for the driver's own check: at
    every check, but not more often than every TIPS_EVERY seconds unless `now`."""
    if now or time.monotonic() - TIPS_WALKED[0] >= TIPS_EVERY:
        for text, why, where in long_tips():
            TIPS_SEEN.setdefault(text, (why, where))
        see_cards()
        TIPS_WALKED[0] = time.monotonic()


def report_words():
    from mcdonald import report
    return report.IN_SHORT_WORDS


def see_cards():
    """Read every report card there is at this moment: the sentence under its label, and the line that says what a
    real speed needs where the card asks. One that is not one short sentence is kept for the drive's last check."""
    if "mcdonald.report_qt" not in sys.modules or "PySide6.QtWidgets" not in sys.modules:
        return
    from PySide6 import QtWidgets
    from mcdonald import report, report_qt
    app = QtWidgets.QApplication.instance()
    for top in (app.topLevelWidgets() if app is not None else []):
        if not type(top).__module__.startswith("mcdonald"):
            continue
        for card in top.findChildren(report_qt.ReportCard):
            lines = [card.headline.text()] + ([card.ask_text.text()] if card.ask_text.text().startswith("Its real speed needs") else [])
            for text in filter(None, lines):
                CARDS_READ.add(text)
                if report.short_breaks(text):
                    CARDS_SEEN.setdefault(text, report.short_breaks(text))


def check(cond, label, detail=""):
    see_tips()                                        # held as the suite goes: every state it reaches
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}", flush=True)
    if not cond:
        FAIL.append(label)
    return cond


# ---------------------------------------------------------------- the clip
class SyntheticClip:
    """What Marker asks of a Clip, with a compact source on a known path.

    Frame numbers are absolute and do not start at 1, as in a real window of
    a real clip, and fps is the NTSC rational rather than 30."""
    W, H = 640, 360
    n0, n1 = 401, 440
    fps = 30000 / 1001
    P0, V = (560.0, 90.0), (-7.25, 3.5)          # position at n0, px/frame
    P2, V2 = (100.0, 320.0), (10.5, -0.5)        # a second, fainter object, never within 70 px of the first
    RED = (40, 300)                              # one red pixel, for the half-pixel check

    def __init__(self):
        rng = np.random.default_rng(113)
        self._yx = np.mgrid[:self.H, :self.W]
        yy, xx = self._yx
        self._sky = 60 + 25 * np.sin(xx / 47.0) * np.cos(yy / 31.0) + rng.normal(0, 3, (self.H, self.W))
        self._frames = {}

    def truth(self, n):
        k = n - self.n0
        return self.P0[0] + self.V[0] * k, self.P0[1] + self.V[1] * k

    def truth2(self, n):
        k = n - self.n0
        return self.P2[0] + self.V2[0] * k, self.P2[1] + self.V2[1] * k

    def grey(self, n):
        return self.rgb(n).mean(2)

    def __getstate__(self):                      # it goes to the linker's processes; the frames can be made again there
        return {**self.__dict__, "_frames": {}}

    def rgb(self, n):
        if n not in self._frames:
            yy, xx = self._yx
            g = self._sky
            for (x, y), amp in ((self.truth(n), 170), (self.truth2(n), 110)):
                g = g + amp * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 2.5 ** 2))
            f = np.repeat(np.clip(g, 0, 255)[..., None], 3, axis=2).astype(np.float32)
            f[self.RED[1], self.RED[0]] = (255, 0, 0)
            self._frames[n] = f
        return self._frames[n]


# ---------------------------------------------------------------- the rigs
# One list of checks, two windows. A rig is what the checks need from a front
# end -- press this key, click at these image coordinates, tell me what is on
# screen -- and each sends real toolkit events to do it: through
# fig.canvas.callbacks for matplotlib, through QApplication.sendEvent for Qt.
# Neither calls a handler. Pixel positions are each toolkit's own (matplotlib's
# origin is bottom left, Qt's top left); the checks never mix them.
class MplRig:
    name, px_tol = "matplotlib", 1e-6            # px_tol: how exactly a view change can be placed, screen px
    window = "mpl"                               # which rows of actions.ACTIONS it has

    def __init__(self, clip, ms, out):
        self.m = mark.Marker(clip, ms, out)

    def describe(self):
        return f"{type(self.m.fig.canvas).__module__}.{type(self.m.fig.canvas).__name__}"

    def key(self, k):
        """One key press, with the pointer over the middle of the image -- where it
        is when someone is marking, and where matplotlib's own bindings would act."""
        from matplotlib.backend_bases import KeyEvent
        c, box = self.m.fig.canvas, self.m.ax.bbox
        k = k.lower()                            # the table says "Ctrl+S" and "Backspace"; matplotlib reports them lower case
        c.callbacks.process("key_press_event", KeyEvent("key_press_event", c, k, box.x0 + box.width / 2,
                                                        box.y0 + box.height / 2))

    def to_px(self, xy):
        self.m.fig.canvas.draw()                 # the transform is final only once the aspect is applied
        return np.asarray(self.m.ax.transData.transform(xy), float)

    def mouse(self, kind, px, button=None, step=0):
        from matplotlib.backend_bases import MouseEvent
        c = self.m.fig.canvas
        c.draw()
        name = {"press": "button_press_event", "release": "button_release_event",
                "move": "motion_notify_event", "scroll": "scroll_event"}[kind]
        c.callbacks.process(name, MouseEvent(name, c, px[0], px[1], button=button, step=step))

    def outside_px(self):
        return np.array([1.0, 1.0])

    def status(self):
        return self.m.ax.get_title(loc="left")

    def drawn(self):
        return [tuple(a.get_xydata()[0]) for a in self.m.overlay]

    def shows(self, n):
        return np.array_equal(np.asarray(self.m.im.get_array()), self.m.clip.rgb(n).astype(np.uint8))

    def view(self):
        (x0, x1), (yb, yt) = self.m.ax.get_xlim(), self.m.ax.get_ylim()
        return x0, x1, yt, yb

    def screen_rgb(self, xy):
        px = self.to_px(xy)
        buf = np.asarray(self.m.fig.canvas.buffer_rgba())
        return tuple(int(v) for v in buf[buf.shape[0] - 1 - int(px[1]), int(px[0]), :3])

    def settle(self, ms=0):
        pass

    def is_open(self):
        import matplotlib.pyplot as plt
        return plt.fignum_exists(self.m.fig.number)

    def close(self):
        import matplotlib.pyplot as plt
        plt.close(self.m.fig)

    def after_save(self):
        pass

    def own_checks(self):
        """What only this window can get wrong."""
        m = self.m
        # matplotlib binds keys of its own to every figure. 's' is its save-figure
        # dialog, 'l' and 'k' put the image on log axes, 'g' draws a grid, and
        # backspace walks its view history -- all keys this window uses or sits beside
        theirs = m.fig.canvas.manager.key_press_handler_id
        if not check(theirs not in m.fig.canvas.callbacks.callbacks.get("key_press_event", {}),
                     "matplotlib's default key bindings are disconnected"):
            # carry on without them, or the 's' further down blocks on a dialog until the timeout
            m.fig.canvas.mpl_disconnect(theirs)
            return
        for k in ("l", "k", "g"):
            self.key(k)
        check(m.ax.get_yscale() == "linear" and m.ax.get_xscale() == "linear",
              "so a stray 'l' or 'k' cannot put the image on a log axis",
              f"x {m.ax.get_xscale()}, y {m.ax.get_yscale()}")
        tb = m.fig.canvas.toolbar
        if tb is not None:
            # with the toolbar's zoom or pan armed, a click belongs to the toolbar. If it
            # also placed a mark, zooming in to look would silently move the object
            before = m.ms.count()
            tb.zoom()
            click(self, m.clip.truth(m.n))
            tb.zoom()
            check(m.ms.count() == before, "a click made while the toolbar's zoom tool is armed is not a mark")


class QtRig:
    name, px_tol = "PySide6", 1.0                # a QGraphicsView scrolls in whole screen pixels
    window = "qt"

    def __init__(self, clip, ms, out):
        from mcdonald import mark_qt
        self.m = mark_qt.QtMarker(clip, ms, out)
        self.m.show()
        self.m.set_advanced(True)                     # the checks drive the steps one at a time; the one button has its own driver
        self._held = None
        self.settle(50)

    def describe(self):
        import PySide6
        from PySide6 import QtCore, QtGui
        return f"PySide6 {PySide6.__version__}, Qt {QtCore.qVersion()}, platform {QtGui.QGuiApplication.platformName()}"

    def settle(self, ms=0):
        # Not QTest.qWait: it holds the GIL for its whole wait, and every worker thread -- the decoder, the
        # link, Find, Measure -- starves under it (a 30 fps player measured at 8 under qWait, 2026-09-26)
        end = time.monotonic() + ms / 1000
        while True:
            self.m.app.processEvents()
            if time.monotonic() >= end:
                break
            time.sleep(0.003)

    def wait_for(self, cond, seconds):
        """Keep the event loop turning until cond() or the deadline; says which."""
        end = time.monotonic() + seconds * PATIENCE
        while not cond() and time.monotonic() < end:
            self.m.app.processEvents()
            time.sleep(0.005)
        return bool(cond())

    def active(self):
        """Would a key pressed now reach the window? It, or a tool window of its, is the active one."""
        from PySide6.QtCore import Qt
        w = self.m.app.activeWindow()
        return w is self.m or (w is not None and w.parentWidget() is self.m and w.windowType() == Qt.WindowType.Tool)

    def key(self, k, ctrl=False, shift=False):
        """One key, by the route a real one takes: the shortcut map, then the widget with
        the focus. Every key this window has is a QAction's shortcut, and a QKeyEvent sent
        straight to a widget never meets the map -- so the keys are only live in the active
        window, as they are for a person. An X server with no window manager activates
        nothing by itself, so the rig asks.

        A synthetic key has no keyboard layout behind it: '<' must arrive as '<', where a
        real one arrives as shift+',' and Qt works out the rest."""
        from PySide6 import QtGui, QtTest, QtWidgets
        if not self.active():
            self.m.activateWindow()
            if not self.wait_for(self.active, 10):          # a slow shared VM (GitHub's Mac) took over 3 s once, and lost the key
                print(f"  (the window is not active after 10 s: the key {k!r} may not reach it)")
        combo = QtGui.QKeySequence(("Ctrl+" if ctrl else "") + ("Shift+" if shift else "") + ("Space" if k == " " else k))[0]
        QtTest.QTest.keyClick(QtWidgets.QApplication.focusWidget() or self.m.view, combo.key(), combo.keyboardModifiers())
        self.settle()

    def to_px(self, xy):
        p = self.m.view.to_view(float(xy[0]), float(xy[1]))
        return np.array([p.x(), p.y()])

    def mouse(self, kind, px, button=None, step=0, widget=None, shift=False):
        from PySide6 import QtCore, QtGui, QtWidgets
        from PySide6.QtCore import Qt
        w = widget or self.m.view.viewport()
        pos = QtCore.QPointF(float(px[0]), float(px[1]))
        glob = QtCore.QPointF(w.mapToGlobal(pos.toPoint()))
        B = {None: Qt.MouseButton.NoButton, 1: Qt.MouseButton.LeftButton, 2: Qt.MouseButton.MiddleButton,
             3: Qt.MouseButton.RightButton}
        none = Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier
        if kind == "scroll":
            ev = QtGui.QWheelEvent(pos, glob, QtCore.QPoint(0, 0), QtCore.QPoint(0, 120 * step),
                                   Qt.MouseButton.NoButton, none, Qt.ScrollPhase.NoScrollPhase, False)
        elif kind == "move":
            ev = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, pos, glob, Qt.MouseButton.NoButton,
                                   B[self._held], none)
        else:
            press = kind == "press"
            self._held = button if press else None
            ev = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseButtonPress if press else QtCore.QEvent.Type.MouseButtonRelease,
                                   pos, glob, B[button], B[button] if press else Qt.MouseButton.NoButton, none)
        QtWidgets.QApplication.sendEvent(w, ev)
        self.settle()

    def outside_px(self):
        c, vp = self.m.clip, self.m.view.viewport()
        for xy in ((-6, c.H / 2), (c.W / 2, -6)):          # fitted, the frame leaves a margin on one axis
            px = self.to_px(xy)
            if 0 <= px[0] < vp.width() and 0 <= px[1] < vp.height():
                return px
        raise AssertionError("the frame fills the viewport; nowhere to click outside it")

    def status(self):
        return self.m.status.text()

    def drawn(self):
        return [item.xy for item in self.m.crosses]

    def shows(self, n):
        """The frame's pixels are what the view shows -- given a moment, on a slow machine, for the draw."""
        from PySide6 import QtGui
        want = self.m.clip.rgb(n).astype(np.uint8)

        def same():
            img = self.m.view.pix.pixmap().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB888)
            a = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())
            a = a[:, :3 * img.width()].reshape(img.height(), img.width(), 3)
            return a.shape == want.shape and np.array_equal(a, want)
        return same() or self.wait_for(same, 2)

    def view(self):
        return self.m.view.visible()

    def screen_rgb(self, xy):
        self.settle()
        img = self.m.view.viewport().grab().toImage()
        px = self.to_px(xy) * img.devicePixelRatio()
        c = img.pixelColor(int(px[0]), int(px[1]))
        return c.red(), c.green(), c.blue()

    def is_open(self):
        return self.m.isVisible()

    def close(self):
        self.m.unsaved_answer = lambda: "discard"
        self.m.close()
        self.settle()

    def own_checks(self):
        pass

    def after_save(self):
        auto, m = Path(f"{self.m.out}_autotrack.csv"), self.m
        check(auto.exists() and Path(f"{m.out}_autotrack_strip.png").exists(),
              "and the automatic track, with its strip")
        if auto.exists():
            head = [ln for ln in auto.read_text(encoding="utf-8").splitlines() if ln.startswith("#")]
            check(vf.read_track(auto) == {n: (round(x, 2), round(y, 2)) for n, (x, y) in m.link.track.items()},
                  "which reads back through the package's own reader", f"{len(m.link.track)} frames")
            check(any("source_candidates(size=" in ln and "marks: " in ln for ln in head) and any("hand mark" in ln for ln in head)
                  and any("disputed frames" in ln for ln in head),
                  "and says how it was made, how far it sits from the hand marks, and which frames are in dispute")
        d = self.m.saved_strip
        check(d is not None and d.isVisible(), "and the contact strip is put in front of whoever placed the marks")
        with contextlib.redirect_stdout(io.StringIO()):
            self.key("s")
        check(self.m.saved_strip.isVisible() and not d.isVisible(), "once: saving again replaces it")


def click(rig, xy=None, px=None, button=1):
    px = rig.to_px(xy) if px is None else np.asarray(px, float)
    rig.mouse("press", px, button=button)
    rig.mouse("release", px, button=button)
    return px


# ---------------------------------------------------------------- the checks both windows must pass
def drive_the_window(rig):
    print("\nthe window")
    m = rig.m
    check(m.n == m.clip.n0 and rig.shows(m.clip.n0), "opens on the first frame of the window", f"n={m.n}")
    check(f"frame {m.clip.n0} of {m.clip.n1}" in rig.status() and "marking: object" in rig.status(),
          "and says which frame and which class", repr(rig.status()[:40]))
    if rig.window == "qt":                        # the audit of 2026-09-26: what a modern desktop program does
        room = m.screen().availableGeometry()
        check(m.width() <= max(room.width(), m.minimumSizeHint().width()) and m.height() <= room.height(),
              "the window is no larger than the screen it opens on", f"{m.width()}x{m.height()} on {room.width()}x{room.height()}")
        check(m.dock.titleBarWidget() is not None, "the panel of steps is a panel, with no docked tool window's title bar")
        check(m.loupe.pixmap() is not None and not m.loupe.pixmap().isNull() and "mouse pointer" in m.cursor_label.text(),
              "before the mouse has been over the video, the close-up says what it is for, not an empty black square")
        check(m.note.parentWidget() is m.view and m.note.isHidden(), "a note for the person goes over the foot of the video; there is none yet")
        m.note.setText("a note, said once")
        rig.settle()
        check(m.note.isVisible() and m.note.y() + m.note.height() <= m.view.height() and m.note.text() == "a note, said once",
              "said, it shows there, at the foot", f"y {m.note.y()} h {m.note.height()} in {m.view.height()}")
        m.note.setText("")
        check(m.note.isHidden(), "and an empty note is no note")
    rig.own_checks()


def drive_stepping(rig):
    print("\nframes")
    m, key = rig.m, rig.key
    n0, n1 = m.clip.n0, m.clip.n1
    key(",")
    check(m.n == n0, "cannot step back past the start of the window")
    key(".")
    check(m.n == n0 + 1 and rig.shows(n0 + 1), "'.' is the next frame, and its pixels are on screen")
    key(">")
    check(m.n == n0 + 11 and rig.shows(n0 + 11), "'>' is ten on")
    key("<")
    key(",")
    check(m.n == n0 and rig.shows(n0), "'<' and ',' come back")
    key("right")
    key("right")
    key("left")
    check(m.n == n0 + 1, "the arrow keys step too")
    for _ in range(6):
        key(">")
    check(m.n == n1 and rig.shows(n1), "and cannot run off the end", f"n={m.n}")
    check(f"frame {n1} of {n1}" in rig.status(), "the status follows")


def drive_two_clicks(rig):
    """The point of the tool: two clicks on the object give its velocity."""
    print("\ntwo clicks")
    m = rig.m
    c, ms = m.clip, m.ms
    a, b = c.n0 + 7, c.n0 + 10
    m.goto(a)
    click(rig, c.truth(a))
    got = ms.marks.get("object", {}).get(a)
    check(got is not None and np.allclose(got, c.truth(a), atol=1e-6),
          "a click lands where it was aimed, through the view's transform", f"{got} for {c.truth(a)}")
    check(len(rig.drawn()) == 1 and np.allclose(rig.drawn()[0], c.truth(a), atol=1e-6),
          "and is drawn back at that position")
    m.goto(b)
    check(len(rig.drawn()) == 0, "a mark shows only on its own frame")
    click(rig, c.truth(b))
    v = ms.velocity()
    check(v is not None and np.allclose(v, c.V, atol=1e-6),
          "two clicks recover the velocity the source was built with",
          f"({v[0]:+.3f}, {v[1]:+.3f}) for ({c.V[0]:+.3f}, {c.V[1]:+.3f})" if v else "None")
    check(ms.seed() == (a, *ms.marks["object"][a]), "and the seed is the first of them")
    check("2 marks" in rig.status() and "pixels each frame" in rig.status(), "the status reports both")

    before = ms.count()
    click(rig, px=rig.outside_px())
    check(ms.count() == before, "a click outside the image places nothing")
    click(rig, c.truth(b), button=3)
    check(ms.count() == before, "nor does a right click")
    x, y = c.truth(b)
    click(rig, (x + 2.0, y - 1.0))
    check(ms.count() == before and np.allclose(ms.marks["object"][b], (x + 2.0, y - 1.0), atol=1e-6),
          "a second click on a frame moves the mark rather than adding one")
    click(rig, c.truth(b))


def drive_classes(rig):
    print("\nclasses")
    m = rig.m
    c, ms = m.clip, m.ms
    v, n = ms.velocity(), ms.count()
    rig.key("3")
    check(mark.CLASSES[m.cls] == "boresight" and "marking: boresight" in rig.status(),
          "'3' marks the boresight, and the status says so")
    click(rig, (c.W / 2, c.H / 2))
    check(ms.marks.get("boresight", {}).get(m.n) is not None and ms.count() == n + 1,
          "the click goes to that class")
    check(ms.velocity() == v, "and leaves the object's velocity alone")
    check(len(rig.drawn()) == 2, "both classes are drawn on the frame")
    for k in ("0", "7", "9"):
        rig.key(k)
    check(mark.CLASSES[m.cls] == "boresight", "digits with no class behind them are ignored")
    rig.key("backspace")
    check("boresight" not in ms.to_dict()["classes"] and ms.velocity() == v,
          "backspace deletes this class's mark on this frame, and only that")
    rig.key("1")
    check(mark.CLASSES[m.cls] == "object", "'1' is the object again")


def drive_zoom_and_pan(rig):
    print("\nzoom and pan")
    m, tol = rig.m, rig.px_tol
    c = m.clip
    home = rig.view()
    at = np.array([300.0, 200.0])

    px = rig.to_px(at)
    rig.mouse("scroll", px, step=1)
    span = rig.view()[1] - rig.view()[0]
    check(np.isclose(span, 0.8 * (home[1] - home[0])), "scrolling up zooms in", f"span x{span / (home[1] - home[0]):.2f}")
    check(np.allclose(rig.to_px(at), px, atol=tol), "about the cursor: the pixel under it stays under it",
          f"moved {np.abs(rig.to_px(at) - px).max():.2g} screen px")
    n, want = m.n, (c.truth(m.n)[0] + 1.5, c.truth(m.n)[1] + 1.5)
    click(rig, want)
    check(np.allclose(m.ms.marks["object"][n], want, atol=1e-6), "a click in a zoomed view still lands where it was aimed")
    click(rig, c.truth(n))

    # a drag in several motion events, as a real one arrives. The image has to
    # follow the cursor through all of them, not just the first
    before = m.ms.count()
    p0 = rig.to_px(at)
    rig.mouse("press", p0, button=2)
    for step in ((15, 10), (40, 25), (64, -32)):
        rig.mouse("move", p0 + step)
    moved = rig.to_px(at) - p0
    check(np.allclose(moved, (64, -32), atol=tol), "a middle-button drag carries the image with the cursor",
          f"moved ({moved[0]:+.1f}, {moved[1]:+.1f}) px for a drag of (+64.0, -32.0)")
    rig.mouse("release", p0 + (64, -32), button=2)
    held = rig.view()
    rig.mouse("move", p0)
    check(rig.view() == held, "and lets go on release")
    check(m.ms.count() == before, "a drag places no mark")

    rig.mouse("scroll", rig.to_px(at), step=-1)
    span = rig.view()[1] - rig.view()[0]
    check(np.isclose(span, home[1] - home[0]), "scrolling down zooms back out")
    rig.key("r")
    check(np.allclose(rig.view(), home, atol=1e-6), "'r' restores the view the window opened with",
          f"{tuple(round(float(v), 2) for v in rig.view())}")


def drive_pixels_are_where_the_coordinates_say(rig):
    """The half-pixel question, asked of the rendered window rather than of the code.

    The package's convention is numpy's: pixel [y, x] is centred on (x, y). A
    toolkit that puts pixel (0, 0) over [0, 1) instead is half a pixel out on
    every mark, in both axes, silently. The clip has one red pixel; enlarged,
    the red block on screen has to be centred on its coordinates."""
    print("\nthe convention: pixel centres at integers")
    x, y = rig.m.clip.RED
    for _ in range(12):
        rig.mouse("scroll", rig.to_px((x, y)), step=1)

    def red(dx, dy):
        r, g, b = rig.screen_rgb((x + dx, y + dy))
        return r > 200 and g < 60 and b < 60
    check(red(0, 0), f"the screen is red at ({x}, {y}), the red pixel's coordinates", f"{rig.screen_rgb((x, y))}")
    check(all(red(dx, dy) for dx in (-0.4, 0.4) for dy in (-0.4, 0.4)), "and out to 0.4 px either side of it, both ways")
    check(not any(red(dx, dy) for dx, dy in ((-0.6, 0), (0.6, 0), (0, -0.6), (0, 0.6))),
          "and not at 0.6 px: the block is centred on the integer, not hung from it")
    rig.key("r")


def drive_saving(rig, new_rig):
    print("\nsaving")
    from PIL import Image
    m = rig.m
    c, ms = m.clip, m.ms
    m.goto(c.n0 + 10)                            # wherever the sections above left it: the harness compares files
    rig.key("3")
    click(rig, (c.W / 2, c.H / 2))
    rig.key("1")
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        rig.key("s")
    j, t, p = (Path(f"{m.out}_marks.{e}") for e in ("json", "csv", "png"))
    check(j.exists() and t.exists() and p.exists(), "'s' writes the marks, the track CSV and the contact strip")
    rig.after_save()
    again = mark.MarkSet(ms.tag, ms.video, ms.fps, j)
    check(again.marks == ms.marks, "the JSON reads back as the same marks", f"{again.count()} marks")
    check(vf.read_track(t) == {n: (round(x, 2), round(y, 2)) for n, (x, y) in ms.track().items()},
          "the CSV reads back as the object track through the package's own reader")
    cell = 90 * 3
    check(Image.open(p).size == (ms.count() * cell, cell + 18),
          "the contact strip has a magnified cell for every mark", f"{Image.open(p).size}")
    check("link_track(" in said.getvalue() and f"seed={mark.seed_text(ms.seed())}" in said.getvalue(),
          "and the terminal says what to feed the linker")

    # --load: a saved file continues in a new window
    second = new_rig(again)
    second.m.goto(ms.frames()[0])
    check(len(second.drawn()) == 1 and np.allclose(second.drawn()[0], ms.marks["object"][ms.frames()[0]]),
          "a saved file reopens with its marks drawn")
    second.close()

    j.unlink()
    with contextlib.redirect_stdout(io.StringIO()):
        rig.key("q")
    check(j.exists(), "'q' saves")
    check(not rig.is_open(), "and closes the window")
    return json.loads(j.read_text(encoding="utf-8"))


def drive_every_key(rig):
    """The table against the window. The menus, Help -> Keys and --help are all made from
    actions.ACTIONS, so what is left to go wrong is the window: a row nothing is bound to,
    or a key that reaches the wrong row, or none -- two QActions given the same shortcut
    silently cancel each other."""
    print("\nthe table of actions")
    from mcdonald import actions
    m = rig.m
    rows = actions.for_window(rig.window)
    check(set(m._handlers) == {a.id for a in rows}, "the window has a handler for every row of the table, and no others",
          f"{len(rows)} rows; differing: {sorted(set(m._handlers) ^ {a.id for a in rows}) or 'none'}")
    real, ran, wrong = m._handlers, [], []
    m._handlers = {a.id: (lambda i=a.id: ran.append(i)) for a in rows}
    try:
        for a in rows:
            for k in a.keys:
                ran.clear()
                rig.key(k)
                if ran != [a.id]:
                    wrong.append(f"{k!r} ran {ran or 'nothing'}, not {a.id}")
    finally:
        m._handlers = real
    check(not wrong, f"each of its {sum(len(a.keys) for a in rows)} keys runs its own row, and only that",
          "; ".join(wrong[:4]))
    theirs = [a for a in actions.ACTIONS if a not in rows]
    if theirs:                                   # a key this window does not have must do nothing, not something else
        before = (m.n, m.cls, m.ms.count())
        for a in theirs:
            for k in a.keys:
                rig.key(k)
        check((m.n, m.cls, m.ms.count()) == before and rig.is_open(), "and the other window's keys do nothing here",
              f"{sum(len(a.keys) for a in theirs)} keys")


# ---------------------------------------------------------------- what only the Qt window has
def drive_the_menus(rig):
    """Someone who has only the window finds out what it does from its menus. There was no
    menu bar at all, and 'l', 'o', 'c', 't', '[' and ']' were in a docstring."""
    print("\nfinder: the menus")
    from mcdonald import actions
    from PySide6 import QtGui, QtWidgets
    m = rig.m

    def leaves(menu):
        for act in menu.actions():
            if act.menu() is not None:
                yield from leaves(act.menu())
            elif not act.isSeparator():
                yield act
    found = {act.text(): (top.text().replace("&", ""), act) for top in m.menuBar().actions() for act in leaves(top.menu())}
    rows = actions.for_window("qt")
    check(sorted(found) == sorted(a.text for a in rows), "every row of the table is in a menu, and nothing else is",
          f"{len(found)} entries under {', '.join(t.text().replace('&', '') for t in m.menuBar().actions())}")
    wrong = [a.text for a in rows if a.text in found and
             (found[a.text][0] != a.menu.split(">")[0] or found[a.text][1].shortcuts() != [QtGui.QKeySequence(k) for k in a.keys]
              or not found[a.text][1].statusTip())]
    check(not wrong, "under the menu the table names, showing its keys, with a line of help for the status bar",
          ", ".join(wrong))
    rig.key("3")
    check(m.acts["class_3"].isChecked() and not m.acts["class_1"].isChecked(), "the Mark menu ticks the class being marked")
    rig.key("1")

    n = m.n
    rig.key("F1")
    page = m.keys_page
    text = " ".join(page.findChild(QtWidgets.QTextBrowser).toPlainText().split())
    from mcdonald.mark_qt import native_keys                      # on a Mac the page says ⌘ and ⇧, as the menus do
    missing = [k for k, h, _ in actions.listing("qt") if any(" ".join(t.split()) not in text for t in (native_keys(k), h))]
    check(page.isVisible() and m.stack.currentWidget() is page and not missing,
          "F1 is Help -> Keys, a page over the video: every key and the mouse, with what each does",
          f"{len(actions.listing('qt'))} lines" + (f"; missing {missing[:3]}" if missing else ""))
    rig.key(".")
    check(m.n == n and not m.acts["next"].isEnabled() and m.acts["quit"].isEnabled(),
          "with a page in front the video's own keys are off (a key pressed on a page must not move the video behind it); "
          "quit, open and help stay", f"n {m.n} for {n}")
    rig.key("Escape")
    rig.settle(50)
    check(m.keys_page is None and m.stack.currentWidget() is m.split and not page.isVisible(), "Esc closes the page, and the video is back")
    rig.key(".")
    check(m.n == n + 1, "with its keys")
    rig.key(",")


# The trade's words the window must not use. Since 2026-11-07 the window follows sciencespeak (Jacob: "make /sciencespeak the
# new standard to replace /simplespeak"), whose reader knows "velocity" and "provisional": they came off this list then
TRADE_WORDS = (r"\bclips?\b", r"\bdetectors?\b", r"\bcandidates?\b", r"\bpx\b", r"\bfps\b", r"\bDN\b", r"\bextract", r"static masks?",
               r"\bpolarity\b", r"\bcase (report|folder|directory)\b", r"\bkinematics\b")


def drive_plain_words(rig):
    """What the window says is written for someone outside the field (Jacob, 2026-09-21): a
    video, not a clip; a spot the computer found, not a detector's candidate; pixels, not px.
    Text drifts back toward the trade's words one tooltip at a time, so the words are read
    off the live widgets -- the menus and their lines of help, every label, tip and
    placeholder, the two Help pages, the Find and Measure panels -- and the trade's are
    looked for. Two things are let through: the report's own headings, which Getting
    started quotes so that they can be found, and what a mark's record says (`how`, in the
    table's tips), which is the files' wording and not the window's."""
    print("\nfinder: plain words")
    import re
    from PySide6 import QtGui, QtWidgets
    from mcdonald import actions, find_qt, measure_qt, several_qt
    m = rig.m
    from mcdonald import known_qt, share_qt
    said, panels = [], [find_qt.FindPanel(m), measure_qt.MeasurePanel(m), several_qt.SeveralPanel(m), share_qt.ShareCard(m),
                        known_qt.KnownForm(ruler=lambda done: None), known_qt.KnownForm(ruler=lambda done: None, narrow=True)]
    m.show_keys()
    roots = [m.keys_page]
    m.show_preferences()
    roots.append(m.prefs_page)
    m.show_first_run()                                # the Help pages are pages of the window, one in front at a time
    roots += [m.first_run_page, m] + panels
    for root in roots:
        for w in [root] + root.findChildren(QtWidgets.QWidget):
            up, technical = w, False
            while up is not None and not technical:     # Measure's optional fields may use the trade's terms (Jacob, 2026-09-24)
                technical, up = up.objectName() == "technical", up.parentWidget()
            if technical:
                continue
            said += [w.windowTitle() if w.isWindow() else "", w.toolTip(), w.statusTip()]
            if isinstance(w, QtWidgets.QTextBrowser):
                said.append(w.toPlainText())
            elif not isinstance(w, (QtWidgets.QPlainTextEdit, QtWidgets.QAbstractSpinBox)):
                said += [getattr(w, name)() for name in ("text", "placeholderText", "title") if callable(getattr(w, name, None))]
            if isinstance(w, QtWidgets.QAbstractSpinBox):
                said += [w.prefix() if hasattr(w, "prefix") else "", w.suffix() if hasattr(w, "suffix") else ""]
        for act in root.findChildren(QtGui.QAction):
            said += [act.text(), act.statusTip(), act.toolTip()]
    said = [re.sub(r"<[^>]+>", " ", t) for t in said if t and t.strip()]
    if os.environ.get("MCDONALD_WORDS_OUT"):            # every piece of the window's text, for sciencespeak's checker
        Path(os.environ["MCDONALD_WORDS_OUT"]).write_text("\n\n".join(dict.fromkeys(said)) + "\n", encoding="utf-8")
    quoted = ("What this clip cannot decide",)
    found = sorted({(re.search(pat, t.replace(quoted[0], ""), re.I if pat != r"\bDN\b" else 0).group(0), t[:60]) for t in said for pat in TRADE_WORDS
                    if re.search(pat, t.replace(quoted[0], ""), re.I if pat != r"\bDN\b" else 0)})
    check(len(said) > 150 and not found, "nothing the window says uses the trade's words where plain ones will do",
          f"{len(said)} pieces of text; " + "; ".join(f"{w!r} in {t!r}" for w, t in found[:6]))
    # sciencespeak, the standard since 2026-11-07 (Jacob): the object, a feature, a spot or a member is named, never "a thing";
    # and no sentence runs past 40 words (each line of a piece of text read on its own: the keys page is a table)
    thing = sorted({m.group(0) for t in said for m in re.finditer(r"\b(?:the|a|this|that|one|single|bright|dark|wrong) things?\b", t, re.I)})
    long_ = sorted(((len(re.findall(r"[A-Za-z0-9][\w'’.-]*", x)), x) for t in said for line in t.splitlines()
                    for x in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"(])", line)), reverse=True)
    check(not thing and long_[0][0] <= 40,
          "and it names the object, a feature or a spot, never a thing, in sentences of 40 words or fewer (sciencespeak)",
          f"{thing[:4]}; the longest sentence {long_[0][0]} words: {long_[0][1][:90]!r}")
    words = " ".join(actions.first_run()[0][1].split())
    check(all(w in words for w in ("frames", "A mark is", "A track is", "To link is")),
          "and the four words it keeps -- frame, mark, track, link -- are said before they are used", words[:70])
    m.first_run_page.close()
    for d in panels:
        d.close()


CARDS = ("busy", "step", "auto", "report", "shared", "sound", "redact")   # the framed boxes of the right column, by objectName


def too_tall(window):
    """The right column's boxes that are taller than what they hold (Jacob, 2026-10-15: "Only make the box as tall
    as needed for the content. General design principle for mcDonald"), as "name height for need"."""
    from PySide6 import QtWidgets
    said = []
    for f in window.dock.findChildren(QtWidgets.QFrame):
        if f.objectName() in CARDS and f.isVisible():
            need = f.heightForWidth(f.width())        # what its wrapped lines take at its width
            need = max(need if need >= 0 else f.sizeHint().height(), f.minimumHeight())
            if f.height() > need + 1:
                said.append(f"{f.objectName()} {f.height()} for {need}")
    return said


def drive_boxes_fit(rig):
    """Every box in the right column is as tall as what it holds, and no taller -- with room to spare in the column,
    where a box that stretches shows it: the three steps of Advanced (until 2026-10-15 they shared the column's spare
    room with the space under them: 175 pixels for 120 each in a 1500-pixel window), and a wait's card beside them."""
    print("\nfinder: boxes as tall as what they hold")
    from mcdonald import mark_qt
    m = rig.m
    was = m.size()
    m.show_hand(False)
    m.set_advanced(True)
    m.resize(m.width(), 1500)                         # taller than the screen, under Xvfb: at 1150 the old column still fit them
    rig.settle(150)
    steps = [st.height() for st in m.steps]
    check(not too_tall(m) and all(st.isVisible() for st in m.steps),
          "Advanced: the three steps, with the column taller than they need, are each only as tall as what they hold",
          f"column {m.dock.height()}, steps {steps}; " + "; ".join(too_tall(m)))
    box = mark_qt.BusyCard(m, "Downloading PR113", "Downloading PR113 (52 MB) from DVIDS. This is done once.", 1000, command="mark")
    mark_qt.show_busy(m, box)
    rig.settle(150)
    check(box.isVisible() and not too_tall(m), "and a wait's card over them too", "; ".join(too_tall(m)))
    check(box.command.isVisible() and box.command.text() == "mark" and box.command.y() <= box.bar.y() + box.bar.height() // 2
          <= box.command.y() + box.command.height() and box.command.x() + box.command.width() <= box.bar.x(),
          "with its command in an oval to the left of its bar, on the bar's line", f"{box.command.geometry()} {box.bar.geometry()}")
    box.finish("Downloaded PR113", "done")
    check(not box.command.isVisible() and not box.bar.isVisible(), "and once it is done the oval goes with the bar")
    box.close()
    m.show_hand(True)
    rig.settle(150)
    check(m.table.height() > 150, "opened, Mark the object by hand: its table of marks still takes the room", f"{m.table.height()}")
    m.show_hand(False)
    m.resize(was)
    rig.settle()


def drive_modes(rig):
    """Advanced Mode and Auto Mode (Jacob, 2026-10-21: "clicking an "Advanced Mode" (renamed) button replaces the "Measure
    the object" box with the three Find/Follow/Measure boxes; the "Advanced Mode" button then gets replaced by a "Auto
    Mode" button, which when pressed reverts back to the default"): the steps where the card was, and back. The three step
    cards alike: Find's had its number half way across (an empty row of buttons could not grow). The card's three lights,
    a third of its width each."""
    print("\nfinder: Advanced Mode and Auto Mode")
    m = rig.m
    was = m.advanced
    m.set_advanced(False)
    rig.settle(50)
    top = m.side.layout().contentsMargins().top()
    card, b = m.auto_card, m.mode_button
    check(card.isVisible() and m.steps_box.isHidden() and card.y() == top and b.isVisible() and b.text() == "Advanced Mode"
          and b.y() > card.y() + card.height(),
          "Auto Mode: the card at the top of the column, the steps hidden, and Advanced Mode under it", f"{card.y()} {b.text()!r}")
    lights = card.lights
    middles = [(bd.x() + lb.x() + lb.width()) / 2 for bd, lb in zip(lights.badges, lights.labels)]      # of number and word
    thirds = [lights.width() * (2 * i + 1) / 6 for i in range(3)]
    check(all(abs(a - t) <= 3 for a, t in zip(middles, thirds)),
          "its three lights share the card's width, each in the middle of its third (Jacob, 2026-10-21)",
          f"{[round(a) for a in middles]} for {[round(t) for t in thirds]}")
    b.click()
    rig.settle(50)
    check(m.advanced and card.isHidden() and m.steps_box.isVisible() and m.steps_box.y() == top and b.text() == "Auto Mode"
          and m.acts["advanced"].isChecked(),
          "pressed, the three steps take the card's place, and the button says Auto Mode", f"{m.steps_box.y()} {b.text()!r}")
    xs = [(st.badge.x(), st.title.x()) for st in m.steps]
    check(len(set(xs)) == 1 and xs[0][1] - xs[0][0] < 60,
          "the three step cards alike: number and title in the same places in each, Find's too", str(xs))
    b.click()
    rig.settle(50)
    check(not m.advanced and card.isVisible() and m.steps_box.isHidden() and b.text() == "Advanced Mode"
          and not m.acts["advanced"].isChecked(), "and Auto Mode puts the card back")
    # Jacob, 2026-10-22: "Auto Mode should be enabled by default, the user should have to click to get Advanced Mode"
    from PySide6 import QtCore
    from mcdonald import mark_qt
    here = lambda: m.ms.marks.get(mark_qt.CLASSES[m.cls], {}).get(m.n)
    before = here()
    m.view.pressed.emit(QtCore.QPointF(30.0, 30.0), False)
    rig.settle(20)
    check(not m.advanced and here() == before and "Advanced Mode" in m.note.text(),
          "in Auto Mode a click on the video is not a mark and does not turn Advanced Mode on; the note says how to",
          m.note.text()[:90])
    b.click()
    rig.settle(20)
    m.view.pressed.emit(QtCore.QPointF(30.0, 30.0), False)
    rig.settle(20)
    placed = here() == (30.0, 30.0)
    m.show_hand(False)
    b.click()
    m._hand_opened = False
    m.marks_changed()
    rig.settle(20)
    stays = not m.advanced and card.isVisible()
    b.click()
    rig.settle(20)
    check(placed and stays and m.advanced and m.hand.isVisible(),
          "in Advanced Mode it is; marks put by hand do not turn Advanced Mode on (a video opened with them stays in Auto "
          "Mode), and turning it on opens marking by hand where they are",
          f"placed {placed}, stayed in Auto {stays}, advanced {m.advanced}, hand open {m.hand.isVisible()}")
    m._undo.undo()
    mark_qt.settings().setValue("panel/advanced", True)      # what 0.3.6 and before remembered: the last window's mode
    fresh = mark_qt.QtMarker()
    check(not fresh.advanced and fresh.steps_box.isHidden() and not fresh.acts["advanced"].isChecked(),
          "a new window starts in Auto Mode, whatever the last one was in and whatever was remembered before")
    fresh._closing = True
    fresh.close()
    mark_qt.settings().remove("panel/advanced")
    m.set_advanced(was)
    rig.settle(20)


def drive_jewels(rig):
    """The jewels under a step's bar (Jacob, 2026-10-20: "show a row of round "jewels" beneath the progress bar to show how
    many steps (how many progress bars) are needed to proceed to the next step; each "jewel" should light up when the step
    is complete"), in place of the line under the bar that said what it was doing: lit for a bar that is over, a ring for
    the one under way, dark for those to come; a tooltip that names each in plain words; a row that fits the column."""
    print("\nfinder: the jewels under a step's bar")
    import re
    from mcdonald import mark_qt, measure_qt, stages
    m = rig.m
    j = mark_qt.Jewels()
    j.set(["one", "two", "three"], 1)
    check(j.lit() == ["done", "now", "todo"] and j.toolTip() == "two, 2 of 3",
          "one lit, one under way, one to come, and the tooltip names the one under way in a few words", j.toolTip())
    j.set(["one", "two", "three"], 7)
    check(j.lit() == ["done"] * 3 and j.toolTip() == "all 3 done", "a count past the end lights them all, and no more")
    words = list(measure_qt.STAGE_WORDS.values()) + list(mark_qt.PART_WORDS.values())
    found = [(pat, w) for w in words for pat in TRADE_WORDS if re.search(pat, w, re.I)]
    check(set(measure_qt.STAGE_WORDS) == set(stages.ORDER) and not found,
          "every step of the measuring has a name in plain words for its jewel, and none uses the trade's words", str(found[:3]))
    m.set_advanced(True)
    rig.settle(50)
    st = m.steps[2]
    plan = stages.planned()
    st.show_stage("busy", "step 6 of 13 · Layers — 3 of 9", command="layers",
                  jewels=([measure_qt.STAGE_WORDS[n] for n in plan], plan.index("layers")))
    rig.settle(50)
    j = st.jewels
    lo, hi = j.span()
    check(j.isVisible() and st.state.isHidden() and st.state.text() and j.y() >= st.busy.y() + st.busy.height()
          and j.x() == st.busy.x() and j.width() == st.busy.width() and abs(lo - (j.width() - hi)) <= 1
          and len(j.names) == len(plan) and not too_tall(m),
          "busy, the step's line is kept but not shown, and the jewels are under the bar, one for each step, in its middle "
          "(Jacob, 2026-10-21: \"Put the jewels centered beneath the progress bar\"), in a card no taller than what it holds",
          f"{j.geometry()} under {st.busy.geometry()}, drawn {lo:.0f}-{hi:.0f}; " + "; ".join(too_tall(m)))
    widths = []
    for word in ("look", "kinematics", "mark", "tracksheet", "run"):
        st.show_stage("busy", "", command=word, jewels=(j.names, j.done))
        rig.settle(10)
        widths.append((st.command.width(), st.busy.x(), st.busy.width()))
    from mcdonald.cli import COMMANDS
    fits = all(st.command.fontMetrics().horizontalAdvance(c) <= st.command.width() for c in COMMANDS)
    check(len(set(widths)) == 1 and fits, "the oval is as wide whichever command it names, so the bar beside it keeps its "
          "place and its width from one step to the next (Jacob, 2026-10-21: \"define fixed widths\"), and every command "
          "fits in it", str(widths))
    bar = st.busy
    bar.set_fraction(0.425)
    rig.settle(20)
    said = [bar.percent()]
    for f in (0.9999, 1.0, None):
        bar.set_fraction(f)
        said.append(bar.percent())
    check(bar.height() == st.command.height() and bar.height() >= 16 and abs(bar.y() - st.command.y()) <= 1
          and said == ["42%", "99%", "100%", ""] and not bar.grab().isNull(),
          "the bar is as tall as the oval beside it, on one line with it, and says how far it has got in its middle -- "
          "never 100% before it is all done, and nothing while that is not known (Jacob, 2026-10-20: \"make the progress "
          "bar fatter, with the completion percentage in the middle\")", f"{bar.height()} px for the oval's "
          f"{st.command.height()}; {said}")
    j.resize(60, j.height())                          # a column far too narrow for thirteen: they shrink, all of them drawn
    pm = j.grab()
    check(not pm.isNull() and j.minimumSizeHint().width() <= 64, "in a column too narrow for them all they shrink rather than "
          "push it wider", f"{j.minimumSizeHint()}")
    st.show_stage("done", "The report is ready.")
    rig.settle(50)
    check(j.isHidden() and st.state.isVisible() and st.state.text() == "The report is ready.",
          "done, the jewels go with the bar, and the step's line is back")
    m.say_steps()


def drive_the_finder(rig, new_rig):
    """Finding the object in a clip you have not seen: timeline, playback, undo,
    the detector, the overview. None of it may touch what a mark is."""
    from PySide6 import QtCore, QtTest
    from PySide6.QtCore import Qt
    m = rig.m
    c, ms = m.clip, m.ms

    print("\nfinder: getting about")
    tl = m.timeline
    rig.mouse("press", (tl.x_of(c.n0 + 25), tl.height() / 2), button=1, widget=tl)
    rig.mouse("release", (tl.x_of(c.n0 + 25), tl.height() / 2), button=1, widget=tl)
    check(m.n == c.n0 + 25 and rig.shows(c.n0 + 25), "a click on the timeline goes to that frame", f"n={m.n}")
    rig.key("home")
    check(m.n == c.n0, "home is the first frame")
    rig.key("end")
    check(m.n == c.n1, "end is the last")
    marked = ms.frames()
    rig.key("[")
    check(m.n == marked[-1], "'[' goes back to the nearest marked frame", f"n={m.n}, marks on {marked}")
    rig.key("[")
    rig.key("]")
    check(m.n == marked[-1], "and ']' forward again")
    rows = m.table.rowCount()
    check(rows == ms.count(), "the table lists every mark", f"{rows} rows")
    QtTest.QTest.mouseClick(m.table.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                            m.table.visualItemRect(m.table.item(0, 1)).center())
    check(m.n == marked[0], "and clicking a row goes to its frame")
    check(m.view.hasFocus() or not m.table.hasFocus(), "without taking the keyboard away from the frame")

    print("\nfinder: undo")
    m.goto(c.n0 + 20)
    before, clean_title = ms.to_dict(), m.windowTitle()
    click(rig, c.truth(m.n))
    check(" * — " in m.windowTitle() and m.windowTitle().endswith("— mcDonald"), "an unsaved mark shows in the title, which names the video "
          "first and the program after it", repr(m.windowTitle()))
    rig.key("z", ctrl=True)
    check(ms.to_dict() == before and m.windowTitle() == clean_title, "ctrl+z takes it back, and the title with it")
    rig.key("z", ctrl=True, shift=True)
    check(ms.marks["object"].get(m.n) is not None, "ctrl+shift+z puts it back")
    was = ms.marks["object"][m.n]
    click(rig, (was[0] + 3, was[1]))
    rig.key("z", ctrl=True)
    check(ms.marks["object"][m.n] == was, "undoing a move restores the old position, not an empty frame")
    rig.key("backspace")
    rig.key("z", ctrl=True)
    check(ms.marks["object"].get(m.n) == was, "and a deletion can be undone")
    rig.key("backspace")
    check(ms.to_dict() == before, "the marks are back where this section found them")

    print("\nfinder: the loupe")
    rig.mouse("move", rig.to_px(c.RED))
    check(not m.loupe.pixmap().isNull(), "the loupe shows what is under the cursor")
    check(f"x {c.RED[0]:.1f}   y {c.RED[1]:.1f}" in m.cursor_label.text() and "brightness 85 of 255" in m.cursor_label.text(),
          "with its coordinates and its value", repr(m.cursor_label.text()))

    print("\nfinder: playback runs on a clock")
    fps = float(m.fps)
    check(m.fps == Fraction(30000, 1001), "fps is the exact rational", str(m.fps))
    m.goto(c.n0)
    t0 = time.perf_counter()
    rig.key(" ")
    rig.settle(450)
    rig.key(" ")
    due = (time.perf_counter() - t0) * fps
    check(abs((m.n - c.n0) - due) <= 2.5, "in 0.45 s at 1x it advances 0.45 s of frames",
          f"{m.n - c.n0} frames for {due:.1f} due")
    check(m.n - c.n0 == m.shown + m.skipped, "every frame it passed is accounted for, shown or skipped",
          f"{m.shown} shown + {m.skipped} skipped")
    m.goto(c.n0)
    rig.key("-")
    rig.key("-")
    t0 = time.perf_counter()
    rig.key(" ")
    rig.settle(450)
    rig.key(" ")
    due = (time.perf_counter() - t0) * fps / 4
    check(m.speed() == Fraction(1, 4) and abs((m.n - c.n0) - due) <= 1.5, "and a quarter of that at 1/4x",
          f"{m.n - c.n0} frames for {due:.1f} due")
    rig.key("=")
    rig.key("=")
    from PySide6 import QtCore
    m.goto(c.n1 - 3)
    xs = set()
    for n in (c.n0, c.n0 + 1, c.n0 + 8, c.n0 + 10, c.n1 - 11, c.n1):
        m.goto(n)
        rig.settle(30)
        xs.add((m.time_label.width(), m.play_button.mapTo(m, QtCore.QPoint(0, 0)).x()))
    m.goto(c.n1 - 3)
    check(len(xs) == 1, "the time and the buttons beside it stay where they are as the frames go by (they jittered: "
                        "Jacob, PR23)", str(sorted(xs)))
    rig.key(" ")
    check(rig.wait_for(lambda: not m._playing, 3) and m.n == c.n1, "it stops on the last frame")
    m.goto(c.n0)
    check(rig.wait_for(lambda: set(range(c.n0 + 1, c.n0 + 9)) <= set(m.store.cached()), 5),
          "and the frames ahead of the cursor are decoded before they are asked for")

    print("\nfinder: the detector")
    n = c.n0 + 12
    m.goto(n)
    rig.key("c")
    got = rig.wait_for(lambda: bool(m.rings), 60)
    check(got, "'c' shows the detector's candidates, computed off the GUI thread", m.note.text()[:60])
    if got:
        best = m.rings[0]
        d = np.hypot(best.xy[0] - c.truth(n)[0], best.xy[1] - c.truth(n)[1])
        check(d < 0.5, "the strongest is the planted source, to half a pixel", f"{d:.2f} px off")
    check(ms.to_dict() == before, "and showing them marks nothing: which one is the object is the analyst's to say")
    rig.key("c")
    check(not m.rings, "'c' again hides them")

    print("\nfinder: the link, from the marks to an automatic track")
    first, second = ms.frames()[0], ms.frames()[-1]
    everywhere = list(range(c.n0, c.n1 + 1))
    m.auto_box.setChecked(True)
    m.size_box.setValue(31)                      # wrong on purpose: auto has to put it right
    m.goto(first + 5)
    check(m.box is None and m.link is None, "before a link there is no track to draw")
    rig.key("l")
    check(m.linking() and m.link_button.text() == "Stop following", "'l' starts linking, off the GUI thread, and the step's button stops it")
    done = rig.wait_for(lambda: not m.linking() and m.link is not None and m.link.done, 120)
    check(done, "and it finishes", m.link_label.text()[:90] if m.link else "")
    if done:
        L = m.link
        check(L.size is not None and L.size < 31 and m.size_box.value() == int(L.size) and m.dark_box.isChecked() == L.dark,
              "the detector's scale came from the marks, and the controls show the choice", f"{L.size:g} px, dark={L.dark}")
        check(sorted(L.track) == everywhere, "linked back from the first mark to the start, and on from the last to the end",
              f"{len(L.track)} frames, {min(L.track)}–{max(L.track)}; the marks are on {first} and {second}")
        err = max(np.hypot(x - c.truth(n)[0], y - c.truth(n)[1]) for n, (x, y) in L.track.items())
        check(err < 0.5, "on the object in every one of them", f"worst {err:.2f} px")
        check(set(L.residuals) == {first, second} and L.worst() < 0.5 and L.arrivals[second] < 0.5,
              "held against both hand marks, and the link from the first arrives on the second", f"worst {L.worst():.2f} px")
        check(not L.disputed() and all(L.source[n] == "both" for n in range(first, second + 1)),
              "between them the forward and backward links agree on every frame")
        m.goto(first + 5)
        check(m.box is not None and np.allclose(m.box.xy, L.track[first + 5]) and not m.box.disputed,
              "the window draws the track's position on the frame")
        check(m.timeline.linked == sorted(L.track) and m.timeline.disputed == [], "the timeline shows which frames are linked")
        check(ms.to_dict() == before, "none of which has touched the hand marks")
        shown = rig.wait_for(lambda: m.track_strip is not None and m.track_strip.isVisible(), 20)
        check(shown, "the track strip is put in front of whoever made the marks")
        if shown:
            strip = m.track_strip.strip
            rig.mouse("press", (strip.tile * 2.5, 20), button=1, widget=strip)
            check(m.n == strip.frames[2], "and a click on a tile goes to its frame", f"n={m.n}")
            m.track_strip.close()
        here = ms.marks["object"][second]
        m.goto(second)
        click(rig, (here[0] + 4, here[1]))
        check("marks have changed" in m.link_label.text(), "moving a mark says the link is now out of date")
        rig.key("z", ctrl=True)
        check("marks have changed" not in m.link_label.text() and ms.to_dict() == before, "and undoing it takes that back")

        ran = len(m._link_cache)
        t0 = time.perf_counter()
        rig.key("l")
        again = rig.wait_for(lambda: not m.linking() and m.link is not None and m.link.done, 60)
        check(again and len(m._link_cache) == ran and m.link.track == L.track,
              "linking again runs the detector on nothing it has already seen, and gives the same track",
              f"{time.perf_counter() - t0:.1f} s, {ran} frames kept")
        rig.wait_for(lambda: m.track_strip is not None and m.track_strip.isVisible(), 20)
        m.track_strip.close()

        m._link_cache.clear()                        # so that there is something to interrupt
        rig.key("l")
        rig.wait_for(lambda: m.link is not None and m.link.stage == "linking" and m.linking(), 60)
        rig.key("l")
        check(rig.wait_for(lambda: not m.linking(), 30) and m.link.done and m.link.stopped and "stopped" in m.link.say,
              "'l' while linking stops it, and it says so", m.link.say[-40:])

        print("\nfinder: two objects")
        a2, b2 = c.n0 + 3, c.n0 + 30
        rig.key("2")
        for n in (a2, b2):
            m.goto(n)
            click(rig, c.truth2(n))
        rig.key("l")                                 # at once, while the last link's thread may still be finishing
        both = rig.wait_for(lambda: not m.linking() and set(m.links) == {0, 1} and all(k.done for k in m.links.values()), 120)
        check(both, "'l' links the object and object #2 in one go", m.link_label.text()[:70])
        if both:
            L2 = m.links[1]
            err2 = max(np.hypot(x - c.truth2(n)[0], y - c.truth2(n)[1]) for n, (x, y) in L2.track.items())
            check(sorted(L2.track) == everywhere and err2 < 0.5, "object #2's track is on the second source, in every frame",
                  f"worst {err2:.2f} px")
            check(sorted(m.links[0].track) == everywhere and m.link is L2, "the object's is whole again, and the window follows the class in hand")
            m.goto(a2 + 1)
            check(set(m.boxes) == {0, 1} and m.boxes[1].label == "2" and m.boxes[0].label == "",
                  "both are boxed on the frame, and the second says which it is")
            shown = rig.wait_for(lambda: m.track_strip is not None and m.track_strip.isVisible()
                                 and set(m.track_strip.strips) == {0, 1}, 20)
            check(shown, "and each has its strip",
                  "" if shown else f"strip shown: {m.track_strip is not None and m.track_strip.isVisible()}, "
                                   f"strips of {sorted(m.track_strip.strips) if m.track_strip is not None else None}")
            if shown:
                m.track_strip.close()
            with contextlib.redirect_stdout(io.StringIO()):
                rig.key("s")
            auto2 = Path(f"{m.out}_autotrack_object2.csv")
            check(auto2.exists() and vf.read_track(auto2) == {n: (round(x, 2), round(y, 2)) for n, (x, y) in L2.track.items()},
                  "saving writes object #2's track beside the object's")
            m.saved_strip.close()

        print("\nfinder: a disputed frame")
        from mcdonald import autolink
        real = m.links[0]
        n = first + 2
        m.goto(n)
        rig.key("1")
        m._on_link(0, autolink.Link("done", "a link with one frame in dispute", track=dict(real.track),
                                    source={**real.source, n: "disputed"}, marks=dict(real.marks), done=True))
        check(m.box.disputed and m.timeline.disputed == [n], "is drawn as one, on the frame and on the timeline")
        m._on_link(0, real)
        check(not m.box.disputed and m.timeline.disputed == [], "and only while it is")

        print("\nfinder: a follow that finds nothing, from marks Find itself called a line")
        # Jacob on PR43, 2026-09-27: a thing moving 20 px a frame is drawn out along its path; Find sees it by
        # its motion, the follower's spot detector has nothing spot-like to hold, and the person was sent to redo a mark
        from mcdonald import mark
        was = m.ms
        m.ms = mark.MarkSet(was.tag, was.video, was.fps)
        how = ("proposed: 1 of 2 things found moving against the background in frames 1–88 (bright, about 7 pixels wide; "
               "frames 57–74 (seen in 16); moves 17 pixels each frame against the background; more like an edge or a line "
               "than a spot; nothing else moves the same way); accepted at the window by a person looking at its strip")
        m.ms.add("object", c.n0 + 3, 100.0, 100.0, how=how)
        m.ms.add("object", c.n0 + 9, 220.0, 170.0, how=how)
        m._on_link(0, autolink.Link("done", "No spot size from 5 to 71 pixels puts a spot within 6 pixels of the marks. Nothing was linked.", done=True))
        check(m._link_said[0].startswith("What Find found is drawn out into a line, not a spot") and "Nothing was linked" in m._link_said[0],
              "the window says first that the thing is a line the follower cannot hold, then what the follower said", m._link_said[0][:80])
        m.ms.add("object", c.n0 + 5, 150.0, 130.0)                        # one hand mark among them: the person's own, not Find's
        m._on_link(0, autolink.Link("done", "Nothing was linked.", done=True))
        check(m._link_said[0] == "Nothing was linked.", "with a hand mark among them, only what the follower said")
        m.ms = was
        m._on_link(0, real)

        print("\nfinder: snapping, which has to own up")
        n = c.n0 + 16
        m.goto(n)
        x, y = c.truth(n)
        p = rig.to_px((x + 3.0, y - 2.0))
        rig.mouse("press", p, button=1, shift=True)
        rig.mouse("release", p, button=1, shift=True)
        snapped = rig.wait_for(lambda: n in ms.marks["object"], 30)
        check(snapped, "shift+click asks the detector, then places the mark")
        if snapped:
            d = np.hypot(ms.marks["object"][n][0] - x, ms.marks["object"][n][1] - y)
            check(d < 0.3, "on the detector's centroid, not under the cursor", f"{d:.2f} px from the source; the click was 3.6 px off")
            how = ms.how_of("object", n) or ""
            check("snapped to" in how and "3.6 px from a click" in how and n not in ms.by_hand(),
                  "the mark says it was snapped, and from where; it is not counted as a hand mark", how[:60])
            row = [r for r in range(m.table.rowCount()) if m.table.item(r, 1).text() == str(n) and m.table.item(r, 0).text() == "object"]
            check(bool(row) and m.table.item(row[0], 4).text() == "snapped", "and the table shows it")
            rig.key("right", ctrl=True)
            check(ms.how_of("object", n) is None, "nudge it and it is a hand's again")
            rig.key("z", ctrl=True)
            check("snapped to" in (ms.how_of("object", n) or ""), "undo gives it back as it was, provenance and all")
            rig.key("z", ctrl=True)
        sky = rig.to_px((320.0, 40.0))
        rig.mouse("press", sky, button=1, shift=True)
        rig.mouse("release", sky, button=1, shift=True)
        rig.settle(100)
        check(n not in ms.marks["object"] and "No mark was placed" in m.note.text(),
              "shift+click with no candidate near places nothing, and says so", m.note.text()[:60])

        print("\nfinder: nudging")
        m.goto(second)
        was = ms.marks["object"][second]
        for _ in range(3):
            rig.key("right", ctrl=True)
        for _ in range(2):
            rig.key("down", ctrl=True, shift=True)
        now = ms.marks["object"][second]
        check(np.allclose(now, (was[0] + 3.0, was[1] + 0.2)), "ctrl+arrows move the mark a pixel, ctrl+shift a tenth",
              f"({now[0] - was[0]:+.2f}, {now[1] - was[1]:+.2f})")
        rig.key("z", ctrl=True)
        check(ms.marks["object"][second] == was, "and the whole run of nudges is one step to undo")

        print("\nfinder: scrubbing")
        calls = []
        goto = m.goto
        m.goto = lambda n: (calls.append(n), goto(n))[1]
        for n in range(c.n0 + 2, c.n0 + 14):
            m.timeline.scrubbed.emit(n)
        rig.settle(50)
        m.goto = goto
        check(calls == [c.n0 + 13] and m.n == c.n0 + 13, "a dozen requests in one breath decode one frame: the newest",
              f"went to {calls}")

        # leave it as the save below expects: no object #2, and the object linked to the end
        rig.key("2")
        for n in (a2, b2):
            m.goto(n)
            rig.key("backspace")
        rig.key("1")
        rig.key("l")
        tidy = rig.wait_for(lambda: not m.linking() and set(m.links) == {0} and m.links[0].done, 120)
        check(tidy and "object2" not in ms.to_dict()["classes"] and ms.to_dict() == before,
              "with object #2's marks deleted, linking again drops its track; the object's marks are as they were")
        rig.wait_for(lambda: m.track_strip is not None and m.track_strip.isVisible(), 20)
        m.track_strip.close()

    print("\nfinder: the overview")
    rig.key("o")
    ov = m.overview
    check(ov.isVisible() and ov.frames[0] == c.n0 and ov.frames[-1] == c.n1,
          "'o' opens tiles from the first frame to the last", f"{len(ov.frames)} tiles")
    check(rig.wait_for(lambda: ov.filled >= len(ov.frames), 20), "every tile gets its picture")
    target = ov.frames[len(ov.frames) // 2]
    item = ov.list.item(ov.frames.index(target))
    ov.list.scrollToItem(item)
    rig.settle(50)
    QtTest.QTest.mouseClick(ov.list.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                            ov.list.visualItemRect(item).center())
    rig.settle(50)
    check(m.n == target and not ov.isVisible(), "clicking a tile goes to its frame and puts the overview away",
          f"n={m.n} for {target}")

    print("\nfinder: closing with unsaved marks")
    other = new_rig(mark.MarkSet("unsaved", ms.video, ms.fps))
    w = other.m
    click(other, c.truth(w.n))
    asked = []
    w.unsaved_answer = lambda: asked.append(1) or "cancel"
    w.close()
    other.settle()
    check(asked and w.isVisible(), "the window asks first, and 'cancel' keeps it open")
    w.unsaved_answer = lambda: "discard"
    w.close()
    other.settle()
    check(not w.isVisible() and not Path(f"{w.out}_marks.json").exists(), "'discard' closes it and writes nothing")
    check(not Path(w._tmp.name).exists(), "and leaves nothing behind in the temporary directory")


def drive_extraction(td):
    """`mcdonald mark` on a clip it has not seen extracts the frames first. That is
    a minute on a long clip, so it happens behind a progress bar with a way out."""
    print("\nfinder: extracting, where the person can see it")
    from mcdonald import mark_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    video = Path(td) / "drawn.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30000/1001",
                    "-frames:v", "90", "-pix_fmt", "yuv420p", str(video)], check=True)
    clip = vf.Clip(video, f"{td}/frames", extract=False)
    seen = []
    got = mark_qt.extract_with_progress(clip, watch=lambda box: (seen.append(box.value()), box.cancel()))
    check(got is False and not clip.extracted(), "Cancel stops ffmpeg, and the window is told it has no frames",
          f"{clip.n_extracted()} of 90 written before it stopped")
    seen.clear()
    got = mark_qt.extract_with_progress(clip, watch=lambda box: seen.append((box.value(), box.maximum())))
    check(got is True and clip.extracted() and clip.n_extracted() == 90, "left alone it runs to the end", f"{clip.n_extracted()} frames")
    check(bool(seen) and all(total == 90 for _, total in seen) and [v for v, _ in seen] == sorted(v for v, _ in seen),
          "with the bar counting frames as ffmpeg writes them", f"{len(seen)} updates, last at {seen[-1][0] if seen else None}")
    check(mark_qt.extract_with_progress(clip, watch=lambda box: seen.append("again")) is True and "again" not in seen,
          "and a clip already extracted opens without asking")


def drive_the_player(d, truth):
    """The range chooser is a player, because someone who has not seen the clip cannot name
    frame numbers: they have to watch it, go back, and step round the place. `truth` is the
    same clip extracted, which is what says that the frame on the screen is the frame the
    label says it is."""
    from fractions import Fraction
    from PySide6 import QtCore, QtGui, QtTest
    from PySide6.QtCore import Qt

    def on_screen():
        img = d.preview.pixmap().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB888)
        a = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())
        a = a[:, :3 * img.width()].reshape(img.height(), img.width(), 3).astype(np.float32)
        err = {n: float(np.abs(truth.rgb(n) - a).mean()) for n in truth.frames()}
        return min(err, key=err.get)

    def key(k, shift=False):
        if d.window().isActiveWindow() is False:
            d.activateWindow()
            QtTest_wait(d.isActiveWindow, 3)
        mod = Qt.KeyboardModifier.ShiftModifier if shift else Qt.KeyboardModifier.NoModifier
        QtTest.QTest.keyClick(QtWidgets.QApplication.focusWidget() or d, k, mod)

    from PySide6 import QtWidgets
    B = QtWidgets.QDialogButtonBox.StandardButton
    check(all(d.buttons.button(b).icon().isNull() for b in (B.Open, B.Cancel))
          and not QtWidgets.QApplication.style().styleHint(QtWidgets.QStyle.StyleHint.SH_DialogButtonBox_ButtonsHaveIcons),
          "its Open and Cancel carry no icons from the desktop theme, and no dialog's buttons will: the window's own style says so")
    check(QtTest_wait(lambda: d.shown == 1, 10) and on_screen() == 1 and "frame 1 of 90" in d.where.text(),
          "it opens on the first frame, and says which frame is on the screen", repr(d.where.text()))
    from PySide6 import QtCore
    x1 = d.buttons_by_id["play"].mapTo(d, QtCore.QPoint(0, 0)).x()
    d.goto(44)
    check(QtTest_wait(lambda: d.shown == 44, 10) and on_screen() == 44, "a place on the bar is gone to, and the picture is that frame's")
    check(d.buttons_by_id["play"].mapTo(d, QtCore.QPoint(0, 0)).x() == x1,
          "and the buttons stay where they were as the frame number grows a digit", f"{x1}")
    d.buttons_by_id["end"].click()
    check(d.chosen() == (20, 44) and d.bar.part == (20, 44), "'End here' ends the part at the frame on the screen, and the bar shows the part")
    key(Qt.Key.Key_Right)
    check(QtTest_wait(lambda: d.shown == 45, 5) and on_screen() == 45, "the right arrow steps one frame on")
    key(Qt.Key.Key_Left, shift=True)
    check(QtTest_wait(lambda: d.shown == 35, 5) and on_screen() == 35, "shift and the left arrow step ten frames back")
    key(Qt.Key.Key_BracketLeft)
    check(d.chosen() == (35, 44), "[ starts the part at the frame on the screen")
    seen = []
    d.frame_arrived.connect(lambda _n: seen.append(d.shown))
    t0 = time.monotonic()
    key(Qt.Key.Key_Space)
    check(d.playing() == 1 and d.buttons_by_id["play"].text() == "⏸", "space plays")
    QtTest_wait(lambda: d.shown >= 65, 10)
    took, first = time.monotonic() - t0, d.shown
    key(Qt.Key.Key_Space)
    check(not d.playing() and 0.7 < took < 2.5 and on_screen() == d.shown,
          "at the clip's own speed, and space stops it on a frame that is the one it says", f"35 to {first} in {took:.2f} s")
    here = d.shown
    key(Qt.Key.Key_Space, shift=True)
    QtTest_wait(lambda: d.shown <= here - 20, 10)
    key(Qt.Key.Key_Space, shift=True)
    check(not d.playing() and d.shown <= here - 20 and on_screen() == d.shown, "shift and space play it backward", f"{here} to {d.shown}")
    d.first.setValue(20)
    d.last.setValue(40)
    key(Qt.Key.Key_P)
    check(d.playing() == 1, "p plays the part that was chosen")
    QtTest_wait(lambda: not d.playing(), 10)
    check(d.shown == 40 and on_screen() == 40, "from its first frame to its last, and stops there", f"stopped on {d.shown}")
    key(Qt.Key.Key_Equal)
    check(d.speed() == 2 and "2×" in d.speed_label.currentText(), "= plays faster, and the speed menu says so", repr(d.speed_label.currentText()))
    key(Qt.Key.Key_Minus)
    d.speed_box.activated.emit(1)
    check(d.speed() == Fraction(1, 4), "and the menu sets it", str(d.speed()))
    d.speed_box.activated.emit(3)
    d.bar.resize(900, d.bar.height())
    x0, x1 = d.bar.x_of(d.chosen()[0]), d.bar.x_of(d.chosen()[1])
    QtTest.QTest.mousePress(d.bar, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(int(x0), 10))
    QtTest.QTest.mouseMove(d.bar, QtCore.QPoint(int(d.bar.x_of(25)), 10))
    QtTest.QTest.mouseRelease(d.bar, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(int(d.bar.x_of(25)), 10))
    check(d.chosen()[0] == 25 and d.first.value() == 25 and d.n == 25, "the part's start is a handle on the bar: dragged, the part "
          "and the picture follow it", f"{d.chosen()}, frame {d.n}")
    QtTest.QTest.mousePress(d.bar, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(int(d.bar.x_of(d.chosen()[1])), 10))
    QtTest.QTest.mouseMove(d.bar, QtCore.QPoint(int(d.bar.x_of(10)), 10))
    QtTest.QTest.mouseRelease(d.bar, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(int(d.bar.x_of(10)), 10))
    check(d.chosen() == (25, 25), "and the end cannot be dragged past the start", str(d.chosen()))
    d.first.setValue(20)
    d.last.setValue(40)
    tips = {k: b.toolTip() for k, b in d.buttons_by_id.items()}
    check(all("(" in t for t in tips.values()) and "space" in tips["play"] and "[" in tips["start"],
          "there is no menu here, so every button's tip names its key", tips["play"])
    shortcuts = next(b for b in d.findChildren(QtWidgets.QToolButton) if b.text() == "Shortcuts")
    check(all(k in d.keys_table for k in ("space", "shift", "Home", "[ and ]")) and tip_breaks(shortcuts.toolTip()) is None
          and "<table" not in shortcuts.toolTip() and "keys" in shortcuts.toolTip(),
          "and Shortcuts, pressed, lists the keys that have no button; its own tooltip is one short sentence, not the list",
          shortcuts.toolTip())
    d.last.setValue(44)


def drive_getting_in(td):
    """Someone with no terminal: no argument to name the clip with, no --n0/--n1, no --out,
    no --load, and nowhere for an error to be printed. mark_qt.open_session is the way in
    for them and for `mcdonald mark` alike. The dialogs that would wait for a person are
    replaced here by their answers; what they lead to is not."""
    print("\nfinder: getting in with no terminal")
    from PySide6 import QtGui, QtTest, QtWidgets
    from mcdonald import mark_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    video, cases = Path(td) / "drawn.mp4", Path(td) / "cases"
    said, asked = [], []
    keep = mark_qt.complain, mark_qt.choose_range, mark_qt.confirm
    mark_qt.complain = lambda parent, text: said.append(text)

    # which part, and what it costs
    clip = vf.Clip(video, f"{td}/frames2", extract=False)
    d = mark_qt.RangeChooser(clip)
    d.show()
    check(d.chosen() == (1, 90) and "Needs about" in d.cost.text() and "free" in d.cost.text()
          and "90 of 90 frames still have to be saved" in d.cost.toolTip() and clip.dir.name in d.cost.toolTip()
          and tip_breaks(d.cost.toolTip()) is None,
          "the range chooser opens on the whole clip and says in a few words what extracting it costs; its tip says where",
          repr(d.cost.text()))
    d.first.setValue(30)
    d.last.setValue(50)
    check("21 of 21 frames" in d.cost.toolTip() and "21 frames" in d.span.text() and "0:00.97" in d.span.text(),
          "a shorter range costs less, and is given in time as well as frames", repr(d.span.text()))
    d.last.setValue(20)
    check(d.chosen() == (20, 20), "the end cannot come before the start: the other follows the one that moved")
    got = QtTest_wait(lambda: d.preview.pixmap() is not None and not d.preview.pixmap().isNull(), 15)
    check(got and clip.n_extracted() == 0, "there is a picture to find the place by, from ffmpeg, without extracting anything",
          f"{clip.n_extracted()} frames extracted")
    drive_the_player(d, vf.Clip(video, f"{td}/frames"))
    real = clip.cost
    clip.cost = lambda a=None, b=None: {**real(a, b), "bytes": 10 ** 15}
    d.first.setValue(21)
    ok = d.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Open)
    check(not ok.isEnabled() and d.cost.text().startswith("Too large") and "Choose a shorter segment" in d.cost.text()
          and "frames still have to be saved" in d.cost.toolTip(),
          "a range that will not fit cannot be opened, and says why", repr(d.cost.text()))
    d.close()
    clip.cost = real

    # the dialogs that wait for an answer, answered as a person would -- no test drove them until 2026-09-23
    from PySide6 import QtCore
    answers, handled = [], []

    def poll():
        m = QtWidgets.QApplication.activeModalWidget()
        if m is not None and m.isVisible() and (not handled or m is not handled[-1] or getattr(m, "_asked_again", False)) and answers:
            handled.append(m)
            answers.pop(0)(m)
        if answers:
            QtCore.QTimer.singleShot(60, poll)

    def answer(*acts):
        answers[:] = list(acts)
        handled.clear()
        QtCore.QTimer.singleShot(60, poll)
    Open = QtWidgets.QDialogButtonBox.StandardButton.Open

    w0 = mark_qt.QtMarker(cases=str(cases))          # the chooser is a page of the window while it asks
    w0.show()

    def on_chooser(fn):
        def poll():
            d = w0.chooser
            if d is not None and w0.stack.currentWidget() is d:
                fn(d)
            else:
                QtCore.QTimer.singleShot(60, poll)
        QtCore.QTimer.singleShot(60, poll)

    def pick(m):
        m.first.setValue(12)
        m.last.setValue(40)
        counted.append((m.count.value(), m.count.specialValueText(), m.count.text()))
        m.count.setValue(3)                           # how many objects they are looking for (Jacob, 2026-10-08)
        m.buttons.button(Open).click()
    counted = []                                      # (`asked` is the way in's, further down)
    mark_qt.settings().remove(f"objects/{clip.video.name}")
    on_chooser(pick)
    got = keep[1](clip, w0)
    check(got == (12, 40) and mark_qt.remembered_part(clip) == (12, 40) and w0.chooser is None and w0.stack.currentWidget() is w0.home,
          "the part chosen on the player's page is what opens, and it is remembered; the page then goes", str(got))
    check(counted == [(0, "I don't know", "I don't know")] and w0.objects_expected == 3 and mark_qt.remembered_objects(clip) == 3,
          "the segment step asks how many objects they are looking for, \"I don't know\" unless they say; a number is the window's "
          "and is remembered for the video", str(counted))
    seen = []
    on_chooser(lambda m: seen.append((m.chosen(), m.count.value())) or m.reject())
    check(keep[1](clip, w0) is None and seen == [((12, 40), 3)],
          "opened again, the player starts on the part chosen last time and the count said then; and Cancel opens nothing", str(seen))
    # The window closed while its chooser asks (a long video opened from the file manager, then the window closed):
    # the chooser's own loop ends with no answer, so the program can end. Before 2026-11-28 it waited for ever with no
    # window; two such programs had run for five and seven days. A timer answers in its place if it does not, so a
    # failure fails here and does not hang the suite.
    w1 = mark_qt.QtMarker(cases=str(cases))
    w1.show()
    rescued = []

    def close_when_asked():
        if w1.chooser is not None and w1.stack.currentWidget() is w1.chooser:
            w1._closing = True                        # no unsaved marks to ask about; the close itself is what is tested
            w1.close()
            QtCore.QTimer.singleShot(3000, lambda: w1.chooser is not None and (rescued.append(1), w1.chooser.reject()))
        else:
            QtCore.QTimer.singleShot(60, close_when_asked)
    QtCore.QTimer.singleShot(60, close_when_asked)
    check(keep[1](clip, w1) is None and not rescued and w1.chooser is None and not w1.isVisible(),
          "the window closed while it asks which part: the question ends with nothing opened, so the program can end",
          f"rescued by the timer: {bool(rescued)}")
    mark_qt.settings().remove(f"objects/{clip.video.name}")
    w0._closing = True
    from mcdonald import catalog as cat
    was = cat.active()
    cat.use(cat.NullCatalog())
    mark_qt.confirm = keep[2]
    answer(lambda m: m.button(QtWidgets.QMessageBox.StandardButton.No).click())
    w0.home.catalog_button.click()                    # the home page is the start screen (2026-10-08): no dialog before it
    check(w0.clip is None and not answers and w0.stack.currentWidget() is w0.home,
          "the home page: by catalog name with no catalog asks whether to choose one; no opens nothing")

    # the storage folder: on the home page, with a way to change it (Jacob, 2026-09-24)
    home_was = os.environ.get("MCDONALD_HOME")
    mark_qt.settings().setValue("cases", str(Path(td) / "somewhere"))
    before, chose = w0.home.where.text(), mark_qt.choose_folder
    mark_qt.choose_folder = lambda parent, title, where: str(Path(td) / "store")
    w0.home.change.click()
    mark_qt.choose_folder = chose
    shown = w0.home.where.text()
    check(str(Path(td) / "store") not in before and f"saved to {Path(td) / 'store'} (" in shown and " free)" in shown,
          "the home page says where videos and their pictures are kept, and how much room there is; Change… changes it, "
          "and it says so", shown[-120:])
    w0.close()
    check(os.environ.get("MCDONALD_HOME") == str(Path(td) / "store") and mark_qt.settings().value("storage") == str(Path(td) / "store")
          and mark_qt.cases_folder() == str(Path(td) / "store"),
          "it is remembered, everything started from here sees it, and a video's files are saved there too",
          mark_qt.cases_folder())
    mark_qt.settings().remove("storage")

    # a catalog video that is not here yet: asked first, and no is no, without a complaint
    class One(cat.Catalog):
        name = "test"

        def videos(self):
            return [dict(path=str(Path(td) / "store" / "videos" / "far.mp4"), id="PR999", title="DOW-UAP-PR999, far",
                         url=video.resolve().as_uri(), bytes=video.stat().st_size)]
    cat.use(One())
    questions, n = [], len(said)
    mark_qt.confirm = lambda parent, text: questions.append(text) and False
    check(mark_qt.open_session("PR999", cases=str(cases)) is None and len(said) == n and not (Path(td) / "store" / "videos" / "far.mp4").exists(),
          "a catalog video not on this computer is asked about, and no opens nothing and complains of nothing")
    check(questions and "PR999 is not on this computer yet" in questions[0] and "MB" in questions[0] and "free" in questions[0],
          "the question says how large it is, where it will go, and how much room there is", questions[0][:60] if questions else "")
    mark_qt.confirm = lambda parent, text: True
    mark_qt.choose_range = lambda clip, parent=None, **_: (10, 30)
    cards, show_busy = [], mark_qt.show_busy

    def column(parent, box):                          # the right column's wait cards, top to bottom, as each one comes
        show_busy(parent, box)
        slot = parent.busy_slot
        cards.append([(c.head.text(), c.done, c.cancel_button.isVisible(), c.isVisible())
                      for c in (slot.itemAt(i).widget() for i in range(slot.count()))])
    mark_qt.show_busy = column
    got = mark_qt.open_session("PR999", cases=str(cases))
    mark_qt.show_busy = show_busy
    check(got is not None and (Path(td) / "store" / "videos" / "far.mp4").read_bytes() == video.read_bytes()
          and Path(got.clip.dir) == Path(td) / "store" / "frames" / "far",
          "yes downloads it into the storage folder's videos, and its frames go in its frames", str(got.clip.dir) if got else "")
    check(cards == [[("Downloading PR999", False, True, True)],
                    [("✓ Downloaded PR999", True, False, True), ("Saving the frames as pictures", False, True, True)]]
          and got is not None and got.busy_slot.count() == 0,
          "the download's card stays, done, and the frames' card comes under it -- one step after the other -- and both "
          "go once the frames are saved (Jacob, 2026-10-15)", f"{cards}, {got.busy_slot.count() if got else '-'} left")
    if got is not None:
        got.close()
    unlink_when_free(Path(td) / "store" / "videos" / "far.mp4")       # downloaded again, and then no part chosen
    windows = []
    mark_qt.choose_range = lambda clip, parent=None, **_: windows.append(parent) and None
    check(mark_qt.open_session("PR999", cases=str(cases)) is None and len(windows) == 1 and windows[0].busy_slot.count() == 0,
          "downloaded and then no part chosen: the download's done card goes too", str([w_.busy_slot.count() for w_ in windows]))
    mark_qt.choose_range = lambda clip, parent=None, **_: (10, 30)

    # one whose address does not answer: the complaint is a sentence -- what, from where, why -- not a traceback
    class Gone(One):
        def videos(self):
            return [dict(path=str(Path(td) / "store" / "videos" / "gone.mp4"), id="PR998", title="DOW-UAP-PR998, gone",
                         url="https://127.0.0.1:9/gone.mp4", bytes=1000)]
    cat.use(Gone())
    n = len(said)
    check(mark_qt.open_session("PR998", cases=str(cases)) is None and len(said) == n + 1
          and "PR998 is not on this computer, and could not be downloaded from" in said[-1] and "could not reach" in said[-1]
          and "urlopen error" not in said[-1] and not (Path(td) / "store" / "videos" / "gone.mp4.part").exists(),
          "one whose address does not answer is complained of in a sentence: what, from where, and why",
          said[-1][-150:] if len(said) > n else "no complaint")
    mark_qt.confirm, mark_qt.choose_range = keep[2], keep[1]
    if home_was is None:
        os.environ.pop("MCDONALD_HOME", None)
    else:
        os.environ["MCDONALD_HOME"] = home_was
    cat.use(was)

    # the way in
    mark_qt.choose_range = lambda clip, parent=None, **_: asked.append((clip.n0, clip.n1)) or (10, 30)
    w = mark_qt.open_session(str(video), workdir=f"{td}/frames2", cases=str(cases))
    check(w is not None and asked == [(1, 90)] and (w.clip.n0, w.clip.n1) == (10, 30), "with no range named, the person is asked for one")
    check(w.clip.n_extracted() == 21 and not w.clip.path(9).exists() and not w.clip.path(31).exists(),
          "and only that much is extracted", f"{len(list(Path(w.clip.dir).glob('*.png')))} frames on disk")
    seg = cases / "drawn" / "segment-10-30"
    check(Path(w.out) == seg / "drawn" and str(seg.resolve()) in w.case_label.text(),   # the label resolves it: Windows' temp is RUNNER~1
          "the case directory is the segment's folder, in the video's in a folder of cases, and the window says where",
          repr(w.case_label.text()))
    lab = w.case_label                                # a Windows path, as long as the CI runner's: one word to Qt
    lab.setText("saves to C:\\Users\\RUNNER~1\\AppData\\Local\\Temp\\tmpbqlsegeu\\redact\\street\\segment-1-24")
    widest = lab.minimumSizeHint().width()
    lab.setSelection(0, len(QtWidgets.QLabel.text(lab)))
    QtTest.QTest.keySequence(lab, QtGui.QKeySequence.StandardKey.Copy)
    QtWidgets.QApplication.processEvents()
    copied = QtWidgets.QApplication.clipboard().text()
    check(widest < 200 and lab.text().endswith("Temp\\tmpbqlsegeu\\redact\\street\\segment-1-24")
          and copied == lab.text(),
          "a long Windows folder wraps at its backslashes, not past the column, and is copied as it is",
          f"{widest} px at the least; copied {copied[-40:]!r}")
    w._say_case()
    check(not (cases / "drawn").exists(), "nothing is made on disk until there is something to save")
    w.show()
    w.ms.add("object", 12, 100.0, 50.0)
    with contextlib.redirect_stdout(io.StringIO()):
        w.finish(show_strip=False)
    check((seg / "drawn_marks.json").exists(), "saving makes it")
    had = os.environ.pop("MCDONALD_CASES", None)
    w.save_to(str(Path(td) / "elsewhere" / "drawn"))
    check((Path(td) / "elsewhere" / "drawn" / "drawn_marks.json").exists() and mark_qt.cases_folder() == str(Path(td) / "elsewhere"),
          "saved to another folder, it is where the next video's folder goes, after a restart too", mark_qt.cases_folder())
    mark_qt.settings().remove("cases")
    if had is not None:
        os.environ["MCDONALD_CASES"] = had
    asked.clear()
    again = mark_qt.open_session(str(video), 10, 30, out=str(seg), workdir=f"{td}/frames2", cases=str(cases))
    check(again is not None and not asked and again.ms.marks == w.ms.marks,
          "opened again with a range and its folder (`mark VIDEO --n0 10 --n1 30 --out drawn/segment-10-30`), nobody is "
          "asked, and the marks saved in that case come back")
    again.close()
    again = mark_qt.open_session(str(video), 10, 30, workdir=f"{td}/frames2", cases=str(cases))
    check(again is not None and not asked and Path(again.out) == seg / "drawn" and again.ms.marks == w.ms.marks,
          "opened again with the range named and no folder (`mark VIDEO --n0 10 --n1 30`): the segment's folder, as every "
          "command finds it, and its marks", again.out)
    again.close()
    asked.clear()
    whole = mark_qt.open_session(str(video), workdir=f"{td}/frames", cases=str(cases))
    check(whole is not None and not asked and (whole.clip.n0, whole.clip.n1) == (1, 90),
          "a short clip that is all on disk already opens whole, and nobody is asked")
    whole.close()
    long, mark_qt.LONG = mark_qt.LONG, 50
    mark_qt.choose_range = lambda clip, parent=None, **_: asked.append((clip.n0, clip.n1)) and None
    check(mark_qt.open_session(str(video), workdir=f"{td}/frames", cases=str(cases)) is None and asked == [(1, 90)],
          "a long one is asked about all the same: opening it costs nothing, and measuring all of it costs hours")
    mark_qt.LONG = long

    # what goes wrong, said where they can see it
    check(mark_qt.open_session("/nowhere/no-such-clip.mp4") is None and said and "no such file" in said[-1],
          "a clip that is not there is a dialog, in the command line's words", repr(said[-1][:60]) if said else "")
    check(mark_qt.open_session(str(Path(__file__))) is None and "is not a video ffmpeg can read" in said[-1],
          "and so is a file that is not a video", repr(said[-1][:70]))
    blocked = Path(td) / "a-file-not-a-folder"
    blocked.write_text("", encoding="utf-8")
    n = len(said)
    w.out = str(blocked / "drawn" / "drawn")
    w.finish()
    check(len(said) == n + 1 and "Nothing was saved" in said[-1] and "Save to a different folder" in said[-1],
          "a save that fails says so, and says what to do")

    # --out and --load, from the File menu
    with contextlib.redirect_stdout(io.StringIO()):
        w.save_to(str(Path(td) / "elsewhere"))
    check((Path(td) / "elsewhere" / "drawn_marks.json").exists() and "elsewhere" in w.case_label.text(),
          "File -> Save to a different folder moves the case, saves there, and the window follows")
    by_agent = Path(td) / "agent_marks.json"                  # four lines, whole numbers, as the handoff says one can be written
    by_agent.write_text(json.dumps({"classes": {"object": {"12": [101, 51], "15": [90, 60], "80": [5, 5]}},
                                    "how": {"object": {"12": "agent: candidate 1 of 3 at 9 px"}}}), encoding="utf-8")
    w.open_marks(str(by_agent))
    shown = {w.table.item(r, 1).text(): w.table.item(r, 4).text() for r in range(w.table.rowCount())}
    check(shown == {"12": "agent", "15": "hand", "80": "hand"} and w.table.item(0, 4).toolTip() == mark_qt.HOW_TIPS["agent"]
          and "candidate 1 of 3" in (w.ms.how_of("object", 12) or "") and not w.table.item(1, 4).toolTip(),
          "a mark an agent placed is shown as an agent's to the person who opens the file, its tooltip saying so in a short "
          "sentence; its reason stays in the record", f"{shown}; {w.table.item(0, 4).toolTip()!r}")
    check(w.ms.marks["object"] == {12: (101.0, 51.0), 15: (90.0, 60.0), 80: (5.0, 5.0)} and "1 of them are on frames outside" in w.note.text(),
          "File -> Open marks continues from a marks file, and says which of its marks this range cannot show", repr(w.note.text()[:60]))
    check(" * — " in w.windowTitle(), "they are not this case's saved marks, so the window counts them unsaved")
    junk = Path(td) / "junk.json"
    junk.write_text("[1, 2, 3]", encoding="utf-8")
    n, before = len(said), dict(w.ms.marks["object"])
    w.unsaved_answer = lambda: "discard"
    w.open_marks(str(junk))
    check(len(said) == n + 1 and "is not a marks file" in said[-1] and w.ms.marks["object"] == before,
          "a file that is not a marks file is refused, and the marks are left alone")
    other = Path(td) / "other_marks.json"
    other.write_text(json.dumps({"video": "/somewhere/another-clip.mp4", "classes": {"object": {"12": [1, 1]}}}), encoding="utf-8")
    put = []
    mark_qt.confirm = lambda parent, text: put.append(text) and False
    w.open_marks(str(other))
    check(len(put) == 1 and "another-clip.mp4" in put[0] and w.ms.marks["object"] == before,
          "marks made on a different clip are questioned before they are opened on this one")

    # another clip, without starting again: into the same window
    second = Path(td) / "second.mp4"
    shutil.copy(video, second)
    mark_qt.choose_range = lambda clip, parent=None, **_: (1, 12)
    w.open_clip(str(second))
    check(w.isVisible() and w.ms.tag == "second" and w.ms.count() == 0 and (w.clip.n0, w.clip.n1) == (1, 12)
          and w.stack.currentWidget() is w.split and "second" in w.windowTitle(),
          "File -> Open a video opens it in the same window, in place, with its own marks")
    check(Path(w.out) == cases / "second" / "segment-1-12" / "second", "and its own case directory, beside the first")
    w.close()
    mark_qt.complain, mark_qt.choose_range, mark_qt.confirm = keep


def drive_the_first_screen_and_memory(td):
    """What a desktop program does now (the audit of 2026-09-26): opens at the size it was closed at, lists
    the videos opened last, takes a video dropped on it, and never waits on the network to draw its
    first screen."""
    print("\nfinder: the first screen, and what is remembered")
    from PySide6 import QtCore, QtGui, QtWidgets
    from PySide6.QtCore import Qt
    from mcdonald import mark_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    video, cases = Path(td) / "drawn.mp4", Path(td) / "cases"
    keep = mark_qt.choose_range
    mark_qt.choose_range = lambda clip, parent=None, **_: (10, 30)
    w = mark_qt.open_session(str(video), workdir=f"{td}/frames2", cases=str(cases))
    w.show()
    avail = w.screen().availableGeometry()
    want = (min(1040, avail.width() - 40), min(700, avail.height() - 80))     # a size that fits: GitHub's Mac screen is 1024 x 677
    w.resize(*want)
    QtTest_wait(lambda: w.width() == want[0], 3)
    closed = (w.width(), w.height())
    w.close()
    again = mark_qt.open_session(str(video), workdir=f"{td}/frames2", cases=str(cases))
    again.show()
    check((again.width(), again.height()) == closed, "the window opens at the size it was closed at",
          f"{again.width()}x{again.height()}, closed at {closed[0]}x{closed[1]} on a {avail.width()}x{avail.height()} screen")
    again.close()
    recent = mark_qt.recent_videos()
    check(bool(recent) and recent[0][0] == str(video) and recent[0][1] == "drawn.mp4",
          "the video opened last is first on the list of recent ones, by its name", str(recent[:1]))

    # the home page is the start screen (2026-10-08): the recent list, a dropped file, the update check
    w = mark_qt.QtMarker(cases=str(cases), workdir=f"{td}/frames2")
    w.show()
    QtTest_wait(w.isVisible, 5)
    check(w.home.recent_box.isVisible() and w.home.recent_buttons and w.home.recent_buttons[0].text().startswith("drawn.mp4")
          and "frames" in w.home.recent_buttons[0].text() and w.home.open_button.isVisible() and "saved to" in w.home.where.text(),
          "the home page lists the videos opened last, with the frames chosen then, beside the two ways to open one",
          w.home.recent_buttons[0].text() if w.home.recent_buttons else "no recent")
    w.home.recent_buttons[0].click()
    check(w.clip is not None and w.ms.tag == "drawn" and (w.clip.n0, w.clip.n1) == (10, 30),
          "on the home page a recent video is one click, and it opens into the window on the frames chosen last time")
    w.unsaved_answer = lambda: "discard"
    w.unload()
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(str(video))])
    pos = QtCore.QPointF(w.width() / 2, w.height() / 2)
    QtWidgets.QApplication.sendEvent(w, QtGui.QDragEnterEvent(pos.toPoint(), Qt.DropAction.CopyAction, mime,
                                                              Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    QtWidgets.QApplication.sendEvent(w, QtGui.QDropEvent(pos, Qt.DropAction.CopyAction, mime,
                                                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    check(w.clip is not None and w.ms.tag == "drawn", "a video file dropped on the window is what opens")
    w._closing = True
    w.close()

    class Late:                                   # an update check still on its way when the window comes up
        found, offered = "9.9.9", False

        def __init__(self):
            self.t = time.monotonic()

        def is_alive(self):
            return time.monotonic() - self.t < 0.5
    offered, was = [], mark_qt.offer_update
    mark_qt.offer_update = lambda v: offered.append(v) or True
    w2 = mark_qt.QtMarker(cases=str(cases))
    w2.show()
    t0 = time.monotonic()
    w2.watch_update(Late())
    QtTest_wait(lambda: bool(offered) and not w2.isVisible(), 6)
    mark_qt.offer_update = was
    check(offered == ["9.9.9"] and not w2.isVisible() and time.monotonic() - t0 < 6,
          "the window is up before the update check has answered; the answer is offered when it comes, and yes closes the window",
          f"{offered} after {time.monotonic() - t0:.1f} s")
    # Help -> Check for updates (Jacob, 2026-10-22): asked now, on a thread, the row saying so; each answer said
    from mcdonald import __version__, update
    told, offers, kept = [], [], (update.now, mark_qt.inform, mark_qt.offer_update)
    mark_qt.inform = lambda parent, text: told.append(text)
    mark_qt.offer_update = lambda v, asked=False: offers.append((v, asked)) or True
    try:
        w3 = mark_qt.QtMarker(cases=str(cases))
        w3.show()
        act = w3.acts["check_update"]
        menu = next((m for m in w3.menuBar().findChildren(QtWidgets.QMenu) if m.title() == "&Help"), None)
        check(menu is not None and act in menu.actions() and act.text() == "Check for updates", "Help has Check for updates")
        for answer, said in ((("newest", __version__), f"You have the newest mcDonald: version {__version__}."),
                             (("unreachable", None), "pip install --upgrade"), (("by hand", "9.9.9"), "The newest on PyPI is version 9.9.9")):
            update.now = lambda answer=answer: (time.sleep(0.5), answer)[1]
            told.clear()
            act.trigger()
            busy = not act.isEnabled() and act.text() == "Checking for updates…"
            QtTest_wait(lambda: bool(told), 10)
            check(busy and len(told) == 1 and said in told[0] and act.isEnabled() and act.text() == "Check for updates"
                  and w3.isVisible(), f"pressed, it asks on a thread, the row saying so meanwhile, and says the answer: {answer[0]}",
                  told[0][:90] if told else "nothing said")
        update.now = lambda: ("newer", "9.9.9")
        act.trigger()
        QtTest_wait(lambda: bool(offers) and not w3.isVisible(), 10)
        check(offers == [("9.9.9", True)] and not w3.isVisible() and not told[1:],
              "a newer one is offered as at a start, whatever was asked today, and yes closes the window for the helper", str(offers))
    finally:
        update.now, mark_qt.inform, mark_qt.offer_update = kept
    w = mark_qt.open_session(str(video), workdir=f"{td}/frames2", cases=str(cases))
    w.show()
    enter = QtGui.QDragEnterEvent(QtCore.QPoint(w.width() // 2, w.height() // 2), Qt.DropAction.CopyAction, mime,
                                  Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QtWidgets.QApplication.sendEvent(w, enter)
    check(enter.isAccepted(), "the main window takes a dropped video too")
    w.close()
    mark_qt.choose_range = keep


def drive_finding(new_rig):
    """Track -> Find the object: the window proposes, the person says yes or no. The first step
    used to be the person's -- find it, click it -- and their click is now the correction. What
    a proposal may not do is pass for a judgment nobody made: its marks say they were proposed."""
    print("\nfinder: the window proposes the object")
    from PySide6 import QtWidgets
    from mcdonald import cli, find_qt, mark_qt
    rig = new_rig(mark.MarkSet("found", "/nowhere/synthetic.mp4", SyntheticClip.fps))
    m, clip = rig.m, rig.m.clip
    said = []
    keep = mark_qt.complain, find_qt.complain
    mark_qt.complain = find_qt.complain = lambda parent, text: said.append(text)
    check(m.find_button.text() == "Find the object" and "(f)" in m.find_button.toolTip() and m.steps[0].stage == "next",
          "it is the first step, the one to do first, and its button's tip names its key")
    rig.key("F")
    p = m.find_panel
    check(p is not None and p.isVisible() and p.running() and not p.near.isVisible() and p.frames() == (clip.n0, clip.n1),
          "f opens the panel and it starts looking, in everything that is open when that is not long")
    check(p.area.isHidden() and p.looking.isVisible() and "Looking" in p.looking.text() and m.split.sizes()[0] > m.split.sizes()[1],
          "while it looks the panel says so and shows no empty list; the video keeps most of the window", str(m.split.sizes()))
    oval = m.steps[0].command
    check(m.steps[0].busy.isVisible() and oval.isVisible() and oval.text() == "look" and oval.text() in cli.COMMANDS
          and "mcdonald look" in oval.toolTip(),
          "beside step 1's moving bar, an oval names the command that does the same from a terminal: look (Jacob, 2026-10-19)",
          f"{oval.text()!r} {oval.isVisible()}")
    size = m.steps[0].state.font().pointSizeF()
    check(abs(oval.font().pointSizeF() - size) < 0.1 and oval.height() >= oval.fontMetrics().height() + 4,
          "as large as the step's own line (a Mac's fixed font is smaller than its text), the word inside the oval",
          f"{oval.font().family()} {oval.font().pointSizeF()} pt for {size}; {oval.height()} px tall")
    gems = m.steps[0].jewels
    order = ["done", "now", "todo"]
    check(gems.isVisible() and m.steps[0].state.isHidden() and gems.names and gems.names[-1] == mark_qt.PART_WORDS["search"]
          and len(gems.names) == len(p._parts) and "now" in gems.lit() and gems.lit() == sorted(gems.lit(), key=order.index)
          and gems.y() >= m.steps[0].busy.y() + m.steps[0].busy.height(),
          "under the bar, in place of the line that said what it was doing, a jewel for each of its bars: one under way, "
          "the rest to come (Jacob, 2026-10-20)", f"{gems.lit()} {gems.names}")
    lit = []
    p.step.connect(lambda *_: lit.append(gems.done))     # after the panel's own slot: what the jewels show
    got = rig.wait_for(lambda: not p.running() and bool(p.proposals) and p.go.isEnabled(), 240)   # the thread has ended, and the panel has heard
    ok = check(got and not said, "it finishes with something on its list", p.now.text()[:80] + ("; " + said[-1][:80] if said else ""))
    check(not oval.isVisible() and not m.steps[0].busy.isVisible(), "and the oval goes with the bar when it is done")
    check(lit and lit == sorted(lit) and lit[-1] == len(gems.names) - 1 and gems.isHidden() and m.steps[0].state.isVisible(),
          "the jewels light in turn, the search's the last; when it is done they go, and the step's line is back",
          f"{sorted(set(lit))} of {len(gems.names)}")
    check(p.area.isVisible() and m.split.sizes()[1] >= min(p.wanted_height(), 0.44 * m.split.height()) - 20,
          "the list comes with its rows, and the panel takes what they need", f"{m.split.sizes()} for {p.wanted_height()}")
    if not ok:
        m._closing = True
        m.close()
        mark_qt.complain, find_qt.complain = keep
        return
    first = p.proposals[0]
    off = max(np.hypot(first.track[n][0] - clip.truth(n)[0], first.track[n][1] - clip.truth(n)[1]) for n in first.frames)
    second = [q for q in p.proposals if all(np.hypot(q.track[n][0] - clip.truth2(n)[0], q.track[n][1] - clip.truth2(n)[1]) < 3 for n in q.frames)]
    check(off < 3.0 and len(first.track) > 20, "the first row is the brighter of the two things that move, along its path", f"{len(first.track)} frames, worst {off:.1f} px")
    check(bool(second), "and the fainter one is on the list too: which of them is the object is not the detector's to say",
          ", ".join(q.strength() for q in p.proposals))
    row = p.rows[0]
    check(row.pic.pixmap() is not None and not row.pic.pixmap().isNull() and "frames" in row.pic.toolTip()
          and [b.text() for b in row.findChildren(QtWidgets.QPushButton)] == ["Show in video", "This is it"],
          "each row is a strip of the clip's own pixels, with Show in video and This is it")
    check(p.bar.isHidden() and p.halt.isHidden() and "in all" in p.elapsed.text() and "found" in p.now.text()
          and "Mark the object by hand" in p.what.text() and "This is it" in m.steps[0].state.text(),
          "when it ends the bar and Stop go, the time it took is said, the window says what to do if the object is not "
          "there, and the main window's first step says what to do next", m.steps[0].state.text()[:70])
    # Jacob, 2026-09-21: "worked on PR144 but not on PR113". There the object was the eleventh thing on a list that
    # showed eight. The order is better now (test_measurement), and what is further down can be asked for
    import dataclasses
    real = list(p._all)
    p._on_found(0, 0, [first] + [dataclasses.replace(first, score=first.score * f) for f in (0.2, 0.1, 0.05, 0.04, 0.03)])
    check(len(p.rows) == 3 and p.more.isVisibleTo(p) and "3 more" in p.more.text(),
          "the rows shown are the best few, and a button says how many more there are", repr(p.more.text()))
    p.more.click()
    check(len(p.rows) == 6 and not p.more.isVisibleTo(p), "which shows them: in a hard clip the object may be one of those")
    p._more = False
    p._on_found(0, 0, real)
    # 2026-11-14: while it looks the list is made at most every few seconds, so the one showing can be some blocks old.
    # Stop asks the search for one more, of every frame looked at; taking a row or closing the panel ends it with none.
    # A search that waits to be stopped stands in for propose's, so that nothing here is a race.
    from mcdonald.progress import Stopped
    asked, search = [], find_qt.propose.search

    def waits(clip_, masks_, a, b, progress=None, stop=None, enough=None, keep=None, show=True):
        asked.append((show, enough is not None))
        progress("Motion search", 0, 100)
        while not (enough() or stop()):
            time.sleep(0.01)
        if not stop():
            yield 40, 100, real[:2]
        raise Stopped("Motion search")
    find_qt.propose.search = waits
    try:
        p.start()
        rig.wait_for(lambda: p._step[0] == "Motion search", 20)
        p.halt.click()
        stopping = p.now.text()
        rig.wait_for(lambda: not p.running() and p.go.isEnabled(), 20)
        check(asked == [(find_qt.SHOW_EVERY, True)] and stopping.startswith("Stopping") and p._all == real[:2]
              and p.now.text().startswith(f"Stopped. {len(real[:2])} spot"),
              "Stop while it looks: it says it is making the list, and the list of every frame looked at comes before it ends",
              f"{asked} {stopping[:40]!r} {len(p._all)} rows {p.now.text()[:40]!r}")
        p.start()
        rig.wait_for(lambda: p._step[0] == "Motion search", 20)
        p.end_now()                                   # what "This is it", the ticks' button and closing the panel do
        rig.wait_for(lambda: not p.running() and p.go.isEnabled(), 20)
        check(p._all == [] and not p._enough.is_set(), "a row taken while it looks ends it with no other list")
    finally:
        find_qt.propose.search = search
    p._on_found(0, 0, real)
    whole, p.frames = p.frames, lambda: (clip.n0, clip.n0 + 4)
    p.start()
    check(not p.running() and "too short" in p.now.text() and "at least 7" in p.now.text(),
          "a part too short to look in -- someone who opened just the frames the object is in -- is told so, and what to do",
          repr(p.now.text()[:70]))
    p.frames = whole
    row = p.rows[0]
    row.show_.click()
    rig.settle(50)
    check(m.n == first.frames[0] and m._proposal_path is not None and m.ms.count() == 0 and m.note.isHidden(),
          "Show goes to where it starts and draws its path -- and places nothing, and no note covers the video (Jacob on PR43, 2026-09-27)")
    row.take.click()
    rig.settle(50)
    seeds = first.seeds()
    kinds = {n: m.ms.kind("object", n) for n in m.ms.frames("object")}
    check(sorted(kinds) == sorted(seeds) and set(kinds.values()) == {"proposed"} and not m.ms.by_hand() and m._proposal_path is None,
          "This is it places marks along it, every one recorded as proposed and none as a hand's", str(kinds))
    how = m.ms.how_of("object", min(seeds))
    check(how.startswith("proposed: 1 of") and "accepted at the window by a person" in how and first.describe() in how,
          "with what was proposed and who accepted it", how[:90])
    check(not p.isVisible() and (m.linking() or m.links.get(0) is not None), "the panel goes, and the link starts from them as it does from clicks")
    busy = m.linking() and m.steps[1].stage == "busy" and m.steps[1].busy.isVisible() and any(w in m.steps[1].state.text() for w in ("Starting…", "Static masks", "Spot size", "Between marks", "Linking forward", "Linking backward"))
    check(busy or not m.linking(), "and step 2 shows that it is following: a moving bar, and says so", m.steps[1].state.text()[:60])
    check(not m.linking() or (m.steps[1].command.isVisible() and m.steps[1].command.text() == "mark"),
          "with the oval beside the bar: mark (`mark --link` follows from marks)", m.steps[1].command.text())
    gems = m.steps[1].jewels
    want = ([mark_qt.PART_WORDS["masks"]] if m._follow_parts[:1] == [("masks", None)] else []) + (
        [mark_qt.PART_WORDS["scale"]] if m.auto_box.isChecked() else []) + [mark_qt.PART_WORDS["follow"]]
    check(not m.linking() or (gems.isVisible() and m.steps[1].state.isHidden() and gems.names == want),
          "and under it, no line but its jewels: the spot size chosen from the marks, then the following", str(gems.names))
    bar = mark_qt.Stripes()
    bar.show()
    before = bar._phase
    QtTest_wait(lambda: bar._phase != before, 2)
    check(bar._phase != before, "the bar moves: its stripes run while it is shown (Jacob, 2026-09-25: a still bar did not say so)")
    bar.hide()
    check(not bar._timer.isActive(), "and stop when it is hidden")
    rig.wait_for(lambda: not m.linking() and m.links.get(0) is not None and m.links[0].done, 120)
    link = m.links.get(0)
    worst = max(np.hypot(x - clip.truth(n)[0], y - clip.truth(n)[1]) for n, (x, y) in link.track.items()) if link and link.track else None
    check(worst is not None and worst < 1.0 and len(link.track) >= 30, "and is on the object, measured by the package's own detector",
          f"{len(link.track) if link else 0} frames, worst {worst:.2f} px" if worst is not None else "no link")
    got = rig.wait_for(lambda: m.track_strip is not None and m.track_strip.isVisible(), 20)
    stages = [st.stage for st in m.steps]
    check(got and stages == ["done", "next", "todo"] and m.steps[1].state.text() == "Check the track below the video"
          and m.track_strip.yes.isVisible() and m.track_strip.no.isVisible(),
          "when it ends, the strip asks whether the box is on the object, with a yes and a no; until then Measure waits",
          f"{stages}")
    m.track_strip.no.click()
    check(not m.track_strip.isVisible() and m.hand.isVisible() and m.steps[1].stage == "next" and "goes off" in m.steps[1].state.text()
          and m.steps[2].stage == "todo", "no opens marking by hand and says what to do", m.steps[1].state.text()[:60])
    m.show_hand(False)
    m.check_button.click()
    rig.wait_for(lambda: m.track_strip is not None and m.track_strip.isVisible(), 5)
    m.track_strip.yes.click()
    stages = [st.stage for st in m.steps]
    check(stages == ["done", "done", "next"] and "chosen from what Find showed" in m.steps[0].state.text()
          and m.link_button.text() == "Follow again" and m.hand.isHidden(),
          "the steps move on: found (chosen from Find), followed, and Measure is next; marking by hand stays folded",
          f"{stages}, {m.steps[0].state.text()!r}")
    check(m.steps[1].state.text() == "Track checked: on the object", "and step 2 says so in a few words, without the link's summary",
          repr(m.steps[1].state.text()[:60]))
    shown = {m.table.item(r, 1).text(): m.table.item(r, 4).text() for r in range(m.table.rowCount())}
    check(set(shown.values()) == {"proposed"}, "the table of marks says proposed, where a click says hand", str(shown))
    rig.key("Z", ctrl=True)
    check(m.ms.count() == 0, "taking a proposal is one step to undo")
    click(rig, clip.truth2(m.n))
    check(m.ms.kind("object", m.n) == "hand", "and a click is still a click: the person's correction, recorded as a hand's")
    check(m.hand.isVisible() and m.hand_toggle.isChecked(), "and the first mark by hand opens “Mark the object by hand”, where its table is")
    m._undo.setClean()
    m._closing = True
    m.close()
    mark_qt.complain, find_qt.complain = keep


def drive_measuring(td):
    """The window ended where the measurements began: `layers`, `integrity`, `run` had no
    window of any kind, and a case report was a file on a disk. Measure -> Measure this clip
    is `stages.run_case` -- what `mcdonald run` is a command line over -- with a form in
    place of the options and the track sheet put in front of the person in place of
    --i-looked. Held to what the command line is held to: the same case, from the same marks.

    The clip is test_cli's: the planted disc as a real video, because the stages' processes
    open the clip by its file."""
    print("\nfinder: the measurements, from the window")
    from PySide6 import QtWidgets
    from mcdonald import actions, mark_qt, measure_qt, stages
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_cli import mcdonald as command, planted_video
    home = Path(td) / "measuring"
    home.mkdir()
    truth, video = planted_video(home)
    case, frames = home / "case", home / "frames"
    said = []
    keep = mark_qt.complain, measure_qt.complain
    mark_qt.complain = measure_qt.complain = lambda parent, text: said.append(text)
    w = mark_qt.open_session(str(video), 1, 24, out=str(case), workdir=str(frames))
    w.show()
    w.mode_button.click()                             # the steps and marking by hand: Advanced Mode, pressed (a window starts without it)

    w.do("report")
    check(w.report_page is None and "no report for this video" in w.note.text(), "before anything is measured, Show the case report says there is none, and how to make one",
          repr(w.note.text()[:70]))
    w.do("measure")
    p = w.measure_panel
    check(p is not None and p.isVisible() and "no track of the object yet" in p.what.text() and "Follow it" in p.what.text(),
          "Measure opens a panel; with nothing linked it says nothing of an object will be measured, and what to do", repr(p.what.text()[:60]))
    check(p.avoid.isHidden() and not p.others(), "with no other object followed in the video, there is nothing to keep its apertures clear of")
    rows = {k.name: k for k in stages.KNOWN}
    check(set(p.fields) == set(rows) and all(p.fields[n].toolTip() == stages.tip(k) and k.flag in stages.tip(k)
                                              and tip_breaks(stages.tip(k)) is None for n, k in rows.items())
          and all(p.fields[n].parentWidget().objectName() == "technical" for n in rows),
          "its form has a field for every row of stages.KNOWN, with the row's help and flag under the pointer, in the part "
          "that may use the trade's terms", f"{len(rows)} rows")
    rc, out, err = command("run", "--help")
    check(rc == 0 and all(k.flag + " " in out and " ".join(k.help.split()[:4]) in " ".join(out.split()) for k in rows.values()),
          "and `mcdonald run --help` has an option for every one of them, in the same words: one table, two shells")
    check(p.slow["layers"].isChecked() and not p.slow["integrity"].isChecked(),
          "of the slow checks, layers is ticked at first and integrity is not (Jacob, 2026-09-25)")
    p.slow["integrity"].setChecked(True)
    check("less than a minute" not in p.cost.text() and "pairs of frames" in p.cost.text() and "integrity" in p.cost.text(),
          "what the two slow stages will take is said before they start", repr(p.cost.text()[:80]))
    check(not p.dense.isChecked() and p.dense.isEnabled() and "--dense" in p.dense.toolTip() and p.layers_asked() == {}
          and "map" not in p.cost.text(),
          "under layers, the map of the background's layers is offered, not ticked (Jacob, 2026-11-16: an option under Advanced, "
          "off by default), its command-line flag under the pointer")
    p.dense.setChecked(True)
    check(p.layers_asked() == {"dense": True} and "map of the background's layers" in p.cost.text(),
          "ticked, the layers step is asked for the map, and what it adds to the time is said", repr(p.cost.text()[-120:]))
    p.slow["layers"].setChecked(False)
    check(not p.dense.isEnabled() and p.layers_asked() == {} and "map" not in p.cost.text(),
          "with layers unticked, the map cannot be asked for: the box is greyed out and nothing of it is passed on")
    p.slow["layers"].setChecked(True)
    p.dense.setChecked(False)
    check("--dense" in " ".join(out.split()) and "map where each layer" in " ".join(out.split()),
          "and `mcdonald run --help` has the same option, --dense, for the command line")

    for n in (2, 5):
        w.ms.add("object", n, *truth.truth(n))
    w.marks_changed()
    w.do("link")
    QtTest_wait(lambda: not w.linking() and w.links.get(0) is not None and w.links[0].done, 60)
    link = w.links.get(0)
    ok = check(link is not None and len(link.track) >= 10, "two marks and a link, as a person would", link.say if link else "no link")
    if not ok:
        w.close()
        mark_qt.complain, measure_qt.complain = keep
        return
    w.do("measure")
    check("track followed from your marks" in p.what.text() and f"{link.size:g} pixels" in p.fields["size"].placeholderText(),
          "asked again, the panel says which track the case will be made from, and the size the marks chose", repr(p.fields["size"].placeholderText()))

    p.fields["fov"].setText("wide")
    p.start()
    check(not p.running() and said and "wide" in said[-1] and "not a number" in said[-1], "a field that is not a number is refused in a dialog, and nothing starts",
          repr(said[-1]) if said else "")
    p.fields["fov"].setText("")
    # a length measured on the video: the ship in PR149, as the reference object (Jacob, 2026-09-25)
    from PySide6 import QtTest
    from PySide6.QtCore import Qt as _Qt
    p.rulers["ref_px"].click()
    view = w.view
    at = lambda x, y: view.to_view(x, y).toPoint()
    a, b = at(10, 10), at(40, 50)
    QtTest.QTest.mousePress(view.viewport(), _Qt.MouseButton.LeftButton, pos=a)
    QtTest.QTest.mouseMove(view.viewport(), b)
    QtTest.QTest.mouseRelease(view.viewport(), _Qt.MouseButton.LeftButton, pos=b)
    fa, fb = view.to_image(a), view.to_image(b)     # the frame points those whole view pixels are: on a small screen (GitHub's
    expect = math.hypot(fb.x() - fa.x(), fb.y() - fa.y())   # Mac, the video a third the size) not (10, 10) and (40, 50) to the pixel
    got = p.fields["ref_px"].text()
    check(got and abs(float(got) - expect) < 0.1 and not view.ruler and "pixels" in w.note.text(),
          "Measure on the video: a drag along it gives its length in pixels, into the field; the next click is a mark again",
          f"{got!r} for a drag of {expect:.1f}; {w.note.text()[:50]!r}")
    drawn = yellow_pixels(view.viewport())
    view.draw_rule(None, None)
    gone = yellow_pixels(view.viewport())
    check(drawn - gone > 60, "the line measured stays on the video, yellow on a dark edge, with its length: seen on any picture "
          "(a tester, 2026-10-26: the teal line \"blended with the background\")", f"{drawn} yellow pixels with it, {gone} without")
    marks = w.ms.count()
    QtTest.QTest.mouseClick(view.viewport(), _Qt.MouseButton.LeftButton, pos=at(12, 12))
    check(w.ms.count() == marks + 1, "and a click after it places a mark, as before")
    w._undo.undo()
    p.fields["ref_px"].setText("")
    view.draw_rule(None, None)
    p.fields["size_px"].setText("21")

    # which frames: someone who opened a whole clip to find a short transit has thousands of frames open
    whole = type("Clip", (), dict(n0=1, n1=5291, fps=30.0))
    check(measure_qt.around({408: 0, 411: 0}, whole) == (348, 471) and measure_qt.around({5: 0, 40: 0}, whole) == (1, 100),
          "the frames worth measuring for a track are the track and two seconds either side, inside what is open")
    check("a group of points" in measure_qt.cost_text(1, 900, ["groups", "flicker"])
          and "a group" not in measure_qt.cost_text(1, 24, ["groups", "flicker"]),
          "and a long stretch says what looking for a group and a beat costs; a short one does not",
          measure_qt.cost_text(1, 900, ["groups", "flicker"]))
    check("hours" in measure_qt.cost_text(1, 5291, ["layers"]) and "min" in measure_qt.cost_text(348, 471, ["layers"]),
          "and the cost is said in hours when it is hours", measure_qt.cost_text(1, 5291, ["layers", "integrity"])[:90])
    check(not p.near.isVisible() and p.frames() == (1, 24), "where that is everything open, there is nothing to choose")
    p.pad_seconds = 0.1                                   # 3 frames either side of the track 1-11, so that this clip has a choice
    p.refresh()
    check(p.near.isVisible() and p.near.isChecked() and p.frames() == (1, 14) and "1–14" in p.near.text() and "all 24 frames" in p.whole.text(),
          "where it is not, the panel offers both and starts on the frames round the track", repr(p.near.text()))
    before = p.cost.text()
    p.whole.setChecked(True)
    check(p.frames() == (1, 24) and p.cost.text() != before, "choosing everything open changes what it says it will cost")
    p.near.setChecked(True)

    for box in p.slow.values():
        box.setChecked(False)
    check("less than a minute" in p.cost.text(), "with the two slow stages unticked the panel says it is quick")

    steps, ovals, gems = [], [], []
    p.step.connect(lambda text, done, total: steps.append((text, done, total, p.bar.maximum())))
    oval = lambda name: ovals.append((name, w.steps[2].command.text()))     # after the panel's own slot: what the oval shows
    p.begun.connect(oval)
    jewels = w.steps[2].jewels
    gem = lambda name: gems.append((name, list(jewels.names), jewels.done, jewels.isVisible(), w.steps[2].state.isVisible()))
    p.begun.connect(gem)
    with contextlib.redirect_stdout(io.StringIO()):
        p.go.click()                                      # the form's own button, not start(): clicked's bool must not reach `ask`
    check(w.steps[2].command.isVisible() and w.steps[2].command.text() == "run",
          "step 3's oval says run until the first stage begins", w.steps[2].command.text())
    check(not p.isVisible() and p.running() and w.steps[2].stage == "busy" and w.measure_button.text() == "Stop measuring",
          "once it starts the form goes (Jacob, 2026-09-25): step 3 has the bar, and its button is Stop measuring",
          f"{w.steps[2].stage}, {w.measure_button.text()!r}")
    got = QtTest_wait(lambda: p.sheet_path is not None and p.sheet is not None and p.sheet.isVisible(), 120)
    check(got and Path(p.sheet_path).exists() and p.running() and p.case is None and not (case / "planted_case.md").exists(),
          "the gate: the track sheet is made and shown, and nothing is measured from the track until the person answers",
          Path(p.sheet_path).name if got else "no sheet within 120 s")
    asked = " ".join(x.text() for x in p.sheet.findChildren(QtWidgets.QLabel)) if got else ""
    check("on the object in every frame" in asked, "with the question under it")
    check(p.bar.maximum() == 1 and p.now.text() == "Check track sheet" and "elapsed" in p.elapsed.text(),
          "while it waits for the person the bar is still and the panel says whose turn it is; the clock goes on", repr(p.now.text()[:40]))
    plan = list(p._plan)                                  # stages.planned's, the track first where it is followed from the marks
    at = jewels.lit().index("now") if "now" in jewels.lit() else None
    check(jewels.isVisible() and w.steps[2].state.isVisible() and w.steps[2].state.text() == "Check track sheet"
          and at is not None and plan[at] == "verify" and jewels.lit()[:at] == ["done"] * at,
          "and step 3 says so in its line, its jewels still there: the track sheet's is the one under way, those before it lit",
          f"{jewels.lit()} {w.steps[2].state.text()!r}")
    p.answer_sheet(True)
    done = QtTest_wait(lambda: not p.running() and p.case is not None, 180)
    check(done and not said[1:], "answered, it runs to the end", "; ".join(said[1:])[:120] or p.now.text())
    if not done:
        print(p.log.toPlainText()[-1500:])
        w.close()
        mark_qt.complain, measure_qt.complain = keep
        return
    counted = [x for x in steps if x[2]]
    check(counted and all(t.startswith("step ") and " of " in t for t, _, _, _ in counted)
          and any(d == n for _, d, n, _ in counted) and any(m == n for _, _, n, m in counted),
          "is it working, or has it hung? each long step says which stage it is and counts, and the bar counts with it",
          f"{len(counted)} counts over {len({t for t, _, _, _ in counted})} steps, e.g. {counted[-1][0]!r}")
    check(any(n is None and m == 0 for _, _, n, m in steps), "a step that cannot count shows the bar busy, not a bar that does not move")
    check(p.bar.maximum() == 1 and p.bar.value() == 1 and "in all" in p.elapsed.text() and p.now.text() == "done",
          "and at the end it is full, with the time it took", p.elapsed.text())
    check(p.case.clip["n1"] == 14, "the frames measured are the ones the panel said: round the track", f"{p.case.clip['n0']}–{p.case.clip['n1']}")
    from mcdonald import cli
    p.begun.disconnect(oval)                              # the panel measures again below: this run's ovals only
    p.begun.disconnect(gem)
    words = [measure_qt.STAGE_WORDS[n] for n in plan]
    first = {}
    for n, _, done, _, _ in gems:                         # a stage is told it has begun again where its progress begins
        first.setdefault(n, done)
    check(gems and all(names == words for _, names, _, _, _ in gems) and all(shown and not line for *_, shown, line in gems)
          and sorted(plan) == sorted(stages.planned(skip=["layers", "integrity"])) and all(d == plan.index(n) for n, d in first.items())
          and [d for _, _, d, _, _ in gems] == sorted(d for _, _, d, _, _ in gems) and set(measure_qt.STAGE_WORDS) == set(stages.ORDER),
          "under step 3's bar, in place of its line, a jewel for each step of the measuring; as each begins, those before it are lit "
          "(Jacob, 2026-10-20)", f"{len(words)} jewels: " + ", ".join(f"{n} {d}" for n, _, d, _, _ in gems))
    check(not jewels.isVisible() and w.steps[2].state.isVisible() and "report is ready" in w.steps[2].state.text(),
          "done, they go with the bar, and the step's line says the report is ready", repr(w.steps[2].state.text()))
    named = {t for _, t in ovals} | {"run"}
    recorded = {c.split()[1] for c in p.case.commands}
    check(ovals and all(t == stages.COMMAND[n] for n, t in ovals) and named <= set(cli.COMMANDS) and recorded <= named
          and {"tracksheet", "flicker"} <= named and not w.steps[2].command.isVisible(),
          "as each stage begins the oval names its command, every command the report lists among them; done, it goes",
          f"named {sorted(named)}, the report's {sorted(recorded)}")
    md = (case / "planted_case.md").read_text(encoding="utf-8")
    card = w.report_card
    check(p.report is card and card.isVisible() and w.stack.currentWidget() is w.split and card.label.text() == "No physical conclusion"
          and "pixels a second" in card.headline.text() and not card.banner.isVisible() and card.facts.isVisible()
          and card.more_text.isHidden(),
          "and the report is a card in the right column, the video still in sight: the conclusion, the numbers found, More folded")
    card.more.click()
    check(card.more_text.isVisible() and "pixels a second" in card.more_text.text() and "Its real speed needs" in card.more_text.text()
          and "Missing:" not in card.more_text.text() and "px/s" not in card.more_text.text(),
          "More opens the reasoning, which says in plain words what a real speed still needs")
    check(card.older.isHidden() and not card.older.text(), "measured by this version, the card says nothing of versions")
    card.more.click()
    w.do("report")
    text = w.report_page.page.toPlainText()
    check(w.report_page.isVisible() and w.stack.currentWidget() is w.report_page
          and text.index("Conclusion") < text.index("Summary of variables") < text.index("Missing quantities"),
          "Full report is the whole report, a page over the video, in the report's order")
    p.report = w.report_page                          # the checks below read the page
    from PySide6 import QtCore
    check("reviewed: yes (asked with the sheet on the screen)" in md and "provisional" not in md,
          "the report records that the sheet was examined, and how it knows")
    import re
    from PySide6 import QtCore
    folds = [l.strip() for l in p.report.page.toPlainText().splitlines() if l.strip().startswith(("▸", "▾"))]
    folded = any(l.startswith("▸") and "Stage by stage" in l for l in folds) and "_all_frames" not in p.report.page.document().toHtml()
    which = next((n for n, l in enumerate(folds) if "Stage by stage" in l), 0)
    p.report.page.anchorClicked.emit(QtCore.QUrl(f"mcdonald:details/{which}"))   # open Measurements, as a person would
    check(folded and folds and "The reasoning, in one paragraph" in folds[0] and "▾ Stage by stage" in p.report.page.toPlainText(),
          "the reasoning's paragraph and Measurements are folded at first, the paragraph's fold under the checklist, and the link "
          "under Measurements opens it", "; ".join(folds)[:120])
    pics = re.findall(r'<img[^>]*src="([^"]+)"[^>]*width="([0-9.]+)"', p.report.page.document().toHtml())
    check(pics and all(float(wd) <= measure_qt.PICTURE_WIDTH for _, wd in pics) and any("_all_frames" in src for src, _ in pics),
          "the pictures the steps drew are in the report page, under their step, the track sheet among them, none wider than "
          "the page", f"{len(pics)} pictures: " + ", ".join(src for src, _ in pics[:4]))
    # The page is a sheet of paper in the dark window (Jacob, 2026-11-22: "the white border of the plot makes it look like
    # it was pasted in ... or just make the background color of the report white"): a plot is drawn on white, and its white
    # is the page's, so nothing frames it.
    from urllib.parse import unquote
    from PySide6 import QtGui
    from mcdonald import paper
    sheet = p.report.page
    base, ink = (sheet.palette().color(QtGui.QPalette.ColorRole.Base), sheet.palette().color(QtGui.QPalette.ColorRole.Text))
    plot = next((case / unquote(src) for src, _ in pics if src.endswith(".png") and (case / unquote(src)).exists()), None)
    corner = QtGui.QImage(str(plot)).pixelColor(0, 0) if plot is not None else None
    shown = sheet.viewport().grab().toImage()
    check(sheet.paper and base.name() == paper.SHEET == "#ffffff" and ink.lightness() < 60 and corner is not None
          and corner.rgb() == base.rgb() and shown.pixelColor(3, 3).rgb() == base.rgb(),
          "the report's page is a sheet of paper in the window, dark ink on white, and a plot's own white is the page's: "
          "no border round it", f"page {base.name()}, ink {ink.name()}, {plot.name if plot else 'no plot'} "
          f"{corner.name() if corner else ''}")
    doc_ = sheet.document()
    blocks = [doc_.findBlockByNumber(i) for i in range(doc_.blockCount())]
    figures = [b for b in blocks if "\ufffc" in b.text()]
    check(figures and all(b.blockFormat().alignment() & QtCore.Qt.AlignmentFlag.AlignHCenter for b in figures),
          "and each picture is set in the middle of the column, as a figure is in print", f"{len(figures)} pictures")
    # The window's figures are files, drawn with Agg whatever screen there is (`figures.setup`, 2026-11-22): with
    # matplotlib's Qt backend each one built a window and a toolbar of matplotlib's own on the thread that measures.
    import matplotlib
    from PySide6 import QtWidgets as _QW
    theirs = [type(t).__name__ for t in _QW.QApplication.topLevelWidgets() if type(t).__module__.startswith("matplotlib")]
    check(matplotlib.get_backend().lower() == "agg" and not theirs,
          "the figures the window measured were drawn as files (Agg): matplotlib made no window of its own in this process",
          f"backend {matplotlib.get_backend()}; {theirs[:3]}")
    from PySide6 import QtWidgets as QW
    keep_where, asked = measure_qt.where_to_save, []
    measure_qt.where_to_save = lambda parent, start: asked.append(start) or str(case.parent / "saved report")
    try:
        save = next((b for b in p.report.findChildren(QW.QPushButton) if b.text() == "Save as PDF…"), None)
        if save is not None:
            save.click()
    finally:
        measure_qt.where_to_save = keep_where
    pdf = case.parent / "saved report.pdf"
    check(save is not None and save.isVisible() and pdf.exists() and pdf.read_bytes()[:5] == b"%PDF-"
          and asked and asked[0].endswith("PLANTED report.pdf") and p.report.saved.isVisible()
          and "saved report.pdf" in p.report.saved.text() and w.stack.currentWidget() is p.report,
          "Save as PDF… beside Open the folder writes the whole report as one PDF where the person says, named for the video, "
          "and the page says where it went (a tester, 2026-10-18: no button to download the report)",
          f"{asked[:1]}; {pdf.stat().st_size if pdf.exists() else 0} bytes")
    from PySide6 import QtGui
    shown = QtGui.QPixmap(p.sheet_path)
    check(not shown.isNull() and shown.width() <= 1980 and measure_qt.sheet_layout(w.clip)["cols"] == 6,
          "the sheet is laid out for a screen: six tiles across, not the command line's thirty", f"{shown.width()}x{shown.height()}")
    long = type("Clip", (), dict(n0=1, n1=5291, W=1920, H=1080))
    lay = measure_qt.sheet_layout(long)
    check(-(-5291 // lay["cols"]) * round(lay["tile"] * 1080 / 1920) <= 32767,
          "and on a long clip it grows wider rather than taller than a pixmap can be", f"{lay['cols']} across for 5291 frames")
    check("[kinematics]" in p.log.toPlainText() and "v_px" in p.log.toPlainText(), "what the command line prints as it goes is in the panel")
    check("integrity" not in p.case.stages and "layers" not in p.case.stages and "kinematics" in p.case.stages,
          "the stages unticked were left out", ", ".join(p.case.stages))

    # the same case as the command line makes, from the same marks: it is the same function
    other = home / "by-command"
    rc, out, err = command("run", video, "--track", case / "planted_autotrack.csv", "--marks", case / "planted_marks.json", "--n0", 1, "--n1", 14,
                           "--out", other, "--workdir", frames, "--skip", "layers,integrity", "--size-px", 21, "--size", link.size,
                           *(["--dark"] if link.dark else []), "--i-looked", "--json")
    d = json.loads(out) if rc == 0 else None
    mine = {n: st["fields"] for n, st in p.case.stages.items()}
    theirs = (d or {}).get("results", {}).get("fields", {})
    strip = lambda f: json.loads(json.dumps(f, default=lambda v: v.tolist() if hasattr(v, "tolist") else str(v)).replace(str(other), "X").replace(str(case), "X"))
    check(d is not None and strip(mine) == strip(theirs) and mine["kinematics"]["v_px_per_s"] == theirs["kinematics"]["v_px_per_s"],
          "`mcdonald run` on the files the window saved gives the same fields in every stage, to the last digit",
          f"v_px {mine['kinematics']['v_px_per_s']!r}" if d else err[-300:])
    check(d is not None and d["results"]["bottom_line"] == p.case.bottom_line(), "and the same bottom line", p.case.bottom_line()[:90])

    # closing the sheet is "no"
    with contextlib.redirect_stdout(io.StringIO()):
        p.start()
    QtTest_wait(lambda: p.sheet is not None and p.sheet.isVisible(), 120)
    p.sheet.close()
    QtTest_wait(lambda: not p.running() and p.case is not None, 180)
    md = (case / "planted_case.md").read_text(encoding="utf-8")
    check("NOT CONFIRMED" in md and "provisional" in md and "confirmation that the track sheet was examined" in md,
          "a sheet closed without an answer is a no: the report calls the object measurements provisional, and says what would close it")
    shown = QtTest_wait(lambda: p.report is not None and p.report.isVisible() and p.report.looked.isVisible(), 10)
    fields_before = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))["stages"]["kinematics"]["fields"]
    check(shown and p.report is w.report_card and w.report_card.banner.isVisible(),
          "measured again with the sheet closed, the card says the track is not yet checked by eye, with the button")
    if shown:
        w.do("report")                                # the page too, for the checks below: its banner and its text
        p.report = w.report_page
        p.report.looked.click()
    md = (case / "planted_case.md").read_text(encoding="utf-8")
    after = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))["stages"]
    check(shown and "looked at afterwards" in md and "provisional" not in md and "NOT CONFIRMED" not in md
          and after["verify"]["fields"]["reviewed"] is True and after["kinematics"]["fields"] == fields_before
          and not p.report.looked.isVisible() and "Stage by stage" in p.report.page.toPlainText()
          and ("looked at afterwards" in p.report.page.toPlainText()) == (0 in getattr(p.report.page, "opened", set())),
          "looked at later, the sheet is confirmed from the report page: the case is read back and written again, "
          "nothing measured, and the page shows it")

    # stopping
    with contextlib.redirect_stdout(io.StringIO()):
        p.start()
    from PySide6 import QtWidgets as QW
    p.show()
    next(b for b in p.findChildren(QW.QToolButton) if b.text() == "✕").click()
    check(not p.isVisible() and p.running() and not p._stop.is_set(),
          "while it measures the ✕ only puts the panel away: it does not stop (on PR23 it did, and v_px was never measured)")
    w.measure_button.click()                              # step 3's Stop measuring
    check(p._stop.is_set() and not w.measure_button.isEnabled(), "Stop measuring stops it, and says it is stopping",
          repr(w.measure_button.text()))
    QtTest_wait(lambda: p.sheet is not None and p.sheet.isVisible() or not p.running(), 120)
    if p.sheet is not None:
        p.answer_sheet(False)
    QtTest_wait(lambda: not p.running() and p.case is not None, 120)
    check(p.case is not None and "kinematics" not in p.case.stages and "ingest" in p.case.stages and (case / "planted_case.md").exists()
          and "stopped" in p.log.toPlainText(), "Stop leaves the stages not yet run out, and the report is written of the ones that ran",
          ", ".join(p.case.stages) if p.case else "")
    check("The measuring was stopped" in (case / "planted_case.md").read_text(encoding="utf-8"),
          "and the report says where it was stopped, not that the missing numbers need something (PR23: v_px 'needs a track')")

    # and inside a stage: minutes of layers must not have to be waited out. On two workers, whatever the machine:
    # the stop is looked for as each pair comes back, and on twelve the drawn clip's 19 pairs come back in one wave
    # (2026-10-10), before the stop -- which then lands in the second pass, and the first is not seen to be cut.
    from mcdonald import progress as _pg
    keep_cpus, _pg.cpus = _pg.cpus, (lambda allowed=True: 2)
    p.whole.setChecked(True)
    p.slow["layers"].setChecked(True)
    del steps[:]
    with contextlib.redirect_stdout(io.StringIO()):
        p.start()
    QtTest_wait(lambda: p.sheet is not None and p.sheet.isVisible() or not p.running(), 120)
    if p.sheet is not None:
        p.answer_sheet(True)
    in_layers = QtTest_wait(lambda: any(t.endswith("· Layers") and (d or 0) >= 1 for t, d, _, _ in steps) or not p.running(), 180)
    p.close()                                         # as the window does when it closes: the panel goes, and it is waited for
    ended = p.wait_for_the_step(120)
    QtTest_wait(lambda: not p.running() and p.case is not None, 120)
    check(ended and not p.running() and (p.report is None or not p.report.isVisible() or p.report.label.text()),
          "closed while it measures, the panel is waited for: the step ends and the report of what ran is written before the "
          "program may end (it was a daemon thread nothing waited for)")
    p.show()
    last = max((d for t, d, _, _ in steps if t.endswith("· Layers")), default=None)
    total = next((n for t, _, n, _ in steps if t.endswith("· Layers")), None)
    check(in_layers and p.case is not None and last is not None and last < total and "kinematics" not in p.case.stages
          and any("stopped before it finished" in why for _, why in p.case.stages.get("layers", {}).get("no_power", []))
          and "Stopped" in p.now.text(),
          "Stop during layers ends it there -- it does not have to be waited out -- and the report says that stage was stopped",
          f"stopped at pair {last} of {total}")
    p.slow["layers"].setChecked(False)
    _pg.cpus = keep_cpus

    if w.report_page is not None:
        w.report_page.close()
    w.do("report")
    check(w.report_page is not None and w.report_page.isVisible(), "Measure -> Show the case report opens it again later")
    row = next(a for a in actions.ACTIONS if a.id == "measure")
    check("track sheet" in row.help and "mcdonald run" in row.help, "and the menu's line of help says what Measure is, and that it asks about the sheet")
    p.close()
    w.measure_button.click()
    check(p.isVisible() and "(m)" in w.measure_button.toolTip(), "there is a button for it, the third step, its tip naming its key: what comes after the link")

    w.do("first_run")
    text = w.first_run_page.page.toPlainText()
    heads = [h for h, _ in actions.first_run()]
    check(w.first_run_page.isVisible() and all(h in text for h in heads) and text.index("Two clicks") < text.index("Link") < text.index("Measure"),
          "Help -> Getting started walks through the job in the order it is done", ", ".join(heads))
    check(not w.first_run_page.page.paper, "Help is the window's own page, in the window's colours: only a case's pages are paper")
    named = {a.id: mark_qt.native_keys(actions.spoken(a.keys[0])) if a.keys else f"{a.menu} -> {a.text}"
             for a in actions.ACTIONS}                # ⌘ on a Mac; a row with no key is named by its menu
    import re
    used = set(re.findall(r"{(\w+)}", " ".join(t for _, t in actions.FIRST_RUN)))
    check(used and used <= set(named) and all(f"Press {named[i]}" in text or named[i] in text for i in used),
          "and every key it names is taken from the table the menus are made from", ", ".join(sorted(used)))
    w._closing = True
    w.close()
    mark_qt.complain, measure_qt.complain = keep


def drive_several(td):
    """More than one object in a video. Jacob, 2026-10-06, after Galileo flyer 1's four things: "Is
    there a way for the GUI to find/follow/measure multiple objects at once?" A report is about one
    object, so several objects are several reports: the rows ticked on Find's list each get a folder
    with their marks, and `several.run_each` -- what `mcdonald run --each` is a command line over --
    follows and measures them in turn. Nobody is asked about a track along the way; each report says
    so until someone has looked. Held to the command line: the same numbers from the same marks."""
    print("\nfinder: more than one object, a report each")
    import re
    from PySide6 import QtWidgets
    from mcdonald import find_qt, mark_qt, several, several_qt, stages
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_cli import mcdonald as command, planted_video
    from test_measurement import TwoPlanted
    home = Path(td) / "several"
    home.mkdir()
    truth, video = planted_video(home, TwoPlanted(n1=24, seen=range(1, 25)), "two")
    case, frames = home / "case", home / "frames"
    said = []
    keep = mark_qt.complain, find_qt.complain, several_qt.complain
    mark_qt.complain = find_qt.complain = several_qt.complain = lambda parent, text: said.append(text)
    w = mark_qt.open_session(str(video), 1, 24, out=str(case), workdir=str(frames))
    w.mode_button.click()                             # the steps: Advanced Mode, pressed (a window starts without it)
    w.show()

    def end():
        sp = w.several_panel
        for d in (sp.pages if sp is not None else []):
            d.close()
        w._closing = True
        w.close()
        mark_qt.complain, find_qt.complain, several_qt.complain = keep

    w.do("several")
    check(w.several_panel is not None and not w.several_panel.isVisible() and "no list of objects yet" in w.note.text()
          and not w.several_button.isVisible(),
          "before any object is chosen, Measure → The objects of this video says there is no list, and how to make one", repr(w.note.text()[:60]))
    w.do("find")
    p = w.find_panel
    got = QtTest_wait(lambda: not p.running() and len(p.proposals) >= 2 and p.go.isEnabled(), 240)
    on = lambda q, where: float(np.median([np.hypot(q.track[n][0] - where(n)[0], q.track[n][1] - where(n)[1]) for n in q.frames])) < 5.0
    both = [next((i for i, q in enumerate(p.proposals) if on(q, where)), None) for where in (truth.truth, truth.truth2)]
    ok = check(got and None not in both and both[0] != both[1], "Find lists both of the things that move", f"rows {both} of {len(p.proposals)}")
    if not ok:
        end()
        return
    check(all(not r.tick.isChecked() for r in p.rows) and not p.several_bar.isVisible() and "more than one object" in p.what.text(),
          "each row can be ticked as one of several; none is at first, and the words above the list say what a tick is for")
    p.rows[both[0]].tick.setChecked(True)
    check(p.several_bar.isVisible() and p.several_text.text().startswith("1 ticked"), "a tick brings up the button under the list",
          repr(p.several_text.text()))
    p._show(p.proposals)                              # the list drawn again, as it is each time the search reports: the tick stays
    check(p.rows[both[0]].tick.isChecked(), "a tick outlives the list being drawn again")
    p.rows[both[1]].tick.setChecked(True)
    check(p.several_text.text().startswith("2 ticked") and find_qt.SEVERAL == p.several_go.text(), "two ticked, and it says so",
          repr(p.several_text.text()))
    p.several_go.click()
    sp = w.several_panel
    ok = check(sp is not None and sp.isVisible() and not p.isVisible() and sorted(sp.rows) == [1, 2] and sp.running() and not w.ms.count(),
               "the button puts Find away and opens the list of objects, which starts on the first; the window's own marks are not touched")
    if not ok:
        end()
        return
    ms1 = mark.MarkSet("two", str(video), 30.0).load(case / "object-1" / "two_marks.json")
    obj1 = ms1.marks.get("object", {})
    check(sorted(d.name for d in case.iterdir() if d.is_dir()) == ["object-1", "object-2"] and len(obj1) >= 2
          and {ms1.kind("object", n) for n in obj1} == {"proposed"} and "accepted at the window by a person" in ms1.how_of("object", min(obj1))
          and (case / "object-2" / "two_marks.png").exists(),
          "each ticked row is a folder under the video's, with its marks saved as proposed and the strip that shows them")
    # Stop, at once: the object under way ends where it is, the next is left as it is
    QtTest_wait(lambda: sp._now is not None or not sp.running(), 60)
    sp.halt.click()
    QtTest_wait(lambda: not sp.running(), 240)
    states = {k: re.sub(r"<[^>]+>", "", r.state.text()) for k, r in sp.rows.items()}
    check("Stopped before it was finished" in states[1] and "Not measured yet" in states[2] and sp.go.isVisible() and "(2)" in sp.go.text()
          and not sp.halt.isVisible() and (case / "object-1" / "two_case.md").exists() and not (case / "object-2" / "two_case.md").exists(),
          "Stop ends the step under way: the first object's report covers the steps that ran, the second is left as it is, and "
          "one button offers the rest", f"{states}; {sp.go.text()!r}")
    shown, turns = [], []
    sp.begun.connect(lambda name: shown.append((name, w.steps[2].command.text())))
    gems = w.steps[2].jewels
    sp.told.connect(lambda t: turns.append((t.k, t.state, list(gems.names), gems.done, gems.isVisible())))
    sp.go.click()
    done = QtTest_wait(lambda: not sp.running() and all(several.measured(r.thing) for r in sp.rows.values()), 900)
    check(shown and all(t == stages.COMMAND[n] for n, t in shown) and "mark" in {t for _, t in shown},
          "while the queue runs, step 3's oval names each stage's command, mark while an object is followed",
          str(sorted({t for _, t in shown})))
    lit = [d for _, _, _, d, _ in turns]
    check(turns and all(len(names) == 2 and on for _, _, names, _, on in turns) and lit == sorted(lit) and lit[0] == 0 and lit[-1] == 2
          and gems.isHidden(),
          "and its jewels are the objects, one each, lit as each one's turn is over; when the queue ends they go",
          ", ".join(f"object {k} {st}: {d} lit" for k, st, _, d, _ in turns))
    states = {k: re.sub(r"<[^>]+>", "", r.state.text()) for k, r in sp.rows.items()}
    ok = check(done and not said and all("Done: followed on" in x and "has not been looked at yet" in x for x in states.values())
               and all(r.report.isVisible() for r in sp.rows.values()) and "2 of 2 reports are ready" in sp.now.text(),
               "pressed, it follows and measures both to the end, and each row says how far its object was followed",
               f"{states}" + (f"; {said[-1][:80]}" if said else ""))
    if not ok:
        end()
        return
    check(w.steps[0].stage == "done" and "2 objects chosen" in w.steps[0].state.text() and w.steps[2].stage == "done"
          and "2 of 2 reports are ready" in w.steps[2].state.text() and w.several_button.isVisible(),
          "the three steps say how the objects stand, and step 3 has the button that shows them", repr(w.steps[2].state.text()))
    rc, out, err = command("run", video, "--marks", case / "object-1" / "two_marks.json", "--n0", 1, "--n1", 24, "--out", home / "alone",
                           "--workdir", frames, "--skip", "integrity", "--json")
    try:
        one, queued = json.loads(out), json.loads((case / "object-1" / "two_case.json").read_text(encoding="utf-8"))
        same = all(one["results"]["fields"][s] == queued["stages"][s]["fields"] for s in ("kinematics", "layers", "flicker", "groups"))
        v = queued["stages"]["kinematics"]["fields"].get("v_px_per_s")
    except (ValueError, KeyError) as ex:
        same, v = False, repr(ex)
    check(rc == 0 and same, "an object measured from the window's list is that object measured by `mcdonald run --marks`: the same "
                            "numbers, to the digit", f"v = {v} px/s")
    # the list as a page, and a track sheet looked at afterwards
    page = sp.show_list()
    text = page.page.toPlainText() if page is not None else ""
    check("Object 1" in text and "Object 2" in text and text.count("not looked at yet") == 2,
          "Open the list shows one page that lists them, each with its track sheet not yet looked at", text[:60].replace("\n", " "))
    check(page is not None and page.page.paper, "the list is on paper too, as the reports it leads to")
    d = sp.open_report(1)
    check(d is not None and d.banner.isVisible(), "an object's report opens as any report does, with the line at its top that "
                                                  "nobody has said its track sheet shows the object")
    d.looked.click()
    QtTest_wait(lambda: "You have looked" in sp.rows[1].state.text(), 10)
    check(not d.banner.isVisible() and "You have looked at its track sheet" in sp.rows[1].state.text()
          and "has not been looked at yet" in sp.rows[2].state.text()
          and (case / "two_objects.md").read_text(encoding="utf-8").count("not looked at yet") == 1,
          "said there, it is said in the report, in that object's row, and in the list on disk")
    # one of them brought into the window, for the work only a hand can do
    sp.rows[2].bring.click()
    obj = w.ms.marks.get("object", {})
    check(Path(w.out).parent == case / "object-2" and len(obj) >= 2 and {w.ms.kind("object", n) for n in obj} == {"proposed"}
          and "Object 2 is open here" in w.note.text(),
          "Open in the window brings an object's marks into the window, which then saves to that object's folder", repr(w.note.text()[:50]))
    QtTest_wait(lambda: not w.linking() and w.links.get(0) is not None and w.links[0].done, 90)
    link = w.links.get(0)
    second = truth.truth if both[0] > both[1] else truth.truth2       # the objects are numbered in the list's order: object 2 is the lower row
    off = max((np.hypot(x - second(n)[0], y - second(n)[1]) for n, (x, y) in link.track.items()), default=99.0) if link else 99.0
    check(link is not None and len(link.track) >= 8 and off < 3.0 and sp.base == case,
          "and follows it there, on that object; the list still belongs to the video's own folder", f"{len(link.track) if link else 0} frames, worst {off:.1f} px")
    w.do("measure")
    mp = w.measure_panel
    check(mp is not None and not mp.avoid.isHidden() and not mp.avoid.isChecked()
          and [q.parent.name for q in mp.others()] == ["object-1"] and "--avoid" in mp.avoid.toolTip(),
          "measured from there, the form offers to keep its apertures clear of the other object (the command line's --avoid), "
          "not ticked unless asked", str([q.parent.name for q in mp.others()]) if mp else "")
    mp.put_away()
    texts = []
    for root in (sp, p):
        for x in [root] + root.findChildren(QtWidgets.QWidget):
            texts += [x.toolTip()] + [getattr(x, name)() for name in ("text", "placeholderText") if callable(getattr(x, name, None))]
    texts = [re.sub(r"<[^>]+>", " ", x) for x in texts if x and x.strip()]
    found = sorted({(re.search(pat, x, re.I if pat != r"\bDN\b" else 0).group(0), x[:50]) for x in texts for pat in TRADE_WORDS
                    if re.search(pat, x, re.I if pat != r"\bDN\b" else 0)})
    check(len(texts) > 20 and not found, "and what the list and the ticks say is in plain words, as the rest of the window is",
          f"{len(texts)} pieces of text; " + "; ".join(f"{a!r} in {b!r}" for a, b in found[:4]))
    end()


def drive_closing(td):
    """The window closed while a link's thread writes its track strip (Windows CI run 170, 2026-12-05). After following,
    the thread writes each strip into the window's temporary folder; the close removed that folder without waiting for
    it, and on Windows a file being written cannot be deleted: the PermissionError (WinError 32) came out of closeEvent
    and the close failed. On Linux an open file can be deleted, so here the folder is a stand-in that refuses as Windows
    does -- its removal raises PermissionError while a file in it is held open -- and the strip is held open a while
    after it is written. And a folder that cannot be removed at all (a virus scanner or a viewer holding a file) must
    not stop a video going or the window closing: it is left for the system's own cleaning of its temporary files."""
    print("\nfinder: closing while a track strip is being written")
    from mcdonald import forensics, mark_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_cli import planted_video
    home = Path(td) / "closing"
    home.mkdir()
    truth, video = planted_video(home)
    case, frames = home / "case", home / "frames"
    HOLD = 3.0                                        # seconds the strip is held open; the window waits up to LINK_WAIT
    held, writing, writers, began, made = set(), threading.Event(), [], [], []

    class Folder:
        """The window's TemporaryDirectory as Windows treats it: removing it raises PermissionError while a file in it
        is open, or always (`refuse`: a file held by another program)."""
        def __init__(self, real, refuse=False):
            self.real, self.name, self.refuse, self.asked = real, real.name, refuse, []
            made.append(real)

        def cleanup(self):
            self.asked.append((sorted(held), time.monotonic() - began[0] if began else None))
            if self.refuse or held:
                raise PermissionError(13, "The process cannot access the file because it is being used by another process",
                                      next(iter(held), self.name))
            self.real.cleanup()

    real_strip = forensics.track_strip

    def slow_strip(clip, trk, out, **kw):
        """The strip written, then held open for a while: a slow disk, a busy computer."""
        writers.append(threading.current_thread())
        ns = real_strip(clip, trk, out, **kw)
        with open(out, "ab"):
            held.add(out)
            writing.set()
            time.sleep(HOLD)
            held.discard(out)
        return ns

    said, keep = [], mark_qt.complain
    mark_qt.complain = lambda parent, text: said.append(text)
    forensics.track_strip = slow_strip
    raised = None
    try:
        w = mark_qt.open_session(str(video), 1, 24, out=str(case), workdir=str(frames))
        w.mode_button.click()                         # following from marks by hand: Advanced Mode
        for n in (2, 5):
            w.ms.add("object", n, *truth.truth(n))
        w.marks_changed()
        folder = w._tmp = Folder(w._tmp)
        w.do("link")
        got = QtTest_wait(writing.is_set, 60)
        w._closing = True
        began.append(time.monotonic())
        try:
            w.close()
        except Exception as ex:                       # PySide6 hands an exception in closeEvent back to close()'s caller
            raised = ex
        took = time.monotonic() - began[0]
    finally:
        forensics.track_strip = real_strip
    alive = [t for t in writers if t.is_alive()]
    check(got and raised is None and not w.isVisible() and not alive and len(folder.asked) == 1 and folder.asked[0][0] == [],
          "closing the window while a link's thread writes its track strip: the window waits for the thread, then removes "
          "its folder, and the close does not fail (Windows CI run 170: a file being written cannot be deleted there)",
          f"strip held {HOLD:g} s; " + (f"{type(raised).__name__}: {raised}; " if raised else "")
          + (f"removal asked {folder.asked[0][1]:.2f} s into the close with {len(folder.asked[0][0])} file(s) open; "
             if folder.asked else "removal never asked; ") + f"close took {took:.2f} s; thread still running: {bool(alive)}")
    for t in writers:
        t.join(10)

    # a folder that cannot be removed at all: the video still goes, and the window still closes
    w = mark_qt.open_session(str(video), 1, 24, out=str(case), workdir=str(frames))
    stuck, raised = Folder(w._tmp, refuse=True), None
    w._tmp = stuck
    try:
        w.unload()
    except Exception as ex:
        raised = ex
    check(raised is None and stuck.asked and w.clip is None and w.stack.currentWidget() is w.home,
          "a folder the window cannot remove (on Windows, a file in it held open by a virus scanner or a viewer) does not "
          "stop the video going, as it does when another is opened: the window is left empty and ready",
          f"{type(raised).__name__}: {raised}" if raised else f"removal refused {len(stuck.asked)} time(s)")
    if w._tmp is stuck:                               # the video did not go (the close's fix taken out): it goes now
        w._tmp = stuck.real
        w.unload()
    w = mark_qt.open_session(str(video), 1, 24, out=str(case), workdir=str(frames), window=w)
    stuck, raised = Folder(w._tmp, refuse=True), None
    w._tmp = stuck
    w._closing = True
    try:
        w.close()
    except Exception as ex:
        raised = ex
    check(raised is None and stuck.asked and not w.isVisible() and not said,
          "nor the window closing: it closes, and the folder is left for the system's own cleaning of its temporary files",
          (f"{type(raised).__name__}: {raised}" if raised else f"removal refused {len(stuck.asked)} time(s)")
          + (f"; {said[-1][:80]}" if said else ""))
    mark_qt.complain = keep
    for real in made:                                 # what the stand-ins kept from being removed
        try:
            real.cleanup()
        except OSError:
            pass


def drive_on_its_side(td):
    """A phone held upright codes its frames on their side and writes a display rotation beside them (clip W,
    2026-11-01); ffmpeg turns them as it decodes. The window must open such a clip upright: the chooser's player
    reads the frames turned, and the marking window lays its view over the turned frame, so that a click lands on
    the frame's own pixel. Until 0.4.1 `probe` took the coded size, the view was laid out on its side, and the ring
    on the track sheet was drawn in the sea. The rotation is set on a stream copy (ffmpeg 6 and newer; older skip)."""
    print("\nfinder: a clip coded on its side, a phone held upright")
    from PySide6 import QtGui
    from mcdonald import mark, mark_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    coded, video = Path(td) / "coded.mp4", Path(td) / "tall.mov"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30", "-frames:v", "24",
                    "-pix_fmt", "yuv420p", str(coded)], check=True)
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-display_rotation", "90", "-i", str(coded), "-c", "copy", str(video)],
                       check=True, capture_output=True)
    except subprocess.CalledProcessError:
        print("  SKIP  this ffmpeg cannot write a display rotation (6.0 and newer can)")
        return
    clip = vf.Clip(video, f"{td}/frames_tall", extract=False)
    if not clip.info.get("rotation"):
        print("  SKIP  this ffmpeg wrote no display rotation to the file")
        return
    truth = vf.Clip(video, f"{td}/frames_tall")                     # extracted: upright, 180 wide and 320 tall
    check((clip.W, clip.H) == (180, 320) and truth.rgb(1).shape == (320, 180, 3),
          "the clip opens at the size of the frames ffmpeg decodes: taller than wide", f"{clip.W}x{clip.H}, coded {clip.info['coded_width']}x{clip.info['coded_height']}")
    d = mark_qt.RangeChooser(clip)
    d.show()
    got = QtTest_wait(lambda: d.preview.pixmap() is not None and not d.preview.pixmap().isNull(), 15)
    which, shape = None, None
    if got:
        img = d.preview.pixmap().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB888)
        a = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())
        a = a[:, :3 * img.width()].reshape(img.height(), img.width(), 3).astype(np.float32)
        shape = a.shape
        if shape == (320, 180, 3):
            err = {n: float(np.abs(truth.rgb(n) - a).mean()) for n in truth.frames()}
            which = min(err, key=err.get)
    n = d.shown if d.shown is not None else d.n
    check(got and (d.reel.w, d.reel.h) == (180, 320) and shape == (320, 180, 3) and which == n,
          "the chooser's player reads it upright, and the frame on its screen is the extracted frame of that number",
          f"reel {d.reel.w}x{d.reel.h}, on screen {shape}, frame {which} for {n}")
    d.reel.close()
    d.close()
    rig = QtRig(truth, mark.MarkSet("tall", str(video), truth.fps), f"{td}/tall")
    check((rig.m.view.W, rig.m.view.H) == (180, 320) and rig.shows(truth.n0),
          "the marking window lays its view over the upright frame, and shows its pixels", f"view {rig.m.view.W}x{rig.m.view.H}")
    click(rig, xy=(60.0, 250.0))                                    # a place the coded frame does not have: 250 is past 180
    rig.settle()
    drawn = rig.drawn()
    check(len(drawn) == 1 and abs(drawn[0][0] - 60.0) <= 0.5 and abs(drawn[0][1] - 250.0) <= 0.5,
          "a click at (60, 250), below where the coded frame ends, is a mark at (60, 250)", f"{drawn}")
    rig.close()


def drive_one_window(td):
    """One window (Jacob, 2026-10-07: "minimize pop-up windows whenever possible ... keep everything inside
    the main window"). The window opens with nothing in it and the start screen as a small dialog over it; a
    video opens into it in place -- which part of it is asked on a page of the window, the wait for its frames
    is a page too -- and so does the next one; the report, the overview, the strip after a save and Help are
    pages over the video, with the video's own keys off while one is in front; and the only windows of their
    own are the desktop's file dialogs, the alerts and About."""
    print("\nfinder: one window")
    from PySide6 import QtCore, QtWidgets
    from mcdonald import mark_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    video, cases = Path(td) / "drawn.mp4", Path(td) / "cases"
    if not video.exists():                            # drive_extraction draws it first in the suite; alone (tools/drive_one.py), here
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30000/1001",
                        "-frames:v", "90", "-pix_fmt", "yuv420p", str(video)], check=True)
    said, keep = [], mark_qt.complain
    mark_qt.complain = lambda parent, text: said.append(text)
    w = mark_qt.QtMarker(cases=str(cases), workdir=f"{td}/frames3")
    w.show()
    QtTest_wait(w.isVisible, 5)
    check(w.clip is None and w.stack.currentWidget() is w.home and not w.side.isEnabled() and w.windowTitle() == "mcDonald"
          and "Open a video" in w.home.hint.text(),
          "the window opens with nothing in it: a home page, the side panel grey, a line saying what to do")
    live = {i for i, a in w.acts.items() if a.isEnabled()}
    check(live == mark_qt.ANYTIME, "and only the keys that need no video are live", str(sorted(live)))
    check(not w.dock.isVisible() and not w.auto_card.isVisibleTo(w),
          "and no right column: \"Measure the object\" shows only once a video is open (Jacob, 2026-10-12)")

    home = w.home
    check(home.isVisible() and home.open_button.isVisible() and home.catalog_button.isVisible() and "saved to" in home.where.text()
          and " free)" in home.where.text() and home.change.isVisible() and home.recent_box.isVisible() == bool(home.recent_buttons)
          and not [x for x in QtWidgets.QApplication.topLevelWidgets() if x.isVisible() and x is not w and not isinstance(x, mark_qt.QtMarker)],
          "the home page is the start screen: what this is, the two ways to open a video, where the data goes, the recent "
          "videos when there are any; and no dialog over it (Jacob, 2026-10-08)")
    seen = []

    # a video into it, in place: the segment chosen on a page, the frames saved behind a bar on a page
    busy, tall, was = [], [], mark_qt.show_busy

    def show_busy(parent, box):
        busy.append((parent is w, box.title_))
        was(parent, box)
        for _ in range(10):                           # the column was hidden: shown, it is laid out over a few turns
            QtWidgets.QApplication.processEvents()
        tall.append((w.panel_area.isVisible(), w.ask_area.isVisible(), box.height(), too_tall(w), box.width(), box.bar.width()))
    mark_qt.show_busy = show_busy
    Open = QtWidgets.QDialogButtonBox.StandardButton.Open

    def on_chooser(fn):
        def poll():
            d = w.chooser
            if d is not None and w.stack.currentWidget() is d:
                fn(d)
            else:
                QtCore.QTimer.singleShot(60, poll)
        QtCore.QTimer.singleShot(60, poll)

    def pick(d):
        seen.append(("page", w.acts["play"].isEnabled(), w.acts["quit"].isEnabled(), w.side.isEnabled()))
        seen.append(("column", w.dock.isVisible(), d.panel.isVisible(), w.dock.isAncestorOf(d.panel), d.isAncestorOf(d.panel),
                     d.isAncestorOf(d.preview), w.panel_area.isVisible()))
        d.first.setValue(5)
        d.last.setValue(30)
        d.buttons.button(Open).click()
    del seen[:]
    on_chooser(pick)
    got = mark_qt.open_session(str(video), workdir=f"{td}/frames3", cases=str(cases), window=w)
    mark_qt.show_busy = was
    check(got is w and w.clip is not None and (w.clip.n0, w.clip.n1) == (5, 30) and w.stack.currentWidget() is w.split
          and seen[0] == ("page", False, True, False) and w.side.isEnabled() and w.windowTitle() == "drawn — mcDonald",
          "the video opens into the same window: which part of it was a page here, with the video's keys off and the side "
          "panel grey, and the window then shows it", f"{seen}")
    check(seen[1] == ("column", True, True, True, False, True, False) and w.dock.isVisible()
          and (w.steps_box if w.advanced else w.auto_card).isVisible() and w.ask_area.isHidden(),
          "the segment step: the player on the page at the left, its questions a card in the right column in place of the "
          "side panel (Jacob, 2026-10-12); once the video is open, the side panel with Measure the object (or, in Advanced "
          "Mode, the three steps in its place)", f"{seen[1:]}; advanced {w.advanced}")
    check(busy == [(True, "Saving the frames as pictures")] and w.clip.n_extracted() == 26,
          "the frames were saved behind a bar on a page of the window", str(busy))
    check(len(tall) == 1 and tall[0][:2] == (False, False) and 0 < tall[0][2] < w.dock.height() / 2 and not tall[0][3],
          "its card was all the right column held, and only as tall as what it holds -- not the column's whole height "
          "(Jacob, 2026-10-15)", f"{tall} in a column {w.dock.height()} high")
    check(len(tall) == 1 and tall[0][4] >= 360 and tall[0][5] >= 200,
          "and as wide as the side panel's cards, so its bar is not squeezed by the command's oval beside it (2026-10-21)",
          f"card {tall[0][4] if tall else '?'} px, bar {tall[0][5] if tall else '?'} px")
    # another video: the chooser cancelled leaves the first; chosen, the second takes its place
    second = Path(td) / "second.mp4"
    shutil.copy(video, second)
    seen = []
    on_chooser(lambda d: seen.append((w.clip, w.side.isEnabled(), w.report_card.isVisible()))
               or d.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).click())
    w.open_clip(str(second))
    check(seen == [(None, False, False)] and w.clip is None and w.stack.currentWidget() is w.home and w.chooser is None,
          "File -> Open a video: the one that was open goes first, so the column is reset while the next is chosen "
          "(Jacob, 2026-10-07); cancelled on its page, the window stays empty", str(seen))
    on_chooser(lambda d: (d.first.setValue(1), d.last.setValue(12), d.buttons.button(Open).click()))
    w.open_clip(str(second))
    check(w.ms.tag == "second" and (w.clip.n0, w.clip.n1) == (1, 12) and w.isVisible() and w.stack.currentWidget() is w.split,
          "opened, the second takes the first one's place in the same window")
    tops = [x for x in QtWidgets.QApplication.topLevelWidgets() if x.isVisible() and x.isWindow()]
    others = [x for x in tops if not isinstance(x, mark_qt.QtMarker)]        # the suite's own rig is a main window too
    check(w in tops and not others and not said,
          "through all of that, no window but the main one is open -- nothing was left as a dialog -- and nothing was complained of",
          ", ".join(type(x).__name__ for x in tops) + ("; " + said[-1][:80] if said else ""))
    w._closing = True
    w.close()
    mark_qt.complain = keep


def drive_opening_another(td):
    """Another video opened while one is on its way in (Jacob, 2026-10-19: "When opening a new clip, make sure the old
    clip closes while the new one loads"). The video that was open goes from the screen at once -- the window said
    nothing, and showed its last frame, while the next file was looked at -- and one still on its way in (its segment
    being chosen, its frames being saved) is stopped: the next opened inside its wait, and it then came back over the
    next when that wait was over."""
    print("\nfinder: another video, opened while one is on its way in")
    from PySide6 import QtCore, QtWidgets
    from mcdonald import forensics as vf
    from mcdonald import mark_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    home = Path(td) / "opening"
    home.mkdir(exist_ok=True)
    first, then = home / "first.mp4", home / "then.mp4"
    # long enough that its frames take seconds to save even on a fast machine: GitHub's Windows runner saved 300 at 640x360
    # in a second, before the stop came (run 79, 2026-10-19), and the check below could not hold
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30", "-frames:v", "600",
                    "-pix_fmt", "yuv420p", str(first)], check=True)
    shutil.copy(first, then)
    keep_home, said, keep = os.environ.get("MCDONALD_HOME"), [], (mark_qt.complain, mark_qt.choose_video, mark_qt.show_busy, vf.Clip)
    os.environ["MCDONALD_HOME"] = str(home / "store")     # each video's frames in a folder of its own, none on disk yet
    mark_qt.complain = lambda parent, text: said.append(text)
    Open, Cancel = QtWidgets.QDialogButtonBox.StandardButton.Open, QtWidgets.QDialogButtonBox.StandardButton.Cancel

    def on_chooser(w, fn, name):
        def poll():
            d = w.chooser
            if d is not None and d.clip.video.name == name and w.stack.currentWidget() is d:
                fn(d)
            else:
                QtCore.QTimer.singleShot(40, poll)
        QtCore.QTimer.singleShot(40, poll)

    def choose(d, a, b):
        d.first.setValue(a)
        d.last.setValue(b)
        d.buttons.button(Open).click()

    class Paints(QtCore.QObject):
        n = 0

        def eventFilter(self, obj, e):
            Paints.n += e.type() == QtCore.QEvent.Type.Paint
            return False
    try:
        w = mark_qt.QtMarker(cases=str(home / "cases"))
        w.show()
        QtTest_wait(w.isVisible, 5)
        on_chooser(w, lambda d: choose(d, 1, 30), "first.mp4")
        mark_qt.open_session(str(first), cases=str(home / "cases"), window=w)
        paints, seen = Paints(), {}
        w.home.installEventFilter(paints)

        def looked_at(*a, **k):                       # the first thing done with the next file: ffprobe, which does not turn the loop
            seen.setdefault("probe", (w.clip, w.stack.currentWidget() is w.home, Paints.n, w.home.hint.text()))
            return keep[3](*a, **k)
        vf.Clip = looked_at
        on_chooser(w, lambda d: choose(d, 1, 30), "then.mp4")
        mark_qt.choose_video = lambda parent=None: str(then)
        w.do("open_clip")                             # File -> Open a video..., the file chosen
        vf.Clip = keep[3]
        check(w.ms is not None and w.ms.tag == "then" and seen.get("probe", (1,))[0] is None and seen["probe"][1]
              and seen["probe"][2] > 0 and seen["probe"][3] == "Opening then.mp4…",
              "the video that was open goes from the screen at once: the window is drawn empty, saying what opens, "
              "before the next file is looked at -- not left on the old video's last frame until the next page is drawn",
              str(seen))

        # its segment being chosen: File -> Open another stops it, and the other opens in its place, alone
        w.unload()
        mark_qt.choose_video = lambda parent=None: str(then)
        log = []

        def first_asks(d):
            log.append("first asks")
            on_chooser(w, lambda d2: (log.append(("then asks", [p.title_ for p in w._pages])), choose(d2, 1, 20)), "then.mp4")
            w.do("open_clip")
            log.append(("first's page", d in w._pages, d.isVisible()))
            QtCore.QTimer.singleShot(4000, lambda: d._done is None and d.reject())     # left asking (as before): fail, not hang
        on_chooser(w, first_asks, "first.mp4")
        got = mark_qt.open_session(str(first), cases=str(home / "cases"), window=w)
        QtTest_wait(lambda: False, 0.3)
        check(got is w and w.ms.tag == "then" and (w.clip.n0, w.clip.n1) == (1, 20) and w.chooser is None and not w._pages
              and log == ["first asks", ("first's page", False, False), ("then asks", ["then.mp4"])]
              and w._opening is None and not said,
              "File -> Open while a video's segment is being chosen: that page goes at once, the next video's is the only "
              "one, and the next video opens and stays -- before, it opened over the first's page, which then opened the "
              "first over it", str(log) + (f"; {said[-1][:80]}" if said else ""))

        # its frames being saved: stopped, and the other opens in its place. Asked for once ffmpeg has written a frame
        # past the 30 saved above, so that the stop finds it writing (docs/method.md section 138)
        w.unload()
        log, when = [], {}
        whole = vf.Clip(str(first), None, 1, 600, extract=False)

        def stamp(what):
            when.setdefault(what, (time.monotonic(), whole.n_extracted()))

        def busy(parent, box):
            keep[2](parent, box)
            if box.title_.startswith("Saving") and not log:
                log.append(box.label.text())
                stamp("shown")
                on_chooser(w, lambda d2: (log.append(("then asks", w.busy_slot.count())), choose(d2, 1, 20)), "then.mp4")
                cancel = box.cancel
                box.cancel = lambda: (stamp("stopped"), cancel())

                def open_once_writing():                  # from inside the wait, as a menu is
                    if whole.n_extracted() <= when["shown"][1] and time.monotonic() < when["shown"][0] + 20 * PATIENCE:
                        QtCore.QTimer.singleShot(10, open_once_writing)
                        return
                    stamp("Open")
                    w.do("open_clip")
                QtCore.QTimer.singleShot(0, open_once_writing)
        mark_qt.show_busy = busy
        on_chooser(w, lambda d: choose(d, 1, 600), "first.mp4")
        got = mark_qt.open_session(str(first), cases=str(home / "cases"), window=w)
        stamp("then.mp4 open")
        mark_qt.show_busy = keep[2]
        check(got is w and w.ms.tag == "then" and log[:1] == ["Saving 600 frames from first.mp4"] and log[1:] == [("then asks", 0)]
              and w.busy_slot.count() == 0 and w._opening is None and not said,
              "File -> Open while a video's frames are being saved: that wait goes (its card gone), and the next video "
              "opens and stays -- before, it opened inside that wait, and the first then replaced it",
              str(log) + (f"; {said[-1][:80]}" if said else "")
              + f"; got the window {got is w}, open {getattr(w.ms, 'tag', None)}, cards {w.busy_slot.count()}, "
                f"opening {w._opening is not None}")
        # ... and stopped part way, and nothing goes on saving them. On GitHub's Windows runner the 600 frames were all
        # saved before the stop landed (runs 135, 138; said, not failed, in 0.6.0 and 0.6.1): its ffmpeg.exe is
        # Chocolatey's shim, which starts the real ffmpeg.exe as a child of its own, and the stop ended the shim alone.
        # The child wrote on to the last frame, and the extraction waited for it, its output being the child's too (run
        # 147, without the fix: the stop set 0.02 s after the card came, the output closed 2.0 s later with all 600). At
        # 0.5.10 it held there by luck: the extraction did not wait, and the check read the frames while the child was
        # still writing them (run 146: 95 when it came back, 600 1.3 s later). `clip.end` ends the shim and what it
        # started (section 138; run 148, with it: the output closed 0.4 s after the stop, with 57).
        QtTest_wait(lambda: False, 1.0)
        stamp("a second later")
        t0 = when["shown"][0]
        said_when = ", ".join(f"{k} {t - t0:+.2f} s ({n})" for k, (t, n) in sorted(when.items(), key=lambda kv: kv[1][0]))
        check(not whole.extracted() and when.get("Open", (0, 0))[1] > when["shown"][1],
              "and its saving was stopped part way: of the first's 600 frames, ffmpeg had saved more when the Open came, and "
              "not all of them", f"(the frames on disk then) {said_when}")
        check(when["a second later"][1] == when["then.mp4 open"][1],
              "and nothing went on saving them once its wait was over: no ffmpeg left running, nor any program it started",
              said_when)
        w._closing = True
        w.close()

        # a window made for the first video (`mcdonald mark VIDEO`) stays for the next, and is the one returned. Its frames
        # go first: with all of them saved it opens without asking for a segment, and there is nothing to open another in
        # (on the Windows runner the check above had saved them all, run 79)
        shutil.rmtree(whole.dir, ignore_errors=True)
        made = []

        def first_in_its_own(d):
            made.append(d.window_)
            on_chooser(d.window_, lambda d2: choose(d2, 1, 12), "then.mp4")
            d.window_.do("open_clip")
            QtCore.QTimer.singleShot(4000, lambda: d._done is None and d.reject())
        QtCore.QTimer.singleShot(40, lambda: on_chooser(mark_qt._windows[-1], first_in_its_own, "first.mp4"))
        got = mark_qt.open_session(str(first), cases=str(home / "cases"))
        check(got is not None and made and got is made[0] and got.isVisible() and got.ms.tag == "then" and (got.clip.n0, got.clip.n1) == (1, 12),
              "a window made for a video stays when another is opened in it while that one is on its way in, and holds the other",
              str(got and got.ms.tag))
        if got is not None:
            got._closing = True
            got.close()
    finally:
        mark_qt.complain, mark_qt.choose_video, mark_qt.show_busy, vf.Clip = keep
        os.environ.pop("MCDONALD_HOME", None)
        if keep_home is not None:
            os.environ["MCDONALD_HOME"] = keep_home


def drive_segments(td):
    """A folder for each segment, and the way between them (a tester on a Mac, 2026-10-26: the report page's "Back to
    the video" went to the segment, and "if i want to select a different segement, i have to close this and reopen
    again ... may be there is a way to have a list of selected segment videos and corresponding reports"). A segment
    chosen on the segment step keeps its results in a folder of its own (`segments`); what was measured before, in the
    video's own folder, is one of them and stays where it is. The report page goes back to the segment or to the whole
    video, whose page lists the segments opened before, each with its report and a way to open it again; thought better
    of there, the segment that was open comes back."""
    print("\nfinder: a folder for each segment, and the whole video")
    from PySide6 import QtCore, QtWidgets
    from mcdonald import forensics as vf
    from mcdonald import mark_qt, segments
    from mcdonald.report import Case
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    home = Path(td) / "segments"
    home.mkdir()
    video, cases, frames = home / "walk.mp4", home / "cases", home / "frames"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30", "-frames:v", "90",
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    base = cases / "walk"
    base.mkdir(parents=True)
    said, keep = [], (mark_qt.complain, mark_qt.LONG)
    mark_qt.complain = lambda parent, text: said.append(text)
    mark_qt.LONG = 50                                 # a 90-frame video is asked about, as a long one is
    Open = QtWidgets.QDialogButtonBox.StandardButton.Open

    def report(clip, prefix, segment):                # a report, as `mcdonald run` leaves one
        c = Case("walk", video, clip=clip)
        c.segment = list(segment)
        Path(prefix).parent.mkdir(parents=True, exist_ok=True)
        return Path(c.write(str(prefix)))

    def on_chooser(w, fn):
        def poll():
            d = w.chooser
            if d is not None and w.stack.currentWidget() is d:
                fn(d)
            else:
                QtCore.QTimer.singleShot(40, poll)
        QtCore.QTimer.singleShot(40, poll)

    def choose(d, a, b):
        d.first.setValue(a)
        d.last.setValue(b)
        d.buttons.button(Open).click()

    w = None
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            report(vf.Clip(video, str(frames), 1, 40, extract=False), base / "walk", (1, 40))     # measured before segments had folders
        w = mark_qt.QtMarker(cases=str(cases), workdir=str(frames))
        w.show()
        on_chooser(w, lambda d: choose(d, 10, 30))
        mark_qt.open_session(str(video), cases=str(cases), workdir=str(frames), window=w)
        seg = base / "segment-10-30"
        check(w.clip is not None and Path(w.out) == seg / "walk" and not seg.exists(),
              "a segment chosen on the segment step has a folder of its own in the video's, made when there is something to save",
              str(w.out))
        with contextlib.redirect_stderr(io.StringIO()):
            report(w.clip, w.out, (10, 30))
        page = w.show_report()
        check(page is not None and page.back.text() == "← Back to the segment" and page.whole is not None
              and page.whole.text() == "← Back to the whole video" and page.whole.isVisible()
              and page.head.text() == "Report — WALK, frames 10–30",
              "the report page has two ways back, to the segment and to the whole video, and its title names the segment",
              f"{page.back.text()!r}, {page.head.text()!r}" if page is not None else "no page")
        check(w.acts["whole_video"].isEnabled(), "File -> Another segment of this video is there while the report is in front")

        seen = {}

        def at_the_whole(d):
            box = d.segment_list
            seen["rows"] = [(s.n0, s.n1, s.folder.name, s.label is not None, len(s.reports)) for s in d.segments]
            seen["listed"] = box is not None and box.isVisible() and box.title() == "Segments you opened before"
            seen["at"] = d.chosen()
            i = [(s.n0, s.n1) for s in d.segments].index((10, 30))
            d.segment_buttons[i][1].click()           # its Report
            QtTest_wait(lambda: isinstance(w.stack.currentWidget(), mark_qt.Page) and w.stack.currentWidget() is not d, 5)
            rp = w.stack.currentWidget()
            seen["report"] = (rp is not d, rp.back.text(), getattr(rp, "whole", 1), rp.head.text())
            rp.back.click()
            QtTest_wait(lambda: w.stack.currentWidget() is d, 5)
            seen["back"] = w.stack.currentWidget() is d
            d.segment_buttons[[(s.n0, s.n1) for s in d.segments].index((1, 40))][0].click()      # Open the one measured before
        on_chooser(w, at_the_whole)
        page.whole.click()
        check(seen.get("listed") and seen["rows"] == [(1, 40, "walk", True, 1), (10, 30, "segment-10-30", True, 1)]
              and seen["at"] == (10, 30),
              "Back to the whole video: the segment step, at the segment that was open, lists the segments opened before "
              "with their reports -- the one measured before segments had folders among them", str(seen.get("rows")))
        check(seen.get("report") == (True, "← Back to the whole video", None, "Report — WALK, frames 10–30") and seen.get("back"),
              "a segment's report opens over the whole video's page, and goes back to it", str(seen.get("report")))
        check(w.clip is not None and (w.clip.n0, w.clip.n1) == (1, 40) and Path(w.out) == base / "walk"
              and w.report_card.isVisible(),
              "Open on the list: that segment, from its own folder -- the video's, where it was measured before -- with its report",
              f"{w.clip and (w.clip.n0, w.clip.n1)} in {w.out}")

        on_chooser(w, lambda d: d.reject())
        w.do("whole_video")
        check(w.clip is not None and (w.clip.n0, w.clip.n1) == (1, 40) and Path(w.out) == base / "walk"
              and w.stack.currentWidget() is w.split,
              "thought better of on the whole video: the segment that was open comes back", f"{w.clip and (w.clip.n0, w.clip.n1)}")
        on_chooser(w, lambda d: choose(d, 50, 80))
        w.do("whole_video")
        check(w.clip is not None and (w.clip.n0, w.clip.n1) == (50, 80) and Path(w.out) == base / "segment-50-80" / "walk",
              "another segment: a folder of its own beside the others", str(w.out))
        check([(s.n0, s.n1) for s in segments.listed(base, "walk")] == [(1, 40), (10, 30)]
              and segments.folder_for(base, "walk", 1, 40) == base and segments.folder_for(base, "walk", 10, 30) == seg,
              "a segment with nothing in its folder is not listed; one with a report is found again by its frames")
        check(not said, "and nothing went wrong on the way", "; ".join(said)[:120])
    finally:
        mark_qt.complain, mark_qt.LONG = keep
        if w is not None:
            w._closing = True
            w.close()


def drive_one_button(td):
    """One press (Jacob, 2026-10-07: "an all-in-one button press option that goes through all steps without
    asking for any confirmations ... Users can choose an 'advanced' mode"). On the planted video: the side
    panel opens simple, with the one button and the three steps hidden; the button finds the object, takes
    the first row of Find's list, follows it and measures it, asking nothing; the marks say the run took them;
    the report opens on a page of the window and says its numbers are not yet sure; Advanced shows the three
    steps, all done. Then: pressed again it measures again, and Stop stops it; and on a part where nothing
    moves it stops with a sentence that points at Advanced."""
    print("\nfinder: one button")
    from mcdonald import actions, find_qt, mark_qt, measure_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_cli import planted_video
    home = Path(td) / "one-button"
    home.mkdir()
    truth, video = planted_video(home)
    case, frames = home / "case", home / "frames"
    said = []
    keep = mark_qt.complain, find_qt.complain, measure_qt.complain
    mark_qt.complain = find_qt.complain = measure_qt.complain = lambda parent, text: said.append(text)
    w = mark_qt.open_session(str(video), 1, 24, out=str(case), workdir=str(frames))
    w.show()
    card = w.auto_card
    check(not w.advanced and w.steps_box.isHidden() and card.isVisible() and card.button.isEnabled()
          and card.button.text() == "Begin" and "(a)" in card.button.toolTip() and not w.auto.running()
          and card.line.text() == "Automatically find, follow, and measure the object"
          and w.mode_button.isVisible() and w.mode_button.text() == "Advanced Mode",
          "the side panel opens simple: one button, Begin, under one line, the three steps hidden, its tip naming its key, "
          "and Advanced Mode under it (Jacob, 2026-10-21)", f"{card.button.text()!r} {w.mode_button.text()!r}")
    check(card.over_row.isHidden() and card.ask.isHidden() and not w.acts["start_over"].isEnabled(),
          "with nothing saved for the segment there is no Start over on the card, and the File menu's is greyed")
    row = next(a for a in actions.ACTIONS if a.id == "auto")
    check(row.menu == "Track" and "Nothing is asked" in row.help and next(a for a in actions.ACTIONS if a.id == "advanced").check,
          "it is a row of the table, in the Track menu with its line of help; Advanced is a row of View, ticked or not")
    card.button.click()
    check(w.auto.running() and w.auto.stage == "find" and card.button.text() == "Stop" and card.busy.isVisible()
          and card.state.isHidden() and card.jewels.isVisible() and card.jewels.names
          and card.jewels.names == w.steps[0].jewels.names and card.jewels.y() >= card.busy.y() + card.busy.height(),
          "pressed, it is finding the object: a moving bar, a Stop, and under the bar no line but Find's jewels, one for "
          "each of its bars (Jacob, 2026-10-20)", f"{card.jewels.lit()} {card.state.text()[:40]!r}")
    check(card.over_row.isHidden() and not w.acts["start_over"].isEnabled(), "and no Start over while it runs: Stop is the one button")
    check(card.command.isVisible() and card.command.text() == "look" and card.busy.height() == card.command.height(),
          "with the command beside the bar, as the step's card names it, the bar as tall as the oval",
          f"{card.command.text()} {card.busy.height()}/{card.command.height()} px")
    check((w.find_panel is None or not w.find_panel.isVisible()) and w.work.isHidden() and w.note.isHidden() and w.note.quiet,
          "and nothing pops up under or over the video: the list is not a choice to make (Jacob, 2026-10-07)")
    check(card.lights.stages == ["busy", "todo", "todo"] and card.lights.isVisible() and w.mode_button.isHidden() and not w.advanced,
          "the first of three lights under the button is lit as under way, and Advanced Mode is no longer offered",
          str(card.lights.stages))
    got = QtTest_wait(lambda: w.auto.stage in ("link", "measure") or not w.auto.running(), 300)
    hows = [w.ms.how_of("object", n) or "" for n in w.ms.frames("object")]
    check(got and w.auto.running() and {w.ms.kind("object", n) for n in w.ms.frames("object")} == {"proposed"}
          and hows and all("one-press run" in h for h in hows),
          "found: the first row of the list is taken, its marks saved as proposed and recorded as the run's, with nobody looking",
          hows[0][:90] if hows else w.auto.why)
    got = QtTest_wait(lambda: w.auto.stage == "measure" or not w.auto.running(), 300)
    link = w.links.get(0)
    worst = max((np.hypot(x - truth.truth(n)[0], y - truth.truth(n)[1]) for n, (x, y) in link.track.items()), default=99.0) \
        if link is not None and link.track else 99.0
    check(got and w.auto.running() and link is not None and len(link.track) >= 8 and worst < 3.0,
          "followed, on the planted object, and measuring without a question",
          f"{len(link.track) if link is not None else 0} frames, worst {worst:.1f} px; {w.auto.why}")
    check(card.lights.stages[2] == "busy" and card.state.isHidden() and card.jewels.isVisible()
          and card.jewels.names == [measure_qt.STAGE_WORDS[n] for n in w.measure_panel._plan],
          "the third light says which step it is on, and the jewels are Measure's: one for each of its steps",
          f"{len(card.jewels.names)} jewels, {card.jewels.done} lit")
    check(card.command.isVisible() and card.command.text() == w.measure_panel.command,
          "and the oval the stage under way's command", card.command.text())
    done = QtTest_wait(lambda: not w.auto.running(), 600)
    mp = w.measure_panel
    ok = check(done and not said and mp is not None and mp.case is not None and (case / "planted_case.md").exists() and w.auto.why == "",
               "it runs to the end, and the report is written", "; ".join(said)[:120] or w.auto.why)
    check(not card.command.isVisible() and not card.jewels.isVisible(), "and the oval and the jewels have gone with the bar")
    if not ok:
        w._closing = True
        w.close()
        mark_qt.complain, find_qt.complain, measure_qt.complain = keep
        return
    md = (case / "planted_case.md").read_text(encoding="utf-8")
    check("NOT CONFIRMED" in md and "provisional" in md and mp.sheet is None,
          "nothing was asked: the report says its numbers are not yet sure, as the command line's does without --i-looked")
    d = w.report_card
    check(mp.report is d and d.isVisible() and w.stack.currentWidget() is w.split and d.banner.isVisible() and d.looked.isVisible(),
          "the report is a card in the right column under the button, the video still in sight, with the line that nobody "
          "has checked the track by eye")
    check(d.label.text() == "No physical conclusion" and d.badge.text() == "≈" and "pixels a second" in d.headline.text()
          and d.facts.isVisible() and d.more_text.isHidden() and d.full.isVisible(),
          "a badge and the label, the one sentence, the numbers found, More folded, and the full report a press away",
          d.headline.text()[:80])
    import re                                        # the function imports it lower down, which makes it local throughout
    from PySide6 import QtWidgets
    from mcdonald.report import ANSWERS, CHECKS
    rows = d.case.checklist()                        # the report's own table: on the full report's page, not on the card
    on_card = lambda card: [x.text() for x in card.findChildren(QtWidgets.QLabel) if x.text() in CHECKS.values() or x.text() in ANSWERS]
    check(len(rows) >= 3 and not on_card(d) and not hasattr(d, "checks") and not hasattr(d, "checks_grid")
          and {r["answer"] for r in rows if r["test"].startswith("Has a person checked")} == {"Not yet"}
          and -1 < d.body.layout().indexOf(d.banner) < d.body.layout().indexOf(d.facts) < d.body.layout().indexOf(d.more),
          "the card does not show the checks: no test's question and no answer in a word is on it, only the conclusion, the "
          "numbers found and More (Jacob, 2026-11-22: the Yes/No rows on the full report alone)",
          f"{len(rows)} rows in the case; on the card: {on_card(d)[:3]}")
    from mcdonald import report
    bird = report.Case("t", "/tmp/x.mp4")            # a beat at a wingbeat's rate: the label, and a bird drawn as its badge
    report.Found("flicker", {"finding": "it beats"}, fields=dict(beats=True, finding="it beats", beat={"object": dict(
        hz=3.94, double_hz=None, first=1, last=120, amplitude=0.2, stands=100.0)})).into(bird)
    d._fill(bird)
    check(d.label.text() == "Beats like a bird" and d.badge.text() == "" and d.badge.pixmap() is not None
          and not d.badge.pixmap().isNull()
          and d.headline.text() == bird.in_short() == "Its brightness rises and falls 3.9 times a second, the rate of a wingbeat."
          and "leading explanation" in bird.conclusion()[1] and "leading explanation" not in d.headline.text(),
          "a beat at a wingbeat's rate is reported as Beats like a bird, with a bird for its badge (Jacob, 2026-10-12), and "
          "under the label one short sentence, the beat: the rest of the conclusion is the full report's (2026-11-23)",
          f"{d.label.text()!r} {d.badge.text()!r} {d.headline.text()!r}")
    drawn = d.badge.pixmap().toImage()
    ship = report.Case("t", "/tmp/x.mp4")            # a thing of known size, and the speed across under the speed of sound
    report.Found("kinematics", {"v_px": "604 px/s"}, fields=dict(v_px_per_s=604.0, scale_bar_m_per_s=115.0)).into(ship)
    d._fill(ship)
    check(d.label.text() == "Subsonic motion" and d.badge.text() == "" and not d.badge.pixmap().isNull()
          and d.badge.pixmap().toImage() != drawn and d.badge.toolTip().startswith("slower than sound")
          and d.headline.text() == "No farther than the reference object, it moved at most 115 m/s across the line of sight (Mach 0.34)."
          and not report.short_breaks(d.headline.text()),
          "a thing of known size that puts it under the speed of sound is Subsonic motion, with a dial for its badge and the "
          "bound in the sentence (Jacob, 2026-10-22)", f"{d.label.text()!r}: {d.headline.text()[:80]}")
    slow = d.badge.pixmap().toImage()
    seen = {}
    for R in (100.0, 3000.0):                        # a field of view and a distance: the least speed settles the label, or not
        far = report.Case("t", "/tmp/x.mp4")
        report.Found("scale", {"k": "1884 px/rad"}, fields=dict(k_px_per_rad=1884.0)).into(far)
        report.Found("kinematics", {"v_px": "4269 px/s"}, fields=dict(v_px_per_s=4269.0, omega_rad_per_s=2.266, range_m=R,
                                                                      relative_speed_m_per_s=2.266 * R, lower_bound_m_per_s=2.266 * R)).into(far)
        d._fill(far)
        seen[R] = (d.label.text(), d.badge.text(), d.badge.pixmap().toImage(), d.badge.toolTip(), d.headline.text())
    pics = [seen[100.0][2], seen[3000.0][2], slow, drawn]     # four badges, each its own picture
    check(seen[100.0][0] == "Indeterminate, angle needed" and seen[3000.0][0] == "Supersonic motion"
          and seen[100.0][1] == seen[3000.0][1] == ""
          and all(x != y for i, x in enumerate(pics) for y in pics[i + 1:])
          and seen[100.0][3].startswith("its speed across the picture is known") and "head-on" in seen[3000.0][3]
          and "moves at least 230 m/s" in seen[100.0][4] and not report.short_breaks(seen[100.0][4])
          and seen[3000.0][4] == "At the given 3 km, it moves at least 6,800 m/s across the line of sight (Mach 20).",
          "a field of view and a distance: an angle drawn where one is needed, the dial past the limit where even the least "
          "speed is faster than sound (Jacob, 2026-10-22)", f"{seen[100.0][0]!r}, {seen[3000.0][0]!r}")
    from mcdonald import report_qt as rq

    def asks(k=None, r=None):                        # the box under the numbers, where no real speed could be worked out
        c = report.Case("t", "/tmp/x.mp4")
        if k:
            report.Found("scale", {"k": "1884 px/rad"}, fields=dict(k_px_per_rad=k)).into(c)
        report.Found("kinematics", {"v_px": "604 px/s"},
                     fields=dict(v_px_per_s=604.0, fit=dict(held=False), **({"range_m": r} if r else {}))).into(c)
        return rq.ReportCard.asking(c)

    lines = [asks()[0], asks(k=1884.0)[0], asks(r=3000.0)[0]]
    check(lines == ["Its real speed needs the field of view and the distance, or a reference object of known size.",
                    "Its real speed needs the distance, or a reference object of known size.",
                    "Its real speed needs the field of view, or a reference object of known size."]
          and not any(report.short_breaks(x) for x in lines) and asks()[1:] == ("Add what you know", True),
          "what a real speed needs, in one short sentence beside its button: what is missing, or a reference object of known "
          "size; the button asks, and its form names each in full (Jacob, 2026-11-23: \"is it possible to shorten this "
          "sentence to save some space?\")", " | ".join(lines))
    # the speed band and what the track says with none of the four unknowns (0.4, method sections 32-33), in the card's
    # own words: a drawn object flying straight at a steady speed toward a pinhole camera, and one on an arc, speeding up
    from mcdonald import kinematics as kin, report_qt, stages
    from test_reduction import _pinhole
    import re
    rng = np.random.default_rng(9)
    t = np.arange(0, 1.0, 1 / 30.0)
    p = _pinhole([-200.0, 50.0, 1000.0], [60.0, -10.0, -400.0], 1920 / math.radians(30), (960.0, 540.0), t) + rng.normal(0, 0.5, (len(t), 2))
    near = report.Case("t", "/tmp/x.mp4")
    stages.kinematics({i + 1: tuple(p[i]) for i in range(len(t))}, 30.0, 1920, "t", kin.AngularScale.from_fov(1920, 30.0),
                      height=1080, size_px=8.0).into(near)
    t = np.arange(0, 2.0, 1 / 30.0)
    phi = 0.2 * t + 0.2 * t ** 2
    bent = report.Case("t", "/tmp/x.mp4")
    stages.kinematics({i + 1: (500 + 200 * math.cos(phi[i]) + rng.normal(0, 0.3), 500 + 200 * math.sin(phi[i]) + rng.normal(0, 0.3))
                       for i in range(len(t))}, 30.0, 1920, "t", None, height=1080, size_px=8.0).into(bent)
    report.Found("scale", {}, fields=dict(k_px_per_rad=float(kin.AngularScale.from_fov(1920, 30.0).k), fov_deg=30.0,
                                          k_from="an ASSUMED field of view of 30 deg")).into(near)
    report.Found("flicker", {}, fields=dict(tau={"object": dict(route="looming", tau_s=2.04, tau_err_s=0.13, closing=True)})).into(near)
    t = np.arange(0, 1.0, 1 / 30.0)                         # a far object under a camera that sways by 2 px: its trend only
    q = (_pinhole([-200.0, 50.0, 10000.0], [600.0, -100.0, -4.0], 1920 / math.radians(30), (960.0, 540.0), t)
         + rng.normal(0, 0.1, (len(t), 2)) + 2.0 * np.c_[np.sin(2 * math.pi * t / 0.8), np.cos(2 * math.pi * t / 1.1)])
    sway = report.Case("t", "/tmp/x.mp4")
    stages.kinematics({i + 1: tuple(q[i]) for i in range(len(t))}, 30.0, 1920, "t", None, height=1080, size_px=8.0).into(sway)
    t = np.arange(0, 4.0, 1 / 30.0)                         # round a circle of 12.5 widths, 460°: a loop, read whole (M4)
    loop = report.Case("t", "/tmp/x.mp4")
    stages.kinematics({i + 1: (500 + 100 * math.cos(2 * t[i]) + rng.normal(0, 0.3), 500 + 100 * math.sin(2 * t[i]) + rng.normal(0, 0.3))
                       for i in range(len(t))}, 30.0, 1920, "t", None, height=1080, size_px=8.0).into(loop)
    shown = {}
    for name, c in (("near", near), ("bent", bent), ("sway", sway), ("loop", loop)):
        d._fill(c)
        shown[name] = [(d.grid.itemAtPosition(r, 0).widget().text(), d.grid.itemAtPosition(r, 1).widget().text(),
                        d.grid.itemAtPosition(r, 1).widget().toolTip()) for r in range(d.grid.rowCount()) if d.grid.itemAtPosition(r, 0)]
    a, b, sw = ({k: v for k, v, _ in shown[n]} for n in ("near", "bent", "sway"))
    keys = [k for k, _, _ in shown["near"]]
    check(keys.index("Along the track") == keys.index("Speed, in the picture") + 1
          and (re.fullmatch(r"steady: changed by at most \d+(\.\d+)? px/frame", a["Along the track"])
               or re.fullmatch(r"\d+\.\d to \d+\.\d px/frame", a["Along the track"]))
          and re.fullmatch(r"\d+\.\d to \d+\.\d px/frame", b["Along the track"]),
          "the speed band is a row under the speed: steady within its band, or the least to the most along the track",
          f"{a['Along the track']!r}; {b['Along the track']!r}")
    check(a["Turn"] in ("did not turn", "a hair off straight") and a["Straight and steady"] == "fits, closing on the camera"
          and re.fullmatch(r"its path bends, radius \d+ widths", b["Turn"]) and b["Straight and steady"] == "does not fit"
          and a["Moves in a frame"].endswith(" of its widths") and a["Time to the camera"] == "in 2.0 s"
          and re.fullmatch(r"θ = \d+°", a["Aspect"]) and "Time to the camera" not in b,
          "what the track says with no distance, field of view or speed of the camera, in plain words: straight and steady, "
          "closing on the camera, and when it would reach the camera from its size (the aspect from it); a path that bends, which "
          "does not fit", f"{a['Turn']!r}, {a['Straight and steady']!r}; {b['Turn']!r}")
    lp = {k: v for k, v, _ in shown["loop"]}
    check(re.fullmatch(r"it loops, radius 1[23] widths", lp["Turn"]),
          "a path that goes round, read whole: it loops, and how tight in its own widths (Jacob's words, 2026-10-30)",
          repr(lp["Turn"]))
    swung = report_qt._turned(dict(turn=dict(how="sagitta", swings=dict(reach_widths=23.5), turned=False, bent=True, r_turn_over_D=117.0)), None)
    check(swung == "it swings about, 24 widths either side", "an ellipse follows it but its own wander draws one as well: no loop is "
          "claimed on the card either, only how far it swings", repr(swung))
    check(re.fullmatch(r"roughly, to within \d+(\.\d)? pixels", sw["Straight and steady"]),
          "a track the models pass but which misses them by many times its own jitter (a camera's sway): straight and steady "
          "only roughly, to within so many pixels, not a fit (the pure-mathematics survey's M1; Jacob's words, 2026-10-29)",
          repr(sw["Straight and steady"]))
    words = [x for n in shown for k, v, _ in shown[n] for x in (k, v) if k in ("Along the track", "Turn", "Straight and steady",
                                                                                 "Moves in a frame", "Time to the camera")]
    check(all(tip and tip == report_qt.gloss(k) and tip_breaks(tip) is None for n in shown for k, _, tip in shown[n])
          and not [w for w in words if any(re.search(pat, w.replace("px/frame", ""), re.I) for pat in TRADE_WORDS)]
          and all(tip_breaks(t) is None and t for t in list(report_qt.GLOSS.values()) + list(report_qt.DRAWN.values())),
          "every row says what it is, in one short sentence, when the pointer is held over it (Jacob, 2026-11-22), and the new "
          "rows' words are plain (their unit is the speed row's own)", "; ".join(words)[:120])
    # the four unknowns (the ledger, ROADMAP 0.4 objective 6): all four on a card with a rate, found, bounded or not known,
    # in the summary's order, each with what would give it where it is not found
    # how each was found, or how to find it, is the full report's (`facts` still gives it): too long for a tooltip
    tips = {n: {k: how for k, _, how in report_qt.facts(c)} for n, c in (("near", near), ("bent", bent))}
    four = ["Scale", "Range", "Aspect", "Camera's speed"]
    check([k for k in keys if k in four] == four and a["Scale"].endswith(" px/rad, a guess") and a["Range"] == report_qt.NOT_KNOWN
          and a["Camera's speed"] == report_qt.NOT_KNOWN and b["Scale"] == report_qt.NOT_KNOWN and b["Aspect"] == report_qt.NOT_KNOWN
          and "To find it: the sensor's field of view" in tips["bent"]["Scale"]
          and "To find it: the sensor's field of view" in tips["near"]["Scale"]
          and "To find it: the slant range" in tips["near"]["Range"] and "To find it" not in tips["near"]["Aspect"],
          "a card with a speed in the picture shows all four things a real speed needs: the scale assumed from a guessed field "
          "of view, the aspect from its size, the range and the camera's speed not known -- each saying what would give it",
          f"near: {[a.get(k) for k in four]}; bent: {[b.get(k) for k in four]}")
    report.Found("horizon", {}, fields=dict(bounds=dict(range_max_m=57000.0))).into(bent)
    report.Found("focus", {}, fields=dict(bound=dict(floor_m=2500.0))).into(bent)
    d._fill(bent)
    cells = {d.grid.itemAtPosition(r, 0).widget().text(): d.grid.itemAtPosition(r, 1).widget()
             for r in range(d.grid.rowCount()) if d.grid.itemAtPosition(r, 0)}
    check(cells["Range"].text() == "2.5 km to 57 km" and cells["Range"].toolTip() == report_qt.GLOSS["Range"]
          and "mcdonald horizon" in {k: how for k, _, how in report_qt.facts(bent)}["Range"]
          and "bold" in cells["Range"].styleSheet() and report_qt.MUTED in cells[four[3]].styleSheet()
          and "bold" not in cells[four[3]].styleSheet(),
          "a range the horizon and the focus bound is shown from one to the other; what is not known is written quietly",
          f"{cells['Range'].text()!r}; {cells[four[3]].styleSheet()!r}")
    d._fill(report.Case("t", "/tmp/x.mp4"))
    check(not {d.grid.itemAtPosition(r, 0).widget().text() for r in range(d.grid.rowCount()) if d.grid.itemAtPosition(r, 0)} & set(four)
          and d.facts.isHidden(),
          "a case with no rate to turn into a speed says nothing of them, and one with nothing measured has no rows at all")
    d.refresh(force=True)
    check(d.label.text() == "No physical conclusion" and d.badge.text() == "≈", "and the card's own case comes back", d.label.text())
    d.more.click()                                   # what the conclusion rests on is still a press away, on the card
    more = d.more_text.text()
    check(d.more_text.isVisible() and d.case.bottom_line() in more and (not d.case.grade() or d.case.grade()["said"] in more)
          and all(r["said"] in more for r in d.case.reasons()),
          "More still holds the reasoning: how sure the conclusion is, what it rests on, and the paragraph", more[:90])
    d.more.click()
    check(card.state.isHidden() and card.button.text() == "Measure again",
          "the one-button card says nothing more: the report's card speaks for itself", card.state.text())
    d.looked.click()
    QtTest_wait(lambda: not d.banner.isVisible(), 10)
    check(not d.banner.isVisible() and "provisional" not in (case / "planted_case.md").read_text(encoding="utf-8"),
          "the sheet looked at afterwards is said on the card, and the report on disk follows")
    d.full.click()
    text = w.report_page.page.toPlainText() if w.report_page is not None else ""
    check(w.report_page is not None and w.report_page.isVisible() and text.index("Conclusion") < text.index("Summary of variables")
          and not w.report_page.banner.isVisible(), "Full report opens the whole report over the video, its conclusion first")
    rows = report.Case.load(case / "planted_case.json").checklist()
    flat = " ".join(text.split())
    check(len(rows) >= 3 and "What was checked" in flat and "Answer" in flat and all(r["test"] in flat for r in rows)
          and all(r["test"] in CHECKS.values() and r["answer"] in ANSWERS for r in rows)
          and text.index("Conclusion") < text.index("What was checked") < text.index("Summary of variables")
          and not [(m, r["test"]) for r in rows for pat in TRADE_WORDS for m in [re.search(pat, r["test"] + " " + r["said"], re.I)] if m]
          and not on_card(d),
          "and the full report has the checks the card leaves out: its table under the conclusion, each test as a question in "
          "plain words with its answer in a word (the report's checklist; Ravi, 2026-11-01)",
          "; ".join(f"{r['test'][:30]}: {r['answer']}" for r in rows)[:160])
    w.report_page.close()
    check(w.track_strip is None and bool(w._strips) and not w.note.quiet and w.note.isHidden() and w.work.isHidden(),
          "through the run nothing was put under the video -- not the track's check either -- and nothing said over it")
    check(card.lights.stages == ["done", "done", "done"] and all(b.text() == "✓" for b in card.lights.badges),
          "and the three lights are lit as done", str(card.lights.stages))
    w.do("advanced")
    check(w.advanced and w.steps_box.isVisible() and card.isHidden() and w.mode_button.isVisible()
          and w.mode_button.text() == "Auto Mode" and [st.stage for st in w.steps] == ["done", "next", "done"]
          and "chosen from what Find showed" in w.steps[0].state.text() and "Press “Check the track”" in w.steps[1].state.text()
          and w.check_button.isVisible() and w.acts["advanced"].isChecked(),
          "Advanced Mode puts the three steps in the card's place, with Auto Mode to come back, and they say what the run "
          "did: found from Find's list, the track followed with its pictures behind Check the track (not asked), measured",
          str([st.stage for st in w.steps]))
    w.check_button.click()
    check(w.track_strip is not None and w.track_strip.isVisible() and w.steps[1].state.text() == "Check the track below the video",
          "pressed, the pictures along the track come under the video, as after Follow")
    w.track_strip.close()
    w.set_advanced(False)
    # pressed again with a track, it measures again; and Stop stops it. The measuring thread is still returning when the
    # window hears it end, and on a loaded arthur Start over then found it running and stayed greyed (2026-12-04): here
    # the thread is held alive after its `done` until Start over has been looked at, so the order is the slow one
    linger = threading.Event()

    class Held:
        """measure_qt's threading, but its thread waits on `linger` after its work."""
        def __getattr__(self, name):
            return getattr(threading, name)

        @staticmethod
        def Thread(*a, target=None, **k):
            def then_linger():
                target()
                linger.wait(30)
            return threading.Thread(*a, target=then_linger, **k)
    measure_qt.threading = Held()
    card.button.click()
    check(w.auto.running() and w.auto.stage == "measure" and card.button.text() == "Stop", "pressed again with a track, it measures again")
    card.button.click()
    QtTest_wait(lambda: not w.auto.running() and not mp.running(), 180)
    check(not w.auto.running() and w.auto.why == "Stopped." and card.state.text() == "Stopped.", "and Stop stops it, and says so",
          card.state.text())
    # Start over (Jacob, 2026-11-22, after PR169: "a way to "clear" the memory of a specific case, if they want to start
    # over"): a quiet button at the foot of the card once something is saved; its question in the card, never in a dialog;
    # on yes the results set aside (`clear.set_aside`), and the window as when the video was first opened
    from mcdonald import auto_qt, clear, segments
    from mcdonald import several
    others = lambda: [x for x in QtWidgets.QApplication.topLevelWidgets() if x.isVisible() and not isinstance(x, mark_qt.QtMarker)]
    row = next(a for a in actions.ACTIONS if a.id == "start_over")
    busy = card.over_row.isVisible()                 # there at once, greyed until the window has heard that the measuring ended
    QtTest_wait(lambda: card.over.isEnabled(), 30)
    QtTest_wait(lambda: False, 0.2)                  # ... and the column is laid out with it
    saved = sorted(x.name for x in case.iterdir())
    check(busy and card.over_row.isVisible() and card.over.isEnabled() and card.over.text() == "Start over" and card.ask.isHidden()
          and card.over_row.y() > card.lights.y() > card.button.y() and w.acts["start_over"].isEnabled() and row.menu == "File"
          and card.over.toolTip() == actions.tip(row) and "Nothing is deleted" in row.help,
          "with results saved, a quiet Start over is at the foot of the card, under the button and its lights, and in the "
          "File menu with its line of help", f"{len(saved)} names saved; {card.over.text()!r}")
    check(mp._thread is not None and mp._thread.is_alive() and not mp.running(),
          "... even while the measuring thread, which has said it ended, is still returning", str(mp._thread))
    measure_qt.threading = threading
    linger.set()
    card.over.click()
    check(card.ask.isVisible() and card.over_row.isHidden() and card.ask_text.text() == auto_qt.OVER_ASKS
          and "set aside in a folder named earlier" in auto_qt.OVER_ASKS and "Nothing is deleted" in auto_qt.OVER_ASKS
          and [b.text() for b in (card.yes, card.keep)] == ["Start over", "Keep them"] and card.yes.isVisible() and card.keep.isVisible()
          and not others() and sorted(x.name for x in case.iterdir()) == saved,
          "pressed, it asks in the card -- one sentence, then Start over or Keep them -- with no dialog, and nothing has "
          "changed yet", card.ask_text.text()[:60])
    QtTest_wait(lambda: False, 0.2)
    check(not too_tall(w), "the card with its question is as tall as what it holds", "; ".join(too_tall(w)))
    card.keep.click()
    check(card.ask.isHidden() and card.over_row.isVisible() and sorted(x.name for x in case.iterdir()) == saved and w.ms.count()
          and w.links.get(0) is not None and d.isVisible() and card.button.text() == "Measure again",
          "Keep them: the question goes, and nothing has changed in the folder or in the window")
    w.set_advanced(True)
    w.do("start_over")
    asked = not w.advanced and card.isVisible() and card.ask.isVisible() and not others()
    card.keep.click()
    check(asked and w.advanced and card.ask.isHidden() and card.isHidden() and w.steps_box.isVisible(),
          "File -> Start this segment over… in Advanced Mode brings the card back to ask, and Keep them puts the three steps back")
    w.set_advanced(False)
    card.over.click()
    card.yes.click()
    aside = case / clear.EARLIER
    dated = sorted(aside.iterdir()) if aside.is_dir() else []
    check(len(dated) == 1 and sorted(x.name for x in dated[0].iterdir()) == saved and [x.name for x in case.iterdir()] == [clear.EARLIER]
          and "planted_case.md" in saved and "planted_marks.json" in saved and "planted_autotrack.csv" in saved,
          "Start over: everything saved for the segment -- the marks, the track, the report, every step's files -- is moved into "
          "earlier/<date>_<time>/ in its results folder, and nothing is deleted",
          f"{len(saved)} names into {dated[0].name if dated else '?'}; left: {[x.name for x in case.iterdir()]}")
    check(card.button.text() == "Begin" and card._now is True and card.lights.stages == ["todo"] * 3 and not w.ms.count() and not w.links
          and w.find_panel is None and w.several_panel is None and w.measure_panel is None and not w.report_card.isVisible()
          and not w.object_cards and card.over_row.isHidden() and card.ask.isHidden() and not w.acts["start_over"].isEnabled()
          and w.mode_button.isVisible() and not w.advanced and w.clip is not None and (w.clip.n0, w.clip.n1) == (1, 24)
          and w.stack.currentWidget() is w.split and Path(w.out) == case / "planted" and not others(),
          "and the window is as when the video was first opened: no marks, no track, no list from Find, no report card, the "
          "three lights off, the button Begin and teal, the video in front, and no dialog",
          f"{card.button.text()!r} {card.lights.stages} marks {w.ms.count()}")
    where = Path(clear.EARLIER) / dated[0].name if dated else "?"
    check(card.state.isVisible() and card.state.text() == auto_qt.ASIDE.format(where=where) == w.auto.why
          and card.state.text().startswith("The results from before were set aside in earlier") and not too_tall(w),
          "the card says, once, where the results went: a line under the button, in a card still as tall as what it holds",
          card.state.text())
    check(segments.listed(case, "planted") == [] and several.things(case) == [] and not clear.holds(case, "planted"),
          "and the folder they went into is no segment and no object: the window, `segments` and `several` see a case with "
          "nothing saved")
    w._closing = True
    w.close()

    # a part where nothing moves: it stops with a sentence, and points at Advanced
    w2 = mark_qt.open_session(str(video), 13, 24, out=str(home / "still"), workdir=str(frames))
    w2.show()
    w2.auto_card.button.click()
    got = QtTest_wait(lambda: not w2.auto.running(), 300)
    check(got and "Nothing was found" in w2.auto.why and "Advanced" in w2.auto.why and w2.auto_card.state.text() == w2.auto.why
          and not w2.ms.count() and w2.mode_button.isVisible() and w2.mode_button.text() == "Advanced Mode",
          "where nothing moves, the run stops with a sentence that says so and points at Advanced Mode, whose button is back",
          w2.auto.why[:80])
    w2._closing = True
    w2.close()

    # several things worth following (Galileo flyer 1 has four): each a folder and a report, nothing asked, nothing shown
    from test_measurement import TwoPlanted
    from mcdonald import several
    truth2, video2 = planted_video(home, TwoPlanted(n1=24, seen=range(1, 25)), "two")
    case2, frames2 = home / "two-case", home / "two-frames"
    w3 = mark_qt.open_session(str(video2), 1, 24, out=str(case2), workdir=str(frames2))
    w3.show()
    w3.auto_card.button.click()
    got = QtTest_wait(lambda: w3.auto.stage == "several" or not w3.auto.running(), 300)
    check(got and w3.auto.running() and w3.auto.stage == "several" and not w3.ms.count() and w3.auto_card.lights.stages == ["done", "busy", "busy"]
          and (w3.several_panel is None or not w3.several_panel.isVisible()) and w3.work.isHidden() and not w3.advanced,
          "with two things worth following, the run takes both as a queue of cases, shows nothing, and the lights say so",
          f"{w3.auto.stage}; {w3.auto.why}")
    done = QtTest_wait(lambda: not w3.auto.running(), 900)
    things = several.things(case2)
    check(done and len(things) == 2 and all(t.report is not None for t in things) and w3.auto.why == ""
          and w3.auto_card.lights.stages == ["done", "done", "done"] and w3.auto_card.button.text() == "Measure again",
          "both are followed and measured in turn, each with a report, and the lights are lit", f"{len(things)} objects; {w3.auto.why}")
    ms2 = lambda t: mark.MarkSet("two", str(video2), 30.0).load(t.marks)
    hows = [ms2(t).how_of("object", n) or "" for t in things for n in ms2(t).frames("object")]
    check(hows and all("one-press run" in h for h in hows), "their marks say the run took them, with nobody looking", hows[0][:90] if hows else "")
    check(sorted(w3.object_cards) == [1, 2] and all(c.isVisible() and c.banner.isVisible() and c.label.text() for c in w3.object_cards.values())
          and not w3.report_card.isVisible() and w3.stack.currentWidget() is w3.split,
          "and the column has a report card for each, the track not yet checked by eye on either, the video still in sight",
          str({k: c.label.text() for k, c in w3.object_cards.items()}))
    check(all(c.case is not None and len(c.case.checklist()) >= 3 and not on_card(c) and c.facts.isVisible() and c.more.isVisible()
              and c.case.bottom_line() in c.more_said(c.case) for c in w3.object_cards.values()),
          "an object's card leaves the checks to its full report too: the numbers found, and More with the reasoning",
          str({k: on_card(c)[:2] for k, c in w3.object_cards.items()}))
    both = [n for n in range(1, 25) if all(n in t for t in w3.object_tracks.values())]
    w3.goto(both[0] if both else 8)
    check(sorted(w3.object_tracks) == [1, 2] and sorted(w3._object_paths) == [1, 2] and sorted(w3.object_boxes) == [1, 2]
          and {b.label for b in w3.object_boxes.values()} == {"1", "2"} and len({b.colour for b in w3.object_boxes.values()}) == 2,
          "and each object's track is drawn on the video, a line in its own colour and a box with its number on its frames "
          "(Jacob, 2026-10-08: the tracks did not show)", f"frames shared: {both[:3]}")
    # many objects: their cards a line each (Jacob, 2026-12-11: "collapse the full info boxes when many objects are
    # found, so it is easier to see how many there are and find the object of interest")
    from mcdonald import report_qt
    c1, c2 = w3.object_cards[1], w3.object_cards[2]
    full = c1.sizeHint().height()
    check(report_qt.FOLD_FROM > 2 and not c1.folded and not c2.folded and c1.body.isVisible() and c1.line.isHidden()
          and w3.cards_head.isVisible() and w3.cards_count.text() == "2 OBJECTS" and w3.cards_fold.text() == "Fold all",
          "two objects' cards come in full, under a line that counts them and can fold them all",
          f"{w3.cards_count.text()!r} {w3.cards_fold.text()!r}")
    w3.cards_fold.click()
    line = c1.sizeHint().height()
    check(c1.folded and c2.folded and c1.line.isVisible() and c1.body.isHidden() and w3.cards_fold.text() == "Unfold all"
          and line < full / 4 and c1.line_name.text() == "Object 1" and c1.line_said.text() == c1.label.text()
          and c1.line_frames.text() == f"{c1.case.stages['track']['fields']['frames']} frames" and c1.line_warn.isVisible(),
          "Fold all makes each card one line: the object's number, its label, the frames it was followed on and ⚠ while its "
          "track is not checked by eye", f"{line} px folded, {full} px in full; {c1.line_said.text()!r} {c1.line_frames.text()!r}")
    w3.refresh_report_cards()
    check(c1.folded and c2.folded, "and the cards stay folded when the window reads them again")
    first = c1.first_frame()
    w3.goto(24)
    from PySide6 import QtCore, QtTest
    from PySide6.QtCore import Qt
    QtTest.QTest.mouseClick(c1, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QtCore.QPoint(10, 10))
    check(first is not None and w3.n == first, "a click on an object's card goes to where its track starts", f"{w3.n} for {first}")
    check(not c1.folded and c2.folded and c1.body.isVisible() and w3.cards_fold.text() == "Unfold all",
          "and a click on a folded card opens it too, and only it")
    fold_from = report_qt.FOLD_FROM
    try:                                              # the rule, with two objects counted as many
        report_qt.FOLD_FROM = 2
        w3.refresh_report_cards()
        check(not c1.folded and c2.folded, "a card the person opened stays open where the rule would fold it, the other folded")
        w3._cards_open.clear()
        w3.refresh_report_cards()
        check(c1.folded and c2.folded and w3.object_cards_box.spacing() == 6,
              "with as many objects as FOLD_FROM, their cards come folded, closer together")
        c2.unfold.click()
        w3.refresh_report_cards()
        check(c1.folded and not c2.folded, "the arrow on a folded line opens that card, and it stays open")
        c2.fold.click()
        check(c2.folded and w3.cards_fold.text() == "Unfold all", "and the arrow on an open card folds it again")
    finally:
        report_qt.FOLD_FROM = fold_from
    w3.cards_fold.click()
    check(not c1.folded and not c2.folded and w3.cards_fold.text() == "Fold all", "Unfold all shows every card in full again")
    c1.looked.click()
    QtTest_wait(lambda: not c1.banner.isVisible(), 10)
    check(not c1.banner.isVisible() and w3.object_cards[2].banner.isVisible()
          and (case2 / "two_objects.md").read_text(encoding="utf-8").count("not looked at yet") == 1,
          "I looked on one card is that object's sheet looked at: its card, its report and the list on disk say so, the other not")
    # a third followed on the first one's path (PR135's object 3 on object 2's, 2026-10-21): no card and no track of its own
    shutil.copytree(case2 / "object-1", case2 / "object-3")
    w3.refresh_report_cards()
    several.index(case2)
    text = (case2 / "two_objects.md").read_text(encoding="utf-8")
    check(sorted(w3.object_cards) == [1, 2] and sorted(w3.object_tracks) == [1, 2] and len(several.things(case2)) == 3
          and "- **the same object as object 1:** its track is on object 1's" in text,
          "a third object followed on the first one's path has no card and no track on the video of its own; the list says why",
          str(sorted(w3.object_cards)))
    w3._closing = True
    w3.close()
    JOIN.update(video=video2, case=home / "two-case-join", frames=frames2)      # a copy, for drive_same_object
    shutil.copytree(case2, JOIN["case"])
    # The count is not ignored (Jacob, 2026-11-22: he opened PR169 again and said 1, "but it still found 2" -- the press
    # had measured the old folders again). The saved objects here are the press's own choice, made when no count was said:
    # opened with the same count the press measures them again, as before; told 1, it starts over by itself
    w7 = mark_qt.open_session(str(video2), 1, 24, out=str(case2), workdir=str(frames2))
    w7.show()
    c7 = w7.auto_card
    check(w7.objects_expected is None and not w7.auto.outdated() and c7.over_row.isVisible() and c7.over.isEnabled()
          and sorted(w7.object_cards) == [1, 2],
          "opened again with the same count (none said), the saved objects are not outdated, and Start over is at the card's "
          "foot", f"asked before: {several.asked_before(case2)}")
    check(w7.several_panel is None and c7.button.text() == "Measure again" and c7._now is False and c7.lights.stages == ["done"] * 3,
          "and the card knows the objects of an earlier day: Measure again, quietly, the three lights lit -- not Begin over "
          "their report cards, as it said until 2026-11-22", f"{c7.button.text()!r} {c7.lights.stages}")
    c7.button.click()
    check(w7.auto.running() and w7.auto.stage == "several" and len(several.things(case2)) == 3 and not (case2 / clear.EARLIER).exists()
          and c7.over_row.isHidden() and w7.auto.aside == "",
          "pressed, it measures the objects in their folders again, as before, and sets nothing aside", str(w7.auto.stage))
    w7.auto.stop()
    QtTest_wait(lambda: not w7.auto.running() and not w7.several_panel.running(), 300)
    w7._closing = True
    w7.close()
    w8 = mark_qt.open_session(str(video2), 1, 24, out=str(case2), workdir=str(frames2))
    w8.show()
    w8.objects_expected = 1
    was = sorted(x.name for x in case2.iterdir())
    w8.say_steps()
    c8 = w8.auto_card
    check(w8.auto.outdated() and sorted(w8.object_cards) == [1, 2] and c8.button.text() == "Begin" and c8._now is True
          and c8.lights.stages == ["todo"] * 3 and c8.over_row.isVisible(),
          "told 1 where the press followed several: what is saved is outdated, and the card says what the press will do -- "
          "Begin, in colour, the lights off -- over the report cards of before", f"{c8.button.text()!r} {c8.lights.stages}")
    w8.auto_card.button.click()
    got = QtTest_wait(lambda: w8.auto.stage in ("link", "measure") or not w8.auto.running(), 300)
    dated = sorted((case2 / clear.EARLIER).iterdir()) if (case2 / clear.EARLIER).is_dir() else []
    check(got and w8.auto.running() and len(dated) == 1 and sorted(x.name for x in dated[0].iterdir()) == was
          and {"object-1", "object-2", "object-3", "two_objects.md", "two_objects.json"} <= set(was) and several.things(case2) == []
          and w8.ms.count() and not w8.object_cards and not w8.object_tracks and w8.objects_expected == 1 and not w8.advanced
          and all("one-press run" in (w8.ms.how_of("object", n) or "") for n in w8.ms.frames("object")),
          "the press starts over by itself: the old objects' folders and their list set aside, Find run afresh, and the first "
          "row alone taken as a single case, as for a video just opened and told 1", f"{w8.auto.stage}; {w8.auto.why}; {[x.name for x in dated]}")
    where = Path(clear.EARLIER) / dated[0].name if dated else "?"
    check(w8.auto.aside == auto_qt.ASIDE.format(where=where) and w8.auto_card.state.isHidden(),
          "what it will say of them is kept until it ends: nothing under the bar while it runs", w8.auto.aside)
    w8.auto.stop()
    QtTest_wait(lambda: not w8.auto.running() and not w8.linking() and not (w8.measure_panel is not None and w8.measure_panel.running()), 180)
    check(w8.auto.why == "Stopped." and w8.auto_card.state.text() == f"Stopped. {w8.auto.aside}" and w8.auto_card.state.isVisible()
          and "set aside in earlier" in w8.auto_card.state.text() and not too_tall(w8),
          "and when it ends, the card says where the results from before went, after what it ended with", w8.auto_card.state.text())
    w8._closing = True
    w8.close()
    # ... and only the press's own choices: what a person chose is never set aside without the question
    case9 = home / "two-case-hand"
    w9 = mark_qt.open_session(str(video2), 1, 24, out=str(case9), workdir=str(frames2))
    w9.show()
    taken = lambda by: f"proposed: 1 of 2 spots found moving against the background in frames 1–24 (bright, about 9 pixels wide); {by}"
    spots = {3: (100.0, 120.0), 9: (160.0, 150.0)}
    w9.objects_expected = 2
    for n, (x, y) in spots.items():
        w9.ms.add("object", n, x, y)                # by hand
    w9.marks_changed()
    by_hand, offered = w9.auto.outdated(), w9.auto_card.over_row.isVisible() and not clear.holds(case9, "two")
    for n, (x, y) in spots.items():
        w9.ms.add("object", n, x, y, how=taken(auto_qt.TAKEN))
    said = {}
    for now in (None, 1, 2, 3):
        w9.objects_expected = now
        said[now] = w9.auto.outdated()
    check(not by_hand and offered and said == {None: False, 1: False, 2: True, 3: True} and auto_qt.PRESS in auto_qt.TAKEN
          and auto_qt.PRESS in auto_qt.TAKEN_SEVERAL,
          "the window's own object: marks put by hand are never outdated, whatever the count (Start over is offered for them); "
          "the press's own choice of one object is outdated only when two or more are looked for", f"by hand {by_hand}; the press's {said}")
    for n in spots:
        w9.ms.remove_last("object", n)
    w9.marks_changed()
    for k, dx in ((1, 0.0), (2, 40.0)):
        several.place(w9.clip, "two", case9, {n: (x + dx, y) for n, (x, y) in spots.items()}, taken(auto_qt.TAKEN_SEVERAL), video=str(video2))
    several.index(case9)
    for now in (None, 1, 2, 3):
        w9.objects_expected = now
        said[now] = w9.auto.outdated()
    several.index(case9, objects=2)
    again = {}
    for now in (None, 1, 2, 3):
        w9.objects_expected = now
        again[now] = w9.auto.outdated()
    check(several.asked_before(case9) == 2 and said == {None: False, 1: True, 2: True, 3: True}
          and again == {None: True, 1: True, 2: False, 3: True},
          "objects in folders, all the press's own: outdated when the count said now is not the one their list was written "
          "for (none said is a count too), and not when it is", f"list for none: {said}; list for 2: {again}")
    several.index(case9, objects=1)                 # as the press before 2026-11-22 left PR169: the list written again under the new count
    w9.objects_expected = 1
    legacy = w9.auto.outdated()
    several.place(w9.clip, "two", case9, {n: (x, y + 60.0) for n, (x, y) in spots.items()},
                  taken("accepted at the window by a person looking at its strip"), video=str(video2))
    several.index(case9, objects=3)
    w9.objects_expected = 1
    check(legacy and not w9.auto.outdated() and len(several.things(case9)) == 3,
          "more objects of the press's than are looked for now are outdated even where the list says the same count (a list "
          "written again by the press of before); and with one a person ticked among them, nothing is outdated")
    # marks put by hand and not saved yet: saved first, then set aside with the rest -- not lost
    w9._undo.push(mark_qt._Put(w9, "object", 5, (120.0, 130.0)))
    w9.marks_changed()
    unsaved = not w9._undo.isClean() and not (case9 / "two_marks.json").exists() and w9.can_start_over()
    got = w9.auto.start_over()
    kept = Path(got["into"]) / "two_marks.json" if got and got.get("into") else Path("?")
    check(unsaved and kept.exists() and mark.MarkSet("two", str(video2), 30.0).load(kept).marks.get("object") == {5: (120.0, 130.0)}
          and got["objects"] == 3 and not w9.ms.count() and w9.objects_expected == 1 and several.things(case9) == []
          and w9.auto_card.button.text() == "Begin" and w9.auto_card.state.text().startswith("The results from before were set aside in earlier"),
          "Start over with a mark put by hand and not yet saved: it is saved first and set aside with the rest, not lost; what "
          "was said on the segment step (1 object) stays said", str(kept))
    w9._closing = True
    w9.close()
    # told how many to look for (the segment step, 2026-10-08): one is the single path, the first row only; three is the queue
    # of what there is, the count held against it in the run's last line
    case5, frames5 = home / "two-case-one", home / "two-frames"
    w5 = mark_qt.open_session(str(video2), 1, 24, out=str(case5), workdir=str(frames5))
    w5.show()
    w5.objects_expected = 1
    w5.auto_card.button.click()
    got = QtTest_wait(lambda: w5.auto.stage in ("link", "measure") or not w5.auto.running(), 300)
    check(got and w5.auto.running() and w5.auto.stage in ("link", "measure") and w5.ms.count() and not several.things(case5),
          "looking for one object, the run takes the first row alone, as a single case, though two things were found",
          f"{w5.auto.stage}; {w5.auto.why}")
    w5.auto.stop()
    QtTest_wait(lambda: not w5.auto.running(), 120)
    w5._closing = True
    w5.close()
    case6 = home / "two-case-three"
    w6 = mark_qt.open_session(str(video2), 1, 24, out=str(case6), workdir=str(frames5))
    w6.show()
    w6.objects_expected = 3
    w6.auto_card.button.click()
    got = QtTest_wait(lambda: w6.auto.stage == "several" or not w6.auto.running(), 300)
    check(got and w6.auto.running() and w6.auto.stage == "several", "looking for three, both things found go to the queue", w6.auto.why)
    done = QtTest_wait(lambda: not w6.auto.running(), 900)
    text = (case6 / "two_objects.md").read_text(encoding="utf-8") if (case6 / "two_objects.md").exists() else ""
    check(done and w6.auto.why == "You looked for 3 objects: 2 were followed; 1 was not found." and w6.auto_card.state.text() == w6.auto.why
          and "**You looked for 3 objects: 2 were followed; 1 was not found.**" in text and len(several.things(case6)) == 2,
          "and at the end the count is held against what was followed, under the button and on the list, with nothing invented",
          w6.auto.why or text[:80])
    w6._closing = True
    w6.close()
    mark_qt.complain, find_qt.complain, measure_qt.complain = keep


JOIN = {}                     # drive_one_button's two-object case, copied for drive_same_object: video, case, frames


def drive_same_object(td):
    """Jacob, 2026-11-22: "it would also be nice if the GUI had an option to indicate that two different found objects
    are actually the same one". Find lists what it saw, and one object seen twice is two rows, two folders and two
    cards. Held here, on the drawn video of two discs: an object's card has a quiet "Same object as…", which asks in
    the card (one line, a choice of the other objects, Join them, Cancel) with no dialog; Join them makes one folder
    of the two (`several.join`), sets the old ones aside, follows and measures the one object as a press does, and
    leaves one card, one report that says on its face what was done, and the list written again. And at Find's list,
    two ticked rows can be taken as one object: the marks of both, each saved as proposed, with the record that a
    person took them as one, which an undo takes back with the marks."""
    print("\nsame object: two found objects said to be one")
    from PySide6 import QtWidgets
    from mcdonald import clear, find_qt, mark_qt, measure_qt, several, several_qt
    if not JOIN:
        print("  SKIP  the two-object case of the one button's checks was not made")
        return
    video, case, frames = JOIN["video"], JOIN["case"], JOIN["frames"]
    others = lambda: [x for x in QtWidgets.QApplication.topLevelWidgets() if x.isVisible() and not isinstance(x, mark_qt.QtMarker)]
    said = []
    keep = mark_qt.complain, find_qt.complain, several_qt.complain, measure_qt.complain
    mark_qt.complain = find_qt.complain = several_qt.complain = measure_qt.complain = lambda parent, text: said.append(text)
    try:
        shutil.rmtree(case / "object-3", ignore_errors=True)      # the copy of object 1 that drive_one_button made
        several.index(case)
        w = mark_qt.open_session(str(video), 1, 24, out=str(case), workdir=str(frames))
        w.show()
        w.measure_panel = measure_qt.MeasurePanel(w)              # the slow checks off: the join is what is held here
        w.measure_panel.hide()
        for b in w.measure_panel.slow.values():
            b.setChecked(False)
        QtTest_wait(lambda: False, 0.3)
        cards = dict(w.object_cards)
        marks = {t.k: mark.MarkSet("two", str(video), 30.0).load(t.marks) for t in several.things(case)}
        check(sorted(cards) == [1, 2] and all(c.same.isVisible() and c.same.isEnabled() and c.same.text() == "Same object as…"
                                               and c.same_box.isHidden() for c in cards.values())
              and w.report_card.same is None,
              "each object's card has a quiet Same object as…; the window's own report card has none")
        c2 = cards[2]
        c2.same.click()
        QtTest_wait(lambda: False, 0.2)
        names = [c2.same_as.itemText(i) for i in range(c2.same_as.count())]
        check(c2.same_box.isVisible() and names == ["Object 1"] and [b.text() for b in (c2.same_join, c2.same_cancel)] == ["Join them", "Cancel"]
              and not others() and not too_tall(w) and len(several.things(case)) == 2,
              "pressed, the card asks in one line -- This is the same object as, the other object to choose, Join them or "
              "Cancel -- with no dialog, the card as tall as what it holds, and nothing changed yet", f"{names}; {'; '.join(too_tall(w))}")
        c2.same_cancel.click()
        check(c2.same_box.isHidden() and len(several.things(case)) == 2 and not (case / clear.EARLIER).exists(), "Cancel: nothing changes")
        c2.same.click()
        c2.same_join.click()
        now = several.things(case)
        dated = sorted((case / clear.EARLIER).iterdir()) if (case / clear.EARLIER).is_dir() else []
        ms = mark.MarkSet("two", str(video), 30.0).load(now[0].marks) if now else None
        rec = (ms.joined or [{}])[-1] if ms is not None else {}
        both = sorted(set(marks[1].marks["object"]) & set(marks[2].marks["object"]))
        check([t.k for t in now] == [1] and len(dated) == 1 and {"object-1", "object-2"} <= {x.name for x in dated[0].iterdir()}
              and (dated[0] / "object-2" / "two_case.md").exists() and not (case / "object-2").exists()
              and sorted(x.name for x in (case / "object-1").iterdir()) == ["two_marks.csv", "two_marks.json", "two_marks.png"],
              "Join them: one folder where there were two -- object 1's, made again with its marks alone -- and the two old "
              "folders, reports and all, set aside in earlier/<date>_<time>/", str([x.name for x in dated]))
        check(ms is not None and set(ms.marks["object"]) == set(marks[1].marks["object"]) | set(marks[2].marks["object"])
              and all("one-press run" in (ms.how_of("object", n) or "") for n in ms.marks["object"])
              and rec.get("what") == "objects" and rec.get("of") == [1, 2] and rec.get("by") == several.BY_WINDOW
              and rec.get("both") == [n for n in both if marks[1].marks["object"][n] != marks[2].marks["object"][n]]
              and sorted(n for v in rec.get("marks", {}).values() for n in v) == sorted(ms.marks["object"]),
              "its marks are the marks of both, each still recorded as the press's own choice, and the file says that a person "
              "in the window said they are one object, and which marks came from which", f"{len(ms.marks['object']) if ms else 0} marks; by {rec.get('by')!r}")
        card = w.auto_card
        check(w.auto.running() and w.auto.stage == "several" and card.button.text() == "Stop" and card.busy.isVisible()
              and card.lights.stages == ["done", "busy", "busy"] and not w.object_cards and not others(),
              "and the one object is followed and measured as a press does it: the bar, Stop, the lights; no card until its "
              "report is written, and no dialog", f"{w.auto.stage} {card.lights.stages} cards {sorted(w.object_cards)}")
        done = QtTest_wait(lambda: not w.auto.running(), 900)
        QtTest_wait(lambda: sorted(w.object_cards) == [1], 10)
        md = (case / "object-1" / "two_case.md").read_text(encoding="utf-8") if (case / "object-1" / "two_case.md").exists() else ""
        line = next((ln for ln in md.splitlines() if ln.startswith("> **Objects 1 and 2 were made one object")), "")
        cj = case / "object-1" / "two_case.json"
        seams = ((json.loads(cj.read_text(encoding="utf-8")) if cj.exists() else {}).get("made_one") or {}).get("seams") or []
        check(done and not said and sorted(w.object_cards) == [1] and w.object_cards[1].isVisible() and line
              and md.index(line) < md.index("## Conclusion") and "because a person, in the window, said they are the same object" in line
              and seams and all("asked" in x for x in seams)
              and (("Followed on from object 1's marks alone, the track" in line and "Followed back from object 2's marks alone, it" in line
                    and ("This is the test Find uses to take two of its rows as one object." in line
                         or "So no test here shows that they are one object. Look at the track sheet." in line))
                   if any(x["asked"] for x in seams) else
                   ("one of them has only one mark on its side, so the track cannot be followed from either one's marks alone" in line
                    and "No test here checks that they are one object. Look at the track sheet." in line)),
              "when it ends there is one card, and its report says on its face that objects 1 and 2 were made one because a "
              "person said so, and what the track followed from either one's marks alone did where their marks meet (the "
              "seam test, method section 127), or that a side had one mark there", (line[-300:] or "; ".join(said) or w.auto.why))
        page = (case / "two_objects.md").read_text(encoding="utf-8")
        where = Path(clear.EARLIER) / dated[0].name if dated else "?"
        check("- **made one object:** Objects 1 and 2 were made one object" in page and "## Object 2" not in page and "# TWO: 1 object" in page
              and card.state.isVisible() and "Objects 1 and 2 are now object 1" in card.state.text()
              and f"set aside in {where}, and nothing was deleted" in card.state.text() and card.button.text() == "Measure again"
              and not others() and not too_tall(w),
              "the list is written again with the one object and what was said of it, and the line under the button says once "
              "which objects are now which and where the old folders went", card.state.text()[:160])
        # an object made one is not offered anything to be the same as, with no other object left
        c1 = w.object_cards.get(1)
        check(c1 is not None and c1.same.isHidden() and c1.same_box.isHidden(), "with one object left, its card offers nothing to join")
        w._closing = True
        w.close()
        # at Find's list: two ticked rows taken as one object
        home = Path(td) / "same-object"
        home.mkdir()
        w = mark_qt.open_session(str(video), 1, 24, out=str(home / "case"), workdir=str(frames))
        w.mode_button.click()
        w.show()
        w.do("find")
        p = w.find_panel
        got = QtTest_wait(lambda: not p.running() and len(p.proposals) >= 2 and p.go.isEnabled(), 240)
        if not check(got, "Find lists the two discs", f"{len(p.proposals)} rows"):
            return
        p.rows[0].tick.setChecked(True)
        one = p.one_go.isVisible()
        p.rows[1].tick.setChecked(True)
        QtTest_wait(lambda: False, 0.2)
        check(not one and p.one_go.isVisible() and p.one_go.text() == find_qt.AS_ONE == "They are one object" and p.several_go.isVisible()
              and p.one_go.x() < p.several_go.x() and not others(),
              "with two rows ticked, a second button beside Follow and measure the ticked ones: They are one object (one row "
              "ticked has none: that is This is it)", p.one_go.text())
        seeds = [dict(p.proposals[i].seeds()) for i in (0, 1)]
        p.one_go.click()
        obj = w.ms.marks.get("object", {})
        rec = (w.ms.joined or [{}])[-1]
        hows = [w.ms.how_of("object", n) or "" for n in obj]
        check(set(obj) == set(seeds[0]) | set(seeds[1]) and all(obj[n] == seeds[0][n] for n in seeds[0])
              and {w.ms.kind("object", n) for n in obj} == {"proposed"} and all("who took rows 1 and 2 as one object" in h for h in hows)
              and rec.get("what") == "rows" and rec.get("of") == [1, 2] and rec.get("by") == several.BY_FIND
              and sorted(n for v in rec.get("marks", {}).values() for n in v) == sorted(obj) and not several.things(home / "case")
              and (w.linking() or w.links.get(0) is not None),
              "pressed, the marks of both rows are the window's own object, each saved as proposed and as taken by a person, "
              "with the record that the rows were taken as one; the link starts, and no object folders are made",
              f"{len(obj)} marks; {rec.get('of')} by {rec.get('by')!r}")
        QtTest_wait(lambda: not w.linking(), 240)
        w.finish(show_strip=False)
        saved = json.loads((home / "case" / "two_marks.json").read_text(encoding="utf-8"))
        from mcdonald import report
        told = report.made_one_said(dict(joins=saved.get("joined")))
        w._undo.undo()
        check(saved.get("joined") and saved["joined"][-1]["of"] == [1, 2]
              and told[0].startswith("Rows 1 and 2 of Find's list were taken as one object because a person, at Find's list in the window, said")
              and not w.ms.marks.get("object") and not w.ms.joined,
              "saved, the marks file carries the record, which the report will say (Rows 1 and 2 of Find's list were taken as "
              "one object ...); and one undo takes the marks back and the record with them", told[0][:120])
    finally:
        mark_qt.complain, find_qt.complain, several_qt.complain, measure_qt.complain = keep
        for x in [x for x in QtWidgets.QApplication.topLevelWidgets() if isinstance(x, mark_qt.QtMarker) and x.isVisible() and x.clip is not None
                  and str(getattr(x, "out", "")).startswith((str(case), str(Path(td) / "same-object")))]:
            x._closing = True
            x.close()


def drive_sharing(td):
    """One file to send (share.py). Jacob, 2026-10-15: "it would be useful if I had a single file that I could send
    him that contained the information that he could immediately pick up where I left off." Held here: File -> Share
    for review puts a card in the right column and its one button writes the file, refusing a stretch it cannot
    read; a window opened from the file has the same part of the same video, the sender's marks, the thread and the
    stretches; a stretch's button plays it and stops at its last frame; the answer carries the thread on."""
    print("\nsharing: one file to send, opened where its sender left off")
    from mcdonald import mark_qt, share
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_cli import planted_video
    home = Path(td) / "sharing"
    home.mkdir()
    _, video = planted_video(home, name="shared")
    said, keep = [], mark_qt.complain
    mark_qt.complain = lambda parent, text: said.append(text)
    w = w2 = None
    try:
        w = mark_qt.open_session(str(video), 1, 24, out=str(home / "case"), workdir=str(home / "frames"))
        w.show()
        w.ms.add("object", 3, 100.0, 120.0)
        w.ms.add("object", 9, 160.0, 150.0)
        w.marks_changed()
        w.do("share")
        card = w.share_card
        check(card is not None and card.isVisible() and card.m is None and "1-24" in card.stretches.toPlainText(),
              "File -> Share for review puts its card in the right column, the part that is open as the first stretch")
        card.note.setPlainText("Bird? Look at 3-9.")
        card.stretches.setPlainText("3-9: the beat\nnot a stretch")
        card.name.setText("Jacob")
        card.go.click()
        check(card.saved is None and "not a stretch" in card.result.text(), "a line that is not a stretch is named, and nothing is saved",
              card.result.text()[:60])
        card.stretches.setPlainText("3-9: the beat")
        card.go.click()
        sent = card.saved
        m = share.read(sent) if sent else {}
        check(sent is not None and sent.suffix == share.SUFFIX and sent.parent == home and m.get("part") == [1, 24]
              and m.get("look") == [{"first": 3, "last": 9, "what": "the beat"}] and m["thread"][-1]["by"] == "Jacob"
              and m["thread"][-1]["agent"] is False, "its one button saves one file beside the results: the part, the stretch, the note",
              str(sent))
        w._closing = True
        w.close()
        w = None
        w2 = mark_qt.open_shared(str(sent), cases=str(home / "receiver"), workdir=str(home / "frames"))
        sc = w2.share_card if w2 is not None else None
        check(w2 is not None and sc is not None and sc.m is not None and (w2.clip.n0, w2.clip.n1) == (1, 24)
              and sorted(w2.ms.marks.get("object", {})) == [3, 9] and Path(w2.out).parent.parent == home / "receiver",
              "a window opened from it has the same part, the sender's marks, and its own folder", "; ".join(said)[:120])
        if sc is None:
            return
        texts = " ".join(lab.text() for lab in sc.findChildren(mark_qt.QtWidgets.QLabel))
        check("From Jacob" in texts and "Bird? Look at 3-9." in texts and "same file" in texts and len(sc.looks) == 1,
              "its card says who it is from, what they asked, that the video is the same file, and the stretch to look at")
        sc.looks[0].click()
        QtTest_wait(lambda: not w2._playing, 10)
        check(not w2._playing and w2.n == 9, "the stretch's button plays it, and it stops at its last frame", f"stopped on {w2.n}")
        w2.play_stretch(3, 9)
        time.sleep(0.6)                               # the window held up: the clock runs on past the stretch's end
        QtTest_wait(lambda: not w2._playing, 10)
        check(not w2._playing and w2.n == 9, "held up for a moment while it plays, it still stops on the stretch's last frame, "
              "not past it (the Mac runner, 2026-10-15: stopped on 10)", f"stopped on {w2.n}")
        sc.note.setPlainText("Looks like a bird to me.")
        sc.name.setText("Ravi")
        sc.go.click()
        m3 = share.read(sc.saved) if sc.saved else {}
        check(sc.saved is not None and [n["by"] for n in m3.get("thread", [])] == ["Jacob", "Ravi"] and m3.get("look") == m["look"],
              "the answer is a file of its own that carries the thread on", " -> ".join(n["by"] for n in m3.get("thread", [])))
        check(w2.home.share_button.text() == "Open a shared file…" and "open_share" in w2.acts and "share" in w2.acts,
              "the first screen and the File menu both open a shared file")
        check(not sc.measured and not hasattr(sc, "again"), "a file of marks alone has nothing measured to measure again, and no button for it")
        # Start over in a window opened from a shared file (2026-11-22): the sender's marks are set aside, and the thread
        # stays -- its file in the folder (`clear.KEEP`), and its card in the column, made again with what was typed
        sc.note.setPlainText("Starting over, to see whether I find the same.")
        there = Path(w2.out).parent
        got = w2.auto.start_over() or {}
        sc2 = w2.share_card
        check("shared_marks.json" in got.get("moved", []) and got.get("kept") == [f"shared{share.KEPT}"] and not w2.ms.count()
              and sc2 is not None and sc2 is not sc and sc2.m is not None and sc2.isVisible()
              and sc2.note.toPlainText() == "Starting over, to see whether I find the same." and sc2.name.text() == "Ravi"
              and (there / f"shared{share.KEPT}").exists() and [n["by"] for n in share.thread_of(there)[0]][:1] == ["Jacob"]
              and not [rel for rel, _ in share._case_files(there) if rel.startswith("earlier")]
              and w2.auto_card.state.text().startswith("The results from before were set aside in earlier"),
              "Start over in a window opened from a shared file sets the sender's marks aside and keeps the thread: its card is "
              "there again with what was typed, and a file to send back would carry nothing that was set aside",
              f"moved {got.get('moved')}; kept {got.get('kept')}")
        # `mcdonald share rerun` in the window (2026-10-17): a file whose object was measured, measured again on its card
        from test_cli import mcdonald as run_cli
        made = home / "measured" / "shared"
        (made / "object-1").mkdir(parents=True)
        track = made / "object-1" / "shared_track.csv"
        track.write_text("frame,x_px,y_px\n" + "".join(f"{n},{100 + 3 * n},{120 + n}\n" for n in range(2, 22)), encoding="utf-8")
        rc, _, err = run_cli("run", video, "--track", track, "--n0", 1, "--n1", 24, "--out", made / "object-1",
                             "--skip", "integrity,symbology", cwd=home)
        measured = home / "measured.mcdonald"
        share.make(measured, video, folder=made, note="measure it again", by="Jacob", when="2026-10-17T12:00:00+00:00")
        w2._closing = True
        w2.close()
        w2 = mark_qt.open_shared(str(measured), cases=str(home / "receiver"), workdir=str(home / "frames"))
        sc = w2.share_card if w2 is not None else None
        ok = rc == 0 and sc is not None and len(sc.measured) == 1 and hasattr(sc, "again") and sc.again.isEnabled()
        check(ok, "a file with a measured object has a button on its card to measure it again", (err or "")[-160:])
        if ok:
            sc.again.click()
            QtTest_wait(lambda: getattr(sc, "_again", None) is None and sc.again_said.isVisible(), 120)
            check(sc.again_said.isVisible() and sc.again_said.text().startswith("✓ Its numbers come back the same")
                  and sc.again.isEnabled() and not w2.findChildren(mark_qt.BusyCard),
                  "its button measures the object again behind a wait's card, and says the numbers come back the same",
                  sc.again_said.text()[:120])
        # a long sender's name (Jacob, 2026-12-07: the catalog route's card for PR052 went past the column's right edge,
        # its heading on one line, and showed "mcdonald&#x27;s"): the heading wraps, the card stays inside the column
        if sc is not None:
            from mcdonald import share_qt
            by = "mcdonald's catalog route, the computer that measured every video"
            wide = share_qt.ShareCard(w2, dict(sc.m, made={"by": by, "agent": True}), sc.folder, sc.check)
            w2.show_share(wide)
            QtTest_wait(lambda: False, 0.3)           # laid out in the column
            view = w2.panel_area.viewport().width()
            heads = [lab.text() for lab in wide.findChildren(mark_qt.QtWidgets.QLabel) if lab.text().startswith("From ")]
            check(wide.isVisible() and max(wide.width(), wide.minimumSizeHint().width()) <= view
                  and heads == [f"From {by} (an AI agent)"],
                  "a long name on a shared file's card wraps, and the card stays inside the column, its apostrophe shown "
                  "as one (2026-12-07: on one line it made the card wider than the column, and its right side was cut off)",
                  f"{wide.width()} wide, needs {wide.minimumSizeHint().width()}, in {view}; {heads}")
            # the objects a line for each conclusion (Jacob, 2026-12-07, PR052's card), not each object and its conclusion in turn
            once = share_qt.ShareCard(w2, dict(sc.m, objects={"1": "No physical conclusion", "3": "Beats like a bird",
                                                              "2": "No physical conclusion"}), None)
            words = " ".join(lab.text() for lab in once.findChildren(mark_qt.QtWidgets.QLabel))
            check("Objects 1 and 2: no physical conclusion\nObject 3: beats like a bird" in words,
                  "the card's objects are a line for each conclusion", words[-120:])
            once.deleteLater()
    finally:
        mark_qt.complain = keep
        for x in (w, w2):
            if x is not None:
                x._closing = True
                x.close()


def yellow_pixels(widget):
    """How many of `widget`'s pixels, as it draws itself now, are the ruler's yellow (`mark_qt.RULER`)."""
    from PySide6 import QtGui
    img = widget.grab().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32)
    a = np.frombuffer(img.constBits(), np.uint8, img.bytesPerLine() * img.height()).reshape(img.height(), -1, 4)
    b, g, r = (a[..., i].astype(int) for i in range(3))   # RGB32 is B, G, R, A in memory
    return int(((r > 200) & (g > 170) & (b < 110)).sum())


def unlink_when_free(path, seconds=10):
    """Remove a file the window has just let go of. Windows does not remove a file another process has open: on its runner
    far.mp4 was still open just after its window closed (run 146), most likely by the window's sound check (ffprobe, in a
    thread of its own, `SoundControl.check`). Waited for, and said, rather than a crash of the whole drive."""
    end, t0 = time.monotonic() + seconds * PATIENCE, time.monotonic()
    while True:
        try:
            Path(path).unlink()
            break
        except PermissionError:
            if time.monotonic() > end:
                raise
            QtTest_wait(lambda: False, 0.05)
    if time.monotonic() - t0 > 0.04:
        print(f"  NOTE  {Path(path).name} was held open {time.monotonic() - t0:.2f} s after its window let it go")


def QtTest_wait(cond, seconds):
    from PySide6 import QtWidgets
    end = time.monotonic() + seconds * PATIENCE
    while not cond() and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()        # not QTest.qWait: it holds the GIL, and the threads waited for starve
        time.sleep(0.005)
    return bool(cond())


def drive(target):
    """The child: open one window and press everything."""
    qt = target == "PySide6"
    import atexit
    cfg = tempfile.mkdtemp(prefix="mcdonald-test-config-")     # QSettings: not the person's own, and not left behind
    atexit.register(shutil.rmtree, cfg, ignore_errors=True)
    os.environ["XDG_CONFIG_HOME"] = cfg
    try:
        if qt:
            from mcdonald import mark_qt
            mark_qt.application()
            import gc
            gc.callbacks.append(lambda phase, info: phase == "start" and threading.current_thread() is not threading.main_thread()
                                and OFF_MAIN.append((threading.current_thread().name, info["generation"])))
        else:
            import matplotlib
            matplotlib.use(target, force=True)
            import matplotlib.pyplot as plt
            plt.close(plt.figure())
    except Exception as ex:                       # ImportError, or whatever the toolkit raises
        print(f"{type(ex).__name__}: {(str(ex).splitlines() or [''])[0]}")
        return CANNOT_OPEN
    print(UP, flush=True)
    Rig = QtRig if qt else MplRig
    with tempfile.TemporaryDirectory() as td:
        clip = SyntheticClip()
        rig = Rig(clip, mark.MarkSet("synthetic", "/nowhere/synthetic.mp4", clip.fps), f"{td}/synthetic")

        def new_rig(ms):
            return Rig(clip, ms, f"{td}/{ms.tag}")
        print(f"\n== {target}: {rig.describe()}")
        drive_the_window(rig)
        drive_stepping(rig)
        drive_two_clicks(rig)
        drive_classes(rig)
        drive_every_key(rig)
        drive_zoom_and_pan(rig)
        drive_pixels_are_where_the_coordinates_say(rig)
        if qt:
            def tips(after):
                """The tooltips seen at every check since the last call (`check` walks them all, `long_tips`): one
                check that none broke the rule -- one short sentence at most (Jacob, 2026-11-22)."""
                see_tips(now=True)
                bad = dict(TIPS_SEEN)
                check(not bad, f"every tooltip seen during {after} is one short sentence at most: {TIP_WORDS} words, one line",
                      "; ".join(f"{why}, {where}: {text[:80]!r}" for text, (why, where) in list(bad.items())[:4]))
                TIPS_SEEN.clear()
            tips("the checks both windows share")
            for driver, args in ((drive_the_menus, (rig,)), (drive_plain_words, (rig,)), (drive_boxes_fit, (rig,)),
                                 (drive_modes, (rig,)), (drive_jewels, (rig,)), (drive_the_finder, (rig, new_rig)),
                                 (drive_finding, (new_rig,)), (drive_extraction, (td,)), (drive_getting_in, (td,)),
                                 (drive_on_its_side, (td,)), (drive_one_window, (td,)), (drive_opening_another, (td,)),
                                 (drive_segments, (td,)), (drive_the_first_screen_and_memory, (td,)), (drive_preferences, ()),
                                 (drive_the_add_on, (td,)), (drive_measuring, (td,)), (drive_several, (td,)),
                                 (drive_closing, (td,)), (drive_sharing, (td,)), (drive_remembered_folders, (td,)),
                                 (drive_one_button, (td,)),
                                 (drive_same_object, (td,)), (drive_what_is_known, (td,)), (drive_sound, (td,)),
                                 (drive_redact, (td,)), (drive_record, (td,)), (drive_collector, ())):
                driver(*args)
                tips(driver.__name__)
            check(len(CARDS_READ) >= 6 and not CARDS_SEEN,
                  f"every report card shown said its conclusion in one short sentence under the label, and what a real speed "
                  f"needs in one too: {len(CARDS_READ)} different lines, each at most {report_words()} words (Jacob, 2026-11-23)",
                  "; ".join(f"{why}: {text[:110]!r}" for text, why in list(CARDS_SEEN.items())[:4]))
        saved = drive_saving(rig, new_rig)
        # what the two windows put on disk from the same clicks, for the harness to compare
        print(SAVED + json.dumps(saved, sort_keys=True), flush=True)
    return 1 if FAIL else 0


OFF_MAIN = []                 # (thread, generation) of every cycle collection that ran outside the window's thread


def drive_collector():
    """Python's cycle collector runs in the window's thread only (mark_qt.Collector, 2026-10-15). Left to itself it
    ran in Measure's thread and freed a closed Preferences page there -- its widgets destroyed outside the thread that
    made them -- and the Mac runner crashed in three runs of three at the track sheet's answer. Held over the whole
    of this window's drive, Measure, Find, Follow and the one press included: no collection outside the main thread."""
    print("\nfinder: the cycle collector stays in the window's thread")
    import gc
    from mcdonald import mark_qt
    app = mark_qt.application()
    check(not gc.isenabled() and app.collector.timer.isActive(),
          "while there is a window, automatic collection is off and the window's timer collects instead")
    check(not OFF_MAIN, "and through everything this window did -- Measure, Find, Follow, the one press -- no collection ran "
          "outside the window's thread", f"{len(OFF_MAIN)}: {OFF_MAIN[:4]}")


def drive_remembered_folders(td):
    """The file dialogs open where the person last looked. Jacob, 2026-10-15: "when I open a shared file (or
    video), can the file chooser remember where I last looked?" Held here: a dialog with nothing remembered for
    its kind opens where its caller said; the folder of the file chosen is kept for that kind and the next dialog
    of the kind opens there; cancelling keeps the old one; a remembered folder that is gone is ignored; kinds do
    not share (a shared file's folder is not a video's); and File -> Open a shared file goes through it."""
    print("\nremembered folders: a dialog opens where the last file of its kind was chosen")
    from PySide6 import QtWidgets
    from mcdonald import mark_qt
    home = Path(td) / "remember"
    (home / "a").mkdir(parents=True)
    (home / "b").mkdir()
    seen, answers = [], [str(home / "a" / "one.mcdonald"), str(home / "b" / "two.mcdonald"), "",
                         str(home / "a" / "three.mcdonald"), str(home / "a" / "clip.mp4"), str(home / "a" / "clip2.mp4"),
                         str(home / "a" / "four.mcdonald")]
    keep, keep_open = QtWidgets.QFileDialog.getOpenFileName, mark_qt.open_shared

    def fake(parent, title, where, what, *rest):
        seen.append(where)
        return answers.pop(0), what
    QtWidgets.QFileDialog.getOpenFileName = fake
    for key in ("folders/shared", "folders/marks", "clips"):
        mark_qt.settings().remove(key)
    w = None
    try:
        got = mark_qt.choose_file(None, "open a shared file", str(home), "*", remember="shared")
        check(got == str(home / "a" / "one.mcdonald") and seen[-1] == str(home),
              "with nothing remembered, the dialog opens where its caller said", f"opened in {seen[-1]}")
        check(mark_qt.settings().value("folders/shared") == str(home / "a"),
              "the folder the file came from is remembered for files of that kind", str(mark_qt.settings().value("folders/shared")))
        mark_qt.choose_file(None, "open a shared file", str(home), "*", remember="shared")
        check(seen[-1] == str(home / "a") and mark_qt.settings().value("folders/shared") == str(home / "b"),
              "the next dialog of the kind opens there, and the folder moves with the next choice", f"opened in {seen[-1]}")
        got = mark_qt.choose_file(None, "open a shared file", str(home), "*", remember="shared")
        check(got is None and mark_qt.settings().value("folders/shared") == str(home / "b"), "cancelling the dialog changes nothing")
        shutil.rmtree(home / "b")
        mark_qt.choose_file(None, "open a shared file", str(home), "*", remember="shared")
        check(seen[-1] == str(home), "a remembered folder that is no longer there is ignored", f"opened in {seen[-1]}")
        mark_qt.choose_video()
        check(seen[-1] == "" and mark_qt.settings().value("clips") == str(home / "a"),
              "a video's folder is a kind of its own (the shared file's folder is not offered), kept under the old key",
              f"opened in {seen[-1]!r}, clips {mark_qt.settings().value('clips')!r}")
        mark_qt.choose_video()
        check(seen[-1] == str(home / "a"), "File -> Open opens where the last video was chosen from", f"opened in {seen[-1]}")
        opened = []
        mark_qt.open_shared = lambda path, **kw: opened.append(path)
        w = mark_qt.QtMarker(cases=str(home / "cases"), workdir=str(home / "frames"))
        w.open_share()
        check(seen[-1] == str(home / "a") and opened == [str(home / "a" / "four.mcdonald")],
              "File -> Open a shared file starts in the folder the last shared file came from", f"opened in {seen[-1]}, got {opened}")
    finally:
        QtWidgets.QFileDialog.getOpenFileName, mark_qt.open_shared = keep, keep_open
        for key in ("folders/shared", "folders/marks", "clips"):
            mark_qt.settings().remove(key)
        if w is not None:
            w.close()


def drive_preferences():
    """Edit -> Preferences: CPU cores (Jacob, 2026-10-11: "mcdonald GUI should allow the user to change this as an option in
    the Preferences menu (saved across sessions)"): a page over the video, not a dialog; the choice caps every pool
    from the next step on, is remembered, and is put back by the next start. MCDONALD_CPUS set before the window
    opened wins, and the page says so."""
    print("\nfinder: preferences")
    from mcdonald import autolink, mark_qt, progress
    from PySide6 import QtWidgets
    keep = {k: os.environ.pop(k, None) for k in (progress.CPUS_VAR, mark_qt.CPUS_FROM_OUTSIDE)}
    mark_qt.settings().remove("cpus")
    have = progress.cpus(allowed=False)
    try:
        mark_qt.use_remembered_cpus()
        w = mark_qt.QtMarker(cases=tempfile.gettempdir())
        w.show()
        w.do("preferences")
        d = w.prefs_page
        check(d is not None and w.stack.currentWidget() is d and d.cores.isEnabled() and d.cores.value() == 0
              and d.cores.text() == mark_qt.cores_by_default(have) and progress.cpus() == have,
              "Edit -> Preferences: CPU cores, a page over the video, at first allows all of them", d.cores.text())
        most = progress.MOST_WORKERS
        check(mark_qt.cores_by_default(most) == f"all {most}"
              and mark_qt.cores_by_default(most + 64) == f"{most} of {most + 64}, the default",
              "its default said: all of them, or on a larger computer MOST_WORKERS (more measure no sooner)",
              mark_qt.cores_by_default(most + 64))
        if have >= 2:                                 # as on a computer with more than MOST_WORKERS
            try:
                progress.MOST_WORKERS = 1
                mark_qt.choose_cpus(have)
                above = os.environ.get(progress.CPUS_VAR)
                mark_qt.choose_cpus(1)
                at = os.environ.get(progress.CPUS_VAR)
            finally:
                progress.MOST_WORKERS = most
                progress.limit_cpus(None)
                mark_qt.settings().remove("cpus")
            check(above == str(have) and at is None,
                  "more than the default chosen is used as chosen; the default chosen is the default",
                  f"{above!r}, {at!r}")
        d.cores.setValue(1)
        check(mark_qt.settings().value("cpus") in (1, "1") and progress.cpus() == 1 and progress.workers(None) == 1
              and autolink.default_procs() == 1,
              "one chosen: every pool from the next step has one worker, the link's too, and it is remembered",
              f"cpus() {progress.cpus()}, setting {mark_qt.settings().value('cpus')!r}")
        d.close()
        w.close()
        progress.limit_cpus(None)
        mark_qt.use_remembered_cpus()
        check(progress.cpus() == 1, "the next start puts it back", f"cpus() {progress.cpus()}")
        w = mark_qt.QtMarker(cases=tempfile.gettempdir())
        w.do("preferences")
        check(w.prefs_page.cores.value() == 1, "and Preferences shows it")
        w.prefs_page.cores.setValue(0)
        check(progress.cpus() == have and mark_qt.settings().value("cpus") in (0, "0"), "all of them again lifts the limit")
        w.prefs_page.close()
        w.close()

        os.environ[progress.CPUS_VAR] = "1"           # a person who set it themselves, before the window opened
        mark_qt.settings().setValue("cpus", 0)
        mark_qt.use_remembered_cpus()
        w = mark_qt.QtMarker(cases=tempfile.gettempdir())
        w.do("preferences")
        check(progress.cpus() == 1 and not w.prefs_page.cores.isEnabled()
              and progress.CPUS_VAR in " ".join(lb.text() for lb in w.prefs_page.findChildren(QtWidgets.QLabel)),
              "MCDONALD_CPUS set before the window opened wins over the remembered choice, and the page says so")
        w.prefs_page.close()
        w.close()
    finally:
        mark_qt.settings().remove("cpus")
        for k, v in keep.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    # Edit -> Preferences (Jacob, 2026-10-15), with where data is saved as well as the CPU cores
    from mcdonald import storage
    from PySide6 import QtGui
    keep = {k: os.environ.get(k) for k in ("MCDONALD_HOME",)}
    kept = {k: mark_qt.settings().value(k) for k in ("storage", "cases")}
    chose, td = mark_qt.choose_folder, tempfile.mkdtemp(prefix="mcdonald-prefs-")
    try:
        w = mark_qt.QtMarker(cases=tempfile.gettempdir())
        w.show()
        tops = {t.text().replace("&", ""): t.menu() for t in w.menuBar().actions()}
        act = w.acts["preferences"]
        check("Preferences" not in tops and act in tops["Edit"].actions() and act.text() == "Preferences…"
              and act.shortcut() == QtGui.QKeySequence("Ctrl+,") and act.menuRole() == QtGui.QAction.MenuRole.PreferencesRole,
              "Preferences… is under Edit, with Ctrl+, (on a Mac, Qt moves it to mcDonald -> Settings); there is no "
              "Preferences menu", ", ".join(tops))
        act.trigger()
        d = w.prefs_page
        heads = [lb.text() for lb in d.findChildren(QtWidgets.QLabel)]
        check(d is not None and w.stack.currentWidget() is d and {"Where data is saved", "CPU cores"} <= set(heads)
              and str(storage.home()) in d.storage.text() and " free)" in d.storage.text() and d.change.isVisible()
              and d.back.text() == "← Back",
              "the page has a section for each setting: where data is saved (the folder, the room there, Change…) and "
              "the CPU cores; with no video open its way back says Back, not Back to the video", d.storage.text())
        mark_qt.choose_folder = lambda parent, title, where, remember=None: str(Path(td) / "store")
        d.change.click()
        check(os.environ.get("MCDONALD_HOME") == str(Path(td) / "store") and mark_qt.settings().value("storage") == str(Path(td) / "store")
              and mark_qt.cases_folder() == str(Path(td) / "store") and str(Path(td) / "store") in d.storage.text()
              and f"saved to {Path(td) / 'store'} (" in w.home.where.text(),
              "Change… there changes it as the first screen's does -- remembered, seen by everything started from here, "
              "results saved there too -- and both say so", d.storage.text())
        import weakref
        gone = weakref.ref(d)
        d.close()
        for _ in range(5):
            QtWidgets.QApplication.processEvents()          # the page leaves the stack on the next turn
        del d
        check(gone() is None, "closed, the page is freed at once: nothing on it refers back to it, so no collector -- in "
              "whatever thread -- is left to free its widgets")
        w.close()
    finally:
        mark_qt.choose_folder = chose
        shutil.rmtree(td, ignore_errors=True)
        for k, v in keep.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        for k, v in kept.items():
            if v is None:
                mark_qt.settings().remove(k)
            else:
                mark_qt.settings().setValue(k, v)

    # Sound and the graphics card (Jacob, 2026-10-19: "a drop-down menu for the user to choose the audio device, in case
    # they want to adjust to something other than the system default" and "a GPU selection option; this should be greyed
    # out if no GPU is available"), with the computer's own lists, ffplay and its tone stood in for
    from mcdonald import gpu, speaker
    keep = speaker.outputs, speaker.try_output, speaker.available, speaker.Speaker, gpu.found, gpu.installed
    from mcdonald import propose
    kept = {k: mark_qt.settings().value(k) for k in ("sound/device", "gpu", "gpu/find")}
    kept_env = {k: os.environ.pop(k, None) for k in (gpu.GPU_VAR, mark_qt.GPU_FROM_OUTSIDE, propose.FIND_CARD_VAR,
                                                     mark_qt.FIND_CARD_FROM_OUTSIDE)}
    played = []

    class Speaker:
        def __init__(self, video, program=None, device=None):
            self.device = device

        def play(self, t, until=None, speed=1.0):
            played.append(self.device)
            return True

        def playing(self):
            return False

        def stop(self):
            pass

    def slow_cards():
        time.sleep(0.3)
        return [dict(name="Test Graphics One", vendor="10de", compute=True, cuda=True),
                dict(name="Test Graphics Old", vendor="1002", compute=False, cuda=False),
                dict(name="Test Graphics Two", vendor="8086", compute=True, cuda=False),
                dict(name="Test Graphics Three", vendor="10de", compute=True, cuda=True)]
    try:
        gpu.installed = lambda: True
        speaker.outputs = lambda program=None: ["Speakers (Test)", "Headphones (Test)"]
        speaker.available = lambda: "ffplay"
        speaker.try_output = lambda device, program=None, timeout=10: device != "Gone (Test)"
        speaker.Speaker = Speaker
        gpu.found = slow_cards
        for k in kept:
            mark_qt.settings().remove(k)
        w = mark_qt.QtMarker(cases=tempfile.gettempdir())
        w.show()
        w.do("preferences")
        d = w.prefs_page
        heads = [lb.text() for lb in d.findChildren(QtWidgets.QLabel)]
        looking = (d.sound_said.text(), d.gpu.isEnabled(), d.gpu.currentText(), d.gpu_said.text())
        QtTest_wait(lambda: w._cards is not None, 10)
        items = lambda box: [box.itemText(i) for i in range(box.count())]
        check({"Sound", "Graphics card (GPU)"} <= set(heads) and looking[0] == "Looking for the sound devices…"
              and looking[1:] == (False, "Looking…", "Looking for graphics cards…"),
              "Preferences has a Sound section and a Graphics card (GPU) section, filled in once the computer has been "
              "asked: until then they say they are looking, and the graphics card is greyed out", str(looking))
        check(items(d.sound_device) == ["System default", "Speakers (Test)", "Headphones (Test)"] and d.sound_device.currentIndex() == 0
              and d.sound_device.isEnabled() and d.sound_test.isEnabled() and "Remembered" in d.sound_said.text(),
              "Sound: System default first, then each output ffplay can play to, and at first the system default",
              str(items(d.sound_device)))
        d.sound_device.setCurrentIndex(2)
        d.sound_device.activated.emit(2)              # as a person's choice arrives
        sc = mark_qt.SoundControl("/nowhere/v.mp4", {"/nowhere/v.mp4": "sound"})
        sc.button.setParent(d)                        # a player's speaker button, on the page rather than a window of its own
        sc.check()
        sc.play(1.0)
        check(mark_qt.settings().value("sound/device") == "Headphones (Test)" and played == ["Headphones (Test)"],
              "an output chosen is remembered, and the window's sound plays there", str(played))
        d.sound_test.click()
        QtTest_wait(lambda: not w._trying, 5)
        check(d.sound_said.text() == "The tone played on Headphones (Test). If you heard nothing, choose another and try again."
              and d.sound_test.isEnabled(), "Play a test sound plays a short tone there, and says so", d.sound_said.text())
        check(items(d.gpu) == ["Test Graphics One", "Test Graphics Three", "None: the CPU only"] and d.gpu.isEnabled()
              and d.gpu.currentIndex() == 0 and d.gpu_said.text() == mark_qt.GPU_USED
              and "same measurement as on the CPU" in mark_qt.GPU_USED,
              "Graphics card: the cards mcDonald can compute on, and None -- not one that cannot compute, nor one it cannot "
              "use (Jacob, 2026-10-19: \"only show devices with real GPU features\"); the first until another is chosen; and "
              "it says what runs on the card, and that the measurement is the CPU's", str(items(d.gpu)))
        cores = mark_qt.progress.default_workers()
        check(items(d.find_card) == [w for w, _ in mark_qt.FIND_CARD_CHOICES] and d.find_card.isEnabled()
              and d.find_card.currentData() == "auto"
              and d.find_card_said.text() == mark_qt.FIND_CARD_SAID["auto"].format(cores=cores, frames=mark_qt.find_card_frames(cores))
              and "same list" in d.find_card_said.text() and str(cores) in d.find_card_said.text(),
              "under the card, where Find searches (decision 12): on the card where that is faster, at first; and the "
              "line says the list is the same either way, and from what size of frame the card is used here",
              d.find_card_said.text())
        d.find_card.setCurrentIndex(1)
        d.find_card.activated.emit(1)
        check(mark_qt.find_card_setting() == "yes" and propose.find_card_asked() == "yes"
              and d.find_card_said.text() == mark_qt.FIND_CARD_SAID["yes"],
              "Always on the card: remembered, put where Find reads it, and said", d.find_card_said.text())
        d.find_card.setCurrentIndex(2)
        d.find_card.activated.emit(2)
        no = (mark_qt.find_card_setting(), propose.find_card_asked(), d.find_card_said.text())
        d.find_card.setCurrentIndex(0)
        d.find_card.activated.emit(0)
        check(no == ("no", "no", mark_qt.FIND_CARD_SAID["no"]) and mark_qt.find_card_setting() == "auto"
              and propose.FIND_CARD_VAR not in os.environ,
              "Always on the CPU, likewise; and back to where it is faster, which leaves nothing set", str(no[:2]))
        d.gpu.setCurrentIndex(1)
        d.gpu.activated.emit(1)
        check(mark_qt.gpu_setting() == "Test Graphics Three" and os.environ.get(gpu.GPU_VAR) == "Test Graphics Three",
              "a card chosen is remembered, and put where the measuring reads it", str(os.environ.get(gpu.GPU_VAR)))
        d.gpu.setCurrentIndex(2)
        d.gpu.activated.emit(2)
        check(mark_qt.gpu_setting() == mark_qt.GPU_NONE and gpu.asked() == gpu.NONE and gpu.card() is None,
              "None chosen is remembered, and the measuring is on the CPU from the next step", mark_qt.gpu_setting())
        check(not d.find_card.isEnabled() and d.find_card_said.text() == mark_qt.FIND_CARD_NONE,
              "with None chosen, where Find searches is greyed out, and the line says it searches on the CPU",
              d.find_card_said.text())
        d.close()
        os.environ.pop(gpu.GPU_VAR, None)
        mark_qt.settings().setValue("gpu", "Test Graphics Three")
        mark_qt.use_remembered_gpu()
        first = (os.environ.get(gpu.GPU_VAR), os.environ.get(mark_qt.GPU_FROM_OUTSIDE))
        os.environ[gpu.GPU_VAR] = "none"                                  # as a shell that started the window would set it
        mark_qt.use_remembered_gpu()
        check(first == ("Test Graphics Three", None) and os.environ.get(gpu.GPU_VAR) == "none"
              and os.environ.get(mark_qt.GPU_FROM_OUTSIDE) == "none",
              "when the window opens, the card remembered is the one the measuring uses; one set before the window "
              "opened wins", str(first))
        mark_qt.settings().setValue("gpu/find", "no")
        mark_qt.use_remembered_gpu()
        find_first = os.environ.get(propose.FIND_CARD_VAR)
        os.environ[propose.FIND_CARD_VAR] = "yes"
        mark_qt.use_remembered_gpu()
        check(find_first == "no" and os.environ.get(propose.FIND_CARD_VAR) == "yes"
              and os.environ.get(mark_qt.FIND_CARD_FROM_OUTSIDE) == "yes",
              "where Find searches likewise: the one remembered, unless MCDONALD_FIND_CARD was set before", str(find_first))
        os.environ.pop(gpu.GPU_VAR, None)
        os.environ.pop(mark_qt.GPU_FROM_OUTSIDE, None)
        w.do("preferences")
        d = w.prefs_page
        QtTest_wait(lambda: w._cards is not None and d.gpu.count() == 3, 10)
        check(not d.find_card.isEnabled() and d.find_card.currentData() == "yes" and "before the window opened" in d.find_card_said.text()
              and propose.FIND_CARD_VAR in d.find_card_said.text(),
              "and Preferences says so, that choice greyed out", d.find_card_said.text())
        d.close()
        for k in (propose.FIND_CARD_VAR, mark_qt.FIND_CARD_FROM_OUTSIDE):
            os.environ.pop(k, None)
        mark_qt.settings().setValue("gpu/find", "auto")
        os.environ[gpu.GPU_VAR] = "none"
        mark_qt.use_remembered_gpu()
        w.do("preferences")
        d = w.prefs_page
        QtTest_wait(lambda: w._cards is not None and d.gpu.count() == 3, 10)
        check(not d.gpu.isEnabled() and "before the window opened" in d.gpu_said.text() and gpu.GPU_VAR in d.gpu_said.text(),
              "and Preferences says so, the choice greyed out", d.gpu_said.text())
        d.close()
        for k in (gpu.GPU_VAR, mark_qt.GPU_FROM_OUTSIDE):
            os.environ.pop(k, None)
        gpu.installed = lambda: False
        w.do("preferences")
        d = w.prefs_page
        QtTest_wait(lambda: w._cards is not None and d.gpu.count() == 3, 10)
        check(not d.gpu.isEnabled() and items(d.gpu)[0] == "Test Graphics One" and "Test Graphics One can do the slow steps" in d.gpu_said.text()
              and "add-on for graphics cards" in d.gpu_said.text() and "every step runs on the CPU" in d.gpu_said.text(),
              "a card mcDonald could use, with the add-on for it not installed: named, greyed out, and the page says that "
              "the add-on is what it waits for and that every step runs on the CPU until then (drive_the_add_on has the "
              "button that installs it)", d.gpu_said.text()[:90])
        d.close()
        gpu.installed = lambda: True

        # Every opening of the page looks for the devices on a thread of its own, and the waits above are met by what the
        # look before left: one still looking would hand its cards to the next page (seen 2026-11-22, when the checks grew
        # slower by the tooltips' walk). So: every look over, and what it found handed in, before the stand-in changes
        QtTest_wait(lambda: not any(t.name == "mcdonald-devices" for t in threading.enumerate()), 20)
        QtTest_wait(lambda: False, 0.2)
        mark_qt.settings().setValue("sound/device", "Gone (Test)")       # unplugged since it was chosen
        gpu.found = lambda: []
        w.do("preferences")
        d = w.prefs_page
        QtTest_wait(lambda: w._cards == [], 10)
        check(d.sound_device.currentText() == "Gone (Test) (not connected now)"
              and d.sound_said.text() == "Gone (Test) is not connected now: the sound plays on the system default until it is.",
              "one chosen that is not connected now is still the choice, and the page says the sound plays on the system "
              "default until it is", d.sound_said.text())
        d.sound_test.click()
        QtTest_wait(lambda: not w._trying, 5)
        check("could not be used" in d.sound_said.text(), "and its test tone says it could not be used", d.sound_said.text())
        check(not d.gpu.isEnabled() and items(d.gpu) == ["None found"] and d.gpu_said.text() == "No graphics card (GPU) was found on this computer.",
              "with no graphics card, the choice is greyed out, and the page says none was found", str(items(d.gpu)))
        QtTest_wait(lambda: not any(t.name == "mcdonald-devices" for t in threading.enumerate()), 20)     # as above: every look over
        QtTest_wait(lambda: False, 0.2)
        gpu.found = lambda: [dict(name="Apple M2", vendor="106b", compute=True, cuda=False)]   # a Mac's: it computes, but not for mcDonald yet
        d.close()
        w.do("preferences")
        d = w.prefs_page
        QtTest_wait(lambda: w._cards and w._cards[0]["name"] == "Apple M2", 10)
        check(not d.gpu.isEnabled() and items(d.gpu) == ["None found"]
              and d.gpu_said.text() == "The graphics card here, Apple M2, is not one mcDonald can compute on yet (it uses NVIDIA cards), "
                                       "so there is none to choose.",
              "with a card that computes but is not one mcDonald can use, the choice is greyed out, and the page says which "
              "cards it uses", d.gpu_said.text())
        gpu.found = lambda: [dict(name="AMD FirePro 2270", vendor="1002", compute=False, cuda=False)]      # merlin's
        d.close()
        w.do("preferences")
        d = w.prefs_page
        QtTest_wait(lambda: w._cards and w._cards[0]["name"] == "AMD FirePro 2270", 10)
        check(not d.gpu.isEnabled() and items(d.gpu) == ["None found"]
              and d.gpu_said.text() == "The graphics card here, AMD FirePro 2270, cannot be used for computing, so there is none to choose.",
              "with graphics cards none of which can compute, the choice is greyed out too, and the page names them",
              d.gpu_said.text())
        from PySide6 import QtGui
        pal, G, R = d.gpu.palette(), QtGui.QPalette.ColorGroup, QtGui.QPalette.ColorRole
        check(all(pal.color(G.Disabled, r).name() == mark_qt.DISABLED and pal.color(G.Active, r) != pal.color(G.Disabled, r)
                  for r in (R.ButtonText, R.Text, R.WindowText)),
              "and greyed out, it looks it: a control that cannot be used is grey, in the menus too (the palette had "
              "given every state the same colours)", pal.color(G.Disabled, R.ButtonText).name())
        speaker.available = lambda: None
        w.prefs_page.close()
        w.do("preferences")
        d = w.prefs_page
        check(not d.sound_device.isEnabled() and not d.sound_test.isEnabled() and "ffplay" in d.sound_said.text(),
              "without ffplay there is nothing to choose, and the page says what plays the sound and where it comes from")
        d.close()
        w.close()
    finally:
        speaker.outputs, speaker.try_output, speaker.available, speaker.Speaker, gpu.found, gpu.installed = keep
        for k, v in kept_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        gpu.forget()
        for k, v in kept.items():
            if v is None:
                mark_qt.settings().remove(k)
            else:
                mark_qt.settings().setValue(k, v)


def drive_the_add_on(td):
    """Edit -> Preferences, the graphics card's "Install the add-on" (IDEAS.md G5, 2026-11-13): where an NVIDIA card is
    found and CuPy is not, a person with no terminal installs it from the page. pip runs in a thread behind a wait's
    card at the top of the right column, with a bar that counts the download and the oval of the command that does the
    same; the window stays open and usable, and the card computes from the next step without the window being opened
    again. A failure is said on the page in plain words, with what pip said and the command to type by hand. Nothing
    pops up. pip is stood in for (test_gpu's stand-in): nothing is installed, and the network is not used."""
    print("\nfinder: the add-on for graphics cards, installed from Preferences")
    import re
    from PySide6 import QtWidgets
    from mcdonald import addon, gpu, mark_qt, speaker
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_gpu import pip_stand_in
    home = Path(td) / "addon"
    home.mkdir()
    keep = gpu.found, gpu.installed, gpu.cuda, addon.PIP, addon.room, speaker.outputs
    kept = mark_qt.settings().value("gpu")
    kept_env = {k: os.environ.pop(k, None) for k in (gpu.GPU_VAR, mark_qt.GPU_FROM_OUTSIDE)}
    name, seen = "Test Graphics One", dict(driver=(13, 5), cards=[(12, 0)])
    items = lambda box: [box.itemText(i) for i in range(box.count())]
    dialogs = lambda: [x for x in QtWidgets.QApplication.topLevelWidgets() if isinstance(x, QtWidgets.QDialog) and x.isVisible()]

    def preferences(window):
        window.do("preferences")
        QtTest_wait(lambda: window._cards is not None and window.prefs_page.gpu.itemText(0) == name, 10)
        return window.prefs_page
    try:
        mark_qt.settings().remove("gpu")
        gpu.found = lambda: [dict(name=name, vendor="10de", compute=True, cuda=True),
                             dict(name="Test Graphics Two", vendor="8086", compute=True, cuda=False)]
        gpu.installed = lambda: (home / "installed").exists()
        gpu.cuda = lambda: dict(seen)
        addon.room = lambda extra, **k: ""
        speaker.outputs = lambda program=None: []
        addon.PIP = pip_stand_in(home, "offline")
        offer_words = mark_qt.GPU_INSTALL.format(card=name, gb=addon.download_mb("gpu-cuda13") / 1000, disk=addon.DISK_MB["gpu-cuda13"] / 1000)
        w = mark_qt.QtMarker(cases=tempfile.gettempdir())
        w.show()
        d = preferences(w)
        check(not d.gpu.isEnabled() and not d.gpu_install.isHidden() and d.gpu_install.isEnabled()
              and d.gpu_install.text() == "Install the add-on" and d.gpu_said.text() == offer_words
              and ("1.3 GB" if sys.platform == "win32" else "1.4 GB") in offer_words   # Windows's wheels are smaller (addon.download_mb)
              and "terminal" not in offer_words and "pip" not in offer_words,
              "a card mcDonald could use, with the add-on for it not installed: named, greyed out, with a button that installs "
              "it and a line that says how much it downloads; no command to type", d.gpu_said.text()[:120])

        # no network: said on the page, with pip's own words and the command by hand
        d.gpu_install.click()
        job = w._addon
        card = job.card if job is not None else None
        check(card is not None and w.busy_slot.indexOf(card) >= 0 and not card.isHidden() and card.objectName() == "busy"
              and card.head.text() == mark_qt.ADDON_TITLE and card.command.text() == "setup" and not card.command.isHidden()
              and "setup --install-gpu" in card.command.toolTip() and not card.cancel_button.isHidden(),
              "pressed, the install is a wait's card at the top of the right column: its bar, a Cancel, and the oval of the "
              "command that does the same from a terminal", card.head.text() if card is not None else "no card")
        check(not d.gpu_install.isEnabled() and d.gpu_said.text() == mark_qt.GPU_INSTALLING.format(card=name)
              and not any(b.isHidden() for b in w.home.buttons) and w.home.hint.text() == w.home.HINT and not dialogs(),
              "the page says it is being installed and where its bar is; the window stays usable (the first screen still "
              "invites a video), and nothing pops up", d.gpu_said.text())
        QtTest_wait(lambda: w._addon is None, 20)
        said = d.gpu_said.text()
        check(card.done and card.head.text() == "The add-on was not installed" and card.bar.isHidden() and "internet" in card.label.text()
              and card.cancel_button.text() == "Close" and not card.cancel_button.isHidden() and card.cancel_button.isEnabled()
              and not too_tall(w),
              "with no network the card says so in plain words, quiet and with no tick, and has a Close", card.label.text())
        check(said.startswith("The add-on was not installed. pip could not reach") and "internet" in said and "What pip" in said
              and "ERROR: No matching distribution found" in said and '-m pip install "cupy-cuda13x[ctk]>=14"' in said
              and "mcdonald[" not in said and d.gpu_install.isEnabled() and not d.gpu_install.isHidden() and not dialogs()
              and bool(d.gpu_said.textInteractionFlags() & mark_qt.Qt.TextInteractionFlag.TextSelectableByMouse),
              "and the page says it too, with what pip said and the command to type by hand (the build for this "
              "computer's driver, never mcdonald itself), which can be copied; the button is there to try again; no pop-up",
              said.replace("\n", " | ")[:200])
        w.end_waits()
        stayed = w.busy_slot.indexOf(card) >= 0
        card.cancel_button.click()
        QtTest_wait(lambda: w.busy_slot.count() == 0, 5)
        check(stayed and w.busy_slot.count() == 0 and not w.dock.isVisible(),
              "its card is no part of opening a video, so it stays when those go; Close puts it away")

        # Cancel while it downloads: pip is stopped, nothing is installed
        addon.PIP = pip_stand_in(home, "slow")
        d.gpu_install.click()
        card = w._addon.card
        QtTest_wait(lambda: card.bar.value() > 0, 20)
        counting = (card.bar.value(), card.bar.maximum(), card.bar.format(), card.label.text())
        w.end_waits()                                 # as a video opened meanwhile would
        check(counting == (75, addon.download_mb("gpu-cuda13"), "%v of %m MB", mark_qt.ADDON_WORDS["downloading"].format(card=name, gb=addon.download_mb("gpu-cuda13") / 1000))
              and w.busy_slot.indexOf(card) >= 0 and not card.done and w._addon is not None,
              "while it downloads, the bar counts megabytes of the add-on's size, and the card says the window can be used "
              "meanwhile; a video opened meanwhile leaves the card where it is", str(counting[:3]))
        card.cancel_button.click()
        QtTest_wait(lambda: w._addon is None, 20)
        check(w._addon is None and w.busy_slot.count() == 0 and not (home / "installed").exists() and d.gpu_said.text() == offer_words
              and d.gpu_install.isEnabled(), "Cancel stops the download: the card goes, nothing is installed, and the page "
              "offers it again", d.gpu_said.text()[:60])

        # installed: the card computes from the next step, the window not opened again
        addon.PIP = pip_stand_in(home, "ok")
        gpu.choose(gpu.STAND_IN)                      # the card that answers once the add-on is in place
        d.gpu_install.click()
        card = w._addon.card
        QtTest_wait(lambda: card.bar.maximum() == 0 or w._addon is None, 20)
        placing = (card.bar.maximum(), card.cancel_button.isEnabled(), card.label.text())
        QtTest_wait(lambda: w._addon is None, 30)
        check(placing[:2] == (0, False) and placing[2] in (mark_qt.ADDON_WORDS["installing"], mark_qt.ADDON_WORDS["trying"].format(card=name, gb=1.35)),
              "once the download is done the add-on is put in place: the bar moves without a count, and Cancel is greyed "
              "out, since half an add-on is worse than none", str(placing))
        args = json.loads((home / "args.json").read_text(encoding="utf-8"))
        check(card.done and card.head.text() == "✓ The add-on is installed" and card.bar.isHidden() and card.command.isHidden()
              and card.label.text() == f"{name} does the slow steps from the next step on, with the same measurement."
              and card.cancel_button.text() == "Close" and not too_tall(w) and args[-1] == "cupy-cuda13x[ctk]>=14",
              "installed, the card has a tick and turns grey, and says the graphics card does the slow steps from the next "
              "step on; pip was given the build for this computer's driver", card.label.text())
        c = gpu.card()
        check(d.gpu.isEnabled() and items(d.gpu) == [name, "None: the CPU only"] and d.gpu_install.isHidden()
              and d.gpu_said.text() == mark_qt.GPU_USED and c is not None and c.name.startswith("stand-in") and not dialogs(),
              "and on the page the choice of card is live at once, the button gone: this window computes on the card "
              "without being opened again", f"{d.gpu_said.text()[:50]}; {c}")
        d.close()
        d = preferences(w)
        check(d.gpu.isEnabled() and d.gpu_install.isHidden() and d.gpu_said.text() == mark_qt.GPU_USED,
              "Preferences opened again offers nothing more to install")
        card.cancel_button.click()
        d.close()
        w.close()

        # the window closed while it downloads: pip is stopped with it
        (home / "installed").unlink()
        gpu.forget()
        addon.PIP = pip_stand_in(home, "slow")
        w = mark_qt.QtMarker(cases=tempfile.gettempdir())
        w.show()
        d = preferences(w)
        d.gpu_install.click()
        job = w._addon
        QtTest_wait(lambda: job.card.bar.value() > 0, 20)
        w.close()
        check(job.stop.is_set() and (job.thread is None or not job.thread.is_alive()) and not (home / "installed").exists(),
              "a window closed while the add-on downloads stops the download with it")

        # a driver too old for the add-on: said, with no button
        seen.update(driver=(11, 4), cards=[(6, 1)])
        w = mark_qt.QtMarker(cases=tempfile.gettempdir())
        w.show()
        d = preferences(w)
        old = d.gpu_said.text()
        check(not d.gpu.isEnabled() and d.gpu_install.isHidden() and "driver" in old and "11.4" in old
              and old == mark_qt.GPU_CANNOT.format(card=name, why=addon.offer(gpu.found())["cannot"]),
              "where the card's driver is too old for the add-on, the page says so and what to do, and offers no button", old)
        d.close()
        w.close()

        # the words, as sciencespeak has them: none of the trade's, and no sentence over 40 words
        words = [offer_words, mark_qt.GPU_INSTALLING.format(card=name), old, mark_qt.GPU_BY_HAND.format(card=name), mark_qt.ADDON_TITLE,
                 *(t.format(card=name, gb=addon.download_mb("gpu-cuda13") / 1000) for t in mark_qt.ADDON_WORDS.values()),
                 mark_qt.ADDON_FAILED.format(why=addon.explain(["Network is unreachable"]), pip="", command="")]
        trade = [(pat, t[:50]) for t in words for pat in TRADE_WORDS if re.search(pat, t, re.I if pat != r"\bDN\b" else 0)]
        longest = max(len(re.findall(r"[A-Za-z0-9][\w'’.-]*", x)) for t in words for x in re.split(r"(?<=[.!?:])\s+", t))
        check(not trade and longest <= 40 and all("mcdonald " not in t.replace("mcdonald setup", "") for t in words),
              "what the page and the card say is in plain words, in sentences of 40 words or fewer, and the program is mcDonald",
              f"{trade[:2]}; the longest sentence {longest} words")
    finally:
        gpu.found, gpu.installed, gpu.cuda, addon.PIP, addon.room, speaker.outputs = keep
        for k, v in kept_env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        gpu.forget()
        if kept is None:
            mark_qt.settings().remove("gpu")
        else:
            mark_qt.settings().setValue("gpu", kept)


def drive_what_is_known(td):
    """What the person knows of the video that its pixels cannot say (Jacob, 2026-10-09: "we need to prompt the
    user to ask if any additional quantities are known (FOV, object of known reference size, range to object,
    etc.)"). Asked on the segment step, folded under the count, with a ruler on the player for the thing of known
    size; remembered for the video and taken by the one press, which asks nothing. Asked again on the report card
    where the report could not give a real speed: the speed is then worked out again and nothing measured again --
    what `mcdonald report CASE --range ...` gives on the same case, to the last digit -- and the card says what
    the speed rests on, with a way to change it."""
    print("\nfinder: what is known of the video")
    import re
    from PySide6 import QtCore, QtTest, QtWidgets
    from PySide6.QtCore import Qt
    from mcdonald import find_qt, known_qt, mark_qt, measure_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_cli import mcdonald as command, planted_video
    home = Path(td) / "what-is-known"
    home.mkdir()
    truth, video = planted_video(home)
    case, frames = home / "case", home / "frames"
    said = []
    keep = mark_qt.complain, find_qt.complain, measure_qt.complain
    mark_qt.complain = find_qt.complain = measure_qt.complain = lambda parent, text: said.append(text)
    for key in ["panel/advanced", f"known/{video.name}"] + [f"known_units/{k}" for k in ("range", "range_max", "ref", "ground", "own",
                                                                                         "height", "visibility")]:
        mark_qt.settings().remove(key)
    plain = lambda text: not any(re.search(pat, text, re.I if pat != r"\bDN\b" else 0) for pat in TRADE_WORDS)

    # the segment step: folded under the count; a thing of known size needs both its lengths, one measured on the player
    w0 = mark_qt.QtMarker(cases=str(home / "cases"))
    w0.show()
    clip = vf.Clip(video, str(frames), extract=False)
    seen = {}
    Open = QtWidgets.QDialogButtonBox.StandardButton.Open

    def fill(d):
        k = d.known
        seen["folded"] = k.isHidden() and d.known_toggle.text() == d.KNOWN and not d.known_toggle.isChecked()
        d.known_toggle.click()
        seen["units"] = tuple(k.units[n].currentText() for n in ("range_m", "ref_m", "ground_speed", "own_ship"))
        k.units["range_m"].setCurrentText("miles")      # as a person who thinks in miles and feet: kept for the next form
        k.units["ref_m"].setCurrentText("feet")
        k.edits["fov"].setText("30")
        k.edits["range_m"].setText("5")
        k.edits["ref_m"].setText("60")
        seen["label"] = d.known_toggle.text()
        seen["words"] = all(plain(x.text()) for x in k.findChildren(QtWidgets.QLabel)) and all(
            plain(x.toolTip()) for x in k.findChildren(QtWidgets.QWidget))
        d.buttons.button(Open).click()
        seen["refused"] = (d._done is None, d.known_said.isVisible(), d.known_said.text())
        QtTest_wait(lambda: d.preview.pixmap() is not None, 10)
        k.ruler.click()
        r = d.preview.drawn()
        seen["yellow"] = [yellow_pixels(d.preview)]
        a, b = r.topLeft() + QtCore.QPoint(40, 50), r.topLeft() + QtCore.QPoint(160, 100)
        QtTest.QTest.mousePress(d.preview, Qt.MouseButton.LeftButton, pos=a)
        QtTest.QTest.mouseMove(d.preview, b)
        QtTest.QTest.mouseRelease(d.preview, Qt.MouseButton.LeftButton, pos=b)
        per = d.preview.pixmap().width() / r.width() * clip.W / d.reel.w
        seen["ruled"] = (float(k.edits["ref_px"].text() or 0), math.hypot(120, 50) * per)
        seen["yellow"].append(yellow_pixels(d.preview))
        # the sea's horizon (Jacob, 2026-10-29): a click on the player, on the frame on the screen, in the video's pixels
        k.horizon_button.click()
        QtTest.QTest.mouseClick(d.preview, Qt.MouseButton.LeftButton, pos=r.topLeft() + QtCore.QPoint(100, 60))
        seen["horizon"] = (k.horizon, d.shown, 100 * per, 60 * per, k.horizon_said.text(), k.horizon_clear.isVisible())
        k.edits["height"].setText("2000")
        seen["still"] = (k.still.text(), k.still.isChecked(), k.still.toolTip(), k.given())   # the camera stood still (KN1): a tick
        k.still.setChecked(True)
        seen["still"] += (k.given(),)
        seen["horizon_values"] = k.values()
        k.still.setChecked(False)
        k.edits["height"].setText("")
        k.horizon_clear.click()
        seen["horizon_cleared"] = (k.horizon, k.horizon_said.isVisible(), k.horizon_button.text())
        QtTest_wait(lambda: False, 0.3)               # the layout, after the form's line has changed
        seen["fits"] = (d.panel.width(), d.panel.minimumSizeHint().width(), w0.ask_area.viewport().width())
        d.buttons.button(Open).click()

    def poll():
        d = w0.chooser
        if d is not None and w0.stack.currentWidget() is d:
            fill(d)
        else:
            QtCore.QTimer.singleShot(60, poll)
    QtCore.QTimer.singleShot(60, poll)
    got = mark_qt.choose_range(clip, w0)
    rem = known_qt.remembered(clip)
    check(seen.get("folded") and seen["units"] == ("kilometers", "meters", "meters a second", "meters a second") and seen["label"].endswith("this video?\n(3 given)")
          and seen["words"], "the segment step asks what else is known, folded under the count until opened, in plain words and "
          "metric units until a person picks the ones they think in (Jacob, 2026-10-22), and says how many are given", f"{seen.get('units')}; {seen.get('label')!r}")
    check(seen["refused"][0] and seen["refused"][1] and "give both" in seen["refused"][2],
          "a thing of known size without its length on the screen is refused under the form, and nothing opens yet",
          seen["refused"][2])
    check(abs(seen["ruled"][0] - seen["ruled"][1]) < 0.15, "its length on the screen is measured on the player, in the video's "
          "own pixels", f"{seen['ruled'][0]:.1f} for {seen['ruled'][1]:.2f}")
    check(max(seen["fits"][:2]) <= seen["fits"][2], "the card stays inside the right column with things given (the question and \"(4 given)\" "
          "on two lines; on one, the line was wider than the column and the card went past its edge)", str(seen["fits"]))
    check(seen["yellow"][1] - seen["yellow"][0] > 100, "and the line measured stays on the player, yellow on a dark edge, with its "
          "length (a tester, 2026-10-26: the teal line \"blended with the background\")", str(seen["yellow"]))
    hp, at, hx, hy, hsaid, hclear = seen["horizon"]
    n, x, y = (float(v) for v in (hp or "0,0,0").split(","))
    hv = seen["horizon_values"]
    check(hp is not None and int(n) == at and abs(x - hx) < 0.15 and abs(y - hy) < 0.15 and hsaid == f"on frame {at}" and hclear
          and hv["height"] == "2000m" and hv["horizon"] == hp and hv["visibility"] is None and hv["band"] is None
          and seen["horizon_cleared"] == (None, False, "Click it on the video"),
          "the sea's horizon is a click on the player, on the frame on the screen, in the video's own pixels; with the camera's "
          "height it is `run`'s --height 2000m --horizon N,X,Y; Clear takes it away", f"{hp} on {at}; {hv['height']}")
    st_text, st_ticked, st_tip, n_before, n_after = seen["still"]
    check(st_text == known_qt.STILL and not st_ticked and tip_breaks(st_tip) is None and n_after == n_before + 1
          and seen["horizon_values"]["still_camera"] is True,
          "the segment step asks whether the camera stood still, as a tick (`run --still-camera`; method section 131): counted "
          "among those given, and read as a yes", f"{st_text!r}; {st_tip!r}")
    check(got == (1, 24) and rem == {"fov": 30.0, "range_m": 5 * 1609.344, "ref_m": 60 * 0.3048, "ref_px": seen["ruled"][0]},
          "and what was given is remembered for the video, in meters", str(rem))
    w0._closing = True
    w0.close()

    # the one press takes it, and asks nothing
    w = mark_qt.open_session(str(video), 1, 24, out=str(case), workdir=str(frames))
    w.show()
    check(w.known_values == rem, "the video opens with what is known of it")
    w.auto_card.button.click()
    done = QtTest_wait(lambda: not w.auto.running(), 600)
    mp, d = w.measure_panel, w.report_card
    data = json.loads((case / "planted_case.json").read_text(encoding="utf-8")) if (case / "planted_case.json").exists() else {}
    st = data.get("stages", {})
    ok = check(done and not said and mp is not None and all(st["ingest"]["fields"]["known"].get(n) == v for n, v in rem.items())
               and st["kinematics"]["fields"]["relative_speed_m_per_s"] is not None
               and "ASSUMED field of view of 30" in st["scale"]["fields"]["k_from"]
               and mp.fields["fov"].text() == "30" and mp.fields["range_m"].text() == "8046.72",
               "the one press takes it, asking nothing: the report has the field of view and the range, and a speed; the "
               "Measure form shows them", "; ".join(said)[:120] or w.auto.why)
    if not ok:
        w._closing = True
        w.close()
        mark_qt.complain, find_qt.complain, measure_qt.complain = keep
        return
    check(d.ask.isVisible() and d.ask_text.text().startswith("Worked out from what you gave: a horizontal field of view of 30 "
                                                             "degrees, a distance to the object of 5 miles, a "
                                                             "reference 60 feet long and")
          and d.ask_button.text() == "Change" and "m/s" in d.headline.text() and plain(d.ask_text.text()),
          "the card says what the speed rests on, in the units given, with a way to change it", d.ask_text.text()[:110])

    # Change: emptied, worked out again -- the card asks
    d.ask_button.click()
    check(d.known.isVisible() and d.known.edits["fov"].text() == "30" and d.known.edits["range_m"].text() == "5"
          and d.known.units["range_m"].currentText() == "miles" and d.known_buttons.isVisible() and d.ask_button.isHidden(),
          "Change opens the same questions in the card, filled with what the report was worked out with")
    d.known.ruler.click()
    check(w.view.ruler and d.known.ruler.text() == "Measure on the video", "and its ruler is the window's, on the video beside it")
    w.stop_ruler()
    for n in ("range_m", "ref_m", "ref_px"):
        d.known.edits[n].setText("")
    d.work_out.click()
    QtTest_wait(lambda: d.known.isHidden(), 60)
    data = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))
    check(d.known.isHidden() and d.label.text() == "Indeterminate, range needed" and d.badge.text() == "↔"
          and d.ask_text.text() == "Its real speed needs the distance, or a reference object of known size."
          and d.ask_button.text() == "Add what you know" and known_qt.remembered(clip) == {"fov": 30.0}
          and "range_m" not in data["stages"]["ingest"]["fields"]["known"] and mp.fields["range_m"].text() == ""
          and plain(d.ask_text.text()),
          "emptied and worked out again: the speed goes, the field of view stays (indeterminate, a range needed), the card asks "
          "for what would give one, and the video's memory and the Measure form follow", d.ask_text.text()[:100])

    # Add what you know: something that cannot be read is said; 3 kilometers is `report --range 3000`, to the last digit
    d.ask_button.click()
    d.known.edits["own_ship"].setText("fast")
    d.work_out.click()
    check(d.known.isVisible() and d.known_said.isVisible() and "is not a speed" in d.known_said.text(),
          "something that cannot be read is said in the card, and nothing is worked out", d.known_said.text())
    d.known.edits["own_ship"].setText("")
    d.known.units["range_m"].setCurrentText("kilometers")
    d.known.edits["range_m"].setText("3")
    other = home / "by-command"
    shutil.copytree(case, other)
    d.work_out.click()
    QtTest_wait(lambda: d.known.isHidden(), 60)
    mine = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))
    rc, out, err = command("report", other / "planted_case.json", "--range", 3000, "--workdir", frames, "--json")
    theirs = json.loads((other / "planted_case.json").read_text(encoding="utf-8")) if rc == 0 else {"stages": {}}
    check(rc == 0 and all(mine["stages"][n]["fields"] == theirs["stages"].get(n, {}).get("fields") for n in ("scale", "kinematics", "ingest")),
          "Work out the speed is `mcdonald report CASE --range 3000` on the same case, to the last digit: 3 kilometers is "
          "3000 meters", f"{mine['stages']['kinematics']['fields']['relative_speed_m_per_s']!r}" if rc == 0 else err[-200:])
    check("m/s" in d.headline.text() and d.label.text() != "No physical conclusion"
          and d.ask_text.text().startswith("Worked out from what you gave: a horizontal field of view of 30 degrees, a distance to "
                                           "the object of 3 kilometers") and known_qt.remembered(clip) == {"fov": 30.0, "range_m": 3000.0},
          "and the card has the speed, and says what it rests on; the video remembers it for the next run", d.headline.text()[:90])

    # a limit where the distance is a value (2026-10-30): in the card, with its own unit; both together refused under the form
    d.ask_button.click()
    d.known.units["range_max_m"].setCurrentText("miles")
    d.known.edits["range_max_m"].setText("2")
    d.work_out.click()
    refused = d.known_said.text()
    check(d.known.isVisible() and "not both" in refused and plain(refused), "the distance and the limit together are refused under the form", refused)
    d.known.edits["range_m"].setText("")
    other = home / "by-command-limit"
    shutil.copytree(case, other)
    d.work_out.click()
    QtTest_wait(lambda: d.known.isHidden(), 60)
    mine = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))
    rc, out, err = command("report", other / "planted_case.json", "--forget", "range", "--range-max", 3218.688, "--workdir", frames, "--json")
    theirs = json.loads((other / "planted_case.json").read_text(encoding="utf-8")) if rc == 0 else {"stages": {}}
    check(rc == 0 and all(mine["stages"][n]["fields"] == theirs["stages"].get(n, {}).get("fields") for n in ("scale", "kinematics", "ingest")),
          "nothing beyond 2 miles is `mcdonald report CASE --range-max 3218.688` on the same case, to the last digit", err[-200:] if rc else "")
    check("at most" in d.headline.text() and d.ask_button.text() == "Change" and "nothing beyond 2 miles" in d.ask_text.text()
          and plain(d.ask_text.text()) and known_qt.remembered(clip).get("range_max_m") == 3218.688 and "range_m" not in known_qt.remembered(clip)
          and mp.fields["range_max_m"].text() == "3218.688",
          "the card gives the most its speed and size can be and says what that rests on; kept for the video, and in the Measure form",
          f"{d.ask_text.text()[:90]}; {mp.fields['range_max_m'].text()}")
    d.ask_button.click()
    check(d.known.edits["range_max_m"].text() == "2" and d.known.units["range_max_m"].currentText() == "miles",
          "Change shows the limit in the unit chosen for it")
    d.known.edits["range_max_m"].setText("")
    d.known.edits["range_m"].setText("3")
    d.work_out.click()
    QtTest_wait(lambda: d.known.isHidden(), 60)
    d.ask_button.click()

    # the sea's horizon and how far one could see (Jacob, 2026-10-29): asked in the card too, the horizon a click on the
    # video beside it; worked out on the track already followed, as `mcdonald report CASE --height ... --horizon ...`
    d.known.horizon_button.click()
    clicking = w.view.ruler
    w.view.measured.emit(QtCore.QPointF(200.0, 150.0), QtCore.QPointF(200.0, 150.0))
    d.known.units["height"].setCurrentText("meters")
    d.known.edits["height"].setText("2000")
    d.known.units["visibility"].setCurrentText("miles")
    d.known.edits["visibility"].setText("12")
    d.known.camera.setCurrentText("heat (mid-wave)")
    point = d.known.horizon
    other = home / "by-command-far"
    shutil.copytree(case, other)
    d.work_out.click()
    QtTest_wait(lambda: d.known.isHidden(), 120)
    mine = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))
    rc, out, err = command("report", other / "planted_case.json", "--height", "2000m", "--horizon", point, "--visibility", "12mi",
                           "--band", "mwir", "--workdir", frames, "--json")
    theirs = json.loads((other / "planted_case.json").read_text(encoding="utf-8")) if rc == 0 else {"stages": {}}
    check(clicking and point == f"{w.n},200.0,150.0" and rc == 0 and {"horizon", "haze", "focus"} <= set(mine["stages"])
          and all(mine["stages"][n]["fields"] == theirs["stages"].get(n, {}).get("fields") for n in ("horizon", "haze", "focus", "ingest"))
          and mine["stages"]["ingest"]["fields"]["known"].get("band") == "mwir" and mp.fields["band"].text() == "mwir"
          and known_qt.remembered(clip).get("height") == "2000m" and known_qt.remembered(clip).get("visibility") == "12mi"
          and mp.fields["height"].text() == "2000m" and mp.fields["horizon"].text() == point,
          "the camera's height, a click on the sea's horizon, how far one could see and what kind of camera, asked in the "
          "card: the horizon, haze and focus steps done on the track already followed, as `mcdonald report CASE --height "
          "2000m --horizon ... --visibility 12mi --band mwir` does them; kept for the video, and in the Measure form",
          f"{point}; {err[-160:] if rc else ''}")
    check("the camera 2000 meters over the sea" in d.ask_text.text() and f"the sea's horizon shown on frame {w.n}" in d.ask_text.text()
          and "one could see 12 miles that day" in d.ask_text.text() and "a heat (mid-wave) camera" in d.ask_text.text()
          and plain(d.ask_text.text()),
          "and the card says them in the units given", d.ask_text.text()[-120:])

    # how much the lens bends (2026-10-30): the one box that goes below 0; counted in the lens's focal length, so it needs the
    # field of view; worked out as `mcdonald report CASE --lens-k1 ...` works it out
    d.ask_button.click()
    d.known.edits["fov"].setText("")
    d.known.edits["lens_k1"].setText("-0.2")
    d.work_out.click()
    check(d.known.isVisible() and "field of view" in d.known_said.text(), "the lens's bend without a field of view is said in the card, and "
          "nothing is worked out", d.known_said.text())
    d.known.edits["fov"].setText("30")
    other = home / "by-command-lens"
    shutil.copytree(case, other)
    d.work_out.click()
    QtTest_wait(lambda: d.known.isHidden(), 120)
    mine = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))
    rc, out, err = command("report", other / "planted_case.json", "--lens-k1", -0.2, "--workdir", frames, "--json")
    theirs = json.loads((other / "planted_case.json").read_text(encoding="utf-8")) if rc == 0 else {"stages": {}}
    check(rc == 0 and all(mine["stages"][n]["fields"] == theirs["stages"].get(n, {}).get("fields") for n in ("scale", "kinematics", "ingest"))
          and mine["stages"]["scale"]["fields"]["lens"]["k1"] == -0.2 and known_qt.remembered(clip).get("lens_k1") == -0.2
          and mp.fields["lens_k1"].text() == "-0.2",
          "the lens's bend, below 0, asked in the card: `mcdonald report CASE --lens-k1 -0.2` to the last digit, kept for the video, "
          "and in the Measure form", err[-160:] if rc else "")
    check("a lens that bends straight lines by -0.2" in d.ask_text.text() and plain(d.ask_text.text()),
          "and the card says it", d.ask_text.text()[-90:])

    # the camera stood still (KN1, method section 131): a tick in the card, refused beside the aircraft's speed, worked out as
    # `mcdonald report CASE --still-camera` works it out; the camera's speed 0 on the card; kept for the video and in the
    # Measure form, whose own tick takes it away again
    d.ask_button.click()
    check(not d.known.still.isChecked() and d.known.still.text() == known_qt.STILL and tip_breaks(d.known.still.toolTip()) is None,
          "the card asks whether the camera stood still, as a tick")
    d.known.still.setChecked(True)
    d.known.edits["own_ship"].setText("180")
    d.work_out.click()
    refused = d.known_said.text()
    check(d.known.isVisible() and "give one of them" in refused and plain(refused),
          "a still camera beside the aircraft's speed is refused under the form", refused)
    d.known.edits["own_ship"].setText("")
    other = home / "by-command-still"
    shutil.copytree(case, other)
    d.work_out.click()
    QtTest_wait(lambda: d.known.isHidden(), 120)
    mine = json.loads((case / "planted_case.json").read_text(encoding="utf-8"))
    rc, out, err = command("report", other / "planted_case.json", "--still-camera", "--workdir", frames, "--json")
    theirs = json.loads((other / "planted_case.json").read_text(encoding="utf-8")) if rc == 0 else {"stages": {}}
    from mcdonald import report_qt
    speed = dict((k, v) for k, v, _ in report_qt.facts(d.case)).get("Camera's speed")
    check(rc == 0 and all(mine["stages"][n]["fields"] == theirs["stages"].get(n, {}).get("fields") for n in ("scale", "kinematics", "ingest"))
          and mine["stages"]["kinematics"]["fields"]["still_camera"]["given"] and known_qt.remembered(clip).get("still_camera") is True
          and mp.fields["still_camera"].isChecked() and speed == "0 m/s",
          "ticked in the card: `mcdonald report CASE --still-camera` to the last digit, the camera's speed 0 on the card, kept for "
          "the video, and ticked in the Measure form", f"{speed!r}; {err[-160:] if rc else ''}")
    check("the camera stood still" in d.ask_text.text() and plain(d.ask_text.text()), "and the card says it", d.ask_text.text()[-90:])
    mp.fields["still_camera"].setChecked(False)
    check("still_camera" not in known_qt.remembered(clip) and "still_camera" not in w.known_values,
          "unticked in the Measure form, it is taken away for the video, as the card and the segment step take it")

    # typed in the Measure form, it is kept for the video too
    mp.fields["fov"].setText("12")
    mp.fields["fov"].editingFinished.emit()
    check(known_qt.remembered(clip).get("fov") == 12.0 and w.known_values.get("fov") == 12.0,
          "and a field of view typed in the Measure form is kept for the video as the segment step and the card keep it")
    w._closing = True
    w.close()
    mark_qt.complain, find_qt.complain, measure_qt.complain = keep
    mark_qt.settings().remove(f"known/{video.name}")


def drive_sound(td):
    """Measure -> The sound of this video (aviation survey Av3): the sound read in a thread behind a wait's card at the
    top of the right column, then a page over the video that leads with one plain sentence -- the aircraft named only
    with its second tone -- then the picture, saved in the results folder, and the measurement's own words folded,
    which are `mcdonald audio`'s to the letter. Read once a video: a second look opens at once. Cancel shows nothing.
    And (Jacob, 2026-10-16) the sound plays with the video, and a video with sound has a "Measure the sound" card in
    the right column; a silent one has neither. ffplay plays it (`speaker`): here a stand-in that writes down what it
    was asked to play, so that this runs where there is no ffplay and no sound card."""
    print("\nfinder: the sound of a video")
    import re
    import wave
    from PySide6 import QtWidgets
    from mcdonald import mark_qt
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_cli import mcdonald as command
    home = Path(td) / "sound"
    home.mkdir()
    rate, rng = 48000, np.random.default_rng(1016)
    t = np.arange(12 * rate) / rate
    x = rng.normal(0, 1, len(t)) + sum(a * np.sin(2 * np.pi * k * 68.0 * t) for k, a in ((1, 0.3), (2, 0.2), (3, 0.12)))
    x += 0.1 * np.sin(2 * np.pi * 8.129 * 68.0 * t)
    for name, y in (("prop", x), ("quiet", np.zeros_like(x))):
        peak = float(np.max(np.abs(y)))
        with wave.open(str(home / f"{name}.wav"), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes(((y / (1.25 * peak) if peak else y) * 32767).astype("<i2").tobytes())
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:d=12",
                        "-i", str(home / f"{name}.wav"), "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        str(home / f"{name}.mp4")], check=True)
    from mcdonald import speaker
    keep = mark_qt.choose_range, speaker.available, speaker.command
    mark_qt.choose_range = lambda clip, parent=None, **_: (1, 300)     # ten seconds: long enough to press things while it plays
    asked = home / "asked.txt"                        # what the stand-in for ffplay was asked to play, each time it starts
    stand_in = ("import sys, time; open(sys.argv[1], 'a', encoding='utf-8').write(' '.join(sys.argv[2:]) + '\\n'); "
                "time.sleep(60)")
    speaker.available = lambda: "ffplay"
    speaker.command = lambda *a, **k: [sys.executable, "-c", stand_in, str(asked), *keep[2](*a, **k)[1:]]

    def told():
        QtTest_wait(lambda: asked.exists() and asked.read_text(encoding="utf-8").strip(), 10)
        lines = asked.read_text(encoding="utf-8").splitlines() if asked.exists() else []
        asked.unlink(missing_ok=True)
        return lines
    plain = lambda text: not any(re.search(pat, text, re.I if pat != r"\bDN\b" else 0) for pat in TRADE_WORDS)
    try:
        w = mark_qt.open_session(str(home / "prop.mp4"), workdir=str(home / "frames"), cases=str(home / "cases"))
        w.resize(1300, 900)
        w.show()
        QtTest_wait(lambda: w.clip is not None, 30)
        check("sound" in w.acts and w.acts["sound"].isEnabled() and w.acts["sound"].text() == "The sound of this video…",
              "Measure -> The sound of this video… is live once a video is open")

        # the sound with the picture, and its card
        QtTest_wait(lambda: w.video_path() in w._sound_of, 30)
        b = w.sound.button
        check(w._sound_of.get(w.video_path()) == "sound" and b.isVisible() and b.isEnabled() and b.isChecked()
              and "plays with the video" in b.toolTip(),
              "a video with sound: a speaker beside the stop button, on", w._sound_of.get(w.video_path()))
        c = w.sound_card
        check(c.isVisible() and c.button.text() == "Measure the sound" and c.line.text().startswith("This video has sound")
              and w.dock.isAncestorOf(c) and not too_tall(w),
              "and a \"Measure the sound\" card in the right column, only as tall as it needs")
        check(mark_qt.DIM_ACCENT in c.styleSheet() and mark_qt.ACCENT not in c.styleSheet() and "#16262a" not in c.styleSheet()
              and c.button.styleSheet() == mark_qt.SECONDARY
              and c.head.text() == "Measure the sound" and not c.done,
              "in colour while the sound is still to be measured (Jacob, 2026-10-17), but quietly: a dim teal frame and an "
              "outlined button, under Measure the object's filled one (2026-10-22)", c.button.styleSheet()[:60])
        fps = float(w.fps)
        w.goto(4)
        w.toggle_play()
        got = told()
        check(len(got) == 1 and f"-ss {3 / fps:.3f} -t {(w.clip.n1 - 3) / fps:.3f}" in got[0] and "atempo" not in got[0]
              and got[0].endswith("prop.mp4") and w.sound.playing(),
              "play: the sound starts at the frame on the screen and stops at the end of the segment, at true speed",
              got[0][:90] if got else "nothing played")
        w.change_speed(-1)
        got = told()
        check(len(got) == 1 and "-af atempo=0.5" in got[0] and w.sound.playing(),
              "slower: the sound starts again from there, slowed with its pitch kept", got[0][:90] if got else "")
        b.click()
        check(not w.sound.playing() and not b.isChecked() and "off" in b.toolTip() and w._playing,
              "the speaker pressed: the sound stops, the video plays on")
        b.click()
        check(len(told()) == 1 and w.sound.playing(), "pressed again: the sound comes back")
        w.toggle_play()
        check(not w.sound.playing(), "stop: the sound stops with the picture")
        w.change_speed(+1)
        check(mark_qt.settings().value("player/sound", type=bool), "the speaker's state is remembered")
        speaker.available = lambda: None
        w.sound._checked(w.video_path(), "sound")
        w.toggle_play()
        check(b.isVisible() and not b.isEnabled() and "ffplay" in b.toolTip() and not w.sound.playing(),
              "without ffplay the speaker is grey, and says what would play the sound", b.toolTip()[:70])
        w.toggle_play()
        speaker.available = lambda: "ffplay"
        w.sound._checked(w.video_path(), "sound")
        w.acts["sound"].trigger()
        card = w._listener.card if w._listener is not None else None
        check(card is not None and w.busy_slot.indexOf(card) >= 0 and card.isVisible() and not too_tall(w)
              and w.stack.currentWidget() is w.split,
              "the sound is read behind a wait's card at the top of the right column, the video still in front",
              card.head.text() if card else "no card")
        QtTest_wait(lambda: w.sound_page is not None and w.stack.currentWidget() is w.sound_page, 60)
        d = w.sound_page
        check(d is not None and d.headline == "The sound names the aircraft: a C-130 with four-bladed propellers, in flight."
              and w.busy_slot.count() == 0,
              "then a page over the video, the aircraft named first, and the card gone", d.headline if d else "no page")
        if d is None:
            return
        text = d.page.toPlainText()
        check(text.lstrip().startswith(d.headline) and "second tone at 8.1" in text and d.picture is not None and d.picture.exists()
              and d.picture.parent.resolve() == Path(w.out).parent.resolve(),
              "the page says why (two tones agree), and shows the picture of the sound, saved in the results folder",
              str(d.picture))
        check(d.page.paper, "the sound's page is on paper, as a report's is: its picture's white is the page's")
        words = [text] + [x.text() for x in d.findChildren(QtWidgets.QAbstractButton)] + [d.head.text()]
        bad = [t_[:60] for t_ in words if not plain(t_)]
        check(not bad, "in plain words", "; ".join(bad))
        rc, out, err = command("audio", home / "prop.mp4", "--json", "--out", home / "by-command")
        theirs = json.loads(out)["results"] if rc == 0 and out.strip() else {}
        check(not d.numbers.isVisible() and d.numbers.parentWidget().objectName() == "technical"
              and d.numbers.toPlainText().endswith(theirs.get("finding", "?")),
              "the measurement's own words are folded under the page, and are `mcdonald audio`'s to the letter",
              theirs.get("finding", err[-200:])[:80])
        d.fold.click()
        check(d.numbers.isVisible(), "and open with a click")
        # `mcdonald audio --flyover` in the window (2026-10-17): the form under the numbers, worked out in a thread
        pf = d.passing
        check(not pf.isVisible() and pf.parentWidget().objectName() == "technical", "a source passing the microphone: folded, "
              "with the measurement's terms")
        d.pass_fold.click()
        pf.go.click()
        check(pf.isVisible() and "lowest and highest" in pf.answer.text(), "asked with nothing given, it says what it needs",
              pf.answer.text()[:70])
        for name, v in (("lo", "50"), ("hi", "95"), ("rest", "68")):
            pf.fields[name].setText(v)
        pf.go.click()
        QtTest_wait(lambda: pf.go.isEnabled() and pf.answer.text() != "Working it out…", 60)
        rc, out, err = command("audio", home / "prop.mp4", "--flyover", "50-95", "--rest", "68", "--json", "--out", home / "by-command")
        theirs = json.loads(out)["results"] if out.strip() else {}
        check(pf.answer.text() == theirs.get("finding") and pf.go.isEnabled(),
              "given the tone's band and its rest frequency, it answers as `mcdonald audio --flyover` does, to the letter",
              pf.answer.text()[:90])
        d.close()
        QtTest_wait(lambda: w.stack.currentWidget() is w.split, 5)
        check(w.sound_page is None and w.stack.currentWidget() is w.split, "back to the video, with the page's own button")
        w.acts["sound"].trigger()
        check(w._listener is None and w.sound_page is not None and w.busy_slot.count() == 0,
              "a second look opens at once: the sound of a video is read once")
        w.sound_page.close()
        check(c.headline.isVisible() and c.headline.text() == d.headline and c.button.text() == "Show what the sound holds"
              and not c.line.isVisible(), "the card then says what was heard, and its button opens the page again",
              c.headline.text()[:80])
        check(c.done and c.head.text() == "✓ Measure the sound" and mark_qt.ACCENT not in c.styleSheet()
              and "#34343a" in c.styleSheet(), "and, measured, it shows a tick and turns grey", c.head.text())
        c.button.click()
        check(w.sound_page is not None and w.stack.currentWidget() is w.sound_page, "which it does")
        w.sound_page.close()

        # the segment chooser plays it too, holding the sound to a picture that waits for late frames
        ch = mark_qt.RangeChooser(vf.Clip(str(home / "prop.mp4"), str(home / "frames-chooser"), extract=False), w)
        w.show_page(ch)
        QtTest_wait(lambda: ch.sound.state is not None, 10)
        check(ch.sound.state == "sound" and ch.sound.button.isVisible() and ch.sound.button.isChecked(),
              "the segment chooser has the speaker too, known at once from the window", str(ch.sound.state))
        ch.play(+1)
        got = told()
        check(len(got) == 1 and " -ss " in got[0] and ch.sound.playing() and abs(ch.sound.drift((ch.on_screen() - 1) / fps)) < 0.2,
              "playing the segment chooser plays the sound, once, from the frame on the screen as the picture moves",
              f"{len(got)} start(s); " + (got[0][:80] if got else "nothing played"))
        ch.sound._started -= 1.0                      # the picture a second behind, as when it waits for late frames
        QtTest_wait(lambda: asked.exists(), 5)
        got = told()
        check(len(got) == 1 and ch.sound.playing() and abs(ch.sound.drift((ch.on_screen() - 1) / fps)) < ch.sound.DRIFT_S,
              "when the picture falls behind, the sound starts again from the frame on the screen", got[0][:80] if got else "")
        ch.pause()
        check(not ch.sound.playing(), "paused, it stops")
        ch.play(-1)
        check(not ch.sound.playing(), "backward, it plays no sound")
        ch.done(0)
        check(not ch.sound.playing(), "and it stops when the chooser closes")
        w.unsaved_answer = lambda: "discard"
        w._closing = True
        w.close()

        w = mark_qt.open_session(str(home / "quiet.mp4"), workdir=str(home / "frames-q"), cases=str(home / "cases"))
        w.show()
        QtTest_wait(lambda: w.clip is not None, 30)
        QtTest_wait(lambda: w.video_path() in w._sound_of, 30)
        w.toggle_play()
        check(w._sound_of.get(w.video_path()) == "silent" and not w.sound.button.isVisible() and not w.sound_card.isVisible()
              and w.sound.speaker is None, "a silent video: no speaker, no sound's card, and nothing played",
              w._sound_of.get(w.video_path()))
        w.toggle_play()
        w.acts["sound"].trigger()
        card = w._listener.card
        card.cancel_button.click()
        QtTest_wait(lambda: False, 3)
        check(w.busy_slot.count() == 0 and w.sound_page is None and w.stack.currentWidget() is w.split,
              "Cancel takes the card away, and nothing opens when the reading ends")
        w.acts["sound"].trigger()
        QtTest_wait(lambda: w.sound_page is not None, 30)
        check(w.sound_page is not None and w.sound_page.headline.startswith("This video's sound is silent")
              and w.sound_page.picture is None, "a silent video's page says so, with no picture",
              w.sound_page.headline if w.sound_page else "no page")
        w._closing = True
        w.close()
    finally:
        mark_qt.choose_range, speaker.available, speaker.command = keep


def drive_redact(td):
    """File -> Redact this video… (Jacob, 2026-12-03; docs/handoff-redact-gui.md): for someone who would otherwise drag a
    black rectangle over a slide. Held here: the card opens in the right column, and the next drag on the video is a box,
    drawn black as the copy will have it, on the colour grid, at any zoom; boxes are listed and can be removed; Redact
    writes a copy of the whole video (not the segment open) where `mcdonald redact` writes it, and the card says first
    that only the boxes changed, then the check's lines, what else the file carries and where the copy is; the black is
    where it was drawn on a phone's video stored on its side; a video it cannot redact says why in the card; Cancel
    leaves nothing, and a copy made before is kept. The sound of the copy is a choice of three (Jacob, 2026-12-04): Full
    sound, as the card starts; Mute; Tone, a steady tone in its place. With Mute or Tone, Redact needs no box."""
    print("\nredacting: black boxes, and a copy that changes nothing else")
    import re
    from PySide6 import QtCore, QtTest, QtWidgets
    from PySide6.QtCore import Qt as _Qt
    from mcdonald import mark_qt
    from mcdonald import redact as R_

    def tags_of(path):
        return R_.probe(path).get("format", {}).get("tags", {}) or {}
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    home = Path(td) / "redact"
    home.mkdir()

    def make(name, *args):
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args), str(home / name)], check=True)
        return home / name

    def luma(path, upright=True):
        """Every frame's brightness plane, as ffmpeg decodes it (4:2:0, its Y values as stored, black 16): turned upright
        unless `upright` is False."""
        info = vf.probe(path)
        W, H = (info["width"], info["height"]) if upright else (info["coded_width"], info["coded_height"])
        out = subprocess.run(["ffmpeg", "-v", "error", *([] if upright else ["-noautorotate"]), "-i", str(path), "-map", "0:v:0",
                              "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], capture_output=True).stdout
        return np.frombuffer(out, np.uint8).reshape(-1, W * H * 3 // 2)[:, :W * H].reshape(-1, H, W)

    def drag(w, a, b):
        """A drag on the video from image point `a` to `b`, through whole screen pixels; the image points they are."""
        view = w.view
        pa, pb = view.to_view(*a).toPoint(), view.to_view(*b).toPoint()
        QtTest.QTest.mousePress(view.viewport(), _Qt.MouseButton.LeftButton, pos=pa)
        QtTest.QTest.mouseMove(view.viewport(), pb)
        QtTest.QTest.mouseRelease(view.viewport(), _Qt.MouseButton.LeftButton, pos=pb)
        return view.to_image(pa), view.to_image(pb)

    def expected(fa, fb, W, H):
        """The box a drag between image points covers, worked out here: every pixel the rectangle touches (pixel x
        covers x - 0.5 to x + 0.5), grown outward to even numbers, the colour grid of 4:2:0."""
        x0, x1 = sorted((fa.x(), fb.x()))
        y0, y1 = sorted((fa.y(), fb.y()))
        x0, y0 = math.floor(x0 + 0.5) // 2 * 2, math.floor(y0 + 0.5) // 2 * 2
        x1, y1 = min(W, -(-math.ceil(x1 + 0.5) // 2) * 2), min(H, -(-math.ceil(y1 + 0.5) // 2) * 2)
        return (x0, y0, x1, y1)

    def finished(card, seconds=60):
        QtTest_wait(lambda: not card.running() and card.busy is None, seconds)

    def opened(path, n0n1, frames):
        mark_qt.choose_range = lambda clip, parent=None, **_: n0n1
        w = mark_qt.open_session(str(path), workdir=str(home / frames), cases=str(home / "cases"))
        w.resize(1300, 900)
        w.show()
        QtTest_wait(lambda: w.clip is not None, 30)
        return w

    def shut(w):
        w._closing = True
        w.close()

    def labels(card):
        return [lab for lab in card.findChildren(QtWidgets.QLabel)]

    def heard(path, ch=1):
        """The sound of `path` as ffmpeg decodes it: one row a moment."""
        out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-f", "f32le",
                              "-c:a", "pcm_f32le", "-"], capture_output=True).stdout
        return np.frombuffer(out, "<f4").reshape(-1, ch)

    plain = lambda text: not any(re.search(pat, text, re.I if pat != r"\bDN\b" else 0) for pat in TRADE_WORDS)
    keep = mark_qt.choose_range, mark_qt.complain
    said = []
    mark_qt.complain = lambda parent, text: said.append(text)
    w = None
    try:
        # 1. a video with sound and a place in its tags, a segment of it open; boxes drawn at two zooms
        video = make("street.mp4", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:duration=2", "-f", "lavfi", "-i",
                     "sine=frequency=440:sample_rate=48000:duration=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                     "-metadata", "location=+40.7128-074.0060/")
        w = opened(video, (1, 24), "frames")
        check("segment-1-24" in str(w.out), "a segment of the video is open, in a folder of its own", str(w.out))
        check(w.acts["redact"].text() == "Redact this video…" and w.acts["redact"].isEnabled(),
              "File -> Redact this video… is there once a video is open")
        w.acts["redact"].trigger()
        card = w.redact_card
        check(card is not None and card.isVisible() and w.dock.isAncestorOf(card) and card.refused is None
              and not card.go.isEnabled() and w.view.boxing is not None and not too_tall(w),
              "it opens a card in the right column, only as tall as it needs; Redact waits for a box, and the next drag is one")
        check(mark_qt.ACCENT in card.styleSheet() and card.head.text() == "Redact this video",
              "the card is teal while there is something to do")
        intro = card.intro.text()
        check(card.intro.isVisible() and intro.count(". ") == 0 and intro.endswith(".") and len(intro.split()) <= 20,
              "under its heading, one sentence of grey text, as the other cards have (Jacob, 2026-12-03)", intro)
        cur = w.view.cursor()
        check(cur.shape() == _Qt.CursorShape.BitmapCursor and cur.hotSpot() == QtCore.QPoint(11, 11)
              and not cur.pixmap().isNull(), "while a box is to be drawn the pointer is a cross with a small black box at "
              "its corner, its hot spot the cross's centre (Jacob, 2026-12-03: not the diagonal double arrow)",
              f"{cur.shape()}, hot spot {cur.hotSpot()}")
        marks = w.ms.count()
        w.view.fit()
        fa, fb = drag(w, (40.3, 30.2), (99.6, 70.8))
        want = expected(fa, fb, 320, 240)
        check(card.boxes == [want] and w.ms.count() == marks and w.view.boxing is None,
              "a drag is a box, not a mark: every pixel the drag touches, grown to the colour grid (2 pixels)",
              f"{card.boxes} for {want}")
        item = card.items[0] if card.items else None
        r = item.rect() if item else None
        check(item is not None and item.scene() is w.view.scene() and item.brush().color().black() == 255
              and (r.x() + 0.5, r.y() + 0.5, r.right() + 0.5, r.bottom() + 0.5) == tuple(float(v) for v in want),
              "the box is drawn filled black on the video, over the very pixels the copy fills", f"{r}")
        w.view.zoom_by(3.0, w.view.viewport().rect().center())
        card.draw_button.click()
        x0v, x1v, y0v, y1v = w.view.visible()
        a2 = (x0v + 0.3 * (x1v - x0v), y0v + 0.3 * (y1v - y0v))
        fa2, fb2 = drag(w, a2, (a2[0] + 9.2, a2[1] + 5.1))
        want2 = expected(fa2, fb2, 320, 240)
        check(len(card.boxes) == 2 and card.boxes[1] == want2,
              "zoomed in three times, a drag is the box under it, to the pixel", f"{card.boxes[1:]} for {want2}")
        card.draw_button.click()
        QtTest.QTest.mouseClick(w.view.viewport(), _Qt.MouseButton.LeftButton, pos=w.view.to_view(150, 150).toPoint())
        check(len(card.boxes) == 2 and w.ms.count() == marks and w.view.boxing is not None
              and w.view.cursor().shape() == _Qt.CursorShape.BitmapCursor,
              "a click is not a box, nor a mark while a box is being drawn; the drawing and its pointer stay")
        w.stop_boxing()
        check(w.view.cursor().shape() == _Qt.CursorShape.CrossCursor, "the pointer is the marking cross again once no box "
              "is being drawn")
        rows = [lab.text() for lab in labels(card) if lab.text().startswith("Box ")]
        check(rows == [f"Box 1: {want[2] - want[0]} × {want[3] - want[1]} pixels, its top left corner at ({want[0]}, {want[1]})",
                       f"Box 2: {want2[2] - want2[0]} × {want2[3] - want2[1]} pixels, its top left corner at ({want2[0]}, {want2[1]})"],
              "the boxes are listed in the card", "; ".join(rows))
        card.remove(1)
        check(card.boxes == [want] and len(card.items) == 1 and card.go.isEnabled(), "and one is taken away with its button")
        w.view.fit()

        # 2. above Redact: what else the file carries, each with a tick that leaves it out (a place starts ticked); a box
        # for what was redacted; a tick for a smaller copy to watch (Jacob, 2026-12-03, for SI 2 of the audio paper)
        rows = [lab.text() for lab in labels(card) if lab.isVisible()]
        check(card.also.isVisible() and len(card.ticks) == 1 and card.ticks[0].isChecked()
              and any(t.startswith("a place in its tags") and "40.7128" in t for t in rows),
              "above Redact, what else the file carries is listed with a tick that leaves it out; a place starts ticked",
              "; ".join(t[:60] for t in rows if "place" in t))
        check(card.note.isVisible() and card.note.placeholderText() and card.viewing.isChecked()
              and card.note_label.text() == "Describe what was redacted, for the note released with the copy:",
              "a box for what was redacted, asked for as SI 2's step does, and a tick for a copy to watch, ticked",
              card.note_label.text())
        sb = card.sound_buttons
        check(card.sound_row.isVisible() and card.sound_label.isVisible() and card.sound_label.text() == "Sound in the copy:"
              and [b.text() for b in sb.values()] == ["Full sound", "Mute", "Tone"] and sb["keep"].isChecked()
              and all(b.isEnabled() and b.toolTip() and tip_breaks(b.toolTip()) is None for b in sb.values())
              and card.sound() == "keep",
              "the sound of the copy is a choice of three -- Full sound, Mute, Tone -- and the card starts at Full sound, "
              "which copies it as it is (Jacob, 2026-12-04)", ", ".join(b.text() for b in sb.values() if b.isChecked()))
        said_note = "Box 1 hides the corner of the test picture."
        card.note.setPlainText(said_note)

        # 3. Redact: the whole video, where the command line writes it
        card.go.click()
        busy = card.busy
        check(busy is not None and w.busy_slot.indexOf(busy) >= 0 and busy.command.text() == "redact",
              "Redact runs behind a wait's card at the top of the column, its oval naming the command `redact`")
        finished(card)
        folder = home / "cases" / "street"
        copy, record = folder / "street_redacted.mp4", folder / "street_redaction.json"
        view, note = folder / "street_redacted_viewing_copy.mp4", folder / "street_redaction_note.txt"
        lines = card.lines()
        check(bool(lines) and lines[0].startswith("✓ Redaction successful."),
              "what was concluded comes first: only the boxes changed", lines[0] if lines else "nothing said")
        check("Frames: all 60 kept, each at its own time." in lines and any(
              ln.startswith("Picture: outside the boxes, every pixel of every frame is the original's; inside them, 100.0%")
              for ln in lines) and any(ln.startswith("Sound (stream 1): every coded frame is the original's") for ln in lines),
              "then the check: every frame of the whole video (60, not the 24 open) at its time, every pixel outside the box, "
              "the sound bit for bit", "; ".join(lines[1:4]))
        check("Left out, as ticked: a place in its tags" in (lines[0] if lines else "")
              and not any(R_._is_place(k) for k in (tags_of(copy) if copy.exists() else {"location": 1})),
              "the place ticked is left out of the copy, and the conclusion says so first", lines[0][-90:] if lines else "")
        vinfo = R_.main_video(R_.probe(view)) if view.exists() else {}
        check(view.exists() and vinfo.get("codec_name") == "h264" and view.stat().st_size < copy.stat().st_size
              and any(view.name in ln for ln in lines),
              "a smaller copy for viewing is written beside it, and said", view.name)
        ntext = note.read_text() if note.exists() else ""
        check(said_note in ntext and "Redaction successful." in ntext and "40.7128" not in ntext and str(home) not in ntext
              and any(note.name in ln for ln in lines),
              "the note to release with it holds what was redacted in the person's words, and no folder or place",
              note.name)
        check(copy.exists() and record.exists() and not list(folder.glob("*redacting*")) and not list(folder.glob("*.part*"))
              and any(f"{copy.name} (" in ln and str(folder) in ln for ln in lines),
              "the copy and its record are in the video's own folder, not the segment's, under the command line's names, "
              "and the card says where and how big", str(folder))
        rec = json.loads(record.read_text()) if record.exists() else {}
        check(rec.get("output") == copy.name and rec.get("boxes") == [dict(x=want[0], y=want[1], w=want[2] - want[0],
              h=want[3] - want[1], frames=None)] and rec.get("check", {}).get("copy") == copy.name
              and rec.get("note") == said_note and "40.7128" not in record.read_text() and str(home) not in record.read_text(),
              "the record names the copy (by name alone) and the box, as `mcdonald redact` writes it, with the note and no "
              "place or folder", str(rec.get("boxes")))
        a, b = luma(video), luma(copy)
        x0, y0, x1, y1 = want
        out = np.ones(a.shape[1:], bool)
        out[y0:y1, x0:x1] = False
        check(a.shape == b.shape and (b[:, y0:y1, x0:x1] == 16).all() and (a[:, out] == b[:, out]).all(),
              "decoded again here: black inside the box in every frame, every other pixel the original's", f"{b.shape}")
        check(card.head.text() == "✓ Redact this video" and mark_qt.ACCENT not in card.styleSheet() and card.show_it.isVisible(),
              "then the card is done: a tick, grey, and a button that shows the copy in its folder")
        tech = [lab for lab in labels(card) if lab.objectName() == "technical"]
        check(bool(tech) and f"--box {want[0]},{want[1]},{want[2] - want[0]},{want[3] - want[1]}" in tech[0].text(),
              "with the same job as a command line, for a terminal", tech[0].text()[:120] if tech else "")
        words = [lab.text() for lab in labels(card) if lab.objectName() != "technical"]
        words += [b.text() for b in card.findChildren(QtWidgets.QPushButton)] + [card.go.toolTip(), card.draw_button.toolTip()]
        words += [card.note.placeholderText(), card.note.toolTip(), card.viewing.toolTip()] + [t.toolTip() for t in card.ticks]
        words += [t for b in card.sound_buttons.values() for t in (b.text(), b.toolTip())]
        check(all(plain(t) for t in words), "in plain words: a video, pixels, frames",
              "; ".join(t[:50] for t in words if not plain(t)))
        shown = [lab.text() for lab in card.result_box.findChildren(QtWidgets.QLabel) if lab.isVisible()]
        check(shown == [lines[0]] and card.more is not None and card.more.isVisible() and not card.more.isChecked()
              and not card.details.isVisible() and card.show_it.isVisible(),
              "only the conclusion shows under the heading; the rest is folded under More, closed (Jacob, 2026-12-03)",
              f"{len(shown)} lines shown")
        QtTest_wait(lambda: False, 0.5)               # laid out again with what it says
        need = card.heightForWidth(card.width())
        check(abs(card.height() - need) <= 1 and not too_tall(w) and card.width() <= w.dock.width(),
              "the card is as tall as what it says, no taller and no shorter, and no wider than the column",
              f"{card.height()} for {need}, {card.width()} in {w.dock.width()}")
        shot = os.environ.get("MCDONALD_REDACT_SHOT")
        if shot:                                      # the card after a redaction, for a person to see
            w.grab().save(shot)
        closed = card.height()
        card.more.click()
        QtTest_wait(lambda: False, 0.5)
        need = card.heightForWidth(card.width())
        check(card.details.isVisible() and all(lab.isVisible() for lab in card.details.findChildren(QtWidgets.QLabel))
              and card.height() > closed and abs(card.height() - need) <= 1 and not too_tall(w),
              "More opens the rest -- the check's lines, what the file carries, where the copy is, the command -- and the "
              "card grows to fit them", f"{closed} -> {card.height()} for {need}")
        if shot:
            w.grab().save(str(Path(shot).with_name(Path(shot).stem + "-open" + Path(shot).suffix)))
        bad = json.loads(json.dumps(rec.get("check", {})))
        bad.setdefault("picture", {})["pixels_changed_outside_boxes"] = 12
        card.said(dict(rec, check=bad), bad, record)
        check(card.lines()[0].startswith("⚠ The copy differs") and card.more.isChecked() and card.details.isVisible(),
              "a copy that differs in more than the boxes says so first, and its lines are open below, where its "
              "sentence sends the reader", card.lines()[0][:60])

        # 4. unticked, the place is kept and said as something to look at; with no copy for viewing, an earlier one goes
        card.ticks[0].setChecked(False)
        card.viewing.setChecked(False)
        check(card.head.text() == "Redact this video" and not card.result_box.isVisible(),
              "a tick changed makes the card one to do again")
        card.go.click()
        finished(card)
        lines = card.lines()
        check(lines and lines[0].startswith("✓ Redaction successful.") and "Left out" not in lines[0]
              and "location" in tags_of(copy) and any("Look at these" in ln for ln in lines)
              and any("a place in its tags" in ln and "40.7128" in ln for ln in lines),
              "not ticked, the place is kept as it was, and said as something to look at before the copy goes out")
        check(not view.exists(), "the viewing copy from before is removed, as it would not match the new copy")
        rec = json.loads(record.read_text()) if record.exists() else {}
        check(rec.get("carried") and all("40.7128" not in c for c in rec["carried"]) and "40.7128" not in record.read_text(),
              "the record names the place kept without its value", str(rec.get("carried")))
        card.ticks[0].setChecked(True)

        # 5. Cancel: nothing left, and the copy made before kept as it was
        before = copy.read_bytes(), record.read_text()
        card.draw_button.click()
        drag(w, (200.0, 150.0), (260.0, 200.0))
        check(card.head.text() == "Redact this video" and mark_qt.ACCENT in card.styleSheet(),
              "a new box makes the card teal again")
        card.go.click()
        card.busy.cancel_button.click()
        finished(card)
        lines = card.lines()
        check(bool(lines) and lines[0].startswith("Stopped. Nothing was written")
              and (copy.read_bytes(), record.read_text()) == before
              and not list(folder.glob("*redacting*")) and not list(folder.glob("*.part*")) and w.busy_slot.count() == 0,
              "Cancel stops it: its card goes, nothing is left, and the copy made before is as it was",
              lines[0] if lines else "")

        # 5b. the sound of the copy (Jacob, 2026-12-04): a tone in its place, or silence; with either, no box is needed
        x = heard(video)
        card.set_sound("tone")
        check(card.sound() == "tone" and sb["tone"].isChecked() and not sb["keep"].isChecked()
              and card.head.text() == "Redact this video" and not card.result_box.isVisible() and card.go.isEnabled(),
              "Tone chosen: the card is one to do again")
        card.go.click()
        doing = card.busy.label.text() if card.busy is not None else ""
        check("A tone takes the place of its sound." in doing and all(not b.isEnabled() for b in sb.values()),
              "the wait says what happens to the sound, and the choice is greyed while it runs", doing[:110])
        finished(card)
        lines = card.lines()
        tech = [lab for lab in labels(card) if lab.objectName() == "technical"]
        rec = json.loads(record.read_text()) if record.exists() else {}
        y = heard(copy)
        hz = R_.tone_line(48000)[1]
        mid = y[4096:-8192]
        check(bool(lines) and lines[0].startswith("✓ Redaction successful.") and "A tone is in place of the sound." in lines[0]
              and any("it holds only the tone (1,008 Hz)" in ln for ln in lines),
              "Redact with Tone: the conclusion says a tone is in place of the sound, and the check that the sound holds "
              "only the tone", lines[0][-70:] if lines else "")
        check(len(y) == len(x) and R_.tone_left(y, hz, 48000, 1024, 0) < 1e-6 and abs(np.abs(mid).max() / R_.TONE_LEVEL - 1) < 0.01
              and R_.tone_left(x, hz, 48000, 1024, 0) > 0.05,
              "decoded again here: the whole sound is one steady tone of 1,008 Hz, a tenth of full scale, with under "
              "-120 dB besides, where the original leaves its own 440 Hz sound",
              f"left {R_.tone_left(y, hz, 48000, 1024, 0):.1e}, peak {np.abs(mid).max():.4f}")
        check(bool(tech) and "--tone all" in tech[0].text() and [m.get("how") for m in rec.get("mutes", [])] == ["tone"]
              and all(b.isEnabled() for b in sb.values()),
              "the same job from a terminal has --tone all, the record says a tone, and the choice can be made again",
              tech[0].text()[-60:] if tech else "")
        QtTest_wait(lambda: False, 0.5)
        if shot:
            w.grab().save(str(Path(shot).with_name(Path(shot).stem + "-tone" + Path(shot).suffix)))
        while card.boxes:
            card.remove(0)
        check(not card.boxes and card.go.isEnabled(), "with Tone or Mute chosen, Redact needs no box")
        card.set_sound("mute")
        card.go.click()
        doing = card.busy.label.text() if card.busy is not None else ""
        finished(card)
        lines = card.lines()
        tech = [lab for lab in labels(card) if lab.objectName() == "technical"]
        y = heard(copy)
        check("with its picture as it is. Its sound is made silent." in doing and bool(lines)
              and lines[0].startswith("✓ Redaction successful. Every pixel is original.") and "The sound is silent." in lines[0]
              and len(y) == len(x) and not y.any() and R_.packet_hashes(video, 0) == R_.packet_hashes(copy, 0),
              "Mute with no box: the copy's sound decodes to zeros throughout, its picture's coded frames are the "
              "original's, and the conclusion says both", lines[0][:110] if lines else "")
        check(bool(tech) and "--mute all" in tech[0].text() and "--box" not in tech[0].text() and "--tone" not in tech[0].text(),
              "and its command line has --mute all and no box", tech[0].text()[-60:] if tech else "")
        need = card.heightForWidth(card.width())
        QtTest_wait(lambda: False, 0.5)
        check(abs(card.height() - card.heightForWidth(card.width())) <= 1 and not too_tall(w),
              "the card is still as tall as what it says", f"{card.height()} for {card.heightForWidth(card.width())}")
        card.set_sound("keep")
        check(card.sound() == "keep" and not card.go.isEnabled() and card.head.text() == "Redact this video",
              "Full sound again, and no box: there is nothing to redact, and Redact waits")
        shut(w)
        w = None

        # 6. a phone's video, stored on its side: the black lands where the box was drawn
        coded = make("coded.mp4", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=1", "-pix_fmt", "yuv420p")
        try:
            tall = make("tall.mov", "-display_rotation", "90", "-i", coded, "-c", "copy")
        except subprocess.CalledProcessError:
            tall = None
        if tall is None or not vf.probe(tall).get("rotation"):
            print("  SKIP  this ffmpeg writes no display rotation (6.0 and newer do)")
        else:
            w = opened(tall, (1, 30), "frames_tall")
            w.acts["redact"].trigger()
            card = w.redact_card
            fa, fb = drag(w, (20.0, 200.0), (80.0, 260.0))   # below where the stored frame, 180 tall, ends
            want = expected(fa, fb, 180, 320)
            card.go.click()
            finished(card)
            copy = home / "cases" / "tall" / "tall_redacted.mov"
            a = luma(tall)
            up = luma(copy) if copy.exists() else None
            stored = luma(copy, upright=False) if copy.exists() else None
            x0, y0, x1, y1 = want
            out = np.ones(a.shape[1:], bool)
            out[y0:y1, x0:x1] = False
            ok = (up is not None and up.shape == a.shape and (up[:, y0:y1, x0:x1] == 16).all() and (up[:, out] == a[:, out]).all()
                  and stored.shape[1:] == (180, 320))
            check(card.boxes == [want] and ok and card.lines()[0].startswith("✓ Redaction successful."),
                  "a phone's video stored on its side: the copy, turned upright as it plays, is black where the box was "
                  "drawn and nowhere else, and keeps its turn", f"box {want}, copy {None if up is None else up.shape}")
            shut(w)
            w = None

        # 5. videos it cannot redact say why, in the card
        grey = make("grey_gap.mkv", "-f", "lavfi", "-i", "testsrc2=size=160x128:rate=30:duration=1", "-vf",
                    r"select=lt(n\,10)+gt(n\,10),format=gray", "-fps_mode", "passthrough", "-c:v", "ffv1")
        w = opened(grey, (1, 20), "frames_grey")
        w.acts["redact"].trigger()
        card = w.redact_card
        drag(w, (10.0, 10.0), (40.0, 40.0))
        card.go.click()
        finished(card)
        lines = card.lines()
        check(bool(lines) and lines[0].startswith("It could not be redacted:") and "evenly spaced" in lines[0] and not said
              and not list((home / "cases" / "grey_gap").glob("*redact*")),
              "a grey video with a missing frame is refused: the sentence is in the card, and nothing is written",
              lines[0][:90] if lines else "")
        check(not card.sound_row.isVisible() and not card.sound_label.isVisible() and card.sound() == "keep",
              "a video with no sound has no choice of sound on its card")
        shut(w)
        w = None
        ac3 = make("ac3.mp4", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=1", "-f", "lavfi", "-i",
                   "sine=frequency=440:sample_rate=48000:duration=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "ac3")
        w = opened(ac3, (1, 20), "frames_ac3")
        w.acts["redact"].trigger()
        card = w.redact_card
        sb = card.sound_buttons
        tips = [sb["mute"].toolTip(), sb["tone"].toolTip()]
        check(card.refused is None and card.sound_row.isVisible() and sb["keep"].isChecked() and sb["keep"].isEnabled()
              and not sb["mute"].isEnabled() and not sb["tone"].isEnabled() and card.sound() == "keep" and not card.go.isEnabled()
              and all(t.startswith("not here, since its sound is stored as ac3") and tip_breaks(t) is None and plain(t) for t in tips),
              "a sound that cannot be changed where it lies (here AC-3): Mute and Tone are greyed, each saying why when "
              "the pointer rests on it, and Full sound stays", tips[0])
        card.set_sound("tone")
        check(card.sound() == "keep" and sb["keep"].isChecked(), "and a greyed choice cannot be made")
        shut(w)
        w = None
        two = make("two.mkv", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=30:duration=1", "-f", "lavfi", "-i",
                   "testsrc=size=160x120:rate=30:duration=1", "-map", "0", "-map", "1", "-c:v", "libx264")
        w = opened(two, (1, 20), "frames_two")
        w.acts["redact"].trigger()
        card = w.redact_card
        check(bool(card.refused) and "second picture" in card.refused and card.refusal.isVisible() and not card.go.isEnabled()
              and not card.draw_button.isEnabled() and w.view.boxing is None,
              "a video with a second picture says at once why it cannot be redacted here, and nothing can be pressed",
              card.refusal.text()[:90])
        shut(w)
        w = None
    finally:
        mark_qt.choose_range, mark_qt.complain = keep
        if w is not None:
            shut(w)


def drive_record(td):
    """File -> Record a video or sound… (capture's CP2; Jacob, 2026-12-02/03): `mcdonald capture` in the window, for
    someone who has no terminal. A page over the start page with one card, no video open: the cameras and microphones
    looked for in a thread (here a stand-in list, so that no real device is touched), ffmpeg's test pattern and tone to
    record; one button, Record, which becomes Stop; while it records the time, the frames, the sound's level beside the
    `capture` oval, and what the camera sees; no way off the page until it stops; then what was recorded, conclusion
    first, and the next step -- the recording opened as a video, or its sound measured. A recording that fails says
    why, a cut-off one has its file made, and the window closing mid-recording stops it and makes its file.
    MCDONALD_RECORD_SHOT=DIR saves pictures of the card."""
    print("\nfinder: recording a camera and a microphone (File -> Record a video or sound…)")
    import re
    from PySide6 import QtGui, QtTest, QtWidgets
    from mcdonald import capture, capture_qt, mark_qt, storage
    from mcdonald.capture import Source
    if shutil.which("ffmpeg") is None:
        print("  SKIP  ffmpeg is not installed")
        return
    home = Path(td) / "record"
    folder = home / "recordings"
    shots = os.environ.get("MCDONALD_RECORD_SHOT")
    plain = lambda text: not any(re.search(pat, text, re.I if pat != r"\bDN\b" else 0) for pat in TRADE_WORDS)
    cam = Source("video", "v4l2", "/dev/video9", "A USB camera", False, False,
                 {"mjpeg": (True, ["640x480", "1920x1080"]), "yuyv422": (False, ["640x480"])})
    # never recorded, any of them: PipeWire's PulseAudio takes any name and records the default microphone instead
    # (found 2026-12-03), so the one that is recorded, to fail, is a camera whose path cannot be there
    mic = Source("audio", "pulse", "in.nothing", "A USB microphone", True, False, None)
    other = Source("audio", "pulse", "in.other", "The laptop's microphone", False, False, None)
    plays = Source("audio", "pulse", "out.monitor", "Speakers", False, True, None)
    gone = Source("video", "v4l2", str(Path(td) / "no-such-camera"), "A camera unplugged", False, False, {})
    keep = capture.sources, mark_qt.choose_range
    capture.sources = lambda: [cam, gone, other, mic, plays]
    mark_qt.choose_range = lambda clip, parent=None, **_: (1, 30)
    s = mark_qt.settings()
    for k in ("record/video", "record/audio", "record/platform", "record/size", "record/rate"):
        s.remove(k)
    s.setValue("record/folder", str(folder))

    def shot(w, name):
        if shots:
            QtTest_wait(lambda: False, 0.4)
            Path(shots).mkdir(parents=True, exist_ok=True)
            w.grab().save(str(Path(shots) / f"{name}.png"))

    def choose(combo, data):
        """`data` chosen, or the drive ends here: a stand-in microphone left chosen would record the real one."""
        i = next((i for i in range(combo.count()) if combo.itemData(i) is data), -1)
        if i < 0:
            raise AssertionError(f"{getattr(data, 'label', data)} is not in the list")
        combo.setCurrentIndex(i)

    def card_fits(card):
        need = card.heightForWidth(card.width())
        need = max(need if need >= 0 else card.sizeHint().height(), card.minimumHeight())
        return card.height() <= need + 1, f"{card.height()} for {need}"

    w = None
    try:
        rows = [a for a in mark_qt.actions.ACTIONS if a.menu == "File"]
        ids = [a.id for a in rows]
        row = mark_qt.ROWS["record"]
        check(ids.index("record") == ids.index("open_share") + 1 and row.text == "Record a video or sound…" and not row.keys
              and "record" in mark_qt.ANYTIME, "File -> Record a video or sound…, right after Open a shared file…, no key, "
              "and live with no video open", f"after {ids[ids.index('record') - 1]}")
        w = mark_qt.QtMarker(cases=str(home / "cases"), workdir=str(home / "frames"))
        w.resize(1400, 900)
        w.show()
        QtTest_wait(lambda: False, 0.3)
        b = w.home.record_button
        check(b.isVisible() and b.text() == "Record…" and b.styleSheet() == mark_qt.QUIET and b in w.home.buttons
              and w.acts["record"].isEnabled(), "the start page: a quiet Record… beside the open buttons; the menu's row is live")

        def cut(win):
            return [x.text() for x in win.home.buttons if x.width() < x.sizeHint().width()]
        here = cut(w)
        app = QtWidgets.QApplication.instance()
        font = app.font()
        f = QtGui.QFont(font)
        f.setPointSizeF(font.pointSizeF() * 1.4)
        app.setFont(f)                                  # a font is the window's from its making: a bigger one, a new window
        try:
            w2 = mark_qt.QtMarker(cases=str(home / "cases"), workdir=str(home / "frames"))
            w2.resize(1400, 900)
            w2.show()
            QtTest_wait(lambda: False, 0.3)
            big, wide = cut(w2), w2.home.column.width()
            w2._closing = True
            w2.close()
            w2.deleteLater()
        finally:
            app.setFont(font)
        check(not here and not big and wide > w.home.WIDTH,
              "the four open buttons are cut neither in the window's font nor in one 1.4 times as big: the column widens "
              "to fit them when it must (Jacob, 2026-12-03: \"Open by catalog name\" cut once Record… came)",
              f"cut {here} and, bigger, {big} in {wide}")
        check(capture_qt.folder_default() == storage.home() / "recordings",
              "recordings go to a folder named recordings in the storage folder, until another is chosen")
        b.click()
        page = w.record_page
        card = page.card if page is not None else None
        check(page is not None and w.stack.currentWidget() is page and page.head.text() == capture_qt.TITLE
              and page.back.text() == "← Back", "it opens a page over the start page, its way back saying where it goes")
        if card is None:
            return
        QtTest_wait(lambda: card.found is not None, 20)
        cams = [card.camera.itemText(i) for i in range(card.camera.count())]
        mics = [card.microphone.itemText(i) for i in range(card.microphone.count())]
        check(cams == ["No camera", "A USB camera", "A camera unplugged", "ffmpeg's test pattern, with no camera"]
              and mics == ["No microphone", "The laptop's microphone", "A USB microphone (the default)",
                           "What this computer plays: Speakers", "ffmpeg's test tone, with no microphone"],
              "the cameras and microphones found, looked for in a thread: the microphones first, then what the computer "
              "plays, then ffmpeg's own test pattern and tone", f"{cams} {mics}")
        check(card.camera.currentData() is cam and card.microphone.currentData() is mic and card.go.isEnabled()
              and card.status.text() == "Found 2 cameras and 2 microphones on this computer.",
              "first time: the first camera and the system's own microphone, and Record ready", card.status.text())
        sizes = [card.size.itemData(i) for i in range(card.size.count())]
        check(card.camera_fold.isVisible() and not card.camera_box.isVisible() and sizes == [None, "640x480", "1920x1080"]
              and card.rate.itemData(0) is None, "its size and rate folded: the camera's own choice, or the sizes it sends "
              "in the format it is recorded in", str(sizes))
        intro = card.intro.text()
        check(card.intro.isVisible() and len(re.findall(r"[.!?](\s|$)", intro)) == 1 and len(intro.split()) <= 20,
              "one grey sentence under the card's heading (Jacob, 2026-12-03)", intro)
        check(mark_qt.ACCENT in card.styleSheet() and card.go.styleSheet() == mark_qt.PRIMARY and card.head.text() == "Record",
              "the card is teal, its one button Record")
        QtTest.QTest.keyClicks(card.note, "qs1 ")
        QtTest_wait(lambda: False, 0.2)
        check(card.note.text() == "qs1 " and w.isVisible() and w.stack.currentWidget() is page and card.camera.currentIndex() == 1,
              "typing a note is typing: the window's one-key commands (q quits, s saves) wait", repr(card.note.text()))
        card.note.setText("a check, seat 23A")
        ok, said = card_fits(card)
        check(ok, "the card only as tall as what it holds", said)
        words = [l.text() for l in card.findChildren(QtWidgets.QLabel) if l.isVisible() and l.objectName() != "technical"]
        check(all(plain(t) for t in words), "in the window's words", "; ".join(t for t in words if not plain(t))[:120])
        shot(w, "record-1-ready")

        # a recording of the test pattern and tone: the meter, the picture, no way off the page
        choose(card.camera, capture.TEST_VIDEO)
        choose(card.microphone, capture.TEST_AUDIO)
        card.place.setCurrentIndex(card.place.findData("aircraft"))
        check(not card.camera_fold.isVisible(), "the test pattern has no size or rate to ask of a camera")
        card.again.click()
        QtTest_wait(lambda: card.again.isEnabled(), 20)
        check(card.camera.currentData() is capture.TEST_VIDEO and card.microphone.currentData() is capture.TEST_AUDIO
              and card.place.currentData() == "aircraft" and card.go.isEnabled(),
              "Look again lists them again and keeps what is chosen")
        naps = []                                     # this computer's timers: how long a 3-ms sleep takes (median)
        for _ in range(40):
            t = time.monotonic()
            time.sleep(0.003)
            naps.append(time.monotonic() - t)
        nap_ms = 1000 * sorted(naps)[len(naps) // 2]
        t0 = time.time()
        card.go.click()
        QtTest_wait(lambda: (card.page.picture.image is not None or not capture_qt.SHOWS_CAMERA) and card.meter.value() > 0
                    and "frames" in card.clock.text(), 20)
        img = card.page.picture.image
        check(card.running() and card.head.text() == "Recording" and card.go.text() == "Stop" and card.oval.isVisible()
              and card.oval.text() == "capture" and card.meter.value() > 0 and card.meter.format().endswith("dB"),
              "Record: the card says it is recording, the sound's level in a bar beside the oval naming `capture`",
              f"{card.clock.text()}; meter {card.meter.format()}")
        if capture_qt.SHOWS_CAMERA:
            check(img is not None and img.width() == 640 and page.view.isVisible() and page.caption.text() == capture_qt.LIVE
                  and f"up to {capture.PREVIEW_RATE} times a second" in capture_qt.LIVE,
                  f"and beside the card, what the camera sees, up to {capture.PREVIEW_RATE} times a second",
                  f"{img.width() if img else None} wide")
            # each new picture shown as it comes (CP8): four a second, each 0.4 s late, until 0.6.1. Where this computer
            # wakes a 3-ms sleep after more than 6 ms (a Mac runner: 13-23 ms), the test pattern gives its frames in bursts
            # and the window's own 15-ms look comes late too: 10.0-12.0 a second there (runs 166, 168). There the bound
            # is twice what 0.6.1's view gave on any computer (method 136, as test_capture's view check)
            least = 10 if nap_ms <= 6 else 8
            shown_at, show = [], card.page.picture.set_image
            card.page.picture.set_image = lambda image: (shown_at.append(time.monotonic()), show(image))[1]
            QtTest_wait(lambda: len(shown_at) >= 30, 6)
            card.page.picture.set_image = show
            rate = (len(shown_at) - 1) / (shown_at[-1] - shown_at[0]) if len(shown_at) > 2 else 0.0
            check(rate >= least, "... a new picture shown at least 10 times a second while the test pattern gives 30; where "
                  "this computer wakes a 3-ms sleep after more than 6 ms (a Mac runner), at least 8 (twice 0.6.1's 4)",
                  f"{len(shown_at)} shown, {rate:.1f} a second; a 3-ms sleep took {nap_ms:.1f} ms, so at least {least}")
        else:
            check(img is None and not page.view.isVisible() and card.plan.preview is None,
                  "on Windows no view of the camera: ffmpeg failing to replace its picture could end the recording")
        check(not page.back.isEnabled() and page.keep and not card.form_box.isVisible() and not card.intro.isVisible(),
              "while it records the choices are put away and the page has no way back")
        closed = page.close()                         # as Esc closes a page, and the window's own `_stop_all`
        QtTest_wait(lambda: False, 0.2)
        check(not closed and w.stack.currentWidget() is page and card.running()
              and card.status.text().startswith("Stop the recording first"),
              "closing it (Esc) does not: it says to stop the recording first", card.status.text())
        w.do("keys")
        QtTest_wait(lambda: False, 0.2)
        keys = w.keys_page
        check(keys is not None and w.stack.currentWidget() is keys and card.running(), "Help -> Keys opens over it, recording on")
        if keys is not None:
            keys.close()
        QtTest_wait(lambda: False, 0.2)
        check(w.stack.currentWidget() is page, "and closing Help comes back to it")
        shot(w, "record-2-recording")
        QtTest_wait(lambda: time.time() - t0 > 3.0, 10)
        card.go.click()
        check(card.go.text() == "Stopping…" and not card.go.isEnabled(), "Stop: the file is made", card.status.text()[:60])
        QtTest_wait(lambda: card.result_box.isVisible(), 60)
        rec = card.rec or {}
        target = card.target
        lines = card.lines()
        check(rec and target is not None and target.exists() and target.parent == folder and target.suffix == ".mkv"
              and capture.record_path(target).exists() and not list(folder.glob("*.part.mkv")),
              "the file and its record in the recordings folder, and nothing else", str(target))
        check(card.head.text() == "✓ Recorded" and "#34343a" in card.styleSheet() and mark_qt.ACCENT not in card.styleSheet()
              and lines and lines[0].startswith("✓ Recorded") and lines[0].endswith("of picture and sound, with nothing to warn of.")
              and not card.details.isVisible(),
              "then a tick and grey, and first what was concluded; the rest folded under More", lines[0] if lines else "")
        notes = rec.get("notes") or {}
        check(notes == {"platform": "aircraft", "note": "a check, seat 23A"} and rec.get("video", {}).get("gaps") == 0
              and rec.get("audio", {}).get("channels_kept") == 1,
              "the record keeps where the microphone was and the note", str(notes))
        tech = [l.text() for l in card.details.findChildren(QtWidgets.QLabel) if l.objectName() == "technical"]
        check(tech and "mcdonald capture --video test --audio test --platform aircraft" in tech[0]
              and f"--save {folder}" in tech[0] and any(l.startswith("Picture: ") for l in lines)
              and any(l.startswith("Saved as " + target.name) for l in lines),
              "under More: the record in sentences, where the file is, and the same from a terminal",
              tech[0].split("\n")[-1][:90] if tech else "")
        check(page.back.isEnabled() and not page.keep and card.next_button.isVisible()
              and card.next_button.text() == "Open the recording" and card.next_button.styleSheet() == mark_qt.SECONDARY,
              "the way back again, and the next step: Open the recording")
        check(s.value("record/video") == capture_qt.TEST and s.value("record/audio") == capture_qt.TEST
              and s.value("record/platform") == "aircraft", "the choices remembered for next time")
        card.more.click()
        shot(w, "record-3-done")
        took = time.time() - t0
        card.next_button.click()
        QtTest_wait(lambda: w.clip is not None, 60)
        check(w.clip is not None and Path(w.video_path()) == target and w.record_page is None and w.clip.n1 == 30,
              "Open the recording: it opens as any video does, its segment asked for", w.video_path() if w.clip else "")

        # sound alone, with a video open: its sound measured, on the window's page of the sound
        w.do("record")
        page = w.record_page
        card = page.card
        QtTest_wait(lambda: card.found is not None, 20)
        check(page.back.text() == "← Back to the video" and card.camera.currentData() is capture.TEST_VIDEO
              and card.place.currentData() == "aircraft", "with a video open it opens over the video, the last choices chosen")
        choose(card.camera, None)
        check(not page.view.isVisible(), "with no camera there is no picture to show")
        room = capture.LOW_SPACE
        capture.LOW_SPACE = 1 << 62                   # any disk is short of this: `record` says so as it starts
        try:
            card.go.click()
            QtTest_wait(lambda: card.meter.value() > 0 and card.warnings.count(), 20)
        finally:
            capture.LOW_SPACE = room
        said = [card.warnings.itemAt(i).widget().text() for i in range(card.warnings.count())]
        check(len(said) == 1 and said[0].startswith("⚠ Only ") and "GB is free where the recording goes" in said[0]
              and not page.view.isVisible(), "a warning shown as it comes, while it records", said[0] if said else "none")
        QtTest_wait(lambda: False, 2.0)
        card.go.click()
        QtTest_wait(lambda: card.rec is not None, 60)
        lines = card.lines()
        check(card.target is not None and card.target.suffix == ".flac" and lines and "of sound, with nothing" in lines[0]
              and card.next_button.text() == "Measure the sound", "sound alone: a FLAC file, and the next step is to "
              "measure its sound", lines[0] if lines else "")
        card.next_button.click()
        check(card.oval.text() == "audio" and card.live_box.isVisible(), "its sound read behind the `audio` oval")
        QtTest_wait(lambda: w.sound_page is not None, 60)
        d = w.sound_page
        check(d is not None and w.stack.currentWidget() is d and d.head.text() == "The sound of this recording"
              and d.passing.video == str(card.target) and d.headline,
              "then the window's page of the sound, for the recording, not the video open", d.headline if d else "no page")
        if d is not None:
            d.close()

        # a recording that cannot be made says why, and leaves nothing
        w.do("record")
        page = w.record_page
        card = page.card
        QtTest_wait(lambda: card.found is not None, 20)
        before = sorted(p.name for p in folder.iterdir())
        choose(card.camera, gone)
        choose(card.microphone, None)
        card.go.click()
        QtTest_wait(lambda: not card.running() and card.result_box.isVisible(), 40)
        lines = card.lines()
        check(lines and lines[0].startswith("Nothing was recorded: ") and card.form_box.isVisible() and card.go.text() == "Record"
              and card.go.isEnabled() and sorted(p.name for p in folder.iterdir()) == before and page.back.isEnabled(),
              "a camera ffmpeg cannot open: the card says nothing was recorded and why, and nothing is left",
              lines[0][:100] if lines else "")
        page.close()

        # a recording cut off before its file was made: its file made here
        part = folder / "capture-20261203-000000Z.part.mkv"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30:d=2",
                        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "2", "-c:v", "libx264", "-pix_fmt",
                        "yuv420p", "-c:a", "flac", str(part)], check=True)
        w.do("record")
        page = w.record_page
        card = page.card
        QtTest_wait(lambda: card.found is not None, 20)
        check(card.cut_box.isVisible() and part.name in card.cut_line.text() and card.cut_button.isEnabled(),
              "a part file in the folder: the card offers to make its file", card.cut_line.text())
        card.cut_button.click()
        QtTest_wait(lambda: card.rec is not None, 60)
        made = folder / "capture-20261203-000000Z.mkv"
        lines = card.lines()
        check(made.exists() and not part.exists() and card.target == made and lines
              and lines[0] == "⚠ Recorded 2.0 s of picture and sound, with 1 warning:" and not card.cut_box.isVisible(),
              "Make its file: as `capture --finish` makes it", lines[0] if lines else "")
        check(len(lines) > 1 and lines[1].startswith("• The sound is silence throughout") and lines[1].endswith(".")
              and "#34343a" in card.styleSheet(), "its warning (the sound silent) under the first line, not folded",
              lines[1] if len(lines) > 1 else "")

        # the window closed mid-recording: the recording stopped and its file made, before it goes
        card.record_again()
        choose(card.camera, None)
        choose(card.microphone, capture.TEST_AUDIO)
        card.go.click()
        QtTest_wait(lambda: card.meter.value() > 0, 20)
        QtTest_wait(lambda: False, 1.5)
        n = len(list(folder.glob("*.flac")))
        thread = card.thread_
        w.unsaved_answer = lambda: "discard"
        w._closing = True
        w.close()
        check(thread is not None and not thread.is_alive() and len(list(folder.glob("*.flac"))) == n + 1
              and not list(folder.glob("*.part.mkv")),
              "the window closed mid-recording: the recording stopped and its file made before the window went")
        w = None
        print(f"  (the first recording and its opening took {took:.0f} s)")
    finally:
        capture.sources, mark_qt.choose_range = keep
        for k in ("record/video", "record/audio", "record/platform", "record/size", "record/rate", "record/folder"):
            s.remove(k)
        if w is not None:
            w._closing = True
            w.close()


# ---------------------------------------------------------------- the harness
def _xvfb():
    """(process, display) for an X server with no screen, or None.

    -displayfd has the server pick a free display itself and write the number
    once it is accepting connections, so there is nothing to race and nothing
    to sleep for -- xvfb-run sleeps three seconds a launch. It is started
    without an auth file, which means any local user could connect to it for
    the few seconds it lives; all they would find is a synthetic clip."""
    if ON_SCREEN or not shutil.which("Xvfb"):
        return None
    r, w = os.pipe()
    # -noreset: by default an X server resets when its last client disconnects, and a client that connects during the
    # reset is refused. The windows' children start together and each briefly opens the display to check it, so one of
    # them could find "Invalid DISPLAY variable" and its whole backend was skipped (Cannon's shared nodes, 2026-11-10).
    x = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", "1600x1200x24", "-nolisten", "tcp", "-noreset"],
                         pass_fds=[w], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.close(w)
    try:
        num = os.read(r, 32).decode().strip() if select.select([r], [], [], 15)[0] else ""
    finally:
        os.close(r)
    if num.isdigit():
        return x, f":{num}"
    x.kill()
    x.wait()
    return None


def _host(xvfb):
    """Where the windows go: (environment, what to call it), or None."""
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    env.pop("MPLBACKEND", None)
    if xvfb:
        # X11 only. Left to themselves Qt and GTK find the Wayland session and
        # open on the desktop anyway, DISPLAY or no DISPLAY
        env.pop("WAYLAND_DISPLAY", None)
        # nor the desktop's cookie file: it is another server's, and with it Qt's xcb could not open on this one, so
        # the whole window went untested and the suite still said ALL PASS (2026-11-10, a job submitted from a shell
        # of the desktop session: 33 checks and 6 skips where there are 769)
        env.pop("XAUTHORITY", None)
        env.update(DISPLAY=xvfb[1], QT_QPA_PLATFORM="xcb", GDK_BACKEND="x11")
        return env, f"Xvfb {xvfb[1]}, off screen"
    if sys.platform in ("win32", "darwin") or env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"):
        return env, "the desktop"
    return None


def _stop(p):
    """The child and anything it started, gently first."""
    if not hasattr(os, "killpg"):
        p.kill()
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
            p.wait(timeout=5)
            return
        except subprocess.TimeoutExpired:
            continue
        except ProcessLookupError:
            return


def _run_child(backend, host, open_within=25, finish_within=180):
    """(exit code, output, hung). Two deadlines, because the two hangs mean
    different things: before the window is up it is the toolkit, after it is us.
    The output is read by a thread of this harness's own, not `communicate`: on
    Windows a `communicate` that times out carries none of what the child has
    printed (CPython's `_communicate` there raises `TimeoutExpired` bare), so
    the window's `UP` line could not be seen at the first deadline and every
    child that outlived it was "hung" (run 18 on 0.2.14, 2026-10-09, the
    PySide6 child ended at 75 s with 416 checks passed)."""
    open_within, finish_within = open_within * PATIENCE, finish_within * PATIENCE
    began = time.monotonic()
    p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--drive", backend],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", env=host[0],
                         start_new_session=True)
    lines = []

    def read():
        for line in p.stdout:
            lines.append(line)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    hung = False
    try:
        p.wait(timeout=open_within)
    except subprocess.TimeoutExpired:
        if UP in "".join(lines):
            try:
                p.wait(timeout=finish_within)
            except subprocess.TimeoutExpired:
                hung = True
        else:
            hung = True
    if hung:
        _stop(p)
    reader.join(15)                   # the pipe closes with the child; a worker it spawned may hold it a moment
    out = "".join(lines)
    if hung:
        out += f"\n(ended by the harness after {time.monotonic() - began:.0f} s)\n"
    return p.returncode, out, hung


def test_tooltips_are_one_short_sentence():
    """Jacob, 2026-11-22: "make sure any of the yellow box "hover over" text is one short sentence at most". The windows
    are held to it as they run (`long_tips`, at every check of the Qt window's drivers). Here, with no window: no
    `setToolTip` in the package is given a string over the rule; every row of `actions.ACTIONS` has a short form within
    it (`actions.tip`), with and without its key; and so have `stages.KNOWN`'s rows (`stages.tip`), the plain form's
    boxes (`known_qt.TIPS`, read from its source: no toolkit here), the report card's rows and badges, and a mark's."""
    print("\ntooltips: one short sentence at most")
    import ast
    import re
    from mcdonald import actions, stages
    check(tip_breaks("") is None and tip_breaks("frames 3, 9, 15") is None and tip_breaks("/a/path with a space/x.mp4") is None
          and tip_breaks("go on one frame (.)") is None and tip_breaks("stop after the step (command line: --each DIR)") is None
          and tip_breaks("a b c d e f g h i j k l m n o") is None and tip_breaks("a b c d e f g h i j k l m n o p") == "16 words"
          and tip_breaks("One sentence. And another.") and tip_breaks("the spot size: how big") and tip_breaks("stop; keep")
          and tip_breaks("one\ntwo") and tip_breaks("<table><tr><td>k</td></tr></table>"),
          f"the rule: {TIP_WORDS} words at most, one sentence, one line, no colon or semicolon chain, no table; a key or an "
          "option in parentheses at the end is not counted; a path, a frame range or nothing is fine")
    root = Path(__file__).resolve().parent.parent / "src" / "mcdonald"
    bad, seen, tables = [], 0, {}

    def whole(arg):
        """The texts an argument gives whole: a string, or the strings on each side of an `if ... else`."""
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            return [arg.value]
        if isinstance(arg, ast.IfExp):
            return whole(arg.body) + whole(arg.orelse)
        return []
    for p in sorted(root.glob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "setToolTip" and node.args:
                seen += 1
                for t in whole(node.args[0]):          # a text given whole (also each side of an if): the rule
                    if tip_breaks(t):
                        bad.append(f"{p.name}:{node.lineno} {tip_breaks(t)}: {t[:60]!r}")
                if not whole(node.args[0]):            # a text built at run time: no piece of it too long, or a line break, or a table
                    for t in [n.value for n in ast.walk(node.args[0]) if isinstance(n, ast.Constant) and isinstance(n.value, str)]:
                        if len(t.split()) > TIP_WORDS or "\n" in t or "<t" in t:
                            bad.append(f"{p.name}:{node.lineno} a piece of {len(t.split())} words: {t[:60]!r}")
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and node.targets[0].id in ("TIPS", "GLOSS", "DRAWN", "HOW_TIPS", "STAGE_WORDS", "PART_WORDS") \
                    and isinstance(node.value, ast.Dict):
                try:
                    tables[f"{p.stem}.{node.targets[0].id}"] = {ast.literal_eval(k): ast.literal_eval(v)
                                                                 for k, v in zip(node.value.keys, node.value.values)}
                except ValueError:                     # not a table of plain strings: not one of these
                    pass
    check(seen > 90 and not bad, "no setToolTip in the package is given a string over the rule", f"{seen} calls; " + "; ".join(bad[:4]))
    rows = {a.id: (actions.tip(a), actions.tip(a, key=True)) for a in actions.ACTIONS}
    wrong = [f"{i}: {tip_breaks(t) or tip_breaks(k)}" for i, (t, k) in rows.items() if not t or tip_breaks(t) or tip_breaks(k)]
    check(len(rows) > 50 and not wrong and set(actions.TIPS) <= set(rows)
          and all(a.help and tip_breaks(a.help) for a in actions.ACTIONS if a.id in actions.TIPS),
          "every row of actions.ACTIONS has a short form for a tooltip, with its key or without; a row has one of its own "
          "only where its help is too long for one", "; ".join(wrong[:4]))
    wrong = [f"{k.name}: {tip_breaks(stages.tip(k))}" for k in stages.KNOWN if tip_breaks(stages.tip(k)) or k.flag not in stages.tip(k)]
    check(not wrong, "every row of stages.KNOWN has one too: what the form calls it, and its option", "; ".join(wrong[:4]))
    want = {"known_qt.TIPS", "report_qt.GLOSS", "report_qt.DRAWN", "mark_qt.HOW_TIPS", "actions.TIPS", "measure_qt.STAGE_WORDS",
            "mark_qt.PART_WORDS"}
    counted = lambda name, v: v + ", 12 of 12" if name.endswith("_WORDS") else v      # a bar's name, as the jewels' tooltip says it
    wrong = [f"{name}[{k!r}]: {tip_breaks(counted(name, v))}" for name, d in tables.items() for k, v in d.items()
             if not v or tip_breaks(counted(name, v))]
    check(want <= set(tables) and not wrong,
          "and so has every entry of the tables tooltips are taken from: the plain form's boxes, the report card's rows and "
          "badges, a mark's record, and the names of the bars the jewels stand for", f"{sorted(tables)}; " + "; ".join(wrong[:4]))


def test_help_is_the_table():
    """`mcdonald mark --help` is where an agent, or a person at a terminal, reads the keys."""
    print("\nmark: --help")
    from mcdonald import actions
    argv, sys.argv = sys.argv, ["mcdonald mark", "--help"]
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            mark.main()
    except SystemExit:
        pass
    finally:
        sys.argv = argv
    text = " ".join(out.getvalue().split())
    missing = [k for k, h, _ in actions.listing("qt") if any(" ".join(t.split()) not in text for t in (k, h))]
    check(not missing, "--help lists every key of both windows, from the table the menus are made from",
          f"{len(actions.listing('qt'))} lines" + (f"; missing {missing[:3]}" if missing else ""))
    check("* the Qt window only" in text, "and says which are the Qt window's alone")


def test_sound_outputs_and_graphics_cards():
    """What Preferences lists (Jacob, 2026-10-19): where the sound can play, and the graphics cards. ffplay plays to the
    output SDL_AUDIO_DEVICE_NAME names, by SDL's own name -- one it does not know is no sound at all, so one it refuses
    is played around, on the system default. The cards leave out what is not a graphics processor. Here with stand-ins
    for ffplay and for the computer's own lists; the real lists are only asked to answer."""
    print("\nPreferences: sound outputs and graphics cards")
    from mcdonald import gpu, speaker
    check(speaker.dedupe(["A", "B", "A", "A"]) == ["A", "B", "A (2)", "A (3)"] and speaker.environment(None) is None
          and speaker.environment("Headphones")[speaker.DEVICE_VAR] == "Headphones",
          "outputs are named as SDL names them (the second of two the same is \"(2)\"), and one is chosen by SDL's variable")
    td = Path(tempfile.mkdtemp(prefix="mcdonald-devices-"))
    log = td / "played.txt"
    # the stand-in for ffplay: writes down the output it was told to play to, and refuses "Gone" as SDL does
    stand_in = ("import os, sys, time; d = os.environ.get('SDL_AUDIO_DEVICE_NAME', ''); "
                "open(sys.argv[1], 'a', encoding='utf-8').write(d + '\\n'); "
                "sys.stderr.write('No more combinations to try, audio open failed\\n') if d == 'Gone' else time.sleep(30)")
    keep = speaker.command, speaker.tone, os.environ.pop(speaker.DEVICE_VAR, None)
    speaker.command = lambda *a, **k: [sys.executable, "-c", stand_in, str(log), *keep[0](*a, **k)[1:]]
    speaker.tone = lambda program=None: [sys.executable, "-c", stand_in.replace("time.sleep(30)", "None"), str(log)]   # a tone ends
    speaker.refused.clear()

    def played(n):
        end = time.monotonic() + 10 * PATIENCE
        while time.monotonic() < end and len(log.read_text(encoding="utf-8").splitlines() if log.exists() else []) < n:
            time.sleep(0.02)
        lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        log.unlink(missing_ok=True)
        return lines
    try:
        sp = speaker.Speaker(td / "v.mp4", device="Headphones")
        sp.play(2.0)
        check(played(1) == ["Headphones"] and sp.on == "Headphones" and sp.playing(), "the sound is played on the output chosen")
        sp.stop()
        sp = speaker.Speaker(td / "v.mp4", device="Gone")
        sp.play(2.0)
        lines = played(2)
        end = time.monotonic() + 5 * PATIENCE
        while time.monotonic() < end and not sp.playing():
            time.sleep(0.02)
        check(lines == ["Gone", ""] and speaker.refused == {"Gone"} and sp.on is None and sp.playing(),
              "one the player will not open (unplugged, or named otherwise) is played around: the sound starts again on the "
              "system default", str(lines))
        sp.play(3.0)
        check(played(1) == [""] and sp.on is None, "and is not tried again this session")
        sp.stop()
        check(speaker.try_output("Gone", program=sys.executable) is False and speaker.try_output("Here", program=sys.executable)
              is True and played(2) == ["Gone", "Here"], "the test tone says whether an output could be played on")
        speaker.refused.add("Here")
        check(speaker.try_output("Here", program=sys.executable) is True and "Here" not in speaker.refused and played(1) == ["Here"],
              "and one that plays now is played on again")
        # a play stopped behind a shim (IDEAS WG4, method 138): Chocolatey's ffplay.exe starts the real ffplay and waits for
        # it, and ending the shim alone left the sound playing to the end of its piece. The stand-in player writes a line
        # every 20 ms while it plays; on Windows the shim starts it as a child, as Chocolatey's does, elsewhere it becomes it
        ticks, shim, player = td / "ticks.txt", td / "shim.py", td / "player.py"
        player.write_text("import sys, time\nend = time.monotonic() + 20\nwith open(sys.argv[1], 'a') as f:\n"
                          "    while time.monotonic() < end:\n        f.write('x\\n'); f.flush(); time.sleep(0.02)\n")
        shim.write_text("import os, subprocess, sys\nif sys.platform == 'win32':\n"
                        "    sys.exit(subprocess.call([sys.executable, *sys.argv[1:]]))\n"
                        "os.execv(sys.executable, [sys.executable, *sys.argv[1:]])\n")
        speaker.command = lambda *a, **k: [sys.executable, str(shim), str(player), str(ticks)]

        def n_ticks():
            return len(ticks.read_text(encoding="utf-8").splitlines()) if ticks.exists() else 0
        sp = speaker.Speaker(td / "v.mp4")
        sp.play(0.0)
        end = time.monotonic() + 20 * PATIENCE
        while time.monotonic() < end and n_ticks() < 5:
            time.sleep(0.01)
        n0, t0 = n_ticks(), time.monotonic()
        sp.stop()
        back = time.monotonic() - t0
        time.sleep(0.1)
        n1 = n_ticks()
        time.sleep(1.0)
        n2 = n_ticks()
        check(n0 >= 5 and back < 3 and not sp.playing() and n2 == n1,
              "a play stopped behind a shim ends at once (on Windows one that starts the player as a child, as Chocolatey's "
              "ffplay.exe does): the stop is back within 3 s, and nothing plays on",
              f"stopped at {n0} lines, back {back:.2f} s later; {n1} lines 0.1 s after, {n2} a second after that")
    finally:
        speaker.command, speaker.tone = keep[:2]
        if keep[2] is not None:
            os.environ[speaker.DEVICE_VAR] = keep[2]
        speaker.refused.clear()
    t0 = time.monotonic()
    real = speaker.outputs()
    check(isinstance(real, list) and all(isinstance(n, str) and n for n in real) and time.monotonic() - t0 < 30,
          "this computer's own list of outputs answers, in SDL's names", f"{real} in {time.monotonic() - t0:.1f} s")

    # the graphics cards, from a PCI tree and an ID list made here, and what Vulkan says (Jacob, 2026-10-19: "the GPU
    # drop-down should only show devices with real GPU features")
    ids = td / "pci.ids"
    ids.write_text("# a comment\n1002  Advanced Micro Devices, Inc. [AMD/ATI]\n\t68f2  Cedar GL [FirePro 2270]\n"
                   "\t\t1028 0126  FirePro 2270\n\t744c  Navi 31 [Radeon RX 7900 XT/7900 XTX]\n"
                   "102b  Matrox Electronics Systems Ltd.\n\t0532  MGA G200eW WPCM450\n"
                   "10de  NVIDIA Corporation\n\t2684  AD102 [GeForce RTX 4090]\n", encoding="utf-8")
    for slot, cls, vendor, device, driver in (
            ("0000:01:00.0", "0x030200", "0x10de", "0x2684", "nvidia"), ("0000:03:00.0", "0x030000", "0x1002", "0x68f2", "radeon"),
            ("0000:04:00.0", "0x030000", "0x1002", "0x744c", "amdgpu"), ("0000:0c:04.0", "0x030000", "0x102b", "0x0532", "mgag200"),
            ("0000:00:1f.3", "0x040300", "0x8086", "0x51c8", "snd_hda_intel"), ("0000:05:00.0", "0x030000", "0x10de", "0x9999", "")):
        dev = td / "pci" / slot.replace(":", "_")     # Windows allows no colon in a name, and gpu.linux only sorts them
        dev.mkdir(parents=True)
        for name, value in (("class", cls), ("vendor", vendor), ("device", device),
                            ("uevent", f"DRIVER={driver}\nPCI_ID={vendor[2:]}:{device[2:]}" if driver else "PCI_ID=x")):
            (dev / name).write_text(value + "\n")
    vk = [dict(vendor="1002", device="744c", name="AMD Radeon RX 7900 XTX (RADV NAVI31)"),
          dict(vendor="13b5", device="0001", name="Mali-G610")]       # a GPU that is not on PCI
    cards = gpu.linux(str(td / "pci"), [str(ids)], ask=lambda: vk, cuda=lambda: False)
    said = [(c["name"], c["compute"]) for c in cards]
    check(said == [("NVIDIA GeForce RTX 4090", False), ("AMD FirePro 2270", False), ("AMD Radeon RX 7900 XT/7900 XTX", True),
                   ("NVIDIA graphics card 10de:9999", False), ("Mali-G610", True)],
          "Linux: the PCI display controllers named as sold from the ID list (not a server's management chip, nor what is "
          "not a display controller), each computing where Vulkan lists it as a GPU; a GPU not on PCI by Vulkan's name",
          str(said))
    cards = gpu.linux(str(td / "pci"), [str(ids)], ask=lambda: vk, cuda=lambda: True)
    check([c["compute"] for c in cards][:3] == [True, False, True],
          "an NVIDIA card on NVIDIA's own driver computes with CUDA's library there, Vulkan or not")
    cards = gpu.linux(str(td / "pci"), [str(ids)], ask=lambda: None, cuda=lambda: False)
    check([(c["name"], c["compute"]) for c in cards] == [("NVIDIA GeForce RTX 4090", False), ("AMD FirePro 2270", False),
                                                          ("AMD Radeon RX 7900 XT/7900 XTX", True), ("NVIDIA graphics card 10de:9999", False)],
          "with no Vulkan to ask, a card on a driver that computes (amdgpu) is taken at its word, and the old radeon "
          "driver's is not")
    macs = gpu.mac({"SPDisplaysDataType": [
        {"_name": "kHW_AppleM2Item", "sppci_model": "Apple M2", "spdisplays_vendor": "sppci_vendor_Apple",
         "spdisplays_mtlgpufamilysupport": "spdisplays_metal3"},
        {"sppci_model": "Apple Paravirtual device", "spdisplays_vendor": "sppci_vendor_Apple"},
        {"sppci_model": "AMD Radeon Pro 5500M", "spdisplays_vendor": "AMD (0x1002)"},
        {"sppci_model": "NVIDIA GeForce 320M", "spdisplays_vendor": "NVIDIA (0x10de)", "spdisplays_metal": "spdisplays_metal_not_supported"}]})
    wins = gpu.windows([
        {"Name": "NVIDIA GeForce RTX 3060", "PNPDeviceID": "PCI\\VEN_10DE&DEV_2504&SUBSYS_1"},
        {"Name": "Microsoft Hyper-V Video", "PNPDeviceID": "VMBUS\\{02780ADA}"},
        {"Name": "Microsoft Basic Display Adapter", "PNPDeviceID": "PCI\\VEN_1002&DEV_73BF"},
        {"Name": "Intel(R) UHD Graphics 630", "PNPDeviceID": "PCI\\VEN_8086&DEV_3E92"},
        {"Name": "AMD Radeon HD 6450", "PNPDeviceID": "PCI\\VEN_1002&DEV_6779"}],
        ask=lambda: [dict(vendor="8086", device="3e92", name="Intel(R) UHD Graphics 630"),
                     dict(vendor="10de", device="1eb8", name="Tesla T4")], cuda=lambda: True)
    check([(c["name"], c["compute"]) for c in macs] == [("Apple M2", True), ("AMD Radeon Pro 5500M", True), ("NVIDIA GeForce 320M", False)]
          and [(c["name"], c["compute"]) for c in wins] == [("NVIDIA GeForce RTX 3060", True), ("Intel(R) UHD Graphics 630", True),
                                                            ("AMD Radeon HD 6450", False), ("Tesla T4", True)],
          "macOS: the cards system_profiler names, computing where Metal runs; Windows: Win32_VideoController's, not a "
          "virtual machine's screen nor one on the basic driver, computing where Vulkan lists them or CUDA is there for "
          "NVIDIA's -- and a compute card that is no display adapter, by Vulkan's name",
          str([(c["name"], c["compute"]) for c in macs + wins]))
    check([c["name"] for c in gpu.usable([dict(name="A", compute=True, cuda=True), dict(name="B", compute=True, cuda=False),
                                          dict(name="C", compute=False, cuda=False)])] == ["A"]
          and [c["name"] for c in gpu.usable(wins)] == ["NVIDIA GeForce RTX 3060", "Tesla T4"] and gpu.usable(macs) == []
          and [c["name"] for c in gpu.usable(cards)] == [],
          "Preferences offers only the cards mcDonald can compute on: NVIDIA's with CUDA's library (a compute card that "
          "drives no screen too), not a card that only computes for others, and none where CUDA's library is not there")
    keep_linux = gpu.linux
    try:
        gpu.linux = lambda: [dict(name="Intel Arc A770", vendor="8086", compute=True), dict(name="AMD Radeon RX 7900", vendor="1002", compute=True),
                             dict(name="AMD Radeon RX 7900", vendor="1002", compute=True)]
        named = [c["name"] for c in gpu.found()] if sys.platform.startswith("linux") else None
    finally:
        gpu.linux = keep_linux
    check(named in (None, ["AMD Radeon RX 7900", "AMD Radeon RX 7900 (2)", "Intel Arc A770"]),
          "dedicated cards first, and two the same told apart", str(named))
    t0 = time.monotonic()
    real = gpu.found()
    check(isinstance(real, list) and all(c.get("name") and isinstance(c.get("compute"), bool) for c in real)
          and time.monotonic() - t0 < 60, "and this computer's own cards are found, each saying whether it can compute",
          ", ".join(f"{c['name']} ({'computes' if c['compute'] else 'cannot compute'})" for c in real) or "none")
    vk = gpu.vulkan()
    check(vk is None or all(set(g) == {"vendor", "device", "name"} for g in vk),
          "and this computer's Vulkan answers, with its GPUs alone (not llvmpipe, the CPU)", str(vk))
    shutil.rmtree(td, ignore_errors=True)


def test_the_launcher():
    """`mcdonald-gui`: how someone with no terminal gets in at all. Before it, the only way
    to the window was to type `mcdonald mark`."""
    print("\nmcdonald-gui: the way in with no terminal")
    from mcdonald import gui
    toml = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    check("[project.gui-scripts]" in toml and 'mcdonald-gui = "mcdonald.gui:main"' in toml,
          "the package installs a mcdonald-gui launcher, as a gui-script: no console opens with it")
    from mcdonald import mark_qt
    if sys.platform not in ("win32", "darwin") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        # this process's own Qt, not a child's on Xvfb: with no display its xcb aborts the whole suite (GitHub's Linux runner)
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sizes = sorted(s.width() for s in mark_qt.application().windowIcon().availableSizes())
    check(sizes[:1] == [16] and 512 in sizes, "every window has mcdonald's icon, drawn for each size", str(sizes))
    if sys.platform not in ("win32", "darwin"):
        keep = {k: os.environ.pop(k, None) for k in ("DISPLAY", "WAYLAND_DISPLAY")}
        try:
            why = gui.cannot_open() or ""
        finally:
            os.environ.update({k: v for k, v in keep.items() if v is not None})
        check("PySide6" in why or "no screen" in why, "with no display, or no PySide6, it says so rather than letting Qt abort",
              repr(why[:60]))
        if shutil.which("mcdonald-gui") is None:
            print("  SKIP  mcdonald-gui is not on the PATH (the package is not installed), so there is nothing for a menu entry to start")
            SKIP.append("the desktop entry")
            return
        with tempfile.TemporaryDirectory() as td:
            text = gui.desktop_entry(td).read_text(encoding="utf-8")
            drawn = sorted(int(d.name.split("x")[0]) for d in (Path(td) / "icons" / "hicolor").iterdir()
                           if (d / "apps" / "mcdonald.png").is_file())
        check(f"Exec={shutil.which('mcdonald-gui')} %f" in text and "Terminal=false" in text and "MimeType=video/mp4" in text,
              "--desktop-entry writes an applications-menu entry that starts it, with no terminal, and offers it for videos")
        check("Icon=mcdonald" in text and drawn[:1] == [16] and 256 in drawn,
              "and with its own icon, at each size, in the icon theme", str(drawn))


def test_main_refuses_a_backend_that_cannot_open_a_window():
    """The commonest first experience on Linux. It has to end in instructions."""
    print("\nmark: a backend that cannot open a window")
    import matplotlib
    matplotlib.use("Agg", force=True)
    argv, sys.argv = sys.argv, ["mcdonald mark", "/nowhere/no-such-clip.mp4", "--gui", "mpl"]
    try:
        mark.main()
        msg = ""
    except SystemExit as ex:
        msg = str(ex.code)
    finally:
        sys.argv = argv
    check("non-interactive 'agg'" in msg.lower(), "main() stops, naming the backend it found",
          repr(msg[:60]))
    check("no-such-clip" not in msg, "before it goes looking for the video")
    for fix in ("pip install PySide6", "python3-tkinter python3-pillow-tk", "apt install python3-tk",
                "brew install python-tk"):
        check(fix in msg, f"and offers: {fix}")
    check("ImageTk" in msg, "says why tkinter alone may not be enough")
    check("track CSV" in msg, "and leaves a way through with no window at all")


def test_main_chooses_the_window_it_can_open():
    """--gui auto must never pick Qt where Qt cannot open: without a display Qt
    does not raise, it aborts the process."""
    print("\nmark: which window")
    import importlib.util
    import matplotlib
    matplotlib.use("Agg", force=True)
    have_qt = importlib.util.find_spec("PySide6") is not None
    keep = {k: os.environ.pop(k, None) for k in ("DISPLAY", "WAYLAND_DISPLAY")}
    try:
        if sys.platform not in ("win32", "darwin"):
            try:
                got = mark.choose_gui("auto")
            except SystemExit as ex:
                got = str(ex.code)
            check("non-interactive" in got, "with no display, auto falls through to matplotlib's own refusal, Qt or no Qt")
            try:
                got = mark.choose_gui("qt")
            except SystemExit as ex:
                got = str(ex.code)
            check("--gui qt needs PySide6 and a display" in got, "and --gui qt says what it needs rather than aborting",
                  repr(got[:70]))
        os.environ["DISPLAY"] = ":77"                 # never connected to: choosing is not opening
        if have_qt:
            check(mark.choose_gui("auto") == "qt", "with PySide6 and a display, auto is the Qt window")
        else:
            print("  SKIP  PySide6 is not installed, so there is no Qt window to choose")
            SKIP.append("choosing Qt")
    finally:
        for k, v in keep.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def test_the_window_under_every_backend_that_opens():
    xvfb = _xvfb()
    try:
        host = _host(xvfb)
        if host is None:
            print("\n  SKIP  no display, and no Xvfb to stand in for one")
            SKIP.append("the window (no display)")
            return
        print(f"\nthe window, hosted on {host[1]}")
        backends = WANTED or [b for b in WINDOWS if b != "MacOSX" or sys.platform == "darwin"]
        with ThreadPoolExecutor(len(backends)) as pool:       # the children are the work, not these threads
            # the Qt window's child also measures three cases and runs `mcdonald run` beside them
            # PySide6 drives the whole window: 540 s held it until 2026-11-07, when its runs on merlin (4 CPUs, other jobs
            # beside it) took 8:45-8:53 of the 9:25 allowed on the morning's tree and 9:28 with session 18's additions --
            # cut short by the deadline, not hung. 720 s keeps a margin; a real hang still ends it, and PATIENCE scales it.
            results = list(pool.map(lambda b: _run_child(b, host, finish_within=720 if b == "PySide6" else 90), backends))
    finally:
        if xvfb:
            xvfb[0].terminate()
            xvfb[0].wait()
    driven, saved = 0, {}
    for b, (rc, out, hung) in zip(backends, results):
        if UP not in out:
            why = "hung before a window opened" if hung else \
                  next((ln for ln in reversed(out.strip().splitlines()) if ln.strip()), f"exit {rc}")
            print(f"  SKIP  {b}: {why.strip()[:150]}")
            SKIP.append(b)
            continue
        driven += 1
        body = out.split(UP, 1)[1].strip("\n")
        for ln in body.splitlines():
            if ln.startswith(SAVED):
                saved[b] = json.loads(ln[len(SAVED):])
        print("\n".join(ln for ln in body.splitlines() if not ln.startswith(SAVED)))
        failed = [ln.split("FAIL", 1)[1].strip() for ln in body.splitlines() if ln.startswith("  FAIL")]
        FAIL.extend(f"{b}: {f}" for f in failed)
        if hung:
            print(f"  FAIL  {b} hung after the window was up -- a handler is waiting on something "
                  "(a modal dialog?)")
            FAIL.append(f"{b}: hung")
        elif rc != 0 and not failed:
            print(f"  FAIL  {b} exited {rc} without finishing")
            FAIL.append(f"{b}: exit {rc}")
    if not driven:
        print("  no interactive backend could open a window here, so the window itself is untested")
    if "PySide6" in saved and len(saved) > 1:
        # the same clicks at the same image coordinates, through two toolkits and two
        # transforms. What reaches the disk has to be the same file
        print("\nthe two windows, compared")
        other = next(b for b in saved if b != "PySide6")

        def flat(d):
            return {(c, n): xy for c, v in d["classes"].items() for n, xy in v.items()}
        a, b = flat(saved["PySide6"]), flat(saved[other])
        worst = max((abs(a[k][i] - b[k][i]) for k in a if k in b for i in (0, 1)), default=0.0)
        check(a.keys() == b.keys(), f"the Qt window and the matplotlib window ({other}) saved marks on the same frames",
              f"{len(a)} marks")
        check(worst < 1e-6, "at the same coordinates", f"largest difference {worst:.1e} px")


def main():
    global ON_SCREEN, WANTED
    if "--drive" in sys.argv:
        return drive(sys.argv[sys.argv.index("--drive") + 1])
    ON_SCREEN = "--on-screen" in sys.argv
    WANTED = [a for a in sys.argv[1:] if not a.startswith("-")]
    print("mcDonald UAP Toolkit — the marking windows")
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    if FAIL:
        print(f"\n{len(FAIL)} FAILED: {', '.join(FAIL)}")
        return 1
    print(f"\n{'ALL PASS' if not SKIP else 'ALL PASS (skipped: ' + ', '.join(SKIP) + ')'}")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):           # a pipe or a log file on Windows is cp1252, and the checks' names have arrows
        _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
