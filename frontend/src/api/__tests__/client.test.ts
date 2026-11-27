import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

type Call = { url: string; init: RequestInit };

const calls: Call[] = [];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("api client session handling", () => {
  beforeEach(() => {
    calls.length = 0;
    vi.resetModules();
    document.cookie = "autorag_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init: RequestInit = {}) => {
        calls.push({ url: String(url), init });
        if (String(url).endsWith("/session/login")) {
          document.cookie = "autorag_csrf=csrf-123; path=/";
          return jsonResponse({
            authenticated: true,
            csrf_token: "csrf-123",
            expires_at: "2030-01-01T00:00:00+00:00",
            session_id: "ses_1",
            ttl_minutes: 60,
            token_required: true,
          });
        }
        return jsonResponse({ ok: true });
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("exchanges the admin token for a CSRF token and cookie", async () => {
    const client = await import("../client");
    const result = await client.loginAdmin("token-secreto");
    expect(result.csrf_token).toBe("csrf-123");
    const loginCall = calls[0]!;
    expect(loginCall.url).toBe("/api/v1/session/login");
    expect(loginCall.init.credentials).toBe("same-origin");
    expect(JSON.parse(String(loginCall.init.body))).toEqual({ token: "token-secreto" });
  });

  it("adds CSRF header only to mutating requests", async () => {
    const client = await import("../client");
    await client.loginAdmin("token-secreto");
    await client.request("/settings", { method: "PATCH", body: JSON.stringify({}) });
    await client.request("/system/info");
    const patchCall = calls[1]!;
    const getCall = calls[2]!;
    const patchHeaders = new Headers(patchCall.init.headers);
    const getHeaders = new Headers(getCall.init.headers);
    expect(patchHeaders.get("X-CSRF-Token")).toBe("csrf-123");
    expect(getHeaders.get("X-CSRF-Token")).toBeNull();
    expect(patchCall.init.credentials).toBe("same-origin");
  });

  it("never stores credentials in localStorage", async () => {
    const client = await import("../client");
    await client.loginAdmin("token-secreto");
    expect(localStorage.getItem("autorag.adminToken")).toBeNull();
    expect(JSON.stringify(localStorage)).not.toContain("token-secreto");
  });
});
