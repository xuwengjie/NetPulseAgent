from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db, transaction
from app.exceptions.http_exceptions import APIException
from app.schemas.client.diagnosis import DiagnosisTaskCreate, DiagnosisTaskResponse
from app.schemas.paginator import Paginator
from app.schemas.response import ApiResponse
from app.services.client.diagnosis import diagnosis_service
from app.services.common.report_export import (
    build_diagnosis_markdown,
    build_export_filename,
)

router = APIRouter()


@router.post("/tasks", response_model=DiagnosisTaskResponse)
async def create_diagnosis_task(
    task_data: DiagnosisTaskCreate,
    db: AsyncSession = Depends(get_db),
):
    """创建一次网络故障诊断任务"""
    try:
        async with transaction(db):
            result = await diagnosis_service.create_task(db, task_data)
            return ApiResponse.success(data=result)
    except ValueError as exc:
        raise APIException(
            status_code=status.HTTP_400_BAD_REQUEST,
            message=str(exc),
        )


@router.get("/tasks/{task_id}/export")
async def export_diagnosis_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
):
    """导出诊断任务 Markdown 报告"""
    diagnosis_task = await diagnosis_service.get_task_model(db, task_id)
    if not diagnosis_task:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="Diagnosis task not found",
        )

    filename = build_export_filename(task_id)
    markdown = build_diagnosis_markdown(diagnosis_task)
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/tasks/{task_id}", response_model=DiagnosisTaskResponse)
async def get_diagnosis_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
):
    """获取诊断任务详情"""
    result = await diagnosis_service.get_task(db, task_id)
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="Diagnosis task not found",
        )

    return ApiResponse.success(data=result)


@router.get("/tasks")
async def list_diagnosis_tasks(
    page: int = 1,
    per_page: int = 10,
    status: str = None,
    overall_status: str = None,
    target_url: str = None,
    db: AsyncSession = Depends(get_db),
):
    """查询诊断任务列表"""
    query = await diagnosis_service.get_tasks_query(
        status=status,
        overall_status=overall_status,
        target_url=target_url,
    )
    paginator = Paginator(query, db)
    result = await paginator.paginate(page, per_page)
    result = result.map(DiagnosisTaskResponse)

    return result.response()
