# WSP-8 恢复指引

从本地检查点恢复时：

1. 确认工作树、HEAD、`git status`，保留 `.loopx/` 和四个
   `tmp-debug-media*` 目录。
2. 运行：

   ```text
   python -m pytest -q tests/test_video_workbench_understanding_catalog.py tests/test_video_workbench_ai_synthetic_protocol.py
   python -m compileall -q video_workbench/ai/understanding_catalog.py video_workbench/ai/synthetic_protocol.py
   git diff --check
   ```

3. 复核 WSP-8 能力矩阵。任何 `blocked`/`unverified` 都必须保持原样，不能因
   合成测试通过而改成可用。
4. `SyntheticProtocolSession` 和 `SyntheticGenerationSession` 都是本地状态机，
   不会读取 Key、访问网络、下载视频或轮询远端。
5. 下一次真实适配必须只选择一个明确模型和一种 capability，重新补齐官方协议、
   价格、区域、留存、清理和账户停止证据，并取得一次性授权。禁止自动模型切换、
   自动回退、自动重试、音频扩展和 `preserve_source` 变化。

本检查点不授权任何真实 AI、Provider、费用、私人素材上传、推送或发布。
