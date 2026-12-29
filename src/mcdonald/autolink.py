"""From a few hand marks to an automatic track -- and whether it is on the object.

`mcdonald mark` ends with a few clicks. What they are for is the linker: a mark
is a seed, a pair is the velocity it cannot acquire alone. This is the step
between, with no window in it, so it is tested headless and either front end,
a command (`layers --marks`, `integrity --marks`) or a script can drive it.

1. Choose the detector's scale and polarity *from the marks* (`pick_detector`).
   The matched filter is tuned to one size and misses an object much larger
   than it outright: PR113's 25 px object is 71 px from the nearest candidate
   at the 9 px default and 1.9 px away at 21. A mark says where to look, so
   the sweep is easy to judge: the scale, in whichever polarity, whose
   candidate sits closest to the marks.
2. Run the detector exactly as `layers --auto-track` does
   (`forensics.frame_candidates`) -- on a process pool, because it costs 0.8 s
   a 1080p frame at 9 px and 4 s at 21 -- and keep what it finds (`cache`), so
   that linking again after one more mark costs almost nothing.
3. Link with `forensics.link_track`, **from every mark, both ways in time**
   (`assemble`). Between two marks the track is linked forward from the earlier
   and backward from the later, each with the velocity the pair gives. Where
   the two agree, that is the track. Where they disagree the frame is
   *disputed*: the nearer mark's version is kept, and the frame is flagged, not
   smoothed over. Before the first mark it links backward, after the last
   forward, until the object is lost or the clip ends. A mark placed after a
   loss is therefore a new seed: the track resumes from it, and runs back
   toward the loss.
4. Hold the result against the marks, two ways. `residuals`: how far the track
   sits from each. `arrivals`: how far the forward link from one mark lands
   from the *next* -- a mark it was not seeded from, and so the first honest
   answer to "did it lock onto the object?". The second is looking, which is
   what the track strip is for.

`link_from_marks` is a generator: it yields a `Link` after every step, so a
caller can draw the track as it grows and stop it when it has seen enough. A
whole clip at 21 px is ten minutes; nobody should have to wait for it to find
out that the track left the object in the first second.

Every pass ends where the object is lost for `max_gap` frames. Past that point
`link_track` starts again on the strongest candidate in the frame, which is no
longer the thing that was marked, and drawing it would be showing a track of
something else under the object's name.

Nor may it take something else before that point. `link_track` looks for the
object within a gate about where it should be: 25 px, and 12 more for every
frame it has not been seen on -- made for a tracker that did not know the
velocity. A link from marks does, so its gate grows by a share of the object's
own speed instead (`gate_for`), and never by more than 12. On PR055 a disc
moving 2.5 px a frame went into cloud for fifteen frames; by then the old gate
was 205 px across, took a dark patch of cloud 190 px away, and followed cloud
for 150 frames on either side of a track that was right to 2 px between the
marks. And past the first mark and the last, where no mark checks what it
finds, the link waits END_GAP frames for the object, not max_gap, before it
says it was lost there. If the object comes back, a mark on it is a new seed.
Between two marks a stretch the detector cannot see stays a gap (PR149, where
the contact crosses a ship), and the summary says which mark the link from the
one before does not reach.

A pass that knows the velocity holds its line over that gap (`_link_held`,
2026-11-09). `link_track` was made for a tracker that learns the velocity as
it goes: it widens its gate for every frame the object is not seen on, and
after a long gap it takes the velocity of whatever it finds. From two marks
alone on PR149 (frames 17 and 96) that took the hull's lower edge 141 px
from where the object should have been, 19 frames after losing it, and going
back from 96 took a crane 166 px off after 23 frames -- and then rode it,
because a spot that stays put on the screen is one step from the prediction
on every frame once it has been taken. So over a gap the prediction runs at
the marks' own velocity, the gate never opens past HOLD_MAX, and the
velocity after a gap is the marks' again, not the jump's. Step to step it is
link_track as before. From the same two marks the link now holds its gap
across the hull and arrives 0.1 px from the mark on 96; from eleven marks
nothing changes.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import ndimage

from . import forensics as vf
from .progress import CPUS_VAR, default_workers, new_pool, workers

SIZES = (5, 9, 15, 21, 31, 45, 71)     # 71 since 2026-09-27 (Jacob): a 74-px disc (PR055 enlarged three times) linked
                                       # with nothing up to 45; held against the recorded tracks (tools/find_rank.py --link)
# The response a candidate needs. Low, as in forensics.detect_scale_sweep, and for
# the reason given in forensics.frame_candidates: this link never falls back on
# "the strongest candidate", so a weak one far from the prediction costs nothing,
# and a weak one on it is the object. At the blind track's 35, PR113 loses its
# last frame and the published 142 px/frame does not come back.
MIN_RESP = 5.0
# link_track's gate, (px about the prediction, px more for each frame the object is not seen on),
# and the share of the object's own speed that the second may be at most, for a link that knows
# the speed. The first stays: a frame on, the true object is within 10 px of the prediction on a
# slow clip that shakes (PR144) and 32 px on one with repeated frames (PR149, 20 px a frame). The
# second is held against every clip with a recorded track (tools/find_rank.py --replay): from 0.25
# to 0.4 of the speed every one of them links the same frames; at 0.2 PR149 loses one on its
# track, at 0.5 it takes one off it.
GATE = (25.0, 12.0)
SHARE = 0.3
# Frames past an end mark with the object not seen, before the link says it was lost there. From 2
# to 12 every clip with a recorded track links the same frames; at 15, PR055's link creeps on along
# the dark cloud its disc went into, whose patches lie 30-35 px from where the disc was heading.
# 2 since 2026-09-23: with the detector's whole list (the edge fix), at 4 and 8 PR113's link took a
# spot 58 px from where its four-frame transit would have been, three frames after it ended; at 2
# every other recorded clip links the same frames as at 8 (tools/find_rank.py --replay).
END_GAP = 2
# How far from where the object should be a pass that knows the velocity will look, however long the object
# has gone unseen: link_track's gate grows 12 px a frame (SHARE of the speed for a link from marks) with no end,
# and on PR149 reached the hull's edge 141 px off after 19 frames and a crane 166 px off after 23. Held against
# the dumped candidates of PR149 (2026-11-09): at 100 the two-mark link still took the hull (25 of 49 frames on
# the object, 47 px rms); at 60 and at 40 it held its gap and came back on the object (40 frames, 10 px rms, 0.1
# px from the far mark); the eleven-mark link and PR113 are the same at every value. 60: the farthest a spot was
# ever found from its prediction on a recorded track is 32 px (GATE's note), and the hull was at 141.
HOLD_MAX = 60.0
# A link from marks is given every spot the detector finds (forensics.source_candidates, n_max=None),
# not the frame's 25 strongest -- on PR148 the object is 69th to 460th of 900-2,258 specks of sea,
# and on PR149 and PR055 it drops off the 25 while it crosses a ship or fades -- and takes only
# those that answer at least LIKE times as strongly as the object does at the weakest of its marks.
# Without it, every spot is worse than 25 (2026-09-22: weak ones win wherever the object is a little
# off the prediction), and on a drawn clip the link runs on over sky texture answering at 6-9 where
# the object answered at 120. Held against every clip with a recorded track (tools/find_rank.py
# --replay): see LIKE's line in docs/history/handoff-ui.md.
LIKE = 0.5
# Between two marks the weaker spots within NEAR px of the straight line between them are kept too (0: none).
NEAR = 10.0
# A spot that stays put on the screen -- a reticle's bar, a hot pixel, the north pointer's "N" -- is no place for the
# object unless a mark says it is. AARO's "Middle East Object" (2026-10-26): crossing the reticle at 15 px a frame, the
# link took the bar's dark end at (636, 325); each frame there pulled the velocity halfway to zero, the next prediction
# fell on the bar again, and it held it for 40 frames. Later, followed by the camera at under 2 px a frame, it took the
# "N" beside it for 12. A spot is taken to stay put where candidates come within STAYS_PUT_BIN px of one place on at
# least STAYS_PUT_SHARE of the frames linked (and STAYS_PUT_MIN of them), and is left out of the link unless a mark lies
# within STAYS_PUT_MARK px of it: an object the sensor follows to within a pixel stays put itself (PR135's tracking
# segment), and its marks are on it.
STAYS_PUT_BIN = 3.0
STAYS_PUT_SHARE = 0.25
STAYS_PUT_MIN = 8
STAYS_PUT_MARK = 6.0
STAYS_PUT_MOST = 0.002
_G = {}


@dataclass
class Link:
    """Where the link has got to. `done` marks the last one."""
    stage: str                                   # masks | scale | linking | done
    say: str                                     # one line, for a status bar
    track: dict = field(default_factory=dict)    # {frame: (x, y)}
    source: dict = field(default_factory=dict)   # {frame: both | forward | backward | disputed}
    marks: dict = field(default_factory=dict)    # the hand marks it was made from
    passed: dict = field(default_factory=dict)   # {frame: (x, y)}: end marks too close to the picture's edge for a spot to be
                                                 # found there, passed over (`pick_inward`); the link was not made from them
    size: float = None
    dark: bool = None
    n_lo: int = None                             # how far back and
    n_hi: int = None                             # how far on the detector has been run
    lost_at: int = None                          # the last linked frame, if the forward end lost the object
    lost_before: int = None                      # the first linked frame, if the backward end did
    stopped: bool = False
    residuals: dict = field(default_factory=dict)   # {marked frame: px from the track, or None where it has no link}
    arrivals: dict = field(default_factory=dict)    # {marked frame: px at which the link from the mark before arrives}
    sweep: list = field(default_factory=list)       # [(dark, size, [px to each mark shown])], the record of the choice
    object_response: float = None                   # how strongly the object answers the detector at the weakest of its marks
    floor: float = None                             # the weakest spot the link would take: LIKE times that
    masks: dict = None
    defects: list = None                            # forensics.defect_map's, over the frames linked, once asked for
    defects_from: object = field(default=None, repr=False)     # how to make them: only a command's concerns ask (15 s or so)
    done: bool = False
    follow: str = None                              # "template": followed by its own picture (`follow_by_template`); else None
    boxes: dict = field(default_factory=dict)       # a template link's {frame: (w, h)}, the object's box in px
    scores: dict = field(default_factory=dict)      # ... {frame: how well the template matched there}
    scales: dict = field(default_factory=dict)      # ... {frame: the box's width over its width at the first mark}
    scale_errs: dict = field(default_factory=dict)  # ... {frame: that scale's error, in the scale's own units (`_scale_errors`)}
    template: dict = None                           # ... its floor and that floor's null, its boxes at the marks, its level

    def worst(self):
        """The largest distance from a hand mark, or None if any mark has no link under it."""
        if not self.residuals or any(v is None for v in self.residuals.values()):
            return None
        return max(self.residuals.values())

    def disputed(self):
        return sorted(n for n, how in self.source.items() if how == "disputed")

    def concerns(self, tol=6.0):
        """Why this link should be looked at before it is used, as sentences; empty if
        nothing here says so. It is what the summary line says in prose, for something
        that cannot read prose reliably -- and it is not a verdict: a link with no
        concerns has still to be checked against the track strip, because the one thing
        nothing here can know is whether the marks were on the object."""
        out = []
        if not self.track:
            return [self.say or "nothing was linked"]
        tol = mark_gate(self.size, tol) if getattr(self, "size", None) else tol
        for n, d in self.residuals.items():
            if d is None:
                out.append(f"the mark on frame {n} has no link under it")
            elif self.follow == "template" and n in self.boxes:   # a mark anywhere on the object's box is on it
                (x, y), (w, h) = self.track[n], self.boxes[n]
                if abs(self.marks[n][0] - x) > w / 2 + 1 or abs(self.marks[n][1] - y) > h / 2 + 1:
                    out.append(f"the mark on frame {n} is outside the object's box there ({w:.0f} by {h:.0f} pixels)")
            elif d > tol:
                out.append(f"the track is {d:.1f} px from the mark on frame {n}")
        for n, d in self.arrivals.items():
            if d is None:
                out.append(f"the link from the mark before does not reach the mark on frame {n}")
            elif d > tol:
                out.append(f"the link from the mark before arrives {d:.1f} px from the mark on frame {n}")
        if self.disputed():
            out.append(f"the forward and backward links disagree on frames {', '.join(map(str, self.disputed()))}")
            out += self.crossings()
        if self.passed:
            out.append(passed_said(self))
        gaps = [n for n in range(min(self.track), max(self.track) + 1) if n not in self.track]
        if gaps and self.follow == "template":
            out.append(f"{len(gaps)} frames between {min(self.track)} and {max(self.track)} have no link. There the template "
                       "matched less well than the object had just before, or no better than it matches the background")
        elif gaps:
            out.append(f"{len(gaps)} frames between {min(self.track)} and {max(self.track)} have no link: the object was not "
                       f"seen there, and the link takes no spot more than {HOLD_MAX:g} px from where the object should be")
        if self.stopped:
            out.append("it was stopped before it had finished")
        return out

    def crossings(self, reach=None):
        """Where the frames the two links disagree on pass over something that is not the scene, as
        sentences: symbology or a redaction block the static masks found (within the spot's size and
        6 px of the track), or a defect of the sensor (`defects`, within 3 px). An agent's disputed
        stretch on PR135, frames 213-225, was the group crossing the north pointer's "N" (item 11):
        the link had stayed on it, and one sentence would have saved a look at the strip."""
        out, runs = [], []
        for n in self.disputed():
            if runs and n - runs[-1][-1] <= 2:
                runs[-1].append(n)
            else:
                runs.append([n])
        reach = int(round((self.size or 9.0) + 6)) if reach is None else reach
        over = None
        if self.masks is not None and "graphics" in self.masks:
            over = self.masks["graphics"] | self.masks["blocks"]
        for run in runs:
            span = f"frame {run[0]}" if len(run) == 1 else f"frames {run[0]}-{run[-1]}"
            at = [self.track[n] for n in run if n in self.track]
            if over is not None and at:
                H, W = over.shape
                hit = any(over[max(int(y) - reach, 0):int(y) + reach + 1, max(int(x) - reach, 0):int(x) + reach + 1].any()
                          for x, y in at if 0 <= x < W and 0 <= y < H)
                if hit:
                    out.append(f"on {span}, where the links disagree, the track passes over burned-in symbology or a "
                               "redaction block: the detector cannot see the object there, and the strip shows whether the "
                               "link stayed on it")
            if self.defects is None and self.defects_from is not None:
                self.defects = self.defects_from()
            near = sorted({(d["x"], d["y"]) for d in self.defects or () for x, y in at if np.hypot(d["x"] - x, d["y"] - y) <= 3.0})
            if near:
                out.append(f"on {span}, where the links disagree, the track passes over "
                           + (f"a defect of the sensor at ({near[0][0]:.0f}, {near[0][1]:.0f})" if len(near) == 1 else
                              f"{len(near)} defects of the sensor") + ": a spot that stays put on the screen, which a link can take")
        return out

    def to_dict(self):
        """For --json: everything the CSV's header says, as fields."""
        if self.follow == "template":
            sc = list(self.scales.values())
            how = {"follow": "template", "size_px": self.size, "dark": self.dark,
                   **{k: v for k, v in (self.template or {}).items()},
                   "scale_range": [round(min(sc), 3), round(max(sc), 3)] if sc else None}
        else:
            how = {"size_px": self.size, "dark": self.dark, "min_resp": MIN_RESP,
                   "object_response_at_marks": self.object_response, "like": LIKE, "floor": self.floor}
        return {"frames_linked": len(self.track), "first": min(self.track, default=None), "last": max(self.track, default=None),
                "detector": how,
                "marks": {str(n): list(xy) for n, xy in sorted(self.marks.items())},
                **({"marks_passed_over": {str(n): list(xy) for n, xy in sorted(self.passed.items())}} if self.passed else {}),
                "px_from_each_mark": {str(n): d for n, d in self.residuals.items()},
                "px_at_which_the_link_from_the_mark_before_arrives": {str(n): d for n, d in self.arrivals.items()},
                "disputed_frames": self.disputed(), "lost_after": self.lost_at, "lost_going_back_from": self.lost_before,
                "searched": [self.n_lo, self.n_hi], "stopped": self.stopped, "summary": self.say,
                "concerns": self.concerns()}


# ---- the pool ---------------------------------------------------------------------------
def _init(clip, masks, rows):
    _G.update(clip=clip, masks=masks, rows=rows)


def _detect(job):
    n, size, dark = job
    return n, size, dark, vf.frame_candidates(_G["clip"], n, _G["masks"], _G["rows"], size, dark, MIN_RESP, n_max=None)


class _Workers:
    """The detector on `procs` processes, or inline with procs=0.

    Never forked: the caller may be a GUI with threads running, and a forked
    child inherits their locks in whatever state they were in. The price is
    that the children import the caller's main module by path, and a program
    piped to `python -` has none; then the pool cannot start, and the detector
    runs inline instead -- slower, and the same answer."""

    def __init__(self, clip, masks, rows, procs):
        keep = {k: masks[k] for k in ("blocks", "graphics", "colour", "tinted") if k in masks}
        self.pool = None
        n = workers(procs, clip.W * clip.H) if procs else 0
        if n:
            try:
                self.pool = new_pool(n, _init, (clip, keep, rows))
            except (OSError, EOFError):
                self.pool = None
        if self.pool is None:
            _init(clip, keep, rows)

    def imap(self, jobs, cache=None):
        """Candidates for each (frame, size, dark), in order. What `cache` already holds is not run again."""
        cache = {} if cache is None else cache
        todo = [j for j in jobs if j not in cache]
        fresh = self.pool.imap(_detect, todo) if self.pool else map(_detect, todo)
        for job in jobs:
            if job not in cache:
                n, size, dark, c = next(fresh)
                cache[(n, size, dark)] = c
            yield (*job, cache[job])

    def close(self):
        if self.pool:
            self.pool.terminate()
            self.pool.join()


def default_procs():
    """The link's worker processes: every CPU this process may use under a batch scheduler (the allocation,
    not the machine), and on a desktop all but two, which are left for the window the link is drawn in.
    The pool itself takes no more than memory has room for (`progress.workers`). The link judges whether
    the object is lost a block of this many frames at a time, and so may look further on with more; the
    track it links does not change with it (the passes are cut at the first gap of END_GAP frames, and the
    frames that decide are always looked at), only how far it says it looked. A person who has said how
    many may be used (`mcdonald --cpus`, Preferences) gets that many: nothing is kept back from their choice.
    Nobody's choice is `progress.default_workers`: no more than MOST_WORKERS on a large machine."""
    n = default_workers()
    return max(1, n - 2 if n == (os.cpu_count() or n) and not os.environ.get(CPUS_VAR, "").strip() else n)


# ---- the choice of detector -------------------------------------------------------------
def _nearest(cands, xy):
    return min((float(np.hypot(c[0] - xy[0], c[1] - xy[1])) for c in cands), default=float("inf"))


def _strongest_near(cands, xy, tol):
    return max((c[2] for c in cands if np.hypot(c[0] - xy[0], c[1] - xy[1]) <= tol), default=0.0)


STRONGER = 0.05     # a size that answers this much more strongly at the marks is climbed to
# A spot among every one in the frame this close to each end mark qualifies a size too: texture is about
# one speck in 900 px^2 on PR148's sea, so one within 2 px of a mark by chance is 1 in 70, of both 1 in 5,000.
TIGHT = 2.0


def mark_gate(size, tol=6.0):
    """How far a spot may sit from a mark at this spot size: `tol` up to 30 px, a fifth of the size
    above it. A mark on a small spot is on its centre to a few pixels; on a 74-px disc (PR055 enlarged
    three times, 2026-09-27) Find's mark sat 13 px from the centre, and under a 6-px gate no size
    could qualify -- not 71, which found the disc, and not any smaller one."""
    return max(float(tol), 0.2 * float(size))


def pick_detector(workers, marks, sizes=SIZES, tol=6.0, gain=0.5, cache=None):
    """(size, dark, sweep): the scale and polarity whose candidate sits closest to the marks.

    Judged on the first and last marks, in both polarities, smallest scale
    first. A scale qualifies when it puts a candidate within `tol` of every
    mark shown (`mark_gate`: a fifth of the size, for the large sizes) -- but
    the first to qualify is not taken. A filter much smaller
    than the object fires on its rim, the rim of a small object is within tol
    of a mark on its centre, and the track then rides the rim, a radius off.
    So it climbs: on to the next scale while that brings the candidate at least
    `gain` px closer to the marks, and no further, because the large scales are
    the expensive ones. size is None when nothing qualifies; the sweep says how
    close each came. Yields (say, sweep) as it goes, then returns."""
    ns = sorted(marks)
    shown = [ns[0]] if len(ns) == 1 else [ns[0], ns[-1]]
    sweep, best = [], None
    for s in sizes:
        t = mark_gate(s, tol)
        # the strongest spots only, as the choice has always been made: among every spot in the frame some
        # speck of texture is within tol of any mark at any scale
        every = {(n, d): c for n, _, d, c in workers.imap([(n, float(s), d) for d in (False, True) for n in shown], cache)}
        got = {k: c[:vf.N_STRONG] for k, c in every.items()}
        ok = []
        for d in (False, True):
            dist = [_nearest(got[(n, d)], marks[n]) for n in shown]
            on = [_nearest(every[(n, d)], marks[n]) for n in shown]
            if max(on) <= TIGHT < max(dist):             # a weak spot right under every end mark (PR148's object,
                dist = on                                # 69th to 460th in the frame and within 1 px of both)
                got.update({(n, d): every[(n, d)] for n in shown})
            sweep.append((d, s, dist))
            if max(dist) <= t:
                resp = min(_strongest_near(got[(n, d)], marks[n], t) for n in shown)
                ok.append((float(np.mean(dist)), d, resp))
        pick = min(ok) if ok else None
        # on while the next size is closer to the marks -- or no farther than tol and answers more strongly
        # at the weaker end: a matched filter answers most at the object's own size, and a mark off the
        # object's centre (PR113 on 408, 5.3 px from the recorded track) holds a small one on it otherwise
        stronger = pick and best is not None and max(ok, key=lambda o: o[2])[2] > best[3] * (1 + STRONGER)
        if stronger:
            pick = max(ok, key=lambda o: o[2])
        if pick and (best is None or pick[0] < best[0] - gain or stronger):
            best = (pick[0], float(s), pick[1], pick[2])
            yield f"a spot size of {s} pixels puts a spot {best[0]:.1f} pixels from the marks. Is the next size closer?", sweep
        elif best is not None:
            break                                    # no closer than the scale below, or it has lost the object
        else:
            yield f"no spot within {t:g} pixels of the marks at a spot size of {s} pixels", sweep
    return (best[1], best[2], sweep) if best else (None, None, sweep)


# ---- an end mark at the picture's edge (method section 196; IDEAS EM1, EM2) -----------------
# The spot finder measures a spot on the EDGE_SPOTS spot sizes about it, and leaves out a band that wide at the picture's
# edge before it looks (`forensics.source_candidates`). A mark in the band of the smallest size has no spot under it at any
# size, whatever the object looks like there, and `pick_detector` judges the first mark and the last alone: a thing marked
# where it enters the picture was not followed at all, however many good marks lay further in.
EDGE_SPOTS = 3      # source_candidates' own band, in spot sizes
INWARD_KEPT = 0.5   # the share of the marks that must stay when end marks are passed over: the batch's own bound for the end
                    # marks it leaves out (batch.ENDS_KEPT, section 182), held against section 196's null


def edge_band(sizes=SIZES):
    """How wide the band at the picture's edge is where no spot of any of `sizes` is looked for, px (0 with no sizes: none
    is looked for anywhere)."""
    return EDGE_SPOTS * int(min(sizes, default=0))


def at_edge(clip, xy, sizes=SIZES):
    """Does a mark lie in the band at the picture's edge where no spot of any size is looked for (`edge_band`)?"""
    band, W, H = edge_band(sizes), getattr(clip, "W", None), getattr(clip, "H", None)
    if not W or not H:                               # a replay's clip (tools/find_rank.py) has no picture to have an edge
        return False
    return not (band <= xy[0] <= W - 1 - band and band <= xy[1] <= H - 1 - band)


def ends_of(marks):
    """The marks the spot size is judged on: the first and the last, or the only one."""
    ns = sorted(marks)
    return ns[:1] if len(ns) == 1 else [ns[0], ns[-1]]


def stands_alone(workers, marks, n, sizes=SIZES, tol=6.0, cache=None):
    """Does the mark on frame n find a spot size with no other mark asked? `pick_detector` counts a weak spot only where
    every end mark has one right under it (TIGHT), so one bad mark makes the other look bad too."""
    picking = pick_detector(workers, {n: marks[n]}, sizes, tol, cache=cache)
    while True:
        try:
            next(picking)
        except StopIteration as found:
            return found.value[0] is not None


def pick_inward(workers, clip, marks, sizes=SIZES, tol=6.0, cache=None):
    """`pick_detector` for marks that found no size, its end marks at the picture's edge passed over: (size, dark, sweep,
    the marks kept, {the marks passed over}). A generator like it; `marks` have been asked already, so with `cache` that
    costs nothing again.

    An end mark in the band where no spot is looked for (`at_edge`) says nothing of the object, so the choice is made
    on the next mark inward, again and again. Of two ends in the band the one that finds no size by itself goes first.
    An end mark anywhere else is never passed over: that it has no spot near it may mean that it is not on the object,
    or that the others are not. Two marks at least stay, for a velocity, and INWARD_KEPT of them all. size is None where
    that finds none either."""
    cache = {} if cache is None else cache
    kept, passed = dict(marks), {}
    while True:
        size, dark, sweep = yield from pick_detector(workers, kept, sizes, tol, cache=cache)
        ends = ends_of(kept)
        out = [n for n in ends if at_edge(clip, kept[n], sizes)]
        if size is not None or not out or not all(stands_alone(workers, kept, n, sizes, tol, cache) for n in ends if n not in out):
            break
        if len(out) == 2:
            bad = [n for n in out if not stands_alone(workers, kept, n, sizes, tol, cache)]
            out = bad or out
        if len(kept) - len(out) < max(2, INWARD_KEPT * len(marks)):
            break
        for n in out:
            passed[n] = kept.pop(n)
    return size, dark, sweep, kept, passed


def _frames(ns):
    """'frame 3', 'frames 3 and 9', 'frames 3, 5 and 9'."""
    ns = [str(n) for n in sorted(ns)]
    return f"frame {ns[0]}" if len(ns) == 1 else f"frames {', '.join(ns[:-1])} and {ns[-1]}"


def passed_said(link):
    """The end marks a link passed over (`pick_inward`), in a sentence: for the summary, the concerns and the track
    file's header."""
    many = len(link.passed) > 1
    return (f"the mark{'s' if many else ''} on {_frames(link.passed)} {'were' if many else 'was'} not used, because no spot "
            "can be found that close to the edge of the picture, and the object was not looked for there or past "
            f"{'them' if many else 'it'}")


def ends_said(workers, clip, marks, sweep, sizes=SIZES, tol=6.0, cache=None):
    """Which end mark kept the link from a spot size, and what to do, in sentences: each end judged by itself. PR055: a last
    mark where the disc had gone into a dark gap between clouds, 44 px from anything."""
    ends = ends_of(marks)
    edge = [n for n in ends if at_edge(clip, marks[n], sizes)]
    # no spot near it at any size, as the sweep saw it; where that is so of both, a weak spot right under one of them, which
    # the sweep counts only where both have one, clears it
    far = [n for i, n in enumerate(ends) if all(r[2][i] > mark_gate(r[1], tol) for r in sweep)]
    if len(far) == 2:
        far = [n for n in far if not stands_alone(workers, marks, n, sizes, tol, cache)] or far
    out = []
    if edge:
        many = len(edge) > 1
        out.append(f"The mark{'s' if many else ''} on {_frames(edge)} {'are' if many else 'is'} too close to the edge of the "
                   "picture, where no spot can be found: "
                   + (f"delete {'them' if many else 'it'}, and follow again." if len(marks) > len(edge) else
                      f"mark the object farther in, delete {'these marks' if many else 'this mark'}, and follow again."))
    rest = [n for n in far if n not in edge]
    if len(rest) == 2:
        out.append("Neither the first mark nor the last has a spot near it: go to each of those frames, and if the object "
                   "cannot be seen there, delete that mark and link again.")
    elif rest and len(ends) == 2:
        out.append(f"The mark on frame {rest[0]} is the one with no spot near it: go to that frame, and if the object "
                   "cannot be seen there, delete that mark and link again." if not edge else
                   f"The mark on frame {rest[0]} has no spot near it: go to that frame, and if the object cannot be seen "
                   "there, delete that mark too.")
    elif not edge and len(ends) == 2:
        out.append("Each of the two has a spot near it, but not at the same spot size: are they on the same object?")
    return " ".join(out)


# ---- a thing drawn out along its path: follow it by its motion ----------------------------
# PR43 (Jacob, 2026-09-27): a small bright thing crossing about 20 px a frame, smeared into a dash by the
# exposure. Find sees it by its motion and itself calls it "more like an edge or a line than a spot"; the
# spot detector has nothing spot-like at any size, and nor has a line-shaped filter among the ground's own
# lines. Only its motion separates it from the ground, so when no spot size holds the marks the link
# follows the marks' motion instead: each frame less the median of its four neighbours brought onto its
# background is bright only where a thing is in that frame and in none of theirs, whatever their smears
# overlap. Every value below was set on PR43 and a drawn streak (test_measurement).
MOTION_MIN = 5.0        # a peak must stand this many times over the motion image's noise
MOTION_LIKE = 0.25      # and be this share of the object's own median peak so far (as LIKE holds spots)
MOTION_REACH = 12.0     # px round a mark its motion must be: a click's error on a dash (Find's marks on PR43 were 1-3 px off);
                        # a mark 20 px beside a moving thing has nothing under it, and the sweep's sentence says so
MOTION_STEP = 1.2       # the search round the prediction, in steps (a repeated frame, a double step)
MOTION_MISSES = 2       # frames in a row without the thing before it counts as lost
MOTION_FAST = 4.0       # its own widths: a thing expected to move this far is fast, and on a fast thing ...
MOTION_BACK = 0.5       # ... a peak this many of its widths behind the last position, along the motion, is not the thing. PR43's
                        # frame 75, a residue after the dash left the picture: 7 widths expected, 1.7 behind. Both from a null
                        # of 1,414 drawn dashes followed with the rule off (rates 6-60 px a frame, shutters 0.3-1, position
                        # jitter 0-6 px, uneven dashes, repeated frames): a real step is refused on 0.28 % of tracks (under
                        # 0.63 % at 95 %). It catches the clear case only: of residues planted behind a last dash, mostly
                        # at 2.6 widths and 0.3 behind and so like a real step, it refuses 4 %


def step_along(new, pos, vel, dn):
    """How far a step from `pos` to `new` went along the motion, px, over `dn` frames (negative going back in time): positive
    with the motion whichever way the pass runs, negative for a step behind the last position."""
    speed = float(np.hypot(*vel))
    if speed == 0.0:
        return 0.0
    return float(np.dot(np.asarray(new, float) - np.asarray(pos, float), np.asarray(vel, float))) / speed * (1.0 if dn > 0 else -1.0)


def went_back(new, pos, vel, dn, width):
    """Has a fast thing stepped backward? Its reach runs back past its last position, as it must (a repeated frame stands
    still), so a peak there can be taken; on a thing expected to move MOTION_FAST of its widths or more, a step MOTION_BACK of
    its widths behind where it was is not the thing."""
    along = step_along(new, pos, vel, dn)
    return float(np.hypot(*vel)) * abs(dn) >= MOTION_FAST * width and along < -MOTION_BACK * width


class _Motion:
    """The motion images of a clip's frames, made as they are asked for."""

    def __init__(self, clip, masks, rows, lo, hi):
        self.clip, self.masks, self.rows, self.lo, self.hi = clip, masks, rows, lo, hi
        self._frames, self._images, self._diffs = {}, {}, {}

    def frame(self, n):
        """(grey, ok) of frame n, kept for the neighbours that share it."""
        if n not in self._frames:
            if len(self._frames) > 14:
                del self._frames[min(self._frames, key=lambda k: abs(k - n), default=None) if False else
                                 max(self._frames, key=lambda k: abs(k - n))]
            rgb = self.clip.rgb(n)
            self._frames[n] = (vf.grey_of(rgb), ~vf.frame_mask(rgb, self.masks, self.rows, n))
        return self._frames[n]

    def repeated(self, n, m):
        """Is frame m the same picture as n -- a repeated frame? `forensics.repeats`' rule, on the frames seen."""
        key = (min(n, m), max(n, m))
        if key not in self._diffs:
            (g, ok), (h, _) = self.frame(n), self.frame(m)
            self._diffs[key] = float(np.mean(np.abs(g[::2, ::2] - h[::2, ::2])[ok[::2, ::2]]))
        d = self._diffs[key]
        typical = float(np.median(list(self._diffs.values())))
        return d < 0.35 and d < 0.2 * typical

    def image(self, n, dark):
        """(motion image, its noise) of frame n, or None where it has no neighbour to stand against."""
        if (n, dark) not in self._images:
            g, ok = self.frame(n)
            from . import propose
            others = []
            for m in (n - 2, n - 1, n + 1, n + 2):
                if self.lo <= m <= self.hi and not (abs(m - n) == 1 and self.repeated(n, m)):
                    others.append(propose.onto(g, self.frame(m)[0], ok)[0])
            if not others:
                self._images[(n, dark)] = None
            else:
                d = g - np.median(np.stack(others), 0)
                s = ndimage.gaussian_filter(np.clip(-d if dark else d, 0, None), 1.5)
                s[~ok] = 0
                noise = max(1.4826 * float(np.median(np.abs(s - np.median(s)))), 0.5)
                self._images[(n, dark)] = (s, noise)
            for key in [k for k in self._images if abs(k[0] - n) > 6]:      # what the passes have left behind
                del self._images[key]
        return self._images[(n, dark)]

    def peak_near(self, n, xy, reach, dark):
        """The strongest motion within `reach` of xy on frame n, as the whole blob it belongs to:
        (x, y, times the noise, width, px from xy), or None. The blob is taken over its whole extent,
        not the search window's, so that a wide thing whose edge reaches into the window is placed
        where it is -- and found to be farther than `reach` from a mark beside it."""
        got = self.image(n, dark)
        if got is None:
            return None
        s, noise = got
        x0, x1 = int(max(xy[0] - reach, 0)), int(min(xy[0] + reach + 1, s.shape[1]))
        y0, y1 = int(max(xy[1] - reach, 0)), int(min(xy[1] + reach + 1, s.shape[0]))
        if x1 - x0 < 3 or y1 - y0 < 3:
            return None
        win = s[y0:y1, x0:x1]
        py, px = np.unravel_index(np.argmax(win), win.shape)
        py, px = y0 + py, x0 + px
        a = float(s[py, px])
        if a <= 0:
            return None
        R = int(reach + 60)                                  # room for the whole of a blob whose edge is in the window
        X0, X1 = max(px - R, 0), min(px + R + 1, s.shape[1])
        Y0, Y1 = max(py - R, 0), min(py + R + 1, s.shape[0])
        sub = s[Y0:Y1, X0:X1]
        lab, _ = ndimage.label(sub >= 0.5 * a)               # the blob at half its peak: its centroid and its extent
        blob = lab == lab[py - Y0, px - X0]
        ys, xs = np.nonzero(blob)
        w = sub[blob]
        cx, cy = X0 + float((xs * w).sum() / w.sum()), Y0 + float((ys * w).sum() / w.sum())
        return (cx, cy, a / noise, float(np.sqrt(blob.sum())), float(np.hypot(cx - xy[0], cy - xy[1])))


def follow_by_motion(clip, marks, masks, rows, lo_end, hi_end, stop, base, sweep=(), first=()):
    """The link's second way: the marks' motion followed frame by frame, for a thing no spot size holds.
    A generator of `Link`s like `link_from_marks`, whose last has `.done`. It yields nothing at all, and
    the caller says what the spot sweep said, unless every mark has motion within a click of it (a mark
    beside a moving thing has nothing under it, as the sweep found), there are two marks or more (a
    velocity), and the thing clears its own width each frame -- a slow wide disc's motion is its rim,
    a radius from the thing, and the spot link from centre marks is the way to follow that. The marks on the frames
    `first` are asked before the others: where one has no motion of either polarity this way declines whatever the
    others have, and reading a frame's motion takes seconds."""
    ns = sorted(marks)
    if len(ns) < 2:
        return "one mark is too few to follow by motion"
    motion = _Motion(clip, masks, rows, lo_end, hi_end)
    none = lambda p: p is None or p[2] < MOTION_MIN or p[4] > MOTION_REACH
    for n in first:
        if all(none(motion.peak_near(n, marks[n], MOTION_REACH, dark)) for dark in (False, True)):
            return f"the mark on frame {n} has no motion within {MOTION_REACH:g} pixels"
    # the polarity, and each mark re-centred on the motion near it
    best, without = None, {}
    for dark in (False, True):
        at = {n: motion.peak_near(n, marks[n], MOTION_REACH, dark) for n in ns}
        missing = [n for n, p in at.items() if none(p)]
        without[dark] = missing
        if not missing:
            score = sum(p[2] for p in at.values())
            if best is None or score > best[0]:
                best = (score, dark, at)
    if best is None:
        missing = min(without.values(), key=len)
        return (f"the mark{'s' if len(missing) > 1 else ''} on frame{'s' if len(missing) > 1 else ''} "
                f"{', '.join(map(str, missing))} {'have' if len(missing) > 1 else 'has'} no motion within {MOTION_REACH:g} pixels")
    _, dark, at = best
    a, b = ns[0], ns[-1]
    step = float(np.hypot(at[b][0] - at[a][0], at[b][1] - at[a][1])) / (b - a)
    width = float(np.median([p[3] for p in at.values()]))
    if step < width:
        return (f"it moves {step:.0f} pixels a frame, less than it is wide ({width:.0f}): its motion is only its edge, and a "
                "spot size from marks on its centre is the way to follow an object like that")
    yield Link("motion", "No spot size holds it. Following its motion instead, from the marks…",
               sweep=list(sweep), n_lo=min(at), n_hi=max(at), **base)
    v0 = ((at[b][0] - at[a][0]) / (b - a), (at[b][1] - at[a][1]) / (b - a))
    track = {n: (p[0], p[1]) for n, p in at.items()}
    strength = {n: p[2] for n, p in at.items()}
    widths = [p[3] for p in at.values()]
    arrivals, stopped, looked = {}, False, set(at)
    for start in sorted(at):
        for step in (+1, -1):
            n, last, pos = start, start, np.array(track[start])
            vel = np.array(v0)
            seen, misses = [strength[start]], 0
            while True:
                n += step
                if not (lo_end <= n <= hi_end):
                    break
                if stop():
                    stopped = True
                    break
                dn = n - last
                pred, reach = pos + vel * dn, max(12.0, MOTION_STEP * float(np.hypot(*vel)) * abs(dn))
                looked.add(n)
                p = motion.peak_near(n, pred, reach, dark)
                if (p is None or p[2] < max(MOTION_MIN, MOTION_LIKE * float(np.median(seen))) or p[4] > reach + p[3]
                        or went_back(p[:2], pos, vel, dn, float(np.median(widths)))):
                    misses += 1
                    if misses >= MOTION_MISSES:
                        break
                    continue
                new = np.array(p[:2])
                vel = 0.6 * vel + 0.4 * (new - pos) / dn
                pos, last, misses = new, n, 0
                seen.append(p[2])
                widths.append(p[3])
                if n in at:                                        # the pass from one mark reaches the next: how close
                    if step > 0:
                        arrivals[n] = float(np.hypot(new[0] - marks[n][0], new[1] - marks[n][1]))
                    continue                                       # the mark's own re-centred position stands
                if n not in track or strength.get(n, 0) < p[2]:
                    track[n], strength[n] = (p[0], p[1]), p[2]
                if len(track) % 6 == 0:
                    yield Link("motion", f"Following its motion: {len(track)} frames so far", sweep=list(sweep),
                               n_lo=min(looked), n_hi=max(looked), **base)
            if stopped:
                break
        if stopped:
            break
    size = float(np.clip(round(1.5 * float(np.median(widths))), 5, 45))
    a, b = min(track), max(track)
    res = _residuals(track, marks)
    lost_before = a if a > lo_end else None
    lost_at = b if b < hi_end else None
    kind = f"a {'dark' if dark else 'bright'} object about {size:g} pixels wide, drawn out along its path"
    worst = max(res.values())
    say = (f"followed by its motion, not as a spot: {len(track)} of {b - a + 1} frames linked, {a}–{b}, {kind}; "
           f"the track passes within {worst:.1f} pixels of {'the mark' if len(res) == 1 else f'all {len(res)} marks'}"
           + (f"; followed on from each mark, it comes within {max(arrivals.values()):.1f} pixels of the next mark" if arrivals else "")
           + ("; stopped before it had finished" if stopped else
              f"; going back, {'the object was lost before frame ' + str(lost_before) if lost_before is not None else 'looked as far as frame ' + str(lo_end)}"
              f"; going on, {'it was lost after frame ' + str(lost_at) if lost_at is not None else 'looked as far as frame ' + str(hi_end)}"))
    yield Link("done", say, track=track, source={n: "motion" for n in track}, arrivals=arrivals, residuals=res,
               n_lo=min(looked), n_hi=max(looked), lost_at=lost_at, lost_before=lost_before, stopped=stopped,
               size=size, dark=dark, sweep=list(sweep), done=True, **base)
    return None


# ---- an object wider than a spot, held by the camera over a moving scene: follow its own picture -------------------
# Clip D (seven phone clips sent to the maintainer, 2026-11-20; IDEAS AM14, the beginning of S2): filmed from a car, a
# dark lens-shaped object some 115 x 35 px that the phone keeps near the middle of an overcast sky while walls, lamp poles
# and lorries sweep across, and that grows about 5.5 times as the phone zooms. It moves WITH the clouds round it, so no
# motion-based search lists it, and the spot link has no spot to hold. What does hold it is its own picture: the pixels
# under a mark, matched frame by frame (normalised cross-correlation) over a window round where it should be, at a few
# scales round the last (the zoom). Method section 108. Tried only when asked for (`follow="template"`, `mark --link
# --follow template`, `run --follow template`), or with follow="auto" where the spot and motion links both decline:
# every other link is as it was.
TEMPLATE_WINDOW = (24, 0.45)    # the sky round a mark: a square of this half-side, doubled while the object fills it or
                                # reaches its edge, up to this share of the frame's smaller side
TEMPLATE_REACH = 6.0            # px round a mark where the object's strongest point is looked for (a click beside it)
TEMPLATE_HALF = 0.5             # the object's outline: where it stands out of that sky by half as much as at that point
TEMPLATE_STANDS = 5.0           # ... and which must stand out of the sky right round the outline by this many times that
                                # sky's own scatter (1.4826 MAD) ...
TEMPLATE_RING = (0.5, 1.0)      # ... the sky in a ring from 3 px and this share of the outline's smaller side outside it to
                                # this share (4 px wide at the least): past its own soft edge
TEMPLATE_PAD = 0.25             # the template is the outline's box grown by this share of its size on every side:
                                # its edges and the sky by them
TEMPLATE_MOST = 128             # the template's longer side in its own pixels at most: a larger object's is sampled coarser
TEMPLATE_STEP = 1.03            # the scales searched on each frame: the last one times this to the power -K..K ...
TEMPLATE_STEPS = 2              # ... with K = TEMPLATE_STEPS (a zoom of up to 6 % a frame), wider after a lost frame
TEMPLATE_SEARCH = (12.0, 0.5)   # px beyond where it should be that the search reaches: this many, or this share of its width
TEMPLATE_NULL_Q = 0.99          # the floor: this quantile of the best scores the template reaches on background
TEMPLATE_FIRST = 5              # frames held from a mark before the object's own level is fully trusted (until then, twice
                                # the spreads below it are allowed) and the template refreshed
TEMPLATE_KEEP = 30              # the object's own level: the median score of its last this many held frames ...
TEMPLATE_DROP = 3.0             # ... and a frame is held only within this many spreads of it (1.4826 MAD of those) ...
TEMPLATE_SPREAD = 0.01          # ... the spread taken as at least this (a drawn clip's scores can agree to the third decimal)
TEMPLATE_REFRESH = 0.1          # the share of a confident match (at or over the object's level) blended into the template
TEMPLATE_AGREE = (2.0, 0.1)     # two passes agree on a frame within this many px, or this share of the box's smaller side
TEMPLATE_JITTER = 7             # frames either side over which a frame's scale's own jitter is read (`_scale_errors`)
FOLLOW = (None, "spot", "template", "auto")     # the ways `link_from_marks` may follow (its `follow`); None and "spot" are one


def object_box(g, xy, dark=None):
    """The object under a mark, as the outline the template follower takes it from: (box, None) or (None, why not).

    The sky round the mark is the median of a square about it (TEMPLATE_WINDOW), the object's strongest point the
    farthest from that within TEMPLATE_REACH px of the mark (darker or brighter: `dark`, or whichever stands out more), and
    the outline the connected region about it standing out by TEMPLATE_HALF of that; the sky is then taken again without
    the object in it. The square is doubled while the outline reaches its edge (a mark in the middle of a large object).
    The object must stand out of the sky right round its outline (a ring, TEMPLATE_RING) by TEMPLATE_STANDS times that
    sky's own scatter: a patch of texture does not. `box`: cx, cy (the outline's centroid, each pixel weighted by how
    much it stands out), w, h (its box), x0, x1, y0, y1 (the box's first and last columns and rows in the frame: the
    centroid of an outline that is not symmetric is off the box's middle, `propose.one_outline`), dark, contrast and
    scatter (DN, against the ring), half (the square's half-side)."""
    H, W = g.shape
    s = ndimage.gaussian_filter(np.asarray(g, np.float64), 1.0)
    x, y = int(round(xy[0])), int(round(xy[1]))
    if not (0 <= x < W and 0 <= y < H):
        return None, "the mark is outside the picture"
    most = max(TEMPLATE_WINDOW[0], int(TEMPLATE_WINDOW[1] * min(H, W)))
    r = int(np.ceil(TEMPLATE_REACH))
    why, half, last = "nothing at the mark stands out of the sky round it", TEMPLATE_WINDOW[0], None
    while True:
        x0, x1, y0, y1 = max(x - half, 0), min(x + half + 1, W), max(y - half, 0), min(y + half + 1, H)
        if (x0, x1, y0, y1) == last:                  # the square is the frame: no larger one to try
            break
        last = (x0, x1, y0, y1)
        win, comp = s[y0:y1, x0:x1], None
        for _ in range(2):                            # the sky with all of the window, then without the object in it
            sky = win[~ndimage.binary_dilation(comp, iterations=3)] if comp is not None else win.ravel()
            if sky.size < 16:
                break
            bg = float(np.median(sky))
            ys, xs = slice(max(y - r, 0) - y0, min(y + r + 1, H) - y0), slice(max(x - r, 0) - x0, min(x + r + 1, W) - x0)
            near = win[ys, xs] - bg
            sign = (-1.0 if dark else 1.0) if dark is not None else (-1.0 if -near.min() > near.max() else 1.0)
            k = int(np.argmax(sign * near))
            py, px = ys.start + k // near.shape[1], xs.start + k % near.shape[1]
            c = float(sign * near.flat[k])
            lab, _ = ndimage.label(sign * (win - bg) >= TEMPLATE_HALF * c)
            comp = lab == lab[py, px]
        if comp is not None:
            edge = ((comp[0].any() and y0 > 0) or (comp[-1].any() and y1 < H) or (comp[:, 0].any() and x0 > 0)
                    or (comp[:, -1].any() and x1 < W))
            if edge:
                why = (f"what stands out at the mark runs on past a square {2 * half + 1} pixels across, so it has no outline "
                       "to follow (a cloud bank, the ground or the frame's edge?)")
            else:
                yy, xx = np.nonzero(comp)
                bx0, bx1, by0, by1 = x0 + xx.min(), x0 + xx.max(), y0 + yy.min(), y0 + yy.max()
                if bx1 - bx0 < 2 or by1 - by0 < 2:
                    return None, (f"the object at the mark is a point, {bx1 - bx0 + 1} by {by1 - by0 + 1} pixels. The spot "
                                  "link is the way to follow a thing that small")
                # does it stand out of the sky right round it? A ring just past its own soft edge (TEMPLATE_RING): the
                # sky's own texture there, not the square's slopes, poles and cloud banks
                d = ndimage.distance_transform_edt(~comp)
                m = float(min(bx1 - bx0 + 1, by1 - by0 + 1))
                inner = 3.0 + TEMPLATE_RING[0] * m
                ring = win[(d > inner) & (d <= max(inner + 4.0, 3.0 + TEMPLATE_RING[1] * m))]
                rb = float(np.median(ring)) if ring.size else bg
                rs = max(1.4826 * float(np.median(np.abs(ring - rb))), 1e-3) if ring.size else np.inf
                cr = float(sign * (win[py, px] - rb))
                if ring.size >= 16 and cr >= TEMPLATE_STANDS * rs:
                    wt = sign * (win[yy, xx] - bg)               # its centre: the outline's centroid, weighted by contrast
                    return dict(cx=x0 + float((xx * wt).sum() / wt.sum()), cy=y0 + float((yy * wt).sum() / wt.sum()),
                                w=float(bx1 - bx0 + 1), h=float(by1 - by0 + 1), x0=int(bx0), x1=int(bx1), y0=int(by0), y1=int(by1),
                                dark=sign < 0, contrast=cr, scatter=rs, half=half), None
                why = (f"nothing at the mark stands out of the sky right round it by {TEMPLATE_STANDS:g} times that sky's own "
                       f"scatter (at most {max(cr, 0.0) / rs:.1f} times)")
        if half >= most:
            break
        half = min(2 * half, most)
    return None, why


def _sample(g, cx, cy, w, h, step):
    """The frame `g` on a grid of w x h points `step` px apart centred on (cx, cy), bilinear, the frame's edges held;
    smoothed first where the grid is coarser than the frame's pixels, so that a template matched against a zoomed-in
    object sees what a smaller copy of it would show."""
    W, H = g.shape[1], g.shape[0]
    hx, hy = (w - 1) / 2.0 * step, (h - 1) / 2.0 * step
    m = 3 + int(np.ceil(2 * step))
    x0, x1 = max(int(np.floor(cx - hx)) - m, 0), min(int(np.ceil(cx + hx)) + m + 1, W)
    y0, y1 = max(int(np.floor(cy - hy)) - m, 0), min(int(np.ceil(cy + hy)) + m + 1, H)
    if x1 - x0 < 2 or y1 - y0 < 2:
        x0, x1, y0, y1 = 0, W, 0, H
    crop = np.asarray(g[y0:y1, x0:x1], np.float64)
    if step > 1.0:
        crop = ndimage.gaussian_filter(crop, 0.5 * np.sqrt(step * step - 1.0))
    xs = cx - x0 + (np.arange(w) - (w - 1) / 2.0) * step
    ys = cy - y0 + (np.arange(h) - (h - 1) / 2.0) * step
    yy, xx = np.meshgrid(ys, xs, indexing="ij")
    return ndimage.map_coordinates(crop, [yy, xx], order=1, mode="nearest")


def _template_of(g, box):
    """(template, q): the frame on the outline's box grown by TEMPLATE_PAD each side, on a grid q px apart: the frame's
    own pixels (q = 1) up to TEMPLATE_MOST of them on its longer side, and coarser for a larger object, so that matching
    a zoomed-in object costs what matching a small one does."""
    tw0, th0 = box["w"] * (1 + 2 * TEMPLATE_PAD), box["h"] * (1 + 2 * TEMPLATE_PAD)
    q = max(1.0, max(tw0, th0) / TEMPLATE_MOST)
    return _sample(g, box["cx"], box["cy"], max(int(round(tw0 / q)), 3), max(int(round(th0 / q)), 3), q), q


def _search_px(width):
    return max(TEMPLATE_SEARCH[0], TEMPLATE_SEARCH[1] * width)


def template_null(g, tpl, box, q=1.0):
    """The best score the template reaches on search windows of background: the frame it was taken from (on the
    template's grid, q px apart), every placement of the template that does not touch the object's box, cut into squares
    of the search's size (`_search_px`), the best of each. Returns the list of those bests (empty where no square of
    background fits beside the object)."""
    th, tw = tpl.shape
    H, W = g.shape
    Hq, Wq = int(round(H / q)), int(round(W / q))
    gq = np.asarray(g, np.float64) if q == 1.0 else _sample(g, (W - 1) / 2.0, (H - 1) / 2.0, Wq, Hq, q)
    m = vf.zncc(tpl, gq)
    if m.size == 0:
        return []
    R = int(np.ceil(_search_px(box["w"]) / q))
    cx, cy = (box["cx"] - (W - 1) / 2.0) / q + (gq.shape[1] - 1) / 2.0, (box["cy"] - (H - 1) / 2.0) / q + (gq.shape[0] - 1) / 2.0
    ii, jj = np.mgrid[0:m.shape[0], 0:m.shape[1]]
    bx0, bx1 = cx - box["w"] / 2.0 / q, cx + box["w"] / 2.0 / q
    by0, by1 = cy - box["h"] / 2.0 / q, cy + box["h"] / 2.0 / q
    clear = (jj + tw <= bx0) | (jj >= bx1) | (ii + th <= by0) | (ii >= by1)
    side, best = 2 * R + 1, []
    for i in range(0, m.shape[0], side):
        for j in range(0, m.shape[1], side):
            ok = clear[i:i + side, j:j + side]
            if ok.mean() >= 0.5:
                best.append(float(m[i:i + side, j:j + side][ok].max()))
    return best


def _floor_of(nulls):
    """The floor from the null's bests: their TEMPLATE_NULL_Q quantile, or their largest where there are too few of them
    to have one. (floor, how many)."""
    if not nulls:
        return None, 0
    q = TEMPLATE_NULL_Q if len(nulls) >= 1.0 / (1.0 - TEMPLATE_NULL_Q) else 1.0
    return float(np.quantile(nulls, q, method="higher")), len(nulls)


def _match(g, tpl, pred, s, width, gap, q=1.0):
    """The best place and scale for the template on frame g round `pred`: (x, y, scale, score). Scales s times
    TEMPLATE_STEP to the power -K..K, K wider after lost frames, the frame sampled s q px apart (q, the template's own
    grid: `_template_of`); the place to a fraction of a grid step (`forensics._par`), and the scale between the best and
    its neighbours the same way, on its logarithm."""
    th, tw = tpl.shape
    reach = min(_search_px(width) * (1 + min(gap - 1, 3)), 0.5 * max(g.shape))     # wider after a loss; not past the frame
    K = TEMPLATE_STEPS * (1 + min(gap - 1, 3))
    tried = []
    for k in range(-K, K + 1):
        sk = s * TEMPLATE_STEP ** k
        R = int(np.ceil(reach / (sk * q)))
        win = _sample(g, pred[0], pred[1], tw + 2 * R, th + 2 * R, sk * q)
        m = vf.zncc(tpl, win)
        i, j = np.unravel_index(int(np.argmax(m)), m.shape)
        di = vf._par(m[i - 1, j], m[i, j], m[i + 1, j]) if 0 < i < m.shape[0] - 1 else 0.0
        dj = vf._par(m[i, j - 1], m[i, j], m[i, j + 1]) if 0 < j < m.shape[1] - 1 else 0.0
        tried.append((float(m[i, j]), pred[0] + (j + dj - R) * sk * q, pred[1] + (i + di - R) * sk * q, sk, k))
    best = max(range(len(tried)), key=lambda q: tried[q][0])
    score, x, y, sk, _ = tried[best]
    if 0 < best < len(tried) - 1:
        sk = sk * TEMPLATE_STEP ** float(np.clip(vf._par(tried[best - 1][0], score, tried[best + 1][0]), -0.5, 0.5))
    return x, y, sk, score


def _template_pass(clip, start, box, tpl, to, floor, wait, v0, stop, q=1.0):
    """The template from the mark on frame `start` followed toward frame `to`, whichever way that is. Each frame's best
    match (`_match`) is held where it scores at least the floor and within TEMPLATE_DROP spreads of the object's own
    recent level (twice as many until TEMPLATE_FIRST frames have been held: clip D's frame 703, three frames from a
    mark, a lamp head over the object, slipped 31 px at 0.77 where the object had scored 0.99 and 1.00); anything else
    is a lost frame -- the object hidden, or gone -- and the search widens round where it should be. It is taken up
    again only where it matches as well as before. A confident match (at or over that level) refreshes the template by
    TEMPLATE_REFRESH. The pass ends `wait` lost frames in a row after the last it held. Returns ({frame: (x, y, w, h,
    scale, score)}, frames looked at, stopped)."""
    step = 1 if to >= start else -1
    held = {start: (box["cx"], box["cy"], box["w"], box["h"], 1.0, 1.0)}
    pos, s, last = np.array([box["cx"], box["cy"]]), 1.0, start
    v0 = np.array(v0 if v0 is not None else (0.0, 0.0), float) * step
    vel, level, looked = v0.copy(), [], [start]
    tpl = tpl.copy()
    n = start
    while n != to:
        n += step
        if stop():
            return held, looked, True
        looked.append(n)
        gap = abs(n - last)
        pred = pos + (vel if gap == 1 else v0) * gap
        g = clip.grey(n)
        x, y, sk, score = _match(g, tpl, pred, s, box["w"] * s, gap, q)
        lvl = None
        if level:                                     # twice as wide until TEMPLATE_FIRST frames have set the level
            recent = np.array(level[-TEMPLATE_KEEP:])
            mid = float(np.median(recent))
            k = TEMPLATE_DROP * (1 if len(level) >= TEMPLATE_FIRST else 2)
            lvl = (mid, mid - k * max(1.4826 * float(np.median(np.abs(recent - mid))), TEMPLATE_SPREAD))
        if score >= floor and (lvl is None or score >= lvl[1]):
            new = np.array([x, y])
            vel = 0.5 * vel + 0.5 * (new - pos) / gap if gap == 1 else v0.copy()
            pos, s, last = new, sk, n
            held[n] = (x, y, box["w"] * sk, box["h"] * sk, sk, score)
            level.append(score)
            if len(level) > TEMPLATE_FIRST and score >= lvl[0]:
                th, tw = tpl.shape
                tpl = (1 - TEMPLATE_REFRESH) * tpl + TEMPLATE_REFRESH * _sample(g, x, y, tw, th, sk * q)
        elif abs(n - last) >= wait:
            break
    return held, looked, False


def _tie(passes, marks_at):
    """Each mark's outline is its own: its centroid and its box sit a little differently on the object from another
    mark's (a soft edge at another zoom, against another sky: on clip D the pass from one mark arrived 6 px from the
    next mark's centroid on a box 198 px wide). Where the forward pass from mark a and the backward pass from the next
    mark b hold frames in common, b's reference is tied to a's: the median offset between the two passes, in b's box
    widths, and the median ratio of their box widths. Chained from the first mark, every mark tied to it gives positions
    and boxes in the first mark's terms. Returns ({mark: (dx, dy, ratio)}, {mark: frames shared with the pass before,
    0 where none: that mark keeps its own reference, and so do the marks after it, tied to it})."""
    ns = sorted(marks_at)
    tie, shared_n = {ns[0]: (0.0, 0.0, 1.0)}, {}
    for a, b in zip(ns, ns[1:]):
        fwd, back = passes.get((a, b), {}), passes.get((b, a), {})
        shared = [n for n in fwd if n in back and a < n < b]
        shared_n[b] = len(shared)
        if not shared:
            tie[b] = (0.0, 0.0, 1.0)
            continue
        dx = float(np.median([(fwd[n][0] - back[n][0]) / back[n][2] for n in shared]))
        dy = float(np.median([(fwd[n][1] - back[n][1]) / back[n][2] for n in shared]))
        r = float(np.median([fwd[n][2] / back[n][2] for n in shared]))
        ca = tie[a]
        tie[b] = (dx + ca[0] * r, dy + ca[1] * r, r * ca[2])
    return tie, shared_n


def _merge_template(passes, marks_at, n_lo, n_hi):
    """(track, source, boxes, arrivals, tied) from the passes, as `assemble` joins the spot link's: between two marks the
    forward pass from the earlier and the backward from the later; where both hold a frame and agree (TEMPLATE_AGREE)
    it is "template", where they do not, "disputed", and the nearer mark's is kept; before the first mark the backward
    pass from it, after the last the forward one. Every pass's positions and boxes are first put in the first mark's
    terms where its mark is tied to it (`_tie`). `arrivals` are as the passes found them: how far the forward pass from
    one mark lands from the next mark's own centroid."""
    ns = sorted(marks_at)
    tie, tied = _tie(passes, marks_at)
    w_first = marks_at[ns[0]]["w"]

    def conv(m, rec):
        dx, dy, r = tie[m]
        return (rec[0] + dx * rec[2], rec[1] + dy * rec[2], rec[2] * r, rec[3] * r, rec[2] * r / w_first, rec[5])
    track, source, boxes = {}, {}, {}
    arrivals = {}

    def put(n, rec, how):
        if n_lo <= n <= n_hi and source.get(n) != "disputed":
            track[n], boxes[n], source[n] = (rec[0], rec[1]), rec, how

    for a, b in zip(ns, ns[1:]):
        fwd, back = passes[(a, b)], passes[(b, a)]
        arrivals[b] = (float(np.hypot(fwd[b][0] - marks_at[b]["cx"], fwd[b][1] - marks_at[b]["cy"])) if b in fwd else None)
        for n in range(a, b + 1):
            f, k = fwd.get(n), back.get(n)
            f, k = f and conv(a, f), k and conv(b, k)
            if f and k:
                tol = max(TEMPLATE_AGREE[0], TEMPLATE_AGREE[1] * min(f[2], f[3]))
                same = np.hypot(f[0] - k[0], f[1] - k[1]) <= tol
                put(n, f if n - a <= b - n else k, "template" if same else "disputed")
            elif f or k:
                put(n, f or k, "template")
    for n, rec in passes.get((ns[0], None), {}).items():
        if n not in track:
            put(n, conv(ns[0], rec), "template")
    for n, rec in passes.get((ns[-1], None, "on"), {}).items():
        if n not in track:
            put(n, conv(ns[-1], rec), "template")
    for n in ns:                                   # a mark's own frame is its own box (in the first mark's terms, where tied)
        b = marks_at[n]
        if n_lo <= n <= n_hi:
            rec = conv(n, (b["cx"], b["cy"], b["w"], b["h"], 1.0, 1.0))
            track[n], source[n], boxes[n] = (rec[0], rec[1]), "template", rec
    return track, source, boxes, arrivals, tied


def _scale_errors(passes, marks_at, scales):
    """Each frame's scale's error (method section 120): ({frame: error, in the scale's own units}, how). Two readings of
    it, the larger kept. The passes' disagreement: where the forward pass from one mark and the backward pass from the
    next both hold a frame, each has followed the object's size from its own mark, the one from before and the other from
    after, so their log ratio's spread about its median (1.4826 MAD over every frame both hold, the median taken out mark
    by mark, as `_tie` takes it out), over sqrt 2, is one pass's error -- its slow wander as well as its jitter; one number
    for the track. And the scale's own jitter round each frame: its log's second differences over the held frames
    TEMPLATE_JITTER either side, 1.4826 MAD over sqrt 6 -- where something passes in front of the object, more than the
    passes' spread. Where no frame is held by two passes (one mark, or marks never tied) the jitter alone, and `how`
    says so: the wander is then not measured."""
    ns = sorted(marks_at)
    res = []
    for a, b in zip(ns, ns[1:]):
        fwd, back = passes.get((a, b), {}), passes.get((b, a), {})
        d = np.array([np.log(fwd[n][2] / back[n][2]) for n in fwd if n in back and a < n < b])
        if len(d):
            res.append(d - np.median(d))
    shared = int(sum(len(d) for d in res))
    wander = None
    if res:
        r = np.concatenate(res)
        wander = float(1.4826 * np.median(np.abs(r - np.median(r))) / np.sqrt(2.0))
    fr = sorted(scales)
    L = {n: float(np.log(scales[n])) for n in fr}
    d2 = {n: L[n + 1] - 2 * L[n] + L[n - 1] for n in fr if n - 1 in L and n + 1 in L}
    allj = np.array(list(d2.values()))
    whole = float(1.4826 * np.median(np.abs(allj - np.median(allj))) / np.sqrt(6.0)) if len(allj) else 0.0
    out = {}
    for n in fr:
        near = np.array([v for m, v in d2.items() if abs(m - n) <= TEMPLATE_JITTER])
        j = float(1.4826 * np.median(np.abs(near - np.median(near))) / np.sqrt(6.0)) if len(near) >= 3 else whole
        out[n] = max(j, wander or 0.0) * scales[n]
    how = dict(wander=wander, shared_frames=shared, jitter=whole)
    return out, how


def follow_by_template(clip, marks, lo_end, hi_end, stop, base, max_gap=40, dark=None):
    """The link's third way: each mark's own picture followed frame by frame, for an object wider than a spot that the
    camera holds while the scene sweeps past it (method section 108). A generator of `Link`s like `link_from_marks`, whose
    last has `.done`; it yields nothing, and returns why, where a mark has no outline under it (`object_box`) or no
    square of background is left to measure the floor on.

    From each mark: its outline's box (`object_box`) and the frame under it grown by TEMPLATE_PAD (`_template_of`);
    the floor, from the null (`template_null` on every marked frame, `_floor_of`); then passes both ways between
    neighbouring marks, back from the first and on from the last (`_template_pass`, the velocity the marks give), joined
    as the spot link's are (`_merge_template`). Every mark is a seed: an object lost behind something is taken up again
    by the pass from the next mark, back toward the loss. Each frame's box and score go with the track."""
    ns = sorted(n for n in marks if lo_end <= n <= hi_end)
    if not ns:
        return f"no mark lies on frames {lo_end}-{hi_end}"
    at, tpls, nulls = {}, {}, []
    for n in ns:
        g = clip.grey(n)
        box, why = object_box(g, marks[n], dark)
        if box is None:
            return f"on frame {n}, {why}"
        at[n], tpls[n] = box, _template_of(g, box)
        nulls += template_null(g, tpls[n][0], box, tpls[n][1])
    darks = {b["dark"] for b in at.values()}
    if len(darks) > 1:
        return ("the marks are on things of opposite shade, darker than the sky round them on some frames and brighter on "
                "others. Are they on the same object?")
    floor, n_null = _floor_of(nulls)
    if floor is None:
        return ("the object fills the marked frames. No background is left beside it to measure how well the template "
                "matches nothing")
    dark = darks.pop()
    yield Link("template", f"Following its own picture from {len(ns)} mark{'s' if len(ns) != 1 else ''}…", n_lo=ns[0],
               n_hi=ns[0], **base)
    v = {(a, b): ((at[b]["cx"] - at[a]["cx"]) / (b - a), (at[b]["cy"] - at[a]["cy"]) / (b - a)) for a, b in zip(ns, ns[1:])}
    passes, looked, stopped = {}, set(ns), False
    plan = [((a, b), a, b, v[(a, b)]) for a, b in zip(ns, ns[1:])] + [((b, a), b, a, v[(a, b)]) for a, b in zip(ns, ns[1:])]
    plan += [((ns[0], None), ns[0], lo_end, v[(ns[0], ns[1])] if len(ns) > 1 else None),
             ((ns[-1], None, "on"), ns[-1], hi_end, v[(ns[-2], ns[-1])] if len(ns) > 1 else None)]
    for key, start, to, vel in plan:
        tpl, q = tpls[start]
        held, seen, stopped = _template_pass(clip, start, at[start], tpl, to, floor, max_gap, vel, stop, q)
        passes[key] = held
        looked.update(seen)
        if stopped:
            break
        yield Link("template", f"Following its own picture: {len(set().union(*passes.values()))} frames so far",
                   n_lo=min(looked), n_hi=max(looked), **base)
    for key, *_ in plan:
        passes.setdefault(key, {})
    track, source, boxes, arrivals, tied = _merge_template(passes, at, lo_end, hi_end)
    res = _residuals(track, {n: marks[n] for n in ns})
    a, b = min(track), max(track)
    on, back = passes[(ns[-1], None, "on")], passes[(ns[0], None)]
    lost_at = max(on) if on and not stopped and max(on) < hi_end else None
    lost_before = min(back) if back and not stopped and min(back) > lo_end else None
    scores = {n: rec[5] for n, rec in boxes.items()}
    scales = {n: rec[4] for n, rec in boxes.items()}
    errs, err_how = _scale_errors(passes, at, scales)
    size = float(np.median([np.sqrt(rec[2] * rec[3]) for rec in boxes.values()]))
    link = Link("done", "", track=track, source=source, arrivals=arrivals, residuals=res, n_lo=min(looked), n_hi=max(looked),
                lost_at=lost_at, lost_before=lost_before, stopped=stopped, size=round(size, 1), dark=dark, done=True,
                follow="template", boxes={n: (rec[2], rec[3]) for n, rec in boxes.items()}, scores=scores,
                scales=scales, scale_errs=errs,
                template=dict(floor=floor, null_windows=n_null, scale_error=err_how,
                              null_quantile=TEMPLATE_NULL_Q if n_null >= 1.0 / (1.0 - TEMPLATE_NULL_Q) else 1.0,
                              boxes_at_marks={n: [round(at[n]["w"], 1), round(at[n]["h"], 1)] for n in ns},
                              tied=tied,
                              level=(float(np.median([sc for n, sc in scores.items() if n not in at]))
                                     if len(scores) > len(at) else None)),
                floor=floor, **base)
    link.say = _template_summary(link, a, b)
    yield link
    return None


def _template_summary(link, a, b):
    """The template link in a few short sentences, for a status line or a terminal, as `_summary` says the spot link's."""
    k = len(link.residuals)
    lost = [n for n in range(a, b + 1) if n not in link.track]
    runs = []
    for n in lost:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    sc = [link.scales[n] for n in sorted(link.scales)]
    w0, h0 = link.template["boxes_at_marks"][min(link.marks)]
    said = [f"Followed by its own picture, not as a spot: {len(link.track)} of {b - a + 1} frames linked, {a}–{b}",
            f"The object is {'dark' if link.dark else 'bright'}, {w0:.0f} by {h0:.0f} pixels at the first mark",
            (f"Its size in the picture changes from {min(sc):.2f} to {max(sc):.2f} times that" if max(sc) / min(sc) > 1.05 else
             "Its size in the picture holds")]
    if lost:
        said.append(f"It is hidden or gone on {len(lost)} frame{'s' if len(lost) != 1 else ''}, in {len(runs)} "
                    f"stretch{'es' if len(runs) != 1 else ''}; the longest is {max(r[1] - r[0] + 1 for r in runs)}")
    said.append(f"The track passes within {max(v for v in link.residuals.values() if v is not None):.1f} pixels of "
                + ("the mark" if k == 1 else f"all {k} marks"))
    if link.arrivals:
        missed = [n for n, d in link.arrivals.items() if d is None]
        said.append(f"Followed on from the mark before, it does not reach the mark on frame {', '.join(map(str, missed))}" if missed else
                    f"Followed on from each mark, it comes within {max(link.arrivals.values()):.1f} pixels of the next")
    d = link.disputed()
    if d:
        said.append(f"On {len(d)} frame{'s' if len(d) != 1 else ''} ({d[0]}–{d[-1]}) the passes from two marks do not agree: "
                    "look at those")
    if link.stopped:
        said.append("It was stopped before it had finished")
    else:
        said.append((f"Going back, it was lost before frame {link.lost_before}" if link.lost_before is not None else
                     f"It looked back as far as frame {link.n_lo}")
                    + (f"; going on, it was lost after frame {link.lost_at}" if link.lost_at is not None else
                       f"; it looked on as far as frame {link.n_hi}"))
    return ". ".join(said) + "."


# ---- the link ---------------------------------------------------------------------------
def _dist(p, q):
    return float(np.hypot(p[0] - q[0], p[1] - q[1]))


def object_response(at_marks, marks, tol=6.0):
    """(response, floor): how strongly the object answers the detector at the weakest of its
    marks -- the strongest spot within `tol` of each mark, the weakest of those -- and the
    weakest spot a link from them takes, LIKE times that and never under MIN_RESP. With no
    spot near any mark, (None, MIN_RESP): nothing to be like, so nothing is held to it."""
    near = [max((q[2] for q in c if np.hypot(q[0] - marks[n][0], q[1] - marks[n][1]) <= tol), default=None)
            for n, c in at_marks.items()]
    near = [v for v in near if v is not None]
    if not near:
        return None, MIN_RESP
    return float(min(near)), max(MIN_RESP, LIKE * float(min(near)))


def gate_for(v):
    """link_track's gate for a pass whose velocity the marks give: GATE[0] px about the
    prediction, and for each frame the object is not seen on, SHARE of its own speed
    more -- never more than GATE[1], link_track's own, which was made for a tracker that
    did not know the velocity. From one mark it does not know it either (v is None), and
    the gate is link_track's."""
    return GATE if v is None else (GATE[0], min(GATE[1], SHARE * float(np.hypot(*v))))


def _bin(x, y, tol=STAYS_PUT_BIN):
    return int(np.floor(x / tol)), int(np.floor(y / tol))


class Places:
    """Where the spots fall on the screen, frame by frame: for each STAYS_PUT_BIN-px cell (`_bin`), on how many frames a
    spot fell in it or in one of the eight cells round it -- a frame's cells, dilated by one, added to a count. A link
    adds each frame as the detector gives it (`add`), so asking which places stay put (`stays_put`) costs a comparison,
    however many frames and spots there are."""

    def __init__(self, W=0, H=0, tol=STAYS_PUT_BIN):
        self.tol, self.frames = tol, 0
        self.count = np.zeros((int(H // tol) + 2, int(W // tol) + 2), np.int32)      # grows to hold any spot

    @classmethod
    def of(cls, cands, n_lo, n_hi, tol=STAYS_PUT_BIN):
        """The places of candidates {frame: [(x, y, response)]} on the frames n_lo..n_hi (all of them count)."""
        places = cls(tol=tol)
        for n in range(n_lo, n_hi + 1):
            places.add(cands.get(n, ()))
        return places

    def add(self, cs, floor=0.0):
        """One frame's candidates: those answering at least `floor` (every spot like the object, not only those a link
        keeps: the "N" of 2026-10-26 was a spot on 429 of 538 frames, among the 25 strongest on 97)."""
        cells = np.array([_bin(q[0], q[1], self.tol) for q in cs if q[2] >= floor], int).reshape(-1, 2)
        if not len(cells):
            return
        self.frames += 1
        cells = cells[(cells >= 0).all(1)]
        need = (int(cells[:, 1].max(initial=0)) + 2, int(cells[:, 0].max(initial=0)) + 2)
        if need[0] > self.count.shape[0] or need[1] > self.count.shape[1]:
            grown = np.zeros((max(need[0], self.count.shape[0]), max(need[1], self.count.shape[1])), np.int32)
            grown[:self.count.shape[0], :self.count.shape[1]] = self.count
            self.count = grown
        h, w = self.count.shape
        occ = np.zeros((h, w), bool)
        occ[cells[:, 1], cells[:, 0]] = True
        self.count += ndimage.binary_dilation(occ, np.ones((3, 3), bool))

    def stays_put(self, share=STAYS_PUT_SHARE, at_least=STAYS_PUT_MIN, most=STAYS_PUT_MOST):
        """{cell}: the cells that, with the eight round them, held a spot on at least `share` of the frames that had any
        (and `at_least` of them) -- places where something stays put while the frames go by, whatever moves past. A
        glyph puts its spots on several strokes a few px apart, so a place is a cell and its neighbours. Where more than
        `most` of the screen's cells would stay put (a busy texture held still), none is said to: the idea means nothing
        there."""
        if self.frames < at_least:
            return set()
        ys, xs = np.nonzero(self.count >= max(at_least, share * self.frames))
        if len(xs) > max(50, most * self.count.size):
            return set()
        return set(zip(xs.tolist(), ys.tolist()))


def _off_spots(cs, spots, keep_xy, tol=STAYS_PUT_BIN):
    """The candidates `cs` less those in or beside a cell of `spots` (`stays_put`), except within tol px of `keep_xy` (the
    pass's mark). Beside, too: the "N"'s lower stroke was one cell from the cells that held, its own just short."""
    def on(q):
        bx, by = _bin(q[0], q[1], tol)
        return any((bx + i, by + j) in spots for i in (-1, 0, 1) for j in (-1, 0, 1))
    return [q for q in cs if np.hypot(q[0] - keep_xy[0], q[1] - keep_xy[1]) <= tol or not on(q)]


def _link_held(cands, n0, n1, seed, velocity, max_gap=40, gate=GATE, hold_max=None):
    """`forensics.link_track` for a pass whose velocity the marks give. Frame to frame it is that linker: the
    nearest spot to the prediction, inside the gate, and the velocity half-updated by the step. Over a gap --
    the object not seen on the frame before -- the prediction runs from the last spot at the marks' velocity,
    the gate never opens past `hold_max` px, and once the object is found again the velocity is the marks'
    once more, not the jump's. See the module's last paragraph for the clip that needed it."""
    hold_max = HOLD_MAX if hold_max is None else hold_max             # read when called: a test turns it off
    trk, last = {}, tuple(seed)
    v0 = np.asarray(velocity, float)
    vel = v0.copy()
    for n in range(n0, n1 + 1):
        if n < seed[0]:
            continue
        cs = cands.get(n, [])
        if not cs:
            continue
        if n - last[0] > max_gap:
            break
        gap = max(n - last[0], 1)
        pred = np.array(last[1:3]) + (vel if gap == 1 else v0) * (n - last[0])
        d = [np.hypot(c[0] - pred[0], c[1] - pred[1]) for c in cs]
        c = cs[int(np.argmin(d))]
        if min(d) > min(gate[0] + gate[1] * gap, hold_max):
            continue
        if n > last[0]:
            vel = 0.5 * vel + 0.5 * (np.array(c[:2]) - np.array(last[1:3])) if gap == 1 else v0.copy()
        trk[n] = (c[0], c[1])
        last = (n, c[0], c[1])
    return trk


def _pass(cands, a, b, xy, v, max_gap, spots=()):
    """`link_track` from a mark on frame a toward frame b, whichever way in time
    that is, cut where it first loses the object for max_gap frames. Backward is
    the same linker on the frames in reverse, with the velocity reversed. The spots
    that stay put on the screen with no mark on them (`spots`, `assemble`'s) are not
    candidates. With a velocity from the marks the pass holds its line over a gap
    (`_link_held`); from one mark it has none, and is link_track's."""
    step = 1 if b >= a else -1
    have = {step * n: (_off_spots(cands[n], spots, xy) if spots else cands[n])
            for n in range(min(a, b), max(a, b) + 1) if n in cands}
    if v is None:
        trk = vf.link_track(have, step * a, step * b, (step * a, *xy), (0.0, 0.0), max_gap=max_gap, gate=gate_for(v))
    else:
        trk = _link_held(have, step * a, step * b, (step * a, *xy), (step * v[0], step * v[1]), max_gap=max_gap,
                         gate=gate_for(v))
    out, last = {}, step * a
    for n in sorted(trk):
        if n - last > max_gap:                       # what follows is link_track starting again on something else
            break
        out[step * n], last = trk[n], n
    return out


def assemble(cands, marks, n_lo, n_hi, max_gap=40, agree=1.0, places=None):
    """(track, source, arrivals) from candidates on the frames n_lo..n_hi and the marks.

    Only that range is used, and it is taken to be complete: a pass over missing
    frames would see a gap, and link_track widens its gate with the gap. `places`
    (`Places`, of every spot as strong as the object) finds the places that stay put
    on the screen; without it, the candidates' own."""
    ns = sorted(marks)
    track, source, arrivals = {}, {}, {}
    centre = lambda c: ((c[0] + 0.5) * STAYS_PUT_BIN, (c[1] + 0.5) * STAYS_PUT_BIN)
    places = places if places is not None else Places.of(cands, n_lo, n_hi)
    spots = {c for c in places.stays_put()          # no mark on it: not the object (STAYS_PUT_MARK)
             if all(_dist(centre(c), xy) > STAYS_PUT_MARK for xy in marks.values())}

    def put(n, xy, how):
        if source.get(n) != "disputed":
            track[n], source[n] = xy, how

    def v_between(a, b):
        return ((marks[b][0] - marks[a][0]) / (b - a), (marks[b][1] - marks[a][1]) / (b - a))

    for a, b in zip(ns, ns[1:]):
        if a > n_hi or a < n_lo:
            continue
        v = v_between(a, b)
        fwd = _pass(cands, a, min(b, n_hi), marks[a], v, max_gap, spots)
        back = _pass(cands, b, a, marks[b], v, max_gap, spots) if b <= n_hi else {}
        if b <= n_hi:
            arrivals[b] = _dist(fwd[b], marks[b]) if b in fwd else None
        for n in range(a, min(b, n_hi) + 1):
            f, k = fwd.get(n), back.get(n)
            if f and k:
                same = _dist(f, k) <= agree
                put(n, f if same or n - a <= b - n else k, "both" if same else "disputed")
            elif f or k:
                put(n, f or k, "forward" if f else "backward")
    first, last = ns[0], ns[-1]
    v0 = v_between(ns[0], ns[1]) if len(ns) > 1 else None          # one mark: no velocity, and no speed to gate by
    v1 = v_between(ns[-2], ns[-1]) if len(ns) > 1 else None
    end_gap = min(max_gap, END_GAP)
    head = _pass(cands, first, n_lo, marks[first], v0, end_gap, spots) if n_lo <= first <= n_hi else {}
    tail = _pass(cands, last, n_hi, marks[last], v1, end_gap, spots) if n_lo <= last <= n_hi else {}
    for n, xy in head.items():
        if n not in track:
            put(n, xy, "both" if n == first and n in tail else "backward")
    for n, xy in tail.items():
        if n not in track:
            put(n, xy, "forward")
    return track, source, arrivals, head, tail


def _residuals(track, marks):
    return {n: (_dist(track[n], xy) if n in track else None) for n, xy in sorted(marks.items())}


MASKS = ("Working out which parts of the picture never change, such as words on the screen. "
         "This is done once for each video…")


def _summary(link, kind, max_gap):
    """The link in a sentence, for whoever is looking at it -- at a window, or in a terminal -- in plain words."""
    if not link.track:
        return (f"the object was never found, looking for {kind}: no spot came close enough to where the marks "
                f"said it would be, on frames {link.n_lo}–{link.n_hi}")
    ns, res = sorted(link.marks), link.residuals
    a, b = min(link.track), max(link.track)
    w = link.worst()
    parts = [f"{len(link.track)} of {b - a + 1} frames linked, {a}–{b}, looking for {kind}",
             "one mark has no track under it" if w is None else
             f"the track passes within {w:.1f} pixels of {'the mark' if len(res) == 1 else f'all {len(res)} marks'}"]
    if link.arrivals:
        missed = [n for n, d in link.arrivals.items() if d is None]
        parts.append(f"followed on from the mark before, it does not reach the mark on frame {', '.join(map(str, missed))}" if missed else
                     f"followed on from each mark, it comes within {max(link.arrivals.values()):.1f} pixels of the next mark")
    d = link.disputed()
    if d:
        parts.append(f"on {len(d)} frame{'s' if len(d) != 1 else ''} ({d[0]}–{d[-1]}) following forward and following "
                     "backward do not agree: look at those")
    if link.passed:
        parts.append(passed_said(link))
    parts.append(f"going back, the object was lost before frame {link.lost_before}" if link.lost_before is not None else
                 f"looked back as far as frame {link.n_lo}")
    parts.append(f"going on, it was lost after frame {link.lost_at}" if link.lost_at is not None else
                 f"looked on as far as frame {link.n_hi}")
    if link.stopped:
        parts.append("stopped before it had finished")
    return "; ".join(parts)


def _said(picking, base, stop):
    """`pick_inward`'s choice as the `Link`s a caller is shown; its value returned. Asked to stop, it keeps no marks."""
    sweep = []
    while True:
        try:
            say, sweep = next(picking)
        except StopIteration as found:
            return found.value
        yield Link("scale", say, sweep=list(sweep), **base)
        if stop():
            return None, None, sweep, {}, {}


def link_from_marks(clip, marks, masks=None, rows=None, n_lo=None, n_hi=None, size=None, dark=None,
                    sizes=SIZES, tol=6.0, procs=None, max_gap=40, stop=None, cache=None, follow=None):
    """Hand marks {frame: (x, y)} -> an automatic track through all of them, and beyond both ends.

    A generator of `Link`s; the last has `.done`. Give `size` to skip the
    choice of detector (and `dark`, else bright). `stop` is a callable polled
    between frames. `procs=0` runs the detector inline. `cache` is a dict the
    candidates are kept in, {(frame, size, dark): [...]}: hand the same one back
    and linking again after another mark runs the detector on new frames only.
    n_lo and n_hi bound the search; the clip's window by default.

    `follow` chooses the way: None (or "spot") as always, a spot size from the
    marks and else the marks' motion; "template", the object's own picture
    (`follow_by_template`) and nothing else; "auto", the spot and the motion
    first and the object's own picture where both of them decline."""
    if follow not in FOLLOW:
        raise ValueError(f"follow={follow!r}: it is one of {', '.join(str(f) for f in FOLLOW)}")
    stop = stop or (lambda: False)
    ns = sorted(marks)
    if not ns:
        yield Link("done", "No marks yet. Linking starts from a mark.", done=True)
        return
    cache = {} if cache is None else cache
    lo_end, hi_end = int(max(n_lo or clip.n0, clip.n0)), int(min(n_hi or clip.n1, clip.n1))
    base = dict(marks=dict(marks))

    if masks is None:
        yield Link("masks", MASKS, **base)
        masks = vf.static_masks(clip)
    base["masks"] = masks

    if follow == "template":
        why_not = yield from follow_by_template(clip, marks, lo_end, hi_end, stop, base, max_gap, dark)
        if why_not is not None:
            yield Link("done", f"It could not be followed by its own picture. {why_not[:1].upper() + why_not[1:]}. Nothing was "
                       "linked.", done=True, **base)
        return

    nprocs = default_procs() if procs is None else procs
    workers = _Workers(clip, masks, rows, nprocs)
    try:
        sweep = []
        if size is None:
            yield Link("scale", "choosing the spot size from your marks…", **base)
            picking = pick_detector(workers, marks, sizes, tol, cache=cache)
            try:
                while True:
                    say, sweep = next(picking)
                    yield Link("scale", say, sweep=list(sweep), **base)
                    if stop():
                        yield Link("done", "stopped while choosing the spot size", sweep=list(sweep), stopped=True,
                                   done=True, **base)
                        return
            except StopIteration as found:
                size, dark, sweep = found.value
            if size is None:
                why_not = yield from follow_by_motion(clip, marks, masks, rows, lo_end, hi_end, stop, base, sweep,
                                                        first=[n for n in ends_of(marks) if at_edge(clip, marks[n], sizes)])
                if why_not is None:
                    return
                why_tpl = None
                if follow == "auto":                    # the spot and the motion both decline: its own picture
                    why_tpl = yield from follow_by_template(clip, marks, lo_end, hi_end, stop, base, max_gap, dark)
                    if why_tpl is None:
                        return
                # Last, and only where nothing above follows it: the end marks at the picture's edge, where no spot can be
                # found, passed over (`pick_inward`). What was linked before is linked as it was
                size, dark, sweep, used, passed = yield from _said(pick_inward(workers, clip, marks, sizes, tol, cache), base, stop)
                if not used:                            # asked to stop
                    yield Link("done", "stopped while choosing the spot size", sweep=list(sweep), stopped=True, done=True, **base)
                    return
                if size is None:
                    d, s, dist = min(sweep, key=lambda r: max(r[2]))
                    many = len(passed) > 1
                    said = [f"No spot size from {sizes[0]} to {sizes[-1]} pixels puts a spot within {tol:g} pixels of the marks, "
                            f"or a fifth of the size for the large sizes ({mark_gate(sizes[-1], tol):g} at {sizes[-1]}) (the "
                            f"closest was {max(dist):.0f} pixels away, at {s} pixels, {'dark' if d else 'bright'}).",
                            f"The mark{'s' if many else ''} on {_frames(passed)} {'were' if many else 'was'} passed over: too close "
                            "to the edge of the picture." if passed else "",
                            ends_said(workers, clip, used, sweep, sizes, tol, cache),
                            f"Nor could its motion be followed: {why_not}.",
                            f"Nor could it be followed by its own picture. {why_tpl[:1].upper() + why_tpl[1:]}." if why_tpl else "",
                            "Nothing was linked."]
                    yield Link("done", " ".join(w for w in said if w), sweep=sweep, done=True, **base)
                    return
                # From here the marks are the ones kept, so that no pass starts from one passed over or is held to it, and
                # the search ends before the nearest of those: past it, nothing says that what is found is the object
                marks, ns = used, sorted(used)
                lo_end = max([lo_end] + [n + 1 for n in passed if n < ns[0]])
                hi_end = min([hi_end] + [n - 1 for n in passed if n > ns[-1]])
                base.update(marks=dict(used), passed=passed)
        size, dark = float(size), bool(dark)
        at_marks = {n: c for n, _, _, c in workers.imap([(n, size, dark) for n in ns if lo_end <= n <= hi_end], cache)}
        resp, floor = object_response(at_marks, marks, mark_gate(size, tol))
        base.update(size=size, dark=dark, sweep=sweep, object_response=resp, floor=floor)
        kind = f"{'dark' if dark else 'bright'} spots {size:g} pixels wide"

        cands, places = {}, Places(getattr(clip, "W", 0), getattr(clip, "H", 0))
        state = dict(lo=ns[0], hi=ns[0] - 1, lost_at=None, lost_before=None, stopped=False)
        block = max(nprocs, 4)

        def path(n):
            """Where the marks say the object is on frame n, between two of them; None outside them."""
            if not ns[0] <= n <= ns[-1]:
                return None
            a = max(m for m in ns if m <= n)
            b = min(m for m in ns if m >= n)
            u = 0.0 if a == b else (n - a) / (b - a)
            return (marks[a][0] + u * (marks[b][0] - marks[a][0]), marks[a][1] + u * (marks[b][1] - marks[a][1]))

        def keep(n, c):
            """The frame's strongest spots, and between two marks the weaker ones near their path too --
            all of them answering at least `floor`, like the object."""
            p = path(n) if NEAR else None
            more = [] if p is None else [q for q in c[vf.N_STRONG:] if np.hypot(q[0] - p[0], q[1] - p[1]) <= NEAR]
            return [q for q in c[:vf.N_STRONG] + more if q[2] >= floor]

        def snapshot(stage="linking", say=None):
            track, source, arrivals, head, tail = assemble(cands, marks, state["lo"], state["hi"], max_gap, places=places)
            link = Link(stage, "", track=track, source=source, arrivals=arrivals, residuals=_residuals(track, marks),
                        n_lo=state["lo"], n_hi=state["hi"], lost_at=state["lost_at"], lost_before=state["lost_before"],
                        stopped=state["stopped"], done=stage == "done", **base)
            link.say = say or _summary(link, kind, max_gap)
            return link, head, tail

        def run(frames):
            """The detector on these frames, in this order; False if asked to stop."""
            for n, _, _, c in workers.imap([(k, size, dark) for k in frames], cache):
                if n not in cands:
                    places.add(c, floor)                   # every spot like the object, for the places that stay put
                cands[n] = keep(n, c)
                state["lo"], state["hi"] = min(state["lo"], n), max(state["hi"], n)
                if stop():
                    state["stopped"] = True
                    return False
            return True

        # 1. between the first mark and the last, where every frame has a mark on each side of it
        going = True
        for k in range(ns[0], ns[-1] + 1, block):
            going = run(range(k, min(k + block, ns[-1] + 1)))
            if not going:
                break
            yield snapshot(say="Between marks")[0]
        # 2. on from the last mark, until the object is lost or the clip ends
        k = ns[-1] + 1
        while going and k <= hi_end:
            going = run(range(k, min(k + block, hi_end + 1)))
            k = state["hi"] + 1
            link, _, tail = snapshot(say="Linking forward")
            last = max(tail) if tail else ns[-1]
            if state["hi"] - last >= min(max_gap, END_GAP):
                state["lost_at"] = last
                break
            if going:
                yield link
        # 3. back from the first mark, the same way
        k = ns[0] - 1
        while going and k >= lo_end:
            going = run(range(k, max(k - block, lo_end - 1), -1))
            k = state["lo"] - 1
            link, head, _ = snapshot(say="Linking backward")
            first = min(head) if head else ns[0]
            if first - state["lo"] >= min(max_gap, END_GAP):
                state["lost_before"] = first
                break
            if going:
                yield link
        link = snapshot("done")[0]
        if link.disputed() and hasattr(clip, "rgb"):                         # (a replay has no frames to look at)
            lo, hi = min(link.track), max(link.track)
            link.defects_from = lambda: vf.defect_map(clip, masks, rows, n0=lo, n1=hi)["defects"]
        yield link
    finally:
        workers.close()


def marks_here(out_prefix, given=None):
    """A sentence, when a command is about to track blind (or with no track) and `mark` has already
    saved marks in the case directory: `<tag>_marks.json`, which `--marks` links from. None when
    there is none, or it was given. The agent on PR135 (item 20) ran `layers --auto-track`, which
    took the island's hot building, with a marks file beside it. The marks are not taken without
    being asked for: which marks a measurement rests on is the caller's to say."""
    path = Path(f"{out_prefix}_marks.json")
    if given or not path.exists():
        return None
    return f"{path} holds marks from `mcdonald mark`: --marks {path} links the track from them instead"


def track_from_marks(clip, marks, say=None, **kw):
    """`link_from_marks` run to its end, for a command or a script. `say` is called
    with a line each time the stage changes, and with the summary."""
    last, stage = None, None
    for last in link_from_marks(clip, marks, **kw):
        if say and (last.stage != stage or last.done):
            say(last.say)
        stage = last.stage
    return last


def track_from_marks_file(clip, marks_json, out_prefix, cls="object", say=print, **kw):
    """For a command's `--marks FILE`: the track of `link_from_marks_file`, or None with
    the reason said."""
    link = link_from_marks_file(clip, marks_json, out_prefix, cls, say, **kw)
    return link.track if link else None


def link_from_marks_file(clip, marks_json, out_prefix, cls="object", say=print, **kw):
    """For a command's `--marks FILE`: the link, run to its end, and its track and
    strip written beside the command's other results. Returns the Link -- its track,
    and the detector's size and polarity that the marks chose, which whatever looks at
    the object's pixels next has to be told -- or None with the reason said."""
    from .mark import MarkSet
    ms = MarkSet(Path(marks_json).stem, clip.video, clip.fps).load(marks_json)
    marks = {n: xy for n, xy in ms.marks.get(cls, {}).items() if clip.n0 <= n <= clip.n1}
    if not marks:
        say(f"--marks: {marks_json} has no '{cls}' marks on frames {clip.n0}-{clip.n1}")
        return None
    kinds = [ms.kind(cls, n) for n in marks if ms.how_of(cls, n)]
    say(f"--marks: linking from {len(marks)} mark{'s' if len(marks) != 1 else ''} on "
        f"{', '.join(map(str, sorted(marks)))}"
        + (f" ({len(kinds)} not placed by hand: {', '.join(f'{kinds.count(k)} {k}' for k in sorted(set(kinds)))})" if kinds else ""))
    link = track_from_marks(clip, marks, say=lambda line: say(f"  {line}"), **kw)
    if not link.track:
        return None
    path, strip = save_track(clip, link, out_prefix, cls, how={n: ms.how_of(cls, n) for n in marks}, video=ms.video)
    say(f"wrote {path}. CHECK {strip} before trusting it.")
    return link


def arrivals_of(track_csv):
    """{marked frame: px at which the link from the mark before arrived, None where it did not reach it}, as a link's
    own track file says in its header (`save_track`: "the forward link from the mark before arrives at -- ..."), or
    None for a track from anywhere else. For a case measured from a link made earlier (the window's), which has the
    file and not the Link: `stages.seams` reads where the marks of objects made one meet."""
    import re
    try:
        with open(track_csv, encoding="utf-8") as f:
            head = [ln for ln in f if ln.startswith("#")]
    except OSError:
        return None
    for ln in head:
        if ln.startswith("# the forward link from the mark before arrives at -- "):
            out = {}
            for n, d in re.findall(r"(\d+): (does not reach it|[0-9.]+ px)", ln):
                out[int(n)] = None if d.startswith("does") else float(d.split()[0])
            return out
    return None


def detector_of(track_csv):
    """(size, dark) as a link's own track file says them in its header (`write_track_csv`), or None for a track from
    anywhere else."""
    import re
    try:
        with open(track_csv, encoding="utf-8") as f:
            head = [ln for ln in f if ln.startswith("#")]
    except OSError:
        return None
    for ln in head:
        m = re.search(r"source_candidates\(size=([0-9.]+), dark=(True|False)", ln)
        if m:
            return float(m.group(1)), m.group(2) == "True"
        m = re.search(r"followed by its motion .*; (dark|bright), about ([0-9.]+) px wide", ln)
        if m:
            return float(m.group(2)), m.group(1) == "dark"
        m = re.search(r"followed by its own picture .*; (dark|bright), its box about ([0-9.]+) px on the median frame", ln)
        if m:
            return float(m.group(2)), m.group(1) == "dark"
    return None


def boxes_of(track_csv):
    """{frame: (w, h)}, the object's box on each frame, where the track file has one (a template link's `w_px` and
    `h_px` columns, `write_track_csv`); None for any other track."""
    import csv
    try:
        with open(track_csv, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(ln for ln in f if ln.strip() and not ln.startswith("#")))
    except (OSError, TypeError):
        return None
    if not rows or "w_px" not in rows[0] or "h_px" not in rows[0]:
        return None
    return {int(float(r["frame"])): (float(r["w_px"]), float(r["h_px"])) for r in rows if r["w_px"] not in ("", "nan")}


def template_of(track_csv):
    """{frame: (w, h, scale, scale_err)}, the object's box, its scale against the box at the first mark, and that scale's
    error, where the track file is a template link's (`write_track_csv`'s w_px, h_px, scale and scale_err columns;
    scale_err None in a file made before it was written, 2026-11-22); None for any other track. What the camera stage
    checks against the scene round the object (method section 120)."""
    import csv
    try:
        with open(track_csv, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(ln for ln in f if ln.strip() and not ln.startswith("#")))
    except (OSError, TypeError):
        return None
    if not rows or not {"w_px", "h_px", "scale"} <= set(rows[0]):
        return None
    num = lambda v: None if v in (None, "", "nan") else float(v)
    out = {int(float(r["frame"])): (float(r["w_px"]), float(r["h_px"]), float(r["scale"]), num(r.get("scale_err")))
           for r in rows if num(r["w_px"]) is not None and num(r["scale"]) is not None}
    return out or None


def detector_at_marks(clip, marks_json, masks, rows=None, cls="object", procs=None):
    """(size, dark): the spot size and polarity the marks choose (`pick_detector`), as a link from them would, with no link
    made: for a track given beside them that does not say its own. None where no spot sits at the marks. (An end mark at the
    picture's edge is not passed over here, as `link_from_marks` passes it over: IDEAS EM9.)"""
    from .mark import MarkSet
    ms = MarkSet(Path(marks_json).stem, getattr(clip, "video", "the clip"), clip.fps).load(marks_json)
    marks = {n: xy for n, xy in ms.marks.get(cls, {}).items() if clip.n0 <= n <= clip.n1}
    if not marks:
        return None
    workers = _Workers(clip, masks, rows, default_procs() if procs is None else procs)
    try:
        picking = pick_detector(workers, marks)
        while True:
            try:
                next(picking)
            except StopIteration as found:
                size, dark, _ = found.value
                return (float(size), bool(dark)) if size is not None else None
    finally:
        workers.close()


def save_track(clip, link, out_prefix, cls="object", how=None, video=None):
    """The automatic track and its strip, where every shell puts them: the window's 's',
    `mark --link` and a command's `--marks` write the same two files. (csv, strip).
    `video` names the clip in the header; a clip is not required to know (the linker asks
    only for n0, n1, W, H, fps, rgb and grey), so the MarkSet's is passed where there is one."""
    stem = f"{out_prefix}_autotrack" + ("" if cls == "object" else f"_{cls}")
    path = write_track_csv(f"{stem}.csv", link, video or getattr(clip, "video", "the clip"), clip.fps, how=how)
    if link.follow == "template" and link.boxes:       # crops wide enough for the object's box, each about 240 px on the page
        half = int(np.ceil(0.6 * max(max(w, h) for w, h in link.boxes.values())))
        half = max(24, half)
        vf.track_strip(clip, link.track, f"{stem}_strip.png", box=half, zoom=max(1, int(round(120 / half))))
    else:
        vf.track_strip(clip, link.track, f"{stem}_strip.png")
    return path, f"{stem}_strip.png"


def write_track_csv(path, link, video, fps, how=None):
    """The automatic track as a CSV the other commands read, saying where it came from.
    `how` is {marked frame: MarkSet.how_of}: a track seeded from marks that no hand placed
    says so in its first lines, because everything measured from it inherits that."""
    if not link or not link.track:
        return None
    not_hand = {n: h for n, h in (how or {}).items() if h}
    marks = ", ".join(f"{n} ({x:.2f}, {y:.2f})" for n, (x, y) in sorted(link.marks.items()))
    res = ", ".join(f"{n}: {'no link' if d is None else f'{d:.1f} px'}" for n, d in link.residuals.items())
    arr = ", ".join(f"{n}: {'does not reach it' if d is None else f'{d:.1f} px'}" for n, d in link.arrivals.items())
    d = link.disputed()
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(f"# automatic track on {Path(video).name}, linked from "
                f"{'hand marks' if not not_hand else 'marks'} by mcdonald.autolink\n")
        said = {}                                    # one line per reason, not one per mark: ten marks, one --why
        for n, h in sorted(not_hand.items()):
            said.setdefault(h, []).append(n)
        for h, ns in said.items():
            f.write(f"# the mark{'s' if len(ns) > 1 else ''} on frame{'s' if len(ns) > 1 else ''} {', '.join(map(str, ns))} "
                    f"{'were' if len(ns) > 1 else 'was'} NOT placed by a hand on the frame -- {h}\n")
        tpl = link.follow == "template"
        if tpl:
            t = link.template or {}
            f.write(f"# followed by its own picture (autolink.follow_by_template), not as a spot: each mark's outline (where the "
                    f"object stands out of the sky round it by {TEMPLATE_HALF:g} of its most) grown by {TEMPLATE_PAD:g} on every side "
                    f"is the template, matched by normalised cross-correlation round where the object should be at "
                    f"{TEMPLATE_STEP:g}^-{TEMPLATE_STEPS}..{TEMPLATE_STEPS} times the last scale, refreshed {TEMPLATE_REFRESH:g} from "
                    f"confident matches; a frame is held at a score of at least {t.get('floor', float('nan')):.3f} (the "
                    f"{t.get('null_quantile', 1.0):g} quantile of the best scores on {t.get('null_windows', 0)} search windows of "
                    f"background on the marked frames) and within {TEMPLATE_DROP:g} spreads of the object's own recent level; "
                    f"{'dark' if link.dark else 'bright'}, its box about {link.size:g} px on the median frame (the square root of "
                    f"width times height; w_px and h_px give each frame's); marks: {marks}\n")
            if t.get("tied"):
                f.write("# each mark's centroid and box in the first mark's terms, from the frames the passes on either side of "
                        "it share -- " + ", ".join(f"{n}: {k} frames" if k else f"{n}: none, its own"
                                                    for n, k in sorted(t["tied"].items())) + "\n")
            e = t.get("scale_error")
            if e and link.scale_errs:                  # the column scale_err (method section 120)
                f.write("# scale_err, each frame's scale's error -- "
                        + (f"one pass's, {e['wander']:.4f} of the scale, from the passes' disagreement on the {e['shared_frames']} "
                           "frames two passes hold (1.4826 MAD of their log ratio over sqrt 2), or the scale's own jitter round "
                           f"the frame where that is more (its log's second differences over {TEMPLATE_JITTER} frames either "
                           "side, 1.4826 MAD over sqrt 6)" if e["wander"] is not None else
                           f"the scale's own jitter round the frame (its log's second differences over {TEMPLATE_JITTER} frames "
                           "either side, 1.4826 MAD over sqrt 6): no frame is held by two passes, so its slow wander is not "
                           "measured") + "\n")
        elif link.source and all(v == "motion" for v in link.source.values()):
            f.write(f"# followed by its motion (autolink.follow_by_motion), no spot size having held the marks: each frame less "
                    f"the median of its four neighbours brought onto its background, a peak at least {MOTION_MIN:g} x the noise "
                    f"and {MOTION_LIKE:g} of the object's own, from each mark both ways; {'dark' if link.dark else 'bright'}, "
                    f"about {link.size:g} px wide; marks: {marks}\n")
        else:
            f.write(f"# source_candidates(size={link.size:g}, dark={link.dark}, min_resp={MIN_RESP:g}, every spot"
                    + (f", those answering at least {link.floor:.1f}: {LIKE:g} of the object's {link.object_response:.1f} at its weakest mark"
                       if link.object_response is not None else "") + "); link_track forward and "
                    f"backward from each mark, velocity from neighbouring marks; marks: {marks}\n")
        f.write(f"# distance from each {'mark' if not_hand else 'hand mark'} -- {res}\n")
        if arr:
            f.write(f"# the forward link from the mark before arrives at -- {arr}\n")
        f.write(f"# disputed frames, where the forward and backward links disagree: "
                f"{', '.join(map(str, d)) if d else 'none'}\n")
        if link.passed:
            f.write(f"# {passed_said(link)}\n")
        ends = [f"lost going back from frame {link.lost_before}" if link.lost_before is not None else
                f"searched back to frame {link.n_lo}",
                f"lost after frame {link.lost_at}" if link.lost_at is not None else f"searched on to frame {link.n_hi}"]
        f.write(f"# {'; '.join(ends)}{'; stopped before it had finished' if link.stopped else ''}\n")
        f.write("# CHECK the track strip before building anything on this\n")
        errs = tpl and bool(link.scale_errs)
        f.write("frame,t_s,x_px,y_px,source" + (",w_px,h_px,scale,score" if tpl else "") + (",scale_err" if errs else "") + "\n")
        at = getattr(fps, "at", None)                   # each frame's own time, on an uneven clock (clip.Rate)
        for n in sorted(link.track):
            x, y = link.track[n]
            t = round((n - 1) / fps, 4) if at is None else round(float(at(n)), 4)
            more = ""
            if tpl:
                w, h = link.boxes[n]
                more = f",{round(w, 2)},{round(h, 2)},{round(link.scales[n], 4)},{round(link.scores[n], 4)}"
                if errs:
                    more += f",{round(link.scale_errs[n], 5)}"
            f.write(f"{n},{t},{round(x, 2)},{round(y, 2)},{link.source.get(n, '')}{more}\n")
    return path
