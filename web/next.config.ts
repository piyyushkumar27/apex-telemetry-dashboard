import type { NextConfig } from 'next';
const api = process.env.API_URL || 'http://127.0.0.1:8000';
const nextConfig: NextConfig = {
  allowedDevOrigins: ['*.e2b.app'],
  async rewrites() {
    return [
      { source: '/api/:path*', destination: `${api}/:path*` },
      { source: '/live/:path*', destination: `${api}/live/:path*` },
    ];
  },
};
export default nextConfig;
