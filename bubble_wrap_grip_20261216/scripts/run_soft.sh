#!/bin/bash
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
PIN="--defplate 1 --grasp pin --grasp_xyz 0.2983,0.0822,0.9517 --axis x --depth_mode fixed"
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --target wrap $PIN "$@" --out runs/$n.json > logs/$n.log 2>&1; }
run S_E2e6 --young 2e6 & run S_E2e5 --young 2e5 & wait
run S_E2e4 --young 2e4 & run S_q7.6 --close_target_mm 7.6 & wait
run S_q7.6_f5 --close_target_mm 7.6 --mfric 5 --finger_fric 5 & run S_E2e6_f5 --young 2e6 --mfric 5 --finger_fric 5 & wait
echo SOFT DONE
