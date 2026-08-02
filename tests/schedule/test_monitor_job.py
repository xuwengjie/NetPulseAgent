from app.core.celery_app import celery_app


def test_monitor_job_is_included_in_celery_app():
    assert "app.schedule.jobs.monitor" in celery_app.conf.include


def test_monitor_job_is_registered_in_beat_schedule():
    schedule = celery_app.conf.beat_schedule

    assert "netpulse-monitor-scan-every-minute" in schedule
    assert (
        schedule["netpulse-monitor-scan-every-minute"]["task"]
        == "app.schedule.jobs.monitor.execute_due_monitor_targets"
    )
