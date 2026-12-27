"""Pruebas de inicialización y autorización del bot de Telegram."""

import asyncio

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import ConfigurationError
from app.telegram import bot as bot_module


def _create_mock_application(monkeypatch, updater=True):
    """Crea una aplicación de Telegram completamente simulada."""
    mock_updater = None

    if updater:
        mock_updater = SimpleNamespace(
            start_polling=AsyncMock(),
            stop=AsyncMock(),
        )

    mock_bot = SimpleNamespace(
        set_my_commands=AsyncMock(),
    )

    application = SimpleNamespace(
        bot=mock_bot,
        bot_data={},
        updater=mock_updater,
        add_handler=MagicMock(),
        initialize=AsyncMock(),
        start=AsyncMock(),
        stop=AsyncMock(),
        shutdown=AsyncMock(),
    )

    builder = MagicMock()
    builder.token.return_value = builder
    builder.build.return_value = application

    monkeypatch.setattr(
        bot_module.Application,
        "builder",
        lambda: builder,
    )

    return application, mock_updater


def _telegram_config():
    """Devuelve una configuración mínima de Telegram."""
    return {
        "telegram": {
            "polling_timeout_seconds": 30,
            "welcome_message": "¡Hola! Soy Monitor IP.",
        },
    }


def test_load_telegram_settings_returns_valid_credentials(monkeypatch):
    """Comprueba la lectura de credenciales válidas."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_AUTHORIZED_USER_ID", "123456789")

    assert bot_module.load_telegram_settings() == (
        "test-token",
        123456789,
    )


def test_load_telegram_settings_rejects_missing_token(monkeypatch):
    """Comprueba que se rechaza un token ausente."""
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setenv("TELEGRAM_AUTHORIZED_USER_ID", "123456789")

    with pytest.raises(ConfigurationError, match="TELEGRAM_BOT_TOKEN"):
        bot_module.load_telegram_settings()


def test_load_telegram_settings_rejects_missing_user_id(monkeypatch):
    """Comprueba que se rechaza un identificador ausente."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.delenv("TELEGRAM_AUTHORIZED_USER_ID", raising=False)

    with pytest.raises(
        ConfigurationError,
        match="TELEGRAM_AUTHORIZED_USER_ID",
    ):
        bot_module.load_telegram_settings()


def test_load_telegram_settings_rejects_non_integer_user_id(monkeypatch):
    """Comprueba que se rechaza un identificador no numérico."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_AUTHORIZED_USER_ID", "usuario")

    with pytest.raises(ConfigurationError, match="número entero"):
        bot_module.load_telegram_settings()


@pytest.mark.parametrize("user_id", ["0", "-123"])
def test_load_telegram_settings_rejects_non_positive_user_id(
    monkeypatch,
    user_id,
):
    """Comprueba que el identificador debe ser positivo."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_AUTHORIZED_USER_ID", user_id)

    with pytest.raises(ConfigurationError, match="positivo"):
        bot_module.load_telegram_settings()


@pytest.mark.asyncio
async def test_authorize_user_accepts_authorized_private_user(monkeypatch):
    """Comprueba que se atiende al usuario autorizado en privado."""
    handler = AsyncMock()
    monkeypatch.setattr(bot_module, "ip_command", handler)

    user = SimpleNamespace(id=123456789)
    chat = SimpleNamespace(type="private")
    update = SimpleNamespace(
        effective_user=user,
        effective_chat=chat,
    )
    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={"authorized_user_id": 123456789}
        )
    )

    await bot_module._authorize_user(update, context)

    handler.assert_awaited_once_with(update, context)


@pytest.mark.asyncio
async def test_authorize_user_rejects_different_user(monkeypatch):
    """Comprueba que se ignora a otro usuario."""
    handler = AsyncMock()
    monkeypatch.setattr(bot_module, "ip_command", handler)

    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=987654321),
        effective_chat=SimpleNamespace(type="private"),
    )
    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={"authorized_user_id": 123456789}
        )
    )

    await bot_module._authorize_user(update, context)

    handler.assert_not_awaited()


@pytest.mark.asyncio
async def test_authorize_user_rejects_group_chat(monkeypatch):
    """Comprueba que se ignoran los comandos recibidos en grupos."""
    handler = AsyncMock()
    monkeypatch.setattr(bot_module, "ip_command", handler)

    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=123456789),
        effective_chat=SimpleNamespace(type="group"),
    )
    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={"authorized_user_id": 123456789}
        )
    )

    await bot_module._authorize_user(update, context)

    handler.assert_not_awaited()


@pytest.mark.asyncio
async def test_authorize_user_rejects_missing_user(monkeypatch):
    """Comprueba que se ignoran las actualizaciones sin usuario."""
    handler = AsyncMock()
    monkeypatch.setattr(bot_module, "ip_command", handler)

    update = SimpleNamespace(
        effective_user=None,
        effective_chat=SimpleNamespace(type="private"),
    )
    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={"authorized_user_id": 123456789}
        )
    )

    await bot_module._authorize_user(update, context)

    handler.assert_not_awaited()


@pytest.mark.asyncio
async def test_authorize_user_ignores_missing_chat(monkeypatch):
    """Comprueba que no se atienden actualizaciones sin chat."""
    handler = AsyncMock()
    monkeypatch.setattr(bot_module, "ip_command", handler)

    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=123456789),
        effective_chat=None,
    )
    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={"authorized_user_id": 123456789}
        )
    )

    await bot_module._authorize_user(update, context)

    handler.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_telegram_bot_registers_all_commands(monkeypatch):
    """Comprueba que se registran todos los comandos centralizados."""
    application, _ = _create_mock_application(monkeypatch)

    task = asyncio.create_task(
        bot_module.run_telegram_bot(
            _telegram_config(),
            "test-token",
            123456789,
        )
    )

    # Esperamos a que el bot llegue al polling.
    while not application.updater.start_polling.await_count:
        await asyncio.sleep(0)

    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert application.add_handler.call_count == len(
        bot_module.COMMANDS
    )

    registered_names = [
        next(iter(call.args[0].commands))
        for call in application.add_handler.call_args_list
    ]

    assert registered_names == [
        name for name, _, _ in bot_module.COMMANDS
    ]


@pytest.mark.asyncio
async def test_run_telegram_bot_publishes_registered_commands(
    monkeypatch,
):
    """Comprueba que el menú de Telegram usa el registro centralizado."""
    application, updater = _create_mock_application(monkeypatch)

    polling_started = asyncio.Event()

    async def fake_start_polling(**kwargs):
        polling_started.set()

    updater.start_polling.side_effect = fake_start_polling

    task = asyncio.create_task(
        bot_module.run_telegram_bot(
            _telegram_config(),
            "test-token",
            123456789,
        )
    )

    await polling_started.wait()

    application.bot.set_my_commands.assert_awaited_once()

    published_commands = (
        application.bot.set_my_commands.await_args.args[0]
    )

    assert [
        (command.command, command.description)
        for command in published_commands
    ] == [
        (name, description)
        for name, description, _ in bot_module.COMMANDS
    ]

    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_run_telegram_bot_stops_all_services_on_cancellation(
    monkeypatch,
):
    """Comprueba que se cierran todos los servicios al cancelar el bot."""
    application, updater = _create_mock_application(monkeypatch)

    polling_started = asyncio.Event()

    async def fake_start_polling(**kwargs):
        polling_started.set()

    updater.start_polling.side_effect = fake_start_polling

    task = asyncio.create_task(
        bot_module.run_telegram_bot(
            _telegram_config(),
            "test-token",
            123456789,
        )
    )

    await polling_started.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    application.initialize.assert_awaited_once()
    application.bot.set_my_commands.assert_awaited_once()
    application.start.assert_awaited_once()
    updater.start_polling.assert_awaited_once()
    updater.stop.assert_awaited_once()
    application.stop.assert_awaited_once()
    application.shutdown.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_telegram_bot_handles_initialization_error(monkeypatch):
    """Comprueba el comportamiento si falla la inicialización."""
    application, updater = _create_mock_application(monkeypatch)

    application.initialize.side_effect = RuntimeError(
        "Error de inicialización"
    )

    with pytest.raises(RuntimeError, match="Error de inicialización"):
        await bot_module.run_telegram_bot(
            _telegram_config(),
            "test-token",
            123456789,
        )

    application.start.assert_not_awaited()
    application.bot.set_my_commands.assert_not_awaited()
    application.stop.assert_not_awaited()
    application.shutdown.assert_not_awaited()
    updater.stop.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_telegram_bot_handles_start_error(monkeypatch):
    """Comprueba el cierre si falla el arranque de la aplicación."""
    application, updater = _create_mock_application(monkeypatch)

    application.start.side_effect = RuntimeError("Error de arranque")

    with pytest.raises(RuntimeError, match="Error de arranque"):
        await bot_module.run_telegram_bot(
            _telegram_config(),
            "test-token",
            123456789,
        )

    application.initialize.assert_awaited_once()
    application.bot.set_my_commands.assert_awaited_once()
    application.stop.assert_not_awaited()
    application.shutdown.assert_awaited_once()
    updater.stop.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_telegram_bot_handles_missing_updater(monkeypatch):
    """Comprueba el cierre cuando la aplicación no tiene updater."""
    application, _ = _create_mock_application(
        monkeypatch,
        updater=False,
    )

    with pytest.raises(RuntimeError, match="no dispone de updater"):
        await bot_module.run_telegram_bot(
            _telegram_config(),
            "test-token",
            123456789,
        )

    application.initialize.assert_awaited_once()
    application.bot.set_my_commands.assert_awaited_once()
    application.start.assert_awaited_once()
    application.stop.assert_awaited_once()
    application.shutdown.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_telegram_bot_handles_polling_error(monkeypatch):
    """Comprueba el cierre si falla el inicio del polling."""
    application, updater = _create_mock_application(monkeypatch)

    updater.start_polling.side_effect = RuntimeError(
        "Error de polling"
    )

    with pytest.raises(RuntimeError, match="Error de polling"):
        await bot_module.run_telegram_bot(
            _telegram_config(),
            "test-token",
            123456789,
        )

    application.initialize.assert_awaited_once()
    application.bot.set_my_commands.assert_awaited_once()
    application.start.assert_awaited_once()
    updater.stop.assert_not_awaited()
    application.stop.assert_awaited_once()
    application.shutdown.assert_awaited_once()

@pytest.mark.asyncio
async def test_create_authorized_handler_executes_handler():
    """Comprueba que el manejador generado ejecuta el comando autorizado."""
    handler = AsyncMock()

    authorized_handler = bot_module._create_authorized_handler(
        handler
    )

    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=123456789),
        effective_chat=SimpleNamespace(type="private"),
    )
    context = SimpleNamespace(
        application=SimpleNamespace(
            bot_data={"authorized_user_id": 123456789}
        )
    )

    await authorized_handler(update, context)

    handler.assert_awaited_once_with(update, context)