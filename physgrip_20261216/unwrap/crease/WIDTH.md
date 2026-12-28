# Pulling finger width test

Use Isaac Sim 6.0.1 and the original dualarm_fr3_carton_wrap.usd scene with its scene_info.json and referenced assets. Set WRAP_USD to the absolute USD path and ISAAC_PYTHON to the local Isaac Python launcher. From physgrip_20261216 run

```bash
bash unwrap/crease/run_width.sh
bash unwrap/crease/run_width.sh trace
python3 unwrap/crease/width_report.py
```

Each command uses the r14 supported initial condition, with numerical state arrays in fixtures and the existing pick JSON. The lift starts after transfer. The support already lifts an edge by about 48 mm at initialization. The up_mm field is added commanded travel. edge_rise_mm references the earlier wrapped state. Do not add these quantities.

Only the pulling fingers' local X coordinates change, for both visual and collision meshes. Mass, inertia, joint targets, support geometry, material and friction stay fixed. The estimated area inside the central 10 mm band drives the standard check at all widths. wide_area_mm2 additionally counts sheet in a proportionally wider band. Neither quantity measures contact pressure. Negative minimum signed distances indicate possible overlap with the convex hull at sampled points. Positive distances cannot exclude crossings between samples.

The standard lift stops when median slip exceeds 8 mm or central area falls below 10 mm². A stop alone cannot establish complete separation. The separate trace run records the original failure and observes further motion until area in the wider band drops below 10 mm², slip exceeds 20 mm, a negative sampled hull distance occurs, or the first step at or above 50 mm completes its two-second hold. Trace runs cannot count as a pass. Existing completed JSON files are skipped.

## First pair, 2026-12-28

At 35 mm command the original fingers recorded 6.27 mm slip and 4.4% exposure. The wider fingers recorded 7.81 mm slip and 1.4% exposure. Original width lost all measured area at 45 mm and showed up to 1.12 mm sampled hull overlap earlier. The 1.5× run stopped at 37 mm with 8.21 mm slip and 39.2 mm² remaining in the wider band. Both ended with zero exposure. One pair cannot establish a repeatable width effect.
