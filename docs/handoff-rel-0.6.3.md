# 0.6.3: ready for the tag (handoff, 2026-12-08)

Made by the coordinator of the catalog remake round (session "mcDonald development"; round folder
/scratch/mcdonald/round-remake-2026-12-07). Jacob's word, 2026-12-08: "Release 0.6.3". What is in 0.6.3 is the
CHANGELOG's "## 0.6.3 (2026-12-08)" section; ROADMAP's line says it in one sentence.

## What it holds

- **WS9, a defect in every release since 0.6.0.** With no cap on the objects measured (the default), `mcdonald batch`
  put every object on the list of those past the cap as well as measuring it. No number moved, but each run said "the
  first N are measured, N listed", and each case file "The first None were measured and N more are listed" (all 111
  case files of the catalog's run of 2026-12-04). One line in `batch._unit`'s step 4; the same fix is on dev-0.7
  (02762718), ported here by hand because that commit also carries the batch's rule 5.
- **Main's two commits since 0.6.2:** the shared file's card stays inside the window's right column, and it names each
  conclusion once (1b8256a3, 2ffc6f28); and the website's home page item on the "Cygnus" music video (2c81861d, already
  on origin/main).

## The head and its tests of record

- **Head for the tag:** the latest commit on branch `rel-0.6.3` (worktree /hugespace/models/mcdonald-rel063), the one
  that adds this file. It is main 2ffc6f28 plus the fix, the version and its day, and this file, so main fast-forwards
  to it.
- **Code:** f547209b's, with `__released__` set to 2026-12-08 in 36de6a2e. The version 0.6.3 and its day 2026-12-08 are
  in __init__ (`__version__`, `__released__`), CITATION.cff, both READMEs' status lines, the CHANGELOG's heading and
  ROADMAP's line. CITATION.cff keeps 0.6.2's version DOI until Zenodo gives 0.6.3's.
- **The fix's own check:** test_batch +1 (98). On the fix: 98 PASS (merlin 90403). On a whole tree of main 2ffc6f28
  with only the new test: 97 PASS, and that check FAILs (merlin 90411: "the first 1 are measured, 1 listed"; "first
  None" in the case file).
- **arthur's release test** on f547209b (run 20261208-092959-rel-0.6.3-f547209b):
  - the four exercise pages PASS (4, 5, 5, 16);
  - test_golden 318 PASS;
  - the lanes: 36 suites, every one as recorded except test_reduction, 817 of 819. Its two FAILs were the day: CITATION
    and the CHANGELOG said 2026-12-08 and `__released__` still said 2026-12-07. Fixed in 36de6a2e.
  - On 36de6a2e, test_reduction, test_published and test_cli again (as 0.6.2 did after its day moved): test_reduction 819, test_published 32 and test_cli 184 PASS, each its count of record (merlin 90496-90498, the whole tree). So every suite of the release run is as recorded.
  - `~/.claude/skills/harvard/scripts/mcdonald-test --show 20261208-092959-rel-0.6.3-f547209b`.
- **CI** (Windows, Mac): not run for this release. The change is one line of batch.py, a test, and words. The
  workflows run on main's push.

## Jacob's steps

The tag, main and PyPI (yours), with no window open on main's checkout:

    cd /hugespace/models/mcdonald
    git merge --ff-only rel-0.6.3 && git push origin main
    git tag -a v0.6.3 -m "mcdonald 0.6.3" && git push origin v0.6.3
    gh release create v0.6.3 --title 0.6.3 --notes-file <(awk '/^## 0.6.3/{f=1} /^## 0.6.2/{f=0} f' CHANGELOG.md)

The tag starts PyPI's publish and the website. The GitHub release starts Zenodo's version DOI, which then goes into
CITATION.cff (as 1f0bbee6 did for 0.6.2). If 0.6.3 goes out on a day other than 2026-12-08, move the day in its four
places first: `__released__`, CITATION.cff's `date-released`, the CHANGELOG's heading and ROADMAP's line.

After the tag, dev-0.7 takes main in at its next merge. It holds WS9's fix already, so only the version lines and
this file differ.
