'use strict';
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const crypto = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { api } = require('./datos.cjs');

const web = path.resolve(__dirname, '../../web');
const read = file => fs.readFileSync(file, 'utf8');

function preflight() {
  assert.ok(process.getuid() > 0);
  assert.equal(process.getuid(), Number(process.env.RUNNER_UID));
  assert.equal(process.getgid(), Number(process.env.RUNNER_GID));
  assert.equal(process.geteuid(), process.getuid());
  assert.equal(process.getegid(), process.getgid());
  const status = read('/proc/self/status');
  assert.match(status, /^NoNewPrivs:\s+1$/m);
  for (const key of ['CapEff', 'CapPrm', 'CapInh', 'CapBnd', 'CapAmb']) {
    assert.match(status, new RegExp('^' + key + ':\\s+0+$', 'm'));
  }
  const interfaces = read('/proc/net/dev').trim().split('\n').slice(2).map(line => line.split(':')[0].trim());
  assert.deepEqual(interfaces, ['lo']);
  assert.deepEqual(Object.keys(os.networkInterfaces()), []);
  assert.equal(read('/proc/net/route').trim().split('\n').length, 1);
  assert.equal(process.version, 'v20.20.2');
  assert.equal(process.env.NODE_OPTIONS, undefined);
  assert.equal(process.env.HOME, process.env.TMPDIR);
  assert.deepEqual(fs.readdirSync(process.env.HOME), []);
  for (const dir of [web, path.dirname(web)]) {
    assert.ok(!fs.readdirSync(dir).some(file => file.startsWith('.env')));
  }
  for (const name of ['.next', 'out', 'next-env.d.ts']) {
    assert.ok(!fs.existsSync(path.join(web, name)), name);
  }
  const fonts = path.join(web, 'node_modules/next/dist/next-devtools/server/font');
  for (const [file, sha] of [
    ['geist-latin.woff2', '1b5ebfb3a01a97343ac96873e6d59a8cb285c66012b6a1ac509cb2765e995ba8'],
    ['geist-mono-latin.woff2', 'b7ac144b394cbd81052d6397ec0c33397977b1d7e9bc095e744e652a378c6fb3']
  ]) {
    assert.equal(crypto.createHash('sha256').update(fs.readFileSync(path.join(fonts, file))).digest('hex'), sha);
  }
  for (const [file, sha] of [
    ['Inter-Medium.otf', '6c222ed2c3660524dd0c14fb745e00fee65c5361ab28f60fba6730bf4e648763'],
    ['Inter-Regular.otf', 'd4f2b9e148059a15f014cb0f0b8fea8cd11bfa447dd483bedf1b0adc0e2ba799'],
    ['Inter-SemiBold.otf', '0a4d30778fa2dc239368d90fd854b88b27e7ede737450da72686a90eca66f02c']
  ]) {
    const bytes = fs.readFileSync(path.join(web, 'public/fonts', file));
    assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'), sha, file);
  }
  const pipe = spawnSync(process.execPath, ['-e', 'process.stdout.write(String(6*7))'], {encoding: 'utf8'});
  assert.equal(pipe.status, 0);
  assert.equal(pipe.stdout, '42');
}

function build() {
  const env = {
    ...process.env,
    PATH: path.dirname(process.execPath) + ':/usr/bin:/bin',
    NODE_ENV: 'production',
    NEXT_TELEMETRY_DISABLED: '1',
    NEXT_PUBLIC_SUPABASE_URL: api,
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: 'sb_publishable_test',
    NEXT_PUBLIC_H3_MOCK_URL: '',
    NODE_OPTIONS: '--require=' + path.join(__dirname, 'publico.cjs'),
    NEXT_FONT_GOOGLE_MOCKED_RESPONSES: path.join(__dirname, 'fuentes.cjs'),
    CIRCLE_NODE_TOTAL: '2',
    TOKIO_WORKER_THREADS: '1',
    RAYON_NUM_THREADS: '1',
    UV_THREADPOOL_SIZE: '1'
  };
  assert.ok(!Object.hasOwn(env, 'NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD'));
  const next = spawnSync(process.execPath, ['./node_modules/next/dist/bin/next', 'build', '--webpack'], {
    cwd: web, env, encoding: 'utf8', timeout: 140000
  });
  const log = next.stdout + '\n' + next.stderr + '\n' +
    `Next salida ${next.status} señal ${next.signal}\n`;
  console.log(log);
  if (next.error) throw next.error;
  assert.equal(next.status, 0);
  const verify = spawnSync('/usr/bin/python3', ['-I', '-B', '-S', path.join(__dirname, 'verificar.py')], {
    input: log, encoding: 'utf8', timeout: 30000
  });
  if (verify.error) throw verify.error;
  assert.equal(verify.status, 0, verify.stderr);
  const { resultado, archivos } = JSON.parse(verify.stdout);
  console.log(JSON.stringify(resultado));
  return archivos;
}

async function main() {
  preflight();
  const manifest = build();
  const profile = fs.mkdtempSync(path.join(process.env.TMPDIR, 'chrome-'));
  try {
    await require('./navegar.cjs').run(manifest, profile);
  } finally {
    fs.rmSync(profile, {recursive: true, force: true});
  }
}

module.exports = { build };
if (require.main === module) main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
