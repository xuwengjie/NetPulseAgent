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
        detected_intent = self._detect_intent(message, target_url)
        intent = self._merge_intent(detected_intent, context.get("intent"))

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
            tools=self._tools_for_intent(intent, bool(docker_service), message),
            reason=self._build_reason(intent, bool(docker_service), message),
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
    def _merge_intent(detected_intent: str, previous_intent: str | None) -> str:
        if (
            detected_intent == "general_diagnosis"
            and previous_intent
            and previous_intent not in {"unknown", "general_diagnosis"}
        ):
            return previous_intent
        return detected_intent

    @classmethod
    def _tools_for_intent(
        cls,
        intent: str,
        has_docker_service: bool,
        message: str,
    ) -> list[str]:
        if intent == "slow_http_api":
            tools = ["dns_lookup", "tcp_check", "http_check"]
            if has_docker_service and cls._wants_logs(message):
                tools.append("docker_logs")
            return tools

        if intent == "docker_issue":
            tools = ["tcp_check"]
            if has_docker_service:
                tools.extend(["docker_status", "docker_logs"])
            return tools

        if intent == "external_access_issue":
            return ["tcp_check", "http_check"]

        tools = ["dns_lookup", "tcp_check", "http_check"]
        if has_docker_service:
            tools.append("docker_status")
        if cls._wants_ping(message):
            tools.insert(1, "ping_check")
        if has_docker_service and cls._wants_logs(message):
            tools.append("docker_logs")
        return tools

    @classmethod
    def _build_reason(
        cls,
        intent: str,
        has_docker_service: bool,
        message: str,
    ) -> str:
        docker_text = "，并读取 Docker 状态" if has_docker_service else ""
        log_text = "和日志" if has_docker_service and cls._wants_logs(message) else ""
        ping_text = "，用户提到网络连通性，因此加入 Ping" if cls._wants_ping(message) else ""
        if intent == "slow_http_api":
            return f"用户描述接口访问慢，优先检查 DNS、端口和 HTTP 响应时间{log_text}。"
        if intent == "docker_issue":
            return "用户描述容器或服务异常，需要检查端口连通性和 Docker 状态日志。"
        if intent == "external_access_issue":
            return "用户描述 Windows 浏览器和 Ubuntu curl 表现不同，优先检查端口、HTTP 和网络边界证据，暂不读取容器日志。"
        if intent == "service_down":
            return f"用户描述服务不可用，需要检查解析、端口、HTTP 状态{docker_text}{log_text}{ping_text}。"
        return f"用户提供了目标地址，先执行轻量网络诊断：DNS、端口、HTTP{docker_text}{log_text}{ping_text}。"

    @staticmethod
    def _wants_logs(message: str) -> bool:
        return any(
            word in message
            for word in ["日志", "log", "logs", "ERROR", "error", "报错", "异常堆栈", "Traceback"]
        )

    @staticmethod
    def _wants_ping(message: str) -> bool:
        lowered = message.lower()
        return "ping" in lowered or any(
            word in message for word in ["网络不通", "连不通", "丢包", "主机不通", "连通性"]
        )
