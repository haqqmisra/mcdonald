# 0.6.3: ready for the tag (handoff, 2026-12-08; made again 2026-12-19)

**The hold of 2026-12-29 is lifted:** the maintainer had 0.6.3 wait for the fix of Follow's edge-mark defect (IDEAS EM1 and
EM2). It is in, and the release tests passed again with it.

Made by the coordinator of the catalog remake round (session "mcDonald development"; round folder
/scratch/mcdonald/round-remake-2026-12-07). Jacob's word, 2026-12-08: "Release 0.6.3"; and on 2026-12-19, as main had
gained the folding cards since: release the fix with the fold. What is in 0.6.3 is the CHANGELOG's
"## 0.6.3 (2026-12-30)" section; ROADMAP's line says it in one sentence.

## What it holds

- **WS9, a defect in every release since 0.6.0.** With no cap on the objects measured (the default), `mcdonald batch`
  put every object on the list of those past the cap as well as measuring it. No number moved, but each run said "the
  first N are measured, N listed", and each case file "The first None were measured and N more are listed" (all 111
  case files of the catalog's run of 2026-12-04). One line in `batch._unit`'s step 4; the same fix is on dev-0.7
  (02762718), ported here by hand because that commit also carries the batch's rule 5.
- **Follow's edge-mark defect (EM1, EM2; a50c7abc), in 0.6.2 and before.** One end mark within 15 px of the picture's edge and
  nothing was linked. 90a878c3 of the 0.7 line, ported by hand; method section 196; test_measurement +12 (873).
- **Main's two commits since 0.6.2:** the shared file's card stays inside the window's right column, and it names each
  conclusion once (1b8256a3, 2ffc6f28); and the website's home page item on the "Cygnus" music video (2c81861d, already
  on origin/main).
- **The promotional video on the home page** (ad90cc9b, published alone on origin/main on 2026-12-22 at the
  maintainer's word, the site rebuilt from main then; merged here as 3c55bce1 so the tag's site build keeps it). The
  card fold and the commits before it are still not on origin/main: the push below adds them.
- **Main's card fold (c9a2d6a2, 2026-12-11):** where a video has three objects or more, each object's report card in
  the window is one line, under a line that counts them.

## The head and its tests of record

- **Head for the tag:** the latest commit on branch `rel-0.6.3` (worktree /hugespace/models/mcdonald-rel063). It merges
  main c9a2d6a2, so main fast-forwards to it.
- **The day** is 2026-12-30 (the maintainer's choice of 2026-12-29) in its four places: `__released__`, CITATION.cff's `date-released`, the CHANGELOG's heading
  and ROADMAP's line. CITATION.cff keeps 0.6.2's version DOI until Zenodo gives 0.6.3's.
- **The fix's own check:** test_batch +1 (98). On the fix: 98 PASS (merlin 90403). On main 2ffc6f28 with only the new
  test: that check FAILs (merlin 90411).
- **The release tests of 2026-12-08** ran on f547209b, before the fold: every suite as recorded once the day agreed in
  its places. They do not cover this head.
- **The release tests of this head's code** (arthur, 2026-12-29, run 20261229-180712-s063-edgemark-a50c7abc; what comes after
  a50c7abc is the day and this kind of text only): 36 suites ALL PASS, 5,925 PASS and 2 SKIP, every suite as recorded;
  test_golden 318 PASS; the four exercise pages PASS (4, 5, 5, 16).
  `~/.claude/skills/harvard/scripts/mcdonald-test --show 20261229-180712-s063-edgemark-a50c7abc`.
- **Mac and Windows: not run yet.** The folding cards are new window code that neither has tried.

## Jacob's steps

The tag, main and PyPI (yours), with no window open on main's checkout:

First, the folding cards on a Mac and on Windows (about 25 minutes; the logs come back on the branch ci-logs):

    cd /hugespace/models/mcdonald
    git push -f origin rel-0.6.3:macos-ci && git push -f origin rel-0.6.3:windows-ci

Then the release:

    git merge --ff-only rel-0.6.3 && git push origin main
    git tag -a v0.6.3 -m "mcdonald 0.6.3" && git push origin v0.6.3
    gh release create v0.6.3 --title 0.6.3 --notes-file <(awk '/^## 0.6.3/{f=1} /^## 0.6.2/{f=0} f' CHANGELOG.md)

The tag starts PyPI's publish and the website. The GitHub release starts Zenodo's version DOI, which then goes into
CITATION.cff (as 1f0bbee6 did for 0.6.2). If 0.6.3 goes out on a day other than 2026-12-30, move the day in its four
places first.

After the tag, dev-0.7 takes main in at its next merge. It holds the fix and the fold already, so only the version
lines and this file differ.
