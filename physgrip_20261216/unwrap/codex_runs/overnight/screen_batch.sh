#!/usr/bin/env bash
# CPU-only screening of six support-pose trials and prior strong grips.
set -u
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/venv/bin/python
D=codex_runs/overnight
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HD_STEP=30 DI_MAX=16 DI_SKIP=1 DI_BOTH=1 OFF_MAX=35 EL_LIST=45,55,65,75 Q_OPEN_LIST=15,19,20.6 Q_CLOSE=6.5
screen() {
    local snap="$1" name="$2"
    local output="$D/$name.json"
    [[ -s "$output" ]] && return
    local start=$SECONDS
    timeout 900 "$PY" crease/codex_plan_fast.py "$snap" crease/runs/d0_A_scene.npz crease/runs/d0_A.npz "$output" >"$D/$name.log" 2>&1
    local rc=$?
    printf '%s %s seconds exit=%s\n' "$name" "$((SECONDS-start))" "$rc" >>"$D/screen_progress.txt"
}
for snap in crease/runs/ho10_5025_r3_liftstate_p0.npz crease/runs/ho11_5025_r3_liftstate_p0.npz crease/runs/ho12_5025_r1_liftstate_p0.npz; do
    [[ -s "$snap" ]] && screen "$snap" "control_$(basename "$snap" .npz)"
done
for tilt in 50 55; do
    for height in 025 040 055; do
        name=ss_t${tilt}_u${height}
        snap="crease/runs/${name}_j35_s0_liftstate.npz"
        for ((wait=0;wait<100;wait++)); do
            [[ -s "$snap" ]] && break
            [[ -s "crease/runs/$name.json" ]] && break
            sleep 30
        done
        if [[ -s "$snap" ]]; then screen "$snap" "$name"
        else printf '%s no snapshot available\n' "$name" >>"$D/screen_progress.txt"
        fi
    done
done
