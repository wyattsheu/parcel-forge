#!/bin/bash
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_task.py $COMMON --lift_v 4993 --out $R/lift_4993.json --video $R/lift_4993.mp4 > $R/lift_4993.stdout 2>&1
  grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/lift_4993.stdout && { sleep 120; continue; }; break; done
