"""Orquestador de evidencia multiagente (ENGINE 06).

No se usan agentes para añadir complejidad decorativa: cada uno tiene una
responsabilidad verificable y el supervisor limita iteraciones, presupuesto y
aprobación. El flujo es determinista (sin bucles abiertos) y cada paso registra
su resultado para auditoría en la respuesta.

Agentes:
* QUERY_ANALYST — intención y complejidad.
* RETRIEVAL_SPECIALIST — plan de recuperación.
* SECURITY_AUDITOR — hermetismo de scope (bloqueante).
* CITATION_AUDITOR — citas inválidas o ausentes.
* CLAIM_VERIFIER — respaldo por afirmación.
* QUALITY_CONTROLLER — decisión final sobre las salidas anteriores.

Ningún agente se aprueba a sí mismo: el controlador de calidad solo agrega
resultados previos y un fallo de seguridad bloquea la entrega.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Literal

from app.rag.planner import RetrievalPlan

StepStatus = Literal["OK", "WARN", "FAILED", "SKIPPED"]
MAX_STEPS = 8


@dataclass
class AgentStep:
    agent: str
    status: StepStatus
    detail: str
    latency_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent": self.agent,
            "status": self.status,
            "detail": self.detail,
            "latency_ms": round(self.latency_ms, 3),
        }


@dataclass
class AgentTrace:
    steps: list[AgentStep] = field(default_factory=list)
    approved: bool = True
    security_failed: bool = False
    iterations: int = 1
    budget_steps: int = MAX_STEPS
    model_calls: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": "deterministic-supervisor-v1",
            "steps": [step.to_dict() for step in self.steps],
            "approved": self.approved,
            "security_failed": self.security_failed,
            "iterations": self.iterations,
            "budget_steps": self.budget_steps,
            "model_calls": self.model_calls,
            "note": (
                "Supervisor determinista: sin ciclos abiertos; seguridad y evidencia "
                "se evalúan por separado."
            ),
        }


class EvidenceOrchestrator:
    def __init__(self, *, budget_steps: int = MAX_STEPS) -> None:
        self.budget_steps = max(1, min(budget_steps, 32))

    def _step(
        self,
        trace: AgentTrace,
        agent: str,
        status: StepStatus,
        detail: str,
        started: float,
    ) -> None:
        if len(trace.steps) >= self.budget_steps:
            return
        trace.steps.append(
            AgentStep(
                agent=agent,
                status=status,
                detail=detail,
                latency_ms=(time.perf_counter() - started) * 1000,
            )
        )

    def run(
        self,
        *,
        plan: RetrievalPlan,
        chunks: list[dict[str, Any]],
        scope_ids: list[str] | None,
        citations: list[Any],
        invalid_citations: list[str],
        claims: list[dict[str, Any]],
        claim_summary: dict[str, Any],
    ) -> AgentTrace:
        trace = AgentTrace(budget_steps=self.budget_steps)
        start = time.perf_counter()
        self._step(
            trace,
            "QUERY_ANALYST",
            "OK",
            f"intención={plan.profile.intent}; complejidad={plan.profile.complexity}",
            start,
        )
        start = time.perf_counter()
        active = [name for name, enabled in plan.to_dict()["steps"].items() if enabled]
        self._step(
            trace,
            "RETRIEVAL_SPECIALIST",
            "OK" if active else "WARN",
            "etapas activas=" + ",".join(active) if active else "sin etapas activas",
            start,
        )

        start = time.perf_counter()
        if scope_ids is None:
            self._step(trace, "SECURITY_AUDITOR", "OK", "sin scope restringido", start)
        else:
            allowed = set(scope_ids)
            foreign = [
                str(chunk.get("doc_id"))
                for chunk in chunks
                if str(chunk.get("doc_id")) not in allowed
            ]
            if foreign:
                trace.security_failed = True
                self._step(
                    trace,
                    "SECURITY_AUDITOR",
                    "FAILED",
                    f"{len(foreign)} fragmentos fuera del scope autorizado",
                    start,
                )
            else:
                self._step(
                    trace,
                    "SECURITY_AUDITOR",
                    "OK",
                    f"scope hermético sobre {len(chunks)} fragmentos",
                    start,
                )

        start = time.perf_counter()
        if invalid_citations:
            self._step(
                trace,
                "CITATION_AUDITOR",
                "WARN",
                f"{len(invalid_citations)} citas inválidas neutralizadas",
                start,
            )
        elif not citations:
            self._step(
                trace,
                "CITATION_AUDITOR",
                "WARN",
                "respuesta sin citas verificables",
                start,
            )
        else:
            self._step(
                trace,
                "CITATION_AUDITOR",
                "OK",
                f"{len(citations)} citas verificadas",
                start,
            )

        start = time.perf_counter()
        total = int(claim_summary.get("total", 0) or 0)
        unsupported = int(claim_summary.get("unsupported", 0) or 0)
        contradicted = int(claim_summary.get("contradicted", 0) or 0)
        if not claims:
            self._step(
                trace, "CLAIM_VERIFIER", "SKIPPED", "sin afirmaciones atómicas", start
            )
        elif contradicted:
            self._step(
                trace,
                "CLAIM_VERIFIER",
                "WARN",
                f"{contradicted}/{total} afirmaciones contradicen la evidencia citada",
                start,
            )
        elif unsupported:
            self._step(
                trace,
                "CLAIM_VERIFIER",
                "WARN",
                f"{unsupported}/{total} afirmaciones sin respaldo léxico suficiente",
                start,
            )
        else:
            self._step(
                trace,
                "CLAIM_VERIFIER",
                "OK",
                f"{total} afirmaciones con respaldo verificable",
                start,
            )

        start = time.perf_counter()
        evidence_ok = trace.security_failed is False
        if claims and total and unsupported == total:
            evidence_ok = False
        if contradicted:
            evidence_ok = False
        trace.approved = trace.security_failed is False and evidence_ok
        if trace.security_failed:
            detail = "rechazado: fallo de seguridad"
        elif contradicted:
            detail = "rechazado: afirmaciones contradichas por la evidencia"
        elif not evidence_ok:
            detail = "rechazado: ninguna afirmación con respaldo"
        else:
            detail = "aprobado: seguridad y evidencia coherentes"
        self._step(
            trace,
            "QUALITY_CONTROLLER",
            "OK" if trace.approved else "FAILED",
            detail,
            start,
        )
        return trace
