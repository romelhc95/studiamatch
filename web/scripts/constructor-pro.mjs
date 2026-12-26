import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { cpSync, mkdtempSync, readFileSync, renameSync, rmSync, symlinkSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { checkDeployment } from './migraciones.mjs';
import { assemblePro } from './produccion-ensamble.mjs';

const web = fileURLToPath(new URL('../', import.meta.url));
const urlPin = 'de15fabd5061bc999401c2e91bd7c5a52573c0220732fbe6c45647a817dfda55';
const keyPin = '996ae5c19e4e2071e6041e80bce773b1a5c572320d1cb0ce88f96ba0c0607a93';
const digest = value => createHash('sha256').update(value,'utf8').digest('hex');
const git = (...args) => execFileSync('git', args, { cwd:web, encoding:'utf8', stdio:['ignore','pipe','ignore'] }).trim();

function verifyCheckout(profile) {
  if (git('symbolic-ref','--short','HEAD') !== 'main' || git('rev-parse','HEAD') !== profile.sha ||
      git('rev-parse','HEAD^{tree}') !== profile.tree || git('status','--porcelain')) {
    throw new Error('Checkout de main discordante');
  }
}

function compile({ folder, env }) {
  const workspace = mkdtempSync(join(folder,'build-'));
  try {
    for (const name of ['src','public','package.json','next.config.js','tsconfig.json','postcss.config.mjs']) {
      cpSync(join(web,name),join(workspace,name),{recursive:true});
    }
    symlinkSync(join(web,'node_modules'),join(workspace,'node_modules'),'dir');
    execFileSync(process.execPath, [join(web,'node_modules/next/dist/bin/next'),'build','--webpack'], {
      cwd:workspace, stdio:'inherit', env:{ ...env, PATH:'/usr/bin:/bin', HOME:workspace,
        NEXT_TELEMETRY_DISABLED:'1', CIRCLE_NODE_TOTAL:'2', TOKIO_WORKER_THREADS:'1',
        RAYON_NUM_THREADS:'1', UV_THREADPOOL_SIZE:'1' },
    });
    const id = readFileSync(join(workspace,'.next/BUILD_ID'),'utf8');
    renameSync(join(workspace,'out'),join(folder,'out'));
    return id;
  } finally {
    rmSync(workspace,{recursive:true,force:true});
  }
}

// Server entry for a controlled promotion. The custodian supplies the independent
// authorization and its recheck. No transport, builder or snapshot comes from the caller.
export async function buildPro(options) {
  const { parent, anchor, profile, input, evidence, evidencePin, recheck } = options;
  if (Object.keys(options).some(key => !['parent','anchor','profile','input','evidence','evidencePin','recheck'].includes(key)) ||
      typeof recheck !== 'function' || Object.keys(process.env).some(key =>
        /^(NEXT_PUBLIC_|CERT_FREE_|CF_PAGES|STUDIAMATCH_BUILD_|STUDIAMATCH_SNAPSHOT_)/.test(key)) ||
      process.env.NODE_OPTIONS || process.env.NEXT_FONT_GOOGLE_MOCKED_RESPONSES ||
      process.execArgv.some(flag => /^(?:-r|--(?:require|import|loader)(?:=|$))/.test(flag))) {
    throw new Error('Entrada de producción incompatible');
  }
  if (digest(profile.production.url) !== urlPin || profile.production.keySha256 !== keyPin ||
      input.env.NEXT_PUBLIC_SUPABASE_URL !== profile.production.url ||
      digest(input.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY) !== keyPin) {
    throw new Error('Origen Pro discordante');
  }
  verifyCheckout(profile);
  const schema = checkDeployment('main',profile.sha,profile.tree,process.env);
  function confirmSchema() {
    verifyCheckout(profile);
    if (JSON.stringify(checkDeployment('main',profile.sha,profile.tree,process.env)) !== JSON.stringify(schema)) {
      throw new Error('Historial Pro modificado');
    }
  }
  return assemblePro({
    parent, anchor, profile, input, evidence, pins:{url:urlPin,key:keyPin,evidence:evidencePin},
    clock:Date.now, send:fetch, build:compile, confirmSchema,
    async recheck() {
      const current = await recheck();
      confirmSchema();
      return current;
    },
  });
}
