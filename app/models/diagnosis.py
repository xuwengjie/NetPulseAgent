from sqlalchemy import JSON, Column, Integer, String, Text

from .base import BaseModel


class DiagnosisTask(BaseModel):
    __tablename__ = "diagnosis_tasks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    target_url = Column(String(2048), nullable=False, index=True)
    host = Column(String(255), nullable=False, index=True)
    port = Column(Integer, nullable=False)
    docker_service = Column(String(255), nullable=True, index=True)
    monitor_target_id = Column(Integer, nullable=True, index=True)
    status = Column(String(50), nullable=False, default="pending", index=True)
    overall_status = Column(String(50), nullable=False, default="unknown", index=True)
    summary = Column(String(500), nullable=True)
    agent_report = Column(Text, nullable=True)
    raw_results = Column(JSON, nullable=False, default=list)
    error_message = Column(Text, nullable=True)
