# ShortDram Studio v1.0（LibTV 1:1 复刻）— 工程规范与架构记忆

本文件为 `v1.0` 分支的唯一工程规范，所有参与开发的工人 Agent 必须严格遵守。

---

## 0. 产品定位（1:1 复刻 LibTV）

ShortDram Studio v1.0 从零构建，目标是 **1:1 复刻 LibTV（LiblibAI）的专业 AI 视频无限画布创作平台**（详见 `docs/v1-libtv-spec.md` 与 `docs/v1-task-board.md`）：

- **无限画布即主战场**：深色专业创作界面（Dark Studio UI），一切创作围绕 2D 无限画布展开，**不做**繁琐的多步骤表单向导或强制前置 Agent 配置页。
- **五大核心基础节点**：`text`（文本）、`image`（图片）、`video`（视频）、`audio`（音频）、`script`（脚本/分镜枢纽），支持自由增删、拖拽连线、打组（`Ctrl+G`）与工作流模板复用。
- **连线即 DAG 工作流**：类型化端口校验 + 环检测；上游改动自动标脏下游，支持单节点运行与局部子树重算。
- **双入口架构（Human + Agent/Skill）**：人类在画布直接操作，内置 AI 导演（Copilot）与外部 Agent 通过同一套 Canvas API / Skill 接口操作画布。

---

## 1. 技术栈与目录结构

- **后端（`backend/`）**：Python 3.11+、FastAPI、SQLAlchemy 2.x + Alembic、Pydantic v2、httpx、cryptography(Fernet)、FFmpeg、Pytest、Ruff
- **前端（`frontend/`）**：Vue 3.5 + TypeScript + Vite 7 + Pinia + Vue Router 4 + Element Plus（Dark 主题）+ `@vue-flow/core`（无限画布引擎）
- **规划文档（`docs/`）**：`docs/v1-libtv-spec.md`（产品架构设计）、`docs/v1-task-board.md`（包工头施工任务板）

### 强制验收门禁（每次交工必跑）

```bash
# 后端检查与测试
cd backend && ruff check app tests
cd backend && pytest

# 前端类型检查与构建
cd frontend && npm run build
```

---

## 2. 后端工程约束

1. **严格分层**：
   - `app/api/v1/`：仅做 HTTP 参数校验、依赖注入与调用 Service，单函数保持精简，禁止写复杂业务编排或数据库事务。
   - `app/services/`：单一职责，单文件建议 ≤ 400 行；**禁止**在 Service 中 `raise fastapi.HTTPException`，统一抛出 `DomainError` 子类（`NotFoundError` / `ValidationError` / `ConflictError` / `UpstreamError`），由 `app/main.py` 全局处理器转 HTTP。
   - `app/engine/`：纯领域核心（DAG 拓扑校验、标脏传播、节点执行器注册表、异步任务调度），不依赖 FastAPI。
   - `app/providers/`：多模态模型适配层（`llm` / `image` / `video` / `audio`），统一接口 + 内置 `mock` 供应商保证无 Key 也能全链路跑通与单测。
2. **事务边界（Unit of Work）**：多步写入使用 `unit_of_work(db)`，子方法 `flush()`，顶层统一 `commit()` / 异常 `rollback()`。
3. **并发安全**：在未全面迁移 `AsyncSession` 前，涉及同步 DB/HTTP 的路由一律使用普通 `def`（避免阻塞 asyncio 事件循环）；所有生图/生视频/TTS/导出必须走异步 `Job` + 后台执行，禁止同步 HTTP 干等。
4. **凭证安全**：所有供应商 API Key 在数据库必须经 Fernet（`enc:v1:` 前缀）加密落盘，API 响应永远脱敏。
5. **数据库迁移**：表结构变更统一通过 Alembic 迁移脚本管理，确保 SQLite 与 PostgreSQL 均可 `upgrade` / `downgrade`。

---

## 3. 前端工程约束

1. **视觉风格**：统一深色专业创作工具风格（Dark Studio UI，类 LibTV），禁止退回普通后台管理系统表格风格。
2. **组件拆分**：单文件建议 ≤ 400 行；五类画布节点独立封装在 `src/components/canvas/nodes/`，画布交互逻辑抽离到 `src/composables/` 与 `src/stores/canvas.ts`。
3. **类型与 API 模块化**：按领域拆分 `src/api/*.ts` 与 `src/types/*.ts`，禁止堆砌巨型单文件。
4. **Windows 开发兼容**：`vite.config.ts` 中 `server.watch.ignored` 必须排除 `**/*.tmpdir*/**` 与 `**/*.tmp`。

---

## 4. 交付与汇报规范

- 按 `docs/v1-task-board.md` 的工单逐项施工，完成后勾选对应 checkbox，并提交粒度清晰的 Git Commit。
- 交工汇报必须如实给出：`ruff check`、`pytest`、`npm run build` 的实测结果，以及本工单新增/修改的关键文件路径。
