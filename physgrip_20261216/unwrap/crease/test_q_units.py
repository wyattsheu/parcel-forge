"""unit test: finger joint q (mm) -> real inner-face clearance of the FR3 CustomGripper meshes = 2 (q - QOFF)"""
import os, sys, numpy as np
src = open(os.path.join(os.path.dirname(__file__), "..", "sweep_faceon.py")).read(); exec(src[:src.index("# real mug occupancy")])
def clearance(q):
    L = LF + np.array([0, q - 0.040, 0]); R = RF - np.array([0, q - 0.040, 0])
    zl = (L[:, 2] > TIP - 0.012) & (L[:, 2] < TIP); zr = (R[:, 2] > TIP - 0.012) & (R[:, 2] < TIP)
    return (L[zl, 1].min() - R[zr, 1].max())*1000 if L[zl, 1].mean() > 0 else (R[zr, 1].min() - L[zl, 1].max())*1000
ok = True
for qmm, want in ((10, 8.8), (15, 18.8), (19, 26.8), (20.6, 30.0)):
    got = clearance(qmm/1000.0); ok &= abs(got - want) < 1.0
    print("q %.1f mm -> measured clearance %.2f mm (expected %.1f)" % (qmm, got, want))
print("PASS" if ok else "FAIL")
