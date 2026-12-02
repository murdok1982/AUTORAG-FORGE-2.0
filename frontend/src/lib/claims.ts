import type { ClaimStatus } from "../api/types";

export type ClaimTone = "success" | "warning" | "danger" | "info" | "neutral";

const LABELS: Record<ClaimStatus, string> = {
  LEVEL3_SUPPORTED: "Respaldada",
  LEVEL3_PARTIAL: "Parcial",
  LEVEL2_INTEGRITY: "Solo integridad",
  LEVEL1_SOURCE: "Solo fuente",
  INSUFFICIENT_EVIDENCE: "Sin evidencia",
};

const TONES: Record<ClaimStatus, ClaimTone> = {
  LEVEL3_SUPPORTED: "success",
  LEVEL3_PARTIAL: "warning",
  LEVEL2_INTEGRITY: "neutral",
  LEVEL1_SOURCE: "info",
  INSUFFICIENT_EVIDENCE: "danger",
};

export function claimLabel(status: string): string {
  return LABELS[status as ClaimStatus] ?? status;
}

export function claimTone(status: string): ClaimTone {
  return TONES[status as ClaimStatus] ?? "neutral";
}

export function claimCoverageLabel(supported: number, total: number): string {
  if (total <= 0) return "0/0";
  return `${supported}/${total}`;
}
