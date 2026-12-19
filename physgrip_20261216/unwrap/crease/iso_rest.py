"""Near-isometric crease rest for the ORIGINAL four-fold, solved once at initialisation (never changed during the run).
Find R close to the authored wrap W such that every grid triangle edge has its FLAT length (no in-plane memory of the
non-isometric authored metric), and layers that overlap in W stay >= --sep apart in R (so PhysX self-collision, which filters
pairs closer than 2*restOffset in the rest shape, is kept - sim-forge CREASE finding). Same vertex count / connectivity / area.
python3 iso_rest.py --authored ../../newton_rig/authored_wrap.npy --refine 2 --out iso_rest_r2.npy"""
import argparse, numpy as np, time
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
from scipy.spatial import cKDTree
ap = argparse.ArgumentParser()
ap.add_argument("--authored", required=True); ap.add_argument("--refine", type=int, default=2); ap.add_argument("--out", required=True)
ap.add_argument("--sep", type=float, default=0.004); ap.add_argument("--w_edge", type=float, default=10.0); ap.add_argument("--w_anchor", type=float, default=0.3)
ap.add_argument("--w_sep", type=float, default=5.0); ap.add_argument("--iters", type=int, default=3)
ap.add_argument("--init", default="", help="seed: a coarser solved rest (bilinearly refined) instead of the authored wrap"); ap.add_argument("--nfev", type=int, default=60)
a = ap.parse_args()
W0 = np.load(a.authored); G0 = int(round(np.sqrt(len(W0)))); k = a.refine; G = (G0 - 1)*k + 1
Pg = W0.reshape(G0, G0, 3); W = np.zeros((G, G, 3))
for jj in range(G):
    for ii in range(G):
        j0, i0 = min(jj//k, G0 - 2), min(ii//k, G0 - 2); v, u = jj/k - j0, ii/k - i0
        W[jj, ii] = (1-u)*(1-v)*Pg[j0, i0] + u*(1-v)*Pg[j0, i0+1] + (1-u)*v*Pg[j0+1, i0] + u*v*Pg[j0+1, i0+1]
W = W.reshape(-1, 3); N = len(W)
T = []
for j in range(G - 1):
    for i in range(G - 1):
        v = j*G + i; T += [(v, v+1, v+G+1), (v, v+G+1, v+G)]
T = np.array(T); E = np.unique(np.sort(np.r_[T[:, [0, 1]], T[:, [1, 2]], T[:, [0, 2]]], axis=1), axis=0)
rc = np.array([divmod(i, G) for i in range(N)])
Lw = np.linalg.norm(W[E[:, 0]] - W[E[:, 1]], axis=1); h = float(np.median(Lw[Lw < np.percentile(Lw, 60)]))
L0 = h*np.hypot(*(rc[E[:, 0]] - rc[E[:, 1]]).T)                       # flat edge lengths (same grid, same area as the flat sheet)
def sep_pairs(P):
    kd = cKDTree(P); pr = np.array(sorted(kd.query_pairs(a.sep*1.5)))
    if len(pr) == 0: return np.zeros((0, 2), int)
    far = np.abs(rc[pr[:, 0]] - rc[pr[:, 1]]).max(1) > 3*k             # not grid neighbours = different layers
    return pr[far]
def solve(R0, pairs):
    nE, nP = len(E), len(pairs)
    def fun(x):
        R = x.reshape(-1, 3); d = np.linalg.norm(R[E[:, 0]] - R[E[:, 1]], axis=1)
        r_e = a.w_edge*(d - L0)/L0
        r_a = a.w_anchor*(R - W).ravel()/h
        if nP: dp = np.linalg.norm(R[pairs[:, 0]] - R[pairs[:, 1]], axis=1); r_s = a.w_sep*np.minimum(0.0, dp - a.sep)/a.sep
        else: r_s = np.zeros(0)
        return np.r_[r_e, r_a, r_s]
    S = lil_matrix((nE + 3*N + nP, 3*N), dtype=int)
    for r, (p, q) in enumerate(E):
        S[r, 3*p:3*p+3] = 1; S[r, 3*q:3*q+3] = 1
    for i in range(3*N): S[nE + i, i] = 1
    for r, (p, q) in enumerate(pairs):
        S[nE + 3*N + r, 3*p:3*p+3] = 1; S[nE + 3*N + r, 3*q:3*q+3] = 1
    res = least_squares(fun, R0.ravel(), jac_sparsity=S.tocsr(), method="trf", x_scale="jac", max_nfev=a.nfev, verbose=0)
    return res.x.reshape(-1, 3)
t0 = time.time(); R = W.copy()
if a.init:
    S0 = np.load(a.init).reshape(G0, G0, 3); Rr = np.zeros((G, G, 3))
    for jj in range(G):
        for ii in range(G):
            j0, i0 = min(jj//k, G0 - 2), min(ii//k, G0 - 2); v, u = jj/k - j0, ii/k - i0
            Rr[jj, ii] = (1-u)*(1-v)*S0[j0, i0] + u*(1-v)*S0[j0, i0+1] + (1-u)*v*S0[j0+1, i0] + u*v*S0[j0+1, i0+1]
    R = Rr.reshape(-1, 3)
for it in range(a.iters):
    pairs = sep_pairs(R); R = solve(R, pairs)
    d = np.linalg.norm(R[E[:, 0]] - R[E[:, 1]], axis=1)/L0 - 1
    pr = sep_pairs(R); dmin = float(np.linalg.norm(R[pr[:, 0]] - R[pr[:, 1]], axis=1).min()) if len(pr) else float("nan")
    print("iter %d: edge strain vs flat |p95| %.2f%% max %.2f%%, shift from authored median %.1f / max %.1f mm, layer pairs %d, min layer gap %.1f mm (%.0f s)"
          % (it, np.percentile(np.abs(d), 95)*100, np.abs(d).max()*100, np.median(np.linalg.norm(R - W, axis=1))*1000, np.linalg.norm(R - W, axis=1).max()*1000, len(pr), dmin*1000, time.time() - t0), flush=True)
dW = np.linalg.norm(W[E[:, 0]] - W[E[:, 1]], axis=1)/L0 - 1
print("authored wrap for comparison: edge strain vs flat |p95| %.1f%% max %.1f%%" % (np.percentile(np.abs(dW), 95)*100, np.abs(dW).max()*100))
np.save(a.out, R); np.save(a.out.replace(".npy", "_authored.npy"), W); print("saved", a.out, R.shape)
