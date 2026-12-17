#!/bin/bash
# Deformable-plate control: same FR3 hand, same slot as the passing rigid control, wrap material.
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
mkdir -p runs logs
PIN="--target wrap --defplate 1 --grasp pin --grasp_xyz 0.2983,0.0822,0.9517 --axis x --depth_mode fixed"
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py $PIN "$@" --out runs/$n.json > logs/$n.log 2>&1; rc=$?
  s=$(grep -h "SUMMARY target" logs/$n.log | tail -1 | sed 's/.*follow_pad/follow_pad/')
  e=$(grep -h "Traceback" -A30 logs/$n.log | grep -E "Error:|error:" | tail -1 | cut -c1-200)
  echo "[$rc] $n :: ${s:0:300} $e"; }
run DP_E2000_lim &
run DP_E2000_q7.2 --close_target_mm 7.2 &
wait
run DP_E2e6_lim --young 2e6 &
run DP_E2e5_lim --young 2e5 &
wait; echo DEF DONE
