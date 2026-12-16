#!/bin/bash
# Round 3: one run per cell. FR3 real hand, 6.0.1.
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/gaptest
mkdir -p runs logs
run(){ n=$1; shift; timeout 1200 ../gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_pinch_harness.py --target wrap "$@" --out runs/$n.json > logs/$n.log 2>&1; rc=$?
  t=$(grep -h "TARGET:" logs/$n.log | tail -1 | grep -oE '"straddle_actual_mm": [0-9.]+')
  s=$(grep -h "SUMMARY target" logs/$n.log | tail -1 | sed 's/.*follow_pad/follow_pad/')
  echo "[$rc] $n $t :: ${s:0:300}"; }
run A_q7.2          --close_target_mm 7.2 &
run B_q7.2_s35      --close_target_mm 7.2 --straddle_mm 35 &
run C_E2e6          --young 2e6 &
run D_lim_s35       --straddle_mm 35 &
run E_E2e5          --young 2e5 &
run F_slowclose_s35 --close_target_mm 7.2 --straddle_mm 35 --close_s 2 &
run G_fric2_s35     --close_target_mm 7.2 --straddle_mm 35 --mfric 2 --finger_fric 2 &
run H_selfcol_s35   --close_target_mm 7.2 --straddle_mm 35 --selfcol 1 &
wait; echo R3 DONE
