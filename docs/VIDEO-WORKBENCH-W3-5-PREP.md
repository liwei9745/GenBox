# WB-3 W3-5 Google Omni 受控测试准备

日期：2026-09-21  
状态：**真实调用已获批准，但执行预检阻塞；未发送请求**
工作树：`GenBox-wb1-20260918`  
范围：仅服务端、单次、视觉优先；没有真实 Google 请求。

## 已实现的边界

`video_workbench/ai/google_w35.py` 是独立的服务端控制模块：

- 不导入、不调用 `providers/google_video.py`；
- 不注册默认 Provider，不增加浏览器路由，不改变现有 DTO；
- 只接受仓库内 `tests/fixtures/video_workbench/` 的确认测试视频；
- 只接受 `video/mp4`、单视频轨、无音频、选定区间不超过 10 秒；
- Files 上传、Interactions 提交、状态查询、inline/URI 结果接收均使用一次性内存边界；
- 当前 Interactions 草案构造顶层 Files-backed `video` 和文本输入，不发送
  `generation_config` 或 `response_format`；这仍需完成 REST 协议核验；
- 提交许可只能消费一次，提交不确定时不会自动重试；
- 结果通过现有 `AIRunner` 接入私有候选管线，未提供自动采纳回调；
- API Key 仅作为服务端构造参数进入请求头，不进入 URL、浏览器 DTO、日志、截图或文档；
- 输出只接受受限 MP4 结果，最终静音和完整解码仍由现有候选资格管线核验；
- `preserve_source`、音频契约和现有生产 Provider 契约均未修改。

## 实际端点和模型

预检锁定：

- 本次固定模型：`gemini-omni-flash-preview`；不自动切换至其他模型。
  `d136a6e` 原草案的 `gemini-omni-1.1-flash` 不是本次配置模型；
- Files 初始化：`https://generativelanguage.googleapis.com/upload/v1beta/files`
- Interactions：`https://generativelanguage.googleapis.com/v1beta/interactions`
- 状态查询：`https://generativelanguage.googleapis.com/v1beta/interactions/{id}`
- 结果文件状态/下载：仅允许同一 Google 官方主机的 `/v1beta/files/{id}` 路径

API Key 使用 `x-goog-api-key` 请求头。上传返回的临时地址只在服务端内存中使用，
不会作为结果或错误返回。

## 输入与输出边界

当前预检素材为 `tests/fixtures/video_workbench/cfr-h264.mp4`：

- MP4/H.264；
- 无音频；
- 本地媒体探针确认后才允许进入预检；
- 选定区间必须位于源视频内，长度 `<= 10,000,000` 微秒；
- 源文件最大 512 MiB，输出候选的本地接收预算沿用 Omni inline 4 MiB 合约；
- 输出必须能通过现有候选管线的完整解码、MIME、时长、画布和静音检查。

本模块不做音频混合、重采样、移除原音轨来满足契约，也不改变
`preserve_source` 语义。当前输入本身无音频，输出仍必须由候选资格阶段验证为静音。

## 费用和停止条件

- 用户要求本次总费用严格不超过 `5.00 USD`；
- 本轮未执行模型调用，调用产生费用为 `0 USD`；未查询账户账单；
- 已获单独真实请求批准，但现有估价检查不能证明总费用上界，不能视为
  已实现硬限额，因此许可未消费、上传和提交均未执行；
- 单次许可只允许一次 Files 上传和一次 Interactions 提交；
- 任何提交超时、连接中断、未知状态、轮询耗尽或结果校验失败均停止；
- 不自动重试、不切换 Provider、不自动采纳、不修改原项目；
- 未知提交结果保留为不确定状态，等待人工处理，不重复提交。

## 测试证据

```text
python -m pytest -q tests/test_video_workbench_ai_google_w35.py \
  -W error::pytest.PytestUnhandledThreadExceptionWarning
14 passed in 4.16s

python -m py_compile \
  video_workbench/ai/google_w35.py \
  tests/test_video_workbench_ai_google_w35.py

git diff --check
```

Combined W3-3 Omni and W3-5 preparation regression:

```text
python -m pytest -q \
  tests/test_video_workbench_ai_google_w35.py \
  tests/test_video_workbench_ai_omni.py \
  tests/test_video_workbench_ai_omni_wire.py \
  tests/test_video_workbench_ai_omni_fixture.py \
  -W error::pytest.PytestUnhandledThreadExceptionWarning
155 passed in 18.60s
```

测试全部使用 `httpx.MockTransport` 和合成回执，没有真实网络、Provider
凭据、私人素材或付费请求。测试覆盖：

- 10 秒区间、无音频和 fixture 路径限制；
- Files 初始化/上传、Interactions 单次提交、状态查询；
- inline MP4 与官方主机 URI 结果接收；
- Key 不进入 URL；
- 提交许可重复使用、超预算和未批准状态；
- 旧图片 Omni 路径没有被导入或调用。

## 当前停止点

此前“可执行预检”的表述过强。本轮复核发现费用、同步结果生命周期、
源文件就绪状态、URI 协议和清理等真实执行阻塞，详见
`VIDEO-WORKBENCH-W3-5-LIVE-PREFLIGHT.md`。真实调用批准不绕过这些前置条件。

2026-09-21 收口后的专项组合测试为 **158 passed in 19.37s**；素材探测与
完整解码通过。这些都是本地证据，不是线上测试完成、静音输出成功或 Provider
可启用的证据。不得在后续会话自动调用。
