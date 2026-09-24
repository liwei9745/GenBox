# WSP-9 模型无关能力选择与预检接入

日期：2026-09-24
状态：离线选择、能力显示与单模型预检接线完成。
审查性质：作者自查与本地专项测试，不是独立审计。

## 1. 交付边界

WSP-9 将 WSP-8 的 `provider/model/capability` 目录接入现有视频工作台，
复用原有 `/ai` 认证路由、工作台选择状态和合成协议边界，不新增 DTO、存储、
依赖、默认 Provider 或生产注册。

工作台现在可以：

1. 读取只读能力目录并选择一个明确的模型能力组合；
2. 显示该组合自己的 capability、availability、输入模式、边界、价格/留存证据状态；
3. 只对当前选择的 provider/model/capability 执行离线预检；
4. 将预检结果明确显示为可用或 blocked，不自动切换、回退、重试或隐式抽帧/转码。

目录候选的结果去向固定声明为 `private_candidate`，但当前 Qwen、Seedance 和
MiniMax-H3 条目仍为 `blocked`，所以不会凭目录登记自动创建候选。已有注入式
offline fixture profile 仍沿用原有 plan/consent/task/candidate 链路；其成功结果
才可进入私有候选区，原工程保持不变。

## 2. 能力分层

| provider/model | capability | 工作台行为 |
| --- | --- | --- |
| Qwen `qwen-vl-video-candidate` | understanding | 可选择、显示目录证据、预检后因缺证据阻断 |
| Seedance `seedance-video-generation-candidate` | generation | 可选择、显示生成状态/URL 生命周期、拒绝 editing |
| MiniMax `minimax-h3-context-ir-candidate` | understanding | 与 H3 生成档案分离，拒绝 generation/editing 推断 |
| MiniMax `minimax-h3-video-generation-candidate` | generation | 独立选择和预检，拒绝 editing 推断 |

没有登记 editing capability。`unknown`、`expired`、`submission_unknown` 都不会
被视为成功。

## 3. 接线契约

- `GET /api/video-workbench/ai/capability-catalog`：返回 WSP-8 目录的只读投影；
  不注册执行器、不写存储。
- `POST /api/video-workbench/ai/capability-preflight`：只接受
  `provider_id/model_id/capability`，调用单条目录预检；不创建 plan、consent、task
  或 candidate。
- 工作台把目录选择值标记为 `catalog:<profile_id>`，与现有可执行 profile 分开，
  防止 blocked 目录条目误走真实提交链路。
- 目录预检结果始终声明 `mutation=none`、`result_disposition=private_candidate`、
  `automatic_retry=false` 和 `automatic_model_switch=false`。

## 4. 输入和安全边界

继续使用完整静音 H.264 MP4、≤8 MiB、≤10 秒、完整源区间和
`preserve_source=true`。不扩展音频、不转码、不裁剪、不混音、不隐式抽帧。

本包没有读取真实 Key、发送请求、启用 Provider、上传私人素材或产生费用。
所有候选的真实协议、价格、区域、留存、清理和账户停止证据仍需独立补齐；
`availability=blocked` 不得改写成可用。

## 5. 离线验证

WSP-9 专项：

```text
python -m pytest -q tests/test_video_workbench_wsp9_capability_selection.py
```

结果：**5 passed in 7.89s，exit 0**。

受影响回归：

```text
python -m pytest -q tests/test_video_workbench_ai_api.py tests/test_video_workbench_workspace_browser.py
```

结果：**21 passed in 34.92s，exit 0**。

此外已执行 `compileall` 和 `git diff --check`；未运行全仓回归。作者自查不等于
独立审计。

## 6. 未交付和恢复门禁

真实模型传输、真实视频理解/生成质量、费用核验、Provider 启用和生产注册均未交付。
恢复时先检查当前 HEAD、`git status` 和本文件，再运行 WSP-9 专项测试；不要把
目录预检结果当作真实调用授权，也不要改变 `preserve_source`、音频范围或模型
选择策略。
