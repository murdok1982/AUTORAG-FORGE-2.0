"""Benchmark reproducible de escalado del índice léxico (SQLite + FTS5).

Uso (desde backend/):
    uv run python tests/performance/bench_scale.py --sizes 1000 10000 50000 100000

El script crea una base temporal, inserta chunks sintéticos de tamaño realista y
mide BM25 (FTS5), conteo y tamaño en disco. No evalúa Ollama ni Qdrant: esos
motores tienen sus propias pruebas. Los resultados deben registrarse en
`.factory/PERFORMANCE.md` junto al hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import resource
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.db.connection import Database
from app.db.migrate import migrate
from app.db.repositories.chunks import ChunkRepository

WORDS = [
    "recuperación",
    "híbrida",
    "graphrag",
    "conocimiento",
    "entidad",
    "relación",
    "evidencia",
    "documento",
    "fragmento",
    "índice",
    "vectorial",
    "semántica",
    "consulta",
    "contexto",
    "precisión",
    "verificable",
    "procedencia",
    "página",
    "capítulo",
    "tabla",
    "fórmula",
    "figura",
    "local",
    "seguro",
]


def _content(index: int) -> str:
    start = index % len(WORDS)
    tokens = [WORDS[(start + offset) % len(WORDS)] for offset in range(60)]
    return f"documento {index} " + " ".join(tokens)


def bench(size: int) -> dict[str, float | int]:
    with tempfile.TemporaryDirectory(prefix="autorag-bench-") as directory:
        db = Database(Path(directory) / "bench.db")
        migrate(db)
        repo = ChunkRepository(db)
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO documents(id, sha256, title, format, file_path, file_size,"
                " status, created_at, updated_at) VALUES ('doc_bench','sha','Bench','txt',"
                "'x',1,'READY','now','now')"
            )
        batch = 5000
        started = time.perf_counter()
        for start in range(0, size, batch):
            rows = []
            for index in range(start, min(size, start + batch)):
                content = _content(index)
                rows.append(
                    {
                        "id": f"chk_{index:08d}",
                        "doc_id": "doc_bench",
                        "version": 1,
                        "chapter_id": None,
                        "section": f"seccion-{index % 50}",
                        "page_start": index % 500,
                        "page_end": index % 500,
                        "chunk_type": "text",
                        "char_start": 0,
                        "char_end": len(content),
                        "token_count": 60,
                        "content_hash": hashlib.sha256(content.encode()).hexdigest(),
                        "parser_version": "bench",
                        "chunking_version": "bench",
                        "ordinal": index,
                        "content": content,
                    }
                )
            repo.bulk_insert(rows)
        insert_seconds = time.perf_counter() - started

        queries = [
            "recuperación híbrida",
            "graphrag evidencia",
            "entidad conocimiento",
            "consulta vectorial",
        ]
        latencies: list[float] = []
        for query in queries:
            for _ in range(5):
                start = time.perf_counter()
                rows = repo.bm25(query, limit=40)
                latencies.append((time.perf_counter() - start) * 1000)
                assert rows
        latencies.sort()
        db_bytes = db.path.stat().st_size + sum(
            path.stat().st_size for path in db.path.parent.glob("bench.db-*")
        )
        return {
            "chunks": size,
            "insert_seconds": round(insert_seconds, 2),
            "bm25_p50_ms": round(latencies[len(latencies) // 2], 2),
            "bm25_p95_ms": round(latencies[int(len(latencies) * 0.95) - 1], 2),
            "bm25_max_ms": round(latencies[-1], 2),
            "db_mb": round(db_bytes / (1024 * 1024), 1),
            "max_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", nargs="+", type=int, default=[1000, 10000])
    args = parser.parse_args()
    results = []
    for size in args.sizes:
        result = bench(size)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))
    print(json.dumps({"results": results}, ensure_ascii=False))


if __name__ == "__main__":
    main()
