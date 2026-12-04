"""Tests de fase 0: endpoints base, frontend estático y diccionarios i18n."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def _flatten_keys(data: dict, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    for k, v in data.items():
        full = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            keys |= _flatten_keys(v, full)
        else:
            keys.add(full)
    return keys


def test_health_endpoint() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["port"] == 8003
    assert "data_ready" in payload
    assert payload["chronicler"] in {"openrouter", "fallback"}


def test_meta_endpoint() -> None:
    response = client.get("/api/meta")
    assert response.status_code == 200
    payload = response.json()
    assert payload["languages"] == ["es", "en"]
    assert payload["decades"][0] == 1980
    assert payload["decades"] == [1980, 1990, 2000, 2010, 2020]
    assert payload["positions"] == ["PG", "SG", "SF", "PF", "C"]


def test_landing_page_served() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Better than 73-9" in response.text
    assert "The Courtside Chronicle" in response.text


def test_i18n_dictionaries_match_keys() -> None:
    es_resp = client.get("/i18n/es.json")
    en_resp = client.get("/i18n/en.json")
    assert es_resp.status_code == 200
    assert en_resp.status_code == 200

    es_keys = _flatten_keys(es_resp.json())
    en_keys = _flatten_keys(en_resp.json())
    assert es_keys == en_keys
    assert len(es_keys) > 0
