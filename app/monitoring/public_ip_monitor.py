"""Coordinación de las consultas de IP pública."""

import asyncio
import logging

from datetime import datetime, timedelta, timezone
from typing import Any

from app.services.public_ip import (
    PublicIPError,
    get_public_ip,
)

from app.storage.public_ip_store import (
    PUBLIC_IP_STATE_PATH,
    IPRecord,
    PublicIPState,
    PublicIPStorageError,
    load_public_ip_state,
    save_public_ip_state,
)


logger = logging.getLogger(__name__)

PUBLIC_IP_TIMEOUT_SECONDS = 10

PUBLIC_IP_CACHE_MINUTES = 5

_public_ip_lock: asyncio.Lock | None = None

_public_ip_lock_loop: asyncio.AbstractEventLoop | None = None


class PublicIPMonitorError(Exception):
    """Error durante la coordinación de las consultas de IP."""


def _get_public_ip_lock() -> asyncio.Lock:
    """Obtiene el bloqueo compartido del bucle asíncrono actual."""

    global _public_ip_lock
    global _public_ip_lock_loop

    current_loop = asyncio.get_running_loop()

    if (
        _public_ip_lock is None
        or _public_ip_lock_loop is not current_loop
    ):
        _public_ip_lock = asyncio.Lock()
        _public_ip_lock_loop = current_loop

    return _public_ip_lock


def _is_record_recent(
    checked_at: datetime,
    now: datetime,
) -> bool:
    """Comprueba si un registro tiene cinco minutos o menos."""

    age = now - checked_at

    return (
        timedelta(0)
        <= age
        <= timedelta(minutes=PUBLIC_IP_CACHE_MINUTES)
    )


def _build_updated_state(
    previous_state: PublicIPState | None,
    public_ip: str,
    checked_at: datetime,
) -> PublicIPState:
    """Construye el nuevo estado a partir de una consulta válida."""

    current_record = IPRecord(
        ip=public_ip,
        recorded_at=checked_at,
    )

    if previous_state is None:
        logger.info(
            "Primera consulta válida. Se inicializa el estado de IP pública."
        )

        return PublicIPState(
            current=current_record,
            since_last_change=current_record,
            previous=None,
        )

    if previous_state.current.ip == public_ip:
        logger.info(
            "La IP pública no ha cambiado."
        )

        return PublicIPState(
            current=current_record,
            since_last_change=previous_state.since_last_change,
            previous=previous_state.previous,
        )

    logger.info(
        "Se ha detectado un cambio de IP pública: %s -> %s",
        previous_state.current.ip,
        public_ip,
    )

    return PublicIPState(
        current=current_record,
        since_last_change=current_record,
        previous=previous_state.since_last_change,
    )


async def check_public_ip(
    config: dict[str, Any],
) -> PublicIPState:
    """
    Obtiene y devuelve el estado actualizado de la IP pública.

    Tanto las consultas periódicas como las peticiones bajo demanda
    deben utilizar esta función.

    Antes de consultar al proveedor:

    - Espera a que termine cualquier consulta en curso.
    - Comprueba la antigüedad de la última consulta válida.
    - Reutiliza el estado si la consulta tiene cinco minutos o menos.

    Cuando es necesario consultar al proveedor:

    - Actualiza la IP actual y su fecha de consulta.
    - Conserva la fecha desde el último cambio si la IP no cambia.
    - Si cambia, conserva la IP anterior y su fecha de vigencia.

    Args:
        config: Configuración completa de la aplicación.

    Returns:
        Estado completo de la IP pública.

    Raises:
        PublicIPMonitorError: Si falla la consulta, el almacenamiento
            o la configuración necesaria.
    """

    try:
        retries_config = config["retries"]

        max_attempts = retries_config["max_attempts"]
        delay_seconds = retries_config["delay_seconds"]
        max_delay_seconds = retries_config["max_delay_seconds"]

        logger.info(
            "Esperando disponibilidad para consultar la IP pública."
        )

        async with _get_public_ip_lock():

            now = datetime.now(timezone.utc)

            state = load_public_ip_state(
                PUBLIC_IP_STATE_PATH
            )

            if (
                state is not None
                and _is_record_recent(
                    state.current.recorded_at,
                    now,
                )
            ):
                logger.info(
                    "Se reutiliza la IP guardada (%s). "
                    "Antigüedad igual o inferior a cinco minutos.",
                    state.current.ip,
                )

                return state

            logger.info(
                "Iniciando consulta de IP pública."
            )

            public_ip = await get_public_ip(
                timeout_seconds=PUBLIC_IP_TIMEOUT_SECONDS,
                max_attempts=max_attempts,
                delay_seconds=delay_seconds,
                max_delay_seconds=max_delay_seconds,
            )

            checked_at = datetime.now(timezone.utc)

            updated_state = _build_updated_state(
                previous_state=state,
                public_ip=public_ip,
                checked_at=checked_at,
            )

            save_public_ip_state(
                state=updated_state,
                path=PUBLIC_IP_STATE_PATH,
            )

            logger.info(
                "Consulta de IP pública completada correctamente: %s",
                public_ip,
            )

            return updated_state

    except PublicIPMonitorError:
        raise

    except PublicIPError as exc:
        logger.error(
            "No se pudo consultar la IP pública: %s",
            exc,
        )

        raise PublicIPMonitorError(
            "No se pudo consultar la dirección IP pública."
        ) from exc

    except PublicIPStorageError as exc:
        logger.error(
            "Error de almacenamiento de IP pública: %s",
            exc,
        )

        raise PublicIPMonitorError(
            "No se pudo acceder al registro de IP pública."
        ) from exc

    except (KeyError, TypeError) as exc:
        logger.exception(
            "La configuración necesaria para consultar la IP no es válida."
        )

        raise PublicIPMonitorError(
            "La configuración de consulta de IP no es válida."
        ) from exc
