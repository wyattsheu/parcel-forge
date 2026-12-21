"""Measured FR3 trial replay. Orthographic slice at the finger center.
Run via Isaac Sim python with a path to the JSON result. Requires ffmpeg.
"""

import numpy as np
from pathlib import Path
import sys, os, subprocess, json
import cv2
from PIL import Image, ImageDraw, ImageFont

root = Path(sys.argv[1]).with_suffix("")
result = json.loads(root.with_suffix(".json").read_text())
data = dict(np.load(str(root) + "_trace.npz"))
source = Path(__file__).with_name("sweep_faceon.py").read_text()
source = source.replace(
    "st = Usd.Stage.Open(USD)", 'st = Usd.Stage.Open(os.environ.get("SCENE_USD",USD))'
)
exec(
    compile(source[: source.index("# real mug occupancy")], "sweep_faceon.py", "exec"),
    globals(),
)
w, h = 1120, 710
font = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def label(img, pos, txt, size=22, color="#183453"):
    draw = ImageDraw.Draw(img)
    draw.text(pos, txt, font=ImageFont.truetype(font, size, index=3), fill=color)


pol = result["policy"]
v = (70 * 71 if pol.get("flap", "j35") == "j35" else 0) + pol["station"]
pos = data["initial"][v] * 1000
C1 = (0, 132, 155)
C2 = (206, 96, 30)


def px(q):
    return np.rint((q[..., ::2] - pos[::2]) * [6.7, -6.7] + [546, 434]).astype(np.int32)


def finger_geo(name):
    path = B + name + "/CustomGripper/geometry"
    mesh = next(p for p in Usd.PrimRange(st.GetPrimAtPath(path)) if p.IsA(UsdGeom.Mesh))
    faces = np.array(UsdGeom.Mesh(mesh).GetFaceVertexIndicesAttr().Get(), int).reshape(
        -1, 3
    )
    vertices = allmesh(path)
    return vertices, faces[vertices[faces, 2].max(1) > 0.075]


finger_meshes = [finger_geo("panda_leftfinger"), finger_geo("panda_rightfinger")]


def section(img, V, y0):
    # Draw intersections of mesh triangles with the plane y=y0.
    f = data["tri"]
    off = V[:, 1] - y0
    a = off[f]
    hit = (a.min(1) < 0) & (a.max(1) >= 0)
    f = f[hit]
    if not len(f):
        return
    b = f[:, [1, 2, 0]]
    i, j = np.where((off[f] < 0) != (off[b] < 0))
    e0 = f[i, j]
    e1 = b[i, j]
    X = V[e0] + (V[e1] - V[e0]) * (off[e0] / (off[e0] - off[e1]))[:, None]
    segments = px(X).reshape(-1, 2, 2)
    row = f[:, 0] // 71
    for mask, cc in [
        (row < 20, C2),
        (row >= 50, C1),
        ((row >= 20) & (row < 50), (130, 111, 165)),
    ]:
        cv2.polylines(img, list(segments[mask]), False, cc, 6, lineType=cv2.LINE_AA)


cmd = [
    "ffmpeg",
    "-loglevel",
    "error",
    "-y",
    "-f",
    "rawvideo",
    "-vcodec",
    "rawvideo",
    "-s",
    "1120x710",
    "-pix_fmt",
    "rgb24",
    "-r",
    "20",
    "-i",
    "-",
    "-an",
    "-c:v",
    "libx264",
    "-threads",
    "3",
    "-crf",
    "18",
    "-pix_fmt",
    "yuv420p",
    "-movflags",
    "+faststart",
    str(root) + "_section.mp4",
]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
for k, t in enumerate(data["t"]):
    T = data["hand"][k]
    tip = (T[:3, 3] + T[:3, 2] * TIP) * 1000
    q = data["q"][k, -2:]
    y0 = pos[1]
    V = data["P"][k] * 1000
    img = np.full((h, w, 3), [248, 250, 252], np.uint8)
    for i in range(-6, 8):
        y = 434 - i * 67
        cv2.line(img, (63, y), (1095, y), (221, 229, 236))
        cv2.putText(
            img,
            "%+d" % (10 * i),
            (10, y + 6),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.53,
            (82, 109, 129),
            1,
            cv2.LINE_AA,
        )
    M = data["mug"][k]
    A = (data["local_mug"] @ M[:3, :3].T + M[:3, 3]) * 1000
    X = A[np.abs(A[:, 1] - y0) < 1.6]
    for xy in px(X):
        cv2.circle(img, xy, 2, (150, 158, 170), -1)
    section(img, V, y0)
    for j, (pad, faces) in enumerate(finger_meshes):
        sign = 1 - 2 * j
        X = ((pad + [0, sign * (q[j] - 0.040), 0]) @ T[:3, :3].T + T[:3, 3]) * 1000
        if abs(tip[1] - y0) < 6:
            for face in px(X)[faces]:
                cv2.fillConvexPoly(img, face, (44, 60, 81))
    img[:112] = [18, 41, 63]
    img[605:] = [232, 239, 245]
    im = Image.fromarray(img)
    side = "左臂" if pol.get("arm", "R") == "L" else "右臂"
    method = {"gather": "沿接縫收摺", "tuck": "撥開接縫再夾取"}.get(
        pol["mode"], "傾斜夾取"
    )
    label(
        im,
        (32, 14),
        "FR3   /   " + side + " " + method + "      ·      模擬實測剖面",
        30,
        "white",
    )
    label(
        im,
        (33, 63),
        f"時間  {t:05.2f} s        指面間距  {(q.sum() - 2 * QOFF) * 1000:4.1f} mm        目標紙邊升高  {V[v, 2] - pos[2]:+5.1f} mm",
        22,
        "#c6e1f6",
    )
    label(im, (30, 614), "橘色  右側包覆片", 20, C2)
    label(im, (246, 614), "藍綠  左側包覆片", 20, C1)
    label(im, (470, 614), "紫色  內層", 20, (118, 94, 145))
    label(im, (644, 614), "深藍  指尖投影", 20)
    label(im, (865, 614), "灰色  杯身取樣", 20, "#5d6d83")
    label(
        im,
        (30, 652),
        "固定剖面通過原始抓點，縱軸為相對高度（mm）。線條表示紙面中心，線寬不代表厚度。",
        19,
    )
    proc.stdin.write(im.tobytes())
proc.stdin.close()
if proc.wait():
    raise RuntimeError("ffmpeg failed")
