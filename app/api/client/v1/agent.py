from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db, transaction
from app.exceptions.http_exceptions import APIException
from app.schemas.client.agent import AgentMessageCreate, AgentSessionCreate
from app.schemas.paginator import Paginator
from app.schemas.response import ApiResponse
from app.services.client.agent import agent_service

router = APIRouter()


@router.post("/sessions")
async def create_agent_session(
    payload: AgentSessionCreate,
    db: AsyncSession = Depends(get_db),
):
    async with transaction(db):
        result = await agent_service.create_session(db, payload)
        return ApiResponse.success(data=result)


@router.post("/sessions/{session_id}/messages")
async def continue_agent_session(
    session_id: int,
    payload: AgentMessageCreate,
    db: AsyncSession = Depends(get_db),
):
    async with transaction(db):
        result = await agent_service.continue_session(db, session_id, payload.message)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Agent session not found",
            )
        return ApiResponse.success(data=result)


@router.get("/sessions/{session_id}")
async def get_agent_session(
    session_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await agent_service.get_session_detail(db, session_id)
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="Agent session not found",
        )
    return ApiResponse.success(data=result)


@router.get("/sessions")
async def list_agent_sessions(
    page: int = 1,
    per_page: int = 10,
    db: AsyncSession = Depends(get_db),
):
    query = await agent_service.get_sessions_query()
    paginator = Paginator(query, db)
    result = await paginator.paginate(page, per_page)
    return result.response()
