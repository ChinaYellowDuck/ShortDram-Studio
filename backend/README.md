# ShortDram Studio v1.0 — 后端

FastAPI + SQLAlchemy 2 + Alembic 的干净底盘，为「无限画布 AI 视频创作平台」提供数据与接口支撑。

## 快速开始

```bash
cd backend

# 1) 创建虚拟环境（Python 3.11+）
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux

# 2) 安装依赖
pip install -e ".[dev]"

# 3) 配置环境变量
copy .env.example .env          # Windows
# cp .env.example .env          # macOS / Linux

# 4) 执行数据库迁移
alembic upgrade head

# 5) 启动开发服务
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

启动后：

- API 文档：<http://127.0.0.1:8000/api/docs>
- 健康检查：<http://127.0.0.1:8000/api/v1/health>

## 目录结构

```text
backend/
├── app/
│   ├── main.py                 # FastAPI 入口 + DomainError 全局处理 + /media 挂载
│   ├── config.py               # Pydantic Settings
│   ├── database.py             # SQLAlchemy 2 Engine / Session
│   ├── models/                 # 8 张核心表 ORM
│   ├── schemas/                # Pydantic v2 请求/响应
│   ├── api/v1/                 # projects / providers / assets / health
│   ├── services/               # 领域 Service + UnitOfWork + StorageService
│   └── utils/                  # Fernet 加密、loguru 日志
├── alembic/                    # 迁移环境与 0001_initial_v1_schema
├── tests/                      # pytest（安全 / 存储 / UoW / 模型迁移 / API）
└── scripts/                    # 冒烟验证脚本
```

## 验收门禁

```bash
ruff check app tests
pytest
alembic upgrade head && alembic downgrade base && alembic upgrade head
```

## 核心约定

- **分层**：`api` 只做参数校验与依赖注入，业务逻辑在 `services`，领域规则在 `engine`（后续 M2/M3）。
- **异常**：Service 层只抛 `DomainError` 子类（`NotFoundError` / `ValidationError` / `ConflictError` / `UpstreamError`），由 `main.py` 统一转 HTTP。
- **事务**：多步写入统一走 `unit_of_work(db)`，子方法 `flush()`，顶层 `commit()`/`rollback()`。
- **凭证**：供应商 API Key 以 Fernet 密文（`enc:v1:` 前缀）落库，响应永远脱敏（`******1234`）。
- **存储**：`StorageService` 对全部相对路径做穿越校验，越界即拒绝。
- **并发**：涉及同步 DB/HTTP 的路由一律使用普通 `def`（FastAPI 自动放入线程池）。

## 已交付接口（Milestone 1）

| 方法 | 路径 | 说明 |
| :--- | :--- | :--- |
| GET | `/api/v1/health` | 健康检查 |
| GET / POST | `/api/v1/projects` | 项目列表 / 新建 |
| GET / PATCH / DELETE | `/api/v1/projects/{id}` | 详情 / 更新（重命名）/ 删除 |
| PUT | `/api/v1/projects/{id}/viewport` | 保存画布视口 |
| GET | `/api/v1/providers/catalog` | 内置供应商目录 |
| GET / POST | `/api/v1/providers` | 模型配置列表 / 新建 |
| GET / PATCH / DELETE | `/api/v1/providers/{id}` | 详情 / 更新 / 删除 |
| POST | `/api/v1/providers/{id}/default` | 设为该类别默认 |
| POST | `/api/v1/providers/seed-mock` | 初始化四类 mock 默认配置 |
| GET / POST | `/api/v1/assets` | 资产列表 / 新建 |
| GET / PATCH / DELETE | `/api/v1/assets/{id}` | 详情 / 更新 / 删除 |
| POST | `/api/v1/assets/upload` | 上传素材文件（可选同时建资产） |

## 冒烟脚本

```bash
# 后端全链路（需先启动服务）
python scripts/smoke_v1.py http://127.0.0.1:8000

# 前端 dev server + /api 与 /media 代理
python scripts/smoke_frontend.py http://127.0.0.1:5173
```
