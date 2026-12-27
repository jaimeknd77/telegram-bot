"""Persistencia del estado de la IP pública."""

import ipaddress
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

PUBLIC_IP_STATE_PATH = PROJECT_ROOT / "data" / "public_ip.json"


class PublicIPStorageError(Exception):
    """Error durante la persistencia del estado de la IP pública."""


@dataclass(frozen=True)
class IPRecord:
    """Representa una IP y la fecha asociada a su registro."""

    ip: str
    recorded_at: datetime


@dataclass(frozen=True)
class PublicIPState:
    """Contiene los tres registros persistentes de IP pública.

    current:
        IP consultada y fecha de la última consulta válida.

    since_last_change:
        IP vigente desde el último cambio detectado y fecha de detección.

    previous:
        IP que estaba vigente antes del último cambio y fecha desde la
        que estaba vigente. Es None cuando todavía no se ha detectado
        ningún cambio.
    """

    current: IPRecord
    since_last_change: IPRecord
    previous: IPRecord | None = None


def _validate_ip(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("La dirección IP debe ser texto.")

    parsed_ip = ipaddress.ip_address(value)

    if parsed_ip.version != 4 or not parsed_ip.is_global:
        raise ValueError("La dirección IP no es una IPv4 pública.")

    return str(parsed_ip)


def _validate_datetime(value: Any) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError("La fecha debe ser un objeto datetime.")

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("La fecha debe incluir zona horaria.")

    return value


def _parse_record(
    value: Any,
    timestamp_key: str,
) -> IPRecord:
    if not isinstance(value, dict):
        raise ValueError("El registro debe ser un objeto JSON.")

    ip_value = _validate_ip(value["ip"])

    timestamp_value = value[timestamp_key]

    if not isinstance(timestamp_value, str):
        raise ValueError("La fecha debe ser texto.")

    timestamp = datetime.fromisoformat(timestamp_value)
    _validate_datetime(timestamp)

    return IPRecord(
        ip=ip_value,
        recorded_at=timestamp,
    )


def _validate_state(state: PublicIPState) -> None:
    if not isinstance(state, PublicIPState):
        raise ValueError("El estado debe ser un PublicIPState.")

    for record in (
        state.current,
        state.since_last_change,
    ):
        if not isinstance(record, IPRecord):
            raise ValueError("El registro de IP no es válido.")

        _validate_ip(record.ip)
        _validate_datetime(record.recorded_at)

    if state.current.ip != state.since_last_change.ip:
        raise ValueError(
            "La IP actual debe coincidir con la IP desde el último cambio."
        )

    if state.current.recorded_at < state.since_last_change.recorded_at:
        raise ValueError(
            "La última consulta no puede ser anterior al último cambio."
        )

    if state.previous is not None:
        if not isinstance(state.previous, IPRecord):
            raise ValueError("El registro de IP anterior no es válido.")

        _validate_ip(state.previous.ip)
        _validate_datetime(state.previous.recorded_at)

        if state.previous.ip == state.since_last_change.ip:
            raise ValueError(
                "La IP anterior debe ser distinta de la IP actual."
            )

        if (
            state.previous.recorded_at
            > state.since_last_change.recorded_at
        ):
            raise ValueError(
                "La IP anterior no puede tener una fecha posterior "
                "al último cambio."
            )


def load_public_ip_state(
    path: Path = PUBLIC_IP_STATE_PATH,
) -> PublicIPState | None:
    """Carga el estado persistido.

    Devuelve None si el archivo todavía no existe.
    """

    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise PublicIPStorageError(
            "No se pudo leer el estado de la IP pública."
        ) from exc

    try:
        data: Any = json.loads(content)

        if not isinstance(data, dict):
            raise ValueError("El estado debe ser un objeto JSON.")

        current = _parse_record(
            data["current"],
            "checked_at",
        )

        since_last_change = _parse_record(
            data["since_last_change"],
            "changed_at",
        )

        previous_data = data["previous"]

        previous = (
            None
            if previous_data is None
            else _parse_record(previous_data, "changed_at")
        )

        state = PublicIPState(
            current=current,
            since_last_change=since_last_change,
            previous=previous,
        )

        _validate_state(state)

        return state

    except (
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise PublicIPStorageError(
            "El estado de la IP pública contiene datos no válidos."
        ) from exc


def save_public_ip_state(
    state: PublicIPState,
    path: Path = PUBLIC_IP_STATE_PATH,
) -> None:
    """Guarda los tres registros mediante escritura atómica."""

    try:
        _validate_state(state)

        data = {
            "current": {
                "ip": state.current.ip,
                "checked_at": state.current.recorded_at.isoformat(),
            },
            "since_last_change": {
                "ip": state.since_last_change.ip,
                "changed_at": (
                    state.since_last_change.recorded_at.isoformat()
                ),
            },
            "previous": (
                None
                if state.previous is None
                else {
                    "ip": state.previous.ip,
                    "changed_at": state.previous.recorded_at.isoformat(),
                }
            ),
        }

        path.parent.mkdir(parents=True, exist_ok=True)

        temporary_path = path.with_name(path.name + ".tmp")

        try:
            temporary_path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            temporary_path.replace(path)

        except OSError:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                logger.exception(
                    "No se pudo limpiar el archivo temporal de IP pública."
                )
            raise

    except (OSError, TypeError, ValueError) as exc:
        raise PublicIPStorageError(
            "No se pudo guardar el estado de la IP pública."
        ) from exc
