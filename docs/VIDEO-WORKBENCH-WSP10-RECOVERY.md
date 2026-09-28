# WSP-10 恢复指引

本包工作树（源码、测试、文档）：
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-wsp10-opencode-20260928`

LoopX 控制面注册表所在的主目标工作树：
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-20260918`

本包本地检查点：见本文件末尾 CHECKPOINT。`.loopx/` 与 `tmp-debug-media*` 目录属于
本地运行状态，未纳入提交。

1. 核对 `git rev-parse HEAD`、`git status --short`，保留 `.loopx/` 与任何
   `tmp-debug-media*` 目录，不切换到 release 工作树。
2. 运行不超过 LoopX Todo 验证窗口的专项命令：

   ```text
   python -m pytest -q tests/test_video_workbench_wsp10_result_routing.py
   ```

3. 如需受影响回归，运行：

   ```text
   python -m pytest -q tests/test_video_workbench_wsp9_capability_selection.py tests/test_video_workbench_understanding_catalog.py tests/test_video_workbench_ai_synthetic_protocol.py tests/test_video_workbench_ai_api.py
   ```

   工作区浏览器回归：

   ```text
   python -m pytest -q tests/test_video_workbench_workspace_browser.py
   ```

4. 复核结果去向：`understanding` → `private_understanding_suggestion`
   （复用 `analysis`）；`generation` → `private_candidate`（复用 `candidate`）；
   `editing` → `blocked_unverified`。没有 editing 能力登记。
5. 复核 `unknown`、`expired`、`submission_unknown` 仍不是成功；确认路由投影
   带 `automatic_accept=false`、`replaces_source=false`、
   `modifies_original_project=false`。不要自动接受、替换素材或修改原工程。
6. 复核 `decision_id` 冻结：更换 provider/model/capability 或改变关键参数后，
   旧 `decision_id` 必须返回 `stale_decision`，不得路由为成功。
7. 真实调用前仍需为一个明确的 provider/model/capability 补齐独立官方和账户侧
   证据，并取得新的精确授权。不要读取真实 Key、启用 Provider 或上传私人素材。

本包只提供离线结果路由与私有审阅去向；作者自查不是独立审计。

CHECKPOINT: 源码/测试/文档提交 `3029c4b`（`feat: add WSP-10 capability result routing`；
仅 WSP-10 源码、测试和文档，未包含 `.loopx/` 或 `tmp-debug-media*` 目录）。恢复时
以当前 HEAD 为准，并运行第 2 步专项测试。
