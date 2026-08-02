from app.api.client.v1 import agent


def test_agent_router_registers_expected_paths():
    paths = {route.path for route in agent.router.routes}

    assert "/sessions" in paths
    assert "/sessions/{session_id}/messages" in paths
    assert "/sessions/{session_id}" in paths
