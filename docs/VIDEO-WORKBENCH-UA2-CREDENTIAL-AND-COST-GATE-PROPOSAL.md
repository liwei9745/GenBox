# UA-2 理解通道凭据注入与费用门禁方案

修订：0.3。日期：2026-09-22。
状态：**设计已批准；第 3.1 节、第 3.2 节第 1-3 项及有限计费风险许可离线接线已实施并通过隔离测试**。
未读真实 Key、未发真实请求、未启用 Provider、未产生费用、
未改 DTO/存储/默认配置/生产注册。
实施记录见文末"实施记录（修订 0.2）"。
唯一工作树：`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-20260918`。
源码基线 `80ae348`；本轮本地接线检查点见 `docs/STATUS.md`。
参照实现：`video_workbench/ai/google_w35.py`（`W35Controller`、`W35CostEvidence`、
`W35AttemptJournal`）与 [W3-5 预检](VIDEO-WORKBENCH-W3-5-LIVE-PREFLIGHT.md)。
不重做 UA-1/U1-U3/W3-5/Omni 调研；不改 `preserve_source` 语义，不扩展音频。

## 0. 现有边界与本方案的关系

已交付且经离线验收的部件：

1. `video_workbench/ai/understanding_transport.py`：
   `ControlledUnderstandingHTTPTransport`，单次有界 POST，密钥由调用方显式传入，
   `trust_env=False`、禁止重定向、60s/15s 超时、64KB 流式读取、256KB 响应上限、
   12MB 请求上限、无重试、无轮询、无模型回退，提交线程上的 httpx/httpcore 日志已过滤。
2. UA-2a-d 准入：`AnalysisAuthority` 单次许可、`ControlledUnderstanding` 边界，
   以及 runner 在调用任何工厂之前持久化 `post_boundary=possible`。
3. 默认 `profiles` 为空，UI 显示"AI 理解/编辑不可用"。

本方案补齐服务端凭据注入的读写范围与理解通道费用证据门禁；本轮按已批准的
第 3.2 节第 1-3 项完成离线接线，仍不授权第 4 项真实理解调用。

## 1. 服务端凭据注入设计

### 1.1 来源

- 单一来源，服务端**进程环境**中的固定变量名
  `GENBOX_UA2_UNDERSTANDING_KEY`。不拼装、不枚举、不接受调用方指定，
  不实现仓库外文件来源。
- 明确排除：浏览器/localStorage、HTTP 请求体或查询参数、`main.py` 现有的
  provider 配置库、任务记录、结果记录、日志、错误消息、URL、截图、Git。
  现有 provider 凭据存储与理解通道**不共用**，避免把已有密钥面扩大。
- 读取实现收敛到一个模块（建议 `video_workbench/ai/credentials.py`），
  由它独占读取动作；其它模块只能拿到一个**不透明句柄**，不拿到明文字符串。

### 1.2 生命周期

```text
授权尝试开始
 -> loader 读取一次 env/文件
 -> 得到不透明句柄（repr 固定脱敏）
 -> 传输构造时把明文放入 header（仅此一处）
 -> 尝试结束后句柄随对象释放
```

- **单次读取范围**：每次授权尝试最多读取一次；不跨尝试缓存，不在模块级保存，
  进程重启后必须重新读取。
- **不持久化**：明文不进入 `records`、任务状态、结果、DAO 或任何磁盘文件；
  句柄不序列化。
- **不复制**：不从明文派生可供日志打印的掩码以外的任何副本；掩码仅用于
  "已配置/未配置"这一个布尔展示，长度与片段不入库。
- 传输已保证 header-only：明文只出现在 `x-goog-api-key` 请求头。

### 1.3 脱敏边界（全部要求有测试断言）

| 面 | 要求 |
| --- | --- |
| `repr`/`str` | 句柄与传输对象的 repr 不含明文（沿用 W3-5 `repr=False` 手法） |
| 异常 | 有界错误消息不含明文；不使用 `raise ... from exc` 泄露原异常文本 |
| 日志 | 提交线程的 httpx/httpcore 日志过滤（已实现）；本包不新增明文日志点 |
| URL | 明文永不进 URL/查询串；无重定向（已实现） |
| 记录 | 任务/结果/历史记录中不出现明文或可复原片段 |
| 诊断 | 任何新增诊断输出默认关闭，且不得打印原始请求头或请求体 |

### 1.4 默认不可用态

- 未配置凭据：loader 返回"不可用"，传输**无法构造**，许可**不发放**。
- `profiles` 默认仍为空：`AIViews.profiles` 返回 `unavailable`，
  UI 文案保持"AI 理解/编辑不可用"；即使配置了凭据，也不自动注册 Provider、
  不自动产生可调用 profile。
- 结论：**未配置凭据时，理解能力明确不可用**，而不是"可提交但失败"。

## 2. 费用证据门禁

### 2.1 参照口径

W3-5 的 `W35Controller.arm()` 默认拒绝，除非类型化证据声明以下**三项全部核验**：
适用价格卡、保守最坏估算、账户侧硬停止；且不四舍五入、不允许低估、
硬停止不得高于费用上限、批准必须字面 `true`。本方案沿用同一形状，
但**价格类别与最坏用量口径按理解通道重算**，不照抄编辑通道。

### 2.2 适用价格类别（理解通道）

理解请求为一次同步、无状态、内嵌短视频的 Interactions 文本响应
（`background=false`、`stream=false`、`store=false`）。计费类别需要对以下
每一项取得**可核实的官方价格**：

1. 输入：文本输入 token。官方当前标准付费价为 2026-12-31 前
   `$0.75/1M tokens`（2027-01-01 起 `$1.50/1M`）。
2. 输入：**内嵌视频**的计价类别。官方模型页确认视频是支持的输入类型，
   但当前价格表没有公布 `gemini-3.8-flash` 的独立视频输入单价或明确模态拆分，
   因此 `video_input_usd_per_1k` 必须保持未知，绝不能复制文本输入价格。
3. 输出：文本输出 token。官方当前标准付费价为 2026-12-31 前
   `$3.75/1M tokens`，且该价格明确包含 thinking tokens（2027-01-01 起 `$7.50/1M`）。
4. 输出：thinking tokens 按官方输出价格口径计入最坏估算；若账户侧显示独立类别，
   仍需以账户价格卡为准。

理解通道当前已确认文本输入/输出价格和有效期，但视频输入单价仍未知；未知
字段继续阻断许可。Omni 与 Veo 的视频生成价格另属 Provider 预算，不并入理解
通道 `$5` 上限。账户 tier、region、项目模式和有效日期仍需在批准时核验。

### 2.3 最坏用量口径

- 输入侧：请求体在本地构造且大小有界（内嵌视频 ≤8MB、请求 ≤12MB），
  可按实际构造的请求字节推导输入 token 上界；**不用平均每秒速率代替上界**。
- 输出侧：上界必须取自**输出 schema 的字段上限**（如 `target_description`
  8000 字符、各数组 16 项等），不能用 256KB 传输上限冒充计费上界，
  也不能用"通常很短"这类经验值。
  按 `output_schema()` 的现有上限可直接核算：`target_description` 8000、
  `ambiguity` 4、`changes` 16×(256 目标 + 2048 指令 + 属性)、
  `preserve` 16×(256 目标 + 属性)、`unresolved` 16×512，逐项相加约 58K 字符，
  加 JSON 结构开销仍远低于 256KB 传输上限。该值是可辩护的**字符**上界，
  换算为输出 token 时需按账户侧计价口径取保守比例，并把思考 token 余量另计。
- **已知不对称，必须显式取证**：现有解析器要求恰好一个 `model_output` 步骤。
  含 `thought` 步骤的响应会被安全拒绝；`usage` 中的非零 `total_thought_tokens`
  只作为惰性元数据被校验后丢弃，工具用量则必须为零
  （`total_tool_use_tokens != 0`、非空 `tool_use_tokens_by_modality`
  或非空 `grounding_tool_count` 均拒绝）。也就是说，模型可能**已产生并被计费**
  的思考 token，对应的响应会被我们拒绝并丢弃。因此最坏费用估算必须包含一份
  可辩护的思考 token 余量；若无法给出该余量的上界，视为费用证据不足，
  拒绝发放许可。
- 最坏费用与账户硬停止都必须不超过本次费用上限。沿用 W3-5 的 5 USD 上限，
  除非用户另行批准（改上限属于契约变化，需单独批准）。

### 2.4 三类东西必须区分清楚

1. **应用内计数**：一次上传/一次提交的逻辑计数。它约束调用次数，
   **不能约束一次请求的价格**。
2. **`verified` 声明**：外部核验**声明**，不是 Google 账单查询，
   不是认证证据，也不是技术保证；代码无法核实声明真伪。
3. **真实账单**：实际费用只能通过 Google 账单/用量记录对账。响应中的 `usage`
   是证据，不必然是最终账单。

**未知费用一律拒绝发放许可。** 本项目不建设计费系统、不修改账户设置。
TLS/超时/重试策略不改变费用结论：无论请求成功、超时还是被拒，
只要供应商可能已接收并计费，就必须按费用证据处置。

### 2.5 门禁形状（已批准的离线接线）

```text
UnderstandingCostEvidence(price_card_verified, worst_case_cost_usd,
                          account_hard_stop_usd, account_hard_stop_verified,
                          worst_case_verified)
UnderstandingController(preflight).arm(real_request_approved, estimated_cost_usd,
                                       cost_evidence) -> 单次不可序列化许可
UnderstandingController.consume(permit) -> 一次性失效
```

- 默认拒绝；缺少价格卡或最坏估算、数值非有限、最坏 > 上限、估价 < 最坏
  一律拒绝。
- 有账户硬停止时，仍要求硬停止已核验、且最坏费用与硬停止均不超过上限。
- 没有账户硬停止时，只有在用户对**对应通道**明确接受有限计费风险、确认
  没有硬停止、并把同一通道的应用估算上限精确绑定为 `$5.00` 时，才允许
  创建离线许可对象。该对象不是账单保证，不会填充或伪造账户硬停止证据。
- 许可为内存态、单次、不持久化；重复授权与重复消费拒绝。
- **与 W3-5 的差异点（须批准）**：W3-5 在调用任何工厂之前要求
  `W35AttemptJournal` 持久标记 + 许可双闸。理解通道当前已有
  runner 持久化的 `post_boundary=possible`，但没有独立尝试日志。
  是否需要新增一个理解通道专用持久标记，属于**新增持久本地状态**，
  列在第 3 节"需要单独批准"。

## 3. 逐项分类

### 3.1 可按现有契约离线实现（本包之后，另行请求实施批准）

| 项 | 说明 |
| --- | --- |
| 凭据 loader 接口与不透明句柄 | 只读固定环境变量、repr 脱敏、单次读取，全部用合成值测试 |
| 脱敏边界测试 | 断言明文不出现在 repr/str/错误/日志/记录 |
| 费用证据数据类与门禁 | 复用 W3-5 的校验语义，合成声明测试；默认拒绝路径全覆盖 |
| 最坏用量推导的纯函数 | 由请求字节 + 输出 schema 上限计算，不联网、不读 Key |
| 默认不可用态 | 已在契约内；补测试确认未配置时无法构造传输、不发许可 |
| 文档与 STATUS | 本文件即为该项产出 |

以上均**不**改 DTO、存储、默认配置与生产注册，不改 `preserve_source` 与音频范围。

### 3.2 需要用户单独批准

| 项 | 为什么需要批准 |
| --- | --- |
| 生产侧 loader 实际读取固定环境变量 | 首次真实读取凭据 |
| 费用上限是否沿用 5 USD | 契约数值变化（本轮已按批准值离线接线） |
| 结账/对账流程与责任人 | 决定"未知费用"何时解除 |
| 首次真实理解调用的具体一次性授权 | 与 W3-5 一致，不复用旧授权 |

### 3.3 必须由用户在账户侧提供

| 项 | 证据形态 |
| --- | --- |
| 适用价格卡 | 当前模型/区域的官方单价，含视频输入与思考 token 类别 |
| 最坏费用估算 | 依据 2.3 口径手工核算，并与本文档口径一致 |
| 账户侧硬停止 | 有效的美元额度/配额控制、剩余额度、其它消费者、生效延迟与超发范围 |
| 账单对账 | 调用后的 Google 用量/账单记录 |

注意：安全告警与速率配额**不足以**证明美元上限；账户侧硬停止**尚未被证实**
存在或已配置。应用内许可与 `verified` 声明都不是账单保证。

## 4. 失败与恢复

- 未配置凭据 / 费用证据缺失 / 数值越界：在**任何外联之前**拒绝，不发许可。
- 许可已消费、重复授权、尝试日志已存在：拒绝，不自动重试、不切换模型。
- 提交后状态未知：沿用现有语义落为 `submission_unknown`，
  只读对账，不自动重发。
- 进程重启：不恢复许可、不复用旧授权；重新走门禁。

## 4.1 官方资料核验（真实调用前，不等于线上验收）

截至 2026-09-22，仅依据 Google 官方公开资料核定：首个理解候选为
`gemini-3.8-flash`；视频理解使用 Files API 上传/轮询后，将 `ACTIVE` 文件
URI 作为视频输入提交到 `v1beta/interactions`。官方 Interactions 状态包括
`in_progress`、`requires_action`、`completed`、`failed`、`cancelled` 和
`incomplete`；成功文本路径仍必须从原始 `steps` 中严格提取单一
`model_output` 文本项。未知状态、拒绝、截断/不完整、多输出或歧义结构继续
安全拒绝。官方资料没有证明所有 H.264 编码档、静音语义、GenBox 的十秒限制、
账户/地区可用性或本地候选质量。

官方资料给出的上传范围大于本地限制（Files API 20 GB paid/2 GB free、inline
小于 100 MB、短视频建议小于 1 分钟）；GenBox 继续只允许完整静音 H.264 MP4、
不超过 10 秒、8 MiB，不做整段长视频上传、裁剪、转码、混音或
`preserve_source` 变化。官方价格页和思考文档提供适用价格类别与思考 token
计费口径，但账户 tier、region、项目计费模式和有效期必须在调用前重新核验。

Google 的普通预算告警不是硬停止；即使存在项目级 spend cap，官方也提示估算、
传播延迟和在途请求可能产生超额。因此应用内 `verified` 字段和 `$5` 代码上限
不能技术性保证最终账单不超过 `$5`。

官方核验来源（访问日期 2026-09-22）：Google AI for Developers 的
*Gemini 3.8 Flash model page*、*Video understanding*、*Files API*、
*Interactions API reference*、*Gemini API pricing*、*Thinking*，以及
Google Cloud Billing 的 *Budgets* 与 Gemini API spend-cap 说明。来源只用于
协议/价格类别核验，不替代一次真实调用前的账户证据。

## 5. 恢复指引

从本轮保存的本地检查点继续。离线闭环、UA-2 门禁和官方资料核验均已记录；
第 4 项真实理解调用仍需账户侧价格/硬停止证据、精确输入与模型确认以及新的
一次性用户批准。未满足前不得读取真实 Key、启用 Provider 或发送请求。
不重做 UA-1/U1-U3/W3-5/Omni 研究；保留四个 `tmp-debug-media*` 目录；
不推送、不发布；不发送真实请求、不产生费用、不读真实 Key、不启用 Provider、
不扩展音频、不改 `preserve_source`。

## 6. 实施记录（修订 0.3）

用户批准本方案后，已实施第 3.1 节离线件及第 3.2 节第 1-3 项离线接线，
全部使用合成值：

- `video_workbench/ai/credentials.py`
  - `ServerCredentialLoader`：单一来源（固定变量名
    `GENBOX_UA2_UNDERSTANDING_KEY`），每次尝试**只读一次**，第二次读取被拒绝；
    不读模块级缓存、不派生副本；不接受文件来源、替代变量名或默认路径，
    读取上限 4096 字节。
  - `CredentialHandle`：`repr`/`str` 固定脱敏，`__reduce__` 抛错拒绝序列化，
    明文只经 `header_value()` 暴露。
  - `transport_for_handle()`：明文进入传输的唯一入口。
  - 未配置时抛 `CredentialUnavailable`，即"理解能力不可用"。
  - 明确排除带空白的值、含 `/` 或空格的值，以及形如 `AIza****` 的掩码占位符。
- `video_workbench/ai/cost_gate.py`
  - `output_bound_chars()`：从 `understanding.output_schema()` 递归推导字符上界，
    实测 **57,478 字符 + 4096 结构余量 = 61,574**，低于 256KB 传输上限，
    与第 2.3 节的手工核算一致；派生而非硬编码，避免漂移。
  - `UnderstandingPriceCard` / `worst_case_cost_usd()`：输入按"每请求字节 1 token"
    保守放大（真实分词不会超过该上界），输出用 schema 字符上界，
    并以 `thinking_multiple >= 1` 覆盖被拒绝但仍可能计费的思考 token。
  - `UnderstandingCostEvidence.validate()`：价格卡与最坏估算外核验声明缺一即拒；
    有硬停止时要求其已核验且不超过 `$5.00`，无硬停止时只接受通道专属的
    `BoundedBillingRiskApproval`；畸形证据在该路径统一收敛为"未授权"这一有界面。
  - `UnderstandingController`：默认拒绝；重复授权、重复消费、低估、
    上限超 5 USD 全部拒绝；许可为内存态、单次、不可序列化。
  - `UnderstandingAttemptJournal`：仅在显式隔离根和尝试标识同时提供时启用的
    独占持久标记（`O_EXCL` + `fsync`），已存在即拒绝重放；写入失败不发放许可。
    默认控制器不挂载它，不进入默认配置或普通 UI 路径。
- 测试：`tests/test_video_workbench_ai_credential_cost_gate.py`，**40 passed**。
  覆盖缺省不可用、单次读取、脱敏与不可序列化、掩码/非法值拒绝、
  文件来源约束、上界推导与 schema 联动、价格卡非法值、门禁默认拒绝、
  越界/低估拒绝、单次许可语义、检查点独占与未挂载默认。
- 相关回归：凭据/门禁 + 理解流程/REST/传输 + 受控准入 + 隔离共
  **201 passed in 63.17s**，exit **0**。
- 本轮未运行全仓回归；此前冻结全仓证据仍见
  `VIDEO-WORKBENCH-UA2-OFFLINE-EVIDENCE.md`，不因本轮专项通过而重新宣称真实理解
  或线上兼容已验收。

仍未交付：真实凭据读取、真实传输启用、生产 Provider 注册、UA-3、以及任何账单
对账能力。第 4 项首次真实理解调用仍未批准；`verified` 仅是外部声明，不能保证
账单或硬美元上限。

### 6.1 有限计费风险许可离线接线（2026-09-22）

- 新增共享值 `BoundedBillingRiskApproval`，只包含通道、应用估算上限、用户
  明确确认、无账户硬停止确认和修订号；不包含 Key、远端句柄、请求 ID 或原始响应。
- `UnderstandingCostEvidence` 和 `W35CostEvidence` 保留原有硬停止路径；没有
  硬停止时，必须提供通道专属、修订 1、两个确认值为字面 `true`、且上限精确为
  `$5.00` 的有限风险确认。理解与编辑确认不能互换。
- 未核验的数值型 `account_hard_stop_usd` 不能冒充硬停止证据；价格卡缺失、最坏
  估算缺失或超过 `$5.00` 仍然拒绝。
- 本轮仅使用合成对象和隔离测试；没有读取真实 Key、启用 Provider、发送请求或
  产生费用。用户接受的是可略微超过 `$5` 的已知计费风险，不是账单上限，也不是
  第 4 项真实理解调用授权。
- 专项门禁与 W3-5 测试：`136 passed in 10.95s`；受影响理解/传输/隔离/UA-3
  回归：`353 passed in 154.05s`；冻结源码全仓回归：`4224 passed, 1 warning,
  exit 0`，JUnit failures/errors/skipped 均为 0，证据目录为
  `artifacts/bounded-billing-risk-20260922/`。
