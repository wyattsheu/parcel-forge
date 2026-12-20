#!/bin/bash
# IK screen of the best moved-state candidates, then in ONE run: left fingertip drag of j35 -> left home -> right servo grasp + trial lift
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 5000 ./gpu_run.sh $PY unwrap/unwrap_task.py $COMMON --ik_screen $R/${CANDS:-cands_drag_j35.json} --screen_arm R --q7_seeds "0,-1.5,1.5" --out $R/scr_${SPFX:-dj35}.json > $R/scr_${SPFX:-dj35}.stdout 2>&1
  grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/scr_${SPFX:-dj35}.stdout && { sleep 120; continue; }; break; done
IDX=$(python3 -c "import json; print(','.join(str(c['idx']) for c in json.load(open('$R/${CANDS:-cands_drag_j35.json}'))))")
SCENE=$R/drag_j35_scene.npz unwrap/crease/run_from_screen.sh $R/scr_${SPFX:-dj35}_screen.json ${TPFX:-dt1} "$IDX" --drag_flap j35 --drag_rows 3 --drag_mm 30 --drag_depth 4 --servo_bite ${BITE:-20}
