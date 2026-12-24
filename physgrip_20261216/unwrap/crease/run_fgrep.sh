#!/bin/bash
# advisor 2026-12-24: (1) support unload now detected from the edge no longer following the support down (the hull-distance test read 0 contacts while it was holding);
# (2) pinned-layer watch logged every lift step (j35 vertices under j0 and the j0 vertices over them); (3) n = 3 repeats of the baseline straight lift, then the lowest-column
# r14 candidate (v4991, col 21) as a pinning probe. Same r14 held state; short, no video.
cd "$(dirname "$0")/../.."
while pgrep -f "dp_r5.json" > /dev/null; do sleep 20; done
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
B="--young 5e6 --bend 30 --fold_memory 0 --settle 0 --maxdepen 20 --float_grip 1 --fg_two 1 --fg_plan 1 --fg_anchor 0.30,0.0,1.20 --fg_anchor2 0.30,-0.15,1.45 --fg_close 6.5 --fg_box_abort 100 --fg_unload_step 1.0 --fg_force_diag 1 --refine 2 --init_npz $R/fr3c_r14_state_init.npz --fg_state $R/fr3c_r14_j35_s0_qp0.npz"
for t in 1 2 3; do GPU_SLOTS=1 ./gpu_run.sh timeout 2400 $PY unwrap/unwrap_multi.py $B --fg_pick $R/fr3c_r14_pick.json --out $R/fgu_r$t.json > $R/fgu_r$t.stdout 2>&1; done
GPU_SLOTS=1 ./gpu_run.sh timeout 2400 $PY unwrap/unwrap_multi.py $B --fg_pick $R/fr3c_r14_pick_col21.json --out $R/fgu_col21.json > $R/fgu_col21.stdout 2>&1
