#!/bin/bash
# free gripper SCOOP -> arc-lift round the live hinge -> open -> roll about the tip line -> close (support never released); no video screen
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1 --fg_mode scoop --fg_open 14 --fg_bite 8"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
# round 3: straight-up lift first (the FR3 scoop that engaged lifted straight up; the immediate arc lost the edge in sc2), no arc, then roll; a higher tip keeps the palm above the -x lid
for v in 4987 5025; do for up in 30 50; do for rl in 30 45; do run sc3_v${v}_u${up}_r${rl} --fg_v $v --fg_up $up --fg_lift_deg 0 --fg_roll_deg $rl; done; done; done
