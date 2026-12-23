#!/bin/bash
# overnight 2026-12-22 (multi-v18): screen-verified swap pose first, then positive-control geometry (v5025, RIGHT arm supports on its own side, LEFT pinches) on the current driver (multi-v17: full grip check + retries on the same snapshot,
# off-normal-first ordering) and the fast planner with OFF_MAX=35 (Codex screen of ho10 r3: 89 candidates <= 35 deg, best v5016 tilt 70 off 6). Full chain incl. arc, lay, release.
cd "$(dirname "$0")/../.."
while pgrep -f "smp_r2.json" > /dev/null; do sleep 30; done
export OFF_MAX=35
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
LIFT="--lift_flap j35 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_speed 0.003 --lift_q 0 --lift_q_after 12 --lift_tries 2"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 14000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
# multi-v24 CLOSED-LOOP (user 2026-12-23: EdgeClose close + live-hinge feedback peel). multi-v22 sampling (2/9 swap runs had candidates, decided at the lift): short runs, early exit when no candidate; a run with candidates goes through grip check, support release (v21 trackable retreat), arc, lay, release
chk() { grep -q '"result": "opened_and_released"' $R/${1}_j35_s0_handover.json 2>/dev/null && exit 0; }
for r in 1 2 3 4 5 6 7 8 9 10; do
  run fb_r$r $LIFT --swap_arms 1 --lift_v 4987 --lift_tilt 50 --lift_tilt_hold 1 --lift_along 0.005 --ho_early 1 --ho_skip_full 1 --handover 1 --ho_attempts 8 --ho_bite 3 --ho_di_skip 1 --ho_di_max 24 --g_close 6.5 --ho_open 1 --ho_arc_deg 95 --sup_release open_back --fb_close 1 --fb_peel 1 --video $R/fb_r$r.mp4; chk fb_r$r
  if [ $((r % 3)) -eq 0 ]; then run fbv25_r$r $LIFT --lift_v 5025 --lift_along 0.020 --ho_early 1 --ho_skip_full 1 --handover 1 --ho_attempts 8 --ho_bite 3 --ho_di_skip 1 --ho_di_max 24 --g_close 6.5 --ho_open 1 --ho_arc_deg 95 --fb_close 1 --fb_peel 1 --video $R/fbv25_r$r.mp4; chk fbv25_r$r; fi
done
