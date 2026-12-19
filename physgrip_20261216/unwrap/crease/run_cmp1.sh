#!/bin/bash
# First full-scene comparison (bend 30, same thickness / density / friction / authored start shape): A authored rest + flat bend,
# B near-isometric rest + its folded bend (crease memory), C near-isometric rest + flat bend.  D0 (no arm, lids open, 20 s) then
# the ideal-plate release diagnostic from 120 deg on the D0 state.  Retries runs killed by GPU out-of-memory.
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh
run() { local n=$1; shift; for tr in $(seq 1 10); do GPU_SLOTS=1 timeout 2400 ./gpu_run.sh $PY unwrap/unwrap_task.py "$@" --out unwrap/crease/runs/$n.json > unwrap/crease/runs/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" unwrap/crease/runs/$n.stdout && { rm -f unwrap/crease/runs/$n.json; sleep 120; continue; }; return; done; }
COMMON="--refine 2 --maxdepen 20 --bend 30 --young 5e6"
for cfg in "A --fold_memory 0" "B --fold_memory 1 --rest_npy unwrap/crease/iso_rest_r2.npy" "C --fold_memory 0 --rest_npy unwrap/crease/iso_rest_r2.npy"; do
  set -- $cfg; c=$1; shift
  run d0_$c $COMMON "$@" --settle 20 --out_dir box --video unwrap/crease/runs/d0_$c.mp4
  [ -f unwrap/crease/runs/d0_$c.npz ] && run gate_$c $COMMON "$@" --init_npz unwrap/crease/runs/d0_$c.npz --settle 1 --gate 120 --out_dir box --video unwrap/crease/runs/gate_$c.mp4
done
