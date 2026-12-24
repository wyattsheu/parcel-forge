#!/bin/bash
# DIRECT PULL (user 2026-12-24): after the verified grip the pinching arm pulls the whole sheet up (10/30/50 + 2 s hold, then 100/150 or flip when taut), support kept. Base: option (c): back to the real FR3 arms with the swrev_r1 configuration (the only FR3 handover that passed the full grip check: 6 pts, +0.57 mm, 0.33/0.48 N, 108 mm2, follow 2.88 mm, slip 0.52 mm)
# now with the joint-limit-aware support retreat (v21) and the closed-loop flap opening (--fb_peel). Video on. Stops at the first opened_and_released.
cd "$(dirname "$0")/../.."
while [ -f unwrap/crease/runs/HOLD_FGS ] || pgrep -f "run_fgstate|run_fgfric|run_fgpalm|run_fgmesh|run_fgarc" > /dev/null; do sleep 30; done

export OFF_MAX=35
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
LIFT="--lift_flap j35 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_speed 0.003 --lift_q 0 --lift_q_after 12 --lift_tries 2"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 14000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
for r in 5 6 7 8; do
  run dp_r$r $LIFT --swap_arms 1 --lift_v 4987 --lift_tilt 50 --lift_tilt_hold 1 --lift_along 0.020 --ho_early 1 --ho_skip_full 1 --handover 1 --ho_attempts 8 --ho_bite 3 --ho_di_skip 1 --ho_di_max 24 \
      --g_close 6.5 --ho_open 1 --ho_arc_deg 95 --sup_release open_back --slide_sign -1 --fb_peel 1 --fb_close 1 --direct_pull 1 --video $R/dp_r$r.mp4
  grep -q '"result": "opened_and_released"' $R/dp_r${r}_j35_s0_handover.json 2>/dev/null && break
done
