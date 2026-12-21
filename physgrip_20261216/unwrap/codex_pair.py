"""Small live search on the lip nearest the second arm, using measured
joint opening, hand surface samples, and both vertices and face centers.
Run in Isaac python on a liftstate.npz and d0_A_scene.npz + d0_A.npz.
"""

import numpy as np
from scipy.spatial import cKDTree
from pathlib import Path
import math, sys, json, os, time

base = Path(__file__).with_name("sweep_faceon.py")
src = base.read_text()
src = src.replace(
    "st = Usd.Stage.Open(USD)", 'st = Usd.Stage.Open(os.environ.get("SCENE_USD",USD))'
)
exec(compile(src[: src.index("# real mug occupancy")], str(base), "exec"), globals())


def plan(live, scene, settled):
    t0 = time.monotonic()
    P = live["P"]
    g = int(live["G"])
    W = live["TR"]
    qr = live["qR"][live["IF"]].mean()
    rhs = body_at(qr) @ W[:3, :3].T + W[:3, 3]
    mug = np.vstack(scene["mug_hulls"]).astype(float)
    M = live["mug"] @ np.linalg.inv(settled["mug_end"])
    mug = mug @ M[:3, :3].T + M[:3, 3]
    inv = np.linalg.inv(scene["cubes"])
    S = np.vstack([P, P[live["tri"]].mean(1)])
    km, kr, ks = map(cKDTree, (mug, rhs, S))

    def clear(B, r):
        for t in inv:
            # Transform into each oriented box in turn
            b = B @ t[:3, :3].T + t[:3, 3]
            if (abs(b) <= 0.5).all(axis=1).any():
                return False
        if np.isfinite(kr.query(B, distance_upper_bound=r)[0]).any():
            return False
        if np.isfinite(km.query(B, distance_upper_bound=0.004)[0]).any():
            return False
        return True

    before = live["P_before"]
    candidates = []
    for v in range(int(live["v"]) - 16, int(live["v"]) - 6):
        p = P[v]
        if p[2] - before[v, 2] < 0.008:
            continue
        nb = P[v + (np.arange(-1, 2)[None, :] - np.arange(3)[:, None] * g).flatten()]
        n = np.linalg.svd(nb - nb.mean(0))[2][-1]
        if n[0] > 0:
            n = -n
        for el in [45, 55, 65, 75]:
            for hd in [135, 120, 105, 90, 75, 150]:
                a, b = np.deg2rad([el, hd])
                d = np.array([np.cos(a) * np.cos(b), np.cos(a) * np.sin(b), -np.sin(a)])
                if abs(n @ d) > 0.52:
                    continue
                c = n - d * (n @ d)
                c /= np.linalg.norm(c)
                rot = np.column_stack([np.cross(c, d), c, d])
                for q in (0.015, 0.019, 0.021):
                    face = q - QOFF
                    for bite in (0.010, 0.015):
                        if abs(n @ d) * bite > (face - 0.002) * abs(c @ n):
                            continue
                        tip = p + d * bite
                        H = tip - TIP * d
                        L = (P - H) @ rot
                        inside = (
                            (abs(L[:, 0]) <= 0.005)
                            & (abs(L[:, 1]) <= face)
                            & (L[:, 2] > TIP - 0.022)
                            & (L[:, 2] < TIP)
                        )
                        ids = np.flatnonzero(inside)
                        if len(ids) < 2 or np.any(ids // g < g - 6):
                            continue
                        score = (
                            abs(hd - 135) / 40
                            + abs(el - 45) / 22
                            + abs(v - 5014) * 0.5
                            + abs(q - 0.015) * 120
                            + abs(bite - 0.010) * 150
                            + abs(n @ d) * 4
                            + max(0, 0.935 - p[2]) * 200
                        )
                        candidates.append(
                            (
                                score,
                                dict(
                                    v=v, q=q, bite=bite, el=el, hd=hd, tip=tip, rot=rot
                                ),
                            )
                        )
    out = []
    opened = {q: body_at(q) for q in [0.015, 0.019, 0.021]}
    closed = body_at(0.0065)
    for score, f in sorted(candidates, key=lambda x: x[0]):
        R = f["rot"]
        d = R[:, 2]
        H = f["tip"] - d * TIP
        final = closed @ R.T + H
        if not clear(final, 0.009):
            continue
        pts = opened[f["q"]] @ R.T + H
        for dist in np.arange(0, 0.101, 0.005):
            B = pts - dist * d
            if not clear(B, 0.008):
                break
            if np.isfinite(
                ks.query(
                    B[B[:, 2] < P[:, 2].max() + 0.004], distance_upper_bound=0.0035
                )[0]
            ).any():
                break
        else:
            f["score"] = score
            out.append(f)
            if len(out) == 3:
                break
    return dict(
        count=len(candidates), seconds=round(time.monotonic() - t0, 2), plans=out
    )


if __name__ == "__main__":
    with (
        np.load(sys.argv[1]) as live,
        np.load(sys.argv[2], allow_pickle=True) as scene,
        np.load(sys.argv[3]) as settled,
    ):
        r = plan(live, scene, settled)
    Path(sys.argv[4]).write_text(json.dumps(r, default=lambda x: x.tolist(), indent=2))
    print("tested", sys.argv[1], r["count"], r["seconds"], len(r["plans"]), flush=True)
