#!/bin/bash
# free gripper fast screen, NO video (user 2026-12-23): keep the sheet between the pads, then lift 5 cm and hold 2 s.
# Codex: for a flat edge the depth along the fingers ~ bite*cos(el) and centring the pad gap needs dz = -bite*sin(el).
cd "$(dirname "$0")/../.."
while pgrep -f run_float2.sh > /dev/null; do sleep 30; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1 --fg_open 12"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
for v in 4993 5016; do for el in 60 70; do for b in 6 10; do
  dz=$(python3 -c "import math; print(round(-$b*math.sin(math.radians($el)),1))")
  run fgs_v${v}_e${el}_b${b} --fg_v $v --fg_el $el --fg_bite $b --fg_dz $dz
done; done; done
