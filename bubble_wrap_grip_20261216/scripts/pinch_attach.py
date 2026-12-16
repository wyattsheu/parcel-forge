"""pinch_attach.py — grasp the volume-deformable bubble wrap with the FR3 hook gripper (Isaac Sim 6.0.1, omni.physx 110).

Why: friction pinching does not hold this wrap: when the fingers close, the sheet is pushed out from between the pads
(measured for friction 0.8-20, E 2e3-2e6 Pa, mesh 4-14 mm, finger colliders and offsets; see ../FINDINGS.md).
Fix: when the hand reaches the grasp pose, attach the wrap vertices that lie between the open pads to panda_hand,
close the fingers to about the wrap thickness, lift; to let go, remove the attachment and open.

IMPORTANT (6.0.1): author ONLY the OmniPhysicsVtxXformAttachment prim. Do NOT add PhysxAutoDeformableAttachmentAPI:
in omni.physx 110 it rewrites vtxIndicesSrc0 to every vertex of the sheet and the whole wrap gets pinned to the hand.
attach() reads the vertex list back after one step; check the returned count.

Usage (inside the sim loop, after the hand is in place and the fingers are still open):
    idx = select_between_pads(wrap_pts_world, hand_T_world, q=(q1, q2), grasp_point=target)
    att = attach(stage, "/World/plate", hand_path, wrap_pts_world, hand_T_world, idx); step once; assert readback_count(stage, att) == len(idx)
    ... close fingers to ~8.1 mm/side (pad gap ~5 mm = 4 mm wrap + rest offsets), lift ...
    release(stage, att)   # then open the fingers
"""
import numpy as np
from pxr import Sdf, Vt, Gf

# FR3 hook-finger hand frame (panda_hand): closing axis = y, pad width = x, approach = +z.
FR3_TIP = 0.1574          # hand origin -> fingertip along +z
FR3_FACE0 = 0.0344        # inner pad face |y| at finger joint q = 0.040 m
FR3_QOFF = 0.040 - FR3_FACE0   # inner face |y| = q - QOFF
FR3_PAD_LEN = 0.080       # pad length above the tip

def select_between_pads(P_world, H_hand, q=(0.040, 0.040), half_x=0.015, grasp_point=None, max_n=24):
    """Wrap vertices between the (open) FR3 pads: hand-frame |x| <= half_x, -(q2-QOFF) <= y <= (q1-QOFF),
    TIP-PAD_LEN <= z <= TIP. Sorted by distance to grasp_point (world) if given. Returns vertex indices."""
    L = (np.linalg.inv(H_hand) @ np.c_[P_world, np.ones(len(P_world))].T).T[:, :3]
    m = ((np.abs(L[:, 0]) <= half_x) & (L[:, 1] <= q[0] - FR3_QOFF) & (L[:, 1] >= -(q[1] - FR3_QOFF))
         & (L[:, 2] >= FR3_TIP - FR3_PAD_LEN) & (L[:, 2] <= FR3_TIP))
    idx = np.where(m)[0]
    if grasp_point is not None: idx = idx[np.argsort(np.linalg.norm(P_world[idx] - np.asarray(grasp_point), axis=1))]
    return idx[:max_n]

def attach(stage, plate_path, hand_path, P_world, H_hand, idx, att_path="/World/GripAttach"):
    """Attach wrap vertices idx (indices into the TetMesh points) to the hand body at their current hand-frame positions."""
    loc = (np.linalg.inv(H_hand) @ np.c_[P_world[idx], np.ones(len(idx))].T).T[:, :3]
    stage.DefinePrim(att_path, "Scope")                      # plain Scope: NO PhysxAutoDeformableAttachmentAPI
    ch = stage.DefinePrim(att_path + "/vtx_xform_attachment", "OmniPhysicsVtxXformAttachment")
    ch.CreateAttribute("omniphysics:attachmentEnabled", Sdf.ValueTypeNames.Bool).Set(True)
    ch.CreateAttribute("omniphysics:stiffness", Sdf.ValueTypeNames.Float).Set(float("inf"))
    ch.CreateAttribute("omniphysics:vtxIndicesSrc0", Sdf.ValueTypeNames.IntArray).Set(Vt.IntArray([int(i) for i in idx]))
    ch.CreateAttribute("omniphysics:localPositionsSrc1", Sdf.ValueTypeNames.Point3fArray).Set(Vt.Vec3fArray([Gf.Vec3f(*map(float, l)) for l in loc]))
    ch.CreateRelationship("omniphysics:src0").SetTargets([Sdf.Path(plate_path)])
    ch.CreateRelationship("omniphysics:src1").SetTargets([Sdf.Path(hand_path)])
    return att_path

def readback_count(stage, att_path):
    """Call after one physics step: must equal len(idx); larger means the vertex list was rewritten (whole sheet pinned)."""
    return len(stage.GetPrimAtPath(att_path + "/vtx_xform_attachment").GetAttribute("omniphysics:vtxIndicesSrc0").Get())

def release(stage, att_path="/World/GripAttach"):
    stage.RemovePrim(att_path)
