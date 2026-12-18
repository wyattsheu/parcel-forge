#!/bin/bash
# final scenario-C configuration (pure physics package lift-move-release). usage: ./run_final.sh <name> [extra args]
cd "$(dirname "$0")"; n=$1; shift
SD=${FR3_SCENE:-/isaac-sim/test_scripts/wyattsheu/bobble_warp/physgrip/scene_dir/dualarm_fr3_v3_surfwrap_20261216/dualarm_fr3_carton_wrap.usd}
for t in 1 2 3; do
  timeout 4000 ./gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_package_task.py --usd $SD --pouch 1 --bend 6000 --settle 6 --settle_rest 1 \
    --pouch_neck 0.015 --pouch_wall 0.035 --pouch_side 0.003 --maxdepen 20 --hz 960 --iters 128 --close_q_mm 8.0 \
    --pkg_hold 10 --hold_eval 5 --pkg_move 0.04 --move_dir=-x "$@" --out runs/$n.json > runs/$n.stdout 2>&1
  grep -qE "^\[T\] RESULT|Traceback|settled package" runs/$n.stdout && break; sleep 25
done
