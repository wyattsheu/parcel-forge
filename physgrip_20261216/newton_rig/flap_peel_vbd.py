"""Newton VBD comparison rig for the scenario-D flap grasp (diagnostic, standalone Newton 1.2.1).

A 140 x 490 mm bubble-wrap flap, hinge edge fixed (stands in for the fold that ties the flap to the wrap), lies on a
table with its free edge overhanging 40 mm. Two kinematic 10 mm-wide pads (FR3 fingertip width) pinch the free edge
near one corner with a 35 mm bite, carry it on an arc about the hinge to --arc_deg (pads rotate with the flap),
open, retreat, and the flap angle is sampled for 3 s.  Pure contact + friction: the pads are kinematic rigid bodies,
the sheet is a VBD cloth; nothing is attached to the pads.

Prints per-phase: particles between the pads, flap angle of the pinched column and of the far column, and the
final angles after release.   python flap_peel_vbd.py --out x.json [--ke 5e3 --mu 0.8 --gap 3 ...]
"""
import argparse, json, math
import numpy as np
import warp as wp
import newton

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--cell", type=float, default=0.0139)        # grid spacing of the original wrap
ap.add_argument("--nx", type=int, default=10)                # flap depth 10 cells = 139 mm (hinge -> free edge)
ap.add_argument("--ny", type=int, default=35)                # flap width 35 cells = 487 mm
ap.add_argument("--areal", type=float, default=0.1)          # kg/m^2 (density 25 kg/m^3 x 4 mm, as in the scene)
ap.add_argument("--tri_ke", type=float, default=2.0e4)       # membrane stiffness ~ E*t = 5 MPa x 4 mm
ap.add_argument("--edge_ke", type=float, default=1.0e-4)     # bending
ap.add_argument("--radius", type=float, default=0.002)       # particle radius = half the 4 mm thickness
ap.add_argument("--ke", type=float, default=5.0e3)           # pad/table contact stiffness (penalty, N/m)
ap.add_argument("--kd", type=float, default=1.0e-3)
ap.add_argument("--mu", type=float, default=0.8)
ap.add_argument("--gap", type=float, default=3.0, help="closed inner-face gap (mm)")
ap.add_argument("--bite", type=float, default=0.035)
ap.add_argument("--pad_w", type=float, default=0.010)
ap.add_argument("--corner", type=float, default=0.30, help="pinch position along the edge, fraction from the far end (0.3 ~ column 25 of 36)")
ap.add_argument("--arc_deg", type=float, default=100.0)
ap.add_argument("--arc_s", type=float, default=4.0)
ap.add_argument("--lift", type=float, default=0.0, help=">0: instead of the arc, translate the closed pads straight up by this much (m)")
ap.add_argument("--solver", default="vbd", choices=["vbd", "xpbd"])
ap.add_argument("--feps", type=float, default=1e-4, help="VBD friction epsilon (m/s here; the shipped example works in cm)")
ap.add_argument("--iters", type=int, default=10)
ap.add_argument("--substeps", type=int, default=10)
a = ap.parse_args()

wp.init()
fps = 60; frame_dt = 1.0/fps; sub = a.substeps; dt = frame_dt/sub
L = a.nx*a.cell; W = a.ny*a.cell
b = newton.ModelBuilder(gravity=-9.81)
# table under the whole flap (+5 cm margin) except a notch under the pinch site (pinch 35 mm deep x 30 mm wide) for the lower pad
y_p = W*(1.0 - a.corner); NW = 0.015; X1 = L + 0.05; XN = L - a.bite - 0.01
for (y0, y1) in ((-0.05, y_p - NW), (y_p + NW, W + 0.05)):
    b.add_shape_box(-1, wp.transform((0.5*(X1 - 0.05), 0.5*(y0 + y1), -0.02), wp.quat_identity()), hx=0.5*(X1 + 0.05), hy=0.5*(y1 - y0), hz=0.02)
b.add_shape_box(-1, wp.transform((0.5*(XN - 0.05), y_p, -0.02), wp.quat_identity()), hx=0.5*(XN + 0.05), hy=NW, hz=0.02)
mass = a.areal*a.cell*a.cell
b.add_cloth_grid(pos=wp.vec3(0.0, 0.0, a.radius), rot=wp.quat_identity(), vel=wp.vec3(0.0, 0.0, 0.0), dim_x=a.nx, dim_y=a.ny,
                 cell_x=a.cell, cell_y=a.cell, mass=mass, fix_left=True, tri_ke=a.tri_ke, tri_ka=a.tri_ke, tri_kd=1e-6,
                 edge_ke=a.edge_ke, edge_kd=1e-4, particle_radius=a.radius)
# pads: kinematic boxes, long axis along the bite (x), 10 mm wide (y), 5 mm thick (z); closing along z
hx = 0.5*a.bite; hy = 0.5*a.pad_w; hz = 0.0025
pads = []
for s in (1, -1):
    bd = b.add_body(xform=wp.transform((L - hx + 0.005, y_p, s*0.02), wp.quat_identity()), mass=1.0, is_kinematic=False)
    b.add_shape_box(bd, hx=hx, hy=hy, hz=hz); pads.append(bd)
b.color()
model = b.finalize()
model.soft_contact_ke = a.ke; model.soft_contact_kd = a.kd; model.soft_contact_mu = a.mu
for nm, v in (("shape_material_ke", a.ke), ("shape_material_kd", a.kd), ("shape_material_mu", a.mu)):
    arr = getattr(model, nm).numpy(); arr[...] = v; setattr(model, nm, wp.array(arr, dtype=getattr(model, nm).dtype, device=model.device))
s0 = model.state(); s1 = model.state(); ctrl = model.control()
pipe = newton.CollisionPipeline(model, soft_contact_margin=0.004)
contacts = pipe.contacts()
solver = newton.solvers.SolverVBD(model, iterations=a.iters, friction_epsilon=a.feps, integrate_with_external_rigid_solver=True, particle_enable_self_contact=False) if a.solver == "vbd" else newton.solvers.SolverXPBD(model, iterations=a.iters)

NP = model.particle_count; G = (a.nx + 1, a.ny + 1)
def pts(): return s0.particle_q.numpy()[:NP].copy()
P0 = pts()
ix = np.array([i % (a.nx + 1) for i in range(NP)]); iy = np.array([i//(a.nx + 1) for i in range(NP)])
col_p = int(round(y_p/a.cell)); col_far = 2

LIFT = [0.0]
def pad_pose(phi, half_gap):
    """pads at the pinch, rotated about the hinge (y axis through x=0,z=r) by phi; returns 2 transforms"""
    c, sn = math.cos(phi), math.sin(phi)
    q = wp.quat_from_axis_angle(wp.vec3(0.0, -1.0, 0.0), phi)       # rotate +x toward +z
    cx = L - hx + 0.005
    out = []
    for s in (1, -1):
        lx, lz = cx, a.radius + s*(half_gap + hz)
        out.append(wp.transform((lx*c - (lz - a.radius)*sn, y_p, a.radius + lx*sn + (lz - a.radius)*c + LIFT[0]), q))
    return out
PREV_Q = [None]
def set_pads(tfs, prev):
    """like an external rigid solver: s0 keeps the previous pad poses, s1 gets the new ones (VBD sees the pad motion)"""
    bq1 = s0.body_q.numpy().copy(); bqd = s0.body_qd.numpy()
    for k, bd in enumerate(pads):
        p_new = np.array(tfs[k][0:3]); bq1[bd] = np.array([*tfs[k][0:3], *tfs[k][3:7]])
        bqd[bd][:3] = (p_new - prev[k])/dt if prev is not None else 0.0; bqd[bd][3:] = 0.0
    bq0 = PREV_Q[0] if PREV_Q[0] is not None else bq1
    s0.body_q.assign(bq0); s1.body_q.assign(bq1); s0.body_qd.assign(bqd); s1.body_qd.assign(bqd); PREV_Q[0] = bq1.copy()
def between(phi, half_gap):
    P = pts(); c, sn = math.cos(phi), math.sin(phi)
    # pad frame: undo the rotation about the hinge
    x = P[:, 0]*c + (P[:, 2] - a.radius)*sn; z = -P[:, 0]*sn + (P[:, 2] - a.radius)*c
    return int(((np.abs(x - (L - hx + 0.005)) <= hx) & (np.abs(P[:, 1] - y_p) <= hy + 0.003) & (np.abs(z) <= half_gap + 0.002)).sum())
def angle(col):
    P = pts(); m = (iy == col) & (ix == a.nx); e = P[m][0]
    return math.degrees(math.atan2(e[2] - a.radius, e[0]))
def step(phi, half_gap, prev):
    tfs = pad_pose(phi, half_gap); set_pads(tfs, prev)
    pipe.collide(s0, contacts); solver.step(s0, s1, ctrl, contacts, dt)
    globals()["s0"], globals()["s1"] = s1, s0
    return [np.array(t[0:3]) for t in tfs]

LOG = []; prev = None; t = 0.0
def rec(tag, phi, hg):
    P = pts(); e = dict(tag=tag, t=round(t, 3), between=between(phi, hg), ang_pinch=round(angle(col_p), 1), ang_far=round(angle(col_far), 1), nan=bool(np.isnan(P).any()),
                        zmax=round(float(P[:, 2].max()), 4))
    LOG.append(e); print(json.dumps(e), flush=True)
# settle 1 s with pads open
for k in range(fps*sub): prev = step(0.0, 0.02, prev); t += dt
rec("settled", 0.0, 0.02)
# close over 0.5 s to the target gap
for k in range(fps*sub//2):
    hg = 0.02 + (a.gap*5e-4 - 0.02)*(k + 1)/(fps*sub//2); prev = step(0.0, hg, prev); t += dt
for k in range(fps*sub//4): prev = step(0.0, a.gap*5e-4, prev); t += dt
rec("closed", 0.0, a.gap*5e-4)
if a.lift > 0:
    n = int(a.arc_s*fps*sub)
    for k in range(n):
        LIFT[0] = a.lift*(k + 1)/n; prev = step(0.0, a.gap*5e-4, prev); t += dt
        if (k + 1) % (fps*sub//2) == 0:
            P = pts(); m = (np.abs(P[:, 1] - y_p) < 0.01) & (P[:, 0] > L - 0.04)
            print(json.dumps(dict(t=round(t, 2), lift_mm=round(LIFT[0]*1000, 1), pinch_region_z_mm=round(float(P[m, 2].mean())*1000, 1), zmax_mm=round(float(P[:, 2].max())*1000, 1))), flush=True)
    raise SystemExit(0)
# arc
n = int(a.arc_s*fps*sub); lost = None
for k in range(n):
    phi = math.radians(a.arc_deg)*(k + 1)/n; prev = step(phi, a.gap*5e-4, prev); t += dt
    if (k + 1) % (fps*sub//4) == 0:
        rec("arc_%.0f" % math.degrees(phi), phi, a.gap*5e-4)
        if LOG[-1]["between"] == 0 and lost is None: lost = round(math.degrees(phi), 1)
phi_end = math.radians(a.arc_deg); ang_rel = angle(col_p); far_rel = angle(col_far)
# open over 0.3 s, then hold 3 s (pads stay open where they are)
for k in range(int(0.3*fps*sub)):
    hg = a.gap*5e-4 + (0.025 - a.gap*5e-4)*(k + 1)/int(0.3*fps*sub); prev = step(phi_end, hg, prev); t += dt
SB = []
for k in range(int(3.0*fps*sub)):
    prev = step(phi_end, 0.025, prev); t += dt
    if (k + 1) % (fps*sub//10) == 0: SB.append((round((k + 1)*dt, 2), round(angle(col_p), 1), round(angle(col_far), 1)))
rec("post", phi_end, 0.025)
res = dict(cfg=vars(a), log=LOG, lost_at_deg=lost, angle_at_release=dict(pinch=round(ang_rel, 1), far=round(far_rel, 1)), after_release=SB,
           back_ratio_3s=round((ang_rel - SB[-1][1])/max(abs(ang_rel), 1e-6), 3))
print("RESULT " + json.dumps(dict(lost_at_deg=lost, angle_at_release=res["angle_at_release"], final=SB[-1], back_ratio_3s=res["back_ratio_3s"])), flush=True)
json.dump(res, open(a.out, "w"), indent=1)
