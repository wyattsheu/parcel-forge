#!/bin/bash
# user 2026-12-24 (after friction): compare the sheet mesh - the same fr3c_r14 held state bilinearly resampled to refine 3 (4.7 mm grid) - and, separately, a lift tilted
# away from the parked support (the straight lift met it at 40 mm). Short, no video; same grasp, same unload.
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
B="--young 5e6 --bend 30 --fold_memory 0 --settle 0 --maxdepen 20 --float_grip 1 --fg_two 1 --fg_plan 1 --fg_anchor 0.30,0.0,1.20 --fg_anchor2 0.30,-0.15,1.45 --fg_close 6.5 --fg_box_abort 100 --fg_unload_step 1.0 --fg_force_diag 1"
GPU_SLOTS=1 ./gpu_run.sh timeout 3600 $PY unwrap/unwrap_multi.py $B --refine 3 --init_npz $R/fr3c_r14_r3_state_init.npz --fg_state $R/fr3c_r14_r3_qp0.npz --fg_pick $R/fr3c_r14_r3_pick.json --out $R/fgm_r3.json > $R/fgm_r3.stdout 2>&1
GPU_SLOTS=1 ./gpu_run.sh timeout 2400 $PY unwrap/unwrap_multi.py $B --refine 2 --init_npz $R/fr3c_r14_state_init.npz --fg_state $R/fr3c_r14_j35_s0_qp0.npz --fg_pick $R/fr3c_r14_pick.json --fg_lift_away 0.5 --out $R/fgm_away.json > $R/fgm_away.stdout 2>&1
rm -f unwrap/crease/runs/HOLD_FGS
