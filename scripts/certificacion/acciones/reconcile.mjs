import {IssuanceWait} from './release-read.mjs';
// Exclusivo del diario privado. El mandato conserva el plazo y fase vencidos.
import {check,revision,whole} from './contrato.mjs';
import {digest,groups} from './delivery.mjs';
import {currentHead,stored} from './packet.mjs';

// Única transición heredada de v11. Las entregas siguientes nunca la usan.
const merge50='6bfc11f9fe5cf3c9854e5714272dd1986b9a63bc';
const tree50='2c9fd25a1926bf337fabf1a449b5c6473ef25a90';
const merge49='b94adbfde7cd99354dfc07f8d6d7bc0f09d23df0';
export function mandateKey(env,sha){
  if(env.CONTINUE_SHA===undefined)return 'recovery:'+sha;
  check(sha===merge50&&env.CONTINUE_SHA===sha&&env.RECOVER_SHA===sha);
  return 'continuation:'+sha;
}

const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
export async function sealEvidence(tx,env,s){
  const {sha,tree,before,target,proof}=s;
  const old=await tx.get('recovery:'+sha),last=await tx.get('continuation:'+sha);
  const cut=await tx.get('checked'),p=await tx.get('pending'),c=await tx.get('closing');
  const version=env.CONTINUE_GATEWAY_VERSION;
  const profile=await tx.get('profile'),ready=await tx.get('ready');
  if(!profile||!cut||cut!==profile.CUT_SHA256||ready?.sha!==merge49||ready.target!==target||
    ready.tree!=='43b1f70c3a738d21048964e04cbfbebc666cee64')return false;
  const modules=JSON.parse(profile.CUT).modules;
  for(const [group,names] of Object.entries(groups)){
    if(!names.length)continue;
    const receipt=await tx.get('receipt-'+group);
    if(!receipt||names.some(name=>!same(modules[name],receipt[name])))return false;
  }
  return sha===merge50&&tree===tree50&&before===merge49&&target==='certification'&&
    env.BRANCH==='develop'&&env.TARGET===target&&env.SEAL_SHA===sha&&env.CONTINUE_SHA===sha&&env.RECOVER_SHA===sha&&
    typeof version==='string'&&/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(version)&&
    (await tx.get('receipt-flows'))?.['routine-gateway']?.version===version&&
    s.run==='52914475926'&&proof.run==='52914476092'&&proof.event==='push'&&s.parent===merge49&&
    old?.cut===cut&&last?.cut===cut&&same(old.original,s)&&same(last.original,s)&&
    ['preflight','promote'].includes(old.phase)&&last.phase==='continue'&&
    Number.isSafeInteger(old.claimed)&&old.claimed>=s.until&&old.until===old.claimed+135000&&
    Number.isSafeInteger(last.claimed)&&last.claimed>old.until&&last.until===last.claimed+135000&&Date.now()>last.until&&
    p?.sent===null&&p.sha===sha&&p.tree===tree&&p.component==='flows'&&same(p.done,['flows'])&&
    c?.sha===sha&&c.tree===tree&&c.target===target&&c.cut===cut&&same(c.parts,p.done)&&same(c.proof,proof)&&
    await tx.get('loading')==='seal'&&await tx.get('head')===before&&same(await tx.get('staging'),s);
}

// v16 no distinguía un 403 sin datos de cuota de una validación fallida.
// Solo ese corte documentado admite contraste adicional por árbol explícito.
// En adelante solo admitimos estados HTTP tipados, nunca un veto de contenido.
function recheck(stop,s,env){
  if(stop?.phase!=='promote'||stop.retry!==false||!Number.isSafeInteger(stop.at)||
    stop.at<s.until-135000||stop.at>=s.until||env.RECHECK_TREE!==s.tree)return false;
  if(stop.format===2&&['github-403','github-429','github-503','github-forbidden'].includes(stop.category)&&Object.hasOwn(stop,'notBefore'))
    return Number.isSafeInteger(stop.notBefore)&&stop.notBefore>=stop.at+61000&&Date.now()>=stop.notBefore;
  // Resolución del corte de métricas de v16: un segundo más los 6 s del GET.
  const start=Date.parse('2026-12-31T18:07:05Z');
  return stop.at>=start&&stop.at<start+7000&&Object.keys(stop).length===4&&
    !Object.hasOwn(stop,'format')&&['validation','github-403'].includes(stop.category)&&!Object.hasOwn(stop,'notBefore')&&
    s.sha==='22cf3f0177edb3baf8f15922968512f195ae8643'&&s.tree==='50d2c831ce5ec084c373813e1b437196b7aa3bce'&&
    s.parent===s.before&&s.before==='645d08cc40be2e987e74387beb82fe95dcc64f4a'&&
    s.run==='53012286749'&&s.proof?.run==='53012286738'&&s.proof.event==='push';
}

// El mandato inicial permanece inmutable. Solo se abre una ventana de
// lectura tras acreditar la parada previa, nunca desde una reserva.
export async function activeMandate(tx,env,sha){
  const original=await tx.get(mandateKey(env,sha));
  if(original?.phase==='flows')check(env.STAGED_TREE===original.original.tree&&env.STAGED_GATEWAY_VERSION===original.version&&
    Number.isSafeInteger(original.attempt)&&original.attempt>0&&env.RECHECK_TREE===undefined&&env.CONTINUE_SHA===undefined);
  const round=await tx.get('round:'+sha);
  if(round===undefined)return original;
  check(original&&Number.isInteger(round)&&round>=1&&round<=3&&env.RECHECK_TREE===original.original.tree);
  const window=await tx.get('window:'+sha+':'+round);
  check(window?.round===round&&window.cut===original.cut&&same(window.original,original.original));
  return window;
}

async function nextWindow(tx,s,env){
  const {sha}=s,m=await activeMandate(tx,env,sha),round=m?.round??0;
  if(!m||round>=3||m.phase!=='promote'||!same(m.original,s)||m.cut!==await tx.get('checked')||
    !Number.isSafeInteger(m.claimed)||m.claimed<s.until||m.until!==m.claimed+135000||Date.now()<=m.until||
    await tx.get('deferred:'+sha)!==undefined||await tx.get('read-wait:continue:'+sha)!==undefined||
    await tx.get('continuation:'+sha)!==undefined||await tx.get('confirmation:'+sha)!==undefined)return;
  const stop=await tx.get('read-stop:continue:'+sha+(round?':'+round:''));
  if(stop?.phase!=='continue'||stop.retry!==false||!Number.isSafeInteger(stop.at)||
    stop.at<m.claimed||stop.at>=m.until||!['github-forbidden','github-403','github-429','github-503'].includes(stop.category))return;
  if(stop.format===3){
    if(stop.cut!==m.cut||stop.round!==round||!Number.isSafeInteger(stop.notBefore)||
      stop.notBefore<stop.at+180000||Date.now()<stop.notBefore)return;
  }else{
    // v19 acredita fase y HTTP, no la URI. No generalizar esa evidencia.
    const start=Date.parse('2027-01-01T01:27:37Z');
    if(round||Object.keys(stop).length!==4||!['github-forbidden','github-403'].includes(stop.category)||
      sha!=='d03048a5c515b2dab5832f9082e42d4c14424f3a'||s.tree!=='2a6d7822b92c620e1a6fa81aae8a188a03dcd04a'||
      s.before!=='22cf3f0177edb3baf8f15922968512f195ae8643'||s.parent!==s.before||
      m.claimed<start||m.claimed>=start+5000||stop.at<start+5000||stop.at>=start+12000||
      Date.now()<stop.at+180000)return;
  }
  return round+1;
}

async function state(tx,sha,tree,continuing,version,env){
  const s=await tx.get('staging'),meta=await tx.get('package');
  if((s??meta)?.sha!==sha||(s??meta)?.tree!==tree)return 'unknown';
  if(env.SEAL_SHA!==undefined){
    if(!s||await tx.get('phase')!==undefined||await tx.get('confirmation:'+sha)!==undefined||
      await tx.get('final-stop:'+sha)!==undefined||await tx.get('final-wait:'+sha)!==undefined||
      !await sealEvidence(tx,env,s))return 'held';
    return 'seal';
  }
  if(await tx.get('pending')!==undefined||await tx.get('closing')!==undefined)return 'reserved';
  if(!s)return 'deposit';
  if(await tx.get('phase')!==undefined||Date.now()<s.until)return 'waiting';
  if(await tx.get('normal-wait:'+sha)!==undefined)return 'held';
  const stop=await tx.get('read-stop:promote:'+sha);
  if(stop!==undefined||env.RECHECK_TREE!==undefined){
    if(continuing||!recheck(stop,s,env)||
      await tx.get('read-wait:promote:'+sha)!==undefined)return 'held';
    const loading=await tx.get('loading');
    if(loading==='continue')return await nextWindow(tx,s,env)?'reread':'held';
    if(loading!=='promote')return 'held';
  }
  if(continuing){
    if(typeof version!=='string'||!/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(version)||
      (await tx.get('receipt-flows'))?.['routine-gateway']?.version!==version)return 'held';
    const old=await tx.get('recovery:'+sha);
    if(!old||sha!==merge50||tree!==tree50||s.before!==merge49||s.parent!==merge49||
      s.run!=='52914475926'||s.proof?.run!=='52914476092'||s.proof.event!=='push'||
      JSON.stringify(old.original)!==JSON.stringify(s)||!['preflight','promote'].includes(old.phase)||
      !Number.isSafeInteger(old.claimed)||old.claimed<s.until||old.until!==old.claimed+135000||
      Date.now()<=old.until||await tx.get('loading')!=='continue'||await tx.get('checked')!==old.cut||
      await tx.get('continuation:'+sha)!==undefined||await tx.get('deferred:'+sha)!==undefined||
      await tx.get('read-stop:continue:'+sha)!==undefined)return 'held';
    return 'continue';
  }
  if(await tx.get('recovery:'+sha)!==undefined)return 'held';
  const loading=await tx.get('loading');
  if(!['preflight','promote'].includes(loading))return 'incomplete';
  for(const k of Object.keys(groups).filter(k=>groups[k].length))if(!await tx.get('receipt-'+k))return 'incomplete';
  return loading;
}


// Un GET por turno del reloj. El marcador de lectura no reclama el mandato.
async function available(storage,sha,read){
  const key='probe:'+sha,now=Date.now();
  const admitted=await storage.transaction(async tx=>{
    const prior=await tx.get(key);
    if(prior!==undefined&&(!Number.isSafeInteger(prior)||now<prior))return false;
    await tx.put(key,now+180000);
    return true;
  });
  if(!admitted)return false;
  let wait;
  try{
    const head=await currentHead(async(url,options)=>{
      const r=await read(url,options).catch(error=>{
        if(error instanceof IssuanceWait)wait=error.until;
        throw error;
      });
      if([403,429,503].includes(r.status)){
        wait=Math.max(now+180000,Date.now()+Number(r.headers.get('retry-after')??0)*1000,
          Number(r.headers.get('x-ratelimit-reset')??0)*1000+1000);
      }
      return r;
    });
    if(head===sha)return true;
  }catch(error){
    if(error?.name==='TimeoutError')return false;
    if(Number.isSafeInteger(wait)){
      await storage.put(key,wait);
      return false;
    }
  }
  // Una rama distinta o evidencia inválida requieren conciliación.
  await storage.put(key,'held');
  return false;
}

// Solo si el operador fijó exactamente el SHA. Una única continuación de
// lecturas tras caducar el intento, sin regresar a ninguna fase de carga.
export async function reconcile(storage,env,read=fetch){
  const sha=env.RECOVER_SHA;
  check(env.BRANCH==='develop'&&env.TARGET==='certification'&&revision(sha));
  const s=await storage.get('staging');
  if(s?.sha!==sha||await storage.getAlarm()!==null)return;
  const key=mandateKey(env,sha),continuing=env.CONTINUE_SHA!==undefined;
  const phase=await storage.transaction(tx=>state(tx,sha,s.tree,continuing,env.CONTINUE_GATEWAY_VERSION,env));
  if(!['preflight','promote','continue','seal','reread'].includes(phase))return;
  if(env.RECHECK_TREE!==undefined&&(!['promote','reread'].includes(phase)||!await available(storage,sha,read)))return;
  const {run,until,parent,proof,...release}=s;
  const meta=await storage.get('package'),ready=await storage.get('ready');
  check(whole(run)&&revision(parent)&&revision(s.tree)&&Number.isSafeInteger(until)&&until>0&&until<=Date.now()&&
    ready?.sha===s.before&&ready.target===env.TARGET&&revision(ready.tree)&&/^[a-f0-9]{64}$/.test(ready.cut)&&
    release.target===env.TARGET&&meta.sha===sha&&meta.tree===s.tree&&meta.before===parent&&
    proof.hash===meta.hash&&proof.run===meta.run&&proof.event===meta.event);
  const packet=await stored(storage,meta);
  check(packet.sha===sha&&packet.tree===s.tree&&packet.run===meta.run&&packet.before===parent);
  const {prior,schema,account}=await storage.get('returns'),modules={};
  for(const [k,names] of Object.entries(groups)){
    if(!names.length)continue;
    const receipt=await storage.get('receipt-'+k);
    check(Object.keys(receipt).length===names.length);
    for(const name of names){
      const item=receipt[name],base=prior[k][name];
      check(item.worker===base.worker&&item.previous===base.previous&&item.sha256===base.sha256&&
        item.sha256===packet.modules[name].sha256&&(item.previous!==item.version)===base.changed);
      modules[name]=item;
    }
  }
  const raw=JSON.stringify({...release,account,schema,modules}),cut=await digest(raw);
  if(continuing){
    check(modules['routine-gateway'].version===env.CONTINUE_GATEWAY_VERSION&&ready.tree==='43b1f70c3a738d21048964e04cbfbebc666cee64'&&
      Object.entries(modules).every(([name,m])=>(m.previous!==m.version)===(name==='routine-gateway')));
  }
  return storage.transaction(async tx=>{
    const profile=await tx.get('profile');
    if(await state(tx,sha,s.tree,continuing,env.CONTINUE_GATEWAY_VERSION,env)!==phase)return;
    check(await tx.get('head')===s.before&&JSON.stringify(await tx.get('staging'))===JSON.stringify(s)&&
      profile.CUT===raw&&profile.CUT_SHA256===cut&&
      (phase!=='preflight'?await tx.get('checked')===cut:await tx.get('checked')===undefined));
    const claimed=Date.now();
    if(phase==='seal'){
      // Lectura final exclusivamente. Sin acceso a verify, continue o reserve.
      await tx.put('confirmation:'+sha,{cut,claimed,until:claimed+135000});
      await tx.put('phase','confirm');
      await tx.setAlarm(claimed+1000);
      return true;
    }
    if(phase==='reread'){
      const round=await nextWindow(tx,s,env);
      check(round&&await tx.get('window:'+sha+':'+round)===undefined);
      await tx.put('window:'+sha+':'+round,{original:s,phase:'promote',cut,claimed,round,until:claimed+135000});
      await tx.put('round:'+sha,round);
    }else await tx.put(key,{original:s,phase,cut,claimed,until:claimed+135000});
    await tx.put('phase','verify');
    await tx.setAlarm(claimed+1000);
    return true;
  });
}
