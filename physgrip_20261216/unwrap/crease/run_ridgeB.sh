#!/bin/bash
# ridge route (contact only): left fingertip drags the j35 flap toward its fold -> crest; right pinches the crest straight down, 4 mm below the crest
cd "$(dirname "$0")/../.."
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh; R=unwrap/crease/runs
COMMON="--young 5e6 --bend 30 --fold_memory 0 --init_npz $R/d0_A.npz --refine 2 --settle 1 --maxdepen 20"
run() { local n=$1; shift; for tr in $(seq 1 15); do GPU_SLOTS=1 ./gpu_run.sh timeout 5000 $PY unwrap/unwrap_task.py "$@" --out $R/$n.json > $R/$n.stdout 2>&1
          grep -q "Scene state is corrupted\|failed to allocate\|GPU_RUN_INVALID" $R/$n.stdout && { rm -f $R/$n.json; sleep 120; continue; }; return; done; }
for dr in 0.03 0.045 0.06; do
  run ridgeC_d${dr} $COMMON --ridge2 1 --drag $dr --r2_depth 0.004 --r2_open 15 --r2_xmin 0.035 --g_close 6.5 --out_dir box --video $R/ridgeC_d${dr}.mp4
done
