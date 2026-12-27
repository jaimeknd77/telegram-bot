"""Carga y validación de la configuración de la aplicación."""

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = PROJECT_ROOT / "config.yaml"


class ConfigurationError(Exception):
    """Error relacionado con la configuración de la aplicación."""


def _require_dict(
    parent: dict[str, Any],
    key: str,
    section: str,
) -> dict[str, Any]:
    """Comprueba que una sección existe y contiene un diccionario."""

    value = parent.get(key)

    if not isinstance(value, dict):
        raise ConfigurationError(
            f"La sección '{section}.{key}' debe ser un objeto."
        )

    return value


def _require_bool(
    section: dict[str, Any],
    key: str,
    section_name: str,
) -> None:
    """Comprueba que un parámetro sea booleano."""

    value = section.get(key)

    if not isinstance(value, bool):
        raise ConfigurationError(
            f"'{section_name}.{key}' debe ser true o false."
        )


def _require_integer(
    section: dict[str, Any],
    key: str,
    section_name: str,
    minimum: int = 0,
) -> None:
    """Comprueba que un parámetro sea un entero válido."""

    value = section.get(key)

    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
    ):
        raise ConfigurationError(
            f"'{section_name}.{key}' debe ser un entero "
            f"mayor o igual que {minimum}."
        )


def _require_time(
    section: dict[str, Any],
    key: str,
    section_name: str,
) -> None:
    """Comprueba que un horario tenga formato HH:MM."""

    value = section.get(key)

    if (
        not isinstance(value, str)
        or re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value) is None
    ):
        raise ConfigurationError(
            f"'{section_name}.{key}' debe tener formato HH:MM."
        )

    try:
        datetime.strptime(value, "%H:%M")
    except ValueError as exc:
        raise ConfigurationError(
            f"'{section_name}.{key}' debe tener formato HH:MM."
        ) from exc


def load_config(
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Carga y valida la configuración YAML."""

    path = config_path or CONFIG_FILE

    if not path.is_file():
        raise ConfigurationError(
            f"No se encuentra el archivo de configuración: {path}"
        )

    try:
        with path.open("r", encoding="utf-8") as file:
            config = yaml.safe_load(file)

    except yaml.YAMLError as exc:
        raise ConfigurationError(
            f"El archivo YAML contiene errores: {exc}"
        ) from exc

    except OSError as exc:
        raise ConfigurationError(
            f"No se pudo leer el archivo de configuración: {exc}"
        ) from exc

    if not isinstance(config, dict):
        raise ConfigurationError(
            "La configuración debe contener un objeto YAML."
        )

    validate_config(config)

    return config


def validate_config(config: dict[str, Any]) -> None:
    """Valida las secciones y parámetros de configuración."""

    required_sections = (
        "monitoring",
        "night_mode",
        "telegram",
        "retries",
        "notifications",
        "logging",
    )

    for section_name in required_sections:
        if not isinstance(config.get(section_name), dict):
            raise ConfigurationError(
                f"Falta la sección obligatoria: {section_name}"
            )

    # MONITORIZACIÓN

    monitoring = config["monitoring"]

    public_ip = _require_dict(
        monitoring,
        "public_ip",
        "monitoring",
    )

    _require_bool(public_ip, "enabled", "monitoring.public_ip")

    _require_integer(
        public_ip,
        "interval_minutes",
        "monitoring.public_ip",
        minimum=1,
    )

    # MODO NOCHE

    night_mode = config["night_mode"]

    _require_bool(night_mode, "enabled", "night_mode")

    _require_bool(
        night_mode,
        "pause_monitoring",
        "night_mode",
    )

    _require_time(night_mode, "start_time", "night_mode")
    _require_time(night_mode, "end_time", "night_mode")

    timezone = night_mode.get("timezone")

    if not isinstance(timezone, str) or not timezone.strip():
        raise ConfigurationError(
            "night_mode.timezone debe contener una zona horaria."
        )

    try:
        ZoneInfo(timezone)

    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ConfigurationError(
            f"La zona horaria '{timezone}' no es válida."
        ) from exc

    # TELEGRAM

    telegram = config["telegram"]

    _require_integer(
        telegram,
        "polling_timeout_seconds",
        "telegram",
        minimum=1,
    )

    welcome_message = telegram.get("welcome_message")

    if (
        not isinstance(welcome_message, str)
        or not welcome_message.strip()
    ):
        raise ConfigurationError(
            "telegram.welcome_message debe contener un texto."
        )

    authorized_user_id = os.getenv(
        "TELEGRAM_AUTHORIZED_USER_ID"
    )

    if authorized_user_id is not None:
        if (
            not authorized_user_id.isdigit()
            or int(authorized_user_id) <= 0
        ):
            raise ConfigurationError(
                "TELEGRAM_AUTHORIZED_USER_ID debe ser "
                "un identificador numérico positivo."
            )

    # REINTENTOS

    retries = config["retries"]

    _require_integer(
        retries,
        "max_attempts",
        "retries",
        minimum=1,
    )

    _require_integer(
        retries,
        "delay_seconds",
        "retries",
        minimum=0,
    )

    _require_integer(
        retries,
        "max_delay_seconds",
        "retries",
        minimum=0,
    )

    if retries["max_delay_seconds"] < retries["delay_seconds"]:
        raise ConfigurationError(
            "retries.max_delay_seconds no puede ser menor "
            "que retries.delay_seconds."
        )

    # NOTIFICACIONES

    notifications = config["notifications"]

    _require_bool(notifications, "enabled", "notifications")

    _require_bool(
        notifications,
        "notify_on_ip_change",
        "notifications",
    )

    # LOGGING

    logging_config = config["logging"]

    level = logging_config.get("level")

    if (
        not isinstance(level, str)
        or level.upper() not in {
            "DEBUG",
            "INFO",
            "WARNING",
            "ERROR",
            "CRITICAL",
        }
    ):
        raise ConfigurationError(
            "logging.level debe ser DEBUG, INFO, WARNING, "
            "ERROR o CRITICAL."
        )

    directory = logging_config.get("directory")

    if not isinstance(directory, str) or not directory.strip():
        raise ConfigurationError(
            "logging.directory debe contener una ruta."
        )

    filename = logging_config.get("filename")

    if (
        not isinstance(filename, str)
        or not filename.strip()
        or Path(filename).name != filename
    ):
        raise ConfigurationError(
            "logging.filename debe ser un nombre de archivo válido."
        )

    _require_integer(
        logging_config,
        "max_bytes",
        "logging",
        minimum=1,
    )

    _require_integer(
        logging_config,
        "backup_count",
        "logging",
        minimum=0,
    )
