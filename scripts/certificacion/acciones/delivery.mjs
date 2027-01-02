import {createHmac,randomUUID} from 'node:crypto';
// Solo versiones inmutables ya preparadas al 0 %. Ningún cuerpo ni URL
// proviene de la llamada de Release. El diario fija el corte tras la preparación privada.
import {Buffer} from 'node:buffer';
import {certificationTarget} from '../../../admin/cloudflare/targets.mjs';
import {check,exact,json,revision} from './contrato.mjs';

export const groups={database:[],services:['panel','site'],flows:['public-source','routine-gateway','dispatch'],admin:['admin']};
export const script=name=>name==='admin'?'studiamatch-admin-certificacion':'studiamatch-cert-'+name;
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
export const workerId=x=>typeof x==='string'&&/^[a-f0-9]{32}$/.test(x);
const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(x);
export const digest=async data=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',
  typeof data==='string'?new TextEncoder().encode(data):data)),x=>x.toString(16).padStart(2,'0')).join('');
export const settings=v=>JSON.stringify([v.compatibility_date,v.compatibility_flags,v.migration_tag??null,
  [...v.bindings].sort((a,b)=>a.name<b.name?-1:a.name>b.name?1:0).map(b=>Object.entries(b).sort(([a],[b])=>a<b?-1:a>b?1:0))]);

// Solo al comparar la versión nueva aún sin tráfico. Nunca se envía esta
// proyección al proveedor. La política anclada incluye el namespace exacto.
export function phaseVersion(name,v,candidate=false){
  if(name!=='admin')return v;
  const tag='admin-sessions-v1';
  if(candidate&&!Object.hasOwn(v,'migration_tag'))return {...v,migration_tag:tag};
  check(v.migration_tag===tag);
  return v;
}
export async function policyPin(name,v){
  const bindings=v.bindings.map(b=>name==='routine-gateway'&&b.name==='COMMIT'?{...b,text:'HEAD'}:b);
  return digest(settings({...v,bindings}));
}

export function scope(env,profile){
  exact(profile,['CUT','CUT_SHA256']);
  const p=JSON.parse(profile.CUT);
  check(p.account===env.ACCOUNT&&Object.hasOwn(groups,env.COMPONENT));
  const ids=JSON.parse(env.WORKERS);
  for(const name of groups[env.COMPONENT])check(p.modules[name].worker===ids[name]);
  return {...env,...profile};
}
function contract(component,env){
  check(Object.hasOwn(groups,component)&&env.COMPONENT===component);
  async function profile(request){
    check(typeof env.CUT==='string'&&hex(env.CUT_SHA256)&&await digest(env.CUT)===env.CUT_SHA256);
    const p=JSON.parse(env.CUT);
    exact(p,['sha','tree','before','account','target','modules','schema']);
    check(p.target==='certification'&&revision(p.sha)&&revision(p.tree)&&revision(p.before)&&p.before!==p.sha&&
      typeof p.account==='string'&&/^[a-f0-9]{32}$/.test(p.account));
    const all=Object.values(groups).flat();
    exact(p.modules,all);
    for(const field of ['worker','version','previous']){
      const ids=all.map(k=>p.modules[k][field]);
      check(ids.every(field==='worker'?workerId:uuid)&&new Set(ids).size===ids.length);
    }
    if(request!==undefined){
      exact(request,['component','target','before','sha','tree']);
      check(request.component===component&&['sha','tree','target','before'].every(k=>request[k]===p[k]));
    }
    return p;
  }
  return profile;
}

export async function metadata(env,send=fetch){
  check(env.COMPONENT==='database'&&!env.EDITOR&&!env.CF_READ_TOKEN&&!env.CF_DELIVERY_TOKEN&&!env.CF_STAGE_TOKEN&&hex(env.RELEASE_KEY)&&
    hex(env.RELEASE_WITNESS)&&env.RELEASE_KEY!==env.RELEASE_WITNESS&&
    await digest(env.CERT_AUTH_PUBLICABLE)===certificationTarget.keyPin);
  const nonce=randomUUID(),version='20270101190021';
  const body=JSON.stringify({version:'20261229032727',target:env.RELEASE_WITNESS,scope:'release',op:'ready',
    args:[],nonce,iat:Math.floor(Date.now()/1000)});
  const signature=createHmac('sha256',Buffer.from(env.RELEASE_KEY,'hex')).update('sm-https-008-v1\n'+body).digest('hex');
  const url='https://'+certificationTarget.project+'.supabase.co/rest/v1/rpc/sm_release';
  const r=await send(url,{method:'POST',headers:{apikey:env.CERT_AUTH_PUBLICABLE,'Content-Type':'application/json'},
    body:JSON.stringify({body,signature}),cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(6000)});
  check(r.url===url&&!r.redirected&&!r.headers.has('preference-applied'));
  const data=await json(r,512);
  exact(data,['version','nonce','inventory']);
  check(data.nonce===nonce&&data.version===version&&data.inventory==='b67aa51fd2b3307501139afbb7261be5334b93807d7f76f05f0606e90c745eea');
  return {account:env.ACCOUNT,schema:{version,count:21,project:await digest(certificationTarget.project),
    inventory:data.inventory,observation:await digest(JSON.stringify(data))}};
}

export function databaseReader(env,send=fetch){
  const profile=contract('database',env);
  async function database(p){
    const key=env.CERT_AUTH_PUBLICABLE;
    check(!env.CF_DELIVERY_TOKEN&&typeof key==='string'&&await digest(key)===certificationTarget.keyPin);
    check(p.schema.version==='20270101190021'&&p.schema.inventory==='b67aa51fd2b3307501139afbb7261be5334b93807d7f76f05f0606e90c745eea'&&
      p.schema.project===await digest(certificationTarget.project)&&p.schema.count===21&&hex(p.schema.observation));
    const url='https://'+certificationTarget.project+'.supabase.co/rest/v1/studiamatch_esquema_certificacion?select=version&limit=2';
    for(let i=0;i<2;i++){
      const r=await send(url,{method:'GET',redirect:'error',credentials:'omit',cache:'no-store',
        headers:{apikey:key,Prefer:'count=exact'},signal:AbortSignal.timeout(4000)});
      check(r.url===url&&r.headers.get('content-range')==='0-0/1');
      const rows=await json(r,256);
      check(Array.isArray(rows)&&rows.length===1&&rows[0].version===p.schema.version);
    }
  }
  async function verify(request){
    const p=await profile(request);
    await database(p);
    const live=await metadata(env,send);
    check(live.schema.inventory===p.schema.inventory);
    return {component:'database',target:p.target,sha:p.sha,tree:p.tree,cut:env.CUT_SHA256};
  }
  return {preflight:verify,effective:()=>verify()};
}

export function delivery(component,env,send=fetch){
  const activating=env.ACT==='activate';
  const token=activating?env.EDITOR:env.CF_READ_TOKEN;
  check(component!=='database'&&!env.CF_DELIVERY_TOKEN&&!env.CF_STAGE_TOKEN&&
    (activating?!env.CF_READ_TOKEN:!env.EDITOR&&!env.ACT)&&typeof token==='string'&&token.length>0);
  const profile=contract(component,env);
  async function api(p,path,body){
    check(!body||activating);
    const url='https://api.cloudflare.com/client/v4/accounts/'+p.account+'/workers/'+path;
    const res=await send(url,{method:body?'POST':'GET',redirect:'error',credentials:'omit',cache:'no-store',
      signal:AbortSignal.timeout(10000),headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
      body:body&&JSON.stringify(body)});
    check(res.url===url&&!res.redirected);
    const data=await json(res,6500000);
    check(data.success===true&&data.errors?.length===0&&data.result);
    return data.result;
  }
  async function current(p,name,id){
    const d=await api(p,'scripts/'+script(name)+'/deployments');
    const active=d.deployments[0];
    check(uuid(active.id)&&active.versions.length===1&&active.versions[0].percentage===100&&active.versions[0].version_id===id);
  }
  async function detail(p,name,candidate){
    const item=p.modules[name];
    const v=phaseVersion(name,await api(p,'workers/'+item.worker+'/versions/'+item.version+'?include=modules'),candidate);
    check(v.id===item.version&&(v.worker_id??item.worker)===item.worker&&(v.account_id??p.account)===p.account&&
      v.modules.length===1&&v.main_module===name+'.mjs'&&Array.isArray(v.compatibility_flags)&&v.compatibility_flags.includes('fetch_redirect_error')&&v.compatibility_date==='2026-10-19');
    const m=v.modules[0];
    check(m.name===v.main_module&&m.content_type==='application/javascript+module'&&
      await digest(Buffer.from(m.content_base64,'base64'))===item.sha256);
    check(await digest(settings(v))===item.settings&&await policyPin(name,v)===JSON.parse(env.POLICIES)[name]);
    return v;
  }
  async function inspect(p,name){
    const item=p.modules[name];
    check((name!=='routine-gateway'||item.previous!==item.version)&&hex(item.sha256)&&hex(item.settings));
    const worker=await api(p,'workers/'+item.worker);
    check(worker.id===item.worker&&worker.name===script(name)&&worker.subdomain.previews_enabled===false&&
      (worker.account_id??p.account)===p.account);
    const v=await detail(p,name,item.version!==item.previous);
    const bindings=new Map(v.bindings.map(b=>[b.name,b]));
    check(bindings.size===v.bindings.length&&v.bindings.every(b=>(b.account_id??p.account)===p.account&&
      !b.name.startsWith('PRO_')&&b.name!=='PRODUCTION'&&!['CF_DELIVERY_TOKEN','CF_STAGE_TOKEN','CF_READ_TOKEN','EDITOR','CHANNEL'].includes(b.name)&&!b.name.startsWith('CHANNEL_')&&
      (b.type!=='secret_text'||(!('text' in b)&&!('value' in b)))));
    const link=(key,service)=>check(bindings.get(key)?.type==='service'&&bindings.get(key).service===service&&
      (bindings.get(key).environment??'production')==='production'&&!bindings.get(key).entrypoint);
    const text=(key,value)=>check(bindings.get(key)?.type==='plain_text'&&bindings.get(key).text===value);
    const engine=bindings.get('CERT_ENGINE');
    if(engine)check(['routine-gateway','dispatch'].includes(name)&&engine.type==='service'&&
      engine.entrypoint==='Engine'&&engine.service===script('custody')&&(engine.environment??'production')==='production');
    if(name==='admin'){
      link('CERT_PANEL',script('panel'));link('CERT_ENROL',script('enrol'));
      link('ADMIN_QUOTA','studiamatch-admin-quota-certificacion');
      const ns=bindings.get('ADMIN_SESSIONS');
      check(ns?.type==='durable_object_namespace'&&ns.class_name==='AdminSession'&&ns.namespace_id);
      text('CERT_PANEL_VERSION','20261229032727');
      text('SUPABASE_FREE_URL','https://'+certificationTarget.project+'.supabase.co');
      text('SUPABASE_FREE_PUBLISHABLE_KEY_SHA256',certificationTarget.keyPin);
      for(const key of ['ADMIN_RPC_SIGNING_SECRET','ADMIN_SESSION_SECRET','ADMIN_QUOTA_SECRET'])
        check(bindings.get(key)?.type==='secret_text');
    }else if(name==='public-source'){
      check(bindings.get('PERMITTED_URLS')?.type==='plain_text');
    }else{
      const flow=groups.flows.includes(name);
      text('CERT_SERVICE',flow?'routine':name);text('CERT_VERSION','20261229032727');
      check(bindings.get('CERT_HTTPS_KEY')?.type==='secret_text'&&hex(bindings.get('CERT_DB_WITNESS')?.text)&&
        await digest(bindings.get('CERT_AUTH_PUBLICABLE')?.text)===certificationTarget.keyPin);
      if(flow){
        check(bindings.get('PUBLIC_ORIGINS')?.type==='plain_text');
        text('BRANCH','develop');link('PUBLIC_SOURCE',script('public-source'));
        if(name==='routine-gateway')text('COMMIT',p.sha);
      }
    }
    await current(p,name,item.previous);
  }
  async function verify(request,initial){
    const p=await profile(request);
    // Admin materializa la etiqueta al desplegar. Releer incluso en cortes sin cambios.
    for(const name of groups[component]){
      if(initial)await inspect(p,name);
      else{
        await current(p,name,p.modules[name].version);
        if(name==='admin')await detail(p,name,false);
      }
    }
    return {...component==='flows'?{gatewaySha:p.sha}:{},component,target:p.target,sha:p.sha,tree:p.tree,cut:env.CUT_SHA256};
  }
  const read={preflight:r=>verify(r,true),effective:()=>verify(undefined,false)};
  if(!activating)return read;
  return {async publish(request,pin,until){
    check(request!==undefined&&pin===env.CUT_SHA256);
    const p=await profile(request);
    for(const name of groups[component]){
      const item=p.modules[name];
      await current(p,name,item.previous);
      if(item.version===item.previous)continue;
      check(Date.now()<until);
      const d=await api(p,'scripts/'+script(name)+'/deployments',{
        strategy:'percentage',versions:[{version_id:item.version,percentage:100}]
      });
      check(uuid(d.id));
    }
  }};
}
