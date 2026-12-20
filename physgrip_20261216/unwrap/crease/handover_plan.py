"""Offline two-hand handover planner on a LIVE lifted state (unwrap_task --lift_exit dump).
Right hand: measured pose TR and finger q (holds the edge up). Left hand: candidate pinches on the raised j35 edge near the
lift (cols v-12..v-1, rows 0-2 inward): approach in the local sheet tangent plane, entering from beyond the free edge toward
the inside (theta = -60..60 deg from 'inward', tilt 0/15/30 deg out of plane), closing along the local plane normal,
bite 3/5 mm past the edge, opening 10/15 mm per side. Checks, with the real hand+link7+finger collision points:
  sheet strikes along the 100 mm entry path (any sheet vertex within 2 mm + 2 mm half-thickness of the body that is not inside
  the pad interior), closing stroke (non-target sheet layers inside the closing volume), left-vs-right body (< 6 mm),
  mug (< 4 mm, hull moved with the measured mug pose), carton cubes. Reports rejection counts per reason and the feasible poses.
Usage: <venv python> handover_plan.py liftstate.npz scene.npz d0.npz out.json"""
import sys, json, os, math
import numpy as np
from scipy.spatial import cKDTree
src = open(os.path.join(os.path.dirname(__file__), "..", "sweep_faceon.py")).read()
exec(src[:src.index("# real mug occupancy")])                       # TIP, QOFF, HL7, LF, RF (hand frame, fingers at q = 0.040)
L = np.load(sys.argv[1], allow_pickle=True); Z = np.load(sys.argv[2], allow_pickle=True); D0 = np.load(sys.argv[3], allow_pickle=True)
P = L["P"]; G = int(L["G"]); TR = L["TR"]; qR = L["qR"][L["IF"]]; v0 = int(L["v"])
Tm_now = L["mug"]; Tm_d0 = D0["mug_end"]; dM = Tm_now @ np.linalg.inv(Tm_d0)
mug = np.vstack([np.asarray(m, float) for m in Z["mug_hulls"]]); mug = (dM @ np.c_[mug, np.ones(len(mug))].T).T[:, :3]; kdm = cKDTree(mug)
cubes = Z["cubes"]; kds = cKDTree(P); rc = np.array([divmod(i, G) for i in range(G*G)]); kf = (G - 1)//35
def body(q): return np.vstack([LF + np.array([0, q - 0.040, 0]), RF - np.array([0, q - 0.040, 0]), HL7])
NF = len(LF) + len(RF)
BR = body(float(qR.mean())); WR = (TR[:3, :3] @ BR.T).T + TR[:3, 3]; kdr = cKDTree(WR)
def in_cubes(X):
    h = np.zeros(len(X), bool)
    for M in cubes:
        Lc = (np.linalg.inv(M) @ np.c_[X, np.ones(len(X))].T).T[:, :3]; h |= np.all(np.abs(Lc) <= 0.5, axis=1)
    return h
j0, i0 = divmod(v0, G)
rej = {}; ok = []
def R_(k): rej[k] = rej.get(k, 0) + 1
for di in range(-int(os.environ.get("DI_MAX", "12")), 0):
    i = i0 + di
    if i < 1: continue
    pe = P[j0*G + i]; nb = np.array([P[(j0 - dj)*G + i + dd] for dj in range(3) for dd in (-1, 0, 1)])
    c_ = nb.mean(0); n = np.linalg.svd(nb - c_)[2][2]; n /= np.linalg.norm(n)
    inw = P[(j0 - 2)*G + i] - pe; inw -= n*(inw @ n); inw /= np.linalg.norm(inw); e = np.cross(n, inw)
    for th in np.radians(np.arange(-60, 61, 15)):
        for tl in np.radians([0, 15, 30, -15, -30]):
            d = math.cos(tl)*(math.cos(th)*inw + math.sin(th)*e) + math.sin(tl)*n; d /= np.linalg.norm(d)
            if d[2] > 0.2: R_("approach_from_below"); continue
            for bite in (0.003, 0.005):
                for qo in (0.010, 0.015):
                    for sg in (1, -1):
                        c = sg*n; c = c - d*(c @ d); c /= np.linalg.norm(c); Rh = np.c_[np.cross(c, d), c, d]
                        tip = pe + d*bite; q = qo + QOFF; B = body(q); face = qo
                        bad = None
                        for s in np.linspace(float(os.environ.get("PATH_MAX", "0.10")), 0.0, max(2, int(float(os.environ.get("PATH_MAX", "0.10"))/0.01) + 1)):
                            H = tip - d*s - Rh[:, 2]*TIP; W = (Rh @ B.T).T + H
                            dm_ = kdm.query(W)[0]
                            if dm_.min() < 0.004: bad = "mug_%s_at_%dmm" % ("finger" if dm_[:NF].min() < 0.004 else "hand", int(round(s*1000/20))*20); break
                            ic = in_cubes(W)
                            if ic.any(): bad = "carton_%s_at_%dmm" % ("finger" if ic[:NF].any() else "hand", int(round(s*1000/20))*20); break
                            if kdr.query(W)[0].min() < 0.006: bad = "hits_right_hand"; break
                            dd, ii = kds.query(W, distance_upper_bound=0.004); hit = np.isfinite(dd)
                            if hit.any():
                                vs = np.unique(ii[hit]); Lh = (P[vs] - H) @ Rh
                                inside = (np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= face - 0.001) & (Lh[:, 2] <= TIP + 0.001)
                                if (~inside).any(): bad = "sheet_strike_on_entry"; break
                        if bad: R_(bad); continue
                        # closing stroke: what lies between the faces at arrival
                        H = tip - Rh[:, 2]*TIP; Lh = (P - H) @ Rh
                        box = (np.abs(Lh[:, 0]) <= 0.005) & (np.abs(Lh[:, 1]) <= face) & (Lh[:, 2] >= TIP - 0.012) & (Lh[:, 2] <= TIP)
                        idx = np.where(box)[0]
                        if len(idx) == 0: R_("no_sheet_between_pads"); continue
                        far = [k for k in idx if abs(rc[k, 0] - j0) > 3*kf or abs(rc[k, 1] - i) > 3*kf]
                        if far: R_("other_layer_in_closing"); continue
                        Wc = (Rh @ body(0.0062).T).T + H
                        if kdr.query(Wc)[0].min() < 0.006: R_("closed_hits_right_hand"); continue
                        if kdm.query(Wc)[0].min() < 0.004: R_("closed_hits_mug"); continue
                        ok.append(dict(v=int(j0*G + i), di=di, th=round(math.degrees(th)), tilt=round(math.degrees(tl)), bite_mm=bite*1000, q_open_mm=qo*1000, sign=sg,
                                       tip=tip.round(5).tolist(), approach=d.round(4).tolist(), closing=c.round(4).tolist(), n_between=int(len(idx)),
                                       right_clear_mm=round(float(kdr.query(Wc)[0].min())*1000, 1), down=round(float(-d[2]), 2)))
print("rejections", json.dumps(rej)); print("feasible", len(ok))
ok.sort(key=lambda r: (-r["right_clear_mm"]))
for r in ok[:10]: print({k: r[k] for k in ("v", "th", "tilt", "bite_mm", "q_open_mm", "sign", "n_between", "right_clear_mm", "down")})
json.dump(dict(rejections=rej, feasible=ok), open(sys.argv[4], "w"), indent=1)
