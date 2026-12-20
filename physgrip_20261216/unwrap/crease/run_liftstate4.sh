#!/bin/bash
# lifted-state dumps at v5025 (shallow insert 6 mm), lift 20/25/30 mm
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
RR=0; COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for up in 0.060 0.060 0.080 0.080; do RR=$((RR+1)); n=ls4_5025_up${up}_r$RR
  for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_task.py $COMMON --lift_v 5025 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up $up --lift_exit 1 --out $R/$n.json > $R/$n.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { sleep 120; continue; }; break; done
done
