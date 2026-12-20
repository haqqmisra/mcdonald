# How the per-beat reference rows were built

The per-beat reference is in `src/mcdonald/bird_beat_table.csv` (86 species) and `bird_beat_table_added.csv` (49
species added by the same rules). This folder keeps the scripts and transcriptions behind the added species, and the
PR169 note's 129 rows, one per species and study. `tests/test_perbeat_rows.py` checks that they still give back what
the package ships. It also guards against the two slips the review of pull request #2 found: a pair of names that may
be one bird fails until a person records it there as one bird or two, and each number in the added file's header must
be what its rows give. The scripts that built the 86 species are to join them here.

Celia Blanco built these for the PR169 note (December 2026) and the join of pull request #2, with an AI coding agent
(Claude Code).

## Files

| File | What it is |
| --- | --- |
| `join_tables.py` | Builds the 49 added species by the table's rules: Alerstam's airspeed, span, mass and area where Protocol S1 lists the species (under its own name or an older one, `ALERSTAM_NAME`); otherwise Bruderer & Boldt 2001 or Pennycuick's own. The wingbeat is the median of a species' Bruderer et al. 2010 rows, or Pennycuick's. Compares its rows with `bird_beat_table_added.csv` and its report with `join_report.csv`, and exits 1 if either differs. It writes nothing unless given `--write`, which puts the rows in that file, keeping its comment header, and writes `join_report.csv`. |
| `join_report.csv` | Every species in the note's set and what the join did with it: added, kept as the table has it, or left out (two subspecies of *Buteo buteo*). |
| `alerstam_s1.py` | Reads Alerstam et al. 2007, Protocol S1, from the PDF's text layer (needs `pdftotext`). Writes the two CSVs below. Takes the PDF's path as its argument. The PDF is not kept here. |
| `alerstam_2007_S1.csv` | Protocol S1 as printed: 166 rows (Lund radar rows, and Bruderer & Boldt 2001 rows). |
| `alerstam_2007_species.csv` | Protocol S1 by species: 138 species, the airspeed weighted by tracks over a species' rows, as in `bird_beat_table.csv`. |
| `tables.py` | Full transcriptions of the four Bruderer tables, in paper order and with every row: Bruderer et al. 2010 Tables 1 and 2, Bruderer & Boldt 2001 Tables 1 and 3. |
| `data.py` | The PR169 note's 129 rows: 30 Pennycuick 1990, 6 Pennycuick 1996, 16 Pennycuick 2001 and 77 Bruderer, with wingbeat, airspeed, span and, where printed, the ratio. Also Pennycuick 1990's flap-gliding letter (`FLAP_1990`). |
| `analyse.py` | Prints every number in the PR169 note, and writes `reference_by_study.csv`. |
| `reference_by_study.csv` | The 129 rows as a table: species, study, where each value is printed, the ratio as printed and as computed, the Bruderer flight type, and Pennycuick 1990's flap-gliding letter (A 0-5 % of observations flap-gliding or bounding, B 5-25 %, C 25-50 %, D 50-75 %, E 75-95 %, F 95-100 %). A species measured in two studies has two rows. |
| `check_note.py` | Compares 48 numbers printed in the note with what `data.py` gives now. |

## Run

```
python3 tools/perbeat_rows/join_tables.py        # "the rows agree with ..."
python3 tools/perbeat_rows/check_note.py         # 48 of 48
python3 tools/perbeat_rows/alerstam_s1.py PATH/TO/pbio.0050197.sd001.pdf   # only to parse Protocol S1 again
python3 tests/test_perbeat_rows.py               # all of the above, as checks
```

Standard library only, except `alerstam_s1.py`, which needs `pdftotext` (poppler).

## How the values were read

- **Pennycuick 1990, 1996 and 2001; Protocol S1.** These were read from the PDFs' text layer. The Pennycuick rows were read twice, separately, and agree. Each printed ratio matches V / (f b) to within 0.03.
- **Bruderer et al. 2010; Bruderer & Boldt 2001.** These tables exist only as page images. Software (Claude) read them, and a second reading, also by software (Jacob Haqq-Misra, 8 December 2026), agrees with every value used. Celia Blanco spot-checked some rows against print and found no error. **A full check by a person has not been done yet.**
- **Which Bruderer row.** Non-released rows were used, radar where there is one (status M preferred). Three wingbeats come from cine rows: *Phoenicopterus ruber*, *Mergus merganser* and *Corvus frugilegus*.

## Sources

- Alerstam, Rosén, Bäckman, Ericson & Hellgren (2007) PLoS Biol. 5, e197, Protocol S1. doi:10.1371/journal.pbio.0050197
- Bruderer, Peter, Boldt & Liechti (2010) Ibis 152, 272-291. doi:10.1111/j.1474-919X.2010.01014.x
- Bruderer & Boldt (2001) Ibis 143, 178-204. doi:10.1111/j.1474-919X.2001.tb04475.x
- Pennycuick (1990) J. Exp. Biol. 150, 171-185. doi:10.1242/jeb.150.1.171
- Pennycuick (1996) J. Exp. Biol. 199, 1613-1618. doi:10.1242/jeb.199.7.1613
- Pennycuick (2001) J. Exp. Biol. 204, 3283-3294. doi:10.1242/jeb.204.19.3283
