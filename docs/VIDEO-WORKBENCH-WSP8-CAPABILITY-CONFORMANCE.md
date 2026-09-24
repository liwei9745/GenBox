# WSP-8 Provider Capability Conformance

日期：2026-09-24
状态：第一阶段离线能力档案与合成协议测试完成。
审查性质：作者自查与本地专项测试，不是独立审计。

## 1. 范围与原则

WSP-8 将工作台从“单一模型接入”收敛为按
`provider/model/capability` 单独预检的能力目录。它复用现有
`understanding_catalog` 和 profile/capability 形状，不新增 DTO、存储、
Provider 注册、依赖、音频能力或 `preserve_source` 语义。

本阶段只使用合成 envelope 和本地状态机：不读取真实 Key、不发送请求、不上传
私人素材、不启用 Provider、不产生费用。所有证据不足的模型仍为 `blocked` 或
`unverified`，合成测试通过不代表线上兼容。

## 2. 能力矩阵

| provider/model | capability | 输入/协议覆盖 | availability |
| --- | --- | --- | --- |
| Qwen `qwen-vl-video-candidate` | understanding candidate | `native_video_file`、`video_url`、`frame_sequence`；结构化输出与文本响应路径 | `blocked` |
| Seedance `seedance-video-generation-candidate` | generation candidate | queued/running/cancelled/succeeded/failed/unknown；视频 URL、有效期、下载失败 | `blocked` |
| MiniMax `minimax-h3-context-ir-candidate` | multimodal prompt/context understanding candidate | prompt context、video URL、帧序列；文本响应路径 | `blocked` |
| MiniMax `minimax-h3-video-generation-candidate` | generation candidate | 异步状态、成功 URL、URL 有效期和下载失败 | `blocked` |

没有登记任何 editing capability。生成能力不推断编辑能力；Context-IR 不推断
视频生成；用户选定模型后只按该模型和显式 capability 预检，不自动回退或切换。

## 3. 统一输入与状态契约

- 视频输入继续限定为完整、静音、H.264 MP4，≤8 MiB、≤10 秒、完整源区间，
  `preserve_source=true`。不转码、不裁剪、不混音、不隐式抽帧。
- Qwen 的 URL/帧序列只是能力档案和合成输入模式；没有实现生产 URL 下载或
  抽帧上传。
- Seedance/H3 生成的成功结果必须同时带 `video_url` 和 `expires_at`。URL 过期、
  下载失败、`unknown` 或 `submission_unknown` 不能被视为成功，也不自动重试。
- 所有合成会话单次提交，绑定请求摘要，显式返回无重试、无回退、无模型切换。
- 成功生成结果只标记 `private_candidate`，不自动接受、不修改原工程、不发布。

## 4. 价格、区域与留存证据

Qwen、Seedance 和 MiniMax-H3 的当前价格类别、账户层级、区域可用性、数据留存、
清理和 URL 有效期仍缺少可用于生产许可的独立证据，因此全部保持 `blocked`。
应用内计数、`verified` 字段或合成状态不能替代真实账单或账户侧硬停止。

## 5. 离线测试收据

命令：

```text
python -m pytest -q tests/test_video_workbench_understanding_catalog.py tests/test_video_workbench_ai_synthetic_protocol.py
```

结果：**24 passed in 1.44s，exit 0**（2026-09-24 本地收据；耗时随主机变化）。

覆盖：provider/model/capability 矩阵、Qwen 视频 URL/帧序列/结构化文本响应、
Seedance/H3 异步状态与 URL 生命周期、MiniMax-H3 能力分离、unknown/expired/
不匹配拒绝，以及零网络、零真实 Key、零 Provider 启用和零费用。

## 6. 未交付与下一步门禁

仍未交付：真实 Qwen/Seedance/MiniMax-H3 协议、价格、区域、留存、清理、账户
停止证据、真实凭据读取、真实请求和真实输出质量。进入任何真实调用前，必须为
一个明确的 `provider/model/capability` 补齐独立证据，并取得新的精确一次性授权。
作者自查不等于独立审计。

已保存本地检查点；恢复时以当前 HEAD 为准。提交未包含 `.loopx/` 或四个
`tmp-debug-media*` 目录。
