import { describe, expect, it } from "vitest";

import { formatValidity } from "../temporal";

describe("formatValidity", () => {
  it("muestra intervalo cerrado", () => {
    expect(formatValidity("2020-01-01", "2021-12-31")).toBe("2020-01-01 → 2021-12-31");
  });

  it("usa la fecha de observación si falta valid_from", () => {
    expect(formatValidity(null, null, "2026-12-02T10:00:00+00:00")).toBe("desde 2026-12-02");
  });

  it("declara ausencia total de fecha", () => {
    expect(formatValidity(undefined, undefined)).toBe("desde sin fecha");
  });
});
