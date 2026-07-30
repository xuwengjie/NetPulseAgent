from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.backoffice.deps import get_current_admin
from app.db.session import get_db
from app.exceptions.http_exceptions import APIException
from app.models.admin import Admin
from app.schemas.backoffice.diagnosis import BackofficeDiagnosisTaskResponse
from app.schemas.paginator import Paginator
from app.schemas.response import ApiResponse
from app.services.backoffice.diagnosis import backoffice_diagnosis_service

router = APIRouter()


@router.get("/tasks")
async def list_diagnosis_tasks(
    page: int = 1,
    per_page: int = 10,
    status: str = None,
    overall_status: str = None,
    target_url: str = None,
    docker_service: str = None,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    """后台查询全部诊断任务"""
    query = await backoffice_diagnosis_service.get_tasks_query(
        status=status,
        overall_status=overall_status,
        target_url=target_url,
        docker_service=docker_service,
    )
    paginator = Paginator(query, db)
    result = await paginator.paginate(page, per_page)
    result = result.map(BackofficeDiagnosisTaskResponse)

    return result.response()


@router.get("/tasks/{task_id}", response_model=BackofficeDiagnosisTaskResponse)
async def get_diagnosis_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    """后台获取诊断任务详情"""
    result = await backoffice_diagnosis_service.get_task(db, task_id)
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="Diagnosis task not found",
        )

    return ApiResponse.success(data=result)


@router.get("/statistics")
async def get_diagnosis_statistics(
    db: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    """后台获取诊断任务统计"""
    result = await backoffice_diagnosis_service.get_statistics(db)

    return ApiResponse.success(data=result)
