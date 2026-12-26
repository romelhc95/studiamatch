/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'export',
  trailingSlash: true,
  devIndicators: false,
  typescript: {
    ignoreBuildErrors: true,
  },
  images: {
    unoptimized: true,
  },
  experimental: {
    optimizeCss: false,
  },
  generateBuildId: async () => {
    const { randomUUID } = await import('node:crypto');
    const path = await import('node:path');
    const env = process.env;
    const target = env.STUDIAMATCH_BUILD_TARGET;
    const commit = env.STUDIAMATCH_BUILD_COMMIT;
    if (env.NODE_ENV !== 'production') return `local-${randomUUID()}`;

    if (env.NEXT_PUBLIC_CATALOGO_FREE && (target !== 'certificacion' ||
        env.NEXT_PUBLIC_CERTIFICACION !== 'true' || env.NEXT_PUBLIC_CATALOGO_ENSAYO ||
        env.NEXT_PUBLIC_SUPABASE_URL || env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || env.NODE_OPTIONS)) {
      throw new Error('Invalid Free snapshot configuration.');
    }
    if (target === 'certificacion-ensayo' || env.NEXT_PUBLIC_CATALOGO_ENSAYO) {
      if (target !== 'certificacion-ensayo' || env.NEXT_PUBLIC_CERTIFICACION !== 'true' ||
          !env.NEXT_PUBLIC_CATALOGO_ENSAYO || !/^[0-9a-f]{40}$/.test(commit) ||
          env.NEXT_PUBLIC_SUPABASE_URL || env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || env.NODE_OPTIONS ||
          env.NEXT_PUBLIC_H3_MOCK_URL || env.NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD || env.NEXT_FONT_GOOGLE_MOCKED_RESPONSES) {
        throw new Error('Invalid certification trial configuration.');
      }
      return `certificacion-ensayo-${commit}-${randomUUID()}`;
    }

    // The isolated catalog run uses a preload instead of the H3 mock switch.
    const catalogTest = env.CI === 'true' &&
      env.NEXT_PUBLIC_SUPABASE_URL === 'http://127.0.0.1:3210' &&
      env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY === 'sb_publishable_test' &&
      env.NEXT_FONT_GOOGLE_MOCKED_RESPONSES === path.join(__dirname, '../tests/catalogo/fuentes.cjs') &&
      !env.NEXT_PUBLIC_H3_MOCK_URL && !env.NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD;
    const mockUrl = env.NEXT_PUBLIC_H3_MOCK_URL;
    const mock = env.NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD === 'true' &&
      /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/.test(mockUrl) &&
      env.NEXT_PUBLIC_SUPABASE_URL === mockUrl &&
      env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY === 'local-publishable-key';

    if (catalogTest || mock) {
      if (target || commit) throw new Error('Test builds cannot use a release identity.');
      return 'h3-mock-build';
    }
    if (mockUrl || env.NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD || env.NEXT_FONT_GOOGLE_MOCKED_RESPONSES) {
      throw new Error('Invalid test configuration for build identity.');
    }
    if (target === 'local' && !commit) return `local-${randomUUID()}`;
    if (!['certificacion', 'produccion'].includes(target) || !/^[0-9a-f]{40}$/.test(commit)) {
      throw new Error('Expected STUDIAMATCH_BUILD_TARGET and full STUDIAMATCH_BUILD_COMMIT.');
    }
    const options = (env.NODE_OPTIONS || '').replace(/"/g, '');
    const preload = /(?:^|\s)(?:-r|--(?:require|import|(?:experimental-)?loader)(?:\s|=|$))/.test(options);
    const url = env.NEXT_PUBLIC_SUPABASE_URL?.trim();
    if (url && !URL.canParse(url)) throw new Error('Invalid catalog URL for release.');
    const host = url ? new URL(url).hostname.replace(/\.$/, '') : '';
    const loopback = /(^|\.)localhost$|^127\.|^\[::1\]$|^\[::ffff:7f[0-9a-f]{2}:/.test(host);
    const key = env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY?.trim();
    if (preload || loopback || key === 'sb_publishable_test' || key === 'local-publishable-key') {
      throw new Error('Test inputs cannot use a release identity.');
    }
    return `${target}-${commit}-${randomUUID()}`;
  },
};

module.exports = nextConfig;
