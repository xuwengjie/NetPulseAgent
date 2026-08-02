import re
from typing import Any

from app.schemas.client.agent import AgentPlan
from app.services.common.diagnostic_tools import validate_docker_service_name


URL_PATTERN = re.compile(r"https?://[^\s，。；;、]+", flags=re.IGNORECASE)
SERVICE_PATTERNS = [
    re.compile(r"(?:Docker\s*)?服务名(?:是|为|:|：)?\s*([^\s，。、]+)", re.I),
    re.compile(r"服务\s+([^\s，。、]+)", re.I),
]


class AgentPlanner:
    def plan(
        self,
        message: str,
        previous_context: dict[str, Any] | None = None,
    ) -> AgentPlan:
        context = previous_context or {}
        target_url = self._extract_url(message) or context.get("target_url")
        docker_service = (
            self._extract_docker_service(message) or context.get("docker_service")
        )
        intent = self._detect_intent(message, target_url)

        if not target_url:
            return AgentPlan(
                intent=intent,
                target_url=None,
                docker_service=docker_service,
                required_fields=["target_url"],
                tools=[],
                reason="缺少目标 URL，无法开始网络诊断，请补充 HTTP 或 HTTPS 地址。",
            )

        return AgentPlan(
            intent=intent,
            target_url=target_url,
            docker_service=docker_service,
            required_fields=[],
            tools=self._tools_for_intent(intent, bool(docker_service)),
            reason=self._build_reason(intent, bool(docker_service)),
        )

    @staticmethod
    def _extract_url(message: str) -> str | None:
        match = URL_PATTERN.search(message)
        return match.group(0) if match else None

    @staticmethod
    def _extract_docker_service(message: str) -> str | None:
        for pattern in SERVICE_PATTERNS:
            match = pattern.search(message)
            if not match:
                continue
            try:
                return validate_docker_service_name(match.group(1))
            except ValueError:
                return None
        return None

    @staticmethod
    def _detect_intent(message: str, target_url: str | None) -> str:
        lowered = message.lower()
        if ("windows" in lowered or "浏览器" in message) and (
            "ubuntu" in lowered or "curl" in lowered
        ):
            return "external_access_issue"
        if any(word in message for word in ["慢", "响应慢", "超时"]):
            return "slow_http_api"
        if any(word in message for word in ["容器", "Docker", "docker", "退出"]):
            return "docker_issue"
        if any(word in message for word in ["启动不了", "打不开", "访问失败", "挂了"]):
            return "service_down"
        if target_url:
            return "general_diagnosis"
        return "unknown"

    @staticmethod
    def _tools_for_intent(intent: str, has_docker_service: bool) -> list[str]:
        if intent == "slow_http_api":
            tools = ["dns_lookup", "tcp_check", "http_check"]
            if has_docker_service:
                tools.append("docker_logs")
            return tools

        if intent == "docker_issue":
            tools = ["tcp_check"]
            if has_docker_service:
                tools.extend(["docker_status", "docker_logs"])
            return tools

        if intent == "external_access_issue":
            tools = ["tcp_check", "http_check"]
            if has_docker_service:
                tools.append("docker_status")
            return tools

        tools = ["dns_lookup", "ping_check", "tcp_check", "http_check"]
        if has_docker_service:
            tools.extend(["docker_status", "docker_logs"])
        return tools

    @staticmethod
    def _build_reason(intent: str, has_docker_service: bool) -> str:
        docker_text = "，并结合 Docker 信息" if has_docker_service else ""
        if intent == "slow_http_api":
            return f"用户描述接口访问慢，需要检查 DNS、端口、HTTP 响应时间{docker_text}。"
        if intent == "docker_issue":
            return "用户描述容器或服务异常，需要检查端口连通性和 Docker 状态日志。"
        if intent == "external_access_issue":
            return "用户描述 Windows 浏览器和 Ubuntu curl 表现不同，需要检查 HTTP、端口和网络边界证据。"
        if intent == "service_down":
            return f"用户描述服务不可用，需要检查解析、连通性、端口、HTTP 状态{docker_text}。"
        return f"用户提供了目标地址，执行通用网络诊断{docker_text}。"
