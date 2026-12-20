#!/bin/bash
# does the 6 mm right-hand margin decide it? same planner, margin 2 mm, base right pose and yaw 90
cd "$(dirname "$0")/../.."
while pgrep -f "run_hplan_yaw.sh" > /dev/null; do sleep 30; done
VPY=/isaac-sim/test_scripts/isaacsim6/venv/bin/python; R=unwrap/crease/runs
for y in 0 90; do RCLEAR=0.002 RYAW=$y HD_STEP=30 DI_MAX=12 $VPY unwrap/crease/handover_plan2.py $R/ls2_5025_up0.030_r2_liftstate.npz $R/d0_A_scene.npz $R/d0_A.npz $R/hplanD_rcl2_y$y.json 2>&1 | grep -v "^mug occ\|tilt map"; done
