// Adaptador Pro. Cada instancia recibe exclusivamente su propia clave de servicio.
import {createHash,createHmac,randomUUID} from 'node:crypto';
import {productionTarget as target} from '../../../admin/cloudflare/targets.mjs';
import {check,json} from './contrato.mjs';
import {stations} from './routine.mjs';

const hash=s=>createHash('sha256').update(s).digest('hex');
const origin='https://'+target.project+'.supabase.co';
const version='20261229032727';
const hex=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
export function defaults(station){
  check(stations.includes(station));
  return {minute:station==='FG3'?360:0,days:station==='FG1'?[7]:[1,2,3,4,5,6,7],lastSunday:station==='FG1',paused:false};
}
export async function production(env,scope,op,args,context){
  const {PRO_PUBLICABLE:apikey,PRO_HTTPS_KEY:key,PRO_WITNESS:witness}=env;
  check(env.PRO_SCOPE===scope&&['panel','routine'].includes(scope)&&hex(key)&&hex(witness)&&witness!==key&&
    hash(apikey)===target.keyPin&&!Object.keys(env).some(k=>k.startsWith('CERT_')));
  const packet={version,target:witness,scope,op,args,nonce:randomUUID(),iat:Math.floor(Date.now()/1000)};
  const headers={apikey,'Content-Type':'application/json','Content-Profile':'public',Accept:'application/json'};
  if(scope==='panel'){
    check(op==='panel_command'&&args.length===2&&hex(args[1]));
    const item=JSON.parse(args[0]);
    const {token,subject,session}=context;
    const claims=JSON.parse(Buffer.from(token.split('.')[1],'base64url'));
    check(subject&&session&&claims.sub===subject&&claims.session_id===session&&claims.iss===origin+'/auth/v1'&&
      claims.aud==='authenticated'&&claims.role==='authenticated'&&claims.exp>packet.iat&&claims.aal==='aal2'&&
      claims.amr.some(p=>p.method==='totp'&&Number.isSafeInteger(p.timestamp)&&p.timestamp>1e9&&p.timestamp<=packet.iat)&&
      item.project===target.project&&item.actor===subject&&item.sessionProof===hash(session)&&
      (item.operation==='identity'||item.operation==='manage'&&item.args.action==='overview'||
        item.operation==='settings'&&['run','schedule'].includes(item.args.action)&&stations.includes(item.args.station)));
    headers.Authorization='Bearer '+token;
    packet.session=hash(session);
  }else check(!context&&args.length===1&&['poll','take','finish','watch','park'].includes(op)&&stations.includes(args[0].station));
  const body=JSON.stringify(packet);
  check(Buffer.byteLength(body)<=65536);
  const signature=createHmac('sha256',Buffer.from(key,'hex')).update('sm-https-008-v1\n'+body).digest('hex');
  const url=origin+'/rest/v1/rpc/sm_'+scope;
  const response=await fetch(url,{method:'POST',redirect:'error',cache:'no-store',credentials:'omit',headers,
    signal:AbortSignal.timeout(6500),body:JSON.stringify({body,signature})});
  check(response.url===url&&!response.headers.has('location')&&!response.headers.has('preference-applied')
    &&response.headers.get('content-type')?.split(';')[0]==='application/json');
  const answer=await json(response,1049600);
  check(answer.nonce===packet.nonce&&answer.scope===scope&&answer.version===version&&
    Object.hasOwn(answer,'value')&&Object.keys(answer).length===4);
  return answer.value;
}
