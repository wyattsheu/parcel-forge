"""Offline per-body sweep (advisor 2026-12-19): move the open hand along the nominal approach (tip - 0.12 d -> tip, 1 mm steps)
of selected screen entries over the settled D0 sheet and report, for each body part (left finger / right finger / hand+link7),
the tip-to-v distance at which it first comes within 3 mm of sheet vertices, and which flap those vertices belong to.
Usage: <venv python> finger_sweep.py scene.npz screen.json idx_sign,... """
import sys, json, os
import numpy as np
from scipy.spatial import cKDTree
src = open(os.path.join(os.path.dirname(__file__), "..", "sweep_faceon.py")).read()
exec(src[:src.index("# real mug occupancy")])           # USD, TIP, QOFF, HL7, LF, RF
z = np.load(sys.argv[1], allow_pickle=True); P0 = z["P0"]; G = int(z["G"]); kf = (G - 1)//35
rc = np.array([divmod(i, G) for i in range(len(P0))])
def flap(i):
    r, c = rc[i]; return "j0" if r < 10*kf else "j35" if r >= G - 10*kf else "i0" if c < 10*kf else "i35" if c >= G - 10*kf else "mid"
kd = cKDTree(P0); O = json.load(open(sys.argv[2])); want = sys.argv[3].split(",")
for o in O:
    tag = "%d_%s" % (o["idx"], "p" if o["sign"] > 0 else "n")
    if tag not in want: continue
    d = np.array(o["approach"], float); d /= np.linalg.norm(d); c = o["sign"]*np.array(o["closing"], float); c -= d*(c @ d); c /= np.linalg.norm(c)
    R = np.c_[np.cross(c, d), c, d]; tip = np.array(o["tip"], float); q = o["q_open_mm"]/1000.0 + QOFF; v = o["v"]
    parts = dict(LF=LF + np.array([0, q - 0.040, 0]), RF=RF - np.array([0, q - 0.040, 0]), HAND=HL7)
    first = {}
    for s in np.arange(0.12, -0.0005, -0.001):
        t_ = tip - d*s; Hpos = t_ - d*TIP
        for nm, X in parts.items():
            if nm in first: continue
            W = X @ R.T + Hpos; dd, ii = kd.query(W, distance_upper_bound=0.003); hit = np.isfinite(dd)
            if hit.any():
                vs = np.unique(ii[hit]); fl = {}
                for vv in vs: fl[flap(vv)] = fl.get(flap(vv), 0) + 1
                tipv = float((P0[v] - t_) @ d)*1000
                first[nm] = dict(at_s_mm=round(s*1000), tip_to_v_along_d_mm=round(tipv, 1), n=int(len(vs)), flaps=fl, z_local_mm=round(float(np.median((X[hit])[:, 2]))*1000, 1))
    print(tag, "v%d" % v, json.dumps(first))
