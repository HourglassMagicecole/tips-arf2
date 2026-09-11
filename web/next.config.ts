import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  output: 'standalone', // Dockerfile.web 이 .next/standalone 만 복사한다
  typescript: {
    ignoreBuildErrors: true,
  },
  experimental: {
    proxyTimeout: 120_000, // 벤치마크 등 장시간 API 호출 대응 (120초)
  },
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: `${process.env.API_BASE_URL || process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000'}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
