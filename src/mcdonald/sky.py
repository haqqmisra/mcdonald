"""`mcdonald sky` -- what was in the sky for a time and a place: the Sun and the twilight it means, the Moon, the planets
and the bright stars, each with its bearing, its height and its rate across the sky; the bodies near a direction, each
with the chance of so close a body on a random line of sight; and the least height at which that direction is sunlit.

  mcdonald sky --time UTC --place LAT,LON[,HEIGHT_M] [--at AZ,ALT | --field STARS_JSON] [--radius DEG | --fov DEG]
               [--rate DEG_S --heading DEG] [--vmax V] [--elements celestrak|spacetrack|FILE | --tle FILE]
               [--plate STARS_JSON [--time-error S] [--place-error KM]] [--json]

The positions come from Astronomy Engine (Don Cross, MIT licence; vendored unchanged as `mcdonald._vendor.astronomy`,
version 2.1.19, held to JPL Horizons in tests/test_sky.py): the Sun, the Moon and the planets as the engine gives them,
with light time, aberration, precession, nutation and the standard refraction. The stars are the Yale Bright Star
Catalogue, 5th revised edition, shipped with the package (`bright_stars.csv`: 9,096 stars to V 7.96, J2000, with their
proper motions; the IAU's proper names where a star has one), carried to the time by their proper motions, moved by the
Earth's velocity (annual aberration) and turned to the place's horizon by the engine's rotation.

**No identification on position alone** (IDEAS F37). A body near the direction given is listed with its separation and
the chance that a random line of sight (above `ALT_MIN`, at this time and place) has a body at least as bright that
close: a chance computed from that time and place's own sky, never a fixed rate. With a rate and a heading (`--rate`,
`--heading`, from a track measured in degrees), each body's own motion across the sky is set beside the object's: every
star and planet crosses the sky at the Earth's turning, about 0.004 degrees a second at most, toward the west.

**Sunlit or not** (IDEAS AM17): for a direction, the least height at which a point on that line of sight is in sunlight
(`sunlit`): the Earth a sphere of the radius under the place, the Sun from the engine, no air. A satellite that shines by
reflected sunlight cannot be below it.

**Satellites** (IDEAS AM18-AM19; the module `satellites`, method sections 116 and 117): with orbital elements
(`--elements celestrak` for the current ones, `spacetrack` for a past date, or a file; `--tle FILE` is the same as a
file), every catalogued object becomes a body of the sky like a planet (`satellites` here: SGP4, vendored, turned to
J2000), listed above the horizon, searched near a direction with its chance, and told lit or in the Earth's shadow
(`lit_point`). With `--plate` (what `mcdonald stars --json` printed for a clip whose stars were identified, with the
object's path on the sky), the object is matched against every one of them on its place, its rate and its direction
together, over the stretch of time the stated time allows (`--time-error`), with the chance of so good a match from
random tracks in the same sky (`satellites.match`). A satellite is named only where all three match.

With no time or no place there is NO POWER: nothing in the sky can be placed (exit code 5).
"""
import csv
import math
from pathlib import Path

import numpy as np

from ._vendor import astronomy as ae
from .report import Found

CATALOGUE = Path(__file__).with_name("bright_stars.csv")
PLANETS = ("Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus")    # Uranus 5.7, at the catalogue's depth; Neptune is fainter
# The Sun's centre, its geometric height (no air), at the edges of the twilights: the upper limb on a sea-level horizon with the
# standard refraction (-0.833), and the civil, nautical and astronomical twilights' ends (-6, -12, -18): JPL Horizons' markers
TWILIGHT = ((-0.833, "day"), (-6.0, "civil twilight"), (-12.0, "nautical twilight"), (-18.0, "astronomical twilight"))
ALT_MIN = 10.0          # deg: the random lines of sight of the chance are above this (the single-camera survey's choice)
NULL_N = 200_000        # random lines of sight for the chance
NULL_FEW = 20           # fewer hits than this among them: the chance is the bodies' caps added up (an upper bound)
NULL_SEED = 20261122
RADIUS = 2.0            # deg: the default radius round a direction given with --at
SIDEREAL_DEG_S = 360.0 / 86164.0905          # the Earth's turning, degrees a second: a star on the equator crosses at this
R_EARTH_KM = 6371.0
SAT_DT = 1.0            # s: a satellite's second place, for its rate across the sky
SUN_RADIUS_DEG = 0.2666                      # the Sun's angular radius at 1 AU
VMAX = 2.0              # the stars printed by default: to this magnitude (the JSON holds them to --vmax, default this)
DEG = math.pi / 180.0


# ---- time and place --------------------------------------------------------------------------------------------
def parse_time(text):
    """A UTC time from 'YYYY-MM-DDTHH:MM[:SS[.fff]][Z]' (a space for the T is taken, and an offset such as +02:00 is
    turned to UTC): an engine Time. ValueError for one that cannot be read."""
    import datetime as dt
    s = str(text).strip().replace(" ", "T")
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    try:
        d = dt.datetime.fromisoformat(s)
    except ValueError:
        raise ValueError(f"{text!r}: give the time as YYYY-MM-DDTHH:MM:SS in UTC (Z), or with its offset") from None
    if d.tzinfo is not None:
        d = d.astimezone(dt.timezone.utc).replace(tzinfo=None)
    return ae.Time.Make(d.year, d.month, d.day, d.hour, d.minute, d.second + d.microsecond / 1e6)


def parse_place(text):
    """'LAT,LON[,HEIGHT_M]' (north and east positive, the height in metres above sea level): an engine Observer."""
    try:
        v = [float(x) for x in str(text).split(",")]
    except ValueError:
        v = []
    if len(v) not in (2, 3) or not -90 <= v[0] <= 90 or not -180 <= v[1] <= 360:
        raise ValueError(f"{text!r}: give the place as LAT,LON or LAT,LON,HEIGHT_M (degrees north and east, metres)")
    return ae.Observer(v[0], v[1], v[2] if len(v) == 3 else 0.0)


def parse_dir(text):
    """'AZ,ALT' in degrees (the bearing clockwise from north, the height above the horizon): (az, alt)."""
    try:
        az, alt = (float(x) for x in str(text).split(","))
    except ValueError:
        raise ValueError(f"{text!r}: give a direction as AZ,ALT in degrees (bearing from north, height)") from None
    if not -90 <= alt <= 90:
        raise ValueError(f"{text!r}: the height must be from -90 to 90 degrees")
    return az % 360.0, alt


def when_said(t):
    return t.Utc().strftime("%Y-%m-%d %H:%M:%S UTC")


# ---- the catalogue ---------------------------------------------------------------------------------------------
_CAT = {}


def catalogue():
    """The bright stars, brightest first: a dict of arrays hr, ra_deg, dec_deg (J2000, epoch 2000), pm_ra (mu_alpha cos
    delta) and pm_dec (arcsec a year), v, bayer, name, and xyz (J2000 unit vectors at epoch 2000). Read once."""
    if _CAT:
        return _CAT
    with open(CATALOGUE, encoding="utf-8") as fh:
        rows = list(csv.DictReader(line for line in fh if not line.startswith("#")))
    v = np.array([float(r["v"]) for r in rows])
    order = np.argsort(v, kind="stable")
    rows = [rows[i] for i in order]
    ra = np.array([float(r["ra_deg"]) for r in rows])
    dec = np.array([float(r["dec_deg"]) for r in rows])
    _CAT.update(hr=np.array([int(r["hr"]) for r in rows]), ra_deg=ra, dec_deg=dec,
                pm_ra=np.array([float(r["pm_ra"]) for r in rows]), pm_dec=np.array([float(r["pm_dec"]) for r in rows]),
                v=v[order], bayer=[r["bayer"] for r in rows], name=[r["name"] for r in rows], xyz=unit(ra, dec))
    return _CAT


def unit(ra_deg, dec_deg):
    """Unit vectors (N x 3) from right ascension and declination in degrees."""
    a, d = np.radians(ra_deg), np.radians(dec_deg)
    return np.stack([np.cos(d) * np.cos(a), np.cos(d) * np.sin(a), np.sin(d)], -1)


def radec(xyz):
    """(ra_deg, dec_deg) of unit vectors (N x 3, or one)."""
    xyz = np.asarray(xyz, float)
    ra = np.degrees(np.arctan2(xyz[..., 1], xyz[..., 0])) % 360.0
    dec = np.degrees(np.arcsin(np.clip(xyz[..., 2] / np.linalg.norm(xyz, axis=-1), -1, 1)))
    return ra, dec


def star_name(i):
    """A star's name for a person: its IAU name, else its Bayer or Flamsteed name, else its HR number."""
    c = catalogue()
    return c["name"][i] or c["bayer"][i] or f"HR {c['hr'][i]}"


def stars_at(t=None):
    """The stars' J2000 unit vectors carried to the time t (an engine Time) by their proper motions; at epoch 2000 for
    no time. A straight step in the tangent plane: over decades it is exact to far under an arcsecond."""
    c = catalogue()
    if t is None:
        return c["xyz"]
    years = t.tt / 365.25
    a, d = np.radians(c["ra_deg"]), np.radians(c["dec_deg"])
    east = np.stack([-np.sin(a), np.cos(a), np.zeros_like(a)], -1)
    north = np.stack([-np.sin(d) * np.cos(a), -np.sin(d) * np.sin(a), np.cos(d)], -1)
    step = years / 3600.0 * DEG
    v = c["xyz"] + (c["pm_ra"] * step)[:, None] * east + (c["pm_dec"] * step)[:, None] * north
    return v / np.linalg.norm(v, axis=1, keepdims=True)


# ---- J2000 to the horizon --------------------------------------------------------------------------------------
def aberrated(xyz, t):
    """Unit vectors moved by the Earth's velocity (annual aberration, to first order: up to 20 arcseconds)."""
    s = ae.BaryState(ae.Body.Earth, t)
    beta = np.array([s.vx, s.vy, s.vz]) / ae.C_AUDAY
    v = np.asarray(xyz, float) + beta
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def eqj_to_hor(t, place):
    """The engine's rotation from J2000 to the place's horizon at t, as a matrix M with hor = eqj @ M (x north, y west,
    z up)."""
    return np.array(ae.Rotation_EQJ_HOR(t, place).rot)


def refraction(alt_deg):
    """The engine's standard refraction (Refraction.Normal), degrees to add to a geometric height, for many at once."""
    a = np.atleast_1d(np.asarray(alt_deg, float))
    out = np.array([ae.RefractionAngle(ae.Refraction.Normal, float(x)) for x in a])
    return out if np.ndim(alt_deg) else float(out[0])


def horizontal(hor, refract=True):
    """(az_deg, alt_deg) of horizontal vectors (x north, y west, z up), the height refracted (as seen) by default."""
    hor = np.asarray(hor, float)
    az = np.degrees(np.arctan2(-hor[..., 1], hor[..., 0])) % 360.0
    alt = np.degrees(np.arcsin(np.clip(hor[..., 2] / np.linalg.norm(hor, axis=-1), -1, 1)))
    return az, (alt + refraction(alt) if refract else alt)


def hor_vector(az, alt, refracted=True):
    """The horizontal unit vector of a direction seen at (az, alt): the refraction taken out first where the height is
    as seen."""
    alt = float(alt)
    if refracted and alt < 89.0:      # above 89 degrees the refraction is under 1.1 arcseconds; and the engine's
        alt = alt + ae.InverseRefractionAngle(ae.Refraction.Normal, alt)    # inverse never ends at exactly 90 (2.1.19)
    a, h = math.radians(az), math.radians(alt)
    return np.array([math.cos(h) * math.cos(a), -math.cos(h) * math.sin(a), math.sin(h)])


def separation(u, v):
    """The angle between unit vectors, degrees (many against one, or pairwise)."""
    c = np.clip(np.sum(np.asarray(u, float) * np.asarray(v, float), axis=-1), -1, 1)
    return np.degrees(np.arccos(c))


def _motion(az0, alt0, az1, alt1, dt):
    """Rate across the sky (deg/s) and its direction, degrees clockwise from straight up as seen facing it (90: toward
    a larger bearing, to the right), between two places dt seconds apart."""
    u0, u1 = hor_vector(az0, alt0, False), hor_vector(az1, alt1, False)
    rate = float(separation(u0, u1)) / dt
    d_az = ((az1 - az0 + 180.0) % 360.0 - 180.0) * math.cos(math.radians(alt0))
    return rate, float(math.degrees(math.atan2(d_az, alt1 - alt0)) % 360.0)


# ---- the Sun, the Moon and the planets -------------------------------------------------------------------------
def twilight(sun_alt_geometric):
    """The light the Sun's geometric height means: day, civil, nautical or astronomical twilight, or night."""
    for edge, name in TWILIGHT:
        if sun_alt_geometric > edge:
            return name
    return "night"


def moon_phase_name(angle):
    """The Moon's phase from the engine's MoonPhase angle (0 new, 90 first quarter, 180 full, 270 last quarter)."""
    names = ("new", "waxing crescent", "first quarter", "waxing gibbous", "full", "waning gibbous", "last quarter",
             "waning crescent")
    return names[int(((angle + 22.5) % 360.0) // 45.0)]


def body(name, t, place):
    """One body of the solar system seen from the place at t: a dict of its bearing and height (refracted, as seen; and
    the geometric height), its J2000 place as seen from there (with aberration: what a plate solve's frame holds), its
    magnitude, its rate across the sky and the direction of it, and for the Moon its phase."""
    b = getattr(ae.Body, name)
    eq = ae.Equator(b, t, place, True, True)
    h = ae.Horizon(t, place, eq.ra, eq.dec, ae.Refraction.Normal)
    h0 = ae.Horizon(t, place, eq.ra, eq.dec, ae.Refraction.Airless)
    j = ae.Equator(b, t, place, False, True)
    t1 = t.AddDays(60.0 / 86400.0)
    eq1 = ae.Equator(b, t1, place, True, True)
    h1 = ae.Horizon(t1, place, eq1.ra, eq1.dec, ae.Refraction.Airless)
    rate, heading = _motion(h0.azimuth, h0.altitude, h1.azimuth, h1.altitude, 60.0)
    out = dict(body=name, az_deg=h.azimuth, alt_deg=h.altitude, alt_geometric_deg=h0.altitude, ra_j2000_deg=j.ra * 15.0,
               dec_j2000_deg=j.dec, distance_au=eq.dist, rate_deg_s=rate, heading_deg=heading)
    if name != "Sun":
        ill = ae.Illumination(b, t)
        out.update(mag=ill.mag, lit_fraction=ill.phase_fraction)
    else:
        out["mag"] = -26.7
    if name == "Moon":
        out["phase"] = moon_phase_name(ae.MoonPhase(t))
    return out


def stars_up(t, place, vmax=VMAX, hor_out=False):
    """The catalogue's stars to magnitude `vmax` above the horizon at t from the place, brightest first: a list of
    dicts (hr, name, v, az, alt refracted, rate across the sky, its direction). With `hor_out`, also every star's
    horizontal unit vector (geometric) and magnitude, above the horizon or not."""
    c = catalogue()
    m = eqj_to_hor(t, place)
    hor = aberrated(stars_at(t), t) @ m
    t1 = t.AddDays(60.0 / 86400.0)
    hor1 = aberrated(stars_at(t1), t1) @ eqj_to_hor(t1, place)
    az, alt_g = horizontal(hor, refract=False)
    sel = np.flatnonzero((alt_g > -1.0) & (c["v"] <= vmax))
    out = []
    if len(sel):
        alt = alt_g[sel] + refraction(alt_g[sel])
        az1, alt1 = horizontal(hor1[sel], refract=False)
        for k, i in enumerate(sel):
            if alt[k] <= 0:
                continue
            rate, heading = _motion(az[i], alt_g[i], az1[k], alt1[k], 60.0)
            out.append(dict(hr=int(c["hr"][i]), name=star_name(i), v=float(c["v"][i]), az_deg=float(az[i]),
                            alt_deg=float(alt[k]), rate_deg_s=rate, heading_deg=heading))
    return (out, hor, hor1, c["v"]) if hor_out else out


# ---- the chance of a body near a line of sight ----------------------------------------------------------------
def _random_lines(n=NULL_N, alt_min=ALT_MIN, seed=NULL_SEED):
    """n lines of sight spread evenly over the sky above alt_min (horizontal unit vectors), the same every time."""
    rng = np.random.default_rng(seed)
    z = rng.uniform(math.sin(math.radians(alt_min)), 1.0, n)
    a = rng.uniform(0.0, 2 * math.pi, n)
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(a), r * np.sin(a), z], -1)


def chance(dirs, sep_deg, alt_min=ALT_MIN):
    """The share of random lines of sight above alt_min that have one of the bodies `dirs` (horizontal unit vectors)
    within sep_deg: NULL_N lines, the same every time; where fewer than NULL_FEW of them hit, the bodies' caps added up
    over the sky's area instead (an upper bound: it counts an overlap twice). (share, how it was found)."""
    dirs = np.asarray(dirs, float).reshape(-1, 3)
    if not len(dirs) or sep_deg <= 0:
        return 0.0, "none"
    from scipy.spatial import cKDTree
    lines = _random_lines(alt_min=alt_min)
    d, _ = cKDTree(dirs).query(lines, distance_upper_bound=2 * math.sin(math.radians(sep_deg) / 2))
    hits = int(np.isfinite(d).sum())
    if hits >= NULL_FEW:
        return hits / len(lines), f"{hits} of {len(lines):,} random lines of sight"
    up = dirs[np.degrees(np.arcsin(np.clip(dirs[:, 2], -1, 1))) > alt_min - sep_deg]
    caps = len(up) * 2 * math.pi * (1 - math.cos(math.radians(sep_deg)))
    return min(1.0, caps / (2 * math.pi * (1 - math.sin(math.radians(alt_min))))), (
        f"{hits} of {len(lines):,} random lines of sight; the bodies' areas added up")


def near(t, place, az, alt, radius=RADIUS, rate=None, heading=None, alt_min=None, sats=()):
    """The bodies within `radius` of the direction (az, alt as seen) at t from the place, nearest first: each with its
    separation and the chance that a random line of sight above alt_min has a body at least as bright that close
    (`chance`, from this time and place's sky). With the object's rate (deg/s) and heading (degrees clockwise from up,
    as `_motion`), each body's own motion beside it. `sats`: satellites as `satellites` gives them, searched the same
    way; a satellite's brightness is not known, so its chance is that of any of the satellites given being that close,
    and it carries its range, its height and whether it is lit."""
    alt_min = ALT_MIN if alt_min is None else alt_min
    if alt < alt_min:
        alt_min = 0.0
    look = hor_vector(az, alt)
    _, hor, hor1, vmag = stars_up(t, place, vmax=-99, hor_out=True)
    sol = [body(n, t, place) for n in ("Sun", "Moon") + PLANETS]
    sol_hor = np.array([hor_vector(b["az_deg"], b["alt_deg"]) for b in sol])
    sol_mag = np.array([b["mag"] for b in sol])
    all_dirs = np.vstack([hor, sol_hor])
    all_mag = np.concatenate([vmag, sol_mag])
    sep_s = separation(hor, look)
    c = catalogue()
    out = []
    for i in np.flatnonzero(sep_s <= radius):
        (az0, alt0), (az1, alt1) = (horizontal(v[i], refract=False) for v in (hor, hor1))
        r_, h_ = _motion(float(az0), float(alt0), float(az1), float(alt1), 60.0)
        out.append(dict(kind="star", hr=int(c["hr"][i]), name=star_name(i), mag=float(vmag[i]), sep_deg=float(sep_s[i]),
                        rate_deg_s=r_, heading_deg=h_))
    for b, d in zip(sol, sol_hor):
        s = float(separation(d, look))
        if s <= radius:
            out.append(dict(kind="Sun" if b["body"] == "Sun" else "Moon" if b["body"] == "Moon" else "planet",
                            name=b["body"], mag=b["mag"], sep_deg=s, rate_deg_s=b["rate_deg_s"], heading_deg=b["heading_deg"]))
    sat_dirs = np.array([hor_vector(b["az_deg"], b["alt_deg"]) for b in sats]).reshape(-1, 3)
    for b, d in zip(sats, sat_dirs):
        s = float(separation(d, look))
        if s <= radius:
            out.append(dict(kind="satellite", name=b["body"], mag=None, sep_deg=s, rate_deg_s=b["rate_deg_s"],
                            heading_deg=b["heading_deg"], range_km=b["range_km"], height_km=b["height_km"], lit=b["lit"]))
    out.sort(key=lambda x: x["sep_deg"])
    for x in out:
        bright = sat_dirs if x["kind"] == "satellite" else all_dirs[all_mag <= x["mag"] + 1e-9]
        x["chance"], x["chance_from"] = chance(bright, max(x["sep_deg"], 1e-3), alt_min)
        if rate is not None:
            x["object_rate_deg_s"] = rate
            x["rate_ratio"] = rate / x["rate_deg_s"] if x["rate_deg_s"] else None
            if heading is not None and x.get("heading_deg") is not None:
                x["heading_diff_deg"] = abs((heading - x["heading_deg"] + 180.0) % 360.0 - 180.0)
    return out, alt_min


# ---- sunlit or not (AM17) ---------------------------------------------------------------------------------------
def shadow_exit(o, u, s, r, widen=0.0):
    """Where a line of sight leaves the Earth's shadow: the least distance d >= 0 along o + d u (km; u a unit vector)
    at which the point is lit, for a spherical Earth of radius r centred at the origin and the Sun in the unit
    direction s. The shadow is the cylinder of radius r behind the Earth (x = -(p . s) > 0), widened by `widen` times
    x on each side (the Sun's angular radius: -tan for the first light of its limb, +tan for its whole disc; 0 for
    its centre). 0.0 where the eye itself is lit; inf where the line never leaves the shadow; None where it meets
    the ground first."""
    o, u, s = (np.asarray(v, float) for v in (o, u, s))

    def dark(d):
        return in_shadow(o + d * u, s, r, widen)

    hit = _ground(o, u, r)
    if not dark(0.0):
        return 0.0
    hi = 1.0
    while dark(hi):
        hi *= 2.0
        if hi > 1e7:
            return math.inf
    lo = 0.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if dark(mid):
            lo = mid
        else:
            hi = mid
    if hit is not None and hit < hi:
        return None
    return hi


def in_shadow(p, s, r, widen=0.0):
    """Is the point p (km, from the Earth's centre) in the Earth's shadow, for a sphere of radius r and the Sun in the
    unit direction s: behind the Earth (x = -(p . s) > 0) and within r + widen x of the shadow's axis (`shadow_exit`)."""
    p = np.asarray(p, float)
    x = -float(p @ s)
    return x > 0 and float(np.linalg.norm(p + x * s)) < r + widen * x


def sun_unit(t):
    """The Sun's direction from the Earth's centre at t (J2000, with aberration), a unit vector."""
    sv = ae.GeoVector(ae.Body.Sun, t, True)
    s = np.array([sv.x, sv.y, sv.z])
    return s / np.linalg.norm(s)


def lit_point(t, xyz_km, r=R_EARTH_KM):
    """Is a point in space (geocentric, J2000, km) in sunlight at t? The sunlit test a satellite's place takes: the
    Sun's centre seen past a sphere of radius r (the Earth's mean radius), no air (`in_shadow`). True: lit."""
    return not in_shadow(xyz_km, sun_unit(t), r)


def _ground(o, u, r):
    """The distance along o + d u at which the line meets the sphere of radius r, or None."""
    b = float(o @ u)
    c = float(o @ o) - r * r
    if c <= 1e-6 * r:                  # the eye on the ground (or under it): a line that points down meets it at once
        return 0.0 if b < 0 else None
    disc = b * b - c
    if disc < 0:
        return None
    d = -b - math.sqrt(disc)
    return d if d > 0 else None


def sunlit(t, place, az, alt):
    """The least height at which the line of sight (az, alt as seen) from the place at t is in sunlight: the Earth a
    sphere whose radius is the place's distance from its centre less its height, the Sun from the engine (its centre;
    and its first limb and whole disc), no air. A dict: the Sun's height and twilight, and for the Sun's centre, first
    limb and whole disc the distance along the line and the height there (km); `daylight` where the place itself is
    lit; `never` where the line stays in the shadow; `ground` where it meets the Earth."""
    ov = ae.ObserverVector(t, place, False)
    o = np.array([ov.x, ov.y, ov.z]) * ae.KM_PER_AU
    r = float(np.linalg.norm(o)) - place.height / 1000.0
    s = sun_unit(t)
    m = np.array(ae.Rotation_HOR_EQJ(t, place).rot)
    u = hor_vector(az, alt) @ m
    u /= np.linalg.norm(u)
    sun = body("Sun", t, place)
    out = dict(az_deg=az, alt_deg=alt, sun_alt_deg=sun["alt_deg"], twilight=twilight(sun["alt_geometric_deg"]),
               earth_radius_km=r)
    tan_s = math.tan(math.radians(SUN_RADIUS_DEG))
    for key, widen in (("first_light", -tan_s), ("centre", 0.0), ("whole_disc", tan_s)):
        d = shadow_exit(o, u, s, r, widen)
        if d is None:
            out[key] = dict(state="ground")
        elif d == 0.0:
            out[key] = dict(state="daylight", distance_km=0.0, height_km=place.height / 1000.0)
        elif math.isinf(d):
            out[key] = dict(state="never")
        else:
            out[key] = dict(state="lit", distance_km=d, height_km=float(np.linalg.norm(o + d * u)) - r)
    c = out["centre"]
    out["least_height_km"] = c.get("height_km")
    out["state"] = c["state"]
    return out


# ---- satellites: where their positions plug in (the next strand) ---------------------------------------------------
def tle_source(path):
    """A source made from the orbital elements in `path` (TLE or OMM JSON; `satellites.read_file`), as `satellites`
    takes one: SGP4 (vendored) on each object's set nearest the time, turned from TEME to J2000. (source, None), or
    (None, why) where the file cannot be read or holds no elements."""
    from . import satellites as orbits
    try:
        sets, _ = orbits.read_file(path)
    except orbits.Refused as e:
        return None, str(e)
    return orbits.source(sets), None


def satellites(t, place, source):
    """The satellites a `source` gives, as bodies of the sky at t from the place, in `body`'s form, so that `measure`
    lists them and `near` searches them as it does the planets. A source is a callable, source(t) -> an iterable of
    (name, xyz_km): each satellite's geocentric place in km in the J2000 equator's frame (EQJ, the engine's) at the
    engine Time t (`satellites.source` makes one from orbital elements: SGP4, turned from TEME of date to J2000). Each
    body: `body`, bearing and height as seen (`az_deg`, `alt_deg`, refracted; `alt_geometric_deg`), its J2000
    place as seen from the place (`ra_j2000_deg`, `dec_j2000_deg`), `range_km`, `height_km` above R_EARTH_KM, its rate
    across the sky and its direction from its place SAT_DT later (`rate_deg_s`, `heading_deg`, as the planets'), and
    `lit` (`lit_point`). Light time (under 0.1 s) and the place's own speed (diurnal aberration, 0.3 arcsecond) are
    left out. Satellites below the horizon are kept, with their heights negative; the caller chooses."""
    if source is None:
        return []
    t1 = t.AddDays(SAT_DT / 86400.0)
    ov0, ov1 = ae.ObserverVector(t, place, False), ae.ObserverVector(t1, place, False)
    o0 = np.array([ov0.x, ov0.y, ov0.z]) * ae.KM_PER_AU
    o1 = np.array([ov1.x, ov1.y, ov1.z]) * ae.KM_PER_AU
    m0, m1 = eqj_to_hor(t, place), eqj_to_hor(t1, place)
    later = {name: np.asarray(x, float) for name, x in source(t1)}
    out = []
    for name, x in source(t):
        x = np.asarray(x, float)
        v = x - o0
        rng = float(np.linalg.norm(v))
        u = v / rng
        az0, alt0 = (float(a) for a in horizontal(u @ m0, refract=False))
        ra, dec = radec(u)
        b = dict(body=name, kind="satellite", az_deg=az0, alt_deg=alt0 + refraction(alt0), alt_geometric_deg=alt0,
                 ra_j2000_deg=float(ra), dec_j2000_deg=float(dec), range_km=rng,
                 height_km=float(np.linalg.norm(x)) - R_EARTH_KM, rate_deg_s=None, heading_deg=None, mag=None,
                 lit=lit_point(t, x))
        if name in later:
            v1 = later[name] - o1
            az1, alt1 = (float(a) for a in horizontal(v1 / np.linalg.norm(v1) @ m1, refract=False))
            b["rate_deg_s"], b["heading_deg"] = _motion(az0, alt0, az1, alt1, SAT_DT)
        out.append(b)
    return out


def field_from(path):
    """A plate solve's field from `mcdonald stars --json`'s output: ((ra, dec) of its centre, J2000; its diagonal in
    degrees). ValueError where the file holds no solved field."""
    import json
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        p = (d.get("results") or d).get("plate") or {}
    except (OSError, ValueError, AttributeError):
        raise ValueError(f"{path}: not the JSON `mcdonald stars --json` prints") from None
    if not p.get("solved"):
        raise ValueError(f"{path}: its stars were not identified (no plate solve), so it has no field on the sky")
    return (float(p["ra_deg"]), float(p["dec_deg"])), float(p["fov_diag_deg"])


def centre_at(centre, t, place):
    """(az, alt as seen) of a J2000 direction at t from the place."""
    hor = aberrated(unit(np.array([centre[0]]), np.array([centre[1]])), t) @ eqj_to_hor(t, place)
    az, alt = horizontal(hor)
    return float(az[0]), float(alt[0])


# ---- the stage -------------------------------------------------------------------------------------------------
def measure(t=None, place=None, at=None, radius=None, fov=None, rate=None, heading=None, vmax=VMAX, tle=None,
            source=None, sets=None, sets_said="", sets_why=None, track=None, track_why=None, time_error=None,
            place_error=None, n_null=None, shifts=None, sets_label=""):
    """The sky for a time (engine Time) and a place (engine Observer): a Found. With `at` (az, alt), the bodies near
    that direction with their chances, and the least sunlit height on that line. `source`: satellites' places
    (`satellites`), listed above the horizon and searched near `at`; `tle`: a file of orbital elements, handed to
    `tle_source`; `sets`: element sets already read (`satellites.load`), said as `sets_said`, or `sets_why` where they
    could not be had (a NO POWER for the satellites). `track`: the object's
    path on the sky (`satellites.track_from`; `track_why` where the plate held none): with sets, it is matched against
    every one of them (`satellites.match`, the time known to time_error seconds and the place to place_error km)."""
    fields = dict(time=None, place=None, sun=None, twilight=None, moon=None, planets=[], stars=[], at=None, near=[],
                  sunlit=None, satellites=None, match=None)
    res, npw, needs, notes = {}, [], [], []
    if t is None or place is None:
        miss = " and ".join(w for w, v in (("the time", t), ("the place", place)) if v is None)
        why = (f"nothing in the sky can be placed without {miss}: give --time (UTC) and --place LAT,LON[,HEIGHT_M]")
        npw.append(("sky", why))
        needs.append("the time (UTC) and the place (latitude, longitude, height) the video was filmed")
        res["the sky"] = f"The sky cannot be placed: {miss} {'is' if ' and ' not in miss else 'are'} not known."
        return Found("sky", res, fields, no_power=npw, needs=needs)
    fields["time"] = when_said(t)
    fields["place"] = dict(lat_deg=place.latitude, lon_deg=place.longitude, height_m=place.height)
    sun = body("Sun", t, place)
    fields["sun"] = sun
    fields["twilight"] = twilight(sun["alt_geometric_deg"])
    moon = body("Moon", t, place)
    fields["moon"] = moon
    fields["planets"] = [body(n, t, place) for n in PLANETS]
    fields["stars"] = stars_up(t, place, vmax=vmax)
    fields["vmax"] = vmax
    why_not = None
    if sets and source is None:
        from . import satellites as orbits
        source = orbits.source(sets)
    elif tle and source is None:
        source, why_not = tle_source(tle)
    sats = satellites(t, place, source)
    if tle or source is not None:
        fields["satellites"] = dict(tle=None if tle is None else str(tle), built=source is not None,
                                    elements=sets_said or None, up=[b for b in sats if b["alt_deg"] > 0])
        if why_not:
            needs.append(why_not)
    if track is not None or track_why:
        from . import satellites as orbits
        if track is None:
            fields["match"] = dict(verdict="NO POWER", why=track_why)
        elif not sets:
            fields["match"] = dict(verdict="NO POWER", why=sets_why or why_not or "no orbital elements were given")
            if not sets_why:
                needs.append("orbital elements for the satellites: --elements celestrak for the current ones, "
                             "--elements spacetrack for a past date, or a file")
        else:
            kw = {} if n_null is None else dict(n_null=n_null)
            if shifts is not None:
                kw["shifts"] = shifts
            fields["match"] = orbits.match(track, t, place, sets, orbits.TIME_S[0] if time_error is None else time_error,
                                           orbits.PLACE_KM[1] if place_error is None else place_error,
                                           source_said=sets_said, source_label=sets_label, **kw)
        if fields["match"]["verdict"] == "NO POWER":
            npw.append(("satellites", "no satellite can be matched: " + fields["match"]["why"]))
    elif sets_why:
        npw.append(("satellites", sets_why))
    if at is not None:
        az, alt = at
        rad = radius if radius is not None else (fov / 2.0 if fov else RADIUS)
        lst, alt_min = near(t, place, az, alt, rad, rate, heading, sats=sats)
        fields["at"] = dict(az_deg=az, alt_deg=alt, radius_deg=rad, alt_min_deg=alt_min, rate_deg_s=rate, heading_deg=heading)
        fields["near"] = lst
        fields["sunlit"] = sunlit(t, place, az, alt)
    res.update(said_result(fields))
    return Found("sky", res, fields, no_power=npw, needs=needs, notes=notes)


# ---- words -----------------------------------------------------------------------------------------------------
def _n(x, digits=2):
    if x is None:
        return "?"
    v = float(f"{x:.{digits}g}")
    return f"{v:,.0f}" if abs(v) >= 10 else f"{v:g}"


def compass(az):
    """A bearing as a point of the compass: north, northeast, ..."""
    names = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")
    return names[int(((az + 22.5) % 360.0) // 45.0)]


def said_result(f):
    """The lines a report would print, in the package's plain words (sciencespeak): one finding a sentence."""
    res = {}
    s, m = f["sun"], f["moon"]
    light = f["twilight"]
    res["the sun"] = (f"The Sun was {_n(abs(s['alt_deg']))} degrees {'above' if s['alt_deg'] >= 0 else 'below'} the "
                      f"horizon, so it was {'day' if light == 'day' else 'night' if light == 'night' else light}.")
    res["the moon"] = (f"The Moon was {'up' if m['alt_deg'] > 0 else 'down'}, {_n(abs(m['alt_deg']))} degrees "
                       f"{'above' if m['alt_deg'] > 0 else 'below'} the horizon in the {compass(m['az_deg'])}. It was "
                       f"{m['phase']}, {m['lit_fraction'] * 100:.0f} % lit.")
    up = [p for p in f["planets"] if p["alt_deg"] > 0]
    res["the planets"] = ("No planet was above the horizon." if not up else
                          "Above the horizon: " + ", ".join(f"{p['body']} in the {compass(p['az_deg'])} "
                                                           f"(magnitude {p['mag']:.1f})" for p in up) + ".")
    if f.get("at"):
        a = f["at"]
        near_ = f["near"]
        if not near_:
            res["near the direction"] = (f"No star to magnitude 8 and no planet is within {_n(a['radius_deg'])} degrees of "
                                         f"bearing {a['az_deg']:.0f}, height {a['alt_deg']:.0f}.")
        else:
            b = near_[0]
            res["near the direction"] = (
                f"The nearest body is {b['name']} ("
                + (f"a satellite, {'lit by the Sun' if b['lit'] else 'in the Earth shadow'}" if b["kind"] == "satellite"
                   else f"magnitude {b['mag']:.1f}") + f"), {_n(b['sep_deg'])} degrees away. "
                + ("Any of the satellites given" if b["kind"] == "satellite" else "A body that bright")
                + f" lies that close to {_pct(b['chance'])} of random directions in the sky, here and now. "
                "Its place alone does not say the object is it.")
            if b.get("rate_ratio") is not None:
                res["near the direction"] += (f" The object crossed the sky {_n(b['rate_ratio'])} times as fast as "
                                              f"{b['name']} does.")
        sl = f["sunlit"]
        if sl:
            if sl["state"] == "daylight":
                res["sunlight"] = "The Sun was up: the whole line of sight was in sunlight."
            elif sl["state"] == "never":
                res["sunlight"] = "That line of sight stays in the Earth's shadow all the way out."
            elif sl["state"] == "ground":
                res["sunlight"] = "That line of sight meets the ground."
            else:
                res["sunlight"] = (f"Along that line of sight, sunlight starts {_n(sl['least_height_km'], 3)} km above the "
                                   "ground. A satellite lit by the Sun would have to be higher than that.")
    if f.get("match"):
        from . import satellites as orbits
        res["satellites"] = orbits.said_result(f["match"])
    return res


def _pct(p):
    if p is None:
        return "?"
    return f"{p * 100:.2g} %" if p >= 0.0001 else "under 0.01 %"


def said(f):
    """What `mcdonald sky` prints, from the fields."""
    L = [f"{f['time']} at {f['place']['lat_deg']:.4f}, {f['place']['lon_deg']:.4f}, {f['place']['height_m']:.0f} m"]
    s = f["sun"]
    L.append(f"Sun: height {s['alt_deg']:+.2f} deg, bearing {s['az_deg']:.1f} deg: {f['twilight']}")
    m = f["moon"]
    L.append(f"Moon: height {m['alt_deg']:+.2f} deg, bearing {m['az_deg']:.1f} deg, {m['phase']}, {m['lit_fraction'] * 100:.0f} % lit, "
             f"magnitude {m['mag']:.1f}, {m['rate_deg_s']:.4f} deg/s toward {m['heading_deg']:.0f} deg")
    for p in f["planets"]:
        L.append(f"{p['body']}: height {p['alt_deg']:+.2f} deg, bearing {p['az_deg']:.1f} deg, magnitude {p['mag']:.1f}"
                 + (f", {p['rate_deg_s']:.4f} deg/s toward {p['heading_deg']:.0f} deg" if p["alt_deg"] > 0 else " (below the horizon)"))
    L.append(f"{len(f['stars'])} stars to magnitude {f['vmax']:g} above the horizon"
             + (":" if f["stars"] else ""))
    for x in f["stars"][:40]:
        L.append(f"  {x['name']} (HR {x['hr']}, V {x['v']:.2f}): height {x['alt_deg']:.2f} deg, bearing {x['az_deg']:.1f} deg, "
                 f"{x['rate_deg_s']:.4f} deg/s toward {x['heading_deg']:.0f} deg")
    if len(f["stars"]) > 40:
        L.append(f"  ... and {len(f['stars']) - 40} more (all in --json)")
    a = f.get("at")
    if a:
        L.append(f"within {a['radius_deg']:g} deg of bearing {a['az_deg']:.2f}, height {a['alt_deg']:.2f} "
                 f"(the chance: random lines of sight above {a['alt_min_deg']:g} deg, here and now):")
        if not f["near"]:
            L.append("  nothing to magnitude 8")
        for x in f["near"][:30]:
            extra = ""
            if x.get("rate_ratio") is not None:
                extra = f"; the object {x['rate_ratio']:.3g} times its rate"
                if x.get("heading_diff_deg") is not None:
                    extra += f", {x['heading_diff_deg']:.0f} deg off its direction"
            what = (f"satellite, {x['range_km']:,.0f} km away, {'lit' if x['lit'] else 'in the Earth shadow'}"
                    if x["kind"] == "satellite" else f"{x['kind']}, magnitude {x['mag']:.2f}")
            crosses = "?" if x["rate_deg_s"] is None else f"{x['rate_deg_s']:.4f}"
            L.append(f"  {x['name']} ({what}): {x['sep_deg']:.3f} deg away; "
                     + ("any of the satellites given" if x["kind"] == "satellite" else "a body as bright")
                     + f" that close on {_pct(x['chance'])} of lines of sight ({x['chance_from']}); it crosses at "
                     f"{crosses} deg/s{extra}")
        sl = f["sunlit"]
        if sl:
            def h(k):
                v = sl[k]
                return (f"{v['height_km']:.1f} km up, {v['distance_km']:.1f} km out" if v["state"] == "lit" else v["state"])
            L.append(f"sunlight on that line: the Sun's centre {h('centre')}; its first limb {h('first_light')}; its whole "
                     f"disc {h('whole_disc')} (a sphere of {sl['earth_radius_km']:.1f} km, no air)")
    sat = f.get("satellites")
    if sat:
        if not sat["built"]:
            L.append("satellites: none (the element file could not be read)")
        else:
            if sat.get("elements"):
                L.append(f"elements: {sat['elements']}")
            L.append(f"{len(sat['up'])} satellites above the horizon:")
            for b in sat["up"][:40]:
                L.append(f"  {b['body']}: height {b['alt_deg']:.2f} deg, bearing {b['az_deg']:.1f} deg, {b['range_km']:,.0f} km "
                         f"away, {'lit' if b['lit'] else 'in the Earth shadow'}"
                         + ("" if b["rate_deg_s"] is None else f", {b['rate_deg_s']:.4f} deg/s toward {b['heading_deg']:.0f} deg"))
            if len(sat["up"]) > 40:
                L.append(f"  ... and {len(sat['up']) - 40} more (all in --json)")
    if f.get("match"):
        from . import satellites as orbits
        L += orbits.said(f["match"])
    return L


# ---- CLI -------------------------------------------------------------------------------------------------------
def satellites_default(which):
    """The match's defaults as the help says them."""
    from . import satellites as orbits
    if which == "time":
        return f"{orbits.TIME_S[0]:g} s where the time gives seconds, else {orbits.TIME_S[1]:g} s"
    return f"from the digits of --place: half a unit of the last, at least {orbits.PLACE_KM[0] * 1000:g} m"


def main():
    import argparse
    from .report import emit, inputs_of, said_to_stderr
    from .clip import EXIT_NOTHING
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--time", help="when, in UTC: YYYY-MM-DDTHH:MM:SS (Z), or with its offset")
    ap.add_argument("--place", metavar="LAT,LON[,HEIGHT_M]", help="where: degrees north and east, and metres above sea level")
    ap.add_argument("--at", metavar="AZ,ALT", help="a direction: its bearing from north and its height, degrees, as seen")
    ap.add_argument("--field", metavar="STARS_JSON",
                    help="the field of a plate solve: what `mcdonald stars --json` printed (its centre at --time, and "
                         "half its diagonal as the radius)")
    sz = ap.add_mutually_exclusive_group()
    sz.add_argument("--radius", type=float, help=f"degrees round the direction to list bodies in (default {RADIUS:g})")
    sz.add_argument("--fov", type=float, help="the field of view across the picture, degrees: bodies within half of it")
    ap.add_argument("--rate", type=float, metavar="DEG_S", help="how fast the object crossed the sky, degrees a second")
    ap.add_argument("--heading", type=float, metavar="DEG",
                    help="the direction it crossed in, degrees clockwise from straight up as seen facing it")
    ap.add_argument("--vmax", type=float, default=VMAX, help=f"the faintest star listed (default {VMAX:g})")
    el = ap.add_mutually_exclusive_group()
    el.add_argument("--elements", metavar="SOURCE",
                    help="where the orbital elements come from. These are the numbers that fix each satellite's orbit. "
                         "'celestrak' gives today's, with no account. 'spacetrack' gives a past date's, with your own "
                         "login in ~/.config/mcdonald/spacetrack.ini; keep its data to yourself. A file of them works "
                         "too (TLE or OMM JSON)")
    el.add_argument("--tle", metavar="FILE", help="a file of orbital elements (TLE or OMM JSON): the same as --elements FILE")
    ap.add_argument("--plate", metavar="STARS_JSON",
                    help="the JSON that `mcdonald stars --json` printed for a video whose stars were identified, with "
                         "the object followed. Its path on the sky is matched against every satellite on place, rate "
                         "and direction. Needs --elements, and --time for the video's first frame")
    ap.add_argument("--time-error", type=float, metavar="S",
                    help="how many seconds the time may be off, either way. The match searches that whole stretch "
                         f"(default {satellites_default('time')})")
    ap.add_argument("--place-error", type=float, metavar="KM",
                    help=f"how many km the place may be off (default {satellites_default('place')})")
    ap.add_argument("--json", action="store_true", help="print the measurement as JSON on stdout")
    args = ap.parse_args()
    track = track_why = None
    try:
        t = parse_time(args.time) if args.time else None
        place = parse_place(args.place) if args.place else None
        at = parse_dir(args.at) if args.at else None
        radius = args.radius
        if args.field:
            if at is not None:
                raise ValueError("give --at or --field, not both")
            centre, diag = field_from(args.field)
            if t is not None and place is not None:
                at = centre_at(centre, t, place)
                radius = radius if radius is not None else diag / 2.0
        if args.plate:
            from . import satellites as orbits
            try:
                track = orbits.track_from(args.plate)
            except ValueError as e:
                if "not the JSON" in str(e):
                    raise
                track_why = str(e).split(": ", 1)[1]
        for v, name in ((args.time_error, "--time-error"), (args.place_error, "--place-error")):
            if v is not None and not v >= 0:
                raise ValueError(f"{name}: give a number of zero or more")
    except ValueError as e:
        ap.error(str(e))
    sets, sets_said, sets_label, refused = None, "", "", None
    with said_to_stderr(args.json) as lines:
        spec = args.elements or args.tle
        if spec and t is not None and place is not None:
            from . import satellites as orbits
            try:
                sets, sets_said = orbits.load(spec, t, say=print)
                sets_label = orbits.label(spec)
            except orbits.Refused as e:
                refused = str(e)
                print(f"refused: {refused}")
        time_error, place_error = args.time_error, args.place_error
        if args.plate and args.time and args.place:
            from . import satellites as orbits
            time_error = orbits.time_error_of(args.time) if time_error is None else time_error
            place_error = orbits.place_error_of(args.place) if place_error is None else place_error
        found = measure(t, place, at, radius, args.fov, args.rate, args.heading, args.vmax, sets=sets,
                        sets_said=sets_said, sets_label=sets_label, sets_why=refused, track=track, track_why=track_why,
                        time_error=time_error, place_error=place_error)
        if found.fields["time"] is not None:
            print("\n".join(said(found.fields)))
        for w in found.no_power:
            print(f"no power: {w[1]}")
        for n in found.needs:
            print(f"needs: {n}")
    code = EXIT_NOTHING if found.no_power else 0
    if args.json:
        emit(found.envelope("sky", inputs_of(args), None, said=lines, exit_code=code,
                            error=None if not code else found.no_power[0][1]))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
