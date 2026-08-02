from app.route.route import create_app


def test_client_monitor_routes_are_registered():
    app = create_app()
    paths = {route.path for route in app.routes}

    assert "/api/v1/monitor-targets" in paths
    assert "/api/v1/monitor-targets/{target_id}" in paths
    assert "/api/v1/monitor-targets/{target_id}/run" in paths
    assert "/api/v1/monitor-targets/{target_id}/enable" in paths
    assert "/api/v1/monitor-targets/{target_id}/disable" in paths
    assert "/api/v1/monitor-targets/{target_id}/restore" in paths
    assert "/api/v1/monitor-targets/statistics" in paths
    assert "/api/v1/monitor-targets/trends" in paths
    assert "/api/v1/monitor-targets/{target_id}/history" in paths
