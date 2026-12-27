import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { NextRequest, NextResponse } from 'next/server';

/**
 * Same-origin API gateway.
 *
 * 1. If the backend answers /health quickly, the request is proxied to it unchanged.
 * 2. If the backend is asleep (free Render instance), the matching response captured in
 *    web/public/snapshots/default.json is served instead, marked with
 *    `x-apex-source: snapshot` so the UI can say so.
 * 3. If neither is possible the request gets an honest 503 instead of invented numbers.
 *
 * The snapshot is only used for the session it was captured from, so switching session
 * never shows another session's numbers.
 */

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const BACKEND = (process.env.API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');
const SNAPSHOT_FILE = process.env.APEX_SNAPSHOT_FILE || join(process.cwd(), 'public', 'snapshots', 'default.json');

const HEALTH_TTL_MS = 3_000;
const HEALTH_TIMEOUT_MS = 1_500;
const PROXY_TIMEOUT_MS = 85_000;
const SNAPSHOT_TTL_MS = 30_000;

type Session = { year?: number; event?: string; session?: string; driver1?: string; driver2?: string };
type Snapshot = {
  generated_at?: string;
  session: Session;
  endpoints: Record<string, unknown>;
  note?: string;
};

let healthCache: { ok: boolean; at: number } = { ok: false, at: 0 };
let snapshotCache: { snap: Snapshot | null; at: number } = { snap: null, at: 0 };

async function backendReady(): Promise<boolean> {
  const now = Date.now();
  if (now - healthCache.at < HEALTH_TTL_MS) return healthCache.ok;
  try {
    const response = await fetch(`${BACKEND}/health`, {
      cache: 'no-store',
      signal: AbortSignal.timeout(HEALTH_TIMEOUT_MS),
    });
    let ready = response.ok;
    if (ready) {
      // api.gateway answers /health immediately and reports the import separately.
      try {
        const body = (await response.json()) as { app_ready?: boolean };
        if (body && body.app_ready === false) ready = false;
      } catch {
        /* non-JSON health body: trust the status code */
      }
    }
    healthCache = { ok: ready, at: now };
    return ready;
  } catch {
    healthCache = { ok: false, at: now };
    return false;
  }
}

async function loadSnapshot(): Promise<Snapshot | null> {
  const now = Date.now();
  if (now - snapshotCache.at < SNAPSHOT_TTL_MS) return snapshotCache.snap;
  try {
    const raw = await readFile(SNAPSHOT_FILE, 'utf8');
    const parsed = JSON.parse(raw) as Snapshot;
    snapshotCache = { snap: parsed, at: now };
    return parsed;
  } catch {
    snapshotCache = { snap: null, at: now };
    return null;
  }
}

/** Sorted, decoded `path?k=v` key. Mirrors snapshot_key() in scripts/build_snapshot.py. */
function normalizeKey(pathname: string, params: URLSearchParams): string {
  const pairs = [...params.entries()].filter(([, value]) => value !== '').sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
  return pathname + (pairs.length ? '?' + pairs.map(([key, value]) => `${key}=${value}`).join('&') : '');
}

function sameSession(snapshot: Snapshot, params: URLSearchParams): boolean {
  const session = snapshot.session || {};
  const year = params.get('year');
  if (year && Number(year) !== Number(session.year)) return false;
  const event = params.get('event');
  if (event && String(session.event || '').toLowerCase() !== event.toLowerCase()) return false;
  const name = params.get('session');
  if (name && String(session.session || '').toLowerCase() !== name.toLowerCase()) return false;
  return true;
}

async function fromSnapshot(pathname: string, params: URLSearchParams, reason: string) {
  const snapshot = await loadSnapshot();
  if (!snapshot || !snapshot.endpoints) return null;
  if (!sameSession(snapshot, params)) return null;
  let body = snapshot.endpoints[normalizeKey(pathname, params)];
  if (body === undefined) {
    // Tolerate differences that do not change the session (points=, retry=, driver order).
    const matching = Object.keys(snapshot.endpoints).filter((key) => key.split('?')[0] === pathname);
    if (matching.length === 1) body = snapshot.endpoints[matching[0]];
  }
  if (body === undefined) return null;
  return NextResponse.json(body, {
    status: 200,
    headers: {
      'cache-control': 'no-store',
      'x-apex-source': 'snapshot',
      'x-apex-snapshot': snapshot.generated_at || '',
      'x-apex-reason': reason,
    },
  });
}

function unavailable(reason: string) {
  return NextResponse.json(
    {
      detail:
        'The analysis backend is asleep and this session is not in the offline snapshot. It wakes on demand; retry in about 30 seconds.',
      warming: true,
      reason,
    },
    { status: 503, headers: { 'cache-control': 'no-store', 'x-apex-source': 'unavailable' } },
  );
}

async function proxy(pathname: string, search: string, request: NextRequest) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), PROXY_TIMEOUT_MS);
  try {
    const headers = new Headers();
    for (const key of ['accept', 'authorization', 'cookie', 'content-type']) {
      const value = request.headers.get(key);
      if (value) headers.set(key, value);
    }
    const response = await fetch(`${BACKEND}${pathname}${search}`, {
      headers,
      cache: 'no-store',
      signal: controller.signal,
      redirect: 'manual',
    });
    const payload = await response.arrayBuffer();
    const outHeaders = new Headers();
    outHeaders.set('content-type', response.headers.get('content-type') || 'application/json');
    outHeaders.set('cache-control', response.headers.get('cache-control') || 'no-store');
    outHeaders.set('x-apex-source', 'backend');
    const disposition = response.headers.get('content-disposition');
    if (disposition) outHeaders.set('content-disposition', disposition);
    return new NextResponse(payload, { status: response.status, headers: outHeaders });
  } finally {
    clearTimeout(timer);
  }
}

export async function GET(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const pathname = '/' + (path || []).join('/');
  const params = request.nextUrl.searchParams;

  if (await backendReady()) {
    try {
      return await proxy(pathname, request.nextUrl.search, request);
    } catch {
      const fallback = await fromSnapshot(pathname, params, 'proxy-error');
      if (fallback) return fallback;
      return unavailable('proxy-error');
    }
  }

  const fallback = await fromSnapshot(pathname, params, 'backend-asleep');
  if (fallback) return fallback;
  return unavailable('backend-asleep');
}
