#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
PY=${ISAAC_PYTHON:-/isaac-sim/test_scripts/isaacsim6/python6.sh}
R=unwrap/crease/runs
extra=()
if [[ -n ${WRAP_USD:-} ]]; then extra+=(--usd "$WRAP_USD"); fi
mode=width
if [[ ${1:-} == trace ]]; then
  extra+=(--fg_trace_slip)
  mode=trace
fi
for trial in 1 2; do
  for scale in 1.5 1 2; do
    if [[ $mode == trace && $scale != 1.5 ]]; then continue; fi
    out="$R/${mode}_${scale}_${trial}"
    if [[ -s "$out.json" ]]; then continue; fi
    echo "$(date -u) starting $out"
    GPU_SLOTS=1 ./gpu_run.sh timeout 2400 "$PY" unwrap/unwrap_multi.py \
      --young 5e6 --bend 30 --fold_memory 0 --settle 0 --maxdepen 20 --float_grip 1 --fg_two 1 --fg_plan 1 \
      --fg_anchor 0.30,0.0,1.20 --fg_anchor2 0.30,-0.15,1.45 --fg_close 6.5 --fg_box_abort 100 --fg_unload_step 1.0 \
      --fg_force_diag 1 --refine 2 --init_npz "unwrap/crease/fixtures/fr3c_r14_state_init.npz" --fg_state "unwrap/crease/fixtures/fr3c_r14_j35_s0_qp0.npz" \
      --fg_pick "$R/fr3c_r14_pick.json" --fg_lift_away 0.5 --fg_lift_rot c:-2 --fg_lift_fine 35 \
      --fg_width_scale "$scale" "${extra[@]}" --out "$out.json" > "$out.stdout" 2>&1
    test -s "$out.json"
  done
done
