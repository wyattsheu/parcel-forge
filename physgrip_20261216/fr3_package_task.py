"""fr3_package_task.py (scenario C: grip the bubble wrap that wraps the mug, lift the WHOLE package (mug + wrap) by contact/friction only) — pure-physics grasp of a bubble-wrap sheet with the real right FR3 arm (Isaac Sim 6.0.1).

Scene: the dual-FR3 USD (dualarm_fr3_carton_wrap.usd). The in-box volwrap is deactivated (it is inside the closed
carton and not part of this task); the carton is made kinematic (support only, crease joints off). A loose bubble-wrap
sheet (PhysX SURFACE deformable, same areal density as volwrap: 0.1 kg/m2) lies on the closed carton with one edge
overhanging. The right FR3 (joint position drives, damped-least-squares IK on the articulation Jacobian) approaches
the overhang from the side with a vertical closing axis, pinches it with the real hook fingers (finger joint drive
target only), lifts it clear, moves it, holds and releases.
NO attachments, joints, kinematic hand, teleporting or point editing of the sheet: the grip is contact + friction only.

Usage:  python6.sh fr3_sheet_task.py --out runs/r1.json [--video r1.mp4] [--seed 1]
"""
import argparse, json, math, os, sys, time, numpy as np
ap = argparse.ArgumentParser()
ap.add_argument("--usd", default="/isaac-sim/test_scripts/wyattsheu/bobble_warp/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd")
ap.add_argument("--hz", type=int, default=240)
# sheet (bubble wrap, homogenised thin shell)
ap.add_argument("--n", type=int, default=36, help="grid nodes per side"); ap.add_argument("--grid_mm", type=float, default=7.0)
ap.add_argument("--overhang", type=float, default=0.060, help="how far the sheet edge sticks out past the carton (m)")
ap.add_argument("--young", type=float, default=5e6); ap.add_argument("--poisson", type=float, default=0.45)
ap.add_argument("--bend", type=float, default=12000.0, help="omniphysics:surfaceBendStiffness override (Pa); 12 kPa = sandwich D ~8e-5 N m at 4 mm"); ap.add_argument("--thick", type=float, default=0.004)
ap.add_argument("--density", type=float, default=25.0, help="kg/m3; x 4 mm = 0.1 kg/m2 (volwrap)"); ap.add_argument("--fric", type=float, default=0.8)
ap.add_argument("--ro", type=float, default=0.002, help="restOffset = half thickness"); ap.add_argument("--co", type=float, default=0.006)
ap.add_argument("--maxvel", type=float, default=-1.0, help="maxLinearVelocity; <0 = contactOffset*hz (NVIDIA SurfaceDeformableDemo rule)")
ap.add_argument("--iters", type=int, default=64); ap.add_argument("--selfcol", type=int, default=1); ap.add_argument("--selfcol_filt", type=float, default=0.006)
ap.add_argument("--lin_damp", type=float, default=0.6)
# task
ap.add_argument("--bite", type=float, default=0.030, help="fingertip goes this far in from the sheet edge (m)")
ap.add_argument("--close_q_mm", type=float, default=6.6, help="finger joint target per side when closed (mm); lower limit 5.84")
ap.add_argument("--lift", type=float, default=0.30); ap.add_argument("--move", type=float, default=0.25)
ap.add_argument("--hold", type=float, default=2.0); ap.add_argument("--speed", type=float, default=0.10)
ap.add_argument("--seed", type=int, default=0, help="0 = nominal placement; >0 = random sheet offset +-5 mm and yaw +-3 deg")
ap.add_argument("--arm_kp", type=float, default=20000.0, help="override arm joint stiffness (per rad); <0 = keep USD")
ap.add_argument("--ik_test", type=int, default=0); ap.add_argument("--settle_only", type=int, default=0); ap.add_argument("--tip_margin", type=float, default=0.020); ap.add_argument("--align", type=int, default=1); ap.add_argument("--flip", type=int, default=1, help="1 = grasp frame rotated 180 deg about the approach axis (equivalent for a parallel gripper; avoids the joint-7 limit)")
ap.add_argument("--out_dir", default="y", choices=["y", "x", "-x"], help="carton side the sheet overhangs: y (+y face), x (+x face) or -x (-x face, robot side)")
ap.add_argument("--along_sign", type=float, default=1.0, help="--along: +1 fingers point +TAN, -1 fingers point -TAN")
ap.add_argument("--along", type=int, default=0, help="1 = pads parallel to the sheet edge: approach along the edge (-x) from beyond the sheet corner, pads cover ~80 mm of edge strip")
ap.add_argument("--edge_in", type=float, default=0.012, help="--along: closing-plane distance in from the sheet edge (m)")
ap.add_argument("--pitch", type=float, default=90.0, help="degrees to pitch the hand about the edge-tangent axis during the lift (90 = fingertips end pointing down, the sheet hangs from the fingertips along the pads)")
ap.add_argument("--peel", type=int, default=1, help="1 = after closing, lift along an arc up and inward over the carton (peel the sheet off the lid instead of dragging it over the edge)")
ap.add_argument("--board_mu", type=float, default=-1.0, help=">0: a thin static board (2 mm) on the carton top under the sheet with this friction (average combine)")
ap.add_argument("--export_usd", default="", help="save the edited scene (lids closed, kinematic carton, bubble sheet) as a flattened USD and exit")
ap.add_argument("--finger_mu", type=float, default=-1.0, help="diagnostic: override the finger contact material friction (/World/ContactPhysics/Material)")
ap.add_argument("--fold_memory", type=int, default=1); ap.add_argument("--depth", type=float, default=0.030); ap.add_argument("--pkg_lift", type=float, default=0.15); ap.add_argument("--pkg_hold", type=float, default=3.0); ap.add_argument("--keep_box", type=int, default=0); ap.add_argument("--on_carton", type=int, default=1); ap.add_argument("--edge_gap", type=float, default=0.012); ap.add_argument("--pkg_yaw", type=float, default=-90.0, help="rotate the packed package about z before placing it (deg); -90 turns the cup opening toward +y (the arm side used in scenario A)"); ap.add_argument("--grip_side", default="top", choices=["top", "side"]); ap.add_argument("--cand", type=int, default=0); ap.add_argument("--body_max", type=int, default=6); ap.add_argument("--diag_mug_off_at_grasp", type=int, default=0); ap.add_argument("--flip_c", type=int, default=0); ap.add_argument("--settle_dump", type=int, default=0); ap.add_argument("--sweep_file", default=""); ap.add_argument("--sweep_idx", type=int, default=0); ap.add_argument("--pull", type=int, default=0); ap.add_argument("--pull_back", type=float, default=0.05); ap.add_argument("--pull_up", type=float, default=0.10); ap.add_argument("--fold_h", type=float, default=0.07); ap.add_argument("--swing_deg", type=float, default=45.0); ap.add_argument("--swing_s", type=float, default=4.0); ap.add_argument("--gather", type=int, default=1); ap.add_argument("--gather_dz", type=float, default=0.001); ap.add_argument("--close_s", type=float, default=1.5); ap.add_argument("--lid_deg", type=float, default=162.0); ap.add_argument("--settle", type=float, default=2.5)
ap.add_argument("--straddle", type=float, default=0.030); ap.add_argument("--wall_margin", type=float, default=0.0); ap.add_argument("--max_tip_z", type=float, default=1.22); ap.add_argument("--out_y", type=float, default=0.42)
ap.add_argument("--pkg_upright", type=int, default=1, help="1 = rigidly rotate the whole wrapped package (wrap + mug) so the cup opening points up, then let it settle under gravity")
ap.add_argument("--handle_yaw", type=float, default=-90.0, help="upright: world yaw (deg) the handle points to; the gripped rim wall is on the opposite side")
ap.add_argument("--drop", type=float, default=0.004, help="upright: gap between the lowest package point and the carton top at placement (m)")
ap.add_argument("--prep_out", default="", help="PREPARATION stage: lock the mug rotation (and x/y position) while the upright package is set down and settles, save the settled wrap + mug state to this npz and exit")
ap.add_argument("--prep_in", default="", help="TEST stage: start from a --prep_out state (wrap nodal positions as the initial points, the unchanged rest shape, mug pose); the mug is a free dynamic body (no locks)")
ap.add_argument("--refine", type=int, default=1, help="diagnostic: bilinear refinement of the shipped 36x36 wrap grid (13.9 mm spacing -> 13.9/k mm). Measured (pk6_r2, pk7_r4): refining to 7 and 3.5 mm did NOT stop the fingers passing the wrap, so default stays 1 (= the delivered wrap)")
ap.add_argument("--ctrl_nowrap", type=int, default=0, help="CONTROL: send the wrap far away so the gripper meets the bare mug (contact-sensor positive control)")
ap.add_argument("--insert_speed", type=float, default=0.02); ap.add_argument("--fing_thr", type=float, default=0.05, help="max finger/hand-mug PhysX contact force (N) allowed")
ap.add_argument("--video", default=""); ap.add_argument("--out", required=True)
a = ap.parse_args()
OUTP = os.path.abspath(a.out); os.makedirs(os.path.dirname(OUTP), exist_ok=True)
LOG = open(os.path.splitext(OUTP)[0] + ".txt", "w")
def P(*m):
    s = " ".join(str(x) for x in m); print("[T] " + s, flush=True); LOG.write(s + "\n"); LOG.flush()
P("argv:", " ".join(sys.argv))
from isaacsim import SimulationApp
app = SimulationApp({"headless": True, "width": 1280, "height": 720})
import carb, omni.usd, torch
from pxr import Usd, UsdGeom, UsdPhysics, UsdShade, PhysxSchema, Gf, Sdf, Vt
omni.usd.get_context().open_stage(a.usd)
for _ in range(10): app.update()
st = omni.usd.get_context().get_stage()
DT = 1.0/a.hz
RA = "/World/FrankaDualARM_with_WorkTable/RightARM"; B = RA + "/Geometry/base"; HAND = B + "/panda_hand"
LF, RF = B + "/panda_leftfinger", B + "/panda_rightfinger"
TIP = 0.1574; FACE0 = 0.0344; QOFF = 0.040 - FACE0       # fingertip along hand +z; inner pad face |y| = q - QOFF
TABLE_Z = 0.8335
# ---------------------------------------------------------------- scene edits (flap opening: mug in the carton, lids open)
for p in ("/World/sheet_vis",): st.GetPrimAtPath(p).SetActive(False)      # mug stays in the carton (flap-opening task)
for nm in ("fxp", "fxn", "fyp", "fyn"): st.GetPrimAtPath("/World/Box/crease_" + nm).SetActive(False)
for p in ("/World/Box/base", "/World/Box/fxp", "/World/Box/fxn", "/World/Box/fyp", "/World/Box/fyn"):
    UsdPhysics.RigidBodyAPI(st.GetPrimAtPath(p)).CreateKinematicEnabledAttr(True)
def _M44(pr): return np.array(UsdGeom.XformCache().GetLocalToWorldTransform(pr), float).T
def _gfm(M): return Gf.Matrix4d(*[float(x) for x in np.asarray(M).T.ravel()])
def _rot(ax, ang):
    ax = np.asarray(ax, float)/np.linalg.norm(ax); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    return np.eye(3) + math.sin(ang)*K + (1 - math.cos(ang))*K @ K
_info = json.load(open(os.path.join(os.path.dirname(a.usd), "scene_info.json")))
def _set_lid(pr, T, W0):
    par = _M44(pr.GetParent()); xf = UsdGeom.Xformable(pr); xf.ClearXformOpOrder(); xf.AddTransformOp().Set(_gfm(np.linalg.inv(par) @ (T @ W0)))
def _hinge_T(L_, ang):
    T = np.eye(4); R3 = _rot(L_["ax"], ang); h = np.array(L_["h"]); T[:3, :3] = R3; T[:3, 3] = h - R3 @ h; return T
if a.on_carton: a.keep_box = 1; a.lid_deg = 0.0             # package on the CLOSED carton (lids closed, kinematic support)
for L_ in _info["lids"]:
    pr = st.GetPrimAtPath("/World/Box/" + L_["nm"]); W0 = _M44(pr); best = None
    for sg in (1, -1):                       # opening direction = the one that swings the lid UP at +90 deg
        _set_lid(pr, _hinge_T(L_, sg*math.radians(90.0)), W0)
        zc = float(UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(pr).ComputeAlignedRange().GetMax()[2])
        if best is None or zc > best[0]: best = (zc, sg)
    sg = best[1]; _set_lid(pr, _hinge_T(L_, sg*math.radians(a.lid_deg - L_["deg"])), W0)
    _rr = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(pr).ComputeAlignedRange()
    print("[T] opened lid %s from %.0f to %.0f deg: bbox z %.3f..%.3f" % (L_["nm"], L_["deg"], a.lid_deg, _rr.GetMin()[2], _rr.GetMax()[2]), flush=True)
bc = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"])
_rb = bc.ComputeWorldBound(st.GetPrimAtPath("/World/Box/base")).ComputeAlignedRange()
if not a.keep_box:
    st.GetPrimAtPath("/World/Box").SetActive(False); print("[T] carton removed: the wrapped package rests on the work table", flush=True)
BOX_MIN, BOX_MAX = np.array(_rb.GetMin()), np.array(_rb.GetMax()); BOX_TOP = float(BOX_MAX[2])           # carton walls (lids open)
P("carton walls bbox", BOX_MIN.round(4).tolist(), BOX_MAX.round(4).tolist())
if a.board_mu > 0:
    _bd = UsdGeom.Cube.Define(st, "/World/sheet_board"); _bd.CreateSizeAttr(1.0); _bx = UsdGeom.Xformable(_bd)
    _bx.AddTranslateOp().Set(Gf.Vec3d(float(0.5*(BOX_MIN[0] + BOX_MAX[0])), float(0.5*(BOX_MIN[1] + BOX_MAX[1])), BOX_TOP + 0.001))
    _bx.AddScaleOp().Set(Gf.Vec3f(float(BOX_MAX[0] - BOX_MIN[0]), float(BOX_MAX[1] - BOX_MIN[1]), 0.002)); UsdPhysics.CollisionAPI.Apply(_bd.GetPrim())
    _bm = UsdShade.Material.Define(st, "/World/sheet_board_mat"); _bmp = UsdPhysics.MaterialAPI.Apply(_bm.GetPrim()); _bmp.CreateStaticFrictionAttr(a.board_mu); _bmp.CreateDynamicFrictionAttr(a.board_mu)
    PhysxSchema.PhysxMaterialAPI.Apply(_bm.GetPrim()).CreateFrictionCombineModeAttr("average")
    UsdShade.MaterialBindingAPI.Apply(_bd.GetPrim()).Bind(_bm, UsdShade.Tokens.weakerThanDescendants, "physics")
    BOX_TOP += 0.002; P("board on carton top: friction %.2f (average); support top %.4f" % (a.board_mu, BOX_TOP))
if a.finger_mu >= 0:
    _cm = st.GetPrimAtPath("/World/ContactPhysics/Material"); _cm.GetAttribute("physics:staticFriction").Set(float(a.finger_mu)); _cm.GetAttribute("physics:dynamicFriction").Set(float(a.finger_mu))
    P("DIAGNOSTIC finger friction override:", a.finger_mu)
# ---------------------------------------------------------------- the environment's own wrap, converted to a surface deformable at the same path
G = 36; SH = "/World/plate"
_old = st.GetPrimAtPath(SH)
if _old.GetTypeName() == "Mesh":                    # already converted (scene_dir from convert_volwrap_to_surface.py): use it as shipped
    PTS0 = np.array(UsdGeom.Mesh(_old).GetPointsAttr().Get(), float)[:G*G].copy(); P("using the shipped surface wrap at /World/plate (no conversion)")
else:
    _Pall = np.array(UsdGeom.TetMesh(_old).GetPointsAttr().Get(), float); PTS0 = _Pall[:G*G].copy()   # 36x36 cloth layer (build_log: 布面 1296)
    st.RemovePrim(SH)
G0 = G
if a.refine > 1:                                     # bilinear refinement of the structured grid (same surface, same material, finer vertex sampling)
    k_ = a.refine; G = (G0 - 1)*k_ + 1; Pg = PTS0.reshape(G0, G0, 3); Pn_ = np.zeros((G, G, 3))
    for jj in range(G):
        for ii in range(G):
            j0, i0 = min(jj//k_, G0 - 2), min(ii//k_, G0 - 2); v, u = jj/k_ - j0, ii/k_ - i0
            Pn_[jj, ii] = (1 - u)*(1 - v)*Pg[j0, i0] + u*(1 - v)*Pg[j0, i0 + 1] + (1 - u)*v*Pg[j0 + 1, i0] + u*v*Pg[j0 + 1, i0 + 1]
    PTS0 = Pn_.reshape(-1, 3)
TRI = []
for j in range(G - 1):
    for i in range(G - 1):
        v0, v1, v2, v3 = j*G + i, j*G + i + 1, (j + 1)*G + i, (j + 1)*G + i + 1
        TRI += [(v0, v1, v3), (v0, v3, v2)]
TRI = np.array(TRI, int); a.n = G
EDGES = np.unique(np.sort(np.r_[TRI[:, [0, 1]], TRI[:, [1, 2]], TRI[:, [0, 2]]], axis=1), axis=0)
REST_LEN = np.linalg.norm(PTS0[EDGES[:, 0]] - PTS0[EDGES[:, 1]], axis=1)
h_ = float(np.median(REST_LEN[REST_LEN < np.percentile(REST_LEN, 60)]))       # grid spacing (axis-aligned edges)
FLAT = np.array([[i*h_, j*h_, 0.0] for j in range(G) for i in range(G)])
mm = UsdGeom.Mesh.Define(st, SH); sp = mm.GetPrim()
v3 = lambda X: Vt.Vec3fArray([Gf.Vec3f(*map(float, q)) for q in X])
mm.GetPointsAttr().Set(v3(PTS0)); mm.GetFaceVertexCountsAttr().Set(Vt.IntArray([3]*len(TRI))); mm.GetFaceVertexIndicesAttr().Set(Vt.IntArray([int(i) for i in TRI.ravel()]))
for api in ("OmniPhysicsDeformableBodyAPI", "OmniPhysicsSurfaceDeformableSimAPI", "PhysicsCollisionAPI", "MaterialBindingAPI", "PhysxSurfaceDeformableBodyAPI", "PhysxCollisionAPI"): sp.ApplyAPI(api)
sp.ApplyAPI("OmniPhysicsDeformablePoseAPI", "filter")
sp.CreateAttribute("omniphysics:restShapePoints", Sdf.ValueTypeNames.Point3fArray).Set(v3(PTS0))
sp.CreateAttribute("omniphysics:restTriVtxIndices", Sdf.ValueTypeNames.Int3Array).Set(Vt.Vec3iArray([Gf.Vec3i(*map(int, t)) for t in TRI]))
sp.CreateAttribute("omniphysics:restBendAnglesDefault", Sdf.ValueTypeNames.Token).Set("restShapeDefault" if a.fold_memory else "flatDefault")   # keep the packed (folded) shape so the empty wrap supports itself
sp.CreateAttribute("deformablePose:filter:omniphysics:points", Sdf.ValueTypeNames.Point3fArray).Set(v3(FLAT))   # self-collision filter pose = flat sheet
sp.CreateAttribute("deformablePose:filter:omniphysics:purposes", Sdf.ValueTypeNames.TokenArray).Set(Vt.TokenArray(["selfCollisionFilterPose"]))
MAXVEL = a.maxvel if a.maxvel > 0 else a.co*a.hz
for k_, ty, v_ in (("physxCollision:contactOffset", Sdf.ValueTypeNames.Float, a.co), ("physxCollision:restOffset", Sdf.ValueTypeNames.Float, a.ro),
                   ("physxDeformableBody:selfCollision", Sdf.ValueTypeNames.Bool, bool(a.selfcol)), ("physxDeformableBody:selfCollisionFilterDistance", Sdf.ValueTypeNames.Float, a.selfcol_filt),
                   ("physxDeformableBody:solverPositionIterationCount", Sdf.ValueTypeNames.UInt, a.iters), ("physxDeformableBody:linearDamping", Sdf.ValueTypeNames.Float, a.lin_damp),
                   ("physxDeformableBody:maxDepenetrationVelocity", Sdf.ValueTypeNames.Float, 0.5), ("physxDeformableBody:maxLinearVelocity", Sdf.ValueTypeNames.Float, MAXVEL),
                   ("physxDeformableBody:collisionIterationMultiplier", Sdf.ValueTypeNames.UInt, 2), ("physxDeformableBody:collisionPairUpdateFrequency", Sdf.ValueTypeNames.UInt, 2)):
    sp.CreateAttribute(k_, ty).Set(v_)
m = UsdShade.Material.Define(st, "/World/plate_surface_mat").GetPrim()
for api in ("OmniPhysicsBaseMaterialAPI", "OmniPhysicsDeformableMaterialAPI", "OmniPhysicsSurfaceDeformableMaterialAPI", "PhysxSurfaceDeformableMaterialAPI"): m.ApplyAPI(api)
for k_, v_ in (("omniphysics:youngsModulus", a.young), ("omniphysics:poissonsRatio", a.poisson), ("omniphysics:density", a.density),
               ("omniphysics:dynamicFriction", a.fric), ("omniphysics:staticFriction", a.fric), ("omniphysics:surfaceThickness", a.thick),
               ("omniphysics:surfaceBendStiffness", a.bend), ("physxDeformableMaterial:bendDamping", 0.85), ("physxDeformableMaterial:elasticityDamping", 0.85)):
    m.CreateAttribute(k_, Sdf.ValueTypeNames.Float).Set(float(v_))
UsdShade.MaterialBindingAPI.Apply(sp).Bind(UsdShade.Material(m), UsdShade.Tokens.weakerThanDescendants, "physics")
UsdGeom.Imageable(sp).CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)
L = h_*(G - 1); MASS = a.density*a.thick*L*L
P("wrap -> surface deformable at %s: %d pts (refine %d), spacing %.1f mm, sheet %.0f mm, %.1f g, E %.0f, bend %.0f, thick %.1f mm, ro/co %.1f/%.1f mm, maxvel %.2f, selfcol %d (flat filter pose, %.1f mm)"
  % (SH, G*G, a.refine, h_*1000, L*1000, MASS*1000, a.young, a.bend, a.thick*1000, a.ro*1000, a.co*1000, MAXVEL, a.selfcol, a.selfcol_filt*1000))
if a.export_usd:
    UsdGeom.Imageable(sp).CreateVisibilityAttr().Set(UsdGeom.Tokens.inherited)
    st.Export(os.path.abspath(a.export_usd)); P("exported scene ->", os.path.abspath(a.export_usd)); LOG.close(); app.close(); sys.exit(0)
if a.on_carton:
    _bb = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(st.GetPrimAtPath("/World/Box")).ComputeAlignedRange()
    SUP_TOP = float(_bb.GetMax()[2]); _bmin = np.array(_bb.GetMin()); _bmax = np.array(_bb.GetMax()); _bc = 0.5*(_bmin + _bmax)
    _mg = st.GetPrimAtPath("/World/mug"); _mM = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_mg), float).T
    _gq = st.GetPrimAtPath("/World/mug/geo"); _gM = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_gq), float).T
    _gQ = np.array(UsdGeom.Mesh(_gq).GetPointsAttr().Get(), float); _gW = (_gM @ np.c_[_gQ, np.ones(len(_gQ))].T).T[:, :3]
    _ML = (np.linalg.inv(_mM) @ np.c_[_gW, np.ones(len(_gW))].T).T[:, :3]
    _bd = _ML[:, 0] < _ML[:, 0].min() + 0.095; _C0 = 0.5*(_ML[_bd, 0].min() + _ML[_bd, 0].max()); _C2 = 0.5*(_ML[:, 2].min() + _ML[:, 2].max())
    _ctr = (_mM @ np.array([_C0, 0.0, _C2, 1.0]))[:3]                       # point on the cup body axis (handle excluded)
    def _rot_a2b(u, v):
        u = u/np.linalg.norm(u); v = v/np.linalg.norm(v); w = np.cross(u, v); c = float(u @ v)
        if np.linalg.norm(w) < 1e-9: return np.eye(3) if c > 0 else -np.eye(3)
        K = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]]); return np.eye(3) + K + K @ K*((1 - c)/np.linalg.norm(w)**2)
    if a.pkg_upright:
        R1 = _rot_a2b(_mM[:3, 1], np.array([0, 0, 1.0]))                    # cup axis (opening side) -> +z
        h1 = R1 @ _mM[:3, 0]; psi = math.radians(a.handle_yaw) - math.atan2(h1[1], h1[0])
        Rz = np.array([[math.cos(psi), -math.sin(psi), 0], [math.sin(psi), math.cos(psi), 0], [0, 0, 1.0]]); Rp = Rz @ R1
        tgt = np.array([_bc[0], _bc[1], 0.0])
    else:
        _c, _s = math.cos(math.radians(a.pkg_yaw)), math.sin(math.radians(a.pkg_yaw)); Rp = np.array([[_c, -_s, 0], [_s, _c, 0], [0, 0, 1.0]])
        tgt = np.array([_ctr[0], _ctr[1], 0.0])
    RT = np.eye(4); RT[:3, :3] = Rp; RT[:3, 3] = tgt - Rp @ np.r_[_ctr[:2], 0.0]*0 - Rp @ _ctr + np.array([0, 0, _ctr[2]])
    PTS0 = (RT @ np.c_[PTS0, np.ones(len(PTS0))].T).T[:, :3]; _gW = (RT @ np.c_[_gW, np.ones(len(_gW))].T).T[:, :3]; _mM = RT @ _mM
    if not a.pkg_upright:                                                     # old layout: cup opening just inside the carton edge
        _od = np.r_[_mM[:2, 1], 0.0]; _od /= np.linalg.norm(_od)
        _edge = float(max((np.array([[x, y, 0] for x in (_bmin[0], _bmax[0]) for y in (_bmin[1], _bmax[1])]) @ _od))); _rim = float((_gW @ _od).max())
        _perp = np.cross([0, 0, 1.0], _od); _lat = float((_bc - _gW.mean(0)) @ _perp); OFFxy = _od*((_edge - a.edge_gap) - _rim) + _perp*_lat
    else:
        OFFxy = np.zeros(3)
    pk_zmin = min(float(PTS0[:, 2].min()), float(_gW[:, 2].min()))
    OFF = OFFxy + np.array([0, 0, (SUP_TOP + a.ro + a.drop) - pk_zmin])
    PTS0 = PTS0 + OFF; _mM[:3, 3] += OFF
    mm.GetPointsAttr().Set(v3(PTS0)); sp.GetAttribute("omniphysics:restShapePoints").Set(v3(PTS0))
    _xf = UsdGeom.Xformable(_mg); _op = _xf.GetOrderedXformOps()[0]
    _par = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_mg.GetParent()), float).T; _op.Set(_gfm(np.linalg.inv(_par) @ _mM))
    if a.prep_out:
        _mg.CreateAttribute("physxRigidBody:lockedRotAxis", Sdf.ValueTypeNames.Int).Set(7); _mg.CreateAttribute("physxRigidBody:lockedPosAxis", Sdf.ValueTypeNames.Int).Set(3)
        P("PREPARATION stage: mug rotation and x/y locked while the package is set down (like a hand placing it); state saved after settling -> %s" % a.prep_out)
    if a.prep_in:
        _z = np.load(a.prep_in); _Pi = _z["P_settled"].astype(float); assert _Pi.shape == PTS0.shape and not np.isnan(_Pi).any()
        mm.GetPointsAttr().Set(v3(_Pi))                                        # initial nodal positions = settled prepared state; rest shape (restShapePoints) unchanged
        _mM = _z["mug_settled"].astype(float); _op.Set(_gfm(np.linalg.inv(_par) @ _mM))
        P("TEST stage: initial state from %s (wrap rest shape unchanged, max |initial - rest| %.1f mm); mug free (no locks), pose %s, axis %s"
          % (a.prep_in, float(np.linalg.norm(_Pi - PTS0, axis=1).max())*1000, _mM[:3, 3].round(4).tolist(), _mM[:3, 1].round(3).tolist()))
    P("package (wrap + mug, rigidly together) %s and placed on the closed carton: support (carton top) z %.4f; cup axis %s; handle dir %s; mug bottom %.1f mm above the top"
      % ("turned upright (opening up)" if a.pkg_upright else "yawed %.0f deg" % a.pkg_yaw, SUP_TOP, _mM[:3, 1].round(3).tolist(), _mM[:3, 0].round(3).tolist(), ((_gW[:, 2] + OFF[2]).min() - SUP_TOP)*1000))
else:
    SUP_TOP = None
if a.ctrl_nowrap:
    PTS0_far = PTS0 + np.array([3.0, 3.0, 0.0]); mm.GetPointsAttr().Set(v3(PTS0_far)); sp.GetAttribute("omniphysics:restShapePoints").Set(v3(PTS0_far))
    P("CONTROL ctrl_nowrap: the wrap is moved 4.2 m away; the gripper meets the bare mug")
for _pp in (LF, RF, HAND):
    _pr = st.GetPrimAtPath(_pp); _pr.ApplyAPI(PhysxSchema.PhysxContactReportAPI); _pr.CreateAttribute("physxContactReport:threshold", Sdf.ValueTypeNames.Float).Set(0.0)
# ---------------------------------------------------------------- world + video
from isaacsim.core.api import World
_scn = st.GetPrimAtPath("/physicsScene"); SCN0 = {at.GetName(): at.Get() for at in _scn.GetAttributes() if at.HasAuthoredValue()}
world = World(physics_dt=DT, rendering_dt=DT*8, stage_units_in_meters=1.0, backend="torch", device="cuda:0")
for k_, v_ in SCN0.items():
    at = _scn.GetAttribute(k_)
    if at.Get() != v_: at.Set(v_)
_scn.GetAttribute("physxScene:timeStepsPerSecond").Set(a.hz)
VIS = UsdGeom.Mesh.Define(st, "/World/bubble_sheet_vis"); VIS.CreateFaceVertexCountsAttr([3]*len(TRI)); VIS.CreateFaceVertexIndicesAttr(TRI.ravel().tolist())
VIS.CreatePointsAttr(v3(PTS0)); VIS.CreateDoubleSidedAttr(True); VIS.CreateDisplayColorAttr([Gf.Vec3f(0.78, 0.88, 0.97)])
CAMS = []; RAW = None
if a.video:
    import imageio, omni.replicator.core as rep
    from isaacsim.core.utils.viewports import set_camera_view
    _cams = {"y": (((0.95, 0.35, 1.20), (0.30, 0.12, 1.05)), ((0.30, -0.55, 1.25), (0.30, 0.10, 1.05))),
             "-x": (((-0.45, -0.55, 1.35), (0.15, 0.05, 1.05)), ((-0.35, 0.05, 1.15), (0.15, 0.05, 1.05))),
             "x": (((0.95, -0.60, 1.35), (0.45, 0.0, 1.05)), ((1.00, 0.0, 1.15), (0.45, 0.0, 1.05)))}[a.out_dir]
    for nm_, (eye, tg) in zip(("ang", "front"), _cams):
        cp = "/World/task_cam_" + nm_; cc = UsdGeom.Camera.Define(st, cp); cc.GetFocalLengthAttr().Set(20.0); cc.GetClippingRangeAttr().Set(Gf.Vec2f(0.005, 100.0))
        rp = rep.create.render_product(cp, (800, 600)); an = rep.AnnotatorRegistry.get_annotator("rgb"); an.attach([rp]); CAMS.append(an)
        set_camera_view(eye=eye, target=tg, camera_prim_path=cp)
    RAW = imageio.get_writer(os.path.abspath(a.video), fps=30, codec="libx264", quality=8, pixelformat="yuv420p", macro_block_size=1)
world.reset()
import omni.physics.tensors as tensors
sv = tensors.create_simulation_view("torch", stage_id=omni.usd.get_context().get_stage_id()); sv.set_subspace_roots("/")
arm = sv.create_articulation_view(RA); assert arm.count == 1, "right arm articulation not found"
DOF = list(arm.dof_paths[0]); LNK = list(arm.link_paths[0])
IA = [next(i for i, p in enumerate(DOF) if p.endswith("fr3v2_1_joint%d" % k)) for k in range(1, 8)]
IF = [next(i for i, p in enumerate(DOF) if p.endswith("panda_finger_joint%d" % k)) for k in (1, 2)]
IH = next(i for i, p in enumerate(LNK) if p.endswith("panda_hand"))
sheet = sv.create_surface_deformable_body_view(SH); assert sheet.count == 1
DEV = "cuda:0"; I0 = torch.tensor([0], dtype=torch.int32, device=DEV)
tn = lambda x: x.detach().cpu().numpy().astype(float)
tt = lambda x: torch.tensor(np.asarray(x, np.float32), device=DEV)
P("arm dofs %d links %d; arm idx %s finger idx %s hand link %d; jacobian shape %s" % (len(DOF), len(LNK), IA, IF, IH, tuple(arm.get_jacobians().shape)))
if a.arm_kp > 0:
    _k = arm.get_dof_stiffnesses(); _d = arm.get_dof_dampings(); kp = tn(_k).reshape(1, -1); kd = tn(_d).reshape(1, -1)
    kp[0, IA] = a.arm_kp; kd[0, IA] = 2*math.sqrt(a.arm_kp)*3
    _i = torch.tensor([0], dtype=torch.int32, device=_k.device)
    arm.set_dof_stiffnesses(torch.tensor(kp, dtype=torch.float32, device=_k.device), _i); arm.set_dof_dampings(torch.tensor(kd, dtype=torch.float32, device=_d.device), _i)
P("arm gains (stiffness, damping) on arm dofs:", tn(arm.get_dof_stiffnesses()).reshape(-1)[IA].round(1).tolist(), tn(arm.get_dof_dampings()).reshape(-1)[IA].round(1).tolist(),
  "finger:", tn(arm.get_dof_stiffnesses()).reshape(-1)[IF].round(1).tolist(), "max force finger", tn(arm.get_dof_max_forces()).reshape(-1)[IF].round(1).tolist())
def quat_to_R(qxyzw):
    x, y, z, w = qxyzw
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
def hand_T():
    tr = tn(arm.get_link_transforms()).reshape(-1, 7)[IH]; T = np.eye(4); T[:3, :3] = quat_to_R(tr[3:]); T[:3, 3] = tr[:3]; return T
def qpos(): return tn(arm.get_dof_positions()).reshape(-1)
def sheet_pts(): return tn(sheet.get_simulation_nodal_positions()).reshape(-1, 3)[:len(PTS0)]
TGT = qpos().copy()
def push(): arm.set_dof_position_targets(tt(TGT[None]), I0)
def rot_err(Rd, R):
    E = Rd @ R.T; ang = math.acos(max(-1.0, min(1.0, (np.trace(E) - 1)/2)))
    if ang < 1e-9: return np.zeros(3)
    ax = np.array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]])/(2*math.sin(ang)); return ax*ang
J_SHAPE = tuple(arm.get_jacobians().shape)
_lim = tn(arm.get_dof_limits()).reshape(-1, 2); QLO, QHI = _lim[IA, 0], _lim[IA, 1]
P("arm joint limits (deg):", (np.degrees(_lim[IA])).round(1).tolist())
def jac():
    Jall = tn(arm.get_jacobians())[0]
    li = IH - 1 if J_SHAPE[1] == len(LNK) - 1 else IH
    J = Jall[li]
    if J.shape[1] == len(DOF) + 6: J = J[:, 6:]
    return J[:, IA]
def ik_step(Td, lam=0.03, gain=0.3, dqmax=0.01):
    """one damped-least-squares step: arm joint targets toward the hand pose Td (hand frame)."""
    T = hand_T(); e = np.r_[Td[:3, 3] - T[:3, 3], rot_err(Td[:3, :3], T[:3, :3])]
    J = jac(); dq = J.T @ np.linalg.solve(J @ J.T + lam*lam*np.eye(6), e)
    TGT[IA] = np.clip(TGT[IA] + np.clip(gain*dq, -dqmax, dqmax), QLO + 0.02, QHI - 0.02)   # integrate the joint target (not current q + step: that caps drive torque)
    return e
# ---------------------------------------------------------------- stepping, recording
GRIP = {}
NSTEP = [0]; REC = dict(args=vars(a), events={}, samples=[]); STATE = dict(phase="init")
def frame():
    Pn = sheet_pts()
    VIS.GetPointsAttr().Set(Vt.Vec3fArray.FromNumpy(Pn.astype(np.float32)))
    world.render(); ims = [np.asarray(c.get_data()) for c in CAMS]
    if all(i.size for i in ims): RAW.append_data(np.hstack([i[:, :, :3] for i in ims]))
def step(n=1, Td=None):
    for _ in range(n):
        if Td is not None: ik_step(Td)
        push(); world.step(render=False); NSTEP[0] += 1
        if CAMS and NSTEP[0] % 8 == 0: frame()
        if NSTEP[0] % 24 == 0:
            Pn = sheet_pts(); T = hand_T(); q = qpos()
            if GRIP.get("idx") is not None and len(GRIP["idx"]) and STATE["phase"] in ("lift", "move", "hold"):
                Lr = (np.linalg.inv(T) @ np.c_[Pn[GRIP["idx"]], np.ones(len(GRIP["idx"]))].T).T[:, :3]
                sl = float(np.linalg.norm(Lr - GRIP["L0"], axis=1).max()*1000); GRIP["slip_max"] = max(GRIP.get("slip_max", 0.0), sl)
                GRIP.setdefault("trace", []).append((round(NSTEP[0]*DT, 3), STATE["phase"], ((Lr - GRIP["L0"]).mean(0)*1000).round(2).tolist(), round(sl, 2)))
                if sl > 5.0 and GRIP.get("t_slip") is None: GRIP["t_slip"] = round(NSTEP[0]*DT, 3); GRIP["phase_slip"] = STATE["phase"]
            REC["samples"].append(dict(t=round(NSTEP[0]*DT, 3), phase=STATE["phase"], hand=T[:3, 3].round(4).tolist(), q_f=(q[IF]*1000).round(2).tolist(),
                                       zmin=round(float(Pn[:, 2].min()), 4), zmax=round(float(Pn[:, 2].max()), 4), nan=bool(np.isnan(Pn).any())))
def hand_pose_for_tip(tip, R): T = np.eye(4); T[:3, :3] = R; T[:3, 3] = np.asarray(tip) - R[:, 2]*TIP; return T
def go(T1, speed=a.speed, settle=0.3, phase=None):
    """move the hand along a straight line to T1 (IK every step), then hold for `settle` s; returns final pose error (mm, deg)."""
    if phase: STATE["phase"] = phase
    T0 = hand_T(); d = np.linalg.norm(T1[:3, 3] - T0[:3, 3]); n = max(1, int(math.ceil(d/speed/DT)))
    q0 = Gf.Matrix3d(*T0[:3, :3].T.ravel().tolist()).ExtractRotation().GetQuat()
    q1 = Gf.Matrix3d(*T1[:3, :3].T.ravel().tolist()).ExtractRotation().GetQuat()
    for k in range(1, n + 1):
        if a.ik_test and k % 60 == 0:
            T = hand_T(); P("   ik k=%d pos err %.1f mm rot err %.1f deg q %s" % (k, np.linalg.norm(T[:3, 3] - Td[:3, 3])*1000, np.degrees(np.linalg.norm(rot_err(Td[:3, :3], T[:3, :3]))), (qpos()[IA]*57.3).round(1).tolist()))
        s = k/n; s = s*s*(3 - 2*s); Td = np.eye(4); Td[:3, 3] = (1 - s)*T0[:3, 3] + s*T1[:3, 3]
        Td[:3, :3] = np.array(Gf.Matrix3d().SetRotate(Gf.Slerp(s, q0, q1)), float).T
        step(1, Td)
    step(int(settle/DT), T1)
    T = hand_T(); return float(np.linalg.norm(T[:3, 3] - T1[:3, 3])*1000), float(np.degrees(np.linalg.norm(rot_err(T1[:3, :3], T[:3, :3]))))
def fingers(q_mm, dur):
    q0 = TGT[IF].copy(); n = max(1, int(dur/DT)); Th = hand_T()
    for k in range(1, n + 1):
        TGT[IF] = q0 + (q_mm/1000.0 - q0)*k/n; step(1, Th)
def event(tag, **kw):
    T = hand_T(); q = qpos(); e = dict(t=round(NSTEP[0]*DT, 3), hand=T[:3, 3].round(4).tolist(), q_finger_mm=(q[IF]*1000).round(3).tolist(), **kw)
    REC["events"][tag] = e; P("[%6.2f s] %-12s hand %s fingers %s %s" % (e["t"], tag, e["hand"], e["q_finger_mm"], kw if kw else ""))
# ---------------------------------------------------------------- run
TGT[IF] = 0.040
mugv = sv.create_rigid_body_view("/World/mug")
def mug_T():
    tr = tn(mugv.get_transforms()).reshape(-1, 7)[0]; T = np.eye(4); T[:3, :3] = quat_to_R(tr[3:]); T[:3, 3] = tr[:3]; return T
_xc = UsdGeom.XformCache()
def _mesh_tris(path, Tref):
    V, F, off = [], [], 0
    for p_ in Usd.PrimRange(st.GetPrimAtPath(path)):
        if p_.IsA(UsdGeom.Mesh):
            g_ = UsdGeom.Mesh(p_); M_ = np.array(_xc.GetLocalToWorldTransform(p_), float).T; Q_ = np.array(g_.GetPointsAttr().Get(), float)
            Ql = (np.linalg.inv(Tref) @ (M_ @ np.c_[Q_, np.ones(len(Q_))].T)).T[:, :3]
            cnt = np.array(g_.GetFaceVertexCountsAttr().Get()); idx = np.array(g_.GetFaceVertexIndicesAttr().Get()); k = 0
            for c in cnt:
                for j in range(1, c - 1): F.append((off + idx[k], off + idx[k + j], off + idx[k + j + 1]))
                k += c
            V.append(Ql); off += len(Ql)
    return np.vstack(V), np.array(F, int)
def winding(Q, V, F, chunk=16):
    out = np.zeros(len(Q))
    for s0 in range(0, len(Q), chunk):
        q = Q[s0:s0 + chunk]; A, B_, C = V[F[:, 0]][None] - q[:, None], V[F[:, 1]][None] - q[:, None], V[F[:, 2]][None] - q[:, None]
        a_, b_, c_ = np.linalg.norm(A, axis=2), np.linalg.norm(B_, axis=2), np.linalg.norm(C, axis=2)
        det = np.einsum("ijk,ijk->ij", A, np.cross(B_, C)); den = a_*b_*c_ + np.einsum("ijk,ijk->ij", A, B_)*c_ + np.einsum("ijk,ijk->ij", B_, C)*a_ + np.einsum("ijk,ijk->ij", C, A)*b_
        out[s0:s0 + chunk] = (2*np.arctan2(det, den)).sum(1)/(4*np.pi)
    return out
_Tm0 = np.array(_xc.GetLocalToWorldTransform(st.GetPrimAtPath("/World/mug")), float).T
MUG_V, MUG_F = _mesh_tris("/World/mug/geo", _Tm0)                      # real mug mesh in the mug body frame
MUG_LOCAL = MUG_V
_H0 = np.array(_xc.GetLocalToWorldTransform(st.GetPrimAtPath(HAND)), float).T
FV = [_mesh_tris(LF + "/CustomGripper/geometry", _H0), _mesh_tris(RF + "/CustomGripper/geometry", _H0)]   # finger meshes in the hand frame, authored at q = 0.040
AX = 1
_body = MUG_LOCAL[:, 0] < MUG_LOCAL[:, 0].min() + 0.095
C0 = float(0.5*(MUG_LOCAL[_body, 0].min() + MUG_LOCAL[_body, 0].max())); C2 = float(0.5*(MUG_LOCAL[:, 2].min() + MUG_LOCAL[:, 2].max())); BODY_C = np.array([C0, 0.0, C2])
_ax = MUG_LOCAL[:, AX]; _rad = np.linalg.norm(np.c_[MUG_LOCAL[:, 0] - C0, MUG_LOCAL[:, 2] - C2], axis=1)
E_OPEN = float(_ax.max()); _sl = (_ax > E_OPEN - 0.004) & _body
R_IN, R_OUT = float(np.percentile(_rad[_sl], 2)), float(np.percentile(_rad[_sl], 98))
from scipy.spatial import cKDTree as _KD
P("mug: %d verts %d tris; axis = local %d, body centre offset %.1f mm, opening end %.1f mm, rim radius in/out %.1f / %.1f mm, mass %.1f g"
  % (len(MUG_V), len(MUG_F), AX, C0*1000, E_OPEN*1000, R_IN*1000, R_OUT*1000, float(st.GetPrimAtPath("/World/mug").GetAttribute("physics:mass").Get())*1000))
# wrap samples: vertices + triangle centroids + edge midpoints (a 7 mm grid can straddle a 5 mm wall with no vertex inside)
def wrap_samples(Pn): return np.vstack([Pn, Pn[TRI].mean(1), 0.5*(Pn[EDGES[:, 0]] + Pn[EDGES[:, 1]])])
def wrap_in_mug(Pn, Tm):
    S = wrap_samples(Pn); L_ = (np.linalg.inv(Tm) @ np.c_[S, np.ones(len(S))].T).T[:, :3]
    lo, hi = MUG_V.min(0) - 0.001, MUG_V.max(0) + 0.001; cand = np.where(np.all((L_ >= lo) & (L_ <= hi), axis=1))[0]
    if len(cand): d_, _ = _MUGKD.query(L_[cand]); cand = cand[d_ < 0.008]
    w = winding(L_[cand], MUG_V, MUG_F) if len(cand) else np.zeros(0)
    return int((np.abs(w) > 0.5).sum())
_MUGKD = _KD(MUG_V)
_q0f = 0.040
def wrap_in_fingers(Pn, Th, q):
    S = wrap_samples(Pn); L_ = (np.linalg.inv(Th) @ np.c_[S, np.ones(len(S))].T).T[:, :3]; n = 0
    for k, (V, F) in enumerate(FV):
        V = V.copy(); V[:, 1] += (1 if k == 0 else -1)*(q[k] - _q0f)
        lo, hi = V.min(0) - 0.001, V.max(0) + 0.001; cand = np.where(np.all((L_ >= lo) & (L_ <= hi), axis=1))[0]
        if len(cand): n += int((np.abs(winding(L_[cand], V, F)) > 0.5).sum())
    return n
# PhysX pair-wise contact force sensors: left finger, right finger, hand  <->  mug
CV = sv.create_rigid_contact_view([LF, RF, HAND], [["/World/mug"], ["/World/mug"], ["/World/mug"]], 0)
def contact_f():
    m = tn(CV.get_contact_force_matrix(DT)).reshape(3, -1, 3); return np.linalg.norm(m, axis=2).max(1)       # |F| per sensor (N)
CF = dict(max=np.zeros(3), trace=[], t_first=None)
FIN = dict(max=0, trace=[])
_step0 = step
def step(n=1, Td=None):
    for _ in range(n):
        _step0(1, Td)
        if STATE["phase"] in ("insert", "close", "lift", "hold"):
            f = contact_f(); CF["max"] = np.maximum(CF["max"], f)
            if f.max() > a.fing_thr and CF["t_first"] is None: CF["t_first"] = (round(NSTEP[0]*DT, 3), STATE["phase"], f.round(3).tolist())
            if NSTEP[0] % 24 == 0: CF["trace"].append((round(NSTEP[0]*DT, 3), STATE["phase"], f.round(4).tolist()))
            if NSTEP[0] % 48 == 0 and not a.ctrl_nowrap:
                nf = wrap_in_fingers(sheet_pts(), hand_T(), qpos()[IF]); FIN["max"] = max(FIN["max"], nf); FIN["trace"].append((round(NSTEP[0]*DT, 3), STATE["phase"], nf))
def covered_frac(Pn, Tm):
    Mw = (Tm @ np.c_[MUG_LOCAL[::40], np.ones(len(MUG_LOCAL[::40]))].T).T[:, :3]; return float((_KD(Pn).query(Mw)[0] < 0.025).mean())
step(int(a.settle/DT)); STATE["phase"] = "settle"
P0 = sheet_pts(); Tm0 = mug_T()
SUPPORT = SUP_TOP if a.on_carton else TABLE_Z
in_mug0 = wrap_in_mug(P0, Tm0) if not a.ctrl_nowrap else 0; cov0 = covered_frac(P0, Tm0)
a_w = Tm0[:3, AX]/np.linalg.norm(Tm0[:3, AX])
P("settled package: wrap z %.4f..%.4f, mug origin %s, cup axis %s (tilt %.1f deg from vertical), mug lowest point %.1f mm above support; wrap samples inside the mug (baseline) %d; covered %.3f"
  % (P0[:, 2].min(), P0[:, 2].max(), Tm0[:3, 3].round(4).tolist(), a_w.round(3).tolist(), math.degrees(math.acos(max(-1, min(1, a_w[2])))),
     (float((Tm0 @ np.c_[MUG_LOCAL, np.ones(len(MUG_LOCAL))].T).T[:, 2].min()) - SUPPORT)*1000, in_mug0, cov0))
event("settled", in_mug_baseline=in_mug0, covered=round(cov0, 3))
if a.prep_out:
    np.savez_compressed(a.prep_out, P_settled=P0, mug_settled=Tm0, tri=TRI, rest=PTS0); P("prepared state saved ->", a.prep_out)
ABORT = []
_tilt0 = math.degrees(math.acos(max(-1, min(1, a_w[2]))))
if not (a.settle_only or a.prep_out):
    _low = float((Tm0 @ np.c_[MUG_LOCAL, np.ones(len(MUG_LOCAL))].T).T[:, 2].min()) - SUPPORT
    if _low < -0.005: ABORT.append("bad settle: mug lowest point %.1f mm below the support (fell off)" % (_low*1000))
def abort_now(tag):
    R = dict(passed=False, aborted=tag, reasons=ABORT, contact_max_N_LF_RF_hand=CF["max"].round(4).tolist(), first_contact_over_thr=CF["t_first"], wrap_in_fingers_max=FIN["max"])
    REC["result"] = R; REC["contact_trace"] = CF["trace"]; REC["finger_clip_trace"] = FIN["trace"]; P("RESULT", json.dumps(R)); json.dump(REC, open(OUTP, "w"), indent=1, default=float)
    if RAW is not None: RAW.close()
    LOG.close(); app.close(); sys.exit(0)
if ABORT: abort_now("settle")
if a.settle_only or a.prep_out:
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_settled.npz", P0=P0, tri=TRI, mug0=Tm0); json.dump(REC, open(OUTP, "w"), indent=1, default=float)
    if RAW is not None: RAW.close()
    LOG.close(); app.close(); sys.exit(0)
# ---- grasp: top-down rim pinch through the wrap. inner pad enters the cup (pushing the wrap that lies over the opening into the cup), outer pad outside the wall
h_w = Tm0[:3, 0] - a_w*(a_w @ Tm0[:3, 0]); h_w /= np.linalg.norm(h_w)             # handle direction (perpendicular to the cup axis)
w_w = -h_w                                                                          # gripped wall: opposite the handle
r_mid = 0.5*(R_IN + R_OUT)
rim_c = Tm0[:3, 3] + Tm0[:3, :3] @ (BODY_C + np.eye(3)[AX]*E_OPEN)                 # centre of the opening
tip_grasp = rim_c - a_w*a.depth + w_w*r_mid
z_h = -a_w; y_h = w_w; x_h = np.cross(y_h, z_h); Rg = np.c_[x_h, y_h, z_h]
if a.flip: Rg = np.c_[-x_h, -y_h, z_h]
P("grasp: fingertip centre %s = %.0f mm below the rim on the wall opposite the handle (r %.1f mm); pads at +/-%.1f mm -> inner pad %.1f mm from the axis, outer %.1f mm"
  % (tip_grasp.round(4).tolist(), a.depth*1000, r_mid*1000, (0.040 - QOFF)*1000, (r_mid - (0.040 - QOFF))*1000, (r_mid + (0.040 - QOFF))*1000))
T_pre = hand_pose_for_tip(tip_grasp + a_w*(a.depth + 0.08), Rg)
err = go(T_pre, speed=0.25, settle=0.5, phase="approach"); event("pre_grasp", err_mm_deg=err)
if err[0] > 5.0: ABORT.append("pre-grasp IK error %.1f mm > 5 mm" % err[0]); abort_now("pre_grasp")
P_pre = sheet_pts()
T_g = hand_pose_for_tip(tip_grasp, Rg)
err_g = go(T_g, speed=a.insert_speed, settle=0.5, phase="insert"); event("at_grasp", err_mm_deg=err_g, contact_max_N=CF["max"].round(3).tolist(), wrap_in_fingers_max=FIN["max"])
if CF["t_first"] is not None and not a.ctrl_nowrap: ABORT.append("finger/hand-mug contact during insertion: %s" % (CF["t_first"],)); abort_now("insert")
STATE["phase"] = "close"; fingers(a.close_q_mm, 1.0); step(int(0.6/DT), T_g)
Pc = sheet_pts(); Tc = hand_T(); qc = qpos(); Tmc = mug_T()
Lc = (np.linalg.inv(Tc) @ np.c_[Pc, np.ones(len(Pc))].T).T[:, :3]; face = qc[IF[0]] - QOFF
grip = np.where((np.abs(Lc[:, 0]) <= 0.0105) & (np.abs(Lc[:, 1]) <= face + 0.0065) & (Lc[:, 2] >= TIP - 0.08) & (Lc[:, 2] <= TIP))[0]
# where is the gripped wrap relative to the cup wall? (inside the cavity = between the inner pad and the wall)
_Lm = (np.linalg.inv(Tmc) @ np.c_[Pc, np.ones(len(Pc))].T).T[:, :3]; _rr = np.hypot(_Lm[:, 0] - C0, _Lm[:, 2] - C2)
n_in_cav = int(((_rr[grip] < R_IN) & (_Lm[grip, AX] < E_OPEN)).sum()); n_out = int((_rr[grip] > R_OUT).sum())
event("closed", pad_gap_mm=round(float((qc[IF[0]] + qc[IF[1]] - 2*QOFF)*1000), 2), wrap_between_pads=len(grip), gripped_inside_cavity=n_in_cav, gripped_outside_wall=n_out,
      contact_max_N=CF["max"].round(3).tolist(), wrap_in_fingers_max=FIN["max"])
GL0 = Lc[grip]; GRIP.update(idx=grip, L0=GL0.copy())
T_up = T_g.copy(); T_up[2, 3] += a.pkg_lift
err = go(T_up, speed=0.04, settle=0.2, phase="lift"); event("lifted", err_mm_deg=err)
T_h0 = hand_T(); Tm_h0 = mug_T(); P_h0 = sheet_pts()
STATE["phase"] = "hold"; step(int(a.pkg_hold/DT), T_up)
T_h1 = hand_T(); Tm_h1 = mug_T(); P_h1 = sheet_pts()
hand_rise = float(T_h1[2, 3] - Tc[2, 3]); mug_rise = float(Tm_h1[2, 3] - Tmc[2, 3])
mug_rel_hold = float(np.linalg.norm((np.linalg.inv(T_h1) @ Tm_h1)[:3, 3] - (np.linalg.inv(T_h0) @ Tm_h0)[:3, 3]))*1000
def rel(Pn, T): return (np.linalg.inv(T) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]
wrap_slip_hold = float(np.linalg.norm(rel(P_h1, T_h1)[grip] - rel(P_h0, T_h0)[grip], axis=1).max()*1000) if len(grip) else float("nan")
mug_bottom = float((Tm_h1 @ np.c_[MUG_LOCAL, np.ones(len(MUG_LOCAL))].T).T[:, 2].min()) - SUPPORT
wrap_clear = float(P_h1[:, 2].min()) - SUPPORT
in_mug = wrap_in_mug(P_h1, Tm_h1) if not a.ctrl_nowrap else 0
cov = covered_frac(P_h1, Tm_h1)
stretch = float((np.linalg.norm(P_h1[EDGES[:, 0]] - P_h1[EDGES[:, 1]], axis=1)/REST_LEN).max())
nan = bool(np.isnan(P_h1).any())
event("held", mug_bottom_above_support_mm=round(mug_bottom*1000, 1), wrap_min_above_support_mm=round(wrap_clear*1000, 1), hand_rise_mm=round(hand_rise*1000, 1), mug_rise_mm=round(mug_rise*1000, 1),
      mug_rel_hand_drift_hold_mm=round(mug_rel_hold, 2), wrap_grip_slip_hold_mm=round(wrap_slip_hold, 2), contact_max_N=CF["max"].round(3).tolist(), first_contact=CF["t_first"],
      wrap_in_fingers_max=FIN["max"], wrap_in_mug=in_mug, wrap_in_mug_baseline=in_mug0, covered=round(cov, 3), covered_settled=round(cov0, 3), max_edge_stretch=round(stretch, 3))
_ik_bad = max(err_g[0], err[0]) > 5.0
crit = dict(c0_ik_ok=not _ik_bad, cC1_lifted=(mug_bottom >= 0.050 and wrap_clear >= 0.005), cC2_hold=(mug_rel_hold < 5.0 and (wrap_slip_hold < 5.0 if len(grip) else False)),
            cC3_carried_enclosed=(mug_rise >= 0.9*hand_rise and cov >= 0.85*cov0), cC4a_no_finger_mug_contact=bool(CF["max"].max() <= a.fing_thr),
            cC4b_no_clipping=(FIN["max"] <= 3 and in_mug <= 3 and in_mug <= in_mug0), cC5_no_nan_stretch=(not nan and stretch < 1.2))
R = dict(passed=all(crit.values()) and not a.ctrl_nowrap and a.finger_mu < 0, criteria=crit, control=("nowrap" if a.ctrl_nowrap else ("finger_mu=%g" % a.finger_mu if a.finger_mu >= 0 else None)),
         mug_bottom_above_support_mm=round(mug_bottom*1000, 1), wrap_min_above_support_mm=round(wrap_clear*1000, 1), hand_rise_mm=round(hand_rise*1000, 1),
         mug_rise_mm=round(mug_rise*1000, 1), mug_rel_hand_drift_hold_mm=round(mug_rel_hold, 2), wrap_grip_slip_hold_mm=round(wrap_slip_hold, 2), wrap_between_pads=len(grip),
         gripped_inside_cavity=n_in_cav, gripped_outside_wall=n_out, contact_max_N_LF_RF_hand=CF["max"].round(4).tolist(), first_contact_over_thr=CF["t_first"],
         wrap_in_fingers_max=FIN["max"], wrap_in_mug=in_mug, wrap_in_mug_baseline=in_mug0, covered=round(cov, 3), covered_settled=round(cov0, 3),
         max_edge_stretch=round(stretch, 3), nan=nan, pad_gap_closed_mm=REC["events"]["closed"]["pad_gap_mm"], close_q_mm=a.close_q_mm, depth_mm=a.depth*1000, seed=a.seed if hasattr(a, "seed") else None)
REC["result"] = R; REC["contact_trace"] = CF["trace"]; REC["finger_clip_trace"] = FIN["trace"]
P("RESULT", json.dumps(R))
json.dump(REC, open(OUTP, "w"), indent=1, default=float)
np.savez_compressed(os.path.splitext(OUTP)[0] + ".npz", P0=P0, P_pre=P_pre, Pc=Pc, P_h1=P_h1, tri=TRI, T_close=Tc, T_hold=T_h1, mug_hold=Tm_h1, mug0=Tm0, mug_close=Tmc, grip=grip)
STATE["phase"] = "release"; go(T_g, speed=0.06, settle=0.3, phase="release"); fingers(40.0, 0.5); step(int(0.3/DT), T_g); go(T_pre, speed=0.08, settle=0.5, phase="release")
if RAW is not None: RAW.close(); P("video", a.video)
LOG.close()
app.close()
