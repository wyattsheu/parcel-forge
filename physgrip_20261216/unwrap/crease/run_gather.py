"""Screen independent pinches on the wrapped mug; repeat a promising grasp on video."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "unwrap/crease/runs"
PYTHON = os.environ.get("ISAAC_PYTHON", sys.executable)
# Edge, opening per finger, depth, yaw, approach slide, final finger target (mm/deg).
CASES = [
    (35, 32, 6, 90, 0, 6.5), (4992, 14, 9, 0, 19, 6.5),
    (4987, 12, 13, 0, 14, 6.0), (5025, 14, 10, 0, 18, 6.0),
    (4995, 24, 8, 0, 25, 6.0), (35, 28, 8, 0, 0, 6.5),
    (4990, 12, 12, 0, 16, 6.0), (5018, 14, 9, 0, 18, 6.0),
    (35, 35, 5, 65, 0, 6.0), (4992, 13, 12, 20, 17, 6.0),
    (4988, 16, 10, -20, 20, 6.5), (5023, 15, 9, 10, 20, 6.0),
]

def run(case, video=False):
    v, opening, depth, yaw, slide, close = case
    name = "fg_gather_" + "_".join(map(str, case)) + ("_video" if video else "")
    result = RUNS / (name + ".json")
    args = ["./gpu_run.sh", "timeout", "3600", PYTHON, "unwrap/unwrap_multi.py",
            "--young", "5e6", "--bend", "30", "--fold_memory", "0",
            "--init_npz", "unwrap/crease/runs/d0_A.npz", "--refine", "2",
            "--settle", "1", "--maxdepen", "20", "--float_grip", "1",
            "--fg_v", v, "--fg_open", opening, "--fg_gather", depth,
            "--fg_yaw", yaw, "--fg_slide", slide, "--fg_close", close,
            "--out", result]
    if video:
        args.extend(["--out_dir", "box", "--video", RUNS / (name + ".mp4")])
    if not result.exists():
        print("Starting", name, flush=True)
        with (RUNS / (name + ".stdout")).open("w") as log:
            proc = subprocess.run(list(map(str, args)), cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        if proc.returncode or not result.exists():
            print("Invalid run", name, proc.returncode, flush=True)
            if result.exists():
                result.rename(result.with_suffix(".invalid"))
            return False
    data = json.loads(result.read_text())
    check = data["grip_check"]
    holds = data.get("hold_at_50mm", [])
    print(name, check, "hold samples", len(holds), flush=True)
    return (check["ok"] and len(holds) == 8 and
            all(sample["paper_rise_mm"] >= 50 and sample["slip_mm"] <= 3 and
                sample["pad_area_mm2"] >= 10 and max(sample["contact_max"].values()) <= 0.01
                and min(map(abs, sample["f_N"])) >= 0.3 and not any(sample["pen"][1::2])
                for sample in holds))

if __name__ == "__main__":
    for case in CASES:
        if run(case) and run(case, video=True):
            break
