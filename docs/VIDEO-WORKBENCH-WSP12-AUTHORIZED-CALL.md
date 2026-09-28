# WSP-12 一次性授权真实理解调用执行包（离线）

日期：2026-09-28  
状态：单一安全入口、一次性与回滚/清理边界已实现并通过离线测试；真实理解调用
仍未执行。  
审查性质：作者自查与本地离线专项测试，不是独立审计，也不是真实调用授权。

## 1. 范围

WSP-12 在 WSP-11 最终预检之上，把既有的 credential、cost gate、transport 与
一次性 journal 组合成**单一安全入口**，使一次真实理解调用在获得证据与 Key
后可以用一条受控路径执行。本包**不读取真实 Key、不启用 Provider、不发送真实
请求、不上传私人素材、不产生费用**，也不自动重试、切换模型、编辑视频或改变
`preserve_source`。

没有新增 HTTP 路由、DTO、存储、依赖或默认 Provider 注册。新模块
`video_workbench/ai/live_understanding.py` 只被本包的离线测试导入，工作台、
views、api 或默认注册表都没有引用它。

## 2. 单一安全入口

### 2.1 授权对象

`LiveCallAuthorization` 是内存中的授权包，默认全部关闭：

| 字段 | 含义 | 默认 |
| --- | --- | --- |
| `real_request_approved` | 用户已单独批准发送真实请求 | `False` |
| `estimated_cost_usd` | 本次应用估算（必须 ≥ 已核验最坏费用，且 ≤ `$5`） | `None` |
| `cost_evidence` | 价格卡 / 最坏费用 / 账户硬停止等外部证据 | `None` |
| `bounded_risk_approval` | 无账户硬停止时的通道专属有限计费风险确认 | `None` |

### 2.2 执行顺序

`AuthorizedUnderstandingCall.execute(task_id)` 固定按下列顺序执行：

1. **费用证据 + 一次性标记**：`UnderstandingController.arm(...)` 先完成全部离线
   费用校验，再在隔离数据根创建唯一 journal 标记并发放单次许可。
2. **凭据**：`ServerCredentialLoader.load()` 只读取一次固定环境变量
   `GENBOX_UA2_UNDERSTANDING_KEY`。
3. **传输**：`transport_for_handle(...)` 只用该句柄构造一次传输。
4. **任务绑定**：`AnalysisAuthority.issue(task_id)` 绑定已提交的 durable task，
   构造 `ControlledUnderstanding` 适配器。
5. **一次尝试**：`AIRunner.run(...)` 只调用一次 `submit`。
6. **记账**：成功写入 `received`，其余写入 `failed/submission_unknown`，最后
   关闭 journal。

任何一步失败都在该步终止，后续步骤不会发生。若第 1 步失败，凭据根本不会被
读取；若第 2 步失败（如未配置 Key），durable journal 已存在，重放会被拒绝。

## 3. 证据门禁

`execute` 复用 `UnderstandingCostEvidence.validate` 与
`BoundedBillingRiskApproval.validate`：

- 缺少 `price_card_verified` 或 `worst_case_verified` 直接拒绝。
- 应用估算低于已核验最坏费用直接拒绝。
- `account_hard_stop_verified` 为真时，最坏费用与硬停止都不得超过 `$5`。
- 无账户硬停止时，必须提供**通道为 `understanding`** 的有限计费风险确认；未
  核验的数值硬停止不能冒充账户证据。
- 上限 `COST_CAP_USD=5.00` 独立，不与 W3-5 或视频生成预算合并。

## 4. 一次性与回放

- 一个 `AuthorizedUnderstandingCall` 实例最多尝试一个任务；第二次 `execute`
  抛出 `LiveCallError`。
- 提供 `isolated_root` + `attempt_id` 时，`arm` 用 `O_EXCL` 创建唯一 journal；
  已存在的标记在**任何外部调用之前**拒绝，返回 `CostNotAuthorized`。
- journal 记录 `prepared`、`received` 或 `failed`，只含 stage/cleanup/failure
  字段，不含凭据、URL、远端句柄或本地路径。

## 5. 状态与重试

只有 `completed` 被记为成功（journal `received`）。`submission_unknown`、
`interrupted`、解析失败、网络/超时/超限都记为 `failed` 且
`failure=submission_unknown`，**不重试、不回退、不切换模型**。返回负载显式声明
`automatic_retry=false`、`automatic_fallback=false`、
`automatic_model_switch=false`、`replaces_source=false`、
`modifies_original_project=false`、`requires_explicit_review=true`。

## 6. 结果去向

成功结果进入现有私有理解建议记录（复用 analysis 审阅与 accept 边界）。本包不
自动接受建议、不替换素材、不修改原工程，也不启动 UA-3 编辑。

## 7. 回滚与清理

当前首个理解路径为**内联静态视频**，不产生远端自有文件，因此回滚与清理固定为：

- `cleanup=not_needed`：没有需要删除的远端输入。
- **本地无副作用回滚**：一次失败或未知调用不改变原工程与素材；离线测试验证
  `source_snapshot` 不变且不产生 candidate。
- **重放保护**：一次性 journal 标记保留在原位，作为该 `attempt_id` 的失败回执
  与重放屏障；需要重新尝试时使用新的 `attempt_id`。
- 若未来引入文件/上传模式，必须扩展为清理自有远端输入并记录
  `cleanup_pending`/`cleaned` 或 `cleanup_failed`；本包未实现该模式，也不得在
  未单独批准时启用。

## 8. 真实调用前仍需的材料（未提供）

执行前必须提供 WSP-11 §7 清单中的全部精确信息，至少包括：官方协议、Gemini
视频输入价格类别、账户侧不超过独立 `$5` 的 spend cap 或等价硬停止、项目/区域/
层级/API 启用状态、合成素材 SHA-256/时长/大小/静音，以及一次性参数与回滚清理
范围；服务端需注入一次 `GENBOX_UA2_UNDERSTANDING_KEY`。任一项缺失即停止在本
地预检阶段。

## 9. 离线测试收据

WSP-12 专项：

```text
C:\Python314\python.exe -m pytest -q tests/test_video_workbench_wsp12_authorized_call.py
```

结果：**7 passed in 6.61s，exit 0**。

受影响回归：

```text
C:\Python314\python.exe -m pytest -q \
  tests/test_video_workbench_wsp12_authorized_call.py \
  tests/test_video_workbench_wsp11_live_preflight.py \
  tests/test_video_workbench_ai_credential_cost_gate.py \
  tests/test_video_workbench_ai_understanding_transport.py \
  tests/test_video_workbench_ai_controlled_analysis.py \
  tests/test_video_workbench_ai_understanding_rest.py \
  tests/test_video_workbench_wsp10_result_routing.py
```

结果：**240 passed in 95.16s，exit 0**。

此外 `compileall`、`node --check static/js/workbench.js` 和
`git diff --check` 通过；未运行全仓回归。结果由作者收集，不是独立审计。

## 10. 未交付与恢复门禁

真实凭据读取后的真实传输、真实账单核验、生产 Provider 启用、真实视频理解质量
和任何视频编辑调用均未交付。执行包只保证“给定完整证据与 Key 时，执行一次有界
调用且不重试、不放大”；它不替代官方与账户侧证据，也不把未知价格变成已知。

CHECKPOINT: `a5da77f`（`feat: add WSP-12 authorized call package`；仅 WSP-12
源码、测试、文档与状态更新；未包含 `.loopx/` 或 `tmp-debug-media*` 目录）。

恢复时先复核本文档、`docs/STATUS.md` 和
`docs/VIDEO-WORKBENCH-WSP12-RECOVERY.md`，再运行第 9 节专项测试。
