#!/bin/bash
# live two-arm handover short test: right lifts v5025 30 mm + slides 40 mm along the edge; left pinch planned on the live state (3 mm bite)
while pgrep -f "run_handover13.sh" > /dev/null; do sleep 30; done
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for r in 1 2 3 4 5 6; do n=ho14_5025_r$r
  for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 6000 $PY unwrap/unwrap_task.py $COMMON --lift_v 5025 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.025 --lift_along 0.020 --lift_speed 0.003 --lift_q 0 --lift_q_after 12 --ho_open 1 --ho_arc_deg 95 --ho_close 6.0 --handover 1 --lift_tries 2 --ho_di_skip 1 --ho_di_max 24 --ho_bite 10 --g_close 6.5 --out $R/$n.json --video $R/$n.mp4 > $R/$n.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { sleep 120; continue; }; break; done
done
