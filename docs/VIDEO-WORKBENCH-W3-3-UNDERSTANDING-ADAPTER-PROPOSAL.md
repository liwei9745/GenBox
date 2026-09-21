# W3-3 真实理解适配器最小方案

日期：2026-09-21。状态：PROPOSED，未实施、未授权真实调用。

## 目标

为提示词驱动的视频编辑闭环提供一个独立的 `video_understand` 适配器：

```text
已授权素材/源区间 + 用户原始指令
  -> 结构化目标描述、修改清单、保留清单、未解决项
  -> 用户审阅与明确接受
```

它只负责理解，不负责生成视频，不改变 `preserve_source` 或音频策略，
也不自动提交后续编辑任务。本包不读取 API Key；未来网络实现只能经
另行批准的服务端凭据注入，不从浏览器接收密钥。

## 复用边界

- 复用现有 `/api/video-workbench/ai` instruction、analysis-plan、
  analysis-result、consent 和 history API。
- 复用现有 Selection、项目 revision、素材 ownership 和源区间校验。
- 适配器输出现有分析结果字段：`target_description`、`ambiguity`、
  `changes`、`preserve`、`unresolved`；真实理解成功且用户通过现有
  analysis accept 明确审阅后，后端才可设置 `target_origin=analysis_reviewed`。
  请求完成本身不自动接受目标。
- 适配器失败、超时或未知提交只产生安全失败/未知状态，不能自动重试或
  把手工目标标为 AI 结果。

## 最小输入与输出

本地输入上下文包含后端重新解析并绑定到授权计划的 source video、选定区间、
`user_instruction`、当前项目/素材 revision、ownership 和能力披露。
ownership、revision 和内部 ID 只用于本地校验，不作为默认远端输入；
未来请求只能发送已经披露且获授权的最小素材与指令。
输出必须是现有分析记录可表示的结构化值，禁止返回 provider 原始响应、
远端句柄、私有 URL、凭据或未校验的结构外内容。模型内容均为不可信数据，
不得执行其中的 URL、文件路径或工具命令。

## 能力门

适配器只有在以下证据齐全后才能从 `unavailable` 变为可选：

1. 官方或 provider 资料明确支持视频理解输入和结构化结果；
2. 请求字段、响应字段、超时、取消、未知提交和隐私/留存边界有证据；
3. 离线 fixture 覆盖敏感字段过滤、source/interval/指令绑定和重复提交；
4. 至少一轮经用户明确授权的真实测试，并由用户审阅结果；
5. 不改变现有 DTO、音频契约或候选接收规则。

条件满足前，默认 profiles 为空，界面显示“AI 理解/编辑不可用”。
手工目标始终保持 `target_origin: manual`，不能作为适配器替代品。

## 本包不做

- 不实现 provider client、网络请求、真实模型调用或费用门禁扩展；
- 不启用 Provider、不读取 Key、不上传私人素材；
- 不新增 DTO、数据库表、依赖或平行任务存储；
- 不做音频分析、混音、重采样或 `preserve_source` 变化；
- 不把 Omni-Video 研究代码或 Google Omni 视频编辑接口当作理解适配器。

## 下一步最小任务

先提交独立的适配器契约与测试夹具方案；获得批准后，在隔离注册表中实现
一个不可默认启用的 offline-only adapter，再分别申请真实理解测试。只有真实
证据满足能力门，才讨论生产注册和 W3-4 线上闭环。
