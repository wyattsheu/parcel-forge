#!/bin/bash
# free gripper SCOOP -> arc-lift round the live hinge -> open -> roll about the tip line -> close (support never released); no video screen
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1 --fg_mode scoop --fg_open 14 --fg_bite 8"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
# round 2: FR3-proven scoop sites (v4987, v5025 engaged 16-25 mm with the same insert), smaller rolls to keep the palm off the -x lid (fyp 326 N at 48 deg in sc_v4993_l30_r50)
for v in 4987 5025; do for lf in 30 45; do for rl in 30 45; do run sc2_v${v}_l${lf}_r${rl} --fg_v $v --fg_lift_deg $lf --fg_roll_deg $rl; done; done; done
