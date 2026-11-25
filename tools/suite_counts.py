#!/usr/bin/env python3
"""Each suite's PASS and SKIP counts in a test job's logs, set against the counts of record (tools/suite_counts.tsv).

    python3 tools/suite_counts.py LOGS JOB             # compare: exit 1 where a suite made fewer checks or skipped more
    python3 tools/suite_counts.py LOGS JOB --note      # compare and say so, but never fail
    python3 tools/suite_counts.py LOGS JOB --update    # write this run's counts as the counts of record

LOGS is the folder of a job's logs, named test_NAME_JOB.log, or test_NAME_pKofN_JOB.log for part K of N of a suite
(`tests/NAME.py --part K/N`), whose parts are added up. tools/suites.sbatch calls this at its end, and so do the
side-by-side lanes.

Why (the maintainer, 2026-11-23: "Compare counts automatically"): "ALL SUITES PASS" only says that no check failed. A
suite whose checks were skipped passes too. Twice a job passed that way and a person had to read the counts to see it:
no window was opened (2026-11-10), and the reference data was not found (2026-11-23). A count below the record, or a
skip above it, now fails the job and names the suite.

More checks than the record is not a failure: a change that adds checks says so here, and its commit writes the new
counts (--update). With --note nothing fails: for a run where the counts differ by design -- no reference data on the
machine, or a graphics card given to the job (test_gpu then makes more checks).

Only the standard library, so that it runs wherever the suites do.
"""
import re
import sys
from pathlib import Path

RECORD = Path(__file__).with_name("suite_counts.tsv")


def record(path=RECORD):
    """{suite: (pass, skip)} and the file's comment lines, from the counts of record."""
    counts, notes = {}, []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            notes.append(line)
        elif line.strip() and not line.startswith("suite\t"):
            name, passed, skipped = line.split("\t")
            counts[name] = (int(passed), int(skipped))
    return counts, notes


def counted(logs, job):
    """{suite: [pass, fail, skip, parts seen, parts there should be]} from a job's logs, a suite's parts added up."""
    got = {}
    for log in sorted(Path(logs).glob(f"test_*_{job}.log"), key=lambda p: p.name):
        m = re.fullmatch(rf"(test_[a-z0-9_]+?)(?:_p(\d+)of(\d+))?_{re.escape(str(job))}\.log", log.name)
        if not m:
            continue
        text = log.read_text(encoding="utf-8", errors="replace").splitlines()
        row = got.setdefault(m.group(1), [0, 0, 0, 0, int(m.group(3) or 1)])
        for i, word in enumerate(("  PASS", "  FAIL", "  SKIP")):      # as the jobs count them: grep -c
            row[i] += sum(word in line for line in text)
        row[3] += 1
    return got


def compare(got, want):
    """(lines to print, how many suites fell short): a suite falls short where it made fewer checks than the record,
    skipped more, or ran only some of its parts."""
    lines, short = [], 0
    for name in sorted(set(got) | set(want)):
        if name not in got:
            continue                                  # not run in this job (test_golden without the footage asked for)
        p, f, s, parts, of = got[name]
        if name not in want:
            lines.append(f"   {name}: {p} PASS, {s} SKIP -- not in the counts of record (a new suite: --update)")
            continue
        wp, ws = want[name]
        said = []
        if parts < of:
            said.append(f"only {parts} of its {of} parts ran")
        if p < wp:
            said.append(f"{p} PASS for {wp}: {wp - p} FEWER")
        elif p > wp:
            said.append(f"{p} PASS for {wp}: {p - wp} more (new checks: --update)")
        if s > ws:
            said.append(f"{s} SKIP for {ws}: {s - ws} MORE")
        elif s < ws:
            said.append(f"{s} SKIP for {ws}: {ws - s} fewer (--update)")
        if said:
            lines.append(f"   {name}: " + "; ".join(said))
            short += parts < of or p < wp or s > ws
    return lines, short


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    flags = {a for a in argv if a.startswith("--")}
    rest = [a for a in argv if not a.startswith("--")]
    if len(rest) != 2 or flags - {"--note", "--update"}:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    logs, job = rest
    got = counted(logs, job)
    if not got:
        print(f"== counts: no suite's log for job {job} in {logs}")
        return 0 if "--note" in flags else 1
    if "--update" in flags:
        want, notes = record()
        want.update({name: (row[0], row[2]) for name, row in got.items()})
        body = "\n".join(notes + ["suite\tpass\tskip"] + [f"{n}\t{p}\t{s}" for n, (p, s) in sorted(want.items())]) + "\n"
        RECORD.write_text(body, encoding="utf-8")
        print(f"== counts of record written from job {job}: {len(got)} suites, {sum(r[0] for r in got.values()):,} PASS")
        return 0
    want, _ = record()
    lines, short = compare(got, want)
    ran = [n for n in got if n in want]
    total = f"{len(got)} suites, {sum(r[0] for r in got.values()):,} PASS and {sum(r[2] for r in got.values())} SKIP"
    of = f"{sum(want[n][0] for n in ran):,} and {sum(want[n][1] for n in ran)} on record for them"
    print(f"== counts against the record (tools/suite_counts.tsv): {total}; {of}")
    for line in lines:
        print(line)
    missing = sorted(set(want) - set(got))
    if missing:
        print(f"   not run in this job: {', '.join(missing)}")
    if short and "--note" in flags:
        print(f"   {short} suite{'s' if short != 1 else ''} below the record: said, not failed (--note)")
    elif short:
        print(f"   COUNTS BELOW THE RECORD in {short} suite{'s' if short != 1 else ''}: checks were skipped or did not run")
    elif not lines:
        print("   every suite as recorded")
    return 1 if short and "--note" not in flags else 0


if __name__ == "__main__":
    sys.exit(main())
