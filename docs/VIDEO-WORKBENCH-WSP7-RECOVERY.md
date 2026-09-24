# WSP-7 恢复指引

从本地检查点恢复时：

1. 确认工作树、HEAD、`git status`，保留四个 `tmp-debug-media*` 目录和
   `.loopx/` 私有状态。
2. 先运行：

   ```text
   python -m pytest -q tests/test_video_workbench_understanding_catalog.py tests/test_video_workbench_ai_synthetic_protocol.py
   ```

3. 复核 `docs/VIDEO-WORKBENCH-WSP7-CAPABILITY-EVIDENCE.md`、WSP-6 证据和
   `video_workbench/ai/understanding_catalog.py`。目录中的 `blocked`/
   `unverified` 必须原样保留。
4. 不要把 `SyntheticProtocolSession` 当成 HTTP 客户端；它不会读取 Key、
   不会访问网络、不会上传视频，也不证明供应商成功。
5. 任何真实 Qwen/Doubao 尝试都必须另开受控包，重新核验模型、协议、价格、
   留存、区域、账户停止证据，并由用户写出精确的一次性授权。没有这些材料
   就停在离线预检。

本检查点不授权真实 AI、Provider、费用、私人素材上传、自动重试、模型切换、
音频扩展、`preserve_source` 变化、推送或发布。
