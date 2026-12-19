"""CPU audit of the ORIGINAL four-fold (authored wrap, 36x36): layer order, corner hook check, per-flap free length vs length
needed to go over the wall, local stretch vs the flat sheet, flap centre of mass.  Method follows sim-forge layer_order.py /
INBOX3 length bookkeeping, re-implemented for this grid (no code copied).
python3 geom_audit.py authored_wrap.npy [settled.npz]"""
import sys, json, numpy as np
from scipy.spatial import cKDTree
W = np.load(sys.argv[1]); G = 36; h = 0.0139
rc = np.array([divmod(i, G) for i in range(G*G)])              # (row j, col i)
BOX_MIN = np.array([0.185, -0.135]); BOX_MAX = np.array([0.415, 0.135]); TOP = 0.957
def flap(i):
    r, c = rc[i]; f = []
    if r < 10: f.append("j0")
    if r >= G - 10: f.append("j35")
    if c < 10: f.append("i0")
    if c >= G - 10: f.append("i35")
    return f
lab = [flap(i) for i in range(G*G)]
def audit(P, tag):
    out = dict(tag=tag)
    # ---- layer order (who lies over whom within 12 mm xy, dz > 2 mm)
    kd = cKDTree(P[:, :2]); over = {}
    for i in range(G*G):
        for j in kd.query_ball_point(P[i, :2], 0.012):
            if abs(rc[i, 0] - rc[j, 0]) <= 3 and abs(rc[i, 1] - rc[j, 1]) <= 3: continue
            dz = P[j, 2] - P[i, 2]
            if dz > 0.002:
                for a in (lab[i] or ["base"]):
                    for b in (lab[j] or ["base"]):
                        if a != b: over[(b, a)] = over.get((b, a), 0) + 1
    out["over_counts"] = {f"{b} over {a}": n for (b, a), n in sorted(over.items()) if n >= 5}
    # ---- corner hook: in each 10x10 corner square (shared by two flaps) look for a column whose two outer rows straddle the
    #      other flap's edge band (one above, one below) = paper-clip hook like STICK
    hooks = {}
    for (rs, cs, name) in (((0, 10), (0, 10), "j0/i0"), ((0, 10), (G-10, G), "j0/i35"), ((G-10, G), (0, 10), "j35/i0"), ((G-10, G), (G-10, G), "j35/i35")):
        ids = [r*G + c for r in range(*rs) for c in range(*cs)]; Q = P[ids]; kq = cKDTree(Q[:, :2]); n = 0
        for a_, i in enumerate(ids):
            nb = [ids[b] for b in kq.query_ball_point(P[i, :2], 0.008) if abs(rc[ids[b], 0] - rc[i, 0]) + abs(rc[ids[b], 1] - rc[i, 1]) > 4]
            zs = np.array([P[b, 2] for b in nb])
            if len(zs) and (zs > P[i, 2] + 0.002).any() and (zs < P[i, 2] - 0.002).any(): n += 1
        hooks[name] = n
    out["corner_sandwiched_vertices"] = hooks
    # ---- per flap: hinge row (where the sheet leaves the wall going up), free length hinge->edge (flat), length needed to
    #      reach over the wall top and 30 mm beyond, COM of the flap part above the hinge
    L = {}
    for name, rows, axis, sgn, wall in (("j0", range(0, 12), 0, +1, BOX_MAX[0]), ("j35", range(G-1, G-13, -1), 0, -1, BOX_MIN[0]),
                                        ("i0", range(0, 12), 1, -1, BOX_MIN[1]), ("i35", range(G-1, G-13, -1), 1, +1, BOX_MAX[1])):
        res = []
        for k in range(12, 24, 3):                           # sample mid-span lines
            line = [(r*G + k) if name.startswith("j") else (k*G + r) for r in rows]
            Pl = P[line]
            hug = [n for n, p in enumerate(Pl) if abs(p[axis] - wall) < 0.012 and p[2] < TOP]
            if not hug: res.append(None); continue
            hi = max(hug, key=lambda n: Pl[n, 2]); free_flat = hi*h
            need = (TOP - Pl[hi, 2]) + 0.030                   # up the wall to the top, then 30 mm over it
            seg = Pl[:hi + 1]; com = seg.mean(0)
            res.append(dict(hinge_z=round(float(Pl[hi, 2]), 3), free_flat_mm=round(free_flat*1000, 1), need_mm=round(need*1000, 1),
                            spare_mm=round((free_flat - need)*1000, 1), com_inside_wall_mm=round(float(sgn*(wall - com[axis]))*1000, 1)))
        L[name] = res
    out["length_budget"] = L
    # ---- local stretch vs the flat sheet (per region)
    T = []
    for j in range(G - 1):
        for i in range(G - 1):
            v = j*G + i; T += [(v, v+1, v+G+1), (v, v+G+1, v+G)]
    T = np.array(T); E = np.unique(np.sort(np.r_[T[:, [0, 1]], T[:, [1, 2]], T[:, [0, 2]]], axis=1), axis=0)
    flat = np.array([h*np.hypot(*(rc[a] - rc[b])) for a, b in E]); s = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1)/flat - 1
    corner = np.array([(rc[a, 0] < 10 or rc[a, 0] >= G-10) and (rc[a, 1] < 10 or rc[a, 1] >= G-10) for a, b in E])
    out["strain_vs_flat"] = dict(corner=dict(p5=round(float(np.percentile(s[corner], 5))*100, 1), med=round(float(np.median(s[corner]))*100, 1), p95=round(float(np.percentile(s[corner], 95))*100, 1)),
                                 other=dict(p5=round(float(np.percentile(s[~corner], 5))*100, 1), med=round(float(np.median(s[~corner]))*100, 1), p95=round(float(np.percentile(s[~corner], 95))*100, 1)))
    return out
res = [audit(W, "authored")]
if len(sys.argv) > 2:
    Z = np.load(sys.argv[2]); P = Z["P_end"] if "P_end" in Z.files else Z["settled"]
    if len(P) == G*G: res.append(audit(P, sys.argv[2]))
print(json.dumps(res, indent=1, ensure_ascii=False))
