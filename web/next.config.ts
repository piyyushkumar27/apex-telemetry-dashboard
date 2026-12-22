import type { NextConfig } from 'next';

// Vercel runs the rewrite on the server, so API_URL must be the public Render
// API origin (no /api suffix). Local development falls back to port 8000.
const isPages = process.env.GITHUB_PAGES === 'true';
const configuredApi = process.env.API_URL?.trim();
const defaultApi = process.env.VERCEL
  ? 'https://apex-telemetry-api.onrender.com'
  : 'http://127.0.0.1:8000';
const api = (configuredApi || defaultApi).replace(/\/+$/, '');

if (!isPages && !/^https?:\/\//i.test(api)) {
  throw new Error('API_URL must be an absolute http(s) origin, e.g. https://apex-telemetry-api.onrender.com');
}

const nextConfig: NextConfig = {
  allowedDevOrigins: ['*.e2b.app'],
  ...(isPages
    ? {
        output: 'export',
        basePath: '/apex-telemetry-dashboard',
        images: { unoptimized: true },
      }
    : {
        async rewrites() {
          return [
            { source: '/api/:path*', destination: `${api}/:path*` },
            { source: '/live/:path*', destination: `${api}/live/:path*` },
          ];
        },
      }),
};

export default nextConfig;
