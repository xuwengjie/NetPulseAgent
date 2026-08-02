from pathlib import Path

from app.configs.docs_apps import create_client_app


def test_netpulse_console_route_is_registered():
    app = create_client_app()
    paths = {route.path for route in app.routes}

    assert "/netpulse" in paths


def test_netpulse_page_contains_monitor_target_section():
    html_path = Path("app/static/netpulse.html")
    content = html_path.read_text(encoding="utf-8")

    assert "巡检目标" in content
    assert "/api/v1/monitor-targets" in content
    assert "runMonitorTarget" in content
    assert "openMonitorReport" in content
    assert "http://app:8001/api/v1/config/health" in content
    assert "异常趋势" in content
    assert "trendStats" in content
    assert "loadMonitorTrends" in content
    assert "/trends?hours=24" in content
    assert "诊断任务ID" in content
    assert "来源" in content
    assert "巡检目标" in content
    assert "目标 #" in content
    assert "任务 #" in content
    assert "reportContext" in content
    assert "scrollToMonitorTarget" in content
    assert "显示已归档目标" in content
    assert "恢复" in content
    assert "restoreMonitorTarget" in content
    assert "include_deleted=true" in content
    assert "exportDiagnosisReport" in content
    assert "/export" in content


def test_netpulse_page_contains_agent_panel():
    html_path = Path("app/static/netpulse.html")
    content = html_path.read_text(encoding="utf-8")

    assert "Agent 对话诊断" in content
    assert "sendAgentMessage" in content
    assert "/api/v1/agent/sessions" in content


def test_netpulse_page_contains_agent_conversation_controls():
    html_path = Path("app/static/netpulse.html")
    content = html_path.read_text(encoding="utf-8")

    assert "新对话" in content
    assert "清空记录" in content
    assert "agentSessionStatus" in content
    assert "agentPlanTools" in content
    assert "agentLinkedTask" in content
    assert "clearAgentConversation" in content
    assert "startNewAgentSession" in content
    assert "applyAgentPrompt" in content
    assert "接口访问很慢" in content
    assert "服务启动不了" in content


def test_netpulse_page_uses_workbench_layout():
    html_path = Path("app/static/netpulse.html")
    content = html_path.read_text(encoding="utf-8")

    assert "workbench-grid" in content
    assert "agent-workspace" in content
    assert "result-workspace" in content
    assert "ops-workspace" in content
    assert "manual-diagnosis-details" in content
    assert "agent-command-bar" in content
    assert "tool-plan-strip" in content
    assert "高级手动诊断" in content
