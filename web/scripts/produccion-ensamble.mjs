import { createHash } from 'node:crypto';
import { lstatSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { createProductionGuard } from './produccion-previa.mjs';
import { verifyExport, inventory, publicSnapshot } from './produccion-export.mjs';
import { readH2 } from '../src/lib/catalog-h2.cjs';

const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const fields = readFileSync(new URL('../src/lib/supabase.ts', import.meta.url), 'utf8')
  .match(/export const COURSE_PUBLIC_FIELDS = '([^']+)'/)[1];
const uuid = value => typeof value === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(value);

function check(value, reason) {
  if (!value) throw new Error('Entrega Pro rechazada: ' + reason);
}

// Independent references are supplied by the custodian, outside the build input.
// The public view does not expose is_mock_data or the institutional time zone.
function verifyEvidence(profile, input, pins, evidence) {
  check(profile.repository === 1510608913 && hash(profile.production.url) === pins.url &&
    profile.production.keySha256 === pins.key, 'destino Pro discordante');
  check(hash(JSON.stringify(evidence)) === pins.evidence && evidence.catalogSha256 === input.editorial.catalogSha256 &&
    evidence.revision === input.editorial.revision && evidence.complete === true, 'evidencia independiente');
  check(Array.isArray(evidence.approved) && evidence.approved.length > 0 &&
    evidence.approved.every(row => uuid(row.id) && row.is_mock_data === false && row.approved === true) &&
    new Set(evidence.approved.map(row => row.id)).size === evidence.approved.length, 'ficha de prueba o sin aprobación');
  check(Array.isArray(evidence.zones) && Array.isArray(evidence.retired) &&
    evidence.retired.every(row => uuid(row.id) && /^courses\/[a-z0-9-]+\/[a-z0-9-]+\/index\.html$/.test(row.route)),
    'retiro o zona sin acreditar');
}

async function readCatalog(input, evidence, send) {
  const [courses, institutions, categories] = await readH2(input.env.NEXT_PUBLIC_SUPABASE_URL,
    input.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY, fields, send);
  check(courses.length > 0 && courses.length === evidence.approved.length &&
    courses.every(course => evidence.approved.some(row => row.id === course.id)), 'catálogo vacío o no autorizado');
  check([courses,institutions,categories].every(rows => rows.every(row => uuid(row.id))), 'identidad inválida');
  const zones = new Map(evidence.zones.map(row => [row.id,row.zone]));
  check(zones.size === evidence.zones.length && zones.size === institutions.length &&
    institutions.every(row => zones.has(row.id)), 'zonas incompletas');
  return {
    complete:true, courses, categories, retired:evidence.retired,
    institutions:institutions.map(row => ({...row,zone:zones.get(row.id)})),
  };
}

// Only a fresh private directory is eligible. Neither the source nor any active export is touched.
export async function assemblePro({ parent, anchor, pins, profile, input, evidence, send, build, recheck, clock, confirmSchema }) {
  check([send, build, recheck, clock, confirmSchema].every(fn => typeof fn === 'function'), 'puerto ausente');
  check(lstatSync(parent).isDirectory(), 'directorio inválido');
  const guard = createProductionGuard(anchor);
  guard.validateProduction(profile, input, clock());
  const trusted = structuredClone({ profile, pins, input, evidence });
  async function validateCut(current) {
    guard.validateProduction(trusted.profile, current.input, clock());
    verifyEvidence(trusted.profile, current.input, trusted.pins, current.evidence);
    const catalog = await readCatalog(current.input, current.evidence, send);
    const release = guard.validateFinal(trusted.profile, current.input, catalog, clock());
    return { catalog, release };
  }
  const first = await validateCut(trusted);
  const stage = mkdtempSync(join(parent,'pro-verificando-'));
  try {
    const snapshot = publicSnapshot(first.catalog);
    const env = Object.freeze({
      NODE_ENV:'production', STUDIAMATCH_BUILD_TARGET:'produccion',
      STUDIAMATCH_BUILD_COMMIT:first.release.sha, NEXT_PUBLIC_CATALOGO_PRO:snapshot,
      STUDIAMATCH_SNAPSHOT_SHA256:hash(snapshot),
    });
    const buildId = await build({ folder:stage, env });
    const current = await recheck();
    guard.validateProduction(trusted.profile, current.input, clock());
    const fresh = structuredClone(current);
    const { catalog, release } = await validateCut(fresh);
    check(first.release.catalogSha256 === release.catalogSha256, 'cambio de catálogo');
    const result = verifyExport(join(stage,'out'),catalog,release,buildId,trusted.profile);
    const manifest = {
      format:1, scope:'entrega-aislada', ...release, buildId, evidenceSha256:trusted.pins.evidence,
      exportSha256:result.sha256, files:result.manifest,
    };
    const bytes = JSON.stringify(manifest) + '\n';
    writeFileSync(join(stage,'manifiesto.json'),bytes,{flag:'wx',mode:0o600});
    const pin = hash(bytes);
    verifyDelivery(stage,pin);
    guard.validateFinal(trusted.profile,fresh.input,catalog,clock());
    const folder = stage.replace(/pro-verificando-([^/]+)$/,'pro-verificado-$1');
    confirmSchema();
    renameSync(stage,folder);
    return Object.freeze({ folder, pin, buildId, files:result.files, exportSha256:result.sha256 });
  } catch (error) {
    rmSync(stage,{recursive:true,force:true});
    throw error;
  }
}

export function verifyDelivery(folder, pin) {
  check(lstatSync(folder).isDirectory() && readdirSync(folder).sort().join(',') === 'manifiesto.json,out',
    'entrega incompleta');
  const path = join(folder,'manifiesto.json');
  check(lstatSync(path).isFile(),'manifiesto inválido');
  const raw = readFileSync(path);
  check(hash(raw) === pin, 'huella del manifiesto');
  const manifest = JSON.parse(raw);
  const actual = inventory(join(folder,'out'));
  check(manifest.format === 1 && manifest.scope === 'entrega-aislada' &&
    actual.sha256 === manifest.exportSha256 && JSON.stringify(actual.manifest) === JSON.stringify(manifest.files),
    'huella del export');
  return manifest;
}

// A previous manifest proves its own bytes. Current evidence must separately
// authorize the same public selection before that delivery may be restored.
export function verifyReturn({ folder, pin, profile, input, evidence, catalog, pins, anchor, clock }) {
  const guard = createProductionGuard(anchor);
  const current = guard.validateFinal(profile,input,catalog,clock());
  verifyEvidence(profile,input,pins,evidence);
  const previous = verifyDelivery(folder,pin);
  check(previous.repository === current.repository && previous.branch === 'main' &&
    previous.catalogSha256 === current.catalogSha256 && previous.evidenceSha256 === pins.evidence,
    'retorno sin autorización vigente');
  for (const retired of catalog.retired) {
    const prefix = retired.route.slice(0, -'index.html'.length);
    check(!previous.files.some(([name]) => name.startsWith(prefix)), 'retirada en el retorno');
  }
  const checked = verifyExport(join(folder,'out'),catalog,previous,previous.buildId,profile);
  check(checked.sha256 === previous.exportSha256, 'retorno discordante');
  guard.validateFinal(profile,input,catalog,clock());
  return Object.freeze({pin,exportSha256:checked.sha256,files:checked.files});
}
