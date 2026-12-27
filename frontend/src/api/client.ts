// Thin fetch wrapper: cookie-based auth (credentials: include) and uniform
// error handling. A 401 anywhere means the session is gone, so we bounce the
// browser to the backend login route, which redirects to Zitadel.

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '';

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function loginUrl(): string {
  return `${BASE}/auth/login`;
}

export function logoutUrl(): string {
  return `${BASE}/auth/logout`;
}

interface FieldError {
  type: string;
  loc: (string | number)[];
  msg: string;
}

/** Says which field was rejected. Patterns mean nothing to a reader, so they are left out. */
function describeField({ type, loc, msg }: FieldError): string {
  const name = String(loc.filter((part) => typeof part === 'string').at(-1) ?? 'Input').replaceAll('_', ' ');
  const reason = type === 'string_pattern_mismatch' ? 'contains characters that aren’t allowed' : msg.replace(/^Value error, /, '');
  return `${name.charAt(0).toUpperCase()}${name.slice(1)}: ${reason}.`;
}

async function parseError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === 'string') return body.detail;
    if (Array.isArray(body.detail)) return (body.detail as FieldError[]).map(describeField).join(' ');
  } catch {
    // Non-JSON error body; fall through to the status text.
  }
  return `${response.status} ${response.statusText}`;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  // The backend requires this header on cookie-authenticated writes (CSRF
  // defence, see auth/dependencies.py); a cross-site page can't add it.
  const headers = new Headers(init?.headers);
  headers.set('X-Requested-With', 'places');
  const response = await fetch(`${BASE}${path}`, { credentials: 'include', ...init, headers });
  if (response.status === 401) {
    window.location.assign(loginUrl());
    throw new ApiError(401, 'Not authenticated');
  }
  if (!response.ok) {
    throw new ApiError(response.status, await parseError(response));
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export function jsonBody(payload: unknown): RequestInit {
  return { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) };
}
