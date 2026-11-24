"""Checks for `mcdonald audio`: planted tones come back as what they are -- a four-bladed propeller with its second
tone, a six-bladed one heard as a single line, a supply as a clock, the codec's frames as the codec -- and what is not
there is not found: noise gives no tones, a wandering series is neither a propeller nor a supply, a lone line near a
blade-pass without its second tone is no reading, and silence is NO POWER. What the window says of it is plain
(`plainly`). Portable: no video data.

    python3 tests/test_audio.py
"""
import json
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
from mcdonald import audio as A  # noqa: E402
import traffic  # noqa: E402 -- the binomial zone for checks on drawn data (E20)

RNG = np.random.default_rng(20261016)
FAIL = []
FS = A.FS


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}")
    if not cond:
        FAIL.append(label)
    return cond


def tones(parts, seconds=20.0, noise=1.0, fs=FS, wander=0.0):
    """Noise plus sinusoids [(hz, amplitude)]; `wander` frequency-modulates every tone by that share, slowly."""
    t = np.arange(int(seconds * fs)) / fs
    x = RNG.normal(0, noise, len(t))
    for hz, amp in parts:
        if wander:
            dev = wander * hz * np.sin(2 * np.pi * 0.11 * t + RNG.uniform(0, 6.3))
            phase = 2 * np.pi * np.cumsum(hz + dev) / fs
        else:
            phase = 2 * np.pi * hz * t + RNG.uniform(0, 6.3)
        x += amp * np.sin(phase)
    return x.astype(np.float32)


def read(x, fps=None, rate=48000):
    ls, used, res, peaks = A.lines(x)
    fams, ls = A.families(ls, rate, fps, peaks, used)
    return ls, fams


def test_a_four_bladed_propeller_in_flight():
    """PR117's case: 67.75 Hz and its harmonics, with the T56's second tone at 8.13x."""
    print("a four-bladed propeller in flight, with its second tone")
    F = 67.75
    x = tones([(F, 0.30), (2 * F, 0.20), (3 * F, 0.12), (4 * F, 0.08), (8.129 * F, 0.10)])
    ls, fams = read(x)
    s = fams["series"]
    check(len(s) == 1 and abs(s[0]["f0_hz"] - F) < 0.05, "one series, on the blade-pass",
          ", ".join(f"{q['f0_hz']:.3f}" for q in s))
    p = s[0]["propeller"] if s else None
    m = p["matches_in_flight"] if p else []
    ids = [q for q in m if q.get("identified")]
    check(len(ids) == 1 and ids[0]["airframe"].startswith("C-130 with T56") and all(q["blades"] == 4 for q in m),
          "it is the four-bladed T56 airframe in flight",
          f"{[(q['airframe'][:6], q['identified']) for q in m]}")
    m = ids or m
    c = m[0]["companion"] if m else None
    check(c is not None and c["found_hz"] and abs(c["ratio_heard"] - 8.129) < 0.01, "and its second tone is found at 8.13x",
          f"{c}")
    check(p and any("C-130J" in g["airframe"] for g in p["within_ground_range_of"]),
          "the C-130J on the ground is named as the case a phase of flight must exclude")
    check(p and {a["blades"] for a in p["allows"]} >= {3, 4, 6}, "every blade count the series allows is listed")


def test_a_six_bladed_propeller_heard_alone():
    """An AC-130J in flight: 102 Hz with harmonics too weak for a series; read as the J only with its second tone."""
    print("a six-bladed propeller heard as a single line")
    x = tones([(102.06, 0.25), (550.12, 0.12)])
    ls, fams = read(x)
    check(len(fams["single"]) == 1 and fams["single"][0]["airframe"].startswith("C-130J"),
          "with its second tone at 5.39x it is read as the C-130J", f"{[m['airframe'][:6] for m in fams['single']]}")
    x = tones([(102.06, 0.25)])
    ls, fams = read(x)
    check(not fams["single"] and len(fams["near"]) == 1, "without it, the same line is only near: no reading")
    x = tones([(103.2, 0.25), (5.39 * 103.2, 0.12)])           # +1.2 %: outside the lone line's 0.75 %
    ls, fams = read(x)
    check(not fams["single"], "a lone line 1.2% off is not read as the airframe even with a tone at the ratio")


def test_the_codecs_frames_are_the_codec():
    """AAC's frame products (multiples of 46.875 Hz at 48 kHz) look like machinery and must be named first."""
    print("the codec's frames are the codec")
    fr = 48000 / 1024
    x = tones([(k * fr, 0.15) for k in (2, 3, 4, 5)], noise=0.5)
    ls, fams = read(x)
    c = fams["codec"]
    check(len(c) == 1 and c[0]["sample_rate"] == 48000 and c[0]["this_files_rate"], "one family, at the file's own rate",
          ", ".join(q["what"] for q in c))
    check(not fams["series"] and not fams["single"], "and no series or propeller is made of its lines")
    x = tones([(k * 44100 / 1024, 0.15) for k in (2, 3, 5)], noise=0.5)
    ls, fams = read(x)
    check(any(q["sample_rate"] == 44100 and not q["this_files_rate"] for q in fams["codec"]),
          "a family at another rate is an earlier encode")


def test_a_supply_is_a_clock():
    """PR113's 60-Hz mains (60.011 Hz, odd harmonics) and PR107's 400-Hz bus (399.7 Hz) give their fundamentals."""
    print("a supply is a clock")
    x = tones([(k * 60.011, 0.2 / k ** 0.5) for k in (1, 3, 5, 7, 9)])
    ls, fams = read(x)
    m = fams["mains"]
    check(m is not None and m["nominal_hz"] == 60.0 and abs(m["f0_hz"] - 60.011) < 0.01, "the mains, at its frequency",
          f"{m and m['f0_hz']}")
    check(m is not None and m["speed_range"][0] < 60.011 / 60 < m["speed_range"][1], "and the clip's speed range holds it")
    x = tones([(399.7, 0.15), (3 * 399.7, 0.15), (5 * 399.7, 0.1)])
    ls, fams = read(x)
    b = fams["bus"]
    check(b is not None and abs(b["f0_hz"] - 399.7) < 0.05, "the aircraft's 400-Hz power, at its frequency", f"{b and b['f0_hz']}")


def test_what_wanders_is_neither():
    """PR107's lines near 100, 200, 300 Hz wander by tenths of a hertz: neither mains nor a governed propeller."""
    print("what wanders is neither a supply nor a propeller")
    x = tones([(99.8, 0.3), (199.6, 0.2), (299.4, 0.15)], wander=0.004)
    ls, fams = read(x)
    check(fams["mains"] is None, "not mains")
    check(all(s["propeller"] is None for s in fams["series"]), "and no propeller reading",
          f"{[(s['f0_hz'], s['steady']) for s in fams['series']]}")


def test_noise_gives_nothing():
    """The false-alarm rate: twenty records of noise alone, 20 s each, give no tones at all -- held, record by record, to a
    stated 1 % (a judgement: the line test states no rate of its own) by the binomial zone (E20)."""
    print("noise gives nothing")
    n, k = 0, 0
    for _ in range(20):
        ls, used, res, peaks = A.lines(tones([], seconds=20.0))
        n += len(ls)
        k += bool(ls)
    traffic.rate(check, "no steady tone in records of noise (1 % of them stated)", k, 20, 0.01, f"{n} tones in {k} of 20 records")


def test_a_short_record_is_read_coarsely():
    """PR119 is 2.8 s: three half-length windows, a coarser resolution, the tone still found."""
    print("a short record is read coarsely")
    x = tones([(67.8, 0.4)], seconds=2.8)
    starts, w = A.windows(len(x))
    check(len(starts) == 3 and w == len(x) // 2, "three half-length windows", f"{len(starts)} of {w / FS:.2f} s")
    ls, used, res, peaks = A.lines(x)
    check(any(abs(L["hz"] - 67.8) < 0.5 for L in ls), "and the tone is found", f"{[L['hz'] for L in ls]}")


def test_the_fold():
    """67.75 Hz at 30 frames a second sits at 7.75 Hz, where birds beat; at 29.97, 7.81."""
    print("the heard rhythms folded through the frame rate")
    fields = dict(families=dict(series=[dict(f0_hz=67.75, steady=True, members=[dict(k=1, hz=67.75)])]))
    a30 = [d["hz"] for d in A.lookalike_entries(fields, 30.0)]
    a2997 = [d["hz"] for d in A.lookalike_entries(fields, 30000 / 1001)]
    check(7.75 in a30, "7.75 Hz at 30 frames a second", f"{a30}")
    check(any(abs(h - 7.81) < 0.01 for h in a2997), "7.81 Hz at 29.97", f"{a2997}")


def test_what_looks_like_an_airframe_but_is_not():
    """The traps the corpus pass found: the mains' sidebands (Apollo 14's tapes: 60.15 -+ 7.5 Hz, the upper one at
    67.7, with a tone at its 8.13x) are no T56; a hum that wanders is no clock; odd harmonics only (PR111's 243.78)
    are an electrical waveform; two encodes' frame products mix (PR36: 187.5 - 86.13 = 101.37); a series 3 % from
    60 Hz (Apollo 12's 58.07) may be retimed mains; and 2x and 6x 29.97 without 29.97 are not the frame rate."""
    print("what looks like an airframe, a clock or a machine, and is not")
    m = 60.146
    x = tones([(m, 0.4), (3 * m, 0.2), (m - 7.52, 0.15), (m + 7.52, 0.15), (8.129 * (m + 7.52), 0.08)])
    ls, fams = read(x)
    check(fams["sidebands"] and not fams["single"] and not any((s.get("propeller") or {}).get("matches_in_flight") for s in fams["series"]),
          "the mains' sidebands are labelled, and no airframe is read from them",
          f"{[(sb['harmonic_hz'], sb['offset_hz']) for sb in fams['sidebands']]}; single {len(fams['single'])}")
    x = tones([(60.06, 0.4), (60.06 - 7.5, 0.12), (60.06 + 7.5, 0.18), (8.129 * (60.06 + 7.5), 0.08)])
    ls, fams = read(x)
    check(not fams["single"] and not any(q.get("identified") for s in fams["series"] for q in (s.get("propeller") or {}).get("matches_in_flight", [])),
          "with only the hum's fundamental heard, its sidebands are still no airframe (the planted-tone study's case)",
          f"sidebands {[(sb['harmonic_hz'], sb['offset_hz'], sb.get('mirror_as')) for sb in fams['sidebands']]}")
    x = tones([(60.1, 0.5), (180.3, 0.2)], wander=0.006)
    ls, fams = read(x)
    check(fams["mains"] is None and fams["hum"] is not None, "a wandering hum near 60 Hz is hum through a transport, not a clock",
          f"{fams['hum']}")
    x = tones([(k * 243.78, 0.3 / k) for k in (1, 3, 5, 7)])
    ls, fams = read(x)
    s, c = fams["series"], fams.get("clocks") or []
    check((len(s) == 1 and s[0]["odd_only"] and s[0]["propeller"] is None and not c)
          or (not s and len(c) == 1 and c[0]["odd_only"] and c[0]["kind"] == "electronic"),
          "odd harmonics only: an electrical waveform, no propeller (held as a crystal holds it: an electronic clock)",
          f"series {[q['f0_hz'] for q in s]}, clocks {[(q['f0_hz'], q['kind'], q['signs']) for q in c]}")
    fr1, fr2 = 46.875, 44100 / 1024
    x = tones([(k * fr1, 0.2) for k in (2, 3, 4, 5)] + [(2 * fr2, 0.15), (4 * fr1 - 2 * fr2, 0.15), (fr1 + 2 * fr2, 0.15),
                                                        (5 * fr1 - 2 * fr2, 0.15)], noise=0.5)
    ls, fams = read(x)
    cc = fams.get("codec_cross") or []
    check(len(cc) == 1 and cc[0]["sample_rate"] == 44100 and all(L["is"] for L in ls),
          "an earlier 44.1-kHz encode's products mixed with the 48-kHz frames are named, and nothing is left over",
          f"{[c['what'] for c in cc]}; unexplained {[L['hz'] for L in ls if not L['is']]}")
    x = tones([(58.07, 0.4), (116.14, 0.2), (174.21, 0.15)])
    ls, fams = read(x)
    s = fams["series"]
    check(len(s) == 1 and s[0]["mains_if"] and abs(s[0]["mains_if"]["speed"] - 0.968) < 0.002,
          "a steady series 3 % below 60 Hz is offered as mains retimed (0.968 of real speed)", f"{s and s[0].get('mains_if')}")
    x = tones([(59.94, 0.3), (179.82, 0.2)])
    ls, fams = read(x, fps=30000 / 1001)
    check(fams["frame"] is None, "2x and 6x 29.97 Hz without 29.97 are not the video's frame rate")


def test_a_blade_pass_alone_identifies_nothing():
    """An MQ-9 heard from the ground hums over a T56's 68 Hz with its own second tone at 9.00x: the blade-pass matches,
    but without the T56's 8.13x tone nothing is identified. An H-60's rotors (17.23 Hz, tail at 4.61x) are identified."""
    print("a blade-pass alone identifies nothing; a rotor with its tail rotor does")
    F = 68.0
    x = tones([(F, 0.3), (2 * F, 0.2), (3 * F, 0.12), (9.0 * F, 0.1)])
    ls, fams = read(x)
    m = [q for s in fams["series"] for q in (s.get("propeller") or {}).get("matches_in_flight", [])]
    check(m and not any(q["identified"] for q in m) and not fams["single"],
          "the T56's blade-pass with a 9.00x tone matches but is not identified", f"{[(q['airframe'][:6], q['identified']) for q in m]}")
    x = tones([(k * 17.23, 0.3 / k ** 0.5) for k in (1, 2, 3, 4)] + [(79.45, 0.2)])
    ls, fams = read(x)
    m = [q for s in fams["series"] for q in (s.get("propeller") or {}).get("matches_in_flight", [])]
    check(any(q["airframe"].startswith("H-60") and q["identified"] for q in m),
          "an H-60's main rotor with its tail rotor at 4.61x is identified", f"{[(q['airframe'][:6], q['identified']) for q in m]}")


# the trade's words the window does not use (tests/test_gui.py's TRADE_WORDS, and this tool's own)
def test_the_field_rate_is_not_the_mains():
    """An NTSC chain's sync buzz -- the frame rate, 29.97 Hz, and its comb, the 59.94-Hz field rate among it -- is the
    video's, not 60-Hz mains, though a 4-s window cannot part 59.94 from 60.00 (AARO's 2004 FLIR video). With mains
    beside it, the whole record parts them (PR113: 59.944 and 60.011)."""
    print("the field rate is not the mains")
    fr = 30 / 1.001
    comb = [(fr, 0.15), (2 * fr, 0.2), (3 * fr, 0.12), (4 * fr, 0.12), (6 * fr, 0.1), (8 * fr, 0.1)] + \
           [(2 * k * fr, 0.08) for k in range(5, 20)]
    x = tones(comb, seconds=60.0)
    ls, fams = read(x, fps=30.0)
    A.refine(x, fams)
    f = fams["frame"]
    check(f is not None and f["ntsc"] and f["field_hz"] and abs(f["field_hz"] - 59.940) < 0.005 and len(f["members"]) >= 15,
          "the video's frame comb at 29.97 under a tag of 30, with its field rate", f"{f and (f['hz'], f['field_hz'], len(f['members']))}")
    check(fams["mains"] is None and fams["hum"] is None, "and no mains", f"{fams['mains'] and fams['mains']['f0_hz']}")
    x = tones(comb + [(k * 60.011, 0.12) for k in (1, 3, 5, 7, 9)], seconds=60.0)
    ls, fams = read(x, fps=30.0)
    A.refine(x, fams)
    m = fams["mains"]
    check(m is not None and abs(m["f0_hz"] - 60.011) < 0.004 and fams["frame"] is not None,
          "mains beside it: the whole record gives each its own frequency", f"{m and (m.get('f0_hz_4s'), m['f0_hz'])}")
    x = tones([(k * fr * 2, 0.15) for k in (1, 2, 3)], seconds=30.0)
    ls, fams = read(x)
    A.refine(x, fams)
    m = fams["mains"]
    check(m is not None and m["field_rate_if"], "with no video to say, 59.94 is offered as mains or the field rate",
          f"{m and (m['f0_hz'], m['field_rate_if'])}")


def test_two_supplies_and_the_pulldown():
    """Two 400-Hz supplies 0.2 Hz apart are one line in a 4-s window and two in the whole record (PR107: 399.60 and
    399.82); a bus at 400/1.001 is said to be either a supply there or 400.000 heard 0.1 % slow (an NTSC pull-down),
    and one at 400.000 is not."""
    print("two supplies, and the pull-down")
    x = tones([(k * 400 / 1.001, 0.15) for k in range(1, 11)] + [(k * 399.818, 0.1) for k in (1, 4, 5, 6, 10)], seconds=60.0)
    ls, fams = read(x)
    A.refine(x, fams)
    b = fams["bus"]
    r = (b or {}).get("refined") or {}
    f0s = sorted([b and b["f0_hz"], (r.get("second") or {}).get("f0_hz")], key=lambda v: v or 0)
    check(b is not None and r.get("second") and abs(f0s[0] - 399.600) < 0.005 and abs(f0s[1] - 399.818) < 0.005,
          "two supplies, each at its own frequency", f"{f0s}")
    pd = r.get("pulldown_if") if abs(b["f0_hz"] - 399.6) < 0.01 else None
    check(pd is not False, "the one at 400/1.001 is offered as a pull-down", f"{r.get('ppm_from_pulldown')}")
    x = tones([(k * 400.0, 0.15) for k in range(1, 11)], seconds=60.0)
    ls, fams = read(x)
    A.refine(x, fams)
    r = ((fams["bus"] or {}).get("refined")) or {}
    check(fams["bus"] is not None and not r.get("pulldown_if") and not r.get("second") and abs(fams["bus"]["f0_hz"] - 400.0) < 0.003,
          "a bus at 400.000: one supply, no pull-down", f"{fams['bus'] and fams['bus']['f0_hz']}, {r.get('ppm_from_pulldown')}")


def test_a_bus_on_the_field_comb_is_only_possible():
    """3 x 400/1.001 = 20 x 59.94: where the video's field comb is heard, a bus's 3rd, 6th and 9th harmonics are the
    comb's lines too. A line on two combs is evidence for neither, so a bus left with its 5th and 10th is possible,
    not shown (PR113)."""
    print("a bus on the field comb is only possible")
    fr = 30 / 1.001
    comb = [(fr, 0.15), (2 * fr, 0.2), (3 * fr, 0.12), (4 * fr, 0.12)] + [(2 * k * fr, 0.08) for k in range(3, 62)]
    x = tones(comb + [(k * 400 / 1.001, 0.12) for k in (5, 10)], seconds=40.0)
    ls, fams = read(x, fps=30.0)
    check(fams["bus"] is None and fams["bus_possible"] is not None
          and {m["k"] for m in fams["bus_possible"]["members"] if m["shared"]} >= {3, 6, 9},
          "no bus, a possible one: its x3, x6, x9 are the field comb's", f"{fams['bus_possible'] and fams['bus_possible']['why']}")


def test_a_pass_gives_speed_and_range():
    """A source passing a microphone: its tones' Doppler curve gives its speed and closest range (Ferguson 1992). A
    drawn pass of a 68-Hz propeller at 110 m/s, closest at 400 m, comes back with its rest tone held; with the rest
    tone free, f0, v and r0 trade against each other over a partial pass, and the profile says so."""
    print("a pass gives speed and range")
    fs = A.FLY_FS
    t = np.arange(int(24 * fs)) / fs
    x = RNG.normal(0, 1, len(t))
    for k, a in ((1, 1.0), (2, 0.6), (3, 0.4)):
        hz = k * A.doppler(t, 68.0, 110.0, 400.0, 12.0)
        x += 3 * a * np.sin(2 * np.pi * np.cumsum(hz) / fs) / np.sqrt(1 + ((t - 12) / 5) ** 2)
    r = A.flyover(x, 50, 95, rest_hz=68.0)
    check(r is not None and abs(r["v_ms"] - 110) < 3 and abs(r["r0_m"] - 400) < 20 and r["cpa_inside"],
          "the rest tone held: speed and closest range", f"{r and (r['v_ms'], r['r0_m'])}")
    r = A.flyover(x, 50, 95)
    check(r is not None and abs(r["f0_hz"] - 68.0) < 0.5 and abs(r["v_ms"] - 110) < 8,
          "the rest tone free, over a whole pass: all three", f"{r and (r['f0_hz'], r['v_ms'], r['r0_m'])}")
    # a real pass: the tones wander 0.3 % (wind, the aircraft's own governing), and only the approach is heard
    wob = 1 + 0.003 * np.convolve(RNG.normal(0, 1, len(t)), np.ones(fs) / np.sqrt(fs), mode="same")
    y = RNG.normal(0, 1, len(t))
    for k, a in ((1, 1.0), (2, 0.6), (3, 0.4)):
        hz = k * A.doppler(t, 68.0, 110.0, 400.0, 12.0) * wob
        y += 3 * a * np.sin(2 * np.pi * np.cumsum(hz) / fs) / np.sqrt(1 + ((t - 12) / 5) ** 2)
    r = A.flyover(y[: int(11 * fs)], 50, 99)
    ok = A.profile_fits(r)
    check(r is not None and len(ok) >= 2 and max(p["v_ms"] for p in ok) - min(p["v_ms"] for p in ok) > 10
          and min(p["f0_hz"] for p in ok) <= 70,
          "the approach alone, wandering: the profile shows f0 and v trading, the truth among them",
          f"{[(p['f0_hz'], p['v_ms']) for p in ok]}")


TRADE = ("clip", "fps", "codec", "harmonic", "blade-pass", "sideband", "doppler", "companion", "dbfs", "encode", "bus",
         "airframe", "series", "alias")


def fields_of(x, fps=30.0, platform=None):
    """The fields `measure` makes of a drawn sound, recorded on `platform` (None: not given)."""
    ls, used, res, peaks = A.lines(x)
    fams, ls = A.families(ls, 48000, fps, peaks, used, platform=platform)
    f = dict(audio_streams=[dict(codec="aac", sample_rate=48000, channels=1)], fps=fps, silent=False, read_s=len(x) / FS,
             duration_s=len(x) / FS, windows=used, lines=ls, families=fams, platform=platform)
    f["lookalikes"] = A.lookalike_entries(f, fps)
    return f


def plain(x, fps=30.0, platform=None):
    """What the window would say of a drawn sound: `plainly` on the fields `measure` makes."""
    return A.plainly(fields_of(x, fps, platform))


def test_what_the_window_says():
    """The window's page of the sound (sound_qt) leads with one plain sentence, written from the same fields as the
    finding: the aircraft named only with its second tone, the power a recording was made on, and nothing where
    nothing is -- in words without the trade's."""
    print("what the window says, plainly")
    said = []
    F = 68.0
    got = plain(tones([(F, 0.3), (2 * F, 0.2), (3 * F, 0.12), (8.129 * F, 0.1)]))
    said.append(got)
    check(got[0] == "The sound names the aircraft: a C-130 with four-bladed propellers, in flight."
          and any("8.12" in r or "8.13" in r for r in got[1]), "a T56 with its second tone: the aircraft, named first", got[0])
    got = plain(tones([(F, 0.3), (2 * F, 0.2), (3 * F, 0.12), (9.0 * F, 0.1)]))
    said.append(got)
    check(got[0].startswith("Something turning at a steady speed") and any("MQ-9" in r and "no aircraft is named" in r
                                                                           for r in got[1]),
          "the same hum with an MQ-9's second tone: something turning, and no aircraft named", got[0])
    hum = tones([(399.7, 0.15), (3 * 399.7, 0.15), (5 * 399.7, 0.1)])
    got = plain(hum, platform="aircraft")
    said.append(got)
    check(got[0].startswith("The sound was recorded on an aircraft") and any("399.70 Hz" in r for r in got[1]),
          "an aircraft's power: recorded on an aircraft, at its true speed give or take", got[0])
    got = plain(hum)
    said.append(got)
    check(got[0] == "The sound holds a 400-cycle power hum: an aircraft's electrical power, or an inverter or generator on a "
                    "boat or in a vehicle." and any("nothing sure about the video's speed" in r for r in got[1]),
          "the same hum with no platform given: both readings, and no clock", got[0])
    hum_mains = tones([(399.7, 0.15), (3 * 399.7, 0.15), (5 * 399.7, 0.1)] + [(k * 60.011, 0.2 / k ** 0.5) for k in (1, 3, 5, 7)])
    got = plain(hum_mains, platform="aircraft")
    said.append(got)
    check(got[0] == "The sound was recorded on an aircraft, then copied on the ground.",
          "an aircraft's power under mains power: recorded aboard, copied on the ground", got[0])
    got = plain(hum_mains)
    said.append(got)
    check(got[0].startswith("The sound holds a 400-cycle power hum (an aircraft's electrical power, or") and "under mains hum" in got[0],
          "and with no platform given, both readings under the mains", got[0])
    got = plain(tones([]))
    said.append(got)
    check(got[0] == "There is sound, but no steady tone in it.", "noise: no steady tone", got[0])
    got = A.plainly(dict(audio_streams=[dict(codec="aac", sample_rate=48000, channels=1)], silent=True))
    said.append(got)
    check(got[0].startswith("This video's sound is silent"), "silence", got[0])
    got = A.plainly(dict(audio_streams=[]))
    check(got[0] == "This video has no sound track.", "no sound track", got[0])
    words = " ".join(h + " " + " ".join(r) for h, r in said).lower()
    import re
    found = [w for w in TRADE if re.search(r"\b" + re.escape(w) + r"s?\b", words)]
    check(not found, "in words without the trade's", ", ".join(found))


def _wav(path, x, fs=48000):
    peak = float(np.max(np.abs(x)))
    y = np.clip(x / (peak * 1.25), -1, 1) if peak > 1e-6 else np.zeros_like(x)     # silence stays silence
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(fs)
        w.writeframes((y * 32767).astype("<i2").tobytes())


def test_the_platform_names_the_engine():
    """Clip W (filmed from a boat; 2026-10-28): an agent's run named the boat's diesel "a propeller" and its supply "an
    aircraft's 400-Hz power". With the platform given as a boat the series is the boat's own engine (4 cylinders at
    1013 rpm, 6 at 675, 8 at 506: a four-stroke's firing rate, cylinders x rpm / 120), the supply an inverter's or a
    generator's and no clock, and no aircraft is named anywhere; with no platform given both readings are named; an
    aircraft reads as before; and an airframe's second tone names it on any platform. The phone-video scope's WP8."""
    print("the recording platform: a boat's engine is not a propeller, and its supply not an aircraft's")
    F = 33.76
    e = A.engine_speeds(F)
    check([q["rpm"] for q in e["four_stroke"]] == [1350.4, 1012.8, 675.2, 506.4] and [q["rpm"] for q in e["two_stroke"]] == [675.2, 506.4, 337.6, 253.2],
          "a four-stroke fires at cylinders x rpm / 120, a two-stroke at twice that", str(e["four_stroke"]))
    x = tones([(F, 0.3), (2 * F, 0.2), (3 * F, 0.15), (4 * F, 0.1), (5 * F, 0.08), (399.7, 0.15), (3 * 399.7, 0.1)])
    for platform in ("boat", None, "aircraft"):
        f = fields_of(x, 30.0, platform)
        s, b = f["families"]["series"], f["families"]["bus"]
        finding, (head, rest) = A.finding(f), A.plainly(f)
        labels = [str(L["is"]) for L in f["lines"] if L.get("is")]
        ok_series = len(s) == 1 and abs(s[0]["f0_hz"] - F) < 0.05 and s[0]["engine"]["four_stroke"][1]["rpm"] == 1012.8
        if platform == "boat":
            check(b is not None and ok_series and "4 cylinders at 1013 rpm" in finding and "on a boat" in finding
                  and "aircraft's 400-Hz power" not in finding and not any("aircraft's 400-Hz power" in l for l in labels)
                  and head.startswith("The sound holds a 400-cycle power hum: a boat's")
                  and any("most likely its own engine" in r and "1013" in r for r in rest)
                  and any("nothing sure about the video's speed" in r for r in rest)
                  and all("aircraft" not in d["what"] for d in f["lookalikes"]),
                  "on a boat: its own engine, by cylinders and rpm; a supply that is no clock; no aircraft anywhere", finding[:170])
        elif platform is None:
            check(ok_series and "--platform says which" in finding and "or an inverter" in finding and "4 cylinders at 1013 rpm" in finding
                  and "as a propeller" in finding
                  and head == "The sound holds a 400-cycle power hum: an aircraft's electrical power, or an inverter or generator on a boat or in a vehicle.",
                  "no platform given: both readings named, the engine's speeds beside the propeller's", head)
        else:
            check(ok_series and "An aircraft's 400-Hz power" in finding and "cylinders" not in finding
                  and head.startswith("The sound was recorded on an aircraft"),
                  "an aircraft: as before", head)
    # an airframe's second tone names it whatever the platform was said to be
    f = fields_of(tones([(68.0, 0.3), (136.0, 0.2), (204.0, 0.12), (8.129 * 68.0, 0.1)]), 30.0, "boat")
    head, rest = A.plainly(f)
    check(head == "The sound names the aircraft: a C-130 with four-bladed propellers, in flight." and "In flight it is" in A.finding(f),
          "a T56's second tone on a 'boat': the aircraft is named all the same", head)
    words = " ".join(A.plainly(fields_of(x, 30.0, "boat"))[1]).lower()
    import re
    found = [w for w in TRADE if re.search(r"\b" + re.escape(w) + r"s?\b", words)]
    check(not found, "and the boat's page is in words without the trade's", ", ".join(found))


def test_the_command():
    """`mcdonald audio --json` on a drawn clip with a propeller's sound, and on one whose sound is silence."""
    print("the command, end to end")
    with tempfile.TemporaryDirectory() as d:
        t = np.arange(int(12 * 48000)) / 48000
        x = RNG.normal(0, 1, len(t)) + sum(a * np.sin(2 * np.pi * k * 68.0 * t) for k, a in ((1, 0.3), (2, 0.2), (3, 0.12)))
        x += 0.1 * np.sin(2 * np.pi * 8.129 * 68.0 * t)
        _wav(os.path.join(d, "s.wav"), x)
        _wav(os.path.join(d, "z.wav"), np.zeros(int(6 * 48000)))
        for name, wav, secs in (("prop.mp4", "s.wav", 12), ("quiet.mp4", "z.wav", 6)):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size=160x120:rate=30:d={secs}",
                            "-i", os.path.join(d, wav), "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                            os.path.join(d, name)], check=True)
        env = {**os.environ, "PYTHONPATH": os.path.join(HERE, "..", "src")}
        r = subprocess.run([sys.executable, "-m", "mcdonald.cli", "audio", os.path.join(d, "prop.mp4"), "--json", "--out", d],
                           capture_output=True, text=True, env=env)
        e = json.loads(r.stdout) if r.stdout.strip() else {}
        s = (e.get("results", {}).get("families") or {}).get("series") or []
        check(r.returncode == 0 and e.get("command") == "audio", "it runs and prints the envelope", f"exit {r.returncode}")
        check(len(s) == 1 and abs(s[0]["f0_hz"] - 68.0) < 0.1 and s[0]["propeller"]["matches_in_flight"],
              "the drawn propeller is found and matched", f"{[q['f0_hz'] for q in s]}")
        check(any(abs(d_["hz"] - 8.0) < 0.05 for d_ in e.get("results", {}).get("lookalikes", [])),
              "its fold at 30 frames a second (8 Hz) is a look-alike")
        check(e.get("results", {}).get("said") and e.get("files"), "with what it said, and its figure")
        r = subprocess.run([sys.executable, "-m", "mcdonald.cli", "audio", os.path.join(d, "quiet.mp4"), "--json", "--out", d],
                           capture_output=True, text=True, env=env)
        e = json.loads(r.stdout) if r.stdout.strip() else {}
        check(r.returncode == 5 and e.get("no_power"), "silence is NO POWER, exit 5", f"exit {r.returncode}, {e.get('no_power')}")


def test_the_clips_own_sound_is_among_flickers_lookalikes():
    """2026-11-13: `flicker` lists the rhythms the clip's own sound carries among a beat's look-alikes (`audio.heard`;
    item 9 of 2026-10-16). From the day the two were merged it never had: the stage asked for the sound by a name its
    judging did not have, and the error was taken for a clip with no sound. A drawn clip whose sound is a propeller's
    68-Hz series, with an object that beats at 8 Hz, where 68 Hz folds at 30 frames a second: the beat is marked as
    sitting at the sound's rhythm; with a silent clip, and with no video, it is not."""
    print("the clip's own sound among flicker's look-alikes")
    from mcdonald import flicker
    fps, n = 30.0, 300
    with tempfile.TemporaryDirectory() as d:
        t = np.arange(int(12 * 48000)) / 48000
        x = RNG.normal(0, 1, len(t)) + sum(a * np.sin(2 * np.pi * k * 68.0 * t) for k, a in ((1, 0.3), (2, 0.2), (3, 0.12)))
        _wav(os.path.join(d, "s.wav"), x)
        _wav(os.path.join(d, "z.wav"), np.zeros(int(12 * 48000)))
        for name, wav in (("prop.mp4", "s.wav"), ("quiet.mp4", "z.wav")):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=30:d=12",
                            "-i", os.path.join(d, wav), "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                            os.path.join(d, name)], check=True)

        def judged(video):
            rng = np.random.default_rng(4)
            raw = {"object": list(1000 + rng.normal(0, 20, n) + 300 * np.sin(2 * np.pi * 8.0 * np.arange(n) / fps))}
            for dx, dy in flicker.BACKGROUND:
                raw[f"background {dx:+d},{dy:+d}"] = list(rng.normal(0, 40, n))
            fields = dict(frames=n, first=1, last=n, codec=None, aperture_px=4.0, tracks=["object"], spans={"object": (1, n)})
            return flicker.judge(raw, list(range(1, n + 1)), fps, [], fields, "object", say=lambda *a: None, video=video).fields
        heard = lambda f: [L for L in f["lookalikes"] if "(sound)" in str(L.get("source"))]
        prop, quiet, none = judged(os.path.join(d, "prop.mp4")), judged(os.path.join(d, "quiet.mp4")), judged(None)
        at = [L for L in (prop["beat"]["object"].get("lookalike") or []) if "(sound)" in str(L.get("source"))]
        check(any(abs(L["hz"] - 8.0) < 0.05 for L in heard(prop)) and abs(prop["beat"]["object"]["hz"] - 8.0) < 0.1 and at,
              "a propeller's 68 Hz in the clip's sound is a look-alike at 8 Hz, and a beat there is marked with it",
              f"heard {[L['hz'] for L in heard(prop)]}; the beat {prop['beat']['object']['hz']:.2f} Hz at {[L['source'] for L in at]}")
        check(not heard(quiet) and not heard(none) and quiet["lookalikes"] == none["lookalikes"],
              "a silent clip, and a measurement with no video, have none: the table is what it was")
        check(prop["beats"] == none["beats"] and prop["beat"]["object"]["hz"] == none["beat"]["object"]["hz"],
              "a mark, not a verdict: the beat and whether it stands are the same with the sound and without")


def full(x, fps=None, rate=48000):
    """The fields' families as `measure` makes them: the 4-s pass, then the clocks and combs at full resolution."""
    ls, used, res, peaks = A.lines(x)
    fams, ls = A.families(ls, rate, fps, peaks, used)
    A.refine(x, fams)
    A.refine_combs(x, fams, ls)
    return ls, fams


def test_an_electronic_clock_is_not_something_turning():
    """PR166's case: a comb on 1000/51 Hz, held as a crystal holds it to its 105th harmonic, was read as "something turning
    steadily"; a comb of 10000/39 Hz heard only from its 5th harmonic up was left unexplained. Both are electronic clocks.
    But held steady is not yet electronic: PR118's synchrophased propellers hold their high harmonics as narrowly over
    30 s, so a steady propeller with its second tone is still the airframe, and a wandering one is never a clock."""
    print("an electronic clock is not something turning")
    F = 1000 / 51
    x = tones([(k * F, 0.2) for k in (2, 3, 4)] + [(k * F, 0.06) for k in range(40, 150, 3)], seconds=30)
    ls, fams = full(x)
    c = [q for q in fams.get("clocks", []) if abs(q["f0_hz"] - F) < 0.002]
    turning = [q for q in fams["series"] if q.get("propeller")]
    check(len(c) == 1 and c[0]["kind"] == "electronic" and "long" in c[0]["signs"] and not turning,
          "a long comb held to its high harmonics (1000/51 Hz): an electronic clock, not a propeller",
          f"clocks {[(q['f0_hz'], q['kind'], q['signs']) for q in fams.get('clocks', [])]}; turning {[q['f0_hz'] for q in turning]}")
    check(bool(c) and (c[0].get("named") or {}).get("fraction") == "1000/51", "and named against the round clocks as 1000/51",
          f"{c and c[0].get('named')}")
    F = 10000 / 39
    x = tones([(k * F, 0.08) for k in range(5, 13)], seconds=30)
    ls, fams = full(x)
    c = [q for q in fams.get("clocks", []) if abs(q["f0_hz"] - F) < 0.01]
    check(len(c) == 1 and c[0]["kind"] == "electronic" and "no_low" in c[0]["signs"],
          "a comb heard only from its 5th harmonic up (10000/39 Hz): an electronic clock",
          f"{[(q['f0_hz'], q['kind'], q['signs']) for q in fams.get('clocks', [])]}")
    F = 67.75
    parts = [(F, 0.30), (2 * F, 0.20), (3 * F, 0.12), (4 * F, 0.08), (8.129 * F, 0.10)] + [(k * F, 0.03) for k in (20, 21, 24)]
    ls, fams = full(tones(parts, seconds=30))
    s = fams["series"]
    m = [q for q in s for q in (q.get("propeller") or {}).get("matches_in_flight", []) if q.get("identified")]
    check(len(m) == 1 and m[0]["blades"] == 4 and not fams.get("clocks"),
          "a synchrophased propeller, as steady as a crystal over 30 s, is still the T56 airframe, not a clock",
          f"held {[q.get('held') for q in s]}, clocks {[(q['f0_hz'], q['kind']) for q in fams.get('clocks', [])]}")
    parts = [(k * F, 0.3 / k) for k in range(1, 9)] + [(k * F, 0.03) for k in range(9, 31)]
    ls, fams = full(tones(parts, seconds=30, wander=0.0006))
    check(not fams.get("clocks") and not any(q.get("held") for q in fams["series"]),
          "a propeller wandering 0.06 % is never held, and never a clock",
          f"clocks {[(q['f0_hz'], q['kind']) for q in fams.get('clocks', [])]}, held {[q.get('held') for q in fams['series']]}")
    false = 0
    for d in range(20):
        hz = np.sort(RNG.uniform(500, 3900, 12))
        ls, fams = full(tones([(h, 0.05) for h in hz], seconds=20))
        false += len(fams.get("clocks", []))
    check(traffic.zone(false, 20, 0.01)[0] != "red", "twelve steady tones at random frequencies make no clock family",
          f"{false} families in 20 draws")
    ls, fams = full(tones([], seconds=20))
    check(not fams.get("clocks"), "noise alone makes no clock family")


def _encoded(tmp, name, x, chain, handler=None, fs=48000):
    """x written as a wav, then through each (codec args) of `chain` in turn with ffmpeg; the last one tagged with
    `handler` (as AWS Elemental tags the PURSUE files). Returns the last file's path."""
    src = os.path.join(tmp, f"{name}.wav")
    _wav(src, x, fs)
    for i, args in enumerate(chain):
        out = os.path.join(tmp, f"{name}_{i}.m4a")
        tag = ["-metadata:s:a:0", f"handler_name={handler}"] if (handler and i == len(chain) - 1) else []
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src] + args + tag + [out], check=True)
        src = out
    return src


def test_the_band_edge_records_an_earlier_encode():
    """PR106's case: a brick wall at 11.18 kHz under the 14.8-15.1 kHz the release's own encoder cuts at is an earlier,
    narrower encode. Drawn: noise through a 64-kb/s encode (a wall near 12 kHz), then the release's settings, against
    the release's settings alone (a wall at 15 kHz, its own). A sound that runs out gradually shows no wall to read."""
    print("the band edge records an earlier encode")
    from scipy.signal import butter, sosfiltfilt
    eti = "ETI ISO Audio Media Handler"
    release = ["-ac", "2", "-c:a", "aac", "-b:a", "96k", "-cutoff", "15000"]
    x = RNG.normal(0, 0.2, 48000 * 12)
    with tempfile.TemporaryDirectory() as tmp:
        twice = _encoded(tmp, "twice", x, [["-ac", "2", "-c:a", "aac", "-b:a", "64k"], release], eti)
        once = _encoded(tmp, "once", x, [release], eti)
        y = sosfiltfilt(butter(2, 3000, fs=48000, output="sos"), x) * 3        # a gentle roll-off: the sound runs out
        soft = _encoded(tmp, "soft", y, [release], eti)
        e2, e1, e0 = A.band_edge(twice), A.band_edge(once), A.band_edge(soft)
    check(e2 and e2["kind"] == "brick wall" and e2["reading"] == "earlier" and 11000 < e2["edge_hz"] < 13000,
          "a wall near 12 kHz under the release encoder's 15 kHz: an earlier, narrower encode", f"{e2}")
    check(e1 and e1["kind"] == "brick wall" and e1["reading"] == "final", "the release's settings alone: its own wall",
          f"{e1 and (e1['edge_hz'], e1['reading'])}")
    check(e0 and e0["reading"] == "content", "a sound that runs out gradually: no wall, and no earlier encode can be seen",
          f"{e0 and (e0['edge_hz'], e0['kind'], e0['drop_db'])}")
    check(A.edge_plainly(e2) and "saved at least once before" in A.edge_plainly(e2) and A.edge_plainly(e1) is None,
          "the window says an earlier saving only where there is one")


def test_a_backgrounds_wall_the_loud_passages_pass():
    """PR111's case, and Gimbal's: the background's own edge says the loud passages came in after a stage only where
    the background stops at a brick wall and the loud passages run well past it. Two steep edges a few hundred hertz
    apart (Gimbal's 14.07 kHz over 13.80, on one always-open path) are one filter heard at two loudnesses. Drawn: quiet
    noise through a 64-kb/s encode (a wall near 12 kHz), loud bursts added after it, then the release's settings; and
    the same mix all through the 64-kb/s encode."""
    print("a background's wall that the loud passages pass")
    wall = lambda hz, kind, reading: dict(edge_hz=hz, kind=kind, reading=reading)
    check(A._background_apart(wall(13110, "gradual", "content"), wall(11221, "brick wall", "earlier"))
          and not A._background_apart(wall(14070, "steep", "final"), wall(13800, "steep", "earlier"))
          and not A._background_apart(wall(5257, "gradual", "content"), wall(4643, "steep", "earlier"))
          and not A._background_apart(wall(3940, "gradual", "content"), wall(11221, "brick wall", "earlier"))
          and not A._background_apart(wall(11600, "brick wall", "earlier"), wall(11221, "brick wall", "earlier")),
          "apart: PR111 (a 63-dB wall, 1.9 kHz under the loud edge); not Gimbal's or D010's steep edges, not loud "
          "passages that end under the wall, not two walls 0.4 kHz apart")
    eti = "ETI ISO Audio Media Handler"
    release = ["-ac", "2", "-c:a", "aac", "-b:a", "96k", "-cutoff", "15000"]
    early = ["-ac", "2", "-c:a", "aac", "-b:a", "64k"]       # 32 kb/s a channel: a wall near 12 kHz
    n = 48000 * 12
    bursts = np.zeros(n)
    for s0 in (1, 5, 9):
        bursts[s0 * 48000:(s0 + 1) * 48000] = RNG.normal(0, 0.25, 48000)
    with tempfile.TemporaryDirectory() as tmp:
        bg = A.decode(_encoded(tmp, "bg", RNG.normal(0, 0.02, n), [early]), 0, 12, fs=48000)[:n]
        after = A.band_edge(_encoded(tmp, "after", bg + bursts[:len(bg)], [release], eti))
        through = A.band_edge(_encoded(tmp, "through", RNG.normal(0, 0.02, n) + bursts, [early, release], eti))
    b = (after or {}).get("background") or {}
    check(b.get("kind") == "brick wall" and 11000 < (b.get("edge_hz") or 0) < 13000 and after["edge_hz"] > 14000
          and "run past it" in A.edge_said(after),
          "loud bursts added after the background's 64-kb/s encode run past its wall: read apart, and said",
          f"{after and (after['edge_hz'], after['kind'])}, {b}")
    check(through and not through.get("background"), "the same mix all through that encode: one wall, nothing apart",
          f"{through and (through['edge_hz'], through['kind'], through.get('background'))}")


def test_a_clocks_phase_finds_the_joins():
    """PR113's case: the sound rejoined every 20 s, losing a little at each join, so every steady line's phase skips
    by 2 pi f dt with one dt. Drawn: the mains (60.011 Hz, odd harmonics) and a 400-Hz supply (399.6 Hz), two
    independent clocks, with 0.74 ms lost every 20 s; the same with none lost; and a jump of the mains' phase alone,
    which is that source's own and not timing."""
    print("a clock's phase finds the joins")

    def draw(step_ms, T=120.0, every=20.0, mains_only_jump=0.0):
        t = np.arange(int(T * FS)) / FS
        marks = np.arange(every, T, every)
        warp = sum(np.where(t >= m, step_ms * 1e-3, 0.0) for m in marks) if step_ms else np.zeros_like(t)
        x = RNG.normal(0, 1.0, len(t))
        for f0, ks, a, own in ((60.011, (1, 3, 5, 7, 9), 0.3, mains_only_jump), (399.6, (1, 2, 3, 4, 5), 0.3, 0.0)):
            jump = (t >= 61.3) * own
            for k in ks:
                x += a * np.sin(2 * np.pi * k * f0 * (t + warp) + k * jump + RNG.uniform(0, 6.3))
        return x

    def scan(x):
        ls, used, res, peaks = A.lines(x)
        fams, ls = A.families(ls, 48000, None, peaks, used, platform="aircraft")
        A.refine(x, fams)
        A.refine_combs(x, fams, ls)
        return A.timing(x, fams, ls)

    r = scan(draw(0.74))
    st = [q for q in (r or {}).get("steps", []) if q["timing"]]
    pr = (r or {}).get("period") or {}
    check(len(st) == 5 and all(abs(q["dt_ms"] - 0.74) < 0.1 for q in st),
          "0.74 ms lost every 20 s: five joins, on lines of both clocks, each read to 0.1 ms",
          f"{[(q['t_s'], q['dt_ms'], q['families']) for q in (r or {}).get('steps', [])]}")
    check(abs(pr.get("p_s", 0) - 20.0) < 0.2 and pr.get("missing") == 0, "and on a period of 20 s, no mark missed", f"{pr}")
    r0 = scan(draw(0.0))
    check(r0 is not None and not r0["steps"] and r0["floor_ms"] < 0.3,
          "none lost: no step, and the floor it could have seen is said", f"{r0 and (r0['steps'], r0['floor_ms'])}")
    r1 = scan(draw(0.0, mains_only_jump=1.2))
    st1 = (r1 or {}).get("steps", [])
    check(not any(q["timing"] for q in st1), "the mains' phase jumping alone is that source's own, not timing",
          f"{[(q['t_s'], q['dt_ms'], q['families'], q['against']) for q in st1]}")
    plain = A.timing_plainly(r)
    check(plain and "20.0 seconds" in plain and A.timing_plainly(r0) is None, "the window says so in plain words", f"{plain}")

    # a mute silences the sound and loses no time: the lines run on across it (planted mutes of 50-300 ms had been
    # called steps in 4 of 38 through the release encode)
    def mute(x, spans):
        y = x.copy()
        for t0, ms in spans:
            y[int(t0 * FS):int(t0 * FS) + int(ms * 1e-3 * FS)] = 0.0
        return y
    spans = [(13.3, 50), (31.7, 300), (47.2, 150), (76.9, 220), (103.4, 300)]
    rm = scan(mute(draw(0.0), spans))
    check(rm is not None and not rm["steps"] and len(rm.get("gaps", [])) == len(spans),
          "five mutes of 50-300 ms and no time lost: no step, and each gap said",
          f"{rm and ([(q['t_s'], q['dt_ms']) for q in rm['steps']], rm.get('gaps'))}")
    check(rm is not None and "no time lost" in A.timing_said(rm), "in words", f"{rm and A.timing_said(rm)}")
    xj = draw(0.74)
    a = [(q["t_s"], q["dt_ms"]) for q in (scan(xj) or {}).get("steps", []) if q["timing"]]
    b = [(q["t_s"], q["dt_ms"]) for q in (scan(mute(xj, spans)) or {}).get("steps", []) if q["timing"]]
    check(len(a) == len(b) == 5 and all(abs(p[1] - q[1]) < 0.02 for p, q in zip(a, b)),
          "the joins among the mutes: the same five, each read within 0.02 ms of the record without them", f"{a} / {b}")


def test_rotorcraft_combs_are_not_mains():
    """The rotorcraft added 2026-11-22: a CH-47's blade-pass (11.25 Hz) lies under the band, so its comb is heard from x2
    and must still be read on 11.25 Hz; an MV-22's 16.6-Hz comb puts its x3 at 49.8 Hz, which had been read as an
    off-grid 50-Hz hum with sidebands at -+16.6 Hz. And a comb at a propeller's blade-pass without its fundamental is
    no airframe, whatever tone sits at the ratio."""
    print("rotorcraft combs are not mains")
    F = 11.25
    x = tones([(k * F, 0.25 / (1 + 0.1 * k)) for k in range(2, 13)] + [(61.44 * F, 0.12)], seconds=30, wander=0.0004)
    ls, fams = read(x, fps=30)
    m = [q for s in fams["series"] for q in (s.get("propeller") or {}).get("matches_in_flight", []) if q.get("identified")]
    check(len(m) == 1 and m[0]["airframe"].startswith("CH-47") and not fams.get("mains") and not fams.get("sidebands"),
          "a comb heard from x2 on 11.25 Hz, with its tone at 61.44x: a CH-47", f"{[q['airframe'][:6] for q in m]}, series "
          f"{[s['f0_hz'] for s in fams['series']]}, mains {fams.get('mains')}, sidebands {len(fams.get('sidebands', []))}")
    F = 16.6
    x = tones([(k * F, 0.3 / k ** 0.5) for k in range(1, 15)] + [(55.49 * F, 0.08)], seconds=30, wander=0.0005)
    ls, fams = read(x, fps=30)
    m = [q for s in fams["series"] for q in (s.get("propeller") or {}).get("matches_in_flight", []) if q.get("identified")]
    check(not fams.get("mains") and not fams.get("sidebands") and not fams.get("hum")
          and len(m) == 1 and "333" in m[0]["airframe"],
          "a comb on 16.6 Hz with its x3 at 49.8 Hz: no hum, no sidebands, an MV-22 in airplane mode",
          f"mains {fams.get('mains') and fams['mains']['f0_hz']}, sidebands {len(fams.get('sidebands', []))}, "
          f"{[q['airframe'][:30] for q in m]}")
    x = tones([(k * 102.1, 0.2) for k in (2, 4, 6, 8, 9, 10)] + [(5.39 * 102.1, 0.12)], seconds=20)
    ls, fams = read(x, fps=30)
    m = [q for s in fams["series"] for q in (s.get("propeller") or {}).get("matches_in_flight", [])]
    check(not any(q.get("identified") for q in m) and not fams.get("single"),
          "a 102-Hz comb from x2 with a tone at 5.39x: no C-130J (its fundamental is not heard)",
          f"{[(q['airframe'][:8], q.get('identified'), q.get('no_fundamental')) for q in m]}")


def test_impulses_cut_edges_and_bursts():
    """Impulses: a record cut mid-sound shows it at its first and last quarter second; shots in regular bursts give a
    rate (the AC-130J's live fire, 0.29-0.31 s apart, under the GAU-23/A's 200 a minute); noise alone gives none."""
    print("impulses: cut edges and bursts")
    x = RNG.normal(0, 0.05, int(30 * FS))
    click = lambda t0: np.exp(-np.arange(int(0.02 * FS)) / (0.003 * FS)) * RNG.normal(0, 1.0, int(0.02 * FS))
    for t0 in list(np.arange(5.0, 7.7, 0.3)) + list(np.arange(15.0, 17.2, 0.3)):
        i = int(t0 * FS)
        x[i:i + int(0.02 * FS)] += click(t0)
    r = A.impulses(x)
    reg = [b for b in r["bursts"] if b["regular"]]
    check(len(reg) == 2 and all(abs(b["per_min"] - 200) < 8 for b in reg) and r["within"] and "GAU-23" in r["within"][0],
          "two bursts 0.3 s apart: 200 a minute, within the GAU-23/A's rate",
          f"{[(b['per_min'], b['n'], b['regular']) for b in r['bursts']]}, {r['within']}, {r['edges']}")
    y = RNG.normal(0, 0.05, int(20 * FS))
    y[:int(0.1 * FS)] = RNG.normal(0, 0.5, int(0.1 * FS))       # the sound starts loud, mid-word: cut there
    r = A.impulses(y)
    check(r["edges"]["start"] and not r["bursts"], "a record that starts mid-sound: cut at its start, no bursts", f"{r['edges']}")
    r = A.impulses(RNG.normal(0, 0.05, int(20 * FS)))
    check(r["inner"] <= 1 and not r["bursts"], "noise alone: no impulses", f"{r['inner']}")
    z = RNG.normal(0, 0.05, int(20 * FS)) * np.minimum(1, np.arange(int(20 * FS)) / (0.5 * FS))[::1]
    z *= np.minimum(1, np.arange(int(20 * FS))[::-1] / (0.5 * FS))
    r = A.impulses(z)
    check(not r["edges"]["start"] and not r["edges"]["end"], "a half-second fade in and out: not cut",
          f"{r['edges']}")


def test_a_targeted_search_finds_a_weak_airframe():
    """The targeted search (harmonic-sum): a T56 too weak for any line to stand 12 dB in half the windows is found
    by its comb summed over the record, with its second tone; noise and an unrelated comb name nothing; a comb that is
    a part of a denser one (every sixth member of a CH-47's) is no T56."""
    print("a targeted search finds a weak airframe")
    F = 67.9
    x = tones([(F, 0.02), (2 * F, 0.016), (3 * F, 0.014), (4 * F, 0.012), (8.129 * F, 0.015)], seconds=60)
    ls, used, res, peaks = A.lines(x)
    fams, ls = A.families(ls, 48000, None, peaks, used, platform="aircraft")
    lines_id = [q for s in fams["series"] for q in (s.get("propeller") or {}).get("matches_in_flight", []) if q.get("identified")]
    hits = [q for q in A.airframe_search(x, fams) if q["identified"]]
    check(not lines_id and len(hits) == 1 and hits[0]["airframe"].startswith("C-130 with T56"),
          "a T56 under the line threshold: found by the search, with its second tone",
          f"lines {len(ls)}; {[(q['airframe'][:12], q['z'], q['tone_z']) for q in A.airframe_search(x, fams)][:3]}")
    for name, y in (("noise", tones([], seconds=60)), ("a 41-Hz comb", tones([(k * 41.3, 0.05) for k in range(1, 9)], seconds=60)),
                    ("a CH-47's comb", tones([(k * 11.25, 0.05) for k in range(2, 30)], seconds=60))):
        ls, used, res, peaks = A.lines(y)
        fams, ls = A.families(ls, 48000, None, peaks, used, platform="aircraft")
        got = [q["airframe"][:14] for q in A.airframe_search(y, fams) if q["identified"]]
        check(not any(g.startswith("C-130") for g in got), f"{name}: no T56 or C-130J by the search", f"{got}")


# ---- the completion round (2026-11-24): the traps found by the planted studies, the outdoor microphone and the corpus
def tones_(parts, seconds=30.0, noise=1.0, fs=FS):
    t = np.arange(int(seconds * fs)) / fs
    x = RNG.normal(0, noise, len(t))
    for hz, amp in parts:
        x += amp * np.sin(2 * np.pi * hz * t + RNG.uniform(0, 6.3))
    return x.astype(np.float32)


def read_ac(x, fps=None):
    ls, used, res, peaks = A.lines(x)
    fams, ls = A.families(ls, 48000, fps, peaks, used, platform="aircraft")
    return ls, fams


def named(fams, x=None):
    out = [m["airframe"].split(" with ")[0] for s in fams.get("series", []) if s.get("propeller")
           for m in s["propeller"]["matches_in_flight"] if m.get("identified")]
    out += [m["airframe"].split(" with ")[0] for m in fams.get("single", [])]
    if x is not None:
        out += ["search:" + q["airframe"].split(" with ")[0] for q in A.airframe_search(x, fams) if q["identified"]]
    return sorted(set(out))


def test_a_mains_track_follows_the_grid():
    """The mains frame by frame: two harmonics of a wandering 50-Hz hum, and a strong steady line at 200.0 Hz that does
    not wander: the track follows the hum (the co-wandering pair), not the strong line."""
    print("a mains track follows the grid, not a strong steady line")
    fs, T = FS, 120.0
    t = np.arange(int(T * fs)) / fs
    f = 50.0 + 0.03 * np.sin(2 * np.pi * t / 47.0)
    ph = 2 * np.pi * np.cumsum(f) / fs
    x = RNG.normal(0, 1.0, len(t)) + 0.08 * np.sin(2 * ph) + 0.06 * np.sin(6 * ph) + 1.0 * np.sin(2 * np.pi * 200.0 * t)
    r = A.mains_track(x.astype(np.float32), 50.0)
    tr = np.array(r["hz"]) if r else None
    truth = np.interp(np.array(r["t"]), t, f) if r else None
    rms = float(np.sqrt(np.mean((tr - truth) ** 2))) if r else None
    check(r is not None and 4 not in r["ks"] and rms < 0.004, "the track follows the wandering hum, not the 200-Hz line",
          f"{None if not r else (r['ks'], r['how'][:40], round(rms, 4))}")


def test_a_rotor_through_a_phone_is_no_t56():
    """A CH-47 cabin through a phone: its x6 (67.49 Hz) alone over the phone's low cut, with x13-x16 above it and a cabin
    line at 549.0 Hz (8.134 x 67.49). Not a T56; a T56's own lone line with its tone still is."""
    print("a rotor heard through a phone is no T56")
    g = 11.248
    x = tones_([(6 * g, 0.30)] + [(k * g, 0.22) for k in (13, 14, 15, 16)] + [(549.0, 0.15)])
    ls, fams = read_ac(x)
    check(not any(n.startswith("C-130") for n in named(fams)), "the CH-47's x6 with a tone at 8.13x names no C-130",
          f"{named(fams)}; near {[(m['airframe'][:6], m.get('on_finer_comb')) for m in fams['near']]}")
    x = tones_([(68.05, 0.30), (8.129 * 68.05, 0.15)])
    ls, fams = read_ac(x)
    check(any(n.startswith("C-130") for n in named(fams)), "a T56's lone blade-pass with its tone is still named", f"{named(fams)}")


def test_a_tone_beside_its_window_is_not_the_tone():
    """A weak T56 comb (under the line threshold) with a strong line 1.3 Hz below where its tone should be (an AC-130J's
    550.1 Hz beside 8.129 x 67.83 = 551.4): the search names no T56; with the tone where it should be, it does."""
    print("a tone beside its window is not the tone")
    F = 67.83
    comb = [(F, 0.02), (2 * F, 0.016), (3 * F, 0.014), (4 * F, 0.012)]
    bad = 0
    for d in range(10):
        x = tones_(comb + [(550.1, 0.4)], seconds=60)
        ls, fams = read_ac(x)
        bad += "search:C-130" in named(fams, x)
    check(bad == 0, "a strong line 1.3 Hz off is not the T56's tone (10 draws)", f"{bad} named")
    x = tones_(comb + [(8.129 * F, 0.015)], seconds=60)
    ls, fams = read_ac(x)
    check("search:C-130" in named(fams, x), "the tone where the ratio puts it: found by the search", f"{named(fams, x)}")


def test_a_comb_at_a_ratio_of_another_is_that_combs():
    """An MV-22's comb on 16.62 Hz, too faint for a series, and a line at 61.44 x 11.08 Hz: the search's CH-47 comb on
    11.08 Hz (its x3 and x6 are the MV-22's x2 and x4) is the MV-22's, not a CH-47."""
    print("a comb at a ratio of another is that comb's")
    G = 16.62
    x = tones_([(k * G, 0.03) for k in range(1, 9)] + [(61.44 * 2 * G / 3, 0.03)], seconds=60)
    ls, fams = read_ac(x)
    hits = [q for q in A.airframe_search(x, fams) if q["airframe"].startswith("CH-47")]
    check(not any(q["identified"] for q in hits), "no CH-47 from the MV-22's comb",
          f"{[(q['f0_hz'], q['z'], q.get('other_comb_hz'), q['identified']) for q in hits]}")


def test_two_agreeing_lines_are_the_mains():
    """A grid's 6th and 10th over a quiet microphone (359.908 and 599.856 Hz: 59.9847 and 59.9856): the mains; two
    lines that disagree by 0.03 Hz on the fundamental are not."""
    print("two agreeing lines are the mains")
    x = tones_([(6 * 59.9850, 0.2), (10 * 59.9850, 0.2)], seconds=60)
    ls, fams = read_ac(x)
    m = A.mains_high(ls, fams) or {}                  # measure's weak-mains stage (after the line rules found none)
    check(bool(m) and abs(m["f0_hz"] - 59.985) < 0.003, "two lines at x6 and x10 of 59.985 Hz: the mains", f"{m.get('f0_hz')}")
    x = tones_([(6 * 59.985, 0.2), (10 * 59.955, 0.2)], seconds=60)
    ls, fams = read_ac(x)
    m = A.mains_high(ls, fams)
    check(not m, "two lines 0.03 Hz apart on the fundamental: no mains", f"{(m or {}).get('f0_hz')}")


def test_a_tone_family_is_not_a_possible_bus():
    """PR113's case: an NTSC frame comb, and a steady family on 998.97 Hz (x1-x4) whose x2 and x4 are also 5 and 10 x
    399.587: no possible 400-Hz power; the family is read on its own."""
    print("a tone family is not a possible bus")
    fr = 29.9710                                       # PR113's frame line
    parts = [(k * fr, 0.06) for k in (1, 2, 3, 4, 6, 8, 10, 20, 40, 80, 120)] + [(k * 998.97, 0.12) for k in (1, 2, 3, 4)]
    x = tones_(parts, seconds=60)
    ls, fams = read_ac(x, fps=fr)
    check(not fams.get("bus") and not fams.get("bus_possible"), "no bus and no possible bus",
          f"{(fams.get('bus_possible') or {}).get('f0_hz')}")
    check(any(abs(c["f0_hz"] - 998.97) < 0.05 for c in fams.get("clocks", [])), "a steady family on 998.97 Hz",
          f"{[round(c['f0_hz'], 3) for c in fams.get('clocks', [])]}")


def test_a_clock_heard_through_the_frame_rate():
    """FLIR1's case: a clock family on 170.667 Hz (x1-x12) and the frame rate, with lines at k x 170.667 +- j x 29.97:
    they are the clock heard through the frame rate, not unexplained."""
    print("a clock heard through the frame rate")
    fr = 30 / 1.001
    C = 512 / 3
    parts = [(k * fr, 0.05) for k in (1, 2, 3, 4)] + [(k * C, 0.10) for k in range(1, 13)]
    parts += [(k * C + s * j * fr, 0.06) for k in (2, 3, 4, 6, 8) for j in (1, 2) for s in (1, -1)]
    x = tones_(parts, seconds=60)
    ls, fams = read_ac(x, fps=fr)
    fr_ = fams.get("framed", [])
    un = [L["hz"] for L in ls if not L["is"]]
    check(bool(fr_) and len(fr_[0]["members"]) >= 12, "the products are claimed as the clock through the frame rate",
          f"{[(g['of'], len(g['members'])) for g in fr_]}; unexplained {len(un)}")


def test_the_flyover_checks():
    """A pass whose curve turns over faster than the window (r0 / v < 1 s) gives r0 only as a bound; a well-resolved
    pass is a measurement."""
    print("the flyover's own checks")
    fs = A.FLY_FS
    t = np.arange(int(120 * fs)) / fs
    for r0, v, ok in ((900.0, 80.0, True), (40.0, 80.0, False)):
        f = A.doppler(t, 110.0, v, r0, 60.0)
        x = 0.3 * np.sin(2 * np.pi * np.cumsum(f) / fs) + 0.3 * np.sin(2 * np.pi * np.cumsum(2 * f) / fs)
        x = (x + RNG.normal(0, 0.05, len(t))).astype(np.float32)
        r = A.flyover(x, 80, 140, rest_hz=110.0)
        check(r is not None and r["measured"] == ok, f"r0 {r0:.0f} m at {v:.0f} m/s: measured is {ok}",
              f"{None if r is None else (r['r0_m'], r['v_ms'], r['checks'])}")


def test_the_t56_familys_other_tone():
    """A 68-Hz comb with the C-130's 8.13x tone (and the T56's faint 23.38x): a C-130. With the 23.38x alone (a P-3's
    cabin; a C-130's when its 8.13x is masked): nothing is named -- the 23.38x tone is the T56 family's, and named so it
    took steady lines of other tracks near 1,590 Hz for it (completion round r15)."""
    print("the T56 family's other tone names nothing alone")
    F = 68.0
    base = [(F, 0.3), (2 * F, 0.2), (3 * F, 0.12), (4 * F, 0.08)]
    x = tones_(base + [(8.129 * F, 0.12), (23.38 * F, 0.08)])
    ls, fams = read_ac(x)
    check(named(fams) == ["C-130"], "with 8.13x: the C-130", f"{named(fams)}")
    x = tones_(base + [(23.38 * F, 0.08)])
    ls, fams = read_ac(x)
    check(not named(fams), "with 23.38x alone: nothing named", f"{named(fams)}")


def test_an_np2000_c130h_is_not_named():
    """A C-130H re-fitted with eight-bladed NP2000s: 136 Hz with the T56's engine tone at 4.0645x, as the engine-locked
    tone predicts -- but a 54H60 C-130's own 2nd harmonic and tone look the same, so it is not an entry: nothing named."""
    print("an NP2000 C-130H is not named")
    x = tones_([(135.9, 0.25), (4.0645 * 135.9, 0.12)])
    ls, fams = read_ac(x)
    check(not named(fams), "136 Hz with a tone at 4.0645x names nothing", f"{named(fams)}")


def test_a_mains_track_follows_the_grid():
    """The mains frame by frame: two harmonics of a wandering 50-Hz hum, and a strong steady line at 200.0 Hz that does
    not wander: the track follows the hum (the co-wandering pair), not the strong line."""
    print("a mains track follows the grid, not a strong steady line")
    fs, T = FS, 120.0
    t = np.arange(int(T * fs)) / fs
    f = 50.0 + 0.03 * np.sin(2 * np.pi * t / 47.0)
    ph = 2 * np.pi * np.cumsum(f) / fs
    x = RNG.normal(0, 1.0, len(t)) + 0.08 * np.sin(2 * ph) + 0.06 * np.sin(6 * ph) + 1.0 * np.sin(2 * np.pi * 200.0 * t)
    r = A.mains_track(x.astype(np.float32), 50.0)
    tr = np.array(r["hz"]) if r else None
    truth = np.interp(np.array(r["t"]), t, f) if r else None
    rms = float(np.sqrt(np.mean((tr - truth) ** 2))) if r else None
    check(r is not None and 4 not in r["ks"] and rms < 0.004, "the track follows the wandering hum, not the 200-Hz line",
          f"{None if not r else (r['ks'], r['how'][:40], round(rms, 4))}")


def test_a_rotor_through_a_phone_is_no_t56():
    """A CH-47 cabin through a phone: its x6 (67.49 Hz) alone over the phone's low cut, with x13-x16 above it and a cabin
    line at 549.0 Hz (8.134 x 67.49). Not a T56; a T56's own lone line with its tone still is."""
    print("a rotor heard through a phone is no T56")
    g = 11.248
    x = tones_([(6 * g, 0.30)] + [(k * g, 0.22) for k in (13, 14, 15, 16)] + [(549.0, 0.15)])
    ls, fams = read_ac(x)
    check(not any(n.startswith("C-130") for n in named(fams)), "the CH-47's x6 with a tone at 8.13x names no C-130",
          f"{named(fams)}; near {[(m['airframe'][:6], m.get('on_finer_comb')) for m in fams['near']]}")
    x = tones_([(68.05, 0.30), (8.129 * 68.05, 0.15)])
    ls, fams = read_ac(x)
    check(any(n.startswith("C-130") for n in named(fams)), "a T56's lone blade-pass with its tone is still named", f"{named(fams)}")


def test_a_tone_beside_its_window_is_not_the_tone():
    """A weak T56 comb (under the line threshold) with a strong line 1.3 Hz below where its tone should be (an AC-130J's
    550.1 Hz beside 8.129 x 67.83 = 551.4): the search names no T56; with the tone where it should be, it does."""
    print("a tone beside its window is not the tone")
    F = 67.83
    comb = [(F, 0.02), (2 * F, 0.016), (3 * F, 0.014), (4 * F, 0.012)]
    bad = 0
    for d in range(10):
        x = tones_(comb + [(550.1, 0.4)], seconds=60)
        ls, fams = read_ac(x)
        bad += "search:C-130" in named(fams, x)
    check(bad == 0, "a strong line 1.3 Hz off is not the T56's tone (10 draws)", f"{bad} named")
    x = tones_(comb + [(8.129 * F, 0.015)], seconds=60)
    ls, fams = read_ac(x)
    check("search:C-130" in named(fams, x), "the tone where the ratio puts it: found by the search", f"{named(fams, x)}")


def test_a_comb_at_a_ratio_of_another_is_that_combs():
    """An MV-22's comb on 16.62 Hz, too faint for a series, and a line at 61.44 x 11.08 Hz: the search's CH-47 comb on
    11.08 Hz (its x3 and x6 are the MV-22's x2 and x4) is the MV-22's, not a CH-47."""
    print("a comb at a ratio of another is that comb's")
    G = 16.62
    x = tones_([(k * G, 0.03) for k in range(1, 9)] + [(61.44 * 2 * G / 3, 0.03)], seconds=60)
    ls, fams = read_ac(x)
    hits = [q for q in A.airframe_search(x, fams) if q["airframe"].startswith("CH-47")]
    check(not any(q["identified"] for q in hits), "no CH-47 from the MV-22's comb",
          f"{[(q['f0_hz'], q['z'], q.get('other_comb_hz'), q['identified']) for q in hits]}")


def test_two_agreeing_lines_are_the_mains():
    """A grid's 6th and 10th over a quiet microphone (359.908 and 599.856 Hz: 59.9847 and 59.9856): the mains; two
    lines that disagree by 0.03 Hz on the fundamental are not."""
    print("two agreeing lines are the mains")
    x = tones_([(6 * 59.9850, 0.2), (10 * 59.9850, 0.2)], seconds=60)
    ls, fams = read_ac(x)
    m = A.mains_high(ls, fams) or {}                  # measure's weak-mains stage (after the line rules found none)
    check(bool(m) and abs(m["f0_hz"] - 59.985) < 0.003, "two lines at x6 and x10 of 59.985 Hz: the mains", f"{m.get('f0_hz')}")
    x = tones_([(6 * 59.985, 0.2), (10 * 59.955, 0.2)], seconds=60)
    ls, fams = read_ac(x)
    m = A.mains_high(ls, fams)
    check(not m, "two lines 0.03 Hz apart on the fundamental: no mains", f"{(m or {}).get('f0_hz')}")


def test_a_tone_family_is_not_a_possible_bus():
    """PR113's case: an NTSC frame comb, and a steady family on 998.97 Hz (x1-x4) whose x2 and x4 are also 5 and 10 x
    399.587: no possible 400-Hz power; the family is read on its own."""
    print("a tone family is not a possible bus")
    fr = 29.9710                                       # PR113's frame line
    parts = [(k * fr, 0.06) for k in (1, 2, 3, 4, 6, 8, 10, 20, 40, 80, 120)] + [(k * 998.97, 0.12) for k in (1, 2, 3, 4)]
    x = tones_(parts, seconds=60)
    ls, fams = read_ac(x, fps=fr)
    check(not fams.get("bus") and not fams.get("bus_possible"), "no bus and no possible bus",
          f"{(fams.get('bus_possible') or {}).get('f0_hz')}")
    check(any(abs(c["f0_hz"] - 998.97) < 0.05 for c in fams.get("clocks", [])), "a steady family on 998.97 Hz",
          f"{[round(c['f0_hz'], 3) for c in fams.get('clocks', [])]}")


def test_a_clock_heard_through_the_frame_rate():
    """FLIR1's case: a clock family on 170.667 Hz (x1-x12) and the frame rate, with lines at k x 170.667 +- j x 29.97:
    they are the clock heard through the frame rate, not unexplained."""
    print("a clock heard through the frame rate")
    fr = 30 / 1.001
    C = 512 / 3
    parts = [(k * fr, 0.05) for k in (1, 2, 3, 4)] + [(k * C, 0.10) for k in range(1, 13)]
    parts += [(k * C + s * j * fr, 0.06) for k in (2, 3, 4, 6, 8) for j in (1, 2) for s in (1, -1)]
    x = tones_(parts, seconds=60)
    ls, fams = read_ac(x, fps=fr)
    fr_ = fams.get("framed", [])
    un = [L["hz"] for L in ls if not L["is"]]
    check(bool(fr_) and len(fr_[0]["members"]) >= 12, "the products are claimed as the clock through the frame rate",
          f"{[(g['of'], len(g['members'])) for g in fr_]}; unexplained {len(un)}")


def test_the_flyover_checks():
    """A pass whose curve turns over faster than the window (r0 / v < 1 s) gives r0 only as a bound; a well-resolved
    pass is a measurement."""
    print("the flyover's own checks")
    fs = A.FLY_FS
    t = np.arange(int(120 * fs)) / fs
    for r0, v, ok in ((900.0, 80.0, True), (40.0, 80.0, False)):
        f = A.doppler(t, 110.0, v, r0, 60.0)
        x = 0.3 * np.sin(2 * np.pi * np.cumsum(f) / fs) + 0.3 * np.sin(2 * np.pi * np.cumsum(2 * f) / fs)
        x = (x + RNG.normal(0, 0.05, len(t))).astype(np.float32)
        r = A.flyover(x, 80, 140, rest_hz=110.0)
        check(r is not None and r["measured"] == ok, f"r0 {r0:.0f} m at {v:.0f} m/s: measured is {ok}",
              f"{None if r is None else (r['r0_m'], r['v_ms'], r['checks'])}")


def test_the_p3_yields_to_the_c130():
    """A 68-Hz comb with the C-130's 8.13x tone and the T56's faint 23.38x: a C-130 only. With 23.38x alone: a P-3."""
    print("the P-3 yields to the C-130")
    F = 68.0
    base = [(F, 0.3), (2 * F, 0.2), (3 * F, 0.12), (4 * F, 0.08)]
    x = tones_(base + [(8.129 * F, 0.12), (23.38 * F, 0.08)])
    ls, fams = read_ac(x)
    n = named(fams)
    check("C-130" in n and "P-3 Orion" not in n, "with 8.13x and 23.38x: the C-130, not the P-3", f"{n}")
    x = tones_(base + [(23.38 * F, 0.08)])
    ls, fams = read_ac(x)
    n = named(fams)
    check(n == ["P-3 Orion"], "with 23.38x alone: the P-3", f"{n}")


def test_an_np2000_c130h():
    """A C-130H re-fitted with eight-bladed NP2000s: 136 Hz with the T56's 552.8-Hz tone at 4.0645x."""
    print("a C-130H with NP2000 propellers")
    x = tones_([(135.9, 0.25), (4.0645 * 135.9, 0.12)])
    ls, fams = read_ac(x)
    n = named(fams)
    check(n == ["C-130H"], "136 Hz with the engine's tone at 4.0645x: the re-fitted C-130H", f"{n}")



def main():
    for t in (test_a_four_bladed_propeller_in_flight, test_a_six_bladed_propeller_heard_alone,
              test_the_codecs_frames_are_the_codec, test_a_supply_is_a_clock, test_what_wanders_is_neither,
              test_noise_gives_nothing, test_a_short_record_is_read_coarsely, test_the_fold,
              test_what_looks_like_an_airframe_but_is_not, test_a_blade_pass_alone_identifies_nothing,
              test_the_field_rate_is_not_the_mains, test_two_supplies_and_the_pulldown,
              test_a_bus_on_the_field_comb_is_only_possible, test_a_pass_gives_speed_and_range,
              test_what_the_window_says, test_the_platform_names_the_engine, test_the_command,
              test_the_clips_own_sound_is_among_flickers_lookalikes, test_an_electronic_clock_is_not_something_turning,
              test_the_band_edge_records_an_earlier_encode, test_a_backgrounds_wall_the_loud_passages_pass,
              test_a_clocks_phase_finds_the_joins,
              test_rotorcraft_combs_are_not_mains, test_impulses_cut_edges_and_bursts,
              test_a_targeted_search_finds_a_weak_airframe, test_a_rotor_through_a_phone_is_no_t56,
              test_a_tone_beside_its_window_is_not_the_tone, test_a_comb_at_a_ratio_of_another_is_that_combs,
              test_two_agreeing_lines_are_the_mains, test_a_tone_family_is_not_a_possible_bus,
              test_a_clock_heard_through_the_frame_rate, test_the_flyover_checks, test_the_t56_familys_other_tone,
              test_an_np2000_c130h_is_not_named, test_a_mains_track_follows_the_grid):
        t()
    if traffic.WARNS:
        print(f"\n{len(traffic.WARNS)} WARN (a count on drawn data in the yellow, not failed): " + "; ".join(traffic.WARNS))
    print(f"\n{'OK' if not FAIL else 'FAILED'}: {len(FAIL)} failing check(s)" + ("" if not FAIL else "\n  " + "\n  ".join(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
