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
