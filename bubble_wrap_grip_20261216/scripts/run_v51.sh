#!/bin/bash
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
PIN="--defplate 1 --grasp pin --grasp_xyz 0.2983,0.0822,0.9517 --axis x --depth_mode fixed"
STEEP="--grasp pin --grasp_xyz 0.2331,0.0378,0.9295 --axis -114.6"
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh env OMNI_KIT_ACCEPT_EULA=YES /isaac-sim/python.sh fr3_pinch_harness.py --target wrap "$@" --out runs/$n.json > logs/$n.log 2>&1; }
run V51_DP  $PIN &
run V51_W   $STEEP &
wait; echo V51 DONE
