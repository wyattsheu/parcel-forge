"""Coupling test: do force-limited dynamic rigid pads (NOT in an articulation) get pushed back by a volume deformable?
Two 34 g pads (5 x 10 x 80 mm) on prismatic joints to a kinematic base, drive 3000 N/m / 60 / maxForce 20 N (= FR3 finger),
close on a standing plate (deformable TetMesh or rigid box), then the base lifts 80 mm.
Prints the pad gap after close and the plate rise. Isaac Sim 6.0.1:  python6.sh pad_rig.py --plate deform|rigid --out x.json"""
import argparse, json, math, os, sys, numpy as np
ap = argparse.ArgumentParser()
ap.add_argument("--plate", default="deform", choices=["deform", "rigid", "surface"])
ap.add_argument("--thick_mm", type=float, default=8.0); ap.add_argument("--layers", type=int, default=6); ap.add_argument("--grid_mm", type=float, default=7.0)
ap.add_argument("--young", type=float, default=2e6); ap.add_argument("--bend", type=float, default=4.0); ap.add_argument("--density", type=float, default=25.0); ap.add_argument("--fric", type=float, default=0.8)
ap.add_argument("--artic", type=int, default=0, help="1 = put base+pads in an articulation (floating base driven kinematically is not possible -> base is a dynamic root held by a stiff D6 to a kinematic carrier)")
ap.add_argument("--maxforce", type=float, default=20.0)
ap.add_argument("--ro", type=float, default=0.001); ap.add_argument("--co", type=float, default=0.005); ap.add_argument("--maxdepen", type=float, default=0.5); ap.add_argument("--maxvel", type=float, default=-1.0)
ap.add_argument("--iters", type=int, default=64); ap.add_argument("--hz", type=int, default=240); ap.add_argument("--close_s", type=float, default=0.5)
ap.add_argument("--stiff", type=float, default=3000.0); ap.add_argument("--damp", type=float, default=60.0)
ap.add_argument("--target_gap", type=float, default=-1.0, help=">=0: drive target = this inner-face gap (mm) instead of closing fully")
ap.add_argument("--kin", type=float, default=0.0, help="> 0: pads kinematic, scripted to this inner-face gap (mm), no joints")
ap.add_argument("--cim", type=int, default=1, help="physxDeformableBody:collisionIterationMultiplier (surface collision substeps)"); ap.add_argument("--cpuf", type=int, default=1, help="physxDeformableBody:collisionPairUpdateFrequency")
ap.add_argument("--gmul", type=float, default=1.0, help="gravity multiplier applied after the close (load test), before the lift")
ap.add_argument("--bite_mm", type=float, default=12.0, help="pad bottoms this far below the plate top"); ap.add_argument("--pad_y_mm", type=float, default=0.0, help="pad centre offset along the plate width (y); plate half-width 30 mm, so 30 = half the 10 mm pad over the plate"); ap.add_argument("--tilt_deg", type=float, default=0.0, help="gripper rotated about y through the plate top edge: angle between plate normal and closing axis")
ap.add_argument("--finger_mesh", type=int, default=0, help="1 = pads use the REAL FR3 CustomGripper finger collision mesh (convexDecomposition, as in the scene) instead of flat boxes; tip at the pad bottom")
ap.add_argument("--out", required=True)
a = ap.parse_args()
from isaacsim import SimulationApp
app = SimulationApp({"headless": True})
import carb, omni.physx.bindings._physx as pxb
if hasattr(pxb, "SETTING_ENABLE_DEFORMABLE_BETA"): carb.settings.get_settings().set(pxb.SETTING_ENABLE_DEFORMABLE_BETA, True)
import omni.usd
from pxr import Usd, UsdGeom, UsdPhysics, UsdShade, PhysxSchema, Gf, Sdf, Vt
omni.usd.get_context().new_stage(); st = omni.usd.get_context().get_stage()
UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z); UsdGeom.SetStageMetersPerUnit(st, 1.0)
UsdGeom.Xform.Define(st, "/World")
sc = UsdPhysics.Scene.Define(st, "/physicsScene"); sc.CreateGravityDirectionAttr(Gf.Vec3f(0, 0, -1)); sc.CreateGravityMagnitudeAttr(9.81)
px = PhysxSchema.PhysxSceneAPI.Apply(sc.GetPrim()); px.CreateEnableGPUDynamicsAttr(True); px.CreateBroadphaseTypeAttr("GPU"); px.CreateTimeStepsPerSecondAttr(a.hz); px.CreateSolverTypeAttr("TGS")
def mat(path, sf, df):
    m = UsdShade.Material.Define(st, path); UsdPhysics.MaterialAPI.Apply(m.GetPrim()).CreateStaticFrictionAttr(sf); UsdPhysics.MaterialAPI(m.GetPrim()).CreateDynamicFrictionAttr(df); return m
PADMAT = mat("/World/Mats/padMat", 1.0, 0.8)
def cube(path, center, size, dynamic=False, kinematic=False, mass=None, material=None, co=None, ro=None):
    c = UsdGeom.Cube.Define(st, path); c.CreateSizeAttr(1.0); x = UsdGeom.Xformable(c)
    x.AddTranslateOp().Set(Gf.Vec3d(*map(float, center))); x.AddScaleOp().Set(Gf.Vec3f(*map(float, size)))
    p = c.GetPrim(); UsdPhysics.CollisionAPI.Apply(p)
    if dynamic or kinematic:
        rb = UsdPhysics.RigidBodyAPI.Apply(p)
        if kinematic: rb.CreateKinematicEnabledAttr(True)
        if mass: UsdPhysics.MassAPI.Apply(p).CreateMassAttr(float(mass))
    if co is not None:
        pc = PhysxSchema.PhysxCollisionAPI.Apply(p); pc.CreateContactOffsetAttr(co); pc.CreateRestOffsetAttr(ro if ro is not None else 0.0)
    if material is not None: UsdShade.MaterialBindingAPI.Apply(p).Bind(material, UsdShade.Tokens.weakerThanDescendants, "physics")
    return p
cube("/World/ground", [0, 0, -0.005], [1, 1, 0.01])
T = a.thick_mm*1e-3; W, H = 0.060, 0.040; PED = 0.10; TOP = PED + H
cube("/World/pedestal", [0, 0, PED/2], [0.03, W + 0.01, PED])
for s in (-1, 1): cube("/World/rail%d" % (s > 0), [s*(T/2 + 0.001 + 0.002), 0, PED + 0.005], [0.004, W + 0.01, 0.01])
# ---- plate
if a.plate == "rigid":
    pm = mat("/World/Mats/plateMat", a.fric, a.fric)
    plate = cube("/World/plate", [0, 0, PED + H/2], [T, W, H], dynamic=True, mass=0.020, material=pm)
elif a.plate == "surface":
    ys = np.linspace(-W/2, W/2, int(round(W/(a.grid_mm*1e-3))) + 1); zs = np.linspace(PED, TOP, int(round(H/(a.grid_mm*1e-3))) + 1)
    P = np.array([[0.0, y, z] for z in zs for y in ys]); NY = len(ys); tris = []
    for k in range(len(zs) - 1):
        for j in range(NY - 1):
            v0, v1, v2, v3 = k*NY + j, k*NY + j + 1, (k + 1)*NY + j, (k + 1)*NY + j + 1
            tris += [(v0, v1, v3), (v0, v3, v2)]
    tris = np.array(tris, int)
    mm = UsdGeom.Mesh.Define(st, "/World/plate"); plate = mm.GetPrim()
    v3f = lambda X: Vt.Vec3fArray([Gf.Vec3f(*map(float, q)) for q in X])
    mm.GetPointsAttr().Set(v3f(P)); mm.GetFaceVertexCountsAttr().Set(Vt.IntArray([3]*len(tris))); mm.GetFaceVertexIndicesAttr().Set(Vt.IntArray([int(i) for i in tris.ravel()]))
    for api in ("OmniPhysicsDeformableBodyAPI", "OmniPhysicsSurfaceDeformableSimAPI", "PhysicsCollisionAPI", "MaterialBindingAPI", "PhysxSurfaceDeformableBodyAPI", "PhysxCollisionAPI"): plate.ApplyAPI(api)
    plate.CreateAttribute("omniphysics:restShapePoints", Sdf.ValueTypeNames.Point3fArray).Set(v3f(P))
    plate.CreateAttribute("omniphysics:restTriVtxIndices", Sdf.ValueTypeNames.Int3Array).Set(Vt.Vec3iArray([Gf.Vec3i(*map(int, t)) for t in tris]))
    for k_, ty, v_ in (("physxCollision:contactOffset", Sdf.ValueTypeNames.Float, a.co), ("physxCollision:restOffset", Sdf.ValueTypeNames.Float, a.ro),
                       ("physxDeformableBody:selfCollision", Sdf.ValueTypeNames.Bool, False), ("physxDeformableBody:solverPositionIterationCount", Sdf.ValueTypeNames.UInt, a.iters),
                       ("physxDeformableBody:linearDamping", Sdf.ValueTypeNames.Float, 0.6), ("physxDeformableBody:maxDepenetrationVelocity", Sdf.ValueTypeNames.Float, a.maxdepen)):
        plate.CreateAttribute(k_, ty).Set(v_)
    if a.maxvel > 0: plate.CreateAttribute("physxDeformableBody:maxLinearVelocity", Sdf.ValueTypeNames.Float).Set(a.maxvel)
    plate.CreateAttribute("physxDeformableBody:collisionIterationMultiplier", Sdf.ValueTypeNames.UInt).Set(a.cim)
    plate.CreateAttribute("physxDeformableBody:collisionPairUpdateFrequency", Sdf.ValueTypeNames.UInt).Set(a.cpuf)
    m = UsdShade.Material.Define(st, "/World/Mats/plateMat").GetPrim()
    for api in ("OmniPhysicsBaseMaterialAPI", "OmniPhysicsDeformableMaterialAPI", "OmniPhysicsSurfaceDeformableMaterialAPI", "PhysxSurfaceDeformableMaterialAPI"): m.ApplyAPI(api)
    for k_, v_ in (("omniphysics:youngsModulus", a.young), ("omniphysics:poissonsRatio", 0.45), ("omniphysics:density", a.density), ("omniphysics:dynamicFriction", a.fric),
                   ("omniphysics:staticFriction", a.fric), ("omniphysics:surfaceThickness", T), ("omniphysics:surfaceBendStiffness", a.bend),
                   ("physxDeformableMaterial:bendDamping", 0.85), ("physxDeformableMaterial:elasticityDamping", 0.85)):
        m.CreateAttribute(k_, Sdf.ValueTypeNames.Float).Set(float(v_))
    UsdShade.MaterialBindingAPI.Apply(plate).Bind(UsdShade.Material(m), UsdShade.Tokens.weakerThanDescendants, "physics")
    tm = mm
else:
    xs = np.linspace(-T/2, T/2, a.layers); ys = np.linspace(-W/2, W/2, int(round(W/(a.grid_mm*1e-3))) + 1); zs = np.linspace(PED, TOP, int(round(H/(a.grid_mm*1e-3))) + 1)
    NX = len(xs); vid = lambda i, j, k: (k*len(ys) + j)*NX + i
    P = np.array([[xs[i], ys[j], zs[k]] for k in range(len(zs)) for j in range(len(ys)) for i in range(NX)])
    tets = []
    for j in range(len(ys) - 1):
        for k in range(len(zs) - 1):
            for ii in range(NX - 1):
                v = [vid(i, jj, kk) for kk in (k, k + 1) for jj in (j, j + 1) for i in (ii, ii + 1)]
                for t4 in ((0, 1, 3, 7), (0, 1, 5, 7), (0, 2, 3, 7), (0, 2, 6, 7), (0, 4, 5, 7), (0, 4, 6, 7)):
                    q = [v[t] for t in t4]; A, B, C, D = (P[x] for x in q)
                    if np.dot(np.cross(B - A, C - A), D - A) < 0: q[2], q[3] = q[3], q[2]
                    tets.append(q)
    tets = np.array(tets, int)
    from collections import Counter
    fc = Counter(); fo = {}
    for t4 in tets:
        for f in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)):
            tri = [t4[x] for x in f]; key = tuple(sorted(tri)); fc[key] += 1
            opp = [x for x in t4 if x not in tri][0]
            if np.dot(np.cross(P[tri[1]] - P[tri[0]], P[tri[2]] - P[tri[0]]), P[opp] - P[tri[0]]) > 0: tri = [tri[0], tri[2], tri[1]]
            fo[key] = tri
    surf = [fo[k] for k, n in fc.items() if n == 1]
    tm = UsdGeom.TetMesh.Define(st, "/World/plate"); plate = tm.GetPrim()
    for api in ("OmniPhysicsDeformableBodyAPI", "OmniPhysicsVolumeDeformableSimAPI", "PhysicsCollisionAPI", "MaterialBindingAPI", "PhysxBaseDeformableBodyAPI", "PhysxCollisionAPI"): plate.ApplyAPI(api)
    v3 = lambda X: Vt.Vec3fArray([Gf.Vec3f(*map(float, q)) for q in X])
    tm.GetPointsAttr().Set(v3(P)); tm.GetTetVertexIndicesAttr().Set(Vt.Vec4iArray([Gf.Vec4i(*map(int, q)) for q in tets]))
    tm.GetSurfaceFaceVertexIndicesAttr().Set(Vt.Vec3iArray([Gf.Vec3i(*map(int, f)) for f in surf]))
    plate.CreateAttribute("omniphysics:restShapePoints", Sdf.ValueTypeNames.Point3fArray).Set(v3(P))
    plate.CreateAttribute("omniphysics:restTetVtxIndices", Sdf.ValueTypeNames.Int4Array).Set(Vt.Vec4iArray([Gf.Vec4i(*map(int, q)) for q in tets]))
    for k_, ty, v_ in (("physxCollision:contactOffset", Sdf.ValueTypeNames.Float, 0.002), ("physxCollision:restOffset", Sdf.ValueTypeNames.Float, 0.0005),
                       ("physxDeformableBody:selfCollision", Sdf.ValueTypeNames.Bool, False), ("physxDeformableBody:solverPositionIterationCount", Sdf.ValueTypeNames.UInt, 128),
                       ("physxDeformableBody:linearDamping", Sdf.ValueTypeNames.Float, 0.6), ("physxDeformableBody:maxDepenetrationVelocity", Sdf.ValueTypeNames.Float, 0.5)):
        plate.CreateAttribute(k_, ty).Set(v_)
    m = UsdShade.Material.Define(st, "/World/Mats/plateMat").GetPrim()
    for api in ("OmniPhysicsBaseMaterialAPI", "OmniPhysicsDeformableMaterialAPI", "PhysxDeformableMaterialAPI"): m.ApplyAPI(api)
    for k_, v_ in (("omniphysics:youngsModulus", a.young), ("omniphysics:poissonsRatio", 0.45), ("omniphysics:density", a.density),
                   ("omniphysics:dynamicFriction", a.fric), ("omniphysics:staticFriction", a.fric), ("physxDeformableMaterial:elasticityDamping", 0.02)):
        m.CreateAttribute(k_, Sdf.ValueTypeNames.Float).Set(float(v_))
    UsdShade.MaterialBindingAPI.Apply(plate).Bind(UsdShade.Material(m), UsdShade.Tokens.weakerThanDescendants, "physics")
# ---- gripper: kinematic base + two dynamic pads on prismatic joints (X), FR3-like drive
PT, PW, PH = 0.005, 0.010, 0.080; ZP = TOP - a.bite_mm*1e-3 + PH/2       # pad bottoms bite_mm below the plate top
_th = math.radians(a.tilt_deg); RY = np.array([[math.cos(_th), 0, math.sin(_th)], [0, 1, 0], [-math.sin(_th), 0, math.cos(_th)]]); PIV = np.array([0, 0, TOP])
QY = Gf.Quatf(math.cos(_th/2), Gf.Vec3f(0, math.sin(_th/2), 0)); YOFF = a.pad_y_mm*1e-3
B0 = PIV + RY @ (np.array([0, 0, ZP + PH/2 + 0.02]) - PIV) + np.array([0, YOFF, 0])
bx = UsdGeom.Xform.Define(st, "/World/base"); bx.AddTranslateOp().Set(Gf.Vec3d(*map(float, B0))); bx.AddOrientOp().Set(QY); base = bx.GetPrim()
UsdPhysics.RigidBodyAPI.Apply(base).CreateKinematicEnabledAttr(True)
FINGER = {}
if a.finger_mesh:                                   # real FR3 finger collision meshes, hand frame (fingers at q = 0.040 in the USD), mapped to pad-local frames
    _src = Usd.Stage.Open("/isaac-sim/test_scripts/wyattsheu/bobble_warp/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd")
    _xc = UsdGeom.XformCache(); _B = "/World/FrankaDualARM_with_WorkTable/RightARM/Geometry/base/"; _TIP = 0.1574
    _H = np.array(_xc.GetLocalToWorldTransform(_src.GetPrimAtPath(_B + "panda_hand")), float).T
    for _nm in ("panda_leftfinger", "panda_rightfinger"):
        _g = _src.GetPrimAtPath(_B + _nm + "/CustomGripper/geometry"); _M = np.array(_xc.GetLocalToWorldTransform(_g), float).T; _m = UsdGeom.Mesh(_g)
        _Q = np.array(_m.GetPointsAttr().Get(), float); _L = (np.linalg.inv(_H) @ (_M @ np.c_[_Q, np.ones(len(_Q))].T)).T[:, :3]
        _cnt = np.array(_m.GetFaceVertexCountsAttr().Get()); _idx = np.array(_m.GetFaceVertexIndicesAttr().Get()); _F = []; _k = 0
        for _c in _cnt:
            for _j in range(1, _c - 1): _F.append((_idx[_k], _idx[_k + _j], _idx[_k + _j + 1]))
            _k += _c
        sd = 1 if np.median(_L[:, 1]) > 0 else -1
        near = _L[(_L[:, 2] > 0.122) & (_L[:, 2] < _TIP)]; y_in = sd*np.abs(near[:, 1]).min()
        loc = np.c_[(_L[:, 1] - y_in) - sd*PT/2, _L[:, 0], _TIP - _L[:, 2] - PH/2]      # pad-local: x across (inner face at -sd*PT/2), y = width, z up; tip at the pad bottom
        FINGER[sd] = (loc, np.array(_F, int))
    print("finger meshes:", {k: (len(v[0]), len(v[1])) for k, v in FINGER.items()}, flush=True)
def pad_body(path, center, material):
    c_ = B0 + RY @ (np.array(center, float) - np.array([0, 0, ZP + PH/2 + 0.02]))
    x = UsdGeom.Xform.Define(st, path); x.AddTranslateOp().Set(Gf.Vec3d(*map(float, c_))); x.AddOrientOp().Set(QY); p = x.GetPrim()
    UsdPhysics.RigidBodyAPI.Apply(p); UsdPhysics.MassAPI.Apply(p).CreateMassAttr(0.034)
    if a.finger_mesh:
        side = 1 if center[0] > 0 else -1; FP, FF = FINGER[side]
        g = UsdGeom.Mesh.Define(st, path + "/geo"); g.GetPointsAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*map(float, q)) for q in FP]))
        g.GetFaceVertexCountsAttr().Set(Vt.IntArray([3]*len(FF))); g.GetFaceVertexIndicesAttr().Set(Vt.IntArray([int(i) for i in FF.ravel()])); g = g.GetPrim()
        UsdPhysics.CollisionAPI.Apply(g); UsdPhysics.MeshCollisionAPI.Apply(g).CreateApproximationAttr("convexDecomposition")
        pc = PhysxSchema.PhysxCollisionAPI.Apply(g); pc.CreateContactOffsetAttr(0.001); pc.CreateRestOffsetAttr(0.0)
    else:
        c = UsdGeom.Cube.Define(st, path + "/geo"); c.CreateSizeAttr(1.0); UsdGeom.Xformable(c).AddScaleOp().Set(Gf.Vec3f(PT, PW, PH))
        g = c.GetPrim(); UsdPhysics.CollisionAPI.Apply(g); pc = PhysxSchema.PhysxCollisionAPI.Apply(g); pc.CreateContactOffsetAttr(0.001); pc.CreateRestOffsetAttr(0.0)
    UsdShade.MaterialBindingAPI.Apply(g).Bind(material, UsdShade.Tokens.weakerThanDescendants, "physics")
    return p
OPEN = 0.020 + PT/2; CLOSE = PT/2 + (a.target_gap*1e-3/2 if a.target_gap >= 0 else 0.0)      # pad centre |x|: open = inner face at 20 mm, closed target = faces meet
pads, drives = [], []
for k, s in enumerate((-1, 1)):
    pad = pad_body("/World/pad%d" % k, [s*OPEN, 0, ZP], PADMAT)
    if a.kin > 0:
        UsdPhysics.RigidBodyAPI(pad).CreateKinematicEnabledAttr(True); pads.append(pad); continue
    j = UsdPhysics.PrismaticJoint.Define(st, "/World/joint%d" % k); j.CreateAxisAttr("X")
    j.CreateBody0Rel().SetTargets([base.GetPath()]); j.CreateBody1Rel().SetTargets([pad.GetPath()])
    j.CreateLocalPos0Attr(Gf.Vec3f(0, 0, -(PH/2 + 0.02))); j.CreateLocalPos1Attr(Gf.Vec3f(0, 0, 0))
    j.CreateLocalRot0Attr(Gf.Quatf(1, 0, 0, 0)); j.CreateLocalRot1Attr(Gf.Quatf(1, 0, 0, 0))
    j.CreateLowerLimitAttr(-0.05); j.CreateUpperLimitAttr(0.05)
    if not a.artic: j.GetPrim().CreateAttribute("physics:excludeFromArticulation", Sdf.ValueTypeNames.Bool).Set(True)
    d = UsdPhysics.DriveAPI.Apply(j.GetPrim(), "linear"); d.CreateTypeAttr("force"); d.CreateStiffnessAttr(a.stiff); d.CreateDampingAttr(a.damp)
    d.CreateMaxForceAttr(a.maxforce); d.CreateTargetPositionAttr(float(s*OPEN))
    pads.append(pad); drives.append(d)
if a.artic: UsdPhysics.ArticulationRootAPI.Apply(base)
from isaacsim.core.api import World
w = World(physics_dt=1/a.hz, rendering_dt=1/a.hz, stage_units_in_meters=1.0)
px.CreateEnableGPUDynamicsAttr(True); px.CreateBroadphaseTypeAttr("GPU")
w.reset()
def step(n):
    for _ in range(n): w.step(render=False)
cache = lambda: UsdGeom.XformCache()
def wpos(p): return np.array(cache().GetLocalToWorldTransform(p).ExtractTranslation())
import omni.physics.tensors as tensors
sv = tensors.create_simulation_view("numpy", stage_id=omni.usd.get_context().get_stage_id()); sv.set_subspace_roots("/")
padv = sv.create_rigid_body_view(["/World/pad0", "/World/pad1"])
def padx(): return np.array(padv.get_transforms())[:, :3] @ RY[:, 0]          # pad positions along the (tilted) closing axis
if a.plate in ("deform", "surface"):
    defv = None
    def plate_pts():
        if defv is not None: return np.array(defv.get_simulation_nodal_positions()).reshape(-1, 3)
        return np.array(UsdGeom.PointBased(plate).GetPointsAttr().Get(), float)
else:
    platev = sv.create_rigid_body_view("/World/plate")
    def plate_pts(): return np.array(platev.get_transforms())[:, :3]
step(a.hz)                                  # settle 1 s
P0 = plate_pts(); x0 = padx()
if a.kin > 0:
    ops = [UsdGeom.Xformable(p).GetOrderedXformOps()[0] for p in pads]
    for i in range(120):
        u = (i + 1)/120; xo = OPEN + (a.kin*1e-3/2 + PT/2 - OPEN)*u
        for k, op in enumerate(ops): op.Set(Gf.Vec3d((-1, 1)[k]*xo, 0, ZP))
        step(1)
else:
    for k, d in enumerate(drives): d.GetTargetPositionAttr().Set(float((-1, 1)[k]*CLOSE))
    VMAX = 0.0; Pp = plate_pts()
    for _ in range(int(a.close_s*a.hz)):
        step(1); Pn = plate_pts(); VMAX = max(VMAX, float(np.linalg.norm(Pn - Pp, axis=1).max()*a.hz)); Pp = Pn
if a.gmul != 1.0:
    try: w.get_physics_context().set_gravity(-9.81*a.gmul)
    except Exception as ex_: sc.GetGravityMagnitudeAttr().Set(9.81*a.gmul); print("gravity via USD", ex_)
    step(a.hz//2)
x1 = padx(); P1 = plate_pts()
gap = float((x1[1] - PT/2) - (x1[0] + PT/2))
bt = UsdGeom.Xformable(base).GetOrderedXformOps()[0]; b0 = np.array(bt.Get())
n = int(0.08/0.05*a.hz)
for i in range(n):
    dzl = 0.08*(i + 1)/n; bt.Set(Gf.Vec3d(*(b0 + np.array([0, 0, dzl]))))
    if a.kin > 0:
        for k, op in enumerate(ops): xo = a.kin*1e-3/2 + PT/2; op.Set(Gf.Vec3d((-1, 1)[k]*xo, 0, ZP + dzl))
    step(1)
step(a.hz//2)
P2 = plate_pts(); x2 = padx()
rise = float((P2[:, 2].mean() - P1[:, 2].mean())*1000)
top1 = P1[:, 2] > P1[:, 2].max() - 0.012
res = dict(cfg=vars(a), P1_xspan_top_mm=[round(float(P1[top1, 0].min()*1000), 1), round(float(P1[top1, 0].max()*1000), 1)], P1_zmin_mm=round(float(P1[:, 2].min()*1000), 1), pad_x_open_mm=(x0*1000).round(2).tolist(), pad_x_closed_mm=(x1*1000).round(2).tolist(), pad_gap_closed_mm=round(gap*1000, 2),
           plate_thick_mm=a.thick_mm, plate_mean_rise_mm=round(rise, 1), plate_top_rise_mm=round(float((P2[:, 2].max() - P1[:, 2].max())*1000), 1),
           pad_gap_end_mm=round(float(((x2[1] - PT/2) - (x2[0] + PT/2))*1000), 2), nan=bool(np.isnan(P2).any()), vmax_close=round(VMAX, 3) if a.kin <= 0 else None)
res["bite_mm"] = a.bite_mm; res["pad_y_mm"] = a.pad_y_mm; res["tilt_deg"] = a.tilt_deg; res["held"] = bool(res["plate_mean_rise_mm"] > 60.0)
print("RESULT " + json.dumps(res), flush=True)
os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True); json.dump(res, open(a.out, "w"), indent=1)
app.close()
