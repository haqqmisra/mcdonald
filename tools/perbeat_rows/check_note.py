"""Check every number printed in the PR169 note against data.py, and report OK or DIFF for each.

analyse.py prints the numbers; this script compares them with the values the note published, so any change to
data.py that moves a published number shows up at once. Exit code 0 only if every check agrees.

Run:  python3 tools/perbeat_rows/check_note.py      (standard library only)
"""
import os, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data import rows

V_PX, P_PX, F_BEAT = 72.0, 5.0, 5.932   # px/s, px (the tracker's setting), Hz
V_LO, V_HI = 43.0, 76.0                 # px/s, 16th-84th percentile of the one-second windows
BRUDERER = "Bruderer 2010 x Bruderer & Boldt 2001"

results = []


def check(label, got, note, tol=0.0):
    """Compare a rebuilt value with the note's printed value; tol is an absolute tolerance for rounding."""
    if isinstance(got, bool) or not isinstance(got, (int, float)):
        ok, shown = got == note, str(got)
    else:
        ok, shown = abs(got - note) <= tol + 1e-9, f"{got:.4g}"
    results.append(ok)
    print(f"  {'OK  ' if ok else 'DIFF'}  {label:<52} got {shown:<10} note {note}")


def H(sel):
    return [r["H_use"] for r in sel]


def main():
    h_obs = V_PX / (P_PX * F_BEAT)
    allh = H(rows)
    band = [r for r in rows if 5.0 <= r["f"] <= 7.0]
    bh = H(band)

    print("PR169's ratio (page 1)")
    check("body lengths per second", V_PX / P_PX, 14.4, 0.05)
    check("H_obs, body lengths per beat", h_obs, 2.43, 0.005)

    print("\nReference set: N, min, median, max (page 2)")
    table = {
        "Pennycuick 1990": (30, 1.49, 2.69, 4.27),
        "Pennycuick 1996": (6, 2.00, 2.47, 3.43),
        "Pennycuick 2001": (16, 1.83, 2.88, 4.25),
        BRUDERER: (77, 1.81, 3.32, 5.86),
        "All sources": (129, 1.49, 3.08, 5.86),
        "Birds beating 5.0-7.0 Hz": (28, 2.09, 3.43, 5.59),
    }
    for label, (n, mn, md, mx) in table.items():
        hs = allh if label == "All sources" else bh if label.startswith("Birds") else H(
            [r for r in rows if r["source"] == label])
        short = label[:24]
        check(f"{short}: N", len(hs), n)
        check(f"{short}: min", min(hs), mn, 0.005)
        check(f"{short}: median", st.median(hs), md, 0.005)
        check(f"{short}: max", max(hs), mx, 0.005)

    print("\nPrinted H against V/(f b) (page 2)")
    printed = [r for r in rows if r["H"] is not None]
    check("rows with a printed H", len(printed), 36)
    check("all agree within 0.03", all(abs(r["H"] - r["H_calc"]) <= 0.03 for r in printed), True)

    print("\nSame species in two studies (page 2)")
    by = {(r["source"], r["species"]): r["H_use"] for r in rows}
    check("wood pigeon, Pennycuick 2001", by[("Pennycuick 2001", "Wood pigeon")], 3.66, 0.005)
    check("wood pigeon, Bruderer", by[(BRUDERER, "Columba palumbus")], 4.73, 0.005)
    check("herring gull, Pennycuick 1990", by[("Pennycuick 1990", "Herring gull")], 2.39, 0.005)
    check("herring gull, Pennycuick 2001", by[("Pennycuick 2001", "Herring gull (Falsterbo)")], 2.79, 0.005)

    print("\nAltitude (page 2)")
    sigma3 = (1 - 0.0065 * 3000 / 288.15) ** 4.256
    check("change in H at 3 km, %", 100 * (sigma3 ** -0.125 - 1), 4, 0.5)

    print("\nWhere PR169 sits (page 3)")
    check("share of all 129 at or below H_obs, %", 100 * sum(h <= h_obs for h in allh) / len(allh), 21, 0.5)
    check("share of 5-7 Hz birds at or below, %", 100 * sum(h <= h_obs for h in bh) / len(bh), 7, 0.5)
    closest = {r["species"] for r in sorted(rows, key=lambda r: abs(r["f"] - F_BEAT))[:10]}
    note_ten = {"Anas platyrhynchos", "American kestrel", "Merops apiaster", "Cape pigeon", "Wood pigeon",
                "Apus melba", "Dove prion", "Pterocles orientalis", "Eider", "Shag"}
    check("same ten closest birds as the note", closest == note_ten, True)

    print("\nThe prediction (pages 3-4)")
    k = P_PX * h_obs
    check("p * H_obs, px", k, 12.1, 0.05)
    check("5-7 Hz birds: median span, px", k / st.median(bh), 3.5, 0.05)
    check("5-7 Hz birds: smallest span, px", k / max(bh), 2.2, 0.05)
    check("5-7 Hz birds: largest span, px", k / min(bh), 5.8, 0.05)

    print("\nCaveats (page 4)")
    check("H_obs at 43 px/s", V_LO / (P_PX * F_BEAT), 1.45, 0.005)
    check("H_obs at 76 px/s", V_HI / (P_PX * F_BEAT), 2.56, 0.005)
    check("43 px/s reading below every bird", V_LO / (P_PX * F_BEAT) < min(allh), True)
    h2 = V_PX / (P_PX * 2 * F_BEAT)
    check("H_obs if 11.86 Hz is the wingbeat", h2, 1.21, 0.005)
    check("p * H_obs at 11.86 Hz, px", P_PX * h2, 6.1, 0.05)
    check("span for a typical bird at 11.86 Hz, px", P_PX * h2 / st.median(allh), 2, 0.05)
    check("span for the lowest H at 11.86 Hz, px", P_PX * h2 / min(allh), 4.1, 0.05)

    print("\nSky lantern (page 5)")
    check("wind for a 1 m envelope, m/s", V_PX / P_PX * 1.0, 14, 0.5)

    n = sum(results)
    print(f"\n{n} of {len(results)} checks agree with the note.")
    return 0 if n == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
