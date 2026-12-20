"""Full-path sheet-contact filter (advisor 2026-12-19): for each saved free pose, move the open hand along its approach
(tip - 0.12 d -> tip, 3 mm steps) over the settled sheet; a 'strike' is any sheet vertex within 3 mm of a finger/hand
point that is NOT inside the pad interior (between the faces). Reports poses with zero strikes before the final 0 mm.
Usage: <venv python> path_sheet_filter.py scene.npz faceon.json out.json"""
import sys, json, os
import numpy as np
from scipy.spatial import cKDTree
src = open(os.path.join(os.path.dirname(__file__), "..", "sweep_faceon.py")).read()
exec(src[:src.index("# real mug occupancy")])
z = np.load(sys.argv[1], allow_pickle=True); P0 = z["P0"]; G = int(z["G"]); kd = cKDTree(P0)
rng2 = np.random.default_rng(1); sub2 = lambda X, n: X[rng2.choice(len(X), min(len(X), n), replace=False)]
LF2, RF2, H2 = sub2(LF, 500), sub2(RF, 500), sub2(HL7, 800)
F = json.load(open(sys.argv[2]))["free"]; out = []; nstat = dict(n=0, clean=0)
for idx, f in enumerate(F):
    if f["lids"] != "lids162": continue
    nstat["n"] += 1
    d = np.array(f["approach"], float); d /= np.linalg.norm(d); c = np.array(f["closing"], float); c -= d*(c @ d); c /= np.linalg.norm(c)
    R = np.c_[np.cross(c, d), c, d]; tip = np.array(f["tip"], float); q = f["q_open_mm"]/1000.0 + QOFF; face = q - QOFF
    X = np.vstack([LF2 + np.array([0, q - 0.040, 0]), RF2 - np.array([0, q - 0.040, 0]), H2])
    strikes = []; first = None
    for s in np.arange(0.12, 0.0, -0.003):
        Hpos = tip - d*s - d*TIP; W = X @ R.T + Hpos
        dd, ii = kd.query(W, distance_upper_bound=0.003); hit = np.isfinite(dd)
        if not hit.any(): continue
        vs = np.unique(ii[hit]); L = (P0[vs] - Hpos) @ R
        inside = (np.abs(L[:, 0]) <= 0.0105) & (np.abs(L[:, 1]) <= face - 0.001) & (L[:, 2] <= TIP) & (L[:, 2] >= TIP - 0.08)
        n_bad = int((~inside).sum())
        if n_bad: strikes.append(n_bad); first = first if first is not None else round(s*1000)
    if not strikes: nstat["clean"] += 1
    out.append(dict(idx=idx, edge=f["edge"], v=f["v"], q_open_mm=f["q_open_mm"], strikes=int(sum(strikes)), first_strike_s_mm=first, plough=f["plough"]))
json.dump(dict(stats=nstat, poses=out), open(sys.argv[3], "w"))
print(json.dumps(nstat)); 
srt = sorted(out, key=lambda r: (r["strikes"], r["plough"]))
print("fewest strikes:", [(r["idx"], r["edge"], r["v"], r["strikes"], r["first_strike_s_mm"], r["plough"]) for r in srt[:20]])
print("strike histogram (0,1-5,6-20,21+):", sum(r["strikes"] == 0 for r in out), sum(1 <= r["strikes"] <= 5 for r in out), sum(6 <= r["strikes"] <= 20 for r in out), sum(r["strikes"] > 20 for r in out))
