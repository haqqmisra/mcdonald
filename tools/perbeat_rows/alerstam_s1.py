"""Read Alerstam et al. 2007, Protocol S1 (flight speeds and biometry of 138 species) from the PDF's text layer.

Writes alerstam_2007_S1.csv: one row per printed line (Lund radar rows, and Bruderer & Boldt 2001 rows marked with
a bullet), and alerstam_2007_species.csv: one row per species, with the equivalent airspeed Ue averaged over its rows
weighted by number of tracks (as in mcdonald's bird_beat_table.csv) and the biometry printed once per species.

Run:  python3 tools/perbeat_rows/alerstam_s1.py PATH/TO/pbio.0050197.sd001.pdf      (needs pdftotext from poppler)

The PDF is Protocol S1 of the paper (journals.plos.org/plosbiology/article?id=10.1371/journal.pbio.0050197). It is not
kept in the repository; the two CSVs this script writes are, so join_tables.py runs without it.
"""
import csv, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NUM = r"-?\d+(?:\.\d+)?"
LINE = re.compile(rf"^\s*(?:.*?\s{{3,}})?([A-Z][a-z]+ [a-z]+)\s*(•)?\s+((?:{NUM}\s+)*{NUM})\s*$")


def is_int(s):
    return re.fullmatch(r"\d+", s) is not None


def parse_line(name, bullet, toks):
    """Split one row's numbers into fields. Lund rows: Ue [sd] Uz N time; B&B rows: Ue N. Then biometry pairs."""
    row = dict(species=name, source="Bruderer & Boldt 2001" if bullet else "Lund", Ue=float(toks[0]))
    if bullet:
        row["tracks"] = int(toks[1]); rest = toks[2:]
    else:
        # sd is missing when there is one track. Uz always has a decimal point and the track count never does,
        # so a whole number in third place means the sd is absent.
        if not is_int(toks[2]):
            row["sd"], row["Uz"], row["tracks"], row["track_time_s"] = float(toks[1]), float(toks[2]), int(toks[3]), int(toks[4])
            rest = toks[5:]
        else:
            row["Uz"], row["tracks"], row["track_time_s"] = float(toks[1]), int(toks[2]), int(toks[3])
            rest = toks[4:]
    for (nk, vk), pair in zip([("n_mass", "mass_kg"), ("n_span", "span_m"), ("n_area", "wing_area_m2")],
                              [rest[i:i + 2] for i in range(0, len(rest), 2)]):
        if len(pair) == 2:
            row[nk], row[vk] = int(pair[0]), float(pair[1])
    return row


def main():
    if len(sys.argv) != 2:
        print(__doc__); return 2
    text = subprocess.run(["pdftotext", "-layout", sys.argv[1], "-"], capture_output=True, text=True, check=True).stdout
    rows = []
    for line in text.splitlines():
        m = LINE.match(line)
        if not m or m.group(1).startswith("Mean"):
            continue
        rows.append(parse_line(m.group(1), m.group(2), m.group(3).split()))
    fields = ["species", "source", "Ue", "sd", "Uz", "tracks", "track_time_s", "n_mass", "mass_kg", "n_span", "span_m",
              "n_area", "wing_area_m2"]
    with open(os.path.join(HERE, "alerstam_2007_S1.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader(); w.writerows(rows)

    species = {}
    for r in rows:
        s = species.setdefault(r["species"], dict(species=r["species"], tracks=0, _sum=0.0, sources=[]))
        s["tracks"] += r["tracks"]; s["_sum"] += r["Ue"] * r["tracks"]; s["sources"].append(r["source"])
        for k in ("mass_kg", "span_m", "wing_area_m2"):
            if k in r:
                s[k] = r[k]
    out = []
    for s in species.values():
        out.append(dict(species=s["species"], airspeed_m_s=round(s["_sum"] / s["tracks"], 2), tracks=s["tracks"],
                        span_m=s.get("span_m", ""), mass_kg=s.get("mass_kg", ""), wing_area_m2=s.get("wing_area_m2", ""),
                        sources=" + ".join(s["sources"])))
    with open(os.path.join(HERE, "alerstam_2007_species.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    print(f"{len(rows)} printed rows, {len(out)} species "
          f"({sum('Lund' in s['sources'] for s in out)} with Lund data, "
          f"{sum('Bruderer' in s['sources'] for s in out)} with Bruderer & Boldt data)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
