"""API de chat, conversaciones, citas y streaming SSE."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from app.api.deps import get_container, require_admin
from app.contracts import Citation
from app.core.container import ServiceContainer
from app.core.errors import ValidationError
from app.rag.citations import verify_citation
from app.rag.retrieval import ScopeFilter

router = APIRouter(tags=["chat"])


class ScopePayload(BaseModel):
    doc_ids: list[str] = Field(default_factory=list)
    authors: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    date_from: str | None = None
    date_to: str | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    mode: str = "HYBRID"
    conversation_id: str | None = None
    scope: ScopePayload | None = None

    @field_validator("question")
    @classmethod
    def _clean(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("La pregunta es demasiado corta")
        return cleaned


@router.post("/chat/query")
async def chat_query(
    body: ChatRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    answer = await container.rag.query(
        body.question,
        mode=body.mode,
        conversation_id=body.conversation_id,
        scope=body.scope.model_dump() if body.scope else None,
    )
    container.audit.log(
        "chat_query",
        details={"mode": body.mode, "conversation": answer.conversation_id},
    )
    return answer.to_dict()


@router.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    request: Request,
    container: ServiceContainer = Depends(get_container),
) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        try:
            async for event in container.rag.stream(
                body.question,
                mode=body.mode,
                conversation_id=body.conversation_id,
                scope=body.scope.model_dump() if body.scope else None,
            ):
                if await request.is_disconnected():
                    return
                payload = json.dumps(event["data"], ensure_ascii=False)
                yield f"event: {event['event']}\ndata: {payload}\n\n"
        except Exception:
            yield (
                "event: error\n"
                + "data: "
                + json.dumps(
                    {"message": "Error interno durante el streaming", "code": "INTERNAL"},
                    ensure_ascii=False,
                )
                + "\n\n"
            )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations")
async def list_conversations(
    limit: int = Query(50, ge=1, le=200),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    return {"items": container.chat.list_conversations(limit)}


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    return container.chat.get_conversation(conversation_id)


@router.delete(
    "/conversations/{conversation_id}", dependencies=[Depends(require_admin)]
)
async def delete_conversation(
    conversation_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    container.chat.delete_conversation(conversation_id)
    container.audit.log("conversation_deleted", target=conversation_id)
    return {"deleted": True, "conversation_id": conversation_id}


@router.get("/citations/{message_id}")
async def citations(
    message_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    container.chat.get_message(message_id)
    return {"message_id": message_id, "items": container.chat.citations(message_id)}


class AnalyzeConversationRequest(BaseModel):
    message_ids: list[str] = Field(default_factory=list, max_length=10)


@router.post("/citations/validate")
async def validate_citations_endpoint(
    body: AnalyzeConversationRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    results = []
    for message_id in body.message_ids:
        message = container.chat.get_message(message_id)
        if message["role"] != "assistant":
            raise ValidationError("Solo se validan mensajes del asistente")
        conversation = container.chat.find_conversation(message["conversation_id"])
        scope = ScopeFilter.from_dict(conversation.get("scope") if conversation else None)
        scope_ids = container.rag.retrieval.resolve_scope(scope) if scope.active else None
        for stored in container.chat.citations(message_id):
            doc = container.documents.find(str(stored["doc_id"]))
            doc_title = str(doc.get("title") or "") if doc else ""
            citation = Citation(
                citation_id=str(stored["citation_id"]),
                doc_id=str(stored["doc_id"]),
                doc_title=doc_title,
                chapter=stored.get("chapter"),
                page_start=stored.get("page_start"),
                page_end=stored.get("page_end"),
                chunk_id=str(stored["chunk_id"]),
                excerpt=str(stored.get("excerpt") or ""),
                score=float(stored.get("score") or 0.0),
                valid=bool(stored.get("valid", True)),
                chunk_hash=stored.get("chunk_hash"),
                doc_sha256=stored.get("doc_sha256"),
                doc_version=stored.get("doc_version"),
                source=stored.get("source"),
            )
            chunk = container.chunks.find(citation.chunk_id)
            verification = verify_citation(
                citation,
                chunk,
                doc_title if doc else None,
                docs={citation.doc_id: doc} if doc else {},
                scope_ids=scope_ids,
                require_hash=True,
            )
            if stored.get("id"):
                container.chat.store_citation_verification(
                    str(stored["id"]), verification.to_dict(), verification.valid
                )
            results.append(
                {
                    "message_id": message_id,
                    **verification.to_dict(),
                }
            )
    return {
        "items": results,
        "valid": all(item["valid"] for item in results) if results else True,
    }
