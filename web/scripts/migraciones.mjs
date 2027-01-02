import { bundlePath, profileVersion, flowVersion, pilotVersion, transportVersion, seedVersion, typesVersion, qualityVersion, weeklyVersion,ordersVersion, nightVersion,visibilityVersion,inspectionVersion,sourcesVersion,catalogVersion,monitorVersion,enrichmentVersion, certificationVersion, inspectBundle, nativeRoot } from '../../db/free-nueva.mjs';
import { change, targetPlan, deltaFor } from '../../db/ejecutor.mjs';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { lstatSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const root = fileURLToPath(new URL('../../',import.meta.url));
const manifest = 'db/migraciones.json';
const predecessor = 'db/h2/editorial.sql';
const baseline = '2737a9b4111060e6bb67d33cb682f5d3a20fcf1df3eb7f7b0eaf91228dbda4d6';
const sha = /^[0-9a-f]{40}$/;
const targets = {
  develop: ['FREE', digest('https://aqrldlmlszjtgpqiegaa.supabase.co')],
  main: ['PRO', 'de15fabd5061bc999401c2e91bd7c5a52573c0220732fbe6c45647a817dfda55'],
};
function check(ok, reason) {
  if (!ok) throw new Error('Migraciones: ' + reason);
}

function git(...args) {
  return execFileSync('git', args, {
    cwd:root, env:{...process.env, GIT_NO_LAZY_FETCH:'1'}, encoding:'utf8', stdio:['ignore','pipe','ignore'], maxBuffer:8*1024*1024,
  });
}

export function plan(list, read, initial = false) {
  const files = new Set(list.filter(path => path.startsWith('db/') || path.startsWith('supabase/') ||
    (/\.sql$/i.test(path) && !path.startsWith('tests/pg17/'))));
  files.delete('db/ejecutor.mjs');
  if(files.delete('db/pro.mjs')) check(digest(read('db/pro.mjs'))==='5cd9f23c893926f9a859c5484e48b625cc8b9b2fd2fd891acac13d032933eea1', 'base Pro distinta');
  if (files.has('db/free-nueva.mjs') || list.some(bundlePath)) {
    check(files.delete('db/free-nueva.mjs'), 'falta verificador Free nueva');
    read('db/free-nueva.mjs'); // mismo cotejo de blob y archivo local que el SQL
    inspectBundle(list, read, initial);
    for (const path of files) if (bundlePath(path)) files.delete(path);
  }
  check(files.delete(predecessor) && digest(read(predecessor)) === baseline, 'H2 histórico modificado');
  const raw = files.delete(manifest) ? read(manifest) : null;
  check(raw !== null || initial, 'falta historial');
  const data = raw === null ? {format:1,migrations:[]} : JSON.parse(raw);
  check(data.format === 1 && Array.isArray(data.migrations) && data.migrations.length <= 100 &&
    Object.keys(data).length === 2, 'manifiesto inválido');
  let previous = '';
  const tables = new Set();
  for (const item of data.migrations) {
    const {version, up, down} = item;
    check(Object.keys(item).length === 3 && typeof version === 'string' &&
      /^\d{14}_[a-z][a-z0-9_]{0,47}$/.test(version) && version.slice(0,14) > previous,
      'versión duplicada o fuera de orden');
    previous = version.slice(0,14);
    const bodies = [];
    for (const [file, pin] of [[version+'.sql',up],[version+'.down.sql',down]]) {
      const path = 'db/migrations/' + file;
      check(files.delete(path), 'falta SQL versionado');
      const body = read(path);
      bodies.push(body);
      check(!/\b(?:begin|commit|rollback|savepoint|end|abort|prepare|execute|revoke|grant)\b/i.test(body), 'control transaccional o privilegios fuera de alcance');
      check(body.trim() && !body.includes('\\') && digest(body) === pin, 'SQL o huella inválidos');
    }
    const {table} = change(item,...bodies);
    check(!tables.has(table),'objeto duplicado');
    tables.add(table);
  }
  check(files.size === 0, 'SQL sin historial');
  return data.migrations;
}

export function verifyHistory(branch, commit, tree, old, entries, env, now = Date.now(), review = false) {
  check(Object.hasOwn(targets, branch) && sha.test(commit) && sha.test(tree), 'destino o revisión inválidos');
  check(JSON.stringify(entries.slice(0,old.length)) === JSON.stringify(old), 'historial reescrito');
  if (!entries.length) return {mode:'h2-sin-migraciones', schema:baseline};
  const schema = deltaFor(baseline,entries);
  const [name, origin] = targets[branch];
  const raw = env['MIGRACIONES_'+name];
  check(raw && digest(raw) === env['MIGRACIONES_'+name+'_SHA256'], 'sin evidencia independiente');
  const receipt = JSON.parse(raw);
  const pending = review && old.length < entries.length;
  const target = targetPlan(branch,entries);
  const revision = review && !pending
    ? sha.test(receipt.commit) && sha.test(receipt.tree)
    : receipt.commit === commit && receipt.tree === tree;
  check(receipt.repository === 1510608913 && receipt.branch === branch && receipt.origin === origin &&
    revision && receipt.schema === schema && receipt.baseline === target.baseline &&
    receipt.compatible === true && receipt.applied === !pending &&
    (pending ? receipt.phase === 'review' && receipt.reviewed === true && !Object.hasOwn(receipt,'approved')
      : receipt.phase === 'applied' && receipt.approved === true) &&
    Number.isSafeInteger(receipt.issuedAt) && Number.isSafeInteger(receipt.expiresAt) &&
    receipt.issuedAt <= now && now < receipt.expiresAt &&
    JSON.stringify(receipt.history) === JSON.stringify(pending ? old : entries), 'historial, aprobación o vigencia discordantes');
  if (branch === 'main') {
    const free = env.MIGRACIONES_FREE;
    check(free && digest(free) === env.MIGRACIONES_FREE_SHA256, 'sin constancia Free');
    const prior = JSON.parse(free);
    verifyHistory('develop',prior.commit,prior.tree,old,entries,env,now);
    check(prior.issuedAt <= receipt.issuedAt && receipt.freeReceipt === digest(free),
      'orden Free/Pro inválido');
  }
  return {mode:name, schema, receipt:digest(raw), freeReceipt:branch === 'main' ? digest(env.MIGRACIONES_FREE) : null};
}

function checkout(ref, initial) {
  const files = git('ls-tree','-r','-z',ref).split('\0').filter(Boolean);
  const paths = files.map(file => file.slice(file.indexOf('\t')+1));
  check(initial || paths.includes('db/free-nueva.mjs'), 'falta inventario Free nueva');
  return plan(paths, path => {
    check(files[paths.indexOf(path)].startsWith('100644 blob '), 'archivo no ordinario');
    const bytes = git('show',ref+':'+path);
    if (!initial) check(lstatSync(resolve(root,path)).isFile() && readFileSync(resolve(root,path),'utf8') === bytes, 'archivo local distinto');
    return bytes;
  }, initial);
}

// Revalida el árbol exacto del push sin solicitar recibos ni variables de otros destinos.
export function pushVersion(env) {
  const head = env.GITHUB_SHA;
  check(env.GITHUB_REPOSITORY === 'romelhc95/studiamatch' && env.GITHUB_REPOSITORY_ID === '1510608913' &&
    env.GITHUB_EVENT_NAME === 'push' && env.GITHUB_REF === 'refs/heads/develop' &&
    env.GITHUB_REF_PROTECTED === 'true' && sha.test(head) && git('rev-parse','HEAD').trim() === head &&
    !git('status','--porcelain'), 'se requiere el push protegido exacto');
  checkout(head,false);
  return certificationVersion;
}

export function checkDeployment(branch, commit, tree, env) {
  check(sha.test(commit) && sha.test(tree), 'revisión inválida');
  const entries = checkout(commit,false);
  check(git('rev-parse',commit+'^{tree}').trim() === tree, 'árbol discordante');
  return verifyHistory(branch,commit,tree,[],entries,env);
}

// Los archivos describen la entrega. Solo el historial común determina el delta aplicable.
export function classifyChanges(paths, old, entries) {
  check(JSON.stringify(entries.slice(0,old.length)) === JSON.stringify(old), 'historial reescrito');
  const added = entries.length-old.length;
  const files = {codigo:0, documentacion:0, antecedentes:0, certificacion:0, propuesta:0, comun:0, controles:0};
  const archived = new Set();
  for (const path of paths) {
    if (path.startsWith('db/free-nueva/propuesta/')) files.propuesta++;
    else if ([profileVersion,flowVersion,pilotVersion,transportVersion,seedVersion,typesVersion,qualityVersion,weeklyVersion,ordersVersion,nightVersion,visibilityVersion,inspectionVersion,sourcesVersion,catalogVersion,monitorVersion,enrichmentVersion,certificationVersion].some(v=>path.startsWith(nativeRoot+'migrations/'+v+'_'))) files.certificacion++;
    else if (path.startsWith(nativeRoot+'migrations/') && bundlePath(path) && path.endsWith('.sql')) archived.add(path.split('/').at(-1));
    else if (path===manifest || path.startsWith('db/migrations/')) files.comun++;
    else if (path.startsWith('tests/') || path.startsWith('db/') ||
             path.startsWith('.github/workflows/') || path==='web/scripts/migraciones.mjs') files.controles++;
    else if (path.startsWith('docs/') || /^[^/]+\.md$/i.test(path)) files.documentacion++;
    else files.codigo++;
  }
  files.antecedentes = archived.size;
  const kind = added || files.certificacion ? (files.codigo ? 'mixto' : 'bd') : files.codigo ? 'codigo' :
    files.antecedentes ? 'antecedentes' : files.propuesta ? 'propuesta' :
    files.comun || files.controles ? 'controles' : files.documentacion ? 'documentacion' : 'sin-cambios';
  return {kind,files,added,history:entries.length};
}

export function checkCI(env, report = () => {}) {
  const {BASE_SHA:base, GITHUB_SHA:head, TARGET_BRANCH:branch, GITHUB_EVENT_NAME:event} = env;
  check(env.GITHUB_REPOSITORY === 'romelhc95/studiamatch' && env.GITHUB_REPOSITORY_ID === '1510608913' &&
    Object.hasOwn(targets,branch) && sha.test(base) && sha.test(head) && base !== head &&
    ((event === 'push' && env.GITHUB_REF === 'refs/heads/'+branch && env.GITHUB_REF_PROTECTED === 'true') ||
    (event === 'pull_request' && env.GITHUB_BASE_REF === branch && /^refs\/pull\/\d+\/merge$/.test(env.GITHUB_REF))),
    'rama, repositorio o evento inválido');
  check(git('rev-parse','HEAD').trim() === head && !git('status','--porcelain'), 'checkout discordante');
  git('merge-base','--is-ancestor',base,head);
  if (event === 'pull_request') check(git('rev-parse','HEAD^1').trim() === base, 'base de PR discordante');
  const old = checkout(base,true);
  const next = checkout(head,false);
  check(old.length || next.length === 0 || git('ls-tree',base,'--',manifest).trim(), 'falta historial previo');
  const tree = git('rev-parse','HEAD^{tree}').trim();
  const paths = git('diff','--name-only','--no-renames','-z',base,head,'--').split('\0').filter(Boolean);
  const changes = classifyChanges(paths,old,next);
  report({event,branch,changes});
  // Incluso en un push posterior de solo código sigue siendo obligatorio el recibo de todo el historial.
  const result = verifyHistory(branch,head,tree,old,next,env,Date.now(),event === 'pull_request');
  return {branch, head, tree, plan:targetPlan(branch,next), added:changes.added, changes, ...result};
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    console.log(JSON.stringify(checkCI(process.env, data => console.error('Clasificación Git', JSON.stringify(data)))));
  } catch {
    console.error('Control de migraciones rechazado. Revisar destino, historial, huellas y autorización.');
    process.exitCode = 1;
  }
}
