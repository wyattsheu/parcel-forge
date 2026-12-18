"""Side-by-side view: original volwrap wrap vs my surface conversion vs the scenario-C pouch, plus a difference table.
Usage: <isaacsim6 venv python> unwrap/side_by_side.py   (CPU only; reads USD + runs/set7_s0.npz)"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from pxr import Usd, UsdGeom

for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
    if os.path.exists(f):
        fm.fontManager.addfont(f); plt.rcParams["font.family"] = fm.FontProperties(fname=f).get_name(); break
plt.rcParams["axes.unicode_minus"] = False
B = "/isaac-sim/test_scripts/wyattsheu/bobble_warp/"
HERE = os.path.dirname(os.path.abspath(__file__))


def load(usd):
    st = Usd.Stage.Open(usd); xc = UsdGeom.XformCache(); p = st.GetPrimAtPath("/World/plate")
    P = np.array((UsdGeom.TetMesh(p) if p.GetTypeName() == "TetMesh" else UsdGeom.Mesh(p)).GetPointsAttr().Get(), float)[:1296]
    M = np.array(xc.GetLocalToWorldTransform(p), float).T; P = (M @ np.c_[P, np.ones(len(P))].T).T[:, :3]
    g = st.GetPrimAtPath("/World/mug/geo"); Mg = np.array(xc.GetLocalToWorldTransform(g), float).T
    Q = np.array(UsdGeom.Mesh(g).GetPointsAttr().Get(), float)[::25]
    Tm = np.array(xc.GetLocalToWorldTransform(st.GetPrimAtPath("/World/mug")), float).T
    return P, (Mg @ np.c_[Q, np.ones(len(Q))].T).T[:, :3], (np.linalg.inv(Tm) @ (Mg @ np.c_[Q, np.ones(len(Q))].T)).T


Po, Mo, ML = load(B + "dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd")
Ps, Ms, _ = load(B + "physgrip/scene_dir/dualarm_fr3_v3_surfwrap_20261216/dualarm_fr3_carton_wrap.usd")
z = np.load(os.path.join(HERE, "..", "runs", "set7_s0.npz")); Pp, Tp = z["P0"], z["tri"]; Mp = (z["mug0"] @ ML.T).T[:, :3]
G = 36; tri = []
for j in range(G - 1):
    for i in range(G - 1):
        v0, v1, v2, v3 = j*G + i, j*G + i + 1, (j + 1)*G + i, (j + 1)*G + i + 1; tri += [(v0, v1, v3), (v0, v3, v2)]
tri = np.array(tri)
panels = [("A 原始 volwrap（使用者交付）\nvolume FEM、E 2 kPa、線鉸鏈不記折角\n四片摺起從上方蓋住橫躺的杯子", Po, tri, Mo),
          ("B 我轉成 surface 的版本\n布面網格與位置與 A 相同（差 0.0 mm）\nrest = 包好的形狀、E 5 MPa、bend 12 kPa", Ps, tri, Ms),
          ("C 最新影片的 pouch（場景 C，已停用）\n重新製作的吊帶＋兩片直立壁、杯子直立\nrest = pouch 形狀、E 5 MPa、bend 6 kPa", Pp, Tp, Mp)]
fig = plt.figure(figsize=(18, 14))
for k, (title, P, T, Mg_) in enumerate(panels):
    for row, (elev, azim, sub) in enumerate(((28, -60, ""), (89.9, -90, "俯視：杯子是否被蓋住"))):
        ax = fig.add_subplot(3, 3, 1 + k + 3*row, projection="3d")
        ax.add_collection3d(Poly3DCollection(P[T], facecolor=(0.6, 0.8, 0.95, 0.55), edgecolor=(0.2, 0.3, 0.5, 0.25), linewidth=0.2))
        ax.scatter(Mg_[:, 0], Mg_[:, 1], Mg_[:, 2], s=1, c="k", alpha=0.5)
        c = np.r_[P, Mg_].mean(0); r = 0.20
        ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(c[2] - r*0.6, c[2] + r*0.6)
        ax.view_init(elev, azim); ax.set_box_aspect((1, 1, 0.6)); ax.set_title(title if row == 0 else sub, fontsize=10)
rows = [["項目", "A 原始 volwrap", "B surface 轉換", "C pouch（已停用）"],
        ["包裹形態", "四片摺起蓋住橫躺杯子（箱內）", "同 A", "重新製作：吊帶＋兩片直立壁，杯直立在箱頂"],
        ["物理模型", "volume FEM（TetMesh 3116 點）", "surface FEM 殼（36×36 布面）", "surface FEM 殼（約 77×27）"],
        ["摺痕／rest", "線鉸鏈：不記折角，放手不彈回", "rest = 包好形狀（會彈回）", "rest = pouch 形狀（會彈回）"],
        ["E／彎曲", "E 2 kPa（體積）", "E 5 MPa、bend 12 kPa", "E 5 MPa、bend 6 kPa"],
        ["厚度／密度／摩擦", "4 mm／25 kg/m³／0.8", "同 A", "同 A"],
        ["接觸／自碰撞", "rest/contact 0.5/2 mm、自碰撞關", "2/6 mm、自碰撞開", "2/6 mm、自碰撞開、maxDepen 20"],
        ["外觀", "sheet_vis 厚殼＋bubble_normal.png", "測試時改成單色薄面", "單色薄面（看起來像金屬片）"]]
ax = fig.add_subplot(3, 1, 3); ax.axis("off")
t = ax.table(cellText=rows, loc="center", cellLoc="left", colWidths=[0.12, 0.29, 0.25, 0.34]); t.auto_set_font_size(False); t.set_fontsize(10); t.scale(1, 1.6)
plt.tight_layout(); out = os.path.join(HERE, "figs", "original_vs_modified.png"); plt.savefig(out, dpi=90); print(out)
