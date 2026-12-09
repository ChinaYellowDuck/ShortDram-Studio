"""FastAPI 应用入口。

- 注册 `DomainError` 全局异常处理器（Service 层不感知 HTTP）；
- 挂载 `/media` 静态目录（上传素材访问）；
- 开发环境自动确保四类 mock 默认模型配置存在，保证零 Key 可跑通全链路。
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.config import settings
from app.services.exceptions import DomainError
from app.utils.logger import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ANN201, ARG001
    """应用启动/关闭钩子。"""
    setup_logging()
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    logger.info("{} v{} 启动（env={}）", settings.app_name, settings.app_version, settings.app_env)
    yield
    logger.info("{} 已关闭", settings.app_name)


def create_app() -> FastAPI:
    """工厂函数，便于测试覆盖配置。"""
    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        description="无限画布 AI 视频创作平台 —— 五大节点 DAG 工作流后端",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    _register_exception_handlers(app)

    app.include_router(api_router, prefix=settings.api_v1_prefix)

    # 上传目录静态挂载（不存在时先创建，避免 StaticFiles 启动报错）
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    app.mount(
        settings.media_url_prefix,
        StaticFiles(directory=str(settings.upload_path)),
        name="media",
    )
    return app


def _register_exception_handlers(app: FastAPI) -> None:
    """集中注册全局异常处理器。"""

    @app.exception_handler(DomainError)
    def _handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:  # noqa: ARG001
        logger.info("领域异常 {}：{}", exc.code, exc.message)
        return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

    @app.exception_handler(RequestValidationError)
    def _handle_validation_error(
        request: Request, exc: RequestValidationError  # noqa: ARG001
    ) -> JSONResponse:
        # exc.errors() 的 ctx 可能带 ValueError 实例，无法直接 JSON 序列化，需要清洗
        details = []
        for error in exc.errors():
            item = {k: v for k, v in error.items() if k != "ctx"}
            if "ctx" in error:
                item["ctx"] = {
                    k: (str(v) if isinstance(v, Exception) else v)
                    for k, v in error["ctx"].items()
                }
            details.append(item)
        return JSONResponse(
            status_code=422,
            content={
                "code": "validation_error",
                "message": "请求参数校验失败",
                "details": {"errors": details},
            },
        )

    @app.exception_handler(StarletteHTTPException)
    def _handle_http_exception(
        request: Request, exc: StarletteHTTPException  # noqa: ARG001
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": "http_error", "message": str(exc.detail)},
        )

    @app.exception_handler(IntegrityError)
    def _handle_integrity_error(
        request: Request, exc: IntegrityError  # noqa: ARG001
    ) -> JSONResponse:
        logger.warning("数据库约束冲突：{}", exc)
        return JSONResponse(
            status_code=409,
            content={"code": "conflict", "message": "数据冲突，请检查唯一性约束"},
        )

    @app.exception_handler(SQLAlchemyError)
    def _handle_db_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:  # noqa: ARG001
        logger.exception("数据库异常：{}", exc)
        return JSONResponse(
            status_code=500,
            content={"code": "database_error", "message": "数据库异常，请稍后重试"},
        )


app = create_app()


__all__ = ["app", "create_app"]
