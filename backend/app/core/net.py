"""Validación estricta de URLs de servicios locales (defensa anti-SSRF).

No se acepta ninguna URL cuyo host no sea loopback real. La comprobación se
hace con ``urllib.parse`` + ``ipaddress`` y nunca con prefijos de cadena: un
prefijo como ``http://127.0.0.1`` aceptaría ``http://127.0.0.1.evil.com``.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit

ALLOWED_SCHEMES = frozenset({"http", "https"})
LOOPBACK_NAMES = frozenset({"localhost", "localhost.localdomain"})
CONTROL_CHARS = frozenset("\r\n\t\x00 ")


class UnsafeEndpointError(ValueError):
    """La URL no apunta a un endpoint local permitido."""


@dataclass(frozen=True)
class LoopbackEndpoint:
    """URL canónica ya validada."""

    url: str
    scheme: str
    host: str
    port: int
    path: str

    def as_dict(self) -> dict[str, object]:
        return {
            "scheme": self.scheme,
            "host": self.host,
            "port": self.port,
            "path": self.path,
        }


def _is_loopback_host(host: str) -> bool:
    normalized = host.strip().lower()
    if normalized.endswith("."):
        normalized = normalized[:-1]
    if normalized in LOOPBACK_NAMES:
        return True
    try:
        address = ipaddress.ip_address(normalized)
    except ValueError:
        return False
    return address.is_loopback


def parse_loopback_url(
    raw: str,
    *,
    allowed_ports: frozenset[int] | None = None,
    default_port: int | None = None,
    allow_path: bool = True,
) -> LoopbackEndpoint:
    """Valida ``raw`` y devuelve un endpoint loopback canónico.

    Reglas aplicadas:
      - esquema ``http``/``https`` únicamente;
      - host literal loopback (``localhost`` o una IP de loopback);
      - sin credenciales embebidas, query, fragmento, espacios ni controles;
      - sin barras invertidas (interpretaciones divergentes entre parsers);
      - puerto numérico dentro de rango y, si se indica, en la lista blanca.
    """
    if not isinstance(raw, str):
        raise UnsafeEndpointError("La URL debe ser texto")
    candidate = raw.strip()
    if not candidate:
        raise UnsafeEndpointError("La URL está vacía")
    if any(char in candidate for char in CONTROL_CHARS):
        raise UnsafeEndpointError("La URL contiene espacios o caracteres de control")
    if "\\" in candidate:
        raise UnsafeEndpointError("La URL contiene barras invertidas")

    try:
        parts = urlsplit(candidate)
    except ValueError as exc:  # puerto no numérico, IPv6 mal formado, etc.
        raise UnsafeEndpointError("URL malformada") from exc

    scheme = (parts.scheme or "").lower()
    if scheme not in ALLOWED_SCHEMES:
        raise UnsafeEndpointError("Esquema no permitido; solo http(s) local")
    if parts.username is not None or parts.password is not None:
        raise UnsafeEndpointError("La URL no puede incluir credenciales")
    if parts.query:
        raise UnsafeEndpointError("La URL no puede incluir query string")
    if parts.fragment:
        raise UnsafeEndpointError("La URL no puede incluir fragmento")

    host = (parts.hostname or "").strip()
    if not host:
        raise UnsafeEndpointError("La URL no incluye host")
    if not _is_loopback_host(host):
        raise UnsafeEndpointError("El host debe ser loopback (localhost/127.0.0.0/8/::1)")

    try:
        port = parts.port
    except ValueError as exc:
        raise UnsafeEndpointError("Puerto inválido") from exc
    if port is None:
        port = default_port if default_port is not None else (443 if scheme == "https" else 80)
    if not 1 <= port <= 65535:
        raise UnsafeEndpointError("Puerto fuera de rango")
    if allowed_ports is not None and port not in allowed_ports:
        raise UnsafeEndpointError(f"Puerto {port} no permitido para este servicio")

    path = parts.path or ""
    if path and not allow_path:
        raise UnsafeEndpointError("La URL no puede incluir ruta")
    if path and not path.startswith("/"):
        raise UnsafeEndpointError("Ruta inválida")

    canonical_host = f"[{host.strip('[]').lower()}]" if ":" in host else host.lower()
    canonical = f"{scheme}://{canonical_host}:{port}{path.rstrip('/')}"
    return LoopbackEndpoint(
        url=canonical,
        scheme=scheme,
        host=host.strip("[]").lower(),
        port=port,
        path=path.rstrip("/"),
    )


def is_loopback_url(raw: str) -> bool:
    try:
        parse_loopback_url(raw)
    except UnsafeEndpointError:
        return False
    return True
