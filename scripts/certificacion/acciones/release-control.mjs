import {IssuanceWait} from './release-read.mjs';
import {advance,consistent} from './prepare.mjs';
import {packet,provenance} from './packet.mjs';
import {latest,receive} from './receiver.mjs';
import {publisher} from './journal.mjs';
import {check,revision} from './contrato.mjs';

function scope(env){
  check((env.BRANCH==='main'&&env.TARGET==='production')||
    (env.BRANCH==='develop'&&env.TARGET==='certification'));
}
export async function scheduledRelease(event,env){
  event.noRetry();
  scope(env);
  check(event.cron===(env.BRANCH==='develop'?'*/3 * * * *':'*/5 * * * *'));
  await env.LEDGER.getByName('delivery').process();
}
export async function runRelease(storage,env,read=fetch){
  scope(env);

  if(await storage.get('pending')||await storage.get('staging'))return; // Solo conciliación independiente.
  const cut=env.BRANCH==='develop'?await packet(storage,read):null;
  if(env.BRANCH==='develop'&&!cut)return;
  if(cut)await provenance(cut,env.PIPELINE_SHA256,read);
  const ledger=publisher(storage,env,cut);
  return latest({BRANCH:env.BRANCH,PUBLISHER:ledger},read);
}
export async function ready(storage,env,sha,tree){
  scope(env);
  check(env.BRANCH==='develop'&&revision(sha)&&revision(tree));
  const receipt=await storage.get('ready');
  if(receipt?.sha!==sha||receipt.tree!==tree||receipt.target!==env.TARGET||
    await storage.get('head')!==sha||await storage.get('pending'))return false;
  const profile=await storage.get('profile');
  if(await storage.get('package')||await storage.get('staging')||profile?.CUT_SHA256!==receipt.cut)return false;
  if(!await consistent(env,receipt,profile))return false;
  return await storage.get('head')===sha&&!await storage.get('pending')&&!await storage.get('staging')&&!await storage.get('package');
}
// Solo consulta. Nunca invoca process ni permite elegir un destino.
export async function readGate(request,env){
  const match=/^https:\/\/release-cert\.studiamatch\.com\/ready\/([a-f0-9]{40})\/([a-f0-9]{40})$/.exec(request.url);
  const reply=status=>new Response(null,{status,headers:{'Cache-Control':'no-store'}});
  if(!match||request.method!=='GET'||env.BRANCH!=='develop'||env.TARGET!=='certification')return reply(404);
  try{
    const ok=await env.LEDGER.getByName('delivery').ready(match[1],match[2]);
    return reply(ok===true?204:425);
  }catch{return reply(503);}
}

const rereadable=category=>['github-403','github-429','github-503','github-forbidden'].includes(category);
export async function resume(storage,env,read=fetch,grant){
  scope(env);
  return advance(storage,env,read,async(run,mandate,stage)=>{
    const {sha}=stage,phase=mandate?'continue':'promote',until=mandate?.until??stage.until;
    const key=(mandate?'deferred:':'normal-wait:')+sha;
    let delay,category='validation',signal;
    const observe=async(url,options)=>{
      check((options.method??'GET')==='GET'&&url.startsWith('https://api.github.com/'));
      signal=options.signal;
      const r=await read(url,options);
      if(r.status===403){
        category='github-forbidden';
        delay=Math.max(61000,Number(r.headers.get('retry-after')??0)*1000);
      }
      if([429,503].includes(r.status)||(r.status===403&&r.headers.get('x-ratelimit-remaining')==='0')){
        category='github-'+r.status;
        const reset=Number(r.headers.get('x-ratelimit-reset')??0)*1000;
        delay=Math.max(61000,Number(r.headers.get('retry-after')??0)*1000,reset-Date.now()+1000);
      }
      return r;
    };
    try{
      const cut=await packet(storage,observe);
      check(cut&&cut.sha===sha);
      if(mandate)await provenance(cut,env.PIPELINE_SHA256,observe);
      return await receive(run,{BRANCH:env.BRANCH,stageAttempt:mandate?.attempt,PUBLISHER:publisher(storage,env,cut,true,grant,mandate)},observe);
    }catch(error){
      // Emisión denegada antes del GET. Solo admite el relevo ya autorizado.
      if(error instanceof IssuanceWait&&mandate&&env.RECHECK_TREE===stage.tree&&
        [403,429].includes(error.status)&&Number.isSafeInteger(error.until)){
        category='github-'+error.status;
        delay=error.until-Date.now();
      }
      if(error?.name==='TimeoutError'&&signal?.aborted&&signal.reason?.name==='TimeoutError'&&delay===undefined){
        category='github-timeout';
        delay=5000;
      }
      // Solo lecturas de procedencia y revisión. Una reserva, incluso sin acuse,
      // excluye toda continuación. Nunca se vuelve a la carga de versiones.
      const retry=await storage.transaction(async tx=>{
        check(await tx.get('loading')===phase&&(await tx.get('staging'))?.sha===sha);
        const reserved=await tx.get('pending')!==undefined||await tx.get('closing')!==undefined;
        const at=Date.now()+delay;
        const renewal=mandate&&env.RECHECK_TREE===stage.tree;
        const allowed=!renewal&&!reserved&&category!=='github-forbidden'&&Number.isFinite(at)&&at+30000<until&&await tx.get(key)===undefined&&
          await tx.get('phase')===undefined&&await tx.get('checked')===(await tx.get('profile')).CUT_SHA256;
        const fact={phase,category:reserved?'reserved':category,at:Date.now(),retry:allowed};
        if(!reserved&&phase==='promote'&&!allowed)fact.format=2;
        if(!reserved&&phase==='promote'&&!allowed&&rereadable(category)){
          // El plazo antiguo nunca cambia. No anticipar el reset comunicado.
          fact.notBefore=Number.isSafeInteger(at)?at:null;
        }
        if(renewal){
          const round=mandate.round??0;
          const stop='read-stop:continue:'+sha+(round?':'+round:'');
          check(await tx.get(stop)===undefined&&await tx.get('phase')===undefined&&
            await tx.get('checked')===mandate.cut&&(await tx.get('round:'+sha)??0)===round);
          await tx.put(stop,{...fact,format:3,round,cut:mandate.cut,
            notBefore:!reserved&&Number.isSafeInteger(at)?Math.max(fact.at+180000,at):null});
          return false;
        }
        await tx.put((allowed?'read-wait:':'read-stop:')+phase+':'+sha,fact);
        if(!allowed)return false;
        await tx.put(key,at);
        await tx.put('phase',mandate?'verify':'preflight');
        await tx.setAlarm(at);
        return true;
      });
      if(!retry)throw error;
    }
  },grant);
}
