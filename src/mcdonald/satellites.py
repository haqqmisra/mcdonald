"""Satellites for `mcdonald sky`: orbital elements, SGP4, and the match of an object's path across the sky against every
cataloged satellite on its place, its rate and its direction together, with the chance of so good a match.

  mcdonald sky --plate STARS_JSON --time UTC --place LAT,LON[,HEIGHT_M] --elements celestrak|spacetrack|FILE
               [--time-error S] [--place-error KM] [--json]

**Positions.** SGP4, the propagator the element sets are made for: Brandon Rhodes' `sgp4` 2.27 (MIT), its pure-Python
modules vendored as `mcdonald._vendor.sgp4` (no C++ extension; held to the published verification set in
tests/test_satellites.py). SGP4 gives a place in TEME, the true equator and a mean equinox of the date. It is turned to
the J2000 equator (EQJ, the frame of the star catalogue and of the plate solve) by the equation of the equinoxes (TEME
to the true equator and equinox of date) and the engine's rotation from that to J2000 (precession and nutation,
IAU 2006/2000B): `teme_to_eqj`. Method sections 116 and 117.

**Element sets** (`load`), per object the one whose epoch is nearest the clip's time, its age said:
- `celestrak`: the current sets from CelesTrak's GP service (no account): the active satellites and the brightest
  objects (rocket bodies among them), at most one fetch a day, kept in <storage>/elements/celestrak/.
- `spacetrack`: the past sets from Space-Track's `gp_history` (an account): one query a case, every object's sets with
  epochs from 3 days before the clip to 1 day after, kept in <storage>/elements/spacetrack/. The login is read only by
  this module, at run time, from ~/.config/mcdonald/spacetrack.ini (or the file $MCDONALD_SPACETRACK names): a section
  [spacetrack] with `identity` and `password`, readable by its owner alone. Space-Track's user agreement limits passing
  its data on, so the sets stay in the storage folder: never in a case's share file, a test or a published package.
- a file: TLE (two lines an object, a name line before them or not) or OMM as JSON (CelesTrak's or Space-Track's).

**The match** (`match`; IDEAS AM19). From a plate solve (`mcdonald stars --json`): the object's place on the sky at the
middle of its path, its rate and its direction there, each with its error. With the time of the video's first frame
and the place it was filmed: every cataloged object is carried over the stretch of time the stated time allows
(`--time-error`), and each one above the horizon is scored against the object on place, rate and direction together.
The tolerances come from the measurement's own errors and the element sets' own (their age), never from a fixed
number. The chance of so good a match is measured, never assumed: the same search for random places in that sky with
random directions at the object's own rate, over the same stretch of time (so that searching a longer stretch costs
what it should), and for the object's own path at other times (shifted by more than the stretch). A satellite in the
Earth's shadow cannot be the light, unless it carries its own; each candidate says whether it was lit.

Never a name on place alone (IDEAS F37): the words name a satellite only where place, rate and direction all match.
"""
import configparser
import json
import math
import os
import time as _time
from pathlib import Path

import numpy as np

from . import sky
from ._vendor import astronomy as ae

J2000_JD = 2451545.0
NODE_S = 60.0           # s: SGP4 is run at nodes this far apart; cubic Hermite between them (under a meter near the Earth)
PRUNE_DEG = 15.0        # an object below this many degrees under the horizon at both ends of a node's minute is not up in it
STEP_DEG = 1.0          # degrees: the finer steps of the search are such that a matching object moves about this far in one
STEP_S = (0.1, 10.0)    # s: and they are kept within these
Z = 3.0                 # each of place, rate and direction must match within this many of its errors
ALONG_KM = (1.0, 3.0)   # an element set's error along the orbit: km at its epoch, and km more for each day of age
CROSS_KM = (0.5, 0.5)   # and across it and in height: km at its epoch, and for each day of age (method section 116)
PLACE_KM = (0.01, 1.0)  # km: how well the place is known, unless the person says (--place-error): from the digits
                        # written (half the last one), at least 10 m; 1 km where they cannot be read
TIME_S = (1.0, 60.0)    # s: how well the time is known, unless the person says (--time-error): seconds given, or minutes only
NULL_N = 20_000         # random tracks of the chance
NULL_SHIFTS = 20        # the object's own path at this many other times
NULL_SEED = 20261122
SHIFT_POOL = 2e5        # the second null's stretches go to a pool of processes where each costs more SGP4 calls than this
CHANCE_WORTH = 0.01     # a match whose chance is this or more does not say the object was the satellite
TOP = 5                 # candidates listed
AGE_MAX_DAYS = 30.0     # an object whose nearest set is older than this (from the clip's time) is left out, and counted
CELESTRAK = "https://celestrak.org/NORAD/elements/gp.php?GROUP={group}&FORMAT=json"
CELESTRAK_GROUPS = ("active", "visual")
CELESTRAK_HOURS = 2.0   # CelesTrak's rule: the same data no more than once in about two hours
SPACETRACK = "https://www.space-track.org"
SPACETRACK_LOGIN = "/ajaxauth/login"
SPACETRACK_LOGOUT = "/ajaxauth/logout"
SPACETRACK_FIELDS = ("NORAD_CAT_ID", "OBJECT_NAME", "OBJECT_ID", "OBJECT_TYPE", "EPOCH", "MEAN_MOTION", "ECCENTRICITY",
                     "INCLINATION", "RA_OF_ASC_NODE", "ARG_OF_PERICENTER", "MEAN_ANOMALY", "EPHEMERIS_TYPE",
                     "CLASSIFICATION_TYPE", "ELEMENT_SET_NO", "REV_AT_EPOCH", "BSTAR", "MEAN_MOTION_DOT",
                     "MEAN_MOTION_DDOT")
SPACETRACK_DAYS = (-3.0, 1.0)     # the sets asked for: epochs from 3 days before the clip to 1 day after
SPACETRACK_ENV = "MCDONALD_SPACETRACK"
SPACETRACK_INI = Path("~/.config/mcdonald/spacetrack.ini")
DATA_USE = ("Space-Track's user agreement limits passing its data on: the sets stay in the storage folder, never in a "
            "case's share file, a test or a published package")


class Refused(Exception):
    """An element source that could not be used: the sentence says why and what to do. Never holds a password."""


# ---- element sets ----------------------------------------------------------------------------------------------
class ElementSet:
    """One object's orbital elements at one epoch: its catalog number, name and SGP4 record."""
    __slots__ = ("norad", "name", "sat", "kind")

    def __init__(self, norad, name, sat, kind=""):
        self.norad, self.name, self.sat, self.kind = int(norad), str(name).strip(), sat, str(kind or "")

    def days_from(self, t):
        """Days from the set's epoch to the engine Time t (UTC taken as UT1)."""
        return (t.ut - (self.sat.jdsatepoch - J2000_JD)) - self.sat.jdsatepochF

    def epoch_said(self):
        return sky.when_said(ae.Time(self.sat.jdsatepoch - J2000_JD + self.sat.jdsatepochF))

    def label(self):
        return f"{self.name or 'an object'} ({self.norad})"


def _satrec():
    from ._vendor.sgp4.api import Satrec
    return Satrec


def read_tle(text):
    """Element sets from TLE text: two lines an object, with a name line before them or not ('0 NAME' or 'NAME').
    (sets, lines refused)."""
    Satrec = _satrec()
    lines = [ln.rstrip("\r\n") for ln in str(text).splitlines()]
    out, bad, name, i = [], 0, None, 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("1 ") and i + 1 < len(lines) and lines[i + 1].startswith("2 "):
            try:
                s = Satrec.twoline2rv(ln.rstrip(), lines[i + 1].rstrip())
            except (ValueError, IndexError):
                bad += 1
            else:
                if not s.error:
                    out.append(ElementSet(s.satnum, name or f"NORAD {s.satnum}", s))
                else:
                    bad += 1
            name, i = None, i + 2
            continue
        if ln.strip():
            name = ln[2:].strip() if ln.startswith("0 ") else ln.strip()
        i += 1
    return out, bad


def read_omm(rows):
    """Element sets from OMM records (dicts with the CCSDS field names, as CelesTrak's and Space-Track's JSON give them;
    numbers as numbers or strings). (sets, records refused)."""
    from ._vendor.sgp4 import omm
    Satrec = _satrec()
    out, bad = [], 0
    for r in rows:
        try:
            f = {k: v for k, v in dict(r).items() if v is not None}
            ep = str(f["EPOCH"]).strip().rstrip("Zz").replace(" ", "T")
            f["EPOCH"] = ep if "." in ep else ep + ".000000"
            f.setdefault("CLASSIFICATION_TYPE", "U")
            f.setdefault("OBJECT_ID", "")
            for k, d in (("EPHEMERIS_TYPE", 0), ("ELEMENT_SET_NO", 999), ("REV_AT_EPOCH", 0)):
                f[k] = int(float(f.get(k, d) or d))
            s = Satrec()
            omm.initialize(s, f)
        except (KeyError, ValueError, TypeError, AttributeError):
            bad += 1
            continue
        if s.error:
            bad += 1
            continue
        out.append(ElementSet(f["NORAD_CAT_ID"], f.get("OBJECT_NAME") or f"NORAD {f['NORAD_CAT_ID']}", s,
                              f.get("OBJECT_TYPE", "")))
    return out, bad


def read_file(path):
    """Element sets from a file: OMM as JSON (a list of records), or TLE text. (sets, refused). Refused if none read."""
    p = Path(path).expanduser()
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise Refused(f"{p}: the element file cannot be read ({e.strerror or e})") from None
    if text.lstrip().startswith(("[", "{")):
        try:
            d = json.loads(text)
        except ValueError:
            raise Refused(f"{p}: not JSON that can be read") from None
        sets, bad = read_omm(d if isinstance(d, list) else [d])
    else:
        sets, bad = read_tle(text)
    if not sets:
        raise Refused(f"{p}: no orbital elements could be read from it (TLE lines or OMM JSON)")
    return sets, bad


def nearest(sets, t):
    """Per object, the set whose epoch is nearest t: a list ordered by catalog number."""
    best = {}
    for e in sets:
        d = abs(e.days_from(t))
        if e.norad not in best or d < best[e.norad][0]:
            best[e.norad] = (d, e)
    return [best[k][1] for k in sorted(best)]


def usable(sets, t, age_max=AGE_MAX_DAYS):
    """`nearest`, less the objects whose nearest set is more than age_max days from t: (sets, how many left out)."""
    use = nearest(sets, t)
    keep = [e for e in use if abs(e.days_from(t)) <= age_max]
    return keep, len(use) - len(keep)


# ---- frames ----------------------------------------------------------------------------------------------------
def teme_to_eqj(t):
    """The rotation from SGP4's TEME of date to the J2000 equator (EQJ) at t, as M with eqj = teme @ M (row vectors, as
    the engine's matrices). TEME to the true equator and equinox of date (EQD): a turn about the pole by the equation
    of the equinoxes (TEME's x-axis lies at that right ascension of date; IAU 2000B nutation, the engine's); EQD to
    EQJ: the engine's precession and nutation (`Rotation_EQD_EQJ`)."""
    e = t._etilt()
    q = math.radians(e.dpsi * math.cos(math.radians(e.mobl)) / 3600.0)
    c, s = math.cos(q), math.sin(q)
    rz = np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]])
    return rz @ np.array(ae.Rotation_EQD_EQJ(t).rot)


def teme_states(sets, t, offsets_s):
    """SGP4 for each set at t + offsets (seconds): positions (km) and velocities (km/s) in TEME, arrays (S, N, 3);
    NaN where SGP4 refuses (decayed, or elements it cannot carry)."""
    offs = (np.atleast_1d(np.asarray(offsets_s, float)) / 60.0).tolist()
    S, N = len(sets), len(offs)
    R, V = np.empty((S, N, 3)), np.empty((S, N, 3))
    for i, e in enumerate(sets):
        f, b = e.sat.sgp4_tsince, e.days_from(t) * 1440.0
        rows = [f(b + m) for m in offs]
        R[i] = [x[1] for x in rows]
        V[i] = [x[2] for x in rows]
    return R, V


def eqj_states(sets, t, offsets_s):
    """`teme_states` turned to J2000 (EQJ) with the rotation at t (it moves under 0.01 arcsecond in an hour)."""
    R, V = teme_states(sets, t, offsets_s)
    M = teme_to_eqj(t)
    return R @ M, V @ M


def source(sets):
    """A source for `sky.satellites`: for an engine Time, each object's name and geocentric J2000 place (km), from its
    set nearest that time (chosen once, at the first time asked, so that the second place a rate needs is the same
    set's)."""
    chosen = {}

    def at(t):
        if not chosen:
            chosen["sets"] = nearest(sets, t)
        use = chosen["sets"]
        R, _ = eqj_states(use, t, [0.0])
        return [(e.label(), R[i, 0]) for i, e in enumerate(use) if np.all(np.isfinite(R[i, 0]))]
    return at


# ---- carrying every object over a stretch of time --------------------------------------------------------------
class Window:
    """Every set's place over a stretch of time about t_ref (offsets lo_s..hi_s seconds): SGP4 at nodes NODE_S apart, in
    J2000 (km, km/s), and cubic Hermite interpolation between them on positions and velocities (for a near-Earth orbit
    over a minute, under a meter: the fourth derivative of the place is about omega^4 r)."""

    def __init__(self, sets, t_ref, lo_s, hi_s, node_s=NODE_S):
        self.sets, self.t_ref, self.h = sets, t_ref, float(node_s)
        k0, k1 = math.floor(lo_s / node_s), math.ceil(hi_s / node_s)
        self.nodes = np.arange(k0, max(k1, k0 + 1) + 1) * node_s
        mid = t_ref.AddDays(float(self.nodes.mean()) / 86400.0)
        R, V = teme_states(sets, t_ref, self.nodes)
        M = teme_to_eqj(mid)
        self.R, self.V = R @ M, V @ M
        self.ok = np.all(np.isfinite(self.R), axis=(1, 2))
        self.speed = np.full(len(sets), np.nan)                                   # km/s, each object's
        if self.ok.any():
            self.speed[self.ok] = np.median(np.linalg.norm(self.V[self.ok], axis=2), axis=1)

    def at(self, idx, offs):
        """Places and velocities of the objects `idx` at offsets `offs` (s): arrays (len(idx), len(offs), 3)."""
        offs = np.asarray(offs, float)
        k = np.clip(((offs - self.nodes[0]) // self.h).astype(int), 0, len(self.nodes) - 2)
        s = (offs - self.nodes[k]) / self.h
        h = self.h
        p0, p1 = self.R[idx][:, k], self.R[idx][:, k + 1]
        v0, v1 = self.V[idx][:, k], self.V[idx][:, k + 1]
        s2, s3 = s * s, s * s * s
        a = [(2 * s3 - 3 * s2 + 1), (s3 - 2 * s2 + s) * h, (-2 * s3 + 3 * s2), (s3 - s2) * h]
        d = [(6 * s2 - 6 * s) / h, (3 * s2 - 4 * s + 1), (-6 * s2 + 6 * s) / h, (3 * s2 - 2 * s)]
        P = sum(w[None, :, None] * x for w, x in zip(a, (p0, v0, p1, v1)))
        Vv = sum(w[None, :, None] * x for w, x in zip(d, (p0, v0, p1, v1)))
        return P, Vv


def observer(t, place):
    """The place's geocentric J2000 position (km) and velocity (km/s), and its zenith (a J2000 unit vector), at t."""
    st = ae.ObserverState(t, place, False)
    o = np.array([st.x, st.y, st.z]) * ae.KM_PER_AU
    ov = np.array([st.vx, st.vy, st.vz]) * ae.KM_PER_AU / 86400.0
    zen = np.array(ae.Rotation_EQJ_HOR(t, place).rot)[:, 2]
    return o, ov, zen


def topocentric(P, V, o, ov):
    """Directions (unit vectors), their angular velocities (rad/s, 3-vectors across the line of sight) and ranges (km),
    from the place's position and velocity, for places and velocities P, V (..., 3)."""
    d = P - o
    dv = V - ov
    rho = np.linalg.norm(d, axis=-1)
    u = d / rho[..., None]
    w = (dv - u * np.sum(u * dv, axis=-1)[..., None]) / rho[..., None]
    return u, w, rho


class Samples:
    """Every object's place across the sky at the search's steps, above the horizon and near the object's rate: the
    directions u (J2000 unit vectors), angular velocities w (rad/s), ranges (km), heights above the horizon (deg), the
    step's offset (s) and which object. `near` keeps, regardless of rate, those within `near_deg` of the direction p."""

    def __init__(self, win, place, offs, rate_gate=None, p=None, near_deg=None):
        S = len(win.sets)
        nodes = win.nodes
        up = np.zeros((S, len(nodes)), bool)
        alts = np.full((S, len(nodes)), -90.0)
        with np.errstate(invalid="ignore"):
            for k, off in enumerate(nodes):
                o, ov, zen = observer(win.t_ref.AddDays(off / 86400.0), place)
                d = win.R[:, k] - o
                alts[:, k] = np.degrees(np.arcsin(np.clip((d @ zen) / np.linalg.norm(d, axis=1), -1, 1)))
        alts[~np.isfinite(alts)] = -90.0
        up = alts > -PRUNE_DEG
        live = up[:, :-1] | up[:, 1:]                       # an object possibly up in each node's minute
        offs = np.asarray(offs, float)
        cell = np.clip(((offs - nodes[0]) // win.h).astype(int), 0, len(nodes) - 2)
        parts = {k: [] for k in ("u", "w", "rho", "alt", "off", "sat")}
        near = {k: [] for k in ("u", "w", "rho", "alt", "off", "sat")}
        self.computed = 0
        cos_near = math.cos(math.radians(near_deg)) if near_deg else None
        for c in np.unique(cell):
            idx = np.flatnonzero(live[:, c] & win.ok)
            if not len(idx):
                continue
            oo = offs[cell == c]
            P, V = win.at(idx, oo)
            for j, off in enumerate(oo):
                o, ov, zen = observer(win.t_ref.AddDays(off / 86400.0), place)
                u, w, rho = topocentric(P[:, j], V[:, j], o, ov)
                alt = np.degrees(np.arcsin(np.clip(u @ zen, -1, 1)))
                self.computed += len(idx)
                above = alt > 0
                rate = np.degrees(np.linalg.norm(w, axis=1))
                keep = above & (rate_gate(rate, rho, idx) if rate_gate is not None else True)
                for dct, m in ((parts, keep), (near, above & ((u @ p) >= cos_near) if cos_near is not None else None)):
                    if m is None or not m.any():
                        continue
                    dct["u"].append(u[m])
                    dct["w"].append(w[m])
                    dct["rho"].append(rho[m])
                    dct["alt"].append(alt[m])
                    dct["off"].append(np.full(int(m.sum()), off))
                    dct["sat"].append(idx[m])

        def cat(d):
            return {k: (np.concatenate(v) if v else np.zeros((0, 3) if k in ("u", "w") else 0,
                                                              int if k == "sat" else float)) for k, v in d.items()}
        self.__dict__.update(cat(parts))
        self.near = cat(near)
        self.n = len(self.off)
        self.objects_up = int(np.unique(self.sat).size) if self.n else 0


# ---- the score ---------------------------------------------------------------------------------------------------
def heading_at(u, w):
    """The direction of an angular velocity w at the place u, degrees from north through east (as the plate's)."""
    zhat = np.array([0.0, 0.0, 1.0])
    e = np.cross(zhat, u)
    ne = np.linalg.norm(e, axis=-1, keepdims=True)
    e = np.where(ne > 1e-12, e / np.where(ne > 0, ne, 1), np.array([0.0, 1.0, 0.0]))
    n = np.cross(u, e)
    return np.degrees(np.arctan2(np.sum(w * e, axis=-1), np.sum(w * n, axis=-1))) % 360.0


def score_pairs(probe, S, ii, jj, step, lo, hi, allow):
    """Each pair (probe ii, sample jj) scored: the object's own closest approach to the probe's place within the step
    about the sample (a straight line on the sky, from its angular velocity), held inside its own stretch of time
    [lo - allow, hi + allow] (the time the person allows, and its element set's error along the orbit as time); then its
    miss in place, rate and direction, each over its error: z_pos, z_rate, z_head, their squares' sum, the offset (s).
    `probe`: arrays u (n, 3), rate (deg/s), heading (deg), s_pos (deg), s_rate (deg/s), s_head (deg); `allow`: per
    object (s); the errors that come from each object's range (`ranged`) are added here."""
    u, w, rho, off, sat = S.u[jj], S.w[jj], S.rho[jj], S.off[jj], S.sat[jj]
    q = probe["u"][ii]
    ww = np.sum(w * w, axis=1)
    dt = np.sum((q - u) * w, axis=1) / np.where(ww > 0, ww, 1.0)
    a = allow[sat]
    dt = np.clip(dt, -step, step)
    dt = np.clip(off + dt, lo - a, hi + a) - off
    us = u + w * dt[:, None]
    us /= np.linalg.norm(us, axis=1, keepdims=True)
    sep = np.degrees(np.arccos(np.clip(np.sum(us * q, axis=1), -1, 1)))
    rate = np.degrees(np.sqrt(ww))
    head = heading_at(us, w)
    f = probe["ranged_km"][sat] / rho                       # radians: the place's and the set's own errors, at this range
    s_pos = np.hypot(probe["s_pos"][ii], np.degrees(f))
    s_rate = np.hypot(probe["s_rate"][ii], rate * f)
    s_head = probe["s_head"][ii]
    zp = sep / np.maximum(s_pos, 1e-9)
    zr = (rate - probe["rate"][ii]) / np.maximum(s_rate, 1e-12)
    zh = ((head - probe["heading"][ii] + 180.0) % 360.0 - 180.0) / np.maximum(s_head, 1e-9)
    return dict(z_pos=zp, z_rate=zr, z_head=zh, score=zp ** 2 + zr ** 2 + zh ** 2, offset_s=off + dt, sep_deg=sep,
                rate_deg_s=rate, heading_deg=head, sat=sat, range_km=rho)


def best_of(sc, ii, n_probe):
    """Per probe, its best pair among those within Z on all three (score, index into the pairs), inf / -1 for none."""
    ok = (np.abs(sc["z_pos"]) <= Z) & (np.abs(sc["z_rate"]) <= Z) & (np.abs(sc["z_head"]) <= Z)
    best = np.full(n_probe, np.inf)
    arg = np.full(n_probe, -1)
    if ok.any():
        k = np.flatnonzero(ok)
        order = k[np.lexsort((sc["score"][k], ii[k]))]          # by probe, then by score
        first = np.r_[True, ii[order][1:] != ii[order][:-1]]
        sel = order[first]
        best[ii[sel]] = sc["score"][sel]
        arg[ii[sel]] = sel
    return best, arg


# ---- the object's path, from the plate solve ---------------------------------------------------------------------
def track_from(path):
    """The object's path on the sky from `mcdonald stars --json`: a dict of its place at the middle of its path (J2000),
    that time (s from the first frame), its rate (deg/s) and direction (deg from north through east), and their errors.
    ValueError where the file holds no solved field or no path."""
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        p = (d.get("results") or d).get("plate") or {}
    except (OSError, ValueError, AttributeError):
        raise ValueError(f"{path}: not the JSON `mcdonald stars --json` prints") from None
    if not p.get("solved"):
        raise ValueError(f"{path}: its stars were not identified (no plate solve), so the object has no path on the sky")
    o = p.get("object") or {}
    need = ("rate_deg_s", "heading_deg", "t_mid_s", "ra_at_mid_deg", "dec_at_mid_deg")
    if any(o.get(k) is None for k in need):
        raise ValueError(f"{path}: the plate solve holds no path for the object (give stars --at or --track, and a "
                         "version of mcdonald that writes the path's middle)")
    k = float(p.get("k_px_per_deg") or 0) or None
    miss = float(p.get("miss_median_px") or 0)
    e = p.get("errors") or {}
    rate = float(o["rate_deg_s"])
    span = float(o.get("t_last_s", 0.0)) - float(o.get("t_first_s", 0.0))
    # the poses' own error where the object is (the frames' typical miss on the named stars) may differ between the
    # path's two ends: miss * sqrt(2) over the span, onto the rate, and over the path's length, onto its direction
    ends = math.sqrt(2.0) * miss / k if k else 0.0
    s_pos = math.sqrt((miss / k if k else 0.0) ** 2 + float(o.get("err_place_deg") or 0) ** 2
                      + (float(e.get("centre_arcmin") or 0) / 60.0) ** 2)
    s_rate = math.sqrt(float(o.get("err_deg_s") or 0) ** 2 + float(o.get("err_k_deg_s") or 0) ** 2
                       + ((ends / span) if span > 0 else 0.0) ** 2)
    s_head = min(90.0, math.sqrt(float(o.get("err_heading_deg") or 0) ** 2 + float(e.get("roll_deg") or 0) ** 2
                                 + (math.degrees(ends / (rate * span)) if span > 0 and rate > 0 else 0.0) ** 2))
    return dict(ra_deg=float(o["ra_at_mid_deg"]), dec_deg=float(o["dec_at_mid_deg"]), t_mid_s=float(o["t_mid_s"]),
                t_first_s=float(o.get("t_first_s", o["t_mid_s"])), t_last_s=float(o.get("t_last_s", o["t_mid_s"])),
                rate_deg_s=float(o["rate_deg_s"]), heading_deg=float(o["heading_deg"]), s_pos_deg=s_pos,
                s_rate_deg_s=s_rate, s_head_deg=s_head, frames=int(o.get("frames") or 0),
                miss_px=miss, k_px_per_deg=k)


def place_error_of(text):
    """How well a place written as 'LAT,LON[,HEIGHT]' is known, unless the person says: half a unit of its last digit
    of latitude or longitude, in km on the ground (a degree of latitude is 111 km), and at least PLACE_KM[0]."""
    try:
        lat, lon = [x.strip() for x in str(text).split(",")[:2]]
        dec = [len(x.split(".", 1)[1]) if "." in x else 0 for x in (lat, lon)]
        half = [0.5 * 10.0 ** -d * 111.2 for d in dec]
        half[1] *= math.cos(math.radians(float(lat)))
        return max(PLACE_KM[0], max(half))
    except (ValueError, IndexError):
        return PLACE_KM[1]


def time_error_of(text):
    """How well a time written as text is known, unless the person says: a second where seconds are given, else a
    minute."""
    s = str(text).strip().replace(" ", "T")
    clock = s.split("T", 1)[1] if "T" in s else ""
    for sep in ("+", "-", "Z", "z"):
        clock = clock.split(sep, 1)[0]
    return TIME_S[0] if clock.count(":") >= 2 else TIME_S[1]


# ---- the match ---------------------------------------------------------------------------------------------------
def _allowances(sets, t, speed):
    """Per object: (km of its set's own error across the orbit and in height, s of its error along the orbit as time)."""
    age = np.array([abs(e.days_from(t)) for e in sets])
    cross = CROSS_KM[0] + CROSS_KM[1] * age
    along = (ALONG_KM[0] + ALONG_KM[1] * age) / np.where(np.isfinite(speed) & (speed > 0.1), speed, 1.0)
    return cross, along, age


def _search(sets, t_mid, place, probes, window_s, place_km):
    """The search for one stretch of time: every object carried over [-window_s, window_s] about t_mid (and its own
    allowance), the samples near the probes' rate, and every probe scored, a chunk of probes at a time. Returns (the
    first probe's scored pairs or None, each probe's best score (inf for no match), the Samples, the Window, the
    allowances (km across, s along, age in days), the step in seconds)."""
    from scipy.spatial import cKDTree
    rate = float(probes["rate"][0])
    step = float(np.clip(STEP_DEG / max(rate, 0.01), *STEP_S))
    lo, hi = -window_s, window_s
    pad = 30.0 + step
    win = Window(sets, t_mid, lo - pad, hi + pad)
    cross, allow, age = _allowances(sets, t_mid, win.speed)
    allow = np.minimum(allow, pad - step)
    ranged = np.hypot(cross, place_km)              # km: the place's error and the set's own, independent
    probes = dict(probes, ranged_km=ranged)
    s_rate = float(probes["s_rate"].max())

    def rate_gate(r, rho, idx):
        return np.abs(r - rate) <= Z * np.sqrt(s_rate ** 2 + (r * ranged[idx] / rho) ** 2) + 1e-9

    offs = np.arange(lo - allow.max() - step, hi + allow.max() + step + 1e-9, step)
    p_real = probes["u"][0]
    S = Samples(win, place, offs, rate_gate, p_real, near_deg=5.0)
    n = len(probes["u"])
    if not S.n:
        return None, np.full(n, np.inf), S, win, (cross, allow, age), step
    s_pos_max = float(np.max(np.hypot(float(probes["s_pos"].max()), np.degrees(ranged[S.sat] / S.rho))))
    radius = Z * s_pos_max + 1.5 * step * rate * (1 + Z * s_rate / max(rate, 1e-9)) + 0.05
    tree = cKDTree(S.u)
    chord = 2 * math.sin(math.radians(radius) / 2)
    best = np.full(n, np.inf)
    first = None                                    # the first probe's pairs (the object's), kept whole for its list
    for a in range(0, n, 500):                      # the pairs a chunk of probes makes, scored and forgotten
        hits = tree.query_ball_point(probes["u"][a:a + 500], chord)
        lens = np.array([len(h) for h in hits], int)
        if not lens.sum():
            continue
        ii = np.repeat(np.arange(a, a + len(hits)), lens)
        jj = np.concatenate([np.asarray(h, int) for h in hits if len(h)])
        sc = score_pairs(probes, S, ii, jj, step, lo, hi, allow)
        b, _ = best_of(sc, ii - a, len(hits))
        best[a:a + len(hits)] = b
        if a == 0:
            k = ii == 0
            first = {key: v[k] for key, v in sc.items()}
    return first, best, S, win, (cross, allow, age), step


def _random_probes(t, place, track, n, alt_min, seed):
    """n random tracks: places spread evenly over the sky above alt_min at t (J2000), directions at random, the object's
    own rate and errors."""
    rng = np.random.default_rng(seed)
    z = rng.uniform(math.sin(math.radians(alt_min)), 1.0, n)
    a = rng.uniform(0.0, 2 * math.pi, n)
    r = np.sqrt(1 - z * z)
    hor = np.stack([r * np.cos(a), r * np.sin(a), z], -1)
    u = hor @ np.array(ae.Rotation_HOR_EQJ(t, place).rot)
    return dict(u=u, rate=np.full(n, track["rate_deg_s"]), heading=rng.uniform(0.0, 360.0, n),
                s_pos=np.full(n, track["s_pos_deg"]), s_rate=np.full(n, track["s_rate_deg_s"]),
                s_head=np.full(n, track["s_head_deg"]))


def _object_probe(track, t_mid=None, t_new=None, place=None):
    """The object as a probe; with t_mid, t_new and place, its path turned with the sky to another time (the same
    bearing, height and direction against the horizon)."""
    u = sky.unit(np.array([track["ra_deg"]]), np.array([track["dec_deg"]]))[0]
    if t_mid is not None:
        u = sky.aberrated(u, t_mid)
    head = track["heading_deg"]
    if t_new is not None:
        h = math.radians(head)
        e = np.cross([0.0, 0.0, 1.0], u)
        e /= np.linalg.norm(e)
        n_ = np.cross(u, e)
        d = math.cos(h) * n_ + math.sin(h) * e
        m0, m1 = sky.eqj_to_hor(t_mid, place), sky.eqj_to_hor(t_new, place)
        u, d = (u @ m0) @ m1.T, (d @ m0) @ m1.T
        head = float(heading_at(u[None], d[None])[0])
    return dict(u=u[None], rate=np.array([track["rate_deg_s"]]), heading=np.array([head]),
                s_pos=np.array([track["s_pos_deg"]]), s_rate=np.array([track["s_rate_deg_s"]]),
                s_head=np.array([track["s_head_deg"]]))


def _exact(e, t_mid, place, p, track, offset, allow_s, window_s):
    """A candidate again with SGP4 itself (no interpolation): its closest approach to the object's place within its
    stretch of time (Newton's steps on its own angular velocity), and there its place, its rate and direction over the
    object's own frames (the same straight line in time `stars` fits), its range, height and whether it was lit."""
    from .platesolve import path_rate
    lo, hi = -window_s - allow_s, window_s + allow_s
    dt = float(offset)
    for _ in range(4):
        tt = t_mid.AddDays(dt / 86400.0)
        R, V = eqj_states([e], tt, [0.0])
        o, ov, _ = observer(tt, place)
        u, w, rho = topocentric(R[0, 0], V[0, 0], o, ov)
        ww = float(w @ w)
        if not np.isfinite(ww) or ww <= 0:
            return None
        dt = float(np.clip(dt + float((p - u) @ w) / ww, lo, hi))
    span = np.linspace(track["t_first_s"], track["t_last_s"], 21) - track["t_mid_s"] + dt
    ts = t_mid.AddDays(dt / 86400.0)
    R, V = eqj_states([e], ts, span - dt)
    xyz = []
    for k, s in enumerate(span):
        tk = t_mid.AddDays(s / 86400.0)
        o, ov, _ = observer(tk, place)
        uu, _, _ = topocentric(R[0, k], V[0, k], o, ov)
        xyz.append(uu)
    xyz = np.array(xyz)
    pr = path_rate(span, xyz) if np.all(np.isfinite(xyz)) and track["t_last_s"] > track["t_first_s"] else None
    R0, V0 = eqj_states([e], ts, [0.0])
    o, ov, zen = observer(ts, place)
    u, w, rho = topocentric(R0[0, 0], V0[0, 0], o, ov)
    sep = float(np.degrees(np.arccos(np.clip(u @ p, -1, 1))))
    rate = float(np.degrees(np.linalg.norm(w))) if pr is None else pr["rate_deg_s"]
    head = float(heading_at(u[None], w[None])[0]) if pr is None else pr["heading_deg"]
    alt = float(np.degrees(np.arcsin(np.clip(u @ zen, -1, 1))))
    return dict(offset_s=dt, time=sky.when_said(ts), sep_deg=sep,
                rate_deg_s=rate, heading_deg=head, range_km=float(rho), alt_deg=alt,
                height_km=float(np.linalg.norm(R0[0, 0])) - sky.R_EARTH_KM, lit=bool(sky.lit_point(ts, R0[0, 0])),
                at=ts)


_SH = {}


def _shift_init(sets, lat, lon, height, W, place_km):
    _SH.update(sets=sets, place=ae.Observer(lat, lon, height), W=W, km=place_km)


def _shift_job(job):
    """One stretch of the second null: the object's own path at another time (a pool's job)."""
    ut, probe = job
    t_new = ae.Time(ut)
    return float(_search(usable(_SH["sets"], t_new)[0], t_new, _SH["place"], probe, _SH["W"], _SH["km"])[1][0])


def match(track, t0, place, sets, time_error_s=TIME_S[0], place_error_km=PLACE_KM[1], n_null=NULL_N, shifts=NULL_SHIFTS,
          source_said="", source_label="", seed=NULL_SEED, procs=None):
    """The object's path (`track_from`) against every set's object, at the video's first frame t0 (engine Time) from
    the place (engine Observer), the time known to within time_error_s and the place to place_error_km. A dict: the
    verdict (MATCH, NO MATCH), the candidates best first (each with its misses over their errors and, for the first
    few, the same again from SGP4 itself), what the search covered, and the chance of so good a match from random
    tracks in this sky over the same stretch of time, and from the object's own path at other times (those searches
    in `procs` processes where they are long: `progress.pooled`)."""
    clock = _time.perf_counter()
    t_mid = t0.AddDays(track["t_mid_s"] / 86400.0)
    use, old = usable(sets, t_mid)
    W = float(time_error_s)
    if not use:
        ages = [abs(e.days_from(t_mid)) for e in nearest(sets, t_mid)]
        return dict(verdict="NO POWER", why=(f"no element set is within {AGE_MAX_DAYS:g} days of the clip's time (the "
                                             f"nearest is {min(ages):,.0f} days from it): give the sets for that date "
                                             "(--elements spacetrack)" if ages else "no element sets were read"))
    probe = _object_probe(track, t_mid)
    p = probe["u"][0]
    az, alt = sky.horizontal(p @ sky.eqj_to_hor(t_mid, place))
    az, alt = float(az), float(alt)
    alt_min = sky.ALT_MIN if alt >= sky.ALT_MIN else 0.0
    rnd = _random_probes(t_mid, place, track, int(n_null), alt_min, seed)
    probes = {k: np.concatenate([probe[k], rnd[k]]) for k in probe}
    sc, best, S, win, (cross, allow, age), step = _search(use, t_mid, place, probes, W, place_error_km)
    real = float(best[0])
    nulls = best[1:]
    out = dict(verdict="MATCH" if np.isfinite(real) else "NO MATCH", time_first_frame=sky.when_said(t0),
               time_mid=sky.when_said(t_mid), time_error_s=W, place_error_km=float(place_error_km), z=Z,
               object=dict(ra_deg=track["ra_deg"], dec_deg=track["dec_deg"], az_deg=az, alt_deg=alt,
                           rate_deg_s=track["rate_deg_s"], heading_deg=track["heading_deg"],
                           err_place_deg=track["s_pos_deg"], err_rate_deg_s=track["s_rate_deg_s"],
                           err_heading_deg=track["s_head_deg"], t_mid_s=track["t_mid_s"], frames=track["frames"]))
    ages = np.array([abs(e.days_from(t_mid)) for e in use])
    out["elements"] = dict(source=source_said, label=source_label or source_said, sets=len(sets), objects=len(use),
                           left_out_old=old,
                           age_max_days_allowed=AGE_MAX_DAYS,
                           age_median_days=float(np.median(ages)) if len(ages) else None,
                           age_max_days=float(ages.max()) if len(ages) else None,
                           within_1_day=int((ages <= 1).sum()))
    out["searched"] = dict(objects=len(use), carried=int(win.ok.sum()), up=S.objects_up, samples=S.n, step_s=step,
                           computed=S.computed, from_s=-W, to_s=W, alt_min_deg=alt_min,
                           tolerance=dict(place_deg=Z * track["s_pos_deg"], rate_deg_s=Z * track["s_rate_deg_s"],
                                          heading_deg=Z * track["s_head_deg"],
                                          ranged_km=float(np.hypot(np.median(cross), place_error_km))))
    cands = []
    if sc is not None:
        mine = np.arange(len(sc["score"]))
        if len(mine):
            order = mine[np.argsort(sc["score"][mine], kind="stable")]
            seen = set()
            for k in order:
                s_ = int(sc["sat"][k])
                if s_ in seen:
                    continue
                seen.add(s_)
                ok = all(abs(sc[z][k]) <= Z for z in ("z_pos", "z_rate", "z_head"))
                cands.append(dict(index=s_, name=use[s_].name, norad=use[s_].norad, kind=use[s_].kind,
                                  matches=bool(ok), score=float(sc["score"][k]), z_pos=float(sc["z_pos"][k]),
                                  z_rate=float(sc["z_rate"][k]), z_head=float(sc["z_head"][k]),
                                  offset_s=float(sc["offset_s"][k]), sep_deg=float(sc["sep_deg"][k]),
                                  rate_deg_s=float(sc["rate_deg_s"][k]), heading_deg=float(sc["heading_deg"][k]),
                                  range_km=float(sc["range_km"][k]), epoch=use[s_].epoch_said(),
                                  element_age_days=float(use[s_].days_from(t_mid))))
                if len(cands) >= TOP:
                    break
    for c in cands[:3]:
        x = _exact(use[c["index"]], t_mid, place, p, track, c["offset_s"], float(allow[c["index"]]), W)
        if x is not None:
            at = x.pop("at")
            f = math.hypot(cross[c["index"]], place_error_km) / x["range_km"]
            zp = x["sep_deg"] / math.hypot(track["s_pos_deg"], math.degrees(f))
            zr = (x["rate_deg_s"] - track["rate_deg_s"]) / max(math.hypot(track["s_rate_deg_s"], x["rate_deg_s"] * f), 1e-12)
            zh = ((x["heading_deg"] - track["heading_deg"] + 180) % 360 - 180) / max(track["s_head_deg"], 1e-9)
            x.update(z_pos=zp, z_rate=zr, z_head=zh, matches=bool(max(abs(zp), abs(zr), abs(zh)) <= Z))
            oaz, oalt = sky.horizontal(p @ sky.eqj_to_hor(at, place))
            sl = sky.sunlit(at, place, float(oaz), float(oalt))
            x["object_line_sunlit_from_km"] = sl["least_height_km"]
            x["object_line_state"] = sl["state"]
            c["exact"] = x
    for c in cands:
        c.pop("index", None)
    out["candidates"] = cands
    # named only where SGP4 itself, without the search's interpolation and straight steps, agrees on all three
    if cands and cands[0]["matches"] and not (cands[0].get("exact") or {}).get("matches", True):
        cands[0]["matches"] = False
        cands[0]["unconfirmed"] = "SGP4 itself put it outside the tolerances the search found it within"
    out["best"] = cands[0] if cands and cands[0]["matches"] else None
    out["verdict"] = "MATCH" if out["best"] else "NO MATCH"
    # nearest in place alone, whatever their rate: for the words, never a name
    nr = S.near
    near_list = []
    if len(nr["off"]):
        sep = np.degrees(np.arccos(np.clip(nr["u"] @ p, -1, 1)))
        for k in np.argsort(sep):
            s_ = int(nr["sat"][k])
            if any(x["norad"] == use[s_].norad for x in near_list):
                continue
            near_list.append(dict(name=use[s_].name, norad=use[s_].norad, sep_deg=float(sep[k]),
                                  offset_s=float(nr["off"][k]), rate_deg_s=float(np.degrees(np.linalg.norm(nr["w"][k]))),
                                  heading_deg=float(heading_at(nr["u"][k][None], nr["w"][k][None])[0])))
            if len(near_list) >= TOP:
                break
    out["nearest_in_place"] = near_list
    any_ = int(np.isfinite(nulls).sum())
    good = int((nulls <= real).sum()) if np.isfinite(real) else any_
    out["chance"] = dict(trials=int(n_null), hits=good, share=good / max(1, int(n_null)), any_match=any_,
                         any_share=any_ / max(1, int(n_null)), alt_min_deg=alt_min,
                         how="random places above the horizon line given and random directions, at the object's own "
                             "rate and errors, over the same stretch of time")
    # the second null: the object's own path, turned with the sky, at other times
    sh = []
    if shifts:
        gap = 2 * W + 2 * float(allow.max()) + (track["t_last_s"] - track["t_first_s"]) + 120.0
        ks = [k for j in range(1, shifts // 2 + 1) for k in (j, -j)][:shifts]
        jobs = []
        for k in ks:
            t_new = t_mid.AddDays(k * gap / 86400.0)
            jobs.append((t_new.ut, _object_probe(track, t_mid, t_new, place)))
        from .progress import pooled
        work = len(use) * (2 * W + 120.0) / NODE_S          # SGP4 calls a stretch costs, about
        got = pooled(0 if work < SHIFT_POOL else procs, _shift_job, jobs, _shift_init,
                     (sets, place.latitude, place.longitude, place.height, W, place_error_km))
        for k, b in zip(ks, got):
            sh.append(dict(shift_s=k * gap, score=b if np.isfinite(b) else None))
        hits2 = sum(1 for x in sh if x["score"] is not None and (not np.isfinite(real) or x["score"] <= real))
        out["chance_shifted"] = dict(trials=len(sh), hits=hits2, gap_s=gap,
                                     how="the object's own place, rate and direction against the horizon, at other "
                                         "times as far apart as the stretch searched")
    out["seconds"] = _time.perf_counter() - clock
    return out


# ---- the element sources -----------------------------------------------------------------------------------------
def _user_agent():
    from . import __version__
    return f"mcdonald/{__version__}"


def _cache(*parts):
    from . import storage
    d = storage.home().joinpath("elements", *parts)
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _write(path, data):
    part = path.with_name(path.name + ".part")
    with open(part, "wb") as fh:
        fh.write(data)
    try:
        os.chmod(part, 0o600)
    except OSError:
        pass
    os.replace(part, path)


def celestrak(now=None, folder=None, opener=None, say=lambda *a: None):
    """CelesTrak's current sets (the groups CELESTRAK_GROUPS, as OMM JSON), fetched at most once a UTC day, and never
    again within CELESTRAK_HOURS of the last fetch: (sets, what was said of them). `opener`: something with urllib's
    `open(request, timeout=)` (tests pass a recorded one)."""
    import datetime as dt
    import urllib.error
    import urllib.request
    now = now or dt.datetime.now(dt.timezone.utc)
    folder = Path(folder) if folder else _cache("celestrak")
    folder.mkdir(parents=True, exist_ok=True)
    opener = opener or urllib.request.build_opener()
    rows, fetched = [], []
    for g in CELESTRAK_GROUPS:
        today = folder / f"{g}_{now:%Y-%m-%d}.json"
        recent = sorted(folder.glob(f"{g}_*.json"), key=lambda p: p.stat().st_mtime)
        use = today if today.exists() else None
        if use is None and recent and now.timestamp() - recent[-1].stat().st_mtime < CELESTRAK_HOURS * 3600:
            use = recent[-1]
        if use is None:
            req = urllib.request.Request(CELESTRAK.format(group=g), headers={"User-Agent": _user_agent()})
            try:
                with opener.open(req, timeout=120) as r:
                    data = r.read()
            except (urllib.error.URLError, OSError) as e:
                from .storage import why_unreachable
                raise Refused(why_unreachable(e, "CelesTrak") + "; or give --elements FILE") from None
            try:
                got = json.loads(data.decode("utf-8"))
            except ValueError:
                raise Refused(f"CelesTrak's answer for the group '{g}' was not the element sets expected "
                              f"(it began {data[:60]!r})") from None
            if not isinstance(got, list):
                raise Refused(f"CelesTrak's answer for the group '{g}' was not a list of element sets")
            _write(today, data)
            use = today
            fetched.append(g)
        with open(use, encoding="utf-8") as fh:
            rows += json.load(fh)
        say(f"CelesTrak '{g}': {use.name}")
    seen, uniq = set(), []
    for r in rows:
        k = r.get("NORAD_CAT_ID")
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    sets, bad = read_omm(uniq)
    said = (f"CelesTrak's current element sets ({', '.join(CELESTRAK_GROUPS)}; "
            + (f"fetched now: {', '.join(fetched)}" if fetched else "kept from today's fetch") + f"): {len(sets):,} objects")
    return sets, said


def credentials_path():
    return Path(os.environ.get(SPACETRACK_ENV) or SPACETRACK_INI).expanduser()


def credentials(path=None):
    """The Space-Track login (identity, password) from its file, or Refused saying how to make it. The file must be
    the owner's alone (mode 600 where the system has modes). Nothing of the file is ever printed."""
    p = Path(path) if path else credentials_path()
    how = (f"make the file {p} with a heading [spacetrack] and two lines under it, 'identity = <your Space-Track "
           f"login>' and 'password = <your password>'. Then run 'chmod 600 {p}'. An account is free at "
           f"{SPACETRACK}/auth/createAccount")
    if not p.is_file():
        raise Refused(f"no Space-Track login: {how}")
    if os.name == "posix":
        mode = p.stat().st_mode & 0o777
        if mode & 0o077:
            raise Refused(f"the Space-Track login file {p} can be read by others (mode {mode:o}): run 'chmod 600 {p}'")
    cp = configparser.ConfigParser(interpolation=None)
    try:
        with open(p, encoding="utf-8") as fh:
            cp.read_file(fh)
    except (OSError, configparser.Error, UnicodeDecodeError):
        raise Refused(f"the Space-Track login file {p} cannot be read as [spacetrack] identity and password: {how}") from None
    sec = cp["spacetrack"] if cp.has_section("spacetrack") else {}
    ident, pw = (sec.get("identity") or "").strip(), (sec.get("password") or "").strip()
    if not ident or not pw:
        raise Refused(f"the Space-Track login file {p} lacks its identity or its password: {how}")
    return ident, pw


def spacetrack_window(t):
    """The UTC dates (from, to) of the sets asked for a clip at t: from 3 days before to 1 day after, whole days."""
    import datetime as dt
    d = t.Utc()
    a = (d + dt.timedelta(days=SPACETRACK_DAYS[0])).date()
    b = (d + dt.timedelta(days=SPACETRACK_DAYS[1])).date() + dt.timedelta(days=1)
    return a, b


def spacetrack_query(a, b):
    """The one query a case makes: every object's sets with epochs from date a to date b (whole days)."""
    return (f"/basicspacedata/query/class/gp_history/EPOCH/{a:%Y-%m-%d}--{b:%Y-%m-%d}/predicates/"
            f"{','.join(SPACETRACK_FIELDS)}/format/json")


def spacetrack(t, folder=None, opener=None, login_file=None, say=lambda *a: None):
    """Space-Track's past sets for a clip at t: one query a case (`spacetrack_query`), kept in the storage folder and
    used again for any clip whose window it covers. (sets, what was said). Refused, saying why, where the login file
    is missing or open to others, the login is refused, the rate limit is passed, or the answer is not element sets.
    `opener`: as urllib's, with cookies (tests pass a recorded one)."""
    import datetime as dt
    import http.cookiejar
    import urllib.error
    import urllib.parse
    import urllib.request
    a, b = spacetrack_window(t)
    folder = Path(folder) if folder else _cache("spacetrack")
    folder.mkdir(parents=True, exist_ok=True)
    have = None
    for f in sorted(folder.glob("gp_history_*_*.json")):
        try:
            fa, fb = (dt.date.fromisoformat(x) for x in f.stem.split("_")[2:4])
        except ValueError:
            continue
        if fa <= a and fb >= b:
            have = f
            break
    if have is None:
        ident, pw = credentials(login_file)
        opener = opener or urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        ua = {"User-Agent": _user_agent()}

        def ask(path, data=None):
            req = urllib.request.Request(SPACETRACK + path, data=data, headers=ua)
            try:
                with opener.open(req, timeout=600) as r:
                    return getattr(r, "status", 200), r.read()
            except urllib.error.HTTPError as e:
                body = e.read() if hasattr(e, "read") else b""
                return e.code, body or b""
            except (urllib.error.URLError, OSError) as e:
                from .storage import why_unreachable
                raise Refused(why_unreachable(e, "Space-Track")) from None

        def limited(code, body):
            return code == 429 or b"rate limit" in body[:2000].lower()

        code, body = ask(SPACETRACK_LOGIN, urllib.parse.urlencode({"identity": ident, "password": pw}).encode())
        del pw
        if limited(code, body):
            raise Refused("Space-Track says its rate limit was passed: wait an hour and try again (nothing was saved)")
        if code in (401, 403) or b"failed" in body[:200].lower() or code >= 400:
            raise Refused(f"Space-Track refused the login{f' (answer {code})' if code >= 400 else ''}: check the "
                          f"identity and password in "
                          f"{credentials_path() if not login_file else login_file}, and that the account is active")
        say(f"Space-Track: asking for every object's sets with epochs from {a} to {b} (one query)")
        code, body = ask(spacetrack_query(a, b))
        try:
            ask(SPACETRACK_LOGOUT)
        except Refused:
            pass
        if limited(code, body):
            raise Refused("Space-Track says its rate limit was passed: wait an hour and try again (nothing was saved)")
        if code >= 400:
            raise Refused(f"Space-Track answered {code} to the query for element sets (nothing was saved)")
        try:
            rows = json.loads(body.decode("utf-8"))
        except ValueError:
            raise Refused(f"Space-Track's answer was not the element sets expected (it began {body[:60]!r}); "
                          "nothing was saved") from None
        if not isinstance(rows, list) or (rows and not all(isinstance(r, dict) and "EPOCH" in r and "NORAD_CAT_ID" in r
                                                            for r in rows[:50])):
            raise Refused("Space-Track's answer was not a list of element sets with their epochs; nothing was saved")
        have = folder / f"gp_history_{a:%Y-%m-%d}_{b:%Y-%m-%d}.json"
        _write(have, body)
        say(f"Space-Track: {len(rows):,} element sets kept in {have} ({DATA_USE})")
    with open(have, encoding="utf-8") as fh:
        rows = json.load(fh)
    sets, bad = read_omm(rows)
    if not sets:
        raise Refused(f"{have}: no element sets could be read from it")
    return sets, (f"Space-Track's past element sets, epochs from {a} to {b}: {len(sets):,} sets of "
                  f"{len({e.norad for e in sets}):,} objects")


def label(spec):
    """The element source in a few words, for the report."""
    s = str(spec).strip()
    return {"celestrak": "CelesTrak's current element sets",
            "spacetrack": "Space-Track's past element sets"}.get(s.lower(), f"the element file {Path(s).name}")


def load(spec, t=None, say=lambda *a: None):
    """Element sets from `--elements`: 'celestrak', 'spacetrack' (needs the time) or a file. (sets, what was said)."""
    s = str(spec).strip()
    if s.lower() == "celestrak":
        return celestrak(say=say)
    if s.lower() == "spacetrack":
        if t is None:
            raise Refused("Space-Track's past sets are asked for a time: give --time")
        return spacetrack(t, say=say)
    sets, bad = read_file(s)
    return sets, (f"the element file {Path(s).name}: {len(sets):,} sets of {len({e.norad for e in sets}):,} objects"
                  + (f" ({bad} refused)" if bad else ""))


# ---- words -----------------------------------------------------------------------------------------------------
def _n(x, digits=2):
    return sky._n(x, digits)


def _span(s):
    """A stretch of time in words."""
    s = float(s)
    if s < 90:
        v = f"{s:g}"
        return f"{v} second" + ("" if v == "1" else "s")
    if s < 5400:
        v = _n(s / 60.0)
        return f"{v} minute" + ("" if v == "1" else "s")
    v = _n(s / 3600.0)
    return f"{v} hour" + ("" if v == "1" else "s")


def _clock(when):
    """'2026-11-22 18:03:12 UTC' -> '18:03:12 UTC'."""
    return when.split(" ", 1)[1] if " " in str(when) else str(when)


def said_result(m):
    """The report's sentences for a match (sciencespeak): the verdict first, then how sure."""
    if m["verdict"] == "NO POWER":
        return f"No satellite can be matched: {m['why']}."
    el = m["elements"]
    W = _span(m["time_error_s"])
    orbits = (f"The orbits come from {el.get('label') or 'the element sets given'}. Each satellite's element set, the "
              "numbers that fix its orbit at one moment, is the one nearest the time of the video")
    orbits += (f". Half of them are within {_n(el['age_median_days'])} days of it." if el.get("age_median_days") is not None
               else ".")
    old = (f" {el['left_out_old']:,} objects were left out, because their element sets are more than "
           f"{_n(el['age_max_days_allowed'])} days from that time." if el.get("left_out_old") else "")
    c = m["chance"]
    if m["verdict"] == "MATCH":
        b = m["best"]
        x = b.get("exact") or b
        hits = "none" if not c["hits"] else f"{c['hits']:,}"
        out = [f"The object matches the satellite {b['name']} (catalog number {b['norad']}) in its place, its rate and "
               "its direction across the sky.",
               f"At {_clock(x.get('time') or m['time_mid'])} the satellite was {_n(x['sep_deg'])} degrees from the "
               f"object's place, and it crossed the sky at {_n(x['rate_deg_s'])} degrees a second.",
               f"So good a match turns up by chance for {hits} of {c['trials']:,} random paths across this sky, over the "
               f"same {W} either side."]
        if c["share"] >= CHANCE_WORTH:
            out.append("That is too common for the match to say the object was this satellite.")
        if x.get("lit") is True:
            out.append(f"The satellite was lit by the Sun, {_n(x['height_km'], 3)} km up.")
        elif x.get("lit") is False:
            out.append("The satellite was in the Earth's shadow, so it could be the light only if it carries a light of "
                       "its own.")
        return " ".join(out + [orbits]) + old
    tol = m["searched"]["tolerance"]
    out = ["No cataloged satellite matches the object's place, rate and direction together.",
           f"The search covered {m['searched']['objects']:,} objects, over {W} either side of the time given.",
           f"A match had to come within {_n(tol['place_deg'])} degrees of the object's place, give or take each "
           "satellite's own error.",
           f"Its rate had to agree within {_n(tol['rate_deg_s'])} degrees a second, and its direction within "
           f"{_n(tol['heading_deg'])} degrees.",
           f"A random path across this sky finds such a match {c['any_match']:,} times in {c['trials']:,}."]
    return " ".join(out + [orbits]) + old


def said(m):
    """What `mcdonald sky --plate` prints of the match: the report's sentences, then the numbers."""
    L = [f"satellites: {m['verdict']}" + (f" -- {m['why']}" if m["verdict"] == "NO POWER" else "")]
    if m["verdict"] == "NO POWER":
        return L
    L.append("  " + said_result(m))
    el, se, o = m["elements"], m["searched"], m["object"]
    L.append(f"  elements: {el['source']}; {el['objects']:,} objects used, their sets' ages median "
             f"{el['age_median_days']:.2f} d, largest {el['age_max_days']:.2f} d" if el.get("age_median_days") is not None
             else f"  elements: {el['source']}")
    if el.get("left_out_old"):
        L.append(f"  left out: {el['left_out_old']:,} objects whose nearest set is over {el['age_max_days_allowed']:g} days "
                 "from the clip")
    L.append(f"  the object at {m['time_mid']} (the path's middle; first frame {m['time_first_frame']}): RA "
             f"{o['ra_deg']:.3f}, Dec {o['dec_deg']:+.3f}, bearing {o['az_deg']:.1f}, height {o['alt_deg']:.1f} deg; "
             f"{o['rate_deg_s']:.4f} +- {o['err_rate_deg_s']:.4f} deg/s toward {o['heading_deg']:.1f} +- "
             f"{o['err_heading_deg']:.2f} deg; place +- {o['err_place_deg']:.4f} deg")
    t = se["tolerance"]
    L.append(f"  searched: {se['objects']:,} objects, {se['up']:,} up near its rate, +-{m['time_error_s']:g} s about that "
             f"time (and each set's error along its orbit), steps of {se['step_s']:.2f} s; within {m['z']:g} times each "
             f"error: place {t['place_deg']:.4f} deg, rate {t['rate_deg_s']:.4f} deg/s, direction {t['heading_deg']:.2f} "
             f"deg, plus {t['ranged_km']:.2f} km at each object's range (the place's and the set's own errors)")
    if not m["candidates"]:
        L.append("  no object came near the object's place at its rate")
    for c in m["candidates"]:
        x = c.get("exact") or {}
        L.append(f"  {'MATCH ' if c['matches'] else '      '}{c['name']} ({c['norad']}): {c['sep_deg']:.4f} deg away at "
                 f"{c['offset_s']:+.2f} s, {c['rate_deg_s']:.4f} deg/s toward {c['heading_deg']:.1f}; misses over errors "
                 f"{c['z_pos']:.2f}, {c['z_rate']:+.2f}, {c['z_head']:+.2f}; set {c['element_age_days']:+.2f} d old")
        if x:
            L.append(f"         SGP4 itself: {x['sep_deg']:.4f} deg at {x['time']} ({x['offset_s']:+.2f} s), "
                     f"{x['rate_deg_s']:.4f} deg/s toward {x['heading_deg']:.1f}; {x['range_km']:,.0f} km away, "
                     f"{x['height_km']:,.0f} km up, {'lit' if x['lit'] else 'in the Earth shadow'}")
    c = m["chance"]
    L.append(f"  chance: {c['hits']:,} of {c['trials']:,} random tracks matched as well ({c['any_match']:,} matched at "
             f"all), places above {c['alt_min_deg']:g} deg, the object's rate and errors, the same stretch of time")
    c2 = m.get("chance_shifted")
    if c2:
        L.append(f"  the object's own path at {c2['trials']} other times, {c2['gap_s']:,.0f} s apart: {c2['hits']} matched "
                 "as well")
    L.append(f"  ({m['seconds']:.1f} s)")
    return L
