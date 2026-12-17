"""fr3_sheet_task.py — pure-physics grasp of a bubble-wrap sheet with the real right FR3 arm (Isaac Sim 6.0.1).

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
ap.add_argument("--lift", type=float, default=0.30); ap.add_argument("--move", type=float, default=0.15)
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
ap.add_argument("--export_override", default="", help="dir: write the scene edits as an override layer (physgrip_override.usda) + a top layer that sublayers the base scene by relative path, then exit")
ap.add_argument("--base_rel", default="../assets/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd")
ap.add_argument("--export_usd", default="", help="save the edited scene (lids closed, kinematic carton, bubble sheet) as a flattened USD and exit")
ap.add_argument("--finger_mu", type=float, default=-1.0, help="diagnostic: override the finger contact material friction (/World/ContactPhysics/Material)")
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
if a.export_override: st.SetEditTarget(Usd.EditTarget(st.GetSessionLayer()))      # every scene edit goes to the session layer
DT = 1.0/a.hz
RA = "/World/FrankaDualARM_with_WorkTable/RightARM"; B = RA + "/Geometry/base"; HAND = B + "/panda_hand"
LF, RF = B + "/panda_leftfinger", B + "/panda_rightfinger"
TIP = 0.1574; FACE0 = 0.0344; QOFF = 0.040 - FACE0       # fingertip along hand +z; inner pad face |y| = q - QOFF
TABLE_Z = 0.8335
# ---------------------------------------------------------------- scene edits
for p in ("/World/plate", "/World/sheet_vis"): st.GetPrimAtPath(p).SetActive(False)   # in-box volwrap: not part of this task
for nm in ("fxp", "fxn", "fyp", "fyn"): st.GetPrimAtPath("/World/Box/crease_" + nm).SetActive(False)
for p in ("/World/Box/base", "/World/Box/fxp", "/World/Box/fxn", "/World/Box/fyp", "/World/Box/fyn"):
    UsdPhysics.RigidBodyAPI(st.GetPrimAtPath(p)).CreateKinematicEnabledAttr(True)
def _M44(pr): return np.array(UsdGeom.XformCache().GetLocalToWorldTransform(pr), float).T
def _gfm(M): return Gf.Matrix4d(*[float(x) for x in np.asarray(M).T.ravel()])
def _rot(ax, ang):
    ax = np.asarray(ax, float)/np.linalg.norm(ax); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    return np.eye(3) + math.sin(ang)*K + (1 - math.cos(ang))*K @ K
_info = json.load(open(os.path.join(os.path.dirname(a.usd), "scene_info.json")))
for L_ in _info["lids"]:
    if abs(L_["deg"]) < 1e-6: continue
    pr = st.GetPrimAtPath("/World/Box/" + L_["nm"]); best = None
    for sg in (1, -1):
        T = np.eye(4); R3 = _rot(L_["ax"], sg*math.radians(L_["deg"])); h = np.array(L_["h"]); T[:3, :3] = R3; T[:3, 3] = h - R3 @ h
        Wn = T @ _M44(pr); par = _M44(pr.GetParent()); loc = np.linalg.inv(par) @ Wn
        xf = UsdGeom.Xformable(pr); xf.ClearXformOpOrder(); xf.AddTransformOp().Set(_gfm(loc))
        zmax = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(pr).ComputeAlignedRange().GetMax()[2]
        if best is None or zmax < best[0]: best = (zmax, loc)
        xf.ClearXformOpOrder(); xf.AddTransformOp().Set(_gfm(np.linalg.inv(par) @ (np.linalg.inv(T) @ Wn)))   # undo
    UsdGeom.Xformable(pr).ClearXformOpOrder(); UsdGeom.Xformable(pr).AddTransformOp().Set(_gfm(best[1]))
    print("[T] closed lid %s (was %.0f deg): top z %.4f" % (L_["nm"], L_["deg"], best[0]), flush=True)
bc = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"])
_rb = bc.ComputeWorldBound(st.GetPrimAtPath("/World/Box")).ComputeAlignedRange()
BOX_MIN, BOX_MAX = np.array(_rb.GetMin()), np.array(_rb.GetMax()); BOX_TOP = float(BOX_MAX[2])
P("carton bbox", BOX_MIN.round(4).tolist(), BOX_MAX.round(4).tolist())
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
# ---------------------------------------------------------------- bubble-wrap sheet (surface deformable)
rng = np.random.default_rng(a.seed)
dxy = rng.uniform(-0.005, 0.005, 2) if a.seed > 0 else np.zeros(2); dyaw = math.radians(rng.uniform(-3, 3)) if a.seed > 0 else 0.0
L = (a.n - 1)*a.grid_mm*1e-3
# task frame: OUT = direction the sheet overhangs, TAN = along the overhanging edge (TAN = OUT x z)
OUT = {"y": np.array([0.0, 1.0, 0.0]), "x": np.array([1.0, 0.0, 0.0]), "-x": np.array([-1.0, 0.0, 0.0])}[a.out_dir]; TAN = np.cross(OUT, [0, 0, 1.0])
_corn = np.array([[x, y, 0] for x in (BOX_MIN[0], BOX_MAX[0]) for y in (BOX_MIN[1], BOX_MAX[1])])
BOX_EDGE = float((_corn @ OUT).max()); BOX_TC = float(0.5*((_corn @ TAN).min() + (_corn @ TAN).max()))
o_edge = BOX_EDGE + a.overhang
z0 = BOX_TOP + a.ro + 0.001
u = np.linspace(-L/2, L/2, a.n)
G2 = np.array([[t, o] for o in u for t in u]); cR = np.array([[math.cos(dyaw), -math.sin(dyaw)], [math.sin(dyaw), math.cos(dyaw)]])
G2 = G2 @ cR.T + np.array([BOX_TC + dxy[0], o_edge - L/2 + dxy[1]])            # (tangent, out) coordinates; grid rows run along OUT
PTS0 = G2[:, 0:1]*TAN[None] + G2[:, 1:2]*OUT[None]; PTS0[:, 2] = z0
y_edge = o_edge
TRI = []
for j in range(a.n - 1):
    for i in range(a.n - 1):
        v0, v1, v2, v3 = j*a.n + i, j*a.n + i + 1, (j + 1)*a.n + i, (j + 1)*a.n + i + 1
        TRI += [(v0, v1, v3), (v0, v3, v2)]
TRI = np.array(TRI, int)
EDGES = np.unique(np.sort(np.r_[TRI[:, [0, 1]], TRI[:, [1, 2]], TRI[:, [0, 2]]], axis=1), axis=0)
REST_LEN = np.linalg.norm(PTS0[EDGES[:, 0]] - PTS0[EDGES[:, 1]], axis=1)
SH = "/World/bubble_sheet"; mm = UsdGeom.Mesh.Define(st, SH); sp = mm.GetPrim()
v3 = lambda X: Vt.Vec3fArray([Gf.Vec3f(*map(float, q)) for q in X])
mm.GetPointsAttr().Set(v3(PTS0)); mm.GetFaceVertexCountsAttr().Set(Vt.IntArray([3]*len(TRI))); mm.GetFaceVertexIndicesAttr().Set(Vt.IntArray([int(i) for i in TRI.ravel()]))
for api in ("OmniPhysicsDeformableBodyAPI", "OmniPhysicsSurfaceDeformableSimAPI", "PhysicsCollisionAPI", "MaterialBindingAPI", "PhysxSurfaceDeformableBodyAPI", "PhysxCollisionAPI"): sp.ApplyAPI(api)
sp.CreateAttribute("omniphysics:restShapePoints", Sdf.ValueTypeNames.Point3fArray).Set(v3(PTS0))
sp.CreateAttribute("omniphysics:restTriVtxIndices", Sdf.ValueTypeNames.Int3Array).Set(Vt.Vec3iArray([Gf.Vec3i(*map(int, t)) for t in TRI]))
MAXVEL = a.maxvel if a.maxvel > 0 else a.co*a.hz
for k_, ty, v_ in (("physxCollision:contactOffset", Sdf.ValueTypeNames.Float, a.co), ("physxCollision:restOffset", Sdf.ValueTypeNames.Float, a.ro),
                   ("physxDeformableBody:selfCollision", Sdf.ValueTypeNames.Bool, bool(a.selfcol)), ("physxDeformableBody:selfCollisionFilterDistance", Sdf.ValueTypeNames.Float, a.selfcol_filt),
                   ("physxDeformableBody:solverPositionIterationCount", Sdf.ValueTypeNames.UInt, a.iters), ("physxDeformableBody:linearDamping", Sdf.ValueTypeNames.Float, a.lin_damp),
                   ("physxDeformableBody:maxDepenetrationVelocity", Sdf.ValueTypeNames.Float, 0.5), ("physxDeformableBody:maxLinearVelocity", Sdf.ValueTypeNames.Float, MAXVEL),
                   ("physxDeformableBody:collisionIterationMultiplier", Sdf.ValueTypeNames.UInt, 2), ("physxDeformableBody:collisionPairUpdateFrequency", Sdf.ValueTypeNames.UInt, 2)):
    sp.CreateAttribute(k_, ty).Set(v_)
m = UsdShade.Material.Define(st, "/World/bubble_sheet_mat").GetPrim()
for api in ("OmniPhysicsBaseMaterialAPI", "OmniPhysicsDeformableMaterialAPI", "OmniPhysicsSurfaceDeformableMaterialAPI", "PhysxSurfaceDeformableMaterialAPI"): m.ApplyAPI(api)
for k_, v_ in (("omniphysics:youngsModulus", a.young), ("omniphysics:poissonsRatio", a.poisson), ("omniphysics:density", a.density),
               ("omniphysics:dynamicFriction", a.fric), ("omniphysics:staticFriction", a.fric), ("omniphysics:surfaceThickness", a.thick),
               ("omniphysics:surfaceBendStiffness", a.bend), ("physxDeformableMaterial:bendDamping", 0.85), ("physxDeformableMaterial:elasticityDamping", 0.85)):
    m.CreateAttribute(k_, Sdf.ValueTypeNames.Float).Set(float(v_))
UsdShade.MaterialBindingAPI.Apply(sp).Bind(UsdShade.Material(m), UsdShade.Tokens.weakerThanDescendants, "physics")
UsdGeom.Imageable(sp).CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)        # drawn by a synced visual copy (GPU pipeline does not write points back)
MASS = a.density*a.thick*L*L
P("sheet: %dx%d nodes, %.0f mm, %.1f g, E %.0f, bend %.2f, thick %.1f mm, ro/co %.1f/%.1f mm, maxvel %.2f m/s, selfcol %d, edge y %.4f, seed %d (dxy %s mm, yaw %.2f deg)"
  % (a.n, a.n, L*1000, MASS*1000, a.young, a.bend, a.thick*1000, a.ro*1000, a.co*1000, MAXVEL, a.selfcol, y_edge + dxy[1], a.seed, (dxy*1000).round(2).tolist(), math.degrees(dyaw)))
if a.export_override:
    UsdGeom.Imageable(sp).CreateVisibilityAttr().Set(UsdGeom.Tokens.inherited)
    od = os.path.abspath(a.export_override); os.makedirs(od, exist_ok=True)
    st.GetSessionLayer().Export(os.path.join(od, "physgrip_override.usda"))
    top = Sdf.Layer.CreateNew(os.path.join(od, "fr3_bubblewrap_task.usda")); top.subLayerPaths.append("./physgrip_override.usda"); top.subLayerPaths.append(a.base_rel)
    top.defaultPrim = "World"; top.Save()
    P("override layer ->", os.path.join(od, "physgrip_override.usda"), "| top layer ->", os.path.join(od, "fr3_bubblewrap_task.usda"), "| base:", a.base_rel)
    LOG.close(); app.close(); sys.exit(0)
if a.export_usd:
    _vis_tmp = UsdGeom.Imageable(sp); _vis_tmp.CreateVisibilityAttr().Set(UsdGeom.Tokens.inherited)      # the exported sheet is visible
    st.Export(os.path.abspath(a.export_usd))                                                  # flattened stage
    P("exported scene ->", os.path.abspath(a.export_usd)); LOG.close(); app.close(); sys.exit(0)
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
    _cams = {"y": (((1.05, -0.35, 1.55), (0.30, 0.15, 1.12)), ((1.15, 0.20, 1.18), (0.30, 0.18, 1.15))),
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
step(int(1.5/DT)); STATE["phase"] = "settle"
P0 = sheet_pts(); edge_rows = np.arange(a.n*(a.n - 1), a.n*a.n)        # last grid row = the overhanging edge (before yaw)
ec = edge_rows[a.n//2 - 3: a.n//2 + 3]
oo = lambda X: X @ OUT; tt_ = lambda X: X @ TAN
z_edge = float(P0[ec, 2].mean()); y_e = float(oo(P0[ec]).mean()); x_c = float(tt_(P0[ec]).mean())
P("settled: sheet z %.4f..%.4f, edge centre (tan %.4f, out %.4f, z %.4f), droop at edge %.1f mm, overhang dir %s" % (P0[:, 2].min(), P0[:, 2].max(), x_c, y_e, z_edge, (z0 - z_edge)*1000, a.out_dir))
event("settled", z_edge=round(z_edge, 4))
_prof = []
for jr in range(a.n - 1, -1, -1):
    rr = jr*a.n + np.arange(a.n//2 - 2, a.n//2 + 3); yy = float(oo(P0[rr]).mean())
    if yy < BOX_EDGE - 0.01: break
    _prof.append((round((yy - BOX_EDGE)*1000, 1), round((P0[rr, 2].mean() - BOX_TOP)*1000, 1)))
P("overhang profile (mm past carton edge, mm vs carton top):", _prof)
if a.settle_only: LOG.close(); app.close(); sys.exit(0)
# centre-line profile of the overhang (y past the carton, z) -> fingertip point on the sheet and local slope
_cl = []
for jr in range(a.n):
    rr = jr*a.n + np.arange(a.n//2 - 2, a.n//2 + 3); _cl.append((oo(P0[rr]).mean(), P0[rr, 2].mean(), tt_(P0[rr]).mean()))
_cl = np.array(sorted(_cl))
ty = max(y_e - a.bite, BOX_EDGE + a.tip_margin); tz = float(np.interp(ty, _cl[:, 0], _cl[:, 1])); tx = float(np.interp(ty, _cl[:, 0], _cl[:, 2]))
W3 = lambda t_, o_, z_: TAN*t_ + OUT*o_ + np.array([0, 0, z_])                  # task (tan, out, z) -> world
tip_grasp = W3(tx, ty, tz)
seg = (_cl[:, 0] >= ty - 0.005) & (_cl[:, 0] <= y_e + 0.002)
slope = float(np.polyfit(_cl[seg, 0], _cl[seg, 1], 1)[0]) if seg.sum() >= 2 and a.align else 0.0
P("fingertip target %s, sheet slope dz/dy %.3f (%.1f deg)" % (tip_grasp.round(4).tolist(), slope, math.degrees(math.atan(slope))))
_d = -OUT + np.array([0, 0, -slope]); _d /= np.linalg.norm(_d)                # approach: inward, following the sheet
_x = -TAN if a.flip else TAN.copy(); _y = np.cross(_d, _x)
Rg = np.c_[_x, _y, _d]                                                        # closing axis _y ~ sheet normal
if a.along:
    # pads along the edge: fingertip near the middle of the edge, hand on the +x side, approach -x
    ty = y_e - a.edge_in
    rowz = lambda yq, xq: float(np.interp(yq, _cl[:, 0], _cl[:, 1]))
    sg = 1.0 if a.along_sign >= 0 else -1.0
    x_lo = float(tt_(P0).min()) if sg > 0 else float(tt_(P0).max())
    tip_grasp = W3(x_c + sg*0.035, ty, rowz(ty, x_c))                           # fingers point sg*TAN, hand on the opposite side
    _d = sg*TAN; _y = np.array([0.0, 0.0, -1.0]) if a.flip else np.array([0.0, 0.0, 1.0]); _x = np.cross(_y, _d)
    Rg = np.c_[_x, _y, _d]
    back = sg*(float(tt_(tip_grasp)) - (x_lo - sg*0.03))                        # start with the fingertip 30 mm beyond the sheet corner
    P("ALONG-EDGE grasp: fingertip %s, closing plane %.1f mm in from the edge, insert %.0f mm along the edge" % (tip_grasp.round(4).tolist(), a.edge_in*1000, back*1000))
    T_pre = hand_pose_for_tip(tip_grasp - Rg[:, 2]*back, Rg)
    T_hi = hand_pose_for_tip(tip_grasp - Rg[:, 2]*back + np.array([0, 0, 0.10]), Rg)
else:
    T_pre = hand_pose_for_tip(tip_grasp - Rg[:, 2]*0.10, Rg)
    T_hi = hand_pose_for_tip(tip_grasp - Rg[:, 2]*0.10 + np.array([0, 0, 0.12]), Rg)
if a.ik_test:
    T0 = hand_T(); P("start hand", T0[:3, 3].round(3).tolist(), "R cols", T0[:3, :3].round(2).tolist())
    Tt = T0.copy(); Tt[2, 3] -= 0.10; P("test A: same orientation, 100 mm down ->", go(Tt, speed=0.1, settle=1.0))
    Tt2 = Tt.copy(); Tt2[1, 3] -= 0.08; P("test B: 80 mm -y ->", go(Tt2, speed=0.1, settle=1.0))
    P("test C: grasp orientation above ->", go(T_hi, speed=0.1, settle=1.5))
    sys.exit(0)
err = go(T_hi, speed=0.25, settle=0.5, phase="approach_high"); event("above", err_mm_deg=err)
err = go(T_pre, speed=0.15, settle=0.5, phase="approach"); event("pre_grasp", err_mm_deg=err)
T_g = hand_pose_for_tip(tip_grasp, Rg)
err = go(T_g, speed=0.05, settle=0.5, phase="insert"); event("at_grasp", err_mm_deg=err)
Pg = sheet_pts(); Th = hand_T()
Lh = (np.linalg.inv(Th) @ np.c_[Pg, np.ones(len(Pg))].T).T[:, :3]
between = np.where((np.abs(Lh[:, 0]) <= 0.006) & (np.abs(Lh[:, 1]) <= 0.034) & (Lh[:, 2] >= TIP - 0.08) & (Lh[:, 2] <= TIP))[0]
P("vertices between the open pads: %d" % len(between))
STATE["phase"] = "close"; fingers(a.close_q_mm, 0.6); step(int(0.5/DT), T_g)
Pc = sheet_pts(); Tc = hand_T(); qc = qpos()
Lc = (np.linalg.inv(Tc) @ np.c_[Pc, np.ones(len(Pc))].T).T[:, :3]
face = qc[IF[0]] - QOFF
grip = np.where((np.abs(Lc[:, 0]) <= 0.005) & (np.abs(Lc[:, 1]) <= face + 0.001) & (Lc[:, 2] >= TIP - 0.08) & (Lc[:, 2] <= TIP))[0]   # vertices actually clamped: pad footprint (10 mm wide) between the pad faces
grip_wide = np.where((np.abs(Lc[:, 0]) <= 0.010) & (np.abs(Lc[:, 1]) <= face + 0.004) & (Lc[:, 2] >= TIP - 0.08) & (Lc[:, 2] <= TIP + 0.003))[0]
pen = int(((np.abs(Lc[:, 0]) <= 0.005) & (np.abs(Lc[:, 1]) > face + 0.0005) & (np.abs(Lc[:, 1]) < face + 0.005) & (Lc[:, 2] >= TIP - 0.08) & (Lc[:, 2] <= TIP)).sum())
event("closed", n_grip_wide=len(grip_wide), pad_gap_mm=round(float((qc[IF[0]] + qc[IF[1]] - 2*QOFF)*1000), 2), n_grip=len(grip), n_inside_pads=pen)
GL0 = Lc[grip]; GRIP.update(idx=grip, L0=GL0.copy())
if a.peel:
    # one continuous arc (minimum-jerk timing): starts straight up, ends moving inward over the carton, so the sheet
    # peels off the lid from its edge instead of being dragged over the carton edge
    STATE["phase"] = "lift"
    p0 = T_g[:3, 3].copy(); arc_in = 0.12; tip0 = tip_grasp.copy(); Rg0 = T_g[:3, :3].copy()
    _pax = np.cross(Rg0[:, 2], [0, 0, -1.0]); _pax = _pax/np.linalg.norm(_pax) if np.linalg.norm(_pax) > 1e-6 else TAN.copy()
    def _Rax(ax, ang):
        K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + math.sin(ang)*K + (1 - math.cos(ang))*K @ K
    def arc(sv_):
        if a.pitch:      # fingertip follows the peel arc; the hand pitches so the approach axis turns toward straight down
            pt = tip0 - OUT*arc_in*(1 - math.cos(math.pi*sv_/2)) + np.array([0, 0, a.lift*math.sin(math.pi*sv_/2)])
            return hand_pose_for_tip(pt, _Rax(_pax, math.radians(a.pitch)*sv_) @ Rg0)
        p = p0.copy(); p -= OUT*arc_in*(1 - math.cos(math.pi*sv_/2)); p[2] += a.lift*math.sin(math.pi*sv_/2); T = T_g.copy(); T[:3, 3] = p; return T
    plen = sum(np.linalg.norm(arc((k + 1)/200)[:3, 3] - arc(k/200)[:3, 3]) for k in range(200))
    dur = plen/a.speed*1.5; n_ = int(dur/DT)
    for k in range(1, n_ + 1):
        tau = k/n_; sv_ = 10*tau**3 - 15*tau**4 + 6*tau**5
        step(1, arc(sv_))
    T_up = arc(1.0); step(int(0.3/DT), T_up)
    err = (float(np.linalg.norm(hand_T()[:3, 3] - T_up[:3, 3])*1000), 0.0)
else:
    T_up = T_g.copy(); T_up[2, 3] += a.lift
    err = go(T_up, speed=a.speed, settle=0.3, phase="lift")
event("lifted", err_mm_deg=err)
T_mv = T_up.copy(); T_mv[:3, 3] += OUT*a.move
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
clear_min = float(P_h1[:, 2].min() - BOX_TOP)
stretch = float((np.linalg.norm(P_h1[EDGES[:, 0]] - P_h1[EDGES[:, 1]], axis=1)/REST_LEN).max())
event("held", min_z_above_carton_top_mm=round(clear_min*1000, 1), slip_hold_mm=round(slip_hold, 2), slip_since_close_mm=round(slip_total, 2), max_edge_stretch=round(stretch, 3))
STATE["phase"] = "release"; fingers(40.0, 0.5); step(int(0.3/DT), T_mv)
T_back = T_mv.copy(); T_back[:3, 3] -= T_mv[:3, 2]*0.10                       # withdraw along the approach axis so the hook fingers slide out
go(T_back, speed=0.10, settle=0.2, phase="release"); step(int(1.5/DT), T_back)
P_r = sheet_pts()
drop = float((P_h1[grip, 2] - P_r[grip, 2]).mean()*1000) if len(grip) else float("nan")
Lr = rel(P_r, hand_T()); still = int(((np.abs(Lr[:, 0]) <= 0.06) & (np.abs(Lr[:, 1]) <= 0.045) & (Lr[:, 2] >= TIP - 0.10) & (Lr[:, 2] <= TIP + 0.01)).sum())   # any sheet vertex still around the fingers
fell = float((P_h1[:, 2].mean() - P_r[:, 2].mean())*1000)
event("released", grip_drop_mm=round(drop, 1), verts_left_near_fingers=still, sheet_mean_drop_mm=round(fell, 1))
nan = bool(np.isnan(P_r).any() or np.isnan(P_h1).any())
moved = float(np.linalg.norm(T_h1[:3, 3] - REC["events"]["closed"]["hand"]))*1000 if "closed" in REC["events"] else 0.0
crit = dict(c1_clear=clear_min > 0.005, c2_hold_slip=(slip_hold < 5.0 and n_clamped >= 3), c3_moved=(moved >= 100.0 and clear_min > 0.005),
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
