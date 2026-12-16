"""convert_volwrap_to_surface.py — make an FR3_SCENE_DIR scene whose wrap is a PhysX SURFACE deformable.

Copies the scene directory (dualarm_fr3_v3_volwrap_20261215 layout: dualarm_fr3_carton_wrap.usd, scene_info.json,
crease_physics.py, ...) and rewrites only /World/plate in the USD: the volume TetMesh becomes a surface Mesh at the SAME
path, built from its 36x36 cloth layer (first 1296 points, folded positions), with the parameters that gripped by friction
in physgrip (E 5 MPa, bend 12 kPa, 4 mm, 25 kg/m3, restOffset/contactOffset 2/6 mm, maxLinearVelocity = co*hz,
self-collision on with a flat filter pose, fold memory = restShapeDefault). Everything else in the scene is untouched.
Then (optional --verify) it simulates the converted scene headless for a few seconds and reports stability.

Usage: python6.sh convert_volwrap_to_surface.py <src_scene_dir> <dst_scene_dir> [--verify 3.0]
NOTE: the backend's vis_map / sync_vis for /World/sheet_vis was written for the TetMesh plate and is NOT verified with this one.
"""
import argparse, json, os, shutil, sys, numpy as np
ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("dst"); ap.add_argument("--verify", type=float, default=0.0)
ap.add_argument("--hz", type=int, default=240)
a = ap.parse_args()
USD = "dualarm_fr3_carton_wrap.usd"
if os.path.exists(a.dst): shutil.rmtree(a.dst)
shutil.copytree(a.src, a.dst, ignore=shutil.ignore_patterns("__pycache__"))
from isaacsim import SimulationApp
app = SimulationApp({"headless": True})
import omni.usd
from pxr import Usd, UsdGeom, UsdShade, Sdf, Vt, Gf
P = dict(young=5e6, poisson=0.45, bend=12000.0, thick=0.004, density=25.0, fric=0.8, ro=0.002, co=0.006, iters=64, lin_damp=0.6, selfcol_filt=0.006)
st = Usd.Stage.Open(os.path.join(a.dst, USD))
G = 36; SH = "/World/plate"
old = st.GetPrimAtPath(SH); Pall = np.array(UsdGeom.TetMesh(old).GetPointsAttr().Get(), float); PTS = Pall[:G*G].copy()
st.RemovePrim(SH)
TRI = []
for j in range(G - 1):
    for i in range(G - 1):
        v0, v1, v2, v3 = j*G + i, j*G + i + 1, (j + 1)*G + i, (j + 1)*G + i + 1
        TRI += [(v0, v1, v3), (v0, v3, v2)]
TRI = np.array(TRI, int)
E = np.unique(np.sort(np.r_[TRI[:, [0, 1]], TRI[:, [1, 2]], TRI[:, [0, 2]]], axis=1), axis=0); RL = np.linalg.norm(PTS[E[:, 0]] - PTS[E[:, 1]], axis=1)
h = float(np.median(RL[RL < np.percentile(RL, 60)])); FLAT = np.array([[i*h, j*h, 0.0] for j in range(G) for i in range(G)])
v3 = lambda X: Vt.Vec3fArray([Gf.Vec3f(*map(float, q)) for q in X])
mm = UsdGeom.Mesh.Define(st, SH); sp = mm.GetPrim()
mm.GetPointsAttr().Set(v3(PTS)); mm.GetFaceVertexCountsAttr().Set(Vt.IntArray([3]*len(TRI))); mm.GetFaceVertexIndicesAttr().Set(Vt.IntArray([int(i) for i in TRI.ravel()]))
for api in ("OmniPhysicsDeformableBodyAPI", "OmniPhysicsSurfaceDeformableSimAPI", "PhysicsCollisionAPI", "MaterialBindingAPI", "PhysxSurfaceDeformableBodyAPI", "PhysxCollisionAPI"): sp.ApplyAPI(api)
sp.ApplyAPI("OmniPhysicsDeformablePoseAPI", "filter")
sp.CreateAttribute("omniphysics:restShapePoints", Sdf.ValueTypeNames.Point3fArray).Set(v3(PTS))
sp.CreateAttribute("omniphysics:restTriVtxIndices", Sdf.ValueTypeNames.Int3Array).Set(Vt.Vec3iArray([Gf.Vec3i(*map(int, t)) for t in TRI]))
sp.CreateAttribute("omniphysics:restBendAnglesDefault", Sdf.ValueTypeNames.Token).Set("restShapeDefault")
sp.CreateAttribute("deformablePose:filter:omniphysics:points", Sdf.ValueTypeNames.Point3fArray).Set(v3(FLAT))
sp.CreateAttribute("deformablePose:filter:omniphysics:purposes", Sdf.ValueTypeNames.TokenArray).Set(Vt.TokenArray(["selfCollisionFilterPose"]))
for k, ty, v in (("physxCollision:contactOffset", Sdf.ValueTypeNames.Float, P["co"]), ("physxCollision:restOffset", Sdf.ValueTypeNames.Float, P["ro"]),
                 ("physxDeformableBody:selfCollision", Sdf.ValueTypeNames.Bool, True), ("physxDeformableBody:selfCollisionFilterDistance", Sdf.ValueTypeNames.Float, P["selfcol_filt"]),
                 ("physxDeformableBody:solverPositionIterationCount", Sdf.ValueTypeNames.UInt, P["iters"]), ("physxDeformableBody:linearDamping", Sdf.ValueTypeNames.Float, P["lin_damp"]),
                 ("physxDeformableBody:maxDepenetrationVelocity", Sdf.ValueTypeNames.Float, 0.5), ("physxDeformableBody:maxLinearVelocity", Sdf.ValueTypeNames.Float, P["co"]*a.hz),
                 ("physxDeformableBody:collisionIterationMultiplier", Sdf.ValueTypeNames.UInt, 2), ("physxDeformableBody:collisionPairUpdateFrequency", Sdf.ValueTypeNames.UInt, 2)):
    sp.CreateAttribute(k, ty).Set(v)
m = UsdShade.Material.Define(st, "/World/plate_surface_mat").GetPrim()
for api in ("OmniPhysicsBaseMaterialAPI", "OmniPhysicsDeformableMaterialAPI", "OmniPhysicsSurfaceDeformableMaterialAPI", "PhysxSurfaceDeformableMaterialAPI"): m.ApplyAPI(api)
for k, v in (("omniphysics:youngsModulus", P["young"]), ("omniphysics:poissonsRatio", P["poisson"]), ("omniphysics:density", P["density"]),
             ("omniphysics:dynamicFriction", P["fric"]), ("omniphysics:staticFriction", P["fric"]), ("omniphysics:surfaceThickness", P["thick"]),
             ("omniphysics:surfaceBendStiffness", P["bend"]), ("physxDeformableMaterial:bendDamping", 0.85), ("physxDeformableMaterial:elasticityDamping", 0.85)):
    m.CreateAttribute(k, Sdf.ValueTypeNames.Float).Set(float(v))
UsdShade.MaterialBindingAPI.Apply(sp).Bind(UsdShade.Material(m), UsdShade.Tokens.weakerThanDescendants, "physics")
st.GetRootLayer().Save()
info_p = os.path.join(a.dst, "scene_info.json"); info = json.load(open(info_p))
info["surface_wrap"] = dict(source="physgrip convert_volwrap_to_surface.py", prim=SH, type="PhysX surface deformable (UsdGeom.Mesh)", n_pts=G*G, n_tri=int(len(TRI)),
                            spacing_m=h, params=P, maxLinearVelocity=P["co"]*a.hz, selfCollision=True, restBendAnglesDefault="restShapeDefault",
                            note="vis_map / sync_vis of /World/sheet_vis was built for the TetMesh plate; not verified with the surface plate")
json.dump(info, open(info_p, "w"), indent=1)
print("[C] wrote", os.path.join(a.dst, USD), "spacing %.1f mm" % (h*1000), flush=True)
if a.verify > 0:
    omni.usd.get_context().open_stage(os.path.join(a.dst, USD))
    for _ in range(10): app.update()
    st2 = omni.usd.get_context().get_stage()
    from isaacsim.core.api import World
    scn = st2.GetPrimAtPath("/physicsScene"); S0 = {at.GetName(): at.Get() for at in scn.GetAttributes() if at.HasAuthoredValue()}
    w = World(physics_dt=1.0/a.hz, rendering_dt=8.0/a.hz, stage_units_in_meters=1.0, backend="torch", device="cuda:0")
    for k, v in S0.items():
        if scn.GetAttribute(k).Get() != v: scn.GetAttribute(k).Set(v)
    w.reset()
    import omni.physics.tensors as tensors
    sv = tensors.create_simulation_view("torch", stage_id=omni.usd.get_context().get_stage_id()); sv.set_subspace_roots("/")
    dv = sv.create_surface_deformable_body_view(SH)
    pts = lambda: dv.get_simulation_nodal_positions().detach().cpu().numpy().reshape(-1, 3)[:G*G].astype(float)
    p0 = pts(); n = int(a.verify*a.hz); prev = p0
    for k in range(n): w.step(render=False)
    p1 = pts()
    for k in range(24): w.step(render=False)
    p2 = pts(); vmax = float(np.linalg.norm(p2 - p1, axis=1).max()*a.hz/24)
    res = dict(n_nodes=len(p1), nan=bool(np.isnan(p2).any()), settle_disp_median_mm=round(float(np.median(np.linalg.norm(p1 - p0, axis=1))*1000), 2),
               settle_disp_max_mm=round(float(np.linalg.norm(p1 - p0, axis=1).max()*1000), 2), end_vmax_mps=round(vmax, 4),
               z_range=[round(float(p2[:, 2].min()), 4), round(float(p2[:, 2].max()), 4)], stretch_max=round(float((np.linalg.norm(p2[E[:, 0]] - p2[E[:, 1]], axis=1)/RL).max()), 3))
    print("[C] VERIFY", json.dumps(res), flush=True)
    json.dump(res, open(os.path.join(a.dst, "surface_wrap_verify.json"), "w"), indent=1)
app.close()
