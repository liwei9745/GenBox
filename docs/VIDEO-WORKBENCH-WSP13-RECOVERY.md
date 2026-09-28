# WSP-13 恢复指引

本包工作树（源码、测试、文档）：
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-wsp10-opencode-20260928`

LoopX 控制面注册表所在的主目标工作树：
`E:\AI\GenBox-worktrees\p4planux\GenBox-wb1-20260918`

本包只提供受控真实调用的离线 bootstrap，不执行真实调用。`.loopx/` 与
`tmp-debug-media*` 目录属于本地运行状态，未纳入提交。

1. 核对 `git rev-parse HEAD`、`git status --short`，保留 `.loopx/` 与任何
   `tmp-debug-media*` 目录，不切换到 release 工作树。
2. 读取 `docs/STATUS.md`、`docs/VIDEO-WORKBENCH-WSP13-LIVE-BOOTSTRAP.md`
   与本文件。
3. 运行专项测试：

   ```text
   C:\Python314\python.exe -m pytest -q tests/test_video_workbench_wsp13_live_bootstrap.py
   ```

4. 如需受影响回归，运行：

   ```text
   C:\Python314\python.exe -m pytest -q tests/test_video_workbench_wsp13_live_bootstrap.py tests/test_video_workbench_wsp12_authorized_call.py tests/test_video_workbench_wsp11_live_preflight.py tests/test_video_workbench_ai_credential_cost_gate.py tests/test_video_workbench_ai_understanding_transport.py tests/test_video_workbench_ai_controlled_analysis.py tests/test_video_workbench_ai_understanding_rest.py tests/test_video_workbench_wsp10_result_routing.py tests/test_video_workbench_ai_lifecycle.py
   ```

5. 复核 bootstrap：`video_workbench/ai/live_bootstrap.py` 是唯一构造受控运行时
   的入口；它未被应用导入。`controlled_evidence_registry` 只在作用域内承认
   `u.PROTOCOL_REF`，退出后恢复；真实费用/账户证据仍必须由操作者提供。
6. 复核隔离：`stage_synthetic_task` 只接受隔离的绝对目录与 ≤8 MiB、≤10 秒的
   静音 H.264 MP4 合成字节；受控根固定到隔离 media 根。
7. 复核一次性与回滚：调用走 WSP-12 入口，单次提交、unknown 不重试、失败不改
   原工程、`cleanup=not_needed`；隔离目录可整体删除。

## 严格停止条件

以下任一情况出现时只记录阻塞并停止：

- 缺少 `GENBOX_UA2_UNDERSTANDING_KEY`（服务端未注入）；
- 缺少覆盖所选模型视频输入的官方价格类别或账户侧 spend cap/硬停止证据；
- 缺少项目/区域/层级/API 启用状态与一次性精确授权；
- 文件状态不是明确 `ACTIVE`，响应状态未知，或一次性标记已存在/写入失败；
- 需要自动重试、模型切换、音频扩展、`preserve_source` 变化或修改 DTO/存储。

## 不做的事

不执行真实调用，不进入 UA-3，不接受理解建议，不启动视频编辑，不发布，不 push，
不读取私人 Key，不上传私人素材，不创建平行 DTO/存储/Provider。bootstrap 不替代
WSP-11 §7 的真实调用清单。

CHECKPOINT: `<WSP-13 validation commit>`（`feat: add WSP-13 live bootstrap`；
仅 WSP-13 源码、测试、文档与状态更新，未包含 `.loopx/` 或 `tmp-debug-media*`
目录）。恢复时以当前 HEAD 为准，并运行第 3 步专项测试。
