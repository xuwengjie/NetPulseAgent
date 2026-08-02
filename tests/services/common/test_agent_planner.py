from app.services.common.agent_planner import AgentPlanner


def test_planner_asks_for_url_when_missing():
    plan = AgentPlanner().plan("我的接口访问很慢")

    assert plan.intent == "slow_http_api"
    assert plan.target_url is None
    assert plan.required_fields == ["target_url"]
    assert plan.tools == []
    assert "URL" in plan.reason


def test_planner_extracts_first_http_url_and_service():
    plan = AgentPlanner().plan(
        "帮我诊断 http://app:8001/api/v1/config/health 和 http://other:8001/health，服务名 app"
    )

    assert plan.intent == "general_diagnosis"
    assert plan.target_url == "http://app:8001/api/v1/config/health"
    assert plan.docker_service == "app"
    assert plan.required_fields == []
    assert plan.tools == [
        "dns_lookup",
        "tcp_check",
        "http_check",
        "docker_status",
    ]


def test_planner_uses_slow_http_tool_order():
    plan = AgentPlanner().plan(
        "接口响应很慢，地址 http://app:8001/api/v1/config/health，服务名 app"
    )

    assert plan.intent == "slow_http_api"
    assert plan.tools == [
        "dns_lookup",
        "tcp_check",
        "http_check",
    ]


def test_planner_merges_previous_context_for_multi_turn():
    plan = AgentPlanner().plan(
        "服务名 app",
        previous_context={"target_url": "http://app:8001/api/v1/config/health"},
    )

    assert plan.target_url == "http://app:8001/api/v1/config/health"
    assert plan.docker_service == "app"
    assert plan.required_fields == []


def test_planner_preserves_previous_intent_when_user_only_adds_url():
    plan = AgentPlanner().plan(
        "地址 http://app:8001/api/v1/config/health",
        previous_context={"docker_service": "app", "intent": "docker_issue"},
    )

    assert plan.intent == "docker_issue"
    assert plan.tools == ["tcp_check", "docker_status", "docker_logs"]


def test_planner_rejects_non_http_url_as_missing_target():
    plan = AgentPlanner().plan("帮我诊断 ftp://app/config，服务名 app")

    assert plan.target_url is None
    assert plan.required_fields == ["target_url"]
    assert plan.tools == []


def test_planner_drops_unsafe_service_name():
    plan = AgentPlanner().plan(
        "帮我诊断 http://app:8001/api/v1/config/health，服务名 app;rm -rf /"
    )

    assert plan.docker_service is None
    assert "docker_status" not in plan.tools
    assert "docker_logs" not in plan.tools


def test_planner_external_access_issue_mentions_boundary_evidence():
    plan = AgentPlanner().plan(
        "Windows 浏览器打不开，但是 Ubuntu 里 curl http://app:8001/api/v1/config/health 正常，服务名 app"
    )

    assert plan.intent == "external_access_issue"
    assert plan.tools == ["tcp_check", "http_check"]
    assert "端口" in plan.reason or "边界" in plan.reason or "HTTP" in plan.reason


def test_planner_reads_logs_only_when_user_mentions_logs_or_errors():
    plan = AgentPlanner().plan(
        "帮我诊断 http://app:8001/api/v1/config/health，服务名 app，看看日志有没有 ERROR"
    )

    assert plan.tools == [
        "dns_lookup",
        "tcp_check",
        "http_check",
        "docker_status",
        "docker_logs",
    ]


def test_planner_uses_ping_only_when_user_mentions_network_connectivity():
    plan = AgentPlanner().plan(
        "帮我诊断 http://app:8001/api/v1/config/health，服务名 app，怀疑网络不通，顺便 ping 一下"
    )

    assert "ping_check" in plan.tools
