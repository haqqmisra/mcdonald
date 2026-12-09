"""Do the scripts in tools/perbeat_rows build the rows that mcdonald ships, and the numbers the PR169 note printed?

The added species (src/mcdonald/bird_beat_table_added.csv) are built by tools/perbeat_rows/join_tables.py from the
transcribed tables and from Protocol S1 as parsed to CSV. The answer known beforehand is the shipped file itself: the
rebuild must give it back row for row. The note's reference set (data.py) must give back the 48 numbers the note
printed (check_note.py), and Protocol S1's species file must give back the table's 86 airspeeds and spans.

Two guards against the slips the review of pull request #2 found. One bird under two names: every pair of names whose
species parts share a stem (Egretta alba and Casmerodius albus) must be one a person has looked at and recorded below.
A number typed into the file's header: each must be what the rows give.

    python3 tests/test_perbeat_rows.py        # or: pytest tests/

Standard library and numpy only; no PDF and no video needed.
"""
import csv
import re
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROWS = ROOT / "tools" / "perbeat_rows"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROWS))

from mcdonald import perbeat  # noqa: E402

FAIL = []


def check(cond, label, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {label}{'  ' + detail if detail else ''}")
    if not cond:
        FAIL.append(label)
    return cond


def run(script):
    return subprocess.run([sys.executable, str(ROWS / script)], capture_output=True, text=True, cwd=ROOT)


def test_the_join_rebuilds_the_added_species():
    print("the join rebuilds bird_beat_table_added.csv")
    got = run("join_tables.py")
    check(got.returncode == 0 and "the rows agree with" in got.stdout,
          "join_tables.py gives back the shipped file's 49 rows, value for value", got.stdout.strip().splitlines()[-1])
    with open(ROWS / "join_report.csv", encoding="utf-8") as fh:
        report = list(csv.DictReader(fh))
    outcomes = [r["outcome"].split(" (")[0].split(":")[0] for r in report]
    added, kept = outcomes.count("added"), outcomes.count("in mcdonald's table")
    check(added == 49 and kept == 62, "of the note's species, 49 added and 62 kept as the table has them",
          f"{added}, {kept}")


def test_protocol_s1_gives_the_tables_rows():
    print("Protocol S1, as parsed, gives back the table's airspeeds and spans")
    with open(ROWS / "alerstam_2007_species.csv", encoding="utf-8") as fh:
        s1 = {r["species"]: r for r in csv.DictReader(fh)}
    with open(ROWS / "alerstam_2007_S1.csv", encoding="utf-8") as fh:
        printed = list(csv.DictReader(fh))
    check(len(printed) == 166 and len(s1) == 138, "166 printed rows, 138 species", f"{len(printed)}, {len(s1)}")
    table = perbeat.species()
    agree = [r for r in table if r["species"] in s1
             and abs(float(s1[r["species"]]["airspeed_m_s"]) - r["airspeed_m_s"]) < 0.006
             and abs(float(s1[r["species"]]["span_m"]) - r["span_m"]) < 1e-9]
    check(len(agree) == 86, "all 86 of the table's species, airspeed and span", f"{len(agree)} of {len(table)}")


def test_the_note_numbers():
    print("the PR169 note's reference set gives back the note's numbers")
    got = run("check_note.py")
    check(got.returncode == 0 and "48 of 48" in got.stdout, "check_note.py: 48 of 48 printed numbers",
          got.stdout.strip().splitlines()[-1])
    with open(ROWS / "reference_by_study.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    check(len(rows) == 129, "reference_by_study.csv: 129 rows, one per species and study", f"{len(rows)}")


# Every pair of names whose species parts share a stem, among the joined table and Protocol S1, as a person decided it.
# "same" pairs are one bird, matched by ALERSTAM_NAME in join_tables.py; "apart" pairs are different birds.
REVIEWED = {
    ("Casmerodius albus", "Egretta alba"): "same",
    ("Hirundo rupestris", "Ptyonoprogne rupestris"): "same",
    ("Aquila pomarina", "Stercorarius pomarinus"): "apart",
    ("Ardea occidentalis", "Pelecanus occidentalis"): "apart",
    ("Caprimulgus ruficollis", "Corvus ruficollis"): "apart",
    ("Casmerodius albus", "Eudocimus albus"): "apart",
    ("Casmerodius albus", "Motacilla alba"): "apart",
    ("Ciconia nigra", "Melanitta nigra"): "apart",
    ("Egretta alba", "Eudocimus albus"): "apart",
    ("Egretta alba", "Motacilla alba"): "apart",
    ("Eudocimus albus", "Motacilla alba"): "apart",
    ("Fratercula arctica", "Gavia arctica"): "apart",
    ("Larus fuscus", "Melanitta fusca"): "apart",
}


def stem(name):
    return re.sub(r"(us|um|a|is|e|os)$", "", name.split()[1])


def test_one_bird_under_two_names():
    print("one bird under two names")
    joined = [row["species"] for row in perbeat.joined()]
    with open(ROWS / "alerstam_2007_species.csv", encoding="utf-8") as fh:
        s1 = [r["species"] for r in csv.DictReader(fh)]
    found = {tuple(sorted((a, b))) for a in joined for b in set(joined + s1) if a != b and stem(a) == stem(b)}
    check(found == set(REVIEWED), "every pair of names sharing a stem has been looked at by a person",
          "new: " + "; ".join(" / ".join(q) for q in sorted(found - set(REVIEWED))) if found - set(REVIEWED) else "")
    from join_tables import ALERSTAM_NAME
    same = [q for q, v in REVIEWED.items() if v == "same"]
    check(all(ALERSTAM_NAME.get(a) == b or ALERSTAM_NAME.get(b) == a for a, b in same)
          and not any(a in joined and b in joined for a, b in same),
          "the pairs that are one bird are matched by the join, and only one of each is a row")
    check(len({n.split()[0] + " " + n.split()[1] for n in joined}) == len(joined), "every row is a species, named in two words, and none comes twice")


def test_the_headers_numbers():
    print("the numbers typed into the header of bird_beat_table_added.csv")
    with open(perbeat.ADDED, encoding="utf-8") as fh:
        text = " ".join(l[1:].strip() for l in fh if l.startswith("#"))
    added = perbeat.species(perbeat.ADDED)

    def med(rows):
        return round(float(statistics.median(perbeat.spans_per_beat(rows))), 2)

    p90 = [r for r in added if r["beat_source"] == "P90"]
    p96 = [r for r in added if r["beat_source"] == "P96"]
    ef = [r for r in p90 if r["flap_glide"] in ("E", "F")]
    big96 = sorted(p96, key=lambda r: -r["span_m"])[:3]
    words = {"Eight": 8, "nine": 9}
    said = re.search(r"(\w+) of the (\w+) E and F birds are \"continuous\"", text)
    check(said and (words.get(said[1]), words.get(said[2])) == (sum(r["flight"] == "continuous" for r in ef), len(ef)),
          "eight of the nine E and F birds are continuous")
    said = re.search(r"median ratio (\d+\.\d+), against (\d+\.\d+) for his A and B", text)
    got = (med(ef), med([r for r in p90 if r["flap_glide"] in ("A", "B")]))
    check(said and (float(said[1]), float(said[2])) == got, "E and F against A and B", f"{got}")
    said = re.search(r"read as low, (\d+\.\d+) to (\d+\.\d+)", text)
    r96 = perbeat.spans_per_beat(big96)
    check(said and (float(said[1]), float(said[2])) == (round(min(r96), 2), round(max(r96), 2)),
          "the 1996 paper's three largest birds", f"{min(r96):.2f} to {max(r96):.2f}")
    said = re.search(r"median (\d+\.\d+) for his 1990 birds in this file, (\d+\.\d+) for 1996", text)
    check(said and (float(said[1]), float(said[2])) == (med(p90), med(p96)), "the 1990 and 1996 medians",
          f"{med(p90)}, {med(p96)}")
    said = re.search(r"leaves out the other (\d+)", text)
    bb = [r for r in added if r["beat_source"] == "B"]
    check(said and int(said[1]) == sum(r["bb_status"] != "M" for r in bb), "Protocol S1 leaves out the other 15")
    said = re.search(r"^ *Birds added to bird_beat_table.csv: (\d+) species", text)
    check(said and int(said[1]) == len(added), "49 species", f"{len(added)}")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{'ALL PASS' if not FAIL else f'{len(FAIL)} FAILED: ' + ', '.join(FAIL)}")
    sys.exit(1 if FAIL else 0)
