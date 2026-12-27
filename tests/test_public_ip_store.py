"""Pruebas de persistencia del estado de IP pública."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from app.storage.public_ip_store import (
    IPRecord,
    PublicIPState,
    load_public_ip_state,
    save_public_ip_state,
)


@pytest.fixture
def sample_state():
    changed_at = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    return PublicIPState(
        current=IPRecord(
            ip="8.8.8.8",
            recorded_at=changed_at + timedelta(minutes=5),
        ),
        since_last_change=IPRecord(
            ip="8.8.8.8",
            recorded_at=changed_at,
        ),
        previous=IPRecord(
            ip="1.1.1.1",
            recorded_at=changed_at - timedelta(days=2),
        ),
    )


def test_load_returns_none_when_file_does_not_exist(tmp_path):
    path = tmp_path / "public_ip.json"

    assert load_public_ip_state(path) is None


def test_save_and_load_state(tmp_path, sample_state):
    path = tmp_path / "public_ip.json"

    save_public_ip_state(sample_state, path)

    loaded_state = load_public_ip_state(path)

    assert loaded_state == sample_state


def test_save_creates_parent_directory(tmp_path, sample_state):
    path = tmp_path / "data" / "nested" / "public_ip.json"

    save_public_ip_state(sample_state, path)

    assert path.exists()
    assert load_public_ip_state(path) == sample_state


def test_save_without_previous_ip(tmp_path):
    timestamp = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    state = PublicIPState(
        current=IPRecord("8.8.8.8", timestamp),
        since_last_change=IPRecord("8.8.8.8", timestamp),
    )

    path = tmp_path / "public_ip.json"

    save_public_ip_state(state, path)

    assert load_public_ip_state(path) == state
    assert load_public_ip_state(path).previous is None


def test_saved_json_has_three_records(tmp_path, sample_state):
    path = tmp_path / "public_ip.json"

    save_public_ip_state(sample_state, path)

    data = json.loads(path.read_text(encoding="utf-8"))

    assert set(data) == {
        "current",
        "since_last_change",
        "previous",
    }

    assert data["current"]["ip"] == "8.8.8.8"
    assert data["since_last_change"]["ip"] == "8.8.8.8"
    assert data["previous"]["ip"] == "1.1.1.1"


def test_save_rejects_naive_datetime(tmp_path):
    timestamp = datetime(2026, 12, 27, 10, 0)

    state = PublicIPState(
        current=IPRecord("8.8.8.8", timestamp),
        since_last_change=IPRecord("8.8.8.8", timestamp),
    )

    with pytest.raises(Exception):
        save_public_ip_state(state, tmp_path / "public_ip.json")


def test_save_rejects_inconsistent_current_ip(tmp_path):
    timestamp = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    state = PublicIPState(
        current=IPRecord("8.8.8.8", timestamp),
        since_last_change=IPRecord("1.1.1.1", timestamp),
    )

    with pytest.raises(Exception):
        save_public_ip_state(state, tmp_path / "public_ip.json")


def test_save_rejects_previous_ip_equal_to_current(tmp_path):
    timestamp = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    state = PublicIPState(
        current=IPRecord("8.8.8.8", timestamp),
        since_last_change=IPRecord("8.8.8.8", timestamp),
        previous=IPRecord("8.8.8.8", timestamp - timedelta(days=1)),
    )

    with pytest.raises(Exception):
        save_public_ip_state(state, tmp_path / "public_ip.json")
