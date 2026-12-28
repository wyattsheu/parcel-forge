"""Hold monitor (2026-12-21, Codex item 4): judge the grip from the CURRENT sheet in the hand frame, not from the vertices pinched at close.
pad_state(P, tri, T_hand, q1, q2) -> sheet area (mm^2) inside the effective pad volume (triangles subdivided n x n), vertices inside, gap (mm).
Effective pad volume (hand frame): |x| <= 5 mm (10 mm wide face), |y| <= face + 2.5 mm (half sheet thickness + margin), TIP - 20 mm <= z <= TIP.
Usage as a test: python hold_monitor.py trace.npz events.json  -> per-sample area / gap, and the first sample where the grip is lost."""
import sys, json, numpy as np
TIP = 0.1574; QOFF = 0.0056
def _sub(P, tri, n=4):
    A, B, C = P[tri[:, 0]], P[tri[:, 1]], P[tri[:, 2]]; pts = []; w = []
    for i in range(n + 1):
        for j in range(n + 1 - i):
            a = i/n; b = j/n; pts.append(A + a*(B - A) + b*(C - A))
    area = 0.5*np.linalg.norm(np.cross(B - A, C - A), axis=1); k = (n + 1)*(n + 2)//2
    return np.stack(pts, 1).reshape(-1, 3), np.repeat(area/k, k)
def pad_state(P, tri, T, q1, q2, n=4, width_scale=1.):
    face = 0.5*(q1 + q2) - QOFF; c = T[:3, 3] + T[:3, 2]*TIP*0.5
    near = np.where(np.linalg.norm(P - c, axis=1) < 0.12)[0]
    if len(near) == 0: return dict(area_mm2=0.0, n_vert=0, vin=[], gap_mm=round((q1 + q2 - 2*QOFF)*1000, 2))
    keep = np.isin(tri, near).all(1); X, w = _sub(P, tri[keep], n)
    L = (np.linalg.inv(T) @ np.c_[X, np.ones(len(X))].T).T[:, :3]
    inside = (np.abs(L[:, 0]) <= 0.005 * width_scale) & (np.abs(L[:, 1]) <= face + 0.0025) & (L[:, 2] >= TIP - 0.020) & (L[:, 2] <= TIP)
    Lv = (np.linalg.inv(T) @ np.c_[P[near], np.ones(len(near))].T).T[:, :3]
    vin = near[(np.abs(Lv[:, 0]) <= 0.005 * width_scale) & (np.abs(Lv[:, 1]) <= face + 0.0025) & (Lv[:, 2] >= TIP - 0.020) & (Lv[:, 2] <= TIP)]
    return dict(area_mm2=round(float(w[inside].sum())*1e6, 1), n_vert=int(len(vin)), vin=vin.tolist(), gap_mm=round((q1 + q2 - 2*QOFF)*1000, 2))
if __name__ == "__main__":
    Z = np.load(sys.argv[1], allow_pickle=True); E = json.load(open(sys.argv[2])); tri = Z["tri"]; t = Z["t"]
    tc = [h["t"] for h in E["history"] if h["tag"] == "closed"]; tc = tc[0] if tc else None
    prev = None; lost_at = None; rows = []
    for k in range(len(t)):
        if tc is None or t[k] < tc - 1e-6: continue
        s = pad_state(Z["P"][k], tri, Z["hand"][k], Z["q"][k][-2], Z["q"][k][-1])
        fol = None
        if prev is not None:                                  # follow of vertices that are STILL inside, vs the previous sample
            com = [v for v in s["vin"] if v in prev["vin"]]
            if com: fol = round(float(np.median(Z["P"][k][com, 2] - Z["P"][prev["k"]][com, 2])*1000), 2)
        rows.append(dict(t=round(float(t[k]), 2), area_mm2=s["area_mm2"], n_vert=s["n_vert"], gap_mm=s["gap_mm"], follow_step_mm=fol))
        if lost_at is None and s["area_mm2"] < 10.0: lost_at = round(float(t[k]), 2)
        s["k"] = k; prev = s
    tags = {h["tag"]: h["t"] for h in E["history"]}
    print(json.dumps(dict(first_lost_t=lost_at, tags={k: tags[k] for k in ("closed", "lift4", "lift10", "lift20") if k in tags}, samples=rows[::3])))
