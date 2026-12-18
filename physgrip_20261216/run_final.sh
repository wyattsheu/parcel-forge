#!/bin/bash
# final scenario-C configuration (frozen 2026-12-18: 240 Hz / 64 iters = scene original; 6 kPa; wall 60 mm, bite 35 mm, close_q 7.0) (pure physics package lift-move-release). usage: ./run_final.sh <name> [extra args]
cd "$(dirname "$0")"; n=$1; shift
D_=$(pwd); SD=${FR3_SCENE:-}
[ -z "$SD" ] && [ -f "$D_/scene_dir/dualarm_fr3_v3_surfwrap_20261216/dualarm_fr3_carton_wrap.usd" ] && SD="$D_/scene_dir/dualarm_fr3_v3_surfwrap_20261216/dualarm_fr3_carton_wrap.usd"
[ -z "$SD" ] && SD="$D_/assets/dualarm_fr3_v3_surfwrap_20261216/dualarm_fr3_carton_wrap.usd"
PY=${ISAACSIM_PY:-/isaac-sim/test_scripts/isaacsim6/python6.sh}
for t in 1 2 3; do
  timeout 4000 ./gpu_run.sh $PY fr3_package_task.py --usd $SD --pouch 1 --bend 6000 --settle 6 --settle_rest 1 \
    --pouch_neck 0.015 --pouch_wall 0.060 --grip_below_top 0.035 --pouch_side 0.003 --maxdepen 20 --hz 240 --iters 64 --close_q_mm 7.0 \
    --pkg_hold 10 --hold_eval 5 --pkg_move 0.04 --move_dir=-x "$@" --out runs/$n.json > runs/$n.stdout 2>&1
  grep -qE "^\[T\] RESULT|settled package" runs/$n.stdout && break; grep -q "Traceback" runs/$n.stdout && cp runs/$n.stdout runs/$n.crash$t.stdout; sleep 25
done
