// Adaptador interno. Ningún entrypoint RPC exporta el cliente ni acepta consultas.
import pg from 'pg';
import {bindingName,validOrigin} from './hyperdrive.mjs';
import {grants,identity,connection} from './identity.mjs';
import { certificationTarget } from '../../../admin/cloudflare/targets.mjs';

const {Client}=pg;
export const project=certificationTarget.project;
export const version='20261228144341';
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

// Hyperdrive sustituye host y credenciales por valores virtuales del isolate.
// Nunca interpretar un DSN proporcionado por el llamador ni conectar al origen directo.
function binding(env,scope){
  const key=bindingName(scope);
  const link=env[key];
  if(!validOrigin(scope,env.CERT_DB_POLICY) || !link || typeof link.connect!=='function' ||
     Object.keys(env).some(k=>![key,'CERT_DB_WITNESS','CERT_DB_POLICY'].includes(k) &&
       /^(?:CERT_HYPERDRIVE|HYPERDRIVE|CERT_DB_|DATABASE_URL|PG(?:HOST|USER|PORT|DATABASE|PASSWORD|SSL))/.test(k)))
    throw Error();
  const {host,port,user,database,password}=link;
  if(typeof host!=='string'||!/^[0-9a-f]{32}\.hyperdrive\.local$/.test(host)||port!==5432 ||
     ![user,database,password].every(v=>typeof v==='string'&&v.length>0))throw Error();
  return {host,port,user,database,password};
}

export function database(env,scope) {
  if(!Object.hasOwn(grants,scope) || env.CERT_SERVICE!==scope || env.CERT_VERSION!==version ||
     typeof env.CERT_DB_WITNESS!=='string' || !/^[a-f0-9]{64}$/.test(env.CERT_DB_WITNESS))
    throw Error('Cliente no configurado');
  const role='sm_cert_'+scope,user=role+'_client';
  async function query(text,values,readOnly=false) {
    let client;
    try {
      client=new Client({...binding(env,scope),connectionTimeoutMillis:5000,query_timeout:6500});
      client.on('error',()=>{});
    }catch{throw Error('Cliente no configurado');}
    let open=false;
    try {
      await client.connect();
      await client.query('BEGIN ISOLATION LEVEL READ COMMITTED'+(readOnly?' READ ONLY':''));
      open=true;
      await client.query("SET LOCAL search_path=pg_catalog; SET LOCAL statement_timeout='4s'; SET LOCAL lock_timeout='1s'");
      const origin=(await client.query(connection,[user])).rows[0];
      if(origin?.login!==true || origin.db!=='postgres' || origin.tls!==true)throw Error();
      await client.query('SET LOCAL ROLE '+role);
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
    const a=await query('SELECT true AS value',[],true);
    if(a.rows[0].value!==true)throw Error();
    return version;
  }};
}
