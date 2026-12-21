#!/bin/bash
# GPU semaphore: at most 2 Isaac Sim processes at once. Usage: gpu_run.sh <command...>
# Output is passed through; if PhysX hit a GPU failure (OOM / CUDA module / corrupted scene) the run is INVALID:
# prints "### GPU_RUN_INVALID" and exits 97 (zero wrap motion in such runs is NOT a physics result).
L=${GPU_LOCK:-/isaac-sim/test_scripts/wyattsheu/bobble_warp/grip_debug_20261216/.gpu_lock}; [ -d "$(dirname "$L")" ] || L="$(cd "$(dirname "$0")" && pwd)/.gpu_lock"
T=$(mktemp)
while true; do
  for s in $(seq 0 $(( ${GPU_SLOTS:-2} - 1 ))); do
    exec {fd}>"$L$s"
    if flock -n $fd; then
      "$@" 2>&1 | tee "$T"; rc=${PIPESTATUS[0]}; flock -u $fd
      if grep -qE "PhysX ABORT|failed to allocate|Could not find CUDA|Scene state is corrupted|enable GPU dynamics|CUDA error, code" "$T"; then echo "### GPU_RUN_INVALID"; rm -f "$T"; exit 97; fi
      rm -f "$T"; exit $rc
    fi
    exec {fd}>&-
  done
  sleep 5
done
