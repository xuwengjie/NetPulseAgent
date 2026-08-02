from datetime import datetime, timezone

from app.services.common.report_export import (
    build_diagnosis_markdown,
    build_export_filename,
)


def make_diagnosis_task(**overrides):
    values = {
        "id": 12,
        "target_url": "http://app:8001/api/v1/config/health",
        "docker_service": "app",
        "overall_status": "healthy",
        "summary": "诊断完成：正常",
        "agent_report": "总体状态：正常\n\n关键发现：\n- HTTP 200",
        "raw_results": [
            {
                "tool": "dns_lookup",
                "status": "success",
                "summary": "DNS 解析正常",
            },
            {
                "tool": "http_check",
                "status": "success",
                "summary": "HTTP 200，响应时间 30ms",
            },
        ],
        "created_at": datetime(2026, 8, 2, 15, 30, tzinfo=timezone.utc),
    }
    values.update(overrides)
    return type("DiagnosisTaskLike", (), values)()


def test_build_export_filename_uses_safe_markdown_name():
    assert build_export_filename(12) == "netpulse-diagnosis-12.md"


def test_build_diagnosis_markdown_contains_report_and_raw_summary():
    markdown = build_diagnosis_markdown(make_diagnosis_task())

    assert "# NetPulse Agent 诊断报告" in markdown
    assert "- 任务 ID：12" in markdown
    assert "- 目标 URL：http://app:8001/api/v1/config/health" in markdown
    assert "- Docker 服务：app" in markdown
    assert "- 总体状态：healthy" in markdown
    assert "- 摘要：诊断完成：正常" in markdown
    assert "总体状态：正常" in markdown
    assert "- dns_lookup：success - DNS 解析正常" in markdown
    assert "- http_check：success - HTTP 200，响应时间 30ms" in markdown

