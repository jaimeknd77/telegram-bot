"""Pruebas de carga y validación de la configuración."""

from copy import deepcopy
from pathlib import Path
from unittest.mock import mock_open

import pytest

from app.core import config as config_module
from app.core.config import ConfigurationError, load_config, validate_config


@pytest.fixture
def valid_config():
    """Devuelve una configuración completa y válida."""
    return {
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
            "welcome_message": "¡Hola! Soy Monitor IP.",
        },
        "retries": {
            "max_attempts": 3,
            "delay_seconds": 2,
            "max_delay_seconds": 10,
        },
        "notifications": {
            "enabled": False,
            "notify_on_ip_change": False,
        },
        "logging": {
            "level": "INFO",
            "directory": "logs",
            "filename": "telegram-bot.log",
            "max_bytes": 5242880,
            "backup_count": 3,
        },
    }


def assert_invalid(valid_config, section, key, value, message, nested_key=None):
    """Comprueba que un valor incorrecto provoca ConfigurationError."""
    config = deepcopy(valid_config)

    if nested_key is None:
        config[section][key] = value
    else:
        config[section][nested_key][key] = value

    with pytest.raises(ConfigurationError, match=message):
        validate_config(config)


def test_validate_config_accepts_valid_configuration(valid_config, monkeypatch):
    """Acepta una configuración completa sin identificador de Telegram."""
    monkeypatch.delenv("TELEGRAM_AUTHORIZED_USER_ID", raising=False)
    validate_config(valid_config)


@pytest.mark.parametrize(
    "section",
    ["monitoring", "night_mode", "telegram", "retries", "notifications", "logging"],
)
@pytest.mark.parametrize("value", [None, [], "incorrecto"])
def test_validate_config_rejects_missing_or_invalid_sections(valid_config, section, value):
    """Rechaza las secciones obligatorias que no son diccionarios."""
    config = deepcopy(valid_config)
    config[section] = value

    with pytest.raises(ConfigurationError, match="sección obligatoria"):
        validate_config(config)


def test_validate_config_rejects_missing_public_ip_section(valid_config):
    """Rechaza la ausencia de monitoring.public_ip."""
    config = deepcopy(valid_config)
    del config["monitoring"]["public_ip"]

    with pytest.raises(ConfigurationError, match="monitoring.public_ip"):
        validate_config(config)


@pytest.mark.parametrize(
    ("section", "key", "section_name"),
    [
        ("night_mode", "enabled", "night_mode"),
        ("night_mode", "pause_monitoring", "night_mode"),
        ("notifications", "enabled", "notifications"),
        ("notifications", "notify_on_ip_change", "notifications"),
        ("public_ip", "enabled", "monitoring.public_ip"),
    ],
)
@pytest.mark.parametrize("value", [None, "true", 1, 0])
def test_validate_config_rejects_invalid_booleans(
    valid_config, section, key, section_name, value
):
    """Rechaza valores que no sean booleanos."""
    if section == "public_ip":
        assert_invalid(
            valid_config, "monitoring", key, value,
            rf"{section_name}\.{key}", nested_key="public_ip",
        )
    else:
        assert_invalid(
            valid_config, section, key, value,
            rf"{section_name}\.{key}",
        )


@pytest.mark.parametrize(
    ("section", "key", "minimum", "nested_key"),
    [
        ("monitoring", "interval_minutes", 1, "public_ip"),
        ("telegram", "polling_timeout_seconds", 1, None),
        ("retries", "max_attempts", 1, None),
        ("retries", "delay_seconds", 0, None),
        ("retries", "max_delay_seconds", 0, None),
        ("logging", "max_bytes", 1, None),
        ("logging", "backup_count", 0, None),
    ],
)
@pytest.mark.parametrize("value", [True, False, "1", 1.5, None])
def test_validate_config_rejects_non_integer_values(
    valid_config, section, key, minimum, nested_key, value
):
    """Rechaza booleanos, textos, decimales y valores nulos."""
    section_name = "monitoring.public_ip" if nested_key else section

    assert_invalid(
        valid_config,
        section,
        key,
        value,
        rf"{section_name}\.{key}",
        nested_key=nested_key,
    )


@pytest.mark.parametrize(
    ("section", "key", "minimum", "nested_key"),
    [
        ("monitoring", "interval_minutes", 1, "public_ip"),
        ("telegram", "polling_timeout_seconds", 1, None),
        ("retries", "max_attempts", 1, None),
        ("logging", "max_bytes", 1, None),
    ],
)
def test_validate_config_rejects_integers_below_minimum(
    valid_config, section, key, minimum, nested_key
):
    """Rechaza enteros inferiores al mínimo permitido."""
    section_name = "monitoring.public_ip" if nested_key else section

    assert_invalid(
        valid_config,
        section,
        key,
        minimum - 1,
        rf"{section_name}\.{key}",
        nested_key=nested_key,
    )


@pytest.mark.parametrize(
    "value",
    [None, "", " ", "24:00", "23:60", "2:30", "12:3", "ab:cd", 123],
)
@pytest.mark.parametrize("key", ["start_time", "end_time"])
def test_validate_config_rejects_invalid_times(valid_config, key, value):
    """Rechaza horarios que no cumplen HH:MM."""
    assert_invalid(
        valid_config, "night_mode", key, value, rf"night_mode\.{key}"
    )


def test_validate_config_wraps_datetime_parsing_error(valid_config, monkeypatch):
    """Cubre el manejo de errores de datetime.strptime."""

    class FakeDateTime:
        @staticmethod
        def strptime(value, format_string):
            raise ValueError("Error de prueba")

    monkeypatch.setattr(config_module, "datetime", FakeDateTime)

    with pytest.raises(ConfigurationError, match="formato HH:MM"):
        validate_config(valid_config)


@pytest.mark.parametrize("value", [None, "", " ", 123])
def test_validate_config_rejects_invalid_timezone(valid_config, value):
    """Rechaza zonas horarias ausentes o que no sean texto."""
    assert_invalid(
        valid_config, "night_mode", "timezone", value, "night_mode.timezone"
    )


@pytest.mark.parametrize(
    "exception",
    [
        config_module.ZoneInfoNotFoundError("zona inexistente"),
        ValueError("zona inválida"),
    ],
)
def test_validate_config_rejects_unknown_timezone(valid_config, monkeypatch, exception):
    """Convierte los errores de ZoneInfo en ConfigurationError."""

    def fake_zone_info(timezone):
        raise exception

    monkeypatch.setattr(config_module, "ZoneInfo", fake_zone_info)

    with pytest.raises(ConfigurationError, match="no es válida"):
        validate_config(valid_config)


@pytest.mark.parametrize(
    "welcome_message", [None, "", " ", 123, False, []]
)
def test_validate_config_rejects_invalid_welcome_message(valid_config, welcome_message):
    """Rechaza bienvenidas incorrectas."""
    assert_invalid(
        valid_config,
        "telegram",
        "welcome_message",
        welcome_message,
        "telegram.welcome_message",
    )


def test_validate_config_rejects_missing_welcome_message(valid_config):
    """Comprueba que la bienvenida es obligatoria."""
    config = deepcopy(valid_config)
    del config["telegram"]["welcome_message"]

    with pytest.raises(ConfigurationError, match="telegram.welcome_message"):
        validate_config(config)


@pytest.mark.parametrize("user_id", ["", "usuario", "-123", "0", "12.5"])
def test_validate_config_rejects_invalid_authorized_user_id(
    valid_config, monkeypatch, user_id
):
    """Rechaza identificadores de Telegram no válidos."""
    monkeypatch.setenv("TELEGRAM_AUTHORIZED_USER_ID", user_id)

    with pytest.raises(ConfigurationError, match="TELEGRAM_AUTHORIZED_USER_ID"):
        validate_config(valid_config)


def test_validate_config_accepts_authorized_user_id(valid_config, monkeypatch):
    """Acepta un identificador de Telegram positivo."""
    monkeypatch.setenv("TELEGRAM_AUTHORIZED_USER_ID", "123456789")
    validate_config(valid_config)


def test_validate_config_rejects_max_delay_below_delay(valid_config):
    """El máximo de espera no puede ser menor que la espera inicial."""
    config = deepcopy(valid_config)
    config["retries"]["delay_seconds"] = 10
    config["retries"]["max_delay_seconds"] = 5

    with pytest.raises(ConfigurationError, match="max_delay_seconds"):
        validate_config(config)


@pytest.mark.parametrize(
    "level", ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "debug", "Info"]
)
def test_validate_config_accepts_logging_levels(valid_config, level):
    """Acepta todos los niveles de logging permitidos."""
    config = deepcopy(valid_config)
    config["logging"]["level"] = level
    validate_config(config)


@pytest.mark.parametrize("level", [None, "", " ", 123, "TRACE"])
def test_validate_config_rejects_invalid_logging_levels(valid_config, level):
    """Rechaza niveles de logging desconocidos."""
    assert_invalid(valid_config, "logging", "level", level, "logging.level")


@pytest.mark.parametrize("directory", [None, "", " "])
def test_validate_config_rejects_invalid_logging_directory(valid_config, directory):
    """Rechaza rutas de logging ausentes o vacías."""
    assert_invalid(
        valid_config, "logging", "directory", directory, "logging.directory"
    )


@pytest.mark.parametrize(
    "filename", [None, "", " ", 123, "../archivo.log", "directorio/archivo.log"]
)
def test_validate_config_rejects_invalid_logging_filename(valid_config, filename):
    """Rechaza nombres de archivo vacíos o con rutas."""
    assert_invalid(
        valid_config, "logging", "filename", filename, "logging.filename"
    )


def test_load_config_accepts_project_configuration(monkeypatch):
    """Carga correctamente la configuración real del proyecto."""
    monkeypatch.delenv("TELEGRAM_AUTHORIZED_USER_ID", raising=False)
    config = load_config()
    assert config["telegram"]["welcome_message"].strip()


def test_load_config_rejects_missing_file(tmp_path):
    """Rechaza un archivo de configuración inexistente."""
    with pytest.raises(ConfigurationError, match="No se encuentra"):
        load_config(tmp_path / "inexistente.yaml")


@pytest.mark.parametrize("yaml_content", ["null", "[]", "123", '"texto"'])
def test_load_config_rejects_non_object_yaml(tmp_path, yaml_content):
    """Rechaza documentos YAML cuya raíz no sea un objeto."""
    path = tmp_path / "config.yaml"
    path.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(ConfigurationError, match="objeto YAML"):
        load_config(path)


def test_load_config_rejects_invalid_yaml(tmp_path):
    """Convierte errores de sintaxis YAML en ConfigurationError."""
    path = tmp_path / "config.yaml"
    path.write_text("seccion: [valor", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="errores"):
        load_config(path)


def test_load_config_wraps_file_read_error(tmp_path, monkeypatch):
    """Convierte errores de lectura del archivo en ConfigurationError."""
    path = tmp_path / "config.yaml"
    path.touch()

    def fake_open(*args, **kwargs):
        raise PermissionError("Acceso denegado")

    monkeypatch.setattr(Path, "open", fake_open)

    with pytest.raises(ConfigurationError, match="No se pudo leer"):
        load_config(path)


def test_load_config_uses_default_path(monkeypatch, valid_config):
    """Utiliza CONFIG_FILE cuando no se proporciona una ruta."""

    class FakePath:
        def is_file(self):
            return True

        def open(self, *args, **kwargs):
            return mock_open(read_data="{}")()

    monkeypatch.setattr(config_module, "CONFIG_FILE", FakePath())
    monkeypatch.setattr(
        config_module.yaml, "safe_load", lambda file: valid_config
    )
    monkeypatch.delenv("TELEGRAM_AUTHORIZED_USER_ID", raising=False)

    assert load_config() == valid_config
