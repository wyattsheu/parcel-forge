#!/bin/bash
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/demo; mkdir -p runs logs
STEEP="--grasp pin --grasp_xyz 0.2331,0.0378,0.9295 --axis -114.6"
run(){ n=$1; shift; timeout 1500 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_grip_demo.py --target wrap "$@" --out runs/$n.json > logs/$n.log 2>&1; rc=$?
  echo "[$rc] $n"; grep -hE "^\[H\] (ATTACH|TARGET)|SUMMARY target|video|Error:" logs/$n.log | sed 's/| inv_tets.*vmax close=/| vmax close=/' | cut -c1-330; }
run A1_steep $STEEP --attach 1 --close_target_mm 8.1 --release 1 &
run A2_auto  --attach 1 --close_target_mm 8.1 --release 1 &
wait; echo DEMO DONE
