// Ejecución individual desde un operador privado, sin planificador ni transporte por defecto.
// El lector debe fijar salida HTTPS pública (incluido DNS) y rechazar redirecciones.
import {EvidenceError} from './dmc.mjs';
import {modelName} from '../../admin/cloudflare/harvester-models.mjs';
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
  if(order.extractor)data.extractor=order.extractor;
  async function failure(error){
    if(!order.extractor || !(error instanceof EvidenceError))throw error;
    const issue=/START|DATE|EDITION/.test(error.message)?'date':
      /IDENTITY|TITLE|CANONICAL/.test(error.message)?'identity':
      /SCHEDULE|HOURS/.test(error.message)?'schedule':'evidence';
    const r=await port.record({...data,issue});
    check(r?.job===job && r.status===200 && r.blocked===issue);
    return r;
  }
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
      try{candidates=await discover(body,ctx,url);}catch(error){return failure(error);}
      check(Array.isArray(candidates) && candidates.length===1 && candidates.every(u=>{
        const parsed=new URL(u);
        return parsed.href===u && !parsed.search && parsed.origin===ctx.origin && !parsed.username && !parsed.password && !parsed.hash;
      }));
      data.candidate=candidates[0];
    }
    if(station==='FG2'){
      data.rawRef=randomUUID();
      data.stages=[];
      if(order.extractor){
        check(typeof harvester.recipe==='string' && hash(harvester.recipe)===order.extractor);
        data.recipe=harvester.recipe;
        data.outputs=[];
      }
      let input=body;
      for(const stage of ['normalized','enriched','classified']){
        let output;
        try{output=await harvester[stage](input,ctx.profile,url);}catch(error){return failure(error);}
        if(stage==='normalized' && output?.dmc)data.dmc=output.dmc;
        if(stage==='enriched' && engine && order.extractor){
          // Un perfil sin resumen elegible (incluido producto) no genera una consulta.
          const signals=input.signals;
          if(signals){
            const fields=['duration','mode'];
            const eligible=fields.filter(k=>output[k]===null && signals[k]==='absent');
            const missing=[],parts=[];
            for(const k of eligible){
              const probe={description_long:signals.summary,mode:true,duration:true,[k]:null};
              const literal=evidence(probe);
              if(literal){missing.push(k);parts.push(literal.description);}
            }
            if(!missing.length){
              data.inference={used:false,reason:fields.some(k=>signals[k]==='conflict')?'conflict':'no_literal'};
            }else{
              const request={description:parts.join(' · '),missing};
              const {provider,model}=engine;
              modelName(provider,model);
              check(typeof enrich==='function' && await port.ready(order)===true);
              try{
                const answer=validate(request,await enrich(engine,request));
                data.inference={used:true,provider,model};
                for(const k of fields){
                  data.inference[k]=answer[k]!==null;
                  if(answer[k]!==null)output[k]=answer[k];
                }
              }catch{
                // Sin acuse válido no atribuimos éxito ni reintentamos. Sigue pendiente.
                data.inference={used:false,provider,model,reason:'unconfirmed'};
              }
            }
          }
        }
        if(stage==='enriched' && engine && !order.extractor){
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
        const text=JSON.stringify(output);
        data.outputs?.push(text);
        data.stages.push({stage,ref:randomUUID(),digest:hash(text)});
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
