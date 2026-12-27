"""Pruebas de errores de persistencia del estado de IP pública."""

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.storage.public_ip_store import (
    IPRecord,
    PublicIPState,
    PublicIPStorageError,
    load_public_ip_state,
    save_public_ip_state,
)


@pytest.fixture
def valid_state():
    timestamp = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    return PublicIPState(
        current=IPRecord("8.8.8.8", timestamp),
        since_last_change=IPRecord("8.8.8.8", timestamp),
    )


def test_load_rejects_invalid_json(tmp_path):
    path = tmp_path / "public_ip.json"
    path.write_text("{invalid", encoding="utf-8")

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_load_rejects_non_object_json(tmp_path):
    path = tmp_path / "public_ip.json"
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_load_rejects_missing_required_record(tmp_path):
    path = tmp_path / "public_ip.json"
    path.write_text(
        json.dumps({"current": None}),
        encoding="utf-8",
    )

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_load_rejects_non_string_ip(tmp_path):
    path = tmp_path / "public_ip.json"
    path.write_text(
        json.dumps(
            {
                "current": {
                    "ip": 123456,
                    "checked_at": "2026-12-27T10:00:00+00:00",
                },
                "since_last_change": {
                    "ip": "8.8.8.8",
                    "changed_at": "2026-12-27T10:00:00+00:00",
                },
                "previous": None,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_load_rejects_invalid_ip(tmp_path):
    path = tmp_path / "public_ip.json"
    path.write_text(
        json.dumps(
            {
                "current": {
                    "ip": "192.168.1.1",
                    "checked_at": "2026-12-27T10:00:00+00:00",
                },
                "since_last_change": {
                    "ip": "192.168.1.1",
                    "changed_at": "2026-12-27T10:00:00+00:00",
                },
                "previous": None,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_load_rejects_non_string_timestamp(tmp_path):
    path = tmp_path / "public_ip.json"
    path.write_text(
        json.dumps(
            {
                "current": {
                    "ip": "8.8.8.8",
                    "checked_at": 123456,
                },
                "since_last_change": {
                    "ip": "8.8.8.8",
                    "changed_at": "2026-12-27T10:00:00+00:00",
                },
                "previous": None,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_load_rejects_invalid_timestamp(tmp_path):
    path = tmp_path / "public_ip.json"
    path.write_text(
        json.dumps(
            {
                "current": {
                    "ip": "8.8.8.8",
                    "checked_at": "fecha-no-valida",
                },
                "since_last_change": {
                    "ip": "8.8.8.8",
                    "changed_at": "2026-12-27T10:00:00+00:00",
                },
                "previous": None,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_load_rejects_timestamp_without_timezone(tmp_path):
    path = tmp_path / "public_ip.json"
    path.write_text(
        json.dumps(
            {
                "current": {
                    "ip": "8.8.8.8",
                    "checked_at": "2026-12-27T10:00:00",
                },
                "since_last_change": {
                    "ip": "8.8.8.8",
                    "changed_at": "2026-12-27T10:00:00+00:00",
                },
                "previous": None,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_load_rejects_inconsistent_records(tmp_path):
    path = tmp_path / "public_ip.json"
    path.write_text(
        json.dumps(
            {
                "current": {
                    "ip": "8.8.8.8",
                    "checked_at": "2026-12-27T10:00:00+00:00",
                },
                "since_last_change": {
                    "ip": "1.1.1.1",
                    "changed_at": "2026-12-27T10:00:00+00:00",
                },
                "previous": None,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_save_rejects_non_datetime_timestamp(tmp_path):
    state = PublicIPState(
        current=IPRecord("8.8.8.8", "no-es-una-fecha"),
        since_last_change=IPRecord(
            "8.8.8.8",
            datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc),
        ),
    )

    with pytest.raises(PublicIPStorageError):
        save_public_ip_state(state, tmp_path / "public_ip.json")


def test_save_rejects_non_ip_record(tmp_path):
    state = PublicIPState(
        current="no-es-un-registro",
        since_last_change=IPRecord(
            "8.8.8.8",
            datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc),
        ),
    )

    with pytest.raises(PublicIPStorageError):
        save_public_ip_state(state, tmp_path / "public_ip.json")


def test_save_rejects_current_timestamp_before_last_change(tmp_path):
    timestamp = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    state = PublicIPState(
        current=IPRecord("8.8.8.8", timestamp),
        since_last_change=IPRecord(
            "8.8.8.8",
            timestamp + timedelta(minutes=5),
        ),
    )

    with pytest.raises(PublicIPStorageError):
        save_public_ip_state(state, tmp_path / "public_ip.json")


def test_save_rejects_invalid_previous_record_type(tmp_path):
    timestamp = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    state = PublicIPState(
        current=IPRecord("8.8.8.8", timestamp),
        since_last_change=IPRecord("8.8.8.8", timestamp),
        previous="no-es-un-registro",
    )

    with pytest.raises(PublicIPStorageError):
        save_public_ip_state(state, tmp_path / "public_ip.json")


def test_save_rejects_previous_timestamp_after_last_change(tmp_path):
    timestamp = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    state = PublicIPState(
        current=IPRecord("8.8.8.8", timestamp),
        since_last_change=IPRecord("8.8.8.8", timestamp),
        previous=IPRecord(
            "1.1.1.1",
            timestamp + timedelta(minutes=5),
        ),
    )

    with pytest.raises(PublicIPStorageError):
        save_public_ip_state(state, tmp_path / "public_ip.json")


def test_save_wraps_filesystem_errors(tmp_path, valid_state, monkeypatch):
    path = tmp_path / "public_ip.json"

    def fail_mkdir(*args, **kwargs):
        raise OSError("Error simulado de creación de directorio")

    monkeypatch.setattr(Path, "mkdir", fail_mkdir)

    with pytest.raises(PublicIPStorageError):
        save_public_ip_state(valid_state, path)


def test_load_wraps_read_errors(tmp_path, monkeypatch):
    path = tmp_path / "public_ip.json"

    def fail_read(*args, **kwargs):
        raise OSError("Error simulado de lectura")

    monkeypatch.setattr(Path, "read_text", fail_read)

    with pytest.raises(PublicIPStorageError):
        load_public_ip_state(path)


def test_save_cleans_temporary_file_after_write_error(
    tmp_path,
    valid_state,
    monkeypatch,
):
    path = tmp_path / "public_ip.json"
    temporary_path = path.with_name(path.name + ".tmp")
    original_write_text = Path.write_text

    def write_then_fail(self, *args, **kwargs):
        original_write_text(self, *args, **kwargs)
        raise OSError("Error simulado después de escribir")

    monkeypatch.setattr(Path, "write_text", write_then_fail)

    with pytest.raises(PublicIPStorageError):
        save_public_ip_state(valid_state, path)

    assert not temporary_path.exists()
    assert not path.exists()


def test_save_logs_error_when_temporary_file_cleanup_fails(
    tmp_path,
    valid_state,
    monkeypatch,
    caplog,
):
    path = tmp_path / "public_ip.json"
    original_write_text = Path.write_text

    def write_then_fail(self, *args, **kwargs):
        original_write_text(self, *args, **kwargs)
        raise OSError("Error simulado de escritura")

    def fail_unlink(self, *args, **kwargs):
        raise OSError("Error simulado de limpieza")

    monkeypatch.setattr(Path, "write_text", write_then_fail)
    monkeypatch.setattr(Path, "unlink", fail_unlink)

    with caplog.at_level(
        logging.ERROR,
        logger="app.storage.public_ip_store",
    ):
        with pytest.raises(PublicIPStorageError):
            save_public_ip_state(valid_state, path)

    assert (
        "No se pudo limpiar el archivo temporal de IP pública."
        in caplog.text
    )

def test_save_rejects_invalid_state_object(tmp_path):
    """Rechaza objetos que no son instancias de PublicIPState."""

    path = tmp_path / "public_ip.json"

    with pytest.raises(PublicIPStorageError) as captured:
        save_public_ip_state(object(), path)

    assert isinstance(captured.value.__cause__, ValueError)
    assert not path.exists()