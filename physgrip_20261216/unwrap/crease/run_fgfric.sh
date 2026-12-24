#!/bin/bash
# user 2026-12-24: load slip confirmed (fgs_u1.0_c6.5_fdiag: verified pinch, then slip 1.9 -> 5.8 mm over 5-35 mm of lift, lost at 40 mm). Single-variable pad friction tests from the
# same r14 held state / grasp pose, short, no video: baseline repeat (run-to-run spread), pad dynamic friction 0.8 -> 1.0, pad friction combine mode average -> max. DIAGNOSTIC overrides.
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
for t in base_rep dyn1.0 comb_max; do
  X=""; [ $t = dyn1.0 ] && X="--finger_dyn 1.0"; [ $t = comb_max ] && X="--finger_combine max"
  GPU_SLOTS=1 ./gpu_run.sh timeout 2400 $PY unwrap/unwrap_multi.py --young 5e6 --bend 30 --fold_memory 0 --init_npz $R/fr3c_r14_state_init.npz --refine 2 --settle 0 --maxdepen 20 \
      --float_grip 1 --fg_two 1 --fg_plan 1 --fg_anchor 0.30,0.0,1.20 --fg_anchor2 0.30,-0.15,1.45 --fg_close 6.5 --fg_box_abort 100 \
      --fg_state $R/fr3c_r14_j35_s0_qp0.npz --fg_pick $R/fr3c_r14_pick.json --fg_unload_step 1.0 --fg_force_diag 1 $X --out $R/fgf_${t}.json > $R/fgf_${t}.stdout 2>&1
done
rm -f unwrap/crease/runs/HOLD_FGS
