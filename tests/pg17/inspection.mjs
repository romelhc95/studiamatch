import {readFileSync} from 'node:fs';
import {randomBytes,randomUUID} from 'node:crypto';
import assert from 'node:assert/strict';
import {Inspector,Prover} from '../../scripts/certificacion/services/night.mjs';
import {probe} from '../../scripts/certificacion/services/probe.mjs';

export async function observers({fixture,query,sha,pin,target,keys,port,env,witness}){
  // Adaptar solo el pin de la clave publicable y la frontera TLS en el socket de PG aislado.
  assert.equal(fixture("SELECT inet_server_addr() IS NULL AND current_setting('listen_addresses')='' AND current_database() IN ('plan_now','plan_stop','plan_expired','plan_lost')"),'t');
  const name=fixture('SELECT current_database()');
  const api='sb_publishable_'+randomBytes(24).toString('hex');
  const source=new URL('../../scripts/certificacion/services/https.mjs',import.meta.url);
  const body=readFileSync(source,'utf8').replace("'./identity.mjs'","'"+new URL('./identity.mjs',source).href+"'")
    .replace("'../../../admin/cloudflare/targets.mjs'","'"+new URL('../../../admin/cloudflare/targets.mjs',source).href+"'")
    .replace('certificationTarget.keyPin',JSON.stringify(sha(api)));
  const {database,version}=await import('data:text/javascript;base64,'+Buffer.from(body).toString('base64'));
  const base={CERT_VERSION:version,CERT_AUTH_PUBLICABLE:api,CERT_DB_WITNESS:query(witness)};
  const common={...base,CERT_NIGHT:pin,CERT_ORDER_TARGET:target};
  for(const role of ['flow','approve','site']){
    const env={...base,CERT_SERVICE:role,CERT_HTTPS_KEY:randomBytes(32).toString('hex'),CF_VERSION_METADATA:{id:randomUUID()}};
    if(role!=='site')Object.assign(env,{CERT_NIGHT:pin,CERT_NIGHT_READ:{resolve(){}}});
    if(role==='flow')env.CERT_APPROVER={admit(){}};
    const Probe=probe(role),k=role.toUpperCase();
    common[k]=new Probe(env);common[k+'_ID']=env.CF_VERSION_METADATA.id;
    for(const forbidden of ['AI','CERT_ENGINE','CERT_NUEVA_PERMISO','CERT_COMMAND'])
      assert.throws(()=>new Probe({...env,[forbidden]:'incompatible'}).check(randomUUID()));
  }
  globalThis.inspectDatabase=database;
  const configs={};
  for(const p of ['operator','verifier']){
    const scope='observe_'+p, key=randomBytes(32).toString('hex');
    fixture("INSERT INTO admin_privado.https_keys VALUES ('"+scope+"',decode('"+key+"','hex'),now(),now()+interval '2 days')");
    configs[p]={...common,CERT_PURPOSE:p,CERT_SERVICE:scope,CERT_HTTPS_KEY:key};
    env[p==='operator'?'CERT_OPERATOR':'CERT_VERIFIER']=new Prover({CERT_PURPOSE:p,CERT_PROOF_KEY:keys[p].toString('hex'),
      CERT_NIGHT:pin,CERT_ORDER_TARGET:target,CERT_WITNESS:port,CERT_INSPECT:new Inspector(configs[p])});
  }
  const channel=fixture("SELECT pg_get_functiondef('catalogo_privado.https_channel()'::regprocedure)");
  const mock=channel.replace("db='postgres' AND tls",`db='${name}' AND inet_server_addr() IS NULL`);
  assert.notEqual(channel,mock);
  const quote=s=>"'"+s.replaceAll("'","''")+"'";
  let count=0;
  const send=async (url,options)=>{
    const {body,signature}=JSON.parse(options.body);
    const {scope}=JSON.parse(body);
    assert.match(scope,/^observe_(operator|verifier)$/);
    assert.equal(url,'https://'+database(configs[scope.slice(8)],scope).project+'.supabase.co/rest/v1/rpc/sm_'+scope);
    const call=(s,signatureValue)=>fixture(`BEGIN; ${mock};
      SET LOCAL SESSION AUTHORIZATION authenticator;SET LOCAL ROLE anon;
      SET LOCAL request.method='POST';SET LOCAL request.path='/rpc/sm_${s}';
      SET LOCAL request.headers='{}';SET LOCAL request.jwt.claims='{"role":"anon"}';
      SELECT public.sm_${s}(${quote(body)},${quote(signatureValue)});
      SET LOCAL SESSION AUTHORIZATION DEFAULT; SET LOCAL ROLE NONE; ${channel}; COMMIT;`);
    if(!count){
      assert.throws(()=>call(scope==='observe_operator'?'observe_verifier':'observe_operator',signature));
      assert.throws(()=>call(scope,sha('error')));
    }
    let result;
    try{result=call(scope,signature)}catch(e){if(!e.stderr?.includes('insufficient_privilege'))console.error(e.stderr?.split('\n')[0]?.slice(0,100));throw Error('RPC');}
    if(!count)assert.throws(()=>call(scope,signature));
    count++;
    return Object.defineProperty(Response.json(JSON.parse(result)),'url',{value:url});
  };
  globalThis.fetch=send;
  return {send,configs,total:()=>count};
}
