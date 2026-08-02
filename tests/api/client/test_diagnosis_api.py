from app.route.route import create_app


def test_client_diagnosis_routes_are_registered():
    app = create_app()
    paths = {route.path for route in app.routes}

    assert "/api/v1/diagnosis/tasks" in paths
    assert "/api/v1/diagnosis/tasks/{task_id}" in paths
    assert "/api/v1/diagnosis/tasks/{task_id}/export" in paths
