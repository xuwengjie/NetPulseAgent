import json
import os
import platform
import re
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParsedTarget:
    scheme: str
    host: str
    port: int
    path: str


@dataclass
class ToolResult:
    tool: str
    status: str
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "status": self.status,
            "summary": self.summary,
            "data": self.data,
            "error": self.error,
        }


@dataclass
class DockerContainer:
    container_id: str
    name: str
    state: str
    status: str
    health: str | None = None


class DockerSocketClient:
    def __init__(
        self,
        socket_path: str = "/var/run/docker.sock",
        timeout_seconds: int = 5,
    ):
        self.socket_path = socket_path
        self.timeout_seconds = timeout_seconds

    def is_available(self) -> bool:
        return hasattr(socket, "AF_UNIX") and os.path.exists(self.socket_path)

    def get_container_by_service(self, service_name: str) -> DockerContainer | None:
        filters = urllib.parse.quote(
            json.dumps({"label": [f"com.docker.compose.service={service_name}"]})
        )
        payload = self._request("GET", f"/containers/json?all=true&filters={filters}")
        containers = json.loads(payload or "[]")
        if not containers:
            return None

        container = containers[0]
        container_id = container["Id"]
        detail = json.loads(self._request("GET", f"/containers/{container_id}/json"))
        state = detail.get("State", {})
        health = state.get("Health", {}).get("Status")
        names = container.get("Names") or []
        name = names[0].lstrip("/") if names else container_id[:12]

        return DockerContainer(
            container_id=container_id,
            name=name,
            state=state.get("Status") or container.get("State", "unknown"),
            status=container.get("Status", ""),
            health=health,
        )

    def get_container_logs(self, container_id: str, tail: int = 100) -> str:
        path = (
            f"/containers/{container_id}/logs"
            f"?stdout=1&stderr=1&tail={tail}&timestamps=0"
        )
        payload = self._request_bytes("GET", path)
        return self._decode_log_stream(payload)

    def _request(self, method: str, path: str) -> str:
        return self._request_bytes(method, path).decode("utf-8", errors="replace")

    def _request_bytes(self, method: str, path: str) -> bytes:
        request = (
            f"{method} {path} HTTP/1.1\r\n"
            "Host: docker\r\n"
            "Connection: close\r\n"
            "\r\n"
        ).encode("ascii")

        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(self.timeout_seconds)
            client.connect(self.socket_path)
            client.sendall(request)
            chunks = []
            while True:
                chunk = client.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)

        response = b"".join(chunks)
        header, _, body = response.partition(b"\r\n\r\n")
        status_line = header.splitlines()[0].decode("ascii", errors="replace")
        status_code = int(status_line.split()[1])
        if status_code >= 400:
            raise OSError(status_line)

        if b"transfer-encoding: chunked" in header.lower():
            body = self._decode_chunked_body(body)

        return body

    @staticmethod
    def _decode_chunked_body(payload: bytes) -> bytes:
        decoded = []
        offset = 0
        while True:
            line_end = payload.find(b"\r\n", offset)
            if line_end == -1:
                return payload

            size_line = payload[offset:line_end].split(b";", 1)[0]
            try:
                chunk_size = int(size_line, 16)
            except ValueError:
                return payload

            offset = line_end + 2
            if chunk_size == 0:
                return b"".join(decoded)

            chunk_end = offset + chunk_size
            if chunk_end > len(payload):
                return payload

            decoded.append(payload[offset:chunk_end])
            offset = chunk_end + 2

    @staticmethod
    def _decode_log_stream(payload: bytes) -> str:
        decoded_frames = []
        offset = 0
        while offset + 8 <= len(payload) and payload[offset] in {0, 1, 2}:
            frame_size = int.from_bytes(payload[offset + 4 : offset + 8], "big")
            offset += 8
            if frame_size <= 0 or offset + frame_size > len(payload):
                return payload.decode("utf-8", errors="replace")
            decoded_frames.append(payload[offset : offset + frame_size])
            offset += frame_size

        if decoded_frames and offset == len(payload):
            payload = b"".join(decoded_frames)

        return payload.decode("utf-8", errors="replace")


def parse_target_url(target_url: str) -> ParsedTarget:
    parsed = urllib.parse.urlparse(target_url)
    scheme = parsed.scheme.lower()

    if scheme not in {"http", "https"}:
        raise ValueError("仅支持 HTTP 或 HTTPS 地址")

    if not parsed.hostname:
        raise ValueError("URL 缺少主机名")

    default_port = 443 if scheme == "https" else 80
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"

    return ParsedTarget(
        scheme=scheme,
        host=parsed.hostname,
        port=parsed.port or default_port,
        path=path,
    )


def validate_docker_service_name(service_name: str | None) -> str | None:
    if service_name is None:
        return None

    normalized = service_name.strip()
    if not normalized:
        return None

    if not re.fullmatch(r"[A-Za-z0-9_.-]+", normalized):
        raise ValueError("Docker 服务名只能包含字母、数字、下划线、横杠和点")

    return normalized


def determine_overall_status(results: list[ToolResult]) -> str:
    if any(result.status == "failed" for result in results):
        return "unhealthy"
    if any(result.status == "warning" for result in results):
        return "warning"
    if results:
        return "healthy"
    return "unknown"


class DiagnosticToolRunner:
    def __init__(self, timeout_seconds: int = 5, docker_client=None):
        self.timeout_seconds = timeout_seconds
        self.docker_client = docker_client or DockerSocketClient(
            timeout_seconds=timeout_seconds
        )

    def run_all(
        self,
        target_url: str,
        docker_service: str | None = None,
    ) -> tuple[ParsedTarget, list[ToolResult]]:
        target = parse_target_url(target_url)
        safe_service_name = validate_docker_service_name(docker_service)
        results = [
            self.dns_lookup(target.host),
            self.ping_host(target.host),
            self.check_tcp_port(target.host, target.port),
            self.check_http_endpoint(target_url),
        ]

        if safe_service_name:
            results.append(self.inspect_docker_service(safe_service_name))
            results.append(self.read_docker_logs(safe_service_name))

        return target, results

    def run_selected(
        self,
        target_url: str,
        docker_service: str | None = None,
        tools: list[str] | None = None,
    ) -> tuple[ParsedTarget, list[ToolResult]]:
        if tools is None:
            return self.run_all(target_url, docker_service)

        target = parse_target_url(target_url)
        safe_service_name = validate_docker_service_name(docker_service)
        selected = []
        for tool in tools:
            if tool == "dns_lookup":
                selected.append(self.dns_lookup(target.host))
            elif tool == "ping_check":
                selected.append(self.ping_host(target.host))
            elif tool == "tcp_check":
                selected.append(self.check_tcp_port(target.host, target.port))
            elif tool == "http_check":
                selected.append(self.check_http_endpoint(target_url))
            elif tool == "docker_status":
                if not safe_service_name:
                    raise ValueError("执行 Docker 状态检查需要 Docker 服务名")
                selected.append(self.inspect_docker_service(safe_service_name))
            elif tool == "docker_logs":
                if not safe_service_name:
                    raise ValueError("执行 Docker 日志检查需要 Docker 服务名")
                selected.append(self.read_docker_logs(safe_service_name))
            else:
                raise ValueError(f"不支持的诊断工具: {tool}")

        return target, selected

    def dns_lookup(self, host: str) -> ToolResult:
        try:
            records = socket.getaddrinfo(host, None)
            addresses = sorted({record[4][0] for record in records})
            return ToolResult(
                tool="dns_lookup",
                status="success",
                summary=f"DNS 解析正常，解析到 {len(addresses)} 个地址",
                data={"host": host, "addresses": addresses},
            )
        except socket.gaierror as exc:
            return ToolResult(
                tool="dns_lookup",
                status="failed",
                summary="DNS 解析失败",
                data={"host": host},
                error=str(exc),
            )

    def ping_host(self, host: str) -> ToolResult:
        count_flag = "-n" if platform.system().lower() == "windows" else "-c"
        timeout_flag = "-w" if platform.system().lower() == "windows" else "-W"
        command = [
            "ping",
            count_flag,
            "1",
            timeout_flag,
            str(self.timeout_seconds),
            host,
        ]

        completed = self._run_command(command)
        if completed.returncode == 0:
            return ToolResult(
                tool="ping_check",
                status="success",
                summary="Ping 检测正常",
                data={"host": host},
            )

        return ToolResult(
            tool="ping_check",
            status="warning",
            summary="Ping 检测未收到响应",
            data={"host": host},
            error=self._combined_output(completed),
        )

    def check_tcp_port(self, host: str, port: int) -> ToolResult:
        start_time = time.perf_counter()
        try:
            with socket.create_connection(
                (host, port),
                timeout=self.timeout_seconds,
            ):
                response_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
                return ToolResult(
                    tool="tcp_check",
                    status="success",
                    summary=f"TCP 端口 {port} 可达",
                    data={
                        "host": host,
                        "port": port,
                        "response_time_ms": response_time_ms,
                    },
                )
        except OSError as exc:
            return ToolResult(
                tool="tcp_check",
                status="failed",
                summary=f"TCP 端口 {port} 不可达",
                data={"host": host, "port": port},
                error=str(exc),
            )

    def check_http_endpoint(self, target_url: str) -> ToolResult:
        request = urllib.request.Request(
            target_url,
            headers={"User-Agent": "NetPulse-Agent/1.0"},
        )
        start_time = time.perf_counter()

        try:
            with urllib.request.urlopen(
                request,
                timeout=self.timeout_seconds,
            ) as response:
                response_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
                status_code = response.status
                status = self._status_from_http_code(status_code, response_time_ms)
                return ToolResult(
                    tool="http_check",
                    status=status,
                    summary=f"HTTP {status_code}，响应时间 {response_time_ms}ms",
                    data={
                        "status_code": status_code,
                        "response_time_ms": response_time_ms,
                    },
                )
        except urllib.error.HTTPError as exc:
            status = "failed" if exc.code >= 500 else "warning"
            return ToolResult(
                tool="http_check",
                status=status,
                summary=f"HTTP {exc.code}",
                data={"status_code": exc.code},
                error=str(exc),
            )
        except urllib.error.URLError as exc:
            return ToolResult(
                tool="http_check",
                status="failed",
                summary="HTTP 请求失败",
                data={"url": target_url},
                error=str(exc.reason),
            )

    def inspect_docker_service(self, service_name: str) -> ToolResult:
        validate_docker_service_name(service_name)
        if self._docker_client_available():
            try:
                container = self.docker_client.get_container_by_service(service_name)
            except OSError as exc:
                return ToolResult(
                    tool="docker_status",
                    status="failed",
                    summary=f"Docker 服务 {service_name} 状态读取失败",
                    data={"service_name": service_name, "source": "docker_socket"},
                    error=str(exc),
                )

            if container is None:
                return ToolResult(
                    tool="docker_status",
                    status="failed",
                    summary=f"Docker 服务 {service_name} 未找到",
                    data={"service_name": service_name, "source": "docker_socket"},
                )

            status = "success"
            summary = f"Docker 服务 {service_name} 正在运行"
            if container.health and container.health != "healthy":
                status = "warning"
                summary = f"Docker 服务 {service_name} 健康检查异常"
            elif container.state != "running":
                status = "failed"
                summary = f"Docker 服务 {service_name} 未正常运行"

            return ToolResult(
                tool="docker_status",
                status=status,
                summary=summary,
                data={
                    "service_name": service_name,
                    "container_id": container.container_id[:12],
                    "container_name": container.name,
                    "container_state": container.state,
                    "container_status": container.status,
                    "health": container.health,
                    "source": "docker_socket",
                },
            )

        completed = self._run_command(["docker", "compose", "ps", service_name])
        output = self._combined_output(completed)

        if completed.returncode != 0:
            return ToolResult(
                tool="docker_status",
                status="failed",
                summary=f"Docker 服务 {service_name} 状态读取失败",
                data={"service_name": service_name},
                error=output,
            )

        lowered_output = output.lower()
        status = "success"
        summary = f"Docker 服务 {service_name} 正在运行"
        if "unhealthy" in lowered_output:
            status = "warning"
            summary = f"Docker 服务 {service_name} 健康检查异常"
        elif "exited" in lowered_output or "dead" in lowered_output:
            status = "failed"
            summary = f"Docker 服务 {service_name} 未正常运行"

        return ToolResult(
            tool="docker_status",
            status=status,
            summary=summary,
            data={"service_name": service_name, "output": output},
        )

    def read_docker_logs(self, service_name: str, tail: int = 100) -> ToolResult:
        validate_docker_service_name(service_name)
        if self._docker_client_available():
            try:
                container = self.docker_client.get_container_by_service(service_name)
                if container is None:
                    return ToolResult(
                        tool="docker_logs",
                        status="warning",
                        summary=f"Docker 服务 {service_name} 未找到，无法读取日志",
                        data={
                            "service_name": service_name,
                            "tail": tail,
                            "source": "docker_socket",
                        },
                    )
                output = self.docker_client.get_container_logs(
                    container.container_id,
                    tail=tail,
                )
            except OSError as exc:
                return ToolResult(
                    tool="docker_logs",
                    status="warning",
                    summary=f"Docker 服务 {service_name} 日志读取失败",
                    data={
                        "service_name": service_name,
                        "tail": tail,
                        "source": "docker_socket",
                    },
                    error=str(exc),
                )

            matched_keywords = self._match_log_keywords(output)
            matched_lines = self._matched_log_lines(output)
            status = "warning" if matched_keywords else "success"
            summary = (
                f"Docker 服务 {service_name} 日志发现异常关键词"
                if matched_keywords
                else f"Docker 服务 {service_name} 最近日志未发现明显异常"
            )

            return ToolResult(
                tool="docker_logs",
                status=status,
                summary=summary,
                data={
                    "service_name": service_name,
                    "tail": tail,
                    "matched_keywords": matched_keywords,
                    "matched_lines": matched_lines,
                    "output": output,
                    "source": "docker_socket",
                },
                error=output if matched_keywords else None,
            )

        completed = self._run_command(
            ["docker", "compose", "logs", "--tail", str(tail), service_name]
        )
        output = self._combined_output(completed)

        if completed.returncode != 0:
            return ToolResult(
                tool="docker_logs",
                status="warning",
                summary=f"Docker 服务 {service_name} 日志读取失败",
                data={"service_name": service_name, "tail": tail},
                error=output,
            )

        matched_keywords = self._match_log_keywords(output)
        matched_lines = self._matched_log_lines(output)
        status = "warning" if matched_keywords else "success"
        summary = (
            f"Docker 服务 {service_name} 日志发现异常关键词"
            if matched_keywords
            else f"Docker 服务 {service_name} 最近日志未发现明显异常"
        )

        return ToolResult(
            tool="docker_logs",
            status=status,
            summary=summary,
            data={
                "service_name": service_name,
                "tail": tail,
                "matched_keywords": matched_keywords,
                "matched_lines": matched_lines,
                "output": output,
            },
            error=output if matched_keywords else None,
        )

    def _docker_client_available(self) -> bool:
        if self.docker_client is None:
            return False
        is_available = getattr(self.docker_client, "is_available", None)
        return is_available() if callable(is_available) else True

    @staticmethod
    def _match_log_keywords(output: str) -> list[str]:
        keyword_patterns = {
            "ERROR": r"(^|[\s\[:=])ERROR($|[\]\s:])",
            "Exception": r"\bException\b",
            "Traceback": r"\bTraceback\b",
            "Connection refused": r"\bConnection refused\b",
        }
        return [
            keyword
            for keyword, pattern in keyword_patterns.items()
            if re.search(pattern, output, flags=re.IGNORECASE | re.MULTILINE)
        ]

    @classmethod
    def _matched_log_lines(cls, output: str, max_lines: int = 5) -> list[str]:
        keyword_patterns = {
            "ERROR": r"(^|[\s\[:=])ERROR($|[\]\s:])",
            "Exception": r"\bException\b",
            "Traceback": r"\bTraceback\b",
            "Connection refused": r"\bConnection refused\b",
        }
        matched = []
        for line in output.splitlines():
            if any(
                re.search(pattern, line, flags=re.IGNORECASE)
                for pattern in keyword_patterns.values()
            ):
                matched.append(line.strip()[:240])
            if len(matched) >= max_lines:
                break
        return matched

    def _run_command(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
            return subprocess.CompletedProcess(
                args=command,
                returncode=1,
                stdout="",
                stderr=str(exc),
            )

    @staticmethod
    def _combined_output(completed: subprocess.CompletedProcess[str]) -> str:
        return "\n".join(
            output.strip()
            for output in [completed.stdout, completed.stderr]
            if output and output.strip()
        )

    @staticmethod
    def _status_from_http_code(status_code: int, response_time_ms: float) -> str:
        if status_code >= 500:
            return "failed"
        if status_code >= 400 or response_time_ms > 2000:
            return "warning"
        return "success"
