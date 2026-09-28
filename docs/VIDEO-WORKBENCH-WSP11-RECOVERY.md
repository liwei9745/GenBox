# WSP-11 恢复指引

本包工作树（源码、测试、文档）：
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-wsp10-opencode-20260928`

LoopX 控制面注册表所在的主目标工作树：
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-20260918`

本包只做真实理解调用前的离线最终预检与证据收口。`.loopx/` 与
`tmp-debug-media*` 目录属于本地运行状态，未纳入提交。

1. 核对 `git rev-parse HEAD`、`git status --short`，保留 `.loopx/` 与任何
   `tmp-debug-media*` 目录，不切换到 release 工作树。
2. 读取 `docs/STATUS.md`、`docs/VIDEO-WORKBENCH-WSP11-LIVE-PREFLIGHT.md`
   与本文件。
3. 运行不超过 LoopX Todo 验证窗口的专项命令：

   ```text
   C:\Python314\python.exe -m pytest -q tests/test_video_workbench_wsp11_live_preflight.py
   ```

4. 如需受影响回归，运行：

   ```text
   C:\Python314\python.exe -m pytest -q tests/test_video_workbench_ai_credential_cost_gate.py tests/test_video_workbench_understanding_catalog.py tests/test_video_workbench_ai_understanding_transport.py tests/test_video_workbench_ai_understanding_rest.py tests/test_video_workbench_ai_synthetic_protocol.py tests/test_video_workbench_wsp10_result_routing.py tests/test_video_workbench_wsp9_capability_selection.py
   ```

5. 复核首个理解模型/端点/输入/响应：`google/gemini-3.8-flash`、
   `POST /v1beta/interactions`、内联静态 `video/mp4`、恰好一个
   `model_output.text`、`background/stream/store=false`。
6. 复核状态处理：只有 `200 + completed + 模型匹配 + 单一文本` 是成功；
   非 200、失败、截断、未知、超时、超限一律不是成功且不重试；结果路由层
   把 `unknown`、`expired`、`submission_unknown` 等视为非成功。
7. 复核费用门禁：视频输入价格未知时拒绝真实调用，不复制文本价格；理解
   通道独立 `$5` 上限；账户侧硬停止或等价证据缺失时不发放许可。
8. 复核素材：`tests/fixtures/video_workbench/cfr-h264.mp4` 的字节数、SHA-256、
   时长、尺寸和静音属性与清单一致。

## 严格停止条件

以下任一情况出现时只记录阻塞并停止：

- 需要读取真实 `GENBOX_UA2_UNDERSTANDING_KEY`；
- 需要启用 Provider、访问外部网络或上传素材；
- 视频输入价格、账户侧 spend cap/硬停止、区域/项目可用性证据缺失；
- 文件状态不是明确 `ACTIVE`，响应状态未知，或一次性窗口已存在/写入失败；
- 需要自动重试、模型切换、音频扩展、`preserve_source` 变化或修改 DTO/存储。

## 不做的事

不执行真实调用，不进入 UA-3，不接受理解建议，不启动视频编辑，不发布，
不 push，不读取私人 Key，不上传私人素材，不创建平行 DTO/存储/Provider。
真实调用清单（见证据文档第 7 节）在用户明确批准前保持未批准状态。

CHECKPOINT: `<WSP-11 validation commit>`（`feat: add WSP-11 live preflight evidence`；
仅 WSP-11 测试、文档与状态更新，未包含 `.loopx/` 或 `tmp-debug-media*`
目录）。恢复时以当前 HEAD 为准，并运行第 3 步专项测试。
