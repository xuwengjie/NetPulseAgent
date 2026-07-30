from app.route.route import create_app


def test_backoffice_diagnosis_routes_are_registered():
    app = create_app()
    paths = {route.path for route in app.routes}

    assert "/api/v1/backoffice/diagnosis/tasks" in paths
    assert "/api/v1/backoffice/diagnosis/tasks/{task_id}" in paths
    assert "/api/v1/backoffice/diagnosis/statistics" in paths
