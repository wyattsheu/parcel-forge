#!/bin/bash
# support-pose search (advisor 2026-12-22): swap arms, v4987, lift-only (~2 min each). Verified grips (ho10/11/12 at v5025) pinched STEEP sheet (tilt 53-75 deg) at off-normal 0-6 deg;
# all swap runs pinched near-flat sheet (13-37 deg) at 51-59 deg. Vary tilt (50/55, between the 45-deg joint-2 clamp and the flat 60-deg edge) and lift height; plan offline on each dump with OFF_MAX.
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
for tl in 50 55; do for up in 0.025 0.040 0.055; do
  run ss_t${tl}_u${up#0.} --lift_flap j35 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up $up --lift_speed 0.003 --lift_q 0 --lift_q_after 12 --lift_tries 2 \
      --swap_arms 1 --lift_v 4987 --lift_tilt $tl --lift_tilt_hold 1 --lift_along 0.005 --lift_dwell 1 --lift_exit 1
done; done
