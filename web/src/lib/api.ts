'use client';

import { useEffect, useState } from 'react';

/**
 * Client data layer.
 *
 * - Every response is kept in memory and in localStorage, so switching tabs or reloading
 *   renders the last good payload immediately (stale-while-revalidate) instead of a skeleton.
 * - Responses carry `x-apex-source` from the proxy (`backend` or `snapshot`), which the UI uses
 *   to label offline data honestly.
 * - Cold starts: gateway/network errors are retried with a visible "waking" announcement.
 */

export type ApiSource = 'backend' | 'snapshot' | 'cache';
export type Api<T> = { data?: T; error?: string; stale?: boolean; source?: ApiSource };

export const BACKEND_TIMEOUT_MS = 75_000;
const BACKEND_WAKE_NOTICE_MS = 4_000;
const BACKEND_MAX_ATTEMPTS = 4;
const STORE_PREFIX = 'apex:api:v1:';
const STORE_TTL_MS = 24 * 60 * 60 * 1000;
const STORE_MAX_CHARS = 300_000;

export type BackendState = 'waking' | 'ready' | 'snapshot';

export type BackendEvent = { state: BackendState; capturedAt?: string };

export function announceBackend(state: BackendState, meta: { capturedAt?: string } = {}) {
  if (typeof window === 'undefined') return;
  const detail: BackendEvent = { state, ...meta };
  window.dispatchEvent(new CustomEvent<BackendEvent>('apex:backend', { detail }));
}

const pause = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

type Entry = { data: unknown; at: number; source: ApiSource };

const memory = new Map<string, Entry>();
const inflight = new Map<string, Promise<{ data: unknown; source: ApiSource }>>();

function isBrowser() {
  return typeof window !== 'undefined';
}

export function readCached<T>(url: string): { data: T; source: ApiSource } | undefined {
  const hit = memory.get(url);
  if (hit && Date.now() - hit.at < STORE_TTL_MS) return { data: hit.data as T, source: hit.source };
  if (!isBrowser()) return undefined;
  try {
    const raw = window.localStorage.getItem(STORE_PREFIX + url);
    if (!raw) return undefined;
    const parsed = JSON.parse(raw) as Entry;
    if (!parsed || Date.now() - parsed.at > STORE_TTL_MS) {
      window.localStorage.removeItem(STORE_PREFIX + url);
      return undefined;
    }
    memory.set(url, parsed);
    return { data: parsed.data as T, source: parsed.source === 'snapshot' ? 'snapshot' : 'cache' };
  } catch {
    return undefined;
  }
}

export function writeCached(url: string, data: unknown, source: ApiSource) {
  const entry: Entry = { data, at: Date.now(), source };
  memory.set(url, entry);
  if (!isBrowser()) return;
  try {
    const serialized = JSON.stringify(entry);
    if (serialized.length > STORE_MAX_CHARS) return; // do not blow the 5 MB quota on huge traces
    window.localStorage.setItem(STORE_PREFIX + url, serialized);
  } catch {
    /* private mode or quota: memory cache still works */
  }
}

function friendlyMessage(error: unknown): string {
  if ((error as { fatal?: boolean }).fatal) {
    const message = error instanceof Error ? error.message : '';
    return message || 'This session is not in the offline snapshot yet. It loads once the backend wakes.';
  }
  if (error instanceof TypeError) return 'Network unavailable. Check the connection to the telemetry service and retry.';
  const status = (error as { status?: number }).status;
  if (status === 503) return 'The analysis backend is waking up. Data will load as soon as it answers.';
  return error instanceof Error ? error.message : 'Request failed';
}

type Result<T> = { data: T; source: ApiSource; capturedAt?: string };

async function requestOnce<T>(url: string, signal?: AbortSignal): Promise<Result<T>> {
  const response = await fetch(`/api${url}`, { signal, cache: 'no-store' });
  if (!response.ok) {
    const contentType = response.headers.get('content-type') || '';
    let detail = '';
    if (contentType.includes('application/json')) {
      try {
        const body = await response.json();
        const value = body.detail || body.message;
        detail = typeof value === 'string' ? value : '';
      } catch {
        /* ignore */
      }
    } else if (!contentType.includes('text/html')) {
      detail = (await response.text()).replace(/\s+/g, ' ').trim().slice(0, 240);
    }
    if (response.headers.get('x-apex-source') === 'unavailable') {
      // The backend is asleep AND this session is not in the offline snapshot: retrying will
      // not help until the backend wakes, so fail fast with an explicit message.
      throw Object.assign(new Error(detail || 'This session is not in the offline snapshot yet.'), {
        status: 503,
        fatal: true,
      });
    }
    if (response.status === 429) {
      throw new Error(`OpenF1 rate limit reached. Please wait before retrying.${detail ? ` ${detail}` : ''}`);
    }
    if (response.status >= 500) {
      throw Object.assign(
        new Error(`OpenF1 service is temporarily unavailable (${response.status}). Historical session data may be missing or slow to wake. Please retry shortly.${detail ? ` ${detail}` : ''}`),
        { status: response.status },
      );
    }
    throw new Error(detail || `Request failed (${response.status})`);
  }
  const source: ApiSource = response.headers.get('x-apex-source') === 'snapshot' ? 'snapshot' : 'backend';
  return { data: (await response.json()) as T, source, capturedAt: response.headers.get('x-apex-snapshot') || undefined };
}

export async function fetchJsonWithMeta<T>(url: string, signal?: AbortSignal): Promise<Result<T>> {
  for (let attempt = 1; ; attempt += 1) {
    const controller = new AbortController();
    let timedOut = false;
    const onAbort = () => controller.abort();
    signal?.addEventListener('abort', onAbort);
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, BACKEND_TIMEOUT_MS);
    const notice = setTimeout(() => announceBackend('waking'), BACKEND_WAKE_NOTICE_MS);
    try {
      const result = await requestOnce<T>(url, controller.signal);
      announceBackend(result.source === 'snapshot' ? 'snapshot' : 'ready', { capturedAt: result.capturedAt });
      writeCached(url, result.data, result.source);
      return result;
    } catch (error) {
      if (signal?.aborted) throw error;
      const status = (error as { status?: number }).status;
      const fatal = (error as { fatal?: boolean }).fatal === true;
      const retryable = timedOut || error instanceof TypeError || status === 502 || status === 503 || status === 504;
      if (fatal || !retryable || attempt >= BACKEND_MAX_ATTEMPTS) {
        announceBackend('ready');
        throw error;
      }
      announceBackend('waking');
      await pause(2000 * attempt);
    } finally {
      clearTimeout(timer);
      clearTimeout(notice);
      signal?.removeEventListener('abort', onAbort);
    }
  }
}

export function fetchJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  return fetchJsonWithMeta<T>(url, signal).then((result) => result.data);
}

/** Fire-and-forget warm-up; de-duplicated so a tab mount and a prefetch share one request. */
export function prefetch(urls: string[]) {
  for (const url of urls) {
    if (!url || memory.has(url) || inflight.has(url)) continue;
    const task = fetchJsonWithMeta(url)
      .catch(() => ({ data: undefined, source: 'backend' as ApiSource }))
      .finally(() => inflight.delete(url));
    inflight.set(url, task as Promise<{ data: unknown; source: ApiSource }>);
  }
}

export function useApi<T>(url: string, enabled = true): Api<T> {
  // The cache is deliberately read in the effect, not in the initial state: reading
  // localStorage during hydration would mismatch the server-rendered markup.
  const [state, setState] = useState<Api<T>>({});

  useEffect(() => {
    if (!enabled || !url) {
      setState({});
      return;
    }
    const controller = new AbortController();
    const cached = readCached<T>(url);
    // Render cached data instantly (no skeleton flash), then revalidate in the background.
    setState(cached ? { data: cached.data, stale: true, source: cached.source } : {});
    fetchJsonWithMeta<T>(url, controller.signal)
      .then((result) => setState({ data: result.data, source: result.source }))
      .catch((error: unknown) => {
        if ((error as { name?: string }).name === 'AbortError') return;
        const fallback = readCached<T>(url);
        if (fallback) {
          setState({ data: fallback.data, stale: true, source: fallback.source });
          return;
        }
        setState({ error: friendlyMessage(error) });
      });
    return () => controller.abort();
  }, [url, enabled]);

  return state;
}
