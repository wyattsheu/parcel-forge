#!/bin/bash
# self-collision filter test (user 2026-12-24): PhysX ignores the flat filter pose and falls back to the wrapped bind pose; with selfcol_filt 6 mm, 477 interlayer vertex pairs are
# within 6 mm in that pose and get filtered. Settle the original wrap (no arms; free gripper parked high, fg_diag exit) with 6 mm vs 3.5 mm and count interlayer crossings.
cd "$(dirname "$0")/../.."
while pgrep -f "dp_r3.json" > /dev/null; do sleep 30; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
for f in 0.006 0.0035; do
  GPU_SLOTS=1 ./gpu_run.sh timeout 1800 $PY unwrap/unwrap_multi.py --young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 10 --maxdepen 20 --float_grip 1 --settle_dump 1 --selfcol_filt $f --out $R/selfcol_f${f}.json > $R/selfcol_f${f}.stdout 2>&1
done
