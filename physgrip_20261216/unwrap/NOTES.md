# 場景 D（拆包）工作紀錄

## 原始來源
- 雙 FR3 場景：`bobble_warp/dualarm_fr3_v3_volwrap_20261215/`（`dualarm_fr3_carton_wrap.usd`、`scene_info.json`、`build_log.txt`）：
  泡泡紙 = volume deformable（TetMesh 3116 點、4937 四面體；firm 面板＋線鉸鏈＋tent），E 2000 Pa、ν 0.45、25 kg/m³、摩擦 0.8、自碰撞關；
  外觀 `/World/sheet_vis`（厚殼）＋ `/World/film`（bubble_normal.png）。四片（前後左右）摺起，從上方蓋住橫躺的杯子，箱蓋關著。
- 同事原始包：`bobble_warp/volwrap_carton_20261215_novideo/`（README、`sim/deform_wrap_test.py`）：線鉸鏈「不記折角，放手後不會彈回」；
  拆包示範用隱形 kinematic 錨點翻片（不是純物理），以「杯子俯視露出比例」為進度指標。

## 並排對照
`figs/original_vs_modified.png`（`side_by_side.py` 產生）：A 原始 volwrap／B 我的 surface 轉換（布面網格與 A 完全相同）／C 場景 C pouch（已停用）＋差異表。
`figs/m4_settled_view.png`：原始包裝（surface、rest 平、bend 3 kPa）靜置後，在打開的紙箱內，使用原始泡泡材質。

## 「像鐵片／Q 彈／放手彈回」根因（設定層面）
1. rest = 包好的形狀（`restShapeDefault`；pouch 則 rest = pouch）→ 彎曲剛度把材料拉回包覆形狀。原設計的線鉸鏈是不記折角。
2. 視覺：測試時用單色薄面，沒有原始 bubble 法線貼圖與厚度外皮。
3. E 5 MPa×4 mm 的面內剛度約等於 LDPE 薄膜（約 200 MPa × 約 0.1 mm，量級估計），不是主因；彎曲 6–12 kPa 是用披覆測試校的。
PhysX surface deformable 的彎曲剛度是整片一致（可逐邊指定 rest 角 `restAdjTriPairs/restBendAngles`，但無法讓摺線剛度為 0），
所以改用「rest 為平面（flatDefault）＋低彎曲剛度」：摺痕不記憶，包裹靠重力／摩擦維持。

## 材料靜置測試（原始包裝在箱內、240 Hz、6 s、unwrap_task.py）
| run | rest | bend | 靜置後俯視露出 | 包材最高點變化 | 伸長 |
|---|---|---|---|---|---|
| m1_rest_b12k | 包好形狀 | 12 kPa | 1.4% | 0 | 1.008 |
| m2_flat_b12k | 平 | 12 kPa | 10.8%（略超 D1 10%） | +25 mm（片自己翹起） | 1.019 |
| m3_flat_b6k | 平 | 6 kPa | 4.0% | +18 mm | 1.014 |
| m4_flat_b3k | 平 | 3 kPa | 3.9% | +8 mm | 1.010 |
→ rest 平＋bend 3–6 kPa：包得住（D1 通過）且摺痕不記憶；3 kPa 亦通過披覆 6a。

## 原始 volume 模型能否直接夾：最小重現（`grip_debug_20261216/coupling/pad_rig.py --plate deform`，不含場景）
兩片 34 g 指墊（FR3 指驅動 3000 N/m、maxForce 20 N）夾一塊直立的 volume deformable 板（厚 4 mm、兩層，同原始 firm 區），再把夾具抬 80 mm：
| run | E | maxDepenetrationVelocity | 板子上升 | 指墊閉合後間距 |
|---|---|---|---|---|
| v2k_md05 | 2 kPa（原始） | 0.5（原始） | 2.7 mm | 0.0 mm |
| v2k_md5 | 2 kPa | 5 | 1.7 mm | 0.0 mm |
| v2k_md20 | 2 kPa | 20 | 2.5 mm | 0.0 mm |
| v2m_md05 | 2 MPa | 0.5 | −51.5 mm（被撞倒） | 0.0 mm |
| v2m_md20 | 2 MPa | 20 | −116 mm（被撞倒） | 0.0 mm |
→ 指墊直接穿過 volume 網格閉合到 0 間距，板子不會被帶起；提高 maxDepenetrationVelocity 無效（不同於表面模型）。
根因：Isaac Sim 6.0.1／PhysX GPU volume deformable 對動態剛體指墊不產生足以阻擋的接觸反力，因此無正向力、無摩擦。
→ 最接近原始形態的替代：同一張布面網格、同一包覆形狀，改為 surface deformable（並排圖 B），rest 改平面以去除包覆記憶（限制：彎曲剛度全片一致，無法做「鉸鏈處剛度 0」）。

## D0 無機械臂基準（40 s、240 Hz、maxdepen 20）
| run | rest | bend | 6 s／20 s／40 s 露出 | 包材最高點 | 杯子移動 |
|---|---|---|---|---|---|
| d0_flat3k_r1 | 平 | 3 kPa | 4.3／3.5／4.5% | 0.9587→0.9589 | 5.0 mm |
| d0_flat3k_r2 | 平 | 3 kPa | 4.7／3.5／4.1% | 0.9588→0.9589 | 5.1 mm |
| d0_rest3k_r1 | 包好形狀 | 3 kPa | 2.7／3.3／3.9% | 0.9509 | 6.4 mm |
| d0_flat6k_r1 | 平 | 6 kPa | 3.2／4.4／3.8% | 0.9657→0.9662 | 4.1 mm |
→ 全部 <= 10%（D0 通過）；rest 平的包裹只在前幾秒略翹（之後最高點不再上升），不會自行持續散開。

## 箱內夾取可行性（`grasp_feasibility_sweep.py`，CPU，sd_flat3k 靜置狀態）
- 沿布面切平面接近（指墊夾住布邊）的 5376 個姿勢：**0 個不碰撞**；碰撞分類：紙箱 5207（側壁頂 z 0.954–0.960，包裹頂 0.959，布邊 0.90–0.95 都在側壁頂以下）、只碰杯子 169。
  → 水平接近必撞箱壁（這也是先前場景 B 失敗的幾何原因）。
- j0 片截面：頂部 x 0.30–0.36 m、z 約 0.95（下方是杯子，杯頂 0.934），x 0.39–0.41 轉角沿 +x 側壁垂直下到箱底，再往回成為杯子底下的一層。
  j0 與 j35 的自由邊在中央 x ≈ 0.299 對接（接縫）；兩片的 y 兩端（|y| 約 0.1）布邊下方有 33–58 mm 空間（下面是 ±y 兩片）。
- 下一步：往下傾 20–65° 的接近方向（越過側壁與箱蓋）的掃描進行中。

## 機械臂探測
| run | 動作 | 結果 |
|---|---|---|
| r1_j0 | 由上往下壓在 j0 片中段（x 0.351）＋沿 x 收攏夾（gather pinch） | 指墊間泡泡紙 4→2→0 點；手指幾乎閉合（6.96 mm）沒拱起摺；片子沒被打開（2.2 mm），露出 1.4→2.8%；手指↔杯 0 N。夾點下方 +x 指在杯子尾端外（無支撐），壓下去只是把片壓陷 |
