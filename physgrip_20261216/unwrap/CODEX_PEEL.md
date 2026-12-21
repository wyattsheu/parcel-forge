# FR3 馬克杯拆包實測 · 2026-12-21

**未完成拆包。** 5 次 Isaac Sim 6 實跑中，1 次未到達，4 次進入抓取。4 次退手後再等 3 秒，原有俯視指標均為 0% 可見。沒有進入抓杯階段。

沿用場景 D 的雙 FR3、原包覆馬克杯、紙箱與 `unwrap_task.py` 的關節控制器。測試分別控制其中一臂，使用接觸與摩擦。初始狀態為 d0_A，網格 71 × 71，厚度 4 mm，E 5 MPa，bend 30，fold_memory 0。運動中沒有綁定物體、修改紙面節點或切換材料。每組各跑一次，不能推估成功率。

| 試驗 | 結果 | 紙面進入指尖的最大取樣深度 | 退手 3 秒後杯子位移 |
|---|---|---:|---:|
| [B 右臂跨箱](codex_runs/b.json) | 高處預備位誤差 29.7 mm，停止 | 未接近 | 未測 |
| [C 左臂 20°](codex_runs/c_section.mp4) | 抬 10 mm 時目標邊升 7.72 mm，已脫離指間 | 1.871 mm | 1.23 mm |
| [D 右臂收摺](codex_runs/d_section.mp4) | 閉合時紙邊向右移約 21 mm，試提時空夾 | 0.355 mm | 1.52 mm |
| [E 右臂撥開再夾](codex_runs/e_section.mp4) | 邊緣移動，閉合時已空夾 | 1.739 mm | 1.70 mm |
| [F 左臂深入](codex_runs/f_section.mp4) | 抬 10 mm 時兩點仍在指間，抬 20 mm 時已滑脫 | 1.065 mm | 1.55 mm |

F 的 [事件紀錄](codex_runs/f.json) 顯示，抬 10 mm 時，閉合區兩點相對閉合時跟隨 7.68 mm。目標紙邊相對動作前升高 4.46 mm，因閉合時它已被壓低。抬 20 mm 時，目標邊相對初始升高 8.11 mm，指間區已空。兩指受力不對稱。F 同時改了深度、平移量和閉合指令，無法單獨歸因。下一個有辨識力的測試是固定 F 的動作，在失去抓點前量指面接觸，對比更細的接觸網格，並分開測試先向折線移動和直接上提。

## 讀取資料

影片由 20 Hz 軌跡重建。固定剖面通過原始抓點，手指是投影，紙面只畫中面。三維檢查另見每組的 `*_audit.json`。檢查器在指尖附近把每個三角形每邊細分為 6 段，檢查取樣點是否在 USD 手指幾何內，以最近表面距離估計深度。這是離散取樣，可能漏掉瞬間穿透，與物理引擎內部碰撞形狀也可能有差異。未驗證全場景無穿模。

`near` 為指尖附近的幾何候選點，`follow_mm` 為閉合時候選點的垂直位移中位數，空集合時記 0。即使這些點後來離開手指仍追蹤它們，必須同時看間距、接觸與剩餘點。杯子位移相對進場前，`released_3s` 從張開並退手完畢開始計時。因為紙在張開前就脫手，這些試驗無法給出可靠的回彈率。

## 本地重跑

由 physgrip_20261216 執行。設 ISAAC_PY 為本地 Isaac Sim 6 的 Python 啟動器、SCENE_USD 為原場景檔案，旁邊需有 scene_info.json。可指定 D0_NPZ 為既有沉降狀態。缺少預設狀態時啟動器會先沉降 20 秒。GPU 求解每次可能略有差異。未上傳場景、原始網格或軌跡陣列。使用新名稱可保留原始實測檔案。

```bash
bash unwrap/codex_peel.sh try_c --arm L --mode vertical --angle 20 --station 25 --insert 9 --depth -4 --opening 19 --grasp 6.4 --preheight 58
bash unwrap/codex_peel.sh try_d --mode gather --arm R --flap j0 --station 36 --angle 0 --opening 22 --insert 2 --depth -4 --press 3 --preheight 65
bash unwrap/codex_peel.sh try_e --mode tuck --arm R --flap j0 --station 36 --angle 0 --opening 23 --insert 5 --depth -9 --preheight 68
bash unwrap/codex_peel.sh try_f --arm L --mode vertical --angle 20 --station 25 --insert 10 --depth -8 --opening 19 --grasp 6.0 --preheight 58
"$ISAAC_PY" unwrap/codex_replay.py unwrap/codex_runs/try_f.json
"$ISAAC_PY" unwrap/codex_audit.py unwrap/codex_runs/try_f.json
```

回放需要 FFmpeg、Noto Sans CJK、OpenCV、Pillow。幾何檢查使用 trimesh、rtree 和原有 finger_inside.py。控制器從同目錄的 unwrap_task.py 載入場景初始化段，依賴該版程式的分段標記。

另附 `codex_pair.py`，在右手挑起後快速篩選左手位置。使用實際關節位移 q，內側淨空為 2 × (q − 5.6 mm)。對於 15 mm 指令，淨空是 18.8 mm。原 handover_plan2.py 用 30 mm 建立幾何，控制器則送出 15 mm 指令。快速搜尋僅試 j35 局部位置，通過幾何篩選仍需要 IK 與接觸驗證。這些離線候選未用於上表的單臂試驗。

```bash
"$ISAAC_PY" unwrap/codex_pair.py liftstate.npz d0_A_scene.npz d0_A.npz plans.json
```
