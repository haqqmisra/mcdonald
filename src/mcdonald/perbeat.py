"""Widths per beat: how far a flapping bird moves in one wingbeat, counted in its own widths.

A bird's airspeed U, wingbeat frequency f and wingspan b are tied together: across 86 species measured in flight,
U / (f b) has a median of 3.28 and differs between species by a factor of about 1.25 (`spans_per_beat`). The reason is
the Strouhal number, the wingbeat frequency times the wingtip's travel over the airspeed, which cruising animals hold
between 0.2 and 0.4 (Taylor et al. 2003; Nudds et al. 2004). In a video the same ratio is

    r = rate across the picture / (width in the picture x beat)                      (`widths_per_beat`)

and it needs no range and no field of view, because the rate and the width both go as one over the range.

What a camera reads is not the species' ratio. The span lies across the direction of travel, so the two are not
shortened together by the viewing angle; the wind adds to the bird's speed; and from an aircraft the rate is the
bird's motion relative to the aircraft. `read_through_a_camera` draws these, and `band` gives the percentiles a bird
would read. With `own_speed` at zero it is the band for a camera that stands still.

This module measures nothing in a video yet and no stage calls it. It holds the reference table and the geometry, so
that a row in a report can be built on something tested. docs/handoff-perbeat.md says what is open.

Sources: Alerstam et al. 2007, PLoS Biol. 5, e197 (airspeeds, spans); Bruderer et al. 2010, Ibis 152, 272-291, and
Pennycuick 2001, J. Exp. Biol. 204, 3283-3294 (wingbeats); for the added species, also Bruderer & Boldt 2001, Ibis 143,
178-204, Pennycuick 1990, J. Exp. Biol. 150, 171-185, and Pennycuick 1996, J. Exp. Biol. 199, 1613-1618; Taylor, Nudds & Thomas 2003, Nature 425, 707-711; Nudds,
Taylor & Thomas 2004, Proc. R. Soc. B 271, 2071-2076.
"""
import csv
from pathlib import Path

import numpy as np

TABLE = Path(__file__).with_name("bird_beat_table.csv")
ADDED = Path(__file__).with_name("bird_beat_table_added.csv")
PERCENTILES = (0.1, 1, 5, 16, 50, 84, 95, 99, 99.9)
NUMBERS = ("airspeed_m_s", "span_m", "mass_kg", "beat_hz", "beat_sea_level_hz")
# What a fitted width reads of a rod that trails a fading tail, over the rod's alone: (tail scale / rod length, G).
# Measured by tools/perbeat_smear.py through aspect.gauss_fit, the fit the flyer widths come from. Past 2 it goes on
# along the last step's slope, which is a little under the drawn one, so a long tail reads a little short and the
# ratio a little high: the side that keeps a bird a bird.
SMEAR = ((0.0, 1.0), (0.1, 1.0166), (0.2, 1.0659), (0.3, 1.1357), (0.5, 1.3029), (0.75, 1.5584), (1.0, 1.8227),
         (1.5, 2.3985), (2.0, 3.0226))
# The least a fit reads of a bird drawn as a cross, over its body's reading alone. A cross is rounder than a rod, so the
# fitted long axis can be shorter than the body. For each brightness of the wings (the body is 1): the least where the
# span that shows is 0.25, 0.5 ... of the body that shows, or any smaller share. Measured by
# `tools/perbeat_smear.py --cross` on bodies of 4 to 16 px under blurs of 0.5 to 2 px. Wings of no brightness leave the
# body alone, 1. Between the rows it is interpolated, which reads a little low: the side that keeps a bird a bird.
SPAN_OVER_BODY = (0.0, 0.25, 0.5, 0.75, 0.9, 1.0, 1.25, 1.5, 2.0, 4.0)
LEAST = {0.0: (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
         0.1: (1.0, 0.983, 0.972, 0.966, 0.963, 0.962, 0.961, 0.960, 0.960, 0.958),
         0.25: (1.0, 0.959, 0.933, 0.918, 0.912, 0.909, 0.905, 0.902, 0.899, 0.897),
         0.5: (1.0, 0.919, 0.871, 0.843, 0.832, 0.827, 0.814, 0.801, 0.801, 0.801),
         0.75: (1.0, 0.881, 0.813, 0.770, 0.749, 0.736, 0.700, 0.700, 0.700, 0.700),
         1.0: (1.0, 0.844, 0.755, 0.691, 0.643, 0.504, 0.504, 0.504, 0.504, 0.504)}


def species(path=TABLE):
    """The table's rows, one per species, with its numbers as floats."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    for row in rows:
        for key in NUMBERS:
            row[key] = float(row[key])
    return rows


def joined(pennycuick=True):
    """The table's 86 species and the 49 added to it (bird_beat_table_added.csv), one row per species.

    The added rows follow the table's rules. Each row says where its airspeed came from (`airspeed_source`: A for
    Alerstam et al. 2007, as in the table, or BB, P90 or P96 where Alerstam does not list the species). Pennycuick's
    1990 and 1996 birds read lower than the rest, so `pennycuick=False` leaves out the rows whose wingbeat is from them.
    Two letters come as printed, blank where a source gives none: `flap_glide`, Pennycuick 1990's A to F for how often
    the bird flap-glides, and `bb_status`, Bruderer & Boldt 2001's M, m, R or ? for a migrant in migratory flight, a
    migrant not migrating, a resident, or not known.
    """
    rows = [dict(row, airspeed_source="A", flap_glide="", bb_status="") for row in species()] + species(ADDED)
    if not pennycuick:
        rows = [row for row in rows if row["beat_source"] not in ("P90", "P96")]
    return rows


def spans_per_beat(rows=None, sea_level=True):
    """Each species' airspeed over (wingbeat frequency x wingspan): the wingspans it flies in one wingbeat.

    The airspeeds are equivalent airspeeds at sea level, so the sea-level wingbeat is the one that belongs with them
    (`sea_level=True`). With the wingbeat as it was observed the median is 3 % lower.
    """
    rows = species() if rows is None else rows
    beat = "beat_sea_level_hz" if sea_level else "beat_hz"
    return np.array([row["airspeed_m_s"] / (row[beat] * row["span_m"]) for row in rows])


def widths_per_beat(rate, width, beat):
    """The ratio in a video: the rate across the picture (pixels a second) over the width (pixels) times the beat (Hz).

    The width has to be the object's own. A spot no wider than the video's blur gives a ratio that is too low, which
    is a lower limit on the true one. The rate has to be the object's own too: see `read_through_a_camera`.
    """
    if not (rate >= 0 and width > 0 and beat > 0):
        raise ValueError("a rate of zero or more, and a width and a beat above zero")
    return float(rate) / (float(width) * float(beat))


def smeared(length, smear):
    """The length a fitted width reads of a rod of `length` that trails a fading tail of scale `smear` (the speed in
    the picture times the detector's time constant), in the rod's own fitted lengths times `length`: the SMEAR table.

    A bolometer has no shutter, so its smear is a tail that fades behind the object, not an even blur over a frame.
    """
    length, smear = np.asarray(length, float), np.asarray(smear, float)
    u_, g_ = np.array(SMEAR).T
    slope = (g_[-1] - g_[-2]) / (u_[-1] - u_[-2])
    u = smear / np.maximum(length, 1e-12)
    inside = length * np.interp(np.minimum(u, u_[-1]), u_, g_)
    beyond = length * g_[-1] + slope * (smear - u_[-1] * length)   # finite as the length goes to zero
    return np.where(u <= u_[-1], inside, beyond)


def least_read(ratio, wings=1.0):
    """The least a fitted width reads of a bird, over its body's reading alone: the LEAST table, from 0.5 to 1.

    ratio   the span that shows over the body that shows (a number or an array). The wings may show any share of that
            span, so the least over every smaller ratio is taken, and it only falls as the ratio grows.
    wings   the wings' brightness against their background, over the body's: 1 as bright as the body, 0 not seen.
    """
    if not 0.0 <= wings <= 1.0:
        raise ValueError("wings is a brightness over the body's, from 0 to 1")
    ratio = np.maximum(np.asarray(ratio, float), 0.0)
    at = sorted(LEAST)
    rows = np.array([np.interp(ratio, SPAN_OVER_BODY, LEAST[w]) for w in at])     # past the last column, the last value
    k = min(max(int(np.searchsorted(at, wings)), 1), len(at) - 1)
    share = (wings - at[k - 1]) / (at[k] - at[k - 1])
    return (1 - share) * rows[k - 1] + share * rows[k]


def read_through_a_camera(elevation=(10.0, 50.0), own_speed=0.0, wind=0.5, body=(0.35, 0.6), stroke=(0.8, 1.0),
                          fit=0.9, span_shown=1.0, wings=None, tau=0.0, n=400_000, seed=1, sea_level=True, rows=None):
    """Draw `n` birds from the table and return what a camera would read for each, as a dict of arrays.

    The bird is two crossed rods in level flight: its span across the direction of travel, and its body along it.
    Its heading is uniform. The line of sight is `elevation` degrees from level, drawn uniformly from the range given
    (a camera looking up at a bird and one looking down at it are the same here).

    own_speed   the camera's own speed in m/s, level, in a direction drawn uniformly: 0 for a camera that stands
                still. The rate in the picture is then the bird's motion relative to the camera.
    wind        the wind's speed is drawn uniformly up to this share of the bird's airspeed, in any level direction.
    body        the body's length as a share of the span, drawn uniformly from this range.
    stroke      the share of the full span that shows, averaged over a wingbeat, drawn uniformly from this range.
    fit         what a fitted width reads of a thin object's true length (0.88 to 1.0, measured on drawn rods).
    span_shown  the share of the span the camera shows, from 0 (the body alone) to 1 (the span, as the stroke
                gives it): a number, or a range to draw from uniformly. A camera earns a value below 1 only where
                labelled birds on that kind of camera show what it reads.
    wings       None: the width read is the longer of the span that shows and the body. A number from 0 to 1, the
                wings' brightness over the body's: the width read is the least a fit can read of the two drawn as a
                cross, with the wings showing any share of the span up to `span_shown` (`least_read`). The reading
                is then the highest this bird could give, which is what the band's top asks (`limits`).
    tau         the detector's time constant in seconds, 0 for none. The body then reads `smeared`, with a tail of
                the speed across the line of sight times tau. The tail is taken to lie along the body, which holds
                where the wind and the camera's own speed are small beside the bird's.

    Returns `r` (widths per beat as read), `species_ratio` (the drawn species' own U / (f b)), and for checks `speed`
    (across the line of sight, m/s), `width` (as read, m), `beat` (Hz) and `airspeed` (the bird's own, m/s).
    """
    rows = species() if rows is None else rows
    rng = np.random.default_rng(seed)
    beat_key = "beat_sea_level_hz" if sea_level else "beat_hz"
    pick = rng.integers(0, len(rows), n)
    U = np.array([row["airspeed_m_s"] for row in rows])[pick]
    b = np.array([row["span_m"] for row in rows])[pick]
    f = np.array([row[beat_key] for row in rows])[pick]

    def level(angle, size=1.0):
        return np.c_[size * np.cos(angle), size * np.sin(angle), np.zeros(n)]

    heading = rng.uniform(0, 2 * np.pi, n)                      # measured from the line of sight's direction on the ground
    eps = np.radians(rng.uniform(elevation[0], elevation[1], n))
    los = np.c_[np.cos(eps), np.zeros(n), np.sin(eps)]
    along, across = level(heading), level(heading + np.pi / 2)
    velocity = (U[:, None] * along
                + level(rng.uniform(0, 2 * np.pi, n), rng.uniform(0, wind, n) * U)
                - level(rng.uniform(0, 2 * np.pi, n), own_speed))
    seen = velocity - (velocity * los).sum(1)[:, None] * los    # the part across the line of sight
    speed = np.sqrt((seen ** 2).sum(1))

    def shows(direction):                                       # the share of a rod's length that shows
        return np.sqrt(np.maximum(1 - (direction * los).sum(1) ** 2, 0))

    lo, hi = span_shown if np.ndim(span_shown) else (span_shown, span_shown)
    if not 0.0 <= lo <= hi <= 1.0:
        raise ValueError("span_shown is a share from 0 to 1, or a range within it")
    shown = rng.uniform(lo, hi, n) if hi > lo else np.full(n, float(lo))
    span = b * rng.uniform(stroke[0], stroke[1], n) * shown * shows(across)
    length = b * rng.uniform(body[0], body[1], n) * shows(along)
    if tau:
        length = smeared(length, speed * tau)
    if wings is None:
        width = fit * np.maximum(span, length)
    else:
        width = fit * length * least_read(span / np.maximum(length, 1e-12), wings)
    return dict(r=speed / (width * f), species_ratio=U / (f * b), speed=speed, width=width, beat=f, airspeed=U)


def band(percentiles=PERCENTILES, **how):
    """The percentiles of the widths per beat a bird would read through a camera: {percentile: value}.

    Keywords are `read_through_a_camera`'s. The low side moves with the elevation and the high side with the camera's
    own speed, so a band belongs to one camera. It does not hold the video's blur, which lowers what is read; the
    detector's smear is `tau`. For the two ends a test uses, see `limits`.
    """
    r = read_through_a_camera(**how)["r"]
    return {p: float(v) for p, v in zip(percentiles, np.percentile(r, percentiles))}


def limits(low=5.0, high=95.0, wings=1.0, **how):
    """The band's two ends for a test that rules a bird out only by reading too high: {"low": ..., "high": ...}.

    Blur and smear only widen what is read, so they lower the ratio, and only the top can rule a bird out. The top
    therefore takes the least a fit can read of a bird, and the bottom the span (`span_shown=1`).

    wings   the wings' brightness over the body's. The least a fit reads is not the body: wings and body make a cross,
            and a cross fits rounder than a rod, so the long axis can come out shorter than the body alone. Fainter
            wings shorten it less (`least_read`). The default, 1, is as bright as the body and gives the highest top.
            A camera earns a lower value only where labelled birds on that kind of camera show it. With 0 the top is
            the body's alone. For a still camera looking 10° to 50° from level the 95 % point is 13.8 at 0, 17.2 at
            0.5 and 27.3 at 1.

    Pass `span_shown` to use one share of the span for both ends, for a camera whose labelled birds show what it
    reads; `wings` is then not used. Other keywords are `read_through_a_camera`'s. Give the camera's elevation and the
    day's wind, which raise the top: with wind up to the bird's own airspeed, 5 % of birds read above the body's 99 %
    point drawn with half.

    What it does not cover: a beat read at half the wingbeat (or the rhythm of flapping bursts) doubles the ratio, so
    the row must give both readings or say "can't tell" where that may be so.
    """
    if "span_shown" in how:
        got = band((low, high), **how)
        return {"low": got[low], "high": got[high]}
    return {"low": band((low,), **how)[low], "high": band((high,), wings=wings, **how)[high]}
