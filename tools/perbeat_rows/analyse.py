"""Reproduce every number in the PR169 note ("Testing the bird reading with the wingbeat").

Inputs from the mcdonald 0.6.1 PR169 case report:
  V_PX   = 72 px/s   median speed over one-second windows (layers stage)
  P_PX   = 5 px      image extent (NOTE: this is the tracker's setting, not a measured size)
  F_BEAT = 5.932 Hz  brightness beat (flicker stage)
  window speeds 43-76 px/s (16th-84th percentile of the one-second windows)

Run:  python3 tools/perbeat_rows/analyse.py      (writes reference_by_study.csv next to this file)
"""
import csv, os, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from data import rows

V_PX, P_PX, F_BEAT = 72.0, 5.0, 5.932
H_obs = V_PX / P_PX / F_BEAT          # body lengths per beat at p = 5 px

# Where each source's values are printed
WHERE = {
    "Pennycuick 1990": "Table 3, p. 177 (PDF p. 7): f, V, b and H as printed",
    "Pennycuick 1996": "Table 2, p. 1615 (PDF p. 3): f, V, b and H as printed",
    "Pennycuick 2001": "Table 1, p. 3285 (span) and Table 2, p. 3287 (equivalent airspeed, observed frequency); H computed",
    "Bruderer 2010 x Bruderer & Boldt 2001": "f_sl from Bruderer et al. 2010 Tables 1-2; EqVa from B&B 2001 Table 3; span from B&B 2001 Table 1; H computed",
}

def summary(sel, label):
    """Print n, min, 5th pct, median, 95th pct, max of H for a subset."""
    H = sorted(r["H_use"] for r in sel)
    q = st.quantiles(H, n=20)
    print(f"{label}: n={len(H)} min={H[0]:.2f} p5={q[0]:.2f} median={st.median(H):.2f} p95={q[-1]:.2f} max={H[-1]:.2f}")
    return H

# 1. Printed H agrees with V/(f*b) for the two tables that print it
bad = [(r["species"], r["H"], round(r["H_calc"], 2)) for r in rows if r["H"] and abs(r["H"] - r["H_calc"]) > 0.03]
print("printed-vs-calc mismatches (>0.03):", bad)

# 2. Reference distribution (the note's source table)
allH = summary(rows, "All sources")
for src in WHERE:
    summary([r for r in rows if r["source"] == src], src)
near = [r for r in rows if 5.0 <= r["f"] <= 7.0]
nearH = summary(near, "Birds beating 5.0-7.0 Hz")

# 3. Where PR169 sits
print(f"\nH_obs = {V_PX}/{P_PX}/{F_BEAT} = {H_obs:.3f} body lengths per beat ({V_PX/P_PX:.1f} lengths/s)")
print(f"share of all birds with H <= H_obs: {sum(h <= H_obs for h in allH)/len(allH):.0%}")
print(f"share of 5-7 Hz birds with H <= H_obs: {sum(h <= H_obs for h in nearH)/len(nearH):.0%}")

# 4. Prediction: apparent span = P_PX * H_obs / H
k = P_PX * H_obs
print(f"predicted span on screen = {k:.1f} / H px")
print(f"  5-7 Hz birds: median {k/st.median(nearH):.1f} px, range {k/max(nearH):.1f}-{k/min(nearH):.1f} px")
print(f"  all birds: {k/max(allH):.1f}-{k/min(allH):.1f} px; highest 1990 H (4.27) needs {k/4.27:.1f} px")

# 5. Caveat numbers
print(f"window speeds 43-76 px/s -> H_obs {43/P_PX/F_BEAT:.2f}-{76/P_PX/F_BEAT:.2f}")
H2 = V_PX / P_PX / 11.864
print(f"if the wingbeat were 11.86 Hz: H_obs = {H2:.2f}; span = {P_PX*H2:.1f}/H px "
      f"-> {P_PX*H2/st.median(allH):.1f} px typical, max {P_PX*H2/min(allH):.1f} px")
sigma3 = (1 - 0.0065 * 3000 / 288.15) ** 4.256   # ISA density ratio at 3 km
print(f"altitude: H scales as sigma^-1/8; at 3 km sigma={sigma3:.3f} -> {sigma3**-0.125 - 1:.1%}")

# 6. Same species in two studies (within-species spread)
for a, b in [("Wood pigeon", "Columba palumbus"), ("Herring gull", "Herring gull (Falsterbo)")]:
    ha = [r["H_use"] for r in rows if r["species"] == a][0]; hb = [r["H_use"] for r in rows if r["species"] == b][0]
    print(f"same species: {a} {ha:.2f} vs {b} {hb:.2f}")

# 7. Ten birds closest in frequency (the note's table)
print("\nTen birds closest to 5.93 Hz:")
for r in sorted(rows, key=lambda r: abs(r["f"] - F_BEAT))[:10]:
    print(f"  {r['species']:28s} f={r['f']:5.2f} b={r['b']:.3f} V={r['V']:5.1f} H={r['H_use']:.2f} span={k/r['H_use']:.1f}px  [{r['source']}]")

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference_by_study.csv")
with open(out, "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["species", "source", "where_printed", "f_Hz", "V_ms", "span_m", "H_printed", "H_computed", "H_used", "flight_type", "flap_code_1990"])
    for r in rows:
        w.writerow([r["species"], r["source"], WHERE[r["source"]], r["f"], r["V"], r["b"],
                    r["H"] if r["H"] is not None else "", round(r["H_calc"], 3), r["H_use"], r.get("type", ""), r.get("flap_1990", "")])
print(f"\nwrote {out}")
