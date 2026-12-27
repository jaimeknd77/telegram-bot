"""Pruebas de errores de almacenamiento del coordinador de IP."""

import pytest

from app.monitoring import public_ip_monitor

from app.monitoring.public_ip_monitor import PublicIPMonitorError

from app.storage.public_ip_store import PublicIPStorageError


@pytest.fixture
def config():
    """Proporciona una configuración mínima para las pruebas."""

    return {
        "retries": {
            "max_attempts": 3,
            "delay_seconds": 2,
            "max_delay_seconds": 10,
        },
    }


@pytest.mark.asyncio
async def test_check_public_ip_handles_storage_error(
    monkeypatch,
    config,
):
    """Convierte los errores de almacenamiento en errores del monitor."""

    def fake_load_public_ip_state(path):
        raise PublicIPStorageError("Error de lectura")

    monkeypatch.setattr(
        public_ip_monitor,
        "load_public_ip_state",
        fake_load_public_ip_state,
    )

    with pytest.raises(
        PublicIPMonitorError,
        match="registro de IP pública",
    ):
        await public_ip_monitor.check_public_ip(config)


@pytest.mark.asyncio
async def test_check_public_ip_propagates_monitor_error(
    monkeypatch,
    config,
):
    """Propaga sin cambios un error propio del coordinador."""

    error = PublicIPMonitorError("Error previo del monitor")

    def fake_load_public_ip_state(path):
        raise error

    monkeypatch.setattr(
        public_ip_monitor,
        "load_public_ip_state",
        fake_load_public_ip_state,
    )

    with pytest.raises(PublicIPMonitorError) as captured:
        await public_ip_monitor.check_public_ip(config)

    assert captured.value is error
