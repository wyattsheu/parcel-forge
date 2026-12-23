#!/bin/bash
# round 8: best so far sc7_a55k_rv55 (arc 55 deg lifted the edge 54.7 mm; reverse roll kept the edge at the inner pad tip to 51 deg; lid only at 51 deg) - add a hook move after the roll
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1 --fg_mode scoop --fg_open 14 --fg_bite 8 --fg_v 4987 --fg_up 30 --fg_lift_deg 55 --fg_arc_step 2 --fg_arc_keep 1 --fg_roll_pivot inner --fg_roll_center 0 --fg_roll_dir -1"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
run sc8_rv45_h12_10_8 --fg_roll_deg 45 --fg_hook 12,10,8
run sc8_rv45_h15_14_10 --fg_roll_deg 45 --fg_hook 15,14,10
run sc8_rv36_h12_10_8 --fg_roll_deg 36 --fg_hook 12,10,8
