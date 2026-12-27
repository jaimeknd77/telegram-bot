"""Inicialización y ciclo de vida del bot de Telegram."""

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable

from telegram import BotCommand, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)

from app.core.config import ConfigurationError
from app.telegram.handlers import ip_command, start_command


logger = logging.getLogger(__name__)

CommandCallback = Callable[
    [Update, ContextTypes.DEFAULT_TYPE],
    Awaitable[None],
]

# Fuente única para registrar los comandos del bot.
# Para añadir un comando futuro, se incorpora aquí su nombre,
# descripción y función manejadora.
COMMANDS: tuple[tuple[str, str, CommandCallback], ...] = (
    (
        "start",
        "Mostrar la bienvenida y los comandos disponibles.",
        start_command,
    ),
    (
        "ip",
        "Consultar la dirección IP pública.",
        ip_command,
    ),
)


async def _execute_authorized_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    handler: CommandCallback,
) -> None:
    """Ejecuta un comando solo para el usuario autorizado en privado."""
    authorized_user_id = context.application.bot_data[
        "authorized_user_id"
    ]
    user = update.effective_user

    if user is None or user.id != authorized_user_id:
        logger.warning(
            "Se ha ignorado un comando de un usuario no autorizado."
        )
        return

    chat = update.effective_chat

    if chat is None:
        return

    if chat.type != "private":
        logger.warning(
            "Se ha ignorado un comando recibido fuera de un chat privado."
        )
        return

    await handler(update, context)


async def _authorize_user(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Mantiene el manejador de autorización específico de /ip."""
    await _execute_authorized_command(
        update,
        context,
        ip_command,
    )


def _create_authorized_handler(
    handler: CommandCallback,
) -> CommandCallback:
    """Crea un manejador protegido para un comando."""
    async def authorized_handler(
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        await _execute_authorized_command(
            update,
            context,
            handler,
        )

    return authorized_handler


def load_telegram_settings() -> tuple[str, int]:
    """Valida y obtiene las credenciales de Telegram."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    authorized_user_id = os.getenv("TELEGRAM_AUTHORIZED_USER_ID")

    if not token:
        raise ConfigurationError(
            "No se ha configurado TELEGRAM_BOT_TOKEN."
        )

    if not authorized_user_id:
        raise ConfigurationError(
            "No se ha configurado TELEGRAM_AUTHORIZED_USER_ID."
        )

    try:
        user_id = int(authorized_user_id)
    except ValueError as exc:
        raise ConfigurationError(
            "TELEGRAM_AUTHORIZED_USER_ID debe ser un número entero."
        ) from exc

    if user_id <= 0:
        raise ConfigurationError(
            "TELEGRAM_AUTHORIZED_USER_ID debe ser positivo."
        )

    return token, user_id


async def run_telegram_bot(
    config: dict,
    token: str,
    authorized_user_id: int,
) -> None:
    """Inicia el bot y mantiene activo el polling."""
    application = (
        Application.builder()
        .token(token)
        .build()
    )

    command_descriptions = [
        (name, description)
        for name, description, _ in COMMANDS
    ]

    application.bot_data["config"] = config
    application.bot_data["authorized_user_id"] = authorized_user_id
    application.bot_data["command_descriptions"] = (
        command_descriptions
    )

    for name, _, handler in COMMANDS:
        application.add_handler(
            CommandHandler(
                name,
                _create_authorized_handler(handler),
            )
        )

    initialized = False
    started = False
    polling_started = False

    try:
        await application.initialize()
        initialized = True

        # Publica en Telegram los mismos comandos que utiliza /start.
        await application.bot.set_my_commands(
            [
                BotCommand(command=name, description=description)
                for name, description in command_descriptions
            ]
        )

        await application.start()
        started = True

        if application.updater is None:
            raise RuntimeError(
                "La aplicación de Telegram no dispone de updater."
            )

        await application.updater.start_polling(
            timeout=config["telegram"]["polling_timeout_seconds"],
            allowed_updates=Update.ALL_TYPES,
        )
        polling_started = True

        logger.info("Bot de Telegram iniciado correctamente.")
        await asyncio.Event().wait()

    finally:
        if polling_started and application.updater is not None:
            await application.updater.stop()

        if started:
            await application.stop()

        if initialized:
            await application.shutdown()

        logger.info("Bot de Telegram detenido.")
