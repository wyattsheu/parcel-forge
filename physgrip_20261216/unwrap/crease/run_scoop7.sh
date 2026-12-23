#!/bin/bash
# free gripper SCOOP -> arc-lift round the live hinge -> open -> roll about the tip line -> close (support never released); no video screen
cd "$(dirname "$0")/../.."
while pgrep -f "sc6_v4987_u30_a40k_r45.json" > /dev/null; do sleep 30; done
PY=${ISAAC_PYTHON:-/isaac-sim/test_scripts/isaacsim6/python6.sh}; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1 --fg_mode scoop --fg_open 14 --fg_bite 8"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
# round 7: sc6 r30 - with the inner-pad pivot the roll never touched a lid and the edge stayed on the tip to 12 deg, but the edge sat BEHIND the inner pad (hand y -14 mm):
# the inner pad props the edge with its back. Reverse roll: outer pad swings down into the ~35 mm gap under the raised edge, inner pad goes over the top -> closing axis toward the flap normal.
for lf in 40 55; do for rl in 40 55; do run sc7_v4987_u30_a${lf}k_rv${rl} --fg_v 4987 --fg_up 30 --fg_lift_deg $lf --fg_arc_step 2 --fg_arc_keep 1 --fg_roll_deg $rl --fg_roll_pivot inner --fg_roll_center 0 --fg_roll_dir -1; done; done
