"""Pruebas de los manejadores de comandos de Telegram."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.monitoring.public_ip_monitor import PublicIPMonitorError
from app.telegram import handlers


@pytest.fixture
def config():
    """Configuración mínima del bot."""
    return {
        "night_mode": {
            "timezone": "Europe/Madrid",
        },
        "telegram": {
            "welcome_message": "¡Hola! Soy Monitor IP.",
        },
    }


@pytest.fixture
def public_ip_state():
    """Estado de IP pública de ejemplo."""
    current_time = datetime(
        2026, 12, 27, 15, 0, 0, tzinfo=timezone.utc
    )
    changed_time = datetime(
        2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc
    )
    previous_time = datetime(
        2026, 12, 25, 8, 0, 0, tzinfo=timezone.utc
    )

    return SimpleNamespace(
        current=SimpleNamespace(
            ip="203.0.113.10",
            recorded_at=current_time,
        ),
        since_last_change=SimpleNamespace(
            ip="203.0.113.10",
            recorded_at=changed_time,
        ),
        previous=SimpleNamespace(
            ip="198.51.100.20",
            recorded_at=previous_time,
        ),
    )


@pytest.mark.asyncio
async def test_start_command_shows_configured_welcome_and_commands(
    config,
):
    """Comprueba la bienvenida y la lista dinámica de comandos."""
    message = SimpleNamespace(reply_text=AsyncMock())

    command_descriptions = [
        ("start", "Mostrar la bienvenida."),
        ("ip", "Consultar la dirección IP pública."),
    ]

    update = SimpleNamespace(effective_message=message)

    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={
                "config": config,
                "command_descriptions": command_descriptions,
            }
        )
    )

    await handlers.start_command(update, context)

    message.reply_text.assert_awaited_once()

    response = message.reply_text.await_args.args[0]

    assert "¡Hola! Soy Monitor IP." in response
    assert "Comandos disponibles:" in response
    assert "/start — Mostrar la bienvenida." in response
    assert "/ip — Consultar la dirección IP pública." in response


@pytest.mark.asyncio
async def test_start_command_ignores_update_without_message():
    """Comprueba que /start ignora actualizaciones sin mensaje."""
    update = SimpleNamespace(effective_message=None)

    await handlers.start_command(update, None)


@pytest.mark.asyncio
async def test_ip_command_returns_current_and_previous_ip(
    monkeypatch,
    config,
    public_ip_state,
):
    """Comprueba la respuesta con IP actual y anterior."""
    check_public_ip = AsyncMock(return_value=public_ip_state)

    monkeypatch.setattr(
        handlers,
        "check_public_ip",
        check_public_ip,
    )

    message = SimpleNamespace(reply_text=AsyncMock())
    update = SimpleNamespace(effective_message=message)

    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={"config": config}
        )
    )

    await handlers.ip_command(update, context)

    check_public_ip.assert_awaited_once_with(config)
    message.reply_text.assert_awaited_once()

    response = message.reply_text.await_args.args[0]

    assert "203.0.113.10" in response
    assert "198.51.100.20" in response
    assert "IP actual:" in response
    assert "Última consulta:" in response
    assert "IP vigente desde:" in response
    assert "IP anterior:" in response
    assert "Estuvo vigente desde:" in response


@pytest.mark.asyncio
async def test_ip_command_returns_response_without_previous_ip(
    monkeypatch,
    config,
    public_ip_state,
):
    """Comprueba la respuesta cuando no existe IP anterior."""
    public_ip_state.previous = None

    check_public_ip = AsyncMock(return_value=public_ip_state)

    monkeypatch.setattr(
        handlers,
        "check_public_ip",
        check_public_ip,
    )

    message = SimpleNamespace(reply_text=AsyncMock())
    update = SimpleNamespace(effective_message=message)

    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={"config": config}
        )
    )

    await handlers.ip_command(update, context)

    response = message.reply_text.await_args.args[0]

    assert "203.0.113.10" in response
    assert "IP anterior:" not in response


@pytest.mark.asyncio
async def test_ip_command_handles_monitor_error(
    monkeypatch,
    config,
):
    """Comprueba el mensaje cuando falla la consulta de IP."""
    check_public_ip = AsyncMock(
        side_effect=PublicIPMonitorError("Error de prueba")
    )

    monkeypatch.setattr(
        handlers,
        "check_public_ip",
        check_public_ip,
    )

    message = SimpleNamespace(reply_text=AsyncMock())
    update = SimpleNamespace(effective_message=message)

    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={"config": config}
        )
    )

    await handlers.ip_command(update, context)

    check_public_ip.assert_awaited_once_with(config)

    message.reply_text.assert_awaited_once_with(
        "No ha sido posible consultar la IP pública. "
        "Inténtalo de nuevo más tarde."
    )


@pytest.mark.asyncio
async def test_ip_command_ignores_update_without_message(monkeypatch):
    """Comprueba que se ignora una actualización sin mensaje."""
    check_public_ip_mock = AsyncMock()

    monkeypatch.setattr(
        handlers,
        "check_public_ip",
        check_public_ip_mock,
    )

    update = SimpleNamespace(effective_message=None)

    await handlers.ip_command(update, None)

    check_public_ip_mock.assert_not_awaited()
