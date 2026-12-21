#!/bin/bash
# slide-length control RERUN with the corrected (purely along-edge) slide, driver multi-v4; lift-only, equal dwell 9 s
cd "$(dirname "$0")/../.."
while pgrep -f "run_slidectl.sh" > /dev/null; do sleep 60; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
LIFT="--lift_flap j35 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_speed 0.003 --lift_q 0 --lift_q_after 12 --lift_tries 2"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 6000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
for r in 1 2; do for v in 4987 4988 5025; do for al in 0.0 0.010 0.020; do
  run sc4_v${v}_al${al}_r$r $LIFT --lift_v $v --lift_along $al --lift_dwell 9.0 --lift_exit 1
done; done; done
