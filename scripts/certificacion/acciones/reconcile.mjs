// Exclusivo del diario privado. El mandato conserva el plazo y fase vencidos.
import {check,revision,whole} from './contrato.mjs';
import {digest,groups} from './delivery.mjs';
import {stored} from './packet.mjs';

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
  if(await tx.get('read-stop:promote:'+sha)!==undefined||await tx.get('normal-wait:'+sha)!==undefined)return 'held';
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


// Solo si el operador fijó exactamente el SHA. Una única continuación de
// lecturas tras caducar el intento, sin regresar a ninguna fase de carga.
export async function reconcile(storage,env){
  const sha=env.RECOVER_SHA;
  check(env.BRANCH==='develop'&&env.TARGET==='certification'&&revision(sha));
  const s=await storage.get('staging');
  if(s?.sha!==sha||await storage.getAlarm()!==null)return;
  const key=mandateKey(env,sha),continuing=env.CONTINUE_SHA!==undefined;
  const phase=await storage.transaction(tx=>state(tx,sha,s.tree,continuing,env.CONTINUE_GATEWAY_VERSION,env));
  if(!['preflight','promote','continue','seal'].includes(phase))return;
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
    await tx.put(key,{original:s,phase,cut,claimed,until:claimed+135000});
    await tx.put('phase','verify');
    await tx.setAlarm(claimed+1000);
    return true;
  });
}
