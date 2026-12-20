#!/bin/bash
# lifted-state dumps at other planned-free lift sites (more room from the carton wall): j35 v4994/v4995, closing outward
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for cfg in "4995 0.010" "4994 0.010" "4995 0.014" "4994 0.014"; do set -- $cfg; n=ls3_$1_b$2
  for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_task.py $COMMON --lift_v $1 --lift_orient out --lift_below $2 --lift_out 0.018 --lift_in 0.006 --lift_up 0.030 --lift_exit 1 --out $R/$n.json > $R/$n.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { sleep 120; continue; }; break; done
done
