#!/bin/bash
# the pinched patch creeps out along the finger axis (friction only). Turn the hand about the pinch point while lifting, 3 deg per 5 mm step up to 60 deg, about the
# pad-plane axis x (tilts the finger axis) or the closing axis c, both signs; n = 2 each (grip check spread). Lift tilted away from the support (0.5). Short, no video.
cd "$(dirname "$0")/../.."
while pgrep -f "fr3c_r55.json" > /dev/null; do sleep 20; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
B="--young 5e6 --bend 30 --fold_memory 0 --settle 0 --maxdepen 20 --float_grip 1 --fg_two 1 --fg_plan 1 --fg_anchor 0.30,0.0,1.20 --fg_anchor2 0.30,-0.15,1.45 --fg_close 6.5 --fg_box_abort 100 --fg_unload_step 1.0 --fg_force_diag 1 --refine 2 --init_npz $R/fr3c_r14_state_init.npz --fg_state $R/fr3c_r14_j35_s0_qp0.npz --fg_pick $R/fr3c_r14_pick.json --fg_lift_away 0.5"
for v in c:-2; do for t in k1 k2 k3 k4; do n=$(echo $v | tr ':' '_' | tr -d '-' )$( [[ $v == *-* ]] && echo m || echo p )_$t
  GPU_SLOTS=1 ./gpu_run.sh timeout 2400 $PY unwrap/unwrap_multi.py $B --fg_lift_rot $v --fg_lift_fine 35 --fg_force_keep 0.3 --out $R/fgr_$n.json > $R/fgr_$n.stdout 2>&1; done; done
