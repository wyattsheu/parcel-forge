#!/bin/bash
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 5000 ./gpu_run.sh $PY unwrap/unwrap_task.py "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
while IFS=$'\t' read -r tag edge qo seed gp; do
  run dt6_$tag $COMMON --robot 1 --g_flap $edge --g_pose "$gp" --g_qopen $qo --q7_seed $seed --g_close 6.5 --trial_lift 5,10 --rg_extra 0 --servo_descent 1 --servo_center 1 --servo_lim 10 --servo_bite 3 --max_tilt 90 --hold_gap 0.15 --hold_f 0.2 --drag_flap j35 --drag_rows 3 --drag_mm 30 --drag_depth 4 --out_dir box --video $R/dt6_$tag.mp4
done < $R/dt6_list.txt
