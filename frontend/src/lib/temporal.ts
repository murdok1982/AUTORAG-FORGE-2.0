export function formatValidity(
  validFrom: string | null | undefined,
  validTo: string | null | undefined,
  observedAt?: string | null,
): string {
  const start = validFrom ?? (observedAt ? observedAt.slice(0, 10) : "sin fecha");
  return validTo ? `${start} → ${validTo}` : `desde ${start}`;
}
