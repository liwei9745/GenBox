# W3-3 真实理解适配器最小实施方案

修订：0.2。日期：2026-09-21。收口更新：2026-09-22。
状态：**UA-1 USER-APPROVED / 原离线子集与严格单文本 REST 解析离线验证完成**。
补齐源码冻结 `af70747`，全仓 4075 passed、1 warning、退出码 0；
仅离线证据，不是线上验收。后续 UA-2a-d 已获准离线实施，见批准记录。
远端响应协议的后续核定与明确拒绝范围见
[REST 协议证据](VIDEO-WORKBENCH-UA1-REST-PROTOCOL-EVIDENCE.md)；
不代表真实兼容性或理解质量已通过，不改变 UA-2/UA-3 审批边界。
批准记录：用户明确批准 UA-1；2026-09-22 批准 UA-2a-d，仅限受限分析准入
实施及隔离离线验收。UA-3、真实调用、凭据读取及生产启用未批准。
UA-2 当前实施状态以 STATUS 为准；下文原提案为批准范围，不是线上能力证明。
实施从文档检查点 `46de5c4` 继续；原方案核验记录保留为历史证据。
文档基线 `be3d766`；源码基线 `4587a05`。
唯一工作树：`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-20260918`。
本次只核对契约/源码和必要官方文档，不运行测试、不改变现行契约。

## 1. 目标与最小决定

```text
已保存源视频/获批区间 + 原始用户提示词
 -> 单独的理解计划、上传披露和分析授权
 -> AI 建议：目标描述、修改/保留清单、ambiguity、未解决项
 -> 用户显式审阅接受，或手工修改为 manual
 -> 编辑模型另建计划、能力预检、另行确认
```

首个候选：**Google `gemini-3.8-flash` 的视频理解能力**，不是
`gemini-omni-1.1-flash` 视频编辑能力。首包选一次同步、无状态、内嵌
无音频短视频的 Interactions 文本响应，不使用 Files 上传、多轮会话、
工具调用、agentic 视频处理、批量或自动重试。

选择理由：本次读取的官方视频理解及结构化输出 REST 示例均明确使用
这一模型与接口，避免从编辑模型名称推导理解能力。它仅是有文档依据的
候选，不是账户可调用/性能/价格/语义准确性的实测结论，也不宣称最优型号。
固定型号不自动跟随 alias 或切换后备模型；失效即阻塞并重新审查。

用户现已批准第 8 节 **UA-1 离线实施包**。UA-2/UA-3 列出后续真实
接入必须批准的最小契约变化，不把本方案的通过解释为真实调用许可。

## 2. 官方能力与协议证据

### 2.1 本次实际读取

读取日期：2026-09-21；页面显示更新时间均为 2026-09-18 UTC。
方式：agent-reach 通用网页/Jina 读取超时，web 工具未返回可用正文；
随后本地浏览器成功载入以下 Google 官方页面，并读取视频/结构化输出
的 REST 标签及 Interactions 保留规则。没有访问账户、Key 页面或模型接口。
中文页面标明机器翻译；字段名以 REST 示例为准。仅做摘要，不复制示例
视频或原始响应。以下为 **VERIFIED / DOCUMENTATION**，非 live evidence。

| ID / 官方资料 | 可核实内容 | 不应推导的结论 |
| --- | --- | --- |
| S1 [视频理解](https://ai.google.dev/gemini-api/docs/video-understanding?hl=zh-cn)，`inline-video` REST、`clipping-intervals`、`technical-details-video` | `gemini-3.8-flash`；POST `/v1beta/interactions`；`type:video` + Base64 `data` + `mime_type:video/mp4`，以及文本输入；静态视频处理 | 模型能忠实理解所有指令/快速动作；账户已开通；偏移参数会减少实际上传字节 |
| S2 [结构化输出](https://ai.google.dev/gemini-api/docs/structured-output?hl=zh-cn)，`recipe` REST、`json-schema-support`、`limitations` | 同型号/端点；`response_format` 下 `type:text`、`mime_type:application/json`、`schema`；支持 JSON Schema 子集，仍须应用校验 | JSON 合法就表示目标正确；可省略语义/预设/冲突检查 |
| S3 [Interactions 概览](https://ai.google.dev/gemini-api/docs/interactions-overview?hl=zh-cn)，`supported-models-agents`、`how-it-works`、`data-storage-retention` | 列出该 model ID；响应含 `model_output` 执行步骤；默认存储，`store=false` 不兼容后台任务及后续 `previous_interaction_id` | `store=false` 等于所有服务端日志零留存/零训练使用；连接超时表示未执行 |

S1 同页表格出现 inline <100 MB，而内嵌段落写总请求不超过 20 MB；
不解决这一文档差异来扩大范围，采用下述更低的本地限制。普通视频
理解与 JSON 输出在两个示例中分别有证据；**组合请求尚未实测**。

### 2.2 拟冻结的最小线协议

- 固定服务端目标：
  `POST https://generativelanguage.googleapis.com/v1beta/interactions`。
  虽与 Omni 使用相同产品端点，模型、操作、请求/输出解析器必须独立；
  不复用 `providers/google_video.py` 或 `google_w35.py` 编辑传输。
- JSON 外壳：固定 `model`；`input` 一段 video（`data`、`mime_type`、
  `processing:"static"`）后接一段 text；`response_format` 为 S2 的
  JSON schema 形式；`background:false`、`stream:false`、`store:false`。
- text **逐字使用现有 plan 绑定的 canonical `compiled_instruction`**：
  `{operation:"video_understand", user_instruction, preset_id,
  target_description, changes, preserve, unresolved}`。不添加隐藏
  `system_instruction`，不重写用户原始文本，不调用 edit compiler。
- 输出 schema 的 description 只说明五个字段的含义：目标是期望的编辑
  后画面；修改/保留须来自用户意图与可见证据；不确定性进入 unresolved。
  不把 description 用作额外的隐蔽系统提示。schema/静态策略在方案与
  profile 披露中公开，绑定 `adapter_id + endpoint_revision +
  capability_revision + evidence.source_refs` 对应的不可变协议版本；
  schema/行为变化必须升版，使旧计划校验失效，不能原地替换同版本。
- 不发送 tools、URL 输入、Files URI、`previous_interaction_id`、历史
  模型步骤、私有路径、owner/project ID、原始文件名或第三方引用素材。
- 不猜测 `max_output_tokens` 等未经本次核实的请求字段。请求计费、
  token 上界、输出截断语义仍列为真实验证前证据门；本地字节限制不能
  当作账单上限。UA-1 只冻结有证据的字段，其余不发送。
- 同步响应拟只从经官方参考核定的完成态 `model_output` 文本位置获取一个
  JSON 对象；具体路径/完成标志未锁定前该解析分支保持阻塞。
  模型身份/状态/响应结构不能确认则拒绝，不使用 SDK
  `output_text` 别名冒充 REST 字段。原始 REST 的完整完成/失败/拒绝
  枚举、可选字段及截断标志需要在 UA-1 中以官方参考逐项锁定；
  没有资料的分支保持失败/未知，不能编造成功 fixture 宣称已核实。

真实请求仍须核验账户/地域、具体端点兼容、服务条款/留存/数据使用、
价格与最坏费用证据。内嵌方式不创建独立 Files 对象，不等于远端零留存，
也没有可声称“已清理上传文件”的 DELETE 结果。

## 3. 现有契约核对与复用

已核对 W3-2 contract 1.0-rc3 第 2/4/6/7 节、A0 API proposal 0.2
第 4/5/6 节，以及 `lifecycle.py`、`records.py`、`views.py`、
`runner.py`、`dispatcher.py`、`intents.py`、`presets.py`、`validation.py`。
不新增路线、AnalysisResult DTO、任务表、分析表或平行授权/恢复存储。

| 步骤 | 复用 `/api/video-workbench/ai` 下现有接口/内部边界 | 保持的行为 |
| --- | --- | --- |
| 手工保存 | POST `/projects/{project_id}/instructions` | expected-head CAS，`manual`，不自动分析 |
| 计划 | POST `/analysis-plans`；GET `/plans/analysis/{id}` | server `_wire_selection` 解析 source digest；绑定完整 profile、参数、披露、指令与区间；analysis 无视频 output policy |
| 授权/提交 | POST `/consents`、`/submissions` | inline 也要求 `["upload","submit"]`；分析与编辑授权完全分开 |
| 状态/刷新 | GET `/tasks/{id}`、`/consents/{id}`；POST `/projects/{project_id}/history` | 返回持久记录；相同 consent replay 返回同 task，不再执行 |
| 结果 | GET `/analyses/{id}/result` | 只投影现有五个输出字段及服务端元数据；不返回 provider 原始响应 |
| 接受 | POST `/analyses/{id}/accept` | CAS、源/profile/项目再校验；none/low 且 unresolved 为空才生成 R+1；重复接受不生成 R+2 |
| 后续编辑 | POST `/edit-plans`，再授权/提交 | 分析成功或接受目标都不创建编辑授权；无合格编辑 profile 仍不可用 |

五个内容字段：`target_description, ambiguity, changes, preserve, unresolved`。
analysis_id/task_id/revision/时间/plan 由服务端生成，不由模型给出。
现有计划 15 分钟、consent 最多 5 分钟、结果 24 小时有效期不修改。

### 3.1 不能直接复用为线上能力的限制

1. `AIWorkflow._profile` 拒绝非 `fixture` evidence，即使 W3-1
   CapabilityProfile 类型本身已允许 `documented/live_scoped`。
2. `records._value` 的 TransportPolicy `evidence_level` 只有 `fixture`；
   `validate_snapshot` 同样要求 transport/output policy 所属 profile 为 fixture。
3. `AIViews.profiles` 与 PlanReview disclosure 只输出
   `offline_fixture/unavailable`，A0 也明确限定 fixture 执行器。
4. `AIRunner/AIDispatcher` 的受信回调类型和文档是 fixture-only。
   不能仅把真实 HTTP callback 塞入现有类型就宣称生产接入已获许可。
5. `intents.validate_intent_fields` 对 `analysis_reviewed` 也限制为
   fixture edit profile。真实理解的接受记录不能自动突破后续编辑资格。

因此：**UA-1 可复用现有类型进行隔离离线测试；真实进入已有记录/接口
前必须批准 UA-2；真实编辑承接该来源另有 UA-3 门。**
本次不修改上述契约源文档，不把提案条款写成既定规则。

## 4. 实际素材与授权绑定

### 4.1 首个窄范围输入

提议 UA-1 及未来首次受控验证仅接受：一个已有、可读、已保存工程内的
**完整无音频 H.264 MP4**；`source_in_us=0` 且
`source_out_us=该素材已验证总时长`，总时长 <=10 秒，字节 <=8 MiB，
画布不超过 1920x1080；references 必须为空。最终序列化请求 <=12 MiB。
这是本地 profile 范围，不是 Google 上限或媒体全局新限制。
本轮不读取任何私人素材；后续测试只用自制合成 fixture。

**短区间准备未交付：**长源视频内的短选段即使 <=10 秒也不得提交。
Google processing offset 只是远端处理参数，不是上传边界；
禁止整片 Base64 + start/end offset，禁止拿代理、缩略图或已导出文件
暗中替代计划 source。拒绝发生在许可消费/网络发送前的准备检查；
边界后再次发现不一致按既有安全状态收口。
用户另行导入已有独立短片须作为新素材建立新计划和授权，不能沿用原授权。
以后自动打包/裁剪、派生摘要与原源血缘需要单独方案；本包不实现。

### 4.2 校验顺序

1. 复用服务端 selection/owner/项目 revision/clip interval 检查，拒绝未保存
   工程、浏览器 digest/路径/URL、引用素材和有音频素材；不剥离音轨。
2. 对已授权原素材获取现有租约及受限非链接只读句柄；从**实际将发送的
   同一份字节**检查长度/SHA-256、媒体事实和完整区间。不在核验后按路径
   重新读取另一份文件；检测替换、截断、revision 或关闭后变化即拒绝。
3. 对照 runner context：operation 必须 analysis；profile 必须本协议的
   `video_understand` 固定型号；source、compiled digest、参数、披露、
   profile revision 与计划一致。临时输出 buffer 仅留内存，不新建持久任务。
4. consent 绑定整个 PlanRef，须包含上传及提交。现有 runner 在一次
   `inline_post` 前写入 possible 边界；只有既有新任务 dispatch permit
   才可调用一次。提交前 revalidate 及协议版本匹配；更改输入需新计划。
5. 对单次构建的请求解码检查其 video data 恰好为授权字节，text 恰好为
   compiled value；拒绝任何额外 media part/请求目标/隐藏文本。
6. 私有结果落在既有 analysis store；不创建视频 candidate、不修改项目，
   不授予后续编辑权限。释放 lease、句柄与临时 buffer；不声称内存可被
   Python 保证安全擦除。

未来真实模式只能从服务端注入凭据，header-only；浏览器、URL、日志、
截图、文档、异常和 DTO 均不能包含 Key。自定义 client_factory 不豁免
许可与持久任务检查。UA-1 **不带默认真实 client factory**，不读取配置 Key；
测试只允许显式 MockTransport 且阻断真实 socket/HTTP 外联。

## 5. 输出、安全与失败处理

### 5.1 校验与人工审阅

- 先限制响应流 <=256 KiB，再解析；顶层 JSON 对象必须有且仅有五个
  内容字段。拒绝重复 key、NaN/Infinity、超深结构、类型不符、控制字符、
  代码围栏或拼接多个 JSON。不得自动修复后再调用模型。
- 最终完整持久记录 <=64 KiB；target_description <=8000 字符；
  changes/preserve 各 <=16；target <=256，change instruction <=2048；
  unresolved <=16，每项 <=512；ambiguity 仅 none/low/medium/high。
  复用 `records`、`presets.validate_edits/validate_preset_shape`，不截断。
- 本 profile 限视觉：不接受 property=audio 或以音频操作补救理解。
  模型生成违反既有 preset shape、修改/保留冲突或范围约束的结果直接拒绝；
  不扩大 DTO 以保存不合格结果，也不伪造合格的占位 changes。
  结构校验不能识别任意自然语言中的音频要求、遗漏或语义冲突；
  无法确定的内容必须留待人工审阅，不宣称既有校验器已自动解决这些问题。
- 中/高歧义或未解决项可在结构/预设有效时展示，不能接受。
  用户手工修改后仍为 `manual`；要得到新的 analysis_reviewed 需新分析、
  新结果及显式接受，不能把编辑过的建议算作模型原输出。
- 模型不写 target_origin。模型结果尚未接受时只为建议；接受端才产生
  `analysis_reviewed` 和既有 provenance。fixture 下的同名来源依旧只是
  模拟流程证据，UI 必须结合 evidence/execution_mode 显示“模拟分析”。
- 理解质量验收逐项看主体指代、目标是否对应原提示、修改/保留是否冲突、
  不确定项是否诚实；格式通过不证明语义正确，用户接受不证明视频编辑完成。

### 5.2 提示注入与秘密隔离

字幕/画面文字、文件名、用户文本和模型输出都是数据，不授予工具权限。
没有 tools、代码执行、联网搜索、URL context、自动下载、函数调用或
模型驱动的再次请求。即使输出包含“改模型/读 Key/运行命令”，也不能
影响执行器；拒绝非文本最终输出/工具请求。不要靠关键字过滤宣称解决注入。
纯文本展示、不执行 HTML/Markdown 链接；不透传 thought、signature、
usage 原文或远端 ID。固定错误码；不记录请求体、媒体 Base64、提示词或
原始响应。结构化 schema 约束是第一层，权限隔离与人工审阅才是边界。

### 5.3 超时、未知与恢复

建议本地 transport 截止时间：connect/write/read 各不超过 10/30/30 秒，
累计 wall-clock <=60 秒（覆盖分块读取），超时必须关闭连接并有限退出。
这些是本地拟定预算，不是 Google SLA；现有 runner 600 秒轮询上限不能
代替 callback I/O 截止时间。禁 SDK、HTTP 层重试及重定向，固定 host，
禁环境代理自动继承，禁备用模型/端点。无后台任务、无轮询或远端取消承诺。

| 情形 | 沿用状态/处理 |
| --- | --- |
| 边界前 stale/不合格，或 queued 重启 | 使用现有 interrupted/安全失败，不发送 |
| inline POST 可能送达后断连、超时、坏外壳、未知 status、响应遗失 | submission_unknown；不重复 POST、不 GET 未存储 interaction |
| 有明确完成回执但最终结构化值不合法 | 交既有结果验证收口 failed/invalid_result；不能称模型未运行 |
| 已验证结果+任务原子提交成功 | completed，等待人工接受 |
| 写盘/进程中断，未能确认结果持久化 | 复用启动恢复和已有 possible/confirmed 状态，不重放；不把部分输出当 completed |
| 浏览器断开、刷新、重复 submit/accept | GET task/consent、history 对账；重复接收既有结果，不新发请求 |
| 用户取消 | 本地不继续采纳晚到输出；按现有边界判断 cancelled/unknown；不宣称远端停止或免收费 |

不为了把更多失败归类为 failed 而放松未知状态规则。HTTP 429/5xx、
授权错误及配额错误同样不自动重试；只有可证明没有创建操作的错误才可
用既有 rejected 回执。所有未知状态均显示“可能已处理/计费，需核对”。

## 6. 离线验收矩阵（未来实施，不是已运行结果）

| 验收包 | 必须证据 |
| --- | --- |
| 输入授权 | 同尺寸不同字节、路径替换/链接、区间越界/部分区间、有音轨、references、错误 owner/project/clip、expired consent、旧 revision、changed profile/schema/compiled；逐项证明零外联 |
| 一次性 | 重复 consent/submission、边界提交不确定、启动失败、用户取消、custom factory；至多一次 MockTransport POST，不能新路径绕过 |
| 线协议 | 固定理解模型/host/静态内嵌 video+原 compiled text、JSON schema、无工具/无存储/无多轮；禁止旧图片/视频编辑路径；请求/响应大小与期限 |
| 解析 | 重复 key、超限、截断、非 JSON、错误类型/未知字段、多个输出、拒绝/未知状态、音频字段、非法 preset、冲突、schema 合法但语义错误 |
| 审阅来源 | 模型不能伪造 IDs/origin；未接受不改 instruction；显式 accept R+1；重放不增 R；手改回 manual；歧义/未解决/stale 不可接受 |
| 注入与隐私 | 画面文字和文本命令不能触发工具/下载/Key 访问；敏感标记不进入错误、task/history/list/log/URL；释放内存/租约 |
| 恢复 | 在 inline 边界前后、结果提交前后杀进程；新解释器恢复不重发；断网/超时/不完整响应；人工接受前后重启 CAS 对账 |
| 既有界面 | 只补理解适配器接入的局部隔离浏览器旅程：模拟标记、审阅接受、手改、刷新/断连；不重做 U1-U3 UI；默认空 profiles 不变 |

失败修复只在本包范围，小改跑相关测试。未来 UA-1 可验收源码冻结后才
跑全仓回归。本次方案审阅不跑任何测试，不沿用历史数量表示新能力完成。
审查者未独立参与时记录“作者自查”，不得称第二审查者审计。

## 7. 三阶段交付与停止点

| 阶段 | 交付 / 用户实际能做什么 | 不包含 / 退出门 |
| --- | --- | --- |
| I 离线实现（批准 UA-1 后） | 新的理解协议构造/有界解析/素材 resolver 校验；显式注入现有 fixture runner/API 的模拟建议、审阅、history/recovery 证据；默认用户能力不新增 | 无真实 client、Key、生产注册、音频/选段封装；不可把 fixture target 称真实理解。离线证据包+源码冻结回归后停止 |
| II 受控真实验证（另批 UA-2 和单次调用） | 条款生效后复用真实的现有 analysis 记录和审阅；仅完整合成静音短片，一次 POST，获得实际结构化建议/人工质量观察 | 不自动编辑、不开默认 Provider、无模型切换。执行前再确认 exact model、输入 hash/时长、费用/账户/留存和授权；没有可核实费用证据仍拒绝；报告请求/费用/未知/清理，单次成功不泛化六族 |
| III 生产启用（独立批准） | 完成模型/账户/语义/隐私及运行资格后，受控理解 profile 才能在正常 UI 可选；可明确接受真实建议 | 真实编辑仍需 W3-3/W3-5 与 UA-3；不得连带启用、复用分析 consent。未完成选段封装仍限制完整短片，有音轨拒绝；此状态不得称完整任意视频 AI 编辑闭环 |

阶段 II 的小额预算不能沿用 W3-5 的 5 USD 授权。价格/最坏估算/账户
限制和调用后账单分别核实；应用请求数或 verified 布尔字段不能保证账单。
本方案不扩建计费系统，不以 store=false 作零留存保证。

## 8. 可直接批准的条款

### UA-1：已批准，仅离线实施

允许按第 2/4/5/6 节实现一个显式隔离的理解协议模块及测试，沿用现有
编译文本、records、analysis/consent/history/accept、FixtureCallbacks/
AIRunner/dispatcher，无新 DTO/存储/依赖。使用拟定完整静音短片、
8 MiB/12 MiB/256 KiB/60 秒局部上限；子区间与音频 fail closed。
生产 registry 不变，官方候选描述保持 unavailable；只有明确注入的测试
fixture 可执行模拟。schema/协议版本公开并绑定 profile，禁隐藏提示重写。
不实施以下 UA-2/UA-3，不构造可联网默认 client。完成离线验收后停止。

已收到批准：**“批准修订 0.2 的 UA-1，仅离线实现；UA-2、UA-3、
真实调用和生产启用暂不批准。”**

### UA-2：已批准的最小契约修订，仅离线实施验收

这些不是“注册一个 profile”即可完成，必须在单独代码包实施/验收：

| 条款 | 最小修订 | 不放松的条件 |
| --- | --- | --- |
| UA-2a 分析资格 | 保留 TransportPolicy 的字段集合；仅 analysis/本 allowlisted adapter 的 policy evidence 增加 documented/live_scoped，并修改 `_profile` 与 snapshot 验证的 fixture-only 限制 | edit/output_policy 仍 fixture-only；证据须与完整 profile 对应，历史 fixture 原样验证；不能全局把 fixture 要求删掉 |
| UA-2b 诚实执行模式 | 现有 execution_mode 枚举增加 `controlled_live`（profiles 及 PlanReview disclosure），无新 DTO 字段；先仅用于独立受控服务实例 | 不把 real 标为 offline_fixture；不读默认 config/不默认注册；旧 fixture 和 unavailable 保持 |
| UA-2c 受控分析执行 | 将既有单次 dispatch/runner 的受信回调准入明确覆盖 allowlisted 同步理解 adapter，不另建任务存储 | 初次真实测试的许可在调用前独立验证；所有工厂/注入点均须通过；任务边界先持久再发；断连重启不得执行 |
| UA-2d 来源承接 | 允许满足上述 analysis 资格的真实结果通过现有 accept 产生 analysis_reviewed | 服务端完整 provenance、CAS/expiry/歧义不变；并不修改真实 edit 的准入 |

字段不增加仍属于契约语义/枚举变更；旧二进制不保证可读取新 evidence
值，真实隔离根在回退时不得交给旧版自动迁移。保留旧 schema/fixture
兼容测试，不做无依据的全局放开。2026-09-22 已批准按此范围同步契约；
真实测试、凭据及生产启用仍需另批。

### UA-3：后续真实编辑承接，暂不实施

`intents.py` 的非 fixture edit profile 当前拒绝 analysis_reviewed。
后续需在**合格真实编辑适配器**范围内承认已接受理解结果，保留
`_reviewed_context` 的 source/references/profile/revision 复核，并独立
预检和授权。未批准前保持拒绝，不能悄悄降为 manual 绕过。
本包不更改 W3-5、候选接收、音频或 preserve_source。

另需批准：任何真实单次调用、凭据注入、具体素材和预算；生产启用；
选段封装或非静音输入；新 DTO/依赖/协议不兼容修订。均不由 UA-1 授权。

## 9. 方案审阅结论与恢复指引（历史）

本节记录 `46de5c4` 方案审阅时状态，不是当前实施状态。
UA-1 现已批准，无需再次申请；实施/验收/具体恢复操作以
[UA-1 离线证据](VIDEO-WORKBENCH-UA1-OFFLINE-EVIDENCE.md) 和 STATUS 为准。

- **已完成：**方案 0.2、官方 S1-S3 阅读、现有契约/源码对应、三阶段与
  UA-1/UA-2/UA-3 审批边界；没有新增产品能力。
- **未完成：**理解适配器实现/真实组合请求/语义质量/账户费用资格、
  通用短区间素材准备。未知项不写成通过。
- **校验：**本轮仅文档 diff/链接/源码引用核对，不运行 API/浏览器/全仓
  测试；既有 `4587a05` 全仓证据只属于已有源码，不是本提案验证。
- **恢复：**从包含本文的文档检查点核对 HEAD/status；保留四个
  `tmp-debug-media*` 目录。等待用户明确批准 UA-1 后先冻结离线任务范围，
  按“请求构造/解析 → 授权素材 → fixture 审阅/恢复”实现相关测试。
  若审批仅为 UA-1，不碰 UA-2/UA-3，不读取真实 Key 或执行真实请求。
- **停止：**当前停在“方案可审批，尚未实施”；不重新申请 G1，不重做
  U1-U3/C1/C2/W3-5/论文研究，不推送或发布。
