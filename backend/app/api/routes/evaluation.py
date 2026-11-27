"""API del laboratorio de evaluación."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import get_container, require_admin
from app.core.container import ServiceContainer

router = APIRouter(tags=["evaluation"])


class DatasetItem(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    relevant_chunk_ids: list[str] = Field(min_length=1, max_length=50)


class EvaluationRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    dataset: list[DatasetItem] = Field(min_length=1, max_length=200)
    top_k: int = Field(8, ge=1, le=50)
    generate_answers: bool = False


@router.post("/evaluation/run", dependencies=[Depends(require_admin)])
async def run_evaluation(
    body: EvaluationRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    dataset = [
        {"query": item.query, "relevant_chunk_ids": item.relevant_chunk_ids}
        for item in body.dataset
    ]
    return await container.evaluation.run(
        name=body.name,
        dataset=dataset,
        top_k=body.top_k,
        generate_answers=body.generate_answers,
    )


@router.get("/evaluation")
async def list_evaluations(
    limit: int = Query(50, ge=1, le=200),
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    return {"items": container.evaluation.list_evaluations(limit)}


@router.get("/evaluation/metrics")
async def metric_definitions() -> dict[str, Any]:
    return {
        "recall_at_k": "Proporción de chunks relevantes recuperados entre los K primeros.",
        "precision_at_k": "Proporción de los K primeros resultados que son relevantes.",
        "mrr": "Inversa de la posición del primer resultado relevante.",
        "ndcg_at_k": "Ganancia acumulada descontada normalizada (relevancia binaria).",
        "citation_accuracy": "Proporción de citas cuyos excerpt existen en el chunk original.",
        "note": "Las métricas se calculan por consulta y se agregan por media aritmética.",
    }


@router.get("/evaluation/compare")
async def compare_evaluations(
    first: str,
    second: str,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, Any]:
    return container.evaluation.compare(first, second)


@router.get("/evaluation/{evaluation_id}")
async def get_evaluation(
    evaluation_id: str, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    return container.evaluation.get(evaluation_id)


class SyntheticRequest(BaseModel):
    doc_id: str = Field(min_length=3, max_length=120)
    limit: int = Field(10, ge=1, le=50)


@router.post("/evaluation/synthetic", dependencies=[Depends(require_admin)])
async def synthetic_dataset(
    body: SyntheticRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    dataset = container.evaluation.synthetic_dataset(body.doc_id, body.limit)
    return {"items": dataset, "total": len(dataset), "doc_id": body.doc_id}


@router.post("/evaluation/validate")
async def validate_dataset(
    body: EvaluationRequest, container: ServiceContainer = Depends(get_container)
) -> dict[str, Any]:
    dataset = [
        {"query": item.query, "relevant_chunk_ids": item.relevant_chunk_ids}
        for item in body.dataset
    ]
    clean = container.evaluation.validate_dataset(dataset)
    return {"valid": True, "items": len(clean)}
