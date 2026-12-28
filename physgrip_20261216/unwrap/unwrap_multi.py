"""fr3_flap_task.py (scenario B: open a flap of the environment wrap, mug in the carton; derived from fr3_inbox_task.py) — pure-physics grasp of a bubble-wrap sheet with the real right FR3 arm (Isaac Sim 6.0.1).

Scene: the dual-FR3 USD (dualarm_fr3_carton_wrap.usd). The in-box volwrap is deactivated (it is inside the closed
carton and not part of this task); the carton is made kinematic (support only, crease joints off). A loose bubble-wrap
sheet (PhysX SURFACE deformable, same areal density as volwrap: 0.1 kg/m2) lies on the closed carton with one edge
overhanging. The right FR3 (joint position drives, damped-least-squares IK on the articulation Jacobian) approaches
the overhang from the side with a vertical closing axis, pinches it with the real hook fingers (finger joint drive
target only), lifts it clear, moves it, holds and releases.
NO attachments, joints, kinematic hand, teleporting or point editing of the sheet: the grip is contact + friction only.

Usage:  python6.sh fr3_sheet_task.py --out runs/r1.json [--video r1.mp4] [--seed 1]
"""
import argparse, json, math, os, sys, time, numpy as np
ap = argparse.ArgumentParser()
ap.add_argument("--usd", default="/isaac-sim/test_scripts/wyattsheu/bobble_warp/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd")
ap.add_argument("--ridge3", type=int, default=0, help="two-arm v3: right waits safe; left drags in small steps, after each step the ridge is searched with clearance checks (no fallback); right re-measures, pinches, verifies the hold while the left unloads, then opens the flap"); ap.add_argument("--r3_steps", default="10,15,20,30,40"); ap.add_argument("--r3_prom", type=float, default=0.008); ap.add_argument("--r3_dy", type=float, default=0.10)
ap.add_argument("--ridge2", type=int, default=0, help="two-arm: LEFT arm presses+drags the flap toward its fold to raise a ridge and holds; RIGHT arm pinches the ridge face-on from above, left lets go, right peels the flap over the wall"); ap.add_argument("--r2_yL", type=float, default=-0.05); ap.add_argument("--r2_yR", type=float, default=0.05); ap.add_argument("--r2_open", type=float, default=18.0); ap.add_argument("--r2_depth", type=float, default=0.010); ap.add_argument("--r2_xmin", type=float, default=0.047, help="pinch point at least this far from the -x wall (finger body is ~28 mm thick beyond the pad face)")
ap.add_argument("--drag", type=float, default=0.0, help=">0: ridge-making probe: closed fingertips pressed on the flap near its free edge are dragged this far toward the flap fold, then lifted; the sheet profile is logged (no grasp)"); ap.add_argument("--drag_press", type=float, default=0.006); ap.add_argument("--drag_x0", type=float, default=0.02, help="start this far from the free edge toward the fold (m)")
ap.add_argument("--q7_seeds", default="", help="comma list of joint-7 seeds (rad) to retry the IK screen from when the first attempt fails, e.g. 0,-1.5,1.5"); ap.add_argument("--screen_arm", default="R", choices=["R", "L"]); ap.add_argument("--ik_screen", default="", help="json file with a list of sweep poses: test IK reachability of pre-pose and grasp pose for each (both closing signs) and exit"); ap.add_argument("--finger_kp", type=float, default=-1.0, help=">0: right-hand finger drive stiffness (N/m); scene 3000 N/m, max force stays 20 N"); ap.add_argument("--arc_deg", type=float, default=0.0, help=">0: after the peel, carry the pinch on an arc about the measured hinge line of the flap (no mid-air re-grasp) up to this flap angle (90 = vertical), then release with continuous springback sampling"); ap.add_argument("--roll_deg", type=float, default=0.0, help="after closing: roll the closed hand about the flap-edge direction (through the pinch) by this angle in 10 deg steps to wind the edge round the fingers (capstan friction); sign picks the direction"); ap.add_argument("--release_from", default="", help="diagnostic: path.npz:tag - start the sheet from that snapshot (no robot), zero velocity, then let it go and record how far the flap returns"); ap.add_argument("--gravity", type=float, default=1.0, help="gravity multiplier for --release_from")
ap.add_argument("--servo_mm", type=float, default=0.0, help=">0: after the close, lift this far in 5 mm steps along --servo_dir while the hand also follows the observed slip of the pinched vertices in the pad frame (slip servo), then release and sample springback"); ap.add_argument("--servo_gain", type=float, default=1.0); ap.add_argument("--servo_dir", default="up", choices=["up", "peel"])
ap.add_argument("--gate", type=float, default=0.0, help="DIAGNOSTIC ONLY (not acceptance): >0 = two kinematic plates clamp the mid-span of the j0 free edge, carry it about the measured hinge to this flap angle, open, vanish, sample 3 s"); ap.add_argument("--gate_both", type=int, default=0, help="1 = also clamp/turn flap j35 (second plate pair, hinge at the -x wall) at the same time"); ap.add_argument("--gate_gap", type=float, default=0.003)
ap.add_argument("--hold_s", type=float, default=0.0, help=">0: after the close, hold still this long (snap every 0.5 s), then stop: tests creep without motion"); ap.add_argument("--drape", type=int, default=0, help="1 = after its arc each hand carries its corner out over the wall top (5 mm steps, hold-checked), opens there and retreats up; the corner is then sampled for 2 s"); ap.add_argument("--drape_z", type=float, default=0.012, help="drape fingertip height above the wall top (m)"); ap.add_argument("--left_after", default="", help="json pose for the LEFT arm: after the right arm's hinge arc (still holding), the left arm grasps this second site, peels and follows its own hinge arc; then both release together"); ap.add_argument("--arc_rot", type=int, default=0, help="1 = rotate the hand with the flap during the arcs (pad plane follows the flap, like turning a page)"); ap.add_argument("--arc2_deg", type=float, default=0.0, help=">0: after the hinge arc, continue on a second arc about the wall-top lip (x = wall, z = wall top) out to this angle (measured the same way), so the flap comes to rest draped over the lip before release"); ap.add_argument("--arc_r", type=float, default=0.92, help="arc radius as a fraction of the along-sheet pinch-to-hinge distance (slack)")
ap.add_argument("--dual", type=int, default=0, help="1 = two-arm flap opening: right arm at --gpR, left arm at --gpL (sweep poses on the same flap edge), force-style close, alternating 5 mm peel steps toward the hinge, then a hinge arc, simultaneous release"); ap.add_argument("--gpR", default=""); ap.add_argument("--gpL", default=""); ap.add_argument("--dual_flap", default="j0")
ap.add_argument("--peel_total", type=float, default=0.0, help=">0: state-driven peel: 5 mm peel steps toward the fold with a hold check; when the hold weakens (gap < 0.8 mm or force < 0.8 N) re-grasp (open, back off 15 mm, re-insert 20 mm, close); stop at this total peel; then carry over the wall in small checked steps"); ap.add_argument("--weak_force", type=float, default=0.0, help="re-grasp when either finger force falls below this (N); 0 = vertex count only (old behaviour)"); ap.add_argument("--rg_extra", type=float, default=0.0, help="re-grasp re-insertion depth beyond the previous grasp (m); the sheet slides out toward the tip, so >0 re-catches the edge"); ap.add_argument("--coll_abort", type=float, default=20.0, help="hard-contact safe exit: palm/finger vs mug force above this (N)"); ap.add_argument("--coll_abort_box", type=float, default=60.0, help="... vs carton (N)")
ap.add_argument("--hold_f", type=float, default=0.3, help="hold check: both finger forces >= this (N; empty close ~0.12 N)"); ap.add_argument("--hold_strip", type=int, default=2, help="hold check: >= this many vertices of the TARGET flap under the real 10 mm strip")
ap.add_argument("--q7_seed", type=float, default=float("nan"), help="joint-7 seed (rad) set before the approach, as found by the IK screen"); ap.add_argument("--servo_descent", type=int, default=0, help="1 = descend from the pre-pose in 2 mm steps, re-centring the hand on the observed target edge vertex v (hand x and y) each step (perception-style servo; the sheet is only touched by contact)"); ap.add_argument("--servo_lim", type=float, default=6.0, help="mm, bound on the cumulative lateral servo correction per axis"); ap.add_argument("--servo_center", type=int, default=0, help="1 = at depth, keep correcting across the strip until |x| <= 2 mm before closing"); ap.add_argument("--assist_L", type=int, default=0, help="1 = before the right servo descent, the LEFT hand (fingers closed, straight down) presses the target flap this many grid rows inboard of v (--assist_rows) so the edge cannot be dragged; it lifts away after the right close, before the hold check"); ap.add_argument("--assist_rows", type=int, default=8); ap.add_argument("--assist_cols", type=int, default=0, help="grid columns along the edge from v (0 = straight inboard)"); ap.add_argument("--assist_press", type=float, default=6.0, help="mm, max press depth below the sheet top"); ap.add_argument("--servo_bite", type=float, default=20.0, help="mm: servo stops when v is this far behind the fingertip (20 = mid flush strip; 4 = tip strip 152-157.4)"); ap.add_argument("--drag_flap", default="", help="contact-only pre-move (advisor 2026-12-19): the LEFT hand, fingers closed and pointing down, presses the top flap --drag_rows inboard of its free-edge middle and drags it --drag_mm horizontally toward its hinge wall, lifts away, settles 2 s; the moved state is then dumped (scene npz) for offline grasp planning"); ap.add_argument("--drag_rows", type=int, default=3); ap.add_argument("--drag_mm", type=float, default=30.0); ap.add_argument("--drag_depth", type=float, default=4.0); ap.add_argument("--servo_xoff", type=float, default=0.0, help="mm: for approaches running along the edge, hold v this far toward the OUTER side across the 10 mm strip, so the whole strip lies over sheet (side found from the inboard neighbour of v in the hand frame)"); ap.add_argument("--max_tilt", type=float, default=30.0, help="deg: do not close if the sheet normal near v is further than this from the closing axis"); ap.add_argument("--hold_gap", type=float, default=0.3, help="mm above the empty-close gap required for a hold (0.15 for tip-band bites, from the pad rig)"); ap.add_argument("--lift_out", type=float, default=0.018); ap.add_argument("--lift_in", type=float, default=0.006, help="m the tip slides past the edge, under the sheet"); ap.add_argument("--lift_up", type=float, default=0.030); ap.add_argument("--lift_along", type=float, default=0.0, help="m: after the lift, slide the supporting tip along the edge toward -y (away from the +y wall) in 5 mm steps"); ap.add_argument("--handover", type=int, default=0, help="1 = after the lift (+ along-slide): plan the LEFT pinch on the live state (physics frozen), pinch, verify, let the right hand go, trial-lift with the left"); ap.add_argument("--ho_bite", type=float, default=3.0); ap.add_argument("--ho_open", type=int, default=0); ap.add_argument("--ho_lay_z", type=float, default=1.008, help="fingertip z when laying the flap over the -x lid (lid top ~0.993)"); ap.add_argument("--ho_close", type=float, default=0.0, help="left close target (mm per finger); 0 = g_close"); ap.add_argument("--ho_arc_deg", type=float, default=160.0); ap.add_argument("--ho_arc_r", type=float, default=0.92); ap.add_argument("--ho_di_skip", type=int, default=8); ap.add_argument("--ho_di_max", type=int, default=16); ap.add_argument("--lift_q_final", type=float, default=-1.0, help=">= 0: set the fingers to this opening (mm) after the slide, before the hold/plan"); ap.add_argument("--lift_q_after", type=float, default=0.0, help="mm: open the fingers to this after the 10 mm engagement check"); ap.add_argument("--lift_q", type=float, default=0.0, help="mm finger opening during the fingertip lift (0 = closed)"); ap.add_argument("--lift_in_extra", type=float, default=0.0, help="m further under the edge while climbing from 10 to 20 mm"); ap.add_argument("--slide_speed", type=float, default=0.0, help="m/s for the along-slide (0 = lift_speed)"); ap.add_argument("--lift_tilt_hold", type=int, default=0); ap.add_argument("--lift_dwell", type=float, default=0.0); ap.add_argument("--ho_early", type=int, default=0); ap.add_argument("--lift_tilt", type=float, default=0.0, help="deg: scoop tilt about the edge axis during the 10->20 mm climb"); ap.add_argument("--lift_speed", type=float, default=0.01, help="m/s for the lift above 10 mm and the along-slide"); ap.add_argument("--lift_tries", type=int, default=1, help="engagement tries (contact-only re-insertions) when the 10 mm check fails"); ap.add_argument("--lift_exit", type=int, default=0, help="1 = exit right after the lifted-state dump"); ap.add_argument("--lift_regrip", type=float, default=0.0, help="mm per side: after the lift, open the fingers this far (inner finger goes further under the raised sheet, outer finger beyond the edge), close to g_close, then test a 10 mm follow"); ap.add_argument("--lift_post_in", type=float, default=0.0, help="m: after lifting, slide the tip further inward at height (the edge should drape over the tip)"); ap.add_argument("--lift_below", type=float, default=0.006); ap.add_argument("--lift_orient", default="edge", choices=["edge", "out"]); ap.add_argument("--lift_flap", default="j35"); ap.add_argument("--max_stages", type=int, default=8); ap.add_argument("--tries_per_flap", type=int, default=3); ap.add_argument("--target_exposure", type=float, default=60.0); ap.add_argument("--multi", type=int, default=0, help="1 = unwrap all covering flaps in one continuous run, then grasp the mug"); ap.add_argument("--lift_v", type=int, default=-1, help="fingertip-lift probe (contact only): RIGHT hand straight down, fingers closed, tip goes down 14 mm outside edge vertex v to 8 mm below it, slides 20 mm inward under the edge, lifts 30 mm; reports how the edge follows"); ap.add_argument("--trial_lift", default="", help="comma list of lift heights in mm (e.g. 5,10): after a verified close, lift along +z in these steps, measure how far the pinched sheet follows, then stop (no peel/arc)")
ap.add_argument("--max_regrasp", type=int, default=8)
ap.add_argument("--regrasp", type=int, default=0, help="N cycles of: peel until just before the grip weakens (<= peel_step*k mm), open, back off, re-insert deeper, close"); ap.add_argument("--rg_peel", type=float, default=0.010); ap.add_argument("--rg_deeper", type=float, default=0.010)
ap.add_argument("--g_peel", type=int, default=0, help="1 = after closing, peel: move up and toward the flap fold in 5 mm steps with a hold check each step (early stop on slip)"); ap.add_argument("--g_qopen", type=float, default=40.0, help="finger opening (mm per side) used for the approach/insertion"); ap.add_argument("--g_pose", default="", help="JSON from the pitched feasibility sweep: {edge, tip, approach, closing}; overrides the top-down gather grasp"); ap.add_argument("--robot", type=int, default=0, help="1 = run the gather-pinch flap opening after the settle"); ap.add_argument("--g_flap", default="j0"); ap.add_argument("--g_frac", type=float, default=0.45, help="grasp point along the flap, from its free edge (0) to the carton wall (1)"); ap.add_argument("--g_press", type=float, default=0.004); ap.add_argument("--g_close", type=float, default=6.0); ap.add_argument("--g_lift", type=float, default=0.06); ap.add_argument("--g_out", type=float, default=0.06, help="how far beyond the carton wall to lay the flap (m)"); ap.add_argument("--post", type=float, default=4.0); ap.add_argument("--g_flip", type=int, default=0)
ap.add_argument("--refine", type=int, default=1, help="bilinear refinement of the original 36x36 cloth grid (13.9 mm -> 13.9/k mm); same surface, finer contact sampling"); ap.add_argument("--hz", type=int, default=240); ap.add_argument("--maxdepen", type=float, default=0.5, help="wrap maxDepenetrationVelocity (m/s); scene original 0.5")
# sheet (bubble wrap, homogenised thin shell)
ap.add_argument("--n", type=int, default=36, help="grid nodes per side"); ap.add_argument("--grid_mm", type=float, default=7.0)
ap.add_argument("--overhang", type=float, default=0.060, help="how far the sheet edge sticks out past the carton (m)")
ap.add_argument("--young", type=float, default=5e6); ap.add_argument("--poisson", type=float, default=0.45)
ap.add_argument("--bend", type=float, default=12000.0, help="omniphysics:surfaceBendStiffness override (Pa); 12 kPa = sandwich D ~8e-5 N m at 4 mm"); ap.add_argument("--thick", type=float, default=0.004)
ap.add_argument("--density", type=float, default=25.0, help="kg/m3; x 4 mm = 0.1 kg/m2 (volwrap)"); ap.add_argument("--fric", type=float, default=0.8)
ap.add_argument("--ro", type=float, default=0.002, help="restOffset = half thickness"); ap.add_argument("--co", type=float, default=0.006)
ap.add_argument("--maxvel", type=float, default=-1.0, help="maxLinearVelocity; <0 = contactOffset*hz (NVIDIA SurfaceDeformableDemo rule)")
ap.add_argument("--iters", type=int, default=64); ap.add_argument("--float_grip", type=int, default=0); ap.add_argument("--fg_mode", default="insert"); ap.add_argument("--fg_up", type=float, default=0.0); ap.add_argument("--fg_arc_step", type=float, default=4.0); ap.add_argument("--fg_arc_keep", type=int, default=0); ap.add_argument("--fg_roll_pivot", default="center"); ap.add_argument("--fg_preslide", type=float, default=0.0); ap.add_argument("--fg_roll_dir", type=int, default=0); ap.add_argument("--fg_hook", default=""); ap.add_argument("--fg_two", type=int, default=0); ap.add_argument("--fg_v2", type=int, default=4987); ap.add_argument("--fg_plan", type=int, default=0); ap.add_argument("--fg_park", default="0.30,0.18,1.30"); ap.add_argument("--fg_sup_lean", type=float, default=0.0); ap.add_argument("--fg_abort", type=int, default=1); ap.add_argument("--fg_box_abort", type=float, default=50.0); ap.add_argument("--fg_g2_abort", type=float, default=10.0); ap.add_argument("--fg_center", type=int, default=0); ap.add_argument("--fg_rclear", type=float, default=0.010); ap.add_argument("--fg_freeze", type=int, default=0); ap.add_argument("--fg_attempts", type=int, default=4); ap.add_argument("--fg_anchor2", default="0.30,-0.10,1.25"); ap.add_argument("--fg_roll_center", type=int, default=1); ap.add_argument("--fg_lift_deg", type=float, default=35.0); ap.add_argument("--fg_roll_deg", type=float, default=60.0); ap.add_argument("--fg_diag", type=int, default=0); ap.add_argument("--fg_anchor", default="0.30,0.0,1.20"); ap.add_argument("--fg_kp", type=float, default=2e4); ap.add_argument("--fg_kd", type=float, default=2e3); ap.add_argument("--fg_fmax", type=float, default=400.0); ap.add_argument("--fg_kr", type=float, default=200.0); ap.add_argument("--fg_tmax", type=float, default=200.0); ap.add_argument("--fg_v", type=int, default=-1); ap.add_argument("--fg_el", type=float, default=30.0); ap.add_argument("--fg_open", type=float, default=20.0); ap.add_argument("--fg_dz", type=float, default=0.0); ap.add_argument("--fg_bite", type=float, default=10.0); ap.add_argument("--fg_close", type=float, default=6.5); ap.add_argument("--push_open", type=int, default=0, help="1 = single-arm contact push-open after the lift (no handover)"); ap.add_argument("--push_step_deg", type=float, default=3.0); ap.add_argument("--push_deg", type=float, default=110.0); ap.add_argument("--fb_peel", type=int, default=0, help="1 = closed-loop peel arc (live hinge, unloaded radius, slip/area per 3 deg step, pause/back-off/recover)"); ap.add_argument("--ho_balance", type=int, default=0); ap.add_argument("--sup_lock2", type=int, default=0); ap.add_argument("--sup_park_down", type=float, default=0.0); ap.add_argument("--direct_pull", type=int, default=0); ap.add_argument("--fg_state", default=""); ap.add_argument("--fg_pick", default=""); ap.add_argument("--fg_unload_step", type=float, default=0.0); ap.add_argument("--selfcol_dump", type=int, default=0); ap.add_argument("--fg_force_diag", type=int, default=0); ap.add_argument("--finger_dyn", type=float, default=-1.0); ap.add_argument("--finger_combine", default=""); ap.add_argument("--fg_lift_away", type=float, default=0.0); ap.add_argument("--fg_lift_arc", type=float, default=0.0); ap.add_argument("--fg_rebite", type=float, default=0.0); ap.add_argument("--fg_rebite_mm", type=float, default=6.0); ap.add_argument("--fg_rebite_max", type=int, default=3); ap.add_argument("--fg_lift_rot", default=""); ap.add_argument("--fg_lift_rot_max", type=float, default=60.0); ap.add_argument("--fg_lift_fine", type=float, default=0.0); ap.add_argument("--fg_force_keep", type=float, default=0.0); ap.add_argument("--fg_arc_after", type=float, default=0.0); ap.add_argument("--fg_pinch2", type=float, default=0.0); ap.add_argument("--fb_close", type=int, default=0, help="1 = closed-loop pinch close (crease/codex_feedback.EdgeClose)"); ap.add_argument("--ho_skip_full", type=int, default=0, help="1 = end the handover when every early check found 0 (no long full plan)"); ap.add_argument("--slide_sign", type=int, default=1, help="-1 = slide along the edge away from its middle"); ap.add_argument("--sup_release", default="lower", choices=["lower", "open_back"], help="how the support hand lets go after a verified pinch"); ap.add_argument("--ho_attempts", type=int, default=1, help="pinch attempts: after an empty close, back out and re-plan on the live state"); ap.add_argument("--swap_arms", type=int, default=0, help="1 = LEFT arm lifts/supports, RIGHT arm pinches (role swap)"); ap.add_argument("--pen_trace", type=int, default=0, help="1 = every 0.05 s: signed distance of every sheet vertex/triangle centroid to the convex hull of each RIGHT finger mesh at its live link pose (negative = mid-surface inside the finger)"); ap.add_argument("--selfcol", type=int, default=1); ap.add_argument("--selfcol_filt", type=float, default=0.006)
ap.add_argument("--lin_damp", type=float, default=0.6)
# task
ap.add_argument("--bite", type=float, default=0.030, help="fingertip goes this far in from the sheet edge (m)")
ap.add_argument("--close_q_mm", type=float, default=6.6, help="finger joint target per side when closed (mm); lower limit 5.84")
ap.add_argument("--lift", type=float, default=0.30); ap.add_argument("--move", type=float, default=0.25)
ap.add_argument("--hold", type=float, default=2.0); ap.add_argument("--speed", type=float, default=0.10)
ap.add_argument("--seed", type=int, default=0, help="0 = nominal placement; >0 = random sheet offset +-5 mm and yaw +-3 deg")
ap.add_argument("--arm_kp", type=float, default=20000.0, help="override arm joint stiffness (per rad); <0 = keep USD")
ap.add_argument("--ik_test", type=int, default=0); ap.add_argument("--settle_only", type=int, default=0); ap.add_argument("--tip_margin", type=float, default=0.020); ap.add_argument("--align", type=int, default=1); ap.add_argument("--flip", type=int, default=1, help="1 = grasp frame rotated 180 deg about the approach axis (equivalent for a parallel gripper; avoids the joint-7 limit)")
ap.add_argument("--out_dir", default="y", choices=["y", "x", "-x", "box"], help="box = views into the open carton; else carton side the sheet overhangs: y (+y face), x (+x face) or -x (-x face, robot side)")
ap.add_argument("--along_sign", type=float, default=1.0, help="--along: +1 fingers point +TAN, -1 fingers point -TAN")
ap.add_argument("--along", type=int, default=0, help="1 = pads parallel to the sheet edge: approach along the edge (-x) from beyond the sheet corner, pads cover ~80 mm of edge strip")
ap.add_argument("--edge_in", type=float, default=0.012, help="--along: closing-plane distance in from the sheet edge (m)")
ap.add_argument("--pitch", type=float, default=90.0, help="degrees to pitch the hand about the edge-tangent axis during the lift (90 = fingertips end pointing down, the sheet hangs from the fingertips along the pads)")
ap.add_argument("--peel", type=int, default=1, help="1 = after closing, lift along an arc up and inward over the carton (peel the sheet off the lid instead of dragging it over the edge)")
ap.add_argument("--board_mu", type=float, default=-1.0, help=">0: a thin static board (2 mm) on the carton top under the sheet with this friction (average combine)")
ap.add_argument("--export_usd", default="", help="save the edited scene (lids closed, kinematic carton, bubble sheet) as a flattened USD and exit")
ap.add_argument("--finger_mu", type=float, default=-1.0, help="diagnostic: override the finger contact material friction (/World/ContactPhysics/Material)")
ap.add_argument("--init_npz", default="", help="start the sheet (mesh points) from P_end of an earlier run (e.g. a flat-rest sheet relaxed with the lids closed); the rest metric still follows --rest_flat"); ap.add_argument("--rest_npy", default="", help="membrane+bend rest shape from a file (e.g. the near-isometric crease rest crease/iso_rest_r2.npy, solved once offline); start shape stays the authored wrap"); ap.add_argument("--rest_flat", type=int, default=0, help="1 = membrane rest shape = the flat grid (a flat sheet folded into the wrap); 0 = the wrapped mesh itself (keeps the authored in-plane metric)"); ap.add_argument("--fold_memory", type=int, default=1); ap.add_argument("--cand", type=int, default=0); ap.add_argument("--body_max", type=int, default=6); ap.add_argument("--diag_mug_off_at_grasp", type=int, default=0); ap.add_argument("--flip_c", type=int, default=0); ap.add_argument("--settle_dump", type=int, default=0); ap.add_argument("--sweep_file", default=""); ap.add_argument("--sweep_idx", type=int, default=0); ap.add_argument("--pull", type=int, default=0); ap.add_argument("--pull_back", type=float, default=0.05); ap.add_argument("--pull_up", type=float, default=0.10); ap.add_argument("--fold_h", type=float, default=0.07); ap.add_argument("--swing_deg", type=float, default=45.0); ap.add_argument("--swing_s", type=float, default=4.0); ap.add_argument("--gather", type=int, default=1); ap.add_argument("--gather_dz", type=float, default=0.001); ap.add_argument("--close_s", type=float, default=1.5); ap.add_argument("--lid_deg", type=float, default=162.0); ap.add_argument("--settle", type=float, default=2.5)
ap.add_argument("--straddle", type=float, default=0.030); ap.add_argument("--wall_margin", type=float, default=0.0); ap.add_argument("--max_tip_z", type=float, default=1.22); ap.add_argument("--out_y", type=float, default=0.42)
ap.add_argument("--video", default=""); ap.add_argument("--out", required=True)
ap.add_argument("--fg_gather", type=float, help="Vertical pinch depth below the settled surface in mm, using a fixed descent target")
ap.add_argument("--fg_slide", type=float, default=0., help="Start outside the edge and slide inward this many mm before closing in gather mode")
ap.add_argument("--fg_yaw", type=float, default=0.0, help="Rotate the gather closing axis about vertical in degrees")
ap.add_argument("--fg_width_scale", type=float, default=1., help="Scale pulling fingers along local X only. Keep drive, mass and central grip checks unchanged.")
ap.add_argument("--fg_trace_slip", action="store_true", help="Diagnostic only: record first failed lift check and follow residual contact to loss or 50 mm hold. Never score as success.")
a = ap.parse_args()
if not 0.5 <= a.fg_width_scale <= 3:
    ap.error("fg_width_scale must be in [0.5, 3]")
OUTP = os.path.abspath(a.out); os.makedirs(os.path.dirname(OUTP), exist_ok=True)
LOG = open(os.path.splitext(OUTP)[0] + ".txt", "w")
def P(*m):
    s = " ".join(str(x) for x in m); print("[T] " + s, flush=True); LOG.write(s + "\n"); LOG.flush()
P("argv:", " ".join(sys.argv))
from isaacsim import SimulationApp
app = SimulationApp({"headless": True, "width": 1280, "height": 720})
import carb, omni.usd, torch
from pxr import Usd, UsdGeom, UsdPhysics, UsdShade, PhysxSchema, Gf, Sdf, Vt
omni.usd.get_context().open_stage(a.usd)
for _ in range(10): app.update()
st = omni.usd.get_context().get_stage()
DT = 1.0/a.hz
RA = "/World/FrankaDualARM_with_WorkTable/RightARM"; B = RA + "/Geometry/base"; HAND = B + "/panda_hand"
LF, RF = B + "/panda_leftfinger", B + "/panda_rightfinger"
TIP = 0.1574; FACE0 = 0.0344; QOFF = 0.040 - FACE0       # fingertip along hand +z; inner pad face |y| = q - QOFF
TABLE_Z = 0.8335
# ---------------------------------------------------------------- scene edits (flap opening: mug in the carton, lids open)
for p in ("/World/sheet_vis",): st.GetPrimAtPath(p).SetActive(False)      # mug stays in the carton (flap-opening task)
for nm in ("fxp", "fxn", "fyp", "fyn"): st.GetPrimAtPath("/World/Box/crease_" + nm).SetActive(False)
for p in ("/World/Box/base", "/World/Box/fxp", "/World/Box/fxn", "/World/Box/fyp", "/World/Box/fyn"):
    UsdPhysics.RigidBodyAPI(st.GetPrimAtPath(p)).CreateKinematicEnabledAttr(True)
def _M44(pr): return np.array(UsdGeom.XformCache().GetLocalToWorldTransform(pr), float).T
def _gfm(M): return Gf.Matrix4d(*[float(x) for x in np.asarray(M).T.ravel()])
def _rot(ax, ang):
    ax = np.asarray(ax, float)/np.linalg.norm(ax); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    return np.eye(3) + math.sin(ang)*K + (1 - math.cos(ang))*K @ K
_info = json.load(open(os.path.join(os.path.dirname(a.usd), "scene_info.json")))
def _set_lid(pr, T, W0):
    par = _M44(pr.GetParent()); xf = UsdGeom.Xformable(pr); xf.ClearXformOpOrder(); xf.AddTransformOp().Set(_gfm(np.linalg.inv(par) @ (T @ W0)))
def _hinge_T(L_, ang):
    T = np.eye(4); R3 = _rot(L_["ax"], ang); h = np.array(L_["h"]); T[:3, :3] = R3; T[:3, 3] = h - R3 @ h; return T
for L_ in _info["lids"]:
    pr = st.GetPrimAtPath("/World/Box/" + L_["nm"]); W0 = _M44(pr); best = None
    for sg in (1, -1):                       # opening direction = the one that swings the lid UP at +90 deg
        _set_lid(pr, _hinge_T(L_, sg*math.radians(90.0)), W0)
        zc = float(UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(pr).ComputeAlignedRange().GetMax()[2])
        if best is None or zc > best[0]: best = (zc, sg)
    sg = best[1]; _set_lid(pr, _hinge_T(L_, sg*math.radians(a.lid_deg - L_["deg"])), W0)
    _rr = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(pr).ComputeAlignedRange()
    print("[T] opened lid %s from %.0f to %.0f deg: bbox min %s max %s" % (L_["nm"], L_["deg"], a.lid_deg, [round(x, 3) for x in _rr.GetMin()], [round(x, 3) for x in _rr.GetMax()]), flush=True)
bc = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"])
_rb = bc.ComputeWorldBound(st.GetPrimAtPath("/World/Box/base")).ComputeAlignedRange()
BOX_MIN, BOX_MAX = np.array(_rb.GetMin()), np.array(_rb.GetMax()); BOX_TOP = float(BOX_MAX[2])           # carton walls (lids open)
P("carton walls bbox", BOX_MIN.round(4).tolist(), BOX_MAX.round(4).tolist())
if a.board_mu > 0:
    _bd = UsdGeom.Cube.Define(st, "/World/sheet_board"); _bd.CreateSizeAttr(1.0); _bx = UsdGeom.Xformable(_bd)
    _bx.AddTranslateOp().Set(Gf.Vec3d(float(0.5*(BOX_MIN[0] + BOX_MAX[0])), float(0.5*(BOX_MIN[1] + BOX_MAX[1])), BOX_TOP + 0.001))
    _bx.AddScaleOp().Set(Gf.Vec3f(float(BOX_MAX[0] - BOX_MIN[0]), float(BOX_MAX[1] - BOX_MIN[1]), 0.002)); UsdPhysics.CollisionAPI.Apply(_bd.GetPrim())
    _bm = UsdShade.Material.Define(st, "/World/sheet_board_mat"); _bmp = UsdPhysics.MaterialAPI.Apply(_bm.GetPrim()); _bmp.CreateStaticFrictionAttr(a.board_mu); _bmp.CreateDynamicFrictionAttr(a.board_mu)
    PhysxSchema.PhysxMaterialAPI.Apply(_bm.GetPrim()).CreateFrictionCombineModeAttr("average")
    UsdShade.MaterialBindingAPI.Apply(_bd.GetPrim()).Bind(_bm, UsdShade.Tokens.weakerThanDescendants, "physics")
    BOX_TOP += 0.002; P("board on carton top: friction %.2f (average); support top %.4f" % (a.board_mu, BOX_TOP))
_cm0 = st.GetPrimAtPath("/World/ContactPhysics/Material")
if _cm0.IsValid():
    if a.finger_dyn >= 0: _cm0.GetAttribute("physics:dynamicFriction").Set(float(a.finger_dyn))                    # DIAGNOSTIC (user 2026-12-24): single-variable pad dynamic friction
    if a.finger_combine: PhysxSchema.PhysxMaterialAPI.Apply(_cm0).CreateFrictionCombineModeAttr(a.finger_combine)   # DIAGNOSTIC: friction combine mode of the pad material
    _cmc = _cm0.GetAttribute("physxMaterial:frictionCombineMode")
    P("finger contact material: static %.3f dynamic %.3f combine %s%s" % (_cm0.GetAttribute("physics:staticFriction").Get(), _cm0.GetAttribute("physics:dynamicFriction").Get(),
      (_cmc.Get() if _cmc and _cmc.IsValid() and _cmc.Get() else "unset (PhysX default average)"), " [DIAGNOSTIC OVERRIDE]" if (a.finger_dyn >= 0 or a.finger_combine) else ""))
if a.finger_mu >= 0:
    _cm = st.GetPrimAtPath("/World/ContactPhysics/Material"); _cm.GetAttribute("physics:staticFriction").Set(float(a.finger_mu)); _cm.GetAttribute("physics:dynamicFriction").Set(float(a.finger_mu))
    P("DIAGNOSTIC finger friction override:", a.finger_mu)
# ---------------------------------------------------------------- the environment's own wrap, converted to a surface deformable at the same path
G = 36; SH = "/World/plate"
_old = st.GetPrimAtPath(SH)
if _old.GetTypeName() == "Mesh":                    # already converted (scene_dir from convert_volwrap_to_surface.py): use it as shipped
    PTS0 = np.array(UsdGeom.Mesh(_old).GetPointsAttr().Get(), float)[:G*G].copy(); P("using the shipped surface wrap at /World/plate (no conversion)")
else:
    _Pall = np.array(UsdGeom.TetMesh(_old).GetPointsAttr().Get(), float); PTS0 = _Pall[:G*G].copy()   # 36x36 cloth layer (build_log: 布面 1296)
    st.RemovePrim(SH)
REST0 = PTS0.copy()                                      # authored wrap = membrane rest shape (unless --rest_flat); kept separate from the start positions
_IP_LATE = None
if a.init_npz and len(np.load(a.init_npz)["P_end"]) != len(PTS0):
    _IP_LATE = np.load(a.init_npz)["P_end"].astype(float)      # a P_end from a refined run: applied after refinement
elif a.init_npz:
    _ip = np.load(a.init_npz)["P_end"]
    P("initial sheet points from %s (max shift %.1f mm vs the authored wrap); rest shape stays the authored wrap" % (a.init_npz, float(np.linalg.norm(_ip - PTS0, axis=1).max()*1000))); PTS0 = _ip.astype(float).copy()
G_ORIG = G; SP_ORIG = None
RESTF = None
if a.refine > 1:
    def _refine(PP):
        _Pg0 = PP.reshape(G, G, 3); k_ = a.refine; Gn = (G - 1)*k_ + 1; _Pn = np.zeros((Gn, Gn, 3))
        for jj in range(Gn):
            for ii in range(Gn):
                j0, i0 = min(jj//k_, G - 2), min(ii//k_, G - 2); v_, u_ = jj/k_ - j0, ii/k_ - i0
                _Pn[jj, ii] = (1 - u_)*(1 - v_)*_Pg0[j0, i0] + u_*(1 - v_)*_Pg0[j0, i0 + 1] + (1 - u_)*v_*_Pg0[j0 + 1, i0] + u_*v_*_Pg0[j0 + 1, i0 + 1]
        return _Pn.reshape(-1, 3)
    SP_ORIG = float(np.median(np.linalg.norm(np.diff(REST0.reshape(G, G, 3), axis=1), axis=2)))
    PTS0 = _refine(PTS0); REST0 = _refine(REST0); k_ = a.refine; G = (G - 1)*k_ + 1
    if _IP_LATE is not None:
        assert len(_IP_LATE) == G*G, "init_npz grid mismatch"; PTS0 = _IP_LATE.copy(); P("initial sheet points from %s (refined grid, %d pts)" % (a.init_npz, len(PTS0)))
    print("[T] refined the original cloth grid x%d: %d x %d vertices (same surface)" % (k_, G, G), flush=True)
if a.rest_npy:
    _R = np.load(a.rest_npy); assert len(_R) == len(PTS0), "rest_npy grid mismatch (%d vs %d)" % (len(_R), len(PTS0)); RESTF = _R.astype(float)
TRI = []
for j in range(G - 1):
    for i in range(G - 1):
        v0, v1, v2, v3 = j*G + i, j*G + i + 1, (j + 1)*G + i, (j + 1)*G + i + 1
        TRI += [(v0, v1, v3), (v0, v3, v2)]
TRI = np.array(TRI, int); a.n = G
EDGES = np.unique(np.sort(np.r_[TRI[:, [0, 1]], TRI[:, [1, 2]], TRI[:, [0, 2]]], axis=1), axis=0)
REST_LEN = np.linalg.norm(REST0[EDGES[:, 0]] - REST0[EDGES[:, 1]], axis=1)
h_ = float(np.median(REST_LEN[REST_LEN < np.percentile(REST_LEN, 60)]))       # grid spacing (axis-aligned edges)
FLAT = np.array([[i*h_, j*h_, 0.0] for j in range(G) for i in range(G)])
SOLVER_REST_LEN = np.linalg.norm(FLAT[EDGES[:, 0]] - FLAT[EDGES[:, 1]], axis=1) if a.rest_flat else (np.linalg.norm(RESTF[EDGES[:, 0]] - RESTF[EDGES[:, 1]], axis=1) if RESTF is not None else REST_LEN)   # edge lengths of the rest shape the SOLVER actually uses
def edge_ratios(Pq):
    """(max stretch vs the solver's rest, max stretch vs the authored wrap geometry) - report both, never mix them"""
    L_ = np.linalg.norm(Pq[EDGES[:, 0]] - Pq[EDGES[:, 1]], axis=1); return float((L_/SOLVER_REST_LEN).max()), float((L_/REST_LEN).max())
mm = UsdGeom.Mesh.Define(st, SH); sp = mm.GetPrim()
v3 = lambda X: Vt.Vec3fArray([Gf.Vec3f(*map(float, q)) for q in X])
mm.GetPointsAttr().Set(v3(PTS0)); mm.GetFaceVertexCountsAttr().Set(Vt.IntArray([3]*len(TRI))); mm.GetFaceVertexIndicesAttr().Set(Vt.IntArray([int(i) for i in TRI.ravel()]))
for api in ("OmniPhysicsDeformableBodyAPI", "OmniPhysicsSurfaceDeformableSimAPI", "PhysicsCollisionAPI", "MaterialBindingAPI", "PhysxSurfaceDeformableBodyAPI", "PhysxCollisionAPI"): sp.ApplyAPI(api)
sp.ApplyAPI("OmniPhysicsDeformablePoseAPI", "filter")
sp.CreateAttribute("omniphysics:restShapePoints", Sdf.ValueTypeNames.Point3fArray).Set(v3(FLAT if a.rest_flat else (RESTF if RESTF is not None else REST0))); P("membrane rest shape: %s" % ("flat grid %.1f mm" % (h_*1000) if a.rest_flat else ("file %s" % a.rest_npy if RESTF is not None else "authored wrap (authored metric)")))
sp.CreateAttribute("omniphysics:restTriVtxIndices", Sdf.ValueTypeNames.Int3Array).Set(Vt.Vec3iArray([Gf.Vec3i(*map(int, t)) for t in TRI]))
sp.CreateAttribute("omniphysics:restBendAnglesDefault", Sdf.ValueTypeNames.Token).Set("restShapeDefault" if a.fold_memory else "flatDefault")   # keep the packed (folded) shape so the empty wrap supports itself
sp.CreateAttribute("deformablePose:filter:omniphysics:points", Sdf.ValueTypeNames.Point3fArray).Set(v3(FLAT))   # self-collision filter pose = flat sheet
sp.CreateAttribute("deformablePose:filter:omniphysics:purposes", Sdf.ValueTypeNames.TokenArray).Set(Vt.TokenArray(["selfCollisionFilterPose"]))
MAXVEL = a.maxvel if a.maxvel > 0 else a.co*a.hz
for k_, ty, v_ in (("physxCollision:contactOffset", Sdf.ValueTypeNames.Float, a.co), ("physxCollision:restOffset", Sdf.ValueTypeNames.Float, a.ro),
                   ("physxDeformableBody:selfCollision", Sdf.ValueTypeNames.Bool, bool(a.selfcol)), ("physxDeformableBody:selfCollisionFilterDistance", Sdf.ValueTypeNames.Float, a.selfcol_filt),
                   ("physxDeformableBody:solverPositionIterationCount", Sdf.ValueTypeNames.UInt, a.iters), ("physxDeformableBody:linearDamping", Sdf.ValueTypeNames.Float, a.lin_damp),
                   ("physxDeformableBody:maxDepenetrationVelocity", Sdf.ValueTypeNames.Float, a.maxdepen), ("physxDeformableBody:maxLinearVelocity", Sdf.ValueTypeNames.Float, MAXVEL),
                   ("physxDeformableBody:collisionIterationMultiplier", Sdf.ValueTypeNames.UInt, 2), ("physxDeformableBody:collisionPairUpdateFrequency", Sdf.ValueTypeNames.UInt, 2)):
    sp.CreateAttribute(k_, ty).Set(v_)
m = UsdShade.Material.Define(st, "/World/plate_surface_mat").GetPrim()
for api in ("OmniPhysicsBaseMaterialAPI", "OmniPhysicsDeformableMaterialAPI", "OmniPhysicsSurfaceDeformableMaterialAPI", "PhysxSurfaceDeformableMaterialAPI"): m.ApplyAPI(api)
for k_, v_ in (("omniphysics:youngsModulus", a.young), ("omniphysics:poissonsRatio", a.poisson), ("omniphysics:density", a.density),
               ("omniphysics:dynamicFriction", a.fric), ("omniphysics:staticFriction", a.fric), ("omniphysics:surfaceThickness", a.thick),
               ("omniphysics:surfaceBendStiffness", a.bend), ("physxDeformableMaterial:bendDamping", 0.85), ("physxDeformableMaterial:elasticityDamping", 0.85)):
    m.CreateAttribute(k_, Sdf.ValueTypeNames.Float).Set(float(v_))
UsdShade.MaterialBindingAPI.Apply(sp).Bind(UsdShade.Material(m), UsdShade.Tokens.weakerThanDescendants, "physics")
UsdGeom.Imageable(sp).CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)
L = h_*(G - 1); MASS = a.density*a.thick*L*L
P("wrap -> surface deformable at %s: %d pts, spacing %.1f mm, sheet %.0f mm, %.1f g, E %.0f, bend %.0f, thick %.1f mm, ro/co %.1f/%.1f mm, maxvel %.2f, selfcol %d (flat filter pose, %.1f mm)"
  % (SH, G*G, h_*1000, L*1000, MASS*1000, a.young, a.bend, a.thick*1000, a.ro*1000, a.co*1000, MAXVEL, a.selfcol, a.selfcol_filt*1000))
if a.export_usd:
    UsdGeom.Imageable(sp).CreateVisibilityAttr().Set(UsdGeom.Tokens.inherited)
    st.Export(os.path.abspath(a.export_usd)); P("exported scene ->", os.path.abspath(a.export_usd)); LOG.close(); app.close(); sys.exit(0)
if a.gate > 0:                                   # diagnostic clamp plates (kinematic rigid boxes), parked far away until used
    from pxr import UsdPhysics as _UP
    for _nm in (("gateA", "gateB", "gateC", "gateD") if a.gate_both else ("gateA", "gateB")):
        _x = UsdGeom.Xform.Define(st, "/World/" + _nm); _x.AddTranslateOp().Set(Gf.Vec3d(0.0, 0.0, 3.0 + 0.1*"ABCD".index(_nm[-1]))); _x.AddOrientOp().Set(Gf.Quatf(1, 0, 0, 0))
        _UP.RigidBodyAPI.Apply(_x.GetPrim()).CreateKinematicEnabledAttr(True)
        _c = UsdGeom.Cube.Define(st, "/World/%s/geo" % _nm); _c.CreateSizeAttr(1.0); UsdGeom.Xformable(_c).AddScaleOp().Set(Gf.Vec3f(0.020, 0.120, 0.005))
        _UP.CollisionAPI.Apply(_c.GetPrim())
# ---------------------------------------------------------------- free-floating copy of the blue FR3 gripper (diagnostic platform, user 2026-12-23)
if a.float_grip:
    # same hand + finger collision meshes, masses, finger drive (force, 3000/60, 20 N, 5.84-40 mm) and contact material as the scene's FR3 hand; moved ONLY by joint drives of a
    # fixed-base articulation  anchor -> X -> Y -> Z (prismatic) -> Z -> Y -> X (revolute) -> hand -> 2 prismatic fingers; targets follow smooth speed-limited paths (no teleport, no attach)
    _xc = UsdGeom.XformCache(); _HB = RA + "/Geometry/base/"; _Hm = np.array(_xc.GetLocalToWorldTransform(st.GetPrimAtPath(_HB + "panda_hand")), float).T
    def _meshes(link):
        out_ = []; lp_ = st.GetPrimAtPath(_HB + link); Ml_ = np.array(_xc.GetLocalToWorldTransform(lp_), float).T
        for q_ in Usd.PrimRange(lp_):
            if q_.IsA(UsdGeom.Mesh) and q_.HasAPI(UsdPhysics.CollisionAPI):
                m_ = UsdGeom.Mesh(q_); M_ = np.array(_xc.GetLocalToWorldTransform(q_), float).T; Q_ = np.array(m_.GetPointsAttr().Get(), float)
                out_.append(((np.linalg.inv(Ml_) @ (M_ @ np.c_[Q_, np.ones(len(Q_))].T)).T[:, :3], np.array(m_.GetFaceVertexCountsAttr().Get()), np.array(m_.GetFaceVertexIndicesAttr().Get()),
                             q_.GetAttribute("physics:approximation").Get()))
        return out_, float(lp_.GetAttribute("physics:mass").Get() or 0.05)
    FG_ANCHOR = np.array([float(x) for x in a.fg_anchor.split(",")])
    def _link(path, mass, inertia=1e-4):
        x_ = UsdGeom.Xform.Define(st, path); x_.AddTranslateOp().Set(Gf.Vec3d(*map(float, FG_ANCHOR))); x_.AddOrientOp().Set(Gf.Quatf(1, 0, 0, 0)); p_ = x_.GetPrim()
        UsdPhysics.RigidBodyAPI.Apply(p_); mm_ = UsdPhysics.MassAPI.Apply(p_); mm_.CreateMassAttr(mass); mm_.CreateDiagonalInertiaAttr(Gf.Vec3f(inertia, inertia, inertia)); return p_
    def _geo(link_path, meshes, shift, color, material=None):
        for k_, (Q_, C_, I_, ap_) in enumerate(meshes):
            g_ = UsdGeom.Mesh.Define(st, link_path + "/geo%d" % k_); g_.GetPointsAttr().Set(Vt.Vec3fArray([Gf.Vec3f(*map(float, q + shift)) for q in Q_]))
            g_.GetFaceVertexCountsAttr().Set(Vt.IntArray([int(c) for c in C_])); g_.GetFaceVertexIndicesAttr().Set(Vt.IntArray([int(i) for i in I_])); g_.CreateDisplayColorAttr([Gf.Vec3f(*color)])
            gp_ = g_.GetPrim(); UsdPhysics.CollisionAPI.Apply(gp_); UsdPhysics.MeshCollisionAPI.Apply(gp_).CreateApproximationAttr(ap_ or "convexHull")
            pc_ = PhysxSchema.PhysxCollisionAPI.Apply(gp_); pc_.CreateContactOffsetAttr(0.001); pc_.CreateRestOffsetAttr(0.0)
            if material is not None: UsdShade.MaterialBindingAPI.Apply(gp_).Bind(material, UsdShade.Tokens.weakerThanDescendants, "physics")
    def _q_of(T_, anchor_):                                               # pose -> (px, py, pz, rz, ry, rx) of the free-gripper chain (same convention as pose_to_q)
        R0_ = T_[:3, :3]; b_ = math.asin(max(-1.0, min(1.0, -R0_[2, 0]))); a_ = math.atan2(R0_[1, 0], R0_[0, 0]); c_ = math.atan2(R0_[2, 1], R0_[2, 2])
        return np.r_[T_[:3, 3] - anchor_, a_, b_, c_]
    def _build_fg(FGP, FG_ANCHOR_B, init_q=None, init_f=None):
        global FG_ANCHOR, _hm, _hmass, _lm, _fmass, _rm
        FG_ANCHOR = FG_ANCHOR_B
        anc = _link(FGP + "/anchor", 1.0); UsdPhysics.ArticulationRootAPI.Apply(anc)
        fx_ = UsdPhysics.FixedJoint.Define(st, FGP + "/fix"); fx_.CreateBody1Rel().SetTargets([anc.GetPath()]); fx_.CreateLocalPos0Attr(Gf.Vec3f(*map(float, FG_ANCHOR)))
        chain_ = [("px", "prismatic", "X"), ("py", "prismatic", "Y"), ("pz", "prismatic", "Z"), ("rz", "revolute", "Z"), ("ry", "revolute", "Y"), ("hand", "revolute", "X")]
        prev_ = anc; FG_DOF = []
        _hm, _hmass = _meshes("panda_hand"); _lm, _fmass = _meshes("panda_leftfinger"); _rm, _ = _meshes("panda_rightfinger")
        for nm_, kind_, ax_ in chain_:
            lk_ = _link(FGP + "/" + nm_, _hmass if nm_ == "hand" else 0.05)
            j_ = (UsdPhysics.PrismaticJoint if kind_ == "prismatic" else UsdPhysics.RevoluteJoint).Define(st, FGP + "/j_" + nm_); j_.CreateAxisAttr(ax_)
            j_.CreateBody0Rel().SetTargets([prev_.GetPath()]); j_.CreateBody1Rel().SetTargets([lk_.GetPath()])
            j_.CreateLocalPos0Attr(Gf.Vec3f(0, 0, 0)); j_.CreateLocalPos1Attr(Gf.Vec3f(0, 0, 0)); j_.CreateLocalRot0Attr(Gf.Quatf(1, 0, 0, 0)); j_.CreateLocalRot1Attr(Gf.Quatf(1, 0, 0, 0))
            d_ = UsdPhysics.DriveAPI.Apply(j_.GetPrim(), "linear" if kind_ == "prismatic" else "angular"); d_.CreateTypeAttr("force")
            if kind_ == "prismatic": j_.CreateLowerLimitAttr(-1.0); j_.CreateUpperLimitAttr(1.0); d_.CreateStiffnessAttr(a.fg_kp); d_.CreateDampingAttr(a.fg_kd); d_.CreateMaxForceAttr(a.fg_fmax)
            else: d_.CreateStiffnessAttr(a.fg_kr); d_.CreateDampingAttr(a.fg_kr*0.1); d_.CreateMaxForceAttr(a.fg_tmax)        # angular drive units are per degree
            d_.CreateTargetPositionAttr(0.0); prev_ = lk_
            if init_q is not None:                                        # fg_state: initial joint state authored before world.reset (tensor writes before the first step were ignored)
                k_i = [c_[0] for c_ in chain_].index(nm_); val_ = float(init_q[k_i]) if kind_ == "prismatic" else math.degrees(float(init_q[k_i])); tok_ = "linear" if kind_ == "prismatic" else "angular"
                j_.GetPrim().ApplyAPI("PhysicsJointStateAPI", tok_); j_.GetPrim().CreateAttribute("state:%s:physics:position" % tok_, Sdf.ValueTypeNames.Float).Set(val_)
                j_.GetPrim().CreateAttribute("state:%s:physics:velocity" % tok_, Sdf.ValueTypeNames.Float).Set(0.0); d_.GetTargetPositionAttr().Set(val_)
        hand_ = prev_; _geo(hand_.GetPath().pathString, _hm, np.zeros(3), (0.15, 0.35, 0.85))
        _fmat = UsdShade.Material(st.GetPrimAtPath("/World/ContactPhysics/Material"))
        if FGP == "/World/FloatGrip" and a.fg_width_scale != 1:
            for points, *_ in _lm + _rm:
                points[:, 0] *= a.fg_width_scale
            P("G1 width scale %.3f, finger X spans mm %s" % (a.fg_width_scale,
              [round(float(np.ptp(np.vstack([m[0] for m in meshes])[:, 0]))*1000, 2) for meshes in (_lm, _rm)]))
        for nm_, ms_, sd_ in (("lf", _lm, 1), ("rf", _rm, -1)):
            lk_ = _link(FGP + "/" + nm_, _fmass, 2e-5); _geo(lk_.GetPath().pathString, ms_, np.array([0, 0, 0.0584]), (0.15, 0.35, 0.85), _fmat)     # finger link frame = hand frame shifted by +-q along y
            j_ = UsdPhysics.PrismaticJoint.Define(st, FGP + "/j_" + nm_); j_.CreateAxisAttr("Y"); j_.CreateBody0Rel().SetTargets([hand_.GetPath()]); j_.CreateBody1Rel().SetTargets([lk_.GetPath()])
            j_.CreateLocalPos0Attr(Gf.Vec3f(0, 0, 0)); j_.CreateLocalPos1Attr(Gf.Vec3f(0, 0, 0)); j_.CreateLocalRot0Attr(Gf.Quatf(1, 0, 0, 0)); j_.CreateLocalRot1Attr(Gf.Quatf(1, 0, 0, 0))
            j_.CreateLowerLimitAttr(-0.040 if sd_ < 0 else 0.0058368); j_.CreateUpperLimitAttr(-0.0058368 if sd_ < 0 else 0.040)
            d_ = UsdPhysics.DriveAPI.Apply(j_.GetPrim(), "linear"); d_.CreateTypeAttr("force"); d_.CreateStiffnessAttr(3000.0); d_.CreateDampingAttr(60.0); d_.CreateMaxForceAttr(20.0)
            d_.CreateTargetPositionAttr(sd_*(0.040 if init_f is None else float(init_f)))
            if init_f is not None:
                j_.GetPrim().ApplyAPI("PhysicsJointStateAPI", "linear"); j_.GetPrim().CreateAttribute("state:linear:physics:position", Sdf.ValueTypeNames.Float).Set(sd_*float(init_f))
                j_.GetPrim().CreateAttribute("state:linear:physics:velocity", Sdf.ValueTypeNames.Float).Set(0.0)
        for body in ("hand", "lf", "rf"):
            report = PhysxSchema.PhysxContactReportAPI.Apply(st.GetPrimAtPath(FGP + "/" + body))
            report.CreateThresholdAttr(0.0)
        P("FLOAT_GRIP built: anchor %s, hand mass %.3f, finger mass %.3f, hand meshes %d, finger meshes %d/%d" % (FG_ANCHOR.tolist(), _hmass, _fmass, len(_hm), len(_lm), len(_rm)))
        return FGP
    _IQ1 = _IQ2 = _IF1 = _IF2 = None
    if a.fg_state:                                                        # initial gripper configuration for the saved-state start (authored in USD, applied at reset)
        _FSb = np.load(a.fg_state); _pkb = json.load(open(a.fg_pick)); _cb = np.array(_pkb["closing"], float); _db = np.array(_pkb["approach"], float); _Rb = np.c_[np.cross(_cb, _db), _cb, _db]
        _Tb1 = np.eye(4); _Tb1[:3, :3] = _Rb; _Tb1[:3, 3] = np.array(_pkb["tip"], float) - _Rb[:, 2]*0.1574
        _IQ1 = _q_of(_Tb1, np.array([float(x) for x in a.fg_anchor.split(",")])); _IF1 = float(_pkb["q_open_mm"])/1000.0
        _IQ2 = _q_of(_FSb["TR"], np.array([float(x) for x in a.fg_anchor2.split(",")])); _IF2 = float(np.mean(_FSb["qR"][np.array(_FSb["IF"])]))
    _build_fg("/World/FloatGrip", np.array([float(x) for x in a.fg_anchor.split(",")]), _IQ1, _IF1)
    _pull_lm, _pull_rm = _lm, _rm
    FG_ANCHOR2 = np.array([float(x) for x in a.fg_anchor2.split(",")])
    if a.fg_two: _build_fg("/World/FloatGrip2", FG_ANCHOR2, _IQ2, _IF2)                 # second blue gripper (support), identical model
    FG_ANCHOR = np.array([float(x) for x in a.fg_anchor.split(",")]); FGP = "/World/FloatGrip"
# ---------------------------------------------------------------- world + video
from isaacsim.core.api import World
_scn = st.GetPrimAtPath("/physicsScene"); SCN0 = {at.GetName(): at.Get() for at in _scn.GetAttributes() if at.HasAuthoredValue()}
world = World(physics_dt=DT, rendering_dt=DT*8, stage_units_in_meters=1.0, backend="torch", device="cuda:0")
for k_, v_ in SCN0.items():
    at = _scn.GetAttribute(k_)
    if at.Get() != v_: at.Set(v_)
_scn.GetAttribute("physxScene:timeStepsPerSecond").Set(a.hz)
# visual skin: two layers (+-2 mm along vertex normals = the 4 mm physical thickness) with the ORIGINAL scene's bubble material (/World/film: UsdPreviewSurface + bubble_normal.png)
_NV = len(PTS0); _TRI2 = np.r_[TRI, TRI[:, ::-1] + _NV]
VIS = UsdGeom.Mesh.Define(st, "/World/bubble_sheet_vis"); VIS.CreateFaceVertexCountsAttr([3]*len(_TRI2)); VIS.CreateFaceVertexIndicesAttr(_TRI2.ravel().tolist())
VIS.CreatePointsAttr(v3(np.r_[PTS0, PTS0])); VIS.CreateDoubleSidedAttr(True); VIS.CreateDisplayColorAttr([Gf.Vec3f(0.90, 0.95, 0.97)])
_FLATUV = np.array([[(k % G)/(G - 1.0)*6.0, (k//G)/(G - 1.0)*6.0] for k in range(_NV)], np.float32)
_pv = UsdGeom.PrimvarsAPI(VIS.GetPrim()).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex); _pv.Set(Vt.Vec2fArray.FromNumpy(np.r_[_FLATUV, _FLATUV]))
_film = st.GetPrimAtPath("/World/film")
if _film and _film.IsValid(): UsdShade.MaterialBindingAPI.Apply(VIS.GetPrim()).Bind(UsdShade.Material(_film)); print("[T] visual: bound the original bubble material /World/film to the wrap skin", flush=True)
def _skin(Pn):
    Fn = np.cross(Pn[TRI[:, 1]] - Pn[TRI[:, 0]], Pn[TRI[:, 2]] - Pn[TRI[:, 0]]); Vn = np.zeros_like(Pn)
    for k in range(3): np.add.at(Vn, TRI[:, k], Fn)
    Vn /= np.linalg.norm(Vn, axis=1, keepdims=True) + 1e-12; return np.r_[Pn + Vn*a.thick/2, Pn - Vn*a.thick/2]
CAMS = []; RAW = None
if a.video:
    import imageio, omni.replicator.core as rep
    from isaacsim.core.utils.viewports import set_camera_view
    _cams = {"y": (((1.05, -0.45, 1.60), (0.30, 0.05, 1.10)), ((1.20, 0.15, 1.20), (0.30, 0.10, 1.12))),
             "-x": (((-0.45, -0.55, 1.35), (0.15, 0.05, 1.05)), ((-0.35, 0.05, 1.15), (0.15, 0.05, 1.05))),
             "x": (((0.95, -0.60, 1.35), (0.45, 0.0, 1.05)), ((1.00, 0.0, 1.15), (0.45, 0.0, 1.05))),
             "box": (((0.80, -0.50, 1.38), (0.30, 0.0, 0.90)), ((0.31, -0.02, 1.62), (0.30, 0.0, 0.90)))}[a.out_dir]
    for nm_, (eye, tg) in zip(("ang", "front"), _cams):
        cp = "/World/task_cam_" + nm_; cc = UsdGeom.Camera.Define(st, cp); cc.GetFocalLengthAttr().Set(20.0); cc.GetClippingRangeAttr().Set(Gf.Vec2f(0.005, 100.0))
        rp = rep.create.render_product(cp, (800, 600)); an = rep.AnnotatorRegistry.get_annotator("rgb"); an.attach([rp]); CAMS.append(an)
        set_camera_view(eye=eye, target=tg, camera_prim_path=cp)
    RAW = imageio.get_writer(os.path.abspath(a.video), fps=30, codec="libx264", quality=8, pixelformat="yuv420p", macro_block_size=1)
world.reset()
import omni.physics.tensors as tensors
sv = tensors.create_simulation_view("torch", stage_id=omni.usd.get_context().get_stage_id()); sv.set_subspace_roots("/")
arm = sv.create_articulation_view(RA); assert arm.count == 1, "right arm articulation not found"
DOF = list(arm.dof_paths[0]); LNK = list(arm.link_paths[0])
IA = [next(i for i, p in enumerate(DOF) if p.endswith("fr3v2_1_joint%d" % k)) for k in range(1, 8)]
IF = [next(i for i, p in enumerate(DOF) if p.endswith("panda_finger_joint%d" % k)) for k in (1, 2)]
IH = next(i for i, p in enumerate(LNK) if p.endswith("panda_hand"))
sheet = sv.create_surface_deformable_body_view(SH); assert sheet.count == 1
DEV = "cuda:0"; I0 = torch.tensor([0], dtype=torch.int32, device=DEV)
tn = lambda x: x.detach().cpu().numpy().astype(float)
tt = lambda x: torch.tensor(np.asarray(x, np.float32), device=DEV)
if a.float_grip and a.fg_state:                  # INITIAL CONDITION ONLY (before the first physics step): sheet = saved held state (via --init_npz), support gripper = the saved support-hand pose
    _FS0 = np.load(a.fg_state); _pk0 = json.load(open(a.fg_pick))  # and fingers, pinch gripper = the planned grasp pose, fingers open; afterwards everything moves only by joint drives
    def _place0(path_, anchor_, T_, qf_):
        v0_ = sv.create_articulation_view(path_ + "/anchor"); D0_ = [p_.split("/")[-1] for p_ in v0_.dof_paths[0]]; q0_ = tn(v0_.get_dof_positions()).reshape(-1).copy()
        R0_ = T_[:3, :3]; b_ = math.asin(max(-1.0, min(1.0, -R0_[2, 0]))); a_ = math.atan2(R0_[1, 0], R0_[0, 0]); c_ = math.atan2(R0_[2, 1], R0_[2, 2])
        for n_, x_ in zip(("px", "py", "pz", "rz", "ry", "hand"), np.r_[T_[:3, 3] - anchor_, a_, b_, c_]): q0_[D0_.index("j_" + n_)] = x_
        q0_[D0_.index("j_lf")] = qf_; q0_[D0_.index("j_rf")] = -qf_
        v0_.set_dof_positions(tt(q0_[None]), I0); v0_.set_dof_position_targets(tt(q0_[None]), I0); v0_.set_dof_velocities(tt(q0_[None]*0), I0)
        return v0_
    _cp0 = np.array(_pk0["closing"], float); _dp0 = np.array(_pk0["approach"], float); _Rg0 = np.c_[np.cross(_cp0, _dp0), _cp0, _dp0]; _Tg1 = np.eye(4); _Tg1[:3, :3] = _Rg0
    _Tg1[:3, 3] = np.array(_pk0["tip"], float) - _Rg0[:, 2]*0.1574
    pass                                                                  # gripper start configuration is authored in USD (_build_fg init_q); tensor writes here were ignored before the first step
    P("FG_STATE placed: g1 hand %s (pick v %d bite %.0f open %.0f), g2 hand %s fingers %.2f mm" % ((_Tg1[:3, 3]*1000).round(1).tolist(), _pk0["v"], _pk0["bite_mm"], _pk0["q_open_mm"],
      (_FS0["TR"][:3, 3]*1000).round(1).tolist(), float(np.mean(_FS0["qR"][np.array(_FS0["IF"])]))*1000))
P("arm dofs %d links %d; arm idx %s finger idx %s hand link %d; jacobian shape %s" % (len(DOF), len(LNK), IA, IF, IH, tuple(arm.get_jacobians().shape)))
if a.arm_kp > 0:
    _k = arm.get_dof_stiffnesses(); _d = arm.get_dof_dampings(); kp = tn(_k).reshape(1, -1); kd = tn(_d).reshape(1, -1)
    kp[0, IA] = a.arm_kp; kd[0, IA] = 2*math.sqrt(a.arm_kp)*3
    _i = torch.tensor([0], dtype=torch.int32, device=_k.device)
    arm.set_dof_stiffnesses(torch.tensor(kp, dtype=torch.float32, device=_k.device), _i); arm.set_dof_dampings(torch.tensor(kd, dtype=torch.float32, device=_d.device), _i)
if a.finger_kp > 0:
    _k = arm.get_dof_stiffnesses(); _d = arm.get_dof_dampings(); kp = tn(_k).reshape(1, -1); kd = tn(_d).reshape(1, -1)
    kp[0, IF] = a.finger_kp; kd[0, IF] = 2*math.sqrt(a.finger_kp*0.034)*2
    _i = torch.tensor([0], dtype=torch.int32, device=_k.device)
    arm.set_dof_stiffnesses(torch.tensor(kp, dtype=torch.float32, device=_k.device), _i); arm.set_dof_dampings(torch.tensor(kd, dtype=torch.float32, device=_d.device), _i)
P("arm gains (stiffness, damping) on arm dofs:", tn(arm.get_dof_stiffnesses()).reshape(-1)[IA].round(1).tolist(), tn(arm.get_dof_dampings()).reshape(-1)[IA].round(1).tolist(),
  "finger:", tn(arm.get_dof_stiffnesses()).reshape(-1)[IF].round(1).tolist(), "max force finger", tn(arm.get_dof_max_forces()).reshape(-1)[IF].round(1).tolist())
def quat_to_R(qxyzw):
    x, y, z, w = qxyzw
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
def hand_T():
    tr = tn(arm.get_link_transforms()).reshape(-1, 7)[IH]; T = np.eye(4); T[:3, :3] = quat_to_R(tr[3:]); T[:3, 3] = tr[:3]; return T
def qpos(): return tn(arm.get_dof_positions()).reshape(-1)
def sheet_pts(): return tn(sheet.get_simulation_nodal_positions()).reshape(-1, 3)[:len(PTS0)]
TGT = qpos().copy()
def push(): arm.set_dof_position_targets(tt(TGT[None]), I0)
def rot_err(Rd, R):
    E = Rd @ R.T; ang = math.acos(max(-1.0, min(1.0, (np.trace(E) - 1)/2)))
    if ang < 1e-9: return np.zeros(3)
    ax = np.array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]])/(2*math.sin(ang)); return ax*ang
J_SHAPE = tuple(arm.get_jacobians().shape)
_lim = tn(arm.get_dof_limits()).reshape(-1, 2); QLO, QHI = _lim[IA, 0], _lim[IA, 1]
P("arm joint limits (deg):", (np.degrees(_lim[IA])).round(1).tolist())
def jac():
    Jall = tn(arm.get_jacobians())[0]
    li = IH - 1 if J_SHAPE[1] == len(LNK) - 1 else IH
    J = Jall[li]
    if J.shape[1] == len(DOF) + 6: J = J[:, 6:]
    return J[:, IA]
def ik_step(Td, lam=0.03, gain=0.3, dqmax=0.01):
    """one damped-least-squares step: arm joint targets toward the hand pose Td (hand frame)."""
    T = hand_T(); e = np.r_[Td[:3, 3] - T[:3, 3], rot_err(Td[:3, :3], T[:3, :3])]
    J = jac(); dq = J.T @ np.linalg.solve(J @ J.T + lam*lam*np.eye(6), e)
    TGT[IA] = np.clip(TGT[IA] + np.clip(gain*dq, -dqmax, dqmax), QLO + 0.02, QHI - 0.02)   # integrate the joint target (not current q + step: that caps drive torque)
    return e
# ---------------------------------------------------------------- left arm (second FR3), same controller
LA = RA.replace("RightARM", "LeftARM"); armL = sv.create_articulation_view(LA); assert armL.count == 1, "left arm articulation not found"
DOF_L = list(armL.dof_paths[0]); LNK_L = list(armL.link_paths[0])
IA_L = [next(i for i, p in enumerate(DOF_L) if p.endswith("fr3v2_1_joint%d" % k)) for k in range(1, 8)]
IF_L = [next(i for i, p in enumerate(DOF_L) if p.endswith("panda_finger_joint%d" % k)) for k in (1, 2)]
IH_L = next(i for i, p in enumerate(LNK_L) if p.endswith("panda_hand"))
if a.arm_kp > 0:
    _k = armL.get_dof_stiffnesses(); _d = armL.get_dof_dampings(); kpL = tn(_k).reshape(1, -1); kdL = tn(_d).reshape(1, -1)
    kpL[0, IA_L] = a.arm_kp; kdL[0, IA_L] = 2*math.sqrt(a.arm_kp)*3
    _i = torch.tensor([0], dtype=torch.int32, device=_k.device)
    armL.set_dof_stiffnesses(torch.tensor(kpL, dtype=torch.float32, device=_k.device), _i); armL.set_dof_dampings(torch.tensor(kdL, dtype=torch.float32, device=_d.device), _i)
_limL = tn(armL.get_dof_limits()).reshape(-1, 2); QLO_L, QHI_L = _limL[IA_L, 0], _limL[IA_L, 1]; J_SHAPE_L = tuple(armL.get_jacobians().shape)
def hand_T_L():
    tr = tn(armL.get_link_transforms()).reshape(-1, 7)[IH_L]; T = np.eye(4); T[:3, :3] = quat_to_R(tr[3:]); T[:3, 3] = tr[:3]; return T
def qpos_L(): return tn(armL.get_dof_positions()).reshape(-1)
TGT_L = qpos_L().copy(); HOLD_L = [None]
def jac_L():
    Jall = tn(armL.get_jacobians())[0]; li = IH_L - 1 if J_SHAPE_L[1] == len(LNK_L) - 1 else IH_L; J = Jall[li]
    if J.shape[1] == len(DOF_L) + 6: J = J[:, 6:]
    return J[:, IA_L]
def ik_step_L(Td, lam=0.03, gain=0.3, dqmax=0.01):
    T = hand_T_L(); e = np.r_[Td[:3, 3] - T[:3, 3], rot_err(Td[:3, :3], T[:3, :3])]
    J = jac_L(); dq = J.T @ np.linalg.solve(J @ J.T + lam*lam*np.eye(6), e)
    TGT_L[IA_L] = np.clip(TGT_L[IA_L] + np.clip(gain*dq, -dqmax, dqmax), QLO_L + 0.02, QHI_L - 0.02); return e
def push_L(): armL.set_dof_position_targets(tt(TGT_L[None]), I0)
P("left arm: dofs %d, hand at %s" % (len(DOF_L), hand_T_L()[:3, 3].round(3).tolist()))
if a.swap_arms:                                                              # role swap (advisor 2026-12-22): the LEFT FR3 lifts/supports the edge, the RIGHT FR3 pinches, lays and releases.
    # every arm helper looks these names up at call time, so swapping the data swaps the roles; contact views below are built from RA/LA/LF/RF/HAND after this point
    arm, armL = armL, arm; DOF, DOF_L = DOF_L, DOF; LNK, LNK_L = LNK_L, LNK; IA, IA_L = IA_L, IA; IF, IF_L = IF_L, IF; IH, IH_L = IH_L, IH
    TGT, TGT_L = TGT_L, TGT; QLO, QLO_L = QLO_L, QLO; QHI, QHI_L = QHI_L, QHI; J_SHAPE, J_SHAPE_L = J_SHAPE_L, J_SHAPE
    RA, LA = LA, RA; B = RA + "/Geometry/base"; HAND = B + "/panda_hand"; LF, RF = B + "/panda_leftfinger", B + "/panda_rightfinger"
    P("SWAP_ARMS: support/lift arm = %s, pinch arm = %s; support hand at %s" % (RA.split("/")[-1], LA.split("/")[-1], hand_T()[:3, 3].round(3).tolist()))
# ---------------------------------------------------------------- stepping, recording
GRIP = {}
NSTEP = [0]; REC = dict(args=vars(a), events={}, samples=[]); STATE = dict(phase="init")
def frame():
    Pn = sheet_pts()
    VIS.GetPointsAttr().Set(Vt.Vec3fArray.FromNumpy(_skin(Pn).astype(np.float32)))
    world.render(); ims = [np.asarray(c.get_data()) for c in CAMS]
    if all(i.size for i in ims): RAW.append_data(np.hstack([i[:, :, :3] for i in ims]))
STEP_CBS = []
PEN = []; PEN_H = {}
if a.pen_trace:                                                              # finger meshes in their own link frames -> convex hull planes (upper bound of the convexDecomposition collider)
    from scipy.spatial import ConvexHull as _CH
    _xcp = UsdGeom.XformCache(); _LN = [l_.split("/")[-1] for l_ in LNK]
    for _fn in ("panda_leftfinger", "panda_rightfinger"):
        _lp = st.GetPrimAtPath(B + "/" + _fn); _Ml = np.array(_xcp.GetLocalToWorldTransform(_lp), float).T; _pts = []
        for _q in Usd.PrimRange(_lp):
            if _q.IsA(UsdGeom.Mesh):
                _M = np.array(_xcp.GetLocalToWorldTransform(_q), float).T; _Q = np.array(UsdGeom.Mesh(_q).GetPointsAttr().Get(), float)
                _pts.append((np.linalg.inv(_Ml) @ (_M @ np.c_[_Q, np.ones(len(_Q))].T)).T[:, :3])
        PEN_H[_fn] = (_LN.index(_fn), _CH(np.vstack(_pts)).equations)
    P("pen_trace: finger hulls %s" % {k: len(v[1]) for k, v in PEN_H.items()})
def pen_sample():
    Pn = sheet_pts(); X = np.vstack([Pn, Pn[TRI].mean(1)]); LT = tn(arm.get_link_transforms()).reshape(-1, 7); row = [round(NSTEP[0]*DT, 3), STATE.get("phase"), round(float(qpos()[IF].mean())*1000, 2)]
    for _fn, (_k, _E) in PEN_H.items():
        R_ = quat_to_R(LT[_k][3:]); Xl = (X - LT[_k][:3]) @ R_                 # world -> finger frame
        near = np.linalg.norm(Xl - Xl.mean(0)*0, axis=1) < 0.15
        sd = (Xl[near] @ _E[:, :3].T + _E[:, 3]).max(1) if near.any() else np.array([1.0])
        row += [round(float(sd.min())*1000, 2), int((sd < 0).sum()), int((sd < 0.002).sum())]
    PEN.append(row)
TD_LAST = [None]
def step(n=1, Td=None):
    for _ in range(n):
        TD_LAST[0] = Td
        if Td is not None: ik_step(Td)
        if HOLD_L[0] is not None: ik_step_L(HOLD_L[0])
        push(); push_L(); world.step(render=False); NSTEP[0] += 1
        for _cb in STEP_CBS: _cb()                                           # per-physics-step monitors (contact abort); a callback may raise StageEnd
        if PEN_H and NSTEP[0] % max(1, int(round(0.05/DT))) == 0: pen_sample()
        if CAMS and NSTEP[0] % 8 == 0: frame()
        if NSTEP[0] % 24 == 0:
            Pn = sheet_pts(); T = hand_T(); q = qpos()
            if GRIP.get("idx") is not None and len(GRIP["idx"]) and STATE["phase"] in ("lift", "move", "hold"):
                Lr = (np.linalg.inv(T) @ np.c_[Pn[GRIP["idx"]], np.ones(len(GRIP["idx"]))].T).T[:, :3]
                sl = float(np.linalg.norm(Lr - GRIP["L0"], axis=1).max()*1000); GRIP["slip_max"] = max(GRIP.get("slip_max", 0.0), sl)
                GRIP.setdefault("trace", []).append((round(NSTEP[0]*DT, 3), STATE["phase"], ((Lr - GRIP["L0"]).mean(0)*1000).round(2).tolist(), round(sl, 2)))
                if sl > 5.0 and GRIP.get("t_slip") is None: GRIP["t_slip"] = round(NSTEP[0]*DT, 3); GRIP["phase_slip"] = STATE["phase"]
            REC["samples"].append(dict(t=round(NSTEP[0]*DT, 3), phase=STATE["phase"], hand=T[:3, 3].round(4).tolist(), q_f=(q[IF]*1000).round(2).tolist(),
                                       zmin=round(float(Pn[:, 2].min()), 4), zmax=round(float(Pn[:, 2].max()), 4), nan=bool(np.isnan(Pn).any())))
def _Rax(axis, ang):
    axis = np.asarray(axis, float)/np.linalg.norm(axis); K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]]); return np.eye(3) + math.sin(ang)*K + (1 - math.cos(ang))*K @ K
def hand_pose_for_tip(tip, R): T = np.eye(4); T[:3, :3] = R; T[:3, 3] = np.asarray(tip) - R[:, 2]*TIP; return T
def go(T1, speed=a.speed, settle=0.3, phase=None):
    """move the hand along a straight line to T1 (IK every step), then hold for `settle` s; returns final pose error (mm, deg)."""
    if phase: STATE["phase"] = phase
    T0 = hand_T(); d = np.linalg.norm(T1[:3, 3] - T0[:3, 3]); n = max(1, int(math.ceil(d/speed/DT)))
    q0 = Gf.Matrix3d(*T0[:3, :3].T.ravel().tolist()).ExtractRotation().GetQuat()
    q1 = Gf.Matrix3d(*T1[:3, :3].T.ravel().tolist()).ExtractRotation().GetQuat()
    for k in range(1, n + 1):
        if a.ik_test and k % 60 == 0:
            T = hand_T(); P("   ik k=%d pos err %.1f mm rot err %.1f deg q %s" % (k, np.linalg.norm(T[:3, 3] - Td[:3, 3])*1000, np.degrees(np.linalg.norm(rot_err(Td[:3, :3], T[:3, :3]))), (qpos()[IA]*57.3).round(1).tolist()))
        s = k/n; s = s*s*(3 - 2*s); Td = np.eye(4); Td[:3, 3] = (1 - s)*T0[:3, 3] + s*T1[:3, 3]
        Td[:3, :3] = np.array(Gf.Matrix3d().SetRotate(Gf.Slerp(s, q0, q1)), float).T
        step(1, Td)
    step(int(settle/DT), T1)
    T = hand_T(); return float(np.linalg.norm(T[:3, 3] - T1[:3, 3])*1000), float(np.degrees(np.linalg.norm(rot_err(T1[:3, :3], T[:3, :3]))))
def fingers(q_mm, dur):
    q0 = TGT[IF].copy(); n = max(1, int(dur/DT)); Th = hand_T()
    for k in range(1, n + 1):
        TGT[IF] = q0 + (q_mm/1000.0 - q0)*k/n; step(1, Th)
def event(tag, **kw):
    T = hand_T(); q = qpos(); e = dict(t=round(NSTEP[0]*DT, 3), hand=T[:3, 3].round(4).tolist(), q_finger_mm=(q[IF]*1000).round(3).tolist(), **kw)
    REC["events"][tag] = e; P("[%6.2f s] %-12s hand %s fingers %s %s" % (e["t"], tag, e["hand"], e["q_finger_mm"], kw if kw else ""))
# ---------------------------------------------------------------- run
TGT[IF] = 0.040
mugv = sv.create_rigid_body_view("/World/mug")
def mug_p(): return tn(mugv.get_transforms()).reshape(-1, 7)[0, :3]
# ======================================================================== unwrap task (scenario D) — settle / material tests
# mug mesh in the mug body frame, for the original author's top-view exposure metric (sim/deform_wrap_test.py mug_vis)
_xcU = UsdGeom.XformCache()
_gU = st.GetPrimAtPath("/World/mug/geo"); _MgU = np.array(_xcU.GetLocalToWorldTransform(_gU), float).T
_TmU = np.array(_xcU.GetLocalToWorldTransform(st.GetPrimAtPath("/World/mug")), float).T
_QU = np.array(UsdGeom.Mesh(_gU).GetPointsAttr().Get(), float); MUG_LOC = (np.linalg.inv(_TmU) @ (_MgU @ np.c_[_QU, np.ones(len(_QU))].T)).T[:, :3]
SP_GRID = SP_ORIG if SP_ORIG else float(np.median(REST_LEN[REST_LEN < np.percentile(REST_LEN, 60)]))   # exposure radius pinned to the ORIGINAL grid spacing
def mug_T():
    tr = tn(mugv.get_transforms()).reshape(-1, 7)[0]; T = np.eye(4); T[:3, :3] = quat_to_R(tr[3:]); T[:3, 3] = tr[:3]; return T
def mug_vis(V=None):
    """% of the mug seen from straight above (same method as the original author's mug_vis: 5 mm bins, highest mug point per bin,
    covered if any wrap vertex within 0.6 x grid spacing horizontally is above it)."""
    V = sheet_pts() if V is None else V; W = (mug_T() @ np.c_[MUG_LOC, np.ones(len(MUG_LOC))].T).T[:, :3]
    key = np.floor(W[:, :2]/0.005).astype(int); top = {}
    for k_, w_ in zip(map(tuple, key), W):
        if k_ not in top or w_[2] > top[k_][2]: top[k_] = w_
    Q = np.array(list(top.values())); from scipy.spatial import cKDTree as _K
    kd = _K(V[:, :2]); cov = np.zeros(len(Q), bool)
    for qi, q in enumerate(Q):
        nb = kd.query_ball_point(q[:2], 0.6*SP_GRID); cov[qi] = bool(len(nb)) and bool((V[nb, 2] > q[2]).any())
    return 100.0*(1 - cov.mean())
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "crease")); from hold_monitor import pad_state as _pad_state
class FlapGeom:
    """index helpers for one flap on the (refined) G x G grid: edge line (outermost row/col), inward step, fold line, flap vertices."""
    def __init__(self, name, G_, kf_):
        self.name, self.G, self.kf = name, G_, kf_
        self.axis = "row" if name in ("j0", "j35") else "col"
        self.e = (G_ - 1) if name in ("j35", "i35") else 0                 # edge row/col index
        self.inw = -1 if name in ("j35", "i35") else 1                     # step toward the hinge
        self.fold = [self.e + self.inw*k for k in range(7*kf_ - 1, 8*kf_ + 1)]   # rows/cols where the flap bends round the mug side (j35: 54-57 at G 71)
    def idx(self, line, along):
        return line*self.G + along if self.axis == "row" else along*self.G + line
    def edge_ids(self): return np.array([self.idx(self.e, k) for k in range(self.G)])
    def line_ids(self, line): return np.array([self.idx(line, k) for k in range(self.G)])
    def flap_ids(self):
        lines = range(self.e, self.e + self.inw*10*self.kf, self.inw)
        return np.concatenate([self.line_ids(l) for l in lines])
    def split(self, v):                                                    # v -> (line index across the flap, position along the edge)
        r_, c_ = divmod(int(v), self.G); return (r_, c_) if self.axis == "row" else (c_, r_)
def flap_cover(V=None):
    """per-flap share of the covered mug top-view bins (which flap's vertex is the highest one above each covered bin)."""
    V = sheet_pts() if V is None else V; W = (mug_T() @ np.c_[MUG_LOC, np.ones(len(MUG_LOC))].T).T[:, :3]
    key = np.floor(W[:, :2]/0.005).astype(int); top = {}
    for k_, w_ in zip(map(tuple, key), W):
        if k_ not in top or w_[2] > top[k_][2]: top[k_] = w_
    Q = np.array(list(top.values())); from scipy.spatial import cKDTree as _K
    Gc = int(round(math.sqrt(len(V)))); kfc = max(1, a.refine); rr_, cc_ = np.divmod(np.arange(len(V)), Gc)
    lab = np.where(rr_ >= Gc - 10*kfc, 0, np.where(rr_ < 10*kfc, 1, np.where(cc_ < 10*kfc, 2, np.where(cc_ >= Gc - 10*kfc, 3, 4))))
    names = ["j35", "j0", "i0", "i35", "middle"]; cnt = np.zeros(5, int); kd = _K(V[:, :2])
    for q in Q:
        nb = [j for j in kd.query_ball_point(q[:2], 0.6*SP_GRID) if V[j, 2] > q[2]]
        if nb: cnt[lab[nb[int(np.argmax(V[nb, 2]))]]] += 1
    return {names[k]: round(100.0*cnt[k]/len(Q), 1) for k in range(5)}
if a.release_from:
    _f, _tag = a.release_from.rsplit(":", 1); _zz = np.load(_f); _Pi = _zz[_tag].astype(np.float32); _Pset = _zz["settled"]
    _x = sheet.get_simulation_nodal_positions(); _xt = tn(_x).reshape(1, -1, 3).copy(); _xt[0, :len(_Pi)] = _Pi
    sheet.set_simulation_nodal_positions(tt(_xt), torch.tensor([0], dtype=torch.int32, device=DEV))
    _v = tn(sheet.get_simulation_nodal_velocities()).reshape(1, -1, 3)*0; sheet.set_simulation_nodal_velocities(tt(_v), torch.tensor([0], dtype=torch.int32, device=DEV))
    if a.gravity != 1.0: world.get_physics_context().set_gravity(-9.81*a.gravity)
    G_r = int(round(math.sqrt(len(_Pi)))); fl_r = np.arange(0, 10*max(1, a.refine)*G_r)   # same physical flap rows at any refinement
    d0 = float(np.median(np.linalg.norm(_Pi[fl_r] - _Pset[fl_r], axis=1))); RS = []
    for k_ in range(int(a.settle/0.1)):
        step(int(0.1/DT)); Pn_ = sheet_pts(); d_ = float(np.median(np.linalg.norm(Pn_[fl_r] - _Pset[fl_r], axis=1)))
        RS.append(dict(t=round((k_ + 1)*0.1, 1), open_mm=round(d_*1000, 1), back_ratio=round((d0 - d_)/max(d0, 1e-6), 3), exposure=round(mug_vis(Pn_), 1), nan=bool(np.isnan(Pn_).any())))
    P("RELEASE_FROM %s gravity x%.1f: open at start %.1f mm; %s" % (a.release_from, a.gravity, d0*1000, json.dumps([r for r in RS if r["t"] in (0.1, 0.5, 1.0, 2.0, 3.0, 5.0)])))
    json.dump(dict(start_open_mm=d0*1000, series=RS), open(OUTP, "w"), indent=1); LOG.close(); app.close(); sys.exit(0)
TR = []; _Pp = sheet_pts(); _M0 = mug_T(); _t = 0.0
print("[T] settle trace start: exposure %.1f%%" % mug_vis(_Pp), flush=True)
while _t < a.settle - 1e-9:
    step(int(0.25/DT)); _t += 0.25; _Pn = sheet_pts()
    TR.append(dict(t=round(_t, 2), exposure=round(mug_vis(_Pn), 1), vmax_mm_s=round(float(np.linalg.norm(_Pn - _Pp, axis=1).max()/0.25*1000), 2),
                   mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 2), zmax=round(float(_Pn[:, 2].max()), 4), nan=bool(np.isnan(_Pn).any()),
                   stretch_rest=round(edge_ratios(_Pn)[0], 4), stretch_wrap=round(edge_ratios(_Pn)[1], 4)))
    _Pp = _Pn
    if int(_t*4) % 4 == 0: print("[T] t %.2f s exposure %.1f%% vmax %.1f mm/s mug moved %.1f mm zmax %.4f" % (_t, TR[-1]["exposure"], TR[-1]["vmax_mm_s"], TR[-1]["mug_move_mm"], TR[-1]["zmax"]), flush=True)
if a.selfcol_dump:                                # self-collision filter check: dump the settled wrap and stop (no grippers moved)
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_diag.npz", P_start=PTS0, P_end=sheet_pts(), tri=TRI); json.dump(dict(settle=TR, selfcol_filt=a.selfcol_filt), open(OUTP, "w"), indent=1, default=float)
    P("SETTLE_DUMP done"); LOG.close(); app.close(); sys.exit(0)
ROB = None
F_EMPTY = [None]
def go_L(T1, speed=0.05, settle=0.3, Tr=None):
    T0 = hand_T_L(); d = np.linalg.norm(T1[:3, 3] - T0[:3, 3]); n = max(1, int(math.ceil(d/speed/DT)))
    q0 = Gf.Matrix3d(*T0[:3, :3].T.ravel().tolist()).ExtractRotation().GetQuat(); q1 = Gf.Matrix3d(*T1[:3, :3].T.ravel().tolist()).ExtractRotation().GetQuat()
    for k in range(1, n + 1):
        s_ = k/n; s_ = s_*s_*(3 - 2*s_); Td = np.eye(4); Td[:3, 3] = (1 - s_)*T0[:3, 3] + s_*T1[:3, 3]; Td[:3, :3] = np.array(Gf.Matrix3d().SetRotate(Gf.Slerp(s_, q0, q1)), float).T
        HOLD_L[0] = Td; step(1, Tr)
    HOLD_L[0] = T1; step(int(settle/DT), Tr)
    T = hand_T_L(); return float(np.linalg.norm(T[:3, 3] - T1[:3, 3])*1000), float(np.degrees(np.linalg.norm(rot_err(T1[:3, :3], T[:3, :3]))))
def fingers_L(q_mm, dur, Tr=None):
    q0 = TGT_L[IF_L].copy(); n = max(1, int(dur/DT))
    for k in range(1, n + 1): TGT_L[IF_L] = q0 + (q_mm/1000.0 - q0)*k/n; step(1, Tr)
if a.ik_screen:
    cands = json.load(open(a.ik_screen)); OUTS = []
    T_home = hand_T(); T_homeL = hand_T_L(); Q_HOME = TGT.copy(); Q_HOME_L = TGT_L.copy()
    for ci, cd in enumerate(cands):
        for sgn in (1, -1):
            d_ap = np.array(cd["approach"], float); d_ap /= np.linalg.norm(d_ap); c_cl = sgn*np.array(cd["closing"], float); c_cl -= d_ap*(c_cl @ d_ap); c_cl /= np.linalg.norm(c_cl)
            Rg = np.c_[np.cross(c_cl, d_ap), c_cl, d_ap]; tipc = np.array(cd["tip"], float)
            qo = float(cd.get("q_open_mm", 40.0))
            seeds = [None] + [float(v) for v in a.q7_seeds.split(",") if v.strip()]
            for sd in seeds:
                if a.screen_arm == "R":
                    TGT[:] = Q_HOME; step(int(1.5/DT), None)                  # joint-space reset: a stuck IK branch must not carry over to the next entry (dj35 screen: 1200 mm errors)
                    if sd is not None: TGT[IA[6]] = sd; step(int(1.0/DT), None)
                    fingers(qo, 0.3); T_pre = hand_pose_for_tip(tipc - d_ap*0.12, Rg); e1 = go(T_pre, speed=0.3, settle=0.4, phase="screen")
                    T_g = hand_pose_for_tip(tipc, Rg); e2 = go(T_g, speed=0.1, settle=0.3, phase="screen") if e1[0] < 10 and e1[1] < 5 else (None, None)
                    q7 = float(np.degrees(qpos()[IA[6]]))
                else:
                    HOLD_L[0] = None; TGT_L[:] = Q_HOME_L; step(int(1.5/DT), None)            # joint-space reset (left)
                    if sd is not None: TGT_L[IA_L[6]] = sd; step(int(1.0/DT), None)
                    HOLD_L[0] = hand_T_L()
                    fingers_L(qo, 0.3); T_pre = hand_pose_for_tip(tipc - d_ap*0.12, Rg); e1 = go_L(T_pre, speed=0.3, settle=0.4)
                    T_g = hand_pose_for_tip(tipc, Rg); e2 = go_L(T_g, speed=0.1, settle=0.3) if e1[0] < 10 and e1[1] < 5 else (None, None)
                    q7 = float(np.degrees(qpos_L()[IA_L[6]]))
                if e2[0] is not None and e2[0] < 5 and e2[1] < 3: break
                if sd is not None or len(seeds) > 1: P("screen %d sign %+d seed %s failed (pre %.1f mm, q7 %.0f)" % (ci, sgn, sd, e1[0], q7))
            OUTS.append(dict(seed=sd, i=ci, idx=cd.get("idx"), v=cd.get("v"), straddle=cd.get("straddle"), q_open_mm=cd.get("q_open_mm"), sign=sgn, edge=cd["edge"], tip=cd["tip"], approach=cd["approach"], closing=(sgn*np.array(cd["closing"])).round(3).tolist(), pre_err=[round(e1[0], 1), round(e1[1], 1)],
                             grasp_err=None if e2[0] is None else [round(e2[0], 1), round(e2[1], 1)], q7_deg=round(q7, 1)))
            P("screen %d sign %+d: pre err %.1f mm %.1f deg; grasp err %s; q7 %.0f" % (ci, sgn, e1[0], e1[1], OUTS[-1]["grasp_err"], q7))
            if a.screen_arm == "R":
                go(hand_pose_for_tip(hand_T()[:3, 3] + hand_T()[:3, 2]*TIP - d_ap*0.15, hand_T()[:3, :3]), speed=0.2, settle=0.2, phase="screen"); go(T_home, speed=0.3, settle=0.3, phase="screen")
            else:
                go_L(hand_pose_for_tip(hand_T_L()[:3, 3] + hand_T_L()[:3, 2]*TIP - d_ap*0.15, hand_T_L()[:3, :3]), speed=0.2, settle=0.2); go_L(T_homeL, speed=0.3, settle=0.3)
    json.dump(OUTS, open(os.path.splitext(OUTP)[0] + "_screen.json", "w"), indent=1)
    ok = [o for o in OUTS if o["grasp_err"] and o["grasp_err"][0] < 5 and o["grasp_err"][1] < 3]
    P("IK_SCREEN reachable %d / %d" % (len(ok), len(OUTS))); LOG.close(); app.close(); sys.exit(0)
if a.dual:
    D = dict(events={}); GD = int(round(math.sqrt(len(_Pp)))); RCD = np.array([divmod(i, GD) for i in range(len(_Pp))]); M0d = mug_T()
    def gframe(gp_):
        d_ = np.array(gp_["approach"], float); d_ /= np.linalg.norm(d_); c_ = np.array(gp_["closing"], float); c_ -= d_*(c_ @ d_); c_ /= np.linalg.norm(c_)
        return np.c_[np.cross(c_, d_), c_, d_], np.array(gp_["tip"], float)
    RgR, tipR = gframe(json.loads(a.gpR)); RgL, tipL = gframe(json.loads(a.gpL))
    u = np.array([1.0, 0, 0]) if a.dual_flap == "j0" else np.array([-1.0, 0, 0]); zh = np.array([0, 0, 1.0])
    wall = float(BOX_MAX[0]) if a.dual_flap == "j0" else float(BOX_MIN[0])
    def pinch(Th, q, fidx):
        Pn = sheet_pts(); Lh = (np.linalg.inv(Th) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]; face = q[fidx[0]] - QOFF
        return int(((np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= max(face, 0.0) + 0.002) & (Lh[:, 2] >= TIP - 0.08) & (Lh[:, 2] <= TIP)).sum())
    def dsnap(tag, **kw):
        Pn = sheet_pts(); qR = qpos(); qL = qpos_L()
        e = dict(t=round(NSTEP[0]*DT, 2), exposure=round(mug_vis(Pn), 1), pinR=pinch(hand_T(), qR, IF), pinL=pinch(hand_T_L(), qL, IF_L),
                 gapR=round(float((qR[IF[0]] + qR[IF[1]] - 2*QOFF)*1000), 2), gapL=round(float((qL[IF_L[0]] + qL[IF_L[1]] - 2*QOFF)*1000), 2),
                 mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - M0d[:3, 3])*1000), 1), **kw)
        try: e["contact_max_N"] = CFd["max"].round(3).tolist()
        except Exception: pass
        D["events"][tag] = e; SNAPS[tag] = Pn.copy(); P("[%6.2f s] %-12s %s" % (NSTEP[0]*DT, tag, e)); return e
    SNAPS = {"settled": _Pp.copy()}
    # contact sensors fingers/hands (both arms) vs mug
    try:
        _bodies = [p_ for p_ in [LF, RF, HAND] if p_]
        CVd = sv.create_rigid_contact_view(_bodies, [["/World/mug"]]*len(_bodies), 0); CFd = dict(max=np.zeros(len(_bodies)))
    except Exception as ex_: CVd = None; CFd = dict(max=np.zeros(1)); P("dual: no contact view (%s)" % ex_)
    TR_ = hand_T(); TL_ = hand_T_L()
    def mvR(T, sp=0.05, st=0.2): HOLD_L[0] = HOLD_L[0] if HOLD_L[0] is not None else TL_; return go(T, speed=sp, settle=st, phase="dual")
    def mvL(T, sp=0.05, st=0.2): return go_L(T, speed=sp, settle=st, Tr=CUR["R"])
    CUR = dict(R=hand_T(), L=hand_T_L()); HOLD_L[0] = CUR["L"]
    def setR(T, sp=0.05, st=0.2): e = mvR(T, sp, st); CUR["R"] = T; return e
    def setL(T, sp=0.05, st=0.2): HOLD_L[0] = CUR["L"]; e = go_L(T, speed=sp, settle=st, Tr=CUR["R"]); CUR["L"] = T; return e
    # approach: open, pre-pose 120 mm back along the approach, insert to the sweep-validated tip
    fingers(a.g_qopen, 0.3); fingers_L(a.g_qopen, 0.3, Tr=CUR["R"])
    eR = setR(hand_pose_for_tip(tipR - RgR[:, 2]*0.12, RgR), 0.3, 0.3); eL = setL(hand_pose_for_tip(tipL - RgL[:, 2]*0.12, RgL), 0.3, 0.3)
    dsnap("pre", ikR=eR, ikL=eL)
    eR = setR(hand_pose_for_tip(tipR, RgR), 0.03, 0.3); eL = setL(hand_pose_for_tip(tipL, RgL), 0.03, 0.3)
    dsnap("pressed", ikR=eR, ikL=eL)
    if max(eR[0], eL[0]) > 5 or max(eR[1], eL[1]) > 3: P("DUAL ABORT: IK error R %s L %s" % (eR, eL)); json.dump(D, open(OUTP, "w"), indent=1, default=float); LOG.close(); app.close(); sys.exit(0)
    def close_both():
        n = int(1.0/DT); q0R = TGT[IF].copy(); q0L = TGT_L[IF_L].copy()
        for k in range(1, n + 1): TGT[IF] = q0R*(1 - k/n); TGT_L[IF_L] = q0L*(1 - k/n); step(1, CUR["R"])
        step(int(0.4/DT), CUR["R"])
    def open_arm(side, q_mm=None):
        q_mm = a.g_qopen if q_mm is None else q_mm
        if side == "R": fingers(q_mm, 0.4)
        else: fingers_L(q_mm, 0.4, Tr=CUR["R"])
    def regrasp(side, tag):
        Rg_ = RgR if side == "R" else RgL; setp = setR if side == "R" else setL
        open_arm(side); T0 = CUR[side].copy(); Tb = T0.copy(); Tb[:3, 3] -= Rg_[:, 2]*0.015; setp(Tb, 0.02, 0.2); setp(T0, 0.01, 0.3)
        if side == "R": fingers(0.0, 1.0)
        else: fingers_L(0.0, 1.0, Tr=CUR["R"])
        step(int(0.4/DT), CUR["R"]); e = dsnap(tag); return e["pin" + side] > 0
    close_both(); e = dsnap("closed")
    for side in ("R", "L"):
        k_ = 0
        while e["pin" + side] == 0 and k_ < 3: k_ += 1; regrasp(side, "retry%s%d" % (side, k_)); e = D["events"]["retry%s%d" % (side, k_)]
    if e["pinR"] == 0 or e["pinL"] == 0: P("DUAL ABORT: empty close (R %d, L %d)" % (e["pinR"], e["pinL"])); json.dump(D, open(OUTP, "w"), indent=1, default=float); np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", **SNAPS); LOG.close(); app.close(); sys.exit(0)
    # peel: alternate 5 mm steps of each hand along up + 0.7*u; re-grasp a hand whose pinch is weak (<=1), the flap is still supported by the bundle here
    pdir = zh + 0.7*u; pdir /= np.linalg.norm(pdir); nreg = dict(R=0, L=0); peeled = 0.0; stop = None
    while peeled < a.peel_total - 1e-6 and stop is None:
        peeled += 0.005
        for side in ("R", "L"):
            T = CUR[side].copy(); T[:3, 3] += pdir*0.005; (setR if side == "R" else setL)(T, 0.01, 0.1)
        e = dsnap("p%03d" % round(peeled*1000), peeled_mm=round(peeled*1000))
        for side in ("R", "L"):
            if e["pin" + side] <= 1:
                if nreg[side] >= a.max_regrasp: stop = "max_regrasp_" + side; break
                nreg[side] += 1
                if not regrasp(side, "r%s%02d" % (side, nreg[side])): stop = "regrasp_empty_" + side; break
    D["peel"] = dict(peeled_mm=round(peeled*1000), regrasps=nreg, stop=stop); P("DUAL_PEEL %s" % json.dumps(D["peel"]))
    # hinge arc: hinge height = highest wall-hugging vertex of the flap band under each hand; both hands keep their own along-hinge coordinate
    Pn = sheet_pts(); lost = None
    def hinge_for(tipw):
        v_e = int(np.argmin(np.linalg.norm(Pn - tipw, axis=1))); band = np.abs(RCD[:, 1] - RCD[v_e, 1]) <= 2
        hug = band & (np.abs(Pn[:, 0] - wall) < 0.012) & (Pn[:, 2] < BOX_TOP)
        if not hug.any(): hug = band & (np.abs(Pn[:, 0] - wall) < 0.03)
        return Pn[np.where(hug)[0][np.argmax(Pn[hug, 2])]].copy()
    tips = {s_: CUR[s_][:3, 3] + CUR[s_][:3, 2]*TIP for s_ in ("R", "L")}; HS = {s_: hinge_for(tips[s_]) for s_ in ("R", "L")}
    Hx = 0.5*(HS["R"][0] + HS["L"][0]); Hz = 0.5*(HS["R"][2] + HS["L"][2]); ARC = {}
    for s_ in ("R", "L"):
        rel = tips[s_] - np.array([Hx, tips[s_][1], Hz]); R0 = math.hypot(rel @ u, rel[2]); phi0 = math.degrees(math.atan2(rel[2], -(rel @ u)))
        ARC[s_] = dict(R=min(R0, 0.92*float(np.linalg.norm(tips[s_][[0, 2]] - np.array([Hx, Hz])) + 0.0)), phi0=phi0)
    P("DUAL_ARC hinge x %.3f z %.3f; %s" % (Hx, Hz, json.dumps({k: dict(R_mm=round(v["R"]*1000, 1), phi0=round(v["phi0"], 1)) for k, v in ARC.items()})))
    phi_end = a.arc_deg if a.arc_deg > 0 else 88.0; n_arc = max(1, int(math.ceil(abs(phi_end - min(v["phi0"] for v in ARC.values()))/math.degrees(0.005/min(v["R"] for v in ARC.values())))))
    for ka in range(1, n_arc + 1):
        for s_ in ("R", "L"):
            ph = math.radians(ARC[s_]["phi0"] + (phi_end - ARC[s_]["phi0"])*ka/n_arc)
            tp = np.array([Hx, tips[s_][1], Hz]) + ARC[s_]["R"]*(math.cos(ph)*(-u) + math.sin(ph)*zh)
            (setR if s_ == "R" else setL)(hand_pose_for_tip(tp, CUR[s_][:3, :3]), 0.01, 0.05)
        e = dsnap("arc_%02d" % ka, flap_deg=round(math.degrees(ph), 1))
        if e["pinR"] == 0 and e["pinL"] == 0: lost = ka; P("DUAL_ARC: both hands lost the flap at step %d" % ka); break
    D["arc"] = dict(steps=n_arc, done=ka, lost_both_at=lost, end_pin=[e["pinR"], e["pinL"]])
    # simultaneous release; springback sampled every 0.05 s from the opening, re-based to the actual loss of grip (both hands empty)
    fl = np.arange(0, 10*GD) if a.dual_flap == "j0" else np.arange((GD - 10)*GD, GD*GD)
    Prel = sheet_pts(); d_rel = float(np.median(np.linalg.norm(Prel[fl] - _Pp[fl], axis=1))); held = e["pinR"] > 0 or e["pinL"] > 0
    SB = []; t_open = NSTEP[0]*DT; q0R = TGT[IF].copy(); q0L = TGT_L[IF_L].copy(); TRr = CUR["R"].copy(); TLr = CUR["L"].copy()
    for kk in range(int(max(a.post, 3.5)/0.05)):
        ts = kk*0.05
        if ts <= 0.5: TGT[IF] = q0R + (0.040 - q0R)*min(1.0, ts/0.5); TGT_L[IF_L] = q0L + (0.040 - q0L)*min(1.0, ts/0.5)
        elif ts <= 1.5: TRr = TRr.copy(); TRr[:3, 3] -= RgR[:, 2]*0.004; TLr = TLr.copy(); TLr[:3, 3] -= RgL[:, 2]*0.004; HOLD_L[0] = TLr
        step(int(0.05/DT), TRr); Pn = sheet_pts(); d_now = float(np.median(np.linalg.norm(Pn[fl] - _Pp[fl], axis=1)))
        pR = pinch(hand_T(), qpos(), IF) if ts <= 0.5 else 0; pL = pinch(hand_T_L(), qpos_L(), IF_L) if ts <= 0.5 else 0
        SB.append(dict(t=round(NSTEP[0]*DT - t_open, 3), pinR=pR, pinL=pL, open_mm=round(d_now*1000, 1), back_ratio=round((d_rel - d_now)/max(d_rel, 1e-6), 3), exposure=round(mug_vis(Pn), 1)))
    t_loss = next((r_["t"] for r_ in SB if r_["pinR"] == 0 and r_["pinL"] == 0), SB[0]["t"])
    for r_ in SB: r_["t_from_loss"] = round(r_["t"] - t_loss, 3)
    def at(ts_): c_ = [r_ for r_ in SB if r_["t_from_loss"] >= ts_ - 1e-6]; return c_[0] if c_ else SB[-1]
    D3 = dict(valid=bool(held), held_at_release=held, open_at_release_mm=round(d_rel*1000, 1), t_loss_after_open_s=t_loss, at={str(x): at(x) for x in (0.1, 0.5, 1.0, 3.0)},
              peak_back_ratio=max(r_["back_ratio"] for r_ in SB if r_["t_from_loss"] >= 0))
    dsnap("post"); D["springback_series"] = SB; D["D3"] = D3; P("D3 %s" % json.dumps(D3))
    json.dump(D, open(OUTP, "w"), indent=1, default=float); np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS)
    P("DUAL_RESULT %s" % json.dumps(dict(peel=D["peel"], arc=D["arc"], D3_valid=D3["valid"], open_at_release_mm=D3["open_at_release_mm"], open_3s_mm=D3["at"]["3.0"]["open_mm"], exposure_post=D["events"]["post"]["exposure"], mug_move_mm=D["events"]["post"]["mug_move_mm"])))
    LOG.close(); app.close(); sys.exit(0)
if a.gate > 0:
    def R_to_q(R):
        w = math.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2]))/2; x = math.sqrt(max(0.0, 1 + R[0, 0] - R[1, 1] - R[2, 2]))/2
        y = math.sqrt(max(0.0, 1 - R[0, 0] + R[1, 1] - R[2, 2]))/2; z = math.sqrt(max(0.0, 1 - R[0, 0] - R[1, 1] + R[2, 2]))/2
        x = math.copysign(x, R[2, 1] - R[1, 2]); y = math.copysign(y, R[0, 2] - R[2, 0]); z = math.copysign(z, R[1, 0] - R[0, 1]); return [x, y, z, w]
    _gn = ["/World/gateA", "/World/gateB"] + (["/World/gateC", "/World/gateD"] if a.gate_both else [])
    gv = sv.create_rigid_body_view(_gn); GI = torch.arange(len(_gn), dtype=torch.int32, device=DEV); POSE = {}
    def set_gate(cA, cB, R, pair=0):
        POSE[pair] = [[*cA, *R_to_q(R)], [*cB, *R_to_q(R)]]
        rows_ = POSE.get(0, [[0, 0, 3.0, 0, 0, 0, 1]]*2) + (POSE.get(1, [[0, 0, 3.2, 0, 0, 0, 1], [0, 0, 3.3, 0, 0, 0, 1]]) if a.gate_both else [])
        d = torch.tensor(rows_, dtype=torch.float32, device=DEV); (lambda: gv.set_kinematic_targets(d, GI))() if False else None
        try: gv.set_kinematic_targets(d.reshape(-1, 7), GI)
        except Exception: gv.set_transforms(d, GI)
    Pn = sheet_pts(); Gg = int(round(math.sqrt(len(Pn)))); kf = max(1, a.refine); c0, c1 = 11*kf, 25*kf               # mid-span columns, clear of the corner gussets
    rows = lambda r0, r1: Pn[[r*Gg + c for r in range(r0, r1) for c in range(c0, c1 + 1)]]
    E0 = rows(0, kf + 1).mean(0); inner = rows(3*kf, 4*kf + 1).mean(0)
    ty = Pn[c1] - Pn[c0]; ty /= np.linalg.norm(ty); tx = inner - E0; tx -= ty*(tx @ ty); tx /= np.linalg.norm(tx); n = np.cross(tx, ty); n = n if n[2] > 0 else -n; tx = np.cross(ty, n)
    Rg_ = np.c_[tx, ty, n]; cen = E0 + tx*0.008 + ty*0.0
    # hinge (as in the arc): highest vertex hugging the +x wall in the mid band
    band = np.array([(i % Gg) >= c0 and (i % Gg) <= c1 for i in range(len(Pn))]); hug = band & (np.abs(Pn[:, 0] - BOX_MAX[0]) < 0.012) & (Pn[:, 2] < BOX_TOP)
    H = Pn[np.where(hug)[0][np.argmax(Pn[hug, 2])]].copy(); u = np.array([1.0, 0, 0]); zh = np.array([0, 0, 1.0]); yax = np.cross(-u, zh)
    rel = cen - H; phi0 = math.degrees(math.atan2(rel[2], -(rel @ u))); Rr = float(math.hypot(rel @ u, rel[2]))
    def colang(Pq):
        out = []
        for c in range(c0, c1 + 1, 2*kf):
            q_ = Pq[[r*Gg + c for r in range(0, 3*kf)]].mean(0); out.append(round(math.degrees(math.atan2(q_[2] - H[2], -(q_[0] - H[0]))), 1))
        return out
    GT = dict(hinge=H.round(4).tolist(), phi0=round(phi0, 1), R_mm=round(Rr*1000, 1), cols=[c0, c1], ang_settled=colang(Pn))
    if a.gate_both:
        rr = lambda r0, r1: Pn[[(Gg - 1 - r)*Gg + c for r in range(r0, r1) for c in range(c0, c1 + 1)]]
        E1 = rr(0, kf + 1).mean(0); inner1 = rr(3*kf, 4*kf + 1).mean(0); ty1 = Pn[(Gg - 1)*Gg + c1] - Pn[(Gg - 1)*Gg + c0]; ty1 /= np.linalg.norm(ty1)
        tx1 = inner1 - E1; tx1 -= ty1*(tx1 @ ty1); tx1 /= np.linalg.norm(tx1); n1 = np.cross(tx1, ty1); n1 = n1 if n1[2] > 0 else -n1; tx1 = np.cross(ty1, n1)
        Rg1 = np.c_[tx1, ty1, n1]; cen1 = E1 + tx1*0.008
        hug1 = band & (np.abs(Pn[:, 0] - BOX_MIN[0]) < 0.012) & (Pn[:, 2] < BOX_TOP); H1 = Pn[np.where(hug1)[0][np.argmax(Pn[hug1, 2])]].copy()
        u1 = np.array([-1.0, 0, 0]); yax1 = np.cross(-u1, zh); rel1 = cen1 - H1; phi1 = math.degrees(math.atan2(rel1[2], -(rel1 @ u1)))
        GT["j35"] = dict(hinge=H1.round(4).tolist(), phi0=round(phi1, 1))
    def place(phi_deg, gap):
        rot = _Rax(yax, math.radians(phi_deg - phi0)); c = H + rot @ (cen - H); R_ = rot @ Rg_; nn = R_[:, 2]
        set_gate(c + nn*(gap/2 + 0.0025), c - nn*(gap/2 + 0.0025), R_, 0)
        if a.gate_both:
            ph1 = phi1 + (phi_deg - phi0)*(a.gate - phi1)/max(a.gate - phi0, 1e-6)
            rot1 = _Rax(yax1, math.radians(ph1 - phi1)); c1_ = H1 + rot1 @ (cen1 - H1); R1 = rot1 @ Rg1; n1_ = R1[:, 2]
            set_gate(c1_ + n1_*(gap/2 + 0.0025), c1_ - n1_*(gap/2 + 0.0025), R1, 1)
    for k in range(int(0.5/DT)):                                   # close from 30 mm to the clamp gap over 0.5 s
        place(phi0, 0.03 + (a.gate_gap - 0.03)*(k + 1)/int(0.5/DT)); step(1)
    step(int(0.3/DT)); GT["ang_closed"] = colang(sheet_pts())
    n_ = int(3.0/DT)
    for k in range(n_):
        place(phi0 + (a.gate - phi0)*(k + 1)/n_, a.gate_gap); step(1)
    step(int(0.3/DT)); Prel = sheet_pts(); GT["ang_at_release"] = colang(Prel); GT["exposure_held"] = round(mug_vis(Prel), 1)
    for k in range(int(0.3/DT)): place(a.gate, a.gate_gap + (0.04 - a.gate_gap)*(k + 1)/int(0.3/DT)); step(1)
    set_gate([0, 0, 3.0], [0, 0, 3.1], np.eye(3), 0)
    if a.gate_both: set_gate([0, 0, 3.2], [0, 0, 3.3], np.eye(3), 1)
    SB = []
    fl_g = np.arange(0, 10*kf*Gg); d_rel = float(np.median(np.linalg.norm(Prel[fl_g] - _Pp[fl_g], axis=1)))
    for k in range(6):
        step(int(0.5/DT)); Pq = sheet_pts(); d_ = float(np.median(np.linalg.norm(Pq[fl_g] - _Pp[fl_g], axis=1)))
        SB.append(dict(t=(k + 1)*0.5, back_ratio=round((d_rel - d_)/max(d_rel, 1e-6), 3), ang=colang(Pq), exposure=round(mug_vis(Pq), 1), mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1), nan=bool(np.isnan(Pq).any())))
    GT["open_at_release_mm"] = round(d_rel*1000, 1); GT["after"] = SB
    P("GATE %s" % json.dumps(GT)); json.dump(GT, open(OUTP, "w"), indent=1); LOG.close(); app.close(); sys.exit(0)
if a.ridge3:
    RES3 = dict(steps=[], events={}); EMPTY_GAP = 1.8; FBODY = 0.028; MARG = 0.004; HAND_W = 0.012
    nr = 10*max(1, a.refine); FL = np.arange((G - nr)*G, G*G)                    # flap j35 = the last nr rows (same physical range for any refinement)
    wall_in = float(BOX_MIN[0]) + 0.003; outd = np.array([-1.0, 0, 0])
    Rdown = np.c_[np.cross([1.0, 0, 0], [0, 0, -1.0]), [1.0, 0, 0], [0, 0, -1.0]]
    face_open = a.r2_open/1000.0 - QOFF
    def early(tag, why):
        RES3["stopped"] = dict(at=tag, reason=why, t=round(NSTEP[0]*DT, 2)); P("RIDGE3_STOP", json.dumps(RES3["stopped"]))
        json.dump(RES3, open(os.path.splitext(OUTP)[0] + "_ridge3.json", "w"), default=float, indent=1); LOG.close(); app.close(); sys.exit(0)
    def ev3(tag, **kw):
        Pn = sheet_pts(); Th = hand_T(); q = qpos(); Lh = (np.linalg.inv(Th) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]; face = q[IF[0]] - QOFF
        btw = (np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= face + 0.0065) & (Lh[:, 2] >= TIP - 0.08) & (Lh[:, 2] <= TIP + 0.003)
        try: ff = tn(arm.get_dof_projected_joint_forces()).reshape(-1)[IF].round(3).tolist()
        except Exception: ff = None
        RES3["events"][tag] = dict(t=round(NSTEP[0]*DT, 2), exposure=round(mug_vis(Pn), 1), between=int(btw.sum()), pad_gap_mm=round(float((q[IF[0]] + q[IF[1]] - 2*QOFF)*1000), 2), f_R=ff,
                                   handR=Th[:3, 3].round(4).tolist(), handL=hand_T_L()[:3, 3].round(4).tolist(), mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1), **kw)
        P("[%6.2f s] %-14s %s" % (NSTEP[0]*DT, tag, RES3["events"][tag])); return Pn, Lh, btw
    def find_crest(Pn, pLx, yL):
        """local crest of flap j35 in the band y in yL + [r3_dy, r3_dy + 0.08]; prominence and two-sided finger clearance checked; returns (best, log)"""
        F = Pn[FL]; yR0 = yL + a.r3_dy; band = (F[:, 1] > yR0) & (F[:, 1] < yR0 + 0.08); log = dict(window=dict(x=[round(wall_in, 4), round(pLx, 4)], y=[round(yR0, 3), round(yR0 + 0.08, 3)]), n_band=int(band.sum()), cands=[])
        if band.sum() < 5: log["reason"] = "no flap vertices in the band"; return None, log
        B = F[band]; xs = np.arange(wall_in, pLx, 0.004); prof = []
        for x0 in xs:
            m = np.abs(B[:, 0] - x0) < 0.004
            prof.append(float(B[m, 2].max()) if m.any() else np.nan)
        prof = np.array(prof)
        for k in range(2, len(xs) - 2):
            if np.isnan(prof[k]) or prof[k] < np.nanmax(prof[max(0, k - 2):k + 3]): continue
            lo_l = np.nanmin(prof[max(0, k - 6):k]) if k > 0 else np.nan; lo_r = np.nanmin(prof[k + 1:k + 7]) if k + 1 < len(prof) else np.nan
            prom = float(min(prof[k] - lo_l, prof[k] - lo_r)) if not (np.isnan(lo_l) or np.isnan(lo_r)) else 0.0
            cx = float(xs[k]); need_lo = cx - face_open - FBODY - MARG; need_hi = cx + face_open + FBODY + MARG
            c = dict(x=round(cx, 4), z=round(prof[k], 4), prominence_mm=round(prom*1000, 1), outer_finger_x=round(need_lo, 4), inner_finger_x=round(need_hi, 4))
            if prom < a.r3_prom: c["reject"] = "prominence %.1f < %.1f mm" % (prom*1000, a.r3_prom*1000)
            elif need_lo < wall_in: c["reject"] = "outer finger body hits the wall (%.4f < %.4f)" % (need_lo, wall_in)
            elif abs((yR0 + 0.04) - yL) < 0.06 and need_hi > pLx - HAND_W: c["reject"] = "inner finger body reaches the left hand (%.4f > %.4f, |dy| < 60 mm)" % (need_hi, pLx - HAND_W)
            else: c["ok"] = True
            log["cands"].append(c)
        ok = [c for c in log["cands"] if c.get("ok")]
        if not ok: log["reason"] = "no candidate passed (%d local crests)" % len(log["cands"]); return None, log
        best = max(ok, key=lambda c: c["prominence_mm"]); best["y"] = round(yR0 + 0.04, 4); return best, log
    # right hand waits safely above the carton (+y side)
    TGT[IF] = a.r2_open/1000.0; fingers(a.r2_open, 0.5)
    T_wait = hand_pose_for_tip(np.array([0.30, 0.10, BOX_TOP + 0.20]), Rdown); eW = go(T_wait, speed=0.2, settle=0.3, phase="wait")
    # left presses near the free edge and drags in small steps
    Pg = _Pp.reshape(G, G, 3); ecen = Pg[-1][G//2 - 4*a.refine:G//2 + 4*a.refine].mean(0)
    from scipy.spatial import cKDTree as _K4
    def surf_z(pt, P_):
        kd = _K4(P_[:, :2]); nb = kd.query_ball_point(pt[:2], 0.010); return float(P_[nb, 2].max()) if nb else float(pt[2])
    pL = np.array([ecen[0] + outd[0]*0.02, a.r2_yL, 0.0]); pL[2] = surf_z(pL, _Pp) - a.drag_press
    TGT_L[IF_L] = 0.0062; fingers_L(6.2, 0.6, Tr=T_wait)
    go_L(hand_pose_for_tip(pL + np.array([0, 0, 0.10]), Rdown), speed=0.2, settle=0.3, Tr=T_wait); eLp = go_L(hand_pose_for_tip(pL, Rdown), speed=0.02, settle=0.3, Tr=T_wait)
    ev3("L_pressed", ik_L=eLp)
    best = None; cum_prev = 0.0
    for st_mm in [float(x) for x in a.r3_steps.split(",")]:
        pLs = pL + outd*st_mm/1000.0; eL = go_L(hand_pose_for_tip(pLs, Rdown), speed=0.01, settle=0.4, Tr=T_wait)
        Pn = sheet_pts(); pLx = float(hand_T_L()[0, 3] + 0.0)   # hand origin x == fingertip x for a vertical hand
        cand, log = find_crest(Pn, pLx - 0.012, a.r2_yL); log.update(drag_mm=st_mm, left_tip_x=round(pLx, 4), ik_L=eL, exposure=round(mug_vis(Pn), 1)); RES3["steps"].append(log)
        P("drag %.0f mm: left tip x %.4f, band %s, %d crests, best %s, reason %s" % (st_mm, pLx, log["window"], len(log["cands"]), cand, log.get("reason")))
        if cand: best = cand; break
    if best is None: early("search", "no feasible ridge after drags %s mm (see steps)" % a.r3_steps)
    # re-measure just before the descent
    Pn = sheet_pts(); c2, log2 = find_crest(Pn, float(hand_T_L()[0, 3]) - 0.012, a.r2_yL); RES3["remeasure"] = log2
    if c2 is None: early("remeasure", "ridge disappeared before the descent: %s" % log2.get("reason"))
    tipR = np.array([c2["x"], c2["y"], c2["z"] - a.r2_depth])
    eR1 = go(hand_pose_for_tip(tipR + np.array([0, 0, 0.10]), Rdown), speed=0.2, settle=0.3, phase="approach"); eR2 = go(hand_pose_for_tip(tipR, Rdown), speed=0.02, settle=0.4, phase="press")
    T_g = hand_pose_for_tip(tipR, Rdown); _, _, _ = ev3("R_at_ridge", crest=c2, ik=[eR1, eR2])
    fR = RES3["events"]["R_at_ridge"]["f_R"]
    if eR2[0] > 5 or eR2[1] > 3: early("R_at_ridge", "IK error %s" % (eR2,))
    if fR and max(abs(f) for f in fR) > 1.0: early("R_at_ridge", "finger force %.2f N before closing (wall / obstacle contact)" % max(abs(f) for f in fR))
    fingers(a.g_close, 1.2); step(int(0.4/DT), T_g); Pc, Lc, btw_c = ev3("R_closed")
    gap = RES3["events"]["R_closed"]["pad_gap_mm"]
    if gap < EMPTY_GAP + 4.0: early("R_closed", "pad gap %.2f mm vs empty %.1f mm: nothing held" % (gap, EMPTY_GAP))
    idx = np.where(btw_c)[0]; L0 = Lc[idx]
    # left unloads gradually while right lifts a little; verify the hold every sub-step
    for k in range(1, 4):
        TL = hand_T_L().copy(); TL[2, 3] += 0.002; go_L(TL, speed=0.01, settle=0.1, Tr=T_g)
        T_g2 = T_g.copy(); T_g2[2, 3] += 0.0027*k; go(T_g2, speed=0.01, settle=0.2, phase="trylift")
        Pn, Lh, btw = ev3("unload_%d" % k)
        slip = float(np.linalg.norm(Lh[idx] - L0, axis=1).mean()*1000) if len(idx) else float("nan"); RES3["events"]["unload_%d" % k]["slip_mm"] = round(slip, 2)
        if RES3["events"]["unload_%d" % k]["pad_gap_mm"] < EMPTY_GAP + 4.0 or slip > 8.0: early("unload_%d" % k, "hold lost: gap %.2f mm, slip %.1f mm" % (RES3["events"]["unload_%d" % k]["pad_gap_mm"], slip))
    T_g = T_g2
    go_L(hand_pose_for_tip(hand_T_L()[:3, 3] + hand_T_L()[:3, 2]*TIP + np.array([0, -0.06, 0.12]), Rdown), speed=0.05, settle=0.3, Tr=T_g); ev3("L_away")
    # open the flap along its fold: lift, over the -x wall, lay, release
    T_l = T_g.copy(); T_l[2, 3] += 0.05; go(T_l, speed=0.02, settle=0.3, phase="lift"); ev3("R_lifted")
    if RES3["events"]["R_lifted"]["pad_gap_mm"] < EMPTY_GAP + 4.0: early("R_lifted", "hold lost during the lift")
    T_o = T_l.copy(); T_o[0, 3] = float(BOX_MIN[0]) - 0.05; T_o[2, 3] = max(T_l[2, 3], BOX_TOP + 0.04 + TIP); go(T_o, speed=0.02, settle=0.3, phase="open"); ev3("R_over_wall")
    T_d = T_o.copy(); T_d[2, 3] = BOX_TOP + 0.015 + TIP; go(T_d, speed=0.02, settle=0.5, phase="lay"); P_rel, _, _ = ev3("R_laid")
    # springback from the moment the grip opens, sampled continuously (incl. the retreat)
    d_rel = np.linalg.norm(P_rel[FL] - _Pp[FL], axis=1); SB = []; t0 = NSTEP[0]*DT
    def sb_sample():
        Pn = sheet_pts(); d_now = np.linalg.norm(Pn[FL] - _Pp[FL], axis=1); SB.append((round(NSTEP[0]*DT - t0, 3), round(float(np.median(d_rel - d_now)*1000), 2)))
    qf0 = TGT[IF].copy(); n_o = int(0.5/DT)
    for k in range(1, n_o + 1):
        TGT[IF] = qf0 + (0.040 - qf0)*k/n_o; step(1, T_d)
        if k % 12 == 0: sb_sample()
    T_u = T_d.copy(); T_u[2, 3] += 0.10; n_u = int(0.10/0.03/DT)
    for k in range(1, n_u + 1):
        Td = T_d.copy(); Td[2, 3] += 0.10*k/n_u; step(1, Td)
        if k % 12 == 0: sb_sample()
    while NSTEP[0]*DT - t0 < 3.2:
        step(12, T_u); sb_sample()
    at = lambda tt: min(SB, key=lambda r: abs(r[0] - tt))[1]
    RES3["springback"] = dict(open_at_release_mm=round(float(np.median(d_rel)*1000), 1), back_mm_at=dict(t0_1=at(0.1), t0_5=at(0.5), t1=at(1.0), t3=at(3.0)), peak_back_mm=max(r[1] for r in SB), trace=SB)
    Pn, _, _ = ev3("post")
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_ridge3.npz", P0=_Pp, P_rel=P_rel, P_post=Pn, tri=TRI)
    P("RIDGE3_RESULT", json.dumps(dict(exposure_post=RES3["events"]["post"]["exposure"], springback=RES3["springback"]["back_mm_at"], open_mm=RES3["springback"]["open_at_release_mm"]), default=float))
    json.dump(RES3, open(os.path.splitext(OUTP)[0] + "_ridge3.json", "w"), default=float, indent=1); LOG.close(); app.close(); sys.exit(0)
DRIVER_VERSION = "multi-v28 (2026-12-24: --fg_state/--fg_pick free grippers start from the saved r14 held state at the r14 grasp pose; --fg_unload_step support unload in 1-2 mm steps) <- multi-v27 (2026-12-24: --direct_pull: pull the whole sheet up with the pinching arm right after the verified grip, support kept) <- multi-v26 (2026-12-23: --push_open single-arm contact push round the live hinge) <- multi-v25 (2026-12-23: fb_close tracks vt + 4 neighbours at its initial depth, no forced close on controller exit, per-tick gap/force/area) <- multi-v24 (2026-12-23: --fb_peel closed-loop peel) <- multi-v23 (2026-12-23: --fb_close closed-loop pinch close) <- multi-v22 (2026-12-23: --ho_skip_full) <- multi-v21 (2026-12-23: open_back retreats along the direction that lowers joint 2 most) <- multi-v20 (2026-12-22: --slide_sign; whole-pose exclusion on path rejects) <- multi-v19 (2026-12-22: light arm-arm contact / pinch-arm runaway while moving in rejects the candidate (support kept) instead of ending; phase labels; clearance-first sort) <- multi-v18 (2026-12-22: --sup_release open_back for a support arm near its joint limit) <- multi-v17 (2026-12-22: candidates sorted by off-normal on every attempt; result label after exhausted retries; support links in the lift-only dump) <- multi-v16 (2026-12-22: full grip verification inside the attempt loop; any failed grip -> open, back out with the support kept, next candidate from the same snapshot) <- multi-v15 (2026-12-22: support-arm runaway guard during the handover; support joint margins logged after the climb) <- multi-v14 (2026-12-22: --ho_attempts: empty close -> back out, re-plan without the failed candidate) <- multi-v13 (2026-12-22: v12 + --swap_arms role swap + --pen_trace finger-mesh penetration trace) <- multi-v12 (2026-12-22: v11 + planner replays the left DLS moves on an FR3 model and checks every left link against the right arm; driver uses its q7 seeds)"
class CandReject(Exception): pass
RJ = [False]
class StageEnd(Exception):
    def __init__(self, reason, info): super().__init__(reason); self.reason, self.info = reason, info
def flap_stage(flap, lift_v):
    """one flap: fingertip lift (right) -> live handover plan -> left pinch -> trial lift -> open over the wall -> release; raises StageEnd."""
    global _Pp
    TAG = "_%s_s%d" % (flap, STAGE_NO[0]); P("STAGE_BEGIN %s flap %s v %d driver %s" % (TAG, flap, lift_v, DRIVER_VERSION))
    Gl = int(round(math.sqrt(len(_Pp)))); vl = int(lift_v); FG = FlapGeom(flap, Gl, max(1, a.refine)); jl, il = FG.split(vl); fl_ = flap; vin_ = FG.idx(jl + 2*FG.inw, il)
    out_ = _Pp[vl] - _Pp[vin_]; out_[2] = 0.0; out_ /= np.linalg.norm(out_); e_ = np.cross([0, 0, 1.0], out_)
    cl_ = e_ if a.lift_orient == "edge" else out_; RdL = np.c_[np.cross(cl_, [0, 0, -1.0]), cl_, [0, 0, -1.0]]      # approach straight down
    TGT[IF] = max(0.0005, a.lift_q/1000.0); step(int(0.5/DT), hand_T()); _Ml = mug_T()          # lift_q > 0: fingers slightly open, the edge may rest on both tips
    p0 = _Pp[vl] + out_*a.lift_out + np.array([0, 0, -a.lift_below])
    LE = {}
    ENG = []; p0_base = p0.copy(); ENGAGED = [False]
    VARS = [(0.0, a.lift_in, 0.0), (0.002, a.lift_in, 0.0), (0.0, 0.004, 0.0), (0.0, 0.008, 0.0), (0.0, a.lift_in, 0.005), (0.0, a.lift_in, -0.005)][:max(1, a.lift_tries)]
    for k_, (db_, li_, de_) in enumerate(VARS):                        # engagement check with contact-only retries (advisor): lift 10 mm, the edge must rise >= 6 mm
        p0 = p0_base + np.array([0, 0, -db_]) + e_*de_; lin_ = li_
        eL1 = go(hand_pose_for_tip(p0 + np.array([0, 0, 0.08]), RdL), speed=0.2, settle=0.4); eL2 = go(hand_pose_for_tip(p0, RdL), speed=0.02, settle=0.4)
        Pa = sheet_pts().copy(); eL3 = go(hand_pose_for_tip(p0 - out_*(a.lift_out + lin_), RdL), speed=0.01, settle=0.4); Pb = sheet_pts().copy()
        go(hand_pose_for_tip(p0 - out_*(a.lift_out + lin_) + np.array([0, 0, 0.010]), RdL), speed=0.01, settle=0.5)
        Pk_ = sheet_pts(); nbr_ = np.array([FG.idx(jl, k) for k in range(max(0, il - 12), min(Gl, il + 13))])
        r10 = float((Pk_[vl, 2] - Pa[vl, 2])*1000); r10n = float(np.max(Pk_[nbr_, 2] - Pa[nbr_, 2])*1000)       # relative to this try's own start (no carry-over from earlier tries)
        ENG.append(dict(try_=k_, below_extra_mm=db_*1000, insert_mm=lin_*1000, along_mm=de_*1000, rise_at_10mm=round(r10, 1), nbr_max_rise_at_10mm=round(r10n, 1),
                        abs_rise_vs_stage_start=round(float((Pk_[vl, 2] - _Pp[vl, 2])*1000), 1)))
        if max(r10, r10n) >= 6.0: ENGAGED[0] = True; break
        go(hand_pose_for_tip(p0 - out_*(a.lift_out + lin_), RdL), speed=0.01, settle=0.2); go(hand_pose_for_tip(p0, RdL), speed=0.01, settle=0.2)      # back down and out
        go(hand_pose_for_tip(p0 + np.array([0, 0, 0.04]), RdL), speed=0.05, settle=0.3); step(int(1.0/DT), hand_T())
    P("LIFT_ENGAGE %s" % json.dumps(ENG))
    if not ENGAGED[0]:                                                 # no try engaged: the hand is already backed out 40 mm above the start point -> safe exit, do NOT continue the lift
        T_ = hand_T(); T_[2, 3] += 0.05; go(T_, speed=0.05, settle=0.2)
        raise StageEnd("not_engaged", dict(engage=ENG))
    if a.lift_q_after > 0:                                             # engaged with closed fingers; now open to cradle the edge on both tips
        Th_ = hand_T(); TGT[IF] = a.lift_q_after/1000.0; step(int(0.6/DT), Th_)
        ENG.append(dict(opened_to_mm=a.lift_q_after, rise_after_open=round(float((sheet_pts()[vl, 2] - _Pp[vl, 2])*1000), 1)))
        P("LIFT_OPEN %s" % json.dumps(ENG[-1]))
    for hh_ in sorted(set([min(0.020, a.lift_up), a.lift_up])):
        _tl = math.radians(a.lift_tilt)*min(1.0, max(0.0, (hh_ - 0.010)/0.010))                     # scoop: rotate about the edge axis through the tip, top of the hand leaning outward
        _K = np.array([[0, -e_[2], e_[1]], [e_[2], 0, -e_[0]], [-e_[1], e_[0], 0]]); _Rt = np.eye(3) + math.sin(_tl)*_K + (1 - math.cos(_tl))*_K @ _K
        if (_Rt @ np.array([0, 0, 1.0])) @ out_ < 0: _Rt = _Rt.T                                  # sign: hand top leans toward the outside of the flap
        eL4 = go(hand_pose_for_tip(p0 - out_*(a.lift_out + lin_ + a.lift_in_extra*min(1.0, (hh_ - 0.010)/0.010)) + np.array([0, 0, hh_]), _Rt @ RdL), speed=a.lift_speed, settle=0.5 if hh_ < a.lift_up else 1.0)
        ENG.append(dict(at_mm=hh_*1000, rise=round(float((sheet_pts()[vl, 2] - _Pp[vl, 2])*1000), 1)))
    Pc = sheet_pts().copy(); P("LIFT_RISE_TRACE %s" % json.dumps(ENG[-2:]))
    t_lift_end = NSTEP[0]*DT; R_slide = (_Rt @ RdL) if a.lift_tilt_hold else RdL      # tilt held through the slide, or returned upright (logged)
    P("LIFT_TILT climb %.1f deg, slide %s" % (a.lift_tilt, "held" if a.lift_tilt_hold else "upright"))
    _qs = qpos()[IA]; P("LIFT_JOINTS support arm q %s, margin to limits (rad) %s" % (_qs.round(3).tolist(), np.minimum(_qs - QLO, QHI - _qs).round(3).tolist()))
    import subprocess as _sp
    def quick_plan(k_):                                                  # early handover check on the live state (physics frozen while it runs)
        _qn = os.path.splitext(OUTP)[0] + TAG + "_qp%d.npz" % k_; _qj = _qn.replace(".npz", ".json")
        np.savez_compressed(_qn, P=sheet_pts(), P_before=_Pp, tri=TRI, G=Gl, TR=hand_T(), TL=hand_T_L(), qR=qpos(), qL=qpos_L(), IF=np.array(IF), IF_L=np.array(IF_L), mug=mug_T(), mug0=_M0, v=vl,
                            RL=tn(arm.get_link_transforms()).reshape(-1, 7), RL_names=np.array([l_.split("/")[-1] for l_ in LNK]))
        _h = os.path.dirname(os.path.abspath(__file__))
        _rc = _sp.run(["/isaac-sim/test_scripts/isaacsim6/venv/bin/python", os.path.join(_h, "crease", "handover_plan3.py"), _qn, os.path.join(_h, "crease", "runs", "d0_A_scene.npz"),
                       os.path.join(_h, "crease", "runs", "d0_A.npz"), _qj], env=dict(os.environ, RCLEAR="0.006", HD_STEP="30", DI_MAX="16", DI_SKIP="1", DI_BOTH="1", HULL="1", EL_LIST=os.environ.get("QP_EL_LIST", "45,55,65"), FLAP=flap,
                       Q_CLOSE=str(a.ho_close if a.ho_close > 0 else a.g_close)), stdout=open(_qj + ".log", "w"), stderr=_sp.STDOUT)
        try: _d = json.load(open(_qj)); n_ = sum(1 for f in _d["feasible"] if f["bite_mm"] >= a.ho_bite - 0.1) if _d.get("planner_version") == 3 else -1
        except Exception: n_ = -1
        if _rc.returncode == 0 and n_ > 0: EARLY_PLAN[0] = (_qj, _qn)                 # fresh plan on this exact state: the handover uses it directly (no re-plan after a hold)
        return n_ if _rc.returncode == 0 else -1
    EARLY = []; EARLY_PLAN[0] = None
    if a.lift_along > 0 or a.ho_early:
        _mid = _Pp[FG.idx(jl, Gl//2)] - _Pp[vl]; _mid[2] = 0.0
        ed_ = e_ if (_mid @ e_) >= 0 else -e_                              # purely along the edge (perpendicular to out_), signed toward the edge midpoint
        if a.slide_sign < 0: ed_ = -ed_                                          # slide AWAY from the edge middle (sw50: the steep pinchable patch on the +col side only forms when the lifted plateau ends near the support)
        if np.linalg.norm(_mid) < 0.01: ed_ = e_ if e_[1] < 0 else -e_     # at the midpoint itself: the old rule (toward -y)
        ALONG = []; P("SLIDE_DIR ed.out %.2f ed.e %.2f" % (float(ed_ @ out_), float(ed_ @ e_)))
        nsteps_ = int(round(a.lift_along/0.005))
        for kk in range(nsteps_ + 1):
            if a.ho_early:
                n_ = quick_plan(kk); Pq_ = sheet_pts(); EARLY.append(dict(slid_mm=5*kk, rise=round(float((Pq_[vl, 2] - _Pp[vl, 2])*1000), 1), n_feasible=n_))
                P("EARLY_CHECK %s" % json.dumps(EARLY[-1]))
                if n_ > 0: break                                           # a pinch exists here: stop sliding and hand over now
            if kk == nsteps_: break
            go(hand_pose_for_tip(p0 - out_*(a.lift_out + lin_ + a.lift_in_extra) + np.array([0, 0, a.lift_up]) + ed_*0.005*(kk + 1), R_slide), speed=a.slide_speed if a.slide_speed > 0 else a.lift_speed, settle=0.3)
            Pk_ = sheet_pts(); ALONG.append(round(float((Pk_[vl, 2] - _Pp[vl, 2])*1000), 1))
        P("LIFT_ALONG v rise mm per 5 mm step: %s" % ALONG)
    if a.lift_dwell > 0:                                                 # equalise the time since the end of the lift (slide vs passive sag)
        while NSTEP[0]*DT - t_lift_end < a.lift_dwell: step(1, hand_T())
        P("LIFT_DWELL until %.1f s after the lift: rise %.1f" % (a.lift_dwell, (sheet_pts()[vl, 2] - _Pp[vl, 2])*1000))
    if a.lift_q_final >= 0:                                            # re-close the fingers after the slide (smaller right-hand footprint for the left hand)
        Th_ = hand_T(); TGT[IF] = max(0.0005, a.lift_q_final/1000.0); step(int(0.6/DT), Th_)
        P("LIFT_QFINAL rise after closing to %.1f mm: %.1f" % (a.lift_q_final, (sheet_pts()[vl, 2] - _Pp[vl, 2])*1000))
    HOLDTR = []; Th0_ = hand_T(); P_e4 = sheet_pts().copy()
    for kk in range(1 if EARLY_PLAN[0] else 9):                         # early plan found: no 2 s hold (the state must not change before the handover uses that plan)                                                 # edge height at eL4 and every 0.25 s for 2 s (is the lifted state stable?)
        if kk: step(int(0.25/DT), Th0_)
        Pk_ = sheet_pts(); HOLDTR.append(round(float((Pk_[vl, 2] - _Pp[vl, 2])*1000), 1))
    P("LIFT_HOLD v rise mm at 0..2 s: %s" % HOLDTR); Pc = sheet_pts().copy()
    np.savez_compressed(os.path.splitext(OUTP)[0] + TAG + "_liftstate.npz", P=Pc, P_before=_Pp, tri=TRI, G=Gl, TR=hand_T(), TL=hand_T_L(), qR=qpos(), qL=qpos_L(),
                        IF=np.array(IF), IF_L=np.array(IF_L), mug=mug_T(), mug0=_M0, v=vl, out=out_, t=NSTEP[0]*DT, P_e4=P_e4, hold_trace=np.array(HOLDTR),
                        RL=tn(arm.get_link_transforms()).reshape(-1, 7), RL_names=np.array([l_.split("/")[-1] for l_ in LNK]))      # whole support arm for offline planning of lift-only runs
    P("LIFTSTATE dumped: right fingers q %s mm, left fingers q %s mm" % ((qpos()[IF]*1000).round(2).tolist(), (qpos_L()[IF_L]*1000).round(2).tolist()))
    if a.lift_exit: raise StageEnd("diag_exit", {})
    if a.push_open:                                                      # SINGLE-ARM contact-only opening (user 2026-12-23): the lifting fingertip keeps supporting the edge and walks it round the LIVE hinge in small steps;
        # no grasp - the sheet only rests on the fingertips (this does NOT meet the pure-friction PINCH requirement; recorded as a contact push-open)
        PO = dict(mode="single_arm_contact_push", rise_before_mm=HOLDTR[-1], flap_cover_before=flap_cover(), exposure_before=round(mug_vis(), 1)); STEPS = []
        P_wrap = _Pp.copy(); flap_ids = FG.flap_ids(); fold_rows = np.concatenate([FG.line_ids(l_) for l_ in FG.fold])
        fold_all = P_wrap[fold_rows]; ehat_ = fold_all[-1] - fold_all[0]; ehat_[2] = 0; ehat_ /= np.linalg.norm(ehat_)
        Th_ = hand_T(); pc_ = Th_[:3, 3] + Th_[:3, 2]*TIP
        near_ = fold_rows[np.abs((P_wrap[fold_rows] - pc_) @ ehat_) < 0.03]; near_ = near_ if len(near_) else fold_rows
        uo_ = P_wrap[near_].mean(0) - pc_; uo_[2] = 0; uo_ -= ehat_*(uo_ @ ehat_); uo_ /= np.linalg.norm(uo_)       # horizontal, from the edge toward the hinge (= outward over the wall)
        eids_ = np.array([FG.idx(FG.e, k) for k in range(max(0, il - 3), min(Gl, il + 4))])
        def ang_(pt, pv): r_ = pt - pv; return math.degrees(math.atan2(r_[2], -(r_ @ uo_)))
        def rot_about(axis, ang):
            axis = axis/np.linalg.norm(axis); K_ = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
            return np.eye(3) + math.sin(ang)*K_ + (1 - math.cos(ang))*K_ @ K_
        lost = None; dth = math.radians(a.push_step_deg)
        for k_ in range(200):
            Pl_ = sheet_pts(); Th_ = hand_T(); pc_ = Th_[:3, 3] + Th_[:3, 2]*TIP
            fl_ = Pl_[near_].mean(0); pv_ = fl_ + ehat_*((pc_ - fl_) @ ehat_)
            th_tip = ang_(pc_, pv_); th_edge = float(np.median([ang_(Pl_[v_], fl_ + ehat_*((Pl_[v_] - fl_) @ ehat_)) for v_ in eids_]))
            if th_tip >= a.push_deg: break
            Rr_ = rot_about(ehat_, -dth)                                    # rotation about the hinge that carries the tip up and over toward the wall (sign checked below)
            if ang_(pv_ + Rr_ @ (pc_ - pv_), pv_) < th_tip: Rr_ = rot_about(ehat_, dth)
            tip_n = pv_ + Rr_ @ (pc_ - pv_)
            # choose wrist behaviour by the Jacobian: rotate with the flap, or keep the orientation - whichever needs less joint-2 increase (joint 2 sits near its limit when stretched)
            cands_ = {"rotate": Rr_ @ Th_[:3, :3], "keep": Th_[:3, :3]}
            J_ = jac(); q_ = qpos()[IA]; best_ = None
            for nm_, Rn_ in cands_.items():
                Hn_ = tip_n - Rn_[:, 2]*TIP; tw_ = np.r_[Hn_ - Th_[:3, 3], rot_err(Rn_, Th_[:3, :3])]
                dq_ = np.linalg.pinv(J_) @ tw_; m2_ = float(QHI[1] - (q_[1] + dq_[1]))
                if best_ is None or m2_ > best_[1]: best_ = (nm_, m2_, Hn_, Rn_)
            T_ = np.eye(4); T_[:3, :3] = best_[3]; T_[:3, 3] = best_[2]
            e_ = go(T_, speed=0.01, settle=0.15)
            Pn_ = sheet_pts(); th_e2 = float(np.median([ang_(Pn_[v_], Pn_[near_].mean(0) + ehat_*((Pn_[v_] - Pn_[near_].mean(0)) @ ehat_)) for v_ in eids_]))
            Th2_ = hand_T(); th_t2 = ang_(Th2_[:3, 3] + Th2_[:3, 2]*TIP, pv_); q2_ = qpos()[IA]
            STEPS.append(dict(tip_deg=round(th_t2, 1), edge_deg=round(th_e2, 1), lag_deg=round(th_t2 - th_e2, 1), wrist=best_[0], ik=[round(e_[0], 1), round(e_[1], 1)],
                              j2_margin=round(float(QHI[1] - q2_[1]), 3), min_margin=round(float(np.minimum(q2_ - QLO, QHI - q2_).min()), 3), exposure=round(mug_vis(Pn_), 1),
                              mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1)))
            if th_t2 - th_e2 > 15.0 and th_e2 < 85.0: lost = dict(why="edge_left_the_tip", at=STEPS[-1]); break
            if e_[0] > 12.0: lost = dict(why="arm_cannot_track", at=STEPS[-1]); break
        PO["steps"] = STEPS; PO["lost"] = lost; PO["flap_cover_at_top"] = flap_cover()
        # release = the tip leaves the flap: back away inward (toward +x, away from the wall) and up; the springback clock starts here
        P_rel = sheet_pts().copy(); open_rel = np.linalg.norm(P_rel[flap_ids] - P_wrap[flap_ids], axis=1); SB = []; TLr = hand_T()
        def sbs_(tt_):
            Pn_ = sheet_pts(); back = open_rel - np.linalg.norm(Pn_[flap_ids] - P_wrap[flap_ids], axis=1)
            return dict(t=round(tt_, 2), back_ratio=round(float(np.median(back)/max(1e-6, np.median(open_rel))), 3), exposure=round(mug_vis(Pn_), 1),
                        mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1), flap_cover=flap_cover(Pn_).get(flap))
        nT = int(3.0/DT)
        for k_ in range(1, nT + 1):
            tt_ = k_*DT; u_ = min(1.0, tt_/1.5); Td_ = TLr.copy(); Td_[:3, 3] += (-uo_*0.06 + np.array([0, 0, 0.04]))*u_
            step(1, Td_)
            if k_ % int(0.05/DT) == 0: SB.append(sbs_(tt_))
        pick = lambda t_: min(SB, key=lambda r: abs(r["t"] - t_))
        PO["release"] = dict(open_at_release_mm=round(float(np.median(open_rel))*1000, 1), back_at=dict(t0_1=pick(0.1), t0_5=pick(0.5), t1=pick(1.0), t3=pick(3.0)),
                             peak_back_ratio=max(r["back_ratio"] for r in SB), trace=SB[::4], flap_cover_after=flap_cover())
        np.savez_compressed(os.path.splitext(OUTP)[0] + TAG + "_pushopen.npz", P_wrap=P_wrap, P_rel=P_rel, P_end=sheet_pts(), tri=TRI)
        PO["result"] = "push_opened_and_left" if lost is None else "push_lost"
        P("PUSH_OPEN_RESULT %s" % json.dumps(PO, default=float)); json.dump(PO, open(os.path.splitext(OUTP)[0] + TAG + "_pushopen.json", "w"), indent=1, default=float)
        raise StageEnd(PO["result"], PO)
    if a.handover:
        HO = dict(rise_before_mm=HOLDTR[-1], flap_cover_before=flap_cover(), exposure_before=round(mug_vis(), 1))
        def ho_end(reason, **kw):
            STEP_CBS.clear()
            try: HO["contact_first"] = CFIRST
            except NameError: pass
            try: HO["trace_cols"] = "t, phase, right hand xyz mm, right-hand drift mm, mug move mm, left hand xyz mm, max right contact N, max arm-arm N"; HO["trace"] = HTR
            except NameError: pass
            HO.update(kw); HO["result"] = reason; P("HANDOVER_RESULT %s" % json.dumps(HO, default=float)); json.dump(HO, open(os.path.splitext(OUTP)[0] + TAG + "_handover.json", "w"), default=float, indent=1)
            np.savez_compressed(os.path.splitext(OUTP)[0] + TAG + "_handover.npz", P=sheet_pts(), TR=hand_T(), TL=hand_T_L(), mug=mug_T()); raise StageEnd(reason, HO)
        Pg_ = sheet_pts(); nbr_ = np.array([FG.idx(jl, k) for k in range(max(0, il - 24), min(Gl, il + 25))]); nrise_ = (Pg_[nbr_, 2] - _Pp[nbr_, 2])*1000
        HO["edge_rise_profile_mm"] = dict(max=round(float(nrise_.max()), 1), n_ge15=int((nrise_ >= 15).sum()), support=round(HOLDTR[-1], 1))
        if nrise_.max() < 15.0: ho_end("not_lifted")                  # gate on the raised neighbourhood, not on the support vertex alone
        if a.ho_early and a.ho_skip_full and EARLY_PLAN[0] is None: ho_end("no_feasible_in_early_checks")      # overnight sampling: the full plan on the same states found nothing in sw50 r1/2/4/5/6, swrev r2
        import subprocess
        _here = os.path.dirname(os.path.abspath(__file__))
        TRh = hand_T(); LB = LA + "/Geometry/base/"
        try:
            CVL = sv.create_rigid_contact_view([LB + "panda_leftfinger", LB + "panda_rightfinger", LB + "panda_hand"], [["/World/mug", "/World/Box/base"]]*3, 0)
            CVR = sv.create_rigid_contact_view([LF, RF, HAND], [["/World/mug", "/World/Box/base"]]*3, 0)
        except Exception as ex_: CVL = CVR = None; P("handover contact views unavailable: %s" % ex_)
        try: CVH = sv.create_rigid_contact_view([LF, RF, HAND], [[LB + "panda_leftfinger", LB + "panda_rightfinger", LB + "panda_hand"]]*3, 0)
        except Exception as ex_: CVH = None; P("hand-hand contact view unavailable: %s" % ex_)
        _lal = list(LNK_L)                                                   # every link of the left arm
        try: CVLA = sv.create_rigid_contact_view(_lal, [["/World/mug", "/World/Box/base"]]*len(_lal), 0); P("left-arm-link contact view: %d links" % len(_lal))
        except Exception as ex_: CVLA = None; P("left-arm-link contact view unavailable: %s" % ex_)
        try: CVAA = sv.create_rigid_contact_view(_lal, [list(LNK)]*len(_lal), 0); P("arm-arm contact view: %d x %d links" % (len(_lal), len(LNK)))
        except Exception as ex_: CVAA = None; P("arm-arm contact view unavailable: %s" % ex_)
        CMAX = dict(L=0.0, R=0.0, LR=0.0, LARM=0.0, ARMARM=0.0); CFIRST = {}; HPHASE = ["start"]
        def cstep_arm():                                                 # every physics step: every LEFT-ARM link vs mug / carton (ho5 r1: the mug was pushed into the right finger with 0 N on the left hand)
            if CVLA is None: return
            try: Fa_ = np.linalg.norm(tn(CVLA.get_contact_force_matrix(DT)).reshape(len(_lal), 2, 3), axis=2)
            except Exception: return
            fmx = float(Fa_.max()); CMAX["LARM"] = max(CMAX["LARM"], fmx)
            if fmx > 1.0 and "LARM" not in CFIRST:
                b_, w_ = np.unravel_index(int(np.argmax(Fa_)), Fa_.shape)
                CFIRST["LARM"] = dict(t=round(NSTEP[0]*DT, 3), link=_lal[b_].split("/")[-1], with_=("mug", "carton")[w_], F=round(fmx, 2), phase=HPHASE[0])
            if fmx > 20.0:
                STEP_CBS.clear(); ho_end("hard_contact_LARM", cmax=dict(CMAX), phase=HPHASE[0], mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1))
        def cstep_aa():                                                  # every physics step: every left-arm link vs every right-arm link (eh5: right finger shoved into the mug at the left arm's first move)
            if CVAA is None: return
            try: Fa_ = np.linalg.norm(tn(CVAA.get_contact_force_matrix(DT)).reshape(len(_lal), len(LNK), 3), axis=2)
            except Exception: return
            fmx = float(Fa_.max()); CMAX["ARMARM"] = max(CMAX["ARMARM"], fmx)
            if fmx > 1.0 and "ARMARM" not in CFIRST:
                b_, w_ = np.unravel_index(int(np.argmax(Fa_)), Fa_.shape)
                CFIRST["ARMARM"] = dict(t=round(NSTEP[0]*DT, 3), left_link=_lal[b_].split("/")[-1], right_link=LNK[w_].split("/")[-1], F=round(fmx, 2), phase=HPHASE[0])
            if fmx > 5.0 and HPHASE[0] in ("left_ik_via", "left_ik_pre", "left_approach", "left_servo") and fmx <= 60.0 and not RJ[0]:
                raise CandReject("arm_arm %.1f N %s-%s" % (fmx, _lal[int(np.unravel_index(int(np.argmax(Fa_)), Fa_.shape)[0])].split("/")[-1], LNK[int(np.unravel_index(int(np.argmax(Fa_)), Fa_.shape)[1])].split("/")[-1]))
            if fmx > 20.0:
                STEP_CBS.clear(); ho_end("arm_arm_contact", cmax=dict(CMAX), phase=HPHASE[0], mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1))
        HTR = []; _hr0 = hand_T()[:3, 3].copy()
        def ctrace():                                                    # every 0.1 s: right-hand drift from its held pose, mug displacement, left-hand position, contact maxima
            if NSTEP[0] % max(1, int(0.1/DT)) == 0 and len(HTR) < 3000:
                HTR.append([round(NSTEP[0]*DT, 2), HPHASE[0]] + (hand_T()[:3, 3]*1000).round(1).tolist() + [round(float(np.linalg.norm(hand_T()[:3, 3] - _hr0))*1000, 2),
                           round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3]))*1000, 2)] + (hand_T_L()[:3, 3]*1000).round(1).tolist() + [round(CMAX["R"], 1), round(CMAX.get("ARMARM", 0.0), 1)])
        def crunL():                                                     # pinch-arm runaway while moving in (v25b r1: the left hand jumped 20-40 mm per 0.1 s, then 1093 N on the right link6)
            if HOLD_L[0] is not None and not RJ[0] and HPHASE[0] in ("left_ik_via", "left_ik_pre", "left_approach", "left_servo"):
                erL_ = float(np.linalg.norm(hand_T_L()[:3, 3] - HOLD_L[0][:3, 3]))
                if erL_ > 0.030: raise CandReject("pinch_arm_runaway %.0f mm" % (erL_*1000))
        STEP_CBS.append(crunL)
        def crun():                                                      # support-arm runaway guard (swt45 r2: tracking error 12 -> 77 -> 356 mm in 1.4 s with joint 2 at its limit, then 1346 N on the pinch arm)
            if TD_LAST[0] is not None:
                er_ = float(np.linalg.norm(hand_T()[:3, 3] - TD_LAST[0][:3, 3]))
                if er_ > 0.020:
                    TGT[:] = qpos(); STEP_CBS.clear()
                    q_ = qpos()[IA]; HO["support_runaway"] = dict(t=round(NSTEP[0]*DT, 3), err_mm=round(er_*1000, 1), q=q_.round(3).tolist(), margin_rad=np.minimum(q_ - QLO, QHI - q_).round(3).tolist())
                    ho_end("support_arm_runaway", cmax=dict(CMAX), mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1))
        STEP_CBS.append(cstep_arm); STEP_CBS.append(cstep_aa); STEP_CBS.append(ctrace); STEP_CBS.append(crun)
        def cstep():                                                     # every physics step: per body (finger L / finger R / palm) x (mug / carton), both hands
            for k_, cv_ in (("L", CVL), ("R", CVR)):
                if cv_ is None: continue
                try: Fm_ = np.linalg.norm(tn(cv_.get_contact_force_matrix(DT)).reshape(3, 2, 3), axis=2)
                except Exception: continue
                fmx = float(Fm_.max()); CMAX[k_] = max(CMAX[k_], fmx)
                if fmx > 1.0 and k_ not in CFIRST:
                    b_, w_ = np.unravel_index(int(np.argmax(Fm_)), Fm_.shape)
                    CFIRST[k_] = dict(t=round(NSTEP[0]*DT, 3), body=("left finger", "right finger", "palm")[b_], with_=("mug", "carton")[w_], F=round(fmx, 2), phase=HPHASE[0],
                                      qR=(qpos()[IA]*1).round(3).tolist(), handR=hand_T()[:3, 3].round(4).tolist())
                if fmx > 20.0:
                    STEP_CBS.clear(); HO["contact_first"] = CFIRST
                    ho_end("hard_contact_%s" % k_, cmax=dict(CMAX), phase=HPHASE[0], mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1))
        STEP_CBS.append(cstep)
        def cpoll():
            if CVH is not None:
                try: CMAX["LR"] = max(CMAX["LR"], float(np.linalg.norm(tn(CVH.get_contact_force_matrix(DT)).reshape(3, 3, 3), axis=2).max()))
                except Exception: pass
            for k_, cv_ in (("L", CVL), ("R", CVR)):
                if cv_ is None: continue
                try: CMAX[k_] = max(CMAX[k_], float(np.linalg.norm(tn(cv_.get_contact_force_matrix(DT)).reshape(3, 2, 3), axis=2).max()))
                except Exception: pass
            return CMAX
        QL_HOME = TGT_L.copy(); tried = []; PLANS = []; FAILED_C = set(); LAST_PL = [None]
        for att_ in range(max(1, a.ho_attempts)):                                # empty close -> open, back out, re-plan on the live state without the failed candidate (swt45 r1: 8 pts between pads, 0 pinched at off_normal 59)
            try:
                for rnd_ in range(3):
                    _lsn = os.path.splitext(OUTP)[0] + TAG + "_liftstate_p%d.npz" % rnd_; _pl = os.path.splitext(OUTP)[0] + TAG + "_hplan_p%d.json" % rnd_
                    if att_ > 0 and LAST_PL[0] is not None:                         # retry on the SAME snapshot plan (no new full search): remaining candidates, failed ones excluded
                        _pl, _lsn = LAST_PL[0]; _rc = type("R", (), {"returncode": 0})(); P("handover attempt %d reuses %s" % (att_, os.path.basename(_pl)))
                    elif rnd_ == 0 and att_ == 0 and EARLY_PLAN[0] is not None:
                        _pl, _lsn = EARLY_PLAN[0]; _rc = type("R", (), {"returncode": 0})(); P("handover round 0 uses the early plan %s" % os.path.basename(_pl))
                    else:
                        np.savez_compressed(_lsn, P=sheet_pts(), P_before=_Pp, tri=TRI, G=Gl, TR=hand_T(), TL=hand_T_L(), qR=qpos(), qL=qpos_L(), IF=np.array(IF), IF_L=np.array(IF_L), mug=mug_T(), mug0=_M0, v=vl, out=out_, t=NSTEP[0]*DT,
                                            RL=tn(arm.get_link_transforms()).reshape(-1, 7), RL_names=np.array([l_.split("/")[-1] for l_ in LNK]))
                        _env = dict(os.environ, RCLEAR="0.006", HD_STEP=os.environ.get("HO_HD_STEP", "30"), DI_MAX=str(min(16, a.ho_di_max)), DI_SKIP=str(a.ho_di_skip), EL_LIST=os.environ.get("HO_EL_LIST", "45,55,65,75"), FLAP=flap, DI_BOTH="1",
                                    Q_OPEN_LIST="15,19,20.6", Q_CLOSE=str(a.ho_close if a.ho_close > 0 else a.g_close), HULL="1")      # HULL: palm collider is a convex hull (fr3c_r12/r13 palm-palm contacts); trimmed: the full v3 search with the whole right arm ran > 2 h (eh9 r1)
                        _rc = subprocess.run(["/isaac-sim/test_scripts/isaacsim6/venv/bin/python", os.path.join(_here, "crease", "handover_plan3.py"), _lsn, os.path.join(_here, "crease", "runs", "d0_A_scene.npz"),
                                        os.path.join(_here, "crease", "runs", "d0_A.npz"), _pl], env=_env, stdout=open(_pl + ".log", "w"), stderr=subprocess.STDOUT)
                    if _rc.returncode != 0: ho_end("planner_error", error="handover_plan3 exit %d" % _rc.returncode)
                    try:
                        _pj = json.load(open(_pl))
                        if _pj.get("planner_version") != 3: raise RuntimeError("planner version %s != 3" % _pj.get("planner_version"))
                        FE = [f for f in _pj["feasible"] if f["bite_mm"] >= a.ho_bite - 0.1 and (f["v"], f["el"], f["hd"], f["bite_mm"]) not in FAILED_C and (f["v"], f["el"], f["hd"], None) not in FAILED_C]
                    except Exception as ex_: ho_end("planner_error", error=str(ex_)[:200])
                    FE.sort(key=lambda f: (f["right_clear_mm"] < 15, -f["bite_mm"], f["off_normal"] > 20, -f["q_open_mm"], f["off_normal"], -f["right_clear_mm"]))     # ho13 r1: 7.9 mm from the right hand -> grasp blocked 24 mm
                    FE.sort(key=lambda f: (f["right_clear_mm"] < 12, f["off_normal"], -f["bite_mm"], -f["right_clear_mm"]))     # >= 12 mm from the support hand first (sw50 r3: 8.7 mm candidate touched the support palm on approach)     # smallest off-normal first on every attempt (verified grips: off 0-6 deg; bite-10-first always picked the 50-deg ones)     # after a failed grip: smaller off-normal first, then the other bite depths
                    LAST_PL[0] = (_pl, _lsn)
                    PLANS.append(dict(round=rnd_, n_feasible=len(FE), rise_now_mm=round(float((sheet_pts()[vl, 2] - _Pp[vl, 2])*1000), 1)))
                    if not FE: break
                    done_ = False
                    for f in FE[:30]:
                        d_ = np.array(f["approach"]); c_ = np.array(f["closing"]); Rh = np.c_[np.cross(c_, d_), c_, d_]; tip_ = np.array(f["tip"])
                        for sd_ in (f["seeds_ok"] if f.get("seeds_ok") else (None, 0.0, -1.5, 1.5)):          # planner-validated q7 seeds (whole-left-arm replay) first
                            if hand_T_L()[2, 3] < 1.20:                              # fr3c_r2: the joint-space reset from a low pose swept a finger into the carton (26.9 N) -> rise straight up first
                                HPHASE[0] = "left_rise_before_reset"; Tu_ = hand_T_L().copy(); Tu_[2, 3] = 1.25; go_L(Tu_, speed=0.05, settle=0.2, Tr=TRh)
                            HPHASE[0] = "left_ik_reset"; HOLD_L[0] = None; TGT_L[:] = QL_HOME; step(int(0.8/DT), TRh)
                            if sd_ is not None: TGT_L[IA_L[6]] = sd_; step(int(0.6/DT), TRh)
                            HOLD_L[0] = hand_T_L(); fingers_L(f["q_open_mm"], 0.4, Tr=TRh)
                            HPHASE[0] = "left_ik_via"; lr0_ = CMAX["LR"]; via_ = f.get("via", "direct")                    # planner-chosen via (legs checked against the whole right arm); "direct" = straight to the pre-pose
                            if isinstance(via_, list):
                                Tv_ = np.eye(4); Tv_[:3, :3] = Rh; Tv_[:3, 3] = np.array(via_); go_L(Tv_, speed=0.2, settle=0.2, Tr=TRh); cpoll()
                            HPHASE[0] = "left_ik_pre"
                            e1 = go_L(hand_pose_for_tip(tip_ - d_*0.10, Rh), speed=0.2, settle=0.4, Tr=TRh); cpoll()
                            if CMAX["R"] > 20.0 or CMAX["L"] > 20.0: ho_end("contact_during_left_ik", cmax=dict(CMAX), mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1))
                            if CMAX["LR"] > max(2.0, lr0_ + 2.0): tried.append(dict(v=f["v"], seed=sd_, rejected="left_hit_right_hand", lr_N=round(CMAX["LR"], 1))); continue
                            ca_ = hand_T_L()[:3, 1]; offa = float(np.degrees(np.arccos(min(1.0, abs(ca_ @ c_)))))
                            tried.append(dict(round=rnd_, v=f["v"], el=f["el"], hd=f["hd"], seed=sd_, ik_pre=[round(e1[0], 1), round(e1[1], 1)], closing_dev_deg=round(offa, 1)))
                            if e1[0] < 10 and e1[1] < 15 and offa + f["off_normal"] <= (60 if f["bite_mm"] >= 10 else 40): done_ = True; break
                            if e1[0] > 50: break                                       # far off: do not keep swinging the arm through the workspace
                        if done_: break
                    if not done_: break
                    vt = int(f["v"]); drift_ = float(np.linalg.norm(sheet_pts()[vt] - np.load(_lsn)["P"][vt]))*1000; PLANS[-1]["drift_mm"] = round(drift_, 1)
                    if drift_ <= 5.0 or att_ > 0: break                       # retries follow the vertex (tip += drift) instead of a new full search
                    P("handover: target drifted %.1f mm since the plan -> re-plan on the live state" % drift_); done_ = False
                HO["plans"] = PLANS; HO["tried"] = tried[-8:]; HO["n_tried"] = len(tried); HO["n_feasible"] = PLANS[-1]["n_feasible"] if PLANS else 0
                if not PLANS or PLANS[-1]["n_feasible"] == 0: ho_end("candidates_exhausted_after_failed_grip_checks" if HO.get("grip_checks") else "no_feasible_pinch_on_live_state", attempts=len(HO.get("grip_checks", [])))
                if not done_: ho_end("left_ik_unreachable_or_drift", cmax=dict(CMAX))
                Rh = hand_T_L()[:3, :3].copy(); d_ = Rh[:, 2]                    # continue with the orientation the arm actually reached
                HO["chosen"] = {k: f[k] for k in ("v", "rise_mm", "tilt", "el", "hd", "off_normal", "bite_mm", "q_open_mm", "sign", "right_clear_mm")}
                vt = int(f["v"]); Ps_ = sheet_pts()
                d_off = Ps_[vt] - np.load(_lsn)["P"][vt]; HO["v_drift_since_plan_mm"] = round(float(np.linalg.norm(d_off))*1000, 1)
                tip_ = tip_ + d_off                                               # re-measure: follow the vertex if it drifted since the dump
                try: F_EMPTY_L = None
                except Exception: pass
                HPHASE[0] = "left_approach"
                for s_ in np.linspace(0.08, 0.0, 9):
                    e2 = go_L(hand_pose_for_tip(tip_ - d_*s_, Rh), speed=0.02, settle=0.1, Tr=TRh); cpoll()
                    if CMAX["L"] > 20.0: ho_end("left_hard_contact_on_approach", cmax=dict(CMAX))
                HO["ik_grasp"] = e2
                if e2[0] > 8 or e2[1] > 4: ho_end("left_ik_grasp_error", cmax=dict(CMAX))
                HPHASE[0] = "left_servo"
                SVL = []                                                           # left servo: put the target vertex centred between the pads at bite depth (<= 1 mm per step, <= 10 mm total)
                TLs = hand_T_L().copy(); cumL = np.zeros(3)
                for k_ in range(20):
                    Lv_ = (np.linalg.inv(hand_T_L()) @ np.r_[sheet_pts()[vt], 1.0])[:3]; err_ = Lv_ - np.array([0.0, 0.0, TIP - f["bite_mm"]/1000.0])
                    SVL.append([round(float(x)*1000, 2) for x in err_])
                    if np.linalg.norm(err_) < 0.001: break
                    stp = np.clip(err_, -0.001, 0.001); stpw = hand_T_L()[:3, :3] @ stp
                    if np.linalg.norm(cumL + stpw) > 0.015: break
                    cumL += stpw; TLs = TLs.copy(); TLs[:3, 3] += stpw; go_L(TLs, speed=0.01, settle=0.15, Tr=TRh); cpoll()
                    if CMAX["L"] > 20.0: ho_end("left_hard_contact_on_servo", cmax=dict(CMAX), servo=SVL)
                HO["left_servo"] = dict(steps=len(SVL), first=SVL[:1], last=SVL[-1:], cum_mm=(cumL*1000).round(1).tolist())
                TLg = hand_T_L(); Li = (np.linalg.inv(TLg) @ np.c_[sheet_pts(), np.ones(len(Ps_))].T).T[:, :3]; faceL = qpos_L()[IF_L[0]] - QOFF
                betw0 = np.where((np.abs(Li[:, 0]) <= 0.010) & (np.abs(Li[:, 1]) <= faceL + 0.002) & (Li[:, 2] >= TIP - 0.02) & (Li[:, 2] <= TIP + 0.001))[0]
                HO["between_before_close"] = int(len(betw0))
                try: fL0 = tn(armL.get_dof_projected_joint_forces()).reshape(-1)[IF_L].copy()
                except Exception: fL0 = np.zeros(2)
                gcl_ = a.ho_close if a.ho_close > 0 else a.g_close
                HPHASE[0] = "left_close"
                FB_FAIL = None
                if a.fb_close:                                             # closed-loop close (Codex EdgeClose) on ONE small patch: planned vertex vt + its 1-ring; target = its initial local depth, centred in x/y
                    from codex_feedback import EdgeClose
                    patch_ = np.array([k2_ for k2_ in (vt, vt - 1, vt + 1, vt - Gl, vt + Gl) if 0 <= k2_ < len(Ps_)])          # planned vertex + 4 grid neighbours
                    T0c_ = hand_T_L(); loc0_ = np.median((sheet_pts()[patch_] - T0c_[:3, 3]) @ T0c_[:3, :3], axis=0)
                    ec_ = EdgeClose(T0c_, patch_, np.array([0.0, 0.0, float(loc0_[2])]), gcl_/1000.0)
                    qcmd_ = float(TGT_L[IF_L].mean()); FBC = []; st_ = "timeout"; reached_ = False
                    for k_ in range(int(6.0/0.05)):
                        cm_ = ec_.update(sheet_pts(), hand_T_L(), qpos_L()[IF_L], qcmd_)
                        qn_ = qpos_L()[IF_L]
                        try: fq_ = tn(armL.get_dof_projected_joint_forces()).reshape(-1)[IF_L]
                        except Exception: fq_ = np.zeros(2)
                        pa_ = _pad_state(sheet_pts(), TRI, hand_T_L(), float(qn_[0]), float(qn_[1]))["area_mm2"]
                        FBC.append([round(k_*0.05, 2), cm_.status] + [round(float(x)*1000, 2) for x in cm_.error] + [round(qcmd_*1000, 2), round(float((qn_[0] + qn_[1] - 2*QOFF)*1000), 2)]
                                   + [round(float(x), 3) for x in fq_] + [round(float(pa_), 1)])
                        if cm_.status in ("patch_lost", "corridor_limit", "invalid_state"): st_ = cm_.status; break
                        HOLD_L[0] = cm_.hand; qcmd_ = cm_.next_q; TGT_L[IF_L] = qcmd_; step(int(0.05/DT), TRh); cpoll()
                        if qcmd_ <= gcl_/1000.0 + 1e-6 and cm_.status == "close": st_ = "reached"; reached_ = True; break
                    if reached_:
                        step(int(0.5/DT), TRh); cpoll(); TLg = hand_T_L(); HOLD_L[0] = TLg       # hold only when the closing target was actually reached
                    else:
                        FB_FAIL = "fb_close_" + st_; HOLD_L[0] = hand_T_L()                     # no forced full close: explicit failure -> open / back out / retry below
                    HO.setdefault("fb_close", []).append(dict(attempt=att_, patch=patch_.tolist(), ticks=len(FBC), end=st_, n_recenter=sum(1 for r_ in FBC if r_[1] == "recenter"), trace=FBC,
                                                              cols="t, status, err x/y/z mm (hand frame), q cmd mm, gap mm, finger force N x2, pad area mm2"))
                    P("FB_CLOSE attempt %d: %d ticks, end %s, recenter %d" % (att_, len(FBC), st_, HO["fb_close"][-1]["n_recenter"]))
                else:
                    fingers_L(gcl_, 1.5, Tr=TRh); HOLD_L[0] = TLg; step(int(0.5/DT), TRh); cpoll()
                if a.ho_balance:                                              # fr3c_r3/r14: one pad 0.15-0.27 N, the other ~0.4 N (sheet slightly off-centre; mimic fingers have equal openings)
                    BAL = []
                    for k_ in range(4):
                        try: fb_ = np.abs(tn(armL.get_dof_projected_joint_forces()).reshape(-1)[IF_L])
                        except Exception: break
                        BAL.append(fb_.round(3).tolist())
                        if fb_.min() >= 0.3 or abs(fb_[0] - fb_[1]) < 0.1: break
                        sg_ = 1.0 if fb_[0] > fb_[1] else -1.0                     # step toward the harder-pressed pad's side
                        Tb_ = hand_T_L().copy(); Tb_[:3, 3] += Tb_[:3, 1]*0.001*sg_; HOLD_L[0] = Tb_; step(int(0.4/DT), TRh); cpoll()
                    HO.setdefault("balance", []).append(BAL)
                qL = qpos_L()[IF_L]; gapL = float((qL[0] + qL[1] - 2*QOFF)*1000); gapE = 2*(gcl_/1000.0 - QOFF)*1000
                try: fL = tn(armL.get_dof_projected_joint_forces()).reshape(-1)[IF_L]
                except Exception: fL = np.zeros(2)
                Li = (np.linalg.inv(hand_T_L()) @ np.c_[sheet_pts(), np.ones(len(Ps_))].T).T[:, :3]
                pin = np.where((np.abs(Li[:, 0]) <= 0.010) & (np.abs(Li[:, 1]) <= (qL[0] - QOFF) + 0.003) & (Li[:, 2] >= TIP - 0.02) & (Li[:, 2] <= TIP + 0.001))[0]
                HO["close"] = dict(gap_mm=round(gapL, 2), gap_empty_mm=round(gapE, 2), f_N=fL.round(3).tolist(), f_open_N=fL0.round(3).tolist(), n_pinched=int(len(pin)), cmax=dict(CMAX))
                P("HANDOVER_CLOSE %s" % json.dumps(HO["close"]))
                # full grip verification before leaving the attempt loop (Codex 12:28 swt60 r2: 1 pt, gap 1.99 vs 1.80, 3 mm follow -7.08 mm ended the run after one try)
                # thresholds as already written in NOTES (>= 2 pts, both finger forces >= 0.3 N, gap >= empty + 0.3 mm, 3 mm follow >= 1.8 mm) plus the hold monitor's pad area >= 10 mm2 and in-hand slip <= 1.2 mm
                qLc_ = qpos_L()[IF_L]; ps0_ = _pad_state(sheet_pts(), TRI, hand_T_L(), float(qLc_[0]), float(qLc_[1]))
                GV = dict(attempt=att_, v=f["v"], bite_mm=f["bite_mm"], off_normal=f["off_normal"], el=f["el"], hd=f["hd"], between_before=HO["between_before_close"], n_pinched=int(len(pin)),
                          gap_mm=round(gapL, 2), gap_empty_mm=round(gapE, 2), f_N=fL.round(3).tolist(), pad_area_mm2=round(float(ps0_["area_mm2"]), 1))
                ok_g = len(pin) >= 2 and min(abs(float(fL[0])), abs(float(fL[1]))) >= 0.3 and gapL >= gapE + 0.3 and ps0_["area_mm2"] >= 10.0
                if FB_FAIL: ok_g = False; GV["fb_fail"] = FB_FAIL
                if ok_g:                                                     # 3 mm follow with the pinch hand; the support hand stays where it is
                    P3 = sheet_pts()[pin].copy(); T3 = hand_T_L(); T3[2, 3] += 0.003; go_L(T3, speed=0.01, settle=0.3, Tr=TRh)
                    Pn3_ = sheet_pts()[pin]; fol = float(np.median(Pn3_[:, 2] - P3[:, 2])*1000)
                    Lb_ = (np.linalg.inv(T3) @ np.c_[Pn3_, np.ones(len(pin))].T).T[:, :3]; La_ = (np.linalg.inv(TLg) @ np.c_[P3, np.ones(len(pin))].T).T[:, :3]
                    slip_ = float(np.median(np.linalg.norm(Lb_ - La_, axis=1))*1000)
                    qLc_ = qpos_L()[IF_L]; ps1_ = _pad_state(sheet_pts(), TRI, hand_T_L(), float(qLc_[0]), float(qLc_[1]))
                    GV.update(follow_mm_of_3=round(fol, 2), slip_in_hand_mm=round(slip_, 2), pad_area_after_mm2=round(float(ps1_["area_mm2"]), 1))
                    ok_g = fol >= 1.8 and slip_ <= 1.2 and ps1_["area_mm2"] >= 10.0
                GV["ok"] = bool(ok_g); HO.setdefault("grip_checks", []).append(GV); P("GRIP_CHECK %s" % json.dumps(GV))
                if ok_g: HO["left_follow_mm_of_3"] = GV["follow_mm_of_3"]; break
                FAILED_C.add((f["v"], f["el"], f["hd"], f["bite_mm"]))
                fingers_L(f["q_open_mm"], 0.6, Tr=TRh); Tb_ = hand_T_L(); Tb_[:3, 3] -= Tb_[:3, 2]*0.10; go_L(Tb_, speed=0.05, settle=0.3, Tr=TRh); cpoll()     # open, back out; the support hand keeps holding (TRh)
                P("handover: grip check failed on v %d (bite %.0f, off %d) -> opened, backed out, next candidate on the same snapshot" % (f["v"], f["bite_mm"], f["off_normal"]))
            except CandReject as cr_:                                       # light arm-arm contact / pinch-arm runaway while the pinch hand moves in -> reject this candidate, keep the support, try the next
                RJ[0] = True; rph_ = HPHASE[0]; HPHASE[0] = "left_reject_backout"           # no further CandReject while backing out (the 20 N full abort stays active)
                TGT_L[:] = qpos_L(); HOLD_L[0] = None; step(int(0.3/DT), TRh)
                try: fcur_ = f
                except NameError: fcur_ = None
                if fcur_ is not None: FAILED_C.add((fcur_["v"], fcur_["el"], fcur_["hd"], None))     # path/collision failure: exclude the whole pose (all bites / openings)
                HO.setdefault("candidate_rejects", []).append(dict(attempt=att_, why=str(cr_), phase=rph_, t=round(NSTEP[0]*DT, 3), v=(fcur_ or {}).get("v")))
                P("handover: candidate rejected during %s (%s) -> frozen, next candidate" % (rph_, cr_))
                if fcur_ is not None:
                    fingers_L(fcur_["q_open_mm"], 0.5, Tr=TRh); HOLD_L[0] = hand_T_L(); Tb_ = hand_T_L(); Tb_[:3, 3] -= Tb_[:3, 2]*0.06
                    go_L(Tb_, speed=0.03, settle=0.3, Tr=TRh)
                RJ[0] = False
                continue
        if not HO.get("grip_checks") or not HO["grip_checks"][-1]["ok"]: ho_end("no_verified_grip_after_attempts", attempts=len(HO.get("grip_checks", [])))
        if not a.direct_pull:                                              # direct pull: the support keeps holding (it neither opens nor moves before the pull)
            # right hand lets go: lower 2 mm steps (x3), then open fingers, then retreat up 60 mm
            REL = []
            _kb = None
            if a.sup_release == "open_back":                                 # support arm near a joint limit (ss_t50: joint-2 margin 0.022 rad): no lowering; open in place, then back out along the hand's own -z (shorter reach)
                fingers(15.0, 0.8); step(int(0.5/DT), hand_T()); REL.append(round(float(np.median(sheet_pts()[pin, 2] - P3[:, 2])*1000), 2))
                # retreat direction the near-limit arm can actually track (swrev r1: -z_hand needed +q2 at a 0.038 rad margin -> 21 mm tracking error): pick the candidate whose
                # least-squares joint motion DEcreases joint 2 the most (away from its limit)
                Th_ = hand_T(); Jv_ = jac()[:3]; _b = tn(arm.get_link_transforms()).reshape(-1, 7)[0][:3]; _tb = _b - Th_[:3, 3]; _tb[2] = 0; _tb /= max(1e-9, np.linalg.norm(_tb))
                _cands = {"-z_hand": -Th_[:3, 2], "up": np.array([0, 0, 1.0]), "up_back": (np.array([0, 0, 1.0]) - Th_[:3, 2])/np.linalg.norm(np.array([0, 0, 1.0]) - Th_[:3, 2]), "to_base": _tb, "out": out_/max(1e-9, np.linalg.norm(out_))}
                _dq2 = {k_: float((np.linalg.pinv(Jv_) @ v_)[1]) for k_, v_ in _cands.items()}
                _kb = min(_dq2, key=_dq2.get); REL.append(dict(retreat=_kb, dq2_per_m={k_: round(v_, 2) for k_, v_ in _dq2.items()}))
                if a.sup_lock2:                                              # fr3c_r14: even the least-dq2 Cartesian retreat could not be tracked (23 mm at a 0.029 rad joint-2 margin) -> joint-2-LOCKED retreat:
                    def _lock_move(dp_, n_):                                 # integrate the joint targets of the other six joints only (pinv of J without the joint-2 column), small steps
                        for _i in range(n_):
                            Jl_ = jac()[:3].copy(); Jl_[:, 1] = 0.0; dq_ = np.linalg.pinv(Jl_) @ (dp_/n_)
                            TGT[IA] = np.clip(TGT[IA] + np.clip(dq_, -0.004, 0.004), QLO + 0.02, QHI - 0.02); step(2)
                        step(int(0.3/DT)); cpoll()
                    T0r_ = hand_T()[:3, 3].copy(); LOCK = []
                    LEGS_ = ((("down", np.array([0, 0, -a.sup_park_down])),) if a.sup_park_down > 0 else
                             (("down", np.array([0, 0, -0.015])), ("out", out_*0.040), ("up", np.array([0, 0, 0.08]))))   # fr3c_r41: the 'out' leg drove a support finger into the +x wall (817 N) -> park straight down in the gap under the raised edge
                    for nm_, dp_ in LEGS_:
                        Ts_ = hand_T()[:3, 3].copy(); _lock_move(dp_, 120); LOCK.append(dict(leg=nm_, moved_mm=((hand_T()[:3, 3] - Ts_)*1000).round(1).tolist(), q2_margin=round(float(QHI[1] - qpos()[IA][1]), 3)))
                    REL.append(dict(locked_retreat=LOCK)); _kb = None
                else:
                    T_ = hand_T(); T_[:3, 3] += _cands[_kb]*0.030; go(T_, speed=0.005, settle=0.5); cpoll()
            else:
                for k_ in range(6):                                          # hand the load over gently: 1 mm steps, 0.5 s settle
                    T_ = hand_T(); T_[2, 3] -= 0.001; go(T_, speed=0.005, settle=0.5); cpoll(); REL.append(round(float(np.median(sheet_pts()[pin, 2] - P3[:, 2])*1000), 2))
                fingers(15.0, 0.5); T_ = hand_T(); T_[:3, 3] += out_*0.020; go(T_, speed=0.01, settle=0.3); cpoll()      # back out the way the tip went in (outward), then up slowly
            REL.append(dict(after_out_mm=round(float(np.median(sheet_pts()[pin, 2] - P3[:, 2])*1000), 2)))
            if a.sup_release == "open_back" and _kb is not None:             # continue along the trackable retreat direction instead of straight up
                for _k in range(2): T_ = hand_T(); T_[:3, 3] += _cands[_kb]*0.030; go(T_, speed=0.01, settle=0.3); cpoll()
            elif a.sup_release == "open_back":
                pass                                                         # joint-2-locked retreat already went down, out and up
            else:
                T_ = hand_T(); T_[2, 3] += 0.06; go(T_, speed=0.02, settle=0.5); cpoll()
            HO["right_release_follow_trace_mm"] = REL
            Lr = (np.linalg.inv(hand_T()) @ np.c_[sheet_pts(), np.ones(len(Ps_))].T).T[:, :3]
            HO["right_still_touching_sheet"] = int(((np.abs(Lr[:, 0]) <= 0.02) & (np.abs(Lr[:, 1]) <= 0.03) & (Lr[:, 2] >= TIP - 0.03) & (Lr[:, 2] <= TIP + 0.004)).sum())
        # left trial lifts 5 / 10 mm, hold 1 s each
        def lpad():                                                     # current sheet between the LEFT pads (area of subdivided triangles), not the vertices pinched at close
            qL_ = qpos_L()[IF_L]; return _pad_state(sheet_pts(), TRI, hand_T_L(), float(qL_[0]), float(qL_[1]))
        MON = dict(slow=0)
        def lstep(dz_, dxy_=None, tag_=""):                             # move the left hand a small step, re-read the pad and the step follow; returns False on loss
            s0 = lpad(); P0_ = sheet_pts().copy(); T_ = hand_T_L().copy(); T_[2, 3] += dz_
            if dxy_ is not None: T_[:3, 3] += dxy_
            go_L(T_, speed=0.01, settle=0.15); cpoll(); s1 = lpad()
            com = [v for v in s1["vin"] if v in s0["vin"]]; hand_dz = dz_*1000
            fol = float(np.median(sheet_pts()[com, 2] - P0_[com, 2])*1000) if com else 0.0
            MON.setdefault("trace", []).append(dict(tag=tag_, area_mm2=s1["area_mm2"], n_vert=s1["n_vert"], gap_mm=s1["gap_mm"], step_follow_mm=round(fol, 2), hand_dz_mm=round(hand_dz, 2)))
            MON["slow"] = MON["slow"] + 1 if (hand_dz > 0.5 and fol < 0.5*hand_dz) else 0
            return s1["area_mm2"] >= 10.0 and MON["slow"] < 3
        if a.direct_pull:                                                  # user 2026-12-24: pull the WHOLE sheet straight up with the pinching arm right after the verified grip; support stays put
            TSUP = hand_T(); flap_ids_ = FG.flap_ids(); Tp0 = hand_T_L(); refp_ = (sheet_pts()[pin] - Tp0[:3, 3]) @ Tp0[:3, :3]; gq_ = gcl_; PULL = []; slowc = 0; taut = False; lostp = None
            def tipS(): T_ = hand_T(); return T_[:3, 3] + T_[:3, 2]*TIP
            def psample(up_mm, tag_):
                Th_ = hand_T_L(); Pn_ = sheet_pts(); sl_ = (Pn_[pin] - Th_[:3, 3]) @ Th_[:3, :3] - refp_; s_ = lpad()
                try: fq_ = np.abs(tn(armL.get_dof_projected_joint_forces()).reshape(-1)[IF_L])
                except Exception: fq_ = np.zeros(2)
                return dict(tag=tag_, up_mm=up_mm, slip_mm=round(float(np.linalg.norm(np.median(sl_, axis=0)))*1000, 2), f_N=fq_.round(3).tolist(), gap_mm=s_["gap_mm"], pad_area_mm2=s_["area_mm2"],
                            edge_rise_mm=round(float((Pn_[vt, 2] - _Pp[vt, 2])*1000), 1), flap_rise_med_mm=round(float(np.median(Pn_[flap_ids_, 2] - _Pp[flap_ids_, 2])*1000), 1),
                            sheet_to_support_mm=round(float(np.linalg.norm(Pn_ - tipS(), axis=1).min())*1000, 1), exposure=round(mug_vis(Pn_), 1),
                            mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1), cmax={k: round(v, 1) for k, v in CMAX.items() if v > 0.5})
            up_ = 0.0; k_ = 0; prev_ = psample(0.0, "start"); PULL.append(prev_)
            for goal_ in (10, 30, 50, 100, 150):
                while up_ < goal_ - 1e-6:
                    spd_ = min(0.02, 0.004 + 0.002*k_); k_ += 1                     # smooth acceleration, 2 mm steps
                    T_ = hand_T_L().copy(); T_[:3, :3] = Tp0[:3, :3]; T_[2, 3] = Tp0[2, 3] + (up_ + 2.0)/1000.0; T_[:2, 3] = Tp0[:2, 3]
                    go_L(T_, speed=spd_, settle=0.1, Tr=TSUP); cpoll(); up_ += 2.0
                    cur_ = psample(up_, "step")
                    if cur_["pad_area_mm2"] < 10.0 or cur_["slip_mm"] > 8.0: lostp = cur_; break
                    if cur_["slip_mm"] - prev_["slip_mm"] > 0.8 and gq_ > 5.9:      # slipping: firm up within the drive's own limit (close target toward the finger stop)
                        gq_ = max(5.84, gq_ - 0.2); fingers_L(gq_, 0.3, Tr=TSUP); cur_["regrip_close_mm"] = gq_
                    stepfol_ = cur_["edge_rise_mm"] - prev_["edge_rise_mm"]
                    slowc = slowc + 1 if stepfol_ < 0.6 else 0                      # hand rises 2 mm, edge follows < 0.6 mm three times running -> held by the fold: taut
                    if up_ % 10 == 0 or slowc: PULL.append(cur_)
                    prev_ = cur_
                    if slowc >= 3 and up_ >= 30: taut = True; break
                if lostp is not None or taut: break
                if goal_ == 50:
                    H2_ = []
                    for h_ in range(4): step(int(0.5/DT), TSUP); H2_.append(psample(up_, "hold_50"))
                    HO["hold_at_50mm"] = H2_
                    if H2_[-1]["pad_area_mm2"] < 10.0: lostp = H2_[-1]; break
                    if H2_[-1]["sheet_to_support_mm"] > 10.0:                        # the sheet has left the support: open the support in place (no motion -> no collisions)
                        fingers(30.0, 0.6); HO["support_opened_at_mm"] = up_
            HO["direct_pull"] = PULL; HO["direct_pull_end"] = dict(up_mm=up_, taut=taut, lost=lostp, close_mm=gq_)
            P("DIRECT_PULL %s" % json.dumps(HO["direct_pull_end"], default=float))
            if lostp is not None:
                fingers_L(40.0, 0.5, Tr=TSUP); ho_end("lost_on_direct_pull", cmax=dict(CMAX))        # a slip before release is a failure, never an opening
            if "support_opened_at_mm" not in HO: fingers(30.0, 0.6); HO["support_opened_at_mm"] = up_
            TLF = [dict(direct_pull_up_mm=up_)]
        else:
            TLF = []; TL0 = hand_T_L()
            for k_ in range(5):                                             # 2 mm steps to 10 mm, monitored
                if not lstep(0.002, tag_="trial"):
                    TLF.append(dict(lost_at_mm=2*(k_ + 1))); HO["left_trial_lifts"] = TLF; HO["hold_monitor"] = MON["trace"][-6:]
                    fingers_L(40.0, 0.5, Tr=hand_T()); ho_end("left_lost_on_trial_lift", cmax=dict(CMAX))      # unload first, then end the stage (never counted as an opening)
                if k_ in (1, 4): step(int(1.0/DT), hand_T()); s_ = lpad(); TLF.append(dict(lift_mm=2*(k_ + 1), area_mm2=s_["area_mm2"], gap_mm=s_["gap_mm"]))
        HO["left_trial_lifts"] = TLF; HO["hold_monitor"] = MON["trace"]; HO["mug_move_mm"] = round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1)
        if not a.ho_open: ho_end("left_holding_after_trial_lifts", cmax=dict(CMAX))
        # ---- open the flap: carry the pinch on an arc about the j35 hinge (top of the -x wall), lay it over the wall, release
        Gq_ = Gl; kfq = max(1, a.refine); flap_ids = FG.flap_ids()
        P_wrap = _Pp.copy()                                                # the settled wrapped state before any arm motion
        TL1 = hand_T_L(); pin_c = TL1[:3, 3] + TL1[:3, 2]*TIP
        fold_rows = np.concatenate([FG.line_ids(l_) for l_ in FG.fold])           # measured fold line of this flap (where it wraps the mug side)
        fold_all = P_wrap[fold_rows]; ehat_ = fold_all[-1] - fold_all[0]; ehat_[2] = 0; ehat_ /= np.linalg.norm(ehat_)          # fold line direction (horizontal)
        near_ = fold_rows[np.abs((P_wrap[fold_rows] - pin_c) @ ehat_) < 0.03]; fold_ = P_wrap[near_ if len(near_) else fold_rows].mean(0)
        uo_ = fold_ - pin_c; uo_[2] = 0; uo_ -= ehat_*(uo_ @ ehat_); uo_ /= np.linalg.norm(uo_)                                     # horizontal, from the pinch toward the fold (= outward over the wall)
        piv = fold_ + ehat_*((pin_c - fold_) @ ehat_); HO["hinge"] = piv.round(4).tolist(); r0 = pin_c - piv
        R0 = math.hypot(r0 @ uo_, r0[2])*a.ho_arc_r
        th0 = math.atan2(r0[2], -(r0 @ uo_)); ARC = []; lost = None                 # angle measured from the inward horizontal (pinch side) toward up and over
        if a.fb_peel:                                                    # closed-loop peel: live hinge + radius 2 mm inside the measured fold-to-pinch distance (unload), 3 deg steps, slip/area watched each step
            from codex_feedback import patch_slip
            T_s = hand_T_L(); ref_ = (sheet_pts()[pin] - T_s[:3, 3]) @ T_s[:3, :3]; slip_prev = np.zeros(3); th = th0; dth = math.radians(3.0); fails = 0
            while math.degrees(th) < a.ho_arc_deg and len(ARC) < 120:
                Pl_ = sheet_pts(); Th_ = hand_T_L(); pc_ = Th_[:3, 3] + Th_[:3, 2]*TIP
                fl_ = Pl_[near_ if len(near_) else fold_rows].mean(0); pv_ = fl_ + ehat_*((pc_ - fl_) @ ehat_)
                rr_ = pc_ - pv_; Rl_ = math.hypot(rr_ @ uo_, rr_[2]); Rc_ = max(0.02, Rl_ - 0.002)
                thn = th + dth; tgt = pv_ - uo_*Rc_*math.cos(thn) + np.array([0, 0, Rc_*math.sin(thn)]); T_ = Th_.copy(); T_[:3, 3] = tgt - T_[:3, 2]*TIP
                e_ = go_L(T_, speed=0.01, settle=0.15); cpoll()
                if CMAX["L"] > 20.0: ho_end("left_hard_contact_on_arc", arc=ARC, cmax=dict(CMAX))
                sl_ = patch_slip(sheet_pts(), pin, hand_T_L(), ref_); dsl_ = float(np.linalg.norm(sl_ - slip_prev)); s_ = lpad()
                row_ = dict(deg=round(math.degrees(thn), 1), R_live_mm=round(Rl_*1000, 1), ik=[round(e_[0], 1), round(e_[1], 1)], pad_area_mm2=s_["area_mm2"], gap_mm=s_["gap_mm"],
                            slip_mm=round(float(np.linalg.norm(sl_))*1000, 2), step_slip_mm=round(dsl_*1000, 2), exposure=round(mug_vis(sheet_pts()), 1))
                if s_["area_mm2"] < 10.0 or dsl_ > 0.0015 or e_[0] > 15:                         # unstable: stop, back off half a step, settle, re-check
                    T_b = hand_T_L().copy(); tb_ = pv_ - uo_*Rc_*math.cos(th + dth*0.5) + np.array([0, 0, Rc_*math.sin(th + dth*0.5)]); T_b[:3, 3] = tb_ - T_b[:3, 2]*TIP
                    go_L(T_b, speed=0.005, settle=0.4); cpoll(); s2_ = lpad(); sl2_ = patch_slip(sheet_pts(), pin, hand_T_L(), ref_)
                    row_["recover"] = dict(area_mm2=s2_["area_mm2"], slip_mm=round(float(np.linalg.norm(sl2_))*1000, 2)); ARC.append(row_)
                    if s2_["area_mm2"] >= 10.0 and float(np.linalg.norm(sl2_ - sl_)) < 0.0005:
                        fails += 1; th = th + dth*0.5; dth = max(math.radians(1.0), dth*0.5); slip_prev = sl2_
                        if fails <= 2: continue
                    lost = row_; break
                ARC.append(row_); th = thn; slip_prev = sl_
                if dth < math.radians(3.0) and dsl_ < 0.0005: dth = min(math.radians(3.0), dth*1.5)         # stable again: grow the step back
            HO["arc_mode"] = "feedback"
        for k_ in (range(1, 400) if not a.fb_peel else []):
            th = th0 + math.radians(5.0)*k_
            if math.degrees(th) > a.ho_arc_deg: break
            tgt = piv - uo_*R0*math.cos(th) + np.array([0, 0, R0*math.sin(th)]); T_ = hand_T_L().copy(); T_[:3, 3] = tgt - T_[:3, 2]*TIP
            e_ = go_L(T_, speed=0.02, settle=0.2); cpoll()
            s_ = lpad(); held_ = s_["area_mm2"]
            ARC.append(dict(deg=round(math.degrees(th), 1), ik=[round(e_[0], 1), round(e_[1], 1)], pad_area_mm2=held_, gap_mm=s_["gap_mm"], exposure=round(mug_vis(sheet_pts()), 1)))
            if held_ < 10.0: lost = ARC[-1]; break
            if e_[0] > 15: lost = dict(ik_fail=ARC[-1]); break
            if CMAX["L"] > 20.0: ho_end("left_hard_contact_on_arc", arc=ARC, cmax=dict(CMAX))
        HO["arc"] = ARC if a.fb_peel else ARC[::3] + ARC[-1:]; HO["arc_lost"] = lost
        # over the wall lip (offline replay: the arc past ~100 deg runs into the -x lid): up 40 mm, out 60 mm toward -x above the lid, lower to lay_z
        LIP = []
        if lost is None:
            for dp_ in (np.array([0, 0, 0.04]), uo_*0.06):
                T_ = hand_T_L().copy(); T_[:3, 3] += dp_; e_ = go_L(T_, speed=0.02, settle=0.3); cpoll()
                held_ = lpad()["area_mm2"]
                LIP.append(dict(step=dp_.round(3).tolist(), ik=[round(e_[0], 1), round(e_[1], 1)], pad_area_mm2=held_, exposure=round(mug_vis(sheet_pts()), 1)))
                if held_ < 10.0: lost = LIP[-1]; break
                if CMAX["L"] > 20.0: ho_end("left_hard_contact_over_lip", lip=LIP, cmax=dict(CMAX))
            T_ = hand_T_L().copy(); tipz_ = T_[2, 3] + T_[2, 2]*TIP; T_[2, 3] += a.ho_lay_z - tipz_; go_L(T_, speed=0.02, settle=0.3); cpoll()
        HO["over_lip"] = LIP
        held_before_release = lpad()["area_mm2"]; HO["pad_area_before_release_mm2"] = held_before_release
        if lost is not None or held_before_release < 10.0:
            ho_end("lost_before_release", cmax=dict(CMAX))                 # slipped during the arc / over-lip / laying: a failure, not a springback measurement
        P_rel = sheet_pts().copy(); open_rel = np.linalg.norm(P_rel[flap_ids] - P_wrap[flap_ids], axis=1)
        t_rel = NSTEP[0]*DT; SB = []; HOLD_L[0] = hand_T_L()               # release clock starts as the fingers start to open
        TLr = hand_T_L(); TLu = TLr.copy(); TLu[2, 3] += 0.08; q0L = TGT_L[IF_L].copy()
        def sb_sample(tt_):
            Pn_ = sheet_pts(); back = open_rel - np.linalg.norm(Pn_[flap_ids] - P_wrap[flap_ids], axis=1)
            return dict(t=round(tt_, 2), back_ratio=round(float(np.median(back)/max(1e-6, np.median(open_rel))), 3), exposure=round(mug_vis(Pn_), 1),
                        mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1))
        nT = int(3.0/DT)
        for k_ in range(1, nT + 1):
            tt_ = k_*DT
            if tt_ <= 0.6: TGT_L[IF_L] = q0L + (0.040 - q0L)*min(1.0, tt_/0.6)                 # fingers open over 0.6 s
            elif tt_ <= 2.2:                                                                      # then retreat up 80 mm over 1.6 s
                u_ = (tt_ - 0.6)/1.6; Td_ = TLr.copy(); Td_[2, 3] += 0.08*u_; HOLD_L[0] = Td_
            step(1, hand_T())
            if k_ % int(0.05/DT) == 0: SB.append(sb_sample(tt_))
        pick = lambda t_: min(SB, key=lambda r: abs(r["t"] - t_))
        HO["release"] = dict(open_at_release_mm=round(float(np.median(open_rel))*1000, 1), back_at=dict(t0_1=pick(0.1), t0_5=pick(0.5), t1=pick(1.0), t3=pick(3.0)),
                             peak_back_ratio=max(r["back_ratio"] for r in SB), trace=SB[::4], cmax=dict(CMAX), flap_cover_after=flap_cover())
        np.savez_compressed(os.path.splitext(OUTP)[0] + TAG + "_open.npz", P_wrap=P_wrap, P_rel=P_rel, P_end=sheet_pts(), tri=TRI)
        ho_end("opened_and_released", cmax=dict(CMAX))
    if a.lift_post_in > 0:
        for kk in range(int(a.lift_post_in/0.005)):
            go(hand_pose_for_tip(p0 - out_*(a.lift_out + a.lift_in + 0.005*(kk + 1)) + np.array([0, 0, a.lift_up]), RdL), speed=0.01, settle=0.3)
        step(int(1.0/DT), hand_T()); Pc = sheet_pts().copy()
    if a.lift_regrip > 0:
        Th_ = hand_T(); fingers(a.lift_regrip, 1.0); step(int(0.5/DT), Th_); Po_ = sheet_pts().copy()
        fingers(a.g_close, 1.5); step(int(0.5/DT), Th_); Pg_ = sheet_pts().copy(); qg_ = qpos()[IF]*1000
        gap_ = float((qpos()[IF[0]] + qpos()[IF[1]] - 2*QOFF)*1000); gap_e = 2*(a.g_close/1000.0 - QOFF)*1000
        Lh_ = (np.linalg.inv(hand_T()) @ np.c_[Pg_, np.ones(len(Pg_))].T).T[:, :3]; face_ = qpos()[IF[0]] - QOFF
        betw = int(((np.abs(Lh_[:, 0]) <= 0.010) & (np.abs(Lh_[:, 1]) <= face_ + 0.003) & (Lh_[:, 2] >= TIP - 0.04) & (Lh_[:, 2] <= TIP + 0.002)).sum())
        T2_ = hand_T(); T2_[2, 3] += 0.010; go(T2_, speed=0.01, settle=0.5); Pf_ = sheet_pts().copy()
        edge_ids_ = np.arange(jl*Gl + max(il - 3, 0), jl*Gl + min(il + 4, Gl)); fol = float(np.median(Pf_[edge_ids_, 2] - Pg_[edge_ids_, 2])*1000)
        RG = dict(open_mm=a.lift_regrip, q_closed_mm=qg_.round(2).tolist(), gap_mm=round(gap_, 2), gap_empty_mm=round(gap_e, 2), n_between=betw, edge_follow_of_10mm=round(fol, 1),
                  mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1))
        P("LIFT_REGRIP %s" % json.dumps(RG)); Pc = Pf_
    tipw = hand_T()[:3, 3] + hand_T()[:3, 2]*TIP; prof = [Pc[(jl + (-dj if fl_ == "j35" else dj))*Gl + il] for dj in range(10)]
    hang = [dict(row=dj, out_of_tip_mm=round(float((prof[dj] - tipw) @ out_)*1000, 1), below_tip_mm=round(float((tipw[2] - prof[dj][2]))*1000, 1)) for dj in range(10)]
    P("LIFT_PROFILE %s" % json.dumps(hang))
    edge_ids = np.array([FG.idx(jl, k) for k in range(max(il - 3, 0), min(il + 4, Gl))])
    LE = dict(v=vl, ik=[eL1, eL2, eL3, eL4], edge_rise_after_lift_mm=round(float(np.median(Pc[edge_ids, 2] - _Pp[edge_ids, 2])*1000), 1),
              v_rise_mm=round(float((Pc[vl, 2] - _Pp[vl, 2])*1000), 1), v_moved_by_slide_mm=round(float(np.linalg.norm(Pb[vl] - Pa[vl])*1000), 1), v_drop_on_descent_mm=round(float((_Pp[vl, 2] - Pa[vl, 2])*1000), 1),
              mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1), exposure=round(mug_vis(Pc), 1))
    P("LIFT_RESULT %s" % json.dumps(LE)); json.dump(LE, open(os.path.splitext(OUTP)[0] + "_lift.json", "w"))
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_lift.npz", P_desc=Pa, P_before=_Pp, P_under=Pb, P_lifted=Pc, tri=TRI)
if a.float_grip:
    # ======================= free-floating gripper test (no FR3 kinematics); only joint drives move it; the sheet is touched only by contact
    fgv = sv.create_articulation_view(FGP + "/anchor"); FDOF = [p_.split("/")[-1] for p_ in fgv.dof_paths[0]]; FLNK = [p_.split("/")[-1] for p_ in fgv.link_paths[0]]
    J6 = [FDOF.index("j_" + n_) for n_ in ("px", "py", "pz", "rz", "ry", "hand")]; JF = [FDOF.index("j_lf"), FDOF.index("j_rf")]
    LH, LLF, LRF = FLNK.index("hand"), FLNK.index("lf"), FLNK.index("rf")
    FT = tn(fgv.get_dof_positions()).reshape(-1).copy(); FT[JF] = [0.040, -0.040] if not a.fg_state else FT[JF]
    P("FLOAT dofs %s links %s" % (FDOF, FLNK))
    G2 = [None]
    def fpush():
        fgv.set_dof_position_targets(tt(FT[None]), I0)
        if G2[0] is not None: G2[0].push()
    def fstep(n=1):
        for _ in range(n): fpush(); step(1)
    def fT(link=None):
        tr = tn(fgv.get_link_transforms()).reshape(-1, 7)[LH if link is None else link]; T = np.eye(4); T[:3, :3] = quat_to_R(tr[3:]); T[:3, 3] = tr[:3]; return T
    def fq(): q_ = tn(fgv.get_dof_positions()).reshape(-1); return np.array([q_[JF[0]], -q_[JF[1]]])          # both as positive finger openings (scene convention)
    def ff():
        try: f_ = tn(fgv.get_dof_projected_joint_forces()).reshape(-1); return np.array([f_[JF[0]], f_[JF[1]]])
        except Exception: return np.zeros(2)
    def pose_to_q(T):
        R_ = T[:3, :3]; b_ = math.asin(max(-1.0, min(1.0, -R_[2, 0]))); a_ = math.atan2(R_[1, 0], R_[0, 0]); c_ = math.atan2(R_[2, 1], R_[2, 2])
        q_ = np.r_[T[:3, 3] - FG_ANCHOR, a_, b_, c_]
        for i_ in (3, 5): q_[i_] += 2*math.pi*round((FT[J6][i_] - q_[i_])/(2*math.pi))            # stay on the branch nearest the current command (no 2 pi jumps)
        return q_
    CMD = [fT()]
    if a.fg_state:                                                        # fgs_u1/u2: the dof read-back before the first step was stale (zeros) -> the drive pulled gripper 1 back to its anchor
        FT[J6] = pose_to_q(_Tg1); FT[JF] = [float(_pk0["q_open_mm"])/1000.0, -float(_pk0["q_open_mm"])/1000.0]; CMD[0] = _Tg1.copy()       # (sweeping through the sheet); command the placed pose explicitly
        # fgs_place_diag: joint positions written before the first step are not applied (g1 79 mm / g2 180 mm off after step 1; the drives then dragged both through the sheet).
        # Setup (before the experiment): let the drives bring both grippers onto their poses, THEN restore the saved sheet state with zero velocity; nothing is moved during the experiment.
        _v2s = sv.create_articulation_view("/World/FloatGrip2/anchor"); _L2s = [p_.split("/")[-1] for p_ in _v2s.link_paths[0]].index("hand")
        _e1 = _e2 = 9.0
        for k_ in range(int(3.0/DT)):
            fstep(1); _e1 = float(np.linalg.norm(fT()[:3, 3] - _Tg1[:3, 3])); _e2 = float(np.linalg.norm(tn(_v2s.get_link_transforms()).reshape(-1, 7)[_L2s][:3] - _FS0["TR"][:3, 3]))
            if _e1 < 0.0005 and _e2 < 0.0005 and k_ > 10: break
        _ks = k_ + 1
        def _ovl(X_):                                                     # saved sheet points inside each finger / hand hull of both grippers (hull = convex hull of the collision mesh)
            from scipy.spatial import ConvexHull as _CHo
            out_ = {}
            for gn_, vw_ in (("g1", fgv), ("g2", _v2s)):
                Ln_ = [p_.split("/")[-1] for p_ in vw_.link_paths[0]]; Tl_ = tn(vw_.get_link_transforms()).reshape(-1, 7)
                left, right = (_pull_lm, _pull_rm) if gn_ == "g1" else (_lm, _rm)
                for nm_, mm_ in (("lf", left), ("rf", right)):
                    E_ = _CHo(np.vstack([m_[0] for m_ in mm_]) + np.array([0, 0, 0.0584])).equations; tr_ = Tl_[Ln_.index(nm_)]; R2_ = quat_to_R(tr_[3:])
                    sd_ = ((X_ - tr_[:3]) @ R2_ @ E_[:, :3].T + E_[:, 3]).max(1); out_[gn_ + "_" + nm_] = [int((sd_ < 0).sum()), round(float(sd_.min())*1000, 1)]
                out_[gn_ + "_lf_pos_in_hand_mm"] = ((Tl_[Ln_.index("lf")][:3] - Tl_[Ln_.index("hand")][:3]) @ quat_to_R(Tl_[Ln_.index("hand")][3:])*1000).round(1).tolist()
            return out_
        P("FG_STATE overlap of the saved sheet with the placed grippers (n inside, deepest mm): %s" % json.dumps(_ovl(_IP_LATE)))
        _vs0 = int(_FS0["v"]); _rz = []
        for k_ in range(int(0.5/DT)):
            fstep(1)
            if k_ < 5 or k_ % int(0.1/DT) == 0: _rz.append(round(float((sheet_pts()[_vs0, 2] - _FS0["P_before"][_vs0, 2])*1000), 1))
        P("FG_STATE setup: grippers on pose after %d steps (g1 %.2f mm, g2 %.2f mm); support-edge rise over the next 0.5 s %s mm (saved state %.1f)" % (_ks, _e1*1000, _e2*1000, _rz,
          (_FS0["P"][_vs0, 2] - _FS0["P_before"][_vs0, 2])*1000))
        if a.fg_diag:                                                     # placement diagnostic: per-step gripper pose errors and the support-edge rise, then stop
            _v2d = sv.create_articulation_view("/World/FloatGrip2/anchor"); _L2 = [p_.split("/")[-1] for p_ in _v2d.link_paths[0]].index("hand"); _vs = int(_FS0["v"]); _Pb = _FS0["P_before"]
            def _g2p(): return tn(_v2d.get_link_transforms()).reshape(-1, 7)[_L2][:3]
            P("PLACE_DIAG before step: g1 %.2f mm g2 %.2f mm rise %.1f q1 %s q2 %s" % (np.linalg.norm(fT()[:3, 3] - _Tg1[:3, 3])*1000, np.linalg.norm(_g2p() - _FS0["TR"][:3, 3])*1000,
              (sheet_pts()[_vs, 2] - _Pb[_vs, 2])*1000, np.round(tn(fgv.get_dof_positions()).reshape(-1), 4).tolist(), np.round(tn(_v2d.get_dof_positions()).reshape(-1), 4).tolist()))
            for k_ in range(60):
                fstep(1)
                if k_ < 10 or k_ % 10 == 9:
                    P("PLACE_DIAG step %d: g1 %.2f mm g2 %.2f mm rise %.1f sheet-max-move %.1f mm" % (k_ + 1, np.linalg.norm(fT()[:3, 3] - _Tg1[:3, 3])*1000, np.linalg.norm(_g2p() - _FS0["TR"][:3, 3])*1000,
                      (sheet_pts()[_vs, 2] - _Pb[_vs, 2])*1000, float(np.linalg.norm(sheet_pts() - _IP_LATE, axis=1).max())*1000 if "_IP_LATE" in dir() and _IP_LATE is not None else -1))
            LOG.close(); app.close(); sys.exit(0)
    def fgo(T1, v=0.03, w=math.radians(30), settle=0.2):
        from scipy.spatial.transform import Rotation as _R, Slerp as _S
        T0 = CMD[0]; d_ = np.linalg.norm(T1[:3, 3] - T0[:3, 3]); ang_ = np.linalg.norm(_R.from_matrix(T1[:3, :3] @ T0[:3, :3].T).as_rotvec())
        n_ = max(1, int(math.ceil(max(d_/v, ang_/w)/DT))); sl_ = _S([0, 1], _R.from_matrix(np.stack([T0[:3, :3], T1[:3, :3]])))
        for k_ in range(1, n_ + 1):
            u_ = k_/n_; u_ = u_*u_*(3 - 2*u_); Td_ = np.eye(4); Td_[:3, 3] = (1 - u_)*T0[:3, 3] + u_*T1[:3, 3]; Td_[:3, :3] = sl_([u_]).as_matrix()[0]
            FT[J6] = pose_to_q(Td_); fstep(1)
        CMD[0] = T1.copy(); fstep(int(settle/DT)); Ta_ = fT()
        return float(np.linalg.norm(Ta_[:3, 3] - T1[:3, 3])*1000), float(np.degrees(np.linalg.norm(rot_err(T1[:3, :3], Ta_[:3, :3]))))
    def go_both(T1, T2, v=0.02, w=math.radians(20), settle=0.1):          # pinch + second pinch move as one (no relative drift between the two holds)
        from scipy.spatial.transform import Rotation as _R, Slerp as _S
        g2_ = G2[0]; A0, B0 = CMD[0], g2_.CMD; d_ = max(np.linalg.norm(T1[:3, 3] - A0[:3, 3]), np.linalg.norm(T2[:3, 3] - B0[:3, 3]))
        ang_ = max(np.linalg.norm(_R.from_matrix(T1[:3, :3] @ A0[:3, :3].T).as_rotvec()), np.linalg.norm(_R.from_matrix(T2[:3, :3] @ B0[:3, :3].T).as_rotvec()))
        n_ = max(1, int(math.ceil(max(d_/v, ang_/w)/DT))); sA = _S([0, 1], _R.from_matrix(np.stack([A0[:3, :3], T1[:3, :3]]))); sB = _S([0, 1], _R.from_matrix(np.stack([B0[:3, :3], T2[:3, :3]])))
        for k_ in range(1, n_ + 1):
            u_ = k_/n_; u_ = u_*u_*(3 - 2*u_)
            Ta_ = np.eye(4); Ta_[:3, 3] = (1 - u_)*A0[:3, 3] + u_*T1[:3, 3]; Ta_[:3, :3] = sA([u_]).as_matrix()[0]
            Tb_ = np.eye(4); Tb_[:3, 3] = (1 - u_)*B0[:3, 3] + u_*T2[:3, 3]; Tb_[:3, :3] = sB([u_]).as_matrix()[0]
            FT[J6] = pose_to_q(Ta_); g2_.FT[g2_.J6] = g2_.p2q(Tb_); fstep(1)
        CMD[0] = T1.copy(); g2_.CMD = T2.copy(); fstep(int(settle/DT))
        return float(np.linalg.norm(fT()[:3, 3] - T1[:3, 3])*1000), float(np.linalg.norm(g2_.T()[:3, 3] - T2[:3, 3])*1000)
    def fingers_to(q_mm, dur):
        q0_ = FT[JF].copy(); qt_ = np.array([q_mm/1000.0, -q_mm/1000.0]); n_ = max(1, int(dur/DT))
        for k_ in range(1, n_ + 1): FT[JF] = q0_ + (qt_ - q0_)*k_/n_; fstep(1)
    class _FG2:                                                          # second free gripper (support role): same model, its own joint drives and smooth speed-limited targets
        def __init__(self, path, anchor):
            self.v = sv.create_articulation_view(path + "/anchor"); D_ = [p_.split("/")[-1] for p_ in self.v.dof_paths[0]]; L_ = [p_.split("/")[-1] for p_ in self.v.link_paths[0]]
            self.J6 = [D_.index("j_" + n_) for n_ in ("px", "py", "pz", "rz", "ry", "hand")]; self.JF = [D_.index("j_lf"), D_.index("j_rf")]; self.LH = L_.index("hand")
            self.FT = tn(self.v.get_dof_positions()).reshape(-1).copy(); self.FT[self.JF] = [0.040, -0.040] if not a.fg_state else self.FT[self.JF]; self.anchor = anchor; self.CMD = None
        def push(self): self.v.set_dof_position_targets(tt(self.FT[None]), I0)
        def T(self):
            tr = tn(self.v.get_link_transforms()).reshape(-1, 7)[self.LH]; T_ = np.eye(4); T_[:3, :3] = quat_to_R(tr[3:]); T_[:3, 3] = tr[:3]; return T_
        def q(self): q_ = tn(self.v.get_dof_positions()).reshape(-1); return np.array([q_[self.JF[0]], -q_[self.JF[1]]])
        def p2q(self, T):
            R_ = T[:3, :3]; b_ = math.asin(max(-1.0, min(1.0, -R_[2, 0]))); a_ = math.atan2(R_[1, 0], R_[0, 0]); c_ = math.atan2(R_[2, 1], R_[2, 2])
            q_ = np.r_[T[:3, 3] - self.anchor, a_, b_, c_]
            for i_ in (3, 5): q_[i_] += 2*math.pi*round((self.FT[self.J6][i_] - q_[i_])/(2*math.pi))
            return q_
        def go(self, T1, v=0.03, w=math.radians(30), settle=0.2):
            from scipy.spatial.transform import Rotation as _R, Slerp as _S
            if self.CMD is None: self.CMD = self.T()
            T0 = self.CMD; d_ = np.linalg.norm(T1[:3, 3] - T0[:3, 3]); ang_ = np.linalg.norm(_R.from_matrix(T1[:3, :3] @ T0[:3, :3].T).as_rotvec())
            n_ = max(1, int(math.ceil(max(d_/v, ang_/w)/DT))); sl_ = _S([0, 1], _R.from_matrix(np.stack([T0[:3, :3], T1[:3, :3]])))
            for k_ in range(1, n_ + 1):
                u_ = k_/n_; u_ = u_*u_*(3 - 2*u_); Td_ = np.eye(4); Td_[:3, 3] = (1 - u_)*T0[:3, 3] + u_*T1[:3, 3]; Td_[:3, :3] = sl_([u_]).as_matrix()[0]
                self.FT[self.J6] = self.p2q(Td_); fstep(1)
            self.CMD = T1.copy(); fstep(int(settle/DT)); Ta_ = self.T()
            return float(np.linalg.norm(Ta_[:3, 3] - T1[:3, 3])*1000), float(np.degrees(np.linalg.norm(rot_err(T1[:3, :3], Ta_[:3, :3]))))
        def fingers(self, q_mm, dur):
            q0_ = self.FT[self.JF].copy(); qt_ = np.array([q_mm/1000.0, -q_mm/1000.0]); n_ = max(1, int(dur/DT))
            for k_ in range(1, n_ + 1): self.FT[self.JF] = q0_ + (qt_ - q0_)*k_/n_; fstep(1)
    if a.fg_two:
        P("FG2DIAG g1 dof at view creation %s" % np.round(FT, 4).tolist())
        G2[0] = _FG2("/World/FloatGrip2", FG_ANCHOR2)
        if a.fg_state: G2[0].FT[G2[0].J6] = G2[0].p2q(_FS0["TR"]); _qf2 = float(np.mean(_FS0["qR"][np.array(_FS0["IF"])])); G2[0].FT[G2[0].JF] = [_qf2, -_qf2]; G2[0].CMD = _FS0["TR"].copy()
        P("FG2DIAG placed-state targets set"); P("FG2DIAG g1 dof after g2 view %s" % np.round(tn(fgv.get_dof_positions()).reshape(-1), 4).tolist())
        fstep(1); P("FG2DIAG g1 dof after 1 step %s g2 %s" % (np.round(tn(fgv.get_dof_positions()).reshape(-1), 4).tolist(), np.round(tn(G2[0].v.get_dof_positions()).reshape(-1), 4).tolist()))
        fstep(int(0.2/DT)); G2[0].CMD = G2[0].T()
        if not np.isfinite(G2[0].CMD).all() or not np.isfinite(fT()).all():                  # two_b8: gripper 2 created overlapping the parked left FR3 hand -> NaN pose
            R_ = dict(mode="float_gripper_two", result="invalid_start_nan_pose", anchor1=a.fg_anchor, anchor2=a.fg_anchor2, g2_count=int(G2[0].v.count), g2_T=np.nan_to_num(G2[0].CMD, nan=9e9).round(4).tolist(), g1_T=np.nan_to_num(fT(), nan=9e9).round(4).tolist(), g2_dof=np.nan_to_num(tn(G2[0].v.get_dof_positions()).reshape(-1), nan=9e9).round(4).tolist(), g1_dof=np.nan_to_num(tn(fgv.get_dof_positions()).reshape(-1), nan=9e9).round(4).tolist(), g2_links=[p_.split("/")[-1] for p_ in G2[0].v.link_paths[0]]); json.dump(R_, open(OUTP, "w"), indent=1); P("FLOAT_RESULT %s" % json.dumps(R_)); LOG.close(); app.close(); sys.exit(0)
    from scipy.spatial import ConvexHull as _CH
    HULLS = {LLF: _CH(np.vstack([m_[0] for m_ in _pull_lm]) + np.array([0, 0, 0.0584])).equations, LRF: _CH(np.vstack([m_[0] for m_ in _pull_rm]) + np.array([0, 0, 0.0584])).equations}
    def pen():
        X_ = np.vstack([sheet_pts(), sheet_pts()[TRI].mean(1)]); out_ = []
        for lk_, E_ in HULLS.items():
            T_ = fT(lk_); Xl_ = (X_ - T_[:3, 3]) @ T_[:3, :3]; sd_ = (Xl_ @ E_[:, :3].T + E_[:, 3]).max(1); out_ += [round(float(sd_.min())*1000, 2), int((sd_ < 0).sum())]
        return out_
    sensors = [FGP + "/" + body for body in ("lf", "rf", "hand")]
    if a.fg_two and a.fg_state: sensors += ["/World/FloatGrip2/" + body for body in ("lf", "rf", "hand")]     # the support gripper is monitored against mug / box / lids too
    obstacles = {"mug": "/World/mug", "box": "/World/Box/base"}
    obstacles.update({lid["nm"]: "/World/Box/" + lid["nm"] for lid in _info["lids"]})
    if a.fg_two:
        for b_ in ("lf", "rf", "hand"): obstacles["g2_" + b_] = "/World/FloatGrip2/" + b_          # gripper-gripper contact (two_plan_r11: pinch gripper jammed into the support, unmonitored)
    CVF = sv.create_rigid_contact_view(sensors, [list(obstacles.values()) for _ in sensors], 0)
    if CVF.sensor_count != len(sensors) or CVF.filter_count != len(obstacles):
        raise RuntimeError("Missing floating gripper contact sensors for mug, box or lids")
    FCMAX = dict.fromkeys(obstacles, 0.0); FCMAXS = {}
    def fcontact():
        forces = tn(CVF.get_contact_force_matrix(DT)).reshape(len(sensors), len(obstacles), 3)
        peaks = np.linalg.norm(forces, axis=2).max(axis=0)
        for name, peak in zip(obstacles, peaks):
            FCMAX[name] = max(FCMAX[name], float(peak))
        Fm0_ = np.linalg.norm(forces, axis=2)
        for i_, sn_ in enumerate(sensors):                                 # advisor: name the gripper (both palms are called "hand")
            gp_ = ("g2_" if "FloatGrip2" in sn_ else "g1_") + sn_.split("/")[-1]
            for j_, on_ in enumerate(obstacles):
                if Fm0_[i_, j_] > 0.5: FCMAXS[gp_ + "~" + on_] = max(FCMAXS.get(gp_ + "~" + on_, 0.0), round(float(Fm0_[i_, j_]), 1))
        if a.fg_abort and (FCMAX.get("mug", 0.0) > 20.0 or max([v_ for k_, v_ in FCMAX.items() if k_ != "mug" and not k_.startswith("g2_")] + [0.0]) > a.fg_box_abort
                           or max([v_ for k_, v_ in FCMAX.items() if k_.startswith("g2_")] + [0.0]) > a.fg_g2_abort):     # two_plan_r2: 282 N on the mug, mug moved 29 mm -> stop at once
            STEP_CBS.clear()
            try:
                R_.update(result="aborted_hard_contact", contact_max=dict(FCMAX), mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 2), t_abort=round(NSTEP[0]*DT, 3))
                try:                                                     # who touched what, and where every gripper body was (r67/r98/r136: lid grazes the planner does not predict)
                    Fm_ = np.linalg.norm(forces, axis=2); R_["abort_pairs_by_gripper"] = dict(FCMAXS); R_["abort_pairs"] = {sensors[i_].split("/")[-1] + "~" + list(obstacles)[j_]: round(float(Fm_[i_, j_]), 1) for i_ in range(len(sensors)) for j_ in range(len(obstacles)) if Fm_[i_, j_] > 1.0}
                    R_["abort_poses_mm"] = dict(g1_hand=(fT()[:3, 3]*1000).round(1).tolist(), g1_lf=(fT(LLF)[:3, 3]*1000).round(1).tolist(), g1_rf=(fT(LRF)[:3, 3]*1000).round(1).tolist(),
                                                g1_R=np.round(fT()[:3, :3], 3).tolist(), g2_hand=((G2[0].T()[:3, 3]*1000).round(1).tolist() if G2[0] is not None else None), phase=STATE.get("phase"))
                except Exception as ex2_: R_["abort_pose_err"] = str(ex2_)
                json.dump(R_, open(OUTP, "w"), indent=1, default=float); P("FLOAT_RESULT %s" % json.dumps({k: R_[k] for k in ("result", "contact_max", "mug_move_mm")}))
            except Exception as ex_: P("abort dump failed %s" % ex_)
            if RAW is not None: RAW.close()
            LOG.close(); app.close(); sys.exit(0)
    STEP_CBS.append(fcontact)
    R_ = dict(mode="float_gripper", args=dict(v=a.fg_v, el=a.fg_el, open_mm=a.fg_open, dz_mm=a.fg_dz, bite_mm=a.fg_bite, close_mm=a.fg_close), mug0=_M0[:3, 3].round(4).tolist())
    Gf_ = int(round(math.sqrt(len(PTS0)))); FGf = FlapGeom("j35", Gf_, max(1, a.refine)); v_ = a.fg_v if a.fg_v >= 0 else FGf.idx(FGf.e, Gf_//2)
    if not 0 <= v_ < len(PTS0):
        raise ValueError("Floating gripper target is outside the sheet")
    if a.fg_gather is not None and v_ // Gf_ < Gf_ // 2:
        FGf = FlapGeom("j0", Gf_, max(1, a.refine))
    jf_, if_ = FGf.split(v_)
    vin = FGf.idx(jf_ + 2 * FGf.inw, if_)
    Pw_ = sheet_pts().copy()
    P_wrap = Pw_.copy()
    flap_ids = FGf.flap_ids()
    out = Pw_[v_] - Pw_[vin]; out[2] = 0; out /= np.linalg.norm(out); el_ = math.radians(a.fg_el)
    d = -out*math.cos(el_) - np.array([0, 0, 1.0])*math.sin(el_); d /= np.linalg.norm(d)                  # fingers point inward over the flap and down by el
    c = np.array([0, 0, 1.0]) - d*d[2]; c /= np.linalg.norm(c); Rg = np.c_[np.cross(c, d), c, d]           # closing axis ~vertical: one pad above the sheet, one below
    if a.fg_gather is not None:
        d = np.array([0., 0., -1.])
        c = _Rax([0, 0, 1], math.radians(a.fg_yaw)) @ out
        Rg = np.column_stack((np.cross(c, d), c, d))
        gather_tip = Pw_[v_] + d * a.fg_gather / 1000
        if a.fg_slide:
            gather_tip += out * a.fg_slide / 1000
        R_["args"] = dict(v=int(v_), open_mm=a.fg_open, close_mm=a.fg_close,
                          gather_mm=a.fg_gather, yaw_deg=a.fg_yaw, slide_mm=a.fg_slide)
    R_.update(v=int(v_), out=out.round(3).tolist(), d=d.round(3).tolist(), c=c.round(3).tolist(), cover_before=flap_cover(), exposure_before=round(mug_vis(), 1))
    if a.fg_two:                                                          # gripper 2 props the edge (proven sc7 rv55 sequence, no roll); gripper 1 then pinches the steep raised patch beside it
        if not a.fg_state:
            Tpk_ = CMD[0].copy(); Tpk_[:3, 3] = np.array([float(x) for x in a.fg_park.split(",")]); R_["park_g1"] = fgo(Tpk_, v=0.05, settle=0.2)      # r13-r15: gripper 2's path to the support crossed gripper 1's start pose (g2 contact 16-64 N)
            g2 = G2[0]; Pw0_ = sheet_pts().copy(); up_ = np.array([0, 0, 1.0]); vs_ = a.fg_v2; js_, is_ = FGf.split(vs_); vsi_ = FGf.idx(js_ + 2*FGf.inw, is_)
            out2 = Pw0_[vs_] - Pw0_[vsi_]; out2[2] = 0; out2 /= np.linalg.norm(out2); e2ax = np.cross(up_, out2); e2ax /= np.linalg.norm(e2ax)
            Rs2 = np.c_[np.cross(out2, -up_), out2, -up_]
            def h2(tip, R): T_ = np.eye(4); T_[:3, :3] = R; T_[:3, 3] = tip - R[:, 2]*TIP; return T_
            def tip2(): T_ = g2.T(); return T_[:3, 3] + T_[:3, 2]*TIP
            SUP = dict(v=int(vs_)); g2.fingers(5.9, 0.4); p0_ = Pw0_[vs_] + out2*0.018 - up_*0.010
            SUP["go"] = [g2.go(h2(p0_ + up_*0.12, Rs2), v=0.10, w=math.radians(60)), g2.go(h2(p0_ + up_*0.03, Rs2), v=0.05), g2.go(h2(p0_, Rs2), v=0.01), g2.go(h2(p0_ - out2*0.024, Rs2), v=0.005)]
            SUP["rise_after_insert_mm"] = round(float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000), 1); ENG = []
            for try_ in range(3):                                             # engagement check at 10 mm (as the FR3 scoop): not carried -> withdraw, re-insert 2 mm lower
                for k_ in range(5):
                    T_ = g2.CMD.copy(); T_[2, 3] += 0.002; g2.go(T_, v=0.003, settle=0.05)
                r10_ = float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000); ENG.append(dict(try_=try_, rise_at_10mm=round(r10_, 1)))
                if r10_ >= 6.0 or try_ == 2: break
                pz_ = p0_ - up_*0.002*(try_ + 1)
                g2.go(h2(pz_ - out2*0.024 + up_*0.010, Rs2), v=0.005); g2.go(h2(pz_ + up_*0.010, Rs2), v=0.005); g2.go(h2(pz_, Rs2), v=0.005); g2.go(h2(pz_ - out2*0.024, Rs2), v=0.005)
            SUP["engage"] = ENG
            for k_ in range(max(0, int(a.fg_up/2.0) - 5)):
                T_ = g2.CMD.copy(); T_[2, 3] += 0.002; g2.go(T_, v=0.003, settle=0.05)
            SUP["rise_after_up_mm"] = round(float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000), 1)
            fold_rows2 = np.concatenate([FGf.line_ids(l_) for l_ in FGf.fold]); near2 = fold_rows2[np.abs((Pw0_[fold_rows2] - Pw0_[vs_]) @ e2ax) < 0.03]
            eids2 = np.array([FGf.idx(FGf.e, k) for k in range(max(0, is_ - 2), min(Gf_, is_ + 3))])
            def ang2(pt, pv): r_ = pt - pv; return math.degrees(math.atan2(r_[2], (r_ @ out2)))
            ARC2 = []
            for k_ in range(80):                                              # tip on an arc round the live hinge, hand kept vertical
                Pl_ = sheet_pts(); pc_ = tip2(); fl_ = Pl_[near2].mean(0); pv_ = fl_ + e2ax*((pc_ - fl_) @ e2ax); th_ = ang2(pc_, pv_)
                if th_ >= a.fg_lift_deg: break
                ax_ = e2ax/np.linalg.norm(e2ax); K_ = np.array([[0, -ax_[2], ax_[1]], [ax_[2], 0, -ax_[0]], [-ax_[1], ax_[0], 0]])
                def _rot(an): return np.eye(3) + math.sin(an)*K_ + (1 - math.cos(an))*K_ @ K_
                stp_ = a.fg_arc_step if th_ < 38.0 else 1.0                              # fine steps near the top (r21: the edge dropped all at once between 43 and 45 deg)
                dR_ = _rot(math.radians(stp_))
                if ang2(pv_ + dR_ @ (pc_ - pv_), pv_) < th_: dR_ = _rot(-math.radians(stp_))
                e2_ = g2.go(h2(pv_ + dR_ @ (pc_ - pv_), g2.CMD[:3, :3]), v=0.01, w=math.radians(20), settle=0.1)
                Pn_ = sheet_pts(); th_e = float(np.median([ang2(Pn_[q_], Pn_[near2].mean(0) + e2ax*((Pn_[q_] - Pn_[near2].mean(0)) @ e2ax)) for q_ in eids2]))
                ARC2.append(dict(tip_deg=round(ang2(tip2(), pv_), 1), edge_deg=round(th_e, 1), rise_mm=round(float((Pn_[vs_, 2] - Pw0_[vs_, 2])*1000), 1), err=[round(e2_[0], 1), round(e2_[1], 1)], cmax=dict(FCMAX)))
                if ang2(tip2(), pv_) - th_e > (12.0 if th_ < 38.0 else 3.0):          # edge starting to lag: step back once and stop here (two_plan_r2: pushing on lost the edge, 7 mm left)
                    g2.go(h2(pc_, g2.CMD[:3, :3]), v=0.01, w=math.radians(20), settle=0.2); SUP["arc_stopped"] = ARC2[-1]; break
            if a.fg_sup_lean != 0.0:                                          # lean the support hand sideways (about the out axis through its tip) so its palm clears the pinch side (r31/r35: 14-16k planner rejections on the support hand)
                LEAN = []; ax_ = out2/np.linalg.norm(out2); K_ = np.array([[0, -ax_[2], ax_[1]], [ax_[2], 0, -ax_[0]], [-ax_[1], ax_[0], 0]])
                nst_ = int(abs(a.fg_sup_lean)/3.0); sg_ = 1.0 if a.fg_sup_lean > 0 else -1.0
                for k_ in range(nst_):
                    an_ = sg_*math.radians(3.0); dR_ = np.eye(3) + math.sin(an_)*K_ + (1 - math.cos(an_))*K_ @ K_; tp_ = tip2()
                    g2.go(h2(tp_, dR_ @ g2.CMD[:3, :3]), v=0.005, w=math.radians(10), settle=0.1)
                    LEAN.append(dict(deg=3*(k_ + 1)*sg_, rise_mm=round(float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000), 1), cmax=dict(FCMAX)))
                SUP["lean"] = LEAN[::2] + LEAN[-1:]
            SUP["arc"] = ARC2[::3] + ARC2[-1:]; SUP["rise_final_mm"] = round(float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000), 1)
            if SUP["rise_final_mm"] < 20.0:
                R_["support"] = SUP; R_["result"] = "support_not_holding"; json.dump(R_, open(OUTP, "w"), indent=1, default=float); P("FLOAT_RESULT support_not_holding %s" % SUP["rise_final_mm"]); LOG.close(); app.close(); sys.exit(0)
            # live pinch target for gripper 1: edge-row vertex 6-14 columns from the support with rise >= 15 mm and local tilt >= 40 deg; closing axis = local normal, fingers enter from the edge
            Pl_ = sheet_pts(); CAND = []
            for dc_ in list(range(-14, -5)) + list(range(6, 15)):
                col_ = is_ + dc_
                if not (2 <= col_ < Gf_ - 2): continue
                ve_ = FGf.idx(FGf.e, col_); rise_ = (Pl_[ve_, 2] - Pw0_[ve_, 2])*1000
                if rise_ < 15.0: continue
                nb_ = np.array([Pl_[FGf.idx(FGf.e + FGf.inw*r_, col_ + c_)] for r_ in range(0, 3) for c_ in (-1, 0, 1)]); n_ = np.linalg.svd(nb_ - nb_.mean(0))[2][2]
                if n_[2] < 0: n_ = -n_
                tilt_ = math.degrees(math.acos(min(1.0, abs(n_[2]))))
                if tilt_ < 40.0: continue
                to_ = Pl_[ve_] - Pl_[FGf.idx(FGf.e + 2*FGf.inw, col_)]; to_ -= n_*(to_ @ n_); to_ /= np.linalg.norm(to_)
                CAND.append(dict(v=int(ve_), dcol=dc_, rise=round(float(rise_), 1), tilt=round(tilt_, 1), n=n_, t_out=to_))
            SUP["pinch_candidates"] = [{k: c_[k] for k in ("v", "dcol", "rise", "tilt")} for c_ in CAND]; R_["support"] = SUP
            P("FLOAT_SUPPORT %s" % json.dumps({k: SUP[k] for k in ("rise_after_insert_mm", "rise_after_up_mm", "pinch_candidates")}, default=float))
            PLAN_PICK = None
            if a.fg_plan:                                                     # collision-checked target: handover planner on the live state, gripper 2 = the support hand (no arm links: free grippers)
                import subprocess
                _qn = os.path.splitext(OUTP)[0] + "_fgplan.npz"; _qj = os.path.splitext(OUTP)[0] + "_fgplan.json"; T2_ = g2.T()
                np.savez_compressed(_qn, P=sheet_pts(), P_before=Pw0_, tri=TRI, G=Gf_, TR=T2_, qR=g2.q(), IF=np.array([0, 1]), v=int(vs_), mug=mug_T(), mug0=_M0)
                _env = dict(os.environ, RCLEAR=str(a.fg_rclear), HD_STEP="30", DI_MAX="16", DI_SKIP="1", DI_BOTH="1", EL_LIST="45,55,65,75", FLAP="j35", Q_CLOSE=str(max(a.fg_close, 6.5)), Q_OPEN_LIST="15,19,20.6",
                            OFF_MAX="35", RARM="0", LARM="0", SUP_MM="160", CARTON_MARGIN=str(a.fg_rclear), HULL="1")
                _h = os.path.dirname(os.path.abspath(__file__))
                _rc = subprocess.run(["/isaac-sim/test_scripts/isaacsim6/venv/bin/python", os.path.join(_h, "crease", "handover_plan3.py"), _qn, os.path.join(_h, "crease", "runs", "d0_A_scene.npz"),
                                      os.path.join(_h, "crease", "runs", "d0_A.npz"), _qj], env=_env, stdout=open(_qj + ".log", "w"), stderr=subprocess.STDOUT, timeout=1800)
                if _rc.returncode != 0:
                    R_["result"] = "planner_error"; R_["support"] = SUP; json.dump(R_, open(OUTP, "w"), indent=1, default=float); LOG.close(); app.close(); sys.exit(0)
                _pj = json.load(open(_qj)); FEp = sorted(_pj["feasible"], key=lambda f_: (f_["right_clear_mm"] < 12, f_["off_normal"] > 10, -f_["bite_mm"], f_["off_normal"], -f_["right_clear_mm"]))     # near-normal (<= 10 deg) first, then the deeper bite
                SUP["planner"] = dict(n_feasible=len(FEp), rejections=dict(sorted(_pj["rejections"].items(), key=lambda t: -t[1])[:6]))
                FEp = [f_ for f_ in FEp if f_["right_clear_mm"] >= 12.0]                 # free grippers: no candidate closer than 12 mm to the support hand (r11: 6.1 mm jammed)
                if FEp: PLAN_PICK = FEp[0]
                CAND = CAND if not a.fg_plan else ([1] if PLAN_PICK else [])
        else:                                                             # user 2026-12-24: start from a saved held state (fr3c_r14 qp0): support already under the edge, pinch pose = the r14 grasp
            g2 = G2[0]; _FS = np.load(a.fg_state); _LS = np.load(a.fg_state.replace("_qp0.npz", "_liftstate.npz")) if "_qp0.npz" in a.fg_state else _FS
            vs_ = int(_FS["v"]); Pw0_ = _FS["P_before"].astype(float); P_wrap = Pw0_.copy(); out2 = np.asarray(_LS["out"], float) if "out" in _LS.files else np.array([1.0, 0, 0]); out2[2] = 0; out2 /= np.linalg.norm(out2)
            def tip2(): T_ = g2.T(); return T_[:3, 3] + T_[:3, 2]*TIP
            SUP = dict(v=vs_, from_state=os.path.basename(a.fg_state), rise_at_start_mm=round(float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000), 1)); R_["support"] = SUP
            f_ = json.load(open(a.fg_pick)); v_ = int(f_["v"]); d = np.array(f_["approach"], float); c = np.array(f_["closing"], float); Rg = np.c_[np.cross(c, d), c, d]
            a.fg_bite = float(f_["bite_mm"]); a.fg_open = float(f_["q_open_mm"]); out = -d; FEp = []; CAND = [1]; PLAN_PICK = f_
            R_.update(v=int(v_), d=d.round(3).tolist(), c=c.round(3).tolist(), pinch_target={k: f_[k] for k in ("v", "rise_mm", "tilt", "el", "hd", "off_normal", "bite_mm", "q_open_mm", "right_clear_mm")})
            SUP["g1_err_mm"] = round(float(np.linalg.norm(fT()[:3, 3] - _Tg1[:3, 3])*1000), 2); SUP["g2_err_mm"] = round(float(np.linalg.norm(g2.T()[:3, 3] - _FS0["TR"][:3, 3])*1000), 2)
            P("FLOAT_FROM_STATE %s" % json.dumps(dict(SUP, pinch=R_["pinch_target"]), default=float))
        if not CAND:
            R_["result"] = "no_steep_pinch_target_beside_support"; json.dump(R_, open(OUTP, "w"), indent=1, default=float); LOG.close(); app.close(); sys.exit(0)
        if PLAN_PICK is not None:
            f_ = PLAN_PICK; v_ = int(f_["v"]); d = np.array(f_["approach"], float); c = np.array(f_["closing"], float); Rg = np.c_[np.cross(c, d), c, d]
            a.fg_bite = float(f_["bite_mm"]); a.fg_open = float(f_["q_open_mm"]); out = -d
            R_.update(v=int(v_), d=d.round(3).tolist(), c=c.round(3).tolist(), pinch_target={k: f_[k] for k in ("v", "rise_mm", "tilt", "el", "hd", "off_normal", "bite_mm", "q_open_mm", "right_clear_mm")})
        else:
            bc_ = max(CAND, key=lambda c_: (c_["tilt"], abs(c_["dcol"])))
            v_ = bc_["v"]; c = bc_["n"]; out = bc_["t_out"]; d = -out - c*((-out) @ c); d /= np.linalg.norm(d); Rg = np.c_[np.cross(c, d), c, d]
            R_.update(v=int(v_), out=out.round(3).tolist(), d=d.round(3).tolist(), c=c.round(3).tolist(), pinch_target=dict(v=bc_["v"], dcol=bc_["dcol"], rise=bc_["rise"], tilt=bc_["tilt"]))
    FROZEN = {}
    def tip_target():
        if a.fg_gather is not None:
            return gather_tip
        p_ = sheet_pts()[v_]
        if a.fg_two and a.fg_plan:
            if a.fg_freeze:                                              # follow exactly the straight line the planner checked (r177: live re-centring drifted the path into the support palm)
                key_ = (int(v_), round(float(d[0]), 4), round(float(d[1]), 4))
                if FROZEN.get("key") != key_: FROZEN.update(key=key_, tip=p_ + d*a.fg_bite/1000.0)
                return FROZEN["tip"]
            return p_ + d*a.fg_bite/1000.0           # planner convention: the vertex sits 'bite' behind the tip along the approach
        return p_ - out*a.fg_bite/1000.0 + c*a.fg_dz/1000.0
    def hand_at(tip, back=0.0): T_ = np.eye(4); T_[:3, :3] = Rg; T_[:3, 3] = tip - d*back - Rg[:, 2]*TIP; return T_
    TRIED_P = set()
    for ATT in range(max(1, a.fg_attempts)):                              # pinch attempts on the same supported snapshot (two_plan_r6 failed only on one finger force, 0.275 < 0.3 N)
        if a.fg_mode == "scoop":                                              # fingertip scoop under the edge -> arc-lift round the live hinge -> open -> roll the hand about the tip so the outer pad comes over the edge (inner pad never leaves the underside) -> close
            Pw0_ = sheet_pts(); up_ = np.array([0, 0, 1.0]); e_ax = np.cross(up_, out); e_ax /= np.linalg.norm(e_ax)
            Rs = np.c_[np.cross(out, -up_), out, -up_]                                      # fingers down, closing axis = out (outer pad beyond the edge, inner pad toward the hinge)
            def hand_tip(tip, R): T_ = np.eye(4); T_[:3, :3] = R; T_[:3, 3] = tip - R[:, 2]*TIP; return T_
            def rotax(axis, ang):
                axis = axis/np.linalg.norm(axis); K_ = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]]); return np.eye(3) + math.sin(ang)*K_ + (1 - math.cos(ang))*K_ @ K_
            def tipw(): T_ = fT(); return T_[:3, 3] + T_[:3, 2]*TIP
            fingers_to(5.9, 0.4); p0_ = Pw0_[v_] + out*0.018 - up_*0.010
            Hs_ = hand_tip(p0_ + up_*0.12, Rs); R_["go_high"] = fgo(Hs_, v=0.10, w=math.radians(60)); R_["go_pre"] = fgo(hand_tip(p0_ + up_*0.03, Rs), v=0.05)
            R_["approach_contact_max"] = dict(FCMAX)
            fgo(hand_tip(p0_, Rs), v=0.01); fgo(hand_tip(p0_ - out*0.024, Rs), v=0.005)                               # down beside the edge, slide 24 mm in under it
            SC = dict(rise_after_insert_mm=round(float((sheet_pts()[v_, 2] - Pw0_[v_, 2])*1000), 1))
            fold_rows = np.concatenate([FGf.line_ids(l_) for l_ in FGf.fold]); near_ = fold_rows[np.abs((Pw0_[fold_rows] - Pw0_[v_]) @ e_ax) < 0.03]
            eids_ = np.array([FGf.idx(FGf.e, k) for k in range(max(0, if_ - 2), min(Gf_, if_ + 3))])
            def ang_(pt, pv): r_ = pt - pv; return math.degrees(math.atan2(r_[2], (r_ @ out)))           # 0 = edge level on the out side of the hinge, up = positive
            UPS = []
            for k_ in range(int(a.fg_up/2.0)):                                    # straight-up lift first, as the FR3 scoop that engaged (2 mm steps, edge rise logged)
                T_ = CMD[0].copy(); T_[2, 3] += 0.002; e2_ = fgo(T_, v=0.003, settle=0.05)
                if k_ % 5 == 4: UPS.append(dict(up_mm=2*(k_ + 1), rise_mm=round(float((sheet_pts()[v_, 2] - Pw0_[v_, 2])*1000), 1), err=[round(e2_[0], 1), round(e2_[1], 1)], cmax=dict(FCMAX)))
            SC["up"] = UPS
            ARCS = []; lost_s = None
            for k_ in (range(60) if a.fg_lift_deg > 0 else []):                  # optional arc-lift: tip round the live hinge, hand turning with the flap
                Pl_ = sheet_pts(); pc_ = tipw(); fl_ = Pl_[near_].mean(0); pv_ = fl_ + e_ax*((pc_ - fl_) @ e_ax); th_ = ang_(pc_, pv_)
                if th_ >= a.fg_lift_deg: break
                dR_ = rotax(e_ax, math.radians(a.fg_arc_step))
                if ang_(pv_ + dR_ @ (pc_ - pv_), pv_) < th_: dR_ = rotax(e_ax, -math.radians(a.fg_arc_step))
                # Keeping the wrist vertical still requires translating the tip.
                Rn_ = CMD[0][:3, :3] if a.fg_arc_keep else dR_ @ CMD[0][:3, :3]
                tn_ = pv_ + dR_ @ (pc_ - pv_)
                e2_ = fgo(hand_tip(tn_, Rn_), v=0.01, w=math.radians(20), settle=0.1)
                Pn_ = sheet_pts(); th_e = float(np.median([ang_(Pn_[q_], Pn_[near_].mean(0) + e_ax*((Pn_[q_] - Pn_[near_].mean(0)) @ e_ax)) for q_ in eids_]))
                ARCS.append(dict(tip_deg=round(ang_(tipw(), pv_), 1), edge_deg=round(th_e, 1), err=[round(e2_[0], 1), round(e2_[1], 1)], rise_mm=round(float((Pn_[v_, 2] - Pw0_[v_, 2])*1000), 1), cmax=dict(FCMAX)))
                if ang_(tipw(), pv_) - th_e > 12.0: lost_s = "edge_left_the_tip"; break
            SC["arc"] = ARCS; SC["arc_lost"] = lost_s
            fingers_to(a.fg_open, 0.6)                                             # inner pad slides further under, outer pad moves out past the edge
            PRE = []
            if a.fg_preslide > 0:                                                 # sc6 r30: the edge sat BEHIND the inner pad (hand y -14 mm, inner face -8.4) -> slide the hand toward the hinge (-c), inner pad
                for k_ in range(int(a.fg_preslide)):                              # staying under the sheet, until the edge vertex is between the pads near the outer pad
                    Lv_ = (np.linalg.inv(fT()) @ np.r_[sheet_pts()[v_], 1])[:3]
                    PRE.append(dict(mm=k_, v_in_hand_mm=(Lv_*1000).round(1).tolist()))
                    if Lv_[1] >= 0.002: break
                    T_ = CMD[0].copy(); T_[:3, 3] -= CMD[0][:3, 1]*0.001; fgo(T_, v=0.003, settle=0.05)
            SC["preslide"] = PRE[::3] + PRE[-1:]
            ROLL = []; s_roll = None
            for k_ in range(int(a.fg_roll_deg/3.0)):                              # roll about the tip line (parallel to the edge) so the outer pad swings up and over
                Rc_ = CMD[0][:3, :3]; c_now = Rc_[:, 1]
                if s_roll is None:
                    s_roll = 1.0 if (rotax(e_ax, math.radians(3.0)) @ c_now)[2] > c_now[2] else -1.0
                    if a.fg_roll_dir < 0: s_roll = -s_roll                         # reverse: outer pad swings DOWN under the raised edge, inner pad (propping the edge with its back) goes up and over the top
                dR_ = rotax(e_ax, s_roll*math.radians(3.0)); Rn_ = dR_ @ Rc_; tip_ = tipw()
                if a.fg_roll_pivot == "inner":                                       # pivot about the INNER pad tip (the point that actually carries the sheet): it stays put, the outer pad swings over
                    face_ = float(fq().mean()) - QOFF; piv_ = tip_ - Rc_[:, 1]*face_; tip_ = piv_ + Rn_[:, 1]*face_
                # re-centre: keep the live edge patch between the pads (hand-frame x, y -> 0) at depth TIP - bite
                Lp_ = np.median((sheet_pts()[eids_] - CMD[0][:3, 3]) @ Rn_, axis=0); corr_ = Rn_ @ np.array([Lp_[0], Lp_[1], 0.0])*0.5
                corr_ *= min(1.0, 0.003/max(1e-9, np.linalg.norm(corr_)))
                if not a.fg_roll_center: corr_ = np.zeros(3)                           # sc5fix r30: re-centring pulled the inner pad out from under the edge between 3 and 6 deg
                e2_ = fgo(hand_tip(tip_ + corr_, Rn_), v=0.01, w=math.radians(15), settle=0.1)
                Lv_ = (np.linalg.inv(fT()) @ np.r_[sheet_pts()[v_], 1])[:3]
                ROLL.append(dict(roll_deg=3*(k_ + 1), v_in_hand_mm=(Lv_*1000).round(1).tolist(), err=[round(e2_[0], 1), round(e2_[1], 1)], pen=pen(), cmax=dict(FCMAX)))
            HOOK = []
            if a.fg_hook:                                                         # sc7 rv55: after the reverse roll the edge sat on the BACK of the inner pad tip (hand y -13..-15, z ~155):
                adv_, sh_, ret_ = [float(x)/1000.0 for x in a.fg_hook.split(",")]     # advance along the fingers past the edge, shift across (-c) so the inner pad slips past it, pull back so the edge is between the pads
                Rh_ = CMD[0][:3, :3]
                for nm_, vec_, n_ in (("advance", Rh_[:, 2], adv_), ("shift", -Rh_[:, 1], sh_), ("retract", -Rh_[:, 2], ret_)):
                    for k_ in range(max(1, int(round(n_*1000)))):
                        T_ = CMD[0].copy(); T_[:3, 3] += vec_*0.001; fgo(T_, v=0.003, settle=0.03)
                    Lv_ = (np.linalg.inv(fT()) @ np.r_[sheet_pts()[v_], 1])[:3]; HOOK.append(dict(step=nm_, v_in_hand_mm=(Lv_*1000).round(1).tolist(), pen=pen(), cmax=dict(FCMAX)))
            SC["hook"] = HOOK
            SC["roll"] = ROLL; R_["scoop"] = SC; INS = []; P("FLOAT_SCOOP %s" % json.dumps(dict(rise=SC["rise_after_insert_mm"], arc_end=ARCS[-1:] , lost=lost_s, roll_end=ROLL[-1:]), default=float))
        else:
            fingers_to(a.fg_open, 0.5)
            if a.fg_state:
                INS = []; R_["approach"] = "started at the r14 grasp pose (initial condition)"; fstep(int(0.3/DT))
            else:
                approach_back = max(0.025, (a.fg_gather + 12) / 1000) if a.fg_gather is not None else 0.06
                if a.fg_two and a.fg_plan: approach_back = 0.16                     # come in along the planned approach line from 160 mm back (checked by the planner with SUP_MM 160)
                Hhi = hand_at(tip_target(), approach_back); Hhi[2, 3] += 0.10; R_["go_high"] = fgo(Hhi, v=0.10, w=math.radians(90 if a.fg_gather is not None else 30))
                def fdiag(tag_):                                                     # joint-space tracking vs pose mismatch: target dofs, actual dofs, anchor link position, hand pose error
                    q_ = tn(fgv.get_dof_positions()).reshape(-1); La_ = tn(fgv.get_link_transforms()).reshape(-1, 7)
                    D_ = dict(tag=tag_, target=np.round(FT[J6], 4).tolist(), actual=np.round(q_[J6], 4).tolist(), anchor=(La_[FLNK.index("anchor")][:3]*1000).round(1).tolist(),
                              hand_cmd=(CMD[0][:3, 3]*1000).round(1).tolist(), hand_act=(fT()[:3, 3]*1000).round(1).tolist(), links={n_: (La_[i_][:3]*1000).round(1).tolist() for i_, n_ in enumerate(FLNK)})
                    R_.setdefault("diag", []).append(D_); P("FLOAT_DIAG %s" % json.dumps(D_))
                fdiag("after_go_high")
                R_["go_pre"] = fgo(hand_at(tip_target(), approach_back), v=0.05)
                fdiag("after_go_pre")
                R_["approach_contact_max"] = dict(FCMAX)
                if a.fg_diag: json.dump(R_, open(OUTP, "w"), indent=1, default=float); np.savez_compressed(os.path.splitext(OUTP)[0] + "_diag.npz", P_start=PTS0, P_end=sheet_pts(), tri=TRI); LOG.close(); app.close(); sys.exit(0)
                P("FLOAT_APPROACH", R_["go_high"], R_["go_pre"], FCMAX)
                INS = []
                for k_ in range(math.ceil(approach_back * 1000)):
                    s_ = max(0.0, approach_back - 0.001*(k_ + 1)); e_ = fgo(hand_at(tip_target(), s_), v=0.01, settle=0.02)
                    if k_ % 5 == 4 or s_ == 0.0:
                        Lv_ = (np.linalg.inv(fT()) @ np.r_[sheet_pts()[v_], 1])[:3]; INS.append(dict(back_mm=round(s_*1000, 1), v_in_hand_mm=(Lv_*1000).round(1).tolist(), err=[round(e_[0], 2), round(e_[1], 2)], pen=pen()))
                        P("FLOAT_INSERT", INS[-1], FCMAX)
                    if s_ == 0.0: break
                if a.fg_gather is not None and a.fg_slide:
                    slide_target = hand_at(gather_tip - out * a.fg_slide / 1000)
                    R_["slide_error"] = fgo(slide_target, v=0.018, settle=0.1)
                    P("FLOAT_SLIDE", R_["slide_error"], pen(), FCMAX)
        R_["insert"] = INS; Th0 = fT(); Lh_ = (sheet_pts() - Th0[:3, 3]) @ Th0[:3, :3]; q0_ = fq()
        betw = np.where((np.abs(Lh_[:, 0]) <= 0.010) & (np.abs(Lh_[:, 1]) <= q0_.mean() - QOFF + 0.002) & (Lh_[:, 2] >= TIP - 0.02) & (Lh_[:, 2] <= TIP + 0.001))[0]
        R_["between_before_close"] = int(len(betw)); f0_ = ff()
        if a.fg_gather is not None:
            R_["closing"] = []
            for opening in np.linspace(a.fg_open, a.fg_close, 13)[1:]:
                fingers_to(opening, 0.1)
                state = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq()))
                state.update(force_N=ff().round(3).tolist(), pen=pen())
                R_["closing"].append(state)
                P("FLOAT_CLOSE", state, FCMAX)
        else:
            fingers_to(a.fg_close, 1.2)
        fstep(int(0.5/DT))
        if a.fg_center:                                                     # balance the two pads: step the hand along the closing axis by half the opening difference (r120: 0.51/0.26 N, sheet off-centre)
            RC_ = []
            for k_ in range(3):
                qq_ = fq(); dq_ = 0.5*float(qq_[0] - qq_[1]); RC_.append(dict(q_mm=(qq_*1000).round(2).tolist(), f_N=ff().round(3).tolist()))
                if abs(dq_) < 0.0002: break
                T_ = CMD[0].copy(); T_[:3, 3] += CMD[0][:3, 1]*float(np.clip(dq_, -0.0015, 0.0015)); fgo(T_, v=0.003, settle=0.3)
            R_.setdefault("recenter", []).append(RC_)
        q1_ = fq(); f1_ = ff(); Th1 = fT(); gap_ = float((q1_.sum() - 2*QOFF)*1000); gapE = 2*(a.fg_close/1000.0 - QOFF)*1000
        Lh_ = (sheet_pts() - Th1[:3, 3]) @ Th1[:3, :3]
        pin = np.where((np.abs(Lh_[:, 0]) <= 0.010) & (np.abs(Lh_[:, 1]) <= q1_.mean() - QOFF + 0.003) & (Lh_[:, 2] >= TIP - 0.02) & (Lh_[:, 2] <= TIP + 0.001))[0]
        ps_ = _pad_state(sheet_pts(), TRI, Th1, float(q1_[0]), float(q1_[1]))
        GC = dict(n_pinched=int(len(pin)), gap_mm=round(gap_, 2), gap_empty_mm=round(gapE, 2), q_mm=(q1_*1000).round(2).tolist(), f_N=f1_.round(3).tolist(), f_open_N=f0_.round(3).tolist(),
                  pad_area_mm2=round(float(ps_["area_mm2"]), 1), pen_after_close=pen(), contact_max=dict(FCMAX))
        ok_ = len(pin) >= 2 and min(abs(f1_)) >= 0.3 and gap_ >= gapE + 0.3 and ps_["area_mm2"] >= 10.0
        GC["f_contact_N_tared"] = (np.abs(f1_ - f0_)).round(3).tolist()           # drive force minus the open-finger reading (finger weight along an inclined closing axis)
        GC["fail_force_only"] = bool((not ok_) and len(pin) >= 2 and ps_["area_mm2"] >= 10.0 and gap_ >= gapE + 0.2 and min(abs(f1_)) >= 0.2)    # marginal pinch: only force (>= 0.2 N) or gap (>= +0.2 mm) short
        if a.fg_force_diag and GC["fail_force_only"]:                       # DIAGNOSTIC ONLY (user: separate load slip from grasp): carry on to unload / lift although the force
            ok_ = True; GC["continued_as_diagnostic"] = True; R_["diagnostic_not_acceptance"] = "grip check failed on pad force; unload / lift run as a load-slip diagnostic only"     # criterion failed
        if a.fg_gather is not None:
            GC["obstacle_contact"] = max(FCMAX.values()) > 0.01
            GC["mid_surface_inside"] = any(sample["pen"][1] or sample["pen"][3]
                                           for sample in INS + R_["closing"] + [{"pen": GC["pen_after_close"]}])
            ok_ = ok_ and not GC["obstacle_contact"] and not GC["mid_surface_inside"]
        def lift_sample():
            return dict(paper_rise_mm=round(float(np.median(sheet_pts()[pin, 2] - P3[:, 2])) * 1000, 2),
                        hand_rise_mm=round(float(fT()[2, 3] - Th1[2, 3]) * 1000, 2),
                        pen=pen(), contact_max=dict(FCMAX))

        def invalid_lift(sample):
            return (sample["pen"][1] > 0 or sample["pen"][3] > 0 or
                    max(sample["contact_max"].values()) > 0.01 or
                    sample["slip_mm"] > 8 or sample["pad_area_mm2"] < 10)

        if ok_:
            fdir_ = np.array([0, 0, 1.0])                                 # 3 mm follow test along the planned pull: straight up, or the arc tangent round the live fold (--fg_lift_arc)
            if a.fg_lift_arc > 0 and a.fg_arc_after <= 0:                  # fgr a1-a4: an arc-tangent follow test before a straight lift halved the pad area (29.8 vs 55 mm2 at 5 mm)
                Pl_ = sheet_pts(); jv_, iv_ = FGf.split(v_); op_ = P_wrap[v_] - P_wrap[FGf.idx(jv_ + 2*FGf.inw, iv_)]; op_[2] = 0; op_ /= np.linalg.norm(op_); ax_ = np.cross([0, 0, 1.0], op_); ax_ /= np.linalg.norm(ax_)
                fold_r = np.concatenate([FGf.line_ids(l_) for l_ in FGf.fold]); nr_ = fold_r[np.abs((P_wrap[fold_r] - P_wrap[v_]) @ ax_) < 0.03]; tp_ = fT()[:3, 3] + fT()[:3, 2]*TIP
                fl_ = Pl_[nr_].mean(0); pv_ = fl_ + ax_*((tp_ - fl_) @ ax_); fdir_ = np.cross(ax_, tp_ - pv_); fdir_ /= np.linalg.norm(fdir_)
                if fdir_[2] < 0: fdir_ = -fdir_
                GC["follow_dir"] = fdir_.round(3).tolist()
            P3 = sheet_pts()[pin].copy(); T3 = fT().copy(); T3[:3, 3] += fdir_*0.003; fgo(T3, v=0.01, settle=0.3); Pn3 = sheet_pts()[pin]
            fol = float(np.median((Pn3 - P3) @ fdir_)*1000); Lb_ = (Pn3 - fT()[:3, 3]) @ fT()[:3, :3]; La_ = (P3 - Th1[:3, 3]) @ Th1[:3, :3]
            slip = float(np.median(np.linalg.norm(Lb_ - La_, axis=1))*1000); ps1_ = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq()))
            GC.update(follow_mm_of_3=round(fol, 2), slip_in_hand_mm=round(slip, 2), pad_area_after_mm2=round(float(ps1_["area_mm2"]), 1))
            ok_ = fol >= 1.8 and slip <= 1.2 and ps1_["area_mm2"] >= 10.0
        GC["ok"] = bool(ok_); R_["grip_check"] = GC; P("FLOAT_GRIP_CHECK %s" % json.dumps(GC))
        R_.setdefault("attempts", []).append(dict(target=R_.get("pinch_target"), grip=GC))
        if ok_ or not (a.fg_two and a.fg_plan) or ATT == a.fg_attempts - 1: break
        if a.fg_state:                                                    # same r14 grasp pose: 1/2-3/4 of starts fail the grip check -> open in place and close again
            fingers_to(a.fg_open, 0.4); fstep(int(0.5/DT)); R_.setdefault("regrips", []).append(dict(attempt=ATT, grip=GC)); continue
        TRIED_P.add((int(v_), R_.get("pinch_target", {}).get("el"), R_.get("pinch_target", {}).get("hd")))
        fingers_to(max(a.fg_open, 15.0), 0.5); T_ = CMD[0].copy(); T_[:3, 3] -= CMD[0][:3, 2]*0.06; fgo(T_, v=0.02, settle=0.2)        # open, back out along the approach; the support keeps holding
        NXT = [f_ for f_ in FEp if (int(f_["v"]), f_["el"], f_["hd"]) not in TRIED_P]
        if not NXT: break
        f_ = NXT[0]; v_ = int(f_["v"]); d = np.array(f_["approach"], float); c = np.array(f_["closing"], float); Rg = np.c_[np.cross(c, d), c, d]
        a.fg_bite = float(f_["bite_mm"]); a.fg_open = float(f_["q_open_mm"]); out = -d
        R_["pinch_target"] = {k: f_[k] for k in ("v", "rise_mm", "tilt", "el", "hd", "off_normal", "bite_mm", "q_open_mm", "right_clear_mm")}; P("FLOAT next pinch candidate %s" % R_["pinch_target"])
    lost = None
    if ok_ and a.fg_two:                                                  # hand-over: the support opens and backs away only after the pinch is verified; re-check the pinch
        g2 = G2[0]
        if a.fg_unload_step > 0:                                          # user 2026-12-24: unload the support 1-2 mm at a time, watch slip / area / forces / penetration each step
            _g2L = [p_.split("/")[-1] for p_ in g2.v.link_paths[0]]; _g2i = {n_: _g2L.index(n_) for n_ in ("lf", "rf", "hand")}
            def g2near():                                                 # sheet points within 2 mm of the support fingers (same hull model as the pinch fingers)
                X_ = np.vstack([sheet_pts(), sheet_pts()[TRI].mean(1)]); Tl_ = tn(g2.v.get_link_transforms()).reshape(-1, 7); n2_ = 0; dmin_ = 9.0
                for nm_, E_ in (("lf", HULLS[LLF]), ("rf", HULLS[LRF]), ("hand", _HH2)):          # fgf runs: the palm was not checked; the edge stayed at the support height while the
                    tr_ = Tl_[_g2i[nm_]]; R2_ = quat_to_R(tr_[3:]); sd_ = ((X_ - tr_[:3]) @ R2_ @ E_[:, :3].T + E_[:, 3]).max(1); n2_ += int((sd_ < 0.002).sum()); dmin_ = min(dmin_, float(sd_.min()))   # pinch rose
                    G2N[nm_] = [int((sd_ < 0.002).sum()), round(float(sd_.min())*1000, 1)]
                return n2_, round(dmin_*1000, 2)
            from scipy.spatial import ConvexHull as _CH2
            _HH2 = _CH2(np.vstack([m_[0] for m_ in _hm])).equations; G2N = {}
            refU = (sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3]; UNL = []; free_ = 0; E0U = float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000)
            for k_ in range(int(25.0/a.fg_unload_step)):
                T_ = g2.CMD.copy(); T_[2, 3] -= a.fg_unload_step/1000.0; g2.go(T_, v=0.003, settle=0.4)
                slu_ = float(np.median(np.linalg.norm((sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3] - refU, axis=1))*1000); psu_ = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq())); n2_, d2_ = g2near()
                UNL.append(dict(down_mm=round(a.fg_unload_step*(k_ + 1), 1), slip_mm=round(slu_, 2), pad_area_mm2=round(float(psu_["area_mm2"]), 1), f_N=ff().round(3).tolist(), q_mm=(fq()*1000).round(2).tolist(),
                                pen=pen(), support_touch_pts=n2_, support_dmin_mm=d2_, edge_rise_mm=round(float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000), 1), exposure=round(mug_vis(), 1), cmax={k: round(v, 1) for k, v in FCMAX.items() if v > 0.5}))
                P("FLOAT_UNLOAD %s" % json.dumps(UNL[-1]))
                if psu_["area_mm2"] < 10.0 or slu_ > 8.0: ok_ = False; R_["lost"] = dict(during="support_unload", **UNL[-1]); break
                er_ = UNL[-1]["edge_rise_mm"]; ed_ = (UNL[-2]["edge_rise_mm"] if len(UNL) > 1 else E0U) - er_; UNL[-1]["edge_drop_this_step_mm"] = round(ed_, 2)
                free_ = free_ + 1 if ed_ < 0.3*a.fg_unload_step else 0     # the edge stopped following the support down -> the pinch carries it
                UNL[-1]["support_bodies"] = dict(G2N); UNL[-1]["contacts_by_gripper"] = dict(FCMAXS)
                if free_ >= 2: break
            R_["support_unload"] = UNL; R_["support_unloaded"] = bool(free_ >= 2)
            if not R_["support_unloaded"] and ok_: ok_ = False; R_["lost"] = dict(during="support_unload", reason="the edge kept following the support down for 40 mm")
        else:
            g2.fingers(40.0, 0.6)                                       # the support props the sheet from BELOW: leave downward and outward, never up through it (diag r71: going up dragged the sheet 76 mm out of the pinch)
            for dp_ in (np.array([0, 0, -0.015]), out2*0.040, np.array([0, 0, 0.08])):
                T_ = g2.CMD.copy(); T_[:3, 3] += dp_; g2.go(T_, v=0.01, settle=0.3)
        ps2_ = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq())); sl2_ = float(np.median(np.linalg.norm((sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3] - ((P3 if "P3" in dir() else sheet_pts()[pin]) - Th1[:3, 3]) @ Th1[:3, :3], axis=1))*1000)
        R_["after_support_release"] = dict(pad_area_mm2=round(float(ps2_["area_mm2"]), 1), slip_mm=round(sl2_, 2), f_N=ff().round(3).tolist(), q_mm=(fq()*1000).round(2).tolist())
        if ps2_["area_mm2"] < 10.0: ok_ = False; R_["lost"] = dict(during="support_release", **R_["after_support_release"])
    if ok_:                                                               # lift 5 / 10 / 15 cm in 5 mm steps, then carry toward the hinge side over the wall, lay, release
        ref_ = (sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3]; LIFT = []; NRB = [0]; ROT_DONE = []; GQ = [a.fg_close]; P2 = [False]; PIN2 = [None]; REF2 = [None]
        from scipy.spatial import cKDTree as _KDp
        _Ps = sheet_pts(); _G = Gf_; _top35 = np.array([r_*_G + c_ for r_ in range(_G - 10*max(1, a.refine), _G) for c_ in range(_G)]); _top0 = np.array([r_*_G + c_ for r_ in range(0, 10*max(1, a.refine)) for c_ in range(_G)])
        _kd0 = _KDp(_Ps[_top0][:, :2]); PIN35 = []; PIN0 = []
        for v35_ in _top35:
            for j0_ in _kd0.query_ball_point(_Ps[v35_, :2], 0.005):
                if 0 < _Ps[_top0[j0_], 2] - _Ps[v35_, 2] < 0.03: PIN35.append(int(v35_)); PIN0.append(int(_top0[j0_]))
        PIN35 = np.unique(PIN35).astype(int); PIN0 = np.unique(PIN0).astype(int); _Ppin = _Ps.copy()
        R_["pinned_watch"] = dict(n_j35_under_j0=int(len(PIN35)), y_cm=sorted(set(int(round(float(_Ps[v_, 1])*100)) for v_ in PIN35)))
        def pinw():
            Pn_ = sheet_pts(); return dict(j35_under_rise_mm=round(float(np.median(Pn_[PIN35, 2] - _Ppin[PIN35, 2]))*1000, 1) if len(PIN35) else None,
                                           j0_over_rise_mm=round(float(np.median(Pn_[PIN0, 2] - _Ppin[PIN0, 2]))*1000, 1) if len(PIN0) else None)
        def _arc_phase():                                                 # arc round the live fold (used from the start, or after a straight lift with --fg_arc_after)
            global lost
            fold_r = np.concatenate([FGf.line_ids(l_) for l_ in FGf.fold]); jv_, iv_ = FGf.split(v_); up3 = np.array([0, 0, 1.0]); held50 = False    # move the pinch on an arc round the live fold (hinge)
            for k_ in range(90):
                Pl_ = sheet_pts(); Th_ = CMD[0].copy(); tp_ = Th_[:3, 3] + Th_[:3, 2]*TIP
                op_ = P_wrap[v_] - P_wrap[FGf.idx(jv_ + 2*FGf.inw, iv_)]; op_[2] = 0; op_ /= np.linalg.norm(op_); ax_ = np.cross(up3, op_); ax_ /= np.linalg.norm(ax_)
                nr_ = fold_r[np.abs((P_wrap[fold_r] - P_wrap[v_]) @ ax_) < 0.03]; fl_ = Pl_[nr_].mean(0); pv_ = fl_ + ax_*((tp_ - fl_) @ ax_)
                ang_ = lambda q_: math.degrees(math.atan2((q_ - pv_)[2], (q_ - pv_) @ op_))
                if ang_(tp_) >= a.fg_lift_arc: break
                K_ = np.array([[0, -ax_[2], ax_[1]], [ax_[2], 0, -ax_[0]], [-ax_[1], ax_[0], 0]]); rot_ = lambda an: np.eye(3) + math.sin(an)*K_ + (1 - math.cos(an))*K_ @ K_
                dR_ = rot_(math.radians(2.0))
                if ang_(pv_ + dR_ @ (tp_ - pv_)) < ang_(tp_): dR_ = rot_(-math.radians(2.0))
                Tn_ = np.eye(4); Tn_[:3, :3] = dR_ @ Th_[:3, :3]; Tn_[:3, 3] = pv_ + dR_ @ (tp_ - pv_) - Tn_[:3, 2]*TIP
                e_ = fgo(Tn_, v=0.01, w=math.radians(15), settle=0.1)
                sl_ = float(np.median(np.linalg.norm((sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3] - ref_, axis=1))*1000); ps_ = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq()))
                up_ = round(float((fT()[:3, 3] + fT()[:3, 2]*TIP)[2] - (Th1[:3, 3] + Th1[:3, 2]*TIP)[2])*1000, 1)      # fingertip (pinch point) rise, not the hand origin (b2/b4: hand origin read 62 mm at a 37 mm tip rise)
                LIFT.append(dict(up_mm=up_, arc_deg=round(ang_(fT()[:3, 3] + fT()[:3, 2]*TIP), 1), radius_mm=round(float(np.linalg.norm(tp_ - pv_))*1000, 1), slip_mm=round(sl_, 2), pad_area_mm2=round(float(ps_["area_mm2"]), 1),
                                 q_mm=(fq()*1000).round(2).tolist(), f_N=ff().round(3).tolist(), exposure=round(mug_vis(), 1), cover=flap_cover().get(FGf.name), err=[round(e_[0], 1), round(e_[1], 1)], pen=pen(),
                                 flap_rise_med_mm=round(float(np.median(sheet_pts()[flap_ids, 2] - P_wrap[flap_ids, 2])*1000), 1), cmax={k: round(v, 1) for k, v in FCMAX.items() if v > 0.5}))
                LIFT[-1].update(pinw()); P("FLOAT_ARC %s" % json.dumps(LIFT[-1], default=float))
                if ps_["area_mm2"] < 10.0 or sl_ > 8.0: lost = LIFT[-1]; break
                if up_ >= 50.0 and not held50:                           # user: at 5 cm hold still 2 s and watch slip / area
                    held50 = True; HOLD2 = []
                    for h_ in range(8):
                        fstep(int(0.25/DT)); slh_ = float(np.median(np.linalg.norm((sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3] - ref_, axis=1))*1000)
                        psh_ = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq())); HOLD2.append(dict(t=0.25*(h_ + 1), slip_mm=round(slh_, 2), pad_area_mm2=round(float(psh_["area_mm2"]), 1), f_N=ff().round(3).tolist(), pen=pen()))
                    R_["hold_at_50mm"] = HOLD2
                    if HOLD2[-1]["pad_area_mm2"] < 10.0 or HOLD2[-1]["slip_mm"] > 8.0: lost = dict(during="hold_at_50mm", **HOLD2[-1]); break
        SWITCHED = [False]
        if a.fg_lift_arc > 0 and a.fg_arc_after <= 0: _arc_phase()
        UPC = [0.0]; HELD50 = [False]
        for k_ in range(0 if (a.fg_lift_arc > 0 and a.fg_arc_after <= 0) else 80):
            if UPC[0] >= 0.150 - 1e-6: break
            if a.fg_arc_after > 0 and UPC[0] >= a.fg_arc_after/1000.0 - 1e-6: SWITCHED[0] = True; break      # fgr: straight lift to ~35 mm, then flip round the fold
            dz_ = 0.002 if (a.fg_lift_fine > 0 and UPC[0] >= a.fg_lift_fine/1000.0 - 1e-6) else 0.005; UPC[0] += dz_      # fgr: sudden loss between 45 and 50 mm -> finer, slower steps from fg_lift_fine
            T_ = fT().copy(); T_[:3, :3] = CMD[0][:3, :3]; T_[2, 3] = CMD[0][2, 3] + dz_; T_[:3, 3][:2] = CMD[0][:3, 3][:2]
            if a.fg_lift_away > 0 and G2[0] is not None:                 # fgf runs: the straight-up lift met the parked support hand at 40 mm -> tilt the lift away from it
                aw_ = (fT()[:3, 3] - G2[0].T()[:3, 3])[:2]; aw_ /= max(1e-9, np.linalg.norm(aw_)); T_[:2, 3] += aw_*dz_*a.fg_lift_away
            if a.fg_lift_rot:                                            # fgw/fgb: the patch creeps out along the finger axis -> turn the hand about the pinch point while lifting
                axn_, dg_ = a.fg_lift_rot.split(":"); ax_ = CMD[0][:3, {"x": 0, "c": 1, "d": 2}[axn_]]; an_ = math.radians(float(dg_))*dz_/0.005     # x: pad normal x finger axis, c: closing axis, d: finger axis
                if abs(sum(math.degrees(an2_) for an2_ in ROT_DONE)) < a.fg_lift_rot_max:
                    K_ = np.array([[0, -ax_[2], ax_[1]], [ax_[2], 0, -ax_[0]], [-ax_[1], ax_[0], 0]]); dR_ = np.eye(3) + math.sin(an_)*K_ + (1 - math.cos(an_))*K_ @ K_
                    tp_ = T_[:3, 3] + T_[:3, 2]*TIP; T_[:3, :3] = dR_ @ T_[:3, :3]; T_[:3, 3] = tp_ - T_[:3, 2]*TIP; ROT_DONE.append(an_)
            if PIN2[0] is not None:
                T2n_ = G2[0].CMD.copy(); T2n_[:3, 3] += T_[:3, 3] + T_[:3, 2]*TIP - (CMD[0][:3, 3] + CMD[0][:3, 2]*TIP)       # second pinch follows the first pinch point
                e2_ = go_both(T_, T2n_, v=(0.005 if dz_ < 0.005 else 0.02), settle=(0.3 if dz_ < 0.005 else 0.1)); e_ = (e2_[0], 0.0)
            else:
                e_ = fgo(T_, v=(0.005 if dz_ < 0.005 else 0.02), w=math.radians(20), settle=(0.3 if dz_ < 0.005 else 0.1))
            sl_ = float(np.median(np.linalg.norm((sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3] - ref_, axis=1))*1000); ps_ = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq()))
            LIFT.append(dict(up_mm=round(UPC[0]*1000, 1), slip_mm=round(sl_, 2), pad_area_mm2=round(float(ps_["area_mm2"]), 1), q_mm=(fq()*1000).round(2).tolist(), f_N=ff().round(3).tolist(),
                             exposure=round(mug_vis(), 1), cover=flap_cover().get(FGf.name), err=[round(e_[0], 1), round(e_[1], 1)]))
            if a.fg_state:                                               # every lift step: penetration, actual edge / flap rise, support clearance
                if a.fg_width_scale != 1 or a.fg_trace_slip:
                    LIFT[-1]["wide_area_mm2"] = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq()), width_scale=a.fg_width_scale)["area_mm2"]
                LIFT[-1]["rot_deg"] = round(sum(math.degrees(x_) for x_ in ROT_DONE), 1)
                if PIN2[0] is not None:
                    T2c_ = G2[0].T(); q2c_ = G2[0].q(); LIFT[-1]["pinch2"] = dict(slip_mm=round(float(np.median(np.linalg.norm((sheet_pts()[PIN2[0]] - T2c_[:3, 3]) @ T2c_[:3, :3] - REF2[0], axis=1))*1000), 2),
                                                                                   pad_area_mm2=round(float(_pad_state(sheet_pts(), TRI, T2c_, float(q2c_[0]), float(q2c_[1]))["area_mm2"]), 1))
                if a.fg_unload_step > 0: g2near(); LIFT[-1]["support_bodies"] = dict(G2N)
                LIFT[-1].update(pinw())
                LIFT[-1].update(pen=pen(), edge_rise_mm=round(float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000), 1), flap_rise_med_mm=round(float(np.median(sheet_pts()[flap_ids, 2] - P_wrap[flap_ids, 2])*1000), 1),
                                cmax={k: round(v, 1) for k, v in FCMAX.items() if v > 0.5}); P("FLOAT_LIFT %s" % json.dumps(LIFT[-1], default=float))
            if a.fg_gather is not None:
                LIFT[-1].update(lift_sample())
                P("FLOAT_LIFT", LIFT[-1])
                if invalid_lift(LIFT[-1]):
                    lost = LIFT[-1]
                    break
            elif a.fg_trace_slip:
                sample = LIFT[-1]
                if ps_["area_mm2"] < 10.0 or sl_ > 8.0:
                    R_.setdefault("first_failed_check", sample.copy())
                if sample["wide_area_mm2"] < 10 or min(sample["pen"][::2]) < 0 or sl_ > 20:
                    lost = dict(during="trace_stop", **sample)
                    break
            elif ps_["area_mm2"] < 10.0 or sl_ > 8.0:
                lost = LIFT[-1]
                break
            if a.fg_pinch2 > 0 and not P2[0] and UPC[0] >= a.fg_pinch2/1000.0 - 1e-6 and G2[0] is not None:     # single pinch tops out at ~40-45 mm -> add a second pinch
                P2[0] = True; g2 = G2[0]; P2D = dict(at_up_mm=round(UPC[0]*1000, 1))
                def s1_(): return round(float(np.median(np.linalg.norm((sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3] - ref_, axis=1))*1000), 2)                                               # with the support gripper on the raised edge
                import subprocess
                _qn = os.path.splitext(OUTP)[0] + "_p2plan.npz"; _qj = os.path.splitext(OUTP)[0] + "_p2plan.json"
                np.savez_compressed(_qn, P=sheet_pts(), P_before=Pw0_, tri=TRI, G=Gf_, TR=fT(), qR=fq(), IF=np.array([0, 1]), v=int(v_), mug=mug_T(), mug0=_M0)   # the holding pinch gripper = "other hand"
                _env = dict(os.environ, RCLEAR=str(a.fg_rclear), HD_STEP="30", DI_MAX="16", DI_SKIP="1", DI_BOTH="1", EL_LIST="45,55,65,75", FLAP="j35", Q_CLOSE=str(max(a.fg_close, 6.5)),
                            Q_OPEN_LIST="15,19,20.6", OFF_MAX="35", RARM="0", LARM="0", SUP_MM="160", CARTON_MARGIN=str(a.fg_rclear), HULL="1")
                _h = os.path.dirname(os.path.abspath(__file__))
                _rc = subprocess.run(["/isaac-sim/test_scripts/isaacsim6/venv/bin/python", os.path.join(_h, "crease", "handover_plan3.py"), _qn, os.path.join(_h, "crease", "runs", "d0_A_scene.npz"),
                                      os.path.join(_h, "crease", "runs", "d0_A.npz"), _qj], env=_env, stdout=open(_qj + ".log", "w"), stderr=subprocess.STDOUT, timeout=1800)
                FE2 = []; P("P2_PLAN rc %d g2 cmd %s act %s slip1 %s contacts %s" % (_rc.returncode, (g2.CMD[:3, 3]*1000).round(1).tolist(), (g2.T()[:3, 3]*1000).round(1).tolist(), s1_(), json.dumps(FCMAXS)))
                if _rc.returncode == 0:
                    _pj = json.load(open(_qj)); FE2 = [f2_ for f2_ in _pj["feasible"] if f2_["right_clear_mm"] >= 12.0 and abs(int(f2_["v"]) % Gf_ - int(v_) % Gf_) >= 4]
                    def _inside(f_):                                              # lid hits: e1/e3 palm over +x lid, h1/h2 finger over -y lid, i1 palm on the +x lid at the grasp pose
                        t_ = np.array(f_["tip"], float); d_ = np.array(f_["approach"], float); c_ = np.array(f_["closing"], float); x_ = np.cross(c_, d_); q_ = float(f_["q_open_mm"])/1000.0
                        for sx_ in np.linspace(0.0, 0.16, 17):                    # along the whole approach: palm box corners (+-105 mm along x, +-35 mm along the closing axis, 0-65 mm toward
                            h_ = t_ - d_*(sx_ + TIP)                              # the fingers) and finger points; any point below 1.03 m must lie over the carton opening (8 mm margin)
                            P_ = [h_ + x_*aa_ + c_*bb_ + d_*ee_ for aa_ in (-0.105, 0.105) for bb_ in (-0.035, 0.035) for ee_ in (0.0, 0.065)] + [t_ - d_*(sx_ + bk_) + c_*q_*sg_ for bk_ in (0.0, 0.06) for sg_ in (1, -1)]
                            for p_ in P_:
                                if p_[2] < 1.03 and not (BOX_MIN[0] + 0.008 < p_[0] < BOX_MAX[0] - 0.008 and BOX_MIN[1] + 0.008 < p_[1] < BOX_MAX[1] - 0.008): return False
                        return True
                    P2D["n_before_inside_filter"] = len(FE2); FE2 = [f_ for f_ in FE2 if _inside(f_)]
                    FE2.sort(key=lambda f_: (f_["off_normal"] > 10, -f_["bite_mm"], f_["off_normal"], -f_["right_clear_mm"])); P2D["n_feasible"] = len(FE2); P2D["rejections"] = dict(sorted(_pj["rejections"].items(), key=lambda t: -t[1])[:5])
                else: P2D["planner_error"] = _rc.returncode
                if FE2:
                    f2 = FE2[0]; v2 = int(f2["v"]); d2 = np.array(f2["approach"], float); c2 = np.array(f2["closing"], float); R2g = np.c_[np.cross(c2, d2), c2, d2]
                    P2D["target"] = {k: f2[k] for k in ("v", "el", "hd", "off_normal", "bite_mm", "q_open_mm", "right_clear_mm")}
                    def h2at(tip_, back_=0.0): T_ = np.eye(4); T_[:3, :3] = R2g; T_[:3, 3] = tip_ - d2*back_ - R2g[:, 2]*TIP; return T_
                    tip2_ = sheet_pts()[v2] + d2*float(f2["bite_mm"])/1000.0
                    for _k in range(6):                                          # fgr p2/p3: backing out along the hand axis drove the palm into the +x lid (100 N) -> leave along
                        T_ = g2.CMD.copy(); T_[:3, 3] -= T_[:3, 1]*0.005; P("P2_LEAVE cmd %s act %s slip1 %s contacts %s" % ((T_[:3, 3]*1000).round(1).tolist(), (g2.T()[:3, 3]*1000).round(1).tolist(), s1_(), json.dumps(FCMAXS)))
                        g2.go(T_, v=0.01, settle=0.05)       # -closing axis (inward and up, away from the lid) in 5 mm steps
                    P2D["after_leave_contacts"] = dict(FCMAXS)
                    g2.fingers(float(f2["q_open_mm"]), 0.4); Hh_ = h2at(tip2_, 0.16); Hh_[2, 3] += 0.06; zs_ = max(1.25, Hh_[2, 3] + 0.05)        # d3: the straight move to the approach
                    T_ = g2.CMD.copy(); T_[2, 3] = zs_; g2.go(T_, v=0.08, settle=0.05); P("P2_WAY up %s slip1 %s contacts %s" % ((g2.T()[:3, 3]*1000).round(1).tolist(), s1_(), json.dumps(FCMAXS)))   # start crossed the +x lid -> go up first,
                    T_ = Hh_.copy(); T_[2, 3] = zs_; g2.go(T_, v=0.12, w=math.radians(60), settle=0.05); P("P2_WAY over %s slip1 %s contacts %s" % ((g2.T()[:3, 3]*1000).round(1).tolist(), s1_(), json.dumps(FCMAXS)))   # then over,
                    g2.go(Hh_, v=0.08, settle=0.05); P("P2_WAY pre %s slip1 %s contacts %s" % ((g2.T()[:3, 3]*1000).round(1).tolist(), s1_(), json.dumps(FCMAXS)))                          # then down to the line
                    g2.go(h2at(tip2_, 0.16), v=0.05, settle=0.05)                    # pinch 1 holds the flap alone meanwhile (j2: lost it during a slow second approach) -> faster
                    for bk_ in np.arange(0.15, -0.0001, -0.01):
                        g2.go(h2at(sheet_pts()[v2] + d2*float(f2["bite_mm"])/1000.0, max(0.0, bk_)), v=0.03, settle=0.0)
                        if int(round(bk_*1000)) % 30 == 0: P("P2_IN back %.0f mm slip1 %s contacts %s" % (bk_*1000, s1_(), json.dumps(FCMAXS)))
                    g2.fingers(a.fg_close, 0.6); fstep(int(0.3/DT))
                    T2h = g2.T(); q2_ = g2.q(); L2_ = (sheet_pts() - T2h[:3, 3]) @ T2h[:3, :3]
                    pin2 = np.where((np.abs(L2_[:, 0]) <= 0.010) & (np.abs(L2_[:, 1]) <= q2_.mean() - QOFF + 0.003) & (L2_[:, 2] >= TIP - 0.02) & (L2_[:, 2] <= TIP + 0.001))[0]
                    ps2_ = _pad_state(sheet_pts(), TRI, T2h, float(q2_[0]), float(q2_[1]))
                    try: f2n_ = np.abs(tn(g2.v.get_dof_projected_joint_forces()).reshape(-1)[g2.JF])
                    except Exception: f2n_ = np.zeros(2)
                    P2D.update(n_pinched=int(len(pin2)), pad_area_mm2=round(float(ps2_["area_mm2"]), 1), f_N=f2n_.round(3).tolist(), gap_mm=round(float((q2_.sum() - 2*QOFF)*1000), 2),
                               pinch1=dict(slip_mm=round(float(np.median(np.linalg.norm((sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3] - ref_, axis=1))*1000), 2),
                                           pad_area_mm2=round(float(_pad_state(sheet_pts(), TRI, fT(), *map(float, fq()))["area_mm2"]), 1)), contacts=dict(FCMAXS))
                    P2D["ok"] = bool(len(pin2) >= 2 and ps2_["area_mm2"] >= 10.0 and f2n_.min() >= 0.2)
                    if P2D["ok"]: PIN2[0] = pin2; REF2[0] = (sheet_pts()[pin2] - T2h[:3, 3]) @ T2h[:3, :3]
                R_["pinch2"] = P2D; P("FLOAT_PINCH2 %s" % json.dumps(P2D, default=float))
            if a.fg_force_keep > 0 and min(abs(ff())) < a.fg_force_keep and GQ[0] > 5.95:     # fgr fine runs: the weaker pad force fell 0.27 -> 0.20 N before every loss -> tighten the
                for _kk in range(3):                                                                 # close target 0.1 mm at a time (finger drive unchanged, 20 N cap), up to 0.3 mm per step
                    GQ[0] = max(5.9, GQ[0] - 0.1); fingers_to(GQ[0], 0.15); fstep(int(0.15/DT))
                    if min(abs(ff())) >= a.fg_force_keep or GQ[0] <= 5.95: break
                LIFT[-1]["close_target_mm"] = round(GQ[0], 2); LIFT[-1]["f_after_tighten_N"] = ff().round(3).tolist()
            if a.fg_rebite > 0 and ps_["area_mm2"] < a.fg_rebite and NRB[0] < a.fg_rebite_max:      # fgw_r3: the patch crept to the fingertips (area 55 -> 23.5) and pulled out at 45 mm ->
                NRB[0] += 1; q0r_ = float(fq().mean())*1000; P0r_ = sheet_pts().copy(); h0r_ = float(fT()[2, 3])       # re-bite: ease the fingers 1.5 mm, push the hand deeper along its approach, re-close
                fingers_to(q0r_ + 1.5, 0.1); T_ = CMD[0].copy(); T_[:3, 3] += CMD[0][:3, 2]*a.fg_rebite_mm/1000.0; fgo(T_, v=0.05, settle=0.0)
                fingers_to(a.fg_close, 0.3); fstep(int(0.3/DT))
                Thr_ = fT(); qr_ = fq(); Lr_ = (sheet_pts() - Thr_[:3, 3]) @ Thr_[:3, :3]
                pin = np.where((np.abs(Lr_[:, 0]) <= 0.010) & (np.abs(Lr_[:, 1]) <= qr_.mean() - QOFF + 0.003) & (Lr_[:, 2] >= TIP - 0.02) & (Lr_[:, 2] <= TIP + 0.001))[0]
                psr_ = _pad_state(sheet_pts(), TRI, Thr_, float(qr_[0]), float(qr_[1])); ref_ = (sheet_pts()[pin] - Thr_[:3, 3]) @ Thr_[:3, :3]
                RB_ = dict(at_up_mm=LIFT[-1]["up_mm"], n_pinched=int(len(pin)), pad_area_mm2=round(float(psr_["area_mm2"]), 1), f_N=ff().round(3).tolist(), q_mm=(qr_*1000).round(2).tolist(),
                           sheet_drop_mm=round(float(np.median(P0r_[flap_ids, 2] - sheet_pts()[flap_ids, 2]))*1000, 2), edge_rise_mm=round(float((sheet_pts()[vs_, 2] - Pw0_[vs_, 2])*1000), 1) if a.fg_state else None,
                           pen=pen(), cover=flap_cover().get(FGf.name), exposure=round(mug_vis(), 1))
                R_.setdefault("rebites", []).append(RB_); P("FLOAT_REBITE %s" % json.dumps(RB_, default=float))
                if len(pin) < 2 or psr_["area_mm2"] < 10.0: lost = dict(during="rebite", **RB_); break
            if UPC[0] >= 0.050 - 1e-6 and not HELD50[0]:
                HELD50[0] = True                                         # user: at 5 cm hold still 2 s and watch slip / area
                HOLD2 = []
                for h_ in range(8):
                    fstep(int(0.25/DT)); slh_ = float(np.median(np.linalg.norm((sheet_pts()[pin] - fT()[:3, 3]) @ fT()[:3, :3] - ref_, axis=1))*1000)
                    psh_ = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq())); HOLD2.append(dict(t=0.25*(h_ + 1), slip_mm=round(slh_, 2), pad_area_mm2=round(float(psh_["area_mm2"]), 1), f_N=ff().round(3).tolist()))
                    if a.fg_trace_slip:
                        sample = HOLD2[-1]
                        sample.update(pen=pen(), exposure=round(mug_vis(), 1),
                            wide_area_mm2=_pad_state(sheet_pts(), TRI, fT(), *map(float, fq()), width_scale=a.fg_width_scale)["area_mm2"])
                        P("TRACE_HOLD", json.dumps(sample))
                        if sample["pad_area_mm2"] < 10 or slh_ > 8:
                            R_.setdefault("first_failed_check", sample.copy())
                        if sample["wide_area_mm2"] < 10 or min(sample["pen"][::2]) < 0 or slh_ > 20:
                            lost = dict(during="trace_hold_stop", **sample)
                            break
                    if a.fg_gather is not None:
                        HOLD2[-1].update(lift_sample())
                        P("FLOAT_HOLD", HOLD2[-1])
                        if invalid_lift(HOLD2[-1]):
                            lost = dict(during="hold_at_50mm", **HOLD2[-1])
                            break
                R_["hold_at_50mm"] = HOLD2
                if lost is not None:
                    break
                if a.fg_trace_slip:
                    lost = dict(during="trace_end", **HOLD2[-1])
                    break
                if HOLD2[-1]["pad_area_mm2"] < 10.0: lost = dict(during="hold_at_50mm", **HOLD2[-1]); break
        if SWITCHED[0] and lost is None: R_["arc_from_mm"] = round(UPC[0]*1000, 1); _arc_phase()
        R_["lift"] = LIFT
        if lost is None:
            OUT = []
            for dp_ in ([] if a.fg_lift_arc > 0 else [(-out*0.05)]*3 + [np.array([0, 0, -0.04])]):     # the arc already carried the flap over the hinge
                T_ = CMD[0].copy(); T_[:3, 3] += dp_; e_ = fgo(T_, v=0.02, settle=0.2); ps_ = _pad_state(sheet_pts(), TRI, fT(), *map(float, fq()))
                OUT.append(dict(step=np.round(dp_, 3).tolist(), pad_area_mm2=round(float(ps_["area_mm2"]), 1), exposure=round(mug_vis(), 1), cover=flap_cover().get(FGf.name), err=[round(e_[0], 1), round(e_[1], 1)]))
                if ps_["area_mm2"] < 10.0: lost = OUT[-1]; break
            R_["carry"] = OUT
    R_["lost"] = lost
    if ok_:                                                               # release (clock starts at finger opening) and 3 s observation, the gripper backs off upward
        P_rel = sheet_pts().copy(); open_rel = np.linalg.norm(P_rel[flap_ids] - P_wrap[flap_ids], axis=1); SB = []; Tr0 = CMD[0].copy()
        for k_ in range(1, int(3.0/DT) + 1):
            tt_ = k_*DT
            if tt_ <= 0.6: FT[JF] = np.array([1, -1])*(a.fg_close/1000.0 + (0.040 - a.fg_close/1000.0)*tt_/0.6)
            elif tt_ <= 2.2: Td_ = Tr0.copy(); Td_[2, 3] += 0.08*(tt_ - 0.6)/1.6; FT[J6] = pose_to_q(Td_)
            fstep(1)
            if k_ % int(0.05/DT) == 0:
                Pn_ = sheet_pts(); back_ = open_rel - np.linalg.norm(Pn_[flap_ids] - P_wrap[flap_ids], axis=1)
                SB.append(dict(t=round(tt_, 2), back_ratio=round(float(np.median(back_)/max(1e-6, np.median(open_rel))), 3), exposure=round(mug_vis(Pn_), 1), cover=flap_cover(Pn_).get(FGf.name),
                               mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1)))
        pick = lambda t_: min(SB, key=lambda r: abs(r["t"] - t_))
        R_["release"] = dict(open_at_release_mm=round(float(np.median(open_rel))*1000, 1), back_at=dict(t0_1=pick(0.1), t1=pick(1.0), t3=pick(3.0)), trace=SB[::4])
    R_.update(contact_max=dict(FCMAX), mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 2), cover_after=flap_cover(), exposure_after=round(mug_vis(), 1))
    R_["result"] = ("released_after_carry" if (ok_ and lost is None) else ("lost_during_lift_or_carry" if ok_ else "no_verified_grip"))
    R_["args"].update(width_scale=a.fg_width_scale, trace_slip=a.fg_trace_slip)
    if a.fg_trace_slip and ok_:
        R_["result"] = "diagnostic_only"
    P("FLOAT_RESULT %s" % json.dumps(R_, default=float)); json.dump(R_, open(OUTP, "w"), indent=1, default=float)
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_float.npz", P_wrap=P_wrap, P_end=sheet_pts(), tri=TRI)
    if RAW is not None: RAW.close()
    LOG.close(); app.close(); sys.exit(0)
STAGES = []; STAGE_NO = [0]; EARLY_PLAN = [None]
def live_scene_npz(path):
    """current sheet + carton cubes + mug hulls at the current mug pose, in the scene-dump format used by the offline planners"""
    D0s = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "crease", "runs", "d0_A_scene.npz"), allow_pickle=True)
    D0e = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "crease", "runs", "d0_A.npz"), allow_pickle=True)
    dM = mug_T() @ np.linalg.inv(D0e["mug_end"]); hulls = [(dM @ np.c_[np.asarray(h, float), np.ones(len(h))].T).T[:, :3] for h in D0s["mug_hulls"]]
    Pn = sheet_pts(); np.savez_compressed(path, P0=Pn, tri=TRI, cubes=D0s["cubes"], mug_hulls=np.array(hulls, dtype=object), G=int(round(math.sqrt(len(Pn)))),
                                          box_min=BOX_MIN, box_max=BOX_MAX, floor=float(Pn[:, 2].min()))
def arms_home(TR0, TL0, Q0, QL0):
    """both hands up 100 mm, then a slow joint-space return to the start configuration (right hand held while the left moves and vice versa)"""
    HOLD_L[0] = hand_T_L(); fingers_L(40.0, 0.4, Tr=hand_T()); fingers(40.0, 0.4)          # unload first: open both hands in place so nothing is dragged on the way up
    T_ = hand_T(); T_[2, 3] += 0.10; go(T_, speed=0.05, settle=0.2)
    HOLD_L[0] = None; T_ = hand_T_L(); T_[2, 3] += 0.10; go_L(T_, speed=0.05, settle=0.2, Tr=hand_T())
    HOLD_L[0] = None; q0 = TGT.copy(); q0L = TGT_L.copy(); n_ = int(2.0/DT)
    for k_ in range(1, n_ + 1): TGT[:] = q0 + (Q0 - q0)*k_/n_; TGT_L[:] = q0L + (QL0 - q0L)*k_/n_; step(1, None)
    HOLD_L[0] = hand_T_L(); step(int(0.5/DT), hand_T())
if a.multi:
    import subprocess
    _here = os.path.dirname(os.path.abspath(__file__)); TR0, TL0, Q0, QL0 = hand_T(), hand_T_L(), TGT.copy(), TGT_L.copy()
    _M_unwrap0 = mug_T(); MULTI = dict(stages=[], cover_trace=[dict(t=round(NSTEP[0]*DT, 2), cover=flap_cover(), exposure=round(mug_vis(), 1))])
    opened = set(); tries = {}; TRIED = {}
    for k_st in range(a.max_stages):
        cov = flap_cover(); expo = mug_vis()
        if expo >= a.target_exposure: MULTI["stop"] = "exposure_reached"; break
        top = [f for f in ("j35", "j0") if f not in opened and cov.get(f, 0) > 3.0]
        order = top or [f for f in ("i0", "i35") if f not in opened and cov.get(f, 0) > 3.0]          # actual layer order: j-flaps over i-flaps
        order = [f for f in order if tries.get(f, 0) < a.tries_per_flap]
        if not order: MULTI["stop"] = "no_flap_left_to_try"; break
        sn_ = os.path.splitext(OUTP)[0] + "_live_s%d.npz" % k_st; live_scene_npz(sn_); ls_ = sn_.replace(".npz", "_lift.json")
        subprocess.run(["/isaac-sim/test_scripts/isaacsim6/venv/bin/python", os.path.join(_here, "crease", "lift_plan.py"), sn_, ls_], env=dict(os.environ, FLAPS=",".join(order)),
                       stdout=open(ls_ + ".log", "w"), stderr=subprocess.STDOUT)
        try: allsites = json.load(open(ls_))
        except Exception: allsites = []
        has = [f for f in order if any(r["flap"] == f for r in allsites)]
        rec = dict(stage=k_st, candidates=order, cover_before=cov, exposure_before=round(expo, 1), sites_per_flap={f: sum(r["flap"] == f for r in allsites) for f in order})
        if not has: rec["result"] = "no_lift_site_on_live_state"; MULTI["stages"].append(rec); P("STAGE %s" % json.dumps(rec)); MULTI["stop"] = "no_lift_site"; break
        flap = max(has, key=lambda f: cov.get(f, 0)); tries[flap] = tries.get(flap, 0) + 1; rec["flap"] = flap
        sites = sorted([r for r in allsites if r["flap"] == flap], key=lambda r: (r["orient"] != "close_outward", -r["below_mm"]))
        pref = {5025: 0, 4988: 1, 4987: 2} if flap == "j35" else {}
        tried_v = TRIED.setdefault(flap, [])
        sites = sorted(sites, key=lambda r: ((r["v"], r["below_mm"]) in tried_v, r["v"] in [t[0] for t in tried_v], pref.get(r["v"], 9)))   # untried edge points first; empirically good j35 points first
        site = sites[0]; tried_v.append((site["v"], site["below_mm"]))
        a.lift_orient = "out" if site["orient"] == "close_outward" else "edge"; a.lift_below = site["below_mm"]/1000.0
        _Pp = sheet_pts(); rec["site"] = dict(v=site["v"], orient=site["orient"], below_mm=site["below_mm"])
        STAGE_NO[0] = k_st
        try: flap_stage(flap, site["v"]); rec["result"] = "returned_without_result"
        except StageEnd as se_:
            rec["result"] = se_.reason; inf = se_.info or {}
            rel = inf.get("release") or {}; b3 = (rel.get("back_at") or {}).get("t3", {})
            rec["release"] = dict(open_at_release_mm=rel.get("open_at_release_mm"), back_ratio_3s=b3.get("back_ratio"), exposure_3s=b3.get("exposure"))
            if se_.reason == "opened_and_released" and b3.get("back_ratio", 1.0) <= 0.30: opened.add(flap)
        rec["cover_after"] = flap_cover(); rec["exposure_after"] = round(mug_vis(), 1)
        rec["mug_move_unwrap_mm"] = round(float(np.linalg.norm(mug_T()[:3, 3] - _M_unwrap0[:3, 3])*1000), 1)
        MULTI["stages"].append(rec); P("STAGE %s" % json.dumps(rec, default=float))
        arms_home(TR0, TL0, Q0, QL0)
        if rec["mug_move_unwrap_mm"] > 20.0: MULTI["stop"] = "D4_mug_moved_%.1f_mm" % rec["mug_move_unwrap_mm"]; break      # D4 violated: later stages would start from a displaced mug
        MULTI["cover_trace"].append(dict(t=round(NSTEP[0]*DT, 2), cover=flap_cover(), exposure=round(mug_vis(), 1)))
        json.dump(MULTI, open(os.path.splitext(OUTP)[0] + "_multi.json", "w"), default=float, indent=1)
    MULTI["opened"] = sorted(opened); MULTI["final_exposure"] = round(mug_vis(), 1)
    MULTI["mug_move_unwrap_mm"] = round(float(np.linalg.norm(mug_T()[:3, 3] - _M_unwrap0[:3, 3])*1000), 1)
    P("MULTI_RESULT %s" % json.dumps({k: MULTI[k] for k in ("opened", "final_exposure", "mug_move_unwrap_mm")}, default=float))
    json.dump(MULTI, open(os.path.splitext(OUTP)[0] + "_multi.json", "w"), default=float, indent=1)
    LOG.close(); app.close(); sys.exit(0)
if a.lift_v >= 0 and not a.multi:
    try: flap_stage(a.lift_flap, a.lift_v)
    except StageEnd as se_: STAGES.append(dict(flap=a.lift_flap, result=se_.reason))
    try: json.dump(dict(args=vars(a), driver=DRIVER_VERSION, stages=STAGES, mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 2),
                        pen_cols="t, phase, finger q mm, [per finger L,R: min signed distance mm (neg = mid-surface inside the finger hull), n inside, n within 2 mm]", pen=PEN), open(OUTP, "w"), default=float)   # lift-only runs used to exit without a json (pc_* r1 lost their trace)
    except Exception as ex_: P("lift-only json dump failed: %s" % ex_)
    LOG.close(); app.close(); sys.exit(0)
if a.drag_flap:
    Gd = int(round(math.sqrt(len(_Pp)))); kfd = max(1, a.refine); Pg_ = _Pp.reshape(Gd, Gd, 3)
    er = Gd - 1 if a.drag_flap == "j35" else 0; ir = er - a.drag_rows if a.drag_flap == "j35" else er + a.drag_rows
    hr = Gd - 10*kfd if a.drag_flap == "j35" else 10*kfd                         # approximate hinge row
    vD = ir*Gd + Gd//2; pD = _Pp[vD].copy(); hd = _Pp[hr*Gd + Gd//2] - _Pp[er*Gd + Gd//2]; hd[2] = 0.0; hd /= np.linalg.norm(hd)
    cl_ = np.cross([0, 0, 1.0], hd); RdD = np.c_[np.cross(cl_, [0, 0, -1.0]), cl_, [0, 0, -1.0]]     # hand body across the drag direction
    TrR = hand_T(); T_L0 = hand_T_L(); fingers_L(6.2, 0.5, Tr=TrR); _Md = mug_T()
    eD1 = go_L(hand_pose_for_tip(pD + np.array([0, 0, 0.10]), RdD), speed=0.2, settle=0.4, Tr=TrR)
    eD2 = go_L(hand_pose_for_tip(pD - np.array([0, 0, a.drag_depth/1000.0]), RdD), speed=0.02, settle=0.4, Tr=TrR)
    P_press = sheet_pts().copy()
    eD3 = go_L(hand_pose_for_tip(pD - np.array([0, 0, a.drag_depth/1000.0]) + hd*a.drag_mm/1000.0, RdD), speed=0.01, settle=0.5, Tr=TrR)
    P_drag = sheet_pts().copy()
    eD4 = go_L(hand_pose_for_tip(pD + hd*a.drag_mm/1000.0 + np.array([0, 0, 0.12]), RdD), speed=0.05, settle=0.3, Tr=TrR)
    eD5 = go_L(T_L0, speed=0.1, settle=0.3, Tr=TrR)                     # back to the left home pose, out of the right arm's way
    step(int(2.0/DT), TrR); _Pp = sheet_pts()
    mv = np.linalg.norm(_Pp - P_press, axis=1)
    DR = dict(flap=a.drag_flap, vD=int(vD), pD=pD.round(4).tolist(), dir=hd.round(3).tolist(), ik=[eD1, eD2, eD3, eD4], vD_moved_mm=round(float(np.linalg.norm(P_drag[vD] - P_press[vD])*1000), 1),
              edge_moved_after_lift_mm=round(float(np.median(mv[er*Gd:(er + 1)*Gd])*1000), 1), exposure=round(mug_vis(_Pp), 1),
              mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1), stretch=round(edge_ratios(_Pp)[0], 4))
    P("DRAG_RESULT %s" % json.dumps(DR)); json.dump(DR, open(os.path.splitext(OUTP)[0] + "_drag.json", "w"))
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_drag.npz", P_press=P_press, P_drag=P_drag, P_after=_Pp, tri=TRI)
if a.ridge2:
    Pg = _Pp.reshape(G, G, 3); ecen = Pg[-1][G//2 - 4:G//2 + 4].mean(0); outd = np.array([-1.0, 0, 0]); wallx = float(BOX_MIN[0])   # flap j35 folds from the -x wall
    from scipy.spatial import cKDTree as _K3
    def surf_z(pt, P_):
        kd = _K3(P_[:, :2]); nb = kd.query_ball_point(pt[:2], 0.012); return float(P_[nb, 2].max()) if nb else float(pt[2])
    Rdown = np.c_[[0, 1.0, 0], [-1.0, 0, 0], [0, 0, -1.0]]          # hand x = +y, closing (hand y) = -x... columns: x_h, y_h, z_h
    Rdown = np.c_[np.cross([1.0, 0, 0], [0, 0, -1.0]), [1.0, 0, 0], [0, 0, -1.0]]   # closing along x, approach straight down
    EV2 = {}
    def snap2(tag, **kw):
        Pn = sheet_pts(); Th = hand_T(); q = qpos(); Lh = (np.linalg.inv(Th) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]; face = q[IF[0]] - QOFF
        between = int(((np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= face + 0.0065) & (Lh[:, 2] >= TIP - 0.08) & (Lh[:, 2] <= TIP + 0.003)).sum())
        try: ff = tn(arm.get_dof_projected_joint_forces()).reshape(-1)[IF].round(3).tolist()
        except Exception: ff = None
        EV2[tag] = dict(t=round(NSTEP[0]*DT, 2), exposure=round(mug_vis(Pn), 1), between_pads_R=between, q_R_mm=(q[IF]*1000).round(2).tolist(), f_R_N=ff, handR=Th[:3, 3].round(4).tolist(), handL=hand_T_L()[:3, 3].round(4).tolist(),
                        mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1), **kw)
        P("[%6.2f s] %-12s %s" % (NSTEP[0]*DT, tag, EV2[tag])); return Pn
    # 1) LEFT presses near the free edge and drags toward the fold, then holds
    pL = np.array([ecen[0] + outd[0]*0.02, a.r2_yL, 0.0]); pL[2] = surf_z(pL, _Pp) - a.drag_press
    TGT_L[IF_L] = 0.0062; fingers_L(6.2, 0.6)
    eL1 = go_L(hand_pose_for_tip(pL + np.array([0, 0, 0.10]), Rdown), speed=0.2, settle=0.4)
    eL2 = go_L(hand_pose_for_tip(pL, Rdown), speed=0.02, settle=0.4); snap2("L_pressed", ik=[eL1, eL2])
    pL2 = pL + outd*a.drag; eL3 = go_L(hand_pose_for_tip(pL2, Rdown), speed=0.02, settle=0.6); P_r = snap2("L_dragged", ik=eL3)
    # 2) RIGHT finds the ridge crest between the drag point and the wall at y = r2_yR and pinches it face-on from above
    sel = (np.abs(P_r[:, 1] - a.r2_yR) < 0.02) & (P_r[:, 0] > wallx + a.r2_xmin) & (P_r[:, 0] < pL2[0] - 0.01)
    assert sel.any(), 'ridge2: empty crest search window (x > wall + r2_xmin and x < left tip - 10 mm); no blind fallback'
    crest = P_r[sel][np.argmax(P_r[sel, 2])]
    _sel0 = (np.abs(_Pp[:, 1] - a.r2_yR) < 0.02) & (_Pp[:, 0] > wallx + a.r2_xmin) & (_Pp[:, 0] < pL2[0] - 0.01)
    EV2["crest_prominence_mm"] = round(float((crest[2] - (np.median(_Pp[_sel0, 2]) if _sel0.any() else crest[2]))*1000), 1)   # crest height above the same window before the drag
    EV2["crest_local_rise_mm"] = round(float((crest[2] - np.percentile(P_r[sel, 2], 20))*1000), 1)
    P("RIDGE_CREST %s" % json.dumps(dict(crest=crest.round(4).tolist(), prominence_mm=EV2["crest_prominence_mm"], local_rise_mm=EV2["crest_local_rise_mm"], n_window=int(sel.sum()))))
    TGT[IF] = a.r2_open/1000.0; fingers(a.r2_open, 0.5)
    tipR = np.array([crest[0], a.r2_yR, crest[2] - a.r2_depth])
    eR1 = go(hand_pose_for_tip(tipR + np.array([0, 0, 0.12]), Rdown), speed=0.2, settle=0.4, phase="approach")
    eR2 = go(hand_pose_for_tip(tipR, Rdown), speed=0.02, settle=0.4, phase="press"); snap2("R_at_ridge", crest=crest.round(4).tolist(), ik=[eR1, eR2])
    T_g = hand_pose_for_tip(tipR, Rdown); fingers(a.g_close, 1.2); step(int(0.4/DT), T_g); snap2("R_closed")
    # 3) LEFT lets go (up and away) while RIGHT holds
    eL4 = go_L(hand_pose_for_tip(pL2 + np.array([0, -0.05, 0.12]), Rdown), speed=0.05, settle=0.4, Tr=T_g); snap2("L_released")
    # 4) RIGHT lifts and lays the flap over the -x wall, releases, retreats
    T_l = T_g.copy(); T_l[2, 3] += 0.05; go(T_l, speed=0.03, settle=0.3, phase="lift"); snap2("R_lifted")
    T_o = T_l.copy(); T_o[0, 3] = wallx - 0.05; T_o[2, 3] = max(T_l[2, 3], BOX_TOP + 0.04 + TIP); go(T_o, speed=0.03, settle=0.3, phase="open"); snap2("R_over_wall")
    T_d = T_o.copy(); T_d[2, 3] = BOX_TOP + 0.015 + TIP; go(T_d, speed=0.02, settle=0.5, phase="lay"); P_rel = snap2("R_laid")
    fingers(40.0, 1.0); T_u = T_d.copy(); T_u[2, 3] += 0.10; go(T_u, speed=0.03, settle=0.2, phase="retreat"); snap2("R_released")
    fl = np.arange((G - 10)*G, G*G); d_rel = np.linalg.norm(P_rel[fl] - _Pp[fl], axis=1); SB = []
    for kk in range(int(a.post/0.25)):
        step(int(0.25/DT), T_u); Pn = sheet_pts(); d_now = np.linalg.norm(Pn[fl] - _Pp[fl], axis=1)
        SB.append((round((kk + 1)*0.25, 2), round(float(np.median(d_rel - d_now)*1000), 1), round(float(np.median(d_now)*1000), 1), round(mug_vis(Pn), 1)))
    Pn = snap2("post")
    R2 = dict(events=EV2, springback=SB, flap_open_at_release_mm=round(float(np.median(d_rel)*1000), 1),
              springback_ratio=round(float(np.median(d_rel - np.linalg.norm(Pn[fl] - _Pp[fl], axis=1))/max(1e-6, np.median(d_rel))), 3))
    P("RIDGE2_RESULT", json.dumps(dict(open_mm=R2["flap_open_at_release_mm"], springback_ratio=R2["springback_ratio"], exposure_post=EV2["post"]["exposure"],
                                       held=[EV2[k]["between_pads_R"] for k in ("R_closed", "L_released", "R_lifted", "R_over_wall", "R_laid")]), default=float))
    json.dump(R2, open(os.path.splitext(OUTP)[0] + "_ridge2.json", "w"), default=float, indent=1)
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_ridge2.npz", P_rel=P_rel, P_post=Pn, P0=_Pp, tri=TRI)
    LOG.close(); app.close(); sys.exit(0)
if a.drag > 0:
    Pg = _Pp.reshape(G, G, 3); ecen = Pg[-1][G//2 - 4:G//2 + 4].mean(0) if a.g_flap == "j35" else Pg[0][G//2 - 4:G//2 + 4].mean(0)
    outd = np.array([-1.0, 0, 0]) if a.g_flap == "j35" else np.array([1.0, 0, 0])
    p0 = ecen + outd*a.drag_x0; _kd = __import__("scipy.spatial", fromlist=["cKDTree"]).cKDTree(_Pp[:, :2]); nb = _kd.query_ball_point(p0[:2], 0.012); zs = float(_Pp[nb, 2].max())
    z_h = np.array([0, 0, -1.0]); y_h = np.array([0, 1.0, 0]); x_h = np.cross(y_h, z_h); Rg = np.c_[x_h, y_h, z_h]      # closing along y, so the two closed fingers form a 46 mm wide bar along y
    TGT[IF] = 0.0062; fingers(6.2, 0.6)
    tip0 = np.array([p0[0], p0[1], zs - a.drag_press])
    e1 = go(hand_pose_for_tip(tip0 + np.array([0, 0, 0.10]), Rg), speed=0.2, settle=0.4, phase="approach")
    e2 = go(hand_pose_for_tip(tip0, Rg), speed=0.02, settle=0.4, phase="press")
    Ps = sheet_pts()
    e3 = go(hand_pose_for_tip(tip0 + outd*a.drag, Rg), speed=0.02, settle=0.5, phase="drag")
    Pd = sheet_pts()
    def profile(Pn):
        sel = np.abs(Pn[:, 1] - p0[1]) < 0.03; X = Pn[sel]; bins = np.arange(min(p0[0], p0[0] + outd[0]*0.2) - 0.02, max(p0[0], p0[0] + outd[0]*0.2) + 0.02, 0.01)
        return [(round(float(b)*1000), round(float(X[(X[:, 0] >= b) & (X[:, 0] < b + 0.01), 2].max())*1000) if ((X[:, 0] >= b) & (X[:, 0] < b + 0.01)).any() else None) for b in bins]
    e4 = go(hand_pose_for_tip(tip0 + outd*a.drag + np.array([0, 0, 0.10]), Rg), speed=0.03, settle=1.0, phase="lift")
    Pa = sheet_pts()
    DR = dict(ik=[e1, e2, e3, e4], start=tip0.round(4).tolist(), profile_before=profile(Ps), profile_dragged=profile(Pd), profile_after_lift=profile(Pa), exposure=[round(mug_vis(Ps), 1), round(mug_vis(Pd), 1), round(mug_vis(Pa), 1)],
              mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1))
    P("DRAG_RESULT", json.dumps(DR, default=float)); json.dump(DR, open(os.path.splitext(OUTP)[0] + "_drag.json", "w"), default=float)
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_drag.npz", Ps=Ps, Pd=Pd, Pa=Pa, tri=TRI)
    LOG.close(); app.close(); sys.exit(0)
if a.robot:
    # ---------------- gather-pinch opening of one flap (pure contact/friction; no attachments) ----------------
    G_ = G; Pg = _Pp.reshape(G_, G_, 3)
    edge = {"j0": Pg[0], "j35": Pg[-1], "i0": Pg[:, 0], "i35": Pg[:, -1]}[a.g_flap]
    ecen = edge[G_//2 - 4:G_//2 + 4].mean(0)                                   # middle of the free edge
    cx_, cy_ = 0.5*(BOX_MIN[0] + BOX_MAX[0]), 0.5*(BOX_MIN[1] + BOX_MAX[1])
    # which carton wall does this flap fold from: the side of its (unfolded) body = opposite of the free edge's offset from the far wall
    body = {"j0": Pg[3:8], "j35": Pg[-8:-3], "i0": Pg[:, 3:8], "i35": Pg[:, -8:-3]}[a.g_flap].reshape(-1, 3)
    d_ = body[:, :2].mean(0) - ecen[:2]; outdir = np.array([np.sign(d_[0]), 0, 0.0]) if abs(d_[0]) > abs(d_[1]) else np.array([0, np.sign(d_[1]), 0.0])
    wall = (BOX_MAX if outdir.sum() > 0 else BOX_MIN)[0 if outdir[0] != 0 else 1]
    gpt = ecen.copy(); k_ax = 0 if outdir[0] != 0 else 1
    gpt[k_ax] = ecen[k_ax] + a.g_frac*(wall - ecen[k_ax])
    from scipy.spatial import cKDTree as _K2
    _kd = _K2(_Pp[:, :2]); _nb = _kd.query_ball_point(gpt[:2], 0.012); zsurf = float(_Pp[_nb, 2].max()) if _nb else float(ecen[2])
    closing = outdir.copy(); z_h = np.array([0, 0, -1.0]); x_h = np.cross(closing, z_h); Rg = np.c_[x_h, closing, z_h]
    if a.g_flip: Rg = np.c_[-x_h, -closing, z_h]
    tip_c = np.array([gpt[0], gpt[1], zsurf - a.g_press])
    if a.g_pose:
        _gp = json.loads(a.g_pose); d_ap = np.array(_gp["approach"], float); c_cl = np.array(_gp["closing"], float)
        d_ap /= np.linalg.norm(d_ap); c_cl -= d_ap*(c_cl @ d_ap); c_cl /= np.linalg.norm(c_cl)
        Rg = np.c_[np.cross(c_cl, d_ap), c_cl, d_ap]; tip_c = np.array(_gp["tip"], float)
        if "v" in _gp and "ref" in _gp:                                          # track the edge (any refine; v/ref on this run's grid): shift the tip by this run's settled displacement of the swept edge vertex
            _sh = _Pp[int(_gp["v"])] - np.array(_gp["ref"], float); tip_c = tip_c + _sh
            P("g_pose tracking: edge vertex %d moved %s mm since the sweep; tip shifted" % (int(_gp["v"]), (_sh*1000).round(1).tolist()))
        P("g_pose from the feasibility sweep: edge %s, tip %s, approach %s (%.0f deg below horizontal), closing %s"
          % (_gp.get("edge"), tip_c.round(4).tolist(), d_ap.round(3).tolist(), math.degrees(math.asin(-d_ap[2])), c_cl.round(3).tolist()))
    P("ROBOT: flap %s, free-edge centre %s, opens toward %s (wall at %.3f); grasp at %s (surface z %.4f), closing along %s"
      % (a.g_flap, ecen.round(3).tolist(), outdir.tolist(), wall, tip_c.round(4).tolist(), zsurf, closing.tolist()))
    try: CVu = sv.create_rigid_contact_view([LF, RF, HAND], [["/World/mug", "/World/Box/base"]]*3, 0); NFILT = 2
    except Exception as _ex: CVu = sv.create_rigid_contact_view([LF, RF, HAND], [["/World/mug"]]*3, 0); NFILT = 1; P("contact view: carton filter unavailable (%s), mug only" % _ex)
    CFu = dict(max=np.zeros(3), box_max=np.zeros(3)); COLL = dict(first=None, hard=None, phase="")
    BODYN = ["left finger", "right finger", "palm"]
    _step_prev = step
    def step(n=1, Td=None):
        for _ in range(n):
            _step_prev(1, Td)
            try:
                Fm = np.linalg.norm(tn(CVu.get_contact_force_matrix(DT)).reshape(3, NFILT, 3), axis=2)      # (body, filter) current force
                CFu["max"] = np.maximum(CFu["max"], Fm[:, 0])
                if NFILT > 1: CFu["box_max"] = np.maximum(CFu["box_max"], Fm[:, 1])
                for b_ in range(3):
                    for f_ in range(NFILT):
                        if Fm[b_, f_] > 1.0 and COLL["first"] is None:
                            COLL["first"] = dict(t=round(NSTEP[0]*DT, 3), body=BODYN[b_], with_=("mug", "carton")[f_], F=round(float(Fm[b_, f_]), 2), phase=STATE.get("phase"))
                        lim = a.coll_abort if f_ == 0 else a.coll_abort_box
                        if Fm[b_, f_] > lim and COLL["hard"] is None:
                            COLL["hard"] = dict(t=round(NSTEP[0]*DT, 3), body=BODYN[b_], with_=("mug", "carton")[f_], F=round(float(Fm[b_, f_]), 2), phase=STATE.get("phase"))
            except Exception: pass
    EV = {}; SNAPS = {"settled": _Pp.copy()}
    def abort_run(reason, **kw):
        EV["abort"] = dict(reason=reason, coll_first=COLL["first"], coll_hard=COLL["hard"], mug_max=CFu["max"].round(2).tolist(), box_max=CFu["box_max"].round(2).tolist(), **kw)
        P("ABORT: %s %s" % (reason, json.dumps(EV["abort"], default=float)))
        json.dump(dict(aborted=reason, events=EV), open(OUTP, "w"), indent=1, default=float)
        np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS); LOG.close(); app.close(); sys.exit(0)
    _go_raw = go; _fingers_raw = fingers
    def safe_exit(reason="hard_contact"):
        try:
            _fingers_raw(max(a.g_qopen, 15.0), 0.3); Th_ = hand_T(); Tb_ = Th_.copy(); Tb_[:3, 3] -= Th_[:3, 2]*0.05; _go_raw(Tb_, speed=0.05, settle=0.1, phase="safe_exit")
        except Exception: pass
        abort_run(reason)
    def go(T1, speed=a.speed, settle=0.3, phase=None):
        r_ = _go_raw(T1, speed=speed, settle=settle, phase=phase)
        if COLL["hard"] is not None: safe_exit()
        return r_
    def fingers(q_mm, dur):
        _fingers_raw(q_mm, dur)
        if COLL["hard"] is not None: safe_exit()
    def strip_ids(flap=None):
        """vertices under the real 10 mm flush strip of the right hand (optionally only those of one flap)"""
        Pn = sheet_pts(); Th = hand_T(); q = qpos(); Lh = (np.linalg.inv(Th) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]; face = q[IF[0]] - QOFF
        m = (np.abs(Lh[:, 0]) <= 0.005) & (np.abs(Lh[:, 1]) <= max(face, 0.0) + 0.002) & (((Lh[:, 2] >= 0.122) & (Lh[:, 2] <= 0.142)) | ((Lh[:, 2] >= 0.152) & (Lh[:, 2] <= TIP)))
        if flap:
            Gq = int(round(math.sqrt(len(Pn)))); kf_ = max(1, a.refine); rr, cc = np.divmod(np.arange(len(Pn)), Gq)
            m &= {"j0": rr < 10*kf_, "j35": rr >= Gq - 10*kf_, "i0": cc < 10*kf_, "i35": cc >= Gq - 10*kf_}[flap]
        return np.where(m)[0]
    def hold_check(tag, follow_dir=None):
        """verified hold = target-flap vertices under the real strip, both finger forces above empty, pad gap above empty,
        and a 3 mm follow test (the pinched vertices move with the hand). Returns (ok, record)."""
        ids = strip_ids(a.g_flap); q = qpos(); gap = float((q[IF[0]] + q[IF[1]] - 2*QOFF)*1000); gap_empty = 2*(a.g_close/1000.0 - QOFF)*1000
        try:
            ff = tn(arm.get_dof_projected_joint_forces()).reshape(-1)[IF]
            fmin = float(np.abs(ff - F_EMPTY[0]).min()) if F_EMPTY[0] is not None else float(np.abs(ff).min())   # clamp = change from the empty close measured in free space in this run
        except Exception: fmin = 0.0
        rec = dict(n_strip_target=int(len(ids)), f_min_N=round(fmin, 3), gap_mm=round(gap, 2), gap_empty_mm=round(gap_empty, 2))
        ok = len(ids) >= a.hold_strip and fmin >= a.hold_f and gap >= gap_empty + a.hold_gap      # pad rig: one layer at 3/10/20 mm bite opens the gap by +0.18-0.24/+0.36-0.43/+0.59-0.63 mm
        if ok and follow_dir is not None:
            P0_ = sheet_pts()[ids].copy(); Th_ = hand_T(); T2 = Th_.copy(); T2[:3, 3] += follow_dir*0.003; _go_raw(T2, speed=0.01, settle=0.2, phase="follow")
            dmv = float(np.median((sheet_pts()[ids] - P0_) @ follow_dir))*1000; rec["follow_mm_of_3"] = round(dmv, 2); ok = ok and dmv >= 1.8
        if not ok and follow_dir is not None and len(ids) > 0:      # diagnostic only (does not change ok)
            P0_ = sheet_pts()[ids].copy(); Th_ = hand_T(); T2 = Th_.copy(); T2[:3, 3] += follow_dir*0.003; _go_raw(T2, speed=0.01, settle=0.2, phase="follow")
            rec["diag_follow_mm_of_3"] = round(float(np.median((sheet_pts()[ids] - P0_) @ follow_dir))*1000, 2)
        rec["ok"] = bool(ok); EV["hold_" + tag] = rec; P("HOLD_CHECK %s %s" % (tag, json.dumps(rec))); return ok, rec
    def snap(tag, **kw):
        Pn = sheet_pts(); Th = hand_T(); q = qpos()
        Lh = (np.linalg.inv(Th) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]; face = q[IF[0]] - QOFF
        between = int(((np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= face + 0.0065) & (Lh[:, 2] >= TIP - 0.08) & (Lh[:, 2] <= TIP + 0.003)).sum())
        pinched = int(((np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= max(face, 0.0) + 0.002) & (Lh[:, 2] >= TIP - 0.08) & (Lh[:, 2] <= TIP)).sum())   # vertices strictly between the pad faces
        strip = int(((np.abs(Lh[:, 0]) <= 0.005) & (np.abs(Lh[:, 1]) <= max(face, 0.0) + 0.002) & (((Lh[:, 2] >= 0.122) & (Lh[:, 2] <= 0.142)) | ((Lh[:, 2] >= 0.152) & (Lh[:, 2] <= TIP)))).sum())   # under the real flush finger strip (10 mm wide)
        try: ff = tn(arm.get_dof_projected_joint_forces()).reshape(-1)[IF].round(3).tolist()
        except Exception: ff = None
        EV[tag] = dict(t=round(NSTEP[0]*DT, 2), exposure=round(mug_vis(Pn), 1), between_pads=between, pinched=pinched, strip=strip, q_mm=(q[IF]*1000).round(2).tolist(), pad_gap_mm=round(float((q[IF[0]] + q[IF[1]] - 2*QOFF)*1000), 2), f_finger_N=ff,
                       hand=Th[:3, 3].round(4).tolist(), contact_max_N=CFu["max"].round(3).tolist(), mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1), **kw)
        SNAPS[tag] = Pn.copy()
        P("[%6.2f s] %-10s %s" % (NSTEP[0]*DT, tag, EV[tag]))
        ik_ = kw.get("ik")
        if ik_ is not None and (ik_[0] > 5.0 or ik_[1] > 3.0):
            P("ABORT: IK error %.1f mm / %.1f deg at %s" % (ik_[0], ik_[1], tag)); json.dump(dict(aborted=tag, events=EV), open(OUTP, "w"), indent=1, default=float)
            np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS); LOG.close(); app.close(); sys.exit(0)
        return Pn
    TGT[IF] = a.g_qopen/1000.0; fingers(a.g_qopen, 0.3)
    if not math.isnan(a.q7_seed): TGT[IA[6]] = a.q7_seed; step(int(1.0/DT), None); P("joint-7 seed %.2f rad before the approach" % a.q7_seed)
    _Pnow = sheet_pts()
    if "v" in _gp and "ref" in _gp:                                            # re-measure the edge right before descending (sheet/mug moved since the static scoring)
        _sh2 = _Pnow[int(_gp["v"])] - (tip_c - np.array(_gp["tip"], float) + np.array(_gp["ref"], float)); tip_c = tip_c + _sh2
        P("pre-descent re-measure: vertex %d is %s mm from where the pose expects it; tip shifted" % (int(_gp["v"]), (_sh2*1000).round(1).tolist()))
    try:                                                              # empty-close force baseline in free space (fingers close on nothing), then reopen
        fingers(a.g_close, 0.8); step(int(0.4/DT), hand_T()); F_EMPTY[0] = tn(arm.get_dof_projected_joint_forces()).reshape(-1)[IF].copy()
        EV["f_empty_N"] = F_EMPTY[0].round(3).tolist(); fingers(a.g_qopen, 0.8)
    except Exception as ex_: P("empty-close baseline failed: %s" % ex_)
    T_pre = hand_pose_for_tip(tip_c - Rg[:, 2]*0.12, Rg); err = go(T_pre, speed=0.2, settle=0.5, phase="approach"); snap("pre", ik_pre=err)
    if err[0] > 10.0 or err[1] > 5.0: abort_run("ik_pre", err=err)          # the pre-pose only needs to be roughly right (the descent re-solves IK; grasp still held to 5 mm / 3 deg)
    ASSIST = None; CVh = None
    if a.assist_L:
        try:
            _lh = [p_ for p_ in LNK_L if p_.endswith(("panda_hand", "panda_leftfinger", "panda_rightfinger"))]
            CVh = sv.create_rigid_contact_view([LF, RF, HAND], [_lh]*3, 0); P("hand-hand contact view: %s" % _lh)
        except Exception as ex_: P("hand-hand contact view unavailable: %s" % ex_)
    if a.assist_L and "v" in _gp:
        Gq_ = int(round(math.sqrt(len(sheet_pts())))); vj_, vi_ = divmod(int(_gp["v"]), Gq_)
        step_ = 1 if a.g_flap == "j0" else -1 if a.g_flap == "j35" else 0
        if a.assist_cols:                                             # beside the grasp along the edge (out of the right fingers' inward path)
            Pz_ = sheet_pts(); hR_ = hand_T()[:3, 3]; cands_ = []
            for sc_ in (1, -1):
                jj_, ii_ = (vj_ + step_*a.assist_rows, vi_ + sc_*a.assist_cols) if step_ else (vj_ + sc_*a.assist_cols, vi_ + (a.assist_rows if a.g_flap == "i0" else -a.assist_rows))
                if 0 <= jj_ < Gq_ and 0 <= ii_ < Gq_: cands_.append((float(np.linalg.norm((Pz_[jj_*Gq_ + ii_] - hR_)[:2])), jj_*Gq_ + ii_))
            vA = max(cands_)[1]                                       # the side farther from the right hand
        else:
            vA = (vj_ + step_*a.assist_rows)*Gq_ + vi_ if step_ else vj_*Gq_ + vi_ + (a.assist_rows if a.g_flap == "i0" else -a.assist_rows)
        Pz2_ = sheet_pts(); vAj_, vAi_ = divmod(int(vA), Gq_)
        vin_ = ((vAj_ + step_)*Gq_ + vAi_) if step_ else (vAj_*Gq_ + vAi_ + (1 if a.g_flap == "i0" else -1))
        cl_ = Pz2_[vin_] - Pz2_[vA]; cl_[2] = 0.0; cl_ = cl_/max(1e-9, np.linalg.norm(cl_))   # left closing axis = inward, so the 200 mm-wide hand body lies across the edge, not along it
        if a.assist_cols == 0: cl_ = np.cross([0, 0, 1.0], cl_)       # inboard press: hand body along the edge, its narrow side faces the right fingers coming inward
        RdownL = np.c_[np.cross(cl_, [0, 0, -1.0]), cl_, [0, 0, -1.0]]
        TrR = hand_T(); fingers_L(6.2, 0.5, Tr=TrR); pA = sheet_pts()[vA].copy()
        eA1 = go_L(hand_pose_for_tip(pA + np.array([0, 0, 0.10]), RdownL), speed=0.2, settle=0.4, Tr=TrR)
        z0 = float(pA[2]); dmax = 0.0; eA2 = None
        for k_ in range(int(a.assist_press/1.0) + 8):                 # 1 mm steps from 4 mm above the sheet to assist_press below
            tz = z0 + 0.004 - 0.001*k_
            if tz < z0 - a.assist_press/1000.0: break
            eA2 = go_L(hand_pose_for_tip(np.array([pA[0], pA[1], tz]), RdownL), speed=0.02, settle=0.1, Tr=TrR)
            dmax = max(dmax, z0 - float(sheet_pts()[vA][2]))
        ASSIST = dict(vA=int(vA), pA=pA.round(4).tolist(), ik_pre=eA1, ik_press=eA2, sheet_pressed_mm=round(dmax*1000, 1), mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1))
        EV["assist_L"] = ASSIST; P("ASSIST_L pressed %s" % json.dumps(ASSIST))
        if eA1[0] > 10 or (eA2 is not None and eA2[0] > 8 and dmax < 0.002): abort_run("assist_unreachable", assist=ASSIST)
    if a.servo_descent and "v" in _gp:
        # servo descent v2 (2026-12-19): no windup (track lag checked every step), bounded lateral correction (stays in the
        # path-checked corridor), closing-axis correction frozen once the fingers touch anything, abort on first finger/palm
        # contact with the mug during descent, and abort if v never reaches the strip.
        vT = int(_gp["v"]); Tc = hand_T().copy(); SVD = []; cum = np.zeros(2); yfrozen = False      # start from where the hand actually is
        try: f0 = tn(arm.get_dof_projected_joint_forces()).reshape(-1)[IF].copy()
        except Exception: f0 = np.zeros(2)
        arrived = False; why = None
        for k_ in range(80):                                   # up to 160 mm
            Pn_ = sheet_pts(); Lv = (np.linalg.inv(hand_T()) @ np.r_[Pn_[vT], 1.0])[:3]
            if a.servo_xoff:
                Gq2_ = int(round(math.sqrt(len(Pn_)))); vj2_, vi2_ = divmod(vT, Gq2_); vin2_ = (vj2_ - 1 if a.g_flap == "j35" else vj2_ + 1)*Gq2_ + vi2_
                Lin_ = (np.linalg.inv(hand_T()) @ np.r_[Pn_[vin2_], 1.0])[:3]; xt_ = -np.sign(Lin_[0] - Lv[0])*a.servo_xoff/1000.0
                Lv = Lv.copy(); Lv[0] -= xt_                                # servo on the offset target (Lv[0] = 0 means v sits xoff toward the outer side)
            dz = Lv[2] - (TIP - a.servo_bite/1000.0)
            if dz <= 0.001:
                if abs(Lv[0]) <= 0.002 or a.servo_center == 0: arrived = True; break
                dz = 0.0                                          # at depth but off-centre across the 10 mm strip: keep correcting x only
            try: fn = tn(arm.get_dof_projected_joint_forces()).reshape(-1)[IF]
            except Exception: fn = f0
            if not yfrozen and np.abs(fn - f0).max() > 0.1: yfrozen = True
            dx = float(np.clip(np.clip(0.8*Lv[0], -0.001, 0.001), -a.servo_lim/1000 - cum[0], a.servo_lim/1000 - cum[0]))     # <= 1 mm per step
            dy = 0.0 if yfrozen else float(np.clip(np.clip(0.8*Lv[1], -0.001, 0.001), -a.servo_lim/1000 - cum[1], a.servo_lim/1000 - cum[1]))
            cum += [dx, dy]
            Tc = Tc.copy(); Tc[:3, 3] += Rg[:, 0]*dx + Rg[:, 1]*dy + Rg[:, 2]*min(0.002, dz); _go_raw(Tc, speed=0.02, settle=0.05, phase="press")
            lag = float(np.linalg.norm(hand_T()[:3, 3] - Tc[:3, 3]))*1000
            hh_ = None
            if ASSIST is not None:                                     # right-vs-left proximity (link origins) and right-vs-left-hand contact force
                try:
                    LR_ = tn(arm.get_link_transforms()).reshape(-1, 7)[:, :3]; LL_ = tn(armL.get_link_transforms()).reshape(-1, 7)[:, :3]
                    D_ = np.linalg.norm(LR_[:, None, :] - LL_[None, :, :], axis=2); ia_, ib_ = np.unravel_index(np.argmin(D_), D_.shape)
                    hh_ = [round(float(D_[ia_, ib_])*1000, 1), LNK[ia_].split("/")[-1], LNK_L[ib_].split("/")[-1]]
                    if CVh is not None: hh_.append(round(float(np.linalg.norm(tn(CVh.get_contact_force_matrix(DT)).reshape(3, -1, 3), axis=2).max()), 2))
                except Exception as ex_: hh_ = [str(ex_)[:60]]
            SVD.append([round(float(x)*1000, 1) for x in Lv] + [round(lag, 1), int(yfrozen)] + ([hh_] if hh_ is not None else []))
            if COLL["first"] is not None and COLL["first"].get("with_") == "mug":
                # D5 records mug contact, it does not forbid it: stop descending; close here only if v is already between the pads
                inband = (0.152 <= Lv[2] <= TIP - 0.0015) or (0.122 <= Lv[2] <= 0.142)       # flush bands of the CustomGripper face (142-152 mm is recessed)
                if inband and abs(Lv[0]) <= 0.005 and COLL["hard"] is None:
                    arrived = True; EV["servo_stop_on_contact"] = dict(v_local_mm=[round(float(x)*1000, 1) for x in Lv], contact=COLL["first"]); break
                why = "descent_contact_mug"; break
            if COLL["hard"] is not None: why = "hard_contact"; break
            if (lag > 4.0 and yfrozen) or lag > 8.0: why = "servo_lag"; break      # free-space IK lag seen up to 4.3 mm; 245_n jumped 10 -> 53 mm in one step and hit the mug at 2442 N      # lag with the fingers loaded = blocked by contact; free-space lag is the arm's IK error near its reach limit
            if abs(Lv[0]) > 0.005 + 1e-4 and abs(cum[0]) >= a.servo_lim/1000 - 1e-6: why = "servo_off_corridor"; break
        EV["servo_descent"] = dict(steps=len(SVD), first=SVD[:1], last=SVD[-3:], trace=SVD[::5], cum_mm=(cum*1000).round(1).tolist(), yfrozen=yfrozen, arrived=arrived, why=why)
        P("SERVO_DESCENT %s" % json.dumps(EV["servo_descent"]))
        if why is not None: safe_exit(why)
        if not arrived: safe_exit("servo_not_arrived")
        T_g = hand_T(); err = (0.0, 0.0); snap("pressed", ik=err)
    else:
        T_g = hand_pose_for_tip(tip_c, Rg); err = go(T_g, speed=0.02, settle=0.5, phase="press"); snap("pressed", ik=err)
    if "v" in _gp:                                                     # sheet normal near v vs the closing axis (friction cone 0.8 = 39 deg)
        Pn_t = sheet_pts(); Gt_ = int(round(math.sqrt(len(Pn_t)))); vjt, vit = divmod(int(_gp["v"]), Gt_); jt = vjt - 2 if a.g_flap == "j35" else vjt + 2
        e_t = Pn_t[vjt*Gt_ + min(vit + 2, Gt_ - 1)] - Pn_t[vjt*Gt_ + max(vit - 2, 0)]; i_t = Pn_t[jt*Gt_ + vit] - Pn_t[vjt*Gt_ + vit]; n_t = np.cross(e_t, i_t); n_t /= np.linalg.norm(n_t)
        tilt_ = float(np.degrees(np.arccos(min(1.0, abs(n_t @ hand_T()[:3, 1]))))); EV["tilt_at_press_deg"] = round(tilt_, 1); P("TILT_AT_PRESS %.1f deg" % tilt_)
        if tilt_ > a.max_tilt: abort_run("sheet_tilt_at_press", tilt_deg=round(tilt_, 1))
    if "v" in _gp:                                                     # close trace: the target vertex and its 2 inboard neighbours in the hand frame every 0.1 s
        Pq_ = sheet_pts(); Gc_ = int(round(math.sqrt(len(Pq_)))); vjc, vic = divmod(int(_gp["v"]), Gc_); sc_ = -1 if a.g_flap == "j35" else 1
        CIDS = [int(_gp["v"]), (vjc + sc_)*Gc_ + vic, (vjc + 2*sc_)*Gc_ + vic]; CTR = []; q0c = TGT[IF].copy()
        for kc in range(15):
            TGT[IF] = q0c + (a.g_close/1000.0 - q0c)*(kc + 1)/15; step(int(0.1/DT), T_g)
            Li_ = (np.linalg.inv(hand_T()) @ np.c_[sheet_pts()[CIDS], np.ones(3)].T).T[:, :3]*1000
            try: fc_ = tn(arm.get_dof_projected_joint_forces()).reshape(-1)[IF].round(3).tolist()
            except Exception: fc_ = None
            CTR.append(dict(t=round((kc + 1)*0.1, 1), q_mm=(qpos()[IF]*1000).round(2).tolist(), f=fc_, pts=Li_.round(1).tolist()))
        EV["close_trace"] = CTR; step(int(0.5/DT), T_g); snap("closed")
    else:
        fingers(a.g_close, 1.5); step(int(0.5/DT), T_g); snap("closed")
    if ASSIST is not None:                                            # left lets go before the hold is judged
        TL_ = hand_T_L(); TL_[2, 3] += 0.10; eA3 = go_L(TL_, speed=0.05, settle=0.5, Tr=T_g); ASSIST["ik_lift"] = eA3; snap("assist_lifted")
    def is_empty(e_):          # nothing between the pad faces (gap alone cannot tell: with a force-style close both rest near the joint limit)
        return e_.get("pinched", 0) == 0
    _ffc = EV["closed"].get("f_finger_N") or [0, 0]
    _try = 0
    while is_empty(EV["closed"]) and _try < 3 and (a.peel_total > 0 or a.regrasp > 0):
        _try += 1; fingers(a.g_qopen, 0.4); T_b = T_g.copy(); T_b[:3, 3] -= Rg[:, 2]*0.015; go(T_b, speed=0.02, settle=0.2, phase="retry")
        T_g = T_b.copy(); T_g[:3, 3] += Rg[:, 2]*0.015; go(T_g, speed=0.01, settle=0.3, phase="retry")   # same (sweep-validated) depth; snap("retry%d_in" % _try)
        fingers(a.g_close, 1.0); step(int(0.4/DT), T_g); snap("retry%d_closed" % _try); EV["closed"] = EV["retry%d_closed" % _try]; _ffc = EV["closed"].get("f_finger_N") or [0, 0]
    if is_empty(EV["closed"]):       # clearly empty (operational early stop; D2 judging is separate)
        abort_run("empty_close", gap_mm=EV["closed"]["pad_gap_mm"])
    _ok, _rec = hold_check("closed", follow_dir=np.array([0, 0, 1.0]))
    if not _ok: abort_run("no_verified_hold_at_close", hold=_rec)
    if a.trial_lift:
        ids0 = strip_ids(a.g_flap); P00 = sheet_pts()[ids0].copy(); Th0_ = hand_T(); done = 0.0; TL_ = []
        for hmm in [float(x) for x in a.trial_lift.split(",")]:
            T2 = Th0_.copy(); T2[:3, 3] += np.array([0, 0, 1.0])*hmm/1000.0; go(T2, speed=0.005, settle=0.5, phase="trial_lift")
            Pq = sheet_pts(); fol = float(np.median((Pq[ids0] - P00)[:, 2]))*1000; okh, rh = hold_check("lift%g" % hmm)
            TL_.append(dict(cmd_mm=hmm, sheet_follow_mm=round(fol, 2), follow_ratio=round(fol/max(hmm, 1e-6), 3), hold=rh)); P("TRIAL_LIFT %s" % json.dumps(TL_[-1]))
            if not okh: break
        EV["trial_lift"] = TL_; P("TRIAL_RESULT %s" % json.dumps(dict(lifts=TL_, coll_first=COLL["first"], mug_max=CFu["max"].round(2).tolist(), box_max=CFu["box_max"].round(2).tolist())))
        json.dump(dict(events=EV), open(OUTP, "w"), indent=1, default=float); np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS); LOG.close(); app.close(); sys.exit(0)
    if a.servo_mm > 0:
        Th = hand_T(); Rh = Th[:3, :3].copy(); Pn = sheet_pts(); q = qpos(); face = q[IF[0]] - QOFF
        Lh = (np.linalg.inv(Th) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]
        ids = np.where((np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= max(face, 0.0) + 0.002) & (Lh[:, 2] >= TIP - 0.08) & (Lh[:, 2] <= TIP))[0]
        if len(ids) == 0: P("SERVO: nothing pinched"); 
        L0 = Lh[ids].copy(); dvec = np.array([0, 0, 1.0]) if a.servo_dir == "up" else (np.array([0, 0, 1.0]) + 0.7*outdir)/np.linalg.norm(np.array([0, 0, 1.0]) + 0.7*outdir)
        T_cur = Th.copy(); SV = []; lost = None
        for ks in range(1, int(a.servo_mm/5) + 1):
            Thn = hand_T(); Pn = sheet_pts(); Ln = (np.linalg.inv(Thn) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]
            e_loc = (Ln[ids] - L0).mean(0); e_loc[1] = 0.0                       # in-plane slip of the originally pinched vertices (pad frame)
            T_cur = T_cur.copy(); T_cur[:3, 3] += dvec*0.005 + a.servo_gain*(Rh @ e_loc)
            go(T_cur, speed=0.01, settle=0.1, phase="servo"); snap("sv_%02d" % ks, slip_mm=(e_loc*1000).round(1).tolist())
            SV.append(dict(k=ks, slip_mm=(e_loc*1000).round(1).tolist(), pinched=EV["sv_%02d" % ks]["pinched"], hand=EV["sv_%02d" % ks]["hand"]))
            if is_empty(EV["sv_%02d" % ks]): lost = ks; P("SERVO: hold lost at step %d" % ks); break
        Pn = sheet_pts(); G_s = int(round(math.sqrt(len(Pn)))); fl_s = np.arange(0, 10*G_s) if a.g_flap == "j0" else np.arange((G_s - 10)*G_s, G_s*G_s)
        d_rel = float(np.median(np.linalg.norm(Pn[fl_s] - _Pp[fl_s], axis=1)))
        cols = []
        for c_ in range(4, 33, 4):
            r_ = [r*G_s + c_ for r in range(0, 3)] if a.g_flap == "j0" else [r*G_s + c_ for r in range(G_s - 3, G_s)]
            cols.append(round(float((Pn[r_, 2].mean() - _Pp[r_, 2].mean())*1000), 1))
        P("SERVO_RESULT %s" % json.dumps(dict(steps=len(SV), lost_at=lost, open_mm=round(d_rel*1000, 1), edge_rise_mm_by_col=cols, exposure=EV[list(EV)[-1]]["exposure"])))
        json.dump(dict(events=EV, servo=SV), open(OUTP, "w"), indent=1, default=float); np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS)
        LOG.close(); app.close(); sys.exit(0)
    if a.hold_s > 0:
        for kh in range(1, int(a.hold_s/0.5) + 1):
            step(int(0.5/DT), T_g); snap("hold_%02d" % kh)
        json.dump(dict(events=EV), open(OUTP, "w"), indent=1, default=float); np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS)
        P("HOLD_RESULT", json.dumps([(k, EV[k]["pinched"], EV[k]["pad_gap_mm"]) for k in EV if k.startswith("hold_")])); LOG.close(); app.close(); sys.exit(0)
    if a.roll_deg != 0:
        ax_e = np.array([0, 1.0, 0]) if a.g_flap in ("j0", "j35") else np.array([1.0, 0, 0])
        Th0 = hand_T(); cen = Th0[:3, 3] + Th0[:3, 2]*(TIP - 0.02); nst = max(1, int(round(abs(a.roll_deg)/10.0))); ROLLOK = 0
        def Rax(axis, ang):
            axis = axis/np.linalg.norm(axis); K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]]); return np.eye(3) + math.sin(ang)*K + (1 - math.cos(ang))*K @ K
        for kr in range(1, nst + 1):
            Rr = Rax(ax_e, math.radians(a.roll_deg)*kr/nst); Tn = np.eye(4); Tn[:3, :3] = Rr @ Th0[:3, :3]; Tn[:3, 3] = cen + Rr @ (Th0[:3, 3] - cen)
            er = go(Tn, speed=0.01, settle=0.15, phase="roll"); snap("roll_%02d" % kr, roll_deg=round(a.roll_deg*kr/nst, 1), ik=er)
            if is_empty(EV["roll_%02d" % kr]): P("ROLL: hold lost at step %d" % kr); break
            T_g = Tn; ROLLOK = kr
        EV["roll_summary"] = dict(steps=nst, done=ROLLOK); P("ROLL_SUMMARY", json.dumps(EV["roll_summary"]))
    if a.peel_total > 0:
        pdir = np.array([0, 0, 1.0]) + 0.7*outdir; pdir /= np.linalg.norm(pdir); T_cur = T_g.copy(); d_ap = T_cur[:3, 2].copy(); peeled = 0.0; nreg = 0; kk = 0; RGLOG = []
        def weak(e_):
            ff_ = e_.get("f_finger_N") or [0, 0]
            return e_["pinched"] <= 1 or e_.get("strip", 1) == 0 or min(abs(x) for x in ff_) < a.weak_force    # weak = little under the real strip or clamp force near empty
        def empty(e_): return is_empty(e_)
        def regrasp(T_cur, nreg):                         # open, back off 15 mm along the approach, re-insert to the same depth, close; returns (pose, held)
            fingers(a.g_qopen, 0.4)
            T_b = T_cur.copy(); T_b[:3, 3] -= d_ap*0.015; go(T_b, speed=0.02, settle=0.2, phase="backoff")
            Tact = hand_T()                                  # re-plan from the ACTUAL hand pose (not the accumulated command)
            T_n = Tact.copy(); T_n[:3, 3] += d_ap*(0.015 + a.rg_extra); go(T_n, speed=0.01, settle=0.3, phase="reinsert"); snap("r%02d_in" % nreg); e2 = EV["r%02d_in" % nreg]
            ff2 = e2.get("f_finger_N") or [0, 0]
            if max(abs(x) for x in ff2) > 5.0:              # obstacle before closing: back out 10 mm along the approach and close there
                T_n = T_n.copy(); T_n[:3, 3] -= d_ap*0.010; go(T_n, speed=0.01, settle=0.2, phase="reinsert"); snap("r%02d_in_back" % nreg); RGLOG.append(("obstacle_at_reinsert", nreg, ff2))
            fingers(a.g_close, 1.0); step(int(0.4/DT), T_n); snap("r%02d_closed" % nreg); e3 = EV["r%02d_closed" % nreg]
            if empty(e3): RGLOG.append(("regrasp_empty", nreg)); return T_n, False
            okh, rh = hold_check("r%02d" % nreg, follow_dir=pdir)
            if not okh: RGLOG.append(("regrasp_no_verified_hold", nreg, rh)); return hand_T(), False
            return hand_T(), True
        PEEL_FAIL = None; ids_pk = strip_ids(a.g_flap); Pk0 = sheet_pts()[ids_pk].copy()
        while peeled < a.peel_total - 1e-6:
            kk += 1; T_cur = T_cur.copy(); T_cur[:3, 3] += pdir*0.005; go(T_cur, speed=0.01, settle=0.15, phase="peel"); peeled += 0.005
            sheet_mm = float(np.median((sheet_pts()[ids_pk] - Pk0) @ pdir))*1000 if len(ids_pk) else 0.0
            snap("p%03d" % kk, peeled_cmd_mm=round(peeled*1000), sheet_moved_mm=round(sheet_mm, 1)); e_ = EV["p%03d" % kk]
            if weak(e_) and nreg < a.max_regrasp:
                nreg += 1; T_cur, ok_ = regrasp(T_cur, nreg)
                if not ok_: PEEL_FAIL = "regrasp_failed_%d" % nreg; break
                ids_pk = strip_ids(a.g_flap); Pk0 = sheet_pts()[ids_pk].copy() - pdir*(sheet_mm/1000.0)   # keep measuring from the original reference
            elif empty(e_) or weak(e_): PEEL_FAIL = "hold_lost_at_cmd_%dmm" % round(peeled*1000); RGLOG.append(("lost_at_mm", round(peeled*1000))); break
        if PEEL_FAIL: abort_run("peel_" + PEEL_FAIL, peeled_cmd_mm=round(peeled*1000), log=RGLOG)          # never go on to the arc without a verified hold
        T_g = T_cur; PEEL_STATE = dict(nreg=nreg, regrasp=regrasp, weak=weak); EV["peel_summary"] = dict(peeled_mm=round(peeled*1000), regrasps=nreg, log=RGLOG)
        P("PEEL_SUMMARY", json.dumps(EV["peel_summary"], default=float))
    if a.regrasp > 0:
        pdir = np.array([0, 0, 1.0]) + 0.7*outdir; pdir /= np.linalg.norm(pdir); T_cur = T_g.copy(); d_ap = Rg[:, 2]
        for cyc in range(1, a.regrasp + 1):
            for kk in range(1, int(a.rg_peel/0.005) + 1):
                T_cur = T_cur.copy(); T_cur[:3, 3] += pdir*0.005; go(T_cur, speed=0.01, settle=0.15, phase="peel"); snap("c%d_peel_%d" % (cyc, kk))
            fingers(a.g_qopen, 0.4); snap("c%d_open" % cyc)
            T_b = T_cur.copy(); T_b[:3, 3] -= d_ap*0.015; go(T_b, speed=0.02, settle=0.2, phase="backoff")
            T_cur = T_b.copy(); T_cur[:3, 3] += d_ap*(0.015 + a.rg_deeper); go(T_cur, speed=0.01, settle=0.3, phase="reinsert"); snap("c%d_reinsert" % cyc)
            fingers(a.g_close, 1.0); step(int(0.4/DT), T_cur); snap("c%d_closed" % cyc)
            e_ = EV["c%d_closed" % cyc]; ff_ = e_.get("f_finger_N") or [0, 0]
            if is_empty(e_):
                P("ABORT: re-grasp %d empty" % cyc); json.dump(dict(aborted="c%d_closed" % cyc, events=EV), open(OUTP, "w"), indent=1, default=float)
                np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS); LOG.close(); app.close(); sys.exit(0)
        T_g = T_cur
    if a.g_peel:
        pdir = np.array([0, 0, 1.0]) + 0.7*outdir; pdir /= np.linalg.norm(pdir); T_cur = T_g.copy(); nsteps = int(a.g_lift/0.005)
        for kk in range(1, nsteps + 1):
            T_cur = T_cur.copy(); T_cur[:3, 3] += pdir*0.005; go(T_cur, speed=0.01, settle=0.15, phase="peel")
            snap("peel_%02d" % kk)
            e_ = EV["peel_%02d" % kk]; ff_ = e_.get("f_finger_N") or [0, 0]
            if is_empty(e_):
                P("ABORT: grip lost during the peel at step %d (%.0f mm)" % (kk, kk*5)); json.dump(dict(aborted="peel_%02d" % kk, events=EV), open(OUTP, "w"), indent=1, default=float)
                np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS); LOG.close(); app.close(); sys.exit(0)
        T_l = T_cur
    else:
        T_l = T_g.copy(); T_l[2, 3] += a.g_lift; go(T_l, speed=0.03, settle=0.3, phase="lift")
    snap("lifted")
    if a.arc_deg > 0:
        # --- hinge of the grasped flap, measured on the current sheet: in the band of grid lines through the pinch, the highest vertex hugging the inner wall
        Pn = sheet_pts(); Th = hand_T(); tipw = Th[:3, 3] + Th[:3, 2]*TIP; G_ = int(round(math.sqrt(len(Pn)))); rcs = np.array([divmod(i, G_) for i in range(len(Pn))])
        v_e = int(np.argmin(np.linalg.norm(Pn - tipw, axis=1))); band_ax = 1 if a.g_flap in ("j0", "j35") else 0
        band = np.abs(rcs[:, band_ax] - rcs[v_e, band_ax]) <= 2*max(1, a.refine)
        hug = band & (np.abs(Pn[:, k_ax] - wall) < 0.012) & (Pn[:, 2] < BOX_TOP)
        if not hug.any(): P("ARC: no hinge found near the wall in the pinch band"); hug = band & (np.abs(Pn[:, k_ax] - wall) < 0.03)
        H = Pn[np.where(hug)[0][np.argmax(Pn[hug, 2])]].copy()
        # along-sheet length hinge -> pinch along the grid line through the pinch
        line = np.where(band & (rcs[:, band_ax] == rcs[v_e, band_ax]))[0]; o_ax = 1 - band_ax
        iH = line[np.argmin(np.linalg.norm(Pn[line] - H, axis=1))]; a0, a1 = sorted((rcs[iH, o_ax], rcs[v_e, o_ax]))
        seg = line[(rcs[line, o_ax] >= a0) & (rcs[line, o_ax] <= a1)]; seg = seg[np.argsort(rcs[seg, o_ax])]
        L_sheet = float(np.linalg.norm(np.diff(_Pp[seg], axis=0), axis=1).sum())
        u = outdir.copy(); zh = np.array([0, 0, 1.0]); rel = tipw - H
        R0 = float(math.hypot(rel @ u, rel[2])); phi0 = math.degrees(math.atan2(rel[2], -(rel @ u)))
        R_arc = min(R0, a.arc_r*L_sheet)
        P("ARC: hinge %s (wall %.3f), pinch %s, R now %.1f mm, along-sheet %.1f mm -> R %.1f mm; flap angle %.1f -> %.1f deg"
          % (H.round(4).tolist(), wall, tipw.round(4).tolist(), R0*1000, L_sheet*1000, R_arc*1000, phi0, a.arc_deg))
        EV["arc_plan"] = dict(hinge=H.round(4).tolist(), R0_mm=round(R0*1000, 1), L_sheet_mm=round(L_sheet*1000, 1), R_mm=round(R_arc*1000, 1), phi0_deg=round(phi0, 1), phi1_deg=a.arc_deg)
        Rh = Th[:3, :3].copy(); ystay = tipw - (tipw - H) @ u*u - (tipw - H)[2]*zh      # keep the along-hinge coordinate
        dphi = math.degrees(0.005/R_arc); n_arc = max(1, int(math.ceil(abs(a.arc_deg - phi0)/dphi))); lost = None
        for ka in range(1, n_arc + 1):
            ph = math.radians(phi0 + (a.arc_deg - phi0)*ka/n_arc)
            tp = ystay + R_arc*(math.cos(ph)*(-u) + math.sin(ph)*zh)
            Rk = Rh if not a.arc_rot else _Rax(np.cross(-u, zh), ph - math.radians(phi0)) @ Rh
            go(hand_pose_for_tip(tp, Rk), speed=0.01, settle=0.1, phase="arc"); snap("arc_%02d" % ka, flap_deg=round(math.degrees(ph), 1))
            if is_empty(EV["arc_%02d" % ka]): lost = ka; P("ARC: hold lost at step %d (flap %.0f deg)" % (ka, math.degrees(ph))); break
        if lost is None and a.arc2_deg > a.arc_deg:          # second arc about the wall-top lip
            Th = hand_T(); tipw = Th[:3, 3] + Th[:3, 2]*TIP; Lp = tipw - (tipw - H) @ u*u - (tipw - H)[2]*zh + wall*u*0 ; Lp = Lp.copy()
            Lp = Lp + (wall - Lp @ u)*u; Lp[2] = BOX_TOP + 0.003                      # lip point at the hand's along-hinge coordinate
            rel = tipw - Lp; R2 = float(math.hypot(rel @ u, rel[2])); ph2 = math.degrees(math.atan2(rel[2], -(rel @ u)))
            P("ARC2: lip %s, R %.1f mm, angle %.1f -> %.1f deg" % (Lp.round(4).tolist(), R2*1000, ph2, a.arc2_deg)); EV["arc2_plan"] = dict(lip=Lp.round(4).tolist(), R_mm=round(R2*1000, 1), phi0=round(ph2, 1), phi1=a.arc2_deg)
            n2 = max(1, int(math.ceil(abs(a.arc2_deg - ph2)/math.degrees(0.005/max(R2, 0.02)))))
            for kb in range(1, n2 + 1):
                ph = math.radians(ph2 + (a.arc2_deg - ph2)*kb/n2); tp = Lp + R2*(math.cos(ph)*(-u) + math.sin(ph)*zh)
                tp[2] = max(tp[2], BOX_TOP + 0.010)                                      # fingertip stays above the wall top
                Rk2 = Rh if not a.arc_rot else _Rax(np.cross(-u, zh), ph - math.radians(phi0)) @ Rh
                go(hand_pose_for_tip(tp, Rk2), speed=0.01, settle=0.1, phase="arc2"); snap("arc2_%02d" % kb, flap_deg=round(math.degrees(ph), 1)); ka_last = "arc2_%02d" % kb
                if is_empty(EV[ka_last]): lost = "arc2_%d" % kb; P("ARC2: hold lost at step %d" % kb); break
            EV["arc_last"] = ka_last
        EV["arc_summary"] = dict(steps=n_arc, done=ka, lost_at=lost)
        # --- release, with springback sampled every 0.05 s from the moment the grip opens (through the retreat), times re-based to the actual loss of grip
        LEFT_HELD = None
        def corner_open():
            Pn_ = sheet_pts(); G_ = int(round(math.sqrt(len(Pn_)))); fl_ = np.arange(0, (10*max(1, a.refine))*G_)
            return round(float(np.median(np.linalg.norm(Pn_[fl_] - _Pp[fl_], axis=1))*1000), 1)
        def drape(side):
            gt = (lambda: hand_T()) if side == "R" else (lambda: hand_T_L())
            Th_ = gt(); Rk_ = Th_[:3, :3].copy(); tp = Th_[:3, 3] + Th_[:3, 2]*TIP; goal = tp.copy(); goal = goal + ((wall + 0.025) - goal @ u)*u; goal[2] = BOX_TOP + a.drape_z
            n_ = max(1, int(math.ceil(np.linalg.norm(goal - tp)/0.005))); lostd = None
            for kd in range(1, n_ + 1):
                tq = tp + (goal - tp)*kd/n_
                if side == "R": go(hand_pose_for_tip(tq, Rk_), speed=0.01, settle=0.1, phase="drape"); snap("drR_%02d" % kd); held_ = not is_empty(EV["drR_%02d" % kd])
                else: go_L(hand_pose_for_tip(tq, Rk_), speed=0.01, settle=0.1, Tr=DRAPE_TR[0]); held_ = pinL() > 0
                if not held_: lostd = kd; break
            if side == "R":
                fingers(40.0, 0.5); Tu = hand_T().copy(); Tu[2, 3] += 0.08; go(Tu, speed=0.03, settle=0.2, phase="retreat")
            else:
                fingers_L(40.0, 0.5, Tr=DRAPE_TR[0]); Tu = hand_T_L().copy(); Tu[2, 3] += 0.08; go_L(Tu, speed=0.03, settle=0.2, Tr=DRAPE_TR[0])
            series = []
            for kk in range(1, 21):
                step(int(0.1/DT), DRAPE_TR[0] if side == "L" else None) if side == "L" else step(int(0.1/DT), hand_T())
                if kk in (1, 5, 10, 20): series.append((round(kk*0.1, 1), corner_open(), round(mug_vis(sheet_pts()), 1)))
            EV["drape_" + side] = dict(steps=n_, lost_at=lostd, open_after=series); P("DRAPE_%s %s" % (side, json.dumps(EV["drape_" + side])))
        DRAPE_TR = [None]
        if a.drape and lost is None:
            drape("R")                                  # single arm too: carry the corner out over the wall top, open there
        if a.left_after and lost is None:
            T_R = hand_T(); TR_hold = hand_pose_for_tip(T_R[:3, 3] + T_R[:3, 2]*TIP, T_R[:3, :3]); DRAPE_TR[0] = TR_hold
            gpL = json.loads(a.left_after); dL = np.array(gpL["approach"], float); dL /= np.linalg.norm(dL); cL = np.array(gpL["closing"], float); cL -= dL*(cL @ dL); cL /= np.linalg.norm(cL)
            RgL = np.c_[np.cross(cL, dL), cL, dL]; tipL = np.array(gpL["tip"], float)
            _Pnow = sheet_pts(); _row0 = np.where(np.arange(len(_Pnow)) < int(round(math.sqrt(len(_Pnow)))))[0] if a.g_flap == "j0" else np.arange(len(_Pnow))
            _ve = _row0[np.argmin(np.linalg.norm(_Pp[_row0] - tipL, axis=1))]; _shift = _Pnow[_ve] - _Pp[_ve]
            P("LEFT: edge vertex %d moved %s mm since settling; left target shifted" % (_ve, (_shift*1000).round(1).tolist())); tipL = tipL + _shift
            def pinL():
                Pn_ = sheet_pts(); Th_ = hand_T_L(); q_ = qpos_L(); Lh_ = (np.linalg.inv(Th_) @ np.c_[Pn_, np.ones(len(Pn_))].T).T[:, :3]; f_ = q_[IF_L[0]] - QOFF
                return int(((np.abs(Lh_[:, 0]) <= 0.0105) & (np.abs(Lh_[:, 1]) <= max(f_, 0.0) + 0.002) & (Lh_[:, 2] >= TIP - 0.08) & (Lh_[:, 2] <= TIP)).sum())
            def snapL(tag, **kw):
                e_ = dict(t=round(NSTEP[0]*DT, 2), pinL=pinL(), pinR=snap_count_R(), exposure=round(mug_vis(sheet_pts()), 1), mug_move_mm=round(float(np.linalg.norm(mug_T()[:3, 3] - _M0[:3, 3])*1000), 1), **kw)
                EV[tag] = e_; SNAPS[tag] = sheet_pts().copy(); P("[%6.2f s] %-10s %s" % (NSTEP[0]*DT, tag, e_)); return e_
            def snap_count_R():
                Pn_ = sheet_pts(); Th_ = hand_T(); q_ = qpos(); Lh_ = (np.linalg.inv(Th_) @ np.c_[Pn_, np.ones(len(Pn_))].T).T[:, :3]; f_ = q_[IF[0]] - QOFF
                return int(((np.abs(Lh_[:, 0]) <= 0.0105) & (np.abs(Lh_[:, 1]) <= max(f_, 0.0) + 0.002) & (Lh_[:, 2] >= TIP - 0.08) & (Lh_[:, 2] <= TIP)).sum())
            fingers_L(a.g_qopen, 0.3, Tr=TR_hold); snapL("L_start")
            eL1 = go_L(hand_pose_for_tip(tipL - dL*0.12, RgL), speed=0.2, settle=0.3, Tr=TR_hold); snapL("L_pre"); eL2 = go_L(hand_pose_for_tip(tipL, RgL), speed=0.03, settle=0.3, Tr=TR_hold)
            snapL("L_pressed", ikL=[round(eL1[0], 1), round(eL2[0], 1)])
            if eL2[0] > 5 or eL2[1] > 3: P("LEFT: IK error %s at the grasp (collision?)" % (eL2,))
            fingers_L(a.g_close, 1.0, Tr=TR_hold); step(int(0.4/DT), TR_hold); eC = snapL("L_closed")
            if eC["pinL"] > 0:
                pdirL = (zh + 0.7*u)/np.linalg.norm(zh + 0.7*u); TL = hand_T_L().copy(); TL = hand_pose_for_tip(TL[:3, 3] + TL[:3, 2]*TIP, TL[:3, :3])
                for kk in range(1, int(a.peel_total/0.005) + 1):
                    TL = TL.copy(); TL[:3, 3] += pdirL*0.005; go_L(TL, speed=0.01, settle=0.1, Tr=TR_hold); e_ = snapL("L_p%02d" % kk)
                    if e_["pinL"] == 0: break
                tipLw = TL[:3, 3] + TL[:3, 2]*TIP; relL = tipLw - H; RL0 = float(math.hypot(relL @ u, relL[2])); phL0 = math.degrees(math.atan2(relL[2], -(relL @ u)))
                yL = tipLw - (tipLw - H) @ u*u - (tipLw - H)[2]*zh; RL = 0.92*RL0; nL = max(1, int(math.ceil(abs(a.arc_deg - phL0)/math.degrees(0.005/RL))))
                for kb in range(1, nL + 1):
                    ph = math.radians(phL0 + (a.arc_deg - phL0)*kb/nL); tp = yL + RL*(math.cos(ph)*(-u) + math.sin(ph)*zh)
                    go_L(hand_pose_for_tip(tp, TL[:3, :3]), speed=0.01, settle=0.05, Tr=TR_hold); e_ = snapL("L_arc_%02d" % kb, flap_deg=round(math.degrees(ph), 1))
                    if e_["pinL"] == 0: break
                LEFT_HELD = e_["pinL"] > 0
            P("LEFT_SUMMARY %s" % json.dumps(dict(held_at_end=LEFT_HELD, last=e_)))
            if a.drape and LEFT_HELD: drape("L"); LEFT_HELD = None
        snap("release_now"); Pn = sheet_pts(); P_rel = Pn.copy(); _ffr = EV["release_now"].get("f_finger_N") or [0, 0]
        held_at_release = ((not is_empty(EV["release_now"])) and min(abs(x) for x in _ffr) >= 0.3) or bool(LEFT_HELD)   # held = vertices between the pads AND clamp force above empty
        _nr = 10*max(1, a.refine); fl = {"j0": np.arange(0, _nr*G_), "j35": np.arange((G_ - _nr)*G_, G_*G_), "i0": np.array([r*G_ + c for r in range(G_) for c in range(_nr)]), "i35": np.array([r*G_ + c for r in range(G_) for c in range(G_ - _nr, G_)])}[a.g_flap]
        d_rel = float(np.median(np.linalg.norm(P_rel[fl] - _Pp[fl], axis=1))); SB = []; t_open = NSTEP[0]*DT; Tr = hand_T(); q0 = TGT[IF].copy()
        n_s = int(0.05/DT); total = int(max(a.post, 3.5)/0.05)
        for kk in range(total):
            tsec = kk*0.05
            if tsec <= 0.5:
                TGT[IF] = q0 + (0.040 - q0)*min(1.0, tsec/0.5)                         # open over 0.5 s
                if LEFT_HELD is not None: TGT_L[IF_L] = TGT_L[IF_L] + (0.040 - TGT_L[IF_L])*min(1.0, 0.05/max(0.5 - tsec + 0.05, 0.05))
            elif tsec <= 1.5: Tr = Tr.copy(); Tr[:3, 3] -= Th[:3, 2]*0.08/20             # retreat 80 mm back along the approach over 1 s
            step(n_s, Tr); Pn = sheet_pts()
            Lh = (np.linalg.inv(hand_T()) @ np.c_[Pn, np.ones(len(Pn))].T).T[:, :3]; face = qpos()[IF[0]] - QOFF
            pin = int(((np.abs(Lh[:, 0]) <= 0.0105) & (np.abs(Lh[:, 1]) <= max(face, 0.0) + 0.002) & (Lh[:, 2] >= TIP - 0.08) & (Lh[:, 2] <= TIP)).sum())
            d_now = float(np.median(np.linalg.norm(Pn[fl] - _Pp[fl], axis=1)))
            qq = qpos(); gap_ = float((qq[IF[0]] + qq[IF[1]] - 2*QOFF)*1000)
            SB.append(dict(t=round(NSTEP[0]*DT - t_open, 3), pinched=pin, gap_mm=round(gap_, 2), open_mm=round(d_now*1000, 1), back_ratio=round((d_rel - d_now)/max(d_rel, 1e-6), 3), exposure=round(mug_vis(Pn), 1)))
        t_loss = next((r_["t"] for r_ in SB if r_["gap_mm"] > 4.0), SB[0]["t"])        # grip lost = pads opened past the 4 mm layer thickness
        for r_ in SB: r_["t_from_loss"] = round(r_["t"] - t_loss, 3)
        def at(ts): c_ = [r_ for r_ in SB if r_["t_from_loss"] >= ts - 1e-6]; return c_[0] if c_ else SB[-1]
        D3 = dict(valid=bool(held_at_release and lost is None), held_at_release=held_at_release, open_at_release_mm=round(d_rel*1000, 1), t_loss_after_open_s=t_loss,
                  at={str(ts): at(ts) for ts in (0.1, 0.5, 1.0, 3.0)}, peak_back_ratio=max(r_["back_ratio"] for r_ in SB if r_["t_from_loss"] >= 0))
        snap("post"); P("D3 %s" % json.dumps(D3))
        if not D3["valid"]: P("D3 not judged: the flap was not held at release (lost during the arc)")
        json.dump(dict(events=EV, springback_series=SB, D3=D3), open(OUTP, "w"), indent=1, default=float)
        np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS)
        P("ROBOT_RESULT", json.dumps(dict(arc=EV["arc_summary"], D3_valid=D3["valid"], open_at_release_mm=D3["open_at_release_mm"], exposure_post=EV["post"]["exposure"], mug_move_mm=EV["post"]["mug_move_mm"], contact=EV["post"]["contact_max_N"])))
        LOG.close(); app.close(); sys.exit(0)
    T_o = T_l.copy(); T_o[:3, 3] += outdir*(abs(wall - tip_c[k_ax]) + a.g_out); T_o[2, 3] = max(T_l[2, 3], BOX_TOP + 0.03 + TIP)
    if a.peel_total > 0:                                                   # carry in 5 mm steps: first up, then out over the wall; stop early if the hold is lost
        T_c = T_l.copy(); tgt_pts = []
        while T_c[2, 3] < T_o[2, 3] - 1e-4: T_c = T_c.copy(); T_c[2, 3] = min(T_o[2, 3], T_c[2, 3] + 0.005); tgt_pts.append(T_c)
        while np.linalg.norm(T_c[:2, 3] - T_o[:2, 3]) > 1e-4:
            T_c = T_c.copy(); dxy = T_o[:2, 3] - T_c[:2, 3]; st_ = min(0.005, float(np.linalg.norm(dxy))); T_c[:2, 3] += dxy/np.linalg.norm(dxy)*st_; tgt_pts.append(T_c)
        nreg = PEEL_STATE["nreg"]; off = np.zeros(3)          # offset of the hand from the planned carry path, accumulated by re-grasps
        for kc, T_c in enumerate(tgt_pts):
            T_c = T_c.copy(); T_c[:3, 3] += off
            go(T_c, speed=0.01, settle=0.1, phase="carry"); snap("carry_%02d" % kc); e_ = EV["carry_%02d" % kc]
            if PEEL_STATE["weak"](e_) and nreg < a.max_regrasp:
                nreg += 1; T_n, ok_ = PEEL_STATE["regrasp"](T_c, nreg); off += T_n[:3, 3] - T_c[:3, 3]
                if not ok_: P("carry: re-grasp %d empty at step %d" % (nreg, kc)); break
            elif is_empty(e_): P("carry: hold lost at step %d" % kc); break
        EV["carry_summary"] = dict(steps=len(tgt_pts), done=kc + 1, regrasps_total=nreg); P("CARRY_SUMMARY", json.dumps(EV["carry_summary"]))
        T_o = hand_T()
    else:
        go(T_o, speed=0.03, settle=0.3, phase="open")
    snap("over_wall")
    T_d = T_o.copy(); T_d[2, 3] = BOX_TOP + 0.01 + TIP; go(T_d, speed=0.02, settle=0.5, phase="lay"); P_rel = snap("laid")
    fingers(40.0, 1.0); T_u = T_d.copy(); T_u[2, 3] += 0.10; go(T_u, speed=0.03, settle=0.2, phase="retreat"); snap("released")
    # springback: flap vertices' distance back toward their wrapped position, over time after release
    _nr = 10*max(1, a.refine); fl = {"j0": np.arange(0, _nr*G_), "j35": np.arange((G_ - _nr)*G_, G_*G_), "i0": np.array([r*G_ + c for r in range(G_) for c in range(_nr)]), "i35": np.array([r*G_ + c for r in range(G_) for c in range(G_ - _nr, G_)])}[a.g_flap]
    d_rel = np.linalg.norm(P_rel[fl] - _Pp[fl], axis=1); SB = []
    for kk in range(int(a.post/0.25)):
        step(int(0.25/DT), T_u); Pn = sheet_pts(); d_now = np.linalg.norm(Pn[fl] - _Pp[fl], axis=1)
        SB.append((round((kk + 1)*0.25, 2), round(float(np.median(d_rel - d_now)*1000), 1), round(float(np.median(d_now)*1000), 1), round(mug_vis(Pn), 1)))
    Pn = snap("post")
    ROB = dict(events=EV, springback=SB, flap_open_at_release_mm=round(float(np.median(d_rel)*1000), 1),
               springback_ratio=round(float(np.median(d_rel - np.linalg.norm(Pn[fl] - _Pp[fl], axis=1))/max(1e-6, np.median(d_rel))), 3))
    np.savez_compressed(os.path.splitext(OUTP)[0] + "_snaps.npz", tri=TRI, **SNAPS)
    P("ROBOT_RESULT", json.dumps(dict(open_mm=ROB["flap_open_at_release_mm"], springback_ratio=ROB["springback_ratio"], exposure_post=EV["post"]["exposure"], contact=EV["post"]["contact_max_N"])))
    _Pp = Pn
REC_U = dict(args=vars(a), pen_cols="t, phase, finger q mm, [per finger L,R: min signed distance mm (neg = mid-surface inside the finger hull), n inside, n within 2 mm (= inside the 4 mm sheet's half thickness)]", pen=PEN, trace=TR, robot=ROB, start_exposure=TR[0]["exposure"] if TR else None, end_exposure=TR[-1]["exposure"] if TR else None,
             stretch_vs_solver_rest=edge_ratios(_Pp)[0], stretch_vs_wrap_geometry=edge_ratios(_Pp)[1], rest_kind="flat grid" if a.rest_flat else ("file " + a.rest_npy if a.rest_npy else "authored wrap"),
             stretch_vs_solver_rest_peak_settle=max([r.get("stretch_rest", 0.0) for r in TR] or [0.0]))
P("RESULT", json.dumps(dict(end_exposure=REC_U["end_exposure"], end_vmax=TR[-1]["vmax_mm_s"] if TR else None, mug_move=TR[-1]["mug_move_mm"] if TR else None,
                            rest_kind=REC_U["rest_kind"], stretch_vs_solver_rest=round(REC_U["stretch_vs_solver_rest"], 4), stretch_vs_wrap_geometry=round(REC_U["stretch_vs_wrap_geometry"], 4),
                            stretch_vs_solver_rest_peak_settle=round(REC_U["stretch_vs_solver_rest_peak_settle"], 4))))
json.dump(REC_U, open(OUTP, "w"), indent=1, default=float)
np.savez_compressed(os.path.splitext(OUTP)[0] + ".npz", P_end=_Pp, P_start=PTS0, tri=TRI, mug_end=mug_T(), mug_start=_M0)
# scene dump for grasp_feasibility_sweep.py (carton collision cubes, mug collision meshes at the settled pose, settled wrap)
_cubes = []
for _pr in Usd.PrimRange(st.GetPrimAtPath("/World/Box")):
    if _pr.IsA(UsdGeom.Cube) and _pr.HasAPI(UsdPhysics.CollisionAPI):
        _c = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_pr), float).T @ np.diag([float(UsdGeom.Cube(_pr).GetSizeAttr().Get())]*3 + [1.0]); _cubes.append(_c)
_mh = []; _Tend = mug_T()
for _pr in Usd.PrimRange(st.GetPrimAtPath("/World/mug")):
    if _pr.IsA(UsdGeom.Mesh) and _pr.HasAPI(UsdPhysics.CollisionAPI):
        _M = np.array(UsdGeom.XformCache().GetLocalToWorldTransform(_pr), float).T; _Q = np.array(UsdGeom.Mesh(_pr).GetPointsAttr().Get(), float)
        _Ml = np.linalg.inv(_TmU) @ _M; _mh.append((_Tend @ _Ml @ np.c_[_Q, np.ones(len(_Q))].T).T[:, :3])
np.savez_compressed(os.path.splitext(OUTP)[0] + "_scene.npz", P0=_Pp, tri=TRI, cubes=np.array(_cubes), mug_hulls=np.array(_mh, dtype=object), G=G, box_min=BOX_MIN, box_max=BOX_MAX, floor=float(_Pp[:, 2].min()))
P("scene dump: %d box cubes, %d mug collision meshes" % (len(_cubes), len(_mh)))
if RAW is not None: RAW.close()
LOG.close(); app.close()
