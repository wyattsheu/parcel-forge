#!/bin/bash
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 timeout 2400 ./gpu_run.sh $PY unwrap/unwrap_task.py "$@" --out unwrap/crease/runs/$n.json > unwrap/crease/runs/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" unwrap/crease/runs/$n.stdout && { rm -f unwrap/crease/runs/$n.json; sleep 120; continue; }; return; done; }
COMMON="--refine 2 --maxdepen 20 --bend 30 --young 5e6 --fold_memory 0"
run d0_A $COMMON --settle 20 --out_dir box --video unwrap/crease/runs/d0_A.mp4
[ -f unwrap/crease/runs/d0_A.npz ] && run gate_A $COMMON --init_npz unwrap/crease/runs/d0_A.npz --settle 1 --gate 120 --out_dir box --video unwrap/crease/runs/gate_A.mp4
