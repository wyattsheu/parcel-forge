#!/bin/bash
# left-arm IK screens of the perpendicular candidates (never screened with the left arm)
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for c in cands_perp cands_perp2 cands_drag_perp; do
  for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 5000 ./gpu_run.sh $PY unwrap/unwrap_task.py $COMMON --ik_screen $R/$c.json --screen_arm L --q7_seeds "0,-1.5,1.5" --out $R/scrL_$c.json > $R/scrL_$c.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/scrL_$c.stdout && { sleep 120; continue; }; break; done
done
