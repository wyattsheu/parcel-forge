#!/bin/bash
# TWO free blue grippers + collision-checked pinch target from handover_plan3 (two_b12: hand-picked target 4 cm from the support jammed gripper 1 into gripper 2, 150-172 mm error).  Was: TWO free blue grippers (same model): gripper 2 props the j35 edge at v4987 (proven: 30 mm up + 55-deg vertical-hand arc), gripper 1 pinches the steep raised patch 6-14 columns away
# (closing axis = live local normal, fingers enter from the edge, live re-centring), full grip check, then the support lets go, lift 50 mm + 2 s hold, carry, release. No video screen first.
cd "$(dirname "$0")/../.."
while pgrep -f run_two_plan14.sh > /dev/null; do sleep 30; done



PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1 --fg_two 1 --fg_anchor 0.30,0.0,1.20 --fg_anchor2 0.30,-0.15,1.45 --fg_v2 4987 --fg_up 30 --fg_lift_deg 55 --fg_arc_step 2 --fg_open 14 --fg_dz 0 --fg_close 6.5"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3600 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
for r in 121 122 123 124 125 126 127 128; do run two_plan_r$r --fg_plan 1 --fg_bite 8 --fg_lift_deg 55 --fg_close 5.84 --fg_box_abort 100 --fg_v2 5025 --fg_anchor2 0.30,0.15,1.45 --fg_park 0.32,-0.12,1.35; grep -q "\"result\": \"released_after_carry\"" $R/two_plan_r$r.json && break; done
