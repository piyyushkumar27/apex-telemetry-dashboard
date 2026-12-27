import type { NextConfig } from 'next';

const isPages = process.env.GITHUB_PAGES === 'true';
// Server-side only (not NEXT_PUBLIC_*): the browser talks to /api and /live on this origin,
// and Next.js proxies to the backend. Trailing slashes are stripped so the rewrite stays valid.
const api = (process.env.API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');

if (process.env.VERCEL && !isPages && !process.env.API_URL) {
  console.warn('[apex] API_URL is not set: /api requests will go to http://127.0.0.1:8000 and fail. Set API_URL to the Render service URL in Vercel.');
}

const nextConfig: NextConfig = {
  allowedDevOrigins: ['*.e2b.app'],
  // The /api route handler reads the offline snapshot from disk, so make sure the file is
  // traced into the server bundle (Vercel functions do not always include public/).
  outputFileTracingIncludes: { '/api/[...path]': ['./public/snapshots/**'] },
  ...(isPages
    ? {
        output: 'export',
        basePath: '/apex-telemetry-dashboard',
        images: { unoptimized: true },
      }
    : {
        async rewrites() {
          return [
            // /api is handled by web/src/app/api/[...path]/route.ts (health gate + offline
            // snapshot fallback), so it is deliberately not rewritten here.
            { source: '/live/:path*', destination: `${api}/live/:path*` },
          ];
        },
      }),
};

export default nextConfig;
