#!/bin/bash
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --target wrap "$@" --out runs/$n.json > logs/$n.log 2>&1; rc=$?
  s=$(grep -h "^SUMMARY" logs/$n.log | tail -1); echo "[$rc] $n :: ${s:0:330}"; }
for rep in 1 2; do
  for q in 7.6 8.1 8.6; do run q${q}_r$rep --close_target_mm $q & done
  run qlim_r$rep &
  wait
done
echo GAP DONE
