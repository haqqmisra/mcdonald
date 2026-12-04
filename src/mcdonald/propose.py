"""Proposing the object: what moves against the background, with no marks to go on.

The package's founding claim is that no detector can say which thing in the frame
is the object, and someone looking can. This does not change it. It changes what
the person is asked: not "find it and click it", but "is it one of these?" --
a short list of the things that move against the background, each as a strip of
the clip's own pixels, best first. They pick one, or none and click as before.
A mark that comes from a proposal says so (`how = "proposed: ..."`), is never a
hand mark, and a report built on it says on its face that the detector proposed
the object and who accepted it.

How, and what each step is for:

1. **A double difference on the registered background.** Frame n is compared with
   n-k and n+k, each brought onto n's background by a global shift (phase
   correlation; kept only if it fits better than no shift, so a scene held still
   stays still). What is brighter than *both* neighbours, or darker than both, at
   the same place on the background is something that was there at n and not
   before or after: it moves against the background. An object the sensor is
   following is still on the screen while the background flows under it, and
   shows just the same (PR144). Static symbology cancels; the masks take the rest. Where
   the background held still over k frames, or nearly, its speed is measured again over a
   second (`still_again`): what stays on the sensor holds a slow scene at zero (PR135).
   **And where nothing was found to move -- not over 2k frames, not over a second -- the scene
   is held still, and the frame is compared again with the frames half a second either side**
   (`still_peaks`). A thing that crawls at a third of a pixel a frame -- a bird far off, at 60
   frames a second -- has not moved its own width in 2k frames, and the residual at k is blind
   to it but for the odd flap: on Galileo flyer 1 the paper's bird leaves 7 grey levels at k = 2
   and 103 at 30 frames, and a second bird along the top edge 4 and 59. Nothing is shifted, and a
   still scene's edge is scene like the rest (EDGE_STILL, 12 px in, where a registration at k
   needs 30). Not where the scene drifts, however slowly, and not under a pan: over half a second
   every edge has moved its own width. Its peaks are chained apart from the residual's at k, so
   what the k pass finds and says is as it was, and its chains are held to what the pass is for
   (`lasting`): a thing that lasts that half second and crawls under a pixel a frame. What else
   the pass finds -- the sky's own dim change over half a second, which lines up by chance for
   three or four frames at any speed; a sea's waves under a still camera (PR149), ten a frame at
   105-125 grey levels -- is neither.
   (A double difference at 16 frames, tried for PR055 on 2026-09-23 and taken out, found nothing
   more on the recorded clips, every one of them panned or followed at 30 fps; this is the
   still-scene case it was not for.)
2. **Compact peaks** of that residual, a handful per frame and polarity.
3. **Chains at constant screen velocity**, three points or more, of steady size
   and amplitude; pieces of one thing are joined where the earlier was heading.
   Noise does not line up; a thing that moves does.
4. **Alone in its motion?** Several things going the same way at the same time in
   different places are a flow -- a second background layer, terrain under a pan
   the registration could not see, a heading tape that scrolls, a ship drifting
   under a still camera -- and are marked down for it. On PR113 that is what separates the four-frame transit from the
   scale sliding under it. A row of them along their own motion is said to be a
   scrolling tape (`is_tape`); a cluster going one way is not.
5. **A spot, or an edge or a stroke?** (`all_round`.) The residual cannot tell a
   compact thing from the edge of a redaction block that shifts, the rim of the
   picture, or a stroke of a symbol that scrolls: each is a compact peak that
   moves. The frame can. A compact thing has background on every side of it, and
   those have more of the same on one side, or two. On PR113 the ten proposals
   above the object were all of that kind, and it took one picture of their
   strips to see it.
6. **The thing itself, not what changed** (`thing_at`, `_own_centres`). The
   residual says where something changed, and for a thing that moves less than
   its own width in 2k frames that is its rim. A proposal's positions and width
   are the thing's own -- a small scale space in the frame, about each peak --
   wherever those make a steadier track than the peaks do; points where the
   thing has faded are left out; and a piece is joined to another only if it is
   like it, and lends it frames only if it runs on it and not beside it. All of
   this is for the marks: they have to be marks the package's linker can use,
   within its 6 px of a spot its own detector finds. On PR055 they were on the
   disc's rim, 11 px out, with a last one in a dark gap the disc had gone into;
   on PR142 the first were on a faint copy the object drags 20 px behind it.
   Each linked nothing. `tools/find_rank.py --link` is the check.
7. **How many points** it holds (`points_in`): spots that go with it from one frame to
   the next, with sky between them. Two or more is a group, and its marks would follow
   the middle of it; `mcdonald groups` follows each.
8. **A score**, from evidence (points beyond the two that define a velocity), how
   far the peaks stand out in their frames, motion against the background (how fast,
   or how far over the frames it was seen in -- whichever says more: a crawler that
   crosses the frame in 18 s moves), the length and straightness of the path, that
   company, and how much of the way round it the background is seen. It orders a list
   for a person. It is not a probability and nothing downstream reads it. (Counted among
   the pieces, before they fold: counted among the rows left, terrain under PR113's pan
   lost its company and went above the transit.)
9. **One thing found at different times** (`joined`, on the last list; 2026-11-22). Steps 3
   and 6 join pieces that keep a velocity. A thing that turns does not: it is slow where it
   turns, the residual at k frames is blind to it there, and the piece after the turn is not
   where the piece before was heading. PR169's bird, turning twice in 13.6 s, was three rows.
   So two rows that could be one thing -- alike, one after the other, 60 frames apart at most
   -- are put to the package's own link (`link_reaches`): followed on from the end of the
   earlier, with no mark ahead of it, does the spot arrive on the later row's first mark, and
   followed back from the later, on the earlier's last? Where both do, the better row is lent
   the other's frames and the other leaves the list. On the Find benchmark's development part
   (441 labelled clips) the link was asked about 566 pairs and joined 25, each of them one
   object; no labelled object lost its place on a list (docs/method.md, section 110).

What it is for, measured 2026-09-21 against every clip that has a recorded track
(the place of the recorded object on the list; before step 5, and with it):

    PR149 1-120     a contact crossing at 20 px/frame, a ship in frame     1 of 197 -> 1   strong
    PR144 300-500   the sensor follows the object; the background moves    1 of 509 -> 1   strong
    PR142 130-290   a small bright thing at 19 px/frame                    1 of 125 -> 1   strong
    PR148 140-440   a dark thing at 7 px/frame, then 3                     1 of 608 -> 1   strong
    PR113 380-440   a four-frame transit of a dark blob, past a scrolling  6 of 135 -> 1   weak
    PR113 348-471     heading tape, under a pan the registration cannot   11 of 294 -> 1   weak
    PR113 108-708     see (the last range was not looked at beforehand)         --  -> 1   weak
    PR055 90-350    a black disc 72 px across at 4.5 px/frame              1 of 213 (2026-09-23)  fair

And the still-scene case (2026-09-29): Galileo flyer 1, a bird far off in a still
sky at 60 fps, 640 x 512, with three other things in the clip. Before `still_peaks`
the paper's bird was two fragments of three and four frames scored 0.0, "moves 0
pixels each frame", and a second bird along the top edge was not on the list:

    flyer 1 1-1705  the paper's bird, 0.26 px/frame for 18 s (frames 611-1705)  1 of 5    strong 13.1  (1.3 px from the paper's track)
                    a spot at 4 px/frame for a second, frames 1639-1705         2         fair    7.2
                    a second bird along the top edge, 0.2 px/frame for 16 s     3         weak    3.2  (18-37 px from the top: EDGE_STILL;
                                                                                                        faint, all_round at the floor)
                    a streak across the frame in 8 frames at 56 px/frame        4         weak    2.7  (under "Show more": a quarter
                                                                                                        of the best is 3.3)

So: where the object is the main compact thing moving against the background it
comes first, by a wide margin (the second row scores a fiftieth of it). On PR113
it comes first by a narrow one, and every row says weak: four frames are little
evidence, and the list says so. PR055's enlarged copy was "not on the list" until
2026-09-23, when it turned out to have been first all along: the table held every
thing to 12 px, and a disc 74 px across is found 13 px from its recorded centre
(`tools/find_rank.py` now allows a third of the thing's width). A double difference
at 16 frames, tried for it that day, found nothing more on any recorded clip, and
was taken out. Where the object is missing the person's click is what it always was.

The positions are centroids of a smoothed residual, good to a few pixels. They are
for seeding `autolink.link_from_marks`, which chooses the detector from them and
measures the track with the package's own detector. Nothing published is read
off a proposal.

About 0.2 s a 1080p frame on ten processes, twice that where the scene holds still, plus the static masks once.
"""
import contextlib
import itertools
import os
import shlex
import time
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from scipy import ndimage

from . import forensics as vf
from . import gpu
from .progress import Stopped, chunk, fed, pool_of, running, size_of, streamed, workers

K = 2                       # frames either side for the double difference
PER_FRAME = 10              # peaks kept per frame and polarity
SECTORS = 16                # of the ring round a peak, for `all_round`
LADDER = (2.0, 3.0, 4.5, 6.5, 9.5, 14.0, 20.0, 28.0)      # sigma, px: things 7 to 100 px across, for `thing_at`
CLEAR = 2.0                 # how far above the next the peak of a background measured again must stand
SLOW = 0.5                  # px/frame: a background slower than this over K frames is measured again over a second
EDGE_STILL = 12             # px: how far in from the frame's edge a residual is believed where the scene is still (`still_peaks`)
STILL_SPEED = 1.0           # px/frame: what the still pass is for moves no faster (`lasting`)
STILL_SHIFT = 0.25          # px: a registration shift over K frames under this is a fit to noise, not motion (`_frame`)
LONG = 4                    # the long reach is this many times the still pass's half second (`long_reach`: 2 s)
LONG_SPOT = 0.39            # all_round: a row of the long pass is listed from this up, a spot in the clear (`order`; the 95th
                            # percentile of its things on nothing, the Find benchmark's development part: method section 95)
VMAX = 220.0                # px/frame: nothing in the corpus is faster on screen (PR113 is 142)
_G = {}


@dataclass
class Proposal:
    """One thing that moves against the background."""
    track: dict                                 # {frame: (x, y)}, where its residual peaked
    dark: bool
    size_px: float                              # rough: the width of the residual blob
    velocity: tuple                             # px/frame on the screen
    against_background: float                   # px/frame relative to the background's own motion
    stands_out: float                           # its peaks over the typical peak of their frames
    path_px: float
    resid_px: float
    company: int                                # other things going the same way at the same time
    score: float = 0.0
    parts: int = 1
    all_round: float = 1.0                      # how much of the way round it the background is seen: a spot, or an edge or a stroke
    why: str = field(default="", compare=False)
    frame_size: tuple = None                    # (W, H), to keep the seeds off the frame's edge
    points: int = None                          # how many compact points it holds (`points_in`): 2 or more, a group
    tape: bool = False                          # one of a row of marks that slide together: a scrolling tape (`score`)
    seen: int = None                            # the chain's own points, the evidence `score` counts: frames lent by pieces folded into it are not
    residual: int = 0                           # the residual its chain came from: 0 at k, 1 over half a second, 2 over the long reach
    pieces: list = None                         # [(first, last)] of the stretches it was found in, where the link joined rows (`joined`)
    body: list = None                           # [(first, last)] of the parts of one outline it was found as at once (`bodies`)

    @property
    def frames(self):
        return sorted(self.track)

    def seeds(self, most=10, apart=8):
        """The frames to mark, for the link to start from: the ends of what was seen, and
        enough between them that no stretch between two marks is long. Every mark is a seed
        and the link runs both ways between each pair, so a short stretch is one it cannot
        wander off in: on PR149, linked from two marks 51 frames apart, it left the contact
        where that crosses the ship and came back with 16 px/frame for the published 20.
        From six marks 13 of the 34 frames it shares with the hand track were off it; from
        ten, one; from sixteen, none -- but each mark on a frame where the package's own
        detector cannot see the thing is a concern for the person to read, and sixteen made
        seventeen of those. Ten. Each is a place the thing was actually seen.

        And off the frame's edge, where the detector cannot see: it closes a band of three times
        the spot size, 15 px for the smallest. Marks are taken 70 px in where the thing was seen
        there twice or more (room for a large spot), else 15 px in (flyer 1's second bird, 2026-09-29:
        18 px from the top for its whole 16 s, and its first mark 13 px from the right edge, where
        the link found nothing under it and so linked nothing), else wherever it was.

        A row the link joined from several stretches (`pieces`) is marked stretch by stretch: each has its
        own ends marked, kept off the edge by its own points, and a share of the ten by its frames, two at
        least. PR169's bird begins 43-63 px from the bottom of the frame and flies inward: taken as one
        stretch its first mark fell on frame 68, the first stretch had none, and the link from the marks
        lost the bird at frame 36 going back -- 35 frames of a track that the first stretch's own marks,
        on frames 3 to 39, hold."""
        if self.pieces and len(self.pieces) > 1:
            parts = [p for p in ([n for n in self.frames if a <= n <= b] for a, b in self.pieces) if p]
            total = sum(len(p) for p in parts)
            share = [max(2, int(round(most * len(p) / total))) for p in parts]
            while sum(share) > max(most, 2 * len(parts)):
                share[int(np.argmax(share))] -= 1
            out = {}
            for p, k in zip(parts, share):
                out.update(self._seeds_among(p, k, apart))
            return out
        return self._seeds_among(self.frames, most, apart)

    def _seeds_among(self, ns, most, apart):
        """`seeds` of the frames `ns` of the track: one stretch's, or all of it."""
        if self.frame_size:
            W, H = self.frame_size
            for edge in (70, 15):
                inside = [n for n in ns if edge <= self.track[n][0] <= W - edge and edge <= self.track[n][1] <= H - edge]
                if len(inside) >= 2:
                    ns = inside
                    break
        want = int(min(most, max(2, 1 + (ns[-1] - ns[0]) // apart), len(ns)))
        pick = sorted({ns[int(round(i))] for i in np.linspace(0, len(ns) - 1, want)})
        return {n: self.track[n] for n in pick}

    def strength(self):
        return "strong" if self.score >= 10 else "fair" if self.score >= 4 else "weak"

    def describe(self):
        ns = self.frames
        speed = float(np.hypot(*self.velocity))
        L = [f"{'dark' if self.dark else 'bright'}, about {self.size_px:.0f} pixels wide",
             f"frames {ns[0]}–{ns[-1]} (seen in {len(ns)})",
             (f"moves {self.against_background:.1f} pixels each frame against the background, "
              f"{self.against_background * (ns[-1] - ns[0]):.0f} in all" if self.against_background < 1.0 else
              f"moves {self.against_background:.0f} pixels each frame against the background")
             + (f", {speed:.0f} on the screen" if abs(speed - self.against_background) > 2 else ""),
             *([f"found {len(self.pieces)} separate times (frames {', '.join(f'{a}–{b}' for a, b in self.pieces)}) and taken as "
                "one object, because the spot can be followed from each into the next"] if self.pieces else []),
             *([f"seen as {len(self.body)} spots at once (frames {', '.join(f'{a}–{b}' for a, b in self.body)}) inside one "
                "outline in the picture, and taken as parts of one object" if len(self.body) <= 3 else
                f"seen as {len(self.body)} spots at once inside one outline in the picture (frames "
                f"{min(a for a, _ in self.body)}–{max(b for _, b in self.body)} in all), and taken as parts of one object"]
               if self.body else []),
             "a spot with background all round it" if self.all_round >= 0.3 else "more like an edge or a line than a spot",
             *([f"it holds about {self.points} points, not one: it may be a group, and the marks would follow the middle "
                "of them (`mcdonald groups` follows each)"] if (self.points or 0) >= 2 else []),
             "nothing else moves the same way" if not self.company else
             f"it is one of {self.company + 1} marks in a row that slide across the screen together: the numbers or ticks "
             "of a scrolling tape drawn over the picture, not a feature in the scene" if self.tape else
             f"{self.company} other feature{'s' if self.company != 1 else ''} move{'s' if self.company == 1 else ''} the same way: it may be "
             "part of the background, ground under a turning camera, or numbers that slide across the screen"]
        return "; ".join(L)

    def to_dict(self):
        s = self.seeds()
        return dict(frames=[self.frames[0], self.frames[-1]], seen_in=len(self.track), dark=self.dark, size_px=round(self.size_px, 1),
                    velocity_px_per_frame=[round(v, 2) for v in self.velocity],
                    against_background_px_per_frame=round(self.against_background, 2), stands_out=round(self.stands_out, 2),
                    path_px=round(self.path_px, 1), resid_px=round(self.resid_px, 2), going_the_same_way=self.company,
                    background_all_round=round(self.all_round, 2), points=self.points, scrolling_tape=self.tape,
                    score=round(self.score, 2), strength=self.strength(), says=self.describe(),
                    pieces=[list(q) for q in (self.pieces or [(self.frames[0], self.frames[-1])])],
                    body=[list(q) for q in (self.body or [(self.frames[0], self.frames[-1])])],
                    mark_at={str(n): [round(x, 1), round(y, 1)] for n, (x, y) in s.items()},
                    track={str(n): [round(x, 1), round(y, 1)] for n, (x, y) in sorted(self.track.items())})


# ---- 1, 2: the residual of one frame, and its peaks -----------------------------------
def background_shift(ga, gb, ok, down=4, zero=0, peak=False):
    """(dx, dy): where the content of a is found in b, as one global translation, by phase
    correlation at 1/down of the resolution, to a fraction of that pixel. With `zero`, the
    shifts within that many of its pixels of none are left out: what stays on the sensor peaks
    there whatever the scene does; then (dx, dy, clear, below): how far the peak found stands
    above the next, and whether it stands below the peak at zero (`still_again`). With `peak` too, a fifth: whether the
    shift found is a peak of its own, a local maximum of the correlation surface (`still_again`, `long_again`; not
    `forensics.defect_map`'s, whose answer is as it was).

    In two halves: each frame's own transform (`_spectrum`), then the two compared (`_shift_between`). The same
    arithmetic in the same order; Find on a graphics card makes each frame's transform once and compares it with each
    frame it is matched with (four times a frame), on the CPU (`_OnCard`)."""
    m = ok[::down, ::down]
    return _shift_between(_spectrum(ga[::down, ::down], m), _spectrum(gb[::down, ::down], m), m.shape, down, zero, peak)


def _spectrum(sub, m):
    """A frame's transform as `background_shift` compares it: `sub`, the frame at 1/down of its resolution, less its
    Gaussian of 6 of those pixels, nothing outside `m`, under a Hann window. A frame's own whatever it is matched with."""
    im = np.array(sub, copy=True)
    im -= ndimage.gaussian_filter(im, 6)
    im[~m] = 0
    w = np.outer(np.hanning(im.shape[0]), np.hanning(im.shape[1]))
    return np.fft.rfft2(im * w)


def _shift_between(A, B, shape, down, zero, peak=False):
    """`background_shift` of the frames whose transforms (`_spectrum`) are A and B: the phase correlation's peak."""
    R = A.conj() * B
    R /= np.abs(R) + 1e-6
    c = ndimage.gaussian_filter(np.fft.irfft2(R, shape), 0.8, mode="wrap")
    look = c.copy()
    if zero:                                          # left out of the search, not of the peak's fit
        look[np.ix_(np.arange(-zero, zero + 1) % c.shape[0], np.arange(-zero, zero + 1) % c.shape[1])] = c.min()
    py, px = np.unravel_index(np.argmax(look), c.shape)
    H, W = c.shape
    if zero:                                          # and how far the peak stands above the next one, 3 of its pixels away
        look[np.ix_(np.arange(py - 3, py + 4) % H, np.arange(px - 3, px + 4) % W)] = c.min()
        floor = float(np.median(c))
        clear = (float(c[py, px]) - floor) / max(float(look.max()) - floor, 1e-12)
    dx, dy = _dx_dy(c, py, px, H, W, down)
    if not zero:
        return dx, dy
    if not peak:
        return dx, dy, clear, bool(c[py, px] < c[0, 0])
    # A shift found just outside what was left out may be no peak of its own but the slope of the one at zero: the highest
    # of what is left where the peak at zero spreads past its pixel (the sensor's pattern merged with a pan of under a
    # coarse pixel; Svanstrom's IR_HELICOPTER_010, 2026-11-18: 1.0 at zero, 0.88 one row down, 0.25 two rows down, read as
    # a drift of 2 coarse px over a second, every frame). A peak is a local maximum (method sections 72, 90 and 95).
    own = not c[py, px] < c[np.ix_(np.arange(py - 1, py + 2) % H, np.arange(px - 1, px + 2) % W)].max()
    return dx, dy, clear, bool(c[py, px] < c[0, 0]), own


def _dx_dy(c, py, px, H, W, down):
    """The shift at the correlation surface's peak (py, px), to a fraction of its pixel (`_shift_between`)."""
    def sub(m1, m0, p1):
        d = m1 - 2 * m0 + p1
        return 0.0 if d >= 0 else float(np.clip(0.5 * (m1 - p1) / d, -0.5, 0.5))
    dy = (py if py <= H // 2 else py - H) + sub(c[(py - 1) % H, px], c[py, px], c[(py + 1) % H, px])
    dx = (px if px <= W // 2 else px - W) + sub(c[py, (px - 1) % W], c[py, px], c[py, (px + 1) % W])
    return dx * down, dy * down


def onto(g0, g, ok):
    """g brought onto g0's background, and the shift used: the estimate, unless leaving g
    where it is fits as well -- a scene held still, or too little texture to say."""
    dx, dy = background_shift(g0, g, ok)
    moved = ndimage.shift(g, (-dy, -dx), order=1, mode="nearest")
    sl = (slice(None, None, 4), slice(None, None, 4))
    if np.median(np.abs(g0[sl] - moved[sl])[ok[sl]]) < 0.97 * np.median(np.abs(g0[sl] - g[sl])[ok[sl]]):
        return moved, (dx, dy)
    return g, (0.0, 0.0)


def peaks(img, bad, n_max=PER_FRAME, sigma=2.0, floor=4.0):
    """[(x, y, amplitude, width)] of the compact maxima of a residual."""
    s = ndimage.gaussian_filter(np.clip(img, 0, None), sigma)
    s[bad] = 0
    v = s[~bad]
    noise = max(1.4826 * float(np.median(np.abs(v - np.median(v)))), 0.5)
    out = []
    for _ in range(n_max):
        py, px = np.unravel_index(np.argmax(s), s.shape)
        a = float(s[py, px])
        if a < 6 * noise or a < floor:
            break
        y0, x0 = max(py - 12, 0), max(px - 12, 0)
        win = s[y0:py + 13, x0:px + 13]
        lab, _ = ndimage.label(win >= 0.5 * a)
        blob = lab == lab[py - y0, px - x0]
        ys, xs = np.nonzero(blob)
        w = win[blob]
        out.append((x0 + float((xs * w).sum() / w.sum()), y0 + float((ys * w).sum() / w.sum()), a, float(np.sqrt(blob.sum()))))
        s[max(py - 20, 0):py + 21, max(px - 20, 0):px + 21] = 0
    return out


def all_round(g, x, y, pol, width):
    """How much of the way round a peak the background is seen, 0 to 1, in the frame's own
    pixels and not the residual's. A compact thing has background on every side of it. The
    edge of a redaction block, the rim of the picture and a stroke of a moving symbol do
    not: on one side, or two, there is more of the same. The residual cannot tell them
    apart -- each is a compact peak that moves -- and on PR113 those were ten of the eleven
    best proposals, with the object the eleventh (it took one picture of strips to see it).

    The core, a disc of the peak's own half-width, is compared with the sixteen sectors of
    a ring round it: what comes back is the worst sector's contrast as a share of the best.
    The residual's centroid is good to a few pixels, so the core is first moved onto the
    nearest extremum of the smoothed frame.

    Sixteen, measured on the six clips that have a recorded track: with eight a thin stroke
    fills too little of the two sectors it runs through to be noticed (0.58 for a 5 px bar),
    with twenty-four the sectors are small enough for noise to pull a real object down
    (PR149's contact 0.38, from 0.69). At sixteen the recorded objects are 0.31 to 0.83 and
    the median of the clutter is 0.00 on every clip but PR144 (0.10) and PR142 (0.16)."""
    r = max(0.5 * width, 3.0)
    reach = int(round(max(2.0, 0.5 * r)))
    R = int(np.ceil(2.8 * r)) + reach + 1
    H, W = g.shape
    xi, yi = int(round(x)), int(round(y))
    win = g[np.ix_(np.clip(np.arange(yi - R, yi + R + 1), 0, H - 1), np.clip(np.arange(xi - R, xi + R + 1), 0, W - 1))]
    near = pol * _smoothed_middle(win, reach, max(0.5 * r, 1.0))
    cy, cx = np.unravel_index(np.argmax(near), near.shape)
    core, ring, starts = (_ring_round if R <= RING_KEPT else _ring_round.__wrapped__)(R, r, int(cy) - reach, int(cx) - reach)
    w = win.ravel()
    core = float(w[core].mean())
    contrast = np.array([pol * (core - float(w[ring[starts[s]:starts[s + 1]]].mean())) for s in range(SECTORS)])
    return float(np.clip(contrast.min() / contrast.max(), 0.0, 1.0)) if contrast.max() > 0 else 0.0


def _smoothed_middle(win, reach, sigma):
    """`ndimage.gaussian_filter(win, sigma)` within `reach` of the middle of a square window, to the bit, smoothing only
    that and the kernel's own radius beyond it (scipy's, truncate 4): no pixel kept is near enough to the cut for it to
    count. `all_round` looks for the core no further out, and its window is wider than that and the radius."""
    R = win.shape[0] // 2
    e = reach + int(4.0 * sigma + 0.5)
    if e < R:
        win, R = win[R - e:R + e + 1, R - e:R + e + 1], e
    return ndimage.gaussian_filter(win, sigma)[R - reach:R + reach + 1, R - reach:R + reach + 1]


RING_KEPT = 48      # px: `all_round`'s windows up to this half-size keep their core and ring (`_ring_round`), 20 kB at most


@lru_cache(maxsize=512)
def _ring_round(R, r, oy, ox):
    """`all_round`'s core and ring in a window of 2R + 1 a side, about (oy, ox) from its centre: the core's pixels, the
    ring's sorted by sector (row by row within one, as a mask takes them), and where each sector begins among them.
    Kept for each (R, r, oy, ox) a process meets, up to RING_KEPT: until 2026-11-15 each peak made them afresh, and
    took each sector's pixels with a mask of the whole window: with the whole window smoothed, 226 ms of Find's
    752 a frame on PR113."""
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
    yy, xx = yy - oy, xx - ox
    rr = np.hypot(xx, yy)
    sector = (np.floor((np.arctan2(yy, xx) + np.pi) / (2 * np.pi) * SECTORS).astype(int) % SECTORS).ravel()
    ring = np.flatnonzero((rr > 1.8 * r) & (rr <= 2.8 * r))
    ring = ring[np.argsort(sector[ring], kind="stable")]
    return np.flatnonzero(rr <= 0.8 * r), ring, np.searchsorted(sector[ring], np.arange(SECTORS + 1))


def thing_at(g, x, y, pol):
    """(x, y, size, response): the compact thing in the frame that a residual peak belongs to --
    its own centre and its own width, from a small scale space (a difference of Gaussians at
    each of LADDER, the strongest within reach of the peak).

    The residual says where something *changed*, and for a thing that moves less than its
    own width in 2k frames that is its rim: on PR055, a black disc 24 px across at 1.5 px a
    frame, the peaks ride the leading and trailing edges, 11 px from the recorded centre and
    "about 5 pixels wide". Jacob took that proposal (2026-09-21: "Find the object worked, but
    linking did not"); the marks went on the rim, the package's detector found the disc at
    its centre 10 px away, no spot size came within the link's 6 px of the marks, and
    nothing was linked. From here the centres are 0.9 px from the recorded track.

    A rung counts only if the peak lies on its thing: the difference of Gaussians at the peak
    itself is of the peak's polarity (method section 72). Within reach is not enough. At
    sigma 28 the reach is 45 px, and a small thing beside a large bright one -- an airplane
    5 px across over an airfield, a bird over a lit horizon -- is within reach of the large
    one's response, which is the stronger: until 2026-11-18 the thing "it belongs to" was the
    airfield, 104 px across and 45 px off, `_own_centres` took those centres (one size, a
    smooth path: the coarse grid moves with the peak), and the row went beside the object
    (21 objects of the Find benchmark's development part, in 0.5.8, on no row of the list
    while their own peaks were on them). The peak sits outside the airfield's positive lobe,
    so that rung is passed over and the airplane's own is taken. A disc's rim, where PR055's
    peaks were, is inside its own lobe, and is still answered with the disc's centre. A peak
    on no rung's thing is on no thing (size 0, as at the frame's edge).

    A coarse scale is looked for in a coarse picture, which keeps this near 10 ms a peak."""
    H, W = g.shape
    xi, yi = int(round(x)), int(round(y))
    best = None
    for s, f, half, yy, xx, inside in _LADDER_GRIDS:
        win = g[np.ix_(np.clip(np.arange(yi - half, yi + half + 1, f), 0, H - 1), np.clip(np.arange(xi - half, xi + half + 1, f), 0, W - 1))]
        dog = pol * (ndimage.gaussian_filter(win, s / f) - ndimage.gaussian_filter(win, 1.6 * s / f))
        if dog[half // f, half // f] <= 0:                # the peak, the window's middle, is not on this rung's thing
            continue
        dog = np.where(inside, dog, -np.inf)
        j = np.unravel_index(np.argmax(dog), dog.shape)
        if best is None or dog[j] > best[0]:
            best = (float(dog[j]), s, xi + float(xx[j]), yi + float(yy[j]))
    if best is None:
        return float(x), float(y), 0.0, 0.0
    v, s, cx, cy = best
    return cx, cy, 3.7 * s, v                             # drawn discs 6 to 72 px across win at a sigma of their width / 3.4 to 4.0


def _ladder_grid(s):
    """`thing_at`'s window at the scale s: (s, its step f, its half-size, the offsets from the peak, where a rim
    could be -- within reach of the peak). The same for every peak, so made once."""
    f = 1 if s < 6 else 2 if s < 13 else 4
    reach = 1.5 * s + 3.0                                 # a rim is one radius, about 1.4 s, from the centre
    half = int(np.ceil((reach + 5.0 * s) / f)) * f
    c = half // f
    yy, xx = np.mgrid[-c:c + 1, -c:c + 1] * f
    return s, f, half, yy, xx, np.hypot(xx, yy) <= reach


_LADDER_GRIDS = [_ladder_grid(s) for s in LADDER]


def half_second(clip, k):
    """Frames either side of n that `still_again` and `still_peaks` reach: about half a second, and k at least."""
    return max(k, int(round(clip.fps)) // 2)


def _init(clip, bad, k, bad_still=None, later=False):
    _G.update(clip=clip, bad=bad, k=k, bad_still=bad if bad_still is None else bad_still, later=later)


UNASKED = (None,) * 6       # a peak's places for what the frame says of it (`_in_frame`), until it is asked
ASK_LATER = True            # False: a list made as it goes (the window's Find on the CPUs' pool) asks what the frame says of
                            # every peak as the frame is searched, as until 2026-11-19: the reference its lists are held to


def _frame(n):
    """(n, peaks, the background's px/frame, whether the still pass looked at it). A peak is (x, y, amplitude, width,
    polarity, background all round) of the residual, then (x, y, width, background all round, response) of the thing in
    the frame it belongs to, and last the residual it came from: at k (0), the still pass's over half a second
    (`still_peaks`; 1) or the long pass's over 2 s (`long_peaks`; 2). With `later` (`_init`; a search that makes its
    list once, at the end) the six places between are UNASKED: what the frame says of a peak is asked only of the peaks
    a thing is made of (`_in_frame`), the same numbers."""
    clip, bad, k = _G["clip"], _G["bad"], _G["k"]
    g0 = clip.grey(n)
    (ga, sa), (gb, sb) = onto(g0, clip.grey(n - k), ~bad), onto(g0, clip.grey(n + k), ~bad)
    found = [(*p, +1) for p in peaks(g0 - np.maximum(ga, gb), bad)] + [(*p, -1) for p in peaks(np.minimum(ga, gb) - g0, bad)]
    v = ((sb[0] - sa[0]) / (2 * k), (sb[1] - sa[1]) / (2 * k))
    edge, at_k = bad, len(found)
    at_long = at_k
    if np.hypot(*v) < SLOW:                                     # held still, or nearly, over k frames: measured again over a second
        again, sloped = _still_again2(clip, n, bad, k)
        # A still scene: nothing found to move over a second, and over k frames no shift beyond what a sub-pixel fit to noise
        # gives (on flyer 1's still sky `onto` shifts one frame in three by 0.03-0.23 px, because a fraction of a pixel of
        # linear interpolation smooths the noise and "fits better"; asked for exactly none, the pass ran on a quarter of
        # the frames and its chains never lasted). Then it is looked at again over half a second either side.
        if again is None and max(np.hypot(*sa), np.hypot(*sb)) <= STILL_SHIFT:
            edge = _G["bad_still"]
            # A camera that follows its target pans too slowly for k or a second to see; over the long reach, 2 s either
            # side, it shows (`long_again`), and where it does it is the background's motion: the slow passes' frames are
            # brought onto this one's background by it, and every row's motion is measured against it (method 95).
            pan = long_again(clip, n, k, bad)
            if pan is not None:                                 # where it holds; else a half's (method section 148)
                pan = _pan_here(clip, n, g0, pan, k, bad, edge)
            # Where a second's drift was refused only for being the slope of the peak at zero, the scene may drift under a
            # coarse pixel a second: the long pass looks (its rows held to a spot, `order`), the still pass does not, as
            # it did not before (there its rows were scenery: method section 95).
            if not sloped:
                found += still_peaks(clip, n, g0, k, edge, pan)
            at_long = len(found)
            found += long_peaks(clip, n, g0, k, edge, pan)
            v = pan or v
        else:
            v = again or v
    looked = edge is not bad
    if _G.get("later"):
        return n, [(*p, *UNASKED, int(i >= at_k) + int(i >= at_long)) for i, p in enumerate(found)], v, looked
    return n, [(*q[:11], int(i >= at_k) + int(i >= at_long)) for i, q in enumerate(_said(g0, found, at_k, edge))], v, looked


def _carried(g0, g, pan, m, ok):
    """Frame g, m frames before frame n (m < 0: after it), brought onto g0's background where the background moves `pan`
    px a frame: its content moved on by m x pan, as `onto` moves it (linear, the edge's own value beyond it) -- where that
    fits g0 better than g left where it is, by `onto`'s test (`_fits`). Where what stays on the sensor (an infrared
    camera's pattern) outweighs the scene the pan carries, the frame is left as it was: moved regardless, the pattern's
    own residual took the dev part's first row from 196 to 188 infrared objects (method section 95)."""
    moved = ndimage.shift(g, (m * pan[1], m * pan[0]), order=1, mode="nearest")
    return moved if _fits(g0, moved, g, ok) else g


def _said(g0, found, at_k, edge):
    """The peaks of a frame with what the frame says of each: the background all round it, and the thing in the frame
    it belongs to (`_frame`). `found` is the residual's (x, y, amplitude, width, polarity), the still pass's from `at_k` on."""
    found = [(*p, all_round(g0, p[0], p[1], p[4], p[3])) for p in found]
    H, W = edge.shape
    things = [thing_at(g0, p[0], p[1], p[4]) for p in found]
    # A "thing" whose centre is in a redaction block, in symbology or at the frame's edge is no thing in the scene: the
    # scale space has walked off the peak onto the block beside it. Size 0 says so, and `_own_centres` leaves it out.
    # (PR055: the disc goes behind a block at frame 1299; the chain's last point became the block, the last mark went
    # there, and the link -- which chooses its detector at the first and last marks -- linked nothing.)
    things = [t if not edge[int(np.clip(round(t[1]), 0, H - 1)), int(np.clip(round(t[0]), 0, W - 1))] else (p[0], p[1], 0.0, 0.0)
              for p, t in zip(found, things)]
    return [(*p, t[0], t[1], t[2], all_round(g0, t[0], t[1], p[4], t[2]) if t[2] else 0.0, t[3], int(i >= at_k))
            for i, (p, t) in enumerate(zip(found, things))]                           # p[11]: 1 for a peak of the still pass alone


def _in_frame(job):
    """(n, the peaks asked, what frame n says of each): `_said`, for the peaks of frame n that a thing is made of, which
    `_frame` left UNASKED. `looked`: whether the still pass looked at the frame (then a thing is believed out to its
    EDGE_STILL; else to the 30 px of `not_scene`). The same numbers `_frame` gives when it asks them itself: the same
    functions of the same frame and peak."""
    n, pks, looked = job
    edge = _G["bad_still"] if looked else _G["bad"]
    out = _said(_G["clip"].grey(n), [p[:5] for p in pks], 0, edge)
    return n, pks, [(*q[:11], p[11]) for p, q in zip(pks, out)]


def still_peaks(clip, n, g0, k, bad, pan=None):
    """The peaks of a second residual, over about half a second either side (`still_again`'s h),
    in a scene that holds still: nothing was found to move over 2k frames (`onto` left both
    neighbours where they were) nor over a second (`still_again` found nothing clear). A thing
    that crawls at a third of a pixel a frame -- a bird far off, at 60 frames a second -- has not
    moved its own width in 2k frames, and the residual at k is blind to it but for the odd flap
    (Galileo flyer 1, at the paper's bird: 7 grey levels at k = 2, 103 at 30 frames); by half a
    second it has moved clear of itself. Nothing is shifted, so the frame's edge is scene like the
    rest, and `bad` here stops EDGE_STILL px in, where `peaks` does, not the 30 px a registration
    at k needs (flyer 1's second bird runs the length of the frame 18 px from its top). Its peaks
    are kept apart from the residual's at k and chained apart (`search`): what the k pass finds,
    and what it says of each thing, is as it was without this pass. Not where the scene drifts,
    however slowly: over half a second a drift of a fifth of a pixel a frame is an edge's width
    of residual on every edge -- unless the drift is measured (`pan`, from `long_again`): then the
    two frames are first brought onto frame n's background by it (`_carried`). And a still camera over a sea sees the sea move: on PR149 these
    peaks are ten a frame at 105-125 grey levels where the residual at k has them at 12-25, which
    is why they are chained apart and held to what the pass is for (`lasting`) -- mixed in, they
    halved the contact's score and put five of its link's frames off the recorded track."""
    ab = _still_peak_frames(clip, n, k)
    if ab is None:
        return []
    ga, gb = clip.grey(ab[0]), clip.grey(ab[1])
    if pan is not None:                                         # a pan too slow for k and a second, measured over the long reach
        ga, gb = _carried(g0, ga, pan, n - ab[0], ~bad), _carried(g0, gb, pan, n - ab[1], ~bad)
    return [(*p, +1) for p in peaks(g0 - np.maximum(ga, gb), bad)] + [(*p, -1) for p in peaks(np.minimum(ga, gb) - g0, bad)]


def long_reach(clip, k):
    """Frames either side of n that `long_peaks` and `long_again` reach: LONG times the still pass's half second (2 s)."""
    return LONG * half_second(clip, k)


def _long_frames(clip, n, k):
    """(a, b): the frames the long reach compares frame n with, as far as the clip goes either side; None where that is
    no further than the still pass's half second on a side."""
    h, L = half_second(clip, k), long_reach(clip, k)
    a, b = max(clip.n0, n - L), min(clip.n1, n + L)
    return None if n - a <= h or b - n <= h else (a, b)


def long_again(clip, n, k, bad):
    """The background's px/frame about frame n measured again over the long reach (`_long_frames`: 2 s either side, as
    far as the clip goes), where k frames and a second saw it held still; None where nothing clear moved. `still_again`'s
    registration (no shift within a coarse pixel of none; the shift a local maximum, standing CLEAR above the next),
    without its `below`, and a speed of at most STILL_SPEED. A pan-tilt camera that follows a distant target moves
    under a coarse pixel a second, which neither k nor a second can tell from none; over 4 s it is several (method
    sections 90 and 95). Measured, it is the background's motion on that frame: a house the pan carries across the
    picture no longer moves against it, and the target the camera holds does.

    And it must be the background's: frame a moved by it must fit frame b better than a left where it is (`onto`'s test,
    `_fits`). With no `below`, in a bare sky the sharpest thing that moves over 4 s is the target itself: on the Find
    benchmark this read IR_HELICOPTER_039's helicopter (0.171 px a frame) as a background moving 0.175, and the
    helicopter, measured against itself and cancelled out of the still pass, went from first to eleventh. Moved by the
    target's motion, the whole frame's pattern moves with it and fits no better."""
    ab = _long_frames(clip, n, k)
    if ab is None:
        return None
    a, b = ab
    return _reach_speed(clip.grey(a), clip.grey(b), a, b, bad)


def _reach_speed(ga, gb, a, b, bad):
    """`long_again`'s measure and test between frames a and b (ga, gb): the background's px/frame, or None."""
    v = _long_speed(background_shift(ga, gb, ~bad, down=2, zero=1, peak=True), a, b)
    if v is None or not _fits(gb, ndimage.shift(ga, ((b - a) * v[1], (b - a) * v[0]), order=1, mode="nearest"), ga, ~bad):
        return None
    return v


def _pan_here(clip, n, g0, pan, k, bad, edge):
    """The long reach's pan (`long_again`) where it is frame n's background; else a half's; else None. A following
    camera's pan changes speed, and the long reach's pan is its average over 4 s: where the camera starts to move or
    speeds up in one half of the reach, the pan is wrong at frame n, and scenery the camera holds nearly still moves
    against it and leads (method section 148). So it must bring at least one of the still pass's two frames onto frame
    n better than that frame left where it is (`_holds`); where it does not, the pan of the half before (frames a to
    n), then of the half after (n to b), measured and tested as the whole is (`_reach_speed`), is taken where it does.
    Where neither does, None: the frame's velocity is k's, as where `long_again` finds no pan. Where the clip leaves no
    still pass's frames, the pan stands."""
    ab = _still_peak_frames(clip, n, k)
    if ab is None:
        return pan
    frames = [(m, clip.grey(m)) for m in ab]
    if _holds(_pan_misfits(g0, n, frames, pan, ~edge)):
        return pan
    a, b = _long_frames(clip, n, k)
    for p, q in ((a, n), (n, b)):
        v = _reach_speed(clip.grey(p), clip.grey(q), p, q, bad)
        if v is not None and _holds(_pan_misfits(g0, n, frames, v, ~edge)):
            return v
    return None


def _pan_misfits(g0, n, frames, pan, ok):
    """For each of `frames` ((m, frame m)): the mean absolute difference from g0, at every fourth row and column where ok
    is true, of frame m moved on by (n - m) x pan (`_carried`'s move), then of frame m as it is. Not `_fits`' median:
    in a frame that is mostly sky, an 8-bit frame left where it is differs from g0 by whole steps of a grey level (or
    thirds of one, in the mean of three channels), and the median is that rounding, whatever the pan does to the scene
    (method section 148)."""
    sl = (slice(None, None, 4), slice(None, None, 4))
    z, ok = g0[sl], ok[sl]
    out = []
    for m, g in frames:
        moved = ndimage.shift(g, ((n - m) * pan[1], (n - m) * pan[0]), order=1, mode="nearest")
        out += [np.mean(np.abs(z - moved[sl])[ok]), np.mean(np.abs(z - g[sl])[ok])]
    return out


def _holds(d):
    """From `_pan_misfits`' list for two frames: whether the pan brings at least one of them onto the frame better than
    leaving it, by `onto`'s margin (0.97)."""
    return bool(d[0] < 0.97 * d[1] or d[2] < 0.97 * d[3])


def _fits(g0, moved, g, ok):
    """`onto`'s test: whether `moved` fits g0 better than g does, by the median absolute difference at every fourth row
    and column where ok is true (0.97 of it). A shift that one bright thing makes in a bare sky -- the target itself, the
    sharpest thing there -- moves the whole frame's pattern with it and fits no better; a scene a pan carries does."""
    sl = (slice(None, None, 4), slice(None, None, 4))
    return bool(np.median(np.abs(g0[sl] - moved[sl])[ok[sl]]) < 0.97 * np.median(np.abs(g0[sl] - g[sl])[ok[sl]]))


def _long_speed(found, a, b):
    """`long_again`'s speed from `background_shift(a, b, down=2, zero=1, peak=True)` (`found`): the background's px/frame,
    or None, before `long_again`'s test."""
    dx, dy, clear, _, own = found
    if clear < CLEAR or not own:
        return None
    v = (dx / (b - a), dy / (b - a))
    return (float(v[0]), float(v[1])) if np.hypot(*v) <= STILL_SPEED else None


def long_peaks(clip, n, g0, k, bad, pan=None):
    """The peaks of a third residual, `still_peaks`' over the long reach (`_long_frames`), in a scene that holds still. A
    thing that the camera holds still -- a distant airplane on approach, a helicopter that hovers -- moves 0.03 to 0.1 px
    a frame: under a pixel in half a second, and the still pass is blind to it, where in 2 s it has moved clear of
    itself (method section 72). Chained apart from the other two residuals and held to `lasting` at its own reach and
    at STILL_SPEED / LONG. With `pan`, the two frames are brought onto n's background first, as the still pass's are."""
    ab = _long_frames(clip, n, k)
    if ab is None:
        return []
    ga, gb = clip.grey(ab[0]), clip.grey(ab[1])
    if pan is not None:
        ga, gb = _carried(g0, ga, pan, n - ab[0], ~bad), _carried(g0, gb, pan, n - ab[1], ~bad)
    return [(*p, +1) for p in peaks(g0 - np.maximum(ga, gb), bad)] + [(*p, -1) for p in peaks(np.minimum(ga, gb) - g0, bad)]


def _still_peak_frames(clip, n, k):
    """(a, b): the frames `still_peaks` compares frame n with, half a second either side as far as the clip goes; None
    where half a second is no more than k, or the clip leaves k frames or fewer on a side."""
    h = half_second(clip, k)
    a, b = max(clip.n0, n - h), min(clip.n1, n + h)
    return None if h <= k or a >= n - k or b <= n + k else (a, b)


def still_again(clip, n, bad, k):
    """The background's px/frame about frame n, when over k frames either side it was held still
    or nearly (under SLOW); None if a second says nothing it can be sure of.

    Held still over k frames is not held still. What stays on the sensor -- column stripes, fine
    speckle -- is the same in every frame, and where the scene moves a fraction of a pixel a frame
    it fits better unshifted, so `onto` leaves the scene where it was. That is right for the
    residual (it is what cancels best) and wrong for the background's speed, which every
    proposal's "against the background" is measured from. On PR135 150-320 (an island held and
    drifting -9.0, -4.2 px/s by hand) every frame but one was held still here, and the proposals
    moved against the screen; `layers` had the same trap and was fixed the same way (c347f26).

    So the background is measured again over about a second (round(fps) frames, centred on n, as
    far as the clip goes), where it has moved several pixels and the phase correlation's peak is
    the scene's. `onto`'s test cannot be the check: on PR135 the unshifted frame still fits better
    after 30 frames and 9 px, so much of its texture is on the sensor; and where the scene's own
    texture is faint the pattern's peak at zero outranks the scene's even there (a drawn scene at a
    fortieth of the pattern's contrast). So, as `layers` does, no shift is left out -- within 2 px
    of none, at half the resolution -- and what is found instead must stand CLEAR times above the
    next peak (drawn: 7.6 and 12 for a drifting scene, 1.0 and 1.1 for a still one, which is left
    still); and be a speed a pair held still over k frames can have, 1 px a frame (at 2 px over
    k = 2 the registration sees it). A second, not less: over 15 frames the scene's peak is still
    too near the pattern's, and PR135 read a third fast. PR135: -9.3, -3.0 px/s (by hand -9.0,
    -4.2). And it must stand *below* the peak at zero (2026-09-29): this is for a scene whose own
    texture is faint beside what stays on the sensor, and a faint scene's drift peaks below the
    pattern's (PR135: 0.06 against 0.13 of the whitened energy; flyer 1's still sky: nothing over
    0.01 against 0.11). A peak above it is not that: it is the sharpest thing in the frame moving
    -- a drawn crawler in a sky with nothing else sharp in it took 0.21 against 0.03, was read as
    the background's drift, and cancelled itself out of `still_peaks`. One global shift cannot tell
    a faint scene drifting from one bright, clean, sharp thing moving in a sky with nothing else
    sharp in it (a drawn crawler of 60 grey levels on white pattern noise peaks below zero and
    clear); the area the shift explains was tried as the tell (a tenth of what it spoils; twice
    what the same shift turned a right angle explains) and separates neither the drawn drifting
    scene of the test above (bettered 1.4 %, spoiled 14 %) nor PR135 (7.5 % against 17 %) from it
    by enough to lean on, so it was not kept. What keeps a real bird out is what a real frame is:
    a sensor's pattern at every scale, temporal noise, and a codec, under which flyer 1's bird at
    up to 175 grey levels holds less than 1 % of the whitened energy against 11 % at zero."""
    ab = _still_frames(clip, n, k)
    if ab is None:
        return None
    a, b = ab
    return _still_again2(clip, n, bad, k)[0]


def _still_again2(clip, n, bad, k):
    """(`still_again`'s answer, whether a drift was refused only for being no peak of its own: the slope of the peak at
    zero), from its one registration."""
    ab = _still_frames(clip, n, k)
    if ab is None:
        return None, False
    a, b = ab
    return _still_reading(background_shift(clip.grey(a), clip.grey(b), ~bad, down=2, zero=1, peak=True), a, b)


def _still_reading(found, a, b):
    """`_still_again2`'s answer from `background_shift(a, b, down=2, zero=1, peak=True)` (`found`). A drift must be a peak
    of its own (method sections 72 and 95): where the shift found is the slope of the peak at zero, the background is not
    said to drift (None), and that is said (True)."""
    v = _still_speed(found[:4], a, b)
    return (v, False) if found[4] else (None, v is not None)


def _still_frames(clip, n, k):
    """(a, b): the frames `still_again` compares for frame n, about half a second either side as far as the clip goes;
    None where that is less than k on a side."""
    h = half_second(clip, k)
    a, b = max(clip.n0, n - h), min(clip.n1, n + h)
    return None if n - a < k or b - n < k else (a, b)


def _still_speed(found, a, b):
    """`still_again`'s answer from `background_shift(a, b, down=2, zero=1)` (`found`): the background's px/frame, or
    None."""
    dx, dy, clear, below = found
    if clear < CLEAR or not below:
        return None
    v = np.array((dx, dy)) / (b - a)
    return (float(v[0]), float(v[1])) if np.hypot(*v) <= 1.0 else None


def _points_of(p):
    """`points_in` of a row, in a pool's worker (`_init`)."""
    return points_in(_G["clip"], p, _G["bad"])


def _frame_peaks(clip, masks, n, k=K):
    """One frame's peaks, in this process: for a test, or for looking at what the residual saw."""
    _init(clip, not_scene(clip, masks), k, not_scene(clip, masks, EDGE_STILL))
    return _frame(n)[1]


def not_scene(clip, masks, border=30):
    """Where a residual is not to be believed: the static masks, grown, and the frame's edge."""
    bad = ndimage.binary_dilation(masks["blocks"] | masks["graphics"], iterations=6)
    bad[:border, :] = bad[-border:, :] = True
    bad[:, :border] = bad[:, -border:] = True
    return bad


# ---- 1, 2 on a graphics card ----------------------------------------------------------------------------------------
# Where a card is in use (`gpu.card`), `search` searches each frame in this process: the frame's array arithmetic on the
# card (its grey, the two warps and `onto`'s test, the double differences, `peaks`' smoothing, medians and the order of
# its maxima, the still pass's residual), the background's phase correlations on threads of the CPU beside it, every
# frame read once. Each step is the CPU's own arithmetic, so the frame's peaks are `_frame`'s to the bit, and so is the
# list (docs/method.md, section 81). Where the CPU's arithmetic cannot be had on the card -- the transforms of
# `background_shift`, which NumPy makes by pocketfft and the card by cuFFT -- the CPU makes it.
ON_CARD = True          # False: Find searches on the CPUs' pool where a card is in use too (a test's switch, and a way back)
CARD_WAITING = 48       # frames searched ahead, at most, of the oldest whose still pass waits for its `still_again`
CARD_READERS = 16       # threads, at most, that read the frames and correlate the background beside the card
CARD_CANDIDATES = 16384  # of a residual's places over its threshold, sorted on the card, how many come back at a time

# SciPy's arithmetic, step for step, compiled with nothing fused (`--fmad=false`) so that every product and every sum is
# rounded where SciPy's are (scipy/ndimage/src: ni_filters.c `NI_Correlate1D` and ni_support.c's line extension;
# ni_interpolation.c `NI_ZoomShift` with ni_splines.c's weights). A Gaussian's weights are symmetric to the bit, so SciPy
# takes its symmetric branch: the centre's product, then from the outermost pair inwards each pair's sum times its weight,
# in double, the result rounded once to the frame's single precision; its "reflect" repeats a line's end pixel. Its
# linear shift with "nearest": each output pixel's place in double, the weight of the lower neighbour 1 - t and of the
# upper 1 less that, the four products taken row weight first, summed from 0 in the order (0,0), (0,1), (1,0), (1,1).
# The grey's division by 3 is `__fdiv_rn`, correctly rounded as NumPy's is: written `s / 3.0f` the compiler multiplies by
# a reciprocal, and a third of a 1080p frame's pixels came out a bit apart (2026-11-18).
_CARD_SOURCE = r"""
__device__ __forceinline__ long long mcd_reflect(long long i, long long L)
{
    long long p = 2 * L, m = i % p;
    if (m < 0) m += p;
    return m < L ? m : p - 1 - m;
}

template <typename T>
__device__ __forceinline__ void mcd_correlate_sym_t(const T* in, T* out, const double* w, int size1, int H, int W, int axis)
{
    long long t = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (t >= (long long)H * W) return;
    long long y = t / W, x = t % W;
    const double* fw = w + size1;
    double acc;
    if (axis == 0) {
        acc = (double)in[y * W + x] * fw[0];
        for (int jj = -size1; jj < 0; jj++)
            acc += ((double)in[mcd_reflect(y + jj, H) * W + x] + (double)in[mcd_reflect(y - jj, H) * W + x]) * fw[jj];
    } else {
        const T* row = in + y * W;
        acc = (double)row[x] * fw[0];
        for (int jj = -size1; jj < 0; jj++)
            acc += ((double)row[mcd_reflect(x + jj, W)] + (double)row[mcd_reflect(x - jj, W)]) * fw[jj];
    }
    out[t] = (T)acc;
}

template <typename T>
__device__ __forceinline__ void mcd_shift_linear_t(const T* in, T* out, double sy, double sx, int H, int W)
{
    long long t = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (t >= (long long)H * W) return;
    double cy = (double)(t / W), cx = (double)(t % W);
    cy += sy;
    cy += 0.0;
    cx += sx;
    cx += 0.0;
    double fy = floor(cy), fx = floor(cx);
    long long y0 = (long long)fy, x0 = (long long)fx, y1 = y0 + 1, x1 = x0 + 1;
    double wy0 = 1.0 - (cy - fy), wx0 = 1.0 - (cx - fx), wy1 = 1.0, wx1 = 1.0;
    wy1 -= wy0;
    wx1 -= wx0;
    y0 = y0 < 0 ? 0 : (y0 > H - 1 ? H - 1 : y0);
    y1 = y1 < 0 ? 0 : (y1 > H - 1 ? H - 1 : y1);
    x0 = x0 < 0 ? 0 : (x0 > W - 1 ? W - 1 : x0);
    x1 = x1 < 0 ? 0 : (x1 > W - 1 ? W - 1 : x1);
    double acc = 0.0, c;
    c = (double)in[y0 * W + x0]; c *= wy0; c *= wx0; acc += c;
    c = (double)in[y0 * W + x1]; c *= wy0; c *= wx1; acc += c;
    c = (double)in[y1 * W + x0]; c *= wy1; c *= wx0; acc += c;
    c = (double)in[y1 * W + x1]; c *= wy1; c *= wx1; acc += c;
    out[t] = (T)acc;
}

// Single precision is what Find computes in; double, the same arithmetic with no rounding at the end, is how the suite
// holds the sums themselves to SciPy's, to the bit (a frame in double is filtered and shifted by SciPy in double).
extern "C" __global__ void mcd_correlate_sym(const float* in, float* out, const double* w, int size1, int H, int W, int axis)
{ mcd_correlate_sym_t<float>(in, out, w, size1, H, W, axis); }
extern "C" __global__ void mcd_correlate_sym64(const double* in, double* out, const double* w, int size1, int H, int W, int axis)
{ mcd_correlate_sym_t<double>(in, out, w, size1, H, W, axis); }
extern "C" __global__ void mcd_shift_linear(const float* in, float* out, double sy, double sx, int H, int W)
{ mcd_shift_linear_t<float>(in, out, sy, sx, H, W); }
extern "C" __global__ void mcd_shift_linear64(const double* in, double* out, double sy, double sx, int H, int W)
{ mcd_shift_linear_t<double>(in, out, sy, sx, H, W); }

extern "C" __global__
void mcd_grey(const unsigned char* rgb, float* out, long long n)
{
    long long t = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (t >= n) return;
    float s = (float)rgb[3 * t] + (float)rgb[3 * t + 1];
    s = s + (float)rgb[3 * t + 2];
    out[t] = __fdiv_rn(s, 3.0f);
}
"""
_CARD_THREADS = 256
_card_code = {}         # each card's compiled kernels, or why it would not take them
_card_weights = {}      # (card, sigma): SciPy's Gaussian weights on the card, and the radius


def _card_kernels(c):
    """The card `c`'s own code for Find's frame ({name: kernel}), compiled once a card; a str saying why not where the
    card would not take it (said once, and Find searches on the CPUs)."""
    got = _card_code.get(id(c))
    if got is None:
        try:
            mod = c.xp.RawModule(code=_CARD_SOURCE, options=("--fmad=false",))
            got = {name: mod.get_function(name) for name in ("mcd_correlate_sym", "mcd_correlate_sym64", "mcd_shift_linear",
                                                             "mcd_shift_linear64", "mcd_grey")}
            for fn in got.values():
                fn.compile() if hasattr(fn, "compile") else None
        except Exception as e:                                  # noqa: BLE001 -- a compiler's refusal comes in many kinds
            got = f"{type(e).__name__}: {str(e).strip()[:300]}"
            import sys
            print(f"mcdonald: the graphics card would not take Find's search ({got}). Find searches on the CPUs: the "
                  "same list, more slowly.", file=sys.stderr, flush=True)
        _card_code[id(c)] = got
    return got


def _launch(kernel, size, args):
    kernel(((int(size) + _CARD_THREADS - 1) // _CARD_THREADS,), (_CARD_THREADS,), args)


def _grey_on(c, rgb):
    """`clip.grey_of` of a frame's bytes (`clip.rgb8`) on the card: (r + g + b) / 3 in single precision, each sum rounded
    as NumPy rounds it, so the grey is `Clip.grey`'s to the bit."""
    if not c.real:
        from .clip import grey_of
        return grey_of(np.asarray(rgb).astype(np.float32))
    H, W = rgb.shape[:2]
    out = c.xp.empty((H, W), c.xp.float32)
    _launch(_card_kernels(c)["mcd_grey"], H * W, (c.xp.ascontiguousarray(rgb), out, np.int64(H * W)))
    return out


def _gaussian_on(c, x, sigma):
    """`ndimage.gaussian_filter(x, sigma)` of a single- (or double-) precision frame on the card, to the bit (SciPy's
    arithmetic, above; its weights are SciPy's own, read off a unit impulse it filters: each weight once times one). A
    frame shorter than the kernel's radius, which SciPy reflects more than once, is filtered by SciPy."""
    if not c.real:
        return c.ndimage.gaussian_filter(x, sigma)
    key = (id(c), float(sigma))
    if key not in _card_weights:
        r = int(4.0 * float(sigma) + 0.5)
        e = np.zeros(2 * r + 1)
        e[r] = 1.0
        _card_weights[key] = (c.up(ndimage.gaussian_filter1d(e, sigma, mode="constant")), r)
    w, r = _card_weights[key]
    H, W = x.shape
    if r > min(H, W) or x.dtype not in (np.float32, np.float64):
        return c.up(ndimage.gaussian_filter(c.down(x), sigma))
    k = _card_kernels(c)["mcd_correlate_sym" if x.dtype == np.float32 else "mcd_correlate_sym64"]
    x = c.xp.ascontiguousarray(x)
    for axis in (0, 1):
        out = c.xp.empty_like(x)
        _launch(k, H * W, (x, out, w, np.int32(r), np.int32(H), np.int32(W), np.int32(axis)))
        x = out
    return x


def _shift_on(c, g, dx, dy):
    """`ndimage.shift(g, (-dy, -dx), order=1, mode="nearest")` of a single- (or double-) precision frame on the card, to
    the bit."""
    if not c.real or g.dtype not in (np.float32, np.float64):
        return c.ndimage.shift(g, (-dy, -dx), order=1, mode="nearest") if not c.real else \
            c.up(ndimage.shift(c.down(g), (-dy, -dx), order=1, mode="nearest"))
    H, W = g.shape
    g = c.xp.ascontiguousarray(g)
    out = c.xp.empty_like(g)
    _launch(_card_kernels(c)["mcd_shift_linear" if g.dtype == np.float32 else "mcd_shift_linear64"], H * W,
            (g, out, np.float64(-(-dy)), np.float64(-(-dx)), np.int32(H), np.int32(W)))
    return out


def _medians_on(c, rows):
    """[`np.median(r)` for r in rows], `rows` (R x L, single precision) on the card: each sorted there, and NumPy's
    median of its middle value or two (the mean of two in single precision), which is NumPy's median of all of it. One
    trip back for all of them. A row at a time: CuPy sorts a two-dimensional array along its rows by comparison, a row
    alone by radix, several times sooner."""
    xp = c.xp
    L = rows.shape[1]
    return [np.median(m) for m in c.down(xp.stack([xp.sort(r)[(L - 1) // 2:L // 2 + 1] for r in rows]))]


def _onto_on(c, g0, ga, gb, ok4, sa, sb):
    """`onto(g0, ga, ok)` and `onto(g0, gb, ok)` on the card, their shifts (`background_shift`'s, made on the CPU)
    given: ((ga or ga moved, the shift used), (the same of gb)). `ok4` is where ~bad is true at every fourth row and
    column, flat (the places `onto` tests the fit at, in the order a mask takes them): the four medians at once."""
    xp = c.xp
    ma, mb = _shift_on(c, ga, sa[0], sa[1]), _shift_on(c, gb, sb[0], sb[1])
    z = g0[::4, ::4]
    m = _medians_on(c, xp.stack([xp.abs(z - x[::4, ::4]).ravel()[ok4] for x in (ma, ga, mb, gb)]))
    return (ma, sa) if m[0] < 0.97 * m[1] else (ga, (0.0, 0.0)), (mb, sb) if m[2] < 0.97 * m[3] else (gb, (0.0, 0.0))


def _carried_on(c, g0, g, pan, m, ok4):
    """`_carried(g0, g, pan, m, ok)` on the card: g moved on by m x pan (`_shift_on`), kept only where it fits g0 better
    than g, by `onto`'s test (`ok4`: where ok is true at every fourth row and column, flat)."""
    moved = _shift_on(c, g, -(m * pan[0]), -(m * pan[1]))
    xp, z = c.xp, g0[::4, ::4]
    d = _medians_on(c, xp.stack([xp.abs(z - x[::4, ::4]).ravel()[ok4] for x in (moved, g)]))
    return moved if d[0] < 0.97 * d[1] else g


def _at_least(thr):
    """The least single-precision number at or above `thr`: a frame's value v is at or above `thr`, as `peaks` asks it
    (`float(v) < thr`, in double), exactly when it is at or above this, asked in single precision."""
    t = np.float32(thr)
    return t if float(t) >= thr else np.nextafter(t, np.float32(np.inf))


def _peaks_on(c, imgs, bad, ok, n_max=PER_FRAME, sigma=2.0, floor=4.0):
    """[`peaks(img, bad)` for img in imgs], residuals on the card (at most four): the same tuples (`_maxima_on`, then
    `_measured`)."""
    return _measured(*_maxima_on(c, imgs, bad, ok, n_max, sigma, floor))


def _maxima_on(c, imgs, bad, ok, n_max=PER_FRAME, sigma=2.0, floor=4.0):
    """`peaks`' maxima of each residual in `imgs`, on the card (at most four): (the kept places of each, their windows,
    the frame's height and width), for `_measured` to measure, on any thread of the CPU. The smoothing, the
    median and its spread on the card. `peaks` takes the highest place left, then sets the 41 x 41 square about it to
    zero, ten times or until what is left is below its threshold: so its maxima are the places at or above the
    threshold, highest first and, of two the same, the one first in the frame's order (`np.argmax`), each one kept unless
    a square already kept covers it. The card sorts those places so, every residual's in one sort (by residual, then the
    value's bits, which order as the values do, nothing here being below zero, then the place); the CPU goes down each
    residual's part of the list, CARD_CANDIDATES at a time, then reads every kept one's 25 x 25 window off the card at
    once, sets to zero what the squares kept before it cover, and measures it as `peaks` does. `ok` is the places of
    ~bad, flat."""
    xp = c.xp
    H, W = imgs[0].shape
    HW, R = H * W, len(imgs)
    S = []
    for img in imgs:
        s = _gaussian_on(c, xp.maximum(img, 0), sigma)
        S.append(xp.where(bad, xp.float32(0), s).ravel())             # `s[bad] = 0`, with no trip back for a mask
    F = xp.stack(S)
    V = F[:, ok]
    m = _medians_on(c, V)
    spread = _medians_on(c, xp.abs(V - c.up(np.array(m, np.float32))[:, None]))
    least = c.up(np.array([_at_least(max(6 * max(1.4826 * float(d), 0.5), floor)) for d in spread], np.float32))
    over = F >= least[:, None]
    count = c.down(over.sum(axis=1)).astype(np.int64)
    at = xp.flatnonzero(over)
    key = xp.sort(((at // HW).astype(xp.uint64) << xp.uint64(62))
                  | ((xp.uint64(0xFFFFFFFF) - F.ravel()[at].view(xp.uint32).astype(xp.uint64)) << xp.uint64(30))
                  | (at % HW).astype(xp.uint64))
    begin = np.concatenate([[0], np.cumsum(count)])
    kept = [[] for _ in range(R)]
    first = [np.arange(begin[r], begin[r] + min(count[r], CARD_CANDIDATES)) for r in range(R)]
    part = c.down(key[c.up(np.concatenate(first))]) if begin[-1] else np.zeros(0, np.uint64)
    done = 0
    for r in range(R):
        start = 0
        while True:
            got = part[done:done + len(first[r])] if start == 0 else c.down(key[begin[r] + start:begin[r] + min(count[r], start + CARD_CANDIDATES)])
            if start == 0:
                done += len(first[r])
            place = (got & np.uint64((1 << 30) - 1)).astype(np.int64)
            py, px = place // W, place % W
            alive = np.ones(len(place), bool)
            for y, x in kept[r]:
                alive &= (np.abs(py - y) > 20) | (np.abs(px - x) > 20)
            i = 0
            while len(kept[r]) < n_max and i < len(place):
                i += int(np.argmax(alive[i:]))                # the next place no square kept so far covers
                if not alive[i]:
                    break
                y, x = int(py[i]), int(px[i])
                kept[r].append((y, x))
                alive &= (np.abs(py - y) > 20) | (np.abs(px - x) > 20)
            start += CARD_CANDIDATES                          # ten squares rarely cover more than a part of the list
            if len(kept[r]) == n_max or start >= count[r]:
                break
    every = [(r, y, x) for r in range(R) for y, x in kept[r]]
    wins = None
    if every:
        rows = np.clip(np.array([np.arange(y - 12, y + 13) for _, y, _ in every]), 0, H - 1)
        cols = np.clip(np.array([np.arange(x - 12, x + 13) for _, _, x in every]), 0, W - 1)
        base = np.array([r * HW for r, _, _ in every])[:, None, None]
        wins = c.down(F.ravel()[c.up((base + rows[:, :, None] * W + cols[:, None, :]).ravel())]).reshape(len(every), 25, 25)
    return kept, wins, H, W


def _measured(kept, wins, H, W):
    """`peaks`' tuples of the maxima `_maxima_on` kept: each one's window, what the squares kept before it set to zero
    set to zero there, measured by `peaks`' own arithmetic. On the CPU, any thread."""
    out, j = [], 0
    for r in range(len(kept)):
        found = []
        for q, (y, x) in enumerate(kept[r]):
            y0, x0, y1, x1 = max(y - 12, 0), max(x - 12, 0), min(y + 13, H), min(x + 13, W)
            win = wins[j][y0 - y + 12:y1 - y + 12, x0 - x + 12:x1 - x + 12].copy()
            j += 1
            for qy, qx in kept[r][:q]:                        # what the squares kept before it set to zero
                a0, a1, b0, b1 = max(qy - 20, y0), min(qy + 21, y1), max(qx - 20, x0), min(qx + 21, x1)
                if a0 < a1 and b0 < b1:
                    win[a0 - y0:a1 - y0, b0 - x0:b1 - x0] = 0
            a = float(win[y - y0, x - x0])
            lab, _ = ndimage.label(win >= 0.5 * a)
            blob = lab == lab[y - y0, x - x0]
            ys, xs = np.nonzero(blob)
            w = win[blob]
            found.append((x0 + float((xs * w).sum() / w.sum()), y0 + float((ys * w).sum() / w.sum()), a, float(np.sqrt(blob.sum()))))
        out.append(found)
    return out


def _residual_maxima_on(c, g0, ga, gb, bad, ok):
    """`_maxima_on` of the brighter and the darker residual of g0 against ga and gb, on the card (`_polar` measures them)."""
    xp = c.xp
    return _maxima_on(c, (g0 - xp.maximum(ga, gb), xp.minimum(ga, gb) - g0), bad, ok)


def _polar(maxima):
    """The peaks of `_residual_maxima_on`'s two residuals, measured, the bright ones first, polarity last: `_frame`'s."""
    bright, dark = _measured(*maxima)
    return [(*p, +1) for p in bright] + [(*p, -1) for p in dark]


class _OnCard:
    """`_frame` for every frame of a search, in this process: the card does each frame's array arithmetic, threads of
    the CPU read the frames and make the background's phase correlations (`_spectrum` once a frame, `_shift_between`
    for each pair). A frame whose background is held still or nearly waits for its `still_again` on a thread while the
    card goes on with the frames after it (CARD_WAITING at most), and is given back in its order. Every array on the
    card is made, kept and let go in the card's own thread (`Card.run`)."""

    def __init__(self, card, clip, bad, bad_still, k, threads):
        from concurrent.futures import ThreadPoolExecutor
        self.card, self.clip, self.bad, self.bad_still, self.k = card, clip, bad, bad_still, k
        self.ok = ~bad
        self.m4, self.m2 = self.ok[::4, ::4], self.ok[::2, ::2]
        self.h = half_second(clip, k)
        self.reach = long_reach(clip, k)                   # how far back and ahead a frame's passes read: the long reach
        self.bytes = callable(getattr(clip, "rgb8", None))
        self.threads = ThreadPoolExecutor(max(1, int(threads)), thread_name_prefix="mcdonald-find")
        self.read, self.wide, self.pairs = {}, {}, {}      # frame: future of (bytes, half-size grey, transform); of the
        self.on = set()                                    # half-size transform; of the pair's two shifts. On the card.
        self.fed = clip.n0 - 1
        self.dev = {}                                      # frame: its grey on the card (only in the card's thread)
        card.run(self._start)

    # -- in the card's thread
    def _start(self):
        xp = self.card.xp
        self.bad_c, self.ok_c = self.card.up(self.bad), self.card.up(np.flatnonzero(self.ok.ravel()))
        self.bad_still_c = self.card.up(self.bad_still)
        self.ok_still_c = self.card.up(np.flatnonzero(~self.bad_still.ravel()))
        self.ok4_c = self.card.up(np.flatnonzero(self.ok[::4, ::4].ravel()))
        self.ok4_still_c = self.card.up(np.flatnonzero((~self.bad_still)[::4, ::4].ravel()))
        self.xp = xp

    def _put(self, rgbs):
        for n, rgb in rgbs.items():
            self.dev[n] = _grey_on(self.card, self.card.up(rgb)) if rgb.ndim == 3 else self.card.up(rgb)
        rgbs.clear()

    def _k_pass(self, n, rgbs, sa, sb):
        self._put(rgbs)
        g0 = self.dev[n]
        (ga, sa), (gb, sb) = _onto_on(self.card, g0, self.dev[n - self.k], self.dev[n + self.k], self.ok4_c, sa, sb)
        return _residual_maxima_on(self.card, g0, ga, gb, self.bad_c, self.ok_c), sa, sb

    def _still_pass(self, n, a, b, rgbs, pan=None):
        """The still pass's residual maxima of frame n against a and b (or the long pass's), on the card; with `pan`, the
        two brought onto n's background first (`_carried`)."""
        self._put(rgbs)
        g0, ga, gb = self.dev[n], self.dev[a], self.dev[b]
        if pan is not None:
            ga, gb = (_carried_on(self.card, g0, ga, pan, n - a, self.ok4_still_c),
                      _carried_on(self.card, g0, gb, pan, n - b, self.ok4_still_c))
        return _residual_maxima_on(self.card, g0, ga, gb, self.bad_still_c, self.ok_still_c)

    def _pan_fits(self, a, b, pan, rgbs):
        """`long_again`'s test on the card: frame a moved by the pan over (b - a) frames fits b better than a does."""
        self._put(rgbs)
        ga, gb = self.dev[a], self.dev[b]
        moved = _shift_on(self.card, ga, -((b - a) * pan[0]), -((b - a) * pan[1]))
        xp, z = self.card.xp, gb[::4, ::4]
        d = _medians_on(self.card, xp.stack([xp.abs(z - x[::4, ::4]).ravel()[self.ok4_c] for x in (moved, ga)]))
        return bool(d[0] < 0.97 * d[1])

    def _pan_misfits(self, n, ab, pan, rgbs):
        """`_pan_misfits` with the card, where the still pass looks (`ok4_still_c`): the differences made on the card,
        their means NumPy's, here (the same numbers in the same order)."""
        self._put(rgbs)
        xp, g0, rows = self.card.xp, self.dev[n], []
        z = g0[::4, ::4]
        for m in ab:
            g = self.dev[m]
            for x in (_shift_on(self.card, g, -((n - m) * pan[0]), -((n - m) * pan[1])), g):
                rows.append(xp.abs(z - x[::4, ::4]).ravel()[self.ok4_still_c])
        return [np.mean(r) for r in self.card.down(xp.stack(rows))]

    def _drop(self, below):
        for m in [m for m in self.dev if m < below]:
            del self.dev[m]

    def _free(self):
        self.dev.clear()
        self.bad_c = self.ok_c = self.bad_still_c = self.ok_still_c = self.ok4_c = None

    # -- on the CPU's threads
    def _reading(self, m):
        """[frame m for the card, until it is there; its grey at half size; its transform at a quarter]. A clip of frames
        on disk gives the card a frame's bytes (`Clip.rgb8`), and `clip.grey` at every second and every fourth pixel is
        `grey_of` of the bytes there: the same numbers. Any other clip (a drawn one) gives its grey."""
        from .clip import grey_of
        if self.bytes:
            rgb = self.clip.rgb8(m)
            half, quarter = (grey_of(rgb[::d, ::d].astype(np.float32)) for d in (2, 4))
            return [rgb, half, _spectrum(quarter, self.m4)]
        g = self.clip.grey(m)
        return [g, g[::2, ::2], _spectrum(g[::4, ::4], self.m4)]

    def _pair(self, n):
        k, read = self.k, self.read
        A = read[n].result()[2]
        return (_shift_between(A, read[n - k].result()[2], self.m4.shape, 4, 0),
                _shift_between(A, read[n + k].result()[2], self.m4.shape, 4, 0))

    def _wide(self, m):
        return _spectrum(self.read[m].result()[1], self.m2)

    def _again(self, a, b):
        return _still_reading(_shift_between(self.wide[a].result(), self.wide[b].result(), self.m2.shape, 2, 1, True), a, b)

    def _long(self, a, b):
        return _long_speed(_shift_between(self.wide[a].result(), self.wide[b].result(), self.m2.shape, 2, 1, True), a, b)

    # -- in the stage's thread
    def _pan_here(self, n, pan):
        """`_pan_here` with the card: each half's registration on the CPU (`_long`), its test and the misfits on the card."""
        clip, k, card = self.clip, self.k, self.card
        ab = _still_peak_frames(clip, n, k)
        if ab is None:
            return pan
        if _holds(card.run(self._pan_misfits, n, ab, pan, self._uploads((n, *ab)))):
            return pan
        a, b = _long_frames(clip, n, k)
        if n not in self.wide:
            self.wide[n] = self.threads.submit(self._wide, n)
        for p, q in ((a, n), (n, b)):
            v = self._long(p, q)
            if (v is not None and card.run(self._pan_fits, p, q, v, self._uploads((p, q)))
                    and _holds(card.run(self._pan_misfits, n, ab, v, self._uploads((n, *ab))))):
                return v
        return None

    def _feed(self, upto, frames_left):
        """Frames read up to `upto`, and the pairs of every frame of the search whose pair has been read."""
        upto = min(upto, self.clip.n1)
        while self.fed < upto:
            self.fed += 1
            self.read[self.fed] = self.threads.submit(self._reading, self.fed)
            n = self.fed - self.k
            if n in frames_left and n not in self.pairs:
                self.pairs[n] = self.threads.submit(self._pair, n)

    def _uploads(self, ms):
        """{frame: its bytes} of those of `ms` not on the card yet, each let go here once it is handed over."""
        got = {}
        for m in ms:
            if m not in self.on:
                r = self.read[m].result()
                got[m], r[0] = r[0], None
                self.on.add(m)
        return got

    def frames(self, frames, progress=None, stop=None, what=""):
        """(n, peaks, the background's px/frame, whether the still pass looked) for each frame, in order: `_frame`'s."""
        from collections import deque
        k, h, clip, card = self.k, self.h, self.clip, self.card
        left, ahead = set(frames), max(2 * self.threads._max_workers, k + self.reach + 2)
        waiting, done = deque(), 0
        if progress:
            progress(what, 0, len(frames))

        def finish(entry):
            n, found, sa, sb, v, again, longer = entry
            found = found.result()                                  # its maxima measured on a thread
            at_k, looked = len(found), False
            at_long = at_k
            if again is not None:                                   # held still or nearly over k frames
                again, sloped = again.result() or (None, False)
                if again is None and max(np.hypot(*sa), np.hypot(*sb)) <= STILL_SHIFT:
                    looked = True
                    pan = longer.result() if longer is not None else None
                    if pan is not None:                         # `long_again`'s test, on the card
                        a, b = _long_frames(clip, n, k)
                        if not card.run(self._pan_fits, a, b, pan, self._uploads((a, b))):
                            pan = None
                    if pan is not None:
                        pan = self._pan_here(n, pan)
                    ab = None if sloped else _still_peak_frames(clip, n, k)
                    if ab is not None:
                        found = found + _polar(card.run(self._still_pass, n, ab[0], ab[1], self._uploads(ab), pan))
                    at_long = len(found)
                    ab = _long_frames(clip, n, k)
                    if ab is not None:
                        found = found + _polar(card.run(self._still_pass, n, ab[0], ab[1], self._uploads(ab), pan))
                    v = pan or v
                else:
                    v = again or v
            return n, [(*p, *UNASKED, int(i >= at_k) + int(i >= at_long)) for i, p in enumerate(found)], v, looked

        for n in frames:
            self._feed(n + ahead, left)
            sa, sb = self.pairs.pop(n).result()
            maxima, sa, sb = card.run(self._k_pass, n, self._uploads((n - k, n, n + k)), sa, sb)
            found = self.threads.submit(_polar, maxima)          # measured on a thread while the card goes on
            v = ((sb[0] - sa[0]) / (2 * k), (sb[1] - sa[1]) / (2 * k))
            again = longer = None
            if np.hypot(*v) < SLOW:
                ab = _still_frames(clip, n, k)
                if ab is None:
                    again = _NONE
                else:
                    self._feed(ab[1], left)
                    for m in ab:
                        if m not in self.wide:
                            self.wide[m] = self.threads.submit(self._wide, m)
                    again = self.threads.submit(self._again, *ab)
                # The background over the long reach, asked ahead as `still_again` is (used only where the scene held
                # still over k and a second: `finish`)
                ab = _long_frames(clip, n, k)
                if ab is not None:
                    self._feed(ab[1], left)
                    for m in ab:
                        if m not in self.wide:
                            self.wide[m] = self.threads.submit(self._wide, m)
                    longer = self.threads.submit(self._long, *ab)
            waiting.append((n, found, sa, sb, v, again, longer))
            while waiting and (waiting[0][5] is None or waiting[0][5].done() or len(waiting) > CARD_WAITING):
                r = finish(waiting.popleft())
                done += 1
                if progress:                               # said, and Stop asked, before it is given (as `streamed` does)
                    progress(what, done, len(frames))
                if stop is not None and stop():
                    raise Stopped(what)
                yield r
            self._let_go(waiting[0][0] if waiting else n + 1, n + 1)
        while waiting:
            r = finish(waiting.popleft())
            done += 1
            if progress:
                progress(what, done, len(frames))
            if stop is not None and stop():
                raise Stopped(what)
            yield r

    def _let_go(self, oldest, nxt):
        """What no frame still to come will ask for: the card's greys and the CPU's readings before both the oldest
        frame waiting (its still pass reaches half a second back, its long pass and the long registration `reach`) and
        the next frame's k back."""
        below = min(oldest - self.reach, nxt - self.k)
        for d in (self.read, self.wide):
            for m in [m for m in d if m < below]:
                del d[m]
        self.on = {m for m in self.on if m >= below}
        self.card.run(self._drop, below)

    def close(self):
        self.threads.shutdown(wait=True, cancel_futures=True)
        try:
            self.card.run(self._free)
        except Exception:                                   # noqa: BLE001 -- a card that stopped may refuse this too
            pass
        self.card.tidy()


class _Ready:
    """A finished `still_again` that found nothing to say (no frames half a second away): `result()` is None."""

    @staticmethod
    def done():
        return True

    @staticmethod
    def result():
        return None


_NONE = _Ready()


# ---- 3: chains ---------------------------------------------------------------------------
def off_path(dx, dy, v, steps=1.0, tol=6.0, slack=0.0):
    """How far a point is from where a thing moving at v should be, as a share of what is
    allowed: > 1 is off its path. Generous along the track and tight across it. A fast
    object's steps are uneven along its track -- repeated frames and catch-up steps; PR113's
    are 92, 111 and 104 px -- but it does not leave its line, and on PR113 that is what
    tells the transit from a stray peak 60 px to one side of where it was going. `slack` is
    for a velocity that is itself uncertain: one taken from two peaks a frame apart, each
    good to a few pixels, points a fast thing's next step several pixels to one side."""
    tol = tol + slack
    speed = np.hypot(*v)
    if speed < 1e-6:
        return np.hypot(dx, dy) / tol
    ux, uy = v[0] / speed, v[1] / speed
    along, across = dx * ux + dy * uy, -dx * uy + dy * ux
    return np.maximum(np.abs(along) / (tol + 0.15 * speed * steps), np.abs(across) / (tol + 0.03 * speed * steps))


def chains(found, vmax=VMAX, tol=6.0, max_skip=2):
    """[(frames, peaks)]: same-polarity peaks at constant screen velocity, three or more,
    of steady size and amplitude unless there are six. The gate about the prediction widens
    with speed: PR113's object steps 92, 111 and 104 px in its three intervals.

    Every pair of peaks of one polarity within `vmax` a frame of each other, in a frame and one
    of the 1 + `max_skip` after it, begins a chain. Each is carried on frame by frame: the peak
    of its polarity nearest where it is heading (`off_path`) joins it if it is on its path, and
    the velocity is refitted from its two ends; more than `max_skip` frames in a row with none
    end it. A chain is the pair and what joined it.

    The pairs are carried on together, all of them a frame at a time (`_off_paths`), and not
    one after another to its end: each pair's arithmetic is `off_path`'s, in the same order, and
    the chains are the same, in the same order, each point the input's own peak -- on all 68 of
    PR051's calls in a Find of 3,000 frames and on drawn inputs (test_measurement). One after
    another (until 2026-11-15) this was the one process's wait in Find at many CPUs: 71 s of
    PR051's 87 s at 32 CPUs, a Python loop over a few numbers at a time; now 2 s (IDEAS G11)."""
    ns = sorted(found)
    arr = [np.array([(p[0], p[1], p[4]) for p in found[n]], float).reshape(-1, 3) for n in ns]
    # The pairs, in the order a chain is listed: by the first frame, then the second, then each peak's place in them.
    first, second, ai, bi = [], [], [], []
    for i, A in enumerate(arr):
        if not len(A):
            continue
        for j in range(i + 1, min(i + 2 + max_skip, len(ns))):
            B = arr[j]
            if not len(B):
                continue
            d = np.hypot(B[None, :, 0] - A[:, None, 0], B[None, :, 1] - A[:, None, 1])
            a, b = np.nonzero((d <= vmax * (ns[j] - ns[i])) & (A[:, None, 2] == B[None, :, 2]))
            first.append(np.full(len(a), i))
            second.append(np.full(len(a), j))
            ai.append(a)
            bi.append(b)
    if not first:
        return []
    first, second, ai, bi = (np.concatenate(x) for x in (first, second, ai, bi))
    frame = np.array(ns, np.int64)
    n0 = frame[first]                                           # each chain's first frame
    every = np.concatenate(arr)
    at = np.concatenate([[0], np.cumsum([len(A) for A in arr])])     # where each frame's peaks begin in `every`
    a, b = every[at[first] + ai], every[at[second] + bi]
    ax, ay, pol = a[:, 0], a[:, 1], a[:, 2]
    dt = frame[second] - n0
    vx, vy = (b[:, 0] - ax) / dt, (b[:, 1] - ay) / dt
    last_n, lastx, lasty = frame[second], b[:, 0].copy(), b[:, 1].copy()
    miss = np.zeros(len(first), np.int64)
    order = np.argsort(second, kind="stable")                   # each is carried on from the frame after its second
    begins = np.searchsorted(second[order] + 1, np.arange(len(ns) + 1))
    on = np.empty(0, np.int64)                                  # the chains still going
    joined = []                                                 # (chain, frame's place, peak) for every peak that joined one
    for p, C in enumerate(arr):
        on = np.concatenate([on, order[begins[p]:begins[p + 1]]])
        if not len(on):
            continue
        if len(C):
            q = frame[p]
            gap = q - last_n[on]
            px, py = lastx[on] + vx[on] * gap, lasty[on] + vy[on] * gap
            slack = 8.0 * gap / (last_n[on] - n0[on])            # the velocity is as good as its baseline is long
            dd = np.where(C[None, :, 2] == pol[on, None],
                          _off_paths(C[None, :, 0] - px[:, None], C[None, :, 1] - py[:, None], vx[on], vy[on], gap,
                                     tol, slack), np.inf)
            j = np.argmin(dd, axis=1)
            hit = dd[np.arange(len(on)), j] <= 1.0
            h, c = on[hit], C[j[hit]]
            joined.append(np.stack([h, np.full(len(h), p), j[hit]], axis=1))
            vx[h], vy[h] = (c[:, 0] - ax[h]) / (q - n0[h]), (c[:, 1] - ay[h]) / (q - n0[h])      # refit from the ends
            last_n[h], lastx[h], lasty[h], miss[h] = q, c[:, 0], c[:, 1], 0
            missed = on[~hit]
        else:
            missed = on
        miss[missed] += 1
        on = on[miss[on] <= max_skip]
    joined = np.concatenate(joined) if joined else np.empty((0, 3), np.int64)
    if not len(joined):
        return []
    joined = joined[np.argsort(joined[:, 0], kind="stable")]    # by chain, each chain's in frame order
    # The chains that something joined, in the pairs' order: each is its pair and then those, as places in `every`.
    got, length = np.unique(joined[:, 0], return_counts=True)
    length += 2
    begin = np.concatenate([[0], np.cumsum(length)[:-1]])
    seq = np.empty(int(length.sum()), np.int64)
    seq[begin], seq[begin + 1] = at[first[got]] + ai[got], at[second[got]] + bi[got]
    rest = np.ones(len(seq), bool)
    rest[begin] = rest[begin + 1] = False
    seq[rest] = at[joined[:, 1]] + joined[:, 2]
    amp = np.array([p[2] for n in ns for p in found[n]], float)[seq]
    size = np.array([p[3] for n in ns for p in found[n]], float)[seq]
    keep = (length >= 6) | ((np.maximum.reduceat(amp, begin) <= 2.0 * np.minimum.reduceat(amp, begin))
                            & (np.maximum.reduceat(size, begin) <= 1.6 * np.minimum.reduceat(size, begin)))
    peak = [p for n in ns for p in found[n]]
    of = [n for n in ns for _ in found[n]]
    seq = seq.tolist()
    return [([of[g] for g in seq[s:s + L]], [peak[g] for g in seq[s:s + L]])
            for s, L in zip(begin[keep].tolist(), length[keep].tolist())]


def _off_paths(dx, dy, vx, vy, steps, tol, slack):
    """`off_path` for many velocities at once: row r is `off_path(dx[r], dy[r], (vx[r], vy[r]), steps[r], tol,
    slack[r])`, every number the same to the bit."""
    tol = tol + slack
    speed = np.hypot(vx, vy)
    with np.errstate(divide="ignore", invalid="ignore"):
        ux, uy = (vx / speed)[:, None], (vy / speed)[:, None]
    along, across = dx * ux + dy * uy, -dx * uy + dy * ux
    out = np.maximum(np.abs(along) / (tol + 0.15 * speed * steps)[:, None],
                     np.abs(across) / (tol + 0.03 * speed * steps)[:, None])
    held = speed < 1e-6
    if held.any():
        out[held] = np.hypot(dx[held], dy[held]) / tol[held, None]
    return out


def lasting(raw, span, speed=STILL_SPEED):
    """The still pass's chains held to what the pass is for: a thing the residual at k could not
    see. Such a thing lasts -- it is in the frame at least the half second the pass compares
    across (`span`) -- and it is slow: what moves a pixel a frame or more has moved enough in k
    frames for the residual there to have it (a 5 px spot of 60 grey levels leaves 3 at a third
    of a pixel a frame and 10 at a pixel; a faint one less, but then the still pass has little
    of it either). What the pass finds besides is the sky's own change over half a second (dim
    broad patches, 4 or 5 grey levels on a Boson), which lines up by chance three frames at a
    time at any speed under VMAX -- thirty rows of them on flyer 1, every one weak, each costing
    a `points_in` -- and, under a still camera, a sea's waves, at 105-125 grey levels and two or
    three pixels a frame (PR149)."""
    return [c for c in raw if c[0][-1] - c[0][0] >= span and np.hypot(*_velocity(*c)) <= speed]


def _velocity(fr, pts):
    t = np.array(fr, float)
    return float(np.polyfit(t, [p[0] for p in pts], 1)[0]), float(np.polyfit(t, [p[1] for p in pts], 1)[0])


def things(raw):
    """The chains as things: the longest first, a chain most of whose points are already in
    a longer one dropped, and the pieces of one thing joined -- the later piece starts
    where the earlier was heading, at much the same velocity."""
    raw = sorted(raw, key=lambda c: -len(c[0]))
    kept, taken = [], set()
    for fr, pts in raw:
        key = {(n, round(p[0]), round(p[1])) for n, p in zip(fr, pts)}
        if len(key & taken) <= 0.5 * len(key):
            kept.append([list(fr), list(pts)])
            taken |= key
    kept.sort(key=lambda c: c[0][0])
    joined = []
    for fr, pts in kept:
        v = _velocity(fr, pts)
        for J in joined:
            gap, vj = fr[0] - J[0][-1], J[2]
            if 0 < gap <= 30 and J[1][-1][4] == pts[0][4]:
                pred = (J[1][-1][0] + vj[0] * gap, J[1][-1][1] + vj[1] * gap)
                if (off_path(pts[0][0] - pred[0], pts[0][1] - pred[1], vj, gap, 10.0) <= 1.0
                        and np.hypot(v[0] - vj[0], v[1] - vj[1]) <= max(2.5, 0.3 * np.hypot(*vj))):
                    J[0] += fr
                    J[1] += pts
                    J[2] = v
                    J[3] += 1
                    break
        else:
            joined.append([fr, pts, v, 1])
    return joined


# ---- 4, 5: what each is like, and the order ------------------------------------------------
def _on_the_path(fr, pts):
    """The points of a chain that lie on its own path. A chain of a fast thing is gated
    loosely, and picks up a stray peak or two past its end; a mark seeded from one of those
    would start the link somewhere the thing never was. A short chain is a straight line at
    constant velocity through two of its own points -- whichever two the most others agree
    with; a long one may curve, and loses only what stands well off a smooth fit."""
    fr, pts = list(fr), list(pts)
    t = np.array(fr, float)
    P = np.array([(p[0], p[1]) for p in pts], float)
    if 3 < len(fr) <= 12:
        best = None
        for i in range(len(fr)):
            for j in range(i + 1, len(fr)):
                v = (P[j] - P[i]) / (t[j] - t[i])
                d = P - (P[i] + np.outer(t - t[i], v))
                r = off_path(d[:, 0], d[:, 1], v)
                on = r <= 1.0
                key = (int(on.sum()), -float(r[on].sum()))
                if best is None or key > best[0]:
                    best = (key, on)
        if best[0][0] >= 3:
            keep = np.nonzero(best[1])[0]
            return [fr[i] for i in keep], [pts[i] for i in keep]
        return fr, pts
    for _ in range(3):
        if len(fr) <= 12:
            break
        t = np.array(fr, float)
        X, Y = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
        r = np.hypot(X - np.polyval(np.polyfit(t, X, 2), t), Y - np.polyval(np.polyfit(t, Y, 2), t))
        worst = int(np.argmax(r))
        if r[worst] <= max(8.0, 3.0 * float(np.sqrt((np.delete(r, worst) ** 2).mean()))):
            break
        del fr[worst], pts[worst]
    return fr, pts


def _own_centres(fr, pts, deg):
    """The chain's points as the centres of the thing itself (`thing_at`), if that is a
    better account of it than the residual's peaks: the thing is one size along the chain,
    and its centres lie on a path at least as smooth. Then (frames, [(x, y)], size, how
    much background is all round it); else None, and the residual's peaks stand. A small
    fast object is the same either way. A slow large one is a rim in the residual, wandering
    from the leading edge to the trailing one, and a steady centre in the frame. What is
    *not* one thing -- a peak on a cloud edge, whose nearest blob is a different one each
    frame -- fails both tests and stays as it was.

    A point where the thing has faded to nothing is left out. PR055's disc drifts into a
    dark gap between clouds at about frame 1300 and cannot be seen in it; the chain ran on
    six frames into the gap, the "thing" there was the gap, the last mark went on it, and
    the link -- which chooses its detector at the first and last marks -- linked nothing."""
    if len(pts[0]) < 11:
        return None
    t = np.array(fr, float)
    raw, own = np.array([(p[0], p[1]) for p in pts], float), np.array([(p[6], p[7]) for p in pts], float)
    size = np.array([p[8] for p in pts], float)
    med = float(np.median(size))
    same = (size >= med / 1.6) & (size <= med * 1.6)
    seen = np.array([p[10] for p in pts], float)
    if same.any():
        same &= seen >= 0.3 * float(np.median(seen[same]))

    def off(P, keep):
        """How far each point is from the line through its neighbours on either side, among
        the points kept. Local on purpose: PR142's object crosses 1800 px in a hundred
        frames under a camera that is not still, and no one parabola is within 6 px of all
        of that -- measured against one, whole stretches of a good track were thrown out."""
        k = np.nonzero(keep)[0]
        r = np.zeros(len(t))
        for i in range(len(t)):
            a, b = k[k < i], k[k > i]
            if len(a) and len(b):
                a, b = a[-1], b[0]
                r[i] = np.hypot(*(P[i] - (P[a] + (P[b] - P[a]) * (t[i] - t[a]) / (t[b] - t[a]))))
            else:                                                 # an end: carried on from the two nearest
                q = (k[k > i][:2] if len(b) >= 2 else k[k < i][-2:]) if (len(a) >= 2 or len(b) >= 2) else []
                if len(q) == 2:
                    r[i] = np.hypot(*(P[i] - (P[q[0]] + (P[q[1]] - P[q[0]]) * (t[i] - t[q[0]]) / (t[q[1]] - t[q[0]]))))
        return r
    if same.sum() < 3 or same.mean() < 0.7:
        return None
    r_own, r_raw = off(own, same), off(raw, np.ones(len(t), bool))
    if float(np.median(r_own[same])) > float(np.median(r_raw)) + 1.5:
        return None
    # What stands off the line of its neighbours goes, the worst first and one at a time -- a stray point drags its
    # neighbours' lines toward itself, so taken all at once they would go with it. The scale is a median's, which
    # a stray point cannot widen for itself. (PR142, frame 172: the chain took the object's faint copy, 19 px back.)
    keep = same.copy()
    for _ in range(max(1, len(t) // 4)):
        r = off(own, keep)
        worst = int(np.argmax(np.where(keep, r, -1.0)))
        if r[worst] <= max(6.0, 4.5 * float(np.median(r[keep]))) or keep.sum() <= 3:
            break
        keep[worst] = False
    if keep.sum() < 3:
        return None
    k = np.nonzero(keep)[0]
    return [fr[i] for i in k], [tuple(own[i]) for i in k], med, float(np.median([pts[i][9] for i in k])), [pts[i] for i in k]


def describe(joined, found, vbg, still=None, slow=None):
    out = []
    still, slow = still or {}, slow or {}
    for fr, pts, _, parts in joined:
        fr, pts = _on_the_path(fr, pts)
        deg = 1 if len(fr) < 8 else 2                       # a long track may curve; a short one is a line
        own = _own_centres(fr, pts, deg)
        if own:
            fr, xy, size, around, pts = own
        else:
            xy, size = [(p[0], p[1]) for p in pts], float(np.median([p[3] for p in pts]))
            around = float(np.median([p[5] for p in pts])) if len(pts[0]) > 5 else 1.0
        t = np.array(fr, float)
        X, Y = np.array([c[0] for c in xy]), np.array([c[1] for c in xy])
        d = max(1, min(deg, len(fr) - 2))
        rx, ry = X - np.polyval(np.polyfit(t, X, d), t), Y - np.polyval(np.polyfit(t, Y, d), t)
        v = (float(np.polyfit(t, X, 1)[0]), float(np.polyfit(t, Y, 1)[0]))
        rel = np.array([(v[0] - vbg[n][0], v[1] - vbg[n][1]) for n in fr])
        flag = pts[0][11] if len(pts[0]) > 11 else 0
        own = (found, still, slow)[flag]                                      # the residual this chain's peaks came from

        def typical(n, pol):
            """The frame's typical peak of that polarity, in the residual this chain came from -- the
            still pass's residual, over half a second, runs to 105-125 grey levels on PR149's sea
            where the k pass's runs 12-25, and a ship's parts held against the k pass's stood out
            5 times and outranked the contact -- or, where that residual has none, the other's."""
            amps = ([q[2] for q in own.get(n, ()) if q[4] == pol]
                    or [q[2] for q in (found if own is still else still).get(n, ()) if q[4] == pol])
            return max(float(np.median(amps)), 1.0) if amps else 1.0
        out.append(Proposal(track={n: (float(c[0]), float(c[1])) for n, c in zip(fr, xy)}, dark=pts[0][4] < 0,
                            size_px=size, velocity=v,
                            against_background=float(np.median(np.hypot(rel[:, 0], rel[:, 1]))),
                            stands_out=min(float(np.median([p[2] / typical(n, p[4]) for n, p in zip(fr, pts)])), 5.0),
                            path_px=float(np.hypot(X[-1] - X[0], Y[-1] - Y[0])),
                            resid_px=float(np.sqrt((rx ** 2 + ry ** 2).mean())), company=0, parts=parts, all_round=around, seen=len(fr),
                            residual=flag))
    return out


def _at(p, n):
    """Where a proposal is at frame n: between the frames it was seen in, along the line
    between them; before or after them, carried on at its velocity."""
    ns = p.frames
    if n <= ns[0] or n >= ns[-1]:
        e = ns[0] if n <= ns[0] else ns[-1]
        return p.track[e][0] + p.velocity[0] * (n - e), p.track[e][1] + p.velocity[1] * (n - e)
    return (float(np.interp(n, ns, [p.track[m][0] for m in ns])), float(np.interp(n, ns, [p.track[m][1] for m in ns])))


TAPE_ALONG, TAPE_ACROSS, TAPE_SPEED = 120.0, 8.0, 0.15     # px, px, share: what makes a row of marks a scrolling tape


def is_tape(c, props):
    """Is c one of a row of marks that slide across the screen together -- a heading or altitude tape?
    Three or more others at its speed (to TAPE_SPEED) and in its direction (5 deg), over frames it was
    seen on, lying on one line along their motion: within TAPE_ACROSS of it across, spread over
    TAPE_ALONG or more along it. A tape's numbers and ticks do exactly that; a flock or a formation
    is a cluster, not a line along its own motion, and ground under a pan fills the frame. Said, not
    scored: `company` marks all of them down already (PR113's tape, 2026-09-21: "only marked down,
    not recognised")."""
    sc = float(np.hypot(*c.velocity))
    if sc < 1.0:
        return False
    u = np.array(c.velocity) / sc
    n = c.frames[len(c.frames) // 2]
    here = np.array(_at(c, n))
    row = [0.0]
    for o in props:
        if o is c or len(o.track) < 3 or not (o.frames[0] - 2 <= n <= o.frames[-1] + 2):
            continue
        so = float(np.hypot(*o.velocity))
        if abs(so - sc) > TAPE_SPEED * sc or np.dot(np.array(o.velocity) / max(so, 1e-9), u) < np.cos(np.radians(5)):
            continue
        d = np.array(_at(o, n)) - here
        if abs(-d[0] * u[1] + d[1] * u[0]) <= TAPE_ACROSS:
            row.append(float(d @ u))
    return len(row) >= 4 and max(row) - min(row) >= TAPE_ALONG


def score(props, company=True):
    """Count each thing's company, score it, and order the list. Scored again after the fold
    (`search`), the path is taken afresh from all a row was lent, but the company stands as it was
    counted among the pieces: counted again among the rows left, PR113's terrain under its pan
    lost most of its company to the fold and four of its rows went above the transit (2026-09-29)."""
    for c in props:
        X, Y = (np.array([c.track[n][i] for n in c.frames]) for i in (0, 1))
        c.path_px = float(np.hypot(X.max() - X.min(), Y.max() - Y.min()))    # the extent of all of it, lent frames included: a
        # track that wanders (PR144, the sensor following the object) is further across than from its first frame to its last
    # Each thing's first and last frames, once: its company and its tape are looked for only among the things seen while
    # it was (the rest are passed over below whatever else they are), in the list's order. The same counts to the bit;
    # on a long video this had been, with the fold, most of Find's time (2026-11-14).
    first = np.array([min(c.track) for c in props]) if props else np.zeros(0)
    last = np.array([max(c.track) for c in props]) if props else np.zeros(0)
    for c in props:
        sc, (a, b) = float(np.hypot(*c.velocity)), (c.frames[0], c.frames[-1])
        # The evidence is the chain's own points. Frames lent by pieces folded into the row do not add to it: a three-frame
        # piece on PR113 348-471, lent six frames, went from 0.54 to 2.16 and above the transit (2026-09-29).
        evidence = min((c.seen if c.seen is not None else len(c.track)) - 2, 12)
        if not company:
            c.score = float(evidence * c.stands_out * min(max(c.against_background / 3.0, c.against_background * (b - a) / 60.0), 1.0)
                            * min(c.path_px / 60.0, 1.0) / (1.0 + c.resid_px / (3.0 + 0.05 * sc)) / (1.0 + c.company) * (0.1 + c.all_round))
            continue
        c.company = 0
        for i in np.flatnonzero((first <= b) & (last >= a)):
            o, o0, o1 = props[i], int(first[i]), int(last[i])           # o.frames[0] and [-1], without sorting its frames again
            so = float(np.hypot(*o.velocity))
            # A direction needs a speed of a pixel a frame, or a way of 30 px made at its speed over its frames: PR149's
            # ship, drifting at 0.98 px a frame under a still camera, is seven rows going the same way (2026-09-29), a
            # flow like any other. At its speed, not its extent: six scattered peaks over 12 frames on PR144 had an
            # extent of 830 px at 1.4 px a frame, and counted as the followed object's company.
            way = min(sc * (b - a), so * (o1 - o0))
            if o is c or (min(sc, so) < 1.0 and way < 30.0) or len(o.track) < 4 or o0 > b or o1 < a:
                continue
            n = max(a, o0)
            cosang = (c.velocity[0] * o.velocity[0] + c.velocity[1] * o.velocity[1]) / (sc * so)
            if cosang > np.cos(np.radians(25)) and 0.5 <= sc / so <= 2.0:
                (cx, cy), (ox, oy) = _at(c, n), _at(o, n)
                if np.hypot(cx - ox, cy - oy) > 60:
                    c.company += 1                          # going the same way at the same time, somewhere else: a flow
        mid = c.frames[len(c.frames) // 2]
        c.tape = is_tape(c, [props[i] for i in np.flatnonzero((first - 2 <= mid) & (mid <= last + 2))])
        # Motion against the background: how fast (3 px a frame is the whole of it), or how far over the frames it was
        # seen in (60 px), whichever says more. At 60 frames a second a bird far off crawls a quarter of a pixel a frame
        # and crosses 285 px of a still sky in 18 s (Galileo flyer 1): the second is what says it moves.
        moved = max(c.against_background / 3.0, c.against_background * (b - a) / 60.0)
        c.score = float(evidence * c.stands_out * min(moved, 1.0) * min(c.path_px / 60.0, 1.0)
                        / (1.0 + c.resid_px / (3.0 + 0.05 * sc)) / (1.0 + c.company) * (0.1 + c.all_round))
    return sorted(props, key=lambda c: -c.score)


def _apart(c, b, shared):
    """How far piece c runs from row b, px, on the frames they share. On the frames both have
    a point on, where there are two or more, it is the distance between the two points: that
    is what tells the faint copy PR142's object drags a frame behind it (20 px back, on every
    frame) from the object. Where they interleave -- two chains that took turns at the same
    object's peaks -- it is the distance from c's point to the *line* between b's points on
    either side of it in time, not to a position interpolated by time: a clip with repeated
    frames (PR149) moves nothing on one frame and two steps on the next, and interpolation
    put the same object 15-19 px "from" itself and left it in three rows."""
    both = [n for n in shared if n in b.track]
    if len(both) >= 2:
        return _median([np.hypot(c.track[n][0] - b.track[n][0], c.track[n][1] - b.track[n][1]) for n in both])
    ns, d = b.frames, []
    for n in shared:
        i = int(np.searchsorted(ns, n))
        lo, hi = ns[max(i - 1, 0)], ns[min(i, len(ns) - 1)]
        P, A, B = np.array(c.track[n]), np.array(b.track[lo]), np.array(b.track[hi])
        seg = B - A
        t = float(np.clip(np.dot(P - A, seg) / np.dot(seg, seg), 0.0, 1.0)) if np.dot(seg, seg) > 0 else 0.0
        d.append(float(np.hypot(*(P - (A + t * seg)))))
    return _median(d)


def _median(values):
    """`float(np.median(values))` of a short list, the same to the bit -- the middle value, or the two middle ones added
    and halved, as NumPy does -- without making an array for each: the fold asks for tens of thousands, and NumPy's
    median of a few numbers takes 20 microseconds (2026-11-15). A NaN, or nothing, goes to NumPy, which says NaN."""
    s = sorted(values)
    if not s or any(x != x for x in s):
        return float(np.median(values))
    m = len(s) // 2
    return float(s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2)


FOLD_BLOCK = 64     # frames: `_fold` files its rows by block of this many frames


def distinct(props, near=30.0):
    """One row for one thing. A lower-scored proposal that runs beside a better one for the
    frames they share -- a piece of it that did not join, or the dark undershoot trailing a
    bright object -- is folded into it, and lends it the frames it alone saw.

    Again, until nothing more folds: a row that has just been lent a piece's frames may now
    run over a row it had nothing to do with a moment before. On PR144 the object came in
    three pieces, last, first and middle by score; the first was not where the last was
    heading sixty frames on, and became a row; the middle joined the last -- which then
    shared twenty-four frames with the first, to the pixel, and one pass left them two rows."""
    rows = _fold(props, near)
    while True:
        again = _fold(rows, near)
        if len(again) == len(rows):
            return again
        rows = again


def _fold(props, near):
    # Each row's first and last frames are kept beside it (`span`), brought up to date when a piece lends it frames,
    # rather than sorting its frames again for every frame of every piece it is held against; and a piece more than
    # 60 frames from a row is passed over at once: it shares no frame with it, and one after the other needs a gap of
    # 60 or less, so it could not fold there. The same rows to the bit; on a long video (PR051's 3,000 frames) the
    # fold had been most of Find's time (2026-11-14).
    # And the rows a piece could fold into are looked up, not looked through (2026-11-15): each row is filed under every
    # block of FOLD_BLOCK frames that its span, widened by 60 frames on each side, reaches into, filed again as it grows;
    # a piece is held only against the rows filed under the blocks its own span covers, in the rows' order. Every row
    # within 60 frames of it is among them, so it is the same fold. On PR051's 3,000 frames the passing over had been 29
    # million steps, a third of the fold.
    out, span, filed = [], [], {}

    def file(j, lo, hi):
        for k in range((lo - 60) // FOLD_BLOCK, (hi + 60) // FOLD_BLOCK + 1):
            filed.setdefault(k, set()).add(j)
    for c in props:
        cf = c.frames
        c0, c1 = cf[0], cf[-1]
        for j in sorted(set().union(*(filed.get(k, ()) for k in range(c0 // FOLD_BLOCK, c1 // FOLD_BLOCK + 1)))):
            b = out[j]
            b0, b1 = span[j]
            gap = max(c0 - b1, b0 - c1)
            if gap > 60:
                continue
            shared = [n for n in cf if b0 <= n <= b1]
            # Alike: the same polarity and much the same width (within two steps of `thing_at`'s ladder: at x1.6 PR144's
            # object, 8 px and found at 7, 11 and 17, stayed two rows). Only what is alike lends its frames, and only what is
            # alike is taken for a later piece of the same thing. PR055's disc, 24 px, heads into a dark gap between
            # clouds; twenty frames on, "where it was heading", the residual finds the gap itself, 104 px and standing
            # still. Folded in, its six frames put the proposal's last mark where there was nothing to see.
            alike = c.dark == b.dark and b.size_px / 2.5 <= c.size_px <= b.size_px * 2.5     # widths come off a ladder of x1.45 steps
            if shared:
                # Beside it is not on it. What runs within `near` of a better thing is folded into its row, but only
                # what runs *on* it may lend it frames: PR142's object drags a fainter copy of itself a frame behind,
                # 20 px back along the track, and its frames put the proposal's first marks on the copy. And on it at
                # its speed (as `things` asks of a piece it joins on the end): a piece lends every frame it has, not
                # only the shared ones, and on PR113 a ten-frame row of terrain under the pan took a long chain that
                # crossed its path within 8 px on two frames, with it an extent of 488 px and a score above the
                # transit's (2026-09-29, once the path was taken from all a row was lent).
                apart = _apart(c, b, shared)
                # ... at its speed, or on it for four frames or more with points on both (PR144's object turns, and its
                # pieces run at different speeds while lying on one another for forty frames).
                same_way = (sum(1 for n in shared if n in b.track) >= 4
                            or np.hypot(c.velocity[0] - b.velocity[0], c.velocity[1] - b.velocity[1]) <= max(2.5, 0.3 * np.hypot(*b.velocity)))
                same, alike = apart <= near, alike and apart <= 8.0 and same_way
            else:                                          # one after the other: is the later where the earlier was heading?
                # The velocity is asked first: it is cheap, and most pairs fail it; where it was asked second the path was
                # worked out for every pair alike and near in time (half a million on PR051's first 540 frames, 2026-11-15).
                n = c0 if c0 > b1 else c1
                same = (alike and gap <= 60
                        and np.hypot(c.velocity[0] - b.velocity[0], c.velocity[1] - b.velocity[1]) <= max(4.0, 0.4 * np.hypot(*b.velocity))
                        and off_path(c.track[n][0] - _at(b, n)[0], c.track[n][1] - _at(b, n)[1], b.velocity, gap, near) <= 1.0)
            if same:
                if alike:
                    for n in cf:
                        b.track.setdefault(n, c.track[n])
                    b.parts += c.parts
                    span[j] = (min(b0, c0), max(b1, c1))
                    file(j, *span[j])
                break
        else:
            out.append(c)
            span.append((c0, c1))
            file(len(out) - 1, c0, c1)
    return out


def order(joined, found, vbg, still, slow=None):
    """The list, best first, from the things (`things`, each of its peaks asked what its frame says of it): described,
    scored, folded, and scored again -- the fold needs the order, and a folded row's path is all it was lent. `search`
    makes every list it gives with this, and tools/find_replay.py makes a captured clip's list again with it, so the two
    cannot part."""
    props = describe(joined, found, vbg, still, slow)
    # The long pass's residual over 4 s has a peak on every edge that drifts and every texture that changes (a treeline,
    # waves, a roofline): its rows are listed only where they are a spot in the clear (method sections 90 and 95).
    props = [p for p in props if p.residual != 2 or p.all_round >= LONG_SPOT]
    return score(distinct(score(props)), company=False)


# ---- 9: one thing found at different times, on the link's say ---------------------------------
JOIN_ROWS = 12      # rows from the top of the list held against each other: as many as a list holds when nobody asks for more
JOIN_SEEN = 6       # frames a row must have been seen on to be asked about: where a chain stands without steady size (`chains`)
JOIN_GAP = 60       # frames at most from the end of one to the start of the next: the fold's own reach in time (`_fold`)
JOIN_STEP = 25.0    # px a frame: how far from where a spot should be the link looks for it (`autolink.GATE`'s first number)
JOIN_TESTS = 8      # pairs at most that one list asks the link about
JOINING = "Checking which of the spots found are one object"     # the step said meanwhile: the bar stands still, as for a list


def one_after_another(a, b):
    """(the earlier, the later) of two rows that could be one thing seen at two times, else None. Each was seen on
    JOIN_SEEN frames or more; they are alike as the fold asks (the same polarity, widths within two steps of the
    ladder); the later begins after the earlier ends, JOIN_GAP frames on at most; and it begins no further from where
    the earlier ended than the link could have followed a spot in that time -- JOIN_STEP px a frame, or the faster
    row's own speed where that is more -- and 30 px (the fold's `near`). Nothing is asked of their velocities: that is
    what the fold and `things` ask, and what a thing that turns does not keep. Nor is the reach the rows' own speed: a
    camera that follows its target and then centres it again carries the target across the screen faster than it ever
    moved while it was followed (the benchmark's IR_BIRD_017: two rows at 1 px a frame, the second beginning 65 px
    from the first's end 24 frames on). This only says which pairs are worth the link's time (`link_reaches`); it
    joins nothing."""
    if (a.seen if a.seen is not None else len(a.track)) < JOIN_SEEN or (b.seen if b.seen is not None else len(b.track)) < JOIN_SEEN:
        return None
    if a.dark != b.dark or not b.size_px / 2.5 <= a.size_px <= b.size_px * 2.5:
        return None
    first, later = (a, b) if a.frames[0] <= b.frames[0] else (b, a)
    f1, l0 = first.frames[-1], later.frames[0]
    if not 0 < l0 - f1 <= JOIN_GAP:
        return None
    reach = 30.0 + (l0 - f1) * max(float(np.hypot(*first.velocity)), float(np.hypot(*later.velocity)), JOIN_STEP)
    if np.hypot(later.track[l0][0] - first.track[f1][0], later.track[l0][1] - first.track[f1][1]) > reach:
        return None
    return first, later


def link_reaches(clip, masks, first, later, procs=None, stop=None, cache=None):
    """Is the row `later` the thing of the row `first`, seen again? Asked of the package's own link
    (`autolink.link_from_marks`), with the frames between them: {joined, forward, backward, size, dark}.

    The link is started from the last two marks `first` would be given (`seeds`) and left to follow the spot on, with
    no mark ahead of it, to the frame of `later`'s first mark: `forward` is how far from that mark it arrives, px, or
    None if it lost the spot on the way (two frames in a row with nothing like it, `autolink.END_GAP`) or was not on a
    spot there. `backward` is the same from `later`'s first two marks back to `first`'s last. The two are one thing
    where both arrive within the link's own tolerance for a mark (`autolink.mark_gate`: 6 px, a fifth of the spot's
    size above 30 px). So the pieces are joined on the same evidence a track is later held to: a spot like the marked
    one on every frame between, each a step from the last, that ends on a mark it was not started from
    (`Link.arrivals`' "first honest answer").

    Not on kinematics. A thing that turns leaves pieces at different velocities with a gap where it was slow -- the
    residual at k frames is blind to what moves under its own width in that time -- and where one piece was heading
    is not where the next begins. PR169 (2026-11-22, Jacob): one bird followed by an infrared camera, turning twice
    in 13.6 s, was three rows, frames 3-39, 68-251 and 261-406; the gaps are 29 and 10 frames, and the bird 45 and
    5 px from where it had been. Followed on from frame 39 the link arrives 0.4 px from the mark on 68, and from 251,
    0.3 px from the mark on 261. And a link with a mark ahead of it is not asked: over frames where the spot is not
    seen it holds the line between its marks (`autolink._link_held`), and would arrive at a second object that came
    up where the first had gone."""
    return marks_reach(clip, masks, first.seeds(), later.seeds(), procs=procs, stop=stop, cache=cache)


def marks_reach(clip, masks, sa, sb, procs=None, stop=None, cache=None, both=False):
    """`link_reaches`' question asked of marks: are the marks `sb` ({frame: (x, y)}, all after `sa`'s) on the thing the
    marks `sa` are on, seen again? The link from `sa`'s last two marks alone, with no mark ahead, must arrive on `sb`'s
    first mark, and the link from `sb`'s first two alone on `sa`'s last, each within `autolink.mark_gate`.
    {joined, forward, backward, size, dark, gate_forward, gate_backward}: `forward` and `backward` as `link_reaches`
    says them, each link's gate beside it. Find asks it of two rows' marks (`Proposal.seeds`); the report of objects
    made one on someone's word asks it of their marks where they meet (`stages.seams`, method section 127).

    Find's join stops at the first way that fails: the second link is not needed. With `both` the second is asked
    all the same, so that a report can say which way the link does not get there."""
    from . import autolink
    na, nb = sorted(sa), sorted(sb)
    out = dict(joined=False, forward=None, backward=None, size=None, dark=None)
    if len(na) < 2 or len(nb) < 2:
        return out
    a1, b0 = na[-1], nb[0]
    if b0 <= a1:
        return out
    cache = {} if cache is None else cache
    fails = False
    for name, marks, lo, hi, at, want in (("forward", {n: sa[n] for n in na[-2:]}, na[-2], b0, b0, sb[b0]),
                                          ("backward", {n: sb[n] for n in nb[:2]}, a1, nb[1], a1, sa[a1])):
        link = None
        for link in autolink.link_from_marks(clip, marks, masks=masks, n_lo=lo, n_hi=hi, procs=procs, stop=stop, cache=cache):
            pass
        if link is None or link.stopped or not link.track or at not in link.track:
            if not both or (link is not None and link.stopped):
                return out
            fails = True
            continue
        d = float(np.hypot(link.track[at][0] - want[0], link.track[at][1] - want[1]))
        out[name] = round(d, 2)
        if both:
            out[f"gate_{name}"] = autolink.mark_gate(link.size)
        if name == "forward":
            out.update(size=link.size, dark=link.dark)
        if d > autolink.mark_gate(link.size):
            if not both:
                return out
            fails = True
    out["joined"] = not fails
    return out


def joined(clip, props, masks, procs=None, stop=None, progress=None, asked=None):
    """The list with the rows that are one thing found at different times made one row (`one_after_another`,
    `link_reaches`): the better row is lent the other's frames and keeps its place and its score, the other leaves the
    list, and the rows under it move up. A row's `pieces` are the stretches it was found in, in order, and `describe`
    says how many. Again until nothing more joins: PR169's first row takes the second, and what they make takes the
    third.

    Only the first JOIN_ROWS rows are held against each other, so a list asked for with more rows (`look --more`)
    has the same first rows as one without; and JOIN_TESTS pairs at most are put to the link, the better rows' first
    and of those the nearest in time. `asked` keeps the link's answers, {(the earlier's last mark, the later's
    first): its fields}, for a caller that makes the list more than once."""
    rows = list(props)
    asked = {} if asked is None else asked
    tests = 0
    while True:
        top = rows[:JOIN_ROWS]
        pairs = []
        for i, p in enumerate(top):
            for j in range(i + 1, len(top)):
                pair = one_after_another(p, top[j])
                if pair is not None:
                    pairs.append((i, pair[1].frames[0] - pair[0].frames[-1], j, pair))
        for i, _, j, (first, later) in sorted(pairs, key=lambda t: t[:3]):
            sa, sb = first.seeds(), later.seeds()
            key = (max(sa), sa[max(sa)], min(sb), sb[min(sb)])
            if key not in asked:
                if tests >= JOIN_TESTS:
                    continue
                if progress:
                    progress(JOINING, None, None)
                tests += 1
                asked[key] = link_reaches(clip, masks, first, later, procs=procs, stop=stop)
            if asked[key]["joined"]:
                kept, lent = rows[i], rows[j]
                kept.pieces = sorted((kept.pieces or [(kept.frames[0], kept.frames[-1])])
                                     + (lent.pieces or [(lent.frames[0], lent.frames[-1])]))
                for n, xy in lent.track.items():
                    kept.track.setdefault(n, xy)
                kept.parts += lent.parts
                X, Y = (np.array([kept.track[n][k] for n in kept.frames]) for k in (0, 1))
                kept.path_px = float(np.hypot(X.max() - X.min(), Y.max() - Y.min()))     # the extent of all of it, as `score` takes it
                del rows[j]
                break
        else:
            return rows


# ---- 10: one thing found as several parts at once, on its outline's say ------------------------
BODY_SHARED = 3     # frames both rows were seen on, at least: the frames a chain needs
BODY_FRAMES = 5     # of those, spread over them, the frames whose outlines are read (`points_in`'s number)


def at_once(a, b):
    """The frames on which rows `a` and `b` were both seen, if they could be two parts of one thing seen at the same
    time: BODY_SHARED frames or more. Nothing is asked of their polarity or size: a helicopter's fuselage and its tail
    boom are different spots of one outline."""
    fs = sorted(set(a.track) & set(b.track))
    return fs if len(fs) >= BODY_SHARED else None


def one_outline(clip, a, b, frames):
    """Are rows `a` and `b` two parts of one thing? On BODY_FRAMES of the `frames` both were seen on, spread over them,
    the outline about each is read (`autolink.object_box`, the outline the template link takes an object by: the
    connected patch about the row's place that stands out of the sky by half as much as its strongest point there, and
    stands out of the sky right round it). Two parts of one thing give one patch, read at two levels: the patch about
    the fainter part, taken down to half of it, holds the stronger part's patch, so one outline's box lies wholly inside
    the other's. Two things with sky between them give two patches, and neither box holds the other. {frames,
    outlines, one_patch, one}: `outlines`, the frames read on which both rows have an outline; `one_patch`, those on
    which one box lies inside the other; `one` where that is so on more than half the frames read. No new threshold:
    the outline is the template link's, and the share a majority."""
    from .autolink import object_box
    look = sorted({frames[int(round(i))] for i in np.linspace(0, len(frames) - 1, min(BODY_FRAMES, len(frames)))})
    inside = lambda P, Q: Q["x0"] <= P["x0"] and P["x1"] <= Q["x1"] and Q["y0"] <= P["y0"] and P["y1"] <= Q["y1"]
    outlines = one_patch = 0
    for n in look:
        g = clip.grey(n)
        A, _ = object_box(g, a.track[n], dark=a.dark)
        B, _ = object_box(g, b.track[n], dark=b.dark)
        if A is not None and B is not None:
            outlines += 1
            one_patch += bool(inside(A, B) or inside(B, A))
    return dict(frames=look, outlines=outlines, one_patch=one_patch, one=bool(2 * one_patch > len(look)))


def bodies(clip, props, progress=None, asked=None):
    """The list with the rows that are parts of one thing seen at the same time made one row (`at_once`,
    `one_outline`): the better row keeps its place, its track and its score, and lists the other among its `body`
    parts; the other leaves the list, and the rows under it move up. Its track is not lent the other's places: they are
    another part's. Again until nothing more is made one. Only the first JOIN_ROWS rows are held against each other,
    as `joined` holds them. `asked` keeps the answers, {(the better row's first frame and place, the other's): fields},
    for a caller that wants them."""
    rows = list(props)
    asked = {} if asked is None else asked
    while True:
        top = rows[:JOIN_ROWS]
        for i, p in enumerate(top):
            for j in range(i + 1, len(top)):
                q = top[j]
                fs = at_once(p, q)
                if fs is None:
                    continue
                key = (p.frames[0], p.track[p.frames[0]], q.frames[0], q.track[q.frames[0]])
                if key not in asked:
                    if progress:
                        progress(JOINING, None, None)
                    asked[key] = one_outline(clip, p, q, fs)
                if asked[key]["one"]:
                    p.body = sorted((p.body or [(p.frames[0], p.frames[-1])]) + (q.body or [(q.frames[0], q.frames[-1])]))
                    p.parts += q.parts
                    del rows[j]
                    break
            else:
                continue
            break
        else:
            return rows


# ---- the whole search ------------------------------------------------------------------------
SHOW_SHARE = 4.0    # with `show` a number of seconds: a list waits at least this many times as long as the last took
LISTING = "Making the list of what was found so far"     # the step said while a list is made: the bar stands still meanwhile


def show_now(waited, took, every):
    """Whether `search`, showing its list at most every `every` seconds, makes one now: `waited` seconds since it
    last gave one (or began), the last having taken `took` seconds to make and to be shown. A list on a long video
    takes longer to make than a block of frames takes to search -- PR051's after 3,000 frames about 20 s at 30 rows,
    against 16 s a block at 4 CPUs and 2 s at 32 -- so it waits SHOW_SHARE times as long as the last took: the
    lists then take at most a fifth of this process's time, the rest is the search's, and the bar moves meanwhile
    (it moves as this process takes each frame's peaks, and does not while it makes a list)."""
    return waited >= max(every, SHOW_SHARE * took)


def search(clip, masks=None, n_lo=None, n_hi=None, k=K, procs=None, block=90, progress=None, stop=None, keep=12, show=True,
           enough=None, join=True):
    """Yields (frames done, frames in all, [Proposal], best first) as it goes, a block of
    frames at a time, so that a caller can show what has been found so far and stop when the
    object is on the list. `progress` and `stop` are mcdonald.progress's.

    With `show` False (`find`: a caller that wants only the last list) the list is made once,
    after the last block, and that is the one thing yielded. The chains are made block by block
    either way, so it is the same list to the bit. Making it after every block costs this one
    process the joining, the describing, the fold and the points of every chain found so far, so
    on a long video it grew faster than the frames done while the pool waited: in the 144-video
    catalog run (2026-11-14) Find was half of all the time, 0.26 s a frame at 4 CPUs on most
    videos and 0.75-0.89 s on the longest. PR051's first 1,500 frames took 753 s and its first
    3,000 took 3,138 s, 98 % of it this process; with the list made once (and `_fold` and `score`
    held to what is near in time), 518 s.

    With `show` a number of seconds (the window's Find) a list is made after a block only when
    `show_now` says so -- at most that often, and no oftener than leaves the search four fifths of
    this process -- and after the last block always: the same last list again, to the bit. The
    window's Find made one after every block until 2026-11-14 and took 924 s on PR051's 3,000.

    `enough` (the window's Stop) ends the search as `stop` does, but first yields the list of every
    frame looked at, those of the last part-block too, unless the last list yielded already had
    them all: with lists made seconds apart, the one showing when Stop is pressed can be some
    blocks old. `stop` ends it with nothing more (the person has taken a row, or closed the panel).

    With `join` (the default) the last list -- the one after the last block, or the one Stop asks for -- has the rows
    that are one thing found at different times made one row, on the link's say (`joined`): a thing that turns is found
    in pieces, and nothing before this step can tell that they are one (PR169). The lists shown on the way are not
    held to it: the link reads frames, and the pool is the search's until the last block is in. `mcdonald batch` asks
    for its lists without (its rule for what is one object is its own, and is recorded with what it made)."""
    n_lo, n_hi = max(n_lo or clip.n0, clip.n0) + k, min(n_hi or clip.n1, clip.n1) - k
    _searched(None, "")
    if n_hi - n_lo < 2:
        return
    if masks is None:
        masks = vf.static_masks(clip, progress=progress)
    bad, bad_still = not_scene(clip, masks), not_scene(clip, masks, EDGE_STILL)
    frames = list(range(n_lo, n_hi + 1))
    found, still, slow, vbg, raw, back = {}, {}, {}, {}, [], 40
    every = None if isinstance(show, bool) else float(show)

    def chained(first):
        """Chains are made afresh only where they could have changed: from `back` frames before this block on. One that
        began earlier is kept as it was; if it runs on into this block its continuation is a chain of its own, and
        `things` and `distinct` make one thing of the two. The still pass's peaks are chained apart from the residual's
        at k, and held to what that pass is for (`lasting`): the k pass's chains, and what is said of them, are as they
        were."""
        since = first - back
        return ([c for c in raw if c[0][0] < since]
                + chains({n: pk for n, pk in found.items() if n >= since})
                + lasting(chains({n: pk for n, pk in still.items() if n >= since}), half_second(clip, k))
                + lasting(chains({n: pk for n, pk in slow.items() if n >= since}), long_reach(clip, k), STILL_SPEED / LONG))

    def unasked(joined, begun=()):
        """`_in_frame`'s jobs, a frame each, for the peaks of `joined`'s things that are not answered (`told`) nor
        being answered (`begun`)."""
        need = {}
        for fr, pts, _, _ in joined:
            for n, p in zip(fr, pts):
                if (n, p) not in told and (n, p) not in begun:
                    need.setdefault(n, {})[p] = None
        return [(n, tuple(need[n]), looked[n]) for n in sorted(need)]

    def ask_ahead():
        """A list made as it goes, on the CPUs' fed pool: after each block that shows no list, what the frame says of the
        peaks of the things so far is begun on the pool and not waited for (the next list takes the answers in, `asked`).
        That is what the next list would ask of them, asked while the pool still searches: on 1080p, where a list's
        asking decodes each frame again, a list made after a block then waited seconds for it (PR144 at 16 workers).
        Not where the card searches: there the pool's CPUs are those the card's frame readers need, and asking ahead
        slowed PR144's search at 8 CPUs from 2.8 to 6.4 s (method section 93)."""
        jobs = unasked(things(raw), begun)
        if jobs:
            begun.update((n, p) for n, pks, _ in jobs for p in pks)
            ahead.append(pool.map_async(_in_frame, jobs, chunk(len(jobs), size_of(pool), 4)))

    def asked(joined):
        """The things with what the frame says of each of their peaks (`_in_frame`), where `_frame` left that unasked:
        on the pool, a frame a job, each peak asked once. Until 2026-11-18 `_frame` asked it of every peak as it searched
        the frame -- `thing_at`'s eight rungs and `all_round` twice, 79 % of Find's CPU on IR_BIRD_005 -- and most peaks
        are in no thing (method section 73). A list made as it goes asks so too (since 2026-11-19, method section 93):
        each list asks only of the peaks nothing before it asked (on the CPUs' pool `ask_ahead` has asked most), and while
        the pool still searches the frames, what it asks is begun within a run or two of each worker's (`progress.fed`)."""
        if not later:
            return joined
        while ahead:                                           # what was begun after the blocks before: taken in
            r = ahead.pop(0)
            if not stopped:                                    # (an ended pool answers nothing more: asked below)
                for n, pks, out in r.get():
                    told.update(((n, p), q) for p, q in zip(pks, out))
        jobs = unasked(joined)
        if pool is not None and not stopped:
            said = pool.imap(_in_frame, jobs, chunk(len(jobs), size_of(pool), 4))
        else:                                                  # no pool, or an ended one: here
            _init(clip, bad, k, bad_still, later)
            said = map(_in_frame, jobs)
        for n, pks, out in said:
            told.update(((n, p), q) for p, q in zip(pks, out))
        return [[fr, [told[(n, p)] for n, p in zip(fr, pts)], v, parts] for fr, pts, v, parts in joined]

    def listed(last=False):
        """Scored, folded, and scored again: the fold needs the order, and a folded row's path is all it was lent. The bar
        moves as this process takes each frame's peaks, so it stands still while a list is made -- on a long video for
        many seconds (PR051's at 3,000 frames, about 20 s): `progress` says so. The `last` list is the one whose rows the
        link is asked about (`joined`), where `join` says so: its rows are counted for their points first, as every
        list's are, so a joined row's points are those of the better piece."""
        if progress:
            progress(LISTING, got, len(frames))
        props = order(asked(things(raw)), found, vbg, still, slow)
        if last and join:
            # the frame's size first: a row's marks keep off the edge by it (`seeds`), and the link is asked from its marks;
            # on the CPU (`gpu.on(None)`), whatever card a caller's pass computes on, as the rows' points are below
            for p in props[:max(keep, JOIN_ROWS)]:
                p.frame_size = (clip.W, clip.H)
            with gpu.on(None):
                props = joined(clip, props, masks, procs=procs, stop=stop, progress=progress)
                props = bodies(clip, props, progress=progress)          # and parts of one outline seen at once (section 128)
        props = props[:keep]
        # Each row's points (`points_in`), on the pool where it has nothing else to do -- every frame searched, or the card
        # searching them -- or where it is fed a run or two ahead (`fed`: what is asked of it is begun at once), a row a
        # job: the same function of the same row and frames. In this process they were a second or more of every 1080p
        # list (36 ms a frame of PR149's, method section 81).
        # And on the CPU in this process too (`gpu.on(None)`), whatever card a caller's pass computes on: the spot
        # detector has a card version, which agrees with the CPU's to 2e-5 of a grey level, not to the bit.
        idle = pool is not None and not stopped and (card is not None or feeding or got == len(frames))
        with gpu.on(None):
            points = pool.map(_points_of, props, 1) if idle and len(props) > 1 else [points_in(clip, p, bad) for p in props]
        for p, n in zip(props, points):
            p.frame_size = (clip.W, clip.H)
            p.points = n
            p.why = p.describe()
        return props

    halt = stop if enough is None else (lambda: bool(enough()) or (stop is not None and bool(stop())))
    # One pool for the search: it goes on with the next block while this process makes chains of the last and the
    # caller shows them (until 2026-10-09 it waited for each block, idle, and at its tail). What the frame says of a peak
    # -- background all round, the thing it belongs to -- is asked of the peaks a thing is made of only (`asked`): for a
    # list made once, at the end (`show` False), then, with the pool fed every frame at once (`streamed`); for a list made
    # as it goes (the window's Find), as each list is made, with the pool fed a run or two a worker ahead (`fed`), so that
    # what a list asks of the pool is begun at once and not after the frames still to search. Until 2026-11-19 a list made
    # as it goes asked it of every peak as the frame was searched (ASK_LATER), the same answers (method section 93).
    # Where a graphics card is in use the frames are searched on it, in this process (`_card_frames`), and what the frame
    # says of a peak is asked as for the CPUs' pool, on the pool, which has no frames to search. The same peaks, the same
    # answers, the same list (docs/method.md, section 81).
    # Which of the two searches, the card or the CPUs' pool: the one measured to be faster for frames this size and the
    # CPUs this run may use, unless a person said which (`search_on`).
    n_workers = workers(procs, clip.W * clip.H)
    card = search_on(clip.W * clip.H, n_workers)
    if card is not None and clip.grey(clip.n0).dtype != np.float32:      # the card's code is for frames in single precision
        card = _searched(None, f"on {_cores(n_workers)}: the graphics card searches frames in single precision only")
    later, told, looked = show is False or card is not None or ASK_LATER, {}, {}
    feeding = later and show is not False                      # lists asked of the pool while it searches: `fed`
    stopped = False                                            # the pool ended (`streamed` ends it at Stop; `fed` does not)
    ahead, begun = [], set()                                   # `ask_ahead`'s jobs on the pool, and the peaks they ask
    pool = pool_of(n_workers, _init, (clip, bad, k, bad_still, later), pixels=clip.W * clip.H) if n_workers else None
    if pool is None or card is not None:                       # procs=0, or on the card: in this process
        _init(clip, bad, k, bad_still, later)
    got, shown, i, part, each = 0, 0, 0, [], None
    since_shown, took = time.monotonic(), 0.0
    try:
        if card is None:
            each = (fed if feeding and pool is not None else streamed)(pool, _frame, frames, chunksize=2, progress=progress,
                                                                        stop=halt, what="Motion search")
        else:
            each = _card_frames(card, clip, frames, bad, bad_still, k, n_workers, pool, progress, halt, "Motion search",
                                feeding)
        for i in range(0, len(frames), block):
            part = frames[i:i + block]
            with gpu.on(card) if card is not None else contextlib.nullcontext(), gpu.exactly():
                for n, pk, v, lk in itertools.islice(each, len(part)):
                    found[n], still[n], slow[n], vbg[n], looked[n] = ([p for p in pk if not p[11]], [p for p in pk if p[11] == 1],
                                                                      [p for p in pk if p[11] == 2], v, lk)
                    got += 1
            raw = chained(part[0])
            if i + block < len(frames) and (show is False or (every is not None
                                                              and not show_now(time.monotonic() - since_shown, took, every))):
                if feeding and pool is not None and card is None:      # (on the card the pool's CPUs are the card's
                    ask_ahead()                                        # readers' too: PR144's search slowed 2.8 -> 6.4 s)
                continue
            began = time.monotonic()
            props = listed(last=i + block >= len(frames))
            shown = got
            yield got, len(frames), props
            since_shown = time.monotonic()
            took = since_shown - began                         # the caller's part too: the window cuts each new row's strip
    except Stopped:
        # `streamed` has ended the pool; `fed`, and the card, have left it running, with no more frames to search
        stopped = not running(pool)
        if enough is None or not enough() or (stop is not None and stop()) or got == shown:
            raise
        if got > i:                                            # the part-block it was in: its frames are looked at too
            raw = chained(part[0])
        yield got, len(frames), listed(last=True)
        raise
    finally:
        if card is not None and each is not None:
            with gpu.exactly():                                # the card computed the CPU's numbers: no note that it took part
                each.close()                                   # the card's threads ended, and what it holds let go
        if pool is not None:
            pool.terminate()
            pool.join()


# ---- where Find searches: the card or the CPUs' pool ---------------------------------------------------------------
# The list is the same either way, to the bit (sections 81 and 82), so the choice is one of speed alone, and it is made
# where it is measured to be faster (the maintainer's decision 12, 2026-11-19): on the card for large frames, and for
# smaller ones where the run may use few CPUs, a person's own computer or one job of a batch that shares the CPUs.
# The rule asks only what a run knows before it starts: the frame's size, how many worker processes its pool would
# have (`progress.workers`: the CPUs it may use, to MOST_WORKERS unless a person allowed more, as memory allows), and
# whether a card is in use (`gpu.card`). A person's choice comes first, both ways (`find_card_asked`).
FIND_CARD_VAR = "MCDONALD_FIND_CARD"       # a person's choice: `mcdonald --find-card auto|yes|no`, or Preferences
FIND_CARD_AUTO, FIND_CARD_YES, FIND_CARD_NO = "auto", "yes", "no"
_FIND_CARD_WORDS = {FIND_CARD_AUTO: ("", "auto", "faster"), FIND_CARD_YES: ("yes", "on", "always", "card"),
                    FIND_CARD_NO: ("no", "off", "never", "cpu", "cpus")}
# The line, from the crossover grid (docs/method.md, section 82.1; jobs 12893, 12894, 12895, 12949): `propose.find` as
# `look` calls it, on the CPUs' pool and on the card, CPU, card, card, CPU in one job step of 2, 4, 8, 12, 16, 24, 32 and
# 64 CPUs, on nine clips of four frame sizes (320 x 256, 640 x 512, 1280 x 720, 1920 x 1080): 72 cells, the list the same
# in all. The two were even where a frame had about 22,000 pixels for each worker at 320 x 256 (3.7 workers) and at
# 640 x 512 (14.6), 33,000 at 1280 x 720 (27.7), and under 32,000 at 1080p (the card still 1.00-1.08 times as fast at 64).
# No line of this form is right on every cell: one over 28,800 (right for 1280 x 720 at 32 workers) is wrong for 640 x
# 512 at 12, where the card was 12-34 % faster. Any line from 20,500 to 27,000 has the least worst loss, 14 %: 1280 x 720
# at 32 workers goes to the card, which was 13 % slower than the pool on PR135 and 5 % on PR051. 25,000 also has the
# least worst and mean loss with each clip's speed-up drawn between the counts measured (17 % and 0.3 %).
CARD_PIXELS_PER_CORE = 25_000
_said_where = ""                   # what the last search said of where it searched (`searched_on`)


def find_card_asked():
    """A person's choice of where Find searches, from MCDONALD_FIND_CARD: FIND_CARD_AUTO (unset: where it is faster,
    `card_faster`), FIND_CARD_YES (on the card wherever one is in use) or FIND_CARD_NO (on the CPUs). A word it does
    not know is the default."""
    v = os.environ.get(FIND_CARD_VAR, "").strip().lower()
    return next((k for k, words in _FIND_CARD_WORDS.items() if v in words), FIND_CARD_AUTO)


def choose_find_card(value):
    """Find on the card `value` ("auto", "yes" or "no", or a word `find_card_asked` reads as one of them; None or "" is
    "auto") from now on, in this process and every one it starts: what `mcdonald --find-card` and Preferences do. A word
    it does not know is a ValueError that says which it knows."""
    v = str(value or "").strip().lower()
    if not any(v in words for words in _FIND_CARD_WORDS.values()):
        raise ValueError(f"--find-card takes auto, yes or no, not {value!r}")
    if v in _FIND_CARD_WORDS[FIND_CARD_AUTO]:
        os.environ.pop(FIND_CARD_VAR, None)
    else:
        os.environ[FIND_CARD_VAR] = v


def card_faster(pixels, n_workers):
    """Whether Find's search is faster on the card than on a pool of `n_workers` processes (0: none, this process
    alone), for frames of `pixels` pixels: the measured line, CARD_PIXELS_PER_CORE pixels for each worker. With the
    default pool (at most MOST_WORKERS, 32) that is frames of 800,000 pixels or more -- 1280 x 720 and larger -- and for
    fewer CPUs smaller ones: 640 x 512 on 13 or fewer, 320 x 256 on 3 or fewer."""
    return int(pixels) >= CARD_PIXELS_PER_CORE * max(int(n_workers), 1)


def _cores(n):
    n = max(int(n), 1)
    return f"{n} CPU core{'s' if n != 1 else ''}"


def _searched(card, words):
    """Keep what this search says of where it searched (`searched_on`), and give back `card`."""
    global _said_where
    _said_where = words
    return card


def searched_on():
    """Where the last of this process's searches searched, in words, for a log ("on the graphics card, ...: ..."); ""
    before any."""
    return _said_where


def search_on(pixels, n_workers):
    """The card Find searches frames of `pixels` pixels on, or None for the CPUs' pool of `n_workers`: a person's choice
    first (`find_card_asked`; `--gpu none` leaves no card at all), else the card where it is faster (`card_faster`).
    Only a card that is in use (`gpu.card`) and takes Find's code is used. Where the rule says the pool, the card is not
    even asked for, so a run with no other step on the card does not wait to start it. What it decided, and why, is
    kept for a log (`searched_on`)."""
    asked, cores = find_card_asked(), _cores(n_workers)
    if not ON_CARD:
        return _searched(None, f"on {cores} (propose.ON_CARD is off)")
    if asked == FIND_CARD_NO:
        return _searched(None, f"on {cores}, as asked (--find-card no)")
    if gpu.asked() == gpu.NONE:
        return _searched(None, f"on {cores}: the CPU only was chosen (--gpu none)")
    faster = card_faster(pixels, n_workers)
    if asked == FIND_CARD_AUTO and not faster:
        return _searched(None, f"on {cores}, which on frames this size are faster than a graphics card")
    c = gpu.card()
    if c is None:
        return _searched(None, f"on {cores}: no graphics card in use" + (f" ({gpu.why()})" if gpu.why() else ""))
    if c.real:
        try:
            with gpu.exactly():
                got = c.run(_card_kernels, c)
        except c.errors as e:
            gpu.gave_up(e, "starting Find's search")
            return _searched(None, f"on {cores}: the graphics card stopped as it started")
        if isinstance(got, str):
            return _searched(None, f"on {cores}: the graphics card would not take Find's search")
    why = "as asked (--find-card yes)" if asked == FIND_CARD_YES else f"which on frames this size is faster than {cores}"
    return _searched(c, f"on the graphics card, {c.name}, {why}")


def _card_frames(card, clip, frames, bad, bad_still, k, n_workers, pool, progress, stop, what, feeding=False):
    """`_frame` of each frame, in order, searched on the card (`_OnCard`), threads of the CPU beside it. Should the card
    stop part-way (`gpu.gave_up` says so), the frames not given yet are searched by the CPUs' `pool` (None: in this
    process), as they would have been: the same peaks, by the reference arithmetic -- `feeding` (lists asked of the pool
    as it goes), a run or two ahead (`fed`)."""
    on, done = None, 0
    try:
        on = _OnCard(card, clip, bad, bad_still, k, min(max(n_workers, 1), CARD_READERS))
        for r in on.frames(frames, progress, stop, what):
            done += 1
            yield r
        return
    except card.errors as e:
        gpu.gave_up(e, "searching the frames for what moves")
    finally:
        if on is not None:
            on.close()
    tell = (lambda text, i=None, total=None: progress(text, None if i is None else done + i, len(frames))) if progress else None
    yield from (fed if feeding and pool is not None else streamed)(pool, _frame, frames[done:], chunksize=2, progress=tell,
                                                                   stop=stop, what=what)


POINTS_FRAMES = 5       # of a proposal's frames, spread over it, that its points are counted on


def points_in(clip, p, bad, frames=POINTS_FRAMES):
    """How many compact points a proposal holds: the upper quartile, over `frames` pairs of its frames
    (a faint member comes and goes), of the detector's 5 px spots of its polarity, down to a response
    of 12, within max(24, its size) px of where it was seen, each at least a third as strong as the
    strongest there, *that go with it* to the next frame it was seen on -- found there again, all
    moved alike (to 2.5 px) and as the proposal moved (to 6 px). An agent's PR135 (item 8): the one
    proposal was a group of hot points 10 to 40 px apart, listed as one thing, and the marks it
    offered would have tracked their blended middle. A proposal's own place is a centroid of a
    smoothed residual, which a group blurs into one; the frame's own pixels do not.

    Going with it is what tells a member from what it passes (PR149's contact crosses a ship's
    masts); and two spots with the thing between them are one thing's -- nearer than max(8 px, 0.8 of
    its size), or half as bright half way between them as at the fainter. PR149's contact, 15 px long,
    is two 5 px spots 10 px apart with the contact between them (0.94 to 1.06 as bright half way);
    PR135's points have sky between them (0.15 or less). Measured 2026-09-23: PR135's group (frames
    195-279) 2; the recorded objects of PR149, PR142 and PR148 0, 1 and 1."""
    ns = p.frames
    pairs = [(ns[i], ns[i + 1]) for i in range(len(ns) - 1) if ns[i + 1] - ns[i] <= 2]
    if not pairs:
        return None
    pairs = [pairs[int(round(i))] for i in np.unique(np.linspace(0, len(pairs) - 1, min(frames, len(pairs))).round())]
    R, apart = int(max(24, round(p.size_px))), max(8.0, 0.8 * p.size_px)

    def spots(n):
        x, y = p.track[n]
        xi, yi = int(round(x)), int(round(y))
        x0, y0 = max(xi - R - 16, 0), max(yi - R - 16, 0)            # the detector leaves out a band 15 px wide at the edge
        g = clip.grey(n)[y0:yi + R + 17, x0:xi + R + 17]
        if min(g.shape) < 40:
            return None
        got = vf.source_candidates(g, bad[y0:yi + R + 17, x0:xi + R + 17], 5.0, p.dark, n_max=12, min_resp=12.0)
        pol = -1.0 if p.dark else 1.0
        level = float(np.median(g))
        at = lambda u, v: pol * (float(g[int(round(v)) - 1:int(round(v)) + 2, int(round(u)) - 1:int(round(u)) + 2].mean()) - level)

        def joined(a, b):
            """Two spots of one thing: nearer than `apart`, or with the thing between them -- the frame half as
            bright (or dark) half way between them as at the fainter of the two."""
            if np.hypot(a[0] - b[0], a[1] - b[1]) <= apart:
                return True
            return at((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) > 0.5 * min(at(a[0], a[1]), at(b[0], b[1]))
        got = [q for q in got if np.hypot(q[0] + x0 - x, q[1] + y0 - y) <= R]
        top, kept = max((q[2] for q in got), default=0.0), []
        for q in got:                                    # strongest first; what is joined to a stronger spot is part of it
            if q[2] >= top / 3 and not any(joined(q, k) for k in kept):
                kept.append(q)
        return np.array([(q[0] + x0, q[1] + y0) for q in kept]).reshape(-1, 2)
    counts = []
    for a, b in pairs:
        A, B = spots(a), spots(b)
        if A is None or B is None:
            continue
        # moved as they moved: the one shift that carries most of them onto spots of the next frame, within 6 px of
        # the proposal's own (a centroid of a residual, a pixel or three off its members')
        v = np.subtract(p.track[b], p.track[a])
        best = 0
        for o in [v] + [t - s for s in A for t in B if np.hypot(*(t - s - v)) <= 6.0]:
            best = max(best, int(sum(len(B) and np.hypot(*(B - (s + o)).T).min() <= 2.5 for s in A)))
        counts.append(best)
    return int(np.percentile(counts, 75)) if counts else None      # a faint member comes and goes: the upper quartile


def find(clip, masks=None, **kw):
    """The proposals for a clip, best first: `search`, run to its end, its list made once at the end."""
    props = []
    for _, _, props in search(clip, masks, show=False, **kw):
        pass
    return props


def shortlist(props, most=8):
    """The rows worth showing: the best three whatever they score, and any other within a
    quarter of the best. One strong thing and eleven weak ones is a list of one, not twelve."""
    if not props:
        return []
    return [p for i, p in enumerate(props[:most]) if i < 3 or p.score >= 0.25 * props[0].score]


def one_press_rows(props, asked=None):
    """The rows of a list of proposals (numbered from 0) that are followed when nobody chooses: the window's one press
    (`auto_qt.AutoRun`), and the same press from a command line (tools/aaro_blind.py). The first row whatever it is,
    and every other row that is at least fair (Galileo flyer 1 has four things; one report each: Jacob, 2026-10-07);
    or, where the person said how many objects they are looking for, that many of the likeliest, weak ones too
    (2026-10-08). `props` are Proposals, or their dicts as `look --propose --json` prints them. One function, so that
    the window and a command line take the same rows. (`mcdonald batch` over a whole video takes by another rule,
    said in its own module: every spot seen on 40 frames or more.)"""
    if asked:
        return list(range(min(int(asked), len(props))))
    strength = lambda q: q["strength"] if isinstance(q, dict) else q.strength()
    return [i for i, q in enumerate(props) if i == 0 or strength(q) != "weak"]


# ---- showing one to a person -------------------------------------------------------------------
def strip(clip, proposal, tiles=6, box=96, zoom=2):
    """(H x W x 3 uint8, the frames shown): crops of the clip's own pixels along a proposal,
    each centred where it was seen and ringed, enlarged without interpolation. No toolkit:
    the window and `mcdonald look --propose` both show this, so a person and an agent are
    asked about the same picture."""
    ns = proposal.frames
    shown = sorted({ns[int(round(i))] for i in np.linspace(0, len(ns) - 1, min(tiles, len(ns)))})
    r = box // 2
    yy, xx = np.mgrid[-r:r, -r:r]
    ring = np.abs(np.hypot(xx + 0.5, yy + 0.5) - max(1.6 * proposal.size_px, 9.0)) < 0.6
    out = np.full((box * zoom, tiles * (box * zoom + 4) - 4, 3), 24, np.uint8)
    for j, n in enumerate(shown):
        x, y = proposal.track[n]
        g = np.pad(clip.rgb(n).astype(np.uint8), ((r, r), (r, r), (0, 0)), mode="edge")
        xi, yi = int(round(x)) + r, int(round(y)) + r
        tile = g[yi - r:yi + r, xi - r:xi + r].copy()
        tile[ring] = (53, 224, 200)
        out[:, j * (box * zoom + 4):j * (box * zoom + 4) + box * zoom] = np.repeat(np.repeat(tile, zoom, 0), zoom, 1)
    return out, shown


def accept_command(video, proposal, rank, of, segment=None):
    """What an agent types to take a proposal: marks at its seeds, with the reason recorded.
    The marks are the agent's -- it looked at the strip and said yes -- and say so. `segment` is (first, last) of the
    segment look was told to work on, where its files went in that segment's folder: the marks go there too
    (`mark --segment`), without changing which frames the link searches."""
    sets = " ".join(f"--set object@{n}={x:.1f},{y:.1f}" for n, (x, y) in sorted(proposal.seeds().items()))
    return (f"mcdonald mark {shlex.quote(str(video))} --no-window --link {sets} "
            f"--why \"proposal {rank} of {of} from look --propose ({proposal.describe()}); I looked at its strip and it is the object because ...\""
            + (f" --segment {segment[0]}-{segment[1]}" if segment else ""))
