'use client';
/* Shared fetch layer for the workspace: cold-start retry + wake announcements.
 * Mirrors the behaviour the previous shell used (75 s timeout, 4 attempts). */
import { useEffect, useState } from 'react';

export type ApiResult<T> = { data?: T; error?: string };

const BACKEND_TIMEOUT_MS = 75000;
const BACKEND_WAKE_NOTICE_MS = 4000;
const BACKEND_MAX_ATTEMPTS = 4;

const announceBackend = (state: 'waking' | 'ready') => {
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent('apex:backend', { detail: state }));
};
const pause = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

async function once<T>(url: string, signal?: AbortSignal): Promise<T> {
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
        detail = '';
      }
    } else if (!contentType.includes('text/html')) {
      detail = (await response.text()).replace(/\s+/g, ' ').trim().slice(0, 240);
    }
    if (response.status === 429) throw new Error(`OpenF1 rate limit reached. Wait briefly before retrying.${detail ? ` ${detail}` : ''}`);
    if (response.status >= 500) {
      throw Object.assign(new Error(`Telemetry service unavailable (${response.status}).${detail ? ` ${detail}` : ''}`), { status: response.status });
    }
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export async function fetchJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  for (let attempt = 1; ; attempt++) {
    const controller = new AbortController();
    let timedOut = false;
    const onAbort = () => controller.abort();
    signal?.addEventListener('abort', onAbort);
    const timer = setTimeout(() => { timedOut = true; controller.abort(); }, BACKEND_TIMEOUT_MS);
    const wake = setTimeout(() => announceBackend('waking'), BACKEND_WAKE_NOTICE_MS);
    try {
      const data = await once<T>(url, controller.signal);
      announceBackend('ready');
      return data;
    } catch (error) {
      if (signal?.aborted) throw error;
      const status = (error as { status?: number }).status;
      const retryable = timedOut || error instanceof TypeError || status === 502 || status === 503 || status === 504;
      if (!retryable || attempt >= BACKEND_MAX_ATTEMPTS) {
        announceBackend('ready');
        throw error;
      }
      announceBackend('waking');
      await pause(2000 * attempt);
    } finally {
      clearTimeout(timer);
      clearTimeout(wake);
      signal?.removeEventListener('abort', onAbort);
    }
  }
}

export function useApi<T>(url: string, enabled = true): ApiResult<T> {
  const [state, setState] = useState<ApiResult<T>>({});
  useEffect(() => {
    if (!enabled || !url) return;
    const controller = new AbortController();
    setState({});
    fetchJson<T>(url, controller.signal)
      .then((data) => setState({ data }))
      .catch((error: unknown) => {
        const name = (error as { name?: string }).name;
        if (name === 'AbortError') return;
        setState({ error: error instanceof TypeError ? 'Network unavailable. Check the connection and retry.' : (error as Error).message });
      });
    return () => controller.abort();
  }, [url, enabled]);
  return state;
}
