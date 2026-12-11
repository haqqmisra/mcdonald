"""Build the species to add to mcdonald's bird_beat_table.csv, following that table's rules.

Rules (Jacob Haqq-Misra's, adopted 2026-12-08):
  * one row per species; a species already in mcdonald's table keeps its row there and is not added;
  * airspeed (equivalent, sea level), span, mass and wing area from Alerstam et al. 2007 Protocol S1 where it lists the
    species (airspeed weighted by tracks over its rows);
  * wingbeat = median of the species' Bruderer et al. 2010 rows (both observed and sea-level columns); where Bruderer
    has none, Pennycuick's observed value stands in both columns, as mcdonald does for Pennycuick 2001;
  * flight: "continuous" for birds in Bruderer's Table 1 (other than passerine-type flight), "bursts" for Table 2.
Protocol S1 lists some birds under older names (ALERSTAM_NAME), and those rows are matched by that name too.
Two letters are carried as columns, as printed: flap_glide, Pennycuick 1990 Table 3 (A to F, how often the bird was
seen flap-gliding), and bb_status, Bruderer & Boldt 2001 Table 3 (M migrant in migratory flight, m migrant not
migrating, R resident, ? not known). Protocol S1 took only the M rows of Bruderer & Boldt.
Where Alerstam does not list a species: Bruderer & Boldt 2001 (Tables 1 and 3) for the Bruderer species, and the
Pennycuick paper's own values for the Pennycuick species.

Compares the rows it builds with src/mcdonald/bird_beat_table_added.csv, and its report (every candidate species and
what happened to it) with join_report.csv here, and exits 1 if either differs. It writes nothing unless given --write,
which puts the rows in that file, keeping the file's comment header, and the report in join_report.csv.
Run:  python3 tools/perbeat_rows/join_tables.py [--write]      (standard library only)
"""
import csv, os, re, statistics as st, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from tables import B10_T1, B10_T2, BB_T1, BB_T3  # noqa: E402
from data import BB, P1990, P1996, FLAP_1990  # noqa: E402

# Protocol S1's names for birds that the other papers (and current lists) name otherwise
ALERSTAM_NAME = {"Casmerodius albus": "Egretta alba", "Ptyonoprogne rupestris": "Hirundo rupestris"}

SRC = os.path.join(HERE, "..", "..", "src", "mcdonald")
MCDONALD = os.path.join(SRC, "bird_beat_table.csv")
ADDED = os.path.join(SRC, "bird_beat_table_added.csv")

# Pennycuick 1990 Table 1 and 1996 Table 2: English -> scientific names
LATIN = {
    "Puffin": "Fratercula arctica", "Common guillemot": "Uria aalge", "Razorbill": "Alca torda",
    "Great skua": "Catharacta skua", "Arctic skua": "Stercorarius parasiticus", "Kittiwake": "Rissa tridactyla",
    "Great black-backed gull": "Larus marinus", "Herring gull": "Larus argentatus", "Laughing gull": "Larus atricilla",
    "Royal tern": "Sterna maxima", "Black skimmer": "Rynchops niger", "Fulmar": "Fulmarus glacialis",
    "Northern gannet": "Sula bassanus", "Double-crested cormorant": "Phalacrocorax auritus",
    "Shag": "Phalacrocorax aristotelis", "Brown pelican": "Pelecanus occidentalis",
    "Magnificent frigatebird": "Fregata magnificens", "Roseate spoonbill": "Ajaia ajaja", "White ibis": "Eudocimus albus",
    "Great white heron": "Ardea occidentalis", "Great blue heron": "Ardea herodias", "Great egret": "Casmerodius albus",
    "Little blue heron": "Egretta caerulea", "Turkey vulture": "Cathartes aura", "Black vulture": "Coragyps atratus",
    "Bald eagle": "Haliaeetus leucocephalus", "American kestrel": "Falco sparverius", "Osprey": "Pandion haliaetus",
    "Northern flicker": "Colaptes auratus", "Tree swallow": "Tachycineta bicolor",
    "Wandering albatross": "Diomedea exulans", "Black-browed albatross": "Diomedea melanophris",
    "Giant petrel": "Macronectes giganteus", "Cape pigeon": "Daption capensis", "Dove prion": "Pachyptila desolata",
    "Wilson's storm-petrel": "Oceanites oceanicus",
}
# Pennycuick 1990 masses and wing areas (Table 3) and 1996 (Table 2), and 1990's number of airspeed observations
P_BIOMETRY = {
    "Puffin": (0.398, 0.0369, 200), "Common guillemot": (0.950, 0.0544, 178), "Razorbill": (0.620, 0.0462, 50),
    "Great skua": (1.35, 0.214, 72), "Arctic skua": (0.390, 0.117, 20), "Kittiwake": (0.387, 0.101, 18),
    "Great black-backed gull": (1.55, 0.285, 6), "Herring gull": (0.950, 0.203, 9), "Laughing gull": (0.325, 0.106, 99),
    "Royal tern": (0.470, 0.108, 56), "Black skimmer": (0.300, 0.0888, 95), "Fulmar": (0.815, 0.124, 104),
    "Northern gannet": (3.01, 0.262, 32), "Double-crested cormorant": (1.41, 0.179, 189), "Shag": (1.81, 0.158, 103),
    "Brown pelican": (3.39, 0.450, 70), "Magnificent frigatebird": (1.47, 0.408, 95), "Roseate spoonbill": (1.30, 0.226, 6),
    "White ibis": (0.900, 0.160, 120), "Great white heron": (2.50, 0.493, 8), "Great blue heron": (1.92, 0.419, 7),
    "Great egret": (0.874, 0.222, 59), "Little blue heron": (0.340, 0.134, 15), "Turkey vulture": (1.55, 0.442, 25),
    "Black vulture": (2.08, 0.327, 16), "Bald eagle": (4.68, 0.756, 4), "American kestrel": (0.090, 0.0344, 49),
    "Osprey": (1.49, 0.300, 90), "Northern flicker": (0.132, 0.0478, 16), "Tree swallow": (0.0201, 0.0133, 129),
    "Wandering albatross": (8.55, 0.583, ""), "Black-browed albatross": (3.08, 0.354, ""), "Giant petrel": (3.24, 0.326, ""),
    "Cape pigeon": (0.418, 0.0773, ""), "Dove prion": (0.155, 0.0469, ""), "Wilson's storm-petrel": (0.035, 0.0215, ""),
}
# passerine-type flight (Bruderer's Table 2 sense): passerines, and the bounding woodpecker
P_BURSTS = {"Tree swallow", "Northern flicker"}


def base(name):
    return " ".join(w for w in name.split() if not re.fullmatch(r"[MmR?]+\??", w))


def status(name):
    """The M / m / R / ? letter Bruderer & Boldt 2001 print after a name in their Table 3."""
    return "".join(w for w in name.split() if re.fullmatch(r"[MmR?]+\??", w))


def rows_of(table):
    for txt in table.values():
        for line in txt.splitlines():
            yield line.split("|")


def main():
    with open(MCDONALD, encoding="utf-8") as fh:
        jacob = {r["species"]: r for r in csv.DictReader(l for l in fh if not l.startswith("#"))}
    with open(os.path.join(HERE, "alerstam_2007_species.csv")) as fh:
        alerstam = {r["species"]: r for r in csv.DictReader(fh)}

    beats, table_of = {}, {}
    for tname, table in (("T1", B10_T1), ("T2", B10_T2)):
        for v in rows_of(table):
            s = base(v[0])
            beats.setdefault(s, []).append((float(v[1]), float(v[2])))
            table_of.setdefault(s, tname)
    bb_bio = {v[0]: v for v in rows_of(BB_T1)}
    bb_speed, bb_status = {}, {}
    for v in rows_of(BB_T3):
        n = int(re.search(r"\((\d+)\)", v[6]).group(1))
        bb_speed.setdefault(base(v[0]), []).append((float(v[1]), n))
        bb_status.setdefault(base(v[0]), []).append(status(v[0]))

    added, report = [], []

    def note(species, source, outcome):
        report.append(dict(species=species, from_study=source, outcome=outcome))

    # 1. Bruderer species
    for s, *_ in BB:
        if s in jacob:
            note(s, "Bruderer", "in mcdonald's table: its row stands"); continue
        if s.startswith("Buteo buteo "):
            note(s, "Bruderer", "subspecies of Buteo buteo, which mcdonald's table has as one species: not added"); continue
        f = st.median(b[0] for b in beats[s]); fsl = st.median(b[1] for b in beats[s])
        a = alerstam.get(ALERSTAM_NAME.get(s, s))
        if a:
            V, tracks, b, m, area, asrc = (float(a["airspeed_m_s"]), a["tracks"], a["span_m"], a["mass_kg"],
                                           a["wing_area_m2"], "A")
        else:
            sp = bb_speed[s]; tracks = sum(n for _, n in sp)
            V = sum(u * n for u, n in sp) / tracks
            _, m, b, area = bb_bio[s]; asrc = "BB"
        added.append(dict(species=s, airspeed_m_s=f"{V:.2f}", span_m=b, mass_kg=m, wing_area_m2=area, tracks=tracks,
                          beat_hz=f"{f:g}", beat_sea_level_hz=f"{fsl:g}",
                          flight="continuous" if table_of[s] == "T1" else "bursts", beat_source="B",
                          airspeed_source=asrc, flap_glide="", bb_status="+".join(bb_status[s])))
        note(s, "Bruderer", f"added (airspeed and span from {'Alerstam' if asrc == 'A' else 'Bruderer & Boldt 2001'})")

    # 2. Pennycuick 1990 and 1996 species
    for src, rows, code in (("Pennycuick 1990", P1990, "P90"), ("Pennycuick 1996", P1996, "P96")):
        for eng, f, V, b, _H in rows:
            s = LATIN[eng]
            if s in jacob:
                note(s, src, "in mcdonald's table: its row stands"); continue
            if any(r["species"] == s for r in added):
                note(s, src, "already added from another study"); continue
            m, area, nobs = P_BIOMETRY[eng]
            a = alerstam.get(ALERSTAM_NAME.get(s, s))
            if a:
                V2, tracks, b2, m2, area2, asrc = (float(a["airspeed_m_s"]), a["tracks"], a["span_m"], a["mass_kg"],
                                                   a["wing_area_m2"], "A")
            else:
                V2, tracks, b2, m2, area2, asrc = V, nobs, b, m, area, code
            added.append(dict(species=s, airspeed_m_s=f"{V2:.2f}", span_m=b2, mass_kg=m2, wing_area_m2=area2,
                              tracks=tracks, beat_hz=f"{f:g}", beat_sea_level_hz=f"{f:g}",
                              flight="bursts" if eng in P_BURSTS else "continuous", beat_source=code,
                              airspeed_source=asrc, flap_glide=FLAP_1990.get(eng, "") if code == "P90" else "",
                              bb_status=""))
            note(s, src, f"added (airspeed and span from {'Alerstam' if asrc == 'A' else src})")

    fields = ["species", "airspeed_m_s", "span_m", "mass_kg", "wing_area_m2", "tracks", "beat_hz", "beat_sea_level_hz",
              "flight", "beat_source", "airspeed_source", "flap_glide", "bb_status"]
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n"); w.writeheader(); w.writerows(added)
    with open(ADDED, encoding="utf-8") as fh:
        lines = fh.read().splitlines(keepends=True)
    header = "".join(l for l in lines if l.startswith("#"))
    same = "".join(l for l in lines if not l.startswith("#")) == buf.getvalue()
    rep = io.StringIO()
    w = csv.DictWriter(rep, fieldnames=["species", "from_study", "outcome"], lineterminator="\n")
    w.writeheader(); w.writerows(report)
    report_path = os.path.join(HERE, "join_report.csv")
    with open(report_path, encoding="utf-8", newline="") as fh:
        same_report = fh.read() == rep.getvalue()
    if "--write" in sys.argv[1:]:
        with open(ADDED, "w", encoding="utf-8", newline="") as fh:
            fh.write(header + buf.getvalue())
        with open(report_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(rep.getvalue())
    from collections import Counter
    print(f"{len(added)} species added:", dict(Counter((r["beat_source"], r["airspeed_source"]) for r in added)))
    print("outcomes:", dict(Counter(r["outcome"].split(" (")[0].split(":")[0] for r in report)))
    if "--write" in sys.argv[1:]:
        print("wrote", os.path.relpath(ADDED)); return 0
    print("the report agrees with" if same_report else "the report DIFFERS from", os.path.relpath(report_path))
    print("the rows agree with" if same else "the rows DIFFER from", os.path.relpath(ADDED))
    return 0 if same and same_report else 1


if __name__ == "__main__":
    sys.exit(main())
