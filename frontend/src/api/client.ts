export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;

  constructor(
    message: string,
    status: number,
    code = "INTERNAL",
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const BASE = "/api/v1";
const CSRF_COOKIE = "autorag_csrf";
const CSRF_HEADER = "X-CSRF-Token";

let csrfToken = "";

function readCookie(name: string): string {
  try {
    for (const part of document.cookie.split(";")) {
      const [key, ...rest] = part.trim().split("=");
      if (key === name) return decodeURIComponent(rest.join("="));
    }
  } catch {
    /* cookies no disponibles */
  }
  return "";
}

export function getCsrfToken(): string {
  return csrfToken || readCookie(CSRF_COOKIE);
}

function setCsrfToken(value: string): void {
  csrfToken = value;
}

export interface SessionStatus {
  authenticated: boolean;
  token_required: boolean;
  expires_at: string | null;
  session_id?: string;
  csrf_header?: string;
  csrf_cookie?: string;
}

export interface LoginResult {
  authenticated: boolean;
  csrf_token: string;
  expires_at: string;
  session_id: string;
  ttl_minutes: number;
  token_required: boolean;
}

async function parseError(response: Response): Promise<ApiError> {
  let message = `Error ${response.status}`;
  let code = "HTTP_ERROR";
  let details: Record<string, unknown> = {};
  try {
    const body = (await response.json()) as {
      error?: { code?: string; message?: string; details?: Record<string, unknown> };
      detail?: unknown;
    };
    if (body.error) {
      message = body.error.message ?? message;
      code = body.error.code ?? code;
      details = body.error.details ?? {};
    } else if (body.detail) {
      message = typeof body.detail === "string" ? body.detail : message;
    }
  } catch {
    /* respuesta no JSON */
  }
  return new ApiError(message, response.status, code, details);
}

function authHeaders(method = "GET"): Record<string, string> {
  const headers: Record<string, string> = {};
  // El token CSRF protege las mutaciones autenticadas por cookie.
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method.toUpperCase())) {
    const csrf = getCsrfToken();
    if (csrf) headers[CSRF_HEADER] = csrf;
  }
  return headers;
}

export async function loginAdmin(token: string): Promise<LoginResult> {
  const response = await fetch(`${BASE}/session/login`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ token }),
  });
  if (!response.ok) throw await parseError(response);
  const result = (await response.json()) as LoginResult;
  setCsrfToken(result.csrf_token);
  return result;
}

export async function logoutAdmin(): Promise<void> {
  const headers = new Headers(authHeaders("POST"));
  headers.set("Content-Type", "application/json");
  const response = await fetch(`${BASE}/session/logout`, {
    method: "POST",
    credentials: "same-origin",
    headers,
  });
  setCsrfToken("");
  if (!response.ok && response.status !== 401) throw await parseError(response);
}

export async function getSession(): Promise<SessionStatus> {
  const response = await fetch(`${BASE}/session`, {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw await parseError(response);
  return (await response.json()) as SessionStatus;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  for (const [key, value] of Object.entries(authHeaders(method))) headers.set(key, value);
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers,
      credentials: "same-origin",
    });
  } catch (error) {
    throw new ApiError(
      "No se pudo contactar con la API local. ¿Está el backend en ejecución?",
      0,
      "NETWORK_ERROR",
      { cause: String(error) },
    );
  }
  if (!response.ok) throw await parseError(response);
  if (response.status === 204) return undefined as T;
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) return (await response.text()) as T;
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  delete: <T>(path: string) => request<T>(path, { method: "DELETE" }),
  upload: async <T>(path: string, form: FormData) => {
    const headers = new Headers(authHeaders("POST"));
    const response = await fetch(`${BASE}${path}`, {
      method: "POST",
      body: form,
      headers,
      credentials: "same-origin",
    });
    if (!response.ok) throw await parseError(response);
    return (await response.json()) as T;
  },
};

export async function download(path: string, filename: string): Promise<void> {
  const headers = new Headers(authHeaders("GET"));
  const response = await fetch(`${BASE}${path}`, {
    headers,
    credentials: "same-origin",
  });
  if (!response.ok) throw await parseError(response);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export type StreamHandler = (event: string, data: Record<string, unknown>) => void;

export async function streamChat(
  body: Record<string, unknown>,
  onEvent: StreamHandler,
  signal?: AbortSignal,
): Promise<void> {
  const headers = new Headers({
    "Content-Type": "application/json",
    Accept: "text/event-stream",
    ...authHeaders("POST"),
  });
  const response = await fetch(`${BASE}/chat/stream`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
    signal,
    credentials: "same-origin",
  });
  if (!response.ok) throw await parseError(response);
  if (!response.body) throw new ApiError("Streaming no soportado por el navegador", 0);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      if (!block.trim()) continue;
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) continue;
      try {
        onEvent(eventName, JSON.parse(dataLines.join("\n")) as Record<string, unknown>);
      } catch {
        /* evento malformado: se ignora */
      }
    }
  }
}
