#!/bin/bash
# fgu_r2/r3: the pinch held a steady slip (3.9-5.6 mm at 35 mm, area 23.5 mm2 flat over 25-35 mm) and was lost only at 40 mm, exactly when the pinch finger (g1 rf) hit the parked
# support hand (10.3-10.4 N). Repeat with the lift tilted away from the support (--fg_lift_away 0.5) to see past 40 mm. n = 3 (grip check spread). Short, no video.
cd "$(dirname "$0")/../.."
while pgrep -f "dp_r8.json" > /dev/null; do sleep 20; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
B="--young 5e6 --bend 30 --fold_memory 0 --settle 0 --maxdepen 20 --float_grip 1 --fg_two 1 --fg_plan 1 --fg_anchor 0.30,0.0,1.20 --fg_anchor2 0.30,-0.15,1.45 --fg_close 6.5 --fg_box_abort 100 --fg_unload_step 1.0 --fg_force_diag 1 --refine 2 --init_npz $R/fr3c_r14_state_init.npz --fg_state $R/fr3c_r14_j35_s0_qp0.npz --fg_pick $R/fr3c_r14_pick.json"
for t in 1 2 3 4; do GPU_SLOTS=1 ./gpu_run.sh timeout 2400 $PY unwrap/unwrap_multi.py $B --fg_lift_away 0.5 --fg_rebite 30 --fg_rebite_mm 6 --out $R/fgb_r$t.json > $R/fgb_r$t.stdout 2>&1; done
