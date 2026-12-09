# ShortDram Studio v1.0 — 1:1 复刻 LibTV 产品与架构设计

> 版本：v1.0（全新从零构建，v0.0 已封板归档于 tag `v0.0` / branch `main`）  
> 对标产品：**LibTV（LiblibAI）** — 无限画布 + 五大节点 DAG 工作流 + Agent/Skill 双入口 AI 视频创作平台

---

## 1. 核心设计理念

1. **无限画布即工作区（Infinite Canvas First）**：打开项目直接进入深色无限画布（Dark Studio UI），所有文本、图片、视频、音频、分镜脚本以可视化节点平铺呈现，自由缩放、平移、框选、拖拽连线、随时增删节点。
2. **五大核心基础节点（5 Core Node Primitives）**：覆盖影视与短剧生产全链路，节点间通过类型化端口连线构成 DAG（有向无环图）。
3. **连线即工作流 + 局部重算**：修改上游某个角色图或提示词，自动标记下游受影响节点为 `stale`，支持单节点运行或从当前节点向下游局部级联重算，彻底告别推倒重来。
4. **打组复用（Group & Workflow Template）**：选中一组调优好的节点 `Ctrl+G` 打组，可一键保存为工作流模板，跨项目复用。
5. **双入口架构（Human Canvas + Agent/Skill Ready）**：人类在画布直接创作，内置 AI 导演副驾与外部 Agent 通过**同一套开放 Canvas API / Skill 协议**批量增删节点、连线、触发执行。

---

## 2. 界面布局（1:1 复刻 LibTV 工作台）

```text
┌─────────────────────────────────────────────────────────────────────────┐
│ 顶部栏：项目名 / 返回工作区 │ 撤销/重做 │ 运行选中/全部 │ 导出成片 │ 模型设置 │
├───┬─────────────────────────────────────────────────────────┬───────────┤
│左 │                                                         │ 右侧抽屉  │
│侧 │                                                         │ (可折叠)  │
│工 │                  无限画布（Vue Flow）                    │           │
│具 │   [Text] ──▶ [Image 角色参考] ──┐                        │ Tab 1:    │
│栏 │                                 ├──▶ [Video 分镜1]      │ 节点属性  │
│   │   [Script 分镜] ──▶ [Image 首帧] ┘         │            │ 与多版Takes│
│+文│                                           ▼            │           │
│+图│   [Audio 配音] ──────────────────────▶ [成片/时间线]     │ Tab 2:    │
│+视│                                                         │ AI 导演   │
│+音│                                                         │ (Copilot) │
│+剧│                                                         │           │
│组 │              ┌───────────────────────────┐              │           │
│库 │              │ 底部悬浮条：缩放/适配/小地图 │              │           │
└───┴──────────────┴───────────────────────────┴──────────────┴───────────┘
```

- **首页（工作区项目大厅）**：深色卡片网格展示项目列表 + 「新建空白画布」「从工作流模板新建」+ 顶部全局「模型配置 / 资产库 / 模板库」入口。
- **画布内快捷交互**：
  - 双击空白画布或右键弹出快捷节点菜单（添加 文本 / 图片 / 视频 / 音频 / 脚本）；
  - 节点悬浮快捷操作栏：运行（▶）、复制分支（裂变抽卡）、锁定资产、删除；
  - `Ctrl+G` 框选打组、`Ctrl+Z / Ctrl+Y` 撤销重做、`Delete` 删除选中节点与连线。

---

## 3. 五大核心节点规格

| 节点类型 | `node_type` | 输入端口（Handles） | 输出端口 | 核心参数与能力 |
| :--- | :--- | :--- | :--- | :--- |
| **文本节点** | `text` | `text_in`（上下文/上游文本） | `text_out` | 自由编辑 Prompt/剧情/旁白；支持调用 LLM 扩写、改写、翻译 |
| **图片节点** | `image` | `prompt_in`(text)、`ref_images`(image，支持多连线) | `image_out` | 支持本地上传或文生图/图生图（角色三视图、场景参考、首尾帧）；内置多版抽卡（Takes）切换与星标采用；支持一键「收录为项目资产」 |
| **视频节点** | `video` | `prompt_in`(text)、`first_frame`(image)、`last_frame`(image)、`ref_images`(image) | `video_out` | 支持多视频模型（Seedance / Kling / MiniMax / OpenAI 兼容 / 本地 FFmpeg 静态运镜兜底）；画幅（9:16/16:9/1:1）、时长、运镜、运动幅度；节点内直接播放 |
| **音频节点** | `audio` | `text_in`(text) | `audio_out` | 支持 TTS（内置 Edge TTS 免费可用 + 多厂商扩展）、本地上传 BGM/音效；音色、情绪、语速控制；节点内试听并输出精确时长 |
| **脚本节点** | `script` | `text_in`(text) | `shots_out`(script) | 影视/短剧分镜核心枢纽：输入故事梗概/小说，LLM 生成结构化分镜列表（镜号、景别、运镜、画面词、台词、时长）；支持**一键展开到画布**（批量生成下游 Image + Video + Audio 节点并自动连线） |
| **分组框** | `group` | — | — | 容器节点（`Ctrl+G`），支持折叠、命名、批量运行组内节点、另存为「工作流模板」 |

---

## 4. 后端核心架构

```text
backend/app/
├── main.py              # FastAPI 入口、DomainError 全局处理、/media 静态挂载
├── config.py            # Pydantic Settings（DB / SECRET_KEY / UPLOAD_DIR）
├── database.py          # SQLAlchemy 2 Engine & Session
├── models/              # Project, CanvasNode, CanvasEdge, NodeTake, Asset,
│                        # ProviderConfig, WorkflowTemplate, Job
├── schemas/             # Pydantic v2 请求/响应模型
├── api/v1/              # projects, canvas, nodes, jobs, providers, assets,
│                        # templates, copilot, exports
├── engine/
│   ├── dag.py           # 端口类型校验、环检测、拓扑排序、上游变更标脏（stale）
│   ├── executor.py      # 节点执行器注册表（Text/Image/Video/Audio/Script）
│   └── runner.py        # 异步后台任务执行器 + 进度更新
├── providers/
│   ├── base.py          # 统一抽象接口（TextProvider / ImageProvider / VideoProvider / AudioProvider）
│   ├── mock.py          # 内置 Mock 供应商（零外部 Key 可完整跑通全链路与测试）
│   ├── llm.py           # OpenAI 兼容 / Anthropic / DeepSeek / Qwen
│   ├── image.py         # OpenAI Images / 火山即梦 / Flux 兼容协议
│   ├── video.py         # Seedance / Kling / MiniMax 兼容协议 + FFmpeg 兜底引擎
│   └── audio.py         # Edge TTS + OpenAI TTS
├── services/            # 领域 Service + StorageService + ExportService(MP4/剪映草稿) + UnitOfWork
└── utils/               # security.py (Fernet 加密), logger.py
```

### 关键数据表（干净、零历史包袱）
1. `projects`：项目元数据（id, name, description, cover_url, viewport JSON, created_at, updated_at）
2. `canvas_nodes`：画布节点（id, project_id, node_type, title, position_x, position_y, width, height, parent_group_id, config JSON, output JSON, status, selected_take_id）
3. `canvas_edges`：节点连线（id, project_id, source_node_id, source_handle, target_node_id, target_handle, data_type）
4. `node_takes`：节点多版本生成产物（id, node_id, media_type, content_text?, file_url?, thumbnail_url?, meta JSON, duration_ms?, is_selected, created_at）
5. `assets`：项目/全局可复用资产库（id, project_id?, asset_type[character/scene/prop/audio], name, description, visual_anchor, file_url, extra JSON）
6. `provider_configs`：多模态模型配置（id, name, category[text/image/video/audio], provider, model_name, base_url, api_key[Fernet 加密], is_default）
7. `workflow_templates`：可复用工作流模板（id, name, description, category, graph_snapshot JSON, cover_url）
8. `jobs`：异步任务状态表（id, project_id, node_id?, job_type, status, progress, error_message, result JSON, started_at, finished_at）
