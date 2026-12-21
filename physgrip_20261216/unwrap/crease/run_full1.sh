#!/bin/bash
# FULL-CHAIN test (not a short test): ho10 r3 recipe + handover + flap opening (arc 95 deg -> over the lid lip -> lay) + release with continuous springback
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for r in 1 2 3 4 5 6; do n=full1_r$r
  for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 7000 $PY unwrap/unwrap_task.py $COMMON --lift_v 5025 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_along 0.020 --lift_speed 0.003 --lift_q 0 --lift_q_after 12 --lift_tries 2 --handover 1 --ho_bite 10 --ho_di_skip 1 --ho_di_max 24 --g_close 6.5 --ho_open 1 --ho_arc_deg 95 --out $R/$n.json --video $R/$n.mp4 > $R/$n.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; break; done
done
