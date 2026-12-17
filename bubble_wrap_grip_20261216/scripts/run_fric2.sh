#!/bin/bash
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
mkdir -p runs logs
PIN="--defplate 1 --grasp pin --grasp_xyz 0.2983,0.0822,0.9517 --axis x --depth_mode fixed"
STEEP="--grasp pin --grasp_xyz 0.2331,0.0378,0.9295 --axis -114.6 --close_target_mm 7.2"
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --target wrap "$@" --out runs/$n.json > logs/$n.log 2>&1; rc=$?
  s=$(grep -h "SUMMARY target" logs/$n.log | tail -1 | sed 's/.*follow_pad/follow_pad/; s/| inv_tets.*vmax close=/| vmax close=/; s/ (near.*//')
  e=$(grep -h "Traceback" -A40 logs/$n.log | grep -E "Error:" | tail -1 | cut -c1-200)
  echo "[$rc] $n :: ${s:0:260} $e"; }
run DP_base      $PIN &
run DP_f5        $PIN --mfric 5 --finger_fric 5 &
wait
run W71_base     $STEEP &
run W71_f5       $STEEP --mfric 5 --finger_fric 5 &
wait; echo FRIC2 DONE
