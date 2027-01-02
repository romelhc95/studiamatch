// Generador sin transporte. Una transacción y un recibo propio, sin poblar schema_migrations.
import {createHash} from 'node:crypto';
import {readFileSync,readdirSync,lstatSync} from 'node:fs';
import {inspectBundle,nativeRoot} from './free-nueva.mjs';

const hash=v=>createHash('sha256').update(v).digest('hex');
const read=p=>readFileSync(new URL('../'+p,import.meta.url),'utf8');
const check=v=>{if(!v)throw Error('Base Pro no acreditada');};
const free='qulwlgpjoqkkwzinqsjh';
const production='de15fabd5061bc999401c2e91bd7c5a52573c0220732fbe6c45647a817dfda55';
const contract='c5b18714544de0f96a4a77fb2ce8db0479b3a78ecc5a355311d3e82889869873';
const version='pro-021-v1';

// Las posiciones se aplican exclusivamente a los 21 originales cotejados por el inventario.
// Omitir antecedentes nativos, sin insertar historia ficticia. Las comprobaciones
// de datos del piloto pasan a exigir cero filas. El control final cubre todo el DDL.
function source(){
  const files=readdirSync(new URL('./',import.meta.url),{recursive:true}).filter(p=>lstatSync(new URL(p,import.meta.url)).isFile()).map(p=>'db/'+p);
  check(hash(read('db/free-nueva/manifiesto.json'))==='bc8a3c49432a094252c9fb5396f89521d043c52c75817b610f446ec51b1d325b');
  const rows=inspectBundle(files,read);
  check(rows.length===21);
  return rows.map(({version,name,sha256})=>{
    const text=read(nativeRoot+'migrations/'+version+'_'+name+'.sql');
    check(hash(text)===sha256);
    return text;
  });
}
function ddl(text,n){
  const skip={2:[[92,96],[234,236]],4:[[27,35]],5:[[43,54]],6:[[93,108]]};
  if(n<=6)return text.split('\n').filter((line,i)=>!['BEGIN;','COMMIT;'].includes(line)&&
    !skip[n]?.some(([a,b])=>a<=i+1&&i+1<=b)).join('\n');
  const a=text.indexOf('  LOCK TABLE supabase_migrations.schema_migrations');
  const b=text.indexOf(n===7?'  -- El recibo de contenido':'  SELECT array_agg(m ORDER BY oid) INTO before_roles');
  const c=text.lastIndexOf('  SELECT (WITH ns AS');
  check(a>0&&b>a&&c>b);
  let body=text.slice(b,c);
  if(n===8)body=body.slice(0,body.indexOf('  IF EXISTS(SELECT FROM catalogo_privado.pair_event'))+
    body.slice(body.indexOf('  GRANT sm_catalog_owner,sm_admin_reader,sm_cert_enrol'));
  // Solo en el prólogo de instalación y en el cotejo posterior de 007.
  body=body.split('\n').map((line,i)=>i<20||n===7&&i>990?
    line.replaceAll('<>28','<>0').replaceAll('<>19','<>0'):line).join('\n');
  return text.slice(0,a)+body+'END\n$certificacion$;\n';
}

export const witnessSQL="SELECT encode(sha256(convert_to(concat_ws('|','sm-pro-install-v1',current_setting('cluster_name'),current_database(),(SELECT oid FROM pg_database WHERE datname=current_database()),'auth.users'::regclass::oid),'UTF8')),'hex')";
export function baseline({environment,project,witness}){
  const lab=environment==='PG17-LAB';
  check(typeof project==='string'&&/^[a-z]{20}$/.test(project)&&project!==free&&
    typeof witness==='string'&&/^[a-f0-9]{64}$/.test(witness));
  const url='https://'+project+'.supabase.co';
  check(lab?project==='prolaboratorioabcdef':environment==='PRO'&&hash(url)===production);
  const sql=source(),last=sql.at(-1);
  const inventory=last.slice(last.lastIndexOf('  SELECT (WITH ns AS'),last.lastIndexOf(' INTO actual;')).trim();
  const normalized=inventory.replace('pg_get_functiondef(p.oid)',"replace(pg_get_functiondef(p.oid),'"+project+"','{project}')");
  const auth="IF NOT FOUND OR claims->>'iss' IS DISTINCT FROM";
  check(sql[6].split(auth).length===2);
  sql[6]=sql[6].replace(auth,"IF NOT FOUND OR ref<>'"+project+"' OR claims->>'iss' IS DISTINCT FROM");
  const schema=sql.map((s,i)=>ddl(s,i+1)).join('\n')
    .replaceAll(free,project).replaceAll('studiamatch-cert-v2','studiamatch-pro-v1');
  const fingerprint=hash(schema);
  const guard=`IF (session_user='postgres' AND current_user=session_user AND current_setting('role')='none'
    AND current_setting('server_version_num')::int/10000=17 AND (${witnessSQL})='${witness}'
    AND ${lab?"current_database()='catalog_lab' AND current_setting('cluster_name') ~ '^sm_lab_[a-f0-9-]{36}$' AND current_setting('listen_addresses')='' AND inet_server_addr() IS NULL":"current_database()='postgres' AND current_setting('cluster_name')<>'' AND current_setting('cluster_name') NOT LIKE 'sm_lab_%' AND EXISTS(SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)"})
    IS NOT TRUE THEN RAISE EXCEPTION 'Destino Pro incorrecto'; END IF;`;
  const verify=`DO $verify$
BEGIN
  ${guard}
  IF NOT EXISTS(SELECT FROM pg_class WHERE oid='sm_pro.journal'::regclass AND relowner='postgres'::regrole
      AND relrowsecurity AND relforcerowsecurity)
    OR EXISTS(SELECT FROM pg_roles WHERE rolname IN ('anon','authenticated','authenticator','service_role')
      AND (has_schema_privilege(oid,'sm_pro','USAGE,CREATE')
      OR has_table_privilege(oid,'sm_pro.journal','SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,REFERENCES')))
    OR (SELECT count(*)=7 AND bool_and(NOT (rolinherit OR rolcanlogin OR rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)
      AND NOT EXISTS(SELECT FROM pg_auth_members m WHERE m.member=r.oid OR
        (m.roleid=r.oid AND (m.member<>'postgres'::regrole OR NOT m.admin_option OR m.set_option OR m.inherit_option))))
      FROM pg_roles r WHERE left(rolname,3)='sm_') IS NOT TRUE
    THEN RAISE EXCEPTION 'Privilegios Pro incorrectos'; END IF;
  IF (${normalized}) IS DISTINCT FROM '${contract}' OR
    (SELECT count(*) FROM sm_pro.journal)<>1 OR NOT EXISTS(SELECT FROM sm_pro.journal
    WHERE baseline='${version}' AND project='${project}' AND target='${witness}'
      AND ddl='${fingerprint}' AND layout=(${inventory}))
    THEN RAISE EXCEPTION 'Contrato Pro incorrecto %',(${normalized}); END IF;
END $verify$;`;
  const install=`BEGIN;
SET LOCAL search_path=pg_catalog;
SET LOCAL lock_timeout='2s';
DO $clean$
BEGIN
  ${guard}
  PERFORM pg_advisory_xact_lock(28031406);
  LOCK TABLE supabase_migrations.schema_migrations IN SHARE MODE;
  IF to_regnamespace('sm_pro') IS NOT NULL OR EXISTS(TABLE supabase_migrations.schema_migrations)
    OR EXISTS(TABLE auth.users) OR EXISTS(SELECT FROM pg_roles WHERE left(rolname,3)='sm_')
    OR EXISTS(SELECT FROM pg_proc WHERE pronamespace='public'::regnamespace)
    THEN RAISE EXCEPTION 'Destino no vacío'; END IF;
END $clean$;
${schema}
DO $empty$
DECLARE t record; occupied boolean;
BEGIN
  FOR t IN SELECT oid::regclass AS rel FROM pg_class WHERE relkind='r' AND
    relnamespace IN ('catalogo_privado'::regnamespace,'admin_privado'::regnamespace)
  LOOP
    EXECUTE format('SELECT EXISTS(TABLE %s)',t.rel) INTO occupied;
    IF occupied THEN RAISE EXCEPTION 'Datos inesperados'; END IF;
  END LOOP;
  IF EXISTS(TABLE auth.users) THEN RAISE EXCEPTION 'Alta concurrente'; END IF;
END $empty$;
CREATE SCHEMA sm_pro;
REVOKE ALL ON SCHEMA sm_pro FROM PUBLIC,anon,authenticated,service_role,authenticator;
CREATE TABLE sm_pro.journal(baseline text PRIMARY KEY,project text NOT NULL,target text NOT NULL,
  ddl text NOT NULL,layout text NOT NULL,installed timestamptz DEFAULT clock_timestamp());
REVOKE ALL ON sm_pro.journal FROM PUBLIC,anon,authenticated,service_role,authenticator;
ALTER TABLE sm_pro.journal ENABLE ROW LEVEL SECURITY;
ALTER TABLE sm_pro.journal FORCE ROW LEVEL SECURITY;
INSERT INTO sm_pro.journal(baseline,project,target,ddl,layout)
  VALUES('${version}','${project}','${witness}','${fingerprint}',(${inventory}));
${verify}
COMMIT;`;
  return {install,verify:'BEGIN READ ONLY; SET LOCAL search_path=pg_catalog; '+verify+' COMMIT;',inventory,issuer:url+'/auth/v1',fingerprint};
}
