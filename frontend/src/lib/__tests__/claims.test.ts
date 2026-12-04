import { describe, expect, it } from "vitest";

import { claimCoverageLabel, claimLabel, claimTone } from "../claims";

describe("claim presentation", () => {
  it("etiqueta los estados conocidos", () => {
    expect(claimLabel("LEVEL3_SUPPORTED")).toBe("Respaldada");
    expect(claimLabel("LEVEL3_PARTIAL")).toBe("Parcial");
    expect(claimLabel("INSUFFICIENT_EVIDENCE")).toBe("Sin evidencia");
  });

  it("etiqueta los estados canónicos V4", () => {
    expect(claimLabel("SUPPORTED")).toBe("Respaldada");
    expect(claimLabel("PARTIALLY_SUPPORTED")).toBe("Parcial");
    expect(claimLabel("CONTRADICTED")).toBe("Contradicha");
    expect(claimLabel("UNVERIFIED")).toBe("Sin verificar");
    expect(claimTone("CONTRADICTED")).toBe("danger");
    expect(claimTone("SUPPORTED")).toBe("success");
  });

  it("no oculta estados desconocidos", () => {
    expect(claimLabel("NUEVO_ESTADO")).toBe("NUEVO_ESTADO");
    expect(claimTone("NUEVO_ESTADO")).toBe("neutral");
  });

  it("asigna tono coherente con el respaldo", () => {
    expect(claimTone("LEVEL3_SUPPORTED")).toBe("success");
    expect(claimTone("LEVEL3_PARTIAL")).toBe("warning");
    expect(claimTone("LEVEL1_SOURCE")).toBe("info");
    expect(claimTone("INSUFFICIENT_EVIDENCE")).toBe("danger");
  });

  it("resume cobertura sin dividir por cero", () => {
    expect(claimCoverageLabel(3, 5)).toBe("3/5");
    expect(claimCoverageLabel(0, 0)).toBe("0/0");
  });
});
