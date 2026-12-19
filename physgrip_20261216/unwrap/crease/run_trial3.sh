#!/bin/bash
# IK screen a candidate file (right arm, q7 seeds), then trial lifts (5,10 mm) on every reachable (idx,sign) up to 4,
# with q7 seed, pre-descent re-measure (v/ref from the static scene), hold gate and collision monitor.  Usage: run_trial3.sh CANDS PREFIX
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs; CANDS=$1; PFX=$2
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 5000 ./gpu_run.sh $PY unwrap/unwrap_task.py "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
run scr_$PFX $COMMON --ik_screen $CANDS --screen_arm R --q7_seeds "0,-1.5,1.5"
python3 - "$R/scr_${PFX}_screen.json" > $R/${PFX}_list.txt <<'PYX'
import json, sys, numpy as np
O = json.load(open(sys.argv[1])); P0 = np.load("unwrap/crease/runs/d0_A_scene.npz", allow_pickle=True)["P0"]; n = 0
for o in O:
    if o["grasp_err"] and o["grasp_err"][0] < 5 and o["grasp_err"][1] < 3 and n < 6:
        g = dict(edge=o["edge"], tip=o["tip"], approach=o["approach"], closing=o["closing"], v=o["v"], ref=P0[o["v"]].round(5).tolist())
        print("%d_%s\t%s\t%s\t%s\t%s" % (o["idx"], "p" if o["sign"] > 0 else "n", o["edge"], o["q_open_mm"], "nan" if o.get("seed") is None else o["seed"], json.dumps(g))); n += 1
PYX
while IFS=$'\t' read -r tag edge qo seed gp; do
  run ${PFX}_$tag $COMMON --robot 1 --g_flap $edge --g_pose "$gp" --g_qopen $qo --q7_seed $seed --g_close 6.5 --trial_lift 5,10 --rg_extra 0 --servo_descent 1 --servo_center 1 --servo_lim 10 --out_dir box --video $R/${PFX}_$tag.mp4
done < $R/${PFX}_list.txt
