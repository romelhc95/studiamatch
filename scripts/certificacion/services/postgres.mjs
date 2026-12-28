// Adaptador interno. Ningún entrypoint RPC exporta el cliente ni acepta consultas.
import pg from 'pg';
import { certificationTarget } from '../../../admin/cloudflare/targets.mjs';

const {Client}=pg;
export const project=certificationTarget.project;
export const version='20261228144341';
const grants={
  enrol:['enrol(text,jsonb)'],
  panel:['panel_command(text,text)'],
  site:['live_edition(uuid)','contact(text,jsonb)','edition_cut(uuid,bytea)'],
  flow:['pair_context(uuid)','authorized_job(jsonb)','engine_for(uuid)','run_station(jsonb)'],
  approve:['admit_station(jsonb)','approve_origin(uuid,uuid,uuid,bytea,text,bytea,timestamp with time zone)'],
};
const identity=`SELECT session_user=$1 AND current_user=$2
 AND current_setting('server_version_num')::int/10000=17
 AND (SELECT encode(sha256(convert_to(concat_ws('|','studiamatch-cert-v2',current_setting('cluster_name'),
   current_database(),c.oid::text),'UTF8')),'hex') FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname='admin_privado' AND c.relname='signing_keys' AND c.relkind='r')=$3
 AND (SELECT trim(pg_get_viewdef(c.oid)) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname='public' AND c.relname='studiamatch_version_certificacion' AND c.relkind='v')
   ='SELECT ''20261228144341''::text AS version;'
 AND (SELECT count(*)=1 AND bool_and(m.grantor='postgres'::regrole AND m.roleid=g.oid
    AND m.set_option AND NOT m.inherit_option AND NOT m.admin_option AND u.rolcanlogin AND NOT g.rolcanlogin
    AND NOT (u.rolinherit OR u.rolsuper OR u.rolcreaterole OR u.rolcreatedb OR u.rolreplication OR u.rolbypassrls
      OR g.rolinherit OR g.rolsuper OR g.rolcreaterole OR g.rolcreatedb OR g.rolreplication OR g.rolbypassrls)
    AND NOT EXISTS(SELECT FROM pg_auth_members WHERE roleid=u.oid OR member=g.oid))
    FROM pg_roles u JOIN pg_auth_members m ON u.oid=m.member JOIN pg_roles g ON g.rolname=current_user
    WHERE u.rolname=session_user)
 AND has_schema_privilege(current_user,'catalogo_privado','USAGE')
 AND NOT has_schema_privilege(current_user,'catalogo_privado','CREATE')
 AND NOT has_schema_privilege(current_user,'admin_privado','USAGE,CREATE')
 AND (SELECT bool_and(has_function_privilege(current_user,('catalogo_privado.'||fn)::regprocedure,'EXECUTE')
      AND NOT has_function_privilege(session_user,('catalogo_privado.'||fn)::regprocedure,'EXECUTE'))
   FROM unnest($4::text[]) fn)
 AND NOT EXISTS(SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname IN ('catalogo_privado','admin_privado') AND c.relkind='r' AND
      (has_any_column_privilege(current_user,c.oid,'SELECT,INSERT,UPDATE,REFERENCES') OR
       has_any_column_privilege(session_user,c.oid,'SELECT,INSERT,UPDATE,REFERENCES')))
 AS ok`;

// El socket de workerd puede no emitir 'end' tras un rechazo TLS.
// Cada paso de limpieza tiene su propio límite, incluso con una consulta pendiente.
async function cleanup(action) {
  let timer;
  try {
    return await Promise.race([
      new Promise(resolve=>{timer=setTimeout(()=>resolve(false),500);}),
      action().then(()=>true),
    ]);
  } catch {return false;}
  finally {clearTimeout(timer);}
}

export function database(env,scope) {
  if(!Object.hasOwn(grants,scope) || env.CERT_SERVICE!==scope || env.CERT_VERSION!==version ||
     typeof env.CERT_DB_PASSWORD!=='string' || !env.CERT_DB_PASSWORD ||
     !/^[a-f0-9]{64}$/.test(env.CERT_DB_WITNESS))throw Error('Cliente no configurado');
  const role='sm_cert_'+scope,user=role+'_client';
  async function query(text,values) {
    const client=new Client({host:'db.'+project+'.supabase.co',port:5432,database:'postgres',user,
      password:env.CERT_DB_PASSWORD,ssl:{rejectUnauthorized:true},connectionTimeoutMillis:5000,query_timeout:6500});
    client.on('error',()=>{});
    let open=false;
    try {
      await client.connect();
      await client.query('BEGIN ISOLATION LEVEL READ COMMITTED');
      open=true;
      await client.query("SET LOCAL search_path=pg_catalog; SET LOCAL statement_timeout='4s'; SET LOCAL lock_timeout='1s'; SET LOCAL ROLE "+role);
      const guard=await client.query(identity,[user,role,env.CERT_DB_WITNESS,grants[scope]]);
      if(guard.rows[0]?.ok!==true)throw Error();
      const result=await client.query({text,values,queryMode:'extended'});
      if(result.rowCount!==1 || !Object.hasOwn(result.rows[0],'value'))throw Error();
      // Una vez enviado COMMIT, un acuse perdido solo admite conciliación.
      open=false;
      const end=await client.query('COMMIT');
      if(end.command!=='COMMIT')throw Error();
      return {rows:result.rows};
    }catch{
      throw Error('Operación no confirmada');
    }finally{
      if(open)await cleanup(()=>client.query('ROLLBACK'));
      if(!await cleanup(()=>client.end())){
        try{client.connection.stream.destroy();}catch{}
      }
    }
  }
  return {query,project,version,async ready(){
    const a=await query('SELECT true AS value',[]);
    if(a.rows[0].value!==true)throw Error();
    return version;
  }};
}
