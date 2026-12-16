#!/bin/bash
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
PIN="--defplate 1 --grasp pin --grasp_xyz 0.2983,0.0822,0.9517 --axis x --depth_mode fixed"
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --target wrap $PIN "$@" --out runs/$n.json > logs/$n.log 2>&1
  d=$(grep -h "DEFPLATE" logs/$n.log | cut -c1-80); q=$(grep -hE "\] closed +q1" logs/$n.log | grep -oE "pad gap [0-9.]+ mm")
  echo "$n | $d | $q"; }
run G14 --defplate_grid_mm 14 &
run G7  --defplate_grid_mm 7 &
wait
run G4  --defplate_grid_mm 4 &
run G14_f5 --defplate_grid_mm 14 --mfric 5 --finger_fric 5 &
wait; echo GRID DONE
