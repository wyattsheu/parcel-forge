"""Robot-free Newton VBD gate test for scenario D (does the solver change the springback trade-off?).

Same authored wrap mesh as the PhysX runs (rest = the authored wrapped mesh -> same in-plane memory; bending rest flat,
as --fold_memory 0), static carton boxes and the mug as a convex hull from the PhysX scene dump.
  phase 1 (D0): settle from the authored shape, report drift.
  phase 2 (release): overwrite the particles with a held PhysX snapshot (j0 corner tent), zero velocity, simulate 3 s,
           report how far the j0 flap returns toward the settled state (same metric as --release_from).
python release_vbd.py --tri_ke 2e4 --gravity 1 --out x.json
"""
import argparse, json, math
import numpy as np
import warp as wp
import newton
from scipy.spatial import ConvexHull

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--scene", default="../unwrap/runs/st13_scene.npz")
ap.add_argument("--authored", default="authored_wrap.npy")
ap.add_argument("--snap", default="../unwrap/runs/arc4_snaps.npz:arc_09")
ap.add_argument("--tri_ke", type=float, default=2.0e4)
ap.add_argument("--edge_ke", type=float, default=1.0e-4)
ap.add_argument("--areal", type=float, default=0.1)
ap.add_argument("--radius", type=float, default=0.002)
ap.add_argument("--ke", type=float, default=5.0e3)
ap.add_argument("--mu", type=float, default=0.8)
ap.add_argument("--gravity", type=float, default=1.0)
ap.add_argument("--iters", type=int, default=20)
ap.add_argument("--substeps", type=int, default=10)
ap.add_argument("--settle", type=float, default=4.0)
a = ap.parse_args()

wp.init()
Z = np.load(a.scene, allow_pickle=True); W = np.load(a.authored); TRI = Z["tri"].astype(np.int32)
b = newton.ModelBuilder(gravity=-9.81*a.gravity)
for M in Z["cubes"]:
    cols = M[:3, :3]; size = np.linalg.norm(cols, axis=0); R = cols/np.maximum(size, 1e-12)
    q = wp.quat_from_matrix(wp.mat33(*R.ravel().tolist()))
    b.add_shape_box(-1, wp.transform(tuple(M[:3, 3].tolist()), q), hx=float(size[0]/2), hy=float(size[1]/2), hz=float(size[2]/2))
pts = np.asarray(Z["mug_hulls"][0], float); hull = ConvexHull(pts)
mesh = newton.Mesh(pts[hull.vertices].astype(np.float32), np.searchsorted(hull.vertices, hull.simplices).astype(np.int32).ravel()) if False else None
# convex hull mesh with re-indexed vertices
vid = {v: i for i, v in enumerate(hull.vertices)}; faces = np.array([[vid[s] for s in f] for f in hull.simplices], np.int32)
mesh = newton.Mesh(pts[hull.vertices].astype(np.float32), faces.ravel())
b.add_shape_mesh(-1, mesh=mesh)
b.add_shape_box(-1, wp.transform((0.3, 0.0, float(Z["box_min"][2]) - 0.02), wp.quat_identity()), hx=0.5, hy=0.5, hz=0.02)   # table under the carton
b.add_cloth_mesh(pos=wp.vec3(0.0, 0.0, 0.0), rot=wp.quat_identity(), scale=1.0, vel=wp.vec3(0.0, 0.0, 0.0), vertices=[wp.vec3(*v) for v in W],
                 indices=TRI.ravel().tolist(), density=a.areal, tri_ke=a.tri_ke, tri_ka=a.tri_ke, tri_kd=1e-6, edge_ke=a.edge_ke, edge_kd=1e-4,
                 particle_radius=a.radius)
b.color()
model = b.finalize()
model.edge_rest_angle.zero_()                                  # bending rest flat (fold_memory 0); membrane rest = authored wrap
model.soft_contact_ke = a.ke; model.soft_contact_kd = 1e-3; model.soft_contact_mu = a.mu
for nm, v in (("shape_material_ke", a.ke), ("shape_material_kd", 1e-3), ("shape_material_mu", a.mu)):
    arr = getattr(model, nm).numpy(); arr[...] = v; setattr(model, nm, wp.array(arr, dtype=getattr(model, nm).dtype, device=model.device))
s0 = model.state(); s1 = model.state(); ctrl = model.control()
pipe = newton.CollisionPipeline(model, soft_contact_margin=0.004); contacts = pipe.contacts()
solver = newton.solvers.SolverVBD(model, iterations=a.iters, friction_epsilon=1e-3, particle_enable_self_contact=False)
NP = model.particle_count; dt = 1.0/60/a.substeps
def P(): return s0.particle_q.numpy()[:NP].copy()
def run(seconds):
    global s0, s1
    for _ in range(int(seconds/dt)):
        pipe.collide(s0, contacts); solver.step(s0, s1, ctrl, contacts, dt); s0, s1 = s1, s0
fl = np.arange(0, 10*36)                                        # flap j0 = first 10 grid rows
run(a.settle); Pset = P()
d0_drift = dict(max_mm=round(float(np.linalg.norm(Pset - W, axis=1).max()*1000), 1), j0_median_mm=round(float(np.median(np.linalg.norm(Pset[fl] - W[fl], axis=1))*1000), 1),
                zmax=round(float(Pset[:, 2].max()), 4), nan=bool(np.isnan(Pset).any()))
print("D0", json.dumps(d0_drift), flush=True)
f, tag = a.snap.rsplit(":", 1); S = np.load(f)[tag].astype(np.float32)
q = s0.particle_q.numpy(); q[:NP] = S; s0.particle_q.assign(q); s1.particle_q.assign(q)
v = s0.particle_qd.numpy()*0; s0.particle_qd.assign(v); s1.particle_qd.assign(v)
dstart = float(np.median(np.linalg.norm(S[fl] - Pset[fl], axis=1))); series = []
for k in range(30):
    run(0.1); Pn = P(); d = float(np.median(np.linalg.norm(Pn[fl] - Pset[fl], axis=1)))
    series.append(dict(t=round((k + 1)*0.1, 1), open_mm=round(d*1000, 1), back_ratio=round((dstart - d)/max(dstart, 1e-6), 3), nan=bool(np.isnan(Pn).any())))
print("RELEASE start %.1f mm %s" % (dstart*1000, json.dumps([s for s in series if s["t"] in (0.1, 0.5, 1.0, 2.0, 3.0)])), flush=True)
json.dump(dict(cfg=vars(a), D0=d0_drift, release_start_mm=dstart*1000, series=series), open(a.out, "w"), indent=1)
