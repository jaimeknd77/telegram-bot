"""Pruebas del punto de entrada de la aplicación."""

import asyncio
import logging
import runpy

from logging.handlers import RotatingFileHandler
from unittest.mock import AsyncMock, MagicMock

import pytest

from app import main as main_module
from app.core.config import ConfigurationError


@pytest.fixture
def config():
    """Configuración mínima para las pruebas."""
    return {
        "logging": {
            "directory": "logs",
            "filename": "telegram-bot.log",
            "level": "INFO",
            "max_bytes": 5242880,
            "backup_count": 3,
        },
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
        "telegram": {
            "polling_timeout_seconds": 30,
        },
    }


@pytest.fixture
def telegram_settings():
    """Credenciales ficticias para las pruebas."""
    return "test-token", 123456789


def _patch_main(
    monkeypatch,
    config,
    telegram_settings,
    scheduler=None,
    telegram_bot=None,
):
    """Sustituye las dependencias externas de main."""
    load_config = MagicMock(return_value=config)
    load_telegram_settings = MagicMock(
        return_value=telegram_settings
    )
    setup_logging = MagicMock()
    scheduler = scheduler or AsyncMock()
    telegram_bot = telegram_bot or AsyncMock()
    load_dotenv = MagicMock()

    monkeypatch.setattr(
        main_module,
        "load_dotenv",
        load_dotenv,
    )
    monkeypatch.setattr(
        main_module,
        "load_config",
        load_config,
    )
    monkeypatch.setattr(
        main_module,
        "load_telegram_settings",
        load_telegram_settings,
    )
    monkeypatch.setattr(
        main_module,
        "setup_logging",
        setup_logging,
    )
    monkeypatch.setattr(
        main_module,
        "run_public_ip_scheduler",
        scheduler,
    )
    monkeypatch.setattr(
        main_module,
        "run_telegram_bot",
        telegram_bot,
    )

    return (
        load_dotenv,
        load_config,
        load_telegram_settings,
        setup_logging,
        scheduler,
        telegram_bot,
    )


@pytest.mark.asyncio
async def test_main_loads_configuration_and_starts_services(
    monkeypatch,
    config,
    telegram_settings,
):
    """Comprueba la carga de configuración y el inicio de servicios."""
    (
        load_dotenv,
        load_config,
        load_telegram_settings,
        setup_logging,
        scheduler,
        telegram_bot,
    ) = _patch_main(
        monkeypatch,
        config,
        telegram_settings,
    )

    await main_module.main()

    load_dotenv.assert_called_once_with()
    load_config.assert_called_once_with()
    load_telegram_settings.assert_called_once_with()
    setup_logging.assert_called_once_with(config)
    scheduler.assert_awaited_once_with(config)
    telegram_bot.assert_awaited_once_with(
        config,
        telegram_settings[0],
        telegram_settings[1],
    )


@pytest.mark.asyncio
async def test_main_waits_for_both_services(
    monkeypatch,
    config,
    telegram_settings,
):
    """Comprueba que main espera a que terminen ambos servicios."""
    scheduler_started = asyncio.Event()
    bot_started = asyncio.Event()
    allow_services_to_finish = asyncio.Event()

    async def fake_scheduler(received_config):
        assert received_config is config
        scheduler_started.set()
        await allow_services_to_finish.wait()

    async def fake_bot(
        received_config,
        token,
        authorized_user_id,
    ):
        assert received_config is config
        assert token == telegram_settings[0]
        assert authorized_user_id == telegram_settings[1]
        bot_started.set()
        await allow_services_to_finish.wait()

    _patch_main(
        monkeypatch,
        config,
        telegram_settings,
        scheduler=fake_scheduler,
        telegram_bot=fake_bot,
    )

    main_task = asyncio.create_task(main_module.main())

    try:
        await asyncio.wait_for(
            asyncio.gather(
                scheduler_started.wait(),
                bot_started.wait(),
            ),
            timeout=1,
        )
        assert not main_task.done()
    finally:
        allow_services_to_finish.set()

    await main_task


@pytest.mark.asyncio
async def test_main_propagates_scheduler_error(
    monkeypatch,
    config,
    telegram_settings,
):
    """Comprueba que los errores del planificador se propagan."""

    async def failing_scheduler(received_config):
        raise RuntimeError("Error de prueba")

    _patch_main(
        monkeypatch,
        config,
        telegram_settings,
        scheduler=failing_scheduler,
    )

    with pytest.raises(ExceptionGroup) as error:
        await main_module.main()

    assert any(
        isinstance(exc, RuntimeError)
        and str(exc) == "Error de prueba"
        for exc in error.value.exceptions
    )


@pytest.mark.asyncio
async def test_main_propagates_telegram_error(
    monkeypatch,
    config,
    telegram_settings,
):
    """Comprueba que los errores del bot se propagan."""

    async def failing_bot(
        received_config,
        token,
        authorized_user_id,
    ):
        raise RuntimeError("Error de Telegram de prueba")

    _patch_main(
        monkeypatch,
        config,
        telegram_settings,
        telegram_bot=failing_bot,
    )

    with pytest.raises(ExceptionGroup) as error:
        await main_module.main()

    assert any(
        isinstance(exc, RuntimeError)
        and str(exc) == "Error de Telegram de prueba"
        for exc in error.value.exceptions
    )


@pytest.mark.asyncio
async def test_main_propagates_telegram_configuration_error(
    monkeypatch,
    config,
    telegram_settings,
):
    """Comprueba que los errores de credenciales salen del TaskGroup."""
    _patch_main(
        monkeypatch,
        config,
        telegram_settings,
    )

    main_module.load_telegram_settings.side_effect = (
        ConfigurationError("Falta el token")
    )

    with pytest.raises(
        ConfigurationError,
        match="Falta el token",
    ):
        await main_module.main()

    main_module.run_public_ip_scheduler.assert_not_awaited()
    main_module.run_telegram_bot.assert_not_awaited()


@pytest.mark.asyncio
async def test_main_cancels_both_services(
    monkeypatch,
    config,
    telegram_settings,
):
    """Comprueba que cancelar main cancela ambos servicios."""
    scheduler_started = asyncio.Event()
    bot_started = asyncio.Event()
    scheduler_cancelled = asyncio.Event()
    bot_cancelled = asyncio.Event()

    async def waiting_scheduler(received_config):
        scheduler_started.set()
        try:
            await asyncio.Event().wait()
        finally:
            scheduler_cancelled.set()

    async def waiting_bot(
        received_config,
        token,
        authorized_user_id,
    ):
        bot_started.set()
        try:
            await asyncio.Event().wait()
        finally:
            bot_cancelled.set()

    _patch_main(
        monkeypatch,
        config,
        telegram_settings,
        scheduler=waiting_scheduler,
        telegram_bot=waiting_bot,
    )

    main_task = asyncio.create_task(main_module.main())

    await asyncio.wait_for(
        asyncio.gather(
            scheduler_started.wait(),
            bot_started.wait(),
        ),
        timeout=1,
    )

    main_task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await main_task

    assert scheduler_cancelled.is_set()
    assert bot_cancelled.is_set()


def test_setup_logging_creates_directory_and_configures_handlers(
    tmp_path,
):
    """Comprueba la creación del directorio y los manejadores."""
    log_directory = tmp_path / "logs"

    config = {
        "logging": {
            "directory": str(log_directory),
            "filename": "telegram-bot.log",
            "level": "INFO",
            "max_bytes": 1024,
            "backup_count": 3,
        }
    }

    setup_logging = main_module.setup_logging

    try:
        setup_logging(config)

        root_logger = logging.getLogger()

        assert log_directory.exists()
        assert len(root_logger.handlers) == 2

        assert any(
            isinstance(handler, RotatingFileHandler)
            for handler in root_logger.handlers
        )

        assert any(
            isinstance(handler, logging.StreamHandler)
            and not isinstance(handler, RotatingFileHandler)
            for handler in root_logger.handlers
        )

        assert root_logger.level == logging.INFO

    finally:
        root_logger = logging.getLogger()

        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)
            handler.close()


def test_setup_logging_rejects_invalid_level(tmp_path):
    """Comprueba el rechazo de niveles de logging no válidos."""
    config = {
        "logging": {
            "directory": str(tmp_path / "logs"),
            "filename": "telegram-bot.log",
            "level": "INVALID",
            "max_bytes": 1024,
            "backup_count": 3,
        }
    }

    with pytest.raises(ConfigurationError):
        main_module.setup_logging(config)


def test_main_entry_point_runs_successfully(monkeypatch):
    """Comprueba la ejecución directa sin errores."""

    def fake_run(coroutine):
        coroutine.close()

    run_mock = MagicMock(side_effect=fake_run)
    monkeypatch.setattr(asyncio, "run", run_mock)

    runpy.run_path(
        main_module.__file__,
        run_name="__main__",
    )

    run_mock.assert_called_once()


def test_main_entry_point_handles_configuration_error(monkeypatch):
    """Comprueba el tratamiento de errores de configuración."""

    def fake_run(coroutine):
        coroutine.close()
        raise ConfigurationError("Configuración incorrecta")

    run_mock = MagicMock(side_effect=fake_run)
    basic_config_mock = MagicMock()
    error_mock = MagicMock()
    exit_mock = MagicMock()

    monkeypatch.setattr(asyncio, "run", run_mock)
    monkeypatch.setattr(logging, "basicConfig", basic_config_mock)
    monkeypatch.setattr(logging, "error", error_mock)
    monkeypatch.setattr("sys.exit", exit_mock)

    runpy.run_path(
        main_module.__file__,
        run_name="__main__",
    )

    basic_config_mock.assert_called_once_with(level=logging.ERROR)
    error_mock.assert_called_once()
    exit_mock.assert_called_once_with(1)


def test_main_entry_point_handles_keyboard_interrupt(monkeypatch):
    """Comprueba el tratamiento de una interrupción manual."""

    def fake_run(coroutine):
        coroutine.close()
        raise KeyboardInterrupt

    run_mock = MagicMock(side_effect=fake_run)
    info_mock = MagicMock()

    monkeypatch.setattr(asyncio, "run", run_mock)
    monkeypatch.setattr(logging, "info", info_mock)

    runpy.run_path(
        main_module.__file__,
        run_name="__main__",
    )

    info_mock.assert_called_once_with(
        "Aplicación detenida manualmente."
    )


def test_main_entry_point_handles_unexpected_error(monkeypatch):
    """Comprueba el tratamiento de errores inesperados."""

    def fake_run(coroutine):
        coroutine.close()
        raise RuntimeError("Error inesperado de prueba")

    run_mock = MagicMock(side_effect=fake_run)
    exception_mock = MagicMock()
    exit_mock = MagicMock()

    monkeypatch.setattr(asyncio, "run", run_mock)
    monkeypatch.setattr(logging, "exception", exception_mock)
    monkeypatch.setattr("sys.exit", exit_mock)

    runpy.run_path(
        main_module.__file__,
        run_name="__main__",
    )

    exception_mock.assert_called_once()
    exit_mock.assert_called_once_with(1)