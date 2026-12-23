#!/bin/bash
# free gripper SCOOP -> arc-lift round the live hinge -> open -> roll about the tip line -> close (support never released); no video screen
cd "$(dirname "$0")/../.."
while pgrep -f run_scoop3.sh > /dev/null; do sleep 30; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1 --fg_mode scoop --fg_open 14 --fg_bite 8"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
# round 4: straight up 30 mm (edge 22-30 mm in sc3), then a gentle 2-deg arc to raise the tip further (the edge fell off above ~45 mm straight up), then roll; palm must clear the -x lid
for lf in 40 55; do for rl in 30 45; do run sc4_v4987_u30_a${lf}_r${rl} --fg_v 4987 --fg_up 30 --fg_lift_deg $lf --fg_arc_step 2 --fg_roll_deg $rl; done; done
