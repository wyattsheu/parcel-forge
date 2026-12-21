#!/bin/bash
# lift retention vs right-finger opening during the fingertip lift (no handover): catch at 10 mm, lift 25 mm, slide 20 mm, hold 2 s
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for cfg in "6 1" "12 1" "0 1" "6 2" "12 2" "0 2"; do set -- $cfg; n=lq_q$1_r$2
  for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_task.py $COMMON --lift_v 5025 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_along 0.020 --lift_speed 0.003 --lift_tries 2 --lift_q $1 --lift_exit 1 --out $R/$n.json > $R/$n.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { sleep 120; continue; }; break; done
done
