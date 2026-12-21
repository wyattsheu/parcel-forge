#!/bin/bash
# retention of the lifted edge vs slide length/speed (no handover): engage closed, open 12, lift 25 mm @3 mm/s, slide, hold 2 s
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for r in 1 2 3; do for cfg in "0.005" "0.0"; do set -- $cfg; n=sri_x$1_r$r
  for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_task.py $COMMON --lift_v 5025 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_along 0.015 --lift_speed 0.003 --slide_speed 0.0015 --lift_in_extra $1 --lift_tries 2 --lift_q 0 --lift_q_after 12 --lift_exit 1 --out $R/$n.json > $R/$n.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { sleep 120; continue; }; break; done
done; done
