import pytest

from app.services.common.diagnostic_tools import DiagnosticToolRunner, ToolResult


class StubRunner(DiagnosticToolRunner):
    def dns_lookup(self, host):
        return ToolResult("dns_lookup", "success", "dns")

    def ping_host(self, host):
        return ToolResult("ping_check", "success", "ping")

    def check_tcp_port(self, host, port):
        return ToolResult("tcp_check", "success", "tcp")

    def check_http_endpoint(self, target_url):
        return ToolResult("http_check", "success", "http")

    def inspect_docker_service(self, service_name):
        return ToolResult("docker_status", "success", "docker status")

    def read_docker_logs(self, service_name, tail=100):
        return ToolResult("docker_logs", "success", "docker logs")


def test_run_selected_none_keeps_default_all_behavior():
    target, results = StubRunner().run_selected(
        "http://app:8001/api/v1/config/health",
        "app",
        None,
    )

    assert target.host == "app"
    assert [result.tool for result in results] == [
        "dns_lookup",
        "ping_check",
        "tcp_check",
        "http_check",
        "docker_status",
        "docker_logs",
    ]


def test_run_selected_empty_tools_executes_no_tools():
    target, results = StubRunner().run_selected(
        "http://app:8001/api/v1/config/health",
        "app",
        [],
    )

    assert target.host == "app"
    assert results == []


def test_run_selected_rejects_unknown_tool():
    with pytest.raises(ValueError, match="不支持"):
        StubRunner().run_selected(
            "http://app:8001/api/v1/config/health",
            "app",
            ["rm_rf"],
        )


def test_run_selected_rejects_docker_tool_without_service_name():
    with pytest.raises(ValueError, match="Docker"):
        StubRunner().run_selected(
            "http://app:8001/api/v1/config/health",
            None,
            ["docker_logs"],
        )
