"""Satellites in `mcdonald sky`: does SGP4 (vendored) reproduce the published verification set, does its TEME place
turn to J2000 where independent sources put it, do the element sources read what they should and refuse what they
should, and does the match name a satellite drawn crossing a star field, and only it?

- SGP4 against the verification set of Vallado, Crawford, Hujsak and Kelso (2006), "Revisiting Spacetrack Report #3"
  (AIAA 2006-6753): every case of SGP4-VER.TLE against the C++ reference output tcppver.out, both shipped with sgp4
  (MIT) and vendored with it: positions within 2e-7 km and velocities within 2e-7 km/s (sgp4's own tolerance), the
  orbital elements as printed, and the seven cases that must fail, with their error codes.
- TEME to J2000 (`satellites.teme_to_eqj`) against astropy 7.2's TEME -> GCRS (ERFA, the IAU SOFA routines), numbers
  computed once on 2026-11-22 and stored here: within half an arcsecond.
- The ISS against JPL Horizons (its trajectory 'iss', fetched 2026-11-22 from the Horizons API and stored here): one
  CelesTrak element set at four times from 30 minutes before its epoch to 50 minutes after, its geocentric J2000 place
  and its place seen from four places: within 1 km and within 1 km at its range, what SGP4 on fresh elements allows.
- Reading elements: TLE with and without name lines, OMM JSON as CelesTrak and Space-Track write it, the same orbit
  from both, the set nearest a time; the `--tle` hook as a source of the sky.
- The two clients on recorded answers written by hand (no network, and no real login file): CelesTrak's once a day;
  Space-Track's login file (missing, open to others, incomplete), one query a case, a login refused, a rate limit, an
  answer that is not element sets. No message holds the password.
- A drawn known answer end to end: the ISS's real element set over northern Poland at 16:54 UTC on 2026-11-22 (49
  degrees up in Pegasus, sunlit, the Sun 19 degrees down), a star field drawn from the shipped catalogue with the ISS
  drawn crossing it at its true rate among 3,000 drawn orbits; `stars` identifies the stars and measures the path, and
  the match names the ISS with a small chance. Then the same field with the mover's direction turned 90 degrees, its
  rate doubled, the time given 10 seconds off with 2 allowed, or the place moved 1,000 km: no match.
- The command: `mcdonald sky --plate --elements FILE`, and NO POWER without a solved field or elements.

    python3 tests/test_satellites.py        # or: pytest tests/

No network, no video data.
"""
import datetime as dt
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcdonald import satellites as orbits, sky, stars  # noqa: E402
from mcdonald._vendor import astronomy as ae  # noqa: E402

FAIL = []
VENDOR = Path(orbits.__file__).with_name("_vendor") / "sgp4"
# SHA-256 of the vendored files, their line endings read as LF (a Windows checkout may write CRLF; SGP4-VER.TLE is CRLF
# as released, d246d1d9d768ace445a38a965713fa9ba52d80fd8a41a0502ff83d7acffe2881 byte for byte). Unchanged from the sgp4
# 2.27 sdist (SHA-256 06d37247c6985739b707b8b39b6b83e06e8af783b2531e31965501ba983985f9) except five, whose
# `from sgp4.X import` lines were made relative (`from .X import`, 11 lines in all) so that the copy never imports an
# installed sgp4; their sums before that are in THIRD_PARTY_NOTICES.md.
VENDOR_SHA256 = {
    "__init__.py": "8f01018363382658c82ae05408e8fb00e077c02be3b6a857478205f887da6b0e",
    "alpha5.py": "98b6a004d971f25f837a0efa1f073e6bc6a36314fd1448b3078473db9ab4267a",
    "api.py": "e61f7a4b1ddd026a0cfd147ef18cf2eaf1aee9e05eae9098677cbd811f519bf3",
    "earth_gravity.py": "1e1d04ce341c2d679794ce56a9cab0098aced8c3c01a7d64fcf8f14bedecc263",
    "ext.py": "31240fe331e03d3427adf8afc113838a6a09ab769d5c484b8c13c7cbf1fc6287",
    "functions.py": "8947e790097ae705f35244a3233a8b0ec61b214873618a241488686993b79e40",
    "io.py": "136a286481466f077f363adb2b1630503bd324940334e057c12ed95db0369319",
    "model.py": "bcac04757d54a9f6a5a5cc231dcc4fea284824ed1fbb1bbe93da08410708a1c8",
    "omm.py": "1a8975a97e9fadcd335e30d4fbdc3136ee9b557b53b48aacce956fe3169b836d",
    "propagation.py": "743548e39f0ec0cfff0ed5e717fa54280945235a2d0bc876a742ce6f6e9149d1",
    "SGP4-VER.TLE": "1680b1d2c2eb323589d92e0870cc3bd69a637a91646b1e65d9e3c3ed6c2c825a",
    "tcppver.out": "687bf28dbe52df86e8e60ab5cb4a08d1aa3dbcaf4e63b1f7ab95f044fbe3833b",
    "LICENSE": "4474ea9eccbb829c6bc3652381bfe78b1c815de021d4a284a2a5b383a374d030",
}
# The ISS's element set as CelesTrak gave it (GROUP=stations, fetched 2026-11-22 21:42 UTC).
ISS_TLE = """ISS (ZARYA)
1 25544U 98067A   26326.55861647  .00009004  00000+0  16808-3 0  9999
2 25544  51.6321 236.3579 0007405  53.9088 306.2585 15.49552037596307"""
# The same set as CelesTrak's OMM JSON gives its fields (numbers), and as Space-Track's gp_history JSON (strings).
ISS_OMM = {"OBJECT_NAME": "ISS (ZARYA)", "OBJECT_ID": "1998-067A", "EPOCH": "2026-11-22T13:24:24.463008",
           "MEAN_MOTION": 15.49552037, "ECCENTRICITY": 0.0007405, "INCLINATION": 51.6321, "RA_OF_ASC_NODE": 236.3579,
           "ARG_OF_PERICENTER": 53.9088, "MEAN_ANOMALY": 306.2585, "EPHEMERIS_TYPE": 0, "CLASSIFICATION_TYPE": "U",
           "NORAD_CAT_ID": 25544, "ELEMENT_SET_NO": 999, "REV_AT_EPOCH": 59630, "BSTAR": 0.00016808,
           "MEAN_MOTION_DOT": 0.00009004, "MEAN_MOTION_DDOT": 0}
# JPL Horizons, the ISS (-125544, trajectory 'iss'), fetched 2026-11-22 from https://ssd.jpl.nasa.gov/api/horizons.api:
# observer tables (QUANTITIES 1,2,4,20; APPARENT=AIRLESS; EXTRA_PREC) from four places, and geocentric vectors (ICRF,
# km). Each: lat, lon, height m, time UTC; astrometric RA, Dec (ICRF); azimuth, elevation (airless); range (AU);
# geocentric x, y, z (km).
HORIZONS = {
    "South Pacific": (-40.0, -148.7, 0.0, "2026-11-22T12:54:00Z", 91.392018071, -89.437500752, 180.371847470,
                      40.507698047, 0.00000432148422, (-1.358008571304426E+03, 4.709869780009592E+03, -4.721003637918585E+03)),
    "Atlantic": (2.0, -27.0, 0.0, "2026-11-22T13:24:00Z", 232.373578418, -41.201049086, 182.989231965, 46.636129625,
                 0.00000372583726, (-3.893212811010744E+03, -5.566458929652424E+03, -1.363085973272529E+02)),
    "Central Russia": (52.0, 36.0, 200.0, "2026-11-22T13:44:00Z", 313.025098829, 18.587331205, 163.373941420,
                       55.819232354, 0.00000333723043, (2.491579791443186E+03, -3.637926201107927E+03, 5.156510689513301E+03)),
    "New Guinea": (-9.4, 147.2, 50.0, "2026-11-22T14:14:00Z", 89.220837049, -15.337399590, 105.303615819, 62.755034180,
                   0.00000316402038, (2.964074861400379E+03, 6.009596776691812E+03, -1.167977097777837E+03)),
}
# astropy 7.2: TEME(vector, obstime).transform_to(GCRS(obstime)), km, computed 2026-11-22 (the strand's
# scripts/frame_vs_astropy.py): (time, TEME vector, GCRS vector).
ASTROPY = [
    ("2026-11-22T13:24:24Z", (7000.0, 0.0, 0.0), (6999.849239, -42.096733, -18.398200)),
    ("2026-11-22T13:24:24Z", (0.0, 0.0, 7000.0), (18.399676, 0.190256, 6999.975815)),
    ("2026-11-22T13:24:24Z", (42164.0, 0.0, 0.0), (42163.091903, -253.566662, -110.820241)),
    ("2000-06-28T00:50:19.733Z", (-3754.25, 7876.35, 4719.22), (-3753.307786, 7876.658089, 4719.455244)),
    ("2035-07-01T12:00:00Z", (0.0, 7000.0, 0.0), (55.569306, 6999.779426, 0.215850)),
]
PASS = dict(lat=54.59, lon=17.17, height=100.0, mid="2026-11-22T16:54:24Z")   # the drawn pass (scripts/find_pass.py)


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}", flush=True)
    if not cond:
        FAIL.append(label)
    return cond


def iss():
    return orbits.read_tle(ISS_TLE)[0][0]


# ---------------------------------------------------------------- the vendored code
def test_the_vendored_files():
    """The vendored sgp4's files, by their SHA-256 (line endings read as LF, so that a Windows checkout passes); no line
    imports a top-level `sgp4`; the pure-Python Satrec is the one used (no C++ extension), and importing it leaves no
    `sgp4` module behind for anything else to find."""
    print("\nsatellites: the vendored sgp4")
    for name, want in VENDOR_SHA256.items():
        got = hashlib.sha256((VENDOR / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        check(got == want, f"{name}: SHA-256 as vendored (line endings as LF)", got[:16])
    bad = [f"{p.name}:{k + 1}" for p in VENDOR.glob("*.py") for k, ln in enumerate(p.read_text().splitlines())
           if ln.strip().startswith(("from sgp4", "import sgp4"))]
    check(not bad, "no line imports a top-level sgp4", str(bad))
    from mcdonald._vendor.sgp4 import api
    check(api.accelerated is False and api.Satrec.__module__.endswith("_vendor.sgp4.model"),
          "the pure-Python Satrec, no extension", api.Satrec.__module__)
    check("sgp4" not in sys.modules or not sys.modules["sgp4"].__file__.startswith(str(VENDOR)),
          "no top-level sgp4 module made from the copy")


def test_sgp4_against_the_verification_set():
    """Every case of SGP4-VER.TLE, regenerated line by line as the C++ reference program prints it (`testcpp.cpp`'s
    formats) and compared with tcppver.out: the time, position and velocity within 2e-7 (sgp4's own test), the
    elements printed after them as text; the cases that stop say why with the reference's error codes."""
    print("\nsatellites: SGP4 against Vallado et al. (2006)'s verification set")
    from mcdonald._vendor.sgp4.api import Satrec
    from mcdonald._vendor.sgp4.earth_gravity import wgs72
    from mcdonald._vendor.sgp4.ext import invjday, rv2coe
    ref = (VENDOR / "tcppver.out").read_bytes().replace(b"\r", b"").decode("ascii").splitlines()
    tle = (VENDOR / "SGP4-VER.TLE").read_bytes().decode("ascii").splitlines()
    rad = 180.0 / math.pi
    errors, lines, cases, k = [], [], [], 0

    def short(ts, r, v):
        return " %16.8f %16.8f %16.8f %16.8f %12.9f %12.9f %12.9f" % (ts, r[0], r[1], r[2], v[0], v[1], v[2])

    def long_(s, ts, r, v):
        jd = s.jdsatepoch + s.jdsatepochF + ts / 1440.0
        y, mo, d, h, mi, sec = invjday(jd)
        p, a, ecc, incl, node, argp, nu, m, _, _, _ = rv2coe(r, v, wgs72.mu)
        return short(ts, r, v) + (" %14.6f %8.6f %10.5f %10.5f %10.5f %10.5f %10.5f %5i%3i%3i %2i:%2i:%9.6f" % (
            a, ecc, incl * rad, node * rad, argp * rad, nu * rad, m * rad, y, mo, d, h, mi, sec))
    it = iter(tle)
    for l1 in it:
        if not l1.startswith("1"):
            continue
        l2 = next(it)
        s = Satrec.twoline2rv(l1, l2)
        out = [f"{s.satnum} xx"]
        e, r, v = s.sgp4_tsince(0.0)
        if math.isnan(r[0]):
            errors.append(e)
            out.append(None)
        else:
            out.append(short(0.0, r, v))
            t0, t1, step = (float(x) for x in l2[69:].split())
            ts = t0
            stopped = False
            while ts <= t1:
                if not (ts == t0 == 0.0):
                    e, r, v = s.sgp4_tsince(ts)
                    if e:
                        errors.append(e)
                        stopped = True
                        break
                    out.append(long_(s, ts, r, v))
                ts += step
            if not stopped and ts - t1 < step - 1e-6:
                e, r, v = s.sgp4_tsince(t1)
                if e:
                    errors.append(e)
                else:
                    out.append(long_(s, t1, r, v))
        cases.append((s.satnum, len(lines), len(out)))
        lines += out
    if not check(len(lines) == len(ref) == 700, "700 lines, as the reference", f"{len(lines)} against {len(ref)}"):
        return
    prev = None
    bad = {}
    for i, (got, want) in enumerate(zip(lines, ref)):
        if got is None:
            got = "       0.00000000" + prev[17:107]
        if "xx" in got:
            ok = got == want
        else:
            a, b = got.split(), want.split()
            ok = (len(a) >= 7 and len(a) == len(b) and all(abs(float(x) - float(y)) < 2e-7 for x, y in zip(a[:7], b[:7]))
                  and a[7:] == b[7:])
            prev = got
        if not ok:
            bad[i] = (got, want)
    for num, at, n in cases:
        miss = [i for i in range(at, at + n) if i in bad]
        check(not miss, f"case {num}: {n - 1} lines within 2e-7 km and km/s, the elements as printed",
              "" if not miss else f"line {miss[0] + 1}: {bad[miss[0]][0][:60]} | {bad[miss[0]][1][:60]}")
    check(errors == [1, 1, 6, 6, 4, 3, 6], "the seven cases that must stop, with the reference's error codes", str(errors))


# ---------------------------------------------------------------- frames, and the ISS against Horizons
def test_teme_to_j2000_against_astropy():
    """`teme_to_eqj` against astropy's TEME -> GCRS at three epochs (2000, 2026 and 2035): within half an arcsecond
    (they agree to 0.11; GCRS is J2000's axes to 0.02 arcsecond, and the two use different nutation series)."""
    print("\nsatellites: TEME to J2000 against astropy (ERFA)")
    for when, v, g in ASTROPY:
        m = np.array(v) @ orbits.teme_to_eqj(sky.parse_time(when))
        ang = math.degrees(math.acos(min(1.0, float(m @ g) / np.linalg.norm(m) / np.linalg.norm(g)))) * 3600
        check(ang < 0.5 and abs(np.linalg.norm(m) - np.linalg.norm(v)) < 1e-6, f"{when}, {v}: within 0.5 arcsecond",
              f"{ang:.3f}\"")


def test_the_iss_against_horizons():
    """One element set of the ISS (CelesTrak, epoch 2026-11-22 13:24:24 UTC) by SGP4, turned to J2000 and seen from
    four places through `sky.satellites`, against JPL Horizons' own trajectory: the geocentric place within 1 km, and
    the place seen from the ground within 1 km at its range (0.29 to 0.37 km and 0.02 to 0.04 degrees when stored; an
    element set is good to about a kilometer near its epoch), its range within 1 km, its bearing and height alike."""
    print("\nsatellites: the ISS against JPL Horizons")
    sets = [iss()]
    src = orbits.source(sets)
    for tag, (lat, lon, hm, when, ra, dec, az, el, rng, xyz) in HORIZONS.items():
        t = sky.parse_time(when)
        b = sky.satellites(t, ae.Observer(lat, lon, hm), src)[0]
        R, _ = orbits.eqj_states(sets, t, [0.0])
        geo = float(np.linalg.norm(R[0, 0] - np.array(xyz)))
        a = sky.unit(np.array([ra]), np.array([dec]))[0]
        m = sky.unit(np.array([b["ra_j2000_deg"]]), np.array([b["dec_j2000_deg"]]))[0]
        sep = math.acos(min(1.0, float(a @ m)))
        rk = rng * ae.KM_PER_AU
        hs = math.acos(min(1.0, float(sky.hor_vector(az, el, False) @ sky.hor_vector(b["az_deg"], b["alt_geometric_deg"], False))))
        check(geo < 1.0 and sep * rk < 1.0 and hs * rk < 1.0 and abs(b["range_km"] - rk) < 1.0,
              f"{tag}, {when[11:16]} UTC: within 1 km of Horizons",
              f"geocentric {geo:.3f} km; seen {math.degrees(sep) * 3600:.0f}\" ({sep * rk:.3f} km at {rk:.0f} km); "
              f"bearing and height {hs * rk:.3f} km; range {b['range_km'] - rk:+.3f} km")


# ---------------------------------------------------------------- reading elements
def test_reading_elements():
    """TLE with a name line, with '0 NAME' and with none; OMM JSON with numbers (CelesTrak) and with strings
    (Space-Track): one orbit, the same places to a millimeter; a broken line refused and counted; of several sets of
    one object the one nearest the time; objects with no set within 30 days left out and counted; a file of either
    kind; a file that is neither refused."""
    print("\nsatellites: reading element sets")
    l0, l1, l2 = ISS_TLE.splitlines()
    a, _ = orbits.read_tle(ISS_TLE)
    b, _ = orbits.read_tle(f"0 {l0}\n{l1}\n{l2}\n")
    c, _ = orbits.read_tle(f"{l1}\n{l2}")
    d, bad = orbits.read_tle(f"{l0}\n{l1}\n{l2[:30]}X{l2[31:]}\n")
    check(a[0].name == b[0].name == "ISS (ZARYA)" and c[0].name == "NORAD 25544" and a[0].norad == 25544,
          "TLE: the name from a name line or '0 NAME', the number where there is none", f"{a[0].name}, {c[0].name}")
    check(not d and bad == 1, "a broken line: refused and counted", str(bad))
    omm, _ = orbits.read_omm([ISS_OMM])
    strs, _ = orbits.read_omm([{k: str(v) for k, v in ISS_OMM.items()}])
    t = sky.parse_time("2026-11-22T16:54:24Z")
    R = [orbits.eqj_states(s, t, [0.0, 600.0])[0] for s in (a, omm, strs)]
    d1, d2 = float(np.abs(R[0] - R[1]).max()), float(np.abs(R[1] - R[2]).max())
    check(d1 < 1e-3 and d2 == 0.0, "OMM with numbers or strings: the TLE's orbit, to a millimeter",
          f"{d1 * 1e6:.1f} mm, {d2:.1e}")
    old = dict(ISS_OMM, EPOCH="2026-11-20T13:24:24.462999", ELEMENT_SET_NO=998)
    new = dict(ISS_OMM, EPOCH="2026-11-23T01:00:00.000000", ELEMENT_SET_NO=997)
    gone = dict(ISS_OMM, NORAD_CAT_ID=11111, OBJECT_NAME="OLD", EPOCH="2026-09-01T00:00:00.000000")
    sets, _ = orbits.read_omm([old, ISS_OMM, new, gone])
    near = {e.norad: e for e in orbits.nearest(sets, t)}
    check(near[25544].sat.jdsatepochF == omm[0].sat.jdsatepochF and abs(near[25544].days_from(t) - 0.1458) < 1e-3,
          "of three sets of one object, the one nearest the time", f"{near[25544].epoch_said()}, "
          f"{near[25544].days_from(t):+.4f} days")
    use, left = orbits.usable(sets, t)
    check([e.norad for e in use] == [25544] and left == 1, "an object whose nearest set is 82 days off: left out, counted")
    with tempfile.TemporaryDirectory() as td:
        f1, f2, f3 = Path(td) / "a.tle", Path(td) / "a.json", Path(td) / "a.txt"
        f1.write_text(ISS_TLE)
        f2.write_text(json.dumps([ISS_OMM]))
        f3.write_text("nothing here\n")
        g1, g2 = orbits.read_file(f1)[0], orbits.read_file(f2)[0]
        check(g1[0].norad == g2[0].norad == 25544, "a TLE file and an OMM JSON file")
        try:
            orbits.read_file(f3)
            check(False, "a file with no elements: refused")
        except orbits.Refused as e:
            check("no orbital elements" in str(e), "a file with no elements: refused, and says so", str(e)[-60:])
        src, why = sky.tle_source(f1)
        b2 = sky.satellites(t, ae.Observer(PASS["lat"], PASS["lon"], PASS["height"]), src)
        check(why is None and b2 and b2[0]["body"] == "ISS (ZARYA) (25544)" and b2[0]["lit"] and b2[0]["alt_deg"] > 45,
              "the --tle hook: a source of the sky, the ISS 49 degrees up and lit", str(b2 and (b2[0]["body"], round(b2[0]["alt_deg"], 1))))
        src, why = sky.tle_source(Path(td) / "missing.tle")
        check(src is None and "cannot be read" in why, "a missing file: no source, and why", why[-50:])


def test_how_well_the_time_and_place_are_known():
    """Unless the person says, the time is known to a second where it gives seconds and to a minute where it gives
    minutes only (an offset such as +02:00 not read as a clock); the place to half a unit of the last digit written of
    its latitude or longitude (a longitude's shrunk by the cosine of the latitude), and never better than 10 m."""
    print("\nsatellites: how well the time and the place are known, as written")
    for text, want in (("2026-11-22T16:54:22Z", 1.0), ("2026-11-22T16:54Z", 60.0), ("2026-11-22 16:54:22+02:00", 1.0),
                       ("2026-11-22T16:54+02:00", 60.0)):
        got = orbits.time_error_of(text)
        check(got == want, f"{text}: {want:g} s", f"{got:g}")
    for text, want in (("54.59,17.17", 0.5 * 0.01 * 111.2), ("54.5912,17.1734,100", 0.01), ("54,17", 55.6),
                       ("0.5,17.123", 0.5 * 0.1 * 111.2)):
        got = orbits.place_error_of(text)
        check(abs(got - want) < 1e-3 * max(1, want), f"{text}: {want:.3g} km", f"{got:.4g}")


# ---------------------------------------------------------------- the clients, on recorded answers
class Answer(io.BytesIO):
    def __init__(self, body, status=200):
        super().__init__(body)
        self.status = status


class Recorded:
    """Stands in for urllib's opener: answers in turn, and keeps every request (its URL and the form it sent)."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def open(self, req, timeout=None):
        self.asked.append((req.full_url, req.data))
        a = self.answers.pop(0) if self.answers else b""      # a logout after the answers given
        if isinstance(a, Exception):
            raise a
        body, status = a if isinstance(a, tuple) else (a, 200)
        if status >= 400:
            raise urllib.error.HTTPError(req.full_url, status, "refused", {}, io.BytesIO(body))
        return Answer(body, status)


def test_celestrak_client():
    """CelesTrak on recorded answers (two groups, OMM JSON as its GP service writes them): fetched once, kept in the
    storage folder by date; asked again the same day, nothing is fetched; the next day within two hours of the last
    fetch, nothing either; a refusal of the network or an answer that is not a list says why."""
    print("\nsatellites: CelesTrak, on recorded answers")
    vis = dict(ISS_OMM, NORAD_CAT_ID=22285, OBJECT_NAME="SL-16 R/B", OBJECT_ID="1992-093B", MEAN_MOTION=14.33)
    a1, a2 = json.dumps([ISS_OMM]).encode(), json.dumps([vis, ISS_OMM]).encode()
    now = dt.datetime(2026, 11, 22, 23, 0, tzinfo=dt.timezone.utc)
    with tempfile.TemporaryDirectory() as td:
        rec = Recorded(a1, a2)
        sets, said = orbits.celestrak(now=now, folder=td, opener=rec)
        check(len(rec.asked) == 2 and "GROUP=active" in rec.asked[0][0] and "FORMAT=json" in rec.asked[0][0]
              and "GROUP=visual" in rec.asked[1][0], "two groups asked, as OMM JSON", str([u for u, _ in rec.asked]))
        check(sorted(e.norad for e in sets) == [22285, 25544] and "fetched now" in said,
              "their objects read once each (the ISS in both)", said)
        files = sorted(p.name for p in Path(td).iterdir())
        check(files == ["active_2026-11-22.json", "visual_2026-11-22.json"]
              and all((Path(td) / f).stat().st_mode & 0o077 == 0 for f in files) if os.name == "posix" else True,
              "kept by date in the folder, readable by the owner alone", str(files))
        rec2 = Recorded()
        sets2, said2 = orbits.celestrak(now=now, folder=td, opener=rec2)
        check(not rec2.asked and len(sets2) == 2 and "kept" in said2, "the same day: nothing fetched", said2)
        for f in Path(td).iterdir():
            os.utime(f, (now.timestamp() - 1800, now.timestamp() - 1800))
        sets3, _ = orbits.celestrak(now=now + dt.timedelta(hours=1, minutes=10), folder=td, opener=rec2)
        check(not rec2.asked and len(sets3) == 2, "the next day, within two hours of the last fetch: nothing fetched")
    for bad, words in ((urllib.error.URLError("no route"), "could not reach CelesTrak"),
                       (b'{"error": "x"}', "not a list"), (b"<html>busy</html>", "not the element sets")):
        with tempfile.TemporaryDirectory() as td:
            try:
                orbits.celestrak(now=now, folder=td, opener=Recorded(bad))
                check(False, f"{words}: refused")
            except orbits.Refused as e:
                check(words in str(e) and not list(Path(td).glob("*.json")), f"{words}: refused, nothing kept",
                      str(e)[:90])


GP_HISTORY = [  # Space-Track's gp_history JSON as its documentation lists the fields (strings), written by hand
    {"NORAD_CAT_ID": "25544", "OBJECT_NAME": "ISS (ZARYA)", "OBJECT_ID": "1998-067A", "OBJECT_TYPE": "PAYLOAD",
     "EPOCH": "2026-11-22T13:24:24.463008", "MEAN_MOTION": "15.49552037", "ECCENTRICITY": "0.00074050",
     "INCLINATION": "51.6321", "RA_OF_ASC_NODE": "236.3579", "ARG_OF_PERICENTER": "53.9088", "MEAN_ANOMALY": "306.2585",
     "EPHEMERIS_TYPE": "0", "CLASSIFICATION_TYPE": "U", "ELEMENT_SET_NO": "999", "REV_AT_EPOCH": "59630",
     "BSTAR": "0.00016808000000", "MEAN_MOTION_DOT": "0.00009004", "MEAN_MOTION_DDOT": "0.0000000000000"},
    {"NORAD_CAT_ID": "25544", "OBJECT_NAME": "ISS (ZARYA)", "OBJECT_ID": "1998-067A", "OBJECT_TYPE": "PAYLOAD",
     "EPOCH": "2026-11-21T20:01:02.000000", "MEAN_MOTION": "15.49540000", "ECCENTRICITY": "0.00074000",
     "INCLINATION": "51.6322", "RA_OF_ASC_NODE": "240.0000", "ARG_OF_PERICENTER": "52.0000", "MEAN_ANOMALY": "100.0000",
     "EPHEMERIS_TYPE": "0", "CLASSIFICATION_TYPE": "U", "ELEMENT_SET_NO": "998", "REV_AT_EPOCH": "59619",
     "BSTAR": "0.00016000000000", "MEAN_MOTION_DOT": "0.00009000", "MEAN_MOTION_DDOT": "0.0000000000000"},
]
FAKE_PASSWORD = "not-a-real-password-7731"


def _login(td, mode=0o600, body="[spacetrack]\nidentity = someone@example.org\npassword = " + FAKE_PASSWORD + "\n"):
    p = Path(td) / "login.ini"
    p.write_text(body)
    os.chmod(p, mode)
    return p


def test_spacetrack_client():
    """Space-Track on recorded answers and made-up login files in a temporary folder (the real file is never read):
    no file, a file others can read, a file without its password: each refused with the way to make it, and nothing
    asked; a good file: one login (the identity and password sent as a form, to the login address), one query for every
    object's sets with epochs from 3 days before the clip to the end of the day after it (whole days), a logout; the
    sets kept and read; a second clip in that window asks nothing; a login refused, a rate limit and an answer that is not
    element sets: refused, nothing kept. No message holds the password."""
    print("\nsatellites: Space-Track, on recorded answers")
    t = sky.parse_time("2026-11-22T16:54:24Z")
    seen = []

    def refused(fn, words, label):
        try:
            fn()
            return check(False, label)
        except orbits.Refused as e:
            seen.append(str(e))
            return check(words in str(e) and FAKE_PASSWORD not in str(e), label, str(e)[:110])
    with tempfile.TemporaryDirectory() as td:
        rec = Recorded()
        refused(lambda: orbits.spacetrack(t, folder=td, opener=rec, login_file=Path(td) / "none.ini"), "make the file",
                "no login file: refused, saying how to make it")
        if os.name == "posix":
            refused(lambda: orbits.spacetrack(t, folder=td, opener=rec, login_file=_login(td, 0o644)), "chmod 600",
                    "a login file others can read: refused, saying chmod 600")
        else:
            print("  SKIP  a login file others can read: this system has no file modes")
        refused(lambda: orbits.spacetrack(t, folder=td, opener=rec,
                                          login_file=_login(td, 0o600, "[spacetrack]\nidentity = someone\n")),
                "lacks its identity or its password", "a login file without its password: refused")
        check(not rec.asked, "nothing was asked of Space-Track for any of them")
        good = _login(td)
        rec = Recorded(b'""', json.dumps(GP_HISTORY).encode(), b"")
        sets, said = orbits.spacetrack(t, folder=td, opener=rec, login_file=good)
        (u1, f1), (u2, f2), (u3, _) = rec.asked
        check(u1.endswith("/ajaxauth/login") and b"identity=someone%40example.org" in f1
              and f"password={FAKE_PASSWORD}".encode() in f1, "one login: the identity and password sent as a form")
        check("/class/gp_history/EPOCH/2026-11-19--2026-11-24/" in u2 and u2.endswith("/format/json") and f2 is None
              and "NORAD_CAT_ID" in u2 and u3.endswith("/ajaxauth/logout"),
              "one query: every object's sets with epochs from 2026-11-19 to 2026-11-24, then a logout", u2[37:110])
        kept = list(Path(td).glob("gp_history_*.json"))
        check(len(sets) == 2 and len(kept) == 1 and kept[0].name == "gp_history_2026-11-19_2026-11-24.json"
              and (kept[0].stat().st_mode & 0o077 == 0 if os.name == "posix" else True),
              "two sets read, kept in the folder for the owner alone", said)
        rec2 = Recorded()
        sets2, _ = orbits.spacetrack(sky.parse_time("2026-11-22T22:00:00Z"), folder=td, opener=rec2, login_file=good)
        check(not rec2.asked and len(sets2) == 2, "a second clip whose window the kept sets cover: nothing asked")
    for answers, words, label in (
            ([b'{"Login":"Failed"}'], "refused the login", "a login refused"),
            ([(b"", 401)], "refused the login", "a login answered 401"),
            ([b'""', (b'{"error":"You\'ve violated your query rate limit."}', 500)], "rate limit", "a rate limit"),
            ([(b"Too Many Requests", 429)], "rate limit", "a rate limit at the login (429)"),
            ([b'""', b"<html>maintenance</html>", b""], "not the element sets", "an answer that is not JSON"),
            ([b'""', b'[{"foo": 1}]', b""], "not a list of element sets", "JSON that is not element sets")):
        with tempfile.TemporaryDirectory() as td:
            ok = refused(lambda: orbits.spacetrack(t, folder=td, opener=Recorded(*answers), login_file=_login(td)), words,
                         f"{label}: refused")
            if ok:
                check(not list(Path(td).glob("gp_history_*")), f"  {label}: nothing kept")
    check(all(FAKE_PASSWORD not in s for s in seen), "no message held the password", f"{len(seen)} messages")
    with tempfile.TemporaryDirectory() as td:
        os.environ[orbits.SPACETRACK_ENV] = str(Path(td) / "elsewhere.ini")
        try:
            check(orbits.credentials_path() == Path(td) / "elsewhere.ini",
                  f"${orbits.SPACETRACK_ENV} names another login file")
        finally:
            del os.environ[orbits.SPACETRACK_ENV]


# ---------------------------------------------------------------- the match: a drawn known answer
def drawn_population(n, t, seed=5):
    """n orbits drawn like the catalogue's near the Earth (heights 350 to 1,200 km, nearly round, inclinations as
    launches give them), their epoch t: element sets made by sgp4init, numbered from 300,000."""
    from mcdonald._vendor.sgp4.api import Satrec, WGS72
    rng = np.random.default_rng(seed)
    mu, re = 398600.8, 6378.135
    epoch = t.ut + 2451545.0 - 2433281.5
    out = []
    for k in range(n):
        h = rng.uniform(350.0, 1200.0)
        inc = rng.choice([53.0, 97.6, 70.0, rng.uniform(0.0, 100.0)], p=[0.45, 0.2, 0.1, 0.25])
        a = re + h
        no = math.sqrt(mu / a ** 3) * 60.0
        s = Satrec()
        s.sgp4init(WGS72, "i", 300000 + k, epoch, 0.0, 0.0, 0.0, rng.uniform(0, 0.002), rng.uniform(0, 2 * math.pi),
                   math.radians(inc), rng.uniform(0, 2 * math.pi), no, rng.uniform(0, 2 * math.pi))
        out.append(orbits.ElementSet(300000 + k, f"DRAWN {k}", s))
    return out


def pose_and_render():
    from test_sky import pose_for, render
    return pose_for, render


def iss_path(t0, place, n, fps):
    """The ISS's direction from the place at each frame's time (frame k + 1 at k / fps from t0), moved into the frame of
    the catalogue (the stars as drawn are the catalogue's, so the annual aberration is taken back off)."""
    sets = [iss()]
    out = []
    for k in range(n):
        t = t0.AddDays(k / fps / 86400.0)
        R, V = orbits.eqj_states(sets, t, [0.0])
        o, ov, _ = orbits.observer(t, place)
        u, _, _ = orbits.topocentric(R[0, 0], V[0, 0], o, ov)
        s = ae.BaryState(ae.Body.Earth, t)
        v = u - np.array([s.vx, s.vy, s.vz]) / ae.C_AUDAY
        out.append(v / np.linalg.norm(v))
    return np.array(out)


def turned_path(path, fps, turn_deg=0.0, rate_times=1.0):
    """The path's own place at its middle frame, moving from there on a great circle at rate_times its rate, its
    direction turned turn_deg."""
    from mcdonald.platesolve import path_rate
    n = len(path)
    ts = np.arange(n) / fps
    pr = path_rate(ts, path)
    mid = n // 2
    a = path[mid]
    e = np.cross([0.0, 0.0, 1.0], a)
    e /= np.linalg.norm(e)
    nn = np.cross(a, e)
    h = math.radians(pr["heading_deg"] + turn_deg)
    d = math.cos(h) * nn + math.sin(h) * e
    th = np.radians(pr["rate_deg_s"] * rate_times * (ts - ts[mid]))
    return np.cos(th)[:, None] * a + np.sin(th)[:, None] * d


def drawn_clip(path, fps, W=640, H=360, fov=40.0, vlim=5.0, seed=21):
    """A still camera pointed at the path's middle, the stars of the shipped catalogue drawn, and the mover drawn at
    each frame's place on the path: (clip, the mover's picture place per frame)."""
    from test_stars import Frames
    pose_for, render = pose_and_render()
    ra, dec = sky.radec(path[len(path) // 2])
    pose = pose_for(float(ra) + 3.0, float(dec) - 2.0, 15.0, fov, W, H)
    frames, truth = {}, {}
    for k, m in enumerate(path):
        z, _ = pose.pixel(m[None])
        g, _ = render(pose, vlim, seed=seed + k, extra=[(z[0].real, z[0].imag, 220.0)])
        frames[k + 1] = g
        truth[k + 1] = (float(z[0].real), float(z[0].imag))
    return Frames(frames, fps), truth


def plate_of(clip, truth, td, name):
    """`stars` with its plate solve on the drawn clip, the mover given at frame 10; the JSON `stars --json` prints,
    written to a file. (path, plate)."""
    x, y = truth[10]
    f = stars.measure(clip, at=(x, y, 10), plate=True)
    p = Path(td) / f"{name}.json"
    from mcdonald.report import plain
    p.write_text(json.dumps({"command": "stars", "results": f.fields}, default=plain))
    return p, f.fields.get("plate") or {}


MATCH_KNOWN = {}


def test_the_match_on_a_drawn_pass():
    """The ISS (its real element set) drawn crossing a star field of the shipped catalogue as seen from northern Poland
    (54.59 N, 17.17 E) from 16:54:22 UTC on 2026-11-22, 4 seconds at 25 frames a second, a still camera 40 degrees across;
    the catalogue searched is the ISS and 3,000 drawn orbits. `stars` identifies the stars and measures the mover's path
    on the sky; the match, the time given to the second (1 s either way) and the place to 10 m, names the ISS, its
    place, rate and direction each within three of its errors, with a chance under 1 in 1,000 from 20,000 random tracks
    and none of the object's own path at 20 other times; lit by the Sun. Then: the mover's direction turned 90 degrees,
    its rate doubled, the time given 10 seconds off with 2 allowed, the place 1,000 km north: no match, each with its
    false-match rate. Every chance is printed."""
    print("\nsatellites: the match, on a drawn pass of the ISS")
    fps, n = 25.0, 100
    place = ae.Observer(PASS["lat"], PASS["lon"], PASS["height"])
    t0 = sky.parse_time("2026-11-22T16:54:22Z")
    path = iss_path(t0, place, n, fps)
    sets = [iss()] + drawn_population(3000, t0)
    with tempfile.TemporaryDirectory() as td:
        clip, truth = drawn_clip(path, fps)
        pj, p = plate_of(clip, truth, td, "true")
        if not check(p.get("solved") and (p.get("object") or {}).get("rate_deg_s"), "the drawn field's stars identified, "
                     "and the mover's path measured on the sky", str(p.get("why") or "")):
            return
        tr = orbits.track_from(pj)
        from mcdonald.platesolve import path_rate
        want = path_rate(np.arange(n) / fps, path)
        check(abs(tr["rate_deg_s"] / want["rate_deg_s"] - 1) < 0.01, "the measured rate as drawn, within 1 %",
              f"{tr['rate_deg_s']:.4f} +- {tr['s_rate_deg_s']:.4f} against {want['rate_deg_s']:.4f} deg/s")
        t_start = time.perf_counter()
        m = orbits.match(tr, t0, place, sets, time_error_s=1.0, place_error_km=0.01)
        secs = time.perf_counter() - t_start
        MATCH_KNOWN.update(plate=pj.read_text(), track=tr, m=m)
        b = m["best"] or {}
        x = b.get("exact") or {}
        c = m["chance"]
        check(m["verdict"] == "MATCH" and b.get("norad") == 25544, "it names the ISS (25544)",
              f"{m['verdict']}: {b.get('name')}; {len(m['candidates'])} candidates")
        check(x.get("matches") and max(abs(x["z_pos"]), abs(x["z_rate"]), abs(x["z_head"])) <= 3,
              "SGP4 itself: place, rate and direction each within three of its errors",
              f"{x.get('sep_deg', 0):.4f} deg, {x.get('rate_deg_s', 0):.4f} deg/s, {x.get('heading_deg', 0):.1f} deg; "
              f"misses over errors {x.get('z_pos', 0):.2f}, {x.get('z_rate', 0):+.2f}, {x.get('z_head', 0):+.2f}")
        check(abs(x.get("offset_s", 99)) < 1.0, "at the time given, within the second allowed", f"{x.get('offset_s')}")
        check(c["share"] < 1e-3 and m["chance_shifted"]["hits"] == 0,
              "so good a match by chance: under 1 in 1,000 random tracks, and at none of 20 other times",
              f"{c['hits']} of {c['trials']:,} (any match {c['any_match']}); other times {m['chance_shifted']['hits']} "
              f"of {m['chance_shifted']['trials']}; {secs:.1f} s")
        check(x.get("lit") is True, "lit by the Sun", f"{x.get('height_km', 0):.0f} km up")
        words = sky.said_result(dict(match=m, sun=sky.body("Sun", t0, place), moon=sky.body("Moon", t0, place),
                                     planets=[], twilight="night")).get("satellites", "")
        check("matches the satellite ISS (ZARYA) (catalog number 25544)" in words and "random paths" in words
              and "lit by the Sun" in words, "the report's words name it, with the chance", words[:150])
        # the same field, made wrong four ways
        for label, kw, tt, pl, W in (
                ("the mover's direction turned 90 degrees", dict(turn_deg=90.0), t0, place, 1.0),
                ("its rate doubled", dict(rate_times=2.0), t0, place, 1.0),
                ("the time given 10 seconds late, 2 allowed", None, t0.AddDays(10.0 / 86400), place, 2.0),
                ("the place 1,000 km north", None, t0, ae.Observer(PASS["lat"] + 1000 / 111.2, PASS["lon"],
                                                                     PASS["height"]), 1.0)):
            if kw is not None:
                clip2, truth2 = drawn_clip(turned_path(path, fps, **kw), fps)
                pj2, p2 = plate_of(clip2, truth2, td, label[:12].replace(" ", "_"))
                if not check(p2.get("solved"), f"{label}: the field identified"):
                    continue
                tr2 = orbits.track_from(pj2)
            else:
                tr2 = tr
            m2 = orbits.match(tr2, tt, pl, sets, time_error_s=W, place_error_km=0.01, shifts=4)
            c2 = m2["chance"]
            near = m2["candidates"][0] if m2["candidates"] else {}
            check(m2["verdict"] == "NO MATCH", f"{label}: no match",
                  f"{m2['verdict']}; a random track matches {c2['any_match']} times in {c2['trials']:,}; nearest at its "
                  f"rate: {near.get('name')} {near.get('sep_deg', float('nan')):.3f} deg")
        words = orbits.said_result(m2)
        check(words.startswith("No cataloged satellite matches") and "random path" in words,
              "the words for no match: what the search covered, and its false-match rate", words[:140])


def test_the_null_and_the_window():
    """The chance grows with the stretch of time searched (the look-elsewhere effect). A track measured more roughly
    than clip E's (its place to 0.2 degree, its rate to 0.01 degree a second, its direction to 2 degrees), crossing at
    0.6 degrees a second, against the ISS and 3,000 drawn orbits: the share of 5,000 random tracks that find some match,
    over 1 second, 1 minute and 10 minutes either side of the time, rises with the stretch searched."""
    print("\nsatellites: the null, and the stretch of time searched")
    place = ae.Observer(PASS["lat"], PASS["lon"], PASS["height"])
    t0 = sky.parse_time("2026-11-22T16:54:22Z")
    sets = [iss()] + drawn_population(3000, t0)
    tr = dict(ra_deg=332.0, dec_deg=13.6, t_mid_s=2.0, t_first_s=0.0, t_last_s=4.0, rate_deg_s=0.6, heading_deg=90.0,
              s_pos_deg=0.2, s_rate_deg_s=0.01, s_head_deg=2.0, frames=100, miss_px=2.7, k_px_per_deg=27.5)
    got = []
    for W in (1.0, 60.0, 600.0):
        m = orbits.match(tr, t0, place, sets, time_error_s=W, place_error_km=0.01, n_null=5000, shifts=0)
        got.append((W, m["chance"]["any_share"], m["seconds"]))
    print("    " + "; ".join(f"{W:g} s: {a:.4f} of random tracks find a match ({s:.1f} s)" for W, a, s in got))
    check(got[0][1] <= got[1][1] <= got[2][1] and got[2][1] > got[0][1], "the false-match rate rises with the stretch",
          ", ".join(f"{a:.4f}" for _, a, _ in got))


# ---------------------------------------------------------------- the command
def _run(*args, env=None):
    e = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent.parent / "src"), **(env or {}))
    p = subprocess.run([sys.executable, "-m", "mcdonald.cli", "sky", *args, "--json"], capture_output=True, env=e,
                       encoding="utf-8", errors="replace")
    try:
        return p.returncode, json.loads(p.stdout), p.stderr
    except ValueError:
        return p.returncode, None, p.stderr


def test_the_command():
    """`mcdonald sky --plate STARS_JSON --elements FILE --time --place`: the ISS matched from the command (exit 0, one
    JSON object, the words); a plate with no solve, no elements, or a Space-Track login that is not there: NO POWER
    (exit 5), saying why, with no traceback."""
    print("\nsatellites: the command")
    from mcdonald.clip import EXIT_NOTHING
    if not MATCH_KNOWN:
        check(False, "needs the drawn pass's plate (test_the_match_on_a_drawn_pass)")
        return
    when, where = "2026-11-22T16:54:22Z", f"{PASS['lat']:.4f},{PASS['lon']:.4f},{PASS['height']:g}"
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "iss.tle"
        f.write_text(ISS_TLE + "\n")
        plate = Path(td) / "stars.json"
        plate.write_text(MATCH_KNOWN["plate"])
        rc, d, err = _run("--plate", str(plate), "--elements", str(f), "--time", when, "--place", where)
        m = (d or {}).get("results", {}).get("match") or {}
        check(rc == 0 and m.get("verdict") == "MATCH" and m["best"]["norad"] == 25544
              and "matches the satellite ISS" in " ".join(d["results"].get("said") or []),
              "the command names the ISS, exit 0", f"exit {rc}; {m.get('verdict')}; {err[-200:]}")
        check(m.get("time_error_s") == 1.0 and m.get("place_error_km") == 0.01,
              "the time known to the second and the place to its digits (four: 6 m, so the 10-m floor), unless said",
              f"{m.get('time_error_s')} s, {m.get('place_error_km')} km")
        bad = Path(td) / "unsolved.json"
        bad.write_text(json.dumps({"results": {"plate": {"solved": False}}}))
        rc, d, err = _run("--plate", str(bad), "--elements", str(f), "--time", when, "--place", where)
        check(rc == EXIT_NOTHING and d and d["results"]["match"]["verdict"] == "NO POWER"
              and "were not identified" in d["error"] and "Traceback" not in err,
              "a plate with no solve: NO POWER, exit 5, and why", (d or {}).get("error", err[-100:]))
        rc, d, err = _run("--plate", str(plate), "--time", when, "--place", where)
        check(rc == EXIT_NOTHING and d and "no orbital elements" in d["error"] and any("--elements" in n for n in d["needs"]),
              "no elements: NO POWER, exit 5, and what would give them", (d or {}).get("error", err[-100:]))
        rc, d, err = _run("--plate", str(plate), "--elements", "spacetrack", "--time", when, "--place", where,
                          env={orbits.SPACETRACK_ENV: str(Path(td) / "no-login.ini"), "MCDONALD_HOME": td})
        check(rc == EXIT_NOTHING and d and "no Space-Track login" in d["error"] and "Traceback" not in err,
              "--elements spacetrack with no login file: NO POWER, exit 5, saying how to make it",
              (d or {}).get("error", err[-150:])[:120])


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{len(FAIL)} failed" if FAIL else "\nall passed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
