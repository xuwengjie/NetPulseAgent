from app.services.common.diagnostic_tools import (
    DiagnosticToolRunner,
    DockerContainer,
    DockerSocketClient,
)


class FakeDockerClient:
    def get_container_by_service(self, service_name):
        return DockerContainer(
            container_id="abc123",
            name="netpulse-app",
            state="running",
            status="Up 10 minutes",
            health="healthy",
        )

    def get_container_logs(self, container_id, tail=100):
        return "ERROR database connection refused"


def test_inspect_docker_service_uses_docker_socket_client():
    runner = DiagnosticToolRunner(docker_client=FakeDockerClient())

    result = runner.inspect_docker_service("app")

    assert result.status == "success"
    assert result.data["container_name"] == "netpulse-app"
    assert result.data["health"] == "healthy"


def test_read_docker_logs_uses_docker_socket_client_and_detects_keywords():
    runner = DiagnosticToolRunner(docker_client=FakeDockerClient())

    result = runner.read_docker_logs("app")

    assert result.status == "warning"
    assert result.data["matched_keywords"] == ["ERROR", "Connection refused"]
    assert "ERROR database connection refused" in result.error


def test_docker_socket_client_decodes_chunked_http_body():
    payload = b"2\r\n[]\r\n0\r\n\r\n"

    assert DockerSocketClient._decode_chunked_body(payload) == b"[]"


def test_log_keyword_matching_ignores_logger_names():
    output = (
        "2026-07-30 14:02:31 [INFO] [PID:95] uvicorn.error: Shutting down\n"
        "INFO:     Waiting for application startup."
    )

    assert DiagnosticToolRunner._match_log_keywords(output) == []


def test_log_keyword_matching_detects_real_error_levels():
    output = "2026-07-30 14:03:00 [ERROR] database connection failed"

    assert DiagnosticToolRunner._match_log_keywords(output) == ["ERROR"]
