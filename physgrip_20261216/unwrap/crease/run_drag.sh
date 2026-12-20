#!/bin/bash
# contact-only pre-move (left fingertip drags the top flap toward its hinge), dump the moved state, then sweep + full-path sheet filter on it
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; VPY=/isaac-sim/test_scripts/isaacsim6/venv/bin/python; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 5000 ./gpu_run.sh $PY unwrap/unwrap_task.py "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
for fl in j35 j0; do
  run drag_$fl $COMMON --drag_flap $fl --drag_rows 3 --drag_mm 30 --drag_depth 4
  if [ -f $R/drag_${fl}_scene.npz ]; then
    STRIP=1 $VPY unwrap/sweep_faceon.py $R/drag_${fl}_scene.npz $R/faceon_drag_${fl}.json > $R/sweep_drag_${fl}.log 2>&1
    $VPY unwrap/crease/path_sheet_filter.py $R/drag_${fl}_scene.npz $R/faceon_drag_${fl}.json $R/path_sheet_drag_${fl}.json > $R/pathf_drag_${fl}.log 2>&1
  fi
done
