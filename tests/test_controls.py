"""Does the flicker stage still hear the controls as it did? One of everything, from saved curves (ROADMAP.md 0.5.0).

The controls harness. Each control is what `flicker.judge` was given when the control was measured from its video -- the
curves of the object, of its background apertures and of its lights, its size and track, the fields measured before the
judging and the planted dots of the encoding control (`tools/controls/save_controls.py`) -- kept in the reference-data
folder's `controls/curves/` and judged again here under both beat rules, with no video: minutes, not hours. What a control
is, and what it must give, is `tests/golden/controls.csv`:

- **birds keep their beats** -- the Galileo flyers (60 frames a second, a camera that does not move), PR135's flock, and
  birds of the labelled infrared set (Svanström et al. 2021), a distant one among them, the size bin nearest PURSUE's;
- **non-birds get none** -- a drone, an airplane and a helicopter of the labelled set (a distant one of each), the
  WA9ONY-5 balloon, PR23, PR055 and PR071: the report never says "Beats like a bird" of them;
- **the strobe helicopters keep their trains** (V_HELICOPTER_054 and _030, item 13);
- **the false alarm of record stays as it is, with its cause** -- since the floor went to 7 % (method section 43),
  HELICOPTER_024, a 3.53-Hz beat at 7.8 % that the capped point disc hears: the one non-bird the report names a bird on
  the whole set. A change that removes one is an improvement to be checked and written down, not a silent pass. One was
  removed so on 2026-11-13: DRONE_059, named at 10.00 Hz, a third of the frame rate. A third of its frames are held (a
  20-a-second source in a 30-a-second file), the held-pictures test (M3) missed the cadence by a hair (a burst of holds
  inside it: 0.843 against 0.85), and the holds' own rhythm was heard as a beat. The word is read in blocks now (method
  section 35), the band's top is 8 Hz, and the drone is held here as a non-bird. A second on 2026-11-17: HELICOPTER_043,
  named at 2.09 Hz with 21 % of its brightness and put down to a fence line and poles passing behind it. Its beat follows
  its track's own jitter (method section 69: the label's box hops 0.6 px over a body wider than the disc; with the
  jitter's share taken out 27 % of the beat is left, and with the brightness read again on the track smoothed over a third
  of a second, 27 %, the stage finding no beat there). It is held here as a non-bird too;
- **NO POWER stays NO POWER** where the stage could not decide.
- **the Find benchmark's rule** (`tools/find_bench.py`, method section 78), on a drawn object: a row on it, a row off it,
  the shortlist, the output on nothing (both ways: all of it, and less what is on a listed mover), and the held-out
  third refused without its second flag; the list of judged rows (`tools/find_bench_movers.tsv`, method section 83)
  holds development clips only;
- **Find's list made again** (`tools/find_replay.py`, method section 83): Find run on a drawn clip and kept, its list
  made again from what was kept is the list Find gave, every field of every row to the bit, and a change to the order
  gives another;
- **the standing test of known answers** (`tools/known_answers.py`, method sections 97-98), on a drawn kit: two cameras
  on the ground, a drifter and a flier run through `drift --rays` by the runner's own command line, made-up outputs of
  `flicker` and `run` for another object, and the scorecard's counts, bounds and guard of the score part; its measure G
  (`rank`) on drawn batch objects against drawn classes, by the real `rank` command and the runner's own matching. The
  real sample is private (the Galileo Project's data) and is never read here;
- **the route in for sets of known objects** (`tools/known_set.py`, method section 123), on a drawn table: a table that
  is not whole refused, the seal's draw the same for the same seed with no group split, a held part refused without its
  flag and read once, the rule and the numbers scored on drawn reports, the one press's commands, and AARO's rule the
  `verdict` of record on every label.

Each is held, rule by rule, to the outcome the manifest records (its `<rule>_beats`, `_named`, `_hz`, `_train` columns,
written by `save_controls.py --record` from the saved curves): a change to the judging that moves any of them fails here,
and the manifest's diff, made again with `--record`, is the record of what moved.

Beside each control the exact bound its outcome gives (the biology survey's B28): one silent negative control bounds the
false-alarm rate only under 97.5 %, four under 60 % (Clopper-Pearson, 95 %). So the sample is a regression -- it holds the
stage to what it did -- and the rates come from the whole set: `controls/svanstrom_tracks.csv`, the table of all 432
labelled tracks (`tools/controls/run_set.py`, `summarise.py`), whose rates of record are held here (RECORD) with their exact
and by-clip intervals. Every sampled track's replay must also give its own row of that table.

It prints, too, which of test_golden's checks and which exercise answers are controls -- an answer from outside the tool
-- and which are regressions that follow the tool (B28), and the exotica list (the SETI survey's T9): one of everything the
harness should hold, what is in hand and what is missing.

    python3 tests/test_controls.py          # needs $MCDONALD_DATA (or data/mcdonald beside the repository)
    python3 tests/test_controls.py --only flyer1,pr23     # those saved controls alone, and the checks that need none

Without the saved curves it says SKIP for each and still checks what needs no data (the bounds, the lists).
"""
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools" / "controls"))
sys.path.insert(0, str(ROOT / "tools" / "sweep"))

import reference_data  # noqa: E402

FAIL, SKIP, PASS = [], [], []
RULES = ("stage", "paper")


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}")
    (PASS if cond else FAIL).append(label)
    return cond


ONLY = None          # `--only NAME,NAME`: the saved controls judged in this run (the rest skipped, and said); default all


def manifest(every=False):
    """The manifest's rows -- those `--only` names, unless `every`."""
    with open(reference_data.GOLDEN / "controls.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(l for l in f if not l.startswith("#")))
    return rows if every or ONLY is None else [r for r in rows if r["name"] in ONLY]


# The labelled set's rates of record: the whole-set run of 2026-11-07 (mcdonald 0.4.3 + session 18's tools, every one of
# the 432 tracks under both rules; tools/controls/run_set.py, summarise.py), k of n tracks. "bird" is the run of
# 2026-10-19's reading (the object's own beat at 2-25 Hz that comes back); "named" is what the report says today ("Beats
# like a bird": the same at BIRD_FLOOR of the brightness or more, the camera's shake not at the beat) -- at BIRD_FLOOR 0.07
# since the floor's merge (method section 43), the two tracks with a beat between 7 and 8 % measured again so that their
# shake was read. Held to the table in the reference-data folder: a regression on the table. The rate is the set's.
# Made again on 2026-11-13 from the saved curves (`summarise.py --rejudge`), after two changes to the judging: the revision
# of "a beat that comes back" (IR_BIRD_035's refusal became "no beat": birds answered 110 to 111 and 108 to 109), and the
# cadence read in blocks (IR_DRONE_059 and IR_DRONE_098 lose a 10-Hz call: non-birds called a bird 18 to 16 and 25 to 23,
# drones 3 to 1 and 7 to 5; non-birds named 3 to 2, drones 1 to 0, distant non-birds 1 to 0 under the stage's rule).
# And on 2026-11-17, the same way, after the track's own jitter was read (method section 69): IR_HELICOPTER_043's beat is its
# track's (non-birds called a bird 16 to 15 and 23 to 22, helicopters 8 to 7 and 7 to 6; non-birds named 2 to 1 and
# helicopters named 2 to 1 under either rule), and IR_DRONE_011, refused under the paper's rule (the encoder may make its
# beat), has no beat of its own (non-birds answered 287 to 288 there). No bird's row moves.
RECORD = {
    "stage": {
        "BIRD: bird": (31, 125), "BIRD: named": (30, 125), "non-bird: bird": (15, 307), "non-bird: named": (1, 307),
        "AIRPLANE: bird": (7, 82), "DRONE: bird": (1, 168), "HELICOPTER: bird": (7, 57), "AIRPLANE: named": (0, 82),
        "DRONE: named": (0, 168), "HELICOPTER: named": (1, 57), "BIRD DISTANT: named": (5, 57), "non-bird DISTANT: named": (0, 100),
        "BIRD: answered": (111, 125), "non-bird: answered": (288, 307),
    },
    "paper": {
        "BIRD: bird": (30, 125), "BIRD: named": (27, 125), "non-bird: bird": (22, 307), "non-bird: named": (1, 307),
        "AIRPLANE: bird": (11, 82), "DRONE: bird": (5, 168), "HELICOPTER: bird": (6, 57), "AIRPLANE: named": (0, 82),
        "DRONE: named": (0, 168), "HELICOPTER: named": (1, 57), "BIRD DISTANT: named": (6, 57), "non-bird DISTANT: named": (0, 100),
        "BIRD: answered": (109, 125), "non-bird: answered": (288, 307),
    },
}


def bound(k, n):
    """Clopper-Pearson's 95 % interval for k of n (summarise.cp)."""
    from summarise import cp
    return cp(k, n)


def test_bounds():
    """B28's arithmetic, which needs no data: four silent negative controls bound the rate only under 60 %; the labelled
    set's 11 of 286 non-bird clips called (2026-10-19) gives 1.9-6.8 %."""
    print("\nthe exact bound a control's outcome gives (B28)")
    lo, hi = bound(0, 4)
    check(lo == 0.0 and abs(hi - 0.6024) < 5e-4, "no false alarm in four negative controls bounds the rate only under 60 %",
          f"0 of 4: under {100 * hi:.1f} %")
    lo, hi = bound(0, 1)
    check(abs(hi - 0.975) < 1e-9, "one silent negative control bounds it under 97.5 %", f"{100 * hi:.1f} %")
    lo, hi = bound(11, 286)
    check(abs(lo - 0.0194) < 5e-4 and abs(hi - 0.0678) < 5e-4,
          "the labelled set's 11 of 286 non-bird clips called (2026-10-19) gives 1.9-6.8 %", f"{100 * lo:.2f}-{100 * hi:.2f} %")
    from summarise import upper
    check(abs(upper(0, 286) - 0.01042) < 5e-5 and upper(0, 300) > 0.0099,
          "none in 286 bounds a false-alarm rate only under 1.04 % (exact, one-sided 95 %): no count on about 300 tracks "
          "shows \"under 1 %\"", f"{100 * upper(0, 286):.2f} %")
    from summarise import kappa
    po, pe, k = kappa(list("aabbbbbbbb"), list("abbbbbbbbb"))
    check(abs(po - 0.9) < 1e-9 and abs(k - (0.9 - pe) / (1 - pe)) < 1e-9 and k < po,
          "agreement corrected for chance (Cohen's kappa) is lower than raw agreement on a rare call", f"raw {po:.2f}, kappa {k:.2f}")


EXPECT = {      # kind -> (what is held, a function of the outcome judged again)
    "bird": ("it keeps its own beat, at a wingbeat's rate (whether the report names a bird is the record's)",
             lambda o: o["beats"] is True and o["hz"] is not None and WINGBEAT[0] <= o["hz"] <= WINGBEAT[1]),
    "flock": ("every member beats, each its own", lambda o: o["beats"] is True and len(o["strong"]) >= 2),
    "non-bird": ("the report never says \"Beats like a bird\"", lambda o: not o["named"]),
    "strobe": ("its light flashes in a train", lambda o: o["train"]),
    "false alarm": ("a false alarm of the whole set, held as the record has it", lambda o: True),
    "no power": ("NO POWER: no beat decided", lambda o: o["beats"] is None),
    "miss": ("measured, and no bird named (a bird the test does not hear: gliding, most likely)",
             lambda o: o["beats"] is not None and not o["named"]),
}
WINGBEAT = (2.0, 25.0)      # report.WINGBEAT_HZ
WHAT = ("beats", "named", "hz", "amplitude", "train")      # the manifest's record of each, rule by rule (save_controls.RECORD)


def as_recorded(o):
    """An outcome in the manifest's words (save_controls.said)."""
    from save_controls import said
    return {k: said(o, k) for k in WHAT}


def agrees(o, r, rule):
    """The outcome judged again is the manifest's record: the call, the train, the beat's hertz to a thousandth."""
    got = as_recorded(o)
    if any(got[k] != r.get(f"{rule}_{k}", "") for k in ("beats", "named", "train")):
        return False
    a, b = got["hz"], r.get(f"{rule}_hz", "")
    return (a == "") == (b == "") and (a == "" or abs(float(a) - float(b)) < 1e-3)


_BOXES = {}


def boxes():
    """{clip_object: the label box's median width, px} from the labelled set's track index (empty without it)."""
    if not _BOXES:
        path = reference_data.root() / "svanstrom2021" / "tracks" / "index.tsv"
        if path.exists():
            with open(path, newline="", encoding="utf-8") as f:
                _BOXES.update({f"{r['clip']}_{r['object']}": float(r["w_med"]) for r in csv.DictReader(f, delimiter="\t")})
    return _BOXES


def where(r, saved):
    """The strata a control sits in (summarise.STRATA): its track's length, its size (the label's box where it has one, else
    twice the stage's extent, else a point), its contrast and its frame rate -- the controls at the easy end of the range
    (the Galileo flyers: 60 a second, long tracks) say little of the test's power on PURSUE's short, faint, 30-a-second
    tracks (spectrum bias)."""
    from summarise import offers, stratum
    name = saved["fields"]["tracks"][0]
    o = offers(saved, name)
    box = boxes().get(r.get("track") or "")
    size = box if box else (2 * o["extent_px"] if o["extent_px"] else None)
    said_size = (f"{size:.0f} px" + (" (its box)" if box else " (twice the stage's extent)")) if size else "a point (no extent read)"
    return (f"offers: {o['frames_measured']} frames ({stratum('frames', o['frames_measured'])}), {said_size} "
            f"({stratum('size', size) if size else 'under 14 px wide'}), contrast {o['contrast_gl']} grey levels "
            f"({stratum('contrast', o['contrast_gl'])}), {o['fps']:g} a second"
            + (f", the set's {r['distance'].lower()} bin" if r.get("distance") else "")
            + ("" if stratum("frame rate", o["fps"]) == "30 a second" else ": no stratum of the labelled set, so no rate of its own"))


_JUDGED = {}


def judged(name, saved, rule):
    """The control's outcome judged again from its saved curves under `rule` (once a run: two tests read it)."""
    from run_set import outcome, replay
    if (name, rule) not in _JUDGED:
        _JUDGED[name, rule] = outcome(replay(saved, rule).fields)
    return _JUDGED[name, rule]


def outcome_said(o):
    return (f"beats {o['beats']}, " + (f"{o['hz']:.2f} Hz {100 * o['amplitude']:.1f} %"
                                        + ("" if o.get("comes_back", True) else " in one stretch") + ", " if o.get("hz") else "")
            + f"named {o['named']}" + (", a train" if o["train"] else ""))


def test_saved_controls():
    """Each control judged again from its saved curves, under both rules: what its kind holds, and the outcome the
    manifest records (`save_controls.py --record`) -- the call, the train and the hertz to a thousandth."""
    print("\nthe controls, judged again from their saved curves (no video)")
    from run_set import read_gz
    folder = reference_data.controls() / "curves"
    kept = {"bird": [0, 0], "negative": [0, 0]}
    for r in manifest():
        path = folder / f"{r['name']}.json.gz"
        if not path.exists():
            print(f"  SKIP  {r['name']}: {path} is not on this computer")
            SKIP.append(r["name"])
            continue
        saved = read_gz(path)
        what, held = EXPECT[r["kind"]]
        for rule in RULES:
            o = judged(r["name"], saved, rule)
            ok, same = held(o), agrees(o, r, rule)
            check(ok and same, f"{r['name']} ({r['what']}), {rule}'s rule: {what}",
                  outcome_said(o) + ("" if same else "; the record: " + ", ".join(f"{k} {r.get(f'{rule}_{k}')}" for k in WHAT)))
            if rule == "stage" and r["outside"] == "yes":
                if r["kind"] in ("bird", "flock"):
                    kept["bird"][0] += bool(ok)
                    kept["bird"][1] += 1
                elif r["kind"] == "non-bird":
                    kept["negative"][0] += bool(o["named"])
                    kept["negative"][1] += 1
        print("        " + where(r, saved))
        if r["outside"] != "yes":
            print("        what it is, nobody outside the tool says: a regression, which bounds no rate")
        elif r["kind"] == "non-bird":
            print(f"        alone, a silent negative control bounds the false-alarm rate only under {100 * bound(0, 1)[1]:.1f} % (exact, 95 %)")
        elif r["kind"] in ("bird", "flock"):
            print(f"        alone, a bird kept bounds the share of birds the test hears only over {100 * bound(1, 1)[0]:.1f} % (exact, 95 %)")
        elif r["kind"] == "false alarm":
            print("        chosen because it is a false alarm: its rate is the whole set's (below)")
    k, n = kept["negative"]
    if n:
        print(f"\n  the sample's {n} negative controls whose label is the set's (or a filmed launch's), {k} named a bird: the "
              f"false-alarm rate under {100 * bound(k, n)[1]:.0f} % (exact, 95 %) -- a regression; the rate is the whole set's")
    k, n = kept["bird"]
    if n:
        print(f"  its {n} birds labelled from outside the tool, {k} kept: the bird test hears at least "
              f"{100 * bound(k, n)[0]:.0f} % of such (exact, 95 %) -- chosen because they beat, so no rate at all")


def test_sample_against_the_table():
    """Each sampled track of the labelled set gives, judged again, its own row of the whole-set table: the sample and the
    rates of record are one measurement."""
    print("\nthe labelled set's sample against the whole-set table")
    from run_set import read_gz
    table = reference_data.controls() / "svanstrom_tracks.csv"
    if not table.exists():
        print(f"  SKIP  {table} is not on this computer")
        SKIP.append("the whole-set table")
        return
    rows = {f"{r['clip']}_{r['object']}": r for r in csv.DictReader(open(table, newline="", encoding="utf-8"))}
    for r in manifest():
        if r["source"] != "svanstrom":
            continue
        path = reference_data.controls() / "curves" / f"{r['name']}.json.gz"
        if not path.exists():
            continue
        saved, t = read_gz(path), rows.get(r["track"])
        got = {rule: judged(r["name"], saved, rule) for rule in RULES}
        check(t is not None and all(str(int(got[rule]["named"])) == str(t[f"{rule}_named"]) for rule in RULES)
              and all((got[rule]["hz"] is None and t[f"{rule}_hz"] == "") or
                      (got[rule]["hz"] is not None and t[f"{rule}_hz"] != "" and abs(got[rule]["hz"] - float(t[f"{rule}_hz"])) < 1e-3)
                      for rule in RULES),
              f"{r['track']}: the table's row", "" if t is None else
              ", ".join(f"{rule} named {t[f'{rule}_named']} {t[f'{rule}_call']}" for rule in RULES))


def test_rates_of_record():
    """The labelled set's whole-set rates, from the table, against RECORD: each with its exact interval over tracks and
    its interval resampling clips (a clip's tracks are not independent, E10)."""
    print("\nthe rates of record: the labelled set's whole-set table (432 tracks)")
    from summarise import rates
    table = reference_data.controls() / "svanstrom_tracks.csv"
    if not table.exists():
        print(f"  SKIP  {table} is not on this computer")
        SKIP.append("the rates of record")
        return
    rows = list(csv.DictReader(open(table, newline="", encoding="utf-8")))
    R = rates(rows)
    check(R["tracks"] == R["of"] == 432, "every labelled track measured under both rules", f"{R['tracks']} of {R['of']}")
    for rule in RULES:
        for key, want in RECORD[rule].items():
            q = R[rule][key]
            check(want is not None and (q["k"], q["n"]) == tuple(want),
                  f"{rule}'s rule, {key}: {q['k']} of {q['n']} ({100 * q['k'] / q['n']:.1f} %)",
                  f"exact {100 * q['cp'][0]:.1f}-{100 * q['cp'][1]:.1f} %, by clip {100 * q['clips'][0]:.1f}-{100 * q['clips'][1]:.1f} %"
                  + ("" if want is None or (q["k"], q["n"]) == tuple(want) else f"; the record says {want[0]} of {want[1]}"))
        print(f"        among the tracks already called (bird or once), the beat's amplitude separates the birds' calls from the "
              f"false ones: AUC {R[rule]['amplitude AUC']:.2f} (over the calls only); over every track with an amplitude "
              f"{R[rule]['amplitude AUC, measured']:.2f}, and among those with no beat at all {R[rule]['amplitude AUC, no beat']:.2f}")
        print(f"        coverage, the share answered (not NO POWER), by class: " + ", ".join(
            f"{c.lower()}s {R[rule][f'{c}: answered']['k']} of {R[rule][f'{c}: answered']['n']}"
            for c in ("BIRD", "AIRPLANE", "DRONE", "HELICOPTER")))
        rr = R[rule]["refusal ratio"]
        if rr["lr"] is not None:
            print(f"        a refusal is {rr['lr']:.1f} times as likely on a bird as on anything else (by clip "
                  f"{rr['clips'][0]:.1f}-{rr['clips'][1]:.1f})" + (": the interval holds 1, so NO POWER is not shown to "
                  "carry class information" if rr["clips"][0] <= 1 <= rr["clips"][1] else ""))
        for key in ("non-bird: named", "AIRPLANE: named", "DRONE: named", "HELICOPTER: named"):
            q = R[rule][key]
            print(f"        false alarms, {key}: {q['k']} of {q['n']}, {100 * q['share']:.1f} %, under {100 * q['upper']:.1f} % "
                  "(exact, one-sided 95 %)")
        S = R[rule]["strata"]
        few = [k for k, q in S.items() if q["too_few"] and q["n"]]
        print(f"        by what a clip offers ({rule}'s rule; birds named, non-birds named):")
        for key, q in S.items():
            if not q["n"]:
                continue
            print(f"          {key}: {q['k']} of {q['n']}" + (" -- too few to state a rate" if q["too_few"] else
                                                                f", {100 * q['share']:.1f} % ({100 * q['cp'][0]:.1f}-{100 * q['cp'][1]:.1f})"))
        from summarise import STRATA, stratum
        for dim, (col, bins) in STRATA.items():
            n = sum(S[f"{dim}: {lab}: {who}"]["n"] for lab in [b[0] for b in bins] + ["not read"] for who in ("birds", "non-birds"))
            check(n == R["tracks"], f"{rule}'s rule: the strata of {dim} hold every track once", f"{n} of {R['tracks']}; "
                  f"{sum(1 for k in few if k.startswith(dim + ':'))} cells too few to state a rate")
    a = R["agreement"]
    print(f"        the two rules on one set of tracks (a bird call or not): raw agreement {100 * a['raw']:.1f} %, kappa "
          f"{a['kappa']:.2f}, positive agreement {100 * a['positive']:.1f} %")


# test_golden's checks (and --full's, and the exercise pages'): a control has its answer from outside the tool -- a label,
# a data bar, a laser, a header, a launch filmed, a documented hand measurement; a regression holds the tool to what it
# said before, and finds a change, not an error (the biology survey's B28 and X7). Every test_ function of test_golden.py
# is here (test_golden_classified holds it so).
GOLDEN_KINDS = {
    "test_pr113_two_clicks": ("control", "the Technical Note's two documented clicks and its hand-measured 142 px/frame"),
    "test_pr144_window": ("regression", "the tool's own numbers of 2026-09-19"),
    "test_pr144_full": ("regression", "the tool's published numbers (method section 4)"),
    "test_pr058_a_sea_streaked_along_its_motion_and_a_magenta_pointer": ("regression", "the tool's own readings of 2026-11-13 (GL4, GL5); "
                                                                         "the sea's rate agrees with two readings outside the tool (a hand "
                                                                         "correlation, the turbine towers), the pointer with two frames read by eye"),
    "test_pr43_streak_by_motion": ("regression", "the link's own frames since 0.4.0"),
    "test_pr43_speed_band": ("regression", "the band on the reference case's track"),
    "test_checklist_on_the_case_files": ("regression", "the checklist's answers on the case files the tool made"),
    "test_the_birds_bands_held_to_their_tracks": ("regression", "the bands on the birds' tracks"),
    "test_projective_held_to_the_jitter": ("regression", "the projective test against the measured jitter"),
    "test_flyer5_wingbeat": ("regression", "the paper's wingbeat, measured the paper's way; the flyer is known a bird by its beat"),
    "test_galileo_flyers_beat": ("regression", "the paper's wingbeats; known birds by the beat the gates were tuned on (X7)"),
    "test_pr135_flock": ("regression", "the paper's frequencies, measured with the tool"),
    "test_pr23_no_bird": ("regression", "the fix of 2026-10-09; what PR23's object is, nobody outside the tool says"),
    "test_wa9ony5_no_beat": ("control", "a balloon: its launch was filmed"),
    "test_wa9ony5_swing": ("control", "the payload's line, 'a little over one metre', from its maker"),
    "test_pr071_string": ("regression", "the line seen by eye; its object unidentified"),
    "test_pr055_nothing_tied": ("regression", "unidentified; the clouds seen by eye"),
    "test_pr004_companion_and_no_pendulum": ("regression", "the companion and the wander null as 0.5.2 reads them; AARO's "
                                             "'almost certainly a balloon' is from outside, the pendulum's absence is not"),
    "test_pr016_a_row_of_birds_is_not_symbology": ("control", "AARO resolved PR-016 as birds: nothing was laid over the "
                                                   "picture, so a flag from the layer-order test there is a false one"),
    "test_pr105_companion_is_not_followed_away": ("regression", "the point under the object where 0.5.2's stack puts it"),
    "test_no_pendulum_on_the_birds": ("regression", "birds known by the tool's own beat (X7), read by 0.5.2's follower"),
    "test_nothing_tied_leaves_nothing_in_the_record": ("regression", "the record's fields and words as 0.5.2 writes them"),
    "test_audio_cases": ("control", "aircraft of known type in known phases of flight (DVIDS)"),
    "test_flyover_cases": ("control", "known aircraft over a camera, and ADS-B for the approaches"),
    "test_channels_cases": ("regression", "the two-channel reading's development tracks as 432fc5d reads them; how each "
                                          "was made is AARO's word, but the rules were set on these tracks (Ac30)"),
    "test_pr051_zoom_with_no_blank": ("control", "the data bar's FVW and SLR, read by eye"),
    "test_pr051_scene_path_against_the_data_bar": ("control", "the data bar's target motion"),
    "test_pr051_released_track_against_the_scene": ("regression", "the released-track null on the tool's own scene path "
                                                    "and its words as they stand; the data bar puts the ground past "
                                                    "`layers`' search in this hold, so nothing here is a finding about it"),
    "test_puerto_rico_k_from_the_data_bar": ("control", "the display's positions and ground point"),
    "test_puerto_rico_lanterns_tau_against_their_range": ("control", "the range from the display"),
    "test_puerto_rico_lanterns_over_the_doubling": ("control", "the range from the display"),
    "test_yemen_line_of_sight_against_the_laser": ("control", "the laser's range"),
    "test_flir1_frame_rate": ("control", "the MPEG header's field rate"),
    "test_flir1_zoom_and_release": ("control", "the readout, read by eye"),
    "test_flir1_readout": ("control", "the readout's ticks, read by eye"),
    "test_flir1_events": ("control", "the stretches read by hand"),
    "test_flir1_fields": ("control", "the display's fields of view"),
    "test_flir1_glyphs": ("regression", "held at what it reads now (10 of 11)"),
    "test_flir1_versions": ("control", "the two files' own frames and headers"),
    "test_atflir_navy": ("control", "the readouts' ticks read by hand"),
    "test_svanstrom_helicopter_lights": ("control", "the set's helicopter labels; the lights seen by eye"),
    "test_held_pictures_known_cadences": ("control", "cadences known from the recordings"),
    "test_pr43_dash_fitted_whole": ("regression", "PR43's dash fitted whole (method 45), as the tool read it on 2026-11-07"),
    "test_aaro_blind": ("regression", "the one press's labels on AARO's cases as recorded on 2026-11-07; AARO's answers, from "
                        "outside, are scored beside them (method 46), not held"),
    "test_pr051_drift_from_the_aircrafts_own_track": ("regression", "the drift stage's own numbers on PR051's second leg; its "
                                                      "inputs are a data bar's, as an agent read them and no person has "
                                                      "checked, and nothing outside says whether the object drifted"),
    "test_exercises": ("regression", "each page's answer is what the tool said when the page was written (below)"),
}

EXERCISE_KINDS = {   # docs/exercises: what a page's answer is held to
    "01": ("regression", "PR44's beat, as the tool measures it: the bird is known by its beat"),
    "02": ("regression", "PR149's speed bound from the ship as a ruler: the ship's size is from outside, the answer the tool's"),
    "03": ("regression", "PR113 with a known field of view: the field is the Technical Note's, the answer the tool's"),
    "04": ("regression", "PR135's count, as the tool counts it"),
}


def test_golden_classified():
    """Every check of test_golden (and every exercise page) is called a control or a regression, so a new one is too."""
    print("\nwhich golden checks are controls, and which are regressions that follow the tool (B28)")
    names = re.findall(r"^def (test_\w+)\(", (HERE / "test_golden.py").read_text(encoding="utf-8"), re.M)
    missing = [n for n in names if n not in GOLDEN_KINDS]
    gone = [n for n in GOLDEN_KINDS if n not in names]
    check(not missing and not gone, "every test_golden check is called a control or a regression",
          f"not classified: {missing}" if missing else (f"no longer in test_golden: {gone}" if gone else f"{len(names)} checks"))
    pages = sorted(p.name[:2] for p in (ROOT / "docs" / "exercises").glob("[0-9][0-9]-*.md"))
    check(pages == sorted(EXERCISE_KINDS), "every exercise page is called a control or a regression", str(pages))
    c = [n for n, (k, _) in GOLDEN_KINDS.items() if k == "control"]
    print(f"        controls ({len(c)}): " + ", ".join(n[5:] for n in c))
    print(f"        regressions ({len(GOLDEN_KINDS) - len(c)}): " + ", ".join(n[5:] for n, (k, _) in GOLDEN_KINDS.items() if k != "control"))
    print("        the exercise pages: all four answers follow the tool -- they find a change, not an error")


# The exotica list (the SETI survey's T9, after Breakthrough Listen's Exotica catalog: one of every kind, run after every
# change; the aviation survey's flares, Av13): (kind, the controls of tests/golden/controls.csv that hold it -- none where it
# is missing --, and what holds it elsewhere or what is wanted).
EXOTICA = [
    ("a flapping bird, still camera, 60 fps", ("flyer1", "flyer2", "flyer3", "flyer4", "flyer5"), ""),
    ("a flock, members out of step", ("pr135_flock",), ""),
    ("a bird of the labelled set, distant (under 5 px), medium and close", ("sv_bird_distant", "sv_bird_medium", "sv_bird_close"), ""),
    ("a bird the test does not hear (gliding, most likely)", ("sv_bird_miss",), ""),
    ("a drone, distant and close", ("sv_drone_distant", "sv_drone_close"), ""),
    ("an airplane, distant and medium", ("sv_airplane_distant", "sv_airplane_medium"), ""),
    ("a helicopter, distant and close", ("sv_helicopter_distant", "sv_helicopter_close"), ""),
    ("an anti-collision strobe's train", ("v054", "v030"), ""),
    ("a propeller's line folded into the band", ("sv_airplane_064",), "a candidate, not a finding"),
    ("held pictures' own rhythm heard as a beat (one frame in three held: fps/3)", ("sv_drone_059",),
     "named a bird until 2026-11-13; a cadence in most of its blocks since, the band's top under the rhythm"),
    ("a track that hops over a body wider than the disc (put down to a background crossing behind it until 2026-11-17)", ("sv_helicopter_043",),
     "named a bird until the track's own jitter was read (method section 69)"),
    ("a helicopter's own modulation heard in the capped point disc, over the floor", ("sv_helicopter_024",), ""),
    ("a balloon whose payload swings", ("wa9ony5",), "and test_golden's swing"),
    ("an object lost against a hot roof", ("pr23",), ""),
    ("unidentified: a sphere among clouds, an object with a line below it", ("pr055", "pr071"), ""),
    ("a track the stage cannot decide (NO POWER)", ("sv_no_power",), ""),
    ("a codec's cadence, held pictures", (), "test_golden's held_pictures_known_cadences; no saved beat curve yet"),
    ("sky lanterns (flames), infrared, airborne", (), "test_golden's Puerto Rico lanterns (tau, range); no saved beat curve yet"),
    ("a helicopter hovering, its rotor's held beat", (), "test_drift's Santa Barbara UH-1H; no saved beat curve yet"),
    ("a balloon with its payload resolved, in the thermal infrared", (), "missing: a sounding-balloon launch filmed in the infrared"),
    ("a flare: illumination (minutes, under a canopy) and decoy (seconds, falling)", (), "missing: footage with a known flare"),
    ("an insect near the lens", (), "missing: a clip with the insect known (Galileo flyer 1's insect is a candidate)"),
    ("a gliding or soaring bird, known to glide", (), "missing: the labelled set's misses looked at by eye, or a known glider"),
    ("a drone with its light at night, and its own flash rate", (), "missing: footage taken for it"),
    ("a visible-band airplane at night, with ADS-B", (), "missing: aircraft near an airport, filmed for it"),
    ("an airborne helicopter and aircraft, from the flyers' cameras", (), "missing: expected from the Galileo cameras"),
    ("a wind farm's obstruction lights, in step", (), "missing: a clip that shows them"),
    ("a satellite or a star (autokinesis)", (), "missing: a known pass"),
    ("sea glint; a ship's lights", (), "missing: a clip with a known ship"),
    ("the sensor's own: fixed-pattern defects, overlay strokes", (), "missing: the codec's and the display's, saved as curves"),
]


def test_exotica():
    """The exotica list: every control it names is in the manifest, and every control of the manifest is on it."""
    print("\nthe exotica list (T9): one of everything the harness should hold")
    names = {r["name"] for r in manifest(every=True)}
    for kind, held, note in EXOTICA:
        status = "held" if held else ("elsewhere" if not note.startswith("missing") else "missing")
        print(f"        {status:<9} {kind}" + (f": {', '.join(held)}" if held else "") + (f" ({note.removeprefix('missing: ')})" if note else ""))
    listed = {n for _, held, _ in EXOTICA for n in held}
    check(listed <= names and names <= listed, "every control on the list is in the manifest, and every one in the manifest on it",
          f"not in the manifest: {sorted(listed - names)}; not on the list: {sorted(names - listed)}" if listed != names else
          f"{sum(bool(h) for _, h, _ in EXOTICA)} kinds held here, {sum(not h and not n.startswith('missing') for _, h, n in EXOTICA)} "
          f"elsewhere, {sum(n.startswith('missing') for _, h, n in EXOTICA)} missing")


def test_holdout_ledger():
    """B17: the ledger of looks beside the held-out third, its 2026-10-18 look entered; and the agreement stated as a
    difference with a by-video interval, on a table made for the test (the held-out third is not looked at here)."""
    print("\nthe held-out third: the ledger of looks, and agreement as a difference (B17)")
    from agreement import agreement
    from holdout import held_out
    rows = list(csv.DictReader((l for l in open(ROOT / "tools" / "sweep" / "looks.tsv", encoding="utf-8") if not l.startswith("#")),
                               delimiter="\t"))
    check(all(set(r) == {"date", "commit", "gates", "set", "who", "seen"} and all(v is not None for v in r.values()) for r in rows)
          and any(r["date"] == "2026-10-18" and r["commit"] == "ffa9f3f" for r in rows),
          "the ledger of looks: date, commit, gates, set, who, what was seen; the look of 2026-10-18 on ffa9f3f entered",
          f"{len(rows)} lines")
    held = sorted(held_out())
    open_ = [f"OPEN{k}" for k in range(40)]
    table = []
    for v in held + open_:          # made for the test: every video 20 objects, a fifth of the held-out ones' called
        for j in range(20):
            table.append(dict(id=v, beats=str(j < (4 if v in held[:21] else 1))))
    A = agreement(table, set(held))
    d = A["difference"]
    check(abs(A["held"]["share"] - 0.125) < 1e-9 and abs(A["tuning"]["share"] - 0.05) < 1e-9 and d["lo"] < 0.075 < d["hi"],
          "a difference held out minus tuning, with its interval resampling videos, holds the true difference",
          f"{100 * A['held']['share']:.1f} % against {100 * A['tuning']['share']:.1f} %, {100 * d['lo']:+.1f} to {100 * d['hi']:+.1f} points")


def test_find_bench():
    """The Find benchmark's rule (tools/find_bench.py, method section 78), on a drawn object and rows drawn on it and off
    it: on is 3 frames shared or more and more than 70 % of them in the box grown by 4 px; a point track is held within
    10 px; the place on the list, the shortlist the package's own; output on nothing counted per position, the frames
    of a short untracked object left out; and the held-out third refused without its second flag."""
    print("\nthe Find benchmark's rule (tools/find_bench.py), on a drawn object")
    from types import SimpleNamespace as Row
    sys.path.insert(0, str(ROOT / "tools"))
    import find_bench as fb
    # a box 10 x 6 px (half 5 x 3) moving 1 px a frame right, frames 1-20; a short untracked object on frames 30-35
    obj = dict(id="drawn_o0", distance="CLOSE", track={f: (100.0 + f, 50.0, 5.0, 3.0) for f in range(1, 21)}, w=10.0, h=6.0,
               bright_share="1.00", dark="0")
    clip = dict(set="infrared", clip="drawn", cls="BIRD", part="dev", frames=40, fps=30.0, objects=[obj], unscored=set(range(30, 36)))
    along = lambda dx, dy, frames: {f: (100.0 + f + dx, 50.0 + dy) for f in frames}
    timing = dict(wall=1.0, cpu=0.9, rss_mb=100.0, exit=0)
    edge = Row(rank=1, score=9.0, strength="fair", track=along(9.0, 7.0, range(1, 11)))          # 5 + 4 px and 3 + 4 px out
    check(fb.on(obj, edge) is not None, "a row on the grown box's edge (4 px beyond the label, each way) is on the object")
    out = Row(rank=1, score=9.0, strength="fair", track=along(9.01, 0.0, range(1, 11)))
    check(fb.on(obj, out) is None, "a row a hundredth of a pixel beyond it is not")
    seven = Row(rank=1, score=9.0, strength="fair", track={**along(0, 0, range(1, 8)), **along(0, 40, range(8, 11))})
    eight = Row(rank=1, score=9.0, strength="fair", track={**along(0, 0, range(1, 9)), **along(0, 40, range(9, 11))})
    check(fb.on(obj, seven) is None and fb.on(obj, eight) == list(range(1, 9)),
          "7 of 10 shared frames on the object is not more than 70 %; 8 of 10 is, and those 8 are its frames on it")
    two = Row(rank=1, score=9.0, strength="fair", track=along(0, 0, range(19, 31)))
    check(fb.on(obj, two) is None, "a row sharing only 2 frames with the track is not on it, whatever else it does")
    point = dict(obj, track={f: (100.0 + f, 50.0, None, None) for f in range(1, 21)})
    check(fb.on(point, Row(rank=1, score=1.0, strength="weak", track=along(6.0, 8.0, range(1, 6)))) is not None
          and fb.on(point, Row(rank=1, score=1.0, strength="weak", track=along(6.0, 8.01, range(1, 6)))) is None,
          "a point track (a Galileo flyer) is held within 10 px")

    # four rows: the first on nothing, the second weaker than a quarter of the best, the third and fourth on the object
    nothing = Row(rank=1, score=8.0, strength="fair", track={f: (10.0, 10.0) for f in range(1, 41)})
    dim = Row(rank=2, score=1.0, strength="weak", track={f: (200.0, 200.0) for f in range(1, 4)})
    onit = Row(rank=3, score=1.5, strength="weak", track=along(0.5, -0.5, range(1, 21)))
    late = Row(rank=4, score=1.2, strength="weak", track=along(0, 0, range(1, 21)))
    objs, c = fb.score_clip(clip, [nothing, dim, onit, late], timing)
    o = objs[0]
    check(o["place"] == "shortlist" and o["first_rank"] == 3 and o["top"] == 0 and o["in_shortlist"] == 1 and o["shortlist"] == 3,
          "an object on the third row of a list whose first three are shown is in the shortlist, not first",
          f"{o['place']}, rank {o['first_rank']}, shortlist {o['shortlist']}")
    check(o["top_is"] == "nothing" and o["first_score"] == 1.5 and o["top_score"] == 8.0 and o["cover"] == 1.0,
          "and the first row is said to be on nothing, both scores kept, the object's 20 frames covered")
    check(c["top_off_marks"] == 34 and c["top_off_per_frame"] == 1.0,
          "the first row's positions on nothing are counted, the 6 frames of the short untracked object left out",
          f"{c['top_off_marks']} positions, {c['top_off_per_frame']} a frame")
    check(c["short_off_marks"] == 34 + 3 and c["rows_off"] == 2 and c["short_rows_off"] == 2,
          "the shortlist's positions on nothing add the second row's 3; two rows of the shortlist are on nothing")
    far = lambda rank, score: Row(rank=rank, score=score, strength="fair", track={f: (10.0, 10.0) for f in range(1, 41)})
    objs, c = fb.score_clip(clip, [far(1, 8.0), far(2, 7.0), far(3, 6.0), late], timing)
    check(objs[0]["place"] == "below" and objs[0]["shortlist"] == 3, "on the fourth row, under a quarter of the best: below the shortlist")
    objs, c = fb.score_clip(clip, [Row(rank=1, score=2.0, strength="weak", track=along(0, 0, range(1, 21)))], timing)
    check(objs[0]["place"] == "top" and objs[0]["top_err_px"] == 0.0 and c["top_off_marks"] == 0 and c["top_is"] == "drawn_o0",
          "a first row on the object: first, no position on nothing")
    objs, c = fb.score_clip(clip, [Row(rank=1, score=2.0, strength="weak", track=along(30, 0, range(5, 15)))], timing)
    check(objs[0]["place"] == "none" and objs[0]["near_rank"] == 1 and objs[0]["near_px"] == 30.0 and objs[0]["rows_in_time"] == 1,
          "on no row: how near the nearest row came is said", f"{objs[0]['near_px']} px")
    try:
        fb.guard("holdout", False)
        refused = False
    except SystemExit:
        refused = True
    check(refused and fb.guard("dev", False) is None and fb.guard("holdout", True) is None,
          "the held-out third is refused without --holdout-once-at-release; the dev part needs nothing")

    # a listed mover (a real moving thing the labels leave out, judged by looking: tools/find_movers.py) where the first
    # row is: output on nothing is said both ways, and a first row on it is counted apart from one on nothing
    judged = dict(set="infrared", clip="drawn", cls="BIRD", judged_on="drawn", rank=1, first=1, last=40, seen_in=36, size_px=4.0,
                  verdict="mover", what="a drawn second bird", labelled=0, by="test", date="2026-11-18",
                  track={f: (10.0, 10.0) for f in range(1, 41) if f not in (10, 20, 30)})     # 10, 20, 30 not seen: filled in
    mover = fb.as_object(judged, "drawn_m0")
    check(sorted(mover["track"]) == list(range(1, 41)) and mover["track"][20] == (10.0, 10.0, 3.0, 3.0),
          "a judged row held as an object: its gaps filled along a line, a box of at least 3 px either side")
    listed = dict(clip, movers=[mover])
    objs, c = fb.score_clip(listed, [nothing, dim, onit, late], timing)
    check(c["top_is"] == "nothing" and c["top_mover"] == "drawn_m0" and objs[0]["top_is_mover"] == "drawn_m0"
          and c["top_off_marks"] == 34 and c["top_mover_marks"] == 34 and c["top_off_less_movers_per_frame"] == 0.0,
          "a first row on a listed mover is still on no labelled object, and its 34 positions are on the mover",
          f"{c['top_off_marks']} on nothing, {c['top_mover_marks']} of them on the mover")
    check(c["short_off_marks"] == 37 and c["short_mover_marks"] == 34 and c["rows_off"] == 2 and c["rows_on_movers"] == 1
          and c["short_rows_on_movers"] == 1,
          "the shortlist's second row, elsewhere, stays output on nothing: 3 positions, one row")
    beside = Row(rank=1, score=8.0, strength="fair", track={f: (17.01, 10.0) for f in range(1, 41)})
    edge = Row(rank=1, score=8.0, strength="fair", track={f: (17.0, 10.0) for f in range(1, 41)})
    _, cb = fb.score_clip(listed, [beside], timing)
    _, ce = fb.score_clip(listed, [edge], timing)
    check(cb["top_mover"] == "" and cb["top_mover_marks"] == 0 and ce["top_mover"] == "drawn_m0" and ce["top_mover_marks"] == 34,
          "on the mover's box grown by 4 px (3 + 4 px off) a row is on it; a hundredth of a pixel further it is not")
    _, c0 = fb.score_clip(clip, [nothing, dim, onit, late], timing)
    check(c0["top_mover"] == "" and c0["top_mover_marks"] == 0 and c0["top_off_marks"] == 34,
          "with no list, all output on no labelled object is output on nothing, as before")


def test_find_movers_list():
    """The judged rows of tools/find_bench_movers.tsv (tools/find_movers.py, method section 83): development clips only,
    each with a verdict of the rule, who judged it, and a track the benchmark can hold."""
    print("\nthe judged rows of Find's list on no labelled object (tools/find_bench_movers.tsv)")
    sys.path.insert(0, str(ROOT / "tools"))
    import find_bench as fb
    if not fb.MOVERS.exists():
        check(False, "tools/find_bench_movers.tsv is there")
        return
    rows = fb.judged()
    parts = fb.split()
    off = [f"{r['set']} {r['clip']}" for r in rows if parts.get((r["set"], r["clip"])) != "dev"]
    check(rows and not off, "every judged row is of a development clip: none of the held-out third was looked at",
          f"{len(rows)} rows, {len({r['clip'] for r in rows})} clips" + (f"; NOT dev: {', '.join(off[:5])}" if off else ""))
    bad = [f"{r['clip']} {r['rank']}" for r in rows
           if r["verdict"] not in ("mover", "scenery", "cant_tell") or r["set"] not in fb.COMPLETE or r["labelled"] not in (0, 1)
           or not r["by"].strip() or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["date"]) or len(r["track"]) != r["seen_in"]
           or min(r["track"]) != r["first"] or max(r["track"]) != r["last"] or (r["verdict"] == "mover" and not r["what"].strip())]
    check(not bad, "each has a verdict of the rule (mover, scenery, cant_tell), who judged it and when, its track whole, and a "
                   "mover says what it is", ", ".join(bad[:5]))
    m = fb.movers()
    check(sum(len(v) for v in m.values()) == sum(r["verdict"] == "mover" for r in rows),
          "the movers are what the benchmark holds besides the labels", f"{sum(len(v) for v in m.values())} movers")


class _Movers:
    """A drawn clip for Find: two bright spots crossing a textured, noisy scene in straight lines, one slower and fainter,
    and one that stands still. What `propose.find` asks of a clip: n0, n1, W, H, fps, grey(n), rgb(n)."""
    W, H, n0, n1, fps = 192, 144, 1, 48, 30.0

    def __init__(self):
        import numpy as np
        from scipy import ndimage
        rng = np.random.default_rng(83)
        self._scene = ndimage.gaussian_filter(rng.normal(0, 1, (self.H, self.W)), 3.0) * 40 + 90
        self._noise = rng.normal(0, 2.0, (self.n1 + 1, self.H, self.W)).astype(np.float32)
        self._yx = np.mgrid[0:self.H, 0:self.W]

    def spots(self, n):
        return [(40 + 2.0 * n, 50 + 0.5 * n, 60.0), (150 - 1.5 * n, 100 - 0.4 * n, 35.0), (100.0, 45.0, 50.0)]

    def grey(self, n):
        import numpy as np
        yy, xx = self._yx
        g = self._scene + self._noise[n]
        for x, y, c in self.spots(n):
            g = g + c * np.exp(-0.5 * ((xx - x) ** 2 + (yy - y) ** 2) / 1.5 ** 2)
        return g.astype(np.float32)

    def rgb(self, n):
        import numpy as np
        return np.repeat(self.grey(n)[..., None], 3, axis=2)


def test_find_replay():
    """Find's list made again from what it was made of (tools/find_replay.py, method section 83), on a drawn clip: the
    capture keeps every raw chain with its peaks asked what their frame says of them, and the list made again is the
    list Find gave, every field of every row to the bit, written as look's JSON and read by the benchmark; a change to
    the order gives another list, and the check says so."""
    print("\nFind's list made again from a capture (tools/find_replay.py), on a drawn clip")
    import gzip
    import json
    import pickle
    import tempfile
    sys.path.insert(0, str(ROOT / "tools"))
    import find_bench as fb
    import find_replay as fr
    from mcdonald import propose
    clip = _Movers()
    k = fr.capture(clip, procs=0, video="drawn.mkv")
    rows = k["rows"]
    check(len(rows) >= 2 and any(abs(r["velocity"][0] - 2.0) < 0.1 for r in rows) and any(abs(r["velocity"][0] + 1.5) < 0.1 for r in rows),
          "Find lists both drawn movers", f"{len(rows)} rows")
    asked = [p for _, pts in k["chains"] for p in pts]
    check(len(k["chains"]) >= len(rows) and asked and all(p[5] is not None and p[8] is not None for p in asked),
          "the capture keeps every raw chain, each peak asked what its frame says of it (none left unasked)",
          f"{len(k['chains'])} chains, {len(asked)} peaks")
    props, unknown = fr.remake(k)
    check(fr.same_rows([dict(vars(p)) for p in props], rows) and unknown == 0,
          "the list made again is Find's, every field of every row to the bit, its points borrowed from the capture",
          f"{len(props)} rows")
    k2 = fr.capture(clip, procs=2, video="drawn.mkv")
    check(fr.same_rows(k2["rows"], rows) and fr.same_rows([dict(vars(p)) for p in fr.remake(k2)[0]], rows),
          "with a pool of two the capture and the list made again are the same, to the bit")
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "drawn.pkl.gz"
        with gzip.open(path, "wb") as f:
            pickle.dump(dict(k, set="infrared", clip="drawn", wall_s=1.0, cpu_main_s=1.0, cpu_s=2.0, cpu_how="cgroup", peak_mb=100.0), f)
        got = fr.replay_one((str(path), td, True, None))
        d = json.loads((Path(td) / "find" / "drawn.json").read_text())
        back = fb.read_find(Path(td) / "find" / "drawn.json")
        check(got[4] is False and [r.track for r in back] == [{n: (round(x, 1), round(y, 1)) for n, (x, y) in sorted(r["track"].items())} for r in rows]
              and d["results"]["proposals"][0]["to_accept"].startswith("mcdonald mark drawn.mkv --no-window --link --set object@"),
              "written from a file as look's JSON, with what to type to take a row, and read back by the benchmark")
        t = fb.read_time(Path(td) / "find" / "drawn.json.time")
        check(t["cpu"] == 2.0 and t["cpu_how"] == "cgroup" and t["peak_mb"] == 100.0, "beside it the capture's Find time")
    describe0 = propose.describe

    def brighter(joined, found, vbg, still=None, slow=None):   # a change to the order: the slower spot made to stand out
        out = describe0(joined, found, vbg, still, slow)
        for p in out:
            if p.velocity[0] < 0:
                p.stands_out *= 4
        return out
    propose.describe = brighter
    try:
        changed, _ = fr.remake(k)
    finally:
        propose.describe = describe0
    check(not fr.same_rows([dict(vars(p)) for p in changed], rows), "a change to the order gives another list, and the check says so",
          f"first row's velocity {rows[0]['velocity'][0]:+.1f} -> {changed[0].velocity[0]:+.1f} px a frame" if changed else "no rows")


def _drawn_rays(path, v, sites, h=3600.0, at=(6000.0, 5000.0), seconds=60.0, every=1.0, epoch=1779917405.0, seed=3):
    """A drawn object on a straight path seen by cameras standing at `sites` (east, north, alt; m about 36.1 N 115.1 W),
    written as tools/known_answers.py's rays file (unix time, camera, azimuth, elevation, place)."""
    import math
    import numpy as np
    from mcdonald import drift
    rng = np.random.default_rng(seed)
    plane = drift.Plane(36.1, -115.1)
    lines = ["# a drawn object", "t_unix_s,camera,az_deg,el_deg,lat,lon,alt_m"]
    for t in np.arange(0.0, seconds + 1e-9, every):
        ola, olo = plane.latlon(at[0] + v[0] * (t - seconds / 2), at[1] + v[1] * (t - seconds / 2))
        X = drift.ecef(float(ola), float(olo), h)
        for i, (e, n, alt) in enumerate(sites):
            la, lo = plane.latlon(e, n)
            d = drift.enu_rows(float(la), float(lo)) @ (X - drift.ecef(float(la), float(lo), alt))
            el = math.degrees(math.atan2(d[2], math.hypot(d[0], d[1])))
            az = (math.degrees(math.atan2(d[0], d[1])) + rng.normal(0, 0.03)) % 360
            lines.append(f"{epoch + t:.6f},site{i}-cam-1,{az:.7f},{el + rng.normal(0, 0.03):.7f},{float(la):.8f},{float(lo):.8f},{alt:.3f}")
    Path(path).write_text("\n".join(lines) + "\n")


def test_known_answers():
    """The standing test of known answers (tools/known_answers.py, method sections 97-98), on a drawn kit: a drifter, a
    flier and an unknown seen by two cameras on the ground run through `mcdonald drift --rays` by the runner itself (the
    real command line), and made-up outputs of `flicker` and `run` for a fourth object; the scorecard counts each kind's
    answers as they are, one camera is "cannot say", the score part is refused without --release, and the comparison of
    a run with itself finds nothing."""
    print("\nthe standing test of known answers (tools/known_answers.py), on a drawn kit")
    import io
    import json
    import math
    import tempfile
    from contextlib import redirect_stdout
    sys.path.insert(0, str(ROOT / "tools"))
    import known_answers as ka
    sites = [(0.0, 0.0, 600.0), (9000.0, 2500.0, 650.0)]
    w = (8.0, 3.0)                                        # the wind at 3.6 km, m/s east and north
    with tempfile.TemporaryDirectory() as td:
        kit, run = Path(td) / "kit", Path(td) / "run"
        (kit / "rays").mkdir(parents=True)
        _drawn_rays(kit / "rays" / "drifter.csv", w, sites)
        _drawn_rays(kit / "rays" / "flier.csv", (60.0, -20.0), sites, seed=4)
        _drawn_rays(kit / "rays" / "unknown.csv", w, sites, seed=5)
        kn = math.hypot(*w) / 0.514444
        frm = (math.degrees(math.atan2(w[0], w[1])) + 180) % 360
        hours = ["2026-05-27T20:00", "2026-05-27T21:00", "2026-05-27T22:00"]
        (kit / "winds.json").write_text(json.dumps({"elevation": 600.0, "hourly": {
            "time": hours, "wind_speed_700hPa": [kn] * 3, "wind_direction_700hPa": [frm] * 3, "geopotential_height_700hPa": [3100.0] * 3,
            "wind_speed_600hPa": [kn] * 3, "wind_direction_600hPa": [frm] * 3, "geopotential_height_600hPa": [4300.0] * 3}}))
        (kit / "kit.json").write_text(json.dumps(dict(winds=["winds.json"], ground_m=600.0, pointing_err="0.3,0.1")))
        head = "id\tgroup\tkind\tpart\tsession\th_true_m\tvE_m_s\tvN_m_s\tvU_m_s\tspeed_true_m_s\n"
        rows = [("drifter", "clouds", "drifter", "set", 3600, w[0], w[1]), ("flier", "aircraft", "flier", "set", 3600, 60.0, -20.0),
                ("unknown", "low", "unknown", "set", 3600, w[0], w[1]), ("clipped", "aircraft", "flier", "set", 3600, 60.0, -20.0),
                ("held", "clouds", "drifter", "score", 3600, w[0], w[1])]
        (kit / "objects.tsv").write_text(head + "".join(f"{i}\t{g}\t{k}\t{p}\t2026-05-27\t{h}\t{e}\t{n}\t0\t1\n" for i, g, k, p, h, e, n in rows))
        (kit / "clips.tsv").write_text("id\tclip\tvideo\ttrack\tframes\tfov_deg\trange_m\trange_steady\tvperp_true_m_s\tsize_true_m\n"
                                       "clipped\tcam-1_0.mp4\tclips/a.mp4\ttracks/a.csv\t600\t48.0\t8000\t1\t100.0\t36.0\n"
                                       "clipped\tcam-2_0.mp4\tclips/b.mp4\ttracks/b.csv\t600\t48.0\t8000\t0\t50.0\t30.0\n"
                                       "clipped\tcam-8_0.mp4\tclips/c.mp4\ttracks/c.csv\t600\t\t\t\t\t\n")
        K = ka.kit(kit)
        check(sorted(K[1]) == ["clipped", "drifter", "flier", "held", "unknown"] and [c["clip"] for c in K[2]["clipped"]] ==
              ["cam-1_0.mp4", "cam-2_0.mp4", "cam-8_0.mp4"], "the kit is read: five objects, one object's three clips in order")
        cam, text = ka.one_camera((kit / "rays" / "drifter.csv").read_text())
        body = [ln for ln in text.splitlines() if not ln.startswith("#")]
        check(cam == "site0-cam-1" and len(body) == 62 and all(",site0-cam-1," in ln for ln in body[1:]),
              "one camera alone: the camera that read most (ties: the first by name), all of its readings and no other's")
        try:
            ka.main([str(kit), str(run), "--score", "--part", "score"])
            refused = False
        except SystemExit as ex:
            refused = "score part" in str(ex)
        check(refused, "the score part is refused without --release")
        try:
            with redirect_stdout(io.StringIO()):
                ka.main([str(kit), str(run), "--check", "--part", "score", "--only", "held"])
            one = True
        except SystemExit:
            one = False
        check(one, "one object of the score part may be checked, to see the runner work on it (no outcome is read)")
        # the runner's own command line, on three objects: drift from both cameras and from one
        with redirect_stdout(io.StringIO()):
            ka.main([str(kit), str(run), "--run", "--steps", "drift,one", "--only", "drifter", "flier", "unknown", "--parallel", "3",
                     "--cpus", "1", "--src", str(ROOT / "src"), "--work", td])
        # made-up outputs of flicker and run for the fourth: a beat on one clip of three, a speed 4 % high on one clip
        # (range steady) and 30 % low on the other, a size 1.29 times the aircraft's, the other clip's size the default
        b = run / "obj" / "clipped"
        for s, beats in (("cam-1_0", True), ("cam-2_0", False), ("cam-8_0", False)):
            (b / "flicker" / s).mkdir(parents=True)
            (b / "flicker" / s / "flicker.json").write_text(json.dumps(dict(results=dict(beats=beats), no_power=[])))
            (b / "flicker" / s / "flicker.rc").write_text("0 1.0 1.0\n")
        for s, speed, size, how in (("cam-1_0", 104.0, 1.29 * 36.0, "measured: its length"), ("cam-2_0", 35.0, None, "default")):
            (b / "run" / s / "case").mkdir(parents=True)
            (b / "run" / s / "case" / f"{s}_case.json").write_text(json.dumps(dict(stages=dict(kinematics=dict(fields=dict(lower_bound_m_per_s=speed))))))
            (b / "run" / s / "size.json").write_text(json.dumps(dict(size_m=size, how=how)))
            (b / "run" / s / "run.rc").write_text("0 1.0 1.0\n")
        with redirect_stdout(io.StringIO()):
            md, sc = ka.score(K, run, ka.chosen(K[1], "set"))
        got = {(r["measure"], r["who"], r["what"]): (r["k"], r["n"], r["value"]) for r in sc}
        d, f = ka.read_object(run, "drifter", K[2]), ka.read_object(run, "flier", K[2])
        check(d["verdict"] == "drifting" and d["tests"]["T1"] == "passes" and d["tests"]["T2"] == "passes",
              "the runner's drift: the drawn drifter, two cameras 9 km apart, passes T1 and T2 and is called drifting",
              f"{d['verdict']}, T2 {d['tests']['T2']}")
        check(f["verdict"] == "not drifting" and f["tests"]["T2"] == "fails", "the drawn flier at 63 m/s fails T2: not drifting",
              f"{f['verdict']}, T2 {f['tests']['T2']}")
        check(d["one"] == "cannot say" and f["one"] == "cannot say" and d["one_gate"] is False,
              "one camera alone, standing still: the path gate refuses it and drift cannot say")
        dh, dv = ka.geometry(K[1]["drifter"], d)
        check(dh is not None and dh < 0.02 and dv is not None and dv < 1.0, "the fitted height and velocity against the truth given",
              f"height off by {100 * dh:.2f} %, velocity by {dv:.2f} m/s" if dh is not None and dv is not None else "none")
        check(got[("A key", "flier", "drifting said (false alarm)")][:2] == (0, 2) and got[("A key", "drifter", "drifting said")][:2] == (1, 1)
              and got[("A drift", "low", "verdict drifting")][:2] == (1, 1) and ("A key", "unknown", "drifting said") not in got,
              "the scorecard counts the fliers' and the drifter's verdicts; the unknown is shown and never scored",
              str(got[("A key", "flier", "drifting said (false alarm)")]))
        check(got[("A drift", "aircraft", "verdict no run")][:2] == (1, 2), "an object with no rays has no verdict, and is counted as such")
        check(got[("B one camera", "flier+drifter", "not cannot say")][:2] == (0, 2) and not (run / "obj" / "unknown" / "one").exists(),
              "one camera: nothing but cannot say, of the two fliers and drifters run; the unknown is not asked")
        check(got[("C beat", "aircraft", "beat called (false alarm)")][:2] == (1, 3) and
              got[("C beat", "aircraft", "objects with a beat on any clip")][:2] == (1, 1),
              "the beat: one clip of three called, so the object has a beat on a clip")
        check(got[("D two cameras", "flier+drifter", "beat on the longest track's camera")][:2] == (1, 1),
              "two cameras at once: the first clip (the longest track) is the one-camera answer")
        check(got[("E speed", "fliers", "clips with a speed")][:2] == (2, 2) and got[("E speed", "fliers", "within 5 %")][:2] == (1, 2)
              and got[("E speed", "fliers", "within 20 %")][:2] == (1, 2) and got[("E speed", "fliers", "range steady: ratio median")][2] == 1.04
              and abs(got[("E speed", "fliers", "ratio median")][2] - 0.87) < 1e-9
              and got[("E speed", "fliers", "above the truth by more than 5 %")][:2] == (0, 2),
              "the speed: 1.04 and 0.70 of the truth, one within 5 %, the steady range's alone 1.04, the fisheye clip left out")
        check(got[("F size", "fliers", "a size printed")][:2] == (1, 2) and abs(got[("F size", "fliers", "ratio median")][2] - 1.29) < 1e-9
              and got[("F size", "fliers", "within a factor of 1.5")][:2] == (1, 1),
              "the size: one clip of two with a size printed (the other the default spot), 1.29 times the aircraft's")
        lo, hi = ka.exact(0, 70)
        check(lo == 0.0 and abs(hi - 0.0513) < 5e-4, "none of 70: under 5.1 % at 95 % (exact)", f"{100 * hi:.2f} %")
        with redirect_stdout(io.StringIO()):
            moved = ka.compare(K, run, run, ka.chosen(K[1], "set"))
        check(moved == 0, "a run compared with itself: nothing moved")
        dealt = [ka.deal(["a", "b", "c", "d"], {"a": [dict(frames="9000")]}, k, 2) for k in range(2)]
        check(dealt == [["a"], ["b", "c", "d"]], "objects dealt to tasks costliest first", str(dealt))


def _drawn_class_axes(rng, mid, size, contrast, fps):
    """A drawn object's axes for `rank` (rank.AXES): the scored ones about `mid`, its quality given."""
    import math
    from mcdonald import rank
    ax = dict.fromkeys(rank.AXIS)
    for k, v in mid.items():
        ax[k] = float(v * math.exp(rng.normal(0, 0.3))) if rank.AXIS[k][4] == "log" else float(v + rng.normal(0, 0.1))
    ax.update(size_px=size, contrast=contrast, fps=fps, frames=300.0, held=0.0)
    return ax


def _drawn_batch_record(folder, unit, k, ax, track, **kw):
    """A batch record as `rank.extract` leaves it, whose axes are `ax`, with its case and followed track on disk (what
    `rank.match` reads)."""
    d = Path(folder) / unit / f"object-{k}"
    d.mkdir(parents=True)
    (d / f"{unit}_case.json").write_text("{}")
    (d / f"{unit}_autotrack.csv").write_text("frame,x,y\n" + "".join(f"{n},{x},{y}\n" for n, (x, y) in track.items()))
    row = dict(id=unit, unit=unit, folder=unit, file=f"{unit}.mp4", object=k, object_state="measured", release="", fps=str(ax["fps"]),
               followed_frames=len(track), size_px=ax["size_px"], same_as=None, several="no", label="", grade="Low",
               rate_is="against the background", rate_px_per_s=ax["rate_scene_w"] * ax["size_px"], checklist=dict(camera="No"))
    r = dict(row=row, case=str(d / f"{unit}_case.json"), folder=str(d), video=f"{unit}.mp4", no_power={}, clip=dict(fps=ax["fps"]),
             integrity={"cadence": "PASS"}, verify=dict(frames=len(track), detected=len(track), weak=0, contrast=ax["contrast"]),
             layers=dict(all=dict(median=ax["rate_scene_w"] * ax["size_px"], p16=ax["rate_scene_w"] * ax["size_px"] * 0.8,
                                  p84=ax["rate_scene_w"] * ax["size_px"] * 1.2)),
             kinematics=dict(v=30.0, width=ax["size_px"], sagitta=1.0, length=100.0, resid_frac=0.05),
             camera=dict(size_ratio=1.0), groups=dict(several=False), track=dict(n=len(track), fixed_share=0.0),
             flicker=dict(extent=ax["size_px"], held=0.0, amp=ax["beat_amp"], hz=None, stands=1.0, cont_p=0.5, blend=False),
             curves=dict(light_var=ax["light_var"], light_over_bg=ax["light_over_bg"], light_fast=0.01))
    r.update(kw)
    return r


def test_known_answers_rank():
    """Measure G of the standing test (tools/known_answers.py, method section 98): `rank` held against drawn classes at 30
    frames a second, on drawn batch objects of three known objects (an aircraft seen by two cameras at 60 frames a second,
    an aircraft at 30 drawn far from every class, a cloud at 30 drawn like the birds), each clip's known object matched
    on its boxes by the runner's own snippet, the real `rank` command between; the scorecard counts what `rank` says,
    NO POWER with its reason, and the frame rate let go apart."""
    print("\nthe standing test's measure G: rank on the known objects (tools/known_answers.py), drawn")
    import io
    import json
    import os
    import subprocess
    import tempfile
    from contextlib import redirect_stdout
    import numpy as np
    sys.path.insert(0, str(ROOT / "tools"))
    import known_answers as ka
    from mcdonald import rank
    rng = np.random.default_rng(20261120)
    mids = {"airplane": dict(beat_amp=0.02, light_var=0.05, light_over_bg=2.0, rate_scene_w=5.0),
            "bird": dict(beat_amp=0.10, light_var=0.30, light_over_bg=8.0, rate_scene_w=20.0)}
    ctl = [dict(source="drawn", **{"class": c}, scored=True, video=f"{c}-v{i // 3}", key=f"{c}#{i}", truth="", on=0, shared=0,
                defect="", axes=_drawn_class_axes(rng, m, float(rng.uniform(3, 9)), (40.0, 160.0)[i % 2], 30.0))
           for c, m in mids.items() for i in range(80)]
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        rank.write_controls(td / "ctl.tsv", ctl)
        kit, run = td / "kit", td / "run"
        (kit / "clips").mkdir(parents=True)
        (kit / "kit.json").write_text(json.dumps(dict(winds=[], ground_m=600.0)))
        (kit / "objects.tsv").write_text("id\tgroup\tkind\tpart\tsession\n" + "".join(
            f"{i}\t{g}\t{k}\tset\t2026-05-2{n}\n" for n, (i, g, k) in enumerate((("seen", "air", "flier"), ("far", "air", "flier"),
                                                                                  ("cloud", "clouds", "drifter")))))
        (kit / "clips.tsv").write_text("id\tclip\tvideo\ttrack\tframes\n" + "".join(
            f"{i}\t{c}.mp4\tclips/{i}/{c}.mp4\ttracks/{c}.csv\t300\n"
            for i, c in (("seen", "cam-1_10"), ("seen", "cam-2_20"), ("far", "cam-3_30"), ("cloud", "cam-4_40"))))
        path = {n: (100.0 + n, 200.0) for n in range(1, 301)}
        beside = {n: (100.0 + n, 260.0) for n in range(1, 301)}
        for i, c in (("seen", "cam-1_10"), ("seen", "cam-2_20"), ("far", "cam-3_30"), ("cloud", "cam-4_40")):
            (kit / "clips" / i).mkdir(exist_ok=True)
            (kit / "clips" / i / f"{c}_track.csv").write_text("frame,x,y,w,h,conf\n" + "".join(
                f"{n},{x + 0.7},{y - 0.4},6.0,5.0,0.9\n" for n, (x, y) in path.items()))
        on_air = _drawn_class_axes(rng, mids["airplane"], 6.0, 40.0, 60.0)
        far_out = _drawn_class_axes(rng, mids["airplane"], 6.0, 40.0, 30.0)
        far_out.update(light_over_bg=900.0, beat_amp=0.9)
        recs = {"seen": [_drawn_batch_record(td / "b1", "cam-1_10", 1, on_air, path),
                         _drawn_batch_record(td / "b1", "cam-1_10", 2, _drawn_class_axes(rng, mids["bird"], 5.0, 40.0, 60.0), beside),
                         _drawn_batch_record(td / "b1", "cam-2_20", 1, _drawn_class_axes(rng, mids["airplane"], 6.0, 40.0, 60.0), path,
                                             integrity={"cadence": "PASS", "transient": "FLAG"})],
                "far": [_drawn_batch_record(td / "b2", "cam-3_30", 1, far_out, path)],
                "cloud": [_drawn_batch_record(td / "b3", "cam-4_40", 1, _drawn_class_axes(rng, mids["bird"], 6.0, 40.0, 30.0), path)]}
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), MCDONALD_GPU="none")
        steps = []
        for oid, rs in recs.items():
            g = run / "obj" / oid / "g"
            (g / "rank").mkdir(parents=True)
            rank.write_json(g / "rank" / "rank_records.json.gz", dict(head={}, records=rs))
            with redirect_stdout(io.StringIO()):
                rc = rank.main(["--records", str(g / "rank" / "rank_records.json.gz"), "--controls", str(td / "ctl.tsv"),
                                "--out", str(g / "rank")])
            truths = [dict(clip=Path(c["video"]).stem, kind="x", half=ka.G_HALF,
                           track=str(kit / Path(c["video"]).with_name(f"{Path(c['video']).stem}_track.csv")))
                      for c in ka.kit(kit)[2][oid]]
            (g / "truths.json").write_text(json.dumps(truths))
            p = subprocess.run([sys.executable, "-c", ka.MATCH_SNIPPET, str(g / "rank"), str(g / "truths.json"), str(td / "ctl.tsv")],
                               capture_output=True, text=True, env=env)
            (g / "known.json").write_text(p.stdout)
            steps.append((rc, p.returncode, p.stderr[-300:]))
        check(all(s[:2] == (0, 0) for s in steps), "rank and the runner's matching snippet run on each object's drawn batch",
              str([s for s in steps if s[:2] != (0, 0)]))
        K = ka.kit(kit)
        with redirect_stdout(io.StringIO()):
            md, sc = ka.score(K, run, ka.chosen(K[1], "set"))
        got = {(r["measure"], r["who"], r["what"]): (r["k"], r["n"], r["value"]) for r in sc}
        seen = json.loads((run / "obj" / "seen" / "g" / "known.json").read_text())
        a = seen["clips"][0]
        check(a["matched"] == "cam-1_10#1" and a["on"] == 300 and len(a["others"]) == 1 and seen["clips"][1]["matched"] == "cam-2_20#1",
              "each clip's known object is the batch object on the detector's boxes; the one beside it is another object",
              f"{a['matched']}, on {a['on']}, others {len(a['others'])}")
        why = [x["why"] for x in a["object"]["ps"].values()]
        check(a["object"]["p_max"] is None and all("fps 60" in w for w in why),
              "at 60 frames a second against classes filmed at 30, every class has NO POWER, for the frame rate", why[0])
        check(a["letgo"]["classes_with_power"] == 2 and a["letgo"]["nearest"] == "airplane" and a["letgo"]["p_max"] > 0.05,
              "with the frame rate let go (a reading, not rank's), the drawn aircraft is least unlike the airplanes", str(a["letgo"]["p_max"]))
        check(got[("G rank", "air", "known object found and followed")][:2] == (3, 3) and got[("G rank", "air", "defect added")][:2] == (1, 3)
              and got[("G rank", "air", "no power")][:2] == (1, 3) and got[("G rank", "air", "with power")][:2] == (1, 3),
              "the aircraft's clips: three found, one a defect (added), one with no power, one with power")
        check(got[("G rank", "air", "unlike every class at 0.05")][:2] == (1, 1) and got[("G rank", "air", "unlike airplanes at 0.05")][:2] == (1, 1),
              "the aircraft drawn far out: unlike every class, and unlike the airplanes")
        one = dict(p_max=0.01, classes_with_power=1, ps=dict(airplane=dict(p=0.01), bird=dict(p=None)))
        check(ka.unlike(one) is False and ka.unlike(dict(one, classes_with_power=2)) is True
              and ka.unlike(dict(one, ps=dict(aircraft=dict(p=0.01)))) is True,
              "unlike every class needs two classes that could tell, or the one class of a one-class table (RK1, as rank)")
        check(got[("G no power", "fliers", "airplane: frame rate")][:2] == (1, 2) and got[("G no power", "fliers", "bird: frame rate")][:2] == (1, 2)
              and got[("G no power", "fliers", "airplane: power")][:2] == (1, 2) and got[("G no power", "fliers", "airplane: width")][:2] == (0, 2),
              "NO POWER counted class by class with its reason: the 60-fps clip refused by each class for the frame rate, the 30-fps one not",
              str(got[("G no power", "fliers", "airplane: frame rate")]))
        check(got[("G let go", "fliers", "clips with power")][:2] == (2, 2) and got[("G let go", "fliers", "unlike every class at 0.05")][:2] == (1, 2),
              "the frame rate let go: both aircraft clips with no defect have power, one unlike every class")
        check(got[("G rank", "clouds", "with power")][:2] == (1, 1) and got[("G rank", "clouds", "unlike every class at 0.05")][:2] == (0, 1)
              and got[("G let go", "drifters", "least unlike bird")][:2] == (1, 1),
              "the cloud drawn like the birds: power, not unlike every class, least unlike the birds")
        check("NOT what `rank` says" in md and "## G." in md, "the scorecard says the frame rate's reading is not rank's answer")
        with redirect_stdout(io.StringIO()):
            same = ka.compare(K, run, run, ka.chosen(K[1], "set"))
        other = td / "other"
        import shutil
        shutil.copytree(run, other)
        k2 = json.loads((other / "obj" / "far" / "g" / "known.json").read_text())
        k2["clips"][0]["object"]["p_max"] = 0.5
        (other / "obj" / "far" / "g" / "known.json").write_text(json.dumps(k2))
        with redirect_stdout(io.StringIO()):
            moved = ka.compare(K, run, other, ka.chosen(K[1], "set"))
        check(same == 0 and moved == 1, "a run compared with itself moves nothing; a p-value changed is found", f"{same}, {moved}")
        with redirect_stdout(io.StringIO()):
            missing = ka.check(K, run, ka.chosen(K[1], "set"), {"batch", "rank"})
        check(missing == [], "--check finds G's file for every object with a clip", str(missing))
        (td / "empty.rc").write_text("")
        (td / "cut.json").write_text('{"clips": [')
        (td / "full.rc").write_text("0 1.0 nan\n")
        check([ka.there(td / f) for f in ("empty.rc", "cut.json", "full.rc", "nowhere.json")] == [False, False, True, False]
              and ka.there(run / "obj" / "seen" / "g" / "known.json"),
              "a step's output is there only with content, and a JSON file only where it parses (a dead node leaves names)")


def _aaro_verdict_of_record(label, aaro_class):
    """tools/aaro_blind.py's `verdict` as written on 2026-11-07 (method section 46), before it became a table's rule."""
    bird = aaro_class.strip().lower() in ("bird", "birds", "migratory birds")
    if label == "Beats like a bird":
        return "agree, informative" if bird else "disagree"
    if label == "Subsonic motion":
        return "agree, consistent"
    if label == "Supersonic motion":
        return "disagree"
    return "no power"


DRAWN_HEAD = """# A drawn set for test_controls (tools/known_set.py)
# set: drawn
# about: a drawn set
# skip: layers,integrity
# rule: Beats like a bird | bird, birds | agree, informative | disagree
# rule: Subsonic motion | * | agree, consistent | agree, consistent
# rule: Supersonic motion | balloon | disagree | disagree
# rule: * | * | no power | no power
# order: disagree; agree, informative; agree, consistent; no power
# tolerance: range 0.2, speed 0.2, size x1.5
"""


def _drawn_table(path, extra_rows=(), head=DRAWN_HEAD, drop=None):
    """A drawn table of truth: 12 objects of three classes (two clips of one object; a group of two objects), the
    numbers known on two, marks on one, inputs on one."""
    import hashlib
    cols = ("set object clip video sha256 n0 n1 count truth confidence answer source use group range_m range_err_m "
            "range_source size_m size_err_m size_source speed_m_s speed_err_m_s speed_source marks inputs").split()
    rows = []
    for i in range(12):
        cls = ("bird", "balloon", "aircraft")[i % 3]
        r = dict(set="drawn", object=f"obj{i:02d}", clip=f"c{i:02d}", video=f"drawn/c{i:02d}.mp4",
                 sha256=hashlib.sha256(f"c{i}".encode()).hexdigest(), truth=cls, confidence="high", answer=f"a {cls}",
                 source="drawn", use="weak" if i == 11 else "known", count="1" if i == 4 else "")
        if i in (6, 7):
            r["group"] = "g67"
        if i == 0:
            r.update(n0="10", n1="99", marks="12=100.5,200 20=110,205")
        if i == 3:
            r.update(speed_m_s="50", speed_err_m_s="2", speed_source="ADS-B", size_m="30", size_source="type", range_m="9000",
                     range_source="ADS-B", inputs="--fov 2.5")
        if i == 9:
            r.update(range_m="4000", range_err_m="100", range_source="laser", speed_m_s="10", speed_source="drawn",
                     inputs="--range 4000")
        rows.append(r)
    rows.insert(2, dict(rows[1], clip="c01b", video="drawn/c01b.mp4"))
    rows += list(extra_rows)
    for r in rows:
        if drop:
            r.pop(drop, None)
    lines = [head + "\t".join(cols)] + ["\t".join(r.get(c, "") for c in cols) for r in rows]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


def test_known_set():
    """The route in for sets of known objects (tools/known_set.py, method section 123), on a drawn table and with no
    footage: a table that is not whole is refused (no sha256, no rule, no rule for the other labels, a known number with
    no source or no tolerance); the seal's draw is the same for the same seed, holds a share of each class's blocks and
    never splits a group, is made once, and refuses a table changed after it; a held clip is not pressed without --held
    and the held part is scored only with --read-held-once, once, the reading recorded; the scorecard counts drawn
    labels by the table's rule, refuses an object not judged, and scores the numbers within the tolerance; the one
    press's commands are the protocol's (method section 46); and AARO's table's rule is the `verdict` of record on every
    label and class."""
    print("\nthe route in for sets of known objects (tools/known_set.py), on a drawn table")
    import contextlib
    import io
    import json
    import tempfile
    import zipfile
    sys.path.insert(0, str(ROOT / "tools"))
    import known_set as K
    refused = lambda f: _refused(f, K.Refused)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        _drawn_table(td / "t.tsv")
        T = K.read_table(td / "t.tsv")
        check(len(T["rows"]) == 13 and len(T["objects"]) == 12 and T["skip"] == "layers,integrity"
              and T["rows"][0]["segment"] == (10, 99) and T["rows"][0]["mark_set"] == ["object@12=100.5,200", "object@20=110,205"]
              and T["rows"][4 + 1]["n_objects"] == 1 and T["rows"][3 + 1]["run_inputs"] == ["--fov", "2.5"],
              "a drawn table read whole: 13 clips of 12 objects, its segment, count, marks and inputs",
              f"{len(T['rows'])} clips, {len(T['objects'])} objects")
        bad = {}
        _drawn_table(td / "b1.tsv", extra_rows=[dict(set="drawn", object="x", clip="x", video="v", sha256="", truth="bird",
                                                     source="s", use="known")])
        bad["a row with no sha256"] = refused(lambda: K.read_table(td / "b1.tsv"))
        _drawn_table(td / "b2.tsv", head="".join(ln + "\n" for ln in DRAWN_HEAD.splitlines() if "# rule:" not in ln))
        bad["no rule"] = refused(lambda: K.read_table(td / "b2.tsv"))
        _drawn_table(td / "b3.tsv", head=DRAWN_HEAD.replace("# rule: * | * | no power | no power\n", ""))
        bad["no rule for the labels it does not name"] = refused(lambda: K.read_table(td / "b3.tsv"))
        _drawn_table(td / "b4.tsv", extra_rows=[dict(set="drawn", object="y", clip="y", video="v", sha256="0" * 64,
                                                     truth="bird", source="s", use="known", size_m="3")])
        bad["a known size with no source"] = refused(lambda: K.read_table(td / "b4.tsv"))
        _drawn_table(td / "b5.tsv", head=DRAWN_HEAD.replace("# tolerance: range 0.2, speed 0.2, size x1.5\n", ""))
        bad["a known number with no tolerance"] = refused(lambda: K.read_table(td / "b5.tsv"))
        _drawn_table(td / "b6.tsv", head=DRAWN_HEAD.replace("# order: disagree;", "# order:"))
        bad["an order without disagree"] = refused(lambda: K.read_table(td / "b6.tsv"))
        _drawn_table(td / "b7.tsv", drop="sha256")
        bad["no sha256 column"] = refused(lambda: K.read_table(td / "b7.tsv"))
        check(all(bad.values()), f"a table that is not whole is refused: {', '.join(bad)}",
              ", ".join(k for k, v in bad.items() if not v))

        # the seal: the same draw for the same seed, a share of each class, groups whole, once, the table fixed
        draws = {seed: K.draw(T, seed, K.SHARE) for seed in (1, 1, 2, 3)}
        a1 = [(b["block"], b["part"]) for b in K.draw(T, 1, K.SHARE)]
        held_by = {}
        for b in K.draw(T, 1, K.SHARE):
            held_by.setdefault(b["truth"], []).append(b["part"] == "held")
        g = [b for b in K.draw(T, 1, K.SHARE) if b["block"] == "g67"]
        check(a1 == [(b["block"], b["part"]) for b in draws[1]] and len({str(v) for v in draws.values()}) > 1
              and all(sum(v) == round(len(v) / 3) for v in held_by.values()) and len(g) == 1 and g[0]["objects"] == ["obj06", "obj07"],
              "the seal's draw: the same for the same seed, another for another; a third of each class's blocks held; "
              "a group held or open whole", str(held_by))
        s = K.seal(T, by="test", seed=1, when="2026-11-28")
        again = refused(lambda: K.seal(T, by="test", seed=1))
        check(s["table_sha256"] == T["sha256"] and s["seed"] == 1 and sorted(s["held"] + s["open"]) == sorted(T["objects"])
              and s["held"] and again and json.loads(K.seal_path(T).read_text())["reading"] is None,
              f"the seal file: the table's sha256, the seed, the draw ({len(s['held'])} held, {len(s['open'])} open); a "
              "second seal refused")
        held_row = next(r for r in T["rows"] if r["object"] in s["held"])
        open_row = next(r for r in T["rows"] if r["object"] in s["open"])
        no_press = refused(lambda: K.press_clip(T, held_row, td / "out"))
        video_missing = refused(lambda: K.press_clip(T, open_row, td / "out"))
        check(no_press and "held part" in no_press and video_missing and "is not here" in video_missing,
              "a clip of the held part is not pressed without --held; an open one goes on to its video", no_press)
        changed = td / "t.tsv"
        changed.write_text(changed.read_text() + "\n", encoding="utf-8")
        moved = refused(lambda: K.read_seal(K.read_table(changed)))
        check(moved and "changed since it was sealed" in moved, "a table changed after its seal is refused", moved)
        changed.write_text(changed.read_text()[:-1], encoding="utf-8")

        # the scorecard on drawn reports (read_case stood in for: nothing here has footage)
        blind = td / "blind"
        blind.mkdir()
        label = {"c00": "Beats like a bird", "c01": "Subsonic motion", "c01b": "Supersonic motion", "c02": "No physical conclusion",
                 "c03": "Subsonic motion", "c04": "Beats like a bird", "c05": "Subsonic motion", "c06": "No physical conclusion",
                 "c07": "Subsonic motion", "c08": "Subsonic motion", "c09": "Subsonic motion", "c10": "Beats like a bird",
                 "c11": "Beats like a bird"}
        nums = {"c03": dict(range=9000.0, size=40.0, speed=59.0), "c09": dict(range=4000.0, size=None, speed=None)}
        cases = {}
        judged = ["clip\trun\tobject\ton_object\twhy"]
        for r in T["rows"]:
            c = r["clip"]
            (blind / f"{c}_first.mcdonald").write_bytes(b"")
            two = c == "c02"                                 # object-2 beside the object: not counted
            objs = {"object-1": dict(label=label[c], head="", checklist={}, numbers=nums.get(c, dict(range=None, size=None, speed=None)))}
            if two:
                objs["object-2"] = dict(label="Beats like a bird", head="", checklist={}, numbers={})
            cases[f"{c}_first.mcdonald"] = (objs, 5)
            judged += [f"{c}\tfirst\tobject-1\t{'no' if c == 'c08' else 'yes'}\tdrawn"] + ([f"{c}\tfirst\tobject-2\tno\tbeside"] if two else [])
        (td / "t_followed.tsv").write_text("\n".join(judged) + "\n", encoding="utf-8")
        real = K.read_case
        K.read_case = lambda path, numbers=False: cases[Path(path).name]
        try:
            rows, summary, card = K.scorecard(T, blind, part="all")
            by = {r["object"]: r for r in rows}
            want = {"obj00": "agree, informative", "obj01": "disagree", "obj02": "no power", "obj03": "agree, consistent",
                    "obj04": "disagree", "obj05": "agree, consistent", "obj06": "no power", "obj07": "agree, consistent",
                    "obj08": "Find failed", "obj09": "agree, consistent", "obj10": "disagree"}
            got = {o: by[o]["scored"] for o in want}
            check(got == want and by["obj11"]["scored"] is None and summary["known"] == 11 and summary["tally"]["disagree"] == 3
                  and summary["answered"] == 8 and summary["agree"] == 5 and summary["informative"] == 1
                  and summary["tally"]["no power"] == 2 and summary["tally"]["Find failed"] == 1
                  and card["objects"][1]["rows"] == "1 of 5; 1 of 5" and card["objects"][4]["rows"] == "1 of 5 (count 1)",
                  "the scorecard by the table's rule: a bird's beat on a bird agrees, on a balloon disagrees; a run's "
                  "disagreement wins; an object beside the described one does not count; none on it is Find failed; a "
                  "weak object is not scored", str({o: v for o, v in got.items() if v != want[o]}))
            n3 = card["objects"][3]["runs"]["first"]["files"]["c03_first.mcdonald"]["object-1"]["numbers"]
            n9 = card["objects"][9]["runs"]["first"]["files"]["c09_first.mcdonald"]["object-1"]["numbers"]
            check({q: x["outcome"] for q, x in n3.items()} == dict(range="within", size="within", speed="within")
                  and {q: x["outcome"] for q, x in n9.items()} == dict(range="given", speed="no number")
                  and summary["numbers"]["speed"]["within"] == 1 and summary["numbers"]["speed"]["no number"] == 1
                  and not K.within(61.0, 50.0, 0.0, ("rel", 0.2)) and K.within(61.0, 50.0, 2.0, ("rel", 0.2))
                  and K.within(44.0, 30.0, 0.0, ("factor", 1.5)) and not K.within(19.0, 30.0, 0.0, ("factor", 1.5)),
                  "the numbers: within the tolerance plus the truth's error (59 m/s on 50 +- 2 within 20 %; 40 m on 30 "
                  "within a factor of 1.5); a range given is not scored; no number is said", str(n3) + " " + str(n9))
            cases["c05_first.mcdonald"][0]["object-2"] = dict(label="Subsonic motion", head="", checklist={}, numbers={})
            unjudged = refused(lambda: K.scorecard(T, blind, part="all"))
            del cases["c05_first.mcdonald"][0]["object-2"]
            check(unjudged and "not judged" in unjudged, "an object folder not judged is not scored", unjudged)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                rc_open = K.main(["score", str(td / "t.tsv"), "--blind", str(blind), "--json"])
                open_card = json.loads(out.getvalue())
                rc_no_flag = K.main(["score", str(td / "t.tsv"), "--blind", str(blind), "--part", "all"])
                rc_read = K.main(["score", str(td / "t.tsv"), "--blind", str(blind), "--part", "all", "--read-held-once", "--by", "test"])
                rc_again = K.main(["score", str(td / "t.tsv"), "--blind", str(blind), "--part", "held", "--read-held-once"])
            reading = json.loads(K.seal_path(T).read_text())["reading"]
            check(rc_open == 0 and {c["object"] for c in open_card["objects"]} == set(s["open"]) and rc_no_flag == 2
                  and rc_read == 0 and reading and reading["part"] == "all" and reading["by"] == "test"
                  and len(reading["scorecard_sha256"]) == 64 and rc_again == 2,
                  "the held part: left out of a score of the open part, refused without --read-held-once, read once with "
                  "it (the reading recorded in the seal file), a second reading refused",
                  f"exits {rc_open}, {rc_no_flag}, {rc_read}, {rc_again}; reading {reading}")
        finally:
            K.read_case = real

        # judge: the object folders still to judge, with Find's row, from a case file (nothing of the truth or the label)
        blind2 = td / "blind2"
        blind2.mkdir()
        with zipfile.ZipFile(blind2 / "c00_marked.mcdonald", "w") as zf:
            zf.writestr("case/object-1/x_case.json", "{}")
            zf.writestr("case/mark-1.json", json.dumps({"inputs": {"why": "row 2 of 5 of look --propose (fair, ...)"}}))
        left = K.to_judge(T, blind2)
        check(left == [("c00", "marked", "object-1", "row 2 of 5")],
              "judge lists the object folders still to judge, with the row of Find's list each came from", str(left))

        # the one press's commands (method section 46), with the commands stood in for
        calls = []

        class P:
            def __init__(self, out):
                self.stdout, self.returncode = out, 0

        look = {"results": {"proposals": [dict(strength="strong", says="a spot", to_accept="mark --set object@5=1,2 --set object@9=3,4"),
                                          dict(strength="weak", says="weak", to_accept="mark --set object@6=1,1"),
                                          dict(strength="fair", says="fair", to_accept="mark --set object@7=2,2")]}}
        real_call = K._call
        K._call = lambda cmd, log, out_json=None: calls.append([str(c) for c in cmd]) or P(json.dumps(look) if "look" in cmd else "")
        try:
            taken = K.press("v.mp4", td / "p", (10, 99), None, "layers,integrity", ["--fov", "2.5"])
            first = [c[3:] for c in calls]
            calls.clear()
            K.marked("v.mp4", td / "m", T["rows"][0]["mark_set"], (10, 99), "layers,integrity", why="the table's marks")
            second = [c[3:] for c in calls]
        finally:
            K._call = real_call
        p = str(td / "p")                         # paths as the tool writes them: Windows spells them with "\\"
        check(taken == [1, 3] and first[0] == ["look", "v.mp4", "--propose", "--n0", "10", "--n1", "99", "--out", str(td / "p" / "find"), "--json"]
              and first[1][:11] == ["mark", "v.mp4", "--no-window", "--n0", "10", "--n1", "99", "--set", "object@5=1,2", "--set", "object@9=3,4"]
              and first[1][-3:] == ["--out", str(td / "p" / "object-1"), "--json"] and "row 1 of 3 of look --propose (strong, a spot)" in first[1][-4]
              and first[2][-3:] == ["--out", str(td / "p" / "object-2"), "--json"] and "row 3 of 3" in first[2][-4]
              and first[3] == ["run", "v.mp4", "--each", p, "--n0", "10", "--n1", "99", "--skip", "layers,integrity", "--fov", "2.5", "--json"]
              and second[0][:7] == ["mark", "v.mp4", "--no-window", "--n0", "10", "--n1", "99"]
              and second[0][7:11] == ["--set", "object@12=100.5,200", "--set", "object@20=110,205"]
              and second[1][:3] == ["run", "v.mp4", "--each"] and "--skip" in second[1],
              "the one press's commands (method section 46): look over the segment, a mark for row 1 and each row not weak, "
              "run --each with the skip and the inputs; a second run marks the table's marks", str(first[-1]))

    # AARO's table: its rule is the verdict of record on every label and class
    A = K.read_table(ROOT / "tools" / "known_sets" / "aaro.tsv")
    labels = ("Beats like a bird", "Subsonic motion", "Supersonic motion", "No physical conclusion", "Indeterminate, range needed",
              "Indeterminate, angle needed", "No conclusion", "No conclusion yet", "Tentative conclusion", "Conclusion", None)
    classes = sorted({r["truth"] for r in A["rows"]} | {"bird", " Birds ", "Bird"})
    differ = [(lab, c) for lab in labels for c in classes if K.outcome(lab, c, A["rules"]) != _aaro_verdict_of_record(lab or "", c)]
    seal = json.loads(K.seal_path(A).read_text())
    check(not differ and A["order"] == ["disagree", "agree, informative", "agree, consistent", "no power"]
          and len(A["rows"]) == 17 and len(A["objects"]) == 16 and seal["table_sha256"] == A["sha256"] and not seal["held"],
          f"AARO's table: its rule gives tools/aaro_blind.py's verdict of record on {len(labels)} labels and {len(classes)} "
          f"classes, and its seal fixes the table ({len(A['rows'])} videos of {len(A['objects'])} cases) and holds nothing "
          "back (every case was read on 2026-11-07)", str(differ[:3]))


def _refused(f, exc):
    """The message where f() is refused (exc), else ''."""
    try:
        f()
    except exc as ex:
        return str(ex.code if isinstance(ex.code, str) else ex) or "refused"
    return ""
def test_known_answers_class():
    """KA7 (method section 126): the standing test's own class of aircraft at 60 frames a second, on a drawn kit. The set
    part's matched aircraft (12 nights, 4 cameras a night) are made a controls table by `--make-class` (clouds as checks,
    a defect kept and marked; the score part refused); the runner's class step holds G's records against it with the real
    `rank` command, and its held-out reading leaves an object's own night out of the class. On the score part (a night
    the class does not hold) the two readings are the same; an aircraft drawn far out is unlike the class, one at 30
    frames a second has NO POWER for the frame rate, and the clouds drawn apart are unlike it. A drawn kit only: the
    real class is private (the Galileo Project's data) and is never read here."""
    print("\nthe standing test's own class of aircraft (KA7, tools/known_answers.py --make-class, --class), drawn")
    import argparse
    import contextlib
    import io
    import json
    import os
    import shutil
    import subprocess
    import tempfile
    from contextlib import redirect_stdout
    import numpy as np
    sys.path.insert(0, str(ROOT / "tools"))
    import known_answers as ka
    from mcdonald import rank
    rng = np.random.default_rng(20261128)
    air = dict(beat_amp=0.02, light_var=0.05, light_over_bg=2.0, rate_scene_w=5.0)
    ref = [dict(source="drawn", **{"class": "airplane"}, scored=True, video=f"v{i // 3}", key=f"airplane#{i}", truth="", on=0,
                shared=0, defect="", axes=_drawn_class_axes(rng, air, float(rng.uniform(3, 9)), (40.0, 160.0)[i % 2], 30.0))
           for i in range(80)]
    path = {n: (100.0 + n, 200.0) for n in range(1, 301)}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        objs, clips, recs = [], [], {}
        for n in range(12):                                     # the set part: 12 nights, one aircraft on 4 cameras a night
            oid = f"air{n:02d}"
            objs.append((oid, "air", "flier", "set", f"2026-05-{n + 1:02d}"))
            for c in range(4):
                unit = f"cam-{c}_{n}{c}"
                clips.append((oid, unit))
                recs.setdefault(oid, []).append(_drawn_batch_record(
                    td / "B" / oid, unit, 1, _drawn_class_axes(rng, air, float(rng.uniform(3, 9)), (40.0, 160.0)[c % 2], 60.0), path,
                    **({"integrity": {"cadence": "PASS", "transient": "FLAG"}} if (n, c) == (0, 3) else {})))
        cloud = dict(air, light_var=3.0, light_over_bg=40.0)
        for n in range(2):                                      # two clouds of the set part, drawn far from the aircraft
            oid = f"cloud{n}"
            objs.append((oid, "clouds", "drifter", "set", f"2026-05-{n + 1:02d}"))
            clips.append((oid, f"cam-9_{n}"))
            recs[oid] = [_drawn_batch_record(td / "B" / oid, f"cam-9_{n}", 1, _drawn_class_axes(rng, cloud, 6.0, 40.0, 60.0), path)]
        far = _drawn_class_axes(rng, air, 6.0, 160.0, 60.0)
        far.update(light_over_bg=900.0)
        for oid, ax in (("like", _drawn_class_axes(rng, air, 6.0, 160.0, 60.0)), ("far", far),
                        ("slow", _drawn_class_axes(rng, air, 6.0, 160.0, 30.0))):
            objs.append((oid, "air", "flier", "score", "2026-06-20"))     # the score part: a night the class does not hold
            clips.append((oid, f"cam-5_{oid}"))
            recs[oid] = [_drawn_batch_record(td / "B" / oid, f"cam-5_{oid}", 1, ax, path)]
        rank.write_controls(td / "ref.tsv", ref)
        kit, run = td / "kit", td / "run"
        (kit / "clips").mkdir(parents=True)
        (kit / "kit.json").write_text(json.dumps(dict(winds=[], ground_m=600.0)))
        (kit / "objects.tsv").write_text("id\tgroup\tkind\tpart\tsession\n" + "".join("\t".join(o) + "\n" for o in objs))
        (kit / "clips.tsv").write_text("id\tclip\tvideo\ttrack\tframes\n" + "".join(
            f"{i}\t{c}.mp4\tclips/{i}/{c}.mp4\ttracks/{c}.csv\t300\n" for i, c in clips))
        for i, c in clips:
            (kit / "clips" / i).mkdir(exist_ok=True)
            (kit / "clips" / i / f"{c}_track.csv").write_text("frame,x,y,w,h,conf\n" + "".join(
                f"{n},{x + 0.5},{y - 0.3},6.0,5.0,0.9\n" for n, (x, y) in path.items()))
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), MCDONALD_GPU="none")
        K = ka.kit(kit)
        bad = []
        for oid, rs in recs.items():                            # G as the runner leaves it: rank's records and known.json
            g = run / "obj" / oid / "g"
            (g / "rank").mkdir(parents=True)
            rank.write_json(g / "rank" / "rank_records.json.gz", dict(head={}, records=rs))
            with redirect_stdout(io.StringIO()):
                rc = rank.main(["--records", str(g / "rank" / "rank_records.json.gz"), "--controls", str(td / "ref.tsv"),
                                "--out", str(g / "rank")])
            truths = [dict(clip=Path(c["video"]).stem, kind="x", half=ka.G_HALF,
                           track=str(kit / Path(c["video"]).with_name(f"{Path(c['video']).stem}_track.csv"))) for c in K[2][oid]]
            (g / "truths.json").write_text(json.dumps(truths))
            p = subprocess.run([sys.executable, "-c", ka.MATCH_SNIPPET, str(g / "rank"), str(g / "truths.json"), str(td / "ref.tsv")],
                               capture_output=True, text=True, env=env)
            (g / "known.json").write_text(p.stdout)
            if rc or p.returncode:
                bad.append((oid, rc, p.returncode, p.stderr[-200:]))
        check(not bad, "G's records and matches made for every drawn object (the real rank command and the runner's snippet)", str(bad))
        table = td / "private" / "standing_aircraft.tsv"
        table.parent.mkdir()
        with redirect_stdout(io.StringIO()):
            summ = ka.make_class(K, run, ka.chosen(K[1], "set"), table)
        ctl = rank.read_controls(table)
        good = rank.usable(ctl)
        sc = [c for c in good if c["scored"]]
        check(summ["usable"] == 47 and summ["nights"] == 12 and summ["checks"] == 2 and summ["marked"] == 1
              and {c["class"] for c in sc} == {"aircraft"} and {c["class"] for c in good if not c["scored"]} == {"cloud"}
              and {c["video"] for c in sc} == {f"2026-05-{n + 1:02d}" for n in range(12)},
              "--make-class: the set part's 47 single aircraft clips with no defect are the class, by night; the two clouds are "
              "checks; the defect is kept and marked", str(summ))
        x = next(c for c in ctl if c["key"] == "cam-0_00#1")
        y = next(r for r in recs["air00"] if r["row"]["unit"] == "cam-0_00")
        head = table.read_text().split("source\t")[0]
        check(x["axes"] == rank.axes_of(y) and head.startswith("# The Galileo Project's standing test") and "PRIVATE" in head,
              "the table keeps every axis exactly as G measured it, under a header that says it is private")
        refused = []
        for argv in ([str(kit), str(run), "--make-class", str(td / "x.tsv"), "--part", "score"],
                     [str(kit), str(run), "--make-class", str(td / "x.tsv"), "--only", "far"]):
            try:
                with redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    ka.main(argv)
                refused.append(False)
            except SystemExit as e:
                refused.append(e.code not in (0, None))
        try:
            ka.make_class(K, run, ["far"], td / "x.tsv")
            refused.append(False)
        except SystemExit:
            refused.append(True)
        check(refused == [True, True, True] and not (td / "x.tsv").exists(),
              "the class is never made from the score part: --part score, an --only of it and the function itself refuse", str(refused))
        args = argparse.Namespace(kit=str(kit), run=str(run.resolve()), python=sys.executable, src=str(ROOT / "src"), parallel=4,
                                  cpus=1, work=str(td), steps={"class"}, again=False, cls=str(table), controls=str(td / "ref.tsv"),
                                  task=0, of=1)
        with redirect_stdout(io.StringIO()):
            ka.run_all(args, K, sorted(recs))
        made = {oid: json.loads((run / "obj" / oid / "g" / "known_class.json").read_text())
                for oid in recs if ka.there(run / "obj" / oid / "g" / "known_class.json")}
        rcs = {oid: (run / "obj" / oid / "g" / "class.rc").read_text().split()[0]
               for oid in recs if (run / "obj" / oid / "g" / "class.rc").exists()}
        check(len(made) == len(recs) and set(rcs.values()) == {"0"},
              "the class step ran `rank --records` against the table and the held-out reading on every object", f"{len(made)}, {rcs}")
        said = (json.loads((run / "obj" / "air05" / "g" / "rank_class" / "rank.json").read_text())["summary"].get("still") or {})
        check(said.get("given") == 4 and "still_camera" not in json.loads((kit / "kit.json").read_text()),
              "the kit's cameras stand still, so G gives rank the word --still-camera (KA8, method section 142)", str(said))
        c0 = made["air05"]["clips"][0]
        own_n, held_n = c0["object"]["ps"]["aircraft"].get("n"), c0["held"]["ps"]["aircraft"].get("n")
        check(made["air05"]["shares_night"] and made["air05"]["n_held"]["aircraft"] == 43 and own_n is not None
              and held_n is not None and held_n < own_n,
              "on the set part the held-out reading leaves the object's own night (its 4 clips) out of the class", f"{own_n} -> {held_n}")
        sp = [(c["object"]["ps"]["aircraft"].get("p"), c["held"]["ps"]["aircraft"].get("p"))
              for oid in ("like", "far", "slow") for c in made[oid]["clips"]]
        check(not any(made[o]["shares_night"] for o in ("like", "far", "slow")) and all(p == q for p, q in sp),
              "on a night the class does not hold (the score part) rank's own answer and the held-out reading are the same", str(sp))
        lk, fr, sl = (made[o]["clips"][0]["held"]["ps"]["aircraft"] for o in ("like", "far", "slow"))
        check(lk.get("p") is not None and lk["p"] > 0.05 and fr.get("p") is not None and fr["p"] <= 0.05
              and fr.get("axis") == "light_over_bg" and sl.get("p") is None and "fps 30" in sl.get("why", ""),
              "an aircraft drawn like the class is not unlike it; one drawn far out is, by the measure planted; one at 30 frames a "
              "second has NO POWER for the frame rate", f"{lk.get('p')}, {fr.get('p')} ({fr.get('axis')}), {sl.get('why', '')[:50]}")
        cl = [made[f"cloud{n}"]["clips"][0]["held"]["ps"]["aircraft"].get("p") for n in range(2)]
        check(all(p is not None and p <= 0.05 for p in cl), "the clouds drawn apart are unlike the aircraft, held out by night", str(cl))
        page = (run / "obj" / "cloud0" / "g" / "rank_class" / "rank.md").read_text()
        check("the clouds of the Galileo Project's standing test" in page and "| aircraft |" in page,
              "rank's page names the class and its checks in words")
        with redirect_stdout(io.StringIO()):
            md, rows = ka.score(K, run, ka.chosen(K[1], "set"))
        got = {(r["measure"], r["who"], r["what"]): (r["k"], r["n"]) for r in rows}
        check("## G with the standing test's own class" in md and got.get(("G class", "all fliers", "single, no defect")) == (47, 48)
              and got.get(("G class", "all fliers", "with power"), (0, 0))[1] == 47
              and got.get(("G class", "all drifters", "unlike the aircraft at 0.05")) == (2, 2),
              "the scorecard counts the set part's held-out reading: 47 single aircraft clips, both clouds unlike the class",
              str(got.get(("G class", "all fliers", "unlike the aircraft at 0.05"))))
        with redirect_stdout(io.StringIO()):
            md2, rows2 = ka.score(K, run, ka.chosen(K[1], "score"))
        got2 = {(r["measure"], r["who"], r["what"]): (r["k"], r["n"]) for r in rows2}
        check(got2.get(("G class", "all fliers", "unlike the aircraft at 0.05")) == (1, 2)
              and got2.get(("G class", "air", "single, no defect")) == (3, 3)
              and got2.get(("G class", "objects of nights not in the class", "rank's answer = the held-out reading")) == (2, 2),
              "on the score part: the far one unlike the class, the 30-frame one with no power, rank's answer the held-out one",
              str(got2.get(("G class", "all fliers", "unlike the aircraft at 0.05"))))
        moved_run, cut_run = td / "moved", td / "cut"
        shutil.copytree(run, moved_run)
        shutil.copytree(run, cut_run)
        k2 = json.loads((moved_run / "obj" / "like" / "g" / "known_class.json").read_text())
        k2["clips"][0]["held"]["p_max"] = 0.001
        (moved_run / "obj" / "like" / "g" / "known_class.json").write_text(json.dumps(k2))
        (cut_run / "obj" / "like" / "g" / "known_class.json").unlink()
        ids = ka.chosen(K[1], "all")
        with redirect_stdout(io.StringIO()):
            full = ka.check(K, run, ids, {"class"}, str(table))
            miss = ka.check(K, cut_run, ids, {"class"}, str(table))
            none = ka.check(K, cut_run, ids, {"class"}, None)
            same = ka.compare(K, run, run, ids)
            moved = ka.compare(K, run, moved_run, ids)
        check(full == [] and len(miss) == 1 and none == [] and same == 0 and moved == 1,
              "--check asks for the class step's file only with --class; --compare finds a moved class p-value",
              f"{full}, {miss}, {none}, {same}, {moved}")
def test_rotor_record():
    """The report's rotor sentence (`report.Case.rotor_said`) quotes `report.ROTOR_RECORD`: among the labelled set's
    helicopters and birds whose beat would have named a bird, how many carry a rotor's look. It is held here to the
    count `tools/controls/rotor_count.py` makes from the table of record -- the calls in svanstrom_tracks.csv, the marks
    in set/<track>/stage.json.gz (IDEAS N26; method section 130). Until 0.6.0 the sentence said "6 of 8 helicopters ...
    against 1 of 50 birds", a count of 2026-10-25 that the record of 2026-11-07 had left behind."""
    print("\nthe rotor sentence's count: the table of record's")
    from mcdonald import report
    from rotor_count import count
    root = reference_data.controls()
    if not (root / "svanstrom_tracks.csv").exists() or not (root / "set").exists():
        print(f"  SKIP  {root}'s table and set are not on this computer")
        SKIP.append("the rotor sentence's count")
        return
    got = count(root / "set", root / "svanstrom_tracks.csv")
    want = report.ROTOR_RECORD
    check(all((got[k]["marked"], got[k]["of"]) == tuple(want[k]) for k in ("helicopters", "birds")),
          f"the rotor sentence's counts are the table's: helicopters {got['helicopters']['marked']} of {got['helicopters']['of']}, "
          f"birds {got['birds']['marked']} of {got['birds']['of']}",
          "; ".join(got["helicopters"]["tracks"]) + f" (the report says {want['helicopters']}, {want['birds']})")


def _cells_rows(path, rows):
    """A drawn table of known objects in `tools/cells/extract.py`'s columns."""
    from extract import COLUMNS
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLUMNS})


def _cells_drawn(cell, side_bird, videos, per, yes, answer="named", other="none", cls=None, start=0, heldout="0"):
    """`videos` drawn videos of `per` objects each in `cell` (a bird or not), the first `yes` objects across them saying
    the beat's `answer`, the rest `other`."""
    out, k = [], 0
    for v in range(videos):
        for o in range(per):
            said = answer if k < yes else other
            out.append(dict(source="drawn", unit=f"drawn:{cell}:{side_bird}:{start + v}", clip=f"v{start + v}", object=str(o),
                            cls=cls or ("BIRD" if side_bird else "DRONE"), heldout=heldout, bird=str(side_bird), cell=cell,
                            label="Conclusion", words=f"beat={said};camera=Can't tell"))
            k += 1
    return out


def test_cells():
    """The rates in a case's own cell (`mcdonald.cells`, `tools/cells/table.py`; ROADMAP 0.6 item 5, method sections
    140-141), on drawn known objects whose rates are set beforehand: the bins and their words; the size read from the
    record in its order (the camera's length, the brightness stage's width, the width at half peak, a spot that was
    measured -- never the tracker's default); each side's rate and interval resampled by video, a video's objects
    together (one video of 40 that all say it, beside ten that do not, is no 80 % to be sure of); none or all
    giving the answer bounded by the exact interval at the number of videos, not of objects; a cell with fewer than
    MIN_VIDEOS videos says so and borrows nothing from its neighbors, MIN_VIDEOS being the number its stated rule sets
    (tools/cells/min_videos.tsv); the held-out clips left out on request; and on a
    drawn case, the report's section and `run --json`'s rates from its own cell, with the conclusion and the
    checklist the same with the table or without it: the rates stand beside the words and decide nothing."""
    print("\nthe rates in a case's own cell (cells.py, tools/cells/table.py)")
    import json
    import tempfile
    sys.path.insert(0, str(ROOT / "tools" / "cells"))
    from mcdonald import cells, report
    import table as T

    # the bins: an edge falls below; a missing reading is no bin; the words
    check([cells.bin_of(v, cells.SIZE_EDGES) for v in (3.0, 8.0, 8.01, 13.0, 40.0, None)] == [0, 0, 1, 1, 2, None]
          and [cells.bin_of(v, cells.FPS_EDGES) for v in (10.0, 24.0, 25.0, 29.97, 30.3, 59.94)] == [0, 1, 1, 2, 2, 3]
          and cells.cell_of(dict(size=9.0, contrast=None, fps=30.0)) == (1, None, 2) and cells.key((1, None, 2)) == "1,-,2"
          and cells.cell_said((1, 2, 2)) == ("8 to 13 pixels long, more than 120 brightness levels from its surroundings, and "
                                             "filmed at 27 to 35 frames a second")
          and cells.bin_said("fps", 3) == "35 frames a second or more" and cells.bin_said("size", 0) == "up to 8 pixels long",
          "the bins: a value on an edge falls below it, a missing reading is no bin, and each bin in words",
          cells.cell_said((0, 0, 3)))

    # the size, in its order of sources
    st = lambda **f: {k: dict(fields=v) for k, v in f.items()}
    length = st(camera=dict(size_trend=dict(stretches_px=[9.0, 11.0, 10.0, 12.0, 10.5, 9.5])), flicker=dict(extent_px=dict(object=4.0)),
                kinematics=dict(resolution=dict(object_fwhm_px=3.0)), track=dict(object_size_px=6.0, object_size_from="marks"),
                verify=dict(contrast_dn=dict(median=101.0, minimum=40.0)))
    ax = [cells.axes_of(length, dict(fps=29.97)),
          cells.axes_of({k: v for k, v in length.items() if k != "camera"}, dict(fps=25.0)),
          cells.axes_of({k: v for k, v in length.items() if k not in ("camera", "flicker")}, {}),
          cells.axes_of({k: v for k, v in length.items() if k not in ("camera", "flicker", "kinematics")}, {}),
          cells.axes_of(st(track=dict(object_size_px=12.0, object_size_from="default")), {})]
    check([(a["size"], a["size_from"]) for a in ax] == [(10.25, "length"), (4.0, "extent"), (3.0, "fwhm"), (6.0, "spot"), (None, None)]
          and ax[0]["contrast"] == 101.0 and ax[0]["fps"] == 29.97 and ax[2]["fps"] is None and ax[4]["contrast"] is None,
          "the size is the camera's length at half peak, else the brightness stage's width, else the width at half peak, else a "
          "spot that was measured; the tracker's default is no size", str([(a["size"], a["size_from"]) for a in ax]))

    # drawn known objects with their rates set beforehand
    A, B, C, D = "1,1,2", "1,2,2", "0,0,0", "2,2,3"
    rows = (_cells_drawn(A, 1, 20, 2, 24)                       # birds in A: 24 of 40 named (60 %), over 20 videos
            + _cells_drawn(A, 0, 12, 3, 0)                      # non-birds in A: 0 of 36, over 12 videos
            + _cells_drawn(B, 0, 30, 1, 3)                      # non-birds in B, A's neighbor: 3 of 30
            + _cells_drawn(C, 0, 5, 4, 2)                       # non-birds in C: 5 videos, too few
            + _cells_drawn(D, 1, 1, 40, 40) + _cells_drawn(D, 1, 10, 1, 0, start=1)   # one video of 40 that say it, ten that do not
            + _cells_drawn(A, 0, 5, 1, 5, start=100, heldout="1"))                   # held-out clips: 5 non-birds named
    with tempfile.TemporaryDirectory() as td:
        _cells_rows(f"{td}/rows.tsv", rows)
        got = {(r["row"], r["answer"], r["truth"], r["side"], r["cell"]): r for r in T.build(T.read([f"{td}/rows.tsv"]))}
        held = {(r["row"], r["answer"], r["truth"], r["side"], r["cell"]): r
                for r in T.build(T.read([f"{td}/rows.tsv"], without_heldout=True))}
        _cells_rows(f"{td}/more.tsv", _cells_drawn(C, 1, 15, 2, 5, start=200))     # birds added in another cell
        more = {(r["row"], r["answer"], r["truth"], r["side"], r["cell"]): r
                for r in T.build(T.read([f"{td}/rows.tsv", f"{td}/more.tsv"]))}
    num = lambda r: {k: (float(r[k]) if k in ("rate", "lo", "hi") else r[k]) for k in r}
    a_yes = num(got[("beat", "named", "bird", "are", A)])
    check(a_yes["said"] == 24 and a_yes["objects"] == 40 and a_yes["videos"] == 20 and a_yes["rate"] == 0.6
          and 0.35 < a_yes["lo"] < 0.6 < a_yes["hi"] < 0.85,
          "birds in a cell: 24 of 40 named, 60 %, its interval from resampling its 20 videos about the share",
          f"{a_yes['lo']:.3f}-{a_yes['hi']:.3f}")
    cp_videos, cp_objects = T.clopper_pearson(0, 17)[1], T.clopper_pearson(0, 41)[1]
    a_no = num(got[("beat", "named", "bird", "not", A)])
    a_held = num(held[("beat", "named", "bird", "not", A)])
    check(a_no["said"] == 5 and a_no["videos"] == 17 and a_held["said"] == 0 and a_held["videos"] == 12 and a_held["objects"] == 36
          and a_held["lo"] == 0.0 and abs(a_held["hi"] - T.clopper_pearson(0, 12)[1]) < 1e-4 and a_held["hi"] > T.clopper_pearson(0, 36)[1],
          "none of 36 non-birds named over 12 videos: at most the exact bound at 12 videos (26 %), not at 36 objects (10 %); the "
          "held-out clips counted unless left out on request", f"{a_held['hi']:.3f} against {T.clopper_pearson(0, 36)[1]:.3f}; "
          f"with them {a_no['said']} of {a_no['objects']} ({cp_videos:.2f}, {cp_objects:.2f})")
    d_yes = num(got[("beat", "named", "bird", "are", D)])
    check(d_yes["rate"] == 0.8 and d_yes["videos"] == 11 and d_yes["lo"] < T.clopper_pearson(40, 50)[0] - 0.3,
          "one video of 40 birds that all say it, beside ten of one that do not: 80 %, but resampled by video its interval "
          "reaches far below the 66 % that 50 objects would give", f"{d_yes['lo']:.2f}-{d_yes['hi']:.2f}")
    same = [k for k in got if k[4] != "all" and k[4] != C]
    check(same and all((got[k]["lo"], got[k]["hi"]) == (more[k]["lo"], more[k]["hi"]) for k in same)
          and ("beat", "named", "bird", "are", C) in more and ("beat", "named", "bird", "are", C) not in got,
          "each row's interval is its own: birds added in another cell move no other cell's interval (each row's resampling "
          "seeded by its own key)", f"{len(same)} rows the same")
    drawn = {}
    for k, r in got.items():
        r = dict(r)
        for f in ("videos", "objects", "said"):
            r[f] = int(r[f])
        for f in ("rate", "lo", "hi"):
            r[f] = float(r[f])
        drawn[k] = r
    c_no = cells.rate("beat", "named", "not", (0, 0, 0), drawn)
    a_none = cells.rate("beat", "named", "are", (1, 2, 2), drawn)
    check(c_no is None and cells.count("beat", "named", "not", (0, 0, 0), drawn) == (5, 20)
          and cells.side_said(c_no, (5, 20)) == "too few to say: 5 videos" and a_none is None
          and cells.side_said(a_none, cells.count("beat", "named", "are", (1, 2, 2), drawn)) == "none measured"
          and cells.rate("beat", "named", "not", (1, 2, 2), drawn)["said"] == 3,
          "a side of 5 videos has no rate (too few to say), and a cell with no birds says none measured, its neighbor's "
          "birds borrowed by no one")

    # MIN_VIDEOS is the number its stated rule sets on the table's own sides, read again from the curve written
    import calibrate as CAL
    curve, said = CAL.read_curve(ROOT / "tools" / "cells" / "min_videos.tsv")
    honest = CAL.least(curve, width=None)
    check(cells.MIN_VIDEOS == said == CAL.least(curve) and honest is not None and honest <= said
          and float(next(r["width"] for r in curve if int(r["videos"]) == said)) < CAL.WIDTH
          <= float(next(r["width"] for r in curve if int(r["videos"]) == said - 1)),
          f"MIN_VIDEOS ({cells.MIN_VIDEOS}) is the number its rule sets: from it on, the 95 % interval holds the true share "
          f"at least {CAL.RATE * 100:.0f} % of the time (from {honest} videos) and is narrower than {CAL.WIDTH * 100:.0f} "
          "points on the median side (tools/cells/min_videos.tsv)")
    zero = dict(drawn[("beat", "named", "bird", "not", A)], said=0, rate=0.0, lo=0.0, hi=T.clopper_pearson(0, 12)[1])
    check(cells.side_said(drawn[("beat", "named", "bird", "are", A)], (20, 40)).startswith("24 of 40: 60 % (")
          and cells.side_said(drawn[("beat", "named", "bird", "are", A)], (20, 40)).endswith(", from 20 videos)")
          and cells.side_said(drawn[("beat", "named", "bird", "not", A)], (17, 41)).startswith("5 of 41: 12 % (")
          and "(at most 26 %, from 17 videos)" in cells.side_said(zero, (12, 36)),
          "each side in words: the count, the share, and its range over the videos (at most a bound where none got it)",
          cells.side_said(drawn[("beat", "named", "bird", "are", A)], (20, 40)))

    # a drawn case in cell A: its section, its rates in run --json's words, and nothing decided by them
    c = report.Case("t", "/tmp/x.mp4")
    c.clip = dict(width=1920, height=1080, fps=30.0, fps_exact="30", n0=1, n1=60)
    c.add("track", {"frames": 60}, fields=dict(frames=60, object_size_px=9.0, object_size_from="marks"))
    c.add("verify", {"frames": 60}, fields=dict(frames=60, detected=60, contrast_dn=dict(median=101.0, minimum=60.0)))
    c.add("groups", {"several": "no"}, fields=dict(several=False))           # "A single object: Yes"
    c.add("tether", {"finding": "none"}, fields=dict(finding=True, r_max=40))  # "Something moves with it: No"
    said_here = cells.words_of(c)
    check(cells.cell_of(cells.axes(c)) == (1, 1, 2), "a drawn case lies in its cell by its record: 9 px, a contrast of 101, 30 frames a second")
    plant = {}
    for i, (row, answer) in enumerate(said_here):
        for truth in cells.ROWS[row][:1]:
            plant[(row, answer, truth, "are", A)] = dict(population="birds", videos=20, objects=40, said=24, rate=0.6, lo=0.45, hi=0.74)
            plant[(row, answer, truth, "not", A)] = dict(population="drones", videos=4, objects=9, said=1, rate=0.11, lo=0.0, hi=0.4)
            plant[(row, answer, truth, "not", B)] = dict(population="drones", videos=30, objects=30, said=3, rate=0.1, lo=0.0, hi=0.2)
    look = cells.lookup(c, plant)
    before = (c.conclusion(), json.dumps(c.checklist(), sort_keys=True, default=str))
    orig = cells.table
    try:
        cells.table = lambda: plant
        md = c.markdown()
        rates = c.cell_rates()
        during = (c.conclusion(), json.dumps(c.checklist(), sort_keys=True, default=str))
        cells.table = lambda: {}
        md_none = c.markdown()
    finally:
        cells.table = orig
    sides = lambda r: {sd["side"]: sd for sd in r["sides"]}
    check(bool(said_here) and len(look["rows"]) == len(said_here)
          and all(sides(r)["are"]["rate"]["said"] == 24 and sides(r)["not"]["rate"] is None for r in look["rows"])
          and all(sides(r)["not"]["said"] == "too few to say: 4 videos" and sides(r)["are"]["said"].startswith("24 of 40")
                  and sides(r)["are"]["who"] == cells.TRUTHS[r["truth"]][0] for r in look["rows"])
          and rates["key"] == A and rates["rows"] == look["rows"],
          "the drawn case's answers get their own cell's rates, its 4 videos of drones too few to say, the neighboring cell's "
          "30 not borrowed", "; ".join(r["answer_said"] for r in look["rows"]))
    yes, no = cells.TRUTHS[look["rows"][0]["truth"]]
    check("## How often known objects get these answers" in md and f"| {yes} | 24 of 40: 60 % (45 to 74 %, from 20 videos) |" in md
          and "This object is 8 to 13 pixels long, 80 to 120 brightness levels from its surroundings, and filmed at 27 to 35 "
              "frames a second." in md
          and f"| {look['rows'][0]['answer_said']} | {yes} |" in md and f"| {no} | too few to say: 4 videos |" in md,
          "the report's section places the object in its cell and gives each answer beside both kinds of known object")
    check(before == during and "How often known objects" in md_none
          and md_none.count("| known objects of either kind | none measured |") == len(look["rows"]),
          "the conclusion and the checklist are the same with the rates or without them: the rates decide nothing (with none, "
          "each answer says in one line that no known object of either kind was measured)")

    # "Beats like a bird" is the beat's "named": said once, as the label
    words = cells.words_of
    try:
        cells.words_of = lambda case: [("label", report.BIRD), ("beat", "named"), ("camera", "Yes")]
        once = cells.lookup(c, {})
    finally:
        cells.words_of = words
    check([(r["row"], r["answer"]) for r in once["rows"]] == [("label", report.BIRD), ("camera", "Yes")]
          and once["rows"][0]["answer_said"] == "Beats like a bird (the conclusion)",
          "the label \"Beats like a bird\" and the beat's \"named\" are one answer: the table gives it once, as the label")

    # the package's table, where it is built: whole, consistent and private by construction
    tab = cells.table()
    if not tab:
        print(f"  SKIP  {cells.TABLE.name} is not built in this tree")
        SKIP.append("the package's rates table")
        return
    ok = all(0 <= r["said"] <= r["objects"] and r["videos"] <= r["objects"] and r["lo"] - 1e-9 <= r["rate"] <= r["hi"] + 1e-9
             and r["side"] in ("are", "not") and (r["cell"] == "all" or len(r["cell"].split(",")) == 3) for r in tab.values())
    names = {"sphere-", "hideout-", "wildhorse-", "cam-"}         # the triangulated objects' clips: none may be named
    check(ok and set(cells.COLUMNS) == set(next(iter(tab.values()))) and not any(n in str(r).lower() for r in tab.values() for n in names),
          f"the package's table: {len(tab)} rows, every count, share and interval consistent, no clip, object or site named")


def main():
    global ONLY
    if "--only" in sys.argv:
        ONLY = set(sys.argv[sys.argv.index("--only") + 1].split(","))
        print(f"the saved controls judged in this run: {', '.join(sorted(ONLY))} (the rest are not)")
    test_bounds()
    test_saved_controls()
    test_sample_against_the_table()
    test_rates_of_record()
    test_golden_classified()
    test_exotica()
    test_holdout_ledger()
    test_find_bench()
    test_find_movers_list()
    test_find_replay()
    test_known_answers()
    test_known_answers_rank()
    test_known_set()
    test_known_answers_class()
    test_rotor_record()
    test_cells()
    print(f"\n{len(PASS)} PASS, {len(FAIL)} FAIL, {len(SKIP)} SKIP")
    if FAIL:
        print(f"{len(FAIL)} FAILED: {', '.join(FAIL)}")
    else:
        print("ALL PASS" + (f" ({len(SKIP)} skipped: {', '.join(SKIP)})" if SKIP else ""))
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
