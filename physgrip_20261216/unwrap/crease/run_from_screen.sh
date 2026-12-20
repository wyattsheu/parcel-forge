#!/bin/bash
# run_from_screen.sh SCREEN_JSON PREFIX "idx1,idx2,..." [extra args]  -- servo-v2 trial lifts for the reachable screen entries with these candidate idx
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs; SCR=$1; PFX=$2; IDX=$3; shift 3; EXTRA="$*"
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 5000 ./gpu_run.sh $PY unwrap/unwrap_task.py "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
python3 - "$SCR" "$IDX" > $R/${PFX}_list.txt <<'PYX'
import json, sys, numpy as np
O = json.load(open(sys.argv[1])); keep = set(int(x) for x in sys.argv[2].split(",")); import os; P0 = np.load(os.environ.get("SCENE", "unwrap/crease/runs/d0_A_scene.npz"), allow_pickle=True)["P0"]
for o in O:
    if o["idx"] in keep and o["grasp_err"] and o["grasp_err"][0] < 5 and o["grasp_err"][1] < 3:
        g = dict(edge=o["edge"], tip=o["tip"], approach=o["approach"], closing=o["closing"], v=o["v"], ref=P0[o["v"]].round(5).tolist())
        print("%d_%s\t%s\t%s\t%s\t%s" % (o["idx"], "p" if o["sign"] > 0 else "n", o["edge"], o["q_open_mm"], "nan" if o.get("seed") is None else o["seed"], json.dumps(g)))
PYX
while IFS=$'\t' read -r tag edge qo seed gp; do
  run ${PFX}_$tag $COMMON --robot 1 --g_flap $edge --g_pose "$gp" --g_qopen $qo --q7_seed $seed --g_close 6.5 --trial_lift 5,10 --rg_extra 0 --servo_descent 1 --servo_center 1 --servo_lim 10 $EXTRA --out_dir box --video $R/${PFX}_$tag.mp4
done < $R/${PFX}_list.txt
