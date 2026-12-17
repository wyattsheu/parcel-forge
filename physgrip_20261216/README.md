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
