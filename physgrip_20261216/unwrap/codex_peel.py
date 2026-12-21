"""Oblique single-arm pinch on the actual scenario D cloth. Use the same
scene, simulation, drives and IK as unwrap_task.py. All offsets below in mm.
Run from physgrip with Isaac Sim 6 python6.sh, see codex_peel.sh.
"""

from pathlib import Path
import sys
import argparse

parser = argparse.ArgumentParser(add_help=False)
parser.add_argument("--angle", type=float, default=20)
parser.add_argument("--station", type=int, default=25)
parser.add_argument("--insert", type=float, default=10)
parser.add_argument("--depth", type=float, default=-8)
parser.add_argument("--opening", type=float, default=19)
parser.add_argument("--grasp", type=float, default=6.4)
parser.add_argument("--dx", type=float, default=0)
parser.add_argument("--dy", type=float, default=0)
parser.add_argument(
    "--mode", choices=["scoop", "vertical", "gather", "tuck"], default="vertical"
)
parser.add_argument("--arm", choices=["L", "R"], default="L")
parser.add_argument("--preheight", type=float, default=58)
parser.add_argument("--retreat", type=float, default=65)
parser.add_argument("--flap", choices=["j0", "j35"], default="j35")
parser.add_argument("--press", type=float, default=3)
cfg, rest = parser.parse_known_args()
sys.argv[1:] = rest
base = Path(__file__).with_name("unwrap_task.py")
source = base.read_text()
# The scenario module is a top-level script. Stop just before its first policy.
exec(compile(source[: source.index("if a.ik_screen:")], str(base), "exec"), globals())
assert G == 71 and not a.release_from
P("Policy", vars(cfg))
stem = Path(OUTP).with_suffix("")
trace = []
history = []
side = 1 if cfg.flap == "j35" else -1
v = (70 * G if side == 1 else 0) + cfg.station
home = _Pp.copy()
m0 = mug_T()
axis = np.array([1.0, 0.0, 0.0])
up = np.array([0.0, 0.0, 1.0])
edge = home[v] * 1000 + np.array([cfg.dx, cfg.dy, cfg.depth])

left = cfg.arm == "L"
read_hand = hand_T_L if left else hand_T
read_q = qpos_L if left else qpos
indices = IF_L if left else IF
active_arm = armL if left else arm
drive_grip = fingers_L if left else fingers
drive_arm = go_L if left else go
bodies = (
    [s.replace("RightARM", "LeftARM") for s in [LF, RF, HAND]]
    if left
    else [LF, RF, HAND]
)
contact = sv.create_rigid_contact_view(
    bodies, [["/World/mug", "/World/Box/base"]] * 3, 0
)
peak = np.zeros(2)
base_step = step


class StopMotion(Exception):
    pass


def step(n=1, Td=None):
    for _ in range(n):
        base_step(1, Td)
        forces = tn(contact.get_contact_force_matrix(DT)).reshape(3, 2, 3)
        peak[:] = np.maximum(peak, np.linalg.norm(forces, axis=2).max(axis=0))
        if NSTEP[0] % 12 == 0:
            trace.append(
                (
                    NSTEP[0] * DT,
                    sheet_pts().copy(),
                    read_hand(),
                    read_q().copy(),
                    mug_T(),
                )
            )
        if peak.max() > 20:
            raise StopMotion("rigid_contact")
        if NSTEP[0] % 24 == 0 and np.linalg.norm(mug_T()[:3, 3] - m0[:3, 3]) > 0.020:
            raise StopMotion("mug_drift")


def pose(tip, angle):
    th = np.deg2rad(angle)
    c = np.cos(th) * axis - np.sin(th) * up
    d = -np.sin(th) * axis - np.cos(th) * up
    return hand_pose_for_tip(
        np.array(tip) / 1000, np.column_stack((np.cross(c, d), c, d))
    )


def point():
    t = read_hand()
    return (t[:3, 3] + t[:3, 2] * TIP) * 1000


def local():
    return (sheet_pts() * 1000 - point()) @ read_hand()[:3, :3]


def report(tag, **kw):
    pts = sheet_pts()
    f = tn(active_arm.get_dof_projected_joint_forces()).reshape(-1)[indices]
    localpts = local()
    gap = read_q()[indices].sum() * 1000 - 2 * QOFF * 1000
    near = np.where(
        (abs(localpts[:, 0]) < 6)
        & (abs(localpts[:, 1]) < gap / 2 + 2)
        & (localpts[:, 2] > -23)
        & (localpts[:, 2] < 1)
    )[0]
    event = dict(
        tag=tag,
        t=round(NSTEP[0] * DT, 3),
        tip=point().round(2).tolist(),
        local_edge=localpts[v].round(1).tolist(),
        edge_rise=round(float(pts[v, 2] - home[v, 2]) * 1000, 2),
        gap_mm=round(float(gap), 2),
        forces_N=f.round(3).tolist(),
        near=near.tolist(),
        mug_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - m0[:3, 3])) * 1000, 2),
        visible=round(mug_vis(pts), 2),
        peak_N=peak.round(2).tolist(),
        **kw,
    )
    history.append(event)
    P("PEEL", json.dumps(event))
    return near


def move(tip, angle, speed=20, settle=0.15):
    err = drive_arm(pose(tip, angle), speed=speed / 1000, settle=settle)
    if err[0] > 5 or err[1] > 5:
        report("tracking", ik=err)
        raise StopMotion("pose_unreachable")


def tuck():
    # Enter the seam from the outside. Keep the inner tip clear by
    # offsetting the hand during finger closure. Track the free edge
    # as it travels toward the other finger.
    assert cfg.angle == 0
    span = cfg.opening - QOFF * 1000
    inward = -side * axis
    pre = edge + inward * (span - cfg.insert)
    move(pre + up * cfg.preheight, 0, 165, 0.5)
    move(pre + up * 11, 0, 55)
    move(pre, 0, 10)
    report("pre")
    for k in range(1, 5):
        move(pre + inward * k * (cfg.insert + 4) / 4, 0, 10, 0.08)
        report("scoop%d" % k)
    start = point()
    for k in range(1, 5):
        move(start + up * k * 2 + inward * k * 1.5, 0, 9, 0.08)
        report("raise%d" % k)
    start = point()
    for k in range(1, 241):
        u = k / 240.0
        finish = start + inward * (cfg.opening - cfg.grasp) * u + up * (4 * u)
        goal = pose(finish, 0)
        qtarget = (cfg.opening + (cfg.grasp - cfg.opening) * u) / 1000
        if left:
            HOLD_L[0] = goal
            TGT_L[IF_L] = qtarget
            step()
        else:
            TGT[IF] = qtarget
            step(1, goal)
    if np.linalg.norm(point() - finish) > 5:
        raise StopMotion("tracking_on_tuck")
    step(int(0.3 / DT), None if left else goal)
    return pull(finish, 0)


def run():
    report("start", cover=flap_cover())
    drive_grip(cfg.grasp, 0.5)
    step(int(0.3 / DT))
    report("empty")
    if cfg.mode == "tuck":
        drive_grip(cfg.opening, 0.5)
        return tuck()
    angle = cfg.angle
    d = pose(edge, angle)[:3, 2]
    finish = edge + cfg.insert * d
    if cfg.mode == "gather":
        # Position one tip on the free edge and the other on the same flap.
        assert angle == 0
        span = cfg.opening - QOFF * 1000
        finish = edge - side * axis * (span + cfg.insert)
        pre = finish + up * 9
    elif cfg.mode == "vertical":
        finish = edge - axis * cfg.insert
        pre = edge.copy()
    else:
        pre = finish - d * (cfg.insert + 26)
    drive_grip(cfg.opening, 0.5)
    move(pre + up * cfg.preheight, angle, 165, 0.5)
    move(pre, angle, 45)
    report("pre")
    for k in range(1, 5):
        move(pre + (finish - pre) * (k / 4), angle, 14)
        report("insert%d" % k)
    if cfg.mode == "gather":
        # Lower toward the sheet as the outer finger moves inwards.
        # Offset the wrist to keep the inner finger near its initial position.
        span = cfg.opening - cfg.grasp
        start = finish.copy()
        for k in range(1, 121):
            u = k / 120.0
            finish = (
                start - axis * side * span * u * 0.70 - up * cfg.press * min(1, u * 4)
            )
            goal = pose(finish, angle)
            qtarget = (cfg.opening - u * span) / 1000
            if left:
                HOLD_L[0] = goal
                TGT_L[IF_L] = qtarget
                step()
            else:
                TGT[IF] = qtarget
                step(1, goal)
        if np.linalg.norm(point() - finish) > 5:
            raise StopMotion("tracking_on_gather")
    else:
        drive_grip(cfg.grasp, 1.0)
    step(int(0.3 / DT))
    return pull(finish, angle)


def pull(finish, angle):
    ids = report("closed")
    p0 = sheet_pts().copy()
    for h in [4, 10, 20, 32, 45]:
        move(finish + up * h - axis * side * (h * 0.25), angle, 12)
        delta = (sheet_pts() - p0) * 1000
        follow = float(np.median(delta[ids, 2])) if len(ids) else 0.0
        report("lift%d" % h, follow_mm=round(follow, 2))
        if h >= 10 and (
            follow < h * 0.55 or not set(ids).intersection(history[-1]["near"])
        ):
            return "lost_or_empty"
    for k, (x, z) in enumerate(
        [(25, 60), (45, 76), (68, 90), (90, 98), (111, 100), (130, 95)]
    ):
        move(finish + up * z - axis * side * x, angle, 22)
        now = report("turn%d" % k, cover=flap_cover())
        if not np.intersect1d(ids, now).size:
            return "slipped_on_turn"
    return "reached_end_of_turn"


try:
    result = run()
    report("before_release", cover=flap_cover())
    drive_grip(max(18, cfg.opening), 0.55)
    move(point() + up * cfg.retreat, cfg.angle, 55)
    step(int(3 / DT), None if left else read_hand())
    report("released_3s", cover=flap_cover())
except StopMotion as stop:
    result = str(stop)
    report("abort")
P("RESULT", result)
with open(OUTP, "w") as fh:
    json.dump(dict(policy=vars(cfg), result=result, history=history), fh, indent=2)
if trace:
    ts, ps, hs, qs, ms = zip(*trace)
    np.savez(
        str(stem) + "_trace.npz",
        t=ts,
        P=np.asarray(ps, dtype=np.float32),
        hand=hs,
        q=qs,
        mug=ms,
        tri=TRI,
        local_mug=MUG_LOC,
        initial=home,
    )
if RAW is not None:
    RAW.close()
LOG.close()
app.close()
