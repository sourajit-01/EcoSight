import type { NextConfig } from 'next';
import { isHostedDemo } from './lib/hosting';

const config: NextConfig = {
  output: process.env.ECOSIGHT_STANDALONE === '1' ? 'standalone' : undefined,
  distDir: process.env.ECOSIGHT_NEXT_DIST ?? '.next',
  poweredByHeader: false,
  devIndicators: false,
  agentRules: false,
  async rewrites() {
    if (isHostedDemo()) return [];
    return {beforeFiles:[{source: '/api/:path*', destination: `${process.env.INTERNAL_API_URL ?? 'http://127.0.0.1:8000'}/api/:path*`}]};
  },
};
export default config;
