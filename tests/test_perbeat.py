"""Does `mcdonald.perbeat` hold the species' ratio, and does its geometry give answers that are known beforehand?

The table: 86 species whose airspeed over (wingbeat x wingspan) has a median of 3.28. The 49 species added to it by
its rules must give back the ratios their papers print, and keep the table's own rows as they are. The geometry: a camera looking
straight up or down sees the span and the speed in full, so with no wind it must read each species' own ratio; from a
fast aircraft overhead every reading must lie between the two speeds' difference and their sum; and the band for a
still camera must be the one the notes of 2026-11-01 found with another script.

    python3 tests/test_perbeat.py        # or: pytest tests/

No video data needed.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from mcdonald import perbeat  # noqa: E402

FAIL = []


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}")
    if not cond:
        FAIL.append(label)
    return cond


def near(got, want, share):
    return abs(got - want) <= share * abs(want)


def test_the_table():
    print("the species table")
    rows = perbeat.species()
    flight = [row["flight"] for row in rows]
    check(len(rows) == 86 and flight.count("continuous") == 64 and flight.count("bursts") == 22,
          "86 species: 64 that flap without pause and 22 that flap in bursts", f"{len(rows)}")
    check(len({row["species"] for row in rows}) == len(rows), "no species twice")
    check(all(row["airspeed_m_s"] > 0 and row["span_m"] > 0 and 0 < row["beat_sea_level_hz"] <= row["beat_hz"] * 1.001
              for row in rows), "every row has an airspeed, a span and a beat, the sea-level beat no higher than the observed")
    buzzard = {row["species"]: row for row in rows}["Buteo buteo"]
    check((buzzard["beat_hz"], buzzard["beat_sea_level_hz"], buzzard["beat_source"]) == (3.5, 3.4, "B")
          and [row["beat_source"] for row in rows].count("P") == 3,
          "Bruderer's rows for a subspecies count with the species: the buzzard beats at 3.5 Hz (3.4 at sea level), "
          "the median of his three rows, and 3 species are left with Pennycuick 2001's beat",
          f"{buzzard['beat_hz']}, {buzzard['beat_sea_level_hz']}, {buzzard['beat_source']}")
    a = perbeat.spans_per_beat(rows)
    scatter = float(np.log10(a).std(ddof=1))
    check(near(np.median(a), 3.28, 0.005), "the median is 3.28 wingspans a wingbeat", f"{np.median(a):.3f}")
    check(near(scatter, 0.096, 0.02), "species differ by a factor of 1.25 (0.096 in the logarithm)",
          f"{scatter:.4f}, a factor of {10 ** scatter:.3f}")
    check(2.05 < a.min() < 2.15 and 5.45 < a.max() < 5.55, "from 2.1 to 5.5", f"{a.min():.2f} to {a.max():.2f}")
    kinds = {k: float(np.median(a[[f == k for f in flight]])) for k in ("continuous", "bursts")}
    check(near(kinds["continuous"], 3.27, 0.005) and near(kinds["bursts"], 3.28, 0.005),
          "the same for both kinds of flight: 3.27 and 3.28", f"{kinds['continuous']:.3f}, {kinds['bursts']:.3f}")
    raw = float(np.median(perbeat.spans_per_beat(rows, sea_level=False)))
    check(near(raw, 3.18, 0.005), "3.18 on the beat as observed", f"{raw:.3f}")
    alone = float(np.log10([row["airspeed_m_s"] / row["span_m"] for row in rows]).std(ddof=1))
    check(near(alone, 0.288, 0.02) and alone > 2.9 * scatter,
          "speed over span alone scatters three times as much, so the beat is what ties them", f"{alone:.4f}")


def test_the_added_species():
    print("the species added to the table (bird_beat_table_added.csv)")
    table, added, rows = perbeat.species(), perbeat.species(perbeat.ADDED), perbeat.joined()
    names = [row["species"] for row in rows]
    check(len(added) == 49 and len(rows) == 135 and len(set(names)) == 135,
          "49 species added, 135 in all, none twice", f"{len(added)}, {len(rows)}, {len(set(names))}")
    check(all(row["airspeed_m_s"] > 0 and row["span_m"] > 0 and row["beat_hz"] > 0 and row["beat_sea_level_hz"] > 0
              and row["flight"] in ("continuous", "bursts") and row["airspeed_source"] in ("BB", "P90", "P96", "A")
              for row in added), "every added row has a speed, a span, a beat, a kind of flight and a source")
    check(rows[:86] == [dict(row, airspeed_source="A", flap_glide="", bb_status="") for row in table],
          "the table's own 86 rows come through unchanged")
    by = {row["species"]: row for row in added}

    def ratio(name):
        row = by[name]
        return row["airspeed_m_s"] / (row["beat_sea_level_hz"] * row["span_m"])

    # Pennycuick prints the ratio himself (1990 Table 3, 1996 Table 2), so his rows must give it back
    printed = {"Pelecanus occidentalis": 1.49, "Fratercula arctica": 3.50, "Tachycineta bicolor": 4.06,
               "Diomedea exulans": 2.00, "Oceanites oceanicus": 3.43}
    check(all(abs(ratio(s) - h) <= 0.03 for s, h in printed.items()),
          "Pennycuick's rows give back the ratio he printed, to 0.03",
          ", ".join(f"{ratio(s):.2f}" for s in printed))
    # a beat is the median of a species' Bruderer rows: two rows printed 4.7 and 5.6 (Falco pelegrinoides), 2.7 and 3.2
    check(by["Falco pelegrinoides"]["beat_sea_level_hz"] == 5.15 and by["Larus cachinnans"]["beat_sea_level_hz"] == 2.95,
          "a species' beat is the median of its Bruderer rows: 5.15 and 2.95")
    # where Alerstam lists a species, its airspeed and span are used, as in the table
    check(by["Rissa tridactyla"]["airspeed_m_s"] == 13.1 and by["Rissa tridactyla"]["span_m"] == 0.96
          and by["Rissa tridactyla"]["airspeed_source"] == "A",
          "Alerstam's airspeed and span where it lists the species (kittiwake 13.1 m/s, 0.96 m)")
    # and where it lists them under older names: Egretta alba and Hirundo rupestris
    egret, martin = by["Casmerodius albus"], by["Ptyonoprogne rupestris"]
    check((egret["airspeed_m_s"], egret["span_m"], martin["airspeed_m_s"], martin["span_m"]) == (10.2, 1.44, 9.9, 0.32)
          and egret["airspeed_source"] == martin["airspeed_source"] == "A",
          "and under its older names (great egret 10.2 m/s and 1.44 m, crag martin 9.9 m/s and 0.32 m)")
    # the two letters: Pennycuick 1990's flap-gliding A to F on his 1990 rows only, Bruderer & Boldt's M/m/R/? on theirs
    p90 = [row for row in added if row["beat_source"] == "P90"]
    bb = [row for row in added if row["beat_source"] == "B"]
    check(all(row["flap_glide"] in "ABCDEF" and row["flap_glide"] for row in p90)
          and not any(row["flap_glide"] for row in added if row["beat_source"] != "P90")
          and by["Pelecanus occidentalis"]["flap_glide"] == "F" and by["Rissa tridactyla"]["flap_glide"] == "A",
          "Pennycuick's flap-gliding letter on each of his 1990 rows and no other (brown pelican F, kittiwake A)")
    status = [row["bb_status"] for row in bb]
    check(all(status) and not any(row["bb_status"] for row in added if row["beat_source"] != "B")
          and (status.count("M"), status.count("R"), status.count("?")) == (1, 8, 5)
          and by["Ptyonoprogne rupestris"]["bb_status"] == "M",
          "Bruderer & Boldt's letter on each of theirs: only the crag martin, the one Alerstam lists, is M; 8 R, 5 ?",
          f"{status.count('M')} M, {status.count('R')} R, {status.count('?')} ?")
    ef = perbeat.spans_per_beat([row for row in p90 if row["flap_glide"] in "EF"])
    ab = perbeat.spans_per_beat([row for row in p90 if row["flap_glide"] in "AB"])
    check(len(ef) == 9 and near(np.median(ef), 2.03, 0.005) and near(np.median(ab), 2.77, 0.005),
          "the 9 birds Pennycuick saw flap-gliding most (E, F) read lower: 2.03, against 2.77 for A and B",
          f"{len(ef)}, {np.median(ef):.3f}, {np.median(ab):.3f}")
    a, b = np.median(perbeat.spans_per_beat(rows)), np.median(perbeat.spans_per_beat(perbeat.joined(pennycuick=False)))
    check(near(a, 3.21, 0.005) and near(b, 3.30, 0.005),
          "joined, the median is 3.21; without Pennycuick's 1990 and 1996 birds, 3.30", f"{a:.3f}, {b:.3f}")
    pen = np.median(perbeat.spans_per_beat([row for row in added if row["beat_source"] in ("P90", "P96")]))
    check(pen < np.median(perbeat.spans_per_beat(table)) - 0.4, "Pennycuick's birds read lower than the table's",
          f"{pen:.2f}")


def test_the_ratio_in_a_video():
    print("the ratio in a video")
    check(near(perbeat.widths_per_beat(72, 5, 5.93), 2.43, 0.003), "72 px/s over 5 px at 5.93 Hz is 2.43",
          f"{perbeat.widths_per_beat(72, 5, 5.93):.3f}")
    check(perbeat.widths_per_beat(0, 3, 6) == 0.0, "an object that holds its place reads zero")
    for bad in ((10, 0, 5), (10, 3, 0), (-1, 3, 5), (float("nan"), 3, 5)):
        try:
            perbeat.widths_per_beat(*bad)
            check(False, f"refuses {bad}")
        except ValueError:
            check(True, f"refuses {bad}")


def test_seen_from_straight_below():
    print("known answer: seen from straight below, with no wind")
    got = perbeat.read_through_a_camera(elevation=(90, 90), wind=0.0, stroke=(1, 1), body=(0.1, 0.1), fit=1.0, n=20_000)
    worst = float(np.abs(got["r"] / got["species_ratio"] - 1).max())
    check(worst < 1e-9, "every bird reads its own species' ratio, whatever its heading", f"worst miss {worst:.1e}")
    check(near(np.median(got["r"]), 3.28, 0.02), "and the median read is the table's", f"{np.median(got['r']):.3f}")


def test_seen_from_an_aircraft_overhead():
    print("known answer: seen from an aircraft overhead, with no wind")
    rows, V = perbeat.species(), 80.0
    got = perbeat.read_through_a_camera(elevation=(90, 90), own_speed=V, wind=0.0, stroke=(1, 1), body=(0.1, 0.1),
                                        fit=1.0, n=50_000, rows=rows)
    U, per = got["airspeed"], got["beat"] * got["width"]              # the width is the span here
    lo, hi = (V - U) / per, (V + U) / per
    check(bool(np.all(got["r"] >= lo * (1 - 1e-9)) and np.all(got["r"] <= hi * (1 + 1e-9))),
          "every reading lies between the two speeds' difference and their sum, over span times beat")
    place = (got["r"] - lo) / (hi - lo)
    check(place.min() < 0.01 and place.max() > 0.99, "and the readings reach both ends, by the bird's heading",
          f"{place.min():.4f} to {place.max():.4f} of the way")
    check(bool(np.all(got["r"] > 2 * got["species_ratio"])),
          "a slow bird under a fast aircraft reads more than twice its own ratio, every time")
    still = perbeat.read_through_a_camera(elevation=(90, 90), own_speed=0.0, wind=0.0, stroke=(1, 1), body=(0.1, 0.1),
                                          fit=1.0, n=50_000, rows=rows)
    check(float(np.abs(still["r"] / still["species_ratio"] - 1).max()) < 1e-9, "at no speed of its own the camera adds nothing")


def test_the_still_camera_band():
    print("the band for a camera that stands still: the notes' numbers, from the beat as observed")
    rows = perbeat.species()
    want = {(10, 50): {1: 0.86, 5: 1.35, 16: 2.09, 50: 3.86, 84: 6.7, 95: 9.0, 99: 11.9}, (0, 15): {5: 0.59}, (50, 90): {5: 2.26}}
    for elevation, numbers in want.items():
        got = perbeat.band(elevation=elevation, sea_level=False, rows=rows)
        check(all(near(got[p], v, 0.04) for p, v in numbers.items()), f"looking {elevation[0]} to {elevation[1]} degrees from level",
              ", ".join(f"{p} %: {got[p]:.2f} for {v:g}" for p, v in numbers.items()))
    windy = perbeat.band(wind=1.0, sea_level=False, rows=rows)
    check(near(windy[5], 1.12, 0.04), "wind up to the bird's own airspeed lowers the 5 % point to 1.12", f"{windy[5]:.2f}")
    a, b = perbeat.band(rows=rows, n=100_000, seed=3), perbeat.band(rows=rows, n=100_000, seed=3)
    check(a == b, "the same seed gives the same band")
    c = perbeat.band(rows=rows, n=400_000, seed=4)
    d = perbeat.band(rows=rows, n=400_000, seed=5)
    check(all(near(c[p], d[p], 0.02) for p in (5, 50, 95)), "and another seed moves the 5, 50 and 95 % points by under 2 %",
          ", ".join(f"{c[p]:.2f}/{d[p]:.2f}" for p in (5, 50, 95)))


def test_the_band_from_an_aircraft():
    print("the band from an aircraft")
    rows = perbeat.species()
    tops = [perbeat.band(own_speed=v, rows=rows, n=200_000)[95] for v in (0, 20, 40, 80, 120)]
    check(all(y > x for x, y in zip(tops, tops[1:])), "the 95 % point rises with the aircraft's speed",
          ", ".join(f"{t:.1f}" for t in tops))
    mids = [perbeat.band(own_speed=v, rows=rows, n=200_000)[50] for v in (0, 80)]
    check(mids[1] > 3 * mids[0], "at 80 m/s the middle of the band is more than three times a still camera's",
          f"{mids[0]:.2f} and {mids[1]:.2f}")
    got = perbeat.read_through_a_camera(own_speed=80.0, rows=rows, n=200_000)
    check(bool(np.all(got["speed"] <= 80.0 + 1.5 * got["airspeed"] + 1e-9)),
          "no speed across the line of sight is over the aircraft's plus the bird's plus the wind's")
    check(bool(np.isfinite(got["r"]).all() and (got["r"] >= 0).all()), "every reading is a number, zero or more")


def test_the_smear():
    print("known answer: the smear table, drawn again through the fit the flyer widths come from")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import perbeat_smear
    table = dict(perbeat.SMEAR)
    for u in (0.3, 1.0, 2.0):
        got = perbeat_smear.growth(u)
        check(near(got, table[u], 0.02), f"a tail {u:g} times the rod's length makes it read {table[u]:.3f} of itself",
              f"drawn {got:.3f}")
    check(near(float(perbeat.smeared(1.0, 0.0)), 1.0, 1e-12) and float(perbeat.smeared(2.0, 1.0)) == 2 * table[0.5],
          "no tail adds nothing, and the table scales with the rod")
    tiny = perbeat.smeared(np.array([1e-9, 0.0]), np.array([0.5, 0.5]))
    check(bool(np.isfinite(tiny).all() and abs(tiny[0] - tiny[1]) < 1e-6), "a rod of no length still reads its tail",
          f"{tiny[0]:.3f} and {tiny[1]:.3f}")
    rows = perbeat.species()
    a = perbeat.read_through_a_camera(rows=rows, n=100_000)
    b = perbeat.read_through_a_camera(rows=rows, n=100_000, tau=0.0)
    c = perbeat.read_through_a_camera(rows=rows, n=100_000, tau=0.0076)
    check(bool(np.array_equal(a["r"], b["r"])), "with no time constant the reading is as before, bird for bird")
    check(bool(np.all(c["r"] <= a["r"] + 1e-12)), "a time constant only lowers the reading, bird for bird")
    body = dict(rows=rows, n=100_000, span_shown=0.0)
    top = [perbeat.band((95,), tau=t, **body)[95] for t in (0.0, 0.0076, 0.0167)]
    check(top[0] > top[1] > top[2], "and it lowers the body's top more as it grows (none, 7.6 ms, one frame at 60 fps)",
          ", ".join(f"{t:.2f}" for t in top))


def test_the_share_of_the_span():
    print("the share of the span a camera shows, and the band's two ends")
    rows = perbeat.species()
    a = perbeat.read_through_a_camera(rows=rows, n=100_000, span_shown=0.0)
    b = perbeat.read_through_a_camera(rows=rows, n=100_000, stroke=(0, 0))
    check(bool(np.array_equal(a["r"], b["r"])), "a share of 0 is the body alone, as stroke=(0, 0) gave it")
    c = perbeat.read_through_a_camera(rows=rows, n=100_000, span_shown=1.0)
    d = perbeat.read_through_a_camera(rows=rows, n=100_000)
    check(bool(np.array_equal(c["r"], d["r"])), "and a share of 1 is the band as before")
    e = perbeat.read_through_a_camera(rows=rows, n=100_000, span_shown=0.5)
    check(bool(np.all(c["r"] <= e["r"] + 1e-12) and np.all(e["r"] <= a["r"] + 1e-12)),
          "a share between them reads between them, bird for bird")
    for bad in (-0.1, 1.5, (0.6, 0.4)):
        try:
            perbeat.read_through_a_camera(rows=rows, n=10, span_shown=bad)
            check(False, f"refuses a share of {bad}")
        except ValueError:
            check(True, f"refuses a share of {bad}")
    ends = perbeat.limits(rows=rows, n=200_000, wings=0.0)
    span, body = perbeat.band((5, 95), rows=rows, n=200_000), perbeat.band((5, 95), rows=rows, n=200_000, span_shown=0.0)
    check(ends["low"] == span[5] and near(ends["high"], body[95], 1e-9),
          "with wings that do not show, the bottom is the span's 5 % point and the top the body's 95 %",
          f"{ends['low']:.2f} and {ends['high']:.2f}")
    one = perbeat.limits(rows=rows, n=200_000, span_shown=1.0)
    check(one["low"] == span[5] and one["high"] == span[95], "and a camera that earned one share uses it at both ends")
    tops = [perbeat.limits(rows=rows, n=200_000, wind=w)["high"] for w in (0.0, 0.5, 1.0)]
    check(tops[0] < tops[1] < tops[2], "the top rises with the wind", ", ".join(f"{t:.1f}" for t in tops))


def test_the_least_a_fit_reads_of_a_cross():
    print("wings and body drawn as a cross: the least the fit reads, and the band's top")
    at = np.array([0.0, 0.1, 0.4, 0.95, 3.0, 50.0])
    for w in (0.0, 0.3, 1.0):
        got = perbeat.least_read(at, w)
        check(bool(got[0] == 1 and np.all(np.diff(got) <= 1e-12) and got[-1] >= 0.5),
              f"wings {w:g} as bright as the body: no span leaves the body, and more span can only read less", f"{got.round(3)}")
    check(bool(np.all(np.diff([float(perbeat.least_read(1.0, w)) for w in np.linspace(0, 1, 21)]) <= 1e-12)),
          "and brighter wings can only read less")
    for bad in (-0.1, 1.1):
        try:
            perbeat.least_read(1.0, bad)
            check(False, f"refuses a brightness of {bad}")
        except ValueError:
            check(True, f"refuses a brightness of {bad}")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import perbeat_smear
    # crosses the table was not made from: no fit reads under it
    rng = np.random.default_rng(20261220)
    worst = np.inf
    for _ in range(16):
        L, q, w, blur = rng.uniform(4, 14), rng.uniform(0.05, 1.6), rng.uniform(0.05, 1.0), rng.uniform(0.5, 2.0)
        smear = rng.choice([0.0, rng.uniform(0, 1)]) * L
        worst = min(worst, perbeat_smear.crossed(L, q, w, blur, smear, n=81) / float(perbeat.least_read(q, w)))
    check(worst > 0.99, "16 crosses drawn at random, half with a tail, read no less than the table says", f"the lowest {worst:.3f} of it")
    got, want = perbeat_smear.crossed(16, 1.0, 1.0, 0.5), float(perbeat.least_read(1.0, 1.0))
    check(near(got, want, 0.01), "and the cross of two equal thin rods reads it", f"{got:.3f} against {want:.3f}")
    rows = perbeat.species()
    body = perbeat.read_through_a_camera(rows=rows, n=100_000, span_shown=0.0)["r"]
    tops = [perbeat.limits(rows=rows, n=200_000, wings=w)["high"] for w in (0.0, 0.25, 0.5, 1.0)]
    check(tops[0] < tops[1] < tops[2] < tops[3] and perbeat.limits(rows=rows, n=200_000)["high"] == tops[3],
          "the top rises with the wings' brightness, and the default is the highest", ", ".join(f"{t:.1f}" for t in tops))
    for w in (0.25, 1.0):
        r = perbeat.read_through_a_camera(rows=rows, n=100_000, wings=w)["r"]
        check(bool(np.all(r >= body - 1e-9)), f"wings {w:g}: no bird reads lower than its body alone, bird for bird")


def test_the_flanks_the_top_must_cover():
    print("the two flanks of the body's top: the numbers in the reply on issue #4, from the 86")
    rows = perbeat.species()
    drawn = dict(rows=rows, n=400_000, span_shown=0.0)
    top = float(np.percentile(perbeat.read_through_a_camera(**drawn)["r"], 99))
    windy = perbeat.read_through_a_camera(wind=1.0, seed=2, **drawn)["r"]
    half = 2 * perbeat.read_through_a_camera(seed=3, **drawn)["r"]
    half_span = 2 * perbeat.read_through_a_camera(rows=rows, n=400_000, seed=4)["r"]
    for got, want, what in (((windy > top).mean(), 0.05, "wind up to the bird's airspeed puts 5 %"),
                            ((half > top).mean(), 0.37, "a beat read at half the wingbeat puts 37 %"),
                            ((half_span > top).mean(), 0.07, "and 7 % with the span as the width")):
        check(near(100 * got, 100 * want, 0.1), f"{what} above the body's 99 % point", f"{100 * got:.1f} %")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{'ALL PASS' if not FAIL else f'{len(FAIL)} FAILED: ' + ', '.join(FAIL)}")
    sys.exit(1 if FAIL else 0)
