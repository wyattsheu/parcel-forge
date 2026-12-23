#!/bin/bash
# free gripper SCOOP -> arc-lift round the live hinge -> open -> roll about the tip line -> close (support never released); no video screen
cd "$(dirname "$0")/../.."
while pgrep -f "sc5fix_" > /dev/null; do sleep 30; done
PY=${ISAAC_PYTHON:-/isaac-sim/test_scripts/isaacsim6/python6.sh}; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1 --fg_mode scoop --fg_open 14 --fg_bite 8"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
# round 5b (re-run after the arc move fix; sc5fix_r30 stopped after setup without a result): arc with the hand kept vertical (round 4: arc 40 deg lifted the edge 33.7 mm but the hand turned with the flap, so the palm was pre-swung toward the -x lid; 253 N on the roll)
for rl in 30 45 60; do run sc5fix_v4987_u30_a40k_r${rl} --fg_v 4987 --fg_up 30 --fg_lift_deg 40 --fg_arc_step 2 --fg_arc_keep 1 --fg_roll_deg $rl; done
