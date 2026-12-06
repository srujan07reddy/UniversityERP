import type { APIErrorDetail, APIErrorResponse, APIResponse, TokenResponse } from '@/types';

const ACCESS_TOKEN_KEY = 'ju_erp_access_token';
const REFRESH_TOKEN_KEY = 'ju_erp_refresh_token';

export const API_BASE_URL: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, '') ||
  (import.meta.env.DEV ? 'http://localhost:8000/api/v1' : '/api/v1');

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly errorCode: string;
  public readonly details?: Array<{ field?: string | null; message: string }>;
  public readonly requestId?: string | null;

  constructor(
    message: string,
    status: number,
    errorCode = 'API_ERROR',
    details?: Array<{ field?: string | null; message: string }>,
    requestId?: string | null
  ) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.errorCode = errorCode;
    this.details = details;
    this.requestId = requestId;
  }
}

export const tokenStorage = {
  getAccessToken(): string | null {
    try {
      return localStorage.getItem(ACCESS_TOKEN_KEY);
    } catch {
      return null;
    }
  },
  getRefreshToken(): string | null {
    try {
      return localStorage.getItem(REFRESH_TOKEN_KEY);
    } catch {
      return null;
    }
  },
  setTokens(accessToken: string, refreshToken: string): void {
    try {
      localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
      localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
    } catch {
      // Ignore storage failures
    }
  },
  clearTokens(): void {
    try {
      localStorage.removeItem(ACCESS_TOKEN_KEY);
      localStorage.removeItem(REFRESH_TOKEN_KEY);
    } catch {
      // Ignore storage failures
    }
  },
};

let onSessionExpiredHandler: (() => void) | null = null;
let inFlightRefreshPromise: Promise<string | null> | null = null;

export function registerSessionExpiredHandler(handler: () => void): void {
  onSessionExpiredHandler = handler;
}

function generateRequestId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `req-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

async function refreshAccessToken(): Promise<string | null> {
  if (inFlightRefreshPromise) {
    return inFlightRefreshPromise;
  }

  inFlightRefreshPromise = (async () => {
    const refreshToken = tokenStorage.getRefreshToken();
    if (!refreshToken) {
      return null;
    }
    try {
      const res = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Request-ID': generateRequestId(),
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!res.ok) {
        tokenStorage.clearTokens();
        onSessionExpiredHandler?.();
        return null;
      }
      const payload = (await res.json()) as APIResponse<TokenResponse>;
      tokenStorage.setTokens(payload.data.access_token, payload.data.refresh_token);
      return payload.data.access_token;
    } catch {
      return null;
    } finally {
      inFlightRefreshPromise = null;
    }
  })();

  return inFlightRefreshPromise;
}

interface RequestOptions extends RequestInit {
  skipAuth?: boolean;
  retryOnUnauthorized?: boolean;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<APIResponse<T>> {
  const { skipAuth = false, retryOnUnauthorized = true, headers, ...rest } = options;

  const url = path.startsWith('http') ? path : `${API_BASE_URL}${path.startsWith('/') ? '' : '/'}${path}`;
  const reqHeaders = new Headers(headers);
  const isFormData = typeof FormData !== 'undefined' && rest.body instanceof FormData;
  if (!reqHeaders.has('Content-Type') && rest.body !== undefined && !isFormData) {
    reqHeaders.set('Content-Type', 'application/json');
  }
  if (!reqHeaders.has('X-Request-ID')) {
    reqHeaders.set('X-Request-ID', generateRequestId());
  }

  if (!skipAuth) {
    const token = tokenStorage.getAccessToken();
    if (token) {
      reqHeaders.set('Authorization', `Bearer ${token}`);
    }
  }

  const response = await fetch(url, {
    ...rest,
    headers: reqHeaders,
  });

  if (response.status === 401 && !skipAuth && retryOnUnauthorized) {
    const renewed = await refreshAccessToken();
    if (renewed) {
      reqHeaders.set('Authorization', `Bearer ${renewed}`);
      const retryResponse = await fetch(url, { ...rest, headers: reqHeaders });
      return parseJsonResponse<T>(retryResponse);
    }
  }

  return parseJsonResponse<T>(response);
}

export async function apiDownload(path: string): Promise<Blob> {
  const url = path.startsWith('http') ? path : `${API_BASE_URL}${path.startsWith('/') ? '' : '/'}${path}`;
  const headers = new Headers({ 'X-Request-ID': generateRequestId() });
  const token = tokenStorage.getAccessToken();
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  let response = await fetch(url, { headers });
  if (response.status === 401) {
    const renewed = await refreshAccessToken();
    if (renewed) {
      headers.set('Authorization', `Bearer ${renewed}`);
      response = await fetch(url, { headers });
    }
  }
  if (!response.ok) {
    await parseJsonResponse<never>(response);
  }
  return response.blob();
}

async function parseJsonResponse<T>(response: Response): Promise<APIResponse<T>> {
  let payload: unknown = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    payload = await response.json();
  }

  if (!response.ok) {
    const err = payload as Partial<APIErrorResponse> & {
      error_code?: string;
      message?: string;
      details?: APIErrorDetail[];
    } | null;
    const nestedError = err?.error;
    throw new ApiClientError(
      nestedError?.message || err?.message || `HTTP ${response.status}: Request failed`,
      response.status,
      nestedError?.code || err?.error_code || 'HTTP_ERROR',
      nestedError?.details || err?.details,
      err?.request_id
    );
  }

  return payload as APIResponse<T>;
}
