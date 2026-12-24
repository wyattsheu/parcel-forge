#!/bin/bash
# straight lifts stretch the flap against its own elasticity (load slip 0.15 mm per mm, friction / mesh do not fix it) -> move the pinch on an arc round the live fold
# (the flap's own opening motion) up to 150 deg, hold 2 s when the hand is 50 mm up, release. Same r14 held state / grasp / unload; two repeats (grip check spread). No video.
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
B="--young 5e6 --bend 30 --fold_memory 0 --settle 0 --maxdepen 20 --float_grip 1 --fg_two 1 --fg_plan 1 --fg_anchor 0.30,0.0,1.20 --fg_anchor2 0.30,-0.15,1.45 --fg_close 6.5 --fg_box_abort 100 --fg_unload_step 1.0 --fg_force_diag 1"
for t in e f; do
  GPU_SLOTS=1 ./gpu_run.sh timeout 2400 $PY unwrap/unwrap_multi.py $B --refine 2 --init_npz $R/fr3c_r14_state_init.npz --fg_state $R/fr3c_r14_j35_s0_qp0.npz --fg_pick $R/fr3c_r14_pick.json --fg_lift_arc 150 --out $R/fga_$t.json > $R/fga_$t.stdout 2>&1
done
