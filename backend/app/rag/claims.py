"""Motor de razonamiento basado en evidencia: afirmaciones atómicas y verificación.

La verificación es deliberadamente determinista y auditable:

* **Nivel 1 — existencia de la fuente:** la cita referenciada existe, apunta a un
  chunk real y a un documento real.
* **Nivel 2 — integridad criptográfica:** el fragmento citado es un subcadena
  exacta del contenido persistido y su SHA-256 coincide con el hash almacenado.
* **Nivel 3 — respaldo semántico:** se mide la cobertura léxica de los términos
  de contenido de la afirmación sobre la evidencia citada. **No** es un juicio
  NLI ni una probabilidad de verdad; se etiqueta explícitamente como
  ``lexical_overlap`` para no presentar una heurística como certeza.

Una afirmación sin evidencia verificable nunca se promociona a hecho: se marca
``INSUFFICIENT_EVIDENCE`` y se conserva como ``UNKNOWN``.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.contracts import Citation
from app.rag.citations import extract_markers, normalize, validate_citation

ClaimType = Literal[
    "FACT",
    "INFERENCE",
    "HYPOTHESIS",
    "CONTRADICTION",
    "TEMPORAL_CLAIM",
    "UNKNOWN",
]
ClaimStatus = Literal[
    "INSUFFICIENT_EVIDENCE",
    "LEVEL1_SOURCE",
    "LEVEL2_INTEGRITY",
    "LEVEL3_SUPPORTED",
    "LEVEL3_PARTIAL",
]

WORD = re.compile(r"[\wáéíóúñüÁÉÍÓÚÑÜ]{3,}", re.UNICODE)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
YEAR = re.compile(r"\b(1[0-9]{3}|20[0-9]{2}|21[0-9]{2})\b")
HYPOTHESIS_MARKERS = (
    "podría",
    "podrian",
    "podrían",
    "posiblemente",
    "probablemente",
    "quizás",
    "quizas",
    "tal vez",
    "es posible que",
    "cabría",
    "cabe suponer",
    "hipótesis",
    "hipotesis",
)
INFERENCE_MARKERS = (
    "por tanto",
    "por lo tanto",
    "en consecuencia",
    "por consiguiente",
    "esto implica",
    "se deduce",
    "se infiere",
    "en resumen",
    "por ende",
)
CONTRADICTION_MARKERS = (
    "sin embargo",
    "no obstante",
    "en contraste",
    "por el contrario",
    "en cambio",
    "contradice",
    "frente a",
)
STOPWORDS = frozenset(
    {
        "para",
        "como",
        "este",
        "esta",
        "estos",
        "estas",
        "esto",
        "esos",
        "esas",
        "aquel",
        "aquella",
        "desde",
        "hasta",
        "entre",
        "sobre",
        "también",
        "tambien",
        "donde",
        "cuando",
        "porque",
        "aunque",
        "mientras",
        "según",
        "segun",
        "cada",
        "otro",
        "otra",
        "otros",
        "otras",
        "mismo",
        "misma",
        "puede",
        "pueden",
        "debe",
        "deben",
        "tiene",
        "tienen",
        "hace",
        "hacen",
        "sino",
        "solo",
        "sólo",
        "más",
        "mas",
        "menos",
        "muy",
        "todo",
        "toda",
        "todos",
        "todas",
        "nada",
        "algo",
        "unos",
        "unas",
        "del",
        "las",
        "los",
        "con",
        "por",
        "que",
        "les",
        "una",
        "uno",
        "sus",
        "sea",
        "ser",
        "son",
        "fue",
        "han",
        "hay",
        "era",
        "esa",
        "ese",
        "the",
        "and",
        "for",
        "with",
    }
)

SUPPORT_THRESHOLD = 0.60
PARTIAL_THRESHOLD = 0.35


def _content_terms(text: str) -> set[str]:
    return {
        token.lower()
        for token in WORD.findall(text)
        if len(token) >= 4 and token.lower() not in STOPWORDS
    }


def _claim_id(text: str, citation_ids: list[str]) -> str:
    digest = hashlib.sha256(
        (normalize(text).lower() + "|" + ",".join(citation_ids)).encode("utf-8")
    ).hexdigest()
    return f"clm_{digest[:16]}"


@dataclass
class EvidenceLink:
    citation_id: str
    chunk_id: str
    doc_id: str
    level: int
    excerpt: str
    support: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "citation_id": self.citation_id,
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "level": self.level,
            "excerpt": self.excerpt,
            "support": round(self.support, 4),
        }


@dataclass
class Claim:
    claim_id: str
    text: str
    claim_type: ClaimType
    status: ClaimStatus
    confidence: float
    citation_ids: list[str] = field(default_factory=list)
    evidence: list[EvidenceLink] = field(default_factory=list)
    method: str = "lexical_overlap"

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim_id": self.claim_id,
            "text": self.text,
            "claim_type": self.claim_type,
            "status": self.status,
            "confidence": round(self.confidence, 4),
            "citation_ids": list(self.citation_ids),
            "evidence": [link.to_dict() for link in self.evidence],
            "method": self.method,
        }


def split_claims(answer: str) -> list[tuple[str, list[str]]]:
    """Divide una respuesta en afirmaciones atómicas con sus marcadores CIT.

    Se descartan encabezados de fuentes, viñetas vacías y líneas meramente
    estructurales. Los marcadores se eliminan del texto de la afirmación y se
    devuelven asociados para poder vincular evidencia.
    """
    claims: list[tuple[str, list[str]]] = []
    for raw_line in answer.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.lower().startswith(("fuentes:", "sources:")):
            continue
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = re.sub(r"^[-*•]\s+", "", line)
        # Une la cita al enunciado que respalda: "frase. [CIT-001]" no debe
        # separarse en dos fragmentos donde el marcador quede huérfano.
        line = re.sub(
            r"([.!?])\s+(\[?CIT-\d{1,6}\]?)",
            r"\1\2",
            line,
            flags=re.IGNORECASE,
        )
        for sentence in SENTENCE_SPLIT.split(line):
            sentence = sentence.strip()
            if len(sentence) < 25:
                continue
            markers = extract_markers(sentence)
            if not markers and sentence.rstrip().endswith(":"):
                # Encabezado o frase introductoria sin proposición verificable.
                continue
            text = re.sub(r"\[?CIT-\d{1,6}\]?", "", sentence, flags=re.IGNORECASE)
            text = re.sub(r"\[cita no verificada\]", "", text, flags=re.IGNORECASE)
            text = re.sub(r"\s{2,}", " ", text).strip(" -–—:;,")
            if len(text) < 20:
                continue
            claims.append((text, markers))
    return claims


def classify_claim(text: str, citation_ids: list[str]) -> ClaimType:
    lowered = text.lower()
    if any(marker in lowered for marker in CONTRADICTION_MARKERS) and len(citation_ids) >= 2:
        return "CONTRADICTION"
    if any(marker in lowered for marker in HYPOTHESIS_MARKERS):
        return "HYPOTHESIS"
    if YEAR.search(text):
        return "TEMPORAL_CLAIM"
    if any(marker in lowered for marker in INFERENCE_MARKERS):
        return "INFERENCE"
    if citation_ids:
        return "FACT"
    return "UNKNOWN"


def _semantic_support(claim_text: str, content: str) -> float:
    claim_terms = _content_terms(claim_text)
    if not claim_terms:
        return 0.0
    evidence_terms = _content_terms(content)
    return len(claim_terms & evidence_terms) / len(claim_terms)


def verify_claim(
    text: str,
    citation_ids: list[str],
    citations: dict[str, Citation],
    chunk_map: dict[str, dict[str, Any]],
    docs: dict[str, dict[str, Any]],
) -> Claim:
    evidence: list[EvidenceLink] = []
    level1 = False
    level2 = False
    supported = 0
    best_support = 0.0
    claim_terms = _content_terms(text)
    for citation_id in citation_ids:
        citation = citations.get(citation_id)
        if citation is None:
            continue
        chunk = chunk_map.get(citation.chunk_id)
        doc = docs.get(citation.doc_id)
        if chunk is None or doc is None:
            continue
        level1 = True
        integrity = validate_citation(citation, chunk, doc.get("title"))
        if not integrity:
            evidence.append(
                EvidenceLink(
                    citation_id=citation_id,
                    chunk_id=citation.chunk_id,
                    doc_id=citation.doc_id,
                    level=1,
                    excerpt=citation.excerpt,
                    support=0.0,
                )
            )
            continue
        level2 = True
        support = _semantic_support(text, str(chunk.get("content", "")))
        best_support = max(best_support, support)
        if support >= PARTIAL_THRESHOLD and claim_terms:
            supported += 1
        evidence.append(
            EvidenceLink(
                citation_id=citation_id,
                chunk_id=citation.chunk_id,
                doc_id=citation.doc_id,
                level=3,
                excerpt=citation.excerpt,
                support=support,
            )
        )
    if not level1:
        status: ClaimStatus = "INSUFFICIENT_EVIDENCE"
    elif not level2:
        status = "LEVEL1_SOURCE"
    elif best_support >= SUPPORT_THRESHOLD:
        status = "LEVEL3_SUPPORTED"
    elif supported:
        status = "LEVEL3_PARTIAL"
    else:
        status = "LEVEL2_INTEGRITY"
    claim_type = classify_claim(text, citation_ids)
    if status == "INSUFFICIENT_EVIDENCE":
        claim_type = "UNKNOWN"
    confidence = best_support if status.startswith("LEVEL3") else 0.0
    return Claim(
        claim_id=_claim_id(text, citation_ids),
        text=text,
        claim_type=claim_type,
        status=status,
        confidence=confidence,
        citation_ids=list(citation_ids),
        evidence=evidence,
    )


def verify_claims(
    answer: str,
    citations: list[Citation],
    chunk_map: dict[str, dict[str, Any]],
    docs: dict[str, dict[str, Any]],
) -> list[Claim]:
    by_id = {citation.citation_id: citation for citation in citations}
    claims: list[Claim] = []
    for text, citation_ids in split_claims(answer):
        claims.append(verify_claim(text, citation_ids, by_id, chunk_map, docs))
    return claims


def claim_summary(claims: list[Claim]) -> dict[str, Any]:
    total = len(claims)
    supported = sum(1 for claim in claims if claim.status == "LEVEL3_SUPPORTED")
    partial = sum(1 for claim in claims if claim.status == "LEVEL3_PARTIAL")
    unsupported = total - supported - partial
    return {
        "total": total,
        "supported": supported,
        "partial": partial,
        "unsupported": unsupported,
        "coverage": round((supported + partial * 0.5) / total, 4) if total else 0.0,
        "method": "lexical_overlap",
        "note": (
            "La cobertura mide solapamiento léxico con la evidencia citada; "
            "no es una probabilidad de verdad ni un juicio NLI."
        ),
    }
