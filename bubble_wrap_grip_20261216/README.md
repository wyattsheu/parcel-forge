# 泡泡紙夾持除錯（2026-12-16）

> **更新：純物理（只靠接觸與摩擦）抓取已經成功，在 `../physgrip_20261216/`。**
> 本資料夾第 1 點的「夾住後黏上」不符合純物理的目標，已經不再採用；這裡保留當天的除錯過程與證據。

對象：FR3 雙臂場景 `dualarm_fr3_v3_volwrap_20261215` 裡的 volume deformable 泡泡紙（volwrap）。
問題：FR3 鉤指用摩擦夾不起泡泡紙；另有穿模、一碰就彈開兩個附帶現象。
環境：Isaac Sim 6.0.1（omni.physx 110.1），RTX 5090，PhysX GPU dynamics。

`實測` = 有跑過，結果在 `results/`；`推測` = 沒有驗證。

## 結論

1. **現在能用的修法：夾住後黏上（實測）。** 手到夾的位置、手指還張開時，把兩指之間的布頂點用
   `OmniPhysicsVtxXformAttachment` 黏到 `panda_hand`。接著手指合到每側 8.1 mm 再上提，放開時移除 attachment。
   - 被黏住的頂點跟著上升 99.1 / 100 mm；整張 3116 點裡有 1265 點升超過 20 mm。修前沒有任何一點超過 20 mm。
   - 6.0.1 要注意：**只放 VtxXform prim，不要加 `PhysxAutoDeformableAttachmentAPI`**，否則 omni.physx 110 會把
     黏著的頂點清單改寫成整張布，整張布會被釘在手上。
   - 影片：`videos/fr3_grip_BEFORE_vs_AFTER.mp4`（上：只靠摩擦；下：夾住後黏上）。
   - 可重用的函式：`scripts/pinch_attach.py`。
2. **只靠摩擦，現在的 volume 包材夾不起來（實測）。** 試過以下全部，都夾不起來：
   - 摩擦 0.8–20
   - 楊氏模數 2e3–2e6 Pa
   - 密度 25–25000
   - 網格格距 4–14 mm、厚度方向 2–6 層
   - 手指碰撞體和 offset
   - 合爪寬度
   - 5.1 也一樣
3. **原因（實測，測試平台 `scripts/pad_rig.py`）：** 用力驅動的動態剛體指墊碰到 PhysX volume deformable，幾乎拿不到反作用力和摩擦。
   跟手指是不是 articulation 無關。

   | 測試平台設定 | 結果 |
   |---|---|
   | 剛體板 + 動態指墊（FR3 同款 drive） | 停在 7.66 mm，提起 80 mm |
   | volume 板（8 mm、2 MPa）+ 動態指墊，20 / 1 / 0.2 N | 合到 0 mm，穿過去 |
   | volume 板 + 非常硬的位置驅動動態指墊 | 停在 7 mm，但提不起（-0.2 mm） |
   | volume 板 + **運動學**指墊 | 提起 77–78 mm |
   | **surface deformable 片 + 動態指墊（FR3 同款 drive）** | **停在 1.6 mm，提起 78 mm** |

4. **surface deformable：測試平台夾得起來，FR3 場景裡還沒成功**（實測）。
   `scripts/fr3_grip_demo.py --surface_wrap 1` 會把原包材的 36×36 布面層建成 surface deformable
   （E 2e4、bend 1、厚度 4 mm、密度 25），再用真實 FR3 手指（原本的 drive、GPU pipeline）去夾。
   夾點固定在 v827 靜置後的位置，手轉到和布面平行，插深 12 mm（`results/surface_wrap/`）：

   | 合爪（每側） | 摩擦 | 合爪前兩指間頂點 | 結果 |
   |---|---|---|---|
   | 7.1 mm | 0.8 | 4 | 手指被擋在 7.12 mm（有反作用力），提起時滑掉，最高 11 mm |
   | 6.6 mm | 0.8 | 13 | 最高帶起 43 mm（19 點升超過 20 mm），然後滑掉 |
   | 6.1 mm | 0.8 | 6 | 擋在 6.28 mm，合爪時布被甩開（約 7 m/s），最高 13 mm |
   | 6.6 mm | 2 | 47 | 合完兩指間 0 點，最高 14 mm |
   | 6.1 mm | 2 | 9 | 最高 15 mm |

   和 volume 版本比：手指會被布擋住，也帶得起一部分布，但還不夠夾住。
   推測（未驗證）：surface 版本的靜止形狀是包好的形狀加上彎曲剛度，會一直把布拉回原位；夾點附近的網格對 10 mm 寬的指墊來說太粗；合爪時布被甩開。
   自動選點在 surface 版本找不到合適的布邊（`SW_auto` 退回夾頂上的接縫，無效）。
5. **6.0.1 的 attachment 退化（實測，已找到修法）。** colleague 的 `deform_wrap_test.py` 在 6.0.1 翻片時，整張布會被拖走，
   原因同第 1 點的注意事項。拿掉 auto API 之後，6.0.1 的結果是 20/48/73/100%，和 5.1 的 20/51/71/100% 相符。
6. **無效的實驗（已排除，不要引用）：**
   - 代理指墊的 GPU-pipeline 版本：USD 驅動的運動學代理指墊在物理端沒有移動。
   - CPU-pipeline 下的 articulation 讀值異常。
   - 多支 Isaac 同時跑時 GPU OOM 的 run。

`FINDINGS.md` 是當天逐步記錄的版本，裡面有些推測後來被推翻了，以本 README 為準。

## 檔案

| 路徑 | 內容 |
|---|---|
| `scripts/fr3_grip_demo.py` | FR3 浮動手夾持測試台（手臂停用，只留 panda_hand + 兩根鉤指，drive、mimic、碰撞、材質都照原場景）。選項：`--attach`、`--release`、`--surface_wrap`、`--kin_hand`、`--align_normal`、`--video` 等 |
| `scripts/pinch_attach.py` | 夾住後黏上：`select_between_pads` / `attach` / `readback_count` / `release` |
| `scripts/pad_rig.py` | 不含場景的最小重現：兩片指墊 + 一片板（`--plate rigid/deform/surface`，`--kin` 改成運動學指墊） |
| `scripts/fr3_pinch_harness.py` | 較早的測試台版本（摩擦、楊氏模數、網格、版本的掃描用這支） |
| `scripts/gpu_run.sh` | GPU 排隊（最多 2 個 Isaac），遇到 OOM / CUDA 錯誤會印 `### GPU_RUN_INVALID` 並 exit 97 |
| `scripts/run_*.sh` | 各輪實驗的指令 |
| `results/coupling_rig/*.json` | 測試平台各組結果 |
| `results/fr3_harness/*.txt`、`results/demo/*.txt` | FR3 測試台各組 log 摘要 |
| `videos/fr3_grip_BEFORE_vs_AFTER.mp4` | 修前 / 修後對照影片 |

腳本裡的路徑是這台機器上的絕對路徑：場景在 `/isaac-sim/test_scripts/wyattsheu/bobble_warp/...`，
Isaac 在 `/isaac-sim/test_scripts/isaacsim6/python6.sh`。場景 USD 和 colleague 的程式沒有放進來。

## 怎麼跑

```bash
# 修好的版本（夾住後黏上），含影片
python6.sh scripts/fr3_grip_demo.py --target wrap --attach 1 --close_target_mm 8.1 --lift_mm 100 --hold_s 1.5 --release 1 --video out.mp4 --out runs/x.json
# 只靠摩擦（原始行為）
python6.sh scripts/fr3_grip_demo.py --target wrap --lift_mm 100 --out runs/y.json
# surface deformable 包材 + 真 FR3 手指（測試中）
python6.sh scripts/fr3_grip_demo.py --target wrap --surface_wrap 1 --close_target_mm 7.1 --lift_mm 100 --out runs/z.json
# 最小重現
python6.sh scripts/pad_rig.py --plate surface --young 20000 --thick_mm 4 --grid_mm 7 --density 625 --out r/surf.json
```

## 還沒做的

- surface deformable 包材在 FR3 場景內還夾不起來（第 4 點）：可以試更細的布邊網格、較低的彎曲剛度或平的靜止形狀、較慢的合爪。
- 「夾住後黏上」還沒接進 `fr3_v3_parallel_backend.py` 的完整雙臂流程（後端不在這台機器上）。
- Newton VBD（需要 Isaac Lab 3 / Isaac Sim 6.2）沒有測。
