from typing import Optional

from app.schemas.base import BaseSchema
from app.schemas.client.diagnosis import DiagnosisTaskResponse


class BackofficeDiagnosisTaskFilter(BaseSchema):
    status: Optional[str] = None
    overall_status: Optional[str] = None
    target_url: Optional[str] = None
    docker_service: Optional[str] = None


class BackofficeDiagnosisTaskResponse(DiagnosisTaskResponse):
    pass
