#!/bin/bash
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
PIN="--defplate 1 --grasp pin --grasp_xyz 0.2983,0.0822,0.9517 --axis x --depth_mode fixed --defplate_grid_mm 7"
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --target wrap $PIN "$@" --out runs/$n.json > logs/$n.log 2>&1; }
run L2      --defplate_layers 2 & run L4 --defplate_layers 4 & wait
run L4_t8   --defplate_layers 4 --defplate_thick_mm 8 & run L6_t8 --defplate_layers 6 --defplate_thick_mm 8 & wait
echo LAYERS DONE
