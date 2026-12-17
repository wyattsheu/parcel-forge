#!/bin/bash
# Mass-ratio hypothesis: wrap vertices ~6 mg vs finger 34 g + 20 N drive. Raise wrap density.
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
PIN="--defplate 1 --grasp pin --grasp_xyz 0.2983,0.0822,0.9517 --axis x --depth_mode fixed"
STEEP="--grasp pin --grasp_xyz 0.2331,0.0378,0.9295 --axis -114.6"
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --target wrap "$@" --out runs/$n.json > logs/$n.log 2>&1; }
run M_DP_d2500  $PIN --density 2500 &
run M_DP_d25000 $PIN --density 25000 &
wait
run M_W_d2500   $STEEP --density 2500 &
run M_W_d25000  $STEEP --density 25000 &
wait; echo MASS DONE
