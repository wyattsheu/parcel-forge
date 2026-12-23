#!/bin/bash
# free gripper, round 2: the 30-deg approach put the palm's lower end on the open +x lid (lid 9, z 0.961-0.996) -> 48 mm short of the pre-pose; the edge midpoint v5005 is
# covered by the j0 flap (+8 mm). Use uncovered edge vertices (cols 11-26, 43-58) and a 60-deg approach from above.
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20 --float_grip 1"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 6000 $PY unwrap/unwrap_multi.py $COMMON "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID\|CUDA error, code" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
run fg_v4993_e60 --fg_v 4993 --fg_el 60 --fg_open 12 --fg_dz 0 --fg_bite 8 --video $R/fg_v4993_e60.mp4
run fg_v5016_e60 --fg_v 5016 --fg_el 60 --fg_open 12 --fg_dz 0 --fg_bite 8 --video $R/fg_v5016_e60.mp4
