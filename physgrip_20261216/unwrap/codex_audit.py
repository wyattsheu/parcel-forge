"""Sampled cloth mid-surface vs actual FR3 gripper mesh in hand coordinates.
Run via Isaac python on one or more trajectory JSON paths. Not continuous CCD.
"""

import numpy as np
import os, sys, json
import trimesh
from pathlib import Path

base = Path(__file__).resolve().parents[1] / "finger_inside.py"
src = base.read_text().split("z = np.load(")[0]
src = src.replace(
    "st = Usd.Stage.Open(USD)", 'st = Usd.Stage.Open(os.environ.get("SCENE_USD",USD))'
)
for filename in sys.argv[1:]:
    path = Path(filename)
    arm = json.loads(path.read_text())["policy"].get("arm", "R")
    exec(
        compile(
            src.replace("RightARM", "LeftARM" if arm == "L" else "RightARM"),
            str(base),
            "exec",
        ),
        globals(),
    )
    z = dict(np.load(path.with_name(path.stem + "_trace.npz")))
    tri = z["tri"]
    out = {}
    for j, nm in enumerate(("panda_leftfinger", "panda_rightfinger")):
        V, F = mesh(B + nm + "/CustomGripper/geometry")
        solid = trimesh.Trimesh(V, F, process=False)
        worst = 0
        hits = []
        for k, T in enumerate(z["hand"]):
            X = (z["P"][k] - T[:3, 3]) @ T[:3, :3]
            X[:, 1] -= (1 - 2 * j) * (z["q"][k, 7 + j] - 0.040)
            near = (
                (abs(X[:, 0]) < 0.02)
                & (X[:, 2] > 0.115)
                & (X[:, 2] < 0.174)
                & (abs(X[:, 1] - (1 - 2 * j) * 0.04) < 0.03)
            )
            if not near.any():
                continue
            tri_near = tri[near[tri].any(axis=1)]
            A, B1, C = X[tri_near].transpose(1, 0, 2)
            points = np.concatenate(
                [
                    A + (B1 - A) * i / 6 + (C - A) * l / 6
                    for i in range(7)
                    for l in range(7 - i)
                ]
            )
            lo, hi = V.min(0), V.max(0)
            points = np.unique(
                points[((points > lo) & (points < hi)).all(axis=1)], axis=0
            )
            if not len(points):
                continue
            inside = solid.contains(points)
            if not inside.any():
                continue
            Q = points[inside]
            check = np.concatenate(
                [abs(winding(Q[b : b + 32], V, F)) > 0.5 for b in range(0, len(Q), 32)]
            )
            if not check.any():
                continue
            depth = float(solid.nearest.on_surface(Q[check])[1].max() * 1000)
            worst = max(depth, worst)
            hits.append([round(z["t"][k], 3), round(depth, 3)])
        out[nm] = dict(
            watertight=bool(solid.is_watertight),
            max_depth_mm=round(worst, 3),
            frames_inside=len(hits),
            samples=hits,
        )
    path.with_name(path.stem + "_audit.json").write_text(json.dumps(out, indent=1))
    print(
        filename,
        [
            (name, v["watertight"], v["max_depth_mm"], v["frames_inside"])
            for name, v in out.items()
        ],
        flush=True,
    )
