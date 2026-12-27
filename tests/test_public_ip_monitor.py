"""Pruebas automatizadas del coordinador de monitorización IP."""

import asyncio

from datetime import datetime, timedelta, timezone

import pytest

from app.monitoring import public_ip_monitor

from app.monitoring.public_ip_monitor import (
    PUBLIC_IP_CACHE_MINUTES,
    PUBLIC_IP_TIMEOUT_SECONDS,
    PublicIPMonitorError,
    check_public_ip,
)

from app.services.public_ip import PublicIPError

from app.storage.public_ip_store import (
    IPRecord,
    PublicIPState,
    load_public_ip_state,
    save_public_ip_state,
)


@pytest.fixture
def config():
    """Proporciona una configuración de prueba."""

    return {
        "monitoring": {
            "public_ip": {
                "enabled": True,
                "interval_minutes": 15,
            },
        },
        "retries": {
            "max_attempts": 3,
            "delay_seconds": 2,
            "max_delay_seconds": 10,
        },
    }


@pytest.fixture
def record_path(tmp_path, monkeypatch):
    """Utiliza un archivo temporal para el estado de IP."""

    path = tmp_path / "data" / "public_ip.json"

    monkeypatch.setattr(
        public_ip_monitor,
        "PUBLIC_IP_STATE_PATH",
        path,
    )

    return path


def create_state(
    ip="1.1.1.1",
    checked_at=None,
    changed_at=None,
    previous=None,
):
    """Construye un estado de prueba coherente."""

    if checked_at is None:
        checked_at = datetime.now(timezone.utc)

    if changed_at is None:
        changed_at = checked_at

    return PublicIPState(
        current=IPRecord(
            ip=ip,
            recorded_at=checked_at,
        ),
        since_last_change=IPRecord(
            ip=ip,
            recorded_at=changed_at,
        ),
        previous=previous,
    )


@pytest.mark.asyncio
async def test_check_public_ip_initializes_state(
    config,
    record_path,
    monkeypatch,
):
    """La primera consulta inicializa los registros actuales."""

    received_parameters = {}

    async def fake_get_public_ip(**kwargs):
        received_parameters.update(kwargs)
        return "8.8.8.8"

    monkeypatch.setattr(
        public_ip_monitor,
        "get_public_ip",
        fake_get_public_ip,
    )

    result = await check_public_ip(config)

    saved_state = load_public_ip_state(record_path)

    assert result == saved_state

    assert result.current.ip == "8.8.8.8"
    assert result.since_last_change.ip == "8.8.8.8"

    assert result.current.recorded_at.tzinfo is not None
    assert result.since_last_change.recorded_at.tzinfo is not None

    assert result.previous is None

    assert received_parameters == {
        "timeout_seconds": PUBLIC_IP_TIMEOUT_SECONDS,
        "max_attempts": 3,
        "delay_seconds": 2,
        "max_delay_seconds": 10,
    }


@pytest.mark.asyncio
async def test_check_public_ip_reuses_recent_state(
    config,
    record_path,
    monkeypatch,
):
    """Reutiliza el estado cuando tiene cinco minutos o menos."""

    previous_time = datetime.now(timezone.utc) - timedelta(
        minutes=PUBLIC_IP_CACHE_MINUTES,
        seconds=-1,
    )

    previous = IPRecord(
        ip="9.9.9.9",
        recorded_at=previous_time - timedelta(days=2),
    )

    state = create_state(
        ip="1.1.1.1",
        checked_at=previous_time,
        changed_at=previous_time - timedelta(days=1),
        previous=previous,
    )

    save_public_ip_state(state, record_path)

    async def fake_get_public_ip(**kwargs):
        pytest.fail("No debería consultarse el proveedor.")

    monkeypatch.setattr(
        public_ip_monitor,
        "get_public_ip",
        fake_get_public_ip,
    )

    result = await check_public_ip(config)

    assert result == state


@pytest.mark.asyncio
async def test_check_public_ip_queries_when_state_is_expired(
    config,
    record_path,
    monkeypatch,
):
    """Consulta al proveedor cuando el registro supera cinco minutos."""

    previous_time = datetime.now(timezone.utc) - timedelta(
        minutes=PUBLIC_IP_CACHE_MINUTES,
        seconds=1,
    )

    state = create_state(
        ip="1.1.1.1",
        checked_at=previous_time,
        changed_at=previous_time - timedelta(days=1),
    )

    save_public_ip_state(state, record_path)

    async def fake_get_public_ip(**kwargs):
        return "8.8.8.8"

    monkeypatch.setattr(
        public_ip_monitor,
        "get_public_ip",
        fake_get_public_ip,
    )

    result = await check_public_ip(config)

    saved_state = load_public_ip_state(record_path)

    assert result == saved_state

    assert result.current.ip == "8.8.8.8"
    assert result.since_last_change.ip == "8.8.8.8"

    assert result.previous == state.since_last_change

    assert result.current.recorded_at > previous_time


@pytest.mark.asyncio
async def test_check_public_ip_preserves_change_date_when_ip_is_same(
    config,
    record_path,
    monkeypatch,
):
    """Una consulta sin cambio conserva la fecha del último cambio."""

    previous_time = datetime.now(timezone.utc) - timedelta(minutes=10)

    changed_at = previous_time - timedelta(days=3)

    previous = IPRecord(
        ip="9.9.9.9",
        recorded_at=changed_at - timedelta(days=2),
    )

    state = create_state(
        ip="1.1.1.1",
        checked_at=previous_time,
        changed_at=changed_at,
        previous=previous,
    )

    save_public_ip_state(state, record_path)

    async def fake_get_public_ip(**kwargs):
        return "1.1.1.1"

    monkeypatch.setattr(
        public_ip_monitor,
        "get_public_ip",
        fake_get_public_ip,
    )

    result = await check_public_ip(config)

    assert result.current.ip == "1.1.1.1"

    assert result.current.recorded_at > previous_time

    assert result.since_last_change == state.since_last_change

    assert result.previous == state.previous


@pytest.mark.asyncio
async def test_check_public_ip_preserves_record_after_service_error(
    config,
    record_path,
    monkeypatch,
):
    """No modifica el estado cuando falla la consulta."""

    previous_time = datetime.now(timezone.utc) - timedelta(minutes=10)

    state = create_state(
        ip="1.1.1.1",
        checked_at=previous_time,
        changed_at=previous_time - timedelta(days=1),
    )

    save_public_ip_state(state, record_path)

    async def fake_get_public_ip(**kwargs):
        raise PublicIPError("Error de conexión")

    monkeypatch.setattr(
        public_ip_monitor,
        "get_public_ip",
        fake_get_public_ip,
    )

    with pytest.raises(
        PublicIPMonitorError,
        match="No se pudo consultar",
    ):
        await check_public_ip(config)

    saved_state = load_public_ip_state(record_path)

    assert saved_state == state


@pytest.mark.asyncio
async def test_check_public_ip_serializes_concurrent_requests(
    config,
    record_path,
    monkeypatch,
):
    """La segunda consulta reutiliza el resultado de la primera."""

    first_request_started = asyncio.Event()
    release_first_request = asyncio.Event()

    total_requests = 0

    async def fake_get_public_ip(**kwargs):
        nonlocal total_requests

        total_requests += 1

        first_request_started.set()

        await release_first_request.wait()

        return "8.8.8.8"

    monkeypatch.setattr(
        public_ip_monitor,
        "get_public_ip",
        fake_get_public_ip,
    )

    first_task = asyncio.create_task(
        check_public_ip(config)
    )

    await first_request_started.wait()

    second_task = asyncio.create_task(
        check_public_ip(config)
    )

    await asyncio.sleep(0)

    assert total_requests == 1

    release_first_request.set()

    first_result, second_result = await asyncio.gather(
        first_task,
        second_task,
    )

    assert first_result == second_result

    assert first_result.current.ip == "8.8.8.8"
    assert first_result.since_last_change.ip == "8.8.8.8"

    assert total_requests == 1

    assert load_public_ip_state(record_path) == first_result


@pytest.mark.asyncio
async def test_check_public_ip_rejects_incomplete_configuration():
    """Rechaza una configuración incompleta."""

    incomplete_config = {}

    with pytest.raises(
        PublicIPMonitorError,
        match="configuración",
    ):
        await check_public_ip(incomplete_config)


@pytest.mark.asyncio
async def test_check_public_ip_works_when_periodic_monitoring_is_disabled(
    config,
    record_path,
    monkeypatch,
):
    """La consulta bajo demanda no depende de la monitorización periódica."""

    config["monitoring"]["public_ip"]["enabled"] = False

    async def fake_get_public_ip(**kwargs):
        return "8.8.8.8"

    monkeypatch.setattr(
        public_ip_monitor,
        "get_public_ip",
        fake_get_public_ip,
    )

    result = await check_public_ip(config)

    assert result.current.ip == "8.8.8.8"

    assert load_public_ip_state(record_path) == result
