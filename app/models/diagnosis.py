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
    agent_session_id = Column(Integer, nullable=True, index=True)
    status = Column(String(50), nullable=False, default="pending", index=True)
    overall_status = Column(String(50), nullable=False, default="unknown", index=True)
    summary = Column(String(500), nullable=True)
    agent_report = Column(Text, nullable=True)
    raw_results = Column(JSON, nullable=False, default=list)
    error_message = Column(Text, nullable=True)


class AgentSession(BaseModel):
    __tablename__ = "agent_sessions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(120), nullable=False, index=True)
    status = Column(String(50), nullable=False, default="collecting", index=True)
    intent = Column(String(80), nullable=True, index=True)
    target_url = Column(String(2048), nullable=True, index=True)
    docker_service = Column(String(255), nullable=True, index=True)
    last_diagnosis_task_id = Column(Integer, nullable=True, index=True)
    summary = Column(String(500), nullable=True)


class AgentMessage(BaseModel):
    __tablename__ = "agent_messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(Integer, nullable=False, index=True)
    role = Column(String(30), nullable=False, index=True)
    content = Column(Text, nullable=False)
    message_metadata = Column(JSON, nullable=False, default=dict)
