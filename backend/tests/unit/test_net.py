from __future__ import annotations

import pytest

from app.core.net import UnsafeEndpointError, is_loopback_url, parse_loopback_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "http://[::1]:11434",
        "http://127.0.0.1:9/ollama",
        "https://127.0.0.1:8443",
    ],
)
def test_accepts_real_loopback(url: str) -> None:
    endpoint = parse_loopback_url(url)
    assert endpoint.host in {"127.0.0.1", "localhost", "::1"}
    assert 1 <= endpoint.port <= 65535


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1.evil.com:11434",
        "http://localhost.evil.com:11434",
        "http://169.254.169.254:11434",
        "https://api.openai.com",
        "http://user:pass@127.0.0.1:11434",
        "http://user@127.0.0.1:11434",
        "file:///etc/passwd",
        "ftp://127.0.0.1:21",
        "http://127.0.0.1:11434/?x=1",
        "http://127.0.0.1:11434/#frag",
        "http://127.0.0.1:11434\\@evil.com",
        "http://127.0.0.1:99999",
        "http://127.0.0.1:abc",
        "http://2130706433:11434",
        "http://0177.0.0.1:11434",
        "http://0.0.0.0:11434",
        "http://[::ffff:8.8.8.8]:11434",
        "http://127.0.0.1:11434\nX: y",
    ],
)
def test_rejects_ssrf_and_parser_tricks(url: str) -> None:
    with pytest.raises(UnsafeEndpointError):
        parse_loopback_url(url)
    assert not is_loopback_url(url)


def test_port_allowlist() -> None:
    parse_loopback_url("http://127.0.0.1:11434", allowed_ports=frozenset({11434}))
    with pytest.raises(UnsafeEndpointError):
        parse_loopback_url("http://127.0.0.1:11435", allowed_ports=frozenset({11434}))


def test_canonical_url_normalizes_host_and_port() -> None:
    assert parse_loopback_url("HTTP://LOCALHOST:11434/").url == "http://localhost:11434"
    assert parse_loopback_url("http://[::1]:11434").url == "http://[::1]:11434"


def test_settings_reject_public_bind_without_ack(tmp_path) -> None:
    from pydantic import ValidationError

    from tests.conftest import make_settings

    with pytest.raises(ValidationError):
        make_settings(tmp_path, AUTORAG_HOST="0.0.0.0")
    allowed = make_settings(
        tmp_path, AUTORAG_HOST="0.0.0.0", AUTORAG_ALLOW_PUBLIC_BIND=True
    )
    assert not allowed.is_loopback and allowed.allow_public_bind


def test_settings_reject_lookalike_ollama_hosts(tmp_path) -> None:
    from pydantic import ValidationError

    from tests.conftest import make_settings

    for url in (
        "http://127.0.0.1.evil.com:11434",
        "http://localhost.evil.com:11434",
        "http://evil.example.com:11434",
    ):
        with pytest.raises(ValidationError):
            make_settings(tmp_path, OLLAMA_BASE_URL=url)


def test_rejects_non_string_empty_and_path_when_disallowed() -> None:
    with pytest.raises(UnsafeEndpointError):
        parse_loopback_url("")
    with pytest.raises(UnsafeEndpointError):
        parse_loopback_url("   ")
    with pytest.raises(UnsafeEndpointError):
        parse_loopback_url("http://127.0.0.1:11434/api", allow_path=False)
    with pytest.raises(UnsafeEndpointError):
        parse_loopback_url(None)  # type: ignore[arg-type]


def test_rejects_control_characters_inside_url() -> None:
    with pytest.raises(UnsafeEndpointError):
        parse_loopback_url("http://127.0.0.1:11434/a\tb")
