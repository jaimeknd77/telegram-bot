"""Pruebas automatizadas del servicio de consulta de IP pública."""

import asyncio

import aiohttp
import pytest

from app.services.public_ip import (
    PublicIPError,
    get_public_ip,
)


class FakeResponse:
    """Simula una respuesta HTTP."""

    def __init__(
        self,
        body: str = "",
        status: int = 200,
    ) -> None:
        self.body = body
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise aiohttp.ClientResponseError(
                request_info=None,
                history=(),
                status=self.status,
            )

    async def text(self) -> str:
        return self.body


class FakeSession:
    """Simula una sesión HTTP con respuestas programadas."""

    def __init__(self, responses: list) -> None:
        self.responses = responses
        self.calls = 0
        self.last_url = None
        self.last_timeout = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    def get(self, url: str, *, timeout=None):
        self.calls += 1
        self.last_url = url
        self.last_timeout = timeout

        response = self.responses.pop(0)

        if isinstance(response, Exception):
            raise response

        return response


@pytest.mark.asyncio
async def test_get_public_ip_returns_valid_ipv4():
    """Devuelve correctamente una IPv4 pública."""

    session = FakeSession([
        FakeResponse("8.8.8.8\n"),
    ])

    result = await get_public_ip(session=session)

    assert result == "8.8.8.8"
    assert session.calls == 1
    assert session.last_url == "https://api.ipify.org"
    assert session.last_timeout.total == 10


@pytest.mark.asyncio
async def test_get_public_ip_rejects_ipv6():
    """Rechaza una dirección IPv6."""

    session = FakeSession([
        FakeResponse("2001:4860:4860::8888"),
    ])

    with pytest.raises(PublicIPError):
        await get_public_ip(
            session=session,
            max_attempts=1,
        )

    assert session.calls == 1


@pytest.mark.asyncio
async def test_get_public_ip_rejects_private_ip():
    """Rechaza una dirección IP privada."""

    session = FakeSession([
        FakeResponse("192.168.1.10"),
    ])

    with pytest.raises(PublicIPError):
        await get_public_ip(
            session=session,
            max_attempts=1,
        )

    assert session.calls == 1


@pytest.mark.asyncio
async def test_get_public_ip_rejects_invalid_response():
    """Rechaza una respuesta que no contiene una IP válida."""

    session = FakeSession([
        FakeResponse("respuesta no válida"),
    ])

    with pytest.raises(PublicIPError):
        await get_public_ip(
            session=session,
            max_attempts=1,
        )

    assert session.calls == 1


@pytest.mark.asyncio
async def test_get_public_ip_handles_http_error():
    """Gestiona correctamente los errores HTTP."""

    session = FakeSession([
        FakeResponse(status=503),
    ])

    with pytest.raises(PublicIPError):
        await get_public_ip(
            session=session,
            max_attempts=1,
        )

    assert session.calls == 1


@pytest.mark.asyncio
async def test_get_public_ip_retries_after_connection_error(
    monkeypatch,
):
    """Reintenta la consulta después de un error de conexión."""

    session = FakeSession([
        aiohttp.ClientConnectionError("Error de conexión"),
        FakeResponse("1.1.1.1"),
    ])

    async def fake_sleep(delay):
        return None

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    result = await get_public_ip(
        session=session,
        max_attempts=3,
        delay_seconds=2,
        max_delay_seconds=10,
    )

    assert result == "1.1.1.1"
    assert session.calls == 2


@pytest.mark.asyncio
async def test_get_public_ip_fails_after_all_attempts(
    monkeypatch,
):
    """Falla cuando se agotan todos los intentos."""

    session = FakeSession([
        aiohttp.ClientConnectionError("Error 1"),
        aiohttp.ClientConnectionError("Error 2"),
        aiohttp.ClientConnectionError("Error 3"),
    ])

    async def fake_sleep(delay):
        return None

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    with pytest.raises(PublicIPError):
        await get_public_ip(
            session=session,
            max_attempts=3,
            delay_seconds=2,
            max_delay_seconds=10,
        )

    assert session.calls == 3


@pytest.mark.asyncio
async def test_get_public_ip_rejects_invalid_parameters():
    """Rechaza parámetros de configuración incorrectos."""

    with pytest.raises(ValueError):
        await get_public_ip(timeout_seconds=0)

    with pytest.raises(ValueError):
        await get_public_ip(max_attempts=0)

    with pytest.raises(ValueError):
        await get_public_ip(delay_seconds=-1)

    with pytest.raises(ValueError):
        await get_public_ip(
            delay_seconds=5,
            max_delay_seconds=2,
        )


@pytest.mark.asyncio
async def test_get_public_ip_creates_temporary_session(
    monkeypatch,
):
    """Crea una sesión HTTP cuando no se proporciona ninguna."""

    session = FakeSession([
        FakeResponse("8.8.4.4"),
    ])

    def fake_client_session(*, timeout):
        assert isinstance(timeout, aiohttp.ClientTimeout)
        assert timeout.total == 10
        return session

    monkeypatch.setattr(
        aiohttp,
        "ClientSession",
        fake_client_session,
    )

    result = await get_public_ip(
        timeout_seconds=10,
        max_attempts=1,
    )

    assert result == "8.8.4.4"
    assert session.calls == 1
    assert session.last_timeout.total == 10


@pytest.mark.asyncio
async def test_get_public_ip_handles_timeout():
    """Gestiona el timeout con una sesión reutilizable."""

    session = FakeSession([
        asyncio.TimeoutError("Tiempo de espera agotado"),
    ])

    with pytest.raises(PublicIPError, match="No se pudo obtener la dirección IP pública",):
        await get_public_ip(
            session=session,
            timeout_seconds=5,
            max_attempts=1,
        )

    assert session.calls == 1
    assert session.last_timeout.total == 5


@pytest.mark.asyncio
async def test_get_public_ip_uses_exponential_backoff(
    monkeypatch,
):
    """Aplica esperas exponenciales respetando el límite máximo."""

    session = FakeSession([
        aiohttp.ClientConnectionError("Error 1"),
        aiohttp.ClientConnectionError("Error 2"),
        aiohttp.ClientConnectionError("Error 3"),
        FakeResponse("8.8.8.8"),
    ])

    delays = []

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    result = await get_public_ip(
        session=session,
        max_attempts=4,
        delay_seconds=2,
        max_delay_seconds=5,
    )

    assert result == "8.8.8.8"
    assert session.calls == 4
    assert delays == [2, 4, 5]
