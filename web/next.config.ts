import type { NextConfig } from 'next';

const isPages = process.env.GITHUB_PAGES === 'true';
const api = process.env.API_URL || 'http://127.0.0.1:8000';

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
