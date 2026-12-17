"""fr3_inbox_task.py (derived from fr3_sheet_task.py) — pure-physics grasp of a bubble-wrap sheet with the real right FR3 arm (Isaac Sim 6.0.1).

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
ap.add_argument("--fold_memory", type=int, default=1); ap.add_argument("--gather", type=int, default=1); ap.add_argument("--gather_dz", type=float, default=0.001); ap.add_argument("--close_s", type=float, default=1.5); ap.add_argument("--lid_deg", type=float, default=162.0); ap.add_argument("--settle", type=float, default=2.5)
ap.add_argument("--straddle", type=float, default=0.030); ap.add_argument("--wall_margin", type=float, default=0.0); ap.add_argument("--max_tip_z", type=float, default=1.22); ap.add_argument("--out_y", type=float, default=0.42)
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
# ---------------------------------------------------------------- scene edits (in-box unpacking: the mug has already been taken out)
for p in ("/World/mug", "/World/sheet_vis"): st.GetPrimAtPath(p).SetActive(False)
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
_old = st.GetPrimAtPath(SH); _Pall = np.array(UsdGeom.TetMesh(_old).GetPointsAttr().Get(), float); PTS0 = _Pall[:G*G].copy()   # 36x36 cloth layer (build_log: 布面 1296)
st.RemovePrim(SH)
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
P("wrap -> surface deformable at %s: %d pts, spacing %.1f mm, sheet %.0f mm, %.1f g, E %.0f, bend %.0f, thick %.1f mm, ro/co %.1f/%.1f mm, maxvel %.2f, selfcol %d (flat filter pose, %.1f mm)"
  % (SH, G*G, h_*1000, L*1000, MASS*1000, a.young, a.bend, a.thick*1000, a.ro*1000, a.co*1000, MAXVEL, a.selfcol, a.selfcol_filt*1000))
if a.export_usd:
    UsdGeom.Imageable(sp).CreateVisibilityAttr().Set(UsdGeom.Tokens.inherited)
    st.Export(os.path.abspath(a.export_usd)); P("exported scene ->", os.path.abspath(a.export_usd)); LOG.close(); app.close(); sys.exit(0)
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
    _cams = {"y": (((1.05, -0.45, 1.60), (0.30, 0.05, 1.10)), ((1.20, 0.15, 1.20), (0.30, 0.10, 1.12))),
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
step(int(a.settle/DT)); STATE["phase"] = "settle"
P0 = sheet_pts()
P("settled in the carton: wrap z %.4f..%.4f, walls top %.4f" % (P0[:, 2].min(), P0[:, 2].max(), BOX_TOP))
np.savez_compressed(os.path.splitext(OUTP)[0] + "_settled.npz", P0=P0, tri=TRI, box_min=BOX_MIN, box_max=BOX_MAX)
event("settled")
# ---- grasp target: a fold / ridge the open fingers can straddle, closing axis across the ridge
cx_, cy_ = 0.5*(BOX_MIN[0] + BOX_MAX[0]), 0.5*(BOX_MIN[1] + BOX_MAX[1]); hx_, hy_ = 0.5*(BOX_MAX[0] - BOX_MIN[0]), 0.5*(BOX_MAX[1] - BOX_MIN[1])
mrg = 0.070 + a.wall_margin
ok_xy = (np.abs(P0[:, 0] - cx_) < hx_ - mrg) & (np.abs(P0[:, 1] - cy_) < hy_ - mrg)
if a.gather:
    # gather pinch across the seam where the two top flap edges (grid rows j=0 and j=G-1) meet: pads pressed lightly on the
    # surface drag both free edges toward each other while closing, buckling them into a fin between the pads
    J0 = np.arange(G); J1 = (G - 1)*G + np.arange(G)
    top0 = J0[np.argsort(-P0[J0, 2])[:8]]; top1 = J1[np.argsort(-P0[J1, 2])[:8]]
    seam_x = float(0.5*(P0[top0, 0].mean() + P0[top1, 0].mean())); y0 = float(0.5*(P0[top0, 1].mean() + P0[top1, 1].mean()))
    cax = np.array([1.0, 0.0, 0.0]); mid = np.array([seam_x, y0, 0.0])
    fp_ = (np.abs(np.abs(P0[:, 0] - seam_x) - 0.0395) <= 0.0055) & (np.abs(P0[:, 1] - y0) <= 0.010)
    ztop = float(P0[fp_, 2].max()) if fp_.any() else float(P0[:, 2].max())
    tip_grasp = np.array([seam_x, y0, ztop - a.gather_dz]); mid[2] = tip_grasp[2]; vg = int(top0[0])
    HANG = float(np.linalg.norm(P0 - tip_grasp, axis=1).max())
    P("GATHER pinch across the j0/j1 seam: seam x %.4f, y %.4f, tip z %.4f (surface under the open pads %.4f), closing axis x; max distance to any vertex %.0f mm"
      % (seam_x, y0, tip_grasp[2], ztop, HANG*1000))
else:
 if True:
  # ridge where two flap edges meet: boundary vertices of different grid sides that come close together near the top
  bd = {"j0": [i for i in range(G)], "j1": [(G - 1)*G + i for i in range(G)], "i0": [j*G for j in range(G)], "i1": [j*G + G - 1 for j in range(G)]}
  pairs = []
  for s1, s2 in (("j0", "j1"), ("i0", "i1"), ("j0", "i0"), ("j0", "i1"), ("j1", "i0"), ("j1", "i1")):
      A_ = np.array(bd[s1]); B_ = np.array(bd[s2])
      D_ = np.linalg.norm(P0[A_][:, None] - P0[B_][None], axis=2)
      for ia, ib in zip(*np.where(D_ < 0.035)):
          u_, w_ = int(A_[ia]), int(B_[ib]); mid = 0.5*(P0[u_] + P0[w_])
          if not ok_xy[u_] or not ok_xy[w_]: continue
          pairs.append((mid[2], u_, w_, s1, s2))
  pairs.sort(reverse=True)
  best = None
  for zt, u_, w_, s1, s2 in pairs[:40]:
      mid = 0.5*(P0[u_] + P0[w_]); cax = np.r_[(P0[w_] - P0[u_])[:2], 0.0]
      if np.linalg.norm(cax) < 1e-4: continue
      cax /= np.linalg.norm(cax); tgt = mid - np.array([0, 0, a.straddle])
      d3 = P0 - mid; acr = d3[:, :2] @ cax[:2]; alo = d3[:, :2] @ np.array([-cax[1], cax[0]])
      band = (np.abs(alo) <= 0.0105) & (d3[:, 2] <= 0.002) & (d3[:, 2] >= -a.straddle - 0.01)
      inner = band & (np.abs(acr) <= 0.012); outer = band & (np.abs(acr) > 0.012) & (np.abs(acr) < 0.065)
      if inner.sum() < 3: continue
      if outer.sum() > 2: continue                         # no room for the finger bodies beside the ridge
      best = (u_, w_, mid, cax, int(inner.sum()), s1, s2); break
  if best is None:
      P("NO pinchable ridge with finger clearance (checked %d close edge pairs)" % len(pairs)); REC["result"] = dict(passed=False, reason="no pinchable ridge"); json.dump(REC, open(OUTP, "w"), indent=1, default=float); LOG.close(); app.close(); sys.exit(2)
  u_, w_, mid, cax, n_in, s1, s2 = best
  if cax[0] < 0: cax = -cax
  tip_grasp = mid - np.array([0, 0, a.straddle]); vg = u_
  HANG = float(np.linalg.norm(P0 - mid, axis=1).max())                              # Euclidean (fold memory keeps the shape)
  P("grasp: ridge between edge %s v%d and edge %s v%d, mid %s, closing axis %s, %d vertices in the pad band; max distance to any vertex %.0f mm"
    % (s1, u_, s2, w_, mid.round(4).tolist(), cax.round(3).tolist(), n_in, HANG*1000))
  if a.max_tip_z - HANG < TABLE_Z + 0.010:
      P("HANG GATE: even at tip %.3f the wrap could reach %.3f < table+10 mm -- run may not clear (continuing to measure)" % (a.max_tip_z, a.max_tip_z - HANG))

def R_down(c):
    z_ = np.array([0, 0, -1.0]); y_ = c; x_ = np.cross(y_, z_); return np.c_[x_, y_, z_]
Rg = R_down(cax)
T_hi = hand_pose_for_tip(tip_grasp + np.array([0, 0, 0.15]), Rg)
err = go(T_hi, speed=0.25, settle=0.5, phase="approach_high")
if err[1] > 5.0:                                    # joint-limit side: the 180-deg equivalent grasp frame
    Rg = R_down(-cax); T_hi = hand_pose_for_tip(tip_grasp + np.array([0, 0, 0.15]), Rg); err = go(T_hi, speed=0.25, settle=0.5, phase="approach_high")
event("above", err_mm_deg=err)
T_g = hand_pose_for_tip(tip_grasp, Rg)
err = go(T_g, speed=(0.02 if a.gather else 0.05), settle=0.5, phase="insert"); event("at_grasp", err_mm_deg=err)
Pg = sheet_pts(); Th = hand_T()
Lh = (np.linalg.inv(Th) @ np.c_[Pg, np.ones(len(Pg))].T).T[:, :3]
between = np.where((np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= 0.034) & (Lh[:, 2] >= TIP - 0.08) & (Lh[:, 2] <= TIP))[0]
P("vertices between the open pads: %d" % len(between))
STATE["phase"] = "close"; fingers(a.close_q_mm, a.close_s); step(int(0.5/DT), T_g)
Pc = sheet_pts(); Tc = hand_T(); qc = qpos()
Lc = (np.linalg.inv(Tc) @ np.c_[Pc, np.ones(len(Pc))].T).T[:, :3]
face = qc[IF[0]] - QOFF
grip = np.where((np.abs(Lc[:, 0]) <= 0.0105) & (np.abs(Lc[:, 1]) <= face + 0.0065) & (Lc[:, 2] >= TIP - 0.08) & (Lc[:, 2] <= TIP))[0]
pen = 0
event("closed", pad_gap_mm=round(float((qc[IF[0]] + qc[IF[1]] - 2*QOFF)*1000), 2), n_grip=len(grip))
GL0 = Lc[grip]; GRIP.update(idx=grip, L0=GL0.copy())
_rows = grip // G; n_f0 = int((_rows <= 4).sum()); n_f1 = int((_rows >= G - 5).sum())
P("after close: %d vertices between the pads (front flap rows<=4: %d, back flap rows>=%d: %d)" % (len(grip), n_f0, G - 5, n_f1))
if a.gather and (len(grip) < 3 or n_f0 == 0 or n_f1 == 0):
    P("GATHER GATE: no fin formed between the pads -> run VOID, not lifting")
    REC["result"] = dict(passed=False, void=True, reason="gather gate: no fin", n_grip=len(grip), n_front=n_f0, n_back=n_f1)
    json.dump(REC, open(OUTP, "w"), indent=1, default=float); np.savez_compressed(os.path.splitext(OUTP)[0] + ".npz", P0=P0, Pc=Pc, tri=TRI, T_close=Tc)
    if RAW is not None: RAW.close()
    LOG.close(); app.close(); sys.exit(3)
# ---- unpacking motion: pull the wrap straight up out of the carton, then carry it out beside the carton and hold it hanging
tip_up = a.max_tip_z
T_up = hand_pose_for_tip(np.array([tip_grasp[0], tip_grasp[1], tip_up]), Rg)
T_a = T_g.copy(); T_a[2, 3] += 0.03; go(T_a, speed=0.03, settle=0.2, phase="lift")
STATE["phase"] = "lift"; err = go(T_up, speed=a.speed, settle=0.3, phase="lift"); event("lifted", err_mm_deg=err, tip_z=round(tip_up, 3))
T_mv = T_up.copy(); T_mv[1, 3] = a.out_y + (T_mv[1, 3] - tip_grasp[1])
err = go(T_mv, speed=a.speed, settle=0.2, phase="move"); event("moved", err_mm_deg=err)
P_h0 = sheet_pts(); T_h0 = hand_T()
STATE["phase"] = "hold"; step(int(a.hold/DT), T_mv)
P_h1 = sheet_pts(); T_h1 = hand_T()
def rel(Pn, T): return (np.linalg.inv(T) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]
slip_hold = float(np.linalg.norm(rel(P_h1, T_h1)[grip] - rel(P_h0, T_h0)[grip], axis=1).max()*1000) if len(grip) else float("nan")
slip_total = float(np.linalg.norm(rel(P_h1, T_h1)[grip] - GL0, axis=1).max()*1000) if len(grip) else float("nan")
_Lh = rel(P_h1, T_h1)[grip] if len(grip) else np.zeros((0, 3))
_qh = qpos(); _face_h = _qh[IF[0]] - QOFF
_La = rel(P_h1, T_h1); _fp = (np.abs(_La[:, 0]) <= 0.005)
_fp = (np.abs(_La[:, 0]) <= 0.0105)
n_clamped = int((_fp & (np.abs(_La[:, 1]) <= _face_h + 0.0065) & (_La[:, 2] >= TIP - 0.08) & (_La[:, 2] <= TIP)).sum())   # between the fingers incl. the 2 mm ribs / 6 mm recess of the hook pad
n_in_finger = int((_fp & (np.abs(_La[:, 1]) > _face_h + 0.0005) & (np.abs(_La[:, 1]) < _face_h + 0.025) & (_La[:, 2] >= TIP - 0.08) & (_La[:, 2] <= TIP)).sum())
n_below_tip = int(((np.abs(_La[:, 0]) <= 0.005) & (np.abs(_La[:, 1]) <= 0.034) & (_La[:, 2] > TIP) & (_La[:, 2] <= TIP + 0.02)).sum())
in_pad_hold = n_clamped
_inbox = (P_h1[:, 0] > BOX_MIN[0] - 0.13) & (P_h1[:, 0] < BOX_MAX[0] + 0.13) & (P_h1[:, 1] > BOX_MIN[1] - 0.13) & (P_h1[:, 1] < BOX_MAX[1] + 0.13)   # carton + open lids
_clr_table = float(P_h1[:, 2].min() - TABLE_Z); _clr_box = float((P_h1[_inbox, 2] - BOX_TOP).min()) if _inbox.any() else 1.0
clear_min = min(_clr_table, _clr_box)
P("clearance at hold: above table %.1f mm, above carton/lids (for %d vertices over the carton footprint) %.1f mm" % (_clr_table*1000, int(_inbox.sum()), _clr_box*1000))
stretch = float((np.linalg.norm(P_h1[EDGES[:, 0]] - P_h1[EDGES[:, 1]], axis=1)/REST_LEN).max())
event("held", min_clearance_mm=round(clear_min*1000, 1), slip_hold_mm=round(slip_hold, 2), slip_since_close_mm=round(slip_total, 2), max_edge_stretch=round(stretch, 3))
STATE["phase"] = "release"; fingers(40.0, 0.5); step(int(0.3/DT), T_mv)
T_back = T_mv.copy(); T_back[:3, 3] -= T_mv[:3, 2]*0.10                       # withdraw along the approach axis (up) so the hook fingers slide out
go(T_back, speed=0.10, settle=0.2, phase="release"); step(int(1.5/DT), T_back)
P_r = sheet_pts()
drop = float((P_h1[grip, 2] - P_r[grip, 2]).mean()*1000) if len(grip) else float("nan")
Lr = rel(P_r, hand_T()); still = int(((np.abs(Lr[:, 0]) <= 0.06) & (np.abs(Lr[:, 1]) <= 0.045) & (Lr[:, 2] >= TIP - 0.10) & (Lr[:, 2] <= TIP + 0.01)).sum())   # any sheet vertex still around the fingers
fell = float((P_h1[:, 2].mean() - P_r[:, 2].mean())*1000)
event("released", grip_drop_mm=round(drop, 1), verts_left_near_fingers=still, sheet_mean_drop_mm=round(fell, 1))
nan = bool(np.isnan(P_r).any() or np.isnan(P_h1).any())
moved = float(np.linalg.norm(T_h1[:3, 3] - REC["events"]["closed"]["hand"]))*1000 if "closed" in REC["events"] else 0.0
_ik_bad = max(REC["events"].get("lifted", {}).get("err_mm_deg", (0, 0))[0], REC["events"].get("moved", {}).get("err_mm_deg", (0, 0))[0]) > 5.0
if _ik_bad: P("IK GATE: lift/move pose error > 5 mm -> run VOID")
crit = dict(c0_ik_ok=not _ik_bad, c1_clear=clear_min > 0.005, c2_hold_slip=(slip_hold < 5.0 and n_clamped >= 3), c3_moved=(moved >= 100.0 and clear_min > 0.005),
            c4_release=(drop >= 30.0 and still == 0 and fell >= 100.0), c5_no_nan_stretch=(not nan and stretch < 1.2))
R = dict(passed=all(crit.values()), criteria=crit, t_first_slip=GRIP.get("t_slip"), phase_first_slip=GRIP.get("phase_slip"), slip_max_mm=round(GRIP.get("slip_max", float("nan")), 2), clamped_at_hold=n_clamped, in_finger_at_hold=n_in_finger, below_tip_at_hold=n_below_tip, pad_gap_hold_mm=round(float((_qh[IF[0]] + _qh[IF[1]] - 2*QOFF)*1000), 2), lift_reseat_max_mm=round(GRIP.get("slip_max", float("nan")), 2), n_between_open=len(between), n_grip=len(grip), pad_gap_closed_mm=REC["events"]["closed"]["pad_gap_mm"],
         n_inside_pads=pen, clear_min_mm=round(clear_min*1000, 1), slip_hold_mm=round(slip_hold, 2), slip_since_close_mm=round(slip_total, 2),
         hand_travel_from_grasp_mm=round(moved, 1), max_edge_stretch=round(stretch, 3), release_drop_mm=round(drop, 1), sheet_mean_drop_mm=round(fell, 1), verts_near_fingers_after_release=still, nan=nan, sheet_mass_g=round(MASS*1000, 2))
REC["result"] = R; REC["grip_trace_hand_frame_mm"] = GRIP.get("trace", [])
P("RESULT", json.dumps(R))
json.dump(REC, open(OUTP, "w"), indent=1, default=float)
np.savez_compressed(os.path.splitext(OUTP)[0] + ".npz", P0=P0, Pc=Pc, P_h1=P_h1, P_r=P_r, tri=TRI, T_close=Tc, T_hold=T_h1, grip=grip)
if RAW is not None: RAW.close(); P("video", a.video)
LOG.close()
app.close()
