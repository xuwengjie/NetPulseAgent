from app.services.common.diagnostic_tools import ToolResult


class AgentReportService:
    def generate_report(
        self,
        target_url: str,
        overall_status: str,
        results: list[ToolResult],
    ) -> str:
        status_label = self._status_label(overall_status)
        findings = self._format_findings(results)
        possible_causes = self._format_possible_causes(results)
        actions = self._format_actions(results)
        raw_summary = self._format_raw_summary(results)

        return "\n".join(
            [
                f"总体状态：{status_label}",
                "",
                f"诊断目标：{target_url}",
                "",
                "关键发现：",
                findings,
                "",
                "可能原因：",
                possible_causes,
                "",
                "建议操作：",
                actions,
                "",
                "原始检测摘要：",
                raw_summary,
            ]
        )

    @staticmethod
    def _status_label(overall_status: str) -> str:
        return {
            "healthy": "正常",
            "warning": "警告",
            "unhealthy": "异常",
            "unknown": "未知",
        }.get(overall_status, "未知")

    @staticmethod
    def _format_findings(results: list[ToolResult]) -> str:
        if not results:
            return "- 暂无检测结果。"

        return "\n".join(f"- {result.summary}" for result in results)

    def _format_possible_causes(self, results: list[ToolResult]) -> str:
        causes = []

        if self._has_failed_tool(results, "dns_lookup"):
            causes.append("- 域名无法解析，可能是 DNS 配置、域名拼写或网络出口异常。")
        if self._has_failed_tool(results, "tcp_check"):
            causes.append(
                "- 目标端口不可达，可能是服务未启动、端口未映射或防火墙阻断。"
            )
        if self._has_tool_status(results, "http_check", {"warning"}):
            causes.append(
                "- HTTP 返回客户端错误，可能是 URL 路径、请求方法或参数不正确。"
            )
        if self._has_tool_status(results, "http_check", {"failed"}):
            causes.append("- HTTP 服务异常，可能是应用内部错误或上游依赖不可用。")
        if self._has_failed_tool(results, "docker_status"):
            causes.append(
                "- Docker 服务状态异常，可能是容器退出、镜像启动失败或配置错误。"
            )
        if self._has_tool_status(results, "docker_logs", {"warning"}):
            causes.append("- 容器日志出现异常关键词，需要结合日志上下文继续排查。")
            causes.extend(self._format_log_matches(results))

        if not causes:
            causes.append("- 当前关键检测项未发现明显异常。")

        return "\n".join(causes)

    def _format_actions(self, results: list[ToolResult]) -> str:
        actions = [
            "- 执行 `docker compose ps` 查看容器运行状态。",
            "- 执行 `docker compose logs app --tail 100` 查看应用最近日志。",
            "- 执行 `curl -v 目标URL` 观察 HTTP 状态码和响应耗时。",
        ]

        if self._has_failed_tool(results, "tcp_check"):
            actions.append("- 检查端口映射和防火墙规则，例如 `sudo ufw status`。")
        if self._has_tool_status(results, "http_check", {"warning"}):
            actions.append("- 检查 URL 路径是否正确，并确认接口路由已注册。")
        if self._has_failed_tool(results, "dns_lookup"):
            actions.append("- 使用 `nslookup 域名` 或 `dig 域名` 单独验证 DNS。")

        return "\n".join(actions)

    @staticmethod
    def _format_log_matches(results: list[ToolResult]) -> list[str]:
        log_result = next(
            (
                result
                for result in results
                if result.tool == "docker_logs" and result.status == "warning"
            ),
            None,
        )
        if not log_result:
            return []

        matched_keywords = log_result.data.get("matched_keywords") or []
        matched_lines = log_result.data.get("matched_lines") or []
        formatted = []
        if matched_keywords:
            formatted.append(f"- 命中关键词：{', '.join(matched_keywords)}")
        if matched_lines:
            formatted.append("- 命中日志行：")
            formatted.extend(f"  - {line}" for line in matched_lines[:5])
        return formatted

    @staticmethod
    def _format_raw_summary(results: list[ToolResult]) -> str:
        if not results:
            return "- 无"

        return "\n".join(
            f"- {result.tool}：{result.status} - {result.summary}" for result in results
        )

    @staticmethod
    def _has_failed_tool(results: list[ToolResult], tool_name: str) -> bool:
        return any(
            result.tool == tool_name and result.status == "failed" for result in results
        )

    @staticmethod
    def _has_tool_status(
        results: list[ToolResult],
        tool_name: str,
        statuses: set[str],
    ) -> bool:
        return any(
            result.tool == tool_name and result.status in statuses for result in results
        )


agent_report_service = AgentReportService()
