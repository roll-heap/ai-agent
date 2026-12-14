from starlette.testclient import TestClient

from learning_companion.main import app


def test_lifespan_loads_settings():
    with TestClient(app):
        settings = app.state.settings
        print(settings.app_name)
        print(settings.app_env)
        print(settings.debug)


test_lifespan_loads_settings()