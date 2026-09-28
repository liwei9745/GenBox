# WSP-12 恢复指引

本包工作树（源码、测试、文档）：
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-wsp10-opencode-20260928`

LoopX 控制面注册表所在的主目标工作树：
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-20260918`

本包只提供一次性授权真实理解调用的离线执行包，不执行真实调用。`.loopx/` 与
`tmp-debug-media*` 目录属于本地运行状态，未纳入提交。

1. 核对 `git rev-parse HEAD`、`git status --short`，保留 `.loopx/` 与任何
   `tmp-debug-media*` 目录，不切换到 release 工作树。
2. 读取 `docs/STATUS.md`、`docs/VIDEO-WORKBENCH-WSP12-AUTHORIZED-CALL.md`
   与本文件。
3. 运行专项测试：

   ```text
   C:\Python314\python.exe -m pytest -q tests/test_video_workbench_wsp12_authorized_call.py
   ```

4. 如需受影响回归，运行：

   ```text
   C:\Python314\python.exe -m pytest -q tests/test_video_workbench_wsp12_authorized_call.py tests/test_video_workbench_wsp11_live_preflight.py tests/test_video_workbench_ai_credential_cost_gate.py tests/test_video_workbench_ai_understanding_transport.py tests/test_video_workbench_ai_controlled_analysis.py tests/test_video_workbench_ai_understanding_rest.py tests/test_video_workbench_wsp10_result_routing.py
   ```

5. 复核入口：`video_workbench/ai/live_understanding.py` 的
   `AuthorizedUnderstandingCall` 是唯一入口；它只能被显式构造，未注册到工作台、
   views、api 或默认注册表。默认无凭据、无 Provider、无路由。
6. 复核门禁：先费用证据与一次性 journal，再读一次凭据、构造一次传输、绑定
   任务、执行一次；缺证据或缺批准时凭据不会被读取。
7. 复核一次性与回放：已存在的 `attempt_id` 标记在任何外部调用前拒绝；一次实例
   只允许一次 `execute`，unknown/failed 不重试。
8. 复核回滚/清理：内联静态路径 `cleanup=not_needed`，无远端输入；失败调用不改
   原工程、不产生 candidate；本地标记保留作为重放屏障。

## 严格停止条件

以下任一情况出现时只记录阻塞并停止：

- 缺少 `GENBOX_UA2_UNDERSTANDING_KEY`（服务端未注入）；
- 缺少覆盖所选模型视频输入的官方价格类别或账户侧 spend cap/硬停止证据；
- 缺少项目/区域/层级/API 启用状态与一次性精确授权；
- 文件状态不是明确 `ACTIVE`，响应状态未知，或一次性标记已存在/写入失败；
- 需要自动重试、模型切换、音频扩展、`preserve_source` 变化或修改 DTO/存储。

## 不做的事

不执行真实调用，不进入 UA-3，不接受理解建议，不启动视频编辑，不发布，不 push，
不读取私人 Key，不上传私人素材，不创建平行 DTO/存储/Provider。执行包不替代
WSP-11 §7 的真实调用清单；在用户逐项提供并批准前保持未批准状态。

CHECKPOINT: `<WSP-12 validation commit>`（`feat: add WSP-12 authorized call package`；
仅 WSP-12 源码、测试、文档与状态更新，未包含 `.loopx/` 或 `tmp-debug-media*`
目录）。恢复时以当前 HEAD 为准，并运行第 3 步专项测试。
