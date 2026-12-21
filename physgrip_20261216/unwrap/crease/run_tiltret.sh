#!/bin/bash
# lift retention vs scoop tilt during the climb (no handover): multi-v3 driver code path, single j35 v5025 stage, lift_exit after the hold
cd "$(dirname "$0")/../.."
while pgrep -f "run_multi2.sh" > /dev/null; do sleep 60; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for r in 1 2 3; do for tl in 0 15 25; do n=tr_t${tl}_r$r
  for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_multi.py $COMMON --lift_flap j35 --lift_v 5025 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_along 0.020 --lift_speed 0.003 --lift_q 0 --lift_q_after 12 --lift_tries 2 --lift_tilt $tl --lift_exit 1 --out $R/$n.json > $R/$n.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { sleep 120; continue; }; break; done
done; done
