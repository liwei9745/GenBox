# WSP-10 能力类型结果路由与私有审阅闭环

日期：2026-09-28
状态：离线能力类型结果路由、冻结决定与私有审阅去向接线完成。
审查性质：作者自查与本地专项测试，不是独立审计。

## 1. 交付边界

WSP-10 为 WSP-8/WSP-9 的模型无关能力目录补上“结果去向”这一层只读投影。
它复用现有 task/candidate/analysis/accept/discard 边界，不新增 DTO、存储、
依赖、默认 Provider、生产注册、音频能力或 `preserve_source` 语义变化。

工作台现在可以：

1. 为选定的 `provider/model/capability` 冻结一个决定（`decision_id`），绑定
   provider、model、capability、目录修订和结果去向；
2. 只读地声明每类能力的私有结果去向：
   - `understanding` 成功结果进入 **私有理解建议区**（复用 `analysis` 审阅与
     `accept` 边界）；
   - `generation` 成功结果进入 **private_candidate**（复用 `candidate` 比较与
     accept/discard 边界）；
   - `editing` 始终保持 **blocked / unverified**，没有任何 editing 能力登记。
3. 对任意离线结果状态做纯投影路由，且 `unknown`、`expired`、
   `submission_unknown` 一律不是成功；
4. 选择、模型、能力或关键参数变化会清除旧目录预检（`aiInvalidate`），使旧
   `decision_id` 成为 stale，不再被路由为成功。

## 2. 结果路由契约

| capability | 成功来源 | 私有去向（lane） | 复用接口 | 编辑能力 |
| --- | --- | --- | --- | --- |
| understanding | `completed` 且带 suggestion | `private_understanding_suggestion` | `analysis` | 不推断 |
| generation | `succeeded`、带未过期 `video_url` | `private_candidate` | `candidate` | 不推断 |
| editing | 永不成功 | `blocked_unverified` | 无 | 阻断 |

所有路由结果固定声明：

- `requires_explicit_review=true`；
- `automatic_accept=false`、`automatic_retry=false`、`automatic_fallback=false`、
  `automatic_model_switch=false`；
- `replaces_source=false`、`modifies_original_project=false`。

`unknown`、`expired`、`submission_unknown` 分别返回
`unknown_not_success`、`expired_not_success`、`submission_unknown_not_success`，
而不会带 `disposition=private`。

## 3. 冻结与失效

- `capability_decision(provider_id, model_id, capability)` 生成 `decision_id`，
  其内容哈希绑定 `schema / catalog_revision / provider_id / model_id /
  capability / capability_matches / profile_id / operation / availability /
  allowed / reason / result_lane / reuse_api`。
- 更换 provider、model 或 capability 会产生不同的 `decision_id`；携带旧
  `decision_id` 的 `POST /ai/capability-result-route` 返回
  `success=false, reason=stale_decision`。
- 前端 `aiInvalidate()` 在选择、输入或参数变化时清除 `ai.catalogPreflight` 与
  预检面板；`aiSignature()` 已包含工程修订、片段、意图、模型选择和参数值。

## 4. 接线契约

- `GET /api/video-workbench/ai/capability-catalog`：只读目录投影，新增
  `result_routing`（lanes、reuse_api、无自动接受/替换/改原工程声明）。
- `POST /api/video-workbench/ai/capability-preflight`：只接受
  `provider_id/model_id/capability`，新增返回 `decision`、`decision_id`、
  `result_lane`、`reuse_api`；不创建 plan、consent、task 或 candidate。
- `POST /api/video-workbench/ai/capability-result-route`：只接受
  `provider_id/model_id/capability/state/has_suggestion/has_video_url/expired/
  decision_id`；返回纯路由投影，绝不创建或接受任何记录。

## 5. 输入和安全边界

继续使用完整静音 H.264 MP4、≤8 MiB、≤10 秒、完整源区间和
`preserve_source=true`。不扩展音频、不转码、不裁剪、不混音、不隐式抽帧。

本包没有读取真实 Key、发送请求、启用 Provider、上传私人素材或产生费用。
所有目录候选仍为 `blocked`；合成测试通过不代表线上兼容。

## 6. 离线验证

WSP-10 专项：

```text
python -m pytest -q tests/test_video_workbench_wsp10_result_routing.py
```

结果：**9 passed in 6.96s，exit 0**。

受影响回归：

```text
python -m pytest -q tests/test_video_workbench_wsp9_capability_selection.py \
  tests/test_video_workbench_understanding_catalog.py \
  tests/test_video_workbench_ai_synthetic_protocol.py \
  tests/test_video_workbench_ai_api.py
```

结果：**41 passed in 9.10s，exit 0**。

工作区浏览器回归：
`tests/test_video_workbench_workspace_browser.py` 通过 **9 passed in 30.26s**。

此外 `node --check static/js/workbench.js`、`compileall` 和
`git diff --check` 通过；未运行全仓回归。作者自查不等于独立审计。

## 7. 未交付和恢复门禁

真实模型传输、真实视频理解/生成质量、费用核验、Provider 启用和生产注册均未
交付。恢复时先检查当前 HEAD、`git status` 和本文件，再运行 WSP-10 专项测试；
不要把目录结果路由当作真实调用授权，也不要改变 `preserve_source`、音频范围或
模型选择策略。
