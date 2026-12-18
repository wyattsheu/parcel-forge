> **重要（2026-12-18）**：`videos/scenarioC_package_lift_demo.mp4` 是場景 C（pouch／吊帶整包提起）的中間成果，**不是最終任務**。
> 使用者已判定 pouch 形式偏離原始包覆場景、材料過硬過彈；最終任務改為場景 D「從原始包覆狀態逐步拆開泡泡紙」（見 ACCEPTANCE.md），進行中。

# physgrip：雙 FR3 純物理抓取泡泡紙

FR3 只靠夾爪的接觸、夾持力和摩擦，把一張泡泡紙從紙箱上夾起、提離、移動並放下。沒有 attachment、joint 或其他非物理輔助。
技術報告：`REPORT.md`；驗收規格：`ACCEPTANCE.md`；Demo：`videos/fr3_bubblewrap_physical_grasp_demo.mp4`。

## 需要
- Isaac Sim 6.0.1（本機：`/isaac-sim/test_scripts/isaacsim6/python6.sh`），NVIDIA GPU（deformable 只能在 GPU 跑）。
- 場景：`dualarm_fr3_v3_volwrap_20261215/dualarm_fr3_carton_wrap.usd` 和同資料夾的 `scene_info.json`（壓縮檔裡有附）。
  `fr3_sheet_task.py --usd <路徑>` 指定位置。

## 執行
```bash
PY=/isaac-sim/test_scripts/isaacsim6/python6.sh
$PY fr3_sheet_task.py --out runs/r1.json                       # 最終設定，跑一次（約 1.5 分鐘）
$PY fr3_sheet_task.py --seed 3 --out runs/r3.json              # 隨機擾動（±5 mm、±3°）
$PY fr3_sheet_task.py --seed 6 --video demo.mp4 --out runs/d.json
$PY finger_inside.py runs/r1.npz runs/r1.json                  # 穿透量（真實鉤指網格）
./run_repeats.sh                                               # 5 次重複
$PY fr3_sheet_task.py --export_usd scene.usd --out runs/x.json # 只匯出最終場景
```
輸出：`runs/<名字>.json`（RESULT 與每個階段的事件、取樣）、`.txt`（log）、`.npz`（布頂點快照）。
看 log 最後的 `RESULT`：`passed` 和 5 個條件。

`gpu_run.sh` 是 GPU 排隊（同時最多 2 個 Isaac）；遇到 OOM / CUDA 錯誤會印 `### GPU_RUN_INVALID`，那次不算。

## 檔案
| 檔案 | 內容 |
|---|---|
| `fr3_sheet_task.py` | 場景修改、泡泡紙（surface deformable）、右手 FR3 IK 控制、量測 |
| `finger_inside.py` | 用鉤指碰撞網格算多少布頂點陷進手指 |
| `run_repeats.sh` | 5 次重複 |
| `runs/final_s1..5.*`、`runs/demo_s6.*` | 最終設定的實測紀錄 |
| `scene/fr3_bubblewrap_task_scene.usd` | 匯出的最終場景（只在壓縮檔，不放 GitHub） |

## 其他（2026-12-16 後段）
| 檔案 | 內容 |
|---|---|
| `fr3_inbox_task.py` | 環境原本的箱內包材（換成 surface）+ 杯子已取出的開箱任務；實測沒有可夾特徵（報告 6.4） |
| `convert_volwrap_to_surface.py` | 產生 `FR3_SCENE_DIR` 格式的場景資料夾，只把 `/World/plate` 換成 surface 包材，並驗證靜置穩定 |
| `overlay/physgrip_override.usda` + `overlay/fr3_bubblewrap_task.usda` | 只含本次修改的 USD 疊加層；頂層檔用相對路徑疊在原本場景上 |
| `run_sensitivity.sh` | E、彎曲各 ×0.5 / ×2 的敏感度測試 |

## 場景 C（最終驗收）：含杯包裹的純物理抓取—抬起—移動—放下

```bash
cd physgrip                       # 或解壓後的資料夾
./run_final.sh my_run --seed 0                                   # 最終設定（約 10–25 分鐘，單一 GPU）
./run_final.sh my_demo --seed 1 --out_dir pouch --video videos/my_demo.mp4   # 錄影（雙鏡頭＋即時數據）
FR3_SCENE=/path/to/dualarm_fr3_carton_wrap.usd ISAACSIM_PY=/path/to/python6.sh ./run_final.sh ...   # 自訂場景／Isaac Sim 6.0.1 啟動器
```
- 結果：`runs/<name>.json`（`result.criteria`、`move_release`），文字記錄 `runs/<name>.txt`；驗收標準 `ACCEPTANCE.md` 場景 C。
- 主要程式：`fr3_package_task.py`（pouch 起始狀態、PhysX 手指↔杯接觸力感測、winding 穿模檢查、移動與放下）。
- 對照：`./run_final.sh ctrl --finger_mu 0.02 --fric 0.02`（摩擦）、`--ctrl_nowrap 1`（裸杯，接觸感測陽性對照）、`--drape 1 --settle 12`（材料披覆測試）。
- 紀錄：`runs/scenarioC/scenarioC_log.md`（每次實驗與失敗原因）、`runs/scenarioC/scenarioC_params.md`（原始 vs 目前參數）、`runs/scenarioC/fixed_set7_summary.md`（最終 seed 0–4）。
- 現況：除包覆（cC3）外 5/5 通過；cC3 未過，見 REPORT.md 第 7 章。
