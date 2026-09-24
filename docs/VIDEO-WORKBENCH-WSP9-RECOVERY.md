# WSP-9 恢复指引

唯一工作树：
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-20260918`

本包本地检查点：`dc04637`。`.loopx/` 与四个 `tmp-debug-media*` 目录属于本地
运行状态，未纳入提交。

1. 核对 `git rev-parse HEAD`、`git status --short`，保留 `.loopx/` 和四个
   `tmp-debug-media*` 目录，不切换到 release 工作树。
2. 运行不超过 LoopX Todo 29 秒验证窗口的专项命令：

   ```text
   python -m pytest -q tests/test_video_workbench_wsp9_capability_selection.py
   ```

3. 如需受影响回归，运行：

   ```text
   python -m pytest -q tests/test_video_workbench_ai_api.py tests/test_video_workbench_workspace_browser.py
   ```

4. 复核工作台选择值：`catalog:<profile_id>` 只代表目录候选；blocked 候选只能
   展示和预检，不能进入 consent/submission。
5. 复核 `unknown`、`expired`、`submission_unknown` 仍不是成功；不能自动重试、
   回退、切换模型或创建候选。
6. 真实调用前仍需为一个明确的 provider/model/capability 补齐独立官方和账户侧
   证据，并取得新的精确授权。不要读取真实 Key、启用 Provider 或上传私人素材。

本包只提供离线选择与预检接线；作者自查不是独立审计。
