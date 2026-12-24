#!/bin/bash
# user 2026-12-24: separate approach failures from load-bearing slip. Free blue grippers (no attach) start from the saved fr3c_r14 held state (sheet + support pose, initial
# condition only) with the pinch gripper at the r14 grasp pose (v4994, bite 10, off-normal 9 deg); close -> full grip check -> support unloads 1-2 mm per step (slip / area / forces /
# penetration / support contact every step) -> lift to 50 mm, hold 2 s -> on to 150 mm -> carry over the hinge -> release 3 s. Short tests, no video.
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
for gc in 6.5; do u=1.0
  GPU_SLOTS=1 ./gpu_run.sh timeout 2400 $PY unwrap/unwrap_multi.py --young 5e6 --bend 30 --fold_memory 0 --init_npz $R/fr3c_r14_state_init.npz --refine 2 --settle 0 --maxdepen 20 \
      --float_grip 1 --fg_two 1 --fg_plan 1 --fg_anchor 0.30,0.0,1.20 --fg_anchor2 0.30,-0.15,1.45 --fg_close $gc --fg_box_abort 100 \
      --fg_state $R/fr3c_r14_j35_s0_qp0.npz --fg_pick $R/fr3c_r14_pick.json --fg_unload_step $u --fg_force_diag 1 --out $R/fgs_u${u}_c${gc}_fdiag.json > $R/fgs_u${u}_c${gc}_fdiag.stdout 2>&1
done
rm -f unwrap/crease/runs/HOLD_FGS
