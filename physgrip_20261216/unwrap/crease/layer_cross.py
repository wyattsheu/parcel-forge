"""Count interlayer crossings of the wrap between two states (self-collision filter check).
For every vertex, take the nearby triangles (start pose, < 10 mm) that belong to another layer (all three corners > 30 mm away on the flat grid) and whose projection contains
the vertex; a crossing = the signed distance to that triangle changes sign between start and end while staying within 10 mm. Usage: layer_cross.py file_diag.npz [...]"""
import sys, numpy as np
from scipy.spatial import cKDTree
for f in sys.argv[1:]:
    D = np.load(f); P0, P1, T = D["P_start"], D["P_end"], D["tri"]; G = int(round(np.sqrt(len(P0)))); h = 0.007/ (2 if G > 40 else 1)
    ij = np.array(np.divmod(np.arange(G*G), G)).T*h; C0 = P0[T].mean(1); kd = cKDTree(C0); n_pairs = 0; cross = []; dmin1 = []
    for i in range(len(P0)):
        for t in kd.query_ball_point(P0[i], 0.010):
            if np.linalg.norm(ij[T[t]] - ij[i], axis=1).min() <= 0.030: continue
            a, b, c = P0[T[t]]; n = np.cross(b - a, c - a); nn = np.linalg.norm(n)
            if nn < 1e-12: continue
            n /= nn; d0 = (P0[i] - a) @ n; q = P0[i] - d0*n
            v0, v1, v2 = b - a, c - a, q - a; d00, d01, d11, d20, d21 = v0@v0, v0@v1, v1@v1, v2@v0, v2@v1; den = d00*d11 - d01*d01
            u = (d11*d20 - d01*d21)/den; w = (d00*d21 - d01*d20)/den
            if u < 0 or w < 0 or u + w > 1: continue
            a1, b1, c1 = P1[T[t]]; n1 = np.cross(b1 - a1, c1 - a1); n1 /= max(1e-12, np.linalg.norm(n1)); d1 = (P1[i] - a1) @ n1; n_pairs += 1; dmin1.append(abs(d1))
            q1 = P1[i] - d1*n1; w0, w1, w2 = b1 - a1, c1 - a1, q1 - a1; e00, e01, e11, e20, e21 = w0@w0, w0@w1, w1@w1, w2@w0, w2@w1; den1 = e00*e11 - e01*e01
            u1 = (e11*e20 - e01*e21)/den1; x1 = (e00*e21 - e01*e20)/den1; inside1 = u1 >= 0 and x1 >= 0 and u1 + x1 <= 1     # still over the same triangle at the end (not slid past its edge)
            if np.sign(d0) != np.sign(d1) and abs(d1) < 0.010 and inside1: cross.append((i, int(t), round(d0*1000, 2), round(d1*1000, 2), "filtered" if abs(d0) < 0.006 else "active"))
    vs = sorted(set(c[0] for c in cross)); nf = sum(1 for c in cross if c[4] == "filtered")
    print("%s: vertex-over-other-layer pairs %d, crossings %d (vertices %d; started within the 6 mm filter band: %d), end |d| < 1 mm: %d, rows %s" % (f, n_pairs, len(cross), len(vs), nf, int((np.array(dmin1) < 0.001).sum()), sorted(set(v//G for v in vs))[:15]))
