# 0.6.2: ready for the tag (handoff, 2026-12-07)

Made by the round's coordinator (session mcdonald-e0; round folder /scratch/mcdonald/round-062-2026-12-04). What is
in 0.6.2 is the CHANGELOG's "## 0.6.2 (2026-12-07)" section; ROADMAP's line says it in one sentence.

## The head and its tests of record

- **Head for the tag:** the latest commit on branch `rel-0.6.2` (worktree /hugespace/models/mcdonald-rel062), the one
  that updates this file after d50622d. d50622d merged main (8c3576d = origin/main since 2026-12-07: the JAIS citation
  and the website's Analytics, docs and site only), so main fast-forwards to it and the site built from the tag keeps
  the cookie banner and Analytics.
- **Code:** ac1b672's. After it come only the version (0.6.2), its day (2026-12-07 since the commit after d50622d's handoff; 2026-12-06 before) in __init__, CITATION.cff, the
  CHANGELOG's heading and ROADMAP's line, both READMEs' status lines (deb2a12, 2c7e1e9), and this file.
- **arthur's release test** on 2c7e1e9 (run 20261206-094428-rel-0.6.2-2c7e1e9a): ALL SUITES PASS, 5,901 PASS and 2 SKIP
  against 5,901 and 2 on record (36 suites); golden 318 PASS; the four exercise pages PASS (4, 5, 5, 16).
  `~/.claude/skills/harvard/scripts/mcdonald-test --show 20261206-094428-rel-0.6.2-2c7e1e9a`.
- **CI** on tree b4f9ff8 (5d1d327 = ac1b672's code): Windows runs 171 (WG8's check without and with the fix, then
  test_gui three times) and 172 (every suite), Mac run 173 (every suite; the homebrew window opened).
- The evening test of 2026-12-05 (run 20261205-175036) did not finish: arthur was overloaded and both jobs reached
  their time limits. It is not a result.

## What changed late, for the record

- **2026-12-07, the day moved to 2026-12-07** in __init__, CITATION.cff, the CHANGELOG's heading and ROADMAP's line
  (Jacob: release today); test_reduction, test_published and test_cli rerun on it.
- **2026-12-07, after the tests of record:** main's four docs/site commits merged in (d50622d; no package code or test
  changed; test_reduction 819 and test_published 32 PASS on it, as on record, arthur srun 2026-12-07). install_062.sh fixed: a check written `cmd && echo` did not
  stop the script under `set -e`, so a changed staged file would have been installed; every check now stops it with
  "nothing installed" (tested on a copy of the data tree, good and with one file changed).

- **CP8 on the Mac runner** (8bc0e6c, tests only): the Mac CI run 166 failed the Record page's view check (12.0
  pictures a second against 15). macOS on the CI machines gathers timers, and the test pattern's frames come out in
  bursts; the checks now time the computer's own sleeps (method 136). A camera on a Mac is untested: IDEAS CP9, a
  check for a Mac tester.
- **WG8** (5d1d327): Windows run 170 failed test_gui when the window closed while its link thread still wrote a track
  strip into the window's temporary folder. The close now waits for the thread (at most 5 s) and never fails for a
  folder (method 138).

## Jacob's steps

1. **The staged data** (your answers R1 (a) and CO8 (a): installed at the release). No sudo:

       bash /scratch/mcdonald/round-062-2026-12-04/coord/install_062.sh rank      # rank_controls.tsv + the standing class (private)
       bash /scratch/mcdonald/round-062-2026-12-04/coord/install_062.sh planted   # the planted record, 6.7 GB; needs the Cannon login

   The script checks the staged sha256, keeps the replaced files, installs, and updates the data folder's SHA256SUMS
   line for rank_controls.tsv. The two READMEs' paragraphs and the Cannon copies of the rank tables follow on your word.
   Nothing in the package reads these files, so the tag does not wait for them.

2. **The tag, main and PyPI** (yours), with no window open on main's checkout:

       cd /hugespace/models/mcdonald
       git merge --ff-only rel-0.6.2 && git push origin main
       git tag -a v0.6.2 -m "mcdonald 0.6.2" && git push origin v0.6.2
       gh release create v0.6.2 --title 0.6.2 --notes-file <(awk '/^## 0.6.2/{f=1} /^## 0.6.1/{f=0} f' CHANGELOG.md)

   The tag starts PyPI's publish and the site; the GitHub release starts Zenodo's version DOI, which then goes into
   CITATION.cff (as dbaf285 did for 0.6.1). If 0.6.2 goes out on a day other than 2026-12-07, move the date in the
   four places first (as 2c7e1e9 did).

3. **After the tag**, tell session mcdonald-e0: it merges v0.6.2 into dev-0.7 and adds the version DOI.

## Still running, not part of the tag

- **SkyBench's row for Find 0.6.2** (the held-out third read once, your answer F3): every clip ran on 2026-12-05
  night, but arthur's overload doubled the CPU time, so the whole row is being run again for honest CPU-s. Its folder
  will be skybench's `results/<date>_find-0.6.2/`, from a wheel of b53d55b (Find's code the same as the tag's). The
  visible reading comes to you when it is scored.
- **The catalog's final staging** (0.7, dev-0.7): waits on the Cannon login, PR27 and PR084.
