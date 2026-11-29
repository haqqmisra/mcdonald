# Contributing to mcdonald

Thank you for helping. **mcdonald** is maintained by Jacob Haqq Misra, who reviews every change
and makes the release decisions.

**mcdonald** is free and open source. To support its development, you can [donate to the mcDonald UAP Toolkit](https://www.zeffy.com/en-US/donation-form/project-janus-mcdonald-uap-toolkit) through Blue Marble Space, a 501(c)(3) nonprofit. Donations are tax-deductible as allowed by law.

## Reporting a problem or asking a question

Open an issue at <https://github.com/haqqmisra/mcdonald/issues>. Please include:

- the output of `mcdonald --version` and your operating system;
- the command you ran, or the steps in the window, and what it printed;
- the video, if it is public (a PURSUE record id such as `PR144` is enough).

A result you think is wrong is a bug report too. Say which number, what you expected, and why.

## Suggesting a change

1. Open an issue first for anything larger than a small fix, so we can agree on the approach.
2. Fork the repository, make the change on a branch, and open a pull request.
3. Run the suites that need no video data before you send it:

   ```bash
   pip install -e ".[gui,dev]"
   python tests/test_reduction.py
   python tests/test_published.py
   python tests/test_tether.py
   python tests/test_cli.py
   python tests/test_measurement.py
   python tests/test_gui.py
   ```

   [README-technical.md](README-technical.md) says what each suite checks.
   `tests/test_golden.py` needs the PURSUE videos and is run by the maintainer.

Ground rules for changes:

- **No number may change silently.** If a change moves a published or golden number, say so in
  the pull request and explain why the new number is right.
- **"Can't tell" is an answer.** A test that cannot decide a question must say so (in the code, `NO POWER`).
  It must never return a number the footage cannot support.
- Write what people read for an educated reader outside the field. That covers the window, the report and
  these pages. Use the words such a reader knows, in sentences of about 15 to 20 words. Define each of the
  field's own terms once, where it first appears, and call what was tracked "the object".

## Releases

The version is written once, in `src/mcdonald/__init__.py`. A release adds an entry to
[CHANGELOG.md](CHANGELOG.md), and sets the version and date in [CITATION.cff](CITATION.cff) and in the
status lines of both READMEs. `tests/test_reduction.py` fails until all four agree. The release then
pushes a tag `vX.Y.Z` matching that version, which publishes it to PyPI.

Before the tag, the maintainer runs every suite with the reference data, each exercise page as its page
writes it, and the suites on a Mac and on Windows (`.github/workflows/platforms.yml`). Two rules hold the
test job itself. With `golden`, `tools/suites.sbatch` stops at once if it cannot find the reference data,
because a suite that skips its checks still passes. And every run sets each suite's PASS and SKIP counts
against the counts of record (`tools/suite_counts.py`, `tools/suite_counts.tsv`) and fails below them. A
change that adds checks writes the new counts in the same commit (`tools/suite_counts.py LOGS JOB --update`).

## Use of AI tools

mcdonald is developed with an AI coding agent (Claude Code). Commits made with its help say so
in a `Co-Authored-By` line. The maintainer reviews every change and makes the design decisions.
AI-assisted contributions are welcome on the same terms: say so in the pull request, and make
sure you have read and tested what you send.

## Conduct

Be courteous and keep to the evidence. This subject draws strong views; disagreements about a
video are settled by measurements anyone can repeat.
