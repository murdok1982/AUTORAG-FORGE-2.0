"""Query Planner adaptativo (ENGINE 04).

Analiza la consulta y decide qué fuentes y etapas de recuperación activar. Las
decisiones son heurísticas deterministas, explicables y registradas: el planner
**no** inventa mejoras ni afirma ganancias no medidas. Cada elección lleva su
justificación textual y el perfil de la consulta se devuelve en la respuesta de
recuperación para que sea auditable en la UI y en los benchmarks.

Reglas de honestidad:
* No se cambian pesos de fusión sin evidencia experimental; se usan los
  configurados y se documenta ``pesos por defecto``.
* El planner no accede a documentos ni a modelos: solo analiza la pregunta y la
  configuración. Así no puede filtrar información fuera de scope.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

QueryIntent = Literal[
    "FACTUAL",
    "COMPARATIVE",
    "TEMPORAL",
    "RELATIONAL",
    "PROCEDURAL",
    "CONTRADICTION",
    "EXPLORATORY",
]
Complexity = Literal["SIMPLE", "MODERATE", "COMPLEX"]

WORD = re.compile(r"[\wáéíóúñüÁÉÍÓÚÑÜ]{2,}", re.UNICODE)
YEAR = re.compile(r"\b(1[0-9]{3}|20[0-9]{2}|21[0-9]{2})\b")

INTENT_MARKERS: dict[QueryIntent, tuple[str, ...]] = {
    "COMPARATIVE": (
        "compara",
        "comparar",
        "comparación",
        "comparacion",
        "diferencia",
        "diferencias",
        "versus",
        " vs ",
        "mejor que",
        "peor que",
        "frente a",
    ),
    "CONTRADICTION": (
        "contradice",
        "contradicción",
        "contradiccion",
        "conflicto",
        "discrepa",
        "discrepancias",
        "posturas enfrentadas",
    ),
    "TEMPORAL": (
        "cuándo",
        "cuando",
        "fecha",
        "fechas",
        "cronología",
        "cronologia",
        "antes de",
        "después de",
        "despues de",
        "historia de",
        "evolución",
        "evolucion",
    ),
    "RELATIONAL": (
        "relación",
        "relacion",
        "relacionado",
        "conecta",
        "conexión",
        "conexion",
        "grafo",
        "entidad",
        "entidades",
        "quién",
        "quien",
        "quiénes",
        "quienes",
        "organización",
        "organizacion",
    ),
    "PROCEDURAL": (
        "cómo",
        "como se",
        "pasos",
        "procedimiento",
        "proceso",
        "configurar",
        "instalar",
        "ejecutar",
        "método",
        "metodo",
    ),
    "EXPLORATORY": (
        "resume",
        "resumen",
        "panorama",
        "temas",
        "qué se sabe",
        "que se sabe",
        "visión general",
        "vision general",
        "principales ideas",
    ),
}

MULTI_DOC_MARKERS = (
    "documentos",
    "fuentes",
    "bibliografía",
    "bibliografia",
    "autores",
    "corpus",
)


@dataclass(frozen=True)
class QueryProfile:
    question: str
    intent: QueryIntent
    complexity: Complexity
    token_count: int
    needs_temporal: bool
    needs_relations: bool
    needs_comparison: bool
    needs_multi_doc: bool
    scope_active: bool
    language: str
    signals: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent": self.intent,
            "complexity": self.complexity,
            "token_count": self.token_count,
            "needs_temporal": self.needs_temporal,
            "needs_relations": self.needs_relations,
            "needs_comparison": self.needs_comparison,
            "needs_multi_doc": self.needs_multi_doc,
            "scope_active": self.scope_active,
            "language": self.language,
            "signals": list(self.signals),
        }


@dataclass(frozen=True)
class RetrievalPlan:
    profile: QueryProfile
    use_bm25: bool
    use_vector: bool
    use_rerank: bool
    expand_neighbors: bool
    graph_expansion: bool
    candidates: int
    top_k: int
    bm25_weight: float
    vector_weight: float
    reasons: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile.to_dict(),
            "steps": {
                "bm25": self.use_bm25,
                "vector": self.use_vector,
                "rerank": self.use_rerank,
                "expand_neighbors": self.expand_neighbors,
                "graph_expansion": self.graph_expansion,
            },
            "candidates": self.candidates,
            "top_k": self.top_k,
            "weights": {
                "bm25": self.bm25_weight,
                "vector": self.vector_weight,
            },
            "reasons": list(self.reasons),
            "engine": "heuristic-planner-v1",
        }


def _detect_language(question: str) -> str:
    lowered = f" {question.lower()} "
    spanish = sum(
        1
        for marker in (" que ", " de ", " la ", " el ", " los ", " las ", " y ", " en ")
        if marker in lowered
    )
    english = sum(
        1
        for marker in (" the ", " of ", " and ", " what ", " how ", " in ")
        if marker in lowered
    )
    return "es" if spanish >= english else "en"


def analyze_query(question: str, *, scope_active: bool = False) -> QueryProfile:
    cleaned = " ".join(question.split())
    lowered = f" {cleaned.lower()} "
    token_count = len(WORD.findall(cleaned))
    scores: dict[QueryIntent, int] = {}
    signals: list[str] = []
    for candidate, markers in INTENT_MARKERS.items():
        hits = [marker.strip() for marker in markers if marker in lowered]
        if hits:
            scores[candidate] = len(hits)
            signals.extend(hits)
    if YEAR.search(cleaned):
        scores["TEMPORAL"] = scores.get("TEMPORAL", 0) + 1
        signals.append("year")
    if any(marker in lowered for marker in MULTI_DOC_MARKERS):
        signals.append("multi_doc")
    intent: QueryIntent = "FACTUAL"
    if scores:
        intent = max(scores.items(), key=lambda item: (item[1], item[0]))[0]
    multi_doc = "multi_doc" in signals or intent == "COMPARATIVE"
    if token_count > 28 or intent in {"COMPARATIVE", "CONTRADICTION"}:
        complexity: Complexity = "COMPLEX"
    elif token_count > 12 or intent in {"TEMPORAL", "RELATIONAL", "PROCEDURAL"}:
        complexity = "MODERATE"
    else:
        complexity = "SIMPLE"
    return QueryProfile(
        question=cleaned,
        intent=intent,
        complexity=complexity,
        token_count=token_count,
        needs_temporal=intent == "TEMPORAL",
        needs_relations=intent == "RELATIONAL",
        needs_comparison=intent == "COMPARATIVE",
        needs_multi_doc=multi_doc,
        scope_active=scope_active,
        language=_detect_language(cleaned),
        signals=tuple(dict.fromkeys(signals)),
    )


def build_plan(
    question: str,
    settings: Any,
    *,
    mode: str = "HYBRID",
    scope_active: bool = False,
    top_k: int | None = None,
    candidates: int | None = None,
) -> RetrievalPlan:
    profile = analyze_query(question, scope_active=scope_active)
    reasons: list[str] = [f"intención={profile.intent}", f"complejidad={profile.complexity}"]
    use_bm25 = True
    use_vector = True
    use_rerank = mode != "CONTRADICTIONS"
    expand_neighbors = bool(settings.rag_neighbor_expansion)
    graph_expansion = mode == "GRAPH_SYNTHESIS" or profile.needs_relations
    candidates = candidates or int(settings.rag_candidates)
    top_k = top_k or int(settings.rag_top_k)

    if profile.complexity == "SIMPLE":
        use_rerank = False
        expand_neighbors = False
        reasons.append("consulta simple: rerank y vecinos desactivados")
    elif profile.complexity == "COMPLEX":
        candidates = max(candidates, top_k * 6)
        expand_neighbors = True
        reasons.append("consulta compleja: más candidatos y expansión de vecinos")
    if profile.needs_comparison:
        use_rerank = True
        candidates = max(candidates, top_k * 5)
        reasons.append("comparación: rerank activo y candidatos ampliados")
    if profile.needs_temporal:
        reasons.append("señal temporal detectada (sin filtro de fecha automático)")
    if profile.needs_relations:
        graph_expansion = True
        reasons.append("señal relacional: expansión de grafo solicitada")
    if mode == "CONTRADICTIONS":
        use_rerank = False
        reasons.append("modo CONTRADICTIONS: rerank desactivado para preservar posturas")
    if mode == "SCOPED" and not scope_active:
        reasons.append("modo SCOPED sin scope explícito: alcance global")
    reasons.append("pesos de fusión por defecto (sin evidencia de mejora medida)")
    return RetrievalPlan(
        profile=profile,
        use_bm25=use_bm25,
        use_vector=use_vector,
        use_rerank=use_rerank,
        expand_neighbors=expand_neighbors,
        graph_expansion=graph_expansion,
        candidates=candidates,
        top_k=top_k,
        bm25_weight=float(settings.rag_bm25_weight),
        vector_weight=float(settings.rag_vector_weight),
        reasons=tuple(reasons),
    )
