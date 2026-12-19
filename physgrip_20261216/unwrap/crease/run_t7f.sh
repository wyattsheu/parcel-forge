#!/bin/bash
# v4992 poses (15 mm clearance under the edge) with the fingers opened 20 mm instead of 10 mm
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 5000 ./gpu_run.sh $PY unwrap/unwrap_task.py "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
while IFS=$'\t' read -r tag edge qo seed gp; do
  run t7f_$tag $COMMON --robot 1 --g_flap $edge --g_pose "$gp" --g_qopen $qo --q7_seed $seed --g_close 6.5 --trial_lift 5,10 --servo_descent 1 --servo_lim 15 --servo_center 1 --assist_L 1 --assist_rows 12 --assist_cols 0 --assist_press 4 --rg_extra 0 --out_dir box --video $R/t7f_$tag.mp4
done < $R/t7f_list.txt
