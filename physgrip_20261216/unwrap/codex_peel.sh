#!/usr/bin/env bash
# Run from any working directory. Set ISAAC_PY to the Isaac Sim python launcher.
set -eu
cd "$(dirname "$0")/.."
PY=${ISAAC_PY:-/isaac-sim/test_scripts/isaacsim6/python6.sh}
name=${1:?usage: codex_peel.sh NAME [policy options]}
shift
mkdir -p unwrap/codex_runs
run=("$PY" unwrap/unwrap_task.py --refine 2 --maxdepen 20 --young 5e6 --bend 30 --fold_memory 0 --out_dir box)
if [[ -n "${SCENE_USD:-}" ]]; then run+=(--usd "$SCENE_USD"); fi
init=${D0_NPZ:-unwrap/crease/runs/d0_A.npz}
if [[ ! -s "$init" ]]; then
    init=unwrap/codex_runs/settle.npz
    if [[ ! -s "$init" ]]; then "${run[@]}" --settle 20 --out unwrap/codex_runs/settle.json; fi
fi
run[1]=unwrap/codex_peel.py
exec "${run[@]}" --settle 1 --init_npz "$init" --out "unwrap/codex_runs/$name.json" "$@"
