"""Offline self-penetration check of the wrap: count pairs of NON-adjacent wrap triangles that intersect (edge of one crossing the other).
Usage: python3 selfpen_check.py runs/<name>.npz [...]   (arrays P0 / Pc / P_h1 and tri are saved by fr3_package_task.py)"""
import sys, json
import numpy as np
from scipy.spatial import cKDTree


def seg_tri(p0, p1, a, b, c, eps=1e-12):
    """vectorised segment-triangle intersection (Moller-Trumbore on the segment p0->p1). all inputs (N,3)."""
    d = p1 - p0; e1 = b - a; e2 = c - a
    h = np.cross(d, e2); det = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(det) > eps; inv = np.where(ok, 1.0/np.where(ok, det, 1.0), 0.0)
    s = p0 - a; u = np.einsum("ij,ij->i", s, h)*inv
    q = np.cross(s, e1); v = np.einsum("ij,ij->i", d, q)*inv; t = np.einsum("ij,ij->i", e2, q)*inv
    return ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)


def count(P, T):
    C = P[T].mean(1); r = np.linalg.norm(P[T] - C[:, None], axis=2).max(1)
    pairs = cKDTree(C).query_pairs(2*float(r.max()), output_type="ndarray")
    if len(pairs) == 0: return 0, 0
    i, j = pairs[:, 0], pairs[:, 1]
    share = np.array([len(set(T[x]) & set(T[y])) > 0 for x, y in zip(i, j)])
    i, j = i[~share], j[~share]
    hit = np.zeros(len(i), bool)
    for (A, B) in ((i, j), (j, i)):
        for e0, e1 in ((0, 1), (1, 2), (2, 0)):
            hit |= seg_tri(P[T[A, e0]], P[T[A, e1]], P[T[B, 0]], P[T[B, 1]], P[T[B, 2]])
    return int(hit.sum()), int(len(i))


for f in sys.argv[1:]:
    z = np.load(f); T = z["tri"]; out = {"run": f.split("/")[-1]}
    for k in ("P0", "Pc", "P_h1"):
        if k in z: n, cand = count(z[k], T); out[k] = dict(intersecting_pairs=n, candidate_pairs=cand)
    print(json.dumps(out))
