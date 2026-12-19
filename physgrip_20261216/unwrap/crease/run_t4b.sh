#!/bin/bash
# rerun the trial lifts for every reachable entry of the t4 screen (pre-pose tolerance 10 mm, grasp 5 mm)
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 5000 ./gpu_run.sh $PY unwrap/unwrap_task.py "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
python3 - "$R/scr_t4_screen.json" > $R/t4b_list.txt <<'PYX'
import json, sys, numpy as np
O = json.load(open(sys.argv[1])); P0 = np.load("unwrap/crease/runs/d0_A_scene.npz", allow_pickle=True)["P0"]
for o in O:
    if o["grasp_err"] and o["grasp_err"][0] < 5 and o["grasp_err"][1] < 3:
        g = dict(edge=o["edge"], tip=o["tip"], approach=o["approach"], closing=o["closing"], v=o["v"], ref=P0[o["v"]].round(5).tolist())
        print("%d_%s\t%s\t%s\t%s\t%s" % (o["idx"], "p" if o["sign"] > 0 else "n", o["edge"], o["q_open_mm"], "nan" if o.get("seed") is None else o["seed"], json.dumps(g)))
PYX
while IFS=$'\t' read -r tag edge qo seed gp; do
  run t4b_$tag $COMMON --robot 1 --g_flap $edge --g_pose "$gp" --g_qopen $qo --q7_seed $seed --g_close 6.5 --trial_lift 5,10 --rg_extra 0 --out_dir box --video $R/t4b_$tag.mp4
done < $R/t4b_list.txt
