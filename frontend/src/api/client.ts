import type {
  ProductDetailResponse,
  ProductsQuery,
  ProductsResponse,
  SyncRequest,
  SyncResponse,
} from './types';
import { ApiError, isAbortError } from './errors';
import {
  mockFetchProductDetail,
  mockFetchProducts,
  mockSyncIntegrations,
} from '../mock/mockApi';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '');
export const USE_MOCKS = import.meta.env.VITE_USE_MOCKS === 'true';

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue;
    search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : '';
}

interface FastApiValidationIssue {
  loc?: Array<string | number>;
  msg?: string;
  type?: string;
}

function extractDetail(body: unknown): string | null {
  if (typeof body === 'string' && body.trim()) {
    // Avoid dumping HTML error pages into the UI.
    const trimmed = body.trim();
    return trimmed.startsWith('<') ? null : trimmed;
  }
  if (!body || typeof body !== 'object') return null;

  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((issue) => {
        if (!issue || typeof issue !== 'object') return String(issue);
        const { loc, msg } = issue as FastApiValidationIssue;
        const field = Array.isArray(loc) ? loc.filter((p) => p !== 'body' && p !== 'query').join('.') : '';
        const message = msg || 'некорректное значение';
        return field ? `${field}: ${message}` : message;
      })
      .filter(Boolean);
    if (parts.length) return `Проверьте параметры запроса: ${parts.join('; ')}`;
  }
  return null;
}

function fallbackMessage(status: number): string {
  switch (status) {
    case 400:
      return 'Некорректный запрос (400)';
    case 403:
      return 'Доступ запрещён (403)';
    case 404:
      return 'Данные не найдены (404)';
    case 422:
      return 'Некорректные параметры запроса (422)';
    case 500:
      return 'Внутренняя ошибка сервера (500)';
    case 502:
    case 503:
    case 504:
      return `Сервис временно недоступен (${status})`;
    default:
      return `Ошибка API (${status})`;
  }
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
  let body: unknown = null;
  const contentType = response.headers.get('content-type') || '';
  try {
    if (contentType.includes('json')) {
      body = await response.json();
    } else {
      const text = await response.text();
      body = text && !text.trim().startsWith('<') ? text : null;
    }
  } catch {
    body = null;
  }
  const detail = extractDetail(body);
  const message = detail ? `${fallbackMessage(response.status)}: ${detail}` : fallbackMessage(response.status);
  return new ApiError(message, response.status, body);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const url = `${API_BASE_URL}${path}`;

  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init.body ? { 'Content-Type': 'application/json' } : {}),
        ...init.headers,
      },
    });
  } catch (error) {
    if (isAbortError(error)) throw error;
    throw new ApiError(
      'Не удалось подключиться к API. Проверьте, что backend запущен и доступен.',
      null,
      error,
    );
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) return undefined as T;

  try {
    return (await response.json()) as T;
  } catch (error) {
    if (isAbortError(error)) throw error;
    throw new ApiError('Сервер вернул некорректный ответ (ожидался JSON).', response.status, error);
  }
}

export async function fetchProducts(
  query: ProductsQuery,
  signal?: AbortSignal,
): Promise<ProductsResponse> {
  if (USE_MOCKS) return mockFetchProducts(query, signal);

  const qs = buildQuery({
    date_from: query.date_from,
    date_to: query.date_to,
    account_id: query.account_id,
    marketplace: query.marketplace,
    sort: query.sort,
    order: query.order,
    limit: query.limit,
    offset: query.offset,
  });
  return request<ProductsResponse>(`/analytics/products${qs}`, { signal });
}

export async function fetchProductDetail(
  productId: string,
  params: { date_from?: string; date_to?: string },
  signal?: AbortSignal,
): Promise<ProductDetailResponse> {
  if (USE_MOCKS) return mockFetchProductDetail(productId, params, signal);

  const qs = buildQuery({ date_from: params.date_from, date_to: params.date_to });
  return request<ProductDetailResponse>(
    `/analytics/products/${encodeURIComponent(productId)}${qs}`,
    { signal },
  );
}

export async function syncIntegrations(
  payload: SyncRequest = {},
  signal?: AbortSignal,
): Promise<SyncResponse> {
  if (USE_MOCKS) return mockSyncIntegrations(payload, signal);

  return request<SyncResponse>('/integrations/sync', {
    method: 'POST',
    body: JSON.stringify(payload),
    signal,
  });
}
