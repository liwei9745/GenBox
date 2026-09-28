# WSP-11 真实理解调用前最终预检与证据收口

日期：2026-09-28  
状态：离线最终预检与证据收口完成；真实理解调用仍未被批准，门禁保持关闭。  
审查性质：作者自查与本地离线专项测试，不是独立审计，也不是真实调用授权。

## 1. 范围与非目标

WSP-11 是在 WSP-7 至 WSP-10 能力目录、选择预检和结果路由之上，
针对**首个理解候选**做一次最终离线预检并收口证据。本包不读取真实
Key、不启用 Provider、不发送真实请求、不上传私人素材、不产生费用、
不自动重试、不切换模型、不做视频编辑、不修改 `preserve_source`、不推送
或发布。

没有新增 DTO、存储、依赖、音频能力或真实传输接线。所有目录候选仍为
`blocked`；本包没有把任何 Provider 注册为默认可用，也没有改变默认
profile 注册表。`tmp-debug-media*` 目录保持不变。

本包产出的一份**等待用户批准的真实调用清单**见第 7 节；在用户明确批准
之前不得执行任何真实调用。

## 2. 首个理解模型、接口、输入视频与响应路径

事实来源：仓库内已记录的离线证据槽位与目录修订（`catalog_revision=3`）。
本包未重新抓取官方文档，因此下列外部事实标记为 `UNVERIFIED`（沿用既有
记录，未在本包内对官方文档重新确认）：

- `VERIFIED (local code)`：首个理解候选为 `google/gemini-3.8-flash`，
  能力 `understanding`，操作 `video_understand`。
- `VERIFIED (local code)`：端点固定为
  `POST https://generativelanguage.googleapis.com/v1beta/interactions`。
- `VERIFIED (local code)`：当前首个理解路径为**内联静态视频**：
  `input[0]` 为 `{"type":"video","mime_type":"video/mp4","processing":"static"}`
  的 base64 数据，`input[1]` 为编译后的文本指令；`background/stream/store`
  均为 `false`。
- `VERIFIED (local code)`：响应固定要求
  `response_format={"type":"text","mime_type":"application/json","schema":...}`；
  解析路径为 `steps[].model_output.content[].text`，且必须恰好一个
  `model_output` step、恰好一个 `text` content。
- `UNVERIFIED (recorded)`：目录记录 `file_readiness` 要求文件模式在提交前
  观察到 `ACTIVE`，`PROCESSING` 不得提交。当前首个理解路径不在本包内启用
  文件上传模式。
- `VERIFIED (local code)`：Omni 与 Veo 保持独立的视频生成/编辑 Provider
  边界，不是理解接口。

产品输入边界保持完整、静音、H.264 MP4，最长 10 秒、最大 8 MiB、完整
源区间、`preserve_source=true`，不做转码、裁剪、混音或隐式抽帧。

## 3. 完成、拒绝、失败、截断、未知与超时处理

`VERIFIED (local code)`：只有下列组合才被视为成功：

- HTTP 状态恰好为 `200`；
- `status == "completed"` 且 `model` 恰为 `gemini-3.8-flash`；
- 恰好一个 `model_output` step 且恰好一个 `text` content；
- 该文本通过现有建议解析（`parse_suggestion`）。

其他情况全部 fail-closed：

| 观察 | 处理 | 结果 |
| --- | --- | --- |
| 非 200（0/201/204/400/401/403/429/500/非整数） | 解析层拒绝 | 不是成功 |
| `failed`/`truncated`/`unknown`/`in_progress`/`cancelled`/`incomplete`/`refused`/`requires_action` | 解析层拒绝 | 不是成功 |
| `model` 不匹配 | 解析层拒绝 | 不是成功 |
| 多个 step/content、`errors` 非空、非空 `annotations` | 解析层拒绝 | 不是成功 |
| 网络/连接/读取错误、超时、响应超限 | `UnderstandingUnknownError` | 进入未知/待对账，不重试 |
| 第二次提交同一传输 | 本地拒绝 | 不是成功 |

超时与重试边界（`VERIFIED (local code)`）：

- 离线一次性窗口 `MAX_SECONDS = 60`；超出窗口的迟到同步返回被视为未知。
- 传输使用 `timeout=60s`（连接 `15s`）、`follow_redirects=False`、
  `trust_env=False`；单次 `submit`，无重试、无轮询、无模型切换。
- 结果路由层（WSP-10）把 `unknown`、`expired`、`submission_unknown`、
  `failed`、`truncated`、`interrupted` 一律返回非成功；携带旧
  `decision_id` 的调用返回 `stale_decision`。

## 4. 价格类别、应用内 5 USD 上限与账户侧证据

`UNVERIFIED (recorded)`：现有官方价格记录如下（有效期记录至 2026-12-31）：

| 字段 | 当前结论 | 门禁含义 |
| --- | --- | --- |
| Gemini 文本输入 | `$0.75 / 1M tokens` | 仅文本价格证据 |
| Gemini 文本输出 | `$3.75 / 1M tokens`（含 thinking） | 仍需按实际账户/模型核验 |
| Gemini 视频输入 | **未知**（`initial status = blocked_unknown_video_input_price`） | 不得把文本价格复制到视频输入价格 |

应用内上限（`VERIFIED (local code)`）：

- 理解通道使用独立的 `COST_CAP_USD = 5.00`，不与 W3-5 或视频生成预算合并、
  累加或互相替代。
- 价格卡必须为视频输入声明一个正数；`input_video_usd_per_1m=None` 无法
  构造有效价格卡，即把未知价格变成已知价格在代码层被拒绝。
- `price_card_verified`、`worst_case_verified`、`account_hard_stop_verified`
  是外部证据声明槽位，不是账单查询。应用内计数、内存许可、`verified=true`
  或用户风险确认都不能保证最终发票不超过 `$5`。
- 缺少账户侧硬停止或等价独立证据时，有限计费风险确认只能记录风险，不能
  把未知价格变成已知价格；`BoundedBillingRiskApproval` 按通道绑定
  （`understanding` 的确认不能用于 `editing`）。

## 5. 测试素材、SHA-256 与请求参数

`VERIFIED (local code)`：合成测试素材
`tests/fixtures/video_workbench/cfr-h264.mp4`：

- 字节数 `198310`，SHA-256
  `511D06B5A15B2D3609AAF35BB14CB9FF68B528C50F07143F7AC68BB7E935593F`；
- 时长 `2.000000s`（≤10s），尺寸 `640x360`，容器/编码 `mp4/h264`，仅含
  视频流（静音）；
- 该素材为 `synthetic_only`、非私人素材，且 `paid_provider_call=false`。

`VERIFIED (local code)`：请求绑定与参数：

- 分析计划的 `binding.source.digest == "sha256:" + asset.content_sha256`，
  且 `source_in_us=0`、`source_out_us=duration_us`（完整源区间）。
- 请求中的视频 base64 解码后与上述素材逐字节一致，其 SHA-256 与清单一致；
  请求字节数不超过 `MAX_SOURCE`。
- 请求固定参数：`model=gemini-3.8-flash`、`background=false`、`stream=false`、
  `store=false`、`response_format.type=text`、
  `response_format.mime_type=application/json`、
  `response_format.schema=output_schema()`。

## 6. 证据矩阵

| 项目 | 代码已保证 | 需要官方资料证明 | 必须由账户侧提供 | 真实调用前是否满足 |
| --- | --- | --- | --- | --- |
| 凭据来源 | 固定 `GENBOX_UA2_UNDERSTANDING_KEY`，单次读取、缺失即不可用、repr 脱敏 | 不需要新增来源 | 服务端在受控环境注入变量 | 未读取，待授权 |
| 一次性窗口 | 单次提交、无重试、`MAX_SECONDS=60` | 超时语义 | 可写且隔离的运行根 | 离线满足 |
| 输入边界 | 完整静音 H.264 MP4、≤10s、≤8MiB、完整源区间 | 视频 MIME/时长/大小与区域限制 | 项目/区域/计费模式与可用性 | 部分满足 |
| 模型/端点 | 固定模型/端点、不切换、不回退 | Gemini 3.8 最新接口与视频协议 | 账户可见模型与 API 开通状态 | **待重新核验** |
| 视频价格 | 未知价格 fail-closed，不复制文本价格 | 明确 video-input 价格类别 | 与项目/层级匹配的当前价格证据 | **不满足** |
| 硬停止 | 不伪造账单保证 | 账户控制语义 | 项目/账户侧 spend cap 或等价硬停止 | **不满足** |
| 结果处理 | 私有理解建议区（复用 `analysis`）、原工程不变、未知只对账 | 响应字段/错误语义 | 无额外账户材料 | 离线满足 |

## 7. 等待用户批准的真实调用清单（尚未批准）

未来若要执行一次真实理解调用，用户必须明确批准并逐项提供以下精确信息。
任何一项缺失、过期、互相矛盾或仍为未知，都停止在本地预检阶段：

1. **模型与端点**：精确 `provider/model_id`（当前候选
   `google/gemini-3.8-flash`）与端点，及输入模式（本包当前为内联静态视频，
   文件模式只能二选一）。
2. **素材身份**：素材 SHA-256、时长、格式、大小和是否静音（当前合成素材
   哈希见第 5 节）。
3. **请求参数**：只允许一次提交，且确认 `background=false`、`stream=false`、
   `store=false` 等参数取值。
4. **凭据**：是否允许服务端读取一次 `GENBOX_UA2_UNDERSTANDING_KEY`。
5. **费用证据**：覆盖所选模型视频输入的明确价格类别、应用估算、最坏估算，
   以及账户侧不超过 `$5` 的 spend cap 或等价硬停止证据的来源与时间。
6. **区域与账户**：当前项目、区域、计费层级和 API 启用状态。
7. **结果范围**：结果仅进入私有理解建议记录，不得自动接受建议、授权编辑、
   启动 UA-3、发布或推送。
8. **回滚/清理**：允许的清理动作与停止条件。

在获得上述批准前，GenBox 不读取真实 Key、不启用 Provider、不联网、不产生
费用。

## 8. 离线测试收据

WSP-11 专项：

```text
C:\Python314\python.exe -m pytest -q tests/test_video_workbench_wsp11_live_preflight.py
```

结果：**35 passed in 3.32s，exit 0**。

受影响回归：

```text
C:\Python314\python.exe -m pytest -q \
  tests/test_video_workbench_ai_credential_cost_gate.py \
  tests/test_video_workbench_understanding_catalog.py \
  tests/test_video_workbench_ai_understanding_transport.py \
  tests/test_video_workbench_ai_understanding_rest.py \
  tests/test_video_workbench_ai_synthetic_protocol.py \
  tests/test_video_workbench_wsp10_result_routing.py \
  tests/test_video_workbench_wsp9_capability_selection.py
```

结果：**183 passed in 17.17s，exit 0**。

此外 `compileall`、`node --check static/js/workbench.js` 和
`git diff --check` 通过；未运行全仓回归。结果由作者收集，不是独立审计。

## 9. 未交付与恢复门禁

真实凭据读取、真实传输、真实账单核验、生产 Provider 启用、真实视频理解/
生成质量和任何视频编辑调用均未交付。目录结果路由不是真实调用授权，合成
测试通过不等于线上兼容。

CHECKPOINT: `985092d`（`feat: add WSP-11 live preflight evidence`；仅 WSP-11
测试、文档与状态更新；未包含 `.loopx/` 或 `tmp-debug-media*` 目录）。

恢复时先复核本文档、`docs/STATUS.md` 和
`docs/VIDEO-WORKBENCH-WSP11-RECOVERY.md`，再运行第 8 节专项测试；不要读取
真实 Key、启用 Provider、联网或把离线通过写成线上成功。
