from datetime import datetime
from typing import Any


def build_export_filename(task_id: int) -> str:
    return f"netpulse-diagnosis-{task_id}.md"


def build_diagnosis_markdown(diagnosis_task: Any) -> str:
    raw_results = getattr(diagnosis_task, "raw_results", None) or []
    created_at = _format_datetime(getattr(diagnosis_task, "created_at", None))

    return "\n".join(
        [
            "# NetPulse Agent 诊断报告",
            "",
            "## 基本信息",
            "",
            f"- 任务 ID：{getattr(diagnosis_task, 'id')}",
            f"- 目标 URL：{getattr(diagnosis_task, 'target_url')}",
            f"- Docker 服务：{getattr(diagnosis_task, 'docker_service', None) or '无'}",
            f"- 总体状态：{getattr(diagnosis_task, 'overall_status', 'unknown')}",
            f"- 摘要：{getattr(diagnosis_task, 'summary', None) or '无'}",
            f"- 创建时间：{created_at}",
            "",
            "## Agent 中文报告",
            "",
            getattr(diagnosis_task, "agent_report", None) or "无报告内容。",
            "",
            "## 原始检测摘要",
            "",
            _format_raw_results(raw_results),
            "",
        ]
    )


def _format_datetime(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "未知")


def _format_raw_results(raw_results: list[dict[str, Any]]) -> str:
    if not raw_results:
        return "- 无"

    lines = []
    for result in raw_results:
        tool = result.get("tool", "unknown")
        status = result.get("status", "unknown")
        summary = result.get("summary", "")
        lines.append(f"- {tool}：{status} - {summary}")
    return "\n".join(lines)
