"""Pruebas automatizadas del planificador de IP pública."""

import asyncio
import logging

from datetime import datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.monitoring import public_ip_scheduler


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
        "night_mode": {
            "enabled": True,
            "timezone": "Europe/Madrid",
            "start_time": "23:00",
            "end_time": "07:00",
            "pause_monitoring": True,
        },
    }


@pytest.mark.parametrize(
    ("current_time", "expected"),
    [
        ("22:59", False),
        ("23:00", True),
        ("23:30", True),
        ("06:59", True),
        ("07:00", False),
        ("12:00", False),
    ],
)
def test_is_night_mode_active(
    config,
    current_time,
    expected,
):
    """Reconoce correctamente el horario nocturno."""

    now = datetime.fromisoformat(
        f"2026-12-27T{current_time}:00"
    ).replace(tzinfo=ZoneInfo("Europe/Madrid"))

    result = public_ip_scheduler._is_night_mode_active(
        now,
        config,
    )

    assert result is expected


@pytest.mark.parametrize(
    ("current_time", "expected"),
    [
        ("08:59", False),
        ("09:00", True),
        ("12:00", True),
        ("17:59", True),
        ("18:00", False),
        ("20:00", False),
    ],
)
def test_is_night_mode_active_day_schedule(
    config,
    current_time,
    expected,
):
    """Reconoce correctamente un horario que no cruza medianoche."""

    config["night_mode"]["start_time"] = "09:00"
    config["night_mode"]["end_time"] = "18:00"

    now = datetime.fromisoformat(
        f"2026-12-27T{current_time}:00"
    ).replace(tzinfo=ZoneInfo("Europe/Madrid"))

    result = public_ip_scheduler._is_night_mode_active(
        now,
        config,
    )

    assert result is expected


def test_is_night_mode_inactive_when_disabled(config):
    """No pausa la monitorización si el modo noche está desactivado."""

    config["night_mode"]["enabled"] = False

    now = datetime(
        2026,
        12,
        27,
        23,
        30,
        tzinfo=ZoneInfo("Europe/Madrid"),
    )

    assert not public_ip_scheduler._is_night_mode_active(
        now,
        config,
    )


def test_is_night_mode_inactive_when_pause_is_disabled(config):
    """No pausa la monitorización si pause_monitoring es false."""

    config["night_mode"]["pause_monitoring"] = False

    now = datetime(
        2026,
        12,
        27,
        23,
        30,
        tzinfo=ZoneInfo("Europe/Madrid"),
    )

    assert not public_ip_scheduler._is_night_mode_active(
        now,
        config,
    )


def test_is_night_mode_inactive_when_start_equals_end(config):
    """Un horario con inicio y fin iguales no establece una pausa."""

    config["night_mode"]["start_time"] = "23:00"
    config["night_mode"]["end_time"] = "23:00"

    now = datetime(
        2026,
        12,
        27,
        23,
        30,
        tzinfo=ZoneInfo("Europe/Madrid"),
    )

    assert not public_ip_scheduler._is_night_mode_active(
        now,
        config,
    )


@pytest.mark.parametrize(
    ("current_time", "expected_seconds"),
    [
        ("10:00:00", 900),
        ("10:01:00", 840),
        ("10:14:00", 60),
        ("10:15:00", 900),
        ("10:29:30", 30),
        ("10:44:59", 1),
    ],
)
def test_seconds_until_next_quarter(
    current_time,
    expected_seconds,
):
    """Calcula correctamente el tiempo hasta el siguiente cuarto."""

    now = datetime.fromisoformat(
        f"2026-12-27T{current_time}"
    )

    result = public_ip_scheduler._seconds_until_next_quarter(now)

    assert result == expected_seconds


@pytest.mark.parametrize(
    ("utc_time", "expected_local_time"),
    [
        (
            datetime(2026, 3, 29, 1, 0, tzinfo=timezone.utc),
            datetime(2026, 3, 29, 3, 0),
        ),
        (
            datetime(2026, 10, 25, 1, 0, tzinfo=timezone.utc),
            datetime(2026, 10, 25, 2, 0),
        ),
    ],
)
def test_quarter_schedule_handles_dst_transitions(
    utc_time,
    expected_local_time,
):
    """Mantiene los cuartos de hora reales durante los cambios DST."""

    seconds = public_ip_scheduler._seconds_until_next_quarter(
        datetime(
            utc_time.year,
            utc_time.month,
            utc_time.day,
            utc_time.hour,
            45,
            tzinfo=timezone.utc,
        )
    )

    next_utc = utc_time.replace(minute=0)

    next_local = next_utc.astimezone(
        ZoneInfo("Europe/Madrid")
    ).replace(tzinfo=None)

    assert seconds == 900
    assert next_local == expected_local_time


@pytest.mark.asyncio
async def test_scheduler_performs_initial_check(
    config,
    monkeypatch,
):
    """Realiza una consulta inmediata al iniciar el planificador."""

    calls = 0

    async def fake_check_public_ip(received_config):
        nonlocal calls
        calls += 1
        assert received_config is config
        raise asyncio.CancelledError

    monkeypatch.setattr(
        public_ip_scheduler,
        "_perform_periodic_check",
        fake_check_public_ip,
    )

    with pytest.raises(asyncio.CancelledError):
        await public_ip_scheduler.run_public_ip_scheduler(config)

    assert calls == 1


@pytest.mark.asyncio
async def test_scheduler_does_not_run_when_disabled(
    config,
    monkeypatch,
):
    """No inicia el planificador si está desactivado."""

    config["monitoring"]["public_ip"]["enabled"] = False

    async def fake_check_public_ip(received_config):
        pytest.fail("No debería consultarse la IP.")

    monkeypatch.setattr(
        public_ip_scheduler,
        "_perform_periodic_check",
        fake_check_public_ip,
    )

    await public_ip_scheduler.run_public_ip_scheduler(config)


@pytest.mark.asyncio
async def test_scheduler_warns_when_interval_is_not_fifteen(
    config,
    monkeypatch,
    caplog,
):
    """Advierte si el intervalo configurado no es de quince minutos."""

    config["monitoring"]["public_ip"]["interval_minutes"] = 10

    async def fake_periodic_check(received_config):
        raise asyncio.CancelledError

    monkeypatch.setattr(
        public_ip_scheduler,
        "_perform_periodic_check",
        fake_periodic_check,
    )

    with caplog.at_level(logging.WARNING):
        with pytest.raises(asyncio.CancelledError):
            await public_ip_scheduler.run_public_ip_scheduler(config)

    assert "no modifica esa cadencia" in caplog.text


@pytest.mark.asyncio
async def test_scheduler_skips_initial_check_during_night(
    config,
    monkeypatch,
):
    """No realiza la consulta inicial durante el modo noche."""

    moments = iter([
        datetime(2026, 12, 27, 22, 30),
        datetime(2026, 12, 27, 22, 30),
    ])

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(moments).replace(tzinfo=tz)

    async def fake_sleep(delay):
        raise asyncio.CancelledError

    async def fake_periodic_check(received_config):
        pytest.fail("No debería realizarse la consulta inicial.")

    monkeypatch.setattr(
        public_ip_scheduler,
        "datetime",
        FakeDateTime,
    )
    monkeypatch.setattr(
        public_ip_scheduler.asyncio,
        "sleep",
        fake_sleep,
    )
    monkeypatch.setattr(
        public_ip_scheduler,
        "_perform_periodic_check",
        fake_periodic_check,
    )

    with pytest.raises(asyncio.CancelledError):
        await public_ip_scheduler.run_public_ip_scheduler(config)


@pytest.mark.asyncio
async def test_periodic_check_continues_after_error(
    config,
    monkeypatch,
    caplog,
):
    """Registra los errores de consulta sin propagarlos."""

    async def fake_check_public_ip(received_config):
        raise RuntimeError("Error de prueba")

    monkeypatch.setattr(
        public_ip_scheduler,
        "check_public_ip",
        fake_check_public_ip,
    )

    with caplog.at_level(logging.ERROR):
        await public_ip_scheduler._perform_periodic_check(config)

    assert "Error durante la comprobación periódica" in caplog.text


@pytest.mark.asyncio
async def test_periodic_check_logs_success(
    config,
    monkeypatch,
    caplog,
):
    """Registra la IP cuando la comprobación periódica termina bien."""

    async def fake_check_public_ip(received_config):
        assert received_config is config
        return SimpleNamespace(
            current=SimpleNamespace(ip="8.8.8.8")
        )

    monkeypatch.setattr(
        public_ip_scheduler,
        "check_public_ip",
        fake_check_public_ip,
    )

    with caplog.at_level(logging.INFO):
        await public_ip_scheduler._perform_periodic_check(config)

    assert "8.8.8.8" in caplog.text
    assert "completada" in caplog.text


@pytest.mark.asyncio
async def test_scheduler_maintains_quarter_hour_schedule(
    config,
    monkeypatch,
):
    """Mantiene la cadencia fija de cuartos de hora."""

    moments = iter([
        datetime(2026, 12, 27, 10, 1, 0),
        datetime(2026, 12, 27, 10, 1, 0),
        datetime(2026, 12, 27, 10, 15, 0),
    ])

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(moments).replace(tzinfo=tz)

    sleep_delays = []
    check_calls = 0

    async def fake_sleep(delay):
        sleep_delays.append(delay)

    async def fake_periodic_check(received_config):
        nonlocal check_calls
        check_calls += 1

        if check_calls == 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(
        public_ip_scheduler,
        "datetime",
        FakeDateTime,
    )
    monkeypatch.setattr(
        public_ip_scheduler.asyncio,
        "sleep",
        fake_sleep,
    )
    monkeypatch.setattr(
        public_ip_scheduler,
        "_perform_periodic_check",
        fake_periodic_check,
    )

    with pytest.raises(asyncio.CancelledError):
        await public_ip_scheduler.run_public_ip_scheduler(config)

    assert check_calls == 2
    assert sleep_delays == [840]


@pytest.mark.asyncio
async def test_scheduler_does_not_accumulate_delayed_checks(
    config,
    monkeypatch,
):
    """Una consulta prolongada no provoca ejecuciones acumuladas."""

    moments = iter([
        datetime(2026, 12, 27, 10, 1, 0),
        datetime(2026, 12, 27, 10, 17, 30),
        datetime(2026, 12, 27, 10, 30, 0),
    ])

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(moments).replace(tzinfo=tz)

    sleep_delays = []
    check_calls = 0

    async def fake_sleep(delay):
        sleep_delays.append(delay)

    async def fake_periodic_check(received_config):
        nonlocal check_calls
        check_calls += 1

        if check_calls == 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(
        public_ip_scheduler,
        "datetime",
        FakeDateTime,
    )
    monkeypatch.setattr(
        public_ip_scheduler.asyncio,
        "sleep",
        fake_sleep,
    )
    monkeypatch.setattr(
        public_ip_scheduler,
        "_perform_periodic_check",
        fake_periodic_check,
    )

    with pytest.raises(asyncio.CancelledError):
        await public_ip_scheduler.run_public_ip_scheduler(config)

    assert check_calls == 2
    assert sleep_delays == [750]


@pytest.mark.asyncio
async def test_scheduler_skips_check_during_night_in_loop(
    config,
    monkeypatch,
):
    """Omite las consultas periódicas mientras está activo el modo noche."""

    moments = iter([
        datetime(2026, 12, 27, 22, 30, 0),
        datetime(2026, 12, 27, 22, 30, 0),
        datetime(2026, 12, 27, 23, 0, 0),
        datetime(2026, 12, 27, 23, 0, 0),
    ])

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(moments).replace(tzinfo=tz)

    sleep_calls = 0

    async def fake_sleep(delay):
        nonlocal sleep_calls
        sleep_calls += 1

        if sleep_calls == 2:
            raise asyncio.CancelledError

    async def fake_periodic_check(received_config):
        return None

    monkeypatch.setattr(
        public_ip_scheduler,
        "datetime",
        FakeDateTime,
    )
    monkeypatch.setattr(
        public_ip_scheduler.asyncio,
        "sleep",
        fake_sleep,
    )
    monkeypatch.setattr(
        public_ip_scheduler,
        "_seconds_until_next_quarter",
        lambda now: 900,
    )
    monkeypatch.setattr(
        public_ip_scheduler,
        "_perform_periodic_check",
        fake_periodic_check,
    )

    with pytest.raises(asyncio.CancelledError):
        await public_ip_scheduler.run_public_ip_scheduler(config)

    assert sleep_calls == 2


@pytest.mark.asyncio
async def test_scheduler_resumes_at_next_quarter_after_night(
    config,
    monkeypatch,
):
    """Reanuda la monitorización en el siguiente cuarto de hora."""

    config["night_mode"]["end_time"] = "07:05"

    moments = iter([
        datetime(2026, 12, 27, 6, 0, 0),
        datetime(2026, 12, 27, 6, 0, 0),
        datetime(2026, 12, 27, 6, 15, 0),
    ])

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(moments).replace(tzinfo=tz)

    sleep_delays = []
    check_calls = 0

    async def fake_sleep(delay):
        sleep_delays.append(delay)

    async def fake_periodic_check(received_config):
        nonlocal check_calls
        check_calls += 1
        raise asyncio.CancelledError

    monkeypatch.setattr(
        public_ip_scheduler,
        "datetime",
        FakeDateTime,
    )
    monkeypatch.setattr(
        public_ip_scheduler.asyncio,
        "sleep",
        fake_sleep,
    )
    monkeypatch.setattr(
        public_ip_scheduler,
        "_perform_periodic_check",
        fake_periodic_check,
    )

    with pytest.raises(asyncio.CancelledError):
        await public_ip_scheduler.run_public_ip_scheduler(config)

    assert check_calls == 1
    assert sleep_delays == [900]
