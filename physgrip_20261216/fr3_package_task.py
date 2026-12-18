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
ap.add_argument("--ik_test", type=int, default=0); ap.add_argument("--settle_only", type=int, default=0); ap.add_argument("--tip_margin", type=float, default=0.020); ap.add_argument("--align", type=int, default=1); ap.add_argument("--flip", type=int, default=-1, help="-1 = auto (0 for --pouch, 1 otherwise); 1 = grasp frame rotated 180 deg about the approach axis (equivalent for a parallel gripper; avoids the joint-7 limit)")
ap.add_argument("--out_dir", default="y", choices=["y", "x", "-x", "pouch"], help="pouch = cameras for the package task; else carton side the sheet overhangs: y (+y face), x (+x face) or -x (-x face, robot side)")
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
ap.add_argument("--pouch", type=int, default=0, help="1 = wrapped start state authored as a sling/pouch of the same wrap material: mug upright on the sheet, both sides of the sheet rise along the mug and close above the rim into two parallel upright walls (rest shape = this shape, like the shipped wrap which keeps its liner shape with restShapeDefault)")
ap.add_argument("--pouch_h", type=float, default=0.007, help="pouch sheet grid spacing (m)"); ap.add_argument("--pouch_lx", type=float, default=0.18, help="pouch sheet length along the open (x) direction (m)")
ap.add_argument("--pouch_gap", type=float, default=0.015, help="half gap between the two upright walls above the mug (m)"); ap.add_argument("--pouch_neck", type=float, default=0.030, help="height above the mug top where the walls become parallel (m)")
ap.add_argument("--pouch_wall", type=float, default=0.045, help="parallel wall height above the neck (m)"); ap.add_argument("--pouch_side", type=float, default=0.006, help="clearance between the sheet side walls and the mug body (m)")
ap.add_argument("--pouch_end_rise", type=float, default=0.0, help="boat-shaped pouch: the sheet rises by this much (m) toward both open ends, so the mug cannot slide out along the open direction"); ap.add_argument("--pouch_end_y0", type=float, default=0.055, help="distance from the mug axis where the end rise starts (m)")
ap.add_argument("--pouch_lie", type=int, default=0, help="1 = mug lies on its side in the pouch, cup axis along the open direction, handle up (like the shipped pack; removes the tip-over mode)")
ap.add_argument("--tip_above", type=float, default=0.035, help="pouch_axis x: fingertip height above the mug top (m)")
ap.add_argument("--pouch_axis", default="y", choices=["x", "y"], help="open direction of the pouch. y: walls face +-x, the hand enters horizontally from the +y open end (the arm side), closing along x")
ap.add_argument("--approach_pitch", type=float, default=0.0, help="pouch side entry: approach direction pitched this many degrees below horizontal within the wall plane (0 = horizontal from +y, 90 = straight down); fingers come over the wall tops instead of pushing the walls")
ap.add_argument("--grip_below_top", type=float, default=0.012, help="pouch_axis y: pad centre height below the settled wall top (m)")
ap.add_argument("--twist_deg", type=float, default=0.0, help="after closing, rotate the hand about its approach axis (through the pad centre) by this angle: the gripped wrap winds round the pads (capstan friction, like twisting a bag neck)"); ap.add_argument("--twist_speed", type=float, default=45.0, help="deg/s")
ap.add_argument("--drape", type=int, default=0, help="criterion-6 wrap test: a FLAT sheet of the same material (flat rest shape) is dropped onto the upright mug and settles; conformity is measured; no robot motion"); ap.add_argument("--drape_size", type=float, default=0.30); ap.add_argument("--drape_h", type=float, default=0.030)
ap.add_argument("--maxdepen", type=float, default=0.5, help="wrap physxDeformableBody:maxDepenetrationVelocity (m/s); scene original 0.5")
ap.add_argument("--mug_mass", type=float, default=-1.0, help="DIAGNOSTIC: override the mug mass (kg) to measure the pinch capacity; such runs never pass")
ap.add_argument("--pkg_move", type=float, default=0.0, help="after the hold, carry the package this far along --move_dir (m), then lower it onto the support and release"); ap.add_argument("--move_dir", default="-x", choices=["x", "-x", "y", "-y"])  # move direction
ap.add_argument("--lift_speed", type=float, default=0.04); ap.add_argument("--hold_eval", type=float, default=0.0, help=">0: cC2 is evaluated over the last hold_eval s of the hold (full-hold numbers still reported)"); ap.add_argument("--settle_rest", type=int, default=0, help="1: pouch settle runs until wrap vmax < 2 mm/s and mug < 2 mm/s, < 1 deg/s (min --settle, max 10 s)")
ap.add_argument("--ctrl_nowrap", type=int, default=0, help="CONTROL: send the wrap far away so the gripper meets the bare mug (contact-sensor positive control)")
ap.add_argument("--insert_speed", type=float, default=0.02); ap.add_argument("--fing_thr", type=float, default=0.05, help="max finger/hand-mug PhysX contact force (N) allowed")
ap.add_argument("--video", default=""); ap.add_argument("--out", required=True)
a = ap.parse_args()
if a.flip < 0: a.flip = 0 if a.pouch else 1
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
GX = GY = G
if a.pouch:
    # mug geometry (mug body frame) and the support
    _mg = st.GetPrimAtPath("/World/mug"); _mM0 = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_mg), float).T
    _gq = st.GetPrimAtPath("/World/mug/geo"); _gM = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_gq), float).T
    _gQ = np.array(UsdGeom.Mesh(_gq).GetPointsAttr().Get(), float); _ML = (np.linalg.inv(_mM0) @ (_gM @ np.c_[_gQ, np.ones(len(_gQ))].T)).T[:, :3]
    _bd = _ML[:, 0] < _ML[:, 0].min() + 0.095; _C0 = 0.5*(_ML[_bd, 0].min() + _ML[_bd, 0].max()); _C2 = 0.5*(_ML[:, 2].min() + _ML[:, 2].max())
    _rb = np.hypot(_ML[_bd, 0] - _C0, _ML[_bd, 2] - _C2).max(); _Hm = _ML[:, 1].max() - _ML[:, 1].min()
    _bb = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(st.GetPrimAtPath("/World/Box")).ComputeAlignedRange()
    SUP_TOP = float(_bb.GetMax()[2]); _bc = 0.5*(np.array(_bb.GetMin()) + np.array(_bb.GetMax()))
    # upright mug: local1 (opening) -> +z, local0 (handle) -> +x, body axis at the carton-top centre
    Rm = np.c_[[1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]] if a.pouch_axis == "x" else np.c_[[0, -1.0, 0], [0, 0, 1.0], [-1.0, 0, 0]]   # columns = world images of local x (handle), y (opening), z
    if a.pouch_lie: Rm = np.c_[[0, 0, 1.0], [0, -1.0, 0], [1.0, 0, 0]] if a.pouch_axis == "y" else np.c_[[0, 0, 1.0], [-1.0, 0, 0], [0, -1.0, 0]]   # handle up, cup axis along the open direction
    z_sheet = SUP_TOP + a.ro + 0.0005; z_bot = z_sheet + a.ro + 0.001 + 0.001
    Tm = np.eye(4); Tm[:3, :3] = Rm; Tm[:3, 3] = np.array([_bc[0], _bc[1], 0.0]) - Rm @ np.array([_C0, 0.0, _C2]) ; Tm[2, 3] = z_bot - (Rm @ _ML.T).T[:, 2].min()
    if a.seed > 0:
        _rng = np.random.default_rng(a.seed); _dxy = _rng.uniform(-0.003, 0.003, 2); _dyaw = math.radians(_rng.uniform(-5.0, 5.0))
        _Rz = np.array([[math.cos(_dyaw), -math.sin(_dyaw), 0], [math.sin(_dyaw), math.cos(_dyaw), 0], [0, 0, 1.0]])
        _ax0 = Tm[:3, :3] @ np.array([_C0, 0.0, _C2]) + Tm[:3, 3]; Tm[:3, :3] = _Rz @ Tm[:3, :3]; Tm[:3, 3] = _ax0 - Tm[:3, :3] @ np.array([_C0, 0.0, _C2]) + np.r_[_dxy, 0.0]
        P("seed %d: mug placement perturbed by dx %.1f mm, dy %.1f mm, yaw %.1f deg" % (a.seed, _dxy[0]*1000, _dxy[1]*1000, math.degrees(_dyaw)))
    _mtop = z_bot + _Hm if not a.pouch_lie else float((Rm @ _ML.T).T[:, 2].max() - (Rm @ _ML.T).T[:, 2].min()) + z_bot   # lying: top = handle top
    # sheet cross-section (y-z), arc-length parametrised: bottom flat, side wall up the mug, inclined to the neck, parallel walls
    yw = _rb + a.pouch_side; segs = [((0.0, z_sheet), (yw, z_sheet)), ((yw, z_sheet), (yw, _mtop + 0.005)),
                                       ((yw, _mtop + 0.005), (a.pouch_gap, _mtop + a.pouch_neck)), ((a.pouch_gap, _mtop + a.pouch_neck), (a.pouch_gap, _mtop + a.pouch_neck + a.pouch_wall))]
    seglen = [math.hypot(b_[0] - a_[0], b_[1] - a_[1]) for a_, b_ in segs]; Ltot = sum(seglen)
    GY = 2*int(round(Ltot/a.pouch_h)) + 1; GX = int(round(a.pouch_lx/a.pouch_h)) + 1
    def prof(sarc):
        for (a_, b_), l_ in zip(segs, seglen):
            if sarc <= l_ + 1e-12: t_ = sarc/l_; return a_[0] + t_*(b_[0] - a_[0]), a_[1] + t_*(b_[1] - a_[1])
            sarc -= l_
        return segs[-1][1]
    PTS0 = np.zeros((GY, GX, 3)); hy = Ltot/((GY - 1)//2)
    for j in range(GY):
        sa = (j - (GY - 1)//2)*hy; yy, zz = prof(abs(sa)); yy = math.copysign(yy, sa) if sa != 0 else 0.0
        for i in range(GX):
            ll = (i - (GX - 1)/2)*a.pouch_h; hl = (GX - 1)/2*a.pouch_h
            _w = 1.0 if abs(sa) <= seglen[0] else max(0.0, 1.0 - (abs(sa) - seglen[0])/seglen[1])     # full rise on the bottom, fading to 0 at the top of the side wall (wall tops stay level)
            zz_ = zz + (_w*a.pouch_end_rise*(max(0.0, abs(ll) - a.pouch_end_y0)/max(1e-6, hl - a.pouch_end_y0))**2 if a.pouch_end_rise > 0 else 0.0)
            if a.pouch_axis == "x": PTS0[j, i] = (_bc[0] + ll, _bc[1] + yy, zz_)
            else: PTS0[j, i] = (_bc[0] + yy, _bc[1] + ll, zz_)
    PTS0 = PTS0.reshape(-1, 3)
    if a.drape:                                          # flat sheet above the mug, flat rest shape (no fold memory)
        GX = GY = int(round(a.drape_size/a.pouch_h)) + 1; hy = a.pouch_h; a.fold_memory = 0
        _mc = Tm[:3, 3] + Rm @ np.array([_C0, 0.0, _C2])
        PTS0 = np.array([[_mc[0] + (i - (GX - 1)/2)*a.pouch_h, _mc[1] + (j - (GY - 1)/2)*a.pouch_h, _mtop + a.drape_h] for j in range(GY) for i in range(GX)])
        P("DRAPE test: flat %dx%d sheet (%.0f mm, spacing %.1f mm) %.0f mm above the upright mug, flat rest shape (flatDefault), same material" % (GX, GY, a.drape_size*1000, a.pouch_h*1000, a.drape_h*1000))
    _par = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_mg.GetParent()), float).T
    UsdGeom.Xformable(_mg).GetOrderedXformOps()[0].Set(_gfm(np.linalg.inv(_par) @ Tm))
    POUCH = dict(mug_top=_mtop, wall_top=_mtop + a.pouch_neck + a.pouch_wall, neck=_mtop + a.pouch_neck, gap=a.pouch_gap, yw=yw, body_r=_rb, centre=_bc[:2].tolist())
    P(("POUCH start state: sheet %dx%d (spacing %.1f / %.1f mm, %.0f x %.0f mm), mug " + ("lying (handle up)" if a.pouch_lie else "upright") + " on the sheet (body r %.1f mm, height %.1f mm), open along %s, handle toward %s, side walls at |%s| %.1f mm, neck %.0f mm and wall top %.0f mm above the mug top, wall half-gap %.1f mm; end rise %.0f mm from %.0f mm")
      % (GY, GX, hy*1000, a.pouch_h*1000, Ltot*2000, a.pouch_lx*1000, _rb*1000, _Hm*1000, a.pouch_axis, "+x" if a.pouch_axis == "x" else "-y", "y" if a.pouch_axis == "x" else "x", yw*1000, a.pouch_neck*1000, (a.pouch_neck + a.pouch_wall)*1000, a.pouch_gap*1000, a.pouch_end_rise*1000, a.pouch_end_y0*1000))
G0 = G
if a.refine > 1 and not a.pouch:                                     # bilinear refinement of the structured grid (same surface, same material, finer vertex sampling)
    k_ = a.refine; G = (G0 - 1)*k_ + 1; Pg = PTS0.reshape(G0, G0, 3); Pn_ = np.zeros((G, G, 3))
    for jj in range(G):
        for ii in range(G):
            j0, i0 = min(jj//k_, G0 - 2), min(ii//k_, G0 - 2); v, u = jj/k_ - j0, ii/k_ - i0
            Pn_[jj, ii] = (1 - u)*(1 - v)*Pg[j0, i0] + u*(1 - v)*Pg[j0, i0 + 1] + (1 - u)*v*Pg[j0 + 1, i0] + u*v*Pg[j0 + 1, i0 + 1]
    PTS0 = Pn_.reshape(-1, 3)
if not a.pouch: GX = GY = G
TRI = []
for j in range(GY - 1):
    for i in range(GX - 1):
        v0, v1, v2, v3 = j*GX + i, j*GX + i + 1, (j + 1)*GX + i, (j + 1)*GX + i + 1
        TRI += [(v0, v1, v3), (v0, v3, v2)]
TRI = np.array(TRI, int); a.n = G
EDGES = np.unique(np.sort(np.r_[TRI[:, [0, 1]], TRI[:, [1, 2]], TRI[:, [0, 2]]], axis=1), axis=0)
REST_LEN = np.linalg.norm(PTS0[EDGES[:, 0]] - PTS0[EDGES[:, 1]], axis=1)
h_ = float(np.median(REST_LEN[REST_LEN < np.percentile(REST_LEN, 60)]))       # grid spacing (axis-aligned edges)
FLAT = np.array([[i*(a.pouch_h if a.pouch else h_), j*(hy if a.pouch else h_), 0.0] for j in range(GY) for i in range(GX)])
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
                   ("physxDeformableBody:maxDepenetrationVelocity", Sdf.ValueTypeNames.Float, a.maxdepen), ("physxDeformableBody:maxLinearVelocity", Sdf.ValueTypeNames.Float, MAXVEL),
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
L = h_*(G - 1); MASS = a.density*a.thick*float(np.linalg.norm(np.cross(PTS0[TRI[:, 1]] - PTS0[TRI[:, 0]], PTS0[TRI[:, 2]] - PTS0[TRI[:, 0]]), axis=1).sum()/2)
P("wrap -> surface deformable at %s: %d pts (refine %d), spacing %.1f mm, sheet %.0f mm, %.1f g, E %.0f, bend %.0f, thick %.1f mm, ro/co %.1f/%.1f mm, maxvel %.2f, selfcol %d (flat filter pose, %.1f mm)"
  % (SH, len(PTS0), a.refine, h_*1000, L*1000, MASS*1000, a.young, a.bend, a.thick*1000, a.ro*1000, a.co*1000, MAXVEL, a.selfcol, a.selfcol_filt*1000))
if a.export_usd:
    UsdGeom.Imageable(sp).CreateVisibilityAttr().Set(UsdGeom.Tokens.inherited)
    st.Export(os.path.abspath(a.export_usd)); P("exported scene ->", os.path.abspath(a.export_usd)); LOG.close(); app.close(); sys.exit(0)
if a.pouch:
    pass
elif a.on_carton:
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
if a.mug_mass > 0:
    st.GetPrimAtPath("/World/mug").GetAttribute("physics:mass").Set(float(a.mug_mass)); P("DIAGNOSTIC mug mass override: %.1f g (capacity measurement, cannot pass)" % (a.mug_mass*1000))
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
             "x": (((0.95, -0.60, 1.35), (0.45, 0.0, 1.05)), ((1.00, 0.0, 1.15), (0.45, 0.0, 1.05))),
             "pouch": (((0.85, -0.55, 1.42), (0.27, 0.0, 1.10)), ((0.27, -0.80, 1.16), (0.27, 0.0, 1.13)))}[a.out_dir]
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
    if all(i.size for i in ims):
        im = np.hstack([i[:, :, :3] for i in ims])
        try:
            from PIL import Image, ImageDraw
            g_ = globals(); txt = "t %.2f s  phase %s" % (NSTEP[0]*DT, STATE["phase"])
            if "mug_T" in g_ and "MUG_LOCAL" in g_:
                _T = mug_T(); _lo = float((_T @ np.c_[MUG_LOCAL[::80], np.ones(len(MUG_LOCAL[::80]))].T).T[:, 2].min())
                _sup = SUP_TOP if a.on_carton else TABLE_Z
                txt += "   mug bottom above support %.1f mm   wrap lowest %.1f mm" % ((_lo - _sup)*1000, (float(Pn[:, 2].min()) - _sup)*1000)
            if "CF" in g_: txt += "\nPhysX contact finger/hand<->mug max so far: L %.3f  R %.3f  hand %.3f N" % tuple(CF["max"].tolist())
            if "FIN" in g_: txt += "   wrap samples inside fingers (max) %d" % FIN["max"]
            txt += "\npure physics: no attachment / joint / kinematic carry  (Isaac Sim 6.0.1, PhysX surface deformable)"
            img = Image.fromarray(np.ascontiguousarray(im)); d_ = ImageDraw.Draw(img); d_.rectangle([0, 0, img.width, 58], fill=(0, 0, 0)); d_.multiline_text((8, 4), txt, fill=(255, 255, 255))
            im = np.asarray(img)
        except Exception as e_:
            pass
        RAW.append_data(im)
def step(n=1, Td=None):
    for _ in range(n):
        if Td is not None: ik_step(Td)
        push(); world.step(render=False); NSTEP[0] += 1
        if CAMS and NSTEP[0] % max(1, int(round(a.hz/30))) == 0: frame()
        if NSTEP[0] % 24 == 0:
            Pn = sheet_pts(); T = hand_T(); q = qpos()
            if GRIP.get("idx") is not None and len(GRIP["idx"]) and STATE["phase"] in ("lift", "move", "hold"):
                Lr = (np.linalg.inv(T) @ np.c_[Pn[GRIP["idx"]], np.ones(len(GRIP["idx"]))].T).T[:, :3]
                sl = float(np.linalg.norm(Lr - GRIP["L0"], axis=1).max()*1000); GRIP["slip_max"] = max(GRIP.get("slip_max", 0.0), sl)
                GRIP.setdefault("trace", []).append((round(NSTEP[0]*DT, 3), STATE["phase"], ((Lr - GRIP["L0"]).mean(0)*1000).round(2).tolist(), round(sl, 2)))
                if sl > 5.0 and GRIP.get("t_slip") is None: GRIP["t_slip"] = round(NSTEP[0]*DT, 3); GRIP["phase_slip"] = STATE["phase"]
            try: _ff = tn(arm.get_dof_projected_joint_forces()).reshape(-1)[IF].round(3).tolist()
            except Exception: _ff = None
            _re = float(np.degrees(np.linalg.norm(rot_err(Td[:3, :3], T[:3, :3])))) if Td is not None else None
            REC["samples"].append(dict(t=round(NSTEP[0]*DT, 3), phase=STATE["phase"], hand=T[:3, 3].round(4).tolist(), q_f=(q[IF]*1000).round(2).tolist(), f_finger_N=_ff, rot_err_deg=None if _re is None else round(_re, 2), q_arm_deg=np.degrees(q[IA]).round(1).tolist(),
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
CF = dict(max=np.zeros(3), trace=[], t_first=None); MUGTR = []; ROTMAX = [0.0]
FIN = dict(max=0, trace=[])
_step0 = step
def step(n=1, Td=None):
    for _ in range(n):
        _step0(1, Td)
        if STATE["phase"] in ("lift", "hold") and NSTEP[0] % 24 == 0:
            _Tm = mug_T(); _lo = float((_Tm @ np.c_[MUG_LOCAL[::50], np.ones(len(MUG_LOCAL[::50]))].T).T[:, 2].min())
            MUGTR.append((round(NSTEP[0]*DT, 3), STATE["phase"], round(_lo, 4), round(float(hand_T()[2, 3]), 4), (REC["samples"][-1].get("rot_err_deg") if REC["samples"] else None),
                          round(math.degrees(math.acos(max(-1.0, min(1.0, float((_Tm[:3, AX]/np.linalg.norm(_Tm[:3, AX])) @ (Tm0[:3, AX]/np.linalg.norm(Tm0[:3, AX]))))))), 2), round(float(sheet_pts()[:, 2].min()), 4)))
            if REC["samples"] and REC["samples"][-1].get("rot_err_deg") is not None: ROTMAX[0] = max(ROTMAX[0], REC["samples"][-1]["rot_err_deg"])
        if STATE["phase"] in ("insert", "close", "twist", "lift", "hold"):
            f = contact_f(); CF["max"] = np.maximum(CF["max"], f)
            if f.max() > a.fing_thr and CF["t_first"] is None: CF["t_first"] = (round(NSTEP[0]*DT, 3), STATE["phase"], f.round(3).tolist())
            if NSTEP[0] % 24 == 0: CF["trace"].append((round(NSTEP[0]*DT, 3), STATE["phase"], f.round(4).tolist()))
            if NSTEP[0] % 48 == 0 and not a.ctrl_nowrap:
                nf = wrap_in_fingers(sheet_pts(), hand_T(), qpos()[IF]); FIN["max"] = max(FIN["max"], nf); FIN["trace"].append((round(NSTEP[0]*DT, 3), STATE["phase"], nf))
def covered_frac(Pn, Tm):
    Mw = (Tm @ np.c_[MUG_LOCAL[::40], np.ones(len(MUG_LOCAL[::40]))].T).T[:, :3]; return float((_KD(Pn).query(Mw)[0] < 0.025).mean())
Tm_init = mug_T()
if a.pouch and not a.drape:
    WTR = []; _Pp = sheet_pts(); _tt = 0.0; _n_ = max(1, int((a.settle - 0.5)/0.25)); _Tq = mug_T(); _k = 0
    while True:
        step(int(0.25/DT)); _tt += 0.25; _k += 1; _Pn = sheet_pts(); _g = _Pn.reshape(GY, GX, 3); _Tq2 = mug_T()
        _mid = slice(GX//2 - 3, GX//2 + 4); _sp = np.linalg.norm(_Pn - _Pp, axis=1)/0.25*1000; _vwmax = float(_sp.max()); _vw = _vwmax; _vm = float(np.linalg.norm(_Tq2[:3, 3] - _Tq[:3, 3])/0.25*1000)   # gate on the MAX vertex speed (restored; 240 Hz settles to < 1 mm/s)
        WTR.append((round(_tt, 2), round(_vw, 2), round(float(_g[0][_mid, 2].mean()), 4), round(float(_g[-1][_mid, 2].mean()), 4), round(_vm, 2), round(_vwmax, 2))); _Pp = _Pn; _Tq = _Tq2
        if not a.settle_rest and _k >= _n_: break
        if a.settle_rest and _tt >= a.settle - 0.5 and _vw < 2.0 and _vm < 2.0: break
        if _tt >= 9.5: break
    REC["wall_trace"] = WTR
    _Tm_a = mug_T(); step(int(0.5/DT)); _Tm_b = mug_T()
    SETTLE_END = dict(speed_mm_s=round(float(np.linalg.norm(_Tm_b[:3, 3] - _Tm_a[:3, 3]))/0.5*1000, 2),
                      rot_deg_s=round(math.degrees(math.acos(max(-1.0, min(1.0, float((np.trace(_Tm_a[:3, :3].T @ _Tm_b[:3, :3]) - 1)/2)))))/0.5, 2))
elif a.drape:
    DRT = []; _Pp = sheet_pts(); _t = 0.0
    while _t < 15.0:
        step(int(0.25/DT)); _t += 0.25; _Pn = sheet_pts(); _v = float(np.linalg.norm(_Pn - _Pp, axis=1).max()/0.25); _Pp = _Pn
        _Pg_ = _Pn.reshape(GY, GX, 3); _ed = np.r_[_Pg_[0], _Pg_[-1], _Pg_[:, 0], _Pg_[:, -1]]
        DRT.append((round(_t, 2), round(_v*1000, 2), round(float(_ed[:, 2].mean()), 4)))
        if _t >= a.settle and _v < 0.002: break
    REC["drape_trace"] = DRT; P("drape settle: %.2f s, final vmax %.2f mm/s, edge mean z %.4f" % (_t, DRT[-1][1], DRT[-1][2]))
else:
    step(int(a.settle/DT))
STATE["phase"] = "settle"
if not (a.pouch and not a.drape): SETTLE_END = None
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
if a.drape:
    _Mw = (Tm0 @ np.c_[MUG_LOCAL[::20], np.ones(len(MUG_LOCAL[::20]))].T).T[:, :3]; _mt = float(_Mw[:, 2].max())
    _d = _KD(P0).query(_Mw)[0]; _top = _Mw[:, 2] > _mt - 0.015; _side = (_Mw[:, 2] < _mt - 0.015) & (_Mw[:, 2] > _mt - 0.08)
    _N = np.cross(P0[TRI[:, 1]] - P0[TRI[:, 0]], P0[TRI[:, 2]] - P0[TRI[:, 0]]); _N /= np.linalg.norm(_N, axis=1, keepdims=True) + 1e-12
    _e2t = {}
    for t_, tri_ in enumerate(TRI):
        for e_ in ((tri_[0], tri_[1]), (tri_[1], tri_[2]), (tri_[0], tri_[2])): _e2t.setdefault(tuple(sorted(e_)), []).append(t_)
    _ang = np.degrees([math.acos(max(-1.0, min(1.0, float(_N[v[0]] @ _N[v[1]])))) for v in _e2t.values() if len(v) == 2])
    _Pg = P0.reshape(GY, GX, 3); _edge = np.r_[_Pg[0], _Pg[-1], _Pg[:, 0], _Pg[:, -1]]
    DR = dict(mug_top_z=round(_mt, 4), sheet_min_z=round(float(P0[:, 2].min()), 4), drop_below_mug_top_mm=round((_mt - float(P0[:, 2].min()))*1000, 1),
              edge_mean_below_top_mm=round((_mt - float(_edge[:, 2].mean()))*1000, 1), top_within_8mm=round(float((_d[_top] < 0.008).mean()), 3), side_within_10mm=round(float((_d[_side] < 0.010).mean()), 3),
              max_fold_deg=round(float(_ang.max()), 1), p95_fold_deg=round(float(np.percentile(_ang, 95)), 1), mug_moved_mm=round(float(np.linalg.norm(Tm0[:3, 3] - Tm_init[:3, 3]))*1000, 2),
              stretch=round(float((np.linalg.norm(P0[EDGES[:, 0]] - P0[EDGES[:, 1]], axis=1)/REST_LEN).max()), 3), nan=bool(np.isnan(P0).any()), young=a.young, bend=a.bend, thick=a.thick, density=a.density, fric=a.fric)
    REC["result"] = dict(drape=DR); P("RESULT", json.dumps(dict(drape=DR))); json.dump(REC, open(OUTP, "w"), indent=1, default=float)
    np.savez_compressed(os.path.splitext(OUTP)[0] + ".npz", P0=P0, tri=TRI, mug0=Tm0)
    if RAW is not None: RAW.close()
    LOG.close(); app.close(); sys.exit(0)
if a.pouch:
    _dmv = float(np.linalg.norm(Tm0[:3, 3] - Tm_init[:3, 3]))*1000; _dtilt = math.degrees(math.acos(max(-1.0, min(1.0, float(Tm0[:3, AX] @ Tm_init[:3, AX])))))
    _Pg = P0.reshape(GY, GX, 3); _e0, _e1 = _Pg[0], _Pg[-1]
    POUCH.update(settle_move_mm=round(_dmv, 2), settle_tilt_deg=round(_dtilt, 2), wall_top_z=[round(float(_e0[:, 2].mean()), 4), round(float(_e1[:, 2].mean()), 4)],
                 wall_top_y=[round(float(_e0[:, 1 if a.pouch_axis == "x" else 0].mean()), 4), round(float(_e1[:, 1 if a.pouch_axis == "x" else 0].mean()), 4)], mug_top_now=round(float((Tm0 @ np.c_[MUG_LOCAL, np.ones(len(MUG_LOCAL))].T).T[:, 2].max()), 4))
    P("pouch after a free settle (no locks): mug moved %.2f mm, tilted %.2f deg; wall top edges (mean over full length) z %s x/y %s; mug top z %.4f" % (_dmv, _dtilt, POUCH["wall_top_z"], POUCH["wall_top_y"], POUCH["mug_top_now"]))
    REC["pouch"] = POUCH
    POUCH["settle_end"] = SETTLE_END; P("pouch settle end: mug speed %.2f mm/s, rotation %.2f deg/s over the last 0.5 s" % (SETTLE_END["speed_mm_s"], SETTLE_END["rot_deg_s"]))
    POUCH["settle_s"] = round(WTR[-1][0] + 0.5, 2); POUCH["settle_wrap_vmax_end"] = WTR[-1][1]
    if SETTLE_END["speed_mm_s"] > 2.0 or SETTLE_END["rot_deg_s"] > 1.0 or (a.settle_rest and WTR[-1][1] >= 2.0): ABORT.append("pouch start state not at rest at the end of the free settle: %s" % SETTLE_END)
if ABORT: abort_now("settle")
if a.settle_only or a.prep_out:
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_settled.npz", P0=P0, tri=TRI, mug0=Tm0); json.dump(REC, open(OUTP, "w"), indent=1, default=float)
    if RAW is not None: RAW.close()
    LOG.close(); app.close(); sys.exit(0)
# ---- grasp: top-down rim pinch through the wrap. inner pad enters the cup (pushing the wrap that lies over the opening into the cup), outer pad outside the wall
if a.pouch and a.pouch_axis == "y":
    # enter horizontally through the +y open end; pads vertical, straddling the two upright walls above the mug, closing along x
    _Pg = P0.reshape(GY, GX, 3); _mc = (Tm0 @ np.r_[BODY_C, 1.0])[:3]
    _cen = np.abs(_Pg[0][:, 1] - _mc[1]) < 0.040                                 # wall top edges above the mug only (the ends may be raised)
    _wt = 0.5*(float(_Pg[0][_cen, 2].mean()) + float(_Pg[-1][_cen, 2].mean())); POUCH["wall_top_centre_z"] = round(_wt, 4)
    z_grip = _wt - a.grip_below_top
    if z_grip - 0.0115 < POUCH["neck"] + 0.003: P("WARNING: pad lower edge %.1f mm below the neck" % ((POUCH["neck"] + 0.003 - (z_grip - 0.0115))*1000))
    _wall_mid_x = 0.5*(_Pg[0][_cen, 0].mean() + _Pg[-1][_cen, 0].mean()); POUCH["wall_mid_minus_mug_axis_mm"] = round((_wall_mid_x - _mc[0])*1000, 1)
    if abs(_wall_mid_x - _mc[0]) > 0.015: ABORT.append("walls lean: wall-top midpoint %.1f mm from the mug axis (> 15 mm)" % ((_wall_mid_x - _mc[0])*1000)); abort_now("settle_wall_lean")
    tip_grasp = np.array([_mc[0], _mc[1] - 0.040, z_grip])           # closing centre on the mug body axis (not the wall midpoint); pads span y in [mug - 40, mug + 40] mm
    _pt = math.radians(a.approach_pitch); z_h = np.array([0, -math.cos(_pt), -math.sin(_pt)]); y_h = np.array([1.0, 0, 0]); x_h = np.cross(y_h, z_h); Rg = np.c_[x_h, y_h, z_h]
    if a.flip: Rg = np.c_[-x_h, -y_h, z_h]
    a_w = np.array([0, 0, 1.0])
    if a.approach_pitch > 0:            # fingertip 5 mm above the neck (walls parallel there), pads centred over the mug along y
        _cz = POUCH["neck"] + (POUCH["mug_top_now"] - POUCH["mug_top"]) + 0.005 + 0.040*math.sin(_pt)
        tip_grasp = np.array([tip_grasp[0], _mc[1], _cz]) + z_h*0.040; z_grip = _cz
    P("grasp (pouch, side entry, pitch %.0f deg):" % a.approach_pitch + " fingertip centre %s; pads cover y %.3f..%.3f (mug axis y %.3f), z %.4f +/- 5 mm = %.0f mm above the mug top, %.0f mm below the wall top; walls now at x %s (pads open at +/-%.1f mm)"
      % (tip_grasp.round(4).tolist(), tip_grasp[1], tip_grasp[1] + 0.08, _mc[1], z_grip, (z_grip - POUCH["mug_top_now"])*1000, a.grip_below_top*1000, POUCH["wall_top_y"], (0.040 - QOFF)*1000))
    T_pre = hand_pose_for_tip(tip_grasp - z_h*0.20, Rg)
elif a.pouch:
    # pinch the two upright walls together above the mug: pads face-on, fingertips tip_above over the mug top (fingers never reach the mug)
    _Pg = P0.reshape(GY, GX, 3); _ctr = 0.5*(_Pg[0].mean(0) + _Pg[-1].mean(0))
    tip_grasp = np.array([_ctr[0], _ctr[1], POUCH["mug_top_now"] + a.tip_above])
    z_h = np.array([0, 0, -1.0]); y_h = np.array([0, 1.0, 0]); x_h = np.cross(y_h, z_h); Rg = np.c_[x_h, y_h, z_h]
    if a.flip: Rg = np.c_[-x_h, -y_h, z_h]
    a_w = np.array([0, 0, 1.0])
    P("grasp (pouch): fingertip centre %s, %.0f mm above the mug top; pads (open) at y +/-%.1f mm around the walls (wall half-gap now %.1f mm), closing along y"
      % (tip_grasp.round(4).tolist(), a.tip_above*1000, (0.040 - QOFF)*1000, abs(POUCH["wall_top_y"][0] - POUCH["wall_top_y"][1])*500))
    T_pre = hand_pose_for_tip(tip_grasp + a_w*0.12, Rg)
else:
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
if abs(a.twist_deg) > 0:
    STATE["phase"] = "twist"; _ax_ = T_g[:3, 2]/np.linalg.norm(T_g[:3, 2]); _n = int(abs(a.twist_deg)/a.twist_speed/DT)
    for k in range(1, _n + 1):
        th = math.radians(a.twist_deg)*k/_n; K_ = np.array([[0, -_ax_[2], _ax_[1]], [_ax_[2], 0, -_ax_[0]], [-_ax_[1], _ax_[0], 0]])
        Rr = np.eye(3) + math.sin(th)*K_ + (1 - math.cos(th))*K_ @ K_; Td = T_g.copy(); Td[:3, :3] = Rr @ T_g[:3, :3]; step(1, Td)
    step(int(0.5/DT), Td); T_g = Td
    Tt = hand_T(); event("twisted", deg=a.twist_deg, err_mm_deg=(round(float(np.linalg.norm(Tt[:3, 3] - T_g[:3, 3])*1000), 2), round(float(np.degrees(np.linalg.norm(rot_err(T_g[:3, :3], Tt[:3, :3])))), 2)),
          contact_max_N=CF["max"].round(3).tolist(), wrap_in_fingers_max=FIN["max"])
T_up = T_g.copy(); T_up[2, 3] += a.pkg_lift
err = go(T_up, speed=a.lift_speed, settle=0.2, phase="lift"); event("lifted", err_mm_deg=err)
T_hA = hand_T(); Tm_hA = mug_T(); P_hA = sheet_pts()
STATE["phase"] = "hold"
if a.hold_eval > 0 and a.hold_eval < a.pkg_hold: step(int((a.pkg_hold - a.hold_eval)/DT), T_up)
T_h0 = hand_T(); Tm_h0 = mug_T(); P_h0 = sheet_pts()                     # start of the evaluated hold window
step(int((a.hold_eval if 0 < a.hold_eval < a.pkg_hold else a.pkg_hold)/DT), T_up)
T_h1 = hand_T(); Tm_h1 = mug_T(); P_h1 = sheet_pts()
hand_rise = float(T_h1[2, 3] - Tc[2, 3]); mug_rise = float(Tm_h1[2, 3] - Tmc[2, 3])
mug_rel_hold = float(np.linalg.norm((np.linalg.inv(T_h1) @ Tm_h1)[:3, 3] - (np.linalg.inv(T_h0) @ Tm_h0)[:3, 3]))*1000
def rel(Pn, T): return (np.linalg.inv(T) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]
wrap_slip_hold = float(np.linalg.norm(rel(P_h1, T_h1)[grip] - rel(P_h0, T_h0)[grip], axis=1).max()*1000) if len(grip) else float("nan")
mug_rel_hold_full = float(np.linalg.norm((np.linalg.inv(T_h1) @ Tm_h1)[:3, 3] - (np.linalg.inv(T_hA) @ Tm_hA)[:3, 3]))*1000
wrap_slip_hold_full = float(np.linalg.norm(rel(P_h1, T_h1)[grip] - rel(P_hA, T_hA)[grip], axis=1).max()*1000) if len(grip) else float("nan")
grip_centroid_slip_eval = float(np.linalg.norm(rel(P_h1, T_h1)[grip].mean(0) - rel(P_h0, T_h0)[grip].mean(0))*1000) if len(grip) else float("nan")
grip_centroid_total = float(np.linalg.norm(rel(P_h1, T_h1)[grip].mean(0) - GL0.mean(0))*1000) if len(grip) else float("nan")
_gt = [g_ for g_ in (GRIP.get("trace") or []) if g_[1] == "hold" and g_[0] >= NSTEP[0]*DT - 2.0]
grip_rate_last2 = float(abs(np.polyfit([g_[0] for g_ in _gt], [np.linalg.norm(g_[2]) for g_ in _gt], 1)[0])) if len(_gt) > 4 else float("nan")
mug_bottom = float((Tm_h1 @ np.c_[MUG_LOCAL, np.ones(len(MUG_LOCAL))].T).T[:, 2].min()) - SUPPORT
wrap_clear = float(P_h1[:, 2].min()) - SUPPORT
in_mug = wrap_in_mug(P_h1, Tm_h1) if not a.ctrl_nowrap else 0
cov = covered_frac(P_h1, Tm_h1)
stretch = float((np.linalg.norm(P_h1[EDGES[:, 0]] - P_h1[EDGES[:, 1]], axis=1)/REST_LEN).max())
nan = bool(np.isnan(P_h1).any())
event("held", mug_bottom_above_support_mm=round(mug_bottom*1000, 1), wrap_min_above_support_mm=round(wrap_clear*1000, 1), hand_rise_mm=round(hand_rise*1000, 1), mug_rise_mm=round(mug_rise*1000, 1),
      mug_rel_hand_drift_hold_mm=round(mug_rel_hold, 2), wrap_grip_slip_hold_mm=round(wrap_slip_hold, 2), contact_max_N=CF["max"].round(3).tolist(), first_contact=CF["t_first"],
      wrap_in_fingers_max=FIN["max"], wrap_in_mug=in_mug, wrap_in_mug_baseline=in_mug0, covered=round(cov, 3), covered_settled=round(cov0, 3), max_edge_stretch=round(stretch, 3))
_ik_bad = max(err_g[0], err[0]) > 5.0 or ROTMAX[0] > 2.0
tilt = math.degrees(math.acos(max(-1.0, min(1.0, float((Tm_h1[:3, AX]/np.linalg.norm(Tm_h1[:3, AX])) @ (Tm0[:3, AX]/np.linalg.norm(Tm0[:3, AX])))))))
_base = MUGTR[0][2] if MUGTR else None; _lo = [m for m in MUGTR if _base is not None and m[2] > _base + 0.002]
liftoff = dict(t=_lo[0][0], hand_z=_lo[0][3], mug_low=_lo[0][2]) if _lo else None
ratio_lo = ((MUGTR[-1][2] - _lo[0][2])/max(1e-6, MUGTR[-1][3] - _lo[0][3])) if _lo else 0.0
crit = dict(c0_ik_ok=not _ik_bad, cC1_lifted=(mug_bottom >= 0.050 and wrap_clear >= 0.005), cC2_hold=(mug_rel_hold < 5.0 and (wrap_slip_hold < 5.0 if len(grip) else False) and (grip_centroid_total <= 12.0 and (grip_rate_last2 < 0.5 if a.hold_eval > 0 else True))),
            cC3_carried_enclosed=(ratio_lo >= 0.9 and cov >= 0.85*cov0 and cov >= 0.40 and tilt <= 30.0), cC4a_no_finger_mug_contact=bool(CF["max"].max() <= a.fing_thr),
            cC4b_no_clipping=(FIN["max"] <= 3 and in_mug <= 3 and in_mug <= in_mug0), cC5_no_nan_stretch=(not nan and stretch < 1.2))
R = dict(passed=all(crit.values()) and not a.ctrl_nowrap and a.finger_mu < 0 and a.mug_mass < 0, criteria=crit, control=("nowrap" if a.ctrl_nowrap else ("finger_mu=%g" % a.finger_mu if a.finger_mu >= 0 else ("mug_mass=%g" % a.mug_mass if a.mug_mass > 0 else None))), rot_err_max_lift_hold_deg=round(ROTMAX[0], 2), hold_s=a.pkg_hold, hold_eval_s=(a.hold_eval if 0 < a.hold_eval < a.pkg_hold else a.pkg_hold), mug_rel_hand_drift_full_hold_mm=round(mug_rel_hold_full, 2), wrap_grip_slip_full_hold_mm=round(wrap_slip_hold_full, 2), grip_centroid_slip_eval_mm=round(grip_centroid_slip_eval, 2), grip_centroid_since_close_mm=round(grip_centroid_total, 2), grip_slip_rate_last2s_mm_s=round(grip_rate_last2, 3), mug_tilt_deg=round(tilt, 1), liftoff=liftoff, carried_ratio_after_liftoff=round(ratio_lo, 3), carried_ratio_raw=round(mug_rise/max(1e-6, hand_rise), 3),
         mug_bottom_above_support_mm=round(mug_bottom*1000, 1), wrap_min_above_support_mm=round(wrap_clear*1000, 1), hand_rise_mm=round(hand_rise*1000, 1),
         mug_rise_mm=round(mug_rise*1000, 1), mug_rel_hand_drift_hold_mm=round(mug_rel_hold, 2), wrap_grip_slip_hold_mm=round(wrap_slip_hold, 2), wrap_between_pads=len(grip),
         gripped_inside_cavity=n_in_cav, gripped_outside_wall=n_out, contact_max_N_LF_RF_hand=CF["max"].round(4).tolist(), first_contact_over_thr=CF["t_first"],
         wrap_in_fingers_max=FIN["max"], wrap_in_mug=in_mug, wrap_in_mug_baseline=in_mug0, covered=round(cov, 3), covered_settled=round(cov0, 3),
         max_edge_stretch=round(stretch, 3), nan=nan, pad_gap_closed_mm=REC["events"]["closed"]["pad_gap_mm"], close_q_mm=a.close_q_mm, depth_mm=a.depth*1000, seed=a.seed if hasattr(a, "seed") else None)
REC["result"] = R; REC["contact_trace"] = CF["trace"]; REC["finger_clip_trace"] = FIN["trace"]; REC["grip_trace"] = GRIP.get("trace"); REC["grip_t_slip"] = (GRIP.get("t_slip"), GRIP.get("phase_slip")); REC["mug_trace"] = MUGTR
P("RESULT", json.dumps(R))
json.dump(REC, open(OUTP, "w"), indent=1, default=float)
np.savez_compressed(os.path.splitext(OUTP)[0] + ".npz", P0=P0, P_pre=P_pre, Pc=Pc, P_h1=P_h1, tri=TRI, T_close=Tc, T_hold=T_h1, mug_hold=Tm_h1, mug0=Tm0, mug_close=Tmc, grip=grip)
if a.pkg_move > 0 and not REC["result"].get("aborted"):
    _dv = {"x": [1, 0, 0], "-x": [-1, 0, 0], "y": [0, 1, 0], "-y": [0, -1, 0]}[a.move_dir]
    T_mv = T_up.copy(); T_mv[:3, 3] += np.array(_dv, float)*a.pkg_move
    _Tm_m0 = mug_T(); _Th_m0 = hand_T()
    err_mv = go(T_mv, speed=0.03, settle=0.5, phase="hold")
    _Tm_m1 = mug_T(); _Th_m1 = hand_T(); P_mv = sheet_pts()
    mv_drift = float(np.linalg.norm((np.linalg.inv(_Th_m1) @ _Tm_m1)[:3, 3] - (np.linalg.inv(_Th_m0) @ _Tm_m0)[:3, 3]))*1000
    mv_mug = float(np.linalg.norm(_Tm_m1[:3, 3] - _Tm_m0[:3, 3]))*1000; mv_low = float((_Tm_m1 @ np.c_[MUG_LOCAL[::50], np.ones(len(MUG_LOCAL[::50]))].T).T[:, 2].min()) - SUPPORT
    event("moved", err_mm_deg=err_mv, mug_travel_mm=round(mv_mug, 1), mug_rel_hand_drift_move_mm=round(mv_drift, 2), mug_bottom_above_support_mm=round(mv_low*1000, 1), wrap_min_above_support_mm=round((float(P_mv[:, 2].min()) - SUPPORT)*1000, 1))
    _lo_now = float((mug_T() @ np.c_[MUG_LOCAL[::50], np.ones(len(MUG_LOCAL[::50]))].T).T[:, 2].min()) - SUPPORT
    T_dn = T_mv.copy(); T_dn[2, 3] -= max(0.0, _lo_now - 0.003)                 # lower until the mug base is ~3 mm above the support (from the measured mug height, not the grasp height)
    go(T_dn, speed=0.03, settle=1.0, phase="release"); fingers(40.0, 1.0); step(int(0.5/DT), T_dn)
    T_up2 = T_dn.copy(); T_up2[2, 3] += 0.08; go(T_up2, speed=0.03, settle=0.3, phase="release")        # lift the open fingers straight up first (do not drag the wrap)
    T_out = T_up2.copy(); T_out[:3, 3] -= T_dn[:3, 2]*0.15; go(T_out, speed=0.08, settle=0.5, phase="release"); step(int(1.5/DT), T_out)
    _Tm_r = mug_T(); P_r = sheet_pts(); _Th_r = hand_T()
    tilt_r = math.degrees(math.acos(max(-1.0, min(1.0, float((_Tm_r[:3, AX]/np.linalg.norm(_Tm_r[:3, AX])) @ (Tm0[:3, AX]/np.linalg.norm(Tm0[:3, AX])))))))
    _Lr = (np.linalg.inv(_Th_r) @ np.c_[P_r, np.ones(len(P_r))].T).T[:, :3]
    in_hand = int(((np.abs(_Lr[:, 0]) < 0.012) & (np.abs(_Lr[:, 1]) < 0.045) & (_Lr[:, 2] > TIP - 0.09) & (_Lr[:, 2] < TIP + 0.005)).sum())
    REL = dict(mug_travel_mm=round(mv_mug, 1), mug_rel_hand_drift_move_mm=round(mv_drift, 2), mug_min_above_support_during_move_mm=round(mv_low*1000, 1),
               released_mug_bottom_above_support_mm=round((float((_Tm_r @ np.c_[MUG_LOCAL[::50], np.ones(len(MUG_LOCAL[::50]))].T).T[:, 2].min()) - SUPPORT)*1000, 1),
               released_mug_tilt_deg=round(tilt_r, 1), released_mug_xy_from_target_mm=round(float(np.linalg.norm(_Tm_r[:2, 3] - (Tm0[:2, 3] + np.array(_dv, float)[:2]*a.pkg_move)))*1000, 1),
               wrap_left_in_fingers=in_hand, released_nan=bool(np.isnan(P_r).any()))
    REL["crit_move_release"] = bool(mv_drift < 5.0 and mv_low > 0.03 and REL["released_mug_tilt_deg"] < 30 and in_hand == 0 and abs(REL["released_mug_bottom_above_support_mm"]) < 15 and not REL["released_nan"])
    REC["move_release"] = REL; P("MOVE_RELEASE", json.dumps(REL))
    REC["result"]["criteria"]["cC6_move_release"] = REL["crit_move_release"]
    REC["result"]["passed"] = bool(REC["result"]["passed"] and REL["crit_move_release"])
    P("FINAL", json.dumps(dict(passed=REC["result"]["passed"], criteria=REC["result"]["criteria"])))
    json.dump(REC, open(OUTP, "w"), indent=1, default=float)
else:
    STATE["phase"] = "release"; go(T_g, speed=0.06, settle=0.3, phase="release"); fingers(40.0, 0.5); step(int(0.3/DT), T_g); go(T_pre, speed=0.08, settle=0.5, phase="release")
if RAW is not None: RAW.close(); P("video", a.video)
LOG.close()
app.close()
