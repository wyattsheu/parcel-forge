# 場景 C 參數對照（原始 volwrap vs 目前 surface wrap）

數值讀自原場景 USD（`dualarm_fr3_carton_wrap.usd` 的 `/World/plate`、`/World/plate_mat`、`/World/film`、`/physicsScene`）與 `fr3_package_task.py` 預設值。

## 物理材質（決定受力）

| 參數 | 原始 volwrap（同事場景） | 目前（surface deformable） | 為什麼改 |
|---|---|---|---|
| 模型 | 體積 FEM（TetMesh），布面 36×36 + 厚度層 | 表面 FEM（三角網格，殼） | 動態剛體指墊對體積 FEM 幾乎沒有反力／摩擦（5.1 與 6.0.1 都量過，見 FINDINGS），夾不起來 |
| 網格間距 | 布面 13.9 mm | 交付場景：13.9 mm（36×36）；pouch 起始狀態：7.0 mm（約 81×27，約 510×180 mm；頸 15 mm、平行壁 35 mm、貼合間隙 3 mm） | pouch 是新建的起始形狀，用較細網格 |
| 楊氏模數 E | 2,000 Pa（體積） | 5 MPa（殼面內） | 體積 E 2 kPa 換成 4 mm 殼時面內近乎無剛性；5 MPa×4 mm 為塑膠膜量級（估計值） |
| 泊松比 | 0.45 | 0.45（`--poisson` 預設） | 不變 |
| 彎曲剛度 | 由體積厚度隱含 | 場景 A：12 kPa；場景 C 最終：**6 kPa**（surfaceBendStiffness，單位 Pa） | 12 kPa 披覆 6a 未過（下垂 32 mm）；6 kPa 過（42.5 mm）；場景 A 的 6 kPa 敏感度測試也通過 |
| 厚度 | 4 mm（體積） | surfaceThickness 4 mm | 不變 |
| 密度／面密度 | 25 kg/m³ → 0.1 kg/m² | 25 kg/m³ × 4 mm = 0.1 kg/m² | 不變（pouch 片 9.4 g） |
| 摩擦 | 0.8 / 0.8 | 0.8 / 0.8；手指材料 static 1.0 / dynamic 0.8（場景原值） | 不變 |
| 阻尼 | elasticityDamping 0.02，linearDamping 0.6 | bend/elasticity damping 0.85，linearDamping 0.6 | 殼模型需較大阻尼避免抖動 |
| 碰撞 restOffset / contactOffset | 0.5 / 2 mm | 2 / 6 mm | NVIDIA SurfaceDeformableDemo：contactOffset = 3×restOffset；restOffset ≈ 半厚 |
| maxLinearVelocity | 未設 | contactOffset × 240 = 1.44 m/s | 同上 demo 準則，避免穿透 |
| 自碰撞 | 關 | 開，過濾距離 6 mm（平面過濾姿態） | 多層包覆必須有自碰撞 |
| 求解迭代 | 128 | 64（場景 A、場景 C 最終） | 場景 C 曾試 128＋960 Hz（夾力較大但泡泡紙持續抖動、保持慢滑），最終回到 64 |
| maxDepenetrationVelocity | 0.5 m/s | 場景 C pouch 測試用 20 m/s | 0.5 時被夾的兩層泡泡紙回推力只有 0.3 N、被壓進手指（po5）；≥ 5 後 1.1–1.2 N、手指內 0（po7）。屬求解器參數，非材料 |
| 靜止形狀 | 體積 rest | 交付轉換：restShapeDefault（保留包裝形狀）；pouch：靜止形狀 = 起始 pouch 形狀 | 與原交付包材同一作法（用靜止形狀撐住襯墊形狀） |

場景物理設定：TGS、GPU dynamics、CCD 開、gpuMaxDeformableSurfaceContacts 4,194,304（未改）；timeStepsPerSecond：**最終 240（與原場景相同）**。960 Hz／128 迭代雖讓夾力由約 1.1 N 升到約 2.6 N，但泡泡紙在靜置時持續抖動（頂點 p95 3–12 mm/s），240 Hz 靜置後最大 0.08–0.70 mm/s；最終以「夾更深（壁 60 mm、夾在壁頂下 35 mm）」補足夾持。

## 碰撞模型（剛體）

| 物件 | 近似 | contactOffset / restOffset | 量測 |
|---|---|---|---|
| FR3 手指（CustomGripper/geometry） | convexDecomposition | 1 mm / 0 | — |
| 馬克杯 /World/mug/geo | convexDecomposition（render 網格 24,832 點） | 4 mm / 1 mm | 裸杯夾杯口（ctrl_nowrap）閉合指墊間距 12.34 mm，但 render 杯壁只有 5 mm（r 41.1–46.1）→ 碰撞殼在杯口處比外觀厚約 7 mm |
| 紙箱 | 運動學（kinematic） | 場景原值 | — |

穿模判定一律用真實網格 winding number（手指碰撞網格、杯子 render 網格），並以 PhysX 成對接觸力判定手指／手掌是否直接碰到杯子。

## 視覺材質（不影響受力）

| 項目 | 原場景 | 目前 |
|---|---|---|
| 泡泡紙外觀 | `/World/sheet_vis` 網格 + `/World/film`（UsdPreviewSurface，淺藍白 0.90/0.95/0.97、roughness 0.18、`bubble_normal.png` 法線貼圖） | 測試中把 `/World/sheet_vis` 關閉，改用 `/World/bubble_sheet_vis`（與物理網格同拓樸，每 8 步同步頂點，淺藍 0.78/0.88/0.97）；物理網格本身設為不可見 |
