#!/bin/bash
# Final-config repeats: seeds 1..5 (sheet offset +-5 mm, yaw +-3 deg), 2 at a time, retry GPU_RUN_INVALID / no RESULT.
cd /isaac-sim/test_scripts/wyattsheu/bobble_warp/physgrip
one(){ s=$1
  for t in 1 2 3; do
    timeout 2400 ./gpu_run.sh /isaac-sim/test_scripts/isaacsim6/python6.sh fr3_sheet_task.py --seed $s --out runs/final_s$s.json > runs/final_s$s.stdout 2>&1
    grep -q "^\[T\] RESULT" runs/final_s$s.stdout && ! grep -q GPU_RUN_INVALID runs/final_s$s.stdout && break
    echo "seed $s try $t invalid, retrying"; sleep 20
  done
  /isaac-sim/test_scripts/isaacsim6/venv/bin/python finger_inside.py runs/final_s$s.npz runs/final_s$s.json 2>/dev/null | tail -1 > runs/final_s$s.inside.json
  echo "seed $s: $(grep -oE '"passed": [a-z]+' runs/final_s$s.stdout) $(cat runs/final_s$s.inside.json)"; }
one 1 & sleep 25; one 2 & wait
one 3 & sleep 25; one 4 & wait
one 5
echo REPEATS DONE
