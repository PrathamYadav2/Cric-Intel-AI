import type { ApiErrorDetail, ApiResponse } from '../types/api';

const DEFAULT_API_BASE_URL = '/api/v1';

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL as string | undefined;
  return (configured && configured.trim().replace(/\/+$/, '')) || DEFAULT_API_BASE_URL;
}

export class ApiClientError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function buildQueryString(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val === undefined || val === null || val === '') continue;
    sp.set(key, String(val));
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : '';
}

async function parseErrorResponse(res: Response): Promise<ApiClientError> {
  try {
    const body = (await res.json()) as { error?: ApiErrorDetail; detail?: string };
    if (body?.error) {
      return new ApiClientError(res.status, body.error.code, body.error.message, body.error.details);
    }
    if (typeof body?.detail === 'string') {
      return new ApiClientError(res.status, `HTTP_${res.status}`, body.detail);
    }
  } catch {
    // Non-JSON error body
  }
  return new ApiClientError(res.status, `HTTP_${res.status}`, res.statusText || 'Request failed');
}

export async function apiGet<T, M = Record<string, unknown> | null>(
  path: string,
  params?: Record<string, string | number | boolean | undefined | null>,
  signal?: AbortSignal,
): Promise<ApiResponse<T, M>> {
  const qs = params ? buildQueryString(params) : '';
  const url = `${getApiBaseUrl()}${path}${qs}`;
  const res = await fetch(url, {
    method: 'GET',
    headers: { Accept: 'application/json' },
    signal,
  });
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  return (await res.json()) as ApiResponse<T, M>;
}

export async function apiPost<T, B = unknown, M = Record<string, unknown> | null>(
  path: string,
  body: B,
  signal?: AbortSignal,
): Promise<ApiResponse<T, M>> {
  const url = `${getApiBaseUrl()}${path}`;
  const res = await fetch(url, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  return (await res.json()) as ApiResponse<T, M>;
}

export async function apiPut<T, B = unknown, M = Record<string, unknown> | null>(
  path: string,
  body: B,
  signal?: AbortSignal,
): Promise<ApiResponse<T, M>> {
  const url = `${getApiBaseUrl()}${path}`;
  const res = await fetch(url, {
    method: 'PUT',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  return (await res.json()) as ApiResponse<T, M>;
}

export async function apiPatch<T, B = unknown, M = Record<string, unknown> | null>(
  path: string,
  body: B,
  signal?: AbortSignal,
): Promise<ApiResponse<T, M>> {
  const url = `${getApiBaseUrl()}${path}`;
  const res = await fetch(url, {
    method: 'PATCH',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  return (await res.json()) as ApiResponse<T, M>;
}

export async function apiDelete<T, M = Record<string, unknown> | null>(
  path: string,
  signal?: AbortSignal,
): Promise<ApiResponse<T, M>> {
  const url = `${getApiBaseUrl()}${path}`;
  const res = await fetch(url, {
    method: 'DELETE',
    headers: { Accept: 'application/json' },
    signal,
  });
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  return (await res.json()) as ApiResponse<T, M>;
}
