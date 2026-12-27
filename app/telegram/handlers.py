"""Manejadores de comandos del bot de Telegram."""

import logging

from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import ContextTypes

from app.monitoring.public_ip_monitor import (
    PublicIPMonitorError,
    check_public_ip,
)


logger = logging.getLogger(__name__)


async def start_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Muestra la bienvenida y los comandos registrados."""

    if update.effective_message is None:
        return

    config = context.application.bot_data["config"]
    welcome_message = config["telegram"]["welcome_message"]
    command_descriptions = context.application.bot_data[
        "command_descriptions"
    ]

    commands_text = "\n".join(
        f"/{name} — {description}"
        for name, description in command_descriptions
    )

    response = (
        f"{welcome_message.rstrip()}"
        "\n\nComandos disponibles:\n"
        f"{commands_text}"
    )

    await update.effective_message.reply_text(response)


async def ip_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Consulta y muestra el estado actual de la IP pública."""

    if update.effective_message is None:
        return

    config = context.application.bot_data["config"]

    try:
        state = await check_public_ip(config)

    except PublicIPMonitorError:
        logger.exception(
            "No se pudo atender el comando /ip."
        )

        await update.effective_message.reply_text(
            "No ha sido posible consultar la IP pública. "
            "Inténtalo de nuevo más tarde."
        )
        return

    timezone_name = config["night_mode"]["timezone"]
    local_timezone = ZoneInfo(timezone_name)

    checked_at = state.current.recorded_at.astimezone(
        local_timezone
    )

    changed_at = state.since_last_change.recorded_at.astimezone(
        local_timezone
    )

    response = (
        "Estado de la IP pública\n\n"
        f"IP actual: {state.current.ip}\n"
        f"Última consulta: {checked_at:%d/%m/%Y %H:%M:%S}\n"
        f"IP vigente desde: {changed_at:%d/%m/%Y %H:%M:%S}"
    )

    if state.previous is not None:
        previous_at = state.previous.recorded_at.astimezone(
            local_timezone
        )

        response += (
            "\n\nIP anterior: "
            f"{state.previous.ip}\n"
            "Estuvo vigente desde: "
            f"{previous_at:%d/%m/%Y %H:%M:%S}"
        )

    await update.effective_message.reply_text(response)
