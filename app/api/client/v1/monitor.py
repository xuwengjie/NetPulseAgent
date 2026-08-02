from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db, transaction
from app.exceptions.http_exceptions import APIException
from app.schemas.client.monitor import (
    MonitorTargetCreate,
    MonitorTargetResponse,
    MonitorTargetUpdate,
    MonitorTrendResponse,
)
from app.schemas.paginator import Paginator
from app.schemas.response import ApiResponse
from app.services.client.monitor import monitor_target_service

router = APIRouter()


@router.post("", response_model=MonitorTargetResponse)
async def create_monitor_target(
    target_data: MonitorTargetCreate,
    db: AsyncSession = Depends(get_db),
):
    """创建巡检目标"""
    try:
        async with transaction(db):
            result = await monitor_target_service.create_target(db, target_data)
            return ApiResponse.success(data=result)
    except ValueError as exc:
        raise APIException(status_code=status.HTTP_400_BAD_REQUEST, message=str(exc))


@router.get("/statistics")
async def get_monitor_statistics(db: AsyncSession = Depends(get_db)):
    """获取巡检目标统计"""
    result = await monitor_target_service.get_statistics(db)
    return ApiResponse.success(data=result)


@router.get("/trends", response_model=MonitorTrendResponse)
async def get_monitor_trends(
    hours: int = Query(24, ge=1, le=168),
    include_deleted: bool = False,
    db: AsyncSession = Depends(get_db),
):
    """获取巡检异常趋势统计"""
    result = await monitor_target_service.get_trends(
        db,
        hours=hours,
        include_deleted=include_deleted,
    )
    return ApiResponse.success(data=result)


@router.get("")
async def list_monitor_targets(
    page: int = 1,
    per_page: int = 10,
    enabled: bool | None = None,
    last_status: str | None = None,
    name: str | None = None,
    include_deleted: bool = False,
    db: AsyncSession = Depends(get_db),
):
    """查询巡检目标列表"""
    query = await monitor_target_service.get_targets_query(
        enabled=enabled,
        last_status=last_status,
        name=name,
        include_deleted=include_deleted,
    )
    paginator = Paginator(query, db)
    result = await paginator.paginate(page, per_page)
    result = result.map(MonitorTargetResponse)
    return result.response()


@router.get("/{target_id}/history")
async def get_monitor_target_history(
    target_id: int,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """获取单个巡检目标的诊断历史"""
    result = await monitor_target_service.get_target_history(
        db,
        target_id,
        limit=limit,
    )
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="Monitor target not found",
        )
    return ApiResponse.success(data=result)


@router.get("/{target_id}", response_model=MonitorTargetResponse)
async def get_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """获取巡检目标详情"""
    result = await monitor_target_service.get_target(db, target_id)
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="Monitor target not found",
        )
    return ApiResponse.success(data=result)


@router.put("/{target_id}", response_model=MonitorTargetResponse)
async def update_monitor_target(
    target_id: int,
    target_data: MonitorTargetUpdate,
    db: AsyncSession = Depends(get_db),
):
    """更新巡检目标"""
    try:
        async with transaction(db):
            result = await monitor_target_service.update_target(
                db,
                target_id,
                target_data,
            )
            if not result:
                raise APIException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    message="Monitor target not found",
                )
            return ApiResponse.success(data=result)
    except ValueError as exc:
        raise APIException(status_code=status.HTTP_400_BAD_REQUEST, message=str(exc))


@router.delete("/{target_id}")
async def delete_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """删除巡检目标"""
    async with transaction(db):
        deleted = await monitor_target_service.delete_target(db, target_id)
        if not deleted:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Monitor target not found",
            )
        return ApiResponse.success(data={"deleted": True, "archived": True})


@router.post("/{target_id}/restore", response_model=MonitorTargetResponse)
async def restore_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """恢复已归档巡检目标"""
    async with transaction(db):
        result = await monitor_target_service.restore_target(db, target_id)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Monitor target not found",
            )
        return ApiResponse.success(data=result)


@router.post("/{target_id}/run")
async def run_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """手动运行巡检目标"""
    async with transaction(db):
        result = await monitor_target_service.run_target(db, target_id)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Monitor target not found",
            )
        return ApiResponse.success(data=result)


@router.post("/{target_id}/enable", response_model=MonitorTargetResponse)
async def enable_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """启用巡检目标"""
    async with transaction(db):
        result = await monitor_target_service.set_enabled(db, target_id, True)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Monitor target not found",
            )
        return ApiResponse.success(data=result)


@router.post("/{target_id}/disable", response_model=MonitorTargetResponse)
async def disable_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """停用巡检目标"""
    async with transaction(db):
        result = await monitor_target_service.set_enabled(db, target_id, False)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Monitor target not found",
            )
        return ApiResponse.success(data=result)
