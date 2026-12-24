"""Handover planner v3 (2026-12-21, Codex audit): q_open_mm is the FINGER JOINT position (mm) everywhere; face = q - QOFF; pad clearance = 2(q - QOFF); closed hand modelled at the actual close command Q_CLOSE.
Was v2 (advisor 2026-12-20): approaches 45-90 deg DOWN at all headings (the FR3 reach envelope), closing axis =
local sheet normal projected perpendicular to the approach, accepted only inside the real-finger rig window (off-normal <= 40 deg
at bite 3/5 mm, <= 60 deg at bite 10 mm); straddle required (the two finger tips on opposite sides of the local sheet plane);
sheet strikes against vertices AND triangle centroids; right hand at its measured pose/q; mug, carton, right-hand clearance.
Also prints a per-patch tilt map of the raised edge. Usage: <venv python> handover_plan2.py liftstate.npz scene.npz d0.npz out.json"""
import sys, json, os, math
import numpy as np
from scipy.spatial import cKDTree
src = open(os.path.join(os.path.dirname(__file__), "..", "sweep_faceon.py")).read()
exec(src[:src.index("# real mug occupancy")])
L = np.load(sys.argv[1], allow_pickle=True); Z = np.load(sys.argv[2], allow_pickle=True); D0 = np.load(sys.argv[3], allow_pickle=True)
P = L["P"]; P0 = L["P_before"]; G = int(L["G"]); TR = L["TR"]; qR = L["qR"][L["IF"]]; v0 = int(L["v"]); TRI = L["tri"]
dM = L["mug"] @ np.linalg.inv(D0["mug_end"])
mug = np.vstack([np.asarray(m, float) for m in Z["mug_hulls"]]); mug = (dM @ np.c_[mug, np.ones(len(mug))].T).T[:, :3]; kdm = cKDTree(mug)
cubes = Z["cubes"]; CEN = P[TRI].mean(1); SP = np.vstack([P, CEN]); kds = cKDTree(SP); NV = len(P)
rc = np.array([divmod(i, G) for i in range(G*G)]); kf = (G - 1)//35
if os.environ.get("HULL") == "1":                                       # free grippers: the palm collider is the CONVEX HULL of panda_hand's collision mesh -> sample its faces densely (vertex samples left cm gaps; two_plan_r156/r177/r181 palm contacts)
    from scipy.spatial import ConvexHull as _CHh
    from pxr import UsdPhysics
    _hp = None
    for _q in Usd.PrimRange(st.GetPrimAtPath(B + "panda_hand")):
        if _q.IsA(UsdGeom.Mesh) and _q.HasAPI(UsdPhysics.CollisionAPI):
            _M = np.array(xc.GetLocalToWorldTransform(_q), float).T; _Pq = np.array(UsdGeom.Mesh(_q).GetPointsAttr().Get(), float)
            _hp = (np.linalg.inv(H) @ (_M @ np.c_[_Pq, np.ones(len(_Pq))].T)).T[:, :3]
    if _hp is not None:
        _ch = _CHh(_hp); _tri = _hp[_ch.simplices]; _ar = np.linalg.norm(np.cross(_tri[:, 1] - _tri[:, 0], _tri[:, 2] - _tri[:, 0]), axis=1)/2
        _rg = np.random.default_rng(1); _k = _rg.choice(len(_tri), 4000, p=_ar/_ar.sum()); _u = _rg.random((4000, 2)); _m = _u.sum(1) > 1; _u[_m] = 1 - _u[_m]
        _S = _tri[_k, 0] + _u[:, :1]*(_tri[_k, 1] - _tri[_k, 0]) + _u[:, 1:]*(_tri[_k, 2] - _tri[_k, 0])
        HL7 = np.vstack([HL7, _S]); print("hand hull surface points added:", len(_S))
def body(q): return np.vstack([LF + np.array([0, q - 0.040, 0]), RF - np.array([0, q - 0.040, 0]), HL7])
NL = len(LF); NF = len(LF) + len(RF)
def Rz(a): c_, s_ = math.cos(a), math.sin(a); return np.array([[c_, -s_, 0], [s_, c_, 0], [0, 0, 1.0]])
def Rax(ax, a):
    ax = ax/np.linalg.norm(ax); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + math.sin(a)*K + (1 - math.cos(a))*K @ K
YAW = math.radians(float(os.environ.get("RYAW", "0"))); LEAN = math.radians(float(os.environ.get("RLEAN", "0"))); LHD = math.radians(float(os.environ.get("RLEAN_HD", "0")))
tipR = TR[:3, 3] + TR[:3, 2]*TIP                                     # right fingertip = support point; the right hand is rotated about it
Rrot = Rax(np.array([-math.sin(LHD), math.cos(LHD), 0.0]), LEAN) @ Rz(YAW); TRm = np.eye(4); TRm[:3, :3] = Rrot @ TR[:3, :3]; TRm[:3, 3] = tipR - TRm[:3, 2]*TIP
WR = (TRm[:3, :3] @ body(float(qR.mean())).T).T + TRm[:3, 3]
RARM_PTS = 0
if "RL" in L.files and os.environ.get("RARM", "1") == "1":                 # whole right arm as an obstacle (eh5 v4987 r3: the left hand hit the right fr3v2_1_link6)
    def _q2R(q):
        x, y, z, w = q
        return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
    _xc = UsdGeom.XformCache(); _Bp = "/World/FrankaDualARM_with_WorkTable/RightARM/Geometry/base/"; _extra = []
    for _k, _nm in enumerate([str(x) for x in L["RL_names"]]):
        if _nm in ("panda_leftfinger", "panda_rightfinger", "panda_hand", "fr3v2_1_link0", "fr3v2_1_link1"): continue      # hand+fingers already in WR (at the measured finger q); base links far away
        _lp = st.GetPrimAtPath(_Bp + _nm)
        if not _lp.IsValid(): continue
        _Ml = np.array(_xc.GetLocalToWorldTransform(_lp), float).T; _pts = []
        for _q in Usd.PrimRange(_lp):
            if _q.IsA(UsdGeom.Mesh):
                _M = np.array(_xc.GetLocalToWorldTransform(_q), float).T; _Q = np.array(UsdGeom.Mesh(_q).GetPointsAttr().Get(), float)
                _pts.append((np.linalg.inv(_Ml) @ (_M @ np.c_[_Q, np.ones(len(_Q))].T)).T[:, :3])
        if not _pts: continue
        _pts = np.vstack(_pts); _pts = _pts[np.random.default_rng(_k).choice(len(_pts), min(len(_pts), 1500), replace=False)]
        _T = L["RL"][_k]; _extra.append((_q2R(_T[3:]) @ _pts.T).T + _T[:3])
    if _extra: WR = np.vstack([WR] + _extra); RARM_PTS = sum(len(e) for e in _extra)
print("right-arm obstacle points (beyond the hand):", RARM_PTS)
LSW = None
if "TL" in L.files and "qL" in L.files and os.environ.get("LARM", "1") == "1":                      # replay the driver's left DLS moves on the FR3 model; every left link vs the whole right arm (eh11_t25_r1: left link6 hit right link4)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import left_sweep as LSmod
    LSW = dict(B=LSmod.base_from(L["TL"], L["qL"]), C=LSmod.link_clouds(st, "/World/FrankaDualARM_with_WorkTable/LeftARM/Geometry/base/", 600))
    LSmod.QLO, LSmod.QHI = LSmod.limits_from_usd(st, "/World/FrankaDualARM_with_WorkTable/LeftARM")      # actual scene limits for the replay clamp (same values for both arms)
    def _lchk(Fw):
        for k_, nm_ in enumerate(LSmod.LINKS):
            if k_ < 1 or nm_ not in LSW["C"]: continue
            if kdr.query((Fw[k_][:3, :3] @ LSW["C"][nm_].T).T + Fw[k_][:3, 3], distance_upper_bound=RCL)[0].min() < RCL: return True
        return False
    print("left-arm sweep on: base", LSW["B"][:3, 3].round(3).tolist())
kdr = cKDTree(WR)
# Precompute the inverse transforms and world-space bounding boxes. Only
# transform samples whose AABB overlaps the box; the OBB test is unchanged.
_BOX_INV = np.linalg.inv(cubes)
_CORNERS = np.array([[x, y, z] for x in (-.5,.5) for y in (-.5,.5) for z in (-.5,.5)])
_BOX_EXTENTS = np.asarray([_CORNERS @ m[:3,:3].T + m[:3,3] for m in cubes])
_CM = float(os.environ.get("CARTON_MARGIN", "0"))                       # free grippers: carton / lid boxes inflated by this margin (the gripper body is sampled from visual meshes, its collider is a fuller convex hull; two_plan_r167 palm hit the +x lid)
_BOX_MIN = _BOX_EXTENTS.min(axis=1) - 1e-9 - _CM
_BOX_MAX = _BOX_EXTENTS.max(axis=1) + 1e-9 + _CM
_BOX_HALF = np.array([0.5 + _CM/max(1e-9, np.linalg.norm(m[:3, k])) for m in cubes for k in range(3)]).reshape(len(cubes), 3)
def in_cubes(X):
    hit = np.zeros(len(X), bool)
    for i, inv in enumerate(_BOX_INV):
        ids = np.flatnonzero(((X >= _BOX_MIN[i]) & (X <= _BOX_MAX[i])).all(axis=1))
        if ids.size:
            local = (inv @ np.c_[X[ids], np.ones(len(ids))].T).T[:, :3]
            hit[ids] |= np.all(np.abs(local) <= _BOX_HALF[i], axis=1)
    return hit
RCL = float(os.environ.get("RCLEAR", "0.006"))
FLAP = os.environ.get("FLAP", "j35"); AX = "row" if FLAP in ("j0", "j35") else "col"; INW = -1 if FLAP in ("j35", "i35") else 1
def IX(line, along): return line*G + along if AX == "row" else along*G + line          # (line across the flap, position along the edge) -> vertex
_r0, _c0 = divmod(v0, G); j0, i0 = (_r0, _c0) if AX == "row" else (_c0, _r0)
rej = {}; ok = []; tmap = []
_rc = None
def R_(k): rej[k] = rej.get(k, 0) + 1
DI = int(os.environ.get("DI_MAX", "24"))
_SK = int(os.environ.get("DI_SKIP", "0")); _DIS = list(range(-DI, 1 - _SK)) + (list(range(max(1, _SK), DI + 1)) if os.environ.get("DI_BOTH", "0") == "1" else [])
VCACHE = {}
for di in _DIS:
    i = i0 + di
    if i < 1 or i > G - 2: continue
    for dj in (0, 1):                                    # edge row and the next row in
        j = j0 + INW*dj; pe = P[IX(j, i)]; rise = (pe[2] - P0[IX(j, i)][2])*1000
        nb = np.array([P[IX(j + INW*a_, i + b_)] for a_ in range(3) for b_ in (-1, 0, 1)]); n = np.linalg.svd(nb - nb.mean(0))[2][2]; n /= np.linalg.norm(n)
        tilt = math.degrees(math.acos(min(1, abs(n[2])))); tmap.append((int(IX(j, i)), round(rise, 1), round(tilt)))
        if rise < 8.0: R_("not_raised"); continue
        for el in [int(x) for x in os.environ.get("EL_LIST", "45,55,65,75,90").split(",")]:
            for hd in range(0, 360, int(os.environ.get('HD_STEP', '15'))):
                d = np.array([math.cos(math.radians(el))*math.cos(math.radians(hd)), math.cos(math.radians(el))*math.sin(math.radians(hd)), -math.sin(math.radians(el))])
                c0 = n - d*(n @ d)
                if np.linalg.norm(c0) < 0.2: R_("normal_along_approach"); continue
                c0 /= np.linalg.norm(c0); off = math.degrees(math.acos(min(1, abs(c0 @ n))))
                if off > float(os.environ.get("OFF_MAX", "90")): R_("off_normal_above_cap"); continue        # optional cap before any collision query (verified grips ho10/11/12 r: off 0-6 deg)
                for bite in (0.003, 0.005, 0.010):
                    if off > (60 if bite >= 0.010 else 40): R_("off_normal_outside_rig_window"); continue
                    for qo in [float(x)/1000.0 for x in os.environ.get("Q_OPEN_LIST", "10,15,19,20.6").split(",")]:      # joint positions (mm); clearance 8.8/18.8/26.8/30 mm
                        for sg in (1, -1):
                            c = sg*c0; Rh = np.c_[np.cross(c, d), c, d]
                            # tip placed so that pe sits 'bite' behind the tip along the approach (pad covers the sheet there)
                            tip = pe + d*bite; H = tip - Rh[:, 2]*TIP; face = qo - QOFF               # inner-face half clearance for joint q
                            # straddle: finger tips at +-face along c must lie on opposite sides of the local plane
                            fa = tip + c*(face + 0.002); fb = tip - c*(face + 0.002)
                            if np.sign((fa - pe) @ n) == np.sign((fb - pe) @ n): R_("no_straddle"); continue
                            B = body(qo); bad = None

                            _LM = max(0.10, float(os.environ.get("SUP_MM", "60"))/1000.0)
                            for s in np.linspace(_LM, 0.0, int(round(_LM*100)) + 1):          # free grippers: the whole approach line from SUP_MM back is checked (two_plan_r51/r53 hit the support palm coming in)                                   # the driver starts this straight line at the pre-pose 100 mm back (was checked from 60 mm only; sw_v4987_r1 finger hit the mug at 271 N before reaching the checked part)
                                W = (Rh @ B.T).T + H - d*s
                                dm_ = kdm.query(W, distance_upper_bound=0.004)[0]
                                if dm_.min() < 0.004: bad = "mug_" + ("finger" if dm_[:NF].min() < 0.004 else "hand"); break
                                ic = in_cubes(W)
                                if ic.any(): bad = "carton_" + ("finger" if ic[:NF].any() else "hand"); break
                                if s <= float(os.environ.get("SUP_MM", "60"))/1000.0 + 1e-4 and kdr.query(W, distance_upper_bound=RCL)[0].min() < RCL: bad = "hits_right_hand"; break      # support hand/arm: last 60 mm (60-100 mm ran with 0 N in swt45 r2 / swt60 r1; the 100 mm extension rejected all of them); mug/carton: whole 100 mm
                                dd, ii = kds.query(W, distance_upper_bound=0.004); hit = np.isfinite(dd)
                                if hit.any():
                                    pts = SP[np.unique(ii[hit])]; Lh = (pts - (H - d*s)) @ Rh
                                    inside = (np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= face - 0.001) & (Lh[:, 2] <= TIP + 0.001)
                                    if (~inside).any(): bad = "sheet_strike"; break
                            if bad: R_(bad); continue
                            Lh = (P - H) @ Rh; box = (np.abs(Lh[:, 0]) <= 0.005) & (np.abs(Lh[:, 1]) <= face) & (Lh[:, 2] >= TIP - max(bite, 0.004) - 0.004) & (Lh[:, 2] <= TIP)
                            idx = np.where(box)[0]
                            if len(idx) == 0: R_("no_sheet_between_pads"); continue
                            if any(abs((rc[k, 0] if AX == "row" else rc[k, 1]) - j) > 3*kf or abs((rc[k, 1] if AX == "row" else rc[k, 0]) - i) > 3*kf for k in idx): R_("other_layer_in_closing"); continue
                            Wc = (Rh @ body(float(os.environ.get("Q_CLOSE", "6.5"))/1000.0).T).T + H
                            if kdr.query(Wc, distance_upper_bound=RCL)[0].min() < RCL: R_("closed_hits_right_hand"); continue
                            if kdm.query(Wc, distance_upper_bound=0.004)[0].min() < 0.004: R_("closed_hits_mug"); continue
                            _ck = (int(j), int(i), el, hd, sg, round(qo*1000, 1), round(bite*1000, 1))   # exact bite in the key (Codex: endpoints differ by bite)                   # bite depth (<= 7 mm along the approach) does not change the transit -> cache the via / whole-arm replay result
                            if _ck in VCACHE: VIA, SEEDS = VCACHE[_ck]
                            else:
                                Bs = B[np.random.default_rng(0).choice(len(B), min(len(B), 1500), replace=False)]
                                Hpre = H - d*0.10; VIA = None if "TL" in L.files else "direct"; SEEDS = []                                                   # choose a via point whose two straight legs (live left pose -> via -> pre) clear the whole right arm
                                if "TL" in L.files:
                                    from scipy.spatial.transform import Rotation as _Rot, Slerp as _Slerp
                                    TLh = L["TL"]; _sl = _Slerp([0, 1], _Rot.from_matrix(np.stack([TLh[:3, :3], Rh])))
                                    lat = np.cross([0, 0, 1.0], d); lat = lat/max(1e-9, np.linalg.norm(lat))
                                    for vo_ in (None, np.array([0, 0, 0.06]), lat*0.08 + np.array([0, 0, 0.04]), -lat*0.08 + np.array([0, 0, 0.04])):
                                        pts_ = [Hpre] if vo_ is None else [Hpre + vo_, Hpre]
                                        ok_ = True; prev_ = TLh[:3, 3]; n_ = 0
                                        for q_, tgt_ in enumerate(pts_):
                                            for u_ in np.linspace(0.1, 1.0, 10):
                                                n_ += 1; uu_ = min(1.0, n_/(10.0*len(pts_)))
                                                Ru_ = _sl([uu_]).as_matrix()[0]; Hu_ = (1 - u_)*prev_ + u_*tgt_
                                                Wu_ = (Ru_ @ Bs.T).T + Hu_
                                                if kdr.query(Wu_, distance_upper_bound=RCL)[0].min() < RCL or kdm.query(Wu_, distance_upper_bound=0.004)[0].min() < 0.004 or in_cubes(Wu_).any(): ok_ = False; break
                                            if not ok_: break
                                            prev_ = tgt_
                                        if ok_ and LSW is not None:                                               # whole left arm, same DLS law as the driver, for the q7 seeds the driver tries
                                            Tg_ = np.eye(4); Tg_[:3, :3] = Rh; legs_ = []
                                            if vo_ is not None: Tg_[:3, 3] = Hpre + vo_; legs_.append((Tg_.copy(), 0.2, 0.2))
                                            Tg_[:3, 3] = Hpre; legs_.append((Tg_.copy(), 0.2, 0.4)); Tg_[:3, 3] = H; legs_.append((Tg_.copy(), 0.05, 0.3))
                                            SEEDS = []
                                            for sd_ in (None, 0.0, -1.5, 1.5):
                                                q0_ = np.array(L["qL"][:7], float).copy()
                                                if sd_ is not None: q0_[6] = sd_
                                                okq_, _, err_, _ = LSmod.replay(LSW["B"], q0_, legs_, _lchk, every=8)
                                                if okq_ and err_ is not None and err_ < 10: SEEDS.append(sd_); break
                                            if not SEEDS: ok_ = False
                                        if ok_: VIA = "direct" if vo_ is None else (Hpre + vo_).round(5).tolist(); break
                                VCACHE[_ck] = (VIA, SEEDS)
                            if VIA is None: R_("left_arm_or_hand_hits_right_arm_on_transit"); continue
                            ok.append(dict(v=int(IX(j, i)), flap=FLAP, rise_mm=round(rise, 1), tilt=round(tilt), el=el, hd=hd, off_normal=round(off), bite_mm=bite*1000, q_open_mm=round(qo*1000, 2), pad_clear_mm=round(2*(qo - QOFF)*1000, 2), sign=sg,
                                           tip=tip.round(5).tolist(), approach=d.round(4).tolist(), closing=c.round(4).tolist(), n_between=int(len(idx)), right_clear_mm=round(float(kdr.query(Wc)[0].min())*1000, 1), via=VIA, seeds_ok=(SEEDS if LSW is not None else None)))
RIGHT_OK = (kdm.query(WR, distance_upper_bound=0.004)[0].min() >= 0.004)
print("right hand yaw %.0f lean %.0f (heading %.0f): mug clear %s" % (math.degrees(YAW), math.degrees(LEAN), math.degrees(LHD), RIGHT_OK))
print("tilt map (v, rise mm, tilt deg) raised:", [t for t in tmap if t[1] >= 8])
print("rejections", json.dumps(dict(sorted(rej.items(), key=lambda t: -t[1])))); print("feasible", len(ok))
ok.sort(key=lambda r: (-r["right_clear_mm"], r["off_normal"]))
for r in ok[:12]: print({k: r[k] for k in ("v", "rise_mm", "tilt", "el", "hd", "off_normal", "bite_mm", "q_open_mm", "sign", "n_between", "right_clear_mm")})
json.dump(dict(planner_version=3, q_open_unit="finger_joint_mm", q_close_mm=float(os.environ.get("Q_CLOSE", "6.5")), rejections=rej, tilt_map=tmap, feasible=ok), open(sys.argv[4], "w"), indent=1)
