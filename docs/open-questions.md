# Open questions for the maintainer

ROADMAP decision 14 (2026-11-17): "The questions and changed sentences that wait for the maintainer, now spread over
five handoffs, are gathered in one file, each with its choices and a recommendation, and a release goes out only when
the ones it touches are answered." This is that file. It was first written on 2026-11-28, on the 0.6 line (branch
`rel-0.6`), from every handoff in `docs/` on `main`, `dev-0.6` and `amateur`, and from the open items those handoffs
point to.

- Each question is posed as a multiple choice. The recommendation is marked **(recommended)**. Where the source gave
  no recommendation, the file says so, and any recommendation given is this file's own.
- **Source** names the handoff and its item, where the full argument is.
- **Answer** is filled in when the maintainer answers, with the date. An answered question stays here until the work
  it asks for is done. Then it moves to "Answered and done" at the end.
- New questions go here and not into a handoff. A handoff may still keep its own log of work.
- Not here: what belongs to a manuscript (the manuscripts are the maintainer's), and the questions of the audio paper's
  branch and of the SkyBench benchmark, which their own sessions keep (`docs/handoff-audio-paper.md` on `audio-paper`;
  `analysis/intercomparison/skybench/HANDOFF.md` in the PURSUE analysis repository). Both are listed under
  "Yours to do" below.

## The answers of 2026-11-28 (multiple choice, in this session)

| # | answer | what it sets going |
|---|---|---|
| A1 | "The team is fine with this, they will be co-authors" | the numbers stay; nothing of the Galileo Project's blocks a push |
| A2 | tests 1 and 2; test 3 (item 5) to 0.6.x | item 2 is built for 0.6.0; ROADMAP's 0.6 line changed to say so |
| A3 | **merge `audio-paper` into the 0.6 line before 0.6.0**, when its session says its code is final | 0.6.0 waits for the audio paper's code of record |
| A4 | "I don't see any open mcdonald windows. Please close them and figure out why this happened" | closed; the cause found and fixed (below, "Answered and done") |
| A5 | yes: the session pushes `macos-ci` and `windows-ci` for the runs; tag, `main` and PyPI stay yours | at the candidate |
| A6 | fix KA6 in 0.6.0 | built for 0.6.0 |
| A7 | the stars' card sentences as written | done |
| A8 | AARO's cases first through the new route | built for 0.6.0 |
| A9 | all three read once at 0.6.0 | at the candidate |
| B1 | **KA7 in 0.6.0** | built for 0.6.0 |
| B2 | the score part's runner check at the release | at the candidate |
| B3 | neither follow-up | closed |
| B4 | 0.6.x, in the order 29, 24, AM26 | after 0.6.0 |
| B5 | **`batch` takes Find's join now** | built for 0.6.0 |
| B6 | **both before 0.6.0**: the seam test and the body found in parts | built for 0.6.0 |
| B7 | accept as built | closed |
| B8 | yes: an integrity flag takes the card's sentence | built for 0.6.0 |
| B9 | **G9.2 in 0.6.0** | built for 0.6.0; the case files' remake carries it |
| C1 | `places` | built for 0.6.0; the nine forms shown before the release |
| C2 | **take the blocks' rate** | built for 0.6.0; its changed sentences shown before the release |
| C3 | drafts beside the present words, after 0.6.0 | after 0.6.0 |
| C4 | as recommended | built for 0.6.0 |
| C5 | count again at 0.6.0 | at the candidate |
| C6 | **now, before 0.6.0** | each rule measured first, then brought back with its choices |
| D1 | **add "the camera stood still" in 0.6.0** | built for 0.6.0 |
| D2 | **now**: `batch`'s second pass that splits a group, and every stage for every object by default | built for 0.6.0 |
| D3 | same machine only | closed |
| D4 | add `test_breaks` to the suites job and CI | done with the integration |

## A. The 0.6.0 release (these gate it)

**A1. Aggregate numbers from the Galileo Project's unpublished data in public files.** Method sections 97-98 and the
CHANGELOG's entry for the standing test give counts and ratios from the triangulated objects. On 2026-11-20 the answer
was "nothing for now" to asking the Galileo team. The repository is public, so nothing of the 0.6 line can be pushed,
not even to the Mac and Windows test branches, while they are in it.
*Source:* handoff-dev-0.6, "Before any push of dev-0.6", decisions 16 and 18.
- (a) Take the numbers out of the public files now and say what the standing test checks in words. Keep the numbers
  in the private kit's README. Put them back if the team agrees. **(recommended)**
- (b) Ask the team first. The release waits for their answer.
- (c) Keep the numbers as they are. Only with the team's agreement.

**A2. What 0.6.0 must meet.** ROADMAP's "done when" for 0.6 has three tests. The first is met on the 0.6 line: the
triangulated objects as a standing test. The second has not started: new footage of known objects goes in by one
route and is run blind. Neither has the third: a rate for every word of a conclusion. The third needs matched controls
for each word, which is weeks of work (IDEAS E13).
*Source:* the roadmap audit of 2026-11-28.
- (a) 0.6.0 when tests 1 and 2 are met. Test 3 (item 5) moves to 0.6.x. Item 3, the classes, goes ahead as footage
  arrives. Item 4, plants through the whole chain on all 144 videos, moves to 0.7 beside completeness.
  **(recommended)**
- (b) Hold 0.6.0 until test 3 is met too.
- (c) Release the 0.6 line now as 0.6.0, with test 1 alone, and change the roadmap's line to match.

**A3. The order of the 0.6 line and the audio paper's release.** `main` already holds two rounds of `mcdonald audio`,
unreleased (merged on 2026-11-25 on your word). The branch `audio-paper` has rounds 2 to 4 beyond it, and round 5 is
running now. On 2026-11-23 you said the audio work waits for its own release with its paper.
*Source:* handoff-audio-paper; handoff-tune "Released: 0.5.10".
- (a) 0.6.0 first. It carries `main`'s audio as it stands, said as such in the CHANGELOG. The audio paper cites the
  later 0.6.x that carries its last round. **(recommended)**
- (b) Merge `audio-paper` into the 0.6 line before 0.6.0, when its session says its code is final.
- (c) Audio first, as 0.5.11 from `main`, then 0.6.0.

**A4. `main` under your two open windows.** Two windows run the `main` checkout, one opened on 2026-11-20 and one
on 2026-11-23. `main` changes only on your word or with the windows closed.
*Source:* no-merge-under-an-open-window, the tune handoff.
- (a) Close them when the release candidate is ready. `main` moves then. **(recommended)**
- (b) Move `main` with them open. They keep the old code until started again.

**A5. The Mac and Windows runs before the tag.** These need the candidate pushed to the public branches `macos-ci`
and `windows-ci`. Only after A1.
- (a) Once A1 is done, the session pushes those two branches and watches the runs. The tag, `main`'s push and PyPI
  stay yours. **(recommended)**
- (b) Ask again at that point.

**A6. `batch` resumed after a crash loses a window's spots without saying so (KA6).** After a Cannon node failed, a
resumed `batch` took an empty Find window file as already searched. The fix: write each file to disk before its
rename, and read each window file back when resuming. No number changes.
*Source:* handoff-dev-0.6 question 21.
- (a) Fix it in 0.6.0. **(recommended)**
- (b) Later.

**A7. The card's one short sentence where the stars judged the object.** This came from merging TU9 into the 0.6
line. These sentences are new, under the hand-held guard:
- "Against the stars, it moves about N pixels a second." (MOVES)
- "It holds still against the stars, so its motion in the picture was the camera's." (HOLDS STILL)
- "The stars cannot tell its motion from the camera's." (CANNOT TELL)

Without stars, TU9's own sentence stays: "The object moved about N pixels a second in the picture, the camera's
motion and its own together."
*Source:* handoff-amateur decision 35; `report.STARS_SHORT`.
- (a) As written. **(recommended)**
- (b) You will give other words.

**A8. Item 2's first set: one route in for footage of known objects.** The route is a table of truth for a set, with
a part sealed before anyone looks, a blind run through `mcdonald run`, and a scorecard. AARO's resolved cases already
have their own tool, `tools/aaro_blind.py`, and a scorecard of record.
- (a) Build the general route and run AARO's cases through it first. It must give the scorecard of record. New sets
  then go in the same way. **(recommended)**
- (b) Build the route and wait for new footage to try it on.

**A9. What is read once at the release.** The rules already say the held-out third of the Find benchmark is scored
once at a release (handoff-tune 11). The standing test's score part is read once at each release (decision 15). The
C-TAP benchmark, now SkyBench, gets a row each release.
- (a) All three at 0.6.0. **(recommended)**
- (b) The standing test's score part only.

## B. The 0.6 line: questions left from its rounds

**B1. A private 60-frames-a-second aircraft class for `rank` (KA7).** `rank` has no power on the Galileo cameras.
Its labelled classes are all 30 frames a second, and these cameras run at 60.
*Source:* handoff-dev-0.6 question 20. Its recommendation: build it.
- (a) Build it in 0.6.x, after the release. **(recommended here, to keep 0.6.0's scope)**
- (b) Build it for 0.6.0.
- (c) Do not build it.

**B2. The standing test's score part: the runner check for `rank` (G).** One object, outcome not read.
*Source:* handoff-dev-0.6 question 22.
- (a) At the release, with the score part's one reading. **(recommended)**
- (b) Now.

**B3. `drift` from one camera: the follow-ups (KA3).**
*Source:* handoff-dev-0.6 question 23. The strand recommended against skipping the path's fit. It gave no
recommendation on the ring.
- (a) Neither: keep it as built. **(recommended)**
- (b) Count a site's ring of cameras as one place, the same way as one camera.
- (c) Both, and skip the path's fit for one camera too.

**B4. The next strands held for your reading of the 0.6 line.** These are:
- 29: the stars' k given to the scale step. This changes conclusions wherever stars are named.
- 24: an approach's time to contact from the object's own outline.
- AM26: a rotation model for long pans.

*Source:* handoff-amateur, second round.
- (a) None before 0.6.0. In 0.6.x, in this order: 29, 24, AM26. **(recommended)**
- (b) 29 into 0.6.0.
- (c) None of them for now.

**B5. `batch` and Find's joining step (TU1).** `batch` still lists a turning bird as two objects.
*Source:* handoff-tune decision 4.
- (a) Turn it on at the batch rule's next version, in 0.7 with "a row an object", measured on the pass first.
  **(recommended)**
- (b) Now.

**B6. Find's next two strands from the tune round.** One is a large body found as several parts at once (ten
helicopters and an airplane). The other is a real test for a join made by a person: follow on from object 1's marks
alone and see whether the track arrives on object 2's first mark.
*Source:* handoff-tune decisions 6 and 7. Its recommendation: the seam test next.
- (a) The seam test in 0.6.x, and the body in parts in 0.7. **(recommended)**
- (b) Both in 0.7.
- (c) Both before 0.6.0.

**B7. The tune round's words and judgement calls.** These are:
- the five judgement calls of the window strand (method section 112), and its change to the brief: Start over by
  itself only where everything saved is the press's own choice;
- the new sentences of the join, Start over and "Same object as…";
- the card's speed sentences, the longest at 17-20 words.

*Source:* handoff-tune decisions 8, 9 and 13.
- (a) Accept as built. **(recommended)**
- (b) You will go through them.

**B8. Where an integrity check flags the object, should that be the card's one sentence?** Today the card's one
sentence never says it, and only the full report does.
*Source:* handoff-tune decision 12. Its recommendation: yes, whatever the label.
- (a) Yes. **(recommended)**
- (b) No: the card's sentence stays about the label.

**B9. Exact double-precision values at the peak in `layers`' matching (G9.2).** This would make card and CPU equal
to the bit, but it moves every CPU number by about 1e-7. Your answer was "only with a release that remakes the case
files anyway". 0.6.0 remakes them.
*Source:* handoff-dev-0.6 decision 9.
- (a) Not in 0.6.0. Keep it for the remake of decision 10, in 0.7. **(recommended: it adds risk to a large release)**
- (b) In 0.6.0, since the files are remade.

## C. Report-changers from earlier rounds (each moves released words or numbers)

**C1. Which reading the report's group sentences follow (IDEAS RG3).** Also its nine sentence forms.
*Source:* handoff-s23 item 8.
- (a) `places`. **(recommended)**
- (b) `rigid`, as now.

**C2. The scene's rate where `layers` holds still and `scene`'s blocks read the background moving** (PR41: 830
against 27 px/s; PR135: about 550 against 93-132). Also the first line's words where the background moves faster
than either search (PR051's 4X hold).
*Source:* handoff-s23 item 4; handoff-scene GL7, GL9. No recommendation was written. You chose "beside, not in its
place" for the scene (2026-11-01).
- (a) Keep the rate "as the camera held it", with the words only, as built. **(recommended here)**
- (b) Take the blocks' rate.

**C3. The surveys' wording rows: W4, W5, Dx2, Dx4, Dx22.**
- W4: the lantern sentence ("would keep their places" is false in about 29 % of conditions).
- W5: the twinkle words.
- Dx2: the bird headline as a likelihood ratio of about 40, in place of "the leading explanation".
- Dx4: "Subsonic motion" with its conditions.
- Dx22: the sheet's question asked before the label.

*Source:* handoff-v04, surveys of session 18; IDEAS rows marked "Jacob's decision". No recommendation was written.
- (a) The session drafts each rebuilt sentence beside the present one for you to read, after 0.6.0. **(recommended
  here)**
- (b) Adopt the rebuilt texts as the surveys wrote them.
- (c) Keep the present words and close the rows.

**C4. `noise` in the report.**
*Source:* handoff-s23 item 15 (`noise/notes.md`).
- (a) As recommended there:
  - the centile in flicker's notes, for the PURSUE sensors only;
  - ABOVE and BIRD_FLOOR unchanged until a window-level p exists;
  - the model built from the 66 videos outside the held-out third. **(recommended)**
- (b) Leave `noise` as readings only, as released in 0.5.7.

**C5. A stale count in PR088 object 2's rotor sentence** ("6 of 8 helicopters", N26).
*Source:* handoff-drift-paper, N26.
- (a) Count again at 0.6.0. **(recommended)**
- (b) Drop the count from the sentence.

**C6. `drift`'s open rules.** These are:
- which camera a several-camera beat reading (T3) leads with;
- N20: a camera whose band stops below the beat cannot see it;
- TB6: the threefold rule for taking back another camera's beat, as built;
- the checklist's "No" where the band stops below most of a wingbeat's range;
- TB4: T1's words between its two thresholds;
- DR10, DR13, N12, FL2;
- the misfit gate for the route from an aircraft's own track, which has no null yet.

*Source:* handoff-drift-paper "Open, waiting for him"; handoff-misfit item 4. Your decision 17 put DR10 and FL2 after
the drift paper.
- (a) All after the drift paper, as decision 17 set for two of them. Then one sitting, each measured first.
  **(recommended)**
- (b) Go through them now, before 0.6.0.

## D. Additions and tests

**D1. A known quantity "the camera stood still"** (`stages.KNOWN`). This is the only way the parallax and slew
readings (Av10, Av11) speak inside `run`.
*Source:* handoff-s23 item 7. No recommendation was written.
- (a) Add it in 0.6.x. **(recommended here)**
- (b) No.

**D2. `batch`: a second pass that splits a group into its members, and every stage for every object by default.**
*Source:* handoff-s23 item 9.
- (a) In 0.7, with "a row an object". **(recommended)**
- (b) Now.

**D3. Should `share rerun --strict` (one part in a billion) hold across CPUs?** At present it holds on the same
machine only. arthur against merlin moves no label, but cannot pass at 1e-9.
*Source:* handoff-v04 (the arthur-merlin benchmark).
- (a) Same machine only, as now. Across machines, the labels and the printed numbers are compared. **(recommended)**
- (b) A looser tolerance across CPUs, as for the card.
- (c) A remake per machine.

**D4. `test_breaks` in the suite lists.** It is in neither `tools/suites.sbatch` nor CI.
*Source:* handoff-v04.
- (a) Add it to both. **(recommended)**
- (b) Leave it as a test run by hand.

## Yours to do (not choices)

- **Your looks L1-L6**: what hangs under PR105, PR28, PR29 and AARO PR-004; the nine gliders (GL2, with GL1 after it);
  and PR051's five data-bar readings. *Source:* handoff-v04.
- **The bird call's validation file**: its acceptance criteria (Dx18). *Source:* handoff-v04.
- **Satellites**: the first live Space-Track fetch (the account, the login file, then one command), and the clips'
  times and places from the sender's originals. *Source:* handoff-amateur 32.
- **The audio paper** (its own handoff): push the paper, merging and release, the 17 citations no agent could read,
  co-authors and funding.
- **SkyBench** (its own handoff): the venue and the paper.
- **Manuscripts** (listed only): the drift paper (passages changed for 0.5.9, where the 6,073 aircraft go, abstract
  and title); the bird paper's Table 1 calls; the uap case notes.
- **Scratch to clear when read**: about 75 GB named in handoff-v04 and handoff-s23 (tether-052, the gliders' frame
  caches, AOT, the add-on venvs, gpu-2026-11-12, the s23 worktrees). Also the amateur round's list (handoff-amateur
  34, private clips' outputs) and the audio paper's caches (its handoff).

## Answered and done

- The checklist's "moves against the background" row where a sensor's picture held still: Can't tell (handoff-amateur
  8, handoff-tune 5; your word 2026-11-22). Built on the 0.6 line: 8 rows of the reference files change.
- TU9 into the 0.6 line (handoff-amateur 35): merged on `rel-0.6`, 2026-11-28. The words are A7, kept.
- A4, the windows nobody could see (2026-11-28). Two `mcdonald-gui` programs, opened from the file manager on
  2026-11-20 and 2026-11-23, were still running with no window, one with its video reader still going. Each was
  waiting in the segment chooser's own loop. The window had been closed while it asked which part to open, and a
  page is not closed with its window, so the question never ended. Finishing the question from inside each program
  let both end cleanly. The window now ends a video still opening when it is closed. test_gui holds the fix (35a1a9f).
- B3, D3: kept as they are. B7: accepted as built.
- A person's name in public history (handoff-amateur 33): left as it is (2026-11-23).
