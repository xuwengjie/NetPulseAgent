import pytest

from app.services.common.diagnostic_tools import (
    DiagnosticToolRunner,
    ToolResult,
    determine_overall_status,
    parse_target_url,
    validate_docker_service_name,
)


def test_parse_target_url_defaults_http_port():
    target = parse_target_url("http://localhost/api/v1/config/health")

    assert target.scheme == "http"
    assert target.host == "localhost"
    assert target.port == 80
    assert target.path == "/api/v1/config/health"


def test_parse_target_url_defaults_https_port():
    target = parse_target_url("https://example.com/health")

    assert target.scheme == "https"
    assert target.host == "example.com"
    assert target.port == 443
    assert target.path == "/health"


def test_parse_target_url_keeps_explicit_port():
    target = parse_target_url("http://127.0.0.1:8001/api/v1/config/health")

    assert target.host == "127.0.0.1"
    assert target.port == 8001


def test_parse_target_url_rejects_unsupported_scheme():
    with pytest.raises(ValueError, match="仅支持 HTTP 或 HTTPS"):
        parse_target_url("ftp://example.com/file")


def test_validate_docker_service_name_accepts_safe_name():
    assert validate_docker_service_name("celery-worker_1.app") == "celery-worker_1.app"


def test_validate_docker_service_name_returns_none_for_empty_value():
    assert validate_docker_service_name(None) is None
    assert validate_docker_service_name("") is None
    assert validate_docker_service_name("   ") is None


def test_validate_docker_service_name_rejects_shell_characters():
    with pytest.raises(ValueError, match="Docker 服务名只能包含"):
        validate_docker_service_name("app; rm -rf /")


def test_determine_overall_status_marks_tcp_failure_unhealthy():
    results = [
        ToolResult(tool="dns_lookup", status="success", summary="DNS 正常"),
        ToolResult(tool="tcp_check", status="failed", summary="端口不可达"),
    ]

    assert determine_overall_status(results) == "unhealthy"


def test_determine_overall_status_marks_http_404_warning():
    results = [
        ToolResult(
            tool="http_check",
            status="warning",
            summary="HTTP 404",
            data={"status_code": 404},
        )
    ]

    assert determine_overall_status(results) == "warning"


def test_tool_result_to_dict_keeps_error_field():
    result = ToolResult(
        tool="docker_logs",
        status="warning",
        summary="发现错误日志",
        data={"matched_keywords": ["ERROR"]},
        error="ERROR connection refused",
    )

    assert result.to_dict() == {
        "tool": "docker_logs",
        "status": "warning",
        "summary": "发现错误日志",
        "data": {"matched_keywords": ["ERROR"]},
        "error": "ERROR connection refused",
    }


def test_log_keyword_matching_ignores_logger_names():
    output = "INFO: uvicorn.error: Shutting down\nINFO: app started"

    assert DiagnosticToolRunner._match_log_keywords(output) == []
    assert DiagnosticToolRunner._matched_log_lines(output) == []


def test_log_keyword_matching_returns_context_lines():
    output = "\n".join(
        [
            "INFO: app started",
            "ERROR: Exception in ASGI application",
            "Connection refused while connecting to postgres",
        ]
    )

    assert DiagnosticToolRunner._match_log_keywords(output) == [
        "ERROR",
        "Exception",
        "Connection refused",
    ]
    assert DiagnosticToolRunner._matched_log_lines(output) == [
        "ERROR: Exception in ASGI application",
        "Connection refused while connecting to postgres",
    ]
