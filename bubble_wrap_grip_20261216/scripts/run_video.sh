#!/bin/bash
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/demo; mkdir -p runs logs videos
run(){ n=$1; shift; timeout 2400 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_grip_demo.py --target wrap "$@" --out runs/$n.json > logs/$n.log 2>&1; rc=$?
  echo "[$rc] $n"; grep -hE "^\[H\] (ATTACH|video)|SUMMARY target|Error:" logs/$n.log | cut -c1-200; }
run V_after_attach  --attach 1 --close_target_mm 8.1 --lift_mm 100 --hold_s 1.5 --release 1 --video videos/fr3_grip_AFTER_attach.mp4 &
run V_before_fric   --lift_mm 100 --hold_s 1.5 --video videos/fr3_grip_BEFORE_friction.mp4 &
wait; echo VIDEO DONE
