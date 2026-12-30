// Únicamente desde los servicios privados. Una petición por orden, sin reconexión.
// Los textos SQL son selectores locales de los puertos históricos. Jamás se transmiten.
import {createHash,createHmac,randomUUID} from 'node:crypto';
import {certificationTarget} from '../../../admin/cloudflare/targets.mjs';
import {grants} from './identity.mjs';

export const version='20261229032727', project=certificationTarget.project;
const endpoint='https://'+project+'.supabase.co/rest/v1/rpc/sm_';
const hash=s=>createHash('sha256').update(s).digest('hex');
const hex=s=>typeof s==='string' && /^[0-9a-f]{64}$/.test(s);
const args={
  enrol:'$1,$2::jsonb',panel_command:'$1,$2',live_edition:'$1',contact:'$1,$2::jsonb',
  edition_cut:"$1,decode($2,'hex')",pair_context:'$1',authorized_job:'$1::jsonb',
  engine_for:'$1',run_station:'$1::jsonb',admit_station:'$1::jsonb',
  approve_origin:"$1,$2,$3,decode($4,'hex'),$5,decode($6,'hex'),$7"
};

function sessionFor(op,values,ctx){
  if(op!=='panel_command' && !(op==='enrol'&&values[0]==='complete')){
    if(ctx!==undefined)throw Error();
    return {};
  }
  // PostgREST verifica la firma. El emisor valida el mismo token con Auth antes del RPC.
  const {token,session,subject}=ctx;
  const claims=JSON.parse(Buffer.from(token.split('.')[1],'base64url'));
  const data=JSON.parse(values[op==='panel_command'?0:1]);
  const now=Date.now()/1000;
  if(!session||!subject||claims.sub!==subject||claims.session_id!==session||
    claims.iss!=='https://'+project+'.supabase.co/auth/v1'||claims.aud!=='authenticated'||
    claims.role!=='authenticated'||claims.aal!=='aal2'||!Number.isSafeInteger(claims.exp)||claims.exp<=now||
    !claims.amr.some(p=>p.method==='totp'&&Number.isSafeInteger(p.timestamp)&&p.timestamp>=1e9&&p.timestamp<=now&&
      (op==='panel_command'||p.timestamp>now-300))||
    (op==='panel_command'?data.actor!==subject||data.sessionProof!==hash(session):data.subject!==subject))throw Error();
  return {session:hash(session)};
}

async function receipt(response,url,scope,nonce,signal){
  if(response.url!==url||response.status!==200||response.redirected||response.headers.has('location')||
    response.headers.has('preference-applied')||response.headers.get('content-type')?.split(';')[0]!=='application/json'){
    await response.body?.cancel();
    throw Error();
  }
  let size=0;
  const chunks=[];
  for await(const part of response.body){
    size+=part.length;
    if(size>1049600||signal.aborted)throw Error();
    chunks.push(part);
  }
  const doc=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks)));
  if(signal.aborted||doc?.nonce!==nonce||doc.scope!==scope||doc.version!==version||
    Object.keys(doc).length!==4||!Object.hasOwn(doc,'value'))throw Error();
  return doc.value;
}

export function database(env,scope){
  const {CERT_HTTPS_KEY:key,CERT_DB_WITNESS:target,CERT_AUTH_PUBLICABLE:apikey}=env;
  if((!Object.hasOwn(grants,scope)&&!['routine','night','observe_operator','observe_verifier'].includes(scope))||scope!==env.CERT_SERVICE||env.CERT_VERSION!==version||
    !hex(key)||!hex(target)||key===target||typeof apikey!=='string'||hash(apikey)!==certificationTarget.keyPin||
    Object.keys(env).some(k=>!['CERT_DB_WITNESS','CERT_HTTPS_KEY'].includes(k)&&
      /^(?:CERT_HYPERDRIVE|HYPERDRIVE|CERT_DB_|CERT_HTTPS_|DATABASE_URL|SUPABASE_|PG(?:HOST|USER|PORT|DATABASE|PASSWORD|SSL))/.test(k)))
    throw Error('Cliente no configurado');
  const statements=new Map((grants[scope]??[]).map(fn=>{
    const op=fn.split('(')[0];
    return [`SELECT catalogo_privado.${op}(${args[op]}) AS value`,op];
  }));
  const url=endpoint+scope;
  async function run(op,values,ctx){
    try{
      const nonce=randomUUID();
      const body=JSON.stringify({version,target,scope,op,args:values,nonce,iat:Math.floor(Date.now()/1000),
        ...sessionFor(op,values,ctx)});
      if(Buffer.byteLength(body)>65536)throw Error();
      const signature=createHmac('sha256',Buffer.from(key,'hex')).update('sm-https-008-v1\n'+body).digest('hex');
      const signal=AbortSignal.timeout(6500);
      const response=await fetch(url,{method:'POST',redirect:'error',credentials:'omit',cache:'no-store',signal,
        headers:{apikey,'Content-Type':'application/json','Content-Profile':'public',Accept:'application/json',
          ...ctx&&{Authorization:'Bearer '+ctx.token}},body:JSON.stringify({body,signature})});
      return await receipt(response,url,scope,nonce,signal);
    }catch{throw Error('Operación privada sin confirmar');}
  }
  return {project,version,...scope==='routine'&&{step:(op,args)=>run(op,[args])},...scope.startsWith('observe_')&&{async observe(args){const cut=await run('observe',args);return {cut,https:new URL(url).protocol==='https:'};}},...scope==='night'&&{
    read:pin=>run('read',[pin]),
    propose:(pin,raw,proofs)=>run('propose',[pin,raw,proofs])
  },async ready(){
    if(await run('ready',[])!==true)throw Error('Sin disponibilidad');
    return version;
  },async query(statement,values,ctx){
    const op=statements.get(statement);
    if(!op||!Array.isArray(values))throw Error('Operación excluida');
    return {rows:[{value:await run(op,values,ctx)}]};
  }};
}
