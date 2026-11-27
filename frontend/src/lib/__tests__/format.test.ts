import { describe, expect, it } from "vitest";
import { formatBytes, percent, stageProgress, statusTone, truncate } from "../format";

describe("format helpers", () => {
  it("formats bytes", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
  });

  it("formats percentages clamped", () => {
    expect(percent(0.5)).toBe("50%");
    expect(percent(1.4)).toBe("100%");
    expect(percent(-1)).toBe("0%");
  });

  it("maps statuses to tones", () => {
    expect(statusTone("READY")).toBe("success");
    expect(statusTone("ERROR")).toBe("danger");
    expect(statusTone("QUEUED")).toBe("info");
    expect(statusTone("DEGRADED")).toBe("warning");
  });

  it("computes stage progress", () => {
    const progress = stageProgress([{ status: "done" }, { status: "running" }, { status: "done" }]);
    expect(progress.done).toBe(2);
    expect(progress.total).toBe(3);
    expect(progress.ratio).toBeCloseTo(2 / 3);
  });

  it("truncates long text", () => {
    expect(truncate("abcdef", 3)).toBe("abc…");
    expect(truncate("abc", 10)).toBe("abc");
  });
});
