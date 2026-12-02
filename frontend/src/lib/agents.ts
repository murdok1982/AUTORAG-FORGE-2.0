import type { AgentStatus } from "../api/types";

export type AgentTone = "success" | "warning" | "danger" | "neutral" | "info";

const TONES: Record<AgentStatus, AgentTone> = {
  OK: "success",
  WARN: "warning",
  FAILED: "danger",
  SKIPPED: "neutral",
};

const LABELS: Record<string, string> = {
  QUERY_ANALYST: "Analista de consulta",
  RETRIEVAL_SPECIALIST: "Especialista de recuperación",
  SECURITY_AUDITOR: "Auditor de seguridad",
  CITATION_AUDITOR: "Auditor de citas",
  CLAIM_VERIFIER: "Verificador de afirmaciones",
  QUALITY_CONTROLLER: "Control de calidad",
};

export function agentTone(status: string): AgentTone {
  return TONES[status as AgentStatus] ?? "neutral";
}

export function agentLabel(agent: string): string {
  return LABELS[agent] ?? agent;
}

export function agentSummary(approved: boolean, securityFailed: boolean): string {
  if (securityFailed) return "Bloqueado por seguridad";
  return approved ? "Aprobado" : "Sin aprobación de evidencia";
}
