// Inventario independiente. Sin conexión, SQL, reparaciones ni autorización de ejecución.
import { isDeepStrictEqual } from 'node:util';
import { createHash } from 'node:crypto';
const digest = data => createHash('sha256').update(data).digest('hex');
const prefix = 'db/free-nueva/';
const manifest = prefix + 'manifiesto.json';
export const nativeRoot = 'db/certificacion/supabase/';
export const priorVersion = '20261228023127';
export const profileVersion = '20261228031406';
export const flowVersion = '20261228045454';
export const pilotVersion = '20261228144341';
export const transportVersion = '20261229032727';
export const seedVersion = '20261229192152';
export const certificationVersion='20270101190021';
export const enrichmentVersion='20270101030020';
export const monitorVersion='20270101020019';
export const catalogVersion='20270101010018';
export const sourcesVersion='20261231010017';
const layout017='c57bbd548a38f4d5ed29fd103b2f198416517e0fd9fa25541763f61bd109d402';
export const inspectionVersion='20261230150016';
const layout016='c54919db0ddb42bf4b33711650d8d9cd40a9bba00ca109edfad3f30639773838';
export const visibilityVersion = '20261230093015';
const layout015 = 'da2295551d3b61ba9df121d36922bc64e31352c72b8f09b3d3a8e4d84deef205';
const policy015 = 'a9f7e04e35e1db5c6a393aae6376cc97527b9056d9fcb6406099d8eaaebe66f9';
export const nightVersion = '20261230053014';
const layout014 = 'd668f61815c1cf3d080e6c1a5dacfce693ced4e721393ec43c3709f3fb225028';
export const ordersVersion = '20261230033611';
const policy014 = 'e4b3390b68e9fc442ca15743c8c7a5d0f0f33b86d2fff624296b00191d49cec8';
const policy013 = '8b36bd7b4a55e6439d750bbbe5b681bf28f5d19c1e261370c57d2ecbaf676a1c';
const layout013 = 'b7bc5a8a0d76b25ac767a99ac43ad53c2c8c098852443b6deae12a16c613e4c8';
export const weeklyVersion = '20261230023941';
const layout012 = 'eec6858af324d5aeb93384724899cda57868b43220ec1ed8ecdcd92d11c9ce99';
export const qualityVersion = '20261229214053';
const layout011 = 'b31566ac1f1e60fcd3d3d732dee7560ed6ceb3df42dcdf99acda41352634536b';
export const typesVersion = '20261229200357';
const layout010 = 'b064ef0223ecbb4673d0f9e6119f4c93d46c01005a22900d5f6a8a15e63d23e6';
const layout009 = '1774205611ef40fd90f602f389e7f69497733f33d5ffdf5668ae4c3fdbf3f4cf';
const layout008 = '1196d69664d19d57eeb371156aa19eb2e38ca76b575615a4d3d53670a7ac3402';
const policy008 = '009dc6db115c6a51c1285f688eb99f8a69bf820e1645b1627b27d5f10f176883';
const layout007 = '4fdff3f699b103c81dc700ac06ebf55ee20a7847f6c19e1adbda162877d96ed5';
const pin006 = 'bbbaf81bfe88850458a83089f282cbed7ee5aec24c85f0d7f2fc320e5df06d91';
const recorded004 = 'c4143a8046dae23a5eda134ff438b3de0458dfc5ed30ca747670700121444c55';
const pin31 = '886d5b7c0339029fe4242acd257e42bcc87c78b55505d78e8b6ed4cda8e7dd19';
const pin32 = '80593aacf4553f4ff960703422e4bc38954a338f21776d39dda02e887802d597';
const pin34 = '38f0c44aef48eb7c5aee82e7bde01a054f454140c0b4327c80df8f41d7932453';
const pin37 = 'ba1643c83a77460ecc02c80bd3e667d96b752ee1b2747b13ce60de5df4691969';
const pin38 = '415e75b1189fe9af0e5d6ae0db1345e303fa801cf66410b7f2f1649c87e99ddf';
const pin39 = '8fdc35d5403da7b9c64c9ec10927c43b00dfc38a6b955e1f25537088791026cd';
const pin = 'bc8a3c49432a094252c9fb5396f89521d043c52c75817b610f446ec51b1d325b';
const pin58 = 'a28bc5a1aa50db20fb631e0923cff6c436e195900da29370ed30d0a79c0b5565';
const pin57 = 'eea247a33318e0368ea481bf10fd053617086574b97bd030ee954d7682a3144d';
const pin55 = '4df7e8b586f534c6deefdc1361a623c0def3f7fa69433fbef896d922aa0f01c2';
const pin52 = 'd2f47519197636e969b5699adc7fb8e2021f37c5303555bfbc079fda57a3d375';
const pin46 = '6a7936dc6006b0a55348f62aa7831489dfc0cd5eff2ec4f38812fb08bc03d02a';
const pin44 = 'fbcdc79b43fa23f9ab5d384fabe3d67df1f2bbefc8d181173d8520bac9d1e29e';
const pin43 = '89969ecf2e24fc4980a6067b6ccd57f868ffa025b03c9e909de545bf5b6c45bf';
const pin42 = '5a51f05415d9287f1ef0255ada49b7bdc31bf2bd4accfc96e295ee5a8a4319b0';
const pin41 = 'efdf7e5a706b5e27ff86f0d4a0eca4b08a2e20c81e63e9dfc94ec19ddfbbf81f';
const pin40 = 'f311523060ed52c216b72188bca5dadfdb1daddbe77cca5c2c6c706136163ed4';
const pin35 = '0db95dcc55d74ef1bf5b0c84f71268f4bb5c3d2c248dc47cca94b49a7a96058f';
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

// El prefijo 002–005 sigue exigiendo la RPC sin auditoría de 006.
const admin006 = {
  ...admin002,
  functions: [
    admin002.functions[0],
    ['admin_privado.record_cascade()',
      '90014cf8d3ca37bd3eea4896c3e824f474d062f9a8e965d436b071d26a2999fb',
      owner,[ownExecute],[[owner,true]]],
    ['admin_privado.verify_cascade()',
      'db8e8b21649b59eee3197805884b41f9f202c618236c94bff5864add4f5cd63a',
      'postgres',[['postgres','postgres','EXECUTE',false]],[['postgres',true]]],
    [admin002.functions[1][0],'582b8d6e6b5b58644908def3f7b4d64eb8d94e2502006e293adf432c17fee931',
      ...admin002.functions[1].slice(2)],
  ],
  policies: [
    ['admin_privado.access_audit','audit_emit','a',true,[owner],null,
      "(event = ANY (ARRAY['rol_admin'::text, 'baja_auth'::text]))"],
    ...admin002.policies,
  ],
};

// Todas las políticas y sus expresiones exactas (orden C, PG17).
const rpc007='229e065b5be22aa8ad51447028d74dac6527a952ab91648f4bedbc7ac7a90ab4';
const policy007='b23ac1bcef58837def221bfb0715ca665dc1b28ca9754d6753da09f79995bf2b';
function verifyLayout(total, layout) {
  const names = total ? ['catalogo_privado.categories','catalogo_privado.courses','catalogo_privado.institutions'] : [];
  if (total >= 3) names.unshift('admin_privado.memberships','admin_privado.signing_keys','admin_privado.used_nonces');
  if (total>=5) {
    names.push('catalogo_privado.institution_profiles');
    if (total>=6) {
      if(total>=18) names.push('catalogo_privado.routine_draft');
      if(total>=16) names.push('catalogo_privado.routine_source','catalogo_privado.routine_run','catalogo_privado.routine_execution');
      if(total>=15) names.push('catalogo_privado.pilot_release');
      if(total>=14) names.push('catalogo_privado.pilot_night');
      if(total>=13) names.push('admin_privado.order_keys','catalogo_privado.pilot_order');
      if(total>=8) names.push('admin_privado.https_keys','admin_privado.https_used');
      if(total>=7) names.push('catalogo_privado.pair_event','admin_privado.invitations');
      names.push('admin_privado.access_audit','admin_privado.information_requests','admin_privado.notification_outbox');
      for (const table of ['course_state','decision','edition','editorial_log','fg1_institution_candidate','flow_attempt',
        'flow_batch','flow_control','flow_receipt','intake','observation','revision','source_proposal','stage_result']) {
        names.push('catalogo_privado.'+table);
      }
    }
    names.sort();
    requireMatch(layout.inventory===(total===21 ? 'b67aa51fd2b3307501139afbb7261be5334b93807d7f76f05f0606e90c745eea' : total===20 ? 'cdf4d6ea236a90a399a666c5cb10cdf3250b31039b6a04eb333fa1136b3b0cff' : total===19 ? '24b47d8060c43695300a40ee4cf2f62f6c1e594a8481607af51e7d4bf31cf1f7' : total===18 ? '45714305b60fb707441b4b52b1388ad51474e6b6066391d562f9992c13511a31' : total===17 ? layout017 : total===16 ? layout016 : total===15 ? layout015 : total===14 ? layout014 : total===13 ? layout013 : total===12 ? layout012 : total===11 ? layout011 : total===10 ? layout010 : total===9 ? layout009 : total===8 ? layout008 : total===7 ? layout007 : total===5
      ? 'be5849e56f64d5116fc9dd9dd59a9ff0076201bc4d7d312d056494ebc992e04f'
      : 'a6b1dedbc60756dcfc0929c8661a0cb80b9b76c5b5d57749fbfc6591e60bf161'));
  }
  const tables = names.length;
  if (total>=7) requireMatch(layout.serviceScope===true && digest(JSON.stringify(layout.admin.policies))===(total>=21?'13af49dc0e8be98b9eef00de483b927b54d9157e79fa682d8e90e797f212c98d':total>=18?'fb39679d5ae28ef60e6f2f278db890219a828530459f405116126e58b291ed76':total>=16?'43b5d44a7a8ca4da1afedef8c34a51ac330394f2a0b210e4f05207be7392905e':total>=15?policy015:total>=14?policy014:total>=13?policy013:total>=8?policy008:policy007));
  requireMatch(layout && JSON.stringify(layout.names) === JSON.stringify(names) && layout.tables === tables && layout.forced === tables &&
    isDeepStrictEqual(layout.admin,total >= 7 ? {...admin006,functions:[...admin006.functions.slice(0,3),[admin006.functions[3][0],rpc007,...admin006.functions[3].slice(2)]],policies:layout.admin.policies} : total === 6 ? admin006 : total >= 3 ? admin002 : null) &&
    layout.adminRpc === (total >= 3) && layout.privateAccess === false &&
    layout.views && Object.keys(layout.views).length === (total>=9 ? 5 : total >= 4 ? 4 : total ? 3 : 0));
  if (total >= 4) {
    const marker = layout.views.studiamatch_version_certificacion;
    requireMatch(marker?.columns === 1 && marker.invoker === true && marker.barrier === true &&
      marker.contract === digest('[["version","text"]]') &&
      marker.definition === digest(` SELECT '${total===4 ? priorVersion : total===5 ? profileVersion : total===6 ? flowVersion : total===7 ? pilotVersion : transportVersion}'::text AS version;`) &&
      layout.anonMarker === true);
  }
  if (total>=9) {
    const schema = layout.views.studiamatch_esquema_certificacion;
    requireMatch(schema?.columns === 1 && schema.invoker === true && schema.barrier === true &&
      schema.contract === digest('[["version","text"]]') &&
      schema.definition === digest(` SELECT '${total===9 ? seedVersion : total===10 ? typesVersion : total===11 ? qualityVersion : total===12 ? weeklyVersion : total===13 ? ordersVersion : total===14 ? nightVersion : total===15 ? visibilityVersion : total===16 ? inspectionVersion : total===17 ? sourcesVersion : total===18 ? catalogVersion : total===19 ? monitorVersion : total===20 ? enrichmentVersion : certificationVersion}'::text AS version;`) &&
      layout.anonSchemaMarker === true);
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
  const pr32 = initial && !legacy && digest(read(manifest))===pin32;
  const old006=initial && !legacy && digest(read(manifest))===pin006;
  const pr34=initial && !legacy && digest(read(manifest))===pin34;
  const pr35=initial && !legacy && digest(read(manifest))===pin35;
  const pr37=initial && !legacy && digest(read(manifest))===pin37;
  const pr58=initial && !legacy && digest(read(manifest))===pin58;
  const pr57=initial && !legacy && digest(read(manifest))===pin57;
  const pr55=initial && !legacy && digest(read(manifest))===pin55;
  const pr52=initial && !legacy && digest(read(manifest))===pin52;
  const pr46=initial && !legacy && digest(read(manifest))===pin46;
  const pr44=initial && !legacy && digest(read(manifest))===pin44;
  const pr43=initial && !legacy && digest(read(manifest))===pin43;
  const pr42=initial && !legacy && digest(read(manifest))===pin42;
  const pr41=initial && !legacy && digest(read(manifest))===pin41;
  const pr40=initial && !legacy && digest(read(manifest))===pin40;
  const pr39=initial && !legacy && digest(read(manifest))===pin39;
  const pr38=initial && !legacy && digest(read(manifest))===pin38;
  const data = JSON.parse(take(manifest, pr58 ? pin58 : pr57 ? pin57 : pr55 ? pin55 : pr52 ? pin52 : pr46 ? pin46 : pr44 ? pin44 : pr43 ? pin43 : pr42 ? pin42 : pr41 ? pin41 : pr40 ? pin40 : pr39 ? pin39 : pr38 ? pin38 : pr37 ? pin37 : pr35 ? pin35 : pr34 ? pin34 : old006 ? pin006 : legacy ? previousPin : pr31 ? pin31 : pr32 ? pin32 : pin));
  if (!legacy && !pr31) take(prefix+'perfiles.mjs',data.privateSha256);
  if (!legacy && !pr31 && !pr32) take(prefix+'membresia.mjs',data.operatorSha256);
  const entries = [...data.installed];
  if (!legacy) {
    const {configSha256,...marker} = data.native;
    take(nativeRoot+'config.toml',configSha256);
    if (pr31 || pr32) entries.push(marker);
    else {
      if (!old006) {
        for (const [file,sha] of Object.entries(data.operations)) take(prefix+file,sha);
        requireMatch(marker.migrations[2].version===pilotVersion);
        if(!pr34 && !pr35) requireMatch(marker.migrations[3]?.version===transportVersion);
        if(!pr34 && !pr35 && !pr37) requireMatch(marker.migrations[4]?.version===seedVersion);
        if(!pr34 && !pr35 && !pr37 && !pr38) requireMatch(marker.migrations[5]?.version===typesVersion);
        if(!pr34 && !pr35 && !pr37 && !pr38 && !pr39) requireMatch(marker.migrations[6]?.version===qualityVersion);
        if(!pr34 && !pr35 && !pr37 && !pr38 && !pr39 && !pr40) requireMatch(marker.migrations[7]?.version===weeklyVersion);
        if(!initial || !pr41 && !pr34 && !pr35 && !pr37 && !pr38 && !pr39 && !pr40)
          requireMatch(marker.migrations[8]?.version===ordersVersion);
        if(!initial || !pr42 && !pr41 && !pr40 && !pr39 && !pr38 && !pr37 && !pr35 && !pr34)
          requireMatch(marker.migrations[9]?.version===nightVersion);
        if(!initial || !pr43 && !pr42 && !pr41 && !pr40 && !pr39 && !pr38 && !pr37 && !pr35 && !pr34)
          requireMatch(marker.migrations[10]?.version===visibilityVersion);
        if(marker.migrations.length>=12)requireMatch(marker.migrations[11].version===inspectionVersion);
        if(marker.migrations.length>=13)requireMatch(marker.migrations[12].version===sourcesVersion);
        if(marker.migrations.length>=14)requireMatch(marker.migrations[13].version===catalogVersion);
        if(marker.migrations.length>=15)requireMatch(marker.migrations[14].version===monitorVersion);
        if(marker.migrations.length>=16)requireMatch(marker.migrations[15].version===enrichmentVersion);
        if(marker.migrations.length===17)requireMatch(marker.migrations[16].version===certificationVersion);
      }
      requireMatch(marker.migrations.length===(old006?2:pr34||pr35?3:pr37?4:pr38?5:pr39?6:pr40?7:pr41?8:pr42?9:pr43?10:pr44?11:pr46?12:pr52?13:pr55?14:pr57?15:pr58?16:17) && marker.migrations[0].version===profileVersion &&
        marker.migrations[1].version===flowVersion);
      entries.push(...marker.migrations);
    }
  }
  let prior = '';
  for (const { version, name, sha256, statement } of entries) {
    requireMatch(/^\d{14}$/.test(version) && version > prior);
    prior = version;
    const bytes=take((legacy ? prefix : nativeRoot+'migrations/') + version + '_' + name + '.sql', sha256);
    if (statement) {
      const text=bytes.toString();
      requireMatch(text.endsWith(';\n') && Buffer.byteLength(text)===statement.bytes+2 &&
        digest(text.slice(0,-2))===statement.sha256);
    }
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
        (expected.statement && actual.bytes===expected.statement.bytes && actual.sha256===expected.statement.sha256)));
  }
  verifyLayout(total, observation.layout);
  return { state: total === 0 ? 'initial' : total === installed.length ? 'exact' : 'partial',
    count: total, pending: installed.slice(total).map(({version}) => version) };
}
