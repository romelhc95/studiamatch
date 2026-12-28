// Only a local Next server can mount the same-origin, edition-aware reader.
// Choose once per build. Neither the request nor a public URL selects a source.
const live = process.env.STUDIAMATCH_BUILD_TARGET==='certificacion' && process.env.SM_EDITION_SHELL==='1';
const editions = process.env.STUDIAMATCH_BUILD_TARGET === 'local-ediciones';
if (editions && ['CF_PAGES', 'STUDIAMATCH_BUILD_COMMIT', 'STUDIAMATCH_SNAPSHOT_SHA256',
  'NEXT_PUBLIC_CERTIFICACION', 'NEXT_PUBLIC_CATALOGO_PRO', 'NEXT_PUBLIC_CATALOGO_FREE',
  'NEXT_PUBLIC_CATALOGO_ENSAYO', 'NEXT_PUBLIC_SUPABASE_URL', 'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY',
  'NEXT_PUBLIC_H3_MOCK_URL', 'NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD', 'NODE_OPTIONS'].some(k => process.env[k])) {
  throw new Error('Invalid local edition profile.');
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  ...(editions ? {} : { output: 'export' }),
  env: { SM_CERT_LIVE: live ? '1' : '0', SM_CATALOG_EDITIONS: (editions||live) ? '1' : '0' },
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
    const { randomUUID, createHash } = await import('node:crypto');
    const path = await import('node:path');
    const env = process.env;
    const target = env.STUDIAMATCH_BUILD_TARGET;
    const commit = env.STUDIAMATCH_BUILD_COMMIT;
    if (editions) {
      if (target !== 'local-ediciones' || (env.NEXT_FONT_GOOGLE_MOCKED_RESPONSES &&
          env.NEXT_FONT_GOOGLE_MOCKED_RESPONSES !== path.join(__dirname, '../tests/catalogo/fuentes.cjs'))) {
        throw new Error('Invalid local edition build.');
      }
      return 'local-ediciones-' + randomUUID();
    }
    const release = target === 'produccion' || target === 'certificacion';
    if (env.NEXT_PUBLIC_CATALOGO_ENSAYO || target === 'certificacion-ensayo' ||
        (!release && (env.CF_PAGES || env.NEXT_PUBLIC_CATALOGO_PRO || env.NEXT_PUBLIC_CATALOGO_FREE))) {
      throw new Error('Invalid deployment mode.');
    }
    if (release) {
      const prod = target === 'produccion';
      const raw = prod ? env.NEXT_PUBLIC_CATALOGO_PRO : env.NEXT_PUBLIC_CATALOGO_FREE;
      if (env.NODE_ENV !== 'production' || !raw || !/^[0-9a-f]{40}$/.test(commit) ||
          env.NEXT_PUBLIC_CERTIFICACION !== (prod ? undefined : 'true') ||
          (prod ? env.NEXT_PUBLIC_CATALOGO_FREE : env.NEXT_PUBLIC_CATALOGO_PRO) ||
          env.NEXT_PUBLIC_SUPABASE_URL || env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || env.NODE_OPTIONS ||
          env.NEXT_PUBLIC_H3_MOCK_URL || env.NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD || env.NEXT_FONT_GOOGLE_MOCKED_RESPONSES ||
          env.CF_PAGES || createHash('sha256').update(raw).digest('hex') !== env.STUDIAMATCH_SNAPSHOT_SHA256) {
        throw new Error('Invalid release snapshot configuration.');
      }
      const data = JSON.parse(raw);
      if ((live && Object.values(data).some(x=>x.length)) || !data || Object.keys(data).length !== 3 || !Array.isArray(data.courses) ||
          !Array.isArray(data.institutions) || !Array.isArray(data.categories) ||
          (prod && !data.courses.length)) throw new Error('Invalid release snapshot.');
      return `${target}-${commit}-${randomUUID()}`;
    }
    if (env.NODE_ENV !== 'production') return `local-${randomUUID()}`;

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
    throw new Error('Expected an isolated build target.');
  },
};

module.exports = nextConfig;
