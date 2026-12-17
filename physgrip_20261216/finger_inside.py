"""Point-in-finger test with the real FR3 hook-finger collision meshes (winding number). Usage: python6 finger_inside.py run.npz run.json"""
import sys, json, numpy as np
from pxr import Usd, UsdGeom
USD = "/isaac-sim/test_scripts/wyattsheu/bobble_warp/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd"
st = Usd.Stage.Open(USD); B = "/World/FrankaDualARM_with_WorkTable/RightARM/Geometry/base/"; xc = UsdGeom.XformCache()
H = np.array(xc.GetLocalToWorldTransform(st.GetPrimAtPath(B + "panda_hand")), float).T
def mesh(path):
    V, F, off = [], [], 0
    for p in Usd.PrimRange(st.GetPrimAtPath(path)):
        if p.IsA(UsdGeom.Mesh):
            g = UsdGeom.Mesh(p); M = np.array(xc.GetLocalToWorldTransform(p), float).T; P = np.array(g.GetPointsAttr().Get(), float)
            Ph = (np.linalg.inv(H) @ (M @ np.c_[P, np.ones(len(P))].T)).T[:, :3]
            cnt = np.array(g.GetFaceVertexCountsAttr().Get()); idx = np.array(g.GetFaceVertexIndicesAttr().Get()); k = 0
            for c in cnt:
                for j in range(1, c - 1): F.append((off + idx[k], off + idx[k + j], off + idx[k + j + 1]))
                k += c
            V.append(Ph); off += len(Ph)
    return np.vstack(V), np.array(F)
def winding(Q, V, F):
    A, B_, C = V[F[:, 0]][None] - Q[:, None], V[F[:, 1]][None] - Q[:, None], V[F[:, 2]][None] - Q[:, None]
    a, b, c = np.linalg.norm(A, axis=2), np.linalg.norm(B_, axis=2), np.linalg.norm(C, axis=2)
    det = np.einsum("ijk,ijk->ij", A, np.cross(B_, C))
    den = a*b*c + np.einsum("ijk,ijk->ij", A, B_)*c + np.einsum("ijk,ijk->ij", B_, C)*a + np.einsum("ijk,ijk->ij", C, A)*b
    return (2*np.arctan2(det, den)).sum(1)/(4*np.pi)
z = np.load(sys.argv[1]); r = json.load(open(sys.argv[2])); res = r["result"]
q_mm = (res["pad_gap_hold_mm"]/2 + 0.040*1000 - 34.4)   # finger joint q (mm) from pad gap: face = q - QOFF
q = q_mm/1000.0
out = {}
for nm, sgn in (("panda_leftfinger", 1), ("panda_rightfinger", -1)):
    V, F = mesh(B + nm + "/CustomGripper/geometry"); V = V.copy(); V[:, 1] += sgn*(q - 0.040)    # mesh authored at q = 0.040
    T = z["T_hold"]; P = z["P_h1"]; L = (np.linalg.inv(T) @ np.c_[P, np.ones(len(P))].T).T[:, :3]
    lo, hi = V.min(0) - 0.002, V.max(0) + 0.002; cand = np.where(np.all((L >= lo) & (L <= hi), axis=1))[0]
    w = winding(L[cand], V, F) if len(cand) else np.zeros(0)
    out[nm] = dict(candidates=int(len(cand)), inside=int((np.abs(w) > 0.5).sum()))
print(json.dumps(dict(q_mm=round(q_mm, 3), **out)))
