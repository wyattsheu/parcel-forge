#!/bin/bash
# after the running IK screen: screen 12 strip candidates (right arm), then short trial lifts (5, 10 mm) on up to 4 reachable
# ones from the same initial state (d0_A, bend 30, original four-fold), hold check after close, collision monitor, rg_extra 0.
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 5000 ./gpu_run.sh $PY unwrap/unwrap_task.py "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
while pgrep -f "scrA_R.json" >/dev/null; do sleep 30; done
run scrS_R $COMMON --ik_screen $R/cands_strip12.json --screen_arm R --q7_seeds "0,-1.5,1.5"
python3 - <<'PYX' > $R/trial_list.txt
import json
O = json.load(open("unwrap/crease/runs/scrS_R_screen.json")); seen = set(); out = []
for o in O:
    if o["grasp_err"] and o["grasp_err"][0] < 5 and o["grasp_err"][1] < 3 and o["idx"] not in seen:
        seen.add(o["idx"]); g = dict(edge=o["edge"], tip=o["tip"], approach=o["approach"], closing=o["closing"]); out.append((o["idx"], o["edge"], o["q_open_mm"], json.dumps(g)))
for r in out[:4]: print("%d\t%s\t%s\t%s" % r)
PYX
while IFS=$'\t' read -r idx edge qo gp; do
  run trial_$idx $COMMON --robot 1 --g_flap $edge --g_pose "$gp" --g_qopen $qo --g_close 6.5 --trial_lift 5,10 --rg_extra 0 --out_dir box --video $R/trial_$idx.mp4
done < $R/trial_list.txt
