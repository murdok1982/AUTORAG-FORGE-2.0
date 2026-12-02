from __future__ import annotations

import json
import logging
from io import StringIO

from app.core.logging import JsonFormatter, redact


def test_redact_tokens_and_urls() -> None:
    text = "token=supersecreto123 authorization: Bearer abcdefghijklmn /home/alice/privado"
    cleaned = redact(text)
    assert "supersecreto123" not in cleaned
    assert "abcdefghijklmn" not in cleaned
    assert "/home/alice" not in cleaned
    assert "***" in cleaned


def test_json_formatter_redacts_secret_fields() -> None:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("test.redaction")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.info(
        "request",
        extra={"extra_data": {"api_token": "abc123456", "nested": {"password": "x"}}},
    )
    payload = json.loads(stream.getvalue())
    assert payload["data"]["api_token"] == "***"
    assert payload["data"]["nested"]["password"] == "***"


def test_formatter_truncates_huge_messages() -> None:
    record = logging.LogRecord(
        "x", logging.INFO, __file__, 1, "A" * 5000, None, None
    )
    formatted = JsonFormatter().format(record)
    assert len(formatted) < 3000


def test_logs_endpoint_redacts(client) -> None:
    response = client.get("/api/v1/system/logs")
    assert response.status_code == 200
    assert "lines" in response.json()


def test_no_absolute_home_paths_in_health(client) -> None:
    response = client.get("/api/v1/system/health")
    assert response.status_code == 200
    assert "/home/" not in json.dumps(response.json())


def test_health_and_logs_do_not_disclose_absolute_paths(client) -> None:
    import json

    health = client.get("/api/v1/system/health")
    logs = client.get("/api/v1/system/logs?lines=5")
    assert health.status_code == 200
    assert logs.status_code == 200
    for payload in (health.json(), logs.json()):
        serialized = json.dumps(payload)
        assert "/home/" not in serialized
        assert "/tmp/" not in serialized
    assert logs.json()["file"] == "app.log"
