#!/bin/bash
# parameter sensitivity: E x0.4/x2, bend x0.5/x2 around the final values (seed 2), retry invalid runs
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/physgrip
one(){ n=$1; shift; for t in 1 2 3; do timeout 2400 ./gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_sheet_task.py --seed 2 "$@" --out runs/sens_$n.json > runs/sens_$n.stdout 2>&1; grep -q "^\[T\] RESULT" runs/sens_$n.stdout && break; sleep 20; done
  echo "$n: $(grep -oE '"passed": [a-z]+' runs/sens_$n.stdout) $(grep -oE '"clear_min_mm": [-0-9.]+|"slip_hold_mm": [-0-9.]+|"lift_reseat_max_mm": [-0-9.]+' runs/sens_$n.stdout | tr '\n' ' ')"; }
one E2M --young 2e6 & sleep 20; one E10M --young 1e7 & wait
one B6k --bend 6000 & sleep 20; one B24k --bend 24000 & wait
echo SENS DONE
