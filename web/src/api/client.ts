// REST client. Same origin only: the browser sends the session cookie itself; JavaScript never
// reads it. Unsafe methods echo the CSRF token from the session response in x-csrf-token.

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  csrfToken?: string | null;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

export interface RawResponse {
  status: number;
  payload: unknown;
}

export interface ErrorDetail {
  code: string;
  message: string;
}

/** Where a validation location starts: the request part, which people do not need to see. */
const LOCATION_SOURCES = new Set(["body", "query", "path", "header", "cookie"]);

function isLocationPart(part: unknown): part is string | number {
  return typeof part === "string" || typeof part === "number";
}

/**
 * The validation answer (422) is the backend envelope with a list in `detail`: each item has
 * `loc`, a Vietnamese `msg` and `type`. The stable `code` and `message` sit at the top level.
 * The field names are added to the message, so every screen that shows `message` also names them.
 */
function readValidationDetail(payload: object, items: unknown[]): ErrorDetail | null {
  const code = "code" in payload && typeof payload.code === "string" ? payload.code : null;
  const message = "message" in payload && typeof payload.message === "string" ? payload.message : null;
  if (!code || !message) return null;
  const fields: string[] = [];
  for (const item of items) {
    if (typeof item !== "object" || item === null || !("loc" in item) || !Array.isArray(item.loc)) continue;
    const parts = item.loc.filter(isLocationPart).map(String);
    const source = parts[0];
    if (parts.length > 1 && source !== undefined && LOCATION_SOURCES.has(source)) parts.shift();
    if (parts.length > 0) fields.push(parts.join("."));
  }
  const named = fields.length > 0 ? `${message} Trường cần sửa: ${fields.join(", ")}.` : message;
  return { code, message: named };
}

export function readErrorDetail(payload: unknown): ErrorDetail | null {
  if (typeof payload !== "object" || payload === null || !("detail" in payload)) return null;
  const detail = payload.detail;
  if (Array.isArray(detail)) return readValidationDetail(payload, detail);
  if (typeof detail !== "object" || detail === null) return null;
  const code = "code" in detail && typeof detail.code === "string" ? detail.code : null;
  const message = "message" in detail && typeof detail.message === "string" ? detail.message : null;
  return code && message ? { code, message } : null;
}

/** Sends the request and returns the status and decoded body, whatever the status is. */
export async function apiFetch(path: string, options: RequestOptions = {}): Promise<RawResponse> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json", ...options.headers };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (!SAFE_METHODS.has(method) && options.csrfToken) {
    headers["x-csrf-token"] = options.csrfToken;
  }
  const response = await fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  });
  if (response.status === 204) return { status: 204, payload: undefined };
  const payload: unknown = await response.json().catch(() => null);
  return { status: response.status, payload };
}

/** Throws ApiError for any non-2xx status, using the server's error code and message. */
export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { status, payload } = await apiFetch(path, options);
  if (status >= 200 && status < 300) return payload as T;
  const detail = readErrorDetail(payload);
  throw new ApiError(
    status,
    detail?.code ?? "HTTP_ERROR",
    detail?.message ?? "Yêu cầu không thành công. Hãy thử lại.",
  );
}
