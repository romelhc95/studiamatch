// Inventario independiente. Sin conexión, SQL, reparaciones ni autorización de ejecución.
import { isDeepStrictEqual } from 'node:util';
import { createHash } from 'node:crypto';
const digest = data => createHash('sha256').update(data).digest('hex');
const prefix = 'db/free-nueva/';
const manifest = prefix + 'manifiesto.json';
export const nativeRoot = 'db/certificacion/supabase/';
export const priorVersion = '20261228023127';
export const certificationVersion = '20261228031406';
const recorded004 = 'c4143a8046dae23a5eda134ff438b3de0458dfc5ed30ca747670700121444c55';
const pin31 = '886d5b7c0339029fe4242acd257e42bcc87c78b55505d78e8b6ed4cda8e7dd19';
const pin = '80593aacf4553f4ff960703422e4bc38954a338f21776d39dda02e887802d597';
const previousPin = '1a8ba01b717e3a35804eea0a78a1d9436fe7cbd5a86e91af690dd025043626b0';
// Pares ordenados [nombre, format_type] y pg_get_viewdef(oid,false) con search_path pg_catalog.
const views = {
  courses_public_effective: {columns:28,
    contract:'3aab89d86f67a5c8a61fe13c39e9a01fa7c86135916370e8216aab8e17dc280f',
    original:'3ca3d5110f7f74943e1d76ae8a850c268f3f550ef1a66e7e12ac66b86e51a787',
    invoker:'e3791a350459452cf763f5d50f6a5698fe38166934df4fdcdc31c58eef3b7ec6'},
  institutions: {columns:3,
    contract:'18fb5dcbee7ce27425a858a7750436695343614230f1e41b7a050fd605b98f22',
    original:'d14b8eb54c187f0dd6ca37ece868891d5cc01e270405946c190f860cce50caf5',
    invoker:'e3fa417180ceded93731c572de3a0fb72d67d8b16d5edb991941c754b8c702b9'},
  categories: {columns:2,
    contract:'4c6a079d51fd9c37312bf196d4136c42c4433505a719eaf2ef932ff936509727',
    original:'d84f016c48c8fe45818c77d2f1d81fa23877356583f070c92e5881ba2ddf9bc5',
    invoker:'60596c16559977e31c26096b7f8a6105f0d8436e75b5be3ff90e8da3257f25f0'},
};
const excludedOrigins = new Set([
  'bc5825f17a27f68d9fb492afa013ec9d55e9d4856c6f69a8fec67cba3f966b6a', // Free anterior
  'de15fabd5061bc999401c2e91bd7c5a52573c0220732fbe6c45647a817dfda55', // Pro
]);

// PG17, search_path=pg_catalog. SHA-256 de pg_get_functiondef en UTF-8.
// ACL por otorgante, receptor, permiso y delegación. Efectivos sin superusuarios.
const owner = 'sm_admin_reader';
const ownExecute = [owner,owner,'EXECUTE',false];
const admin002 = {
  functions: [
    ['admin_privado.hmac_sha256(bytea,bytea)',
      'da692ef2138d9c977e18c3711a66f7f3f05d5a6da1629212550f813882c29286',
      owner,[ownExecute],[[owner,true]]],
    ['public.admin_signed_rpc(text,jsonb,text)',
      '6e7c89d2400af7d87adaddfab55d3a9e5a9667a58a8fe2df55acb4514b37dae2',
      owner,[[owner,'authenticated','EXECUTE',false],ownExecute],
      [['authenticated',false],['postgres',false],[owner,true]]],
  ],
  // Relación, política, operación, permisiva, roles, USING y WITH CHECK.
  policies: [
    ['admin_privado.memberships','role_read','r',true,[owner],'true',null],
    ['admin_privado.signing_keys','key_read','r',true,[owner],'true',null],
    ['admin_privado.used_nonces','nonce_expire','d',true,[owner],'(expires_at <= clock_timestamp())',null],
    ['admin_privado.used_nonces','nonce_read','r',true,[owner],'true',null],
    ['admin_privado.used_nonces','nonce_use','a',true,[owner],null,'true'],
  ],
  owner:true, dependency:true, access:true,
};

function verifyLayout(total, layout) {
  const names = total ? ['catalogo_privado.categories','catalogo_privado.courses','catalogo_privado.institutions'] : [];
  if (total >= 3) names.unshift('admin_privado.memberships','admin_privado.signing_keys','admin_privado.used_nonces');
  if (total===5) names.splice(5,0,'catalogo_privado.institution_profiles');
  const tables = names.length;
  requireMatch(layout && JSON.stringify(layout.names) === JSON.stringify(names) && layout.tables === tables && layout.forced === tables &&
    isDeepStrictEqual(layout.admin,total >= 3 ? admin002 : null) &&
    layout.adminRpc === (total >= 3) && layout.privateAccess === false &&
    layout.views && Object.keys(layout.views).length === (total >= 4 ? 4 : total ? 3 : 0));
  if (total >= 4) {
    const marker = layout.views.studiamatch_version_certificacion;
    requireMatch(marker?.columns === 1 && marker.invoker === true && marker.barrier === true &&
      marker.contract === digest('[["version","text"]]') &&
      marker.definition === digest(` SELECT '${total===4 ? priorVersion : certificationVersion}'::text AS version;`) &&
      layout.anonMarker === true);
  }
  if (!total) return;
  for (const [name, expected] of Object.entries(views)) {
    const view = layout.views[name];
    requireMatch(view && view.barrier === true && view.invoker === (total >= 2) &&
      view.columns === expected.columns && view.contract === expected.contract &&
      view.definition === (total >= 2 ? expected.invoker : expected.original));
  }
}
function requireMatch(ok) {
  if (!ok) throw new Error('Free nueva: inventario o historial incompatible');
}

// Solo excluye del plan 85/26 los bytes concretos revisados, también los borradores.
export function bundlePath(path) {
  return path.startsWith(prefix) || path.startsWith('db/certificacion/');
}

export function inspectBundle(paths, read, initial = false) {
  const files = new Set(paths.filter(bundlePath));
  // Solo la base de la comparación Git puede conservar la ubicación anterior.
  const legacy = initial && !paths.some(path => path.startsWith('db/certificacion/'));
  function take(path, expected) {
    requireMatch(files.delete(path));
    const content = read(path);
    requireMatch(digest(content) === expected);
    return content;
  }
  const pr31 = initial && !legacy && digest(read(manifest))===pin31;
  const data = JSON.parse(take(manifest, legacy ? previousPin : pr31 ? pin31 : pin));
  if (!legacy && !pr31) take(prefix+'perfiles.mjs',data.privateSha256);
  const entries = [...data.installed];
  if (!legacy) {
    const {configSha256,...marker} = data.native;
    take(nativeRoot+'config.toml',configSha256);
    requireMatch(pr31 ? marker.version===priorVersion && marker.name==='studiamatch_version_certificacion'
      : marker.version===certificationVersion && marker.name==='studiamatch_perfiles_instituciones');
    entries.push(marker);
  }
  let prior = '';
  for (const { version, name, sha256 } of entries) {
    requireMatch(/^\d{14}$/.test(version) && version > prior);
    prior = version;
    const bytes=take((legacy ? prefix : nativeRoot+'migrations/') + version + '_' + name + '.sql', sha256);
    if (version===priorVersion) {
      const text=bytes.toString();
      requireMatch(Buffer.byteLength(text)===3840 && text.endsWith(';\n') && digest(text.slice(0,-2))===recorded004);
    }
  }
  for (const { file, sha256 } of data.proposal) take(prefix + 'propuesta/' + file, sha256);
  requireMatch(files.size === 0);
  return entries;
}

// Las huellas de proyecto deben proceder de canales distintos. Un prefijo no autoriza DDL.
export function inspectHistory(paths, read, trustedProject, observation) {
  const installed = inspectBundle(paths, read);
  const { target, project, history, total } = observation;
  requireMatch(target === 'Free-nueva' && typeof trustedProject === 'string' &&
    /^[a-f0-9]{64}$/.test(trustedProject) && trustedProject === project && !excludedOrigins.has(project) &&
    Array.isArray(history) && total === history.length && total <= installed.length);
  for (let i = 0; i < total; i++) {
    const actual = history[i], expected = installed[i];
    requireMatch(actual && actual.version === expected.version && actual.name === expected.name &&
      actual.statements === 1 && (actual.sha256===expected.sha256 ||
        (expected.version===priorVersion && actual.bytes===3838 && actual.sha256===recorded004)));
  }
  verifyLayout(total, observation.layout);
  return { state: total === 0 ? 'initial' : total === installed.length ? 'exact' : 'partial',
    count: total, pending: installed.slice(total).map(({version}) => version) };
}
