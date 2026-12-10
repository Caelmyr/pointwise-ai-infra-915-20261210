# 数据与工作台操作

使用 CLI `work` 或 HTTP `POST /api/<操作>` 执行下列工作。`GET /healthz` 核对账本可读，`GET /routes` 列出操作。拍号从 1 开始。开口板槽位按登记顺序从最低位起编号。用分子 `num` 与分母 `den` 序列化精确值，未测到可用样本时使用 `null`。

| 操作 | 请求字段 | 结果 |
| --- | --- | --- |
| `draft-save` | `draft`、`title`、`shafts`、`picks`、`lifts`、`error_limit` | 织带目标、每拍开口量和每片提经预算 |
| `draft`、`draft-targets`、`draft-map`、`draft-shaft-windows` | `draft` | 原稿、总量、相邻拍分组及经片可用拍 |
| `draft-grid`、`draft-capacity`、`draft-diff`、`draft-load-intervals` | 稿号加可选拍范围或容量，或两个稿号 | 小格坐标、容量提示或预算差异 |
| `scan-add` | `draft`、`run`、`rows`。每个小格含 `pick`、`shaft`、`patch`、`event`、`ink`、可选 `usable` | 新接收、重放和补齐计数 |
| `scan-trace`、`scan-patches`、`scan-inventory` | `draft`、`run`，可按拍和经片筛选明细 | 原始来源、所见小格和状态计数 |
| `scan-retakes`、`scan-work`、`scan-runs`、`scan-disputes` | 稿号和扫描轮次，`scan-runs` 只需稿号 | 复扫清单、采集工作量及已录扫描轮次 |
| `density`、`density-window`、`density-coverage`、`density-extremes` | 稿号、轮次、可选 `detail` 或拍范围 | 等面积小格的精确占空、经片和拍方向边际、证据覆盖 |
| `density-compare`、`density-cell-diff`、`density-gaps` | 同稿多轮、两轮或一轮 | 各轮报表、同坐标占空差和证据缺口 |
| `frame-install`、`frame` | 开口板 `frame`，登记含 `label`、`slots`、`max_open` | 实际槽位及最多开口数 |
| `frame-fit`、`draft-frame-fit`、`frame-motion`、`frame-remap`、`frame-cycle` | 兼容筛选或开口位掩码 | 适配板、手柄动作或不同板位转换 |
| `punch-preview`、`punch-file` | `card`、`draft`、`frame`、`maker`、`run`、`pattern`，每拍是提起片名数组 | 手工拟卡或签入手工卡、精确误差和换片计数 |
| `card`、`card-rows`、`card-dwell`、`card-diff`、`card-scan-review` | 卡号，或卡号和拍段，或两卡 | 卡内容、实际孔位、持续提起或卡间差异 |
| `weave-issue`、`job-card` | `job`、`card`、`technician`，取卡用 `job` 和可选 `from_pick`、`rows` | 发卡承诺和真实按拍提经指令 |
| `job`、`job-check`、`job-queue`、`shift-sheet`、`draft-jobs`、`crew-map` | 作业、开口板、人员或稿号筛选 | 进度、卡和回件绑定、待执行项 |
| `swatch-return` | `receipt`、`job`、`frame`、`operator`、`masks` | 实际开口迹和验收状态 |
| `swatch`、`swatch-grid`、`swatch-check`、`job-swatches`、`swatch-stops` | 回件或工作号 | 设备实际行、可读图样、异常说明和回件历史 |
| `swatch-diff`、`swatch-register`、`plate-receipts` | 两回件号，或设备与人员筛选 | 回件差异、回件数和设备使用汇总 |

两条扫描事件如身份相同且字段相同只存一次，内容冲突时整次请求失败。`null` 行用于传感器尾部补齐。一次工作轮中重复观察同一坐标和小格时，有效观测一致才采用，冲突或不可用观测可以读回。不同小格不要求区块等大。

手工提经卡可在没有扫描时保存。误差字段描述已测位置。发卡记录锁定卡与开口板身份。工位回件记录实测掩码和工单，按经片使用总数与拍数进行结案；回件查询列明与预期的逐拍差异。开口板位数不足、未知标识或同身份修改都会有明确失败。有效域内的回件先留下工作记录，并返回当前回件状态。
