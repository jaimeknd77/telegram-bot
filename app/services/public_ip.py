"""Servicio para consultar y validar la dirección IP pública."""

import asyncio
import ipaddress
import logging

import aiohttp


logger = logging.getLogger(__name__)

IP_PROVIDER_URL = "https://api.ipify.org"


class PublicIPError(Exception):
    """Error durante la consulta de la dirección IP pública."""


async def get_public_ip(
    session: aiohttp.ClientSession | None = None,
    timeout_seconds: int = 10,
    max_attempts: int = 3,
    delay_seconds: int = 2,
    max_delay_seconds: int = 10,
) -> str:
    """
    Consulta la dirección IPv4 pública con reintentos.

    Args:
        session: Sesión HTTP opcional reutilizable.
        timeout_seconds: Tiempo máximo por petición.
        max_attempts: Número máximo de intentos.
        delay_seconds: Espera inicial entre intentos.
        max_delay_seconds: Espera máxima entre intentos.

    Returns:
        Dirección IPv4 pública validada.

    Raises:
        PublicIPError: Si todos los intentos fallan.
        ValueError: Si los parámetros no son válidos.
    """

    _validate_parameters(
        timeout_seconds,
        max_attempts,
        delay_seconds,
        max_delay_seconds,
    )

    last_error = None

    for attempt in range(1, max_attempts + 1):
        try:
            if session is None:
                timeout = aiohttp.ClientTimeout(
                    total=timeout_seconds
                )

                async with aiohttp.ClientSession(
                    timeout=timeout
                ) as temporary_session:
                    return await _request_public_ip(
                        temporary_session,
                        timeout_seconds,
                    )

            return await _request_public_ip(
                session,
                timeout_seconds,
            )

        except PublicIPError as exc:
            last_error = exc

            logger.warning(
                "Consulta de IP fallida "
                "(intento %s/%s): %s",
                attempt,
                max_attempts,
                exc,
            )

            if attempt < max_attempts:
                delay = min(
                    delay_seconds * (2 ** (attempt - 1)),
                    max_delay_seconds,
                )

                await asyncio.sleep(delay)

    raise PublicIPError(
        "No se pudo obtener la dirección IP pública "
        f"después de {max_attempts} intentos."
    ) from last_error


def _validate_parameters(
    timeout_seconds: int,
    max_attempts: int,
    delay_seconds: int,
    max_delay_seconds: int,
) -> None:
    """Valida los parámetros de consulta y reintentos."""

    parameters = {
        "timeout_seconds": timeout_seconds,
        "max_attempts": max_attempts,
        "delay_seconds": delay_seconds,
        "max_delay_seconds": max_delay_seconds,
    }

    for name, value in parameters.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
        ):
            raise ValueError(
                f"{name} debe ser un entero no negativo."
            )

    if timeout_seconds < 1:
        raise ValueError(
            "timeout_seconds debe ser mayor que cero."
        )

    if max_attempts < 1:
        raise ValueError(
            "max_attempts debe ser mayor que cero."
        )

    if max_delay_seconds < delay_seconds:
        raise ValueError(
            "max_delay_seconds no puede ser menor "
            "que delay_seconds."
        )


async def _request_public_ip(
    session: aiohttp.ClientSession,
    timeout_seconds: int,
) -> str:
    """Realiza la petición HTTP y valida la respuesta."""

    try:
        timeout = aiohttp.ClientTimeout(
            total=timeout_seconds
        )

        async with session.get(
            IP_PROVIDER_URL,
            timeout=timeout,
        ) as response:
            response.raise_for_status()
            response_text = await response.text()

    except aiohttp.ClientResponseError as exc:
        raise PublicIPError(
            "El proveedor de IP devolvió una respuesta "
            f"HTTP no válida: {exc.status}."
        ) from exc

    except aiohttp.ClientError as exc:
        raise PublicIPError(
            "Error de comunicación con el proveedor de IP."
        ) from exc

    except asyncio.TimeoutError as exc:
        raise PublicIPError(
            "Se agotó el tiempo de espera al consultar la IP."
        ) from exc

    ip_address = response_text.strip()

    try:
        parsed_ip = ipaddress.ip_address(ip_address)

    except ValueError as exc:
        raise PublicIPError(
            "El proveedor devolvió una dirección IP no válida."
        ) from exc

    if parsed_ip.version != 4 or not parsed_ip.is_global:
        raise PublicIPError(
            "La respuesta no contiene una dirección IPv4 pública."
        )

    return str(parsed_ip)
