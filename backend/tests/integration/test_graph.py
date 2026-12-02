from __future__ import annotations

from fastapi.testclient import TestClient

from app.graph.builder import GraphService


def _seed_graph(client: TestClient) -> tuple[str, str, str]:
    container = client.app.state.container
    doc = container.documents.create(
        sha256="sha_graph",
        title="Grafo de prueba",
        fmt="txt",
        file_path="library/sha_graph.txt",
        file_size=10,
    )
    container.documents.update(doc["id"], status="READY")
    with container.db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO chunks(id, doc_id, version, chunk_type, char_start, char_end,
                token_count, content_hash, parser_version, chunking_version, ordinal, content)
            VALUES ('chk_g1',?,1,'text',0,10,2,'h','p','c',0,'GraphRAG depende de grafos')
            """,
            (doc["id"],),
        )
    source = container.graph.create_entity(
        name="GraphRAG", canonical_name="graphrag", entity_type="method"
    )
    target = container.graph.create_entity(
        name="Knowledge Graph", canonical_name="knowledge graph", entity_type="concept"
    )
    container.graph.add_relation(
        source_entity_id=source["id"],
        target_entity_id=target["id"],
        relation_type="dependency",
        doc_id=doc["id"],
        chunk_id="chk_g1",
        page=1,
        excerpt="GraphRAG depende de grafos",
        confidence=0.9,
        extractor_model="test",
    )
    container.graph.add_mention(
        entity_id=source["id"],
        doc_id=doc["id"],
        chunk_id="chk_g1",
        page=1,
        excerpt="GraphRAG",
        confidence=0.9,
        extractor_model="test",
    )
    GraphService(container.graph).rebuild_communities()
    return source["id"], target["id"], doc["id"]


def test_graph_api_nodes_edges_and_filters(client: TestClient) -> None:
    source, target, _ = _seed_graph(client)
    response = client.get("/api/v1/graph")
    assert response.status_code == 200
    body = response.json()
    assert {node["id"] for node in body["nodes"]} >= {source, target}
    assert any(edge["type"] == "dependency" for edge in body["edges"])
    filtered = client.get("/api/v1/graph", params={"relation_type": "cause"}).json()
    assert filtered["stats"]["edges"] == 0
    entities = client.get("/api/v1/entities", params={"q": "GraphRAG"}).json()
    assert entities["total"] == 1


def test_subgraph_and_path(client: TestClient) -> None:
    source, target, _ = _seed_graph(client)
    subgraph = client.get(
        "/api/v1/graph/subgraph", params={"entity_id": source, "depth": 1}
    ).json()
    assert {node["id"] for node in subgraph["nodes"]} == {source, target}
    path = client.get(
        "/api/v1/graph/path", params={"source": source, "target": target}
    ).json()
    assert path["found"] is True
    assert path["labels"] == ["GraphRAG", "Knowledge Graph"]
    centrality = client.get("/api/v1/graph/centrality").json()
    assert centrality["centrality"]


def test_entity_detail_and_relations(client: TestClient) -> None:
    source, _, doc_id = _seed_graph(client)
    detail = client.get(f"/api/v1/entities/{source}").json()
    assert detail["name"] == "GraphRAG"
    assert detail["mentions"]
    assert detail["relations"]
    assert detail["documents"][0]["id"] == doc_id
    relations = client.get("/api/v1/relations", params={"type": "dependency"}).json()
    assert relations["total"] == 1


def test_graph_provenance_is_preserved(client: TestClient) -> None:
    source, _, doc_id = _seed_graph(client)
    detail = client.get(f"/api/v1/entities/{source}").json()
    mention = detail["mentions"][0]
    relation = detail["relations"][0]
    for link in (mention, relation):
        assert link["doc_id"] == doc_id
        assert link["chunk_id"] == "chk_g1"
        assert link["page"] == 1
        assert link["excerpt"]
        assert link["confidence"] == 0.9
        assert link["extractor_model"] == "test"
    assert detail["documents"][0]["id"] == doc_id


def test_merge_and_revert_endpoint(client: TestClient) -> None:
    source, target, _ = _seed_graph(client)
    response = client.post(
        f"/api/v1/entities/{source}/merge",
        json={"target_id": target, "similarity": 0.97, "rationale": "sinónimos"},
    )
    assert response.status_code == 200, response.text
    merge_id = response.json()["merge_id"]
    assert client.get(f"/api/v1/entities/{target}").status_code == 404
    names = [item["name"] for item in client.get("/api/v1/entities").json()["items"]]
    assert "Knowledge Graph" not in names
    reverted = client.post(f"/api/v1/entities/merges/{merge_id}/revert")
    assert reverted.status_code == 200
    assert client.get(f"/api/v1/entities/{target}").status_code == 200


def test_communities_endpoint(client: TestClient) -> None:
    _seed_graph(client)
    response = client.get("/api/v1/graph/communities")
    assert response.status_code == 200
    assert response.json()["items"]
    rebuild = client.post("/api/v1/graph/communities/rebuild")
    assert rebuild.status_code == 200
    assert rebuild.json()["communities"] >= 1


def test_temporal_relation_filtering_and_history(client: TestClient) -> None:
    source, _, doc_id = _seed_graph(client)
    relations = client.get("/api/v1/relations").json()["items"]
    relation_id = relations[0]["id"]
    updated = client.patch(
        f"/api/v1/relations/{relation_id}/validity",
        json={"valid_from": "2020-01-01", "valid_to": "2021-12-31"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["relation"]["valid_from"] == "2020-01-01"

    inside = client.get("/api/v1/relations", params={"as_of": "2021-06-01"}).json()
    assert inside["total"] == 1
    outside = client.get("/api/v1/relations", params={"as_of": "2023-01-01"}).json()
    assert outside["total"] == 0
    graph = client.get("/api/v1/graph", params={"as_of": "2023-01-01"}).json()
    assert graph["stats"]["edges"] == 0

    history = client.get(f"/api/v1/entities/{source}/history").json()
    relation_items = [item for item in history["items"] if item["kind"] == "dependency"]
    assert relation_items
    assert relation_items[0]["valid_from"] == "2020-01-01"
    assert relation_items[0]["doc_id"] == doc_id


def test_temporal_claim_history(client: TestClient) -> None:
    source, _, doc_id = _seed_graph(client)
    claim_id = client.app.state.container.graph.add_claim(
        doc_id=doc_id,
        chunk_id="chk_g1",
        page=1,
        text="GraphRAG depende de grafos de conocimiento.",
        confidence=0.8,
        extractor_model="test",
        subject_entity_id=source,
    )
    updated = client.patch(
        f"/api/v1/claims/{claim_id}/validity",
        json={"valid_from": "2019-01-01", "valid_to": "2022-12-31"},
    )
    assert updated.status_code == 200, updated.text
    history = client.get(f"/api/v1/entities/{source}/history").json()
    claim_items = [item for item in history["items"] if item["kind"] == "claim"]
    assert claim_items
    assert claim_items[0]["valid_from"] == "2019-01-01"
    assert claim_items[0]["text"].startswith("GraphRAG")


def test_invalid_temporal_window_is_rejected(client: TestClient) -> None:
    _seed_graph(client)
    relation_id = client.get("/api/v1/relations").json()["items"][0]["id"]
    response = client.patch(
        f"/api/v1/relations/{relation_id}/validity",
        json={"valid_from": "2024-01-01", "valid_to": "2023-01-01"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_validity_of_missing_relation_is_404(client: TestClient) -> None:
    response = client.patch(
        "/api/v1/relations/rel_missing/validity",
        json={"valid_from": "2020-01-01"},
    )
    assert response.status_code == 404
