#!/bin/bash
# offline screen of lift-only snapshots (no GPU): support joint margins, steep-sheet map, and a TIME-LIMITED planner run with OFF_MAX (default 35 deg)
# usage: screen_snap.sh <liftstate.npz> [more ...]     env: OFF_MAX (35), PLAN_TIMEOUT s (1500), EL_LIST (45,55,65,75), HD_STEP (30)
cd "$(dirname "$0")/.."
PYV=/isaac-sim/test_scripts/isaacsim6/venv/bin/python
for snap in "$@"; do
  out=${snap%.npz}_screen.json
  [ -s "$out" ] && continue
  $PYV - "$snap" <<'EOF'
import sys, numpy as np
L = np.load(sys.argv[1], allow_pickle=True)
lo = np.array([-2.7437, -1.7837, -2.9007, -3.0421, -2.8065, 0.5445, -3.0159]); hi = -lo; hi[3] = -0.1518; hi[5] = 4.5169
q = L['qR'][:7]; m = np.minimum(q - lo, hi - q); P = L['P']; P0 = L['P_before']; G = int(L['G']); v = int(L['v'])
j0 = v // G; i0 = v % G; rise = (P[:, 2] - P0[:, 2])*1000
print('SNAP %s  support joint margin min %.3f (joint %d)  rise at v %.1f mm  edge cols >=15 mm: %d' % (sys.argv[1].split('/')[-1], m.min(), m.argmin()+1, rise[v], int((rise[j0*G:(j0+1)*G] >= 15).sum())))
EOF
  RCLEAR=0.006 HD_STEP=${HD_STEP:-30} DI_MAX=16 DI_SKIP=1 DI_BOTH=1 EL_LIST=${EL_LIST:-45,55,65,75} FLAP=j35 Q_CLOSE=6.5 Q_OPEN_LIST=15,19,20.6 OFF_MAX=${OFF_MAX:-35} \
    timeout ${PLAN_TIMEOUT:-1500} $PYV crease/handover_plan3.py "$snap" crease/runs/d0_A_scene.npz crease/runs/d0_A.npz "$out" > "${out}.log" 2>&1
  rc=$?
  if [ $rc -ne 0 ]; then echo "  planner exit $rc (124 = timeout) - NOT counted as zero candidates"; continue; fi
  $PYV - "$out" <<'EOF'
import sys, json
d = json.load(open(sys.argv[1])); F = d['feasible']
tm = d.get('tilt_map', []); steep = [t for t in tm if t[1] >= 8 and t[2] >= 45]
print('  feasible (off<=cap) %d, bite>=5: %d; steep raised cells (rise>=8, tilt>=45): %d' % (len(F), sum(f['bite_mm'] >= 5 for f in F), len(steep)))
print('  rejections', sorted(d['rejections'].items(), key=lambda t: -t[1])[:6])
for f in sorted(F, key=lambda f: (f['off_normal'], -f['bite_mm']))[:5]: print('   ', {k: f[k] for k in ('v', 'tilt', 'rise_mm', 'el', 'hd', 'off_normal', 'bite_mm', 'q_open_mm', 'right_clear_mm', 'via')})
EOF
done
