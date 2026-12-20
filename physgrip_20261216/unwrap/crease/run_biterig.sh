#!/bin/bash
# gripper bite window on the pad rig (same sheet: surface 7 mm, E 5e6, bend 30, 4 mm, density 25, friction 0.8; FR3-like drive, target gap 1.8 mm)
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/coupling
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; O=/isaac-sim/test_scripts/wyattsheu/bobble_warp/physgrip/unwrap/crease/runs/biterig; mkdir -p $O
BASE="--plate surface --thick_mm 4 --grid_mm 7 --young 5e6 --bend 30 --density 25 --fric 0.8 --ro 0.002 --co 0.006 --maxdepen 20 --target_gap 1.8"
for bite in 3 10 20; do for cov in 0 30; do for tilt in 0 20 40; do
  n=b${bite}_y${cov}_t${tilt}
  for tr in 1 2 3 4 5; do GPU_SLOTS=1 /isaac-sim/test_scripts/wyattsheu/bobble_warp/physgrip/gpu_run.sh timeout 1200 $PY pad_rig.py $BASE --bite_mm $bite --pad_y_mm $cov --tilt_deg $tilt --out $O/$n.json > $O/$n.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $O/$n.stdout && { sleep 60; continue; }; [ -s $O/$n.json ] && break; sleep 30; done
done; done; done
