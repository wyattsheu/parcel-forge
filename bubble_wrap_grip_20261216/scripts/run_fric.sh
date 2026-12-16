#!/bin/bash
# Friction sweep, one run per cell, FR3 real hand, Isaac Sim 6.0.1.
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
mkdir -p runs logs
PIN="--defplate 1 --grasp pin --grasp_xyz 0.2983,0.0822,0.9517 --axis x --depth_mode fixed"
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --target wrap "$@" --out runs/$n.json > logs/$n.log 2>&1; rc=$?
  s=$(grep -h "SUMMARY target" logs/$n.log | tail -1 | sed 's/.*follow_pad/follow_pad/; s/| inv_tets.*vmax close=/| vmax close=/; s/ (near.*//')
  e=$(grep -h "Traceback" -A40 logs/$n.log | grep -E "Error:" | tail -1 | cut -c1-200)
  echo "[$rc] $n :: ${s:0:260} $e"; }
run F1_q7.2_f2   --close_target_mm 7.2 --mfric 2 --finger_fric 2 &
run F2_q7.2_f5   --close_target_mm 7.2 --mfric 5 --finger_fric 5 &
wait
run F3_lim_f5    --mfric 5 --finger_fric 5 &
run F4_q7.2_f20  --close_target_mm 7.2 --mfric 20 --finger_fric 20 &
wait
run DP_base      $PIN &
run DP_f5        $PIN --mfric 5 --finger_fric 5 &
wait; echo FRIC DONE
