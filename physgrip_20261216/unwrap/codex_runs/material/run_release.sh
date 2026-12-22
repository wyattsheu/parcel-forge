#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/../../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh
D=unwrap/codex_runs/material
LOCK=../grip_debug_20261216/.gpu_lock0
for E in 500000 50000; do
    if [[ ! -s "$D/d0_E$E.npz" ]]; then
        printf 'gate_E%s missing D0 state\n' "$E" >>"$D/progress.txt"
        continue
    fi
    out="$D/gate_E$E"
    (
        flock 9
        timeout 240 "$PY" unwrap/unwrap_task.py --refine 2 --maxdepen 20 --bend 30 --young "$E" --fold_memory 0 --init_npz "$D/d0_E$E.npz" --settle 1 --gate 120 --out_dir box --out "$out.json"
    ) 9>"$LOCK" >"$out.log" 2>&1
    printf '%s exit %s\n' "$out" "$?" >>"$D/progress.txt"
done
