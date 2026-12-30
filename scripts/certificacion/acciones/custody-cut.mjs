import {open} from './mandate.mjs';
// Solo el diario tiene enlaces a estas entradas. Cada instalación tiene
// un grupo y una operación, sin enlaces hacia el otro custodio.
import {check,exact,revision} from './contrato.mjs';
import {groups} from './delivery.mjs';

export function vault(env,act){
  const component=env.COMPONENT;
  check(Object.hasOwn(groups,component)&&component!=='database'&&env.ACT===act&&
    !env.CF_READ_TOKEN&&!env.CF_STAGE_TOKEN&&!env.CF_DELIVERY_TOKEN&&
    typeof env.EDITOR==='string'&&env.EDITOR.length>0&&env.CHANNEL!==env.EDITOR);
  return component;
}

export async function redeem(ticket,act,component,key){
  const grant=await open(ticket,act,component,key);
  const {request,until}=grant;
  exact(request,['component','target','sha','tree','before']);
  check(request.component===component&&request.target==='certification'&&
    [request.sha,request.tree,request.before].every(revision)&&request.sha!==request.before&&
    Number.isSafeInteger(until)&&until>Date.now()&&until<=Date.now()+135000);
  return grant;
}
