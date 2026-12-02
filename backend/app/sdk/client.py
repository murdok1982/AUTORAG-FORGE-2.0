"""SDK Python tipado para AutoRAG-Forge 3.0 (solo loopback).

Uso:

```python
from app.sdk import AutoRAGClient

with AutoRAGClient() as client:
    answer = client.query("¿Qué es la recuperación híbrida?")
    print(answer.answer)
    for citation in answer.citations:
        print(citation["citation_id"], citation["doc_title"])
```

El SDK valida que la URL sea loopback con la misma función que usa el backend
para SSRF. No acepta credenciales embebidas, rutas, query ni hosts externos.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from app.core.net import parse_loopback_url

DEFAULT_BASE_URL = "http://127.0.0.1:8000"


class AutoRAGError(RuntimeError):
    """Error uniforme devuelto por la API."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


@dataclass
class QueryResult:
    answer: str
    engine: str
    model: str | None
    citations: list[dict[str, Any]]
    claims: list[dict[str, Any]]
    claim_summary: dict[str, Any]
    retrieval: dict[str, Any]
    limitations: list[str]
    message_id: str | None = None
    conversation_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> QueryResult:
        return cls(
            answer=str(payload.get("answer", "")),
            engine=str(payload.get("answer_engine", "")),
            model=payload.get("model"),
            citations=list(payload.get("citations", [])),
            claims=list(payload.get("claims", [])),
            claim_summary=dict(payload.get("claim_summary", {})),
            retrieval=dict(payload.get("retrieval", {})),
            limitations=list(payload.get("limitations", [])),
            message_id=payload.get("message_id"),
            conversation_id=payload.get("conversation_id"),
            raw=payload,
        )


class AutoRAGClient:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        *,
        api_token: str | None = None,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        endpoint = parse_loopback_url(base_url, allow_path=False)
        self.base_url = endpoint.url
        self._headers = {"X-API-Token": api_token} if api_token else {}
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            headers=self._headers,
            transport=transport,
        )

    def __enter__(self) -> AutoRAGClient:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        response = self._client.request(method, path, json=json_body, params=params)
        if response.status_code >= 400:
            try:
                error = response.json()["error"]
            except (ValueError, KeyError, TypeError):
                error = {"code": "HTTP_ERROR", "message": response.text[:300]}
            raise AutoRAGError(
                str(error.get("code", "HTTP_ERROR")),
                str(error.get("message", "Error HTTP")),
                response.status_code,
                error.get("details") if isinstance(error.get("details"), dict) else None,
            )
        return response.json()

    # --- Sistema -----------------------------------------------------------
    def health(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/system/health")

    def dashboard(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/system/dashboard")

    # --- Documentos e ingesta ---------------------------------------------
    def documents(
        self,
        *,
        page: int = 1,
        page_size: int = 25,
        status: str | None = None,
        format: str | None = None,
        query: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if status:
            params["status"] = status
        if format:
            params["format"] = format
        if query:
            params["q"] = query
        return self._request("GET", "/api/v1/documents", params=params)

    def document(self, doc_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/documents/{doc_id}")

    def upload(
        self,
        path: str | Path,
        *,
        category: str | None = None,
    ) -> dict[str, Any]:
        file_path = Path(path)
        data = {"category": category} if category else None
        with file_path.open("rb") as handle:
            response = self._client.post(
                "/api/v1/ingestion/upload",
                files={"file": (file_path.name, handle, "application/octet-stream")},
                data=data,
            )
        if response.status_code >= 400:
            try:
                error = response.json()["error"]
            except (ValueError, KeyError, TypeError):
                error = {"code": "HTTP_ERROR", "message": response.text[:300]}
            raise AutoRAGError(
                str(error.get("code", "HTTP_ERROR")),
                str(error.get("message", "Error HTTP")),
                response.status_code,
            )
        return response.json()

    # --- Chat ---------------------------------------------------------------
    def query(
        self,
        question: str,
        *,
        mode: str = "HYBRID",
        conversation_id: str | None = None,
        scope: dict[str, Any] | None = None,
    ) -> QueryResult:
        payload: dict[str, Any] = {"question": question, "mode": mode}
        if conversation_id:
            payload["conversation_id"] = conversation_id
        if scope:
            payload["scope"] = scope
        return QueryResult.from_payload(
            self._request("POST", "/api/v1/chat/query", json_body=payload)
        )

    def query_stream(
        self,
        question: str,
        *,
        mode: str = "HYBRID",
        conversation_id: str | None = None,
        scope: dict[str, Any] | None = None,
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        payload: dict[str, Any] = {"question": question, "mode": mode}
        if conversation_id:
            payload["conversation_id"] = conversation_id
        if scope:
            payload["scope"] = scope
        with self._client.stream(
            "POST", "/api/v1/chat/stream", json=payload
        ) as response:
            if response.status_code >= 400:
                response.read()
                raise AutoRAGError(
                    "STREAM_ERROR",
                    f"El streaming falló con estado {response.status_code}",
                    response.status_code,
                )
            event_name: str | None = None
            for line in response.iter_lines():
                if line.startswith("event: "):
                    event_name = line.removeprefix("event: ").strip()
                elif line.startswith("data: ") and event_name:
                    yield event_name, json.loads(line.removeprefix("data: "))
                    event_name = None

    # --- Grafo, evaluación, registro y memoria ------------------------------
    def graph(self, **params: Any) -> dict[str, Any]:
        return self._request("GET", "/api/v1/graph", params=params)

    def graph_subgraph(self, entity_id: str, depth: int = 2) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/graph/subgraph",
            params={"entity_id": entity_id, "depth": depth},
        )

    def evaluation_run(
        self,
        name: str,
        dataset: list[dict[str, Any]],
        *,
        top_k: int = 8,
        generate_answers: bool = False,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/evaluation/run",
            json_body={
                "name": name,
                "dataset": dataset,
                "top_k": top_k,
                "generate_answers": generate_answers,
            },
        )

    def registry(self, *, kind: str | None = None) -> dict[str, Any]:
        params = {"kind": kind} if kind else None
        return self._request("GET", "/api/v1/registry", params=params)

    def memory(self, *, kind: str | None = None, query: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if kind:
            params["kind"] = kind
        if query:
            params["q"] = query
        return self._request("GET", "/api/v1/memory", params=params)
