#!/bin/bash
# Grasps where the closing axis crosses the sheet. One run per cell.
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --target wrap "$@" --out runs/$n.json > logs/$n.log 2>&1; rc=$?
  t=$(grep -h "^\[H\] TARGET:" logs/$n.log | tail -1 | grep -oE '"(v|type|edge_gap_mm|straddle_actual_mm|how)": ("[^"]{0,40}|[-0-9.]+)' | tr '\n' ' ')
  s=$(grep -h "SUMMARY target" logs/$n.log | tail -1 | sed 's/.*follow_pad/follow_pad/; s/| inv_tets.*vmax close=/| vmax close=/; s/ (near.*//')
  echo "[$rc] $n | $t"; echo "      ${s:0:300}"; }
run R2_fixed_lim --grasp ridge --depth_mode fixed &
run R2_fixed_ff5 --grasp ridge --depth_mode fixed --finger_fric 5 &
wait
wait; echo RIDGE DONE
