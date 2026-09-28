# WSP-13 受控真实调用 bootstrap（离线）

日期：2026-09-28  
状态：隔离受控运行时构造与合成任务奠基已实现并通过离线测试；真实调用仍未执行。  
审查性质：作者自查与本地离线专项测试，不是独立审计，也不是真实调用授权。

## 1. 背景：为什么需要 bootstrap

生产应用用默认 `AIWorkflow` 构建（`video_workbench/assets.py`），默认
`validation.EVIDENCE_REFS` 为空、`controlled_analysis_root` 为 `None`、没有
受控 profile。这是刻意的 fail-closed 设计。因此即便有证据与 Key，
`AuthorizedUnderstandingCall`（WSP-12）在生产运行时也没有可调用的受控任务。

WSP-13 补上这个离线缺口：提供一个**显式、隔离、可测试**的 bootstrap，把一次
真实理解尝试所需的受控运行时与合成任务构造出来，但仍不发送任何请求。

## 2. 单一入口与顺序

`video_workbench/ai/live_bootstrap.py` 导出：

| 名称 | 作用 |
| --- | --- |
| `controlled_understanding_profile(...)` | 由 `u.ADAPTER`/`u.MODEL`/`u.REVISION` 派生唯一的受控理解 profile（`cap_[a-f0-9]{32}`） |
| `controlled_evidence_registry(level)` | 显式作用域：仅在作用域内承认 `u.PROTOCOL_REF`，退出后恢复原 registry |
| `stage_synthetic_task(root, media_bytes=...)` | 构造隔离 `AssetService` + 受控 `AIWorkflow`，导入合成素材、建项目、保存指令、plan/consent/submit，得到一个 queued 任务 |
| `run_authorized_understanding(runtime, authorization, ...)` | 复用 WSP-12 单一安全入口，执行一次有界调用 |

顺序固定为：**先建隔离运行时与 queued 任务，再在显式 registry 作用域内调用
WSP-12 入口**。WSP-12 内部仍是：费用证据 + 一次性 journal → 单次读 Key →
单次提交 → 写 journal → 关闭；不重试、不回退、不切换模型。

`stage_synthetic_task` 只会接受完整静音 H.264 MP4 且 ≤8 MiB、≤10 秒的合成字节；
不接受私人素材。受控分析根被固定在隔离运行时的 media 根上。

## 3. 证据与作用域边界

- `controlled_evidence_registry` **不伪造证据**：它只是把一个显式的协议证据引用
  加入 `EVIDENCE_REFS`。是否持有该协议证据由操作者负责声明。
- 费用与账户证据仍需由操作者在 `LiveCallAuthorization.cost_evidence` 中以真实
  价格卡、最坏估算、账户硬停止（或通道专属有限风险确认）提供；bootstrap 不会
  补足或推断这些外部事实。
- `GENBOX_UA2_UNDERSTANDING_KEY` 必须由服务端进程环境注入；bootstrap 从不读取
  或缓存它，真实调用前也不读取（费用门禁先失败即不读）。
- 作用域退出后 `EVIDENCE_REFS` 恢复原值，运行中的应用不会因此获得默认 profile。

## 4. 操作者一次性真实调用 Runbook（尚未执行）

前提：你已按 WSP-11 §7 准备证据，并在服务端进程注入了
`GENBOX_UA2_UNDERSTANDING_KEY`。任一项缺失即停止。

```python
from pathlib import Path
from video_workbench.ai import cost_gate as cg
from video_workbench.ai import live_bootstrap as lb
from video_workbench.ai.live_understanding import LiveCallAuthorization

root = Path(r"<一个空的隔离目录>")          # 必须是已存在的绝对目录
media = Path("<合成 H.264 MP4>").read_bytes()

with lb.controlled_evidence_registry("live_scoped"):
    runtime = lb.stage_synthetic_task(root, media_bytes=media)
    try:
        card = cg.UnderstandingPriceCard(
            text_input_usd_per_1k=..., video_input_usd_per_1k=...,      # 必须来自官方价格卡
            text_output_usd_per_1k=..., thinking_output_usd_per_1k=...,
        )
        evidence = cg.UnderstandingCostEvidence(
            price_card_verified=True, worst_case_verified=True,
            account_hard_stop_verified=True,                            # 或改用 bounded_risk_approval
            price_card=card, worst_case_cost_usd=..., account_hard_stop_usd=...,
        )
        authorization = LiveCallAuthorization(
            real_request_approved=True, estimated_cost_usd=..., cost_evidence=evidence,
        )
        receipt = lb.run_authorized_understanding(
            runtime, authorization, attempt_id="live-attempt-1",
        )
        print(receipt["state"], receipt["submit_calls"], receipt["cleanup"])
    finally:
        runtime.close()
```

回执只含状态、提交次数、journal 状态与固定声明，不含 Key、URL 或远端句柄。
失败或未知结果不会修改原工程，不产生 candidate。

## 5. 回滚与清理

- 内联静态路径无远端自有输入，`cleanup=not_needed`。
- 失败/未知调用不改原工程，离线测试对比项目字节确认不变。
- 一次性 journal 标记保留在隔离根内，作为该 `attempt_id` 的重放屏障；重试需新的
  `attempt_id` 与新的隔离根。
- 整个隔离运行时目录可在调用结束后整体删除；不得与 GenBox 数据目录混用。

## 6. 离线测试收据

WSP-13 专项：

```text
C:\Python314\python.exe -m pytest -q tests/test_video_workbench_wsp13_live_bootstrap.py
```

结果：**8 passed in 6.43s，exit 0**。

受影响回归：

```text
C:\Python314\python.exe -m pytest -q \
  tests/test_video_workbench_wsp13_live_bootstrap.py \
  tests/test_video_workbench_wsp12_authorized_call.py \
  tests/test_video_workbench_wsp11_live_preflight.py \
  tests/test_video_workbench_ai_credential_cost_gate.py \
  tests/test_video_workbench_ai_understanding_transport.py \
  tests/test_video_workbench_ai_controlled_analysis.py \
  tests/test_video_workbench_ai_understanding_rest.py \
  tests/test_video_workbench_wsp10_result_routing.py \
  tests/test_video_workbench_ai_lifecycle.py
```

结果：**351 passed in 136.30s，exit 0**。

覆盖：受控 profile 校验与协议一致性、registry 作用域恢复、缺作用域时
staging 失败、隔离运行时/受控根/queued 任务、单次成功调用与项目不变、缺批准
在读取 Key 前拒绝、缺 Key fail-closed、unknown 不重试。`compileall`、
`node --check static/js/workbench.js`、`git diff --check` 通过；未运行全仓回归。
结果由作者收集，不是独立审计。

## 7. 未交付与恢复门禁

真实调用仍未执行：本包只保证“给定完整证据与 Key 时，受控运行时与任务可被
构造并且只发一次”。真实凭据读取后的传输、真实账单核验、生产 Provider 启用与
真实理解质量均未交付。bootstrap 不替代官方与账户侧证据，也不把未知价格变成已知。

CHECKPOINT: `430c71f`（`feat: add WSP-13 live bootstrap`；仅 WSP-13 源码、测试、
文档与状态更新；未包含 `.loopx/` 或 `tmp-debug-media*` 目录）。

恢复时先复核本文档、`docs/STATUS.md` 和
`docs/VIDEO-WORKBENCH-WSP13-RECOVERY.md`，再运行第 6 节专项测试。
