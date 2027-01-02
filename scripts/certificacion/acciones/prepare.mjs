import {activeMandate,sealEvidence} from './reconcile.mjs';
import {check} from './contrato.mjs';
import {groups,digest} from './delivery.mjs';
import {verified} from './receiver.mjs';
import {components} from './promotion.mjs';
import {stored,packet,provenance,currentHead} from './packet.mjs';

const names=['services','flows','admin'];
const group=(packet,k)=>Object.fromEntries(groups[k].map(n=>[n,packet.modules[n]]));

export async function queue(storage,phase){
  await storage.put('phase',phase);
  await storage.setAlarm(Date.now()+1000);
}

// El cron valida el corte e inventaría los seis retornos. Todavía no hay envíos.
export async function prepare(storage,env,release,packet,changes){
  const {schema,account}=await env.DATABASE.observe();
  const prior={};
  for(const k of names){
    const records=await env[k.toUpperCase()].inspect(release,group(packet,k));
    for(const n of groups[k])check(!records[n].changed||changes.includes(k));
    prior[k]=records;
  }
  await storage.put('returns',{prior,schema,account});
  await queue(storage,'services');
}

// Cada alarma consume su fase antes de la primera llamada. Una respuesta dudosa
// no crea otra alarma. El siguiente cron tampoco recupera un corte reservado.
export async function advance(storage,env,read,promote,grant){
  const phase=await storage.transaction(async tx=>{
    const next=await tx.get('phase');
    if(!next)return;
    const sha=(await tx.get('staging'))?.sha;
    if(['close','seal','confirm'].includes(next)&&Date.now()<(await tx.get('final-wait:'+sha)??0))return;
    if(next==='confirm'){
      if(!await tx.get('confirmation:'+sha)||!await sealEvidence(tx,env,await tx.get('staging')))return;
      await tx.delete('phase');
      return next;
    }
    if(env.SEAL_SHA!==undefined)return;
    if(['verify','continue','seal'].includes(next)){
      if(!sha||env.RECOVER_SHA!==sha||!await activeMandate(tx,env,sha)||
        Date.now()<(await tx.get('deferred:'+sha)??0))return;
    }else if(env.BRANCH==='develop'){
      if(env.RECOVER_SHA!==undefined||env.CONTINUE_SHA!==undefined)return;
      if(Date.now()<(await tx.get('normal-wait:'+sha)??0))return;
    }
    check(Boolean(await tx.get('pending'))===(next==='close'||next==='seal'));
    await tx.delete('phase');
    await tx.put('loading',next);
    return next;
  });
  if(!phase)return;
  const stage=await storage.get('staging');
  const {run,until:originalUntil,parent,proof,...release}=stage;
  if(phase==='confirm'){
    const record=await storage.get('confirmation:'+stage.sha);
    check(record.cut===await storage.get('checked')&&record.until===record.claimed+135000&&Date.now()<record.until);
    return close(storage,env,release,read,phase,record.until);
  }
  const recovering=['verify','continue','seal'].includes(phase);
  const mandate=recovering?await activeMandate(storage,env,release.sha):null;
  if(recovering)check(env.RECOVER_SHA===release.sha&&JSON.stringify(mandate.original)===JSON.stringify(stage)&&
    mandate.cut===(await storage.get('profile')).CUT_SHA256);
  const until=recovering?mandate.until:originalUntil;
  check(Date.now()<until&&env.BRANCH==='develop'&&env.TARGET==='certification');
  if(phase==='close'||phase==='seal')return close(storage,env,release,read,phase,until);
  if(phase==='promote'||phase==='continue')return promote(run,mandate,stage);
  if(phase==='preflight'||phase==='verify'){
    const profile=await storage.get('profile');
    if(mandate?.phase==='flows'){
      const item=await stored(storage,await storage.get('package'));
      const fresh=await env.FLOWS.observe(release,group(item,'flows'),mandate.version,stage.until);
      check(same(fresh.records,(await storage.get('returns')).prior.flows)&&same(fresh.candidate,mandate.candidate));
    }
    const parts=['database',...names];
    const cuts=await Promise.all(parts.map(k=>env[k.toUpperCase()].preflight({...release,component:k},profile)));
    check(cuts.every((c,i)=>c.component===parts[i]&&c.target===release.target&&c.sha===release.sha&&
      c.tree===release.tree&&c.cut===profile.CUT_SHA256));
    if(recovering)return storage.transaction(async tx=>{
      check(await tx.get('loading')==='verify'&&await tx.get('pending')===undefined&&
        await tx.get('phase')===undefined&&Date.now()<until);
      await tx.put('checked',profile.CUT_SHA256);
      await queue(tx,'continue');
    });
    await storage.put('checked',profile.CUT_SHA256);
    return queue(storage,'promote');
  }
  check(names.includes(phase)&&await currentHead(read)===release.sha);
  const packet=await stored(storage,await storage.get('package'));
  const {prior,schema,account}=await storage.get('returns');
  const request={...release,component:phase};
  const modulesForStage=group(packet,phase);
  const result=await env['STAGE_'+phase.toUpperCase()].stage(grant('stage',{
    request,modules:modulesForStage,prior:prior[phase],until,account
  }));
  for(const n of groups[phase]){
    const base=prior[phase][n],item=result[n];
    check(item.worker===base.worker&&item.previous===base.previous&&item.sha256===modulesForStage[n].sha256&&
      (item.previous!==item.version)===base.changed);
  }
  await storage.put('receipt-'+phase,result);
  const next=names[names.indexOf(phase)+1];
  if(next)return queue(storage,next);
  const modules={};
  for(const k of names)Object.assign(modules,await storage.get('receipt-'+k));
  const CUT=JSON.stringify({...release,account,schema,modules});
  await storage.put('profile',{CUT,CUT_SHA256:await digest(CUT)});
  await queue(storage,'preflight');
}

// La misma prueba de corte completo protege el cierre y cada lectura de Pages.
export async function consistent(env,receipt,profile){
  if(!profile||profile.CUT_SHA256!==receipt.cut||await digest(profile.CUT)!==receipt.cut)return false;
  for(const component of ['database',...names]){
    const live=await env[component.toUpperCase()].effective(profile);
    if(live?.component!==component||live.target!==receipt.target||live.sha!==receipt.sha||
      live.tree!==receipt.tree||live.cut!==receipt.cut||(component==='flows'&&live.gatewaySha!==receipt.sha))return false;
  }
  return true;
}

const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
export async function complete(tx,stage,receipt,phase){
  const {sha,tree,target,proof}=stage,p=await tx.get('pending'),meta=await tx.get('package');
  check(Array.isArray(p?.done)&&p.sha===sha&&p.tree===tree&&p.sent===null&&p.component===p.done.at(-1)&&
    p.done.includes('flows')&&same(p.done,['database',...names].filter(k=>p.done.includes(k)))&&
    same(p.done,receipt.parts)&&receipt.sha===sha&&receipt.tree===tree&&receipt.target===target&&
    same(receipt.proof,proof)&&receipt.cut===await tx.get('checked')&&
    same(receipt,await tx.get('closing'))&&same(stage,await tx.get('staging'))&&
    proof.run===meta.run&&proof.hash===meta.hash&&proof.event===meta.event&&
    meta.sha===sha&&meta.tree===tree&&meta.before===stage.parent&&
    await tx.get('loading')===(phase==='confirm'?'seal':phase));
  return meta;
}

// Ningún publicador en esta vía. La confirmación de v12 relee también la cadena de Git.
async function confirmChain(storage,env,stage,get){
  const item=await packet(storage,get);
  check(item?.sha===stage.sha&&item.tree===stage.tree&&item.before===stage.before&&same(item.proof,stage.proof));
  await provenance(item,env.PIPELINE_SHA256,get);
  const {commit,pr,r,files,before}=await verified(stage.run,env,get,stage.before);
  check(commit.sha===stage.sha&&commit.tree.sha===stage.tree&&before===stage.before&&
    r.run_attempt===1&&pr.number===50&&pr.base.sha===before&&commit.parents.length===2&&
    pr.head.sha===commit.parents[1].sha&&pr.head.sha==='e986f1c3fb035cef85b13e58927398c0ea2792d1'&&
    same(components('develop',files.flatMap(f=>f.previous_filename?[f.previous_filename,f.filename]:[f.filename])),['flows']));
}

async function close(storage,env,release,read,phase,until){
  const {sha,before,target}=release,stage=await storage.get('staging');
  const receipt=await storage.get('closing'),profile=await storage.get('profile');
  const legacy=phase==='confirm';
  let step='journal',delay,signal,reason='invalid';
  const get=async(url,options)=>{
    check((options.method??'GET')==='GET'&&url.startsWith('https://api.github.com/'));
    signal=options.signal;
    const r=await read(url,options);
    if([429,503].includes(r.status)||(r.status===403&&r.headers.get('x-ratelimit-remaining')==='0')){
      reason='github-'+r.status;
      delay=Math.max(61000,Number(r.headers.get('retry-after')??0)*1000,
        Number(r.headers.get('x-ratelimit-reset')??0)*1000-Date.now()+1000);
    }
    return r;
  };
  try{
    check(target===env.TARGET&&stage.sha===sha&&stage.before===before);
    await complete(storage,stage,receipt,phase);
    if(legacy){
      step='chain';
      await confirmChain(storage,env,stage,get);
    }
    step='effective';
    check(await consistent(env,receipt,profile));
    step='head';
    check(await currentHead(get)===sha);
    step='transaction';
    await storage.transaction(async tx=>{
      const meta=await complete(tx,stage,receipt,phase);
      check(((await tx.get('head'))??env.INITIAL_HEAD)===before&&Date.now()<until&&
        same(await tx.get('profile'),profile)&&await tx.get('phase')===undefined);
      if(legacy)check(await sealEvidence(tx,env,stage)&&(await tx.get('confirmation:'+sha)).until===until);
      await tx.put('ready',receipt);
      await tx.put('head',sha);
      for(let i=0;i<meta.count;i++)await tx.delete('bytes'+i);
      for(const key of ['pending','package','loading','staging','closing'])await tx.delete(key);
    });
  }catch(error){
    if(['chain','head'].includes(step)&&error?.name==='TimeoutError'&&signal?.aborted&&signal.reason?.name==='TimeoutError'){
      reason='github-timeout';delay=5000;
    }
    const at=Date.now()+delay;
    const retry=await storage.transaction(async tx=>{
      if(!same(stage,await tx.get('staging')))return false;
      const allowed=['chain','head'].includes(step)&&Number.isFinite(at)&&at+30000<until&&
        await tx.get('phase')===undefined&&await tx.get('final-wait:'+sha)===undefined&&
        await tx.get('final-stop:'+sha)===undefined;
      const fact={phase,step,reason,at:Date.now(),retry:allowed};
      if(!allowed){await tx.put('final-stop:'+sha,fact);return false;}
      await complete(tx,stage,receipt,phase);
      await tx.put('final-read:'+sha,fact);
      await tx.put('final-wait:'+sha,at);
      await tx.put('phase',phase);
      await tx.setAlarm(at);
      return true;
    });
    console.warn('Cierre',phase,step,reason,retry?'espera':'detenido');
    if(!retry)throw error;
  }
}
