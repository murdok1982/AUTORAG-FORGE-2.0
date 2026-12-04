"""Pipeline documental de nueve etapas, idempotente y reanudable."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from app.config import Settings
from app.contracts import ChunkData, ParsedDocument
from app.core.container import ServiceContainer
from app.core.security import compute_sha256
from app.db.repositories.jobs import JobRepository
from app.graph.analysis import CrossAnalysisService
from app.graph.builder import GraphService
from app.graph.ingest import GraphIngestService
from app.ingestion.parsers.base import ParseError
from app.ingestion.parsers.registry import get_parser
from app.ingestion.service import IngestionService
from app.pipeline.chunking import CHUNKING_VERSION, Chunker
from app.pipeline.chunking_policy import build_chunker
from app.pipeline.crosslink import CrossLinkService
from app.pipeline.indexing import IndexingService
from app.pipeline.summarize import SummaryService

logger = logging.getLogger(__name__)

STAGES = [
    "VALIDATE",
    "PARSE",
    "CHUNK",
    "INDEX",
    "CROSSLINK",
    "GRAPH",
    "SUMMARIZE",
    "CROSS_ANALYZE",
    "MASTER_INDEX",
]


class JobCancelled(Exception):
    pass


class StageFailed(Exception):
    pass


class PipelineRunner:
    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        self.settings: Settings = container.settings
        self.jobs: JobRepository = container.jobs
        self.indexing: IndexingService = container.indexing
        self.ingestion: IngestionService = container.ingestion
        self.graph_ingest: GraphIngestService = container.graph_ingest
        self.summaries: SummaryService = container.summaries
        self.analysis: CrossAnalysisService = container.analysis
        self.crosslink: CrossLinkService = container.crosslink
        self.graph_service = GraphService(container.graph)

    async def run(self, job_id: str) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        doc_id = job.get("doc_id")
        if not doc_id:
            raise StageFailed("Job sin documento asociado")
        doc = self.container.documents.get(doc_id)
        self.container.documents.update(doc_id, status="PROCESSING", error=None)
        parsed_path = self.settings.tmp_path / "parsed" / f"{doc_id}.json"
        results: dict[str, Any] = {}
        for stage in STAGES:
            if self._cancelled(job_id):
                raise JobCancelled()
            version = self._stage_version(stage, doc)
            if (
                self.jobs.stage_status(job_id, stage) == "done"
                and self.jobs.stage_version(job_id, stage) == version
            ):
                results[stage] = {"resumed": True}
                continue
            self.jobs.upsert_stage(job_id, stage, status="running", version=version)
            self.jobs.add_event(
                job_id=job_id,
                doc_id=doc_id,
                stage=stage,
                message=f"Etapa {stage} iniciada",
            )
            started = time.perf_counter()
            try:
                handler: Callable[
                    [dict[str, Any], Path, str], Awaitable[dict[str, Any]]
                ] = getattr(self, f"_stage_{stage.lower()}")
                result = await handler(doc, parsed_path, job_id)
            except JobCancelled:
                self.jobs.upsert_stage(
                    job_id, stage, status="failed", version=version, error="cancelled"
                )
                raise
            except Exception as exc:
                duration = int((time.perf_counter() - started) * 1000)
                message = self.container.db.sanitized_error(exc)
                self.jobs.upsert_stage(
                    job_id,
                    stage,
                    status="failed",
                    version=version,
                    error=message,
                    duration_ms=duration,
                )
                self.jobs.add_event(
                    job_id=job_id,
                    doc_id=doc_id,
                    stage=stage,
                    level="error",
                    message=f"Etapa {stage} falló: {message}",
                )
                raise
            duration = int((time.perf_counter() - started) * 1000)
            self.jobs.upsert_stage(
                job_id,
                stage,
                status="done",
                version=version,
                checkpoint=result,
                duration_ms=duration,
            )
            self.jobs.add_event(
                job_id=job_id,
                doc_id=doc_id,
                stage=stage,
                message=f"Etapa {stage} completada",
                data={**result, "duration_ms": duration},
            )
            await self.container.events.publish(
                "ingestion",
                {
                    "kind": "stage",
                    "doc_id": doc_id,
                    "job_id": job_id,
                    "stage": stage,
                    "status": "done",
                    "duration_ms": duration,
                },
            )
            results[stage] = result
            doc = self.container.documents.get(doc_id)
        return results

    # --- Etapas ---
    async def _stage_validate(
        self, doc: dict[str, Any], parsed_path: Path, job_id: str
    ) -> dict[str, Any]:
        path = self.ingestion.document_file(doc)
        if compute_sha256(path) != doc["sha256"]:
            raise StageFailed("El hash del archivo no coincide con el registrado")
        return {"file": path.name, "size": doc["file_size"], "status": "validated"}

    async def _stage_parse(
        self, doc: dict[str, Any], parsed_path: Path, job_id: str
    ) -> dict[str, Any]:
        path = self.ingestion.document_file(doc)
        parser = get_parser(doc["format"])
        metadata = doc.get("metadata") or {}
        original_name = str(metadata.get("original_name") or path.name)
        if self.settings.parser_sandbox_enabled:
            from app.ingestion.sandbox import parse_in_sandbox

            parsed: ParsedDocument = await self._run_blocking(
                parse_in_sandbox,
                doc["format"],
                path,
                original_name=original_name,
                settings=self.settings,
            )
        else:
            logger.warning(
                "Parser en proceso principal: modo inseguro autorizado para %s",
                doc["id"],
            )
            parsed = await self._run_blocking(
                parser.parse, path, original_name=original_name
            )
        if not parsed.blocks or sum(len(block.text.strip()) for block in parsed.blocks) < 5:
            raise ParseError(
                "El documento no contiene texto extraíble"
                + (
                    "; OCR no disponible"
                    if parser.name == "pdf" and not self.settings.ocr_enabled
                    else ""
                )
            )
        parsed_path.parent.mkdir(parents=True, exist_ok=True)
        import asyncio

        await asyncio.to_thread(
            parsed_path.write_text, json.dumps(parsed.to_dict(), ensure_ascii=False), "utf-8"
        )
        vlm_available = False
        if self.settings.vlm_enabled != "false" and parsed.assets:
            vlm_available = (await self.container.llm.health(fast=True)).available
        stored_assets = []
        if parsed.assets:
            stored_assets = await self.container.assets.store_all(
                doc["id"], parsed.assets, describe_visual=vlm_available
            )
        merged_metadata = {**metadata, **parsed.metadata, "warnings": parsed.warnings}
        self.container.documents.update(
            doc["id"],
            title=parsed.title[:300],
            author=parsed.author,
            language=parsed.language,
            page_count=parsed.page_count,
            parser_version=parsed.parser_version,
            metadata_json=merged_metadata,
        )
        return {
            "blocks": len(parsed.blocks),
            "assets": len(stored_assets),
            "pages": parsed.page_count,
            "warnings": parsed.warnings,
            "parser": parsed.parser_version,
        }

    async def _stage_chunk(
        self, doc: dict[str, Any], parsed_path: Path, job_id: str
    ) -> dict[str, Any]:
        import asyncio

        if not await asyncio.to_thread(parsed_path.exists):
            raise StageFailed("No existe el resultado de parsing para reanudar")
        import asyncio

        raw = await asyncio.to_thread(parsed_path.read_text, "utf-8")
        parsed = ParsedDocument.from_dict(json.loads(raw))
        chunker, profile = build_chunker(
            parsed,
            context_budget=self.settings.ollama_num_ctx,
            embedding_model=self.container.embeddings.version,
        )
        result = chunker.chunk(doc["id"], parsed)
        if not result.chunks:
            raise StageFailed("El chunking no produjo fragmentos")
        existing_chunks = self.container.chunks.count(doc["id"])
        generation = (
            1
            if existing_chunks == 0
            else int(doc.get("chunk_generation") or 1) + 1
        )
        for chunk in result.chunks:
            chunk.version = generation
        rows = [chunk.to_row() for chunk in result.chunks]
        chapters = Chunker.chapters_to_rows(result.chapters)
        self.container.chunks.replace_document(doc["id"], rows, chapters, generation)
        self.container.documents.update(
            doc["id"],
            chunking_version=profile.version,
            chunk_generation=generation,
            status="PROCESSING",
        )
        return {
            "chunks": len(result.chunks),
            "chapters": len(result.chapters),
            "chunk_generation": generation,
            "chunking_version": profile.version,
            "chunking_profile": profile.to_dict(),
        }

    async def _stage_index(
        self, doc: dict[str, Any], parsed_path: Path, job_id: str
    ) -> dict[str, Any]:
        rows, _ = self.container.chunks.by_doc(doc["id"], page=1, page_size=100000)
        chunks = [_row_to_chunk(row) for row in rows]
        result = await self.indexing.index_chunks(doc, chunks)
        self.container.documents.update(
            doc["id"], embedding_version=result.get("embedding_version")
        )
        return result

    async def _stage_crosslink(
        self, doc: dict[str, Any], parsed_path: Path, job_id: str
    ) -> dict[str, Any]:
        return await self.crosslink.link_document(doc)

    async def _stage_graph(
        self, doc: dict[str, Any], parsed_path: Path, job_id: str
    ) -> dict[str, Any]:
        rows, _ = self.container.chunks.by_doc(doc["id"], page=1, page_size=100000)
        return await self.graph_ingest.ingest_document(doc, rows)

    async def _stage_summarize(
        self, doc: dict[str, Any], parsed_path: Path, job_id: str
    ) -> dict[str, Any]:
        rows, _ = self.container.chunks.by_doc(doc["id"], page=1, page_size=100000)
        return await self.summaries.summarize_document(doc, rows)

    async def _stage_cross_analyze(
        self, doc: dict[str, Any], parsed_path: Path, job_id: str
    ) -> dict[str, Any]:
        return await self.analysis.analyze_document(doc["id"])

    async def _stage_master_index(
        self, doc: dict[str, Any], parsed_path: Path, job_id: str
    ) -> dict[str, Any]:
        communities = self.graph_service.rebuild_communities()
        master = self.summaries.rebuild_master_index()
        chunks = self.container.chunks.count(doc["id"])
        fts = int(self.container.db.scalar("SELECT COUNT(*) FROM chunks_fts") or 0)
        if chunks == 0:
            raise StageFailed("Integridad: el documento no tiene chunks")
        if fts != self.container.chunks.count():
            raise StageFailed("Integridad: FTS5 desincronizado")
        outbox = self.container.outbox.stats()
        vector_count = self.container.vector.count(self.container.collection)
        if outbox.get("pending_total", 0) > 0:
            raise StageFailed(
                f"Integridad: {outbox.get('pending_total')} operaciones vectoriales pendientes"
            )
        if self.container.vector.available and vector_count != self.container.chunks.count():
            raise StageFailed(
                f"Integridad: Qdrant tiene {vector_count} puntos y SQLite "
                f"{self.container.chunks.count()} chunks"
            )
        self.container.chunks.prune_history(doc["id"], keep_generations=2)
        self.container.documents.update(doc["id"], status="READY", error=None)
        import asyncio

        await asyncio.to_thread(parsed_path.unlink, missing_ok=True)
        return {
            "communities": communities,
            "master_index": master,
            "vector_points": vector_count,
            "status": "READY",
        }

    # --- Helpers ---
    def _cancelled(self, job_id: str) -> bool:
        row = self.container.db.query_one(
            "SELECT cancel_requested FROM jobs WHERE id=?", (job_id,)
        )
        return bool(row and row["cancel_requested"])

    def _stage_version(self, stage: str, doc: dict[str, Any]) -> str:
        if stage == "PARSE":
            try:
                return get_parser(doc["format"]).version
            except ValueError:
                return "unknown"
        if stage == "CHUNK":
            return CHUNKING_VERSION
        if stage == "INDEX":
            return self.container.embeddings.version
        return "v1"

    async def _run_blocking(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        import asyncio

        return await asyncio.to_thread(func, *args, **kwargs)


def _row_to_chunk(row: dict[str, Any]) -> ChunkData:
    return ChunkData(
        id=row["id"],
        doc_id=row["doc_id"],
        version=int(row["version"]),
        chapter_id=row.get("chapter_id"),
        section=row.get("section"),
        page_start=row.get("page_start"),
        page_end=row.get("page_end"),
        chunk_type=row["chunk_type"],
        char_start=int(row["char_start"]),
        char_end=int(row["char_end"]),
        token_count=int(row["token_count"]),
        content_hash=row["content_hash"],
        parser_version=row["parser_version"],
        chunking_version=row["chunking_version"],
        ordinal=int(row["ordinal"]),
        content=row["content"],
    )

