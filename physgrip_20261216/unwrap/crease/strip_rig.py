"""Bending calibration strip (PhysX surface deformable, Isaac Sim 6.0.1) - same thickness / areal density / friction / grid as the
scenario-D wrap, so bending can be calibrated separately from in-plane stiffness.
  --mode droop : 200 x 50 mm strip, root 40 mm pressed between a static table and a static top block (pure contact),
                 160 mm cantilever; tip droop angle after --t s (0 = horizontal, 90 = hanging straight down).
  --mode fold  : the same strip starts folded 180 deg about x = 100 mm (lower half on the table, upper half lying on it,
                 layer gap = 2*restOffset + 1 mm); after --t s report the opening angle of the upper half (0 = still folded flat
                 on the lower half, 180 = opened flat). Rest shape = flat unless --rest folded (crease memory via restShapePoints)
                 or --rba 1 (flat restShapePoints but restAdjTriPairs/restBendAngles = the folded angles: does 6.0.1 read them?).
python6.sh strip_rig.py --mode droop|fold --bend 3000 --young 5e6 --out x.json"""
import argparse, json, math, os, sys, numpy as np
ap = argparse.ArgumentParser()
ap.add_argument("--mode", default="droop", choices=["droop", "fold"])
ap.add_argument("--bend", type=float, default=3000.0); ap.add_argument("--young", type=float, default=5e6)
ap.add_argument("--thick", type=float, default=0.004); ap.add_argument("--density", type=float, default=25.0); ap.add_argument("--fric", type=float, default=0.8)
ap.add_argument("--grid", type=float, default=0.007); ap.add_argument("--ro", type=float, default=0.002); ap.add_argument("--co", type=float, default=0.006)
ap.add_argument("--rest", default="flat", choices=["flat", "folded"]); ap.add_argument("--rba", type=int, default=0)
ap.add_argument("--t", type=float, default=3.0); ap.add_argument("--hz", type=int, default=240); ap.add_argument("--iters", type=int, default=64)
ap.add_argument("--out", required=True)
a = ap.parse_args()
from isaacsim import SimulationApp
app = SimulationApp({"headless": True})
import carb, omni.physx.bindings._physx as pxb
if hasattr(pxb, "SETTING_ENABLE_DEFORMABLE_BETA"): carb.settings.get_settings().set(pxb.SETTING_ENABLE_DEFORMABLE_BETA, True)
import omni.usd, torch
from pxr import Usd, UsdGeom, UsdPhysics, UsdShade, PhysxSchema, Gf, Sdf, Vt
omni.usd.get_context().new_stage(); st = omni.usd.get_context().get_stage()
UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z); UsdGeom.SetStageMetersPerUnit(st, 1.0); UsdGeom.Xform.Define(st, "/World")
sc = UsdPhysics.Scene.Define(st, "/physicsScene"); sc.CreateGravityDirectionAttr(Gf.Vec3f(0, 0, -1)); sc.CreateGravityMagnitudeAttr(9.81)
px = PhysxSchema.PhysxSceneAPI.Apply(sc.GetPrim()); px.CreateEnableGPUDynamicsAttr(True); px.CreateBroadphaseTypeAttr("GPU"); px.CreateTimeStepsPerSecondAttr(a.hz); px.CreateSolverTypeAttr("TGS")
def cube(path, center, size):
    c = UsdGeom.Cube.Define(st, path); c.CreateSizeAttr(1.0); x = UsdGeom.Xformable(c)
    x.AddTranslateOp().Set(Gf.Vec3d(*map(float, center))); x.AddScaleOp().Set(Gf.Vec3f(*map(float, size))); UsdPhysics.CollisionAPI.Apply(c.GetPrim())
L, Wd = 0.200, 0.050; nx = int(round(L/a.grid)) + 1; ny = int(round(Wd/a.grid)) + 1
xs = np.linspace(0, L, nx); ys = np.linspace(-Wd/2, Wd/2, ny)
FLAT = np.array([[x, y, 0.0] for y in ys for x in xs])
tris = []
for j in range(ny - 1):
    for i in range(nx - 1):
        v0, v1, v2, v3 = j*nx + i, j*nx + i + 1, (j + 1)*nx + i, (j + 1)*nx + i + 1; tris += [(v0, v1, v3), (v0, v3, v2)]
tris = np.array(tris, int)
z0 = a.ro + 0.0005                                          # strip resting height above the table top (z = 0)
if a.mode == "droop":
    cube("/World/table", [-0.10, 0, -0.02], [0.20 + 0.08, 0.2, 0.04])        # table top z = 0 for x <= 0.04
    cube("/World/block", [-0.10, 0, z0 + a.ro + 0.0005 + 0.02], [0.28, 0.2, 0.04])   # block bottom presses the root (x <= 0.04)
    P0 = FLAT.copy(); P0[:, 0] -= 0.040; P0[:, 2] = z0
else:
    cube("/World/table", [0.0, 0, -0.02], [0.6, 0.3, 0.04])
    gap = 2*a.ro + 0.001; R = gap/2; xf = 0.100; P0 = FLAT.copy()
    for k, p in enumerate(FLAT):
        s = p[0] - xf
        if s <= 0: P0[k] = [p[0], p[1], z0]
        elif s >= math.pi*R: P0[k] = [xf - (s - math.pi*R), p[1], z0 + 2*R]
        else: th = s/R; P0[k] = [xf + R*math.sin(th), p[1], z0 + R - R*math.cos(th)]
mm = UsdGeom.Mesh.Define(st, "/World/strip"); sp = mm.GetPrim()
v3 = lambda X: Vt.Vec3fArray([Gf.Vec3f(*map(float, q)) for q in X])
mm.GetPointsAttr().Set(v3(P0)); mm.GetFaceVertexCountsAttr().Set(Vt.IntArray([3]*len(tris))); mm.GetFaceVertexIndicesAttr().Set(Vt.IntArray([int(i) for i in tris.ravel()]))
for api in ("OmniPhysicsDeformableBodyAPI", "OmniPhysicsSurfaceDeformableSimAPI", "PhysicsCollisionAPI", "MaterialBindingAPI", "PhysxSurfaceDeformableBodyAPI", "PhysxCollisionAPI"): sp.ApplyAPI(api)
REST = P0 if (a.mode == "fold" and a.rest == "folded") else FLAT
sp.CreateAttribute("omniphysics:restShapePoints", Sdf.ValueTypeNames.Point3fArray).Set(v3(REST))
sp.CreateAttribute("omniphysics:restTriVtxIndices", Sdf.ValueTypeNames.Int3Array).Set(Vt.Vec3iArray([Gf.Vec3i(*map(int, t)) for t in tris]))
sp.CreateAttribute("omniphysics:restBendAnglesDefault", Sdf.ValueTypeNames.Token).Set("restShapeDefault" if a.rest == "folded" else "flatDefault")
if a.rba:                                                   # explicit per-edge rest bend angles = the folded geometry's dihedral angles
    def tri_n(T): n = np.cross(P0[T[1]] - P0[T[0]], P0[T[2]] - P0[T[0]]); return n/np.linalg.norm(n)
    emap = {}
    for ti, T in enumerate(tris):
        for e in ((T[0], T[1]), (T[1], T[2]), (T[2], T[0])): emap.setdefault(tuple(sorted(e)), []).append(ti)
    pairs, angs = [], []
    for e, ts in emap.items():
        if len(ts) == 2:
            n0, n1 = tri_n(tris[ts[0]]), tris[ts[1]]; n1 = tri_n(n1)
            pairs.append(Gf.Vec2i(int(ts[0]), int(ts[1]))); angs.append(float(math.degrees(math.acos(max(-1.0, min(1.0, float(n0 @ n1)))))))
    sp.CreateAttribute("omniphysics:restAdjTriPairs", Sdf.ValueTypeNames.Int2Array).Set(Vt.Vec2iArray(pairs))
    sp.CreateAttribute("omniphysics:restBendAngles", Sdf.ValueTypeNames.FloatArray).Set(Vt.FloatArray(angs))
for k_, ty, v_ in (("physxCollision:contactOffset", Sdf.ValueTypeNames.Float, a.co), ("physxCollision:restOffset", Sdf.ValueTypeNames.Float, a.ro),
                   ("physxDeformableBody:selfCollision", Sdf.ValueTypeNames.Bool, True), ("physxDeformableBody:solverPositionIterationCount", Sdf.ValueTypeNames.UInt, a.iters),
                   ("physxDeformableBody:linearDamping", Sdf.ValueTypeNames.Float, 0.6), ("physxDeformableBody:maxDepenetrationVelocity", Sdf.ValueTypeNames.Float, 20.0)):
    sp.CreateAttribute(k_, ty).Set(v_)
m = UsdShade.Material.Define(st, "/World/Mats/stripMat").GetPrim()
for api in ("OmniPhysicsBaseMaterialAPI", "OmniPhysicsDeformableMaterialAPI", "OmniPhysicsSurfaceDeformableMaterialAPI", "PhysxSurfaceDeformableMaterialAPI"): m.ApplyAPI(api)
for k_, v_ in (("omniphysics:youngsModulus", a.young), ("omniphysics:poissonsRatio", 0.45), ("omniphysics:density", a.density), ("omniphysics:dynamicFriction", a.fric),
               ("omniphysics:staticFriction", a.fric), ("omniphysics:surfaceThickness", a.thick), ("omniphysics:surfaceBendStiffness", a.bend),
               ("physxDeformableMaterial:bendDamping", 0.85), ("physxDeformableMaterial:elasticityDamping", 0.85)):
    m.CreateAttribute(k_, Sdf.ValueTypeNames.Float).Set(float(v_))
UsdShade.MaterialBindingAPI.Apply(sp).Bind(UsdShade.Material(m), UsdShade.Tokens.weakerThanDescendants, "physics")
from isaacsim.core.api import World
w = World(physics_dt=1/a.hz, rendering_dt=1/a.hz, stage_units_in_meters=1.0, backend="torch", device="cuda:0"); w.reset()
import omni.physics.tensors as tensors
sv = tensors.create_simulation_view("torch", stage_id=omni.usd.get_context().get_stage_id()); sv.set_subspace_roots("/")
sh = sv.create_surface_deformable_body_view("/World/strip")
def pts(): return sh.get_simulation_nodal_positions().detach().cpu().numpy().reshape(-1, 3)[:len(P0)]
mid = [j*nx + i for j in (ny//2,) for i in range(nx)]
def measure(P):
    if a.mode == "droop":
        tip = P[mid[-1]]; root = P[mid[int(round(0.040/a.grid))]]; return math.degrees(math.atan2(root[2] - tip[2], tip[0] - root[0]))
    # fold: opening angle of the free (upper) half about the fold line: angle between lower-half direction (-x) and the free end
    tip = P[mid[-1]]; hinge = P[mid[int(round(0.100/a.grid))]]; v = tip - hinge
    return math.degrees(math.atan2(v[2], -v[0])) if True else 0.0
series = []
for k in range(int(a.t/0.25)):
    for _ in range(int(0.25*a.hz)): w.step(render=False)
    P = pts(); series.append((round((k + 1)*0.25, 2), round(measure(P), 1), bool(np.isnan(P).any())))
L_ = np.linalg.norm(P[tris[:, 0]] - P[tris[:, 1]], axis=1); L0 = np.linalg.norm(FLAT[tris[:, 0]] - FLAT[tris[:, 1]], axis=1)
res = dict(cfg=vars(a), series=series, final_angle=series[-1][1], max_stretch_vs_flat=round(float((L_/L0).max()), 4), min_z=round(float(P[:, 2].min()), 4))
print("RESULT " + json.dumps(res), flush=True); json.dump(res, open(a.out, "w"), indent=1); app.close()
