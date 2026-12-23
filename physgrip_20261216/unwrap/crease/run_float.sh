#!/bin/bash
# free-floating copy of the blue FR3 gripper (user 2026-12-23): physics diagnostic platform, original wrap / material / carton / mug, arms parked.
# Waits for the running FR3 runs. Fingers come in from outside the j35 edge, 30 deg down, closing axis ~vertical (one pad above, one below the sheet).
cd "$(dirname "$0")/../.."
while pgrep -f "fb_r1.json|pu_sw_t0_r1.json|pu_v25_r1.json|pu_sw_t25_r1.json" > /dev/null; do sleep 30; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 6000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
run fg_o12_dz3 --fg_open 12 --fg_dz 3 --fg_el 30 --fg_bite 10 --video $R/fg_o12_dz3.mp4
run fg_o20_dz10 --fg_open 20 --fg_dz 10 --fg_el 30 --fg_bite 10 --video $R/fg_o20_dz10.mp4
