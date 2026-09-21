# W3-3 to W3-4 Entry Audit

日期：2026-09-21。审计源码：`eda96ea`。
工作树：`GenBox-wb1-20260918`。
状态：**G1 已批准；W3-4 U1-U3 离线子阶段已验收；W3-3 仍 PARTIAL**。
当前证据：`VIDEO-WORKBENCH-W3-4-OFFLINE-ACCEPTANCE.md`；
C1/C2 本轮增量见 `VIDEO-WORKBENCH-W3-3-C12-EVIDENCE.md`。

## 1. 本次决定边界

USER-CONFIRMED：认可 `eda96ea` 为 W3-5 离线修复检查点，不是线上
验收，不授权真实请求。用户要求回到提示词驱动主流程，并要求阶段门变化
先提方案。本文件不修改现行 API、持久化、音频或阶段契约。

原始入口审计仅覆盖本地源码、既有验收文档及 API 回归。未重新检索论文或 Google
官网，不把历史研究记录升级为当前价格或线上兼容性证据。

## 2. 阶段门判定

| 前置项 | 证据 | 判定 |
| --- | --- | --- |
| W3-1 意图/预设基础 | `ai/presets.py`、W3-1 验收 | 本地已验收，不重做 |
| W3-2 私有生命周期 | L4/L5 visual-local 验收、现有 lifecycle/candidates | 本地已验收，不重做 |
| A1 私有 API | API proposal 0.2 与 A1 freeze ledger；现有 API/projections | 离线已验收，不等于浏览器验收 |
| W3-3 全部协议/输出资格 | W3-3 proposal 的 Next Gate 仍要求协议、输出资格、审查及冻结回归 | PARTIAL，未关闭 |
| W3-5 受控入口修复 | `eda96ea`；用户认可本地检查点 | 离线修复认可，不提升 W3-3 |
| W3-4 离线子阶段 | G1 已批准；U1-U3 和 `7cabae1` 冻结回归已通过 | 已单独验收；复核为作者自查，非第二审查者审计；不代表 W3-3 在线资格通过 |
| 真实调用 | 费用证据、重新授权及 live checklist | 禁止；无请求 |

旧版记录曾把 W3-3 全部资格写成 W3-4 的严格前置；G1 已明确拆分为
“W3-4 离线界面子阶段”和“W3-3 在线适配器资格”。该旧描述已过时，
不应再用于阻塞已通过的 U1-U3；它也不允许把离线界面证据反推为线上资格。

## 3. 分类剩余事项

### 必要代码/集成项

这些是进入对应交付前必须处理的事项，不是要求重做已通过的内部引擎。

| ID | 缺口及源码依据 | 所属/阻塞范围 | 最小处理 |
| --- | --- | --- | --- |
| C1 | `google_w35.callbacks_for_transport` 的 upload/submit 曾忽略 runner 的 context，采用调用方 `selected_bytes`、`instruction` | W3-3 生产适配器/任意素材真实调用；不是已完成的通用适配器 | **离线边界修复：**服务端 resolver，核对区间、指令 digest、幂等上下文和 SHA-256；无选段封装时拒绝子区间，禁止发送区间外素材。通用选段封装尚未实现，不能称为仅缺外部证据 |
| C2 | 旧候选标识 `gemini-omni-flash-preview` 与官方 Omni 文档的 `gemini-omni-1.1-flash` 不一致 | W3-3 操作资格及未来注册 | **离线对齐完成：**候选常量改为官方文档标识；官方资料确认 Files API 上传/PROCESSING→ACTIVE、Interactions 编辑输入、`video_config.task=edit` 枚举和 inline/URI 输出形态。完整 REST 字段、地域/账户、输出政策、价格和留存仍未知，保持 unavailable，不改注册 |
| C3 | 原审计时 `workbench.js` 缺少 AI 主流程 | W3-4 用户可操作闭环 | **离线已关闭：**U1-U3 已接入现有 API；浏览器及冻结回归通过。真实理解和编辑未交付 |
| C4 | 实际线上 `video_understand` 适配器缺失；只有分析记录/API 和隔离 fixture | 独立理解能力缺口，不属于本轮适配器实现授权 | 默认界面显示“AI 理解不可用”；手填目标保持 `manual`；另立实现/证据任务，不冒充 AI 理解 |

本次静态审计未发现必须先修改已验收 A1 API 才能实现“默认不可用 +
手工意图保存 + 隔离测试闭环”的新阻塞。此结论不是全仓安全审计。

### 外部证据阻塞

| ID | 未完成证据 | 不可替代的边界 |
| --- | --- | --- |
| E1 | 当前具体模型的原始 REST 上传/输入/同步响应/结果下载/DELETE 语义 | SDK 示例与 MockTransport 不能独立证明 wire 兼容性 |
| E2 | 实际输出静音、时长、画布、解码、编辑忠实度及六类效果 | 本地严格拒收规则不等于模型必然输出合格视频；不能以去音轨/重采样补救 |
| E3 | 账号/地区、远端留存/清理、可取消/未知提交处理的具体服务证据 | 本地 cleanup_pending 不能证明远端已清理 |
| E4 | 适用价格卡、完整最坏费用估算、有效账户侧硬停止与新授权 | verified 只是外部声明；应用不能保证 $5 账单。保持阻塞，不做计费系统 |

E1/E2 中协议与资格部分属于 W3-3；真实素材/模型实测及账单确认属于
另行授权的 W3-5。没有实测的项写 NOT RUN，不能因为 UI 阶段划分而消失。

### 可延期增强

批量/多轮自动编辑、自动镜头拆分、AI 候选评分、自动选择结果、多 Provider
默认启用、云会话、自动重试、超过现有 64 MiB 浏览器预览上限的播放方案、
新的参数/音频控制。它们均不进入最小界面，也不成为拖延主流程的新理由。

真实理解不是“已完成但可延期”：它是明确未交付的独立核心缺口。
允许手工目标路径不等于移除未来真实理解验收。

## 4. 最小阶段门修订 G1（已批准）

USER-CONFIRMED / 2026-09-21：用户批准本节，从 `0a532b9` 继续，
生产源码基线 `eda96ea`。连续执行 U1 → U2 → U3，无需逐包重复授权。
仅分离离线界面子阶段；W3-3 PARTIAL、W3-5 及 WB-3 线上验收均未通过。
以下原始提案为已批准的范围，C1/C2 和 E1-E4 继续保留。

仅申请这一项顺序调整：

> 保留 W3-3 PARTIAL 和所有线上资格要求，允许 W3-4 的**离线界面子阶段**
> 在已验收 W3-2/A1 API 上实现并单独验收；其启动不再等待 W3-3 全部
> 线上适配器协议/输出资格。W3-4 完整产品验收和 WB-3 完成仍需要剩余
> 资格及授权实测，不从界面测试反推线上能力。

G1 不改变 DTO、后端状态机或生产注册配置，不批准 Provider、真实理解
适配器、真实上传、模型调用、依赖、音频或发布。它只分离界面可操作性证据
与外部模型证据，避免为开发浏览器主流程而伪造模型资格。

G1 已批准，以下 U1-U3 是历史实施队列，现已离线验收；不再申请 G1，
不重复实施。在线资格仍由 W3-3/W3-5 门控制。

## 5. G1 批准后的最短实现队列

所有路由前缀为 `/api/video-workbench`；只用既有路由与版本化记录。

| 包 | 用户操作 | 复用接口/实现 | 验收边界 |
| --- | --- | --- | --- |
| U1 意图入口 | 选择已有素材/已保存片段与源区间，选六类预设或自由提示词，填写目标/修改/保留清单 | 现有素材、项目、区间 UI；`POST /ai/projects/{project_id}/instructions`、GET instruction/history；七个现有 preset ID | 默认应用也可保存手工意图；目标明确标 manual；有未保存工程变更先确认，不静默覆盖 |
| U2 审阅与确认 | 查看原指令、目标、修改/保留项及未解决问题，查看能力、输入、参数、输出和隐私披露，显式确认 | GET profiles；analysis/edit plans；plan/consent/submission/task routes | 默认 profiles 为空：AI 理解/编辑不可用且不能请求授权/提交；隔离测试才注入 fixture。手填不是 analysis_reviewed |
| U3 私有候选 | 原片/候选对照，明确接受为新工程或放弃，刷新找回任务/结果 | history、candidate metadata/content、accept/discard；现有认证 fetch 和内存 object URL | 接受创建新工程，放弃不伪称物理删除；预览不自动采纳；原工程保持；模拟素材/任务仅在隔离测试 |

预设 ID：`local_add`、`local_remove`、`local_replace`、
`attribute_change`、`global_change`、`complex_edit`、`free_edit`。
参数由 profile 提供，不添加扩散步数、CFG 等假通用参数。

分析结果的来源只由后端 `target_origin` 决定。线上理解缺失时不显示
“AI 已分析”或生成伪摘要；允许明确选择手工目标路径。未来真正理解必须
有独立 analysis profile、授权、输出校验和实测，不能用编辑模型兼任的
假设跳过。

所有确认绑定当前 instruction/selection/plan，修改使旧确认失效。
网络未知时先 GET consent/task/history 对账，禁止自动重发提交、自动
换模型、自动采用旧候选。项目/路由切换中止无效读请求，不能取消后暗中提交。

候选内容采用认证 fetch + 内存 URL，不把 Key 放入 src/URL/存储。
保留 64 MiB 预览限制，超限显示预览不可用，不称媒体损坏。页面退出、
选择变更及放弃释放对象 URL。展示后端 audio_policy，不新增音频开关。

## 6. 原入口审计证据及退出要求（历史）

- 本轮源码审计覆盖 API/projections、默认空注册、预设/provenance、
  workbench 现有请求和播放边界、Omni/W3-5 调用边界。
- 相关 API、isolation、HTTP 主流程及 candidate API 定向回归：
  **34 passed in 40.86s**，命令如下；这是复用接口的局部确认，不是浏览器/
  模型验收。已验收完整媒体/音频/恢复套件不重复执行。
- 本轮没有新增产品代码或浏览器验收。历史浏览器测试只覆盖 WB-1/WB-2
  素材/区间/辅助导出，不覆盖 W3-4。
- G1 批准后每包只跑相关测试；U1-U3 可验收源码冻结后运行全仓回归，
  再保存浏览器/离线 API/真实模型三类独立验收记录。
- 浏览器至少验证默认不可用、手工来源、隔离 fixture 完整链路、刷新/
  断连、stale plan、接受/放弃、预览授权与桌面/窄屏布局。测试不修改默认配置。

每个检查点报告：用户实际可做什么、对应代码及哪类证据、仍不可做什么、
下一包及其阻塞。不以测试计数作为功能完成度。

```text
python -m pytest -q tests/test_video_workbench_ai_api.py tests/test_video_workbench_ai_isolation.py tests/test_video_workbench_ai_p4_http.py tests/test_video_workbench_ai_candidate_api.py -W error::pytest.PytestUnhandledThreadExceptionWarning
34 passed in 40.86s
```

原入口审计 checkpoint 仅包含文档，彼时生产源码为 `eda96ea`。
此段不是当前恢复指令：G1 已批准，U1-U3 已完成离线验收，当前从
`0a055c8` 继续的 C1/C2 状态与恢复操作见 `STATUS.md`。
