#!/bin/bash
# material gate (advisor): bend 300 on the original rest - D0, ideal-plate release diagnostic, then the face-on sweep for plough counts;
# plus the pad rig at E 5e6 / bend 30 / 7 mm with the sheet squarely between the pads (can the hold gate pass at all?)
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 3000 ./gpu_run.sh $PY "$@" > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { sleep 120; continue; }; return; done; }
run d0_A300 unwrap/unwrap_task.py --refine 2 --maxdepen 20 --bend 300 --young 5e6 --fold_memory 0 --settle 20 --out_dir box --video $R/d0_A300.mp4 --out $R/d0_A300.json
[ -f $R/d0_A300.npz ] && run gate_A300 unwrap/unwrap_task.py --refine 2 --maxdepen 20 --bend 300 --young 5e6 --fold_memory 0 --init_npz $R/d0_A300.npz --settle 1 --gate 120 --out_dir box --video $R/gate_A300.mp4 --out $R/gate_A300.json
[ -f $R/d0_A300_scene.npz ] && STRIP=1 /isaac-sim/test_scripts/isaacsim6/venv/bin/python unwrap/sweep_faceon.py $R/d0_A300_scene.npz $R/faceon_A300_strip.json > $R/sweep_A300.log 2>&1
run padrig_b30 ../grip_debug_20261216/coupling/pad_rig.py --plate surface --thick_mm 4 --grid_mm 7 --young 5e6 --bend 30 --density 25 --fric 0.8 --ro 0.002 --co 0.006 --maxdepen 20 --stiff 3000 --target_gap 1.8 --out $R/padrig_b30.json
