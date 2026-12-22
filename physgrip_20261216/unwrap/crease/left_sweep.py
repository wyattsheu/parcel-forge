"""Kinematic replay of the driver's LEFT-arm moves (unwrap_multi.py go_L / ik_step_L) for the handover planner.

The driver tracks a smoothstep/slerp hand path with one damped-least-squares step per physics step
(lam 0.03, gain 0.3, |dq| <= 0.01 rad, joint limits - 0.02).  This module replays the same law on an
FR3 modified-DH model (validated against dumped right-arm link poses: 0.0 mm, <= 0.04 deg) so every
left-arm link, not only the hand, can be checked against the live right arm before a candidate is run
(eh11_t25_r1: left link6 hit right link4 at 879 N while the planned hand path was clear).
"""
import math
import numpy as np

DT = 1.0/240
DH = [(0, 0.333, 0), (-np.pi/2, 0, 0), (np.pi/2, 0.316, 0), (np.pi/2, 0, 0.0825), (-np.pi/2, 0.384, -0.0825), (np.pi/2, 0, 0), (np.pi/2, 0, 0.088)]
RZ45 = np.array([[0.7071068, 0.7071068, 0, 0], [-0.7071068, 0.7071068, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])   # flange -> panda_hand
QLO = np.radians([-166.2002, -105.2002, -166.2002, -176.3003, -164.8000, 25.2000, -174.7999])   # scene USD revolute limits (both arms; Codex 2026-12-22: the old values were another FR3 model)
QHI = np.radians([166.2002, 105.2002, 166.2002, -6.7000, 164.8000, 264.8001, 174.7999])


def limits_from_usd(stage, arm_root):
    """read fr3v2_1_joint1..7 limits (rad) from the scene; arm_root e.g. /World/FrankaDualARM_with_WorkTable/LeftARM"""
    from pxr import UsdPhysics
    lo, hi = [], []
    for k in range(1, 8):
        j = UsdPhysics.RevoluteJoint(stage.GetPrimAtPath(arm_root + "/Physics/fr3v2_1_joint%d" % k))
        lo.append(j.GetLowerLimitAttr().Get()); hi.append(j.GetUpperLimitAttr().Get())
    return np.radians(lo), np.radians(hi)
LINKS = ["fr3v2_1_link1", "fr3v2_1_link2", "fr3v2_1_link3", "fr3v2_1_link4", "fr3v2_1_link5", "fr3v2_1_link6", "fr3v2_1_link7", "panda_hand"]


def _mdh(al, a, d, th):
    ca, sa, ct, st = math.cos(al), math.sin(al), math.cos(th), math.sin(th)
    return np.array([[ct, -st, 0, a], [st*ca, ct*ca, -sa, -d*sa], [st*sa, ct*sa, ca, d*ca], [0, 0, 0, 1]])


def fk(q):
    """frames link1..link7 and panda_hand in the arm base frame"""
    T = np.eye(4); out = []
    for i, (al, d, a) in enumerate(DH):
        T = T @ _mdh(al, a, d, q[i]); out.append(T.copy())
    out.append(T @ _mdh(0, 0, 0.107, 0) @ RZ45); return out


def rot_err(Rd, R):
    E = Rd @ R.T; ang = math.acos(max(-1.0, min(1.0, (np.trace(E) - 1)/2)))
    if ang < 1e-9: return np.zeros(3)
    ax = np.array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]])/(2*math.sin(ang)); return ax*ang


def jac(F, B):
    """geometric Jacobian of the hand origin, world frame"""
    p = (B @ F[7])[:3, 3]; J = np.zeros((6, 7))
    for i in range(7):
        Ti = B @ F[i]; z = Ti[:3, 2]; J[:3, i] = np.cross(z, p - Ti[:3, 3]); J[3:, i] = z
    return J


def base_from(TL, qL):
    """left arm base pose from the live hand pose and joint positions"""
    return TL @ np.linalg.inv(fk(qL)[7])


def slerp(R0, R1, s):
    from scipy.spatial.transform import Rotation, Slerp
    return Slerp([0, 1], Rotation.from_matrix(np.stack([R0, R1])))([s]).as_matrix()[0]


def replay(B, q0, legs, check, every=6):
    """legs: list of (T_target_world 4x4, speed m/s, settle s).  check(frames_world) -> True if in collision.
    Returns (ok, q_end, hand_err_mm, where) - where = (leg, step) of the first collision."""
    q = np.array(q0[:7], float).copy()
    for li, (T1, speed, settle) in enumerate(legs):
        F = fk(q); T0 = B @ F[7]
        d = np.linalg.norm(T1[:3, 3] - T0[:3, 3]); n = max(1, int(math.ceil(d/speed/DT)))
        seq = []
        for k in range(1, n + 1):
            s = k/n; s = s*s*(3 - 2*s); Td = np.eye(4); Td[:3, 3] = (1 - s)*T0[:3, 3] + s*T1[:3, 3]; Td[:3, :3] = slerp(T0[:3, :3], T1[:3, :3], s); seq.append(Td)
        seq += [T1]*int(settle/DT)
        for k, Td in enumerate(seq):
            F = fk(q); T = B @ F[7]
            e = np.r_[Td[:3, 3] - T[:3, 3], rot_err(Td[:3, :3], T[:3, :3])]
            J = jac(F, B); dq = J.T @ np.linalg.solve(J @ J.T + 0.03**2*np.eye(6), e)
            q = np.clip(q + np.clip(0.3*dq, -0.01, 0.01), QLO + 0.02, QHI - 0.02)
            if k % every == 0 or k == len(seq) - 1:
                if check([B @ f for f in fk(q)]): return False, q, None, (li, k)
    T = B @ fk(q)[7]; return True, q, float(np.linalg.norm(T[:3, 3] - legs[-1][0][:3, 3])*1000), None


def link_clouds(stage, root, per_link=800, seed=0):
    """mesh points of LINKS in each link's own frame, from the USD (root = .../LeftARM/Geometry/base/)"""
    from pxr import Usd, UsdGeom
    xc = UsdGeom.XformCache(); rng = np.random.default_rng(seed); out = {}
    for nm in LINKS:
        lp = stage.GetPrimAtPath(root + nm)
        if not lp.IsValid(): continue
        Ml = np.array(xc.GetLocalToWorldTransform(lp), float).T; pts = []
        for q in Usd.PrimRange(lp):
            if q.IsA(UsdGeom.Mesh):
                M = np.array(xc.GetLocalToWorldTransform(q), float).T; Q = np.array(UsdGeom.Mesh(q).GetPointsAttr().Get(), float)
                pts.append((np.linalg.inv(Ml) @ (M @ np.c_[Q, np.ones(len(Q))].T)).T[:, :3])
        if pts:
            P = np.vstack(pts); out[nm] = P[rng.choice(len(P), min(len(P), per_link), replace=False)]
    return out
