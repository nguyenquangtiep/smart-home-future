"""Quick login may only ever run on a home that is really simulated.

The home flag alone is not enough: every device must be served by a running simulator adapter.
"""

from fastapi.testclient import TestClient

from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

ORIGIN = "https://home.example"


def _app() -> TestClient:
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
    )
    return TestClient(create_app(settings), base_url=ORIGIN)


def test_the_demo_home_is_simulator_only() -> None:
    with _app() as client:
        assert client.app.state.control.home_is_simulator_only(HOME_ID) is True


def test_a_home_without_the_simulated_flag_is_refused() -> None:
    with _app() as client:
        control = client.app.state.control
        control.homes[HOME_ID] = control.homes[HOME_ID].model_copy(update={"simulated": False})
        assert control.home_is_simulator_only(HOME_ID) is False


def test_a_home_with_a_device_behind_a_real_gateway_is_refused() -> None:
    with _app() as client:
        control = client.app.state.control
        device = next(iter(control.devices.values()))
        # Same device, but served by a gateway id that is not a running simulator.
        control.devices[device.id] = device.model_copy(update={"gateway": "ha-real-gateway"})
        assert control.home_is_simulator_only(HOME_ID) is False


def test_an_unknown_home_is_refused() -> None:
    with _app() as client:
        assert client.app.state.control.home_is_simulator_only("home-real") is False
