from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tests.conftest import upload_fixture, wait_for_status

SHARED = """# Recuperación híbrida

La recuperación híbrida combina BM25 y búsqueda vectorial para recuperar evidencia.
La fusión RRF ordena los resultados y conserva la trazabilidad documental.
"""


def test_crosslinks_between_documents(
    worker_client: TestClient, tmp_path: Path
) -> None:
    paths = []
    for index, name in enumerate(("one.md", "two.md")):
        path = tmp_path / name
        path.write_text(f"# Documento {index + 1}\n\n{SHARED}", encoding="utf-8")
        paths.append(path)
    doc_ids = []
    for path in paths:
        response = upload_fixture(worker_client, path)
        doc_id = response.json()["document"]["id"]
        wait_for_status(worker_client, doc_id, timeout=120)
        doc_ids.append(doc_id)
    container = worker_client.app.state.container
    rows = container.db.query_all("SELECT * FROM crosslinks")
    assert rows, "debe haber enlaces interdocumentales"
    assert any(
        {row["doc_a"], row["doc_b"]} == set(doc_ids) for row in rows
    )
    assert all(row["similarity"] >= 0.5 for row in rows)
    assert all(row["chunk_a"] != row["chunk_b"] for row in rows)
