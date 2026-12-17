"""fr3_flap_task.py (scenario B: open a flap of the environment wrap, mug in the carton; derived from fr3_inbox_task.py) — pure-physics grasp of a bubble-wrap sheet with the real right FR3 arm (Isaac Sim 6.0.1).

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
ap.add_argument("--fold_memory", type=int, default=1); ap.add_argument("--cand", type=int, default=0); ap.add_argument("--body_max", type=int, default=6); ap.add_argument("--diag_mug_off_at_grasp", type=int, default=0); ap.add_argument("--flip_c", type=int, default=0); ap.add_argument("--settle_dump", type=int, default=0); ap.add_argument("--sweep_file", default=""); ap.add_argument("--sweep_idx", type=int, default=0); ap.add_argument("--pull", type=int, default=0); ap.add_argument("--pull_back", type=float, default=0.05); ap.add_argument("--pull_up", type=float, default=0.10); ap.add_argument("--fold_h", type=float, default=0.07); ap.add_argument("--swing_deg", type=float, default=45.0); ap.add_argument("--swing_s", type=float, default=4.0); ap.add_argument("--gather", type=int, default=1); ap.add_argument("--gather_dz", type=float, default=0.001); ap.add_argument("--close_s", type=float, default=1.5); ap.add_argument("--lid_deg", type=float, default=162.0); ap.add_argument("--settle", type=float, default=2.5)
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
_old = st.GetPrimAtPath(SH)
if _old.GetTypeName() == "Mesh":                    # already converted (scene_dir from convert_volwrap_to_surface.py): use it as shipped
    PTS0 = np.array(UsdGeom.Mesh(_old).GetPointsAttr().Get(), float)[:G*G].copy(); P("using the shipped surface wrap at /World/plate (no conversion)")
else:
    _Pall = np.array(UsdGeom.TetMesh(_old).GetPointsAttr().Get(), float); PTS0 = _Pall[:G*G].copy()   # 36x36 cloth layer (build_log: 布面 1296)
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
mugv = sv.create_rigid_body_view("/World/mug")
def mug_p(): return tn(mugv.get_transforms()).reshape(-1, 7)[0, :3]
step(int(a.settle/DT)); STATE["phase"] = "settle"
P0 = sheet_pts(); MUG0 = mug_p()
P("settled: wrap z %.4f..%.4f, walls top %.4f, mug at %s" % (P0[:, 2].min(), P0[:, 2].max(), BOX_TOP, MUG0.round(4).tolist()))
event("settled")
if a.settle_dump:
    _cubes = []
    for _pr in Usd.PrimRange(st.GetPrimAtPath("/World/Box")):
        if _pr.IsA(UsdGeom.Cube) and _pr.HasAPI(UsdPhysics.CollisionAPI):
            _cubes.append(np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_pr), float).T*np.r_[[1, 1, 1, 1]][None]*1.0)
            _cubes[-1] = _cubes[-1] @ np.diag([float(UsdGeom.Cube(_pr).GetSizeAttr().Get())]*3 + [1.0])
    _mh = []
    _mT = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(st.GetPrimAtPath("/World/mug")), float).T
    _mTn = tn(mugv.get_transforms()).reshape(-1, 7)[0]
    for _pr in Usd.PrimRange(st.GetPrimAtPath("/World/mug")):
        if _pr.IsA(UsdGeom.Mesh) and _pr.HasAPI(UsdPhysics.CollisionAPI):
            _M = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_pr), float).T; _Q = np.array(UsdGeom.Mesh(_pr).GetPointsAttr().Get(), float)
            _W = (_M @ np.c_[_Q, np.ones(len(_Q))].T).T[:, :3]; _W += (_mTn[:3] - _mT[:3, 3]); _mh.append(_W)
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_scene.npz", P0=P0, tri=TRI, cubes=np.array(_cubes), mug_hulls=np.array(_mh, dtype=object), G=G, box_min=BOX_MIN, box_max=BOX_MAX, floor=float(P0[:, 2].min()))
    P("settle dump: %d box cubes, %d mug collision meshes" % (len(_cubes), len(_mh))); LOG.close(); app.close(); sys.exit(0)
cx_, cy_ = 0.5*(BOX_MIN[0] + BOX_MAX[0]), 0.5*(BOX_MIN[1] + BOX_MAX[1]); FLOOR = float(P0[:, 2].min())
_A, _B, _C = (P0[TRI[:, k]] for k in range(3)); _N = np.cross(_B - _A, _C - _A); _vn = np.zeros_like(P0)
for k in range(3): np.add.at(_vn, TRI[:, k], _N)
_vn /= np.linalg.norm(_vn, axis=1, keepdims=True) + 1e-12
sides = {"j0": (np.arange(G), G), "j1": ((G - 1)*G + np.arange(G), -G), "i0": (np.arange(G)*G, 1), "i1": (np.arange(G)*G + G - 1, -1)}   # edge vertices, step toward the grid centre (toward the flap's fold)
_mp = []
for _pr in Usd.PrimRange(st.GetPrimAtPath("/World/mug")):
    if _pr.IsA(UsdGeom.Mesh):
        _M = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_pr), float).T; _Q = np.array(UsdGeom.Mesh(_pr).GetPointsAttr().Get(), float)
        _mp.append((_M @ np.c_[_Q, np.ones(len(_Q))].T).T[:, :3])
MUGPTS = np.vstack(_mp) + (MUG0 - np.array(UsdGeom.XformCache().GetLocalToWorldTransform(st.GetPrimAtPath("/World/mug")).ExtractTranslation()))   # settled mug pose
from scipy.spatial import cKDTree as _KD
MUGKD = _KD(MUGPTS)
P("mug collision points:", len(MUGPTS), "bbox", MUGPTS.min(0).round(3).tolist(), MUGPTS.max(0).round(3).tolist())
cands = []; DIAG = []
for nm, (ev, stp) in sides.items():
    for v in ev[4:-4]:
        v = int(v); w = v + 3*stp
        d = P0[w] - P0[v]
        if np.linalg.norm(d) < 1e-4: continue
        d /= np.linalg.norm(d)
        if d[2] > -0.3: DIAG.append((float(P0[v, 2]), nm, v, round(float(d[2]), 2), -1, -1, -1, None)); continue   # the flap must run DOWN from its free edge toward its fold
        c = _vn[v] - d*(_vn[v] @ d); c /= np.linalg.norm(c) + 1e-12
        tip = P0[v] + d*a.straddle
        x_ = np.cross(c, d); R = np.c_[x_, c, d]
        L = (np.linalg.inv(R) @ (P0 - tip).T).T          # wrap in the grasp frame (origin at the fingertip centre; z = approach)
        pad = (np.abs(L[:, 0]) <= 0.0105) & (L[:, 2] <= 0.0) & (L[:, 2] >= -0.08)
        inner = int((pad & (np.abs(L[:, 1]) <= 0.010)).sum()); body = int((pad & (np.abs(L[:, 1]) > 0.012) & (np.abs(L[:, 1]) < 0.062)).sum())
        ang = math.degrees(math.acos(min(1.0, abs(float(_vn[v] @ c)))))
        fb = [tip + R @ np.array([xx, sg*yy, zz]) for sg in (-1, 1) for yy in (0.036, 0.048, 0.060) for xx in (-0.01, 0.01) for zz in (0.0, -0.02, -0.04, -0.06, -0.08)]   # finger-body volume samples
        mugclear = float(MUGKD.query(np.array(fb))[0].min())
        inwall = all((BOX_MIN[0] + 0.004 < q[0] < BOX_MAX[0] - 0.004 and BOX_MIN[1] + 0.004 < q[1] < BOX_MAX[1] - 0.004) or q[2] > BOX_TOP + 0.005 for q in fb)
        DIAG.append((float(P0[v, 2]), nm, v, round(float(d[2]), 2), inner, body, round(ang), inwall, round(mugclear*1000)))
        if inner >= 3 and body <= a.body_max and ang < 35 and inwall and mugclear > 0.008 and tip[2] > FLOOR + 0.04:
            cands.append((float(P0[v, 2]) - 0.01*body, v, nm, stp, d, c, tip, inner, body, ang))
DIAG.sort(key=lambda t: -t[0]); P("edge candidates (z, side, v, d_z, in-pad, near-body, normal-angle, fingers-inside-walls, mug clearance mm), top 12:", DIAG[:12]); P("candidates passing all gates:", len(cands))
P("per side d_z range:", {k: (round(min(t[3] for t in DIAG if t[1] == k), 2), round(max(t[3] for t in DIAG if t[1] == k), 2)) for k in sides})
if not cands and not a.sweep_file:
    P("NO pinchable flap edge (gates: >=3 in pad band, finger body clear, normal angle < 35 deg, fingers inside the walls)")
    REC["result"] = dict(passed=False, reason="no pinchable flap edge"); json.dump(REC, open(OUTP, "w"), indent=1, default=float); LOG.close(); app.close(); sys.exit(2)
if a.sweep_file:                      # use a collision-free pose found by grasp_feasibility_sweep.py (re-anchored on this run's settled wrap)
    _b = json.load(open(a.sweep_file))["feasible_examples"][a.sweep_idx]
    vg = int(_b["v"]); side = _b["edge"]; stp = {"j0": G, "j1": -G, "i0": 1, "i1": -1}[side]
    dax = np.array(_b["approach"], float); cax = np.array(_b["closing"], float); tip_grasp = P0[vg] + dax*float(_b["straddle"]); n_in, n_body, ang0 = _b["n_pad"], _b["plough"], 0
    P("using sweep pose #%d: %s" % (a.sweep_idx, _b))
else:
    if not cands:
        P("NO pinchable flap edge"); REC["result"] = dict(passed=False, reason="no pinchable flap edge"); json.dump(REC, open(OUTP, "w"), indent=1, default=float); LOG.close(); app.close(); sys.exit(2)
    cands.sort(key=lambda t: -t[0])
    _, vg, side, stp, dax, cax, tip_grasp, n_in, n_body, ang0 = cands[a.cand]
# fold axis of that flap: along the nearest wall, through the flap at line-hinge height
foldv = vg
while P0[foldv, 2] > FLOOR + a.fold_h and 0 <= foldv + stp < G*G: foldv += stp
hpt = P0[foldv].copy(); outn = np.r_[(hpt - np.array([cx_, cy_, 0]))[:2], 0.0]
outn = np.array([np.sign(outn[0]), 0, 0]) if abs(outn[0])/(hx_ := 0.5*(BOX_MAX[0] - BOX_MIN[0])) > abs(outn[1])/(0.5*(BOX_MAX[1] - BOX_MIN[1])) else np.array([0, np.sign(outn[1]), 0])
fax = np.cross([0, 0, 1.0], outn)                    # horizontal, along that wall
P("flap %s: grasp v%d (%d in pad band, %d near finger bodies, normal %.0f deg), fingertip %s, approach %s, closing %s; fold pivot %s (v%d), outward %s"
  % (side, vg, n_in, n_body, ang0, tip_grasp.round(4).tolist(), dax.round(3).tolist(), cax.round(3).tolist(), hpt.round(4).tolist(), foldv, outn.tolist()))
if a.flip_c: cax = -cax
Rg = np.c_[np.cross(cax, dax), cax, dax]
T_hi = hand_pose_for_tip(tip_grasp - dax*0.12, Rg)
err = go(T_hi, speed=0.25, settle=0.5, phase="approach_high")
if err[1] > 5.0:
    Rg = np.c_[np.cross(-cax, dax), -cax, dax]; T_hi = hand_pose_for_tip(tip_grasp - dax*0.12, Rg); err = go(T_hi, speed=0.25, settle=0.5, phase="approach_high")
event("above", err_mm_deg=err)
T_g = hand_pose_for_tip(tip_grasp, Rg)
if a.diag_mug_off_at_grasp:      # diagnostic only: disable mug collision to see whether the mug blocks the hand
    for _pr in Usd.PrimRange(st.GetPrimAtPath("/World/mug")):
        if _pr.HasAPI(UsdPhysics.CollisionAPI): UsdPhysics.CollisionAPI(_pr).GetCollisionEnabledAttr().Set(False)
    P("DIAGNOSTIC: mug collision disabled before the insertion")
err = go(T_g, speed=0.04, settle=0.5, phase="insert"); event("at_grasp", err_mm_deg=err)
STATE["phase"] = "close"; fingers(a.close_q_mm, 0.6); step(int(0.5/DT), T_g)
Pc = sheet_pts(); Tc = hand_T(); qc = qpos()
Lc = (np.linalg.inv(Tc) @ np.c_[Pc, np.ones(len(Pc))].T).T[:, :3]; face = qc[IF[0]] - QOFF
grip = np.where((np.abs(Lc[:, 0]) <= 0.0105) & (np.abs(Lc[:, 1]) <= face + 0.0065) & (Lc[:, 2] >= TIP - 0.08) & (Lc[:, 2] <= TIP))[0]
event("closed", pad_gap_mm=round(float((qc[IF[0]] + qc[IF[1]] - 2*QOFF)*1000), 2), n_grip=len(grip))
GL0 = Lc[grip]; GRIP.update(idx=grip, L0=GL0.copy())
# ---- open the flap: the fingertip swings about the fold axis toward the wall, the hand turns with the flap
edge_set = sides[side][0][4:-4]
E_out0 = float((P0[edge_set] @ outn).mean())
def Rax(ax, an):
    K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + math.sin(an)*K + (1 - math.cos(an))*K @ K
sgn = 1.0 if (Rax(fax, 0.3) @ (tip_grasp - hpt)) @ outn > (tip_grasp - hpt) @ outn else -1.0
STATE["phase"] = "lift"
if a.pull:       # unwrap: pull the flap edge back out along the pads, then up off the mug (load stays along the pads)
    T_b = hand_pose_for_tip(tip_grasp - dax*a.pull_back, Rg); go(T_b, speed=0.03, settle=0.2, phase="lift")
    T_mv = hand_pose_for_tip(tip_grasp - dax*a.pull_back + np.array([0, 0, a.pull_up]), Rg); go(T_mv, speed=0.04, settle=0.3, phase="move")
else:
    n_ = int(a.swing_s/DT); th = math.radians(a.swing_deg)
    for k in range(1, n_ + 1):
        tau = k/n_; s_ = 10*tau**3 - 15*tau**4 + 6*tau**5; Rk = Rax(fax, sgn*th*s_)
        step(1, hand_pose_for_tip(hpt + Rk @ (tip_grasp - hpt), Rk @ Rg))
    T_mv = hand_pose_for_tip(hpt + Rax(fax, sgn*th) @ (tip_grasp - hpt), Rax(fax, sgn*th) @ Rg)
    step(int(0.3/DT), T_mv)
err = (float(np.linalg.norm(hand_T()[:3, 3] - T_mv[:3, 3])*1000), 0.0)
event("lifted", err_mm_deg=err); event("moved", err_mm_deg=err)
P_h0 = sheet_pts(); T_h0 = hand_T()
STATE["phase"] = "hold"; step(int(a.hold/DT), T_mv)
P_h1 = sheet_pts(); T_h1 = hand_T()
def rel(Pn, T): return (np.linalg.inv(T) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]
slip_hold = float(np.linalg.norm(rel(P_h1, T_h1)[grip] - rel(P_h0, T_h0)[grip], axis=1).max()*1000) if len(grip) else float("nan")
_La = rel(P_h1, T_h1); _qh = qpos(); _face_h = _qh[IF[0]] - QOFF
n_clamped = int(((np.abs(_La[:, 0]) <= 0.0105) & (np.abs(_La[:, 1]) <= _face_h + 0.0065) & (_La[:, 2] >= TIP - 0.08) & (_La[:, 2] <= TIP)).sum())
edge_disp = float((P_h1[edge_set] @ outn).mean() - E_out0)*1000
_ge = P_h1[edge_set] - P0[edge_set]; edge_move = float(np.linalg.norm(_ge.mean(0)))*1000; edge_rise = float(_ge[:, 2].mean())*1000
grip_move = float(np.linalg.norm((P_h1[grip] - Pc[grip]).mean(0)))*1000 if len(grip) else 0.0
if a.pull: edge_disp = grip_move           # pull mode: B3 = how far the grasped flap edge was moved
mug_mv = float(np.linalg.norm(mug_p() - MUG0))*1000
stretch = float((np.linalg.norm(P_h1[EDGES[:, 0]] - P_h1[EDGES[:, 1]], axis=1)/REST_LEN).max())
event("held", flap_edge_toward_wall_mm=round(edge_disp, 1), slip_hold_mm=round(slip_hold, 2), clamped=n_clamped, mug_moved_mm=round(mug_mv, 2), max_edge_stretch=round(stretch, 3))
STATE["phase"] = "release"; fingers(40.0, 0.5); step(int(0.3/DT), T_mv)
T_back = T_mv.copy(); T_back[:3, 3] -= T_mv[:3, 2]*0.10
go(T_back, speed=0.10, settle=0.2, phase="release"); step(int(1.5/DT), T_back)
P_r = sheet_pts()
springback = float((P_h1[edge_set] @ outn).mean() - (P_r[edge_set] @ outn).mean())*1000
nan = bool(np.isnan(P_h1).any() or np.isnan(P_r).any())
_ik_bad = err[0] > 5.0
crit = dict(c0_ik_ok=not _ik_bad, cB1_clamped=n_clamped >= 3, cB2_hold_slip=slip_hold < 5.0, cB3_flap_opened=edge_disp >= 60.0, cB4_mug=mug_mv < 10.0, cB5_no_nan_stretch=(not nan and stretch < 1.2))
R = dict(passed=all(crit.values()), criteria=crit, mode=("pull" if a.pull else "swing"), grasped_edge_moved_mm=round(grip_move, 1), edge_mean_move_mm=round(edge_move, 1), edge_mean_rise_mm=round(edge_rise, 1), flap=side, grasp_vertex=vg, n_grip=len(grip), clamped_at_hold=n_clamped, slip_hold_mm=round(slip_hold, 2),
         lift_reseat_max_mm=round(GRIP.get("slip_max", float("nan")), 2), flap_edge_toward_wall_mm=round(edge_disp, 1), mug_moved_mm=round(mug_mv, 2),
         springback_after_release_mm=round(springback, 1), max_edge_stretch=round(stretch, 3), nan=nan, swing_deg=a.swing_deg, pad_gap_hold_mm=round(float((_qh[IF[0]] + _qh[IF[1]] - 2*QOFF)*1000), 2))
REC["result"] = R; REC["grip_trace_hand_frame_mm"] = GRIP.get("trace", [])
P("RESULT", json.dumps(R))
json.dump(REC, open(OUTP, "w"), indent=1, default=float)
np.savez_compressed(os.path.splitext(OUTP)[0] + ".npz", P0=P0, Pc=Pc, P_h1=P_h1, P_r=P_r, tri=TRI, T_close=Tc, T_hold=T_h1, grip=grip)
if RAW is not None: RAW.close(); P("video", a.video)
LOG.close()
app.close()
