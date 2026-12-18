"""Run Newton's shipped example_cloth_franka unmodified (headless, null viewer) and log whether the Franka lifts the cloth."""
import sys, json, numpy as np
import newton.examples
from newton.examples.cloth.example_cloth_franka import Example
parser = newton.examples.create_parser(); args = parser.parse_args(["--viewer", "null", "--num-frames", "1"])
viewer, args = newton.examples.init(parser) if False else (None, args)
import newton.viewer as nv
viewer = nv.ViewerNull(num_frames=100000)
ex = Example(viewer, args)
nfr = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
log = []
for f in range(nfr):
    ex.step()
    if f % 30 == 0:
        q = ex.state_0.particle_q.numpy(); z = q[:, 2]
        e = dict(frame=f, t=round(ex.sim_time, 2), z_max=round(float(z.max()), 2), z_mean=round(float(z.mean()), 2), frac_above_25cm=round(float((z > 25.0).mean()), 3), nan=bool(np.isnan(q).any()))
        log.append(e); print(json.dumps(e), flush=True)
json.dump(log, open(sys.argv[2] if len(sys.argv) > 2 else "cloth_franka_log.json", "w"), indent=1)
