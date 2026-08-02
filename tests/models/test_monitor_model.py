from app.models.diagnosis import DiagnosisTask
from app.models.monitor import MonitorTarget


def test_monitor_target_table_name_and_columns():
    columns = MonitorTarget.__table__.columns

    assert MonitorTarget.__tablename__ == "monitor_targets"
    assert "name" in columns
    assert "target_url" in columns
    assert "docker_service" in columns
    assert "enabled" in columns
    assert "interval_seconds" in columns
    assert "last_checked_at" in columns
    assert "last_diagnosis_task_id" in columns
    assert "last_status" in columns
    assert "failure_count" in columns


def test_monitor_target_defaults_are_defined():
    columns = MonitorTarget.__table__.columns

    assert columns["enabled"].default.arg is True
    assert columns["interval_seconds"].default.arg == 300
    assert columns["last_status"].default.arg == "unknown"
    assert columns["failure_count"].default.arg == 0


def test_diagnosis_task_has_monitor_target_id():
    columns = DiagnosisTask.__table__.columns

    assert "monitor_target_id" in columns
    assert columns["monitor_target_id"].nullable is True
