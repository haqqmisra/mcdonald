"""Do the scripts in tools/perbeat_rows build the rows that mcdonald ships, and the numbers the PR169 note printed?

The added species (src/mcdonald/bird_beat_table_added.csv) are built by tools/perbeat_rows/join_tables.py from the
transcribed tables and from Protocol S1 as parsed to CSV. The answer known beforehand is the shipped file itself: the
rebuild must give it back row for row. The note's reference set (data.py) must give back the 48 numbers the note
printed (check_note.py), and Protocol S1's species file must give back the table's 86 airspeeds and spans.

    python3 tests/test_perbeat_rows.py        # or: pytest tests/

Standard library and numpy only; no PDF and no video needed.
"""
import csv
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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print(f"\n{'ALL PASS' if not FAIL else f'{len(FAIL)} FAILED: ' + ', '.join(FAIL)}")
    sys.exit(1 if FAIL else 0)
