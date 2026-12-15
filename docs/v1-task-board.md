# ShortDram Studio v1.0 — 包工头施工任务板（Task Board）

> 适用对象：工人 Agent。请严格遵守 `AGENTS.md` 与 `docs/v1-libtv-spec.md`，按 Milestone 顺序施工，每完成一个工单须跑通验收门禁并勾选 checkbox 后提交验收。

---

## Milestone 1 — 全新前后端骨架与核心数据底座

### [x] M1-1：后端骨架、配置、安全、存储与数据库迁移
- **目标**：搭建干净的 FastAPI + SQLAlchemy 2 + Alembic 后端底盘。
- **交付物**：
  - `backend/pyproject.toml`（FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, httpx, cryptography, loguru, pytest, ruff）与 `backend/.env.example`。
  - `backend/app/config.py`、`database.py`、`main.py`（含 `DomainError` 全局异常处理器与 `/media` 静态文件挂载）。
  - `backend/app/utils/security.py`（Fernet `enc:v1:` 加解密与脱敏）。
  - `backend/app/services/exceptions.py`、`unit_of_work.py`、`storage_service.py`（本地 `uploads/` 存取与路径穿越防护）。
  - `backend/app/models/` 定义全部 8 张核心表（`projects`、`canvas_nodes`、`canvas_edges`、`node_takes`、`assets`、`provider_configs`、`workflow_templates`、`jobs`）及 Alembic 初始迁移 `0001_initial_v1_schema.py`。
- **验收标准**：`alembic upgrade head` & `downgrade base` 可逆；`ruff check` 0 告警；`pytest` 覆盖安全加密、StorageService、UnitOfWork 与健康检查。

### [x] M1-2：项目管理 + 多模态模型配置 + 资产库 CRUD API
- **目标**：完成 `projects`、`provider_configs`、`assets` 的完整 Service 与 `/api/v1` 路由（含文件上传接口 `POST /api/v1/assets/upload`）。
- **交付物**：对应 `schemas/`、`services/`、`api/v1/` 及 API 测试；`provider_configs` 支持 `text/image/video/audio` 四类模型及内置 `mock` 供应商，API Key 加密落盘且响应脱敏。
- **验收标准**：`pytest` 全绿、`ruff check` 0 告警。

### [x] M1-3：前端深色工作台骨架与项目大厅
- **目标**：从零初始化 Vue 3.5 + TypeScript + Vite 7 + Element Plus（Dark 主题）+ Pinia + Vue Router 4 + `@vue-flow/core` 前端工程。
- **交付物**：
  - `frontend/package.json`、`vite.config.ts`（含 `/api` 与 `/media` 代理及 Windows `watch.ignored` 临时文件排除）、深色 Studio 全局主题样式。
  - 路由与页面：项目大厅（`HomeView.vue`：项目卡片列表、新建画布、删除/重命名）、画布主工作区占位（`CanvasView.vue`）、模型配置页（`ProvidersView.vue`）。
- **验收标准**：`cd frontend && npm run build` 0 错误；支持通过一键脚本启动前后端。

---

## Milestone 2 — 无限画布引擎（DAG + 自由增删连线 + 节点交互）

### [x] M2-1：后端 DAG 引擎与画布 CRUD API
- **目标**：实现节点/连线持久化与 DAG 核心规则。
- **交付物**：
  - `backend/app/engine/dag.py`：端口类型兼容性校验、环检测（拒绝成环连线）、拓扑排序、上游修改自动将下游节点标为 `stale`。
  - `backend/app/services/canvas_service.py` & `backend/app/api/v1/canvas.py`：
    - `GET /projects/{id}/canvas`（返回项目 + 全部 nodes + edges + takes）
    - `PUT /projects/{id}/viewport`
    - 节点增/改/批量移动/删（级联清边）、复制节点分支
    - 连线增（含类型与环校验）/删
    - 打组（`group` 节点包裹子集）与解组
- **验收标准**：`pytest` 完整覆盖成环拦截、端口类型校验、上游更新标脏下游、级联删除与打组解组。

### [x] M2-2：前端无限画布核心（Vue Flow 1:1 LibTV 交互）
- **目标**：在 `CanvasView.vue` 落地专业级深色无限画布。
- **交付物**：
  - `frontend/src/stores/canvas.ts`（状态管理 + 撤销/重做栈 + 防抖同步后端）。
  - `frontend/src/components/canvas/InfiniteCanvas.vue`：无限缩放/平移、网格背景、小地图、底部悬浮控制条、左侧节点工具栏、画布右键/双击快捷建节点、`Delete` 删除、`Ctrl+G` 打组。
  - 5 类基础节点 UI 组件（`src/components/canvas/nodes/`：`TextNode.vue`、`ImageNode.vue`、`VideoNode.vue`、`AudioNode.vue`、`ScriptNode.vue`、`GroupNode.vue`），带清晰的颜色编码类型化端口（Handles）、运行状态指示灯与顶部快捷操作栏。
  - 右侧可折叠属性抽屉（选中节点后编辑参数、切换多版 Takes）。
- **验收标准**：`npm run build` 0 错误；在浏览器中可流畅自由增删 5 类节点、拖拽连线、移动保存、刷新恢复、撤销重做与打组。

---

## Milestone 3 — 节点执行引擎与多模态生成闭环（Text / Image / Audio / Script）

### [x] M3-1：异步任务调度器与多模态 Provider 适配层
- **目标**：打通节点异步执行与 `Mock + 真实协议` 多模态供应商。
- **交付物**：
  - `backend/app/engine/runner.py` & `app/services/job_service.py` & `app/api/v1/jobs.py`（后台线程池执行、进度更新、状态轮询与取消）。
  - `backend/app/providers/`：`mock.py`（可生成真实有效的 PNG/WAV/MP4 占位文件，保证无 Key 本地全链路体验）、`llm.py`（OpenAI 兼容/Anthropic）、`image.py`（OpenAI Images / 火山即梦兼容协议）、`audio.py`（Edge TTS + OpenAI TTS）。
- **验收标准**：单测覆盖所有 Provider（含 Mock 生成可解析媒体文件）与异步 Job 状态流转。

### [x] M3-2：五大节点执行器 + 局部重算 + 脚本一键展开画布
- **目标**：让画布上每个节点都能真正“跑起来”。
- **交付物**：
  - `backend/app/engine/executor.py`：实现 `TextExecutor`、`ImageExecutor`（自动聚合入边提示词与多张参考图）、`AudioExecutor`（TTS 落盘并读取精确时长）、`ScriptExecutor`（LLM 输出结构化分镜列表）。
  - API：`POST /canvas/nodes/{node_id}/run`（单节点执行生成新 `NodeTake`）、`POST /canvas/nodes/{node_id}/run-downstream`（从当前节点按拓扑序局部重算下游）、`POST /canvas/nodes/{node_id}/expand-script`（把脚本节点的分镜一键在画布上铺成下游 Image + Video + Audio 节点并自动连线）。
  - 前端对接节点运行按钮、实时轮询进度条、多版 Take 切换与星标采用、一键收录为项目资产。
- **验收标准**：使用 Mock 或真实 Key 可在画布完成「文本 → 角色参考图 → 脚本拆镜一键铺画布 → 批量生图与配音」完整闭环。

---

## Milestone 4 — 视频节点、AI 导演双入口与工作流模板

### [x] M4-1：视频生成 Provider（多厂商 + FFmpeg 动态化兜底）与 VideoExecutor
- **目标**：打通 `VideoNode` 真实视频生成与节点内播放。
- **交付物**：
  - `backend/app/providers/video.py`：支持图生视频/首尾帧生视频（Seedance / Kling / MiniMax 兼容协议）+ **本地 FFmpeg Ken Burns 运镜兜底引擎**（传入首帧图即可生成真实 MP4）。
  - `VideoExecutor`：收集 `first_frame` / `last_frame` / `ref_images` / `prompt_in`，生成视频写入 `NodeTake`。
  - 前端 `VideoNode.vue` 支持内嵌 `<video>` 预览播放、画幅/时长/运镜参数调节与多 Take 对比。

### [x] M4-2：AI 导演副驾（Agent / Skill 双入口）
- **目标**：实现 LibTV 标志性的「人类画布 + AI 导演平等操作同一张画布」。
- **交付物**：
  - `backend/app/services/copilot_service.py` & `app/api/v1/copilot.py`：
    - 暴露标准化画布操作 Tool/Skill 集（`inspect_board`、`batch_create_nodes`、`connect_nodes`、`run_nodes`）；
    - 用户在右侧「AI 导演」输入自然语言（如“帮我做一个 4 镜头的悬疑反转短剧开场，先建角色图再连分镜和视频”），Copilot 调用 LLM 规划并在画布上直接生成并连好节点，前端实时刷新呈现。
- **验收标准**：端到端测试验证 Copilot 指令能正确创建合法 DAG 节点与连线。

### [x] M4-3：工作流模板（保存打组 / 一键套用）
- **目标**：支持把画布中调试好的 Group 或整张画布保存为模板，并在新建项目或画布内一键复用。
- **交付物**：`templates` Service & API + 前端模板库弹窗 + 内置 2 个默认模板（「角色三视图定妆流」「四镜头短剧分镜生视频流」）。

---

## Milestone 5 — 成片导出（MP4 合成 + 剪映草稿）

### [x] M5-1：成片导出服务与轻量时间线预览
- **目标**：将画布上选定的视频/音频节点汇集成最终短剧成片或专业剪辑工程。
- **交付物**：
  - `backend/app/services/export_service.py` & `app/api/v1/exports.py`：
    - `export_mp4`：按选定顺序用 FFmpeg 拼接视频片段 + 混音（配音/BGM）+ 自动烧录 SRT 字幕 → 输出横/竖屏 MP4 下载链接；
    - `export_jianying_draft`：打包标准剪映草稿（`draft_content.json` / `draft_meta_info.json` + 分类素材目录）为 ZIP 下载。
  - 前端导出抽屉：拖拽排序已选镜头视频与配音轨、预览播放、一键导出 MP4 / 剪映草稿 ZIP。
- **验收标准**：单测校验 FFmpeg 导出与剪映草稿 ZIP 结构完整；全量门禁通过。

---

## v1.1 迭代 — 资产库与画布深度融合

### [x] v1.1-1：画布资产库闭环（后端实例化/Copilot 感知 + 前端资产抽屉与全局资产库）
- **设计方案**：详见 `docs/v1.1-asset-library-spec.md`。
- **目标**：打通「上传/收录资产 → 画布左侧资产抽屉一键/拖拽入画布 → 下游连线复用视觉锚点 → AI 导演自动复用项目资产 → 全局资产库管理」。
- **验收标准**：`ruff check` 0 告警、`pytest` 全绿、`npm run build` 0 错误、全仓库单文件 ≤ 400 行。

### [x] v1.1-2：小说 → 剧本 → 分镜脚本 + 人物/资产提示词全链路
- **设计方案**：详见 `docs/v1.1-novel-pipeline-spec.md`。
- **目标**：扩展 `TextNode` 支持 `passthrough / novel_to_script / extract_characters / extract_assets`，新增 `expand-prompts` 一键铺画布生图节点（可选创建资产草稿）、增强 `expand-script` 自动按角色/场景名连线 `ref_images`、新增「小说改编短剧全流程」内置模板与前端 `.txt/.md` 小说导入。
- **验收标准**：`ruff check` 0 告警、`pytest` 全绿、`npm run build` 0 错误、全仓库单文件 ≤ 400 行。

### [x] v1.1-3：前端暗色 / 亮色主题切换
- **目标**：全站（项目大厅、画布工作区、Vue Flow 网格/小地图/节点、资产库、模型配置页、Element Plus 弹窗与抽屉）支持 Dark / Light 无缝切换并持久化。
- **交付物**：`stores/theme.ts`、`components/common/ThemeToggle.vue`（挂载至 `StudioTopBar` 与 `CanvasTopBar`）、`styles/tokens.css` 补齐 `[data-theme="light"]` 专业亮色令牌、`index.html` 防首屏闪烁初始化、Element Plus 暗/亮变量隔离、排查替换 Vue Flow 与节点组件中的硬编码暗色值。
- **验收标准**：`cd frontend && npm run build` 0 错误；暗/亮切换无文字不可读、无白块/黑块残留、刷新保持上次主题；全仓库单文件 ≤ 400 行。
