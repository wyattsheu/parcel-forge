"""Offline fingertip-lift planning with the REAL hand/finger collision points (closed fingers), hand straight down,
closing axis along the edge or along the outward direction; path: descend outside the edge, slide under it, lift."""
import sys, json, os
import numpy as np
from scipy.spatial import cKDTree
src = open(os.path.join(os.path.dirname(__file__), "..", "sweep_faceon.py")).read()
exec(src[:src.index("# real mug occupancy")])
Z = np.load(sys.argv[1], allow_pickle=True); P0 = Z["P0"]; G = int(Z["G"]); kf = (G - 1)//35
mug = np.vstack([np.asarray(m, float) for m in Z["mug_hulls"]]); kdm = cKDTree(mug); kds = cKDTree(P0); cubes = Z["cubes"]
rc = np.array([divmod(i, G) for i in range(G*G)])
q = 0.00584; BODY = np.vstack([LF + np.array([0, q - 0.040, 0]), RF - np.array([0, q - 0.040, 0]), HL7])   # fingers at the real closed stop (5.84 mm), not q = 0
# full hand + wrist kept (user: do not truncate the palm/wrist)
def in_cubes(X):
    h = np.zeros(len(X), bool)
    for M in cubes:
        L = (np.linalg.inv(M) @ np.c_[X, np.ones(len(X))].T).T[:, :3]; h |= np.all(np.abs(L) <= 0.5, axis=1)
    return h
out = []
FLAPS = os.environ.get("FLAPS", "j35,j0").split(",")
SPEC = {"j35": ("row", G - 1, -1), "j0": ("row", 0, 1), "i35": ("col", G - 1, -1), "i0": ("col", 0, 1)}
for fl in FLAPS:
    ax_, er, inr = SPEC[fl]
    IX = (lambda l, k: l*G + k) if ax_ == "row" else (lambda l, k: k*G + l)
    LN = (lambda j: rc[j, 0]) if ax_ == "row" else (lambda j: rc[j, 1]); AL = (lambda j: rc[j, 1]) if ax_ == "row" else (lambda j: rc[j, 0])
    for i in range(2, G - 2):
        v = IX(er, i); vin = IX(er + inr*2, i); o = P0[v] - P0[vin]; o[2] = 0
        if np.linalg.norm(o) < 1e-6: continue
        o /= np.linalg.norm(o); e = np.cross([0, 0, 1.0], o)
        for orient, cl in (("close_along_edge", e), ("close_outward", o)):
            R = np.c_[np.cross(cl, [0, 0, -1.0]), cl, [0, 0, -1.0]]
            for below in (0.006, 0.010):
                bad = None; tip0 = P0[v] + o*0.018 + np.array([0, 0, -below])
                path = [tip0 + np.array([0, 0, zz]) for zz in np.linspace(0.08, 0, 9)] + [tip0 - o*s for s in np.linspace(0.004, 0.024, 6)]
                for k, t in enumerate(path):
                    W = BODY @ R.T + (t - R[:, 2]*TIP)
                    if kdm.query(W)[0].min() < 0.002: bad = "mug"; break
                    if in_cubes(W).any(): bad = "carton"; break
                    hits = set(j for l in kds.query_ball_point(W, 0.003) for j in l)
                    if k < 9 and hits: bad = "sheet_on_descent"; break
                    if any(abs(LN(j) - er) > 3*kf or abs(AL(j) - i) > 4*kf for j in hits): bad = "other_sheet_on_slide"; break
                out.append(dict(flap=fl, i=i, v=v, orient=orient, below_mm=below*1000, bad=bad))
from collections import Counter
print("checked", len(out), Counter(r["bad"] for r in out))
ok = [r for r in out if r["bad"] is None]; print("free:", [(r["flap"], r["v"], r["orient"], r["below_mm"]) for r in ok][:30])
json.dump(ok, open(sys.argv[2], "w"), indent=1)
