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

## E. What the nine strands brought back (2026-11-29)

**The answers of 2026-11-29** (multiple choice, in this session). Asked one by one, each answered as recommended:
E39 (G9.2's 12 changed lines: accept), E12 (the score part's read whole on Cannon, about 155-185 CPU-hours, at the
release), E25 (a part-track rate stays the camera's, said), E36 (batch measures every object and member by default),
E15 (T3 leads with the camera that listened furthest), E16 (N20 a rule), E18 (keep "No", the band said), E19 (T1
cannot say between its thresholds), E30 (batch takes Find's body step with the join), E4 (word and pixels disagree:
neither reading, said), E26 (the headline's speeds from the blocks' rate in 0.6.x). **The other 31: "Accept all
recommended"** -- each is kept as built. So: g92 and drift's candidates fac733c, f5da19b and 4cf66df are taken into
`rel-0.6`; drift's other rules stay as they are (TB6 confirmed; DR10 0-240; DR13 one constant; N12 the clearest
window; FL2 after 0.6.0; no misfit gate for an aircraft's own track yet).

**Set going by them, for the release:** rank's controls table remade by batch's rule 2 and with the blocks' rate
(E28, E37); measure G takes rule 2 (E37) -- its cost on the score part is to be measured again before it runs, since
E12's estimate predates the members' pass; the KA7 A/B first and the class remade only if an axis moved (E13).
**After 0.6.0:** KA8 (E14), the speeds from the blocks' rate (E26), FL2 (E23), the truth table split from the inputs
with the first new set (E11), outlines at a lower level for bodies still listed twice (E34), the survey wording drafts
(C3).

Each strand built what its answer asked and brought these back. Where a strand recommended an option, **that option
is what is built** (on `rel-0.6`, or on the strand's branch where it says *not merged*), and the question asks
whether to keep it. The strands' full reports are in `/hugespace/local/mcdonald-rel-0.6-records/<strand>/NOTES.md` (kept when the scratch folder was cleared).

### noise (C4), interim report 2026-11-28
- **E1** (1). The line's p sentence beside the centile: (a) centile only, as built (rec) (b) add s23's p sentence.
- **E2** (2). The table's size: (a) float32, ~1.0 MB in the package, every centile as the model's (rec) (b) 16-bit, 0.49 MB, moves 3 of 659 centiles by up to 5.8 points.
- **E3** (3). Which clips get the sentence: (a) only where the catalog in force is PURSUE's and knows the file (rec) (b) also PURSUE file names with no catalog.
Sentence (PR41): "Its beat is stronger than 97 % of the rhythms that the background alone shows at its rate, beside objects in 14 other PURSUE videos. Another set of such videos would put it between 92 and 100 %, nineteen times in twenty."

### still (D1, KN1), interim report 2026-11-28
`--still-camera` (run, report CASE, the window's plain form, the Measure form); refused beside --own-ship. On flyer 4: speed "at least 14 body lengths a second" and the turn's load factor speak (both were NO POWER); v_own = 0; D8 ranks the range first.
- **E4** (1). Word and pixels disagree (layers reads the background moving): (a) neither reading made, the disagreement said (rec) (b) read on the word, disagreement beside it (c) first set the "moved" line for still cameras from a null of known still cameras.
- **E5** (2). The hand-held guard given a still camera: (a) lifted (rec) (b) stands.
- **E6** (3). What else the word changes: (a) v_own = 0 everywhere and the camera hedges dropped (rec) (b) only Av10/Av11.
- **E7** (4). Checklist camera row: (a) the pixels' answer + "; it was given that it stood still" (rec) (b) "No (given)".
- **E8** (5). The opening lines' "as the camera held it… nothing here can tell the two apart" before the given sentence: (a) leave (rec) (b) reword where given.
- **E9** (6). `mcdonald kinematics --still-camera`: (a) not added, both readings already speak there (rec) (b) add it.
Changed sentences where given: in its report (12 forms; see the strand's final report / method §131).

### route (A8, ROADMAP 0.6 item 2), done 2026-11-29 (s06-route 74f9b99, merged)
- **E10** (1). AARO's seal holds nothing back (every case read 2026-11-07): (a) share 0 with the reason in the seal file (rec) (b) hold a third anyway, as a formality.
- **E11** (2). Truth and inputs in one table (the operator can read the answers): (a) as built, blindness by who runs what (§46) (b) split now: inputs file for the operator, truth file fixed by sha256 in the seal, read only by score (c) split with the first new set, in 0.6.x (rec).

### rank (B1 KA7, B2), done 2026-11-29 (s06-rank 54f9c96, merged e3ef6f6)
Class: 144 clips of 67 aircraft, 11 nights; held out by night 4 % unlike at 0.05 (sound); 3 of 12 clouds unlike; 3 flyers (birds) none unlike; mostly separates by size change along the track.
- **E12** (1). The score part's G read with KA7's check costs ~155-185 CPU-h: (a) whole at the release on Cannon's test partition (rec) (b) aircraft only, ~80-120 CPU-h (c) on arthur, ~100-115 CPU-h over several hours.
- **E13** (2). KA9, if the release's A/B finds a moved axis: (a) remake the class (~160-185 CPU-h) before scoring (rec) (b) score against the old class and say so.
- **E14** (3). KA8, rank ignores speed on still cameras (rate against background missing on 141 of 144): (a) build in 0.6.x, measured first, and remake the reference table (rec) (b) leave rank's axes.

### drift (C6), measured 2026-11-29 (s06-drift: candidates fac733c, f5da19b, 4cf66df; docs 721a64b); drift.py only; no report can move (drift not imported by run/report); 0.5.9 untouched
- **E15** (1). Which camera a several-camera T3 pass leads with (50 of 196 lead with a band cut to 4.8-5.3 Hz; on 38 another listened further): (a) first that passes, as now (b) the one that listened furthest (rec; fac733c) (c) the one with the lowest floor.
- **E16** (2). N20, a camera whose band stops below the beat cannot take it back (meets no object): (a) a rule (rec; f5da19b) (b) words only, as now.
- **E17** (3). TB6, the threefold rule (meets no object): (a) confirm as built (rec) (b) a camera that set a beat aside takes nothing back (c) its plain floor.
- **E18** (4). The checklist's "No" where the band was cut short (13 of 204 PURSUE "No" rows): (a) keep No, with the band said (rec) (b) Can't tell wherever cut (moves 13 PURSUE rows) (c) Can't tell under the named birds' median beat 3.16 Hz (fires on nothing in hand).
- **E19** (5). TB4, T1 between its thresholds (7 + 11 aircraft, all truly climbing faster than a balloon): (a) leave (b) correct the words only (c) T1 cannot say there (rec; 4cf66df; no verdict moves, T2 fails them all).
- **E20** (6a). DR10 the Yemen aircraft's airspeed band (no source gives a least airspeed): (a) keep 0-240, the user's input (rec) (b) 150-240 in the Yemen recipe (c) 150-260.
- **E21** (6b). DR13 WIND_DIFF_ERR by separation: (a) one constant, publish the table (rec) (b) a table by separation (c) by separation and file levels, cannot say above the top level.
- **E22** (6c). N12 compare the whole track's beat (3-10x weaker; T3 would then miss a set-part cloud): (a) keep the clearest window (rec) (b) the whole track's.
- **E23** (6d). FL2 planted fliers on the range route: (a) build after 0.6.0 as fliers.plant_line (rec) (b) build now.
- **E24** (7). A misfit gate for an aircraft's own track (no null in hand; drawn nulls differ 750x between known answers): (a) no gate for now (rec) (b) a per-case drawn threshold (c) a fixed threshold.

### report (C1, C2+GL9, B8, C5), done 2026-11-29 (s06-report 462e800, merged 0cc2590)
Moves: the rate against the blocks on 15 of 32 objects (PR41 27 -> 830 px/s; PR135's six ~100 -> ~550); one new field on 19; no label moves; GL9's first line on 8 objects; PR088 object 2's rotor sentence "3 of 7 helicopters ... against 0 of 31 birds whose beat did"; exercise 1 updated (GL9); exercise 4's eight quoted first lines move again.
- **E25** (1). C2 where the blocks read only part of the track (PR44 155 px/s on 20 %, PR077 o1 512 on 60 %, PR099 o2 149 on 54 %): (a) keep the rate "as the camera held it" with "for at least part of the track" (rec) (b) the rate against the blocks over the stretch they read, said as a part.
- **E26** (2). C2 with a field of view (headline keeps the angle as the camera held it, the rate against the background beside it): (a) as built for 0.6.0, the speeds from the blocks' rate in 0.6.x behind a check of their own (rec) (b) build the headline's speeds from the blocks' rate now.
- **E27** (3). GL9 consistency ("No motion of the background behind it was found" in the first line; "held still on screen" kept in the checklist rows and bottom line): (a) leave them (rec) (b) the first line's words everywhere.
- **E28** (4). Downstream of C2 (batch's rate_is -> rank's rate_scene axis; stars.wanted no longer on a phone clip whose blocks read most of it): (a) remake rank_controls.tsv with the release's code (rec) (b) give the blocks' rate its own rate_is so rank keeps the templates' rate.
- **E29** (5). C5's count now covers only the labelled set (the 20 Galileo birds of the old count are in no table): (a) as built (rec) (b) add the five flyers' tracks to the table, measured from their frames.

### find (B6), done 2026-11-29 (s06-find 01837a1, merged 6a9f70e)
Seam test: Find's own link from one object's marks alone; on labelled pairs not one object 7 of 1,971 passed (all 7 on one object at the seam); report sentence "Followed on from object 1's marks alone, the track arrives on object 2's first mark." Body step: two of the first 12 rows seen together >= 3 frames, one outline's box inside the other's on > half of 5 frames; 0 of 117 pairs of two labelled objects taken as one; objects followed twice 16 -> 12; nothing lower on its list.
- **E30** (1). batch and the body step (rides on Find's join flag, which B5 turns on): (a) both together, one rule for what Find lists as one object (rec) (b) batch takes only the join in time (a separate flag).
- **E31** (2). Reading the picture instead of groups' "keep their places" (places let 13 of 59 pairs of different objects through): (a) as built (rec) (b) also require places where two rows share 60 frames.
- **E32** (3). The rate the report quotes: (a) 7 of 1,971 by the benchmark's labels (rec) (b) 0 of 1,971 after reading the 7 by the movers table.
- **E33** (4). "Passes through the marks of both": (a) dropped where the test was made (rec) (b) keep it beside the test's sentences.
- **E34** (5). Bodies still listed twice (V_HELICOPTER_029, 030): (a) leave for 0.7 (rec) (b) try outlines at a lower level now.

### batch (A6 KA6, B5, D2), done 2026-11-29 (s06-batch eadb173, merged 626b1a0)
KA6 no number changes (3 real stretches, crash simulated); B5 rule 2: no planted object moved, 12-video sample 92 -> 83 objects (14 merged into 5, none lost), PR088's bird 11 -> 6 objects, Find +6.7 %; D2: followed by any row 793 -> 1,072 of 3,856 planted (members), cost per video x1.5-3.3, the 144 videos about +54 unit-hours on arthur.
- **E35** (1). Members in the case file: (a) keep them out (rec for 0.6.0) (b) teach share rerun to measure a member beside its fellows, then put them in.
- **E36** (2). The default cost: (a) every object and every member by default; --most / --no-members bound it (rec) (b) a default cap of 12 again, with members (c) a cap and no members by default.
- **E37** (3). Rule 2 reaches other tools (measure G of the standing test, rank's controls call batch with its defaults): (a) remake rank's controls by rule 2 before the next pass is ranked, and G takes rule 2 (higher cost) (rec) (b) pin both with --most 12 --no-members (c) leave them, mixing rules.
- **E38** (4). Members already on another row's track (904 of 1,776 on the plants): (a) measure them anyway (rec for 0.6.0) (b) skip them (half the members' time; a rule change).

### g92 (B9), done 2026-11-29 (s06-g92 31bbb33, NOT merged)
Card = CPU to the bit in everything from the matching (15 files + PR49, 33 objects); AGREE retired; the CPU moves: every case file (1,248 fields; most 1e-7 to 1e-5; 21 objects > 1e-4), 12 printed lines on 6 objects (PR41 50 -> 46 px/s; PR097 o6 6 -> 4; PR097 o7 14 -> 13; PR49 16 -> 17; PR144 slope 8.34 -> 8.32), no verdict, word or count; CPU +10 % a case, card faster.
- **E39** (1). The 12 changed printed lines: (a) accept as built (rec: rates decided by near-tied templates, the numbers card and CPU disagreed on) (b) not in 0.6.0: keep G9 (AGREE) and the old CPU numbers.
- **E40** (2). flicker's camera-shake pass on the card, the one card/CPU difference left (430 fields on 20 objects, none printed): (a) leave for 0.6.0 (rec) (b) run that pass on the CPU even with a card (+ a few to ~20 s a case) (c) a later strand makes the card's registration exact.
- **E41** (3). The card line's new sentence ("Where those steps find how far each small patch of a frame moved, the card's numbers are the CPU's exactly."): (a) as built (rec) (b) drop it (c) your own words.
- **E42** (4). CPU cost +10 % a case: (a) accept (rec) (b) a compiled kernel for the exact sums in 0.6.x.

## F. The release round (2026-12-02)

Posed in this session once the line was whole (audio merged) and the release's checks had run; each answered as
recommended.

| # | question | answer | done |
|---|---|---|---|
| R1 | swap the 15 case files remade with 0.6.0 into the data folder (no label, grade or beat moves on 32 objects; 15 "moves" rows Can't tell -> Yes; 297 report lines, `CHANGES.md` in the staging folder) | swap now | `install_cases.sh` run 2026-12-02; SHA256SUMS lines checked |
| R2 | release with the held-out third's visible reading (first row unchanged, output on nothing +25 %) | release, said | CHANGELOG and method 78; a visible round on the 0.6.x list |
| R3 | the KA7 class: 28 axis values moved by at most 4e-6 (G9.2) | the class stands | method 126 |
| R4 | the standing test's score part read once, about 170-230 CPU-hours on Cannon | now, before the tag | |
| R5 | install `rank`'s controls table made again with 0.6.0 | the table, the README paragraph and the two sums | installed 2026-12-02; checked |
| R6 | method 64 with the new table | a dated paragraph, the old reading kept | method 64, CHANGELOG |
| R7 | two balloons "unlike every class", judged by drones alone | report as it is; an IDEAS row | IDEAS RK1 |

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
