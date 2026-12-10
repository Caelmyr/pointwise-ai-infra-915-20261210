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
| `auto-plan` | `draft`、`run`、`strategy`（`pattern` 贴纹样/`motion` 减切换，默认 `pattern`）、可选 `frame` | 每位置精确占空与证据状态、全部双向预算候选卡的逐格误差/总误差/切换/掩码、选定卡、可行性与可查原因 |
| `auto-card` | `card`、`draft`、`run`、`frame`、`maker`、`strategy`、可选 `note` | 规划选定卡经原 `punch-file` 路径落账，返回标准卡与 `auto` 工艺凭证（策略、同代价规则、证据指纹、候选数） |
| `auto-card-view`、`auto-cards` | `card`；或 `draft`/`strategy` 筛选 | 自动签卡的策略凭证，或自动卡索引 |
| `card`、`card-rows`、`card-dwell`、`card-diff`、`card-scan-review` | 卡号，或卡号和拍段，或两卡 | 卡内容、实际孔位、持续提起或卡间差异 |
| `weave-issue`、`job-card` | `job`、`card`、`technician`，取卡用 `job` 和可选 `from_pick`、`rows` | 发卡承诺和真实按拍提经指令 |
| `job`、`job-check`、`job-queue`、`shift-sheet`、`draft-jobs`、`crew-map` | 作业、开口板、人员或稿号筛选 | 进度、卡和回件绑定、待执行项 |
| `job-beats` | `job`、可选 `receipt`（缺省取结案回件或最近回件） | 每拍实发片名/位掩码与实收片名/位掩码、逐拍是否一致、工单待验标记 |
| `swatch-return` | `receipt`、`job`、`frame`、`operator`、`masks` | 实际开口迹和验收状态（`accepted`/`totals_mismatch`/`beat_mismatch`）及可读拒收原因 |
| `swatch`、`swatch-grid`、`swatch-check`、`job-swatches`、`swatch-stops` | 回件或工作号 | 设备实际行、可读图样、异常说明和回件历史 |
| `swatch-diff`、`swatch-register`、`plate-receipts` | 两回件号，或设备与人员筛选 | 回件差异、回件数和设备使用汇总 |

两条扫描事件如身份相同且字段相同只存一次，内容冲突时整次请求失败。`null` 行用于传感器尾部补齐。一次工作轮中重复观察同一坐标和小格时，有效观测一致才采用，冲突或不可用观测可以读回。不同小格不要求区块等大。

自动交机以密度看板的精确比例为唯一目标分数：每个 `(稿号, 轮次, 拍, 片)` 的目标占空来自同坐标、等面积的真实小格；同一小格多条一致有效读数只贡献一次，冲突小格剔出并经 `scan-disputes`/`auto-plan` 单独报告，`null` 补齐与 `usable=false` 读数不进分母。规划把每格变成二值指令，同时满足图稿每拍提片数 `picks` 与每经片总提起次数 `lifts`；目标比例正好为 0 或 1 的格只能按实测值打孔（硬约束）；其余格的误差为该格实际 0/1 与比例的绝对差，全部格之和必须不超过 `error_limit`（`num/den` 精确比较）。`auto-plan` 枚举双向预算合规卡并按策略排名：`pattern` 的排名键为 `(总误差, 相邻拍掩码切换数, 图稿经片序拍行码元组)`，`motion` 为 `(切换数, 总误差, 拍行码元组)`；同代价时取字典序最小拍序，规则随响应 `tie_break` 返回。某位置没有可用扫描时 `blocker=evidence` 并列出缺口，`auto-card` 拒绝签卡——缺测不是实测零。数据完整但没有卡满足预算或误差限时，`blocker` 为 `budget_or_forced_conflict` 或 `error_limit_exceeded`，并返回最小可达误差与全部候选；此时手工 `punch-file` 流程不受限制。同一稿、轮、策略在逐条、微批、乱序、分块或批量接入后，目标分数、可行性与签出卡（拍序、掩码、误差、切换、指纹）一致。

手工提经卡可在没有扫描时保存。误差字段描述已测位置。发卡记录锁定卡与开口板身份；`auto-card` 并不另建发卡链路，而是把规划拍序交给同一个 `punch-file`，卡记录形状、`card_sha256`、`mechanical.masks/switches` 与手工卡完全一致，策略凭证另存 `autocards` 表。工位回件记录实测掩码和工单：先核对拍数与经片使用总数，再做逐拍掩码比对；三项全部一致才 `accepted` 并结束工作号。拍数或总数不符为 `totals_mismatch`；总数与拍数守恒但逐拍不同（例如相邻两拍改成 L/R 同提与全不提，实物出现宽梭口和空抬）为 `beat_mismatch`，回件、实际迹与中文拒收原因照常落账，工单保持 `waiting` 并写入 `review.state=pending_verification`，必须用新回件号提交与卡逐拍一致的读数才能结案；历史拒收始终可经 `swatch`、`job-swatches`、`swatch-check` 读回。`job-beats` 给出每拍实发与实收对照。开口板位数不足、未知标识或同身份修改都会有明确失败。有效域内的回件先留下工作记录，并返回当前回件状态。
