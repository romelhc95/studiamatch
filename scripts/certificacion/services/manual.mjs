import {direct,stops} from '../direct.mjs';
import {dmc,evidenceStops} from '../dmc.mjs';
// Conductor privado opcional, una instancia por orden. Sin HTTP, cron ni credenciales.
// Separar los montajes de ejecución y de aprobación de origen.
import {WorkflowEntrypoint} from 'cloudflare:workers';
import {createHash} from 'node:crypto';
import {instruction} from './order.mjs';
import {validApproval} from '../../../web/scripts/evidencia-certificacion.mjs';

const uuid=value=>typeof value==='string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(value);
const hash=value=>createHash('sha256').update(value).digest('hex');
function requireValid(ok){if(!ok)throw Error('Orden no acreditada');}

function authorized(env,instance){
  const approving=!!env.CERT_ORIGIN_APPROVAL;
  requireValid(approving!==!!env.CERT_FLOW && uuid(instance));
  const item=instruction(env,env.CERT_COMMAND,approving?'origin':'run');
  const {order,grant,rule}=item;
  requireValid(instance===(approving?order.approval:order.job));
  if(approving)requireValid(uuid(order.proposal));
  if(order.station==='FG2')requireValid(uuid(order.source) && rule.institution===order.institution &&
    rule.url===order.url && uuid(rule.course) && uuid(rule.category));
  if(order.station==='FG3')requireValid(uuid(order.source) && typeof order.massFailure==='boolean' &&
    validApproval(grant,Date.now()) && grant.url===order.url && grant.decision.approval===order.approval &&
    /^\d{4}-\d{2}-\d{2}$/.test(grant.start));
  return item;
}

export class Manual extends WorkflowEntrypoint {
  async run(event,step){
    const env=this.env;
    try{
      const payload=event.payload;
      requireValid(payload===undefined || (payload && Object.getPrototypeOf(payload)===Object.prototype && !Object.keys(payload).length));
      authorized(env,event.instanceId);
    }catch{return {state:'DENIED'};}
    return step.do('orden-008',{retries:{limit:0,delay:'1 second'},timeout:'1 minute'},async ctx=>{
      if(ctx?.attempt!==1)return {state:'DENIED'};
      try{
        const {kind,order,rule}=authorized(env,event.instanceId);
        if(kind==='origin'){
          const id=await env.CERT_ORIGIN_APPROVAL.approve(env.CERT_COMMAND);
          requireValid(id===order.approval);
          return {state:'APPROVED',approval:id};
        }
        const r=await env.CERT_FLOW.run(env.CERT_COMMAND);
        requireValid(r.job===order.job);
        if(order.station!=='FG3' && ((env.CERT_ORIGIN===dmc.origin && evidenceStops.has(r.blocked))
          || (direct.has(env.CERT_ORIGIN) && stops.has(r.blocked))))
          return {state:'BLOCKED',job:order.job,reason:r.blocked};
        requireValid(Number.isInteger(r.status) && r.status>=100 && r.status<=599);
        if(order.extractor && r.status===200 && ['date','identity','classification','evidence','schedule'].includes(r.blocked))
          return {state:'BLOCKED',job:r.job,reason:r.blocked};
        const base={job:r.job,status:r.status};
        if(order.station==='FG3'){
          requireValid(uuid(r.round) && typeof r.down==='boolean');
          return {...base,state:'OBSERVED',round:r.round,down:r.down};
        }
        if(r.status!==200)return {...base,state:'FAILED'};
        if(order.station==='FG1'){
          requireValid(uuid(r.proposal) && Array.isArray(r.candidates) && r.candidates.length===1);
          return {...base,state:'PROPOSED',proposal:r.proposal,urls:r.candidates.map(hash)};
        }
        requireValid(uuid(r.capture) && r.course===rule.course);
        return {...base,state:'CAPTURED',capture:r.capture,course:r.course};
      }catch{return {state:'UNCONFIRMED'};}
    });
  }
}
