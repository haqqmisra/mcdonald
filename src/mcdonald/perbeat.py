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


def read_through_a_camera(elevation=(10.0, 50.0), own_speed=0.0, wind=0.5, body=(0.35, 0.6), stroke=(0.8, 1.0),
                          fit=0.9, n=400_000, seed=1, sea_level=True, rows=None):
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

    span = b * rng.uniform(stroke[0], stroke[1], n) * shows(across)
    length = b * rng.uniform(body[0], body[1], n) * shows(along)
    width = fit * np.maximum(span, length)
    return dict(r=speed / (width * f), species_ratio=U / (f * b), speed=speed, width=width, beat=f, airspeed=U)


def band(percentiles=PERCENTILES, **how):
    """The percentiles of the widths per beat a bird would read through a camera: {percentile: value}.

    Keywords are `read_through_a_camera`'s. The low side moves with the elevation and the high side with the camera's
    own speed, so a band belongs to one camera. It does not hold the video's blur, which lowers what is read.
    """
    r = read_through_a_camera(**how)["r"]
    return {p: float(v) for p, v in zip(percentiles, np.percentile(r, percentiles))}
