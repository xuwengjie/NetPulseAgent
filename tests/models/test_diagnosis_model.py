from sqlalchemy import JSON, TIMESTAMP

from app.models.diagnosis import DiagnosisTask


def test_diagnosis_task_table_name_and_columns():
    columns = DiagnosisTask.__table__.columns

    assert DiagnosisTask.__tablename__ == "diagnosis_tasks"
    assert "target_url" in columns
    assert "host" in columns
    assert "port" in columns
    assert "docker_service" in columns
    assert "status" in columns
    assert "overall_status" in columns
    assert "summary" in columns
    assert "agent_report" in columns
    assert "raw_results" in columns
    assert "error_message" in columns


def test_diagnosis_task_raw_results_uses_json_type():
    raw_results_type = DiagnosisTask.__table__.columns["raw_results"].type

    assert isinstance(raw_results_type, JSON)


def test_diagnosis_task_time_columns_use_timezone():
    created_at_type = DiagnosisTask.__table__.columns["created_at"].type
    updated_at_type = DiagnosisTask.__table__.columns["updated_at"].type

    assert isinstance(created_at_type, TIMESTAMP)
    assert created_at_type.timezone is True
    assert updated_at_type.timezone is True
