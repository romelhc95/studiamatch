import {latest} from './receiver.mjs';
import {publisher} from './journal.mjs';
import {check,revision} from './contrato.mjs';

function scope(env){
  check((env.BRANCH==='main'&&env.TARGET==='production')||
    (env.BRANCH==='develop'&&env.TARGET==='certification'));
}
export async function scheduledRelease(event,env){
  event.noRetry();
  scope(env);
  check(event.cron==='*/5 * * * *');
  await env.LEDGER.getByName('delivery').process();
}
export async function runRelease(storage,env,read=fetch){
  scope(env);
  const ledger=publisher(storage,env);
  if(await storage.get('pending'))return; // Solo conciliación independiente.
  return latest({BRANCH:env.BRANCH,PUBLISHER:ledger},read);
}
export async function ready(storage,env,sha,tree){
  scope(env);
  check(env.BRANCH==='develop'&&revision(sha)&&revision(tree));
  const receipt=await storage.get('ready');
  if(receipt?.sha!==sha||receipt.tree!==tree||receipt.target!==env.TARGET||
    await storage.get('head')!==sha||await storage.get('pending'))return false;
  for(const component of receipt.parts){
    const cut=await env[component.toUpperCase()].effective();
    if(cut?.component!==component||cut.target!==env.TARGET||cut.sha!==sha||cut.tree!==tree)return false;
  }
  return await storage.get('head')===sha&&!await storage.get('pending');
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
