# WSP-7 国产视频模型能力目录与合成协议适配

日期：2026-09-24  
状态：离线实现完成；所有真实 Provider、Key、请求和费用门禁保持关闭。  
审查性质：作者自查与本地专项测试，不是独立审计。

## 1. 本包边界

WSP-7 为模型无关能力目录的第一段国产候选适配。它复用现有
`provider profile/capability` 形状，不新增 DTO、存储、默认 Provider、生产
注册、依赖、音频能力或 `preserve_source` 语义。合成协议适配器只接受本地
合成数据，不读环境变量、不访问网络、不上传媒体、不轮询远端、不自动重试，
也不在失败时切换模型。

四个 `tmp-debug-media*` 目录保持不变。

## 2. 能力目录收口

| 候选 | 当前输入模式 | 合成协议覆盖 | 生产 availability | 原因 |
| --- | --- | --- | --- | --- |
| Qwen | `native_video_file`、`frame_sequence` | 本地 envelope、固定摘要、完成/失败/截断/未知 | `blocked` | 官方文件限制、价格、留存与区域证据未形成可调用闭环 |
| Doubao | `file_id`、`video_url` | 本地 envelope，提交前要求 `ACTIVE` | `blocked` | file/url、ACTIVE、响应文本、价格、留存与区域证据仍需独立核验 |
| Gemini | 原有 native/file 记录 | 不在本包扩展 | `blocked` | WSP-6 的视频输入价格和账户硬停止仍未知 |
| OpenAI | 仅 `frame_sequence` 候选 | 不实现抽帧 | `blocked` | 抽帧和上传契约尚未单独批准 |
| GLM/MiniMax | 未声明 | 无 | `unverified` | 关键官方协议或费用证据缺失 |

Qwen/Doubao 的 `synthetic_protocol` 字段是证据投影和离线测试入口，
不是可调用的供应商 wire DTO。`synthetic_only=true` 不等于线上可用。

## 3. 合成协议行为

实现位于 `video_workbench/ai/synthetic_protocol.py`：

- 所有候选共享完整静音 H.264 MP4、`video/mp4`、≤8 MiB、≤10 秒、完整源区间
  和 `preserve_source=true` 边界；不转码、不裁剪、不混音。
- Qwen 可在本地模拟原生视频文件、帧序列两种选择，但不抽帧，媒体只写入
  SHA-256 摘要，不嵌入真实字节。
- Doubao 的 `file_id`/`video_url` 只是本地模式名；没有 `ACTIVE` 时在提交前
  拒绝，`PROCESSING` 不会被当成可提交。
- 事件只接受 `completed`、`failed`、`truncated`、`unknown`。未知、失败和截断
  会原样变成可见终态，不能被转换成成功。
- 会话只有一次 `submit()`；重复提交拒绝。每个事件绑定请求摘要，摘要不一致
  时拒绝选择结果。适配器显式返回 `automatic_retry=false`、
  `automatic_fallback=false`。
- `completed` 的合成文本仍复用现有 `parse_suggestion` 校验，因此不会绕过
  目标描述、修改清单、保留清单、冲突和 preset 约束。

## 4. 离线证据

专项命令：

```text
python -m pytest -q tests/test_video_workbench_understanding_catalog.py tests/test_video_workbench_ai_synthetic_protocol.py
```

结果：**19 passed in 1.07s，exit 0**（2026-09-24 当前本地专项收据；耗时随主机变化）。

覆盖：Qwen/Doubao 目录层级、ACTIVE 就绪边界、完整静音 H.264 输入限制、
无媒体字节泄漏、重复提交拒绝、请求摘要绑定、失败/截断/未知终态、无重试/
无回退、完成结果复用既有理解建议校验。

## 5. 仍未交付

以下内容仍然明确未交付：

1. Qwen 或 Doubao 的真实凭据读取、真实上传、真实请求和真实响应质量；
2. 供应商价格、账户 spend cap、区域、留存和删除语义的独立官方/账户证据；
3. Qwen 原生文件协议或 Doubao file/url 协议的生产 wire 适配；
4. OpenAI 帧序列抽帧契约；
5. Provider 默认启用、自动模型切换、生产发布或费用调用。

作者自查不能替代独立审计。下一包若要进入真实协议，必须先为一个明确模型
单独补齐官方协议、价格、留存、区域和账户侧停止证据，并取得新的精确一次性
授权；不得因为合成测试通过而开放线上能力。
