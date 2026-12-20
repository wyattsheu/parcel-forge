#!/bin/bash
cd "$(dirname "$0")/../.."
VPY=/isaac-sim/test_scripts/isaacsim6/venv/bin/python; R=unwrap/crease/runs
for cfg in "45 0 0" "90 0 0" "135 0 0" "0 20 0" "0 20 90" "0 20 180" "0 20 270" "90 20 180"; do set -- $cfg
  RYAW=$1 RLEAN=$2 RLEAN_HD=$3 HD_STEP=30 DI_MAX=12 $VPY unwrap/crease/handover_plan2.py $R/ls2_5025_up0.030_r2_liftstate.npz $R/d0_A_scene.npz $R/d0_A.npz $R/hplanC_y$1_l$2_h$3.json 2>&1 | grep -v "^mug occ\|tilt map"
done
