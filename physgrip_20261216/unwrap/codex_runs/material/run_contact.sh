#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/../../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh
D=unwrap/codex_runs/material
LOCK=../grip_debug_20261216/.gpu_lock0
for spec in "fine 3.5 240 64" "dt480 7 480 64" "iter128 7 240 128"; do
    read -r name grid hz iters <<<"$spec"
    out="$D/pad_$name"
    (
        flock 9
        timeout 180 "$PY" ../grip_debug_20261216/coupling/pad_rig.py --plate surface --thick_mm 4 --grid_mm "$grid" --hz "$hz" --iters "$iters" --young 5000000 --bend 30 --density 25 --fric .8 --ro .002 --co .006 --maxvel 1.44 --maxdepen 20 --target_gap 1.8 --bite_mm 10 --tilt_deg 0 --finger_mesh 1 --out "$out.json"
    ) 9>"$LOCK" >"$out.log" 2>&1
    printf '%s exit %s\n' "$out" "$?" >>"$D/progress.txt"
done
