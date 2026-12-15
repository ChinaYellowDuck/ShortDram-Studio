# ShortDram Studio

> 🎬 基于**无限画布 + 五大节点 DAG 工作流 + AI 导演双入口**的专业 AI 短剧与视频创作平台

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Version](https://img.shields.io/badge/version-v1.1-7c5cff.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-005571?logo=fastapi)
![Vue](https://img.shields.io/badge/Vue-3.5-4FC08D?logo=vuedotjs)
![TypeScript](https://img.shields.io/badge/TypeScript-5.x-3178C6?logo=typescript)

ShortDram Studio 抛弃了传统“对话抽盲盒”与繁琐表单向导，将短剧与 AI 视频制作的全部要素抽象为 **2D 无限画布上的五大基础节点**，通过连线组成可控、可局部重算的 DAG 工作流，打通从 **小说导入 → 短剧剧本 → 人物/场景资产定妆 → 分镜脚本 → 首尾帧生图 → 图生视频 → AI 配音 → 成片 MP4 / 剪映草稿导出** 的完整工业化链路。

![ShortDram Studio 无限画布工作台（暗色模式）](docs/images/canvas-dark.jpg)

---

## 🖼️ 界面预览

| 亮色模式 & 画布资产库 | 多轨时间线 & 成片 / 剪映草稿导出 |
| :---: | :---: |
| ![亮色模式与画布资产库](docs/images/canvas-light-assets.jpg) | ![成片导出与多轨时间线](docs/images/export-timeline.jpg) |
| 支持暗色 / 亮色 / 跟随系统无缝切换，左侧资产抽屉拖拽入画布并保持角色跨镜一致 | 视频轨 / 配音轨 / 字幕轨粗剪预览，一键导出 MP4 或剪映草稿 ZIP |

---

## ✨ 核心特性

### 1. 无限画布与五大核心节点（Infinite Canvas + DAG）
- **专业双主题 Studio UI**：支持 **暗色 / 亮色 / 跟随系统** 无缝切换（首屏防闪烁 + 持久化）。
- **五大基础节点 + 分组容器**：
  - **文本节点（Text）**：支持原文直出（`passthrough`）、小说转剧本（`novel_to_script`）、提炼人物提示词（`extract_characters`）、提炼资产提示词（`extract_assets`）、扩写/改写/翻译，支持导入本地 `.txt / .md` 小说。
  - **图片节点（Image）**：支持本地上传、文生图、多图参考（`ref_images` 多入边）、多版抽卡（Takes）星标采用与一键收录为项目资产。
  - **视频节点（Video）**：支持首帧（`first_frame`）、尾帧（`last_frame`）、角色参考图与提示词驱动；内置 `<video>` 节点内播、画幅（`9:16 / 16:9 / 1:1`）、时长、6 种运镜参数与多 Take 切换。
  - **音频节点（Audio）**：支持 TTS 配音（Edge TTS / OpenAI TTS）与本地上传，节点内试听并回读精确时长。
  - **脚本节点（Script）**：输出带出场角色、场景、景别、运镜、画面词、台词与时长的结构化分镜列表，支持**一键展开铺画布**（自动按角色/场景名将画布已有定妆图连入分镜首帧 `ref_images`）。
  - **分组框（Group）**：支持 `Ctrl+G` 框选打组、折叠、解组与另存为可复用工作流模板。
- **DAG 引擎与局部重算**：类型化端口校验、环检测、拓扑排序；上游节点变更自动标脏下游（`stale`），支持单节点运行与局部子树级联重算，支持撤销/重做（`Ctrl+Z / Ctrl+Y`）。

### 2. 小说改编短剧全链路
- 内置 **「小说改编短剧全流程」** 工作流模板，一键搭好：
  `小说原文 → AI 改编短剧剧本 → 并行提炼人物提示词 / 场景道具资产提示词 / 结构化分镜脚本`。
- 人物/资产提示词节点支持 **一键展开为画布生图节点**（可选同步创建资产库草稿），再由分镜展开自动连线引用，保证跨镜头角色与场景一致性。

### 3. 画布资产库闭环
- **画布左侧可折叠资产抽屉**：按 `角色 / 场景 / 道具 / 音频` 分类筛选、上传、编辑视觉锚点（`visual_anchor`）、点击放入或**直接拖拽到画布精确坐标**（开箱自带选中产物，可直接连线下游）。
- **视觉锚点透传**：下游生图与生视频节点自动聚合引用资产的 `visual_anchor` 注入提示词。
- **全局资产库（`/assets`）**：统一管理项目级与跨项目全局复用资产。

### 4. AI 导演双入口与工作流模板
- **Human Canvas + Agent Skill 双入口**：画布右侧「AI 导演」通过标准画布 Skill（`inspect_board` / `batch_create_nodes` / `connect_nodes` / `run_nodes` / `instantiate_asset`）与人类平等操作同一张画布，自动感知并优先复用项目已有资产，支持仅预览计划与一键执行。
- **工作流模板库**：支持将选中分组或整张画布保存为模板，内置 3 套开箱模板（角色三视图定妆流、四镜头短剧分镜生视频流、小说改编短剧全流程）。

### 5. 多模态模型聚合与零 Key 离线跑通
- 统一多模态 Provider 适配层（API Key 经 Fernet `enc:v1:` 加密落盘，接口响应永远脱敏）：
  - **文本（LLM）**：OpenAI 兼容（GPT / DeepSeek / Qwen / MiniMax）、Anthropic
  - **生图（Image）**：OpenAI Images / 火山即梦兼容协议
  - **视频（Video）**：Seedance（火山 Ark）/ Kling / MiniMax + **本地 `imageio-ffmpeg` Ken Burns 运镜渲染引擎**
  - **音频（Audio）**：Edge TTS / OpenAI TTS
- **内置完整 Mock 供应商**：无需配置任何外部 API Key，也能生成真实可解析的 PNG、WAV 与 MP4，完整体验端到端所有功能。

### 6. 成片交付（MP4 + 剪映草稿）
- 画布顶栏「导出成片」抽屉支持视频轨/音频轨拖拽排序、内嵌粗剪预览与画幅切换：
  - **导出 MP4**：FFmpeg 自动拼接视频片段 + 多音轨混音 + SRT 字幕烧录；
  - **导出剪映草稿（Jianying Draft ZIP）**：生成标准 `draft_content.json`、`draft_meta_info.json` 与分类素材包，直接导入剪映精剪。

---

## 🏗️ 技术栈与目录结构

| 层级 | 技术栈 |
| :--- | :--- |
| **后端** | Python 3.11+、FastAPI、SQLAlchemy 2.x + Alembic、Pydantic v2、httpx、cryptography (Fernet)、imageio-ffmpeg、Pytest、Ruff |
| **前端** | Vue 3.5、TypeScript、Vite 7、Pinia、Vue Router 4、Element Plus（Dark/Light 双主题）、`@vue-flow/core` |

```text
ShortDram-Studio/
├── backend/                     # FastAPI 后端
│   ├── app/
│   │   ├── api/v1/              # projects / canvas / node_run / jobs / providers / assets / templates / copilot / exports
│   │   ├── engine/              # DAG 校验、异步线程池 Runner、五大节点执行器
│   │   ├── providers/           # 多模态模型适配层（mock / llm / image / video / audio）
│   │   ├── services/            # 领域 Service、StorageService、UnitOfWork、Export/Jianying
│   │   ├── models/              # SQLAlchemy 2 ORM（8 张核心表）
│   │   ├── schemas/             # Pydantic v2 Schema
│   │   └── utils/               # Fernet 加密与日志
│   ├── alembic/                 # 数据库迁移
│   └── tests/                   # 721 个 pytest 自动化测试
├── frontend/                    # Vue 3 + Vue Flow 前端
│   └── src/
│       ├── views/               # HomeView / CanvasView / AssetsView / ProvidersView
│       ├── components/          # canvas（含 6 类节点与抽屉）/ asset / provider / project / layout / common
│       ├── composables/         # 画布交互、撤销重做、防抖同步、Job 轮询、主题色与拖拽
│       ├── stores/              # canvas / projects / assets / providers / theme
│       ├── api/ & types/        # 按领域拆分的接口与类型定义
│       └── styles/              # tokens.css（暗/亮令牌）+ element-dark/light.css
├── docs/                        # 架构设计规范与任务板
├── dev.ps1 / dev.sh             # 一键启动开发脚本
└── AGENTS.md                    # 工程规范与架构记忆
```

---

## 🚀 快速开始

### 环境要求
- Python >= 3.11
- Node.js >= 18

### 1. 首次安装依赖

```bash
# 后端
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
alembic upgrade head

# 前端
cd ../frontend
npm install
```

### 2. 启动开发服务

**Windows（推荐开两个终端窗口）**：
```powershell
# 终端 1：启动后端（首次可加 -Migrate）
.\dev.ps1 -Backend -Migrate

# 终端 2：启动前端
.\dev.ps1 -Frontend
```

**macOS / Linux**：
```bash
./dev.sh --backend --migrate
./dev.sh --frontend
```

启动后访问：
- **无限画布工作台**：<http://127.0.0.1:5173>
- **后端 OpenAPI 文档**：<http://127.0.0.1:8000/api/docs>

> 零 Key 快速体验：启动后直接新建项目 → 点击顶栏「模板库」套用「小说改编短剧全流程」→ 粘贴小说并运行即可完整体验全流程。如需接入真实大模型/生图/视频服务，前往顶栏「模型配置」添加对应供应商与 API Key。

---

## 🧪 质量门禁与测试

```bash
# 后端代码检查与单测
cd backend && ruff check app tests
cd backend && pytest

# 前端类型检查与构建
cd frontend && npm run build
```

---

## 📄 许可证

本项目基于 [MIT License](LICENSE) 开源。
