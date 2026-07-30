from app.configs.docs_apps import create_client_app


def test_netpulse_console_route_is_registered():
    app = create_client_app()
    paths = {route.path for route in app.routes}

    assert "/netpulse" in paths
