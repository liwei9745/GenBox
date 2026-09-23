# GenBox Studio macOS 设计契约草案

日期：2026-09-23

### 2026-09-23 精修修订

- 移除没有交互意义的伪 macOS 交通灯；标题栏左侧固定品牌，工程操作固定右侧，避免网格占位造成按钮悬空或换行。
- 中央预览、侧栏、检查器和时间线继续共享同一套表面 Token；时间线不再使用高饱和绿、蓝、棕作为装饰色，仅以低对比中性层级和少量语义状态色表达差异。
- 素材列表使用真实的本地合成视频缩略图，不使用黑色实心占位块。该视频仅用于原型展示，不代表线上素材上传或模型结果。
- 选中态使用低饱和半透明背景、细边框和文字层级变化，不使用高饱和实心绿色按钮。

本草案来自三类本地设计技能检索、Apple Human Interface Guidelines 参考、Vercel Web Interface Guidelines 复核规则和当前 GenBox 工作台代码审阅。它只约束视觉原型，不改变生产 API、DTO、存储、Provider、音频或 `preserve_source` 语义。

## 发现的问题

- 之前的预览使用独立黑色画布，和侧栏、检查器没有共同的表面层级。
- 组件颜色由局部规则决定，导致按钮、文字、边框和选中态缺少共同语义。
- 五个候选更像颜色切换，而不是同一设计系统下的不同密度和工作重心。
- 圆角、边框和按钮尺寸没有形成 macOS 桌面控件的连续尺度。

## 设计方向

采用 **GenBox Studio / Quiet Editorial Desktop**：

- macOS 标题栏、工具栏和分栏关系；不保留无功能的交通灯装饰。
- 中性石墨表面作为全局基础，中央视频作为内容层，不使用固定独立黑板。
- 一个青绿色强调色；黄色、红色、绿色仅承担状态语义。
- 侧栏、检查器、时间线共享 `surface / surface-raised / surface-inset` 层级。
- 小型控件使用圆角矩形，大型主操作才可使用更明显的强调形态。
- 主要信息使用 Inter/SF Pro 系统无衬线，时间码和 ID 使用等宽字体。
- 视觉边界优先依靠表面、间距和轻边界，不堆重阴影和粗边框。

## Token 层级

### Primitive

`bg`、`chrome`、`surface`、`surface-raised`、`surface-inset`、`text`、`text-2`、`text-3`、`line`、`line-strong`、`accent`、`warning`、`danger`、`success`。

### Semantic

- `content-surface`：视频、画布和原片内容。
- `navigation-surface`：标题栏、工具栏、侧栏。
- `control-surface`：按钮、输入、选择器。
- `selection-accent`：当前素材、当前阶段和焦点。
- `status-warning`：待预检、未知状态。

### Component

- toolbar：26–30px 控件高度、低对比边界。
- sidebar row：56px 预览缩略图、7px 选择圆角。
- inspector textarea：最小 104px 高度、可纵向调整。
- timeline clip：28px 高度、只用语义状态色。
- preview well：固定比例、内容优先、支持真实视频控制。

## 交互规则

1. A1 仍是默认主入口，时间线为辅助视图。
2. 预览区、侧栏和检查器使用同一组 Token，不能出现单独“固定色板”。
3. 常用动作留在工具栏；参数、诊断、导出和高级能力使用分层披露。
4. 所有选中、悬停、禁用和焦点状态必须可辨识，且键盘顺序与视觉顺序一致。
5. 动效仅用于状态变化和面板出现，使用 `opacity/transform`，并支持 `prefers-reduced-motion`。
6. 真实模型不可用时显示不可用，不用模拟结果伪装在线成功。

## 本轮深度复核结论

本轮按 `ui-ux-pro-max` 的设计系统检索、`design-system` 的三层 Token
方法，以及 Apple macOS toolbar/sidebar/split-view、WCAG 2.2 和 Vercel
界面检查项做了交叉复核。检索结果中的高饱和蓝绿配色和营销式大字号不适合
视频编辑工作台，因此只采纳其信息层级、密度、焦点和可访问性建议，不直接照搬
推荐色板。

当前原型的冻结方向是 **Quiet Editorial Desktop**：

- 品牌是左上角唯一识别点；工程状态居中；工程操作在右上角保持单行。
- 预览是内容层，不再额外套一块与侧栏割裂的固定色板。
- 时间线、素材和检查器使用低对比中性层级；状态色只用于状态，不用于装饰。
- 选中态使用半透明表面、细边框和文字层级变化；不使用高饱和实心绿色。
- 缩略图使用本地合成视频帧；这只证明素材占位和布局，不证明真实媒体导入或线上 AI 结果。
- 动效保持 150–220ms 的 opacity/transform 变化，`prefers-reduced-motion` 时关闭。

作者复核方式：在 `http://127.0.0.1:8916/artifacts/macos-workbench-refined/`
以浏览器检查标题栏、中央预览、素材缩略图、时间线和编辑检查器，并验证浅/深色
外观切换的 DOM 可用性。该复核是作者自查，不是独立审计。

## 原型入口

`http://127.0.0.1:8916/`

原型使用仓库内的合成 `tests/fixtures/video_workbench/cfr-h264.mp4` 作为预览，不发送任何请求。

## 下一步

先让用户确认这套 Token 和 A1 结构，再将它拆回 `workbench.css` 的语义变量；不在确认前继续添加新的工作区或功能。
