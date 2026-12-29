// Ejecución individual desde un operador privado, sin planificador ni transporte por defecto.
// El lector debe fijar salida HTTPS pública (incluido DNS) y rechazar redirecciones.
import {evidence,validate} from './extraction.mjs';
import {createHash,randomUUID} from 'node:crypto';
const hash=value=>createHash('sha256').update(value).digest('hex');
function check(value){if(!value) throw Error('Ejecución FG no acreditada');}
export async function runStation(port,order,{read,harvester,verify,approveRun,discover,enrich}) {
  const {institution,station,job,actor,source,url}=order;
  check(['FG1','FG2','FG3'].includes(station) && /^[a-f0-9]{64}$/.test(actor)
    && typeof job==='string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(job));
  if(station==='FG3') check(typeof order.massFailure==='boolean' && typeof verify==='function');
  if(station==='FG2') check(['normalized','enriched','classified'].every(k=>typeof harvester?.[k]==='function'));
  if(station==='FG1') check(typeof discover==='function');
  const ctx=await port.context(institution);
  const target=new URL(url);
  check(target.protocol==='https:' && target.origin===ctx.origin && order.pair===ctx.pair &&
    !target.username && !target.password && !target.hash && target.href===url &&
    (station==='FG1'?ctx.seeds.includes(url) && !source:!!source) &&
    await approveRun(order,ctx)===true && await port.ready(order)===true);
  const engine=station==='FG2'?await port.engine(job):null;

  const response=await read(url,{method:'GET',redirect:'error',credentials:'omit',cache:'no-store',
    signal:AbortSignal.timeout(10000)});
  check(response.url===url && !response.redirected && !response.headers.has('location'));
  const data={institution,station,job,actor,source,url,pair:ctx.pair,status:response.status};
  let candidates;
  const chunks=[];
  let bytes=0;
  if(response.status===200){
    for await(const part of response.body){
      bytes+=part.length;
      check(bytes<=2097152);
      chunks.push(part);
    }
    check(bytes);
    const body=Buffer.concat(chunks);
    data.raw=hash(body);
    if(station==='FG1') {
      candidates=await discover(body,ctx,url);
      check(Array.isArray(candidates) && candidates.length===1 && candidates.every(u=>{
        const parsed=new URL(u);
        return parsed.href===u && !parsed.search && parsed.origin===ctx.origin && !parsed.username && !parsed.password && !parsed.hash;
      }));
      data.candidate=candidates[0];
    }
    if(station==='FG2'){
      data.rawRef=randomUUID();
      data.stages=[];
      let input=body;
      for(const stage of ['normalized','enriched','classified']){
        let output=await harvester[stage](input,ctx.profile,url);
        if(stage==='normalized' && output?.dmc)data.dmc=output.dmc;
        if(stage==='enriched' && engine){
          const input=evidence(output);
          if(!input && output.description_long?.trim() && (output.duration==null || output.mode==null))
            data.inference={used:false,reason:'no_literal'};
          if(input){
            check(typeof enrich==='function' && await port.ready(order)===true);
            const result=validate(input,await enrich(engine,input));
            data.inference={used:true,provider:engine.provider,model:engine.model};
            for(const key of ['duration','mode']){
              data.inference[key]=result[key]!==null;
              if(result[key]!==null)output[key]=result[key];
            }
          }
        }
        check(output && typeof output==='object' && !Array.isArray(output));
        data.stages.push({stage,ref:randomUUID(),digest:hash(JSON.stringify(output))});
        input=output;
      }
      data.fields=input;
    }
    if(station==='FG3') {
      const measured=await verify(body,order);
      check(typeof measured.matched==='boolean');
      Object.assign(data,{matched:measured.matched,digest:measured.digest,date:measured.date});
      if(measured.dmc)Object.assign(data,{dmc:measured.dmc,baseline:measured.baseline});
    }
  } else await response.body?.cancel();
  if(station==='FG3'){
    check(typeof order.massFailure==='boolean');
    Object.assign(data,{approval:order.approval,massFailure:order.massFailure});
  }
  const receipt=await port.record(data);
  check(receipt?.job===job && receipt.status===response.status);
  return candidates?{...receipt,candidates}:receipt;
}
