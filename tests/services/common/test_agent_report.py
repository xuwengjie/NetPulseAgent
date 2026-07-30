from app.services.common.agent_report import AgentReportService
from app.services.common.diagnostic_tools import ToolResult


def test_generate_report_contains_status_findings_and_commands():
    service = AgentReportService()

    report = service.generate_report(
        target_url="http://localhost:8001/api/v1/config/health",
        overall_status="unhealthy",
        results=[
            ToolResult(
                tool="tcp_check",
                status="failed",
                summary="TCP 端口 8001 不可达",
                error="connection refused",
            )
        ],
    )

    assert "总体状态：异常" in report
    assert "TCP 端口 8001 不可达" in report
    assert "docker compose ps" in report
    assert "http://localhost:8001/api/v1/config/health" in report


def test_generate_report_maps_warning_status_to_chinese():
    service = AgentReportService()

    report = service.generate_report(
        target_url="http://localhost:8001/missing",
        overall_status="warning",
        results=[
            ToolResult(
                tool="http_check",
                status="warning",
                summary="HTTP 404",
                data={"status_code": 404},
            )
        ],
    )

    assert "总体状态：警告" in report
    assert "HTTP 404" in report
    assert "检查 URL 路径是否正确" in report


def test_generate_report_includes_raw_result_summary():
    service = AgentReportService()

    report = service.generate_report(
        target_url="http://localhost:8001/api/v1/config/health",
        overall_status="healthy",
        results=[
            ToolResult(
                tool="dns_lookup",
                status="success",
                summary="DNS 解析正常",
                data={"addresses": ["127.0.0.1"]},
            )
        ],
    )

    assert "总体状态：正常" in report
    assert "原始检测摘要" in report
    assert "dns_lookup：success - DNS 解析正常" in report
