"""Planificador de la monitorización de la IP pública."""

import asyncio
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.monitoring.public_ip_monitor import check_public_ip


logger = logging.getLogger(__name__)


def _is_night_mode_active(
    now: datetime,
    config: dict,
) -> bool:
    """Determina si la monitorización debe pausarse por el modo noche."""

    night_mode = config["night_mode"]

    if (
        not night_mode["enabled"]
        or not night_mode["pause_monitoring"]
    ):
        return False

    current_time = now.time().replace(tzinfo=None)
    start_time = datetime.strptime(
        night_mode["start_time"],
        "%H:%M",
    ).time()
    end_time = datetime.strptime(
        night_mode["end_time"],
        "%H:%M",
    ).time()

    # Un horario con inicio y fin iguales no establece una pausa.
    if start_time == end_time:
        return False

    if start_time < end_time:
        return start_time <= current_time < end_time

    # Horario nocturno que atraviesa la medianoche.
    return (
        current_time >= start_time
        or current_time < end_time
    )


def _seconds_until_next_quarter(now: datetime) -> float:
    """Calcula los segundos hasta el siguiente cuarto de hora."""

    minutes_to_add = 15 - (now.minute % 15)

    return (
        minutes_to_add * 60
        - now.second
        - now.microsecond / 1_000_000
    )


async def _perform_periodic_check(config: dict) -> None:
    """Realiza una comprobación periódica y registra su resultado."""

    try:
        state = await check_public_ip(config)

        logger.info(
            "Comprobación periódica de IP pública completada: %s",
            state.current.ip,
        )

    except Exception:
        logger.exception(
            "Error durante la comprobación periódica de IP pública."
        )


async def run_public_ip_scheduler(config: dict) -> None:
    """Ejecuta la monitorización periódica alineada con el reloj."""

    monitoring_config = config["monitoring"]["public_ip"]

    if not monitoring_config["enabled"]:
        logger.info(
            "La monitorización periódica de IP pública está desactivada."
        )
        return

    interval_minutes = monitoring_config["interval_minutes"]

    if interval_minutes != 15:
        logger.warning(
            "El planificador utiliza cuartos de hora fijos. "
            "El intervalo configurado (%s minutos) no modifica "
            "esa cadencia.",
            interval_minutes,
        )

    local_timezone = ZoneInfo(config["night_mode"]["timezone"])

    logger.info(
        "Planificador de IP pública iniciado. "
        "Las consultas periódicas se realizarán a :00, :15, :30 y :45."
    )

    # Primera consulta al iniciar el servicio, salvo pausa nocturna.
    now_utc = datetime.now(timezone.utc)
    now_local = now_utc.astimezone(local_timezone)

    if _is_night_mode_active(now_local, config):
        logger.info(
            "La monitorización periódica está pausada por el modo noche."
        )
    else:
        await _perform_periodic_check(config)

    while True:
        # La cadencia se calcula en UTC para evitar problemas con el DST.
        now_utc = datetime.now(timezone.utc)
        delay = _seconds_until_next_quarter(now_utc)

        await asyncio.sleep(delay)

        # Convertimos a hora local únicamente para comprobar el modo noche.
        now_utc = datetime.now(timezone.utc)
        now_local = now_utc.astimezone(local_timezone)

        if _is_night_mode_active(now_local, config):
            logger.debug(
                "Comprobación periódica omitida por el modo noche."
            )
            continue

        await _perform_periodic_check(config)
