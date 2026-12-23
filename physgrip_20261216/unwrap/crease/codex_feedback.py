"""Live paper tracking and incremental closure using actual hand state.

Pure controller: returns bounded commands, never edits deformable state.
Distances metres, q in metres (one joint target per pad), time simulated seconds.
"""
from dataclasses import dataclass
import numpy as np

TIP = 0.1574
QOFF = 0.0056

@dataclass
class CloseCommand:
    hand: np.ndarray
    next_q: float
    error: np.ndarray
    status: str

class EdgeClose:
    def __init__(self, hand, patch, target_local, q_goal, dt=.05,
                 max_shift=.012, speed=.012, close_speed=.008):
        self.initial = np.asarray(hand, float).copy()
        self.patch = np.asarray(patch, int)
        self.target = np.asarray(target_local, float)
        self.goal = float(q_goal)
        self.dt = dt
        self.max_shift = max_shift
        self.speed = speed
        self.close_speed = close_speed
        if not self.patch.size:
            raise ValueError("empty tracked patch")

    def update(self, points, hand, q, q_command):
        """Read current node positions, measured hand pose and both finger joints."""
        hand = np.asarray(hand, float)
        q = np.asarray(q, float)
        R = hand[:3, :3]
        local = (np.asarray(points)[self.patch] - hand[:3, 3]) @ R
        center = np.median(local, axis=0)
        error = center - self.target
        # Use the true asymmetric interval, not an averaged finger gap.
        error[1] -= (q[0]-q[1])*.5
        if not np.isfinite(error).all():
            return CloseCommand(hand.copy(), q_command, error, "invalid_state")
        if np.linalg.norm(error) > .018:
            return CloseCommand(hand.copy(), q_command, error, "patch_lost")
        delta = R @ (0.7*error)
        delta *= min(1., self.speed*self.dt/max(np.linalg.norm(delta),1e-12))
        goal = hand.copy()
        goal[:3, 3] += delta
        if np.linalg.norm(goal[:3, 3] - self.initial[:3, 3]) > self.max_shift:
            return CloseCommand(hand.copy(), q_command, error, "corridor_limit")
        # When the patch is moving out of alignment, pause finger closure and
        # correct the hand first. Do not squeeze harder to chase a moving edge.
        ready = abs(error[0]) <= .003 and abs(error[1]) <= .003 and abs(error[2]) <= .004
        next_q = max(self.goal, float(q_command) - self.close_speed*self.dt) if ready else float(q_command)
        return CloseCommand(goal, next_q, error, "close" if ready else "recenter")


def patch_slip(points, ids, hand, reference):
    """Relative drift of persistent surface points in the CURRENT hand frame."""
    ids = np.asarray(ids, int)
    current = (np.asarray(points)[ids] - hand[:3,3]) @ hand[:3,:3]
    return np.median(current - np.asarray(reference), axis=0)
