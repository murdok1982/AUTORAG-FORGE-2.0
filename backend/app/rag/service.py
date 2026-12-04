"""Servicio de reasoning: modos, GraphRAG, contradicciones, streaming y persistencia."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import AsyncIterator
from typing import Any

from app.contracts import ChatAnswer
from app.core.container import ServiceContainer
from app.core.errors import NotFoundError, ValidationError
from app.graph.builder import GraphService
from app.graph.extractor import normalize_name
from app.rag.agents import EvidenceOrchestrator
from app.rag.answer import AnswerEngine
from app.rag.citations import build_citations, extract_markers, filter_cited, verify_all
from app.rag.claims import claim_summary, verify_claims
from app.rag.planner import RetrievalPlan, build_plan
from app.rag.retrieval import RetrievalService, ScopeFilter

logger = logging.getLogger(__name__)
MODES = {"HYBRID", "GRAPH_SYNTHESIS", "CONTRADICTIONS", "SCOPED"}
WORD = re.compile(r"[\wáéíóúñüÁÉÍÓÚÑÜ]{3,}", re.UNICODE)


class RagService:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        self.retrieval = RetrievalService(container)
        self.answer = AnswerEngine(container)
        self.graph = GraphService(container.graph)

    def _finalize(
        self,
        answer_text: str,
        chunks: list[dict[str, Any]],
        chunk_map_all: dict[str, dict[str, Any]],
        docs: dict[str, dict[str, Any]],
        question: str,
        limitations: list[str],
        scope_ids: list[str] | None,
        plan: RetrievalPlan,
    ) -> tuple[
        list[Any],
        str,
        list[str],
        list[str],
        list[dict[str, Any]],
        dict[str, Any],
        dict[str, Any],
        list[dict[str, Any]],
    ]:
        """Post-proceso único de citas para consulta normal y streaming SSE.

        Centralizar esta lógica garantiza que ambas rutas apliquen exactamente
        las mismas reglas de validación, neutralización, listado de fuentes y
        verificación de afirmaciones.
        """
        citations = build_citations(chunks, query=question, limit=10)
        known_ids = {citation.citation_id for citation in citations}
        referenced = extract_markers(answer_text)
        unknown = [marker for marker in referenced if marker not in known_ids]
        valid, invalid, verification = verify_all(
            citations,
            chunk_map_all,
            docs,
            scope_ids=scope_ids,
            require_hash=True,
        )
        # Un marcador referenciado por el modelo que no corresponde a ninguna cita
        # construida es, por definición, una referencia inexistente: se reporta y
        # se neutraliza igual que una cita construida que no supera validación.
        invalid = [*invalid, *unknown]
        selected, final_text = filter_cited(answer_text, valid, invalid)
        if invalid:
            limitations.append(
                f"Se descartaron {len(invalid)} citas que no coincidían con el texto "
                "original o no eran verificables."
            )
        rejection_counts: dict[str, int] = {}
        for result in verification:
            if not result.valid and result.rejection_code:
                rejection_counts[result.rejection_code] = (
                    rejection_counts.get(result.rejection_code, 0) + 1
                )
        if rejection_counts:
            detail = ", ".join(
                f"{code}={count}" for code, count in sorted(rejection_counts.items())
            )
            limitations.append(f"Motivos de rechazo de citas: {detail}.")
        if selected and "CIT-" not in final_text:
            final_text = (
                final_text.rstrip()
                + "\n\nFuentes: "
                + ", ".join(f"[{citation.citation_id}]" for citation in selected)
            )
        elif not selected and "CIT-" not in answer_text and answer_text.strip():
            limitations.append(
                "La respuesta no aportó referencias verificables: no se adjuntaron fuentes."
            )
        settings = self.container.settings
        claims = verify_claims(
            final_text,
            valid,
            chunk_map_all,
            docs,
            support_threshold=float(
                self.container.settings_repo.get(
                    "claim_support_threshold", settings.claim_support_threshold
                )
            ),
            partial_threshold=float(
                self.container.settings_repo.get(
                    "claim_partial_threshold", settings.claim_partial_threshold
                )
            ),
        )
        summary = claim_summary(claims)
        if summary["unsupported"]:
            limitations.append(
                f"{summary['unsupported']} de {summary['total']} afirmaciones no alcanzan "
                "respaldo léxico suficiente en la evidencia citada."
            )
        claims_payload = [claim.to_dict() for claim in claims]
        trace = EvidenceOrchestrator().run(
            plan=plan,
            chunks=chunks,
            scope_ids=scope_ids,
            citations=selected,
            invalid_citations=invalid,
            claims=claims_payload,
            claim_summary=summary,
        )
        if trace.security_failed:
            selected = []
            final_text = (
                "No se puede responder con seguridad: la auditoría de alcance detectó "
                "evidencia fuera del ámbito autorizado."
            )
            limitations.append("Entrega bloqueada por el auditor de seguridad de scope.")
        elif not trace.approved:
            limitations.append(
                "El controlador de calidad no aprobó la respuesta: no hay afirmaciones "
                "con respaldo suficiente."
            )
        return (
            selected,
            final_text,
            invalid,
            limitations,
            claims_payload,
            summary,
            trace.to_dict(),
            [result.to_dict() for result in verification],
        )

    async def query(
        self,
        question: str,
        *,
        mode: str = "HYBRID",
        conversation_id: str | None = None,
        scope: dict[str, Any] | None = None,
    ) -> ChatAnswer:
        start = time.perf_counter()
        question = question.strip()
        if not question:
            raise ValidationError("La pregunta está vacía")
        if mode not in MODES:
            raise ValidationError(
                "Modo no soportado", details={"supported": sorted(MODES)}
            )
        conversation = self._conversation(conversation_id, question, mode, scope)
        conversation_id = conversation["id"]
        self.container.chat.add_message(conversation_id, "user", question)
        scope_filter = ScopeFilter.from_dict(scope)
        plan = self._plan(question, mode, scope_filter)
        retrieval = await self.retrieval.retrieve(
            question,
            scope=scope_filter,
            plan=plan,
        )
        chunks = list(retrieval["chunks"])
        graph_evidence: list[dict[str, Any]] = []
        if mode == "GRAPH_SYNTHESIS" or plan.graph_expansion:
            chunks, graph_evidence = self._expand_graph(
                question, chunks, scope_filter, retrieval["docs"]
            )
        insights: list[dict[str, Any]] = []
        if mode == "CONTRADICTIONS":
            insights = self._relevant_insights(question, retrieval.get("scope_ids"))
        chunks = chunks[:10]
        chunk_map_all = dict(retrieval["chunk_map"])
        for chunk in chunks:
            chunk_map_all[chunk["id"]] = chunk
        generation = await self.answer.generate(
            question,
            chunks,
            mode=mode,
            insights=insights,
            graph_evidence=graph_evidence,
            coverage=float(retrieval["coverage"]),
        )
        for chunk in chunks:
            chunk.setdefault("_score", 0.0)
        (
            selected,
            answer_text,
            invalid,
            limitations,
            claims,
            summary,
            agents,
            verification,
        ) = self._finalize(
            generation["answer"],
            chunks,
            chunk_map_all,
            retrieval["docs"],
            question,
            list(generation["limitations"]),
            retrieval["scope_ids"],
            plan,
        )
        assistant = self.container.chat.add_message(
            conversation_id,
            "assistant",
            answer_text,
            mode=mode,
            citations=[citation.to_dict() for citation in selected],
            meta={
                "engine": generation["engine"],
                "model": generation["model"],
                "coverage": retrieval["coverage"],
                "invalid_citations": invalid,
                "claims": claims,
                "claim_summary": summary,
                "plan": retrieval.get("plan"),
                "agents": agents,
                "citation_verification": verification,
            },
        )
        self.container.chat.save_citations(
            assistant["id"], self._citation_payloads(selected, verification)
        )
        self._remember_query(
            question, conversation_id, str(assistant["id"]), selected, plan
        )
        latency = round((time.perf_counter() - start) * 1000, 1)
        answer = ChatAnswer(
            answer=answer_text,
            engine=str(generation["engine"]),
            citations=selected,
            retrieval=self._public_retrieval(retrieval, graph_evidence),
            limitations=limitations,
            model=generation.get("model"),
            latency_ms=latency,
            coverage=float(retrieval["coverage"]),
            message_id=str(assistant["id"]),
            conversation_id=conversation_id,
            claims=claims,
            claim_summary=summary,
            agents=agents,
            citation_verification=verification,
        )
        return answer

    async def stream(
        self,
        question: str,
        *,
        mode: str = "HYBRID",
        conversation_id: str | None = None,
        scope: dict[str, Any] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        try:
            start = time.perf_counter()
            question = question.strip()
            if not question:
                raise ValidationError("La pregunta está vacía")
            if mode not in MODES:
                raise ValidationError("Modo no soportado", details={"supported": sorted(MODES)})
            conversation = self._conversation(conversation_id, question, mode, scope)
            conv_id = conversation["id"]
            self.container.chat.add_message(conv_id, "user", question)
            scope_filter = ScopeFilter.from_dict(scope)
            plan = self._plan(question, mode, scope_filter)
            retrieval = await self.retrieval.retrieve(
                question,
                scope=scope_filter,
                plan=plan,
            )
            chunks = list(retrieval["chunks"])
            graph_evidence: list[dict[str, Any]] = []
            if mode == "GRAPH_SYNTHESIS" or plan.graph_expansion:
                chunks, graph_evidence = self._expand_graph(
                    question, chunks, scope_filter, retrieval["docs"]
                )
            insights = (
                self._relevant_insights(question, retrieval.get("scope_ids"))
                if mode == "CONTRADICTIONS"
                else []
            )
            chunks = chunks[:10]
            chunk_map_all = dict(retrieval["chunk_map"])
            for chunk in chunks:
                chunk_map_all[chunk["id"]] = chunk
            yield {
                "event": "retrieval",
                "data": self._public_retrieval(retrieval, graph_evidence),
            }
            completed: dict[str, Any] | None = None
            async for event in self.answer.stream(
                question,
                chunks,
                mode=mode,
                insights=insights,
                graph_evidence=graph_evidence,
                coverage=float(retrieval["coverage"]),
            ):
                if event["event"] == "done":
                    completed = event["data"]
                    break
                yield event
            if completed is None:
                raise RuntimeError("El generador no produjo respuesta final")
            (
                selected,
                final_text,
                invalid,
                limitations,
                claims,
                summary,
                agents,
                verification,
            ) = self._finalize(
                completed["answer"],
                chunks,
                chunk_map_all,
                retrieval["docs"],
                question,
                list(completed["limitations"]),
                retrieval["scope_ids"],
                plan,
            )
            assistant = self.container.chat.add_message(
                conv_id,
                "assistant",
                final_text,
                mode=mode,
                citations=[citation.to_dict() for citation in selected],
                meta={
                    "engine": completed["engine"],
                    "model": completed.get("model"),
                    "coverage": retrieval["coverage"],
                    "invalid_citations": invalid,
                    "claims": claims,
                    "claim_summary": summary,
                    "agents": agents,
                    "citation_verification": verification,
                },
            )
            self.container.chat.save_citations(
                assistant["id"], self._citation_payloads(selected, verification)
            )
            self._remember_query(
                question, conv_id, str(assistant["id"]), selected, plan
            )
            yield {"event": "citations", "data": {"items": [c.to_dict() for c in selected]}}
            yield {
                "event": "done",
                "data": {
                    "message_id": assistant["id"],
                    "conversation_id": conv_id,
                    "answer": final_text,
                    "engine": completed["engine"],
                    "model": completed.get("model"),
                    "coverage": retrieval["coverage"],
                    "limitations": limitations,
                    "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                    "invalid_citations": invalid,
                    "claims": claims,
                    "claim_summary": summary,
                    "agents": agents,
                    "citation_verification": verification,
                },
            }
        except Exception as exc:
            logger.warning("Error en streaming RAG: %s", type(exc).__name__)
            yield {
                "event": "error",
                "data": {"message": "No se pudo completar la consulta", "code": type(exc).__name__},
            }

    @staticmethod
    def _citation_payloads(
        selected: list[Any], verification: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        by_id = {item["citation_id"]: item for item in verification}
        payloads: list[dict[str, Any]] = []
        for citation in selected:
            payload = citation.to_dict()
            payload["verification"] = by_id.get(citation.citation_id)
            payloads.append(payload)
        return payloads

    def _remember_query(
        self,
        question: str,
        conversation_id: str | None,
        message_id: str,
        citations: list[Any],
        plan: RetrievalPlan,
    ) -> None:
        """Registra la consulta como memoria; nunca como evidencia del LLM."""
        try:
            self.container.memory.record_query(
                question,
                conversation_id=conversation_id,
                message_id=message_id,
                citation_ids=[citation.citation_id for citation in citations],
                intent=plan.profile.intent,
            )
        except Exception as exc:  # pragma: no cover - la memoria no bloquea la respuesta
            logger.warning("No se pudo registrar memoria de consulta: %s", type(exc).__name__)

    def _plan(
        self, question: str, mode: str, scope_filter: ScopeFilter
    ) -> RetrievalPlan:
        settings = self.container.settings
        top_k = int(self.container.settings_repo.get("rag_top_k", settings.rag_top_k))
        return build_plan(
            question,
            settings,
            mode=mode,
            scope_active=scope_filter.active,
            top_k=top_k,
        )

    def _conversation(
        self,
        conversation_id: str | None,
        question: str,
        mode: str,
        scope: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if conversation_id:
            conversation = self.container.chat.find_conversation(conversation_id)
            if conversation is None:
                raise NotFoundError("Conversación no encontrada")
            return conversation
        title = question[:80] or "Nueva conversación"
        return self.container.chat.create_conversation(title, mode, scope)

    def _expand_graph(
        self,
        question: str,
        base_chunks: list[dict[str, Any]],
        scope: ScopeFilter,
        docs: dict[str, dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        entities = self.container.graph.all_entities()
        normalized_question = normalize_name(question)
        matches = [
            entity
            for entity in entities
            if entity.get("canonical_name")
            and (
                str(entity["canonical_name"]) in normalized_question
                or normalize_name(str(entity["name"])) in normalized_question
            )
        ]
        matches.sort(key=lambda entity: len(str(entity["name"])), reverse=True)
        selected = matches[:5]
        if not selected:
            return base_chunks, []
        resolved_scope = self.retrieval.resolve_scope(scope)
        scope_ids = set(resolved_scope) if resolved_scope is not None else None
        evidence: list[dict[str, Any]] = []
        neighbour_ids: set[str] = set()
        for entity in selected:
            subgraph = self.graph.subgraph(entity["id"], depth=2)
            labels = {node["id"]: node["label"] for node in subgraph["nodes"]}
            neighbour_ids.update(node["id"] for node in subgraph["nodes"])
            for edge in subgraph["edges"][:12]:
                edge_doc = edge.get("doc_id")
                if scope_ids is not None and edge_doc and edge_doc not in scope_ids:
                    continue
                if scope_ids is not None and not edge_doc:
                    # Sin procedencia no se puede garantizar el ámbito: se omite.
                    continue
                evidence.append(
                    {
                        "source": labels.get(edge["source"], edge["source"]),
                        "target": labels.get(edge["target"], edge["target"]),
                        "type": edge["type"],
                        "confidence": edge.get("confidence"),
                        "doc_id": edge.get("doc_id"),
                    }
                )
        if not neighbour_ids:
            return base_chunks, evidence
        placeholders = ",".join("?" for _ in neighbour_ids)
        rows = self.container.db.query_all(
            f"""
            SELECT DISTINCT m.chunk_id, c.doc_id FROM entity_mentions m
            JOIN chunks c ON c.id=m.chunk_id
            WHERE m.entity_id IN ({placeholders}) LIMIT 60
            """,
            tuple(neighbour_ids),
        )
        existing = {chunk["id"] for chunk in base_chunks}
        extra_ids = [
            row["chunk_id"]
            for row in rows
            if row["chunk_id"] not in existing
            and (scope_ids is None or row["doc_id"] in scope_ids)
        ][:8]
        if not extra_ids:
            return base_chunks, evidence
        chunk_map = self.container.chunks.by_ids(extra_ids)
        extra_chunks: list[dict[str, Any]] = []
        for chunk_id in extra_ids:
            chunk = chunk_map.get(chunk_id)
            if not chunk:
                continue
            doc = docs.get(chunk["doc_id"])
            if doc is None:
                fetched = self.container.documents.find(chunk["doc_id"])
                doc = fetched or {}
                docs[chunk["doc_id"]] = doc
            chunk["doc_title"] = doc.get("title", "")
            chunk["doc_author"] = doc.get("author")
            chunk["doc_format"] = doc.get("format")
            chunk["doc_sha256"] = doc.get("sha256")
            chunk["_score"] = 0.25
            chunk_map[chunk_id] = chunk
            extra_chunks.append(chunk)
        return base_chunks + extra_chunks, evidence

    def _relevant_insights(
        self, question: str, scope_ids: list[str] | None
    ) -> list[dict[str, Any]]:
        terms = {word.lower() for word in WORD.findall(question)}
        if not terms:
            return []
        rows = self.container.analysis.list_insights(kind="cross_analysis", limit=500)
        scored: list[tuple[float, dict[str, Any]]] = []
        for row in rows:
            if scope_ids and row["doc_a"] not in scope_ids and row["doc_b"] not in scope_ids:
                continue
            text = f"{row['claim_a']} {row['claim_b']} {row['explanation']}".lower()
            score = len(terms & {word.lower() for word in WORD.findall(text)}) / len(terms)
            if score >= 0.15:
                scored.append((score, row))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [row for _, row in scored[:8]]

    def _public_retrieval(
        self, retrieval: dict[str, Any], graph_evidence: list[dict[str, Any]]
    ) -> dict[str, Any]:
        return {
            "bm25": retrieval["bm25"],
            "vector": retrieval["vector"],
            "fused": retrieval["fused"],
            "coverage": retrieval["coverage"],
            "top_k": retrieval["top_k"],
            "candidates": retrieval["candidates"],
            "scope_ids": retrieval["scope_ids"],
            "warnings": retrieval["warnings"],
            "graph_used": bool(graph_evidence),
            "graph_evidence": graph_evidence[:15],
            "plan": retrieval.get("plan"),
        }
