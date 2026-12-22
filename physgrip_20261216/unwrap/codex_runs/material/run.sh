#!/usr/bin/env bash
# Compare in-plane modulus only. Existing baseline is E=5e6, bend=30.
set -u
cd "$(dirname "$0")/../../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh
D=unwrap/codex_runs/material
LOCK=../grip_debug_20261216/.gpu_lock0
for E in 500000 50000; do
    out="$D/pad_E$E"
    (
        flock 9
        timeout 180 "$PY" ../grip_debug_20261216/coupling/pad_rig.py --plate surface --thick_mm 4 --grid_mm 7 --young "$E" --bend 30 --density 25 --fric .8 --ro .002 --co .006 --maxdepen 20 --target_gap 1.8 --bite_mm 10 --tilt_deg 0 --finger_mesh 1 --out "$out.json"
    ) 9>"$LOCK" >"$out.log" 2>&1
    printf '%s exit %s\n' "$out" "$?" >>"$D/progress.txt"
    out="$D/d0_E$E"
    (
        flock 9
        timeout 300 "$PY" unwrap/unwrap_task.py --refine 2 --maxdepen 20 --bend 30 --young "$E" --fold_memory 0 --settle 20 --out_dir box --out "$out.json"
    ) 9>"$LOCK" >"$out.log" 2>&1
    printf '%s exit %s\n' "$out" "$?" >>"$D/progress.txt"
done
