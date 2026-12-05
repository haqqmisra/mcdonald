"""Does `mcdonald sky` place the Sun, the Moon, the planets and the stars where independent sources do, say the twilight
and the sunlit height right, and does the plate solve name the stars of a drawn field, and refuse where there is none?

- The engine (Astronomy Engine 2.1.19, vendored) against JPL Horizons: the Sun, the Moon, Mars and Jupiter at three
  times and places, their astrometric J2000 places, their apparent places of date and their airless bearing and height,
  within an arcminute (the engine's stated accuracy). The numbers were fetched once from the Horizons API on
  2026-11-22 (DE441, mar099, jup365_merged; the strand's scratch holds the raw replies) and are stored here: the test
  uses no network.
- Two stars (Vega, and Arcturus, the bright star with the largest proper motion) against astropy 7.2 (ERFA, the IAU
  SOFA routines), airless, from the catalogue's own J2000 places and proper motions: within an arcminute.
- The twilight against Horizons' markers through one dusk (5-minute steps), and the boundaries themselves.
- The Earth's shadow on drawn geometries: the height at which a line of sight leaves it, against the closed forms.
- The shipped catalogue: its rows, its checksum, its names.
- The command: NO POWER with no time or place; with them the Sun, the Moon and the planets; a direction at Jupiter
  finds Jupiter, with its chance; an object's rate set beside the body's.
- Satellites, the hook: a drawn source of geocentric places becomes bodies of the sky, lit or in the shadow, found
  near a direction; --tle naming a file that is not there says it cannot be read (SGP4 itself: test_satellites).
- The plate solve (`platesolve.solve`) on drawn fields of the shipped catalogue at a known centre, roll, k and lens,
  with noise and a phone-like spread of light, raw and through x264 at CRF 23, 28 and 33: the centre, roll and k
  recovered within stated errors; random points, mirrored fields and fields with their points moved are refused.
- `stars` with its plate solve on a drawn clip of the real sky from a turning camera, a mover crossing it at a known
  rate in degrees a second: the stars named, k, the mover's rate on the sky; with a time and a place, a planet drawn
  at its place is said to be there.

    python3 tests/test_sky.py        # or: pytest tests/

No video data needed; the codec checks need an ffmpeg with libx264 and say so where there is none.
"""
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald import platesolve, sky, stars  # noqa: E402
from mcdonald._vendor import astronomy as ae  # noqa: E402

FAIL = []
ARCMIN = 60.0
CATALOGUE_SHA256 = "75e8d718ae457e939917ad35c7a6f34972c055ef246d87df0b533903e643bbbc"
ENGINE_SHA256 = "5f3a17c0b14290d084eeb0d29b00b3139cd1703a8d30fa5eb141398a24719261"


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}", flush=True)
    if not cond:
        FAIL.append(label)
    return cond


# JPL Horizons (https://ssd.jpl.nasa.gov/api/horizons.api), observer tables, QUANTITIES 1,2,4, APPARENT=AIRLESS,
# fetched 2026-11-22. Each row: astrometric RA, Dec (ICRF); apparent RA, Dec (of date); azimuth, elevation (airless).
PLACES = {"A": (40.0, -105.0, 1600.0, "2026-11-20T03:00:00Z"), "B": (-33.9, 18.4, 0.0, "2026-03-15T12:00:00Z"),
          "C": (35.7, 139.7, 40.0, "2027-01-05T18:30:00Z")}
HORIZONS = {
    ("A", "Sun"): (235.146352653, -19.582682777, 235.530659599, -19.668722798, 275.629326666, -38.005725290),
    ("A", "Moon"): (357.078132965, 1.168009457, 357.427091197, 1.319626916, 182.754566281, 51.287902062),
    ("A", "Mars"): (150.120700283, 14.351039335, 150.486653040, 14.221023663, 32.320224985, -29.581516795),
    ("A", "Jupiter"): (148.326750861, 13.629921737, 148.692838521, 13.502433701, 34.481806136, -29.472354555),
    ("B", "Sun"): (354.993176450, -2.165465739, 355.325958722, -2.021856077, 331.172133480, 54.717116898),
    ("B", "Moon"): (313.009357417, -19.626141565, 313.381179684, -19.528635671, 270.008362234, 36.834956111),
    ("B", "Mars"): (341.763107980, -8.897321342, 342.102811237, -8.760800924, 306.096281046, 53.091554307),
    ("B", "Jupiter"): (106.052004398, 22.976739545, 106.451573969, 22.937893040, 73.073684674, -16.453930966),
    ("C", "Sun"): (286.076717309, -22.614314692, 286.480081237, -22.574227885, 90.692543998, -40.165031459),
    ("C", "Moon"): (262.160180796, -28.017198800, 262.582811564, -28.038663313, 108.465839776, -23.698490635),
    ("C", "Mars"): (162.763648905, 11.037626096, 163.124555538, 10.891730306, 178.133138745, 65.181174004),
    ("C", "Jupiter"): (148.320571388, 13.833132680, 148.693515890, 13.703308850, 212.563039100, 64.820064728),
}
# astropy 7.2.0 (ERFA): AltAz with pressure 0, from the catalogue's J2000 places and proper motions (the strand's
# scripts/astropy_stars.py): (place, HR) -> (azimuth, altitude)
ASTROPY = {("A", 7001): (296.99309, 30.64237), ("A", 5340): (323.98904, -22.51662), ("B", 7001): (302.93659, -21.88022),
           ("B", 5340): (239.43617, -64.92024), ("C", 7001): (44.07405, 4.42397), ("C", 5340): (95.79440, 41.61001)}
# Horizons' Sun at Boulder (40 N, 105 W, 1.6 km) through the dusk of 2026-11-20: minutes after 23:30 UTC, its marker
# (' ' night, A astronomical, N nautical, C civil twilight; '*' day, which Horizons gives for the visible horizon of a
# site 1.6 km up) and its airless elevation
DUSK = [(0, "*", 0.881), (5, "*", 0.025), (10, "*", -0.836), (15, "*", -1.703), (20, "C", -2.576), (25, "C", -3.454),
        (30, "C", -4.337), (35, "C", -5.225), (40, "N", -6.118), (45, "N", -7.015), (50, "N", -7.917), (55, "N", -8.823),
        (60, "N", -9.732), (65, "N", -10.646), (70, "N", -11.564), (75, "A", -12.485), (80, "A", -13.409),
        (85, "A", -14.336), (90, "A", -15.267), (95, "A", -16.200), (100, "A", -17.136), (105, " ", -18.075),
        (110, " ", -19.016), (115, " ", -19.959), (120, " ", -20.905), (125, " ", -21.852), (130, " ", -22.801),
        (135, " ", -23.751)]


def place(tag):
    lat, lon, h, when = PLACES[tag]
    return sky.parse_time(when), ae.Observer(lat, lon, h)


def arcsec(ra1, de1, ra2, de2):
    a = sky.unit(np.array([ra1]), np.array([de1]))[0]
    b = sky.unit(np.array([ra2]), np.array([de2]))[0]
    return math.degrees(2 * math.asin(min(1.0, float(np.linalg.norm(a - b)) / 2))) * 3600


def arcsec_hor(az1, al1, az2, al2):
    a, b = sky.hor_vector(az1, al1, False), sky.hor_vector(az2, al2, False)
    return math.degrees(2 * math.asin(min(1.0, float(np.linalg.norm(a - b)) / 2))) * 3600


# ---------------------------------------------------------------- the vendored engine and the catalogue
def test_the_vendored_files():
    """The engine is the released file, unchanged; the catalogue is the file built from the Yale catalogue."""
    print("\nsky: the vendored engine and the shipped catalogue")
    src = Path(__file__).resolve().parent.parent / "src" / "mcdonald"
    h = hashlib.sha256((src / "_vendor" / "astronomy.py").read_bytes()).hexdigest()
    check(h == ENGINE_SHA256, "the engine is Astronomy Engine 2.1.19's astronomy.py, unchanged", h[:16])
    check("MIT License" in (src / "_vendor" / "astronomy.py").read_text(encoding="utf-8")[:2000],
          "its MIT notice is at its head")
    h = hashlib.sha256((src / "bright_stars.csv").read_bytes()).hexdigest()
    check(h == CATALOGUE_SHA256, "the catalogue file is the one built from the Yale Bright Star Catalogue", h[:16])
    c = sky.catalogue()
    check(len(c["hr"]) == 9096 and int((c["v"] <= 6.5).sum()) == 8404 and np.all(np.diff(c["v"]) >= 0),
          "9,096 stars, 8,404 of them to V 6.5, brightest first", f"{len(c['hr'])}, {int((c['v'] <= 6.5).sum())}")
    i = int(np.flatnonzero(c["hr"] == 7001)[0])
    check(c["name"][i] == "Vega" and abs(c["ra_deg"][i] - 279.23458) < 1e-5 and abs(c["dec_deg"][i] - 38.78361) < 1e-5
          and abs(c["pm_dec"][i] - 0.286) < 1e-9, "Vega (HR 7001) where the catalogue has it, with its proper motion")
    check(c["name"][0] == "Sirius" and sum(1 for n in c["name"] if n) == 341, "Sirius first; 341 IAU names",
          f"{c['name'][0]}, {sum(1 for n in c['name'] if n)}")


def test_the_engine_against_horizons():
    """The Sun, the Moon, Mars and Jupiter at three times and places: the astrometric J2000 place, the apparent place
    of date and the airless bearing and height, each within an arcminute of JPL Horizons'."""
    print("\nsky: the engine against JPL Horizons")
    worst = {}
    for (tag, name), (ra_a, de_a, ra_p, de_p, az, el) in HORIZONS.items():
        t, pl = place(tag)
        b = getattr(ae.Body, name)
        j = ae.Equator(b, t, pl, False, False)
        p = ae.Equator(b, t, pl, True, True)
        h = ae.Horizon(t, pl, p.ra, p.dec, ae.Refraction.Airless)
        e = (arcsec(j.ra * 15, j.dec, ra_a, de_a), arcsec(p.ra * 15, p.dec, ra_p, de_p), arcsec_hor(h.azimuth, h.altitude, az, el))
        worst[name] = max(worst.get(name, 0.0), *e)
        mine = sky.body(name, t, pl)
        check(arcsec_hor(mine["az_deg"], mine["alt_geometric_deg"], az, el) < ARCMIN,
              f"{tag} {name}: sky.body's bearing and height as the engine's", f"{e[2]:.1f}\" from Horizons")
    check(all(v < ARCMIN for v in worst.values()), "every place within an arcminute of Horizons (the engine's accuracy)",
          ", ".join(f"{k} {v:.1f}\"" for k, v in worst.items()))


def test_two_stars_against_astropy():
    """Vega and Arcturus, carried by their proper motions, moved by aberration and turned to the horizon: within an
    arcminute of astropy's (ERFA) airless places."""
    print("\nsky: two stars against astropy")
    c = sky.catalogue()
    for (tag, hr), (az, al) in ASTROPY.items():
        t, pl = place(tag)
        i = int(np.flatnonzero(c["hr"] == hr)[0])
        hor = sky.aberrated(sky.stars_at(t)[i:i + 1], t) @ sky.eqj_to_hor(t, pl)
        a, h = sky.horizontal(hor, refract=False)
        e = arcsec_hor(float(a[0]), float(h[0]), az, al)
        check(e < ARCMIN, f"{tag} HR {hr}: within an arcminute", f"{e:.1f}\"")


def test_twilight():
    """The twilight from the Sun's geometric height: Horizons' markers through one dusk (where it marks civil,
    nautical, astronomical twilight or night), and the edges themselves."""
    print("\nsky: the twilight")
    pl = ae.Observer(40.0, -105.0, 1600.0)
    words = {"C": "civil twilight", "N": "nautical twilight", "A": "astronomical twilight", " ": "night"}
    agree = n = 0
    for minutes, mark, el in DUSK:
        t = ae.Time.Make(2026, 11, 20, 23, 30, 0).AddDays(minutes / 1440.0)
        b = sky.body("Sun", t, pl)
        if abs(b["alt_geometric_deg"] - el) * 3600 > ARCMIN:
            check(False, f"the Sun's height at +{minutes} min", f"{b['alt_geometric_deg']:.4f} against {el}")
        if mark in words:
            n += 1
            agree += sky.twilight(b["alt_geometric_deg"]) == words[mark]
    check(n == 24 and agree == n, "every step Horizons marks civil, nautical, astronomical or night is said the same",
          f"{agree} of {n}")
    edges = [(0.0, "day"), (-0.8, "day"), (-0.9, "civil twilight"), (-5.9, "civil twilight"), (-6.1, "nautical twilight"),
             (-11.9, "nautical twilight"), (-12.1, "astronomical twilight"), (-17.9, "astronomical twilight"),
             (-18.1, "night")]
    check(all(sky.twilight(h) == w for h, w in edges), "the edges: day to -0.833 degrees, then -6, -12 and -18")


# ---------------------------------------------------------------- sunlit or not
def test_the_shadow_on_drawn_geometry():
    """A line of sight straight up with the Sun d degrees below the horizon leaves the shadow (the Sun's centre) at the
    height R (1 / cos d - 1); a slanted line where the closed form of the cylinder says; the eye in daylight is lit
    at once; a line down the shadow's axis never leaves it; a line into the ground meets it."""
    print("\nsky: the Earth's shadow, drawn")
    R = 6371.0
    o = np.array([0.0, 0.0, R])
    for d in (6.0, 12.0, 18.0, 30.0):
        s = np.array([math.cos(math.radians(d)), 0.0, -math.sin(math.radians(d))])
        got = sky.shadow_exit(o, np.array([0.0, 0.0, 1.0]), s, R)
        want = R * (1 / math.cos(math.radians(d)) - 1)
        check(abs(got - want) < 0.01, f"straight up, the Sun {d:g} degrees down: sunlit from {want:.2f} km",
              f"{got:.3f} km")
    s = np.array([math.cos(math.radians(20)), 0.0, -math.sin(math.radians(20))])
    u = np.array([-math.cos(math.radians(40)), 0.3, math.sin(math.radians(40))])
    u /= np.linalg.norm(u)
    # closed form: the larger root of |o_perp + d u_perp|^2 = R^2, or the terminator plane, whichever comes first
    op, up_ = o - (o @ s) * s, u - (u @ s) * s
    a, b, c = up_ @ up_, 2 * op @ up_, op @ op - R * R
    d1 = (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a)
    d2 = -(o @ s) / (u @ s) if u @ s > 0 else math.inf
    got = sky.shadow_exit(o, u, s, R)
    check(abs(got - min(d1, d2)) < 0.01, "a slanted line: where the cylinder's closed form says", f"{got:.3f} against {min(d1, d2):.3f} km")
    s_up = np.array([math.cos(math.radians(10)), 0.0, math.sin(math.radians(10))])
    check(sky.shadow_exit(o, np.array([0.0, 0.0, 1.0]), s_up, R) == 0.0, "the Sun up: lit from the eye")
    check(math.isinf(sky.shadow_exit(o, np.array([0.0, 0.0, 1.0]), np.array([0.0, 0.0, -1.0]), R)),
          "the Sun straight below: the line never leaves the shadow")
    check(sky.shadow_exit(o, np.array([0.6, 0.0, -0.8]), np.array([1.0, 0.0, -0.3]) / math.hypot(1, 0.3), R) is None,
          "a line into the ground meets it")
    tan = math.tan(math.radians(sky.SUN_RADIUS_DEG))
    s = np.array([math.cos(math.radians(18)), 0.0, -math.sin(math.radians(18))])
    lo, mid, hi = (sky.shadow_exit(o, np.array([0.0, 0.0, 1.0]), s, R, w) for w in (-tan, 0.0, tan))
    check(lo < mid < hi, "the Sun's first limb before its centre, its whole disc after", f"{lo:.1f}, {mid:.1f}, {hi:.1f} km")
    # the same at a real time and place: Boulder, 2026-11-21 01:15 UTC, straight up
    t = ae.Time.Make(2026, 11, 21, 1, 15, 0)
    pl = ae.Observer(40.0, -105.0, 1600.0)
    sl = sky.sunlit(t, pl, 0.0, 90.0)
    dep = -sky.body("Sun", t, pl)["alt_geometric_deg"]
    want = sl["earth_radius_km"] * (1 / math.cos(math.radians(dep)) - 1)
    check(sl["state"] == "lit" and abs(sl["least_height_km"] - want) < 10 and sl["twilight"] == "night",
          "Boulder at 01:15 UTC, straight up: sunlit from about R (1 / cos d - 1) above the ground (within 10 km: the "
          "place's up is the ellipsoid's, 0.19 degrees off the sphere's radius there, which moves it 7 km at most)",
          f"{sl['least_height_km']:.2f} km against {want:.2f} (the Sun {dep:.3f} degrees down)")


# ---------------------------------------------------------------- the command
def _run(*args):
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent.parent / "src"))
    p = subprocess.run([sys.executable, "-m", "mcdonald.cli", "sky", *args, "--json"], capture_output=True, env=env,
                       encoding="utf-8", errors="replace")
    try:
        return p.returncode, json.loads(p.stdout), p.stderr
    except ValueError:
        return p.returncode, None, p.stderr


def test_the_command():
    """`mcdonald sky`: NO POWER (exit 5) with no time or place; with them the Sun, the Moon and the planets; a
    direction at Jupiter (Horizons' place, Tokyo, 2027-01-05 18:30 UTC) finds Jupiter first, with the chance of so
    bright a body so near; an object 0.5 degrees a second is set beside Jupiter's own rate."""
    print("\nsky: the command")
    from mcdonald.clip import EXIT_NOTHING
    rc, d, err = _run()
    check(rc == EXIT_NOTHING and d is not None and d["no_power"] and "the time and the place" in d["error"],
          "no time or place: exit 5, no power", f"exit {rc}: {d and d['error']}")
    rc, d, err = _run("--place", "35.7,139.7")
    check(rc == EXIT_NOTHING and d is not None and "without the time:" in d["error"],
          "a place without a time: no power, and the time is named", f"{d and d['error']}")
    az, el = HORIZONS[("C", "Jupiter")][4:6]
    seen = el + ae.RefractionAngle(ae.Refraction.Normal, el)
    rc, d, err = _run("--time", PLACES["C"][3], "--place", "35.7,139.7,40", "--at", f"{az},{seen}", "--radius", "1",
                      "--rate", "0.5", "--heading", "90")
    if not check(rc == 0 and d is not None, "with a time and a place: exit 0 and one object on stdout", err[-300:]):
        return
    r = d["results"]
    check(r["twilight"] == "night" and r["sun"]["alt_deg"] < -18, "the Sun 40 degrees down: night", r["twilight"])
    pl = {p["body"]: p for p in r["planets"]}
    check(abs(pl["Mars"]["alt_geometric_deg"] - HORIZONS[("C", "Mars")][5]) < 1 / 60, "Mars where Horizons has it")
    n = r["near"]
    check(n and n[0]["name"] == "Jupiter" and n[0]["sep_deg"] < 0.01 and n[0]["chance"] < 1e-3,
          "the direction finds Jupiter first, within a hundredth of a degree, a chance under 1 in 1,000",
          f"{n and (n[0]['name'], round(n[0]['sep_deg'], 4), n[0]['chance'])}")
    check(n and n[0]["rate_ratio"] is not None and n[0]["rate_ratio"] > 50,
          "an object at 0.5 degrees a second: over 50 times Jupiter's own rate across the sky",
          f"{n and n[0]['rate_ratio']:.0f} times")
    sl = r["sunlit"]
    check(sl and sl["state"] == "lit" and 1000 < sl["least_height_km"] < 20000,
          "and the least sunlit height on that line, the Sun 40 degrees down", f"{sl and sl['least_height_km']:.0f} km")
    check(any(line.strip().startswith("Jupiter (planet") for line in r["said"]), "it prints Jupiter near the direction")
    rc, d2, err = _run("--time", PLACES["C"][3], "--place", "35.7,139.7,40", "--tle", "elements.txt")
    check(rc == EXIT_NOTHING and d2 is not None and "cannot be read" in (d2["error"] or "") and "Traceback" not in err,
          "--tle naming a file that is not there: no power for the satellites, saying it cannot be read",
          str(d2 and d2["error"]))
    with tempfile.TemporaryDirectory() as td:
        fake = Path(td) / "stars.json"
        fake.write_text(json.dumps({"results": {"plate": {"solved": True, "ra_deg": HORIZONS[("C", "Jupiter")][2],
                                                          "dec_deg": HORIZONS[("C", "Jupiter")][3], "fov_diag_deg": 4.0}}}))
        rc, d3, err = _run("--time", PLACES["C"][3], "--place", "35.7,139.7,40", "--field", str(fake))
        n3 = (d3 or {}).get("results", {}).get("near") or []
        check(rc == 0 and d3["results"]["at"]["radius_deg"] == 2.0 and n3 and n3[0]["name"] == "Jupiter",
              "--field: a plate solve's field centred on Jupiter's place lists Jupiter, within half its diagonal",
              f"{n3 and (n3[0]['name'], round(n3[0]['sep_deg'], 3))}")
        bad = Path(td) / "none.json"
        bad.write_text(json.dumps({"results": {"plate": {"solved": False}}}))
        rc, _, err = _run("--time", PLACES["C"][3], "--place", "35.7,139.7,40", "--field", str(bad))
        check(rc == 2 and "were not identified" in err, "--field with no solve: a usage error that says why", err[-120:])
    f = sky.measure(sky.parse_time(PLACES["C"][3]), ae.Observer(35.7, 139.7, 40.0), (az, seen), 1.0)
    check("Its place alone does not say the object is it" in f.result.get("near the direction", ""),
          "and says a place alone does not identify it (IDEAS F37)", f.result.get("near the direction", "")[:120])


# ---------------------------------------------------------------- satellites: the hook
def test_the_satellite_hook():
    """A drawn source (what SGP4 will give: geocentric J2000 places in km at a time): over Tokyo at night (the Sun 40
    degrees down, 2027-01-05 18:30 UTC), one satellite 500 km straight above the place crossing east at 7 km a second,
    and one 20,000 km straight above it, both carried round with the Earth. Each becomes a body of the sky: straight up, at its range; the low one
    in the Earth's shadow and the high one lit, as the line of sight's least sunlit height (about 1,950 km there) says;
    the low one's rate across the sky 7 / 500 radians a second; `near` finds both at the zenith with their chance;
    `measure` lists them; --tle naming a file that is not there: no satellites, and the need says it cannot be read."""
    print("\nsky: satellites, the hook")
    t, pl = place("C")

    def source(tt):
        """Both held over the place as the Earth turns; the low one 7 km a second east of that, from t."""
        dt = (tt.ut - t.ut) * 86400.0
        ov = ae.ObserverVector(tt, pl, False)
        o = np.array([ov.x, ov.y, ov.z]) * ae.KM_PER_AU
        back = np.array(ae.Rotation_HOR_EQJ(tt, pl).rot)
        up, east = np.array([0.0, 0.0, 1.0]) @ back, np.array([0.0, -1.0, 0.0]) @ back      # HOR: x north, y west, z up
        return [("LOW", o + 500.0 * up + 7.0 * dt * east), ("HIGH", o + 20000.0 * up)]
    sats = sky.satellites(t, pl, source)
    by = {b["body"]: b for b in sats}
    lo, hi = by.get("LOW"), by.get("HIGH")
    if not check(lo is not None and hi is not None, "a source's satellites become bodies of the sky"):
        return
    check(lo["alt_geometric_deg"] > 89.9 and hi["alt_geometric_deg"] > 89.9 and abs(lo["range_km"] - 500) < 1e-6
          and abs(hi["range_km"] - 20000) < 1e-6, "straight up, at their ranges",
          f"{lo['alt_geometric_deg']:.4f}, {hi['alt_geometric_deg']:.4f} deg; {lo['range_km']:.3f}, {hi['range_km']:.3f} km")
    sl = sky.sunlit(t, pl, 0.0, 90.0)
    check(not lo["lit"] and hi["lit"] and 500 < sl["least_height_km"] < 20000,
          "the low one in the Earth's shadow and the high one lit, as the least sunlit height says",
          f"sunlit from {sl['least_height_km']:.0f} km")
    want = math.degrees(7.0 / 500.0)
    check(lo["rate_deg_s"] is not None and abs(lo["rate_deg_s"] / want - 1) < 0.02,
          "the low one crosses the sky at 7 / 500 radians a second", f"{lo['rate_deg_s']:.4f} against {want:.4f} deg/s")
    lst, _ = sky.near(t, pl, 0.0, 89.99, 1.0, sats=sats)
    names = [x["name"] for x in lst if x["kind"] == "satellite"]
    check(set(names) == {"LOW", "HIGH"} and all(x["chance"] is not None for x in lst if x["kind"] == "satellite"),
          "near the zenith both are found, each with its chance", str(names))
    f = sky.measure(t, pl, (0.0, 89.99), 1.0, source=source)
    sat = f.fields["satellites"]
    check(sat["built"] and {b["body"] for b in sat["up"]} == {"LOW", "HIGH"} and f.fields["near"][0]["kind"] == "satellite",
          "measure lists them above the horizon, and the nearest body to the zenith is one", str(f.fields["near"][0]["name"]))
    g = sky.measure(t, pl, tle="elements.txt")
    check(not g.fields["satellites"]["built"] and any("cannot be read" in n for n in g.needs),
          "--tle naming a file that is not there: no satellites, and the need says it cannot be read", str(g.needs))


# ---------------------------------------------------------------- the plate solve on drawn fields
def pose_for(ra, dec, roll, fov_w, W, H, k1=0.0):
    """A camera pointed at (ra, dec), the picture's up toward `roll` degrees east of north, fov_w degrees across."""
    c = sky.unit(np.array([ra]), np.array([dec]))[0]
    e = np.cross([0.0, 0.0, 1.0], c)
    e /= np.linalg.norm(e)
    n = np.cross(c, e)
    up = math.cos(math.radians(roll)) * n + math.sin(math.radians(roll)) * e
    down = -up
    A = np.stack([np.cross(down, c), down, c])          # x right, y down, z along the axis: a proper turn
    return platesolve.Pose(A, W / 2.0 / math.tan(math.radians(fov_w / 2.0)), W, H, k1)


def render(pose, vlim, sigma=1.2, noise=2.0, sky_level=12.0, peak0=900.0, seed=1, extra=()):
    """A frame of the shipped catalogue's sky under a pose: each star to `vlim` a Gaussian spot (a phone's spread of
    light, sigma px) whose peak is peak0 10^(-0.4 V), clipped at 255, on noise; `extra` points (x, y, peak) too."""
    rng = np.random.default_rng(seed)
    W, H = pose.W, pose.H
    c = sky.catalogue()
    sel = np.flatnonzero(c["v"] <= vlim)
    z, front = pose.pixel(c["xyz"][sel])
    ok = front & (z.real > -10) & (z.real < W + 10) & (z.imag > -10) & (z.imag < H + 10)
    g = np.full((H, W), sky_level) + rng.normal(0, noise, (H, W))
    yy, xx = np.mgrid[:H, :W]
    spots = [(complex(zz), peak0 * 10 ** (-0.4 * c["v"][i])) for zz, i in zip(z[ok], sel[ok])]
    spots += [(complex(x, y), p) for x, y, p in extra]
    h = int(4 * sigma) + 2
    for zz, peak in spots:
        x0, y0 = int(zz.real), int(zz.imag)
        ys, xs = slice(max(0, y0 - h), min(H, y0 + h + 1)), slice(max(0, x0 - h), min(W, x0 + h + 1))
        g[ys, xs] += peak * np.exp(-0.5 * ((xx[ys, xs] - zz.real) ** 2 + (yy[ys, xs] - zz.imag) ** 2) / sigma ** 2)
    return np.clip(g, 0, 255).astype(np.float32), int(ok.sum())


def x264(frames, crf):
    """Frames (n x H x W) through libx264 at CRF and back (`planted.encoded`), or None with no libx264."""
    from mcdonald import planted
    if not planted.has_x264():
        return None
    out = planted.encoded(np.clip(np.round(np.asarray(frames)), 0, 255).astype(np.uint8),
                          dict(rate="25", gop=50, bframes=2, crf=crf))
    return None if out is None else out.astype(np.float32)


FIELDS = [  # ra, dec, roll, degrees across, W, H, k1, faintest star drawn
    (84.0, 2.0, 30.0, 60.0, 1280, 720, 0.0, 4.0),       # a phone's main camera on Orion
    (250.0, -30.0, 250.0, 35.0, 960, 540, 0.02, 5.0),   # Scorpius, a lens with a barrel
    (20.0, 60.0, 100.0, 15.0, 1024, 768, 0.0, 6.5),     # Cassiopeia, a longer lens
]


def test_the_plate_solve_on_drawn_fields():
    """Three drawn fields of the shipped catalogue, raw and through x264 at CRF 23, 28 and 33: raw and at CRF 23 each
    solves blind; at CRF 28 and 33 a field may lose its fainter stars to the codec and be refused, but where it
    solves it is right. Right: its centre within 2 arcminutes, its roll within 0.1 degrees and its k within 0.3 % of
    the drawn (the strand's array of 200 random fields measured the spread; method section 115), and the drawn lens's
    term found."""
    print("\nsky: the plate solve on drawn fields")
    for ra, dec, roll, fov, W, H, k1, vlim in FIELDS:
        pose = pose_for(ra, dec, roll, fov, W, H, k1)
        g, n = render(pose, vlim, seed=int(ra))
        coded = x264(np.repeat(g[None], 6, 0), 23), x264(np.repeat(g[None], 6, 0), 28), x264(np.repeat(g[None], 6, 0), 33)
        for label, img in (("raw", g), ("CRF 23", coded[0]), ("CRF 28", coded[1]), ("CRF 33", coded[2])):
            if img is None:
                print(f"  SKIP  {label}: this ffmpeg has no libx264")
                continue
            img = img[-1] if img.ndim == 3 else img
            s = platesolve.solve(stars.points(img), W, H)
            if label in ("raw", "CRF 23"):
                if not check(s["solved"], f"{fov:g} degrees at RA {ra:g}, Dec {dec:+g}, {label}: solved", s.get("why") or ""):
                    continue
            elif not s["solved"]:
                check("no pattern" in s["why"], f"{fov:g} degrees at RA {ra:g}, Dec {dec:+g}, {label}: refused, and says why",
                      s["why"][:100])
                continue
            else:
                check(True, f"{fov:g} degrees at RA {ra:g}, Dec {dec:+g}, {label}: solved")
            a = sky.unit(np.array([ra]), np.array([dec]))[0]
            b = sky.unit(np.array([s["ra_deg"]]), np.array([s["dec_deg"]]))[0]
            off = math.degrees(2 * math.asin(float(np.linalg.norm(a - b)) / 2)) * 60
            droll = (s["roll_deg"] - roll + 180) % 360 - 180
            dk = 100 * (s["k_px_per_rad"] / pose.f - 1)
            e = s["errors"]
            check(off <= 3 * e["centre_arcmin"] + 0.05 and abs(droll) <= 3 * e["roll_deg"] + 0.005
                  and abs(dk) <= 300 * e["k_rel"] + 0.01 and off < 2.0 and abs(droll) < 0.1 and abs(dk) < 0.3,
                  "  its centre, roll and k as drawn, each within three of its stated errors",
                  f"{off:.2f}' (stated {e['centre_arcmin']:.2f}), {droll:+.3f} deg ({e['roll_deg']:.3f}), k {dk:+.3f} % "
                  f"({100 * e['k_rel']:.3f}), {s['n_matched']} stars of {n}")
            if k1 and label == "raw":
                check(s["lens"]["kept"] and abs(s["lens"]["k1"] - k1) < 0.004, "  the lens's term found", str(s["lens"]))
            elif label == "raw":
                check(not s["lens"]["kept"], "  no lens term where none was drawn", str(s["lens"]))


def test_the_plate_solve_refuses():
    """Points scattered at random, a drawn field mirrored left to right (a real pattern with no proper turn onto the
    sky) and a drawn field with its points' x places shuffled among them: none solves, and each says why."""
    print("\nsky: the plate solve refuses where there is no sky")
    rng = np.random.default_rng(7)
    for W, H, n in ((1280, 720, 60), (640, 360, 30)):
        P = np.stack([rng.uniform(8, W - 8, n), rng.uniform(8, H - 8, n), np.sort(rng.lognormal(3, 1, n))[::-1]], -1)
        s = platesolve.solve(P, W, H)
        check(not s["solved"] and "no pattern" in s["why"], f"{n} random points on {W} x {H}: refused",
              f"{s['hypotheses']:,} hypotheses; {s.get('why', '')[:90]}")
    pose = pose_for(*FIELDS[0][:7])
    g, _ = render(pose, FIELDS[0][7], seed=3)
    s = platesolve.solve(stars.points(g[:, ::-1]), pose.W, pose.H)
    check(not s["solved"], "Orion mirrored: refused", s.get("why", "")[:90])
    P = stars.points(g)
    P[:, 0] = rng.permutation(P[:, 0])
    s = platesolve.solve(P, pose.W, pose.H)
    check(not s["solved"], "Orion with its points' x places shuffled: refused", s.get("why", "")[:90])
    s = platesolve.solve(P[:4], pose.W, pose.H)
    check(not s["solved"] and "too few points" in s["why"], "four points: refused, too few", s["why"])
    check(stars.plate([(10.0, 20.0, 300.0), (100.0, 50.0, 200.0)], 640, 360) is None, "stars.plate on two points: None")


def drawn_clip(n=75, fps=25.0, W=640, H=360, fov=40.0, ra=150.0, dec=13.0, pan=(3.0, 1.0), roll=(10.0, 12.0),
               mover=(1.5, 60.0), start=(147.0, 18.0), vlim=4.5, extra_radec=None, seed=11, shake=0.0):
    """A camera turning across the real sky (its axis carried pan[0] degrees east and pan[1] north over the clip, its
    roll from roll[0] to roll[1]), a mover crossing it at mover[0] degrees a second toward mover[1] degrees from
    north through east from `start` (RA, Dec): (clip with grey(n), the mover's picture places, its sky places, the
    poses). `extra_radec`: a bright point fixed on the sky (a planet). `shake`: a hand that shakes the axis by up to
    this many degrees, at 1.3 Hz east and 2.1 Hz north (as `test_stars.draw` shakes its picture)."""
    from test_stars import Frames
    frames, truth, sky_truth, poses = {}, {}, {}, {}
    rate, pa = mover
    a0 = sky.unit(np.array([start[0]]), np.array([start[1]]))[0]
    e = np.cross([0.0, 0.0, 1.0], a0)
    e /= np.linalg.norm(e)
    nn = np.cross(a0, e)
    d = math.cos(math.radians(pa)) * nn + math.sin(math.radians(pa)) * e     # the mover's direction on the sky
    for k in range(n):
        t = k / fps
        u = k / (n - 1)
        hx, hy = shake * math.sin(2 * math.pi * 1.3 * t), 0.6 * shake * math.sin(2 * math.pi * 2.1 * t + 1)
        c = sky.unit(np.array([ra + (pan[0] * u + hx) / math.cos(math.radians(dec))]), np.array([dec + pan[1] * u + hy]))[0]
        rr, dd = sky.radec(c)
        pose = pose_for(float(rr), float(dd), roll[0] + (roll[1] - roll[0]) * u, fov, W, H)
        ang = math.radians(rate * t)
        m = math.cos(ang) * a0 + math.sin(ang) * d
        zm, _ = pose.pixel(m[None])
        extra = [(zm[0].real, zm[0].imag, 200.0)]
        if extra_radec is not None:
            zp, _ = pose.pixel(sky.unit(np.array([extra_radec[0]]), np.array([extra_radec[1]])))
            extra.append((zp[0].real, zp[0].imag, 230.0))
        g, _ = render(pose, vlim, seed=seed + k, extra=extra)
        frames[k + 1] = g
        truth[k + 1] = (float(zm[0].real), float(zm[0].imag))
        sky_truth[k + 1] = m
        poses[k + 1] = pose
    return Frames(frames, fps), truth, sky_truth, poses


def drawn_pan(pan, k1=0.0, fov=50.0, W=640, H=360, n=100, fps=25.0, vlim=5.0, seed=1):
    """A camera panning `pan` degrees across the real sky at an even rate (toward a random heading, from a random
    place; its roll turning 1 degree), through a lens with the radial term k1, fov degrees across, a mover crossing
    at 1.5 degrees a second through the pan's middle: (clip, the mover's picture places, the focal length drawn)."""
    from test_stars import Frames
    rng = np.random.default_rng(seed)
    ra, dec = float(rng.uniform(0, 360)), float(rng.uniform(-30, 50))
    roll0, hd, pa = (float(x) for x in rng.uniform(0, 360, 3))
    a0 = sky.unit(np.array([ra]), np.array([dec]))[0]
    e = np.cross([0.0, 0.0, 1.0], a0)
    e /= np.linalg.norm(e)
    nn = np.cross(a0, e)
    dpan = math.cos(math.radians(hd)) * nn + math.sin(math.radians(hd)) * e
    dm = math.cos(math.radians(pa)) * nn + math.sin(math.radians(pa)) * e
    frames, truth, pose = {}, {}, None
    for k in range(n):
        th = math.radians(pan * (k / (n - 1) - 0.5))
        rr, dd = sky.radec(math.cos(th) * a0 + math.sin(th) * dpan)
        pose = pose_for(float(rr), float(dd), roll0 + k / (n - 1), fov, W, H, k1)
        ang = math.radians(1.5 * (k - 0.5 * n) / fps)
        zm, _ = pose.pixel((math.cos(ang) * a0 + math.sin(ang) * dm)[None])
        frames[k + 1], _ = render(pose, vlim, seed=seed * 1000 + k, extra=[(zm[0].real, zm[0].imag, 200.0)])
        truth[k + 1] = (float(zm[0].real), float(zm[0].imag))
    return Frames(frames, fps), truth, pose.f


def test_a_long_pan_turns_on_the_sphere():
    """AM26 (method section 144): a camera panning 20 degrees across the real sky, 50 degrees across (f 686.2 px a
    radian), drawn with no lens term and then with k1 0.03. The camera's turn on the sphere is fitted in place of the
    frames' shifts, turns and zooms: f comes back within 0.3 % and four of its stated errors, the lens's term within
    0.006 of the drawn one (none kept where none is drawn), the stars' own drift under 0.05 pixels a second, the mover
    at 1.5 degrees a second within 0.01 on the turn's plane at that f -- which is said, not used as k (on clip B it
    fell 10 % short of the named stars' k). With the turn taken out (`field(turn=False)`:
    the shifts, turns and zooms alone, as before) the pan with no lens keeps a lens term never drawn, k1 under -0.05,
    and the stars drift ten times as much."""
    print("\nsky: a long pan turns on the sphere (AM26)")
    for k1 in (0.0, 0.03):
        clip, truth, f_true = drawn_pan(20.0, k1=k1, seed=2)
        f = stars.measure(clip, track={n: z for n, z in truth.items() if 0 < z[0] < clip.W and 0 < z[1] < clip.H})
        tf, o = f.fields.get("turn_fit") or {}, f.fields.get("object") or {}
        if not check(tf.get("used"), f"k1 {k1:g}: the turn on the sphere is fitted and used", str(tf)):
            continue
        df = tf["f_px"] / f_true - 1
        check(abs(df) < 0.003 and abs(df) <= 4 * tf["f_err_rel"] and abs(f.fields["lens_k1"] - k1) < 0.006
              and f.fields["stars_median_px_s"] < 0.05,
              f"k1 {k1:g}: f as drawn, the lens's term as drawn, the stars still against each other",
              f"f {tf['f_px']:.2f} against {f_true:.2f} ({100 * df:+.3f} %, stated {100 * tf['f_err_rel']:.3f} %); "
              f"k1 {f.fields['lens_k1']:+.4f}; drift {f.fields['stars_median_px_s']:.3f} px/s")
        rate = math.degrees(o["rate_px_s"] / tf["f_px"]) if o.get("rate_px_s") is not None else None
        check(rate is not None and abs(rate - 1.5) < 0.01 and f.fields["k_px_per_rad"] is None and o.get("rate_deg_s") is None,
              f"k1 {k1:g}: the mover at 1.5 degrees a second on the turn's plane at its f; that f is said, not used as k",
              f"{rate} deg/s; k {f.fields['k_px_per_rad']}")
        if k1 == 0.0:
            plain = stars.field(clip, turn=False)
            check(plain.rot is None and plain.k1 < -0.05 and stars.drift(plain) > 10 * f.fields["stars_median_px_s"],
                  "the turn taken out: the shifts, turns and zooms keep a lens term never drawn, and the stars drift ten "
                  "times as much", f"k1 {plain.k1:+.4f}, drift {stars.drift(plain):.3f} px/s")


def test_stars_with_the_plate_solve():
    """`stars` on a drawn clip of the real sky (Leo, 40 degrees across, the camera turning 3 degrees and rolling 2):
    the stars named, k as drawn, a mover crossing at 1.5 degrees a second toward 60 degrees measured on the sky at
    its rate and heading; with a time and a place (Tokyo, 2027-01-05 18:30 UTC, Jupiter 65 degrees up in Leo), a
    point drawn at Jupiter's place is said to be at it, and the field's bearing and height are Jupiter's
    neighbourhood's."""
    print("\nsky: stars with its plate solve, on a drawn clip")
    t = sky.parse_time(PLACES["C"][3])
    pl = ae.Observer(35.7, 139.7, 40.0)
    jup = sky.body("Jupiter", t, pl)
    clip, truth, sky_truth, poses = drawn_clip(extra_radec=(jup["ra_j2000_deg"], jup["dec_j2000_deg"]),
                                               ra=jup["ra_j2000_deg"] + 2, dec=jup["dec_j2000_deg"] - 1)
    x, y = truth[10]
    f = stars.measure(clip, at=(x, y, 10), plate=True, when=t, place=pl)
    p = f.fields["plate"]
    if not check(p and p["solved"], "the clip's stars are identified", (p or {}).get("why") or ""):
        return
    k_true = poses[1].f
    dk = abs(p["k_ref_px_per_rad"] / k_true - 1)
    check(dk < 0.003 and dk <= 3 * p["errors"]["k_rel"], "k as drawn, within 0.3 % and three of its stated errors",
          f"{p['k_ref_px_per_rad']:.2f} against {k_true:.2f}; stated {100 * p['errors']['k_rel']:.2f} %")
    check(p["frames_fitted"] >= 70 and p["tracks_named"] >= 10, "the frames placed on the sky by the named stars",
          f"{p['frames_fitted']} frames, {p['tracks_named']} tracks named")
    check(abs(p["turn_deg"] - math.hypot(3.0, 1.0)) < 0.2, "the camera's axis turned as drawn", f"{p['turn_deg']:.3f} deg")
    o = p.get("object") or {}
    ok = o.get("rate_deg_s") is not None
    check(ok and abs(o["rate_deg_s"] - 1.5) <= max(2 * o["err_deg_s"], 0.01) and abs((o["heading_deg"] - 60 + 180) % 360 - 180) < 2,
          "the mover on the sky: 1.5 degrees a second toward 60 degrees",
          f"{o.get('rate_deg_s')} +- {o.get('err_deg_s')}, toward {o.get('heading_deg')}" if ok else str(o))
    check(f.fields["k_from"].startswith("the plate solve") and f.fields["object"]["rate_deg_s"] is not None,
          "the rates in degrees a second from the solve's k", f.fields["k_from"])
    sk = p.get("sky") or {}
    b = {x["body"]: x for x in sk.get("bodies_in_picture", [])}
    check("Jupiter" in b and b["Jupiter"].get("miss_px") is not None and b["Jupiter"]["miss_px"] < 1.5,
          "a point drawn at Jupiter's place is said to be at it", str(b.get("Jupiter")))
    check(abs(sk.get("centre_alt_deg", 0) - jup["alt_deg"]) < 5 and not sk.get("horizon_px"),
          "the field's height near Jupiter's, and no horizon in the picture",
          f"centre at height {sk.get('centre_alt_deg')}, Jupiter {jup['alt_deg']:.1f}")
    sl = sk.get("object_sunlit") or {}
    check(sl.get("state") == "lit" and sl.get("least_height_km", 0) > 1000,
          "the object's line of sight: sunlit only far up, the Sun 40 degrees down", str(sl))
    words = f.result.get("the sky", "")
    check("A point of light sits at Jupiter's place" in words and "were identified" in words,
          "the report's words: the stars identified, and a point at Jupiter's place with its chance", words[:160])
    g = stars.measure(clip, at=(x, y, 10))
    check(g.fields.get("plate") is None and g.fields["object"]["rate_px_s"] == f.fields["object"]["rate_px_s"],
          "without plate=True nothing of the solve is done, and the measurement against the stars is the same")


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{len(FAIL)} failed" if FAIL else "\nall passed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
