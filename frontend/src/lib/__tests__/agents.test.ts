import { describe, expect, it } from "vitest";

import { agentLabel, agentSummary, agentTone } from "../agents";

describe("agent presentation", () => {
  it("mapea estados a tonos", () => {
    expect(agentTone("OK")).toBe("success");
    expect(agentTone("WARN")).toBe("warning");
    expect(agentTone("FAILED")).toBe("danger");
    expect(agentTone("SKIPPED")).toBe("neutral");
    expect(agentTone("OTRO")).toBe("neutral");
  });

  it("traduce agentes conocidos y conserva desconocidos", () => {
    expect(agentLabel("SECURITY_AUDITOR")).toBe("Auditor de seguridad");
    expect(agentLabel("NUEVO_AGENTE")).toBe("NUEVO_AGENTE");
  });

  it("resume la decisión del supervisor", () => {
    expect(agentSummary(true, false)).toBe("Aprobado");
    expect(agentSummary(false, false)).toBe("Sin aprobación de evidencia");
    expect(agentSummary(false, true)).toBe("Bloqueado por seguridad");
  });
});
