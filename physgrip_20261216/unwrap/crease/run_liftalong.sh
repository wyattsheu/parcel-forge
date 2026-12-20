#!/bin/bash
# lift at v5025 (30 mm), then slide the supporting tip 20/40 mm along the edge away from the +y wall, dump the live state, plan the handover
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; VPY=/isaac-sim/test_scripts/isaacsim6/venv/bin/python; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
for al in 0.020 0.040 0.020 0.040; do RR=$((RR+1)); n=la_5025_al${al}_r$RR
  for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 3000 $PY unwrap/unwrap_task.py $COMMON --lift_v 5025 --lift_orient out --lift_below 0.010 --lift_out 0.018 --lift_in 0.006 --lift_up 0.030 --lift_along $al --lift_exit 1 --out $R/$n.json > $R/$n.stdout 2>&1
    grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { sleep 120; continue; }; break; done
  if grep -q "LIFT_HOLD v rise mm at 0..2 s: \[[1-9][0-9]" $R/$n.stdout; then
    RCLEAR=0.006 HD_STEP=30 DI_MAX=24 $VPY unwrap/crease/handover_plan2.py $R/${n}_liftstate.npz $R/d0_A_scene.npz $R/d0_A.npz $R/hplanE_$n.json > $R/hplanE_$n.log 2>&1
  fi
done
