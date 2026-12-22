#!/bin/bash
# FR3 contact-physics control (user 2026-12-22, after Codex material report): same real FR3 right-fingertip lift at v4987, same control trajectory (time-based),
# E 5 MPa / bend 30 / original wrap; physics 240 vs 480 Hz with maxLinearVelocity FIXED at 1.44 m/s, solver iterations 64 vs 128.
# Measures: finger-mesh penetration trace (--pen_trace), engagement, rise / hold (slip), mug move.  Lift-only (--lift_exit 1).
cd "$(dirname "$0")/../.."
while pgrep -f run_physctl.sh > /dev/null; do sleep 60; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --maxvel 1.44"
LIFT="--lift_flap j35 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_speed 0.003 --lift_q 0 --lift_q_after 12 --lift_tries 2 --lift_v 4987 --lift_along 0.010 --lift_dwell 2 --lift_exit 1 --pen_trace 1"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 14000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
for r in 1 2; do
  for cfg in "240 64" "480 64" "240 128" "480 128"; do set -- $cfg
    run pc2_h$1_i$2_r$r $LIFT --hz $1 --iters $2
  done
done
