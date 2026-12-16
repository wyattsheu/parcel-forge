"""grasp_feasibility_sweep.py — CPU-only check: does ANY pinch pose of the FR3 hook gripper exist on the settled environment wrap
(mug in the carton, lids open) that (a) has >= 3 wrap vertices between the open pads, (b) does not put the hand / fingers /
link7 colliders into the carton walls, lids, mug collision hull or table, and (c) does not plough wrap vertices into the hand?

Poses: every free-edge vertex of the 4 flaps (corners excluded) x 12 approach directions in the local sheet plane (30 deg steps)
x closing axis = +-local normal x straddle 30 / 50 mm.  Usage: python6 grasp_feasibility_sweep.py runs/sweep_fm1_scene.npz
"""
import sys, json, math, numpy as np
from pxr import Usd, UsdGeom
from scipy.spatial import cKDTree, Delaunay
USD = "/isaac-sim/test_scripts/wyattsheu/bobble_warp/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd"
TIP = 0.1574; TABLE_Z = 0.8335
st = Usd.Stage.Open(USD); B = "/World/FrankaDualARM_with_WorkTable/RightARM/Geometry/base/"; xc = UsdGeom.XformCache()
H = np.array(xc.GetLocalToWorldTransform(st.GetPrimAtPath(B + "panda_hand")), float).T
def pts(path):
    out = []
    for p in Usd.PrimRange(st.GetPrimAtPath(path)):
        if p.IsA(UsdGeom.Mesh) and "collision" in str(p.GetPath()).lower() or (p.IsA(UsdGeom.Mesh) and "CustomGripper/geometry" in str(p.GetPath())):
            M = np.array(xc.GetLocalToWorldTransform(p), float).T; P = np.array(UsdGeom.Mesh(p).GetPointsAttr().Get(), float)
            out.append((np.linalg.inv(H) @ (M @ np.c_[P, np.ones(len(P))].T)).T[:, :3])
    return np.vstack(out) if out else np.zeros((0, 3))
def allmesh(path):
    out = []
    for p in Usd.PrimRange(st.GetPrimAtPath(path)):
        if p.IsA(UsdGeom.Mesh):
            M = np.array(xc.GetLocalToWorldTransform(p), float).T; P = np.array(UsdGeom.Mesh(p).GetPointsAttr().Get(), float)
            out.append((np.linalg.inv(H) @ (M @ np.c_[P, np.ones(len(P))].T)).T[:, :3])
    return np.vstack(out)
HAND = allmesh(B + "panda_hand"); LF = allmesh(B + "panda_leftfinger/CustomGripper/geometry"); RF = allmesh(B + "panda_rightfinger/CustomGripper/geometry")
L7 = allmesh(B + "fr3v2_1_link7")
rng = np.random.default_rng(0); sub = lambda X, n: X[rng.choice(len(X), min(len(X), n), replace=False)]
HAND_L7 = sub(np.vstack([HAND, L7]), 3000); LFs = sub(LF, 1500); RFs = sub(RF, 1500)
def body_at(q):                                          # fingers authored at q = 40 mm; left finger on +y, right on -y in the hand frame
    return np.vstack([HAND_L7, LFs + np.array([0, q - 0.040, 0]), RFs - np.array([0, q - 0.040, 0])])
BODIES = [body_at(q) for q in (0.040, 0.030, 0.020, 0.010, 0.0066)]
BODY = BODIES[0]
pad_ok = lambda L: (np.abs(L[:, 0]) <= 0.0105) & (np.abs(L[:, 1]) <= 0.034) & (L[:, 2] >= TIP - 0.08) & (L[:, 2] <= TIP)
z = np.load(sys.argv[1], allow_pickle=True); P0 = z["P0"]; TRI = z["tri"]; G = int(z["G"]); cubes = z["cubes"]; hulls = [Delaunay(h) for h in z["mug_hulls"]]
A, Bv, C = (P0[TRI[:, k]] for k in range(3)); N = np.cross(Bv - A, C - A); vn = np.zeros_like(P0)
for k in range(3): np.add.at(vn, TRI[:, k], N)
vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
kd = cKDTree(P0)
def in_cubes(W):
    hit = np.zeros(len(W), bool)
    for Mc in cubes:
        L = (np.linalg.inv(Mc) @ np.c_[W, np.ones(len(W))].T).T[:, :3]; hit |= np.all(np.abs(L) <= 0.5 + 0.002/np.linalg.norm(Mc[:3, :3], axis=0), axis=1)
    return hit
edges = {"j0": np.arange(G), "j1": (G - 1)*G + np.arange(G), "i0": np.arange(G)*G, "i1": np.arange(G)*G + G - 1}
stats = dict(poses=0, pad3=0, no_env_collision=0, no_plough=0); best = []
for nm, ev in edges.items():
    for v in ev[4:-4]:
        v = int(v); n = vn[v]; t1 = np.cross(n, [0, 0, 1.0]); t1 = t1/np.linalg.norm(t1) if np.linalg.norm(t1) > 1e-6 else np.array([1.0, 0, 0]); t2 = np.cross(n, t1)
        for k in range(12):
            th = k*math.pi/6; d = math.cos(th)*t1 + math.sin(th)*t2
            for sgn in (1, -1):
                c = sgn*n; x = np.cross(c, d); R = np.c_[x, c, d]
                for strad in (0.03, 0.05):
                    stats["poses"] += 1
                    tip = P0[v] + d*strad; Hw = np.eye(4); Hw[:3, :3] = R; Hw[:3, 3] = tip - R[:, 2]*TIP
                    Lw = (np.linalg.inv(Hw) @ np.c_[P0, np.ones(len(P0))].T).T[:, :3]
                    if pad_ok(Lw).sum() < 3: continue
                    stats["pad3"] += 1
                    bad = False
                    for Bq in BODIES:                 # the whole closing stroke must be free of rigid obstacles
                        Wq = (Hw @ np.c_[Bq, np.ones(len(Bq))].T).T[:, :3]
                        if (Wq[:, 2] < TABLE_Z + 0.002).any() or in_cubes(Wq).any() or any((h.find_simplex(Wq) >= 0).any() for h in hulls): bad = True; break
                    if bad: continue
                    W = (Hw @ np.c_[BODY, np.ones(len(BODY))].T).T[:, :3]
                    stats["no_env_collision"] += 1
                    dmin, _ = cKDTree(W).query(P0); plough = int(((dmin < 0.004) & ~pad_ok(Lw)).sum())
                    if plough > 3: continue
                    stats["no_plough"] += 1
                    best.append(dict(edge=nm, v=v, approach=d.round(3).tolist(), closing=c.round(3).tolist(), straddle=strad, n_pad=int(pad_ok(Lw).sum()), plough=plough, tip=tip.round(4).tolist()))
best.sort(key=lambda b: (-b["n_pad"], b["plough"]))
print(json.dumps(dict(file=sys.argv[1], **stats, feasible_examples=best[:5])))
