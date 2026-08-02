from sqlalchemy import Boolean, Column, Integer, String, TIMESTAMP

from .base import BaseModel


class MonitorTarget(BaseModel):
    __tablename__ = "monitor_targets"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(100), nullable=False, index=True)
    target_url = Column(String(2048), nullable=False, index=True)
    docker_service = Column(String(255), nullable=True, index=True)
    enabled = Column(Boolean, nullable=False, default=True, index=True)
    interval_seconds = Column(Integer, nullable=False, default=300)
    last_checked_at = Column(TIMESTAMP(timezone=True), nullable=True, index=True)
    last_diagnosis_task_id = Column(Integer, nullable=True, index=True)
    last_status = Column(String(50), nullable=False, default="unknown", index=True)
    failure_count = Column(Integer, nullable=False, default=0)
    deleted_at = Column(TIMESTAMP(timezone=True), nullable=True, index=True)
