"""Face-on edge-pinch feasibility recount (CPU), per advisor 2026-12-18.
Differences from grasp_feasibility_sweep.py: the fingers are inserted only partly open (10/15/20 mm per side) and the
closing stroke is checked from that opening down; the closing axis is within 0/15/25 deg of the local sheet normal (one pad
on each face); the mug is the REAL render mesh (2 mm occupancy grid built with trimesh), not one convex hull; edge ends are
included; lids are a variable (kept at 162 deg / removed = folded fully down, outside the reach corridor).
Usage: <venv python> unwrap/sweep_faceon.py <scene_dump.npz> [out.json]"""
import sys, json, math, os
import numpy as np
import trimesh
from pxr import Usd, UsdGeom
from scipy.spatial import cKDTree

USD = "/isaac-sim/test_scripts/wyattsheu/bobble_warp/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd"
TIP = 0.1574; QOFF = 0.040 - 0.0344; TABLE_Z = 0.8335
st = Usd.Stage.Open(USD); xc = UsdGeom.XformCache(); B = "/World/FrankaDualARM_with_WorkTable/RightARM/Geometry/base/"
H = np.array(xc.GetLocalToWorldTransform(st.GetPrimAtPath(B + "panda_hand")), float).T
def allmesh(path):
    out = []
    for p in Usd.PrimRange(st.GetPrimAtPath(path)):
        if p.IsA(UsdGeom.Mesh):
            M = np.array(xc.GetLocalToWorldTransform(p), float).T; P = np.array(UsdGeom.Mesh(p).GetPointsAttr().Get(), float)
            out.append((np.linalg.inv(H) @ (M @ np.c_[P, np.ones(len(P))].T)).T[:, :3])
    return np.vstack(out)
rng = np.random.default_rng(0); sub = lambda X, n: X[rng.choice(len(X), min(len(X), n), replace=False)]
HL7 = sub(np.vstack([allmesh(B + "panda_hand"), allmesh(B + "fr3v2_1_link7")]), 3000)
LF = sub(allmesh(B + "panda_leftfinger/CustomGripper/geometry"), 1500); RF = sub(allmesh(B + "panda_rightfinger/CustomGripper/geometry"), 1500)
def body_at(q): return np.vstack([HL7, LF + np.array([0, q - 0.040, 0]), RF - np.array([0, q - 0.040, 0])])
pad_box = lambda L, q: (np.abs(L[:, 0]) <= 0.0105) & (np.abs(L[:, 1]) <= (q - QOFF)) & (L[:, 2] >= TIP - 0.08) & (L[:, 2] <= TIP)
if os.environ.get("STRIP") == "1":      # real FR3 CustomGripper inner face: 10 mm wide, flush only at hand z 0.122-0.142 and 0.152-tip
    pad_box = lambda L, q: (np.abs(L[:, 0]) <= 0.005) & (np.abs(L[:, 1]) <= (q - QOFF)) & (((L[:, 2] >= 0.122) & (L[:, 2] <= 0.142)) | ((L[:, 2] >= 0.152) & (L[:, 2] <= TIP)))

# real mug occupancy (mug body frame -> world at the settled pose)
g = st.GetPrimAtPath("/World/mug/geo"); Mg = np.array(xc.GetLocalToWorldTransform(g), float).T; Tm0 = np.array(xc.GetLocalToWorldTransform(st.GetPrimAtPath("/World/mug")), float).T
mm_ = UsdGeom.Mesh(g); Q = np.array(mm_.GetPointsAttr().Get(), float); cnt = np.array(mm_.GetFaceVertexCountsAttr().Get()); idx = np.array(mm_.GetFaceVertexIndicesAttr().Get())
F = []; k = 0
for c in cnt:
    for j in range(1, c - 1): F.append((idx[k], idx[k + j], idx[k + j + 1]))
    k += c
ML = (np.linalg.inv(Tm0) @ (Mg @ np.c_[Q, np.ones(len(Q))].T)).T[:, :3]
tm = trimesh.Trimesh(ML, np.array(F), process=False)
VOX = 0.002; lo = ML.min(0) - VOX; hi = ML.max(0) + VOX; shp = np.ceil((hi - lo)/VOX).astype(int) + 1
gx, gy, gz = [lo[i] + np.arange(shp[i])*VOX for i in range(3)]
GP = np.stack(np.meshgrid(gx, gy, gz, indexing="ij"), -1).reshape(-1, 3)
cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runs", "mug_occ_2mm.npy")
if os.path.exists(cache): OCC = np.load(cache)
else:
    vg = tm.voxelized(pitch=VOX).fill()                                        # surface voxels + interior fill (no ray casts)
    OCC = vg.is_filled(GP).reshape(shp); np.save(cache, OCC)
print("mug occupancy grid", shp.tolist(), "filled", int(OCC.sum()), flush=True)

z = np.load(sys.argv[1], allow_pickle=True); P0 = z["P0"]; TRI = z["tri"]; G = int(z["G"]); cubes = z["cubes"]; Tm = np.array(z["mug_hulls"].tolist()[0]) if False else None
MUG_T = None
# mug pose at the dump: recover from the dumped hull (world) vs the local mesh is not stored -> use the settled pose saved next to the dump if present
_npz2 = sys.argv[1].replace("_scene.npz", ".npz")
if os.path.exists(_npz2): MUG_T = np.load(_npz2)["mug_end"]
else: MUG_T = Tm0
def in_mug(W):
    L = (np.linalg.inv(MUG_T) @ np.c_[W, np.ones(len(W))].T).T[:, :3]; ii = np.floor((L - lo)/VOX + 0.5).astype(int)
    ok = np.all((ii >= 0) & (ii < shp), axis=1); out = np.zeros(len(W), bool); out[ok] = OCC[ii[ok, 0], ii[ok, 1], ii[ok, 2]]; return out
NAMES = ["bottom", "wall+y", "wall-y", "wall-x", "wall+x", "pad_collider", "lid+y", "lid-y", "lid-x", "lid+x"]
CINV = [np.linalg.inv(C) for C in cubes]
def cube_hits(W, use_lids=True):
    out = set(); Wh = np.c_[W, np.ones(len(W))].T
    for k_, Ci in enumerate(CINV):
        L = (Ci @ Wh).T[:, :3]
        if (np.abs(L) <= 0.5).all(1).any(): out.add(NAMES[k_])
    return out
A, Bv, C = (P0[TRI[:, k]] for k in range(3)); N = np.cross(Bv - A, C - A); vn = np.zeros_like(P0)
for k in range(3): np.add.at(vn, TRI[:, k], N)
vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
edges = {"j0": np.arange(G), "j35": (G - 1)*G + np.arange(G), "i0": np.arange(G)*G, "i35": np.arange(G)*G + G - 1}
def Rax(ax, an):
    ax = ax/np.linalg.norm(ax); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + math.sin(an)*K + (1 - math.cos(an))*K @ K
stats = {}; free = []
S = dict(poses=0, two_faced=0, free_lids162=0, free_lids_removed=0, hits={})
BODY_CACHE = {}
def bodyq(q):
    if q not in BODY_CACHE: BODY_CACHE[q] = np.c_[body_at(q), np.ones(len(HL7) + len(LF) + len(RF))].T
    return BODY_CACHE[q]
if os.environ.get("CANDCHECK"):
    # [cand] score saved free poses: orthogonalised frame, real-strip points on the TARGET flap within +-6 rows/cols of v,
    # full approach-path collision (tip-0.12*d -> tip) and closing stroke, against mug / table / carton; keeps q_open_mm, v, straddle
    src, outp = os.environ["CANDCHECK"].split(",")
    FREE = json.load(open(src))["free"]; rcv = np.array([divmod(i, G) for i in range(len(P0))]); kf = (G - 1)//35
    def flap_of(r): return "j0" if r < 10*kf else ("j35" if r >= G - 10*kf else "")
    OUT = []
    for idx, fr in enumerate(FREE):
        if fr["lids"] != "lids162" or fr["edge"] not in ("j0", "j35"): continue
        d = np.array(fr["approach"], float); d /= np.linalg.norm(d); c = np.array(fr["closing"], float); c -= d*(c @ d); c /= np.linalg.norm(c)
        R = np.c_[np.cross(c, d), c, d]; tip = np.array(fr["tip"], float); q = fr["q_open_mm"]/1000.0; v = fr["v"]
        Hw = np.eye(4); Hw[:3, :3] = R; Hw[:3, 3] = tip - d*TIP
        Lw = (np.linalg.inv(Hw) @ np.c_[P0, np.ones(len(P0))].T).T[:, :3]; ins = np.where(pad_box(Lw, q))[0]
        tgt = [i for i in ins if flap_of(rcv[i, 0]) == fr["edge"]]
        near = [i for i in tgt if abs(rcv[i, 0] - rcv[v, 0]) <= 6 and abs(rcv[i, 1] - rcv[v, 1]) <= 6]
        rec = dict(idx=idx, edge=fr["edge"], v=v, straddle=fr["straddle"], q_open_mm=fr["q_open_mm"], tilt=fr["tilt"], approach_down_deg=fr["approach_down_deg"],
                   n_strip=int(len(ins)), n_target=len(tgt), n_near=len(near), tip=fr["tip"], approach=d.round(4).tolist(), closing=c.round(4).tolist())
        rec["coarse_ok"] = bool(len(ins) >= 4 and len(near) == len(ins))
        hits = set(); first = None
        for kk, s_ in enumerate(np.linspace(0.12, 0.0, 13)):                  # approach path at q_open
            H2 = Hw.copy(); H2[:3, 3] -= d*s_; Wq = (H2 @ bodyq(q)).T[:, :3]
            h_ = set()
            if (Wq[:, 2] < TABLE_Z + 0.002).any(): h_.add("table")
            if in_mug(Wq).any(): h_.add("mug")
            h_ |= {x for x in cube_hits(Wq) if not x.startswith("lid")}
            if h_ and first is None: first = (round(float(s_)*1000), sorted(h_))
            hits |= h_
        for qq in np.linspace(q, 0.0066, 5):                                   # closing stroke at the tip
            Wq = (Hw @ bodyq(float(qq))).T[:, :3]
            if in_mug(Wq).any(): hits.add("mug(close)")
        rec["path_hits"] = sorted(hits); rec["first_hit_mm_before_tip"] = first; rec["path_ok"] = not hits
        OUT.append(rec)
    json.dump(OUT, open(outp, "w"), indent=1)
    ok = [r for r in OUT if r["coarse_ok"] and r["path_ok"]]
    print("CANDCHECK j0/j35 lids162: %d  coarse_ok %d  coarse+path_ok %d  (straddle 0.02: %d)" % (len(OUT), sum(r["coarse_ok"] for r in OUT), len(ok), sum(r["straddle"] < 0.03 for r in ok)))
    for want in (237, 81, 82, 83):
        r = next((r for r in OUT if r["idx"] == want), None); print("#%d" % want, json.dumps(r) if r else "not j0/j35-lids162")
    sys.exit(0)
for nm, ev in edges.items():
    for v in ev[1:-1][::3]:
        v = int(v); n = vn[v]
        for sgn in (1, -1):
            n0 = sgn*n; t1 = np.cross(n0, [0, 0, 1.0]); t1 = t1/np.linalg.norm(t1) if np.linalg.norm(t1) > 1e-6 else np.array([1.0, 0, 0]); t2 = np.cross(n0, t1)
            for tilt in (0, 15, 25):
                for kt in ((0,) if tilt == 0 else range(0, 360, 90)):
                    c = Rax(np.cos(math.radians(kt))*t1 + np.sin(math.radians(kt))*t2, math.radians(tilt)) @ n0 if tilt else n0
                    u1 = np.cross(c, [0, 0, 1.0]); u1 = u1/np.linalg.norm(u1) if np.linalg.norm(u1) > 1e-6 else np.array([1.0, 0, 0]); u2 = np.cross(c, u1)
                    for kd in range(12):
                        d = math.cos(kd*math.pi/6)*u1 + math.sin(kd*math.pi/6)*u2
                        if d[2] > 0.3: continue
                        x = np.cross(c, d); R = np.c_[x, c, d]
                        for q_open in (0.010, 0.015, 0.020):
                            for strad in (0.02, 0.035):
                                S["poses"] += 1
                                tip = P0[v] + d*strad; Hw = np.eye(4); Hw[:3, :3] = R; Hw[:3, 3] = tip - R[:, 2]*TIP
                                Lw = (np.linalg.inv(Hw) @ np.c_[P0, np.ones(len(P0))].T).T[:, :3]
                                inbox = pad_box(Lw, q_open)
                                if inbox.sum() < 2: continue
                                S["two_faced"] += 1; hit = set()
                                for q in (q_open, 0.0066):
                                    Wq = (Hw @ bodyq(q)).T[:, :3]
                                    if (Wq[:, 2] < TABLE_Z + 0.002).any(): hit.add("table")
                                    if in_mug(Wq).any(): hit.add("mug")
                                    if "table" in hit or "mug" in hit: break
                                    hit |= cube_hits(Wq)
                                for h_ in hit: S["hits"][h_] = S["hits"].get(h_, 0) + 1
                                lids_only = bool(hit) and all(h_.startswith("lid") for h_ in hit)
                                if hit and not lids_only: continue
                                W0 = (Hw @ bodyq(q_open)).T[:, :3]; dmin, _ = cKDTree(W0).query(P0); plough = int(((dmin < 0.004) & ~inbox).sum())
                                key = "lids_removed" if lids_only else "lids162"
                                if lids_only: S["free_lids_removed"] += 1
                                else: S["free_lids162"] += 1; S["free_lids_removed"] += 1
                                free.append(dict(lids=key, edge=nm, v=v, tilt=tilt, q_open_mm=q_open*1000, straddle=strad, n_pad=int(inbox.sum()), plough=plough,
                                                 tip=tip.round(4).tolist(), approach=d.round(3).tolist(), closing=c.round(3).tolist(), approach_down_deg=round(math.degrees(math.asin(max(-1, min(1, -d[2])))), 1)))
    print("edge", nm, "done", json.dumps(S), flush=True)
stats = S
free.sort(key=lambda r: (r["plough"], -r["n_pad"]))
out = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1].replace("_scene.npz", "_faceon.json")
json.dump(dict(stats=stats, free=free), open(out, "w"), indent=1)
print(json.dumps(dict(stats=stats, n_free=len(free), best=free[:6])))
