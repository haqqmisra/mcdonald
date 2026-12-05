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
        # the earlier encode's wall is set, not left to the encoder: ffmpeg 7.1 puts it at 12.05 kHz at 64 kb/s, ffmpeg 9
        # at 14.3 kHz (Windows run 135; Cannon's 9.0.2), too near the release's own to read as an earlier encode
        twice = _encoded(tmp, "twice", x, [["-ac", "2", "-c:a", "aac", "-b:a", "64k", "-cutoff", "12000"], release], eti)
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
    early = ["-ac", "2", "-c:a", "aac", "-b:a", "64k", "-cutoff", "12000"]  # a wall at 12 kHz, set: ffmpeg 9 left alone puts it at 14.3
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
    c = (after or {}).get("edges_compared") or {}
    check(c.get("verdict") == "two stages" and c.get("rise_db", 0) >= A.EDGE_PART_DB,
          "Ac15: the loud passages' spectrum rises over the background's just past its wall: two stages", f"{c}")


def test_one_filter_at_two_loudnesses():
    """IDEAS Ac15, Gimbal's case: one steep filter, heard through quiet background and loud passages alike, puts the
    quieter one's -30-dB mark lower (Gimbal: 13.80 against 14.07 kHz). Drawn: noise falling gently with frequency,
    quiet with loud bursts, through one 10th-order low-pass at 13 kHz, a fixed floor added after; the two edges differ,
    and the reading says one filter at two loudnesses, not two stages."""
    print("one filter at two loudnesses (Ac15)")
    rng = np.random.default_rng(1515)                       # its own draws: the other checks' stay as they were
    n = 48000 * 12
    f = np.fft.rfftfreq(n, 1 / 48000)
    shaped = lambda x, db: np.fft.irfft(np.fft.rfft(x) * 10 ** (db / 20), n)
    tilt = -7.0 * np.clip((f - 4000) / 4000, 0, 1)          # the background 7 dB duller over 8 kHz than the bursts
    x = shaped(rng.normal(0, 0.01, n), tilt)
    for s0 in (1, 5, 9):
        x[s0 * 48000:(s0 + 1) * 48000] += rng.normal(0, 0.15, 48000)
    steep = -np.clip((f - 12500) * 0.02, 0, 70)             # one filter: flat to 12.5 kHz, then 20 dB a kHz
    y = shaped(x, steep) + rng.normal(0, 1e-5, n)
    with tempfile.TemporaryDirectory() as tmp:
        _wav(os.path.join(tmp, "one.wav"), y)
        e = A.band_edge(os.path.join(tmp, "one.wav"))
    c = (e or {}).get("edges_compared") or {}
    check(e and not e.get("background") and c.get("verdict") == "one filter" and c["loud_edge_hz"] - c["bg_edge_hz"] >= 200,
          "one filter: the quieter seconds' edge lower by 200 Hz or more, not said apart, and said to be one filter",
          f"{e and (e['edge_hz'], e['kind'])}, {c}")


def test_two_supplies_in_one_short_piece():
    """IDEAS Ac13, PR106's case: 5 s holding two 400-Hz supplies 0.22 Hz apart (399.82 and 399.60, PR107's and PR111's),
    about one bin of the one 5-s piece, which the full-resolution step blends into one near 399.75. From the 3rd
    harmonic up they stand apart, and each is read from the harmonics that part them."""
    print("two supplies in one short piece (Ac13)")
    rng = np.random.default_rng(1313)                       # its own draws: the other checks' stay as they were

    def tones_(parts, seconds, noise):
        t = np.arange(int(seconds * FS)) / FS
        return (rng.normal(0, noise, len(t)) + sum(a * np.sin(2 * np.pi * hz * t + rng.uniform(0, 6.3))
                                                   for hz, a in parts)).astype(np.float32)
    x = tones_([(k * 399.82, a) for k, a in ((3, 0.3), (5, 0.15), (6, 0.15), (9, 0.15))]
               + [(k * 399.60, 0.2) for k in (5, 6, 7, 8, 9, 10)], 4.5, 0.5)
    ls, used, res, peaks = A.lines(x)
    fams, ls = A.families(ls, 48000, None, peaks, used, platform="aircraft")
    A.refine(x, fams)
    blend = (fams.get("bus") or {}).get("f0_hz")
    check(not ((fams.get("bus") or {}).get("refined") or {}).get("second"),
          "in 4.5 s (bins 0.22 Hz) the full-resolution step finds one supply, blending x3 of the other in", f"{blend}")
    pt = A.part_supplies(x, fams) or {}
    got = sorted(q["f0_hz"] for q in pt.get("supplies", []))
    check(len(got) == 2 and abs(got[0] - 399.60) < 0.03 and abs(got[1] - 399.82) < 0.03,
          "the two supplies read apart, each within 0.03 Hz", f"blend {blend}, parted {got}")
    x1 = tones_([(k * 399.82, 0.3) for k in range(1, 11)], 4.5, 0.5)
    ls, used, res, peaks = A.lines(x1)
    f1, ls = A.families(ls, 48000, None, peaks, used, platform="aircraft")
    A.refine(x1, f1)
    check(f1.get("bus") and A.part_supplies(x1, f1) is None, "one supply alone is not parted",
          f"{(f1.get('bus') or {}).get('f0_hz')}")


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


def test_a_steps_instant_is_placed_on_the_lines():
    """IDEAS Ac12: the scan knows a step's instant only to about +-0.2 s (PR113's eight joins gave it a period of
    19.986 s); placed on the carriers' own phase in 10-ms blocks, each join lands within a few milliseconds and the
    period within a millisecond of the 20 s drawn."""
    print("a step's instant placed on the clock lines (Ac12)")
    rng = np.random.default_rng(1212)                       # its own draws: the other checks' stay as they were
    T, every = 130.0, 20.0
    t = np.arange(int(T * FS)) / FS
    marks = np.arange(every, T, every)
    warp = sum(np.where(t >= m, 0.74e-3, 0.0) for m in marks)
    x = rng.normal(0, 1.0, len(t))
    for f0, ks, a in ((60.011, (1, 3, 5, 7, 9), 0.3), (399.6, (1, 2, 3, 4, 5), 0.3)):
        for k in ks:
            x += a * np.sin(2 * np.pi * k * f0 * (t + warp) + rng.uniform(0, 6.3))
    ls, used, res, peaks = A.lines(x)
    fams, ls = A.families(ls, 48000, None, peaks, used, platform="aircraft")
    A.refine(x, fams)
    A.refine_combs(x, fams, ls)
    r = A.timing(x, fams, ls) or {}
    st = [q for q in r.get("steps", []) if q["timing"]]
    off = [min(abs(q["t_s"] - m) for m in marks) for q in st]
    check(len(st) == len(marks) and all(q["placed"] for q in st) and max(off, default=1) < 0.01,
          f"{len(marks)} joins, each placed within 10 ms of where it was drawn (the scan alone: +-0.2 s)",
          f"{[(q['t_scan_s'], q['t_s']) for q in st]}")
    pr = r.get("period") or {}
    check(pr.get("p_err_s") is not None and abs(pr["p_s"] - every) < max(1e-3, 3 * pr["p_err_s"]) and pr["p_err_s"] < 2e-3
          and abs(pr["offset_s"]) < 0.01,
          "the period from the placed instants within a millisecond of 20 s, its marks from the record's start",
          f"{pr}")
    check("+-" in A.timing_said(r) and "its marks at" in A.timing_said(r), "said with its error", A.timing_said(r)[-260:])


def _wav2(path, left, right, fs=48000):
    """A two-channel 16-bit WAV of left and right (each already within +-1)."""
    y = np.column_stack([left, right])
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(fs)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())


def test_chunk_marks_found_blind():
    """IDEAS Ac11: PR36, PR44, PR113 and AARO's PR-002 carry a mark every 19.99929 s: the sound was processed in pieces
    of 20.000 s, each starting with a fade-in from nought, and 34 samples (0.71 ms at 48 kHz) were lost at each join.
    Drawn: a quiet channel so processed, beside a busy channel (sound that comes and goes many times a second). The
    quiet one gives the period to a few microseconds and its marks to the sample, with a small chance; the busy one is
    not read; the quiet channel unprocessed, or with as many drops at random instants, gives no period."""
    print("chunk marks found blind (Ac11)")
    fs, T, piece, lost = 48000, 130.0, 20.0, 34
    rng = np.random.default_rng(1127)
    n = int(T * fs) + 10 * lost
    quiet = rng.normal(0, 0.003, n)
    out, k, pos = [], 0, 0
    while pos < n:                                  # each 20-s piece loses its first 34 samples and fades in
        seg = quiet[pos + lost:pos + int(piece * fs)].copy()
        if k:
            ramp = int((0.0025 if k % 2 else 0.013) * fs)
            seg[:ramp] *= np.linspace(0, 1, ramp)
        out.append(seg)
        pos += int(piece * fs)
        k += 1
    left = np.concatenate(out)[:int(T * fs)]
    gate = np.repeat(rng.random(int(T * 30)) < 0.5, int(fs / 30) + 1)[:int(T * fs)]
    busy = rng.normal(0, 0.1, int(T * fs)) * np.where(gate, 1.0, 0.01)
    joins = np.arange(1, 7) * (piece - lost / fs)
    with tempfile.TemporaryDirectory() as d:
        _wav2(os.path.join(d, "joined.wav"), left, busy)
        r = A.chunk_marks(os.path.join(d, "joined.wav")) or {}
        pr = r.get("period") or {}
        ch = {c["channel"]: c for c in r.get("channels", [])}
        check(pr.get("channel") == "left" and abs(pr.get("p_s", 0) - (piece - lost / fs)) < 2e-5 and pr.get("hits") == 6
              and pr.get("chance", 1) < 1e-3,
              "the quiet channel: 6 of 6 marks on 19.99929 s (20 s less 34 samples), found blind, a small chance",
              f"{ {k_: pr.get(k_) for k_ in ('channel', 'p_s', 'p_err_s', 'hits', 'marks', 'chance', 'rms_ms')} }")
        check(pr.get("samples") and max(abs(s_ - j * fs) for s_, j in zip(pr["samples"], joins)) <= 3,
              "each mark placed within 3 samples of its join", f"{pr.get('samples')} vs {[int(round(j * fs)) for j in joins]}")
        check(not ch.get("right", {}).get("read", True), "the busy channel is not read (its own drops many a second)",
              f"{ch.get('right')}")
        check("Chunk marks" in A.marks_said(r) and A.marks_plainly(r), "said, and in plain words", A.marks_said(r)[:160])
        plain = quiet[:int(T * fs)].copy()
        _wav2(os.path.join(d, "plain.wav"), plain, busy)
        r0 = A.chunk_marks(os.path.join(d, "plain.wav")) or {}
        check(r0.get("period") is None, "the quiet channel unprocessed: no period", f"{r0.get('period')}")
        hit = plain.copy()
        for t_ in rng.uniform(1, T - 1, 12):            # as many notches, at random instants
            i = int(t_ * fs)
            ramp = int(0.01 * fs)
            hit[i:i + ramp] *= np.linspace(0, 1, ramp)
        _wav2(os.path.join(d, "random.wav"), hit, busy)
        r1 = A.chunk_marks(os.path.join(d, "random.wav")) or {}
        check(r1.get("period") is None, "twelve such notches at random instants: no period",
              f"{[(c['channel'], c.get('drops'), (c.get('period') or {}).get('chance')) for c in r1.get('channels', [])]}")
        # at 8 kHz (a phone's or a recorder's rate): blocks of six samples and a fall held 3 ms (24 samples), so the
        # 13-ms fade-ins are seen (a 2.5-ms one is not)
        n8 = int(T * 8000) + 100
        q8 = rng.normal(0, 0.003, n8)
        out8, k, pos = [], 0, 0
        while pos < n8:
            seg = q8[pos + 6:pos + int(piece * 8000)].copy()
            if k:
                ramp = int(0.013 * 8000)
                seg[:ramp] *= np.linspace(0, 1, ramp)
            out8.append(seg)
            pos += int(piece * 8000)
            k += 1
        _wav(os.path.join(d, "eight.wav"), np.concatenate(out8)[:int(T * 8000)], fs=8000)
        r8 = A.chunk_marks(os.path.join(d, "eight.wav")) or {}
        p8 = r8.get("period") or {}
        check(abs(p8.get("p_s", 0) - (piece - 6 / 8000)) < 1e-4 and p8.get("hits", 0) >= 5,
              "the same at 8 kHz (six samples lost a piece): found", f"{ {k_: p8.get(k_) for k_ in ('p_s', 'hits', 'marks', 'chance')} }")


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
    r = A.impulses(x, platform="aircraft")
    reg = [b for b in r["bursts"] if b["regular"]]
    check(len(reg) == 2 and all(abs(b["per_min"] - 200) < 8 for b in reg) and r["within"] and "GAU-23" in r["within"][0],
          "two bursts 0.3 s apart on an aircraft: 200 a minute, within the GAU-23/A's rate",
          f"{[(b['per_min'], b['n'], b['regular']) for b in r['bursts']]}, {r['within']}, {r['edges']}")
    r = A.impulses(x)
    check(len([b for b in r["bursts"] if b["regular"]]) == 2 and not r["within"],
          "the same bursts on the ground: regular, and no gun's rate set against them", f"{r['within']}")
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


def test_a_shots_echo_is_counted_with_it():
    """One sound event, one count (round 5): a shot's echo -- later, weaker, and short -- is grouped with it on the
    ground, within ECHO_S, but inside a cabin only within ECHO_CABIN_S; a shot that follows, weaker but held as a shot
    is, stands alone; small clicks far under a shot near them are not counted, and alone they are; an event's time is
    its blast's peak, not its block's start. (Its own generator: the shared RNG's draws for later checks are kept.)"""
    print("a shot's echo is counted with it")
    rng = np.random.default_rng(20261127)
    n = int(20 * FS)

    def shot(x, t0, amp, tau=0.006, ms=20):
        i, k = int(t0 * FS), int(ms * 1e-3 * FS)
        x[i:i + k] += amp * np.exp(-np.arange(k) / (tau * FS)) * rng.normal(0, 1.0, k)

    shots = np.arange(3.0, 17.0, 1.5)                    # ten shots, 1.5 s apart
    x = rng.normal(0, 0.005, n)
    for t0 in shots:
        shot(x, t0, 1.0)
        shot(x, t0 + 0.30, 0.25)                         # its echo, 12 dB down, 0.3 s later (a berm 50 m away)
    r = A.impulses(x)
    check(r["onsets"] == 20 and r["events"] == 10 and r["echoes"] == 10,
          "ten shots, each with an echo 0.3 s later and 12 dB down: 20 onsets, 10 events on the ground",
          f"onsets {r['onsets']}, events {r['events']}, echoes {r['echoes']}, masked {r['masked']}")
    r = A.impulses(x, platform="aircraft")
    check(r["events"] == 20 and r["echoes"] == 0,
          "the same inside an aircraft's cabin: no echo comes 0.3 s late there, so 20 events",
          f"events {r['events']}, echoes {r['echoes']}")
    y = rng.normal(0, 0.005, n)
    for t0 in shots:
        shot(y, t0, 1.0)
        shot(y, t0 + 0.30, 0.4, tau=0.06, ms=200)        # a second shot 8 dB down (a phone's gain dropped), held long
    r = A.impulses(y)
    check(r["events"] == 20, "a weaker second shot 0.3 s later that holds as a shot does: not an echo (20 events)",
          f"events {r['events']}, echoes {r['echoes']}")
    v = rng.normal(0, 0.005, n)
    k = int(0.15 * FS)
    ramp = 10 ** (np.minimum(0, -40 + 0.6 * np.arange(k) / (FS / 1000)) / 20)   # a syllable swells 0.6 dB a millisecond
    for t0 in shots:
        i = int(t0 * FS)
        v[i:i + k] += ramp * np.sin(2 * np.pi * 900 * np.arange(k) / FS) * rng.uniform(0.7, 1.0)
        shot(v, t0 + 0.30, 0.25)                         # a weaker click after it
    r = A.impulses(v)
    check(r["echoes"] == 0 and r["events"] == 20,
          "a sound that swells (a syllable) leaves no echo of its own: the weaker click after it stands (20 events)",
          f"events {r['events']}, echoes {r['echoes']}, masked {r['masked']}")
    z = rng.normal(0, 0.0005, n)
    clicks = np.arange(1.1, 19.0, 0.37)
    for t0 in clicks:
        shot(z, t0, 0.01, ms=5)                          # small clicks, 40 dB under the shot to come
    rz = A.impulses(z.copy())
    shot(z, 10.0, 1.0)
    r = A.impulses(z)
    near = [c for c in clicks if abs(c - 10.0) <= A.MASK_S]
    check(rz["events"] >= len(clicks) - 2 and r["masked"] >= len(near) - 3 and r["events"] <= rz["events"] - len(near) + 4,
          "small clicks 40 dB under a shot within 2 s of it are not counted; alone they are",
          f"alone {rz['events']} of {len(clicks)}; with the shot {r['events']}, masked {r['masked']} ({len(near)} within 2 s)")
    w = rng.normal(0, 0.001, n)
    i0 = int(7.0 * FS) + 37                              # mid-block
    w[i0 - 8:i0] += 0.2 * rng.normal(0, 1, 8)            # the shot's first arrival, then its blast's peak
    w[i0] += 1.0
    on, _ = A._impulse_onsets(w)
    q = [o for o in on if abs(o["t_s"] - 7.0) < 0.05]
    check(len(q) == 1 and abs(q[0]["t_s"] - i0 / FS) <= 0.0002 and q[0]["block_s"] <= q[0]["t_s"],
          "an event's time is its blast's peak (within 0.2 ms), not its block's start",
          f"{[(o['t_s'], o['block_s']) for o in q]} for {i0 / FS:.4f} s")


def test_syllables_are_not_shots():
    """Ac23 (round 5): a regular run of voiced sounds -- syllables at a speaker's pitch -- is set against no gun, where
    noise-like shots at the same rhythm are within the GAU-23/A's rate; and "most within" means more than half of the
    regular bursts. (Its own generator, as the echo check's.)"""
    print("syllables are not shots")
    rng = np.random.default_rng(20261130)
    n = int(20 * FS)

    def syllable(x, t0, f0=130.0, ms=120):
        k = int(ms * 1e-3 * FS)
        t = np.arange(k) / FS
        env = np.minimum(1, t / 0.008) * np.exp(-t / 0.08)
        v = sum(np.sin(2 * np.pi * h * f0 * t + rng.uniform(0, 6.3)) / h for h in range(1, 25))
        i = int(t0 * FS)
        x[i:i + k] += 0.3 * env * v

    def shot(x, t0):
        k = int(0.02 * FS)
        i = int(t0 * FS)
        x[i:i + k] += np.exp(-np.arange(k) / (0.004 * FS)) * rng.normal(0, 1.0, k)

    times = list(np.arange(4.0, 6.5, 0.32)) + list(np.arange(12.0, 14.5, 0.32))   # two runs at 188 a minute
    v = rng.normal(0, 0.003, n)
    for t0 in times:
        syllable(v, t0, f0=rng.uniform(110, 150))
    r = A.impulses(v, platform="aircraft")
    reg = [b for b in r["bursts"] if b["regular"]]
    check(reg and all(b["syllables"] and not b["within"] for b in reg) and not r["within"]
          and "syllables" in A.impulses_said(r) and "GAU-23" not in A.impulses_said(r)
          and A.impulses_plainly(r) is None,
          "two regular runs of voiced syllables at 188 a minute: syllables, set against no gun",
          f"{[(b['per_min'], b['voiced'], b['within']) for b in r['bursts']]}, {r['within']}")
    s = rng.normal(0, 0.003, n)
    for t0 in times:
        shot(s, t0)
    r = A.impulses(s, platform="aircraft")
    reg = [b for b in r["bursts"] if b["regular"]]
    check(len(reg) == 2 and not any(b["syllables"] for b in reg) and r["within"] and "GAU-23" in r["within"][0],
          "noise-like shots at the same rhythm: within the GAU-23/A's rate",
          f"{[(b['per_min'], b['voiced'], b['within']) for b in reg]}, {r['within']}")
    h = rng.normal(0, 0.003, n)
    for t0 in list(np.arange(4.0, 6.5, 0.32)) + list(np.arange(12.0, 13.6, 0.2)):   # 188 and 300 a minute
        shot(h, t0)
    r = A.impulses(h, platform="aircraft")
    reg = [b for b in r["bursts"] if b["regular"]]
    check(len(reg) == 2 and sum(bool(b["within"]) for b in reg) == 1 and not r["within"],
          "one regular burst within the GAU-23/A's rate and one too fast: half is not most, no gun's rate",
          f"{[(b['per_min'], b['within']) for b in reg]}, {r['within']}")


def test_speech_is_optional_and_said_plainly():
    """`speech` (round 5): without faster-whisper it says so and reads nothing; the radio prompt holds the phraseology
    it is for; a reading is said with its times and as a guide only; and where faster-whisper and the fast model are on
    the computer already, silence and noise give no words (Whisper's stock phrases on noise are not taken)."""
    print("speech is optional and said plainly")
    saved = sys.modules.get("faster_whisper", "absent")
    sys.modules["faster_whisper"] = None                 # as if not installed
    try:
        r = A.speech(np.zeros(FS, np.float32))
    finally:
        if saved == "absent":
            sys.modules.pop("faster_whisper", None)
        else:
            sys.modules["faster_whisper"] = saved
    check(r == dict(available=False, note=r.get("note")) and "pip install" in r["note"] and "not read" in A.speech_said(r),
          "without faster-whisper: nothing read, and the window says how to install it", f"{r}")
    nato = ("alpha bravo charlie delta echo foxtrot golf hotel india juliett kilo lima mike november oscar papa quebec "
            "romeo sierra tango uniform victor whiskey x-ray yankee zulu niner").split()
    words = A.SPEECH_PROMPTS["radio"].lower().replace(",", " ").replace(".", " ").split()
    check(all(w in words for w in nato), "the radio prompt holds the NATO alphabet and niner",
          f"missing {[w for w in nato if w not in words]}")
    check(A.SPEECH_VAD is True and A.SPEECH_BEAM == 5, "the voice-activity gate on by default (without it, words on noise), beam 5",
          f"vad {A.SPEECH_VAD}, beam {A.SPEECH_BEAM}")
    check("no voice gate" in A.speech_said(dict(available=True, model="m", prompt=None, vad=False, segments=[], words=0)),
          "a reading without the gate says that words on noise are possible")
    said = A.speech_said(dict(available=True, model="m", prompt="radio", segments=[dict(t0_s=1.0, t1_s=2.5, text="Roger.")],
                              words=1))
    check("[1.0-2.5 s] Roger." in said and "guide" in said and "prompt radio" in said,
          "a reading is said with its times, as a guide to what was said", said)
    check("none heard" in A.speech_said(dict(available=True, model="m", prompt=None, segments=[], words=0)),
          "an empty reading says none was heard")
    rng0 = np.random.default_rng(20261129)
    v = rng0.normal(0, 0.003, 12 * FS)
    tt = np.arange(2 * FS) / FS
    v[5 * FS:7 * FS] += 0.1 * np.sin(2 * np.pi * 800 * tt) * (1 + np.sin(2 * np.pi * 4 * tt))   # a voice-band burst
    band = A._speech_band(v)
    check(A._speech_over(band, 5.0, 7.0) >= A.SPEECH_GUARD_DB > A._speech_over(band, 1.0, 4.0),
          "ungated, a segment is kept where the speech band stands out of the record's quiet, not over the quiet itself",
          f"{A._speech_over(band, 5.0, 7.0):.1f} and {A._speech_over(band, 1.0, 4.0):.1f} dB")
    try:
        import faster_whisper  # noqa: F401 -- installed?
        from faster_whisper.utils import download_model
        download_model(A.SPEECH_FAST, local_files_only=True)
    except Exception as e:                               # noqa: BLE001 -- not installed, or the model not downloaded
        print(f"  SKIP  speech on silence and noise: {type(e).__name__} ({A.SPEECH_FAST} not on this computer)")
        return
    rng = np.random.default_rng(20261128)
    quiet = A.speech(np.zeros(10 * FS, np.float32), model=A.SPEECH_FAST)
    hiss = A.speech(rng.normal(0, 0.02, 10 * FS).astype(np.float32), model=A.SPEECH_FAST)
    check(quiet["words"] == 0 and hiss["words"] == 0 and quiet["vad"],
          f"{A.SPEECH_FAST}, gated: 10 s of silence and of noise give no words", f"{quiet['words']} and {hiss['words']} words")
    open_ = A.speech(rng.normal(0, 0.02, 10 * FS).astype(np.float32), model=A.SPEECH_FAST, vad=False)
    check(open_["words"] == 0 and open_["vad"] is False, f"{A.SPEECH_FAST}, ungated: steady noise gives no words (the band guard)",
          f"{open_['words']} words")


def test_a_quiet_record_is_raised_for_the_gate():
    """Silero's gate answers to a voice's absolute level (it hears none under about -50 dBFS), so a quiet record is also
    read raised (`_speech_raised`): its speech band's quiet set at SPEECH_QUIET_DB, never lowered, held under
    SPEECH_LIMIT_DB around anything loud; a loud record and digital silence are left as they are; only the spans the
    as-recorded gate did not hear are added (`_spans_less`), and the words heard so are said as raised."""
    print("a quiet record is raised for the gate")
    rng = np.random.default_rng(20261203)
    x = rng.normal(0, 10 ** (-90 / 20), 20 * FS).astype(np.float32)    # a quiet outdoor microphone's floor
    tt = np.arange(FS) / FS
    x[10 * FS:11 * FS] += 0.5 * np.sin(2 * np.pi * 1000 * tt)             # one loud burst (-6 dBFS)
    xr, g = A._speech_raised(x)
    q0, q1 = A._speech_band(x)[1], A._speech_band(xr)[1]
    check(abs(g - (A.SPEECH_QUIET_DB - q0)) < 0.01 and abs(q1 - A.SPEECH_QUIET_DB) < 1.0,
          "a quiet record's speech band is raised so that its quiet stands at SPEECH_QUIET_DB",
          f"quiet {q0:.1f} -> {q1:.1f} dBFS, gain {g:.1f} dB")
    lim = 10 ** (A.SPEECH_LIMIT_DB / 20)
    far = np.std(xr[2 * FS:7 * FS]) / np.std(x[2 * FS:7 * FS])
    check(np.abs(xr).max() <= lim + 1e-6 and np.abs(xr[10 * FS:11 * FS]).max() > 0.5 and abs(20 * np.log10(far) - g) < 0.1,
          "the gain is held back around the burst, under SPEECH_LIMIT_DB, and full away from it",
          f"peak {np.abs(xr).max():.3f}, burst {np.abs(xr[10 * FS:11 * FS]).max():.3f}, away {20 * np.log10(far):.1f} dB")
    loud = rng.normal(0, 0.02, 5 * FS).astype(np.float32)
    check(A._speech_raised(loud)[1] == 0.0 and A._speech_raised(loud)[0] is loud
          and A._speech_raised(np.zeros(FS, np.float32))[1] == 0.0,
          "a record already loud enough, and digital silence, are read as they are")
    check(A._spans_less([dict(start=0, end=100)], [dict(start=50, end=60), dict(start=20, end=30)], 5)
          == [(0, 20), (30, 50), (60, 100)] and A._spans_less([dict(start=0, end=100)], [dict(start=3, end=97)], 5) == []
          and A._spans_less([dict(start=0, end=10)], [], 5) == [(0, 10)],
          "only what the as-recorded gate did not hear is added, in spans long enough to read")
    said = A.speech_said(dict(available=True, model="m", prompt=None, vad=True, raised_db=44.6, raised_words=1, words=2,
                              segments=[dict(t0_s=1.0, t1_s=2.0, text="Roger."),
                                        dict(t0_s=5.0, t1_s=6.0, text="Hello.", raised=True)]))
    check("raised 45 dB" in said and "[5.0-6.0 s, raised] Hello." in said and "[1.0-2.0 s] Roger." in said
          and "birds" in said, "words heard only when raised are marked, with the gain and their caveat", said)
    check(A.SPEECH_RAISE is True, "the raised reading is on by default (off: `--speech-raise off`)")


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


def test_a_rotor_heard_from_above_its_low_cut():
    """A CH-47 through a phone whose low cut took x1 and x2: the lines read its even members as a series on 2 F (and
    nothing on F, for want of a member at x1 or x2), while its whole comb stands member by member from x3. The search
    names it: a series on 2 F, 3 F, or 4 F is F's own comb heard from above where F's long comb stands (`read_high`,
    round 5). A comb on 2 F alone (nothing between its members) is still nobody's CH-47."""
    print("a rotor heard from above its low cut")
    F = 11.25
    x = tones_([(k * F, 0.25 if k % 2 == 0 else 0.035) for k in range(3, 25)] + [(61.44 * F, 0.2)], seconds=60)
    ls, fams = read_ac(x)
    q = {s.split()[0]: v for s, v in ((q["airframe"], q) for q in A.airframe_search(x, fams))}["CH-47"]
    series = [round(s["f0_hz"], 2) for s in fams.get("series", [])]
    check(any(abs(G - 2 * F) < 0.1 for G in series) and q["identified"] and q["long_comb"],
          "a CH-47 heard from x3, its even members a series on 2 F, is named",
          f"series {series}; named {q['identified']}, long comb {q['long_comb']} (p {q['long_p']}), on other {q['on_other']}")
    x = tones_([(k * F, 0.25) for k in range(4, 25, 2)] + [(61.44 * F, 0.2)], seconds=60)
    ls, fams = read_ac(x)
    q = {s.split()[0]: v for s, v in ((q["airframe"], q) for q in A.airframe_search(x, fams))}["CH-47"]
    check(not q["identified"] and not q["long_comb"], "a comb on 2 F alone, with the same tone, is not",
          f"named {q['identified']}, long comb {q['long_comb']}, on other {q['on_other']}")


def test_a_rotor_under_the_records_cut():
    """An H-60 through a phone that cut its sound under 60 Hz: the rotor's 17.24 and 34.5 Hz are gone, x3-x8 and the
    tail rotor's 79.5 Hz are kept. The record's own cut is read from its floor (`low_cut`), and a rotor whose blade-pass
    lies under it is read as one under the band is: from its members over the cut, five of its first six standing.
    Named. A comb on 2 F with the same tone (its even members only over the cut) is not."""
    print("a rotor under the record's own cut")
    from scipy.signal import butter, sosfilt
    F = 17.24
    hp = lambda x: sosfilt(butter(4, 60.0, btype="high", fs=FS, output="sos"), x).astype(np.float32)
    x = hp(tones_([(k * F, 0.08) for k in range(1, 9)] + [(4.611 * F, 0.08)], seconds=60))
    cut = A.low_cut(x)
    ls, fams = read_ac(x)
    got = named(fams, x)
    check(36 <= cut <= 60 and any("H-60" in n for n in got), "an H-60 heard from x3 over a 60-Hz cut is named",
          f"cut {cut} Hz; named {got}; series {[round(s['f0_hz'], 2) for s in fams.get('series', [])]}")
    x = hp(tones_([(k * F, 0.08) for k in range(2, 9, 2)] + [(4.611 * F, 0.08)], seconds=60))
    ls, fams = read_ac(x)
    got = named(fams, x)
    check(not any("H-60" in n for n in got), "a comb on 2 F with the same tone is not", f"named {got}")
    x = tones_([(k * F, 0.08) for k in range(1, 9)] + [(4.611 * F, 0.08)], seconds=60)
    check(A.low_cut(x) == A.BAND[0], "a record with its low end kept has no cut", f"cut {A.low_cut(x)}")


def test_a_rotor_over_the_records_cut():
    """An Osprey at 333 rpm through a chain that cut its sound under 90 Hz (steeply), as a phone's chain does: the cut
    taken before the chain's own floor is added (its codec's, 26 dB down), so the proprotors' 16.6, 33.2, and 49.8 Hz
    are gone under that floor. The record's own cut is read from its floor (`low_cut`), and the rotor's comb is read over it: its long comb
    from the cut up, and SEARCH_MOST of its first six members over the cut (x4-x9), not of x1-x6, three of which the
    chain did not keep. Named. A comb on 2 F with the same tone is not; a record with its low end kept has no cut."""
    print("a rotor read over the record's own cut")
    from scipy.signal import butter, sosfilt
    F = 16.61
    def phone(parts):
        x = sosfilt(butter(8, 90.0, btype="high", fs=FS, output="sos"), tones_(parts, seconds=60))
        return (x + RNG.normal(0, 0.05, len(x))).astype(np.float32)
    x = phone([(k * F, 0.03) for k in range(1, 25)] + [(55.49 * F, 0.03)])
    cut = A.low_cut(x)
    ls, fams = read_ac(x)
    q = {s.split()[0] + (" 333" if "333" in s else ""): v for s, v in ((q["airframe"], q) for q in A.airframe_search(x, fams))}
    q = q.get("MV-22/CV-22 333") or {}
    check(42 <= cut <= 85 and q.get("identified") and q.get("long_comb"), "an Osprey heard from x4 over a 90-Hz cut is named",
          f"cut {cut} Hz; named {q.get('identified')}, present {q.get('present')}, long comb {q.get('long_comb')} (p {q.get('long_p')})")
    x = phone([(k * F, 0.03) for k in range(2, 25, 2)] + [(55.49 * F, 0.03)])
    ls, fams = read_ac(x)
    got = named(fams, x)
    check(not any("MV-22" in n for n in got), "a comb on 2 F with the same tone is not", f"named {got}")
    x = tones_([(k * F, 0.03) for k in range(1, 25)], seconds=60)
    check(A.low_cut(x) == A.BAND[0], "a record with its low end kept has no cut", f"cut {A.low_cut(x)}")


def test_one_osprey_one_setting_at_a_time():
    """An Osprey through a chain that cut its sound under 90 Hz, both settings' combs read over the cut: its 397-rpm comb
    whole (x1-x24) with its tone, and beside it a 333-rpm comb missing its 6th and 7th members (four of its first six
    over the cut standing) with its tone. Heard at the same times, the 333-rpm setting yields to the 397 (it stands on
    fewer members, its fundamental not asked): one setting is named. Heard one after the other (40 s each, an Osprey
    converting), both are named (`_settings_apart`)."""
    print("one Osprey, one setting at a time")
    from scipy.signal import butter, sosfilt
    F1, F2 = 16.61, 19.80
    c1 = [(k * F1, 0.03) for k in range(1, 25) if k not in (6, 7)] + [(55.49 * F1, 0.03)]
    c2 = [(k * F2, 0.03) for k in range(1, 25)] + [(55.49 * F2, 0.03)]
    chain = lambda x: (sosfilt(butter(8, 90.0, btype="high", fs=FS, output="sos"), x)  # noqa: E731
                       + RNG.normal(0, 0.05, len(x))).astype(np.float32)
    key = lambda q: next((r for r in ("333", "397", "410") if r + " rpm" in q["airframe"]), "")  # noqa: E731

    def osprey(x):
        ls, fams = read_ac(x)
        rows = {key(q): q for q in A.airframe_search(x, fams) if q["airframe"].startswith("MV-22")}
        return {k for k, q in rows.items() if q["identified"]}, rows
    got, rows = osprey(chain(tones_(c1 + c2, seconds=80)))
    check(got == {"397"} and rows["333"].get("yields_to"), "both combs at once: only the 397-rpm setting is named",
          f"named {sorted(got)}; 333 yields to {rows['333'].get('yields_to')}, under the cut {rows['333'].get('under_cut')}")
    x = np.concatenate([tones_(c1, seconds=40), tones_(c2, seconds=40)])
    got, rows = osprey(chain(x))
    check(got == {"333", "397"}, "one after the other: both settings are named", f"named {sorted(got)}; "
          f"333 yields to {rows['333'].get('yields_to')}")


def test_a_propeller_in_the_window_of_a_comb_read_over_the_cut():
    """A rotor's comb read over the record's own low cut (its fundamental not asked) is asked whether a propeller turns
    inside the rotor's window (`shaft_in_window`, SEARCH_SHAFT_FREED): a C-130J's shaft orders (17.0 Hz, its 102-Hz
    blade-pass far over the rest) under a 30-Hz cut, with an H-60's x3, x4, x5, and x7 on 17.27 Hz and its tone, its x2
    and x6 given by the flanks of the propeller's 34.0 and 102.0 Hz (as a C-130J cabin over NASA D024 gave them, held-out
    2026-11-25 DVIDS 826391): not named, and named without the guard. The same comb whole, with no propeller: named."""
    print("a propeller in the window of a comb read over the cut")
    from scipy.signal import butter, sosfilt
    rng = np.random.default_rng(3)
    n = int(40 * FS)
    t = np.arange(n) / FS

    def wander(hz, amp, rel=0.004, tau=2.0):
        k = int(tau * FS)
        ker = np.hanning(k)
        w = np.convolve(rng.normal(0, 1, n + k), ker / ker.sum(), mode="valid")[:n]
        return amp * np.sin(2 * np.pi * np.cumsum(hz * (1 + rel * w / (w.std() + 1e-12))) / FS + rng.uniform(0, 6.3))

    def record(own, lean):
        x = sosfilt(butter(8, 30.0, btype="high", fs=FS, output="sos"), rng.normal(0, 1, n))
        for k in own:
            x += 0.05 * np.sin(2 * np.pi * k * 17.27 * t + rng.uniform(0, 6.3))
        x += 0.06 * np.sin(2 * np.pi * 4.611 * 17.27 * t)
        for hz, amp in lean:
            x += wander(hz, amp)
        return x.astype(np.float32)

    def h60(x, guard=True):
        ls, fams = read_ac(x)
        A.SEARCH_SHAFT_FREED = guard
        try:
            return next(q for q in A.airframe_search(x, fams) if q["airframe"].startswith("H-60"))
        finally:
            A.SEARCH_SHAFT_FREED = True
    x = record((3, 4, 5, 7), ((34.0, 0.5), (102.0, 3.0)))
    q, q0 = h60(x), h60(x, guard=False)
    check(not q["identified"] and q.get("shaft_of") == "C-130J" and q0["identified"],
          "a C-130J's shaft orders in the window: the comb over the cut is not an H-60's",
          f"named {q['identified']} (shaft of {q.get('shaft_of')}, under the cut {q.get('under_cut')}); without the guard {q0['identified']}")
    q = h60(record((2, 3, 4, 5, 6, 7), ()))
    check(q["identified"] and q.get("under_cut"), "the same comb whole, no propeller: named",
          f"named {q['identified']}, under the cut {q.get('under_cut')}, shaft of {q.get('shaft_of')}")


def test_the_low_cut_is_said():
    """The record's low cut (`low_cut`) is said in the finding and in plain words (`low_cut_said`, `low_cut_plainly`):
    nothing where the record is not cut; where it is, that it moves no pitch, and which rotors' lowest tone lies under it
    (so that an absent rotor fundamental says nothing); over the phones' own cuts, that a call or an app's copy cuts so.
    `measure` reads it: a record cut under 60 Hz by an 8th-order high-pass reads a cut there, white noise none."""
    print("the low cut is said")
    check(A.low_cut_said(A.BAND[0]) == "" and A.low_cut_plainly(A.BAND[0]) is None, "no cut: nothing said")
    p = A.low_cut_plainly(42.0)
    check("42 Hz" in p and "moves no pitch" in p and "Osprey" in p and "says nothing" in p and "call" not in p,
          "a 42-Hz cut, in plain words: no pitch moved; the rotors' lowest tones under it", p)
    check("call" in A.low_cut_plainly(150.0) and "call" in A.low_cut_said(150.0), "a 150-Hz cut: a call's or an app's copy")
    check("H-60" in A.low_cut_said(25.0) and "CH-53E" not in A.low_cut_said(25.0) and "CH-53E" in A.low_cut_said(72.0),
          "the rotors named are those whose blade-pass lies under the cut", A.low_cut_said(25.0))
    fields = dict(audio_streams=[{}], silent=False, lines=[], families={}, windows=10, peak_dbfs=-3.0, low_cut_hz=42.0)
    head, rest = A.plainly(fields)
    check(any("under about 42 Hz" in q for q in rest) and "Under 42 Hz" in A.finding(fields),
          "the finding and the plain words say it", f"{head} {rest}")
    from scipy.signal import butter, sosfilt
    x = RNG.normal(0, 1, int(30 * 48000))
    with tempfile.TemporaryDirectory() as d:
        _wav(os.path.join(d, "cut.wav"), sosfilt(butter(8, 60.0, btype="high", fs=48000, output="sos"), x))
        _wav(os.path.join(d, "flat.wav"), x)
        cut = A.measure(os.path.join(d, "cut.wav"), fps=30, platform="hand").fields.get("low_cut_hz")
        flat = A.measure(os.path.join(d, "flat.wav"), fps=30, platform="hand").fields.get("low_cut_hz")
    check(cut is not None and 36 <= cut <= 60 and flat == A.BAND[0], "measure reads the cut", f"cut {cut}, flat {flat}")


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


def _wandering_rotor(seed, tone="in step", wander=0.0025, amp=0.015, seconds=60.0, F=11.25):
    """Noise and a CH-47-like comb (x2 to x8 of 11.25 Hz, or of `F`) that wanders slowly by `wander`, with a weak tone at
    61.44x: 'in step' with the comb, 'steady' (holding its own frequency at 61.44 x the mean blade-pass), or None."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * FS)) / FS
    ph = 2 * np.pi * np.cumsum(F * (1 + wander * np.sin(2 * np.pi * 0.037 * t + rng.uniform(0, 6.3)))) / FS
    x = rng.normal(0, 1.0, len(t))
    for k in range(2, 9):
        x += 0.3 / (1 + 0.15 * (k - 2)) * np.sin(k * ph + rng.uniform(0, 6.3))
    if tone == "in step":
        x += amp * np.sin(61.44 * ph)
    elif tone == "steady":
        x += amp * np.sin(2 * np.pi * 61.44 * F * t)
    return x.astype(np.float32)


def test_a_tone_in_step_with_a_wandering_comb():
    """Order tracking without a tachometer (`tone_in_step`): a rotor's comb that wanders a quarter of a per cent spreads
    its 691-Hz tone over 3.5 Hz, and no 4-s window holds it; followed in step with the comb it stands. A steady line
    at the same place does not keep step and is not the tone; and a comb that does not wander proves no lock."""
    print("a second tone followed in step with a wandering comb")
    a = next(q for q in A.PROPELLERS if q["name"].startswith("CH-47"))
    named = {"in step": 0, "steady": 0, None: 0}
    for seed in (1, 2, 3):
        x = _wandering_rotor(seed, "in step")
        ls, fams = read_ac(x)
        by_lines = [m["airframe"][:5] for s in fams["series"] for m in (s.get("propeller") or {}).get("matches_in_flight", [])
                    if m.get("identified")] + [m["airframe"][:5] for m in fams.get("single", [])]
        hits = [q for q in A.airframe_search(x, fams) if q["identified"]]
        st = A.tone_in_step(x, 11.25 * 1.004, a)          # started 0.4 % off: the comb is found again by itself
        ok = (not by_lines and [q["airframe"][:5] for q in hits] == ["CH-47"] and hits[0].get("evidence") == "in step"
              and st["found"] and abs(st["ratio_heard"] / 61.44 - 1) <= A.FOLLOW_TOL and abs(st["f0_hz"] / 11.25 - 1) < 5e-4)
        named["in step"] += ok
        if seed == 1:
            check(st["gain_db"] >= 3.0 and st["loss_db"] <= -A.FOLLOW_LOSS_DB,
                  "followed, the tone stands higher than plain, and a steady line would have lost as much",
                  f"followed {st['height_db']} dB, plain {st['plain_db']} dB, a steady line's loss {st['loss_db']} dB")
            fams["searched"] = A.airframe_search(x, fams)
            said = A.finding(dict(lines=ls, families=fams, windows=29, resolution_hz=0.25, fps=None))
            check("followed through the whole record in step with the blade-pass" in said, "the finding says which evidence named it",
                  said[-300:])
        for tone in ("steady", None):
            y = _wandering_rotor(seed, tone)
            ls, fams = read_ac(y)
            st = A.tone_in_step(y, 11.25, a)
            got = [q for q in A.airframe_search(y, fams) if q.get("evidence") == "in step"]
            named[tone] += bool(st["found"] or got)
            if tone == "steady" and seed == 1:
                check(st["gain_db"] <= -3.0, "a steady line at the tone's place loses by the following: it does not keep step",
                      f"followed {st['height_db']} dB, plain {st['plain_db']} dB")
    check(named["in step"] == 3, "a wandering comb's locked tone, too spread for the windows, is named by following it (3 draws)",
          f"{named['in step']} of 3")
    check(named["steady"] == 0 and named[None] == 0, "a steady line at the ratio, or no tone, is not a tone in step",
          f"steady {named['steady']}, none {named[None]} of 3")
    # a comb that does not wander: every steady line keeps step with it, so the test claims nothing new
    x = _wandering_rotor(4, "in step", wander=0.0, amp=0.02)
    st = A.tone_in_step(x, 11.25, a)
    check(not st["found"] and "does not wander" in (st["why"] or "") and st["loss_db"] > -1.0,
          "a steady comb claims nothing new, however the tone stands", f"{st['why']}; followed {st['height_db']} dB, z {st['z']}")
    check(not A.tone_in_step(x[:int(10 * FS)], 11.25, a)["found"], f"a record under {A.FOLLOW_MIN_S:g} s is not read")

def test_geared_tones_read_together():
    """An airframe's geared tones read together (`tones_together`): a CH-47 whose 691-Hz tone is not heard (a glass
    cockpit) is named by five of its other sources standing at one rotor speed with its comb; four are not enough; one
    shaft's line with its multiples (as a hum with harmonics would stand) is one source; without the comb all seven
    are needed."""
    print("an airframe's geared tones read together")
    a = next(q for q in A.PROPELLERS if q["name"].startswith("CH-47"))
    F = 11.243
    comb = [(k * F, 0.3 / (1 + 0.15 * (k - 2))) for k in range(2, 9)]
    src = [s_["ratios"][0] for s_ in a["geared"]["tones"]]            # one tone of each source

    def reading(parts, seed):
        global RNG
        RNG = np.random.default_rng(seed)
        x = tones_(parts, seconds=60)
        ls, fams = read_ac(x)
        hits = [q for q in A.airframe_search(x, fams) if q["identified"] and q["airframe"].startswith("CH-47")]
        return x, ls, fams, hits
    five = 0
    for seed in (11, 12, 13):
        x, ls, fams, hits = reading(comb + [(r * F, 0.05) for r in src[:5]], seed)
        five += bool(hits and hits[0].get("evidence") == "together" and hits[0]["together"]["standing"] == 5
                     and abs(hits[0]["f0_hz"] / F - 1) < 1e-3 and not named(fams))
        if seed == 11:
            fams["searched"] = A.airframe_search(x, fams)
            said = A.finding(dict(lines=ls, families=fams, windows=29, resolution_hz=0.25, fps=None))
            check("of its geared tones standing together at one rotor speed" in said, "the finding says which evidence named it",
                  said[-260:])
    check(five == 3, "five sources with the comb, and no 61.44x tone: named by its tones together (3 draws)", f"{five} of 3")
    x, ls, fams, hits = reading(comb + [(r * F, 0.05) for r in src[:4]], 14)
    check(not hits, "four sources with the comb are not enough", f"{[(q.get('evidence'), q.get('together')) for q in hits]}")
    x, ls, fams, hits = reading(comb + [(r * F, 0.05) for r in (10.24, 20.48, 30.72)] + [(r * F, 0.05) for r in src[3:6]], 15)
    f_, E_, n_ = A._mean_excess(x)
    tg = A.tones_together(f_, E_, a)
    check(not hits and tg["standing"] == 4, "a shaft's line with its 2nd and 3rd multiples is one source (with three more: four)",
          f"standing {tg['standing']}, named {bool(hits)}")
    x, ls, fams, hits = reading([(r * F, 0.05) for r in src], 16)
    check(bool(hits) and hits[0]["together"]["standing"] == 7 and hits[0]["together"]["comb_z"] < A.SEARCH_Z,
          "all seven sources name it without the comb", f"{[q.get('together') for q in hits]}")
    x, ls, fams, hits = reading([(r * F, 0.05) for r in src[:6]], 17)
    check(not hits, "six sources without the comb do not", f"{[q.get('together') for q in hits]}")
    check(A.tones_together(f_, E_, A.PROPELLERS[0]) is None, "an entry with no geared tones listed is not read this way")


# ---- improvement round 3 (2026-11-26): an airframe's geared tones summed -----------------------------------------
def test_geared_tones_summed():
    """An airframe's geared tones summed (`tones_summed`): a CH-47 none of whose tones stands by the search's thresholds
    (no source counts for `tones_together`) is named by all of them, each ranked among the places beside it and the ranks
    added up at its comb's fundamental; the same tones 3 % off their orders (another machine's gearing) are not; three
    strong tones with nothing else are not; and without the comb nothing is read."""
    print("an airframe's geared tones summed")
    a = next(q for q in A.PROPELLERS if q["name"].startswith("CH-47"))
    F = 11.243
    comb = [(k * F, 0.3 / (1 + 0.15 * (k - 2))) for k in range(2, 9)]
    src = [s_["ratios"][0] for s_ in a["geared"]["tones"]] + [s_["ratios"][-2 if len(s_["ratios"]) > 2 else 0] for s_ in a["geared"]["more"]]
    weak = 0.009                                          # about 4 times the spectrum's spread in 60 s: under SEARCH_TONE_Z

    def reading(parts, seed):
        global RNG
        RNG = np.random.default_rng(seed)
        x = tones_(parts, seconds=60)
        ls, fams = read_ac(x)
        got = A.airframe_search(x, fams)
        return x, ls, fams, got, [q for q in got if q["identified"] and q["airframe"].startswith("CH-47")]
    summed = 0
    for seed in (21, 22, 23):
        x, ls, fams, got, hits = reading(comb + [(r * F, weak) for r in src], seed)
        row = next(q for q in got if q["airframe"].startswith("CH-47"))
        summed += bool(hits and hits[0].get("evidence") == "summed" and hits[0]["summed"]["p"] <= A.SUMMED_P
                       and row["together"]["standing"] < a["geared"]["need"][0] and abs(hits[0]["f0_hz"] / F - 1) < 1e-3
                       and not named(fams))
        if seed == 21:
            fams["searched"] = got
            said = A.finding(dict(lines=ls, families=fams, windows=29, resolution_hz=0.25, fps=None))
            check("by its geared tones added up at its comb's rotor speed" in said, "the finding says which evidence named it",
                  said[-260:])
            head, rest = A.plainly(dict(audio_streams=[1], lines=ls, families=fams, windows=29, resolution_hz=0.25, fps=None,
                                        platform="aircraft"))
            check(head.startswith("The sound names the aircraft: a CH-47 Chinook helicopter") and "Added up, they are there." in " ".join(rest),
                  "and the window says it in plain words", head + " | " + " ".join(rest)[:200])
    check(summed == 3, "every source too faint to stand, with the comb: named by its tones summed (3 draws)", f"{summed} of 3")
    x, ls, fams, got, hits = reading(comb + [(1.03 * r * F, weak) for r in src], 24)
    row = next(q for q in got if q["airframe"].startswith("CH-47"))
    check(not hits and row["summed_tried"][0]["p"] > 1e-2, "the same tones 3 % off their orders are another machine's: not named",
          f"{[(q.get('evidence'), (q.get('summed') or {}).get('p')) for q in hits]}; chance {row.get('summed_tried', [{}])[0].get('p')}")
    x, ls, fams, got, hits = reading(comb + [(r * F, 0.05) for r in src[3:6]], 25)
    row = next(q for q in got if q["airframe"].startswith("CH-47"))
    check(not hits and row["summed_tried"][0]["clear"] >= 3, "three strong tones alone do not name it: one line counts for one rank",
          f"{[(q.get('evidence'), (q.get('summed') or {}).get('p')) for q in hits]}; {row.get('summed_tried', [{}])[0]}"[:300])
    x, ls, fams, got, hits = reading([(r * F, weak) for r in src], 26)
    check(not hits, "without the comb the tones are not read", f"{[(q.get('evidence'), (q.get('summed') or {}).get('p')) for q in hits]}")
    f_, E_, n_ = A._mean_excess(x)
    check(A.tones_summed(f_, E_, A.PROPELLERS[0], 68.0) is None, "an entry with no geared tones listed is not read this way")


# ---- improvement round 2 (2026-11-25): the targeted search's fundamental (WP-A) ---------------------------------
def _search_of(x, word):
    ls, fams = read_ac(x)
    return [q for q in A.airframe_search(x, fams) if q["airframe"].startswith(word)], fams


def test_the_search_reads_f_where_the_harmonics_peak():
    """Held-out CH-47 420225's case (and DVIDS 909460's, planted): a CH-47's comb with every harmonic far over the
    search's cap, and its tone at 61.44 x. The capped sum is then exactly flat over the whole range searched (each
    harmonic's window holds a bin of its skirt); the code of record took the flat stretch's low end, 0.6-1.4 % under the
    comb, could not climb back, and looked for the tone 4-10 Hz off. F is read where the harmonics peak, and the tone
    found. (The search alone, as the planted studies call it: the lines' own reading of this comb is set aside.)"""
    print("the search reads F where its harmonics peak, not at the flat stretch's end")
    F = 11.243
    x = tones_([(k * F, 0.1) for k in range(2, 10)] + [(61.44 * F, 0.05)], seconds=60)
    q = [t for t in A.airframe_search(x, dict(series=[], clocks=[], single=[])) if t["airframe"].startswith("CH-47")]
    check(bool(q) and abs(q[0]["f0_hz"] / F - 1) < 5e-4, "F within 0.05 % of 11.243 Hz", f"{q and (q[0]['f0_hz'], q[0].get('f0_sd_hz'))}")
    check(bool(q) and q[0]["identified"], "named a CH-47 by the search", f"{q and (q[0]['z'], q[0]['tone_hz'], q[0]['tone_z'])}")
    flat = A._search_places([1, 3, 3, 3, 2, 3, 3, 1, 4])
    check(flat[0] == 8 and sorted(flat[1:]) == [2, 5], "a flat stretch of the grid is one place, at its middle", f"{flat}")


def test_the_fit_is_not_dragged_by_a_neighbours_line():
    """A T56 comb with another source's line 0.4 Hz over its 5th harmonic and one 0.6 Hz under its 6th: fitted with
    every peak in the windows, the high harmonics (weight k^2) dragged F; the ladder leaves them out."""
    print("the comb's fit is not dragged by a neighbour's line")
    F = 68.03
    x = tones_([(F, 0.1), (2 * F, 0.06), (3 * F, 0.05), (4 * F, 0.04), (5 * F + 0.4, 0.1), (6 * F - 0.6, 0.1)], seconds=60)
    f, E, n = A._mean_excess(x)
    for F0 in (67.83, 68.0, 68.2):
        r = A._search_f0(f, E, F0)
        check(r is not None and abs(r[0] / F - 1) < 3e-4 and all(k <= 4 for k, _, _ in r[2]),
              f"from {F0} Hz: F within 0.03 % of {F}, the neighbours' lines left out",
              f"{r and (round(r[0], 4), round(r[1], 4), [k for k, _, _ in r[2]])}")


def test_a_wandering_rotors_f_and_its_uncertainty():
    """A rotor that wanders 0.3 % smears harmonic k over k times as many bins: the fit reads the humps' centres, and says
    how well it knows F (a steady comb's sigma is several times smaller)."""
    print("a wandering rotor: F from the humps' centres, with an uncertainty that knows the wander")
    F = 17.24
    parts = [(k * F, 0.1) for k in range(1, 7)]
    t = np.arange(int(90 * FS)) / FS
    dev = 0.003 * np.sin(2 * np.pi * 0.07 * t + 1.0)                  # every harmonic wanders together, as a rotor's do
    x = RNG.normal(0, 1.0, len(t))
    for hz, amp in parts:
        x += amp * np.sin(2 * np.pi * np.cumsum(hz * (1 + dev)) / FS + RNG.uniform(0, 6.3))
    f, E, n = A._mean_excess(x.astype(np.float32))
    r = A._search_f0(f, E, 17.2)
    f2, E2, n2 = A._mean_excess(tones_(parts, seconds=90))
    s = A._search_f0(f2, E2, 17.2)
    check(r is not None and abs(r[0] / F - 1) < 1.5e-3, "the wandering comb's F within 0.15 %", f"{r and (round(r[0], 4), round(r[1], 4))}")
    check(s is not None and abs(s[0] / F - 1) < 3e-4, "the steady comb's F within 0.03 %", f"{s and (round(s[0], 4), round(s[1], 4))}")
    check(r is not None and s is not None and r[1] > 2 * s[1], "the wandering comb's sigma is the larger",
          f"{r and round(r[1], 4)} against {s and round(s[1], 4)}")
    check(r is not None and s is not None and abs(r[0] - F) <= 3 * r[1] and abs(s[0] - F) <= 3 * s[1], "both within 3 sigma of the truth")


def test_a_comb_outside_the_range_is_not_the_airframes():
    """Held-out P-3 465041's case: a propeller shaft's orders on 16.98 Hz, 2 % over an MV-22's 16.65, reached by the
    search from the top of the MV-22's range, with a line where 55.49 x 16.98 puts the MV-22's tone: no MV-22."""
    print("a comb whose fitted F leaves the airframe's range names nothing")
    G = 16.98
    x = tones_([(k * G, 0.08) for k in range(1, 7)] + [(55.49 * G, 0.05)], seconds=60)
    q, fams = _search_of(x, "MV-22/CV-22 Osprey in airplane")
    check(not any(t["identified"] for t in q), "no MV-22 from a comb on 16.98 Hz",
          f"{[(t['f0_hz'], t.get('in_range'), t['z'], t['tone_z'], t['identified']) for t in q]}")


# ---- improvement round 2 (2026-11-25), the table: the Osprey's third setting, an entry's own window, the multiples rule
def _names(fams, x=None):
    """The full names of the airframes identified (lines, and the search where x is given)."""
    out = [m["airframe"] for s in fams.get("series", []) if s.get("propeller")
           for m in s["propeller"]["matches_in_flight"] if m.get("identified")]
    out += [m["airframe"] for m in fams.get("single", [])]
    if x is not None:
        out += [q["airframe"] for q in A.airframe_search(x, fams) if q["identified"]]
    return sorted(set(out))


def test_an_osprey_at_its_third_setting():
    """The Osprey hovering, taking off, and landing turns its proprotors near 410 rpm (20.5 Hz) with the same tone at
    55.49x (24 DVIDS clips, 2026-11-25). The entry's window is its own, +-0.75 %: a CH-53E's main rotor (20.74-21.10 Hz
    measured) with a tone at 55.49x is not it, by the lines or by the search (whose refinement had carried a fundamental
    0.8 % past the grid); nor is a comb between the settings."""
    print("an Osprey at its third setting")

    def osprey(F):
        return tones([(k * F, 0.3 / k ** 0.5) for k in range(1, 15)] + [(55.49 * F, 0.08)], seconds=30, wander=0.0005)
    x = osprey(20.5)
    ls, fams = read_ac(x, fps=30)
    got = _names(fams)
    check(len(got) == 1 and "410 rpm" in got[0], "a comb on 20.5 Hz with its tone at 55.49x: an Osprey at 410 rpm",
          f"{[g[:50] for g in got]}, series {[s['f0_hz'] for s in fams['series']]}")
    for F, what in ((20.75, "a CH-53E's rotor on 20.75 Hz"), (20.25, "a comb between the settings, on 20.25 Hz")):
        x = osprey(F)
        ls, fams = read_ac(x, fps=30)
        got = _names(fams, x)
        check(not any("410 rpm" in g for g in got), f"{what}, with a tone at 55.49x: no Osprey at 410 rpm",
              f"{[g[:50] for g in got]}")
    x = tones_([(k * 20.5, 0.03) for k in range(1, 9)] + [(55.49 * 20.5, 0.03)], seconds=60)
    ls, fams = read_ac(x)
    q = [q for q in A.airframe_search(x, fams) if "410 rpm" in q["airframe"]]
    check(len(q) == 1 and q[0]["identified"] and q[0].get("multiple_hz") is None and abs(q[0]["f0_hz"] - 20.5) < 0.02,
          "the same too weak for lines: found by the search, on 20.5 Hz",
          f"{[(v['f0_hz'], v['z'], v['tone_z'], v.get('multiple_hz'), v['identified']) for v in q]}")
    a = next(a for a in A.PROPELLERS if "410 rpm" in a["name"])
    check(A._match(a) == 0.0075 and A._match(a, A.SINGLE_MATCH) == 0.0075 and A._match(A.PROPELLERS[0]) == A.MATCH
          and A._match(A.PROPELLERS[0], A.SINGLE_MATCH) == A.SINGLE_MATCH,
          "an entry's own window is read where MATCH was; an entry without one keeps MATCH and SINGLE_MATCH")
    p = A.propeller(20.74)["matches_in_flight"] + A.propeller(20.25)["matches_in_flight"]
    check(not any("410 rpm" in m["airframe"] for m in p) and any("410 rpm" in m["airframe"] for m in A.propeller(20.6)["matches_in_flight"]),
          "a series on 20.74 or 20.25 Hz does not match the 410-rpm entry; one on 20.60 Hz does")


def test_a_comb_on_multiples_is_the_multiples_comb():
    """A comb whose standing members all lie on multiples of one m >= 2 is the comb of m x F. A C-130J's blade-pass
    (102.06 Hz) is every 5th place of a comb on 20.41 Hz, an Osprey's at 410 rpm, and one C-130J cabin (DVIDS 547512) has
    tones of its own at 1,138 Hz, 55.49 x 20.5; an NP2000 C-130H's 136 Hz is every 2nd place of a T56's 68, with the same
    engine's tone at 8.129 x 68 (round r9)."""
    print("a comb on multiples is the multiples' comb")
    x = tones_([(102.06, 0.05), (204.12, 0.03), (55.49 * 20.412, 0.03)], seconds=60)
    ls, fams = read_ac(x)
    q = [q for q in A.airframe_search(x, fams) if "410 rpm" in q["airframe"]]
    check(len(q) == 1 and not q[0]["identified"] and q[0].get("multiple_hz") is not None and abs(q[0]["multiple_hz"] - 102.06) < 0.4,
          "a C-130J's 102.06 Hz with a tone at 55.49 x 20.41: the comb is 102 Hz's (x5), no Osprey",
          f"{[(v['f0_hz'], v['z'], v['tone_z'], v.get('multiple_hz'), v['identified']) for v in q]}")
    x = tones_([(136.0, 0.04), (272.0, 0.03), (408.0, 0.02), (8.129 * 68.0, 0.03)], seconds=60)
    ls, fams = read_ac(x)
    q = [q for q in A.airframe_search(x, fams) if q["airframe"].startswith("C-130 with T56")]
    check(len(q) == 1 and not q[0]["identified"] and q[0].get("multiple_hz") is not None and abs(q[0]["multiple_hz"] - 136.0) < 0.5,
          "an NP2000's 136, 272, 408 Hz with the T56's tone: the comb is 136 Hz's (x2), no T56 C-130",
          f"{[(v['f0_hz'], v['z'], v['tone_z'], v.get('multiple_hz'), v['identified']) for v in q]}")
    x = tones_([(k * 11.25, 0.03) for k in range(2, 9)] + [(61.44 * 11.25, 0.03)], seconds=60)
    ls, fams = read_ac(x)
    q = [q for q in A.airframe_search(x, fams) if q["airframe"].startswith("CH-47")]
    check(len(q) == 1 and q[0].get("multiple_hz") is None and (q[0]["identified"] or "CH-47" in " ".join(_names(fams))),
          "a CH-47's comb heard from x2 (x2-x6 standing) is its own: still named",
          f"{[(v['f0_hz'], v['z'], v['tone_z'], v.get('multiple_hz'), v['identified']) for v in q]}, lines {[g[:6] for g in _names(fams)]}")
    x = tones_([(k * 11.25, 0.03) for k in (2, 4, 6)] + [(61.44 * 11.25, 0.03)], seconds=60)
    ls, fams = read_ac(x)
    q = [q for q in A.airframe_search(x, fams) if q["airframe"].startswith("CH-47")]
    # (round 2 named this one: m = 2 is no sign of another comb where the blade-pass lies under the band. Since round 4
    # three of a CH-47's five members name nothing without the long comb, whichever three: SEARCH_MOST_UNDER)
    check(len(q) == 1 and q[0].get("multiple_hz") is None and not q[0]["identified"] and q[0]["few_under_band"],
          "a CH-47 heard at a low level, only x2, x4, and x6 standing: no comb on 22.5 Hz is read into it, but three of five "
          "without the long comb no longer name it",
          f"{[(v['f0_hz'], v['z'], v['present'], v['tone_z'], v.get('multiple_hz'), v['identified'], v['few_under_band']) for v in q]}")
    x = tones_([(k * 11.33, 0.03) for k in (3, 6)] + [(61.44 * 11.33, 0.03)], seconds=60)
    ls, fams = read_ac(x)
    q = [q for q in A.airframe_search(x, fams) if q["airframe"].startswith("CH-47")]
    check(len(q) == 1 and not q[0]["identified"] and q[0].get("multiple_hz") is not None,
          "a P-3's 34 and 68 Hz as a CH-47's x3 and x6, with a tone at 61.44x: the comb is 34 Hz's, no CH-47",
          f"{[(v['f0_hz'], v['z'], v['present'], v['tone_z'], v.get('multiple_hz'), v['identified']) for v in q]}")


def test_a_chinooks_tone_is_a_family():
    """A CH-47's tone at 61.44x is the 6th member of a family on 10.24x the blade-pass (115.2, 345.6, 691.2 Hz); a glass
    cockpit carried the 1st and 3rd and no 6th (DVIDS 892431). The 1st and 3rd TOGETHER stand in for the 6th; either
    alone names nothing (the 3rd alone had named an H-60 cockpit a CH-47 on the development spans)."""
    print("a Chinook's tone is a family")
    F = 11.25
    comb = [(k * F, 0.25 / (1 + 0.1 * k)) for k in range(2, 13)]
    for extra, want, label in (([(10.24 * F, 0.12), (30.72 * F, 0.12)], True, "the family's 1st and 3rd members, no tone at 61.44x: a CH-47"),
                               ([(30.72 * F, 0.12)], False, "the 3rd member alone: no CH-47"),
                               ([(10.24 * F, 0.12)], False, "the 1st member alone: no CH-47"),
                               ([(61.44 * F, 0.12)], True, "the tone at 61.44x, as before: a CH-47")):
        x = tones(comb + extra, seconds=30, wander=0.0004)
        ls, fams = read(x, fps=30)
        m = [q for s in fams["series"] for q in (s.get("propeller") or {}).get("matches_in_flight", []) if q.get("identified")]
        ok = len(m) == 1 and m[0]["airframe"].startswith("CH-47")
        fam = bool(m and (m[0].get("companion") or {}).get("by_family"))
        check(ok == want and (not want or fam == (len(extra) == 2)), label,
              f"{[q['airframe'][:6] for q in m]}, by the family {fam}")
    weak = [(k * F, 0.03) for k in range(2, 9)]
    for extra, want, label in (([(10.24 * F, 0.03), (30.72 * F, 0.03)], True, "too weak for lines, the 1st and 3rd members: a CH-47 by the search"),
                               ([(30.72 * F, 0.03)], False, "too weak for lines, the 3rd member alone: no CH-47 by the search")):
        x = tones_(weak + extra, seconds=60)
        ls, fams = read_ac(x)
        q = [q for q in A.airframe_search(x, fams) if q["airframe"].startswith("CH-47")]
        check(len(q) == 1 and q[0]["identified"] == want and (not want or bool(q[0].get("tone_family"))), label,
              f"{[(v['f0_hz'], v['z'], v['tone_z'], v.get('tone_family'), v['identified']) for v in q]}")


def searched(x):
    """The search's reading for each airframe not named by the lines, by a short key ("MV-22/CV-22 333"), and the families."""
    ls, fams = read_ac(x)
    key = lambda n: n.split()[0] + next((" " + r for r in ("333", "397", "410") if r + " rpm" in n), "")
    return {key(q["airframe"]): q for q in A.airframe_search(x, fams)}, fams


def test_a_long_comb_stands_member_by_member():
    """A rotor's comb read to x24, each member ranked against the record's own spectrum (`_long_comb`): it stands on F
    only where its members off every 2nd, 3rd, 5th, and 7th stand too; so an MV-22 whose 16.6-Hz fundamental the
    microphone never recorded is still named from x2-x16, and a comb on 2 F, or a C-130J's blade-pass as x5 and x10 of
    20.41 Hz, is not F's."""
    print("a long comb stands member by member")
    F = 16.61
    spec = lambda parts: A._mean_excess(tones_(parts, seconds=60))[:2]
    full = A._long_comb(*spec([(k * F, 0.03) for k in range(1, 20)]), F)
    check(full["stands"] and full["p_all"] < 1e-9, "a comb of 19 members stands", f"p {full['p_all']:.1e}, off {max(full['p_off'].values()):.1e}")
    noise = A._long_comb(*spec([]), F)
    check(not noise["stands"] and noise["p_all"] > 1e-3, "noise does not", f"p {noise['p_all']:.2f}")
    even = A._long_comb(*spec([(k * F, 0.03) for k in range(2, 25, 2)]), F)
    check(not even["stands"] and even["p_off"][2] > 1e-2, "a comb on 2 F is not F's: its odd members do not stand",
          f"p {even['p_all']:.1e}, off every 2nd {even['p_off'][2]:.2f}")
    third = A._long_comb(*spec([(k * F, 0.03) for k in range(3, 25, 3)]), F)
    check(not third["stands"] and third["p_off"][3] > 1e-2, "nor a comb on 3 F", f"off every 3rd {third['p_off'][3]:.2f}")
    j = A._long_comb(*spec([(102.06, 0.3), (204.12, 0.1), (306.18, 0.05)]), 20.412)
    check(not j["stands"], "a C-130J's blade-pass, x5 and x10 of 20.41 Hz, is no proprotor's comb",
          f"p {j['p_all']:.2f}, off every 5th {j['p_off'][5]:.2f}")
    got, _ = searched(tones_([(k * F, 0.03) for k in range(2, 17)] + [(55.49 * F, 0.03)], seconds=60))
    q = got["MV-22/CV-22 333"]
    check(q["identified"] and q["long_comb"] and (q["first_z"] or 0) < A.SEARCH_TONE_Z,
          "an MV-22 heard from x2 (its fundamental under the microphone's cut) is named by its long comb",
          f"fundamental z {q['first_z']}, long comb p {q['long_p']}, tone z {q['tone_z']}")
    got, _ = searched(tones_([(k * F, 0.03) for k in range(2, 25, 2)] + [(55.49 * F, 0.03)], seconds=60))
    q = got["MV-22/CV-22 333"]
    check(not q["identified"] and q["present"] < A.SEARCH_MOST and not q["long_comb"],
          "the comb on 2 F with the same tone is not", f"harmonics present {q['present']}, long comb {q['long_comb']}, z {q['z']}")
    # the long comb does for the sum's z and the fundamental, not for the first six harmonics: one of them (x3) with
    # x7-x24 over it and the tone is no MV-22 (PR111's own faint comb near 20 Hz under a decoy's hum, 2026-11-25)
    x = tones_([(3 * F, 0.05)] + [(k * F, 0.03) for k in range(7, 25)] + [(55.49 * F, 0.03)], seconds=60)
    got, _ = searched(x)
    f, E = A._mean_excess(x)[:2]
    FL = A._long_comb_place(f, E, 16.65)
    check(not got["MV-22/CV-22 333"]["identified"] and FL is not None and abs(FL / F - 1) < 3e-3,
          "a long comb with one of its first six harmonics standing names nothing",
          f"the long comb stands at {FL} Hz; named {got['MV-22/CV-22 333']['identified']}")


def test_a_propellers_shaft_orders_are_no_rotor():
    """A P-3's or a C-130's propellers turn at 17 Hz: their shaft orders make a long comb where an MV-22's proprotors or
    an H-60's rotor beat, with the blade-pass (x4) far over the rest. Where the long comb is what carries such a comb
    (here its fundamental is not heard), it is the propeller's. A rotor's comb that has its fundamental is asked nothing:
    an H-60 whose x4 is the highest member (the release's encode buries the lowest three) is still an H-60."""
    print("a propeller's shaft orders are no rotor's comb")
    S = 16.85
    x = tones_([(k * S, 0.012) for k in range(2, 25) if k % 4] + [(4 * S, 0.3), (8 * S, 0.1), (12 * S, 0.06), (55.49 * S, 0.03)], seconds=60)
    got, _ = searched(x)
    q = got["MV-22/CV-22 333"]
    check(not q["identified"] and q["shaft_of"] == "C-130" and q["long_comb"],
          "17-Hz shaft orders from x2 with the blade-pass on x4: a propeller's, no MV-22",
          f"shaft of {q['shaft_of']}, long comb {q['long_comb']} (p {q['long_p']}), fundamental z {q['first_z']}, tone z {q['tone_z']}")
    x = tones_([(k * 16.61, 0.03) for k in range(1, 17)] + [(55.49 * 16.61, 0.03)], seconds=60)
    got, fams = searched(x)
    check(any(n.startswith("MV-22") and "333 rpm" in n for n in _names(fams, x)), "an MV-22's own comb is still an MV-22's",
          f"{[n[:40] for n in _names(fams, x)]}")
    H = 17.23
    bare = dict(series=[], single=[], clocks=[], codec=[])
    x = tones_([(H, 0.03), (2 * H, 0.03), (3 * H, 0.03), (4 * H, 0.09), (4.611 * H, 0.05)], seconds=60)
    q = next(q for q in A.airframe_search(x, bare) if q["airframe"].startswith("H-60"))
    check(q["identified"] and q["shaft_of"] is None and q["first_z"] >= A.SEARCH_TONE_Z,
          "an H-60's comb with its fundamental, its x4 the highest by 9 dB: an H-60 still",
          f"z {q['z']}, fundamental z {q['first_z']}, shaft of {q['shaft_of']}, tone z {q['tone_z']}, named {q['identified']}")


def test_a_guard_spares_the_rotors_own():
    """Two guards that had refused sound cases: shaft orders far under a rotor's comb are not a denser comb (as strong as
    the comb, they still are); and a series that is the searched comb read an octave low is not another comb."""
    print("a guard spares the rotor's own")
    C = 11.25
    # (the search alone, handed no families, so that the lines' own naming does not stand in for it)
    bare = dict(series=[], single=[], clocks=[], codec=[])
    ch47 = lambda x: next(q for q in A.airframe_search(x, bare) if q["airframe"].startswith("CH-47"))
    q = ch47(tones_([(k * C, 0.08) for k in range(2, 18)] + [(k * C / 3, 0.012) for k in range(4, 19) if k % 3] + [(61.44 * C, 0.03)], seconds=60))
    check(q["identified"] and q["denser_hz"] is None and q["other_comb_hz"] is None and q.get("evidence") is None,
          "shaft orders 16 dB under a CH-47's comb are its own: the search names the CH-47",
          f"denser {q['denser_hz']}, other comb {q['other_comb_hz']}, tone z {q['tone_z']}, evidence {q.get('evidence')}")
    q = ch47(tones_([(k * C, 0.08) for k in range(2, 18)] + [(k * C / 3, 0.08) for k in range(4, 19) if k % 3] + [(61.44 * C, 0.03)], seconds=60))
    check(not q["identified"] and (q["denser_hz"] is not None or q["other_comb_hz"] is not None),
          "a comb on a third of its blade-pass as strong as its own is a denser comb still",
          f"denser {q['denser_hz']}, other comb {q['other_comb_hz']}")
    x = tones_([(k * C, 0.05) for k in range(2, 30)] + [(8.129 * 6 * C, 0.05)], seconds=60)
    got, fams = searched(x)
    check(not any(n.startswith("C-130") for n in _names(fams, x)), "a CH-47's comb as strong as its every sixth member is still no T56",
          f"{[n[:30] for n in _names(fams, x)]}")
    H = 19.8
    x = tones_([(H, 0.06), (3 * H, 0.06), (5 * H, 0.06), (29.7, 0.06), (2 * H, 0.02), (4 * H, 0.02), (55.49 * H, 0.03)], seconds=60)
    got, fams = searched(x)
    low = [s["f0_hz"] for s in fams["series"] if abs(s["f0_hz"] - H / 2) < 0.1]
    q = got["MV-22/CV-22 397"]
    check(bool(low) and q["identified"] and q.get("evidence") is None,
          "an MV-22's comb read as a series on half its blade-pass: still its own",
          f"series {[s['f0_hz'] for s in fams['series']]}, on another comb {q.get('on_other')}, evidence {q.get('evidence')}")


def test_on_a_short_record_the_tone_stands_unrivalled():
    """AeroSonicDB's background clip 000000_2022-12-08_16-17-03 (10 s, four windows, no aircraft): a true rotor's comb
    on an Osprey's blade-pass and a peak where the Osprey's tone belongs, with as high a peak beside it. On a record
    under SEARCH_SHORT windows the search's tone must stand unrivalled among the places beside it; on a long record a
    rival (another geared tone of the same machine, on three held-out Ospreys and Chinooks) does not refuse it. (The
    search alone, as the planted studies call it: the lines' own reading of this comb is set aside.)"""
    print("on a short record the search's second tone must stand unrivalled beside it")
    global RNG
    a = next(q for q in A.PROPELLERS if "397 rpm" in q["name"])
    F = 19.80
    comb = [(k * F, 0.05) for k in range(1, 13)]
    tone = [(55.49 * F, 0.03)]
    rival = [(55.49 * F * 1.031, 0.06)]          # 3.1 % over the tone's place, off the rotor's shaft orders

    def search(parts, seconds, seed):
        global RNG
        RNG = np.random.default_rng(seed)
        x = tones_(parts, seconds=seconds)
        q = [t for t in A.airframe_search(x, dict(series=[], clocks=[], single=[])) if t["airframe"] == a["name"]]
        return A._mean_excess(x)[2], (q[0] if q else {})
    alone = [search(comb + tone, 10, s) for s in (1, 2, 3)]
    check(all(n < A.SEARCH_SHORT and q.get("identified") and q.get("tone_rivals") == 0 for n, q in alone),
          "10 s, the tone alone beside its place: named (3 draws)", f"{[(n, q.get('identified'), q.get('tone_z'), q.get('tone_rivals')) for n, q in alone]}")
    beside = [search(comb + tone + rival, 10, s) for s in (1, 2, 3)]
    check(all(not q.get("identified") and (q.get("tone_rivals") or 0) >= 1 for n, q in beside),
          "10 s, a higher peak 3 % beside the tone's place: not named (3 draws)",
          f"{[(n, q.get('identified'), q.get('tone_z'), q.get('tone_rivals')) for n, q in beside]}")
    long_ = [search(comb + tone + rival, 60, s) for s in (1, 2, 3)]
    check(all(n >= A.SEARCH_SHORT and q.get("identified") and q.get("tone_rivals") is None for n, q in long_),
          "60 s, the same rival: named, as before (3 draws)", f"{[(n, q.get('identified'), q.get('tone_z'), q.get('tone_rivals')) for n, q in long_]}")
    f_, E_, n_ = A._mean_excess(tones_(comb + tone, seconds=10))
    r0, places = A._tone_rivals(f_, E_, F, 55.49, 3, 1e9)
    check(r0 == 0 and 25 <= places <= 60, "the places beside the tone leave the rotor's own shaft orders out", f"{places} places read of 82")


def test_a_tone_in_few_windows_but_too_many_for_chance():
    """`companion`'s second door: a tone in fewer windows than COMPANION_SHARE is heard where so many windows are
    unlikely enough at the record's own rate (a cabin cut from several takes holds its tone in some of them)."""
    print("a tone in fewer windows than the share, too many for chance")
    a = next(q for q in A.PROPELLERS if q["name"].startswith("C-130 with T56"))
    F, nwin = 68.0, 59
    tone = lambda ks: [(8.129 * F + 0.05 * ((k % 3) - 1), 9.0, k) for k in ks]
    c = A.companion(a, F, tone(range(0, 32, 2)), nwin)               # 16 of 59 windows, none beside
    check(c["found_hz"] is not None and c["by_chance"] and c["share"] < A.COMPANION_SHARE and c["chance"] <= A.COMPANION_RARE_P,
          "16 of 59 windows with the tone and none beside it: heard, by the chance", f"share {c['share']}, chance {c['chance']:.1e}")
    check("of the windows only" in A._companion_said(c), "... and said so")
    c = A.companion(a, F, tone(range(0, 40, 2)), nwin)               # 20 of 59: the share's own rule, as before
    check(c["found_hz"] is not None and not c["by_chance"], "20 of 59 windows: heard by the share, as before", f"share {c['share']}")
    c = A.companion(a, F, tone(range(0, 8, 2)), nwin)                # 4 of 59
    check(c["found_hz"] is None, "4 of 59 windows: not heard", f"share {c['share']}, chance {c['chance']:.1e}")
    # the record's own peaks beside the tone's place in a fifth of the windows: 16 of 59 is then no rarity
    beside = [(8.129 * F + o, 9.0, k) for o in (-20.0, -10.0, 10.0, 20.0) for k in range(0, nwin, 5)]
    c = A.companion(a, F, tone(range(0, 32, 2)) + beside, nwin)
    c0 = A.companion(a, F, tone(range(0, 22, 2)) + beside, nwin)     # 11 of 59 beside a busy band
    check(c0["found_hz"] is None and c0["chance"] > A.COMPANION_RARE_P, "11 of 59 windows in a band the record fills itself: not heard",
          f"share {c0['share']}, the record's own rate {c0['noise_share']}, chance {c0['chance']:.1e}")
    # the members of a tone's family keep the share's rule (the family was measured with it)
    ch = next(q for q in A.PROPELLERS if q["name"].startswith("CH-47"))
    fam = lambda ks: [(r * 11.25, 9.0, k) for r in ch["companion"]["family"]["ratios"] for k in ks]
    c, c2 = A.companion(ch, 11.25, fam(range(0, 32, 2)), nwin), A.companion(ch, 11.25, fam(range(0, 40, 2)), nwin)
    check(c["found_hz"] is None and not c.get("by_family") and bool(c2.get("by_family")),
          "a family's members in 16 of 59 windows: not heard by the chance; in 20 of 59, by the share, as before")


def test_a_tone_and_a_comb_at_different_times_are_not_one_aircraft():
    """The record's own line at a second tone's place sounds with the record's own loud passages, and a comb from
    elsewhere is drowned in them: comb and tone are then heard in different windows, and the search, which sums the
    whole record, would complete a pair of them (IDEAS Ac14; `_comb_with_tone`). Comb and tone rising and falling together
    are named."""
    print("a tone and a comb heard at different times")
    t = np.arange(int(60 * FS)) / FS
    F = 68.1

    def record(seed, kind):
        rng = np.random.default_rng(seed)
        loud = (t % 10.0) < 6.0                      # the record's own source: loud for 6 s of every 10
        comb = sum(a * np.sin(2 * np.pi * k * F * t + rng.uniform(0, 6.3)) for k, a in ((1, 0.10), (2, 0.07), (3, 0.05), (4, 0.04)))
        if kind == "apart":                          # its own line at 8.129 F, with its loud passages; the comb steady under it
            return (rng.normal(0, 1, len(t)) * np.where(loud, 12.0, 1.0) + comb + 1.2 * np.sin(2 * np.pi * 8.129 * F * t) * loud).astype(np.float32)
        return (rng.normal(0, 1, len(t)) * np.where(loud, 3.0, 1.0) + comb * np.where(loud, 1.0, 0.3)
                + 0.25 * np.sin(2 * np.pi * 8.129 * F * t) * loud).astype(np.float32)

    got = {"apart": 0, "together": 0}
    for seed in (1, 2, 3):
        for kind in got:
            x = record(seed, kind)
            ls, fams = read_ac(x)
            q = next(q for q in A.airframe_search(x, fams) if q["airframe"].startswith("C-130 with T56"))
            share, held_in, elsewhere, others = A._comb_with_tone(x, q["f0_hz"], 8.129 * q["f0_hz"])
            if kind == "apart":
                got[kind] += (not named(fams) and not q["identified"] and q["tone_apart"] is not None and share < A.APART_MIN
                              and q["refused_apart"]["share"] == q["tone_apart"]
                              and elsewhere - share >= A.APART_GAP and q["z"] >= A.SEARCH_Z and q["tone_z"] >= A.SEARCH_TONE_Z)
            else:
                got[kind] += (q["identified"] and q["tone_apart"] is None and "refused_apart" not in q and share >= 0.9)
            if seed == 1:
                print(f"    {kind}: the comb in {share:.2f} of the {held_in} windows that hold the tone, {elsewhere:.2f} of the {others} others; "
                      f"comb z {q['z']:.0f}, tone z {q['tone_z']:.0f}")
    check(got["apart"] == 3, "a comb and a tone that pass every test of the summed record, heard at different times: not named (3 draws)",
          f"{got['apart']} of 3")
    check(got["together"] == 3, "comb and tone rising and falling together: named (3 draws)", f"{got['together']} of 3")
    # a comb too faint to stand in any one window is missing from none: the count alone must not refuse it
    rng = np.random.default_rng(7)
    x = (rng.normal(0, 1, len(t)) + sum(a * np.sin(2 * np.pi * k * F * t) for k, a in ((1, 0.013), (2, 0.012), (3, 0.011), (4, 0.010)))
         + 0.06 * np.sin(2 * np.pi * 8.129 * F * t) * ((t % 10.0) < 6.0)).astype(np.float32)
    share, held_in, elsewhere, others = A._comb_with_tone(x, F, 8.129 * F)
    check(A._apart(x, F, 8.129 * F) is None and share < A.APART_MIN,
          "a comb under 8 dB in every window, its tone held in some: not apart", f"the comb in {share:.2f} of {held_in} windows with the tone, {elsewhere:.2f} of {others} without")


def test_a_tone_held_through_one_passage():
    """`companion`'s third door (`_tone_stretch`): a cabin cut from several takes holds its second tone through one of
    them. A contiguous stretch of windows with the tone, too unlikely at the record's own rate even counted over every
    stretch tried, and with the comb in the same windows, is the tone; the same windows scattered, or without the
    comb there, are not."""
    print("a second tone held through one passage of the record")
    a = next(q for q in A.PROPELLERS if q["name"].startswith("C-130J"))
    F, nwin = 102.05, 39
    comb = [(F + 0.01, 20.0, k) for k in range(nwin)]
    tone = lambda ks: [(5.39 * F + 0.03 * ((k % 3) - 1), 9.5, k) for k in ks]
    beside = [(5.39 * F + o, 9.0, k) for o in (-20.0, -10.0, 10.0, 20.0) for k in range(0, nwin, 10)]   # the record's own peaks
    c = A.companion(a, F, tone(range(2, 10)) + comb + beside, nwin)
    check(c["found_hz"] is not None and c["stretch"] and not c["by_chance"] and c["share"] < A.COMPANION_SHARE
          and c["stretch"]["windows"] == 8 and c["stretch"]["chance"] <= A.COMPANION_STRETCH_P,
          "8 windows in a row of 39 with the tone and the comb: heard, through the passage", f"{c['stretch']}")
    check("through one passage" in A._companion_said(c), "... and said so")
    c = A.companion(a, F, tone(range(2, 10)) + [q for q in comb if not 2 <= q[2] < 10] + beside, nwin)
    check(c["found_hz"] is None, "the same passage with the comb missing from it: not heard")
    c = A.companion(a, F, tone(range(0, 39, 5)) + comb + beside, nwin)
    check(c["found_hz"] is None, "the same 8 windows scattered through the record: not heard", f"chance {c['chance']:.1e}")
    c = A.companion(a, F, tone(range(2, 6)) + comb + beside, nwin)
    check(c["found_hz"] is None, "4 windows in a row: not heard")


def test_a_second_tone_on_another_comb_is_that_combs():
    """The lines' path refuses a second tone that is a member of another comb of the record, as the search does
    (`_tone_on_other_comb`): a background recording with no aircraft in it (AeroSonicDB, training) held a lone line at a
    C-2A's blade-pass and, at 3.749 x, the 21st harmonic of its own series on 26.3 Hz. The airframe's own combs (its
    shaft orders, its tone's family) are not another's; a comb too dense, or read too poorly to place the multiple,
    claims nothing."""
    print("a second tone on another comb of the record")
    t = np.arange(int(30 * FS)) / FS
    F = 147.468

    def record(comb_hz, seed=0):
        rng = np.random.default_rng(seed)
        x = rng.normal(0, 1, len(t)) + 0.3 * np.sin(2 * np.pi * F * t) + 0.1 * np.sin(2 * np.pi * 3.749 * F * t)
        if comb_hz:                                  # the members the clip's series was read with
            x = x + sum(0.2 * np.sin(2 * np.pi * k * comb_hz * t + k) for k in (1, 2, 3, 12, 13, 16))
        return x.astype(np.float32)

    c2a = lambda fams: ([m for m in fams["single"] if m["airframe"].startswith("C-2A")],
                        [m for m in fams["near"] if m["airframe"].startswith("C-2A")])
    x = record(26.317)                               # 21 x 26.317 = 552.66 Hz, 0.2 Hz under the tone's place
    ls, fams = read_ac(x)
    one, near = c2a(fams)
    on = near[0].get("tone_on_other_comb") if near else None
    check(not one and bool(on) and on["k"] == 21 and abs(on["f0_hz"] - 26.317) < 0.01 and not named(fams, x),
          "a lone line at a C-2A's blade-pass, its 'tone' the 21st harmonic of the record's own series: not named", f"{on}")
    said = A.finding(dict(lines=ls, families=fams, windows=14, resolution_hz=0.25, fps=None, platform="aircraft"))
    check("21st harmonic of the record's own" in said, "... and said so")
    for comb_hz, label in ((None, "the same line and tone with no other comb: a C-2A, as before"),
                           (27.9, "... and with a comb the tone is not on (27.9 Hz): a C-2A")):
        ls, fams = read_ac(record(comb_hz))
        one, near = c2a(fams)
        check(len(one) == 1 and not one[0].get("tone_on_other_comb"), label, f"{[(m['hz'], m['companion']['found_hz']) for m in one]}")
    # the rule itself, on made-up families: what is another's comb, and what is not
    a = next(q for q in A.PROPELLERS if q["name"].startswith("C-2A"))
    T = 3.749 * F
    series = lambda f0, ks, err=0.0: dict(f0_hz=f0, members=[dict(k=k, hz=k * f0 + err * (-1) ** k) for k in ks])
    on = lambda c: A._tone_on_other_comb(a, F, T, dict(series=[c], clocks=[]))
    check(on(series(T / 21, (1, 2, 3, 12, 13, 16))) is not None, "a series with the tone on its 21st: another's")
    check(on(series(F / 8, range(1, 17))) is None and on(series(F / 4, range(1, 9))) is None,
          "the propeller's own shaft orders (F / 8, F / 4; the tone is their 30th and 15th): not another's")
    check(on(series(T / 105, range(1, 17))) is None, "a comb so dense that it claims one place in nine (5.3 Hz): claims nothing")
    check(on(series(T / 21, (1, 2), err=0.3)) is None, "a comb read too poorly to place its 21st multiple: claims nothing")
    check(on(series(T / 21, (1, 2, 3, 4))) is None, "a comb read to its 4th does not reach its 21st: claims nothing")
    check(on(series(T, (1, 2, 3))) is None, "a series on the tone itself: the tone's own harmonics")
    ch = next(q for q in A.PROPELLERS if q["name"].startswith("CH-47"))
    check(A._tone_on_other_comb(ch, 11.25, 61.44 * 11.25, dict(series=[series(10.24 * 11.25, (1, 2, 3))], clocks=[])) is None,
          "a CH-47's tone on the 6th of its own 115-Hz series: the airframe's own")


def test_the_window_says_a_search_naming():
    """The window's words (`plainly`) lead with an airframe the targeted search named, as they do with one the lines
    named, and say which evidence named it: until round 2 a search's naming was in the finding only, and the window
    said "something turning" (or "no aircraft is named") beside it."""
    print("the window says an airframe the search named")
    global RNG
    RNG = np.random.default_rng(1)
    F = 67.9
    x = tones([(F, 0.02), (2 * F, 0.016), (3 * F, 0.014), (4 * F, 0.012), (8.129 * F, 0.015)], seconds=60)
    ls, fams = read_ac(x)
    fams["searched"] = A.airframe_search(x, fams)
    head, rest = A.plainly(dict(audio_streams=[1], lines=ls, families=fams, windows=29, resolution_hz=0.25, fps=None,
                                platform="aircraft"))
    said = " ".join(rest)
    check(not named(fams) and head.startswith("The sound names the aircraft: a C-130 with four-bladed propellers"),
          "a T56 too faint for the lines: the headline names it", head)
    check("too faint for any one tone to stand out" in said and "So is a second tone, at 8.13 times that" in said
          and "no aircraft is named" not in said and "Something turns" not in said,
          "its sentences say the comb added up and the second tone, and nothing says no aircraft is named", said[:400])
    x = _wandering_rotor(1, "in step")
    ls, fams = read_ac(x)
    fams["searched"] = A.airframe_search(x, fams)
    head, rest = A.plainly(dict(audio_streams=[1], lines=ls, families=fams, windows=29, resolution_hz=0.25, fps=None,
                                platform="aircraft"))
    said = " ".join(rest)
    check(head.startswith("The sound names the aircraft: a CH-47 Chinook helicopter") and "The rotor's hum" in said
          and "would not keep step" in said and "no aircraft is named" not in said,
          "a rotor's tone followed in step: named in the headline, said in plain words", head + " | " + said[:300])


def test_a_tone_on_another_searched_comb():
    """A tone the windows hold that is a member of ANOTHER comb the search itself found names nothing (round 3). An MQ-9
    heard from the ground has its comb on 69.19 Hz, outside a T56's range, and its 8th member falls at 8.129 x 68.05 Hz:
    a faint second comb there had every test of a T56 C-130's but the sum's z. Both combs here are too faint for the
    lines, so `on_other`, which knows only the combs the lines read, does not see it."""
    print("a searched tone on another searched comb (round 3)")
    global RNG
    G1 = 68.05
    G2 = 8.129 * G1 / 8                       # the other comb's 8th member on the tone's place
    faint = [(k * G1, a) for k, a in zip(range(1, 7), (0.024, 0.022, 0.02, 0.02, 0.02, 0.02))]
    for seed in (1, 2):
        RNG = np.random.default_rng(seed)
        got, fams = searched(tones_(faint + [(k * G2, 0.03) for k in range(1, 9)], seconds=120))
        q = got.get("C-130")
        check(q is not None and not q["identified"] and q["comb_ok"] and q["tone_z"] >= A.SEARCH_TONE_Z
              and q["tone_on_other"] is None and q.get("tone_on_candidate") is not None
              and abs(q["tone_on_candidate"] - G2) < 0.02 and not fams.get("series") and not _names(fams),
              f"a comb on 68.05 Hz whose tone is the 8th member of a stronger comb on {G2:.2f} Hz: not named (draw {seed})",
              f"{None if q is None else {k: q.get(k) for k in ('f0_hz', 'z', 'tone_at_hz', 'tone_z', 'identified', 'tone_on_other', 'tone_on_candidate')}}")
    RNG = np.random.default_rng(4)
    got, fams = searched(tones_(faint + [(8.129 * G1, 0.03)], seconds=120))
    q = got.get("C-130")
    check(q is not None and q["identified"] and q.get("tone_on_candidate") is None,
          "the same comb with a tone of its own and no other comb: a C-130",
          f"{None if q is None else {k: q.get(k) for k in ('f0_hz', 'z', 'tone_at_hz', 'tone_z', 'identified', 'tone_on_candidate')}}")


def test_a_propellers_comb_of_two_members():
    """A C-130's cabin heard faintly keeps its blade-pass and the double. Two members with the tone name it only where
    the rest is as closely the airframe's as it is measured: the fundamental in the blade-pass range measured in flight,
    the tone's own peak within the entry's `within` of the ratio, and that peak one line. The source that withdrew
    round 2's two-member comb (an outdoor microphone beside a machine: 68.75 and 137.5 Hz, and a line near 559.6 Hz that
    wanders by 1.5 Hz) fails each of the three."""
    print("a propeller's comb of two members (round 3)")
    global RNG
    R = 8.129
    show = lambda q: None if q is None else (q["f0_hz"], round(float(q["z"]), 1), q["present"], q["tone_z"], q["identified"], q.get("few_members"))

    def one(parts, seed, seconds=60, fams=None):
        global RNG
        RNG = np.random.default_rng(seed)
        x = tones_(parts, seconds=seconds)
        if fams is not None:
            return next((q for q in A.airframe_search(x, fams) if q["airframe"].startswith("C-130 ")), None), fams
        got, fams = searched(x)
        return got.get("C-130"), fams
    G = 68.1
    q, fams = one([(G, 0.03), (2 * G, 0.025), (R * G, 0.03)], 1)
    fm = (q or {}).get("few_members") or {}
    check(q is not None and q["identified"] and fm.get("found") and q["present"] < A.SEARCH_MOST and not _names(fams),
          "68.1 and 136.2 Hz with a tone at 8.129 x, too weak for lines: a C-130 by its comb of two members",
          f"{show(q)}; lines {[n[:6] for n in _names(fams)]}")
    q, fams = one([(68.75, 0.03), (137.5, 0.025), (R * 68.75, 0.03)], 2)
    fm = (q or {}).get("few_members") or {}
    check(q is not None and not q["identified"] and fm.get("in_flight") is False and fm.get("second"),
          "the same at 68.75 Hz, where no T56 was read in flight: not named", f"{show(q)}")
    q, fams = one([(G, 0.03), (2 * G, 0.025), (R * G * 1.0013, 0.03)], 3)
    fm = (q or {}).get("few_members") or {}
    check(q is not None and not q["identified"] and q["tone_z"] >= A.SEARCH_TONE_Z and abs(fm.get("tone_off") or 0) > 0.0006,
          "the tone 0.13 % over its place (inside the window of a full comb's tone): not named", f"{show(q)}")
    # a line that wanders by 1.5 Hz about the tone's place, loud in every window
    RNG = np.random.default_rng(4)
    t = np.arange(int(120 * FS)) / FS
    dev = 1.5 * np.sqrt(2) * np.sin(2 * np.pi * t / 47.0 + 1.0)
    x = (RNG.normal(0, 1.0, len(t)) + 0.03 * np.sin(2 * np.pi * G * t) + 0.025 * np.sin(2 * np.pi * 2 * G * t + 1.0)
         + 0.08 * np.sin(2 * np.pi * np.cumsum(R * G + dev) / FS)).astype(np.float32)
    got, fams = searched(x)
    q = got.get("C-130")
    fm = (q or {}).get("few_members") or {}
    check(q is not None and not q["identified"] and (fm.get("tone_beside") is None or fm["tone_beside"] > A.SEARCH_FEW_BESIDE[2]),
          "a line that wanders by 1.5 Hz where the tone belongs is no tone: not named", f"{show(q)}")
    q, fams = one([(G, 0.03), (R * G, 0.03)], 5)
    check(q is not None and not q["identified"], "one line with a tone at the ratio names nothing", f"{show(q)}")
    q, fams = one([(G, 0.02), (2 * G, 0.05), (R * G, 0.03)], 6)
    check(q is not None and not q["identified"], "nor a comb whose double is the higher (a propeller is loudest at its blade-pass)",
          f"{show(q)}")
    # a C-130J named by its lines (102.05 Hz and its tone at 550.05 Hz) over two lines at 67.68 and 135.36 Hz: the tone is
    # 8.129 x 67.67 too, but it is the C-130J's (C-130J 826283 planted in NASA D027, round 2)
    q, fams = one([(67.68, 0.03), (135.36, 0.025), (102.05, 0.5), (5.39 * 102.05, 0.3)], 7)
    fm = (q or {}).get("few_members") or {}
    check([n[:6] for n in _names(fams)] == ["C-130J"] and q is not None and not q["identified"] and fm.get("tone_taken") is not None,
          "a tone the lines gave to a C-130J is not a T56's as well", f"lines {[n[:6] for n in _names(fams)]}; {show(q)}")
    # ... and the same two lines read by the lines as a hum's sidebands
    q, fams = one([(67.68, 0.03), (135.36, 0.025), (R * 67.68, 0.03)], 8,
                  fams=dict(series=[], clocks=[], single=[], sidebands=[dict(hz=(52.62, 67.68))]))
    fm = (q or {}).get("few_members") or {}
    check(q is not None and not q["identified"] and fm.get("sideband") is not None, "nor is a hum's sideband a blade-pass", f"{show(q)}")
    q, fams = one([(67.68, 0.03), (135.36, 0.025), (R * 67.68, 0.03)], 8, fams=dict(series=[], clocks=[], single=[]))
    check(q is not None and q["identified"], "(the same sound with no sideband read: named, so the check above has power)", f"{show(q)}")


# ---- improvement round 4 (2026-11-27): a comb names an airframe only where the airframe flies -----------------------
def test_a_comb_names_only_where_the_airframe_flies():
    """The mixing study on development recordings (round 4): a T56 C-130's cabin mixed into PR39 (the track's own
    double-encode line at 101.37 Hz and a cabin line at 5.386 x it) was named a C-130J, a UH-1Y's rotor series on
    19.70 Hz with a line at 55.5 x it an Osprey at 397 rpm, an H-60 cabin's lines summed on 11.37 Hz with a line at
    61.44 x it a CH-47. Each comb lies in MATCH, where a comb is looked for, and outside the range the airframe's
    blade-pass was measured at in flight with its margin (`_in_flight`): no naming on any path -- a lone line, a
    lines' series, the search's comb, the geared tones together, a tone in step -- and the finding says why."""
    print("a comb names an airframe only where the airframe flies (round 4)")
    global RNG
    RNG = np.random.default_rng(20261127)
    entry = lambda w: next(q for q in A.PROPELLERS if q["name"].startswith(w))
    j, ch = entry("C-130J"), entry("CH-47")
    check(A._in_flight(j, 102.06) and not A._in_flight(j, 101.52) and not A._in_flight(j, 102.50)
          and A._in_flight(ch, 11.21) and A._in_flight(ch, 11.32) and not A._in_flight(ch, 11.19) and not A._in_flight(ch, 11.37),
          "the rule: a C-130J's comb on 102.06 Hz, not on 101.52 or 102.50; a CH-47's on 11.21 or 11.32 Hz, not on 11.19 or 11.37")
    check(all(A._in_flight(a, F) and abs(F / (a["blades"] * a["rpm"] / 60) - 1) <= A._match(a)
              for a in A.PROPELLERS for F in a["measured_flight_hz"]),
          "every entry's measured range lies in the window its comb is looked for in, and passes the rule")
    say = lambda ls, fams: A.finding(dict(lines=ls, families=fams, windows=19, resolution_hz=0.25, fps=None))
    # a lone line
    x = tones_([(101.37, 0.3), (546.0, 0.15)], seconds=40)
    ls, fams = read_ac(x)
    near = [m for m in fams["near"] if m["airframe"].startswith("C-130J")]
    check(not named(fams, x) and bool(near) and bool(near[0].get("off_flight_range")) and bool(near[0]["companion"]["found_hz"]),
          "a lone line at 101.37 Hz with a line at 5.386 x it: no C-130J, though the tone's test passes",
          f"{named(fams, x)}, {[(m['hz'], m.get('off_flight_range'), m['companion']['found_hz']) for m in near]}")
    check("was measured at 102.04-102.08 Hz, and this lies outside it" in say(ls, fams), "and the finding says why", say(ls, fams)[:300])
    x = tones_([(102.06, 0.3), (5.390 * 102.06, 0.15)], seconds=40)
    ls, fams = read_ac(x)
    check(named(fams, x) == ["C-130J"], "the same line at 102.06 Hz with its tone: a C-130J", f"{named(fams, x)}")
    # a lines' series
    osprey = lambda F: tones_([(k * F, 0.3 / k ** 0.5) for k in range(1, 7)] + [(55.49 * F, 0.15)], seconds=60)
    x = osprey(19.70)
    ls, fams = read_ac(x)
    m = [m for s in fams["series"] for m in (s.get("propeller") or {}).get("matches_in_flight", []) if "397 rpm" in m["airframe"]]
    check(not _names(fams, x) and bool(m) and bool(m[0].get("off_flight_range")) and bool(m[0]["companion"]["found_hz"])
          and "this lies outside it" in say(ls, fams),
          "a series on 19.70 Hz (where a UH-1Y's rotor beats) with a line at 55.49 x it: no Osprey, and the finding says why",
          f"{_names(fams, x)}, {[(q.get('off_flight_range'), q['companion']['found_hz']) for q in m]}")
    x = osprey(19.81)
    ls, fams = read_ac(x)
    check(len(_names(fams, x)) == 1 and "397 rpm" in _names(fams, x)[0], "the same series on 19.81 Hz: an Osprey at 397 rpm", f"{_names(fams, x)}")
    # the search's own comb (too weak for lines)
    weak = lambda F: tones_([(k * F, 0.03) for k in range(2, 9)] + [(61.44 * F, 0.03)], seconds=60)
    q, fams = _search_of(weak(11.37), "CH-47")
    check(len(q) == 1 and not q[0]["identified"] and q[0]["comb_ok"] and not q[0]["in_flight"] and q[0]["tone_z"] >= A.SEARCH_TONE_Z
          and not named(fams), "a weak comb on 11.37 Hz with a line at 61.44 x it: the comb and the tone pass, no CH-47",
          f"{[(t['f0_hz'], t['comb_ok'], t.get('in_flight'), t['tone_z'], t['identified'], t.get('evidence')) for t in q]}, lines {named(fams)}")
    q, fams = _search_of(weak(11.26), "CH-47")
    check(len(q) == 1 and q[0]["identified"] and q[0]["in_flight"] and not q[0].get("evidence"), "the same comb on 11.26 Hz: a CH-47",
          f"{[(t['f0_hz'], t['comb_ok'], t.get('in_flight'), t['tone_z'], t['identified'], t.get('evidence')) for t in q]}")
    # the geared tones together: five sources and the comb, no 61.44x tone (as `test_geared_tones_read_together`)
    src = [s_["ratios"][0] for s_ in ch["geared"]["tones"]]

    def together(F, seed):
        global RNG
        RNG = np.random.default_rng(seed)
        x = tones_([(k * F, 0.3 / (1 + 0.15 * (k - 2))) for k in range(2, 9)] + [(r * F, 0.05) for r in src[:5]], seconds=60)
        ls, fams = read_ac(x)
        f_, E_, n_ = A._mean_excess(x)
        return [t for t in A.airframe_search(x, fams) if t["identified"] and t["airframe"].startswith("CH-47")], A.tones_together(f_, E_, ch), named(fams)
    hits, tg, by_lines = together(11.38, 21)
    check(not hits and not by_lines and tg["standing"] < 5 and A._in_flight(ch, tg["f0_hz"]),
          "five of a CH-47's geared tones and its comb at 11.38 Hz: not read together there, no CH-47",
          f"{[(t.get('evidence'), t['f0_hz']) for t in hits]}, standing {tg['standing']} at {tg['f0_hz']} Hz, lines {by_lines}")
    hits, tg, by_lines = together(11.26, 21)
    check(bool(hits) and hits[0].get("evidence") == "together" and tg["standing"] == 5, "the same at 11.26 Hz: a CH-47 by its tones together",
          f"{[(t.get('evidence'), t['f0_hz']) for t in hits]}, standing {tg['standing']} at {tg['f0_hz']} Hz")
    # a tone in step with a comb that wanders, outside the range
    x = _wandering_rotor(1, "in step", F=11.38)
    st = A.tone_in_step(x, 11.38, ch)
    ls, fams = read_ac(x)
    hits = [t for t in A.airframe_search(x, fams) if t["identified"]]
    check(not st["found"] and "measured at in flight" in (st["why"] or "") and st["z"] >= A.FOLLOW_Z and st["gain_db"] >= A.FOLLOW_GAIN_DB
          and st["loss_db"] <= -A.FOLLOW_LOSS_DB and not hits and not named(fams),
          "a tone in step with a wandering comb on 11.38 Hz: every test of the following passes, no CH-47",
          f"{st['why']}; z {st.get('z')}, gain {st.get('gain_db')} dB, loss {st.get('loss_db')} dB; named {[t['airframe'][:5] for t in hits]}")


def test_a_blade_pass_on_a_slower_comb():
    """One cabin recording is one aircraft (round 4, the mixing test on development spans). A CH-47's cabin in a noisy
    mix had been named a CH-47 and a T56 C-130 (a lone line on the rotor's 6th harmonic, 67.5 Hz, with a line of the
    track's where a T56's tone belongs) and a CH-47 and a C-130J (the search's comb on the rotor's 9th): the rotor's
    comb was too faint for the lines, so no guard that reads the lines knew it. A blade-pass that is the k-th member of
    a long comb standing on F / k in the mean spectrum names nothing (`_slower_comb`), by the lines
    (`lines_on_slower_comb`, through `refine_combs`) or by the search; a propeller's own shaft orders are no such comb."""
    print("a blade-pass on a slower machine's comb (round 4)")
    global RNG
    G = 11.267
    c130 = lambda names: len(names) == 1 and names[0].startswith("C-130 with T56")
    for seed in (1, 3):
        RNG = np.random.default_rng(seed)
        x = tones_([(k * G, 0.012) for k in range(2, 25) if k != 6] + [(6 * G, 0.12), (8.129 * 6 * G, 0.08)], seconds=240)
        ls, fams = read_ac(x)
        before = _names(fams)
        A.refine_combs(x, fams, ls)
        n = next((e for e in fams["near"] if e.get("on_slower_comb")), None)
        check(c130(before) and not _names(fams, x) and n is not None and n["on_slower_comb"]["k"] in (3, 6)
              and not any(str(L["is"]).startswith("the blade-pass of") for L in ls),
              f"a lone line on the 6th member of a rotor's comb too faint for the lines, with a T56's tone: not named (draw {seed})",
              f"by the lines alone {[b.split()[0] for b in before]}; then {None if n is None else n['on_slower_comb']}")
    RNG = np.random.default_rng(1)
    x = tones_([(6 * G, 0.12), (8.129 * 6 * G, 0.08)], seconds=240)
    ls, fams = read_ac(x)
    A.refine_combs(x, fams, ls)
    check(c130(_names(fams)), "the same line and tone with no comb under them: a C-130 (so the check above has power)",
          f"{_names(fams)}")
    # a T56's own shaft orders (17, 34, 51 ... Hz) and the faint line at a third of its blade-pass are no slower comb:
    # they fill every 3rd place of a comb on F / 6 and every 2nd of one on F / 8
    P = 17.0
    for seed in (1, 2):
        RNG = np.random.default_rng(seed)
        x = tones_([(4 * P, 0.12), (8.129 * 4 * P, 0.08)] + [(k * P, 0.025) for k in (1, 2, 3, 5, 8)] + [(4 * P / 3, 0.02)], seconds=120)
        ls, fams = read_ac(x)
        A.refine_combs(x, fams, ls)
        f, E = A._mean_excess(x)[:2]
        check(c130(_names(fams)) and A._slower_comb(f, E, 4 * P, 4) is None,
              f"a T56's blade-pass over its own shaft orders is still a C-130 (draw {seed})", f"{_names(fams)}")
    # the search: a comb on the rotor's 9th member with a tone at 5.39 x it, both too faint for the lines. (The rotor is
    # drawn so that its 9th member is a C-130J's blade-pass in flight, 102.06 Hz, a rotor of 11.34 Hz: since round 4 a
    # comb at 9 x 11.267 = 101.40 Hz is refused as no C-130J's anyway, by the in-flight range, and the control below
    # would have no power)
    G9 = 102.06 / 9
    F = 9 * G9
    comb = [(F, 0.05), (2 * F, 0.035), (3 * F, 0.035), (4 * F, 0.035), (5.39 * F, 0.04)]
    for seed in (1, 2):
        RNG = np.random.default_rng(seed)
        x = tones_([(k * G9, 0.025) for k in range(2, 21) if k % 9] + comb, seconds=120)
        ls, fams = read_ac(x)
        A.refine_combs(x, fams, ls)                   # (as `measure` reads: where the lines took the fundamental for a
        q = next((q for q in A.airframe_search(x, fams) if q["airframe"].startswith("C-130J")), None)   # lone line, they
        check(q is not None and not q["identified"] and not q["comb_ok"] and q["tone_z"] >= A.SEARCH_TONE_Z   # are refused first)
              and q["z"] >= A.SEARCH_Z and q["present"] >= A.SEARCH_MOST and q["denser_hz"] is None and q["first_on_other"] is None
              and q["on_slower_comb"] is not None and q["on_slower_comb"]["k"] == 9 and not _names(fams),
              f"a searched comb on the 9th member of a rotor's comb, with a C-130J's tone: not named (draw {seed})",
              f"{None if q is None else {k: q.get(k) for k in ('f0_hz', 'z', 'present', 'tone_z', 'identified', 'on_slower_comb')}}")
    RNG = np.random.default_rng(1)
    x = tones_(comb, seconds=120)
    ls, fams = read_ac(x)
    A.refine_combs(x, fams, ls)
    check(len(_names(fams, x)) == 1 and _names(fams, x)[0].startswith("C-130J"),
          "the same comb and tone with no rotor under them: a C-130J", f"{_names(fams, x)}")


def test_a_comb_with_no_fundamental_shows_more_of_itself():
    """A CH-47's blade-pass lies under the band, so its comb has five members where the others have six and no
    fundamental to be asked the fundamental's tests. Three of five were enough, and a T56's propellers give three (their
    blade-pass as x6 of 11.33 Hz, their shaft's 2nd order as x3, a faint line at a third of the blade-pass as x2): with
    any line where 61.44 x F falls, a P-3, an HC-130, and an H-60 cabin were named CH-47s in the mixing test. Four of
    five, or the long comb (SEARCH_MOST_UNDER)."""
    print("a comb with no fundamental in the band shows more of itself (round 4)")
    global RNG
    show = lambda q: None if q is None else {k: q.get(k) for k in ("f0_hz", "z", "present", "long_comb", "tone_z", "comb_ok", "identified", "few_under_band")}
    for seed in (1, 2):
        RNG = np.random.default_rng(seed)
        F = 11.33
        got, _ = searched(tones_([(2 * F, 0.03), (3 * F, 0.035), (6 * F, 0.10), (12 * F, 0.05), (61.44 * F, 0.04)], seconds=120))
        q = got.get("CH-47")
        check(q is not None and not q["identified"] and q["few_under_band"] and q["z"] >= A.SEARCH_Z and q["tone_z"] >= A.SEARCH_TONE_Z
              and abs(q["present"] - 0.6) < 1e-6 and not q["long_comb"],
              f"three of a CH-47's five members (a T56's 22.7, 34, and 68 Hz) with a line at 61.44 x: not named (draw {seed})", f"{show(q)}")
    RNG = np.random.default_rng(1)
    F = 11.25
    got, _ = searched(tones_([(k * F, 0.03) for k in (2, 3, 4, 6)] + [(61.44 * F, 0.04)], seconds=120))
    q = got.get("CH-47")
    check(q is not None and q["identified"] and not q["few_under_band"] and not q["long_comb"], "four of five: a CH-47", f"{show(q)}")
    got, _ = searched(tones_([(k * F, 0.03) for k in (2, 3, 6)] + [(k * F, 0.03) for k in range(7, 25)] + [(61.44 * F, 0.04)], seconds=120))
    q = got.get("CH-47")
    check(q is not None and q["identified"] and q["long_comb"] and abs(q["present"] - 0.6) < 1e-6,
          "three of five on a comb that stands to its 24th member: a CH-47", f"{show(q)}")


def test_one_comb_is_one_aircrafts():
    """A UH-1Y's four-bladed rotor (296 rpm: 19.73 Hz) beats inside the window of the Osprey's 397-rpm entry. With its own
    two geared tones (34.50 x and 139.5 x: 138 and 558 to a turn of the rotor) the comb is a UH-1Y's; with one of them
    it is named nothing (a track's own line near 681 Hz is too common for one tone to name); with the Osprey's tone
    (55.49 x), an Osprey's; with a UH-1Y's 34.50 x AND the Osprey's -- a UH-1Y cabin over a track with peaks of its own
    where the Osprey's tone belongs, round 4 -- it is named by neither, by the lines or by the search (`_contenders`)."""
    print("one comb is one aircraft's: a UH-1Y, an Osprey at 397 rpm, and a comb with both second tones")
    global RNG
    RNG = np.random.default_rng(20261127)
    U, U2, O = 34.50, 139.5, 55.49

    def rotor(F, ratios, amp=0.08):
        return tones([(k * F, 0.3 / k ** 0.5) for k in range(1, 15)] + [(r * F, amp) for r in ratios], seconds=30, wander=0.0005)
    got = _names(read_ac(rotor(19.70, (U, U2)), fps=30)[1])
    check(len(got) == 1 and got[0].startswith("UH-1Y"), "a comb on 19.70 Hz with tones at 34.50x and 139.5x: a UH-1Y", f"{[g[:40] for g in got]}")
    x = rotor(19.70, (U,))
    ls, fams = read_ac(x, fps=30)
    c = [q["companion"] for s in fams["series"] if s.get("propeller") for q in s["propeller"]["matches_in_flight"] if q["airframe"].startswith("UH-1Y")]
    check(not _names(fams, x) and len(c) == 1 and c[0]["found_hz"] is None and c[0].get("heard_alone_hz"),
          "the same with the tone at 34.50x alone: heard, and named nothing (the lines, then the search)", f"{_names(fams, x)}, {c}")
    said = A.finding(fields_of(x, platform="aircraft"))
    check("one of the two tones its name needs is missing" in said, "and the finding says so", said[:300])
    got = _names(read_ac(rotor(19.80, (O,)), fps=30)[1])
    check(len(got) == 1 and "397 rpm" in got[0], "a comb on 19.80 Hz with a tone at 55.49x: an Osprey at 397 rpm, as before",
          f"{[g[:40] for g in got]}")
    for ratios, what in (((U, U2, O), "a UH-1Y's two tones and the Osprey's"), ((U, O), "a UH-1Y's 34.50x alone and the Osprey's")):
        x = rotor(19.75, ratios)
        ls, fams = read_ac(x, fps=30)
        m = [q for s in fams["series"] if s.get("propeller") for q in s["propeller"]["matches_in_flight"]]
        check(not _names(fams, x) and len(m) == 2 and all(q.get("contended_by") for q in m),
              f"a comb on 19.75 Hz with {what}: named by neither (the lines, then the search)",
              f"{_names(fams, x)}, {[(q['airframe'][:12], q['companion']['found_hz'], q.get('contended_by') and len(q['contended_by'])) for q in m]}")
    said = A.finding(fields_of(x, platform="aircraft"))
    check("two second tones name neither" in said, "and the finding says why", said[:300])
    # too weak for the lines: the search's own reading
    weak = lambda F, ratios: tones_([(k * F, 0.03) for k in range(1, 9)] + [(r * F, 0.03) for r in ratios], seconds=60)
    show = lambda q: [(k, v["f0_hz"], v["z"], v["tone_z"], v["identified"], (v.get("partner") or {}).get("z"), (v.get("contended_by") or "")[:12])
                      for k, v in q.items() if k[:2] in ("UH", "MV")]
    q, fams = searched(weak(19.70, (U, U2)))
    check(q["UH-1Y"]["identified"] and not q["MV-22/CV-22 397"]["identified"] and abs(q["UH-1Y"]["f0_hz"] - 19.70) < 0.02,
          "the UH-1Y too weak for lines: found by the search, on 19.70 Hz, and no Osprey", f"{show(q)}")
    q, fams = searched(weak(19.70, (U,)))
    check(not q["UH-1Y"]["identified"] and q["UH-1Y"]["tone_z"] >= A.SEARCH_TONE_Z and not q["UH-1Y"]["partner"]["stands"],
          "the same without its partner tone: not named", f"{show(q)}")
    q, fams = searched(weak(19.80, (O,)))
    check(q["MV-22/CV-22 397"]["identified"] and not q["UH-1Y"]["identified"], "an Osprey at 397 rpm too weak for lines: found, as before",
          f"{show(q)}")
    for ratios, what in (((U, U2, O), "all three tones"), ((U, O), "a UH-1Y's 34.50x alone and the Osprey's")):
        q, fams = searched(weak(19.75, ratios))
        check(not q["UH-1Y"]["identified"] and not q["MV-22/CV-22 397"]["identified"]
              and (q["MV-22/CV-22 397"].get("contended_by") or "").startswith("UH-1Y"),
              f"{what} on one comb: the search names neither, the Osprey contended by the UH-1Y's tone", f"{show(q)}")
    by = lambda word, F: [b["name"][:12] for b in A._contenders(next(a for a in A.PROPELLERS if word in a["name"]), F)]
    check(by("UH-1Y", 19.70) == ["MV-22/CV-22 "] and by("397 rpm", 19.80) == ["UH-1Y Venom "] and by("397 rpm", 20.10) == []
          and by("410 rpm", 20.50) == [] and by("C-130J", 102.0) == [],
          "contenders: the UH-1Y and the Osprey at 397 rpm where their windows overlap; no other pair of the table",
          f"{by('UH-1Y', 19.70)}, {by('397 rpm', 19.80)}, {by('397 rpm', 20.10)}, {by('410 rpm', 20.50)}")
    in_ = lambda F: any(m["airframe"].startswith("UH-1Y") for m in A.propeller(F)["matches_in_flight"])
    check(in_(19.56) and in_(19.91) and not in_(19.98) and not in_(20.00) and not in_(19.47),
          "the UH-1Y's own window: 19.56 and 19.91 Hz in; a third of the field rate and of the mains (19.98, 20.00) and 19.47 Hz out")
    got = _names(read_ac(rotor(19.99, (U, U2)), fps=30)[1], rotor(19.99, (U, U2)))
    check(not any(g.startswith("UH-1Y") for g in got), "a comb on 19.99 Hz with both tones (34.50 x it is 690 Hz, by a CH-47's tone): no UH-1Y",
          f"{[g[:40] for g in got]}")


def _drawn_pass(parts, v, r0, cpa, seconds, fs=FS, c=A.SOUND_C, noise=1.0, reverse=False):
    """A source passing on a straight line in a quieter background: its own noise and tones fall off as 1 / R (R the
    range, about r0 at the closest point), parts = [(rest hz, amplitude at r0, (silent from, to) or None)]."""
    t = np.arange(int(seconds * fs)) / fs
    near = r0 / np.sqrt(r0 ** 2 + (v * (t - cpa)) ** 2)
    x = RNG.normal(0, 0.2 * noise, len(t)) + noise * near * RNG.normal(0, 1, len(t))
    for f0, amp, gap in parts:
        hz = A.doppler(t, f0, v, r0, cpa - r0 / c, c=c)
        a = amp * near
        if gap:
            a[(t > gap[0]) & (t < gap[1])] = 0.0
        x += a * np.sin(2 * np.pi * np.cumsum(hz) / fs)
    return (x[::-1] if reverse else x).astype(np.float32)


def test_a_pass_found_without_a_band():
    """`passes` finds an aircraft passing without being told where to listen (round 5, 2026-11-27). RECORD 139's case:
    a jet 185 m up at 88 m/s, its fan tones at 1.5-2.4 kHz sweeping 250 Hz/s, each fading about the closest point (9 s
    drawn where RECORD 139 has 7, so the record is louder about the closest point by PASS_LEVEL_DB with room); a
    propeller's comb at 110 m/s and 400 m; and what is no pass: noise, a cabin's steady comb, the pass played backwards
    (every tone rises), a car's pass, and a tone heard on one side only (the closest point never heard)."""
    print("a pass found without a band")
    called = lambda ps: [p for p in ps if p["called"]]
    # the jet: both fan tones fade 2.3-3.5 s (heard closest at 4.0 s), so each is two pieces; 7 s as RECORD 139
    x = _drawn_pass([(2400.0, 0.4, (2.8, 4.0)), (1480.0, 0.4, (2.8, 4.0))], 88.0, 185.0, 4.5, 9.0)
    p = called(A.passes(x))
    check(len(p) == 1 and abs(p[0]["v_ms"] / 88 - 1) < 0.03 and abs(p[0]["r0_m"] / 185 - 1) < 0.08
          and abs(p[0]["cpa_s"] - 4.5) < 0.2 and p[0]["measured"],
          "a jet's fan tones broken by the closest point: one pass, its speed, range, and time",
          f"{[(q['v_ms'], q['r0_m'], q['cpa_s'], q['checks']) for q in p]}")
    check(bool(p) and p[0].get("kind") == "jet", "... a jet's: tones only, all over 400 Hz", f"{p and p[0].get('kind')}")
    # the forward tones never come back; a weaker aft tone of another rest frequency is heard after the closest point
    x = _drawn_pass([(2400.0, 0.4, (2.8, 9.1)), (1480.0, 0.4, (2.8, 9.1)), (2300.0, 0.25, (0.0, 4.0))], 88.0, 185.0, 4.5, 9.0)
    p = called(A.passes(x))
    check(len(p) == 1 and abs(p[0]["v_ms"] / 88 - 1) < 0.03 and abs(p[0]["r0_m"] / 185 - 1) < 0.08,
          "the approach's tones and an aft tone of its own after the fade: one pass, the far side joined",
          f"{[(q['v_ms'], q['r0_m'], q.get('far_side')) for q in p]}")
    # the approach alone: an aircraft may be heard passing, but its speed and range are not measurements (they trade)
    x = _drawn_pass([(2400.0, 0.4, (2.8, 9.1)), (1480.0, 0.4, (2.8, 9.1))], 88.0, 185.0, 4.5, 9.0)
    ps = A.passes(x)
    check(not [q for q in ps if q["measured"]], "the approach alone: no speed or range measured (the closest point is not heard)",
          f"{[(q['v_ms'], q['r0_m'], q['checks']) for q in ps]}")
    # a propeller: 68 Hz and its harmonics, 110 m/s, 400 m, closest at 12 s of 24
    parts = [(68.0, 1.0, None), (136.0, 0.6, None), (204.0, 0.4, None), (272.0, 0.3, None)]
    x = _drawn_pass(parts, 110.0, 400.0, 12.0, 24.0)
    p = called(A.passes(x))
    check(len(p) == 1 and abs(p[0]["v_ms"] / 110 - 1) < 0.03 and abs(p[0]["r0_m"] / 400 - 1) < 0.05,
          "a propeller's comb passing: its speed and range", f"{[(q['v_ms'], q['r0_m']) for q in p]}")
    check(bool(p) and p[0].get("kind") == "propeller" and abs((p[0].get("comb_hz") or 0) - 68.0) < 0.5,
          "... a propeller's, by its comb in its own frame", f"{p and (p[0].get('kind'), p[0].get('comb_hz'))}")
    check("An aircraft passed" in A.passes_said(p), "... and said so", A.passes_said(p)[:80])
    x = _drawn_pass(parts, 110.0, 400.0, 12.0, 24.0, reverse=True)
    check(not called(A.passes(x)), "the same pass played backwards (every tone rises): none")
    # a car: 300 Hz and harmonics, 20 m/s, 12 m
    x = _drawn_pass([(300.0, 0.8, None), (600.0, 0.5, None)], 20.0, 12.0, 6.0, 12.0)
    check(not called(A.passes(x)), "a road vehicle's pass (20 m/s, 12 m): no aircraft")
    # speech-like: the same propeller's tones heard only in bursts (0.3-0.6 s on, as long off, as voiced syllables
    # come and go) at one level: the tones fall as a pass would, but come and go, and the level does not follow
    t = np.arange(int(24 * FS)) / FS
    on = np.zeros(len(t), bool)
    s = 0.0
    while s < 24:
        d = RNG.uniform(0.3, 0.6)
        on[(t >= s) & (t < s + d)] = True
        s += d + RNG.uniform(0.6, 1.2)
    x = RNG.normal(0, 0.5, len(t))
    for k, amp in ((1, 1.0), (2, 0.6), (3, 0.4)):
        x += on * amp * np.sin(2 * np.pi * np.cumsum(k * A.doppler(t, 68.0, 110.0, 400.0, 12.0 - 400.0 / A.SOUND_C)) / FS)
    check(not called(A.passes(x.astype(np.float32))), "falling tones in bursts at one level (speech-like): none")
    # a cabin: a steady comb wandering 0.3 %, and noise alone
    x = tones([(68.0 * k, 0.3 / k) for k in range(1, 7)], seconds=30.0, wander=0.003)
    check(not called(A.passes(x)), "a cabin's steady, wandering comb: none")
    check(not called(A.passes(RNG.normal(0, 1, int(20 * FS)).astype(np.float32))), "noise: none")


def test_measure_reads_a_pass_on_the_ground_only():
    """`measure` reads passes on a record not made on an aircraft (PASS_IN_MEASURE), and says so; on an aircraft it
    does not read them (its own machinery has no Doppler)."""
    print("measure reads a pass on the ground only")
    parts = [(68.0, 1.0, None), (136.0, 0.6, None), (204.0, 0.4, None)]
    x = _drawn_pass(parts, 110.0, 400.0, 12.0, 24.0, noise=0.5)
    with tempfile.TemporaryDirectory() as d:
        _wav(os.path.join(d, "pass.wav"), np.interp(np.arange(int(24 * 48000)) / 48000, np.arange(len(x)) / FS, x))
        f = A.measure(os.path.join(d, "pass.wav"), fps=30).fields
        check(any(p["called"] for p in f.get("passes") or []) and "An aircraft passed" in f["finding"],
              "on the ground: the pass read and said", f"{f.get('passes_error')}")
        f = A.measure(os.path.join(d, "pass.wav"), fps=30, platform="aircraft").fields
        check("passes" not in f and "passed" not in f["finding"], "recorded on an aircraft: not read")


def _walk(n, rng, rel, tau=1.5):
    """A smooth random wander of relative size `rel` (sd) and correlation time `tau` s, n samples at FS."""
    k = int(tau * FS)
    ker = np.hanning(k)
    w = np.convolve(rng.normal(0, 1, n + k), ker / ker.sum(), mode="valid")[:n]
    return rel * w / (w.std() + 1e-12)


def multirotor(seconds=20.0, shaft=80.0, rotors=4, spread=0.05, wander=0.02, blades=2, pole_pairs=7, snr_db=0.0, seed=0,
               steady=False):
    """A drawn multirotor: each rotor its own speed (within `spread`), wandering by `wander` (sd) as a flight controller
    drives it, with its blade-pass comb (12 members, 3 dB down each), shaft-rate members (imbalance) and the motor's
    electrical tone at pole pairs x the shaft rate; white noise `snr_db` under it. Returns (sound, the rotors' speeds)."""
    rng = np.random.default_rng(seed)
    n = int(seconds * FS)
    x = np.zeros(n)
    base = shaft * (1 + rng.uniform(-spread, spread, rotors))
    for j in range(rotors):
        S = base[j] * (1 + (0.0 if steady else _walk(n, rng, wander)))
        ph = 2 * np.pi * np.cumsum(S) / FS + rng.uniform(0, 6.3)
        for k in range(1, 13):
            x += 10 ** (-3 * (k - 1) / 20) * np.sin(blades * k * ph + rng.uniform(0, 6.3))
        for k in (1, 3, 5):
            x += 10 ** ((-10 - 3 * k) / 20) * np.sin(k * ph + rng.uniform(0, 6.3))
        x += 10 ** (-12 / 20) * np.sin(pole_pairs * ph + rng.uniform(0, 6.3))
    x += rng.normal(0, x.std() * 10 ** (-snr_db / 20), n)
    return x.astype(np.float32), base


def one_comb(seconds=20.0, f0=120.0, wander=0.03, snr_db=-10.0, seed=0, steady=False, gaps=False):
    """One harmonic comb (12 members) wandering by `wander`, or held (`steady`), or coming and going as syllables do
    (`gaps`), in white noise."""
    rng = np.random.default_rng(seed)
    n = int(seconds * FS)
    F = f0 * (1 + (0.0 if steady else _walk(n, rng, wander)))
    ph = 2 * np.pi * np.cumsum(F) / FS
    x = sum(10 ** (-3 * (k - 1) / 20) * np.sin(k * ph + rng.uniform(0, 6.3)) for k in range(1, 13))
    if gaps:
        env, i = np.zeros(n), 0
        while i < n:
            on, off = int(rng.uniform(0.3, 0.6) * FS), int(rng.uniform(0.15, 0.4) * FS)
            env[i:i + on] = 1
            i += on + off
        x = x * env
    x = x + rng.normal(0, x.std() * 10 ** (-snr_db / 20), n)
    return x.astype(np.float32)


def _suborders_of(x, f0):
    """The reading's sub-order measure (`_drone_suborders`) on a drawn record, about its middle, near f0."""
    from scipy import ndimage
    t, g, G, lev = A._drone_frames(x)
    Gc = ndimage.maximum_filter1d(np.clip(G, 0, A.DRONE_CAP), 2 * A.DRONE_TOL_CELLS + 1, axis=1)
    Fg, Sal = A._drone_sum(Gc, g, A._drone_shifts())
    mu, sd = np.median(Sal, axis=0), 1.4826 * np.median(np.abs(Sal - np.median(Sal, axis=0)), axis=0) + 1e-6
    a = len(t) // 2 - 12
    return A._drone_suborders((Sal - mu) / sd, Gc, g, Fg, a, a + 24, f0, len(t))


def test_a_multirotor_is_heard():
    """A small multirotor (round 5, `drones`): four rotors a few percent apart, each wandering as a flight controller
    drives it, are heard as two wandering combs, and the first comb sits on a rotor's shaft rate or its two-bladed
    blade-pass; what is not a multirotor stays silent."""
    print("a small multirotor: two wandering combs a few percent apart")
    hit, near = 0, 0
    for seed in range(5):
        x, base = multirotor(seed=seed)
        d = A.drones(x)
        if d and d["multirotor"]:
            hit += 1
            F = d["f0_hz"]
            near += any(abs(F / (k * r) - 1) <= 0.03 for k in (1, 2) for r in base)
    check(hit >= 4, "a drawn quadrotor (rotors 5 % apart, each wandering 2 %) is heard as a multirotor", f"{hit} of 5")
    check(near == hit, "and its comb lies within 3 % of a rotor's mean shaft rate or twice it (each wanders 2 %)",
          f"{near} of {hit}")
    found = 0
    for seed in range(5):
        x, _ = multirotor(seed=seed, steady=True)
        found += bool((A.drones(x) or {}).get("multirotor"))
    check(found == 0, "the same rotors held at fixed speeds (governed machines) are not", f"{found} of 5")
    for lab, mk in (("one wandering comb (one rotor, an engine, an insect)", lambda s: one_comb(seed=s)),
                    ("one held comb (a propeller, a supply)", lambda s: one_comb(seed=s, steady=True)),
                    ("a comb that comes and goes as speech does", lambda s: one_comb(f0=150, wander=0.08, snr_db=-5, gaps=True, seed=s)),
                    ("white noise", lambda s: np.random.default_rng(s).normal(size=20 * FS).astype(np.float32))):
        found = sum(bool((A.drones(mk(seed)) or {}).get("multirotor")) for seed in range(5))
        check(found == 0, f"{lab}: no multirotor", f"{found} of 5")
    geared = 0
    for seed in range(3):                           # an engine and its propeller through a gearbox (an MQ-1's 2.43:1):
        rng = np.random.default_rng(seed)           # two combs wandering together at a fixed ratio
        n = 20 * FS
        F1 = 60.0 * (1 + _walk(n, rng, 0.03))
        ph = 2 * np.pi * np.cumsum(F1) / FS
        x = sum(10 ** (-3 * (k - 1) / 20) * (np.sin(k * ph) + np.sin(k * (2 / 2.43) * ph + 1.0)) for k in range(1, 13))
        x = (x + rng.normal(0, x.std() * 10 ** 0.5, n)).astype(np.float32)
        geared += bool(A.drones(x)["multirotor"])
    check(geared == 0, "two combs locked in one ratio while they wander (a geared engine and propeller) are not",
          f"{geared} of 3")
    engine = 0
    for seed in range(3):                           # a machine near the microphone (Argyle): every order of a 12.7-Hz
        rng = np.random.default_rng(seed)           # shaft, the 8th and 9th loudest, all wandering together
        n = 20 * FS
        g0 = 12.7 * (1 + _walk(n, rng, 0.02))
        ph = 2 * np.pi * np.cumsum(g0) / FS
        x = sum((1.0 if k in (8, 9, 16, 18, 24, 27) else 0.35) * np.sin(k * ph + rng.uniform(0, 6.3)) for k in range(3, 160))
        x = (x + rng.normal(0, x.std() * 10 ** 0.25, n)).astype(np.float32)
        engine += bool(A.drones(x)["multirotor"])
        if seed == 0:
            sub_engine = _suborders_of(x, 8 * 12.7)
    check(engine == 0, "a slower shaft's orders (an engine's dense comb, 8th and 9th loudest) are not two rotors",
          f"{engine} of 3")
    xq, base = multirotor(seed=1)
    sub_quad = _suborders_of(xq, 2 * float(np.median(base)))
    check(sub_engine[0] is not None and sub_engine[0] >= A.DRONE_SUB_DB and sub_quad[0] is not None
          and sub_quad[0] < A.DRONE_SUB_DB, "its sub-orders stand (a slower shaft); a two-bladed quadrotor's do not",
          f"engine {sub_engine}, quadrotor {sub_quad}")
    x, _ = multirotor(seed=1, snr_db=-25)
    check(not A.drones(x)["multirotor"], "a multirotor 25 dB under the noise is not claimed")
    check(A.drones(np.zeros(1000, np.float32)) is None, "a record shorter than a frame: no reading")


def test_a_multirotors_comb_on_a_known_family_is_that_familys():
    """A wandering comb whose fundamental is a multiple or fraction of a family the lines already explain is that family's
    (a hum through a transport's wow, a frame-rate buzz), not a rotor's."""
    print("a comb on a known family is that family's")
    check(A._drone_known(120.0, dict(mains=dict(f0_hz=60.0))) == "mains", "120 Hz on 60-Hz mains: the mains'")
    check(A._drone_known(133.33, dict(bus=dict(f0_hz=400.0))) == "bus", "400/3 Hz on a 400-Hz bus: the bus'")
    check(A._drone_known(93.3, dict(mains=dict(f0_hz=60.0), bus=dict(f0_hz=399.7))) is None, "93.3 Hz: no family's")


def test_a_multirotor_that_is_a_passing_aircraft():
    """A multirotor's combs that a passing aircraft's Doppler-shifted tones explain are that aircraft's (Argyle: a
    propeller aircraft at ~3 km, 93 m/s, its nine tones on the comb's members): the piece is refused; a slow pass (a
    drone flying by is slower than DRONE_PASS_V), a pass far from the piece, and a pass whose tones miss the comb are not."""
    print("a multirotor that is a passing aircraft")
    def reading():
        q = dict(t0_s=270.0, t1_s=276.25, f0_hz=74.83, second_hz=66.19, z=12.7, z2=6.4, halves_db=-0.4, comb=1)
        return dict(pieces=[q], multirotor=True, gates={}, f0_hz=74.83, second_hz=66.19)
    fac = float(A.doppler(np.array([273.1]), 1.0, 93.4, 2980.0, 299.35 - 2980.0 / A.SOUND_C)[0])
    tones = [k * 74.83 / fac for k in range(2, 8)]
    ps = [dict(v_ms=93.4, r0_m=2980.0, cpa_s=299.35, span_s=(237.75, 299.94), tones_hz=tones, called=True, c=A.SOUND_C)]
    d = A.drones_vs_passes(reading(), ps)
    check(not d["multirotor"] and d["aircraft_pieces"] and d["aircraft_pieces"][0]["aircraft"]["tones_on"] == 6,
          "a pass at 93 m/s whose six tones lie on the comb takes the piece", f"{d.get('aircraft_pieces')}")
    slow = [dict(ps[0], v_ms=15.0)]
    check(A.drones_vs_passes(reading(), slow)["multirotor"], "a pass at 15 m/s (a drone's own flyby speed) does not")
    far = [dict(ps[0], span_s=(500.0, 560.0), cpa_s=560.0)]
    check(A.drones_vs_passes(reading(), far)["multirotor"], "nor a pass heard minutes away from the piece")
    off = [dict(ps[0], tones_hz=[(k + 0.5) * 74.83 / fac for k in range(2, 8)])]
    check(A.drones_vs_passes(reading(), off)["multirotor"], "nor a pass whose tones fall between the comb's members")


def test_the_window_says_a_multirotor():
    """The window's words for a multirotor: plain, no trade words, the rotors' speed given both ways."""
    print("the window says a multirotor")
    x, _ = multirotor(seed=1)
    f = fields_of(x)
    f["drones"] = A.drones(x, f["families"])
    head, rest = A.plainly(f)
    check(head.startswith("The sound holds a small multirotor drone"), "the headline says a small multirotor drone", head)
    txt = " ".join(rest)
    check("times a second" in txt and "flight controller" in txt, "and says how fast its rotors turn, and why they wander",
          txt[:160])
    bad = [w for w in TRADE if w in (head + " " + txt).lower()]
    check(not bad, "in words without the trade's", f"{bad}")
    check("small multirotor" in (A.finding(f) or ""), "the finding says it too")
    g = dict(f, lines=[], families={})                # a multirotor heard with no steady line at all (its tones wander)
    check("small multirotor" in A.finding(g) and A.plainly(g)[0].startswith("The sound holds a small multirotor drone"),
          "and so do both where no tone holds still for a 4-s window")


# ---- round 5 (2026-11-27, agent rotors): helicopters named by their tail rotor's comb --------------------------------
def test_a_ch53e_by_its_tail_rotor():
    """A CH-53E's cabin: its four-bladed tail rotor's comb (46.6 Hz and harmonics) with the seven-bladed main rotor's
    blade-pass at 0.4479 x it is a CH-53E; the comb alone is not, nor with a line 3 % off the ratio; a CH-53K's tail
    (48.05 Hz) with its main rotor at the same ratio is outside where the CH-53E flies; and the entry's seven geared
    sources together name it without its comb, where six do not."""
    print("a CH-53E by its tail rotor")
    a = next(q for q in A.PROPELLERS if q["name"].startswith("CH-53E"))
    T, R = 46.6, a["companion"]["ratio"]
    comb = [(k * T, 1.0 / k) for k in range(1, 7)]

    def reading(parts, seed, seconds=60):
        global RNG
        RNG = np.random.default_rng(seed)
        x = tones_(parts, seconds=seconds)
        ls, fams = read_ac(x)
        return x, fams, [q for q in A.airframe_search(x, fams) if q["identified"]]
    x, fams, hits = reading(comb + [(R * T, 0.5)], 51)
    got = sorted({n.split(" ")[0].replace("search:", "") for n in named(fams)} | {q["airframe"].split()[0] for q in hits})
    check(got == ["CH-53E"], "the tail rotor's comb with the main rotor's blade-pass at 0.448 x: a CH-53E, and nothing else", f"{got}")
    x, fams, hits = reading(comb, 52)
    check(not named(fams) and not hits, "the tail rotor's comb alone: nothing", f"{named(fams)} {[q['airframe'][:20] for q in hits]}")
    x, fams, hits = reading(comb + [(1.03 * R * T, 0.5)], 53)
    check(not any(q["airframe"].startswith("CH-53E") for q in hits) and not any("CH-53E" in n for n in named(fams)),
          "with the line 3 % off the ratio: no CH-53E", f"{named(fams)} {[q['airframe'][:20] for q in hits]}")
    K = 48.05                                     # a CH-53K's tail rotor (720 rpm, four blades), its main rotor at 0.448 x
    x, fams, hits = reading([(k * K, 1.0 / k) for k in range(1, 7)] + [(R * K, 0.5)], 54)
    check(not any(q["airframe"].startswith("CH-53E") for q in hits) and not any("CH-53E" in n for n in named(fams)),
          "a CH-53K's tail rotor at 48.05 Hz with the same ratio: outside the CH-53E's range, not named",
          f"{named(fams)} {[(q['airframe'][:20], q['f0_hz']) for q in hits]}")
    src = [s_["ratios"][0] for s_ in a["geared"]["tones"]]
    x, fams, hits = reading([(r * T, 0.06) for r in src], 55)
    h = [q for q in hits if q["airframe"].startswith("CH-53E")]
    check(bool(h) and h[0].get("evidence") == "together" and h[0]["together"]["standing"] == 7,
          "its seven geared sources without the comb: named by its tones together", f"{[q.get('together') for q in h]}")
    x, fams, hits = reading([(r * T, 0.06) for r in src[:6]], 56)
    check(not any(q["airframe"].startswith("CH-53E") for q in hits), "six of them without the comb: not",
          f"{[(q['airframe'][:12], q.get('together')) for q in hits]}")


def test_a_comb_on_the_codecs_frame_rate():
    """An AAC encoder at 48 kHz frames at 46.875 Hz, inside the CH-53E's tail-rotor window. A comb exactly there, with a
    line at 0.4479 x it, is the encoder's frames and names nothing (CODEC_COMB_HZ); the same comb 0.1 Hz off is a
    CH-53E's."""
    print("a comb on the codec's frame rate")
    a = next(q for q in A.PROPELLERS if q["name"].startswith("CH-53E"))
    R = a["companion"]["ratio"]

    def reading(T, seed):
        global RNG
        RNG = np.random.default_rng(seed)
        x = tones_([(k * T, 1.0 / k) for k in range(1, 7)] + [(R * T, 0.5)], seconds=60)
        ls, fams = read_ac(x)
        return sorted({n.split(" ")[0].replace("search:", "") for n in named(fams, x)})
    got = reading(48000 / 1024, 71)
    check(not any(g.startswith("CH-53E") for g in got), "a comb at 46.875 Hz with a line at 0.448 x it: no CH-53E", f"{got}")
    check(A._on_codec_frames(46.875) and not A._on_codec_frames(46.87) and not A._on_codec_frames(46.6),
          "the frame rate within 0.003 Hz only")
    got = reading(46.775, 72)
    check(got == ["CH-53E"], "the same comb 0.1 Hz lower: a CH-53E", f"{got}")


def test_a_codec_comb_read_off_its_rate_on_a_short_record():
    """(r9b) On a record of a few windows the search's fit places a comb only to its own uncertainty, and the codec's frame
    family is read a few thousandths of a hertz off its rate: where the record's lines read that family, a comb within
    CODEC_COMB_SIGMAS of the fit's uncertainty of the frame rate is the encoder's; where they do not, only CODEC_COMB_HZ."""
    print("a codec's comb read off its rate on a short record")
    fr = 48000 / 1024
    check(A._on_codec_frames(fr + 0.004, 0.0066, [fr]) and not A._on_codec_frames(fr + 0.004, 0.0066, [])
          and not A._on_codec_frames(fr + 0.004, None, [fr]) and not A._on_codec_frames(fr + 0.02, 0.0066, [fr]),
          "46.879 Hz with sd 0.0066 and the family read: the codec's; without the family, or 0.02 Hz off: not")
    a = next(q for q in A.PROPELLERS if q["name"].startswith("CH-53E"))
    global RNG
    RNG = np.random.default_rng(81)
    x = tones_([(k * fr, 0.6) for k in range(1, 9)] + [(a["companion"]["ratio"] * fr, 0.6)], seconds=6, noise=1.0)
    ls, fams = read_ac(x)
    got = sorted({n.split(" ")[0].replace("search:", "") for n in named(fams, x)})
    check(not any(g.startswith("CH-53E") for g in got), "a 6-s record of the frame family with a line at 0.448 x it: no CH-53E",
          f"{got}; codec {[c['frame_hz'] for c in fams.get('codec', [])]}")


def test_a_lone_line_on_the_codecs_frame_rate():
    """(integ5d) A lone line has no other member for the codec's family to be read from: within CODEC_COMB_SIGMAS of its
    own uncertainty (`_line_sd`) of a frame rate it is the encoder's frame line, the family read or not; a line 0.1 Hz
    lower with the same second tone is a CH-53E's."""
    print("a lone line on the codec's frame rate")
    check(A._on_codec_frames(46.878, A._line_sd(dict(hz_sd=0.01, windows=9)), any_rate=True)
          and not A._on_codec_frames(46.878, A._line_sd(dict(hz_sd=0.01, windows=9)))
          and not A._on_codec_frames(46.80, A._line_sd(dict(hz_sd=0.01, windows=9)), any_rate=True),
          "46.878 Hz, spread 0.01 Hz over 9 windows: the frame line's (as a lone line); 46.80 Hz: not")
    a = next(q for q in A.PROPELLERS if q["name"].startswith("CH-53E"))
    R = a["companion"]["ratio"]
    global RNG
    for T, seed, want in ((48000 / 1024 + 0.003, 91, False), (46.775, 92, True)):
        RNG = np.random.default_rng(seed)
        x = tones_([(T, 2.0), (R * T, 0.8)], seconds=40)
        ls, fams = read_ac(x)
        got = [m["airframe"].split()[0] for m in fams["single"]]
        check(("CH-53E" in got) == want, f"a lone line at {T:.3f} Hz with a line at 0.448 x it: " + ("a CH-53E" if want else "no CH-53E"),
              f"{got}; near {[(m['airframe'].split()[0], m.get('on_codec_frames')) for m in fams['near']]}")


def test_a_naming_tone_under_the_records_cut():
    """(r9b) Under the record's own low cut a naming tone names only where the windows' own test hears it: a CH-53E's
    tail-rotor comb high-passed at 120 Hz with a faint 21-Hz main-rotor tone is not named by any path; the same comb
    and tone unfiltered, the tone standing, are."""
    print("a naming tone under the record's own low cut")
    from scipy.signal import butter, sosfiltfilt
    a = next(q for q in A.PROPELLERS if q["name"].startswith("CH-53E"))
    T, R = 46.6, a["companion"]["ratio"]
    global RNG
    RNG = np.random.default_rng(82)
    x = tones_([(k * T, 1.5 / k ** 0.5) for k in range(1, 13)] + [(R * T, 0.4)], seconds=60)
    sos = butter(6, 120.0, "highpass", fs=FS, output="sos")
    y = sosfiltfilt(sos, x).astype(np.float32) + RNG.normal(0, 0.02, len(x)).astype(np.float32)
    ls, fams = read_ac(y)
    got = sorted({n.split(" ")[0].replace("search:", "") for n in named(fams, y)})
    check(A.low_cut(y) >= 60 and not any(g.startswith("CH-53E") for g in got),
          "high-passed at 120 Hz (cut read over 60 Hz): no CH-53E", f"cut {A.low_cut(y)}, {got}")
    ls, fams = read_ac(x)
    got = sorted({n.split(" ")[0].replace("search:", "") for n in named(fams, x)})
    check(got == ["CH-53E"], "unfiltered: a CH-53E", f"{got}")


def test_a_uh1n_by_its_two_tones():
    """A UH-1N's cabin: its two-bladed rotor's comb on 10.75 Hz (under the band, heard from x2), the tail rotor at
    5.1296 x and the 771-Hz tone at 71.35 x: a UH-1N; without the 771-Hz tone (as heard from the ground), nothing; with
    the tail line 3 % off its ratio, nothing."""
    print("a UH-1N by its two tones")
    F = 10.75
    comb = [(k * F, 0.8 / (1 + 0.1 * k)) for k in range(2, 17)]

    def reading(parts, seed):
        global RNG
        RNG = np.random.default_rng(seed)
        x = tones_(parts, seconds=60)
        ls, fams = read_ac(x)
        return sorted({n.split(" ")[0].replace("search:", "") for n in named(fams, x)})
    got = reading(comb + [(5.1296 * F, 0.5), (71.35 * F, 0.3)], 61)
    check(got == ["UH-1N"], "a comb on 10.75 Hz with its tail rotor at 5.13 x and a tone at 71.35 x: a UH-1N", f"{got}")
    got = reading(comb + [(5.1296 * F, 0.5)], 62)
    check(not any(g.startswith("UH-1N") for g in got), "with the tail rotor alone: no UH-1N", f"{got}")
    got = reading(comb + [(1.03 * 5.1296 * F, 0.5), (71.35 * F, 0.3)], 63)
    check(not any(g.startswith("UH-1N") for g in got), "with the tail line 3 % off its ratio: no UH-1N", f"{got}")


# ---- round 5 (2026-11-27, agent `match`): a comb and its tones integrated over every window ---------------------------
def _integrated_of(x, word):
    """The `integrated` reading of the first entry whose name starts with `word`, on record x, with the search's own
    comb z (the capped sum against 2,500 fundamentals; for a rotor the long comb too), as `airframe_search` reads it."""
    from scipy.stats import norm
    a = next(q for q in A.PROPELLERS if q["name"].startswith(word))
    f, E, n = A._mean_excess(x)
    fw, Ew, _ = A._excess_windows(x)
    res = f[1] - f[0]

    def cv(F):
        h = [A._peak_near(f, E, k * F, max(res / 2, 0.003 * k * F)) for k in range(1, A.SEARCH_K + 1) if A.BAND[0] <= k * F <= A.COMB_TOP]
        return float(np.mean(np.minimum(h, A.SEARCH_CAP))) if h else 0.0
    null = np.array([cv(F) for F in np.geomspace(9.0, 400.0, 2500)])
    med = float(np.median(null))
    mad = 1.4826 * float(np.median(np.abs(null - med))) or 1e-9
    rot = a.get("kind") in ("rotor", "proprotor")

    def comb_z(F):
        z = (cv(F) - med) / mad
        if rot:
            z = max(z, float(norm.isf(max(A._long_comb(f, E, F, ())["p_all"], 1e-300))))
        return z
    r = A.integrated(A._Windows(fw, Ew), a, comb_z)
    return r, A.integrated_places(r)


def test_a_comb_and_its_tones_integrated_over_the_windows():
    """A cabin's tone is heard in a few windows (an ideal detector finds a T56 C-130's 10 dB over the recording's own
    floor in a median 12 % of the windows of the 2026-11-25 spans), and a rotor's tone wanders with its blade-pass:
    the mean excess spectrum the search reads dilutes the one and smears the other. Read window by window and summed
    before any threshold (`integrated`), against the same reading at ratios 2-8 % off: a T56 comb with its tone in a
    quarter of the windows is found; so is a wandering CH-47 with its 61.44 x tone; a comb with a tone at another ratio,
    a steady line with no comb under it, and noise are not."""
    print("a comb and its tones read window by window and summed: intermittent and wandering tones found, nothing else")
    global RNG
    RNG = np.random.default_rng(20261128)
    t = np.arange(int(60 * FS)) / FS
    F = 67.9

    def t56(ratio, tone_amp=0.25):
        x = RNG.normal(0, 1.0, len(t))
        for k, amp in ((1, 0.05), (2, 0.04), (3, 0.03), (4, 0.03)):
            x += amp * np.sin(2 * np.pi * k * F * t + RNG.uniform(0, 6.3))
        gate = (np.floor(t / 4.0) % 4 == 0).astype(float)            # on in one 4-s block of every four
        x += tone_amp * gate * np.sin(2 * np.pi * ratio * F * t + RNG.uniform(0, 6.3))
        return x.astype(np.float32)
    x = t56(8.129)
    r, found = _integrated_of(x, "C-130 with T56")
    check(bool(found) and abs(found[0][0] / F - 1) < 2e-3, "a T56 comb with its tone in a quarter of the windows: found at its F",
          f"{[(round(q[0], 3), q[1]) for q in found[:2]]}")
    q, fams = searched(x)
    row = q.get("C-130") or {}
    check(any(nm.startswith("C-130 with T56") for nm in _names(fams, x)), "and the method names it a T56 C-130",
          f"{row.get('evidence')}, {row.get('integrated') or (row.get('integrated_tried') or [None])[0]}")
    r, found = _integrated_of(t56(8.42), "C-130 with T56")
    check(not found, "the same comb with its tone at 8.42 x: no place passes", f"{[(round(q[0], 3), q[1]) for q in found[:2]]}")
    x = (RNG.normal(0, 1.0, len(t)) + 0.25 * np.sin(2 * np.pi * 552.0 * t)).astype(np.float32)
    r, found = _integrated_of(x, "C-130 with T56")
    check(not found, "a steady 552-Hz line with no comb under it: no place passes", f"{[(round(q[0], 3), q[1]) for q in found[:2]]}")
    # a CH-47 whose rotor wanders 0.3 %, its tone geared to it
    G = 11.26
    dev = 0.003 * np.sin(2 * np.pi * 0.05 * t + 0.4)
    x = RNG.normal(0, 1.0, len(t))
    for k in range(2, 17):
        x += 0.05 * np.sin(2 * np.pi * np.cumsum(k * G * (1 + dev)) / FS + RNG.uniform(0, 6.3))
    x += 0.12 * np.sin(2 * np.pi * np.cumsum(61.44 * G * (1 + dev)) / FS)
    x = x.astype(np.float32)
    r, found = _integrated_of(x, "CH-47")
    f, E, n = A._mean_excess(x)
    tz = A._z_local(f, E, 61.44 * G, A.COMPANION_TOL * 61.44 * G, peak=True)
    check(bool(found) and found[0][1]["tone"] >= A.INTEGRATED_TONE_Z, "a CH-47 wandering 0.3 %, its tone followed window by window: found",
          f"{[(round(q[0], 3), q[1]) for q in found[:2]]}; the mean spectrum's tone z {round(float(tz), 1)}")
    hits = 0
    for i in range(6):
        x = RNG.normal(0, 1.0, int(30 * FS)).astype(np.float32)
        for word in ("C-130 with T56", "C-130J", "H-60", "CH-47", "MV-22/CV-22 Osprey in airplane", "UH-1Y"):
            hits += bool(_integrated_of(x, word)[1])
    check(hits == 0, "noise alone (6 records of 30 s, six entries each): no place passes", f"{hits}")


def test_a_t6_texan_by_its_power_turbine():
    """A T-6 Texan II heard in its cockpit (round 5): the four-bladed propeller at 2,000 rpm (133.4 Hz) and the PT6A-68's
    power turbine turning at 14.990 times the propeller (FAA E26NE), 3.7476 x the blade-pass (500 Hz). Named with that
    tone, by the lines and, too weak for lines, by the search; not without it; not for a comb on the propeller's shaft
    speed whose 4th and 15th members stand where the blade-pass and the tone would (15 / 4 = 3.75 lies inside the tone's
    window, and the window ends halfway to it: lone lines in that 4 : 15 ratio are no T-6); not outside the range the T-6
    was measured at in flight; not with a King Air 200's PT6A-42 tone (15.08 / 4 = 3.771 x a four-bladed propeller at
    2,000 rpm)."""
    print("a T-6 Texan II by its power turbine")
    global RNG
    RNG = np.random.default_rng(20261128)
    T6 = next(a for a in A.PROPELLERS if a["name"].startswith("T-6"))
    R, F = T6["companion"]["ratio"], 133.44

    def cockpit(F, ratio, amp=0.08, seconds=30):
        parts = [(k * F, 0.3 / k) for k in range(1, 9)] + ([(ratio * F, amp)] if ratio else [])
        return tones(parts, seconds=seconds, wander=0.0003)
    got = _names(read_ac(cockpit(F, R), fps=30)[1])
    check(len(got) == 1 and got[0].startswith("T-6"), "a comb on 133.44 Hz with a tone at 3.7476 x it: a T-6", f"{[g[:40] for g in got]}")
    x = cockpit(F, None)
    check(not _names(read_ac(x, fps=30)[1], x), "the same comb without the tone: nothing named (the lines, then the search)")
    x = tones([(k * F / 4, 0.3 / k ** 0.5) for k in range(1, 40)], seconds=30, wander=0.0003)
    got = _names(read_ac(x, fps=30)[1], x)
    check(not any(g.startswith("T-6") for g in got), "a comb on 33.36 Hz to its 39th member (x4 and x15 where a T-6's blade-pass and "
          "tone would be): no T-6", f"{[g[:40] for g in got]}")
    lo = T6["measured_flight_hz"][0] * (1 - A.FLIGHT_MARGIN)
    x = cockpit(lo * 0.997, R)
    got = _names(read_ac(x, fps=30)[1], x)
    check(not any(g.startswith("T-6") for g in got), f"a comb 0.3 % under the range measured in flight ({lo * 0.997:.2f} Hz) with the tone: "
          "no T-6", f"{[g[:40] for g in got]}")
    # two lone lines 4 and 15 times a spacing of 33.36 Hz (an AeroSonicDB background clip with no aircraft: 133.42 and
    # 500.34 Hz, 3.750 x): the T-6's ceiling lies halfway to the propeller's 15th shaft order (`_tone_over`)
    x = tones([(133.42, 0.25), (500.34, 0.08)], seconds=12)
    got = _names(read_ac(x, fps=30)[1], x)
    check(not any(g.startswith("T-6") for g in got), "lone lines at 133.42 and 500.34 Hz (3.750 x, the 15th shaft order): no T-6",
          f"{[g[:40] for g in got]}")
    x = tones([(133.42, 0.25), (R * 133.42, 0.08)], seconds=12)
    got = _names(read_ac(x, fps=30)[1], x)
    check(any(g.startswith("T-6") for g in got), "the same lone line with its tone at 3.7476 x: a T-6", f"{[g[:40] for g in got]}")
    x = cockpit(133.3, 15.083 / 4)
    got = _names(read_ac(x, fps=30)[1], x)
    check(not any(g.startswith("T-6") for g in got), "a King Air 200's four-bladed propeller at 2,000 rpm with its PT6A-42's tone "
          "(3.771 x): no T-6", f"{[g[:40] for g in got]}")
    weak = tones_([(k * F, 0.015) for k in range(1, 7)] + [(R * F, 0.015)], seconds=60)
    q, fams = searched(weak)
    check("T-6" in q and q["T-6"]["identified"] and abs(q["T-6"]["f0_hz"] - F) < 0.05, "a T-6 too weak for lines: found by the search",
          f"{[(q[k]['f0_hz'], q[k]['z'], q[k]['tone_z']) for k in q if k == 'T-6']} {_names(fams)}")
    check(not any(v["identified"] for k, v in q.items() if not k.startswith("T-6")), "and nothing else",
          f"{[k for k, v in q.items() if v['identified']]}")


def test_a_c2a_tone_on_its_shaft_order():
    """The C-2A's tone, 3.749 x its eight-bladed propeller's blade-pass, sits 0.027 % under the propeller's 30th shaft
    order (30 / 8 = 3.75): two lone lines at 8 and 30 times one spacing near 147.4 Hz, or a comb of members 8, 16, 24 and
    30 alone, had named a C-2A. Its `ceiling` lies halfway: a tone at 3.75 x names nothing; the C-2A at 3.749 x still is."""
    print("a C-2A's tone beside its propeller's 30th shaft order")
    global RNG
    RNG = np.random.default_rng(20261128)
    F = 147.45
    g = F / 8
    x = tones([(k * F, 0.3 / k) for k in range(1, 9)] + [(3.749 * F, 0.08)], seconds=30, wander=0.0003)
    got = _names(read_ac(x, fps=30)[1], x)
    check(len(got) == 1 and got[0].startswith("C-2A"), "a comb on 147.45 Hz with its tone at 3.749 x: a C-2A", f"{[n[:12] for n in got]}")
    for parts, what in (([(8 * g, 0.25), (30 * g, 0.08)], "lone lines at 8 and 30 times 18.43 Hz"),
                        ([(k * g, 0.2) for k in (8, 16, 24, 30)], "a comb of members 8, 16, 24 and 30 of 18.43 Hz"),
                        ([(k * F, 0.3 / k) for k in range(1, 9)] + [(30 * g, 0.08)], "a C-2A's comb with a tone at 3.750 x")):
        x = tones(parts, seconds=30, wander=0.0003)
        got = _names(read_ac(x, fps=30)[1], x)
        check(not any(n.startswith("C-2A") for n in got), f"{what}: no C-2A", f"{[n[:12] for n in got]}")


def test_a_propellers_members_are_no_bus():
    """A T-6 cockpit (DVIDS 568694; props, round 5): the propeller's comb on 133.4 Hz puts its 3rd and 6th members at
    400.3 and 800.6 Hz, where a 400-Hz supply's 1st and 2nd would be, and they had been read as "an aircraft's 400-Hz
    power". Lines that are members of a denser comb holding many more of the record's lines, a comb not held as a
    crystal, are that comb's. A supply beside a propeller elsewhere, and a supply with its own steady half-frequency
    family (PR111's 199.80 Hz), stay supplies."""
    print("a propeller's members are no 400-Hz supply")
    rng = np.random.default_rng(1128)                      # its own draws: the other checks' stay as they were

    def draw(parts, seconds=30.0, wander=0.0):
        t = np.arange(int(seconds * FS)) / FS
        x = rng.normal(0, 1.0, len(t))
        for hz, a in parts:
            if wander:
                ph = 2 * np.pi * np.cumsum(hz + wander * hz * np.sin(2 * np.pi * 0.11 * t + rng.uniform(0, 6.3))) / FS
            else:
                ph = 2 * np.pi * hz * t + rng.uniform(0, 6.3)
            x += a * np.sin(ph)
        return x.astype(np.float32)
    ls, fams = read(draw([(k * 133.44, 0.3 / k) for k in range(1, 9)], wander=0.0003), fps=30)
    check(not fams.get("bus") and not fams.get("bus_possible") and (fams.get("not_bus") or {}).get("comb"),
          "a comb on 133.44 Hz to its 8th member: its x3 and x6 are no supply", f"{fams.get('bus')}, {fams.get('not_bus')}")
    ls, fams = read(draw([(k * 399.6, 0.3) for k in (1, 2, 3, 4, 5)] + [(k * 68.0, 0.3 / k) for k in range(1, 9)],
                         wander=0.0), fps=30)
    check(fams.get("bus") and abs(fams["bus"]["f0_hz"] - 399.6) < 0.1 and not fams.get("not_bus"),
          "a supply (x1-x5) beside a propeller on 68 Hz: the supply", f"{fams.get('bus')}, {fams.get('not_bus')}")
    ls, fams = read(draw([(k * 399.6, 0.3) for k in (1, 2, 3, 4, 5)] + [(k * 199.8, 0.2) for k in (1, 3, 5, 7, 9, 11, 13, 15)]),
                    fps=30)
    check(fams.get("bus") and abs(fams["bus"]["f0_hz"] - 399.6) < 0.1 and not fams.get("not_bus"),
          "a supply with its steady half-frequency family: the supply", f"{fams.get('bus')}, {fams.get('not_bus')}")


# ---- the two channels (IDEAS Ac30, 2026-11-30) ------------------------------------------------------------------
def _diffuse(d, seconds=12.0, fs=48000, n_src=150, seed=7, level=0.05):
    """Two microphones d m apart in a diffuse field: n_src independent noises from directions spread evenly over the
    sphere, each reaching the second microphone d cos(theta) / c later (a fractional delay, applied as a phase)."""
    rng = np.random.default_rng(seed)
    n = int(seconds * fs)
    nf = 1 << int(np.ceil(np.log2(n)))
    f = np.fft.rfftfreq(nf, 1 / fs)
    L, R = np.zeros(len(f), complex), np.zeros(len(f), complex)
    for c in rng.uniform(-1, 1, n_src):
        X = np.fft.rfft(rng.normal(0, 1, nf))
        L += X
        R += X * np.exp(-2j * np.pi * f * d * c / A.C_SOUND)
    x = np.column_stack([np.fft.irfft(L, nf)[:n], np.fft.irfft(R, nf)[:n]])
    return level * x / np.std(x)


def _stereo_file(tmp, name, x2, fs=48000, aac=True):
    """x2 (n, 2) within +-1 as a two-channel WAV, then (aac) through the release's encode: AAC-LC 96 kb/s, 48 kHz."""
    src = os.path.join(tmp, f"{name}.wav")
    _wav2(src, x2[:, 0], x2[:, 1], fs)
    if not aac:
        return src
    out = os.path.join(tmp, f"{name}.m4a")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-c:a", "aac", "-b:a", "96k", "-ar", "48000", "-ac", "2",
                    out], check=True)
    return out


def test_two_microphones_in_a_diffuse_field():
    """IDEAS Ac30: two microphones a phone apart (8 and 15 cm) in a diffuse field, through the release's AAC encode, read
    as two microphones of a phone's size, their spacing within a quarter; a camera's pair (4 cm) as two microphones."""
    print("two microphones in a diffuse field (Ac30)")
    with tempfile.TemporaryDirectory() as tmp:
        for d in (0.08, 0.15):
            c = A.channels(_stereo_file(tmp, f"d{d}", _diffuse(d)))
            check(c["layout"] == "two microphones" and c.get("size") == "phone"
                  and abs(c["spacing_cm"] / (100 * d) - 1) < 0.25,
                  f"{100 * d:.0f} cm apart: two microphones of a phone's size, the spacing within a quarter",
                  f"{c['layout']}, {c.get('spacing_cm')} cm {c.get('spacing_cm_interval')}, {c.get('size')}, dip {c.get('dip')}")
        c = A.channels(_stereo_file(tmp, "d0.04", _diffuse(0.04)))
        check(c["layout"] == "two microphones", "4 cm apart (a camera's pair): two microphones",
              f"{c['layout']}, {c.get('spacing_cm')} cm, {c.get('size')}, dip {c.get('dip')}")
        p = A.plainly(dict(audio_streams=[dict(codec="aac", sample_rate=48000, channels=2)], silent=False, lines=[],
                           windows=3, families={}, channels=A.channels(_stereo_file(tmp, "d0.15b", _diffuse(0.15, seed=8)))))
        txt = " ".join([p[0]] + p[1])
        check("Two microphones a short distance apart recorded this sound" in txt and "centimeters apart" in txt
              and "not copied from a camera's or a sensor's own sound line" in txt,
              "the window says two microphones, their size, and that the sound was not copied from a line", txt[-300:])


def test_one_signal_two_signals_and_silence():
    """One signal in both channels is `copied`, even 2 s of it; a signal per channel is `separate`; a silent channel is
    `one silent`; a mix of a shared and two own signals (a flat 0.6) is `related`, not two microphones; a one-channel
    file has no reading to say."""
    print("one signal, two signals, a silent channel, a mix (Ac30)")
    rng = np.random.default_rng(31)
    a, b, e = (rng.normal(0, 0.05, 48000 * 12) for _ in range(3))
    with tempfile.TemporaryDirectory() as tmp:
        c = A.channels(_stereo_file(tmp, "copied", np.column_stack([a, a])))
        check(c["layout"] == "copied", "one signal in both channels: copied", f"{c['layout']} {c.get('side_to_mid_db')}")
        c = A.channels(_stereo_file(tmp, "short", np.column_stack([a[:96000], a[:96000]])))
        check(c["layout"] == "copied", "2 s of one signal in both channels: copied all the same", c["layout"])
        c = A.channels(_stereo_file(tmp, "separate", np.column_stack([a, b])))
        check(c["layout"] == "separate", "a signal per channel: separate", f"{c['layout']} most {c.get('most')}")
        c = A.channels(_stereo_file(tmp, "silent", np.column_stack([a, np.zeros_like(a)])))
        check(c["layout"] == "one silent" and c.get("silent") == "right", "the right channel silent: one silent",
              f"{c['layout']} {c.get('silent')}")
        c = A.channels(_stereo_file(tmp, "mix", np.column_stack([a + 0.8 * b, a + 0.8 * e])))
        check(c["layout"] == "related", "a shared signal under two own ones: related, not two microphones",
              f"{c['layout']} low {c.get('low')} dip {c.get('dip')}")
        c = A.channels(_stereo_file(tmp, "short2", _diffuse(0.12, seconds=3.0)))
        check(c["layout"] == "too short", "3 s of two microphones: too short to read", c["layout"])
        mono = os.path.join(tmp, "mono.wav")
        _wav(mono, a)
        c = A.channels(mono)
        check(c["layout"] == "one channel" and A.channels_said(c) == "" and A.channels_plainly(c) is None,
              "a one-channel file: nothing to say of its channels", c["layout"])


def test_a_phones_processing_and_a_stretch_of_one_signal():
    """A phone that makes its channels agree again over 1.8 kHz (as PR-017 and an iPhone 13 do) is still two
    microphones, but its spacing is not said; 8 s of one signal laid into a two-microphone record (narration) is found
    where it is, and its voiced bursts are on a wire where the record's own are in the air."""
    print("a phone's processing, and a stretch of one signal (Ac30)")
    fs = 48000
    x = _diffuse(0.13, seconds=30.0, seed=11)
    X = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(len(x), 1 / fs)
    X[f > 1800, 1] = X[f > 1800, 0]                 # the high band one signal, as the phones' processing makes it
    y = np.fft.irfft(X, len(x), axis=0)
    with tempfile.TemporaryDirectory() as tmp:
        c = A.channels(_stereo_file(tmp, "processed", y))
        check(c["layout"] == "two microphones" and c.get("recovers_hz") and 1500 <= c["recovers_hz"] <= 2600
              and not c.get("size"),
              "the channels agree again over 1.8 kHz: two microphones, the recovery found, no size said",
              f"{c['layout']}, back at {c.get('recovers_hz')}, size {c.get('size')}, {c.get('spacing_cm')} cm")
        z = _diffuse(0.13, seconds=30.0, seed=12)
        rng = np.random.default_rng(13)
        talk = rng.normal(0, 1, 8 * fs) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 3.0 * np.arange(8 * fs) / fs)))
        talk *= 0.08 / np.std(talk)
        z[10 * fs:18 * fs, 0] = talk
        z[10 * fs:18 * fs, 1] = talk
        fields = dict(impulses=dict(bursts=[dict(t0_s=12.0, t1_s=15.0, syllables=True),
                                            dict(t0_s=23.0, t1_s=26.0, syllables=True)]))
        c = A.channels(_stereo_file(tmp, "insert", z), fields=fields)
        one = c.get("one_signal") or []
        check(c["layout"] == "two microphones" and len(one) == 1 and 9.0 <= one[0]["t0_s"] <= 11.0
              and 17.0 <= one[0]["t1_s"] <= 19.0,
              "8 s of one signal at 10-18 s is found there to a second, and nowhere else", f"{c['layout']}, {one}")
        v = c.get("voices") or []
        check(len(v) == 2 and v[0]["kind"] == "wire" and v[1]["kind"] == "air",
              "the burst inside it is on a wire, the record's own in the air", f"{v}")
        s = A.channels_said(c)
        check(f"From {one[0]['t0_s']:.0f} to {one[0]['t1_s']:.0f} s the channels carry one signal" in s if one else False,
              "the finding says where the one signal lies", s[-260:])


def test_a_tone_in_the_air_and_one_in_the_recorder():
    """A steady tone that reaches two microphones 13 cm apart from 40 degrees off their axis (a steady phase difference)
    is heard in the air; one added the same to both channels (made inside the recorder) is the same in both; a tone at
    20 Hz cannot show the difference at that spacing."""
    print("a tone in the air and one in the recorder (Ac30)")
    fs, d = 48000, 0.13
    x = _diffuse(d, seconds=30.0, seed=21)
    t = np.arange(len(x)) / fs
    tau = d * np.cos(np.radians(40)) / A.C_SOUND
    for hz, amp in ((700.0, 0.02), (1100.0, 0.02), (20.0, 0.05)):
        if hz == 700.0:
            x[:, 0] += amp * np.sin(2 * np.pi * hz * t)
            x[:, 1] += amp * np.sin(2 * np.pi * hz * (t - tau))
        else:
            x += amp * np.sin(2 * np.pi * hz * t)[:, None]
    fields = dict(lines=[dict(hz=700.0, steady=True), dict(hz=1100.0, steady=True), dict(hz=20.0, steady=True)])
    with tempfile.TemporaryDirectory() as tmp:
        c = A.channels(_stereo_file(tmp, "tones", x), fields=fields)
        k = {round(q["hz"]): q for q in c.get("lines") or []}
        expect = 360 * 700 * tau
        check(k.get(700, {}).get("kind") == "air" and abs(abs(k[700]["phase_deg"]) - expect) < 10,
              f"700 Hz from 40 degrees off the axis: in the air, its phase {expect:.0f} degrees within 10",
              f"{k.get(700)}")
        check(k.get(1100, {}).get("kind") == "same", "1100 Hz added to both channels: the same in both", f"{k.get(1100)}")
        check(k.get(20, {}).get("kind") == "too low", "20 Hz: too low to tell at 13 cm", f"{k.get(20)}")
        s = A.channels_said(c)
        check("Heard in the air" in s and "700.0 Hz" in s and "The same in both channels" in s,
              "the finding says which tone came through the air", s[-300:])


def test_measure_reads_the_two_channels():
    """`measure` reads the channels of a two-channel file and says it in the finding and the window; `light` skips it."""
    print("measure reads the two channels (Ac30)")
    with tempfile.TemporaryDirectory() as tmp:
        p = _stereo_file(tmp, "m", _diffuse(0.12, seconds=20.0, seed=41))
        r = A.measure(p, platform="hand")
        c = r.fields.get("channels") or {}
        head, rest = A.plainly(r.fields)
        check(c.get("layout") == "two microphones" and "Two microphones hear one place" in r.fields["finding"]
              and any("Two microphones a short distance apart" in q for q in rest),
              "measure: two microphones, in the finding and on the window's page", f"{c.get('layout')}")
        check("channels" not in A.measure(p, platform="hand", light=True).fields, "light: the channels are not read")


def main():
    for t in (test_a_four_bladed_propeller_in_flight, test_a_six_bladed_propeller_heard_alone,
              test_the_codecs_frames_are_the_codec, test_a_supply_is_a_clock, test_what_wanders_is_neither,
              test_noise_gives_nothing, test_a_short_record_is_read_coarsely, test_the_fold,
              test_what_looks_like_an_airframe_but_is_not, test_a_blade_pass_alone_identifies_nothing,
              test_the_field_rate_is_not_the_mains, test_two_supplies_and_the_pulldown,
              test_a_bus_on_the_field_comb_is_only_possible, test_a_pass_gives_speed_and_range,
              test_what_the_window_says, test_the_platform_names_the_engine, test_the_command,
              test_the_clips_own_sound_is_among_flickers_lookalikes,
              test_an_electronic_clock_is_not_something_turning, test_the_band_edge_records_an_earlier_encode,
              test_a_backgrounds_wall_the_loud_passages_pass, test_one_filter_at_two_loudnesses,
              test_two_supplies_in_one_short_piece, test_a_clocks_phase_finds_the_joins,
              test_a_steps_instant_is_placed_on_the_lines, test_chunk_marks_found_blind,
              test_rotorcraft_combs_are_not_mains, test_impulses_cut_edges_and_bursts,
              test_a_targeted_search_finds_a_weak_airframe, test_a_rotor_through_a_phone_is_no_t56,
              test_a_tone_beside_its_window_is_not_the_tone, test_a_comb_at_a_ratio_of_another_is_that_combs,
              test_two_agreeing_lines_are_the_mains, test_a_tone_family_is_not_a_possible_bus,
              test_a_clock_heard_through_the_frame_rate, test_the_flyover_checks, test_the_t56_familys_other_tone,
              test_an_np2000_c130h_is_not_named, test_a_mains_track_follows_the_grid,
              test_a_tone_in_step_with_a_wandering_comb, test_geared_tones_read_together, test_geared_tones_summed,
              test_the_search_reads_f_where_the_harmonics_peak, test_the_fit_is_not_dragged_by_a_neighbours_line,
              test_a_wandering_rotors_f_and_its_uncertainty, test_a_comb_outside_the_range_is_not_the_airframes,
              test_an_osprey_at_its_third_setting, test_a_comb_on_multiples_is_the_multiples_comb,
              test_a_chinooks_tone_is_a_family, test_a_long_comb_stands_member_by_member,
              test_a_propellers_shaft_orders_are_no_rotor, test_a_guard_spares_the_rotors_own,
              test_on_a_short_record_the_tone_stands_unrivalled, test_a_tone_in_few_windows_but_too_many_for_chance,
              test_a_tone_and_a_comb_at_different_times_are_not_one_aircraft, test_a_tone_held_through_one_passage,
              test_a_second_tone_on_another_comb_is_that_combs, test_the_window_says_a_search_naming,
              test_a_propellers_comb_of_two_members, test_a_tone_on_another_searched_comb,
              test_a_comb_names_only_where_the_airframe_flies, test_a_blade_pass_on_a_slower_comb,
              test_a_comb_with_no_fundamental_shows_more_of_itself, test_one_comb_is_one_aircrafts,
              test_a_pass_found_without_a_band, test_measure_reads_a_pass_on_the_ground_only,
              test_a_shots_echo_is_counted_with_it, test_syllables_are_not_shots,
              test_speech_is_optional_and_said_plainly, test_a_quiet_record_is_raised_for_the_gate,
              test_a_multirotor_is_heard,
              test_a_multirotors_comb_on_a_known_family_is_that_familys, test_the_window_says_a_multirotor,
              test_a_multirotor_that_is_a_passing_aircraft, test_a_ch53e_by_its_tail_rotor,
              test_a_comb_on_the_codecs_frame_rate, test_a_codec_comb_read_off_its_rate_on_a_short_record,
              test_a_lone_line_on_the_codecs_frame_rate, test_a_naming_tone_under_the_records_cut,
              test_a_uh1n_by_its_two_tones,
              test_a_rotor_heard_from_above_its_low_cut, test_a_rotor_under_the_records_cut,
              test_a_rotor_over_the_records_cut, test_one_osprey_one_setting_at_a_time,
              test_a_propeller_in_the_window_of_a_comb_read_over_the_cut, test_the_low_cut_is_said,
              test_a_comb_and_its_tones_integrated_over_the_windows, test_a_t6_texan_by_its_power_turbine,
              test_a_c2a_tone_on_its_shaft_order, test_a_propellers_members_are_no_bus,
              test_two_microphones_in_a_diffuse_field, test_one_signal_two_signals_and_silence,
              test_a_phones_processing_and_a_stretch_of_one_signal, test_a_tone_in_the_air_and_one_in_the_recorder,
              test_measure_reads_the_two_channels):
        t()
    if traffic.WARNS:
        print(f"\n{len(traffic.WARNS)} WARN (a count on drawn data in the yellow, not failed): " + "; ".join(traffic.WARNS))
    print(f"\n{'OK' if not FAIL else 'FAILED'}: {len(FAIL)} failing check(s)" + ("" if not FAIL else "\n  " + "\n  ".join(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
