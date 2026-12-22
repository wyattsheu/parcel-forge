#!/bin/bash
# multi-v14 attempt loop. ROLE SWAP + steep outward support tilt (45/60 deg; at 25 deg the hand body still sat over the raised edge): LEFT FR3 lifts/slides at v4987 (its own side), RIGHT FR3 pinches (whole-arm planner, multi-v13). Was: early handover with the right hand TILTED outward (top of the hand toward +out) during the climb and held through the slide, so the right arm clears the space above the lifted flap (driver multi-v11, via-point planner)
cd "$(dirname "$0")/../.."
while false > /dev/null; do sleep 60; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
LIFT="--lift_flap j35 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_speed 0.003 --lift_q 0 --lift_q_after 12 --lift_tries 2"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 14000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
while pgrep -f "swt60_v4987_r2.json" > /dev/null; do sleep 60; done
run swt60_v4987_r3 $LIFT --swap_arms 1 --lift_v 4987 --lift_tilt 60 --lift_tilt_hold 1 --lift_along 0.020 --ho_early 1 --handover 1 --ho_attempts 9 --ho_bite 3 --ho_di_skip 1 --ho_di_max 24 --g_close 6.5 --ho_open 1 --ho_arc_deg 95 --video $R/swt60_v4987_r3.mp4
