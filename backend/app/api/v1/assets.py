"""资产库 API 路由（含文件上传）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_session, get_storage
from app.config import settings
from app.schemas.asset import AssetCreate, AssetRead, AssetUpdate, AssetUploadResponse
from app.schemas.common import MessageResponse, PageMeta, PageResponse
from app.services.asset_service import AssetService
from app.services.exceptions import ValidationError
from app.services.storage_service import StorageService

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("", response_model=PageResponse[AssetRead], summary="资产列表")
def list_assets(
    project_id: str | None = Query(default=None),
    asset_type: str | None = Query(default=None, description="character/scene/prop/audio"),
    keyword: str | None = Query(default=None),
    include_global: bool = Query(default=True, description="是否包含全局资产"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_session),
    storage: StorageService = Depends(get_storage),
) -> PageResponse[AssetRead]:
    service = AssetService(db, storage)
    assets, total = service.list_assets(
        project_id=project_id,
        asset_type=asset_type,
        keyword=keyword,
        include_global=include_global,
        limit=limit,
        offset=offset,
    )
    return PageResponse[AssetRead](
        items=[AssetRead.model_validate(a) for a in assets],
        meta=PageMeta(total=total, limit=limit, offset=offset),
    )


@router.post(
    "",
    response_model=AssetRead,
    status_code=status.HTTP_201_CREATED,
    summary="新建资产",
)
def create_asset(payload: AssetCreate, db: Session = Depends(get_session)) -> AssetRead:
    asset = AssetService(db).create_asset(payload.model_dump())
    return AssetRead.model_validate(asset)


@router.post(
    "/upload",
    response_model=AssetUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="上传素材文件（可选同时创建资产）",
)
def upload_asset(
    file: UploadFile = File(..., description="待上传文件"),
    project_id: str | None = Form(default=None),
    asset_type: str | None = Form(default=None, description="填写则同时创建资产记录"),
    name: str | None = Form(default=None),
    description: str | None = Form(default=None),
    visual_anchor: str | None = Form(
        default=None, description="视觉锚点（跨镜头一致性描述），v1.1 新增"
    ),
    db: Session = Depends(get_session),
    storage: StorageService = Depends(get_storage),
) -> AssetUploadResponse:
    """接收上传文件并落盘，返回 `/media/...` 访问地址。

    使用同步 `def`（FastAPI 自动放入线程池），避免同步磁盘 IO 阻塞事件循环。
    """
    content = file.file.read()
    if len(content) > settings.max_upload_size_bytes:
        raise ValidationError(f"文件超过大小上限 {settings.max_upload_size_mb}MB")

    service = AssetService(db, storage)
    result = service.upload_bytes(
        content,
        file.filename or "upload.bin",
        content_type=file.content_type,
        project_id=project_id,
        asset_type=asset_type,
        name=name,
        description=description,
        visual_anchor=visual_anchor,
    )
    asset = result.pop("asset", None)
    return AssetUploadResponse(
        **result,
        asset=AssetRead.model_validate(asset) if asset is not None else None,
    )


@router.get("/{asset_id}", response_model=AssetRead, summary="资产详情")
def get_asset(asset_id: str, db: Session = Depends(get_session)) -> AssetRead:
    return AssetRead.model_validate(AssetService(db).get_asset(asset_id))


@router.patch("/{asset_id}", response_model=AssetRead, summary="更新资产")
def update_asset(
    asset_id: str, payload: AssetUpdate, db: Session = Depends(get_session)
) -> AssetRead:
    changes = payload.model_dump(exclude_unset=True)
    asset = AssetService(db).update_asset(asset_id, changes)
    return AssetRead.model_validate(asset)


@router.delete("/{asset_id}", response_model=MessageResponse, summary="删除资产")
def delete_asset(
    asset_id: str,
    delete_file: bool = Query(default=False, description="是否同时删除磁盘文件"),
    db: Session = Depends(get_session),
    storage: StorageService = Depends(get_storage),
) -> MessageResponse:
    AssetService(db, storage).delete_asset(asset_id, delete_file=delete_file)
    return MessageResponse(message="资产已删除")
