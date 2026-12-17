"""fr3_pinch_harness.py -- friction-pinch test with the REAL FR3 hand of the dualarm_fr3_v3_volwrap scene.

Opens the delivered scene (read-only; edits live only in memory, nothing is saved) and turns it into a pure pinch test:
  * LeftARM deactivated. Right arm links fr3v2_1_link0..7 + everything under RightARM/Physics (arm joints and
    fr3_hand_joint) deactivated. panda_hand + both fingers + panda_finger_joint1/2 (drive, mimic, colliders,
    materials, masses) are kept untouched. The articulation root moves from RightARM to panda_hand (same
    64/8 iterations, self-collision off) so hand+fingers stay one articulation (needed by the mimic joint).
  * A kinematic carrier body (/World/HarnessCarrier, no collider) holds panda_hand through a PhysicsFixedJoint
    (excludeFromArticulation = True). The carrier is moved with tensor-API kinematic targets every physics step.
  * Carton: the four lids and their crease joints are deactivated (box = fully open), the base with its walls is
    made kinematic so it cannot be pushed. The wrap, mug, table are untouched.
  * --target rigid: wrap, wrap skin and mug are deactivated; a dynamic rigid plate (default 60 x 40 x 4 mm, 20 g,
    friction = --mfric) stands in a low static slot where the wrap target would be (positive control).

Timeline (physics 240 Hz, 1 world.step(render=False) = 1 physics step, counted with a physics callback):
  settle (default 1.5 s, hand parked high; doubles as free-air finger test: open / close to lower limit / open)
  -> move above the target (0.6 s) -> descend at --approach_speed -> close (0.4 s) -> wait (0.5 s)
  -> lift --lift_mm at --lift_speed -> hold (1 s).

Usage (6.0.1):  gpu_run.sh timeout 900 /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --out runs/x.json
        (5.1):  gpu_run.sh timeout 900 /isaac-sim/python.sh fr3_pinch_harness.py --out runs/x51.json
"""
import os, sys, json, math, time, argparse, threading
import numpy as np

SCENE = "/isaac-sim/test_scripts/wyattsheu/bobble_warp/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd"
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--usd", default=SCENE)
ap.add_argument("--target", default="wrap", choices=["wrap", "rigid"])
# wrap overrides (None = leave the scene value; values actually used are read back into the JSON)
ap.add_argument("--young", type=float); ap.add_argument("--poisson", type=float); ap.add_argument("--density", type=float)
ap.add_argument("--mfric", type=float, help="wrap friction (static=dynamic); in rigid mode the plate friction (default 0.8 = wrap value)")
ap.add_argument("--edamp", type=float, help="wrap elasticityDamping")
ap.add_argument("--selfcol", type=int, choices=[0, 1]); ap.add_argument("--maxdepen", type=float); ap.add_argument("--lin_damp", type=float)
ap.add_argument("--contact_offset", type=float); ap.add_argument("--rest_offset", type=float); ap.add_argument("--iters", type=int)
# hand overrides
ap.add_argument("--finger_maxforce", type=float, help="panda_finger_joint1 drive maxForce (scene 20 N)")
ap.add_argument("--finger_stiff", type=float, help="panda_finger_joint1 drive stiffness (scene 3000)")
ap.add_argument("--finger_damp", type=float, help="panda_finger_joint1 drive damping (scene 60)")
ap.add_argument("--finger_fric", type=float, help="friction of a COPY of the finger material bound to the right fingers only (scene 1.0/0.8)")
ap.add_argument("--close_target_mm", type=float, help="joint1 target when closing, mm per side (default = lower limit 5.84)")
ap.add_argument("--open_mm", type=float, default=40.0, help="joint1 target when open, mm per side")
# grasp
ap.add_argument("--grasp", default="auto", choices=["auto", "ridge", "pin"],
                help="auto: best straddle clearance among flap free-edge vertices, falls back to ridge; ridge: where the front/back flap edges meet on top; pin: --grasp_xyz/--axis")
ap.add_argument("--grasp_xyz", type=str, help="x,y,z (m) of the grasp point (pad tips straddle it); implies --grasp pin")
ap.add_argument("--axis", type=str, help="closing axis: x, y or an angle in deg (world yaw of the closing axis); with --grasp pin")
ap.add_argument("--straddle_mm", type=float, default=12.0, help="pad tips go this far below the grasp point")
ap.add_argument("--depth_mode", default="clear", choices=["clear", "fixed"],
                help="clear: stop the descent --margin_mm above the highest obstacle under the pads if that is higher; fixed: always go --straddle_mm below")
ap.add_argument("--margin_mm", type=float, default=2.0)
ap.add_argument("--approach_speed", type=float, default=0.05); ap.add_argument("--pre_mm", type=float, default=40.0, help="start of the descent above the grasp point")
ap.add_argument("--lift_mm", type=float, default=80.0); ap.add_argument("--lift_speed", type=float, default=0.05)
ap.add_argument("--settle_s", type=float, default=1.5); ap.add_argument("--close_s", type=float, default=0.4)
ap.add_argument("--wait_s", type=float, default=0.5); ap.add_argument("--hold_s", type=float, default=1.0)
# rigid plate (positive control)
ap.add_argument("--plate_mass", type=float, default=0.020); ap.add_argument("--plate_dims_mm", default="60,40,4", help="width along edge, height, thickness")
ap.add_argument("--drive", default="root", choices=["root", "carrier"],
                help="root: hand articulation root pose+velocity set every physics step (tensor API; works on the GPU pipeline). "
                     "carrier: kinematic carrier + fixed joint (6.0.1 GPU pipeline: kinematic targets not implemented, set_transforms does not move the joint -> hand stays put)")
ap.add_argument("--out", default=os.path.join(HERE, "runs", "run.json"))
ap.add_argument("--video", default="", help="mp4 path (optional; renders every 8th physics step, 2 cameras)")
ap.add_argument("--sample_every", type=int, default=12)
ap.add_argument("--freeair_only", type=int, default=0, help="1 = stop after the settle / free-air finger test")
ap.add_argument("--defplate_grid_mm", type=float, default=14.0, help="defplate in-plane node spacing (wrap ~14 mm)")
ap.add_argument("--finger_approx", default="", help="override finger collider physics:approximation (e.g. convexHull)")
ap.add_argument("--finger_co", type=float, help="finger collider contactOffset (m), scene 0.001")
ap.add_argument("--finger_ro", type=float, help="finger collider restOffset (m), scene 0")
ap.add_argument("--surface_wrap", type=int, default=0, help="1 = replace the volume TetMesh wrap by a PhysX surface deformable built from its 36x36 cloth layer (same vertex order)")
ap.add_argument("--surf_young", type=float, default=20000.0); ap.add_argument("--surf_bend", type=float, default=1.0); ap.add_argument("--surf_density", type=float, default=25.0)
ap.add_argument("--surf_selfcol", type=int, default=0)
ap.add_argument("--kin_hand", type=int, default=0, help="1 (with --cpu_pipeline 1) = FR3 hand + fingers are kinematic bodies posed from USD every step (position-controlled gripper); finger joints off; real hook-finger colliders touch the wrap")
ap.add_argument("--cpu_pipeline", type=int, default=0, help="1 = World(device=cpu) like pad_rig (USD-driven kinematic pads verified there); GPU dynamics stays on for the deformable")
ap.add_argument("--align_normal", type=int, default=0, help="1 = tilt the hand so the pad faces are parallel to the local sheet (closing axis = sheet normal, approach down along the sheet); tip goes --straddle_mm along the hand axis")
ap.add_argument("--kinpad_w", type=float, default=10.0, help="proxy pad width along the edge (mm)")
ap.add_argument("--kin_pads", type=int, default=0, help="1 = physics-only friction grip: two kinematic pad proxies (5x10x80 mm, finger material) follow the FR3 pad faces every step; real finger colliders are filtered against the wrap")
ap.add_argument("--attach", type=int, default=0, help="1 = pinch-attach: at pre-close, wrap vertices between the open pads are attached to panda_hand (OmniPhysicsVtxXformAttachment only, no PhysxAutoDeformableAttachmentAPI: in omni.physx 110 the auto API rewrites the vertex list to the whole sheet)")
ap.add_argument("--attach_max", type=int, default=24)
ap.add_argument("--release", type=int, default=0, help="1 = after the hold, remove the attachment, open the fingers and watch 1.5 s")
ap.add_argument("--defplate", type=int, default=0, help="1 = replace /World/plate by a small 2-layer TetMesh slab (60x40x4 mm, ~14 mm grid, same material/solver) standing in a static slot at --grasp_xyz (top-edge centre), closing axis world x; mug deactivated. Use with --target wrap --grasp pin --axis x --depth_mode fixed")
ap.add_argument("--npz", type=int, default=1, help="1 = save wrap point snapshots next to the JSON")
a = ap.parse_args()
if a.grasp_xyz: a.grasp = "pin"
OUT = os.path.abspath(a.out); os.makedirs(os.path.dirname(OUT), exist_ok=True)
LOGF = open(os.path.splitext(OUT)[0] + ".txt", "w")
def P(*m):
    t = " ".join(str(x) for x in m); print("[H] " + t, flush=True); LOGF.write(t + "\n"); LOGF.flush()
P("argv:", " ".join(sys.argv))

from isaacsim import SimulationApp
app = SimulationApp({"headless": True, "width": 1280, "height": 720})
import carb, omni.usd
try:
    import omni.physx.bindings._physx as pxb
    if hasattr(pxb, "SETTING_ENABLE_DEFORMABLE_BETA"):
        carb.settings.get_settings().set(pxb.SETTING_ENABLE_DEFORMABLE_BETA, True); P("deformable beta setting enabled (5.x)")
except Exception as e: P("pxb import:", e)
from pxr import Usd, UsdGeom, UsdPhysics, UsdShade, Gf, Sdf, Vt, PhysxSchema
omni.usd.get_context().open_stage(a.usd)
for _ in range(10): app.update()
st = omni.usd.get_context().get_stage()
try:
    import importlib.metadata as _im; ISAAC_VER = _im.version("isaacsim")
except Exception:
    ISAAC_VER = "?"
try:
    import omni.kit.app as _ka
    _em = _ka.get_app().get_extension_manager()
    PHYSX_VER = _em.get_extension_dict(_em.get_enabled_extension_id("omni.physx")).get("package", {}).get("version", "?")
except Exception:
    PHYSX_VER = "?"
P("isaacsim", ISAAC_VER, "omni.physx", PHYSX_VER, "python", sys.version.split()[0])

ROOT = "/World/FrankaDualARM_with_WorkTable"; RA = ROOT + "/RightARM"; B = RA + "/Geometry/base"
HAND = B + "/panda_hand"; LF = B + "/panda_leftfinger"; RF = B + "/panda_rightfinger"
J1 = HAND + "/panda_finger_joint1"; J2 = HAND + "/panda_finger_joint2"
PLATE, MUG, BOX = "/World/plate", "/World/mug", "/World/Box"
TIP = 0.1574            # hand origin -> finger tip along hand +z (custom_gripper_tip)
FACE0 = 0.0344          # inner pad face |y| in hand frame at q = 0.040 (measured from the collider mesh)
QOFF = 0.040 - FACE0    # inner face |y| = q - QOFF
PAD_Z = (TIP - 0.080, TIP)  # pad region along hand z (80 mm above the tip)
DT = 1.0/240.0

def M44(prim):  # world matrix, column-vector convention
    return np.array(UsdGeom.XformCache().GetLocalToWorldTransform(prim), float).T
def gfm(M): return Gf.Matrix4d(*[float(x) for x in np.asarray(M).T.ravel()])
def quat_xyzw(R):
    q = Gf.Matrix4d(*[float(x) for x in np.r_[np.c_[R, np.zeros(3)], [[0, 0, 0, 1]]].T.ravel()]).ExtractRotationQuat()
    return np.array([*q.GetImaginary(), q.GetReal()], float)
def R_from_xyzw(q):
    x, y, z, w = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
def Rz(t): c, s = math.cos(t), math.sin(t); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
def set_api_list(prim, remove=(), add=()):
    lo = prim.GetMetadata("apiSchemas")
    items = list(lo.GetAddedOrExplicitItems()) if lo else []
    items = [x for x in items if x not in remove] + [x for x in add if x not in items]
    prim.SetMetadata("apiSchemas", Sdf.TokenListOp.CreateExplicit(items))
def attr_set(prim, name, typ, val):
    at = prim.GetAttribute(name)
    if not at: at = prim.CreateAttribute(name, typ)
    at.Set(val)
def readback(prim, names): return {n: (prim.GetAttribute(n).Get() if prim.GetAttribute(n) else None) for n in names}
def jsonable(v):
    if isinstance(v, (np.floating, np.integer)): return v.item()
    if isinstance(v, np.ndarray): return v.tolist()
    if isinstance(v, (Gf.Vec3f, Gf.Vec3d)): return list(v)
    if isinstance(v, dict): return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)): return [jsonable(x) for x in v]
    if isinstance(v, float) and not math.isfinite(v): return None
    return v

# ---------------------------------------------------------------- initial wrap points (USD), tets, slab/tent tags
if a.defplate:
    _c = np.array([float(x) for x in a.grasp_xyz.split(",")]); _W, _H, _T = 0.060, 0.040, 0.004
    _xs = np.array([-_T/2, _T/2]); _ys = np.linspace(-_W/2, _W/2, int(round(_W/(a.defplate_grid_mm*1e-3))) + 1); _zs = np.linspace(-_H, 0, int(round(_H/(a.defplate_grid_mm*1e-3))) + 1)
    _id = lambda i, j, k: (k*len(_ys) + j)*2 + i
    _P = np.array([[_c[0] + _xs[i], _c[1] + _ys[j], _c[2] + _zs[k]] for k in range(len(_zs)) for j in range(len(_ys)) for i in range(2)])
    _tets = []
    for j in range(len(_ys) - 1):
        for k in range(len(_zs) - 1):
            v = [_id(i, jj, kk) for kk in (k, k + 1) for jj in (j, j + 1) for i in (0, 1)]   # hex corners v[0..7]: bit0 x, bit1 y, bit2 z
            for t4 in ((0, 1, 3, 7), (0, 1, 5, 7), (0, 2, 3, 7), (0, 2, 6, 7), (0, 4, 5, 7), (0, 4, 6, 7)):
                q = [v[t] for t in t4]; _qa, _qb, _qc, _qd = (_P[x] for x in q)
                if np.dot(np.cross(_qb - _qa, _qc - _qa), _qd - _qa) < 0: q[2], q[3] = q[3], q[2]
                _tets.append(q)
    _tets = np.array(_tets, int)
    from collections import Counter as _Ctr
    _fc = _Ctr(); _fo = {}
    for t4 in _tets:
        for f in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)):
            tri = [t4[x] for x in f]; key = tuple(sorted(tri)); _fc[key] += 1
            opp = [x for x in t4 if x not in tri][0]; nrm = np.cross(_P[tri[1]] - _P[tri[0]], _P[tri[2]] - _P[tri[0]])
            if np.dot(nrm, _P[opp] - _P[tri[0]]) > 0: tri = [tri[0], tri[2], tri[1]]
            _fo[key] = tri
    _surf = [_fo[k_] for k_, n_ in _fc.items() if n_ == 1]
    _pp = st.GetPrimAtPath(PLATE); _tm = UsdGeom.TetMesh(_pp)
    _tm.GetPointsAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*map(float, x)) for x in _P]))
    _tm.GetTetVertexIndicesAttr().Set(Vt.Vec4iArray([Gf.Vec4i(*map(int, x)) for x in _tets]))
    _tm.GetSurfaceFaceVertexIndicesAttr().Set(Vt.Vec3iArray([Gf.Vec3i(*map(int, x)) for x in _surf]))
    _pp.GetAttribute("omniphysics:restShapePoints").Set(Vt.Vec3fArray([Gf.Vec3f(*map(float, x)) for x in _P]))
    _pp.GetAttribute("omniphysics:restTetVtxIndices").Set(Vt.Vec4iArray([Gf.Vec4i(*map(int, x)) for x in _tets]))
    for _a in ("velocities", "physics:velocity"):
        if _pp.HasAttribute(_a): _pp.GetAttribute(_a).Clear()
    _xf = UsdGeom.Xformable(_pp); _xf.ClearXformOpOrder()
    for _q in ("/World/sheet_vis", "/World/mug"): st.GetPrimAtPath(_q).SetActive(False)
    def _scube(path, center, size):
        cb = UsdGeom.Cube.Define(st, path); cb.CreateSizeAttr(1.0); pr = cb.GetPrim()
        cb.AddTranslateOp().Set(Gf.Vec3d(*map(float, center))); cb.AddScaleOp().Set(Gf.Vec3f(*map(float, size))); UsdPhysics.CollisionAPI.Apply(pr)
    _zb = _c[2] - _H; _floor = 0.8370
    _scube("/World/DefPedestal", [_c[0], _c[1], (_floor + _zb)/2], [0.030, _W + 0.010, _zb - _floor])
    for _s in (-1, 1): _scube("/World/DefRail%d" % (_s > 0), [_c[0] + _s*(_T/2 + 0.001 + 0.002), _c[1], _zb + 0.005], [0.004, _W + 0.010, 0.010])
    print("[H] DEFPLATE: %d pts %d tets %d surf tris, mass %.2f g, top edge %s" % (len(_P), len(_tets), len(_surf), _W*_H*_T*float(st.GetPrimAtPath("/World/plate_mat").GetAttribute("omniphysics:density").Get())*1e3, np.round(_c, 4).tolist()), flush=True)
if a.surface_wrap:
    _old = st.GetPrimAtPath(PLATE); _Pall = np.array(UsdGeom.TetMesh(_old).GetPointsAttr().Get(), float); _G = 36; _Pc = _Pall[:_G*_G]
    _tris = []
    for _j in range(_G - 1):
        for _i in range(_G - 1):
            v0, v1, v2, v3 = _j*_G + _i, _j*_G + _i + 1, (_j + 1)*_G + _i, (_j + 1)*_G + _i + 1
            _tris += [(v0, v1, v3), (v0, v3, v2)]
    _tris = np.array(_tris, int)
    _old.SetActive(False)
    PLATE = "/World/surfwrap"; _mm = UsdGeom.Mesh.Define(st, PLATE); _sp = _mm.GetPrim()
    _v3 = lambda X: Vt.Vec3fArray([Gf.Vec3f(*map(float, q)) for q in X])
    _mm.GetPointsAttr().Set(_v3(_Pc)); _mm.GetFaceVertexCountsAttr().Set(Vt.IntArray([3]*len(_tris))); _mm.GetFaceVertexIndicesAttr().Set(Vt.IntArray([int(i) for i in _tris.ravel()]))
    for _api in ("OmniPhysicsDeformableBodyAPI", "OmniPhysicsSurfaceDeformableSimAPI", "PhysicsCollisionAPI", "MaterialBindingAPI", "PhysxSurfaceDeformableBodyAPI", "PhysxCollisionAPI"): _sp.ApplyAPI(_api)
    _sp.CreateAttribute("omniphysics:restShapePoints", Sdf.ValueTypeNames.Point3fArray).Set(_v3(_Pc))
    _sp.CreateAttribute("omniphysics:restTriVtxIndices", Sdf.ValueTypeNames.Int3Array).Set(Vt.Vec3iArray([Gf.Vec3i(*map(int, t)) for t in _tris]))
    for _k, _ty, _v in (("physxCollision:contactOffset", Sdf.ValueTypeNames.Float, 0.005), ("physxCollision:restOffset", Sdf.ValueTypeNames.Float, 0.001),
                        ("physxDeformableBody:selfCollision", Sdf.ValueTypeNames.Bool, bool(a.surf_selfcol)), ("physxDeformableBody:solverPositionIterationCount", Sdf.ValueTypeNames.UInt, 64),
                        ("physxDeformableBody:linearDamping", Sdf.ValueTypeNames.Float, 0.6), ("physxDeformableBody:maxDepenetrationVelocity", Sdf.ValueTypeNames.Float, 0.5),
                        ("physxDeformableBody:collisionIterationMultiplier", Sdf.ValueTypeNames.UInt, 2), ("physxDeformableBody:collisionPairUpdateFrequency", Sdf.ValueTypeNames.UInt, 2)):
        _sp.CreateAttribute(_k, _ty).Set(_v)
    _m = UsdShade.Material.Define(st, "/World/surf_mat").GetPrim()
    for _api in ("OmniPhysicsBaseMaterialAPI", "OmniPhysicsDeformableMaterialAPI", "OmniPhysicsSurfaceDeformableMaterialAPI", "PhysxSurfaceDeformableMaterialAPI"): _m.ApplyAPI(_api)
    for _k, _v in (("omniphysics:youngsModulus", a.surf_young), ("omniphysics:poissonsRatio", 0.45), ("omniphysics:density", a.surf_density),
                   ("omniphysics:dynamicFriction", a.mfric if a.mfric is not None else 0.8), ("omniphysics:staticFriction", a.mfric if a.mfric is not None else 0.8),
                   ("omniphysics:surfaceThickness", 0.004), ("omniphysics:surfaceBendStiffness", a.surf_bend),
                   ("physxDeformableMaterial:bendDamping", 0.85), ("physxDeformableMaterial:elasticityDamping", 0.85)):
        _m.CreateAttribute(_k, Sdf.ValueTypeNames.Float).Set(float(_v))
    UsdShade.MaterialBindingAPI.Apply(_sp).Bind(UsdShade.Material(_m), UsdShade.Tokens.weakerThanDescendants, "physics")
    print("[H] SURFACE WRAP: %d pts %d tris, E %.0f bend %.2f density %.0f (%.1f g est), selfcol %d" % (len(_Pc), len(_tris), a.surf_young, a.surf_bend, a.surf_density, a.surf_density*0.004*0.25*1000, a.surf_selfcol), flush=True)
plate_prim = st.GetPrimAtPath(PLATE); tm = UsdGeom.TetMesh(plate_prim)
P_USD0 = np.array(tm.GetPointsAttr().Get(), float)
TET = np.array(tm.GetTetVertexIndicesAttr().Get(), int).reshape(-1, 4) if not a.surface_wrap else np.c_[_tris, _tris[:, 0]]
NV = len(P_USD0)
def tet_vol(Pn):
    a0, b0, c0, d0 = (Pn[TET[:, k]] for k in range(4))
    return np.einsum("ij,ij->i", np.cross(b0 - a0, c0 - a0), d0 - a0)/6.0
_rest = plate_prim.GetAttribute("omniphysics:restShapePoints").Get()
VOL_REST = tet_vol(np.array(_rest, float) if _rest is not None else P_USD0)
_deg = np.bincount(TET.ravel(), minlength=NV); APEX = _deg == 1; TENT_T = APEX[TET].any(1)
V_TENT = np.zeros(NV, bool); V_TENT[TET[TENT_T].ravel()] = True; V_SLAB = np.zeros(NV, bool); V_SLAB[TET[~TENT_T].ravel()] = True
G = 36; L1 = G*G   # cloth layer = first 36x36 vertices, index j*G + i (deform_wrap_test.vid)
def vtype(i): return ("slab+tent" if V_TENT[i] and V_SLAB[i] else "slab" if V_SLAB[i] else "tent") + ("(apex)" if APEX[i] else "")

# ---------------------------------------------------------------- stage edits (in memory only)
st.GetPrimAtPath(ROOT + "/LeftARM").SetActive(False)
for k in range(8): st.GetPrimAtPath(B + "/fr3v2_1_link%d" % k).SetActive(False)
st.GetPrimAtPath(RA + "/Physics").SetActive(False)            # fr3v2_1_base_joint, joint1..7, fr3_hand_joint
ra_prim, hand_prim = st.GetPrimAtPath(RA), st.GetPrimAtPath(HAND)
_artattrs = readback(ra_prim, ["physxArticulation:solverPositionIterationCount", "physxArticulation:solverVelocityIterationCount", "physxArticulation:enabledSelfCollisions"])
set_api_list(ra_prim, remove=("PhysicsArticulationRootAPI", "PhysxArticulationAPI"))
if not a.kin_hand: set_api_list(hand_prim, add=("PhysicsArticulationRootAPI", "PhysxArticulationAPI"))
else:
    for _p in (HAND, LF, RF): UsdPhysics.RigidBodyAPI(st.GetPrimAtPath(_p)).CreateKinematicEnabledAttr(True)
    for _j in (J1, J2): st.GetPrimAtPath(_j).SetActive(False)
attr_set(hand_prim, "physxArticulation:solverPositionIterationCount", Sdf.ValueTypeNames.Int, int(_artattrs["physxArticulation:solverPositionIterationCount"] or 64))
attr_set(hand_prim, "physxArticulation:solverVelocityIterationCount", Sdf.ValueTypeNames.Int, int(_artattrs["physxArticulation:solverVelocityIterationCount"] or 8))
attr_set(hand_prim, "physxArticulation:enabledSelfCollisions", Sdf.ValueTypeNames.Bool, bool(_artattrs["physxArticulation:enabledSelfCollisions"] or False))
for nm in ("fxp", "fxn", "fyp", "fyn"):
    st.GetPrimAtPath(BOX + "/" + nm).SetActive(False); st.GetPrimAtPath(BOX + "/crease_" + nm).SetActive(False)
st.GetPrimAtPath(BOX + "/base").GetAttribute("physics:kinematicEnabled").Set(True)
j1p = st.GetPrimAtPath(J1)
for flag, nm in ((a.finger_maxforce, "maxForce"), (a.finger_stiff, "stiffness"), (a.finger_damp, "damping")):
    if flag is not None: j1p.GetAttribute("drive:linear:physics:" + nm).Set(float(flag))
Q_LO = float(j1p.GetAttribute("physics:lowerLimit").Get()); Q_HI = float(j1p.GetAttribute("physics:upperLimit").Get())
Q_CLOSE = Q_LO if a.close_target_mm is None else a.close_target_mm/1000.0
Q_OPEN = a.open_mm/1000.0
if a.finger_fric is not None:
    fm = UsdShade.Material.Define(st, "/World/HarnessFingerMat"); fp = fm.GetPrim(); UsdPhysics.MaterialAPI.Apply(fp)
    attr_set(fp, "physics:staticFriction", Sdf.ValueTypeNames.Float, float(a.finger_fric)); attr_set(fp, "physics:dynamicFriction", Sdf.ValueTypeNames.Float, float(a.finger_fric))
    attr_set(fp, "physics:restitution", Sdf.ValueTypeNames.Float, 0.0)
    for f in (LF, RF):
        UsdShade.MaterialBindingAPI.Apply(st.GetPrimAtPath(f + "/CustomGripper/geometry")).Bind(fm, UsdShade.Tokens.weakerThanDescendants, "physics")
for f in (LF, RF):
    _g = st.GetPrimAtPath(f + "/CustomGripper/geometry")
    if a.finger_approx: _g.GetAttribute("physics:approximation").Set(a.finger_approx)
    if a.finger_co is not None: _g.GetAttribute("physxCollision:contactOffset").Set(float(a.finger_co))
    if a.finger_ro is not None: _g.GetAttribute("physxCollision:restOffset").Set(float(a.finger_ro))
pm = st.GetPrimAtPath("/World/plate_mat")
for flag, nm in ((a.young, "omniphysics:youngsModulus"), (a.poisson, "omniphysics:poissonsRatio"), (a.density, "omniphysics:density"),
                 (a.mfric if a.target == "wrap" else None, "omniphysics:staticFriction"), (a.mfric if a.target == "wrap" else None, "omniphysics:dynamicFriction"),
                 (a.edamp, "physxDeformableMaterial:elasticityDamping")):
    if flag is not None: pm.GetAttribute(nm).Set(float(flag))
for flag, nm, typ in ((a.selfcol, "physxDeformableBody:selfCollision", bool), (a.maxdepen, "physxDeformableBody:maxDepenetrationVelocity", float),
                      (a.lin_damp, "physxDeformableBody:linearDamping", float), (a.contact_offset, "physxCollision:contactOffset", float),
                      (a.rest_offset, "physxCollision:restOffset", float), (a.iters, "physxDeformableBody:solverPositionIterationCount", int)):
    if flag is not None: plate_prim.GetAttribute(nm).Set(typ(flag))

# ---------------------------------------------------------------- grasp-target selection
def mug_points_world(T_body=None):
    g = st.GetPrimAtPath(MUG + "/geo"); pts = np.array(UsdGeom.Mesh(g).GetPointsAttr().Get(), float)
    Mb = M44(st.GetPrimAtPath(MUG)); Mg = M44(g); Lg = np.linalg.inv(Mb) @ Mg
    if T_body is not None: Mb = T_body
    W = (Mb @ Lg @ np.c_[pts, np.ones(len(pts))].T).T[:, :3]
    return W
BOXM = M44(st.GetPrimAtPath(BOX + "/base"))
def wall_top_points():
    pts = []
    for w in ("wxp", "wxn", "wyp", "wyn"):
        r = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render", "proxy"]).ComputeWorldBound(st.GetPrimAtPath(BOX + "/base/" + w)).ComputeAlignedRange()
        lo, hi = np.array(r.GetMin()), np.array(r.GetMax())
        for u in np.linspace(0, 1, 60):
            for v in (0.0, 0.5, 1.0):
                pts.append([lo[0] + (hi[0]-lo[0])*(u if hi[0]-lo[0] > hi[1]-lo[1] else v), lo[1] + (hi[1]-lo[1])*(v if hi[0]-lo[0] > hi[1]-lo[1] else u), hi[2]])
    return np.array(pts)
BOX_FLOOR_Z = 0.8370
def side_clearance(c, axis_xy, obst, gap, pad_half_w=0.0105 + 0.003, fing_t=0.026):
    """for both pads (fingers open at `gap`): c_z minus the highest obstacle point under the pad footprint."""
    ax = np.array([axis_xy[0], axis_xy[1]]); ax /= np.linalg.norm(ax); pe = np.array([-ax[1], ax[0]])
    d = obst[:, :2] - c[:2]; al = d @ ax; pp = d @ pe
    res = []
    for s in (-1.0, 1.0):
        m = (np.abs(pp) <= pad_half_w) & (s*al >= gap/2 - 0.001) & (s*al <= gap/2 + fing_t + 0.001)
        top = obst[m, 2].max() if m.any() else BOX_FLOOR_Z
        res.append(float(c[2] - top))
    return res
def choose_target(Pn, mugW):
    gap = 2*(Q_OPEN - QOFF)
    obst = np.r_[Pn, mugW, wall_top_points()]
    cl = Pn[:L1]
    inward = {}
    for i in range(1, G - 1):
        inward[0*G + i] = 2*G + i; inward[(G-1)*G + i] = (G-3)*G + i
        inward[i*G + 0] = i*G + 2; inward[i*G + G - 1] = i*G + G - 3
    cands = []
    for b, n in inward.items():
        dv = cl[b] - cl[n]; hz = np.linalg.norm(dv[:2]); inc = math.degrees(math.atan2(dv[2], hz))
        out_dir = dv[:2]/max(hz, 1e-9)        # horizontal direction from the flap towards its free edge
        for axn, axv in (("x", (1.0, 0.0)), ("y", (0.0, 1.0)), ("edge-normal", tuple(out_dir))):
            c0, c1 = side_clearance(cl[b], axv, obst, gap)
            cands.append(dict(v=int(b), xyz=cl[b].round(4).tolist(), z_rel_box_mm=round((cl[b][2] - BOX_FLOOR_Z)*1000, 1), incl_deg=round(inc, 1),
                              axis=axn, axis_xy=[round(float(x), 4) for x in axv], clear_mm=[round(c0*1000, 1), round(c1*1000, 1)], score_mm=round(min(c0, c1)*1000, 1), type=vtype(b)))
    cands.sort(key=lambda d: -d["score_mm"])
    return cands, obst, gap
def ridge_target(Pn, mugW):
    """pinch across the ridge where the front/back flap free edges (cloth rows j=0 and j=35) meet on top; closing along x."""
    gap = 2*(Q_OPEN - QOFF); obst = np.r_[Pn, mugW, wall_top_points()]
    r0 = np.arange(1, G - 1); r35 = (G - 1)*G + np.arange(1, G - 1)
    best = None
    for i in r0:
        j = r35[np.argmin(np.linalg.norm(Pn[r35, :2] - Pn[i, :2], axis=1))]
        d = np.linalg.norm(Pn[i, :2] - Pn[j, :2])
        if d < 0.03 and abs(Pn[i, 1]) < 0.06:
            sc = (Pn[i, 2] + Pn[j, 2])/2
            if best is None or sc > best[0]: best = (sc, i, j)
    if best is None:
        i = r0[np.argmax(Pn[r0, 2])]; j = i; best = (Pn[i, 2], i, j)
    _, i, j = best
    c = (Pn[i] + Pn[j])/2; c[2] = max(Pn[i, 2], Pn[j, 2])
    c0, c1 = side_clearance(c, (1.0, 0.0), obst, gap)
    return dict(v=int(i), v_other=int(j), xyz=c.round(4).tolist(), z_rel_box_mm=round((c[2] - BOX_FLOOR_Z)*1000, 1), axis="x", axis_xy=[1.0, 0.0],
                clear_mm=[round(c0*1000, 1), round(c1*1000, 1)], score_mm=round(min(c0, c1)*1000, 1), type=vtype(i) + "/" + vtype(j),
                edge_gap_mm=round(float(np.linalg.norm(Pn[i, :2] - Pn[j, :2]))*1000, 1)), obst, gap
def axis_from_flag(s):
    if s is None or s == "x": return (1.0, 0.0)
    if s == "y": return (0.0, 1.0)
    t = math.radians(float(s)); return (math.cos(t), math.sin(t))

# ---------------------------------------------------------------- hand pose helpers + re-pose hand before play
H0 = M44(hand_prim); R0 = H0[:3, :3]
def hand_R(axis_xy):
    """hand orientation = authored (approach straight down) with a world yaw so that hand +y (closing axis) = axis_xy."""
    y0 = R0[:, 1]; t = math.atan2(axis_xy[1], axis_xy[0]) - math.atan2(y0[1], y0[0]); return Rz(t) @ R0
def hand_pose_for_tip(tip, R): return np.asarray(tip, float) - R[:, 2]*TIP      # origin = tip - TIP * (hand +z)
PARK_TIP = np.array([0.30, 0.0, 1.10])
R_PARK = hand_R((1.0, 0.0)) if a.target == "rigid" or a.axis is not None else R0
def place_links(Hn):
    D = Hn @ np.linalg.inv(H0)
    for p in (HAND, LF, RF):
        pr = st.GetPrimAtPath(p); Wn = D @ M44(pr); par = M44(pr.GetParent())
        pr.GetAttribute("xformOp:transform").Set(gfm(np.linalg.inv(par) @ Wn))
Hp = np.eye(4); Hp[:3, :3] = R_PARK; Hp[:3, 3] = hand_pose_for_tip(PARK_TIP, R_PARK)
place_links(Hp)
KH_REL = {p: np.linalg.inv(Hp) @ M44(st.GetPrimAtPath(p)) for p in (HAND, LF, RF)}     # link pose in the hand frame at q = 0.040
KH = {"q": 0.040, "tgt": 0.040}
def kh_place(T, q):
    for p, sgn in ((HAND, 0), (LF, 1), (RF, -1)):
        Wn = T @ KH_REL[p]; Wn[:3, 3] += T[:3, :3] @ np.array([0.0, sgn*(q - 0.040), 0.0])
        pr = st.GetPrimAtPath(p); par = M44(pr.GetParent()); pr.GetAttribute("xformOp:transform").Set(gfm(np.linalg.inv(par) @ Wn))
if a.drive == "carrier":
  car = UsdGeom.Xform.Define(st, "/World/HarnessCarrier"); carp = car.GetPrim()
  car.AddTransformOp().Set(gfm(Hp))
  UsdPhysics.RigidBodyAPI.Apply(carp).CreateKinematicEnabledAttr(True)
  _mapi = UsdPhysics.MassAPI.Apply(carp); _mapi.CreateMassAttr(1.0); _mapi.CreateDiagonalInertiaAttr(Gf.Vec3f(1e-3, 1e-3, 1e-3))
  fj = UsdPhysics.FixedJoint.Define(st, "/World/HarnessCarrierJoint")
  fj.CreateBody0Rel().SetTargets([carp.GetPath()]); fj.CreateBody1Rel().SetTargets([hand_prim.GetPath()])
  fj.CreateLocalPos0Attr(Gf.Vec3f(0, 0, 0)); fj.CreateLocalRot0Attr(Gf.Quatf(1, 0, 0, 0)); fj.CreateLocalPos1Attr(Gf.Vec3f(0, 0, 0)); fj.CreateLocalRot1Attr(Gf.Quatf(1, 0, 0, 0))
  fj.CreateExcludeFromArticulationAttr(True)

# ---------------------------------------------------------------- rigid positive control: plate in a low static slot
PL_W, PL_H, PL_T = [float(x)/1000 for x in a.plate_dims_mm.split(",")]
RIGID_TGT = None
if a.target == "rigid":
    mugW0 = mug_points_world()
    if a.grasp == "pin":
        c = np.array([float(x) for x in a.grasp_xyz.split(",")]); axv = axis_from_flag(a.axis); RIGID_TGT = dict(xyz=c.tolist(), axis_xy=list(axv), how="pin")
    elif a.grasp == "ridge":
        RIGID_TGT = ridge_target(P_USD0, mugW0)[0]; RIGID_TGT["how"] = "ridge (initial USD points)"
    else:
        cands, _, _ = choose_target(P_USD0, mugW0); RIGID_TGT = cands[0] if cands[0]["score_mm"] >= a.straddle_mm else ridge_target(P_USD0, mugW0)[0]
        RIGID_TGT["how"] = "auto (initial USD points)"
    for p in (PLATE, "/World/sheet_vis", MUG): st.GetPrimAtPath(p).SetActive(False)
    c = np.array(RIGID_TGT["xyz"]); axv = np.array(RIGID_TGT["axis_xy"]); t = math.atan2(axv[1], axv[0])
    Rp = Rz(t)        # plate local x = closing axis (thickness), y = along edge (width), z = up (height)
    def cube(path, center, size, R, dynamic=False, mass=None, fric=None):
        cb = UsdGeom.Cube.Define(st, path); cb.CreateSizeAttr(1.0); pr = cb.GetPrim()
        M = np.eye(4); M[:3, :3] = R @ np.diag(size); M[:3, 3] = center
        cb.AddTransformOp().Set(gfm(M)); UsdPhysics.CollisionAPI.Apply(pr)
        if dynamic:
            UsdPhysics.RigidBodyAPI.Apply(pr); UsdPhysics.MassAPI.Apply(pr).CreateMassAttr(float(mass))
        if fric is not None:
            mt = UsdShade.Material.Define(st, path + "_mat"); UsdPhysics.MaterialAPI.Apply(mt.GetPrim())
            attr_set(mt.GetPrim(), "physics:staticFriction", Sdf.ValueTypeNames.Float, float(fric)); attr_set(mt.GetPrim(), "physics:dynamicFriction", Sdf.ValueTypeNames.Float, float(fric))
            UsdShade.MaterialBindingAPI.Apply(pr).Bind(mt, UsdShade.Tokens.weakerThanDescendants, "physics")
        return pr
    # NOTE: a Cube with a scaled transform is fine for PhysX (box geometry from scale)
    z_bot = c[2] - PL_H; ped_h = z_bot - BOX_FLOOR_Z
    cube("/World/HarnessPlate", np.array([c[0], c[1], c[2] - PL_H/2]), np.array([PL_T, PL_W, PL_H]), Rp, True, a.plate_mass, a.mfric if a.mfric is not None else 0.8)
    cube("/World/HarnessPedestal", np.array([c[0], c[1], BOX_FLOOR_Z + ped_h/2]), np.array([0.030, PL_W + 0.010, ped_h]), Rp)
    for s in (-1, 1):   # slot rails, 3 mm high, 1 mm clearance either side of the plate
        off = Rp @ np.array([s*(PL_T/2 + 0.001 + 0.002), 0, 0])
        cube("/World/HarnessRail%d" % (s > 0), np.array([c[0], c[1], z_bot + 0.0015]) + off, np.array([0.004, PL_W + 0.010, 0.003]), Rp)
    P("rigid control: plate %.0fx%.0fx%.0f mm %.0f g friction %.2f, top edge at" % (PL_W*1e3, PL_H*1e3, PL_T*1e3, a.plate_mass*1e3, a.mfric if a.mfric is not None else 0.8),
      np.round(c, 4).tolist(), "axis", np.round(axv, 3).tolist(), "pedestal height %.1f mm (wrap, sheet_vis, mug deactivated)" % (ped_h*1e3), "target", RIGID_TGT)

# ---------------------------------------------------------------- effective settings (read back)
EFF = dict(
    finger_joint1=readback(j1p, ["drive:linear:physics:stiffness", "drive:linear:physics:damping", "drive:linear:physics:maxForce", "physics:lowerLimit", "physics:upperLimit", "physxJoint:maxJointVelocity"]),
    finger_joint2=dict(readback(st.GetPrimAtPath(J2), ["physxMimicJoint:rotX:gearing", "physics:lowerLimit", "physics:upperLimit"]),
                       apiSchemas=list(st.GetPrimAtPath(J2).GetMetadata("apiSchemas").GetAddedOrExplicitItems())),
    finger_material=(lambda m: readback(st.GetPrimAtPath(m), ["physics:staticFriction", "physics:dynamicFriction"]) | {"path": m})(
        "/World/HarnessFingerMat" if a.finger_fric is not None else "/World/ContactPhysics/Material"),
    finger_collider=readback(st.GetPrimAtPath(LF + "/CustomGripper/geometry"), ["physics:approximation", "physxCollision:contactOffset", "physxCollision:restOffset"]),
    masses={p.split("/")[-1]: st.GetPrimAtPath(p).GetAttribute("physics:mass").Get() for p in (HAND, LF, RF)},
    hand_apis=list(hand_prim.GetMetadata("apiSchemas").GetAddedOrExplicitItems()),
    wrap_material=readback(pm, ["omniphysics:youngsModulus", "omniphysics:poissonsRatio", "omniphysics:density", "omniphysics:staticFriction", "omniphysics:dynamicFriction", "physxDeformableMaterial:elasticityDamping"]),
    wrap_body=readback(plate_prim, ["physxDeformableBody:selfCollision", "physxDeformableBody:maxDepenetrationVelocity", "physxDeformableBody:linearDamping",
                                    "physxCollision:contactOffset", "physxCollision:restOffset", "physxDeformableBody:solverPositionIterationCount",
                                    "physxDeformableBody:collisionIterationMultiplier", "physxDeformableBody:collisionPairUpdateFrequency"]),
    close_target=Q_CLOSE, open_target=Q_OPEN)
P("effective:", json.dumps(jsonable(EFF)))

# ---------------------------------------------------------------- play
from isaacsim.core.api import World
_scn = st.GetPrimAtPath("/physicsScene"); SCN0 = {at.GetName(): at.Get() for at in _scn.GetAttributes() if at.HasAuthoredValue()}
# GPU pipeline (deformables are GPU-only; the tensor API only serves deformable nodal positions from a GPU simulation view)
KINP = []
if a.kin_pads:
    _fm = UsdShade.Material(st.GetPrimAtPath("/World/HarnessFingerMat" if a.finger_fric is not None else "/World/ContactPhysics/Material"))
    for _k in range(2):
        _x = UsdGeom.Xform.Define(st, "/World/KinPad%d" % _k); _x.AddTranslateOp().Set(Gf.Vec3d(0, 0, 3 + _k)); _x.AddOrientOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Quatd(1, 0, 0, 0))
        UsdPhysics.RigidBodyAPI.Apply(_x.GetPrim()).CreateKinematicEnabledAttr(True)
        _c = UsdGeom.Cube.Define(st, "/World/KinPad%d/geo" % _k); _c.CreateSizeAttr(1.0); UsdGeom.Xformable(_c).AddScaleOp().Set(Gf.Vec3f(a.kinpad_w*1e-3, 0.005, 0.080))
        _g = _c.GetPrim(); UsdPhysics.CollisionAPI.Apply(_g); _pc = PhysxSchema.PhysxCollisionAPI.Apply(_g); _pc.CreateContactOffsetAttr(0.001); _pc.CreateRestOffsetAttr(0.0)
        UsdShade.MaterialBindingAPI.Apply(_g).Bind(_fm, UsdShade.Tokens.weakerThanDescendants, "physics")
        UsdGeom.Imageable(_c).CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)
        KINP.append(_x)
    _fp = UsdPhysics.FilteredPairsAPI.Apply(st.GetPrimAtPath(PLATE)); _fp.CreateFilteredPairsRel().SetTargets([Sdf.Path(LF + "/CustomGripper/geometry"), Sdf.Path(RF + "/CustomGripper/geometry")])
    P("kin_pads: 2 kinematic pad proxies follow the pad faces; finger colliders filtered against the wrap")
def kinpads_update():
    if not KINP: return
    T = CAR["T"]; q = qpos(); R = T[:3, :3]
    qq = Gf.Matrix3d(*R.T.flatten().tolist()).ExtractRotation().GetQuat()
    rows = []
    for _k, sgn in enumerate((1, -1)):
        yoff = sgn*((q[0] if sgn > 0 else q[1]) - QOFF + 0.0025)
        pos = T[:3, 3] + R @ np.array([0.0, yoff, TIP - 0.040])
        rows.append(np.r_[pos, quat_xyzw(R)])
        if True:
            ops = KINP[_k].GetOrderedXformOps(); ops[0].Set(Gf.Vec3d(*map(float, pos))); ops[1].Set(Gf.Quatd(qq.GetReal(), *qq.GetImaginary()))
    STATE["kp_intended"] = np.array(rows)[:, :3]
world = World(physics_dt=DT, rendering_dt=DT*8, stage_units_in_meters=1.0, backend="torch", device=("cpu" if a.cpu_pipeline else "cuda:0"))
# World() re-authors the physics scene (it switched GPU dynamics OFF in 6.0.1 -> "Deformable Body feature is only supported on GPU").
# Restore every scene attribute the delivered USD authored, and report what World() had changed.
_chg = {}
for k_, v_ in SCN0.items():
    at = _scn.GetAttribute(k_); nv = at.Get()
    if nv != v_: _chg[k_] = (str(v_), str(nv)); at.Set(v_)
for k_ in [at.GetName() for at in _scn.GetAttributes() if at.HasAuthoredValue() and at.GetName() not in SCN0]: _chg[k_] = ("<unauthored>", str(_scn.GetAttribute(k_).Get()))
P("physics scene: World() changed", _chg, "-> restored the authored values")
P("physics scene now:", {k_: str(_scn.GetAttribute(k_).Get()) for k_ in ("physxScene:enableGPUDynamics", "physxScene:broadphaseType", "physxScene:solverType", "physxScene:timeStepsPerSecond")})
NSTEP = [0]
world.add_physics_callback("harness_count", lambda dt_: NSTEP.__setitem__(0, NSTEP[0] + 1))
CAMS = []; RAW = None
VISM = None
if a.video:
    import imageio, omni.replicator.core as rep
    if a.target == "wrap":   # visual-only copy of the tet-mesh surface, updated from the simulated nodes on every video frame
        st.GetPrimAtPath("/World/sheet_vis").SetActive(False)        # delivered skin is not synced without the backend's vis_map code
        _sf = np.array(tm.GetSurfaceFaceVertexIndicesAttr().Get(), int).reshape(-1, 3)
        VISM = UsdGeom.Mesh.Define(st, "/World/harness_wrap_vis"); VISM.CreateFaceVertexCountsAttr([3]*len(_sf)); VISM.CreateFaceVertexIndicesAttr(_sf.ravel().tolist())
        VISM.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(P_USD0.astype(np.float32))); VISM.CreateDoubleSidedAttr(True); VISM.CreateSubdivisionSchemeAttr("none")
        VISM.CreateDisplayColorAttr([Gf.Vec3f(0.85, 0.9, 0.95)])
    from isaacsim.core.utils.viewports import set_camera_view
    for nm_, eye, tg in (("ang", (0.62, -0.30, 1.20), (0.30, 0.0, 0.96)), ("side", (0.30, -0.45, 1.00), (0.30, 0.0, 0.96))):
        cp = "/World/harness_cam_" + nm_; cc = UsdGeom.Camera.Define(st, cp); cc.GetFocalLengthAttr().Set(24.0); cc.GetClippingRangeAttr().Set(Gf.Vec2f(0.005, 100.0))
        rp = rep.create.render_product(cp, (640, 480)); an = rep.AnnotatorRegistry.get_annotator("rgb"); an.attach([rp]); CAMS.append(an)
        set_camera_view(eye=eye, target=tg, camera_prim_path=cp)
    RAW = imageio.get_writer(os.path.abspath(a.video), fps=30, codec="libx264", quality=8, pixelformat="yuv420p", macro_block_size=1)
world.reset()
import omni.physics.tensors as tensors
try:
    sv = tensors.create_simulation_view("torch", stage_id=omni.usd.get_context().get_stage_id())
except TypeError:
    sv = tensors.create_simulation_view("torch")
try: sv.set_subspace_roots("/")
except Exception as e: P("set_subspace_roots:", e)
if not a.kin_hand:
    art = sv.create_articulation_view(HAND)
    P("articulation view count", art.count, "dofs", list(art.dof_paths[0]) if art.count else None, "links", list(art.link_paths[0]) if art.count else None)
    assert art.count == 1, "articulation view did not find the hand"
    DP = list(art.dof_paths[0]); IJ1 = [i for i, p in enumerate(DP) if p.endswith("panda_finger_joint1")][0]; IJ2 = [i for i, p in enumerate(DP) if p.endswith("panda_finger_joint2")][0]
    LP = list(art.link_paths[0]); IHAND = [i for i, p in enumerate(LP) if p.endswith("panda_hand")][0]
else:
    art = None; P("kin_hand: FR3 hand + fingers kinematic, posed from USD each step (finger speed 0.085 m/s)")
try:
    sv.initialize_kinematic_bodies(); P("initialize_kinematic_bodies() ok")
except Exception as e: P("initialize_kinematic_bodies:", e)
KPV = sv.create_rigid_body_view(["/World/KinPad0", "/World/KinPad1"]) if KINP else None
if KPV is not None:
    P("kin pad tensor view count", KPV.count)
    try: sv.initialize_kinematic_bodies(); P("initialize_kinematic_bodies() after kin pad view ok")
    except Exception as e: P("initialize_kinematic_bodies (kin pads):", e)
carv = sv.create_rigid_body_view("/World/HarnessCarrier") if a.drive == "carrier" else None
mugv = sv.create_rigid_body_view(MUG) if (a.target == "wrap" and not a.defplate) else None
platev = sv.create_rigid_body_view("/World/HarnessPlate") if a.target == "rigid" else None
defv = None
if a.target == "wrap":
    try:
        defv = (sv.create_surface_deformable_body_view(PLATE) if a.surface_wrap else sv.create_volume_deformable_body_view(PLATE)); P("deformable view count", defv.count, "max nodes", defv.max_simulation_nodes_per_body)
    except Exception as e:
        P("volume deformable view failed -> using USD points:", e); defv = None
import torch
TDEV = "cpu" if a.cpu_pipeline else "cuda:0"
IDX0 = torch.tensor([0], dtype=torch.int32, device=TDEV)
def tn(x): return x.detach().cpu().numpy().astype(float) if hasattr(x, "detach") else np.asarray(x, float)
def tt(x): return torch.tensor(np.asarray(x, np.float32), device=TDEV)
def wrap_pts():
    if defv is not None:
        try: return tn(defv.get_simulation_nodal_positions()).reshape(-1, 3)[:NV]
        except Exception: pass
    return np.array(tm.GetPointsAttr().Get(), float)
def qpos(): q = tn(art.get_dof_positions()).reshape(-1); return float(q[IJ1]), float(q[IJ2])
def set_finger(q):
    tgt = tn(art.get_dof_position_targets()).reshape(1, -1); tgt[0, IJ1] = q; tgt[0, IJ2] = q
    art.set_dof_position_targets(tt(tgt), IDX0)
def hand_T():
    tr = tn(art.get_link_transforms()).reshape(-1, 7)[IHAND]; M = np.eye(4); M[:3, :3] = R_from_xyzw(tr[3:]); M[:3, 3] = tr[:3]; return M
if a.kin_hand:
    def qpos(): return float(KH["q"]), float(KH["q"])
    def set_finger(q): KH["tgt"] = float(q)
    def hand_T(): return M44(st.GetPrimAtPath(HAND))
def body_T(view):
    tr = tn(view.get_transforms()).reshape(-1, 7)[0]; M = np.eye(4); M[:3, :3] = R_from_xyzw(tr[3:]); M[:3, 3] = tr[:3]; return M
CAR = {"T": Hp.copy()}
def set_carrier(T):
    CAR["T"] = T; d = np.r_[T[:3, 3], quat_xyzw(T[:3, :3])].astype(np.float32).reshape(1, 7)
    if a.drive == "root": return          # applied in step() before every physics step
    if CAR.get("mode") != "transforms":
        try:
            carv.set_kinematic_targets(tt(d), IDX0); CAR["mode"] = "kinematic_targets"; return
        except Exception as e:
            P("set_kinematic_targets unavailable (%s) -> carrier driven with set_transforms (+ set_velocities) every step" % e); CAR["mode"] = "transforms"
    v = np.zeros((1, 6), np.float32)
    if "prev" in CAR: v[0, :3] = (T[:3, 3] - CAR["prev"])/DT
    CAR["prev"] = T[:3, 3].copy()
    carv.set_transforms(tt(d), IDX0)
    try: carv.set_velocities(tt(v), IDX0)
    except Exception: pass

# ---------------------------------------------------------------- run-time recording
REC = dict(samples=[], events={})
STATE = dict(phase="settle", prevP=None, vmax={}, nan=False, inv_max=0, track_err_mm=0.0, tilt_deg=0.0)
def between_mask(Pn, Hm, q, half_x=0.007, pad_z=PAD_Z, extra=0.0):
    loc = (np.linalg.inv(Hm) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]
    yl, yr = q[0] - QOFF + extra, q[1] - QOFF + extra
    return (np.abs(loc[:, 0]) <= half_x) & (loc[:, 1] <= yl) & (loc[:, 1] >= -yr) & (loc[:, 2] >= pad_z[0]) & (loc[:, 2] <= pad_z[1] + extra)
GRASP = {}
def step(n=1, fn=None):
    for _ in range(n):
        if fn is not None: fn()
        if a.kin_hand:
            KH["q"] += float(np.clip(KH["tgt"] - KH["q"], -0.085*DT, 0.085*DT)); kh_place(CAR["T"], KH["q"])
        elif a.drive == "root":       # hand root pose + velocity re-imposed before EVERY physics step (kinematic-like hand)
            T = CAR["T"]; d = np.r_[T[:3, 3], quat_xyzw(T[:3, :3])].astype(np.float32).reshape(1, 7); v = np.zeros((1, 6), np.float32)
            if "prev" in CAR: v[0, :3] = (T[:3, 3] - CAR["prev"])/DT
            CAR["prev"] = T[:3, 3].copy()
            art.set_root_transforms(tt(d), IDX0); art.set_root_velocities(tt(v), IDX0)
        if KINP and "KPV" in globals(): kinpads_update()
        world.step(render=False)
        k = NSTEP[0]
        Hm = hand_T()
        err = float(np.linalg.norm(Hm[:3, 3] - CAR["T"][:3, 3]))*1000
        tilt = math.degrees(math.acos(max(-1.0, min(1.0, float(Hm[:3, 2] @ CAR["T"][:3, 2])))))
        if STATE["phase"] in ("close", "wait", "lift", "hold"):     # (lift: includes the 1-step lag v*dt = 0.21 mm at 0.05 m/s)
            STATE["track_err_mm"] = max(STATE["track_err_mm"], err); STATE["tilt_deg"] = max(STATE["tilt_deg"], tilt)
        if defv is not None:
            Pn = wrap_pts()
            if not np.isfinite(Pn).all(): STATE["nan"] = True
            if STATE["prevP"] is not None:
                v = np.linalg.norm(Pn - STATE["prevP"], axis=1)/DT; ph = STATE["phase"]
                near = (np.linalg.norm(Pn - GRASP["c"], axis=1) < 0.04) if "c" in GRASP else np.zeros(len(Pn), bool)
                d = STATE["vmax"].setdefault(ph, dict(all=0.0, near=0.0, p99_max=0.0, n_gt_0p2_max=0))
                iv = int(np.nanargmax(v))
                if v[iv] > d["all"]: d["all"] = float(v[iv]); d["argmax_v"] = iv; d["argmax_type"] = vtype(iv); d["argmax_z_mm"] = round(float(Pn[iv, 2] - BOX_FLOOR_Z)*1000, 1)
                d["near"] = max(d["near"], float(np.nanmax(v[near])) if near.any() else 0.0)
                d["p99_max"] = max(d["p99_max"], float(np.percentile(v, 99))); d["n_gt_0p2_max"] = max(d["n_gt_0p2_max"], int((v > 0.2).sum()))
            STATE["prevP"] = Pn
        if k % a.sample_every == 0:
            q = qpos(); s = dict(k=k, t=round(k*DT, 4), phase=STATE["phase"], hand=Hm[:3, 3].round(5).tolist(), car=CAR["T"][:3, 3].round(5).tolist(), q1=round(q[0]*1000, 3), q2=round(q[1]*1000, 3),
                                    err_mm=round(err, 3), tilt_deg=round(tilt, 3))
            if defv is not None:
                vol = tet_vol(Pn); ninv = int((vol <= 0).sum()); STATE["inv_max"] = max(STATE["inv_max"], ninv); s["inv"] = ninv
                if "S_wide" in GRASP and len(GRASP["S_wide"]): s["S_wide_dz_mm"] = round(float((Pn[GRASP["S_wide"], 2] - GRASP["P_close"][GRASP["S_wide"], 2]).mean())*1000, 2)
                s["n_between"] = int(between_mask(Pn, Hm, q).sum())
            if platev is not None: s["plate"] = body_T(platev)[:3, 3].round(5).tolist()
            REC["samples"].append(s)
        if CAMS and k % 8 == 0:
            if VISM is not None: VISM.GetPointsAttr().Set(Vt.Vec3fArray.FromNumpy(Pn.astype(np.float32)))
            world.render(); ims = [np.asarray(c.get_data()) for c in CAMS]
            if all(i.size for i in ims): RAW.append_data(np.hstack([i[:, :, :3] for i in ims]))

def snapshot(tag):
    Hm = hand_T(); q = qpos(); e = dict(k=NSTEP[0], t=round(NSTEP[0]*DT, 4), q1_mm=round(q[0]*1000, 3), q2_mm=round(q[1]*1000, 3),
                                       pad_gap_mm=round((q[0] + q[1] - 2*QOFF)*1000, 3), hand=Hm[:3, 3].round(5).tolist())
    REC["events"][tag] = e; P("[%6.3f s] %-14s q1 %.3f mm q2 %.3f mm pad gap %.2f mm hand z %.4f" % (e["t"], tag, e["q1_mm"], e["q2_mm"], e["pad_gap_mm"], Hm[2, 3]))
    return Hm, q

# ---------------------------------------------------------------- t=0 checks
set_carrier(Hp)
if defv is not None:
    P0 = wrap_pts(); dmax = float(np.abs(P0 - P_USD0).max())
    dd = np.linalg.norm(P0 - P_USD0, axis=1); nn_ok = float(np.mean([np.argmin(np.linalg.norm(P_USD0 - P0[i], axis=1)) == i for i in range(0, NV, 7)]))
    P("t=0 (after %d physics steps in world.reset): nodal count %d (USD %d), |nodal - USD points| max %.2e m median %.2e m, nearest-USD-point index matches for %.1f%% (sampled)"
      % (NSTEP[0], len(P0), NV, dd.max(), np.median(dd), nn_ok*100), "mean diff vector (mm)", ((P0 - P_USD0).mean(0)*1000).round(3).tolist())
    REC["t0_check"] = dict(n_nodal=len(P0), n_usd=NV, max_diff=float(dd.max()), median_diff=float(np.median(dd)), nn_match=nn_ok, steps=NSTEP[0])
    assert len(P0) == NV and dd.max() < 0.005 and nn_ok > 0.95, "nodal order/positions do not match the USD TetMesh points"
    vol0 = tet_vol(P0); P("t=0 tets: %d inverted (<=0), min vol ratio %.3f" % ((vol0 <= 0).sum(), (vol0/VOL_REST).min()))
if mugv is not None: MUG0 = body_T(mugv)[:3, 3].copy()

# ---------------------------------------------------------------- phase 0: settle + free-air finger test
nset = int(round(a.settle_s/DT)); n3 = nset//3
set_finger(Q_OPEN); step(n3); snapshot("freeair_open")
set_finger(Q_LO); step(n3); snapshot("freeair_closed")
set_finger(Q_OPEN); step(nset - 2*n3); snapshot("freeair_reopen")
SNAP = {}
def snap(tag):
    if defv is not None: SNAP[tag] = wrap_pts().astype(np.float32)
if defv is not None: SNAP["t0"] = P0.astype(np.float32)
snap("settled")
if a.freeair_only:
    fa = REC["events"]; summ = "FREEAIR_ONLY open q=(%.3f,%.3f) closed q=(%.3f,%.3f) target %.3f reopen q=(%.3f,%.3f) mm" % (
        fa["freeair_open"]["q1_mm"], fa["freeair_open"]["q2_mm"], fa["freeair_closed"]["q1_mm"], fa["freeair_closed"]["q2_mm"], Q_LO*1000, fa["freeair_reopen"]["q1_mm"], fa["freeair_reopen"]["q2_mm"])
    P(summ); json.dump(jsonable(dict(args=vars(a), summary_line=summ, events=REC["events"], effective=EFF, samples=REC["samples"])), open(OUT, "w"), indent=1); P("wrote", OUT)
    LOGF.close(); threading.Timer(30.0, lambda: os._exit(0)).start(); app.close(); os._exit(0)
fa = REC["events"]
P("FREEAIR open: q1 %.3f q2 %.3f mm | closed (target %.3f): q1 %.3f q2 %.3f mm | reopen: q1 %.3f q2 %.3f mm"
  % (fa["freeair_open"]["q1_mm"], fa["freeair_open"]["q2_mm"], Q_LO*1000, fa["freeair_closed"]["q1_mm"], fa["freeair_closed"]["q2_mm"], fa["freeair_reopen"]["q1_mm"], fa["freeair_reopen"]["q2_mm"]))
P("hand tracking during settle (hanging in the carrier): err %.3f mm tilt %.3f deg" % (REC["samples"][-1]["err_mm"], REC["samples"][-1]["tilt_deg"]))

# ---------------------------------------------------------------- choose target (after settle)
if a.target == "wrap":
    Pset = wrap_pts(); mugW = mug_points_world(body_T(mugv)) if mugv is not None else np.zeros((0, 3))
    if a.grasp == "pin":
        c = np.array([float(x) for x in a.grasp_xyz.split(",")]); axv = axis_from_flag(a.axis); obst = np.r_[Pset, mugW, wall_top_points()]; gap = 2*(Q_OPEN - QOFF)
        c0, c1 = side_clearance(c, axv, obst, gap); iv = int(np.argmin(np.linalg.norm(Pset - c, axis=1)))
        TGT = dict(v=iv, xyz=c.tolist(), axis_xy=list(axv), axis=a.axis or "x", clear_mm=[round(c0*1000, 1), round(c1*1000, 1)], score_mm=round(min(c0, c1)*1000, 1), type=vtype(iv), how="pin")
    else:
        cands, obst, gap = choose_target(Pset, mugW)
        P("top straddle candidates on the flap free edges (clearance = grasp-point z minus highest obstacle under each open pad):")
        for d in cands[:6]: P("   ", d)
        if a.grasp == "auto" and cands[0]["score_mm"] >= a.straddle_mm:
            TGT = cands[0]; TGT["how"] = "auto: free edge with clearance >= straddle"
        else:
            TGT, obst, gap = ridge_target(Pset, mugW)
            TGT["how"] = ("auto -> ridge: NO free-edge vertex has %.0f mm clearance on both sides (best %.1f mm)" % (a.straddle_mm, cands[0]["score_mm"])) if a.grasp == "auto" else "ridge"
        REC["candidates_top"] = cands[:10]
else:
    TGT = dict(RIGID_TGT); Pset = None
c = np.array(TGT["xyz"], float); axv = np.array(TGT["axis_xy"], float)
straddle = a.straddle_mm/1000.0
tip_z = c[2] - straddle
if a.depth_mode == "clear" and a.target == "wrap":
    tip_z = max(tip_z, c[2] - min(TGT["clear_mm"])/1000.0 + a.margin_mm/1000.0)
TGT["tip_z"] = round(float(tip_z), 5); TGT["straddle_actual_mm"] = round((c[2] - tip_z)*1000, 2)
TGT["press_in_mm"] = [round(max(0.0, (straddle if a.depth_mode == "fixed" else c[2] - tip_z) - cl/1000.0)*1000, 1) for cl in TGT.get("clear_mm", [1e3, 1e3])] if a.target == "wrap" else [0, 0]
if a.target == "wrap": TGT["layer"] = vtype(TGT["v"]); TGT["height_above_box_floor_mm"] = round((c[2] - BOX_FLOOR_Z)*1000, 1)
P("TARGET:", json.dumps(jsonable(TGT)))
TGT["pin_flags"] = "--grasp_xyz %.4f,%.4f,%.4f --axis %.2f" % (c[0], c[1], c[2], math.degrees(math.atan2(axv[1], axv[0])))
P("PIN (reuse this exact grasp in other runs):", TGT["pin_flags"])
GRASP["c"] = c
if CAMS:   # aim both cameras at the grasp point: one looking along the closing axis' normal (pads side by side), one oblique from above
    _pe = np.array([-axv[1], axv[0], 0.0]); _pe = _pe if _pe @ (c - np.array([0.30, 0.0, c[2]])) >= 0 else -_pe
    set_camera_view(eye=tuple((c + _pe*0.30 + np.array([0, 0, 0.06])).tolist()), target=tuple(c.tolist()), camera_prim_path="/World/harness_cam_side")
    set_camera_view(eye=tuple((c + _pe*0.18 + np.r_[axv*0.12, 0.25]).tolist()), target=tuple(c.tolist()), camera_prim_path="/World/harness_cam_ang")
Rg = hand_R(axv)
if a.align_normal and a.target == "wrap":
    _Pn = wrap_pts(); from collections import Counter as _C
    if a.surface_wrap: SURF_TRI = TET[:, :3]
    if "SURF_TRI" not in globals():
        _fc = _C()
        for _t in TET:
            for _f in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)): _fc[tuple(sorted(_t[list(_f)]))] += 1
        SURF_TRI = np.array([k for k, v in _fc.items() if v == 1])
    _A, _B, _Cc = (_Pn[SURF_TRI[:, i]] for i in range(3)); _N = np.cross(_B - _A, _Cc - _A); _cen = (_A + _B + _Cc)/3
    _m = np.linalg.norm(_cen - np.array(c), axis=1) < 0.015
    _Nm = _N[_m]; _ref = np.r_[axv, 0.0]
    _Nm = _Nm*np.sign(_Nm @ _ref)[:, None]; nrm = _Nm.sum(0); nrm /= np.linalg.norm(nrm)       # area-weighted, oriented like the old closing axis
    ex = np.cross(nrm, [0, 0, 1.0]); ex /= np.linalg.norm(ex); ez = np.cross(ex, nrm)
    if ez[2] > 0: ex, ez = -ex, -ez
    Rg = np.c_[ex, nrm, ez]
    P("align_normal: sheet normal %s (tilt from horizontal %.1f deg), hand z (approach) %s" % (nrm.round(3).tolist(), math.degrees(math.asin(abs(nrm[2]))), ez.round(3).tolist()))

# ---------------------------------------------------------------- phase 1: move above target, 2: descend
def interp_move(T0, T1, n):
    Q0 = Gf.Quatd(float(quat_xyzw(T0[:3, :3])[3]), *[float(x) for x in quat_xyzw(T0[:3, :3])[:3]]); Q1 = Gf.Quatd(float(quat_xyzw(T1[:3, :3])[3]), *[float(x) for x in quat_xyzw(T1[:3, :3])[:3]])
    for k in range(1, n + 1):
        u = k/n; u = u*u*(3 - 2*u); T = np.eye(4); T[:3, 3] = (1 - u)*T0[:3, 3] + u*T1[:3, 3]
        Qu = Gf.Slerp(u, Q0, Q1); T[:3, :3] = np.array(Gf.Matrix3d().SetRotate(Qu), float).T
        yield T
def run_traj(gen):
    for T in gen:
        set_carrier(T); step(1)
STATE["phase"] = "move"
Tpre = np.eye(4); Tpre[:3, :3] = Rg; Tpre[:3, 3] = hand_pose_for_tip([c[0], c[1], c[2] + a.pre_mm/1000.0], Rg) if not a.align_normal else hand_pose_for_tip(np.array(c) - Rg[:, 2]*a.pre_mm/1000.0, Rg)
run_traj(interp_move(CAR["T"], Tpre, int(round(0.6/DT))))
step(int(round(0.1/DT)))
STATE["phase"] = "descend"
Tbot = Tpre.copy(); Tbot[:3, 3] = hand_pose_for_tip([c[0], c[1], tip_z], Rg)
if a.align_normal and a.target == "wrap": Tbot[:3, 3] = hand_pose_for_tip(np.array(c) + Rg[:, 2]*a.straddle_mm/1000.0, Rg)
def lin(T0, T1, speed):
    n = max(1, int(math.ceil(np.linalg.norm(T1[:3, 3] - T0[:3, 3])/speed/DT)))
    for k in range(1, n + 1):
        T = T0.copy(); T[:3, 3] = T0[:3, 3] + (T1[:3, 3] - T0[:3, 3])*k/n; yield T
run_traj(lin(Tpre, Tbot, a.approach_speed)); step(int(round(0.1/DT)))
H_pre, q_pre = snapshot("pre_close"); snap("pre_close")
if KINP and KPV is not None:
    _ph = tn(KPV.get_transforms()).reshape(-1, 7)[:, :3]; _err = np.linalg.norm(_ph - STATE["kp_intended"], axis=1)*1000
    P("KINPAD GATE pre_close: physics vs intended error mm %s -> %s" % (_err.round(2).tolist(), "OK" if _err.max() < 2 else "VOID"))
if a.target == "wrap":
    P_pre = wrap_pts(); m_pre = between_mask(P_pre, H_pre, q_pre); m_pre_w = between_mask(P_pre, H_pre, q_pre, half_x=0.015)
    vol_pre = tet_vol(P_pre)
    P("before close: wrap vertices between the pads: %d (|x|<7 mm), %d (|x|<15 mm)" % (m_pre.sum(), m_pre_w.sum()))
    REC["events"]["pre_close"].update(n_between=int(m_pre.sum()), n_between_wide=int(m_pre_w.sum()), inv_tets=int((vol_pre <= 0).sum()))

# ---------------------------------------------------------------- phase 3: close + wait
ATT = None
if a.attach and a.target == "wrap":
    sys.path.insert(0, HERE); import pinch_attach as PA
    cand = PA.select_between_pads(P_pre, H_pre, q=q_pre, half_x=0.015, grasp_point=c, max_n=a.attach_max)
    if len(cand) < 4:   # fall back to the vertices nearest the grasp point
        d = np.linalg.norm(P_pre - np.array(c), axis=1); cand = np.argsort(d)[:8]; cand = cand[d[cand] < 0.02]
    ATT = PA.attach(st, PLATE, HAND, P_pre, H_pre, cand)
    step(2)
    nback = PA.readback_count(st, ATT)
    P("ATTACH: %d wrap vertices -> panda_hand %s; read back %d vertices %s (via pinch_attach.py)" % (len(cand), list(map(int, cand)), nback, "OK" if nback == len(cand) else "!! REWRITTEN"))
    REC["attach"] = dict(n=len(cand), verts=list(map(int, cand)), readback=nback)
    GRASP_ATT = cand
STATE["phase"] = "close"; set_finger(Q_CLOSE); step(int(round(a.close_s/DT))); snapshot("closed"); snap("closed")
STATE["phase"] = "wait"; step(int(round(a.wait_s/DT)))
H_cl, q_cl = snapshot("after_wait")
if KINP:
    _Pw = wrap_pts(); _Hh = hand_T()
    for _k in range(2):
        _M = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(KINP[_k].GetPrim())).T
        _L = (np.linalg.inv(_M) @ np.c_[_Pw, np.ones(len(_Pw))].T).T[:, :3]
        _in = (np.abs(_L[:, 0]) <= a.kinpad_w*5e-4 + 0.002) & (np.abs(_L[:, 1]) <= 0.0025 + 0.003) & (np.abs(_L[:, 2]) <= 0.040)
        P("KINPAD %d world %s | hand-frame %s mm | wrap verts within 3 mm of pad box: %d" % (_k, (_M[:3, 3]*1000).round(1).tolist(), ((np.linalg.inv(_Hh) @ np.r_[_M[:3, 3], 1])[:3]*1000).round(1).tolist(), int(_in.sum())))
    _Lh = (np.linalg.inv(_Hh) @ np.c_[_Pw, np.ones(len(_Pw))].T).T[:, :3]
    _btw = (np.abs(_Lh[:, 0]) <= a.kinpad_w*5e-4) & (np.abs(_Lh[:, 1]) <= (q_cl[0] - QOFF)) & (_Lh[:, 2] >= TIP - 0.08) & (_Lh[:, 2] <= TIP)
    P("KINPAD between faces (hand frame |x|<=w/2, |y|<=face): %d verts" % int(_btw.sum()))
    if KPV is not None:
        _ph = tn(KPV.get_transforms()).reshape(-1, 7)[:, :3]; _err = np.linalg.norm(_ph - STATE["kp_intended"], axis=1)*1000
        P("KINPAD GATE after_wait: physics vs intended error mm %s -> %s" % (_err.round(2).tolist(), "OK" if _err.max() < 2 else "VOID"))
if a.target == "wrap":
    P_cl = wrap_pts(); GRASP["P_close"] = P_cl; snap("after_wait")
    def hloc(Pn, Hm): return (np.linalg.inv(Hm) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]
    for i in np.where(m_pre_w)[0]:
        P("   pre-close between-pad vertex %4d %-12s hand-frame (x,y,z) mm before %s -> after close+wait %s  (|y| inner face before %.1f, after %.1f)"
          % (i, vtype(i), (hloc(P_pre[i:i+1], H_pre)[0]*1000).round(1).tolist(), (hloc(P_cl[i:i+1], H_cl)[0]*1000).round(1).tolist(), (q_pre[0] - QOFF)*1000, (q_cl[0] - QOFF)*1000))
    m_cl = between_mask(P_cl, H_cl, q_cl); m_cl_w = between_mask(P_cl, H_cl, q_cl, half_x=0.015, extra=0.002)
    GRASP["S_pad"] = np.where(m_cl)[0]; GRASP["S_wide"] = np.where(m_cl_w)[0]; GRASP["S_pre"] = np.where(m_pre_w)[0]
    vol = tet_vol(P_cl); ratio = vol/VOL_REST
    near_t = (np.linalg.norm(P_cl[TET].mean(1) - (H_cl[:3, 3] + H_cl[:3, 2]*(TIP - 0.02)), axis=1) < 0.03)
    REC["events"]["after_wait"].update(n_between=int(m_cl.sum()), n_between_wide=int(m_cl_w.sum()), inv_tets=int((vol <= 0).sum()),
                                       near_pad_tets=int(near_t.sum()), near_pad_vol_ratio_min=float(ratio[near_t].min()) if near_t.any() else None,
                                       near_pad_vol_ratio_median=float(np.median(ratio[near_t])) if near_t.any() else None,
                                       all_vol_ratio_min=float(ratio.min()), n_tets_vol_lt_10pct=int((ratio < 0.1).sum()))
    P("after close+wait: between pads %d (|x|<7 mm) / %d (|x|<15 mm, +2 mm); inverted tets %d; tets near pads %d, vol ratio min %.3f median %.3f; tets < 10%% rest vol: %d"
      % (m_cl.sum(), m_cl_w.sum(), (vol <= 0).sum(), near_t.sum(), REC["events"]["after_wait"]["near_pad_vol_ratio_min"] or float("nan"),
         REC["events"]["after_wait"]["near_pad_vol_ratio_median"] or float("nan"), (ratio < 0.1).sum()))
if platev is not None: PL_cl = body_T(platev)[:3, 3].copy()

# ---------------------------------------------------------------- phase 4: lift, 5: hold
STATE["phase"] = "lift"
Ttop = Tbot.copy(); Ttop[:3, 3] = Tbot[:3, 3] + np.array([0, 0, a.lift_mm/1000.0])
gen = lin(Tbot, Ttop, a.lift_speed); nl = max(1, int(math.ceil(a.lift_mm/1000.0/a.lift_speed/DT)))
for k, T in enumerate(gen):
    set_carrier(T); step(1)
    if k == nl//2: snapshot("mid_lift")
H_lift, q_lift = snapshot("end_lift"); snap("end_lift")
if a.target == "wrap": P_lift = wrap_pts()
if platev is not None: PL_lift = body_T(platev)[:3, 3].copy()
STATE["phase"] = "hold"; step(int(round(a.hold_s/DT)))
H_end, q_end = snapshot("end_hold")
if ATT is not None:
    P_att_end = wrap_pts()
    P("ATTACH follow: attached vertices rose %.1f mm (hand %.1f mm)" % ((P_att_end[GRASP_ATT, 2] - P_pre[GRASP_ATT, 2]).mean()*1000, (H_end[2, 3] - H_pre[2, 3])*1000))
if a.release and ATT is not None:
    STATE["phase"] = "release"; PA.release(st, ATT); set_finger(Q_OPEN); step(int(round(1.5/DT))); snapshot("released")

# ---------------------------------------------------------------- metrics
hand_rise = float(H_end[2, 3] - H_cl[2, 3]); hand_rise_lift = float(H_lift[2, 3] - H_cl[2, 3])
R = dict(target=a.target, isaacsim=ISAAC_VER, omni_physx=PHYSX_VER, hand_rise_mm=round(hand_rise*1000, 2), physics_steps=NSTEP[0], sim_time_s=round(NSTEP[0]*DT, 3),
         hand_track_err_max_mm=round(STATE["track_err_mm"], 3), hand_tilt_max_deg=round(STATE["tilt_deg"], 3),
         q_after_close_mm=[REC["events"]["after_wait"]["q1_mm"], REC["events"]["after_wait"]["q2_mm"]],
         q_mid_lift_mm=[REC["events"]["mid_lift"]["q1_mm"], REC["events"]["mid_lift"]["q2_mm"]],
         q_end_hold_mm=[REC["events"]["end_hold"]["q1_mm"], REC["events"]["end_hold"]["q2_mm"]],
         pad_gap_after_close_mm=REC["events"]["after_wait"]["pad_gap_mm"], pad_gap_end_hold_mm=REC["events"]["end_hold"]["pad_gap_mm"],
         freeair={k: REC["events"][k] for k in ("freeair_open", "freeair_closed", "freeair_reopen")})
def fr(S, Pa, Pb, rise):
    if len(S) == 0 or abs(rise) < 1e-6: return None
    return round(float((Pb[S, 2] - Pa[S, 2]).mean()/rise), 4)
if a.target == "wrap":
    P_end = wrap_pts(); snap("end_hold")
    if a.npz: np.savez_compressed(os.path.splitext(OUT)[0] + ".npz", tets=TET, **SNAP); P("snapshots ->", os.path.splitext(OUT)[0] + ".npz", list(SNAP))
    R.update(follow_pad=fr(GRASP["S_pad"], P_cl, P_end, hand_rise), follow_wide=fr(GRASP["S_wide"], P_cl, P_end, hand_rise), follow_pre=fr(GRASP["S_pre"], P_cl, P_end, hand_rise),
             follow_wide_end_lift=fr(GRASP["S_wide"], P_cl, P_lift, hand_rise_lift),
             n_S_pad=len(GRASP["S_pad"]), n_S_wide=len(GRASP["S_wide"]), n_S_pre=len(GRASP["S_pre"]),
             max_vertex_rise_mm=round(float((P_end[:, 2] - P_cl[:, 2]).max())*1000, 2),
             n_between_pre=REC["events"]["pre_close"]["n_between"], n_between_pre_wide=REC["events"]["pre_close"]["n_between_wide"],
             n_between_close=REC["events"]["after_wait"]["n_between"], n_between_close_wide=REC["events"]["after_wait"]["n_between_wide"],
             n_between_end_hold=int(between_mask(P_end, H_end, q_end).sum()), n_between_end_hold_wide=int(between_mask(P_end, H_end, q_end, half_x=0.015, extra=0.002).sum()),
             inv_tets_pre=REC["events"]["pre_close"]["inv_tets"], inv_tets_after_close=REC["events"]["after_wait"]["inv_tets"], inv_tets_max_sampled=STATE["inv_max"],
             near_pad_vol_ratio_min=REC["events"]["after_wait"]["near_pad_vol_ratio_min"], near_pad_vol_ratio_median=REC["events"]["after_wait"]["near_pad_vol_ratio_median"],
             nan=bool(STATE["nan"] or not np.isfinite(P_end).all()),
             vmax_mps={k: {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in d.items()} for k, d in STATE["vmax"].items()},
             sheet_disp_settle_to_end_median_mm=round(float(np.median(np.linalg.norm(P_end - Pset, axis=1)))*1000, 2),
             sheet_frac_moved_gt15mm=round(float((np.linalg.norm(P_end - Pset, axis=1) > 0.015).mean()), 4),
             sheet_far_disp_median_mm=round(float(np.median(np.linalg.norm((P_end - Pset)[np.linalg.norm(Pset - c, axis=1) > 0.08], axis=1)))*1000, 2),
             mug_disp_total_mm=round(float(np.linalg.norm(body_T(mugv)[:3, 3] - MUG0))*1000, 2) if mugv is not None else None)
    summ = ("SUMMARY target=wrap follow_pad=%s follow_wide=%s follow_pre=%s (n %d/%d/%d) hand_rise=%.1fmm max_vertex_rise=%.1fmm | between pre=%d/%d close=%d/%d end=%d/%d | "
            "q_close=(%.2f,%.2f) q_midlift=(%.2f,%.2f) gap_close=%.2fmm | inv_tets close=%d max=%d volratio_min=%s | nan=%s | vmax close=%.3f wait=%.3f lift=%.3f m/s (near %.3f/%.3f/%.3f) | "
            "sheet_far_med=%.1fmm frac>15mm=%.3f mug=%.1fmm | track_err=%.2fmm tilt=%.2fdeg | vmax settle(no contact)=%.3f m/s"
            % (R["follow_pad"], R["follow_wide"], R["follow_pre"], R["n_S_pad"], R["n_S_wide"], R["n_S_pre"], hand_rise*1000, R["max_vertex_rise_mm"],
               R["n_between_pre"], R["n_between_pre_wide"], R["n_between_close"], R["n_between_close_wide"], R["n_between_end_hold"], R["n_between_end_hold_wide"],
               *R["q_after_close_mm"], *R["q_mid_lift_mm"], R["pad_gap_after_close_mm"], R["inv_tets_after_close"], R["inv_tets_max_sampled"],
               None if R["near_pad_vol_ratio_min"] is None else round(R["near_pad_vol_ratio_min"], 3), R["nan"],
               *[STATE["vmax"].get(p, {}).get("all", float("nan")) for p in ("close", "wait", "lift")], *[STATE["vmax"].get(p, {}).get("near", float("nan")) for p in ("close", "wait", "lift")],
               R["sheet_far_disp_median_mm"], R["sheet_frac_moved_gt15mm"], R["mug_disp_total_mm"], R["hand_track_err_max_mm"], R["hand_tilt_max_deg"],
               STATE["vmax"].get("settle", {}).get("all", float("nan"))))
else:
    PL_end = body_T(platev)[:3, 3]
    R.update(follow_plate=round(float((PL_end[2] - PL_cl[2])/hand_rise), 4) if abs(hand_rise) > 1e-6 else None,
             follow_plate_end_lift=round(float((PL_lift[2] - PL_cl[2])/hand_rise_lift), 4), plate_slip_mm=round(float((hand_rise - (PL_end[2] - PL_cl[2]))*1000), 2))
    summ = ("SUMMARY target=rigid follow_plate=%s (end lift %s) hand_rise=%.1fmm slip=%.2fmm | q_close=(%.2f,%.2f) q_midlift=(%.2f,%.2f) q_end=(%.2f,%.2f) gap_close=%.2fmm | track_err=%.2fmm tilt=%.2fdeg"
            % (R["follow_plate"], R["follow_plate_end_lift"], hand_rise*1000, R["plate_slip_mm"], *R["q_after_close_mm"], *R["q_mid_lift_mm"], *R["q_end_hold_mm"],
               R["pad_gap_after_close_mm"], R["hand_track_err_max_mm"], R["hand_tilt_max_deg"]))
P(summ)
fa = R["freeair"]
P("FREEAIR_SUMMARY open q=(%.3f,%.3f) closed q=(%.3f,%.3f) target %.3f reopen q=(%.3f,%.3f) mm"
  % (fa["freeair_open"]["q1_mm"], fa["freeair_open"]["q2_mm"], fa["freeair_closed"]["q1_mm"], fa["freeair_closed"]["q2_mm"], Q_LO*1000, fa["freeair_reopen"]["q1_mm"], fa["freeair_reopen"]["q2_mm"]))
json.dump(jsonable(dict(args=vars(a), summary_line=summ, result=R, target=TGT, effective=EFF, events=REC["events"], candidates_top=REC.get("candidates_top"),
                        t0_check=REC.get("t0_check"), samples=REC["samples"])), open(OUT, "w"), indent=1)
P("wrote", OUT)
if RAW is not None: RAW.close(); P("video", a.video)
LOGF.close()
threading.Timer(30.0, lambda: os._exit(0)).start()
app.close()
os._exit(0)
