"""Hold-phase creep of a scenario-C run: mug sink rate and wrap grip slip rate from the run json.
Usage: python3 creep_rate.py runs/<name>.json [...]"""
import json, sys
import numpy as np

for f in sys.argv[1:]:
    r = json.load(open(f)); R = r.get("result", {})
    mt = [m for m in (r.get("mug_trace") or []) if m[1] == "hold"]
    gt = [g for g in (r.get("grip_trace") or []) if g[1] == "hold"]
    cl = [s for s in r["samples"] if s["phase"] == "close"]
    hd = [s for s in r["samples"] if s["phase"] == "hold"]
    out = dict(run=f.split("/")[-1], close_q_mm=r["args"].get("close_q_mm"), finger_N_close=cl[-1].get("f_finger_N") if cl else None,
               finger_N_hold=hd[-1].get("f_finger_N") if hd else None)
    if len(mt) > 3:
        t = np.array([m[0] for m in mt]); z = np.array([m[2] for m in mt]) - np.array([m[3] for m in mt])   # mug lowest point relative to the hand
        k1 = np.polyfit(t - t[0], z*1000, 1); half = len(t)//2
        r1 = np.polyfit(t[:half] - t[0], z[:half]*1000, 1)[0]; r2 = np.polyfit(t[half:] - t[0], z[half:]*1000, 1)[0]
        out.update(hold_s=round(float(t[-1] - t[0]), 2), mug_rel_hand_sink_mm=round(float((z[-1] - z[0])*1000), 2),
                   sink_rate_mm_s=round(float(-k1[0]), 3), sink_rate_first_half=round(float(-r1), 3), sink_rate_second_half=round(float(-r2), 3))
    if len(gt) > 3:
        tg = np.array([g[0] for g in gt]); sg = np.array([g[3] for g in gt])
        out.update(grip_slip_start_mm=round(float(sg[0]), 2), grip_slip_end_mm=round(float(sg[-1]), 2),
                   grip_slip_rate_mm_s=round(float(np.polyfit(tg - tg[0], sg, 1)[0]), 3))
    out.update(passed=R.get("passed"), criteria=R.get("criteria"))
    print(json.dumps(out))
