#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/venv/bin/python
D=codex_runs/overnight
SNAP=crease/runs/ho10_5025_r3_liftstate_p0.npz
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HD_STEP=45 DI_MAX=11 DI_SKIP=11 DI_BOTH=0 OFF_MAX=35 EL_LIST=45 Q_OPEN_LIST=15,19,20.6 Q_CLOSE=6.5
for ver in fast original; do
    src=crease/codex_plan_fast.py
    [[ "$ver" == original ]] && src=crease/handover_plan3.py
    start=$SECONDS
    timeout 300 "$PY" "$src" "$SNAP" crease/runs/d0_A_scene.npz crease/runs/d0_A.npz "$D/$ver.json" >"$D/$ver.log" 2>&1
    printf '%s %s seconds exit=%s\n' "$ver" "$((SECONDS-start))" "$?" >>"$D/benchmark.txt"
done
